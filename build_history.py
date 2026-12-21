"""Build the Historical section's data: docs/data/old_*.js (old borders) and docs/data/events.js (event locations).

Run:  uv run --no-project --with topojson --with shapely python -I -X utf8 build_history.py "<repo folder>"

Needs only sources/ne_adm1.geojson and ne_50m_lakes.geojson (Natural Earth, public domain; fetch_sources.py gets them).
Old borders are assembled from today's provinces and cut along lines written out below, so 20th-century maps follow
real boundaries closely, while 1700-1880 frontiers are approximate. The event list is in history_events.txt.
"""
import json, os, re, sys, unicodedata
import topojson
from shapely import coverage_simplify, make_valid
from shapely.geometry import LineString, MultiPolygon, Polygon, box, mapping, shape
from shapely.geometry.polygon import orient
from shapely.ops import unary_union

ROOT = sys.argv[1]
OUT = os.path.join(ROOT, 'docs', 'data')

def polys(g):
    return [p for p in getattr(g, 'geoms', [g]) if p.geom_type == 'Polygon']


# thin the 10m outlines once, keeping shared borders shared; tiny islands would collapse, so those stay as they are
with open(os.path.join(ROOT, 'sources', 'ne_adm1.geojson'), encoding='utf-8') as f:
    FTS = json.load(f)['features']
with open(os.path.join(ROOT, 'sources', 'ne_50m_lakes.geojson'), encoding='utf-8') as f:
    LAKES = unary_union([make_valid(shape(ft['geometry'])).simplify(.02) for ft in json.load(f)['features']
                         if ft['properties']['name'] in ('Lake Superior', 'Lake Michigan', 'Lake Huron', 'Lake Erie', 'Lake Ontario')])
RAW = [make_valid(shape(ft['geometry'])) for ft in FTS]
ADM = {}
for ft, raw, g in zip(FTS, RAW, coverage_simplify(RAW, .02)):
    g = raw if raw.area < .3 and len(polys(raw)) > 1 or g.is_empty else g if g.is_valid else g.buffer(0)
    if ft['properties']['adm0_a3'] in ('USA', 'CAN') and g.intersects(LAKES):  # states are drawn out into the Great Lakes
        g = g.difference(LAKES)
    ADM.setdefault(ft['properties']['adm0_a3'], []).append((str(ft['properties']['name']), g))


def save(key, obj):
    with open(os.path.join(OUT, key + '.js'), 'w', encoding='utf-8') as f:
        f.write('(window.GEO=window.GEO||{})[' + json.dumps(key) + ']=')
        json.dump(obj, f, ensure_ascii=False, separators=(',', ':'))
        f.write(';\n')


def U(*gs):
    """Union, closing the hairline gaps left where neighbouring countries don't share vertices."""
    return unary_union(gs).buffer(0.004, join_style=2).buffer(-0.004, join_style=2)


def C(codes):
    """Whole countries: C('DEU POL')."""
    return U(*[g for c in codes.split() for _, g in ADM[c]])


def A(code, names):
    """Some provinces of a country: A('POL', 'Opole|Lubusz')."""
    want = names.split('|')
    missing = set(want) - {n for n, _ in ADM[code]}
    assert not missing, (code, missing)
    return U(*[g for n, g in ADM[code] if n in want])


def P(*pts):
    return Polygon(pts).buffer(0)


def B(w, s, e, n):
    return box(w, s, e, n)


def densify(arc, step):
    """Split long straight runs of a delta-coded arc, so a border on a parallel curves with the map projection."""
    out = [arc[0]]
    for dx, dy in arc[1:]:
        n = max(1, int(abs(dx) / step))
        at = [(round(dx * i / n), round(dy * i / n)) for i in range(n + 1)]
        out += [[b[0] - a[0], b[1] - a[1]] for a, b in zip(at, at[1:])]
    return out


def layer(key, items, tol, scatter=False, clip=None):
    """items: (name, aliases 'a;b', note, geometry). Where two overlap, the earlier item wins."""
    feats, taken = [], None
    for name, alias, note, g in items:
        if clip is not None:
            g = g.intersection(clip)
        if taken is not None:
            g = g.difference(taken.buffer(0.0005))
        taken = g if taken is None else unary_union([taken, g])
        ps = sorted([p for p in polys(g) if p.area > 1e-7], key=lambda p: -p.area)
        assert ps, name
        # specks: drop them from big places, keep every island of small ones
        ps = [p for p in ps if p.area > min(tol * tol * 4, ps[0].area * .02)]
        pts = [ps[0].representative_point()]
        if scatter:  # island groups get a dot on each far-apart part
            for p in ps:
                c = p.representative_point()
                if len(pts) < 8 and all(c.distance(o) > 3 for o in pts):
                    pts.append(c)
        g = MultiPolygon([orient(p, -1.0) for p in ps])
        feats.append({'type': 'Feature', 'geometry': mapping(g), 'properties': {
            'name': name, 'aliases': [a for a in alias.split(';') if a], 'note': note,
            'pts': [[round(p.x, 2), round(p.y, 2)] for p in pts]}})
    t = topojson.Topology({'type': 'FeatureCollection', 'features': feats}, object_name='old', prequantize=100000, toposimplify=tol, prevent_oversimplify=True, winding_order=None).to_json()
    t = json.loads(t)
    t['arcs'] = [densify(a, 1 / t['transform']['scale'][0]) for a in t['arcs']]
    save('old_' + key, t)
    print(f'old_{key}: {len(feats)} places, {os.path.getsize(os.path.join(OUT, f'old_{key}.js')) // 1024} KB')


# ---------- pieces used more than once ----------
AUSTRIA_POL = A('POL', 'Lesser Poland|Subcarpathian').intersection(B(18, 48, 24, 50.35))
GALICIA = U(AUSTRIA_POL, A('UKR', "L'viv|Ivano-Frankivs'k|Ternopil'"))
TRANSYLVANIA = A('ROU', 'Satu Mare|Arad|Bihor|Timis|Caras-Severin|Maramures|Cluj|Bistrita-Nasaud|Salaj|Hunedoara|Covasna|Brasov|Sibiu|Mures|Harghita|Alba')
VOJVODINA = A('SRB', 'Severno-Backi|Zapadno-Backi|Severno-Banatski|Sremski|Južno-Backi|Srednje-Banatski|Južno-Banatski')
TYROL_S = A('ITA', 'Bozen|Trento')
KUSTENLAND = A('ITA', 'Gorizia|Trieste')
AUSTRIA_CORE = U(C('AUT CZE SVK HUN SVN HRV'), GALICIA, A('UKR', 'Transcarpathia|Chernivtsi'), TRANSYLVANIA, VOJVODINA, TYROL_S, KUSTENLAND)
SILESIA_W = A('POL', 'Silesian').intersection(P((18, 49.93), (18.6, 49.93), (19.1, 50.15), (19.1, 50.6), (18.75, 51.2), (18, 51.2)))
PRUSSIA_E = U(A('POL', 'Pomeranian|West Pomeranian|Warmian-Masurian|Lubusz|Kuyavian-Pomeranian|Lower Silesian|Opole'),
              A('POL', 'Greater Poland').difference(P((17.95, 51), (17.85, 51.9), (18.1, 52.35), (19.5, 52.5), (19.5, 51))), SILESIA_W,
              A('RUS', 'Kaliningrad'), A('LTU', 'Klaipedos'))
CONGRESS_POL = C('POL').difference(U(PRUSSIA_E, AUSTRIA_POL))
MOLDAVIA = A('ROU', 'Botosani|Iasi|Vaslui|Galati|Suceava|Vrancea|Neamt|Bacau')
DOBRUJA = A('ROU', 'Constanta|Tulcea')
WALLACHIA = C('ROU').difference(U(TRANSYLVANIA, MOLDAVIA, DOBRUJA))
KARS = A('TUR', 'Kars|Ardahan|Artvin|Iğdir')
S_JUTLAND = A('DNK', 'Syddanmark').intersection(P((8, 54.7), (8, 55.32), (9.0, 55.42), (9.68, 55.48), (9.75, 55.2), (10.1, 55.05), (10.1, 54.7)))
UKR_RUS = C('UKR').difference(U(GALICIA, A('UKR', 'Transcarpathia|Chernivtsi')))
MAINLAND_RUS = C('RUS').difference(A('RUS', 'Kaliningrad'))
W_THRACE = A('GRC', 'Anatoliki Makedonia kai Thraki').intersection(B(24.75, 40.5, 27, 42))
S_DOBRUJA = A('BGR', 'Dobrich|Silistra')
EU = B(-25, 12, 180, 84)
WSAH = U(C('SAH'), A('MAR', 'Laâyoune - Boujdour - Sakia El Hamra|Oued el Dahab'))
MOROCCO = C('MAR').difference(WSAH)

# ---------- Europe ----------
layer('europe1815', [
    ('Free City of Kraków', 'krakow;cracow;free city of cracow;republic of krakow', 'A tiny neutral republic around Kraków, in Poland', P((19.3, 50.02), (19.95, 50.02), (20.1, 50.07), (20.0, 50.2), (19.55, 50.25), (19.25, 50.15))),
    ('Kingdom of Lombardy–Venetia', 'lombardy venetia;lombardy;venetia', 'Austrian-ruled north-east Italy', A('ITA', 'Varese|Como|Sondrio|Belluno|Udine|Pordenone|Venezia|Padova|Rovigo|Bergamo|Brescia|Cremona|Mantova|Milano|Lecco|Monza e Brianza|Lodi|Pavia|Vicenza|Verona|Treviso')),
    ('Kingdom of Sardinia', 'sardinia;sardinia piedmont;piedmont;piedmont sardinia;savoy', 'Piedmont, Liguria and Sardinia in Italy, plus Savoy and Nice in France', U(A('ITA', 'Aoste|Verbano-Cusio-Ossola|Imperia|Cuneo|Turin|La Spezia|Genova|Savona|Vercelli|Novara|Alessandria|Asti|Biella|Carbonia-Iglesias|Sassari|Nuoro|Olbia-Tempio|Oristrano|Medio Campidano|Cagliari|Ogliastra'), A('FRA', 'Savoie|Haute-Savoie'), A('FRA', 'Alpes-Maritimes').intersection(B(7.15, 43, 8, 45)))),
    ('Duchy of Parma', 'parma', 'Given to Napoleon’s wife Marie Louise; now in Emilia-Romagna, Italy', A('ITA', 'Piacenza|Parma')),
    ('Duchy of Modena', 'modena', 'Now part of Emilia-Romagna and Tuscany, Italy', A('ITA', 'Reggio Emilia|Modena|Massa-Carrara')),
    ('Grand Duchy of Tuscany', 'tuscany', 'Tuscany, in Italy', A('ITA', 'Grosseto|Livorno|Pisa|Lucca|Siena|Arezzo|Firenze|Pistoia|Prato')),
    ('Papal States', 'papal state;states of the church', 'Central Italy, ruled by the Pope', A('ITA', 'Rimini|Pesaro e Urbino|Ferrara|Ravenna|Forlì-Cesena|Ancona|Macerata|Fermo|Ascoli Piceno|Latina|Roma|Viterbo|Rieti|Bologna|Terni|Perugia|Frosinone')),
    ('Kingdom of the Two Sicilies', 'two sicilies;naples;kingdom of naples;naples and sicily', 'Southern Italy and Sicily', A('ITA', "Teramo|Pescara|Chieti|Campobasso|Foggia|Barletta-Andria Trani|Bari|Brindisi|Lecce|Taranto|Matera|Cosenza|Crotene|Catanzaro|Reggio Calabria|Vibo Valentia|Potenza|Salerno|Napoli|Caserta|Trapani|Messina|Palermo|Agrigento|Caltanissetta|Ragusa|Siracusa|Catania|Enna|Benevento|Avellino|L'Aquila|Isernia")),
    ('Kingdom of Poland', 'congress poland;poland;russian poland', 'Congress Poland: its king was the Russian tsar', CONGRESS_POL),
    ('Moldavia', 'principality of moldavia', 'North-east Romania, under Ottoman suzerainty', MOLDAVIA),
    ('Wallachia', 'principality of wallachia', 'Southern Romania, under Ottoman suzerainty', WALLACHIA),
    ('Montenegro', 'prince bishopric of montenegro', 'Montenegro', C('MNE').intersection(B(18.6, 42.2, 19.4, 42.9))),
    ('Ionian Islands', 'united states of the ionian islands;ionian', 'A British protectorate; now Greek', A('GRC', 'Ionioi Nisoi')),
    ('Kingdom of Saxony', 'saxony', 'Saxony, in Germany', A('DEU', 'Sachsen').intersection(P((11, 50), (11, 51.5), (13.2, 51.45), (14.0, 51.35), (14.4, 51.2), (15.1, 51.0), (15.1, 50)))),
    ('Kingdom of Bavaria', 'bavaria', 'Bavaria and the Palatinate, in Germany', U(A('DEU', 'Bayern'), A('DEU', 'Rheinland-Pfalz').intersection(P((7.3, 49), (7.3, 49.5), (7.8, 49.75), (8.6, 49.65), (8.6, 48.9))))),
    ('Grand Duchy of Baden', 'baden', 'The western side of Baden-Württemberg, Germany', A('DEU', 'Baden-Württemberg').intersection(P((7, 47), (7, 49), (8.3, 49.8), (9.6, 49.9), (9.75, 49.55), (9.3, 49.35), (8.85, 49.2), (8.75, 48.95), (8.4, 48.75), (8.3, 48.35), (8.45, 48.1), (8.8, 47.95), (9.2, 47.9), (9.45, 47.65), (9.3, 47.5)))),
    ('Kingdom of Württemberg', 'wurttemberg;wuerttemberg', 'The eastern side of Baden-Württemberg, Germany', A('DEU', 'Baden-Württemberg')),
    ('Kingdom of Hanover', 'hanover;hannover', 'Lower Saxony, Germany; its king was also king of the United Kingdom', U(A('DEU', 'Niedersachsen')).difference(P((7.7, 52.55), (7.7, 53.75), (8.4, 53.75), (8.6, 53.2), (8.55, 52.6)))),
    ('Mecklenburg', 'mecklenburg schwerin;mecklenburg strelitz', 'Two small grand duchies in north-east Germany', A('DEU', 'Mecklenburg-Vorpommern').intersection(P((10, 53), (10, 54.6), (12.45, 54.6), (12.9, 54.0), (13.4, 53.7), (13.9, 53.35), (13.9, 53)))),
    ('Kingdom of Prussia', 'prussia', 'Northern Germany and western and northern Poland, in two separate blocks', U(PRUSSIA_E, A('DEU', 'Brandenburg|Berlin|Nordrhein-Westfalen|Mecklenburg-Vorpommern|Sachsen|Saarland'), A('DEU', 'Sachsen-Anhalt'), A('DEU', 'Rheinland-Pfalz'))),
    ('United Kingdom of the Netherlands', 'netherlands;holland;united netherlands;kingdom of the netherlands', 'The Netherlands and Belgium, joined until 1830', C('NLD BEL LUX')),
    ('Kingdom of Denmark', 'denmark', 'Denmark, plus Schleswig-Holstein (now German) and Iceland', U(C('DNK ISL FRO'), A('DEU', 'Schleswig-Holstein'))),
    ('Sweden–Norway', 'sweden norway;sweden and norway;united kingdoms of sweden and norway;sweden;norway', 'Two kingdoms under one king, 1814 to 1905', C('SWE NOR')),
    ('Austrian Empire', 'austria', 'Austria, Czechia, Slovakia, Hungary, Slovenia, Croatia and more', U(AUSTRIA_CORE, C('AUT'))),
    ('United Kingdom of Great Britain and Ireland', 'united kingdom;uk;britain;great britain;great britain and ireland;england', 'The whole of Ireland was included, 1801 to 1922', C('GBR IRL IMN')),
    ('Kingdom of France', 'france', 'France, back under a Bourbon king', C('FRA')),
    ('Kingdom of Spain', 'spain', 'Spain', C('ESP')),
    ('Kingdom of Portugal', 'portugal', 'Portugal', C('PRT')),
    ('Swiss Confederation', 'switzerland', 'Switzerland, its neutrality guaranteed in 1815', C('CHE')),
    ('Ottoman Empire', 'ottoman;ottomans;turkey', 'Turkey, Greece, Bulgaria, Serbia, Bosnia, Albania and North Macedonia', C('TUR GRC BGR SRB BIH MKD KOS ALB CYP CYN MNE ROU SYR')),
    ('Russian Empire', 'russia', 'Russia, Finland, the Baltics, Belarus, most of Ukraine and Moldova', U(MAINLAND_RUS, C('FIN EST LVA LTU BLR MDA ALD GEO AZE'), UKR_RUS)),
], .03, clip=EU)

GERMANY14 = U(C('DEU'), PRUSSIA_E, A('FRA', 'Moselle|Bas-Rhin|Haute-Rhin'), S_JUTLAND)
RUSSIA14 = U(MAINLAND_RUS, C('FIN ALD EST LVA LTU BLR MDA GEO ARM AZE KAZ KAB KGZ TJK TKM UZB'), UKR_RUS, CONGRESS_POL, KARS)
ITALY14 = C('ITA SMR VAT').difference(U(TYROL_S, KUSTENLAND))
OTTOMAN14 = U(C('TUR').difference(KARS), C('SYR LBN ISR PSX JOR IRQ'), A('SAU', 'Tabuk|Al Madinah|Makkah|Al Bahah|`Asir|Jizan'),
              A('YEM', "Sa`dah|Hajjah|Al Jawf|Al Hudaydah|Ta`izz|Ma'rib|Sana'a|Raymah|Al Bayda'|Amran|Ibb|Al Mahwit|Dhamar|Amanat Al Asimah"))
layer('europe1914', [
    ('German Empire', 'germany;german reich;kaiserreich', 'Germany, plus western and northern Poland, Alsace-Lorraine and Kaliningrad', GERMANY14),
    ('Austria-Hungary', 'austria hungary;austro hungarian empire;austria;austro hungary', 'Austria, Hungary, Czechia, Slovakia, Slovenia, Croatia, Bosnia and parts of five more', U(AUSTRIA_CORE, C('BIH'))),
    ('Kingdom of Montenegro', 'montenegro', 'Montenegro', C('MNE')),
    ('Principality of Albania', 'albania', 'Albania, independent since 1912', C('ALB')),
    ('Kingdom of Romania', 'romania', 'Romania without Transylvania, plus a strip of today’s Bulgaria', U(MOLDAVIA, WALLACHIA, DOBRUJA, S_DOBRUJA)),
    ('Kingdom of Bulgaria', 'bulgaria', 'Bulgaria, plus Greek Western Thrace', U(C('BGR'), W_THRACE)),
    ('Kingdom of Serbia', 'serbia', 'Serbia, Kosovo and North Macedonia', C('SRB KOS MKD')),
    ('Kingdom of Greece', 'greece', 'Greece', C('GRC')),
    ('Kingdom of Italy', 'italy', 'Italy without South Tyrol, Trento and Trieste', ITALY14),
    ('French Third Republic', 'france;third republic;french republic', 'France without Alsace-Lorraine', C('FRA')),
    ('United Kingdom of Great Britain and Ireland', 'united kingdom;uk;britain;great britain;great britain and ireland;england', 'The whole of Ireland was still included', C('GBR IRL IMN')),
    ('Kingdom of Spain', 'spain', 'Spain', C('ESP')),
    ('Portuguese Republic', 'portugal;portuguese first republic', 'Portugal, a republic since 1910', C('PRT')),
    ('Switzerland', 'swiss confederation', 'Switzerland', C('CHE LIE')),
    ('Belgium', 'kingdom of belgium', 'Belgium', C('BEL')),
    ('Netherlands', 'holland;kingdom of the netherlands', 'The Netherlands', C('NLD')),
    ('Luxembourg', 'grand duchy of luxembourg', 'Luxembourg', C('LUX')),
    ('Kingdom of Denmark', 'denmark', 'Denmark, ruling Iceland and without southern Jutland', C('DNK ISL FRO')),
    ('Kingdom of Norway', 'norway', 'Norway, independent of Sweden since 1905', C('NOR')),
    ('Kingdom of Sweden', 'sweden', 'Sweden', C('SWE')),
    ('Ottoman Empire', 'ottoman;turkey;ottomans', 'Turkey and much of the Middle East', OTTOMAN14),
    ('Russian Empire', 'russia', 'Russia, Finland, the Baltics, Belarus, Ukraine, Moldova and central Poland', RUSSIA14),
], .03, clip=EU)

E_GER = A('DEU', 'Sachsen|Brandenburg|Mecklenburg-Vorpommern|Thüringen|Sachsen-Anhalt').union(A('DEU', 'Berlin').intersection(B(13.4, 52, 14, 53)))
W_BERLIN = A('DEU', 'Berlin').difference(E_GER)
USSR = C('RUS EST LVA LTU BLR UKR MDA GEO ARM AZE KAZ KAB KGZ TJK TKM UZB')
layer('europe1980', [
    ('West Berlin', 'berlin west', 'A walled-in western enclave deep inside East Germany', W_BERLIN),
    ('East Germany', 'gdr;ddr;german democratic republic', 'Eastern Germany, until reunification in 1990', E_GER),
    ('West Germany', 'frg;federal republic of germany;brd', 'Western Germany', C('DEU')),
    ('Czechoslovakia', '', 'Czechia and Slovakia, split in 1993', C('CZE SVK')),
    ('Yugoslavia', 'jugoslavia', 'Slovenia, Croatia, Bosnia, Serbia, Montenegro, North Macedonia and Kosovo', C('SVN HRV BIH SRB MNE MKD KOS')),
    ('Soviet Union', 'ussr;soviet russia;union of soviet socialist republics', 'Fifteen countries today, from Estonia to Kazakhstan', USSR),
] + [(n, al, 'Same borders today', C(c)) for n, al, c in [
    ('Poland', "polish people's republic", 'POL'), ('Hungary', "hungarian people's republic", 'HUN'), ('Romania', '', 'ROU'),
    ('Bulgaria', '', 'BGR'), ('Albania', '', 'ALB'), ('Greece', '', 'GRC'), ('Turkey', 'turkiye', 'TUR'), ('Italy', '', 'ITA SMR VAT'),
    ('Austria', '', 'AUT'), ('Switzerland', '', 'CHE LIE'), ('France', '', 'FRA MCO'), ('Spain', '', 'ESP'), ('Portugal', '', 'PRT'),
    ('Belgium', '', 'BEL'), ('Netherlands', 'holland', 'NLD'), ('Luxembourg', '', 'LUX'), ('Denmark', '', 'DNK FRO'), ('Norway', '', 'NOR'),
    ('Sweden', '', 'SWE'), ('Finland', '', 'FIN ALD'), ('Iceland', '', 'ISL'), ('Ireland', 'republic of ireland;eire', 'IRL'),
    ('United Kingdom', 'uk;britain;great britain', 'GBR IMN')]], .03, clip=EU)

# ---------- Africa ----------
AF = B(-26, -36, 58, 38)
COASTAL_E = LineString([(43.5, .8), (42.0, -1.2), (40.9, -2.3), (40.1, -3.3), (39.5, -4.6), (39.0, -5.6), (38.8, -6.4), (39.5, -7.6), (39.5, -9), (39.8, -10.3)]).buffer(.75)
MOZ_COAST = LineString([(40.6, -10.9), (40.6, -13), (40.7, -15), (39.5, -16.6), (37, -17.9), (35, -19.8), (35.3, -22), (35.4, -24), (33.5, -25.2), (32.6, -26.6)]).buffer(1.1)
KZN = A('ZAF', 'KwaZulu-Natal')
ZULU = KZN.intersection(P((29.6, -27), (30.0, -28.0), (30.5, -28.75), (31.0, -29.0), (31.6, -29.3), (33.2, -29), (33.2, -26.5)))
GHA_COAST = C('GHA').intersection(P((-3.5, 4), (-3.5, 5.6), (-2, 5.9), (-1, 5.9), (0, 6.3), (1.3, 6.3), (1.3, 4)))
SOKOTO = U(A('NGA', 'Kebbi|Niger|Sokoto|Zamfara|Katsina|Jigawa|Bauchi|Gombe|Kaduna|Kano|Nassarawa|Adamawa|Federal Capital Territory|Kwara'), A('CMR', 'Nord|Adamaoua'))
layer('africa1880', [
    ('Sultanate of Zanzibar', 'zanzibar', 'Zanzibar and the coast of Kenya and Tanzania', U(A('TZA', 'Kaskazini-Pemba|Kaskazini-Unguja|Kusini-Pemba|Zanzibar South and Central|Zanzibar West'), C('TZA KEN').intersection(COASTAL_E))),
    ('Portuguese Mozambique', 'mozambique;portuguese east africa', 'The coast of Mozambique', C('MOZ').intersection(MOZ_COAST)),
    ('Portuguese Angola', 'angola', 'The coast of Angola', A('AGO', 'Bengo|Benguela|Cuanza Norte|Cuanza Sul|Luanda|Namibe').intersection(B(11, -17, 14.6, -7.7))),
    ('Kingdom of Kongo', 'kongo;congo', 'Northern Angola and the mouth of the Congo', U(A('AGO', 'Uíge|Zaire'), A('COD', 'Bas-Congo'))),
    ('Lunda Empire', 'lunda;kingdom of lunda', 'North-east Angola and southern DR Congo', U(A('AGO', 'Lunda Norte|Lunda Sul'), A('COD', 'Bandundu|Kasaï-Occidental|Katanga').intersection(P((19.5, -6.2), (23.6, -6.2), (24, -11.5), (21, -11.5), (19.5, -8.2))))),
    ('Luba Empire', 'luba;kingdom of luba', 'South-east DR Congo', C('COD').intersection(P((24, -6), (27, -5.4), (28.2, -7), (27.4, -9.6), (25, -9.6), (24, -8)))),
    ('Barotseland', 'lozi;lozi kingdom;barotse', 'Western Zambia, the Lozi kingdom', A('ZMB', 'Western')),
    ('Ndebele Kingdom', 'ndebele;matabeleland;mthwakazi', 'South-west Zimbabwe', A('ZWE', 'Matabeleland North|Matabeleland South|Bulawayo')),
    ('Zulu Kingdom', 'zululand;zulu', 'Northern KwaZulu-Natal, South Africa; beat the British at Isandlwana in 1879', ZULU),
    ('Colony of Natal', 'natal', 'Southern KwaZulu-Natal, South Africa', KZN),
    ('Transvaal', 'south african republic;zar', 'Northern South Africa, a Boer republic annexed by Britain in 1877 and free again in 1881', A('ZAF', 'Gauteng|Limpopo|Mpumalanga|North West')),
    ('Orange Free State', '', 'The Free State province of South Africa, a Boer republic', A('ZAF', 'Free State')),
    ('Cape Colony', 'cape', 'The western and southern Cape, South Africa, under Britain', A('ZAF', 'Eastern Cape|Western Cape').union(A('ZAF', 'Northern Cape').intersection(B(16, -35, 26, -28)))),
    ('Basutoland', 'lesotho', 'Lesotho', C('LSO')),
    ('Swazi Kingdom', 'swaziland;eswatini;swazi', 'Eswatini', C('SWZ')),
    ('Kingdom of Madagascar', 'madagascar;merina;merina kingdom;imerina', 'Madagascar, under the Merina queens', C('MDG')),
    ('Buganda', 'kingdom of buganda', 'South-central Uganda', C('UGA').intersection(P((31.0, -1.1), (32.4, -.6), (33.3, 0), (33.1, 1.0), (32.3, 1.4), (31.2, .9), (30.9, 0)))),
    ('Bunyoro', 'bunyoro kitara;kingdom of bunyoro', 'Western Uganda', C('UGA').intersection(P((30.4, .8), (31.2, .9), (32.3, 1.4), (32.3, 2.3), (31.4, 2.4), (30.6, 1.6)))),
    ('Kingdom of Rwanda', 'rwanda', 'Rwanda', C('RWA')),
    ('Kingdom of Burundi', 'burundi', 'Burundi', C('BDI')),
    ('Ethiopian Empire', 'ethiopia;abyssinia', 'The highlands of Ethiopia', U(A('ETH', 'Tigray|Amhara'), C('ETH').intersection(P((36.2, 8.2), (39.6, 8.2), (40.2, 9.4), (40.2, 11), (36, 11))))),
    ('Khedivate of Egypt', 'egypt', 'Egypt, Sudan and the Red Sea coast', U(C('EGY SDN'), C('ERI'), C('SDS').intersection(B(24, 6.5, 34, 13)))),
    ('Ottoman Tripolitania', 'tripolitania;tripoli;libya;ottoman libya;vilayet of tripolitania', 'Libya, directly ruled by the Ottomans', C('LBY').intersection(P((8, 34), (26, 34), (26, 28), (20, 25.5), (14, 24.5), (9, 26)))),
    ('Beylik of Tunis', 'tunis;tunisia;regency of tunis', 'Tunisia, taken by France in 1881', C('TUN')),
    ('French Algeria', 'algeria', 'Northern Algeria', C('DZA').intersection(P((-3, 37.5), (-3, 32), (0, 31.5), (6, 31.5), (8.5, 33), (9.5, 37.5)))),
    ('Sultanate of Morocco', 'morocco', 'Morocco', MOROCCO),
    ('French Senegal', 'senegal', 'Senegal', C('SEN')),
    ('Sierra Leone', '', 'Sierra Leone, a British colony', C('SLE')),
    ('Liberia', '', 'Liberia, independent since 1847', C('LBR')),
    ('Wassoulou Empire', 'wassoulou;samori;mandinka empire;samory', 'Eastern Guinea and southern Mali, led by Samori Ture', U(A('GIN', 'Kankan|Kouroussa|Kérouané|Mandiana|Siguiri|Beyla'), A('MLI', 'Sikasso').intersection(B(-9, 10, -7, 12)))),
    ('Tukulor Empire', 'toucouleur empire;toucouleur;tukulor;tukular', 'Western and central Mali', C('MLI').intersection(P((-12, 12.6), (-9, 12.4), (-6, 13), (-3.4, 13.6), (-3, 15.4), (-6, 15.4), (-11.8, 15.4)))),
    ('Kong Empire', 'kong', 'Northern Ivory Coast', A('CIV', 'Savanes|Zanzan|Vallée du Bandama').intersection(B(-7, 8, -2.4, 11))),
    ('Mossi Kingdoms', 'mossi;mossi states', 'Central Burkina Faso', C('BFA').intersection(P((-2.8, 11.4), (-.4, 11.2), (.4, 12.2), (-.2, 13.3), (-1.8, 13.9), (-3, 13)))),
    ('Gold Coast', 'british gold coast', 'The coast of Ghana, a British colony', GHA_COAST),
    ('Asante Empire', 'asante;ashanti;ashanti empire', 'Central Ghana', A('GHA', 'Ashanti|Brong Ahafo|Western|Eastern')),
    ('Dahomey', 'kingdom of dahomey', 'Southern Benin', C('BEN').intersection(B(0, 6, 3, 8.4))),
    ('Bornu Empire', 'bornu;kanem bornu;borno', 'North-east Nigeria and the shores of Lake Chad', U(A('NGA', 'Borno|Yobe'), A('NER', 'Diffa').intersection(B(10, 13, 14, 15)))),
    ('Sokoto Caliphate', 'sokoto', 'Northern Nigeria and northern Cameroon', SOKOTO),
    ('Wadai Empire', 'wadai;ouaddai', 'Eastern Chad', A('TCD', 'Ouaddaï|Wadi Fira|Sila|Batha')),
], .04, clip=AF)

NEUKAMERUN = U(A('GAB', 'Wouleu-Ntem').intersection(B(9, 1.3, 14.5, 3)), A('COG', 'Sangha|Likouala').intersection(P((13, 1.0), (16.2, .6), (17.2, -.8), (18.2, 1), (17.3, 2.5), (16.5, 4), (13, 4))),
              C('CAF').intersection(P((14, 3), (16.6, 3), (18.6, 3.5), (18.6, 4.4), (16.5, 5.5), (15.5, 7.6), (14, 7.6))), A('TCD', 'Mayo-Kebbi Ouest|Logone Occidental'))
BR_CAMEROON = Polygon()
JUBALAND = C('SOM').intersection(P((40.9, 4.3), (42.05, 4.2), (42.3, 3), (42.7, 1.5), (42.75, .3), (42.6, -.4), (41, -2)))
SP_MOROCCO = MOROCCO.intersection(P((-6.4, 35.0), (-5.4, 34.95), (-4, 34.85), (-3, 34.95), (-2.3, 35.05), (-2, 36.2), (-6.4, 36.2)))
layer('africa1914', [
    ('Spanish Morocco', '', 'The northern strip of Morocco', SP_MOROCCO),
    ('French Morocco', 'morocco', 'Morocco, a French protectorate since 1912', MOROCCO),
    ('Spanish Sahara', 'rio de oro;spanish west africa', 'Western Sahara', WSAH),
    ('French Algeria', 'algeria', 'Algeria', C('DZA')),
    ('French Tunisia', 'tunisia', 'Tunisia', C('TUN')),
    ('Italian Libya', 'libya;tripolitania and cyrenaica;italian north africa', 'Libya, taken from the Ottomans in 1912', C('LBY')),
    ('Egypt', 'khedivate of egypt;sultanate of egypt', 'Egypt, under British occupation', C('EGY')),
    ('Anglo-Egyptian Sudan', 'sudan', 'Sudan and South Sudan', C('SDN SDS')),
    ('Kamerun', 'german cameroon;cameroon;cameroons', 'Cameroon and slices of its neighbours, under Germany', U(C('CMR'), NEUKAMERUN)),
    ('French West Africa', 'afrique occidentale francaise;aof', 'Senegal, Mali, Mauritania, Guinea, Ivory Coast, Burkina Faso, Benin and Niger', C('SEN MLI MRT GIN CIV BFA BEN NER')),
    ('French Equatorial Africa', 'afrique equatoriale francaise;aef', 'Gabon, Congo, Central African Republic and Chad', C('GAB COG CAF TCD')),
    ('Gambia', 'british gambia', 'The Gambia, under Britain', C('GMB')),
    ('Portuguese Guinea', '', 'Guinea-Bissau', C('GNB')),
    ('Sierra Leone', '', 'Sierra Leone, under Britain', C('SLE')),
    ('Liberia', '', 'Liberia, one of only two independent countries in Africa', C('LBR')),
    ('Togoland', 'german togoland;togo', 'Togo and eastern Ghana, under Germany', U(C('TGO'), C('GHA').intersection(P((.25, 6.6), (.9, 6.2), (1.3, 6.5), (1.3, 9.5), (.3, 10.6), (-.1, 10.3), (.1, 8.5), (.05, 7.3))))),
    ('Gold Coast', 'british gold coast', 'Ghana', C('GHA')),
    ('Nigeria', 'british nigeria', 'Nigeria, united under Britain in 1914', C('NGA')),
    ('Spanish Guinea', 'rio muni;spanish equatorial guinea', 'Equatorial Guinea', C('GNQ')),
    ('Belgian Congo', 'congo', 'DR Congo', C('COD')),
    ('Uganda', 'uganda protectorate;british uganda', 'Uganda, under Britain', C('UGA')),
    ('British East Africa', 'east africa protectorate;kenya', 'Kenya and Jubaland', U(C('KEN'), JUBALAND)),
    ('Italian Somaliland', '', 'Southern and eastern Somalia', C('SOM')),
    ('British Somaliland', '', 'Somaliland, in the north of Somalia', C('SOL')),
    ('French Somaliland', '', 'Djibouti', C('DJI')),
    ('Italian Eritrea', 'eritrea', 'Eritrea', C('ERI')),
    ('Ethiopian Empire', 'ethiopia;abyssinia', 'Ethiopia, which beat Italy at Adwa and stayed independent', C('ETH')),
    ('German East Africa', 'tanganyika;deutsch ostafrika', 'Tanzania, Rwanda and Burundi', C('TZA RWA BDI').difference(A('TZA', 'Kaskazini-Pemba|Kaskazini-Unguja|Kusini-Pemba|Zanzibar South and Central|Zanzibar West'))),
    ('Zanzibar', 'zanzibar protectorate;sultanate of zanzibar', 'The islands of Zanzibar, under Britain', C('TZA')),
    ('Portuguese Angola', 'angola;portuguese west africa', 'Angola', C('AGO')),
    ('Portuguese Mozambique', 'mozambique;portuguese east africa', 'Mozambique', C('MOZ')),
    ('Northern Rhodesia', '', 'Zambia', C('ZMB')),
    ('Southern Rhodesia', 'rhodesia', 'Zimbabwe', C('ZWE')),
    ('Nyasaland', '', 'Malawi', C('MWI')),
    ('German South West Africa', 'south west africa;german southwest africa', 'Namibia', C('NAM')),
    ('Bechuanaland', 'bechuanaland protectorate', 'Botswana', C('BWA')),
    ('Union of South Africa', 'south africa', 'South Africa, united in 1910', C('ZAF')),
    ('Basutoland', '', 'Lesotho', C('LSO')),
    ('Swaziland', '', 'Eswatini', C('SWZ')),
    ('Madagascar', 'french madagascar', 'Madagascar, under France', C('MDG')),
], .04, clip=AF)

# ---------- North America's lines ----------
DIVIDE_S = [(-111.05, 44.47), (-110.6, 44.3), (-110.17, 44.04), (-110.07, 43.75), (-109.87, 43.47), (-109.65, 43.18), (-109.13, 42.7), (-108.9, 42.37),
            (-108.4, 42.1), (-107.6, 41.9), (-107.3, 41.6), (-107.0, 41.2), (-106.9, 41.0), (-106.75, 40.9), (-106.6, 40.38), (-106.2, 40.35), (-105.88, 40.48), (-105.65, 40.25),
            (-105.78, 39.8), (-105.9, 39.6), (-106.06, 39.36), (-106.31, 39.36), (-106.56, 39.11), (-106.41, 38.83), (-106.33, 38.5), (-106.6, 38.16), (-107.0, 37.95), (-107.55, 37.8), (-106.8, 37.48), (-106.45, 37.0)]
DIVIDE_N = [(-113.95, 49.0), (-113.72, 48.7), (-113.35, 48.32), (-113.1, 48.0), (-112.8, 47.5), (-112.37, 47.08), (-112.31, 46.56), (-112.4, 46.2), (-112.41, 45.92), (-112.9, 45.95), (-113.3, 46.0), (-113.94, 45.69),
            (-113.5, 45.1), (-113.45, 44.95), (-113.0, 44.45), (-112.3, 44.55), (-111.5, 44.55)]
W_OF_DIVIDE = P(*(DIVIDE_N + DIVIDE_S + [(-106.45, 31), (-130, 31), (-130, 49)]))
UPPER_RIO = [(-106.5, 31.75), (-107.2, 32.6), (-107.25, 33.13), (-106.88, 34.06), (-106.67, 35.08), (-106.07, 36.0), (-105.73, 36.5), (-105.85, 37.47), (-106.35, 37.68), (-107.5, 37.8)]
ARKANSAS_R = [(-100.0, 37.75), (-100.87, 37.97), (-101.75, 37.93), (-102.6, 38.08), (-103.54, 37.98), (-104.6, 38.26), (-105.24, 38.44), (-106.0, 38.53), (-106.13, 38.84), (-106.29, 39.25)]
MISSOURI_R = [(-98.5, 42.95), (-99.35, 43.8), (-100.35, 44.37), (-100.45, 45.55), (-100.83, 46.8), (-101.0, 47.3), (-101.45, 47.5), (-102.5, 47.9), (-102.75, 48.1), (-102.75, 49.1)]
S = lambda names: A('USA', names)
L48 = C('USA').difference(S('Alaska|Hawaii'))
EAST = S('Michigan|Ohio|Pennsylvania|New York|Vermont|New Hampshire|Maine|Mississippi|Alabama|Georgia|South Carolina|North Carolina|Virginia|District of Columbia|Maryland|Delaware|New Jersey|Connecticut|Rhode Island|Massachusetts|Wisconsin|Illinois|Kentucky|Tennessee|West Virginia|Indiana')
MN_EAST = S('Minnesota').intersection(P((-92.8, 44.6), (-93.2, 45.0), (-94.2, 45.9), (-94.3, 46.4), (-93.6, 46.9), (-94.6, 47.3), (-95.2, 47.2), (-95.1, 49.5), (-89, 49.5), (-89, 44)))
GULF = U(S('Mississippi|Alabama').intersection(B(-92, 29, -85, 31)), S('Louisiana').intersection(P((-91.6, 31), (-89, 31), (-89, 30.05), (-90.3, 30.15), (-91.2, 30.3))))
FLORIDA = U(S('Florida'), GULF)
RED_BASIN = U(S('North Dakota').intersection(P((-102, 49.1), (-101.5, 48.4), (-100, 47.6), (-98.8, 46.6), (-97.8, 45.9), (-96, 45.9), (-96, 49.1))),
              S('South Dakota').intersection(P((-97.8, 45.95), (-97.3, 45.6), (-96.5, 45.55), (-96, 45.95))),
              S('Minnesota').intersection(P((-97.5, 45.55), (-96.4, 45.6), (-95.7, 46.2), (-95.2, 47.2), (-94.6, 47.6), (-93, 47.6), (-92.6, 48.6), (-95.1, 49.5), (-97.5, 49.5))))
TEXAS_CLAIM = U(S('Texas'), L48.intersection(P(*(UPPER_RIO + [(-107.5, 42.0), (-106.35, 42.0), (-106.35, 39.25)] + ARKANSAS_R[::-1] + [(-100.0, 36.5), (-103.0, 36.5), (-103.0, 32.0), (-106.5, 32.0)]))))
GADSDEN = U(S('Arizona').intersection(P((-115, 32.72), (-114.6, 32.72), (-113.5, 32.75), (-112.7, 32.95), (-112.2, 33.3), (-111.5, 33.1), (-110.9, 33.05), (-109.9, 32.9), (-109, 32.75), (-109, 31), (-115, 31))),
            S('New Mexico').intersection(P((-109.1, 32.75), (-109.1, 31), (-106.5, 31), (-106.55, 31.9), (-107.0, 32.35), (-108.2, 32.35), (-108.2, 32.75))))
OREGON = U(S('Washington|Oregon|Idaho'), S('Montana|Wyoming').intersection(W_OF_DIVIDE).intersection(B(-117, 42, -105, 50)))
CESSION = L48.intersection(P(*([(-125, 42.0), (-107.5, 42.0)] + UPPER_RIO[::-1] + [(-106.5, 31), (-125, 31)])))
layer('usa_growth', [
    ('Alaska Purchase', 'alaska', '1867: bought from Russia for $7.2 million', S('Alaska')),
    ('Annexation of Hawaii', 'hawaii;hawaii annexation', '1898: five years after its queen was overthrown', S('Hawaii')),
    ('Florida Cession', 'florida;adams onis treaty;florida purchase;spanish florida;spanish cession', '1819: given up by Spain in the Adams–Onís Treaty', FLORIDA),
    ('Red River Cession', 'red river basin;red river;british cession;convention of 1818;red river valley', '1818: Britain agreed to the 49th parallel as the border', RED_BASIN),
    ('Original United States', 'original states;treaty of paris;united states 1783;thirteen colonies;united states;original 13 colonies', '1783: everything Britain gave up at the Treaty of Paris', U(EAST, MN_EAST)),
    ('Texas Annexation', 'texas;republic of texas;annexation of texas', '1845: the Republic of Texas, with all the land it claimed', TEXAS_CLAIM),
    ('Gadsden Purchase', 'gadsden', '1853: bought from Mexico for a southern railway route', GADSDEN),
    ('Mexican Cession', 'mexican american war;treaty of guadalupe hidalgo', '1848: taken after the Mexican–American War', CESSION),
    ('Oregon Territory', 'oregon;oregon country;oregon treaty;oregon cession', '1846: split with Britain along the 49th parallel', OREGON),
    ('Louisiana Purchase', 'louisiana', '1803: bought from Napoleon for $15 million', L48),
], .02)

# Territories as they stood after the Kansas–Nebraska Act of 1854
PLAINS = L48.difference(W_OF_DIVIDE)
WEST_ALL = L48.difference(S('California|Texas'))
MN_TERR = U(S('Minnesota'), S('North Dakota|South Dakota').difference(P(*([(-98.5, 42.5)] + MISSOURI_R + [(-105, 49.1), (-105, 42.5)]))))
NM_TERR = U(S('New Mexico|Arizona'), S('Nevada').intersection(B(-115.9, 34, -114, 37)), S('Colorado').intersection(B(-107, 36.9, -103, 38)).difference(W_OF_DIVIDE))
layer('usa1854', [
    ('Minnesota Territory', 'minnesota', 'Minnesota and the eastern Dakotas', MN_TERR),
    ('Indian Territory', 'indian country;oklahoma', 'Oklahoma, where the Five Nations were forced to move', S('Oklahoma').intersection(B(-100, 33, -94, 37.1))),
    ('New Mexico Territory', 'new mexico', 'New Mexico, Arizona and the tips of Nevada and Colorado', NM_TERR),
    ('Kansas Territory', 'kansas', 'Kansas and eastern Colorado', U(S('Kansas'), S('Colorado').intersection(PLAINS).intersection(B(-110, 36, -101, 40)))),
    ('Utah Territory', 'utah;deseret', 'Utah, most of Nevada and western Colorado', U(S('Utah|Nevada'), S('Colorado|Wyoming').intersection(W_OF_DIVIDE).intersection(B(-115, 36, -104, 42)))),
    ('Washington Territory', 'washington', 'Washington, northern Idaho and western Montana', U(S('Washington'), S('Idaho|Montana').intersection(W_OF_DIVIDE).intersection(B(-118, 46, -108, 50)))),
    ('Oregon Territory', 'oregon', 'Oregon, southern Idaho and a corner of Wyoming', U(S('Oregon|Idaho'), S('Montana|Wyoming').intersection(W_OF_DIVIDE).intersection(B(-118, 42, -108, 46)))),
    ('Nebraska Territory', 'nebraska', 'Nebraska, Wyoming, Montana and the western Dakotas: the biggest of them all', U(S('Nebraska|Wyoming|Montana|North Dakota|South Dakota'), S('Colorado'))),
    ('California', 'state of california', 'A state since 1850', S('California')),
    ('Texas', 'state of texas', 'A state since 1845', S('Texas')),
], .02)

ON, QC, NL = A('CAN', 'Ontario'), A('CAN', 'Québec'), A('CAN', 'Newfoundland and Labrador')
ON_DIVIDE = [(-90.9, 47.9), (-90.6, 48.6), (-90.2, 49.2), (-89.3, 49.7), (-88.6, 50.4), (-87.0, 50.1), (-86.0, 49.4), (-85.0, 48.9), (-84.2, 48.3), (-82.8, 47.9), (-81.5, 47.9), (-80.3, 48.15), (-79.5, 48.2)]
QC_DIVIDE = [(-79.5, 48.2), (-77.5, 48.2), (-76.0, 48.6), (-74.5, 49.2), (-73.6, 50.2), (-72.2, 51.2), (-70.5, 52.2), (-68.5, 52.7), (-67.0, 52.9), (-64.5, 52.6), (-62.0, 52.1), (-57.0, 52.1)]
ON_SOUTH = ON.intersection(P(*(ON_DIVIDE + [(-79.5, 47.5), (-73, 47.5), (-73, 41), (-90.9, 41)])))
QC_SOUTH = QC.intersection(P(*(QC_DIVIDE + [(-56, 52), (-56, 44), (-80, 44)])))
ALL13 = [('Massachusetts Bay', 'massachusetts;province of massachusetts bay', 'Massachusetts and Maine', S('Massachusetts|Maine')),
         ('New Hampshire', '', 'New Hampshire', S('New Hampshire')), ('Rhode Island', 'rhode island and providence plantations', 'Rhode Island', S('Rhode Island')),
         ('Connecticut', '', 'Connecticut', S('Connecticut')), ('New York', 'province of new york', 'New York and Vermont, which New Hampshire also claimed', S('New York|Vermont')),
         ('New Jersey', '', 'New Jersey', S('New Jersey')), ('Pennsylvania', '', 'Pennsylvania', S('Pennsylvania')), ('Delaware', 'lower counties', 'Delaware, sharing a governor with Pennsylvania', S('Delaware')),
         ('Maryland', '', 'Maryland', S('Maryland|District of Columbia')), ('Virginia', '', 'Virginia and West Virginia', S('Virginia|West Virginia')),
         ('North Carolina', '', 'North Carolina', S('North Carolina')), ('South Carolina', '', 'South Carolina', S('South Carolina'))]
GA_EAST = S('Georgia').intersection(P((-83.6, 35.1), (-83.4, 34.4), (-83.0, 33.6), (-82.9, 32.6), (-82.6, 31.8), (-82.9, 31), (-82.6, 30), (-80, 30), (-80, 35.1)))
WFL = U(S('Florida').intersection(B(-88, 29, -85.02, 31.1)), S('Mississippi|Alabama').intersection(B(-92, 29, -84.9, 32.47)), S('Louisiana').intersection(P((-91.6, 31), (-89, 31), (-89, 30.05), (-90.3, 30.15), (-91.2, 30.3))))
NOVA = A('CAN', 'Nova Scotia|New Brunswick')
layer('usa1775', ALL13 + [
    ('Georgia', '', 'Eastern Georgia; the youngest of the thirteen colonies', GA_EAST),
    ('East Florida', '', 'The Florida peninsula, British from 1763 to 1783', S('Florida').intersection(B(-85.02, 24, -79, 31.2))),
    ('West Florida', '', 'The Florida panhandle and the coast to the Mississippi, British from 1763 to 1783', WFL),
    ('Province of Quebec', 'quebec', 'Southern Quebec, Ontario and the lands north of the Ohio River, by the Quebec Act of 1774', U(ON_SOUTH, QC_SOUTH, S('Ohio|Indiana|Illinois|Michigan|Wisconsin'), MN_EAST)),
    ('Nova Scotia', '', 'Nova Scotia and New Brunswick', NOVA),
    ('Indian Reserve', 'proclamation line;indian country;indian lands', 'Kentucky, Tennessee and the Deep South, closed to settlers by the Proclamation of 1763', U(S('Kentucky|Tennessee|Georgia|Alabama|Mississippi'))),
    ('Spanish Louisiana', 'louisiana', 'Everything from the Mississippi to the Rockies, Spanish from 1762 to 1800', L48.intersection(B(-108, 28, -88, 49.5)).difference(P(*(ARKANSAS_R + [(-108, 39.25), (-108, 28), (-94, 28), (-94, 33.6), (-100, 34)]))).difference(W_OF_DIVIDE)),
], .02, clip=B(-125, 24, -56, 53))

# ---------- Canada ----------
NU, NT = A('CAN', 'Nunavut'), A('CAN', 'Northwest Territories')
north = polys(NU) + polys(NT)
main = [p for p in north if p.area == max(q.area for q in polys(NU)) and False] or [p for p in polys(U(NU, NT, A('CAN', 'Manitoba'))) if p.intersects(B(-100, 60, -98, 62))]
MAIN_N = main[0].buffer(.02)
ISLANDS = U(*[p for p in north if not MAIN_N.contains(p.representative_point()) and p.centroid.y > 66.2])
SOUTH_ISL = U(*[p for p in north if not MAIN_N.contains(p.representative_point()) and p.centroid.y <= 66.2])
HUDSON_W = [(-116.0, 48.5), (-116.5, 50.4), (-118.2, 51.4), (-118.5, 52.2), (-116.6, 53.0), (-115.6, 53.9), (-113.5, 54.4), (-111.8, 54.7), (-110.0, 54.8), (-109.2, 55.8), (-108.6, 56.6), (-107.0, 57.0), (-105.0, 57.6),
            (-103.5, 58.4), (-103.4, 59.5), (-104.5, 60.8), (-106.5, 62.5), (-107.3, 63.8), (-104.0, 65.4), (-98.0, 66.6), (-92.5, 67.3), (-88.5, 67.9), (-85.5, 69.0), (-84, 70)]
RUPERT_BOX = P(*(HUDSON_W + [(-60, 70), (-60, 47), (-95, 47)]))
MARITIME = [('Nova Scotia', '', 'One of the four founding provinces', A('CAN', 'Nova Scotia')), ('New Brunswick', '', 'One of the four founding provinces', A('CAN', 'New Brunswick'))]
CAN_ALL = C('CAN')
layer('canada1867', [
    ('Ontario', 'canada west;upper canada', 'Until 1867 it was Canada West; it stopped at the height of land above Lake Superior', ON_SOUTH),
    ('Quebec', 'canada east;lower canada', 'Until 1867 it was Canada East; it stopped where rivers start flowing to Hudson Bay', QC_SOUTH)] + MARITIME + [
    ('Prince Edward Island', 'pei', 'A separate British colony until 1873', A('CAN', 'Prince Edward Island')),
    ('Newfoundland', 'colony of newfoundland;newfoundland and labrador', 'A separate British colony; it joined Canada in 1949', NL),
    ('British Columbia', 'bc;colony of british columbia', 'A separate British colony until 1871', A('CAN', 'British Columbia')),
    ('British Arctic Territories', 'arctic islands;british arctic;arctic archipelago', 'Britain handed the Arctic islands to Canada in 1880', ISLANDS),
    ('Rupert’s Land', 'ruperts land;hudsons bay company;hudson bay company', 'Everything draining into Hudson Bay, owned by the Hudson’s Bay Company until 1870', U(CAN_ALL.intersection(RUPERT_BOX), SOUTH_ISL)),
    ('North-Western Territory', 'northwestern territory;north west territory;northwest territory;northwest territories', 'The land beyond Rupert’s Land, also run by the Hudson’s Bay Company until 1870', CAN_ALL),
], .03)

ALBANY = [(-95.2, 49.3), (-95.2, 50.3), (-93.0, 50.45), (-91.4, 51.0), (-90.0, 51.15), (-88.0, 51.4), (-86.5, 51.4), (-85.0, 51.5), (-83.5, 51.9), (-82.3, 52.3), (-81.5, 52.3)]
ON98 = ON.intersection(P(*(ALBANY + [(-79, 51.5), (-73, 47), (-73, 41), (-95.2, 41)])))
QC98 = QC.intersection(P((-80, 52.25), (-77.5, 52.25), (-74, 52.6), (-70, 52.9), (-67, 52.95), (-64, 52.6), (-62, 52.1), (-56, 52), (-56, 44), (-80, 44)))
AB, SK, MB = A('CAN', 'Alberta'), A('CAN', 'Saskatchewan'), A('CAN', 'Manitoba')
PRAIRIE = U(AB, SK, MB)
FRANKLIN = U(ISLANDS, NU.intersection(P((-96.5, 69.0), (-92.0, 68.9), (-90, 69.5), (-90, 74), (-97, 74))), NU.intersection(P((-87.5, 67.2), (-86, 66.2), (-80, 66.2), (-80, 71), (-87.5, 71))))
layer('canada1898', [
    ('Ontario', '', 'It stopped at the Albany River until 1912', ON98),
    ('Quebec', '', 'It grew north to the Eastmain River in 1898', QC98)] + [(n, a, 'Province since 1867', g) for n, a, _, g in MARITIME] + [
    ('Prince Edward Island', 'pei', 'Province since 1873', A('CAN', 'Prince Edward Island')),
    ('Newfoundland', 'colony of newfoundland;newfoundland and labrador', 'Still a separate British colony', NL),
    ('British Columbia', 'bc', 'Province since 1871', A('CAN', 'British Columbia')),
    ('Yukon', 'yukon territory', 'Split off in 1898, at the height of the Klondike gold rush', A('CAN', 'Yukon')),
    ('Manitoba', '', 'The “postage stamp province”, enlarged in 1881 but still only its southern part', MB.intersection(B(-102.5, 48.9, -94, 52.83))),
    ('Alberta', 'district of alberta', 'A district of the North-West Territories: southern Alberta', AB.intersection(B(-121, 48.9, -111.4, 55))),
    ('Assiniboia', 'district of assiniboia', 'A district of the North-West Territories: southern Saskatchewan', PRAIRIE.intersection(B(-111.4, 48.9, -101, 51.95))),
    ('Saskatchewan', 'district of saskatchewan', 'A district of the North-West Territories: central Saskatchewan, reaching Lake Winnipeg', PRAIRIE.intersection(B(-111.4, 51.95, -98.4, 55))),
    ('Athabasca', 'district of athabasca;athabaska', 'A district of the North-West Territories: northern Alberta and Saskatchewan', PRAIRIE.intersection(B(-121, 55, -100, 60.05))),
    ('Franklin', 'district of franklin', 'A district of the North-West Territories: the Arctic islands', FRANKLIN),
    ('Mackenzie', 'district of mackenzie', 'A district of the North-West Territories: today’s NWT and western Nunavut', U(NT, NU).intersection(B(-137, 59.9, -100, 71))),
    ('Ungava', 'district of ungava', 'A district of the North-West Territories: northern Quebec', QC),
    ('Keewatin', 'district of keewatin', 'A district around Hudson Bay: northern Manitoba, north-west Ontario and eastern Nunavut', U(NU, MB, ON)),
], .03)

# ---------- Americas ----------
AM = B(-180, -57, -30, 84)
NM_SPAIN_US = U(CESSION, GADSDEN, TEXAS_CLAIM.intersection(L48)).difference(L48.intersection(P((-103, 36.5), (-108, 42.1), (-100, 42.1), (-100, 36.5))).difference(P(*(UPPER_RIO + [(-108, 37.8), (-108, 31)]))))
LOUISIANA_T = L48.difference(U(EAST, MN_EAST, FLORIDA, CESSION, GADSDEN, OREGON, RED_BASIN, S('Texas'), S('New Mexico')))
PATAGONIA = A('ARG', 'Chubut|Santa Cruz|Tierra del Fuego|Río Negro|Neuquén')
CHILE_N = A('CHL', 'Arica y Parinacota|Tarapacá')
CHILE_S = A('CHL', 'Aisén del General Carlos Ibáñez del Campo|Magallanes y Antártica Chilena')
CHILE = C('CHL').difference(U(CHILE_N, CHILE_S, A('CHL', 'Antofagasta')))
SPAIN_S = U(CESSION, GADSDEN, S('Texas'), S('New Mexico'))
layer('americas1783', [
    ('United States', 'usa;united states of america;us', 'Its first borders ended at the Mississippi River', U(EAST, MN_EAST).difference(FLORIDA)),
    ('Spanish Florida', 'florida;east florida;west florida', 'Back in Spanish hands after 20 years as British colonies', FLORIDA),
    ('Spanish Louisiana', 'louisiana', 'From New Orleans to the Rockies; sold to the US in 1803 after passing back to France', LOUISIANA_T),
    ('Captaincy General of Guatemala', 'guatemala;kingdom of guatemala', 'Central America from Chiapas to Costa Rica', U(C('GTM SLV HND NIC CRI'), A('MEX', 'Chiapas'))),
    ('Viceroyalty of New Spain', 'new spain;mexico', 'Mexico and the south-western United States', U(C('MEX'), SPAIN_S)),
    ('Captaincy General of Cuba', 'cuba', 'Cuba', C('CUB')),
    ('Saint-Domingue', 'st domingue;haiti;saint domingue', 'Haiti, France’s richest colony', C('HTI')),
    ('Santo Domingo', 'captaincy general of santo domingo;dominican republic', 'The Dominican Republic, under Spain', C('DOM')),
    ('Puerto Rico', '', 'Puerto Rico, under Spain', C('PRI')),
    ('Jamaica', 'british jamaica', 'Jamaica, under Britain', C('JAM')),
    ('Captaincy General of Venezuela', 'venezuela', 'Venezuela', C('VEN')),
    ('Viceroyalty of New Granada', 'new granada', 'Colombia, Panama and Ecuador', C('COL PAN ECU')),
    ('Viceroyalty of Peru', 'peru', 'Peru', U(C('PER'), CHILE_N)),
    ('Captaincy General of Chile', 'chile', 'Chile', CHILE),
    ('Viceroyalty of the Río de la Plata', 'rio de la plata;la plata;river plate', 'Argentina, Uruguay, Paraguay and Bolivia', U(C('ARG').difference(PATAGONIA), C('URY PRY BOL'), A('CHL', 'Antofagasta'))),
    ('Portuguese Brazil', 'brazil;state of brazil;viceroyalty of brazil', 'Brazil', C('BRA')),
    ('Dutch Guiana', 'suriname;surinam;dutch guyana', 'Suriname and Guyana', C('SUR GUY')),
    ('French Guiana', '', 'French Guiana', A('FRA', 'Guyane française')),
    ('Province of Quebec', 'quebec;canada', 'Southern Quebec and Ontario, taken from France in 1763', U(ON_SOUTH, QC_SOUTH)),
    ('Nova Scotia', '', 'Nova Scotia and New Brunswick', NOVA),
    ('Newfoundland', '', 'Newfoundland and Labrador, under Britain', NL),
    ('Rupert’s Land', 'ruperts land;hudsons bay company', 'Everything draining into Hudson Bay, run by the Hudson’s Bay Company', U(CAN_ALL.intersection(RUPERT_BOX), SOUTH_ISL, RED_BASIN)),
], .05, clip=AM)
layer('americas1825', [
    ('United States', 'usa;united states of america;us', 'It reached the Rockies but not Texas or California', U(EAST, MN_EAST, FLORIDA, LOUISIANA_T, RED_BASIN)),
    ('Oregon Country', 'oregon', 'The US north-west and British Columbia, shared by the US and Britain', U(OREGON, A('CAN', 'British Columbia').intersection(P((-133, 54.7), (-125, 54.9), (-121.5, 54.6), (-119.8, 53.3), (-117, 52), (-113, 48.5), (-133, 48))))),
    ('Russian America', 'alaska;russian alaska', 'Alaska, sold to the US in 1867', S('Alaska')),
    ('Mexico', 'united mexican states;first mexican republic', 'Mexico plus Texas, California and the land between', U(C('MEX'), SPAIN_S)),
    ('Federal Republic of Central America', 'central america;united provinces of central america;central american federation', 'Guatemala, El Salvador, Honduras, Nicaragua and Costa Rica, until about 1840', C('GTM SLV HND NIC CRI')),
    ('British Honduras', 'belize', 'Belize', C('BLZ')),
    ('Gran Colombia', 'greater colombia;colombia', 'Colombia, Venezuela, Ecuador and Panama, until 1831', C('COL VEN ECU PAN')),
    ('Peru', '', 'Peru, free of Spain since 1824', U(C('PER'), CHILE_N)),
    ('Bolivia', '', 'Founded in 1825, named after Bolívar, with a coast it later lost to Chile', U(C('BOL'), A('CHL', 'Antofagasta'))),
    ('Chile', '', 'Chile', CHILE),
    ('United Provinces of the Río de la Plata', 'rio de la plata;argentina;united provinces;la plata', 'Argentina', C('ARG').difference(PATAGONIA)),
    ('Paraguay', '', 'Paraguay, closed to the world under Dr Francia', C('PRY')),
    ('Empire of Brazil', 'brazil', 'Brazil, plus Uruguay until 1828', C('BRA URY')),
    ('British Guiana', 'guyana;demerara', 'Guyana', C('GUY')),
    ('Dutch Guiana', 'suriname;surinam', 'Suriname', C('SUR')),
    ('French Guiana', '', 'French Guiana', A('FRA', 'Guyane française')),
    ('Haiti', 'republic of haiti', 'It ruled the whole island of Hispaniola from 1822 to 1844', C('HTI DOM')),
    ('Spanish Cuba', 'cuba', 'Cuba, still Spanish until 1898', C('CUB')),
    ('Spanish Puerto Rico', 'puerto rico', 'Puerto Rico, still Spanish until 1898', C('PRI')),
    ('Jamaica', 'british jamaica', 'Jamaica, under Britain', C('JAM')),
    ('Upper Canada', 'ontario', 'Southern Ontario', ON_SOUTH),
    ('Lower Canada', 'quebec', 'Southern Quebec', QC_SOUTH),
    ('Rupert’s Land', 'ruperts land;hudsons bay company', 'Everything draining into Hudson Bay, run by the Hudson’s Bay Company', U(CAN_ALL.intersection(RUPERT_BOX), SOUTH_ISL)),
], .05, clip=AM)

# ---------- Asia ----------
AS = B(18, -11.5, 180, 84)
IND = lambda names: A('IND', names)
AHOM = IND('Assam')
SOUTH_TIP = U(IND('Kerala'), IND('Tamil Nadu|Karnataka|Andhra Pradesh').intersection(P((74, 14), (76.5, 14), (77.6, 13), (79.0, 11.6), (80.5, 11.2), (80.5, 7.5), (76, 7.5))))
XINJIANG = A('CHN', 'Xinjiang')
W_MONG = A('MNG', 'Bayan-Ölgiy|Hovd|Uvs')
AMUR = A('RUS', "Amur|Yevrey|Primor'ye").union(A('RUS', 'Khabarovsk').intersection(B(130, 42, 142, 53.5)))
W_AFG = A('AFG', 'Hirat|Farah|Nimroz|Hilmand|Kandahar|Badghis|Ghor|Uruzgan')
N_AFG = A('AFG', 'Balkh|Jawzjan|Faryab|Samangan|Kunduz|Baghlan|Takhar|Badakhshan|Sari Pul')
MEKONG = C('VNM').intersection(B(103, 8, 107.5, 11.6))
AINU = U(A('JPN', 'Hokkaidō'), A('RUS', 'Sakhalin'))
ACEH = A('IDN', 'Aceh|Sumatera Utara')
layer('asia1700', [
    ('Mughal Empire', 'mughal;mughals;mogul empire;moghul', 'Most of India, Pakistan, Bangladesh and eastern Afghanistan, near its peak under Aurangzeb', U(C('IND PAK BGD KAS'), C('AFG').difference(U(W_AFG, N_AFG))).difference(U(AHOM, SOUTH_TIP, IND('Ladakh|Sikkim|Arunachal Pradesh|Nagaland|Manipur|Mizoram|Tripura|Meghalaya|Andaman and Nicobar|Lakshadweep')))),
    ('Ahom Kingdom', 'ahom;assam', 'Assam, in north-east India, which kept the Mughals out', AHOM),
    ('Safavid Empire', 'safavid;safavids;persia;safavid persia;iran', 'Iran, Azerbaijan, Armenia and western Afghanistan', U(C('IRN AZE ARM'), W_AFG)),
    ('Ottoman Empire', 'ottoman;ottomans;turkey', 'Turkey, Syria, Iraq, the Holy Land and the Red Sea coast of Arabia', U(C('TUR SYR LBN ISR PSX JOR IRQ CYP CYN'), A('SAU', 'Tabuk|Al Madinah|Makkah|Al Bahah'))),
    ('Zaydi Yemen', 'yemen;qasimid state;qasimid;zaidi imamate', 'Yemen, under the Qasimid imams', C('YEM').intersection(B(42, 12, 47.5, 18))),
    ('Omani Empire', 'oman;yaruba oman', 'Oman, which had just thrown the Portuguese out of Mombasa', C('OMN')),
    ('Khanate of Khiva', 'khiva;khiva khanate;khwarazm', 'Western Uzbekistan and northern Turkmenistan', U(A('UZB', 'Karakalpakstan|Khorezm'), A('TKM', 'Tashauz|Balkan'))),
    ('Khanate of Bukhara', 'bukhara;bokhara;bukhara khanate', 'Uzbekistan, Tajikistan and northern Afghanistan', U(C('UZB TJK'), N_AFG, A('TKM', 'Chardzhou'))),
    ('Kazakh Khanate', 'kazakh;kazakhs;qazaq khanate;kazakhstan', 'Most of Kazakhstan', C('KAZ KAB').intersection(P((49, 47), (52, 50), (62, 51.5), (76, 52.5), (77, 49), (75, 42), (60, 40), (49, 41)))),
    ('Dzungar Khanate', 'dzungar;dzungaria;zunghar;zunghar khanate', 'Xinjiang and western Mongolia, the Qing’s great rival', U(XINJIANG, W_MONG, A('KGZ', 'Ysyk-Köl|Naryn'), C('KAZ').intersection(B(77, 42, 88, 49)))),
    ('Tibet', 'ganden phodrang', 'Tibet under the Dalai Lamas', U(A('CHN', 'Xizang'), IND('Ladakh').difference(IND('Ladakh')))),
    ('Joseon', 'korea;joseon korea;choson;joseon dynasty', 'North and South Korea', C('PRK KOR')),
    ('Ainu lands', 'ainu;ezo;ezochi', 'Hokkaido and Sakhalin, home of the Ainu people', AINU),
    ('Tokugawa Japan', 'japan;tokugawa shogunate;tokugawa', 'Japan without Hokkaido, closed to most foreigners', C('JPN')),
    ('Qing Empire', 'qing;qing china;china;manchu empire;qing dynasty', 'China, most of Mongolia and Russia’s Amur region', U(C('CHN TWN'), C('MNG'), AMUR)),
    ('Arakan', 'mrauk u;kingdom of mrauk u;rakhine', 'Rakhine state, on the coast of Myanmar', A('MMR', 'Rakhine')),
    ('Toungoo Burma', 'burma;toungoo;taungoo;toungoo empire;myanmar', 'Most of Myanmar', C('MMR').difference(A('MMR', 'Tanintharyi'))),
    ('Ayutthaya Kingdom', 'ayutthaya;siam;thailand', 'Thailand, whose capital Burma sacked in 1767', U(C('THA'), A('MMR', 'Tanintharyi'))),
    ('Lan Xang', 'laos;lane xang', 'Laos, which split in three in 1707', C('LAO')),
    ('Kingdom of Cambodia', 'cambodia', 'Cambodia and the Mekong delta', U(C('KHM'), MEKONG)),
    ('Đại Việt', 'dai viet;vietnam;annam', 'Vietnam without the Mekong delta, split between two rival families', C('VNM')),
    ('Johor Sultanate', 'johor;johor riau', 'Malaysia’s peninsula and the islands off Singapore', U(A('MYS', 'Perlis|Kedah|Kelantan|Perak|Pulau Pinang|Selangor|Negeri Sembilan|Johor|Pahang|Terengganu|Melaka'), C('SGP'), A('IDN', 'Kepulauan Riau'))),
    ('Aceh Sultanate', 'aceh;acheh;atjeh', 'The northern tip of Sumatra, Indonesia', ACEH),
    ('Sultanate of Brunei', 'brunei', 'Brunei, Sarawak and Sabah', U(C('BRN'), A('MYS', 'Sarawak|Sabah|Labuan'))),
    ('Spanish Philippines', 'philippines;spanish east indies', 'The Philippines without most of Mindanao', C('PHL').difference(P((121.5, 5), (121.5, 7.8), (123, 8), (125, 8.2), (126.8, 7.5), (126.8, 5)))),
    ('Mataram Sultanate', 'mataram;java', 'Central and eastern Java, Indonesia', A('IDN', 'Jawa Timur|Jawa Tengah|Yogyakarta')),
    ('Bhutan', '', 'Bhutan', C('BTN')),
    ('Malla Kingdoms', 'nepal;malla', 'Nepal, before the Gurkhas united it', C('NPL')),
    ('Kingdom of Kandy', 'kandy', 'The interior of Sri Lanka', C('LKA').intersection(P((80.3, 6.6), (81.4, 6.6), (81.6, 7.8), (81.1, 8.7), (80.3, 8.6), (80.2, 7.5)))),
    ('Dutch Ceylon', 'ceylon;sri lanka', 'The coast of Sri Lanka', C('LKA')),
    ('Tsardom of Russia', 'russia;muscovy;tsardom of muscovy;russian tsardom', 'Russia, which had reached the Pacific in 1639', U(C('RUS'), C('KAZ'))),
], .05, clip=AS)
S_YEMEN = C('YEM')
layer('asia1914', [
    ('Ottoman Empire', 'ottoman;ottomans;turkey', 'Turkey, Syria, Iraq, the Holy Land, Hejaz and Yemen', OTTOMAN14),
    ('Kuwait', '', 'Kuwait, under British protection', C('KWT')),
    ('Jabal Shammar', 'hail;ha il;emirate of hail;rashidi emirate', 'Northern Saudi Arabia, the Rashidi rivals of the Saudis', A('SAU', "Ha'il|Al Jawf|Al Hudud ash Shamaliyah")),
    ('Emirate of Nejd', 'nejd;nejd and hasa;najd;saudi arabia', 'Central and eastern Saudi Arabia, seat of the House of Saud', C('SAU')),
    ('Aden Protectorate', 'aden;south yemen', 'Southern Yemen, under Britain', S_YEMEN),
    ('Muscat and Oman', 'oman;muscat', 'Oman', C('OMN')),
    ('Trucial States', 'trucial oman;trucial coast', 'The United Arab Emirates', C('ARE')),
    ('Persia', 'iran;qajar iran;qajar persia', 'Iran', C('IRN')),
    ('Emirate of Afghanistan', 'afghanistan', 'Afghanistan', C('AFG')),
    ('British Raj', 'british india;india;indian empire;raj', 'India, Pakistan, Bangladesh and Myanmar', C('IND PAK BGD MMR KAS')),
    ('Ceylon', 'british ceylon', 'Sri Lanka', C('LKA')),
    ('Nepal', '', 'Nepal', C('NPL')),
    ('Bhutan', '', 'Bhutan', C('BTN')),
    ('Tibet', '', 'Tibet declared independence in 1913, though China never accepted it', A('CHN', 'Xizang')),
    ('Outer Mongolia', 'mongolia;bogd khanate', 'Mongolia, which broke from China in 1911', C('MNG')),
    ('Empire of Japan', 'japan;japanese empire', 'Japan, Korea, Taiwan and southern Sakhalin', U(C('JPN PRK KOR TWN'), A('RUS', 'Sakhalin').intersection(B(141, 43, 157, 50)))),
    ('Republic of China', 'china', 'China, a republic since 1912', C('CHN HKG MAC')),
    ('Siam', 'thailand;kingdom of siam', 'Thailand, never colonised', C('THA')),
    ('French Indochina', 'indochina;french indo china', 'Vietnam, Laos and Cambodia', C('VNM LAO KHM')),
    ('British North Borneo', 'north borneo;sabah', 'Sabah, in Malaysia', A('MYS', 'Sabah|Labuan')),
    ('Brunei', '', 'Brunei, under British protection', C('BRN')),
    ('Kingdom of Sarawak', 'sarawak', 'Sarawak, Malaysia, ruled by the “White Rajahs” of the Brooke family', A('MYS', 'Sarawak')),
    ('British Malaya', 'malaya;straits settlements;federated malay states', 'Peninsular Malaysia and Singapore', C('MYS SGP')),
    ('Portuguese Timor', 'east timor;timor', 'Timor-Leste', C('TLS')),
    ('Dutch East Indies', 'netherlands east indies;netherlands indies;indonesia', 'Indonesia', C('IDN')),
    ('Philippines', 'american philippines;insular government of the philippine islands', 'The Philippines, taken by the US from Spain in 1898', C('PHL')),
    ('Russian Empire', 'russia', 'Russia and all of Central Asia', RUSSIA14),
], .05, clip=AS)

# ---------- Oceania (longitudes stay as they are; the app's projection is centred on the Pacific) ----------
PNG_N = A('PNG', 'Sandaun|East Sepik|Madang|Morobe|North Solomons|West New Britain|East New Britain|New Ireland|Manus|Enga|Western Highlands|Eastern Highlands|Chimbu')
MARIANAS = C('MNP')
NG_W = A('IDN', 'Papua|Papua Barat')
SOL_IS = C('SLB')
KIR_GILBERT = U(*[p for p in polys(C('KIR')) if p.centroid.x > 160 or p.centroid.x < -168])
isles = [('Tonga', 'kingdom of tonga', 'Tonga, never fully colonised', C('TON')), ('Guam', '', 'Guam, taken by the US from Spain in 1898', C('GUM'))]
AU = lambda n: A('AUS', n)
layer('oceania1900', [
    ('Western Australia', 'wa', 'The last colony to agree to join Australia', AU('Western Australia')),
    ('South Australia', 'sa', 'It also ran the Northern Territory until 1911', AU('South Australia|Northern Territory')),
    ('Queensland', 'qld', 'Split from New South Wales in 1859', AU('Queensland')),
    ('New South Wales', 'nsw', 'Britain’s first colony in Australia, 1788', AU('New South Wales|Australian Capital Territory|Jervis Bay Territory')),
    ('Victoria', 'vic', 'Split from New South Wales in 1851, just before the gold rush', AU('Victoria')),
    ('Tasmania', 'van diemens land;tas', 'Called Van Diemen’s Land until 1856', AU('Tasmania')),
    ('Colony of New Zealand', 'new zealand;nz', 'It chose not to join Australia in 1901', C('NZL')),
    ('German New Guinea', 'kaiser wilhelmsland;kaiser wilhelms land', 'Northern Papua New Guinea, plus the Marianas, Carolines and Palau bought from Spain in 1899', U(PNG_N, MARIANAS, C('FSM PLW'))),
    ('British New Guinea', 'papua;territory of papua', 'Southern Papua New Guinea', C('PNG')),
    ('Dutch New Guinea', 'netherlands new guinea;west papua;west new guinea', 'Western New Guinea, now in Indonesia', NG_W),
    ('German Marshall Islands', 'marshall islands', 'The Marshall Islands', C('MHL')),
    ('British Solomon Islands', 'solomon islands', 'Solomon Islands', SOL_IS),
    ('New Hebrides', '', 'Vanuatu, watched over by a joint British and French naval commission', C('VUT')),
    ('French New Caledonia', 'new caledonia', 'New Caledonia, then a prison colony', C('NCL')),
    ('Colony of Fiji', 'fiji', 'Fiji, under Britain since 1874', C('FJI')),
    ('Gilbert and Ellice Islands', 'gilbert islands;ellice islands;gilbert and ellice', 'Kiribati and Tuvalu', U(KIR_GILBERT, C('TUV'))),
    ('German Samoa', 'western samoa;samoa', 'Samoa, split between Germany and the US in 1899', C('WSM')),
    ('American Samoa', '', 'American Samoa, split from the rest in 1899', C('ASM')),
    ('Cook Islands', '', 'A British protectorate, passed to New Zealand in 1901', C('COK')),
    ('French Oceania', 'french polynesia;tahiti;french settlements in oceania', 'French Polynesia', C('PYF')),
    ('Territory of Hawaii', 'hawaii', 'Hawaii, a US territory from 1900', S('Hawaii')),
] + isles, .02, scatter=True)
layer('oceania1950', [
    ('Territory of Papua and New Guinea', 'papua and new guinea;papua new guinea;png', 'Papua New Guinea, run by Australia until 1975', C('PNG')),
    ('Netherlands New Guinea', 'dutch new guinea;west papua;west new guinea', 'Western New Guinea; Indonesia took over in 1963', NG_W),
    ('Trust Territory of the Pacific Islands', 'trust territory;ttpi;pacific trust territory', 'Palau, Micronesia, the Marshalls and the Northern Marianas, run by the US', C('MHL FSM PLW MNP')),
    ('Trust Territory of Nauru', 'nauru', 'Nauru, mined for phosphate', C('NRU')),
    ('British Solomon Islands', 'solomon islands', 'Solomon Islands, independent in 1978', SOL_IS),
    ('New Hebrides', '', 'Vanuatu, ruled jointly by Britain and France until 1980', C('VUT')),
    ('French New Caledonia', 'new caledonia', 'New Caledonia', C('NCL')),
    ('Colony of Fiji', 'fiji', 'Fiji, independent in 1970', C('FJI')),
    ('Gilbert and Ellice Islands', 'gilbert islands;ellice islands;gilbert and ellice', 'Kiribati and Tuvalu, which split in the 1970s', U(KIR_GILBERT, C('TUV'))),
    ('Western Samoa', 'samoa', 'Samoa, run by New Zealand until 1962', C('WSM')),
    ('American Samoa', '', 'American Samoa', C('ASM')),
    ('Cook Islands', '', 'The Cook Islands, run by New Zealand', C('COK')),
    ('French Oceania', 'french polynesia;tahiti;french settlements in oceania', 'Renamed French Polynesia in 1957', C('PYF')),
    ('Territory of Hawaii', 'hawaii', 'Hawaii, a US state from 1959', S('Hawaii')),
    ('Portuguese Timor', 'east timor;timor', 'Timor-Leste', C('TLS')),
    ('Australia', 'commonwealth of australia', 'Australia, united since 1901', C('AUS')),
    ('New Zealand', 'nz;dominion of new zealand', 'New Zealand', C('NZL')),
    ('Tonga', 'kingdom of tonga', 'Tonga, a protected state until 1970', C('TON')), ('Guam', '', 'Guam, a US territory', C('GUM')),
], .02, scatter=True)

# ---------- events ----------
def words(s):
    s = unicodedata.normalize('NFKD', s.lower().replace('’', '').replace("'", ''))
    return ' ' + ' '.join(re.sub('[^a-z0-9]+', ' ', ''.join(c for c in s if not unicodedata.combining(c))).split()) + ' '


# an accepted answer that the clue itself mentions would be too easy, so it is dropped
events, place = {}, None
with open(os.path.join(ROOT, 'history_events.txt'), encoding='utf-8') as f:
    for line in f:
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        if line.startswith('['):
            place = events.setdefault(line.strip('[]'), [])
            continue
        name, when, lat, lon, alias, clue = [x.strip() for x in line.split('|')]
        place.append({'name': name, 'when': when, 'pt': [float(lon), float(lat)], 'aliases': [a.strip() for a in alias.split(';') if a.strip() and words(a) not in words(clue)], 'clue': clue})
save('events', events)
print('events:', ', '.join(f'{k} {len(v)}' for k, v in events.items()))
