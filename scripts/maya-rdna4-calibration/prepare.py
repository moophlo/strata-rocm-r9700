#!/usr/bin/env python3
"""Capture a fresh Maya baseline without reading or persisting credential values."""
import json
from datetime import datetime
from pathlib import Path
import subprocess
from zoneinfo import ZoneInfo

stamp = datetime.now(ZoneInfo('Asia/Dubai')).strftime('%Y%m%d-%H%M%S')
root = Path('/home/muflo/.local/state/strata-tests')
report = root / ('maya-rdna4-tuning-' + stamp)
report.mkdir(mode=0o700)
for kind, name in [('deploy','maya-dsv41'),('svc','strata-dsv41-trial'),('svc','strata-orca-trial')]:
    value = json.loads(subprocess.check_output(['/usr/bin/kubectl','-n','vllm','get',kind,name,'-o','json']))
    value.pop('status',None)
    value['metadata'] = {key:item for key,item in value['metadata'].items()
                         if key in ('name','namespace','labels','annotations')}
    value['metadata'].get('annotations',{}).pop('kubectl.kubernetes.io/last-applied-configuration',None)
    if kind == 'deploy':
        assert value['spec']['replicas'] == 1, 'Expected one active production replica'
    (report/(kind+'-'+name+'-before.json')).write_text(json.dumps(value,indent=2)+'\n')
(root/'latest-maya-rdna4-tuning-path').write_text(str(report)+'\n')
print(report)
