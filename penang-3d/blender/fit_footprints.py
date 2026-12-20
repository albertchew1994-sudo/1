"""Turn Overture Maps extracts (OpenStreetMap-derived) into site.json for build_halls.py.

Inputs (from query_overture.py): bldg.json (buildings), base.json (land use, water, land, road segments).
Coordinates out: Blender world metres, X = east, Y = north, origin at the City Hall outline's centroid.
"""
import json, math, sys, os
import shapely.wkt as K
from shapely.geometry import Polygon, MultiPolygon, LineString, box
from shapely.ops import unary_union

SRC = sys.argv[1] if len(sys.argv) > 1 else '.'
HERE = os.path.dirname(os.path.abspath(__file__))
LAT0, LON0 = 5.42198, 100.34141                       # City Hall ("Dewan Bandaraya") outline centroid
MX, MY = 111320 * math.cos(math.radians(LAT0)), 110574
BEARING = 19.1                                        # both facades run NNE; fronts face 109 deg (the Padang)
B = math.radians(BEARING)
U, N = (math.sin(B), math.cos(B)), (math.cos(B), -math.sin(B))   # along facade (to the right, facing it), front normal


def en(lon, lat): return ((lon - LON0) * MX, (lat - LAT0) * MY)
def poly_en(g): return Polygon([en(*p) for p in g.exterior.coords], [[en(*p) for p in r.coords] for r in g.interiors])
def local(p): return (p[0] * U[0] + p[1] * U[1], p[0] * N[0] + p[1] * N[1])
def world(x, z): return (x * U[0] + z * N[0], x * U[1] + z * N[1])


bld = json.load(open(os.path.join(SRC, 'bldg.json')))
base = json.load(open(os.path.join(SRC, 'base.json')))
halls = {b['name']: poly_en(K.loads(b['wkt'])) for b in bld if b['name'] in ('Dewan Bandaraya', 'Town Hall')}

# ---- hall frames: origin at the centre of the main facade, at ground level
# City Hall: main facade line z=13.0 (local), x from -30.6 to 30.7; model facade is 54 m wide
ch_loc = [local(p) for p in halls['Dewan Bandaraya'].exterior.coords]
ch_x0, ch_x1 = min(x for x, z in ch_loc), max(x for x, z in ch_loc)
CH_FRONT, CH_W = 13.0, ch_x1 - ch_x0
ch_origin = world((ch_x0 + ch_x1) / 2, CH_FRONT)
# Town Hall: facade line z=15.25, x from -120.65 to -75.7; model facade is 40 m wide
th_loc = [local(p) for p in halls['Town Hall'].exterior.coords]
th_x0, th_x1 = min(x for x, z in th_loc), max(x for x, z in th_loc)
TH_FRONT, TH_W = 15.25, th_x1 - th_x0
th_origin = world((th_x0 + th_x1) / 2, TH_FRONT)
s_ch, s_th = CH_W / 54.0, TH_W / 40.0
# Town Hall plan in model units (x right, z towards the Padang, facade at z=0)
th_plan = [((x - (th_x0 + th_x1) / 2) / s_th, (z - TH_FRONT) / s_th) for x, z in th_loc[:-1]]
th_plan = [p for p in th_plan if p[1] < 1.0]          # drop the portico bump: modelled separately

ry = math.atan2(U[1], U[0])                           # Y-up frame: local x-axis -> (U_e, 0, -U_n)
site = {
    'source': 'Overture Maps Foundation, release 2026-12-16.0 (buildings, base, transportation); data from OpenStreetMap contributors (ODbL)',
    'origin_latlon': [LAT0, LON0], 'facade_bearing_deg': BEARING,
    'ch_pos': [ch_origin[0], -ch_origin[1]], 'ch_rot': ry, 'ch_scale': s_ch,
    'th_pos': [th_origin[0], -th_origin[1]], 'th_rot': ry, 'th_scale': s_th,
    'th_plan': th_plan,
    'ch_plan': {'D': 22.5 / s_ch, 'rear': [(-16.1 - (ch_x0 + ch_x1) / 2) / s_ch, (12.8 - (ch_x0 + ch_x1) / 2) / s_ch, -34.8 / s_ch],
                'porch_w': 7.4 / s_ch, 'porch_d': 7.6 / s_ch, 'pav_proj': 2.7 / s_ch},
    'th_portico': {'w': 10.3 / s_th, 'd': 8.1 / s_th},
    'measured': {'city_hall_facade_m': round(CH_W, 1), 'town_hall_facade_m': round(TH_W, 1),
                 'town_hall_depth_m': round(max(z for x, z in th_loc) - min(z for x, z in th_loc), 1)},
}

# ---- context: everything within ~260 m of the midpoint, clipped to a square
mid = ((ch_origin[0] + th_origin[0]) / 2, (ch_origin[1] + th_origin[1]) / 2)
AREA = box(mid[0] - 260, mid[1] - 260, mid[0] + 260, mid[1] + 260)
ctx = []
for b in bld:
    if b['name'] in ('Dewan Bandaraya', 'Town Hall') or b['id'].startswith('efb3fb17'): continue
    g = K.loads(b['wkt'])
    for p in (g.geoms if g.geom_type == 'MultiPolygon' else [g]):
        pe = poly_en(p).buffer(0)
        if pe.is_empty or not pe.intersects(AREA) or pe.area < 12: continue
        if any(pe.intersection(H.buffer(1)).area > .5 * pe.area for H in halls.values()): continue   # OSM parts of the halls themselves
        pe = pe.intersection(AREA)
        h = b['height'] or ((b['floors'] or 2) * 3.8 + 1.5)
        for q in (pe.geoms if pe.geom_type == 'MultiPolygon' else [pe]):
            if q.geom_type == 'Polygon': ctx.append({'p': [list(map(lambda c: round(c, 2), xy)) for xy in q.exterior.coords[:-1]], 'h': round(h, 1), 'name': b['name']})
site['context'] = ctx


def polys(geoms):
    out = []
    u = unary_union([g for g in geoms if not g.is_empty]).intersection(AREA)
    for q in (u.geoms if hasattr(u, 'geoms') else [u]):
        if q.geom_type == 'Polygon' and q.area > 1:
            out.append([[list(map(lambda c: round(c, 2), xy)) for xy in q.exterior.coords[:-1]]] +
                       [[list(map(lambda c: round(c, 2), xy)) for xy in r.coords[:-1]] for r in q.interiors])
    return out


def geo(rows, pred):
    for r in rows:
        if pred(r):
            g = K.loads(r['wkt'])
            yield g


def to_en(g):
    if g.geom_type == 'Polygon': return poly_en(g).buffer(0)
    if g.geom_type == 'MultiPolygon': return unary_union([poly_en(p).buffer(0) for p in g.geoms])
    if g.geom_type == 'LineString': return LineString([en(*p) for p in g.coords])
    return Polygon()


water = [to_en(g) for g in geo(base['water'], lambda r: True)]
land = [to_en(g) for g in geo(base['land'], lambda r: r['cls'] not in ('reef',))]
green = [to_en(g) for g in geo(base['land_use'], lambda r: r['sub'] in ('park', 'recreation', 'golf', 'grass') or r['cls'] in ('park', 'recreation_ground', 'grass', 'pitch', 'village_green', 'garden'))]
W = {'motorway': 14, 'trunk': 13, 'primary': 12, 'secondary': 10, 'tertiary': 9, 'residential': 7, 'unclassified': 7, 'living_street': 6,
     'service': 4.5, 'pedestrian': 4, 'footway': 2.2, 'path': 2, 'cycleway': 2, 'steps': 2, 'sidewalk': 2.2}
roads, walks = [], []
for r in base['segment']:
    if r['sub'] != 'road': continue
    g = to_en(K.loads(r['wkt']))
    if g.is_empty: continue
    w = W.get(r['cls'], 0)
    if not w: continue
    (walks if w < 4.2 else roads).append(g.buffer(w / 2, cap_style='flat' if w >= 4.2 else 'round'))
# Sea = whatever the island's land polygon does not cover. Overture's 'strait' water areas overlap the
# island, so only small inland water (the fort moat) is taken from the water layer.
island = unary_union([to_en(g) for g in geo(base['land'], lambda r: r['sub'] == 'land')])
sea = unary_union([AREA.difference(island)] + [w for w, r in zip(water, base['water']) if r['cls'] in ('moat', 'canal', 'pond')]).intersection(AREA)
site['water'] = polys([sea])
site['ground'] = polys([AREA.difference(sea)])
trees = []
for r in base['land']:
    if r['cls'] == 'tree':
        g = K.loads(r['wkt']); c = g.centroid
        p = en(c.x, c.y)
        if AREA.contains(LineString([p, p]).centroid) and not sea.contains(LineString([p, p]).centroid): trees.append([round(p[0], 2), round(p[1], 2)])
site['trees'] = trees
site['green'] = polys([unary_union(green).difference(unary_union(roads)).difference(sea)])
site['roads'] = polys([unary_union(roads).difference(sea)])
site['walks'] = polys([unary_union(walks).difference(sea)])
site['area'] = list(AREA.bounds)
site['road_names'] = sorted({r['name'] for r in base['segment'] if r['name'] and r['sub'] == 'road'})
json.dump(site, open(os.path.join(HERE, 'site.json'), 'w'))
print(json.dumps({k: v for k, v in site.items() if k in ('measured', 'ch_scale', 'th_scale', 'ch_pos', 'th_pos', 'ch_rot')}, indent=1))
print('context', len(ctx), 'water', len(site['water']), 'green', len(site['green']), 'roads', len(site['roads']), 'walks', len(site['walks']))
print(site['road_names'][:30])
