"""Check structural and geographic invariants on the files actually served."""
import hashlib
import json
import math
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "dist" / "data"


def read(name):
    return json.loads((DATA / f"{name}.json").read_text())


def contains(point, rings):
    x, y = point
    inside = False
    for ring in rings:
        for (x1, y1), (x2, y2) in zip(ring, ring[1:]):
            if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
                inside = not inside
    return inside


def main():
    world = read("world")
    places = read("places")
    pop = read("population")
    census = read("census")
    workforce = read("yields")
    transport = read("transport")
    jurisdictions = {"WA", "SA", "NT", "QLD", "NSW", "ACT", "VIC", "TAS"}
    tiles = world["tiles"]
    assert jurisdictions.issubset({t["state"] for t in tiles})
    assert len({(t["x"], t["y"]) for t in tiles}) == len(tiles)
    assert all(t["elevation"] is None or math.isfinite(t["elevation"]) for t in tiles)
    assert len({p["id"] for p in places}) == len(places)
    capitals = [p for p in places if p.get("capital")]
    assert {p["state"] for p in capitals} == jurisdictions and len(capitals) == 8
    assert all(p["source"].startswith("https://") and p["sourceName"] for p in places)
    areas = pop["areas"]
    assert len(areas) == len({a["id"] for a in areas})
    assert set(census["areas"]) == {a["id"] for a in areas}
    for place in capitals:
        lon, lat = place["lon"], place["lat"]
        candidates = [a for a in areas if a["bbox"][0] <= lon <= a["bbox"][2]
                      and a["bbox"][1] <= lat <= a["bbox"][3]]
        assert sum(contains((lon, lat), a["rings"]) for a in candidates) == 1, place["name"]
    assert {p["id"] for p in places if p["kind"] == "city"} == set(workforce["cities"])
    for counts in workforce["cities"].values():
        assert counts.keys() == workforce["groups"].keys()
        assert all(isinstance(value, int) and value >= 0 for value in counts.values())
    for measures in census["areas"].values():
        assert measures.keys() == {"age", "income", "rent"}
        assert all(x is None or (math.isfinite(x) and x >= 0) for x in measures.values())
    assert transport["coastSource"]["sha256"] == hashlib.sha256((DATA / "world.json").read_bytes()).hexdigest()
    assert all(len(line) >= 2 for key in ("roads", "rail") for line in transport[key])
    print(f"Verified {len(tiles):,} hexes, {len(places)} places, {len(areas):,} statistical areas, "
          f"{len(workforce['cities'])} city workforce profiles, and the transport coastline hash.")


def check_game():
    game = DATA.parent / "game-data"
    def native(name):
        return json.loads((game / (name + ".json")).read_text())
    world, cities, states, nation = [native(k) for k in ("world","cities","states","nation")]
    assert world["grid"]["radius"] == read("world")["radius"] == 20
    size = world["grid"]["cols"] * world["grid"]["rows"]
    assert all(len(world[key]) == size for key in ("owner","county","relief","elev","cover","water"))
    lenses = {l["id"]: l for l in native("lenses")["lenses"]}
    assert all(len(l["values"]) == size for l in lenses.values())
    assert len(cities) == len({c["id"] for c in cities}) == len({c["cell"] for c in cities})
    assert [s["abbr"] for s in states] == [s["abbr"] for s in world["states"]]
    assert all(-1 <= idx < len(world["counties"]) for idx in world["county"])
    assert [a["geoid"] for a in world["counties"]] == [a["id"] for a in read("population")["areas"]]
    assert sum(s["population"] for s in states) == 27608641
    assert nation["nation"]["population"] == 27613654
    assert all(y["unit"] == "workers" for y in nation["yields"])
    sources = {s["id"] for s in native("sources")}
    assert all(l["source"] in sources for l in lenses.values())
    fire = lenses["bushfires"]
    assert fire["group"] == "terrain" and fire["format"] == "pct" and fire["domain"] == [0, 1]
    assert all((v is not None and 0 <= v <= 1) if owner >= 0 else v is None
               for owner, v in zip(world["owner"], fire["values"]))
    # The Grampians hex includes the 2024–25 fire. A misplaced grid or missing
    # state layer would markedly change its recorded land share.
    assert 0.64 < fire["values"][35289] < 0.68
    stats = native("tile-stats")
    landscapes = [world["au"]["biomes"][code] for code in world["au"]["biome"]]
    suburban = {i for i, name in enumerate(landscapes) if name == "suburban"}
    assert all(world["cover"][i] == 9 and not world["water"][i] for i in suburban)
    # These actual housing hexes exercise flat, rolling and foothill terrain.
    for area, relief in (("Hoppers Crossing - North", 0), ("Cranbourne North - East", 1), ("One Tree Hill", 2)):
        assert any(world["counties"][world["county"][i]]["name"] == area and world["relief"][i] == relief
                   for i in suburban), area
    for key in ("population", "populationPrevious", "growth", "density", "landKm2", "dominantSA2"):
        assert len(stats[key]) == size
    assert lenses["density"]["values"] == stats["density"]
    assert lenses["growth"]["values"] == [round(g / 100, 6) if g is not None else None for g in stats["growth"]]
    census = read("census")["areas"]
    for key in ("age", "income", "rent"):
        assert lenses[key]["values"] == [
            census[world["counties"][idx]["geoid"]][key] if idx is not None else None
            for idx in stats["dominantSA2"]]
    footprint_cells = set()
    for c in cities:
        footprint = set(c["footprint"])
        assert c["cell"] in footprint and footprint.isdisjoint(footprint_cells)
        assert all(world["owner"][i] >= 0 and not world["water"][i] for i in footprint)
        footprint_cells.update(footprint)
    for key, year in (("population", stats["year"]), ("populationPrevious", stats["previousYear"])):
        series = stats[key]
        assert all((n is not None) == (owner >= 0) for n, owner in zip(series, world["owner"]))
        ledger = stats["meta"]["conservation"][str(year)]
        assert sum(n for n in series if n is not None) == ledger["onMap"]
        assert ledger["onMap"] + ledger["offshore"] == ledger["benchmark"]
    citizens, districts = native("citizens"), native("districts")
    for city in cities:
        assert all(math.isfinite(city[k]) for k in ("lon","lat","x","y"))
        assert city["id"] in districts["cities"]
        for row, figures in citizens["figures"].items():
            assert sum(citizens["cities"][city["id"]][row]["figures"].values()) == figures
    resources, infra, wonders = native("resources"), native("infrastructure"), native("wonders")
    for feature in resources["items"] + infra["ports"] + infra["airports"] + wonders["wonders"]:
        assert all(math.isfinite(feature[k]) for k in ("x","y","lon","lat"))
        assert 0 <= feature["cell"] < size
    print(f"Verified {size:,} game cells, {len(cities)} urban areas and city profiles, "
          f"{len(resources['items'])} resources and {len(wonders['wonders'])} landmarks.")

if __name__ == "__main__":
    main()
    check_game()
