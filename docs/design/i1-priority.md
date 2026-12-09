# Metadata priority for ready and early staging

The experimental a2a3 TMR baseline is b830d664, with ordinary launches using
require_sync_start=false. Early dispatch stays enabled wherever its existing
allow_early_resolve contract opts in. Partially claimed work stays eligible.

Each task carries a small immutable planning hint: downstream critical-tail
range, per-block occupied-window range, a predecessor-delay category and a
comparison domain. Hints use a common offline-selected quantum within a domain.
Unknown hints retain FIFO. The hint describes controllable unclaimed work, not
an exact completion-time prediction; already-running blocks cannot be preempted.

Ready and early queues use the same bounded prefix promotion immediately before
the existing atomic range claim. Rank uses downstream tail plus the estimated
waves of remaining unclaimed blocks. After a partial claim, remaining work is
recomputed on the next pop. Other schedulers may race that estimate; the original
CAS remains authoritative and a failed/zero claim does not dispatch anything.

Early candidates must still match their captured TaskId and remain STAGING.
Promotion also requires a known predecessor-delay bound no greater than every
crossed candidate's bound. This avoids favoring a long-tail consumer while its
producer is expected to take longer. These are planning categories, not observed
remaining times. Release may race selection: the existing recheck, staged mask,
producer doorbell ownership and ready-queue handoff remain unchanged.

The selector moves complete captured entries and their parallel TaskId snapshots
together. It never migrates an already claimed/staged block, changes MIX masks,
reassigns pending slots or changes sync-start admission. The native ready-before-
early precedence, idle/pending legality and MIX resource reservations remain.

A concrete public hint member is initialized on every payload reuse. Layout
assertions must preserve the 40-byte descriptor, 64-byte slot state and existing
payload offsets/size; no raw writes to unnamed padding. Calibration initially
emits hints in handwritten orchestration from a generated artifact; this does
not claim completed compiler-pass integration.

Validation separates hint-disabled, overlapping-range/no-promotion and active
hints in the same runtime build, plus native Shared in its untouched worktree.
DFX records promotions and native range claims only when detailed capture is
requested; ordinary timing uses no device diagnostics. Compute-entry hashes,
full poisoned-output goldens, component counts, dependency order and actual
early staging are checked on the current physical card. Old-card timing is not
pooled. No new environment or macro behavior gate is introduced.

The rank uses a fixed topology reference (24 C / 48 V on the current card),
separate from actual local capacity used for admission. Tail-only is a declared
ablation: it sets the local-block priority contribution to zero, without changing
compute, launch, or dependency data. These planning ranges are empirical envelopes,
not confidence intervals or a proof that a changed order improves makespan.

For MIX, candidate capacity counts whole clusters legal for the exact lane mask,
not clusters with merely any free component. The first such bucket is reused by
the native claim loop; an empty bucket must requeue the captured task exactly as
the uncached native path does. A development regression omitted this requeue and
caused S3 ready-but-all-idle. Native Shared passed the same graph, the defective
build failed in isolation, and 24 parameterized CPU cases reproduced token loss.
The fix shares the empty-bucket check across cached and recomputed branches;
all 72 MIX admission cases then passed. Failed board evidence is retained.

This experiment calibrates nine primitive parameter entries in three independent
sessions. It deliberately uses a reference-parallelism approximation for other
block counts to evaluate adaptation; this relaxes the earlier exact-shape-only
proposal and is not production admission for arbitrary shapes. Communicating MIX
is tested as a no-hint protocol regression, not calibrated priority scheduling.
There is no completed compiler metadata pass, live observer, or feedback control.

The original example hint artifact is retained as the frozen primary control.
The corrected experimental hint producer is preserved separately under
/data/i-series/examples/i1_span_fixed, with its own source/model fingerprints.
It expands the actual successor block count in offline real units before
quantization; for bridge C192, the tail becomes [20,22]q rather than [2,3]q.
The original artifact is not recommended for wide-successor prediction. Runtime
protocol code and compute entries are identical in both cohorts. See the bilingual
publication report for six-session correction results and explicit remaining limits.
