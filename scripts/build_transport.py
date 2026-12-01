#!/usr/bin/env python3
"""Build the optional national transport layer using the geography dependencies.

    python scripts/build_transport.py --cache /tmp/australia-civ-geography
    python scripts/build_transport.py --cache /tmp/australia-civ-geography --offline

The checked-in world.json supplies the matching coastline. Both transport source
archives are versioned by content hash and are reusable across rebuilds.
"""

import argparse
import json
from pathlib import Path
import sys
import tempfile

import shapefile
from shapely.geometry import LineString, Point, Polygon, shape
from shapely.ops import unary_union

sys.dont_write_bytecode = True
from build_world import Downloads, WEST, SOUTH, EAST, NORTH, OUTPUT, features, project, project_geometry


LAYERS = {
    "roads": {
        "file": "roads.zip", "version": "5.0.0", "source": "roads",
        "sha256": "880b235383a1e1ccf33f4ea6f82b6755a2ffbce07e3974e412b43e88fe954ae9",
        "name": "Natural Earth · major roads", "tolerance": 1.6,
    },
    "rail": {
        "file": "railroads.zip", "version": "4.1.0", "source": "railroads",
        "sha256": "0bce64d1bb7ce1178810f0a341322b0459acb0689a61016259ef38f75abed0a4",
        "name": "Natural Earth · railways", "tolerance": 1.35,
    },
}


def selected(record, layer):
    if layer == "roads":
        return (record["featurecla"] == "Road" and record["scalerank"] <= 5 and
                record["type"] in {"Major Highway", "Secondary Highway", "Road"})
    return record["featurecla"] == "Railroad" and record["scalerank"] <= 6


def extract_lines(path, layer, land, tolerance):
    result = []
    with shapefile.Reader(str(path)) as reader:
        for item in reader.iterShapeRecords(bbox=(WEST, SOUTH, EAST, NORTH)):
            if not item.shape.shapeType or not selected(item.record, layer):
                continue
            projected = project_geometry(shape(item.shape.__geo_interface__))
            # Generalise first, then cut against the atlas shoreline. Preserve
            # small links at junctions and remove sub-kilometre coastal fragments.
            clipped = projected.simplify(tolerance).intersection(land)
            for line in features(clipped, "LineString"):
                if line.length >= 0.5:
                    result.append([[round(x, 2), round(y, 2)] for x, y in line.coords])
    return result


def validate(geometry, land):
    rounding_margin = land.buffer(0.02)
    for key in ("roads", "rail"):
        lines = [LineString(points) for points in geometry[key]]
        assert len(lines) > 50, f"Unexpectedly few {key} records"
        assert all(rounding_margin.covers(line) for line in lines), f"Offshore {key} geometry"
        network = unary_union(lines)
        for name, coordinates in {
            "Perth": (115.86, -31.95), "Adelaide": (138.60, -34.93),
            "Sydney": (151.21, -33.87), "Melbourne": (144.96, -37.81),
            "Brisbane": (153.02, -27.47),
        }.items():
            distance = Point(*project(*coordinates)).distance(network)
            assert distance < 32, f"{key} missing near {name}: {distance:.1f} km"
    # At this rank the freight/passenger network across the Nullarbor and the
    # Stuart Highway near Alice Springs should both survive the national filter.
    assert unary_union([LineString(p) for p in geometry["roads"]]).distance(Point(*project(133.88, -23.70))) < 25
    assert unary_union([LineString(p) for p in geometry["rail"]]).distance(Point(*project(129.00, -30.85))) < 40


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, default=Path(tempfile.gettempdir()) / "australia-civ-geography")
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    downloads = Downloads(args.cache, False)
    world = OUTPUT / "world.json"
    rings = json.loads(world.read_text())["coast"]
    land = unary_union([Polygon(coords).buffer(0) for coords in rings])
    geometry, inputs, sources = {}, [], []

    for layer, spec in LAYERS.items():
        url = f"https://naturalearth.s3.amazonaws.com/10m_cultural/ne_10m_{spec['source']}.zip"
        if args.offline:
            path = args.cache / spec["file"]
            if not path.exists():
                raise FileNotFoundError(f"Offline rebuild requires {path}")
        else:
            path = downloads.get(spec["file"], url)
        if Downloads.sha256(path) != spec["sha256"]:
            raise ValueError(f"{path} differs from the recorded Natural Earth release")
        geometry[layer] = extract_lines(path, layer, land, spec["tolerance"])
        inputs.append({"file": spec["file"], "url": url, "version": spec["version"], "sha256": spec["sha256"]})
        sources.append({"name": spec["name"], "url": f"https://www.naturalearthdata.com/downloads/10m-cultural-vectors/{spec['source']}/",
                        "detail": f"Natural Earth 1:10 million, version {spec['version']}. Public domain. Selected and simplified for the Australian atlas. Historical cartographic inventory; operating status and traffic are outside its scope."})

    validate(geometry, land)
    geometry.update({
        "sources": sources,
        "method": "Roads use Natural Earth scale ranks 3–5 and the major highway, secondary highway or road classes. Rail uses mapped railways through rank 6. Tolerances are 1.6 km for roads and 1.35 km for rail. The lines are projected into the atlas Albers frame, clipped to its coastline and rounded to 0.01 km. Coastal fragments below 0.5 km are omitted. The overlay is generalised and includes historical alignments.",
        "inputs": inputs, "coastSource": {"file": "world.json", "sha256": Downloads.sha256(world)},
    })
    out = OUTPUT / "transport.json"
    out.write_text(json.dumps(geometry, separators=(",", ":"), ensure_ascii=False) + "\n")
    print(f"{len(geometry['roads'])} road segments and {len(geometry['rail'])} rail segments, {out.stat().st_size:,} bytes.")


if __name__ == "__main__":
    main()
