"""Export the static editor and only its runtime resources to a new folder."""
import argparse
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
EDITOR = ROOT / "web/layout-editor"


def build(destination: Path):
    destination = destination.resolve()
    if destination.exists():
        raise FileExistsError(f"Choose a new output directory: {destination}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=destination.parent) as tmp:
        out = Path(tmp)
        html = (EDITOR / "index.html").read_text(encoding="utf-8")
        if html.count('ROOT="../../"') != 1:
            raise ValueError("Check the editor resource root before packaging")
        (out / "index.html").write_text(html.replace('ROOT="../../"', 'ROOT="./"'), encoding="utf-8")
        shutil.copy2(EDITOR / "attack.js", out)
        (out / "data").mkdir()
        shutil.copy2(EDITOR / "data/object_catalog.json", out / "data")
        for path in ("data/processed/inventory.json", "data/processed/obstacles.json",
                     "examples/golem_quarry/valid.board.json"):
            (out / path).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / path, out / path)
        for path, pattern in (("district_topologies", "*_topology.json"),
                              ("assets/capital/buildings", "*.svg"),
                              ("assets/capital/traps", "*.svg")):
            files = sorted((ROOT / path).glob(pattern))
            if not files:
                raise FileNotFoundError(path)
            (out / path).mkdir(parents=True)
            for source in files:
                shutil.copy2(source, out / path)
        shutil.copy2(ROOT / "assets/capital/README.md", out / "assets/capital")
        out.rename(destination)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    build(parser.parse_args().destination)
