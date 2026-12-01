"""Rebuild dist/data/population.json from ABS. Uses Python 3's standard library."""
import argparse
import json
import urllib.parse
import urllib.request
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
SERVICE = "https://geo.abs.gov.au/arcgis/rest/services/Hosted/SA2_Regional_Population_2025/FeatureServer/3"
SOURCE = "https://www.abs.gov.au/statistics/people/population/regional-population/2024-25"
REGION_ID = "sa2_code_2021"


def get_page(cache, series, offset):
    cache_file = cache / f"auciv-{series}-{offset}.json"
    if not cache_file.exists():
        fields = (
            [REGION_ID, "sa2_name_2021", "erp_2025", "pop_density_2025_people_per_km2", "area_km2"]
            if series == "pop" else
            [REGION_ID, "erp_2024", "erp_2025", "erp_change_per_cent_2024_25"]
        )
        params = {
            "where": "state_code_2021 < '9'", "outFields": ",".join(fields),
            "orderByFields": "objectid", "resultRecordCount": 500,
            "returnGeometry": str(series == "pop").lower(), "resultOffset": offset, "f": "json"
        }
        if series == "pop":
            params.update(outSR=4326, geometryPrecision=4, maxAllowableOffset=0.002)
        url = SERVICE + "/query?" + urllib.parse.urlencode(params)
        with urllib.request.urlopen(url, timeout=150) as response:
            raw = response.read()
        if "features" not in json.loads(raw):
            raise RuntimeError(f"ABS query failed for {series} at offset {offset}")
        cache_file.write_bytes(raw)
    return json.loads(cache_file.read_text())["features"]


def build(cache):
    areas = []
    offset = 0
    while True:
        spatial = get_page(cache, "pop", offset)
        growth = {f["attributes"][REGION_ID]: f["attributes"] for f in get_page(cache, "growth", offset)}
        for feature in spatial:
            values = feature["attributes"]
            ident = values[REGION_ID]
            change = growth[ident]
            if change["erp_2025"] != values["erp_2025"]:
                raise ValueError(f"ABS releases disagree at {ident}")
            rings = feature["geometry"]["rings"]
            points = [point for ring in rings for point in ring]
            xs, ys = zip(*points)
            areas.append({
                "id": ident, "name": values["sa2_name_2021"], "population": values["erp_2025"],
                "density": values["pop_density_2025_people_per_km2"],
                "populationPrevious": change["erp_2024"],
                "growth": change["erp_change_per_cent_2024_25"] if change["erp_2024"] else None,
                "rings": rings, "bbox": [min(xs), min(ys), max(xs), max(ys)]
            })
        if len(spatial) < 500:
            break
        offset += 500
    assert len(areas) == len({a["id"] for a in areas})
    assert len(areas) == 2450, "Check a changed ABS release before publishing"
    assert {a["id"][0] for a in areas} == set("12345678")
    assert all(len(ring) >= 4 and ring[0] == ring[-1] for a in areas for ring in a["rings"])
    data = {
        "source": SOURCE, "sourceName": "Australian Bureau of Statistics", "year": 2025,
        "unit": "people/km²", "geography": "Statistical Area Level 2 (SA2), 2021 boundaries",
        "method": "Each area carries its ABS estimated resident population and mean population density at 30 June 2025. Growth is the ABS percentage change from 30 June 2024 to 30 June 2025. Estimates for 2025 were preliminary in this release. The eight mapped states and territories are included. Boundaries are generalised to 0.002 degrees for display.",
        "growthStartYear": 2024, "growthEndYear": 2025, "growthUnit": "%",
        "licence": "© Commonwealth of Australia, Australian Bureau of Statistics. CC BY 4.0. Boundaries generalised and data reformatted.",
        "licenceUrl": "https://creativecommons.org/licenses/by/4.0/", "service": SERVICE, "areas": areas
    }
    output = BASE / "dist/data/population.json"
    output.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n")
    print(f"Wrote {len(areas):,} Statistical Areas Level 2 ({output.stat().st_size:,} bytes).")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, required=True, help="Directory for ABS source responses")
    cache_dir = parser.parse_args().cache
    cache_dir.mkdir(exist_ok=True, parents=True)
    build(cache_dir)
