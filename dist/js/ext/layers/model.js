// Build the static map layers and place the site miniatures inside their geographic hexes.
// Source records keep their surveyed positions. siteAnchor(recordOrId) returns the displayed
// world position and hex for selection, independently of the current zoom or visible layers.
import { siteLayout } from "./site-layout.js";
import { surfaceFor } from "./site-surface.js";
import { prepareNetwork, prepareRoutes, portTier, airportTier } from "../../render/art/improvements.js";
import { prepareCellSet, fortKind, isAirfieldName } from "../../render/art/sites.js";

const clamp = (v, a, b) => Math.max(a, Math.min(b, v));

/**
 * What each wonder looks like, by wonders.json id: the motif names a sprite in render/art/sites.js WONDER_MOTIFS.
 * Picked by hand from what the site is (a canyon, a forest, a statue, …); ids not listed get a generic motif for
 * their kind (see sites.js drawWonder).
 */
export const WONDER_MOTIF_BY_ID = {
  // national parks and park units
  "nps-GRCA": "canyon", "nps-ZION": "canyon",
  "nps-ROMO": "peak", "nps-GLAC": "peak", "nps-GRTE": "peak", "nps-YOSE": "peak",
  "nps-GRSM": "forest", "nps-OLYM": "forest", "nps-ACAD": "forest", "nps-CUVA": "forest", "nps-INDU": "forest",
  "nps-JOTR": "desert",
  "nps-YELL": "geyser", "nps-HOSP": "geyser",
  "nps-JEFF": "arch", "nps-MALL": "obelisk",
  "nps-GOGA": "bridge", "nps-GATE": "coast", "nps-GUIS": "coast",
  "nps-LAKE": "dam",
  // landmarks
  "nps-STLI": "statue", "nhl-66000808": "mission", "nhl-84003872": "gantry", "nhl-66000899": "mound",
  "nhl-66000496": "adobe", "nhl-87002652": "ballpark", "nps-INDE": "brickhall", "nhl-66000826": "rotunda",
  "nps-MORU": "carved", "nhl-66000377": "quarter", "nps-WRBR": "flight", "nps-GOSP": "spike",
};
const UNI_MOTIFS = ["hall", "redhall", "spire"];

export function wonderMotif(x) {
  if (x.motif) return x.motif;
  const m = WONDER_MOTIF_BY_ID[x?.id];
  if (m) return m;
  if (x?.kind === "university") return UNI_MOTIFS[hashStr(x.id) % 3];
  return null; // drawWonder falls back to a generic motif by kind and variant
}

// Zoom rules (hex radius in css px) and sizes (css px), per site kind. Exported for the gallery and the docs.
export const SITE_RULES = {
  port: {
    minRpx: (p) => (p.rank <= 12 ? 10 : p.rank <= 50 ? 22 : 40),
    size: (tier, Rpx) => clamp(Rpx * [1.0, 0.86, 0.72][tier], 13, [66, 58, 50][tier]),
  },
  airport: {
    minRpx: (tier) => [10, 15, 22, 36, 36][tier],
    size: (tier, Rpx) => clamp(Rpx * [1.0, 0.86, 0.72, 0.62, 0.62][tier], 12, [62, 54, 46, 40, 40][tier]),
  },
  fort: {
    minRpx: (f) => (f.tier === "major" ? 8 : f.tier === "base" ? 22 : 40),
    size: (tier, Rpx) => clamp(Rpx * (tier === "major" ? 1.0 : tier === "base" ? 0.8 : 0.62), 12, tier === "major" ? 66 : 52),
  },
  wonder: {
    minRpx: () => 2.4,
    size: (rank, Rpx) => clamp(Rpx * 1.3, rank <= 5 ? 15 : 13, 88),
  },
};

export function createModel(w, { useBaked = true, buildPaths = true } = {}) {
  const m = {
    w, useBaked, version: 0, data: {},
    net: null, ports: [], airports: [], installations: [], ranges: [], parks: [], wonders: [], routes: [],
    rangeById: new Map(), sitesById: new Map(), sitesByCell: new Map(),
    _vis: new Map(),
  };
  m.siteAnchor = (placeOrId) => {
    const it = m.sitesById.get(typeof placeOrId === "object" ? placeOrId?.id : placeOrId);
    return it ? { x: it.x, y: it.y, cell: it.cell } : null;
  };
  m.setData = (name, data) => {
    m.data[name] = data || null;
    if (name === "infrastructure") {
      m.net = data && buildPaths ? prepareNetwork(w, data) : null;
      m.ports = (data?.ports || []).filter(x => siteCell(w.grid, x) >= 0).map((p) => ({
        kind: "port", data: p, cell: siteCell(w.grid, p), tier: portTier(p), prio: 300 + (p.rank || 999),
        minRpx: SITE_RULES.port.minRpx(p),
      }));
      m.airports = (data?.airports || []).filter(x => siteCell(w.grid, x) >= 0).map((a, k) => {
        const tier = airportTier(a);
        return { kind: "airport", data: a, cell: siteCell(w.grid, a), tier, prio: 400 + tier * 1000 + k, minRpx: SITE_RULES.airport.minRpx(tier) };
      });
    } else if (name === "military") {
      m.installations = (data?.installations || []).filter(x => siteCell(w.grid, x) >= 0).map((f, k) => ({
        kind: "fort", data: f, cell: siteCell(w.grid, f), tier: f.tier, fort: fortKind(f.component), prio: 200 + k,
        minRpx: SITE_RULES.fort.minRpx(f), muted: f.status && f.status !== "act", coastal: nearWater(w, siteCell(w.grid, f)), airfield: isAirfieldName(f.name),
      }));
      m.ranges = (buildPaths ? data?.ranges || [] : []).filter((r) => Array.isArray(r.cells) && r.cells.length).map((r) => ({ range: r, ...prepareCellSet(w, r.cells) }));
      m.rangeById = new Map(m.ranges.map((r) => [r.range.id, r]));
    } else if (name === "wonders") {
      m.wonders = (data?.wonders || []).filter(x => siteCell(w.grid, x) >= 0).map((x, k) => ({
        kind: "wonder", data: x, cell: siteCell(w.grid, x), wkind: x.kind, prio: (x.rank || 99) * 4 + k * 0.01, minRpx: SITE_RULES.wonder.minRpx(),
        variant: hashStr(x.id) % 3, motif: wonderMotif(x),
      }));
      m.parks = (buildPaths ? data?.wonders || [] : []).filter((x) => x.kind === "natural" && Array.isArray(x.cells) && x.cells.length > 1)
        .map((x) => ({ wonder: x, ...prepareCellSet(w, x.cells) }));
    } else if (name === "trade") {
      m.routes = data && buildPaths ? prepareRoutes(w, data) : [];
    }
    place(m);
    m._vis.clear();
    m.version++;
  };
  return m;
}

// The land-associated data cell can be far inland for an offshore site. The anchor
// cell includes the sea grid and represents the actual coordinates.
function siteCell(grid, site) {
  if (!site) return -1;
  const valid = i => Number.isInteger(i) && i >= 0 && i < grid.size;
  if (valid(site.anchorCell)) return site.anchorCell;
  if (Number.isFinite(site.x) && Number.isFinite(site.y)) {
    const cell = grid.cellAt(site.x, site.y);
    if (valid(cell)) return cell;
  }
  return valid(site.cell) ? site.cell : -1;
}

function hashStr(s) {
  let h = 2166136261;
  for (const ch of String(s)) h = Math.imul(h ^ ch.charCodeAt(0), 16777619);
  return h >>> 0;
}

function nearWater(w, cell) {
  if (w.water?.[cell]) return true;
  for (let d = 0; d < 6; d++) {
    const j = w.grid.neighbour(cell, d);
    if (j >= 0 && w.water?.[j]) return true;
  }
  return false;
}

// Sprite bounds from the native painters, in nominal glyph diameters about the anchor.
// Retain the full plinth, overhanging eaves, shadows and the top-three wonder star.
const HUB_BOX = [-0.625, -0.625, 0.625, 0.625];
const SPRITE_BOXES = {
  wonder: [-0.60, -0.725, 0.60, 0.55],
  fort: [-0.625, -0.675, 0.625, 0.575],
  port: HUB_BOX, airport: HUB_BOX,
};

function spriteExtent(it, nx, ny) {
  const [left, top, right, bottom] = SPRITE_BOXES[it.kind];
  return nx * (nx < 0 ? left : right) + ny * (ny < 0 ? top : bottom);
}

/** Bounds of the painted sprite in the units used by the supplied anchor and diameter. */
export function siteBounds(it, x, y, diameter) {
  const [left, top, right, bottom] = SPRITE_BOXES[it.kind];
  return [x + left * diameter, y + top * diameter, x + right * diameter, y + bottom * diameter];
}

// Positions are symmetric in the tile, in hex radii. The first choice for a single
// city site is the south point, clear of the city banner. An unoccupied tile has
// room for its single site directly at the centre.
function interiorSlots(count, hasCity) {
  if (count === 1 && !hasCity) return [[0, 0]];
  let directions;
  if (count === 2) directions = hasCity ? [150, 30] : [180, 0];
  else if (count === 4 && hasCity) directions = [90, 0, 180, 270];
  else directions = Array.from({ length: count }, (_, i) => 90 + 360 * i / count);
  const radius = hasCity ? 0.62 : count === 2 ? 0.40 : 0.49;
  return directions.map(angle => [radius * Math.cos(angle * Math.PI / 180), radius * Math.sin(angle * Math.PI / 180)]);
}

// Fit the painted rectangle against the six hex edges, the centre reserved for
// the city, and the perpendicular bisectors between neighbouring pieces.
function sizeLimit(it, slots, index, hasCity) {
  const [x, y] = slots[index];
  let limit = Infinity;
  const margin = 0.018;
  for (let edge = 0; edge < 6; edge++) {
    const angle = edge * Math.PI / 3, nx = Math.cos(angle), ny = Math.sin(angle);
    const gap = Math.sqrt(3) / 2 - x * nx - y * ny;
    limit = Math.min(limit, (gap - margin) / spriteExtent(it, nx, ny));
  }
  if (hasCity) {
    const r = Math.hypot(x, y);
    limit = Math.min(limit, (r - 0.31 - margin) / spriteExtent(it, -x / r, -y / r));
  }
  for (const [sx, sy] of slots) {
    const dx = sx - x, dy = sy - y, distance = Math.hypot(dx, dy);
    if (!distance) continue;
    limit = Math.min(limit, (distance / 2 - margin) / spriteExtent(it, dx / distance, dy / distance));
  }
  return limit;
}

const HEX_NORMALS = Array.from({length:6}, (_,i) => [Math.cos(i*Math.PI/3), Math.sin(i*Math.PI/3)]);

function surfaceKind(it) {
  if (it.kind === 'port') return 'harbour';
  if (it.kind === 'airport' && (it.data.airportType === 'seaplane_base' || /seaplane/i.test(it.data.name))) return 'marine';
  if (it.motif === 'reef' || it.motif === 'shark-bay') return 'marine';
  if (it.motif === 'salt-lake') return 'lakebed';
  return 'dry';
}

// Bound the entire painted rectangle by the hex, the city's core circle and
// rectangles allocated earlier in the same hex. Distances here are kilometres.
function roomAt(w,it,cell,x,y,occupied,cap) {
  const {grid}=w, R=grid.R, dx=x-grid.cx(cell), dy=y-grid.cy(cell);
  const margin=.015*R, bounds=SPRITE_BOXES[it.kind];
  let size=cap;
  for (const [nx,ny] of HEX_NORMALS) {
    const gap=grid.W/2 - dx*nx - dy*ny - margin;
    size=Math.min(size, gap/spriteExtent(it,nx,ny));
  }
  if (w.cityByCell.has(cell)) {
    const radius=Math.hypot(dx,dy);
    if (radius < .31*R+margin) return 0;
    size=Math.min(size,(radius-.31*R-margin)/spriteExtent(it,-dx/radius,-dy/radius));
  }
  for (const other of occupied.get(cell) || []) {
    const [l,t,r,b]=other;
    // Separation in either axis is sufficient for two sprite envelopes.
    size=Math.min(size,Math.max((l-x-margin)/bounds[2],(x-r-margin)/-bounds[0],
                               (t-y-margin)/bounds[3],(y-b-margin)/-bounds[1]));
  }
  return Math.max(0,size);
}

function surveyedPosition(w,surface,it,sourceCell,ideal,target,occupied,cache) {
  const {grid}=w,R=grid.R,kind=it.surfaceKind;
  const sx=it.data.x ?? grid.cx(sourceCell), sy=it.data.y ?? grid.cy(sourceCell);
  const source=surface.surfaceAt(sx,sy);
  const sourceEdges=surface.edgesNear(sx,sy,R*2);
  const coastal = ring => ring.type === 'land';
  const coast=surface.nearest(sx,sy,sourceEdges,coastal);
  const river=kind === 'harbour' ? surface.nearest(sx,sy,sourceEdges,ring=>ring.type==='river') : null;
  // A surveyed inland harbour can lie up a tidal river. Use its channel when
  // it is closer to the source than the sea, without dragging it to the mouth.
  let waterfront=coast;
  if (river && (!coast || river.distance < coast.distance)) waterfront=river;
  if (waterfront?.distance > R*1.15) waterfront=null;
  const homeRing=source.land || (coast?.distance <= R*.85 ? coast.edge.ring : null);
  const bounds=SPRITE_BOXES[it.kind];
  const checkCell = (cell) => {
    if (!cache.has(cell)) {
      const cx=grid.cx(cell),cy=grid.cy(cell),edges=surface.edgesNear(cx,cy,2*R), samples=[];
      // A fixed sub-hex lattice provides candidate positions in estuaries and
      // crowded city tiles. Coast normals below resolve narrow peninsulas and islands.
      for (let iy=-8; iy<=8; iy++) for (let ix=-7; ix<=7; ix++) {
        const px=cx+(ix+(iy%2)*.5)*R/8,py=cy+iy*R/8;
        if (grid.cellAt(px,py)===cell) samples.push([px,py]);
      }
      cache.set(cell,{cx,cy,edges,samples});
    }
    const {cx,cy,edges,samples}=cache.get(cell);
    const extra=[[sx,sy],ideal,[cx,cy]];
    // Project onto the nearest shore/channel from the source and a few interior
    // points. Both normals are tested because ring winding differs by feature.
    if (coast || waterfront) {
      const rings = ring => kind === 'harbour' && waterfront ? ring === waterfront.edge.ring :
        kind==='dry' && homeRing ? ring===homeRing : ring.type !== 'river';
      const probes=[[sx,sy],ideal,[cx,cy],[cx-R*.5,cy],[cx+R*.5,cy],[cx,cy-R*.5],[cx,cy+R*.5]];
      // A quay can sit on a narrow, winding harbour arm. Sample that stretch
      // around the real terminal, not only the part nearest the hex centre.
      if (kind==='harbour') for (const [nx,ny] of HEX_NORMALS) for (const r of [.055,.105,.16,.32])
        probes.push([sx+nx*R*r,sy+ny*R*r]);
      for (const [ox,oy] of probes) {
        const foot=surface.nearest(ox,oy,edges,rings);
        if (!foot || foot.distance>2.3*R) continue;
        const e=foot.edge,len=Math.hypot(e.u-e.x,e.v-e.y),nx=(e.v-e.y)/len,ny=(e.x-e.u)/len;
        for (const offset of [.006,.035,.095,.23,.4]) for (const sign of [-1,1])
          extra.push([foot.x+nx*offset*R*sign,foot.y+ny*offset*R*sign]);
      }
    }
    if (homeRing && kind==='dry' && homeRing.xmax-homeRing.xmin<3*R && homeRing.ymax-homeRing.ymin<3*R) {
      // The national lattice can step over an entire inhabited Torres Strait
      // island. Sample its own extent to find room for an in-scale runway.
      for (let ix=1;ix<14;ix++) for (let iy=1;iy<14;iy++) extra.push([
        homeRing.xmin+(homeRing.xmax-homeRing.xmin)*ix/14,
        homeRing.ymin+(homeRing.ymax-homeRing.ymin)*iy/14
      ]);
    }
    let best=null;
    for (const [x,y] of [...extra,...samples]) {
      if (grid.cellAt(x,y)!==cell) continue;
      const native=roomAt(w,it,cell,x,y,occupied,target);
      if (native<=0) continue;
      const at=surface.surfaceAt(x,y);
      if (kind === 'marine' ? at.land || at.lake : !at.land || (kind!=='lakebed' && at.lake)) continue;
      if (kind==='dry' && homeRing && at.land!==homeRing) continue;
      if (kind==='lakebed' && source.lake && at.lake!==source.lake) continue;
      const shore=kind==='harbour' && waterfront ? surface.nearest(x,y,edges,r=>r===waterfront.edge.ring) : null;
      if (kind==='harbour' && waterfront && (!shore || shore.distance>R*.045)) continue;
      const diameter=kind==='harbour' ? native : surface.edgeLimit(x,y,bounds,native,edges);
      if (diameter<=0) continue;
      const delta=Math.hypot(x-sx,y-sy)/R, offSlot=Math.hypot(x-ideal[0],y-ideal[1])/R;
      // Inland slots retain the ordered board layout. At a shoreline the room
      // for a full sprite and distance to the surveyed coordinates take priority.
      const localShore=coast && coast.distance<2*R;
      const legible=Math.min(target,R*(kind==='marine' || kind==='harbour' ? .31 : .43));
      const utility=.60*Math.min(1,diameter/legible)+.12*diameter/target;
      const sourceWeight=kind==='harbour' || kind==='marine' ? 1.65 : localShore ? 1.05 : .16;
      const tinyPenalty=.36*Math.max(0,1-diameter/(.19*R));
      const harbourOffset=kind==="harbour" ? Math.max(0,delta*R-2.25)*.24 : 0;
      const score=utility-tinyPenalty-harbourOffset-sourceWeight*delta-(localShore ? .035 : .42)*offSlot
        -(shore ? .35*shore.distance/R : 0);
      if (!best || score>best.score) best={x,y,cell,diameter,score};
    }
    return best;
  };
  let best=checkCell(sourceCell);
  // A neighbouring hex is considered only when the geographic hex has no
  // usable footprint. Keep small islands on their own land component.
  const minimum=Math.min(.25*R,target*.59);
  if (!best || best.diameter<minimum || (coast?.distance<R && Math.hypot(best.x-sx,best.y-sy)>R*.36)) {
    for (let d=0;d<6;d++) {
      const c=grid.neighbour(sourceCell,d);
      if (c<0) continue;
      const alt=checkCell(c);
      if (!alt) continue;
      const nearEnough=Math.hypot(alt.x-sx,alt.y-sy)<(kind==="harbour" ? 3 : .34*R);
      const rescuesTiny=best && best.diameter<.16*R && nearEnough && alt.diameter>best.diameter+.05*R;
      if (!best || rescuesTiny || (alt.score>best.score+.08 && alt.diameter>=Math.min(minimum,best.diameter*.75))) best=alt;
    }
  }
  return best;
}

// Fingerprint every input that changes placement. The shipped world uses the
// offline layout. Edited coastlines, survey coordinates or city tiles rerun
// exactly the same solver, so a stale bake can never move the map's pieces.
const worldKeys=new WeakMap();
function mix(hash,n) { return Math.imul(hash^(n|0),16777619)>>>0; }

export function layoutWorldKey(w) {
  if (worldKeys.has(w)) return worldKeys.get(w);
  let h=2166136261;
  for (const n of [w.grid.R,w.grid.cols,w.grid.rows,...w.cityByCell.keys()]) h=mix(h,n);
  const au=w.raw?.au;
  for (const rings of [au?.coast,au?.lakes,au?.saltLakes]) {
    for (const r of rings || []) {
      h=mix(h,r.length);
      for (const [x,y] of r) { h=mix(h,Math.round(x*1000)); h=mix(h,Math.round(y*1000)); }
    }
  }
  for (const r of w.raw?.rivers || []) {
    h=mix(h,r.pts.length);
    for (const v of r.pts) h=mix(h,Math.round(v*1000));
  }
  worldKeys.set(w,h); return h;
}

export function layoutGroupKeys(m) {
  const key=items=>{
    let h=2166136261;
    for (const it of items) {
      const d=it.data;
      h=mix(h,hashStr(d.id)); h=mix(h,hashStr(surfaceKind(it))); h=mix(h,Math.round(it.prio*100));
      h=mix(h,siteCell(m.w.grid,d)); h=mix(h,Math.round(d.x*1000)); h=mix(h,Math.round(d.y*1000));
    }
    return h;
  };
  return {infrastructure:key([...m.ports,...m.airports]),wonders:key(m.wonders)};
}

function place(m) {
  const {grid,cityByCell}=m.w,R=grid.R;
  m.sitesById.clear(); m.sitesByCell.clear();
  const all=[...m.wonders,...m.installations,...m.ports,...m.airports].sort((a,b)=>a.prio-b.prio);
  const sourceGroups=new Map(),occupied=new Map(),cache=new Map();
  const keys=layoutGroupKeys(m);
  const baked=m.useBaked && !m.installations.length && layoutWorldKey(m.w)===siteLayout.world &&
    Object.entries(keys).every(([key,value])=>!m.data[key] || siteLayout.groups[key]===value) &&
    all.every(it=>siteLayout.rows[it.data.id]);
  for (const it of all) {
    const cell=siteCell(grid,it.data);
    if (!sourceGroups.has(cell)) sourceGroups.set(cell,[]);
    sourceGroups.get(cell).push(it);
  }
  for (const [sourceCell,items] of sourceGroups) {
    const hasCity=cityByCell.has(sourceCell),slots=interiorSlots(items.length,hasCity);
    for (const [index,it] of items.entries()) {
      it.surfaceKind=surfaceKind(it);
      if (baked) {
        [it.cell,it.x,it.y,it.maxSizeR]=siteLayout.rows[it.data.id];
        it.unmapped=false;
      } else {
        const [dx,dy]=slots[index], ideal=[grid.cx(sourceCell)+R*dx,grid.cy(sourceCell)+R*dy];
        const target=R*sizeLimit(it,slots,index,hasCity),surface=surfaceFor(m.w);
        const pos=surface.surveyed ? surveyedPosition(m.w,surface,it,sourceCell,ideal,target,occupied,cache) :
          {x:ideal[0],y:ideal[1],diameter:target,cell:sourceCell};
        // Unmapped islands retain an exact, selectable survey point. A runway
        // must never be painted onto ocean just because its island is absent.
        it.unmapped=!pos;
        it.x=pos?.x ?? it.data.x ?? ideal[0];
        it.y=pos?.y ?? it.data.y ?? ideal[1];
        it.cell=pos?.cell ?? sourceCell;
        it.maxSizeR=(pos?.diameter ?? R*.075)/R;
        if (!occupied.has(it.cell)) occupied.set(it.cell,[]);
        occupied.get(it.cell).push(siteBounds(it,it.x,it.y,it.maxSizeR*R));
      }
      if (!m.sitesByCell.has(it.cell)) m.sitesByCell.set(it.cell,[]);
      m.sitesByCell.get(it.cell).push(it);
      m.sitesById.set(it.data.id,it);
    }
  }
}

/** Glyph diameter in CSS pixels, with the native zoom scaling capped by the room in its slot. */
export function siteSize(it, Rpx) {
  const tier = it.kind === "wonder" ? it.data.rank || 99 : it.tier;
  return Math.min(SITE_RULES[it.kind].size(tier, Rpx), (it.maxSizeR ?? Infinity) * Rpx);
}

/**
 * The items of a layer drawn at this zoom: passing their zoom rule, then decluttered greedily by priority (a site is
 * skipped when it would cover more than ~40% of one already kept). Depends only on the zoom (not the viewport), so
 * hit tests agree with what was drawn; cached per 0.25 px bucket.
 */
export function visibleSites(m, layerId, items, Rpx) {
  const b = Math.round(Rpx * 4) / 4;
  const key = `${layerId}|${b}`;
  let out = m._vis.get(key);
  if (out) return out;
  const s = b / m.w.grid.R; // css px per km
  const cand = items.filter((it) => b >= it.minRpx).sort((p, q) => p.prio - q.prio);
  out = [];
  const kept = [];
  for (const it of cand) {
    const r = siteSize(it, b) / 2;
    const x = it.x * s, y = it.y * s;
    let ok = true;
    for (const [kx, ky, kr] of kept) {
      if ((kx - x) ** 2 + (ky - y) ** 2 < ((kr + r) * 0.62) ** 2) { ok = false; break; }
    }
    if (!ok) continue;
    kept.push([x, y, r]);
    out.push(it);
  }
  if (m._vis.size > 400) m._vis.clear();
  m._vis.set(key, out);
  return out;
}

/** The topmost item of `list` under (x, y) km at this zoom, or null. */
export function hitSites(list, x, y, Rpx, grid) {
  const cell = grid.cellAt(x, y), s = Rpx / grid.R;
  for (let k = list.length - 1; k >= 0; k--) {
    const it = list[k];
    if (it.cell !== cell) continue;
    const [left, top, right, bottom] = siteBounds(it, it.x, it.y, siteSize(it, Rpx) / s);
    if (x >= left && x <= right && y >= top && y <= bottom) return it;
  }
  // A small island can be narrower than a cursor even at the highest zoom.
  // Its chart locator has a six-pixel target, restricted to the same tile.
  let nearest=null, best=Infinity;
  for (const it of list) {
    if (it.cell!==cell || !needsLocator(it,Rpx)) continue;
    const d=(it.x-x)**2+(it.y-y)**2;
    if (d<=((locatorRadius(it,Rpx)+1)/s)**2 && d<best) { best=d; nearest=it; }
  }
  return nearest;
}

export function needsLocator(it,Rpx) {
  return it.unmapped || (it.maxSizeR<.20 && Rpx>=it.minRpx && Rpx>=20 && siteSize(it,Rpx)<(it.kind==="airport" ? 24 : 9));
}

export function locatorRadius(it,Rpx) {
  return Math.max(5,siteSize(it,Rpx)*.60)+1.5;
}
