# Controlled Maya runtime calibration

Run only during an authorized exclusive-GPU calibration window. The production
Deployment is temporarily scaled to zero; its saved manifest is restored even
when a measurement or gate fails. ComfyUI's RX7900XT and CPU Turbo are not changed.

```bash
python3 scripts/maya-calibration/prepare.py
python3 -u scripts/maya-calibration/run.py
```

The diagnostic Pod uses the exact published production image, the original
weights read-only, and a private copy of pack metadata and expert profile.
All native compilation belongs to the existing GitHub Actions image pipeline.
The local Python driver calls Maya's official `tools/calibrate_ds4.py` functions
from that image; it does not compile, download, or replace inference code.

The primary metric is the official equal-kind harmonic sustained decode rate
over chat, code and tool calls, with fixed prompts, sampling seeds, and profile.
Protocol v2 executes the entire finite official prompt bank with a seed derived
from each rendered prompt. The upstream adaptive 384-token loop can advance its
shared seed counter after early EOS, changing later prompts' seeds between arms;
its initial screening evidence is retained separately and is not promoted.
The official DSpark-on/off comparison is followed by isolated tests of parallel
IQ activation quantization, draft-cost scheduling, three draft proposals, LFU
expert storage, and the native automatic CPU-lane choice. A combination is
measured only when at least two isolated changes qualify.

A winner must improve by at least 5%, regress no kind by more than 5%, repeat
its gain with reversed baseline/candidate order, pass API/function/context/code
checks, and avoid more than a 5% regression in two four-request batches.
Generated Python is checked on the controller inside bubblewrap, with no home,
credentials, network or GPU access. A candidate requiring a changed image
entrypoint is reported for a release through GitHub Actions; the baseline is
restored in the meantime.

The host also checks the recorded prompt hashes and seeds against the frozen
bank for every completed variant, including confirmation runs. The independent
LRU evaluator is included as `verify_lru.py`; no previous private report is
needed to repeat its checks. The controller enforces the two-hour timeout even
if the native process stops producing output.

The Pod reserves the same GPU, CPU quota and 54 GiB RAM limit as production.
No additional expert skipping or reduction is introduced: the current
`EXPERTS=5`, context 524288, four slots, and Turbo-off constraint are maintained.
At most eight distinct variants and a two-hour driver window are allowed.

Evidence, exact configs, per-request timings, source hashes and decision are
saved in the directory named by
`~/.local/state/strata-tests/latest-maya-tuning-path`. Persist any promoted
runtime environment in `k8s/maya-dsv41/deployment.yaml` after end-to-end checks.
