"""Build City View citizen figures and industry districts from Australian Census counts."""
import argparse
import csv
import io
import json
import math
import zipfile
from pathlib import Path

from build_game_places import DATA, OUT, INPUTS, INDUSTRY
from build_places import fetch

# Local category, Australian label, native sprite, and mutually exclusive ABS fields.
CATEGORIES = {
    "workforce": [
        ("managers","Managers","executive",["P_Tot_Managers"]),
        ("professionals","Professionals","scholar",["P_Tot_Professionals"]),
        ("trades","Technicians and trades workers","builder",["P_Tot_TechnicTrades_W"]),
        ("community","Community and personal service workers","healer",["P_Tot_CommunPersnlSvc_W"]),
        ("clerical","Clerical and administrative workers","clerk",["P_Tot_ClericalAdminis_W"]),
        ("sales","Sales workers","service",["P_Tot_Sales_W"]),
        ("operators","Machinery operators and drivers","maker",["P_Tot_Mach_oper_drivers"]),
        ("labourers","Labourers","builder",["P_Tot_Labourers"]),
    ],
    "age": [
        ("child","Aged 0–14","child",["Age_0_4_yr_P","Age_5_14_yr_P"]),
        ("young","Aged 15–34","young",["Age_15_19_yr_P","Age_20_24_yr_P","Age_25_34_yr_P"]),
        ("midlife","Aged 35–64","midlife",["Age_35_44_yr_P","Age_45_54_yr_P","Age_55_64_yr_P"]),
        ("elder","Aged 65 or over","elder",["Age_65_74_yr_P","Age_75_84_yr_P","Age_85ov_P"]),
    ],
    "commute": [
        ("driver","Car driver","drove_alone",["One_method_Car_as_driver_P"]),
        ("passenger","Car passenger","carpool",["One_method_Car_as_passenger_P"]),
        ("transit","Public transport only, single mode","transit",["One_method_Train_P","One_method_Bus_P","One_method_Ferry_P","One_met_Tram_or_lt_rail_P"]),
        ("walk","Walked only","walk",["One_method_Walked_only_P"]),
        ("other","Other or multiple methods","other",["One_met_Taxi_or_Rideshare_P","One_method_Truck_P","One_method_Motorbike_scootr_P",
            "One_method_Bicycle_P","One_method_Other_P","Two_methods_Tot_two_methods_P","Three_meth_Tot_three_meth_P"]),
        ("home","Worked at home","home",["Worked_home_P"]),
    ],
    "education": [
        ("certificate","Certificate","high_school",["P_Cert_Lev_Tot_Total"]),
        ("diploma","Advanced diploma or diploma","some_college",["P_AdvDip_and_Dip_Total"]),
        ("bachelors","Bachelor degree","bachelors",["P_BachDeg_Total"]),
        ("graduate_certificate","Graduate diploma or certificate","graduate",["P_GradDip_and_GradCert_Total"]),
        ("postgraduate","Postgraduate degree","graduate",["P_PGrad_Deg_Total"]),
    ],
    "nativity": [
        ("australian_born","Born in Australia","born_in_state",["Birthplace_Australia_P"]),
        ("foreign_born","Born overseas","foreign_born",["Birthplace_Elsewhere_P"]),
    ]
}
ROW_NOTES = {
    "workforce":"Employed residents aged 15+ with a stated occupation, by ANZSCO major group (G60).",
    "age":"Residents across four age bands (G01); median age from G02.",
    "commute":"Method used to get to work on Census day or worked at home (G62). Excludes people who did not go to work or did not state a method. COVID-19 restrictions affected travel on 10 August 2021.",
    "education":"Residents aged 15+ with a stated non-school qualification level (G49). Level refers to their highest non-school qualification.",
    "nativity":"Residents with stated Australian or overseas birthplace (G01)."
}
FIGURES={"workforce":20,"age":10,"commute":10,"education":10,"nativity":10}
# Each letter is an official ANZSIC division code. Every division appears exactly once.
DISTRICTS = [
    ("farm","Agricultural district","y-food","#96ac59","A","Farming centre"),
    ("mining","Mining district","r-iron","#bd8d68","B","Mining centre"),
    ("industrial_zone","Industrial zone","y-production","#ae8b6e","C","Manufacturing centre"),
    ("aqueduct","Utility district","r-hydro","#57a6ae","D","Utilities centre"),
    ("construction","Construction district","y-production","#be9a5d","E","Construction centre"),
    ("market","Market district","y-gold","#c6a94d","FG","Trading centre"),
    ("entertainment_complex","Hospitality quarter","y-culture","#ca956a","H","Hospitality centre"),
    ("transport","Transport hub","r-gas","#8ea6b4","I","Transport centre"),
    ("media","Media quarter","y-culture","#b99abe","J","Media centre"),
    ("commercial_hub","Commercial hub","y-gold","#c8ad56","KL","Commercial centre"),
    ("campus","Knowledge district","y-science","#7faaca","M","Professional services centre"),
    ("services","Services district","y-gold","#b1a38c","NS","Services centre"),
    ("government_plaza","Government district","y-production","#a89ba5","O","Public administration centre"),
    ("education","Education district","y-science","#919dce","P","Education centre"),
    ("health","Health district","y-science","#69b7a2","Q","Health services centre"),
    ("theater_square","Arts precinct","y-culture","#b488b0","R","Arts and recreation centre"),
]
CODES = dict(zip("ABCDEFGHIJKLMNOPQRS", INDUSTRY.values()))
ABS_SA2 = ("auciv-sa2-census.zip","https://www.abs.gov.au/census/find-census-data/datapacks/download/2021_GCP_SA2_for_AUS_short-header.zip")


def tables(path, names):
    rows={}
    with zipfile.ZipFile(path) as z:
        for key in names:
            filename=next(k for k in z.namelist() if f"_{key}_" in k)
            for row in csv.DictReader(io.TextIOWrapper(z.open(filename),encoding="utf-8-sig")):
                region=next(iter(row.values()))
                rows.setdefault(region,{}).update(row)
    return rows


def people(row):
    output={}
    for kind,groups in CATEGORIES.items():
        counts={key:sum(int(row[f]) for f in fields) for key,_,_,fields in groups}
        total=sum(counts.values())
        if not total:
            output[kind]=None
            continue
        shares={k:n/total for k,n in counts.items()}
        number=FIGURES[kind]
        quotas={k:s*number for k,s in shares.items()}
        figures={k:math.floor(q) for k,q in quotas.items()}
        for k in sorted(quotas,key=lambda k:quotas[k]-figures[k],reverse=True)[:number-sum(figures.values())]:
            figures[k]+=1
        output[kind]=dict(total=total,counts=counts,shares={k:round(s,5) for k,s in shares.items()},figures=figures)
        if kind=="age":output[kind]["median"]=int(row["Median_age_persons"]) or None
        if kind=="nativity":output[kind]["foreign_born"]=round(shares["foreign_born"],5)
        assert sum(figures.values())==number
    return output


def specialists(local,national):
    high,low=[],[]
    for group in CATEGORIES:
        if not local[group] or not national[group]:continue
        for key,count in local[group]["counts"].items():
            share=count/local[group]["total"]
            national_share=national[group]["counts"][key]/national[group]["total"]
            if not national_share or max(share,national_share)<.01:continue
            ratio=share/national_share
            item=dict(row=group,key=key,share=round(share,5),national=round(national_share,5),ratio=round(ratio,3))
            if ratio>=1.5: high.append(item)
            if ratio<=.67:low.append(item)
    return sorted(high,key=lambda p:-p["ratio"])[:4]+sorted(low,key=lambda p:p["ratio"])[:2]


def build_citizens(raw,cities):
    needed=["G01","G02","G49B","G60B","G62"]
    source=tables(raw["sua"],needed)
    national=people(tables(raw["aus"],needed)["AUS"])
    national["specialists"]=[]
    by_city={}
    for city in cities:
        row=people(source[city["sua"]])
        row["specialists"]=specialists(row,national)
        row["reliable"]=True
        by_city[city["id"]]=row
    return dict(version=1,year=2021,vintage="ABS 2021 Census General Community Profiles",sources=["abs_census"],figures=FIGURES,
                rows=ROW_NOTES,groups={r:[dict(key=k,label=l,art=a,icon="c-"+a,lines=", ".join(f)) for k,l,a,f in cats] for r,cats in CATEGORIES.items()},
                rule=dict(specialist_high=1.5,specialist_low=.67,min_share=.01,max_high=4,max_low=2,
                text="Shares use the sum of included published categories. The Census applies small random adjustments to counts. Icons use largest-remainder rounding. Highlights compare local shares with the matching all-Australia Census group."),
                national=national,cities=by_city)


def build_districts(raw,cities):
    country=json.loads((OUT/"nation.json").read_text())["nation"]
    assert sorted("".join(r[4] for r in DISTRICTS))==list(CODES)
    national={letter:country["jobs"][v[0]] for letter,v in CODES.items()}
    all_workers=country["employed"]
    catalog=[dict(id=i,name=n,icon=ic,color=c,naics=list(letters),anzsic=list(letters),own=[],
                  sub={k:CODES[k][1] for k in letters},badge=dict(id=i,label=label,labels={}),
                  description="Industry of employed residents: "+", ".join(CODES[k][1] for k in letters)+".",caveat=None)
             for i,n,ic,c,letters,label in DISTRICTS]

    def get_districts(counts,employed):
        districts=[]
        if not employed:return districts
        for code,_,_,_,letters,_ in DISTRICTS:
            amount=sum(counts[k] for k in letters)
            share=amount/employed
            lq=share/(sum(national[k] for k in letters)/all_workers)
            if amount<100 or share<.02 or lq<1.25:continue
            best=max(letters,key=lambda k:counts[k]/national[k])
            sub_lq=(counts[best]/employed)/(national[best]/all_workers)
            excess=amount-(sum(national[k] for k in letters)/all_workers*employed)
            districts.append(dict(id=code,lq=round(lq,3),emp=amount,share=round(share,5),avg_pay=None,
                                  sub=best,sub_lq=round(sub_lq,3),sub_emp=counts[best],sub_lower_bound=False,
                                  via="broad",strength=round(excess),suppressed=None,lower_bound=False))
        return sorted(districts,key=lambda x:-x["strength"])[:5]

    areas={}
    geography=json.loads((DATA/"population.json").read_text())
    sa2=tables(raw["sa2"],["G54C","G54D"])
    sa_jobs={c:f"P_{key}_Tot" for c,key in zip(CODES,INDUSTRY)}
    for area in geography["areas"]:
        row=sa2.get(area["id"])
        if not row:continue
        count=int(row["P_Tot_Tot"])
        districts=get_districts({c:int(row[k]) for c,k in sa_jobs.items()},count)
        areas[area["id"]]=dict(emp=count,districts=[[d["id"],d["lq"],d["emp"]] for d in districts])

    by_city={}
    for c in cities:
        employed=c["employed"]
        counts={letter:c["jobs"][key] for letter,(key,_) in CODES.items()}
        ds=get_districts(counts,employed)
        top=sorted([dict(naics=k,anzsic=k,emp=v,lq=round(v/employed/(national[k]/all_workers),3),avg_pay=None,
                         oty_pct=None,suppressed=None,lower_bound=False) for k,v in counts.items()], key=lambda r:-r["lq"])[:6]
        badge=None
        if ds:
            strongest=ds[0]
            definition=next(r for r in DISTRICTS if r[0]==strongest["id"])
            badge=dict(id=definition[0],label=definition[5],district=definition[0],
                       text=f"{definition[1]}: {strongest['lq']:.2f} times the Australian share of employed residents.",basis="abs_census")
        covered=sum(1 for a in c["counties"] if a in areas)
        by_city[c["id"]]=dict(emp=employed,avg_pay=None,counties=[covered,len(c["counties"])],top=top,districts=ds,badge=badge)
    return dict(version=1,year=2021,vintage="ABS 2021 Census, G54: industry of employment by residence",sources=["abs_census"],
                rule=dict(min_lq=1.25,min_jobs=100,min_share=.02,max_per_city=5,harbor_needs_water=False,
                    text="A district needs 100 employed residents, 2% of the local workforce and at least 1.25 times the Australia-wide share in its ANZSIC industry group. The top five are ranked by the number of residents employed above the national benchmark.",
                    county_note="SA2s use the same thresholds as cities. The Census counts employed residents at home, including those who work outside the region."),
                catalog=catalog,industries={k:dict(title=v[1],au_emp=national[k],us_emp=national[k]) for k,v in CODES.items()},
                national=dict(emp=all_workers,avg_pay=None),cities=by_city,counties=areas)


def main(cache):
    raw={k:fetch(cache,*v) for k,v in {"sua":INPUTS["sua"],"aus":INPUTS["aus"],"sa2":ABS_SA2}.items()}
    cities=json.loads((OUT/"cities.json").read_text())
    citizens=build_citizens(raw,cities)
    districts=build_districts(raw,cities)
    for name,data in [("citizens",citizens),("districts",districts)]:
        (OUT/(name+".json")).write_text(json.dumps(data,ensure_ascii=False,separators=(",",":"),allow_nan=False)+"\n")
    assert len(citizens["cities"])==len(districts["cities"])==len(cities)
    print(f"{len(cities)} detailed cities; {len(districts['counties']):,} mapped SA2 district records.")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache",type=Path,required=True)
    cache=parser.parse_args().cache
    cache.mkdir(exist_ok=True,parents=True)
    main(cache)
