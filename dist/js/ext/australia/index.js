import { coordinates, project, unproject } from "../../../geo.js";
import { fillPath } from "../../hex.js";
import { esc, int, dollars } from "../../format.js";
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
  let selectedCell = null, placeId = null;
  const grid = app.w.grid;
  const byId = new Map();
  const clearExtra = () => { selectedCell = null; placeId = null; };
  app.clearExtra = clearExtra;
  const almanac = () => app.pedia.open("Sources");
  const load = name => fetch("data/"+name+".json").then(r => { if (!r.ok) throw Error("Could not load "+name); return r.json(); });
  const centre = cell => at(grid.cx(cell), grid.cy(cell));
  const hexName = cell => app.data.world.counties[app.data.world.county[cell]]?.name || app.data.world.states[app.data.world.owner[cell]].name;
  async function openHex(cell, fly) {
    if (!(app.data.world.owner[cell] >= 0)) return;
    app.clearSelection();
    selectedCell = cell;
    if (fly) app.flyTo(grid.cx(cell), grid.cy(cell), Math.max(app.cam.scale, 1.75));
    app.hash.update();
    app.invalidate();

    const index = app.w.tileStats.dominantSA2[cell];
    const counties = index == null ? null : await app.loadCounties();
    if (selectedCell !== cell) return;
    const values = counties?.rows[index];
    const area = values && Object.fromEntries(counties.columns.map((key, j) => [key, values[j]]));
    const links = app.data.sources.filter(s => s.id === "abs_population" || (area && s.id === "abs_census"));
    showPanel({kind:"hex", kindLabel:"Map hex", title:hexName(cell), stripe:"#c9a45c",
      sub:esc(coordinates(...centre(cell))),
      sections:[
        {title:"At this hex", html:tileFactRows(app.w, cell)},
        area && {title:"Statistical area · " + esc(area.name), html:
          row("Residents · June 2025", int(area.population)) +
          row("Residents / km²", area.density?.toLocaleString("en-AU", {maximumFractionDigits:2})) +
          row("Annual population change", area.growth == null ? null : (100 * area.growth).toFixed(2) + "%")},
        {title:"2021 Census", html:area
          ? `<p>Regional medians for ${esc(area.name)}, the statistical area contributing the most residents to this hex.</p>` +
            row("Median age", area.median_age == null ? null : area.median_age + " years") +
            row("Weekly household income", dollars(area.income)) + row("Weekly rent", dollars(area.rent))
          : "<p>No regional median is assigned to this hex.</p>"},
      ],
      foot:links.map(s => sourceLink(s.title,s.homepage)).join(" · "),
      onClose:app.clearSelection, onPedia:almanac});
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
  app.extraSelection = () => placeId ? {kind:"place",name:byId.get(placeId)?.name || placeId} : selectedCell != null ? {kind:"hex",name:hexName(selectedCell)} : null;
  // The native renderer paints lens.values by hex; this layer only handles inspection.
  app.registerStaticLayer({
    id:"statistical-hex", z:25,
    visible:()=>statistical.has(app.state.lens?.id) && !app.mode,
    sig:()=>selectedCell,
    draw(ctx,vp) {
      if (selectedCell == null) return;
      ctx.strokeStyle = "#fff2b8";
      ctx.lineWidth = 1.6 / vp.s;
      ctx.stroke(fillPath(grid, [selectedCell]));
    },
    hit(x,y) {
      const cell = grid.cellAt(x,y);
      return app.data.world.owner[cell] >= 0 ? cell : null;
    },
    tooltip(cell) {
      const lens = app.state.lens;
      return `<b>${esc(hexName(cell))} · map hex</b><br>${esc(lens.name)} · ${esc(formatLensValue(lens,lens.values[cell]))}`;
    },
    click(cell) { openHex(cell,false); return true; },
  });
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
  app.hash.register("point",{
    get:()=>selectedCell == null ? null : centre(selectedCell).map(v=>v.toFixed(5)).join(","),
    set:p=>{
      if (!p) { if (selectedCell != null) app.clearSelection(); return; }
      const point=p.split(",").map(Number);
      if (point.length===2 && point.every(Number.isFinite)) openHex(grid.cellAt(...xy(...point)), !app.hash.value("at"));
    },
  });
}
