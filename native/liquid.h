#pragma once
#include "mascot.h"
#include <math.h>

// The maps hold the two horizontal components of the surface normal,
// optical thickness, and coverage (including the soft contact shadow).
// Relight the moving surface before sampling the advected silhouette.
enum { FLOW_N = BM_CORNER_SIDE };
typedef struct {
    uint32_t *pixels;
    size_t capacity;
    uint64_t ms;
    uint16_t first[FLOW_N], last[FLOW_N];
    uint32_t offset[FLOW_N];
} BMFlowSample;

typedef struct {
    BMFlowSample samples[2];
    unsigned latest;
    uint8_t *map;
    uint16_t begin[FLOW_N], end[FLOW_N];
    uint64_t stamp;
} BMVolume;

static BMVolume volumes[4];
static uint32_t *light_table, *lit;
static int flow_first[FLOW_N], flow_last[FLOW_N];

static inline bool bm_flow_visible(unsigned used) {
    return (used & (0xfu << BM_ART_TL)) != 0;
}

static void bm_release_flow(void) {
    if (!lit && !light_table) return;
    for (unsigned i = 0; i < 4; ++i) {
        free(volumes[i].samples[0].pixels);
        free(volumes[i].samples[1].pixels);
        free(volumes[i].map);
        volumes[i] = (BMVolume){0};
    }
    free(light_table); light_table = NULL;
    free(lit); lit = NULL;
}

static bool load_volume(int corner) {
    BMVolume *v = &volumes[corner];
    if (v->map) return true;
    if (!light_table) {
        static const uint8_t png[] = {
#embed "../assets/welcome/lighting.png"
        };
        unsigned w = 0, h = 0;
        uint8_t *pixels = bm_decode_picture(png, sizeof png, &w, &h);
        if (!pixels || w != 256 || h != 768) { free(pixels); return false; }
        light_table = (uint32_t *)pixels;
    }
    if (!lit) lit = calloc(FLOW_N * FLOW_N, sizeof(*lit));
    if (!lit) return false;
    v->map = bm_decode_art(BM_ART_TL + corner);
    if (!v->map) return false;
    for (int j = 0; j < FLOW_N; ++j) {
        int begin = FLOW_N, end = 0;
        for (int i = 0; i < FLOW_N; ++i) {
            uint8_t *p = v->map + (j*FLOW_N + i) * 4;
            if (!p[3]) continue;
            if (i < begin) begin = i;
            end = i + 1;
            // System decoders return premultiplied BGRA, even for data maps.
            if (p[3] < 255) {
                for (int c = 0; c < 3; ++c) {
                    unsigned value = (p[c]*255u + p[3]/2u) / p[3];
                    p[c] = (uint8_t)(value > 255 ? 255 : value);
                }
            }
        }
        v->begin[j] = (uint16_t)begin;
        v->end[j] = (uint16_t)end;
    }
    return true;
}

static inline int flow_bound(int value, int lo, int hi) {
    return value < lo ? lo : value > hi ? hi : value;
}

static inline float flow_ease(float x) {
    if (x <= 0) return 0;
    if (x >= 1) return 1;
    return x*x*(3-2*x);
}

// Split the four premultiplied channels into 16-bit lanes. With weights
// summing to 256 their products fit, so one multiply blends all four.
static inline uint64_t flow_lanes(uint32_t p) {
    return (p | ((uint64_t)p << 24)) & UINT64_C(0x00ff00ff00ff00ff);
}

static inline uint32_t flow_pixel(uint64_t bands) {
    uint64_t c = ((bands + UINT64_C(0x0080008000800080)) >> 8) & UINT64_C(0x00ff00ff00ff00ff);
    return (uint32_t)(c | (c >> 24));
}

static inline uint32_t flow_sample(const uint32_t *p, int stride, unsigned fx, unsigned fy) {
    unsigned xy=(fx*fy+128)>>8;
    return flow_pixel(flow_lanes(p[0])*(256+xy-fx-fy) + flow_lanes(p[1])*(fx-xy) +
                      flow_lanes(p[stride])*(fy-xy) + flow_lanes(p[stride+1])*xy);
}

// Tetrahedral interpolation shades the normal and depth from the four
// vertices bracketing the sample inside a light-probe cell.
static inline uint32_t flow_light(const uint32_t *p, unsigned x, unsigned y, unsigned z) {
    unsigned hi=x, lo=y, first=1, last=256;
    if (y>x) { hi=y; lo=x; first=256; last=1; }
    if (z>hi) { hi=z; first=65536; }
    if (z<lo) { lo=z; last=65536; }
    unsigned mid=x+y+z-hi-lo;
    enum { diagonal=65536+256+1 };
    return flow_pixel(flow_lanes(p[0])*(256-hi) + flow_lanes(p[first])*(hi-mid) +
                      flow_lanes(p[diagonal-last])*(mid-lo) + flow_lanes(p[diagonal])*lo);
}

static inline uint32_t wet_color(const uint8_t *pixel, int tilt_x, int tilt_y) {
    int a = pixel[3], depth = pixel[0];
    if (!a) return 0;
    if (!depth) return (uint32_t)a << 24 | (uint32_t)(a*46/255) << 16 | (unsigned)(a*5/255);
    // A passing capillary wave tilts the normal. Its amplitude fades at the
    // contact line. Two neighboring depth bands share the same light probe.
    int u = flow_bound((pixel[2]<<8) + tilt_x*depth/256, 0, 0xfeff);
    int v = flow_bound((pixel[1]<<8) + tilt_y*depth/256, 0, 0xfeff);
    int band = depth > 128;
    const uint32_t *p = light_table + (band<<16) + (v & 0xff00) + (u>>8);
    unsigned fraction = (unsigned)(depth - 1 - band*127)*2;
    uint32_t c = flow_light(p,u&255,v&255,fraction);
    if (a == 255) return c;
    return flow_pixel(flow_lanes(c) * ((unsigned)a+1));
}

// Two travelling shears give the liquid a circulating motion without
// scaling the whole corner. A narrow falling column carries the extra
// weight of a forming droplet. Lower ridges react to the impact.
typedef struct {
    int dx, dy, slope_x, slope_y, stretch, falloff;
} FlowSlice;

static void flow_profile(FlowSlice *wave, int corner, uint64_t ms, int stretch, int impact) {
    const int sx = (corner&1) ? -1 : 1, sy = corner >= 2 ? -1 : 1;
    const float clock = (ms % 120000) * (6.28318530718f / 120000.f);
    const float scale = FLOW_N/360.f;
    float t = clock*(18+corner*2) + corner*1.713f;
    float offset = clock*(33-corner*3) - corner*.736f;
    float strength = flow_ease((float)ms / 1200.f);
    for (int i=0; i<FLOW_N; ++i) {
        float x = ((sx > 0 ? i : FLOW_N-1-i)+.5f)/scale;
        float y = ((sy > 0 ? i : FLOW_N-1-i)+.5f)/scale;
        float hx = sinf(x*.034f-t), hy = sinf(y*.036f-offset);
        float px = sinf(x*.068f+offset), py = sinf(y*.071f+t);
        float column = 1-flow_ease((fabsf(x-((corner&1)?135:39))-13)/22);
        float neck = flow_ease((y-((corner&1)?76:151))/105);
        float ripple = 0;
        if (sy < 0 && impact > 0) {
            float d = x-((corner&1)?135.f:39.f);
            float progress = impact/1000.f;
            ripple = sinf(fabsf(d)*.11f-progress*11.f) * (1-flow_ease(fabsf(d)/132.f))
                     * (1-progress) * flow_ease(progress*9);
        }
        wave[i] = (FlowSlice){
            .dx=(int)(sx*(3.25f*hy+1.6f*py)*256*scale*strength),
            .dy=(int)(sy*(3.8f*hx+1.3f*px+6.f*ripple)*256*scale*strength),
            .slope_x=(int)(sx*(4.7f*hx+2.6f*px+4.f*ripple)*256*strength),
            .slope_y=(int)(sy*(4.8f*hy+2.3f*py)*256*strength),
            .stretch=sy > 0 ? (int)(column*stretch*scale*256/1000.f) : 0,
            .falloff=(int)(neck*256)
        };
    }
}

static bool bm_render_flow(int corner, uint64_t ms, int stretch, int impact, uint32_t *out) {
    if (corner < 0 || corner >= 4 || !out || !load_volume(corner)) return false;
    BMVolume *v = &volumes[corner];
    FlowSlice wave[FLOW_N];
    flow_profile(wave,corner,ms,stretch,impact);
    memset(lit,0,FLOW_N*FLOW_N*sizeof(*lit));
    for (int j=0; j<FLOW_N; ++j) {
        const uint8_t *row = v->map + j*FLOW_N*4;
        for (int i=v->begin[j]; i<v->end[j]; ++i) {
            lit[j*FLOW_N+i] = wet_color(row+4*i, wave[i].slope_x, wave[j].slope_y);
        }
    }
    // Only scan rows reachable by this frame's displacements.
    int above=0, below=0;
    for (int i=0;i<FLOW_N;++i) {
        int dy=wave[i].dy, tail=dy+wave[i].stretch;
        if (dy > above) above=dy;
        if (dy < below) below=dy;
        if (tail > above) above=tail;
        if (tail < below) below=tail;
    }
    above=above/256+2;
    below=2-below/256;
    memset(out,0,FLOW_N*FLOW_N*sizeof(*out));
    for (int j=0;j<FLOW_N;++j) {
        int left=FLOW_N, right=0;
        int from=flow_bound(j-above,0,FLOW_N-1), to=flow_bound(j+below,0,FLOW_N-1);
        for (int k=from;k<=to;++k) {
            if (v->begin[k]<left) left=v->begin[k];
            if (v->end[k]>right) right=v->end[k];
        }
        int dx=wave[j].dx;
        left=flow_bound(left+dx/256-2,0,FLOW_N);
        right=flow_bound(right+dx/256+2,0,FLOW_N);
        flow_first[j]=left; flow_last[j]=right;
        for (int i=left;i<right;++i) {
            int u=flow_bound(i*256-dx,0,(FLOW_N-1)*256-1);
            int k=u>>8;
            int y=j*256-wave[k].dy-wave[k].stretch*wave[j].falloff/256;
            int t=flow_bound(y,0,(FLOW_N-1)*256-1);
            const uint32_t *p = lit+(t>>8)*FLOW_N+k;
            if (p[0] | p[1] | p[FLOW_N] | p[FLOW_N+1]) {
                out[j*FLOW_N+i]=flow_sample(p,FLOW_N,u&255,t&255);
            }
        }
    }
    v->stamp = ms + 1;
    return true;
}

// The geometric solve is staggered across corners. Keep only the occupied
// spans of the surrounding two samples, then interpolate premultiplied RGBA
// at display cadence. No mailbox or full-window buffers are retained.
static bool cache_flow_sample(BMFlowSample *sample, uint64_t ms, const uint32_t *pixels) {
    size_t count = 0;
    for (int j = 0; j < FLOW_N; ++j) {
        if (flow_last[j] > flow_first[j]) count += flow_last[j] - flow_first[j];
    }
    if (!count) return false;
    if (sample->capacity < count) {
        size_t capacity = (count + 4095) & ~(size_t)4095;
        uint32_t *more = realloc(sample->pixels, capacity * sizeof(*more));
        if (!more) return false;
        sample->capacity = capacity;
        sample->pixels = more;
    }
    size_t at = 0;
    for (int j = 0; j < FLOW_N; ++j) {
        int left = flow_first[j], right = flow_last[j];
        sample->first[j] = (uint16_t)left;
        sample->last[j] = (uint16_t)right;
        sample->offset[j] = (uint32_t)at;
        if (right <= left) continue;
        memcpy(sample->pixels + at, pixels + FLOW_N*j + left, (right-left)*sizeof(uint32_t));
        at += right-left;
    }
    sample->ms = ms;
    return true;
}

static bool bm_interpolate_flow(int corner, uint64_t now, uint64_t next, int stretch, int impact, uint32_t *out) {
    if (corner < 0 || corner >= 4 || !out || next < now) return false;
    BMVolume *v = &volumes[corner];
    if (!now) {
        if (!bm_render_flow(corner, 0, stretch, impact, out)) return false;
        // A still frame (reduced motion or permissions) needs no history.
        for (int i = 0; i < 2; ++i) {
            free(v->samples[i].pixels);
            v->samples[i] = (BMFlowSample){0};
        }
        return true;
    }
    BMFlowSample *b = &v->samples[v->latest], *a = &v->samples[1-v->latest];
    if (b->ms != next) {
        if (!bm_render_flow(corner, next, stretch, impact, out)) return false;
        v->stamp = now + 1;
        if (!cache_flow_sample(a, next, out)) return true;
        v->latest = 1 - v->latest;
        a = b;
        b = &v->samples[v->latest];
        if (!a->pixels || now < a->ms || a->ms >= b->ms) return true;
    }
    if (!a->pixels || now < a->ms || a->ms >= b->ms) a = b;
    const unsigned mix = (a == b) ? 256 : (unsigned)((now - a->ms) * 256 / (b->ms - a->ms));
    memset(out, 0, FLOW_N*FLOW_N*sizeof(*out));
    for (int j=0; j<FLOW_N; ++j) {
        int al=a->first[j], ar=a->last[j], bl=b->first[j], br=b->last[j];
        int left=al < bl ? al : bl, right=ar > br ? ar : br;
        flow_first[j]=left; flow_last[j]=right;
        const uint32_t *p=a->pixels+a->offset[j], *q=b->pixels+b->offset[j];
        uint32_t *dest=out+FLOW_N*j;
        for (int i=left; i<right; ++i) {
            uint32_t u = i>=al && i<ar ? p[i-al] : 0;
            uint32_t w = i>=bl && i<br ? q[i-bl] : 0;
            dest[i]=flow_pixel(flow_lanes(u)*(256-mix) + flow_lanes(w)*mix);
        }
    }
    v->stamp = now + 1;
    return true;
}
