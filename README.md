# Clash-Base-Generator

Tools and experiments for generating bases in Clan Capital (Clash of Clans).

## District topology SVG maps

Generate a polished SVG map for every source-coordinate topology JSON:

```bash
python scripts/generate_topology_svg.py
```

By default, the script reads `district_topologies/*_topology.json` and writes SVG files to `district_svgs/`.

You can also select one topology file or change the output directory:

```bash
python scripts/generate_topology_svg.py --input district_topologies/skeleton_park_topology.json
python scripts/generate_topology_svg.py --input district_topologies --output-dir previews
```

The SVG renderer rotates the map **90° clockwise for display**. It does not modify topology JSON files or coordinates, and it deliberately ignores the legacy `district_topologies/turned_90/` files. Grass cells use a subtle two-tone checkerboard; other terrain types use distinct fills and fine outlines. All map labels are in English.

## Initial deployment zones

Every `DeployArea*` rectangle in `capital_districts.csv` is expanded by `CAPITAL_BUILDING_NO_DEPLOY_MARGIN` cells (from `globals.csv`), clipped to the 50×50 map and marked `deployment_zone` on grass cells only.

## Web layout editor

Install the image conversion dependencies, generate the object catalog and trace the Capital PNG artwork into SVG assets, then start a local static server from the repository root:

```bash
python -m pip install -r requirements-layout-editor.txt
python tools/generate_capital_placeholders.py
python -m http.server 8000
```

Open [http://localhost:8000/web/layout-editor/](http://localhost:8000/web/layout-editor/). The editor supports all nine district topologies, drag-and-drop placement, footprint validation, rotation, undo, import and game-style JSON export. Details: [docs/layout_editor.md](docs/layout_editor.md).

The asset generator uses PNG artwork from [chiefpansancolt/clash-of-clans-data](https://github.com/chiefpansancolt/clash-of-clans-data), pinned to a source commit. Marked placeholders are replaced; hand-authored SVGs are preserved unless `--force` is passed.
