#!/usr/bin/env python3
"""
Check the finished schematic and PCB. Exit code 0 = all good.

    python3 hardware/kicad/tools/check_design.py

1. KiCad's electrical check (ERC) and board check (DRC, incl. schematic = PCB) must report nothing.
2. The wiring KiCad reads from the drawing must equal the table in gen_schematics.py.
3. FACTS: pins copied by hand from the datasheets / the WeAct drawing, not from the generator.
4. The socket pads must be where the real module has its pins.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import gen_schematics as gen  # noqa: E402

SCH, PCB = HERE.parent / "STM32Scope.kicad_sch", HERE.parent / "STM32Scope.kicad_pcb"
A, D, P5, N5, V3 = "GND_ANALOG", "GND_DIGITAL", "+5V_CLEAN", "-5V", "+3.3V"
FACTS = {
    # WeAct STM32G474 Long Type V1.0, both rows counted from the USB end
    "P1": {1: D, 2: D, 3: "+5V_USB", 4: "+5V_USB", 10: "TRIGGER_TO_STM32", 22: "GAIN_SELECT_0", 23: "GAIN_SELECT_1", 24: D},
    "P2": {1: D, 2: D, 3: V3, 4: V3, 14: "TEST_SIGNAL", 15: "TRIGGER_LEVEL", 18: "SIGNAL_TO_STM32", 23: V3, 24: D},
    "U1": {4: P5, 11: N5, 3: "PROTECTED_INPUT", 5: A, 10: A, 12: A},                        # OPA1679 TSSOP-14: V+ 4, V- 11
    "U2": {8: V3, 4: A, 5: "SHIFT_REF"}, "U3": {8: V3, 4: A},                               # OPA2350 MSOP-8: V+ 8, V- 4
    "U4": {5: V3, 2: A, 3: "SHIFT_REF_RAW"},                                                # OPA320 DBV: V+ 5, V- 2, +IN 3
    "U6": {16: P5, 7: N5, 8: A, 6: A, 10: "GAIN_SELECT_0", 9: "GAIN_SELECT_1", 13: "AMPLIFIED_SIGNAL",
           12: "GAIN_1X", 14: "GAIN_2X", 15: "GAIN_5X", 11: "GAIN_10X"},                    # CD74HCT4052: A0-A3 = 12, 14, 15, 11
    "U7": {5: V3, 2: A, 3: "TRIGGER_COMPARE", 4: "TRIGGER_LEVEL", 1: "TRIGGER_TO_STM32"},   # MCP6561-OT
    "U8": {1: A, 2: N5, 4: P5, 5: P5, 6: "PUMP_CAP_PLUS", 3: "PUMP_CAP_MINUS"},             # LM2664: SD (4) to V+ = running
    "D401": {1: N5, 2: P5, 3: "PROTECTED_INPUT"},                                           # BAV199W: A1, K2, common
    "DZ1": {3: P5, 1: A}, "DZ2": {3: A, 1: N5},                                             # BZX84: A 1, K 3
    "C206": {1: A, 2: N5},                                                                  # tantalum + to ground
    "R201": {1: V3, 2: "+3.3V_REF"}, "R409": {1: "+3.3V_REF"},
}
USED_MODULE_PINS = {ref: set(FACTS[ref]) for ref in ("P1", "P2")}
problems: list[str] = []


def sh(*a):
    return subprocess.run([str(x) for x in a], capture_output=True, text=True)


def pcb_pads():
    """(ref, pad) -> (net, x, y) in board millimetres, read from the PCB file through KiCad's own Python."""
    code = ("import pcbnew,json,sys;b=pcbnew.LoadBoard(sys.argv[1]);m=pcbnew.ToMM;"
            "print(json.dumps([[f.GetReference(),p.GetNumber(),p.GetNetname().lstrip('/'),m(p.GetPosition().x),m(p.GetPosition().y)]"
            " for f in b.GetFootprints() for p in f.Pads()]))")
    out = sh("/usr/bin/python3", "-c", code, PCB).stdout.strip().splitlines()[-1]
    return {(r, n): (net, x, y) for r, n, net, x, y in json.loads(out)}


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp, ThreadPoolExecutor() as pool:
        t = Path(tmp)
        jobs = [pool.submit(sh, "kicad-cli", "sch", "erc", "--severity-all", "--format", "json", "-o", t / "erc.json", SCH),
                pool.submit(sh, "kicad-cli", "pcb", "drc", "--severity-all", "--schematic-parity", "--format", "json", "-o", t / "drc.json", PCB),
                pool.submit(sh, "kicad-cli", "sch", "export", "netlist", "--format", "kicadxml", "-o", t / "n.xml", SCH)]
        pads = pool.submit(pcb_pads)
        for j in jobs:
            j.result()
        erc = [v for s in json.loads((t / "erc.json").read_text())["sheets"] for v in s["violations"]]
        drc = json.loads((t / "drc.json").read_text())
        root = ET.parse(t / "n.xml").getroot()
        pads = pads.result()
    for v in erc + drc["violations"] + drc["unconnected_items"] + drc.get("schematic_parity", []):
        problems.append(f"KiCad: {v['type']}: {v['description']}")

    drawn = {n.get("name").lstrip("/"): {f"{x.get('ref')}.{x.get('pin')}" for x in n.findall("node")} for n in root.find("nets")
             if not n.get("name").startswith("unconnected")}
    table = gen.netlist()
    for name in sorted(set(drawn) | set(table)):
        if drawn.get(name) != table.get(name):
            problems.append(f"net {name}: drawing {sorted(drawn.get(name, []))} != table {sorted(table.get(name, []))}")

    for ref, pins in FACTS.items():
        for num, want in pins.items():
            got = pads.get((ref, str(num)), ("missing",))[0]
            if got != want:
                problems.append(f"PCB: {ref} pin {num} is on '{got}', datasheet says '{want}'")
    for ref, used in USED_MODULE_PINS.items():
        for num in range(1, 25):
            if num not in used and not re.match(r"unconnected", pads[(ref, str(num))][0]):
                problems.append(f"PCB: {ref} pin {num} must stay unconnected")

    # seen from the top with USB pointing down: 3V3 row (P2) left, 5V row (P1) 15.24 mm to its right, pin 1 at the bottom
    for num in range(1, 25):
        (_, xl, yl), (_, xr, yr) = pads[("P2", str(num))], pads[("P1", str(num))]
        if abs(xr - xl - 15.24) > 0.01 or abs(yl - yr) > 0.01 or abs(pads[("P2", "1")][2] - yl - 2.54 * (num - 1)) > 0.01:
            problems.append(f"PCB: socket pin {num} does not match the module")

    if problems:
        print(f"{len(problems)} problem(s):", *problems, sep="\n  - ")
        return 1
    print(f"OK: ERC 0, DRC 0, {len(table)} nets match, {sum(map(len, FACTS.values()))} datasheet pins correct, sockets fit the module")
    return 0


if __name__ == "__main__":
    sys.exit(main())
