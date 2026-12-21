# Web layout editor

## Standalone build

Run `python tools/build_editor.py dist/editor` from the checkout, then serve only that directory over HTTP. See the [launch commands](../README.md#отдельная-сборка-редактора). All nine maps, the example, inventory, obstacles, catalog and SVGs are local. No engine, training files or model weights are required. Use a fresh destination for each build.

The editor accepts Capital boards, multi-board plans, legacy coevolution state files with a base, generation and attacks, and game level JSON. Select the matching district first. The Golem Quarry example includes one Giant Cannon and two Wooden Cabins outside the current inventory. The editor preserves them on import and blocks engine export until the excess is resolved.

## Development setup

From repository root:

```bash
python -m pip install -r requirements-layout-editor.txt
python tools/generate_capital_placeholders.py
python -m http.server 8000
```

Open http://localhost:8000/web/layout-editor/. Do not open the HTML file directly: the editor loads topology and catalog JSON over HTTP.

## MVP behavior

- Supports all nine district topologies (50×50 source coordinates).
- The editor renders the original topology 90° clockwise inside the SVG viewport to match the district map artwork. Building SVG artwork is counter-rotated by 90° so buildings remain upright; trap SVGs and trap direction glyph behavior are unchanged. Placement state and collision checks remain in the original source-coordinate grid; pointer input is inverse-mapped, and export writes the original x/y coordinates. The legacy `district_topologies/turned_90/` JSON files are deliberately not used because they can be stale relative to the canonical topology.
- Catalog generator reads pinned v18.200.9 `capital_buildings.csv` and `capital_traps.csv`: currently 62 building records and 5 trap records.
- Obstacles and decorative objects are excluded from the palette.
- Drag from the palette or select an item and click a cell. Placed objects can be moved, rotated, deleted, undone, imported and exported.
- Placement requires the entire footprint to fit on `grass`. Deployment-zone cells, water, mountains, holes, ruins and other terrain are not buildable. Buildings/traps cannot overlap.
- Object limits come from `data/processed/inventory.json` (rebuild: `python3 tools/extract_inventory.py`). The library shows only objects available in the district as `placed/limit`; placing over the limit is blocked and engine export is refused while anything is over.
- New objects receive the effective district maximum level: min(object table maximum, district cap).
- Export replaces `buildings[]` and `traps[]` in the selected district's source level JSON while preserving other fields, including obstacles, compounds/ruins and decorations.

## Real Capital artwork

The asset generator downloads Capital PNGs from [chiefpansancolt/clash-of-clans-data](https://github.com/chiefpansancolt/clash-of-clans-data), pinned to commit `7afaa0375e5865c04021836a3a4192ffcfea092d`, normalizes them to RGBA with Pillow and traces them to SVG using VTracer. It chooses the highest available source level not exceeding the object's catalog maximum.

- Install dependencies with `python -m pip install -r requirements-layout-editor.txt`.
- Existing marked placeholders are replaced with traced art.
- Hand-authored SVGs are preserved by default. Use `--force` only if you intentionally want to overwrite every per-object SVG.
- If a source image is not found or tracing fails, the generator leaves/creates a labeled placeholder and reports the object in its summary.
- The generated catalog records both the logic-table source and image-source commit for reproducibility.

The source images are third-party project assets; retain the upstream attribution and license notices when redistributing the generated artwork.

## Source level dependency

**Export game JSON** fetches the pinned source level from the public data-assets repository. If that request fails, the export has no obstacle/ruin metadata. The engine export does not depend on it: obstacles come from `data/processed/obstacles.json`.

## Engine format

The editor imports the author's `clash-playground-village` project, a `native_trial` board (`kind` + `board`) and game-style level JSON (`buildings[]` / `traps[]`). Imported objects are raised to the district maximum level.

**Export engine layout** writes the board for the engine, including the district obstacles. It is refused while there are terrain conflicts or the hall is wrong (Capital Hall on Capital Peak, District Hall elsewhere). Check any file with `python3 tools/layout.py FILE`; the input contract is in [engine.md](engine.md).

**Open example** loads `examples/golem_quarry/valid.board.json`.

## Attack mode (`attack.js`)

Load a base, press **⚔ Атака**. Pick a card and click a cell (or drag it) at the current time.
The slider moves in 0.2 s; buttons move by 1 tick (50 ms) or 1 s; ←/→ 0.2 s, Shift+←/→ 1 s.
Markers can be dragged; times are editable in the list. Export writes a `scenarios/` recipe in source coordinates;
save it to `scenarios/<district>/`. Card names come from the upstream engine UI and are not checked against the APK.

## Trap direction coordinate contract

The map SVG is rotated 90° clockwise for display while placement coordinates remain in source coordinates. Log Trap mode values in imported JSON and exported files are source-coordinate directions. Inside the editor, the four directions are represented in display coordinates: source `se → sw`, `sw → nw`, `nw → ne`, `ne → se`. Import applies this clockwise transform; both game JSON and native engine exports apply the inverse transform. The direction glyph is counter-rotated inside the rotated SVG group so it remains legible and reflects the editor's displayed direction. Mine and Mega Mine `ground/air` modes are invariant and are not transformed. Glyphs are cardinal: internal `se/sw/nw/ne` show as ↓ ← ↑ → (only the pictures differ from the names).
