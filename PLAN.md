# australiaciv

## 1. Research

Karpathy's release packages a Python data pipeline, prebuilt JSON and a static Canvas 2D application. The pipeline combines elevation and land cover with point locations and administrative statistics on an Albers equal-area hex grid. The renderer uses seeded terrain artwork, zoom-dependent detail, and separate map and label layers. Economic “yields” have definitions in underlying data. This division of work lets visitors pan a densely illustrated map without running geographic joins in their browsers. [Live US map](https://karpathy.ai/usaciv/) · [Creator’s source archive, including README and pipeline](https://karpathy.ai/usaciv/usaciv-source.zip)

Roberto Ruggeri adapted the MIT-licensed US project to Italy. He kept its renderer’s 25-unit hex radius but redefined a unit as 200 metres, yielding a 5 km radius suited to Italy. Municipalities and local labour systems take the roles of US counties and metropolitan areas. Its browser loads world, cities, lenses and provenance as separate files. Its source catalogue records publisher, licence, vintage, download URL and checksums. Municipality-level statistics remain meaningful even when the hex display is coarser. [Live Italian map](https://italiaciv.it/) · [Implementation](https://github.com/KaiserRRR/italiaciv) · [Data catalogue](https://italiaciv.it/data/sources.json)

The Hacker News discussion identifies a spatial trade-off: assigning wonders their own tiles can move them visibly outside their city. The Australian map will retain surveyed coordinates for attribution and place city and landmark pieces inside their assigned hexes. A Reddit discussion records forks that pursue gameplay, national data exploration and 3D presentation. Here the reference experience is a browsable geographic atlas. [Hacker News thread](https://news.ycombinator.com/item?id=50707363) · [Reddit discussion of country adaptations](https://www.reddit.com/r/myclaw/comments/1y7lfkb/andrej_karpathy_used_opus_55_to_turn_the_us_into/)

## 2. Implementation plan

1. Compare national, regional and city views on both live sites. Inspect the USA Civ source archive, its MIT licence, renderer and native JSON structures. Record the visual acceptance views in the build brief.
2. Bring the original application, camera, HUD, painter and extensions into this edition. Convert Australian geographic observations, population tables, feature records and statistics into the native formats.
3. Centre each city on its settlement hex and reserve interior positions for landmarks that share a tile. Tune the original level-of-detail and label collision logic for Australia's settlement pattern. Supply Australian terrain and landmark motifs and replace hardcoded country statistics in the reports.
4. Verify actual browser views and interactions on desktop and phone dimensions. Compare representative views side by side with both live references, then save the inspected build to the existing private site.

## 3. Verification

The acceptance views cover the national map, the Sydney and New South Wales corridor, inland Australia, Uluṟu, the reef and the mobile layout. Checks exercise the original City View, Council, search, statistical lenses, image download, source links and camera, as well as compatibility with the earlier Australian edition’s shared place and SA2 links. The Braidwood check uses the ABS SA2 record for median weekly rent of $330 in 2021. [Visual build prompt and acceptance criteria](VISUAL-BRIEF.md) · [Shipped coverage and rebuild instructions](README.md)
