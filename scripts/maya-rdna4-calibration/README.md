# Maya RDNA4 calibration with the original benchmark

Use only during an authorized exclusive-R9700 window. The production API is
unavailable while its replica is at zero. The controller always removes the
standalone diagnostic Pod and restores the saved Deployment, or a confirmed
candidate that passes the gates. ComfyUI's RX7900XT and CPU Turbo are unchanged.

```bash
python3 scripts/maya-rdna4-calibration/prepare.py
python3 -u scripts/maya-rdna4-calibration/run.py
```

This driver reuses the already published Maya 1.2.12 image. It compiles nothing.
The original weights stay read-only; each arm starts with a fresh private copy
of the same metadata/profile/lane timings. Profile saves and disk session saves
are disabled for the diagnostic runs. API keys stay in memory.

## Fixed measurements

The two original request fixtures are unchanged from the Strata/Maya comparison:

- Decode: temperature 0, thinking disabled, exactly 1024 output tokens, one
  request at a time. An initial pass is recorded; the primary decode result is
  the median native `predicted_per_second` of two warm repeats (71 KV tokens reused).
- Prefill: the original 9559-token context request, no KV reuse, correct exact
  `NEBULA-7429-ORO` retrieval. Primary prefill is native `prompt_per_second`.
- A separate fixed long-register + 30-unit-test coding task capped at 1024 tokens
  records total time and decode. It evaluates the cache-settle tradeoff after a long prompt; it does
  not replace either original metric.

No aggregate score is presented as token/s. A setting qualifies with at least
5% improvement in decode, prefill, or long-request throughput (the reciprocal
of its total time). The normalized performance ratios must stay above 0.95
for all objectives and for the reciprocal of the original context request's
time to first token. Ranking among eligible settings
uses the largest individual objective improvement. Results are reported separately.

The initial screening arms are baseline, `DS4_INDEX_TC_GFX12=1`,
`MAYA_DS4_PREFILL_FUSED=1`, `MAYA_DS4_DSPARK_CUM=0.35`, cache settling for
100 and 200 ms, and cumulative 0.35 with `DS4_DSPARK_MAX=3`.
At most one compatible combination of separately qualifying settings follows.
Maximum eight distinct settings and two hours of driver time.

A candidate must pass a repeat against a new baseline, in reversed order, then
pass independent function-call/result, long-background complete LRU code,
context retrieval and two four-request batches. Its four-request aggregate
throughput must remain within 5% of the baseline. LRU code is executed only in
a host bubblewrap sandbox with no home, network or GPU and with resource limits;
`verify_lru.py` supplies independent contract/oracle checks. Fused INT8 changes
numerical results: these gates check task behavior, not general model accuracy.

The controller verifies all saved request hashes/token counts before promotion.
Native failures, partial responses and timeouts remain in the ledger. A failed
confirmation or quality gate leaves the original baseline in production.
The exact manifest, configs, fixtures, raw timings, outputs, sampled metrics,
logs and decision live under the report path recorded in
`~/.local/state/strata-tests/latest-maya-rdna4-tuning-path`.

Keep context 524288, parallel 4, five experts, CPU workers 24, CPU quota 32,
54 GiB RAM limit, 44 GB expert RAM store, STREAM=1 and CPU Turbo off. Promotion
changes only the whitelisted runtime flags, encoded in the deployment source
once end-to-end checks pass. Native/image changes must use GitHub Actions and
Docker Hub, as in the existing release process.

## Explicit promotion below the screening threshold

The user accepted the measured 4.49% gain for cumulative 0.35 with three drafts.
`promote.py --report <prepared-report>` applies only those two named environment
variables and restores `deployment-before.json` if code, tools, API or the C4
regression check fails. The prepared report contains the clean live backup,
`candidate-deployment.json`, and `promotion-plan.json` naming the prior C4
baseline. It reuses this driver's exact acceptance cases and included API helper.
See [the promotion record](../../k8s/maya-dsv41/DRAFT3-PROMOTION.md) for the accepted
tradeoff, measurements and rollback. It is an explicit user choice, not a change
to the original calibration's promotion rule.
