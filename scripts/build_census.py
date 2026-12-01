"""Build comparable SA2 Census medians and check ambiguous zeros against related Census tables."""
import argparse
import csv
import hashlib
import io
import json
import zipfile
from pathlib import Path

from build_places import BASE, fetch

SOURCE = "https://www.abs.gov.au/census/find-census-data/datapacks?release=2021&product=GCP&geography=SA2&header=S"
DOWNLOAD = "https://www.abs.gov.au/census/find-census-data/datapacks/download/2021_GCP_SA2_for_AUS_short-header.zip"
FIELDS = {"age": "Median_age_persons", "income": "Median_tot_hhd_inc_weekly", "rent": "Median_rent_weekly"}


def read_table(pack, table):
    filename = next(path for path in pack.namelist() if path.endswith(f"_{table}_AUST_SA2.csv"))
    reader = csv.DictReader(io.StringIO(pack.read(filename).decode("utf-8-sig")))
    rows = {}
    for row in reader:
        code = row["SA2_CODE_2021"]
        if code in rows:
            raise ValueError(f"Duplicate area {code} in {table}")
        rows[code] = row
    return rows


def median(key, raw, code, age, households, rent):
    if raw.strip().lower() in {"", "..", "n/a", "np", "n.p.", "na"}:
        return None
    value = int(raw)
    if value != 0:
        return value
    if key == "age":
        applicable = int(age[code]["Tot_P_P"])
    elif key == "income":
        applicable = int(households[code]["Tot_Tot"])
    else:
        # G40 bands run from $1–74 to $950+, excluding unstated rent.
        applicable = sum(int(count) for field, count in rent[code].items()
                         if field.startswith("R_") and field.endswith("_Tot"))
    if applicable == 0:
        return None
    if key == "rent" and code == "702011053":
        # Tanami's headline median is zero, but G40 publishes hundreds of positive rents.
        return None
    raise ValueError(f"Review a zero {key} median for {code} with applicable cases before publishing")


def build(cache):
    pack_path = fetch(cache, "auciv-sa2-census.zip", DOWNLOAD)
    with zipfile.ZipFile(pack_path) as pack:
        g02 = read_table(pack, "G02")
        g01, g33, g40 = (read_table(pack, name) for name in ("G01", "G33", "G40"))
    mapped = json.loads((BASE / "dist/data/population.json").read_text())["areas"]
    areas = {}
    for area in mapped:
        code = area["id"]
        row = g02.get(code)
        areas[code] = {
            name: median(name, row[field], code, g01, g33, g40) if row else None
            for name, field in FIELDS.items()
        }
    assert {code[0] for code in areas} == set("12345678")
    assert areas["101021007"] == {"income": 1429, "rent": 330, "age": 51}, "Recheck ABS Braidwood QuickStats"
    assert areas["103031075"] == {"income": None, "rent": None, "age": None}
    assert areas["702011053"]["rent"] is None
    output = {
        "year": 2021, "source": SOURCE, "sourceName": "Australian Bureau of Statistics",
        "geography": "Statistical Area Level 2 (SA2), 2021 boundaries", "table": "G02 · Selected medians and averages",
        "method": "2021 Census medians for each SA2. Income is weekly household income in Australian dollars, rent is weekly rent in Australian dollars for rented occupied dwellings, and age is the median age of residents in years. Rent-free dwellings are excluded. A missing median is displayed as unavailable.",
        "metrics": {
            "income": "Median total household income per week, in 2021 Australian dollars",
            "rent": "Median weekly rent for rented occupied private dwellings, in 2021 Australian dollars",
            "age": "Median age of residents in years",
        },
        "missing": "Zeros without applicable people, households or recorded rent bands are omitted. Tanami's zero rent median conflicts with its G40 rent bands and is also omitted.",
        "areas": areas, "download": DOWNLOAD, "sha256": hashlib.sha256(pack_path.read_bytes()).hexdigest(),
        "licence": "© Commonwealth of Australia, Australian Bureau of Statistics. CC BY 4.0. Data selected and reformatted.",
        "licenceUrl": "https://creativecommons.org/licenses/by/4.0/",
    }
    path = BASE / "dist/data/census.json"
    path.write_text(json.dumps(output, ensure_ascii=False, separators=(",", ":")) + "\n")
    for metric in FIELDS:
        count = sum(a[metric] is not None for a in areas.values())
        print(f"{metric}: {count:,} of {len(areas):,} areas with usable observations")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, required=True)
    cache_dir = parser.parse_args().cache
    cache_dir.mkdir(parents=True, exist_ok=True)
    build(cache_dir)
