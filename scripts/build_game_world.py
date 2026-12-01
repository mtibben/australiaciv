#!/usr/bin/env python3
"""Build the native usaciv v2 world from Australian geography and measured sub-hex rasters.

Use the environment in scripts/geo-requirements.txt.
    python scripts/build_game_world.py --cache /tmp/australia-civ-geography
    python scripts/build_game_world.py --cache /tmp/australia-civ-geography --offline

The offline run checks cached remote inputs against the previously generated
world. Coordinate conversion follows the original usaciv odd-row hex contract.
"""
import argparse
import base64
from concurrent.futures import ThreadPoolExecutor
import io
import json
import math
from pathlib import Path
import sys
import tempfile

import numpy as np
from PIL import Image
import shapefile
import shapely
from shapely.affinity import translate
from shapely.geometry import Point, Polygon, box, shape
from shapely.ops import unary_union
from shapely.strtree import STRtree

sys.dont_write_bytecode = True
from build_world import (C, N, R, RHO_0, RADIUS, MAP_OFFSET_KM, RAW, TERRARIUM, OUTPUT, Downloads,
                         features, project, project_geometry)

RESULT = OUTPUT.parent / "game-data" / "world.json"
WIDTH_KM, ROW_KM = math.sqrt(3) * RADIUS, 1.5 * RADIUS
# Preserve the geographic extent of the national map as the lattice gets finer.
COLS = math.ceil(8668.91 / WIDTH_KM + 0.5)
ROWS = math.ceil(5928.0 / ROW_KM) + 1
OFFSET = MAP_OFFSET_KM
COUNT = COLS * ROWS
STATE_ORDER = ["NSW", "VIC", "QLD", "SA", "WA", "TAS", "NT", "ACT"]
BIOMES = ["none", "dunefield", "stony", "mulga", "savanna", "rainforest", "eucalypt", "mallee", "wheatbelt",
          "alpine", "wetland", "grassland", "woodland", "heath", "saltlake", "developed", "coastal", "suburban"]
COVER = [
    ("none", "Unclassified", None), ("rainforest", "Rainforest and vine thicket", "#52814d"),
    ("forest", "Eucalypt and closed forest", "#537944"), ("woodland", "Open woodland", "#889449"),
    ("scrub", "Scrub and heath", "#afa366"), ("grassland", "Native grassland", "#aeb45e"),
    ("pasture", "Improved pasture", "#b3bd66"), ("cropland", "Cropping and horticulture", "#c5b35b"),
    ("wetland", "Wetland", "#608e71"), ("urban", "Built land", "#989993"),
    ("barren", "Bare ground", "#c2a070"), ("ice", "Ice and snow", "#e8eef2")
]
PCT = {"forest": (1, 2, 3), "crop": (7,), "pasture": (6,), "grass": (5,), "shrub": (4,),
       "wetland": (8,), "developed": (9,)}
ADD_INPUTS = {
    "abs-aus-2021.zip": "https://www.abs.gov.au/statistics/standards/australian-statistical-geography-standard-asgs-edition-3/jul2021-jun2026/access-and-downloads/digital-boundary-files/AUS_2021_AUST_SHP_GDA2020.zip",
    "context-countries.zip": "https://naturalearth.s3.amazonaws.com/50m_cultural/ne_50m_admin_0_countries.zip",
    "game-rivers.zip": "https://naturalearth.s3.amazonaws.com/10m_physical/ne_10m_rivers_lake_centerlines.zip",
}
COVER_NOTES = ("Each hex samples NVIS 7.0 extant vegetation and ABARES catchment land use at 37 points. Land use "
               "identifies cropping, improved pasture, plantations and built areas. Vegetation identifies native "
               "forest, woodland, grass and scrub. Water, unclassified native cover and unclassified cleared ground "
               "are omitted from cover percentages. They describe sampled mapped classes, not canopy percentages.")


def mesh():
    row, col = np.divmod(np.arange(COUNT), COLS)
    cx = WIDTH_KM * (col + 0.5 * (row % 2)) - OFFSET[0]
    cy = ROW_KM * row - OFFSET[1]
    # Centre + three concentric rings in a triangular lattice. Its outer point
    # is at 0.9R; rotating by 30° aligns the sample hull to the pointy hex.
    step = RADIUS * 0.90 / 3
    ring = []
    for a in range(-3, 4):
        for b in range(-3, 4):
            if abs(a + b) <= 3:
                ring.append((step * math.sqrt(3) / 2 * a, step * (b + a / 2)))
    ring.sort(key=lambda p: math.hypot(*p))
    dx, dy = np.asarray(ring).T
    return cx, cy, cx[:, None] + dx, cy[:, None] + dy


def geographic(x, y):
    north = y + RHO_0
    rho = -np.hypot(x, north)
    return (132 + np.degrees(np.arctan2(x / rho, north / rho) / N),
            np.degrees(np.arcsin((C - (rho * N / R) ** 2) / (2 * N))))


def dem_samples(downloads, lon, lat, zoom):
    tile_count = 1 << zoom
    px = np.floor(((lon + 180) % 360) / 360 * (256 * tile_count)).astype(np.int32)
    py = np.floor((1 - np.arcsinh(np.tan(np.radians(lat))) / math.pi) * 128 * tile_count).astype(np.int32)
    keys = (py // 256) * tile_count + px // 256
    unique = np.unique(keys)

    def load(key):
        y, x = divmod(int(key), tile_count)
        path = downloads.get(f"dem-{zoom}-{x}-{y}.png", f"{TERRARIUM}/{zoom}/{x}/{y}.png")
        return np.asarray(Image.open(path).convert("RGB"), dtype=np.int32)

    result = np.empty(lon.shape, dtype=np.int16)
    with ThreadPoolExecutor(max_workers=6) as pool:
        for key, image in zip(unique, pool.map(load, unique)):
            group = keys == key
            pixels = image[py[group] % 256, px[group] % 256]
            result[group] = np.rint(pixels[:, 0] * 256 + pixels[:, 1] + pixels[:, 2] / 256 - 32768)
    return result


def australian_shoreline(path):
    """Project the ABS mainland and island rings in the atlas extent before simplifying in km."""
    with shapefile.Reader(str(path)) as reader:
        country = next(item for item in reader.iterShapeRecords() if item.record["AUS_CODE21"] == "AUS")
        rings = np.split(np.asarray(country.shape.points), country.shape.parts[1:])
    shore = []
    for ring in rings:
        lon, lat = ring[0]
        if not (112 <= lon <= 154 and -45 <= lat <= -9):
            continue
        polygon = project_geometry(Polygon(ring))
        if polygon.area < 0.1:
            continue
        simplified = polygon.simplify(0.12, preserve_topology=True)
        shore.append((polygon.area, shift_ring(simplified.exterior.coords)))
    return [ring for _, ring in sorted(shore, key=lambda item: -item[0])]


def context_countries(path, x, y):
    extent = box(-30, -30, (COLS + 1) * WIDTH_KM + 30, (ROWS + 1) * ROW_KM + 30)
    projected_view = translate(extent, -OFFSET[0], -OFFSET[1])
    # This Albers frame crosses the antimeridian in the south-east corner.
    windows = [(box(70, -60, 180, 12), 0), (box(-180, -60, -165, 12), 360)]
    polygons = []
    contexts = []
    with shapefile.Reader(str(path)) as reader:
        for item in reader.iterShapeRecords():
            if item.record["SOVEREIGNT"] == "Australia":
                continue
            bounds = box(*item.shape.bbox)
            for window, wrap in windows:
                if not window.intersects(bounds):
                    continue
                geometry = shape(item.shape.__geo_interface__).buffer(0).intersection(window)
                if geometry.is_empty:
                    continue
                projected = project_geometry(translate(geometry, xoff=wrap)).buffer(0).intersection(projected_view)
                if not projected.is_empty:
                    polygons.append(projected)
                    contexts.append({"name": item.record["NAME_EN"], "rings": [
                        shift_ring(poly.exterior.simplify(3.0).coords)
                        for poly in features(projected, "Polygon") if poly.area > 70]})
    land = unary_union(polygons)
    return shapely.intersects_xy(land, x, y), [c for c in contexts if c["rings"]]


def shift_ring(line):
    return [[round(x + OFFSET[0], 2), round(y + OFFSET[1], 2)] for x, y in line]


def river_lines(path, land):
    lines = []
    with shapefile.Reader(str(path)) as reader:
        for item in reader.iterShapeRecords(bbox=(112, -45, 154, -9)):
            if not item.shape.shapeType or item.record["scalerank"] > 8:
                continue
            projected = project_geometry(shape(item.shape.__geo_interface__)).intersection(land)
            for line in features(projected, "LineString"):
                if line.length >= 7:
                    pts = shift_ring(line.simplify(1.8).coords)
                    lines.append({"name": item.record["name_en"] or item.record["name"] or "Watercourse",
                                  "rank": item.record["scalerank"], "pts": [v for pair in pts for v in pair]})
    return lines


def cover_class(label):
    if label == "Rainforests and Vine Thickets":
        return 1
    if "Woodland" in label:
        if "Tropical Eucalypt" in label:
            return 3
        if "Sparse Mallee" in label:
            return 4
        return 3
    if "Forest" in label:
        return 2
    if "Shrubland" in label or "Heathland" in label:
        return 4
    if "Grassland" in label:
        return 5
    if "Mangrove" in label or "aquatic" in label:
        return 8
    if "Naturally bare" in label:
        return 10
    return 0


def land_cover(paths, lon, lat, land):
    veg_image = np.asarray(Image.open(paths["vegetation.png"]).convert("RGB"), dtype=np.int32)
    use_image = np.asarray(Image.open(paths["landuse.tif"]), dtype=np.int32)
    if veg_image.shape[:2] != (1200, 1400) or use_image.shape != (1200, 1400):
        raise ValueError("Australian raster export dimensions changed")

    u = np.clip(np.floor((lon - 112) * 1400 / 42).astype(int), 0, 1399)
    v = np.clip(np.floor((-9 - lat) * 1200 / 36).astype(int), 0, 1199)
    rgb = veg_image[v, u]
    colour_codes = rgb[:, :, 0] * 65536 + rgb[:, :, 1] * 256 + rgb[:, :, 2]
    classes = np.zeros(lon.shape, dtype=np.int8)
    for entry in json.loads(paths["symbols.json"].read_text())["layers"][0]["legend"]:
        swatch = Image.open(io.BytesIO(base64.b64decode(entry["imageData"]))).convert("RGB")
        red, green, blue = swatch.getpixel((swatch.width // 2, swatch.height // 2))
        classes[colour_codes == red * 65536 + green * 256 + blue] = cover_class(entry["label"])
    use_lookup = np.zeros(65536, dtype=np.int8)
    urban_residential = np.zeros(65536, dtype=bool)
    for row in json.loads(paths["landuse-attributes.json"].read_text())["features"]:
        a = row["attributes"]
        # In this ABARES compilation both 540 and 541 carry the 'Urban residential' map label.
        urban_residential[a["Value"]] = a["LUV8N"] in (540, 541)
        secondary = a["SECV8N"]
        if secondary in (32, 42):
            value = 6
        elif secondary in (33, 34, 35, 43, 44, 45, 51):
            value = 7
        elif secondary in (31, 41):
            value = 2
        elif secondary in (53, 55, 56, 57, 59) or a["LUV8N"] in (540, 541):
            value = 9
        elif secondary == 58:
            value = 10
        elif secondary == 65:
            value = 8
        else:
            continue
        use_lookup[a["Value"]] = value
    use_codes = use_image[v, u]
    use = use_lookup[use_codes]
    classes[use > 0] = use[use > 0]
    classes[~land] = 0
    counts = np.stack([(classes == i).sum(axis=1) for i in range(12)], axis=1)
    counts[:, 0] = 0
    sample_counts = np.maximum(1, counts.sum(axis=1))
    # Compare the three tree types as a group before choosing its subtype.
    ranked = counts.copy()
    ranked[:, 1] = counts[:, 1:4].sum(axis=1)
    ranked[:, 2:4] = 0
    dominant = ranked.argmax(axis=1)
    forest = dominant == 1
    dominant[forest] = 1 + counts[forest, 1:4].argmax(axis=1)
    dominant[counts[:, 9] / sample_counts >= 0.30] = 9
    # Independent integer rounding can total 101. Apportion the seven displayed
    # groups together; barren/non-specified land keeps the undistributed share.
    shares = np.stack([100 * counts[:, ids].sum(axis=1) / sample_counts for ids in PCT.values()], axis=1)
    integers = np.floor(shares).astype(int)
    missing = np.rint(shares.sum(axis=1)).astype(int) - integers.sum(axis=1)
    order = np.argsort(-(shares - integers), axis=1, kind="stable")
    for n in range(len(PCT)):
        selected = np.flatnonzero(missing > n)
        integers[selected, order[selected, n]] += 1
    housing_points = (urban_residential[use_codes] & land).sum(axis=1)
    housing_majority = 2 * housing_points > counts[:, 9]
    return dominant, {label: integers[:, j] for j, label in enumerate(PCT)}, housing_majority


def biome(tile, cover, salt, land_elevation, housing_majority):
    region, veg, terrain = tile["bioregion"] or "", tile["vegetation"], tile["terrain"]
    if salt:
        return "saltlake"
    if cover == 9:
        return "suburban" if housing_majority else "developed"
    if region == "Australian Alps" and land_elevation >= 1100:
        return "alpine"
    if cover == 7:
        return "wheatbelt"
    if cover == 8:
        return "wetland"
    if cover == 1:
        return "rainforest"
    if region == "Stony Plains":
        return "stony"
    if region in {"Great Sandy Desert", "Gibson Desert", "Great Victoria Desert", "Little Sandy Desert",
                  "Simpson Strzelecki Dunefields", "Tanami"}:
        return "dunefield"
    if "Mallee" in veg or region == "Mallee":
        return "mallee"
    if ("Acacia" in veg or region == "Mulga Lands") and cover in (3, 4, 5):
        return "mulga"
    if "Tropical Eucalypt" in veg or (tile["lat"] > -20 and cover in (3, 4, 5) and "Acacia" not in veg):
        return "savanna"
    if "Heath" in veg:
        return "heath"
    if "Eucalypt" in veg or cover == 2:
        return "eucalypt"
    if cover == 3:
        return "woodland"
    if cover in (5, 6):
        return "grassland"
    if "coast" in region.lower():
        return "coastal"
    if terrain == "desert":
        return "dunefield"
    return "heath" if cover == 4 else "grassland" if terrain == "grassland" else "none"


def sa2_indices(areas, tiles):
    geoms = []
    for area in areas:
        geom = Polygon()
        for ring in area["rings"]:
            if len(ring) >= 3:
                geom = geom.symmetric_difference(Polygon(ring).buffer(0))
        geoms.append(geom)
    tree = STRtree(geoms)
    result = []
    for t in tiles:
        sample = Point(t["lon"], t["lat"])
        hits = tree.query(sample, predicate="intersects")
        # Shoreline generalisation differs from the ABS polygons. Keep missing
        # samples unassigned when no area of the right jurisdiction is within ~2 km.
        if len(hits) == 0:
            hits = tree.query_nearest(sample, max_distance=0.02)
        state = str(1 + STATE_ORDER.index(t["state"]))
        result.append(next((int(i) for i in sorted(hits) if areas[i]["id"].startswith(state)), -1))
    return result


def grid_rows_near_land(water):
    land = (water == 0).reshape(ROWS, COLS)
    near = np.zeros((ROWS, COLS), dtype=bool)
    for row in range(ROWS):
        pad = np.pad(land[row], 1)
        near[row] = pad[:-2] | pad[2:]
        for nr in (row - 1, row + 1):
            if 0 <= nr < ROWS:
                side = np.pad(land[nr], 1)
                near[row] |= land[nr] | (side[2:] if row % 2 else side[:-2])
    return near.ravel()


def tables():
    water = [
        (0, "Land", None, "A majority of interior samples are on land."),
        (1, "Ocean", "#24527a", "Open ocean deeper than 200 m, away from coastal cells."),
        (2, "Continental shelf", "#33778b", "Marine cells adjacent to land or up to 200 m deep."),
        (3, "Inland water", "#518f9a", "Cell centre inside a mapped freshwater lake or reservoir.")
    ]
    relief = [
        (0, "Plains", "Low vertical variation within the cell."),
        (1, "Hills", "Sampled elevation range at least 175 m or standard deviation at least 55 m."),
        (2, "Ranges", "Sampled elevation range at least 480 m or standard deviation at least 140 m."),
        (3, "High peaks", "Summit sampling reaches at least 1,650 m and over 260 m of local relief.")
    ]
    return {"water": [{"id": i, "name": n, "color": c, "rule": rule} for i, n, c, rule in water],
            "relief": [{"id": i, "name": n, "rule": rule} for i, n, rule in relief],
            "cover": [{"id": i, "key": k, "name": n, "color": c} for i, (k, n, c) in enumerate(COVER)],
            "notes": {"cover": COVER_NOTES,
                      "relief": "Height range and standard deviation come from the same 37-position sample as land cover. "
                                "Summit heights represent sampled surface cells. Narrow peaks may be higher.",
                      "water": "Bathymetry is the sampled mean of submerged Terrarium pixels in each marine hex. "
                               "An exact shoreline overlay supplements the broader hex classification."}}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cache", type=Path, default=Path(tempfile.gettempdir()) / "australia-civ-geography")
    p.add_argument("--offline", action="store_true")
    args = p.parse_args()
    downloads = Downloads(args.cache, False)
    if args.offline:
        downloads.expected = {v["file"]: v["sha256"] for v in json.loads(RESULT.read_text())["au"]["inputs"]}
        downloads.offline = True
    inputs = dict(ADD_INPUTS)
    for key in ["vegetation.png", "symbols.json", "landuse.tif", "landuse-attributes.json"]:
        inputs[key] = RAW[key]
    paths = {k: downloads.get(k, url) for k, url in inputs.items()}
    old = json.loads((OUTPUT / "world.json").read_text())
    areas = json.loads((OUTPUT / "population.json").read_text())["areas"]
    tiles = old["tiles"]
    land_poly = unary_union([Polygon(ring).buffer(0) for ring in old["coast"]])
    fresh_poly = unary_union([Polygon(ring).buffer(0) for ring in old["lakes"]])
    salt_poly = unary_union([Polygon(ring).buffer(0) for ring in old["saltLakes"]])
    cx, cy, x, y = mesh()
    lon, lat = geographic(x, y)
    au_sample = shapely.intersects_xy(land_poly, x, y)
    foreign_sample, context = context_countries(paths["context-countries.zip"], x, y)
    country = au_sample.sum(axis=1) > x.shape[1] // 2
    foreign = foreign_sample.sum(axis=1) > x.shape[1] // 2
    lake = shapely.intersects_xy(fresh_poly, cx, cy)
    salt = shapely.intersects_xy(salt_poly, cx, cy)
    water = np.where((country | foreign), 0, 1)
    water[lake] = 3
    land = water == 0
    foreign &= land & ~country
    idx = np.full(COUNT, -1, dtype=int)
    for j, t in enumerate(tiles):
        r = round((t["y"] + OFFSET[1]) / ROW_KM)
        c = round((t["x"] + OFFSET[0]) / WIDTH_KM - (r % 2) / 2)
        i = r * COLS + c
        assert np.hypot(cx[i] - t["x"], cy[i] - t["y"]) < 0.001 and idx[i] == -1
        idx[i] = j
    assert np.all(idx[country] >= 0)
    domestic_indices = np.flatnonzero(idx >= 0)
    tile_ids = idx[domestic_indices]
    owner = np.where(foreign, -2, -1)
    county = np.full(COUNT, -1, dtype=int)
    county_by_tile = sa2_indices(areas, tiles)
    for i, ti in zip(domestic_indices, tile_ids):
        if country[i] and land[i]:
            owner[i] = STATE_ORDER.index(tiles[ti]["state"])
            county[i] = county_by_tile[ti]

    # Coastal and offshore geography uses the same global surface; Australian
    # land gets the finer zoom-6 sample used by the source atlas.
    h = dem_samples(downloads, lon, lat, 5)
    h[domestic_indices] = dem_samples(downloads, lon[domestic_indices], lat[domestic_indices], 6)
    elevation = np.zeros(COUNT, dtype=int)
    maximum, relief = elevation.copy(), elevation.copy()
    for i in range(COUNT):
        if not land[i]:
            below = h[i][h[i] < 0]
            elevation[i] = 0 if lake[i] else round(float(below.mean())) if len(below) else 0
            continue
        mask = au_sample[i] if country[i] else foreign_sample[i]
        values = h[i][mask]
        # Generalised coast polygons sometimes enclose bathymetry; on land,
        # retain Australia's inland basins while excluding marine depths.
        values = values[values >= -18]
        if not len(values):
            values = np.array([0])
        elevation[i] = round(float(values.mean()))
        maximum[i] = values.max()
        spread, sigma = int(values.max()) - int(values.min()), values.std()
        relief[i] = (3 if maximum[i] >= 1650 and spread >= 260 else
                     2 if spread >= 480 or sigma >= 140 else 1 if spread >= 175 or sigma >= 55 else 0)
    shelf = (elevation >= -200) | grid_rows_near_land(water)
    water[(water == 1) & shelf] = 2

    cover = np.zeros(COUNT, dtype=int)
    veg, parts, housing = land_cover(paths, lon[domestic_indices], lat[domestic_indices], au_sample[domestic_indices])
    housing_majority = np.zeros(COUNT, dtype=bool)
    housing_majority[domestic_indices] = housing
    cover[domestic_indices] = veg
    cover[~land] = 0
    cover[land & salt] = 10
    pct = {}
    for key in PCT:
        values = np.zeros(COUNT, dtype=int)
        values[domestic_indices] = parts[key]
        values[~land] = 0
        pct[key] = values.tolist()
    names = ["Unknown"] + sorted({t["bioregion"] for t in tiles if t["bioregion"]})
    region = np.zeros(COUNT, dtype=int)
    biomes = np.zeros(COUNT, dtype=int)
    for i in np.flatnonzero(owner >= 0):
        tile = tiles[idx[i]]
        region[i] = names.index(tile["bioregion"] or "Unknown")
        biomes[i] = BIOMES.index(biome(tile, cover[i], salt[i], elevation[i], housing_majority[i]))

    xmin, ymin, xmax, ymax = old["bounds"]
    au = {"offset": OFFSET, "bounds": [xmin + OFFSET[0], ymin + OFFSET[1], xmax + OFFSET[0], ymax + OFFSET[1]],
          "tileIndex": idx.tolist(), "regionNames": names, "region": region.tolist(), "biomes": BIOMES,
          "biome": biomes.tolist(), "context": context, "inputs": downloads.manifest(),
          "sourceData": [{"file": f"data/{name}", "sha256": Downloads.sha256(OUTPUT / name)}
                         for name in ("world.json", "world-sources.json", "population.json")],
          "sources": [
              {"name": "Australian Bureau of Statistics · mainland and island shorelines",
               "url": "https://www.abs.gov.au/statistics/standards/australian-statistical-geography-standard-asgs/edition-3-july-2021-june-2026/access-and-downloads/digital-boundary-files",
               "detail": "© Commonwealth of Australia (ABS), ASGS Edition 3, Australia 2021, GDA2020. CC BY 4.0. The detailed display and symbol-placement shoreline includes islands of at least 0.1 km² and is simplified at 120 m in the atlas projection."},
              {"name": "Australian physical atlas and ABS statistics",
               "url": "../data/world-sources.json",
               "detail": "NVIS 7.0 vegetation, ABARES land use, IBRA 7.1 bioregions, Natural Earth land classification, lakes and reefs. "
                         "The ABS SA2 assignment uses 2021 boundaries in the 2024–25 Regional Population release."},
              {"name": "Mapzen Terrain Tiles · land relief and bathymetry",
               "url": "https://registry.opendata.aws/terrain-tiles/",
               "detail": "Terrarium zoom 6 across Australia and zoom 5 in surrounding seas and countries. "
                         "Original terrain includes USGS GMTED2010 and SRTM, NOAA ETOPO1 and Australian terrain "
                         "© Commonwealth of Australia (Geoscience Australia) 2017, CC BY 4.0."},
              {"name": "Natural Earth · river names and continental context",
               "url": "https://www.naturalearthdata.com/downloads/",
               "detail": "Public domain. Neighbouring land from 1:50 million countries and river names, ranks and "
                         "linework from 1:10 million physical rivers. Geometries were projected and simplified."}],
          "method": f"A {RADIUS:g} km circumradius gives {WIDTH_KM:.1f} km between neighbouring centres. Land and sea are classified "
                    "by a majority of 37 interior samples. The original land-intersecting tile index is kept even "
                    "for a small shoreline fragment. Each state's code uses its ABS digit. SA2 names follow the "
                    "regional population dataset and use the original sampled land point. Rocky and alpine art "
                    "follows measured relief and bioregion, and salt-lake outlines describe basins, not present water levels."}
    au["coast"] = australian_shoreline(paths["abs-aus-2021.zip"])
    for key in ("lakes", "saltLakes", "reefs", "borders"):
        au[key] = [shift_ring(line) for line in old[key]]
    world = {"version": 2, "country": "AU", "grid": {"radius": RADIUS, "cols": COLS, "rows": ROWS},
             "width": round((COLS - 0.5) * WIDTH_KM, 2), "height": (ROWS - 1) * ROW_KM, "margin": 0,
             "owner": owner.tolist(), "county": county.tolist(), "elev": elevation.tolist(),
             "elev_max": maximum.tolist(), "water": water.tolist(), "relief": relief.tolist(), "cover": cover.tolist(),
             "pct": pct, "tables": tables(), "states": [{"fips": str(i + 1), "abbr": code, "name": old["states"][code]}
                                                        for i, code in enumerate(STATE_ORDER)],
             "counties": [{"geoid": a["id"], "name": a["name"]} for a in areas],
             "rivers": river_lines(paths["game-rivers.zip"], land_poly), "au": au}

    assert {int(v) for v in owner} == set(range(8)) | {-2, -1}
    assert np.array_equal(np.sort(idx[idx >= 0]), np.arange(len(tiles)))
    hex_area = WIDTH_KM * ROW_KM
    assert 7.3e6 < np.sum(owner >= 0) * hex_area < 8.0e6 and np.sum(foreign) * hex_area > 500_000
    assert elevation.min() < -4500 and maximum.max() > 2000 and np.all(elevation[water > 0] <= 0)
    assert np.all((owner == -1) == (water > 0)) and np.all(maximum[water > 0] == 0)
    assert all(len(v) == COUNT for v in [*pct.values(), world["owner"], au["region"], au["biome"]])
    assert np.all(np.sum(list(pct.values()), axis=0) <= 100)
    assert {0, 1, 2, 3} == set(relief[owner >= 0]) and np.sum(water == 2) > 100
    assert len(world["rivers"]) >= 20 and len(names) >= 75
    RESULT.parent.mkdir(parents=True, exist_ok=True)
    tmp = RESULT.with_suffix(".tmp")
    tmp.write_text(json.dumps(world, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n")
    tmp.replace(RESULT)
    print(f"{COUNT:,} cells, {(owner>=0).sum():,} domestic, {foreign.sum():,} neighbouring land. "
          f"Deepest ocean {elevation.min():,} m. Domestic maximum {maximum[owner>=0].max():,} m. "
          f"{len(world['rivers'])} river segments; {RESULT.stat().st_size:,} bytes.")


if __name__ == "__main__":
    main()
