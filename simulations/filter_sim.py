#!/usr/bin/env python3
"""
STM32Scope - M5 anti-aliasing filter simulation.

Compares the two 4th-order unity-gain Sallen-Key low-pass options from
docs/LIC_Project_Master_Current_Design.md section 3.6:

  * Rev 1 / Option A  (as purchased, about 165 kHz):
        S1: R1=R2=4.7k, C1=180p (feedback), C2=180p (ground)
        S2: R3=R4=4.7k, C3=470p (feedback), C4=90p  (2x 180p in series)
  * V2.0 / Option B   (target 305.7 kHz Butterworth):
        S1: R=1.00k, C1=560p, C2=470p
        S2: R=1.13k, C3=1.20n, C4=180p

followed by the ADC charge-reservoir RC (47 R + 470 pF C0G at PA1).

Unity-gain Sallen-Key low-pass (C_fb = feedback cap, C_g = cap to ground):
    H(s) = 1 / (s^2 R1 R2 C_fb C_g + s C_g (R1 + R2) + 1)
    w0 = 1 / sqrt(R1 R2 C_fb C_g),  Q = sqrt(R1 R2 C_fb C_g) / (C_g (R1 + R2))

Usage:
    python simulations/filter_sim.py              # text report + checks
    python simulations/filter_sim.py --plot       # also show Bode/phase/step plots
    python simulations/filter_sim.py --save out.png
    python simulations/filter_sim.py --mc 2000    # Monte-Carlo tolerance runs

Exit code is 0 when every spec claim checks out, 1 otherwise.
"""
from __future__ import annotations

import argparse
import math
import sys
from dataclasses import dataclass

import numpy as np
from scipy import optimize, signal

# ---------------------------------------------------------------------------
# Circuit definitions
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class SKSection:
    """Unity-gain Sallen-Key low-pass section."""

    r1: float
    r2: float
    c_fb: float  # feedback capacitor (op-amp output -> R1/R2 junction)
    c_g: float   # capacitor from +IN to ground

    @property
    def f0(self) -> float:
        return 1.0 / (2 * math.pi * math.sqrt(self.r1 * self.r2 * self.c_fb * self.c_g))

    @property
    def q(self) -> float:
        return math.sqrt(self.r1 * self.r2 * self.c_fb * self.c_g) / (self.c_g * (self.r1 + self.r2))

    def tf(self) -> tuple[np.ndarray, np.ndarray]:
        a2 = self.r1 * self.r2 * self.c_fb * self.c_g
        a1 = self.c_g * (self.r1 + self.r2)
        return np.array([1.0]), np.array([a2, a1, 1.0])


@dataclass(frozen=True)
class FilterDesign:
    name: str
    s1: SKSection
    s2: SKSection
    r_adc: float = 47.0
    c_adc: float = 470e-12

    def tf(self, include_adc_rc: bool = True) -> tuple[np.ndarray, np.ndarray]:
        b1, a1 = self.s1.tf()
        b2, a2 = self.s2.tf()
        b = np.polymul(b1, b2)
        a = np.polymul(a1, a2)
        if include_adc_rc:
            b = np.polymul(b, [1.0])
            a = np.polymul(a, [self.r_adc * self.c_adc, 1.0])
        return b, a


REV1 = FilterDesign(
    "Rev1 Option A (as purchased)",
    SKSection(4.7e3, 4.7e3, 180e-12, 180e-12),
    # C4 = two 180 pF in series = 90 pF
    SKSection(4.7e3, 4.7e3, 470e-12, 1.0 / (1 / 180e-12 + 1 / 180e-12)),
)
V20 = FilterDesign(
    "V2.0 Option B (Butterworth target)",
    SKSection(1.00e3, 1.00e3, 560e-12, 470e-12),
    SKSection(1.13e3, 1.13e3, 1.20e-9, 180e-12),
)

# ---------------------------------------------------------------------------
# Analysis helpers
# ---------------------------------------------------------------------------


def mag_db(b, a, f_hz) -> np.ndarray:
    w = 2 * np.pi * np.atleast_1d(np.asarray(f_hz, dtype=float))
    _, h = signal.freqs(b, a, worN=w)
    return 20 * np.log10(np.abs(h))


def f_minus3db(b, a) -> float:
    """First frequency where the response falls 3.01 dB below DC."""
    g = lambda f: mag_db(b, a, f)[0] + 3.0103  # noqa: E731
    f_grid = np.logspace(3, 8, 4000)
    m = mag_db(b, a, f_grid) + 3.0103
    idx = np.argmax(m < 0)
    return optimize.brentq(g, f_grid[idx - 1], f_grid[idx])


def passband_peak_db(b, a) -> tuple[float, float]:
    f = np.logspace(2, 7, 6000)
    m = mag_db(b, a, f)
    i = int(np.argmax(m))
    return float(m[i]), float(f[i])


def step_metrics(b, a) -> dict[str, float]:
    t = np.linspace(0, 40e-6, 20000)
    _, y = signal.step((b, a), T=t)
    final = y[-1]
    overshoot = (y.max() - final) / final * 100
    i10 = np.argmax(y >= 0.1 * final)
    i90 = np.argmax(y >= 0.9 * final)
    outside = np.where(np.abs(y - final) > 0.001 * final)[0]  # 0.1 % settling
    settle = t[outside[-1]] if outside.size else 0.0
    return {"overshoot_pct": overshoot, "rise_ns": (t[i90] - t[i10]) * 1e9, "settle_us": settle * 1e6}


def group_delay_us(b, a, f_hz) -> float:
    w = 2 * np.pi * np.array([f_hz * 0.999, f_hz * 1.001])
    _, h = signal.freqs(b, a, worN=w)
    ph = np.unwrap(np.angle(h))
    return float(-(ph[1] - ph[0]) / (w[1] - w[0]) * 1e6)


def monte_carlo(design: FilterDesign, runs: int, r_tol=0.01, c_tol=0.05, seed=1) -> dict[str, float]:
    rng = np.random.default_rng(seed)
    f3 = []
    a1m = []
    for _ in range(runs):
        def jit(v, tol):
            return v * (1 + rng.uniform(-tol, tol))

        s1 = SKSection(jit(design.s1.r1, r_tol), jit(design.s1.r2, r_tol), jit(design.s1.c_fb, c_tol), jit(design.s1.c_g, c_tol))
        s2 = SKSection(jit(design.s2.r1, r_tol), jit(design.s2.r2, r_tol), jit(design.s2.c_fb, c_tol), jit(design.s2.c_g, c_tol))
        d = FilterDesign(design.name, s1, s2)
        b, a = d.tf()
        f3.append(f_minus3db(b, a))
        a1m.append(-mag_db(b, a, 1e6)[0])
    f3 = np.array(f3)
    return {"f3_min": f3.min(), "f3_max": f3.max(), "f3_std": f3.std(), "att1M_min": float(np.min(a1m))}


# ---------------------------------------------------------------------------
# Report
# ---------------------------------------------------------------------------


def report(design: FilterDesign, mc_runs: int) -> dict[str, float]:
    b, a = design.tf()
    res = {
        "f01": design.s1.f0, "q1": design.s1.q,
        "f02": design.s2.f0, "q2": design.s2.q,
        "f3": f_minus3db(b, a),
        "att500k": -mag_db(b, a, 500e3)[0],
        "att1M": -mag_db(b, a, 1e6)[0],
        "gd_10k": group_delay_us(b, a, 10e3),
    }
    res["peak_db"], res["peak_f"] = passband_peak_db(b, a)
    res.update(step_metrics(b, a))
    f_adc = 1 / (2 * math.pi * design.r_adc * design.c_adc)
    tau = design.r_adc * design.c_adc

    print(f"\n=== {design.name} ===")
    print(f"  Section 1: f0 = {res['f01']/1e3:7.1f} kHz   Q = {res['q1']:.3f}")
    print(f"  Section 2: f0 = {res['f02']/1e3:7.1f} kHz   Q = {res['q2']:.3f}")
    print(f"  ADC RC   : fc = {f_adc/1e6:7.2f} MHz  tau = {tau*1e9:.1f} ns")
    print(f"  -3 dB frequency (incl. ADC RC)  : {res['f3']/1e3:7.1f} kHz")
    print(f"  Passband peak                   : {res['peak_db']:+.2f} dB @ {res['peak_f']/1e3:.1f} kHz")
    print(f"  Attenuation @ 500 kHz (1 Msps Nyquist): {res['att500k']:5.1f} dB")
    print(f"  Attenuation @ 1.0 MHz (2 Msps Nyquist): {res['att1M']:5.1f} dB")
    print(f"  Group delay @ 10 kHz            : {res['gd_10k']:.2f} us")
    print(f"  Step: overshoot {res['overshoot_pct']:.2f} %, rise {res['rise_ns']:.0f} ns, 0.1% settle {res['settle_us']:.2f} us")
    if mc_runs:
        mc = monte_carlo(design, mc_runs)
        res.update({f"mc_{k}": v for k, v in mc.items()})
        print(f"  Monte-Carlo ({mc_runs} runs, R 1 %, C 5 %): f-3dB {mc['f3_min']/1e3:.1f}..{mc['f3_max']/1e3:.1f} kHz "
              f"(sigma {mc['f3_std']/1e3:.1f} kHz), worst att @ 1 MHz {mc['att1M_min']:.1f} dB")
    return res


def adc_settling_check() -> bool:
    """Sampling capacitor settling through 47 R + 470 pF (section 3.6)."""
    tau = 47 * 470e-12
    f_adc = 340e6 / 6  # PLLP = 56.67 MHz (60 MHz is not reachable from 8 MHz HSE / 170 MHz VCO plan)
    t_s = 12.5 / f_adc
    n_tau = t_s / tau
    need = math.log(2 ** 13)  # settle to 1/2 LSB at 12 bit
    print("\n=== ADC sampling settling (PA1) ===")
    print(f"  ADC clock {f_adc/1e6:.2f} MHz, 12.5-cycle sample window = {t_s*1e9:.1f} ns = {n_tau:.1f} tau "
          f"(need {need:.1f} tau for 1/2 LSB)")
    conv_rate = f_adc / (12.5 + 12.5)
    print(f"  Max conversion rate with 12.5 + 12.5 cycles: {conv_rate/1e6:.2f} Msps (target 2.0 Msps)")
    return n_tau >= need and conv_rate >= 2.0e6


def run_checks(r1: dict, r2: dict, adc_ok: bool) -> bool:
    checks = [
        ("Rev1 S1 f0 = 188.1 kHz +/-0.5 %", abs(r1["f01"] - 188.1e3) / 188.1e3 < 0.005),
        ("Rev1 S1 Q  = 0.500", abs(r1["q1"] - 0.500) < 0.005),
        ("Rev1 S2 f0 = 164.6 kHz +/-0.5 %", abs(r1["f02"] - 164.6e3) / 164.6e3 < 0.005),
        ("Rev1 S2 Q  = 1.143", abs(r1["q2"] - 1.143) < 0.005),
        ("Rev1 -3 dB within 140-175 kHz ('about 165 kHz')", 140e3 <= r1["f3"] <= 175e3),
        ("Rev1 > 30 dB @ 500 kHz", r1["att500k"] > 30),
        ("Rev1 > 45 dB @ 1 MHz", r1["att1M"] > 45),
        ("V2.0 -3 dB = 305.7 kHz +/-3 %", abs(r2["f3"] - 305.7e3) / 305.7e3 < 0.03),
        ("V2.0 Butterworth Q values (0.541 / 1.307) within 5 %",
         abs(r2["q1"] - 0.541) / 0.541 < 0.05 and abs(r2["q2"] - 1.307) / 1.307 < 0.05),
        ("ADC RC settles to 1/2 LSB and supports 2 Msps", adc_ok),
    ]
    print("\n=== Spec checks ===")
    ok = True
    for name, passed in checks:
        ok &= passed
        print(f"  [{'PASS' if passed else 'FAIL'}] {name}")
    return ok


def plot(designs: list[FilterDesign], save: str | None, show: bool) -> None:
    import matplotlib

    if not show:
        matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, (ax_m, ax_p, ax_s) = plt.subplots(3, 1, figsize=(9, 10))
    f = np.logspace(3, 7, 2000)
    t = np.linspace(0, 20e-6, 4000)
    for d in designs:
        b, a = d.tf()
        _, h = signal.freqs(b, a, worN=2 * np.pi * f)
        ax_m.semilogx(f, 20 * np.log10(np.abs(h)), label=d.name)
        ax_p.semilogx(f, np.degrees(np.unwrap(np.angle(h))), label=d.name)
        _, y = signal.step((b, a), T=t)
        ax_s.plot(t * 1e6, y, label=d.name)
    for fx, lab in ((500e3, "1 Msps Nyquist"), (1e6, "2 Msps Nyquist")):
        ax_m.axvline(fx, ls="--", lw=0.8, color="grey")
        ax_m.text(fx, -95, lab, rotation=90, va="bottom", ha="right", fontsize=8)
    ax_m.axhline(-3, ls=":", color="grey")
    ax_m.set(ylabel="Magnitude (dB)", ylim=(-100, 5), title="M5 anti-aliasing filter: Rev1 vs V2.0")
    ax_p.set(ylabel="Phase (deg)", xlabel="Frequency (Hz)")
    ax_s.set(ylabel="Step response", xlabel="Time (us)")
    for ax in (ax_m, ax_p, ax_s):
        ax.grid(True, which="both", alpha=0.3)
        ax.legend(fontsize=8)
    fig.tight_layout()
    if save:
        fig.savefig(save, dpi=120)
        print(f"\nSaved plot to {save}")
    if show:
        plt.show()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--plot", action="store_true", help="show interactive plots (needs matplotlib)")
    ap.add_argument("--save", metavar="PNG", help="save plots to a PNG file (needs matplotlib)")
    ap.add_argument("--mc", type=int, default=500, metavar="N", help="Monte-Carlo runs (0 = off, default 500)")
    args = ap.parse_args(argv)

    r1 = report(REV1, args.mc)
    r2 = report(V20, args.mc)
    adc_ok = adc_settling_check()
    ok = run_checks(r1, r2, adc_ok)
    if args.plot or args.save:
        plot([REV1, V20], args.save, args.plot)
    print("\nRESULT:", "ALL CHECKS PASSED" if ok else "SOME CHECKS FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
