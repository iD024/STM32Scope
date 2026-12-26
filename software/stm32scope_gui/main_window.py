"""Main window: live oscilloscope view (top) and real-time FFT spectrum (bottom)."""
from __future__ import annotations

import queue
import time

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QDockWidget, QMainWindow, QMessageBox, QScrollArea, QSplitter

from .controls import ControlPanel, eng
from .serial_driver import (
    AcquisitionWorker,
    Frame,
    MockTransport,
    ScopeDriver,
    ScopeError,
    list_serial_ports,
    measure,
    open_driver,
    spectrum_dbv,
)

TRACE_COLOR = "#f2d13a"
FFT_COLOR = "#3ab8f2"
TRIG_COLOR = "#ff6a3d"


class MainWindow(QMainWindow):
    def __init__(self, driver: ScopeDriver | None, demo: bool):
        super().__init__()
        self.setWindowTitle("STM32Scope Rev 1 - Oscilloscope & FFT" + ("  [DEMO]" if demo else ""))
        self.resize(1400, 860)
        self.demo = demo
        self.driver: ScopeDriver | None = None
        self.worker: AcquisitionWorker | None = None
        self.running = True
        self.last_frame: Frame | None = None
        self.fft_avg: np.ndarray | None = None
        self.fft_hold: np.ndarray | None = None
        self.frames_shown = 0
        self.gui_fps = 0.0
        self._fps_t = time.monotonic()
        self._fps_n = 0

        pg.setConfigOptions(antialias=False, background="#101418", foreground="#c8ccd0")
        self._build_plots()
        self.panel = ControlPanel(demo, [] if demo else list_serial_ports())
        scroll = QScrollArea()
        scroll.setWidget(self.panel)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setMinimumWidth(self.panel.minimumSizeHint().width() + 24)
        dock = QDockWidget("Controls", self)
        dock.setWidget(scroll)
        dock.setFeatures(QDockWidget.DockWidgetMovable | QDockWidget.DockWidgetFloatable)
        self.addDockWidget(Qt.RightDockWidgetArea, dock)
        self._wire_controls()
        self.panel.set_running(True)

        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(15)   # GUI refresh, ~60 Hz max; data rate set by the link

        if driver is not None:
            self.attach(driver)

    # ------------------------------------------------------------------ layout
    def _build_plots(self) -> None:
        split = QSplitter(Qt.Vertical)
        self.scope = pg.PlotWidget(title="CH1")
        self.scope.showGrid(x=True, y=True, alpha=0.25)
        self.scope.setLabel("bottom", "Time from trigger", units="s")
        self.scope.setLabel("left", "Voltage", units="V")
        self.scope.setClipToView(True)
        self.trace = self.scope.plot(pen=pg.mkPen(TRACE_COLOR, width=1.5))
        self.trig_line = pg.InfiniteLine(angle=0, movable=True, pen=pg.mkPen(TRIG_COLOR, width=1, style=Qt.DashLine),
                                         label="T {value:.3f} V", labelOpts={"color": TRIG_COLOR, "position": 0.03})
        self.trig_line.sigPositionChangeFinished.connect(self._on_trig_line_dragged)
        self.scope.addItem(self.trig_line)
        self.t0_line = pg.InfiniteLine(angle=90, movable=False, pen=pg.mkPen(TRIG_COLOR, width=1, style=Qt.DotLine))
        self.scope.addItem(self.t0_line)

        self.fft = pg.PlotWidget(title="Spectrum")
        self.fft.showGrid(x=True, y=True, alpha=0.25)
        self.fft.setLabel("bottom", "Frequency", units="Hz")
        self.fft.setLabel("left", "Amplitude", units="dBV")
        self.fft_curve = self.fft.plot(pen=pg.mkPen(FFT_COLOR, width=1))
        self.fft_hold_curve = self.fft.plot(pen=pg.mkPen("#7a7a7a", width=1))
        self.fft_hold_curve.setZValue(-1)   # peak hold behind the live trace
        self.fft_marker = pg.ScatterPlotItem(size=9, brush=pg.mkBrush(TRIG_COLOR))
        self.fft.addItem(self.fft_marker)

        split.addWidget(self.scope)
        split.addWidget(self.fft)
        split.setSizes([520, 340])
        self.setCentralWidget(split)

    def _wire_controls(self) -> None:
        p = self.panel
        p.run_stop_clicked.connect(self._on_run_stop)
        p.single_clicked.connect(self._on_single)
        p.rate_changed.connect(lambda r: self._cmd(lambda d: d.set_rate(r)))
        p.gain_changed.connect(self._on_gain_atten)
        p.atten_changed.connect(lambda _a: self._on_gain_atten())
        p.trigger_level_changed.connect(self._on_trig_level)
        p.trigger_slope_changed.connect(lambda s: self._cmd(lambda d: d.set_trigger(slope=s)))
        p.trigger_mode_changed.connect(self._on_trig_mode)
        p.trigger_pos_changed.connect(lambda v: self._cmd(lambda d: d.set_trigger(pos_pct=v)))
        p.force_clicked.connect(lambda: self._cmd(lambda d: d.force_trigger()))
        p.fft_changed.connect(self._on_fft_changed)
        p.demo_changed.connect(self._on_demo_changed)
        p.connect_clicked.connect(self._on_connect)

    # ------------------------------------------------------------------ device
    def attach(self, driver: ScopeDriver) -> None:
        self.detach()
        self.driver = driver
        p = self.panel
        try:
            driver.set_rate(p.rate())
            driver.set_gain(p.gain())
            driver.atten = p.atten()
            driver.set_trigger(level_dac_v=driver.input_volts_to_dac(p.level_spin.value(), p.gain()),
                               slope=p.slope_combo.currentText(), mode=p.mode_combo.currentText(),
                               pos_pct=p.pos_slider.value())
            driver.set_fft_size(p.fft_size.currentData())
            driver.run()
            self.statusBar().showMessage(f"Connected: {driver.idn()}")
        except ScopeError as e:
            self.statusBar().showMessage(f"Device error: {e}")
        self.worker = AcquisitionWorker(driver)
        self.worker.start()

    def detach(self) -> None:
        if self.worker:
            self.worker.stop()
            self.worker.join(timeout=1.0)
            self.worker = None
        if self.driver:
            try:
                self.driver.close()
            except Exception:
                pass
            self.driver = None

    def _cmd(self, fn) -> None:
        if self.driver is None:
            return
        try:
            fn(self.driver)
        except (ScopeError, ValueError, OSError) as e:
            self.statusBar().showMessage(f"Command failed: {e}", 4000)

    # ------------------------------------------------------------------ handlers
    def _on_connect(self, port: str) -> None:
        try:
            self.attach(open_driver(port or None, demo=False))
        except (ScopeError, OSError) as e:
            QMessageBox.warning(self, "Connection failed", str(e))

    def _on_run_stop(self) -> None:
        self.running = not self.running
        self._cmd(lambda d: d.run() if self.running else d.stop())
        if self.worker:
            self.worker.pause(not self.running)
        self.panel.set_running(self.running)

    def _on_single(self) -> None:
        self.running = True
        self.panel.mode_combo.setCurrentText("SINGLE")
        if self.worker:
            self.worker.pause(False)
        self.panel.set_running(True)

    def _on_trig_mode(self, mode: str) -> None:
        self._cmd(lambda d: d.set_trigger(mode=mode))
        if mode == "SINGLE":
            self._cmd(lambda d: d.run())

    def _on_gain_atten(self, *_):
        p = self.panel
        if self.driver:
            self.driver.atten = p.atten()
            self._cmd(lambda d: d.set_gain(p.gain()))
            self._on_trig_level(p.level_spin.value())
        if isinstance(getattr(self.driver, "t", None), MockTransport):
            self.driver.t.atten = p.atten()     # in demo the "switch" follows the GUI
        self.fft_avg = self.fft_hold = None

    def _on_trig_level(self, v_in: float) -> None:
        # setValue only emits sigPositionChanged (updates the label), not ...ChangeFinished,
        # so this does not loop back into _on_trig_line_dragged.
        self.trig_line.setValue(v_in)
        p = self.panel
        self._cmd(lambda d: d.set_trigger(level_dac_v=d.input_volts_to_dac(v_in, p.gain())))

    def _on_trig_line_dragged(self) -> None:
        self.panel.level_spin.setValue(float(self.trig_line.value()))

    def _on_fft_changed(self) -> None:
        self.fft_avg = self.fft_hold = None
        self.fft.setLogMode(x=self.panel.fft_logx.isChecked(), y=False)
        self.fft.setLabel("left", "Amplitude", units="dBFS" if self.panel.fft_mcu.isChecked() else "dBV")
        self._cmd(lambda d: d.set_fft_size(self.panel.fft_size.currentData()))

    def _on_demo_changed(self) -> None:
        if self.driver and isinstance(self.driver.t, MockTransport):
            with self.driver.lock:
                self.driver.t.signal = self.panel.demo_signal()
            self.fft_avg = self.fft_hold = None

    # ------------------------------------------------------------------ refresh
    def _tick(self) -> None:
        if self.worker is None:
            return
        while True:
            try:
                msg = self.worker.errors.get_nowait()
            except queue.Empty:
                break
            self.statusBar().showMessage(msg, 3000)
        try:
            fr = self.worker.frames.get_nowait()
        except queue.Empty:
            return
        self.last_frame = fr
        self._draw_scope(fr)
        self._draw_fft(fr)
        self.frames_shown += 1
        self._fps_n += 1
        now = time.monotonic()
        if now - self._fps_t >= 1.0:
            self.gui_fps = self._fps_n / (now - self._fps_t)
            self._fps_n, self._fps_t = 0, now

    def _draw_scope(self, fr: Frame) -> None:
        self.trace.setData(fr.time_s, fr.volts)
        state = "TRIG'D" if fr.triggered else "AUTO"
        crc = f"   CRC err {self.driver.crc_errors}" if self.driver and self.driver.crc_errors else ""
        # Status goes in the title: a TextItem inside the plot would join auto-range.
        self.scope.setTitle(f"CH1   {state}   {eng(fr.rate_hz, 'Sa/s', 3)}   gain {fr.gain}x   "
                            f"frame {fr.frame_no}   {self.gui_fps:4.1f} fps{crc}")

    def _draw_fft(self, fr: Frame) -> None:
        p = self.panel
        n = int(p.fft_size.currentData())
        if p.fft_mcu.isChecked() and self.driver is not None:
            try:
                db = self.driver.get_mcu_fft()
            except ScopeError:
                return
            f = np.arange(db.size) * fr.rate_hz / (2 * db.size)
        else:
            f, db = spectrum_dbv(fr.volts, fr.rate_hz, n, p.fft_window.currentText())
        navg = p.fft_avg.value()
        if navg > 1:
            lin = 10 ** (db / 20)
            if self.fft_avg is None or self.fft_avg.shape != lin.shape:
                self.fft_avg = lin
            else:
                self.fft_avg += (lin - self.fft_avg) / navg
            db = 20 * np.log10(np.maximum(self.fft_avg, 1e-9))
        if p.fft_peak.isChecked():
            self.fft_hold = db.copy() if self.fft_hold is None or self.fft_hold.shape != db.shape \
                else np.maximum(self.fft_hold, db)
            self.fft_hold_curve.setData(f[1:], self.fft_hold[1:])
        else:
            self.fft_hold_curve.clear()
        self.fft_curve.setData(f[1:], db[1:])   # skip the DC bin (log axis friendly)

        k = int(np.argmax(db[3:]) + 3) if db.size > 4 else 0
        peak = None
        if 0 < k < db.size - 1:
            a, b, c = db[k - 1], db[k], db[k + 1]
            den = a - 2 * b + c
            delta = 0.5 * (a - c) / den if abs(den) > 1e-12 else 0.0
            peak = ((k + delta) * (f[1] - f[0]), b - 0.25 * (a - c) * delta)
            x = np.log10(peak[0]) if p.fft_logx.isChecked() and peak[0] > 0 else peak[0]
            self.fft_marker.setData([x], [peak[1]])
        self.panel.show_measurements(measure(fr.volts, fr.rate_hz), peak)

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt naming
        self.timer.stop()
        self.detach()
        super().closeEvent(event)
