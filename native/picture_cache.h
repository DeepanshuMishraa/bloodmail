#pragma once
#include "photo.h"

// Only the open message owns surfaces. The host consumes the incoming
// allocation in picture_create, whether or not creating a surface succeeds.
typedef struct {
    PhotoSurface surface;
    unsigned w, h;
} ReadingImage;
static ReadingImage reading_images[BM_IMAGE_SLOTS];
static unsigned reading_pixels;

void bm_picture_clear(void) {
    for (unsigned i = 0; i < BM_IMAGE_SLOTS; ++i) {
        ReadingImage *img = &reading_images[i];
        if (img->surface) picture_release(img->surface, img->w, img->h);
        *img = (ReadingImage){0};
    }
    reading_pixels = 0;
}

uint64_t bm_picture_finish(int32_t slot) {
    unsigned w = 0, h = 0;
    uint8_t *pixels = bm_take_picture(&w, &h);
    if (!pixels) return 0;
    if (slot < 0 || slot >= BM_IMAGE_SLOTS || reading_images[slot].surface ||
        !w || !h || w > BM_IMAGE_EDGE || h > BM_IMAGE_EDGE || w * h > BM_IMAGE_PIXELS - reading_pixels) {
        bm_free_image(pixels, w, h);
        return 0;
    }
    PhotoSurface surface = picture_create(pixels, w, h);
    if (!surface) return 0;
    reading_images[slot] = (ReadingImage){surface, w, h};
    reading_pixels += w * h;
    return ((uint64_t)w << 32) | h;
}

void bm_picture(int32_t slot, int64_t x, int64_t y, int64_t w, int64_t h) {
    if (slot < 0 || slot >= BM_IMAGE_SLOTS || w <= 0 || h <= 0 ||
        w > BM_IMAGE_EDGE || h > BM_IMAGE_EDGE) return;
    ReadingImage img = reading_images[slot];
    if (img.surface) picture_paint(img.surface, slot, img.w, img.h, x, y, w, h);
}
