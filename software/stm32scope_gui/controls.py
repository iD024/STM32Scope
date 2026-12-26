"""Front-panel controls: acquisition, channel, trigger, FFT, demo signal and measurements."""
from __future__ import annotations

import math

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSlider,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from .serial_driver import ATTEN_10X_ACTUAL, GAINS, RATES, RECORD_LEN, DemoSignal

FULL_SCALE_1X = {1: 2.0, 2: 1.0, 5: 0.4, 10: 0.2}


def eng(value: float, unit: str, digits: int = 4) -> str:
    """Engineering notation: 0.00123 V -> '1.23 mV'."""
    if value is None or (isinstance(value, float) and (math.isnan(value) or math.isinf(value))):
        return "---"
    if value == 0:
        return f"0 {unit}"
    prefixes = [(1e9, "G"), (1e6, "M"), (1e3, "k"), (1, ""), (1e-3, "m"), (1e-6, "µ"), (1e-9, "n")]
    a = abs(value)
    for scale, p in prefixes:
        if a >= scale:
            return f"{value / scale:.{digits}g} {p}{unit}"
    return f"{value / 1e-9:.{digits}g} n{unit}"


class ControlPanel(QWidget):
    # acquisition
    run_stop_clicked = Signal()
    single_clicked = Signal()
    rate_changed = Signal(int)
    # channel
    gain_changed = Signal(int)
    atten_changed = Signal(int)
    # trigger
    trigger_level_changed = Signal(float)       # volts at the BNC
    trigger_slope_changed = Signal(str)
    trigger_mode_changed = Signal(str)
    trigger_pos_changed = Signal(int)
    force_clicked = Signal()
    # spectrum
    fft_changed = Signal()
    # demo
    demo_changed = Signal()
    # connection
    connect_clicked = Signal(str)

    def __init__(self, demo: bool, ports: list[tuple[str, str]] | None = None, parent=None):
        super().__init__(parent)
        self.demo = demo
        lay = QVBoxLayout(self)
        lay.setContentsMargins(6, 6, 6, 6)
        lay.addWidget(self._build_connection(ports or []))
        lay.addWidget(self._build_acquisition())
        lay.addWidget(self._build_channel())
        lay.addWidget(self._build_trigger())
        lay.addWidget(self._build_fft())
        if demo:
            lay.addWidget(self._build_demo())
        lay.addWidget(self._build_measurements())
        lay.addStretch(1)
        self.setMinimumWidth(270)

    # ------------------------------------------------------------------ groups
    def _build_connection(self, ports) -> QGroupBox:
        g = QGroupBox("Connection")
        h = QHBoxLayout(g)
        if self.demo:
            lbl = QLabel("<b>DEMO MODE</b> - synthetic signals, no hardware")
            lbl.setStyleSheet("color: #e0a030")
            lbl.setWordWrap(True)
            h.addWidget(lbl)
            self.port_combo = None
        else:
            self.port_combo = QComboBox()
            for dev, desc in ports:
                self.port_combo.addItem(f"{dev}  ({desc})", dev)
            btn = QPushButton("Connect")
            btn.clicked.connect(lambda: self.connect_clicked.emit(self.port_combo.currentData() or ""))
            h.addWidget(self.port_combo, 1)
            h.addWidget(btn)
        return g

    def _build_acquisition(self) -> QGroupBox:
        g = QGroupBox("Acquisition")
        f = QFormLayout(g)
        row = QHBoxLayout()
        self.run_btn = QPushButton("Stop")
        self.run_btn.setCheckable(False)
        self.run_btn.clicked.connect(self.run_stop_clicked)
        self.single_btn = QPushButton("Single")
        self.single_btn.clicked.connect(self.single_clicked)
        row.addWidget(self.run_btn)
        row.addWidget(self.single_btn)
        f.addRow(row)

        self.rate_combo = QComboBox()
        for r in RATES:
            self.rate_combo.addItem(eng(r, "Sa/s", 3), r)
        self.rate_combo.setCurrentIndex(RATES.index(1_000_000))
        self.rate_combo.currentIndexChanged.connect(self._on_rate)
        f.addRow("Sample rate", self.rate_combo)
        self.timebase_lbl = QLabel()
        f.addRow("Record", self.timebase_lbl)
        self._on_rate()
        return g

    def _build_channel(self) -> QGroupBox:
        g = QGroupBox("CH1")
        f = QFormLayout(g)
        self.gain_combo = QComboBox()
        for gval in GAINS:
            self.gain_combo.addItem(f"{gval}x", gval)
        self.gain_combo.currentIndexChanged.connect(self._on_gain)
        f.addRow("PGA gain", self.gain_combo)

        self.atten_combo = QComboBox()
        self.atten_combo.addItem("1:1", 1)
        self.atten_combo.addItem("10:1", 10)
        self.atten_combo.setToolTip("Must match the SW2 rocker switch on the board. "
                                    f"10:1 uses the measured ratio {ATTEN_10X_ACTUAL:.3f}.")
        self.atten_combo.currentIndexChanged.connect(self._on_gain)
        f.addRow("SW2 atten.", self.atten_combo)
        self.range_lbl = QLabel()
        f.addRow("Full scale", self.range_lbl)
        note = QLabel("SW1 (AC / GND / DC) is the manual rocker on the board.")
        note.setWordWrap(True)
        note.setStyleSheet("color: grey; font-size: 9pt")
        f.addRow(note)
        self._update_range()
        return g

    def _build_trigger(self) -> QGroupBox:
        g = QGroupBox("Trigger")
        f = QFormLayout(g)
        self.level_spin = QDoubleSpinBox()
        self.level_spin.setDecimals(3)
        self.level_spin.setRange(-25.0, 25.0)
        self.level_spin.setSingleStep(0.01)
        self.level_spin.setSuffix(" V")
        self.level_spin.valueChanged.connect(self.trigger_level_changed)
        f.addRow("Level", self.level_spin)

        self.slope_combo = QComboBox()
        self.slope_combo.addItems(["RISING", "FALLING"])
        self.slope_combo.currentTextChanged.connect(self.trigger_slope_changed)
        f.addRow("Slope", self.slope_combo)

        self.mode_combo = QComboBox()
        self.mode_combo.addItems(["AUTO", "NORMAL", "SINGLE"])
        self.mode_combo.currentTextChanged.connect(self.trigger_mode_changed)
        f.addRow("Mode", self.mode_combo)

        self.pos_slider = QSlider(Qt.Horizontal)
        self.pos_slider.setRange(0, 100)
        self.pos_slider.setValue(50)
        self.pos_slider.valueChanged.connect(self.trigger_pos_changed)
        f.addRow("Pre-trig %", self.pos_slider)

        force = QPushButton("Force trigger")
        force.clicked.connect(self.force_clicked)
        f.addRow(force)
        return g

    def _build_fft(self) -> QGroupBox:
        g = QGroupBox("Spectrum")
        f = QFormLayout(g)
        self.fft_size = QComboBox()
        for n in (1024, 2048, 4096):
            self.fft_size.addItem(str(n), n)
        self.fft_size.setCurrentIndex(2)
        self.fft_window = QComboBox()
        self.fft_window.addItems(["Hann", "Blackman-Harris", "Flat-top", "Rectangular"])
        self.fft_avg = QSpinBox()
        self.fft_avg.setRange(1, 64)
        self.fft_avg.setValue(1)
        self.fft_logx = QCheckBox("Log frequency axis")
        self.fft_peak = QCheckBox("Peak hold")
        self.fft_mcu = QCheckBox("Use on-board FFT (dBFS)")
        self.fft_mcu.setToolTip("CMSIS-DSP RFFT computed on the STM32 (FFT:GET?)")
        for w in (self.fft_size, self.fft_window):
            w.currentIndexChanged.connect(self.fft_changed)
        self.fft_avg.valueChanged.connect(self.fft_changed)
        for w in (self.fft_logx, self.fft_peak, self.fft_mcu):
            w.toggled.connect(self.fft_changed)
        f.addRow("Points", self.fft_size)
        f.addRow("Window", self.fft_window)
        f.addRow("Averages", self.fft_avg)
        f.addRow(self.fft_logx)
        f.addRow(self.fft_peak)
        f.addRow(self.fft_mcu)
        return g

    def _build_demo(self) -> QGroupBox:
        g = QGroupBox("Demo signal (at BNC)")
        f = QFormLayout(g)
        self.demo_wave = QComboBox()
        self.demo_wave.addItems(list(DemoSignal.WAVEFORMS))
        self.demo_freq = QDoubleSpinBox()
        self.demo_freq.setRange(1.0, 500_000.0)
        self.demo_freq.setDecimals(1)
        self.demo_freq.setValue(1000.0)
        self.demo_freq.setSuffix(" Hz")
        self.demo_amp = QDoubleSpinBox()
        self.demo_amp.setRange(0.0, 25.0)
        self.demo_amp.setDecimals(3)
        self.demo_amp.setValue(1.0)
        self.demo_amp.setSuffix(" Vpk")
        self.demo_noise = QDoubleSpinBox()
        self.demo_noise.setRange(0.0, 2.0)
        self.demo_noise.setDecimals(3)
        self.demo_noise.setValue(0.01)
        self.demo_noise.setSuffix(" Vrms")
        self.demo_wave.currentIndexChanged.connect(self.demo_changed)
        for w in (self.demo_freq, self.demo_amp, self.demo_noise):
            w.valueChanged.connect(self.demo_changed)
        f.addRow("Waveform", self.demo_wave)
        f.addRow("Frequency", self.demo_freq)
        f.addRow("Amplitude", self.demo_amp)
        f.addRow("Noise", self.demo_noise)
        return g

    def _build_measurements(self) -> QGroupBox:
        g = QGroupBox("Measurements")
        f = QFormLayout(g)
        self.meas = {}
        for key, label in (("vpp", "Vpp"), ("vrms", "Vrms (AC)"), ("vmean", "Mean"), ("vmin", "Min"),
                           ("vmax", "Max"), ("freq", "Frequency"), ("period", "Period"), ("duty", "Duty"),
                           ("fft_peak", "FFT peak")):
            lbl = QLabel("---")
            lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)
            lbl.setStyleSheet("font-family: monospace")
            self.meas[key] = lbl
            f.addRow(label, lbl)
        return g

    # ------------------------------------------------------------------ helpers
    def _on_rate(self) -> None:
        r = self.rate_combo.currentData()
        self.timebase_lbl.setText(f"{RECORD_LEN} pts = {eng(RECORD_LEN / r, 's', 3)}")
        self.rate_changed.emit(int(r))

    def _on_gain(self) -> None:
        self._update_range()
        self.gain_changed.emit(self.gain())
        self.atten_changed.emit(self.atten())

    def _update_range(self) -> None:
        fs = FULL_SCALE_1X[self.gain()] * (ATTEN_10X_ACTUAL if self.atten() == 10 else 1.0)
        self.range_lbl.setText(f"±{fs:.3g} V")

    def gain(self) -> int:
        return int(self.gain_combo.currentData())

    def atten(self) -> int:
        return int(self.atten_combo.currentData())

    def rate(self) -> int:
        return int(self.rate_combo.currentData())

    def set_running(self, running: bool) -> None:
        self.run_btn.setText("Stop" if running else "Run")
        self.run_btn.setStyleSheet("background:#3a7d44; color:white" if running else "background:#9c2f2f; color:white")

    def demo_signal(self) -> DemoSignal:
        return DemoSignal(self.demo_wave.currentText(), self.demo_freq.value(), self.demo_amp.value(),
                          0.0, self.demo_noise.value())

    def show_measurements(self, m: dict, fft_peak: tuple[float, float] | None) -> None:
        self.meas["vpp"].setText(eng(m["vpp"], "V"))
        self.meas["vrms"].setText(eng(m["vrms"], "V"))
        self.meas["vmean"].setText(eng(m["vmean"], "V"))
        self.meas["vmin"].setText(eng(m["vmin"], "V"))
        self.meas["vmax"].setText(eng(m["vmax"], "V"))
        f = m.get("freq", math.nan)
        self.meas["freq"].setText(eng(f, "Hz", 6))
        self.meas["period"].setText(eng(1 / f, "s") if f and not math.isnan(f) else "---")
        d = m.get("duty", math.nan)
        self.meas["duty"].setText("---" if math.isnan(d) else f"{d:.1f} %")
        if fft_peak:
            self.meas["fft_peak"].setText(f"{eng(fft_peak[0], 'Hz', 5)} @ {fft_peak[1]:.1f} dB")
        else:
            self.meas["fft_peak"].setText("---")
