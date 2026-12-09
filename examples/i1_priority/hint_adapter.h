#pragma once
#include "calibration.h"
inline void attach_hint(CoreTaskArgs &args, ProfileHint h) {
    args.priority_hint = {h.lo,h.hi,h.blo,h.bhi,h.delay,h.domain};
}
