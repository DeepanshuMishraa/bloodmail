#include "linux.c"
#include <assert.h>

static void resize_targets(void) {
    int w = desktop.width = bm_px(1140), h = desktop.height = bm_px(740);
    int margin = bm_px(8), reach = bm_px(20);
    for (int i = 0; i < margin; ++i) {
        assert(edge(w/2, i) == 1 && edge(w/2, h-1-i) == 5);
        assert(edge(i, h/2) == 7 && edge(w-1-i, h/2) == 3);
        for (int j = bm_px(13); j < reach; ++j) {
            assert(edge(i, j) == 0 && edge(j, i) == 0);
            assert(edge(w-1-i, j) == 2 && edge(w-1-j, i) == 2);
            assert(edge(w-1-i, h-1-j) == 4 && edge(w-1-j, h-1-i) == 4);
            assert(edge(i, h-1-j) == 6 && edge(j, h-1-i) == 6);
        }
    }
    assert(edge(reach, 0) == 1 && edge(0, reach) == 7);
    assert(edge(w-1-reach, h-1) == 5 && edge(w-1, h-1-reach) == 3);
    assert(edge(-1, -1) == -1 && edge(w, h) == -1);
    assert(edge(margin, margin) == -1 && edge(w-1-margin, h-1-margin) == -1);
    assert(edge(bm_px(27), bm_px(25)) == -1 && edge(w/2, bm_px(25)) == -1);
    for (int x = 21; x <= 83; x += 31) assert(edge(w-bm_px(x), bm_px(25)) == -1);
    maximized = MAXIMIZED_Y;
    assert(edge(0, h/2) == 7 && edge(w-1, h/2) == 3);
    assert(edge(0, 0) == 7 && edge(w-1, h-1) == 3);
    assert(edge(margin-1, h-1) == 7 && edge(w-margin, 0) == 3);
    assert(edge(margin, 0) == -1 && edge(w-1-margin, h-1) == -1);
    assert(edge(w/2, 0) == -1 && edge(w/2, h-1) == -1);
    maximized = MAXIMIZED_X;
    assert(edge(w/2, 0) == 1 && edge(w/2, h-1) == 5);
    assert(edge(0, 0) == 1 && edge(w-1, h-1) == 5);
    assert(edge(w-1, margin-1) == 1 && edge(0, h-margin) == 5);
    assert(edge(0, margin) == -1 && edge(w-1, h-1-margin) == -1);
    assert(edge(0, h/2) == -1 && edge(w-1, h/2) == -1);
    maximized = MAXIMIZED_X | MAXIMIZED_Y;
    assert(edge(w/2, 0) == -1 && edge(w-1, h-1) == -1);
    maximized = 0;
}

static void restored_size(int axes, int width, int height) {
    desktop.scale = 125;
    scaling.ideal_w = 1140;
    scaling.ideal_h = 740;
    desktop.width = bm_px(scaling.ideal_w);
    desktop.height = bm_px(scaling.ideal_h);
    maximized = axes;
    XConfigureEvent resized = {.width=bm_px(1200), .height=bm_px(800)};
    assert(configured_size(&resized));
    assert(scaling.ideal_w == width && scaling.ideal_h == height);
    desktop.width = resized.width;
    desktop.height = resized.height;
    maximized = 0;
    XConfigureEvent restored = {.width=bm_px(width), .height=bm_px(height)};
    assert(configured_size(&restored));
    desktop.scale = dpi_percent(144);
    XRRMonitorInfo monitor = {.width=2560, .height=1440};
    XSizeHints size = window_size(monitor, 1280, 720);
    assert(size.width == width * 3/2 && size.height == height * 3/2);
}

int main(void) {
    const char *overrides[] = {"1", "1.25", "1.5", "1.75", "2"};
    for (int i = 0; i < 5; i++) {
        int percent = 100 + 25 * i;
        assert(scale_override(overrides[i]) == percent);
        assert(dpi_percent(96 + 24 * i) == percent);
        desktop.scale = percent;
        resize_targets();
        for (int x = -1200; x < 3440; ++x) {
            assert(bm_point(bm_px(x)) == x);
            assert(bm_point(bm_px(x) - 1) == x - 1);
            assert(bm_span(x, 17) + bm_span(x + 17, 28) == bm_span(x, 45));
            assert(bm_span(x, 1) >= 1);
            if (x >= 0) assert(bm_logical(bm_px(x)) == x);
        }
    }
    restored_size(MAXIMIZED_Y, 1200, 740);
    restored_size(MAXIMIZED_X, 1140, 800);
    restored_size(MAXIMIZED_X | MAXIMIZED_Y, 1140, 740);
    assert(!scale_override(NULL) && !scale_override("1.5x") && !scale_override("3"));
    assert(!dpi_percent(NAN) && !dpi_percent(INFINITY) && !dpi_percent(0));
    XRRMonitorInfo low = {.width=3440, .height=1440, .mwidth=910, .mheight=381};
    XRRMonitorInfo high = {.width=2560, .height=1440, .mwidth=452, .mheight=254};
    scaling.count = 2;
    assert(monitor_scale(low) == 100);
    assert(monitor_scale(high) == 150);
    high.mheight = 0;
    assert(monitor_scale(high) == 100);
    high.mheight = 120;
    assert(monitor_scale(high) == 100);
    scaling.dpi_scale = 175;
    assert(monitor_scale(low) == 175);
    scaling.wayland = true;
    assert(monitor_scale(low) == 100);
    scaling.preference = 125;
    assert(monitor_scale(low) == 125);

    scaling.ideal_w = 1140;
    scaling.ideal_h = 740;
    desktop.scale = 200;
    XSizeHints requested = window_size(low, 1720, 720);
    desktop.width = requested.width;
    desktop.height = requested.height;
    assert(desktop.width == 2280 && desktop.height == 1328);
    scaling.resize_serial = 85;
    XConfigureEvent stale = {.serial=84, .width=1140, .height=740};
    XConfigureEvent ack = {.serial=85, .width=2280, .height=1328};
    assert(!configured_size(&stale));
    assert(!configured_size(&ack));
    assert(scaling.ideal_w == 1140 && scaling.ideal_h == 740);
    desktop.scale = 100;
    assert(window_size(low, 1720, 720).height == 740);
    desktop.scale = 200;
    XConfigureEvent wider = {.serial=86, .width=2400, .height=1328};
    assert(configured_size(&wider));
    assert(scaling.ideal_w == 1200 && scaling.ideal_h == 740);
    XConfigureEvent user = {.serial=87, .width=1140, .height=900};
    assert(configured_size(&user));
    assert(scaling.ideal_w == 570 && scaling.ideal_h == 450);
    return 0;
}
