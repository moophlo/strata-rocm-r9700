# Maya on the existing DeepSeek endpoint

Maya uses the GitHub Actions image from `moophlo/strata-rocm-r9700`, pinned by
digest after publication. Model: the existing AtomicChat uncensored 1017
GSQ-RCO IQ2_XXS mixed weights, revision 4f1d2f730cff977961db81789e81bfc0d3e6dd2e.
Both weight directories remain read-only and old weights are retained.

Published image: `moophlo/strata-rocm-r9700:maya-dsv41-build-af4d9181ecc8`.
The Deployment pins index digest
`sha256:c6d777f5aee217b2fed186ff7619ca7708f2549423ed316ea852cff983b2e40d`.
[GitHub Actions run 48832561948](https://github.com/moophlo/strata-rocm-r9700/actions/runs/48832561948)
compiled the native engine, passed the offline image tests, published to Docker
Hub, and verified that the published amd64 image configuration matches the
tested image. The registry digest and source labels were also read back
independently before cutover.

The runtime preserves context 524288, four conversation slots, five experts per
token, 24 CPU workers, 32 CPU quota, 54 GiB RAM limit, 44 GB expert RAM store,
DS4_STREAM=1 and DSpark with at most three drafts, per-draft confidence 0.65,
and cumulative confidence 0.35. The R9700
resource is product-specific; its expected PCI address is 0000:03:00.0.
ComfyUI keeps the RX7900XT and CPU Turbo remains disabled.

The **current stable configuration** is three draft proposals with cumulative
confidence 0.35 and per-draft confidence 0.65. The user accepted it after the
[matched ABBA comparison](STABLE-CONFIGURATION.md): warm decode improved by
6.10% directly in the Pod and 6.54% through the public endpoint; four-request
aggregate throughput improved by 1.30%, while uncached prefill changed by -0.12%.
The single-request advantage repeated in both comparison orders. These are
measurements on the specified workloads, not a general performance guarantee.
The subsequent [official CPU calibration](OFFICIAL-CPU-CALIBRATION.md), with
those DSpark settings fixed, retained 24 workers; 18 and 12 did not improve decode.

The earlier [controlled runtime calibration](CALIBRATION.md) used the old
two-draft reference. Its mixed chat/code/tool score is historical and does not
replace the original 1024-token benchmark. The repeatable driver lives in
[`scripts/maya-calibration`](../../scripts/maya-calibration/README.md).

A separate [RDNA4 calibration](RDNA4-CALIBRATION.md) uses the original 1024-token
decode and 9559-token uncached prefill payloads. Three drafts with cumulative
confidence 0.35 reached 31.4 versus 30.05 decode tokens/s (+4.49%), below the 5%
promotion threshold used for that screening. The [initial three-draft
promotion](DRAFT3-PROMOTION.md) records that rollout and its short checks. The
later matched comparison resolved the inconsistent comparison conditions and
supports the stable choice above. No image rebuild or additional restart is
needed to adopt the already active settings.

`maya-dsv41` is the new Deployment and its private Service. Two legacy Services
keep their existing names and ports: `strata-orca-trial`, used by the
llm.mufloland.it Ingress, and `strata-dsv41-trial`, used by the local dashboard.
Their selectors point to Maya once the new backend has been verified. The API
model name remains `deepseek-v4.1-flash` and LiteLLM's public alias stays `coding`.
Credentials keep using `vllm/strata-api`, field `API_KEY`.

## First cutover

Do not switch the legacy Service selectors until Maya is Ready and its direct
API has passed validation. One R9700 is available, so Strata and Maya cannot
hold their full models simultaneously.

1. Verify the GitHub Actions run succeeded, Docker Hub digest was checked, and
   deployment.yaml contains that exact image digest.
2. Save the live Strata Deployment and both legacy Services for rollback.
3. Prepare Maya at zero replicas plus its private Service, then scale Strata
   down and wait until its Pod has actually terminated.
4. Start Maya, wait for the GPU guard, quantization checks and readiness, then
   verify model metadata, inference, and tool calling through its private API.
5. Apply legacy-services.yaml and verify llm.mufloland.it, LiteLLM coding, and
   the local authenticated dashboard. Leave the old Strata Deployment at zero.

After the initial cutover, `kubectl apply -k k8s/maya-dsv41` maintains the Maya
configuration. Its image contains all code; only weights and mutable state
come from host paths.

## Rollback

Scale `maya-dsv41` to zero and wait for its Pod to terminate. Restore the saved
Service selectors and scale `strata-dsv41-trial` to one. The Strata image,
runtime ConfigMap, data and frozen deployment are retained. The local frozen
reference prepared before this migration is
`k8s/frozen/dsv41-gen5-stream-20261211-191558` in the original working checkout.
