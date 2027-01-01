#include "linux.c"
#include <assert.h>
#include <png.h>

static void check_icon(const unsigned long *words, unsigned size, unsigned margin) {
    char path[64];
    if (size == 256) strcpy(path, "assets/bloodmail.png");
    else snprintf(path, sizeof path, "assets/bloodmail-%u.png", size);
    png_image image = {.version = PNG_IMAGE_VERSION};
    assert(png_image_begin_read_from_file(&image, path));
    assert(image.width == size && image.height == size);
    image.format = PNG_FORMAT_RGBA;
    uint8_t *rgba = malloc(PNG_IMAGE_SIZE(image));
    assert(rgba && png_image_finish_read(&image, NULL, rgba, 0, NULL));
    unsigned left = size, top = size, right = 0, bottom = 0;
    for (unsigned y = 0; y < size; ++y) {
        for (unsigned x = 0; x < size; ++x) {
            unsigned i = y * size + x;
            const uint8_t *p = rgba + 4 * i;
            uint32_t argb = (uint32_t)p[3] << 24 | (uint32_t)p[0] << 16 | (uint32_t)p[1] << 8 | p[2];
            assert((uint32_t)words[i] == argb);
            if (!x || !y || x + 1 == size || y + 1 == size) assert(!p[3]);
            if (p[3] < 128) continue;
            if (x < left) left = x;
            if (x > right) right = x;
            if (y < top) top = y;
            if (y > bottom) bottom = y;
        }
    }
    assert(left == margin && top == margin && right == size - 1 - margin && bottom == size - 1 - margin);
    free(rgba);
    png_image_free(&image);
}

int main(void) {
    D = XOpenDisplay(NULL);
    assert(D);
    W = XCreateSimpleWindow(D, DefaultRootWindow(D), 0, 0, 1, 1, 0, 0, 0);
    install_icon();
    Atom type;
    int format;
    unsigned long count, remaining;
    unsigned char *data;
    assert(XGetWindowProperty(D, W, atom("_NET_WM_ICON"), 0, 100000, False, XA_CARDINAL,
                              &type, &format, &count, &remaining, &data) == Success);
    assert(type == XA_CARDINAL && format == 32 && !remaining);
    const unsigned long *words = (const unsigned long *)data;
    const unsigned sizes[] = {16, 24, 32, 48, 64, 128, 256};
    size_t at = 0;
    for (size_t i = 0; i < sizeof sizes / sizeof *sizes; ++i) {
        unsigned size = sizes[i];
        assert(at + 2 + size * size <= count);
        assert(words[at] == size && words[at + 1] == size);
        check_icon(words + at + 2, size, size < 64 ? 1 : size / 32);
        at += 2 + size * size;
    }
    assert(at == count);
    XFree(data);
    XDestroyWindow(D, W);
    XCloseDisplay(D);
    return 0;
}
