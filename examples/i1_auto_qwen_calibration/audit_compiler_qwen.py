# Copyright (c) PyPTO Contributors.
# This program is free software, you can redistribute it and/or modify it under the terms and conditions of
# CANN Open Software License Agreement Version 2.0 (the "License").
# Please refer to the License for details. You may not use this file except in compliance with the License.
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
# See LICENSE in the root of the software repository for the full text of the License.
# -----------------------------------------------------------------------------------------------------------

"""Metadata-only Qwen lowering audit. No fixture, device execution or perf claim."""

import argparse
import importlib.util
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import torch
from pypto import codegen, ir, passes
from pypto.runtime import RunConfig


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lib-root", type=Path, required=True)
    parser.add_argument("--metadata", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    # Existing upstream workload sizing setting; matches the native harvest.
    # It is not a new hint/runtime behavior gate.
    os.environ["PTO2_MANUAL_MAX_SEQ"] = "5500"
    model_dir = args.lib_root.resolve() / "models/qwen3/14b"
    sys.path[:0] = [str(model_dir), str(args.lib_root.resolve())]
    spec = importlib.util.spec_from_file_location("i1_qwen_decode_source", model_dir / "decode_fwd.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    module._CHUNK_NLAYERS = 40
    torch.set_num_threads(2)
    metadata = json.loads(args.metadata.read_text())
    dtypes = {"BFLOAT16": torch.bfloat16, "FLOAT32": torch.float32, "INT32": torch.int32}
    inputs = [torch.empty(s["shape"], dtype=dtypes[s["dtype"]], device="meta") for s in metadata["specs"]]
    started = time.perf_counter()
    before = module.decode_fwd_layers.specialize(*inputs)
    (args.output / "specialized.py").write_text(ir.python_print(before))
    with passes.PassContext([]):
        lowered = module.decode_fwd_layers.lower(*inputs, config=RunConfig(platform="a2a3"))
    elapsed = time.perf_counter() - started
    (args.output / "lowered.py").write_text(ir.python_print(lowered))
    report = passes.task_priority_proof_summary(lowered)
    main_func = lowered.get_function("decode_fwd_layers")
    assert main_func is not None
    generated = codegen.generate_orchestration(lowered, main_func)
    (args.output / "orchestration.cpp").write_text(generated.code)
    summary = {
        "proof_summary_schema": ["task_sites", "closed", "loops", "branches", "auto_sites", "unresolved_edges"],
        "proof_summary": report,
        "specialize_and_lower_host_seconds": elapsed,
        "emitted_hint_assignments": generated.code.count(".priority_hint = "),
        "calibration_supplied": False,
        "structural_proof_independent_of_calibration": True,
        "fixture_allocated": False,
        "device_executed": False,
        "pypto_lib_commit": subprocess.check_output(
            ["git", "-C", str(args.lib_root), "rev-parse", "HEAD"], text=True
        ).strip(),
        "limitations": [
            "This is a metadata-only compiler audit, not Route A board validation",
            "Static call sites are not dynamic task/pop opportunity counts",
            "A closed=0 result prevents hints even if costs are supplied",
            "No old-harvest costs transferred to regenerated kernels",
        ],
    }
    (args.output / "summary.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
