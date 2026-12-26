"""R19 transport. Only the Colab parent receives Drive credentials."""
import hashlib
import json
import os
import tempfile
import time
from pathlib import Path

FOLDER = 'application/vnd.google-apps.folder'
FIELDS = 'id,name,mimeType,md5Checksum,version,size'
TARGET = 'R19_multi_v1'


def connect():
    from google.oauth2.credentials import Credentials
    from google.auth.transport.requests import Request
    from googleapiclient.discovery import build
    raw = os.environ.pop('R19_DRIVE_OAUTH', None)
    if not raw:
        from google.colab import userdata
        raw = userdata.get('R19_DRIVE_OAUTH')
    try:
        data = json.loads(raw)
        creds = Credentials(None, token_uri='https://oauth2.googleapis.com/token',
                            **{k: data[k] for k in ('client_id','client_secret','refresh_token')})
        creds.refresh(Request())
    except Exception:
        raise RuntimeError('Проверьте R19_DRIVE_OAUTH и доступ к Drive') from None
    return build('drive', 'v3', credentials=creds, cache_discovery=False).files()


def checksum(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'md5').hexdigest()


class DriveStore:
    def __init__(self, api, base, districts):
        self.api, self.base, self.districts = api, base, districts
        self.run = base/'training'/'R18_multi_v1'
        self.run.mkdir(parents=True)
        self.sent = {}
        self.dirs = {}
        self.last_sync = None

    def listing(self, parent, only=None):
        items, token = {}, None
        while True:
            page = self.api.list(q=f"'{parent}' in parents and trashed=false",
                fields=f'nextPageToken,files({FIELDS})', pageSize=1000,
                pageToken=token).execute(num_retries=5)
            for f in page['files']:
                name = f['name']
                if only and name != only:
                    continue
                if name in items or name in ('', '.', '..') or '/' in name:
                    raise ValueError('Неоднозначное имя в Drive: '+name)
                items[name] = f
            token = page.get('nextPageToken')
            if not token:
                return items

    def folder(self, parent, name, create=False):
        items = self.listing(parent, name)
        if name not in items and create:
            self.api.create(body=dict(name=name, parents=[parent], mimeType=FOLDER)).execute()
            items = self.listing(parent, name)
        entry = items[name]
        if entry['mimeType'] != FOLDER:
            raise ValueError(name)
        return entry['id']

    def download(self, item, path):
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix('.partial')
        tmp.write_bytes(self.api.get_media(fileId=item['id']).execute(num_retries=5))
        if not tmp.stat().st_size or checksum(tmp) != item['md5Checksum']:
            raise IOError(path.name)
        tmp.replace(path)

    def restore(self):
        root = self.folder('root', 'Clash-Base-Generator')
        training = self.folder(root, 'training')
        existing = TARGET in self.listing(training)
        source = self.folder(training, TARGET if existing else 'R18_multi_v1')
        files = self.listing(source)
        cp = files['latest.pt']
        self.download(cp, self.run/'latest.pt')
        if 'perf.json' in files:
            self.download(files['perf.json'], self.base/'previous.json')
        import torch
        state = torch.load(self.run/'latest.pt', map_location='cpu', weights_only=True)
        self.start = state['step'] * 16
        floor = 72032
        if 'perf.json' in files:
            floor = max(floor, json.loads((self.base/'previous.json').read_text())['end'])
        if self.start < floor or not set(self.districts) <= state['districts'].keys():
            raise ValueError('Устаревший или неполный чекпойнт')
        del state
        runtime = self.folder(root, 'runtime')
        cache = self.listing(runtime)
        for name in ('prepared-30999be-7bbc8ba4ff6c.tar.gz','api34-experimental-b979f06961249b85.tar'):
            self.download(cache[name], self.base/'runtime'/name)
        bridge = 'interval-60b85299c246a409c821600a8d479d7d7fa59017'
        bins = self.listing(cache[bridge]['id'])
        for name in ('manifest.json','libclash_sim.so','replay-worker'):
            self.download(bins[name], self.base/'runtime'/bridge/name)
        hall = self.folder(root, 'hall_of_fame')
        for slug in self.districts:
            district = self.folder(hall, slug)
            for relative, parent in [('',district), ('validation',self.folder(district,'validation'))]:
                for name, item in self.listing(parent).items():
                    if name.endswith('.json'):
                        self.download(item, self.base/'hall_of_fame'/slug/relative/name)
        if self.listing(source)['latest.pt']['version'] != cp['version']:
            raise RuntimeError('Чекпойнт изменился во время загрузки')
        self.target = self.folder(training, TARGET, create=True)
        self.cp_id = cp["id"]
        self.version = cp['version'] if existing else None
        self.guard()
        if not existing:
            self.put(Path('latest.pt'), self.run/'latest.pt')
        print('R19 · продолжение с',self.start,'эпизодов',flush=True)

    def guard(self):
        f = self.listing(self.target).get('latest.pt', {})
        if f.get('version') != self.version or (self.version and f['id'] != self.cp_id):
            raise RuntimeError('Другой запуск изменил R19, запись отменена')

    def put(self, rel, path):
        from googleapiclient.http import MediaFileUpload
        parent = self.target
        if rel.parent != Path('.'):
            slug = rel.parent.name
            if slug not in self.dirs:
                self.dirs[slug] = self.folder(parent, slug, True)
            parent = self.dirs[slug]
        old = self.listing(parent).get(rel.name)
        if rel.name == 'latest.pt' and (old or {}).get('version') != self.version:
            raise RuntimeError('Конфликт версий R19')
        digest = checksum(path)
        media = MediaFileUpload(str(path), resumable=True, chunksize=8*1024**2)
        if old:
            request = self.api.update(fileId=old['id'], media_body=media, fields=FIELDS)
        else:
            request = self.api.create(body=dict(name=rel.name, parents=[parent]),
                                      media_body=media, fields=FIELDS)
        result = request.execute(num_retries=5)
        if result['md5Checksum'] != digest:
            raise IOError(rel.name)
        if rel.name == 'latest.pt':
            self.version, self.cp_id = result['version'], result['id']

    def sync(self, final=False):
        if not final and self.last_sync is not None and time.monotonic()-self.last_sync < 300:
            return
        self.guard()
        with tempfile.TemporaryDirectory(dir=self.base) as temp:
            pending = {}
            cp = self.run/'latest.pt'
            stamp = cp.stat().st_mtime_ns
            for p in self.run.rglob('*'):
                if not p.is_file() or p.suffix not in ('.json','.pt','.html'):
                    continue
                rel = p.relative_to(self.run)
                changed = p.stat().st_mtime_ns
                if self.sent.get(rel) == changed:
                    continue
                dest = Path(temp)/rel
                dest.parent.mkdir(exist_ok=True,parents=True)
                if p.suffix == '.html':
                    dest.write_bytes(p.read_bytes())
                else:
                    os.link(p,dest)
                pending[rel] = changed
            if cp.stat().st_mtime_ns != stamp or (self.run/'perf.json').stat().st_mtime_ns < stamp:
                if final:
                    raise RuntimeError('Незавершённое сохранение')
                return
            for rel in sorted(pending, key=lambda r: r.name != 'latest.pt'):
                self.put(rel, Path(temp)/rel)
            self.sent.update(pending)
            self.last_sync = time.monotonic()
