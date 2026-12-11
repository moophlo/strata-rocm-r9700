# Maya DeepSeek ROCm image

`.github/workflows/build-push-maya.yml` compiles and publishes Maya on the
repository's existing self-hosted GitHub Actions runner. The existing Strata
workflow and its image aliases are independent.

Inputs are pinned to Maya v1.2.12 / c3aeeefda94ff1d4ec260a31fb99093417494b83,
llama.cpp 3cf03257f219afbe7334045ff7c6a06ac68c627d, the tested ROCm 7.2.1 base
image digest, and the Python versions in `requirements.lock`.
`Dockerfile.maya` compiles `maya-ds4` and its GPU quantization test for gfx1201.
The portable CPU build keeps runtime CPU-kernel dispatch and runs on the i9-14900K.

The workflow builds once, loads the image on its Actions runner, and runs an
offline smoke test without GPU or host model mounts. This checks native version
and hashes, dynamic libraries, Python imports, and the authenticated OpenAI
frontend in mock mode. It then publishes through the same Buildx cache with
provenance and SBOM. The registry check requires the published amd64 image
configuration to match the one tested before publication.
The `maya-dsv41-buildcache` registry cache retains native build layers across
ephemeral ARC runners. Packaging revision metadata is written after native
compilation so a runtime-only change can reuse the pinned engine build.

Docker Hub repository: `moophlo/strata-rocm-r9700`.
Tags: `maya-dsv41`, `maya-dsv41-v1.2.12`, `maya-dsv41-src-<Maya SHA>`, and
`maya-dsv41-build-<packaging SHA>`. Production is pinned by registry digest.

The image includes all executables, the Python frontend, dependencies and GPU
guard. No executable is loaded from a host volume; there is no runtime compilation
or model download step. `/data` and `/source` contain the existing weights and
are mounted read-only. `/state` contains a private copy of pack metadata,
tokenizer, expert profile, session cache, configuration and logs. Learning updates
only Maya's private expert profile. The API key comes from the existing Secret
and is never written into the image or generated configuration.

At startup the guard verifies the allocated R9700 (vendor/device, VRAM and KFD
isolation, plus `EXPECTED_GPU_PCI` when set), then the native quantization suite
must pass before the model is loaded. Kubernetes manifests and cutover notes are
in `k8s/maya-dsv41`.
