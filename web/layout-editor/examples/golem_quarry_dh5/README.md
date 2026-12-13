# Golem Quarry DH5 — fixture archive

This directory keeps the same plan in separate provenance and output stages.

- `invalid/golem_quarry_dh5.json`: untouched author reconstruction. Known issue: 4 placements overlap non-grass topology (11 footprint cells). Preserve it as a negative fixture.
- `render/`: game-style level JSON exported by the editor's **Export game JSON** action. This is the input format for `tools/04_render_capital_layout.py --level ...`.
- `engine/`: native `kind: capital` board fragment exported by **Export engine layout** and consumed by `native_trial.layout()`.

Never overwrite the author source with a repaired or exported variant. The editor browser download dialog requires saving each file into the appropriate folder manually.
