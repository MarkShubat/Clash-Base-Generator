# Clan Capital sprite slots

The SVG layout renderer now embeds sprite assets directly into the SVG as data URIs. The exported layout is self-contained and does not need the assets folder alongside it.

- Buildings: `assets/capital/buildings/`
- Traps: `assets/capital/traps/`

The currently rendered Golem Quarry starting layout has an object-specific SVG placeholder for each building/trap type, plus a generic `_placeholder.svg` fallback. Replace an object's SVG with your own art, or add an object-specific image using a lowercase kebab-case name derived from the in-game object name.

Examples:

- `buildings/blast-bow.png`
- `buildings/wooden-house.webp`
- `buildings/mountain-golem-barracks.svg`
- `buildings/rocket-artillery.svg`
- `buildings/small-hut.svg`
- `buildings/mega-tesla.svg` (the runtime CSV calls this object `Mega Tesla`)
- `traps/zap-trap.png`

Supported extensions, in priority order: PNG, WEBP, JPG, JPEG, SVG. The renderer selects an object-specific file when present and otherwise uses that category's `_placeholder.svg`. PNG/WEBP/JPG/JPEG take priority over SVG, so you can keep a placeholder SVG while adding a real raster sprite. The chosen file is embedded into the generated SVG, so moving or sharing the SVG will not break its sprites.

Keep the image background transparent where possible. Images are fitted inside the object's actual footprint; the map geometry, object coordinates and footprints are not changed by this visual layer.

These are deliberately replaceable slots, not game artwork. The project owner will supply/replace the actual sprites.
