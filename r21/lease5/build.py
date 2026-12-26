"""R21.4.1 transport-only overlay; no model, engine or training changes."""
import hashlib
import json
from pathlib import Path
import zipfile
import sys

BASE = "16f5375f92e2f539f62dd843293ced0a8933f23edd4563fb9883b3d88e641d19"
HERE = Path(__file__).resolve().parent

def transform(source):
    assert source.count("TTL = 1800") == 1
    start = source.index("class Lease:")
    end = source.index("\n\ndef validate(", start)
    source = source[:start].replace("TTL = 1800", "TTL = 300\nHEARTBEAT = 60\nimport threading") + (HERE / "lease.py").read_text() + source[end:]
    # Check ownership health before mutation, even for secondary telemetry.
    for old, new in (
        ("            self.api.create(body=dict(name=name, parents=[parent], mimeType=FOLDER)).execute()",
         "            self.lease.check()\n            self.api.create(body=dict(name=name, parents=[parent], mimeType=FOLDER)).execute()"),
        ("        result = request.execute(num_retries=5)\n        if result['md5Checksum'] != digest:",
         "        result = None\n        while result is None:\n            self.lease.check()\n            _, result = request.next_chunk(num_retries=1)\n        self.lease.check()\n        if result['md5Checksum'] != digest:"),
    ):
        if source.count(old) != 1:
            raise ValueError("Unexpected runner source")
        source = source.replace(old, new)
    compile(source, "runner.py", "exec")
    return source

def build(archive, output):
    if hashlib.sha256(archive.read_bytes()).hexdigest() != BASE:
        raise ValueError("Expected pinned R21.4.1 release")
    with zipfile.ZipFile(archive) as src, zipfile.ZipFile(output, "w") as dst:
        for name in sorted(src.namelist()):
            data = src.read(name)
            if name == "runner.py":
                data = transform(data.decode()).encode()
            dst.writestr(zipfile.ZipInfo(name), data, compress_type=zipfile.ZIP_DEFLATED)
    return hashlib.sha256(output.read_bytes()).hexdigest()

def notebook(source, dest, archive, release_id, book_id):
    nb = json.loads(source.read_bytes())
    config, code = nb["cells"]
    body = "".join(code["source"])
    if BASE not in body or body.count("book_id=") != 1:
        raise ValueError("Expected R21.4.1 notebook")
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    body = f"RELEASE={release_id!r}\nSHA256={digest!r}\n" + body.split("\n", 2)[2]
    head, tail = body.split("book_id=")
    body = head + "book_id=" + repr(book_id) + ")" + tail.split(")", 1)[1]
    compile(body,"launch","exec")
    code["source"] = body.splitlines(True)
    config["source"] = "".join(config["source"]).replace("R21.4.1", "R21.4.1-lease5").splitlines(True)
    for cell in nb["cells"]:
        cell.update(execution_count=None, outputs=[], metadata={})
    nb["metadata"] = {"kernelspec":{"name":"python3","display_name":"Python 3"}}
    dest.write_text(json.dumps(nb,ensure_ascii=False,indent=1)+"\n")

if __name__ == "__main__":
    src, out, *extra = sys.argv[1:]
    print(build(Path(src), Path(out)))
    if extra:
        template, dest, release, book = extra
        notebook(Path(template),Path(dest),Path(out),release,book)
