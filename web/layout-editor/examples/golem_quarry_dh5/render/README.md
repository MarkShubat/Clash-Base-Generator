# Render input

Save the editor's **Export game JSON** output here as `golem_quarry_render_layout.json`.

It is a game-style level JSON with `buildings[]` and `traps[]`, suitable for:
```bash
python tools/04_render_capital_layout.py --district golem_quarry --level web/layout-editor/examples/golem_quarry_dh5/render/golem_quarry_render_layout.json --output viz/golem_quarry_dh5.svg
```

This file is generated from an edited layout; it must not replace the untouched source under `../invalid/`.
