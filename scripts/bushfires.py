"""Aggregate Geoscience Australia's 2020–25 bushfire boundaries on the atlas grid."""
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess
from tempfile import NamedTemporaryFile
from urllib.parse import urlencode

from shapely import STRtree, clip_by_rect, make_valid, union_all
from shapely.affinity import translate
from shapely.geometry import Polygon, shape

from build_game_places import Grid
from build_world import features, project_geometry

SERVICE = ("https://services-ap1.arcgis.com/ypkPEy1AmwPKGNNv/arcgis/rest/services/"
           "Historical_Bushfire_Extents_2020%E2%80%9325_View/FeatureServer")


def query(layer, **params):
    url = f"{SERVICE}/{layer}/query?" + urlencode(params)
    raw = subprocess.check_output(["curl", "-fsSL", "--retry", "3", "--max-time", "180", url])
    data = json.loads(raw)
    if "error" in data:
        raise ValueError(f"Fire service layer {layer}: {data['error']}")
    return data


def fetch_records(layer, ids):
    params = dict(objectIds=",".join(map(str, ids)), outFields="objectid,fire_type",
                  outSR=4326, geometryPrecision=6, f="geojson")
    # Large geometries can exceed the service response size even below its row limit.
    try:
        records = query(layer, **params)["features"]
        if sorted(r["id"] for r in records) == ids:
            return records
    except json.JSONDecodeError:
        pass
    if len(ids) == 1:
        return query(layer, **params, maxAllowableOffset=0.00005)["features"]
    mid = len(ids) // 2
    return fetch_records(layer, ids[:mid]) + fetch_records(layer, ids[mid:])


def boundaries(cache):
    cache = Path(cache) / "bushfire-extents-2020-25"
    cache.mkdir(parents=True, exist_ok=True)
    # Fetch the release's full ID list. ArcGIS can silently truncate geometry pages.
    for layer in (0, 3):  # Northern Territory; other states and ACT.
        index = cache / f"{layer}-ids.json"
        if not index.exists():
            ids = sorted(query(layer, where="fire_type = 'Bushfire'", returnIdsOnly="true",
                               f="json")["objectIds"])
            if not ids or len(ids) != len(set(ids)):
                raise ValueError(f"Invalid bushfire index for layer {layer}")
            with NamedTemporaryFile(dir=cache, delete=False, mode="w") as tmp:
                json.dump(ids, tmp)
            Path(tmp.name).replace(index)
        ids = json.loads(index.read_text())

        def page(batch):
            path = cache / f"{layer}-{batch[0]}-{batch[-1]}.geojson"
            if not path.exists():
                records = fetch_records(layer, batch)
                verify_page(records, batch)
                with NamedTemporaryFile(dir=cache, delete=False, mode="w") as tmp:
                    json.dump({"type": "FeatureCollection", "features": records}, tmp, separators=(",", ":"))
                Path(tmp.name).replace(path)
            return path

        batches = [ids[i:i+80] for i in range(0, len(ids), 80)]
        with ThreadPoolExecutor(max_workers=4) as pool:
            for batch, path in zip(batches, pool.map(page, batches)):
                records = json.loads(path.read_bytes())["features"]
                verify_page(records, batch)
                for record in records:
                    yield record["geometry"]


def verify_page(records, ids):
    if sorted(r["id"] for r in records) != ids or any(
        r["properties"]["fire_type"] != "Bushfire" or not r["geometry"] for r in records
    ):
        raise ValueError(f"Incomplete or misclassified fire records in batch starting at {ids[0]}")


def land_shares(world, cache):
    grid = Grid(world)
    hexes = grid.land_polygons()
    coast = [Polygon(r).buffer(0) for r in world["au"]["coast"]]
    shore = STRtree(coast)
    fires = []
    for geometry in boundaries(cache):
        projected = project_geometry(shape(geometry))
        for polygon in features(projected, "Polygon"):
            fires.append(translate(polygon if polygon.is_valid else make_valid(polygon),
                                   xoff=grid.ox, yoff=grid.oy))
    tree = STRtree(fires)
    values = [None] * len(world["owner"])
    for cell, hexagon in zip(grid.land, hexes):
        # Clip large mainland polygons to a local box first. Use the same shoreline
        # on both sides of the fraction so a coastal tile's ocean never dilutes it.
        parts = [clip_by_rect(coast[i], *hexagon.bounds).buffer(0) for i in shore.query(hexagon)]
        land = hexagon.intersection(union_all(parts))
        if land.area == 0:
            continue
        clipped = []
        for i in tree.query(land):
            local = clip_by_rect(fires[i], *hexagon.bounds)
            if not local.is_empty:
                clipped.append(land.intersection(local if local.is_valid else make_valid(local)))
        share = union_all(clipped).area / land.area
        if not 0 <= share <= 1 + 1e-8:
            raise ValueError(f"Invalid bushfire coverage in hex {cell}: {share}")
        values[cell] = float(f"{min(1, share):.6g}")
    return values
