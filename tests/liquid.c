#include <assert.h>
#include "liquid.h"

static void check_premultiplied(const uint32_t *pixels) {
    unsigned used = 0;
    for (int i = 0; i < FLOW_N * FLOW_N; ++i) {
        uint32_t p = pixels[i], a = p >> 24;
        assert((p & 255) <= a && ((p >> 8) & 255) <= a && ((p >> 16) & 255) <= a);
        used += a > 0;
    }
    assert(used > FLOW_N * FLOW_N / 20 && used < FLOW_N * FLOW_N / 2);
}

int main(void) {
    const size_t size = FLOW_N * FLOW_N * sizeof(uint32_t);
    uint32_t *start = malloc(size), *frame = malloc(size);
    assert(start && frame);
    assert(!bm_render_flow(-1, 0, 0, 0, frame));
    assert(!bm_render_flow(4, 0, 0, 0, frame));
    for (int i = 0; i < 4; ++i) {
        assert(bm_render_flow(i, 0, 0, 0, start));
        check_premultiplied(start);
        assert(bm_render_flow(i, 2500, 26000, 175, frame));
        check_premultiplied(frame);
        unsigned changes = 0;
        for (int j = 0; j < FLOW_N * FLOW_N; ++j) changes += start[j] != frame[j];
        assert(changes > FLOW_N * FLOW_N / 20);
        assert(bm_render_flow(i, 4700, -4000, 995, frame));
        check_premultiplied(frame);
        assert(bm_render_flow(i, 0, 0, 0, frame));
        assert(!memcmp(start, frame, size));
        // A midpoint must update even if the light solver is sharing the
        // next sample. Check all four channels, including moving silhouettes.
        assert(bm_render_flow(i, 1000, 13000, 0, start));
        uint32_t *end = malloc(size);
        assert(end && bm_render_flow(i, 1066, 14100, 15, end));
        assert(bm_interpolate_flow(i, 950, 1000, 13000, 0, frame));
        assert(!memcmp(start, frame, size));
        assert(bm_interpolate_flow(i, 1000, 1066, 14100, 15, frame));
        assert(!memcmp(start, frame, size));
        assert(bm_interpolate_flow(i, 1033, 1066, 14100, 15, frame));
        check_premultiplied(frame);
        for (int j = 0; j < FLOW_N * FLOW_N; ++j) {
            uint32_t expected = (start[j] | end[j]) - (((start[j] ^ end[j]) & 0xfefefefeu) >> 1);
            assert(frame[j] == expected);
        }
        assert(bm_interpolate_flow(i, 1066, 1066, 14100, 15, frame));
        assert(!memcmp(end, frame, size));
        assert(bm_interpolate_flow(i, 0, 0, 0, 0, frame));
        assert(!volumes[i].samples[0].pixels && !volumes[i].samples[1].pixels);
        free(end);
    }
    bm_release_flow();
    assert(!lit && !light_table);
    for (int i = 0; i < 4; ++i) assert(!volumes[i].map && !volumes[i].stamp);
    free(start);
    free(frame);
    return 0;
}
