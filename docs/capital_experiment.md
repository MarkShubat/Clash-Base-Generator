# Clan Capital experiment branch

Branch: \`capital-engine-experiments\`, based on \`capital-probe-current\`.

This branch is for the Clan Capital feasibility experiment as a whole. Mountain Golem is the first deployment probe, not the scope of the branch.

## 1. Render and inspect the untouched starting layout

After \`bash sim/verify.sh\` has prepared the sibling engine runtime:

\`\`\`bash
bash sim/render_capital_layout.sh --district golem_quarry
\`\`\`

Output: \`viz/golem_quarry_layout.svg\`.

The renderer overlays the actual starting-level buildings, walls and traps on the existing 50×50 topology. The terrain and layout use the same source x/y coordinates; the whole map is rotated 90° clockwise only for SVG display, matching the district maps. Hover objects for their data-table name, footprint and source coordinate. The blue cross marks a cell selected from the topology's \`deployment_zone\`.

The level JSON comes from the pinned public data-assets commit recorded in \`docs/topology_source.md\`, unless \`--level PATH\` is supplied. Footprints come from the matching \`19.32.4/assets/logic/capital_buildings.csv\` and \`capital_traps.csv\` in the sibling runtime.

**Coordinate alignment is still a hypothesis to verify visually.** The renderer treats level x/y as the top-left cell of each footprint. Compare the SVG with the real game before interpreting any offset as an engine bug.

## 2. Run the first Mountain Golem probe

\`\`\`bash
bash sim/capital_probe.sh --district golem_quarry
\`\`\`

The probe now resolves the exact \`Mountain Golem Squad\` and \`Mountain Golem\` names from the active runtime's \`capital_characters.csv\`; it prints all matching Mountain Golem candidates and stops if the expected squad/character rows are absent. No numeric ID is hardcoded. It sends one deployment command for the squad at the selected valid deployment cell.

Detailed output: \`data/interim/capital_probe.json\`. The current probe still uses the existing reference replay harness and is diagnostic only; an actor appearing in the result and changes to building HP must be checked independently.

## 3. What to report

1. Whether the SVG building/wall/trap footprints align with the in-game Golem Quarry.
2. The printed selected deployment cell and whether that cell is visibly in the initial deployment area in game.
3. The full short console output from \`sim/capital_probe.sh\`, plus \`data/interim/capital_probe.json\` if it runs.

Do not change the source topology or the starting layout during this first comparison.
