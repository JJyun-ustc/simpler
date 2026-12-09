/*
 * Copyright (c) PyPTO Contributors.
 * This program is free software, you can redistribute it and/or modify it under the terms and conditions of
 * CANN Open Software License Agreement Version 2.0 (the "License").
 * Please refer to the License for details. You may not use this file except in compliance with the License.
 * THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
 * INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
 * See LICENSE in the root of the software repository for the full text of the License.
 * -----------------------------------------------------------------------------------------------------------
 */
#pragma once
#include <cstdint>

struct CoreTaskPriorityHint {
    uint16_t tail_lower{0};
    uint16_t tail_upper{0};
    uint8_t block_lower{0};
    uint8_t block_upper{0};
    uint8_t predecessor_delay{255};
    uint8_t domain{0};

    bool valid() const { return domain != 0 && tail_lower <= tail_upper && block_lower <= block_upper; }
};
static_assert(sizeof(CoreTaskPriorityHint) == 8, "priority hint must remain eight bytes");

struct CorePriorityCandidate {
    CoreTaskPriorityHint hint;
    int32_t ordinal{0};
    int32_t remaining{0};
    uint8_t ring{0};
    uint8_t lanes{0};
    bool current{false};
};

inline int select_core_priority(
    const CorePriorityCandidate *c, int count, int capacity, bool early, int reference_parallelism = 0
) {
    if (count < 2 || capacity <= 0 || !c[0].current || !c[0].hint.valid() || c[0].remaining <= 0) return 0;
    const int limit = count < 8 ? count : 8;
    int candidate_count = 0;
    int total_remaining = 0;
    for (; candidate_count < limit; ++candidate_count) {
        const auto &v = c[candidate_count];
        if (!v.current || !v.hint.valid() || v.remaining <= 0 || v.hint.domain != c[0].hint.domain ||
            v.ring != c[0].ring || v.lanes != c[0].lanes || (early && v.hint.predecessor_delay == 255))
            break;
        total_remaining += v.remaining;
    }
    if (candidate_count < 2 || total_remaining <= capacity) return 0;
    (void)reference_parallelism;  // Tail-only ranking is independent of remaining own-service waves.
    uint32_t upper_prefix = 0;
    uint32_t best_lower = 0;
    int32_t oldest = c[0].ordinal;
    uint8_t minimum_delay = 255;
    int best = 0;
    for (int i = 0; i < candidate_count; ++i) {
        const auto &v = c[i];
        const uint32_t lower = v.hint.tail_lower;
        const uint32_t upper = v.hint.tail_upper;
        const int64_t forward = static_cast<int64_t>(v.ordinal) - oldest;
        if (i > 0 && upper_prefix != 0xFFFF && lower > upper_prefix + 1 && lower > best_lower && forward <= 32 &&
            (!early || v.hint.predecessor_delay <= minimum_delay)) {
            best = i;
            best_lower = lower;
        }
        if (upper > upper_prefix) upper_prefix = upper;
        if (v.ordinal < oldest) oldest = v.ordinal;
        if (v.hint.predecessor_delay < minimum_delay) minimum_delay = v.hint.predecessor_delay;
    }
    return best;
}

template <typename Entry, typename Identity>
inline void promote_core_priority_entry(Entry *entries, Identity *identities, int selected) {
    const Entry entry = entries[selected];
    Identity identity{};
    if (identities != nullptr) identity = identities[selected];
    for (int i = selected; i > 0; --i) {
        entries[i] = entries[i - 1];
        if (identities != nullptr) identities[i] = identities[i - 1];
    }
    entries[0] = entry;
    if (identities != nullptr) identities[0] = identity;
}
