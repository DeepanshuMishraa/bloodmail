#include "mac_zoom.h"
#include <assert.h>

int main(void) {
    NSSize full = NSMakeSize(1140, 740);
    assert(saved_zoom(0) == 100 && saved_zoom(-10) == 100);
    assert(saved_zoom(115) == 100 && saved_zoom(200) == 100);
    NSInteger preferred = 100;
    for (NSInteger step = 110; step <= 150; step += 10) {
        preferred = next_zoom(preferred, full, BM_ZOOM_IN);
        assert(preferred == step && saved_zoom(preferred) == step);
        CGFloat scale = step / 100.0;
        NSRect tab = NSMakeRect(100, 20, 80, 30);
        NSRect physical = zoom_rect(tab, scale);
        assert(NSPointInRect(layout_point(NSMakePoint(NSMidX(physical), NSMidY(physical)), scale), tab));
        assert(!NSPointInRect(layout_point(NSMakePoint(NSMaxX(physical) + 0.5, NSMidY(physical)), scale), tab));
        assert(layout_point(NSMakePoint(-0.5, -0.5), scale).x == -1);
    }
    assert(next_zoom(preferred, full, BM_ZOOM_IN) == 150);
    assert(next_zoom(preferred, full, BM_ZOOM_OUT) == 140);
    assert(next_zoom(preferred, full, BM_ACTUAL_SIZE) == 100);
    assert(next_zoom(100, full, BM_ZOOM_OUT) == 100);

    NSSize narrow = NSMakeSize(608, 902);
    assert(next_zoom(100, narrow, BM_ZOOM_IN) == 110);
    assert(fitted_zoom(preferred, NSMakeSize(560, 740)) == 110);
    assert(fitted_zoom(preferred, narrow) == 120);
    assert(fitted_zoom(preferred, NSMakeSize(1140, 503)) == 110);
    assert(fitted_zoom(preferred, NSMakeSize(560, 420)) == 100);
    assert(next_zoom(preferred, narrow, BM_ZOOM_IN) == preferred);
    assert(next_zoom(preferred, narrow, BM_ZOOM_OUT) == 110);
    assert(fitted_zoom(preferred, full) == 150);
    return 0;
}
