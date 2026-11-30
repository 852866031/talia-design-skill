"""DXF -> per-floor SVG + zone areas. Usage: python plan.py <version_dir> [<prev_version_dir>]"""
import html, json, sys
from pathlib import Path
import ezdxf
from ezdxf import path as ezpath

# brief colour code (SPEC 9.2): E_ black, N_ red, D_ green, RU_ blue, R yellow
COLORS = {"E": "#111", "N": "#c0392b", "D": "#1e9e3a", "RU": "#1f66b4", "R": "#e0b000", "A": "#b5b5b5"}
# Optional project/floors.json: {"1": {"label": "一层", "window": [x0, x1, y0, y1]}, ...} in DXF units.
# Without it the whole drawing is one view.


def color(layer):
    return COLORS.get(layer.split("_")[0], "#c0c")


def dashed(layer):
    return "Below" in layer or "Above" in layer


def svg_for(msp, x0, x1, y0, y1):
    out = []

    def add(e, layer):
        try:
            pts = list(ezpath.make_path(e).flattening(0.05))
        except Exception:
            return
        if len(pts) < 2 or max(p.x for p in pts) < x0 or min(p.x for p in pts) > x1:
            return
        d = "M" + " L".join(f"{p.x:.3f},{p.y:.3f}" for p in pts)
        w = 0.5 if layer == "A_Centerline" else 1.1
        extra = ' stroke-dasharray="6 4"' if dashed(layer) else ""
        out.append(f'<path d="{d}" stroke="{color(layer)}" stroke-width="{w}"{extra} data-layer="{html.escape(layer)}"/>')

    for e in msp:  # layers switched off in the file (R, A_Lighter, E_Slab, E_Above) are drawn anyway
        L = e.dxf.layer
        if e.dxftype() == "INSERT":  # N_Stairs blocks
            for v in e.virtual_entities():
                add(v, L)
        elif e.dxftype() == "POINT":
            p = e.dxf.location
            if x0 <= p.x <= x1:
                out.append(f'<circle cx="{p.x:.3f}" cy="{p.y:.3f}" r="0.35" fill="{color(L)}"/>')
        else:
            add(e, L)
    # viewBox in metres; y flipped so DXF y-up reads correctly
    return (f'<svg xmlns="http://www.w3.org/2000/svg" class="dxf" viewBox="{x0} {-y1} {x1 - x0} {y1 - y0}">'
            f'<style>.dxf path{{vector-effect:non-scaling-stroke}}</style>'
            f'<g transform="scale(1,-1)" fill="none">' + "".join(out) + "</g></svg>")


def poly_area(p):
    return abs(sum(p[i][0] * p[i - 1][1] - p[i - 1][0] * p[i][1] for i in range(len(p)))) / 2


def inside(pt, poly):
    x, y, c = pt[0], pt[1], False
    for i in range(len(poly)):
        (ax, ay), (bx, by) = poly[i], poly[i - 1]
        if (ay > y) != (by > y) and x < (bx - ax) * (y - ay) / (by - ay) + ax:
            c = not c
    return c


def zone_areas(msp, zones):
    """Zone area = sum of closed A_Room polylines whose centroid lies in the zone (SPEC 9.4 option 1);
    without an A_Room layer it falls back to the zone outline (an estimate)."""
    rooms = []
    for e in msp.query('LWPOLYLINE[layer=="A_Room"]'):
        if e.closed:
            p = [(x, y) for x, y, *_ in e.get_points()]
            rooms.append((p, (sum(x for x, _ in p) / len(p), sum(y for _, y in p) / len(p))))
    for z in zones:
        if rooms:
            z["area"] = round(sum(poly_area(p) for p, c in rooms if inside(c, z["polygon"])))
            z["area_basis"] = "A_Room"
        else:
            z["area"] = round(poly_area(z["polygon"]))
            z["area_basis"] = "区域外轮廓估算"
    return zones


def build(vdir, prev=None):
    vdir = Path(vdir)
    msp = ezdxf.readfile(vdir / "plan.dxf").modelspace()
    fl = vdir.parents[1] / "floors.json"
    if fl.exists():
        floors = json.loads(fl.read_text())
    else:
        from ezdxf import bbox
        b = bbox.extents(msp)
        pad = max(b.size.x, b.size.y) * 0.02
        floors = {"1": {"label": "平面图", "window": [b.extmin.x - pad, b.extmax.x + pad, b.extmin.y - pad, b.extmax.y + pad]}}
    for f, v in floors.items():
        (vdir / f"render_{f}.svg").write_text(svg_for(msp, *v["window"]))
    (vdir / "floors.json").write_text(json.dumps([[f, v["label"]] for f, v in floors.items()], ensure_ascii=False))
    src = Path(prev) / "zones.json" if prev else vdir / "zones.json"
    zones = json.loads(src.read_text()) if src.exists() else []
    (vdir / "zones.json").write_text(json.dumps(zone_areas(msp, zones), ensure_ascii=False, indent=1))


if __name__ == "__main__":
    build(*sys.argv[1:])
