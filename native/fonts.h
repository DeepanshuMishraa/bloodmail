#pragma once
#include "bridge.h"

// Zero selects Geist Mono. Positive values are CSS-style Allo weights.
enum { BM_REGULAR, BM_MEDIUM, BM_SEMIBOLD, BM_MONO, BM_FONT_COUNT };
static inline int bm_style(int weight) {
    return weight == 0 ? BM_MONO : weight >= 560 ? BM_SEMIBOLD : weight >= 480 ? BM_MEDIUM : BM_REGULAR;
}
typedef struct { const uint8_t *bytes; size_t length; } BMFont;
extern const BMFont bm_fonts[BM_FONT_COUNT];
size_t bm_font_notices(BUFFER(out));
