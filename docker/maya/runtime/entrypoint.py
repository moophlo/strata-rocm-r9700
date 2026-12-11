"""Run the image's Maya engine, using only model data and private state from volumes."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from gpu_guard import verify_gpu

INSTALL = Path('/opt/maya')


def integer(name, default, low, high):
    value = int(os.environ.get(name, str(default)))
    if not low <= value <= high:
        raise ValueError(f'{name} must be between {low} and {high}')
    return value


def prepare_pack(state):
    target = state / 'pack'
    if target.exists():
        return target
    source = Path(os.environ['SOURCE_PACK'])
    temp = Path(tempfile.mkdtemp(prefix='.pack-', dir=state))
    try:
        for name in ('ds4.txt', 'tensors.txt', 'engram.bin', 'expert-profile.bin'):
            shutil.copy2(source / name, temp / name)
        for name in ('pack-source.json', 'lane-times.txt'):
            if (source / name).exists():
                shutil.copy2(source / name, temp / name)
        shutil.copytree(source / 'tokenizer', temp / 'tokenizer')
        temp.rename(target)
    finally:
        if temp.exists():
            shutil.rmtree(temp)
    return target


def main():
    if sys.argv[1:] == ['--metadata']:
        print((INSTALL / 'BUILD.json').read_text())
        return
    if sys.argv[1:]:
        raise RuntimeError('Only --metadata is supported; configure serving through environment variables')
    key = os.environ.get('MAYA_API_KEY') or os.environ.get('API_KEY', '')
    if not key.strip() or key.strip().lower() == 'none':
        raise RuntimeError('A nonempty API_KEY from Secret strata-api/API_KEY is required')
    os.environ['MAYA_API_KEY'] = key
    verify_gpu()
    subprocess.run(['sha256sum', '-c', 'SHA256SUMS'], cwd=INSTALL, check=True)
    state = Path(os.environ.get('STATE_DIR', '/state'))
    state.mkdir(parents=True, exist_ok=True)
    logs = state / 'logs'
    logs.mkdir(exist_ok=True)
    pack = prepare_pack(state)
    exe = str(INSTALL / 'bin/maya-ds4')
    subprocess.run([exe, '--pack', str(pack), '--pack-info'], check=True)
    if os.environ.get('GPU_SELF_TEST', '1') != '0':
        with (logs / 'quantization-parity.log').open('w') as stream:
            test = subprocess.run([str(INSTALL / 'bin/ds4_gguf_test')], stdout=stream,
                                  stderr=subprocess.STDOUT, timeout=600)
        if test.returncode:
            print((logs / 'quantization-parity.log').read_text()[-5000:], flush=True)
            raise RuntimeError(f'GPU quantization checks failed: exit {test.returncode}')
        print('GPU quantization checks passed', flush=True)
    context = integer('CONTEXT', 524288, 1, 1048576)
    parallel = integer('PARALLEL', 4, 1, 8)
    cpu = integer('CPU_THREADS', 24, 1, 256)
    experts = integer('EXPERTS', 5, 1, 6)
    chunk = integer('PREFILL_CHUNK', 32768, 256, 32768)
    reserve = integer('RESERVE_MIB', 900, 0, 32768)
    port = integer('PORT', 8080, 1, 65535)
    conf = float(os.environ.get('DSPARK_CONF', '0.65'))
    cache = float(os.environ.get('SSD_CACHE_GB', '44'))
    if not 0 <= conf <= 1 or not 0 <= cache <= 1024 or chunk % 16:
        raise ValueError('Invalid DSPARK_CONF, SSD_CACHE_GB or PREFILL_CHUNK')
    os.environ.setdefault('DS4_DSPARK_MAX', '2')
    os.environ.setdefault('DS4_STREAM', '1')
    os.environ['MAYA_DS4_SLOT_KEEP'] = '1'
    os.environ['MAYA_DS4_SLOT_GB'] = os.environ.get('SLOT_GB', '2')
    os.environ['MAYA_DS4_SLOT_DIR'] = str(state / 'slots')
    args = ['--pack', str(pack), '--gpus', '0', '--max-context', str(context),
            '--eos', '1', '--vision', os.environ.get('VISION', 'on'), '--reserve-mib', str(reserve),
            '--experts', str(experts), '--cpu-threads', str(cpu), '--prefill-chunk', str(chunk),
            '--dspark', 'on', '--dspark-conf', str(conf), '--ssd-cache', str(cache), '--parallel', str(parallel)]
    if os.environ.get('PROFILE_READONLY', '0') == '1':
        args.append('--profile-readonly')
    config = {'exe': exe, 'args': args, 'cwd': str(INSTALL / 'source'),
              'backend': 'hip', 'gpu': 0, 'tokenizer': str(pack / 'tokenizer'),
              'model_name': 'deepseek-v4.1-flash', 'log': str(logs / 'maya.engine.log'),
              'engine_ready_s': 3600, 'sampling': {}}
    path = state / 'config.json'
    path.write_text(json.dumps(config, indent=2) + '\n')
    print('Image provenance: ' + (INSTALL / 'BUILD.json').read_text().strip(), flush=True)
    os.chdir(INSTALL / 'source')
    os.execv(sys.executable, [sys.executable, '-m', 'serve.server', '--engine', 'maya',
                             '--config', str(path), '--host', '0.0.0.0', '--port', str(port)])


if __name__ == '__main__':
    main()
