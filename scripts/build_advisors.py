#!/usr/bin/env python3
"""Build the native advisors' column-oriented SA2 table from the bundled ABS extracts."""
import hashlib
import json
from pathlib import Path
import sys

from shapely.geometry import Polygon

sys.dont_write_bytecode = True
from build_world import OUTPUT, project

TARGET = OUTPUT.parent / "game-data" / "counties.json"
POPULATION = "abs_population"
CENSUS = "abs_census"
FIELDS = [
    ("geoid", "SA2 code", "text", "", "Geography", POPULATION, "ABS 2021 SA2 code.", None),
    ("name", "Statistical area", "text", "", "Geography", POPULATION, "2021 Statistical Area Level 2.", None),
    ("state", "State or territory", "text", "", "Geography", POPULATION, "State or territory containing this SA2.", None),
    ("population", "Population", "int", "people", "People", POPULATION, "Estimated resident population at 30 June 2025.", None),
    ("population_prev", "Population in 2024", "int", "people", "People", POPULATION, "Estimated resident population at 30 June 2024.", None),
    ("change", "Population change", "int", "people", "People", POPULATION, "Change in estimated residents from June 2024 to June 2025.", None),
    ("growth", "Annual growth", "signed", "annual change", "People", POPULATION, "ABS population growth from June 2024 to June 2025.", "growth"),
    ("density", "Population density", "float", "people/km²", "People", POPULATION, "Residents per square kilometre at 30 June 2025.", "density"),
    ("income", "Household income", "aud", "AUD/week", "Households", CENSUS, "Median total weekly household income in 2021.", "income"),
    ("rent", "Weekly rent", "aud", "AUD/week", "Households", CENSUS, "Median weekly rent for rented occupied private dwellings in 2021, excluding rent-free dwellings.", "rent"),
    ("median_age", "Median age", "years", "years", "People", CENSUS, "Median age of residents at the 2021 Census.", "age"),
]
STATE = ["NSW", "VIC", "QLD", "SA", "WA", "TAS", "NT", "ACT"]


def main():
    pop = json.loads((OUTPUT / "population.json").read_text())
    census = json.loads((OUTPUT / "census.json").read_text())
    world = json.loads((TARGET.parent / "world.json").read_text())
    ox, oy = world["au"]["offset"]
    rows, locations = [], []
    for expected, area in zip(world["counties"], pop["areas"], strict=True):
        assert expected["geoid"] == area["id"]
        c = census["areas"].get(area["id"], {})
        old, new, growth = area["populationPrevious"], area["population"], area["growth"]
        rows.append([area["id"], area["name"], STATE[int(area["id"][0])-1], new, old,
                     new-old if old is not None and new is not None else None,
                     round(growth / 100, 6) if growth is not None else None, area["density"],
                     c.get("income"), c.get("rent"), c.get("age")])
        # Keep a point within the underlying SA2 for camera navigation even when it
        # is much smaller than one continental hex.
        region = Polygon()
        for ring in area["rings"]:
            if len(ring) >= 3:
                region = region.symmetric_difference(Polygon(ring).buffer(0))
        pt = region.representative_point()
        x, y = project(pt.x, pt.y)
        locations.append([round(x+ox, 2), round(y+oy, 2)])
    fields = [{"key": k, "label": label, "format": fmt, "unit": unit, "group": group, "source": src,
               "description": desc, "lens": lens, "higher_is": "neutral"} for k,label,fmt,unit,group,src,desc,lens in FIELDS]
    sources = [{"id": POPULATION, "title": "Regional population", "publisher": "Australian Bureau of Statistics",
                "vintage": "2024–25", "homepage": pop["source"]},
               {"id": CENSUS, "title": "2021 Census General Community Profile, G02",
                "publisher": "Australian Bureau of Statistics", "vintage": "2021", "homepage": census["source"]}]
    result = {"vintage": "2021 Census and 2024–25 Regional Population", "fields": fields,
              "columns": [f[0] for f in FIELDS], "rows": rows, "locations": locations, "sources": sources,
              "inputs": [{"file": "data/"+n, "sha256": hashlib.sha256((OUTPUT/n).read_bytes()).hexdigest()}
                         for n in ["population.json","census.json"]]}
    assert all(len(row)==len(fields) for row in rows) and len(rows)==2450
    TARGET.write_text(json.dumps(result, ensure_ascii=False, separators=(",", ":"), allow_nan=False)+"\n")
    print(f"{len(rows):,} SA2 rows, {len(fields)} fields, {TARGET.stat().st_size:,} bytes.")


if __name__ == "__main__":
    main()
