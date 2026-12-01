// The Almanac: what every number means and exactly where it comes from.
import { resolveTables } from "../terrain.js";
import { esc, int } from "../format.js";
import { parseHex, luminance } from "../color.js";
import { icon, glyph } from "./icon.js";

const COVER_ICON = { forest_deciduous: "l-forest", forest_evergreen: "l-forest", forest_mixed: "l-forest", cropland: "l-farmland", pasture: "l-farmland", urban: "l-developed" };
// Glyph colour that reads on a resource medallion (dark on light faces such as nuclear yellow or silver).
const inkOn = (hex) => {
  try { return /^#[0-9a-f]{6}$/i.test(hex || "") && luminance(parseHex(hex)) > 0.4 ? "#1c1710" : "#f8f0d8"; } catch { return "#f8f0d8"; }
};
const CATEGORY = { energy: "Energy", mineral: "Minerals", agri: "Agriculture" };

export function initPedia(data) {
  const tileStats = data.w.tileStats;
  const coverage = tileStats.meta.conservation[tileStats.year];
  const modal = document.getElementById("pedia");
  const card = modal.querySelector(".modal-card");
  const nav = document.getElementById("pedia-nav");
  const body = document.getElementById("pedia-body");
  const srcName = (id) => data.sources?.find((s) => s.id === id)?.title || id || "";
  let restoreFocus = null;

  const h2 = (ic, fb, text) => `<h2>${icon(ic, fb, { size: 24 })}<span>${esc(text)}</span></h2>`;

  const pages = {
    "About this map": () => `
      ${h2("pedia","📖","australiaciv")}
      <p>Explore Australia through its landscapes, cities and working life. Try the reef off Cairns, the iron ore country of the Pilbara, or the chain of cities along the east coast.</p>
      <h4>Reading the map</h4><p>Drag to travel, scroll or pinch to zoom. Select a skyline or banner to explore its urban area. Select a highlighted hex to inspect its residents, growth and land use. Search for a landmark or switch on a statistical lens and select a hex to inspect its values.</p>
      <h4>How it was built</h4><p>This Australian edition runs the original <a href="https://karpathy.ai/usaciv/" target="_blank" rel="noopener">USA Civ</a> browser application by Andrej Karpathy. Its canvas renderer draws the terrain, rivers, settlements and banners at successive levels of detail. <a href="USACIV-LICENSE.txt" target="_blank" rel="noopener">MIT licence</a>.</p>`,
    "Terrain": () => `${h2("terrain","⛰","Terrain")}<p>A spherical Albers equal-area projection keeps Australian land areas comparable. Each hex has a fixed radius of ${data.world.grid.radius} km and spans ${2 * data.world.grid.radius} km from corner to corner at every zoom. Its relief comes from measured elevations. Vegetation and land-use samples determine the mix of woodland, grass, shrub, crops and wetland. Built-up hexes where most developed samples are mapped as urban residential use suburban artwork. Houses and streets follow gently rolling ground, and steeper foothills keep a ridge behind the neighbourhood.</p><p>A close zoom displays estimated residents on each Australian land hex. Estimates use 2024 and 2025 ABS 1 km population grids calibrated to regional totals. Coastal cells include nearby coastal land and small islands. The ${tileStats.year} map represents ${int(coverage.onMap)} people, with another ${int(coverage.offshore)} in the eight jurisdictions outside the mapped coverage. Bathymetry shades the continental shelf. Surveyed coastlines, lakes, rivers and reefs supply details below the grid scale. The artwork generalises individual trees, buildings and fields.</p>`,
    "Yields": () => `${h2("y-production","⚒","Yields")}<p>The five yields count employed residents in selected industries at the 2021 Census. Each group uses the same definition for cities, states, territories and Australia.</p>${data.nation.yields.map(y=>`<h4>${glyph(y,18)} ${esc(y.label)}</h4><p>${esc(y.description)}</p>`).join("")}`,
    "Cities": () => `${h2("pop","🏙","Cities")}<p>Each skyline occupies one settlement hex. The surrounding highlight follows the overlap of its official Significant Urban Area with the map grid. City populations refer to ABS Significant Urban Areas. These boundaries can group neighbouring settlements and differ from council or greater capital city boundaries. Population estimates are for 30 June 2025. Income, rent, age and workforce characteristics are from the 2021 Census.</p><p>City View compares local industries with their share of the Australian workforce. District plaques show an urban area's specialisations. Use the map markers to locate individual facilities.</p>`,
    "Lenses": () => `${h2("layers","🗺","Map lenses")}${data.lenses.lenses.map(l=>`<h4>${esc(l.name)}</h4><p>${esc(l.description)}</p>`).join("")}`,
    "Resources": () => `${h2("resources","⛏","Resources and landmarks")}<p>The symbols locate Australian mines, generating stations, ports, airports and selected natural and cultural landmarks. Select an individual site for its source and position.</p><p>Mineral symbols identify a recorded operation. Power station capacity is nameplate megawatts for the inventory vintage. The resource map is a historical inventory.</p>`,
    "Sources": () => `${h2("pedia","📖","Sources")}<p>Data licences, publishers and the observations used in this edition.</p>${data.sources.map(v=>`<h4>${esc(v.title || v.name || v.id)}</h4><p>${esc(v.description || "")}<br><span class="muted">${esc([v.publisher,v.vintage,v.license || v.licence].filter(Boolean).join(" · "))}</span> <a href="${esc(v.homepage || v.url)}" target="_blank" rel="noopener">Source ↗</a></p>`).join("")}`,
  };

  const show = (name) => {
    if (!pages[name]) name = "About this map";
    body.innerHTML = pages[name]();
    body.scrollTop = 0;
    nav.querySelectorAll("button").forEach((b) => {
      const on = b.dataset.page === name;
      b.classList.toggle("active", on);
      b.setAttribute("aria-current", on ? "page" : "false");
    });
  };
  nav.innerHTML = `<div class="hd">Almanac</div>` + Object.keys(pages).map((p) => `<button data-page="${esc(p)}">${esc(p)}</button>`).join("");
  nav.onclick = (e) => {
    const b = e.target.closest("button[data-page]");
    if (b) show(b.dataset.page);
  };
  const close = () => {
    if (modal.hidden) return;
    modal.hidden = true;
    if (restoreFocus && document.contains(restoreFocus)) restoreFocus.focus();
    restoreFocus = null;
  };
  modal.onclick = (e) => {
    if (e.target === modal || e.target.closest("[data-close]")) close();
  };
  // Keep Tab inside the dialog.
  modal.addEventListener("keydown", (e) => {
    if (e.key !== "Tab") return;
    const f = [...card.querySelectorAll("button, a[href], [tabindex]:not([tabindex='-1'])")].filter((x) => x.offsetParent);
    if (!f.length) return;
    const first = f[0], last = f[f.length - 1];
    if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
    else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
  });

  return {
    open(page = "About this map") {
      if (modal.hidden) restoreFocus = document.activeElement;
      show(page);
      modal.hidden = false;
      (nav.querySelector("button.active") || card.querySelector("[data-close]"))?.focus();
    },
    close,
    get isOpen() {
      return !modal.hidden;
    },
  };
}
