"""Reproducible R21.4.1 overlay on the immutable R21.2 release."""

import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

HERE = Path(__file__).resolve().parent
BASE = "cc10a8964683027ec528dc8e860b735e3c61241f73a52d82dbd9ffdc12516fa3"


def build(archive, output):
    if hashlib.sha256(archive.read_bytes()).hexdigest() != BASE:
        raise ValueError("Use the pinned R21.2 archive")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        with zipfile.ZipFile(archive) as src:
            src.extractall(root)
        subprocess.run(
            ["git", "apply", "--no-index", str(HERE / "adapter.patch")],
            cwd=root,
            check=True,
        )
        for path in (
            "rl/engine/guards.py",
            "rl/guard_check.py",
            "rl/raid_assets.py",
            "tools/clash-replay/guards.h",
            "tests/rl/test_guards.py",
        ):
            dest = root / "trainer" / path
            dest.write_bytes((HERE / dest.name).read_bytes())
        with zipfile.ZipFile(output, "w") as dst:
            for path in sorted(root.rglob("*")):
                if path.is_file():
                    name = path.relative_to(root).as_posix()
                    if path.suffix == ".py":
                        compile(path.read_bytes(), name, "exec")
                    dst.writestr(
                        zipfile.ZipInfo(name),
                        path.read_bytes(),
                        compress_type=zipfile.ZIP_DEFLATED,
                    )
    return hashlib.sha256(output.read_bytes()).hexdigest()


def notebook(source, dest, archive, release_id, book_id):
    nb = json.loads(source.read_bytes())
    config, code = nb["cells"]
    config["source"] = (
        "".join(config["source"]).replace("R21.2", "R21.4.1").splitlines(True)
    )
    body = "".join(code["source"])
    if BASE not in body or body.count("book_id=") != 1:
        raise ValueError("Use R21.2 notebook")
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    body = f"RELEASE={release_id!r}\nSHA256={digest!r}\n" + body.split("\n", 2)[2]
    head, tail = body.split("book_id=")
    body = head + "book_id=" + repr(book_id) + ")" + tail.split(")", 1)[1]
    compile(body, "launch", "exec")
    code["source"] = body.splitlines(True)
    for cell in nb["cells"]:
        cell.update(execution_count=None, outputs=[], metadata={})
    nb["metadata"] = {"kernelspec": {"name": "python3", "display_name": "Python 3"}}
    dest.write_text(json.dumps(nb, ensure_ascii=False, indent=1) + "\n")


if __name__ == "__main__":
    src, out, *extra = sys.argv[1:]
    print(build(Path(src), Path(out)))
    if extra:
        template, target, release, book = extra
        notebook(Path(template), Path(target), Path(out), release, book)
