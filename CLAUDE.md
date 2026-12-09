# Atlas (geography quiz app)

A personal geography-learning tool: 33 map quizzes, Marathon mode, My stats, and the hidden Pin Drop game. Unrelated to the DIU BR-IC Rhino work.

## Where things are
- `docs/index.html`: the whole app (HTML, CSS and JS in one file). `docs/` is the site root.
- `docs/data/*.js`: map and quiz data. Each file sets `window.GEO[name]`, so the page works from file://. Built by `build_data.py`; don't hand-edit.
- `docs/lib/`: d3 and topojson-client, bundled. `docs/flags/`: flag-icons SVGs.
- `sources/`: raw downloads (git-ignored, about 200 MB), fetched by `fetch_sources.py`. `build_data.py` reads them.
- `README.md`: features, how to run, sources and licences.

## Working rules
- It must keep running offline from file:// in Chrome: no fetch(), no CDNs (Google Fonts is the one exception, with fallbacks).
- Repo: https://github.com/christopherpin/ATLAS (public, branch `main`). GitHub Pages, when turned on, serves `main` / `/docs`. Commit or push only when asked. `sources/` is never committed (it holds a 149 MB file, over GitHub's limit); re-download it with `python -I fetch_sources.py` (tested: a rebuild from fresh downloads matches the committed `docs/` byte for byte).
- Rebuild data with: `uv run --no-project --with topojson --with shapely --with pyshp python -I -X utf8 build_data.py "C:/Users/cmp/Documents/Atlas"`
- Test over a local server (`python -m http.server <port> --directory docs`), because the in-app browser can't run file:// pages. Clear `atlas:*` localStorage on the test origin afterwards.
- Personal metrics live in localStorage (`atlas:log`, `atlas:pin`, `atlas:pinlog`) and move with Export/Import on the My stats page.
- Pin Drop is an original tap-the-location game. The user asked for an exact MapTap copy (its interface, map art, scoring and real daily cities), and that was declined. Keep it original: genre features are fine, MapTap's own look, scoring and content are not.
- Quiz content is built from open data, not copied from JetPunk.
