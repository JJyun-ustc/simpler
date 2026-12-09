// Copyright (c) PyPTO Contributors.
// Licensed under the CANN Open Software License Agreement Version 2.0.
#include <cassert>
#include <cstdio>
#include <random>
#include "task_priority_hint.h"

static CorePriorityCandidate candidate(int ordinal, int remaining, int lower, int upper, int block, int delay = 4) {
    CorePriorityCandidate c;
    c.hint = {static_cast<uint16_t>(lower), static_cast<uint16_t>(upper), static_cast<uint8_t>(block),
              static_cast<uint8_t>(block),  static_cast<uint8_t>(delay),  1};
    c.ordinal = ordinal;
    c.remaining = remaining;
    c.lanes = 1;
    c.current = true;
    return c;
}
int main() {
    CorePriorityCandidate batch[] = {candidate(0, 8, 0, 0, 2), candidate(1, 1, 30, 35, 1)};
    assert(select_core_priority(batch, 2, 2, false) == 1);
    batch[0] = candidate(0, 8, 0, 0, 10);
    batch[1] = candidate(1, 1, 12, 12, 1);
    assert(select_core_priority(batch, 2, 2, false) == 0);
    batch[0].remaining = 2;
    assert(select_core_priority(batch, 2, 2, false) == 1);
    batch[1].hint.predecessor_delay = 20;
    assert(select_core_priority(batch, 2, 2, true) == 0);
    batch[1].hint.predecessor_delay = 4;
    assert(select_core_priority(batch, 2, 2, true) == 1);
    batch[1].hint.predecessor_delay = 255;
    assert(select_core_priority(batch, 2, 2, true) == 0);
    batch[1].hint.predecessor_delay = 4;
    batch[1].current = false;
    assert(select_core_priority(batch, 2, 2, false) == 0);
    batch[1].current = true;
    batch[1].hint.domain = 2;
    assert(select_core_priority(batch, 2, 2, false) == 0);
    batch[1].hint.domain = 1;
    batch[1].ordinal = 40;
    assert(select_core_priority(batch, 2, 2, false) == 0);
    batch[1].ordinal = 1;
    batch[1].lanes = 3;
    assert(select_core_priority(batch, 2, 2, false) == 0);
    batch[1].lanes = 1;
    batch[0].remaining = 1;
    batch[1].remaining = 1;
    assert(select_core_priority(batch, 2, 8, false) == 0);
    int entries[] = {10, 20, 30}, identities[] = {110, 120, 130};
    promote_core_priority_entry(entries, identities, 2);
    assert(entries[0] == 30 && entries[1] == 10 && entries[2] == 20);
    assert(identities[0] == 130 && identities[1] == 110 && identities[2] == 120);
    std::mt19937 random(1234);
    for (int trial = 0; trial < 100000; ++trial) {
        CorePriorityCandidate values[8];
        const int n = 2 + random() % 7, capacity = 1 + random() % 16, reference = 1 + random() % 48;
        const bool early = (random() % 2) != 0;
        for (int i = 0; i < n; ++i) {
            values[i] = candidate(
                i + (random() % 2) * 40, 1 + random() % 192, random() % 50, 50 + random() % 50, 1 + random() % 10,
                random() % 16
            );
            if (random() % 20 == 0) values[i].current = false;
            if (random() % 20 == 0) values[i].hint.domain = 0;
            if (random() % 20 == 0) values[i].hint.predecessor_delay = 255;
        }
        const int selected = select_core_priority(values, n, capacity, early, reference);
        assert(selected >= 0 && selected < n);
        if (selected > 0) {
            const auto &x = values[selected];
            const unsigned lower = x.hint.tail_lower + ((x.remaining + reference - 1) / reference) * x.hint.block_lower;
            for (int j = 0; j < selected; ++j) {
                const auto &y = values[j];
                const unsigned upper =
                    y.hint.tail_upper + ((y.remaining + reference - 1) / reference) * y.hint.block_upper;
                assert(x.current && y.current && x.hint.valid() && y.hint.valid());
                assert(lower > upper + 1);
                assert(x.hint.domain == y.hint.domain && x.ring == y.ring && x.lanes == y.lanes);
                assert(static_cast<long long>(x.ordinal) - y.ordinal <= 32);
                if (early)
                    assert(x.hint.predecessor_delay != 255 && x.hint.predecessor_delay <= y.hint.predecessor_delay);
            }
        }
    }
    std::puts("priority selection: worked rank, partial recompute, staging delay, stale identity, domains, fairness, "
              "masks and co-publish passed");
}
