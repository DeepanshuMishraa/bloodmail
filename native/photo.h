#pragma once
#include "bridge.h"

// Portraits have fixed storage. Reader images preserve aspect ratio and use
// a separate lifetime and budget. No compressed data reaches a drawing API.
enum {
    BM_FACE = 64, BM_FACE_BYTES = BM_FACE * BM_FACE * 4, BM_FACE_LIMIT = 512,
    BM_IMAGE_BYTES = 2 * 1024 * 1024, BM_IMAGE_EDGE = 1080,
    BM_READER_SLOTS = 16, BM_IMAGE_SLOTS = BM_READER_SLOTS + 9,
    BM_THUMB_EDGE = 128, BM_IMAGE_PIXELS = 1536 * 1024
};
static inline bool bm_valid_dimensions(unsigned w, unsigned h, bool reader, bool jpeg) {
    if (!reader) return w > 0 && h > 0 && w <= BM_FACE_LIMIT && h <= BM_FACE_LIMIT;
    return w > 2 && h > 2 && w <= 8192 && h <= 8192 &&
        w * h <= (jpeg ? 16u : 4u) * 1024u * 1024u;
}
static inline void bm_fit_picture(unsigned *w, unsigned *h) {
    unsigned larger = *w > *h ? *w : *h;
    if (larger <= BM_IMAGE_EDGE) return;
    *w = (*w * BM_IMAGE_EDGE + larger / 2) / larger;
    *h = (*h * BM_IMAGE_EDGE + larger / 2) / larger;
}
static inline void bm_free_image(uint8_t *pixels, unsigned w, unsigned h) {
    if (!pixels) return;
    wipe((char *)pixels, (size_t)w * h * 4);
    free(pixels);
}
bool bm_crop_photo(const uint8_t *src, unsigned w, unsigned h, bool brand, uint8_t out[BM_FACE_BYTES]);
bool bm_decode_photo(SLICE(data), bool brand, uint8_t out[BM_FACE_BYTES]);
uint8_t *bm_decode_picture(SLICE(data), unsigned *w, unsigned *h);
uint8_t *bm_decode_file(SLICE(data), unsigned *w, unsigned *h, unsigned edge);
uint8_t *bm_take_preview(unsigned *w, unsigned *h);
uint8_t *bm_take_picture(unsigned *w, unsigned *h);
#ifdef __APPLE__
uint8_t *bm_apple_file(SLICE(data), unsigned *w, unsigned *h, unsigned edge);
uint8_t *bm_decode_apple(SLICE(data), unsigned *w, unsigned *h, bool reader);
#endif
