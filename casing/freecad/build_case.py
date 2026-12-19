# Meshnode case generator for FreeCAD (run with freecadcmd or from the FreeCAD macro editor).
# Units: mm.  Build frame: X = case length (USB end at X=0, antenna whip points to -X),
# Y = case width (antenna side Y>0, switch side Y<0), Z = up (bottom of case at Z=0).
# The finished parts are mirrored across Y=0 at the end (see 'handedness fix'), so in the
# saved files the switch is on +Y and the antenna block on -Y, matching the real board.
# Sources: antenna/battery dims from the Inventor parts (ACIS data), PCB/USB/switch/holes
# from pcb/meshnode.kicad_pcb + KiCad STEP export, layout from the V1 casing.
import os, math
import FreeCAD as App, Part
from FreeCAD import Vector as V

OUT = os.path.dirname(os.path.abspath(__file__))

# ---------------- parameters ----------------
L, W = 79.72, 54.32          # main body outside
H = 20.32                    # total height (as printed V1)
SPLIT = 10.16                # parting plane = antenna axis height (as printed V1)
FLOOR = 2.03                 # bottom floor (as printed V1)
LID = 2.03                   # top lid
WALL = 2.03
CORNER_R = 3.0              # plan-view corners (case + antenna block)
INNER_R = 1.5               # inside corner where the antenna block meets the case
EDGE_R = 1.5                # top and bottom outer edges
FLAP_R = 0.0                # bottom corners of the screw flaps (0 = square)
TOL = 0.15                   # print clearance per side

PCB_T = 1.6
PCB_Z = 12.45                # PCB underside height (as printed V1)
def kicad_to_case(kx, ky):   # KiCad (x, y) -> case (X, Y)
    return (ky - 92.18, -(kx - 40.005) - 2.14)
PCB_HOLES = [kicad_to_case(x, y) for x, y in
             [(42.926, 42.926), (87.122, 42.926), (42.926, 87.122), (87.122, 87.122)]]

# screws M2x6 (head d3.84 x 0.91)
SCREW_CLEAR = 2.3
SCREW_PILOT = 1.7
HEAD_D, HEAD_H = 3.84, 0.91
BOSS_D = 6.0
# PCB screws: driven from above through the PCB into the bottom bosses (hidden inside)
PCB_PILOT_DEPTH = 5.0        # pilot hole depth below the boss top

# case screws: horizontal, through top-case tabs that hang into recesses in the bottom case
TAB_W = 11.0                 # tab width along the wall
FLAP_TOL = 0.10              # clearance under and behind the screw flaps
FLAP_SIDE_TOL = 0.05         # clearance at the sides of the screw flaps (tight, so the halves don't shift)
TAB_T = WALL - FLAP_TOL       # tab thickness (outer face flush with the case)
TAB_Z0 = 2.5                 # tab bottom edge
CS_Z = 6.2                   # screw height
CB_DEPTH = 0.9               # head counterbore depth in the tab
WBOSS_W, WBOSS_D = 9.0, 6.0  # inner boss behind each wall tab (width, depth inward from the wall)
PILOT_END = 8.0              # pilot depth measured from the outer face

# battery 65.65 x 36.40 x 10.10
BAT = (65.65, 36.40, 10.10)
BAT_X0, BAT_X1 = -68.03, -2.03   # battery bay (as printed V1)
BAT_Y0, BAT_Y1 = -45.43, -8.89

# lip joint (hides the seam)
LIP_T = 1.0
LIP_H = 1.5

# antenna (from antenna.ipt): local u = 0 at hex underside, + toward whip
ANT_Y = 8.5                  # axis offset from main body side wall
ANT_Z = SPLIT
HEX_X = -26.75               # case X of the hex underside (stem side)
def ax(u): return HEX_X - u  # local antenna u -> case X
HEX_AF, HEX_T = 8.0, 2.172
NECK_D, NECK_L = 6.4, 6.08
BODY_D, BODY_L = 13.0, 101.6
TAPER_L, WHIP_D = 29.38, 6.108
WHIP_TOP = 186.05
STEM_D, STEM_L = 2.888, 16.0
SHOULDER_X = ax(HEX_T + NECK_L)          # = -35.0, body shoulder rests on this face

PRO_Y = ANT_Y + 13.0 / 2 + 3.0 + 0.5   # = 18.5: antenna body (Ø13) sits on the flat face, 0.5 clear of the corner radius
PRO_X0 = SHOULDER_X          # block runs from the shoulder face to the USB end
CHAMFER = (12.0, 14.5)       # (along X, along Y) of the chamfered outer corner

# ---------------- helpers ----------------
def box(x0, x1, y0, y1, z0, z1):
    return Part.makeBox(x1 - x0, y1 - y0, z1 - z0, V(x0, y0, z0))

def rbox(x0, x1, y0, y1, z0, z1, r):
    b = box(x0, x1, y0, y1, z0, z1)
    if r <= 0: return b
    edges = [e for e in b.Edges if abs(e.Vertexes[0].Z - e.Vertexes[1].Z) > 1e-6]
    return b.makeFillet(r, edges)

def cyl_z(x, y, d, z0, z1):
    return Part.makeCylinder(d / 2, z1 - z0, V(x, y, z0), V(0, 0, 1))

def cyl_x(x0, x1, y, z, d):
    return Part.makeCylinder(d / 2, x1 - x0, V(x0, y, z), V(1, 0, 0))

def hex_prism_x(x0, x1, yc, zc, af):
    r = af / math.sqrt(3)   # centre-to-corner
    pts = [V(x0, yc + r * math.cos(math.radians(a)), zc + r * math.sin(math.radians(a)))
           for a in (0, 60, 120, 180, 240, 300, 360)]   # corners on the parting plane, flats top/bottom
    return Part.Face(Part.makePolygon(pts)).extrude(V(x1 - x0, 0, 0))

def halfspace(z0, z1):
    return box(-300, 100, -100, 100, z0, z1)

# ---------------- outer shell ----------------
# Outline in plan: main box + antenna block with its chamfered corner. Every corner of
# the outline gets rounded by offsetting the 2D face (convex corners: CORNER_R,
# the inside corner where the block meets the case: INNER_R), then the top and
# bottom outer edges get EDGE_R.
cx, cy = CHAMFER
outline = Part.Face(Part.makePolygon([
    V(-L, -W, 0), V(0, -W, 0), V(0, PRO_Y - cy, 0), V(-cx, PRO_Y, 0),
    V(PRO_X0, PRO_Y, 0), V(PRO_X0, 0, 0), V(-L, 0, 0), V(-L, -W, 0)]))
outline = outline.makeOffset2D(-CORNER_R, join=0).makeOffset2D(CORNER_R, join=0)   # round convex
outline = outline.makeOffset2D(INNER_R, join=0).makeOffset2D(-INNER_R, join=0)     # round concave
outer = outline.extrude(V(0, 0, H))
rim = [e for e in outer.Edges if abs(e.BoundBox.ZMax - e.BoundBox.ZMin) < 1e-6]
outer = outer.makeFillet(EDGE_R, rim)

cavity = rbox(-L + WALL, -WALL, -W + WALL, -WALL, FLOOR, H - LID, 1.0)
shell = outer.cut(cavity)

# ---------------- antenna mount (cut through both halves) ----------------
HEX_RIB = 2.0                # rib behind the hex (holds its stem-side face)
ant_cuts = [
    cyl_x(SHOULDER_X - 1, ax(HEX_T) , ANT_Y, ANT_Z, NECK_D + 2 * TOL + 0.1),         # neck through the wall
    hex_prism_x(ax(HEX_T) - 0.12, ax(0) + 0.12, ANT_Y, ANT_Z, HEX_AF + 2 * TOL),     # coin slot
    cyl_x(ax(0) - 0.1, ax(-STEM_L) + 0.75, ANT_Y, ANT_Z, 3.4),                        # stem + wire
    # Hollow block: behind the hex rib the block is open space joined to the main cavity
    # (the case wall between them is removed), so the wire is free to route anywhere.
    outline.makeOffset2D(-WALL, join=0).extrude(V(0, 0, H - LID - FLOOR)).translated(V(0, 0, FLOOR))
        .common(box(ax(-HEX_RIB) + 0.12, -WALL, -WALL - 0.5, PRO_Y, FLOOR - 1, H)),
]
for c in ant_cuts: shell = shell.cut(c)

# ---------------- port openings ----------------
# Port openings copied from the printed V1 case, positioned relative to the PCB underside.
# USB-C: 9.14 wide, from PCB_Z + 2.54 up to the lid, top corners r1.27.
usb_c = -(64.86 - 40.005) - 2.14               # connector centre (KiCad x 64.86), build frame
USB_W = 9.14 + 0.28                             # printed V1 width + 0.28
usb_y0, usb_y1 = usb_c - USB_W / 2, usb_c + USB_W / 2   # centred on the connector
# As on the printed case: the notch in the top half runs down to the joint, and a tongue on
# the bottom half's end wall rises into it to form the bottom edge of the port.
USB_FLOOR = PCB_Z + 2.54
usb = Part.makeBox(WALL + 2, usb_y1 - usb_y0, (H - LID) - SPLIT, V(-WALL - 1, usb_y0, SPLIT))
usb = usb.makeFillet(1.27, [e for e in usb.Edges if e.BoundBox.XLength > 1e-6
                            and abs(e.BoundBox.ZMin - (H - LID)) < 1e-6])
# switch: 4.32 wide (printed V1), knob height plus TOL above and below
sw_x0, sw_x1 = -42.93, -38.61
sw_z0, sw_z1 = PCB_Z - 3.69 - TOL, PCB_Z - 1.68 + TOL   # knob spans PCB_Z-3.69..-1.68; TOL clearance above and below
switch = box(sw_x0, sw_x1, -W - 1, -W + WALL + 0.5, sw_z0, sw_z1)
openings = [usb, switch]
for c in openings: shell = shell.cut(c)

# ---------------- split into halves with lip joint ----------------
lip_ring = rbox(-L + WALL - LIP_T, -WALL + LIP_T, -W + WALL - LIP_T, -WALL + LIP_T, SPLIT, SPLIT + LIP_H, 1.0 + LIP_T) \
           .cut(rbox(-L + WALL, -WALL, -W + WALL, -WALL, SPLIT - 1, SPLIT + LIP_H + 1, 1.0))
lip_gap = rbox(-L + WALL - LIP_T - TOL, -WALL + LIP_T + TOL, -W + WALL - LIP_T - TOL, -WALL + LIP_T + TOL,
               SPLIT - 0.01, SPLIT + LIP_H + TOL, 1.0 + LIP_T + TOL) \
          .cut(rbox(-L + WALL, -WALL, -W + WALL, -WALL, SPLIT - 1, SPLIT + LIP_H + 2, 1.0))
for c in ant_cuts + openings: lip_ring = lip_ring.cut(c)
# Switch hole: no lip across it (it would bridge over the hole as an overhang); the top half
# fills its lip groove there instead, so the hole's top edge is solid top-half wall.
sw_lipcut = box(sw_x0 - TOL, sw_x1 + TOL, -W - 1, -W + WALL + LIP_T + 0.5, SPLIT - 0.5, SPLIT + LIP_H + 1)
lip_ring = lip_ring.cut(sw_lipcut)

bottom = shell.common(halfspace(-1, SPLIT)).fuse(shell.common(lip_ring)).removeSplitter()
top = shell.common(halfspace(SPLIT, H + 1)).cut(lip_gap).removeSplitter()
top = top.fuse(box(sw_x0, sw_x1, -W, -W + WALL, sw_z1, SPLIT + LIP_H + TOL + 0.01).common(shell)).removeSplitter()
usb_tongue = box(-WALL, 0, usb_y0 + FLAP_TOL, usb_y1 - FLAP_TOL, SPLIT - 0.3, USB_FLOOR)
bottom = bottom.fuse(usb_tongue).removeSplitter()

# ---------------- bottom case internals ----------------
for (x, y) in PCB_HOLES:   # solid bosses, blind pilot from the top: nothing shows outside
    bottom = bottom.fuse(cyl_z(x, y, BOSS_D, FLOOR - 0.5, PCB_Z))
for (x, y) in PCB_HOLES:
    bottom = bottom.cut(cyl_z(x, y, SCREW_PILOT, PCB_Z - PCB_PILOT_DEPTH, PCB_Z + 1))
# battery locating ribs (top at 9.8, below the parting plane)
RIB_T, RIB_Z = 1.2, 9.8
ribs = [box(-40, -14, BAT_Y1, BAT_Y1 + RIB_T, FLOOR - 0.5, RIB_Z),
        box(-35, -14, BAT_Y0 - RIB_T, BAT_Y0, FLOOR - 0.5, RIB_Z),
        box(BAT_X0 - RIB_T, BAT_X0, -41, -13, FLOOR - 0.5, RIB_Z),
        box(-60, -48, BAT_Y1, BAT_Y1 + RIB_T, FLOOR - 0.5, RIB_Z),
        box(-60, -48, BAT_Y0 - RIB_T, BAT_Y0, FLOOR - 0.5, RIB_Z)]
for r in ribs: bottom = bottom.fuse(r)
bottom = bottom.removeSplitter()

# ---------------- side screw tabs joining the halves ----------------
# Each flap: (centre of the flap on the outer face, inward normal, flap width,
# screw offsets along the wall from the flap centre, inner bosses?).
# Placed clear of the battery, the switch, the USB end (battery runs to that wall) and
# the antenna body (it would block a screwdriver on the long side next to it).
BLOCK_FACE = (PRO_X0 + CORNER_R, -CHAMFER[0] - 1.5)  # flat part of the antenna block face (X), clear of both roundings
SIDE_MID = -L / 2                                  # middle of the switch side
END_MID = -W / 2                                   # middle of the far end wall
FLAPS = [
    # far end wall: one flap, two screws, symmetric about the wall centre
    (V(-L, END_MID, CS_Z), V(1, 0, 0), 36.0, (-12.5, 12.5), True),
    # switch side: two flaps symmetric about the middle of the side
    (V(SIDE_MID - 24.0, -W, CS_Z), V(0, 1, 0), TAB_W, (0.0,), True),
    (V(SIDE_MID + 24.0, -W, CS_Z), V(0, 1, 0), TAB_W, (0.0,), True),
    # antenna block: wide flap centred on the block's flat face, screw in the middle (boss inside the hollow block)
    (V(sum(BLOCK_FACE) / 2, PRO_Y, CS_Z), V(0, -1, 0), (BLOCK_FACE[1] - BLOCK_FACE[0]) - 3.0, (0.0,), True),
]
def tangent(n): return V(-n.y, n.x, 0)
CASE_SCREWS = [(p + tangent(n) * o, n, boss) for p, n, w, offs, boss in FLAPS for o in offs]

def aabb(p, n, a0, a1, w, z0, z1):
    """Box spanning a0..a1 along normal n from p, +-w/2 along the wall, z0..z1."""
    t = V(-n.y, n.x, 0)
    c = [p + n * a0 + t * (w / 2), p + n * a1 - t * (w / 2)]
    return box(min(c[0].x, c[1].x), max(c[0].x, c[1].x), min(c[0].y, c[1].y), max(c[0].y, c[1].y), z0, z1)
def flap_box(p, n, a0, a1, w, z0, z1, r):
    """aabb() with the two bottom corners (seen from outside) rounded to r."""
    b = aabb(p, n, a0, a1, w, z0, z1)
    nx = abs(n.x) > 0.5
    edges = [e for e in b.Edges if abs(e.BoundBox.ZMax - z0) < 1e-6 and abs(e.BoundBox.ZMin - z0) < 1e-6
             and ((e.BoundBox.XLength > 1e-6) if nx else (e.BoundBox.YLength > 1e-6))]
    return b.makeFillet(r, edges) if r > 0 and edges else b
def cyl_n(p, n, a0, a1, d):
    return Part.makeCylinder(d / 2, a1 - a0, p + n * a0, n)

for p, n, w, offs, boss in FLAPS:
    q = V(p.x, p.y, 0)
    # recess (also interrupts the lip so the flap can be full wall thickness above the split)
    bottom = bottom.cut(flap_box(q, n, -1, WALL, w + 2 * FLAP_SIDE_TOL, TAB_Z0 - FLAP_TOL, SPLIT + LIP_H + 0.5, FLAP_R + FLAP_SIDE_TOL if FLAP_R > 0 else 0))
    top = top.fuse(flap_box(q, n, 0, TAB_T, w, TAB_Z0, SPLIT + LIP_H + 0.3, FLAP_R))                      # flap
for p, n, boss in CASE_SCREWS:
    q = V(p.x, p.y, 0)
    if boss:
        # the boss inside the antenna block stops under the antenna stem
        z1 = ANT_Z - STEM_D / 2 - 0.7 if p.y > 0 else SPLIT - 0.3
        bottom = bottom.fuse(aabb(q, n, WALL - 0.01, WALL + WBOSS_D, WBOSS_W, FLOOR - 0.5, z1))
        for c in ant_cuts[:3]: bottom = bottom.cut(c)     # keep the neck, hex and stem pockets clear
    bottom = bottom.cut(cyl_n(p, n, WALL - 0.1, PILOT_END, SCREW_PILOT))
    top = top.cut(cyl_n(p, n, -1, TAB_T + 0.5, SCREW_CLEAR))
    top = top.cut(cyl_n(p, n, -1, CB_DEPTH, HEAD_D + 0.4))
bottom = bottom.removeSplitter()
top = top.removeSplitter()

# ---------------- reference parts (for fit checks, not printed) ----------------
def antenna():
    parts = [cyl_x(ax(0), ax(-STEM_L), ANT_Y, ANT_Z, STEM_D),
             hex_prism_x(ax(HEX_T), ax(0), ANT_Y, ANT_Z, HEX_AF),
             cyl_x(ax(HEX_T + NECK_L), ax(HEX_T), ANT_Y, ANT_Z, NECK_D),
             cyl_x(ax(HEX_T + NECK_L + BODY_L), ax(HEX_T + NECK_L), ANT_Y, ANT_Z, BODY_D)]
    u0 = HEX_T + NECK_L + BODY_L
    parts.append(Part.makeCone(BODY_D / 2, WHIP_D / 2, TAPER_L, V(ax(u0), ANT_Y, ANT_Z), V(-1, 0, 0)))
    u1 = u0 + TAPER_L
    r_tip = WHIP_D / 2
    parts.append(cyl_x(ax(WHIP_TOP - r_tip), ax(u1), ANT_Y, ANT_Z, WHIP_D))
    parts.append(Part.makeSphere(r_tip, V(ax(WHIP_TOP - r_tip), ANT_Y, ANT_Z)))
    s = parts[0]
    for p in parts[1:]: s = s.fuse(p)
    return s.removeSplitter()

def pcb_assembly():
    xs = [-2.18 - 50, -2.18]; ys = [-52.14, -2.14]
    board = rbox(xs[0], xs[1], ys[0], ys[1], PCB_Z, PCB_Z + PCB_T, 3.0)
    for (x, y) in PCB_HOLES: board = board.cut(cyl_z(x, y, 2.2, PCB_Z - 1, PCB_Z + 3))
    def kbox(kx0, kx1, ky0, ky1, z0, z1):
        (X0, Y1), (X1, Y0) = kicad_to_case(kx0, ky0), kicad_to_case(kx1, ky1)
        return box(min(X0, X1), max(X0, X1), min(Y0, Y1), max(Y0, Y1), PCB_Z + z0, PCB_Z + z1)
    comps = [kbox(55.97, 73.75, 68.84, 89.8, 1.51, 2.60),     # XIAO module
             kbox(60.39, 69.33, 84.02, 91.32, 2.54, 5.81),    # USB-C receptacle (height as seen in the printed V1)
             kbox(59.51, 70.51, 47.13, 58.73, 1.51, 4.56),    # Wio-SX1262
             kbox(80.66, 84.91, 76.85, 82.35, -1.01, 4.79),   # J1 PicoBlade
             kbox(85.43, 89.83, 47.23, 55.83, -4.79, 0.0),    # SW2 body (underside)
             kbox(86.53, 93.83, 47.73, 53.33, -3.69, -1.68)]  # SW2 knob
    return board, comps

def battery():
    return box(BAT_X1 - BAT[0], BAT_X1, (BAT_Y0 + BAT_Y1) / 2 - BAT[1] / 2, (BAT_Y0 + BAT_Y1) / 2 + BAT[1] / 2,
               FLOOR, FLOOR + BAT[2])

def pcb_screw(x, y):          # M2x6 from above: head on the PCB, shank into the boss
    top_z = PCB_Z + PCB_T
    head = cyl_z(x, y, HEAD_D, top_z, top_z + HEAD_H)
    return head.fuse(cyl_z(x, y, 1.91, top_z - 5.82, top_z))

def case_screw(p, n):         # M2x6 horizontal: head in the tab counterbore
    head = cyl_n(p, n, CB_DEPTH - HEAD_H, CB_DEPTH, HEAD_D)
    return head.fuse(cyl_n(p, n, CB_DEPTH, CB_DEPTH + 5.82, 1.91))

ant = antenna()
bat = battery()
screws = [pcb_screw(x, y) for (x, y) in PCB_HOLES] + [case_screw(p, n) for p, n, _ in CASE_SCREWS]

# ---------------- handedness fix ----------------
# Everything above is built in a frame that is the mirror image of the real device
# (with the USB end to the right, seen from above, the real switch is on the far side).
# Mirror across the long axis so the case matches the printed V1 case and the KiCad board.
def M(shape): return shape.mirror(V(0, 0, 0), V(0, 1, 0))
bottom, top, ant, bat = M(bottom), M(top), M(ant), M(bat)
screws = [M(x) for x in screws]
CASE_SCREWS = [(V(p.x, -p.y, p.z), V(n.x, -n.y, n.z), b) for p, n, b in CASE_SCREWS]

# ---------------- detailed PCB assembly (KiCad STEP export, same models as Inventor) ----------------
# Regenerate with:  kicad-cli pcb export step --subst-models --force -o pcb_assembly.step ../../pcb/meshnode.kicad_pcb
PCB_STEP = os.path.join(OUT, "pcb_assembly.step")
PCB_GROUPS = [("XIAO", "XIAO_nRF52840"), ("Wio", "Wio_SX1262"), ("530480210", "J1_PicoBlade"),
              ("SW_Slide", "SW2_Switch"), ("meshnode_PCB", "PCB")]
def load_pcb():
    import Import
    tmp = App.newDocument("pcb_tmp")
    Import.insert(PCB_STEP, tmp.Name)
    # KiCad STEP (x, y_up) -> case: X = -y - 92.18, Y = x - 37.865, Z = z + PCB_Z
    P = App.Placement(V(-92.18, -37.865, PCB_Z), App.Rotation(V(0, 0, 1), 90))
    def walk(o):
        out = []
        if o.TypeId == "Part::Feature" and not o.Shape.isNull() and not any(k in o.Label for k in ("copper", "via")):
            sh = o.Shape.copy(); sh.Placement = P.multiply(o.getGlobalPlacement()); out.append(sh)
        for c in (getattr(o, "Group", None) or o.OutList): out += walk(c)
        return out
    groups = {}
    for r in [o for o in tmp.Objects if not o.InList]:
        for c in (getattr(r, "Group", None) or r.OutList):
            name = next((n for k, n in PCB_GROUPS if k in c.Label), None)
            if name: groups.setdefault(name, []).extend(walk(c))
    App.closeDocument(tmp.Name)
    return {n: Part.makeCompound(v) for n, v in groups.items()}
pcb_parts = load_pcb()

# ---------------- checks ----------------
def clash(a, b):
    sol = b.Solids if b.ShapeType == "Compound" else [b]
    tot = 0.0
    for x in sol:
        if not a.BoundBox.intersect(x.BoundBox): continue
        try: tot += a.common(x).Volume
        except Exception: return -1
    return tot
report = ["missing PCB parts: %s" % [n for _, n in PCB_GROUPS if n not in pcb_parts]]
for name, part in (("bottom", bottom), ("top", top)):
    report.append("%s: valid=%s solids=%d volume=%.0f mm3" % (name, part.isValid(), len(part.Solids), part.Volume))
    report.append("  vs antenna      %.3f" % clash(part, ant))
    report.append("  vs battery      %.3f" % clash(part, bat))
    for n, sh in pcb_parts.items(): report.append("  vs %-13s %.3f" % (n, clash(part, sh)))
    report.append("  vs screws       %s  (thread bite in 1.7 pilot is expected)" % [round(clash(part, x), 2) for x in screws])
report.append("bottom vs top     %.3f" % clash(bottom, top))
report.append("battery vs parts  %s" % {n: round(clash(bat, sh), 3) for n, sh in pcb_parts.items()})
print("\n".join(report))
open(os.path.join(OUT, "fit_report.txt"), "w").write("\n".join(report) + "\n")

# ---------------- save ----------------
doc = App.newDocument("meshnode_case")
def add(name, shape):
    o = doc.addObject("Part::Feature", name); o.Shape = shape; return o
add("BottomCase", bottom); add("TopCase", top)
ref = doc.addObject("App::DocumentObjectGroup", "Reference")
for n, sh in [("Antenna", ant), ("Battery", bat)] + list(pcb_parts.items()) + \
             [("Screw%d" % i, x) for i, x in enumerate(screws)]:
    ref.addObject(add(n, sh))

# Exploded view in the FreeCAD file only (placements; STEP/STL below stay assembled).
# Set EXPLODE = True for the exploded view.
EXPLODE = False
if EXPLODE:
    def lift(name, v): doc.getObject(name).Placement.Base = v
    lift("Battery", V(0, 0, 12))
    for n in pcb_parts: lift(n, V(0, 0, 30))
    for i in range(len(PCB_HOLES)): lift("Screw%d" % i, V(0, 0, 45))
    lift("TopCase", V(0, 0, 65))
    for i, (p, n, _) in enumerate(CASE_SCREWS):            # case screws: up with the top, pulled out sideways
        lift("Screw%d" % (len(PCB_HOLES) + i), V(0, 0, 65) - n * 14)
    lift("Antenna", V(0, -22, 0))                          # slid out sideways from its slot
doc.recompute()
doc.saveAs(os.path.join(OUT, "meshnode_case.FCStd"))
bottom.exportStep(os.path.join(OUT, "bottom_case.step"))
top.exportStep(os.path.join(OUT, "top_case.step"))
import Mesh
# STLs are print-oriented: bottom on its floor, top flipped onto its lid, both resting on Z=0.
top_print = top.copy(); top_print.rotate(V(0, 0, 0), V(1, 0, 0), 180)
top_print.translate(V(0, 0, -top_print.BoundBox.ZMin))
for name, x in (("bottom_case", bottom), ("top_case", top_print)):
    m = Mesh.Mesh(x.tessellate(0.02)); m.write(os.path.join(OUT, name + ".stl"))
print("saved to", OUT)
