#pragma once
#include <cstdint>
struct ProfileHint {
    uint16_t lo, hi;
    uint8_t blo, bhi, delay, domain;
};
struct ProfileCost {
    int mask, c, v;
    uint16_t blo, bhi, slo, shi;
};
inline const ProfileCost *cost(int mask, int c, int v) {
    static constexpr ProfileCost rows[] = {{1, 2, 0, 0, 1, 0, 2},  {1, 8, 0, 2, 3, 2, 3},  {1, 128, 0, 35, 37, 36, 38},
                                           {2, 0, 2, 0, 2, 0, 2},  {2, 0, 32, 4, 6, 5, 6}, {3, 2, 2, 0, 2, 1, 2},
                                           {3, 8, 32, 4, 6, 5, 6}, {7, 2, 2, 0, 2, 1, 2},  {7, 8, 32, 2, 4, 3, 4}};
    for (const auto &r : rows)
        if (r.mask == mask && r.c == c && r.v == v) return &r;
    return nullptr;
}
inline ProfileHint profile_hint(int mask, int blocks, int c, int v, int tail, int root, int root_blocks, int strategy) {
    (void)blocks;
    if (strategy == 0) return {0, 0, 0, 0, 255, 0};
    const auto *own = cost(mask, c, v);
    if (own == nullptr || own->bhi > 254) return {0, 0, 0, 0, 255, 0};
    const ProfileCost *next = nullptr;
    if (tail >= 100) next = cost(1, tail - 100, 0);
    else if (tail > 0) next = cost(2, 0, tail);
    if (tail > 0 && next == nullptr) return {0, 0, 0, 0, 255, 0};
    uint8_t delay = 0;
    if (root > 0) {
        const auto *p = root >= 2000 ? cost(2, 0, root - 2000) : cost(1, root - 1000, 0);
        if (p == nullptr) delay = 255;
        else {
            uint32_t upper = p->bhi * ((root_blocks + ((root >= 2000) ? 47 : 23)) / ((root >= 2000) ? 48 : 24));
            while (upper > 0) {
                ++delay;
                upper >>= 1;
            }
        }
    }
    ProfileHint h = {
        static_cast<uint16_t>(next ? next->slo : 0),
        static_cast<uint16_t>(next ? next->shi : 0),
        static_cast<uint8_t>(own->blo),
        static_cast<uint8_t>(own->bhi),
        delay,
        1
    };
    if (strategy == 1) {
        h.lo = 0;
        h.hi = 65535;
    }
    if (strategy == 3) {
        h.blo = 0;
        h.bhi = 0;
    }
    return h;
}
