# External Clan Capital data source audit

Reviewed: 2026-12-13

Candidate source: [chiefpansancolt/clash-of-clans-data](https://github.com/chiefpansancolt/clash-of-clans-data), npm package `clash-of-clans-data`.

The repository documents typed Clan Capital JSON records, image paths, per-object level data, `availablePerDistrict` counts indexed by District Hall level, and the District Hall unlock requirements. Its source states that the dataset is compiled from the Clash of Clans Wiki, not extracted from our pinned v18.200.9 game dump. Treat it as a cross-check / inventory source until its version and values are validated against APK 19.32.4 runtime tables.

## What it provides

For a district building, `availablePerDistrict` contains an entry such as:

```json
{
  "district": "golemQuarry",
  "countPerDistrictHall": [1, 1, 2, 2, 3]
}
```

The array is indexed by District Hall level (index 0 = DH1). A separate `levels[]` array contains `districtHallRequired`, allowing the maximum available object level to be derived for a given DH level. This is the missing source of object inventory/counts that our starting layout JSON does not contain.

The dataset's `district-hall.json` states that Golem Quarry unlocks at Capital Hall 7 and its DH5 unlock requirement is Capital Hall 10. Our target profile for Golem Quarry therefore corresponds to CH10 / DH5.

## Verified Golem Quarry DH5 inventory

The following counts were retrieved from the individual Clan Capital JSON records in the package. Zero means that the object type is not available in Golem Quarry according to this dataset.

### Defenses

| Object | Count | Footprint |
|---|---:|---:|
| Cannon | 15 | 2×2 |
| Air Defense | 9 | 2×2 |
| Air Bombs | 2 | 2×2 |
| Bomb Tower | 0 | 2×2 |
| Crusher | 2 | 2×2 |
| Giant Cannon | 0 | 3×3 |
| Hidden Mega Tesla | 1 | 2×2 |
| Inferno Tower | 0 | 3×3 |
| Mini-Minion Hive | 0 | 3×3 |
| Multi Cannon | 3 | 2×2 |
| Multi Mortar | 4 | 2×2 |
| Raid Cart Post | 0 | 3×3 |
| Rapid Rockets | 3 | 2×2 |
| Reflector | 0 | 2×2 |
| Rocket Artillery | 3 | 3×3 |
| Spear Thrower | 12 | 2×2 |
| Super Dragon Post | 0 | 3×3 |
| Super Giant Post | 0 | 3×3 |
| Super Wizard Tower | 0 | 2×2 |
| Blast Bow | 3 | 4×4 |
| Goblin Thrower | 0 | 3×3 |
| **Defense subtotal** | **57** | |

### Traps, houses and other structures

| Object | Count | Footprint | Level data |
|---|---:|---:|---|
| Mine | 5 | 1×1 | DH5 cap 5 |
| Mega Mine | 0 | 2×2 | DH5 cap 5 |
| Log Trap | 6 | 2×2 | DH5 cap 5 |
| Zap Trap | 6 | 1×1 | DH5 cap 5 |
| Spear Trap | 0 | 2×2 | DH5 cap 4 |
| Wooden House | 8 | 3×3 | fixed level 1 |
| Slanted House | 4 | 3×3 | fixed level 1 |
| Small Hut | 4 | 2×2 | fixed level 1 |
| Goblin Hall | 0 | 3×3 | not available in Golem Quarry |
| Mountain Golem Quarry barracks | 1 | 5×5 | DH5 |
| District Hall | 1 | 4×4 | level 5 at CH10 |
| Wall | 160 | 1×1 | DH5 |

The listed inventory totals **57 defenses + 17 traps + 16 houses + 1 barracks + 1 District Hall + 160 walls = 252 placed objects**, excluding obstacles, ruins and decorations. This total is a useful reconciliation target for a max-level layout inventory, not proof of coordinates or of exact placement legality.

The source's `levels[].districtHallRequired` field gates defense/trap upgrade levels. Houses have only a level-1 record in this dataset, so they correctly remain level 1 even at DH5. This is consistent with the `Slanted House L1` and `Wooden House L1` labels seen in our current SVG.

## Delta against the current starting-layout render

The user-checked Golem Quarry starting JSON currently renders as 83 buildings and 5 traps. The observed composition is: 60 walls; 2 Cannons; 1 each of Air Defense, Blast Bow, Crusher, Hidden Mega Tesla, Mountain Golem Quarry, Multi Cannon and Rapid Rockets; 2 Multi Mortars; 3 Spear Throwers; 2 Slanted Houses; 4 Wooden Houses; 1 District Hall; plus 2 Air Bombs, 3 Log Traps and 1 Mine / Zap Trap (see the SVG's object tooltips for the exact labels).

Compared with the DH5 inventory above, the expected additional placements are:

| Object | Additional copies |
|---|---:|
| Cannon | 13 |
| Air Defense | 8 |
| Blast Bow | 2 |
| Crusher | 1 |
| Multi Cannon | 2 |
| Multi Mortar | 2 |
| Rapid Rockets | 2 |
| Rocket Artillery | 3 |
| Spear Thrower | 9 |
| Wall | 100 |
| Wooden House | 4 |
| Slanted House | 2 |
| Small Hut | 4 |
| Log Trap | 3 |
| Mine | 4 |
| Zap Trap | 5 |
| **Total** | **164** |

Thus the package inventory implies 152 additional building entries and 12 additional trap entries compared with the current starting-layout render. This arithmetic assumes the current SVG counts and the external inventory refer to the same object categories. It gives us a strong count-based completeness check once a placement source is found.

## Important Mountain Golem clarification

The package models Mountain Golem as a standalone Clan Capital troop (`data/clan-capital/troops/mountain-golem.json`) and its building as a separate barracks record (`data/clan-capital/army-buildings/barracks/mountain-golem-quarry.json`). The barracks record has one available instance in Golem Quarry at each District Hall level.

This agrees with our runtime CSV observation: `capital_characters.csv` contains `Mountain Golem` (ID 76000027), while `capital_squads.csv` has no `Mountain Golem Squad`. Do not require a fictitious squad entry. This does **not** yet establish the exact battle-document troop composition or deployment encoding; inspect the native command contract before changing that part of the probe.

## Coordinate-source investigation

A real community DH5 layout is publicly available on [ClashBuilder](https://clashbuilder.com/index.php/clan-capital-bases/ch7/golem-quarry). Its detail page identifies the layout as Golem Quarry DH5, and exposes both a full layout screenshot and an in-game share link:

- Layout: [Golem Quarry Level 5 Layout with Link 2026 - CH7 #16](https://clashbuilder.com/index.php/clan-capital-bases/ch7/golem-quarry/ch7-golem-quarry-base-2287)
- Screenshot: [full layout image](https://clashbuilder.com/storage/base-layouts/main/cc-best-golem-quarry-level-5-layout-for-clashofclans-1.webp)
- Share link: `https://link.clashofclans.com/en/?action=OpenLayout&id=TH5:CC:6:AAAADQAAAAKsQTsvfrFSz5oWUaJ0hr1n`

The screenshot is a useful real-world visual reference and can be manually reconstructed against our grid if we decide to use this community layout as a provisional test map. The share link contains an opaque server-side layout identifier; the public landing page does not expose a JSON placement list. The page labels it as a user-created defense layout, not the game's original starting layout.

[AllClash also publishes a Golem Quarry DH5 screenshot](https://www.allclash.com/golem-quarry-level-5-layout-january-2025/), but its current copy links are PRO-gated. Its full overview page includes screenshots for all nine district maximum levels.

The [coc.tools Golem Quarry page](https://coc.tools/cc?d=golem-quarry) independently lists the same DH5 defensive inventory and counts, and confirms the Mountain Golem Quarry barracks. This is a useful independent cross-check of the package-derived inventory.

## What it does not provide

- No machine-readable placement coordinates. The community screenshot is visual-only; the in-game share link resolves through the game and its opaque identifier is not a placement JSON export.
- No placements for the buildings that are unlocked later.
- No guarantee that the current package's wiki-derived values exactly match APK 19.32.4.
- No substitute for the game dump when resolving runtime class IDs, data indices, or battle serialization.

## Next research step

Build a complete per-district inventory from the package's Clan Capital JSON (defenses, traps, army buildings, houses, walls, halls), compare every count and max level with the pinned game tables, and then search separately for real max-level layout snapshots / export formats. Only after locating authoritative coordinates should the renderer add missing objects to a map.
