"""Penang Town Hall and City Hall, built in Blender at real scale (metres).

Run with Blender's Python module (bpy 5.3):
    python build_halls.py --out out [--render]
Writes penang_halls.blend, penang_halls.glb, collision.png + collision.json (the walkable-ground mask
for the web walk-through) and, with --render, three Cycles renders.

The geometry is written in a Y-up frame (x right, y up, z towards the Padang) and converted
to Blender's Z-up frame as it is added, so +Y in Blender points away from the Padang.
Footprints are scaled to building outlines from Overture Maps (OpenStreetMap data);
heights and all detail are estimates from two drone photos, not survey measurements.
"""
import bpy, bmesh, math, os, sys, json
from mathutils import Matrix, Vector, Euler
from mathutils.geometry import tessellate_polygon

HERE = os.path.dirname(os.path.abspath(__file__))
ARGS = sys.argv[1:]
OUT = os.path.abspath(ARGS[ARGS.index('--out') + 1]) if '--out' in ARGS else os.path.join(HERE, 'out')
os.makedirs(OUT, exist_ok=True)

# ---------------------------------------------------------------- site parameters
# These defaults are only a fallback. site.json (written by fit_footprints.py) places both halls where the map
# has them, with scale factors that make each footprint match its mapped outline, and adds the surroundings.
SITE = {'th_pos': (-82.0, -6.0), 'th_rot': 0.0, 'th_scale': 1.0, 'ch_pos': (0.0, 0.0), 'ch_rot': 0.0, 'ch_scale': 1.0,
        'th_plan': [(20, 0), (20, -22), (-20, -22), (-20, 0)], 'th_portico': {'w': 11.0, 'd': 4.6},
        'ch_plan': {'D': 24.0, 'rear': [-13.0, 13.0, -40.0], 'porch_w': 13.2, 'porch_d': 6.6, 'pav_proj': 1.5},
        'context': [], 'water': [], 'ground': [], 'green': [], 'roads': [], 'walks': [], 'trees': [], 'area': [-300, -300, 300, 300]}
if os.path.exists(os.path.join(HERE, 'site.json')):
    SITE.update(json.load(open(os.path.join(HERE, 'site.json'))))

# ---------------------------------------------------------------- scene
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.unit_settings.system = 'METRIC'
scene.world = bpy.data.worlds.new('World')


def hexc(h):
    c = [int(h.lstrip('#')[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple(x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4 for x in c)


PALETTE = {  # name: (sRGB hex, roughness, metallic)
    'TH_Wall': ('#e8c560', .8, 0), 'TH_Trim': ('#f6f2e7', .7, 0), 'Shutter': ('#efe3c2', .8, 0), 'Line': ('#b3a27a', .8, 0),
    'TH_Roof': ('#a9502f', .85, 0), 'RoofCap': ('#c86a46', .8, 0), 'Relief': ('#e6dcc4', .8, 0), 'Lettering': ('#3a3128', .6, 0),
    'CH_Wall': ('#f3f2ec', .8, 0), 'CH_Trim': ('#dddbd2', .7, 0), 'Groove': ('#bdbbb2', .8, 0), 'Slate': ('#59606a', .6, 0),
    'Glass': ('#262d36', .12, .25), 'Dark': ('#2a2522', .8, 0), 'Pole': ('#d7d7d7', .35, .6),
    'Ground': ('#7f7d77', .95, 0), 'Paving': ('#9b968c', .9, 0), 'Asphalt': ('#4f5154', .9, 0), 'Mark': ('#e8e6df', .8, 0),
    'Grass': ('#5a8638', .95, 0), 'RedPath': ('#b0553c', .9, 0), 'Promenade': ('#b9b2a4', .9, 0), 'Sea': ('#2a6575', .15, 0),
    'Context': ('#d8d2c6', .9, 0), 'RoofFlat': ('#8f4a33', .9, 0), 'ContextRoof': ('#bfb8ab', .9, 0),
    'Trunk': ('#5a4a3a', .9, 0), 'Trunk2': ('#8a7a62', .9, 0), 'Leaf': ('#3d6a2c', .9, 0), 'Leaf2': ('#557f33', .9, 0), 'Palm': ('#4d8a3a', .9, 0),
}
MAT = {}
for name, (hx, rough, metal) in PALETTE.items():
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = next(n for n in m.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
    b.inputs['Base Color'].default_value = (*hexc(hx), 1)
    b.inputs['Roughness'].default_value = rough
    b.inputs['Metallic'].default_value = metal
    m.diffuse_color = (*hexc(hx), 1)
    MAT[name] = m


def conv(v):
    """Y-up (x, y, z) -> Blender Z-up (x, -z, y). A proper rotation, so face winding is kept."""
    return Vector((v.x, -v.z, v.y))


# ---------------------------------------------------------------- primitives (Y-up, outward faces)
def lathe(profile, n, caps=True):
    """profile = [(radius, y), ...] bottom to top, revolved round the y axis."""
    verts, faces, rings = [], [], []
    for r, y in profile:
        if r < 0.002:
            rings.append([len(verts)]); verts.append((0, y, 0)); continue
        rings.append(list(range(len(verts), len(verts) + n)))
        verts += [(r * math.cos(2 * math.pi * i / n), y, r * math.sin(2 * math.pi * i / n)) for i in range(n)]
    for a, b in zip(rings, rings[1:]):
        for i in range(n):
            j = (i + 1) % n
            if len(a) > 1 and len(b) > 1: faces.append((a[i], b[i], b[j], a[j]))
            elif len(b) > 1: faces.append((a[0], b[i], b[j]))
            elif len(a) > 1: faces.append((a[i], b[0], a[j]))
    if caps and len(rings[0]) > 1: faces.append(tuple(rings[0]))
    if caps and len(rings[-1]) > 1: faces.append(tuple(reversed(rings[-1])))
    return verts, faces


def box_geo():
    v = [((i & 1) - .5, ((i >> 1) & 1) - .5, ((i >> 2) & 1) - .5) for i in range(8)]
    f = [(4, 5, 7, 6), (1, 0, 2, 3), (5, 1, 3, 7), (0, 4, 6, 2), (6, 7, 3, 2), (0, 1, 5, 4)]
    return v, f


def area2(pts):
    return sum(pts[i][0] * pts[(i + 1) % len(pts)][1] - pts[(i + 1) % len(pts)][0] * pts[i][1] for i in range(len(pts))) / 2


def clean(loop):
    out = []
    for p in loop:
        if not out or abs(p[0] - out[-1][0]) + abs(p[1] - out[-1][1]) > 1e-6: out.append(p)
    if len(out) > 1 and abs(out[0][0] - out[-1][0]) + abs(out[0][1] - out[-1][1]) < 1e-6: out.pop()
    return out


def _cap(loops):
    pts = [p for l in loops for p in l]
    tris = tessellate_polygon([[Vector((x, y, 0)) for x, y in l] for l in loops])
    out = []
    for t in tris:
        a, b, c = (pts[i] for i in t)
        if (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]) < 0: t = (t[0], t[2], t[1])
        out.append(tuple(t))
    return pts, out  # counter-clockwise seen from +z


def norm_loops(loops):
    loops = [clean(l) for l in loops]
    return [l if (area2(l) > 0) == (i == 0) else l[::-1] for i, l in enumerate(loops)]


def extrude(loops, depth):
    """Shape (outer loop + holes) in the xy plane, extruded from z=0 to z=depth."""
    loops = norm_loops(loops)
    pts, tris = _cap(loops)
    n = len(pts)
    verts = [(x, y, 0) for x, y in pts] + [(x, y, depth) for x, y in pts]
    faces = [(a + n, b + n, c + n) for a, b, c in tris] + [(a, c, b) for a, b, c in tris]
    o = 0
    for l in loops:
        m = len(l)
        for i in range(m):
            a, b = o + i, o + (i + 1) % m
            faces.append((a, b, b + n, a + n))
        o += m
    return verts, faces


def flat(loops):
    loops = norm_loops(loops)
    pts, tris = _cap(loops)
    return [(x, y, 0) for x, y in pts], tris


def arc(cx, cy, r, a0, a1, n):
    return [(cx + r * math.cos(a0 + (a1 - a0) * i / n), cy + r * math.sin(a0 + (a1 - a0) * i / n)) for i in range(n + 1)]


def quad(p0, p1, p2, n=8):
    return [((1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t * t * p2[0], (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t * t * p2[1]) for t in (i / n for i in range(n + 1))]


def shp(w, h, y0, arch, n=10):
    r = w / 2
    if arch:
        sh = h - r
        return [(-r, y0), (r, y0), (r, y0 + sh)] + arc(0, y0 + sh, r, 0, math.pi, n)
    return [(-r, y0), (r, y0), (r, y0 + h), (-r, y0 + h)]


def arch_wall(w, h, ops):
    s = [(-w / 2, 0), (-w / 2, h), (w / 2, h), (w / 2, 0)]
    for c, ow, oh in sorted(ops, key=lambda o: -o[0]):
        r = ow / 2
        s += [(c + r, 0), (c + r, oh - r)] + arc(c, oh - r, r, 0, math.pi, 12) + [(c - r, 0)]
    return s


def tri(b, h, y0=0):
    return [(-b / 2, y0), (b / 2, y0), (0, y0 + h)]


def seg_shape(a, side, sag):
    R = (a * a + sag * sag) / (2 * sag); cy = side + sag - R; t = math.atan2(side - cy, a)
    return [(-a, 0), (a, 0)] + arc(0, cy, R, t, math.pi - t, 16)


def gable_shape(a, H):
    r = a * .32; top = H - r
    s = [(-a, 0), (a, 0)] + quad((a, H * .2), (a * .5, H * .2), (a * .5, H * .5))
    s += [(a * .62, H * .5), (a * .62, H * .58), (r, H * .58), (r, top)] + arc(0, top, r, 0, math.pi, 12)
    s += [(-r, H * .58), (-a * .62, H * .58), (-a * .62, H * .5)] + quad((-a * .5, H * .5), (-a * .5, H * .2), (-a, H * .2))
    return s


def frustum(w, d, w2, d2, h, cap=True):
    """Hipped roof: base w x d at y=0, top w2 x d2 at y=h (a ridge or a point when w2 or d2 is 0)."""
    A, B, C, D = (-w / 2, 0, d / 2), (w / 2, 0, d / 2), (w / 2, 0, -d / 2), (-w / 2, 0, -d / 2)
    a, b, c, dd = (-w2 / 2, h, d2 / 2), (w2 / 2, h, d2 / 2), (w2 / 2, h, -d2 / 2), (-w2 / 2, h, -d2 / 2)
    tris = [(A, B, b), (A, b, a), (B, C, c), (B, c, b), (C, D, dd), (C, dd, c), (D, A, a), (D, a, dd)]
    if cap and w2 > 0 and d2 > 0: tris += [(a, b, c), (a, c, dd)]
    verts, faces = [], []
    for t in tris:
        if len({tuple(round(x, 6) for x in p) for p in t}) < 3: continue
        faces.append(tuple(range(len(verts), len(verts) + 3))); verts += list(t)
    return verts, faces


BOX = box_geo()
CYL, CYL6, CYL8 = (lathe([(1, -.5), (1, .5)], n) for n in (12, 6, 8))
SPH = lathe([(math.sin(math.pi * i / 8) or 0.0, -math.cos(math.pi * i / 8)) for i in range(9)], 12, caps=False)
DOME = lathe([(math.cos(math.pi / 2 * i / 6), math.sin(math.pi / 2 * i / 6)) for i in range(7)], 16)
RING = extrude([arc(0, 0, 1.13, 0, 2 * math.pi, 24)[:-1], arc(0, 0, .87, 0, 2 * math.pi, 24)[:-1]], .2)
DISC = flat([arc(0, 0, 1, 0, 2 * math.pi, 24)[:-1]])
BAL = lathe([(.12, 0), (.12, .08), (.07, .16), (.15, .42), (.06, .78), (.1, .9), (.1, 1)], 6)
URN = lathe([(0, 0), (.28, 0), (.28, .1), (.13, .2), (.32, .45), (.28, .62), (.14, .72), (.2, .8), (.08, .9), (0, 1)], 8)
FIN = lathe([(0, 0), (.24, 0), (.24, .16), (.11, .26), (.11, 1.1), (.2, 1.24), (0, 1.65)], 6)


def ico():
    bm = bmesh.new(); bmesh.ops.create_icosphere(bm, subdivisions=1, radius=1)
    v = [tuple(x.co) for x in bm.verts]; f = [tuple(x.index for x in fc.verts) for fc in bm.faces]; bm.free()
    return v, f


ICO = ico()
WC = {}


def win_geo(w, h, f, arch):
    k = (w, h, f, arch)
    if k not in WC:
        WC[k] = (extrude([shp(w + 2 * f, h + 2 * f, -f, arch), shp(w, h, 0, arch)], .16), flat([shp(w, h, 0, arch)]))
    return WC[k]


# ---------------------------------------------------------------- kit: geometry collected per named part
class Kit:
    def __init__(self, prefix, coll):
        self.prefix, self.coll, self.parts, self.F, self.cur = prefix, coll, {}, Matrix.Identity(4), None

    def part(self, name):
        if name not in self.parts: self.parts[name] = (bmesh.new(), {})
        prev, self.cur = self.cur, name
        return prev

    def add(self, geo, m, x=0, y=0, z=0, ry=0, sx=1, sy=1, sz=1, R=None):
        verts, faces = geo
        L = Matrix.LocRotScale(Vector((x, y, z)), R.to_quaternion() if R is not None else Euler((0, ry, 0)), Vector((sx, sy, sz)))
        M = self.F @ L
        bm, mi = self.parts[self.cur]
        idx = mi.setdefault(m, len(mi))
        bv = [bm.verts.new(conv(M @ Vector(v))) for v in verts]
        flip = M.to_3x3().determinant() < 0
        for f in faces:
            vs = [bv[i] for i in f]
            if flip: vs.reverse()
            try:
                bm.faces.new(vs).material_index = idx
            except ValueError:
                pass

    def bx(self, m, x0, x1, y0, y1, z0, z1):
        self.add(BOX, m, (x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2, 0, abs(x1 - x0), abs(y1 - y0), abs(z1 - z0))

    def slab(self, m, loops_xz, y0, y1, grow=0.0):
        """Plan polygon(s) in the ground plane (x, z), first loop outer, extruded from y0 to y1."""
        if grow:
            from shapely.geometry import Polygon
            g = Polygon(loops_xz[0], loops_xz[1:]).buffer(grow, join_style=2, mitre_limit=3)
            loops_xz = [list(g.exterior.coords)[:-1]] + [list(r.coords)[:-1] for r in g.interiors]
        self.add(extrude([[(x, -z) for x, z in l] for l in loops_xz], y1 - y0), m, 0, y0, 0, R=Matrix.Rotation(-math.pi / 2, 3, 'X'))

    def sheet(self, m, loops_xz, y):
        self.add(flat([[(x, -z) for x, z in l] for l in loops_xz]), m, 0, y, 0, R=Matrix.Rotation(-math.pi / 2, 3, 'X'))

    def at(self, x, y, z, ry, fn):
        prev = self.F.copy()
        self.F = self.F @ Matrix.LocRotScale(Vector((x, y, z)), Euler((0, ry, 0)), Vector((1, 1, 1)))
        try: fn()
        finally: self.F = prev

    def text(self, body, size, m, x, y, z, font=None, depth=.05):
        c = bpy.data.curves.new('tmp', 'FONT'); c.body, c.size, c.extrude, c.align_x, c.align_y = body, size, depth / 2, 'CENTER', 'CENTER'
        if font: c.font = font
        o = bpy.data.objects.new('tmp', c); bpy.context.scene.collection.objects.link(o); bpy.context.view_layer.update()
        me = bpy.data.meshes.new_from_object(o.evaluated_get(bpy.context.evaluated_depsgraph_get()))
        geo = ([tuple(v.co) for v in me.vertices], [tuple(p.vertices) for p in me.polygons])
        bpy.data.objects.remove(o); bpy.data.curves.remove(c); bpy.data.meshes.remove(me)
        self.add(geo, m, x, y, z + depth / 2)

    def build(self):
        objs = []
        for name, (bm, mi) in self.parts.items():
            if not bm.faces: bm.free(); continue
            me = bpy.data.meshes.new(f'{self.prefix}_{name}')
            bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
            bm.to_mesh(me); bm.free()
            for m in sorted(mi, key=mi.get): me.materials.append(MAT[m])
            me.shade_flat()
            o = bpy.data.objects.new(f'{self.prefix}_{name}', me); self.coll.objects.link(o); objs.append(o)
        self.parts.clear()
        return objs


def collection(name):
    c = bpy.data.collections.new(name); scene.collection.children.link(c); return c


# ---------------------------------------------------------------- architectural parts
def win(k, x, y, z, w, h, f=.22, arch=True, frame='TH_Trim', glass='Glass', shutter=None, key=True, sill=True):
    prev = k.part('Windows')
    fr, gl = win_geo(w, h, f, arch)
    k.add(fr, frame, x, y, z); k.add(gl, glass, x, y, z + .04)
    if shutter:
        sh = h - w / 2 if arch else h
        k.bx(shutter, x - w / 2, x + w / 2, y, y + sh, z + .05, z + .11); k.bx('Line', x - .03, x + .03, y, y + sh, z + .11, z + .12)
    if key and arch: k.bx(frame, x - .22, x + .22, y + h - .15, y + h + f + .3, z, z + .26)
    if sill: k.bx(frame, x - w / 2 - f - .15, x + w / 2 + f + .15, y - f - .18, y - f, z, z + .3)
    k.part(prev)


def bal_run(k, m, x0, x1, y, z, h=1.05):
    prev = k.part('Balustrades')
    L = x1 - x0; n = max(2, round(L / .4))
    k.bx(m, x0, x1, y, y + .18, z - .22, z + .22); k.bx(m, x0, x1, y + h - .16, y + h, z - .26, z + .26)
    for i in range(n): k.add(BAL, m, x0 + (i + .5) * L / n, y + .18, z, 0, 1, h - .34, 1)
    k.part(prev)


def quoins(k, m, x, d, zf, y0, y1):
    y, i = y0, 0
    while y < y1 - .2:
        k.bx(m, x - d * .1, x + d * (.55 if i % 2 else .95), y, min(y + .52, y1), zf - (.95 if i % 2 else .55), zf + .1)
        y += .6; i += 1


def column(k, m, x, y0, y1, z, r):
    prev = k.part('Columns')
    k.bx(m, x - r * 1.45, x + r * 1.45, y0, y0 + .45, z - r * 1.45, z + r * 1.45)
    k.add(CYL, m, x, (y0 + .45 + y1 - .35) / 2, z, 0, r, y1 - y0 - .8, r)
    k.bx(m, x - r * 1.5, x + r * 1.5, y1 - .35, y1, z - r * 1.5, z + r * 1.5)
    k.part(prev)


def ped(k, m, x, y, z, fin=False):
    prev = k.part('Balustrades')
    k.bx(m, x - .32, x + .32, y, y + 1.2, z - .32, z + .32)
    k.add(FIN if fin else URN, m, x, y + 1.2, z, 0, 1 if fin else 1.3, 1.2 if fin else 1.3, 1 if fin else 1.3)
    k.part(prev)


GC = {}


def gable(k, a, H):
    if (a, H) not in GC: GC[(a, H)] = extrude([gable_shape(a, H)], .6)
    k.add(GC[(a, H)], 'CH_Wall')
    k.add(RING, 'CH_Trim', 0, H * .3, .52, 0, .75, .75, .75); k.add(DISC, 'Glass', 0, H * .3, .61, 0, .62, .62, 1)
    for s in (-1, 1):
        k.add(FIN, 'CH_Trim', s * a, H * .2, .3, 0, 1, 1.1, 1); k.add(FIN, 'CH_Trim', s * a * .62, H * .58, .3, 0, .8, .9, .8)
    k.add(FIN, 'CH_Trim', 0, H, .3, 0, .9, .9, .9)


def plan_edges(plan, skip_front=True):
    """(mid x, mid z, length, ry) per wall of a plan polygon; ry turns local +z to the outward normal."""
    a2, out = area2(plan), []
    for i in range(len(plan)):
        (ax, az), (bx_, bz) = plan[i], plan[(i + 1) % len(plan)]
        dx, dz = bx_ - ax, bz - az; L = math.hypot(dx, dz)
        if L < .5 or (skip_front and abs(az) < .7 and abs(bz) < .7): continue
        nx, nz = (dz / L, -dx / L) if a2 > 0 else (-dz / L, dx / L)
        out.append(((ax + bx_) / 2, (az + bz) / 2, L, math.atan2(nx, nz)))
    return out


def along(L, spacing=4.4, edge=.6):
    n = max(1 if L >= 3.4 else 0, int((L - 2 * edge) / spacing))
    return [-L / 2 + (i + .5) * L / n for i in range(n)]


def place(k, pos, rot, scale):
    k.F = Matrix.LocRotScale(Vector((pos[0], 0, pos[1])), Euler((0, rot, 0)), Vector((scale,) * 3))


# ---------------------------------------------------------------- fonts
FONT = None
for p in (os.path.join(HERE, 'fonts', 'Cinzel-SemiBold.ttf'), os.path.join(HERE, 'fonts', 'Cinzel.ttf')):
    if os.path.exists(p): FONT = bpy.data.fonts.load(p); break


# ---------------------------------------------------------------- Town Hall (1880)
def town_hall():
    k = Kit('TownHall', collection('Town Hall 1880')); place(k, SITE['th_pos'], SITE['th_rot'], SITE['th_scale'])
    Wm, Tr = 'TH_Wall', 'TH_Trim'
    PL, G1, C1, U1, E1 = .9, 7, 7.8, 13.4, 14.4
    PW, PZ = SITE['th_portico']['w'] / 2, SITE['th_portico']['d']
    pk = PW / 5.5                                         # portico is narrower than first drawn: scale its spacing
    plan = [tuple(p) for p in SITE['th_plan']]

    def gwin(x, z):
        win(k, x, 1.75, z, 1.9, 4.3, sill=False); bal_run(k, Tr, x - 1.2, x + 1.2, PL, z + .2, .8)

    def uwin(x, z):
        win(k, x, 8.75, z, 1.8, 3.9, shutter='Shutter', sill=False); bal_run(k, Tr, x - 1.15, x + 1.15, C1, z + .2, .8)

    def bands(x0, x1, z0, z1):
        k.bx(Tr, x0 - .25, x1 + .25, 0, PL, z0 - .25, z1 + .25)
        k.bx(Tr, x0 - .2, x1 + .2, G1, C1, z0 - .2, z1 + .2)
        k.bx(Tr, x0 - .12, x1 + .12, U1, U1 + .3, z0 - .12, z1 + .12)
        k.bx(Tr, x0 - .5, x1 + .5, E1 - .4, E1, z0 - .5, z1 + .5)

    # main mass: the mapped outline, extruded, with plinth, string courses and cornice following it
    k.part('Body'); k.slab(Wm, [plan], 0, E1)
    for g, y0, y1 in ((.25, 0, PL), (.2, G1, C1), (.12, U1, U1 + .3), (.5, E1 - .4, E1)): k.slab(Tr, [plan], y0, y1, g)
    k.part('Roof'); k.sheet('RoofFlat', [plan], E1 + .04); k.part('Body')
    for mx, mz, L, ry in plan_edges(plan):
        def wall(L=L):
            for x in along(L): gwin(x, 0); uwin(x, 0)
            bal_run(k, Tr, -L / 2 + .45, L / 2 - .45, E1, -.25)
        k.at(mx, 0, mz, ry, wall)
    # end pavilions with segmental pediments (front, from the photo)
    SEG = extrude([seg_shape(3.7, .8, 2)], .65); SEGIN = flat([seg_shape(3.1, .3, 1.5)])
    k.part('Pavilions')
    for s in (-1, 1):
        cx = s * 15.25; x0, x1 = cx - 4.75, cx + 4.75
        k.bx(Wm, x0, x1, 0, E1, -1, 1); bands(x0, x1, -1, 1)
        quoins(k, Tr, x0, 1, 1, PL, E1 - .4); quoins(k, Tr, x1, -1, 1, PL, E1 - .4)
        for bxp in (cx - 2.3, cx + 2.3): gwin(bxp, 1); uwin(bxp, 1)
        k.bx(Tr, cx - .35, cx + .35, PL, E1 - .4, 1, 1.14)
        k.at(cx, E1, .35, 0, lambda: (k.add(SEG, Tr), k.add(SEGIN, 'Relief', 0, .35, .66)))
        for ex in (x0 + .3, x1 - .3): ped(k, Tr, ex, E1, .7)
    k.part('Body')
    for s in (-1, 1): gwin(s * 8, 0); uwin(s * 8, 0)
    for x in (-10.2, -5.8, 5.8, 10.2): k.bx(Tr, x - .3, x + .3, PL, E1 - .4, 0, .14)
    bal_run(k, Tr, -10.4, -5.9, E1, -.15); bal_run(k, Tr, 5.9, 10.4, E1, -.15)
    for s in (-1, 1):
        for x in (10.4, 5.9): ped(k, Tr, s * x, E1, -.15)
    # portico: three-arch ground storey, great arch above, pediment (sized to the mapped outline)
    k.part('Portico')
    k.add(extrude([arch_wall(2 * PW, G1, [(c * pk, 2.5 * pk, 5.4) for c in (-3.6, 0, 3.6)])], .9), Wm, 0, 0, PZ - .9)
    for c in (-3.6, 0, 3.6): k.add(win_geo(2.5 * pk, 5.4, .3, True)[0], Tr, c * pk, 0, PZ)
    for s in (-1, 1):
        def side_lo():
            k.add(extrude([arch_wall(PZ, G1, [(0, 2.1, 4.9)])], .9), Wm); k.add(win_geo(2.1, 4.9, .28, True)[0], Tr, 0, 0, .9)

        def side_hi():
            k.add(extrude([arch_wall(PZ, U1 - C1, [])], .9), Wm); win(k, 0, 1.1, .9, 1.4, 3.2, shutter='Shutter')
        k.at(s * (PW - .9), 0, PZ / 2, s * math.pi / 2, side_lo)
        k.at(s * (PW - .9), C1, PZ / 2, s * math.pi / 2, side_hi)
    for x in (-5.15, -1.8, 1.8, 5.15): column(k, Tr, x * pk, .2, G1 - .05, PZ + .35, .3)
    k.bx(Tr, -PW - .2, PW + .2, G1, C1, -.2, PZ + .75)
    k.add(extrude([arch_wall(2 * PW, U1 - C1, [(0, 6 * pk, 4.9)])], .9), Wm, 0, C1, PZ - .9)
    k.add(win_geo(6 * pk, 4.9, .35, True)[0], Tr, 0, C1, PZ)
    for x in (-4.95, -3.7, 3.7, 4.95): column(k, Tr, x * pk, C1 + .05, U1 - .05, PZ + .35, .27)
    bal_run(k, Tr, -3 * pk, 3 * pk, C1, PZ - .45, 1)
    win(k, 0, 0, 0, 2.4, 4.6, glass='Dark', sill=False)
    win(k, 0, C1 + .1, 0, 2.4, 4.3, sill=False)
    k.bx(Tr, -PW - .3, PW + .3, U1, E1, -.3, PZ + .7)
    k.text('TOWN HALL', .6, 'Lettering', 0, (U1 + E1) / 2 - .02, PZ + .7, FONT, .04)
    ped0 = extrude([tri(12.6 * pk, 4.4), tri(10.6 * pk, 3.7, .45)], 1.1)

    def pediment():
        k.add(ped0, Tr); k.add(flat([tri(10.6 * pk, 3.7, .45)]), 'Relief', 0, 0, .55)
        for s in (-1, 1): k.add(URN, Tr, s * 6 * pk, 0, .6, 0, 1.2, 1.2, 1.2)
        k.add(URN, Tr, 0, 4.3, .6, 0, 1.2, 1.2, 1.2)
    k.at(0, E1, PZ - .4, 0, pediment)
    for s in (-1, 1):
        k.add(CYL, 'Pole', s * 4.3 * pk + s * math.sin(.6) * 2.3, 11.5 + math.cos(.6) * 2.3, PZ + .5, 0, .07, 4.6, .07, R=Euler((0, 0, -s * .6)).to_matrix())
    # two-tier hipped roof with clerestory over the front range (the main hall)
    k.part('Roof')
    k.add(extrude([tri(12 * pk, 4.2)], PZ + 2.0), 'TH_Roof', 0, E1, -2.4)
    k.add(frustum(29, 17.6, 23, 11.6, 3.4, False), 'TH_Roof', 0, E1, -9.6)
    k.bx(Wm, -11.5, 11.5, E1 + 3.4, E1 + 4.5, -15.4, -3.8)
    k.bx(Tr, -11.7, 11.7, E1 + 4.4, E1 + 4.6, -15.6, -3.6)
    for i in range(8):
        x = -10.5 + i * 3
        k.bx('Dark', x - .5, x + .5, E1 + 3.65, E1 + 4.25, -3.86, -3.75); k.bx('Dark', x - .5, x + .5, E1 + 3.65, E1 + 4.25, -15.45, -15.34)
    k.add(frustum(24.5, 13.1, 10, 0, 4.4, False), 'TH_Roof', 0, E1 + 4.6, -9.6)
    k.bx('RoofCap', -5.1, 5.1, E1 + 8.9, E1 + 9.2, -9.78, -9.42)
    return k.build()


# ---------------------------------------------------------------- City Hall (1903)
def city_hall():
    k = Kit('CityHall', collection('City Hall 1903')); place(k, SITE['ch_pos'], SITE['ch_rot'], SITE['ch_scale'])
    Wm, Tr = 'CH_Wall', 'CH_Trim'
    P = SITE['ch_plan']
    HW, PL, G1, C1, U1, E1, pz0 = 27, 1, 7.2, 7.9, 13.8, 14.8, .8
    D, pp, PWd, PZ = P['D'], P['pav_proj'], P['porch_w'] / 2, P['porch_d']
    r0, r1, rz = P['rear']

    def bands(x0, x1, z0, z1):
        k.bx(Tr, x0 - .3, x1 + .3, 0, PL, z0 - .3, z1 + .3)
        k.bx(Tr, x0 - .2, x1 + .2, G1, C1, z0 - .2, z1 + .2)
        k.bx(Tr, x0 - .1, x1 + .1, U1, U1 + .35, z0 - .1, z1 + .1)
        k.bx(Tr, x0 - .6, x1 + .6, E1 - .45, E1, z0 - .6, z1 + .6)
        y = PL + .55
        while y < G1 - .2:
            k.bx('Groove', x0 - .02, x1 + .02, y, y + .05, z0 - .02, z1 + .02); y += .55

    def gw(x, z, w=1.9, h=4.1): win(k, x, PL + .9, z, w, h, f=.26, frame=Tr)
    def uw(x, z, w=1.3, h=3.7): win(k, x, C1 + .75, z, w, h, f=.2, key=False, frame=Tr)

    k.part('Body'); k.bx(Wm, -HW + 9, HW - 9, 0, E1, -D, 0); bands(-HW + 9, HW - 9, -D, 0)
    # end wings: full depth, projecting at the front, Venetian windows, Baroque gables, steep slate roofs
    for s in (-1, 1):
        k.part('Pavilions')
        cx = s * 22.5; x0, x1 = cx - 4.5, cx + 4.5
        k.bx(Wm, x0, x1, 0, E1, -D, pp); bands(x0, x1, -D, pp)
        quoins(k, Tr, x0, 1, pp, PL, E1 - .45); quoins(k, Tr, x1, -1, pp, PL, E1 - .45)
        gw(cx, pp, 2, 4.3); gw(cx - 2.4, pp, 1.2, 3.6); gw(cx + 2.4, pp, 1.2, 3.6)
        uw(cx, pp, 2, 4); uw(cx - 2.3, pp, 1.1, 3.4); uw(cx + 2.3, pp, 1.1, 3.4)
        for d in (-1.45, 1.45): column(k, Tr, cx + d, C1 + .3, U1 - .1, pp + .25, .16)
        bal_run(k, Tr, cx - 3.2, cx + 3.2, C1, pp + .25, .85)
        k.at(cx, E1, pp - .6, 0, lambda: gable(k, 4.4, 6.2))

        def outer(s=s):
            for x in along(D + pp - 2.5): gw(x, 0); uw(x - .8, 0); uw(x + .8, 0)
            bal_run(k, Tr, -(D + pp) / 2 + .5, (D + pp) / 2 - 3.5, E1, -.25)
        k.at(s * HW, 0, (pp - D) / 2 + (1.2 if s > 0 else -1.2) * 0, s * math.pi / 2, outer)
        for x in (cx - 2.2, cx + 2.2): k.at(x, 0, -D, math.pi, lambda: (gw(0, 0), uw(0, 0)))
        k.part('Roof'); k.add(frustum(9.8, D + pp - 2.5, .8, (D + pp) * .45, 11.5), 'Slate', cx, E1, (pp - D) / 2)
    k.part('Centre')
    k.bx(Wm, -7, 7, 0, E1, -1, pz0); bands(-7, 7, -1, pz0)
    quoins(k, Tr, -7, 1, pz0, PL, E1 - .45); quoins(k, Tr, 7, -1, pz0, PL, E1 - .45)
    win(k, 0, C1 + .1, pz0, 2.4, 4.7, f=.3, frame=Tr, sill=False)
    win(k, 0, PL, pz0, 2.6, 4.6, f=.3, glass='Dark', frame=Tr, sill=False)
    uw(-4.3, pz0, 1.5, 3.9); uw(4.3, pz0, 1.5, 3.9)
    k.at(0, E1, pz0 - .6, 0, lambda: gable(k, 4.2, 5.4))
    k.part('Roof'); k.add(frustum(16.5, D - 2, 2.4, (D - 2) * .36, 9.2), 'Slate', 0, E1, -D / 2)
    k.part('Body')
    for s in (-1, 1):
        for c in (8.9, 12.6, 16.2):
            x = s * c; gw(x, 0, 2, 4.1); uw(x - .85, 0); uw(x + .85, 0)
        for c in (10.75, 14.4): k.bx(Tr, s * c - .3, s * c + .3, C1, U1, 0, .18)
        bal_run(k, Tr, 7.4 if s > 0 else -17.6, 17.6 if s > 0 else -7.4, E1, -.2)
        for x in (7.4, 17.6): ped(k, Tr, s * x, E1, -.2, True)
    k.part('Roof'); k.add(frustum(36, D - 2.3, 29, 5, 6.8), 'Slate', 0, E1, -D / 2)
    # porch: one carriage arch at the front, one each side, paired columns, terrace on top
    k.part('Porch')
    k.add(extrude([arch_wall(2 * PWd, G1, [(0, min(3.2, 2 * PWd - 2.6), 5.4)])], .8), Wm, 0, 0, PZ - .8)
    k.add(win_geo(min(3.2, 2 * PWd - 2.6), 5.4, .3, True)[0], Tr, 0, 0, PZ)
    for s in (-1, 1):
        def side():
            k.add(extrude([arch_wall(PZ - pz0, G1, [(0, 2.4, 4.8)])], .8), Wm); k.add(win_geo(2.4, 4.8, .3, True)[0], Tr, 0, 0, .8)
        k.at(s * (PWd - .8), 0, (PZ + pz0) / 2, s * math.pi / 2, side)
    for x in (PWd - .42, PWd - 1.02):
        for s in (-1, 1): column(k, Tr, s * x, .2, G1 - .05, PZ + .32, .24)
    k.bx(Tr, -PWd - .25, PWd + .25, G1, C1, pz0, PZ + .62)
    bal_run(k, Tr, -PWd, PWd, C1, PZ + .3, 1)
    for s in (-1, 1): k.at(s * (PWd + .05), 0, (pz0 + PZ) / 2 + .3, math.pi / 2, lambda: bal_run(k, Tr, -(PZ - pz0) / 2 + .2, (PZ - pz0) / 2 - .2, C1, 0, 1))
    # rear wing, from the mapped outline
    k.part('RearWing')
    k.bx(Wm, r0, r1, 0, 12.5, rz, -D); k.bx(Tr, r0 - .4, r1 + .4, 12.1, 12.5, rz - .4, -D); k.bx(Tr, r0 - .3, r1 + .3, 0, PL, rz - .3, -D)
    k.add(frustum(r1 - r0 + 1, -D - rz + 1, max(0, (r1 - r0) - (-D - rz)), 0, 5.5, False), 'Slate', (r0 + r1) / 2, 12.5, (rz - D) / 2)
    wd = -D - rz
    for s, xe in ((-1, r0), (1, r1)):
        def rear():
            for lx in along(wd, 4.0): gw(lx, 0, 1.6, 3.6); win(k, lx, C1 + .5, 0, 1.4, 3.1, f=.2, key=False, frame=Tr)
        k.at(xe, 0, (rz - D) / 2, s * math.pi / 2, rear)

    def back():
        for lx in along(r1 - r0, 4.0): gw(lx, 0, 1.6, 3.6); win(k, lx, C1 + .5, 0, 1.4, 3.1, f=.2, key=False, frame=Tr)
    k.at((r0 + r1) / 2, 0, rz, math.pi, back)
    k.part('Cupola')

    def cupola():
        k.add(CYL8, Tr, 0, .5, 0, 0, 2.3, 1, 2.3)
        k.add(CYL8, 'Dark', 0, 2.2, 0, 0, 1.45, 2.4, 1.45)
        for i in range(8):
            a = i * math.pi / 4 + math.pi / 8; k.add(CYL6, Wm, math.cos(a) * 1.75, 2.2, math.sin(a) * 1.75, 0, .15, 2.4, .15)
        k.add(CYL8, Tr, 0, 3.55, 0, 0, 2.1, .3, 2.1)
        k.add(DOME, Wm, 0, 3.7, 0, 0, 1.9, 2.3, 1.9)
        k.add(CYL8, Wm, 0, 6.3, 0, 0, .4, .9, .4)
        k.add(SPH, Tr, 0, 6.95, 0, 0, .35, .35, .35)
        k.add(CYL, 'Pole', 0, 7.3 + 1.5, 0, 0, .06, 3, .06)
    k.at(0, E1 + 9.2, -9.2, 0, cupola)
    for x in (-5.4, 5.4): k.add(CYL, 'Pole', x, E1 + 4, -.6, 0, .07, 8, .07)
    return k.build()


# ---------------------------------------------------------------- surroundings, from the map data (Blender X=east, Y=north)
def site():
    k = Kit('Site', collection('Surroundings (map data)'))
    xz = lambda loops: [[(e, -n) for e, n in l] for l in loops]
    x0, y0, x1, y1 = SITE['area']
    k.part('Sea'); k.sheet('Sea', [[(x0, -y0), (x1, -y0), (x1, -y1), (x0, -y1)]], -.9)
    k.part('Ground')
    for p in SITE['ground']: k.slab('Ground', xz(p), -1.2, 0)
    for p in SITE['green']: k.sheet('Grass', xz(p), .03)
    for p in SITE['roads']: k.sheet('Asphalt', xz(p), .02)
    for p in SITE['walks']: k.slab('Promenade', xz(p), 0, .1)
    k.part('Buildings')
    for c in SITE['context']:
        loop = [(e, -n) for e, n in c['p']]
        k.slab('Context', [loop], 0, c['h'])
        k.sheet('ContextRoof', [loop], c['h'] + .01)
    k.part('Trees')
    import random
    rnd = random.Random(7).random
    for e, n in SITE['trees']:
        x, z, s = e, -n, .8 + rnd() * .4
        k.add(CYL6, 'Trunk', x, 2.4 * s, z, 0, .45 * s, 4.8 * s, .45 * s)
        for i in range(4):
            a = i * 1.6 + rnd(); r = (2.8 if i else 0) * s
            k.add(ICO, 'Leaf' if rnd() < .5 else 'Leaf2', x + math.cos(a) * r, (6 + rnd() * 1.2) * s, z + math.sin(a) * r, rnd() * 3,
                  (3.4 + rnd()) * s, (2.2 + rnd() * .6) * s, (3.4 + rnd()) * s)
    return k.build()


TH, CH, SITEOBJS = town_hall(), city_hall(), site()
BUILDINGS = TH + CH
ALL = BUILDINGS + SITEOBJS
for o in ALL:
    if o.name.endswith(('Columns', 'Trees', 'Cupola')):
        o.data.shade_smooth(); o.data.set_sharp_from_angle(angle=math.radians(40))

# ---------------------------------------------------------------- light, cameras (Blender world coordinates)
sun = bpy.data.lights.new('Sun', 'SUN'); sun.energy = 3.4; sun.angle = math.radians(1.5)
so = bpy.data.objects.new('Sun', sun); scene.collection.objects.link(so)
so.rotation_euler = Vector((-.8, .45, -.75)).to_track_quat('-Z', 'Y').to_euler()   # mid-morning sun from the east-southeast, on the fronts
scene.world.use_nodes = True
bg = next(n for n in scene.world.node_tree.nodes if n.type == 'BACKGROUND')
bg.inputs['Color'].default_value = (*hexc('#a9c8e8'), 1); bg.inputs['Strength'].default_value = 0.85

CHO = Vector((SITE['ch_pos'][0], -SITE['ch_pos'][1], 0)); THO = Vector((SITE['th_pos'][0], -SITE['th_pos'][1], 0))
rot = SITE['ch_rot']
NRM = Vector((math.sin(rot), -math.cos(rot), 0))            # front normal (towards the Padang), Blender XY
ALG = Vector((math.cos(rot), math.sin(rot), 0))             # along the facades, to the right when facing them
MID = (CHO + THO) / 2


def camera(name, loc, target, lens):
    cd = bpy.data.cameras.new(name); cd.lens = lens; cd.clip_start, cd.clip_end = .1, 3000
    o = bpy.data.objects.new(name, cd); scene.collection.objects.link(o)
    o.location = loc; o.rotation_euler = (target - o.location).to_track_quat('-Z', 'Y').to_euler()
    return o


s_ch = SITE['ch_scale']; s_th = SITE['th_scale']
CAMS = {
    'aerial': camera('Cam_Aerial', MID + NRM * 150 + ALG * 70 + Vector((0, 0, 95)), MID + NRM * 10 + Vector((0, 0, 4)), 32),
    'cityhall': camera('Cam_CityHall_Padang', CHO + NRM * 27 + ALG * 16 + Vector((0, 0, 1.6)), CHO + NRM * 3 + Vector((0, 0, 11)), 20),
    'townhall': camera('Cam_TownHall_Portico', THO + NRM * 24 + ALG * 9 + Vector((0, 0, 1.6)), THO + NRM * 4 + Vector((0, 0, 10)), 20),
}
scene.camera = CAMS['aerial']

# ---------------------------------------------------------------- checks
tris = sum(sum(len(p.vertices) - 2 for p in o.data.polygons) for o in ALL)
report = {'blender': bpy.app.version_string, 'objects': len(ALL), 'triangles': tris,
          'scale': {'town_hall': round(s_th, 4), 'city_hall': round(s_ch, 4)}, 'measured': SITE.get('measured')}
for label, objs in (('town_hall', TH), ('city_hall', CH)):
    pts = [o.matrix_world @ v.co for o in objs for v in o.data.vertices]
    rel = [Vector(((p - (THO if label == 'town_hall' else CHO)).dot(ALG), (p - (THO if label == 'town_hall' else CHO)).dot(NRM), p.z)) for p in pts]
    lo = Vector(map(min, *rel)); hi = Vector(map(max, *rel))
    report[label] = {'along_facade_m': round(hi.x - lo.x, 1), 'front_to_back_m': round(hi.y - lo.y, 1), 'top_m': round(hi.z, 1)}

# ---------------------------------------------------------------- walking: obstacles between knee and head height, as a PNG mask
from PIL import Image, ImageDraw
CELL = .25
hp = [o.matrix_world @ v.co for o in BUILDINGS for v in o.data.vertices]
gx0, gy0 = max(min(p.x for p in hp) - 70, x0a := SITE['area'][0]), max(min(p.y for p in hp) - 70, SITE['area'][1])
gx1, gy1 = min(max(p.x for p in hp) + 70, SITE['area'][2]), min(max(p.y for p in hp) + 70, SITE['area'][3])
GW, GH = int((gx1 - gx0) / CELL) + 1, int((gy1 - gy0) / CELL) + 1
img = Image.new('L', (GW, GH), 0); dr = ImageDraw.Draw(img)


def clip(poly, lo, hi):
    for keep in (lambda v: v.z >= lo, lambda v: v.z <= hi):
        lim = lo if keep(Vector((0, 0, lo))) and not keep(Vector((0, 0, lo - 1))) else hi
        out = []
        for i, a in enumerate(poly):
            b = poly[(i + 1) % len(poly)]
            if keep(a): out.append(a)
            if keep(a) != keep(b):
                t = (lim - a.z) / (b.z - a.z); out.append(a.lerp(b, t))
        poly = out
        if not poly: break
    return poly


solid = BUILDINGS + [o for o in SITEOBJS if o.name.endswith(('Buildings', 'Trees'))]
for o in solid:
    mw = o.matrix_world; co = [mw @ v.co for v in o.data.vertices]
    for p in o.data.polygons:
        vs = [co[i] for i in p.vertices]
        if max(v.z for v in vs) < .3 or min(v.z for v in vs) > 1.8: continue
        vs = clip(vs, .3, 1.8)
        if len(vs) < 2: continue
        xy = [((v.x - gx0) / CELL, (gy1 - v.y) / CELL) for v in vs]
        dr.line(xy + xy[:1], fill=255, width=1)
        if abs(p.normal.z) > .3 and len(xy) >= 3: dr.polygon(xy, fill=255)
# water and the sea wall: not walkable
for poly in SITE['water']:
    dr.polygon([((e - gx0) / CELL, (gy1 - n) / CELL) for e, n in poly[0]], fill=255)
img.save(os.path.join(OUT, 'collision.png'), optimize=True)
spawn = CHO + NRM * 26 - ALG * 30
json.dump({'x0': gx0, 'y0': gy0, 'x1': gx1, 'y1': gy1, 'cell': CELL, 'w': GW, 'h': GH,
           'spawn': [spawn.x, spawn.y], 'look': [MID.x + NRM.x * 4, MID.y + NRM.y * 4],
           'views': {'City Hall': [(CHO + NRM * 30).x, (CHO + NRM * 30).y, CHO.x, CHO.y],
                     'City Hall porch': [(CHO + NRM * 8.6).x, (CHO + NRM * 8.6).y, (CHO + NRM * 5).x, (CHO + NRM * 5).y],
                     'Town Hall': [(THO + NRM * 30).x, (THO + NRM * 30).y, THO.x, THO.y],
                     'Town Hall portico': [(THO + NRM * 5.5 * s_th).x, (THO + NRM * 5.5 * s_th).y, THO.x, THO.y],
                     'The Padang': [(MID + NRM * 75).x, (MID + NRM * 75).y, MID.x, MID.y]},
           'source': SITE.get('source', '')}, open(os.path.join(OUT, 'collision.json'), 'w'))
report['collision'] = {'w': GW, 'h': GH, 'cell_m': CELL}

# ---------------------------------------------------------------- save, export, render
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, 'penang_halls.blend'))
for o in bpy.context.view_layer.objects: o.select_set(o in ALL)
bpy.context.view_layer.objects.active = ALL[0]
bpy.ops.export_scene.gltf(filepath=os.path.join(OUT, 'penang_halls.glb'), export_format='GLB', use_selection=True, export_apply=True,
                          export_yup=True, export_cameras=False, export_lights=False)
report['glb_mb'] = round(os.path.getsize(os.path.join(OUT, 'penang_halls.glb')) / 1e6, 2)

if '--render' in ARGS:
    r = scene.render; r.engine = 'CYCLES'; scene.cycles.samples = int(ARGS[ARGS.index('--samples') + 1]) if '--samples' in ARGS else 48
    scene.cycles.use_denoising = True; scene.cycles.use_adaptive_sampling = True
    scene.view_settings.view_transform = 'AgX'; scene.view_settings.look = 'AgX - Medium High Contrast'
    r.image_settings.file_format = 'PNG'
    pct = int(ARGS[ARGS.index('--pct') + 1]) if '--pct' in ARGS else 100
    only = ARGS[ARGS.index('--cams') + 1].split(',') if '--cams' in ARGS else list(CAMS)
    for name in only:
        scene.camera = CAMS[name]; r.resolution_x, r.resolution_y, r.resolution_percentage = 1600, 900, pct
        r.filepath = os.path.join(OUT, f'render_{name}.png'); bpy.ops.render.render(write_still=True)
print(json.dumps(report, indent=1))
json.dump(report, open(os.path.join(OUT, 'report.json'), 'w'), indent=1)
