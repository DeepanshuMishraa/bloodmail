#pragma once
#include "mascot.h"
#include <math.h>

// The offline renderer bakes thickness, shadow and lighting. At runtime a
// pair of one-dimensional pressure fields moves the surface. Adjacent spans
// share a sample at the joint. The three hosts use the same deformation,
// with no full-size animation frame or second sheet in process memory.
enum { FLOW_STEPS = 6 };
typedef struct { uint16_t begin, end; } InkSpan;

static inline void bm_corner_spans(const uint8_t *pixels, InkSpan *spans) {
    for (int y = 0; y < BM_CORNER_SIDE; ++y) {
        const uint8_t *row = pixels + 4*y*BM_CORNER_SIDE;
        int first = 0, end = BM_CORNER_SIDE;
        while (first < end && !row[4*first+3]) ++first;
        while (end > first && !row[4*(end-1)+3]) --end;
        spans[y] = (InkSpan){(uint16_t)first, (uint16_t)(first == end ? 0 : end)};
    }
}

typedef struct {
    int screen[FLOW_STEPS+1];
    float u[FLOW_STEPS+1], v[FLOW_STEPS+1];
} BMFlow;

static inline float flow_ease(float x) {
    if (x <= 0) return 0;
    if (x >= 1) return 1;
    return x*x*(3-2*x);
}

static inline BMFlow bm_flow(int corner, int side, uint64_t ms, int stretch, int impact) {
    BMFlow mesh;
    const bool right = corner & 1, lower = corner >= 2;
    const float clock = (ms % 120000) * (6.28318530718f / 120000.f);
    const float a = clock*(18+corner*2) + corner*1.713f;
    const float b = clock*(33-corner*3) - corner*.736f;
    const float strength = flow_ease((float)ms / 1200.f);
    const float tip = right ? 165.f : 251.f;
    float wave = 0;
    if (lower && impact > 0) {
        float t = impact / 1000.f;
        wave = 8.f*sinf(t*10.f)*(1-t)*flow_ease(t*7.f);
    }
    for (int i=0; i<=FLOW_STEPS; ++i) {
        int at = side*i/FLOW_STEPS;
        mesh.screen[i] = at;
        float pos = (float)at / side;
        float x = 360.f*(right ? 1-pos : pos);
        float y = 360.f*(lower ? 1-pos : pos);
        float dx = 0, dy = 0;
        if (i && i != FLOW_STEPS && ms) {
            dx = strength*(3.25f*sinf(.042f*x-a)+1.4f*sinf(.075f*x+b));
            dy = strength*(3.65f*sinf(.038f*y-b)+1.45f*sinf(.077f*y+a));
            // Hold the neck over the release point as the droplet grows.
            if (!lower) {
                dx *= flow_ease(fabsf(x-(right ? 135.f : 39.f)) / 65.f);
                dy += (float)stretch*.001f*flow_ease((y-tip+111.f)/92.f);
            } else {
                float ripple = 1-flow_ease(fabsf(y-(right ? 94.f : 166.f))/112.f);
                dy += wave*ripple;
                dx -= wave*.38f;
            }
        }
        mesh.u[i] = pos + (right ? dx : -dx)/360.f;
        mesh.v[i] = pos + (lower ? dy : -dy)/360.f;
    }
    return mesh;
}
