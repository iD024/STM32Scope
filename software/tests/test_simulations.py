"""The design-verification scripts must run cleanly and confirm every spec claim."""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "simulations" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod  # dataclasses resolve annotations through sys.modules
    spec.loader.exec_module(mod)
    return mod


def test_filter_sim_passes():
    assert _load("filter_sim").main(["--mc", "50"]) == 0


def test_level_shifter_check_passes():
    assert _load("level_shifter_check").main(["--mc", "2000"]) == 0
