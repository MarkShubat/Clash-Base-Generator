import json

import pytest

from tools.build_editor import build


def test_standalone_editor(tmp_path):
    out = tmp_path / "editor"
    build(out)
    assert 'ROOT="./"' in (out / "index.html").read_text(encoding="utf-8")
    assert (out / "attack.js").is_file()
    catalog = json.loads((out / "data/object_catalog.json").read_text())
    for kind in ("buildings", "traps"):
        for item in catalog[kind]:
            assert (out / "assets/capital" / kind / (item["asset"] + ".svg")).is_file()
    for district in json.loads((out / "data/processed/inventory.json").read_text())["districts"]:
        assert (out / "district_topologies" / (district + "_topology.json")).is_file()
    assert not list(out.rglob("*.py"))
    with pytest.raises(FileExistsError):
        build(out)
