#!/usr/bin/env python3
"""Exclusive-GPU runtime calibration with restoration of the saved Deployment."""
import ast
import base64
import copy
import hashlib
import io
import json
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import tarfile
import time
import urllib.request

HERE = Path(__file__).resolve().parent
REPORT = Path('/home/muflo/.local/state/strata-tests/latest-maya-tuning-path').read_text().strip()
REPORT = Path(REPORT)
STAMP = REPORT.name.removeprefix('maya-tuning-')
POD = 'maya-calibration-' + STAMP
HOST_STATE = '/media/muflo/2TBfast1/strata-cache/' + POD
K = ['/usr/bin/kubectl','-n','vllm']
SSH = ['ssh','-o','BatchMode=yes','-o','ConnectTimeout=5','-i','/home/muflo/.ssh/id_rsa_diapolinux','192.168.10.15']
BEFORE = json.loads((REPORT/'deploy-maya-dsv41-before.json').read_text())
IMAGE = BEFORE['spec']['template']['spec']['containers'][0]['image']
ALLOWED = {'MAYA_DS4_LANE_PAR_QUANT','MAYA_DS4_DRAFT_COST','DS4_DSPARK_MAX','DS4_STORE_POLICY','MAYA_DS4_CPU_LANE'}


def k(*args,body=None,timeout=60):
    return subprocess.check_output(K+list(args),input=body,text=True,timeout=timeout)


def event(**value):
    print(json.dumps(value),flush=True)


def apply(value):
    event(kubernetes=k('apply','-f','-',body=json.dumps(value)).strip())


def scale(n):
    event(kubernetes=k('scale','deploy/maya-dsv41','--replicas='+str(n)).strip())


def wait_empty():
    end=time.monotonic()+180
    while time.monotonic()<end:
        d=json.loads(k('get','pods','-l','app.kubernetes.io/name=maya-dsv41','-o','json'))
        if not d['items']:return
        time.sleep(3)
    raise TimeoutError('Production Pod termination timed out')


def wait_production():
    end=time.monotonic()+1200
    while time.monotonic()<end:
        d=json.loads(k('get','deploy','maya-dsv41','-o','json'))
        if d['spec']['replicas']==1 and d.get('status',{}).get('readyReplicas')==1:return
        event(waiting='production readiness');time.sleep(10)
    raise TimeoutError('Production restoration timed out')


def call(path,key):
    req=urllib.request.Request('http://127.0.0.1:8080'+path,headers={'Authorization':'Bearer '+key})
    with urllib.request.urlopen(req,timeout=15) as f:return json.load(f)


def validate_inputs():
    folder=REPORT/'results'
    frozen=json.loads((folder/'frozen-inputs.json').read_text())
    bank={hashlib.sha256(json.dumps(ids).encode()).hexdigest()
          for prompts in frozen['kinds'].values() for ids in prompts}
    rows=[json.loads(line) for line in (folder/'native-requests.jsonl').read_text().splitlines()]
    ledger=json.loads((folder/'ledger.json').read_text())
    counts={}
    for label in ledger['variants']:
        measured=[r for r in rows if r['variant']==label and r['cap']==frozen['answer_cap']]
        assert len(measured)==len(bank), 'Incomplete prompt bank: '+label
        assert {r['prompt_ids_sha256'] for r in measured}==bank, 'Prompt mismatch: '+label
        assert all(r['seed']==int(r['prompt_ids_sha256'][:8],16) for r in measured), 'Seed mismatch: '+label
        counts[label]=len(measured)
    proof={'expected_prompts':len(bank),'measured_per_variant':counts,'all_prompts_and_seeds_match':True}
    (REPORT/'input-alignment-verification.json').write_text(json.dumps(proof,indent=2)+'\n')
    return proof


def validate_code(name):
    result=json.loads((REPORT/'results'/f'{name}-acceptance.json').read_text())
    text=result['code']['choices'][0]['message']['content']
    chunks=re.findall(r'```(?:python|py)?\s*\n(.*?)```',text,re.S)
    code=chunks[0] if chunks else text
    ast.parse(code)
    folder=REPORT/'code';folder.mkdir(exist_ok=True)
    target=folder/(name+'.py');target.write_text(code)
    evaluator=folder/'verify-lru.py'
    if not evaluator.exists():
        evaluator.write_bytes((HERE/'verify_lru.py').read_bytes())
    p=subprocess.run(['bwrap','--unshare-all','--die-with-parent','--clearenv','--setenv','PATH','/usr/bin',
        '--ro-bind','/usr','/usr','--ro-bind','/lib','/lib','--ro-bind','/lib64','/lib64','--proc','/proc',
        '--dev','/dev','--tmpfs','/tmp','--ro-bind',str(folder),'/work','--chdir','/work',
        '/usr/bin/python3','-I','-S','-B','/work/verify-lru.py','/work/'+target.name],
        capture_output=True,text=True,timeout=20)
    (REPORT/(name+'-code-verification.json')).write_text(p.stdout)
    assert p.returncode==0 and json.loads(p.stdout)['passed'], 'Independent code gate failed: '+name
    return json.loads(p.stdout)


def main():
    secret=json.loads(k('get','secret','strata-api','-o','json'))
    key=base64.b64decode(secret['data']['API_KEY']).decode().strip()
    assert BEFORE['spec']['replicas']==1
    current=json.loads(k('get','deploy','maya-dsv41','-o','json'))
    assert current['spec']['template']==BEFORE['spec']['template'],'Deployment changed since snapshot'
    meta=json.loads(k('exec','deploy/maya-dsv41','--','cat','/opt/maya/BUILD.json'))
    assert meta['maya_commit']=='c3aeeefda94ff1d4ec260a31fb99093417494b83'
    cfg=json.loads(k('exec','deploy/maya-dsv41','--','cat','/state/config.json'))
    assert 'api_key' not in cfg
    turbo=subprocess.check_output(SSH+['cat','/sys/devices/system/cpu/intel_pstate/no_turbo'],text=True).strip()
    assert turbo=='1'
    (REPORT/'base-config.json').write_text(json.dumps(cfg,indent=2)+'\n')
    (REPORT/'benchmark-plan.json').write_text(json.dumps({'image':IMAGE,'build':meta,'variants':
        ['baseline','none','parallel-quant','draft-cost','draft3','lfu','cpu-auto','combined-if-qualified'],
        'gain_threshold':.05,'max_kind_regression':.05,'max_parallel4_regression':.05,
        'official_tool':'/opt/maya/source/tools/calibrate_ds4.py','max_driver_seconds':7200,
        'protocol':'v2 full official bank and prompt-hash seeds',
        'driver_sha256':hashlib.sha256((HERE/'inside.py').read_bytes()).hexdigest(),
        'host_state':HOST_STATE,'turbo_disabled':True},indent=2)+'\n')
    end=time.monotonic()+1800
    while True:
        state=call('/status',key);live=call('/metrics',key).get('live',{})
        if not state.get('busy') and not state.get('queued') and not live.get('active'):break
        assert time.monotonic()<end,'Production remained busy'
        event(waiting='current inference to finish');time.sleep(5)
    armed=False;process=None;candidate=None
    try:
        armed=True;scale(0);wait_empty()
        prepare='''import hashlib,json,pathlib,shutil
source=pathlib.Path('/media/muflo/2TBfast1/strata-cache/maya-dsv41-atomicchat/pack')
target=pathlib.Path(TARGET)
target.mkdir(mode=0o700)
shutil.copytree(source,target/'pack',symlinks=True)
(target/'base-config.json').write_text(CONFIG)
print(json.dumps({'profile_sha256':hashlib.sha256((target/'pack/expert-profile.bin').read_bytes()).hexdigest(),'pack_files':[p.name for p in (target/'pack').iterdir()]}))
'''.replace('TARGET',repr(HOST_STATE)).replace('CONFIG',repr(json.dumps(cfg)))
        receipt=subprocess.check_output(SSH+['sudo','-n','python3','-'],input=prepare,text=True,timeout=120)
        (REPORT/'pack-copy-receipt.json').write_text(receipt)
        spec=copy.deepcopy(BEFORE['spec']['template']['spec'])
        spec['restartPolicy']='Never';spec['terminationGracePeriodSeconds']=10
        container=spec['containers'][0]
        container['command']=['/usr/bin/sleep','infinity'];container.pop('args',None)
        for field in ('startupProbe','readinessProbe','livenessProbe'):container.pop(field,None)
        container['env'] += [{'name':'MAYA_API_KEY','valueFrom':{'secretKeyRef':{'name':'strata-api','key':'API_KEY'}}}]
        for volume in spec['volumes']:
            if volume['name']=='state':volume['hostPath']['path']=HOST_STATE
        pod={'apiVersion':'v1','kind':'Pod','metadata':{'name':POD,'namespace':'vllm',
             'labels':{'app.kubernetes.io/name':'maya-calibration'}},'spec':spec}
        (REPORT/'diagnostic-pod.json').write_text(json.dumps(pod,indent=2)+'\n');apply(pod)
        k('wait','--for=condition=Ready','pod/'+POD,'--timeout=600s',timeout=620)
        event(calibration_started=POD,image=IMAGE)
        with (HERE/'inside.py').open() as source,(REPORT/'native-driver.log').open('w') as log:
            process=subprocess.Popen(K+['exec','-i',POD,'--','python3','-'],stdin=source,stdout=log,stderr=subprocess.STDOUT)
            deadline=time.monotonic()+7200
            while process.poll() is None:
                assert time.monotonic()<deadline, 'Calibration time budget reached; restoring production'
                event(calibration_running=True,log=str(REPORT/'native-driver.log'))
                time.sleep(30)
            assert process.returncode==0,'Native calibration failed; inspect native-driver.log'
        # Retrieve structured evidence before releasing the diagnostic Pod.
        script="import sys,tarfile; t=tarfile.open(fileobj=sys.stdout.buffer,mode='w|'); t.add('/state/results',arcname='results'); t.close()"
        archive=subprocess.check_output(K+['exec',POD,'--','python3','-c',script],timeout=90)
        with tarfile.open(fileobj=io.BytesIO(archive)) as tar:tar.extractall(REPORT,filter='data')
        ledger=json.loads((REPORT/'results/ledger.json').read_text())
        validate_inputs()
        code_checks={'baseline':validate_code('baseline')}
        decision=ledger['decision']
        if decision['best']!='baseline':
            code_checks['selected']=validate_code('selected')
            if not decision['requires_wrapper_change']:
                candidate=copy.deepcopy(BEFORE)
                values={e['name']:e for e in candidate['spec']['template']['spec']['containers'][0]['env']}
                for name,value in decision['config'].get('env',{}).items():
                    if name in ALLOWED:values[name]={'name':name,'value':str(value)}
                candidate['spec']['template']['spec']['containers'][0]['env']=list(values.values())
                (REPORT/'candidate-deployment.json').write_text(json.dumps(candidate,indent=2)+'\n')
            else:event(release_required='DSpark none needs a configurable entrypoint; restoring baseline before release')
        decision['code_gate_pending_host_sandbox']=False
        decision['host_code_verification']=code_checks
        (REPORT/'completed-decision.json').write_text(json.dumps(decision,indent=2)+'\n')
    finally:
        if process and process.poll() is None:
            process.terminate()
        try:
            event(kubernetes=k('delete','pod',POD,'--ignore-not-found=true','--wait=true','--timeout=180s',timeout=200).strip())
        finally:
            if armed:
                try:
                    apply(candidate or BEFORE);wait_production()
                    health=call('/health',key)
                    assert health['version']=='1.2.12' and health['max_context']==524288
                except BaseException:
                    if candidate:
                        event(candidate_start_failed=True,restoring_baseline=True)
                        apply(BEFORE);wait_production()
                    raise
                (REPORT/'production-restored.json').write_text(json.dumps(health,indent=2)+'\n')
                event(production_ready=True,candidate_applied=bool(candidate))


if __name__=='__main__':
    signal.signal(signal.SIGTERM,lambda *_:(_ for _ in ()).throw(KeyboardInterrupt()))
    main()
