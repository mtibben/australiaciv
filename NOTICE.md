# Code and data notices

The source code and project documentation are available under the [MIT licence](LICENSE). This includes the original procedural artwork implemented in code. The upstream copyright notice is also included in the standalone site files. [Original MIT licence](dist/USACIV-LICENSE.txt)

## Upstream provenance

australiaciv adapts Andrej Karpathy’s USA Civ browser renderer. The author distributed the upstream source as a ZIP without Git metadata. The first commit imports the upstream code and accompanying text files byte for byte under `usaciv/`, leaving the bundled US datasets and raster images in the original archive. The adaptation follows in the next commit. The checksum below identifies the full archive used for the import. [USA Civ](https://karpathy.ai/usaciv/) · [Official source archive](https://karpathy.ai/usaciv/usaciv-source.zip)

```text
52b3b2c3cf189b8ceff2376c48188db7ec88634d6a0f73ae254077ed50306314  usaciv-source.zip
```

## Data and images

The bundled datasets retain their source terms. The atlas selects, joins, simplifies, reprojects and aggregates source records for display. Keep the source and licence notices with the data and derived exports. The catalogues give publisher names, dataset links and processing details. [Data catalogue](dist/game-data/sources.json) · [Terrain sources](dist/data/world-sources.json) · [Transport sources](dist/data/transport.json) · [Population grid attribution](dist/game-data/tile-stats.json)

- The Australian Bureau of Statistics data are © Commonwealth of Australia (ABS). The physical atlas catalogue also attributes the vegetation, bioregion, land-use and terrain data to the respective Australian Government agencies and contributors. The catalogue records the terms for GeoNames, Geoscience Australia, World Resources Institute, BITRE, Natural Earth and OurAirports. The Port Alma coordinate is adapted from Maritime Safety Queensland, © State of Queensland. [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) · [Maritime Safety Queensland copyright](https://www.msq.qld.gov.au/help/copyright)
- The UNESCO World Heritage List extract contains selected and rounded coordinates and abbreviated names from the UNESCO World Heritage Centre. The adapted UNESCO records in the place and wonder catalogues retain CC BY-SA 4.0. Other records retain their respective source terms. [UNESCO World Heritage List](https://data.unesco.org/explore/dataset/whc001/) · [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/)
- Elevation is sampled from Mapzen Terrain Tiles. Its underlying sources have separate terms. Preserve the provider attribution when reusing the elevation layer. [Mapzen source attribution](https://github.com/tilezen/joerd/blob/master/docs/attribution.md)
- Bushfire history adapts Historical Bushfire Extents 2020–25, © Commonwealth of Australia (Geoscience Australia), using the ABS shoreline to calculate the share of each hex inside recorded bushfire boundaries. [Dataset](https://www.arcgis.com/home/item.html?id=8f7e2ae98cdd40feacfc06e001615243) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)
- The preview images depict the atlas and inherit attribution for the data they depict. The landmark panels for Uluṟu, Sydney Opera House, Great Barrier Reef and Purnululu use illustrations generated for australiaciv.

The toolbar’s GitHub mark comes from GitHub Octicons. [Icon source](https://github.com/primer/octicons/blob/main/icons/mark-github-16.svg) · [MIT licence](dist/OCTICONS-LICENSE.txt)
