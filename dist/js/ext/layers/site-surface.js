// Geometry used by both site placement and the resource renderer. Coordinates
// and diameters are projected kilometres, matching the surveyed map paths.
const surfaces = new WeakMap();

export function surfaceFor(w) {
  if (!surfaces.has(w)) surfaces.set(w, makeSurface(w));
  return surfaces.get(w);
}

function makeSurface(w) {
  const au = w.raw?.au, cellSize = w.grid.R * 2;
  const blocks = new Map(), rows = new Map();
  const row = y => Math.floor(y / cellSize);
  function add(map, key, edge) {
    if (!map.has(key)) map.set(key, []);
    map.get(key).push(edge);
  }
  function insert(points, type, closed) {
    if (points.length < (closed ? 3 : 2)) return;
    const ring = { type, points, xmin:Infinity, ymin:Infinity, xmax:-Infinity, ymax:-Infinity };
    for (const [x,y] of points) {
      ring.xmin=Math.min(x,ring.xmin); ring.xmax=Math.max(x,ring.xmax);
      ring.ymin=Math.min(y,ring.ymin); ring.ymax=Math.max(y,ring.ymax);
    }
    for (let i = 0; i < points.length - (closed ? 0 : 1); i++) {
      const [x,y] = points[i], [u,v] = points[(i+1) % points.length];
      if (x === u && y === v) continue;
      const edge = { x,y,u,v,ring };
      if (closed) for (let band=Math.floor(Math.min(y,v)); band<=Math.floor(Math.max(y,v)); band++) add(rows,band,edge);
      for (let by = row(Math.min(y,v)); by <= row(Math.max(y,v)); by++) {
        for (let bx = row(Math.min(x,u)); bx <= row(Math.max(x,u)); bx++) add(blocks, bx + ',' + by, edge);
      }
    }
  }
  for (const r of au?.coast || []) insert(r, 'land', true);
  for (const r of au?.lakes || []) insert(r, 'fresh', true);
  for (const r of au?.saltLakes || []) insert(r, 'salt', true);
  for (const r of w.raw?.rivers || []) {
    const p = [];
    for (let i = 0; i < r.pts.length; i += 2) p.push([r.pts[i],r.pts[i+1]]);
    insert(p, 'river', false);
  }

  function edgesNear(x,y,radius) {
    const out = new Set();
    for (let by = row(y-radius); by <= row(y+radius); by++) {
      for (let bx = row(x-radius); bx <= row(x+radius); bx++) {
        for (const edge of blocks.get(bx+','+by) || []) out.add(edge);
      }
    }
    return [...out];
  }

  // Even-odd crossing matches Canvas' shore clipping. Returning the enclosing
  // polygon also keeps a strip on its own island when a larger island is nearby.
  function surfaceAt(x,y) {
    const inside = new Set();
    for (const edge of rows.get(Math.floor(y)) || []) {
      const {x:a, y:b, u, v, ring} = edge;
      if ((b > y) === (v > y) || x >= a + (y-b) * (u-a) / (v-b)) continue;
      if (inside.has(ring)) inside.delete(ring); else inside.add(ring);
    }
    let land = null, lake = null;
    for (const ring of inside) {
      if (ring.type === 'land') land = land ? null : ring;
      else lake = ring;
    }
    return { land, lake, dry: !!land && !lake };
  }

  function nearest(x,y,edges,accept) {
    let best = null, d2 = Infinity;
    for (const edge of edges) {
      if (!accept(edge.ring)) continue;
      const dx = edge.u-edge.x, dy = edge.v-edge.y;
      const t = Math.max(0, Math.min(1, ((x-edge.x)*dx+(y-edge.y)*dy)/(dx*dx+dy*dy)));
      const px = edge.x+t*dx, py = edge.y+t*dy;
      const d = (px-x)**2 + (py-y)**2;
      if (d < d2) { d2=d; best={ x:px, y:py, edge, distance:Math.sqrt(d) }; }
    }
    return best;
  }

  function fits(edge,x,y,b,diameter) {
    // Liang–Barsky segment/box intersection, with parallel edges handled
    // explicitly. An inlet cutting between the corners is detected as well.
    const x0=x+b[0]*diameter, y0=y+b[1]*diameter, x1=x+b[2]*diameter, y1=y+b[3]*diameter;
    if (Math.max(edge.x,edge.u) < x0 || Math.min(edge.x,edge.u) > x1 ||
        Math.max(edge.y,edge.v) < y0 || Math.min(edge.y,edge.v) > y1) return true;
    let enter=0, leave=1;
    const dx=edge.u-edge.x, dy=edge.v-edge.y;
    if (dx) {
      const a=(x0-edge.x)/dx, z=(x1-edge.x)/dx;
      enter=Math.max(enter,Math.min(a,z)); leave=Math.min(leave,Math.max(a,z));
    }
    if (dy) {
      const a=(y0-edge.y)/dy, z=(y1-edge.y)/dy;
      enter=Math.max(enter,Math.min(a,z)); leave=Math.min(leave,Math.max(a,z));
    }
    return enter > leave;
  }

  function edgeLimit(x,y,box,cap,edges) {
    let diameter = cap;
    for (const edge of edges) {
      if (edge.ring.type === 'river' || fits(edge,x,y,box,diameter)) continue;
      let low=0, high=diameter;
      for (let i=0; i<10; i++) {
        const mid=(low+high)/2;
        if (fits(edge,x,y,box,mid)) low=mid; else high=mid;
      }
      diameter=low;
    }
    return diameter;
  }
  function drySizeAt(x,y,box,cap) {
    if (!surfaceAt(x,y).dry) return 0;
    const r = cap*Math.max(...box.map(Math.abs));
    return edgeLimit(x,y,box,cap,edgesNear(x,y,r));
  }
  return { surveyed: !!au?.coast?.length, surfaceAt, edgesNear, nearest, edgeLimit, drySizeAt,
    isDry: (x,y) => surfaceAt(x,y).dry };
}
