"""Build city workforce yields from the ABS 2021 Census General Community Profile G54."""
import argparse
import csv
import hashlib
import io
import json
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

from build_places import BASE, fetch

SOURCE = "https://www.abs.gov.au/census/find-census-data/datapacks?release=2021&product=GCP&geography=SUA&header=S"
DOWNLOAD = "https://www.abs.gov.au/census/find-census-data/datapacks/download/2021_GCP_SUA_for_AUS_short-header.zip"
GROUPS = {
    "food": {
        "P_Ag_For_Fshg_Tot": "Agriculture, forestry and fishing",
    },
    "production": {
        "P_Mining_Tot": "Mining", "P_Manufact_Tot": "Manufacturing",
        "P_El_Gas_Wt_Waste_Tot": "Electricity, gas, water and waste services", "P_Constru_Tot": "Construction",
    },
    "knowledge": {
        "P_Pro_scien_tec_Tot": "Professional, scientific and technical services",
        "P_Educ_trng_Tot": "Education and training",
    },
    "culture": {
        "P_Art_recn_Tot": "Arts and recreation services",
    },
    "commerce": {
        "P_WhlesaleTde_Tot": "Wholesale trade", "P_RetTde_Tot": "Retail trade",
        "P_Fin_Insur_Tot": "Financial and insurance services",
    },
}


def census_area_codes(pack):
    """Read the ABS-supplied SUA name to code concordance inside the DataPack."""
    metadata = next(path for path in pack.namelist() if "geog_desc" in path and path.endswith(".xlsx"))
    with zipfile.ZipFile(io.BytesIO(pack.read(metadata))) as workbook:
        shared = ET.fromstring(workbook.read("xl/sharedStrings.xml"))
        strings = ["".join(t.text or "" for t in cell.findall(".//{*}t")) for cell in shared]
        relationships = ET.fromstring(workbook.read("xl/_rels/workbook.xml.rels"))
        targets = {r.get("Id"): r.get("Target") for r in relationships}
        spreadsheet = ET.fromstring(workbook.read("xl/workbook.xml"))
        sheet = next(s for s in spreadsheet.findall(".//{*}sheet") if s.get("name") == "2021_ASGS_SUA_Structures")
        rel = sheet.get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id")
        geographies = ET.fromstring(workbook.read("xl/" + targets[rel]))
    names = {}
    for row in geographies.findall(".//{*}row"):
        values = []
        for cell in row.findall("{*}c")[:4]:
            value = cell.findtext("{*}v")
            values.append(strings[int(value)] if cell.get("t") == "s" else value)
        if values and values[0] == "SUA":
            _, code, _, name = values
            names[name] = code
    return names


def build(cache):
    source_file = fetch(cache, "auciv-sua-census.zip", DOWNLOAD)
    with zipfile.ZipFile(source_file) as pack:
        names = census_area_codes(pack)
        c_path = next(path for path in pack.namelist() if path.endswith("G54C_AUST_SUA.csv"))
        records = csv.DictReader(io.StringIO(pack.read(c_path).decode("utf-8-sig")))
        people = {row["SUA_CODE_2021"]: row for row in records}
    fields = [field for columns in GROUPS.values() for field in columns]
    assert len(fields) == len(set(fields))
    cities = {}
    area_codes = {}
    places = json.loads((BASE / "dist/data/places.json").read_text())
    for place in places:
        if place["kind"] != "city":
            continue
        area = place["populationArea"]
        code = names.get(area)
        if code is None:
            raise ValueError(f"Review the SUA geography for {place['name']} ({area})")
        record = people[code]
        values = {}
        for group, columns in GROUPS.items():
            if all(record[field].strip().isdigit() for field in columns):
                values[group] = sum(int(record[field]) for field in columns)
        if values:
            cities[place["id"]] = values
            area_codes[place["id"]] = code
    output = {
        "source": SOURCE, "sourceName": "Australian Bureau of Statistics", "year": 2021,
        "geography": "2021 Significant Urban Area (SUA), usual residence", "unit": "employed residents",
        "table": "G54 · Industry of employment by age by sex",
        "method": (
            "Each yield counts residents aged 15 or over by the industry of their main job in the week before "
            "the 2021 Census. Groups sum selected, distinct ANZSIC divisions. Other industries are omitted. "
            "ABS applies small random adjustments to published counts to protect privacy."
        ),
        "groups": {key: " · ".join(columns.values()) for key, columns in GROUPS.items()},
        "cities": cities, "areaCodes": area_codes, "download": DOWNLOAD,
        "sha256": hashlib.sha256(source_file.read_bytes()).hexdigest(),
        "licence": "© Commonwealth of Australia, Australian Bureau of Statistics. CC BY 4.0. Industry groups combined for this atlas.",
        "licenceUrl": "https://creativecommons.org/licenses/by/4.0/",
    }
    (BASE / "dist/data/yields.json").write_text(json.dumps(output, indent=2, ensure_ascii=False) + "\n")
    print(f"Wrote 2021 Census employment yields for {len(cities)} cities.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, required=True)
    cache_dir = parser.parse_args().cache
    cache_dir.mkdir(parents=True, exist_ok=True)
    build(cache_dir)
