import importlib.util
import json
import struct
import subprocess
import sys
import zipfile
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "tools" / "01_inventory.py"
spec = importlib.util.spec_from_file_location("inventory", SCRIPT)
inventory = importlib.util.module_from_spec(spec)
spec.loader.exec_module(inventory)


def fake_manifest():
    strings = ["manifest", "versionCode", "versionName", "18.0.1"]
    blob, offs = b"", []
    for s in strings:
        offs.append(len(blob))
        blob += struct.pack("<H", len(s)) + s.encode("utf-16-le") + b"\0\0"
    blob += b"\0" * (-len(blob) % 4)
    start = 28 + 4 * len(strings)
    pool = struct.pack("<HHI5I", 1, 28, start + len(blob), len(strings), 0, 0, start, 0)
    pool += struct.pack(f"<{len(offs)}I", *offs) + blob
    none = 0xFFFFFFFF
    attrs = struct.pack("<IIIHBBI", none, 1, none, 8, 0, 0x10, 180001)
    attrs += struct.pack("<IIIHBBI", none, 2, 3, 8, 0, 0x03, 3)
    tag = struct.pack("<HHIII", 0x0102, 16, 36 + len(attrs), 1, none)
    tag += struct.pack("<IIHHHHHH", none, 0, 20, 20, 2, 0, 0, 0) + attrs
    body = pool + tag
    return struct.pack("<HHI", 3, 8, 8 + len(body)) + body


def test_manifest_version():
    assert inventory.manifest_version(fake_manifest()) == {"versionCode": 180001, "versionName": "18.0.1"}


def test_inventory_on_fake_apk(tmp_path):
    apk = tmp_path / "fake.apk"
    with zipfile.ZipFile(apk, "w") as z:
        z.writestr("AndroidManifest.xml", fake_manifest())
        z.writestr("assets/logic/buildings.csv", b"Name,HP\n")
        z.writestr("lib/arm64-v8a/libg.so", b"\x7fELF")
    subprocess.run([sys.executable, str(SCRIPT), str(apk), "--root", str(tmp_path)], check=True)
    entries = json.loads((tmp_path / "data/interim/inventory.json").read_text())
    game = json.loads((tmp_path / "config/game_version.json").read_text())
    assert len(entries) == 3
    assert game["version_name"] == "18.0.1"
    assert game["libg"][0]["path"] == "lib/arm64-v8a/libg.so"
    assert (tmp_path / "data/raw/unpacked/fake/assets/logic/buildings.csv").is_file()
