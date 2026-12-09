# i5: Qwen3-14B decode profile-tail experiment

[Simplified Chinese](README.zh-CN.md)

The profile-tail selector activated, but this version produced no benefit
against native Shared on physical card 5 (Ascend 910B2).

| Arm | Device wall median (ms) | Effective median (ms) |
| --- | ---: | ---: |
| native Shared | 35.5128 | 35.1009 |
| hint-off | 35.6792 | 35.2696 |
| hint-on | 35.8203 | 35.4252 |

Three paired cycles used alternating native/off/on, on/off/native, and
native/off/on orders. Each arm/cycle ran in a separate process with 20
rounds: two warmups and all 18 subsequent measurements (54 per arm).
The paired median hint-on minus native difference was **+0.2772 ms
(+0.780%)**; hint-on minus hint-off was **+0.1456 ms (+0.408%)**.
No samples were selected by speed and no model tuning followed these results.

All three full goldens passed. All 37 compute hashes matched, and the
serialized compute kernel artifacts were byte-identical across native and
hint-capable SDKs. The 8-byte ABI assertion, 100,000 selector safety trials,
and 96 related C++ regression cases passed.

## Model and activation

This is an empirical profile-tail experiment, not an own-service fallback
or a certified compiler proof. Service is the minimum whole-task execution
span across three existing level-1 sessions. Actual wait edges from the
associated dep-gen graph determine reverse longest-path tails. Ready queue
waiting is not service; level-1 has no per-task ready timestamps.
The 2 us tick bounds quantization around model point estimates, not
worst-case execution time. Domain is 1; own-service bands are zero.

All 10,604 compute submissions map exactly by sequence, TaskId, kernel tuple,
and block count across 36 static submit sites. Ready-path promotion is
allowed; predecessor_delay=255 disables early promotion. Sync-start is
skipped. Unknown prefix upper bounds remain walls, the strict gap is more
than one tick, and the ordinal distance is at most 32. Existing full-mask
MIX cluster placement, staged/claimed blocks, and authoritative CAS claims
retain their protocols.

There were 51 promotions across 49 tasks. All 51 matched the next claim on
the same scheduler thread; 20 acquired the first block. Hints were observed
on all 10,564 eligible tasks with zero fallback. The remaining 40 sync-start
attention tasks used the unchanged drain path. Recorded ranges tiled all
observed blocks; dependency/retention edges matched, component counts were
complete, core execution spans did not overlap, and scheduler records had
zero drops.

## Evidence and reproduction

- `summary.json`: every round, process wall times, cycle medians and paired differences.
- `profile.json.gz`: source hashes, actual graph statistics and all profile rows.
- `fingerprints.json`: native b830d664 provenance, toolchain, measured sources,
  runtime and compute artifact hashes.
- `evidence.tar.gz`: original report, exact measured source patch, scripts,
  commands, native logs, level-3/dep-gen capture, activation records and checks.
- `publication.json`: archive digest, version label and publication-only changes.

Reassemble and extract the evidence in a fresh directory:

```bash
cat evidence.tar.gz.part* > evidence.tar.gz
tar -xzf evidence.tar.gz
```

The parts stay below the repository's 750 KiB file-size limit. `run_case.py` invokes the
existing Qwen driver with an explicit orchestration source; `measure.py`
runs the paired cycles; `analyze_run.py` checks mapping and activation;
`summarize.py` reconstructs the original report. The archived scripts retain
the original absolute workspace paths and must have those paths updated
for another checkout. `make_profile.py` additionally needs the recorded
legacy calibration inputs. The checked-in generated hint table can be used
without rebuilding that profile. Build commands are in `build/commands.json`
inside the archive. Never replay into the immutable original results directory.

Every hardware invocation passed onboard-arch-precheck. task-submit was
unavailable, so all work ran serially unlocked; cross-container exclusion
was not guaranteed. CANN startup sometimes took about 125 seconds. This
startup, compilation and fixture upload are recorded as process wall time,
not device wall. This is a fixed batch16/seq3500/40-layer/seed1234 result;
three cycles do not establish a long-run statistical effect.

The original local evidence directory remains
`/data/i-series/results/i2-qwen-fast-20261209-card5`.
The publication label **i5** is an experiment version, not a new runtime
variant. Publication adds headers, formatting and this evidence packaging;
the exact measured source is retained in the archive.
