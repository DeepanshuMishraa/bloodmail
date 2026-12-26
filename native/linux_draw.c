// XRender keeps the double buffer and glyph surfaces in the compositor.
// No per-frame CPU bitmap, GPU runtime, web view or animation timer.
#include "linux.h"
#include "bitmaps.h"
#include "fonts.h"
#include <fontconfig/fcfreetype.h>
#include <math.h>

#define D desktop.display
#define S desktop.scale
static Picture corners[97], masks[sizeof(bitmaps)/sizeof(*bitmaps)][2];
static FT_Library library;
// Xft caches its last active size by font handle. Sharing a mutable face
// across sizes lets a cache miss rasterize letters at a previous label's
// pixel size. All faces borrow the same read-only font bytes.
static FT_Face outlines[49][BM_FONT_COUNT];
static XftFont *faces[49][BM_FONT_COUNT];
static XftFont *fallback[49];
static uint32_t last_ink;
static int last_alpha;
static Picture last_fill;

static XRenderColor rgba(uint32_t rgb, unsigned alpha) {
    unsigned a = alpha * 257;
    return (XRenderColor){ ((rgb >> 16) & 255) * a / 255, ((rgb >> 8) & 255) * a / 255,
                          (rgb & 255) * a / 255, a };
}

static Picture solid(uint32_t color, int alpha) {
    if (!last_fill || last_ink != color || last_alpha != alpha) {
        if (last_fill) XRenderFreePicture(D, last_fill);
        XRenderColor tint = rgba(color, alpha);
        last_fill = XRenderCreateSolidFill(D, &tint);
        last_ink = color;
        last_alpha = alpha;
    }
    return last_fill;
}

static Picture picture(const uint8_t *bytes, int size, int channels) {
    const int depth = channels * 8;
    Pixmap map = XCreatePixmap(D, desktop.window, size, size, depth);
    XImage *image = XCreateImage(D, desktop.visual, depth, ZPixmap, 0,
        (char *)bytes, size, size, 8, size * channels);
    GC gc = XCreateGC(D, map, 0, NULL);
    XPutImage(D, map, gc, image, 0, 0, 0, 0, size, size);
    image->data = NULL;
    XDestroyImage(image);
    XFreeGC(D, gc);
    XRenderPictFormat *format = XRenderFindStandardFormat(D, channels == 1 ? PictStandardA8 : PictStandardARGB32);
    Picture result = XRenderCreatePicture(D, map, format, 0, NULL);
    XFreePixmap(D, map);
    return result;
}

void bm_allocate(int width, int height) {
    if (desktop.pixels && width == desktop.width && height == desktop.height) return;
    if (desktop.draw) XftDrawDestroy(desktop.draw);
    if (desktop.pixels) XFreePixmap(D, desktop.pixels);
    desktop.width = width;
    desktop.height = height;
    desktop.pixels = XCreatePixmap(D, desktop.window, width, height, desktop.depth);
    desktop.draw = XftDrawCreate(D, desktop.pixels, desktop.visual, desktop.colors);
    desktop.canvas = XftDrawPicture(desktop.draw);
    if (!desktop.gc) {
        XGCValues opts = {0};
        opts.graphics_exposures = False;
        desktop.gc = XCreateGC(D, desktop.pixels, GCGraphicsExposures, &opts);
    }
}

void bm_begin(int64_t dark, uint32_t color, int64_t opaque) {
    XftDrawSetClip(desktop.draw, NULL);
    int alpha = desktop.argb && !opaque ? (dark ? 214 : 235) : 255;
    XRenderColor ink = rgba(color, alpha);
    XRenderFillRectangle(D, PictOpSrc, desktop.canvas, &ink, 0, 0, desktop.width, desktop.height);
}

void bm_end(void) {
    XCopyArea(D, desktop.pixels, desktop.window, desktop.gc, 0, 0, desktop.width, desktop.height, 0, 0);
    XFlush(D);
}

void bm_clip(int64_t x, int64_t y, int64_t w, int64_t h) {
    if (w < 0) { XftDrawSetClip(desktop.draw, NULL); return; }
    XRectangle rect = { x * S, y * S, w * S, h * S };
    XftDrawSetClipRectangles(desktop.draw, 0, 0, &rect, 1);
}

static Picture disc(int radius) {
    if (corners[radius]) return corners[radius];
    int size = 2 * radius;
    uint8_t alpha[192 * 192];
    for (int j = 0; j < size; ++j) {
        for (int i = 0; i < size; ++i) {
            double x = i + .5 - radius, y = j + .5 - radius;
            double f = radius + .5 - sqrt(x*x + y*y);
            alpha[j * size + i] = f <= 0 ? 0 : f >= 1 ? 255 : (uint8_t)(255 * f + .5);
        }
    }
    return corners[radius] = picture(alpha, size, 1);
}

void bm_rect(int64_t x, int64_t y, int64_t w, int64_t h, int64_t r, uint32_t color, int64_t alpha) {
    if (w <= 0 || h <= 0 || !alpha) return;
    x *= S; y *= S; w *= S; h *= S; r *= S;
    if (r > w / 2) r = w / 2;
    if (r > h / 2) r = h / 2;
    if (r > 96) r = 96;
    XRenderColor ink = rgba(color, (unsigned)alpha);
    int op = alpha == 255 ? PictOpSrc : PictOpOver;
    if (r <= 0) { XRenderFillRectangle(D, op, desktop.canvas, &ink, x, y, w, h); return; }
    XRectangle pieces[3] = { {x + r, y, w - 2*r, h}, {x, y + r, r, h - 2*r}, {x+w-r, y+r, r, h - 2*r} };
    XRenderFillRectangles(D, op, desktop.canvas, &ink, pieces, 3);
    Picture mask = disc((int)r), source = solid(color, (int)alpha);
    for (int j = 0; j <= 1; j++) for (int i = 0; i <= 1; i++)
        XRenderComposite(D, PictOpOver, source, mask, desktop.canvas, 0, 0, i*r, j*r,
                         x + i*(w-r), y + j*(h-r), r, r);
}

void bm_icon(SLICE(name), int64_t x, int64_t y, int64_t size, uint32_t color) {
    const Bitmap *b = bm_bitmap(name, name_len);
    if (!b || size < 1) return;
    size *= S;
    int high = size > b->size;
    int original = b->size * (1 + high);
    Picture *slot = &masks[b - bitmaps][high];
    if (!*slot) *slot = picture(high ? b->two : b->one, original, b->channels);
    Picture pix = *slot;
    XFixed k = XDoubleToFixed((double)original / size);
    XTransform transform = {{{k,0,0},{0,k,0},{0,0,XDoubleToFixed(1)}}};
    XRenderSetPictureTransform(D, pix, &transform);
    XRenderSetPictureFilter(D, pix, FilterBilinear, NULL, 0);
    Picture src = b->channels == 1 ? solid(color, 255) : pix;
    XRenderComposite(D, PictOpOver, src, b->channels == 1 ? pix : None,
                     desktop.canvas, 0, 0, 0, 0, x*S, y*S, size, size);
}

static XftFont *embedded(int size, int style) {
    if (!library && FT_Init_FreeType(&library)) return NULL;
    FT_Face *slot = &outlines[size][style];
    if (!*slot && FT_New_Memory_Face(library, bm_fonts[style].bytes,
            (FT_Long)bm_fonts[style].length, 0, slot)) return NULL;
    FcPattern *pattern = FcPatternCreate();
    FcPatternAddFTFace(pattern, FC_FT_FACE, *slot);
    FcPatternAddDouble(pattern, FC_PIXEL_SIZE, (double)(size * S));
    FcPatternAddBool(pattern, FC_ANTIALIAS, FcTrue);
    FcPatternAddInteger(pattern, FC_HINT_STYLE, FC_HINT_SLIGHT);
    XftDefaultSubstitute(D, desktop.screen, pattern);
    XftFont *result = XftFontOpenPattern(D, pattern);
    if (!result) FcPatternDestroy(pattern);
    return result;
}

static XftFont *face(int size, int weight) {
    if (size > 48 || size < 1) size = 14;
    int style = bm_style(weight);
    XftFont **f = &faces[size][style];
    if (!*f) {
        *f = embedded(size, style);
        if (!*f) *f = XftFontOpen(D, desktop.screen, FC_FAMILY, FcTypeString,
            style == BM_MONO ? "monospace" : "sans", FC_PIXEL_SIZE, FcTypeDouble, (double)(size*S), NULL);
    }
    return *f;
}

// ASCII rows take a single Xft call. Split other scripts only for missing
// glyphs, querying Fontconfig lazily for the requested code point.
static int run(XftFont *font, const uint8_t *s, int len, XftColor *color, int x, int base) {
    if (!len || !font) return 0;
    XGlyphInfo info;
    XftTextExtentsUtf8(D, font, s, len, &info);
    if (color) XftDrawStringUtf8(desktop.draw, color, font, x, base, s, len);
    return info.xOff;
}

static int width(XftFont *f, int size, const uint8_t *s, int n, XftColor *ink, int x, int y) {
    int w = 0, begin = 0;
    for (int i = 0; i < n;) {
        if (s[i] < 128) { ++i; continue; }
        FcChar32 scalar;
        int length = FcUtf8ToUcs4(s + i, &scalar, n - i);
        if (length <= 0) break;
        if (!XftCharExists(D, f, scalar) && size >= 1 && size <= 48) {
            XftFont **other = &fallback[size];
            if (!*other || !XftCharExists(D, *other, scalar)) {
                if (*other) XftFontClose(D, *other);
                FcCharSet *set = FcCharSetCreate();
                FcCharSetAddChar(set, scalar);
                *other = XftFontOpen(D, desktop.screen, FC_CHARSET, FcTypeCharSet, set,
                    FC_PIXEL_SIZE, FcTypeDouble, (double)(size*S), FC_SCALABLE, FcTypeBool, FcTrue, NULL);
                FcCharSetDestroy(set);
            }
            w += run(f, s + begin, i - begin, ink, x + w, y);
            w += run(*other ? *other : f, s + i, length, ink, x + w, y);
            begin = i + length;
        }
        i += length;
    }
    return w + run(f, s + begin, n - begin, ink, x + w, y);
}

int64_t bm_measure(SLICE(text), int64_t size, int64_t weight) {
    if (!text_len) return 0;
    XftFont *f = face(size, weight);
    return (width(f, size, text, (int)text_len, NULL, 0, 0) + S - 1) / S;
}

void bm_text(SLICE(text), int64_t x, int64_t y, int64_t w, int64_t size, int64_t weight, uint32_t color, int64_t align) {
    if (w <= 0 || !text_len) return;
    x *= S; y *= S; w *= S;
    XftFont *f = face(size, weight);
    if (!f) return;
    XftColor tint = { .pixel = color | 0xff000000, .color = rgba(color, 255) };
    int n = (int)text_len;
    bool clipped = false;
    if (n > 2048) { n = 2048; while (n && (text[n] & 192) == 128) --n; clipped = true; }
    int length = width(f, size, text, n, NULL, 0, 0);
    const uint8_t dots[] = "…";
    if (length > w || clipped) {
        clipped = true;
        int tail = run(f, dots, 3, NULL, 0, 0);
        if (tail > w) return;
        int lo = 0, hi = n;
        while (lo < hi) {
            int m = (lo + hi + 1) / 2;
            int edge = m;
            while (edge < n && (text[edge] & 192) == 128) ++edge;
            if (width(f, size, text, edge, NULL, 0, 0) + tail <= w) lo = edge;
            else hi = m - 1;
        }
        n = lo;
        length = width(f, size, text, n, NULL, 0, 0) + tail;
    }
    if (align == 1) x += (w - length) / 2;
    if (align == 2) x += w - length;
    int baseline = (int)y + (f->ascent - f->descent + 1) / 2;
    int dx = width(f, size, text, n, &tint, (int)x, baseline);
    if (clipped) run(f, dots, 3, &tint, (int)x + dx, baseline);
}

int32_t bm_glass(int64_t x, int64_t y, int64_t w, int64_t h, int64_t r) {
    (void)x; (void)y; (void)w; (void)h; (void)r;
    return 0; // Use the shared contrast-aware surface on X11.
}
void bm_seal(void) {}

void bm_dispose_fonts(void) {
    for (int s = 0; s <= 48; ++s) {
        for (int i = 0; i < BM_FONT_COUNT; ++i) if (faces[s][i]) XftFontClose(D, faces[s][i]);
        if (fallback[s]) XftFontClose(D, fallback[s]);
    }
}

void bm_dispose_outlines(void) {
    for (int s = 0; s <= 48; ++s) {
        for (int i = 0; i < BM_FONT_COUNT; ++i) if (outlines[s][i]) FT_Done_Face(outlines[s][i]);
    }
    if (library) FT_Done_FreeType(library);
}
