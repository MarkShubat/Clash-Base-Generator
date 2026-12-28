"""Apply to published R25.1 runner.py before packaging."""
def patch(source):
    original = "    def _change(self, action):"
    assert source.count(original) == 1 and '_change_once' not in source
    return source.replace(original, '''    def _change(self, action):
        if action != 'renew':
            return self._change_once(action)
        from requests.exceptions import Timeout, ConnectionError
        for attempt in range(3):
            try:
                # Every attempt re-reads owner, expiry and ETag under the same lock.
                return self._change_once(action)
            except (TimeoutError, Timeout, ConnectionError, LeaseConflict):
                if attempt == 2:
                    raise
                time.sleep(1 << attempt)

    def _change_once(self, action):''').replace('class Lease:', 'class LeaseConflict(RuntimeError):\n    pass\n\nclass Lease:').replace(
        "raise RuntimeError('Другой процесс изменил блокировку R25')",
        "raise LeaseConflict('Другой процесс изменил блокировку R25')").replace(
        "        result = self.http.patch(self.url, headers={'If-Match': tag},",
        """        if action == 'renew' and time.monotonic() >= self._deadline:
            raise RuntimeError('R25: локальный срок блокировки истёк')
        result = self.http.patch(self.url, headers={'If-Match': tag},""")

if __name__ == '__main__':
    import zipfile,sys,hashlib,pathlib
    data=pathlib.Path(sys.argv[1])
    assert hashlib.sha256(data.read_bytes()).hexdigest()=='629dd9a8dcce3ef1e286f0414eb4ae05a7102d7ce326d8523117f4791055857d'
    with zipfile.ZipFile(data) as src, zipfile.ZipFile('r25.1.1.zip','w') as dst:
        for info in src.infolist():
            raw=src.read(info)
            if info.filename=='runner.py':
                raw=patch(raw.decode()).replace('R25_1.ipynb','R25_1_1.ipynb').replace('R25.1','R25.1.1').encode()
                compile(raw,'runner.py','exec')
            dst.writestr(info,raw)
