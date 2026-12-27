#pragma once
#import <Foundation/Foundation.h>
#include "bitmaps.h"

// Each AppKit canvas retains one display list. Intermediate animation frames
// can update it in place without retaining a second copy of the user's mail.
typedef enum { Box, Print, Image, Mascot, MailImage, Gradient } Op;
typedef struct {
    NSRect rect, clip;
    uint32_t color;
    // Gradients reuse the two text fields, keeping the display list compact.
    union { uint32_t length; uint32_t shoulder; };
    union { uint32_t offset; uint32_t middle; };
    uint32_t bottom;
    uint16_t weight;
    uint8_t op, alpha, radius, size, align;
    const Bitmap *bitmap;
    float cosine, sine;
} Command;
typedef struct {
    Command *ops;
    size_t count, capacity, previous;
    uint8_t *text;
    size_t used, bytes;
    NSPoint origin;
    NSRect bounds, clip, dirty;
    bool glass, partial;
} Scene;

static void scene_reset(Scene *s, NSRect r, bool onGlass, bool intermediate) {
    s->partial = intermediate && s->count && s->glass == onGlass && NSEqualRects(s->bounds, r);
    s->dirty = NSZeroRect;
    s->previous = s->count;
    s->count = s->used = 0;
    s->origin = r.origin;
    s->bounds = s->clip = r;
    s->glass = onGlass;
}

// Compare in place only during timed transitions. Input, resize, appearance
// and data changes always get a full redraw. An unchanged text command has
// the same offset, so its original bytes are still ahead of the write cursor.
static bool unchanged(const Command *a, const Command *b) {
    return a->op == b->op && a->color == b->color && a->bottom == b->bottom && a->alpha == b->alpha &&
           a->radius == b->radius && a->size == b->size && a->weight == b->weight &&
           a->align == b->align && a->bitmap == b->bitmap && a->cosine == b->cosine &&
           a->sine == b->sine && a->offset == b->offset && a->length == b->length &&
           NSEqualRects(a->rect, b->rect) && NSEqualRects(a->clip, b->clip);
}

static bool scene_record(Scene *s, Command cmd, Bytes label) {
    if (!s || cmd.rect.size.width <= 0 || cmd.rect.size.height <= 0 ||
        !NSIntersectsRect(cmd.rect, s->clip)) return false;
    if (label) {
        while (s->used + cmd.length > s->bytes) {
            size_t cap = s->bytes ? 2 * s->bytes : 4096;
            if (cap > 1048576) return false;
            uint8_t *data = realloc(s->text, cap);
            if (!data) return false;
            s->text = data;
            s->bytes = cap;
        }
        cmd.offset = (uint32_t)s->used;
    }
    if (s->count == s->capacity) {
        size_t cap = s->capacity ? 2 * s->capacity : 128;
        if (cap > 65536) return false;
        Command *ops = realloc(s->ops, cap * sizeof(Command));
        if (!ops) return false;
        s->ops = ops;
        s->capacity = cap;
    }
    cmd.clip = s->clip;
    Command *slot = &s->ops[s->count];
    if (s->partial) {
        if (s->count < s->previous) {
            if (unchanged(slot, &cmd) && (!label || !memcmp(s->text + s->used, label, cmd.length))) {
                s->count++;
                if (label) s->used += cmd.length;
                return true;
            }
            s->dirty = NSUnionRect(s->dirty, slot->rect);
        }
        s->dirty = NSUnionRect(s->dirty, cmd.rect);
    }
    *slot = cmd;
    s->count++;
    if (label) {
        memcpy(s->text + s->used, label, cmd.length);
        s->used += cmd.length;
    }
    return true;
}

static NSRect scene_damage(Scene *s) {
    // Include commands that disappeared, such as a fading hover background.
    for (size_t i = s->count; i < s->previous; ++i)
        s->dirty = NSUnionRect(s->dirty, s->ops[i].rect);
    if (NSIsEmptyRect(s->dirty)) return NSZeroRect;
    NSRect local = NSOffsetRect(s->dirty, -s->origin.x, -s->origin.y);
    return NSInsetRect(local, -4, -4);
}
