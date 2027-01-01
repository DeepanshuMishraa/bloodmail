#pragma once
#include "window.h"
#include <X11/Xlib.h>
#include <X11/Xutil.h>
#include <X11/Xft/Xft.h>
#include <X11/extensions/Xrender.h>
#include <math.h>

// Both corner masks use non-negative squared distances. No domain errors
// or errno handling are needed, so Clang can emit a single square root.
static inline double bm_corner_sqrt(double squared) {
#if defined(__clang__) && __has_builtin(__builtin_elementwise_sqrt)
    return __builtin_elementwise_sqrt(squared);
#else
    return sqrt(squared);
#endif
}

typedef struct {
    Display *display;
    int screen, depth, width, height, scale;
    Window window;
    Visual *visual;
    Colormap colors;
    bool argb;
    Pixmap pixels;
    Picture canvas;
    GC gc;
    XIM method;
    XIC input;
    Atom wm_delete, net_state, max_x, max_y, moveresize, clipboard, utf8, targets, paste;
    Cursor cursors[6];
    int pointer;
    char *selection;
    int pipe_fd[2];
    int root_x, root_y;
} Desktop;

extern Desktop desktop;
static inline int bm_px(int64_t point) {
    int64_t n = point * desktop.scale + 50;
    return (int)((n < 0 ? n - 99 : n) / 100);
}

static inline int bm_span(int64_t start, int64_t length) {
    return bm_px(start + length) - bm_px(start);
}

static inline int bm_point(int pixel) {
    int64_t n = (int64_t)pixel * 100 + 49;
    return (int)((n < 0 ? n - desktop.scale + 1 : n) / desktop.scale);
}

static inline int bm_logical(int pixels) {
    return (pixels * 100 + desktop.scale / 2) / desktop.scale;
}

void bm_allocate(int width, int height);
void bm_damage(int64_t x, int64_t y, int64_t w, int64_t h);
void bm_restore(void);
void bm_dispose_fonts(void);
void bm_dispose_outlines(void);
