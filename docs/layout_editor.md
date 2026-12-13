# Web layout editor

## Setup and launch

From repository root:

```bash
python -m pip install -r requirements-layout-editor.txt
python tools/generate_capital_placeholders.py
python -m http.server 8000
```

Open http://localhost:8000/web/layout-editor/. Do not open the HTML file directly: the editor loads topology and catalog JSON over HTTP.

## MVP behavior

- Supports all nine district topologies (50×50 source coordinates).
- The editor renders the original topology 90° clockwise inside the SVG viewport to match the district map artwork. Placement state and collision checks remain in the original source-coordinate grid; pointer input is inverse-mapped, and export writes the original x/y coordinates. The legacy `district_topologies/turned_90/` JSON files are deliberately not used because they can be stale relative to the canonical topology.
- Catalog generator reads pinned v18.200.9 `capital_buildings.csv` and `capital_traps.csv`: currently 62 building records and 5 trap records.
- Obstacles and decorative objects are excluded from the palette.
- Drag from the palette or select an item and click a cell. Placed objects can be moved, rotated, deleted, undone, imported and exported.
- Placement requires the entire footprint to fit on `grass`. Deployment-zone cells, water, mountains, holes, ruins and other terrain are not buildable. Buildings/traps cannot overlap.
- This first MVP validates geometry, not game-side object-count limits or whether every catalog item is unlocked in every district. Those rules need a separate source/verification pass.
- New objects receive the effective district maximum level: min(object table maximum, district cap).
- Export replaces `buildings[]` and `traps[]` in the selected district's source level JSON while preserving other fields, including obstacles, compounds/ruins and decorations.

## Real Capital artwork

The asset generator downloads Capital PNGs from [chiefpansancolt/clash-of-clans-data](https://github.com/chiefpansancolt/clash-of-clans-data), pinned to commit `7afaa0375e5865c04021836a3a4192ffcfea092d), normalizes them to RGBA with Pillow and traces them to SVG using VTracer. It chooses the highest available source level not exceeding the object's catalog maximum.

- Install dependencies with `python -m pip install -r requirements-layout-editor.txt`.
- Existing marked placeholders are replaced with traced art.
- Hand-authored SVGs are preserved by default. Use `--force` only if you intentionally want to overwrite every per-object SVG.
- If a source image is not found or tracing fails, the generator leaves/creates a labeled placeholder and reports the object in its summary.
- The generated catalog records both the logic-table source and image-source commit for reproducibility.

The source images are third-party project assets; retain the upstream attribution and license notices when redistributing the generated artwork.

## Important limitation

The source level JSON is fetched from the pinned public data-assets repository by the browser. If that request fails, the editor still permits construction, but the export will not include obstacle/ruin metadata and must not yet be treated as a complete simulator input. The first end-to-end hand-off test must verify IDs, coordinates and level schema against the local simulator.
