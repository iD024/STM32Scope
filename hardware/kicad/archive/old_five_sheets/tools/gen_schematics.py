#!/usr/bin/env python3
"""
Generate the STM32Scope Rev 1 (V2.1) KiCad 8 hierarchical schematic, its symbol library
and the purchased BOM from ONE netlist description (this file).

    python hardware/kicad/tools/gen_schematics.py        # writes hardware/kicad/*.kicad_sch etc.
    python hardware/kicad/tools/check_schematics.py      # verifies the result

Why generated: every part, footprint, MPN, Robu SKU and net lives in one table below,
so the schematic, the symbol library and bom_rev1_purchased.csv can never disagree.
Edit the tables, re-run, commit the outputs. Layout is "label per pin": each pin gets a
short wire stub ending in a net label / power symbol / hierarchical label, or a
no-connect flag. Electrically exact, ERC-clean by construction, easy to diff.

Sheets (V2.1 section 2):
    STM32Scope.kicad_sch           root, wires the five sheets together
    01_MCU_Core.kicad_sch          M8  WeAct STM32G474 P1/P2 headers
    02_Power_Supply.kicad_sch      M0  USB Pi-filter, LM2664, BZX84 clamps, +3.3V_A RC
    03_Input_Switching.kicad_sch   M1  BNC, SW1/SW2, 10:1 compensated attenuator
    04_Analog_Channel.kicad_sch    M2-M5 protection, buffer, PGA, level shift, AAF, ADC RC
    05_Hardware_Trigger.kicad_sch  M7A MCP6561 comparator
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
DATE = "2026-12-18"
REV = "Rev 1 (V2.1)"
NS = uuid.UUID("5c0be5c0-2d1f-4b7e-9a51-3a7e5c0be5c0")
GRID = 2.54
STUB = 2.54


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
    Stock("WEACT", "WeAct STM32G474CEU6 Core Board V1.0", "WeAct STM32G474CEU6 V1.0", "R191377", "(plugs into P1/P2)", 1, "2x 24-pin 2.54 mm", "M8"),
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
    Stock("R270", "270R 1% 0.25W", "MF25 270R", "R225272", R_AX_0207, 10, "Axial THT DIN0207", "Spare", "Spare / tuning, not placed"),
    Stock("R47", "47R 0.25W", "Metal film 47R 0.25W", "583942", R_AX_0207, 30, "Axial THT DIN0207", "M5"),
    Stock("R20", "20R 1% 0.25W", "MCMF0W4FF200JA50", "R225275", R_AX_0207, 10, "Axial THT DIN0207", "M0"),
    # ---- external parts, not in the Robu order (V2.1 section 6, last line)
    Stock("BNC", "BNC female", "BNC female PCB/panel jack", "EXTERNAL", "Connector_Coaxial:BNC_Amphenol_B6252HB-NPP3G-50_Horizontal", "buy 1", "THT", "M1", "Not in purchased list - buy separately"),
    Stock("SOCK24", "PinSocket 1x24", "2.54 mm 1x24 female header", "EXTERNAL", "Connector_PinSocket_2.54mm:PinSocket_1x24_P2.54mm_Vertical", "buy 2", "THT", "M8", "Not in purchased list - buy separately"),
    Stock("CFILM", "1.0uF 63V film", "1.0uF 63V/100V film (optional)", "EXTERNAL", "Capacitor_THT:C_Rect_L7.2mm_W3.5mm_P5.00mm_FKS2_FKP2_MKS2_MKP2", "optional 1", "THT", "M1", "DNP: fit instead of C301/C302 for a better AC coupling cap"),
    Stock("CTRIM", "5-30pF trimmer", "TC101 5-30pF trimmer (optional)", "EXTERNAL", "Capacitor_THT:C_Trimmer_Vishay_BFC808_THT", "optional 1", "THT", "M1", "DNP: fit to trim 10:1 probe compensation"),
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


HDR_P1 = {   # WeAct STM32G474 core board header P1 (pin numbers from V2.1 section 4)
    1: "+5V", 2: "GND", 3: "3V3", 4: "P1-4",
    5: "PB12", 6: "PB13", 7: "P1-7", 8: "PB15", 9: "PC6", 10: "PA8", 11: "P1-11", 12: "PA10",
    13: "PA11", 14: "PA12", 15: "PA15", 16: "PC10", 17: "PC11", 18: "PB3", 19: "PB4", 20: "PB5",
    21: "PB6", 22: "PB7", 23: "P1-23", 24: "PB9",
}
HDR_P2 = {n: f"P2-{n}" for n in range(1, 25)}
HDR_P2.update({12: "PC4", 13: "PA5", 16: "PA4", 17: "PA1", 24: "PC13"})


def header_sym(name, pins_map):
    pins = []
    for n in range(1, 25):
        pins.append(Pin(str(n), pins_map[n], "passive", 7.62, (12 - n) * GRID, 180))
    return SymDef(name, "P", [Unit(pins, [rect(-5.08, 13 * GRID, 5.08, -13 * GRID)])], (-5.08, -13 * GRID, 7.62, 13 * GRID),
                  description="WeAct STM32G474CEU6 core board header (2.54 mm female socket)")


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
        SymDef("BAV199W", "D", [Unit([Pin("1", "A1", "passive", -7.62, 0, 0), Pin("2", "K2", "passive", 7.62, 0, 180),
                                      Pin("3", "K1A2", "passive", 0, -5.08, 90)],
                                     [poly([(-5.08, 1.27), (-5.08, -1.27), (-2.54, 0), (-5.08, 1.27)], fill="outline"),
                                      poly([(-2.54, 1.27), (-2.54, -1.27)]),
                                      poly([(1.27, 1.27), (1.27, -1.27), (3.81, 0), (1.27, 1.27)], fill="outline"),
                                      poly([(3.81, 1.27), (3.81, -1.27)]), poly([(-5.08, 0), (5.08, 0)]),
                                      poly([(0, 0), (0, -2.54)])])],
               (-7.62, -5.08, 7.62, 1.27), pin_names_hidden=True,
               description="BAV199W dual series low-leakage diode, SOT-323 (1 = A1, 2 = K2, 3 = K1/A2)"),
        SymDef("OPA1679", "U", [opamp_unit("2", "3", "1"), opamp_unit("6", "5", "7"), opamp_unit("9", "10", "8"),
                                opamp_unit("13", "12", "14"), power_unit("4", "11")], (-7.62, -7.62, 7.62, 7.62),
               description="OPA1679 quad FET-input op-amp, TSSOP-14"),
        SymDef("OPA2350", "U", [opamp_unit("2", "3", "1"), opamp_unit("6", "5", "7"), power_unit("8", "4")],
               (-7.62, -7.62, 7.62, 7.62), description="OPA2350 dual 38 MHz RRIO op-amp, MSOP-8"),
        opamp_with_supply("OPA320", "U", "4", "3", "1", "5", "2", "OPA320 20 MHz RRIO op-amp, SOT-23-5 (DBV)"),
        opamp_with_supply("MCP6561", "U", "4", "3", "1", "5", "2", "MCP6561 45 ns push-pull comparator, SOT-23-5 (OT)"),
        ic("CD74HCT4052", "U",
           left=[("12", "X0", "passive"), ("14", "X1", "passive"), ("15", "X2", "passive"), ("11", "X3", "passive"),
                 ("1", "Y0", "passive"), ("5", "Y1", "passive"), ("2", "Y2", "passive"), ("4", "Y3", "passive")],
           right=[("13", "X", "passive"), ("3", "Y", "passive"), ("10", "S0", "input"), ("9", "S1", "input"),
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
        SymDef("SW_SPDT", "SW", [Unit([Pin("2", "COM", "passive", -7.62, 0, 0), Pin("1", "A", "passive", 7.62, 2.54, 180),
                                       Pin("3", "B", "passive", 7.62, -2.54, 180)],
                                      [circle(-2.54, 0, 0.5), circle(2.54, 2.54, 0.5), circle(2.54, -2.54, 0.5),
                                       poly([(-2.032, 0.254), (2.032, 2.286)]), poly([(-5.08, 0), (-3.04, 0)]),
                                       poly([(3.04, 2.54), (5.08, 2.54)]), poly([(3.04, -2.54), (5.08, -2.54)])])],
               (-7.62, -3.81, 7.62, 3.81), description="ON-OFF-ON rocker (RLS-103-A3), pin 2 = common"),
        SymDef("TestPoint", "TP", [Unit([Pin("1", "1", "passive", 0, -2.54, 90, 1.27)], [circle(0, 0, 0.762)])],
               (-1, -2.54, 1, 1), pin_names_hidden=True, pin_numbers_hidden=True, description="Test point"),
        SymDef("PWR_FLAG", "#FLG", [Unit([Pin("1", "pwr", "power_out", 0, 0, 90, 0, hidden=True)],
                                         [poly([(0, 0), (0, 1.27), (-1.016, 1.905), (0, 2.54), (1.016, 1.905), (0, 1.27)])])],
               (-1.1, 0, 1.1, 2.54), power=True, description="Marks a net as driven for ERC"),
        header_sym("WeAct_P1", HDR_P1),
        header_sym("WeAct_P2", HDR_P2),
    ]
    for n in ("+5V_VBUS", "+5V_A", "-5V_A", "+3.3V_D", "+3.3V_A"):
        syms.append(supply_sym(n))
    for n in ("AGND", "DGND"):
        syms.append(ground_sym(n))
    return {s.name: s for s in syms}


SYMS = build_symbols()
POWER_NETS = {"+5V_VBUS", "+5V_A", "-5V_A", "+3.3V_D", "+3.3V_A", "AGND", "DGND"}
GROUND_NETS = {"AGND", "DGND"}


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
# Netlist description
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
    spec_ref: str = ""
    note: str = ""


@dataclass
class Sheet:
    file: str
    name: str
    title: str
    ports: dict[str, str]          # hierarchical port name -> shape (input/output/bidirectional)
    notes: list[str]
    sections: list[tuple[str, list[Part]]] = field(default_factory=list)


def R(ref, a, b, stock, value=None, **kw):
    return Part(ref, "R", stock, {"1": a, "2": b}, value=value, **kw)


def C(ref, a, b, stock, value=None, sym="C", **kw):
    return Part(ref, sym, stock, {"1": a, "2": b}, value=value, **kw)


def header_nets(pmap: dict[int, str], active: dict[str, str]) -> dict[str, str]:
    return {str(n): active.get(nm, "NC") for n, nm in pmap.items()}


# ---- Sheet 01: MCU core (M8) ------------------------------------------------
P1_ACTIVE = {"+5V": "+5V_VBUS", "GND": "DGND", "3V3": "+3.3V_D", "PA8": "CH1_TRIG_IN", "PB7": "PGA_CH1_S0",
             "PB9": "PGA_CH1_S1"}
P2_ACTIVE = {"PA1": "CH1_ADC_IN", "PA4": "V_TRG_DAC_OUT", "PA5": "V_CAL_DAC_OUT"}

SHEET_MCU = Sheet(
    "01_MCU_Core.kicad_sch", "MCU_Core", "M8 - WeAct STM32G474CEU6 core board",
    {"CH1_ADC_IN": "input", "CH1_TRIG_IN": "input", "V_TRG_DAC_OUT": "output",
     "PGA_CH1_S0": "output", "PGA_CH1_S1": "output"},
    [
        "M8: WeAct STM32G474CEU6 core board (Robu R191377) plugs into P1/P2 (2x 1x24 female, 2.54 mm).",
        "Rev 1 ACTIVE: PA1=CH1_ADC_IN (ADC1_IN2), PA4=V_TRG_DAC_OUT (DAC1_OUT1), PA5=V_CAL_DAC_OUT (DAC1_OUT2),",
        "  PA8=CH1_TRIG_IN (TIM1_CH1 AF6), PB7/PB9=PGA_CH1_S0/S1. PC6 LED / PC13 KEY are on the core board (NC here).",
        "INVARIANT NC: PA11/PA12 USB (on-board USB-C), PA13/PA14 SWD (header P3 on the core board),",
        "  PB0/PB1/PB10/PB11/PA6/PA7 = on-board W25Q64 QSPI flash - NEVER CONNECT.",
        "Rev 2 RESERVED (NC flags in Rev 1): PC4 CH2_ADC_IN | PC10/PC11 PGA_CH2_S0/S1 | PB3-PB6 RELAY_CH1/2",
        "  | PB12/PB13/PB15 AD9833 CS/SCK/DATA (SPI2) | PA10 GEN_OUT_ENABLE | PA15 FREQ_CNT_IN (TIM2_ETR).",
        "VERIFY BEFORE LAYOUT: P1-1/2/3 = +5V/GND/3V3 is ASSUMED (not in the V2.1 pin table). Check the WeAct",
        "  silkscreen, edit HDR_P1 in tools/gen_schematics.py and re-run if it differs. Unlisted pins are NC.",
    ],
)
SHEET_MCU.sections = [
    ("Core board headers", [
        Part("P1", "WeAct_P1", "SOCK24", header_nets(HDR_P1, P1_ACTIVE), value="WeAct P1", spec_ref="MOD1 P1"),
        Part("P2", "WeAct_P2", "SOCK24", header_nets(HDR_P2, P2_ACTIVE), value="WeAct P2", spec_ref="MOD1 P2"),
    ]),
    ("Local decoupling and cal output", [
        C("C101", "+3.3V_D", "DGND", "C100N", "100nF"),
        C("C102", "+5V_VBUS", "DGND", "C100N", "100nF"),
        Part("TP101", "TestPoint", "TP", {"1": "V_CAL_DAC_OUT"}, value="V_CAL_DAC_OUT",
             note="PA5 auto-cal DC / test tone; loop to BNC for self-test"),
        Part("TP102", "TestPoint", "TP", {"1": "V_CAL_DAC_OUT"}, value="V_CAL_DAC_OUT (2nd pad)",
             note="Second pad so a clip lead and a probe fit together"),
    ]),
]

# ---- Sheet 02: power (M0) ---------------------------------------------------
SHEET_PWR = Sheet(
    "02_Power_Supply.kicad_sch", "Power_Supply", "M0 - Power distribution and negative rail",
    {},
    [
        "M0: +5V_VBUS (USB, from the core board) -> Pi filter (C201 100n | L201 10uH 1A | C202 22uF + C203 100n) -> +5V_A.",
        "-5V_A: LM2664M6 (SOT-23-6, 40 mA, Rout ~12 R). Flying cap C204 + reservoir C205 = 10uF 25V 1206 X7R, tight to U8.",
        "  Load ~11 mA (OPA1679 + CD74HCT4052) -> -5V_A ~ -4.87 V. Bulk C206 10uF tantalum: '+' to AGND, '-' to -5V_A !",
        "Clamps: DZ1/DZ2 BZX84-C5V6 absorb BAV199W fault current on +5V_A / -5V_A.",
        "+3.3V_A: +3.3V_D -> R201 20R 1% -> C207 0.47uF + C208 100nF (replaces the V2.0 ferrite bead).",
        "AGND and DGND join at ONE point (NT1) next to the core-board GND pin. Spare LM2664 (2nd unit) is not placed.",
    ],
)
SHEET_PWR.sections = [
    ("USB Pi filter", [
        C("C201", "+5V_VBUS", "DGND", "C100N", "100nF"),
        Part("L201", "L", "L10U", {"1": "+5V_VBUS", "2": "+5V_A"}, value="10uH 1A"),
        C("C202", "+5V_A", "AGND", "C22U", "22uF"),
        C("C203", "+5V_A", "AGND", "C100N", "100nF"),
    ]),
    ("Negative rail -5V_A", [
        Part("U8", "LM2664", "LM2664", {"5": "+5V_A", "4": "AGND", "1": "AGND", "6": "CP_P", "3": "CP_N", "2": "-5V_A"},
             spec_ref="U8", note="SD tied low = always on"),
        C("C209", "+5V_A", "AGND", "C100N", "100nF", note="U8 input bypass"),
        C("C204", "CP_P", "CP_N", "C10U", "10uF 25V", note="flying cap"),
        C("C205", "AGND", "-5V_A", "C10U", "10uF 25V", note="output reservoir"),
        C("C206", "AGND", "-5V_A", "CTANT", "10uF 16V Ta", sym="C_Pol", note="pin 1 (+) to AGND"),
        C("C210", "AGND", "-5V_A", "C100N", "100nF"),
    ]),
    ("Rail clamps", [
        Part("DZ1", "D_Zener", "BZX84", {"3": "+5V_A", "1": "AGND"}, value="BZX84-C5V6", spec_ref="DZ1"),
        Part("DZ2", "D_Zener", "BZX84", {"3": "AGND", "1": "-5V_A"}, value="BZX84-C5V6", spec_ref="DZ2"),
    ]),
    ("+3.3V_A / VREF RC filter", [
        R("R201", "+3.3V_D", "+3.3V_A", "R20", "20R 1%"),
        C("C207", "+3.3V_A", "AGND", "C470N", "0.47uF"),
        C("C208", "+3.3V_A", "AGND", "C100N", "100nF"),
    ]),
    ("Star ground and ERC power flags", [
        Part("NT1", "NetTie_2", "NETTIE", {"1": "AGND", "2": "DGND"}, value="AGND-DGND star"),
    ]),
]
PWR_FLAG_NETS = ["+5V_VBUS", "+5V_A", "+3.3V_D", "+3.3V_A", "AGND", "DGND"]

# ---- Sheet 03: input switching (M1) ------------------------------------------
SHEET_IN = Sheet(
    "03_Input_Switching.kicad_sch", "Input_Switching", "M1 - Manual coupling and 10:1 attenuator",
    {"CH1_IN_SW": "output"},
    [
        "M1: J301 BNC -> SW1 (RLS-103-A3 ON-OFF-ON): A = AC via C301||C302 (2x 0.47uF = 0.94uF; or fit C303 1.0uF film),",
        "  centre = open (node held at 0 V by the 1 M divider = 'GND'), B = DC.  SW2: A = 1:1 direct, B = 10:1 tap.",
        "10:1: R301-R306 6x 150k 1% (900k) over R307 100k. Comp: C304 15pF across 900k (+ C305 5-30pF trimmer, DNP),",
        "  C306 180pF across 100k. The 3.3M bias resistor (R403, sheet 04) sits across R307: real ratio 10.27:1",
        "  (simulations/level_shifter_check.py) - firmware/GUI use the measured factor. Input is NOT CAT rated: <= +/-30 V.",
    ],
)
SHEET_IN.sections = [
    ("BNC and AC/GND/DC", [
        Part("J301", "BNC", "BNC", {"1": "BNC_IN", "2": "AGND"}, value="BNC female"),
        C("C301", "BNC_IN", "AC_NODE", "C470N", "0.47uF"),
        C("C302", "BNC_IN", "AC_NODE", "C470N", "0.47uF"),
        C("C303", "BNC_IN", "AC_NODE", "CFILM", "1.0uF 63V film", dnp=True),
        Part("SW1", "SW_SPDT", "RLS103", {"2": "CPL_OUT", "1": "AC_NODE", "3": "BNC_IN"}, value="AC/GND/DC",
             spec_ref="SW1"),
    ]),
    ("10:1 compensated attenuator", [
        R("R301", "CPL_OUT", "ATT_N1", "R150K", "150k 1%"),
        R("R302", "ATT_N1", "ATT_N2", "R150K", "150k 1%"),
        R("R303", "ATT_N2", "ATT_N3", "R150K", "150k 1%"),
        R("R304", "ATT_N3", "ATT_N4", "R150K", "150k 1%"),
        R("R305", "ATT_N4", "ATT_N5", "R150K", "150k 1%"),
        R("R306", "ATT_N5", "ATT_TAP", "R150K", "150k 1%"),
        R("R307", "ATT_TAP", "AGND", "R100K", "100k"),
        C("C304", "CPL_OUT", "ATT_TAP", "C15P", "15pF C0G"),
        C("C305", "CPL_OUT", "ATT_TAP", "CTRIM", "5-30pF trim", sym="C_Trim", dnp=True),
        C("C306", "ATT_TAP", "AGND", "C180P", "180pF C0G"),
    ]),
    ("Range switch", [
        Part("SW2", "SW_SPDT", "RLS103", {"2": "CH1_IN_SW", "1": "CPL_OUT", "3": "ATT_TAP"}, value="1:1 / 10:1",
             spec_ref="SW2"),
    ]),
]

# ---- Sheet 04: analog channel (M2-M5) -----------------------------------------
SHEET_AN = Sheet(
    "04_Analog_Channel.kicad_sch", "Analog_Channel", "M2-M5 - CH1 analog channel (reusable for CH2 in Rev 2)",
    {"CH1_IN_SW": "input", "PGA_CH1_S0": "input", "PGA_CH1_S1": "input", "CH1_ADC_IN": "output",
     "CH1_LS_OUT": "output"},
    [
        "M2: R401+R402 2x 4.7k (9.4k) + D401 BAV199W clamp to +/-5V_A; R403 3.3M DC bias return. U1A OPA1679 unity buffer.",
        "M3: U1B inverting PGA, Rin R404 10k, Rf via U6 CD74HCT4052 X-mux: X0 R405 10k (1x), X1 R406 20k (2x),",
        "  X2 R407 49.9k (4.99x), X3 R408 100k (10x). S0 = PB7, S1 = PB9. Y section unused -> AGND.",
        "  U1C / U1D unused: unity-gain followers with +IN on AGND (OPA1679 C & D terminated).",
        "M4: V1 = 3.3 V * R410/(R409+R410) = 0.9442 V (R409 49.9k, R410 20k, C401 100n), buffered by U4 OPA320.",
        "  U2B: V_ADC = 1.6705 V - 0.76923 * V_PGA  (R411 13k in, R412 10k fb). U2A unused: follower on VREF_BUF.",
        "M5: 4th-order unity-gain Sallen-Key, Rev 1 Option A (as purchased), f-3dB = 156 kHz (simulations/filter_sim.py):",
        "  S1 R413/R414 4.7k, C402 180p (fb), C403 180p (gnd).  S2 R415/R416 4.7k, C404 470p (fb), C405+C406 2x180p series = 90p.",
        "  V2.0 Option B (305.7 kHz): S1 1.00k/1.00k 560p/470p, S2 1.13k/1.13k 1.20n/180p.",
        "ADC RC: R417 47R + C407 470pF C0G, placed AT PA1. CH1_LS_OUT (post-M4) also feeds the trigger comparator.",
    ],
)
SHEET_AN.sections = [
    ("M2 protection and high-Z buffer", [
        R("R401", "CH1_IN_SW", "PROT_MID", "R4K7", "4.7k"),
        R("R402", "PROT_MID", "BUF_IN", "R4K7", "4.7k"),
        Part("D401", "BAV199W", "BAV199W", {"1": "-5V_A", "2": "+5V_A", "3": "BUF_IN"}, spec_ref="D1"),
        R("R403", "BUF_IN", "AGND", "R3M3", "3.3M", spec_ref="R202", note="DC bias return"),
        Part("U1", "OPA1679", "OPA1679", {"2": "BUF_OUT", "3": "BUF_IN", "1": "BUF_OUT"}, unit=1, spec_ref="U1A"),
    ]),
    ("M3 programmable gain", [
        R("R404", "BUF_OUT", "PGA_SUM", "R10K", "10k 1%", note="Rin"),
        Part("U1", "OPA1679", "OPA1679", {"6": "PGA_SUM", "5": "AGND", "7": "PGA_OUT"}, unit=2, spec_ref="U1B"),
        R("R405", "PGA_SUM", "PGA_X0", "R10K", "10k 1%", note="Rf 1x"),
        R("R406", "PGA_SUM", "PGA_X1", "R20K", "20k 1%", note="Rf 2x"),
        R("R407", "PGA_SUM", "PGA_X2", "R49K9", "49.9k 1%", note="Rf 4.99x"),
        R("R408", "PGA_SUM", "PGA_X3", "R100K", "100k", note="Rf 10x"),
        Part("U6", "CD74HCT4052", "HCT4052",
             {"12": "PGA_X0", "14": "PGA_X1", "15": "PGA_X2", "11": "PGA_X3", "13": "PGA_OUT",
              "1": "AGND", "5": "AGND", "2": "AGND", "4": "AGND", "3": "AGND",
              "10": "PGA_CH1_S0", "9": "PGA_CH1_S1", "6": "AGND", "16": "+5V_A", "7": "-5V_A", "8": "AGND"},
             spec_ref="U6"),
        Part("U1", "OPA1679", "OPA1679", {"9": "U1C_OUT", "10": "AGND", "8": "U1C_OUT"}, unit=3,
             note="unused: follower, +IN to AGND"),
        Part("U1", "OPA1679", "OPA1679", {"13": "U1D_OUT", "12": "AGND", "14": "U1D_OUT"}, unit=4,
             note="unused: follower, +IN to AGND"),
        Part("U1", "OPA1679", "OPA1679", {"4": "+5V_A", "11": "-5V_A"}, unit=5),
        C("C408", "+5V_A", "AGND", "C100N", "100nF", note="U1 V+"),
        C("C409", "AGND", "-5V_A", "C100N", "100nF", note="U1 V-"),
        C("C410", "+5V_A", "AGND", "C100N", "100nF", note="U6 VCC"),
        C("C411", "AGND", "-5V_A", "C100N", "100nF", note="U6 VEE"),
    ]),
    ("M4 reference and level shifter", [
        R("R409", "+3.3V_A", "VREF_DIV", "R49K9", "49.9k 1%", spec_ref="R8"),
        R("R410", "VREF_DIV", "AGND", "R20K", "20k 1%", spec_ref="R9"),
        C("C401", "VREF_DIV", "AGND", "C100N", "100nF", note="divider noise filter"),
        Part("U4", "OPA320", "OPA320", {"3": "VREF_DIV", "4": "VREF_BUF", "1": "VREF_BUF", "5": "+3.3V_A", "2": "AGND"},
             spec_ref="U4"),
        C("C412", "+3.3V_A", "AGND", "C100N", "100nF", note="U4"),
        R("R411", "PGA_OUT", "LS_SUM", "R13K", "13k 1%", spec_ref="R6"),
        R("R412", "LS_SUM", "CH1_LS_OUT", "R10K", "10k 1%", spec_ref="R7"),
        Part("U2", "OPA2350", "OPA2350", {"6": "LS_SUM", "5": "VREF_BUF", "7": "CH1_LS_OUT"}, unit=2, spec_ref="U2B"),
        Part("U2", "OPA2350", "OPA2350", {"2": "U2A_OUT", "3": "VREF_BUF", "1": "U2A_OUT"}, unit=1,
             note="unused: follower on VREF_BUF"),
        Part("U2", "OPA2350", "OPA2350", {"8": "+3.3V_A", "4": "AGND"}, unit=3),
        C("C413", "+3.3V_A", "AGND", "C100N", "100nF", note="U2"),
    ]),
    ("M5 anti-aliasing filter and ADC RC", [
        R("R413", "CH1_LS_OUT", "SK1_A", "R4K7", "4.7k", spec_ref="R1"),
        R("R414", "SK1_A", "SK1_B", "R4K7", "4.7k", spec_ref="R2"),
        C("C402", "SK1_A", "SK1_OUT", "C180P", "180pF C0G", spec_ref="C1"),
        C("C403", "SK1_B", "AGND", "C180P", "180pF C0G", spec_ref="C2"),
        Part("U3", "OPA2350", "OPA2350", {"2": "SK1_OUT", "3": "SK1_B", "1": "SK1_OUT"}, unit=1, spec_ref="U3A"),
        R("R415", "SK1_OUT", "SK2_A", "R4K7", "4.7k", spec_ref="R3"),
        R("R416", "SK2_A", "SK2_B", "R4K7", "4.7k", spec_ref="R4"),
        C("C404", "SK2_A", "SK2_OUT", "C470P", "470pF C0G", spec_ref="C3"),
        C("C405", "SK2_B", "SK2_C4M", "C180P", "180pF C0G", spec_ref="C4a"),
        C("C406", "SK2_C4M", "AGND", "C180P", "180pF C0G", spec_ref="C4b"),
        Part("U3", "OPA2350", "OPA2350", {"6": "SK2_OUT", "5": "SK2_B", "7": "SK2_OUT"}, unit=2, spec_ref="U3B"),
        Part("U3", "OPA2350", "OPA2350", {"8": "+3.3V_A", "4": "AGND"}, unit=3),
        C("C414", "+3.3V_A", "AGND", "C100N", "100nF", note="U3"),
        R("R417", "SK2_OUT", "CH1_ADC_IN", "R47", "47R", spec_ref="R10"),
        C("C407", "CH1_ADC_IN", "AGND", "C470P", "470pF C0G", spec_ref="C5"),
    ]),
]

# ---- Sheet 05: hardware trigger (M7A) ------------------------------------------
SHEET_TRG = Sheet(
    "05_Hardware_Trigger.kicad_sch", "Hardware_Trigger", "M7A - Hardware trigger comparator",
    {"CH1_LS_OUT": "input", "V_TRG_DAC_OUT": "input", "CH1_TRIG_IN": "output"},
    [
        "M7A: U7 MCP6561T-E/OT (45 ns, push-pull, +3.3V_A). +IN = CH1_LS_OUT (post-M4) via R501 10k;",
        "  -IN = V_TRG_DAC_OUT (PA4, DAC1_OUT1, 0.13-3.21 V). R502 3.3M OUT -> +IN: hysteresis = 3.3 V * 10k/3.3M = 10 mV.",
        "OUT -> PA8 (TIM1_CH1 input capture). Firmware shifts the trigger index by the AAF group delay (2.56 us).",
    ],
)
SHEET_TRG.sections = [
    ("Comparator", [
        R("R501", "CH1_LS_OUT", "TRG_INP", "R10K", "10k 1%"),
        R("R502", "CH1_TRIG_IN", "TRG_INP", "R3M3", "3.3M", note="hysteresis"),
        Part("U7", "MCP6561", "MCP6561", {"3": "TRG_INP", "4": "V_TRG_DAC_OUT", "1": "CH1_TRIG_IN", "5": "+3.3V_A",
                                          "2": "AGND"}, spec_ref="U7"),
        C("C501", "+3.3V_A", "AGND", "C100N", "100nF", note="U7"),
    ]),
]

SHEETS = [SHEET_MCU, SHEET_PWR, SHEET_IN, SHEET_AN, SHEET_TRG]

# ============================================================================
# Schematic writer
# ============================================================================
DIRS = {0: (-1, 0), 180: (1, 0), 90: (0, 1), 270: (0, -1)}     # screen-space outward stub direction


def label_len(text: str) -> float:
    return len(text) * 1.15 + 2.0


class SheetWriter:
    def __init__(self, sheet_file: str, title: str, path_uuid: str, page: int):
        self.file = sheet_file
        self.title = title
        self.path = path_uuid                 # instance path, e.g. "/<root>/<sheet>"
        self.page = page
        self.items: list[str] = []
        self.pwr_count = 0
        self.u = 0

    def nid(self, *k) -> str:
        self.u += 1
        return uid(self.file, self.u, *k)

    # -- primitives
    def wire(self, x1, y1, x2, y2):
        self.items.append(f"(wire (pts (xy {f(x1)} {f(y1)}) (xy {f(x2)} {f(y2)})) (stroke (width 0) (type default)) "
                          f"(uuid {q(self.nid('w'))}))")

    def text(self, s, x, y, size=1.5, bold=False):
        b = " bold" if bold else ""
        self.items.append(f"(text {q(s)} (exclude_from_sim no) (at {f(x)} {f(y)} 0) "
                          f"(effects (font (size {f(size)} {f(size)}){b}) (justify left bottom)) (uuid {q(self.nid('t'))}))")

    def no_connect(self, x, y):
        self.items.append(f"(no_connect (at {f(x)} {f(y)}) (uuid {q(self.nid('nc'))}))")

    def label(self, name, x, y, d, kind="label", shape="input"):
        ang = {(1, 0): 0, (-1, 0): 180, (0, -1): 90, (0, 1): 270}[d]
        just = "left" if ang in (0, 90) else "right"
        if kind == "label":
            self.items.append(f"(label {q(name)} (at {f(x)} {f(y)} {ang}) (fields_autoplaced yes) "
                              f"(effects (font (size 1.27 1.27)) (justify {just} bottom)) (uuid {q(self.nid('l'))}))")
        else:
            self.items.append(f"(hierarchical_label {q(name)} (shape {shape}) (at {f(x)} {f(y)} {ang}) "
                              f"(fields_autoplaced yes) (effects (font (size 1.27 1.27)) (justify {just})) "
                              f"(uuid {q(self.nid('h'))}))")

    def power(self, net, x, y, d):
        is_gnd = net in GROUND_NETS
        if is_gnd:
            rot = {(0, 1): 0, (1, 0): 90, (0, -1): 180, (-1, 0): 270}[d]
        else:
            rot = {(0, -1): 0, (-1, 0): 90, (0, 1): 180, (1, 0): 270}[d]
        self.pwr_count += 1
        ref = f"#PWR{self.page:01d}{self.pwr_count:02d}"
        self.symbol(net, ref, x, y, net, 1, rot=rot, footprint="", hide_ref=True, val_off=(d[0] * 4.0, d[1] * 4.0))

    def pwr_flag(self, net, x, y):
        self.power(net, x, y, (0, 1) if net in GROUND_NETS else (0, -1))
        y2 = y + (-STUB if net in GROUND_NETS else STUB)
        self.wire(x, y, x, y2)
        self.pwr_count += 1
        ref = f"#FLG{self.page:01d}{self.pwr_count:02d}"
        self.symbol("PWR_FLAG", ref, x, y2, "PWR_FLAG", 1, rot=180 if net not in GROUND_NETS else 0, footprint="",
                    hide_ref=True, val_off=(3.0, 0))

    def symbol(self, lib, ref, x, y, value, unit, rot=0, footprint="", props=None, dnp=False, hide_ref=False,
               val_off=None):
        s = SYMS[lib]
        pins = s.units[unit - 1].pins
        bx0, by0, bx1, by1 = s.body
        ref_xy = (x + bx0, y - by1 - 1.27)
        val_xy = (x + bx0, y - by0 + 2.54)
        if val_off is not None:
            ref_xy = (x, y)
            val_xy = (x + val_off[0], y + val_off[1])
        hid = " hide" if hide_ref or s.power else ""
        o = [f"(symbol (lib_id {q(f'{LIB}:{lib}')}) (at {f(x)} {f(y)} {rot}) (unit {unit}) "
             f"(exclude_from_sim no) (in_bom {'no' if s.power else 'yes'}) (on_board {'no' if s.power else 'yes'}) "
             f"(dnp {'yes' if dnp else 'no'}) (uuid {q(uid(self.path, ref, unit, 'sym'))})",
             f"(property \"Reference\" {q(ref)} (at {f(ref_xy[0])} {f(ref_xy[1])} 0) "
             f"(effects (font (size 1.27 1.27)) (justify left){hid}))",
             f"(property \"Value\" {q(value)} (at {f(val_xy[0])} {f(val_xy[1])} 0) "
             f"(effects (font (size 1.27 1.27)) (justify left)))",
             f"(property \"Footprint\" {q(footprint)} (at {f(x)} {f(y)} 0) (effects (font (size 1.27 1.27)) hide))",
             f"(property \"Datasheet\" \"\" (at {f(x)} {f(y)} 0) (effects (font (size 1.27 1.27)) hide))",
             f"(property \"Description\" {q(s.description)} (at {f(x)} {f(y)} 0) (effects (font (size 1.27 1.27)) hide))"]
        for k, v in (props or {}).items():
            o.append(f"(property {q(k)} {q(v)} (at {f(x)} {f(y)} 0) (effects (font (size 1.27 1.27)) hide))")
        for p in pins:
            o.append(f"(pin {q(p.num)} (uuid {q(uid(self.path, ref, unit, 'pin', p.num))}))")
        o.append(f"(instances (project {q(PROJECT)} (path {q(self.path)} (reference {q(ref)}) (unit {unit}))))")
        o.append(")")
        self.items.append("\n".join(o))

    # -- a part with labelled stubs on every pin
    def part(self, p: Part, x: float, y: float, ports: dict[str, str]):
        s = SYMS[p.sym]
        st = STOCK[p.stock]
        props = {"MPN": st.mpn, "Robu_SKU": st.sku, "Package": st.package}
        if p.spec_ref:
            props["Spec_Ref"] = p.spec_ref
        if p.note:
            props["Note"] = p.note
        self.symbol(p.sym, p.ref, x, y, p.value or st.value, p.unit, footprint=st.footprint, props=props, dnp=p.dnp)
        for pin in s.units[p.unit - 1].pins:
            net = p.nets.get(pin.num)
            if net is None:
                raise ValueError(f"{self.file}: {p.ref} unit {p.unit} pin {pin.num} ({pin.name}) has no net")
            px, py = x + pin.x, y - pin.y
            if net == "NC":
                self.no_connect(px, py)
                continue
            d = DIRS[pin.angle]
            ex, ey = px + d[0] * STUB, py + d[1] * STUB
            self.wire(px, py, ex, ey)
            if net in POWER_NETS:
                self.power(net, ex, ey, d)
            elif net in ports:
                self.label(net, ex, ey, d, kind="hier", shape=ports[net])
            else:
                self.label(net, ex, ey, d)

    def render(self, root_uuid: str, file_uuid: str, paper: str, lib_symbols: str, extra: str = "") -> str:
        return (f"(kicad_sch (version 20231120) (generator \"stm32scope_gen\") (generator_version \"1.0\")\n"
                f"(uuid {q(file_uuid)})\n(paper {q(paper)})\n"
                f"(title_block (title {q(self.title)}) (date {q(DATE)}) (rev {q(REV)}) (company \"STM32Scope\") "
                f"(comment 1 \"Generated by hardware/kicad/tools/gen_schematics.py - edit the script, not this file\") "
                f"(comment 2 \"Source of truth: docs/LIC_Project_Master_Current_Design.md\"))\n"
                f"(lib_symbols\n{lib_symbols}\n)\n" + "\n".join(self.items) + extra + "\n)\n")


def part_extent(p: Part) -> tuple[float, float, float, float]:
    """Screen-space bounding box (relative to the symbol origin) incl. stubs and labels."""
    s = SYMS[p.sym]
    bx0, by0, bx1, by1 = s.body
    xs = [bx0, bx1]
    ys = [-by1 - 3, -by0 + 4]
    for pin in s.units[p.unit - 1].pins:
        net = p.nets.get(pin.num, "NC")
        d = DIRS[pin.angle]
        ext = 0.0 if net == "NC" else STUB + (6.0 if net in POWER_NETS else label_len(net))
        px, py = pin.x + d[0] * ext, -pin.y + d[1] * ext
        xs.append(px)
        ys.append(py)
    return min(xs), min(ys), max(xs), max(ys)


def snap(v: float) -> float:
    return round(v / GRID) * GRID


PAPERS = [("A3", 420, 297), ("A2", 594, 420), ("A1", 841, 594)]


def layout(sheet: Sheet) -> tuple[str, list[tuple[Part, float, float]], list[tuple[str, float, float]], float]:
    for paper, w, h in PAPERS:
        placed, heads = [], []
        x0, y = 15.24, 20.0 + 6.0 * len(sheet.notes) + 6.0
        right = w - 15
        for title, parts in sheet.sections:
            y = snap(y + 4)
            heads.append((title, x0, y))
            y += 5
            x, row_h = x0, 0.0
            for p in parts:
                ex0, ey0, ex1, ey1 = part_extent(p)
                pw, ph = ex1 - ex0, ey1 - ey0
                if x + pw > right and x > x0:
                    x, y = x0, y + row_h + 3
                    row_h = 0.0
                ox, oy = snap(x - ex0 + 1.27), snap(y - ey0 + 1.27)
                placed.append((p, ox, oy))
                x += pw + 6
                row_h = max(row_h, ph)
            y += row_h + 6
        if y < h - 25:
            return paper, placed, heads, y
    raise RuntimeError(f"{sheet.file}: does not fit on A1")


def lib_symbols_for(names: set[str]) -> str:
    return "\n".join(sym_lib_sexpr(SYMS[n], prefix=f"{LIB}:") for n in sorted(names))


def build_subsheet(sheet: Sheet, root_uuid: str, sheet_uuid: str, page: int) -> str:
    w = SheetWriter(sheet.file, f"STM32Scope {sheet.title}", f"/{root_uuid}/{sheet_uuid}", page)
    paper, placed, heads, y_end = layout(sheet)
    w.text(f"{sheet.title}", 15.24, 17.78, size=2.5, bold=True)
    for i, line in enumerate(sheet.notes):
        w.text(line, 15.24, 25.4 + 6.0 * i, size=1.6)
    for title, x, y in heads:
        w.text(title, x, y, size=2.0, bold=True)
    used = set()
    for p, x, y in placed:
        w.part(p, x, y, sheet.ports)
        used.add(p.sym)
    if sheet is SHEET_PWR:
        x = 25.4
        y = snap(y_end + 10)
        w.text("ERC power flags", x - 2.54, y - 5, size=1.6)
        for i, net in enumerate(PWR_FLAG_NETS):
            w.pwr_flag(net, x + i * 25.4, y + (0 if net in GROUND_NETS else 5.08))
        used |= set(PWR_FLAG_NETS) | {"PWR_FLAG"}
    used |= {n for p, _, _ in placed for n in p.nets.values() if n in POWER_NETS}
    return w.render(root_uuid, uid("file", sheet.file), paper, lib_symbols_for(used))


def build_root(root_uuid: str, sheet_uuids: dict[str, str]) -> str:
    w = SheetWriter("STM32Scope.kicad_sch", "STM32Scope Rev 1 (V2.1) - Single-channel DSO + FFT", f"/{root_uuid}", 1)
    w.text("STM32Scope Rev 1 (V2.1) - single-channel DSO + FFT on STM32G474CEU6, pin-locked for Rev 2", 15.24, 17.78,
           size=2.5, bold=True)
    notes = [
        "Signal flow: BNC -> 03 Input_Switching -> CH1_IN_SW -> 04 Analog_Channel -> CH1_ADC_IN (PA1) -> 01 MCU_Core.",
        "Trigger: CH1_LS_OUT (post-M4) -> 05 Hardware_Trigger <- V_TRG_DAC_OUT (PA4); CH1_TRIG_IN -> PA8 (TIM1_CH1).",
        "PGA select: PGA_CH1_S0/S1 (PB7/PB9) -> 04 Analog_Channel. Power nets are global (02 Power_Supply).",
        "Rev 2: duplicate 04_Analog_Channel for CH2 (PC4, PC10/PC11); add FuncGen_M6 (PB12/13/15, PA10) and",
        "FreqCounter_M7B (PA15) sheets; swap 03 for the relay version (PB3-PB6). Nothing in Rev 1 sheets changes.",
    ]
    for i, line in enumerate(notes):
        w.text(line, 15.24, 25.4 + 5.5 * i, size=1.6)

    boxes = []
    x, y = 30.48, 66.04
    sheet_w, gap = 60.96, 22.86
    for i, sh in enumerate(SHEETS):
        n_left = sum(1 for s in sh.ports.values() if s == "input")
        n_right = len(sh.ports) - n_left
        hgt = max(n_left, n_right, 1) * 5.08 + 10.16
        bx = x + (i % 3) * (sheet_w + 2 * gap + 25.4)
        by = y + (i // 3) * 76.2
        boxes.append((sh, bx, by, sheet_w, hgt))

    extra = []
    page = 2
    for sh, bx, by, bw, bh in boxes:
        su = sheet_uuids[sh.file]
        pins = []
        li = ri = 0
        for name, shape in sh.ports.items():
            if shape == "input":
                py = by + 5.08 + li * 5.08
                li += 1
                pins.append(f"(pin {q(name)} {shape} (at {f(bx)} {f(py)} 180) (effects (font (size 1.27 1.27)) "
                            f"(justify left)) (uuid {q(uid(su, 'pin', name))}))")
                w.wire(bx, py, bx - STUB * 2, py)
                w.label(name, bx - STUB * 2, py, (-1, 0))
            else:
                py = by + 5.08 + ri * 5.08
                ri += 1
                pins.append(f"(pin {q(name)} {shape} (at {f(bx + bw)} {f(py)} 0) (effects (font (size 1.27 1.27)) "
                            f"(justify right)) (uuid {q(uid(su, 'pin', name))}))")
                w.wire(bx + bw, py, bx + bw + STUB * 2, py)
                w.label(name, bx + bw + STUB * 2, py, (1, 0))
        extra.append(
            f"(sheet (at {f(bx)} {f(by)}) (size {f(bw)} {f(bh)}) (fields_autoplaced yes) "
            f"(stroke (width 0.1524) (type solid)) (fill (color 0 0 0 0.0000)) (uuid {q(su)})\n"
            f"(property \"Sheetname\" {q(sh.name)} (at {f(bx)} {f(by - 0.7)} 0) "
            f"(effects (font (size 1.27 1.27)) (justify left bottom)))\n"
            f"(property \"Sheetfile\" {q(sh.file)} (at {f(bx)} {f(by + bh + 0.6)} 0) "
            f"(effects (font (size 1.27 1.27)) (justify left top)))\n"
            + "\n".join(pins) +
            f"\n(instances (project {q(PROJECT)} (path {q('/' + root_uuid)} (page {q(str(page))}))))\n)")
        page += 1
    tail = "\n" + "\n".join(extra) + "\n(sheet_instances (path \"/\" (page \"1\")))"
    return w.render(root_uuid, root_uuid, "A3", "", extra=tail)


def build_project(root_uuid: str, sheet_uuids: dict[str, str]) -> str:
    proj = {
        "meta": {"filename": f"{PROJECT}.kicad_pro", "version": 1},
        "boards": [],
        "libraries": {"pinned_footprint_libs": [], "pinned_symbol_libs": []},
        "schematic": {"legacy_lib_dir": "", "legacy_lib_list": [], "page_layout_descr_file": ""},
        "sheets": [[root_uuid, "Root"]] + [[sheet_uuids[s.file], s.name] for s in SHEETS],
        "text_variables": {"REV": REV},
    }
    return json.dumps(proj, indent=2) + "\n"


def build_library() -> str:
    body = "\n".join(sym_lib_sexpr(s) for s in SYMS.values())
    return f"(kicad_symbol_lib (version 20231120) (generator \"stm32scope_gen\") (generator_version \"1.0\")\n{body}\n)\n"


def build_bom() -> list[dict]:
    rows: dict[str, dict] = {}
    for sh in SHEETS:
        for _title, parts in sh.sections:
            for p in parts:
                if p.unit != 1 and p.sym in ("OPA1679", "OPA2350"):
                    continue
                if p.stock in ("TP", "NETTIE"):
                    continue
                key = p.stock + ("|DNP" if p.dnp else "")
                r = rows.setdefault(key, {"refs": [], "spec": [], "sheets": set(), "p": p})
                r["refs"].append(p.ref)
                if p.spec_ref:
                    r["spec"].append(p.spec_ref)
                r["sheets"].add(sh.file.split("_")[0])
    out = []
    for key, r in rows.items():
        st = STOCK[r["p"].stock]
        dnp = key.endswith("|DNP")
        out.append({
            "RefDes": " ".join(sorted(set(r["refs"]), key=lambda s: (s.rstrip("0123456789"), int("0" + "".join(c for c in s if c.isdigit()))))),
            "Qty_Used": 0 if dnp else len(set(r["refs"])),
            "Qty_Purchased": st.qty_purchased,
            "Value": st.value,
            "MPN": st.mpn,
            "Robu_SKU": st.sku,
            "Footprint": st.footprint,
            "Package": st.package,
            "Block": st.block,
            "Sheet": "/".join(sorted(r["sheets"])),
            "Spec_Ref": " ".join(r["spec"]),
            "Notes": ("DNP (footprint only). " if dnp else "") + st.note,
        })
    used = {r["p"].stock for r in rows.values()}
    for st in STOCK.values():  # stock that is bought but not placed (spares, the core board itself)
        if st.key not in used and st.key not in ("TP", "NETTIE"):
            out.append({"RefDes": "MOD1" if st.key == "WEACT" else "-", "Qty_Used": 1 if st.key == "WEACT" else 0,
                        "Qty_Purchased": st.qty_purchased, "Value": st.value, "MPN": st.mpn, "Robu_SKU": st.sku,
                        "Footprint": st.footprint, "Package": st.package, "Block": st.block,
                        "Sheet": "01" if st.key == "WEACT" else "-",
                        "Spec_Ref": "MOD1" if st.key == "WEACT" else "",
                        "Notes": st.note or ("Plugs into P1/P2" if st.key == "WEACT" else "Not placed")})
    order = {k: i for i, k in enumerate(["M8", "M0", "M1", "M2", "M2/M3", "M3", "M3/M4", "M4", "M4/M5", "M5", "M2/M5",
                                         "M1/M5", "M1/M0", "M1/M3", "M3/M4/M7A", "M2/M7A", "M7A", "Global", "Spare"])}
    out.sort(key=lambda r: (order.get(r["Block"], 50), r["RefDes"]))
    return out


def check_stock_usage() -> list[str]:
    """Placed quantity must not exceed what was purchased."""
    problems = []
    for row in build_bom():
        if isinstance(row["Qty_Purchased"], int) and row["Qty_Used"] > row["Qty_Purchased"]:
            problems.append(f"{row['Value']}: uses {row['Qty_Used']} but only {row['Qty_Purchased']} purchased")
    return problems


def main() -> int:
    root_uuid = uid("root")
    sheet_uuids = {s.file: uid("sheet", s.file) for s in SHEETS}
    for page, sh in enumerate(SHEETS, start=2):
        (KICAD_DIR / sh.file).write_text(build_subsheet(sh, root_uuid, sheet_uuids[sh.file], page))
    (KICAD_DIR / f"{PROJECT}.kicad_sch").write_text(build_root(root_uuid, sheet_uuids))
    (KICAD_DIR / f"{PROJECT}.kicad_pro").write_text(build_project(root_uuid, sheet_uuids))
    (KICAD_DIR / f"{LIB}.kicad_sym").write_text(build_library())
    (KICAD_DIR / "sym-lib-table").write_text(
        "(sym_lib_table\n  (version 7)\n"
        f"  (lib (name \"{LIB}\")(type \"KiCad\")(uri \"${{KIPRJMOD}}/{LIB}.kicad_sym\")(options \"\")"
        "(descr \"STM32Scope generated symbols\"))\n)\n")

    BOM_DIR.mkdir(parents=True, exist_ok=True)
    rows = build_bom()
    with open(BOM_DIR / "bom_rev1_purchased.csv", "w", newline="") as fh:
        wr = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        wr.writeheader()
        wr.writerows(rows)

    problems = check_stock_usage()
    for p in problems:
        print("STOCK PROBLEM:", p)
    print(f"Wrote {len(SHEETS) + 1} schematics, symbol library, project and BOM ({len(rows)} lines) to {KICAD_DIR.parent}")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
