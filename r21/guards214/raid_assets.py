"""Extend the disposable 30999be simulation bundle. Never edit the source cache."""

import csv, hashlib, io, sys
from pathlib import Path


def prepare(root):
    assets = root / "assets/logic/capital_buildings.csv"
    raw = assets.read_bytes()
    if (
        hashlib.sha256(raw).hexdigest()
        != "a046d3c377a1e0834b20ed189c7d779355b87c884a869ff2ccc8637b9dc182e8"
    ):
        raise ValueError("Unsupported Capital table")
    table = list(csv.reader(io.StringIO(raw.decode())))
    names = [r[0] for r in table[2:] if r and r[0]]
    if len(names) != 62 or names[55] != "Goblin Thrower":
        raise ValueError("Capital registry mismatch")
    template = next(r for r in table if r[0] == "Super Giant Post")
    extra = io.StringIO()
    writer = csv.writer(extra, lineterminator="\n")
    # One zero-footprint source per free survivor. All types are appended.
    for actor, count in [
        ("Spear Goblin", 4),
        ("Super Giant", 5),
        ("Siege Cart", 5),
        ("Defensive Super Dragon", 5),
    ]:
        for level in range(1, count + 1):
            row = template.copy()
            for key, value in dict(
                Name=f"Raid return {actor} {level}",
                DefenceTroopCharacter=actor,
                DefenceTroopLevel=str(level),
                DefenceTroopCount="1",
                Width="0",
                Height="0",
            ).items():
                row[table[0].index(key)] = value
            writer.writerow(row)
    assets.write_bytes(raw.rstrip() + b"\n" + extra.getvalue().encode())
    source = root.parents[2] / "tools/clash-replay/replay_document.c"
    text = source.read_text()
    marker = "        int frozen = building_frozen(building);"
    if text.count(marker) != 1:
        raise ValueError("Unsupported defense stream")
    # The adapter removes the private counter before exposing the snapshot.
    source.write_text(
        text.replace(
            marker,
            """        if (type == 63000055) {
            void *attack=read_pointer(building,0x40);
            if (attack) sample[used++]=(ClashDefenseState){
                .id=read_integer(building,0x30), .angle=-2, .tier=read_integer(attack,0x9c)};
            if (used >= 512) break;
        }
"""
            + marker,
        )
    )


if __name__ == "__main__":
    prepare(Path(sys.argv[1]))
