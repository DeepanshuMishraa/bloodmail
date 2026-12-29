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
       BM_ART_RIM_TL, BM_ART_RIM_TR, BM_ART_RIM_BL, BM_ART_RIM_BR, BM_ART_CROWN, BM_ART_COUNT };

static inline int bm_welcome_art(SLICE(name)) {
    if (name_len != 6) return -1;
    if (!memcmp(name, "mascot", 6)) return BM_ART_LOGO;
    if (!memcmp(name, "bead-0", 6)) return BM_ART_BEAD;
    if (!memcmp(name, "switch", 6)) return BM_ART_SWITCH;
    if (!memcmp(name, "edge-", 5) && name[5] >= '0' && name[5] <= '4')
        return BM_ART_RIM_TL + name[5] - '0';
    return -1;
}

static inline unsigned bm_art_size(int i) {
    if (i == BM_ART_LOGO) return 256;
    if (i == BM_ART_BEAD) return 80;
    if (i == BM_ART_SWITCH) return 152;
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
    static const struct { Bytes data; size_t length; } images[BM_ART_COUNT] = {
        {logo, sizeof logo}, {tl, sizeof tl}, {tr, sizeof tr},
        {bl, sizeof bl}, {br, sizeof br}, {bead, sizeof bead}, {track, sizeof track},
        {rim_tl, sizeof rim_tl}, {rim_tr, sizeof rim_tr},
        {rim_bl, sizeof rim_bl}, {rim_br, sizeof rim_br}, {crown, sizeof crown}
    };
    if (i < 0 || i >= BM_ART_COUNT) return NULL;
    unsigned w = 0, h = 0;
    uint8_t *pixels = bm_decode_picture(images[i].data, images[i].length, &w, &h);
#ifdef __linux__
    bm_retire_source(images[i].data, images[i].length);
#endif
    if (w == bm_art_size(i) && h == w) return pixels;
    free(pixels);
    return NULL;
}
