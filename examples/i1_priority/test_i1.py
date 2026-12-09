"""Real matrix/vector work with ordinary, staged and partly claimed SPMD tasks."""

import ctypes
from pathlib import Path

import torch
from simpler.task_interface import ArgDirection as D

from simpler_setup import Scalar, SceneTestCase, TaskArgsBuilder, TensorArg, scene_test

HERE = Path(__file__).parent
PROFILES = [
    (10, 2, 1, 24),
    (10, 8, 1, 24),
    (10, 128, 1, 24),
    (11, 1, 2, 48),
    (11, 1, 32, 48),
    (12, 2, 2, 24),
    (12, 8, 32, 24),
    (13, 2, 2, 24),
    (13, 8, 32, 24),
]
CASES = [
    {
        "name": f"profile_{k}_{c}_{v}_{b}",
        "platforms": ["a2a3"],
        "params": dict(kind=k, strategy=0, groups=1, root_reps=128, c_reps=c, v_reps=v, blocks=b),
    }
    for k, c, v, b in PROFILES
]
CASES.append(
    {
        "name": "calibration_sweep",
        "platforms": ["a2a3"],
        "params": dict(kind=14, strategy=0, groups=1, root_reps=128, c_reps=8, v_reps=32, blocks=24),
    }
)
for k, name in [(0, "ready"), (1, "early"), (2, "bridge"), (3, "mix_ready"), (4, "mix_early")]:
    for st, label in [(0, "fifo"), (1, "overlap"), (2, "priority"), (3, "tail")]:
        CASES.append(
            {
                "name": f"{name}_{label}",
                "platforms": ["a2a3"],
                "params": dict(
                    kind=k, strategy=st, groups=1 if k == 2 else 4, root_reps=128, c_reps=8, v_reps=32, blocks=24
                ),
            }
        )


def plan(p):
    tasks = []
    base = 0

    def add(b, mask, cr, vr, da=None, dd=None):
        nonlocal base
        t = dict(base=base, blocks=b, mask=mask, cr=cr, vr=vr, a=da, d=dd)
        tasks.append(t)
        base += b
        return t

    k = p["kind"]
    if k == 14:
        for _ in range(3):
            for pk, pc, pv, pb in PROFILES:
                add(pb, [1, 2, 3, 7][pk - 10], pc, pv)
        return tasks
    if k >= 10:
        return [
            dict(base=0, blocks=p["blocks"], mask=[1, 2, 3, 7][k - 10], cr=p["c_reps"], vr=p["v_reps"], a=None, d=None)
        ]
    early = k in (1, 2, 4)
    root = add(192 if k == 2 else 96, 1, p["root_reps"], 1) if early else None
    for _ in range(p["groups"]):
        xb, yb = (192, 192) if k == 2 else (48, 24)
        mask = {0: 1, 1: 2, 2: 2, 3: 3, 4: 7}[k]
        dep = (root, "c") if early else None
        add(xb, mask, p["c_reps"], p["v_reps"], dd=dep)
        y = add(yb, mask, 2, 2, dd=dep)
        if mask == 2:
            add(yb, 1, p["c_reps"], 1, da=(y, "f"))
        else:
            add(yb, 2, 1, p["v_reps"], dd=(y, "c"))
    return tasks


@scene_test(level=2, runtime="tensormap_and_ringbuffer")
class TestI1(SceneTestCase):
    RTOL = 1e-3
    ATOL = 1e-3
    CALLABLE = {
        "orchestration": {
            "source": "kernels/orchestration.cpp",
            "function_name": "aicpu_orchestration_entry",
            "signature": [D.IN, D.IN, D.INOUT, D.IN, D.IN, D.INOUT],
        },
        "incores": [
            {"func_id": i, "name": n, "source": s, "core_type": ct, "signature": [D.IN, D.IN, D.OUT] * 2}
            for i, n, s, ct in [
                (0, "CUBE", "kernels/cube.cpp", "aic"),
                (1, "VECTOR0", "kernels/vector0.cpp", "aiv"),
                (2, "VECTOR1", "kernels/vector1.cpp", "aiv"),
            ]
        ],
    }
    CASES = CASES

    def generate_args(self, p):
        torch.manual_seed(1234)
        tasks = plan(p)
        n = sum(t["blocks"] for t in tasks) * 32768
        tensors = {name: torch.randn(n) * 0.01 for name in ["a", "b", "d", "e"]}
        tensors.update(c=torch.zeros(n), f=torch.zeros(n))
        for t in tasks:
            sl = slice(t["base"] * 32768, (t["base"] + t["blocks"]) * 32768)
            if t["mask"] & 1:
                tensors["c"][sl] = float("nan")
            if t["mask"] & 2:
                tensors["f"][sl] = float("nan")
        return TaskArgsBuilder(
            *(TensorArg(name, tensors[name]) for name in ["a", "b", "c", "d", "e", "f"]),
            *(
                Scalar(key, ctypes.c_int64(p[key]))
                for key in ["kind", "strategy", "groups", "root_reps", "c_reps", "v_reps", "blocks"]
            ),
        )

    def compute_golden(self, args, p):
        def data(name, t):
            return getattr(args, name)[t["base"] * 32768 : (t["base"] + t["blocks"]) * 32768]

        for t in plan(p):
            if t["mask"] & 1:
                aa = data("a", t) if t["a"] is None else data(t["a"][1], t["a"][0])[: t["blocks"] * 32768]
                data("c", t).copy_(torch.bmm(aa.reshape(-1, 128, 128), data("b", t).reshape(-1, 128, 128)).flatten())
            if t["mask"] & 2:
                dd = data("d", t) if t["d"] is None else data(t["d"][1], t["d"][0])[: t["blocks"] * 32768]
                data("f", t).copy_(dd + data("e", t))


if __name__ == "__main__":
    SceneTestCase.run_module(__name__)
