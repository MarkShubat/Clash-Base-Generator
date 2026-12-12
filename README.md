# Clash-Base-Generator

Tools and experiments for generating bases in Clan Capital (Clash of Clans).

## District topology SVG maps

Generate a polished SVG map for every source-coordinate topology JSON:

```bash
python generate_topology_svg.py
```

By default, the script reads `district_topologies/*_topology.json` and writes SVG files to `district_svgs/`.

You can also select one topology file or change the output directory:

```bash
python generate_topology_svg.py --input district_topologies/skeleton_park_topology.json
python generate_topology_svg.py --input district_topologies --output-dir previews
```

The SVG renderer rotates the map **90° clockwise for display**. It does not modify topology JSON files or coordinates, and it deliberately ignores the legacy `district_topologies/turned_90/` files. Grass cells use a subtle two-tone checkerboard; other terrain types use distinct fills and fine outlines. All map labels are in English.

## Initial deployment zones

Topology extraction reads every non-empty `DeployAreaX/Y/Width/Height` rectangle in the district's `capital_districts.csv` record and unions them, regardless of `RequiredCapitalHallLevels`. The resulting `deployment_zone` cells mark only the initial safe deployment area: terrain cells retain their terrain type, and rectangles are clipped to the 50×50 map. Expansion of the available deployment area as blocking buildings are destroyed is combat-engine state and is not encoded in static topology.
