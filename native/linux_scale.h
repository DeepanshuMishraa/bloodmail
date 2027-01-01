#pragma once
#include <X11/Xresource.h>
#include <X11/extensions/Xrandr.h>

static struct {
    int preference, dpi_scale;
    int ideal_w, ideal_h;
    unsigned long resize_serial;
    bool wayland, pending;
    int randr, count;
    XRRMonitorInfo *monitors;
} scaling;

static int scale_override(const char *value) {
    if (!value) return 0;
    if (!strcmp(value, "1")) return 100;
    if (!strcmp(value, "1.25")) return 125;
    if (!strcmp(value, "1.5")) return 150;
    if (!strcmp(value, "1.75")) return 175;
    if (!strcmp(value, "2")) return 200;
    return 0;
}

int32_t bm_set_scale(int32_t percent) {
    int forced = scale_override(getenv("BLOODMAIL_SCALE"));
    scaling.preference = forced ? forced : percent;
    scaling.pending = D != NULL;
    return forced != 0;
}

static int dpi_percent(double dpi) {
    if (!(dpi >= 50 && dpi <= 500)) return 0;
    if (dpi < 108) return 100;
    if (dpi >= 180) return 200;
    return (int)(dpi / 24 + .5) * 25;
}

static int resource_scale(void) {
    Atom type;
    int format;
    unsigned long count, remaining;
    unsigned char *data = NULL;
    int scale = 0;
    if (XGetWindowProperty(D, RootWindow(D, 0), XA_RESOURCE_MANAGER, 0, 262144, False, XA_STRING,
            &type, &format, &count, &remaining, &data) == Success && data && format == 8 && !remaining) {
        XrmDatabase db = XrmGetStringDatabase((char *)data);
        XrmValue value;
        char *kind;
        if (db && XrmGetResource(db, "Xft.dpi", "Xft.Dpi", &kind, &value)) {
            char *end;
            double dpi = strtod(value.addr, &end);
            if (!*end) scale = dpi_percent(dpi);
        }
        if (db) XrmDestroyDatabase(db);
    }
    if (data) XFree(data);
    return scale;
}

static void read_monitors(void) {
    if (scaling.monitors) XRRFreeMonitors(scaling.monitors);
    scaling.count = 0;
    scaling.monitors = XRRGetMonitors(D, DefaultRootWindow(D), True, &scaling.count);
}

static void init_scaling(void) {
    int op, event, error, major, minor;
    const char *session = getenv("XDG_SESSION_TYPE"), *wayland = getenv("WAYLAND_DISPLAY");
    scaling.wayland = (session && !strcmp(session, "wayland")) || (wayland && *wayland) ||
        XQueryExtension(D, "XWAYLAND", &op, &event, &error);
    if (!scaling.wayland) {
        XrmInitialize();
        XSelectInput(D, RootWindow(D, 0), PropertyChangeMask);
        scaling.dpi_scale = resource_scale();
    }
    if (XRRQueryExtension(D, &event, &error) && XRRQueryVersion(D, &major, &minor) &&
            (major > 1 || (major == 1 && minor >= 5))) {
        scaling.randr = event;
        XRRSelectInput(D, DefaultRootWindow(D), RRScreenChangeNotifyMask | RRCrtcChangeNotifyMask |
            RROutputChangeNotifyMask | RRResourceChangeNotifyMask);
        read_monitors();
    }
}

static XRRMonitorInfo monitor_for(int x, int y, int w, int h) {
    XRRMonitorInfo best = {.width=DisplayWidth(D, desktop.screen), .height=DisplayHeight(D, desktop.screen)};
    int64_t overlap = -1;
    for (int i = 0; i < scaling.count; ++i) {
        XRRMonitorInfo m = scaling.monitors[i];
        if (m.width <= 0 || m.height <= 0) continue;
        int left = x > m.x ? x : m.x, top = y > m.y ? y : m.y;
        int right = x+w < m.x+m.width ? x+w : m.x+m.width;
        int bottom = y+h < m.y+m.height ? y+h : m.y+m.height;
        int64_t area = right > left && bottom > top ? (int64_t)(right-left) * (bottom-top) : 0;
        if (area > overlap || (area == overlap && m.primary)) { best = m; overlap = area; }
    }
    return best;
}

static int monitor_scale(XRRMonitorInfo m) {
    if (scaling.preference) return scaling.preference;
    if (scaling.wayland) return 100;
    if (scaling.dpi_scale) return scaling.dpi_scale;
    if (scaling.count < 2 || m.mwidth <= 0 || m.mheight <= 0) return 100;
    double dx = m.width * 25.4 / m.mwidth, dy = m.height * 25.4 / m.mheight;
    if (fabs(dx - dy) > dy * .1) return 100;
    int scale = dpi_percent((dx + dy) / 2);
    return scale ? scale : 100;
}

static int bounded(int value, int minimum, int maximum) {
    if (value > maximum) value = maximum;
    return value < minimum ? minimum : value;
}

static XSizeHints window_size(XRRMonitorInfo monitor, int cx, int cy) {
    XSizeHints hints = {.flags=PMinSize, .min_width=bm_px(560), .min_height=bm_px(420)};
    hints.width = bounded(bm_px(scaling.ideal_w), hints.min_width, monitor.width - 48);
    hints.height = bounded(bm_px(scaling.ideal_h), hints.min_height, monitor.height - 112);
    hints.x = bounded(cx - hints.width/2, monitor.x, monitor.x + monitor.width - hints.width);
    hints.y = bounded(cy - hints.height/2, monitor.y, monitor.y + monitor.height - hints.height);
    return hints;
}

static bool configured_size(const XConfigureEvent *event) {
    if (event->serial < scaling.resize_serial) return false;
    scaling.resize_serial = 0;
    bool width_changed = event->width != desktop.width;
    bool height_changed = event->height != desktop.height;
    if (width_changed && !(maximized & MAXIMIZED_X)) scaling.ideal_w = bm_logical(event->width);
    if (height_changed && !(maximized & MAXIMIZED_Y)) scaling.ideal_h = bm_logical(event->height);
    return width_changed || height_changed;
}

static bool refresh_scale(void) {
    scaling.pending = false;
    int x, y;
    Window child;
    if (!XTranslateCoordinates(D, W, DefaultRootWindow(D), 0, 0, &x, &y, &child)) return false;
    XRRMonitorInfo monitor = monitor_for(x, y, desktop.width, desktop.height);
    int scale = monitor_scale(monitor);
    if (scale == desktop.scale) return false;
    desktop.scale = scale;
    bm_dispose_fonts();
    XSizeHints hints = window_size(monitor, x + desktop.width/2, y + desktop.height/2);
    XSetWMNormalHints(D, W, &hints);
    if (!maximized) {
        scaling.resize_serial = NextRequest(D);
        XMoveResizeWindow(D, W, hints.x, hints.y, hints.width, hints.height);
        bm_allocate(hints.width, hints.height);
    }
    round_window();
    return true;
}
