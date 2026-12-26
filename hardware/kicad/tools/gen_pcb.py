#!/usr/bin/env python3
"""
Build STM32Scope.kicad_pcb from STM32Scope.kicad_sch.

    /usr/bin/python3 tools/gen_pcb.py place  WORKDIR     # parts, hand-routed sensitive tracks -> WORKDIR/board.dsn
    java -jar freerouting.jar -de WORKDIR/board.dsn -do WORKDIR/board.ses -mp 100
    /usr/bin/python3 tools/gen_pcb.py finish WORKDIR     # tracks + ground copper + printing -> STM32Scope.kicad_pcb

Needs the Python that ships with KiCad (module pcbnew). Re-running replaces manual edits made in the PCB editor.
Positions are millimetres from the top-left corner of the board.
"""
from __future__ import annotations

import json
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pcbnew
from pcbnew import B_Cu, F_Cu, F_SilkS, FromMM, ToMM, VECTOR2I

KICAD_DIR = Path(__file__).resolve().parent.parent
SCH, PCB, PRO = (KICAD_DIR / f"STM32Scope.{e}" for e in ("kicad_sch", "kicad_pcb", "kicad_pro"))
FP_DIR = Path("/usr/share/kicad/footprints")
ORIGIN = 50.0
W, H = 100.0, 100.0
SPLIT_X, SPLIT_Y = 83.6, 37.4       # digital ground = right of SPLIT_X and below SPLIT_Y (under the module)

PLACE = {  # ref: (x, y, rotation)
    # 2 INPUT
    "J301": (12.8, 21.0, 90), "C303": (18.5, 12.6, 0), "C301": (21.0, 8.9, 0), "C302": (21.0, 16.4, 0),
    "SW1": (22.0, 4.0, 90), "SW2": (38.0, 4.0, 90),
    "R301": (27.2, 14.4, 270), "R302": (30.4, 24.56, 90), "R303": (33.6, 14.4, 270), "R304": (36.8, 24.56, 90),
    "R305": (40.0, 14.4, 270), "R306": (43.2, 24.56, 90), "R307": (46.4, 14.4, 270),
    "C305": (31.0, 8.6, 0), "C304": (33.5, 12.05, 0), "C306": (49.6, 12.6, 270),
    # 3 PROTECT
    "R401": (49.6, 2.6, 0), "R402": (57.22, 5.4, 180), "D401": (53.2, 23.5, 90), "R403": (48.6, 28.4, 0),
    "U1": (55.0, 17.0, 90), "C408": (55.5, 22.0, 0), "C409": (55.5, 12.0, 180),
    # 4 GAIN
    "R404": (68.4, 24.8, 180), "R408": (60.6, 7.8, 0), "R405": (60.6, 11.2, 0), "R406": (60.6, 16.0, 0), "R407": (65.5, 19.4, 0),
    "U6": (76.0, 14.0, 180), "C410": (73.0, 20.9, 0), "C411": (81.2, 10.2, 270),
    # 5 SHIFT
    "R411": (80.6, 3.6, 0), "R412": (94.0, 8.6, 180), "U2": (90.0, 13.6, 180), "C413": (87.4, 16.6, 0), "C415": (95.6, 17.6, 270),
    "U4": (90.0, 21.0, 0), "C412": (94.2, 21.6, 0), "R409": (85.2, 21.2, 270), "R410": (83.6, 26.2, 0), "C401": (87.0, 23.6, 0),
    "R201": (83.6, 29.8, 0), "C207": (85.0, 33.2, 0), "C208": (89.0, 33.2, 0),
    # 6 FILTER
    "R413": (77.6, 33.0, 180), "R414": (67.0, 33.0, 180), "C402": (63.5, 37.2, 0), "C403": (59.6, 43.4, 270), "U3": (66.0, 45.0, 0),
    "R415": (57.4, 50.2, 0), "R416": (68.6, 50.2, 0), "C404": (70.2, 47.85, 0), "C405": (75.2, 45.6, 90), "C406": (75.2, 41.4, 90),
    "C414": (68.8, 42.2, 0), "R417": (67.4, 54.82, 0), "C407": (77.8, 57.6, 180),
    # 7 TRIGGER
    "R501": (62.4, 61.4, 0), "R502": (60.8, 70.4, 0), "U7": (76.0, 65.2, 0), "C501": (78.1, 62.4, 0),
    # 8 STM32 (USB end at the bottom edge)
    "P2": (81.5, 98.0, 180), "P1": (96.74, 98.0, 180), "TP101": (77.6, 70.6, 0), "TP102": (77.6, 74.6, 0),
    "C101": (87.4, 89.0, 90), "C102": (92.6, 91.6, 90), "C201": (90.6, 91.6, 90),
    # 1 POWER
    "L201": (75.6, 88.6, 180), "C202": (67.0, 90.0, 270), "C203": (64.4, 90.0, 270), "DZ1": (60.8, 89.2, 0),
    "U8": (50.0, 88.0, 0), "C209": (53.6, 88.4, 0), "C204": (50.0, 84.4, 180), "C205": (45.2, 88.0, 270), "C206": (39.6, 86.6, 270),
    "C210": (35.6, 88.0, 270), "DZ2": (31.8, 88.0, 180), "NT1": (83.6, 96.72, 0),
}
HOLES = [(3.7, 3.7), (3.7, 96.3), (96.3, 3.7), (74.0, 96.3)]


def V(x, y):
    return VECTOR2I(FromMM(ORIGIN + x), FromMM(ORIGIN + y))


def read_netlist(work: Path):
    out = work / "netlist.xml"
    subprocess.run(["kicad-cli", "sch", "export", "netlist", "--format", "kicadxml", "-o", str(out), str(SCH)], check=True,
                   stdout=subprocess.DEVNULL)
    return ET.parse(out).getroot()


def set_rules():
    """Board rules any low-cost 2-layer factory can make."""
    d = json.loads(PRO.read_text())
    base = dict(d["net_settings"]["classes"][0], clearance=0.2, track_width=0.25, via_diameter=0.7, via_drill=0.3)
    power = dict(base, name="Power", track_width=0.5, priority=0)
    d["net_settings"]["classes"] = [base, power]
    d["net_settings"]["netclass_patterns"] = [{"netclass": "Power", "pattern": p} for p in ("+5V*", "-5V", "+3.3V", "GND_*", "/PUMP_*")]
    ds = d.setdefault("board", {}).setdefault("design_settings", {})
    ds.setdefault("rules", {}).update(min_clearance=0.18, min_track_width=0.2, min_via_diameter=0.6, min_through_hole_diameter=0.3,
                                      min_copper_edge_clearance=0.4, min_hole_to_hole=0.25, min_hole_clearance=0.25,
                                      min_text_height=0.8, min_text_thickness=0.1, min_via_annular_width=0.15)
    PRO.write_text(json.dumps(d, indent=2) + "\n")


def track(b, net, pts, w=0.25, layer=F_Cu):
    for p, q in zip(pts, pts[1:]):
        t = pcbnew.PCB_TRACK(b)
        t.SetStart(p), t.SetEnd(q), t.SetWidth(FromMM(w)), t.SetLayer(layer), t.SetNet(net), t.SetLocked(True)
        b.Add(t)


def via(b, net, p, locked=True):
    v = pcbnew.PCB_VIA(b)
    v.SetPosition(p), v.SetWidth(FromMM(0.7)), v.SetDrill(FromMM(0.3)), v.SetNet(net), v.SetLocked(locked)
    b.Add(v)


def zone(b, net, pts, layer, prio):
    z = pcbnew.ZONE(b)
    z.SetLayer(layer), z.SetNet(net), z.SetAssignedPriority(prio)
    z.SetLocalClearance(FromMM(0.25)), z.SetMinThickness(FromMM(0.25))
    z.SetThermalReliefGap(FromMM(0.3)), z.SetThermalReliefSpokeWidth(FromMM(0.4))
    z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
    o = z.Outline()
    o.NewOutline()
    for x, y in pts:
        o.Append(V(x, y))
    b.Add(z)


def place(work: Path):
    set_rules()
    root = read_netlist(work)
    if PCB.exists():
        PCB.unlink()
    b = pcbnew.NewBoard(str(PCB))
    nets = {}
    pin_net, pin_name = {}, {}
    for n in root.find("nets"):
        ni = pcbnew.NETINFO_ITEM(b, n.get("name"))
        b.Add(ni)
        nets[n.get("name").lstrip("/")] = ni
        for node in n.findall("node"):
            pin_net[(node.get("ref"), node.get("pin"))] = ni
            pin_name[(node.get("ref"), node.get("pin"))] = (node.get("pinfunction") or "").split("_")[0]
    todo = dict(PLACE)
    for c in root.find("components"):
        ref = c.get("ref")
        lib, name = c.findtext("footprint").split(":")
        fp = pcbnew.FootprintLoad(str(FP_DIR / f"{lib}.pretty"), name)
        fp.SetFPID(pcbnew.LIB_ID(lib, name))
        x, y, rot = todo.pop(ref)
        fp.SetReference(ref), fp.SetValue(c.findtext("value"))
        fp.SetPath(pcbnew.KIID_PATH("/" + c.findtext("tstamps").split()[0]))
        for fld in c.find("fields") if c.find("fields") is not None else []:
            if fld.get("name") not in ("Footprint", "Datasheet") and fld.text:
                fp.SetField(fld.get("name"), fld.text)
                fp.GetField(fld.get("name")).SetVisible(False)
        props = {p.get("name") for p in c.findall("property")}
        fp.SetDNP("dnp" in props)
        fp.SetExcludedFromBOM("exclude_from_bom" in props)
        fp.SetPosition(V(x, y)), fp.SetOrientationDegrees(rot)
        for pad in fp.Pads():
            if (ref, pad.GetNumber()) in pin_net:
                pad.SetNet(pin_net[(ref, pad.GetNumber())])
                pad.SetPinFunction(pin_name[(ref, pad.GetNumber())])
        b.Add(fp)
    assert not todo, f"placed but not in schematic: {todo}"
    for i, (x, y) in enumerate(HOLES, 1):
        fp = pcbnew.FootprintLoad(str(FP_DIR / "MountingHole.pretty"), "MountingHole_3.2mm_M3")
        fp.SetReference(f"H{i}"), fp.SetPosition(V(x, y))
        fp.SetAttributes(pcbnew.FP_BOARD_ONLY | pcbnew.FP_EXCLUDE_FROM_BOM | pcbnew.FP_EXCLUDE_FROM_POS_FILES)
        b.Add(fp)
    for p, q in (((0, 0), (W, 0)), ((W, 0), (W, H)), ((W, H), (0, H)), ((0, H), (0, 0))):
        s = pcbnew.PCB_SHAPE(b, pcbnew.SHAPE_T_SEGMENT)
        s.SetStart(V(*p)), s.SetEnd(V(*q)), s.SetLayer(pcbnew.Edge_Cuts), s.SetWidth(FromMM(0.1))
        b.Add(s)

    pad = lambda r: next(p for p in b.FindFootprintByReference(r.split(".")[0]).Pads() if p.GetNumber() == r.split(".")[1]).GetPosition()
    hand_route(b, nets, pad)
    m = 0.5
    for layer in (F_Cu, B_Cu):
        zone(b, nets["GND_ANALOG"], [(m, m), (W - m, m), (W - m, SPLIT_Y - .2), (SPLIT_X - .2, SPLIT_Y - .2), (SPLIT_X - .2, H - m), (m, H - m)], layer, 0)
        zone(b, nets["GND_DIGITAL"], [(SPLIT_X + .2, SPLIT_Y + .2), (W - m, SPLIT_Y + .2), (W - m, H - m), (SPLIT_X + .2, H - m)], layer, 0)
    b.BuildConnectivity()
    pcbnew.SaveBoard(str(PCB), b)
    b = pcbnew.LoadBoard(str(PCB))
    assert pcbnew.ExportSpecctraDSN(b, str(work / "board.dsn"))
    print(f"placed {len(PLACE)} parts, {len(nets)} nets")


def hand_route(b, nets, pad):
    """Tracks where the exact path matters."""
    def go(net, *pts, w=0.25, layer=F_Cu):
        track(b, nets[net], [pad(p) if isinstance(p, str) else V(*p) for p in pts], w, layer)
    # module ground pins that sit left of the split reach the digital ground copper
    go("GND_DIGITAL", "P2.1", (86.0, 98.0), w=0.8)
    go("GND_DIGITAL", "P2.24", (86.0, 39.58), w=0.8)
    # probe signal into the first amplifier: short, on top, away from everything else
    go("PROTECTED_INPUT", "R402.2", (51.4, 7.2), (51.4, 20.8), "D401.3")
    go("PROTECTED_INPUT", "D401.3", (53.2, 21.9), (54.35, 20.75), "U1.3")
    go("PROTECTED_INPUT", (51.4, 20.8), (51.4, 25.6), "R403.1")
    # supply capacitors right at the amplifier pins
    go("+5V_CLEAN", "U1.4", "C408.1", w=0.3)
    go("-5V", "U1.11", "C409.2", w=0.3)
    # -5V pump: smallest possible loops
    go("PUMP_CAP_PLUS", "U8.6", (51.14, 84.6), w=0.5)
    go("PUMP_CAP_MINUS", "U8.3", (50.0, 88.95), (50.0, 86.3), (48.52, 84.82), "C204.2", w=0.4)
    go("-5V", "U8.2", (46.68, 88.0), "C205.2", w=0.5)
    # last resistor and capacitor sit at the STM32 pin that measures
    go("SIGNAL_TO_STM32", "R417.2", "P2.18")
    go("SIGNAL_TO_STM32", "C407.1", (78.75, 54.82))


# ---------------------------------------------------------------- ground vias
def stitch(b):
    """Extra vias that tie the top and bottom ground copper together, first next to small ground pads."""
    nets = {n: b.FindNet(n) for n in ("GND_ANALOG", "GND_DIGITAL")}
    solid = [p for f in b.GetFootprints() for p in f.Pads()]
    copper = list(b.GetTracks())
    r = FromMM(0.35)
    edges = [(f.GetPosition(), FromMM(3.6)) for f in b.GetFootprints() if f.GetReference().startswith("H")]
    added = []

    def try_at(x, y, net):
        right = x > SPLIT_X and y > SPLIT_Y
        if not (1.5 < x < W - 1.5 and 1.5 < y < H - 1.5) or right != (net == "GND_DIGITAL"):
            return False
        if abs(x - SPLIT_X) < 0.9 and y > SPLIT_Y - 0.9 or abs(y - SPLIT_Y) < 0.9 and x > SPLIT_X - 0.9:
            return False
        if 4 < x < 51 and 34.5 < y < 72:                 # keep the printed guide readable
            return False
        pos = V(x, y)
        c = pcbnew.SHAPE_CIRCLE(pos, r)
        for q, d in edges:
            if (q - pos).EuclideanNorm() < d:
                return False
        for q in added:
            if (q - pos).EuclideanNorm() < FromMM(1.2):
                return False
        for it in solid + copper:
            for layer in (F_Cu, B_Cu):
                if it.IsOnLayer(layer) and it.GetEffectiveShape(layer).Collide(c, FromMM(0.26)):
                    return False
        via(b, nets[net], pos, locked=False)
        added.append(pos)
        return True

    import math
    for p in solid:
        if p.GetNetname() in nets and p.GetAttribute() == pcbnew.PAD_ATTRIB_SMD:
            px, py = ToMM(p.GetPosition().x) - ORIGIN, ToMM(p.GetPosition().y) - ORIGIN
            next((1 for d in (0.9, 1.1, 1.3, 1.6, 2.0) for k in range(16)
                  if try_at(px + d * math.cos(k * math.pi / 8), py + d * math.sin(k * math.pi / 8), p.GetNetname())), 0)
    near = len(added)
    for i in range(1, 17):
        for j in range(1, 17):
            x, y = i * 6.0 - 1, j * 6.0 - 1
            try_at(x, y, "GND_DIGITAL" if x > SPLIT_X and y > SPLIT_Y else "GND_ANALOG")
    print(f"ground vias: {near} next to parts, {len(added) - near} spread out")


# ---------------------------------------------------------------- printing on the board
def text(b, s, x, y, size=0.9, bold=False, rot=0, left=False, right=False):
    t = pcbnew.PCB_TEXT(b)
    t.SetText(s), t.SetPosition(V(x, y)), t.SetLayer(F_SilkS)
    t.SetTextSize(VECTOR2I(FromMM(size), FromMM(size))), t.SetTextThickness(FromMM(size * (0.2 if bold else 0.15)))
    t.SetTextAngleDegrees(rot)
    t.SetHorizJustify(pcbnew.GR_TEXT_H_ALIGN_LEFT if left else pcbnew.GR_TEXT_H_ALIGN_RIGHT if right else pcbnew.GR_TEXT_H_ALIGN_CENTER)
    b.Add(t)
    return t


SHORT = {"U1": "OPA1679", "U2": "OPA2350", "U3": "OPA2350", "U4": "OPA320", "U6": "4052", "U7": "MCP6561", "U8": "LM2664",
         "D401": "BAV199W", "TP101": "TEST", "TP102": "TEST", "C303": "1uF opt", "C305": "trim opt"}
TITLES = [("1 POWER", 22.0, 88.0), ("2 INPUT", 33.0, 29.4), ("3 PROTECT", 51.3, 31.8), ("4 GAIN", 68.0, 28.4), ("5 SHIFT", 88.0, 35.6), ("6 FILTER", 62.0, 59.0),
          ("7 TRIGGER", 66.0, 65.6)]
GUIDE = [("STM32Scope", 2.6, True), ("Rev 1.1   1-channel oscilloscope", 1.2, False), ("", 0.6, False),
         ("HOW THE SIGNAL TRAVELS", 1.3, True),
         ("1 POWER     USB 5V to clean +5V and -5V", 1.1, False), ("2 INPUT     probe, AC/DC and 10:1 switches", 1.1, False),
         ("3 PROTECT   stops too-high voltage", 1.1, False), ("4 GAIN      makes it 1x 2x 5x or 10x bigger", 1.1, False),
         ("5 SHIFT     moves it into 0 to 3.3V", 1.1, False), ("6 FILTER    removes false signals", 1.1, False),
         ("7 TRIGGER   says when to start", 1.1, False), ("8 STM32     measures, sends to the PC", 1.1, False), ("", 0.6, False),
         ("MAX 30V   (AC mode: MAX 16V)", 1.5, True), ("NEVER CONNECT TO MAINS", 1.5, True), ("", 0.6, False),
         ("Leave C303 and C305 empty (optional)", 1.1, False)]


def rect_of(bb, grow=0.0):
    return [ToMM(bb.GetLeft()) - ORIGIN - grow, ToMM(bb.GetTop()) - ORIGIN - grow, ToMM(bb.GetRight()) - ORIGIN + grow, ToMM(bb.GetBottom()) - ORIGIN + grow]


def hits(a, rects):
    return any(a[0] < r[2] and r[0] < a[2] and a[1] < r[3] and r[1] < a[3] for r in rects)


def printing(b):
    fps = {f.GetReference(): f for f in b.GetFootprints()}
    busy = []                                       # rectangles no text may touch
    for f in fps.values():
        f.Value().SetVisible(False)
        f.Reference().SetVisible(False)
        busy.append(rect_of(f.GetCourtyard(F_Cu).BBox() if f.GetReference() != "NT1" else f.GetBoundingBox(False), 0.05))
        busy += [rect_of(p.GetBoundingBox(), 0.2) for p in f.Pads()]

    busy += [rect_of(v.GetBoundingBox()) for v in b.GetTracks() if v.Type() == pcbnew.PCB_VIA_T]

    def put(s, x, y, size=0.9, **k):
        t = text(b, s, x, y, size, **k)
        busy.append(rect_of(t.GetBoundingBox()))
        return t
    # fixed labels
    put("PROBE IN", 17.4, 24.6, 1.0, bold=True, rot=90)
    for x, s in ((22.0, "AC"), (24.54, "MID"), (27.08, "DC"), (38.0, "1:1"), (40.54, "MID"), (43.08, "10:1")):
        put(s, x, 1.25, 0.8)
    put("SW1", 18.4, 4.0, 1.0, bold=True), put("SW2", 34.4, 4.0, 1.0, bold=True)
    put("USB THIS END", 89.4, 97.0, 0.85, bold=True), put("8 STM32", 89.2, 60.0, 1.8, bold=True, rot=90)
    for s, x, y in TITLES:
        if x and y:
            put(s, x, y, 1.6, bold=True)
    for ref, x, k in (("P2", 83.0, "left"), ("P1", 95.2, "right")):
        for p in fps[ref].Pads():
            name = p.GetPinFunction().split("_")[0]
            y = ToMM(p.GetPosition().y) - ORIGIN
            if not (ref == "P2" and p.GetNumber() in ("1",)):
                put(name, x, y, 0.8, **{k: True})
    y = 35.5
    for s, size, bold in GUIDE:
        if s:
            t = put(s.split("   ")[0] if s[0].isdigit() else s, 5.0, y + size / 2, size, bold=bold, left=True)
            if s[0].isdigit():
                put(s[12:], 17.0, y + size / 2, size, left=True)
        y += size * 1.75
    # part names: axial resistors carry theirs inside the body, everything else gets the nearest free spot
    lost = []
    for ref, f in sorted(fps.items(), key=lambda kv: -kv[1].GetCourtyard(F_Cu).BBox().GetWidth()):
        if ref[0] in "HJ" or ref in ("P1", "P2", "NT1", "SW1", "SW2"):
            continue
        val = SHORT.get(ref, f.GetValue())
        axial = "R_Axial" in str(f.GetFPID().GetLibItemName())
        c = f.GetCourtyard(F_Cu).BBox()
        x0, y0, x1, y1 = rect_of(c)
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        if axial:
            vert = y1 - y0 > x1 - x0
            small = "DIN0204" in str(f.GetFPID().GetLibItemName())
            if small:
                text(b, val, cx, cy, 0.8, rot=90 if vert else 0)
            else:
                d = 0.55
                text(b, ref, cx - (d if vert else 0), cy - (0 if vert else d), 0.8, rot=90 if vert else 0)
                text(b, val, cx + (d if vert else 0), cy + (0 if vert else d), 0.8, rot=90 if vert else 0)
                continue
        done = False
        for s in ([ref] if axial else [f"{ref} {val}", ref]):
            w, h = len(s) * 0.8 + 0.1, 1.1
            spots = []
            for g in (0.1, 0.4, 0.8, 1.2, 1.7):
                for off in (0, 0.8, -0.8, 1.6, -1.6):
                    spots += [(cx + off, y0 - g - h / 2, 0), (cx + off, y1 + g + h / 2, 0), (x1 + g + w / 2, cy + off, 0), (x0 - g - w / 2, cy + off, 0),
                              (x1 + g + h / 2, cy + off, 90), (x0 - g - h / 2, cy + off, 90)]
            for x, y, rot in spots:
                hw, hh = (w / 2, h / 2) if rot == 0 else (h / 2, w / 2)
                box = [x - hw, y - hh, x + hw, y + hh]
                if box[0] > 0.6 and box[1] > 0.6 and box[2] < W - 0.6 and box[3] < H - 0.6 and not hits(box, busy):
                    text(b, s, x, y, 0.8, rot=rot)
                    busy.append(box)
                    done = True
                    break
            if done:
                break
        if not done:
            lost.append(ref)
    print("no room for the name of:", lost or "none")
    # outline of the STM32 module
    for p, q in (((80.0, 38.0), (98.3, 38.0)), ((98.3, 38.0), (98.3, 99.3)), ((80.0, 38.0), (80.0, 99.3))):
        s = pcbnew.PCB_SHAPE(b, pcbnew.SHAPE_T_SEGMENT)
        s.SetStart(V(*p)), s.SetEnd(V(*q)), s.SetLayer(F_SilkS), s.SetWidth(FromMM(0.2))
        b.Add(s)


def finish(work: Path):
    b = pcbnew.LoadBoard(str(PCB))
    assert pcbnew.ImportSpecctraSES(b, str(work / "board.ses"))
    for tr in b.GetTracks():                        # the router may neck down a hair below the minimum
        if tr.Type() == pcbnew.PCB_TRACE_T and tr.GetWidth() < FromMM(0.2):
            tr.SetWidth(FromMM(0.2))
    for ref, num in (("NT1", "1"), ("NT1", "2"), ("U4", "2")):      # full copper contact instead of thin spokes
        for q in b.FindFootprintByReference(ref).Pads():
            if q.GetNumber() == num:
                q.SetLocalZoneConnection(pcbnew.ZONE_CONNECTION_FULL)
    stitch(b)
    printing(b)
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    b.BuildConnectivity()
    tb = b.GetTitleBlock()
    tb.SetTitle("STM32Scope"), tb.SetRevision("Rev 1.1"), tb.SetDate("2026-12-26")
    pcbnew.SaveBoard(str(PCB), b)
    print("unrouted:", b.GetConnectivity().GetUnconnectedCount(False))


if __name__ == "__main__":
    {"place": place, "finish": finish}[sys.argv[1]](Path(sys.argv[2]).resolve())
