# Copyright (c) PyPTO Contributors.
# This program is free software, you can redistribute it and/or modify it under the terms and conditions of
# CANN Open Software License Agreement Version 2.0 (the "License").
# Please refer to the License for details. You may not use this file except in compliance with the License.
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
# See LICENSE in the root of the software repository for the full text of the License.
# -----------------------------------------------------------------------------------------------------------

"""Offline observed-graph sensitivity, explicitly not a compiler proof or pop trace."""

import json
import math
from collections import Counter, defaultdict, deque

from run_baseline import ROOT


def observed_graph(dep, tasks):
    """Return an indexed DAG; source order and encoded TaskId order are not edges."""
    successors, predecessors = defaultdict(set), defaultdict(set)
    for edge in dep["edges"]:
        if "wait" not in edge["flags"]:
            continue
        pred, succ = int(edge["pred"]), int(edge["succ"])
        successors[pred].add(succ)
        predecessors[succ].add(pred)
    nodes = set(tasks) | set(successors) | set(predecessors)
    degree = {tid: len(predecessors[tid]) for tid in nodes}
    queue = deque(tid for tid in nodes if not degree[tid])
    order = []
    while queue:
        tid = queue.popleft()
        order.append(tid)
        for succ in successors[tid]:
            degree[succ] -= 1
            if not degree[succ]:
                queue.append(succ)
    assert len(order) == len(nodes), "observed WAIT graph must be acyclic"
    return successors, predecessors, nodes, order


def main():
    dep = json.loads(next((ROOT / "diagnostic/native/capture").rglob("deps.json")).read_text())
    empirical = json.loads((ROOT / "calibration/empirical-summary.json").read_text())
    groups = empirical["groups"]
    mapping = json.loads((ROOT / "calibration/task-signature-map.json").read_text())
    tasks = {int(task["task_id"]): task for task in dep["tasks"]}
    successors, predecessors, nodes, order = observed_graph(dep, tasks)
    rank, tail = {}, {}
    for tid in reversed(order):
        tail[tid] = tuple(max((rank[succ][i] for succ in successors[tid]), default=0) for i in (0, 1))
        cost = groups[mapping[str(tid)]]["joint_span"] if str(tid) in mapping else None
        own = (cost["L_us"], cost["U_us"]) if cost else (0, 0)
        rank[tid] = tuple(tail[tid][i] + own[i] for i in (0, 1))
    compute = {tid: task for tid, task in tasks.items() if str(tid) in mapping}
    unknown_auto_ancestors = set(tid for tid, task in compute.items() if task["scope"] == "auto")
    queue = deque(unknown_auto_ancestors)
    while queue:
        for pred in predecessors[queue.popleft()]:
            if pred not in unknown_auto_ancestors:
                unknown_auto_ancestors.add(pred)
                queue.append(pred)
    analyses = []
    # These two resolutions are sensitivity points, not speed-tuned settings.
    for quantum in (20.48, 0.64):
        eligible, by_shape = {}, defaultdict(list)
        for tid, task in compute.items():
            group = groups[mapping[str(tid)]]
            if group["block"] is None:
                continue  # The only joint MIX is sync-start attention.
            block = group["block"]
            hint = (
                math.floor(tail[tid][0] / quantum),
                math.ceil(tail[tid][1] / quantum),
                math.floor(block["L_us"] / quantum),
                math.ceil(block["U_us"] / quantum),
            )
            if hint[1] > 65535 or hint[3] > 255:
                continue
            eligible[tid] = hint
            mask = tuple(kernel >= 0 for kernel in task["kernel_ids"])
            by_shape[(tid >> 32, mask)].append(tid)
        pairs, tail_separated, full_separated = 0, 0, 0
        tasks_with_possible_promotion = set()
        for (_, mask), tids in by_shape.items():
            tids.sort(key=lambda tid: tid & 0xFFFFFFFF)
            parallelism = 24 if mask[0] else 48
            for i, head in enumerate(tids):
                for candidate in tids[i + 1 : i + 33]:
                    if (candidate & 0xFFFFFFFF) - (head & 0xFFFFFFFF) > 32:
                        break
                    pairs += 1
                    h, c = eligible[head], eligible[candidate]
                    tail_ok = c[0] > h[1] + 1
                    # Most optimistic partial-claim state: head has one block,
                    # candidate still has all B. This does not assert co-readiness,
                    # resource competition, early eligibility or batch membership.
                    candidate_waves = math.ceil(compute[candidate]["block_num"] / parallelism)
                    full_ok = c[0] + candidate_waves * c[2] > h[1] + h[3] + 1
                    tail_separated += tail_ok
                    full_separated += full_ok
                    if full_ok:
                        tasks_with_possible_promotion.add(candidate)
        analyses.append(
            {
                "quantum_us": quantum,
                "encodable_tasks": len(eligible),
                "same_ring_mask_forward_pairs_W32": pairs,
                "tail_only_separated_pairs": tail_separated,
                "optimistic_full_separated_pairs": full_separated,
                "tasks_with_any_optimistic_full_separation": len(tasks_with_possible_promotion),
                "optimistic_full_pair_fraction": full_separated / pairs if pairs else 0,
            }
        )
    out = {
        "observed_wait_graph_nodes": len(nodes),
        "edge_only_auxiliary_ids_without_task_records": len(nodes - set(tasks)),
        "compute_tasks": len(compute),
        "edge_sources": dict(Counter(edge["source"] for edge in dep["edges"])),
        "manual_compute_tasks": sum(task["scope"] == "manual" for task in compute.values()),
        "auto_compute_tasks": sum(task["scope"] == "auto" for task in compute.values()),
        "compute_tasks_with_auto_compute_in_inclusive_downstream": sum(
            tid in unknown_auto_ancestors for tid in compute
        ),
        "sensitivity": analyses,
        "actual_pop_coverage": None,
        "limitations": [
            "Observed dep-gen graph is not a static compiler proof",
            "Missing auxiliary-node service and edge latency are zero only in this offline optimistic sensitivity",
            "Scalar variants not yet distinguished in provisional cost groups",
            "Pairs need not coexist, compete, or be independent; counts are not actual pop opportunities",
            "Only full measured graph used; never inject these diagnostic-derived ranks into scheduling",
        ],
    }
    (ROOT / "calibration/observed-rank-sensitivity.json").write_text(json.dumps(out, indent=2))
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
