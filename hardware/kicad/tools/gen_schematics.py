#!/usr/bin/env python3
"""
Draw the STM32Scope schematic (ONE page), its symbol library and the parts list.

    python3 hardware/kicad/tools/gen_schematics.py      # writes STM32Scope.kicad_sch, .kicad_sym, BOM
    python3 hardware/kicad/tools/check_design.py        # verifies schematic and PCB

BOXES below is the single source for parts and connections. draw() only places them; the checker
reads the drawing back through KiCad and compares it with BOXES, pin by pin.
"""
from __future__ import annotations

import csv
import json
import uuid
from dataclasses import dataclass, field
from pathlib import Path

HERE = Path(__file__).resolve().parent
KICAD_DIR = HERE.parent
BOM_DIR = KICAD_DIR.parent / "bom"
PROJECT = "STM32Scope"
LIB = "STM32Scope"
DATE = "2026-12-26"
REV = "Rev 1.1"
NS = uuid.UUID("5c0be5c0-2d1f-4b7e-9a51-3a7e5c0be5c0")
GRID = 2.54
SUPPLY_NETS = ("+5V_USB", "+5V_CLEAN", "-5V", "+3.3V", "+3.3V_REF")
GROUND_NETS = ("GND_ANALOG", "GND_DIGITAL")


def uid(*key) -> str:
    return str(uuid.uuid5(NS, "/".join(str(k) for k in key)))


def q(s: str) -> str:
    return '"' + str(s).replace("\\", "\\\\").replace('"', '\\"') + '"'


def f(v: float) -> str:
    s = f"{v:.4f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


# ============================================================================
# Purchased stock (V2.1 section 6) - single source for footprints and the BOM
# ============================================================================
@dataclass
class Stock:
    key: str
    value: str
    mpn: str
    sku: str
    footprint: str
    qty_purchased: int | str
    package: str
    block: str
    note: str = ""


R_AX_0207 = "Resistor_THT:R_Axial_DIN0207_L6.3mm_D2.5mm_P10.16mm_Horizontal"
R_AX_0204 = "Resistor_THT:R_Axial_DIN0204_L3.6mm_D1.6mm_P7.62mm_Horizontal"
R_AX_0309 = "Resistor_THT:R_Axial_DIN0309_L9.0mm_D3.2mm_P12.70mm_Horizontal"

STOCK = {s.key: s for s in [
    Stock("WEACT", "WeAct STM32G474CEU6 Long Type V1.0", "WeAct STM32G474CEU6 Long V1.0", "R191377", "(plugs into P1/P2)", 1, "2x 24-pin 2.54 mm", "M8"),
    Stock("OPA1679", "OPA1679IPWR", "OPA1679IPWR", "R225939", "Package_SO:TSSOP-14_4.4x5mm_P0.65mm", 1, "TSSOP-14", "M2/M3"),
    Stock("OPA2350", "OPA2350EA/250", "OPA2350EA/250", "R201961", "Package_SO:MSOP-8_3x3mm_P0.65mm", 2, "MSOP-8", "M4/M5"),
    Stock("OPA320", "OPA320AIDBVR", "OPA320AIDBVR", "R239374", "Package_TO_SOT_SMD:SOT-23-5", 1, "SOT-23-5", "M4"),
    Stock("MCP6022", "MCP6022T-E/ST", "MCP6022T-E/ST", "R194770", "Package_SO:TSSOP-8_4.4x3mm_P0.65mm", 1, "TSSOP-8", "Spare", "Spare / aux, not placed in Rev 1"),
    Stock("HCT4052", "CD74HCT4052M96", "CD74HCT4052M96", "1090335", "Package_SO:SOIC-16_3.9x9.9mm_P1.27mm", 1, "SOIC-16", "M3"),
    Stock("MCP6561", "MCP6561T-E/OT", "MCP6561T-E/OT", "R111045", "Package_TO_SOT_SMD:SOT-23-5", 1, "SOT-23-5", "M7A"),
    Stock("LM2664", "LM2664M6/NOPB", "LM2664M6/NOPB", "R213484", "Package_TO_SOT_SMD:SOT-23-6", 2, "SOT-23-6", "M0", "1 placed + 1 spare"),
    Stock("BAV199W", "BAV199W", "BAV199W", "R193070", "Package_TO_SOT_SMD:SOT-323_SC-70", 10, "SOT-323", "M2"),
    Stock("BZX84", "BZX84-C5V6", "BZX84-C5V6,215", "R155482", "Package_TO_SOT_SMD:SOT-23", 10, "SOT-23", "M0"),
    Stock("RLS103", "RLS-103-A3", "RLS-103-A3", "R133072", "Connector_PinHeader_2.54mm:PinHeader_1x03_P2.54mm_Vertical", 2, "Panel rocker, 3-pin THT (wired)", "M1"),
    Stock("L10U", "10uH 1A", "10uH 1A radial", "1142152", "Inductor_THT:L_Radial_D6.0mm_P4.00mm", 1, "Radial 6x8 mm", "M0"),
    Stock("C100N", "100nF 50V X7R", "TCC0402X7R104J500AT", "R148998", "Capacitor_SMD:C_0402_1005Metric", 50, "0402", "Global"),
    Stock("C470N", "0.47uF 16V", "MC0603X474K160CT", "1547240", "Capacitor_SMD:C_0603_1608Metric", 10, "0603", "M1/M0"),
    Stock("C10U", "10uF 25V X7R", "CL31B106KAHNNNE", "1544920", "Capacitor_SMD:C_1206_3216Metric", 2, "1206", "M0"),
    Stock("C22U", "22uF 10V X7R", "GRM21BZ71A226ME15L", "R233496", "Capacitor_SMD:C_0805_2012Metric", 1, "0805", "M0"),
    Stock("C4U7", "4.7uF 50V X5R", "0805X475K500NT", "R136796", "Capacitor_SMD:C_0805_2012Metric", 10, "0805", "M0"),
    Stock("CTANT", "10uF 16V Tantalum", "10uF 16V tantalum DIP", "1089857", "Capacitor_THT:CP_Radial_Tantal_D5.0mm_P2.50mm", 1, "Radial THT", "M0"),
    Stock("C10N", "10nF 50V C0G", "GRM3195C1H103JA01D", "R180184", "Capacitor_SMD:C_1206_3216Metric", 5, "1206", "Spare", "Bypass/filter spares, not placed"),
    Stock("C470P", "470pF 25V C0G", "885012007038", "R120704", "Capacitor_SMD:C_0805_2012Metric", 10, "0805", "M5"),
    Stock("C180P", "180pF 50V C0G", "MC0805N181J500CT", "R109498", "Capacitor_SMD:C_0805_2012Metric", 10, "0805", "M1/M5"),
    Stock("C15P", "15pF 50V C0G", "CC0805JRNPO9BN150", "R109768", "Capacitor_SMD:C_0805_2012Metric", 10, "0805", "M1"),
    Stock("R150K", "150k 1% 0.6W", "MF0207FTE52-150K", "R203021", R_AX_0207, 10, "Axial THT DIN0207", "M1"),
    Stock("R100K", "100k 0.25W", "Metal film 100k 0.25W", "582231", R_AX_0207, 25, "Axial THT DIN0207", "M1/M3"),
    Stock("R49K9", "49.9k 1%", "ERJ3EKF4992V", "R251719", "Resistor_SMD:R_0603_1608Metric", 11, "0603", "M3/M4"),
    Stock("R20K", "20k 1% 0.25W", "MF25 20K", "R225310", R_AX_0207, 10, "Axial THT DIN0207", "M3/M4"),
    Stock("R13K", "13k 1% 0.25W", "MF25 13K", "R225181", R_AX_0207, 10, "Axial THT DIN0207", "M4"),
    Stock("R10K", "10k 1% 0.25W", "MFR-25FRF52-10K", "R227457", R_AX_0207, 10, "Axial THT DIN0207", "M3/M4/M7A"),
    Stock("R4K7", "4.7k 1/8W", "4.7k 1/8W through-hole", "662913", R_AX_0204, 50, "Axial THT DIN0204", "M2/M5"),
    Stock("R3M3", "3.3M 5% 0.5W", "MCF 0.5W 3M3", "R225860", R_AX_0309, 10, "Axial THT DIN0309", "M2/M7A"),
    Stock("R300", "300R 1% 0.25W", "MF25 300R", "R225224", R_AX_0207, 10, "Axial THT DIN0207", "Spare", "Spare / tuning, not placed"),
    Stock("R270", "270R 1% 0.25W", "MCMF0W4FF2700A50", "R225272", R_AX_0207, 10, "Axial THT DIN0207", "Spare", "Spare / tuning, not placed"),
    Stock("R47", "47R 0.25W", "Metal film 47R 0.25W", "583942", R_AX_0207, 30, "Axial THT DIN0207", "M5"),
    Stock("R20", "20R 1% 0.25W", "MCMF0W4FF200JA50", "R225275", R_AX_0207, 10, "Axial THT DIN0207", "M0"),
    # ---- external parts, not in the Robu order (V2.1 section 6, last line)
    Stock("BNC", "BNC female", "BNC female PCB/panel jack", "EXTERNAL", "Connector_Coaxial:BNC_Amphenol_B6252HB-NPP3G-50_Horizontal", "buy 1", "THT", "M1", "Not in purchased list - buy separately"),
    Stock("SOCK24", "PinSocket 1x24", "2.54 mm 1x24 female header", "EXTERNAL", "Connector_PinSocket_2.54mm:PinSocket_1x24_P2.54mm_Vertical", "buy 2", "THT", "M8", "Not in purchased list - buy separately"),
    Stock("CFILM", "1.0uF 63V film", "1.0uF 63V/100V film (optional)", "EXTERNAL", "Capacitor_THT:C_Rect_L7.2mm_W3.5mm_P5.00mm_FKS2_FKP2_MKS2_MKP2", "optional 1", "THT", "M1", "DNP: fit instead of C301/C302 for a better AC coupling cap"),
    Stock("CTRIM", "5-30pF trimmer", "TC101 5-30pF trimmer (optional)", "EXTERNAL", "Capacitor_THT:C_Disc_D6.0mm_W4.4mm_P5.00mm", "optional 1", "THT", "M1", "DNP: fit to trim 10:1 probe compensation"),
    Stock("NETTIE", "NetTie AGND-DGND", "(PCB copper)", "-", "NetTie:NetTie-2_SMD_Pad0.5mm", 0, "copper", "M0", "Single-point AGND/DGND star join"),
    Stock("TP", "TestPoint", "(PCB pad)", "-", "TestPoint:TestPoint_Pad_D1.5mm", 0, "pad", "M8"),
]}

# ============================================================================
# Symbol library
# ============================================================================
@dataclass
class Pin:
    num: str
    name: str
    etype: str            # passive, input, output, power_in, power_out, no_connect
    x: float
    y: float
    angle: int            # direction from connection point towards the body (lib coords)
    length: float = 2.54
    hidden: bool = False


@dataclass
class Unit:
    pins: list[Pin]
    graphics: list[str]   # s-expression strings in lib coordinates


@dataclass
class SymDef:
    name: str
    ref: str
    units: list[Unit]
    body: tuple[float, float, float, float]   # xmin, ymin, xmax, ymax (lib coords) for layout
    power: bool = False
    pin_names_hidden: bool = False
    pin_numbers_hidden: bool = False
    description: str = ""


def _stroke(w=0.254):
    return f"(stroke (width {f(w)}) (type default))"


def rect(x1, y1, x2, y2, fill="background"):
    return f"(rectangle (start {f(x1)} {f(y1)}) (end {f(x2)} {f(y2)}) {_stroke()} (fill (type {fill})))"


def poly(pts, fill="none", w=0.254):
    xy = " ".join(f"(xy {f(x)} {f(y)})" for x, y in pts)
    return f"(polyline (pts {xy}) {_stroke(w)} (fill (type {fill})))"


def circle(cx, cy, r, fill="none"):
    return f"(circle (center {f(cx)} {f(cy)}) (radius {f(r)}) {_stroke()} (fill (type {fill})))"


def two_pin(name, ref, graphics, n1="1", n2="2", t="passive", desc="", names=("~", "~")):
    return SymDef(name, ref, [Unit([Pin(n1, names[0], t, -3.81, 0, 0, 1.27), Pin(n2, names[1], t, 3.81, 0, 180, 1.27)],
                                   graphics)], (-3.81, -1.27, 3.81, 1.27), pin_names_hidden=True,
                  pin_numbers_hidden=True, description=desc)


def ic(name, ref, left, right, top=(), bottom=(), half_w=7.62, desc=""):
    """Rectangle IC. left/right/top/bottom: lists of (num, name, type)."""
    n = max(len(left), len(right), 1)
    top_y = ((n - 1) // 2 + 1) * GRID + GRID
    bot_y = top_y - (n + 1) * GRID
    pins = []
    for i, (num, nm, t) in enumerate(left):
        pins.append(Pin(num, nm, t, -half_w - GRID, top_y - GRID * (i + 1), 0))
    for i, (num, nm, t) in enumerate(right):
        pins.append(Pin(num, nm, t, half_w + GRID, top_y - GRID * (i + 1), 180))
    for i, (num, nm, t) in enumerate(top):
        x = -((len(top) - 1) * GRID * 2) / 2 + i * GRID * 2
        pins.append(Pin(num, nm, t, x, top_y + GRID, 270))
    for i, (num, nm, t) in enumerate(bottom):
        x = -((len(bottom) - 1) * GRID * 2) / 2 + i * GRID * 2
        pins.append(Pin(num, nm, t, x, bot_y - GRID, 90))
    return SymDef(name, ref, [Unit(pins, [rect(-half_w, bot_y, half_w, top_y)])],
                  (-half_w - GRID, bot_y - GRID, half_w + GRID, top_y + GRID), description=desc)


TRIANGLE = poly([(-5.08, 5.08), (5.08, 0), (-5.08, -5.08), (-5.08, 5.08)], fill="background")


def opamp_unit(minus, plus, out):
    return Unit([Pin(minus, "-", "input", -7.62, 2.54, 0), Pin(plus, "+", "input", -7.62, -2.54, 0),
                 Pin(out, "~", "output", 7.62, 0, 180)], [TRIANGLE])


def opamp_with_supply(name, ref, minus, plus, out, vp, vn, desc, out_type="output"):
    u = opamp_unit(minus, plus, out)
    u.pins[2].etype = out_type
    u.pins += [Pin(vp, "V+", "power_in", -2.54, 7.62, 270, 3.81), Pin(vn, "V-", "power_in", -2.54, -7.62, 90, 3.81)]
    return SymDef(name, ref, [u], (-7.62, -7.62, 7.62, 7.62), description=desc)


def power_unit(vp, vn):
    return Unit([Pin(vp, "V+", "power_in", 0, 7.62, 270, 3.81), Pin(vn, "V-", "power_in", 0, -7.62, 90, 3.81)],
                [rect(-2.54, 3.81, 2.54, -3.81)])


def supply_sym(name):
    g = [poly([(0, 0), (0, 1.27)]), poly([(-0.762, 1.27), (0.762, 1.27), (0, 2.54), (-0.762, 1.27)], fill="outline")]
    return SymDef(name, "#PWR", [Unit([Pin("1", name, "power_in", 0, 0, 90, 0, hidden=True)], g)], (-1, 0, 1, 2.54),
                  power=True, description=f"Power net {name}")


def ground_sym(name):
    g = [poly([(0, 0), (0, -1.27), (1.27, -1.27), (0, -2.54), (-1.27, -1.27), (0, -1.27)])]
    return SymDef(name, "#PWR", [Unit([Pin("1", name, "power_in", 0, 0, 270, 0, hidden=True)], g)], (-1.3, -2.54, 1.3, 0),
                  power=True, description=f"Ground net {name}")


# WeAct STM32G474 "Long Type" V1.0, both rows counted from the USB end.
# Source: WeAct-STM32G474CoreBoard_Long_V10 SchDoc + Board Shape PDFs; silkscreen confirmed on the real module.
_P1 = "G G 5V 5V PB12 PB13 PB14 PB15 PC6 PA8 PA9 PA10 PA11 PA12 PA15 PC10 PC11 PB3 PB4 PB5 PB6 PB7 PB9 G"
_P2 = "G G 3V3 3V3 PB11 PB10 V+ PB2 PB1 PB0 PC4 PA7 PA6 PA5 PA4 PA3 PA2 PA1 PA0 NRST PC13 VB 3V3 G"
HDR_P1 = dict(enumerate(_P1.split(), start=1))
HDR_P2 = dict(enumerate(_P2.split(), start=1))


def header_sym(name, pins_map, side):
    """side = -1: pins on the left, +1: pins on the right. Pin 1 (USB end) is at the top."""
    pins = [Pin(str(n), pins_map[n], "passive", side * 7.62, (12 - n) * GRID, 0 if side < 0 else 180) for n in range(1, 25)]
    return SymDef(name, "P", [Unit(pins, [rect(-5.08, 13 * GRID, 5.08, -13 * GRID)])], (-5.08, -13 * GRID, 5.08, 13 * GRID),
                  description="WeAct STM32G474CEU6 Long Type module socket, 1x24 female 2.54 mm")


def switch(name, ya):
    return SymDef(name, "SW", [Unit([Pin("2", "COM", "passive", 7.62, 0, 180), Pin("1", "A", "passive", -7.62, ya, 0),
                                     Pin("3", "B", "passive", -7.62, -ya, 0)],
                                    [circle(2.54, 0, 0.5), circle(-2.54, 2.54, 0.5), circle(-2.54, -2.54, 0.5),
                                     poly([(2.032, 0.254), (-2.032, 2.286)]), poly([(5.08, 0), (3.04, 0)]),
                                     poly([(-3.04, 2.54), (-5.08, 2.54)]), poly([(-3.04, -2.54), (-5.08, -2.54)])])],
                  (-7.62, -3.81, 7.62, 3.81), pin_names_hidden=True, description="ON-OFF-ON rocker RLS-103-A3, pin 2 = common")


def build_symbols() -> dict[str, SymDef]:
    R = rect(-2.54, -1.016, 2.54, 1.016)
    cap = [poly([(-0.508, -1.524), (-0.508, 1.524)], w=0.3), poly([(0.508, -1.524), (0.508, 1.524)], w=0.3),
           poly([(-2.54, 0), (-0.508, 0)]), poly([(0.508, 0), (2.54, 0)])]
    cpol = cap + [poly([(-1.778, 1.016), (-1.778, 2.032)]), poly([(-2.286, 1.524), (-1.27, 1.524)])]
    ctrim = cap + [poly([(-1.778, -1.778), (1.778, 1.778)]), poly([(1.778, 1.778), (1.016, 1.778)])]
    ind = [rect(-2.54, -0.762, 2.54, 0.762, fill="outline")]
    zener = [poly([(1.27, 1.27), (1.27, -1.27), (-1.27, 0), (1.27, 1.27)], fill="outline"),
             poly([(-1.27, 1.27), (-1.27, -1.27), (-1.778, -1.27)]), poly([(-2.54, 0), (2.54, 0)])]
    nettie = [poly([(-2.54, 0), (2.54, 0)], w=0.5)]

    syms = [
        two_pin("R", "R", [R], desc="Resistor"),
        two_pin("C", "C", cap, desc="Capacitor"),
        two_pin("C_Pol", "C", cpol, desc="Polarised capacitor, pin 1 = +"),
        two_pin("C_Trim", "C", ctrim, desc="Trimmer capacitor"),
        two_pin("L", "L", ind, desc="Inductor"),
        two_pin("D_Zener", "DZ", zener, n1="3", n2="1", desc="Zener diode, SOT-23 (3 = K, 1 = A, 2 = NC)", names=("K", "A")),
        two_pin("NetTie_2", "NT", nettie, desc="Net tie (single-point ground join)"),
        SymDef("BAV199W", "D", [Unit([Pin("1", "A1", "passive", 0, -7.62, 90), Pin("2", "K2", "passive", 0, 7.62, 270),
                                      Pin("3", "K1A2", "passive", -5.08, 0, 0)],
                                     [poly([(-1.27, -5.08), (1.27, -5.08), (0, -2.54), (-1.27, -5.08)], fill="outline"),
                                      poly([(-1.27, -2.54), (1.27, -2.54)]),
                                      poly([(-1.27, 2.54), (1.27, 2.54), (0, 5.08), (-1.27, 2.54)], fill="outline"),
                                      poly([(-1.27, 5.08), (1.27, 5.08)]), poly([(0, -5.08), (0, 5.08)]),
                                      poly([(-2.54, 0), (0, 0)])])],
               (-5.08, -7.62, 1.27, 7.62), pin_names_hidden=True,
               description="BAV199W dual series low-leakage diode, SOT-323 (1 = A1, 2 = K2, 3 = K1/A2)"),
        SymDef("OPA1679", "U", [opamp_unit("2", "3", "1"), opamp_unit("6", "5", "7"), opamp_unit("9", "10", "8"),
                                opamp_unit("13", "12", "14"), power_unit("4", "11")], (-7.62, -7.62, 7.62, 7.62),
               description="OPA1679 quad FET-input op-amp, TSSOP-14"),
        SymDef("OPA2350", "U", [opamp_unit("2", "3", "1"), opamp_unit("6", "5", "7"), power_unit("8", "4")],
               (-7.62, -7.62, 7.62, 7.62), description="OPA2350 dual 38 MHz RRIO op-amp, MSOP-8"),
        opamp_with_supply("OPA320", "U", "4", "3", "1", "5", "2", "OPA320 20 MHz RRIO op-amp, SOT-23-5 (DBV)"),
        opamp_with_supply("MCP6561", "U", "4", "3", "1", "5", "2", "MCP6561 45 ns push-pull comparator, SOT-23-5 (OT)"),
        ic("CD74HCT4052", "U",
           left=[("12", "A0", "passive"), ("14", "A1", "passive"), ("15", "A2", "passive"), ("11", "A3", "passive"),
                 ("1", "B0", "passive"), ("5", "B1", "passive"), ("2", "B2", "passive"), ("4", "B3", "passive")],
           right=[("10", "S0", "input"), ("9", "S1", "input"), ("13", "A", "passive"), ("3", "B", "passive"),
                  ("6", "~{E}", "input")],
           top=[("16", "VCC", "power_in")], bottom=[("7", "VEE", "power_in"), ("8", "GND", "power_in")],
           desc="CD74HCT4052 dual 4:1 analog mux, SOIC-16"),
        ic("LM2664", "U",
           left=[("5", "V+", "power_in"), ("4", "SD", "input"), ("1", "GND", "power_in")],
           right=[("6", "CAP+", "passive"), ("3", "CAP-", "passive"), ("2", "OUT", "power_out")],
           desc="LM2664 switched-capacitor voltage inverter, SOT-23-6"),
        SymDef("BNC", "J", [Unit([Pin("1", "In", "passive", 7.62, 0, 180), Pin("2", "Ext", "passive", 0, -7.62, 90)],
                                 [circle(0, 0, 2.54), circle(0, 0, 0.6, fill="outline"), poly([(0.6, 0), (5.08, 0)])])],
               (-2.54, -7.62, 7.62, 2.54), pin_names_hidden=True, description="BNC coaxial input"),
        switch("SW_AB", 2.54),
        switch("SW_BA", -2.54),
        SymDef("TestPoint", "TP", [Unit([Pin("1", "1", "passive", 0, -2.54, 90, 1.27)], [circle(0, 0, 0.762)])],
               (-1, -2.54, 1, 1), pin_names_hidden=True, pin_numbers_hidden=True, description="Test point"),
        SymDef("PWR_FLAG", "#FLG", [Unit([Pin("1", "pwr", "power_out", 0, 0, 90, 0, hidden=True)],
                                         [poly([(0, 0), (0, 1.27), (-1.016, 1.905), (0, 2.54), (1.016, 1.905), (0, 1.27)])])],
               (-1.1, 0, 1.1, 2.54), power=True, description="Marks a net as driven for ERC"),
        header_sym("WeAct_P1", HDR_P1, -1),
        header_sym("WeAct_P2", HDR_P2, +1),
    ]
    for n in SUPPLY_NETS:
        syms.append(supply_sym(n))
    for n in GROUND_NETS:
        syms.append(ground_sym(n))
    return {s.name: s for s in syms}


SYMS = build_symbols()
POWER_NETS = set(SUPPLY_NETS) | set(GROUND_NETS)


def sym_lib_sexpr(s: SymDef, prefix: str = "") -> str:
    name = f"{prefix}{s.name}"
    o = [f"(symbol {q(name)}"]
    if s.power:
        o.append("(power)")
    if s.pin_numbers_hidden:
        o.append("(pin_numbers hide)")
    o.append(f"(pin_names (offset {'0' if s.power else '1.016'}){' hide' if s.pin_names_hidden or s.power else ''})")
    o.append("(exclude_from_sim no) (in_bom yes) (on_board yes)")
    vis = "" if not s.power else " hide"
    o.append(f"(property \"Reference\" {q(s.ref)} (at 0 {f(s.body[3] + 1.27)} 0) (effects (font (size 1.27 1.27)){vis}))")
    o.append(f"(property \"Value\" {q(s.name)} (at 0 {f(s.body[1] - 1.27)} 0) (effects (font (size 1.27 1.27))))")
    for p in ("Footprint", "Datasheet"):
        o.append(f"(property {q(p)} \"\" (at 0 0 0) (effects (font (size 1.27 1.27)) hide))")
    o.append(f"(property \"Description\" {q(s.description)} (at 0 0 0) (effects (font (size 1.27 1.27)) hide))")
    for ui, u in enumerate(s.units, start=1):
        o.append(f"(symbol {q(f'{s.name}_{ui}_1')}")
        o.extend(u.graphics)
        for p in u.pins:
            o.append(f"(pin {p.etype} line (at {f(p.x)} {f(p.y)} {p.angle}) (length {f(p.length)}){' hide' if p.hidden else ''} "
                     f"(name {q(p.name)} (effects (font (size 1.27 1.27)))) (number {q(p.num)} (effects (font (size 1.27 1.27)))))")
        o.append(")")
    o.append(")")
    return "\n".join(o)


# ============================================================================
# Netlist: every part, every pin, in plain-word net names
# ============================================================================
@dataclass
class Part:
    ref: str
    sym: str
    stock: str
    nets: dict[str, str]           # pin number -> net name ("NC" = no-connect flag)
    unit: int = 1
    value: str | None = None
    dnp: bool = False
    note: str = ""


def R(ref, a, b, stock, value, **kw):
    return Part(ref, "R", stock, {"1": a, "2": b}, value=value, **kw)


def C(ref, a, b, stock, value, sym="C", **kw):
    return Part(ref, sym, stock, {"1": a, "2": b}, value=value, **kw)


def socket(ref, sym, pins, active):
    """Same signal name on a socket pin -> same net. Everything not listed gets a no-connect cross."""
    return Part(ref, sym, "SOCK24", {str(n): active.get(nm, "NC") for n, nm in pins.items()}, value=f"STM32 module {ref}")


GA, GD, V5, VN, V3, VREF = "GND_ANALOG", "GND_DIGITAL", "+5V_CLEAN", "-5V", "+3.3V", "+3.3V_REF"
STM32_ACTIVE = {"5V": "+5V_USB", "3V3": V3, "G": GD, "PA8": "TRIGGER_TO_STM32", "PB7": "GAIN_SELECT_0", "PB9": "GAIN_SELECT_1",
                "PA1": "SIGNAL_TO_STM32", "PA4": "TRIGGER_LEVEL", "PA5": "TEST_SIGNAL"}

BOXES: dict[str, list[Part]] = {
    "1 POWER": [
        C("C201", "+5V_USB", GD, "C100N", "100nF"),
        Part("L201", "L", "L10U", {"1": "+5V_USB", "2": V5}, value="10uH"),
        C("C202", V5, GA, "C22U", "22uF"),
        C("C203", V5, GA, "C100N", "100nF"),
        Part("DZ1", "D_Zener", "BZX84", {"3": V5, "1": GA}, value="5.6V"),
        Part("U8", "LM2664", "LM2664", {"5": V5, "4": V5, "1": GA, "6": "PUMP_CAP_PLUS", "3": "PUMP_CAP_MINUS", "2": VN},
             note="SD (pin 4) must be tied to V+ to run; GND = off (TI SNVS005E)"),
        C("C209", V5, GA, "C100N", "100nF", note="U8 input bypass"),
        C("C204", "PUMP_CAP_PLUS", "PUMP_CAP_MINUS", "C10U", "10uF", note="flying capacitor"),
        C("C205", GA, VN, "C10U", "10uF", note="-5V reservoir"),
        C("C206", GA, VN, "CTANT", "10uF Ta", sym="C_Pol", note="pin 1 (+) goes to GROUND because the rail is negative"),
        C("C210", GA, VN, "C100N", "100nF"),
        Part("DZ2", "D_Zener", "BZX84", {"3": GA, "1": VN}, value="5.6V"),
        C("C415", V3, GA, "C4U7", "4.7uF", note="bulk for the 3.3V op-amps (U2, U3, U4, U7)"),
        R("R201", V3, VREF, "R20", "20R", note="feeds ONLY the reference divider; the op-amps draw ~22 mA"),
        C("C207", VREF, GA, "C470N", "0.47uF"),
        C("C208", VREF, GA, "C100N", "100nF"),
        Part("NT1", "NetTie_2", "NETTIE", {"1": GA, "2": GD}, value="ground join"),
    ],
    "2 INPUT": [
        Part("J301", "BNC", "BNC", {"1": "PROBE_IN", "2": GA}, value="BNC"),
        C("C301", "PROBE_IN", "AC_COUPLED", "C470N", "0.47uF"),
        C("C302", "PROBE_IN", "AC_COUPLED", "C470N", "0.47uF"),
        C("C303", "PROBE_IN", "AC_COUPLED", "CFILM", "1uF film (optional)", dnp=True),
        Part("SW1", "SW_AB", "RLS103", {"2": "AFTER_COUPLING", "1": "AC_COUPLED", "3": "PROBE_IN"}, value="AC / GND / DC"),
        R("R301", "AFTER_COUPLING", "DIVIDER_1", "R150K", "150k"),
        R("R302", "DIVIDER_1", "DIVIDER_2", "R150K", "150k"),
        R("R303", "DIVIDER_2", "DIVIDER_3", "R150K", "150k"),
        R("R304", "DIVIDER_3", "DIVIDER_4", "R150K", "150k"),
        R("R305", "DIVIDER_4", "DIVIDER_5", "R150K", "150k"),
        R("R306", "DIVIDER_5", "DIVIDED_BY_10", "R150K", "150k"),
        R("R307", "DIVIDED_BY_10", GA, "R100K", "100k"),
        C("C304", "AFTER_COUPLING", "DIVIDED_BY_10", "C15P", "15pF"),
        C("C305", "AFTER_COUPLING", "DIVIDED_BY_10", "CTRIM", "5-30pF trim (optional)", sym="C_Trim", dnp=True),
        C("C306", "DIVIDED_BY_10", GA, "C180P", "180pF"),
        Part("SW2", "SW_BA", "RLS103", {"2": "AFTER_RANGE_SWITCH", "1": "AFTER_COUPLING", "3": "DIVIDED_BY_10"},
             value="1:1 / 10:1"),
    ],
    "3 PROTECT + BUFFER": [
        R("R401", "AFTER_RANGE_SWITCH", "PROTECT_MID", "R4K7", "4.7k"),
        R("R402", "PROTECT_MID", "PROTECTED_INPUT", "R4K7", "4.7k"),
        Part("D401", "BAV199W", "BAV199W", {"1": VN, "2": V5, "3": "PROTECTED_INPUT"}),
        R("R403", "PROTECTED_INPUT", GA, "R3M3", "3.3M", note="DC bias return"),
        Part("U1", "OPA1679", "OPA1679", {"2": "BUFFERED_SIGNAL", "3": "PROTECTED_INPUT", "1": "BUFFERED_SIGNAL"}, unit=1),
        Part("U1", "OPA1679", "OPA1679", {"4": V5, "11": VN}, unit=5),
        C("C408", V5, GA, "C100N", "100nF", note="at U1 pin 4"),
        C("C409", GA, VN, "C100N", "100nF", note="at U1 pin 11"),
    ],
    "4 GAIN": [
        R("R404", "BUFFERED_SIGNAL", "GAIN_SUM", "R10K", "10k"),
        Part("U1", "OPA1679", "OPA1679", {"6": "GAIN_SUM", "5": GA, "7": "AMPLIFIED_SIGNAL"}, unit=2),
        R("R405", "GAIN_SUM", "GAIN_1X", "R10K", "10k"),
        R("R406", "GAIN_SUM", "GAIN_2X", "R20K", "20k"),
        R("R407", "GAIN_SUM", "GAIN_5X", "R49K9", "49.9k"),
        R("R408", "GAIN_SUM", "GAIN_10X", "R100K", "100k"),
        Part("U6", "CD74HCT4052", "HCT4052",
             {"12": "GAIN_1X", "14": "GAIN_2X", "15": "GAIN_5X", "11": "GAIN_10X", "13": "AMPLIFIED_SIGNAL",
              "1": GA, "5": GA, "2": GA, "4": GA, "3": GA, "10": "GAIN_SELECT_0", "9": "GAIN_SELECT_1",
              "6": GA, "16": V5, "7": VN, "8": GA}),
        Part("U1", "OPA1679", "OPA1679", {"9": "SPARE_AMP_C", "10": GA, "8": "SPARE_AMP_C"}, unit=3),
        Part("U1", "OPA1679", "OPA1679", {"13": "SPARE_AMP_D", "12": GA, "14": "SPARE_AMP_D"}, unit=4),
        C("C410", V5, GA, "C100N", "100nF", note="at U6 pin 16"),
        C("C411", GA, VN, "C100N", "100nF", note="at U6 pin 7"),
    ],
    "5 SHIFT": [
        R("R411", "AMPLIFIED_SIGNAL", "SHIFT_SUM", "R13K", "13k"),
        R("R412", "SHIFT_SUM", "SHIFTED_SIGNAL", "R10K", "10k"),
        Part("U2", "OPA2350", "OPA2350", {"6": "SHIFT_SUM", "5": "SHIFT_REF", "7": "SHIFTED_SIGNAL"}, unit=2),
        R("R409", VREF, "SHIFT_REF_RAW", "R49K9", "49.9k"),
        R("R410", "SHIFT_REF_RAW", GA, "R20K", "20k"),
        C("C401", "SHIFT_REF_RAW", GA, "C100N", "100nF"),
        Part("U4", "OPA320", "OPA320", {"3": "SHIFT_REF_RAW", "4": "SHIFT_REF", "1": "SHIFT_REF", "5": V3, "2": GA}),
        C("C412", V3, GA, "C100N", "100nF", note="at U4 pin 5"),
        Part("U2", "OPA2350", "OPA2350", {"2": "SPARE_AMP_U2A", "3": "SHIFT_REF", "1": "SPARE_AMP_U2A"}, unit=1),
        Part("U2", "OPA2350", "OPA2350", {"8": V3, "4": GA}, unit=3),
        C("C413", V3, GA, "C100N", "100nF", note="at U2 pin 8"),
    ],
    "6 FILTER": [
        R("R413", "SHIFTED_SIGNAL", "FILTER1_A", "R4K7", "4.7k"),
        R("R414", "FILTER1_A", "FILTER1_B", "R4K7", "4.7k"),
        C("C402", "FILTER1_A", "FILTER1_OUT", "C180P", "180pF"),
        C("C403", "FILTER1_B", GA, "C180P", "180pF"),
        Part("U3", "OPA2350", "OPA2350", {"2": "FILTER1_OUT", "3": "FILTER1_B", "1": "FILTER1_OUT"}, unit=1),
        R("R415", "FILTER1_OUT", "FILTER2_A", "R4K7", "4.7k"),
        R("R416", "FILTER2_A", "FILTER2_B", "R4K7", "4.7k"),
        C("C404", "FILTER2_A", "FILTER2_OUT", "C470P", "470pF"),
        C("C405", "FILTER2_B", "FILTER2_MID", "C180P", "180pF"),
        C("C406", "FILTER2_MID", GA, "C180P", "180pF"),
        Part("U3", "OPA2350", "OPA2350", {"6": "FILTER2_OUT", "5": "FILTER2_B", "7": "FILTER2_OUT"}, unit=2),
        Part("U3", "OPA2350", "OPA2350", {"8": V3, "4": GA}, unit=3),
        C("C414", V3, GA, "C100N", "100nF", note="at U3 pin 8"),
        R("R417", "FILTER2_OUT", "SIGNAL_TO_STM32", "R47", "47R", note="place at PA1"),
        C("C407", "SIGNAL_TO_STM32", GA, "C470P", "470pF", note="place at PA1"),
    ],
    "7 TRIGGER": [
        R("R501", "SHIFTED_SIGNAL", "TRIGGER_COMPARE", "R10K", "10k"),
        R("R502", "TRIGGER_COMPARE", "TRIGGER_TO_STM32", "R3M3", "3.3M", note="10 mV hysteresis"),
        Part("U7", "MCP6561", "MCP6561", {"3": "TRIGGER_COMPARE", "4": "TRIGGER_LEVEL", "1": "TRIGGER_TO_STM32", "5": V3, "2": GA}),
        C("C501", V3, GA, "C100N", "100nF", note="at U7 pin 5"),
    ],
    "8 STM32 MODULE": [
        socket("P1", "WeAct_P1", HDR_P1, STM32_ACTIVE),
        socket("P2", "WeAct_P2", HDR_P2, STM32_ACTIVE),
        C("C101", V3, GD, "C100N", "100nF"),
        C("C102", "+5V_USB", GD, "C100N", "100nF"),
        Part("TP101", "TestPoint", "TP", {"1": "TEST_SIGNAL"}, value="TEST"),
        Part("TP102", "TestPoint", "TP", {"1": "TEST_SIGNAL"}, value="TEST"),
    ],
}
PARTS = [p for ps in BOXES.values() for p in ps]


def netlist() -> dict[str, set[str]]:
    """Net name -> {"R401.1", ...}. This is what the drawing and the PCB are checked against."""
    out: dict[str, set[str]] = {}
    for p in PARTS:
        for pin, net in p.nets.items():
            if net != "NC":
                out.setdefault(net, set()).add(f"{p.ref}.{pin}")
    return out


# ============================================================================
# The drawing. Coordinates are in grid steps of 1.27 mm, (0, 0) = top-left of the A2 page.
# ============================================================================
G = 1.27
ROOT = uid("root")


class Page:
    def __init__(self):
        self.items, self.pinpos, self.segs = [], {}, []
        self.placed, self.used, self.n, self.pw = set(), set(), 0, 0

    def id(self, *k):
        self.n += 1
        return uid("page", self.n, *k)

    # ---- symbols
    def _symbol(self, lib, ref, x, y, rot, unit, value, ref_at, val_at, stock=None, dnp=False, note=""):
        s = SYMS[lib]
        self.used.add(lib)
        ang = 90 if rot in (90, 270) else 0
        hide = " hide" if s.power else ""
        o = [f"(symbol (lib_id {q(f'{LIB}:{lib}')}) (at {f(x * G)} {f(y * G)} {rot}) (unit {unit}) (exclude_from_sim no) "
             f"(in_bom {'no' if s.power or lib in ('TestPoint', 'NetTie_2') else 'yes'}) (on_board yes) "
             f"(dnp {'yes' if dnp else 'no'}) (uuid {q(uid('sym', ref, unit))})"]

        def field(name, val, at, hid=""):
            o.append(f"(property {q(name)} {q(val)} (at {f(at[0] * G)} {f(at[1] * G)} {ang}) (effects (font (size 1.27 1.27)){hid}))")
        field("Reference", ref, ref_at, hide)
        field("Value", value, val_at, " hide" if lib == "PWR_FLAG" else "")
        field("Footprint", stock.footprint if stock else "", (x, y), " hide")
        field("Datasheet", "", (x, y), " hide")
        field("Description", s.description, (x, y), " hide")
        if stock:
            for k, v in (("MPN", stock.mpn), ("Robu_SKU", stock.sku), ("Package", stock.package), ("Note", note)):
                if v:
                    field(k, v, (x, y), " hide")
        pins = s.units[unit - 1].pins
        o += [f"(pin {q(p.num)} (uuid {q(uid('pin', ref, unit, p.num))}))" for p in pins]
        o.append(f"(instances (project {q(PROJECT)} (path {q('/' + ROOT)} (reference {q(ref)}) (unit {unit})))))")
        self.items.append("\n".join(o))
        out = {}
        for p in pins:
            dx, dy = p.x / G, -p.y / G
            for _ in range(rot // 90):
                dx, dy = dy, -dx
            out[p.num] = (round(x + dx, 3), round(y + dy, 3))
        return out

    def part(self, ref, x, y, rot=0, unit=1, ref_at=None, val_at=None):
        """rot 0 = pin 1 left, 270 = pin 1 on top. ref_at/val_at: offsets of the text centre."""
        p = next(p for p in PARTS if p.ref == ref and p.unit == unit)
        val = p.value or STOCK[p.stock].value
        if rot in (90, 270):
            ref_at = ref_at or (2.2 + len(ref) * 0.45, -1)
            val_at = val_at or (2.2 + len(val) * 0.45, 1)
        b = SYMS[p.sym].body
        ref_at = ref_at or (0, -b[3] / G - 1.2)
        val_at = val_at or (0, -b[1] / G + 1.3)
        pins = self._symbol(p.sym, ref, x, y, rot, unit, val, (x + ref_at[0], y + ref_at[1]), (x + val_at[0], y + val_at[1]),
                            STOCK[p.stock], p.dnp, p.note)
        self.placed.add((ref, unit))
        for num, pos in pins.items():
            self.pinpos[f"{ref}.{num}"] = pos
            if p.nets[num] == "NC":
                self.items.append(f"(no_connect (at {f(pos[0] * G)} {f(pos[1] * G)}) (uuid {q(self.id('nc'))}))")

    def pwr(self, net, x, y, up=None):
        """Power or ground symbol with its connection point at (x, y)."""
        up = (net not in GROUND_NETS and net != VN) if up is None else up
        self.pw += 1
        rot = 0 if up or net in GROUND_NETS else 180
        ty = y - 3 if up else y + 3
        self._symbol(net, f"#PWR{self.pw:03d}", x, y, rot, 1, net, (x, y), (x, ty))
        self.pinpos[f"#{self.pw}"] = (x, y)

    def flag(self, net, x, y):
        self.pwr(net, x, y, up=False if net in GROUND_NETS else True)
        self.pw += 1
        self._symbol("PWR_FLAG", f"#FLG{self.pw:03d}", x + 4, y, 0, 1, "PWR_FLAG", (x, y), (x, y))
        self.pinpos[f"#{self.pw}"] = (x + 4, y)
        self.wire((x, y), (x + 4, y))

    # ---- wires and labels
    def at(self, p):
        return self.pinpos[p] if isinstance(p, str) else p

    def wire(self, *pts):
        """Pins ("R401.2") or points. A diagonal hop is an error: every bend is written down."""
        pts = [self.at(p) for p in pts]
        for a, b in zip(pts, pts[1:]):
            if a == b:
                continue
            assert a[0] == b[0] or a[1] == b[1], f"diagonal wire {a} -> {b}"
            self.segs.append((a, b))

    def label(self, name, x, y, up=False):
        self.items.append(f"(label {q(name)} (at {f(x * G)} {f(y * G)} {90 if up else 0}) (effects (font (size 1.27 1.27)) "
                          f"(justify left bottom)) (uuid {q(self.id('l'))}))")

    def link(self, name, x, y, left, shape):
        """Boxed label: the same name in another box is the same wire."""
        self.items.append(f"(global_label {q(name)} (shape {shape}) (at {f(x * G)} {f(y * G)} {180 if left else 0}) "
                          f"(effects (font (size 1.27 1.27)) (justify {'right' if left else 'left'})) (uuid {q(self.id('g'))}))")

    def text(self, s, x, y, size=1.8, bold=False):
        self.items.append(f"(text {q(s)} (exclude_from_sim no) (at {f(x * G)} {f(y * G)} 0) (effects (font (size {f(size)} {f(size)})"
                          f"{' bold' if bold else ''}) (justify left)) (uuid {q(self.id('t'))}))")

    def box(self, title, lines, x0, y0, x1, y1):
        self.items.append(f"(rectangle (start {f(x0 * G)} {f(y0 * G)}) (end {f(x1 * G)} {f(y1 * G)}) "
                          f"(stroke (width 0.4) (type solid) (color 70 110 160 1)) (fill (type none)) (uuid {q(self.id('b'))}))")
        self.text(title, x0 + 3, y0 + 4, 3, True)
        for i, s in enumerate(lines):
            self.text(s, x0 + 3, y0 + 8 + 2.6 * i)

    def finish(self):
        # cut wires at every T and put a dot wherever three or more ends meet
        pts = {p for s in self.segs for p in s} | set(self.pinpos.values())
        cut = []
        for a, b in self.segs:
            on = [p for p in pts if (a[0] == b[0] == p[0] and min(a[1], b[1]) <= p[1] <= max(a[1], b[1]))
                  or (a[1] == b[1] == p[1] and min(a[0], b[0]) <= p[0] <= max(a[0], b[0]))]
            on.sort()
            cut += list(zip(on, on[1:]))
        cut = sorted(set(cut))
        ends: dict = {}
        for a, b in cut:
            for p in (a, b):
                ends[p] = ends.get(p, 0) + 1
            self.items.append(f"(wire (pts (xy {f(a[0] * G)} {f(a[1] * G)}) (xy {f(b[0] * G)} {f(b[1] * G)})) "
                              f"(stroke (width 0) (type default)) (uuid {q(uid('w', a, b))}))")
        for p in self.pinpos.values():
            if p in ends:
                ends[p] += 1
        for p, n in sorted(ends.items()):
            if n >= 3:
                self.items.append(f"(junction (at {f(p[0] * G)} {f(p[1] * G)}) (diameter 0) (color 0 0 0 0) (uuid {q(uid('j', p))}))")
        missing = {(p.ref, p.unit) for p in PARTS} - self.placed
        assert not missing, f"parts not drawn: {missing}"

    def render(self):
        libs = "\n".join(sym_lib_sexpr(SYMS[n], prefix=f"{LIB}:") for n in sorted(self.used))
        return (f"(kicad_sch (version 20231120) (generator \"stm32scope_gen\") (generator_version \"1.0\")\n(uuid {q(ROOT)})\n(paper \"A2\")\n"
                f"(title_block (title \"STM32Scope - complete circuit on one page\") (date {q(DATE)}) (rev {q(REV)}) (company \"STM32Scope\")\n"
                f"(comment 1 \"Drawn by hardware/kicad/tools/gen_schematics.py\"))\n(lib_symbols\n{libs}\n)\n"
                + "\n".join(self.items) + "\n(sheet_instances (path \"/\" (page \"1\")))\n)\n")


LEGEND = [  # name on the drawing, plain meaning, name used in the older documents
    ("+5V_USB", "5V straight from the USB plug", "+5V_VBUS"),
    ("+5V_CLEAN", "the same 5V with noise filtered out", "+5V_A"),
    ("-5V", "minus 5V, made by chip U8", "-5V_A"),
    ("+3.3V", "3.3V from the STM32 module", "+3.3V_D"),
    ("+3.3V_REF", "extra-quiet 3.3V, only for the reference", "+3.3V_A"),
    ("GND_ANALOG", "0V for the signal parts", "AGND"),
    ("GND_DIGITAL", "0V for the STM32 module (joined at NT1)", "DGND"),
    ("BUFFERED_SIGNAL", "protected copy of the probe signal", "BUF_OUT"),
    ("SHIFTED_SIGNAL", "signal moved into the 0 - 3.3V range", "CH1_LS_OUT"),
    ("SIGNAL_TO_STM32", "final signal the STM32 measures (PA1)", "CH1_ADC_IN"),
    ("GAIN_SELECT_0 / 1", "STM32 picks the gain (PB7 / PB9)", "PGA_CH1_S0 / S1"),
    ("TRIGGER_LEVEL", "voltage to trigger at, set by STM32 (PA4)", "V_TRG_DAC_OUT"),
    ("TRIGGER_TO_STM32", "goes high when signal passes that level (PA8)", "CH1_TRIG_IN"),
    ("TEST_SIGNAL", "test wave made by the STM32 (PA5)", "V_CAL_DAC_OUT"),
]


def draw() -> Page:
    d = Page()
    w, part, pwr = d.wire, d.part, d.pwr
    d.text("STM32Scope - the whole oscilloscope on one page", 10, 13, 5, True)
    d.text("Follow the signal:  2 INPUT  >  3 PROTECT  >  4 GAIN  >  5 SHIFT  >  6 FILTER  >  8 STM32.   7 TRIGGER tells the STM32 when to start.   "
           "Wires with the same name are connected, even in different boxes.", 10, 20, 2.2)

    # ------------------------------------------------------------ 1 POWER
    d.box("1  POWER", ["Takes 5V from USB, cleans it, and makes -5V and a very quiet 3.3V reference."], 10, 26, 302, 100)
    d.text("Clean the USB 5V", 16, 42, 1.8, True)
    part("C201", 22, 61, 270); part("L201", 38, 56); part("C202", 48, 61, 270); part("C203", 61, 61, 270); part("DZ1", 75, 61, 270)
    pwr("+5V_USB", 22, 54); w((22, 54), (22, 56), "C201.1"); w((22, 56), "L201.1"); w("L201.2", (86, 56), (86, 54)); pwr(V5, 86, 54)
    for r in ("C202.1", "C203.1", "DZ1.3"):
        w(r, (d.at(r)[0], 56))
    pwr(GD, 22, 66); w("C201.2", (22, 66))
    w("C202.2", (48, 66), (75, 66), "DZ1.1"); w("C203.2", (61, 66)); pwr(GA, 61, 66)
    d.text("Make -5V from +5V", 108, 42, 1.8, True)
    part("C209", 106, 63, 270); part("U8", 134, 64, ref_at=(0, -8), val_at=(0, 5)); part("C204", 154, 61, 270)
    pwr(V5, 116, 54); w((116, 54), (116, 60), "U8.5"); w("C209.1", (116, 60)); w((122, 60), (122, 62), "U8.4")
    pwr(GA, 122, 68); w("U8.1", (122, 64), (122, 68)); pwr(GA, 106, 68); w("C209.2", (106, 68))
    w("U8.6", (146, 60), (146, 58), "C204.1"); w("U8.3", (148, 62), (148, 64), "C204.2")
    d.label("PUMP_CAP_PLUS", 154, 57); w("C204.1", (154, 57)); d.label("PUMP_CAP_MINUS", 154, 66); w("C204.2", (154, 66))
    w("U8.2", (142, 76), (222, 76), (222, 78)); pwr(VN, 222, 78)
    for r, x in (("C205", 166), ("C206", 180), ("C210", 196), ("DZ2", 210)):
        part(r, x, 73, 270)
    for a, b in (("C205.1", "C205.2"), ("C206.1", "C206.2"), ("C210.1", "C210.2"), ("DZ2.3", "DZ2.1")):
        w(a, (d.at(a)[0], 68)); w(b, (d.at(b)[0], 76))
    w((166, 68), (222, 68), (222, 69)); pwr(GA, 222, 69)
    d.text("Quiet 3.3V reference", 236, 42, 1.8, True)
    part("C415", 240, 61, 270); part("R201", 256, 56); part("C207", 266, 61, 270); part("C208", 280, 61, 270)
    pwr(V3, 240, 54); w((240, 54), (240, 56), "R201.1"); w("C415.1", (240, 56)); w("R201.2", (292, 56), (292, 54)); pwr(VREF, 292, 54)
    w("C207.1", (266, 56)); w("C208.1", (280, 56)); pwr(GA, 240, 66); w("C415.2", (240, 66))
    w("C207.2", (266, 66), (280, 66), "C208.2"); pwr(GA, 266, 66)
    d.text("The two grounds meet at one point only", 236, 78, 1.8, True)
    part("NT1", 256, 86); w("NT1.1", (246, 86), (246, 88)); pwr(GA, 246, 88); w("NT1.2", (266, 86), (266, 88)); pwr(GD, 266, 88)
    d.text("Flags: only tell KiCad's checker that these lines have power", 16, 80, 1.5)
    for i, n in enumerate(("+5V_USB", V5, V3, VREF, GA, GD)):
        d.flag(n, 20 + 15 * i, 90)

    # ------------------------------------------------------------ 8 STM32
    d.box("8  STM32 MODULE", ["WeAct STM32G474 Long Type, plugged into two 24-pin sockets.", "X = pin not used on this board."], 306, 26, 456, 110)
    part("P1", 366, 78, ref_at=(0, -30), val_at=(0, -28)); part("P2", 400, 78, ref_at=(0, -30), val_at=(0, -28))
    d.text("USB plug", 377.5, 55, 1.8, True); d.text("this end", 377.5, 58, 1.8)
    for i, s in enumerate(("STM32", "module", "sits here")):
        d.text(s, 378.5, 76 + 3 * i, 1.8)
    for ref, s in (("P1", -1), ("P2", 1)):
        e = d.at(f"{ref}.1")[0]
        w(f"{ref}.1", (e + 6 * s, 56), (e + 6 * s, 58), f"{ref}.2"); w((e + 6 * s, 56), (e + 6 * s, 52), (e + 20 * s, 52), (e + 20 * s, 53))
        pwr(GD, e + 20 * s, 53)
        w(f"{ref}.3", (e + 6 * s, 60), (e + 6 * s, 62), f"{ref}.4"); w((e + 6 * s, 62), (e + 14 * s, 62))
        pwr("+5V_USB" if ref == "P1" else V3, e + 14 * s, 62)
        w(f"{ref}.24", (e + 4 * s, 102), (e + 4 * s, 103)); pwr(GD, e + 4 * s, 103)
    w("P2.23", (418, 100), (418, 99)); pwr(V3, 418, 99)
    for pin, net, shape in (("P1.10", "TRIGGER_TO_STM32", "input"), ("P1.22", "GAIN_SELECT_0", "output"), ("P1.23", "GAIN_SELECT_1", "output"),
                            ("P2.18", "SIGNAL_TO_STM32", "input"), ("P2.15", "TRIGGER_LEVEL", "output")):
        x, y = d.at(pin)
        s = -1 if pin.startswith("P1") else 1
        w(pin, (x + 4 * s, y)); d.link(net, x + 4 * s, y, s < 0, shape)
    part("TP101", 434, 77, val_at=(0, -4.4), ref_at=(0, -2.4)); part("TP102", 446, 77, val_at=(0, -4.4), ref_at=(0, -2.4))
    w("P2.14", (446, 82), "TP102.1"); w("TP101.1", (434, 82)); d.label("TEST_SIGNAL", 412, 82)
    part("C101", 434, 95, 270); part("C102", 446, 95, 270)
    pwr(V3, 434, 91); w((434, 91), "C101.1"); pwr("+5V_USB", 446, 91); w((446, 91), "C102.1")
    w("C101.2", (434, 99), (446, 99), "C102.2"); w((440, 99), (440, 100)); pwr(GD, 440, 100)

    # ------------------------------------------------------------ legend
    d.box("WHAT THE NAMES MEAN", [], 306, 114, 456, 178)
    for x, s in ((309, "Name on this page"), (339, "What it is"), (420, "Name in old documents")):
        d.text(s, x, 124, 1.8, True)
    for i, row in enumerate(LEGEND):
        for x, s in zip((309, 339, 420), row):
            d.text(s, x, 128 + 3.4 * i, 1.7)

    # ------------------------------------------------------------ 2 INPUT
    d.box("2  INPUT", ["Probe plugs in here. SW1 picks AC, ground or DC. SW2 picks direct (1:1) or divided by 10 (10:1).",
                       "MAX 30V, and 16V in AC mode. NEVER connect mains."], 10, 104, 190, 178)
    part("J301", 20, 138, ref_at=(0, -5), val_at=(0, -3)); w("J301.2", (20, 146)); pwr(GA, 20, 146)
    part("C303", 42, 124, val_at=(0, 2.6)); part("C301", 42, 132); part("C302", 42, 140)
    w("J301.1", (32, 138)); w((32, 124), (32, 150), (55, 150), (55, 144), (58, 144)); w((52, 124), (52, 140))
    for r in ("C303", "C301", "C302"):
        w(f"{r}.1", (32, d.at(f"{r}.1")[1])); w(f"{r}.2", (52, d.at(f"{r}.2")[1]))
    part("SW1", 64, 142, ref_at=(0, -5), val_at=(0, 5)); w((52, 140), "SW1.1"); w((58, 144), "SW1.3")
    d.label("PROBE_IN", 34, 150); d.text("AC", 55, 138.5, 1.5); d.text("DC", 56, 146, 1.5); d.label("AC_COUPLED", 52, 124)
    w("SW1.2", (86, 142)); d.label("AFTER_COUPLING", 71, 142)
    for i in range(6):
        part(f"R30{i + 1}", 92 + 10 * i, 142)
    w((86, 142), "R301.1")
    for i in range(1, 6):
        w(f"R30{i}.2", f"R30{i + 1}.1"); d.label(f"DIVIDER_{i}", 87 + 10 * i, 142, up=True)
    part("C304", 117, 129); part("C305", 117, 121, val_at=(0, 2.8))
    w((86, 142), (86, 121), "C305.1"); w((86, 129), "C304.1"); w("R306.2", (148, 142), (148, 121), "C305.2"); w((148, 129), "C304.2")
    part("R307", 148, 152, 270); part("C306", 160, 152, 270)
    w((148, 142), "R307.1"); w((148, 146), (174, 146)); w("C306.1", (160, 146)); d.label("DIVIDED_BY_10", 150, 146)
    w("R307.2", (148, 157), (160, 157), "C306.2"); pwr(GA, 154, 157)
    part("SW2", 180, 148, ref_at=(0, -5), val_at=(0, 5)); w((174, 146), "SW2.3")
    w((86, 142), (86, 166), (170, 166), (170, 150), "SW2.1"); d.text("10:1", 170, 144.5, 1.5); d.text("1:1", 171.5, 152, 1.5)

    # ------------------------------------------------------------ 3 PROTECT
    d.box("3  PROTECT + BUFFER", ["R401, R402 and D401 stop too-high voltages. U1 copies the signal without loading the probe."], 194, 104, 302, 178)
    part("R401", 204, 148); part("R402", 216, 148); w("SW2.2", "R401.1"); w("R401.2", "R402.1"); d.label("AFTER_RANGE_SWITCH", 187, 148, up=True); d.label("PROTECT_MID", 210, 148, up=True)
    part("D401", 230, 132, ref_at=(5, -1), val_at=(6, 1)); w("R402.2", (226, 148), "D401.3"); pwr(V5, 230, 125); w("D401.2", (230, 125))
    pwr(VN, 230, 139); w("D401.1", (230, 139))
    part("R403", 238, 155, 270); w((226, 148), (238, 148), "R403.1"); pwr(GA, 238, 160); w("R403.2", (238, 160))
    part("U1", 260, 146, ref_at=(1, -4.5), val_at=(3, 4.5)); w((238, 148), "U1.3"); d.label("PROTECTED_INPUT", 239, 148)
    w("U1.1", (270, 146), (270, 136), (252, 136), (252, 144), "U1.2"); w((270, 146), (274, 146)); d.link("BUFFERED_SIGNAL", 274, 146, False, "output")
    d.text("U1 power", 246, 163, 1.5)
    part("U1", 262, 167, unit=5, ref_at=(-5, -1), val_at=(-9, 1)); part("C408", 276, 164, 270); part("C409", 276, 170, 270)
    pwr(V5, 262, 160); w((262, 160), "U1.4"); w((262, 161), "C408.1"); pwr(VN, 262, 173.0); w("U1.11", "C409.2")
    w("C408.2", (290, 167), (290, 168)); pwr(GA, 290, 168)

    # ------------------------------------------------------------ 4 GAIN
    d.box("4  GAIN", ["Makes small signals bigger. The STM32 tells U6 which resistor to use: 1x, 2x, 5x or 10x."], 10, 182, 230, 262)
    d.link("BUFFERED_SIGNAL", 32, 222, True, "input"); part("R404", 40, 222); w((32, 222), "R404.1")
    w("R404.2", (52, 222)); w((52, 200), (52, 246)); d.label("GAIN_SUM", 53, 246)
    for i, r in enumerate(("R405", "R406", "R407", "R408")):
        part(r, 62, 200 + 7.0 * i, ref_at=(-2, -1.9), val_at=(3, -1.9)); w(f"{r}.1", (52, 200 + 7 * i))
    part("U6", 98, 216, ref_at=(6, -11.2), val_at=(9, 9.6))
    w("R405.2", (82, 200), (82, 208), "U6.12"); w("R406.2", (78, 207), (78, 210), "U6.14")
    w("R407.2", (76, 214), (76, 212), "U6.15"); w("R408.2", (82, 221), (82, 214), "U6.11")
    for x, y, n in ((69, 200, "GAIN_1X"), (68, 207, "GAIN_2X"), (68, 214, "GAIN_5X"), (69, 221, "GAIN_10X")):
        d.label(n, x, y)
    for p in ("U6.1", "U6.5", "U6.2", "U6.4"):
        w(p, (86, d.at(p)[1]))
    w((86, 216), (86, 226)); pwr(GA, 86, 226)
    pwr(V5, 98, 203); w((98, 203), "U6.16"); pwr(VN, 96, 227); w("U6.7", (96, 227)); w("U6.8", (100, 227), (106, 227), (106, 228)); pwr(GA, 106, 228)
    w("U6.10", (110, 208)); d.link("GAIN_SELECT_0", 110, 208, False, "input"); w("U6.9", (110, 210)); d.link("GAIN_SELECT_1", 110, 210, False, "input")
    w("U6.3", (112, 214), (112, 217)); w("U6.6", (112, 216)); pwr(GA, 112, 217)
    part("U1", 98, 248, unit=2, ref_at=(1, -4.5), val_at=(3, 4.5)); w((52, 246), "U1.6"); w("U1.5", (88, 250), (88, 252)); pwr(GA, 88, 252)
    w("U1.7", (122, 248), (122, 212), "U6.13"); d.label("AMPLIFIED_SIGNAL", 124, 248)
    d.text("U6 power", 128, 204, 1.5); part("C410", 144, 207, 270); part("C411", 144, 213, 270)
    pwr(V5, 144, 203); w((144, 203), "C410.1"); pwr(VN, 144, 217); w((144, 217), "C411.2"); w("C410.2", (156, 210), (156, 211)); pwr(GA, 156, 211)
    d.text("Spare amplifiers, parked so they stay quiet", 170, 195, 1.5)
    for ref_u, x, m, pl, o, nm in ((3, 184, 9, 10, 8, "SPARE_AMP_C"), (4, 214, 13, 12, 14, "SPARE_AMP_D")):
        part("U1", x, 208, unit=ref_u, ref_at=(1, -4.5), val_at=(3, 4.5))
        w(f"U1.{o}", (x + 8, 208), (x + 8, 200), (x - 8, 200), (x - 8, 206), f"U1.{m}"); d.label(nm, x - 7, 200)
        w(f"U1.{pl}", (x - 8, 210), (x - 8, 212)); pwr(GA, x - 8, 212)
    d.text("Gain table", 138, 226, 1.8, True)
    for i, s in enumerate(("SELECT_1   SELECT_0   Gain   Range at 1:1", "    0                0             1x       +/- 2V", "    0                1             2x       +/- 1V",
                           "    1                0             5x       +/- 0.4V", "    1                1             10x     +/- 0.2V")):
        d.text(s, 138, 229.5 + 2.8 * i, 1.6)
    d.text("(U1B also turns the signal upside down; box 5 turns it back)", 138, 253, 1.5)

    # ------------------------------------------------------------ 5 SHIFT
    d.box("5  SHIFT", ["The STM32 can only read 0 to 3.3V. This moves the signal so that 0V in becomes 1.67V, right in the middle."], 234, 182, 456, 262)
    part("R411", 250, 248); w((122, 248), "R411.1"); part("U2", 278, 250, unit=2, ref_at=(1, -4.5), val_at=(3, 4.5))
    w("R411.2", "U2.6"); part("R412", 278, 238); w((260, 248), (260, 238), "R412.1"); d.label("SHIFT_SUM", 261, 248)
    w("R412.2", (290, 238), (290, 250), "U2.7"); w((290, 250), (298, 250)); d.link("SHIFTED_SIGNAL", 298, 250, False, "output")
    w("U2.5", (268, 252), (268, 256), (258, 256)); d.label("SHIFT_REF", 258, 256)
    d.text("Quiet 0.94V reference", 324, 196, 1.8, True)
    part("R409", 330, 211, 270); part("R410", 330, 221, 270); part("C401", 344, 221, 270)
    pwr(VREF, 330, 207); w((330, 207), "R409.1"); w("R409.2", "R410.1")
    part("U4", 366, 214, ref_at=(3, -4.5), val_at=(6, 4.5)); w((330, 216), "U4.3"); w((344, 216), "C401.1"); d.label("SHIFT_REF_RAW", 345, 216)
    w("R410.2", (330, 225), (344, 225), "C401.2"); pwr(GA, 337, 225)
    pwr(V3, 364, 207); w((364, 207), "U4.5"); pwr(GA, 364, 221); w((364, 221), "U4.2")
    w("U4.1", (376, 214), (376, 200), (356, 200), (356, 212), "U4.4"); d.label("SHIFT_REF", 377, 214)
    part("U2", 402, 212, ref_at=(1, -4.5), val_at=(3, 4.5)); w((376, 214), "U2.3")
    w("U2.1", (412, 212), (412, 200), (393, 200), (393, 210), "U2.2"); d.label("SPARE_AMP_U2A", 394, 200); d.text("spare amplifier", 396, 219, 1.5)
    d.text("U2 and U4 power", 377, 236, 1.5)
    part("U2", 370, 245, unit=3, ref_at=(-4.5, -1), val_at=(-9, 1)); part("C413", 384, 245, 270); part("C412", 400, 245, 270)
    pwr(V3, 370, 237); w((370, 237), "U2.8"); w((370, 239), (400, 239), "C412.1"); w("C413.1", (384, 239))
    w("U2.4", (400, 251), "C412.2"); w("C413.2", (384, 251)); pwr(GA, 370, 252); w("U2.4", (370, 252))

    # ------------------------------------------------------------ 6 FILTER
    d.box("6  FILTER", ["Removes everything above about 156 kHz, so the STM32 does not see false signals."], 10, 266, 210, 320)
    d.link("SHIFTED_SIGNAL", 30, 298, True, "input"); part("R413", 38, 298); part("R414", 56, 298); w((30, 298), "R413.1")
    w("R413.2", "R414.1"); part("U3", 82, 296, ref_at=(1, -4.5), val_at=(3, 4.5)); w("R414.2", "U3.3")
    part("C402", 60, 284); w((47, 298), (47, 284), "C402.1"); w("C402.2", (74, 284)); d.label("FILTER1_A", 47, 284)
    w("U3.1", (92, 296), (92, 284), (74, 284), (74, 294), "U3.2"); d.label("FILTER1_OUT", 76, 284)
    part("C403", 66, 304, 270); w("C403.1", (66, 298)); pwr(GA, 66, 308); w("C403.2", (66, 308)); d.label("FILTER1_B", 63, 298)
    part("R415", 100, 296); part("R416", 118, 296); w((92, 296), "R415.1"); w("R415.2", "R416.1")
    part("U3", 146, 294, unit=2, ref_at=(1, -4.5), val_at=(3, 4.5)); w("R416.2", "U3.5"); d.label("FILTER2_B", 128, 296)
    part("C404", 124, 283); w((109, 296), (109, 283), "C404.1"); d.label("FILTER2_A", 109, 283); w("C404.2", (138, 283))
    w("U3.7", (156, 294), (156, 283), (138, 283), (138, 292), "U3.6"); d.label("FILTER2_OUT", 141, 283)
    part("C405", 126, 302, 270); part("C406", 126, 310, 270); w("C405.1", (126, 296)); w("C405.2", "C406.1"); d.label("FILTER2_MID", 126, 306)
    pwr(GA, 126, 314); w("C406.2", (126, 314))
    part("R417", 164, 294); w((156, 294), "R417.1"); part("C407", 176, 300, 270); w("R417.2", (180, 294)); w("C407.1", (176, 294))
    pwr(GA, 176, 304); w("C407.2", (176, 304)); d.link("SIGNAL_TO_STM32", 180, 294, False, "output")
    d.text("U3 power", 146, 303, 1.5); part("U3", 158, 309, unit=3, ref_at=(-4.5, -1), val_at=(-9, 1)); part("C414", 192, 311, 270)
    pwr(V3, 192, 305); w((192, 305), "C414.1"); pwr(GA, 192, 315); w("C414.2", (192, 315))
    pwr(V3, 158, 302); w((158, 302), "U3.8"); pwr(GA, 158, 316); w("U3.4", (158, 316))

    # ------------------------------------------------------------ 7 TRIGGER
    d.box("7  TRIGGER", ["Compares the signal with TRIGGER_LEVEL and", "tells the STM32 the moment it crosses."], 214, 266, 314, 320)
    d.link("SHIFTED_SIGNAL", 236, 300, True, "input"); part("R501", 243, 300); w((236, 300), "R501.1")
    part("U7", 266, 298, ref_at=(6, -5), val_at=(9, -3)); w("R501.2", "U7.3")
    d.link("TRIGGER_LEVEL", 248, 290, True, "input"); w((248, 290), (256, 290), (256, 296), "U7.4")
    part("R502", 262, 315); w((252, 300), (252, 315), "R502.1"); w("R502.2", (278, 315), (278, 298), "U7.1"); d.label("TRIGGER_COMPARE", 252, 311, up=True)
    w((278, 298), (282, 298)); d.link("TRIGGER_TO_STM32", 282, 298, False, "output")
    pwr(V3, 264, 291); w((264, 291), "U7.5"); pwr(GA, 264, 305); w("U7.2", (264, 305))
    part("C501", 294, 311, 270); pwr(V3, 294, 307); w((294, 307), "C501.1"); pwr(GA, 294, 315); w("C501.2", (294, 315))
    # ------------------------------------------------------------ notes
    d.box("GOOD TO KNOW", ["Red X over a part = optional, leave it empty.", "R201 feeds only the reference. The chips take 3.3V directly, or they would run short of voltage.",
                           "U8 pin 4 (SD) must go to +5V. Tied to ground it switches the -5V off.",
                           "C206 is fitted + to ground, because its other side is below zero (-5V)."], 318, 266, 456, 290)
    d.finish()
    return d


# ============================================================================
# Outputs
# ============================================================================
def build_library() -> str:
    body = "\n".join(sym_lib_sexpr(s) for s in SYMS.values())
    return f"(kicad_symbol_lib (version 20231120) (generator \"stm32scope_gen\") (generator_version \"1.0\")\n{body}\n)\n"


def build_bom() -> list[dict]:
    rows: dict[tuple, dict] = {}
    for box, parts in BOXES.items():
        for p in parts:
            if p.stock not in ("TP", "NETTIE"):
                r = rows.setdefault((p.stock, p.dnp), {"refs": set(), "boxes": set()})
                r["refs"].add(p.ref)
                r["boxes"].add(box.split()[0])
    out = []
    for st in STOCK.values():
        if st.key in ("TP", "NETTIE"):
            continue
        found = [(dnp, r) for (k, dnp), r in rows.items() if k == st.key] or [(False, None)]
        for dnp, r in found:
            refs = sorted(r["refs"], key=lambda s: (s.rstrip("0123456789"), int(s.lstrip("ABCDEFGHIJKLMNOPQRSTUVWXYZ")))) if r else []
            module = st.key == "WEACT"
            out.append({"RefDes": " ".join(refs) or ("MOD1" if module else "-"), "Qty_Used": 1 if module else 0 if dnp else len(refs),
                        "Qty_Purchased": st.qty_purchased, "Value": st.value, "MPN": st.mpn, "Robu_SKU": st.sku,
                        "Footprint": st.footprint, "Package": st.package,
                        "Schematic_Box": "8" if module else "/".join(sorted(r["boxes"])) if r else "-",
                        "Notes": ("Optional, leave empty. " if dnp else "") + (st.note or ("" if refs or module else "Spare, not placed"))})
    out.sort(key=lambda r: (r["Qty_Used"] == 0, r["Schematic_Box"], r["RefDes"]))
    return out


def main() -> int:
    page = draw()
    (KICAD_DIR / f"{PROJECT}.kicad_sch").write_text(page.render())
    (KICAD_DIR / f"{LIB}.kicad_sym").write_text(build_library())
    pro = KICAD_DIR / f"{PROJECT}.kicad_pro"          # keep the user's project settings, only fix the sheet list
    data = json.loads(pro.read_text())
    data["sheets"] = [[ROOT, "Root"]]
    pro.write_text(json.dumps(data, indent=2) + "\n")
    rows = build_bom()
    with open(BOM_DIR / "bom_rev1_purchased.csv", "w", newline="") as fh:
        wr = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        wr.writeheader()
        wr.writerows(rows)
    bad = [r for r in rows if isinstance(r["Qty_Purchased"], int) and r["Qty_Used"] > r["Qty_Purchased"]]
    for r in bad:
        print(f"NOT ENOUGH STOCK: {r['Value']} uses {r['Qty_Used']}, have {r['Qty_Purchased']}")
    print(f"Wrote one-page schematic ({len({p.ref for p in PARTS})} parts, {len(netlist())} nets), symbol library and BOM")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
