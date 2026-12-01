#!/usr/bin/env python3
"""Rebuild dist/data/world*.json. Requires Python 3.10+, curl, Pillow, pyshp, shapely.

    python -m pip install -r scripts/geo-requirements.txt
    python scripts/build_world.py --cache /tmp/australia-civ-geography

Source downloads stay in the cache. --offline verifies the cached input hashes
against the published manifest and rebuilds without contacting providers.
"""

import argparse
import base64
import hashlib
import io
import json
import math
import subprocess
import tempfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path

import shapefile
import numpy as np
from shapely import transform as transform_coordinates
from PIL import Image
from shapely.geometry import Point, Polygon, box, shape
from shapely.ops import linemerge, unary_union
from shapely.prepared import prep
from shapely.strtree import STRtree

OUTPUT = Path(__file__).resolve().parents[1] / "dist" / "data"
R = 6371.0088
RADIUS = 20  # km from centre to vertex at every zoom
# Game-space position of the Albers origin. Shared camera links store positions in this frame.
MAP_OFFSET_KM = (4233.1321736983355, 78.0)
PARALLEL_1, PARALLEL_2 = map(math.radians, (-18, -36))
N = (math.sin(PARALLEL_1) + math.sin(PARALLEL_2)) / 2
C = math.cos(PARALLEL_1) ** 2 + 2 * N * math.sin(PARALLEL_1)
RHO_0 = R * math.sqrt(C) / N
ZOOM = 6
WEST, SOUTH, EAST, NORTH = 112, -45, 154, -9
RASTER_QUERY = "bbox=112%2C-45%2C154%2C-9&bboxSR=4326&imageSR=4326&size=1400%2C1200"
NVIS = "https://gis.environment.gov.au/gispubmap/rest/services/ogc_services/NVIS_ext_mvg/MapServer"
IBRA = "https://gis.environment.gov.au/gispubmap/rest/services/ogc_services/IBRA7_Regions/FeatureServer/0"
LANDUSE = "https://di-daa.img.arcgis.com/arcgis/rest/services/Land_and_vegetation/Catchment_Scale_Land_Use_Secondary/ImageServer"
TERRARIUM = "https://elevation-tiles-prod.s3.amazonaws.com/terrarium"
COMMONS = "https://creativecommons.org/licenses/by/4.0/"
RAW = {
    "states.zip": "https://naturalearth.s3.amazonaws.com/50m_cultural/ne_50m_admin_1_states_provinces.zip",
    "rivers.zip": "https://naturalearth.s3.amazonaws.com/50m_physical/ne_50m_rivers_lake_centerlines.zip",
    "lakes.zip": "https://naturalearth.s3.amazonaws.com/50m_physical/ne_50m_lakes.zip",
    "reefs.zip": "https://naturalearth.s3.amazonaws.com/10m_physical/ne_10m_reefs.zip",
    "vegetation.png": NVIS + "/export?" + RASTER_QUERY + "&format=png32&transparent=true&f=image",
    "symbols.json": NVIS + "/legend?f=pjson",
    "bioregions.geojson": IBRA + "/query?where=1%3D1&outFields=REG_CODE_7%2CREG_NAME_7&maxAllowableOffset=0.035&outSR=4326&geometryPrecision=3&f=geojson",
    "landuse.tif": LANDUSE + "/exportImage?" + RASTER_QUERY + "&format=tiff&renderingRule=%7B%22rasterFunction%22%3A%22None%22%7D&interpolation=RSP_NearestNeighbor&f=image",
    "landuse-attributes.json": LANDUSE + "/rasterAttributeTable?f=json",
}

DESERTS = {"GSD", "GID", "GVD", "LSD", "SSD", "STP", "TAN"}
FARM_USE = {32, 33, 34, 35, 42, 43, 44, 45, 51, 52}
ART_GROUPS = {
    "forest": {"Eucalypt Low Open Forests", "Eucalypt Open Forests", "Eucalypt Tall Open Forests",
               "Unclassified Forest", "Low Closed Forests and Tall Closed Shrublands"},
    "woodland": {"Acacia Forests and Woodlands", "Acacia Open Woodlands", "Callitris Forests and Woodlands",
                 "Casuarina Forests and Woodlands", "Eucalypt Open Woodlands", "Eucalypt Woodlands",
                 "Mallee Woodlands and Shrublands", "Melaleuca Forests and Woodlands", "Other Forests and Woodlands",
                 "Other Open Woodlands"},
    "scrub": {"Acacia Shrublands", "Chenopod Shrublands, Samphire Shrublands and Forblands",
              "Heathlands", "Mallee Open Woodlands and Sparse Mallee Shrublands", "Other Shrublands"},
    "grassland": {"Hummock Grasslands", "Other Grasslands, Herblands, Sedgelands and Rushlands", "Tussock Grasslands"},
    "wetland": {"Inland aquatic - freshwater, salt lakes, lagoons", "Mangroves", "Sea and estuaries"},
    "tropical": {"Rainforests and Vine Thickets", "Tropical Eucalypt Woodlands/Grasslands"},
    "cleared": {"Cleared, non-native vegetation, buildings", "Regrowth, modified native vegetation"},
    "unknown": {"Unknown/no data", "Unclassified native vegetation"},
}
VEGETATION_TYPES = {label: group for group, labels in ART_GROUPS.items() for label in labels}


def project(lon, lat):
    theta = N * math.radians(lon - 132)
    rho = R * math.sqrt(C - 2 * N * math.sin(math.radians(lat))) / N
    return rho * math.sin(theta), rho * math.cos(theta) - RHO_0


def project_geometry(geom):
    def convert(coords):
        theta = N * np.radians(coords[:, 0] - 132)
        rho = R * np.sqrt(C - 2 * N * np.sin(np.radians(coords[:, 1]))) / N
        return np.column_stack((rho * np.sin(theta), rho * np.cos(theta) - RHO_0))
    return transform_coordinates(geom, convert)


def unproject(x, y):
    north = RHO_0 + y
    rho = math.copysign(math.hypot(x, north), N)
    theta = math.atan2(x / rho, north / rho)
    return (132 + math.degrees(theta / N),
            math.degrees(math.asin((C - (rho * N / R) ** 2) / (2 * N))))


def features(geom, kind):
    """Extract polygons or lines from any GEOS result, including collections."""
    if geom.is_empty:
        return
    if geom.geom_type == kind:
        yield geom
    elif hasattr(geom, "geoms"):
        for part in geom.geoms:
            yield from features(part, kind)


class Downloads:
    def __init__(self, directory, offline):
        self.root = directory
        self.root.mkdir(parents=True, exist_ok=True)
        self.offline = offline
        self.urls = {}
        self.expected = {}
        if offline:
            manifest = json.loads((OUTPUT / "world-sources.json").read_text())
            self.expected = {entry["file"]: entry["sha256"] for entry in manifest["inputs"]}

    def get(self, name, url):
        self.urls[name] = url
        path = self.root / name
        if not path.exists():
            if self.offline:
                raise ValueError(f"Missing cached source: {path}")
            temp = path.with_suffix(path.suffix + ".download")
            subprocess.run(["curl", "-fsSL", "--retry", "3", "--max-time", "90", url, "-o", str(temp)], check=True)
            temp.replace(path)
        if self.offline and self.sha256(path) != self.expected.get(name):
            raise ValueError(f"Cached source differs from manifest: {path}")
        return path

    @staticmethod
    def sha256(path):
        return hashlib.sha256(path.read_bytes()).hexdigest()

    def manifest(self):
        return [{"file": name, "url": url, "sha256": self.sha256(self.root / name)}
                for name, url in sorted(self.urls.items())]


def read_states(path):
    land = {}
    names = {}
    extent = box(WEST, SOUTH, EAST, NORTH)
    with shapefile.Reader(str(path)) as reader:
        for item in reader.iterShapeRecords():
            if item.record["admin"] != "Australia":
                continue
            code = item.record["iso_3166_2"].removeprefix("AU-")
            if item.record["name"] == "Jervis Bay Territory":
                code = "JBT"
            geo = shape(item.shape.__geo_interface__).buffer(0).intersection(extent)
            if geo.is_empty:
                continue
            land[code] = project_geometry(geo).buffer(0)
            names[code] = item.record["name"]
    return land, names


def points(line, tolerance=1.5):
    return [[round(x, 2), round(y, 2)] for x, y in line.simplify(tolerance).coords]


def coast_and_borders(land, national):
    coast = [points(p.exterior) for p in sorted(features(national, "Polygon"), key=lambda p: -p.area)]
    borders = []
    states = list(land.values())
    for i, state in enumerate(states):
        for other in states[:i]:
            shared = list(features(state.boundary.intersection(other.boundary), "LineString"))
            if shared:
                borders.extend(points(line) for line in features(linemerge(shared), "LineString"))
    return coast, borders


def read_rivers(path, national):
    extent = box(WEST, SOUTH, EAST, NORTH)
    rivers = []
    with shapefile.Reader(str(path)) as reader:
        for item in reader.iterShapeRecords():
            if not item.shape.shapeType or not extent.intersects(box(*item.shape.bbox)):
                continue
            geo = shape(item.shape.__geo_interface__).intersection(extent)
            clipped = project_geometry(geo).intersection(national)
            rivers.extend(points(line, 1) for line in features(clipped, "LineString") if line.length > 10)
    return rivers


def water_features(lake_path, reef_path, national):
    extent = box(WEST, SOUTH, EAST, NORTH)
    fresh, salt, reefs = [], [], []
    with shapefile.Reader(str(lake_path)) as reader:
        for item in reader.iterShapeRecords():
            if not item.shape.shapeType or not extent.intersects(box(*item.shape.bbox)):
                continue
            geom = project_geometry(shape(item.shape.__geo_interface__)).intersection(national)
            rings = [points(poly.exterior, 0.85) for poly in features(geom, "Polygon") if poly.area > 3]
            target = salt if item.record["featurecla"] == "Alkaline Lake" else fresh
            target.extend(rings)
    # These regional windows show the offshore reef chains around Ningaloo and
    # the Great Barrier Reef without also drawing New Guinea's reef systems.
    window = unary_union([box(112.5, -24.4, 115.0, -21.0), box(142.3, -25.3, 154.0, -10.65)])
    with shapefile.Reader(str(reef_path)) as reader:
        for item in reader.iterShapeRecords():
            if not item.shape.shapeType or not window.intersects(box(*item.shape.bbox)):
                continue
            geom = shape(item.shape.__geo_interface__).intersection(window)
            reefs.extend(points(project_geometry(line), 0.65) for line in features(geom, "LineString"))
    return fresh, salt, reefs


def grid(land, national):
    # Anchor odd rows at half a hex, retaining coastal slivers for a continuous clipped shore.
    dx, dy = math.sqrt(3) * RADIUS, 1.5 * RADIUS
    offsets = [(RADIUS * math.cos(math.radians(30 + 60 * i)),
                RADIUS * math.sin(math.radians(30 + 60 * i))) for i in range(6)]
    min_x, min_y, max_x, max_y = national.bounds
    prepared = prep(national)
    states = {key: prep(geom) for key, geom in land.items()}
    ox, oy = MAP_OFFSET_KM
    for row in range(math.floor((min_y + oy) / dy) - 1, math.ceil((max_y + oy) / dy) + 2):
        for col in range(math.floor((min_x + ox) / dx) - 1, math.ceil((max_x + ox) / dx) + 2):
            x, y = (col + (row % 2) / 2) * dx - ox, row * dy - oy
            sample = Point(x, y)
            if not prepared.covers(sample):
                hexagon = Polygon([(x + ox, y + oy) for ox, oy in offsets])
                if not prepared.intersects(hexagon):
                    continue
                parts = list(features(national.intersection(hexagon), "Polygon"))
                if not parts:
                    continue
                sample = max(parts, key=lambda p: p.area).representative_point()
            state = next((key for key, geom in states.items() if geom.covers(sample)), None)
            if state is None:
                raise ValueError(f"Unassigned geographic sample at {sample}")
            lon, lat = unproject(sample.x, sample.y)
            yield x, y, lon, lat, state


def elevation_pixel(lon, lat):
    size = 256 * (1 << ZOOM)
    px = int((lon + 180) / 360 * size)
    py = int((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) * size / 2)
    return (px // 256, py // 256), (px % 256, py % 256)


def regional_pixel(image, lon, lat):
    u = int((lon - WEST) / (EAST - WEST) * image.width)
    v = int((NORTH - lat) / (NORTH - SOUTH) * image.height)
    return image.getpixel((min(image.width - 1, max(0, u)), min(image.height - 1, max(0, v))))


def terrain_for(vegetation, region, elevation, land_use, latitude):
    if land_use in FARM_USE:
        return "farmland"
    if land_use in {61, 62, 63, 65, 66} or VEGETATION_TYPES.get(vegetation) == "wetland":
        return "wetland"
    if elevation >= 800:
        return "highland"
    if region in DESERTS:
        return "desert"
    if vegetation == "Rainforests and Vine Thickets" and latitude < -23.44:
        return "forest"
    if vegetation.startswith("Naturally bare"):
        return "scrub"  # A broad sparse-ground map style; source class is retained on the tile.
    return VEGETATION_TYPES.get(vegetation, "unknown")


SOURCES = [
    {"name": "Natural Earth · land and water",
     "url": "https://www.naturalearthdata.com/downloads/50m-cultural-vectors/50m-admin-1-states-provinces/",
     "detail": "Natural Earth 1:50 million administrative polygons and river centrelines, public domain. State boundaries were dissolved to create the coast. Coastlines, rivers, freshwater and alkaline lake outlines were clipped and simplified. Selected 1:10 million reef lines show the Great Barrier Reef and Ningaloo regions. Lake outlines describe geographic basins whose water levels vary."},
    {"name": "National Vegetation Information System 7.0",
     "url": "https://fed.dcceew.gov.au/datasets/5e70b5afc36a4c458a2cceb313eb3889/about",
     "detail": "Australia – National Vegetation Information System 2024. © Commonwealth of Australia (Department of Climate Change, Energy, the Environment and Water) 2024, with state and territory custodians. Extant Major Vegetation Groups sampled from a national map export and grouped into atlas terrain classes. CC BY 4.0.", "licenseUrl": COMMONS},
    {"name": "IBRA 7.1 · Australian bioregions",
     "url": "https://www.dcceew.gov.au/environment/land/nrs/science/ibra",
     "detail": "Australian Government, Department of Climate Change, Energy, the Environment and Water and contributing jurisdictions. Generalised IBRA region polygons supply geographic names and identify the mapped desert bioregions. IBRA 7.1, 2024 update. CC BY 4.0.", "licenseUrl": COMMONS},
    {"name": "ABARES · catchment-scale land use",
     "url": "https://www.agriculture.gov.au/abares/data/web-mapping-services",
     "detail": "© Commonwealth of Australia (Department of Agriculture, Fisheries and Forestry) 2024. Selected ALUM secondary classes from the national catchment-scale compilation identify modified pasture, cropping and horticulture for the farmland style. Source survey years vary by catchment. CC BY 4.0.", "licenseUrl": COMMONS},
    {"name": "Mapzen Terrain Tiles · elevation",
     "url": "https://registry.opendata.aws/terrain-tiles/",
     "detail": "Terrarium elevation, metres above sea level, sampled at zoom 6. Original terrain sources include global GMTED2010 and SRTM courtesy of the US Geological Survey (public domain), ETOPO1 courtesy of NOAA (public domain) and Australian terrain © Commonwealth of Australia (Geoscience Australia) 2017 (CC BY 4.0). Resampled for this atlas.",
     "licenseUrl": "https://github.com/tilezen/joerd/blob/master/docs/attribution.md"}
]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, default=Path(tempfile.gettempdir()) / "australia-civ-geography")
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    downloads = Downloads(args.cache, args.offline)
    with ThreadPoolExecutor(max_workers=4) as pool:
        inputs = dict(zip(RAW, pool.map(lambda item: downloads.get(*item), RAW.items())))

    land, names = read_states(inputs["states.zip"])
    national = unary_union(list(land.values()))
    coast, borders = coast_and_borders(land, national)
    rivers = read_rivers(inputs["rivers.zip"], national)
    lakes, salt_lakes, reefs = water_features(inputs["lakes.zip"], inputs["reefs.zip"], national)
    cells = list(grid(land, national))

    regions = json.loads(inputs["bioregions.geojson"].read_text())["features"]
    region_shapes = [project_geometry(shape(r["geometry"]).buffer(0)) for r in regions]
    region_tree = STRtree(region_shapes)
    vegetation = Image.open(inputs["vegetation.png"]).convert("RGBA")
    landuse = Image.open(inputs["landuse.tif"])
    if vegetation.size != (1400, 1200) or landuse.size != vegetation.size:
        raise ValueError("Unexpected geographic raster extent or dimensions")
    codes = {f["attributes"]["Value"]: f["attributes"]["SECV8N"]
             for f in json.loads(inputs["landuse-attributes.json"].read_text())["features"]}
    legend = {}
    for s in json.loads(inputs["symbols.json"].read_text())["layers"][0]["legend"]:
        image = Image.open(io.BytesIO(base64.b64decode(s["imageData"]))).convert("RGBA")
        legend[image.getpixel((image.width // 2, image.height // 2))] = s["label"]

    def fetch_tile(key):
        x, y = key
        return downloads.get(f"dem-{ZOOM}-{x}-{y}.png", f"{TERRARIUM}/{ZOOM}/{x}/{y}.png")

    keys = sorted({elevation_pixel(lon, lat)[0] for _, _, lon, lat, _ in cells})
    with ThreadPoolExecutor(max_workers=6) as pool:
        elevations = dict(zip(keys, pool.map(fetch_tile, keys)))

    @lru_cache(maxsize=12)
    def dem(key):
        return Image.open(elevations[key]).convert("RGB")

    tiles = []
    for x, y, lon, lat, state in cells:
        sample = Point(*project(lon, lat))
        hits = region_tree.query(sample, predicate="intersects")
        if len(hits) == 0:
            # The separately generalised shore and IBRA polygons can diverge by
            # a few kilometres. Do not extend a bioregion across a larger gap.
            hits = region_tree.query_nearest(sample, max_distance=4, all_matches=False)
        region = regions[hits[0]]["properties"] if len(hits) else {}
        key, xy = elevation_pixel(lon, lat)
        r, g, b = dem(key).getpixel(xy)
        metres = round(r * 256 + g + b / 256 - 32768)
        # Coarse DEM pixels on the sea side of a generalised shore carry bathymetry.
        # Treat coastal bathymetry as missing; retain genuine below-sea-level inland basins.
        valid_metres = metres if metres >= -18 else None
        cover = legend.get(regional_pixel(vegetation, lon, lat), "Unknown/no data")
        land_code = codes.get(regional_pixel(landuse, lon, lat))
        terrain = terrain_for(cover, region.get("REG_CODE_7"), valid_metres or 0, land_code, lat)
        tiles.append({"x": round(x, 3), "y": round(y, 3), "lon": round(lon, 4), "lat": round(lat, 4),
                      "state": state, "terrain": terrain, "elevation": valid_metres,
                      "bioregion": region.get("REG_NAME_7"), "vegetation": cover})

    world = {"radius": RADIUS, "bounds": [round(b, 2) for b in national.bounds], "states": names,
             "tiles": tiles, "coast": coast, "rivers": rivers, "borders": borders,
             "lakes": lakes, "saltLakes": salt_lakes, "reefs": reefs}
    assert {t["state"] for t in tiles} >= {"WA", "NT", "SA", "QLD", "NSW", "VIC", "ACT", "TAS"}
    covered_area = len(tiles) * 1.5 * math.sqrt(3) * RADIUS**2
    assert national.area <= covered_area <= national.buffer(2 * RADIUS).area
    assert len(rivers) > 10 and len(borders) > 7
    assert lakes and salt_lakes and reefs
    assert len({(t["x"], t["y"]) for t in tiles}) == len(tiles)
    for t in tiles:
        assert t["elevation"] is None or -18 <= t["elevation"] <= 2228
    OUTPUT.mkdir(parents=True, exist_ok=True)
    (OUTPUT / "world.json").write_text(json.dumps(world, separators=(",", ":"), allow_nan=False) + "\n")
    manifest = {
        "sources": SOURCES,
        "method": f"Equal-area pointy hexes have a {RADIUS:g} km circumradius ({math.sqrt(3)*RADIUS:.1f} km across flats). Spherical Albers projection centred on 132°E, standard parallels 18°S and 36°S. Each hex samples one position, normally its centre. Coastal hexes whose centres fall offshore use an interior point of their largest land fragment. Latitude and longitude describe that sample. Cover and land use are sampled from national 1400 × 1200 raster exports. Terrain gives priority to agricultural and water classes, elevation of at least 800 m, then selected IBRA desert regions, then vegetation. Coastal IBRA samples may use the nearest generalised region within 4 km. The tropical style includes rainforest and vine thickets north of the Tropic of Capricorn, and tropical savanna. Further south, rainforest uses the forest style. Naturally bare ground outside mapped deserts uses the scrub style. Elevation is rounded to the nearest metre; offshore DEM values below −18 m are missing. Mainland, Tasmania and nearby islands are included within 112–154°E and 9–45°S. Smaller territories and islands may lack their own hex at this resolution. All geometry is illustrative at national scale.",
        "inputs": downloads.manifest(),
    }
    (OUTPUT / "world-sources.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n")
    print(f"{len(tiles)} tiles, {len(coast)} coast rings, {len(rivers)} river segments, {len(borders)} borders.")
    print("Terrain:", dict(sorted(Counter(t["terrain"] for t in tiles).items())))
    print("States:", dict(sorted(Counter(t["state"] for t in tiles).items())))


if __name__ == "__main__":
    main()
