"""Download the raw open data that build_data.py reads into sources/ (git-ignored).

Run:  python -I fetch_sources.py            (into ./sources next to this script)
      python -I fetch_sources.py <folder>   (somewhere else)
      add --force to re-download files that already exist

Standard library only. About 1.4 GB on disk: the globe raster (326 MB zip, 700 MB unpacked) and the RESOLVE ecoregions zip are most of it.
Then rebuild:  uv run --no-project --with topojson --with shapely --with pyshp python -I -X utf8 build_data.py "<repo folder>"
and the globe tiles:  uv run --no-project --with pillow python -I -X utf8 build_globe.py "<repo folder>"
and its roads and cities:  uv run --no-project --with shapely --with numpy --with mapbox_earcut python -I -X utf8 build_network.py "<repo folder>"
"""
import json, os, sys, tarfile, urllib.request, zipfile

NE = 'https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/'
GB = 'https://www.geoboundaries.org/api/current/gbOpen/{}/ADM1/'
FILES = {  # saved name -> url
    'countries-50m.json': 'https://cdn.jsdelivr.net/npm/world-atlas@2.0.2/countries-50m.json',
    'states-10m.json': 'https://cdn.jsdelivr.net/npm/us-atlas@3.0.1/states-10m.json',
    'd3.min.js': 'https://cdn.jsdelivr.net/npm/d3@7.9.2/dist/d3.min.js',
    'topojson-client.min.js': 'https://cdn.jsdelivr.net/npm/topojson-client@3.1.0/dist/topojson-client.min.js',
    'mledoze.json': 'https://raw.githubusercontent.com/mledoze/countries/master/countries.json',
    'ne_places.geojson': NE + 'ne_10m_populated_places_simple.geojson',
    'ne_adm1.geojson': NE + 'ne_10m_admin_1_states_provinces.geojson',
    'ne_50m_rivers_lake_centerlines.geojson': NE + 'ne_50m_rivers_lake_centerlines.geojson',
    'ne_50m_lakes.geojson': NE + 'ne_50m_lakes.geojson',
    'ne_50m_geography_regions_polys.geojson': NE + 'ne_50m_geography_regions_polys.geojson',
    'ne_50m_geography_marine_polys.geojson': NE + 'ne_50m_geography_marine_polys.geojson',
    'ne_50m_land.geojson': NE + 'ne_50m_land.geojson',
    **{n + '.geojson': NE + n + '.geojson' for n in (  # the Pin Drop globe's cities, roads and so on, read by build_network.py
        'ne_10m_admin_0_boundary_lines_land', 'ne_10m_admin_1_states_provinces_lines', 'ne_10m_roads', 'ne_10m_railroads',
        'ne_10m_urban_areas', 'ne_10m_populated_places_simple', 'ne_10m_airports', 'ne_10m_ports')},
}
FLAG_ICONS = 'https://registry.npmjs.org/flag-icons/-/flag-icons-7.6.0.tgz'
GLOBE = 'https://naturalearth.s3.amazonaws.com/10m_raster/NE2_HR_LC_SR_W_DR.zip'
ECOREGIONS = 'https://storage.googleapis.com/teow2016/Ecoregions2017.zip'

args = [a for a in sys.argv[1:] if a != '--force']
FORCE = '--force' in sys.argv
DEST = os.path.abspath(args[0] if args else os.path.join(os.path.dirname(os.path.abspath(__file__)), 'sources'))
os.makedirs(DEST, exist_ok=True)


def get(url, path):
    if os.path.exists(path) and not FORCE:
        print('  have', os.path.relpath(path, DEST))
        return
    print('  get ', os.path.relpath(path, DEST), '<-', url)
    req = urllib.request.Request(url, headers={'User-Agent': 'atlas-fetch-sources'})
    tmp = path + '.part'
    with urllib.request.urlopen(req, timeout=120) as r, open(tmp, 'wb') as f:
        while chunk := r.read(1 << 20):
            f.write(chunk)
    os.replace(tmp, path)


def inside(base, name):
    p = os.path.abspath(os.path.join(base, name))
    return p.startswith(os.path.abspath(base) + os.sep)


print('Downloading into', DEST)
for name, url in FILES.items():
    get(url, os.path.join(DEST, name))

# geoBoundaries: the API names the current simplified GeoJSON for Russia and China
for iso in ('RUS', 'CHN'):
    out = os.path.join(DEST, f'adm1_{iso}.geojson')
    if os.path.exists(out) and not FORCE:
        print('  have', os.path.basename(out))
        continue
    with urllib.request.urlopen(urllib.request.Request(GB.format(iso), headers={'User-Agent': 'atlas-fetch-sources'}), timeout=60) as r:
        meta = json.load(r)
    get(meta['simplifiedGeometryGeoJSON'], out)

# flag-icons (MIT): unpack to sources/flags/package/...
tgz = os.path.join(DEST, 'flag-icons.tgz')
get(FLAG_ICONS, tgz)
fdir = os.path.join(DEST, 'flags')
if FORCE or not os.path.exists(os.path.join(fdir, 'package', 'flags', '4x3')):
    with tarfile.open(tgz) as t:
        t.extractall(fdir, filter='data')
    print('  unpacked flags')

# RESOLVE Ecoregions 2017 (CC BY 4.0): unpack the shapefile to sources/eco/
zp = os.path.join(DEST, 'Ecoregions2017.zip')
get(ECOREGIONS, zp)
edir = os.path.join(DEST, 'eco')
if FORCE or not os.path.exists(os.path.join(edir, 'Ecoregions2017.shp')):
    with zipfile.ZipFile(zp) as z:
        for m in z.namelist():
            if inside(edir, m):
                z.extract(m, edir)
    print('  unpacked ecoregions')

# Natural Earth II raster (public domain): the Pin Drop globe, read by build_globe.py
zp = os.path.join(DEST, 'NE2_HR_LC_SR_W_DR.zip')
get(GLOBE, zp)
if FORCE or not os.path.exists(os.path.join(DEST, 'NE2_HR_LC_SR_W_DR.tif')):
    with zipfile.ZipFile(zp) as z:
        z.extract('NE2_HR_LC_SR_W_DR.tif', DEST)
    print('  unpacked globe raster')
print('Done.')
