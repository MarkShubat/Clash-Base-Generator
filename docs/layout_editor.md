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


## Native Capital trial format

The editor imports three JSON forms:

- the author's `clash-playground-village` project format;
- a `native_trial` board fragment (`kind` + `board.id` + `board.items`);
- the existing game-style level JSON (`buildings[]` / `traps[]`).

The bundled **Open DH5 example** loads the upstream author's Golem Quarry DH5 plan. Named objects are mapped to the pinned editor catalogue, coordinates are preserved, and all imported placements are normalized to the effective district maximum level. Import checks bounds and overlaps, but deliberately does not reject the author's placements on cells our local topology labels as non-grass: those 11 cells are shown with amber outlines and counted in the status summary. This is a source/topology discrepancy to investigate, not something the importer silently repairs. Moving or placing objects manually still requires clear grass.

**Export engine layout** writes the board fragment consumed by `native_trial.layout()`:

```json
{
  "kind": "capital",
  "board": {
    "id": "GolemQuarryDistrict",
    "items": [
      {"key": "Cannon", "x": 10, "y": 10, "level": 5}
    ]
  }
}
```

The export intentionally omits obstacles and decorative state. It contains only the district board needed by the generator. The 50×50 terrain topology is not serialized: the native engine resolves the district terrain from `board.id` and its own pinned game database. It is a `layout()` input fragment, not a complete `simulate()` request: the army and attack orders are supplied by the battle-generation stage. Levels are always the effective maximum for the selected district (`min(catalogue max, district cap)`). The original game-style export remains available separately.

The upstream example is attributed to [NathanNT/clash-battle-engine](https://github.com/NathanNT/clash-battle-engine/blob/main/tools/village-viewer/web/public-plans.json) and its source page: https://clancapitalbases.com/capital-hall-10/golem-quarry-level5/golemquarry5-base1/. It is a reconstructed public layout, not an attack recording.


## Golem Quarry DH5 fixture archive

All variants of the author's Golem Quarry DH5 plan live together under
`web/layout-editor/examples/golem_quarry_dh5/`:

- `invalid/golem_quarry_dh5.json` — untouched upstream author reconstruction. Keep its known 4 terrain-conflicting placements (11 footprint cells) as a negative fixture; never repair this source file in place.
- `render/` — game-style level JSON exported by **Export game JSON**, used as input for the Python layout renderer. Store the generated `golem_quarry_render_layout.json` here after saving it from the browser.
- `engine/` — `kind: capital` board fragment exported by **Export engine layout**, consumed by `native_trial.layout()`. Store `golem_quarry_native_layout.json` here.

The editor's browser download dialog cannot choose a repository path itself: save each export into its matching folder. Export filenames are now distinct: `<district>_render_layout.json` and `<district>_native_layout.json`.

## Trap direction coordinate contract

The map SVG is rotated 90° clockwise for display while placement coordinates remain in source coordinates. Log Trap mode values in imported JSON and exported files are source-coordinate directions. Inside the editor, the four directions are represented in display coordinates: source `se → sw`, `sw → nw`, `nw → ne`, `ne → se`. Import applies this clockwise transform; both game JSON and native engine exports apply the inverse transform. The direction glyph is counter-rotated inside the rotated SVG group so it remains legible and reflects the editor's displayed direction. Mine and Mega Mine `ground/air` modes are invariant and are not transformed.
