#pragma once
#include "photo.h"
#ifdef __linux__
#include <sys/mman.h>
#include <unistd.h>

// These are immutable embedded assets. After native decoding, release
// only whole pages of the compressed source. No adjacent data is touched.
static inline void bm_retire_source(Bytes bytes, size_t length) {
    long page = sysconf(_SC_PAGESIZE);
    if (page <= 0 || length < (size_t)page) return;
    uintptr_t first = ((uintptr_t)bytes + page - 1) / page * page;
    uintptr_t last = ((uintptr_t)bytes + length) / page * page;
    if (last > first) madvise((void *)first, last - first, MADV_DONTNEED);
}
#endif

// These trusted PNGs share the existing portrait decoder and drawing path.
// They have no relationship to the user's mail or the remote image cache.
enum { BM_CORNER_SIDE = 448 };
enum { BM_ART_LOGO, BM_ART_TL, BM_ART_TR, BM_ART_BL, BM_ART_BR, BM_ART_BEAD, BM_ART_SWITCH,
       BM_ART_RIM_TL, BM_ART_RIM_TR, BM_ART_RIM_BL, BM_ART_RIM_BR, BM_ART_CROWN,
       BM_BEND_TL, BM_BEND_TR, BM_BEND_BR, BM_BEND_BL, BM_FALL_DOWN, BM_FALL_LEFT, BM_FALL_RIGHT, BM_ART_COUNT };

enum { BM_TRAIL_LONG = 672, BM_TRAIL_SHORT = 40, BM_ART_SURFACES = BM_ART_COUNT + 4 };

static inline int bm_welcome_art(SLICE(name)) {
    if (name_len != 6) return -1;
    if (!memcmp(name, "mascot", 6)) return BM_ART_LOGO;
    if (!memcmp(name, "bead-0", 6)) return BM_ART_BEAD;
    if (!memcmp(name, "switch", 6)) return BM_ART_SWITCH;
    if (!memcmp(name, "fall-", 5) && name[5] >= '0' && name[5] <= '2')
        return BM_FALL_DOWN + name[5] - '0';
    if (!memcmp(name, "bend-", 5) && name[5] >= '0' && name[5] <= '3')
        return BM_BEND_TL + name[5] - '0';
    if (!memcmp(name, "edge-", 5) && name[5] >= '0' && name[5] <= '4')
        return BM_ART_RIM_TL + name[5] - '0';
    return -1;
}

static inline unsigned bm_art_size(int i) {
    if (i == BM_ART_LOGO) return 256;
    if (i == BM_ART_BEAD) return 80;
    if (i == BM_ART_SWITCH) return 152;
    if (i >= BM_FALL_DOWN) return 64;
    if (i >= BM_BEND_TL) return 32;
    if (i >= BM_ART_RIM_TL) return 336;
    return BM_CORNER_SIDE;
}

static inline uint8_t *bm_decode_art(int i) {
    static const uint8_t logo[] = {
#embed "../assets/welcome.png"
    };
    static const uint8_t tl[] = {
#embed "../assets/welcome/sheet-0.png"
    };
    static const uint8_t tr[] = {
#embed "../assets/welcome/sheet-1.png"
    };
    static const uint8_t bl[] = {
#embed "../assets/welcome/sheet-2.png"
    };
    static const uint8_t br[] = {
#embed "../assets/welcome/sheet-3.png"
    };
    static const uint8_t bead[] = {
#embed "../assets/welcome/bead.png"
    };
    static const uint8_t track[] = {
#embed "../assets/welcome/switch.png"
    };
    static const uint8_t rim_tl[] = {
#embed "../assets/welcome/rim-0.png"
    };
    static const uint8_t rim_tr[] = {
#embed "../assets/welcome/rim-1.png"
    };
    static const uint8_t rim_bl[] = {
#embed "../assets/welcome/rim-2.png"
    };
    static const uint8_t rim_br[] = {
#embed "../assets/welcome/rim-3.png"
    };
    static const uint8_t crown[] = {
#embed "../assets/welcome/rim-4.png"
    };
    static const uint8_t bend0[] = {
#embed "../assets/welcome/bend-0.png"
    };
    static const uint8_t bend1[] = {
#embed "../assets/welcome/bend-1.png"
    };
    static const uint8_t bend2[] = {
#embed "../assets/welcome/bend-2.png"
    };
    static const uint8_t bend3[] = {
#embed "../assets/welcome/bend-3.png"
    };
    static const uint8_t falling[] = {
#embed "../assets/welcome/fall-0.png"
    };
    static const uint8_t falling_left[] = {
#embed "../assets/welcome/fall-1.png"
    };
    static const uint8_t falling_right[] = {
#embed "../assets/welcome/fall-2.png"
    };
    static const uint8_t top[] = {
#embed "../assets/welcome/trail-0.png"
    };
    static const uint8_t right[] = {
#embed "../assets/welcome/trail-1.png"
    };
    static const uint8_t bottom[] = {
#embed "../assets/welcome/trail-2.png"
    };
    static const uint8_t left[] = {
#embed "../assets/welcome/trail-3.png"
    };
    static const struct { Bytes data; size_t length; } images[BM_ART_SURFACES] = {
        {logo, sizeof logo}, {tl, sizeof tl}, {tr, sizeof tr},
        {bl, sizeof bl}, {br, sizeof br}, {bead, sizeof bead}, {track, sizeof track},
        {rim_tl, sizeof rim_tl}, {rim_tr, sizeof rim_tr},
        {rim_bl, sizeof rim_bl}, {rim_br, sizeof rim_br}, {crown, sizeof crown},
        {bend0, sizeof bend0}, {bend1, sizeof bend1}, {bend2, sizeof bend2}, {bend3, sizeof bend3},
        {falling, sizeof falling}, {falling_left, sizeof falling_left}, {falling_right, sizeof falling_right},
        {top, sizeof top}, {right, sizeof right}, {bottom, sizeof bottom}, {left, sizeof left}
    };
    if (i < 0 || i >= BM_ART_SURFACES) return NULL;
    unsigned w = 0, h = 0;
    uint8_t *pixels = bm_decode_picture(images[i].data, images[i].length, &w, &h);
#ifdef __linux__
    bm_retire_source(images[i].data, images[i].length);
#endif
    if (i >= BM_ART_COUNT) {
        bool vertical = (i - BM_ART_COUNT) & 1;
        if (w == (vertical ? BM_TRAIL_SHORT : BM_TRAIL_LONG) &&
            h == (vertical ? BM_TRAIL_LONG : BM_TRAIL_SHORT)) return pixels;
    } else if (w == bm_art_size(i) && h == w) return pixels;
    free(pixels);
    return NULL;
}

// The workspace rims have a square design grid for placement, but most of
// the grid is transparent. Retain the painted rectangle and filter padding
// in the native cache. The moving onboarding sheets use the full UV grid.
typedef struct { int x, y, w, h; } BMArtFrame;

// Reveal the original texture from either end. The pattern already on
// screen stays stationary as the wet front advances.
static inline BMArtFrame bm_trail_area(int w, int h, int edge, int progress) {
    if (w < 1 || h < 1 || w > 1048576 || h > 1048576 || edge < 0 || edge > 3 ||
        !progress || progress < -1000 || progress > 1000) return (BMArtFrame){0};
    int sw = edge & 1 ? w : (w * abs(progress) + 999)/1000;
    int sh = edge & 1 ? (h * abs(progress) + 999)/1000 : h;
    return (BMArtFrame){progress < 0 ? w-sw : 0, progress < 0 ? h-sh : 0, sw, sh};
}

static inline uint8_t *bm_art_texture(int index, BMArtFrame *frame) {
    uint8_t *pixels = bm_decode_art(index);
    if (!pixels) return NULL;
    if (index >= BM_ART_COUNT) {
        bool vertical = (index - BM_ART_COUNT) & 1;
        *frame = (BMArtFrame){0, 0, vertical ? BM_TRAIL_SHORT : BM_TRAIL_LONG,
                                  vertical ? BM_TRAIL_LONG : BM_TRAIL_SHORT};
        return pixels;
    }
    const int side = (int)bm_art_size(index);
    *frame = (BMArtFrame){0, 0, side, side};
    if (index < BM_ART_SWITCH) return pixels;
    int x0 = side, y0 = side, x1 = 0, y1 = 0;
    for (int y = 0; y < side; ++y) {
        for (int x = 0; x < side; ++x) {
            if (!pixels[4 * (y * side + x) + 3]) continue;
            if (x < x0) x0 = x;
            if (x >= x1) x1 = x + 1;
            if (y < y0) y0 = y;
            y1 = y + 1;
        }
    }
    if (!y1) { free(pixels); return NULL; }
    x0 = x0 > 4 ? x0 - 4 : 0;
    y0 = y0 > 4 ? y0 - 4 : 0;
    x1 = x1 + 4 < side ? x1 + 4 : side;
    y1 = y1 + 4 < side ? y1 + 4 : side;
    const int w = x1 - x0, h = y1 - y0;
    if (w == side && h == side) return pixels;
    *frame = (BMArtFrame){x0, y0, w, h};
    for (int y = 0; y < h; ++y)
        memmove(pixels + y * w * 4, pixels + ((y + y0) * side + x0) * 4, w * 4u);
    uint8_t *small = realloc(pixels, w * h * 4u);
    return small ? small : pixels;
}
