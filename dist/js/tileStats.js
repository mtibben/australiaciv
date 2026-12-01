import { esc, int } from "./format.js";

// Land-use groups shown as a hex's "tile yield" (world.json pct keys → group). Cover ids give the map colour.
export const LAND = [
  { key: "built", label: "Built-up", icon: "l-developed", cover: 9, keys: ["developed"] },
  { key: "farm", label: "Farmland", icon: "l-farmland", cover: 7, keys: ["crop", "pasture"] },
  { key: "forest", label: "Forest", icon: "l-forest", cover: 3, keys: ["forest"] },
  { key: "open", label: "Open land", icon: null, cover: 4, keys: ["grass", "shrub", "wetland"] },
];

export function landOf(w, cell) {
  if (!w.pct) return null;
  let best = null, tot = 0;
  for (const g of LAND) {
    const v = g.keys.reduce((a, k) => a + (w.pct[k]?.[cell] || 0), 0);
    tot += v;
    if (!best || v > best.share) best = { ...g, share: v };
  }
  if (!best || tot <= 0) return null;
  return { ...best, share: best.share / 100 };
}

export function tileData(w, cell) {
  const stats = w.tileStats;
  return {
    cell, residents: stats.population[cell], previous: stats.populationPrevious[cell],
    density: stats.density[cell], growth: stats.growth[cell], landKm2: stats.landKm2[cell],
    sa2: w.raw.counties[stats.dominantSA2[cell] ?? -1]?.name, land: landOf(w, cell),
  };
}

function decimal(n, digits) {
  return n.toLocaleString("en-AU", { maximumFractionDigits: digits });
}

export function tileFacts(w, cell) {
  const t = tileData(w, cell);
  if (t.residents == null) return [];
  const {year, previousYear} = w.tileStats;
  const change = t.growth == null ? "No prior population base"
    : (t.growth > 0 ? "+" : "") + decimal(t.growth, 2) + "%";
  return [
    [`Estimated residents · June ${year}`, int(t.residents)],
    [`Estimated residents · June ${previousYear}`, int(t.previous)],
    ["Annual population change", change],
    ["Residents per km² of land", t.density == null ? "Unavailable" : decimal(t.density, 2)],
    ["Mapped land area", int(t.landKm2) + " km²"],
    ...(t.land ? [["Leading mapped land use", t.land.label + " · " + Math.round(t.land.share * 100) + "%"]] : []),
    ...(t.sa2 ? [["Largest resident share (SA2)", t.sa2]] : []),
  ];
}

export function tileFactRows(w, cell) {
  return tileFacts(w, cell).map(([label, value]) =>
    `<div class="stat-row"><span>${esc(label)}</span><b>${esc(value)}</b></div>`).join("");
}

export function tileSummary(w, cell) {
  const t = tileData(w, cell);
  if (t.residents == null) return "";
  const detail = t.density == null ? "" : ` · ${decimal(t.density, 2)} / km²`;
  const change = t.growth == null ? "" : ` · ${t.growth > 0 ? "+" : ""}${decimal(t.growth, 2)}% in a year`;
  return `<b>${int(t.residents)}</b> est. residents in this hex · June ${w.tileStats.year}<br><span class="muted">Land ${int(t.landKm2)} km²${detail}${change}</span>`;
}
