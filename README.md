# SRM Simulator (Open City)

Play in the browser: open-world driving & walking around SRM Kattankulathur (real OpenStreetMap data) and a fictional city, with 11 Indian cars.

A 5 km × 5 km open-world city built in **Blender 5.2** and played in your web browser.

## Play
Double-click **`Play Game.command`** (it starts a local server and opens the game in your browser).
The first time, macOS may ask you to confirm: right-click the file → Open.

| Key | Action |
|---|---|
| W A S D / arrows | Walk / drive |
| Shift | Run (on foot) · boost (driving) |
| Space | Jump · handbrake |
| Mouse / scroll | Look around / zoom |
| E | Get in / out of a parked car |
| M | City map — click anywhere to travel there |
| N, [ ] | Toggle day/night, scrub time of day |
| Q | Graphics quality (Low / Medium / High) |

## Maps
Pick one on the start screen:
- **SRM Kattankulathur (real)** — 5 × 5 km around SRM Institute of Science and Technology, built from
  OpenStreetMap: GST Road, the railway, Potheri / Kattankulathur / Guduvancheri, the lakes, SRM campus blocks,
  Tech Park, Abode Valley, Zoho, SRM Medical College. Real roads + mapped buildings are placed exactly; unmapped
  residential lanes are filled with typical houses. Traffic keeps left. Map data © OpenStreetMap contributors (ODbL).
  Rebuild: `$B -b --factory-startup --python blender_scripts/textures_srm.py -- web/assets/tex` then
  `$B -b --factory-startup --python blender_scripts/osm_world.py -- ~/Documents/Game` (raw data in source_assets/osm/srm.json).
- **Open City (fictional)** — the original procedural metropolis.

## What's in the world
- 41 × 41 street grid (avenues and streets with lane markings, crosswalks, curbs, sidewalks)
- Downtown skyscrapers, midtown brick/plaster blocks with storefronts, suburbs with gabled houses, an industrial zone, Central Park with a lake, pocket parks
- ~13,600 buildings, ~44,000 trees, ~19,000 street lamps, ~2,300 traffic signals, ~22,000 parked cars
- AI traffic that follows lanes, turns, queues and obeys the signals
- Day/night cycle (1 game hour = 1 real minute) with lit windows and street lights
- Realistic rigged character (MPFB/MakeHuman, CC0 assets) with idle / walk / run / jump animations

## Folder layout
- `blender/` — editable Blender scenes: `city.blend`, `character.blend`, `props.blend`
- `blender_scripts/` — the generators (re-run to rebuild everything)
- `web/` — the game (three.js), assets in `web/assets/`
- `source_assets/mh_assets/` — CC0 MakeHuman skins, clothes, hair used for the character

## Cars
All cars are Indian models built in Blender from real specs: one file per car in `blender_scripts/cars/`
(listed in `cars/__init__.py`). `build_cars.py` builds a detailed version + a light LOD of each and exports
`web/assets/cars.glb`; the game picks up every model automatically (parked, traffic and drivable), using each car's
official colour palette. Editable scene: `blender/cars.blend`.

| Model | Spec source |
|---|---|
| Maruti Suzuki Alto 800 (2016–19 facelift) | 3430 × 1490 × 1475 mm, 2360 mm wheelbase, 145/80 R12 |
| Maruti Suzuki Swift (2018) | 3845 × 1735 × 1530, WB 2450, 185/65 R15 |
| Hyundai i20 (2020) | 3995 × 1775 × 1505, WB 2580, 195/55 R16 |
| Hyundai Santro (2018) | 3610 × 1645 × 1560, WB 2400, 165/70 R14 |
| Tata Nano GenX | 3164 × 1495 × 1652, WB 2230, 135/70 R12 |
| Volkswagen Polo | 3971 × 1682 × 1469, WB 2470, 185/60 R15 |
| Mahindra XUV500 | 4585 × 1890 × 1785, WB 2700, 235/65 R17 |
| Mahindra XUV700 | 4695 × 1890 × 1755, WB 2750, 235/60 R18 |
| Tata Safari (2021) | 4661 × 1894 × 1786, WB 2741, 235/60 R18 |
| Tata Sumo Gold | 4258 × 1700 × 1925, WB 2425, 215/75 R15 |
| Mahindra Thar (2020) | 3985 × 1820 × 1844, WB 2450, 255/65 R18 |

New cars: add a spec to `blender_scripts/cars/fleet.py` and its id to `cars/__init__.py`, then rebuild.

## Sound
Engine (5-speed, revs with speed), tyre screech (hard cornering / braking), crashes, footsteps (paving vs grass),
horns, city ambience — all synthesised in `web/js/audio.js`. Crash into a moving car and its driver honks and
swears at you (Indian-English / Hindi TTS clips in `web/assets/audio/`, made with the macOS voices Rishi, Aman, Lekha).

## Rebuild from Blender
```
B=~/Applications/Blender.app/Contents/MacOS/Blender
$B -b --factory-startup --python blender_scripts/textures.py -- web/assets/tex
$B -b --factory-startup --python blender_scripts/city.py -- ~/Documents/Game
$B -b --factory-startup --python blender_scripts/props.py -- ~/Documents/Game
$B -b --python blender_scripts/character.py -- ~/Documents/Game     # needs the MPFB extension (installed)
$B -b --factory-startup --python blender_scripts/build_cars.py -- ~/Documents/Game
```

## Multiplayer
Online play runs on Vercel Functions WebSockets (`api/mp.js`, ~8 updates/s per player).
Open the game, enter a **room code** on the start screen (or press **P** in game → Create new room → Copy invite link)
and share it. Everyone in the same room sees each other walking and driving; **E** next to a friend's car lets
you ride as a passenger, **H** honks. Optional for larger groups: add **Upstash Redis** from the Vercel
Marketplace to the project (it sets `REDIS_URL`/`KV_URL`) so players on different function instances still see
each other. Local test: `node dev/mp-dev.mjs` then open the game with `?mpserver=ws://127.0.0.1:8790`.

## Deploy (Vercel)
The game is a static site in `web/`. In Vercel: **Add New → Project → import this repo → Root Directory: `web`**,
Framework preset **Other**, leave build/install commands empty → Deploy. `web/vercel.json` sets caching headers.

## Credits
- Map data © OpenStreetMap contributors, ODbL (`source_assets/osm/srm.json`, `web/assets/srm/`).
- Character assets: MakeHuman system assets (CC0) via MPFB. Re-download for rebuilding:
  `http://files.makehumancommunity.org/asset_packs/makehuman_system_assets/makehuman_system_assets_cc0.zip` → unzip to `source_assets/mh_assets/`.
- three.js (MIT), Draco decoder (Apache-2.0).
