"""Download the map data for the two halls from Overture Maps (OpenStreetMap-derived), anonymously from its public S3 bucket.

Writes bldg.json (building outlines) and base.json (land use, water, land, road and path segments) into OUT,
for fit_footprints.py. Needs: pip install pyarrow shapely

    python query_overture.py OUT_DIR
"""
import json, os, sys, time
import pyarrow.compute as pc, pyarrow.dataset as ds, pyarrow.fs as fs
import shapely.wkb as W

OUT = sys.argv[1] if len(sys.argv) > 1 else '.'
RELEASE = 'overturemaps-us-west-2/release/2026-12-16.0/'
S3 = fs.S3FileSystem(anonymous=True, region='us-west-2')


def table(path, cols, box):
    x0, y0, x1, y1 = box
    d = ds.dataset(RELEASE + path, filesystem=S3, format='parquet')
    f = (pc.field('bbox', 'xmin') < x1) & (pc.field('bbox', 'xmax') > x0) & (pc.field('bbox', 'ymin') < y1) & (pc.field('bbox', 'ymax') > y0)
    return d.to_table(columns=['geometry'] + [c for c in cols if c in d.schema.names], filter=f).to_pylist()


name = lambda r: (r.get('names') or {}).get('primary')
os.makedirs(OUT, exist_ok=True)

t = time.time()   # buildings: a box round Padang Kota Lama (lon/lat)
rows = table('theme=buildings/type=building/', ['id', 'names', 'height', 'num_floors', 'roof_shape', 'class', 'sources'], (100.3375, 5.4160, 100.3460, 5.4235))
json.dump([dict(id=r['id'], name=name(r), height=r.get('height'), floors=r.get('num_floors'), roof=r.get('roof_shape'), cls=r.get('class'),
                src=[s.get('dataset') for s in (r.get('sources') or [])], wkt=W.loads(r['geometry']).wkt) for r in rows],
          open(os.path.join(OUT, 'bldg.json'), 'w'))
print('buildings', len(rows), round(time.time() - t), 's', file=sys.stderr)

base = {}   # ground: a slightly larger box, so the sea and the Padang reach the edges
for key, path in (('land_use', 'theme=base/type=land_use/'), ('water', 'theme=base/type=water/'),
                  ('land', 'theme=base/type=land/'), ('segment', 'theme=transportation/type=segment/')):
    t = time.time()
    rows = table(path, ['class', 'subtype', 'names'], (100.3370, 5.4140, 100.3500, 5.4290))
    base[key] = [dict(cls=r.get('class'), sub=r.get('subtype'), name=name(r), wkt=W.loads(r['geometry']).wkt) for r in rows]
    print(key, len(rows), round(time.time() - t), 's', file=sys.stderr)
json.dump(base, open(os.path.join(OUT, 'base.json'), 'w'))
