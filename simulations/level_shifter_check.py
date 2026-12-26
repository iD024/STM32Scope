#!/usr/bin/env python3
"""
STM32Scope - M3/M4 signal-chain mapping and headroom check.

Verifies the V2.1 13 k / 10 k level-shifter recalculation
(docs/LIC_Project_Master_Current_Design.md sections 3.4 and 3.5):

    V1     = 3.3 V * R9 / (R8 + R9)        R8 = 49.9 k, R9 = 20 k   (buffered by OPA320)
    V_ADC  = V1 * (1 + R7/R6) - (R7/R6) * V_PGA     R6 = 13 k, R7 = 10 k
           = 1.6705 V - 0.76923 * V_PGA

and the end-to-end mapping BNC -> attenuator -> PGA (inverting, -G) -> level
shifter (inverting) -> ADC code, for every gain and attenuator setting.

Also checks:
  * headroom at the OPA2350 output (single +3.3 V_A supply) and ADC input
  * OPA1679 output swing on the drooped -5V_A rail (LM2664, about -4.87 V)
  * CD74HCT4052 on-resistance gain error (corrected by the firmware cal table)
  * real 10:1 attenuator ratio with the 3.3 M DC-bias return in parallel
  * trigger hysteresis (10 k / 3.3 M) and DAC threshold range
  * resistor-tolerance worst case (Monte-Carlo)

Exit code is 0 when every check passes, 1 otherwise.
"""
from __future__ import annotations

import argparse
import sys

import numpy as np

VDDA = 3.3
ADC_BITS = 12
ADC_FS = 2 ** ADC_BITS - 1

R6, R7 = 13.0e3, 10.0e3       # summing stage input / feedback
R8, R9 = 49.9e3, 20.0e3       # reference divider
R_IN = 10.0e3                 # PGA input resistor
RF = {1: 10.0e3, 2: 20.0e3, 5: 49.9e3, 10: 100.0e3}   # gain code -> feedback R
RON_4052 = 70.0               # CD74HCT4052 typ. Ron at Vcc-Vee = 10 V (datasheet: 70 ohm typ)

R_ATT_SERIES = 6 * 150e3      # 6x 150 k axial
R_ATT_SHUNT = 100e3
R_BIAS = 3.3e6                # DC bias return at buffer input (purchased 3.3 M, see notes)
R_PROT = 2 * 4.7e3            # current limiter (does not affect DC ratio: buffer input I_B = 10 pA)

V_NEG_RAIL = -5.0 + 0.011 * 12.0   # LM2664: 11 mA * 12 ohm droop -> -4.868 V
OPA1679_SWING_MARGIN = 1.0          # conservative output-to-rail headroom at 10 k load (V)
OPA2350_SWING = 0.010               # RRIO output to within 10 mV of rails at light load


def v1() -> float:
    return VDDA * R9 / (R8 + R9)


def v_adc_from_vpga(v_pga, r6=R6, r7=R7, vref=None):
    vref = v1() if vref is None else vref
    return vref * (1 + r7 / r6) - (r7 / r6) * np.asarray(v_pga)


def v_pga_from_vin(v_in, gain_code: int, ron: float = 0.0):
    g = (RF[gain_code] + ron) / R_IN
    return -g * np.asarray(v_in)


def attenuator_ratio(mode: int) -> float:
    """Division ratio seen by the buffer (Vin / V_buffer)."""
    if mode == 1:
        return 1.0
    shunt = 1 / (1 / R_ATT_SHUNT + 1 / R_BIAS)  # 3.3 M bias return sits across the 100 k shunt
    return (R_ATT_SERIES + shunt) / shunt


def code(v_adc):
    return np.clip(np.round(np.asarray(v_adc) / VDDA * ADC_FS), 0, ADC_FS).astype(int)


# ---------------------------------------------------------------------------


def section_mapping(results: list[tuple[str, bool]]) -> None:
    vref = v1()
    k = R7 / R6
    print("=== M4 level shifter (13 k / 10 k) ===")
    print(f"  V1 (R8=49.9k, R9=20k)       = {vref:.4f} V   (spec 0.9442 V)")
    print(f"  Offset V1*(1+R7/R6)         = {vref*(1+k):.4f} V   (spec 1.6705 V)")
    print(f"  Slope  R7/R6                = {k:.5f}     (spec 0.76923)")
    print(f"  {'V_PGA (V)':>10} {'V_ADC (V)':>10} {'code':>6} {'margin':>10}")
    for vp in (2.0, 1.0, 0.0, -1.0, -2.0):
        va = float(v_adc_from_vpga(vp))
        margin = va if vp > 0 else VDDA - va
        tag = "to GND" if vp > 0 else ("to 3.3V" if vp < 0 else "")
        print(f"  {vp:>10.2f} {va:>10.4f} {int(code(va)):>6d} {margin*1e3:>7.0f} mV {tag}")
    v_hi = float(v_adc_from_vpga(-2.0))
    v_lo = float(v_adc_from_vpga(2.0))
    results += [
        ("V1 = 0.9442 V +/-1 mV", abs(vref - 0.9442) < 1e-3),
        ("V_ADC(+2 V) = 0.132 V +/-2 mV", abs(v_lo - 0.132) < 2e-3),
        ("V_ADC(0 V)  = 1.671 V +/-2 mV", abs(float(v_adc_from_vpga(0)) - 1.671) < 2e-3),
        ("V_ADC(-2 V) = 3.209 V +/-2 mV", abs(v_hi - 3.209) < 2e-3),
        ("OPA2350 output stays >= 50 mV inside both rails at +/-2 V", v_lo > 0.05 and VDDA - v_hi > 0.05),
        ("OPA2350 RRIO swing (10 mV) is inside the 13k/10k mapping", v_lo > OPA2350_SWING and VDDA - v_hi > OPA2350_SWING),
    ]


def section_ranges(results: list[tuple[str, bool]]) -> None:
    print("\n=== End-to-end input ranges (BNC -> ADC) ===")
    print(f"  Attenuator 10:1 real ratio with 3.3 M bias across 100 k shunt: {attenuator_ratio(10):.3f}:1")
    print(f"  {'atten':>6} {'gain':>5} {'Rf':>7} {'FS in (V)':>11} {'mV/LSB':>8} {'Ron err':>8}")
    for att in (1, 10):
        for g in (1, 2, 5, 10):
            gain = RF[g] / R_IN
            fs = 2.0 / gain * attenuator_ratio(att)
            lsb = (VDDA / ADC_FS) / (R7 / R6) / gain * attenuator_ratio(att)
            ron_err = RON_4052 / RF[g] * 100
            print(f"  {att:>4}:1 {g:>4}x {RF[g]/1e3:>5.1f}k {fs:>+10.2f} {lsb*1e3:>8.3f} {ron_err:>7.2f}%")
            # Full scale at the buffer must give +/-2 V at the PGA output
            vin_fs = fs
            v_pga = float(v_pga_from_vin(vin_fs / attenuator_ratio(att), g))
            results.append((f"{att}:1 {g}x: full-scale maps to V_PGA = -2.00 V", abs(v_pga + 2.0) < 1e-6))
    spec_1x = {1: 2.0, 2: 1.0, 5: 0.4, 10: 0.2}
    for g, fs_spec in spec_1x.items():
        fs = 2.0 / (RF[g] / R_IN)
        results.append((f"1:1 {g}x full-scale ~= +/-{fs_spec} V (within 1 %)", abs(fs - fs_spec) / fs_spec < 0.01))
    results.append(("4052 Ron gain error < 1 % on every range (cal table corrects the rest)",
                    max(RON_4052 / r for r in RF.values()) < 0.01))
    results.append(("10:1 attenuator ratio within 3 % of nominal (cal factor in firmware/GUI)",
                    abs(attenuator_ratio(10) - 10) / 10 < 0.03))


def section_rails(results: list[tuple[str, bool]]) -> None:
    print("\n=== Supply headroom ===")
    swing_neg = V_NEG_RAIL + OPA1679_SWING_MARGIN
    swing_pos = 5.0 - OPA1679_SWING_MARGIN
    print(f"  -5V_A under 11 mA load (LM2664 Rout 12 R): {V_NEG_RAIL:.3f} V")
    print(f"  OPA1679 usable output (1 V rail margin):  {swing_neg:+.2f} .. {swing_pos:+.2f} V  (needs +/-2.0 V)")
    # Clamp: BAV199W to the +/-5 V rails, input current at +/-30 V
    i_fault = (30.0 - 5.6) / R_PROT
    p_res = i_fault ** 2 * (R_PROT / 2)
    print(f"  M2 fault current @ +/-30 V: {i_fault*1e3:.2f} mA, {p_res*1e3:.1f} mW per 4.7 k (rated 125 mW)")
    results += [
        ("-5V_A droop leaves >= -4.80 V (bring-up limit)", V_NEG_RAIL <= -4.80),
        ("OPA1679 swing covers +/-2.0 V PGA output", swing_neg < -2.0 and swing_pos > 2.0),
        ("M2 fault current @ 30 V = 2.59 mA +/-0.05", abs(i_fault - 2.59e-3) < 0.05e-3),
        ("4.7 k dissipation < 50 % of 1/8 W rating @ 30 V", p_res < 0.0625),
    ]


def section_trigger(results: list[tuple[str, bool]]) -> None:
    print("\n=== M7A trigger comparator ===")
    hyst = VDDA * 10e3 / 3.3e6
    lo, hi = float(v_adc_from_vpga(2.0)), float(v_adc_from_vpga(-2.0))
    print(f"  Hysteresis (3.3 V * 10k / 3.3M) = {hyst*1e3:.1f} mV  (~{hyst / (VDDA/ADC_FS):.1f} LSB)")
    print(f"  Useful trigger window at the comparator (post-M4): {lo:.3f} .. {hi:.3f} V")
    print("  NOTE: STM32G4 DAC with output buffer is linear only from ~0.2 V to VREF+ - 0.2 V;")
    print("        the extreme 0.13-0.2 V / 3.1-3.21 V of the window are approximate.")
    results.append(("Hysteresis ~= 10 mV", abs(hyst - 0.010) < 0.0005))


def section_tolerance(results: list[tuple[str, bool]], runs: int) -> None:
    rng = np.random.default_rng(7)
    tol = 0.01

    def j(v):
        return v * (1 + rng.uniform(-tol, tol, runs))

    r6, r7, r8, r9 = j(R6), j(R7), j(R8), j(R9)
    vref = VDDA * r9 / (r8 + r9)
    v_lo = vref * (1 + r7 / r6) - (r7 / r6) * 2.0
    v_hi = vref * (1 + r7 / r6) + (r7 / r6) * 2.0
    v_mid = vref * (1 + r7 / r6)
    print(f"\n=== Resistor tolerance Monte-Carlo ({runs} runs, all 1 %) ===")
    print(f"  V_ADC(+2 V): min {v_lo.min()*1e3:.0f} mV  | V_ADC(-2 V): max {v_hi.max():.3f} V")
    print(f"  Mid-scale  : {v_mid.min():.4f} .. {v_mid.max():.4f} V  -> firmware offset cal at CH1 shorted")
    results += [
        ("Worst-case V_ADC(+2 V) stays above 0 V", v_lo.min() > 0.0),
        ("Worst-case V_ADC(-2 V) stays below 3.3 V", v_hi.max() < VDDA),
    ]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--mc", type=int, default=20000, help="Monte-Carlo runs (default 20000)")
    args = ap.parse_args(argv)

    results: list[tuple[str, bool]] = []
    section_mapping(results)
    section_ranges(results)
    section_rails(results)
    section_trigger(results)
    section_tolerance(results, args.mc)

    print("\n=== Checks ===")
    ok = True
    for name, passed in results:
        ok &= bool(passed)
        print(f"  [{'PASS' if passed else 'FAIL'}] {name}")
    print("\nRESULT:", "ALL CHECKS PASSED" if ok else "SOME CHECKS FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
