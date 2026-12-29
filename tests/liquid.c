#include <assert.h>
#include "liquid.h"

static void check_sheet(int corner) {
    uint8_t *pixels = bm_decode_art(BM_ART_TL + corner);
    assert(pixels);
    unsigned used = 0;
    for (int i=0; i<BM_CORNER_SIDE*BM_CORNER_SIDE; ++i) {
        uint8_t *p = pixels+4*i;
        assert(p[0]<=p[3] && p[1]<=p[3] && p[2]<=p[3]);
        used += p[3] != 0;
    }
    assert(used > BM_CORNER_SIDE*BM_CORNER_SIDE/20 && used < BM_CORNER_SIDE*BM_CORNER_SIDE/2);
    free(pixels);
}

static void check_artwork(void) {
    unsigned used = 0;
    for (int i = BM_ART_SWITCH; i < BM_ART_COUNT; ++i) {
        BMArtFrame r;
        const int side = bm_art_size(i);
        uint8_t *full = bm_decode_art(i);
        uint8_t *packed = bm_art_texture(i, &r);
        assert(full && packed && r.w > 0 && r.h > 0 && r.x >= 0 && r.y >= 0);
        assert(r.x+r.w <= side && r.y+r.h <= side);
        for (int y = 0; y < side; ++y) {
            for (int x = 0; x < side; ++x) {
                const uint8_t *pixel = full + 4*(y*side+x);
                if (y < r.y || y >= r.y+r.h || x < r.x || x >= r.x+r.w) assert(!pixel[3]);
                else assert(!memcmp(pixel, packed + 4*((y-r.y)*r.w + x-r.x), 4));
            }
        }
        used += r.w*r.h*4u;
        free(full);
        free(packed);
    }
    assert(used < 850000);
}

static void check_trails(void) {
    for (int edge=0; edge<4; ++edge) {
        BMArtFrame frame;
        uint8_t *pixels = bm_art_texture(BM_ART_COUNT+edge, &frame);
        assert(pixels && frame.w == ((edge & 1) ? BM_TRAIL_SHORT : BM_TRAIL_LONG));
        assert(frame.h == ((edge & 1) ? BM_TRAIL_LONG : BM_TRAIL_SHORT));
        for (int i=0; i<BM_TRAIL_LONG; ++i) {
            unsigned wet=0;
            for (int j=0; j<BM_TRAIL_SHORT; ++j) {
                unsigned pos = (edge & 1) ? i*frame.w+j : j*frame.w+i;
                uint8_t *p = pixels+4*pos;
                assert(p[0]<=p[3] && p[1]<=p[3] && p[2]<=p[3]);
                wet += p[3] >= 180;
            }
            assert(wet > 1 && wet < BM_TRAIL_SHORT);
        }
        free(pixels);
        for (int t=-1000; t<=1000; t+=5) {
            BMArtFrame r = bm_trail_area(517,317,edge,t);
            assert(r.x>=0 && r.y>=0 && r.x+r.w<=517 && r.y+r.h<=317);
            if (!t) assert(!r.w && !r.h);
            else if (t<0) assert(r.x+r.w==517 && r.y+r.h==317);
            else assert(!r.x && !r.y);
        }
    }
    assert(!bm_trail_area(1,1,4,1000).w && !bm_trail_area(640,1,1,-1001).w);
}

static void check_grid(BMFlow a, int side) {
    assert(a.screen[0] == 0 && a.screen[FLOW_STEPS] == side);
    assert(a.u[0] == 0 && a.u[FLOW_STEPS] == 1 && a.v[0] == 0 && a.v[FLOW_STEPS] == 1);
    for (int i=0; i<FLOW_STEPS; ++i) {
        assert(a.screen[i] < a.screen[i+1]);
        assert(a.u[i] < a.u[i+1] && a.v[i] < a.v[i+1]);
    }
}

int main(void) {
    check_artwork();
    check_trails();
    for (int corner=0; corner<4; ++corner) {
        check_sheet(corner);
        for (int side=24;side<1580;side+=37) {
            BMFlow still=bm_flow(corner,side,0,0,0);
            check_grid(still,side);
            for (int i=0;i<=FLOW_STEPS;++i) {
                assert(still.u[i] == still.v[i]);
                assert(fabsf(side*still.u[i]-still.screen[i])<.001f);
            }
            for (int t=0; t<=120000; t+=471) {
                check_grid(bm_flow(corner,side,t,26000,t%1001),side);
                check_grid(bm_flow(corner,side,t,-4000,t%1001),side);
            }
        }
        // Every tick may move the surface. The pressure and reflection
        // paths agree across the 120 second period.
        BMFlow a=bm_flow(corner,389,2000,0,0);
        BMFlow b=bm_flow(corner,389,2016,0,0);
        BMFlow c=bm_flow(corner,389,122000,0,0);
        assert(a.u[2]!=b.u[2] || a.v[2]!=b.v[2]);
        assert(!memcmp(&a,&c,sizeof a));
    }
    return 0;
}
