"""Build the Australian static game data from official releases and public gazetteers."""
import argparse
import csv
import hashlib
import io
import json
import math
import re
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

from build_places import BASE, ABS, SUA, MINES, MINES_MAP, TOWNS, HERITAGE, fetch, slug
from build_yields import GROUPS
from city_placement import assign_city_cells

DATA = BASE / "dist/data"
OUT = BASE / "dist/game-data"
ABS_PACKS = "https://www.abs.gov.au/census/find-census-data/datapacks/download/2021_GCP_"
BITRE = "https://www.bitre.gov.au/sites/default/files/documents/"
PORT_ALMA_SOURCE = "https://www.msq.qld.gov.au/Shipping/Port-procedures/Port-procedures-port-alma"
SUA_SERVICE = "https://geo.abs.gov.au/arcgis/rest/services/ASGS2021/SUA/MapServer/1"
ALLOCATION = "https://www.abs.gov.au/statistics/standards/australian-statistical-geography-standard-asgs/edition-3-july-2021-june-2026/access-and-downloads/allocation-files/SUA_2021_AUST.xlsx"
INPUTS = {
    "urban": ("auciv-sua.xlsx", SUA),
    "erp": ("auciv-statepop.xlsx", ABS + "/32180DS0003_2001-25.xlsx"),
    "sua": ("auciv-sua-census.zip", ABS_PACKS + "SUA_for_AUS_short-header.zip"),
    "ste": ("auciv-ste-census.zip", ABS_PACKS + "STE_for_AUS_short-header.zip"),
    "aus": ("auciv-national-census.zip", ABS_PACKS + "AUS_for_AUS_short-header.zip"),
    "allocation": ("auciv-sua-allocation.xlsx", ALLOCATION),
    "bounds": ("auciv-sua-boundary.json", SUA_SERVICE + "/query?where=1%3D1&outFields=*&returnGeometry=true&outSR=4326&geometryPrecision=4&maxAllowableOffset=0.002&f=json"),
    "towns": ("auciv-towns.json", TOWNS),
    "geonames": ("auciv-geonames.zip", "https://download.geonames.org/export/dump/AU.zip"),
    "mines": ("auciv-mines.json", MINES),
    "power": ("auciv-power.csv", "https://raw.githubusercontent.com/wri/global-power-plant-database/master/output_database/global_power_plant_database.csv"),
    "airports": ("auciv-airports.csv", "https://davidmegginson.github.io/ourairports-data/airports.csv"),
    "airtraffic": ("auciv-airtraffic.xlsx", BITRE + "WebAirport_CY_1985-2025.xlsx"),
    "ports": ("auciv-ports.geojson", "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/v5.1.2/geojson/ne_10m_ports.geojson"),
    "shipcalls": ("auciv-shipping.xlsx", BITRE + "bitre-yearbook-2025-07-shipping.xlsx"),
    "freight": ("auciv-port-traffic.zip", BITRE + "asf-2023-24-chapter-4.zip"),
    "heritage": ("auciv-unesco.json", HERITAGE),
}
INDUSTRY = {
    "Ag_For_Fshg": ("agriculture", "Agriculture, forestry and fishing"),
    "Mining": ("mining", "Mining"), "Manufact": ("manufacturing", "Manufacturing"),
    "El_Gas_Wt_Waste": ("utilities", "Electricity, gas, water and waste services"),
    "Constru": ("construction", "Construction"), "WhlesaleTde": ("wholesale", "Wholesale trade"),
    "RetTde": ("retail", "Retail trade"), "Accom_food": ("accommodation", "Accommodation and food services"),
    "Trans_post_wrehsg": ("transportation", "Transport, postal and warehousing"),
    "Info_media_teleco": ("information", "Information media and telecommunications"),
    "Fin_Insur": ("finance", "Financial and insurance services"),
    "RtnHir_REst": ("real_estate", "Rental, hiring and real estate services"),
    "Pro_scien_tec": ("professional", "Professional, scientific and technical services"),
    "Admin_supp": ("admin", "Administrative and support services"), "Public_admin_sfty": ("public_admin", "Public administration and safety"),
    "Educ_trng": ("education", "Education and training"), "HlthCare_SocAs": ("health", "Health care and social assistance"),
    "Art_recn": ("arts", "Arts and recreation services"), "Oth_scs": ("other", "Other services")
}
YIELDS = {"food": ("Food", "#9fc34c"), "production": ("Production", "#cc976a"), "commerce": ("Commerce", "#e4bc59"),
          "knowledge": ("Knowledge", "#7fc8e4"), "culture": ("Culture", "#c09cde")}
NATIVE = {"commerce": "gold", "knowledge": "science"}
CC = "CC BY 4.0"
AUS_STATES = {"1":"NSW","2":"VIC","3":"QLD","4":"SA","5":"WA","6":"TAS","7":"NT","8":"ACT"}


def sheet_rows(path, sheet):
    with zipfile.ZipFile(path) as z:
        strings = ["".join(t.text or "" for t in c.findall(".//{*}t"))
                   for c in ET.fromstring(z.read("xl/sharedStrings.xml"))]
        root = ET.fromstring(z.read(f"xl/worksheets/sheet{sheet}.xml"))
    for row in root.findall(".//{*}row"):
        vals = {}
        for c in row.findall("{*}c"):
            v = c.findtext("{*}v")
            if v is not None:
                vals[c.get("r").rstrip("0123456789")] = strings[int(v)] if c.get("t") == "s" else v
            elif c.get("t") == "inlineStr":
                vals[c.get("r").rstrip("0123456789")] = "".join(t.text or "" for t in c.findall(".//{*}t"))
        yield vals


def series(path, sheet):
    """Read the annual ERP series on constant 2021 boundaries."""
    result, columns = {}, {}
    for row in sheet_rows(path, sheet):
        if row.get("C") == "2001" and row.get("AA") == "2025":
            columns = {col: year for col, year in row.items() if year.isdigit() and 2001 <= int(year) <= 2025}
        code = row.get("A", "")
        if code == "Total Australia" or row.get("B") == "Total Australia":
            code = "AUS"
        if (code.isdigit() or code == "AUS") and "AA" in row and columns:
            result[code] = {year: int(row[col]) for col,year in columns.items()}
    return result


def census(path):
    result = {}
    with zipfile.ZipFile(path) as z:
        for table in ["G02", "G43", "G54C", "G54D"]:
            name = next(s for s in z.namelist() if f"_{table}_" in s)
            for row in csv.DictReader(io.StringIO(z.read(name).decode("utf-8-sig"))):
                code = next(iter(row.values()))
                result.setdefault(code, {}).update(row)
    return result


def economics(row, history):
    jobs = {key: int(row[f"P_{abbr}_Tot"]) for abbr, (key, _) in INDUSTRY.items()}
    yields = {NATIVE.get(name,name): sum(int(row[c]) for c in cols) for name,cols in GROUPS.items()}
    return dict(population=history["2025"], yields=yields, jobs=jobs, employed=int(row["P_Tot_Tot"]),
                median_income=int(row["Median_tot_hhd_inc_weekly"]) or None, median_rent=int(row["Median_rent_weekly"]) or None,
                median_age=int(row["Median_age_persons"]) or None, home_value=None, rent_burden=None,
                unemployment=float(row["Percent_Unem_loyment_P"])/100, gdp=None, gdp_year=None,
                gdp_by_industry=None, gdp_undisclosed=None, gdp_estimated=None,
                growth=round(history["2025"]/history["2021"]-1,6),growth_years=[2021,2025],
                pop_series=history, populationYear=2025, workforceYear=2021, medianYear=2021)


def rank_rows(rows):
    for key in ["population","growth","food","production","gold","science","culture"]:
        ordered = sorted(rows,key=lambda r: (-r.get("yields",{}).get(key, r.get(key,0)), -r["population"]))
        for i,row in enumerate(ordered,1):
            row.setdefault("ranks",{"gdp":None,"gdp_per_capita":None})[key] = i


class Grid:
    def __init__(self, world):
        self.w = world
        self.r = world["grid"]["radius"]
        self.cols = world["grid"]["cols"]
        self.rows = world["grid"]["rows"]
        self.width = math.sqrt(3)*self.r
        self.height = 1.5*self.r
        self.ox, self.oy = world["au"]["offset"]
        self.cells = [(self.width*(i%self.cols + 0.5*((i//self.cols)%2)), self.height*(i//self.cols)) for i in range(len(world["owner"]))]
        self.land = [i for i,v in enumerate(world["owner"]) if v>=0]
        self.lands = {s["abbr"]:[i for i in self.land if world["owner"][i]==k] for k,s in enumerate(world["states"])}
        self.sa2_city = {}
        self.n = (math.sin(math.radians(-18))+math.sin(math.radians(-36)))/2
        self.c = math.cos(math.radians(-18))**2 + 2*self.n*math.sin(math.radians(-18))
        self.rho0=6371.0088*math.sqrt(self.c)/self.n

    def project(self,lon,lat):
        rho=6371.0088*math.sqrt(self.c-2*self.n*math.sin(math.radians(lat)))/self.n
        theta=self.n*math.radians(lon-132)
        return (rho*math.sin(theta)+self.ox, rho*math.cos(theta)-self.rho0+self.oy)

    def land_polygons(self):
        from shapely.geometry import Polygon
        corners = [(self.r * math.cos(math.radians(60*k-90)), self.r * math.sin(math.radians(60*k-90)))
                   for k in range(6)]
        return [Polygon([(self.cells[i][0]+dx, self.cells[i][1]+dy) for dx, dy in corners])
                for i in self.land]

    def closest(self,x,y,cells):
        return min(cells,key=lambda i:(self.cells[i][0]-x)**2+(self.cells[i][1]-y)**2)

    def cell(self,x,y):
        row=round(y/self.height)
        local=[]
        for r in range(max(0,row-1),min(self.rows,row+2)):
            col=round(x/self.width-.5*(r%2))
            local.extend(r*self.cols+c for c in range(max(0,col-1),min(self.cols,col+2)))
        return self.closest(x,y,local) if local else -1

    def neighbours(self, cell):
        row, col = divmod(cell, self.cols)
        diagonal = col + row % 2
        for r, c in ((row, col-1), (row, col+1), (row-1, diagonal-1),
                     (row-1, diagonal), (row+1, diagonal-1), (row+1, diagonal)):
            if 0 <= r < self.rows and 0 <= c < self.cols:
                yield r*self.cols + c

    def site(self,lon,lat,state=None):
        x,y=self.project(lon,lat)
        anchor=self.cell(x,y)
        if anchor<0:raise ValueError(f"Location outside world: {lon}, {lat}")
        cell=anchor
        if self.w["owner"][anchor]<0 or (state and self.w["states"][self.w["owner"][anchor]]["abbr"]!=state):
            cell=self.closest(x,y,self.lands[state] if state in self.lands else self.land)
        county=self.w["county"][cell]
        code=self.w["counties"][county]["geoid"] if county>=0 else None
        return dict(lon=round(lon,6),lat=round(lat,6),x=round(x,3),y=round(y,3),cell=cell,anchorCell=anchor,county=code,
                    cbsa=self.sa2_city.get(code),state=state or self.w["states"][self.w["owner"][cell]]["abbr"])


def inside(point,rings):
    x,y=point
    result=False
    for ring in rings:
        for (ax,ay),(bx,by) in zip(ring,ring[1:]):
            if (ay>y)!=(by>y) and x < (bx-ax)*(y-ay)/(by-ay)+ax:
                result=not result
    return result


def representative(rings):
    """Midpoint of a nonempty horizontal interval inside the SUA, for gazetteer gaps."""
    ring=max(rings,key=lambda ps:abs(sum(x*b-a*y for (x,y),(a,b) in zip(ps,ps[1:]))))
    ys=[y for _,y in ring]
    y=(min(ys)+max(ys))/2
    hits=sorted(ax+(bx-ax)*(y-ay)/(by-ay) for r in rings for (ax,ay),(bx,by) in zip(r,r[1:]) if (ay>y)!=(by>y))
    a,b=max(zip(hits[::2],hits[1::2]),key=lambda t:t[1]-t[0])
    return ((a+b)/2,y)


def city_footprints(grid, cities, geometry):
    """Intersect ABS urban boundaries with land hexagons in the map's equal-area projection."""
    from shapely import make_valid
    from shapely.geometry import Polygon
    from shapely.strtree import STRtree

    hexes = grid.land_polygons()
    tree = STRtree(hexes)
    minimum_area = hexes[0].area * 0.05
    cores = {city["cell"]: city["id"] for city in cities}
    winners = {}
    for city in sorted(cities, key=lambda c: c["id"]):
        # The service supplies multipart Esri rings. Even–odd filling preserves
        # islands, inland holes and the water between the parts of a coastal SUA.
        region = Polygon()
        for ring in geometry[city["sua"]]["geometry"]["rings"]:
            part = Polygon([grid.project(lon, lat) for lon, lat in ring])
            region = region.symmetric_difference(part if part.is_valid else make_valid(part))
        for index in tree.query(region, predicate="intersects"):
            tile = grid.land[index]
            if tile in cores:
                continue
            area = region.intersection(hexes[index]).area
            if area >= minimum_area and (tile not in winners or area > winners[tile][0]):
                winners[tile] = (area, city["id"])

    owner = {tile: city_id for tile, (_, city_id) in winners.items()}
    owner.update(cores)
    for city in cities:
        # Do not bridge water, another settlement, or detached pieces of an SUA.
        footprint = {city["cell"]}
        frontier = [city["cell"]]
        while frontier:
            for tile in grid.neighbours(frontier.pop()):
                if tile not in footprint and owner.get(tile) == city["id"]:
                    footprint.add(tile)
                    frontier.append(tile)
        city["footprint"] = sorted(footprint)


def build_cities(raw,grid,places):
    geometry={f["attributes"]["sua_code_2021"]:f for f in json.loads(raw["bounds"].read_text())["features"]}
    existing={p["populationArea"]:p for p in places if p["kind"]=="city"}
    towns={r["properties"]["name"]:r["geometry"]["coordinates"] for r in json.loads(raw["towns"].read_text())["features"]
           if r["properties"]["adm0_a3"]=="AUS"}
    names=defaultdict(list)
    with zipfile.ZipFile(raw["geonames"]) as z:
        for row in csv.reader(io.TextIOWrapper(z.open("AU.txt"),encoding="utf-8"),delimiter="\t"):
            if row[6]=="P":
                names[row[1]].append((int(row[14] or 0),float(row[5]),float(row[4])))
    stats=census(raw["sua"])
    allocate=defaultdict(list)
    for entry in sheet_rows(raw["allocation"],1):
        if entry.get("A","").isdigit():allocate[entry["C"]].append(entry["A"])
    cities=[]
    for code,hist in series(raw["urban"],3).items():
        if code not in geometry or not code.isdigit() or code.endswith("000"):continue
        geo=geometry[code]; area=geo["attributes"]["sua_name_2021"];rings=geo["geometry"]["rings"]
        old=existing.get(area,{})
        name=old.get("name",area)
        if old:
            point=(old["lon"],old["lat"]); point_source="Natural Earth"
        else:
            first=area.split(" - ")[0]; ne_name=area.replace(" - ","-")
            candidates=[towns[k] for k in (area,ne_name,first) if k in towns]
            within=next((pt for pt in candidates if inside(pt,rings)),None)
            if within:
                point=within;point_source="Natural Earth"
            else:
                gn=sorted(names[area]+names[first],reverse=True)
                point=next(((x,y) for _,x,y in gn if inside((x,y),rings)),None)
                if point:point_source="GeoNames"
                else:point=representative(rings);point_source="ABS SUA interior point"
        city_id=old.get("id",slug(area))
        counties=sorted(allocate[code])
        states=list(dict.fromkeys([AUS_STATES[code[0]]]+[AUS_STATES[a[0]] for a in counties if a[0] in AUS_STATES]))
        site=grid.site(*point,state=states[0])
        cols=economics(stats[code],hist)
        city=dict(**site,**cols,id=city_id,name=name,full=area,states=states,metro=True,capital=city_id=="canberra",
                  stateCapital=old.get("capital",False),kind="city",sua=code,populationArea=area,populationGeography="Significant Urban Area",
                  subtitle=old.get("subtitle","Significant Urban Area"),description=old.get("description",f"The ABS {area} urban area had {hist['2025']:,} residents at 30 June 2025."),
                  source=ABS,sourceName="Australian Bureau of Statistics", coordinateSource=point_source,counties=counties)
        cities.append(city)
        grid.sa2_city.update({a:city_id for a in counties})
    cities.sort(key=lambda r:-r["population"])
    rank_rows(cities)
    assign_city_cells(grid, cities)
    for c in cities:
        c["peers"]=[p["id"] for p in sorted((p for p in cities if p is not c), key=lambda p:abs(math.log(p["population"]/c["population"])))[:5]]
        c["cbsa"]=c["id"]
    city_footprints(grid, cities, geometry)
    assert len(cities)>=100 and all(c["counties"] for c in cities)
    return cities

# GA's labels can cover several minerals. Retain the published group on every point.
MINERAL_TYPES = {
    "Coal":("coal_mine","Coal","coal_mine"),"Iron ore":("iron","Iron ore","iron"),
    "Precious metals - Au, Ag":("gold","Gold and silver","gold"),
    "Base metals - Cu (Zn, Pb, Mo, Ag, Au)":("copper","Copper group","copper"),
    "Base metals - Cu, Au, U, Ag":("copper_multi","Copper, gold, uranium and silver","copper"),
    "Base metals - Zn, Pb (Cu, Ag)":("lead_zinc","Zinc and lead group","lead_zinc"),
    "Heavy mineral sands - Ti, Zr":("sands","Mineral sands","molybdenum"),
    "Heavy mineral sands - Ti, Zr, REE":("sands_ree","Mineral sands and rare earths","rare_earths"),
    "Bauxite":("bauxite","Bauxite","iron"),"High-purity elements - Al, Si":("silica","Aluminium and silicon group","platinum"),
    "Fertiliser elements - P,K":("phosphate","Fertiliser minerals","molybdenum"),
    "Battery/alloy metals - Li, Ta":("lithium","Lithium and tantalum","platinum"),
    "Magnesium":("magnesium","Magnesium","silver"),"Tin, Tungsten":("tin","Tin and tungsten","platinum"),
    "Manganese":("manganese","Manganese","iron"),"Uranium":("uranium","Uranium","uranium"),
    "Battery/alloy metals - Ni (Co, Cu, PGE, Sc)":("nickel","Nickel group","platinum"),
    "Rare earth elements":("rare_earths","Rare earth elements","rare_earths")
}
FUELS = {"Coal":("coal_plant","coal_plant"),"Gas":("gas_plant","gas_plant"),"Hydro":("hydro","hydro"),
         "Oil":("oil_plant","oil"),"Wind":("wind","wind"),"Solar":("solar","solar"),"Biomass":("biomass","geothermal")}


def resources(raw,grid,places):
    types={}
    items=[]
    originals={p["name"]:p for p in places if p["kind"]=="resource"}
    features=json.loads(raw["mines"].read_text())["features"]
    for entry in features:
        m=entry["attributes"]
        if m["state"] not in grid.lands: continue
        native,label,icon=MINERAL_TYPES[m["commodity_group"]]
        types[native]=dict(id=native,name=label+" mine",category="mineral",emoji="⛏",icon="r-"+icon,color="#c99e73",
                           unit="sites",description="Operating sites in the Australian Operating Mines Map 2025. Each symbol represents one mapped site.",source="ga_mines")
        point=grid.site(m["longitude"],m["latitude"],m["state"])
        short=m["name"].strip()
        short="Super Pit" if short=="Kalgoorlie (Super Pit)" else short
        old=originals.get(short,{})
        detail=old.get("description",f"{m['commodity_group']}. Geoscience Australia listed this site as operating in its 2025 inventory.")
        items.append(dict(**point,id=old.get("id","mine-"+str(m["objectid"])),type=native,name=short,value=1,
                          detail=detail,description=detail,commodity=m["commodity_group"],source=old.get("source",MINES_MAP),
                          sourceName=old.get("sourceName","Geoscience Australia"),year=2025))
    for p in csv.DictReader(raw["power"].open()):
        capacity=float(p["capacity_mw"])
        if p["country"]!="AUS" or capacity<30: continue
        lon,lat=float(p["longitude"]),float(p["latitude"])
        if not (112<lon<155 and -45<lat<-10):continue
        fuel=p["primary_fuel"]; native,icon=FUELS[fuel]
        types[native]=dict(id=native,name=fuel+" power station",category="energy",emoji="⚡",icon="r-"+icon,color="#b8bd75",
                           unit="MW",source="wri_power",description="Stations with at least 30 MW nameplate capacity in WRI's 2021 Global Power Plant Database. This historical snapshot includes stations that have since retired.")
        detail=f"{capacity:g} MW of {fuel.lower()} capacity in the 2021 Global Power Plant Database."
        items.append(dict(**grid.site(lon,lat),id=p["gppd_idnr"],type=native,name=p["name"],value=capacity,
                          detail=detail,description=detail,source="https://datasets.wri.org/dataset/globalpowerplantdatabase",
                          sourceName="World Resources Institute",year=2021))
    def summarize(subset):
        result={}
        for i in subset:
            row=result.setdefault(i["type"],dict(count=0,value=0,unit=types[i["type"]]["unit"]))
            row["count"]+=1
            row["value"]+=i["value"]
        for row in result.values():row["value"]=round(row["value"],3)
        return result
    summary=dict(note="Mines are counted as sites from the 2025 inventory. Energy totals add nameplate MW at mapped stations of 30 MW or more from the 2021 WRI release.",
                 national=summarize(items),states={s:summarize([i for i in items if i["state"]==s]) for s in grid.lands})
    return dict(types=list(types.values()),items=items,summary=summary)


def states_and_nation(raw,grid,resource):
    area_series=series(raw["erp"],6)
    state_census=census(raw["ste"])
    states=[]
    for k,s in enumerate(grid.w["states"]):
        row=economics(state_census[s["fips"]],area_series[s["fips"]])
        cells=[i for i in grid.lands[s["abbr"]] if grid.w["cover"][i]>0]
        land={key:round(sum(vals[i] for i in cells)/(100*len(cells)),4) for key,vals in grid.w["pct"].items()} if cells else None
        by_type={typ["id"]:resource["summary"]["states"][s["abbr"]].get(typ["id"],{}).get("value",0)
                 for typ in resource["types"] if typ["category"]=="energy"}
        counts={typ["id"]:resource["summary"]["states"][s["abbr"]].get(typ["id"],{}).get("count",0)
                for typ in resource["types"] if typ["category"]=="energy"}
        states.append(dict(**s,**row,land=land,label=None,energy=dict(unit="MW",total=round(sum(by_type.values()),3),
                           by_type=by_type,sites=counts,note=resource["summary"]["note"])))
    rank_rows(states)
    defs=[]
    for name,(label,color) in YIELDS.items():
        key=NATIVE.get(name,name)
        inds=[INDUSTRY[c[2:-4]][0] for c in GROUPS[name]]
        defs.append(dict(key=key,icon="y-"+key,label=label,color=color,unit="workers",industries=inds,
                         description="2021 Census employed residents aged 15+ in "+", ".join(GROUPS[name].values())+"."))
    national=economics(census(raw["aus"])["AUS"],area_series["AUS"])
    national.update(name="Australia",coverage="All Australia including Other Territories")
    nation=dict(vintage="ABS 2021 Census, G54 (workforce) · ABS regional population, June 2025",
                gdp_vintage=None,year=2025,nation=national,yields=defs,industries=dict(INDUSTRY.values()),gdp_industries={})
    return states,nation


AIRPORT_CODES = dict(x.split(":") for x in """
ADELAIDE:ADL ALBANY:ALH ALBURY:ABX ARMIDALE:ARM AURUKUN:AUU BALLINA:BNK BAMAGA:ABM BENDIGO:BXG BRISBANE:BNE
BROOME:BME BUNDABERG:BDB BURNIE:BWT BUSSELTON:BQB CAIRNS:CNS CANBERRA:CBR CARNARVON:CVQ CEDUNA:CED
CHARLEVILLE:CTL CLONCURRY:CNJ COBAR:CAZ COOKTOWN:CTN DARWIN:DRW DEVONPORT:DPO DOOMADGEE:DMD
DUBBO:DBO EMERALD:EMD ESPERANCE:EPR GERALDTON:GET GLADSTONE:GLT GOVE:GOV GRIFFITH:GFF HOBART:HBA
KALGOORLIE:KGI KARRATHA:KTA KINGSCOTE:KGC KOWANYAMA:KWM KUNUNURRA:KNX LAUNCESTON:LST LEARMONTH:LEA
LONGREACH:LRE MACKAY:MKY MANINGRIDA:MNG MELBOURNE:MEL MERIMBULA:MIM MILDURA:MQL MILES:WLE MILINGIMBI:MGT MOORABBIN:MBW
MORANBAH:MOV MOREE:MRZ MORUYA:MYA NARRABRI:NAA NEWCASTLE:NTL NEWMAN:ZNE ONSLOW:ONS ORANGE:OAG PARABURDOO:PBO
PARKES:PKE PERTH:PER PROSERPINE:PPP ROCKHAMPTON:ROK ROMA:RMA SYDNEY:SYD TAMWORTH:TMW TOWNSVILLE:TSV WEIPA:WEI WHYALLA:WYA WOLLONGONG:WOL
ALICE_SPRINGS:ASP AYERS_ROCK:AYQ BATHURST_ISLAND:BRT BROKEN_HILL:BHQ COFFS_HARBOUR:CFS EDWARD_RIVER:EDR
ELCHO_ISLAND:ELC ESSENDON_FIELDS:MEB FLINDERS_ISLAND:FLS GOLD_COAST:OOL GROOTE_EYLANDT:GTE HAMILTON_ISLAND:HTI HERVEY_BAY:HVB KING_ISLAND:KNS
LOCKHART_RIVER:IRG MCARTHUR_RIVER:MCV MORNINGTON_ISLAND:ONG MOUNT_GAMBIER:MGB MOUNT_ISA:ISA OLYMPIC_DAM:OLP PALM_ISLAND:PMK
PORT_HEDLAND:PHE PORT_LINCOLN:PLO PORT_MACQUARIE:PQQ SUNSHINE_COAST:MCY THURSDAY_ISLAND:HID TOOWOOMBA_WELLCAMP:WTB WAGGA_WAGGA:WGA
""".split())


def roads(grid,lines):
    # Sample the surveyed corridor densely, then retain links between adjacent land tile centres.
    edges=set()
    for path in lines:
        prev=None
        for (x1,y1),(x2,y2) in zip(path,path[1:]):
            steps=max(1,math.ceil(math.hypot(x2-x1,y2-y1)/(grid.r/5)))
            for n in range(steps+1):
                f=n/steps
                cur=grid.cell(x1+(x2-x1)*f+grid.ox,y1+(y2-y1)*f+grid.oy)
                if cur<0 or grid.w["owner"][cur]<0:
                    prev=None;continue
                if prev is not None and cur!=prev and math.dist(grid.cells[cur],grid.cells[prev])<grid.width*1.01:
                    edges.add((min(cur,prev),max(cur,prev),0))
                prev=cur
    return sorted(edges)


def infrastructure(raw,grid):
    airport_traffic=defaultdict(dict)
    for row in sheet_rows(raw["airtraffic"],3):
        if row.get("C") in {"2024","2025"} and row.get("L","").isdigit():
            iata=AIRPORT_CODES.get(row["B"].replace(" ","_"))
            if iata: airport_traffic[iata][row["C"]]=int(row["L"])
    air=[]
    for a in csv.DictReader(raw["airports"].open()):
        if a["iso_country"]!="AU":continue
        code=a["iata_code"]
        n=airport_traffic.get(code,{}).get("2025")
        if a["scheduled_service"]!="yes" and not n:continue
        lon,lat=float(a["longitude_deg"]),float(a["latitude_deg"])
        if not (112<lon<155 and -44<lat<-10):continue
        state=a["iso_region"].split("-")[-1]
        hub="L" if (n or 0)>=2e6 else "M" if (n or 0)>=300000 else "S" if (n or 0)>=50000 else "N"
        air.append(dict(**grid.site(lon,lat,state if state in grid.lands else None),id=a["ident"],iata=code,name=a["name"],
                        city=a["municipality"],hub=hub,enplanements=n,enplanements_prev=airport_traffic.get(code,{}).get("2024"),
                        cargo_lbs=None,year=2025,source="https://www.bitre.gov.au/resource/aviation/airport-traffic-data",
                        sourceName="BITRE + OurAirports",detail="Departing revenue passengers on regular public transport services, calendar 2025." if n is not None else "Scheduled-service location in OurAirports. Passenger count unavailable."))
    air.sort(key=lambda r:-(r["enplanements"] or 0))
    src=json.loads(raw["ports"].read_text())
    ports=[]
    for f in src["features"]:
        lon,lat=f["geometry"]["coordinates"];p=f["properties"]
        if not (112<lon<155 and -44<lat<-10.7):continue
        ports.append((p["name"],lon,lat,p["scalerank"],"Natural Earth"))
    # Named coastal features from the GeoNames Australian gazetteer locate commodity ports absent from Natural Earth.
    ports.extend([("Dampier",116.71256,-20.66275,4,"GeoNames (port locality)"),
                  ("Port Walcott",117.18333,-20.58333,4,"GeoNames (bay)"),
                  ("Hay Point",149.3,-21.28333,4,"GeoNames (headland)"),
                  ("Abbot Point",148.06667,-19.88333,4,"GeoNames (headland)")])
    calls={}
    for row in sheet_rows(raw["shipcalls"],3):
        if row.get("A")=="Financial year": names=row
        if row.get("A")=="2024-25":calls={names[k]:int(v) for k,v in row.items() if k!="A" and v.isdigit()}
    port_values=defaultdict(dict)
    with zipfile.ZipFile(raw["freight"]) as pack:
        table=io.BytesIO(pack.read("Chapter 4/Table 4.2.xlsx"))
        series_type=None
        for row in sheet_rows(table,1):
            if row.get("B") in ["Financial year",None] and "C" in row and not row["C"].replace(".","").isdigit():
                names=row
            if row.get("B") in ["Loaded","Discharged"]:
                series_type=row["B"].lower()
                if "C" in row and row["C"]!="( million tonnes )":names=row
            if row.get("B")=="2020-21":
                for k,v in row.items():
                    if k!="B" and k in names and not names[k].startswith("All ports"):
                        port_values[names[k]][series_type]=round(float(v)*1e6)
    port_items=[]
    for name,lon,lat,scale,coordinate_source in ports:
        measures=port_values[name]
        tons=sum(measures.values()) if len(measures)==2 else None
        display_name=name
        source_url="https://www.bitre.gov.au/resource/maritime/australian-sea-freight-2023-24"
        source_name="BITRE"
        detail="Published tonnage is cargo loaded or discharged in 2020–21. Ship calls, where available, refer to 2024–25."
        if name == "Rockhampton":
            # Natural Earth's pinned point is in Gladstone Harbour. MSQ's Port Alma
            # manual gives the port position in section 1.2, to the nearest minute.
            lon, lat = 150 + 52/60, -(23 + 35/60)
            display_name = "Rockhampton (Port Alma)"
            coordinate_source = source_name = "Maritime Safety Queensland"
            source_url = PORT_ALMA_SOURCE
            detail = "Port Alma serves Rockhampton from the southern end of the Fitzroy River delta."
        port_items.append(dict(**grid.site(lon,lat),id="port-"+slug(name),name=display_name,type="coastal",scaleRank=scale,
                    tons=tons,domestic=None,foreign=None,imports=None,exports=None,year=2021 if measures else None,
                    loaded=measures.get("loaded"),discharged=measures.get("discharged"),calls=calls.get(name),callsYear=2025,
                    coordinateSource=coordinate_source,source=source_url,sourceName=source_name,detail=detail))
    port_items.sort(key=lambda r:(-int(bool(r["calls"])), -(r["calls"] or 0),r["scaleRank"],r["name"]))
    for i,p in enumerate(port_items,1):p["rank"]=i
    t=json.loads((DATA/"transport.json").read_text())
    return dict(version=1,vintage={"roads":"Natural Earth","rail":"Natural Earth","ports":"Natural Earth, GeoNames, Maritime Safety Queensland 2025, BITRE 2020–21 and 2024–25",
                "airports":"OurAirports; BITRE CY2025"},sources=["natural_earth","geonames","msq_port_alma","bitre_air","bitre_ports","ourairports"],
                rules=dict(roads=t["method"],rail=t["method"],ports="Named ports on the mainland and Tasmania. Cartographic order uses reported 2024–25 ship calls first, then Natural Earth prominence.",
                airports="Scheduled-service airports or airports reporting departing passengers to BITRE in 2025 in the mapped region. Symbols use passenger count tiers."),
                road_classes=[dict(id="highway",name="Major road")],rail_tiers=[dict(id="rail",name="Railway")],
                hubs={"L":"2 million or more departures","M":"300,000 or more departures","S":"50,000 or more departures","N":"Regional or unreported"},
                roads=[[*edge, ""] for edge in roads(grid,t["roads"])],rail=roads(grid,t["rail"]),ports=port_items,airports=air)

MOTIFS = {"uluru":"uluru","great-barrier-reef":"reef","ningaloo-coast":"reef","sydney-opera-house":"opera-house",
          "budj-bim":"budj-bim","murujuga":"dampier-rock","kakadu":"kakadu","purnululu":"purnululu",
          "port-arthur":"convict","wet-tropics":"rainforest","tasmanian-wilderness":"rainforest",
          "kati-thanda":"salt-lake","willandra-lakes":"salt-lake","kosciuszko":"australian-peak",
          "ikara":"gorge","greater-blue-mountains":"gorge","kgari":"rainforest","royal-exhibition":"royal-exhibition",
          "parliament-house":"parliament","three-sisters":"three-sisters","shark-bay":"shark-bay",
          "riversleigh":"fossil-site","naracoorte-caves":"limestone-cave"}
CULTURAL = {"budj-bim","murujuga","sydney-opera-house","port-arthur","royal-exhibition","parliament-house"}


def wonders(grid,places):
    records=[p for p in places if p["kind"]=="wonder"]
    additional=[
        ("royal-exhibition","Royal Exhibition Building","VIC",144.971693,-37.804460,"Exhibition hall and gardens",
         "The domed exhibition building in Carlton Gardens was built for Melbourne's international exhibition of 1880.",
         "https://whc.unesco.org/en/list/1131/","UNESCO World Heritage Centre"),
        ("parliament-house","Parliament House","ACT",149.1244,-35.3075,"National Parliament",
         "Parliament House opened on Capital Hill in Canberra in 1988. The elected House of Representatives and Senate meet beneath its flagmast.",
         "https://www.aph.gov.au/About_Parliament/Parliamentary_departments/Parliamentary_Library/parliament_house_chronology/The_official_opening","Parliament of Australia"),
        ("three-sisters","Three Sisters","NSW",150.3122,-33.7384,"Sandstone formation",
         "Three sandstone pillars stand above the Jamison Valley at Katoomba, beside the escarpment at Echo Point.",
         "https://www.nationalparks.nsw.gov.au/things-to-do/aboriginal-sites/three-sisters","NSW National Parks and Wildlife Service"),
    ]
    fields=["id","name","state","lon","lat","subtitle","description","source","sourceName"]
    records.extend([dict(zip(fields,row)) for row in additional])
    items=[]
    for p in records:
        site=grid.site(p["lon"],p["lat"],p["state"])
        kind="landmark" if p["id"] in CULTURAL else "coastal" if p["id"] in {"great-barrier-reef","ningaloo-coast","kgari","shark-bay"} else "natural"
        rule="heritage" if "whc.unesco.org" in p["source"] else "landmark"
        items.append(dict(**site,id=p["id"],name=p["name"],short=p["name"],kind=kind,
                          rule=rule,metrics={"unit_type":p["subtitle"]},cells=[],curated=True,
                          source=p["source"],sourceName=p["sourceName"],subtitle=p["subtitle"],
                          description=p["description"],motif=MOTIFS.get(p["id"])))
    for rule in ("heritage","landmark"):
        for i,p in enumerate(sorted((v for v in items if v["rule"]==rule),key=lambda x:x["name"]),1):p["rank"]=i
    return dict(version=1,vintage={"heritage":"UNESCO World Heritage List, November 2026 snapshot"},
                sources=["unesco","park_agencies"],rules=[
                    {"id":"heritage","kind":"natural","kinds":["natural","coastal","landmark"],"text":"Selected Australian UNESCO properties and constituent sites. The pin is a representative location for extensive properties."},
                    {"id":"landmark","kind":"landmark","kinds":["natural","landmark"],"text":"Selected named landscapes and buildings, using park managers and Parliament of Australia. Each entry links to its reference."}],
                national={"count":len(items)},wonders=items)


def sources(raw, world):
    entries=[]
    def add(key,title,publisher,url,licence,detail,uses,vintage,inputs=()):
        files=[dict(file=INPUTS[i][0],url=INPUTS[i][1],bytes=raw[i].stat().st_size,
                    sha256=hashlib.sha256(raw[i].read_bytes()).hexdigest()) for i in inputs]
        entries.append(dict(id=key,title=title,publisher=publisher,homepage=url,license=licence,description=detail,
                            used_for=uses,vintage=vintage,files=files))
    abs_="Australian Bureau of Statistics"
    shoreline = next(s for s in world["au"]["sources"] if s["name"].startswith("Australian Bureau of Statistics · mainland"))
    add("abs_shoreline", shoreline["name"], abs_, shoreline["url"], CC, shoreline["detail"],
        ["Coasts and islands", "Coastal site placement"], "ASGS Edition 3, 2021")
    entries[-1]["files"] = [s for s in world["au"]["inputs"] if s["file"] == "abs-aus-2021.zip"]
    add("ga_bushfires", "Historical Bushfire Extents 2020–25", "Geoscience Australia",
        "https://www.arcgis.com/home/item.html?id=8f7e2ae98cdd40feacfc06e001615243", CC,
        "© Commonwealth of Australia (Geoscience Australia). Both published layers contribute records classified as bushfire. "
        "Boundaries are clipped to each hex and its mapped Australian shoreline. Overlaps count once. "
        "A perimeter can include unburnt patches. Reporting varies by jurisdiction.",
        ["Bushfire history"], "July 2020 – June 2025")
    add("abs_census","2021 Census General Community Profiles",abs_,"https://www.abs.gov.au/census/find-census-data/datapacks",CC,
        "City yields count employed residents by the industry of their main job. State and national values come from their own published Census tables. Weekly medians use 2021 Australian dollars.",
        ["Workforce yields","Age, income and rent","City and state details"],"2021 Census",["sua","ste","aus"])
    add("abs_population","Regional population estimates",abs_,ABS,CC,
        "June 2025 estimated resident population. Significant Urban Areas use Table 2 of workbook 4. States and the whole country use Table 5 of workbook 3.",
        ["Population","Growth","City banners"],"30 June 2025",["urban","erp"])
    add("abs_boundaries","Australian Statistical Geography Standard",abs_,SUA_SERVICE,CC,
        "SUA membership follows the official SA2 allocation file. Point and polygon locations use 2021 Significant Urban Area boundaries.",
        ["Urban areas","SA2 comparison"],"ASGS Edition 3",["allocation","bounds"])
    add("natural_earth","Natural Earth settlements and transport","Natural Earth","https://www.naturalearthdata.com/","Public domain",
        "Georeferenced city and port points and generalised road and railway alignments. Road and rail graphics connect adjacent hexes along those recorded alignments.",
        ["Cities","Routes","Ports"],"Natural Earth 1:10m",["towns","ports"])
    add("geonames","Australian geographical names","GeoNames","https://www.geonames.org/",CC,
        "Named locality points inside the official SUA are used where Natural Earth does not have the settlement. Selected port localities identify four coastal terminals.",
        ["Settlement positions","Port locations"],"Australian gazetteer, December 2026 snapshot",["geonames"])
    add("ga_mines","Australian Operating Mines Map","Geoscience Australia",MINES_MAP,CC,
        "All operating-mine inventory records in the eight mapped jurisdictions. Mine symbols are site counts; the GA commodity-group description is retained.",
        ["Mineral resources"],"2025",["mines"])
    add("wri_power","Global Power Plant Database","World Resources Institute","https://datasets.wri.org/dataset/globalpowerplantdatabase",CC,
        "Australian power stations with nameplate capacity of at least 30 MW in the historical database. The inventory includes stations retired since publication.",
        ["Power stations","Capacity by state"],"v1.3.0, 2021",["power"])
    add("ourairports","OurAirports database","OurAirports","https://ourairports.com/data/","Public domain",
        "Airport identities, reported scheduled services and point locations.",["Airports"],"December 2026 snapshot",["airports"])
    add("bitre_air","Airport traffic data","BITRE","https://www.bitre.gov.au/resource/aviation/airport-traffic-data",CC,
        "Outbound revenue passengers on regular public transport services. The BITRE airport name is joined to its IATA code.",
        ["Airport traffic"],"Calendar years 2024 and 2025",["airtraffic"])
    add("bitre_ports","Australian shipping and sea freight","BITRE","https://www.bitre.gov.au/resource/maritime/australian-sea-freight-2023-24",CC,
        "Yearbook 2025 table 7.2b gives cargo-vessel calls at eight major ports in 2024–25. Sea Freight table 4.2 contains separate, selected lists for loaded and discharged cargo, last observed in 2020–21.",
        ["Port activity"],"2024–25 calls; 2020–21 freight",["shipcalls","freight"])
    add("msq_port_alma","Port Procedures and Information for Shipping – Port Alma","Maritime Safety Queensland",PORT_ALMA_SOURCE,CC,
        "The port description in section 1.2 locates the Port of Rockhampton at Port Alma in the Fitzroy River delta. The WGS84 position is converted from degrees and minutes to decimal degrees.",
        ["Port of Rockhampton position"],"May 2025")
    add("unesco","World Heritage List","UNESCO World Heritage Centre","https://data.unesco.org/explore/dataset/whc001/","CC BY-SA 4.0",
        "Names and component coordinates are selected, abbreviated and rounded. Adapted UNESCO records retain their CC BY-SA 4.0 licence.",
        ["Natural and cultural wonders"],"November 2026 snapshot",["heritage"])
    add("park_agencies","Australian landmark field notes","Parks Australia, state parks and Parliament of Australia","https://parksaustralia.gov.au/","Original summaries; individual linked sources",
        "Each landmark entry links to the land manager, Parliament or the World Heritage listing used for its description.",["Landmarks"],"December 2026")
    physical=json.loads((DATA/"world-sources.json").read_text())["sources"]
    for item,key,publisher,licence in zip(physical,["natural_earth_physical","nvis","ibra","abares","terrain_tiles"],
                                          ["Natural Earth","Australian Government","Australian Government","ABARES","Mapzen and original providers"],
                                          ["Public domain",CC,CC,CC,"Mixed source terms; see source attribution"]):
        add(key,item["name"],publisher,item["url"],licence,item["detail"],["Map terrain and physical geography"],"See dataset details")
    return entries


def main(cache):
    raw={key:fetch(cache,name,url) for key,(name,url) in INPUTS.items()}
    world=json.loads((OUT/"world.json").read_text())
    grid=Grid(world)
    places=json.loads((DATA/"places.json").read_text())
    cities=build_cities(raw,grid,places)
    res=resources(raw,grid,places)
    states,nation=states_and_nation(raw,grid,res)
    infra=infrastructure(raw,grid)
    wonders_data=wonders(grid,places)
    result=dict(cities=cities,nation=nation,resources=res,infrastructure=infra,wonders=wonders_data,
                states=states,sources=sources(raw,world))
    assert len(cities)==len({c["id"] for c in cities}) and sum(c["capital"] for c in cities)==1
    assert len({c["cell"] for c in cities})==len(cities)
    assert sum(c["stateCapital"] for c in cities)==8
    assert all(min(c["yields"].values())>=0 and sum(c["yields"].values())<=c["employed"] for c in cities+states+[nation["nation"]])
    assert [s["fips"] for s in states]==[s["fips"] for s in world["states"]]
    assert sum(s["population"] for s in states)<=nation["nation"]["population"]
    for site in cities+res["items"]+infra["ports"]+infra["airports"]+wonders_data["wonders"]:
        assert world["owner"][site["cell"]]>=0 and 0<=site["anchorCell"]<len(world["owner"])
    for name,value in result.items():
        (OUT/(name+".json")).write_text(json.dumps(value,ensure_ascii=False,separators=(",",":"),allow_nan=False)+"\n")
    print(f"Wrote {len(cities)} cities, {len(res['items'])} resource sites, {len(infra['airports'])} airports, {len(infra['ports'])} ports and {len(wonders_data['wonders'])} wonders.")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache",type=Path,required=True)
    cache=parser.parse_args().cache
    cache.mkdir(exist_ok=True,parents=True)
    main(cache)
