"""Ensure Docker Hub serves the image configuration that passed the CI smoke test."""
import json
import re
import subprocess
import sys

reference, expected_config, expected_index = sys.argv[1:]
assert re.fullmatch(r'sha256:[0-9a-f]{64}', expected_config)
assert re.fullmatch(r'sha256:[0-9a-f]{64}', expected_index)


def inspect(ref, raw=False):
    cmd = ['docker', 'buildx', 'imagetools', 'inspect']
    if raw:
        cmd.append('--raw')
    return subprocess.check_output(cmd + [ref], text=True)


details = inspect(reference)
assert re.search(r'^Digest:\s+' + re.escape(expected_index) + r'\s*$', details, re.M), details
manifest = json.loads(inspect(reference, raw=True))
if 'manifests' in manifest:
    matches = [item for item in manifest['manifests']
               if item.get('platform', {}).get('os') == 'linux'
               and item['platform'].get('architecture') == 'amd64']
    assert len(matches) == 1, matches
    repository = reference.rsplit(':', 1)[0]
    manifest = json.loads(inspect(repository + '@' + matches[0]['digest'], raw=True))
assert manifest['config']['digest'] == expected_config, 'Published image differs from the smoke-tested image'
print('Docker Hub manifest verified:', expected_index)
print('Smoke-tested image configuration verified:', expected_config)
