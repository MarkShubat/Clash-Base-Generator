"""Local R15 operations. Never execute Colab cells."""
import argparse
import base64
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import zlib

ROOT = Path(__file__).resolve().parents[1]
NB = Path("notebooks/R15.ipynb")


def unpack(path, dest):
    code = "".join(json.loads(path.read_text())["cells"][1]["source"])
    blob = re.search(r"^PAYLOAD='([^']+)'", code, re.M)[1]
    files = json.loads(zlib.decompress(base64.b64decode(blob, validate=True)))
    for name, content in files.items():
        target = (dest / name).resolve()
        if not target.is_relative_to(dest):
            raise ValueError(name)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content)


def workflow(action):
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        work = Path(tmp)
        for folder in ("r13", "r15"):
            shutil.copytree(ROOT / folder, work / folder,
                            ignore=shutil.ignore_patterns("__pycache__", "*.pt", "*.ipynb"))
        candidate = work / NB
        candidate.parent.mkdir()
        shutil.copyfile(ROOT / NB, candidate)
        rebuild = [sys.executable, "r15/rebuild.py"]
        subprocess.run(rebuild, cwd=work, check=True)
        package = work / "package"
        unpack(candidate, package)
        if action != "build":
            subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests/rl"],
                           cwd=package, env=dict(os.environ, PYTHONPATH=str(package)), check=True)
            subprocess.run([sys.executable, "tools/test_summary.py"], cwd=ROOT, check=True)
        if action == "release":
            first = candidate.read_bytes()
            subprocess.run(rebuild, cwd=work, check=True)
            if first != candidate.read_bytes():
                raise RuntimeError("Unstable rebuild")
        if action != "test":
            candidate.replace(ROOT / NB)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["test", "build", "release", "summary"])
    action = parser.parse_args().action
    if action == "summary":
        from raid_summary import summary
        if not os.getenv("RUN"):
            parser.error("make summary RUN=/path/to/R15_multi_v1")
        print(summary(Path(os.environ["RUN"])))
    else:
        workflow(action)
