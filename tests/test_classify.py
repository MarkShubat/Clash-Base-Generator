import importlib.util
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "tools" / "02_classify.py"
spec = importlib.util.spec_from_file_location("classify_apk", SCRIPT)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def test_known_signatures():
    assert module.classify(b"SCLZ" + b"\x00" * 20)[0] == "SCLZ signature"
    assert module.classify(b"Sig:" + b"\x00" * 20)[0] == "Supercell Sig: wrapper"
    assert module.classify(bytes.fromhex("28 b5 2f fd") + b"\x00" * 20)[0] == "Zstandard frame"
    assert module.classify(b"\x5d\x00\x00\x04" + b"\x00" * 20)[0] == "LZMA raw candidate"


def test_report_on_fake_unpacked_tree(tmp_path):
    source = tmp_path / "unpacked"
    (source / "assets" / "logic").mkdir(parents=True)
    (source / "assets" / "csv").mkdir(parents=True)
    (source / "assets" / "logic" / "buildings.csv").write_bytes(b"Sig:" + b"\x00" * 12)
    (source / "assets" / "csv" / "sample.csv").write_bytes(b"Name,HP\nCannon,100\n")

    report = module.build_report(source)
    assert "Supercell Sig: wrapper — 1" in report
    assert "Plain-text/CSV candidate — 1" in report
    assert "buildings.csv" in report
    assert "sample.csv" in report
