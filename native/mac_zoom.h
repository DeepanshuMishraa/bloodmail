#pragma once
#import <Foundation/Foundation.h>
#include "window.h"

enum { MinHeight = 420, ZoomStep = 10, MaxZoom = 150 };

static inline NSInteger saved_zoom(NSInteger percent) {
    return percent >= 100 && percent <= MaxZoom && percent % ZoomStep == 0 ? percent : 100;
}

// Keep the preferred size while a smaller window temporarily limits zoom.
static inline NSInteger fitted_zoom(NSInteger preferred, NSSize size) {
    // The widest fixed dialog is 456 points. Allow a 12-point margin
    // even when a tiled window is near the native 560-point minimum.
    NSInteger steps = MIN(size.width * 100 / 480, size.height * 100 / MinHeight) / ZoomStep;
    return MAX(100, MIN(preferred, steps * ZoomStep));
}

static inline NSInteger next_zoom(NSInteger preferred, NSSize size, int64_t command) {
    NSInteger current = fitted_zoom(preferred, size);
    if (command == BM_ACTUAL_SIZE) return 100;
    if (command == BM_ZOOM_OUT) return MAX(100, current - ZoomStep);
    NSInteger next = fitted_zoom(MIN(MaxZoom, current + ZoomStep), size);
    return next > current ? next : preferred;
}

static inline NSRect zoom_rect(NSRect r, CGFloat scale) {
    return NSMakeRect(r.origin.x * scale, r.origin.y * scale, r.size.width * scale, r.size.height * scale);
}

static inline NSPoint layout_point(NSPoint p, CGFloat scale) {
    return NSMakePoint(floor(p.x / scale), floor(p.y / scale));
}
