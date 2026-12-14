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
DS4_STREAM=1 and an adaptive DSpark window of up to four drafts.
The R9700 resource is product-specific and its expected PCI address is 0000:03:00.0.
ComfyUI uses the RX7900XT and CPU Turbo remains disabled.

The stable HIP deployment sets `MAYA_DS4_DRAFT_VRAM=104,79,51`,
`DS4_DSPARK_MAX=4` and `MAYA_DS4_DRAFT_COST=1`. Its two warm 1,024-token coding
runs averaged 35.47 tokens/s on the isolated benchmark, compared with control averages of 31.23 and
30.61 tokens/s. The four slots were configured with one active request during
this measurement. [Stable configuration](STABLE-CONFIGURATION.md)

The [official CPU calibration](OFFICIAL-CPU-CALIBRATION.md) selected 24 workers
with the preceding three-draft configuration.

The earlier [controlled runtime calibration](CALIBRATION.md) used the old
two-draft reference. Its mixed chat/code/tool score is historical and does not
replace the original 1024-token benchmark. The repeatable driver lives in
[`scripts/maya-calibration`](../../scripts/maya-calibration/README.md).

A separate [RDNA4 calibration](RDNA4-CALIBRATION.md) uses the original 1024-token
decode and 9559-token uncached prefill payloads. Three drafts with cumulative
confidence 0.35 reached 31.4 versus 30.05 decode tokens/s (+4.49%), below the 5%
promotion threshold used for that screening. The [initial three-draft
promotion](DRAFT3-PROMOTION.md) records that rollout and its short checks. The
later matched comparison documented the three-draft baseline.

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
