# Copyright (c) PyPTO Contributors.
# This program is free software, you can redistribute it and/or modify it under the terms and conditions of
# CANN Open Software License Agreement Version 2.0 (the "License").
# Please refer to the License for details. You may not use this file except in compliance with the License.
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
# See LICENSE in the root of the software repository for the full text of the License.
# -----------------------------------------------------------------------------------------------------------

"""Three isolated level-1 captures; no priority decisions use these live traces."""

import json

from run_baseline import ROOT, run

if __name__ == "__main__":
    status = json.loads((ROOT / "checkpoint-status.json").read_text())
    assert status["A"].startswith("PASS") and status["B"].startswith("PASS")
    # Collect independently while compiler validation runs. Calibration is not
    # certified until its variant keys and static-graph proof have been checked.
    for session in range(1, 4):
        run(
            f"calibration/session-{session}",
            ["--rounds", "1", "--skip-golden", "--enable-chip-swimlane", "1"],
            stage="D-raw-capture",
        )
