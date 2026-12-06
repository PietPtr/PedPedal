"""3D-printable bottom plate for one bare module, so it can stand on the floor without the
plate sandwich. Per mounting hole, from below:

    M3 x 6 button head -> plate -> M3 x 5 male-female standoff (stud up) -> PCB -> M3 nut

The same standoffs and screws as under the back plate in plates.py. The screw heads sit in
counterbores, so the plate lies flat. Two ribs under the footswitch stop just short of the PCB:
a stomp bends the board by `rib_gap` at most, then goes straight into the plate and the floor.

    uv run --group dev mech/bottom.py    # writes mech/out/bottom_plate.stl and check renders
                                         # bottom_plate_{top,bottom,module}.png

Print flat, underside down, no supports: the hole above each counterbore starts with two
0.2 mm bridging layers (a slot, then a square), so it bridges cleanly.
"""
import argparse
import math
import tempfile
from dataclasses import dataclass, fields
from pathlib import Path

import plates
from plates import Params

ROOT = plates.ROOT
PCB = ROOT / 'pcb' / 'footswitch.kicad_pcb'


@dataclass
class BottomParams:
    margin: float = 1.0           # plate edge outside the board edge
    plate_corner_radius: float = 3.0
    base: float = 2.4             # plate thickness away from the bosses
    boss_d: float = 10.0
    floor: float = 2.0            # material between the screw head and the standoff
    head_d: float = 6.2           # ISO 7380 M3 head is 5.7
    head_h: float = 2.2           # head is 1.65
    hole: float = 3.4
    layer: float = 0.2            # for the bridging steps
    rib_w: float = 2.0
    rib_len: float = 12.0         # along x, centred on the switch. Longer hits R9's/R1's leads
    rib_from: float = 6.3         # inner rib face to the switch centre, in y. Pads end at 5.2
    rib_gap: float = 0.2          # rib top to PCB underside
    pad_clearance: float = 1.0    # wanted gap between a rib and any pad


def boss_top(b):
    return b.head_h + b.floor


def pads(path):
    """(x, y, radius) of every pad, board-local mm (origin top-left, y down)."""
    pcb = plates.sx.parse(Path(path).read_text())
    f = plates._find
    edge = next(r for r in f(pcb, 'gr_rect') if f(r, 'layer')[0][1] == 'Edge.Cuts')
    ox, oy = (min(float(f(edge, k)[0][i]) for k in ('start', 'end')) for i in (1, 2))
    out = []
    for fp in f(pcb, 'footprint'):
        at = f(fp, 'at')[0]
        fx, fy = float(at[1]), float(at[2])
        rot = math.radians(float(at[3])) if len(at) > 3 else 0.0
        for pd in f(fp, 'pad'):
            px, py = map(float, f(pd, 'at')[0][1:3])
            sx_, sy_ = map(float, f(pd, 'size')[0][1:3])
            x = fx + px * math.cos(rot) + py * math.sin(rot)
            y = fy - px * math.sin(rot) + py * math.cos(rot)
            out.append((x - ox, y - oy, max(sx_, sy_) / 2))
    return out


def ribs(b, board):
    """(x0, y0, x1, y1) of each rib, board-local."""
    sx_, sy_ = board['parts']['SW1']
    x0, x1 = sx_ - b.rib_len / 2, sx_ + b.rib_len / 2
    return [(x0, sy_ - b.rib_from - b.rib_w, x1, sy_ - b.rib_from),
            (x0, sy_ + b.rib_from, x1, sy_ + b.rib_from + b.rib_w)]


def check(p, b, board):
    errors = []
    for r in ribs(b, board):
        for x, y, rad in pads(PCB):
            dx = max(r[0] - x, 0, x - r[2])
            dy = max(r[1] - y, 0, y - r[3])
            if math.hypot(dx, dy) < rad + b.pad_clearance:
                errors.append(f'rib {r} comes within {b.pad_clearance} mm of the pad at ({x:.1f}, {y:.1f})')
    for x, y in board['holes']:
        if min(x, y, board['w'] - x, board['h'] - y) + b.margin < b.head_d / 2 + 1:
            errors.append(f'counterbore at ({x}, {y}) is too close to the plate edge')
    if p.pcb_spacer - p.lead_stub + boss_top(b) - b.base < p.under_clearance:
        errors.append('cut leads come too close to the plate')
    if errors:
        raise SystemExit('\n'.join(errors))
    return [f'plate {board["w"] + 2 * b.margin:.0f} x {board["h"] + 2 * b.margin:.0f} mm, '
            f'{boss_top(b) + p.pcb_spacer + p.pcb_thickness:.1f} mm from the floor to the PCB top',
            f'screw: M3 x {b.floor + 4:.0f} button head ({b.floor:g} mm floor + 4 mm into the standoff)']


def build(p, b, board):
    """The plate, z = 0 at its underside, x/y with the origin at the board's bottom-left corner
    (y up), as assembly.py places the boards."""
    import cadquery as cq

    W, H = board['w'] + 2 * b.margin, board['h'] + 2 * b.margin
    to_xy = lambda x, y: (x, board['h'] - y)
    outline = lambda h: (cq.Workplane('XY').sketch().rect(W, H).vertices().fillet(b.plate_corner_radius)
                         .finalize().extrude(h).translate((board['w'] / 2, board['h'] / 2, 0)))
    plate = outline(b.base)
    holes = [to_xy(x, y) for x, y in board['holes']]
    top = boss_top(b)
    bosses = cq.Workplane('XY').pushPoints(holes).circle(b.boss_d / 2).extrude(top)
    plate = plate.union(bosses.intersect(outline(top)))
    rib_h = top + p.pcb_spacer - b.rib_gap
    for x0, y0, x1, y1 in ribs(b, board):
        (cx, cy) = to_xy((x0 + x1) / 2, (y0 + y1) / 2)
        plate = plate.union(cq.Workplane('XY').box(x1 - x0, y1 - y0, rib_h, centered=(True, True, False))
                            .translate((cx, cy, 0)).edges('|Z').fillet(0.5))
    L = b.layer
    for x, y in holes:
        cut = (cq.Workplane('XY').circle(b.head_d / 2).extrude(b.head_h)
               .union(cq.Workplane('XY').workplane(offset=b.head_h).rect(b.head_d, b.hole).extrude(L))
               .union(cq.Workplane('XY').workplane(offset=b.head_h + L).rect(b.hole, b.hole).extrude(L))
               .union(cq.Workplane('XY').circle(b.hole / 2).extrude(top + 1)))
        plate = plate.cut(cut.translate((x, y, 0)))
    return plate


def renders(out, p, b, board, plate):
    import cadquery as cq
    import assembly
    from assembly import Assy

    a = Assy(name='plate')
    a.add(plate, name='plate', color=assembly.C_WALL)
    assembly.render(a, out / 'bottom_plate_top.png', (-25, 45), zoom=1.2)
    assembly.render(a, out / 'bottom_plate_bottom.png', (-25, -45), zoom=1.2, fine=True)

    z_pcb = boss_top(b) + p.pcb_spacer
    with tempfile.TemporaryDirectory() as tmp:
        step = Path(tmp) / 'board.step'
        refs = set(board['parts']) - assembly.MODULE1_ONLY
        assembly.export_board(step, refs, 0.0)
        a.add(Assy.importStep(str(step)), name='module', loc=cq.Location((0, board['h'], z_pcb)))
    spacer = assembly.mf_up(p.pcb_spacer, p.stud)
    screw = assembly.button_screw(b.floor + 4)
    nut = assembly.nut(5.5, 2.4, 3.0)
    for k, (x, y) in enumerate(board['holes']):
        x, y = x, board['h'] - y
        a.add(spacer, name=f'spacer_{k}', color=assembly.C_BRASS, loc=cq.Location((x, y, boss_top(b))))
        a.add(screw, name=f'screw_{k}', color=assembly.C_STEEL,
              loc=cq.Location((x, y, b.head_h - 1.65), (1, 0, 0), 180))
        a.add(nut, name=f'nut_{k}', color=assembly.C_STEEL, loc=cq.Location((x, y, z_pcb + p.pcb_thickness)))
    assembly.render(a, out / 'bottom_plate_module.png', (-60, 15), zoom=1.3)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--out', default=ROOT / 'mech' / 'out', type=Path)
    ap.add_argument('--no-renders', dest='renders', action='store_false')
    for cls in (Params, BottomParams):
        for f in fields(cls):
            ap.add_argument(f'--{f.name.replace("_", "-")}', type=float, default=f.default)
    a = ap.parse_args()
    p = Params(**{f.name: getattr(a, f.name) for f in fields(Params)})
    b = BottomParams(**{f.name: getattr(a, f.name) for f in fields(BottomParams)})

    import cadquery as cq

    board = plates.read_board(PCB)
    for line in check(p, b, board):
        print(line)
    plate = build(p, b, board)
    a.out.mkdir(parents=True, exist_ok=True)
    stl = a.out / 'bottom_plate.stl'
    cq.exporters.export(plate, str(stl), tolerance=0.02, angularTolerance=0.1)
    print(f'wrote {stl}')
    if a.renders:
        renders(a.out, p, b, board, plate)
        print(f'renders: {a.out}/bottom_plate_{{top,bottom,module}}.png')


if __name__ == '__main__':
    main()
