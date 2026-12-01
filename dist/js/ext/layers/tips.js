import { esc } from "../../format.js";

function siteTip(site, kind) {
  const heading = [kind, site.state].filter(Boolean).join(" · ");
  return `<b>${esc(site.name)}</b><br>${esc(site.subtitle || heading)}${site.description ? "<br>" + esc(site.description) : ""}`;
}
export const tips = {
  wonder: (site) => siteTip(site, "Landmark"),
  port: (site) => siteTip(site, "Port"),
  airport: (site) => siteTip(site, "Airport"),
};
