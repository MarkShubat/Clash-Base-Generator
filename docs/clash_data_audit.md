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

## Verified Golem Quarry DH5 examples

The following values were read directly from the package's individual JSON records:

| Object | DH5 count |
|---|---:|
| Cannon | 15 |
| Blast Bow | 3 |
| Air Defense | 9 |
| Spear Thrower | 12 |
| Multi Cannon | 3 |
| Multi Mortar | 4 |
| Rapid Rockets | 3 |
| Rocket Artillery | 3 |
| Hidden Mega Tesla | 1 |
| Crusher | 2 |
| Air Bombs | 2 |
| Wooden House | 8 |
| Slanted House | 4 |
| Small Hut | 4 |
| Mine | 5 |
| Log Trap | 6 |
| Zap Trap | 6 |
| Mountain Golem Quarry (barracks) | 1 |
| Wall | 160 |

These are inventory counts from the external dataset, not a reconstruction of placement coordinates. The list is a working subset, not yet a complete audited manifest. In particular, verify all object categories and reconcile the inventory with the 19.32.4 logic CSVs before using it as a strict assertion.

## Important Mountain Golem clarification

The package models Mountain Golem as a standalone Clan Capital troop (`data/clan-capital/troops/mountain-golem.json`) and its building as a separate barracks record (`data/clan-capital/army-buildings/barracks/mountain-golem-quarry.json`). The barracks record has one available instance in Golem Quarry at each District Hall level.

This agrees with our runtime CSV observation: `capital_characters.csv` contains `Mountain Golem` (ID 76000027), while `capital_squads.csv` has no `Mountain Golem Squad`. Do not require a fictitious squad entry. This does **not** yet establish the exact battle-document troop composition or deployment encoding; inspect the native command contract before changing that part of the probe.

## What it does not provide

- No per-player or max-level district layout coordinates.
- No placements for the buildings that are unlocked later.
- No guarantee that the current package's wiki-derived values exactly match APK 19.32.4.
- No substitute for the game dump when resolving runtime class IDs, data indices, or battle serialization.

## Next research step

Build a complete per-district inventory from the package's Clan Capital JSON (defenses, traps, army buildings, houses, walls, halls), compare every count and max level with the pinned game tables, and then search separately for real max-level layout snapshots / export formats. Only after locating authoritative coordinates should the renderer add missing objects to a map.
