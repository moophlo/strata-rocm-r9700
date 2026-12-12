#!/usr/bin/env python3
"""Run Maya's pinned, official DS4 calibration against bounded runtime variants.

Executed in a diagnostic Pod using the published inference image. No build,
download, host executable, or original model/profile write is performed.
"""
import concurrent.futures
import copy
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import statistics
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request

ROOT = Path('/opt/maya/source')
STATE = Path('/state')
OUT = STATE / 'results'
OUT.mkdir(exist_ok=True)
sys.path[:0] = ['/opt/maya/runtime', str(ROOT / 'tools'), str(ROOT)]
import calibrate_ds4 as CDS
from gpu_guard import verify_gpu
from serve.server import StrataEngine, child_env, engine_args

KEY = os.environ['MAYA_API_KEY']
START = time.monotonic()
OFFICIAL_KIND_TARGET = CDS.KIND_TOKENS
# The upstream adaptive loop advances one shared seed counter when another
# prompt is needed after EOS. Use the complete finite bank, and a seed derived
# from each rendered prompt, so both sample identity and seed match across arms.
CDS.KIND_TOKENS = sys.maxsize
BASE = json.loads((STATE / 'base-config.json').read_text())
MODEL = BASE['model_name']
LEDGER = {'versions': json.loads(Path('/opt/maya/BUILD.json').read_text()),
          'protocol': 'v2 full official prompt bank; stable prompt-hash seeds',
          'metric': 'official DS4 equal-kind harmonic sustained decode tok/s',
          'min_gain': .05, 'max_kind_regression': .05, 'variants': {}, 'failures': {}}
CURRENT = ''
ENGINES = []


def event(**data):
    print(json.dumps({'utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), **data}), flush=True)


def save(name, value):
    p = OUT / name
    temp = p.with_suffix('.tmp')
    temp.write_text(json.dumps(value, indent=2) + '\n')
    temp.replace(p)


def checkpoint():
    save('ledger.json', LEDGER)


def arg(args, flag, value):
    args = CDS.without(list(args), flag)
    return args + ([flag, str(value)] if value is not None else [])


def config(label, env=None, dspark=None, auto=False):
    c = copy.deepcopy(BASE)
    c['env'] = {**c.get('env', {}), **(env or {}), 'MAYA_DS4_SLOT_KEEP': '0',
                'MAYA_DS4_SLOT_GB': '0', 'MAYA_DS4_SLOT_DIR': str(STATE / ('slots-' + label))}
    c['args'] = list(c['args'])
    if '--profile-readonly' not in c['args']:
        c['args'].append('--profile-readonly')
    if dspark:
        c = CDS.with_dspark(c, dspark)
    if auto:
        c['args'] = arg(c['args'], '--cpu-threads', None)
    c['log'] = str(OUT / (label + '-engine.log'))
    c['reasoning_effort'] = 'high'
    c['sampling'] = {'temperature': 1.0, 'top_p': .95}
    save(label + '-config.json', c)
    return c


def stop_engines():
    for engine in ENGINES:
        p = engine.proc
        if p.poll() is None:
            CDS.CD.CAL.close(engine)
        try:
            p.wait(timeout=20)
        except subprocess.TimeoutExpired:
            p.kill()
            p.wait(timeout=20)
    ENGINES.clear()


def start_engine(c):
    engine = StrataEngine(c['exe'], engine_args(c), cwd=c.get('cwd'), log=c.get('log'), env=child_env(c))
    ENGINES.append(engine)
    return engine


ORIGINAL_ANSWER = CDS.CD.answer
def traced_answer(engine, ids, max_new, sampling, seed):
    before = time.monotonic()
    seed = int.from_bytes(hashlib.sha256(json.dumps(ids).encode()).digest()[:4], 'big')
    n, last = ORIGINAL_ANSWER(engine, ids, max_new, sampling, seed)
    row = {'variant': CURRENT, 'prompt_ids_sha256': hashlib.sha256(json.dumps(ids).encode()).hexdigest(),
           'prompt_tokens': len(ids), 'cap': max_new, 'seed': seed, 'sampling': sampling,
           'output_tokens': n, 'wall_s': time.monotonic() - before, 'engine': last}
    with (OUT / 'native-requests.jsonl').open('a') as f:
        f.write(json.dumps(row) + '\n')
    return n, last
CDS.CD.answer = traced_answer


def measure(label, c):
    global CURRENT
    assert time.monotonic() - START < 7200, 'Calibration time budget reached'
    CURRENT = label
    warm, kinds = CDS.requests(c)
    try:
        with tempfile.TemporaryDirectory(prefix='profile-', dir=STATE) as folder:
            frozen = CDS.profile_copy(c, Path(folder))
            result = CDS.measure(frozen, label, warm, kinds, start_engine,
                                 say=lambda message: event(variant=label, message=message))
        assert all(k['tokens'] >= 2 for k in result['kinds'].values())
        assert result['tokens'] >= CDS.MIN_TOKENS // 2
        result['config'] = c
        LEDGER['variants'][label] = result
        checkpoint()
        event(measured=label, tok_s=result['tok_s'], kinds=result['kinds'])
        return result
    except Exception as error:
        LEDGER['failures'][label] = str(error).replace(KEY, '<redacted>')[:1000]
        checkpoint()
        raise
    finally:
        stop_engines()


def compare(candidate, baseline):
    ratios = {k: candidate['kinds'][k]['tok_s'] / baseline['kinds'][k]['tok_s'] for k in baseline['kinds']}
    return {'gain': candidate['tok_s'] / baseline['tok_s'] - 1, 'kind_ratios': ratios,
            'qualifies': candidate['tok_s'] >= baseline['tok_s'] * 1.05 and min(ratios.values()) >= .95}


def call(path, body=None):
    headers = {'Authorization': 'Bearer ' + KEY, 'Content-Type': 'application/json'}
    req = urllib.request.Request('http://127.0.0.1:8080' + path,
                                 data=json.dumps(body).encode() if body is not None else None, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=300) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        raise RuntimeError(f'HTTP {error.code}: ' + error.read().decode(errors='replace').replace(KEY, '<redacted>')[:1000]) from None


def completion(messages, **extra):
    return call('/v1/chat/completions', {'model': MODEL, 'temperature': 0, 'max_tokens': 768,
        'stream': False, 'chat_template_kwargs': {'enable_thinking': False}, 'strata_checkpoint': False,
        'messages': messages, **extra})


def acceptance(label, c):
    """Independent API/function/context/code cases and two four-request batches."""
    cfg = copy.deepcopy(c)
    cfg['sampling'] = {}
    path = OUT / (label + '-http-config.json')
    path.write_text(json.dumps(cfg))
    handle = (OUT / (label + '-http.log')).open('w')
    env = {**os.environ, **cfg.get('env', {})}
    p = subprocess.Popen([sys.executable, '-m', 'serve.server', '--engine', 'maya', '--config', str(path),
                          '--host', '127.0.0.1', '--port', '8080'], cwd=ROOT, env=env,
                         stdout=handle, stderr=subprocess.STDOUT, start_new_session=True)
    results = {}
    try:
        for _ in range(240):
            assert p.poll() is None, 'Acceptance API server exited'
            try:
                h = call('/health')
                if h.get('status') == 'ok' and not h.get('unloaded'):
                    assert h['max_context'] == 524288
                    break
            except (OSError, ValueError, RuntimeError):
                pass
            time.sleep(1)
        else:
            raise TimeoutError('Acceptance server readiness timed out')
        marker = 'CALIBRATION_OK_472'
        functions = [{'type': 'function', 'function': {'name': 'echo_marker', 'description': 'Return the marker.',
            'parameters': {'type': 'object', 'properties': {'marker': {'type': 'string'}}, 'required': ['marker']}}}]
        msgs = [{'role': 'user', 'content': 'Call echo_marker with marker ' + marker + '. Then return the tool result verbatim.'}]
        result = completion(msgs, tools=functions, tool_choice={'type': 'function', 'function': {'name': 'echo_marker'}}, max_tokens=192)
        message = result['choices'][0]['message']; tools = message.get('tool_calls') or []
        assert len(tools) == 1 and tools[0]['function']['name'] == 'echo_marker'
        assert json.loads(tools[0]['function']['arguments']) == {'marker': marker}
        result2 = completion(msgs + [{'role': 'assistant', 'content': message.get('content'), 'tool_calls': tools},
            {'role': 'tool', 'tool_call_id': tools[0]['id'], 'content': 'TOOL_COMPLETED_918'}], tools=functions, tool_choice='none')
        assert 'TOOL_COMPLETED_918' in (result2['choices'][0]['message'].get('content') or '')
        results['tool_cycle'] = [result, result2]
        code = completion([{'role': 'system', 'content': 'Return only complete Python code, no tests or explanations.'},
            {'role': 'user', 'content': 'Implement LRUCache(capacity) with get(key) and put(key,value), O(1), using collections.OrderedDict. '
             'Missing keys return None; both methods update recency; updating an existing key must not evict another key. Handle values 0 and None.'}])
        assert code['choices'][0]['finish_reason'] != 'length', 'Code generation truncated'
        results['code'] = code
        lines = [f'Record {i:04d}: ordinary maintenance completed, no adjustment required.' for i in range(420)]
        lines[41] = 'Verification code A: SABBIA-472.'; lines[397] = 'Verification code B: LARICE-918.'
        answer = completion([{'role': 'user', 'content': 'Read this register and return verification codes A and B in order, and nothing else.\n' + '\n'.join(lines)}], max_tokens=80)
        text = answer['choices'][0]['message'].get('content') or ''
        assert 'SABBIA-472' in text and 'LARICE-918' in text
        results['context'] = answer
        prompts = [
            'Write a detailed 1200-word tutorial about HTTP caching, with practical examples and pitfalls.',
            'Write a complete Python module with an LRU cache, type annotations, detailed docstrings and ten unittest tests.',
            'Write a detailed 1200-word guide to synchronous and asynchronous database replication, with worked examples.',
            'Write a complete Python module implementing a thread-safe token bucket limiter, comments, examples and ten tests.']
        results['parallel4'] = []
        for round_n in range(2):
            started = time.monotonic()
            def work(i):
                t = time.monotonic()
                body = completion([{'role': 'system', 'content': f'Parallel acceptance {round_n} case {i}. Follow the request.'},
                    {'role': 'user', 'content': prompts[i]}], max_tokens=384, seed=100+i)
                assert body['usage']['completion_tokens'] >= 340
                return {'wall_s': time.monotonic()-t, 'response': body}
            with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
                batch = list(pool.map(work, range(4)))
            seconds = time.monotonic()-started
            tokens = sum(x['response']['usage']['completion_tokens'] for x in batch)
            results['parallel4'].append({'requests': batch, 'wall_s': seconds, 'tokens': tokens, 'total_tok_s': tokens/seconds})
            event(acceptance=label, parallel4_round=round_n, aggregate_tok_s=tokens/seconds)
        results['parallel4_tok_s'] = statistics.median(x['total_tok_s'] for x in results['parallel4'])
        save(label + '-acceptance.json', results)
        return results
    finally:
        try:
            call('/models/unload', {})
        except Exception:
            pass
        p.terminate()
        try:
            p.wait(timeout=30)
        except subprocess.TimeoutExpired:
            p.kill(); p.wait(timeout=20)
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        handle.close()


def main():
    verify_gpu()
    subprocess.run(['sha256sum', '-c', 'SHA256SUMS'], cwd='/opt/maya', check=True, stdout=subprocess.DEVNULL)
    assert LEDGER['versions']['maya_commit'] == 'c3aeeefda94ff1d4ec260a31fb99093417494b83'
    warm, kinds = CDS.requests(BASE)
    save('frozen-inputs.json', {'warm': warm, 'kinds': kinds, 'tool_module_sha256': hashlib.sha256((ROOT/'tools/calibrate_ds4.py').read_bytes()).hexdigest(),
        'sampled_temperature': 1.0, 'top_p': .95, 'answer_cap': CDS.ANSWER,
        'official_adaptive_target': OFFICIAL_KIND_TARGET, 'all_prompts_used': True,
        'prompts_per_kind': {k:len(v) for k,v in kinds.items()}, 'seed_rule':'first32bits(SHA256(rendered_prompt_ids))'})
    checkpoint()
    baseline_http = acceptance('baseline', config('baseline-http'))
    event(official_calibration='DSpark none versus on; original measure() and requests() from tools/calibrate_ds4.py')
    # The official two-sided protocol, using the same profile copies and fixed seeds.
    no_draft = measure('none', config('none', dspark='none'))
    baseline = measure('baseline', config('baseline'))
    native = {'none': no_draft, 'dspark': baseline, 'gain': baseline['tok_s']/no_draft['tok_s']-1,
              'keep': 'dspark' if baseline['tok_s'] > no_draft['tok_s']*1.05 else 'none'}
    save('official-speed-calibration.json', native)
    arms = [('parallel-quant', {'MAYA_DS4_LANE_PAR_QUANT':'1'}), ('draft-cost', {'MAYA_DS4_DRAFT_COST':'1'}),
            ('draft3', {'DS4_DSPARK_MAX':'3'}), ('lfu', {'DS4_STORE_POLICY':'lfu'}), ('cpu-auto', {})]
    for label, env in arms:
        measure(label, config(label, env, auto=label=='cpu-auto'))
    # CPU auto is tested as native auto; any accepted P-core choice is pinned explicitly for production parity.
    cpu_log = Path(LEDGER['variants']['cpu-auto']['config']['log']).read_text(errors='replace')
    if re.search(r'CPU lane: pcores', cpu_log):
        LEDGER['variants']['cpu-auto']['config'] = config('cpu-pcores-confirm', {'MAYA_DS4_CPU_LANE':'pcores'})
    else:
        LEDGER['variants']['cpu-auto']['ineligible'] = 'Automatic selection kept the same core mode; retain explicit 24 threads.'
    qualified = [k for k,v in LEDGER['variants'].items() if k!='baseline' and not v.get('ineligible') and compare(v, baseline)['qualifies']]
    independent = [k for k in qualified if k not in ('none','cpu-auto')]
    if len(independent) > 1:
        merged = {}
        for k in independent:
            for key,value in LEDGER['variants'][k]['config'].get('env',{}).items():
                if key not in ('MAYA_DS4_SLOT_KEEP','MAYA_DS4_SLOT_GB','MAYA_DS4_SLOT_DIR'):merged[key]=value
        combined = measure('combined', config('combined', merged))
        if compare(combined, baseline)['qualifies']:qualified.append('combined')
    best = max(qualified, key=lambda k:LEDGER['variants'][k]['tok_s']) if qualified else 'baseline'
    selected = copy.deepcopy(LEDGER['variants'][best]['config'])
    if best != 'baseline':
        winner2 = measure('confirm-'+best, selected)
        base2 = measure('confirm-baseline', config('confirm-baseline'))
        # Reverse order relative to screening, and require the gain again.
        if not compare(winner2, base2)['qualifies']:
            LEDGER['confirmation_rejected'] = {'candidate':best,'comparison':compare(winner2,base2)}
            best='baseline';selected=config('selected-baseline')
        else:LEDGER['confirmation']={'candidate':best,'comparison':compare(winner2,base2)}
    selected_http = acceptance('selected', selected)
    ratio=selected_http['parallel4_tok_s']/baseline_http['parallel4_tok_s']
    if best != 'baseline' and ratio < .95:
        LEDGER['parallel4_rejected']={'candidate':best,'ratio':ratio};best='baseline';selected=config('selected-baseline')
    LEDGER['decision']={'best':best,'config':selected,'parallel4_ratio':ratio,
                        'requires_wrapper_change':CDS.option(selected['args'],'--dspark')=='none',
                        'elapsed_s':time.monotonic()-START,'code_gate_pending_host_sandbox':True}
    checkpoint()
    event(calibration_complete=LEDGER['decision'])


if __name__ == '__main__':
    try:
        main()
    finally:
        stop_engines()
