# Copyright (c) PyPTO Contributors.
# This program is free software, you can redistribute it and/or modify it under the terms and conditions of
# CANN Open Software License Agreement Version 2.0 (the "License").
# Please refer to the License for details. You may not use this file except in compliance with the License.
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
# See LICENSE in the root of the software repository for the full text of the License.
# -----------------------------------------------------------------------------------------------------------

"""Checkpoint B: a separate hint-capable SDK, without a Qwen priority model."""

from run_baseline import RUNTIME, run

PYTHON = RUNTIME / "build/hint-venv/bin/python"


if __name__ == "__main__":
    run(
        "compile/qwen-hint-off",
        ["--compile-only"],
        device=False,
        python=PYTHON,
        stage="ported i1 8B ABI; no Qwen cost/rank metadata",
    )
    run(
        "diagnostic/mix-hint-runtime",
        [
            "--manual",
            "include",
            "--case",
            "TestSpmdMultiblockMix::Case1",
            "--enable-chip-swimlane",
            "3",
            "--enable-dep-gen",
        ],
        python=PYTHON,
        driver=RUNTIME / "tests/st/a2a3/tensormap_and_ringbuffer/spmd_multiblock_mix/test_spmd_multiblock_mix.py",
        stage="ported i1 ABI; native non-sync multi-block MIX protocol regression",
    )
    run(
        "baseline/hint-off-golden",
        ["--rounds", "1"],
        python=PYTHON,
        stage="ported i1 ABI; all Qwen task hints unknown/domain0",
    )
    run(
        "baseline/hint-off-timing",
        ["--rounds", "20", "--skip-golden"],
        python=PYTHON,
        stage="ported i1 ABI; all Qwen task hints unknown/domain0",
    )
