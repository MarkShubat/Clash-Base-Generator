# Capital engine layout fixture

`golem_quarry_dh5.native-layout.json` is the board-only request fragment accepted by
`tools/village-viewer/native_trial.py::layout()` in the sibling
`clash-battle-engine` checkout.

- `kind: capital`
- `board.id: GolemQuarryDistrict`
- `board.items[]: key, x, y, level`
- no obstacles, decorations, army, or orders

The 214 objects come from the upstream public plan
[`Golem Quarry 5 - 1`](https://clancapitalbases.com/capital-hall-10/golem-quarry-level5/golemquarry5-base1/),
preserved in `web/layout-editor/examples/golem_quarry_dh5.json`.
Levels are normalized to the effective DH5 maximum using the pinned editor
catalogue. This is a layout input fragment, not a complete `simulate()` request.

The editor import keeps all coordinates and warns about 11 footprint cells that
fall on non-grass terrain in our current canonical Golem Quarry topology.
The native trial layout parser checks bounds and overlap but does not itself
validate terrain placement. Do not silently relocate those objects; investigate
the topology/source coordinate discrepancy separately.
