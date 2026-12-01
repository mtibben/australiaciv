// Australian table and map links for the native Advisors widgets.
import { frameBox } from "./frame.js";

function makeLevel(def) {
  const fields = new Map(def.fields.map(field => [field.key, field]));
  return {...def, byKey: new Map(def.rows.map(row => [row.key, row])),
    field: key => fields.get(key) || null, value: (row, key) => row.v[key] ?? null};
}

export function buildData(app, places = app.data.counties) {
  if (!places?.rows || !places?.columns) throw new Error("The Australian statistical areas could not be loaded.");
  const { raw, grid } = app.w;
  const stateCells = raw.states.map(() => []);
  const areaCells = raw.counties.map(() => []);
  raw.owner.forEach((owner, i) => {
    if (owner >= 0) stateCells[owner].push(i);
    const county = raw.county[i];
    if (county >= 0) areaCells[county].push(i);
  });

  const fields = places.fields.filter(field => field.key !== "geoid");
  const areas = places.rows.map((values, i) => {
    const v = Object.fromEntries(places.columns.map((key, j) => [key, values[j]]));
    return {key: v.geoid, name: v.name, sub: v.state, level: "counties", ref: i, v};
  });
  function focus(cells, xy) {
    const xs = cells.map(i => grid.cx(i)), ys = cells.map(i => grid.cy(i));
    if (xy) { xs.push(xy[0]); ys.push(xy[1]); }
    if (!xs.length) return;
    const r = grid.R * 2;
    frameBox(app, {x0: Math.min(...xs)-r, y0: Math.min(...ys)-r,
                   x1: Math.max(...xs)+r, y1: Math.max(...ys)+r}, {pad: 24, maxScale: 2.4});
  }
  const counties = makeLevel({
    id: "counties", label: "Statistical areas", noun: "statistical area", fields, rows: areas,
    rowAtCell: cell => areas[raw.county[cell]] || null,
    highlight: rows => ({
      cells: new Set(rows.flatMap(row => areaCells[row.ref])),
      // A compact city SA2 can be a fraction of one hex. Give it a point on
      // its own polygon rather than assigning the neighbouring area's cell.
      areaPoints: rows.filter(row => !areaCells[row.ref].length).map(row => places.locations[row.ref])
    }),
    cellsOf: row => areaCells[row.ref],
    focus: row => focus(areaCells[row.ref], places.locations[row.ref])
  });

  const stateRows = raw.states.map((state, i) => {
    const all = areas.filter(r => r.v.state === state.abbr);
    const total = key => all.reduce((n, row) => n + (row.v[key] || 0), 0);
    const population = total("population"), previous = total("population_prev");
    const change = population - previous;
    return {key: state.abbr, name: state.name, sub: state.abbr, level: "states", ref: i,
      v: {name: state.name, state: state.abbr, population, population_prev: previous, change,
          growth: previous ? change / previous : null}};
  });
  const stateKeys = new Set(["name", "population", "population_prev", "change", "growth"]);
  const states = makeLevel({
    id: "states", label: "States & territories", noun: "jurisdiction", rows: stateRows,
    fields: fields.filter(f => stateKeys.has(f.key)).map(f => f.key === "name" ? {...f, label: "Jurisdiction"} :
      {...f, lens: null, description: f.description + " Aggregated from the included statistical areas."}),
    rowAtCell: cell => stateRows[raw.owner[cell]] || null,
    highlight: rows => ({states: new Set(rows.map(row => row.ref))}),
    cellsOf: row => stateCells[row.ref],
    focus: row => focus(stateCells[row.ref])
  });
  const sources = new Map(places.sources.map(src => [src.id, src]));
  return {app, levels: {states, counties}, countiesOffMap: areaCells.filter(cells => !cells.length).length,
          source: id => sources.get(id), vintage: places.vintage};
}

export function rowsHighlight(level, rows, opts = {}) {
  if (!rows?.length) return null;
  const first = rows[0];
  const label = rows.length === 1 ? [first.name, first.level === "states" ? "" : first.sub].filter(Boolean).join(", ") :
    `${rows.length.toLocaleString("en-AU")} ${level.label.toLowerCase()}`;
  const h = level.highlight(rows);
  if (h.cells && !h.cells.size && !h.areaPoints?.length) return null;
  return {...h, dimOthers: !!opts.dim, color: opts.color, label: opts.label ?? label};
}
