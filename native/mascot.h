#pragma once
#include "photo.h"

// Keep the full 2x mark off the signed-in path. Only the welcome screen
// decodes this embedded, trusted PNG using the host's existing decoder.
enum { BM_MASCOT_SIDE = 256 };
static inline uint8_t *bm_decode_mascot(void) {
    static const uint8_t png[] = {
#embed "../assets/welcome.png"
    };
    unsigned w = 0, h = 0;
    uint8_t *pixels = bm_decode_picture(png, sizeof png, &w, &h);
    if (w == BM_MASCOT_SIDE && h == BM_MASCOT_SIDE) return pixels;
    free(pixels);
    return NULL;
}

static inline bool bm_is_mascot(SLICE(name)) {
    return name_len == 6 && !memcmp(name, "mascot", 6);
}
