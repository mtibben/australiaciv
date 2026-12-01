"""Build the original viewer's dense lens arrays from Australian observations."""
import json
from pathlib import Path

DIST = Path(__file__).resolve().parents[1] / "dist"
load = lambda path: json.loads((DIST / path).read_text())
world = load("game-data/world.json")
pop = load("data/population.json")["areas"]
census = load("data/census.json")["areas"]
assert [area["id"] for area in pop] == [area["geoid"] for area in world["counties"]]
warm = ["#21183c", "#603981", "#ac5483", "#e18961", "#ffd573", "#fff2b6"]
green = ["#46304f", "#795772", "#b99a76", "#c3bc77", "#92c487", "#4fa59b"]
blue = ["#272441", "#463e6c", "#627b9b", "#69a4aa", "#a9d9be", "#e5edbd"]
groups = [{"id": "people", "name": "People"}, {"id": "prosperity", "name": "Households"}, {"id": "terrain", "name": "Landscape"}]
lenses = []

def add(key, group, name, icon, unit, fmt, domain, ramp, desc, source, values, scale="linear"):
    lenses.append(dict(id=key, group=group, name=name, icon=icon, unit=unit, format=fmt,
                       domain=domain, ramp=ramp, description=desc, source=source, values=values,
                       higher_is="neutral", scale=scale))

for key, name, icon, unit, fmt, domain, colors, source, description in [
    ("density","Population density","l-people","people / km²","int",[0.1,3000],warm,"abs_population","Residents per square kilometre in each Statistical Area Level 2, June 2025."),
    ("growth","Population growth","l-growth","annual change","pct",[-0.025,0.06],green,"abs_population","Percentage change in estimated resident population from June 2024 to June 2025."),
    ("age","Median age","l-age","years","years",[27,54],blue,"abs_census","Median age of usual residents at the 2021 Census."),
    ("income","Household income","l-income","AUD / week","aud",[800,2800],green,"abs_census","Median weekly household income in Australian dollars, 2021 Census."),
    ("rent","Weekly rent","l-home","AUD / week","aud",[150,650],warm,"abs_census","Median weekly rent paid by renting households in Australian dollars, 2021 Census."),
]:
    values = []
    for idx in world["county"]:
        a = pop[idx] if idx >= 0 else {}
        val = a.get(key) if key in ("density", "growth") else census.get(a.get("id"),{}).get(key)
        values.append(round(val/100,5) if key=="growth" and val is not None else val)
    add(key, "prosperity" if key in ("income","rent") else "people", name, icon, unit, fmt, domain, colors, description, source, values, "log" if key=="density" else "linear")
add("elevation","terrain","Elevation","terrain","m","int",[0,1600],["#609375","#aec188","#dbc581","#bf845d","#f2e0c6"],
    "Mean sampled elevation above sea level within each land hex.","terrain_tiles",[v if o>=0 else None for v,o in zip(world["elev"],world["owner"])])
for key,field,title,icon in [("forests","forest","Forest cover","l-forest"),("farmland","crop","Cropland","l-farmland"),("wetlands","wetland","Wetlands","terrain")]:
    values = [round(v/100,3) if o>=0 and v is not None else None for v,o in zip(world["pct"][field],world["owner"])]
    add(key,"terrain",title,icon,"share of sampled land","pct",[0,1],blue if key=="wetlands" else green,
        "Share of land samples in this hex classified as "+title.lower()+" by the vegetation and land-use layers.","abares" if key=="farmland" else "nvis",values)
(DIST/"game-data/lenses.json").write_text(json.dumps({"vintage":"ABS 2025 population and 2021 Census","groups":groups,"lenses":lenses},separators=(",",":")))
