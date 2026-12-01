// Spherical Australian Albers. This convention matches the offline hex builder.
const rad = Math.PI / 180,
  earth = 6371.0088,
  n = (Math.sin(-18 * rad) + Math.sin(-36 * rad)) / 2;
const c = Math.cos(-18 * rad) ** 2 + 2 * n * Math.sin(-18 * rad),
  rho0 = (earth * Math.sqrt(c)) / n;
export function project(lon, lat) {
  const rho = (earth * Math.sqrt(c - 2 * n * Math.sin(lat * rad))) / n,
    theta = n * (lon - 132) * rad;
  return [rho * Math.sin(theta), rho * Math.cos(theta) - rho0];
}
export function unproject(x, y) {
  const north = y + rho0,
    rho = -Math.hypot(x, north);
  return [
    132 + Math.atan2(-x, -north) / n / rad,
    Math.asin((c - ((rho * n) / earth) ** 2) / (2 * n)) / rad,
  ];
}
export function coordinates(lon, lat, precision = 2) {
  return (
    Math.abs(lat).toFixed(precision) +
    "° " +
    (lat < 0 ? "S" : "N") +
    "  ·  " +
    Math.abs(lon).toFixed(precision) +
    "° " +
    (lon < 0 ? "W" : "E")
  );
}
export function inRings(x, y, rings) {
  let inside = false;
  for (const ring of rings) {
    for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
      const [xi, yi] = ring[i],
        [xj, yj] = ring[j];
      if (yi > y !== yj > y && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi)
        inside = !inside;
    }
  }
  return inside;
}
export function pathFrom(lines, projected = false, closed = false) {
  const path = new Path2D();
  for (const line of lines) {
    line.forEach(([x, y], i) => {
      const pt = projected ? project(x, y) : [x, y];
      if (i === 0) path.moveTo(...pt);
      else path.lineTo(...pt);
    });
    if (closed) path.closePath();
  }
  return path;
}
export const areaAt = (areas, lon, lat) =>
  areas.find((a) => {
    const [w, s, e, n] = a.bbox;
    return (
      lon >= w && lon <= e && lat >= s && lat <= n && inRings(lon, lat, a.rings)
    );
  });
export const elevationScale = {
  limits: [0, 200, 500, 1000, 1500],
  colors: ["#72979a", "#b9cba2", "#e2c992", "#cc9d72", "#a7725c", "#e9e3d3"],
  labels: ["<0", "0–199", "200–499", "500–999", "1,000–1,499", "1,500+"],
};
export const densityScale = {
  limits: [1, 10, 100, 1000],
  colors: ["#e4d7ad", "#c6bc89", "#99a673", "#63846a", "#315d54"],
  labels: ["<1", "1 to <10", "10 to <100", "100 to <1,000", "1,000+"],
};
export const growthScale = {
  limits: [-0.5, 0.5, 2, 4],
  colors: ["#b67f61", "#e4d7b5", "#bdc698", "#83a284", "#416b66"],
  labels: ["<−0.5", "−0.5 to <0.5", "0.5 to <2", "2 to <4", "4+"],
};
export const censusScales = {
  income: {
    limits: [1000, 1500, 2000, 2500],
    colors: ["#ecdfb7", "#d0c997", "#95ae88", "#658e7b", "#365e62"],
    labels: ["<1,000", "1,000–1,499", "1,500–1,999", "2,000–2,499", "2,500+"],
  },
  rent: {
    limits: [200, 300, 400, 500],
    colors: ["#f0dfb3", "#d9bd86", "#c89a69", "#ac755d", "#795950"],
    labels: ["<200", "200–299", "300–399", "400–499", "500+"],
  },
  age: {
    limits: [30, 35, 40, 45],
    colors: ["#d3dbc3", "#b8c7a8", "#92aa94", "#728e85", "#4e7175"],
    labels: ["<30", "30–34", "35–39", "40–44", "45+"],
  },
};
export function colorAt(value, scale) {
  if (!Number.isFinite(value)) return "#aaa99a";
  let i = 0;
  while (i < scale.limits.length && value >= scale.limits[i]) i++;
  return scale.colors[i];
}
