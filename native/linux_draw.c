// XRender keeps the double buffer and glyph surfaces in the compositor.
// No per-frame CPU bitmap, GPU runtime, web view or animation timer.
#include "linux.h"
#include "pixels.h"
#include "liquid.h"
#include "fonts.h"
#include <dlfcn.h>
#include <string.h>
#ifdef BM_GZIP_FONTS
#include <sys/mman.h>
#include <unistd.h>
#include <zlib.h>
#endif

#define D desktop.display
#define S (desktop.scale / 100.0)
static Picture corners[97], masks[sizeof(bitmaps)/sizeof(*bitmaps)][2];
static FT_Library library;
static int mask_size[sizeof(bitmaps)/sizeof(*bitmaps)][2];
static XftDraw *text_draw;
static XftFont *fallback[2][49];
static FcChar32 last_query[2][49];
static XRectangle clip;
static bool clipping;
static bool clip_empty;
// The framebuffer keeps the last completed frame between paints. A damage
// region restricts every draw and the final copy to just the changed pane.
static bool canvas_valid, damage_pending, partial_base, base_partial;
static XRectangle damage_rect, base_clip, drawn_area;

static bool intersects(const XRectangle *a, int x, int y, int w, int h) {
    return x < a->x + a->width && x + w > a->x &&
           y < a->y + a->height && y + h > a->y;
}

static bool clipped_out(int x, int y, int w, int h) {
    if (clip_empty) return true;
    if (!clipping) return false;
    return !intersects(&clip, x, y, w, h);
}

static XRectangle intersect_rect(XRectangle a, XRectangle b) {
    int x0 = a.x > b.x ? a.x : b.x;
    int y0 = a.y > b.y ? a.y : b.y;
    int x1 = a.x + a.width < b.x + b.width ? a.x + a.width : b.x + b.width;
    int y1 = a.y + a.height < b.y + b.height ? a.y + a.height : b.y + b.height;
    if (x1 <= x0 || y1 <= y0) return (XRectangle){0, 0, 0, 0};
    return (XRectangle){x0, y0, x1 - x0, y1 - y0};
}

// Small colour cache: UI text alternates between a few palette colours on
// every frame, so keeping one fill would recreate XRender pictures constantly.
#define SOLID_SLOTS 64
typedef struct { uint32_t color; int alpha; Picture picture; } SolidSlot;
static SolidSlot solid_slots[SOLID_SLOTS];
static uint32_t font_generation = 1;

// Xft and its Fontconfig dependencies are used only for scripts outside
// Allo and Geist Mono. Loading them on the first miss also keeps headless
// MCP sessions and the normal inbox independent of the system font cache.
#define FONT_API(X) \
    X(XftDrawDestroy) \
    X(XftDrawSetClip) \
    X(XftDrawSetClipRectangles) \
    X(XftCharExists) \
    X(XftFontClose) \
    X(FcCharSetCreate) \
    X(FcCharSetAddChar) \
    X(XftFontOpen) \
    X(FcCharSetDestroy) \
    X(XftTextExtents32) \
    X(XftDrawCreate) \
    X(XftDrawString32)
#define DECLARE(name) __typeof__(&name) name;
static struct { FONT_API(DECLARE) } system_fonts;
#undef DECLARE

static void clear_clip(void) {
    XRenderPictureAttributes attrs = { .clip_mask = None };
    XRenderChangePicture(D, desktop.canvas, CPClipMask, &attrs);
    if (text_draw) system_fonts.XftDrawSetClip(text_draw, NULL);
}

static void apply_clip(void) {
    if (!clipping && !clip_empty) { clear_clip(); return; }
    XRectangle area = clip_empty ? (XRectangle){desktop.width, desktop.height, 1, 1} : clip;
    XRenderSetPictureClipRectangles(D, desktop.canvas, 0, 0, &area, 1);
    if (text_draw) system_fonts.XftDrawSetClipRectangles(text_draw, 0, 0, &area, 1);
}


static bool load_system_fonts(void) {
    static bool attempted, loaded;
    if (attempted) return loaded;
    attempted = true;
    void *lib = dlopen("libXft.so.2", RTLD_LOCAL | RTLD_NOW);
    if (!lib) return false;
#define RESOLVE(name) if (!(system_fonts.name = dlsym(lib, #name))) { dlclose(lib); return false; }
    FONT_API(RESOLVE)
#undef RESOLVE
    loaded = true;
    return true;
}
#undef FONT_API

static XRenderColor rgba(uint32_t rgb, unsigned alpha) {
    unsigned a = alpha * 257;
    return (XRenderColor){ ((rgb >> 16) & 255) * a / 255, ((rgb >> 8) & 255) * a / 255,
                          (rgb & 255) * a / 255, a };
}

static Picture solid(uint32_t color, int alpha) {
    uint32_t hash = color * 0x9e3779b1u ^ (uint32_t)alpha * 0x85ebca6bu;
    SolidSlot *slot = &solid_slots[(hash >> 26) & (SOLID_SLOTS - 1)];
    if (slot->picture && slot->color == color && slot->alpha == alpha) return slot->picture;
    if (slot->picture) XRenderFreePicture(D, slot->picture);
    XRenderColor tint = rgba(color, alpha);
    slot->picture = XRenderCreateSolidFill(D, &tint);
    slot->color = color;
    slot->alpha = alpha;
    return slot->picture;
}

static Picture rect_picture(const uint8_t *bytes, int w, int h, int channels) {
    const int depth = channels * 8;
    Pixmap map = XCreatePixmap(D, desktop.window, w, h, depth);
    XImage *image = XCreateImage(D, desktop.visual, depth, ZPixmap, 0,
        (char *)bytes, w, h, 8, w * channels);
    if (!image) { XFreePixmap(D, map); return None; }
    GC gc = XCreateGC(D, map, 0, NULL);
    XPutImage(D, map, gc, image, 0, 0, 0, 0, w, h);
    image->data = NULL;
    XDestroyImage(image);
    XFreeGC(D, gc);
    XRenderPictFormat *format = XRenderFindStandardFormat(D, channels == 1 ? PictStandardA8 : PictStandardARGB32);
    Picture result = XRenderCreatePicture(D, map, format, 0, NULL);
    XFreePixmap(D, map);
    return result;
}

static Picture picture(const uint8_t *bytes, int size, int channels) {
    return rect_picture(bytes, size, size, channels);
}

void bm_allocate(int width, int height) {
    if (desktop.pixels && width == desktop.width && height == desktop.height) return;
    if (text_draw) { system_fonts.XftDrawDestroy(text_draw); text_draw = NULL; }
    if (desktop.canvas) XRenderFreePicture(D, desktop.canvas);
    clipping = false;
    clip_empty = false;
    canvas_valid = false;
    damage_pending = false;
    partial_base = false;
    base_partial = false;
    if (desktop.pixels) XFreePixmap(D, desktop.pixels);
    desktop.width = width;
    desktop.height = height;
    desktop.pixels = XCreatePixmap(D, desktop.window, width, height, desktop.depth);
    desktop.canvas = XRenderCreatePicture(D, desktop.pixels,
        XRenderFindVisualFormat(D, desktop.visual), 0, NULL);
    if (!desktop.gc) {
        XGCValues opts = {0};
        opts.graphics_exposures = False;
        desktop.gc = XCreateGC(D, desktop.pixels, GCGraphicsExposures, &opts);
    }
}

static Picture welcome[BM_ART_SURFACES];
static BMArtFrame art_frames[BM_ART_SURFACES];
static InkSpan corner_spans[4][BM_CORNER_SIDE];
static unsigned welcome_used;

void bm_damage(int64_t x, int64_t y, int64_t w, int64_t h) {
    if (w <= 0 || h <= 0) { damage_pending = false; return; }
    int px = bm_px(x), py = bm_px(y), pw = bm_span(x, w), ph = bm_span(y, h);
    int x1 = px + pw, y1 = py + ph;
    if (px < 0) px = 0;
    if (py < 0) py = 0;
    if (x1 > desktop.width) x1 = desktop.width;
    if (y1 > desktop.height) y1 = desktop.height;
    if (x1 <= px || y1 <= py) { damage_pending = false; return; }
    damage_rect = (XRectangle){px, py, x1 - px, y1 - py};
    damage_pending = true;
}

int32_t bm_begin(int64_t dark, uint32_t color, int64_t opaque, int32_t intermediate) {
    (void)intermediate;
    welcome_used = 0;
    partial_base = canvas_valid && damage_pending;
    damage_pending = false;
    if (partial_base) {
        base_clip = damage_rect;
        drawn_area = damage_rect;
    } else {
        base_clip = (XRectangle){0, 0, desktop.width, desktop.height};
        drawn_area = base_clip;
    }
    base_partial = partial_base;
    clip = base_clip;
    clipping = partial_base;
    clip_empty = false;
    clear_clip();
    int alpha = desktop.argb && !opaque ? (dark ? 214 : 235) : 255;
    XRenderColor ink = rgba(color, alpha);
    XRenderFillRectangle(D, PictOpSrc, desktop.canvas, &ink,
        drawn_area.x, drawn_area.y, drawn_area.width, drawn_area.height);
    if (partial_base) apply_clip();
    return desktop.argb && !opaque;
}

void bm_restore(void) {
    if (!desktop.pixels) return;
    XCopyArea(D, desktop.pixels, desktop.window, desktop.gc, 0, 0, desktop.width, desktop.height, 0, 0);
    XFlush(D);
}

void bm_end(void) {
    for (int i = 0; i < BM_ART_SURFACES; ++i) {
        if (welcome[i] && !(welcome_used & (1u << i))) {
            XRenderFreePicture(D, welcome[i]);
            welcome[i] = None;
        }
    }
    if (drawn_area.width > 0 && drawn_area.height > 0) {
        XCopyArea(D, desktop.pixels, desktop.window, desktop.gc,
            drawn_area.x, drawn_area.y, drawn_area.width, drawn_area.height,
            drawn_area.x, drawn_area.y);
    }
    canvas_valid = true;
    XFlush(D);
}

void bm_clip(int64_t x, int64_t y, int64_t w, int64_t h) {
    if (w < 0) {
        if (!base_partial && !clipping && !clip_empty) return;
        clip = base_clip;
        clipping = base_partial;
        clip_empty = false;
        apply_clip();
        return;
    }
    XRectangle r = (XRectangle){bm_px(x), bm_px(y), bm_span(x, w), bm_span(y, h)};
    if (base_partial) r = intersect_rect(base_clip, r);
    if (r.width <= 0 || r.height <= 0) {
        clipping = true;
        clip_empty = true;
        clip = base_clip;
        apply_clip();
        return;
    }
    clipping = true;
    clip_empty = false;
    clip = r;
    apply_clip();
}

static Picture disc(int radius) {
    if (corners[radius]) return corners[radius];
    int size = 2 * radius;
    uint8_t alpha[192 * 192];
    const double edge = (double)radius * radius;
    for (int j = 0; j < size; ++j) {
        for (int i = 0; i < size; ++i) {
            unsigned hits = 0;
            for (int sy = 0; sy < 4; ++sy) {
                double y = j + (sy + .5) / 4.0 - radius;
                for (int sx = 0; sx < 4; ++sx) {
                    double x = i + (sx + .5) / 4.0 - radius;
                    if (x * x + y * y <= edge) ++hits;
                }
            }
            alpha[j * size + i] = (uint8_t)((hits * 255 + 8) / 16);
        }
    }
    return corners[radius] = picture(alpha, size, 1);
}

void bm_rect(int64_t x, int64_t y, int64_t w, int64_t h, int64_t r, uint32_t color, int64_t alpha) {
    if (w <= 0 || h <= 0 || !alpha) return;
    w = bm_span(x, w); h = bm_span(y, h);
    x = bm_px(x); y = bm_px(y); r = bm_px(r);
    if (clipped_out((int)x, (int)y, (int)w, (int)h)) return;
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

// Gradient faces use an 8x8 ordered dither so the shallow button ramps do
// not quantise into visible bands. The small pixel maps are cached by their
// exact finish; a new hover frame adds at most one map and evicts the oldest.
#define GRADIENT_SLOTS 96
typedef struct {
    int w, h, r;
    uint32_t top, shoulder, middle, bottom;
    Picture picture;
} GradientSlot;
static GradientSlot gradients[GRADIENT_SLOTS];
static unsigned gradient_clock;

static const uint8_t bayer8[8][8] = {
    {  0, 32,  8, 40,  2, 34, 10, 42 },
    { 48, 16, 56, 24, 50, 18, 58, 26 },
    { 12, 44,  4, 36, 14, 46,  6, 38 },
    { 60, 28, 52, 20, 62, 30, 54, 22 },
    {  3, 35, 11, 43,  1, 33,  9, 41 },
    { 51, 19, 59, 27, 49, 17, 57, 25 },
    { 15, 47,  7, 39, 13, 45,  5, 37 },
    { 63, 31, 55, 23, 61, 29, 53, 21 }
};

static uint8_t dithered(double value, int x, int y) {
    if (value <= 0) return 0;
    if (value >= 255) return 255;
    double threshold = (bayer8[y & 7][x & 7] + .5) / 64.0;
    int channel = (int)(value + threshold);
    return (uint8_t)(channel < 0 ? 0 : channel > 255 ? 255 : channel);
}

static void gradient_channels(uint32_t top, uint32_t shoulder, uint32_t middle,
    uint32_t bottom, double pos, double rgb[3]) {
    if (pos < 0) pos = 0;
    if (pos > 1) pos = 1;
    uint32_t a = top, b = bottom;
    double t;
    if (pos < 1.0 / 6.0) { a = top; b = shoulder; t = pos * 6.0; }
    else if (pos < .5) { a = shoulder; b = middle; t = (pos - 1.0 / 6.0) * 3.0; }
    else { a = middle; b = bottom; t = (pos - .5) * 2.0; }
    for (int c = 0; c < 3; ++c) {
        int shift = 16 - c * 8;
        double av = (double)((a >> shift) & 255), bv = (double)((b >> shift) & 255);
        rgb[c] = av + (bv - av) * t;
    }
}

static double gradient_coverage(int px, int py, int w, int h, int r) {
    if (r <= 0) return 1.0;
    double dx = px + .5 - w * .5;
    double dy = py + .5 - h * .5;
    double qx = (dx < 0 ? -dx : dx) - (w * .5 - r);
    double qy = (dy < 0 ? -dy : dy) - (h * .5 - r);
    double ax = qx > 0 ? qx : 0;
    double ay = qy > 0 ? qy : 0;
    double inner = qx > qy ? qx : qy;
    if (inner > 0) inner = 0;
    double distance = sqrt(ax * ax + ay * ay) + inner - r;
    double coverage = .5 - distance;
    return coverage <= 0 ? 0 : coverage >= 1 ? 1 : coverage;
}

static Picture gradient_picture(int w, int h, int r, uint32_t top, uint32_t shoulder,
    uint32_t middle, uint32_t bottom) {
    for (unsigned i = 0; i < GRADIENT_SLOTS; ++i) {
        GradientSlot *slot = &gradients[i];
        if (slot->picture && slot->w == w && slot->h == h && slot->r == r &&
            slot->top == top && slot->shoulder == shoulder && slot->middle == middle && slot->bottom == bottom)
            return slot->picture;
    }
    uint8_t *bytes = malloc((size_t)w * (size_t)h * 4u);
    if (!bytes) return None;
    for (int y = 0; y < h; ++y) {
        double rgb[3];
        gradient_channels(top, shoulder, middle, bottom, (y + .5) / h, rgb);
        for (int x = 0; x < w; ++x) {
            uint8_t *pixel = bytes + ((size_t)y * (size_t)w + (size_t)x) * 4u;
            double coverage = gradient_coverage(x, y, w, h, r);
            if (coverage <= 0) { pixel[0] = pixel[1] = pixel[2] = pixel[3] = 0; continue; }
            unsigned alpha = (unsigned)(coverage * 255.0 + .5);
            uint32_t red = dithered(rgb[0], x, y);
            uint32_t green = dithered(rgb[1], x, y);
            uint32_t blue = dithered(rgb[2], x, y);
            pixel[0] = (uint8_t)((blue * alpha + 127) / 255);
            pixel[1] = (uint8_t)((green * alpha + 127) / 255);
            pixel[2] = (uint8_t)((red * alpha + 127) / 255);
            pixel[3] = (uint8_t)alpha;
        }
    }
    Picture picture = rect_picture(bytes, w, h, 4);
    free(bytes);
    if (!picture) return None;
    GradientSlot *slot = &gradients[gradient_clock++ % GRADIENT_SLOTS];
    if (slot->picture) XRenderFreePicture(D, slot->picture);
    *slot = (GradientSlot){w, h, r, top, shoulder, middle, bottom, picture};
    return picture;
}

void bm_gradient(int64_t x, int64_t y, int64_t w, int64_t h, int64_t r, uint32_t top, uint32_t shoulder, uint32_t middle, uint32_t bottom) {
    if (w <= 0 || h <= 0) return;
    w = bm_span(x, w); h = bm_span(y, h);
    x = bm_px(x); y = bm_px(y); r = bm_px(r);
    if (clipped_out((int)x, (int)y, (int)w, (int)h)) return;
    if (r > w / 2) r = w / 2;
    if (r > h / 2) r = h / 2;
    if (r > 96) r = 96;
    if (r < 0) r = 0;
    Picture pixels = gradient_picture((int)w, (int)h, (int)r, top, shoulder, middle, bottom);
    if (pixels) {
        XRenderComposite(D, PictOpOver, pixels, None, desktop.canvas, 0, 0, 0, 0,
                         (int)x, (int)y, (unsigned)w, (unsigned)h);
        return;
    }
    XLinearGradient axis = {{0, 0}, {0, XDoubleToFixed(h)}};
    XFixed stops[] = {0, XDoubleToFixed(1.0 / 6), XDoubleToFixed(0.5), XDoubleToFixed(1)};
    XRenderColor colors[] = {rgba(top, 255), rgba(shoulder, 255), rgba(middle, 255), rgba(bottom, 255)};
    Picture source = XRenderCreateLinearGradient(D, &axis, stops, colors, 4);
    if (w > 2*r) XRenderComposite(D, PictOpSrc, source, None, desktop.canvas,
                                   0, 0, 0, 0, x+r, y, w-2*r, h);
    if (r) {
        Picture mask = disc((int)r);
        for (int i = 0; i < 2; ++i) {
            int side = x + i*(w-r);
            if (h > 2*r) XRenderComposite(D, PictOpSrc, source, None, desktop.canvas,
                                           0, r, 0, 0, side, y+r, r, h-2*r);
            for (int j = 0; j < 2; ++j)
                XRenderComposite(D, PictOpOver, source, mask, desktop.canvas,
                                 0, j*(h-r), i*r, j*r, side, y+j*(h-r), r, r);
        }
    }
    XRenderFreePicture(D, source);
}

#include "photo.h"
typedef Picture PhotoSurface;
static PhotoSurface photo_create(Bytes bytes) {
    Picture src = picture(bytes, BM_FACE, 4);
    if (src) XRenderSetPictureFilter(D, src, FilterBilinear, NULL, 0);
    return src;
}
static void photo_release(PhotoSurface image) { XRenderFreePicture(D, image); }
static void paint_art(Picture image, BMArtFrame frame, int side, int64_t x, int64_t y, int64_t size) {
    size = bm_px(size);
    int left = frame.x * size / side, top = frame.y * size / side;
    int right = ((frame.x + frame.w) * size + side - 1) / side;
    int bottom = ((frame.y + frame.h) * size + side - 1) / side;
    int dx = bm_px(x), dy = bm_px(y);
    if (clipped_out(dx + left, dy + top, right - left, bottom - top)) return;
    XFixed k = XDoubleToFixed((double)side / size);
    XTransform transform = {{{k,0,XDoubleToFixed(-frame.x)}, {0,k,XDoubleToFixed(-frame.y)}, {0,0,XDoubleToFixed(1)}}};
    XRenderSetPictureTransform(D, image, &transform);
    XRenderComposite(D, PictOpOver, image, None, desktop.canvas, left, top, 0, 0,
                     dx + left, dy + top, right - left, bottom - top);
}
static void paint_square(Picture image, int side, int64_t x, int64_t y, int64_t size) {
    paint_art(image, (BMArtFrame){0, 0, side, side}, side, x, y, size);
}
static Picture welcome_picture(int index) {
    if (!welcome[index]) {
        BMArtFrame *frame = &art_frames[index];
        uint8_t *pixels = bm_art_texture(index, frame);
        if (!pixels) return None;
        if (index >= BM_ART_TL && index <= BM_ART_BR)
            bm_corner_spans(pixels, corner_spans[index - BM_ART_TL]);
        welcome[index] = rect_picture(pixels, frame->w, frame->h, 4);
        free(pixels);
        if (!welcome[index]) return None;
        XRenderSetPictureFilter(D, welcome[index], FilterBilinear, NULL, 0);
    }
    welcome_used |= 1u << index;
    return welcome[index];
}

void bm_trail(int64_t x, int64_t y, int64_t w, int64_t h, int32_t edge, int32_t progress) {
    if (clip_empty) return;
    BMArtFrame visible = bm_trail_area((int)w, (int)h, edge, progress);
    if (!visible.w || !visible.h) return;
    int index = BM_ART_COUNT + edge;
    Picture src = welcome_picture(index);
    if (!src) return;
    BMArtFrame frame = art_frames[index];
    XFixed sx = XDoubleToFixed((double)frame.w/bm_span(x, w)), sy = XDoubleToFixed((double)frame.h/bm_span(y, h));
    XTransform transform = {{{sx,0,0}, {0,sy,0}, {0,0,XDoubleToFixed(1)}}};
    XRenderSetPictureTransform(D, src, &transform);
    int left = bm_px(x + visible.x), top = bm_px(y + visible.y);
    XRenderComposite(D, PictOpOver, src, None, desktop.canvas, left - bm_px(x), top - bm_px(y), 0, 0,
                     left, top, bm_span(x + visible.x, visible.w), bm_span(y + visible.y, visible.h));
}

void bm_spill(int32_t corner, int64_t x, int64_t y, int64_t side,
              uint64_t time_ms, int32_t stretch, int32_t impact) {
    if (clip_empty || corner < 0 || corner >= 4 || side < FLOW_STEPS) return;
    Picture src = welcome_picture(BM_ART_TL + corner);
    if (!src) return;
    if (!time_ms) { paint_square(src, BM_CORNER_SIDE, x, y, side); return; }
    BMFlow mesh = bm_flow(corner, bm_px(side), time_ms, stretch, impact);
    XFixed sx[FLOW_STEPS], tx[FLOW_STEPS];
    for (int i=0; i<FLOW_STEPS; ++i) {
        int w = mesh.screen[i+1] - mesh.screen[i];
        sx[i] = XDoubleToFixed(BM_CORNER_SIDE*(mesh.u[i+1]-mesh.u[i])/w);
        tx[i] = XDoubleToFixed(BM_CORNER_SIDE*mesh.u[i]);
    }
    for (int j=0; j<FLOW_STEPS; ++j) {
        int h = mesh.screen[j+1] - mesh.screen[j];
        XFixed sy = XDoubleToFixed(BM_CORNER_SIDE*(mesh.v[j+1]-mesh.v[j])/h);
        XFixed ty = XDoubleToFixed(BM_CORNER_SIDE*mesh.v[j]);
        int top = (int)(mesh.v[j]*BM_CORNER_SIDE) - 1;
        if (top < 0) top = 0;
        int bottom = (int)(mesh.v[j+1]*BM_CORNER_SIDE) + 2;
        InkSpan ink = {BM_CORNER_SIDE, 0};
        for (int row = top; row < bottom && row < BM_CORNER_SIDE; ++row) {
            InkSpan span = corner_spans[corner][row];
            if (span.begin < ink.begin) ink.begin = span.begin;
            if (span.end > ink.end) ink.end = span.end;
        }
        if (ink.begin >= ink.end) continue;
        for (int i=0; i<FLOW_STEPS; ++i) {
            if (BM_CORNER_SIDE*mesh.u[i+1] < ink.begin - 1 || BM_CORNER_SIDE*mesh.u[i] > ink.end + 1) continue;
            int w = mesh.screen[i+1] - mesh.screen[i];
            XTransform transform = {{{sx[i],0,tx[i]}, {0,sy,ty}, {0,0,XDoubleToFixed(1)}}};
            XRenderSetPictureTransform(D, src, &transform);
            XRenderComposite(D, PictOpOver, src, None, desktop.canvas, 0, 0, 0, 0,
                bm_px(x)+mesh.screen[i], bm_px(y)+mesh.screen[j], w, h);
        }
    }
}

static void photo_paint(PhotoSurface image, int32_t key, int64_t x, int64_t y, int64_t size) {
    (void)key;
    paint_square(image, BM_FACE, x, y, size);
}
#include "photo_cache.h"

static PhotoSurface picture_create(uint8_t *data, unsigned w, unsigned h) {
    Picture src = rect_picture(data, (int)w, (int)h, 4);
    bm_free_image(data, w, h);
    if (src) XRenderSetPictureFilter(D, src, FilterBilinear, NULL, 0);
    return src;
}
static void picture_release(PhotoSurface image, unsigned w, unsigned h) {
    (void)w; (void)h;
    photo_release(image);
}
static void picture_paint(PhotoSurface image, int32_t slot, unsigned sw, unsigned sh,
                          int64_t x, int64_t y, int64_t w, int64_t h) {
    (void)slot;
    w = bm_span(x, w); h = bm_span(y, h);
    if (clipped_out(bm_px(x), bm_px(y), (int)w, (int)h)) return;
    XFixed sx = XDoubleToFixed((double)sw / w), sy = XDoubleToFixed((double)sh / h);
    XTransform transform = {{{sx,0,0},{0,sy,0},{0,0,XDoubleToFixed(1)}}};
    XRenderSetPictureTransform(D, image, &transform);
    XRenderComposite(D, PictOpOver, image, None, desktop.canvas, 0, 0, 0, 0, bm_px(x), bm_px(y), w, h);
}
#include "picture_cache.h"

void bm_icon(SLICE(name), int64_t x, int64_t y, int64_t size, uint32_t color, double cosine, double sine) {
    if (clip_empty || size < 1) return;
    int ix = bm_px(x), iy = bm_px(y), isz = bm_px(size);
    if (clipped_out(ix, iy, isz, isz)) return;
    int index = bm_welcome_art(name, name_len);
    if (index >= 0) {
        if (size < 1) return;
        Picture src = welcome_picture(index);
        if (src) paint_art(src, art_frames[index], bm_art_size(index), x, y, size);
        return;
    }
    const Bitmap *b = bm_bitmap(name, name_len);
    if (!b || size < 1) return;
    size = bm_px(size);
    bool rotated = cosine != 1 || sine != 0;
    int high = rotated || size > b->size;
    int original = b->size * (1 + high);
    Picture *slot = &masks[b - bitmaps][high];
    int *last_size = &mask_size[b - bitmaps][high];
    if (!*slot) {
        uint8_t bytes[BM_ICON_CAPACITY];
        if (!bm_unpack(b, high, bytes, sizeof bytes)) return;
        *slot = picture(bytes, original, b->channels);
        *last_size = original;
        XRenderSetPictureFilter(D, *slot, FilterBilinear, NULL, 0);
    }
    Picture pix = *slot;
    if (rotated || *last_size != size) {
        // XRender maps destination pixel centers back to the source bitmap.
        double k = (double)original / size, a = k * cosine, bsin = k * sine;
        XTransform transform = {{
            {XDoubleToFixed(a), XDoubleToFixed(bsin), XDoubleToFixed((original - size*(a+bsin))/2)},
            {XDoubleToFixed(-bsin), XDoubleToFixed(a), XDoubleToFixed((original - size*(a-bsin))/2)},
            {0, 0, XDoubleToFixed(1)}
        }};
        XRenderSetPictureTransform(D, pix, &transform);
        *last_size = rotated ? 0 : (int)size;
    }
    Picture src = b->channels == 1 ? solid(color, 255) : pix;
    XRenderComposite(D, PictOpOver, src, b->channels == 1 ? pix : None,
                     desktop.canvas, 0, 0, 0, 0, bm_px(x), bm_px(y), size, size);
}

// An outline is shared by all sizes of one weight. Only a cache miss touches
// the mutable FreeType size. The server stores each raster at its own size,
// and the client retains one byte per advance, including zero-width marks.
typedef struct {
    FT_Face outline;
#ifdef BM_GZIP_FONTS
    uint8_t *bytes;
#endif
    unsigned short latin[256];
    int size_26_6;
} Outline;

typedef struct {
    Outline *source;
    GlyphSet set;
    uint8_t *advances;
    int size, baseline;
    bool italic;
} Face;

static Outline outlines[BM_FONT_SLOTS];
static Face faces[49][BM_FONT_SLOTS * 2];
#include "linux_fonts.h"

static int activate(Face *font) {
    Outline *source = font->source;
    int size = font->size * 64 * (D ? desktop.scale : 100) / 100;
    if (source->size_26_6 == size) return 1;
    if (FT_Set_Char_Size(source->outline, 0, size, 72, 72)) return 0;
    source->size_26_6 = size;
    return 1;
}

static bool load_outline(Outline *source, BMFont font) {
#ifdef BM_GZIP_FONTS
    // Only the four built-in files are accepted here. The gzip trailer
    // stores the original byte count in little-endian order. Verify both
    // that and the CRC before giving a face to FreeType.
    if (font.length < 18 || font.length > 512 * 1024) return false;
    Bytes end = font.bytes + font.length - 4;
    uint32_t length = end[0] | (uint32_t)end[1] << 8 | (uint32_t)end[2] << 16 | (uint32_t)end[3] << 24;
    if (!length || length > 512 * 1024) return false;
    uint8_t *bytes = malloc(length);
    if (!bytes) return false;
    z_stream gz = {.next_in = (Bytef *)font.bytes, .avail_in = (uInt)font.length,
                   .next_out = bytes, .avail_out = length};
    if (inflateInit2(&gz, MAX_WBITS + 16) != Z_OK) { free(bytes); return false; }
    int status = inflate(&gz, Z_FINISH);
    inflateEnd(&gz);
    if (status != Z_STREAM_END || gz.total_out != length || gz.avail_in ||
            FT_New_Memory_Face(library, bytes, length, 0, &source->outline)) {
        free(bytes);
        return false;
    }
    source->bytes = bytes;
    bm_retire_source(font.bytes, font.length);
    return true;
#else
    return !FT_New_Memory_Face(library, font.bytes, (FT_Long)font.length, 0, &source->outline);
#endif
}

static Face *face(int size, int weight) {
    if (size > 48 || size < 1) size = 14;
    int style = bm_face_slot(weight, bm_font_roles);
    bool italic = weight & BM_ITALIC;
    Face *f = &faces[size][style + (italic ? BM_FONT_SLOTS : 0)];
    if (f->advances && (!D || f->set)) return f;
    // A measurement before opening the window uses the same FreeType
    // metrics, with no X server glyph cache. Rebuild at the display scale.
    free(f->advances);
    f->advances = NULL;
    if (!library && FT_Init_FreeType(&library)) return NULL;
    Outline *source = &outlines[style];
    if (!source->outline) {
        if (style < BM_FONT_COUNT) {
            if (!load_outline(source, bm_fonts[style])) return NULL;
            set_outline(source, source->outline);
        } else {
            int role = (style - BM_FONT_COUNT) / BM_VARIANTS;
            FT_Face ft = family_outline(selected_family[role], style - bm_first_face(role));
            if (ft) set_outline(source, ft);
            else source = &outlines[bm_first_face(role)];
        }
    }
    f->source = source;
    f->size = size;
    f->italic = italic;
    if (!activate(f)) return NULL;
    FT_Size_Metrics m = source->outline->size->metrics;
    f->baseline = (int)((m.ascender + m.descender + 64) / 128);
    f->advances = calloc(source->outline->num_glyphs, 1);
    if (!f->advances) return NULL;
    if (D) f->set = XRenderCreateGlyphSet(D, XRenderFindStandardFormat(D, PictStandardA8));
    return f;
}

static int rasterize(Face *f, unsigned short index) {
    FT_Face ft = f->source->outline;
    if (!activate(f)) return -1;
    FT_Matrix slant = {65536, 13930, 0, 65536};
    if (f->italic) FT_Set_Transform(ft, &slant, NULL);
    FT_Error error = FT_Load_Glyph(ft, index, FT_LOAD_RENDER | FT_LOAD_TARGET_LIGHT);
    if (f->italic) FT_Set_Transform(ft, NULL, NULL);
    if (error) return -1;
    FT_GlyphSlot slot = ft->glyph;
    FT_Bitmap bitmap = slot->bitmap;
    unsigned stride = (bitmap.width + 3u) & ~3u;
    int advance = (int)((slot->advance.x + 32) >> 6);
    if (advance < 0 || advance >= 255 || stride > 192 || bitmap.rows > 192 ||
        bitmap.pixel_mode != FT_PIXEL_MODE_GRAY || bitmap.pitch < (int)bitmap.width) return -1;
    if (!D) {
        f->advances[index] = (uint8_t)(advance + 1);
        return advance;
    }
    uint8_t bits[192 * 192];
    for (unsigned row = 0; row < bitmap.rows && stride; ++row) {
        uint8_t *dest = bits + row * stride;
        memcpy(dest, bitmap.buffer + row * bitmap.pitch, bitmap.width);
        memset(dest + bitmap.width, 0, stride - bitmap.width);
    }
    Glyph glyph = index;
    XGlyphInfo metrics = {bitmap.width, bitmap.rows, -slot->bitmap_left, slot->bitmap_top, advance, 0};
    XRenderAddGlyphs(D, f->set, &glyph, &metrics, 1, (const char *)bits, stride * bitmap.rows);
    f->advances[index] = (uint8_t)(advance + 1);
    return advance;
}

// Only ask Fontconfig about characters absent from the bundled typefaces.
static int other_glyph(int size, bool italic, FcChar32 scalar, int x, int y, const XftColor *ink) {
    if (!D || !load_system_fonts()) return 0;
    XftFont **other = &fallback[italic][size];
    if ((!*other || !system_fonts.XftCharExists(D, *other, scalar)) && last_query[italic][size] != scalar) {
        FcCharSet *set = system_fonts.FcCharSetCreate();
        if (!set) return 0;
        system_fonts.FcCharSetAddChar(set, scalar);
        last_query[italic][size] = scalar;
        if (*other) system_fonts.XftFontClose(D, *other);
        *other = system_fonts.XftFontOpen(D, desktop.screen, FC_SLANT, FcTypeInteger, italic ? FC_SLANT_ITALIC : FC_SLANT_ROMAN,
            FC_CHARSET, FcTypeCharSet, set,
            FC_PIXEL_SIZE, FcTypeDouble, (double)(size*S), FC_SCALABLE, FcTypeBool, FcTrue, NULL);
        system_fonts.FcCharSetDestroy(set);
    }
    if (!*other) return 0;
    XGlyphInfo info;
    system_fonts.XftTextExtents32(D, *other, &scalar, 1, &info);
    if (ink) {
        if (!text_draw) {
            text_draw = system_fonts.XftDrawCreate(D, desktop.pixels, desktop.visual, desktop.colors);
            if (text_draw && clipping) system_fonts.XftDrawSetClipRectangles(text_draw, 0, 0, &clip, 1);
        }
        if (text_draw) system_fonts.XftDrawString32(text_draw, ink, *other, x, y, &scalar, 1);
    }
    return info.xOff;
}

static inline int glyph_advance(Face *f, FcChar32 scalar, unsigned short *index) {
    *index = scalar < 256 ? f->source->latin[scalar] : FT_Get_Char_Index(f->source->outline, scalar);
    if (!*index) return -1;
    int advance = (int)f->advances[*index] - 1;
    return advance < 0 ? rasterize(f, *index) : advance;
}

#define MEASURE_SLOTS 1024
#define MEASURE_TEXT_MAX 96
typedef struct {
    uint64_t hash;
    int64_t size, weight, result;
    uint32_t generation;
    uint16_t length, glyph_count;
    uint8_t simple;
    Face *face;
    char text[MEASURE_TEXT_MAX];
    uint16_t glyphs[MEASURE_TEXT_MAX];
} MeasureSlot;
static MeasureSlot measure_slots[MEASURE_SLOTS];

static int width_record(Face *f, const uint8_t *s, int n, const XftColor *ink, int x, int y, MeasureSlot *record) {
    if (!f) return 0;
    unsigned short run[240];
    Face *active = f, *base = NULL;
    int w = 0, origin = x, used = 0;
    if (record) {
        record->simple = 1;
        record->glyph_count = 0;
        record->face = f;
    }
    for (int i = 0; i < n;) {
        FcChar32 scalar = s[i];
        if (scalar < 128) ++i;
        else {
            // Blood strings are valid UTF-8. Also bound the last truncated run.
            int length = scalar < 0xe0 ? 2 : scalar < 0xf0 ? 3 : 4;
            if (length > n - i) break;
            scalar &= 0x7f >> length;
            ++i;
            for (int j = 1; j < length; ++j) scalar = scalar << 6 | (s[i++] & 63);
        }
        unsigned short index;
        Face *chosen = f;
        int advance = glyph_advance(f, scalar, &index);
        // Specialist fonts can lack even Latin letters. Group consecutive
        // misses into a bundled run before falling back to per-character Xft.
        if (advance < 0 && f->source >= outlines + BM_FONT_COUNT) {
            static const int weights[] = {400, 500, 600};
            int variant = (f->source - outlines - BM_FONT_COUNT) % BM_VARIANTS;
            if (!base) base = face(f->size, (BM_ROLES << 12) | weights[variant] | (f->italic ? BM_ITALIC : 0));
            if (base) { chosen = base; advance = glyph_advance(base, scalar, &index); }
        }
        if (record && record->simple) {
            if (advance >= 0 && chosen == f && record->glyph_count < MEASURE_TEXT_MAX) {
                record->glyphs[record->glyph_count++] = index;
            } else {
                record->simple = 0;
            }
        }
        if (used && (advance < 0 || chosen != active || used == 240)) {
            XRenderCompositeString16(D, PictOpOver, solid(ink->pixel & 0xffffff, 255), desktop.canvas,
                NULL, active->set, 0, 0, origin, y + active->baseline - f->baseline, run, used);
            used = 0;
            origin = x + w;
        }
        if (advance >= 0) {
            if (ink) { active = chosen; run[used++] = index; }
            w += advance;
        }
        if (advance < 0) {
            w += other_glyph(f->size, f->italic, scalar, x + w, y, ink);
            origin = x + w;
        }
    }
    if (used) XRenderCompositeString16(D, PictOpOver, solid(ink->pixel & 0xffffff, 255), desktop.canvas,
        NULL, active->set, 0, 0, origin, y + active->baseline - f->baseline, run, used);
    return w;
}

static int width(Face *f, const uint8_t *s, int n, const XftColor *ink, int x, int y) {
    return width_record(f, s, n, ink, x, y, NULL);
}

static uint64_t measure_hash(const uint8_t *text, int n) {
    uint64_t h = 1469598103934665603ull ^ (uint64_t)n;
    int i = 0;
    for (; i + 8 <= n; i += 8) {
        uint64_t word;
        memcpy(&word, text + i, sizeof word);
        h ^= word;
        h *= 0x9e3779b97f4a7c15ull;
        h ^= h >> 29;
    }
    for (; i < n; ++i) { h ^= text[i]; h *= 1099511628211ull; }
    h ^= h >> 33; h *= 0xff51afd7ed558ccdull; h ^= h >> 33;
    return h;
}

static MeasureSlot *measure_slot(Face *f, const uint8_t *text, int n, int64_t size, int64_t weight) {
    uint64_t hash = measure_hash(text, n);
    MeasureSlot *s = &measure_slots[hash & (MEASURE_SLOTS - 1)];
    if (s->hash == hash && s->length == (uint16_t)n && s->size == size && s->weight == weight &&
        s->generation == font_generation && !memcmp(s->text, text, (size_t)n)) return s;
    s->hash = hash;
    s->length = (uint16_t)n;
    s->size = size;
    s->weight = weight;
    s->generation = font_generation;
    memcpy(s->text, text, (size_t)n);
    s->result = width_record(f, text, n, NULL, 0, 0, s);
    return s;
}

static int measure_cached(Face *f, const uint8_t *text, int n, int64_t size, int64_t weight, MeasureSlot **slot) {
    if (n <= 0) { *slot = NULL; return 0; }
    if (n > MEASURE_TEXT_MAX) { *slot = NULL; return width(f, text, n, NULL, 0, 0); }
    MeasureSlot *s = measure_slot(f, text, n, size, weight);
    *slot = s;
    return (int)s->result;
}

static int measure_pixels(Face *f, const uint8_t *text, int n, int64_t size, int64_t weight) {
    MeasureSlot *slot = NULL;
    return measure_cached(f, text, n, size, weight, &slot);
}

int64_t bm_measure(SLICE(text), int64_t size, int64_t weight) {
    if (!text_len) return 0;
    Face *f = face(size, weight);
    int scale = D ? desktop.scale : 100;
    return ((int64_t)measure_pixels(f, text, (int)text_len, size, weight) * 100 + scale - 1) / scale;
}

void bm_text(SLICE(text), int64_t x, int64_t y, int64_t w, int64_t size, int64_t weight, uint32_t color, int64_t align) {
    if (w <= 0 || !text_len) return;
    w = bm_span(x, w);
    x = bm_px(x); y = bm_px(y);
    int text_height = (int)size * (desktop.scale > 0 ? desktop.scale : 100) / 100;
    if (text_height < 1) text_height = 1;
    if (clipped_out((int)x, (int)y - text_height * 2, (int)w, text_height * 5)) return;
    Face *f = face(size, weight);
    if (!f) return;
    XftColor tint = { .pixel = color | 0xff000000, .color = rgba(color, 255) };
    int n = (int)text_len;
    bool clipped = false;
    if (n > 2048) { n = 2048; while (n && (text[n] & 192) == 128) --n; clipped = true; }
    MeasureSlot *slot = NULL;
    int length = measure_cached(f, text, n, size, weight, &slot);
    const uint8_t dots[] = "…";
    int baseline = (int)y + f->baseline;
    if (slot && slot->simple && slot->face == f && slot->glyph_count > 0 && slot->generation == font_generation) {
        int tail = 0;
        int take = slot->glyph_count;
        if (length > w || clipped) {
            tail = width(f, dots, 3, NULL, 0, 0);
            if (tail > w) return;
            int prefix = 0;
            take = 0;
            while (take < (int)slot->glyph_count) {
                int advance = (int)f->advances[slot->glyphs[take]] - 1;
                if (prefix + advance > w - tail) break;
                prefix += advance;
                ++take;
            }
            length = prefix + tail;
        }
        if (align == 1) x += (w - length) / 2;
        if (align == 2) x += w - length;
        if (take > 0) {
            XRenderCompositeString16(D, PictOpOver, solid(tint.pixel & 0xffffff, 255), desktop.canvas,
                NULL, f->set, 0, 0, (int)x, baseline, slot->glyphs, (int)take);
        }
        if (tail > 0) {
            int advance = length - tail;
            width(f, dots, 3, &tint, (int)x + advance, baseline);
        }
        return;
    }
    if (length > w || clipped) {
        clipped = true;
        int tail = measure_pixels(f, dots, 3, size, weight);
        if (tail > w) return;
        int lo = 0, hi = n;
        while (lo < hi) {
            int m = (lo + hi + 1) / 2;
            int edge = m;
            while (edge < n && (text[edge] & 192) == 128) ++edge;
            if (measure_pixels(f, text, edge, size, weight) + tail <= w) lo = edge;
            else hi = m - 1;
        }
        n = lo;
        length = measure_pixels(f, text, n, size, weight) + tail;
    }
    if (align == 1) x += (w - length) / 2;
    if (align == 2) x += w - length;
    int dx = width(f, text, n, &tint, (int)x, baseline);
    if (clipped) width(f, dots, 3, &tint, (int)x + dx, baseline);
}

int32_t bm_glass(int64_t x, int64_t y, int64_t w, int64_t h, int64_t r) {
    (void)x; (void)y; (void)w; (void)h; (void)r;
    return 0; // Use the shared contrast-aware surface on X11.
}
void bm_seal(void) {}

void bm_dispose_fonts(void) {
    font_generation++;
    if (text_draw) { system_fonts.XftDrawDestroy(text_draw); text_draw = NULL; }
    for (int s = 0; s <= 48; ++s) {
        for (int i = 0; i < BM_FONT_SLOTS * 2; ++i) free(faces[s][i].advances);
        for (int i = 0; i < 2; ++i) {
            if (fallback[i][s]) system_fonts.XftFontClose(D, fallback[i][s]);
        }
    }
    for (int s = 0; s <= 48; ++s) {
        for (size_t i = 0; i < sizeof faces[s] / sizeof faces[s][0]; ++i) {
            if (faces[s][i].set) XRenderFreeGlyphSet(D, faces[s][i].set);
        }
    }
    memset(faces, 0, sizeof faces);
    memset(fallback, 0, sizeof fallback);
    memset(last_query, 0, sizeof last_query);
}

void bm_dispose_outlines(void) {
    for (int i = 0; i < BM_FONT_SLOTS; ++i) {
        if (outlines[i].outline) FT_Done_Face(outlines[i].outline);
#ifdef BM_GZIP_FONTS
        free(outlines[i].bytes);
#endif
    }
    if (library) FT_Done_FreeType(library);
}
