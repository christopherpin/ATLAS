"""Cut the Pin Drop globe texture into zoom-level tiles: docs/data/earth/<z>-<x>-<y>.js

Run:  uv run --no-project --with pillow python -I -X utf8 build_globe.py "<repo folder>"
Reads sources/NE2_HR_LC_SR_W_DR.tif (Natural Earth II, public domain, 21600 x 10800), fetched by fetch_sources.py.

Level z is an equirectangular map cut into (2 << z) x (1 << z) tiles of TILE px. Each tile image also carries a
GUTTER px border of its neighbours' pixels, so the GPU can blend across tile edges without seams.
Tiles are WebP data URIs that register on window.GEO, because WebGL refuses image files loaded from file://.
index.html (the globe code) hard-codes TILE, GUTTER and the number of levels: change them together.
"""
import base64, io, os, sys
from multiprocessing.pool import ThreadPool
from PIL import Image

Image.MAX_IMAGE_PIXELS = None
TILE, GUTTER, LEVELS, QUALITY = 675, 8, 5, 74
ROOT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else '.')
SRC = os.path.join(ROOT, 'sources', 'NE2_HR_LC_SR_W_DR.tif')
OUT = os.path.join(ROOT, 'docs', 'data', 'earth')


def level(z, full):
    f = 1 << (LEVELS - 1 - z)
    im = full.reduce(f) if f > 1 else full
    w, h = im.size
    assert (w, h) == (TILE * 2 << z, TILE << z), (z, w, h)
    # pad by GUTTER: wrap round the date line, repeat the edge row at the poles
    p = Image.new('RGB', (w + 2 * GUTTER, h + 2 * GUTTER))
    p.paste(im, (GUTTER, GUTTER))
    p.paste(im.crop((w - GUTTER, 0, w, h)), (0, GUTTER))
    p.paste(im.crop((0, 0, GUTTER, h)), (w + GUTTER, GUTTER))
    p.paste(p.crop((0, GUTTER, p.width, GUTTER + 1)).resize((p.width, GUTTER)), (0, 0))
    p.paste(p.crop((0, h + GUTTER - 1, p.width, h + GUTTER)).resize((p.width, GUTTER)), (0, h + GUTTER))
    return p


def tile(job):
    z, x, y = job
    b = io.BytesIO()
    X, Y, S = x * TILE, y * TILE, TILE + 2 * GUTTER
    MAPS[z].crop((X, Y, X + S, Y + S)).save(b, 'WEBP', quality=QUALITY, method=4)
    with open(os.path.join(OUT, f'{z}-{x}-{y}.js'), 'w', encoding='ascii', newline='\n') as f:
        f.write(f'(window.GEO=window.GEO||{{}})["earth/{z}-{x}-{y}"]="data:image/webp;base64,{base64.b64encode(b.getvalue()).decode()}";\n')
    return len(b.getvalue())


if __name__ == '__main__':
    os.makedirs(OUT, exist_ok=True)
    full = Image.open(SRC).convert('RGB')
    MAPS = [level(z, full) for z in range(LEVELS)]
    jobs = [(z, x, y) for z in range(LEVELS) for y in range(1 << z) for x in range(2 << z)]
    with ThreadPool() as pool:
        sizes = pool.map(tile, jobs, chunksize=4)
    for z in range(LEVELS):
        s = [n for n, j in zip(sizes, jobs) if j[0] == z]
        print(f'level {z}: {len(s)} tiles, {sum(s) / 1e6:.1f} MB')
