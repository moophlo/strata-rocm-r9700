"""Validate the device allocated by the AMD product-aware Kubernetes plugin."""
import os
from pathlib import Path
import stat


def verify_gpu():
    renders = sorted(Path('/dev/dri').glob('renderD*'))
    if len(renders) != 1:
        raise RuntimeError(f'Expected one allocated render device, found {renders}')
    render = renders[0]
    for path in (Path('/dev/kfd'), render):
        if not stat.S_ISCHR(path.stat().st_mode):
            raise RuntimeError(f'Not a character device: {path}')
        fd = os.open(path, os.O_RDWR | os.O_CLOEXEC)
        os.close(fd)
    gpu = Path('/sys/class/drm') / render.name / 'device'
    pci = gpu.resolve().name
    vendor, device = (int((gpu / name).read_text(), 16) for name in ('vendor', 'device'))
    vram = int((gpu / 'mem_info_vram_total').read_text())
    expected_pci = os.environ.get('EXPECTED_GPU_PCI', '')
    if (vendor, device) != (0x1002, 0x7551) or (expected_pci and pci != expected_pci):
        raise RuntimeError(f'Wrong GPU: PCI={pci}, vendor={vendor:#x}, device={device:#x}; R9700 required')
    if vram < 29 * 2**30:
        raise RuntimeError(f'Unexpected R9700 VRAM: {vram / 2**30:.2f} GiB')
    visible = []
    for props_file in Path('/sys/class/kfd/kfd/topology/nodes').glob('*/properties'):
        try:
            props = dict(line.split(maxsplit=1) for line in props_file.read_text().splitlines() if line.strip())
            gfx = int(props.get('gfx_target_version', '0'))
            if gfx and int(props.get('simd_count', '0')):
                visible.append((gfx, int(props['drm_render_minor'])))
        except OSError:
            continue  # The device plugin masks unallocated KFD nodes.
    expected = [(120001, int(render.name.removeprefix('renderD')))]
    if visible != expected:
        raise RuntimeError(f'Unexpected visible KFD GPUs: {visible}; expected {expected}')
    if os.environ.get('HIP_VISIBLE_DEVICES', '0') != '0':
        raise RuntimeError('The isolated GPU must use HIP_VISIBLE_DEVICES=0')
    print(f'GPU verified: R9700, PCI {pci}, gfx1201, {vram / 2**30:.2f} GiB, {render.name}', flush=True)
