// Run against a served atlas with Playwright installed. CHROME_PATH can select a system Chromium.
const assert = require("node:assert/strict");
const { chromium } = require("playwright");

const url = process.env.ATLAS_URL || "http://127.0.0.1:8314/";

async function checkBannerPriority(page) {
  const samples = await page.evaluate(async () => {
    const { drawBanners } = await import("./js/render/banners.js");
    const { cam, w, data, cityById } = window.__app;
    const ctx = document.createElement("canvas").getContext("2d");
    const large = cityById.get("newcastle"), small = cityById.get("canberra");
    const remote = cityById.get("darwin");
    const candidates = [small, remote, large]; // Deliberately outside population order.
    return [64, 32, 16, 10, 7, 4].map(radius => {
      // Put both competitors at one screen position, with space elsewhere for Darwin.
      const camera = { w: cam.w, h: cam.h, scale: radius / w.grid.R,
        toScreen: (x, y) => [cam.w / 2, y === w.grid.cy(remote.cell) ? 105 : 280] };
      const state = { cities: candidates, selectedCity: small, hoverCell: small.cell };
      const hits = drawBanners(ctx, camera, w, state, data.nation.yields, data.nation);
      return { radius, names: hits.map(h => h.city.id) };
    });
  });
  for (const { radius, names } of samples) {
    assert.equal(names[0], "newcastle", `Larger centre lost priority at radius ${radius}`);
    assert.ok(names.includes("darwin"), "A smaller centre should remain where there is room");
    if (radius < 56) assert.ok(!names.includes("canberra"), "The smaller overlapping label should give way");
  }
}

async function checkRaster(page) {
  const samples = await page.evaluate(async () => {
    const { drawStatic } = await import("./js/render/map.js");
    const { shoreRegions } = await import("./js/render/art/water.js");
    const { w, cityById } = window.__app;
    const grid = w.grid;
    return ["sydney", "port-macquarie"].flatMap(id => {
      const city = cityById.get(id);
      const isolated = { ...w, cityAnchors: w.cityAnchors.filter(anchor => anchor.city === city) };
      return [19, 47, 90].map(radius => {
        const s = radius / grid.R;
        const cx = grid.cx(city.cell), cy = grid.cy(city.cell);
        const vp = { x0: cx - 160/s, y0: cy - 160/s, x1: cx + 160/s, y1: cy + 160/s, s, dpr: 1 };
        function pixels(cities) {
          const canvas = document.createElement("canvas");
          canvas.width = canvas.height = 320;
          const ctx = canvas.getContext("2d", { willReadFrequently: true });
          drawStatic(ctx, vp, isolated, { cities, labels: false, edgeFog: false });
          return ctx.getImageData(0, 0, 320, 320).data;
        }
        const before = pixels(false), after = pixels(true);
        const mask = document.createElement("canvas");
        mask.width = mask.height = 320;
        const coast = mask.getContext("2d");
        coast.setTransform(s, 0, 0, s, -vp.x0 * s, -vp.y0 * s);
        coast.fill(shoreRegions(w).land, "evenodd");
        const land = coast.getImageData(0, 0, 320, 320).data;
        let painted = 0, outside = 0, offshore = 0;
        for (let y = 0; y < 320; y++) {
          for (let x = 0; x < 320; x++) {
            const i = (y * 320 + x) * 4;
            const delta = [0,1,2].reduce((v,k) => v + Math.abs(before[i+k] - after[i+k]), 0);
            if (delta < 12) continue;
            painted++;
            if (!land[i + 3]) offshore++;
            if (grid.cellAt(vp.x0 + (x+.5)/s, vp.y0 + (y+.5)/s) !== city.cell) outside++;
          }
        }
        return { id, radius, painted, outside, offshore };
      });
    });
  });
  for (const sample of samples) {
    assert.ok(sample.painted > 100, JSON.stringify(sample));
    assert.equal(sample.outside, 0, JSON.stringify(sample));
    assert.equal(sample.offshore, 0, JSON.stringify(sample));
  }
}

async function checkSelection(browser, mobile) {
  const page = await browser.newPage({
    viewport: mobile ? { width: 390, height: 844 } : { width: 1440, height: 900 },
    hasTouch: mobile, isMobile: mobile,
  });
  try {
    await page.goto(url);
    await page.waitForFunction(() => window.__app?.extensions?.length === 4);
    await checkBannerPriority(page);
    const city = await page.evaluate(() => {
      const a = window.__app, grid = a.w.grid;
      const c = a.cityById.get("sydney");
      if (grid.R !== 20) throw Error("Expected a 20 km national grid");
      for (const {x, y, cell} of a.w.cityAnchors) {
        if (x !== grid.cx(cell) || y !== grid.cy(cell)) throw Error("City outside its centre at hex " + cell);
      }
      a.flyTo(grid.cx(c.cell), grid.cy(c.cell), 2.8);
      return { cell: c.cell, footprint: c.footprint };
    });
    await page.waitForFunction(() => !window.__app.cam.moving);
    if (!mobile) await checkRaster(page);
    async function choose(cell) {
      const [x, y] = await page.evaluate(i => {
        const {cam, w} = window.__app;
        return cam.toScreen(w.grid.cx(i), w.grid.cy(i));
      }, cell);
      if (mobile) await page.touchscreen.tap(x, y);
      else await page.mouse.click(x, y);
    }
    await choose(city.cell);
    await page.waitForFunction(() => window.__app.cityView.city?.id === "sydney");
    await page.waitForFunction(() => !window.__app.cam.moving);
    assert.equal(await page.evaluate(() => window.__app.w.grid.R), 20);
    const highlighted = await page.evaluate(() => [...window.__app.state.highlight.cells]);
    assert.deepEqual(highlighted, city.footprint);
    const neighbour = await page.evaluate(({core, cells}) => {
      const {cam, w} = window.__app;
      // Prefer a western cell at the city's latitude, clear of the banner above the skyline.
      return cells.filter(i => i !== core).map(i => {
        const [x, y] = cam.toScreen(w.grid.cx(i), w.grid.cy(i));
        const cost = 2 * Math.abs(w.grid.cy(i) - w.grid.cy(core)) + w.grid.cx(i) - w.grid.cx(core);
        return {i, x, y, cost};
      }).filter(p => document.elementFromPoint(p.x, p.y)?.id === "map")
        .sort((a,b) => a.cost - b.cost)[0]?.i;
    }, {core: city.cell, cells: highlighted});
    assert.ok(highlighted.includes(neighbour), "Expected a visible surrounding hex");
    await choose(neighbour);
    await page.waitForSelector(".cv-tile-inspector[open]");
    const select = page.getByRole("combobox", { name: "Highlighted map hex" });
    assert.equal(await select.inputValue(), String(neighbour));
    for (const cell of highlighted) {
      await select.selectOption(String(cell));
      const value = await page.evaluate(i => window.__app.w.tileStats.population[i], cell);
      assert.ok((await page.locator(".cv-tile-facts").innerText()).includes(value.toLocaleString("en-AU")));
    }
  } finally {
    await page.close();
  }
}

(async () => {
  const browser = await chromium.launch({ executablePath: process.env.CHROME_PATH || undefined });
  try {
    await checkSelection(browser, false);
    await checkSelection(browser, true);
    console.log("Verified population-first city banners, city-centre pixels, footprint selection and tile figures on desktop and mobile.");
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
