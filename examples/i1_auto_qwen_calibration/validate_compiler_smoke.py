# Copyright (c) PyPTO Contributors.
# This program is free software, you can redistribute it and/or modify it under the terms and conditions of
# CANN Open Software License Agreement Version 2.0 (the "License").
# Please refer to the License for details. You may not use this file except in compliance with the License.
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
# See LICENSE in the root of the software repository for the full text of the License.
# -----------------------------------------------------------------------------------------------------------
"""Compile generated orchestration for the static unit case; synthetic costs only."""

import argparse
import hashlib
import importlib.util
import json
import runpy
import shutil
import subprocess
from pathlib import Path

from pypto import backend, codegen, passes
from pypto.backend import BackendType


def emit(program):
    program = passes.normalize_return_order()(program)
    program = passes.materialize_runtime_scopes()(program)
    program = passes.classify_iter_arg_carry()(program)
    return codegen.generate_orchestration(program, program.get_function("main")).code


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compiler-root", type=Path, required=True)
    parser.add_argument("--runtime-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    test = args.compiler_root / "tests/ut/ir/transforms/test_derive_task_priority_hints.py"
    spec = importlib.util.spec_from_file_location("i1_priority_static_unit_case", test)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    backend.reset_for_testing()
    backend.set_backend_type(BackendType.Ascend910)
    before = module.chain.__wrapped__()
    after = module.derive(before, module.model_for(before))
    native, hinted = emit(before), emit(after)
    assert hinted.count(".priority_hint = ") == 2
    stripped = "\n".join(line for line in hinted.splitlines() if ".priority_hint = " not in line)
    assert stripped == native.rstrip("\n"), "Generated dependencies/launches must remain identical"
    (args.output / "native.cpp").write_text(native)
    cpp = args.output / "hinted.cpp"
    cpp.write_text(hinted)
    src = args.runtime_root / "src"
    runtime = src / "a2a3/runtime/tensormap_and_ringbuffer"
    config = runpy.run_path(str(runtime / "build_config.py"))["BUILD_CONFIG"]["orchestration"]
    includes = [runtime / p for p in config["include_dirs"]]
    includes.extend(
        [
            src / "common/task_interface",
            src / "common",
            src / "a2a3/platform/include",
            src / "common/platform/include",
            src,
        ]
    )
    compiler = shutil.which("g++")
    assert compiler is not None
    command = [
        compiler,
        "-std=c++17",
        "-fsyntax-only",
        "-Werror=deprecated-declarations",
        *[f"-I{p}" for p in includes],
        str(cpp),
    ]
    result = subprocess.run(command, capture_output=True, text=True, check=False)
    (args.output / "compile.log").write_text(result.stdout + result.stderr)
    summary = {
        "argv": command,
        "returncode": result.returncode,
        "hint_assignments": 2,
        "only_hint_assignments_changed": True,
        "costs": "SYNTHETIC UNIT INPUTS: not measured Qwen calibration",
        "device_executed": False,
        "validation": "C++17 orchestration syntax against new i1 runtime headers",
        "hinted_cpp_sha256": hashlib.sha256(cpp.read_bytes()).hexdigest(),
    }
    (args.output / "summary.json").write_text(json.dumps(summary, indent=2))
    assert result.returncode == 0, result.stderr
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
