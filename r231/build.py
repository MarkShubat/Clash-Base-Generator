"""Build the diagnostic R23.1 release from Drive R23. No checkpoint access."""
from pathlib import Path
import sys, json, hashlib, subprocess, tempfile
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

here = Path(__file__).resolve().parent
src, book, *ids = sys.argv[1:]
old_sha = "f17160d5d3fa5e5218b753205b3b74b7033797bbcc6f449ba98f108b1517dfc8"
if hashlib.sha256(Path(src).read_bytes()).hexdigest() != old_sha:
    raise ValueError("Not the pinned R23 archive")
with tempfile.TemporaryDirectory() as tmp, ZipFile(src) as old:
    old.extractall(tmp)
    subprocess.run(["git", "apply", "--no-index", "--whitespace=error",
                    here/"release.patch"], cwd=tmp, check=True)
    with ZipFile("r23.1.zip", "w") as new:
        for name in old.namelist() + ["trainer/rl/return_check.py"]:
            path = here/"return_check.py" if name.endswith("/return_check.py") else Path(tmp)/name
            data = path.read_bytes()
            if name.endswith(".py"):
                compile(data, name, "exec")
            new.writestr(ZipInfo(name), data, compress_type=ZIP_DEFLATED)
digest = hashlib.sha256(Path("r23.1.zip").read_bytes()).hexdigest()
print(digest)
if ids:
    release, lease = ids
    nb = json.loads(Path(book).read_bytes())
    if len(nb["cells"]) != 2:
        raise ValueError("Expected two R23 cells")
    for i, cell in enumerate(nb["cells"]):
        s = "".join(cell["source"])
        if i:
            if old_sha not in s.splitlines()[1] or not s.startswith("RELEASE="):
                raise ValueError("Expected R23 launch cell")
            s = f"RELEASE={release!r}\nSHA256={digest!r}\nLEASE={lease!r}\n" + s.split("\n", 3)[3]
        s = s.replace("R23", "R23.1").replace("R23.1_multi_v1","R23_1_multi_v1") if not i else s.replace("архива R23 ", "архива R23.1 ")
        compile(s, "notebook", "exec")
        cell.update(source=s.splitlines(True), outputs=[], metadata={}, execution_count=None)
    nb["metadata"] = {"kernelspec": {"name":"python3","display_name":"Python 3"}}
    Path("R23_1.ipynb").write_text(json.dumps(nb, ensure_ascii=False, indent=1)+"\n")
