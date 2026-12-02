# australiaciv

australiaciv runs Andrej Karpathy’s original USA Civ browser application with an Australian world, city catalogue and statistical records. The national map, Canvas renderer, city ribbons, City View, Council, lens dock, minimap and image export come from the original application. The Australian edition adds native vegetation and landmark artwork, surveyed coastlines and ABS regional boundaries. [Original application](https://karpathy.ai/usaciv/) · [Original source archive](https://karpathy.ai/usaciv/usaciv-source.zip) · [MIT licence](dist/USACIV-LICENSE.txt)

## Explore

Drag or pinch the map, search with `/`, or select a city banner. City View opens the urban area's population history, citizen figures and industry specialisations. Select a hex under a population or household lens to inspect it. Density and growth use the hex’s estimated residents. Age, income and rent use the 2021 Census median of the statistical area contributing the most residents to the hex. The Council compares areas through charts, tables and the map. Press `?` for the original navigation controls.

The site runs from checked-in static files with no runtime credentials or external map calls. With mise installed, run this once from the repository root. [Install mise](https://mise.jdx.dev/)

```sh
mise trust
mise install
```

Run `mise run dev` to preview the atlas at [localhost:8000](http://127.0.0.1:8000/). Run `mise run check` to validate the atlas data and site placements.

## Coverage

| Layer | Geographic unit and observation |
| --- | --- |
| World | 49,949 hexes with a fixed 20 km circumradius at every zoom. Majority land or water comes from 37 sub-hex samples. Australia occupies 7,400 land hexes. The finer ABS 2021 shoreline provides the drawn coast and islands. Neighbouring land, the continental shelf, rivers, salt lakes and reefs provide geographic context. |
| Environment | Elevation samples, NVIS vegetation, IBRA bioregions and ABARES land use inform the relief, cover, forest, cropland and wetland views. |
| Bushfire history | Share of each hex’s mapped land inside a recorded bushfire boundary from July 2020 to June 2025. Overlapping footprints count once. The lens excludes planned burns and unclassified fires. Hover or drag its percentage scale to highlight matching hexes. |
| Population | 102 ABS Significant Urban Areas and 2,450 Statistical Areas Level 2. Regional population estimates are for June 2025. The growth lens compares June 2024 with June 2025. City history uses the ABS annual series. |
| Households and work | 2021 Census medians for age, weekly household income and weekly rent. Five workforce yields count residents employed in groups of industries. The occupations, ages, qualifications, birthplaces and commute figures are drawn from the same Census. |
| Industry and transport | 346 mines in the Geoscience Australia 2025 inventory, 269 power stations of at least 30 MW in the WRI inventory, 156 airports, 50 ports, generalised roads and railways. |
| Landmarks | 23 selected cultural and natural places. Sydney Opera House, Uluṟu, Purnululu, Parliament House and the Great Barrier Reef have distinctive miniatures. |

The national population includes Other Territories. The map covers six states, the Northern Territory and the ACT. The 20 km grid generalises terrain and settlements. Individual buildings, trees, fields and district placements are illustrations. Nearby cities are assigned to distinct land hexes together, and their skylines are centred and clipped to the hex and shore. Airports fit on dry land, ports meet a mapped coast or channel, and seaplane bases sit on water. Small islands retain their own shoreline. Survey coordinates remain available in the detail panel. Select a city to see its connected urban footprint. Each of the 7,400 Australian land hexes offers 2024 and 2025 population estimates, annual growth, density and mapped land area. Zoom in to see the population figures on the terrain. State and regional statistics use the published geographic units and dates in the Almanac. The Uluṟu detail panel includes a generated landscape illustration.

![Australian national map](dist/assets/atlas-preview.jpg)

![Sydney region drawn by the original renderer](dist/assets/sydney-detail.jpg)

## Rebuild

Regenerate the files in `dist/` from their upstream sources and run the checks with one command.

```sh
mise run rebuild
```

The rebuild uses uv to manage the geospatial Python dependencies. It reuses downloads in `/tmp/australia-civ-geography` and `/tmp/australia-civ-data`. Set `ATLAS_GEO_CACHE` or `ATLAS_DATA_CACHE` to reuse a different source cache.

The Almanac contains source links and licensing information. The machine-readable catalogue includes input files and checksums. [Catalogue](dist/game-data/sources.json) · [World sources](dist/data/world-sources.json) · [Place and demographic methods](scripts/PLACE-DATA.md) · [Research and implementation plan](PLAN.md) · [Visual brief](VISUAL-BRIEF.md)

The code is MIT-licensed. The notices document data attribution and upstream provenance. [MIT licence](LICENSE) · [Data and upstream notices](NOTICE.md)

## Cloudflare deployment

GitHub Actions checks the atlas and the Wrangler configuration on pull requests. A push to `main` or a manual run from `main` deploys the checked-in `dist/` to Cloudflare Workers Static Assets. Set the repository variable `CLOUDFLARE_ACCOUNT_ID` and the repository secret `CLOUDFLARE_API_TOKEN` with Workers deployment permissions before the first deployment. [Workflow](.github/workflows/deploy.yml) · [Cloudflare credentials and permissions](https://developers.cloudflare.com/workers/ci-cd/external-cicd/github-actions/)
