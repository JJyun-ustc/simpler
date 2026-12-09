# Copyright (c) PyPTO Contributors.
# This program is free software, you can redistribute it and/or modify it under the terms and conditions of
# CANN Open Software License Agreement Version 2.0 (the "License").
# Please refer to the License for details. You may not use this file except in compliance with the License.
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
# See LICENSE in the root of the software repository for the full text of the License.
# -----------------------------------------------------------------------------------------------------------

"""Summarize the official checkpoint-A invocations without using process wall as device time."""

import json
import re
import statistics
from collections import defaultdict

from run_baseline import ROOT

NAMES = {
    "chip.run",
    "chip.run.runner_run.device_wall",
    "chip.run.runner_run.device_wall.orch",
    "chip.run.runner_run.device_wall.sched",
}


def read_case(name, expected_rounds):
    path = ROOT / name
    assert json.loads((path / "exit.json").read_text())["returncode"] == 0
    assert "[qwen] PASSED" in (path / "console.log").read_text()
    assert json.loads((path / "native/logger.json").read_text()) == dict(flushed=True, dropped=0, pending=0)
    grouped = defaultdict(dict)
    hashes = defaultdict(set)
    for logfile in (path / "native").glob("host.*.log"):
        for line in logfile.read_text().splitlines():
            for func, h in re.findall(r"func_id=(\d+).*?code_fnv1a64=(0x[0-9a-f]+)", line):
                hashes[func].add(h)
            if "[STRACE] v=1 " not in line:
                continue
            kv = dict(re.findall(r"([a-zA-Z_]+)=([^ ]+)", line))
            if kv["name"] not in NAMES:
                continue
            key = (kv["pid"], int(kv["inv"]))
            assert kv["name"] not in grouped[key]
            grouped[key][kv["name"]] = kv
    assert len(hashes) == 37 and all(len(s) == 1 for s in hashes.values())
    rounds = []
    for (pid, inv), g in sorted(grouped.items(), key=lambda x: x[0][1]):
        if "chip.run.runner_run.device_wall" not in g:
            continue
        o = g["chip.run.runner_run.device_wall.orch"]
        s = g["chip.run.runner_run.device_wall.sched"]
        active = (max(int(x["ts"]) + int(x["dur"]) for x in (o, s)) - min(int(x["ts"]) for x in (o, s))) / 1000
        rounds.append(
            dict(
                pid=pid,
                inv=inv,
                device_wall_us=int(g["chip.run.runner_run.device_wall"]["dur"]) / 1000,
                effective_us=active,
                host_wall_us=int(g["chip.run"]["dur"]) / 1000,
                orch_us=int(o["dur"]) / 1000,
                sched_us=int(s["dur"]) / 1000,
            )
        )
    assert len(rounds) == expected_rounds, (name, len(rounds))
    return dict(rounds=rounds, compute_hashes={k: next(iter(v)) for k, v in hashes.items()})


if __name__ == "__main__":
    golden = read_case("baseline/golden", 1)
    timing = read_case("baseline/timing", 20)
    assert golden["compute_hashes"] == timing["compute_hashes"]
    data = dict(
        golden=golden,
        timing=timing,
        descriptive_only=True,
        warmups_for_secondary_summary=2,
        all20_medians={
            k: statistics.median(v[k] for v in timing["rounds"]) for k in timing["rounds"][0] if k.endswith("_us")
        },
        after2_medians={
            k: statistics.median(v[k] for v in timing["rounds"][2:]) for k in timing["rounds"][0] if k.endswith("_us")
        },
    )
    (ROOT / "baseline/summary.json").write_text(json.dumps(data, indent=2))
    print(json.dumps({k: v for k, v in data.items() if k not in ("golden", "timing")}, indent=2))
