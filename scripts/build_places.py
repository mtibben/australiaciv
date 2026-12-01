"""Build the atlas place catalogue from Natural Earth, ABS, UNESCO and Geoscience Australia.

Run with --cache PATH. Original field notes and selections are in this script.
"""
import argparse
import json
import re
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
ABS = "https://www.abs.gov.au/statistics/people/population/regional-population/2024-25"
TOWNS = "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/v5.1.2/geojson/ne_10m_populated_places_simple.geojson"
SUA = ABS + "/32180DS0004_2001-25.xlsx"
HERITAGE = ("https://data.unesco.org/api/explore/v2.1/catalog/datasets/whc001/records"
            "?limit=100&where=iso_codes%3D%27AU%27&select=name_en%2Cid_no%2Ccategory%2Cgeo_point_2d%2Cshort_description_en%2Ccoordinates%2Ccomponents_list")
MINES = ("https://services.ga.gov.au/gis/rest/services/AustralianOperatingMines/MapServer/0/query"
         "?where=1%3D1&outFields=*&returnGeometry=true&outSR=4326&f=json")
MINES_MAP = "https://doi.org/10.26186/150821"
STATE = {"Queensland": "QLD", "New South Wales": "NSW", "Australian Capital Territory": "ACT",
         "Victoria": "VIC", "Tasmania": "TAS", "South Australia": "SA", "Northern Territory": "NT",
         "Western Australia": "WA"}

# name | short geographic description | field note
CITIES = """
Sydney|Harbour city|Ferries connect the coves of Port Jackson with the city centre at Circular Quay.
Melbourne|City on the Yarra|The Yarra River runs through central Melbourne and meets Port Phillip to the west of the city.
Brisbane|River city|The Brisbane River loops through the Queensland capital before it reaches Moreton Bay.
Perth|Swan River city|The Swan River broadens into sheltered water beside the city before it flows to the Indian Ocean at Fremantle.
Adelaide|City on the plains|Adelaide sits between Gulf St Vincent and the Mount Lofty Ranges. A belt of parklands surrounds its city centre.
Hobart|Derwent estuary|The Derwent estuary brings deep water into Hobart beneath kunanyi / Mount Wellington.
Darwin|Top End harbour|Darwin Harbour opens into the Timor Sea. The tropical wet and dry seasons shape the city's year.
Canberra|National capital|Lake Burley Griffin separates the city centre from Parliament House. The urban area reaches across the ACT border to Queanbeyan.
Alice Springs|Red Centre|The usually dry Todd River runs through town and cuts through the MacDonnell Ranges at Heavitree Gap.
Broome|Kimberley coast|Broome occupies a peninsula between Roebuck Bay and the Indian Ocean. Cable Beach follows its western shore.
Cairns|Tropical north|Trinity Inlet shelters the city on Queensland's wet tropical coast. Offshore reefs and the forested escarpment lie on either side.
Townsville|Coral Sea port|Castle Hill rises behind the city. Across Cleveland Bay, Magnetic Island sits close to the mainland.
Mount Isa|North-west Queensland|The Leichhardt River runs through a mining city in Queensland's inland ranges.
Rockhampton|Fitzroy River|Central Queensland's Fitzroy River passes through the city on its way to Keppel Bay.
Mackay|Pioneer Valley|The Pioneer River crosses sugar-growing country before reaching the Coral Sea at Mackay.
Gold Coast|Pacific coast|A long strip of urban beaches faces the Pacific. The ABS urban area extends into Tweed Heads in New South Wales.
Newcastle|Hunter estuary|The Hunter River meets the Pacific at Newcastle. The ABS urban area includes Maitland farther up the river.
Wollongong|Illawarra coast|The Illawarra escarpment and the Pacific confine Wollongong to a narrow coastal plain.
Dubbo|Western plains|The Macquarie River passes through this regional centre west of the Great Dividing Range.
Broken Hill|Barrier Ranges|Broken Hill grew around a ridge of silver, lead and zinc ore in the far west of New South Wales.
Wagga Wagga|Riverina|The Murrumbidgee bends through the city on its westward course across the Riverina.
Geelong|Corio Bay|Geelong faces Corio Bay on the western side of Port Phillip, near the entrance to the Bellarine Peninsula.
Ballarat|Victorian goldfields|Ballarat grew around goldfields on the uplands west of Melbourne.
Bendigo|Victorian goldfields|Bendigo Creek runs through one of the inland cities established on Victoria's goldfields.
Mildura|Murray River|The Murray River marks the state border here. Buronga, on the New South Wales bank, shares Mildura's urban area.
Port Augusta|Head of Spencer Gulf|The gulf narrows at Port Augusta, where road and rail routes diverge towards the west and the interior.
Port Lincoln|Eyre Peninsula|The harbour at Port Lincoln opens onto Boston Bay near the southern end of the Eyre Peninsula.
Mount Gambier|Limestone Coast|Volcanic craters sit beside the city, including the water-filled Blue Lake / Warwar.
Albany|Great Southern coast|Princess Royal Harbour shelters Albany inside King George Sound on Western Australia's southern coast.
Geraldton|Mid West coast|Geraldton faces the Indian Ocean at Champion Bay on the Mid West coast.
Port Hedland|Pilbara port|Tidal channels shelter a bulk-export harbour on the Pilbara coast.
Kalgoorlie|Eastern Goldfields|The Golden Mile ore belt lies beside Kalgoorlie and Boulder, the two centres of the ABS urban area.
Karratha|Pilbara coast|Karratha sits near the Burrup Peninsula and the islands of the Dampier Archipelago.
Launceston|Tamar Valley|The North Esk and South Esk meet at Launceston to form the Tamar estuary.
Devonport|Mersey estuary|The Mersey River divides the city as it enters Bass Strait on Tasmania's north coast.
""".strip()
CAPITALS = set("Sydney Melbourne Brisbane Perth Adelaide Hobart Darwin Canberra".split())
REGIONAL = {"Alice Springs", "Broome", "Cairns", "Townsville", "Mount Isa", "Port Augusta", "Kalgoorlie", "Broken Hill", "Launceston"}
URBAN_NAMES = {"Canberra": "Canberra - Queanbeyan", "Gold Coast": "Gold Coast - Tweed Heads",
               "Newcastle": "Newcastle - Maitland", "Mildura": "Mildura - Buronga", "Kalgoorlie": "Kalgoorlie - Boulder"}

# Use individual component coordinates for multi-part properties.
# UNESCO property ID | atlas label | state | component reference or * | subtype | note
WONDERS = """
154|Great Barrier Reef|QLD|*|Coral reef system|Reef platforms and coral cays rise from Queensland's continental shelf. The marker represents the World Heritage area, which stretches far beyond a single map tile.
1094|Purnululu|WA|*|Sandstone towers|Alternating dark and orange bands trace the rounded sandstone towers of the Bungle Bungle Range. Water has carved deep gorges between them.
1577|Budj Bim|VIC|1577-001|Gunditjmara cultural landscape|Gunditjmara people built channels, weirs and ponds in lava flows to harvest kooyang, or short-finned eels. The marker identifies the northern part of the cultural landscape.
1709|Murujuga|WA|*|Rock art landscape|Across the Burrup Peninsula and Dampier Archipelago, engraved boulders record generations of Aboriginal knowledge and continuing cultural practice.
147|Kakadu|NT|147quater-001|Living cultural landscape|Floodplains meet sandstone escarpments in Kakadu. Rock shelters preserve paintings made across generations by the people of this Country.
1369|Ningaloo Coast|WA|*|Fringing reef|At Ningaloo, a long coral reef follows the shore. Inland, groundwater has hollowed out a network of caves in limestone.
578|Shark Bay|WA|*|Seagrass and stromatolites|Shallow seagrass beds feed dugongs in Shark Bay. Microbial communities build layered stromatolites in its sheltered waters.
630|K’gari|QLD|*|Sand island|Rainforest grows on sand on K’gari. Freshwater lakes sit above the regional water table where organic matter seals the dune hollows.
917|Greater Blue Mountains|NSW|*|Eucalypt plateaux|Eucalypt forests extend from the plateaux into steep sandstone gorges. The altitude and soil gradients support many distinct forest communities.
167|Willandra Lakes|NSW|*|Ancient lake beds|Dry lake beds and crescent-shaped sand deposits preserve evidence of Ice Age climates and tens of thousands of years of Aboriginal occupation.
181|Tasmanian Wilderness|TAS|*|Glaciated highlands|Ice carved steep valleys across the Tasmanian highlands. Temperate rainforest shelters in the wetter country below.
166|Sydney Opera House|NSW|*|Harbour landmark|The concert halls stand beneath tiled roof shells on Bennelong Point. The building opened in 1973.
698|Riversleigh|QLD|698-001|Fossil mammal site|Fossil deposits at Riversleigh preserve ancient Australian mammals and show how their communities changed over geological time.
698|Naracoorte Caves|SA|698-006|Fossil mammal site|Caves beneath the Limestone Coast preserve the remains of animals that fell into them. The marker identifies Victoria Fossil Cave.
1306|Port Arthur|TAS|1306-008|Convict-era settlement|Buildings and archaeological remains on the Tasman Peninsula preserve part of Australia's nineteenth-century system of convict transportation.
486|Wet Tropics|QLD|486-001|Tropical rainforest|Rainforest follows the mountains near Queensland's north-east coast. Its long history is recorded in plant lineages that survive here today.
""".strip()
# Source label | display label | subtitle | note, from the 2025 map and operator references.
RESOURCES = """
Olympic Dam|Olympic Dam|Copper and uranium|Underground ore supplies copper, uranium, gold and silver at Olympic Dam near Roxby Downs.
Kalgoorlie (Super Pit)|Super Pit|Gold mine|The Fimiston open pit cuts into the Golden Mile beside Kalgoorlie-Boulder. The operation also includes underground workings.
Mount Tom Price|Mount Tom Price|Iron ore mine|This inland Pilbara mine is mapped as an iron ore operation in Geoscience Australia's 2025 inventory.
East Weipa|East Weipa|Bauxite mine|The mineral inventory records a bauxite operation on western Cape York near Weipa.
Groote Eylandt|Groote Eylandt|Manganese mine|Geoscience Australia maps manganese mining on this island in the Gulf of Carpentaria.
Greenbushes|Greenbushes|Lithium and tantalum|Geoscience Australia groups Greenbushes with the lithium and tantalum deposits of Western Australia's south-west.
Cannington|Cannington|Silver, lead and zinc|Cannington is one of the few Australian mines where silver is a principal product. The deposit also contains lead and zinc.
Rosebery|Rosebery|Base-metal mine|The 2025 mineral inventory records a zinc and lead group mine in Tasmania's western ranges.
Curragh|Curragh|Coal mine|A coal operation mapped near Blackwater in central Queensland's Bowen Basin.
Tanami|Tanami|Gold mine|The Tanami gold operation lies in the desert north-west of Alice Springs, near the Western Australian border.
""".strip()


def fetch(cache, name, url):
    path = cache / name
    if not path.exists():
        with urllib.request.urlopen(url, timeout=150) as response:
            content = response.read()
        path.write_bytes(content)
    return path


def slug(name):
    return re.sub("[^a-z0-9]+", "-", name.lower().replace("’", "")).strip("-")


def urban_population(workbook):
    with zipfile.ZipFile(workbook) as file:
        shared = ET.fromstring(file.read("xl/sharedStrings.xml"))
        strings = ["".join(t.text or "" for t in x.findall(".//{*}t")) for x in shared]
        sheet = ET.fromstring(file.read("xl/worksheets/sheet3.xml"))
    rows = {}
    for row in sheet.findall(".//{*}row"):
        values = {}
        for cell in row.findall("{*}c"):
            value = cell.findtext("{*}v")
            if value is not None:
                col = re.sub(r"\d+", "", cell.get("r"))
                values[col] = strings[int(value)] if cell.get("t") == "s" else value
        if values.get("A", "").isdigit() and "AA" in values:
            rows[values["B"]] = int(values["AA"])
    return rows


def cities(cache):
    towns = json.loads(fetch(cache, "auciv-towns.json", TOWNS).read_text())["features"]
    towns = {f["properties"]["name"]: f for f in towns if f["properties"]["adm0_a3"] == "AUS"}
    pop = urban_population(fetch(cache, "auciv-sua.xlsx", SUA))
    for row in CITIES.splitlines():
        name, subtitle, note = row.split("|")
        point = towns[name]
        area = URBAN_NAMES.get(name, name)
        lon, lat = point["geometry"]["coordinates"]
        yield dict(id=slug(name), name=name, kind="city", state=STATE[point["properties"]["adm1name"]],
                   lon=lon, lat=lat, subtitle=subtitle, description=note,
                   source=ABS, sourceName="Australian Bureau of Statistics",
                   population=pop[area], populationArea=area, populationYear=2025,
                   populationGeography="Significant Urban Area", capital=name in CAPITALS,
                   priority=1 if name in CAPITALS else 2 if name in REGIONAL else 3)


def wonders(cache):
    records = json.loads(fetch(cache, "auciv-unesco.json", HERITAGE).read_text())["results"]
    records = {r["id_no"]: r for r in records}
    for row in WONDERS.splitlines():
        ref, name, state, component, subtitle, note = row.split("|")
        record = records[ref]
        if component == "*":
            coords = record["geo_point_2d"]
            lon, lat = coords["lon"], coords["lat"]
        else:
            entry = next(c for c in json.loads(record["components_list"]) if c["ref"] == component)
            lon, lat = entry["longitude"], entry["latitude"]
        yield dict(id=slug(name), name=name, kind="wonder", state=state, lon=round(lon, 6), lat=round(lat, 6),
                   subtitle=subtitle, description=note, source="https://whc.unesco.org/en/list/" + ref + "/",
                   sourceName="UNESCO World Heritage Centre", priority=1 if ref == "154" else 2)
    for ident, name, state, lon, lat, sub, note, source, publisher, priority in [
        ("uluru", "Uluṟu", "NT", 131.0369, -25.3444, "Sandstone monolith",
         "On Aṉangu Country, Uluṟu rises 348 metres above the surrounding plain. Its caves, waterholes and rock faces are woven into Tjukurpa, Aṉangu law.",
         "https://uluru.gov.au/discover/highlights/uluru/", "Parks Australia", 1),
        ("kati-thanda", "Kati Thanda–Lake Eyre", "SA", 137.37, -28.37, "Salt lake",
         "Floodwater from far inland can spread across the salt bed and draw large flocks of waterbirds into this desert basin.",
         "https://www.parks.sa.gov.au/parks/kati-thanda-lake-eyre-national-park", "National Parks and Wildlife Service SA", 2),
        ("ikara", "Ikara / Wilpena Pound", "SA", 138.57, -31.55, "Mountain basin",
         "Ridges of the Flinders Ranges encircle the basin of Ikara. Adnyamathanha people are the Traditional Custodians of this Country.",
         "https://www.parks.sa.gov.au/parks/ikara-flinders-ranges-national-park", "National Parks and Wildlife Service SA", 2),
        ("kosciuszko", "Mount Kosciuszko", "NSW", 148.2636, -36.4558, "Alpine summit",
         "At 2,228 metres, this is the highest summit on the Australian mainland. The Snowy Mountains rise around it.",
         "https://www.nationalparks.nsw.gov.au/things-to-do/lookouts/mount-kosciuszko-summit-lookout", "NSW National Parks and Wildlife Service", 2)
    ]:
        yield dict(id=ident, name=name, kind="wonder", state=state, lon=lon, lat=lat, subtitle=sub,
                   description=note, source=source, sourceName=publisher, priority=priority)


def resources(cache):
    features = json.loads(fetch(cache, "auciv-mines.json", MINES).read_text())["features"]
    mines = {r["attributes"]["name"].strip(): r["attributes"] for r in features}
    references = {
        "Kalgoorlie (Super Pit)": ("https://www.nsrltd.com/our-assets/kcgm-operations/", "Northern Star Resources"),
        "Olympic Dam": ("https://www.bhp.com/what-we-do/global-locations/australia/south-australia/south-australia-olympic-dam", "BHP"),
        "Cannington": ("https://www.ga.gov.au/education/minerals-energy/australian-mineral-facts/silver", "Geoscience Australia")
    }
    for row in RESOURCES.splitlines():
        ref, name, subtitle, note = row.split("|")
        mine = mines[ref]
        assert "2025" in mine["source"], f"Source edition has changed for {ref}"
        source, publisher = references.get(ref, (MINES_MAP, "Geoscience Australia"))
        yield dict(id=slug(name), name=name, kind="resource", state=mine["state"],
                   lon=mine["longitude"], lat=mine["latitude"], subtitle=subtitle, description=note,
                   source=source, sourceName=publisher, priority=2)


def build(cache):
    points = [*cities(cache), *wonders(cache), *resources(cache)]
    assert len({p["id"] for p in points}) == len(points)
    assert sum(p.get("capital", False) for p in points) == 8
    assert all(110 < p["lon"] < 155 and -45 < p["lat"] < -10 for p in points)
    output = BASE / "dist/data/places.json"
    output.write_text(json.dumps(points, ensure_ascii=False, indent=2) + "\n")
    print(f"Wrote {len(points)} places.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, required=True)
    cache_dir = parser.parse_args().cache
    cache_dir.mkdir(parents=True, exist_ok=True)
    build(cache_dir)
