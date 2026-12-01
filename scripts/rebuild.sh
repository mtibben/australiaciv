#!/bin/sh
set -eu

geo_cache=${ATLAS_GEO_CACHE:-/tmp/australia-civ-geography}
data_cache=${ATLAS_DATA_CACHE:-/tmp/australia-civ-data}

python scripts/build_world.py --cache "$geo_cache"
python scripts/build_transport.py --cache "$geo_cache"
python scripts/build_population.py --cache "$data_cache"
python scripts/build_places.py --cache "$data_cache"
python scripts/build_yields.py --cache "$data_cache"
python scripts/build_census.py --cache "$data_cache"
python scripts/build_game_world.py --cache "$geo_cache"
python scripts/build_game_places.py --cache "$data_cache"
python scripts/build_game_society.py --cache "$data_cache"
python scripts/build_tile_stats.py --cache "$data_cache"
python scripts/build_game_lenses.py
python scripts/build_advisors.py
