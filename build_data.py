"""Build the Atlas data files from the open sources in sources/.

Run:  uv run --no-project --with topojson --with shapely --with pyshp python -I -X utf8 build_data.py "C:/Users/cmp/Documents/Atlas"
Writes docs/data/*.js (countries, world, usa, india, russia, china) and docs/lib/ (d3, topojson-client)
"""
import json, os, re, shutil, sys, unicodedata
import topojson
from shapely.geometry import shape, mapping
from shapely.geometry.polygon import orient

ROOT = sys.argv[1]
D = os.path.join(ROOT, 'sources')
OUT = os.path.join(ROOT, 'docs')
os.makedirs(OUT, exist_ok=True)


def load(n):
    with open(os.path.join(D, n), encoding='utf-8') as f:
        return json.load(f)


def save(n, obj):
    # data/<name>.js registers itself on window.GEO so index.html works from file:// (no server)
    key = n.rsplit('.', 1)[0]
    os.makedirs(os.path.join(OUT, 'data'), exist_ok=True)
    with open(os.path.join(OUT, 'data', key + '.js'), 'w', encoding='utf-8') as f:
        f.write('(window.GEO=window.GEO||{})[' + json.dumps(key) + ']=')
        json.dump(obj, f, ensure_ascii=False, separators=(',', ':'))
        f.write(';\n')


def cw(geom):
    # d3-geo wants exterior rings clockwise; geoBoundaries ships RFC 7946 (counter-clockwise)
    g = shape(geom)
    if g.geom_type == 'Polygon':
        g = orient(g, -1.0)
    elif g.geom_type == 'MultiPolygon':
        g = type(g)([orient(p, -1.0) for p in g.geoms])
    return mapping(g)


def fold(s):
    s = unicodedata.normalize('NFKD', s)
    return ''.join(c for c in s if not unicodedata.combining(c))


def whole_western_sahara(w):
    """Natural Earth splits Western Sahara along the Moroccan berm: the west is drawn as Morocco and only a
    jagged strip is left as W. Sahara. Move that border to the 27 deg 40 min N line so the territory is whole."""
    geoms = w['objects']['countries']['geometries']
    mar, esh = (next(g for g in geoms if g.get('id') == i) for i in ('504', '732'))
    arcs = w['arcs']
    (sx, sy), (tx, ty) = w['transform']['scale'], w['transform']['translate']

    def points(a):  # delta-encoded arc -> absolute grid points
        x = y = 0
        out = []
        for dx, dy in arcs[a]:
            x, y = x + dx, y + dy
            out.append([x, y])
        return out

    def deltas(pts):
        return [pts[0]] + [[b[0] - a[0], b[1] - a[1]] for a, b in zip(pts, pts[1:])]

    pos = lambda a: a if a >= 0 else ~a
    ring_m, ring_e = mar['arcs'][0], esh['arcs'][0]
    berm = next(a for a in ring_m if ~a in ring_e)
    b = points(pos(berm))
    if berm < 0:
        b.reverse()  # now in Morocco's direction: from the Algerian corner to the Atlantic
    line = b[0][1]  # the corner sits on 27 deg 40 min N
    assert abs(line * sy + ty - 27.66) < 0.02
    # the coast arc follows the berm in Morocco's ring; cut it at its vertex nearest the line
    coast = ring_m[(ring_m.index(berm) + 1) % len(ring_m)]
    c = points(pos(coast))
    if coast < 0:
        c.reverse()
    cut = min((i for i, p in enumerate(c) if p[0] * sx + tx < -12), key=lambda i: abs(c[i][1] - line))
    assert 0 < cut < len(c) - 1 and abs(c[cut][1] - line) * sy < 0.02
    south, north, border = pos(coast), len(arcs), pos(berm)
    arcs[south] = deltas(c[:cut + 1])
    arcs.append(deltas(c[cut:]))
    arcs[border] = deltas([b[0], c[cut]])

    # every other user of the old coast arc (the land outline) now needs both halves
    def swap(node):
        if node and isinstance(node[0], int):
            new = []
            for a in node:
                new += [south, north] if a == coast else [~north, ~south] if a == ~coast else [a]
            node[:] = new
        else:
            for n in node:
                swap(n)
    for o in w['objects'].values():
        for g in o.get('geometries', [o]):
            swap(g.get('arcs', []))
    i = ring_m.index(south)
    ring_m[i - 1:i + 1] = [border]  # berm + southern coast -> the straight border
    i = ring_e.index(~berm)
    ring_e[i:i + 1] = [south, ~border]  # up the coast, then east along the border
    for ring in (ring_m, ring_e):  # each arc must start where the previous one ended
        ends = [(p[0], p[-1]) if a >= 0 else (p[-1], p[0]) for a in ring for p in [points(pos(a))]]
        assert all(ends[j - 1][1] == ends[j][0] for j in range(len(ends)))
    return w


# ---------- countries + capitals ----------
m = load('mledoze.json')
EXTRA = {'PSE', 'UNK', 'TWN', 'VAT'}  # Palestine, Kosovo, Taiwan, Vatican
countries = [c for c in m if c.get('unMember') or c['cca3'] in EXTRA]

places = load('ne_places.geojson')['features']
caps_by_a3 = {}
caps_by_name = {}
for f in places:
    p = f['properties']
    pt = (round(p['longitude'], 3), round(p['latitude'], 3))
    if p.get('adm0cap') == 1:
        caps_by_a3.setdefault(p['adm0_a3'], []).append((p['name'], pt))
    caps_by_name.setdefault(fold(p['name']).lower(), pt)
A3_FIX = {'SSD': 'SDS', 'UNK': 'KOS', 'PSE': 'PSX'}

SHORT = {'United States': 'United States', 'DR Congo': 'DR Congo', 'Republic of the Congo': 'Republic of the Congo'}
ALIAS = {
    'USA': ['usa', 'us', 'america', 'united states of america'],
    'GBR': ['uk', 'britain', 'great britain', 'england'],
    'COD': ['drc', 'democratic republic of the congo', 'congo kinshasa', 'zaire'],
    'COG': ['congo', 'congo brazzaville', 'republic of congo'],
    'CIV': ['ivory coast', 'cote divoire'],
    'CZE': ['czech republic', 'czechia'],
    'MMR': ['burma'], 'TLS': ['east timor'], 'SWZ': ['swaziland'], 'MKD': ['macedonia'],
    'CPV': ['cape verde'], 'VAT': ['vatican', 'holy see', 'vatican city'], 'PSE': ['palestine'],
    'KOR': ['south korea', 'korea'], 'PRK': ['north korea'], 'FSM': ['micronesia'],
    'TUR': ['turkey', 'turkiye'], 'NLD': ['holland', 'netherlands'], 'ARE': ['uae'],
    'CAF': ['car'], 'BIH': ['bosnia'], 'TTO': ['trinidad'], 'KNA': ['st kitts', 'saint kitts'],
    'VCT': ['st vincent', 'saint vincent'], 'STP': ['sao tome'], 'GNB': ['guinea bissau'],
    'LCA': ['st lucia'], 'ATG': ['antigua'], 'GMB': ['gambia', 'the gambia'], 'BHS': ['bahamas'],
}
CAP_ALIAS = {'Washington D.C.': ['washington', 'washington dc'], 'Kyiv': ['kiev'], 'Nur-Sultan': ['astana'],
             'Astana': ['nur sultan'], 'Naypyidaw': ['nay pyi taw', 'naypyitaw'], 'Sri Jayawardenepura Kotte': ['kotte', 'colombo'],
             'Yamoussoukro': ['abidjan'], 'Bern': ['berne'], 'Bucharest': ['bucuresti'], 'Ulan Bator': ['ulaanbaatar'],
             'Ulaanbaatar': ['ulan bator'], 'Mexico City': ['mexico'], 'Guatemala City': ['guatemala'], 'Kuwait City': ['kuwait'],
             'Panama City': ['panama'], 'Vatican City': ['vatican'], 'Singapore': ['singapore city'], 'Monaco': ['monaco ville']}

out = []
miss = []
for c in countries:
    a3 = c['cca3']
    name = c['name']['common']
    al = {name, c['name']['official']}
    al.update(s for s in c.get('altSpellings', []) if len(s) > 3 and not s.isupper())
    al.update(ALIAS.get(a3, []))
    capnames = c.get('capital') or []
    caps = caps_by_a3.get(A3_FIX.get(a3, a3), [])
    pts = []
    for cn in capnames:
        hit = next((pt for n, pt in caps if fold(n).lower() == fold(cn).lower()), None)
        if hit is None:
            hit = caps_by_name.get(fold(cn).lower())
        if hit is None and caps:
            hit = caps[0][1]
        if hit is None:
            hit = (round(c['latlng'][1], 3), round(c['latlng'][0], 3))
            miss.append((name, cn))
        pts.append(hit)
    cap_al = set()
    for cn in capnames:
        cap_al.add(cn)
        cap_al.update(CAP_ALIAS.get(cn, []))
    for n, _ in caps:
        cap_al.add(n)
    region = c['region']
    out.append({
        'a3': a3, 'a2': c['cca2'].lower(), 'borders': c.get('borders', []), 'id': c.get('ccn3') or '', 'name': name, 'aliases': sorted(al),
        'region': region, 'sub': c.get('subregion', ''),
        'capital': capnames, 'capAliases': sorted(cap_al),
        'capPts': pts, 'latlng': [round(c['latlng'][1], 3), round(c['latlng'][0], 3)],
    })
print(len(out), 'countries; capital fallbacks:', miss)
save('countries.json', out)
save('world.json', whole_western_sahara(load('countries-50m.json')))
save('usa.json', load('states-10m.json'))
os.makedirs(os.path.join(OUT, 'lib'), exist_ok=True)
for lib in ('d3.min.js', 'topojson-client.min.js'):
    shutil.copy(os.path.join(D, lib), os.path.join(OUT, 'lib', lib))


# ---------- admin-1 sets ----------
def topo(features, name, simplify):
    fc = {'type': 'FeatureCollection', 'features': features}
    t = topojson.Topology(fc, object_name=name, prequantize=1e5, toposimplify=simplify, topology=True)
    return json.loads(t.to_json())


def clean_ru(n):
    n = n.replace('\ufffd', '-').replace('Leningrad oblast', 'Leningrad Oblast')
    n = n.replace('Khanty-Mansiysk Autonomous Okrug - Ugra', 'Khanty-Mansi Autonomous Okrug')
    n = n.replace('North Ossetia-Alania', 'North Ossetia-Alania')
    if n == 'Kaliningrad':
        n = 'Kaliningrad Oblast'
    return n


CN_FIX = {'Guangzhou Province': 'Guangdong', 'Ningxia Ningxia Hui Autonomous Region': 'Ningxia',
          'Guangxi Zhuang Autonomous Region': 'Guangxi', 'Xinjiang Uyghur Autonomous Region': 'Xinjiang',
          'Inner Mongolia Autonomous Region': 'Inner Mongolia', 'Tibet Autonomous Region': 'Tibet',
          'Hong Kong Special Administrative Region': 'Hong Kong', 'Macau Special Administrative Region': 'Macau'}


def clean_cn(n):
    if n in CN_FIX:
        return CN_FIX[n]
    return re.sub(r' (Province|Municipality)$', '', n)


def adm1(src, key, cleaner, name, simplify, filt=None):
    g = load(src)
    feats = []
    for f in g['features']:
        p = f['properties']
        if filt and not filt(p):
            continue
        feats.append({'type': 'Feature', 'properties': {'name': cleaner(p[key])}, 'geometry': cw(f['geometry'])})
    t = topo(feats, name, simplify)
    save(name + '.json', t)
    print(name, len(feats), os.path.getsize(os.path.join(OUT, 'data', name + '.js')) // 1024, 'KB')


adm1('adm1_RUS.geojson', 'shapeName', clean_ru, 'russia', 0.02)
adm1('adm1_CHN.geojson', 'shapeName', clean_cn, 'china', 0.01)
adm1('ne_adm1.geojson', 'name', lambda n: n, 'india', 0.005, filt=lambda p: p['adm0_a3'] == 'IND')


# ---------- more subdivisions (Natural Earth admin-1) ----------
NE1 = load('ne_adm1.geojson')['features']


def ne_sub(a3, name, simplify, display, drop=()):
    feats = []
    for f in NE1:
        p = f['properties']
        if p['adm0_a3'] != a3 or not p.get('name') or p['name'] in drop:
            continue
        disp, extra = display(p)
        al = sorted({x for x in [p['name'], p.get('name_en') or '', re.sub(r' Prefecture$', '', p.get('name_en') or '')] + extra if x})
        feats.append({'type': 'Feature', 'properties': {'name': disp, 'aliases': al}, 'geometry': cw(f['geometry'])})
    save(name + '.json', topo(feats, name, simplify))
    print(name, len(feats))


MX = {'Distrito Federal': ('Mexico City', ['cdmx', 'distrito federal', 'ciudad de mexico']),
      'México': ('State of Mexico', ['mexico state', 'estado de mexico', 'edomex'])}
ne_sub('CAN', 'canada', 0.03, lambda p: (p['name_en'], ['pei'] if p['name_en'] == 'Prince Edward Island' else []))
ne_sub('MEX', 'mexico', 0.01, lambda p: MX.get(p['name'], (p['name'], [])))
ne_sub('BRA', 'brazil', 0.02, lambda p: ('Federal District', ['distrito federal', 'brasilia']) if p['name'] == 'Distrito Federal' else (p['name'], []))
ne_sub('AUS', 'australia', 0.02, lambda p: (p['name'], ['act'] if p['name'].startswith('Australian Capital') else ['nsw'] if p['name'] == 'New South Wales' else []),
       drop=('Jervis Bay Territory', 'Macquarie Island', 'Lord Howe Island'))
ne_sub('DEU', 'germany', 0.005, lambda p: ('Bremen' if p['name'] == 'Bremen' else p['name_en'], []))
ne_sub('JPN', 'japan', 0.008, lambda p: (p['name'], []))


def nfold(s):
    return re.sub(r'[^a-z]', '', fold(s or '').lower())


# ---------- largest cities + US state capitals (Natural Earth populated places) ----------
PL = [f['properties'] for f in load('ne_places.geojson')['features']]


def city_aliases(p):
    al = {p['name'], p.get('nameascii') or '', p.get('namepar') or ''}
    al.update((p.get('namealt') or '').split('|'))
    return sorted(x for x in al if x)


top = sorted(PL, key=lambda p: -(p.get('pop_max') or 0))[:100]
save('cities.json', [{'name': p['name'], 'sub': p['adm0name'], 'aliases': city_aliases(p), 'pt': [round(p['longitude'], 3), round(p['latitude'], 3)], 'pop': p['pop_max']} for p in top])
print('cities', len(top))

US_CAPS = {'Alabama': 'Montgomery', 'Alaska': 'Juneau', 'Arizona': 'Phoenix', 'Arkansas': 'Little Rock', 'California': 'Sacramento', 'Colorado': 'Denver',
  'Connecticut': 'Hartford', 'Delaware': 'Dover', 'Florida': 'Tallahassee', 'Georgia': 'Atlanta', 'Hawaii': 'Honolulu', 'Idaho': 'Boise', 'Illinois': 'Springfield',
  'Indiana': 'Indianapolis', 'Iowa': 'Des Moines', 'Kansas': 'Topeka', 'Kentucky': 'Frankfort', 'Louisiana': 'Baton Rouge', 'Maine': 'Augusta', 'Maryland': 'Annapolis',
  'Massachusetts': 'Boston', 'Michigan': 'Lansing', 'Minnesota': 'Saint Paul', 'Mississippi': 'Jackson', 'Missouri': 'Jefferson City', 'Montana': 'Helena',
  'Nebraska': 'Lincoln', 'Nevada': 'Carson City', 'New Hampshire': 'Concord', 'New Jersey': 'Trenton', 'New Mexico': 'Santa Fe', 'New York': 'Albany',
  'North Carolina': 'Raleigh', 'North Dakota': 'Bismarck', 'Ohio': 'Columbus', 'Oklahoma': 'Oklahoma City', 'Oregon': 'Salem', 'Pennsylvania': 'Harrisburg',
  'Rhode Island': 'Providence', 'South Carolina': 'Columbia', 'South Dakota': 'Pierre', 'Tennessee': 'Nashville', 'Texas': 'Austin', 'Utah': 'Salt Lake City',
  'Vermont': 'Montpelier', 'Virginia': 'Richmond', 'Washington': 'Olympia', 'West Virginia': 'Charleston', 'Wisconsin': 'Madison', 'Wyoming': 'Cheyenne'}
usp = [p for p in PL if p['adm0name'] == 'United States of America']
uscaps = []
for st_, cap in US_CAPS.items():
    hit = next((p for p in usp if p['adm1name'] == st_ and nfold(p['name']) in (nfold(cap), nfold(cap.replace('Saint', 'St.')))), None)
    if hit is None:
        print('  US capital not found:', cap, st_)
        continue
    uscaps.append({'name': cap, 'sub': st_, 'aliases': [cap, cap.replace('Saint ', 'St. ')], 'pt': [round(hit['longitude'], 3), round(hit['latitude'], 3)]})
save('uscapitals.json', uscaps)
print('us capitals', len(uscaps))


# ---------- physical geography (Natural Earth 50m) ----------
def merge(features, groups, key_fn, kind):
    """groups: display name -> list of source names; features merged into one geometry per display name"""
    out, missing = [], []
    for disp, names in groups.items():
        want = {nfold(n) for n in names}
        geoms = [f['geometry'] for f in features if any(nfold(k) in want for k in key_fn(f['properties']))]
        if not geoms:
            missing.append(disp)
            continue
        if kind == 'line':
            coords = []
            for g in geoms:
                coords += [g['coordinates']] if g['type'] == 'LineString' else g['coordinates']
            geom = {'type': 'MultiLineString', 'coordinates': coords}
        else:
            polys = []
            for g in geoms:
                g = cw(g)
                polys += [g['coordinates']] if g['type'] == 'Polygon' else g['coordinates']
            geom = {'type': 'MultiPolygon', 'coordinates': polys}
        out.append({'type': 'Feature', 'properties': {'name': disp, 'aliases': sorted(set([disp] + names))}, 'geometry': geom})
    if missing:
        print('  not found:', missing)
    return out


def rnd(geom, nd=2):
    def r(c):
        return [r(x) for x in c] if isinstance(c[0], list) else [round(c[0], nd), round(c[1], nd)]
    return {'type': geom['type'], 'coordinates': r(geom['coordinates'])}


def save_phys(name, feats, simplify):
    if simplify:
        for f in feats:
            g = shape(f['geometry']).simplify(simplify, preserve_topology=True)
            f['geometry'] = cw(mapping(g)) if 'Polygon' in g.geom_type else mapping(g)
    for f in feats:
        f['geometry'] = rnd(json.loads(json.dumps(f['geometry'])))
        f['properties']['z'] = round(shape(f['geometry']).area, 3)
    save(name + '.json', {'type': 'FeatureCollection', 'features': feats})
    print(name, len(feats), os.path.getsize(os.path.join(OUT, 'data', name + '.js')) // 1024, 'KB')


RIV = load('ne_50m_rivers_lake_centerlines.geojson')['features']
RIVERS = {'Nile': ['Nile', 'White Nile', 'Mountain Nile', 'Albert Nile', 'Victoria Nile', 'Bahr el Jebel', 'El Bahr el Abyad', 'Rosetta Branch', 'Damietta Branch', 'Kagera'],
  'Blue Nile': ['Blue Nile', 'Abay'], 'Amazon': ['Amazonas', 'Amazon'], 'Yangtze': ['Yangtze', 'Chang Jiang', 'Jinsha', 'Tongtian', 'Tuotuo'],
  'Mississippi': ['Mississippi'], 'Missouri': ['Missouri'], 'Ohio': ['Ohio'], 'Rio Grande': ['Rio Grande'], 'Colorado': ['Colorado'], 'Columbia': ['Columbia'],
  'Yukon': ['Yukon'], 'Mackenzie': ['Mackenzie'], 'St. Lawrence': ['St. Lawrence', 'Saint Lawrence'], 'Yenisey': ['Yenisey', 'Verkhniy Yenisey', 'Yenisei'],
  'Ob': ['Ob'], 'Irtysh': ['Irtysh', 'Ertis', 'Ertix'], 'Lena': ['Lena'], 'Amur': ['Amur', 'Heilong'], 'Volga': ['Volga'], 'Ural': ['Ural'],
  'Danube': ['Danube', 'Donau'], 'Rhine': ['Rhine', 'Rhein', 'Nederrijn', 'Waal'], 'Dnieper': ['Dnieper', 'Dnepre'], 'Elbe': ['Elbe'], 'Loire': ['Loire'],
  'Seine': ['Seine'], 'Vistula': ['Vistula', 'Wisla'], 'Oder': ['Oder'], 'Po': ['Po'], 'Tagus': ['Tagus', 'Tajo', 'Tejo'], 'Thames': ['Thames'],
  'Mekong': ['Mekong', 'Lancang'], 'Ganges': ['Ganges', 'Ganga'], 'Indus': ['Indus'], 'Brahmaputra': ['Brahmaputra', 'Yarlung', 'Dihang'],
  'Irrawaddy': ['Ayeyarwady', 'Irrawaddy'], 'Salween': ['Salween', 'Nu'], 'Yellow River': ['Huang', 'Yellow', 'Huang He'], 'Euphrates': ['Euphrates', 'Al Furat', 'Firat'],
  'Tigris': ['Tigris', 'Dicle'], 'Congo': ['Congo', 'Lualaba'], 'Niger': ['Niger'], 'Zambezi': ['Zambezi'], 'Orange': ['Orange'], 'Limpopo': ['Limpopo'],
  'Senegal': ['Senegal', 'Sénégal'], 'Paraná': ['Paraná', 'Parana'], 'São Francisco': ['São Francisco', 'Sao Francisco'], 'Orinoco': ['Orinoco'],
  'Madeira': ['Madeira'], 'Magdalena': ['Magdalena'], 'Tocantins': ['Tocantins'], 'Murray': ['Murray'], 'Darling': ['Darling', 'Barwon'], 'Kolyma': ['Kolyma']}
save_phys('rivers', merge(RIV, RIVERS, lambda p: [p.get('name'), p.get('name_en'), p.get('name_alt')], 'line'), 0.02)

LK = load('ne_50m_lakes.geojson')['features']
LAKES = {'Lake Superior': ['Lake Superior'], 'Lake Michigan': ['Lake Michigan'], 'Lake Huron': ['Lake Huron'], 'Lake Erie': ['Lake Erie'], 'Lake Ontario': ['Lake Ontario'],
  'Great Bear Lake': ['Great Bear Lake'], 'Great Slave Lake': ['Great Slave Lake'], 'Lake Winnipeg': ['Lake Winnipeg'], 'Lake Athabasca': ['Lake Athabasca'],
  'Great Salt Lake': ['Great Salt Lake'], 'Lake of the Woods': ['Lake of the Woods'], 'Lake Okeechobee': ['Lake Okeechobee'], 'Lake Nicaragua': ['Lago de Nicaragua', 'Lake Nicaragua'],
  'Lake Titicaca': ['Lago Titicaca', 'Lake Titicaca'], 'Lake Victoria': ['Lake Victoria'], 'Lake Tanganyika': ['Lake Tanganyika'], 'Lake Malawi': ['Lake Malawi', 'Lake Nyasa'],
  'Lake Chad': ['Lake Chad'], 'Lake Turkana': ['Lake Turkana'], 'Lake Volta': ['Lake Volta'], 'Lake Kariba': ['Lake Kariba'], 'Lake Tana': ['Lake Tana'],
  'Lake Albert': ['Lake Albert'], 'Lake Kivu': ['Lake Kivu'], 'Lake Baikal': ['Lake Baikal'], 'Lake Balkhash': ['Lake Balkhash'], 'Aral Sea': ['North Aral Sea', 'South Aral Sea', 'Aral Sea'],
  'Lake Ladoga': ['Lake Ladoga'], 'Lake Onega': ['Lake Onega'], 'Issyk-Kul': ['Issyk-Kul'], 'Lake Van': ['Lake Van'], 'Lake Urmia': ['Lake Urmia'],
  'Dead Sea': ['Dead Sea'], 'Sea of Galilee': ['Sea of Galilee'], 'Tonlé Sap': ['Tonlé Sap', 'Tonle Sap'], 'Qinghai Lake': ['Qinghai Hu', 'Qinghai Lake'],
  'Lake Geneva': ['Lake Geneva', 'Lac Léman'], 'Lake Constance': ['Bodensee', 'Lake Constance'], 'Vänern': ['Vänern', 'Vanern'], 'Lake Eyre': ['Lake Eyre North', 'Lake Eyre'],
  'Lake Taupo': ['Lake Taupo']}
save_phys('lakes', merge(LK, LAKES, lambda p: [p.get('name'), p.get('name_en'), p.get('name_alt')], 'poly'), 0.01)

GR = load('ne_50m_geography_regions_polys.geojson')['features']
grk = lambda p: [p.get('NAME_EN'), p.get('NAME')]
MOUNT = ['Alps', 'Andes', 'Caucasus Mountains', 'Great Dividing Range', 'Himalayas', 'Rocky Mountains', 'Tian Shan', 'Transantarctic Mountains', 'Ural Mountains',
  'Alaska Range', 'Altai Mountains', 'Annamite Range', 'Appalachian Mountains', 'Atlas Mountains', 'Brooks Range', 'Cascade Range', 'Coast Mountains', 'Ethiopian Highlands',
  'Greater Khingan', 'Hindu Kush', 'Karakoram', 'Kunlun Mountains', 'Pamir mountains', 'Stanovoy Range', 'Zagros Mountains', 'Carpathian Mountains', 'Drakensberg',
  'Eastern Ghats', 'Western Ghats', 'Elburz Mountains', 'Pyrenees', 'Scandinavian Mountains', 'Sierra Madre Occidental', 'Sierra Madre Oriental', 'Tibesti Mountains',
  'Verkhoyansk Range', 'Mackenzie Mountains', 'Balkan Mountains', 'Dinaric Alps', 'Guiana Highlands', 'Qinling', 'New Guinea Highlands', 'Pontic Mountains', 'Cantabrian Mountains']
mgroups = {('Pamirs' if m == 'Pamir mountains' else m): [m] for m in MOUNT}
mgroups['Sierra Nevada (US)'] = ['__sn__']
mfeats = merge(GR, mgroups, grk, 'poly')
sn = [f for f in GR if f['properties']['NAME_EN'] == 'Sierra Nevada' and f['properties']['SCALERANK'] == 3]
if sn:
    mfeats.append({'type': 'Feature', 'properties': {'name': 'Sierra Nevada', 'aliases': ['Sierra Nevada']}, 'geometry': cw(sn[0]['geometry'])})
for f in mfeats:  # "Ural" for "Ural Mountains", etc.
    n = f['properties']['name']
    f['properties']['aliases'] = sorted(set(f['properties']['aliases'] + [re.sub(r' (Mountains|Range|Highlands)$', '', n), n.replace('Mountains', '').strip()]))
save_phys('mountains', mfeats, 0.02)

DES = ['Gobi Desert', 'Sahara', 'Kalahari Desert', "Rub' al Khali", 'Atacama Desert', 'Great Sandy Desert', 'Great Victoria Desert', 'Karakum Desert', 'Kyzyl Kum',
  'Libyan Desert', 'Namib', 'Nubian Desert', 'Syrian Desert', 'Thar Desert', 'Chihuahuan Desert', 'Dasht-e Lut', 'Gibson Desert', 'Sonoran Desert', 'Taklamakan',
  'Ténéré', 'Ordos Desert', 'Betpak-Dala']
dfeats = merge(GR, {d: [d] for d in DES}, grk, 'poly')
for f in dfeats:
    n = f['properties']['name']
    f['properties']['aliases'] = sorted(set(f['properties']['aliases'] + [re.sub(r' Desert$', '', n), n + ' Desert', 'Empty Quarter' if 'Khali' in n else n]))
save_phys('deserts', dfeats, 0.02)

MAR = load('ne_50m_geography_marine_polys.geojson')['features']
mk = lambda p: [p.get('name_en') or p.get('NAME_EN'), p.get('name') or p.get('NAME')]
SEAS = sorted({(f['properties'].get('name_en') or f['properties'].get('NAME_EN')) for f in MAR
               if (f['properties'].get('featurecla') or f['properties'].get('FEATURECLA')) in ('ocean', 'sea', 'gulf', 'bay')
               and (f['properties'].get('scalerank') if f['properties'].get('scalerank') is not None else f['properties'].get('SCALERANK')) <= 2})
SEAS += ['Adriatic Sea', 'Aegean Sea', 'Gulf of Aden', 'Gulf of California', 'Gulf of Oman', 'Gulf of Carpentaria', 'Great Australian Bight', 'White Sea', 'Ionian Sea', 'Gulf of Bothnia']
sfeats = merge(MAR, {s: [s] for s in SEAS}, mk, 'poly')
for f in sfeats:
    n = f['properties']['name']
    f['properties']['aliases'] = sorted(set(f['properties']['aliases'] + [re.sub(r' (Sea|Ocean)$', '', n), re.sub(r'^(Gulf|Bay|Sea) of (the )?', '', n)]))
save_phys('seas', sfeats, 0.05)


# ---------- biomes (RESOLVE Ecoregions 2017, dissolved by biome) ----------
import shapefile
from shapely.ops import unary_union
BIOMES = {1: ('Tropical moist forest', ['tropical rainforest', 'rainforest', 'tropical moist broadleaf forest', 'tropical forest', 'jungle']),
  2: ('Tropical dry forest', ['tropical dry broadleaf forest', 'dry forest']), 3: ('Tropical coniferous forest', ['tropical conifer forest']),
  4: ('Temperate broadleaf forest', ['temperate deciduous forest', 'temperate forest', 'deciduous forest', 'broadleaf forest', 'temperate broadleaf and mixed forest']),
  5: ('Temperate conifer forest', ['temperate coniferous forest', 'conifer forest', 'coniferous forest']), 6: ('Boreal forest', ['taiga', 'boreal forest taiga', 'boreal']),
  7: ('Tropical grassland and savanna', ['savanna', 'savannah', 'tropical grassland', 'tropical savanna']),
  8: ('Temperate grassland', ['prairie', 'steppe', 'pampas', 'temperate grassland', 'temperate savanna', 'grassland']),
  9: ('Flooded grassland', ['wetland', 'wetlands', 'flooded savanna', 'flooded grasslands']), 10: ('Montane grassland', ['alpine grassland', 'montane shrubland', 'alpine', 'montane']),
  11: ('Tundra', ['arctic tundra']), 12: ('Mediterranean scrub', ['mediterranean', 'chaparral', 'mediterranean forest', 'mediterranean woodland']),
  13: ('Desert and xeric shrubland', ['desert', 'deserts', 'xeric shrubland']), 14: ('Mangroves', ['mangrove'])}
sf = shapefile.Reader(os.path.join(D, 'eco', 'Ecoregions2017.shp'), encoding='latin1')
parts, colors = {}, {}
for sr in sf.iterShapeRecords():
    r = sr.record
    if r['BIOME_NAME'] == 'N/A' or int(r['BIOME_NUM']) not in BIOMES:
        continue
    g = shape(sr.shape.__geo_interface__)
    if not g.is_valid:
        g = g.buffer(0)
    g = g.simplify(0.05, preserve_topology=True)
    if not g.is_empty:
        parts.setdefault(int(r['BIOME_NUM']), []).append(g)
        colors[int(r['BIOME_NUM'])] = r['COLOR_BIO']
bfeats = []
for num, gs in sorted(parts.items()):
    u = unary_union([x.buffer(0.02) for x in gs]).buffer(-0.02).simplify(0.06, preserve_topology=True)
    polys = [p for p in (u.geoms if u.geom_type == 'MultiPolygon' else [u]) if p.area > 0.08]
    disp, al = BIOMES[num]
    bfeats.append({'type': 'Feature', 'properties': {'name': disp, 'aliases': sorted(set([disp] + al)), 'color': colors[num]},
                   'geometry': cw(mapping(type(u)(polys) if u.geom_type == 'MultiPolygon' else u))})
save_phys('biomes', bfeats, 0)


# ---------- flags (flag-icons, MIT) ----------
fdir = os.path.join(OUT, 'flags')
os.makedirs(fdir, exist_ok=True)
nf = 0
for c in out:
    src = os.path.join(D, 'flags', 'package', 'flags', '4x3', c['a2'] + '.svg')
    if os.path.exists(src):
        shutil.copy(src, os.path.join(fdir, c['a2'] + '.svg'))
        nf += 1
    else:
        print('  no flag for', c['name'])
shutil.copy(os.path.join(D, 'flags', 'package', 'LICENSE'), os.path.join(fdir, 'LICENSE'))
print('flags', nf)


# ---------- Pin Drop: pixel land grid + random-city pool ----------
from shapely.geometry import box
from shapely.prepared import prep
CELL = 1.5  # degrees per map "pixel"
land = unary_union([shape(f['geometry']).buffer(0) for f in load('ne_50m_land.geojson')['features']])
pl = prep(land)
cols, rows = int(360 / CELL), int(180 / CELL)
bits = []
for r in range(rows):
    lat1 = 90 - r * CELL
    for c in range(cols):
        lon0 = -180 + c * CELL
        b = box(lon0, lat1 - CELL, lon0 + CELL, lat1)
        bits.append('1' if pl.intersects(b) and land.intersection(b).area >= 0.22 * b.area else '0')
save('landgrid.json', {'cell': CELL, 'cols': cols, 'rows': rows, 'bits': ''.join(bits)})
print('land grid', cols, 'x', rows, bits.count('1'), 'land cells')

region_of = {A3_FIX.get(c['cca3'], c['cca3']): c['region'] for c in m}
region_of.update({c['cca3']: c['region'] for c in m})
pool = [p for p in PL if (p.get('pop_max') or 0) >= 750000 or p.get('adm0cap') == 1]
pc = []
for p in pool:
    reg = region_of.get(p['adm0_a3']) or region_of.get(p['sov_a3']) or ''
    if not reg or reg == 'Antarctic':
        continue
    pc.append([p['name'], p['adm0name'], reg, round(p['longitude'], 3), round(p['latitude'], 3), 1 if p.get('adm0cap') == 1 else 0, p.get('pop_max') or 0])
save('pincities.json', pc)
print('pin cities', len(pc))
