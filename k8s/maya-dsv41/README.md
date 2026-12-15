# Maya on the existing DeepSeek endpoint

Maya uses the GitHub Actions image from `moophlo/strata-rocm-r9700`, pinned by
digest after publication. The production checkpoint is AtomicChat DeepSeek V4.1
Flash 1214 Uncensored, revision `4f0023f5b4b80535cbcd73b75e12c07b648fca89`.
Six shards use GSQ-RCO IQ2_XXS. Shard 3 supplies both Engram tables in
IQ4_NL from the IQ2_XS variant of the same revision. DSpark and the vision
projector also come from 1214. The pod mounts the weights read-only and uses
a dedicated production state directory. The 1017 data is retained on the node.

The deployment pins the tested Linux image at
`moophlo/strata-rocm-r9700@sha256:f02cd74e267653d3422bbe96c99d17f6bc6f9cdc6c7bbc19774629bb5db55b6c`.
The native Maya build reads each routed expert into the compact RAM cache using two concurrent direct reads, one per Samsung 980 PRO.
Production selects HIP with `MAYA_DS4_ROUTED_VULKAN=0`.
[GitHub Actions build 49341861490](https://github.com/moophlo/strata-rocm-r9700/actions/runs/49341861490)

The runtime preserves context 524288, four conversation slots, five experts per
token, 24 CPU workers, 32 CPU quota, 54 GiB RAM limit, 44 GB expert RAM store,
DS4_STREAM=1 and an adaptive DSpark window of up to four drafts.
The R9700 resource is product-specific and its expected PCI address is 0000:03:00.0.
ComfyUI uses the RX7900XT and CPU Turbo remains disabled.

The first drive holds the complete expert sidecar. The second holds the aligned
second half of each expert. The pod mounts both read-only. In the 1017 test, the
adaptive draft policy on two drives averaged 42.30 decode tokens/s on
the warm 1,024-token Python task, compared with 39.05 on one drive.
See the node mount units and the instructions for recreating the second file in
[Stable configuration and benchmark](STABLE-CONFIGURATION.md)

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

## Historical rollback of the initial Strata-to-Maya cutover

Scale `maya-dsv41` to zero and wait for its Pod to terminate. Restore the saved
Service selectors and scale `strata-dsv41-trial` to one. The Strata image,
runtime ConfigMap, data and frozen deployment are retained. The local frozen
reference prepared before this migration is
`k8s/frozen/dsv41-gen5-stream-20261211-191558` in the original working checkout.
