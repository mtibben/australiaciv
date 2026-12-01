import { areaAt, coordinates, pathFrom, project, unproject } from "../../../geo.js";
import { css, parseHex, rampColor } from "../../color.js";
import { esc, int, dollars } from "../../format.js";
import { lensScale } from "../../world.js";
import { formatLensValue } from "../../ui/lenses.js";
import { tileFactRows } from "../../tileStats.js";
import { showPanel } from "../../ui/infoPanel.js";

const landmarkIllustrations = new Map([
  ["uluru", "Illustration of Uluṟu rising from the red desert plain"],
  ["sydney-opera-house", "Illustration of the Sydney Opera House’s sunlit shell roofs across the harbour"],
  ["great-barrier-reef", "Aerial illustration of a deep blue channel winding through turquoise Great Barrier Reef flats"],
  ["purnululu", "Illustration of the orange and charcoal bands on Purnululu’s sandstone domes"],
]);

const statistical = new Set(["density", "growth", "income", "rent", "age"]);
const slug = name => String(name).normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
const row = (label, value) => `<div class="stat-row"><span>${esc(label)}</span><b>${esc(value ?? "No data")}</b></div>`;
const sourceLink = (label, url) => /^https?:\/\//.test(url || "") ? `<a href="${esc(url)}" target="_blank" rel="noopener">${esc(label)} ↗</a>` : esc(label);

export async function install(app) {
  const [dx, dy] = app.data.world.au.offset;
  const at = (x,y) => unproject(x-dx,y-dy);
  const xy = (lon,lat) => { const p = project(lon,lat); return [p[0]+dx,p[1]+dy]; };
  let regions, regionPromise, regionPoint = null, pendingPoint = null, placeId = null;
  const byId = new Map();
  const clearExtra = () => { regionPoint = null; pendingPoint = null; placeId = null; };
  app.clearExtra = clearExtra;
  let regionName = "";
  const almanac = () => app.pedia.open("Sources");
  const load = name => fetch("data/"+name+".json").then(r => { if (!r.ok) throw Error("Could not load "+name); return r.json(); });
  function loadRegions() {
    if (!regionPromise) regionPromise = Promise.all([load("population"),load("census")]).then(([pop,census]) => {
      regions = {pop,census,areas:pop.areas};
      app.invalidate();
      return regions;
    }).catch(error => {regionPromise=null; throw error;});
    return regionPromise;
  }
  function valueFor(a,id) {
    if (id === "growth") return a.growth == null ? null : a.growth/100;
    return id === "density" ? a.density : regions.census.areas[a.id]?.[id];
  }
  function openArea(a,point,fly) {
    if (!a) return;
    const cell = app.w.grid.cellAt(...xy(...point));
    app.clearSelection();
    regionPoint = point.join(",");
    regionName = a.name;
    const c = regions.census.areas[a.id] || {};
    const fields = [
      row("Residents · June 2025", int(a.population)), row("Residents / km²", a.density?.toLocaleString("en-AU",{maximumFractionDigits:2})),
      row("Annual population change", a.growth == null ? null : a.growth+"%"),
    ];
    showPanel({kind:"area",kindLabel:"Statistical Area Level 2",title:a.name,
      sub:`ABS ${esc(a.id)} · ${esc(coordinates(...point))}`,stripe:"#c9a45c",
      sections:[...(cell >= 0 && app.w.tileStats.population[cell] != null ? [{title:"At this hex",html:tileFactRows(app.w,cell)}] : []),{title:"Statistical area population",html:fields.join("")},{title:"2021 Census",html:
        row("Median age",c.age == null ? null : c.age+" years")+row("Weekly household income",dollars(c.income))+row("Weekly rent",dollars(c.rent))}],
      foot:[sourceLink("ABS Regional Population",regions.pop.source),sourceLink("ABS Census",regions.census.source)].join(" · "),
      onClose:app.clearSelection,onPedia:almanac});
    if (fly) app.flyTo(...xy(...point),Math.max(app.cam.scale,1.75));
    app.hash.update();
    app.invalidate();
  }
  function selectPlace(place, fly=true) {
    if (!place) return;
    app.clearSelection();
    const id = String(place.id ?? slug(place.name));
    placeId = id;
    const source = app.data.sources.find(s=>s.id===place.source);
    const url = place.url || source?.homepage || source?.url || place.source;
    const kind = place.kindLabel || place.subtitle || place.kind || (place.iata || place.hub ? "Airport" : place.calls != null || place.type === "coastal" ? "Port" : "Place");
    const coords = Number.isFinite(place.lon) && Number.isFinite(place.lat) ? [place.lon,place.lat] :
      Number.isFinite(place.x) ? at(place.x,place.y) : at(app.w.grid.cx(place.cell),app.w.grid.cy(place.cell));
    const type = app.w.resources?.typeById.get(place.type);
    const stats = [];
    if (Number.isFinite(place.value)) stats.push(row(type?.name || "Recorded value",int(place.value)+" "+(type?.unit || "")));
    if (Number.isFinite(place.enplanements)) stats.push(row("Departing passengers"+(place.year ? " · "+place.year : ""),int(place.enplanements)));
    if (Number.isFinite(place.calls)) stats.push(row("Vessel calls"+(place.callsYear ? " · "+place.callsYear : ""),int(place.calls)));
    for (const [field,label] of [["loaded","Cargo loaded"],["discharged","Cargo discharged"]]) {
      if (Number.isFinite(place[field])) stats.push(row(label+" · 2020–21",int(place[field])+" t"));
    }
    const anchor = app.mapArt?.model.siteAnchor(place);
    const cell = anchor?.cell ?? place.cell;
    const facts = cell >= 0 ? tileFactRows(app.w, cell) : "";
    const desc = place.description || place.detail || "";
    const illustration = landmarkIllustrations.get(id);
    const plate = illustration ? `<img class="au-plate" src="assets/${esc(id)}.jpg" alt="${esc(illustration)}">` : "";
    showPanel({kind:"place",kindLabel:type?.name || (place.kind === "natural" ? "Natural wonder" : kind), title:place.name,
      sub:esc([place.state,coordinates(...coords)].filter(Boolean).join(" · ")),stripe:type?.color || "#d9b56a",
      sections:[(desc || plate) && {title:esc(place.subtitle || "About this place"),html:(desc ? `<p>${esc(desc)}</p>` : "") + plate},
        stats.length && {title:"Recorded activity",html:stats.join("")},
        facts && {title:"At this hex",html:facts}],
      foot:sourceLink(place.sourceName || source?.publisher || "Data source",url),onClose:app.clearSelection,onPedia:almanac});
    if (fly) {
      const point = anchor ? [anchor.x, anchor.y] : place.cell >= 0
        ? [app.w.grid.cx(place.cell), app.w.grid.cy(place.cell)] : xy(...coords);
      app.flyTo(...point, Math.max(app.cam.scale, 2.2));
    }
    app.hash.update();
  }
  app.describeGround = cell => {
    const panel = app.panels.element;
    if (panel.hidden || panel.dataset.kind !== "state") return;
    panel.querySelector(".au-ground")?.remove();
    const w=app.data.world, au=w.au;
    const region=au.regionNames[au.region[cell]], biome=au.biomes[au.biome[cell]];
    const html=`<section class="cp-section au-ground"><h3>At this hex</h3>
      ${tileFactRows(app.w, cell)}
      ${row("Bioregion",region)}${row("Landscape",biome)}${row("Mean elevation",int(w.elev[cell])+" m")}
      ${row("Cell centre",coordinates(...at(app.w.grid.cx(cell),app.w.grid.cy(cell))))}</section>`;
    panel.querySelector(".cp-head").insertAdjacentHTML("afterend",html);
  };
  app.selectPlace = selectPlace;
  app.extraSelection = () => placeId ? {kind:"place",name:byId.get(placeId)?.name || placeId} : regionPoint ? {kind:"SA2",name:regionName} : null;
  const makePaths = new WeakMap();
  app.registerStaticLayer({
    id:"sa2", z:25,
    visible:()=>!!regions && statistical.has(app.state.lens?.id) && !app.mode,
    draw(ctx,vp) {
      const lens=app.state.lens, scale=lensScale(lens), ramp=lens.ramp.map(parseHex), band=app.state.band;
      ctx.translate(dx,dy);
      for (const a of regions.areas) {
        let item=makePaths.get(a);
        if (!item) {
          const [w,s,e,n]=a.bbox, corners=[[w,s],[w,n],[e,s],[e,n]].map(([lon,lat])=>xy(lon,lat));
          item={box:[Math.min(...corners.map(p=>p[0])),Math.min(...corners.map(p=>p[1])),Math.max(...corners.map(p=>p[0])),Math.max(...corners.map(p=>p[1]))]};
          makePaths.set(a,item);
        }
        const [x0,y0,x1,y1]=item.box;
        if (x1<vp.x0||x0>vp.x1||y1<vp.y0||y0>vp.y1) continue;
        item.path ??= pathFrom(a.rings,true,true);
        const value=valueFor(a,lens.id), t=value==null ? null : scale(value);
        ctx.fillStyle=t==null ? "#55534d" : band && (t<band[0]||t>band[1]) ? "#2b3540" : css(rampColor(ramp,t));
        ctx.fill(item.path,"evenodd");
        if (vp.s>0.7) {ctx.lineWidth=0.45/vp.s;ctx.strokeStyle="rgba(30,26,34,.35)";ctx.stroke(item.path);}
        if (regionPoint && regionName===a.name) {ctx.strokeStyle="#fff2b8";ctx.lineWidth=1.6/vp.s;ctx.stroke(item.path);}
      }
    },
    hit:(x,y)=>areaAt(regions.areas,...at(x,y)),
    tooltip:a=>`<b>${esc(a.name)}</b><br>${esc(app.state.lens.name)} · ${esc(formatLensValue(app.state.lens,valueFor(a,app.state.lens.id)))}<br><span class="muted">Statistical Area Level 2</span>`,
    click:(a,event)=>{openArea(a,at(...app.cam.toWorld(event.x,event.y)).map(n=>+n.toFixed(5)),false);return true;},
  });
  app.on("lens",l=>{if(statistical.has(l?.id)) loadRegions();});
  if(statistical.has(app.state.lens?.id)) loadRegions();
  app.on("mapclick",e=>{
    if(!app.mode && e.resource && !e.banner) {selectPlace(e.resource,false);return true;}
    return false;
  });
  const [wonders,infra,legacy] = await Promise.all([app.loadData("wonders"),app.loadData("infrastructure"),load("places")]);
  const ports = infra?.ports || [];
  const airports = infra?.airports || [];
  const items=[...(wonders?.wonders || []),...ports,...airports,...(app.data.resources?.items || [])];
  const transportLabels = new Map([
    ...ports.map(place => [place, "Port"]),
    ...airports.map(place => [place, "Airport"]),
  ]);
  for (const p of items) {
    p.id = String(p.id ?? slug(p.name));
    byId.set(p.id,p);
  }
  for (const p of legacy) if (p.kind!=="city") {
    const key=byId.get(p.id) || items.find(it=>slug(it.name)===slug(p.name));
    if(key) { byId.set(p.id,key); Object.assign(key,{subtitle:key.subtitle || p.subtitle,description:key.description || p.description,sourceName:key.sourceName || p.sourceName,url:key.url || p.source}); }
    else byId.set(p.id,p);
  }
  app.search.addPlaces([...new Set(byId.values())], place =>
    transportLabels.get(place) || app.w.resources?.typeById.get(place.type)?.name ||
    place.kindLabel || place.subtitle || place.kind || "Place");
  app.hash.register("place",{get:()=>placeId,set:id=>{
    if (!id) {if(placeId) app.clearSelection();return;}
    const c=app.cityById.get(id)||app.data.cities.find(c=>slug(c.name)===id || c.slug===id);
    if(c){app.selectCity(c,{fly:!app.hash.value("at")});return;}
    if(byId.has(id))selectPlace(byId.get(id),!app.hash.value("at"));
  }});
  app.hash.register("point",{get:()=>pendingPoint || regionPoint,set:async p=>{
    if(!p){if(regionPoint)app.clearSelection();pendingPoint=null;return;}
    const point=p.split(",").map(Number);
    if(point.length!==2 || !point.every(Number.isFinite))return;
    pendingPoint=p;
    await loadRegions();
    if(pendingPoint===p){pendingPoint=null;openArea(areaAt(regions.areas,...point),point,!app.hash.value("at"));}
  }});
}
