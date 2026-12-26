"""Apply R23 to a private copy of extracted R22 trainer sources."""
import hashlib
from pathlib import Path
import subprocess
import sys
from zipfile import ZipFile

here = Path(__file__).resolve().parent
src, dest = map(Path, sys.argv[1:])
if hashlib.sha256(src.read_bytes()).hexdigest() != '98ad43d170fc158a632fce3c227d4eb3f670a336ad7ab8828ae5e0539301ce33':
    raise ValueError('unexpected R22 archive')
dest.mkdir(parents=True, exist_ok=False)
with ZipFile(src) as archive:
    archive.extractall(dest, [n for n in archive.namelist() if n.startswith('trainer/')])
subprocess.run(['git','apply','--no-index','--whitespace=error',here/'zone.patch'],cwd=dest,check=True)
