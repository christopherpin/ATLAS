"""Pack the human map for the Pin Drop globe into docs/data/net/: borders, roads, railways, built-up areas, cities, airports, ports.

Run:  uv run --no-project --with shapely --with numpy --with mapbox_earcut python -I -X utf8 build_network.py "<repo folder>"
Reads the ne_10m_* GeoJSON in sources/ (Natural Earth 1:10m, public domain), fetched by fetch_sources.py.

  world.js    the whole world, coarse: borders and main highways, plus the list of detail cells that exist
  <x>-<y>.js  one CELL x CELL degree square in full detail, loaded when that part is zoomed in
  places.js   cities, airports and ports: [name, lon, lat, kind, size, scale at which it appears]

A cell is {layer: base64}. The bytes are varints; numbers that can be negative are zigzagged, coordinates are in units of Q degrees
and each is the difference from the point before (it carries on from one line to the next). Lines: point count, then the points.
Built-up areas: point count, triangle count, the points, then three point numbers per triangle.
index.html (the globe code) decodes this and hard-codes CELL and Q: change them together.
"""
import base64, collections, json, math, os, sys
import mapbox_earcut, numpy as np
from shapely.geometry import LineString, box, shape
from shapely.ops import linemerge

CELL, Q = 11.25, 0.001
FINE, COARSE = 0.004, 0.05  # line simplification, degrees
ROOT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else '.')
OUT = os.path.join(ROOT, 'docs', 'data', 'net')
os.makedirs(OUT, exist_ok=True)


def load(n):
    with open(os.path.join(ROOT, 'sources', n + '.geojson'), encoding='utf-8') as f:
        fs = json.load(f)['features']
    return [(shape(f['geometry']), {k.lower(): v for k, v in f['properties'].items()}) for f in fs if f['geometry'] and f['geometry']['coordinates']]


def save(key, obj):
    with open(os.path.join(OUT, key + '.js'), 'w', encoding='utf-8', newline='\n') as f:
        f.write(f'(window.GEO=window.GEO||{{}})["net/{key}"]={json.dumps(obj, ensure_ascii=False, separators=(",", ":"))};\n')


class Pack:
    def __init__(self):
        self.b, self.x, self.y, self.n = bytearray(), 0, 0, 0

    def u(self, v):
        while v > 127:
            self.b.append(v & 127 | 128)
            v >>= 7
        self.b.append(v)

    def pt(self, p):
        x, y = round(p[0] / Q), round(p[1] / Q)
        for d in (x - self.x, y - self.y):
            self.u(d * 2 if d >= 0 else -d * 2 - 1)
        self.x, self.y, self.n = x, y, self.n + 1

    def text(self):
        return base64.b64encode(self.b).decode()


cell_of = lambda x, y: (min(int((x + 180) / CELL), int(360 / CELL) - 1), min(int((90 - y) / CELL), int(180 / CELL) - 1))
cells = collections.defaultdict(lambda: collections.defaultdict(Pack))
world = collections.defaultdict(Pack)


def lines(geoms, tol):
    parts = [p for g in geoms for p in getattr(g, 'geoms', [g]) if p.length > 0]
    m = linemerge(parts)
    for g in getattr(m, 'geoms', [m]):
        c = [q[:2] for q in g.simplify(tol).coords]
        out = [c[0]]
        for a, b in zip(c, c[1:]):  # at most 1 degree a step, so a border along a parallel stays on it
            k = max(1, math.ceil(max(abs(a[0] - b[0]), abs(a[1] - b[1]))))
            out += [(a[0] + (b[0] - a[0]) * i / k, a[1] + (b[1] - a[1]) * i / k) for i in range(1, k + 1)]
        yield out


def add_lines(layer, geoms, coarse=False):
    for c in lines(geoms, FINE):  # cut where the line moves to another cell
        run, at = [c[0]], None
        for a, b in zip(c, c[1:]):
            k = cell_of((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
            if at is not None and k != at:
                put(cells[at][layer], run)
                run = [a]
            at = k
            run.append(b)
        put(cells[at][layer], run)
    if coarse:
        for c in lines(geoms, COARSE):
            if len(c) > 2 or math.dist(c[0], c[-1]) > COARSE * 2:
                put(world[layer], c)


def put(pack, run):
    pack.u(len(run))
    for p in run:
        pack.pt(p)


# ---------- lines ----------
# Western Sahara is drawn as part of Morocco throughout Atlas, so its border with Morocco is left out
add_lines('border', [g for g, p in load('ne_10m_admin_0_boundary_lines_land') if {p['adm0_a3_l'], p['adm0_a3_r']} != {'MAR', 'SAH'}], coarse=True)
add_lines('state', [g for g, p in load('ne_10m_admin_1_states_provinces_lines') if (p['min_zoom'] or 99) <= 8])
roads = [(g, p) for g, p in load('ne_10m_roads') if 'Ferry' not in p['type'] and p['featurecla'] == 'Road']
rank = lambda p: 'highway' if p['scalerank'] <= 3 or p['expressway'] else 'road' if p['scalerank'] <= 6 or p['type'] in ('Major Highway', 'Beltway') else 'minor'
for layer in ('highway', 'road', 'minor'):
    add_lines(layer, [g for g, p in roads if rank(p) == layer])
for c in lines([g for g, p in roads if p['scalerank'] <= 3], COARSE):
    if math.dist(c[0], c[-1]) > COARSE * 4:
        put(world['highway'], c)
add_lines('rail', [g for g, p in load('ne_10m_railroads') if p['featurecla'] == 'Railroad'])

# ---------- built-up areas ----------
for g, p in load('ne_10m_urban_areas'):
    g = g.simplify(FINE).buffer(0)
    x0, y0, x1, y1 = g.bounds
    a, b = cell_of(x0, y1), cell_of(x1, y0)
    for cx in range(a[0], b[0] + 1):
        for cy in range(a[1], b[1] + 1):
            part = g if a == b else g.intersection(box(cx * CELL - 180, 90 - (cy + 1) * CELL, (cx + 1) * CELL - 180, 90 - cy * CELL))
            for poly in getattr(part, 'geoms', [part]):
                if poly.geom_type != 'Polygon' or poly.area < 4e-5:
                    continue
                rings = [list(r.coords)[:-1] for r in [poly.exterior, *poly.interiors]]
                pts = [q[:2] for r in rings for q in r]
                tri = mapbox_earcut.triangulate_float64(np.array(pts, dtype=np.float64), np.cumsum([len(r) for r in rings]).astype(np.uint32))
                k = cells[cx, cy]['urban']
                k.u(len(pts))
                k.u(len(tri) // 3)
                for q in pts:
                    k.pt(q)
                for i in tri:
                    k.u(int(i))

# ---------- places ----------
# NE's min_zoom is a web-map zoom level; at zoom z such a map has 256 * 2^z / 2pi pixels a radian, the globe's unit of scale
at = lambda z: round(256 * 2 ** z / (2 * math.pi))
places = []
for g, p in load('ne_10m_populated_places_simple'):
    if p['featurecla'] in ('Historic place', 'Meteorological Station'):
        continue
    pop = p['pop_max'] or 0
    size = 4 if pop >= 5e6 else 3 if pop >= 1e6 else 2 if pop >= 2e5 else 1
    places.append([p['name'], round(g.x, 3), round(g.y, 3), 'capital' if p['adm0cap'] == 1 else 'city', size, min(4000, at((p['min_zoom'] or 9) - 0.8))])
for g, p in load('ne_10m_airports'):
    if p['type'] != 'spaceport':
        places.append([p['name'] + ('' if 'port' in p['name'].lower() else ' Airport'), round(g.x, 3), round(g.y, 3), 'airport', 1, {2: 1200, 3: 1500, 4: 1900}.get(p['scalerank'], 2800)])
for g, p in load('ne_10m_ports'):
    places.append(['Port of ' + p['name'], round(g.x, 3), round(g.y, 3), 'port', 1, {3: 1700, 4: 2100, 5: 2600}.get(p['scalerank'], 3300)])
places.sort(key=lambda p: (p[5], -p[4], p[0]))
save('places', places)

save('world', {'cells': [f'{x}-{y}' for x, y in sorted(cells)], **{k: v.text() for k, v in world.items()}})
for (x, y), layers in cells.items():
    save(f'{x}-{y}', {k: v.text() for k, v in layers.items()})
tot = collections.Counter()
for l in cells.values():
    for k, v in l.items():
        tot[k] += v.n
print('points', dict(tot), 'coarse', {k: v.n for k, v in world.items()}, len(places), 'places')
size = {f: os.path.getsize(os.path.join(OUT, f)) for f in os.listdir(OUT)}
print(f'{len(size)} files, {sum(size.values()) / 1e6:.1f} MB; largest', sorted(((v, k) for k, v in size.items()), reverse=True)[:5])
