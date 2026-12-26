import hashlib, json, os, sys, shutil, tempfile, zipfile
from pathlib import Path
from google.auth.transport.requests import AuthorizedSession
from googleapiclient.discovery import build


def launch():
    if RELEASE.startswith('PRIVATE_') or LEASE.startswith('PRIVATE_'):
        raise RuntimeError('Откройте выпущенную копию R20 на Drive')
    if sys.version_info < (3,12) or not Path('/content').is_dir():
        raise RuntimeError('Нужен Colab Linux с Python 3.12+')
    if shutil.disk_usage('/content').free < 3*1024**3:
        raise RuntimeError('Мало места в /content')
    import torch, numpy
    if not all(shutil.which(x) for x in ('curl','tar')):
        raise RuntimeError('Нужны curl и tar')
    api, session = connect()
    cache = Path('/content/r20-cache')
    cache.mkdir(exist_ok=True)
    archive = cache / (SHA256+'.zip')
    if not archive.exists() or hashlib.sha256(archive.read_bytes()).hexdigest() != SHA256:
        raw = api.get_media(fileId=RELEASE).execute(num_retries=5)
        if hashlib.sha256(raw).hexdigest() != SHA256:
            raise ValueError('SHA-256 архива R20 не совпадает')
        archive.write_bytes(raw)
    with zipfile.ZipFile(archive) as bundle, tempfile.TemporaryDirectory(dir='/content') as work:
        ctx = dict(api=api,session=session,lease_id=LEASE,base=Path(work),cache_dir=cache,
                   bundle_zip=bundle,settings=CONFIG)
        exec(compile(bundle.read('runner.py'),'runner.py','exec'),ctx)


launch()
