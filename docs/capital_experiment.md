# Clan Capital experiment branch

Branch: `capital-engine-experiments`, based on `capital-probe-current`.

This branch is for the Clan Capital feasibility experiment as a whole. Mountain Golem is the first deployment probe, not the scope of the branch.

## 1. Render and inspect the untouched starting layout

```bash
bash sim/render_capital_layout.sh --district golem_quarry
```

Output: `viz/golem_quarry_layout.svg`.

The renderer overlays the starting-level buildings, walls and traps on the existing 50×50 topology. The level JSON and footprint tables come from the same pinned public data-assets commit recorded in `docs/topology_source.md` (dump `v18.200.9`), unless `--level PATH` and/or `--logic-dir PATH` are supplied. This deliberately avoids mixing object indices from the old topology dump with the 19.32.4 runtime tables.

The terrain and layout use the same source x/y coordinates; the whole map is rotated 90° clockwise only for SVG display, matching the district maps. Hover objects for their data-table name, footprint and source coordinate. The blue cross marks a cell selected from the topology's `deployment_zone`.

**Coordinate alignment is still a hypothesis to verify visually.** The renderer treats level x/y as the top-left cell of each footprint. Compare the SVG with the real game before interpreting any offset as an engine bug.

## 2. Run the first Mountain Golem probe

```bash
bash sim/capital_probe.sh --district golem_quarry
```

The probe resolves the exact `Mountain Golem Squad` and `Mountain Golem` names from the active runtime's `capital_characters.csv`; it prints all matching Mountain Golem candidates and stops if the expected squad/character rows are absent. No numeric ID is hardcoded. It sends one deployment command for the squad at the selected valid deployment cell.

Detailed output: `data/interim/capital_probe.json`. The current probe still uses the existing reference replay harness and is diagnostic only; an actor appearing in the result and changes to building HP must be checked independently.

## 3. What to report

1. Whether the SVG building/wall/trap footprints align with the in-game Golem Quarry.
2. The printed selected deployment cell and whether that cell is visibly in the initial deployment area in game.
3. The full short console output from `sim/capital_probe.sh`, plus `data/interim/capital_probe.json` if it runs.

Do not change the source topology or the starting layout during this first comparison.
