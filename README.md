# Atlas

Geography map quizzes in one page, plus a hidden daily game.

| Group | Quizzes |
|---|---|
| Countries | World, Americas, Europe, Asia, Africa, Oceania, Neighbours, Flags |
| Subdivisions | US states, Canada, Mexico, Brazil, India, Russia, China, Japan, Germany, Australia |
| Capitals & cities | World capitals, capitals by continent, Capital → country, US state capitals, Biggest cities |
| Physical | Rivers, Mountain ranges, Seas & oceans, Lakes, Deserts, Biomes |
| Historical | Pick Africa, Americas, Asia, Europe, Oceania, Canada or USA, then: Key events, plus two or three old maps of that place |

Modes:
- **Type names**: a timed quiz where you type names and they fill in on the map.
- **Find on map**: the quiz names a place and you click it. Wrong clicks tell you what you clicked, and after 3 misses the answer is shown.
- **Guess shape**: you see one silhouette and get six guesses. Each wrong guess shows how far away it is, an arrow pointing towards the answer, and how close you are as a percentage (100% is the answer, 0% is the farthest pair of places in that quiz). A round is 10 random shapes, or pick All shapes. In the capitals quizzes you see the country or state and name its capital. Far-off islands such as Hawaii or French Guiana are left out of the silhouette. It isn't offered for Neighbours, Flags, Capital → country, Biggest cities or Biomes, and the Southern Ocean is skipped, because they have no single outline to guess.
- **Study**: every name shows when you hover or click. In Biomes, Study mode colours the whole biome map.

**Neighbours** picks a random country and asks you to name every country that borders it. Press "Next country" for a new one.

**Historical** has one more level than the other sections: choose a continent or country, then a quiz about its history.
- **Key events**: 29 to 36 dots, one per event. In Find on map you are given the event and its year and click where it happened. In Type names one dot lights up with a clue and you name the event.
- **Old maps**: the borders and names of the time, such as Africa in 1914, Europe in 1815, Asia in 1700 or Canada's districts in 1898. After each answer a card says what the place is today.

The old borders are put together from today's provinces. Maps from 1900 on follow the real borders closely; earlier ones are approximate, because many frontiers were never surveyed.

**My stats** (bar-chart button, top right) records every quiz you finish. It shows your plays, best, last and average score for each quiz, your day streak, total time, the places you miss most, and your recent plays. History is saved in the browser. Use **Export history** / **Import history** to back it up or move it, for example from the local file to the GitHub-hosted copy, which counts as a different site.

**Marathon** (gold button next to the section names) plays every quiz in a section back to back. Each quiz starts automatically. "Finish + next quiz" ends the current one and moves on, and at the end you get the section total, which is saved to My stats.

**Pin Drop** (compass button, or type `pin` anywhere) is the hidden level. It's a relief-map globe you drag to spin, pinch or scroll to zoom, and tap to drop a pin. Sharper map tiles load as you zoom in, and so do more roads, railways, built-up areas, cities, airports and ports. Nothing is named until you lock in a guess, because the names would give the answer away.
- **Daily five:** the same five landmarks, cities and natural wonders for everyone on a given day.
- **Random cities:** five cities from different countries, chosen from 806 (major cities plus all capitals). You can filter by capitals only or by continent.

Scoring follows the rules MapTap publishes in its [FAQ](https://maptap.gg/faq.html), and a perfect game is 1,000:
- Each round is worth 0 to 100: `100 × e^(−3.5 × km ÷ 16,250)`, with full marks within 22 km and nothing from 16,250 km.
- **Daily five:** rounds count ×1, ×1, ×2, ×3, ×3. The right country lifts a low score onto a floor of 25, the right continent onto 10, and neither lifts a score above 80.
- **Random cities:** distance only, at least 1 point a round, average × 10.

Daily games saved under the old 5,000-point scoring are rescored from their distances. Old random games keep their old total and don't count towards the best score.

**Fix requests** (pencil button, top right) is a list of things to fix, written while you play. Each request can note the quiz, mode and question you were on, and the quiz clock waits while you write. The list is saved in that browser only, so send it from the device you wrote it on. **Send** opens one GitHub issue with every request filled in, and you press Create there (you need to be signed in to GitHub). The requests stay in the list until you confirm they were posted. A very long list is sent in several batches. **Copy as text** copies the list instead, for pasting anywhere. Issues on this repository are public.

## Run it locally
Open `docs/index.html` in Chrome. You don't need a server or an internet connection, because the maps, flags and libraries are bundled in `docs/`.

## Host on GitHub Pages
Live at https://christopherpin.github.io/ATLAS/. Pages serves `main` from the repo root, and the root `index.html` redirects to the app in `docs/`. (Setting Pages to `main` / `/docs` also works and skips the redirect.)

## Rebuild the data
The raw downloads live in `sources/`, which git ignores (about 1.4 GB, and one file is over GitHub's 100 MB limit). On a fresh clone, fetch them first with Python's standard library alone:

    python -I fetch_sources.py

Then rebuild `docs/data/*.js` and `docs/flags/`:

    uv run --no-project --with topojson --with shapely --with pyshp python -I -X utf8 build_data.py "<this folder>"

The globe tiles in `docs/data/earth/` have their own script:

    uv run --no-project --with pillow python -I -X utf8 build_globe.py "<this folder>"

So do the borders, roads, railways, cities, airports and ports drawn over them (`docs/data/net/`):

    uv run --no-project --with shapely --with numpy --with mapbox_earcut python -I -X utf8 build_network.py "<this folder>"

The Historical section has its own script and event list (`history_events.txt`):

    uv run --no-project --with topojson --with shapely python -I -X utf8 build_history.py "<this folder>"

## Sources
- Natural Earth (public domain): countries, admin-1 for India, Canada, Mexico, Brazil, Australia, Germany and Japan, populated places, rivers, lakes, mountain ranges, deserts, seas, and the provinces that the Historical maps are assembled from
- Natural Earth II raster with shaded relief, water and drainages, 1:10m (public domain): the Pin Drop globe
- Natural Earth 1:10m vectors (public domain): the globe's borders, roads, railways, built-up areas, cities, airports and ports
- world-atlas / us-atlas (Natural Earth / US Census)
- geoBoundaries (CC BY): Russia 2017, China 2019
- RESOLVE Ecoregions 2017 (CC BY 4.0): biomes, dissolved and simplified
- mledoze/countries (ODbL): names, regions, capitals, borders
- flag-icons (MIT): flags
