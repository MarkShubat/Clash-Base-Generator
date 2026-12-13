# Web layout editor

## Setup and launch

From repository root:

```bash
python tools/generate_capital_placeholders.py
python -m http.server 8000
```

Open http://localhost:8000/web/layout-editor/. Do not open the HTML file directly: the editor loads topology and catalog JSON over HTTP.

## MVP behavior

- Supports all nine district topologies (50×50 source coordinates).
- Catalog generator reads pinned v18.200.9 `capital_buildings.csv` and `capital_traps.csv`: currently 62 building records and 5 trap records.
- Obstacles and decorative objects are excluded from the palette.
- Drag from the palette or select an item and click a cell. Placed objects can be moved, rotated, deleted, undone, imported and exported.
- Placement requires the entire footprint to fit on `grass`. Deployment-zone cells, water, mountains, holes, ruins and other terrain are not buildable. Buildings/traps cannot overlap.
- This first MVP validates geometry, not game-side object-count limits or whether every catalog item is unlocked in every district. Those rules need a separate source/verification pass.
- New objects receive the effective district maximum level: min(object table maximum, district cap).
- Export replaces `buildings[]` and `traps[]` in the selected district's source level JSON while preserving other fields, including obstacles, compounds/ruins and decorations.

## Placeholder assets

The generator writes `web/layout-editor/data/object_catalog.json` and a labeled SVG placeholder for every catalog item that does not already have an object-specific asset. Existing art is never overwritten. Replace placeholder SVGs with actual transparent SVGs as they become available.

## Important limitation

The source level JSON is fetched from the pinned public data-assets repository by the browser. If that request fails, the editor still permits construction, but the export will not include obstacle/ruin metadata and must not yet be treated as a complete simulator input. The first end-to-end hand-off test must verify IDs, coordinates and level schema against the local simulator.
