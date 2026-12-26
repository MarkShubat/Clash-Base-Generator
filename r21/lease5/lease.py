class Lease:
    def __init__(self, session, file_id):
        self.http = session
        self.url = 'https://www.googleapis.com/drive/v2/files/' + file_id
        self.owner = uuid.uuid4().hex
        self._lock = threading.RLock()
        self._stop = threading.Event()
        self._failure = None
        self._deadline = 0.0

    def change(self, action):
        with self._lock:
            if action == 'renew' and self._failure is not None:
                raise RuntimeError('R21: продление блокировки не удалось') from self._failure
            try:
                self._change(action)
            except Exception as exc:
                if action == 'renew':
                    self._failure = exc
                raise

    def _change(self, action):
        started = time.monotonic()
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
            raise RuntimeError('R21 занят или блокировка потеряна')
        props.update(owner=self.owner, expires=str(0 if action == 'free' else now+TTL))
        result = self.http.patch(self.url, headers={'If-Match': tag},
                                 json={'properties': [
                                     dict(key=k,value=props[k],visibility='PUBLIC')
                                     for k in ('owner','expires')]}, timeout=30)
        if result.status_code == 412:
            raise RuntimeError('Другой процесс изменил блокировку R21')
        result.raise_for_status()
        # Use the request start as a conservative monotonic local expiry.
        self._deadline = 0.0 if action == 'free' else started + TTL
        if action == 'take':
            self._failure = None

    def check(self):
        with self._lock:
            if self._failure is not None:
                raise RuntimeError('R21: блокировка потеряна, запись отменена') from self._failure
            remaining = self._deadline - time.monotonic()
            if remaining <= 0:
                raise RuntimeError('R21: срок блокировки истёк, запись отменена')
            # A new upload chunk should begin with ample time on the lease.
            if remaining < 2 * HEARTBEAT:
                self.change('renew')

    def _beat(self):
        while not self._stop.wait(HEARTBEAT):
            try:
                self.change('renew')
            except Exception:
                # change() latched the failure; no more writes via check().
                return

    @contextmanager
    def held(self):
        self.change('take')
        self._stop.clear()
        thread = threading.Thread(target=self._beat, name='r21-lease', daemon=True)
        thread.start()
        try:
            yield
        finally:
            self._stop.set()
            thread.join()
            # CAS and owner checks still apply; never free a successor's lease.
            self.change('free')
