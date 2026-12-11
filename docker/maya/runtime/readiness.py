import json
import os
import urllib.request

try:
    key = os.environ.get('MAYA_API_KEY') or os.environ.get('API_KEY', '')
    port = int(os.environ.get('PORT', '8080'))
    req = urllib.request.Request(f'http://127.0.0.1:{port}/health', headers={'Authorization': 'Bearer ' + key})
    with urllib.request.urlopen(req, timeout=3) as response:
        data = json.load(response)
    assert data.get('status') == 'ok' and not data.get('unloaded', False)
    assert data.get('max_context') == int(os.environ.get('CONTEXT', '524288'))
except Exception:
    raise SystemExit(1)
