#pragma once
#include "window.h"
#include <X11/Xlib.h>
#include <X11/Xutil.h>
#include <X11/Xft/Xft.h>
#include <X11/extensions/Xrender.h>

typedef struct {
    Display *display;
    int screen, depth, width, height, scale;
    Window window;
    Visual *visual;
    Colormap colors;
    bool argb;
    Pixmap pixels;
    XftDraw *draw;
    Picture canvas;
    GC gc;
    XIM method;
    XIC input;
    Atom wm_delete, net_state, max_x, max_y, moveresize, clipboard, utf8, targets, paste;
    Cursor cursors[4];
    int pointer;
    char *selection;
    int pipe_fd[2];
    int root_x, root_y;
} Desktop;

extern Desktop desktop;
void bm_allocate(int width, int height);
void bm_dispose_fonts(void);
void bm_dispose_outlines(void);
