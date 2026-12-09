# Copyright (c) PyPTO Contributors.
# This program is free software, you can redistribute it and/or modify it under the terms and conditions of
# CANN Open Software License Agreement Version 2.0 (the "License").
# Please refer to the License for details. You may not use this file except in compliance with the License.
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
# See LICENSE in the root of the software repository for the full text of the License.
# -----------------------------------------------------------------------------------------------------------

"""Validate isolated captures and summarize empirical (not hard-bound) costs.

Dep-gen omits scalar arguments. The tensor-signature groups below are exploratory
and must not be exported as a frozen compiler cost model without resolving that
missing key information. No diagnostic record is fed into the live scheduler.
"""

import hashlib
import json
import statistics
from collections import defaultdict

from analyze_baseline import read_case
from run_baseline import ROOT


def percentile(values, fraction):
    ordered = sorted(values)
    position = (len(ordered) - 1) * fraction
    lo, hi = int(position), min(int(position) + 1, len(ordered) - 1)
    return ordered[lo] + (ordered[hi] - ordered[lo]) * (position - lo)


def interval(sessions):
    return {
        "L_us": min(percentile(values, 0.1) for values in sessions),
        "M_us": statistics.median(value for values in sessions for value in values),
        "U_us": max(percentile(values, 0.9) for values in sessions),
        "session_medians_us": [statistics.median(values) for values in sessions],
        "samples_per_session": [len(values) for values in sessions],
    }


def main():
    dep = json.loads(next((ROOT / "diagnostic/native/capture").rglob("deps.json")).read_text())
    tasks = {int(task["task_id"]): task for task in dep["tasks"]}
    compute = {tid: task for tid, task in tasks.items() if any(k >= 0 for k in task["kernel_ids"])}
    groups = {}
    group_by_id = {}
    for tid, task in compute.items():
        signature = {
            "kernel_ids": task["kernel_ids"],
            "block_num": task["block_num"],
            "tensors": [
                {k: arg[k] for k in ("idx", "type", "dtype", "shape", "strides")}
                for arg in task["args"]
                if "tensor_id" in arg
            ],
        }
        key = hashlib.sha256(json.dumps(signature, sort_keys=True).encode()).hexdigest()
        groups.setdefault(key, {"signature": signature, "task_count": 0})["task_count"] += 1
        group_by_id[tid] = key
    span_sessions, block_sessions, summaries = [], [], []
    native_hashes = json.loads((ROOT / "baseline/summary.json").read_text())["timing"]["compute_hashes"]
    for session in range(1, 4):
        name = f"calibration/session-{session}"
        timing = read_case(name, 1)
        assert timing["compute_hashes"] == native_hashes
        capture = json.loads(next((ROOT / name / "capture").rglob("chip_swimlane_records.json")).read_text())
        assert capture["chip_swimlane_level"] == 1
        frequency = capture["metadata"]["clock_freq_hz"]
        assert frequency == 50_000_000
        rows = capture["aicore_tasks"]
        by_task, by_core = defaultdict(list), defaultdict(list)
        assert len({row[6] for row in rows}) == 1
        for row in rows:
            assert len(row) == 7 and 0 < row[3] <= row[4]
            by_task[row[1]].append(row)
            by_core[row[0]].append(row)
        assert set(by_task) == set(compute), (session, len(by_task), len(compute))
        spans, blocks = defaultdict(list), defaultdict(list)
        for tid, records in by_task.items():
            task = compute[tid]
            lanes = sum(k >= 0 for k in task["kernel_ids"])
            assert len(records) == task["block_num"] * lanes
            key = group_by_id[tid]
            spans[key].append((max(row[4] for row in records) - min(row[3] for row in records)) * 1e6 / frequency)
            # Level 1 does not expose a joint block identity for MIX. Never pair
            # arbitrary C/V records to fabricate a cooperative block duration.
            if lanes == 1:
                blocks[key].extend((row[4] - row[3]) * 1e6 / frequency for row in records)
        for records in by_core.values():
            records.sort(key=lambda row: row[3])
            assert all(a[4] <= b[3] for a, b in zip(records, records[1:]))
        span_sessions.append(spans)
        block_sessions.append(blocks)
        summaries.append(
            {
                "session": session,
                "compute_tasks": len(by_task),
                "components": len(rows),
                "hashes_match_native": True,
                "component_counts_match": True,
                "percore_nonoverlap": True,
                "diagnostic_timing": timing["rounds"][0],
            }
        )
    for key, group in groups.items():
        group["joint_span"] = interval([session[key] for session in span_sessions])
        if all(key in session for session in block_sessions):
            group["block"] = interval([session[key] for session in block_sessions])
        else:
            group["block"] = None
    weighted_zero_lower = sum(
        group["task_count"]
        for group in groups.values()
        if group["block"] is not None and group["block"]["L_us"] < 20.48
    )
    out = {
        "sessions": summaries,
        "quantum_start_us": 20.48,
        "provisional_tensor_signature_groups": len(groups),
        "groups": groups,
        "block_lower_quantizes_to_zero_tasks": weighted_zero_lower,
        "block_lower_quantizes_to_zero_task_fraction": weighted_zero_lower / len(compute),
        "cost_model_frozen": False,
        "limitations": [
            "Dep-gen does not serialize scalar values; tensor-signature groups may merge scalar variants",
            "seq_lens tensor contents need a workload guard; [16] is not proof of seq=3500",
            "MIX joint block identities unavailable at level 1; only whole joint task spans are reported",
            "P10/P90 intervals are empirical, not hard worst-case bounds",
            "Diagnostic device wall is excluded from performance comparisons",
        ],
    }
    (ROOT / "calibration/empirical-summary.json").write_text(json.dumps(out, indent=2))
    (ROOT / "calibration/task-signature-map.json").write_text(json.dumps(group_by_id, indent=2))
    print(json.dumps({k: v for k, v in out.items() if k != "groups"}, indent=2))


if __name__ == "__main__":
    main()
