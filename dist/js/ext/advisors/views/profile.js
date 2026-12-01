// Two Australian council views share the reference dashboards' sections, bars,
// histograms and linked-map behaviour. All readings retain their own vintage.
import { barList, histogram } from "../core/charts.js";
import { fmtValue, fmtShort, count3, int } from "../core/fmt.js";
import { rowsHighlight } from "../core/data.js";
import { esc, fin } from "../core/util.js";
import { section, segmented, sourcesHtml, tiles } from "../core/view.js";

export function mountProfile(ctx, housing) {
  const { el, data, link } = ctx;
  const areas = data.levels.counties;
  const states = data.levels.states;
  const options = housing
    ? [{value: "income", label: "Household income"}, {value: "rent", label: "Weekly rent"}]
    : [{value: "growth", label: "Growth"}, {value: "population", label: "Population"},
       {value: "density", label: "Density"}, {value: "median_age", label: "Median age"}];
  let metric = options[0].value, order = "high", picked = null, bars, distribution;
  const total = states.rows.reduce((sum, row) => sum + row.v.population, 0);
  const change = states.rows.reduce((sum, row) => sum + row.v.change, 0);
  const previous = total - change;
  if (!housing) {
    el.insertAdjacentHTML("beforeend", tiles([
      {label: "Residents", value: count3(total), sub: "8 jurisdictions · June 2025"},
      {label: "Annual change", value: (change >= 0 ? "+" : "") + count3(change), sub: "June 2024 to June 2025"},
      {label: "Growth rate", value: fmtValue("signed", previous ? change/previous : null), sub: "Across mapped areas"}
    ]));
  }
  const ctrls = section(el, {title: housing ? "Household comparisons" : "Population comparisons",
    note: housing ? "Compare 2021 Census medians in Australian dollars per week. Rent covers rented occupied private dwellings."
      : "Compare ABS regional population estimates and Census age by Statistical Area Level 2 (SA2)."});
  segmented(ctrls,{options,value: metric,label: "Measure",onChange(v){metric=v; picked=null; link.base(null); paint();}});
  const rankBody = section(el, {title: "Ranked areas"});
  segmented(rankBody, {options:[{value:"high",label:"Highest"},{value:"low",label:"Lowest"}], value:order,
    label:"Rank order",onChange(v){order=v; paint();}});
  const rankHost = document.createElement("div");
  rankBody.append(rankHost);
  const sel = document.createElement("div");
  sel.className = "adv-brushinfo";
  rankBody.append(sel);
  const histBody = section(el,{title:"Distribution", note:"Each bar counts areas in a range of values. Select a bar to highlight its areas on the map."});
  const histHost = document.createElement("div");
  histBody.append(histHost);
  const metricNote = document.createElement("p");
  metricNote.className = "adv-note";
  histBody.append(metricNote);
  const mapBtn = document.createElement("button");
  mapBtn.type = "button"; mapBtn.className = "adv-lensbtn";
  mapBtn.addEventListener("click", () => {
    const field = areas.field(metric), lens = field.lens || (metric === "population" ? "density" : null);
    ctx.setLens(lens);
  });
  histBody.append(mapBtn);
  const footer = document.createElement("div");
  el.append(footer);
  function select(r) {
    picked = r?.key || null;
    link.base(r ? rowsHighlight(areas,[r],{dim:true}) : null);
    if (r) areas.focus(r);
    readout(r);
    bars.setSelected(picked);
  }
  function readout(r) {
    const f = areas.field(metric);
    sel.innerHTML = r ? `<b>${esc(r.name)}</b> · ${esc(r.sub)} · ${esc(fmtValue(f.format,r.v[metric]))}${f.format==="aud" ? " / week" : f.key==="density" ? " people/km²" : ""}` : "";
  }
  function paint() {
    const f = areas.field(metric);
    let measured = areas.rows.filter(r => fin(r.v[metric]));
    if (metric === "growth") measured = measured.filter(r => r.v.population_prev >= 1000);
    const display = measured.slice().sort((a,b) => (order === "high" ? -1 : 1)*(a.v[metric]-b.v[metric])
      || a.name.localeCompare(b.name)).slice(0,10);
    rankHost.replaceChildren();
    bars = barList(rankHost,{rows: display.map(r => ({key:r.key, label:r.name, sub:r.sub, value:r.v[metric],
      text:fmtValue(f.format,r.v[metric]), color:housing ? "#53a88c" : "#ca8463", row:r})),rank:true,
      diverging: metric==="growth" && display.some(r=>r.v[metric]<0),selected:picked,ariaLabel:`${order === "high" ? "Highest" : "Lowest"} ${f.label}`,
      onHover: item => link.hover(item ? rowsHighlight(areas,[item.row]) : null),onClick: item => select(item.row)});
    histHost.replaceChildren();
    const density = metric === "density";
    distribution = histogram(histHost,{values: measured.map(row=>({key:row.key,v:row.v[metric]})),
      log:density, bins:24, height:135, unitLabel:"areas", label:`Distribution of ${f.label}`,
      fmt:v=>fmtShort(f.format,v), color:housing ? "#53a88c" : "#ca8463",
      onHover: bin => link.hover(bin ? rowsHighlight(areas,bin.keys.map(k=>areas.byKey.get(k)),{dim:true}) : null),
      onClick: bin => {
        picked=null; bars.setSelected(null);
        const rows=bin.keys.map(k=>areas.byKey.get(k));
        link.base(rowsHighlight(areas, rows, {dim:true}), {frame:rows.length>0});
        sel.textContent = `${int(rows.length)} areas · ${fmtValue(f.format,bin.x0)} to ${fmtValue(f.format,bin.x1)}`;
      }});
    metricNote.textContent = `${int(measured.length)} areas with a reported value.${metric === "growth" ? " Growth comparisons require at least 1,000 residents in June 2024." : ""}${density ? " The horizontal scale is logarithmic and omits zero densities." : ""}`;
    const mapped = f.lens || (metric === "population" ? "density" : null);
    mapBtn.hidden = !mapped || !ctx.app.lensById.has(mapped);
    mapBtn.textContent = metric === "population" ? "Show population density on map" : `Show ${f.label.toLowerCase()} on map`;
    footer.innerHTML = sourcesHtml(data,[f.source,...(housing ? [] : ["abs_regional_population"])], []);
    readout(picked ? areas.byKey.get(picked) : null);
  }
  paint();
  return {onMapHover(h) {
    const r = areas.rowAtCell(h.cell);
    bars.setHot(r?.key ?? null);
    distribution.setHot(r && fin(r.v[metric]) ? distribution.binOf?.(r.v[metric])?.i ?? null : null);
    if (!picked) readout(r);
  }, onMapClick(h) {
    const row = areas.rowAtCell(h.cell);
    if (!row) return false;
    select(row); return true;
  }};
}
