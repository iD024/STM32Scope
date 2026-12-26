#!/usr/bin/env python3
"""
STM32Scope host application.

    python main.py --demo                       # no hardware: synthetic sine/square/noisy signals
    python main.py --demo --waveform square --freq 5000
    python main.py --port /dev/ttyACM0          # real board (Windows: --port COM5)
    python main.py                              # auto-picks the first STM32 VCP
"""
from __future__ import annotations

import argparse
import sys
import time

from stm32scope_gui.serial_driver import DemoSignal, ScopeError, list_serial_ports, open_driver


def parse_args(argv=None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description="STM32Scope oscilloscope and FFT GUI")
    ap.add_argument("--demo", action="store_true",
                    help="run without hardware using a simulated instrument and synthetic waveforms")
    ap.add_argument("--port", help="serial port of the board (e.g. /dev/ttyACM0 or COM5)")
    ap.add_argument("--waveform", choices=DemoSignal.WAVEFORMS, default="sine", help="demo waveform")
    ap.add_argument("--freq", type=float, default=1000.0, help="demo signal frequency in Hz")
    ap.add_argument("--amplitude", type=float, default=1.0, help="demo signal amplitude in V peak")
    ap.add_argument("--noise", type=float, default=0.01, help="demo noise in V RMS")
    ap.add_argument("--list-ports", action="store_true", help="list serial ports and exit")
    ap.add_argument("--run-seconds", type=float, default=0.0,
                    help="quit automatically after N seconds and print frame statistics (smoke test)")
    return ap.parse_args(argv)


def main(argv=None) -> int:
    args = parse_args(argv)
    if args.list_ports:
        for dev, desc in list_serial_ports():
            print(f"{dev}\t{desc}")
        return 0

    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication

    from stm32scope_gui.main_window import MainWindow

    app = QApplication(sys.argv[:1])
    app.setApplicationName("STM32Scope")

    driver = None
    if args.demo:
        sig = DemoSignal(args.waveform, args.freq, args.amplitude, 0.0, args.noise)
        driver = open_driver(None, demo=True, signal=sig)
    elif args.port or list_serial_ports():
        try:
            driver = open_driver(args.port, demo=False)
        except (ScopeError, OSError) as e:
            print(f"warning: {e}; pick a port in the Connection panel", file=sys.stderr)

    win = MainWindow(driver, demo=args.demo)
    if args.demo:
        win.panel.demo_wave.setCurrentText(args.waveform)
        win.panel.demo_freq.setValue(args.freq)
        win.panel.demo_amp.setValue(args.amplitude)
        win.panel.demo_noise.setValue(args.noise)
    win.show()

    if args.run_seconds > 0:
        t0 = time.monotonic()

        def finish():
            dt = time.monotonic() - t0
            print(f"smoke test: {win.frames_shown} frames in {dt:.1f} s "
                  f"({win.frames_shown / dt:.1f} fps), CRC errors: "
                  f"{win.driver.crc_errors if win.driver else 'n/a'}")
            win.close()
            app.quit()

        QTimer.singleShot(int(args.run_seconds * 1000), finish)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
