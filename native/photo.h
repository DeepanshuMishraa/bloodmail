#pragma once
#include "bridge.h"

// Network responses are decoded once, off the window thread. Every host
// receives exactly one cropped, premultiplied BGRA thumbnail.
enum { BM_FACE = 64, BM_FACE_BYTES = BM_FACE * BM_FACE * 4, BM_FACE_LIMIT = 512 };
static inline bool bm_valid_dimensions(unsigned w, unsigned h) {
    return w > 0 && h > 0 && w <= BM_FACE_LIMIT && h <= BM_FACE_LIMIT;
}
bool bm_decode_photo(SLICE(data), bool brand, uint8_t out[BM_FACE_BYTES]);
#ifdef __APPLE__
uint8_t *bm_decode_apple(SLICE(data), unsigned *w, unsigned *h);
#endif
