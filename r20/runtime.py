"""R20 transport. DriveStore and Path come from the frozen R19 module."""
import shutil
import uuid
from contextlib import contextmanager

TARGET20 = 'R20_multi_v1'
TTL = 1800


class Lease:
    def __init__(self, session, file_id):
        self.http = session
        self.url = 'https://www.googleapis.com/drive/v2/files/' + file_id
        self.owner = uuid.uuid4().hex

    def change(self, action):
        response = self.http.get(self.url, params={'fields':'etag,properties,labels(trashed)'}, timeout=30)
        response.raise_for_status()
        meta = response.json()
        tag = meta.get('etag') or response.headers.get('ETag')
        if not tag or tag == '*' or tag.startswith('W/'):
            raise RuntimeError('Drive не вернул надёжный ETag. Запись запрещена')
        props = {p['key']:p['value'] for p in meta.get('properties', [])
                 if p.get('visibility') == 'PUBLIC'}
        now = int(time.time())
        busy = int(props.get('expires', 0)) > now
        if meta['labels']['trashed'] or (busy if action == 'take' else
                                  not busy or props.get('owner') != self.owner):
            raise RuntimeError('R20 занят или блокировка потеряна')
        props.update(owner=self.owner, expires=str(0 if action == 'free' else now+TTL))
        result = self.http.patch(self.url, headers={'If-Match': tag},
                                 json={'properties': [
                                     dict(key=k,value=props[k],visibility='PUBLIC')
                                     for k in ('owner','expires')]}, timeout=30)
        if result.status_code == 412:
            raise RuntimeError('Другой процесс изменил блокировку R20')
        result.raise_for_status()

    @contextmanager
    def held(self):
        self.change('take')
        try:
            yield
        finally:
            self.change('free')


def validate(path, districts):
    import torch
    ck = torch.load(path, map_location='cpu', weights_only=True)
    if (ck['schema'] != 'R15-trapd-1' or not ck['model'] or not ck['opt']['state']
            or not ck['opt']['param_groups'] or not ck['cards'] or not ck['objective']
            or not set(districts) <= ck['districts'].keys() or ck['step']*16 < 72032):
        raise ValueError('Неполное состояние тренера')
    return ck['step']*16


class SafeStore(DriveStore):
    def listing(self, parent, only=None):
        items = super().listing(parent, only)
        if (parent != getattr(self,'target',None) or only or
                not getattr(self,'cp_id',None)):
            return items
        # Drive list can lag writes. Check the exact object before guard AND put.
        cp = self.api.get(fileId=self.cp_id, fields=FIELDS+',parents,trashed').execute(num_retries=5)
        if (cp['id'] != self.cp_id or cp['name'] != 'latest.pt' or cp['trashed']
                or parent not in cp['parents']
                or items.get('latest.pt',cp)['id'] != self.cp_id):
            raise RuntimeError('R20 latest.pt заменён или перемещён')
        if cp['md5Checksum'] != self.expected_md5:
            raise RuntimeError('R20 latest.pt изменён, запись отменена')
        self.version = cp['version']
        items['latest.pt'] = cp
        return items

    def write_checkpoint(self, path):
        super().put(Path('latest.pt'),path)
        self.expected_md5 = checksum(path)

    def guard(self):
        self.lease.change('renew')
        super().guard()

    def download(self, item, path):
        if 'runtime' not in path.parts and 'hall_of_fame' not in path.parts:
            return super().download(item, path)
        # Only immutable engine files and current JSONs, never checkpoints.
        cache = self.cache / path.relative_to(self.base)
        if not cache.is_file() or checksum(cache) != item['md5Checksum']:
            super().download(item, cache)
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(cache, path)

    def restore(self):
        root = self.folder('root','Clash-Base-Generator')
        training = self.folder(root,'training')
        self.target = self.folder(training,TARGET20,True)
        own = self.listing(self.target)
        current = own.get('latest.pt', {})
        self.version, self.cp_id = current.get('version'), current.get('id')
        self.expected_md5 = current.get('md5Checksum')
        self.recovered = False
        self.saved_at = None
        self.started = time.time()
        self.minutes = MINUTES
        self.good = self.base/'verified.pt'
        self.start = 0
        sources = []
        if 'latest.pt' in own or 'previous.pt' in own:
            sources = [(TARGET20,self.target,own)]
        elif 'perf.json' in own:
            raise RuntimeError('В R20 отсутствуют оба сохранения')
        else:
            for name in ('R19_multi_v1','R18_multi_v1'):
                if name in self.listing(training):
                    folder = self.folder(training,name)
                    files = self.listing(folder)
                    if 'latest.pt' in files or 'perf.json' in files:
                        sources.append((name,folder,files))
        watched = []
        for name,folder,files in sources:
            floor = 72032
            if 'perf.json' in files and name != TARGET20:
                self.download(files['perf.json'], self.base/'perf.json')
                floor = max(floor,json.loads((self.base/'perf.json').read_text())['end'])
            for key in ('latest.pt','previous.pt'):
                if key not in files:
                    continue
                item = files[key]
                tmp = self.base/'candidate.pt'
                self.download(item,tmp)
                try:
                    episodes = validate(tmp,self.districts)
                except Exception:
                    if key != 'latest.pt' or 'previous.pt' not in files:
                        raise
                    continue
                if episodes < floor:
                    raise ValueError('Checkpoint отстаёт от perf.json')
                watched.append((folder,key,item))
                if episodes > self.start:
                    self.start, self.source = episodes, name
                    self.recovered = key == 'previous.pt'
                    tmp.replace(self.good)
                break
        if not self.start:
            raise RuntimeError('Нет проверенного checkpoint')
        shutil.copyfile(self.good,self.run/'latest.pt')
        self.resources(root)
        for slug in self.districts:
            if not any((self.base/'hall_of_fame'/slug).glob('*.json')):
                raise ValueError('Нет обучающих баз для '+slug)
        for folder,key,item in watched:
            actual = self.listing(folder)[key]
            if (actual['id'],actual['version']) != (item['id'],item['version']):
                raise RuntimeError('Источник изменился во время переноса')
        self.guard()
        if not current or self.recovered:
            self.write_checkpoint(self.good)
        if 'previous.pt' not in own:
            super().put(Path('previous.pt'),self.good)
        self.episodes = self.start
        print('R20 ·',self.source,'→',self.start,'эпизодов · резерв',self.recovered)

    def report(self, state, stage='', error=None):
        self.guard()
        summary = dict(version=20,state=state,stage=stage,error=error,
                       source=self.source,recovered=self.recovered,episodes=self.episodes,
                       saved_at=self.saved_at,updated_at=time.time(),
                       remaining_seconds=max(0,int(self.minutes*60-time.time()+self.started)))
        perf = self.run/'perf.json'
        if perf.exists():
            p = json.loads(perf.read_text())
            if p['end'] == self.episodes:
                summary.update(episodes_per_hour=round((p['end']-p['start'])*3600/max(1,p['elapsed'])),
                               accepted_demos=p.get('acceptedDemos'),special_replays=p.get('specialReplays'))
        live = self.run/'live.json'
        if live.exists():
            snapshot = json.loads(live.read_text())
            if snapshot.get('episodes') == self.episodes:
                summary.update(policy=snapshot.get('policy'),window=snapshot.get('window'))
        path = self.base/'status.json'
        path.write_text(json.dumps(summary,ensure_ascii=False))
        super().put(Path('status.json'),path)

    def put(self, rel, path):
        if rel.name == 'status.json':
            return
        if rel.name == 'latest.pt':
            count = validate(path,self.districts)
            if count < self.episodes or json.loads((path.parent/'perf.json').read_text())['end'] != count:
                raise ValueError('Несогласованное сохранение')
            self.guard()
            if count > self.episodes:
                super().put(Path('previous.pt'),self.good)
            self.guard()
            self.write_checkpoint(path)
            shutil.copyfile(path,self.good)
            self.episodes, self.saved_at = count, time.time()
        else:
            super().put(rel,path)

    def sync(self, final=False):
        before = self.last_sync
        super().sync(final)
        if final or before != self.last_sync:
            self.report('completed' if final else 'running','train')
