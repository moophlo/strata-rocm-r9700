#!/bin/bash
set -euo pipefail
export PATH=/opt/rocm/bin:/opt/rocm/llvm/bin:$PATH
[[ "$MAYA_COMMIT" =~ ^[0-9a-f]{40}$ ]]
[[ "$LLAMA_COMMIT" =~ ^[0-9a-f]{40}$ ]]
[[ "$PACKAGING_COMMIT" =~ ^[0-9a-f]{40}$ ]]
[[ "$BUILD_JOBS" =~ ^[1-8]$ ]]
cmake -S /work/src -B /work/build -G Ninja \
  -DCMAKE_BUILD_TYPE=Release \
  -DMAYA_ENABLE_HIP=ON -DMAYA_ENABLE_CUDA=OFF \
  -DMAYA_NATIVE_EXPERTS=ON -DMAYA_PREFILL_MMQ=ON \
  -DMAYA_BUILD_TESTS=ON -DMAYA_PORTABLE=ON \
  -DCMAKE_HIP_ARCHITECTURES=gfx1201 \
  -DCMAKE_HIP_COMPILER=/opt/rocm/llvm/bin/clang++ \
  -DCMAKE_HIP_COMPILER_ROCM_ROOT=/opt/rocm \
  -DCMAKE_PREFIX_PATH=/opt/rocm -DMAYA_GGML_DIR=/work/llama \
  -DMAYA_BUILD_ID="$MAYA_COMMIT"
cmake --build /work/build --target maya-ds4 ds4_gguf_test -j "$BUILD_JOBS"
mkdir -p /opt/maya/bin /opt/maya/source/third_party/llama.cpp
install -m 755 /work/build/maya-ds4 /opt/maya/bin/maya-ds4
install -m 755 /work/build/ds4_gguf_test /opt/maya/bin/ds4_gguf_test
cp -a /work/src/. /opt/maya/source/
cp -a /work/llama/gguf-py /opt/maya/source/third_party/llama.cpp/
cp /work/build/CMakeCache.txt /opt/maya/CMakeCache.txt
PYTHONPATH=/opt/maya/python-deps python3 -m pip freeze --path /opt/maya/python-deps > /opt/maya/pip-freeze.txt
python3 - <<'PY'
import json, os
from pathlib import Path
data = {k.lower(): os.environ[k] for k in ('MAYA_COMMIT', 'MAYA_VERSION', 'LLAMA_COMMIT', 'PACKAGING_COMMIT')}
data.update(version=data['maya_version'], backend='hip', hip_arch='gfx1201', portable_cpu=True)
text = json.dumps(data, indent=2) + '\n'
Path('/opt/maya/BUILD.json').write_text(text)
Path('/opt/maya/bin/BUILD.json').write_text(text)
PY
/opt/maya/bin/maya-ds4 --version
