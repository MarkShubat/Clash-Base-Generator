#!/usr/bin/env python3
"""Build the Capital object catalog and replace marked SVG placeholders with traced game art.

Source images: chiefpansancolt/clash-of-clans-data, pinned to IMAGE_COMMIT.
Only missing or explicitly marked placeholder SVGs are replaced; hand-authored art is preserved.
"""
import argparse
import csv
import html
import json
import re
import tempfile
import urllib.request
from pathlib import Path

from PIL import Image
import vtracer

ROOT = Path(__file__).resolve().parents[1]
DATA_PIN = "https://raw.githubusercontent.com/Enjoyop2/Clash-of-Clans-data-assets/26587c9757d9535ce568b651de28e1196ff90b94/v18.200.9/logic/"
IMAGE_REPO = "chiefpansancolt/clash-of-clans-data"
IMAGE_COMMIT = "7afaa0375e5865c04021836a3a4192ffcfea092d"
IMAGE_ROOT = f"https://raw.githubusercontent.com/{IMAGE_REPO}/{IMAGE_COMMIT}/images/clan-capital/"

TRACE_CONFIG = vtracer.Config(
    mode="spline",
    hierarchical="stacked",
    filter_speckle=6,
    color_precision=5,
    layer_difference=20,
    corner_threshold=60,
    path_precision=2,
)

# The logic-table display names do not always match the image repository slugs.
# These aliases were checked against the pinned source repository tree.
SOURCE_ALIASES = {
    "Flying Fortress Barracks": ["army-buildings/barracks/flying-fortress-yard"],
    "Super PEKKA Barracks": ["army-buildings/barracks/power-pekka-barracks"],
    "Hog Rider Barracks": ["army-buildings/barracks/hog-raider-barracks"],
    "Mountain Golem Barracks": ["army-buildings/barracks/mountain-golem-quarry"],
    "Mega Tesla": ["defenses/hidden-mega-tesla"],
    "Siege Cart Post": ["defenses/raid-cart-post"],
    "Mega Sparky Barracks": ["army-buildings/barracks/mega-sparky-workshop"],
    "Goblin Post": ["other/houses/goblin-outpost"],
}

def records(filename, level_col, class_id, kind):
    path = ROOT / "data/interim/layout_logic_v18.200.9" / filename
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        with urllib.request.urlopen(DATA_PIN + filename, timeout=60) as response:
            path.write_bytes(response.read())
    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    result = []
    current = None
    for row in rows[1:]:
        name = (row.get("Name") or "").strip()
        level = int((row.get(level_col) or "1").strip() or 1)
        if name:
            slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
            current = {
                "name": name,
                "kind": kind,
                "dataId": class_id * 1000000 + len(result),
                "width": max(1, int(row.get("Width") or 1)),
                "height": max(1, int(row.get("Height") or 1)),
                "maxLevel": max(1, level),
                "asset": slug,
            }
            result.append(current)
        elif current:
            current["maxLevel"] = max(current["maxLevel"], level)
    return result

def source_directories(obj):
    slug = obj["asset"]
    if obj["kind"] == "trap":
        return [f"traps/{slug}"]

    # Prefer verified aliases where the logic-table name differs from the
    # source repository's visual asset slug, then retain generic slug lookup.
    directories = list(SOURCE_ALIASES.get(obj["name"], []))
    directories.extend([
        f"defenses/{slug}",
        f"army-buildings/barracks/{slug}",
        f"army-buildings/spell-factories/{slug}",
        f"army-buildings/army-camp/{slug}",
        f"army-buildings/{slug}",
        f"halls/{slug}",
        f"other/houses/{slug}",
        f"other/{slug}",
        f"walls/{slug}",
    ])
    return list(dict.fromkeys(directories))

def download_source_image(obj):
    for directory in source_directories(obj):
        for level in range(obj["maxLevel"], 0, -1):
            states = ("normal", "active") if obj["kind"] == "building" else ("normal",)
            for state in states:
                relative = f"{directory}/{state}/level-{level}.png"
                try:
                    request = urllib.request.Request(
                        IMAGE_ROOT + relative,
                        headers={"User-Agent": "Clash-Base-Generator asset builder"},
                    )
                    with urllib.request.urlopen(request, timeout=30) as response:
                        return response.read(), relative
                except Exception:
                    continue
    return None, None

def placeholder_svg(obj):
    name = html.escape(obj["name"])
    initials = "".join(word[0] for word in obj["name"].split()[:2]).upper()
    color = "#d97852" if obj["kind"] == "trap" else "#9ac66c"
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="128" height="128" viewBox="0 0 128 128">\n'
        f'  <title>{name} sprite placeholder</title>\n'
        f'  <rect x="5" y="5" width="118" height="118" rx="15" fill="#18251c" stroke="{color}" stroke-width="3"/>\n'
        f'  <path d="M22 93L64 25L106 93Z" fill="{color}" fill-opacity=".22" stroke="{color}" stroke-width="3"/>\n'
        f'  <text x="64" y="76" text-anchor="middle" font-family="Arial" font-size="26" font-weight="bold" fill="#f0f4eb">{initials}</text>\n'
        f'  <text x="64" y="111" text-anchor="middle" font-family="Arial" font-size="9" fill="#dbe6d8">{name}</text>\n'
        f'</svg>\n'
    )

def is_replaceable_placeholder(path):
    if not path.exists():
        return True
    content = path.read_text(encoding="utf-8", errors="ignore").lower()
    return (
        "placeholder" in content
        or "replace art" in content
        or 'fill="#18251c"' in content
        or "m22 93l64 25l106 93z" in content
    )

def trace_png(png_bytes, destination, temp_dir):
    source = temp_dir / "source.png"
    normalized = temp_dir / "normalized.png"
    source.write_bytes(png_bytes)
    with Image.open(source) as image:
        image.convert("RGBA").save(normalized, "PNG")
    TRACE_CONFIG.convert_file(str(normalized), str(destination))

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--force", action="store_true", help="replace every per-object SVG, including hand-authored art")
    args = parser.parse_args()

    buildings = records("capital_buildings.csv", "BuildingLevel", 63, "building")
    traps = records("capital_traps.csv", "Level", 67, "trap")
    catalog_path = ROOT / "web/layout-editor/data/object_catalog.json"
    catalog_path.parent.mkdir(parents=True, exist_ok=True)
    catalog_path.write_text(
        json.dumps(
            {
                "source": {"repository": "Enjoyop2/Clash-of-Clans-data-assets", "commit": "26587c9757d9535ce568b651de28e1196ff90b94", "version": "v18.200.9"},
                "imageSource": {"repository": IMAGE_REPO, "commit": IMAGE_COMMIT, "path": "images/clan-capital"},
                "buildings": buildings,
                "traps": traps,
            },
            ensure_ascii=False,
            indent=2,
        ) + "\n",
        encoding="utf-8",
    )

    traced = 0
    preserved = 0
    placeholders = 0
    missing = []
    with tempfile.TemporaryDirectory(prefix="capital-assets-") as temp:
        temp_dir = Path(temp)
        for obj in buildings + traps:
            folder = ROOT / "assets/capital" / ("buildings" if obj["kind"] == "building" else "traps")
            folder.mkdir(parents=True, exist_ok=True)
            destination = folder / (obj["asset"] + ".svg")
            replaceable = args.force or is_replaceable_placeholder(destination)
            if not replaceable:
                preserved += 1
                continue

            png_bytes, source_path = download_source_image(obj)
            if png_bytes:
                try:
                    trace_png(png_bytes, destination, temp_dir)
                    traced += 1
                    print(f"TRACED {obj['name']}: {source_path} -> {destination.relative_to(ROOT)}")
                    continue
                except Exception as error:
                    print(f"TRACE ERROR {obj['name']}: {error}")

            missing.append(obj["name"])
            if not destination.exists() or replaceable:
                destination.write_text(placeholder_svg(obj), encoding="utf-8")
                placeholders += 1
            print(f"NO SOURCE IMAGE: {obj['name']}")

    print(
        f"Catalog: {len(buildings)} buildings, {len(traps)} traps; "
        f"traced {traced}; preserved custom SVGs {preserved}; placeholders {placeholders}."
    )
    if missing:
        print("Objects without a usable source image: " + ", ".join(missing))

if __name__ == "__main__":
    main()
