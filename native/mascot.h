#pragma once
#include "bridge.h"

// Unlike a toolbar glyph this is a full-colour 2x illustration. Map it
// directly out of the executable. Signed-in launches never touch its pages.
enum { BM_MASCOT_SIDE = 256 };
static const uint8_t bm_mascot_pixels[] = {
#embed "../assets/welcome.bgra"
};
_Static_assert(sizeof bm_mascot_pixels == 4 * BM_MASCOT_SIDE * BM_MASCOT_SIDE,
               "Rebuild welcome.bgra with tools/app_icon.py");

static inline bool bm_is_mascot(SLICE(name)) {
    return name_len == 6 && !memcmp(name, "mascot", 6);
}
