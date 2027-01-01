#include <assert.h>
#include "windows_draw.c"

HWND bm_hwnd;
int bm_dpi = 96;
bool bm_contrast, bm_mica;
void bm_backdrop(bool dark, bool solid) { (void)dark; (void)solid; }
void bm_signal_window(void) {}
uint8_t *bm_take_preview(unsigned *w, unsigned *h) { (void)w; (void)h; return NULL; }
uint8_t *bm_take_picture(unsigned *w, unsigned *h) { (void)w; (void)h; return NULL; }

static void check_label(const char *text, int size, int weight, int expected_scale) {
    int scale;
    HFONT font = face(size, weight, &scale);
    assert(font && scale == expected_scale);
    HGDIOBJ prev = SelectObject(canvas.dc, font);
    SIZE extent;
    assert(GetTextExtentPoint32A(canvas.dc, text, (int)strlen(text), &extent));
    SelectObject(canvas.dc, prev);
    int64_t width = bm_measure((Bytes)text, strlen(text), size, weight);
    assert((width - 1) * bm_dpi * scale < extent.cx * 96);
    assert(width * bm_dpi * scale >= extent.cx * 96);
    for (int align = 0; align < 3; ++align) {
        fill(canvas.pixels, canvas.w * canvas.h, 0);
        bm_clip(0, 0, -1, -1);
        bm_text((Bytes)text, strlen(text), 10, 40, width + 40, size, weight, 0xffffff, align);
        int first = canvas.w, last = -1, partial = 0;
        for (int y = 0; y < canvas.h; ++y) for (int x = 0; x < canvas.w; ++x) {
            uint32_t p = canvas.pixels[y * canvas.w + x];
            if (!p) continue;
            assert(p == (p & 255) * 0x01010101u);
            if (p != 0xffffffffu) ++partial;
            first = lesser(first, x);
            last = greater(last, x);
        }
        int start = px(10 + 20 * align);
        assert(first >= start - 2 && first <= start + px(5));
        assert(last >= start + px(width) - px(8) && last < start + px(width) + 2);
        if (scale == 2) assert(partial > 0);
    }
    fill(canvas.pixels, canvas.w * canvas.h, 0);
    bm_clip(14, 35, 21, 10);
    bm_text((Bytes)text, strlen(text), 10, 40, 32, size, weight, 0xffffff, 0);
    int ink = 0;
    for (int y = 0; y < canvas.h; ++y) for (int x = 0; x < canvas.w; ++x) {
        if (!canvas.pixels[y * canvas.w + x]) continue;
        assert(x >= clip.left && x < clip.right && y >= clip.top && y < clip.bottom);
        ++ink;
    }
    assert(ink > 0);
}

static void exact_width(void) {
    for (int size = 11; size <= 14; ++size) {
        for (char c = 'a'; c <= 'z'; ++c) {
            char text[] = {'M', 'a', 'i', 'l', ' ', c, 0};
            int64_t logical_width = bm_measure((Bytes)text, 6, size, 430);
            int scale;
            HGDIOBJ prev = SelectObject(canvas.dc, face(size, 430, &scale));
            SIZE extent;
            assert(GetTextExtentPoint32A(canvas.dc, text, 6, &extent));
            SelectObject(canvas.dc, prev);
            for (int x = 1; x <= 4; ++x) {
                int span = px(x + logical_width) - px(x);
                assert(span * scale >= extent.cx);
                bm_clip(0, 0, -1, -1);
                fill(canvas.pixels, canvas.w * canvas.h, 0);
                bm_text((Bytes)text, 6, x, 20, logical_width, size, 430, 0xffffff, 0);
                bm_text((Bytes)text, 6, x, 60, logical_width + 10, size, 430, 0xffffff, 0);
                for (int y = -px(12); y <= px(12); ++y) {
                    const uint32_t *a = canvas.pixels + (px(20) + y) * canvas.w + px(x);
                    const uint32_t *b = canvas.pixels + (px(60) + y) * canvas.w + px(x);
                    assert(!memcmp(a, b, span * sizeof(*a)));
                }
            }
        }
    }
}

int main(void) {
    const int dpis[] = {96, 120, 144, 192, 96};
    for (size_t i = 0; i < sizeof(dpis) / sizeof(*dpis); ++i) {
        bm_dpi = dpis[i];
        assert(allocate(&canvas, px(500), px(80)));
        check_label("Set up Google", 22, 610, bm_dpi == 96 ? 2 : 1);
        check_label("Enable Google APIs", 14, 570, bm_dpi < 192 ? 2 : 1);
        check_label("Gmail, Calendar and People in one step.", 12, 430, bm_dpi < 192 ? 2 : 1);
        check_label("Enter manually", 14, 540, bm_dpi < 192 ? 2 : 1);
        check_label("123456", 14, 0, 1);
        if (bm_dpi == 120 || bm_dpi == 144) exact_width();
        printf("Windows text: %d dpi passed\n", bm_dpi);
    }
    bm_free_drawing();
    return 0;
}
