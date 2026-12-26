"""Run once on a trusted desktop, outside Colab and the repository."""
import json
import os
import sys
from pathlib import Path
from google_auth_oauthlib.flow import InstalledAppFlow

flow = InstalledAppFlow.from_client_secrets_file(
    sys.argv[1], ['https://www.googleapis.com/auth/drive'])
creds = flow.run_local_server(port=0, prompt='consent', access_type='offline')
if not creds.refresh_token:
    raise RuntimeError('No refresh token')
out = Path.home() / '.r19-drive-oauth.json'
with os.fdopen(os.open(out, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'w') as f:
    json.dump({key:getattr(creds,key) for key in ('client_id','client_secret','refresh_token')},f)
print('Файл для переноса в секрет Colab:', out)
