# Static local priority on non-sync-start Shared

**Date**: 2026-12-07
**Verdict**: deferred-pending-compiler-integration-and-representative-calibration

## Question

Can bounded dependency/cost metadata priority become the default on Shared while
preserving native early staging, partial block claims, MIX and pending contracts?

## What was tried

The isolated i1-early-partial-20261207 prototype starts from b830d664. It uses
immutable eight-byte hints and a bounded same-ring/domain/mask prefix before
native range CAS. It keeps claimed/staged work and native doorbell/release ownership.
No observer, queue ETA, live peer snapshot or production feature gate was added.

96 CPU integration cases, 100000 selector scenarios, final board range/dep/golden
checks and two native non-sync MIX regressions passed. A cached empty MIX bucket
regression was reproduced red and fixed by restoring native requeue behavior.

## Measurement and limits

The original-hint matrix has six same-card paired cycles, 1500 retained calls and
300 warmups. Tail-only improves some pure C/V graphs but regresses MIX; overlap
without promotion can also improve timing, so native-relative improvements alone
do not identify ordering effects. A manual successor-span bug used a one-wave
C24 tail for a C192 successor. The correction expands offline bounds before
quantization and is tested separately with an original-span control.

The complete bilingual report, raw successes/failures, six-cycle statistics,
corrected-span cohort and short-producer sensitivity are preserved in
/data/qkv-publication/docs/en/experiments/tmr-cluster/i-series/i1-early-partial-results.md
and /data/qkv-publication/official-results/i-series-i1-20261207-card6.
These are local experiment locations, not published remote artifacts.

## Why default adoption is deferred

Protocol compatibility is observed; a universal net gain is not established.
Metadata is handwritten and uses reference-wave approximations for unprofiled
block counts. Communicating MIX is a no-hint regression, not a calibrated policy
result. Coarse quantization, cross-shape priority boundaries and task-level release
limit the value of local ordering. Full compiler DAG/span/parameter identity
integration and multi-condition exact calibration are incomplete. DFX range logging
is for bounded small probes; broader stress needs bounded structured collection.

## When to reopen

First establish real-model contested decision opportunities and trustworthy actual
successor spans/shape keys. Separate encoding precision from uncertainty envelopes,
then test complementary-resource release as an independent ablation. Require
net benefits against both FIFO and no-promotion controls before default adoption;
do not stack an observer/feedback controller merely to compensate for poor hints.
