# Clan Capital experiment branch

Branch: `capital-engine-experiments`, based on `capital-probe-current`.

This branch is for the Clan Capital feasibility experiment as a whole. Mountain Golem is the first deployment probe, not the scope of the branch.

## Canonical level profile

All simulations and layout visualizations use the maximum level of each district:

| District | District max | Applied building/trap/unit cap |
|---|---:|---:|
| Capital Peak | 10 | 10, additionally bounded by each object's own table maximum |
| Barbarian Camp | 5 | 5 |
| Wizard Valley | 5 | 5 |
| Balloon Lagoon | 5 | 5 |
| Builder's Workshop | 5 | 5 |
| Dragon Cliffs | 5 | 5 |
| Golem Quarry | 5 | 5 |
| Skeleton Park | 4 | 4 |
| Goblin Mines | 4 | 4 |

For each building and trap, the source `starting_<district>.json` provides the layout and object positions. Its `lvl` field is raised from the level-1 baseline (`lvl=0`) to `min(district cap, object's highest level in the matching logic table) - 1`. The table's own maximum is respected; the district cap is not used to invent unavailable object levels. Obstacles and ruins have no upgrade level and remain unchanged.

**Important limitation:** the current SVG renderer still starts from `starting_<district>.json` and only upgrades objects already present there. It does not yet add the additional copies/buildings unlocked at higher District Hall levels. The complete Golem Quarry DH5 inventory and coordinate-source research are tracked in `docs/clash_data_audit.md`; no missing object should be assigned an invented coordinate.

Army upgrades use the battle document's `unit_upgrades[].cnt`: `cnt=0` is level 1, so level 5 is encoded as `cnt=4`. Spell upgrades follow the same convention through `spell_upgrades`. The probe reads the maximum available level from the active 19.32.4 runtime tables rather than hardcoding a troop ID or assuming every unit has the same cap.

## 1. Render and inspect the maximum-level layout

```bash
bash sim/render_capital_layout.sh --district golem_quarry
```

Output: `viz/golem_quarry_max_layout.svg`. The renderer supports all nine district names; use `--district capital_peak`, `--district skeleton_park`, etc. as needed.

The level JSON and footprint/upgrade tables come from the same pinned public data-assets commit recorded in `docs/topology_source.md` (dump `v18.200.9`), unless `--level PATH` and/or `--logic-dir PATH` are supplied. This deliberately avoids mixing object indices from the old topology dump with the 19.32.4 runtime tables.

The terrain and layout use the same source x/y coordinates; the whole map is rotated 90° clockwise only for SVG display, matching the district maps. Hover objects for their name, applied level, footprint and source coordinate. The blue cross marks a cell selected from the topology's `deployment_zone`. Building and trap images are embedded directly into the generated SVG from `assets/capital/`, so the SVG is self-contained; see `assets/capital/README.md` for the replaceable per-object sprite naming convention. Until a custom sprite is supplied, the renderer uses the category placeholder.

**Coordinate alignment was visually confirmed by the user for the Golem Quarry level-1 layout.** The maximum-level rendering changes upgrade levels only; it must preserve the same object positions and footprints.

## 2. Run the first maximum-level Mountain Golem probe

```bash
bash sim/capital_probe.sh --district golem_quarry
```

The probe raises all district buildings and traps to their effective maximum levels, bounded by the district cap and each object's own maximum in the active runtime. The runtime CSV contains `Mountain Golem` (ID 76000027) but no `Mountain Golem Squad`. The external `clash-of-clans-data` dataset independently models Mountain Golem as a standalone troop and its barracks as a separate building. The probe must not require a non-existent squad row. Its current diagnostic path uses the Mountain Golem character ID as the deployment/unit ID and sets `unit_upgrades[].cnt` to maximum level minus one; this is a test hypothesis for the native command contract, not yet a confirmed serialization rule. For Golem Quarry the expected Mountain Golem level is 5. See `docs/clash_data_audit.md`.

Detailed output: `data/interim/capital_probe.json`. The current probe still uses the existing reference replay harness and is diagnostic only; an actor appearing in the result and changes to building HP must be checked independently.

## 3. What to report

1. Whether the maximum-level SVG preserves the confirmed geometry and shows the expected district/object levels.
2. The printed selected deployment cell and whether that cell is visibly in the initial deployment area in game.
3. The full short console output from `sim/capital_probe.sh`, plus `data/interim/capital_probe.json` if it runs.

Do not change source object positions or topology during this comparison.
