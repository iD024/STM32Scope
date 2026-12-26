"""
USB CDC SCPI driver for STM32Scope Rev 1, plus a byte-level mock instrument for --demo.

The mock (MockTransport) speaks the same SCPI dialect as the firmware and returns the
same binary blocks (``#48192<data><CRC16>\\n``), so demo mode exercises the real
parsing / CRC / scaling code paths of the GUI, not a shortcut.

Protocol summary (see firmware/Core/Inc/scpi_parser.h for the full list):
    WAVE:PRE?      -> FMT=U16,NPTS=4096,RATE=..,PRE=..,FRAME=..,TRIGD=..,GAIN=..,VPC=..,MID=..,VREF=..
    WAVE:GET? CH1  -> #48192 + 4096 x uint16 little-endian + CRC16 (LE) + '\\n'
CRC is CRC-16/CCITT-FALSE (poly 0x1021, init 0xFFFF) over the payload only.
"""
from __future__ import annotations

import math
import queue
import threading
import time
from dataclasses import dataclass, field

import numpy as np

# ---------------------------------------------------------------------------
# Constants mirrored from the hardware / firmware
# ---------------------------------------------------------------------------
VREF = 3.3
ADC_MAX = 4095
LS_VMID = 1.6705          # level shifter output at 0 V input
LS_K = 0.76923            # R7/R6 = 10k/13k
RECORD_LEN = 4096
GAINS = (1, 2, 5, 10)
GAIN_ACTUAL = {1: 1.007, 2: 2.007, 5: 4.997, 10: 10.007}   # Rf + 70 R Ron over 10 k
ATTEN_10X_ACTUAL = 10.273  # 6x150k + (100k || 3.3M bias) - see simulations/level_shifter_check.py
RATES = (10_000, 20_000, 50_000, 100_000, 200_000, 500_000, 1_000_000, 2_000_000)
IDN_PREFIX = "STM32SCOPE"


class ScopeError(RuntimeError):
    """Raised for transport errors, timeouts and CRC failures."""


# ---------------------------------------------------------------------------
# CRC-16/CCITT-FALSE
# ---------------------------------------------------------------------------
def _make_crc_table() -> list[int]:
    table = []
    for i in range(256):
        crc = i << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) if (crc & 0x8000) else (crc << 1)
        table.append(crc & 0xFFFF)
    return table


_CRC_TABLE = _make_crc_table()


def crc16_ccitt_false(data: bytes | bytearray | memoryview, crc: int = 0xFFFF) -> int:
    tbl = _CRC_TABLE
    for b in bytes(data):
        crc = ((crc << 8) & 0xFFFF) ^ tbl[((crc >> 8) ^ b) & 0xFF]
    return crc


# ---------------------------------------------------------------------------
# Transports
# ---------------------------------------------------------------------------
class Transport:
    """Byte pipe: write() commands, read() responses."""

    def write(self, data: bytes) -> None:
        raise NotImplementedError

    def read(self, n: int, timeout: float) -> bytes:
        """Read exactly n bytes or raise ScopeError on timeout."""
        raise NotImplementedError

    def readline(self, timeout: float) -> bytes:
        raise NotImplementedError

    def reset_input(self) -> None:
        pass

    def close(self) -> None:
        pass


class SerialTransport(Transport):
    def __init__(self, port: str, timeout: float = 1.0):
        import serial  # pyserial, imported lazily so demo mode works without it

        # Baud rate is ignored by USB CDC but pyserial needs a value.
        self._ser = serial.Serial(port, baudrate=115200, timeout=timeout, write_timeout=timeout)
        self._ser.dtr = True
        self.port = port

    def write(self, data: bytes) -> None:
        self._ser.write(data)

    def read(self, n: int, timeout: float) -> bytes:
        self._ser.timeout = timeout
        buf = bytearray()
        deadline = time.monotonic() + timeout
        while len(buf) < n:
            chunk = self._ser.read(n - len(buf))
            if chunk:
                buf += chunk
            elif time.monotonic() > deadline:
                raise ScopeError(f"timeout: got {len(buf)} of {n} bytes")
        return bytes(buf)

    def readline(self, timeout: float) -> bytes:
        self._ser.timeout = timeout
        line = self._ser.readline()
        if not line.endswith(b"\n"):
            raise ScopeError("timeout waiting for reply line")
        return line

    def reset_input(self) -> None:
        self._ser.reset_input_buffer()

    def close(self) -> None:
        self._ser.close()


def list_serial_ports() -> list[tuple[str, str]]:
    """(device, description) for every serial port; STM32 VCPs first."""
    try:
        from serial.tools import list_ports
    except ImportError:
        return []
    ports = []
    for p in list_ports.comports():
        desc = p.description or ""
        if p.vid == 0x0483:
            desc = f"STM32 VCP - {desc}"
        ports.append((p.device, desc))
    ports.sort(key=lambda x: not x[1].startswith("STM32"))
    return ports


# ---------------------------------------------------------------------------
# Mock instrument
# ---------------------------------------------------------------------------
@dataclass
class DemoSignal:
    waveform: str = "sine"      # sine | square | triangle | noisy | am | pulse
    freq_hz: float = 1_000.0
    amplitude_v: float = 1.0    # peak, at the BNC
    offset_v: float = 0.0
    noise_v: float = 0.01       # RMS input-referred noise

    WAVEFORMS = ("sine", "square", "triangle", "noisy", "am", "pulse")

    def sample(self, t: np.ndarray, rng: np.random.Generator) -> np.ndarray:
        ph = 2 * np.pi * self.freq_hz * t
        a = self.amplitude_v
        w = self.waveform
        if w == "square":
            y = a * np.sign(np.sin(ph))
        elif w == "triangle":
            y = a * (2 / np.pi) * np.arcsin(np.sin(ph))
        elif w == "noisy":
            y = a * (np.sin(ph) + 0.2 * np.sin(3 * ph + 0.4) + 0.08 * np.sin(5 * ph)) / 1.2
            y = y + rng.normal(0.0, 0.05 * a, t.size)
        elif w == "am":
            y = a * (0.6 + 0.4 * np.sin(2 * np.pi * self.freq_hz / 20 * t)) * np.sin(ph)
        elif w == "pulse":
            frac = (self.freq_hz * t) % 1.0
            y = np.where(frac < 0.1, a, -a * 0.1)
        else:
            y = a * np.sin(ph)
        return y + self.offset_v + rng.normal(0.0, self.noise_v, t.size)


class MockTransport(Transport):
    """Software model of the Rev 1 instrument behind a byte-stream interface."""

    def __init__(self, signal: DemoSignal | None = None, seed: int = 0):
        self.signal = signal or DemoSignal()
        self.atten = 1               # position of the (manual) SW2 switch
        self._rng = np.random.default_rng(seed)
        self._out = bytearray()
        self._lock = threading.Lock()
        self._t0 = 0.0
        self.rate = 1_000_000
        self.gain = 1
        self.trig_level_v = LS_VMID
        self.trig_slope = 0
        self.trig_mode = 0
        self.trig_pos = 50
        self.fft_size = 4096
        self.running = True
        self.frame_count = 0
        self._frame = np.full(RECORD_LEN, 2073, dtype=np.uint16)
        self._triggered = False
        self._pending_pre = False
        self._errors: list[int] = []

    # -- analog front-end model ------------------------------------------------
    def _afe_codes(self, v_in: np.ndarray) -> np.ndarray:
        atten = ATTEN_10X_ACTUAL if self.atten == 10 else 1.0
        v_buf = np.clip(v_in / atten, -5.6, 5.6)             # BAV199W clamp to the rails
        v_pga = np.clip(-GAIN_ACTUAL[self.gain] * v_buf, -3.9, 4.0)  # OPA1679 swing on -4.87 V
        v_adc = np.clip(LS_VMID - LS_K * v_pga, 0.0, VREF)
        codes = v_adc / VREF * ADC_MAX + self._rng.normal(0.0, 0.7, v_in.size)
        return np.clip(np.round(codes), 0, ADC_MAX).astype(np.uint16)

    def _acquire(self) -> None:
        if not self.running:
            return
        pre = RECORD_LEN * self.trig_pos // 100
        span = RECORD_LEN * 3
        self._t0 += self._rng.uniform(0.5, 1.5) * span / self.rate
        t = self._t0 + np.arange(span) / self.rate
        codes = self._afe_codes(self.signal.sample(t, self._rng))

        # Hardware comparator in the post-M4 (ADC) domain with ~10 mV hysteresis
        v = codes.astype(float) / ADC_MAX * VREF
        lvl, hyst = self.trig_level_v, 0.010
        if self.trig_slope == 0:
            armed = v < lvl - hyst
            fire = v > lvl
        else:
            armed = v > lvl + hyst
            fire = v < lvl
        # A sample fires the trigger if the comparator was re-armed (crossed the
        # hysteresis band) more recently than it last fired.
        ar = np.arange(span)
        last_armed = np.maximum.accumulate(np.where(armed, ar, -1))
        last_fire = np.maximum.accumulate(np.where(fire, ar, -1))
        last_fire_prev = np.concatenate(([-1], last_fire[:-1]))
        valid = fire & (last_armed >= 0) & (last_armed > last_fire_prev)
        valid[:pre] = False
        valid[span - (RECORD_LEN - pre):] = False
        hits = np.flatnonzero(valid)
        idx = int(hits[0]) if hits.size else None
        if idx is None:
            if self.trig_mode == 1 or self.trig_mode == 2:  # NORMAL/SINGLE: keep last frame
                return
            idx = pre                                       # AUTO: untriggered frame
            self._triggered = False
        else:
            self._triggered = True
        self._frame = codes[idx - pre: idx - pre + RECORD_LEN].copy()
        self.frame_count += 1
        if self.trig_mode == 2:
            self.running = False

    # -- SCPI ------------------------------------------------------------------
    def _vpc(self) -> float:
        return (VREF / ADC_MAX) / (LS_K * GAIN_ACTUAL[self.gain])

    def _reply(self, text: str) -> None:
        self._out += text.encode() + b"\n"

    def _block(self, payload: bytes) -> None:
        crc = crc16_ccitt_false(payload)
        n = str(len(payload))
        self._out += f"#{len(n)}{n}".encode() + payload + bytes([crc & 0xFF, crc >> 8]) + b"\n"

    def _execute(self, line: str) -> None:
        for part in line.split(";"):
            part = part.strip()
            if not part:
                continue
            hdr, _, arg = part.partition(" ")
            hdr = hdr.upper().lstrip(":")
            arg = arg.strip().upper()
            try:
                self._dispatch(hdr, arg)
            except (ValueError, KeyError):
                self._errors.append(-224)

    def _dispatch(self, hdr: str, arg: str) -> None:  # noqa: C901 - flat command table
        if hdr.startswith("CH2"):
            self._errors.append(-241)
        elif hdr == "*IDN?":
            self._reply("STM32SCOPE,STM32G474,V2.1,FW1.0 (DEMO)")
        elif hdr == "*RST":
            self.__init__(self.signal)
        elif hdr in ("ACQ:START", "ACQUIRE:START"):
            self.running = True
        elif hdr in ("ACQ:STOP", "ACQUIRE:STOP"):
            self.running = False
        elif hdr == "ACQ:RATE":
            self.rate = int(min(max(float(arg.rstrip("HZ")), 1e3), 2e6))
        elif hdr == "ACQ:RATE?":
            self._reply(str(self.rate))
        elif hdr == "ACQ:STATE?":
            self._reply("ARMED" if self.running else "STOPPED")
        elif hdr == "CH1:GAIN":
            g = int(float(arg))
            if g not in GAINS:
                raise ValueError
            self.gain = g
        elif hdr == "CH1:GAIN?":
            self._reply(str(self.gain))
        elif hdr in ("TRIG:LEVEL", "TRIG:LEV"):
            self.trig_level_v = min(max(float(arg.rstrip("V")), 0.13), 3.21)
        elif hdr in ("TRIG:LEVEL?", "TRIG:LEV?"):
            self._reply(f"{self.trig_level_v:.4f}")
        elif hdr == "TRIG:SLOPE":
            self.trig_slope = 1 if arg.startswith("FALL") or arg.startswith("NEG") else 0
        elif hdr == "TRIG:MODE":
            self.trig_mode = {"AUTO": 0, "NORMAL": 1, "NORM": 1, "SINGLE": 2, "SING": 2}[arg]
            if self.trig_mode == 2:
                self.running = True
        elif hdr == "TRIG:POS":
            self.trig_pos = int(min(max(float(arg), 0), 100))
        elif hdr == "TRIG:FORCE":
            pass
        elif hdr == "WAVE:PRE?":
            self._acquire()
            self._pending_pre = True
            self._reply(
                f"FMT=U16,NPTS={RECORD_LEN},RATE={self.rate},PRE={RECORD_LEN * self.trig_pos // 100},"
                f"FRAME={self.frame_count},TRIGD={int(self._triggered)},GAIN={self.gain},"
                f"VPC={self._vpc():.7g},MID={LS_VMID / VREF * ADC_MAX:.2f},VREF={VREF:.3f}")
        elif hdr == "WAVE:GET?":
            if arg not in ("", "CH1"):
                self._errors.append(-241)
                return
            if not self._pending_pre:
                self._acquire()
            self._pending_pre = False
            self._block(self._frame.astype("<u2").tobytes())
        elif hdr == "FFT:SIZE":
            self.fft_size = int(arg)
        elif hdr == "FFT:GET?":
            n = self.fft_size
            x = (self._frame[:n].astype(float) - self._frame[:n].mean()) * np.hanning(n)
            mag = np.abs(np.fft.rfft(x))[: n // 2] / (2047.5 * n / 4)
            self._block((20 * np.log10(np.maximum(mag, 1e-9))).astype("<f4").tobytes())
        elif hdr in ("CAL:DAC", "CAL:TONE", "CAL:ZERO", "*CLS"):
            pass
        elif hdr == "SYST:ERR?":
            e = self._errors.pop(0) if self._errors else 0
            self._reply(f'{e},"{"No error" if e == 0 else "Error"}"')
        else:
            self._errors.append(-113)

    # -- Transport interface -----------------------------------------------------
    def write(self, data: bytes) -> None:
        with self._lock:
            for line in data.decode(errors="replace").splitlines():
                self._execute(line)

    def read(self, n: int, timeout: float) -> bytes:
        with self._lock:
            if len(self._out) < n:
                raise ScopeError(f"timeout: got {len(self._out)} of {n} bytes")
            data = bytes(self._out[:n])
            del self._out[:n]
            return data

    def readline(self, timeout: float) -> bytes:
        with self._lock:
            i = self._out.find(b"\n")
            if i < 0:
                raise ScopeError("timeout waiting for reply line")
            line = bytes(self._out[: i + 1])
            del self._out[: i + 1]
            return line

    def reset_input(self) -> None:
        with self._lock:
            self._out.clear()


# ---------------------------------------------------------------------------
# High-level driver
# ---------------------------------------------------------------------------
@dataclass
class Frame:
    codes: np.ndarray            # raw ADC codes (uint16)
    volts: np.ndarray            # input-referred volts (attenuator applied)
    time_s: np.ndarray           # seconds relative to the trigger point
    rate_hz: float
    pre: int
    frame_no: int
    triggered: bool
    gain: int
    vpc: float
    mid: float
    preamble: dict = field(default_factory=dict)


def parse_preamble(line: str) -> dict:
    out = {}
    for item in line.strip().split(","):
        k, _, v = item.partition("=")
        out[k.strip().upper()] = v.strip()
    return out


class ScopeDriver:
    """Thread-safe SCPI client."""

    def __init__(self, transport: Transport, timeout: float = 1.0):
        self.t = transport
        self.timeout = timeout
        self.lock = threading.RLock()
        self.atten = 1               # host-side knowledge of the SW2 position
        self.crc_errors = 0

    # -- primitives
    def write(self, cmd: str) -> None:
        with self.lock:
            self.t.write(cmd.encode() + b"\n")

    def query(self, cmd: str) -> str:
        with self.lock:
            self.t.write(cmd.encode() + b"\n")
            return self.t.readline(self.timeout).decode(errors="replace").strip()

    def query_block(self, cmd: str) -> bytes:
        """Send a query that returns '#<n><len><payload><crc16 LE>\\n' and verify the CRC."""
        with self.lock:
            self.t.write(cmd.encode() + b"\n")
            head = self.t.read(2, self.timeout)
            if head[:1] != b"#" or not head[1:2].isdigit():
                self.t.reset_input()
                raise ScopeError(f"bad block header {head!r}")
            nd = int(head[1:2])
            length = int(self.t.read(nd, self.timeout))
            payload = self.t.read(length, self.timeout + length / 500_000)
            tail = self.t.read(3, self.timeout)
            crc_rx = tail[0] | (tail[1] << 8)
            if crc16_ccitt_false(payload) != crc_rx or tail[2:3] != b"\n":
                self.crc_errors += 1
                self.t.reset_input()
                raise ScopeError("CRC mismatch on binary block")
            return payload

    def close(self) -> None:
        with self.lock:
            self.t.close()

    # -- instrument API
    def idn(self) -> str:
        return self.query("*IDN?")

    def errors(self) -> list[str]:
        out = []
        for _ in range(10):
            e = self.query("SYST:ERR?")
            if e.startswith("0,"):
                break
            out.append(e)
        return out

    def run(self) -> None:
        self.write("ACQ:START")

    def stop(self) -> None:
        self.write("ACQ:STOP")

    def set_rate(self, hz: int) -> int:
        self.write(f"ACQ:RATE {int(hz)}")
        return int(self.query("ACQ:RATE?"))

    def set_gain(self, gain: int) -> None:
        if gain not in GAINS:
            raise ValueError(f"gain must be one of {GAINS}")
        self.write(f"CH1:GAIN {gain}")

    def set_trigger(self, level_dac_v: float | None = None, slope: str | None = None,
                    mode: str | None = None, pos_pct: int | None = None) -> None:
        with self.lock:
            if level_dac_v is not None:
                self.write(f"TRIG:LEVEL {min(max(level_dac_v, 0.13), 3.21):.4f}")
            if slope is not None:
                self.write(f"TRIG:SLOPE {slope.upper()}")
            if mode is not None:
                self.write(f"TRIG:MODE {mode.upper()}")
            if pos_pct is not None:
                self.write(f"TRIG:POS {int(pos_pct)}")

    def force_trigger(self) -> None:
        self.write("TRIG:FORCE")

    def set_fft_size(self, n: int) -> None:
        self.write(f"FFT:SIZE {int(n)}")

    def atten_factor(self) -> float:
        return ATTEN_10X_ACTUAL if self.atten == 10 else 1.0

    def input_volts_to_dac(self, v_in: float, gain: int) -> float:
        """Trigger level at the BNC -> comparator threshold (post-M4 volts)."""
        v_buf = v_in / self.atten_factor()
        return LS_VMID + LS_K * GAIN_ACTUAL[gain] * v_buf

    def get_frame(self) -> Frame:
        with self.lock:
            pre = parse_preamble(self.query("WAVE:PRE?"))
            raw = self.query_block("WAVE:GET? CH1")
        codes = np.frombuffer(raw, dtype="<u2").copy()
        rate = float(pre.get("RATE", 1e6))
        p = int(pre.get("PRE", len(codes) // 2))
        vpc = float(pre.get("VPC", (VREF / ADC_MAX) / LS_K))
        mid = float(pre.get("MID", LS_VMID / VREF * ADC_MAX))
        volts = (codes.astype(np.float64) - mid) * vpc * self.atten_factor()
        t = (np.arange(codes.size) - p) / rate
        return Frame(codes, volts, t, rate, p, int(pre.get("FRAME", 0)), pre.get("TRIGD", "0") == "1",
                     int(pre.get("GAIN", 1)), vpc, mid, pre)

    def get_mcu_fft(self) -> np.ndarray:
        return np.frombuffer(self.query_block("FFT:GET? CH1"), dtype="<f4").copy()


def open_driver(port: str | None, demo: bool, signal: DemoSignal | None = None) -> ScopeDriver:
    if demo:
        return ScopeDriver(MockTransport(signal))
    if not port:
        ports = list_serial_ports()
        if not ports:
            raise ScopeError("no serial ports found (use --demo to try the GUI without hardware)")
        port = ports[0][0]
    drv = ScopeDriver(SerialTransport(port))
    drv.t.reset_input()
    idn = drv.idn()
    if not idn.startswith(IDN_PREFIX):
        drv.close()
        raise ScopeError(f"{port}: unexpected *IDN? reply {idn!r}")
    return drv


# ---------------------------------------------------------------------------
# Background acquisition
# ---------------------------------------------------------------------------
class AcquisitionWorker(threading.Thread):
    """Pulls frames as fast as the link allows and hands the newest to the GUI."""

    def __init__(self, driver: ScopeDriver, max_fps: float = 60.0):
        super().__init__(daemon=True, name="scope-acq")
        self.driver = driver
        self.frames: queue.Queue[Frame] = queue.Queue(maxsize=2)
        self.errors: queue.Queue[str] = queue.Queue()
        self._stop_event = threading.Event()
        self._paused = threading.Event()
        self.min_period = 1.0 / max_fps
        self.fps = 0.0
        self._last_frame_no = -1

    def stop(self) -> None:
        self._stop_event.set()

    def pause(self, paused: bool) -> None:
        if paused:
            self._paused.set()
        else:
            self._paused.clear()

    def run(self) -> None:
        t_last = time.monotonic()
        n = 0
        while not self._stop_event.is_set():
            t0 = time.monotonic()
            if self._paused.is_set():
                time.sleep(0.05)
                continue
            try:
                fr = self.driver.get_frame()
                if fr.frame_no != self._last_frame_no:
                    self._last_frame_no = fr.frame_no
                    if self.frames.full():
                        try:
                            self.frames.get_nowait()
                        except queue.Empty:
                            pass
                    self.frames.put_nowait(fr)
                    n += 1
            except ScopeError as e:
                self.errors.put(str(e))
                time.sleep(0.1)
            except Exception as e:  # serial port unplugged etc.
                self.errors.put(f"{type(e).__name__}: {e}")
                time.sleep(0.5)
            now = time.monotonic()
            if now - t_last >= 1.0:
                self.fps = n / (now - t_last)
                n, t_last = 0, now
            dt = time.monotonic() - t0
            if dt < self.min_period:
                time.sleep(self.min_period - dt)


# ---------------------------------------------------------------------------
# Host-side measurements (also used by tests)
# ---------------------------------------------------------------------------
def measure(volts: np.ndarray, rate_hz: float) -> dict[str, float]:
    v = np.asarray(volts, dtype=float)
    vmin, vmax = float(v.min()), float(v.max())
    mean = float(v.mean())
    pp = vmax - vmin
    out = {"vpp": pp, "vmin": vmin, "vmax": vmax, "vmean": mean,
           "vrms": float(np.sqrt(np.mean((v - mean) ** 2))), "freq": math.nan, "duty": math.nan}
    if pp <= 0:
        return out
    hyst = 0.05 * pp
    lo, hi = mean - hyst, mean + hyst
    state = 0
    crossings = []
    cand = None
    for i in range(1, v.size):
        if v[i] < lo:
            state, cand = -1, None
        elif state == -1:
            if v[i - 1] < mean <= v[i]:
                cand = (i - 1) + (mean - v[i - 1]) / (v[i] - v[i - 1])
            if v[i] > hi and cand is not None:
                crossings.append(cand)
                state = 1
    if len(crossings) >= 2:
        out["freq"] = (len(crossings) - 1) * rate_hz / (crossings[-1] - crossings[0])
        seg = v[int(crossings[0]): int(crossings[-1])]
        out["duty"] = float(np.mean(seg > mean) * 100) if seg.size else math.nan
    return out


WINDOWS = {
    "Hann": np.hanning,
    "Blackman-Harris": lambda n: (0.35875 - 0.48829 * np.cos(2 * np.pi * np.arange(n) / n)
                                  + 0.14128 * np.cos(4 * np.pi * np.arange(n) / n)
                                  - 0.01168 * np.cos(6 * np.pi * np.arange(n) / n)),
    "Flat-top": lambda n: (0.21557895 - 0.41663158 * np.cos(2 * np.pi * np.arange(n) / n)
                           + 0.277263158 * np.cos(4 * np.pi * np.arange(n) / n)
                           - 0.083578947 * np.cos(6 * np.pi * np.arange(n) / n)
                           + 0.006947368 * np.cos(8 * np.pi * np.arange(n) / n)),
    "Rectangular": np.ones,
}


def spectrum_dbv(volts: np.ndarray, rate_hz: float, n: int, window: str = "Hann") -> tuple[np.ndarray, np.ndarray]:
    """Single-sided amplitude spectrum in dBV (peak) with coherent-gain correction."""
    x = np.asarray(volts[:n], dtype=float)
    x = x - x.mean()
    w = WINDOWS.get(window, np.hanning)(x.size)
    amp = np.abs(np.fft.rfft(x * w)) * 2.0 / np.sum(w)
    f = np.fft.rfftfreq(x.size, 1.0 / rate_hz)
    return f, 20 * np.log10(np.maximum(amp, 1e-9))
