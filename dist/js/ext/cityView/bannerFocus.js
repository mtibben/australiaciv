// Banner focus while the City View is open: the city's own banner stays at full strength and the others step back.
//
//   * app.state.bannerFocus = the open city (render/banners.js): the other banners fade and drop their yield tier;
//     a hovered one comes back to full strength, and they all still click through to their city.
//   * Smaller cities inside the metro's box lose their banner while the view is open. Their hexes still open on a click.
//   * focusRect(): where the open city's banner sits on screen this frame, so the map layer's plaques,
//     pills and labels can keep out of its way.

export function createBannerFocus(app) {
  let model = null;
  let saved = null; // {cities, focus} before the view changed them

  function set(m) {
    const st = app.state;
    model = m || null;
    if (!m) {
      if (saved) {
        if (st.cities === saved.narrowed) st.cities = saved.cities;
        st.bannerFocus = saved.focus;
      }
      saved = null;
      return;
    }
    if (!saved) saved = { cities: st.cities, focus: st.bannerFocus ?? null, narrowed: null };
    const g = app.w.grid;
    const b = m.bbox;
    const inside = (c) => c.cell != null && (m.mask.has(c.cell)
      || (b && g.cx(c.cell) >= b.x0 && g.cx(c.cell) <= b.x1 && g.cy(c.cell) >= b.y0 && g.cy(c.cell) <= b.y1));
    saved.narrowed = saved.cities.filter((c) => c.population >= m.city.population || !inside(c));
    st.cities = saved.narrowed;
    st.bannerFocus = m.city;
  }

  function focusRect() {
    return model ? app.bannerHit(model.city) : null;
  }

  return { set, focusRect };
}
