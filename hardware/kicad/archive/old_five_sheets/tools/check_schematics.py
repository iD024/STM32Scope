#!/usr/bin/env python3
"""
Independent checker for the generated STM32Scope KiCad schematics.

Parses the .kicad_sch files from scratch (it does not import the generator), rebuilds
connectivity from geometry (wire endpoints, pin positions, label anchors) and checks the
design constraints of docs/LIC_Project_Master_Current_Design.md:

  * files parse, every lib_id is embedded, every pin is wired or flagged no-connect
  * no dangling local labels; hierarchical labels match the root sheet pins
  * W25Q64 flash, USB and SWD pins are NC; every Rev 2 reserved pin is NC
  * exact purchased footprints for the critical ICs and axial THT resistors
  * OPA1679 channels C and D are unity-gain followers with +IN on AGND
  * key nets of the signal chain are connected as specified

    python hardware/kicad/tools/check_schematics.py      (exit code 0 = all good)
"""
from __future__ import annotations

import sys
from collections import defaultdict
from pathlib import Path

KICAD_DIR = Path(__file__).resolve().parent.parent
SUBSHEETS = ["01_MCU_Core.kicad_sch", "02_Power_Supply.kicad_sch", "03_Input_Switching.kicad_sch",
             "04_Analog_Channel.kicad_sch", "05_Hardware_Trigger.kicad_sch"]
FLASH_USB_SWD = {"PB0", "PB1", "PB10", "PB11", "PA6", "PA7", "PA11", "PA12", "PA13", "PA14"}
REV2_PINS = {"PC4", "PC10", "PC11", "PB3", "PB4", "PB5", "PB6", "PB12", "PB13", "PB15", "PA10", "PA15"}
REQUIRED_FP = {
    "OPA1679": "TSSOP-14", "OPA2350": "MSOP-8", "OPA320": "SOT-23-5", "MCP6561": "SOT-23-5",
    "LM2664": "SOT-23-6", "BAV199W": "SOT-323", "CD74HCT4052": "SOIC-16", "D_Zener": "SOT-23",
}

errors: list[str] = []


def err(msg: str) -> None:
    errors.append(msg)


# ----------------------------------------------------------------- s-expressions
def parse(text: str):
    tokens, i, n = [], 0, len(text)
    while i < n:
        c = text[i]
        if c in "()":
            tokens.append(c)
            i += 1
        elif c.isspace():
            i += 1
        elif c == '"':
            j, buf = i + 1, []
            while text[j] != '"':
                if text[j] == "\\":
                    j += 1
                buf.append(text[j])
                j += 1
            tokens.append(("s", "".join(buf)))
            i = j + 1
        else:
            j = i
            while j < n and not text[j].isspace() and text[j] not in "()":
                j += 1
            tokens.append(text[i:j])
            i = j
    stack, cur = [], []
    for t in tokens:
        if t == "(":
            stack.append(cur)
            cur = []
        elif t == ")":
            if not stack:
                raise ValueError("unbalanced ')'")
            done = cur
            cur = stack.pop()
            cur.append(done)
        else:
            cur.append(t[1] if isinstance(t, tuple) else t)
    if stack:
        raise ValueError("unbalanced '('")
    return cur[0]


def kids(node, tag):
    return [c for c in node if isinstance(c, list) and c and c[0] == tag]


def kid(node, tag):
    k = kids(node, tag)
    return k[0] if k else None


def prop(sym, name):
    for p in kids(sym, "property"):
        if p[1] == name:
            return p[2]
    return None


def pt(x, y):
    return (round(float(x), 2), round(float(y), 2))


# ----------------------------------------------------------------- per-sheet model
class Sheet:
    def __init__(self, path: Path):
        self.name = path.name
        self.tree = parse(path.read_text())
        self.libs = {s[1]: s for s in kids(kid(self.tree, "lib_symbols") or [], "symbol")}
        self.parent: dict = {}
        self.pins = []           # (ref, unit, num, name, lib_id, point)
        self.symbols = []
        self.labels = defaultdict(list)
        self.hlabels = defaultdict(list)
        self.nc_points = set()
        self.wire_points = set()
        self.power_at = {}
        self._load()

    def find(self, a):
        self.parent.setdefault(a, a)
        while self.parent[a] != a:
            self.parent[a] = self.parent[self.parent[a]]
            a = self.parent[a]
        return a

    def union(self, a, b):
        self.parent[self.find(a)] = self.find(b)

    def lib_pins(self, lib_id, unit):
        sym = self.libs.get(lib_id)
        if sym is None:
            err(f"{self.name}: lib_id {lib_id} not embedded in lib_symbols")
            return []
        base = lib_id.split(":")[-1]
        out = []
        for sub in kids(sym, "symbol"):
            parts = sub[1].rsplit("_", 2)
            if parts[0] != base or int(parts[1]) not in (0, unit):
                continue
            for p in kids(sub, "pin"):
                at = kid(p, "at")
                out.append((kid(p, "number")[1], kid(p, "name")[1], float(at[1]), float(at[2]), p[1]))
        return out

    def _load(self):
        t = self.tree
        for w in kids(t, "wire"):
            xy = kids(kid(w, "pts"), "xy")
            a, b = pt(xy[0][1], xy[0][2]), pt(xy[1][1], xy[1][2])
            self.wire_points |= {a, b}
            self.union(a, b)
        for nc in kids(t, "no_connect"):
            at = kid(nc, "at")
            self.nc_points.add(pt(at[1], at[2]))
        for lab in kids(t, "label"):
            at = kid(lab, "at")
            p = pt(at[1], at[2])
            self.labels[lab[1]].append(p)
            self.find(p)
        for lab in kids(t, "hierarchical_label"):
            at = kid(lab, "at")
            p = pt(at[1], at[2])
            self.hlabels[lab[1]].append(p)
            self.find(p)
        for s in kids(t, "symbol"):
            lib_id = kid(s, "lib_id")[1]
            at = kid(s, "at")
            x, y, rot = float(at[1]), float(at[2]), int(float(at[3]))
            unit = int(kid(s, "unit")[1])
            ref = prop(s, "Reference")
            self.symbols.append((ref, unit, lib_id, s))
            for num, name, px, py, etype in self.lib_pins(lib_id, unit):
                if rot != 0 and (px, py) != (0.0, 0.0):
                    err(f"{self.name}: {ref} rotated with off-origin pins (checker assumes rotation 0)")
                p = pt(x + px, y - py)
                self.pins.append((ref, unit, num, name, lib_id, p, etype))
                self.find(p)
                if ref.startswith("#PWR"):
                    self.power_at[p] = prop(s, "Value")
        # union same-name labels / power nets
        for group in list(self.labels.values()) + list(self.hlabels.values()):
            for p in group[1:]:
                self.union(group[0], p)
        by_power = defaultdict(list)
        for p, net in self.power_at.items():
            by_power[net].append(p)
        for group in by_power.values():
            for p in group[1:]:
                self.union(group[0], p)

    def net_name(self, point):
        root = self.find(point)
        names = set()
        for n, pts in list(self.labels.items()) + list(self.hlabels.items()):
            if any(self.find(p) == root for p in pts):
                names.add(n)
        for p, n in self.power_at.items():
            if self.find(p) == root:
                names.add(n)
        return names

    def pin_net(self, ref, num):
        for r, _u, n, _name, _lib, p, _t in self.pins:
            if r == ref and n == num:
                if p in self.nc_points:
                    return {"NC"}
                return self.net_name(p)
        err(f"{self.name}: pin {ref}.{num} not found")
        return set()


def check_sheet(sh: Sheet):
    for ref, unit, num, name, lib, p, etype in sh.pins:
        if ref.startswith("#"):
            continue
        if p not in sh.wire_points and p not in sh.nc_points:
            err(f"{sh.name}: {ref}.{num} ({name}) is neither wired nor flagged NC")
        if p in sh.wire_points and p in sh.nc_points:
            err(f"{sh.name}: {ref}.{num} has both a wire and a no-connect flag")
    for name, pts in sh.labels.items():
        if len(pts) < 2:
            err(f"{sh.name}: local label '{name}' is used only once (dangling net)")
    for ref, unit, lib_id, s in sh.symbols:
        base = lib_id.split(":")[-1]
        fp = prop(s, "Footprint") or ""
        if base in REQUIRED_FP and REQUIRED_FP[base] not in fp:
            err(f"{sh.name}: {ref} ({base}) footprint '{fp}' is not {REQUIRED_FP[base]}")
        if base == "D_Zener" and "SOT-23-" in fp:
            err(f"{sh.name}: {ref} footprint must be plain SOT-23")
        if base == "R" and not ref.startswith("#"):
            val = prop(s, "Value") or ""
            if "49.9k" in val:
                if "0603" not in fp:
                    err(f"{sh.name}: {ref} 49.9k must be the purchased 0603 part")
            elif "R_Axial" not in fp:
                err(f"{sh.name}: {ref} ({val}) must use an axial THT footprint (purchased parts)")


def main() -> int:
    root = Sheet(KICAD_DIR / "STM32Scope.kicad_sch")
    sheets = {n: Sheet(KICAD_DIR / n) for n in SUBSHEETS}

    # hierarchy
    sheet_nodes = {prop(s, "Sheetfile"): s for s in kids(root.tree, "sheet")}
    if set(sheet_nodes) != set(SUBSHEETS):
        err(f"root sheet references {sorted(sheet_nodes)}; expected {SUBSHEETS}")
    for name, node in sheet_nodes.items():
        pins = {p[1] for p in kids(node, "pin")}
        hl = set(sheets[name].hlabels) if name in sheets else set()
        if pins != hl:
            err(f"{name}: sheet pins {sorted(pins)} != hierarchical labels {sorted(hl)}")
    for name, pts in root.labels.items():
        if len(pts) != 2:
            err(f"root: label {name} appears {len(pts)}x (expected a pair)")

    for sh in sheets.values():
        check_sheet(sh)

    # MCU pin constraints
    mcu = sheets["01_MCU_Core.kicad_sch"]
    active = {}
    for ref, _u, num, name, lib, p, _t in mcu.pins:
        if ref not in ("P1", "P2"):
            continue
        mcu_pin = name.split("/")[0]
        is_nc = p in mcu.nc_points
        if mcu_pin in FLASH_USB_SWD and not is_nc:
            err(f"MCU: {ref}-{num} {mcu_pin} is flash/USB/SWD and must be NC")
        if mcu_pin in REV2_PINS and not is_nc:
            err(f"MCU: {ref}-{num} {mcu_pin} is Rev 2 reserved and must be NC in Rev 1")
        if not is_nc:
            active[mcu_pin] = mcu.net_name(p)
    expect = {"PA1": "CH1_ADC_IN", "PA4": "V_TRG_DAC_OUT", "PA5": "V_CAL_DAC_OUT", "PA8": "CH1_TRIG_IN",
              "PB7": "PGA_CH1_S0", "PB9": "PGA_CH1_S1"}
    for pin, net in expect.items():
        if net not in active.get(pin, set()):
            err(f"MCU: {pin} should carry {net}, found {active.get(pin)}")
    if not REV2_PINS <= {n.split('/')[0] for r, _u, _n, n, *_ in mcu.pins if r in ('P1', 'P2')}:
        err("MCU: some Rev 2 pins are missing from the header symbols")

    # Analog channel facts
    an = sheets["04_Analog_Channel.kicad_sch"]
    checks = [
        ("U1", "10", {"AGND"}), ("U1", "12", {"AGND"}),             # OPA1679 C/D +IN to AGND
        ("U1", "3", {"BUF_IN"}), ("U1", "5", {"AGND"}),
        ("U6", "10", {"PGA_CH1_S0"}), ("U6", "9", {"PGA_CH1_S1"}), ("U6", "16", {"+5V_A"}), ("U6", "7", {"-5V_A"}),
        ("U6", "13", {"PGA_OUT"}), ("D401", "2", {"+5V_A"}), ("D401", "1", {"-5V_A"}), ("D401", "3", {"BUF_IN"}),
        ("U2", "7", {"CH1_LS_OUT"}), ("U2", "5", {"VREF_BUF"}), ("R417", "2", {"CH1_ADC_IN"}),
        ("U1", "4", {"+5V_A"}), ("U1", "11", {"-5V_A"}), ("U2", "8", {"+3.3V_A"}), ("U3", "4", {"AGND"}),
    ]
    for ref, num, want in checks:
        got = an.pin_net(ref, num)
        if not want <= got:
            err(f"Analog: {ref}.{num} expected {want}, got {got}")
    for out_pin, inv_pin in (("8", "9"), ("14", "13")):            # followers: OUT tied to -IN
        a, b = an.pin_net("U1", out_pin), an.pin_net("U1", inv_pin)
        if not a or a != b:
            err(f"Analog: OPA1679 OUT {out_pin} and -IN {inv_pin} must share a net ({a} vs {b})")

    trg = sheets["05_Hardware_Trigger.kicad_sch"]
    for ref, num, want in (("U7", "4", {"V_TRG_DAC_OUT"}), ("U7", "1", {"CH1_TRIG_IN"}), ("U7", "3", {"TRG_INP"})):
        if not want <= trg.pin_net(ref, num):
            err(f"Trigger: {ref}.{num} expected {want}, got {trg.pin_net(ref, num)}")

    pwr = sheets["02_Power_Supply.kicad_sch"]
    for ref, num, want in (("U8", "2", {"-5V_A"}), ("U8", "5", {"+5V_A"}), ("C206", "1", {"AGND"}),
                           ("C206", "2", {"-5V_A"}), ("NT1", "1", {"AGND"}), ("NT1", "2", {"DGND"})):
        if not want <= pwr.pin_net(ref, num):
            err(f"Power: {ref}.{num} expected {want}, got {pwr.pin_net(ref, num)}")

    n_parts = sum(len({(r, u) for r, u, _l, _s in sh.symbols if not r.startswith("#")}) for sh in sheets.values())
    n_pins = sum(sum(1 for p in sh.pins if not p[0].startswith("#")) for sh in sheets.values())
    if errors:
        print(f"{len(errors)} problem(s):")
        for e in errors:
            print("  -", e)
        return 1
    print(f"OK: 6 schematic files, {n_parts} symbol units, {n_pins} pins checked; "
          f"MCU active pins: {', '.join(sorted(active))}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
