// An event-driven 32-bit DIB is the only full-size surface. The narrow
// grayscale scratch strip preserves premultiplied alpha under native text.
#include "win_host.h"
#include "pixels.h"
#include "liquid.h"
#include "fonts.h"
#include <math.h>

typedef struct {
    HDC dc;
    HBITMAP image;
    HGDIOBJ original;
    uint32_t *pixels;
    int w, h;
} Buffer;
static Buffer canvas, strip;
static uint8_t *welcome[BM_ART_SURFACES];
static BMArtFrame art_frames[BM_ART_SURFACES];
static unsigned welcome_used;
static RECT clip;
static HFONT fonts[49][BM_FONT_SLOTS * 2];
static wchar_t selected_family[BM_ROLES][LF_FACESIZE];
static HANDLE resources[BM_FONT_COUNT];
static int font_dpi;

static int lesser(int a, int b) { return a < b ? a : b; }
static int greater(int a, int b) { return a > b ? a : b; }
static int bound(int n, int low, int high) { return greater(low, lesser(n, high)); }

static void release(Buffer *b) {
    if (b->dc && b->original) SelectObject(b->dc, b->original);
    if (b->image) DeleteObject(b->image);
    if (b->dc) DeleteDC(b->dc);
    *b = (Buffer){0};
}

static bool allocate(Buffer *b, int w, int h) {
    if (b->w == w && b->h == h && b->pixels) return true;
    if (w < 1 || h < 1 || w > 32768 || h > 32768 || (int64_t)w * h > 67108864) return false;
    release(b);
    BITMAPINFO info = {0};
    info.bmiHeader.biSize = sizeof(info.bmiHeader);
    info.bmiHeader.biWidth = w;
    info.bmiHeader.biHeight = -h;
    info.bmiHeader.biPlanes = 1;
    info.bmiHeader.biBitCount = 32;
    info.bmiHeader.biCompression = BI_RGB;
    b->dc = CreateCompatibleDC(NULL);
    if (!b->dc) return false;
    b->image = CreateDIBSection(b->dc, &info, DIB_RGB_COLORS, (void **)&b->pixels, NULL, 0);
    if (!b->image) { release(b); return false; }
    b->original = SelectObject(b->dc, b->image);
    b->w = w; b->h = h;
    SetBkMode(b->dc, TRANSPARENT);
    SetTextColor(b->dc, RGB(255,255,255));
    return true;
}

typedef struct { BMFamilySink add; const wchar_t *match; bool found; } FamilyQuery;

static int CALLBACK family_entry(const LOGFONTW *font, const TEXTMETRICW *m, DWORD type, LPARAM param) {
    (void)m; (void)type;
    FamilyQuery *q = (FamilyQuery *)param;
    const wchar_t *name = font->lfFaceName;
    if (!*name || *name == L'@') return 1; // Skip vertical aliases.
    if (q->match) {
        q->found = CompareStringOrdinal(name, -1, q->match, -1, TRUE) == CSTR_EQUAL;
        return !q->found;
    }
    char utf8[LF_FACESIZE * 4 + 1];
    if (WideCharToMultiByte(CP_UTF8, WC_ERR_INVALID_CHARS, name, -1, utf8, sizeof(utf8), NULL, NULL))
        q->add(utf8);
    return 1;
}

static bool enumerate(FamilyQuery *q) {
    LOGFONTW query = {.lfCharSet = DEFAULT_CHARSET};
    if (q->match) lstrcpynW(query.lfFaceName, q->match, LF_FACESIZE);
    HDC dc = GetDC(NULL);
    if (!dc) return false;
    EnumFontFamiliesExW(dc, &query, family_entry, (LPARAM)q, 0);
    ReleaseDC(NULL, dc);
    return q->found;
}

void bm_installed_families(BMFamilySink add) {
    FamilyQuery q = {.add = add};
    enumerate(&q);
}

bool bm_set_family(int role, const char *name) {
    for (int i = 0; i < 49; ++i) for (int j = 0; j < BM_VARIANTS; ++j) for (int k = 0; k < 2; ++k) {
        HFONT *face = &fonts[i][bm_first_face(role) + j + k * BM_FONT_SLOTS];
        if (*face) DeleteObject(*face);
        *face = NULL;
    }
    if (!name) return true;
    if (!MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, name, -1, selected_family[role], LF_FACESIZE)) return false;
    FamilyQuery q = {.match = selected_family[role]};
    return enumerate(&q);
}

static void clear_fonts(void) {
    for (size_t i = 0; i < 49; ++i) for (int j = 0; j < BM_FONT_SLOTS * 2; ++j) {
        if (fonts[i][j]) DeleteObject(fonts[i][j]);
        fonts[i][j] = NULL;
    }
}

void bm_free_drawing(void) {
    for (int i = 0; i < BM_ART_SURFACES; ++i) {
        free(welcome[i]);
        welcome[i] = NULL;
    }
    release(&canvas);
    release(&strip);
    clear_fonts();
    for (int i = 0; i < BM_FONT_COUNT; ++i) {
        if (resources[i]) RemoveFontMemResourceEx(resources[i]);
        resources[i] = NULL;
    }
}

static HFONT face(int size, int weight, int *mask_scale) {
    if (font_dpi != bm_dpi) { clear_fonts(); font_dpi = bm_dpi; }
    int style = bm_face_slot(weight, bm_font_roles);
    const wchar_t *names[] = {L"Allo", L"Allo Medium", L"Allo SemiBold", L"Geist Mono"};
    const int weights[] = {400, 500, 600, 400};
    size = bound(size, 1, 48);
    int scale = style < BM_MONO && bm_dpi < 192 && px(size) <= 22 ? 2 : 1;
    *mask_scale = scale;
    bool italic = weight & BM_ITALIC;
    HFONT *f = &fonts[size][style + (italic ? BM_FONT_SLOTS : 0)];
    if (!*f && style >= BM_FONT_COUNT) {
        int role = (style - BM_FONT_COUNT) / BM_VARIANTS;
        int variant = style - bm_first_face(role);
        *f = CreateFontW(-px(size), 0, 0, 0, weights[variant], italic, FALSE, FALSE, DEFAULT_CHARSET,
            OUT_DEFAULT_PRECIS, CLIP_DEFAULT_PRECIS, ANTIALIASED_QUALITY, DEFAULT_PITCH, selected_family[role]);
        return *f;
    }
    if (!*f) {
        if (!resources[style]) {
            DWORD count = 0;
            resources[style] = AddFontMemResourceEx((void *)bm_fonts[style].bytes,
                                                     (DWORD)bm_fonts[style].length, NULL, &count);
        }
        *f = CreateFontW(-px(size * scale), 0, 0, 0, weights[style], italic, FALSE, FALSE, DEFAULT_CHARSET,
            OUT_DEFAULT_PRECIS, CLIP_DEFAULT_PRECIS, ANTIALIASED_QUALITY, DEFAULT_PITCH | FF_SWISS,
            resources[style] ? names[style] : style == BM_MONO ? L"Consolas" : L"Segoe UI");
    }
    return *f;
}

static uint32_t times(uint32_t c, unsigned value) {
    uint32_t rb = ((c & 0xff00ffu) * value) >> 8;
    uint32_t ag = ((c >> 8) & 0xff00ffu) * value;
    return (rb & 0xff00ffu) | (ag & 0xff00ff00u);
}

static uint32_t mix(uint32_t a, uint32_t b, unsigned t) {
    return times(a, 256 - t) + times(b, t);
}

static uint32_t over(uint32_t dst, uint32_t rgb, unsigned alpha) {
    if (alpha >= 255) return 0xff000000u | rgb;
    if (!alpha) return dst;
    uint32_t factor = alpha + (alpha >> 7);
    uint32_t src = rgb | 0xff000000u;
    uint32_t rb = ((src & 0xff00ffu) * factor + (dst & 0xff00ffu) * (256-factor)) >> 8;
    uint32_t ag = ((src >> 8) & 0xff00ffu) * factor + ((dst >> 8) & 0xff00ffu) * (256-factor);
    return (rb & 0xff00ffu) | (ag & 0xff00ff00u);
}

static void fill(uint32_t *row, int n, uint32_t color) {
    for (int i = 0; i < n; ++i) row[i] = color;
}

// Pane damage clipping is implemented by the Linux XRender host.
void bm_damage(int64_t x, int64_t y, int64_t w, int64_t h) { (void)x; (void)y; (void)w; (void)h; }
void bm_restore(void) {}

int32_t bm_begin(int64_t dark, uint32_t color, int64_t opaque, int32_t intermediate) {
    (void)intermediate;
    welcome_used = 0;
    RECT area;
    GetClientRect(bm_hwnd, &area);
    bm_backdrop(dark != 0, opaque != 0 || bm_contrast);
    if (!allocate(&canvas, area.right, area.bottom)) { clip = (RECT){0}; return 0; }
    clip = area;
    uint32_t bg = over(0, color, bm_mica ? (dark ? 137 : 176) : 255);
    fill(canvas.pixels, canvas.w * canvas.h, bg);
    return bm_mica;
}

void bm_blit(HDC dc) {
    if (canvas.pixels) BitBlt(dc, 0, 0, canvas.w, canvas.h, canvas.dc, 0, 0, SRCCOPY);
}

void bm_end(void) {
    for (int i = 0; i < BM_ART_SURFACES; ++i) {
        if (welcome[i] && !(welcome_used & (1u << i))) {
            free(welcome[i]);
            welcome[i] = NULL;
        }
    }
    HDC dc = GetDC(bm_hwnd);
    if (dc) {
        bm_blit(dc);
        ReleaseDC(bm_hwnd, dc);
    }
    GdiFlush();
}

void bm_clip(int64_t x, int64_t y, int64_t w, int64_t h) {
    RECT full = {0, 0, canvas.w, canvas.h};
    if (w < 0) { clip = full; return; }
    RECT r = {px(x), px(y), px(x+w), px(y+h)};
    IntersectRect(&clip, &r, &full);
}

static const uint8_t dither_bayer[8][8] = {
    {  0, 32,  8, 40,  2, 34, 10, 42 },
    { 48, 16, 56, 24, 50, 18, 58, 26 },
    { 12, 44,  4, 36, 14, 46,  6, 38 },
    { 60, 28, 52, 20, 62, 30, 54, 22 },
    {  3, 35, 11, 43,  1, 33,  9, 41 },
    { 51, 19, 59, 27, 49, 17, 57, 25 },
    { 15, 47,  7, 39, 13, 45,  5, 37 },
    { 63, 31, 55, 23, 61, 29, 53, 21 }
};

static uint32_t gradient_dither(double red, double green, double blue, int x, int y) {
    double threshold = (dither_bayer[y & 7][x & 7] + .5) / 64.0;
    int r = (int)(red + threshold);
    int g = (int)(green + threshold);
    int b = (int)(blue + threshold);
    r = bound(r, 0, 255); g = bound(g, 0, 255); b = bound(b, 0, 255);
    return ((uint32_t)r << 16) | ((uint32_t)g << 8) | (uint32_t)b;
}

static void paint_rect(int64_t x, int64_t y, int64_t w, int64_t h, int64_t radius,
                       uint32_t start_color, uint32_t shoulder, uint32_t middle_color, uint32_t end_color, int64_t alpha) {
    if (!canvas.pixels || alpha <= 0 || w <= 0 || h <= 0) return;
    int l = px(x), t = px(y), r = px(x + w), b = px(y + h);
    int left = greater(l, clip.left), top = greater(t, clip.top);
    int right = lesser(r, clip.right), bottom = lesser(b, clip.bottom);
    if (right <= left || bottom <= top) return;
    int rad = lesser(px(radius), lesser(r - l, b - t) / 2);
    bool ramp = start_color != end_color || start_color != middle_color || start_color != shoulder;
    for (int j = top; j < bottom; j++) {
        uint32_t rgb = start_color;
        double red = 0, green = 0, blue = 0;
        if (ramp) {
            // Keep the continuous ramp per row; each pixel rounds through
            // an ordered threshold so shallow button gradients stay smooth.
            double pos = (double)(2 * (j - t) + 1) / (2.0 * (b - t));
            uint32_t a = start_color, z = end_color;
            double k;
            if (pos < 1.0 / 6.0) { a = start_color; z = shoulder; k = pos * 6.0; }
            else if (pos < .5) { a = shoulder; z = middle_color; k = (pos - 1.0 / 6.0) * 3.0; }
            else { a = middle_color; z = end_color; k = (pos - .5) * 2.0; }
            double ar = (double)((a >> 16) & 255), zr = (double)((z >> 16) & 255);
            double ag = (double)((a >> 8) & 255), zg = (double)((z >> 8) & 255);
            double ab = (double)(a & 255), zb = (double)(z & 255);
            red = ar + (zr - ar) * k;
            green = ag + (zg - ag) * k;
            blue = ab + (zb - ab) * k;
        }
        uint32_t *line = canvas.pixels + j * canvas.w;
        int range = lesser(j - t, b - 1 - j);
        int start = left, last = right;
        if (rad > 0 && range < rad) {
            double dy = rad - range - .5;
            double offset = rad - sqrt((double)rad * rad - dy * dy);
            int whole = (int)offset;
            unsigned edge = (unsigned)((1.0 - (offset - whole)) * (double)alpha + .5);
            int a = l + whole, z = r - 1 - whole;
            if (a >= left && a < right) {
                uint32_t edge_rgb = ramp ? gradient_dither(red, green, blue, a, j) : rgb;
                line[a] = over(line[a], edge_rgb, edge);
            }
            if (z > a && z >= left && z < right) {
                uint32_t edge_rgb = ramp ? gradient_dither(red, green, blue, z, j) : rgb;
                line[z] = over(line[z], edge_rgb, edge);
            }
            start = greater(start, a + 1);
            last = lesser(last, z);
        }
        if (last <= start) continue;
        if (!ramp && alpha == 255) fill(line + start, last - start, rgb | 0xff000000u);
        else if (!ramp) for (int i = start; i < last; i++) line[i] = over(line[i], rgb, (unsigned)alpha);
        else for (int i = start; i < last; i++) {
            uint32_t c = gradient_dither(red, green, blue, i, j);
            line[i] = alpha == 255 ? (c | 0xff000000u) : over(line[i], c, (unsigned)alpha);
        }
    }
}

void bm_rect(int64_t x, int64_t y, int64_t w, int64_t h, int64_t radius, uint32_t rgb, int64_t alpha) {
    paint_rect(x, y, w, h, radius, rgb, rgb, rgb, rgb, alpha);
}

void bm_gradient(int64_t x, int64_t y, int64_t w, int64_t h, int64_t radius, uint32_t top, uint32_t shoulder, uint32_t middle, uint32_t bottom) {
    paint_rect(x, y, w, h, radius, top, shoulder, middle, bottom, 255);
}

static uint32_t texel(const uint8_t *src, int channels, int w, int h, int x, int y) {
    int pos = bound(y, 0, h - 1) * w + bound(x, 0, w - 1);
    if (channels == 1) return src[pos];
    uint32_t color;
    memcpy(&color, src + 4 * pos, sizeof(color));
    return color;
}

// The corner sheets are mostly transparent. Bound the visible interval
// of each scanline once, at decode time, for the software compositor.
static InkSpan corner_spans[4][BM_CORNER_SIDE];

static void paint_bitmap(Bytes src, int c, int k, int h, int l, int t, int n, int rows,
                         uint32_t color, double cosine, double sine, const InkSpan *spans, const BMArtFrame *frame) {
    if (!canvas.pixels || n <= 0 || rows <= 0) return;
    bool rotated = cosine != 1 || sine != 0;
    int mid = (k - 1) * 128;
    int x0 = greater(l, clip.left), x1 = lesser(l+n, clip.right);
    int y0 = greater(t, clip.top), y1 = lesser(t+rows, clip.bottom);
    int dx = 0, dy = 0, sw = k, sh = h;
    if (frame) {
        sw = frame->w;
        sh = frame->h;
        dx = frame->x * 256;
        dy = frame->y * 256;
        x0 = greater(x0, l + frame->x * n / k);
        y0 = greater(y0, t + frame->y * rows / h);
        x1 = lesser(x1, l + ((frame->x + sw) * n + k - 1) / k);
        y1 = lesser(y1, t + ((frame->y + sh) * rows + h - 1) / h);
    }
    for (int j = y0; j < y1; ++j) {
        int row = (int)(((j-t) * 256LL + 128) * h / rows) - 128 - dy;
        int first = x0, last = x1;
        if (spans) {
            // Include both rows touched by the bilinear filter and a texel on either side.
            const InkSpan a = spans[bound(row >> 8, 0, h-1)];
            const InkSpan b = spans[bound((row >> 8) + 1, 0, h-1)];
            int start = lesser(a.begin, b.begin), end = greater(a.end, b.end);
            if (start >= end) continue;
            first = greater(first, l + (start - 1) * n / k);
            last = lesser(last, l + ((end + 1) * n + k - 1) / k);
        }
        for (int i = first; i < last; ++i) {
            int u = (int)(((i-l) * 256LL + 128) * k / n) - 128 - dx;
            int v = row;
            if (rotated) {
                int rx = u - mid, ry = v - mid;
                u = mid + (int)(cosine * rx + sine * ry);
                v = mid + (int)(cosine * ry - sine * rx);
            }
            int x0 = u >> 8, y0 = v >> 8;
            uint32_t a = mix(texel(src,c,sw,sh,x0,y0), texel(src,c,sw,sh,x0+1,y0), u & 255);
            uint32_t z = mix(texel(src,c,sw,sh,x0,y0+1), texel(src,c,sw,sh,x0+1,y0+1), u & 255);
            uint32_t value = mix(a, z, v & 255);
            uint32_t *out = canvas.pixels + j * canvas.w + i;
            if (c == 1) *out = over(*out, color, value & 255);
            else {
                unsigned alpha = value >> 24;
                *out = value + times(*out, 256 - alpha - (alpha >> 7));
            }
        }
    }
}

static void paint_pixels(Bytes src, int c, int k, int l, int t, int n, uint32_t color, double cosine, double sine) {
    paint_bitmap(src, c, k, k, l, t, n, n, color, cosine, sine, NULL, NULL);
}

// Interpolate the texture coordinates once per column and row. The same
// source map can be reused by every pixel on that axis.
static void sample_axis(const BMFlow *mesh, const float *axis, int *out) {
    for (int i = 0; i < FLOW_STEPS; ++i) {
        int start = mesh->screen[i], end = mesh->screen[i+1];
        float step = (axis[i+1]-axis[i]) * (BM_CORNER_SIDE*256.f) / (end-start);
        float origin = axis[i]*(BM_CORNER_SIDE*256.f) - 128.f;
        for (int x = start; x < end; ++x) {
            int u = (int)(origin + (x-start+.5f)*step);
            out[x] = bound(u, 0, (BM_CORNER_SIDE-1)*256 - 1);
        }
    }
}

void bm_trail(int64_t x, int64_t y, int64_t w, int64_t h, int32_t edge, int32_t progress) {
    BMArtFrame visible = bm_trail_area((int)w, (int)h, edge, progress);
    if (!visible.w || !visible.h) return;
    int index = BM_ART_COUNT + edge;
    if (!welcome[index]) welcome[index] = bm_art_texture(index, &art_frames[index]);
    if (!welcome[index]) return;
    welcome_used |= 1u << index;
    BMArtFrame frame = art_frames[index];
    RECT saved = clip;
    clip.left = greater(clip.left, px(x+visible.x));
    clip.top = greater(clip.top, px(y+visible.y));
    clip.right = lesser(clip.right, px(x+visible.x+visible.w));
    clip.bottom = lesser(clip.bottom, px(y+visible.y+visible.h));
    paint_bitmap(welcome[index],4,frame.w,frame.h,px(x),px(y),px(w),px(h),0,1,0,NULL,NULL);
    clip = saved;
}

void bm_spill(int32_t corner, int64_t x, int64_t y, int64_t side,
              uint64_t time_ms, int32_t stretch, int32_t impact) {
    if (!canvas.pixels || corner < 0 || corner >= 4 || side < FLOW_STEPS) return;
    int index = BM_ART_TL + corner;
    InkSpan *spans = corner_spans[corner];
    if (!welcome[index]) {
        welcome[index] = bm_decode_art(index);
        if (!welcome[index]) return;
        bm_corner_spans(welcome[index], spans);
    }
    welcome_used |= 1u << index;
    int n = px(side), l = px(x), t = px(y);
    if (n < FLOW_STEPS) return;
    enum { MAX_SIZE = 3240 }; // Maximum 540 pt surface at 600% scale.
    if (!time_ms || n > MAX_SIZE) {
        paint_bitmap(welcome[index],4,BM_CORNER_SIDE,BM_CORNER_SIDE,l,t,n,n,0,1,0,spans,NULL);
        return;
    }
    int u[MAX_SIZE], v[MAX_SIZE];
    const uint32_t *pixels = (const uint32_t *)welcome[index];
    BMFlow mesh = bm_flow(corner, n, time_ms, stretch, impact);
    sample_axis(&mesh, mesh.u, u);
    sample_axis(&mesh, mesh.v, v);
    for (int j = greater(t, clip.top); j < lesser(t+n, clip.bottom); ++j) {
        int sy = v[j-t] >> 8, fy = v[j-t] & 255;
        int first = lesser(spans[sy].begin, spans[sy+1].begin);
        int last = greater(spans[sy].end, spans[sy+1].end);
        if (first >= last) continue;
        int start = greater(l, clip.left), stop = lesser(l+n, clip.right);
        while (start < stop && (u[start-l] >> 8) + 1 < first) ++start;
        while (stop > start && (u[stop-l-1] >> 8) >= last) --stop;
        uint32_t *row = canvas.pixels + j*canvas.w;
        for (int i = start; i < stop; ++i) {
            int sx = u[i-l] >> 8, fx = u[i-l] & 255;
            const uint32_t *p = pixels + sy*BM_CORNER_SIDE + sx;
            uint32_t c = mix(mix(p[0],p[1],fx),mix(p[BM_CORNER_SIDE],p[BM_CORNER_SIDE+1],fx),fy);
            unsigned alpha = c >> 24;
            if (alpha) row[i] = c + times(row[i], 256 - alpha - (alpha >> 7));
        }
    }
}

void bm_icon(SLICE(name), int64_t x, int64_t y, int64_t size, uint32_t color, double cosine, double sine) {
    int index = bm_welcome_art(name, name_len);
    if (index >= 0) {
        if (!welcome[index]) welcome[index] = bm_art_texture(index, &art_frames[index]);
        if (!welcome[index]) return;
        welcome_used |= 1u << index;
        int side = bm_art_size(index);
        paint_bitmap(welcome[index], 4, side, side, px(x), px(y), px(size), px(size), 0, 1, 0,
                     NULL, &art_frames[index]);
        return;
    }
    const Bitmap *b = bm_bitmap(name, name_len);
    if (!b) return;
    int n = px(size);
    bool high = n > b->size || cosine != 1 || sine != 0;
    uint8_t src[BM_ICON_CAPACITY];
    if (!bm_unpack(b, high, src, sizeof src)) return;
    paint_pixels(src, b->channels, b->size * (1 + high), px(x), px(y), n, color, cosine, sine);
}

#include "photo.h"
typedef uint8_t *PhotoSurface;
static PhotoSurface photo_create(Bytes bytes) {
    uint8_t *copy = malloc(BM_FACE_BYTES);
    if (copy) memcpy(copy, bytes, BM_FACE_BYTES);
    return copy;
}
static void photo_release(PhotoSurface pixels) { wipe((char *)pixels, BM_FACE_BYTES); free(pixels); }
static void photo_paint(PhotoSurface pixels, int32_t key, int64_t x, int64_t y, int64_t size) {
    (void)key;
    paint_pixels(pixels, 4, BM_FACE, px(x), px(y), px(size), 0, 1, 0);
}
#include "photo_cache.h"
static PhotoSurface picture_create(uint8_t *pixels, unsigned w, unsigned h) {
    (void)w; (void)h;
    return pixels;
}
static void picture_release(PhotoSurface pixels, unsigned w, unsigned h) { bm_free_image(pixels, w, h); }
static void picture_paint(PhotoSurface pixels, int32_t slot, unsigned sw, unsigned sh,
                          int64_t x, int64_t y, int64_t w, int64_t h) {
    (void)slot;
    paint_bitmap(pixels, 4, (int)sw, (int)sh, px(x), px(y), px(w), px(h), 0, 1, 0, NULL, NULL);
}
#include "picture_cache.h"

static wchar_t *convert(SLICE(text), wchar_t *small, int *length) {
    if (!text_len || text_len > 1048576) return NULL;
    wchar_t *s = text_len < 512 ? small : malloc((text_len + 1) * sizeof(*s));
    if (!s) return NULL;
    *length = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, (const char *)text, (int)text_len, s, (int)text_len);
    if (!*length) { if (s != small) free(s); return NULL; }
    s[*length] = L'\0';
    return s;
}

int64_t bm_measure(SLICE(text), int64_t size, int64_t weight) {
    wchar_t small[512];
    int length = 0;
    wchar_t *s = convert(text, text_len, small, &length);
    if (!s) return 0;
    SIZE b = {0};
    HDC dc = canvas.dc ? canvas.dc : GetDC(bm_hwnd);
    int scale;
    HGDIOBJ prev = SelectObject(dc, face((int)size, (int)weight, &scale));
    GetTextExtentPoint32W(dc, s, length, &b);
    SelectObject(dc, prev);
    if (!canvas.dc) ReleaseDC(bm_hwnd, dc);
    if (s != small) free(s);
    int64_t width = ((int64_t)b.cx + scale - 1) / scale;
    return (width * 96 + bm_dpi - 1) / bm_dpi;
}

void bm_text(SLICE(text), int64_t x, int64_t y, int64_t w, int64_t size, int64_t weight, uint32_t color, int64_t align) {
    int l = px(x), width = px(x + w) - l;
    int height = px(size * 2 + 4), t = px(y) - height / 2;
    if (!canvas.pixels || width < 1 || l >= clip.right || l + width <= clip.left ||
        t + height <= clip.top || t >= clip.bottom) return;
    int scale;
    HFONT font = face((int)size, (int)weight, &scale);
    int span = lesser(32768, canvas.w * scale);
    if (!allocate(&strip, greater(strip.w, span), greater(strip.h, height * scale))) return;
    width = lesser(width, lesser(canvas.w, strip.w / scale));
    wchar_t small[512];
    int length = 0;
    wchar_t *s = convert(text, text_len, small, &length);
    if (!s) return;
    HGDIOBJ previous = SelectObject(strip.dc, font);
    SIZE bounds = {0};
    GetTextExtentPoint32W(strip.dc, s, length, &bounds);
    int advance = (bounds.cx + scale - 1) / scale;
    int used = lesser(width, advance + 4);
    if (advance < width) {
        if (align == 1) l += (width - advance) / 2;
        else if (align == 2) l += width - advance;
    }
    for (int row = 0; row < height * scale; row++)
        memset(strip.pixels + row * strip.w, 0, (size_t)used * scale * 4);
    RECT layout = {0,0,used * scale,height * scale};
    DrawTextW(strip.dc, s, length, &layout, DT_SINGLELINE | DT_NOPREFIX | DT_END_ELLIPSIS | DT_VCENTER);
    SelectObject(strip.dc, previous);
    GdiFlush();
    if (s != small) free(s);
    int left = greater(l, clip.left), right = lesser(l + used, clip.right);
    for (int j = greater(t, clip.top); j < lesser(t+height, clip.bottom); ++j) {
        const uint32_t *mask = strip.pixels + (j-t) * scale * strip.w;
        uint32_t *dst = canvas.pixels + j * canvas.w;
        for (int i = left; i < right; i++) {
            const uint32_t *p = mask + (i-l) * scale;
            unsigned a = p[0] & 255;
            if (scale == 2)
                a = (a + (p[1] & 255) + (p[strip.w] & 255) + (p[strip.w+1] & 255) + 2) / 4;
            if (a) dst[i] = over(dst[i], color, a);
        }
    }
}

int32_t bm_glass(int64_t x, int64_t y, int64_t w, int64_t h, int64_t r) {
    (void)x; (void)y; (void)w; (void)h; (void)r;
    return 0;
}
void bm_seal(void) {}
