# Copyright (c) PyPTO Contributors.
# This program is free software, you can redistribute it and/or modify it under the terms and conditions of
# CANN Open Software License Agreement Version 2.0 (the "License").
# Please refer to the License for details. You may not use this file except in compliance with the License.
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
# See LICENSE in the root of the software repository for the full text of the License.
# -----------------------------------------------------------------------------------------------------------

"""Run checkpoint A serially, with one fresh process per official Qwen case."""

import json
import os
import shutil
import subprocess
import time
from pathlib import Path

RUNTIME = Path(__file__).resolve().parents[2]
ROOT = Path("/data/i-series/results/i1-auto-qwen-20261207-card6")
DRIVER = RUNTIME / "examples/a2a3/tensormap_and_ringbuffer/qwen3_14b_decode/main.py"
WRAPPER = """import os,sys,runpy,json,multiprocessing
from pathlib import Path
os.sched_setaffinity(0,sorted(os.sched_getaffinity(0))[:2])
multiprocessing.cpu_count=lambda:2
import torch
torch.set_num_threads(2)
logdir=Path(sys.argv.pop(1))
import _task_interface as native
assert native._set_host_log_directory(str(logdir))==str(logdir)
import simpler,simpler_setup
from simpler_setup.environment import PROJECT_ROOT
from simpler_setup.scene_test import _outputs_dir
output=_outputs_dir()
before=set(output.iterdir()) if output.exists() else set()
try:
    runpy.run_path(sys.argv.pop(1),run_name='__main__')
finally:
    logs={'flushed':native._flush_host_log(5000),'dropped':native._host_log_dropped_records(),'pending':native._host_log_pending_records()}
    (logdir/'logger.json').write_text(json.dumps(logs))
    loaded = {
        'simpler': simpler.__file__, 'simpler_setup': simpler_setup.__file__,
        'project_root': str(PROJECT_ROOT),
        'new_output_dirs': [str(p) for p in set(output.iterdir())-before] if output.exists() else []
    }
    (logdir/'loaded.json').write_text(json.dumps(loaded,indent=2))
"""


def run(
    name, flags, *, device=True, python=None, driver=DRIVER, stage="fresh b830d664 native baseline; no hint ABI applied"
):
    python = Path(python) if python else RUNTIME / ".venv/bin/python"
    dest = ROOT / name
    if (dest / "exit.json").exists():
        assert json.loads((dest / "exit.json").read_text())["returncode"] == 0, dest
        return
    dest.mkdir(parents=True, exist_ok=True)
    for folder in ("native", "ascend", "tmp"):
        (dest / folder).mkdir(exist_ok=True)
    env = os.environ.copy()
    env.pop("PYTHONPATH", None)
    env.update(
        PYTHONDONTWRITEBYTECODE="1",
        ASCEND_AICPU_PATH="/data/i-series/sdk/aicpu-910b",
        ASCEND_PROCESS_LOG_PATH=str(dest / "ascend"),
        OMP_NUM_THREADS="2",
        OPENBLAS_NUM_THREADS="2",
        MKL_NUM_THREADS="2",
        CMAKE_BUILD_PARALLEL_LEVEL="2",
        MAX_JOBS="2",
        TMPDIR=str(dest / "tmp"),
    )
    status = subprocess.run(["npu-smi", "info"], capture_output=True, text=True, check=True)
    (dest / "board-before.txt").write_text(status.stdout)
    if device:
        assert "No running processes found" in status.stdout, "visible NPU is occupied"
        with (dest / "arch-precheck.log").open("w") as f:
            subprocess.run(
                [str(RUNTIME / ".claude/skills/onboard-arch-precheck/check.sh"), "a2a3"],
                env=env,
                stdout=f,
                stderr=subprocess.STDOUT,
                check=True,
            )
        board = subprocess.run(
            ["npu-smi", "info", "-t", "board", "-i", "6", "-c", "0"], capture_output=True, text=True, check=True
        )
        assert "910B2" in board.stdout
        (dest / "board-detail.txt").write_text(board.stdout)
    command = (
        [str(python), "-c", WRAPPER, str(dest / "native"), str(driver), "-p", "a2a3", "-d", "0", "--log-level", "info"]
        + (["--compile-workers", "2"] if driver == DRIVER else [])
        + flags
    )
    (dest / "command.json").write_text(
        json.dumps(
            dict(
                argv=command,
                unlocked=True,
                task_submit_available=False,
                physical_card=6,
                logical_device=0,
                visible_process_state=status.stdout,
                cpu_budget=2,
                runtime_stage=stage,
            ),
            indent=2,
        )
    )
    start = time.monotonic()
    with (dest / "console.log").open("w") as f:
        try:
            result = subprocess.run(
                command, cwd=dest, env=env, stdout=f, stderr=subprocess.STDOUT, timeout=1200, check=False
            )
            rc = result.returncode
        except subprocess.TimeoutExpired:
            rc = 124
    (dest / "exit.json").write_text(json.dumps(dict(returncode=rc, elapsed_host_s=time.monotonic() - start), indent=2))
    info = dest / "native/loaded.json"
    if info.exists():
        loaded = json.loads(info.read_text())
        assert str(python.parent.parent) in loaded["simpler_setup"], loaded
        for directory in loaded["new_output_dirs"]:
            p = Path(directory)
            if p.is_dir():
                shutil.copytree(p, dest / "capture" / p.name)
    print(name, "exit", rc, "host seconds", round(time.monotonic() - start, 2), flush=True)
    assert rc == 0, dest


if __name__ == "__main__":
    run("compile/qwen-native-deps-fixed", ["--compile-only"], device=False)
    run("baseline/golden", ["--rounds", "1"])
    run("baseline/timing", ["--rounds", "20", "--skip-golden"])
    run("diagnostic/native", ["--rounds", "1", "--enable-chip-swimlane", "3", "--enable-dep-gen"])
