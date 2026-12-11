#!/bin/bash
set -euo pipefail
image=${1:?Pass the CI-built image tag}
docker run --rm -i --network none --entrypoint /usr/bin/python3 "$image" - <<'PY'
import json, os, pathlib, subprocess, sys, tempfile, time, urllib.error, urllib.request
import numpy, jinja2, regex, yaml, psutil, jsonschema, PIL, gguf
from serve import server

root = pathlib.Path('/opt/maya')
meta = json.loads((root / 'BUILD.json').read_text())
assert meta['backend'] == 'hip' and meta['hip_arch'] == 'gfx1201'
assert meta['maya_commit'] == 'c3aeeefda94ff1d4ec260a31fb99093417494b83'
assert meta['llama_commit'] == '3cf03257f219afbe7334045ff7c6a06ac68c627d'
version = subprocess.check_output([str(root / 'bin/maya-ds4'), '--version'], text=True)
assert meta['maya_version'] in version and meta['maya_commit'] in version, version
subprocess.run([str(root / 'bin/maya-ds4'), '--help'], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
subprocess.run(['sha256sum', '-c', 'SHA256SUMS'], cwd=root, check=True)
assert 'not found' not in subprocess.check_output(['ldd', str(root / 'bin/maya-ds4')], text=True)
assert not pathlib.Path('/dev/kfd').exists(), 'Smoke container unexpectedly sees a GPU'
token = 'ci-smoke-only'
env = {**os.environ, 'MAYA_API_KEY': token}
with tempfile.TemporaryFile(mode='w+') as log:
    process = subprocess.Popen([sys.executable, '-m', 'serve.server', '--engine', 'mock',
                                '--host', '127.0.0.1', '--port', '8080', '--script', 'CI_MAYA_OK'],
                               env=env, stdout=log, stderr=subprocess.STDOUT)
    try:
        for _ in range(60):
            assert process.poll() is None, 'Mock frontend exited'
            try:
                urllib.request.urlopen('http://127.0.0.1:8080/health', timeout=1).close()
                break
            except urllib.error.URLError:
                time.sleep(0.25)
        else:
            raise RuntimeError('Mock frontend did not start')
        try:
            urllib.request.urlopen('http://127.0.0.1:8080/v1/models', timeout=5)
        except urllib.error.HTTPError as error:
            assert error.code == 401, error.code
        else:
            raise RuntimeError('API accepted a request without the required key')
        headers = {'Authorization': 'Bearer ' + token, 'Content-Type': 'application/json'}
        req = urllib.request.Request('http://127.0.0.1:8080/v1/models', headers=headers)
        models = json.load(urllib.request.urlopen(req, timeout=5))
        body = {'model': models['data'][0]['id'], 'messages': [{'role': 'user', 'content': 'ping'}],
                'max_tokens': 16, 'stream': False, 'chat_template_kwargs': {'enable_thinking': False}}
        req = urllib.request.Request('http://127.0.0.1:8080/v1/chat/completions',
                                     data=json.dumps(body).encode(), headers=headers)
        answer = json.load(urllib.request.urlopen(req, timeout=10))
        assert answer['choices'][0]['message']['content'] == 'CI_MAYA_OK', answer
        print('Offline image smoke passed: native version, libraries, hashes, Python imports, authenticated OpenAI frontend')
        print(json.dumps(meta, sort_keys=True))
    except Exception:
        log.seek(0)
        print(log.read()[-6000:])
        raise
    finally:
        process.terminate()
        process.wait(timeout=15)
PY
