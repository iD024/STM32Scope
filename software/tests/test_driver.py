"""Tests for the SCPI driver, binary block / CRC handling and the demo instrument."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from stm32scope_gui.serial_driver import (  # noqa: E402
    ATTEN_10X_ACTUAL,
    AcquisitionWorker,
    DemoSignal,
    MockTransport,
    ScopeDriver,
    ScopeError,
    crc16_ccitt_false,
    measure,
    spectrum_dbv,
)


def make(signal: DemoSignal | None = None) -> ScopeDriver:
    return ScopeDriver(MockTransport(signal or DemoSignal(noise_v=0.0)))


def test_crc_check_value_matches_firmware():
    # Same check value as firmware/tests/test_scpi.c
    assert crc16_ccitt_false(b"123456789") == 0x29B1


def test_idn():
    assert make().idn().startswith("STM32SCOPE,STM32G474,V2.1")


def test_block_format_and_scaling():
    drv = make(DemoSignal("sine", 10_000, 1.0, 0.0, 0.0))
    drv.set_rate(1_000_000)
    fr = drv.get_frame()
    assert fr.codes.dtype == np.uint16 and fr.codes.size == 4096
    assert 1.95 < fr.volts.max() - fr.volts.min() < 2.05      # 1 V peak sine -> 2 Vpp
    m = measure(fr.volts, fr.rate_hz)
    assert m["freq"] == pytest.approx(10_000, rel=0.002)


def test_trigger_aligns_to_level_and_slope():
    drv = make(DemoSignal("sine", 5_000, 1.0, 0.0, 0.0))
    drv.set_rate(1_000_000)
    for slope in ("RISING", "FALLING"):
        drv.set_trigger(level_dac_v=drv.input_volts_to_dac(0.5, 1), slope=slope, mode="NORMAL", pos_pct=50)
        fr = drv.get_frame()
        assert fr.triggered
        i = fr.pre
        before, after = fr.volts[i - 3], fr.volts[i + 3]
        assert abs(fr.volts[i] - 0.5) < 0.05
        assert (after > before) if slope == "RISING" else (after < before)


def test_gain_changes_full_scale_and_clips():
    drv = make(DemoSignal("sine", 1_000, 0.5, 0.0, 0.0))
    drv.set_gain(10)                         # +/-0.2 V full scale -> 0.5 V sine clips
    fr = drv.get_frame()
    assert fr.codes.min() <= 200 and fr.codes.max() >= 3900
    drv.set_gain(1)
    fr = drv.get_frame()
    assert 0.95 < fr.volts.max() - fr.volts.min() < 1.05


def test_attenuator_factor_applied():
    drv = make(DemoSignal("sine", 1_000, 10.0, 0.0, 0.0))
    drv.atten = 10
    drv.t.atten = 10
    fr = drv.get_frame()
    assert 19.5 < fr.volts.max() - fr.volts.min() < 20.5
    assert drv.input_volts_to_dac(0.0, 1) == pytest.approx(1.6705)
    assert drv.atten_factor() == ATTEN_10X_ACTUAL


def test_crc_corruption_is_detected():
    drv = make()
    real_read = drv.t.read

    def corrupt(n, timeout):
        data = bytearray(real_read(n, timeout))
        if n == 8192:
            data[100] ^= 0xFF
        return bytes(data)

    drv.t.read = corrupt
    with pytest.raises(ScopeError, match="CRC"):
        drv.query_block("WAVE:GET? CH1")
    assert drv.crc_errors == 1


def test_rev2_channel_is_rejected():
    drv = make()
    drv.write("CH2:GAIN 2")
    assert drv.errors()[0].startswith("-241")


def test_spectrum_peak_and_level():
    rate, n = 1_000_000, 4096
    k = 205                                     # exact bin -> no scalloping
    f0 = k * rate / n
    t = np.arange(n) / rate
    v = 0.5 * np.sin(2 * np.pi * f0 * t)
    f, db = spectrum_dbv(v, rate, n, "Hann")
    assert f[np.argmax(db)] == pytest.approx(f0)
    assert db.max() == pytest.approx(20 * np.log10(0.5), abs=0.05)


def test_mcu_fft_block():
    drv = make(DemoSignal("sine", 50_000, 1.0, 0.0, 0.0))
    drv.set_fft_size(1024)
    db = drv.get_mcu_fft()
    assert db.size == 512 and db.dtype == np.float32


def test_worker_stops_and_joins():
    # Python 3.12 and older call Thread._stop() inside join(), so the worker must not reuse that name.
    w = AcquisitionWorker(make())
    w.start()
    w.stop()
    w.join(timeout=2.0)
    assert not w.is_alive()
