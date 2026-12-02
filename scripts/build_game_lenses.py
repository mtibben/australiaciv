"""Build the original viewer's dense lens arrays from Australian observations."""
import json
import os
from pathlib import Path
from bushfires import land_shares

DIST = Path(__file__).resolve().parents[1] / "dist"
load = lambda path: json.loads((DIST / path).read_text())
world = load("game-data/world.json")
stats = load("game-data/tile-stats.json")
census = load("data/census.json")["areas"]

warm = ["#21183c", "#603981", "#ac5483", "#e18961", "#ffd573", "#fff2b6"]
green = ["#46304f", "#795772", "#b99a76", "#c3bc77", "#92c487", "#4fa59b"]
blue = ["#272441", "#463e6c", "#627b9b", "#69a4aa", "#a9d9be", "#e5edbd"]
groups = [{"id": "people", "name": "People"}, {"id": "prosperity", "name": "Households"}, {"id": "terrain", "name": "Landscape"}]
lenses = []

def add(key, group, name, icon, unit, fmt, domain, ramp, desc, source, values, scale="linear"):
    lenses.append(dict(id=key, group=group, name=name, icon=icon, unit=unit, format=fmt,
                       domain=domain, ramp=ramp, description=desc, source=source, values=values,
                       higher_is="neutral", scale=scale))
    return lenses[-1]

add("density", "people", "Population density", "l-people", "people / km²", "int", [0.1,3000], warm,
    "Estimated residents per square kilometre of mapped land in each hex, June 2025.",
    "abs_population", stats["density"], "log")
add("growth", "people", "Population growth", "l-growth", "annual change", "pct", [-0.025,0.06], green,
    "Change in estimated hex residents from June 2024 to June 2025. No value where the 2024 estimate was zero.",
    "abs_population", [round(v / 100, 6) if v is not None else None for v in stats["growth"]])

for key, name, icon, unit, fmt, domain, description in [
    ("age", "Median age", "l-age", "years", "years", [27,54], "Median age of usual residents"),
    ("income", "Household income", "l-income", "AUD / week", "aud", [800,2800], "Median weekly household income"),
    ("rent", "Weekly rent", "l-home", "AUD / week", "aud", [150,650], "Median weekly rent"),
]:
    values = [census[world["counties"][idx]["geoid"]][key] if idx is not None else None
              for idx in stats["dominantSA2"]]
    add(key, "people" if key == "age" else "prosperity", name, icon, unit, fmt, domain, blue,
        description + " at the 2021 Census for the statistical area contributing the most 2025 residents to this hex.",
        "abs_census", values)
add("elevation","terrain","Elevation","terrain","m","int",[0,1600],["#609375","#aec188","#dbc581","#bf845d","#f2e0c6"],
    "Mean sampled elevation above sea level within each land hex.","terrain_tiles",[v if o>=0 else None for v,o in zip(world["elev"],world["owner"])])
fire = add("bushfires", "terrain", "Bushfire history", "l-bushfire", "share of mapped land", "pct", [0, 1],
           ["#ddd8bd", "#e6b57a", "#d9874c", "#b45635", "#80352e", "#50232a"],
           "Land inside a recorded bushfire boundary, July 2020 to June 2025.",
           "ga_bushfires", land_shares(world, os.environ.get("ATLAS_DATA_CACHE", "/tmp/australia-civ-data")))
fire["note"] = "0% means no bushfire was recorded here. Prescribed burns and fires of unknown type are excluded."
for key,field,title,icon in [("forests","forest","Forest cover","l-forest"),("farmland","crop","Cropland","l-farmland"),("wetlands","wetland","Wetlands","terrain")]:
    values = [round(v/100,3) if o>=0 and v is not None else None for v,o in zip(world["pct"][field],world["owner"])]
    add(key,"terrain",title,icon,"share of sampled land","pct",[0,1],blue if key=="wetlands" else green,
        "Share of land samples in this hex classified as "+title.lower()+" by the vegetation and land-use layers.","abares" if key=="farmland" else "nvis",values)
(DIST/"game-data/lenses.json").write_text(json.dumps({"vintage":"ABS 2025 population and 2021 Census","groups":groups,"lenses":lenses},separators=(",",":")))
