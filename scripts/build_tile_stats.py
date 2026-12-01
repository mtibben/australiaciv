#!/usr/bin/env python3
"""Build estimated residents on the domestic game hexes.

Requires numpy, Pillow, shapely >=2.1, pyproj and pyshp (used by build_world).
Run python scripts/build_tile_stats.py --cache /path/to/cache and add --offline
for a verified repeat build. Inputs from the two ABS releases are hash-pinned.
"""
import argparse
from collections import defaultdict
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
from zipfile import ZipFile

import numpy as np
from PIL import Image
from pyproj import Transformer
import shapely
from shapely.geometry import Polygon
from shapely.strtree import STRtree

sys.dont_write_bytecode = True
from build_world import OUTPUT, C, N, R, RHO_0

TARGET = OUTPUT.parent / "game-data" / "tile-stats.json"
RELEASE = "https://www.abs.gov.au/statistics/people/population/regional-population/"
INPUTS = {
    2024: ("2023-24", "833e00886fedf9b9da146d30a255d22e242f82c8a914b28770e4f7944e00d720"),
    2025: ("2024-25", "e1645cb662f09749d369827dca9f02419181b118058a48ca3f7ddb102df8eacf"),
}
SOURCE_TO_DEGREES = Transformer.from_crs(3577, 4283, always_xy=True)
DEGREES_TO_SOURCE = Transformer.from_crs(4283, 3577, always_xy=True)
MAX_LAND_KM = 60
MAX_SA2_METRES = 2500


def raster(year, directory, offline):
    release, checksum = INPUTS[year]
    path = directory / f"pop-grid-{year}.zip"
    if not path.is_file():
        if offline:
            raise FileNotFoundError(path)
        temp = path.with_suffix(".download")
        subprocess.run(["curl", "-fsSL", "--retry", "3", RELEASE+release+"/GEOTIFF.zip",
                        "-o", str(temp)], check=True)
        if hashlib.sha256(temp.read_bytes()).hexdigest() != checksum:
            raise ValueError(f"ABS download checksum mismatch for {year}")
        temp.replace(path)
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != checksum:
        raise ValueError(f"Unexpected bytes in {path}")
    with ZipFile(io.BytesIO(raw)) as archive:
        tif, = (n for n in archive.namelist() if n.lower().endswith(".tif"))
        with Image.open(io.BytesIO(archive.read(tif))) as image:
            assert image.tag_v2[33550] == (1000, 1000, 0)
            assert image.tag_v2[33922] == (0, 0, 0, -3901000, -1000000, 0)
            assert 3577 in image.tag_v2[34735] and image.tag_v2[42113] == "-1"
            return np.array(image)


def sa2_polygons(areas):
    result = []
    for area in areas:
        polygon = Polygon()
        for ring in area["rings"]:
            if len(ring) >= 3:
                polygon = polygon.symmetric_difference(Polygon(ring).buffer(0))
        assert not polygon.is_empty, area["id"]
        result.append(shapely.transform(polygon, DEGREES_TO_SOURCE.transform, interleaved=False))
    return result


class LandHexes:
    """Nearest native hex centre, with a bounded coastal catchment on domestic land."""
    def __init__(self, world):
        grid = world["grid"]
        self.cols, self.rows = grid["cols"], grid["rows"]
        self.width, self.height = grid["radius"]*3**0.5, grid["radius"]*1.5
        self.offset = world["au"]["offset"]
        self.domestic = np.asarray(world["owner"]) >= 0
        self.cells = np.flatnonzero(self.domestic)
        row, col = np.divmod(self.cells, self.cols)
        self.tree = STRtree(shapely.points((col + 0.5*(row % 2))*self.width, row*self.height))

    def at(self, east, north):
        lon, lat = SOURCE_TO_DEGREES.transform(east, north)
        theta = N*np.deg2rad(lon-132)
        rho = R*np.sqrt(C - 2*N*np.sin(np.deg2rad(lat)))/N
        x = rho*np.sin(theta) + self.offset[0]
        y = rho*np.cos(theta) - RHO_0 + self.offset[1]
        lower = np.floor(y/self.height).astype(int)
        upper = lower+1

        def candidate(row):
            offset = (row % 2)*0.5
            col = np.floor(x/self.width-offset+0.5).astype(int)
            distance = ((col+offset)*self.width-x)**2 + (row*self.height-y)**2
            return col, distance

        c0, d0 = candidate(lower)
        c1, d1 = candidate(upper)
        row = np.where(d1 < d0, upper, lower)
        col = np.where(d1 < d0, c1, c0)
        index = row*self.cols+col
        inside = (row >= 0) & (row < self.rows) & (col >= 0) & (col < self.cols)
        inside &= self.domestic[np.clip(index, 0, len(self.domestic)-1)]
        missing = np.flatnonzero(~inside)
        index[missing] = -1
        if len(missing):
            local, nearest = self.tree.query_nearest(shapely.points(x[missing], y[missing]),
                                                     max_distance=MAX_LAND_KM, all_matches=False)
            index[missing[local]] = self.cells[nearest]
        return index


def pixel_centres(rows, cols):
    return -3901000 + (cols+0.5)*1000, -1000000 - (rows+0.5)*1000


def area_of_land(grid, hexes):
    counts = np.zeros(len(hexes.domestic), dtype=int)
    for start in range(0, grid.shape[0], 100):
        rows, cols = np.where(grid[start:start+100] >= 0)
        if len(rows):
            cell = hexes.at(*pixel_centres(rows+start, cols))
            counts += np.bincount(cell[cell >= 0], minlength=len(counts))
    return counts


def weights(grids, polygons, hexes):
    rows, cols = np.where((grids[0] > 0) | (grids[1] > 0))
    east, north = pixel_centres(rows, cols)
    points = shapely.points(east, north)
    tree = STRtree(polygons)
    sample, region = tree.query(points, predicate="intersects")
    parent = np.full(len(rows), len(polygons), dtype=int)
    # Generalised neighbouring polygons can overlap slightly. Break ties by SA2 code.
    np.minimum.at(parent, sample, region)
    unmatched = np.flatnonzero(parent == len(polygons))
    local, region = tree.query_nearest(points[unmatched], max_distance=MAX_SA2_METRES,
                                      all_matches=False)
    parent[unmatched[local]] = region
    matched = parent < len(polygons)
    cell = hexes.at(east[matched], north[matched])
    stride = len(hexes.domestic)+1
    codes, group = np.unique(parent[matched]*stride+cell+1, return_inverse=True)
    by_year = [np.bincount(group, weights=np.maximum(grid[rows[matched], cols[matched]], 0))
               for grid in grids]
    by_area = defaultdict(list)
    for code, w24, w25 in zip(codes, *by_year):
        area, encoded = divmod(int(code), stride)
        by_area[area].append((encoded-1, w24, w25))
    audit = {"populatedPixelsEitherYear": len(rows), "matchedByNearestSA2": len(local),
             "unmatchedPopulatedPixels": int((~matched).sum())}
    return by_area, audit


def apportion(target, cells, mass):
    """Hamilton integer apportionment, with a stable cell-ID tie break."""
    exact = mass*target/mass.sum()
    allocation = np.floor(exact).astype(int)
    remainder = int(target-allocation.sum())
    priority = np.lexsort((cells, -(exact-allocation)))
    allocation[priority[:remainder]] += 1
    assert np.all(allocation >= 0) and allocation.sum() == target
    return allocation


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, default=Path.home()/".cache"/"australisciv")
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    args.cache.mkdir(parents=True, exist_ok=True)
    pop_path, world_path = OUTPUT/"population.json", TARGET.parent/"world.json"
    population, world = (json.loads(p.read_text()) for p in (pop_path, world_path))
    areas = population["areas"]
    assert [a["id"] for a in areas] == [c["geoid"] for c in world["counties"]]
    hexes = LandHexes(world)
    grids = [raster(y, args.cache, args.offline) for y in INPUTS]
    assert grids[0].shape == grids[1].shape
    polygons = sa2_polygons(areas)
    area_km2 = area_of_land(grids[1], hexes)
    by_area, audit = weights(grids, polygons, hexes)
    totals = np.zeros((2, len(hexes.domestic)), dtype=int)
    contributions = defaultdict(list)
    ledger = []
    benchmarks = [0, 0]
    fallback = defaultdict(list)

    for i, (area, geom) in enumerate(zip(areas, polygons)):
        entries = by_area[i]
        cells = np.array([e[0] for e in entries], dtype=int)
        unmapped = [0, 0]
        for j, field in enumerate(("populationPrevious", "population")):
            target = area[field]
            benchmarks[j] += target
            if target == 0:
                continue
            use_cells = cells
            mass = np.array([e[j+1] for e in entries])
            if not mass.any():
                mass = np.array([e[2-j] for e in entries])
                method = "otherYear"
                if not mass.any():
                    point = geom.representative_point()
                    use_cells = hexes.at(np.array([point.x]), np.array([point.y]))
                    mass = np.array([1.])
                    method = "areaInteriorPoint"
                record = {"year": 2024+j, "sa2": area["id"], "residents": target}
                if method == "areaInteriorPoint":
                    vertices = shapely.get_coordinates(geom)
                    vertex_cells = hexes.at(vertices[:,0], vertices[:,1])
                    record["allVerticesInSameHex"] = bool(np.all(vertex_cells == use_cells[0]))
                fallback[method].append(record)
            amounts = apportion(target, use_cells, mass)
            for cell, count in zip(use_cells.tolist(), amounts.tolist()):
                if cell < 0:
                    unmapped[j] += count
                elif count:
                    totals[j, cell] += count
                    if j == 1:
                        contributions[cell].append([i, count])
        if any(unmapped):
            ledger.append({"sa2": area["id"], "name": area["name"], "populationPrevious": unmapped[0],
                           "population": unmapped[1]})

    old, current = totals
    assert benchmarks == [27189291, 27608641]
    for j, field in enumerate(("populationPrevious", "population")):
        assert int(totals[j].sum())+sum(p[field] for p in ledger) == benchmarks[j]
    assert not np.any(totals[:, ~hexes.domestic]) and not np.any((current > 0) & (area_km2 == 0))
    assert np.all(area_km2[hexes.domestic] > 0)
    for cell, components in contributions.items():
        components.sort(key=lambda pair: (-pair[1], pair[0]))
        assert sum(n for _, n in components) == current[cell]
    def domestic(values):
        return [val if land else None for val, land in zip(values, hexes.domestic)]

    result = {
        "year": 2025, "previousYear": 2024,
        "population": domestic(current.tolist()), "populationPrevious": domestic(old.tolist()),
        "growth": [round(100*(int(b)-int(a))/int(a), 4) if a else None for a,b in zip(old, current)],
        "landKm2": domestic(area_km2.tolist()),
        "density": [round(int(n)/int(km), 6) if km else None for n,km in zip(current, area_km2)],
        "dominantSA2": [contributions[i][0][0] if i in contributions else None for i in range(len(old))],
        "sa2Population": dict(sorted(contributions.items())),
        "meta": {
            "description": "Estimated usual residents at 30 June. Values are modelled for the game's hexes.",
            "sources": [{"title": f"Australian Population Grid, June {y}", "publisher": "Australian Bureau of Statistics",
                         "url": RELEASE+release, "download": RELEASE+release+"/GEOTIFF.zip", "sha256": digest}
                        for y,(release,digest) in INPUTS.items()],
            "methodology": "https://www.abs.gov.au/methodologies/regional-population-methodology/2024-25",
            "benchmarkSource": population["service"], "licence": population["licenceUrl"],
            "attribution": "© Commonwealth of Australia, Australian Bureau of Statistics. Adapted under CC BY 4.0.",
            "method": "The ABS apportions each SA1 resident estimate across dwelling locations in a 1 km equal-area grid. "
                      "We intersect populated pixel centres with 2021 SA2 polygons, use each year's pixel counts as spatial "
                      "weights and apportion every SA2's published 2024–25-release totals to integer residents by largest remainder. "
                      "The first intersecting SA2 code resolves boundary overlaps. A pixel just outside the generalised "
                      "boundary can join the nearest SA2 within 2.5 km. An SA2 without weights uses the other year or its interior point.",
            "coastalMethod": "Each pixel uses its nearest domestic hex centre. Coastal slivers and small islands can join a "
                             "coastal land tile within 60 km. Residents of more distant islands or unrepresented coastal land remain in the offshore ledger. "
                             "The eight states and mainland territories are benchmarked; ABS Other Territories are outside scope.",
            "densityMethod": "Residents per square kilometre of the assigned 2025 ABS land-grid catchment. Each valid 1 km "
                             "grid pixel, including zero-population pixels, adds one square kilometre. Inland catchments follow "
                             "the drawn hex; coastal catchments follow the raster land mask and can include nearby coastal slivers.",
            "growthMethod": "Percentage change in estimated hex residents from 30 June 2024 to 30 June 2025. A zero baseline "
                            "has no percentage. The model uses each year's dwelling-weighted grid and the same 2024–25 SA2 release; "
                            "a changed grid distribution or integer rounding can affect small populations.",
            "sa2Method": "sa2Population maps a dense game cell ID to [world.counties index, 2025 residents] pairs sorted by "
                         "contribution. dominantSA2 is the first contributing index for a populated tile.",
            "inputs": {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in (pop_path, world_path)},
            "conservation": {"2024": {"benchmark": benchmarks[0], "onMap": int(old.sum()), "offshore": sum(p["populationPrevious"] for p in ledger)},
                             "2025": {"benchmark": benchmarks[1], "onMap": int(current.sum()), "offshore": sum(p["population"] for p in ledger)}},
            "offshore": ledger, "fallback": dict(fallback),
            "audit": {**audit, "domesticHexes": len(hexes.cells), "populatedHexes": int(np.count_nonzero(current)),
                      "assignedLandGridKm2": int(area_km2.sum())}
        }
    }
    payload = json.dumps(result, ensure_ascii=False, separators=(",", ":"), allow_nan=False)+"\n"
    TARGET.write_text(payload)
    print(json.dumps({"conservation": result["meta"]["conservation"], "offshore": ledger, "audit": result["meta"]["audit"],
                      "fallbackCounts": {k:len(v) for k,v in fallback.items()}, "bytes": len(payload.encode())},indent=2))


if __name__ == "__main__":
    main()
