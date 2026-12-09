// Copyright (c) PyPTO Contributors.
// Licensed under the CANN Open Software License Agreement Version 2.0.
#include "orchestration_api.h"
#include "../hint_adapter.h"
#include <cstdint>

using TT = simpler::tmr::Tensor;
static TT view(const TT &t, int base, int blocks) {
    const uint32_t shape[] = {static_cast<uint32_t>(blocks * 32768)};
    const uint32_t offset[] = {static_cast<uint32_t>(base * 32768)};
    return t.view(shape, offset);
}
struct Views {
    TT a, b, c, d, e, f;
};
static Views views(const ChipTaskArgs &args, int base, int blocks) {
    return {view(args.tensor(0).ref(), base, blocks), view(args.tensor(1).ref(), base, blocks),
            view(args.tensor(2).ref(), base, blocks), view(args.tensor(3).ref(), base, blocks),
            view(args.tensor(4).ref(), base, blocks), view(args.tensor(5).ref(), base, blocks)};
}
static TaskId submit(
    Views &t, int blocks, int mask, int cr, int vr, bool early, int tail, int root, int strategy,
    TaskId dependency = TaskId::invalid(), int predecessor_blocks = 0
) {
    CoreTaskArgs a;
    if (mask & 1) {
        a.add_input(t.a);
        a.add_input(t.b);
        a.add_output(t.c);
    } else {
        a.add_no_dep(t.a);
        a.add_no_dep(t.b);
        a.add_no_dep(t.c);
    }
    if (mask & 2) {
        a.add_input(t.d);
        a.add_input(t.e);
        a.add_output(t.f);
    } else {
        a.add_no_dep(t.d);
        a.add_no_dep(t.e);
        a.add_no_dep(t.f);
    }
    a.add_scalar(static_cast<int64_t>(cr));
    a.add_scalar(static_cast<int64_t>(vr));
    a.add_scalar(static_cast<int64_t>((mask & 4) ? 2 : 1));
    a.launch_spec.set_block_num(blocks);
    a.set_allow_early_resolve(early);
    attach_hint(
        a,
        profile_hint(mask, blocks, (mask & 1) ? cr : 0, (mask & 2) ? vr : 0, tail, root, predecessor_blocks, strategy)
    );
    MixedKernels k;
    if (mask & 1) k.aic_kernel_id = 0;
    if (mask & 2) k.aiv0_kernel_id = 1;
    if (mask & 4) k.aiv1_kernel_id = 2;
    if (dependency.is_valid()) a.set_dependencies(&dependency, 1);
    return rt_submit_task(k, a).task_id();
}
extern "C" {
__attribute__((visibility("default"))) OrchestrationConfig aicpu_orchestration_config(const ChipTaskArgs &) {
    return OrchestrationConfig{.expected_arg_count = 13};
}
__attribute__((visibility("default"))) void aicpu_orchestration_entry(const ChipTaskArgs &args) {
    const int kind = args.scalar<int64_t>(0), strategy = args.scalar<int64_t>(1), groups = args.scalar<int64_t>(2);
    const int rr = args.scalar<int64_t>(3), cr = args.scalar<int64_t>(4), vr = args.scalar<int64_t>(5);
    const int prof_blocks = args.scalar<int64_t>(6);
    const bool early = kind == 1 || kind == 2 || kind == 4;
    int base = 0;
    SIMPLER_SCOPE() {
        if (kind == 14) {
            const int profiles[][4] = {{1, 2, 1, 24}, {1, 8, 1, 24},  {1, 128, 1, 24}, {2, 1, 2, 48}, {2, 1, 32, 48},
                                       {3, 2, 2, 24}, {3, 8, 32, 24}, {7, 2, 2, 24},   {7, 8, 32, 24}};
            TaskId previous = TaskId::invalid();
            for (int repeat = 0; repeat < 3; ++repeat) {
                for (const auto &p : profiles) {
                    auto t = views(args, base, p[3]);
                    base += p[3];
                    previous = submit(t, p[3], p[0], p[1], p[2], false, 0, 0, 0, previous);
                }
            }
        } else if (kind >= 10) {
            auto t = views(args, 0, prof_blocks);
            const int masks[] = {1, 2, 3, 7};
            submit(t, prof_blocks, masks[kind - 10], cr, vr, false, 0, 0, 0);
        } else {
            const int rb = kind == 2 ? 192 : 96;
            auto root = views(args, 0, early ? rb : 48);
            if (early) {
                submit(root, rb, 1, rr, 1, true, 0, 0, strategy);
                base += rb;
            }
            for (int i = 0; i < groups; ++i) {
                const int xb = kind == 2 ? 192 : 48, yb = kind == 2 ? 192 : 24, zb = yb;
                auto x = views(args, base, xb);
                base += xb;
                auto y = views(args, base, yb);
                base += yb;
                auto z = views(args, base, zb);
                base += zb;
                int mask = kind == 0 ? 1 : (kind == 3 ? 3 : (kind == 4 ? 7 : 2));
                if (early) {
                    x.d = view(root.c, 0, xb);
                    y.d = view(root.c, 0, yb);
                }
                submit(
                    x, xb, mask, cr, vr, early, 0, early ? 1000 + rr : 0, strategy, TaskId::invalid(), early ? rb : 0
                );
                const int fast_c = 2, fast_v = 2;
                // Tail codes distinguish the next resource and its calibrated repetition.
                const int tail = mask == 2 ? 100 + cr : vr;
                submit(
                    y, yb, mask, fast_c, fast_v, early, tail, early ? 1000 + rr : 0, strategy, TaskId::invalid(),
                    early ? rb : 0
                );
                if (mask == 2) {
                    z.a = y.f;
                    submit(z, zb, 1, cr, 1, early, 0, 2000 + fast_v, strategy, TaskId::invalid(), yb);
                } else {
                    z.d = y.c;
                    submit(z, zb, 2, 1, vr, early, 0, 1000 + fast_c, strategy, TaskId::invalid(), yb);
                }
            }
        }
    }
    LOG_INFO("[i1-probe] kind=%d strategy=%d early=%d sync_start=0 blocks=%d", kind, strategy, early, base);
}
}
