#pragma once
#include <ctype.h>
#include <wchar.h>

#define AX "org.a11y.atspi."
#define AX_ROOT "/org/a11y/atspi/accessible/root"
#define AX_FRAME "/org/a11y/atspi/accessible/window"
#define AX_NULL "/org/a11y/atspi/null"
#define AX_STATE(n) (UINT64_C(1) << AX_STATE_##n)

enum {
    AX_STATE_ACTIVE = 1, AX_STATE_CHECKED = 4, AX_STATE_DEFUNCT = 6, AX_STATE_EDITABLE = 7,
    AX_STATE_ENABLED = 8, AX_STATE_FOCUSABLE = 11, AX_STATE_FOCUSED = 12, AX_STATE_MODAL = 16,
    AX_STATE_MULTI_LINE = 17, AX_STATE_SELECTABLE = 22, AX_STATE_SELECTED = 23, AX_STATE_SENSITIVE = 24,
    AX_STATE_SHOWING = 25, AX_STATE_SINGLE_LINE = 26, AX_STATE_VISIBLE = 30,
    AX_STATE_INVALID_ENTRY = 36, AX_STATE_CHECKABLE = 41, AX_STATE_READ_ONLY = 43
};

enum {
    AX_ALERT = 2, AX_CHECK = 7, AX_CHECK_MENU = 8, AX_DIALOG = 16, AX_WINDOW = 23, AX_LABEL = 29, AX_ITEM = 32,
    AX_MENU = 35, AX_TAB = 37, AX_PASSWORD = 40, AX_BUTTON = 43, AX_RADIO = 44,
    AX_RADIO_MENU = 45, AX_TEXT = 61, AX_APP = 75, AX_ENTRY = 79, AX_LINK = 88
};
enum { AX_FOCUS = 1, AX_SELECTED = 2, AX_CHECKED = 4, AX_UNREAD = 8, AX_INVALID = 16, AX_READONLY = 32 };

typedef struct {
    char path[64], *name, *text;
    int role, flags, x, y, w, h, caret, anchor, length;
} AccessNode;

static struct {
    int (*new)(Bus **);
    int (*set_address)(Bus *, const char *);
    int (*set_bus_client)(Bus *, int);
    int (*start)(Bus *);
    int (*is_ready)(Bus *);
    int (*get_unique_name)(Bus *, const char **);
    int (*add_fallback)(Bus *, BusSlot **, const char *, BusHandler, void *);
    const char *(*message_get_path)(BusMessage *);
    const char *(*message_get_member)(BusMessage *);
    const char *(*message_get_interface)(BusMessage *);
    int (*message_new_method_return)(BusMessage *, BusMessage **);
    int (*message_open_container)(BusMessage *, char, const char *);
    int (*message_close_container)(BusMessage *);
    int (*message_append)(BusMessage *, const char *, ...);
    BusMessage *(*message_unref)(BusMessage *);
    int (*send)(Bus *, BusMessage *, uint64_t *);
    int (*reply_method_return)(BusMessage *, const char *, ...);
    int (*emit_signal)(Bus *, const char *, const char *, const char *, const char *, ...);
} ax;

static struct {
    Bus *bus, *lookup;
    const char *unique;
    AccessNode *items;
    int used, count, capacity, serial, id, alert;
    bool active, foreground, embedded, tried, resolved;
    char focus[64], registry[64];
} tree;

static AccessNode app_node = {.path=AX_ROOT, .name="Bloodmail", .role=AX_APP};
static AccessNode frame_node = {.path=AX_FRAME, .name="Bloodmail", .role=AX_WINDOW};
static AccessNode removed_node = {.path=AX_NULL, .name=""};

static const char *role_name(int role) {
    switch (role) {
        case AX_APP: return "application";
        case AX_WINDOW: return "frame";
        case AX_DIALOG: return "dialog";
        case AX_LABEL: return "label";
        case AX_ITEM: return "list item";
        case AX_MENU: return "menu item";
        case AX_TAB: return "page tab";
        case AX_ALERT: return "alert";
        case AX_CHECK: return "check box";
        case AX_CHECK_MENU: return "check menu item";
        case AX_RADIO: return "radio button";
        case AX_RADIO_MENU: return "radio menu item";
        case AX_PASSWORD: return "password text";
        case AX_ENTRY: return "entry";
        case AX_TEXT: return "text";
        case AX_LINK: return "link";
        default: return "push button";
    }
}

static uint64_t access_state(const AccessNode *n) {
    if (n == &removed_node) return AX_STATE(DEFUNCT);
    uint64_t state = AX_STATE(ENABLED) | AX_STATE(SENSITIVE) | AX_STATE(SHOWING) | AX_STATE(VISIBLE);
    if (n == &app_node) return state;
    if (n == &frame_node) return state | (tree.active ? AX_STATE(ACTIVE) : 0);
    if (n->role == AX_DIALOG) return state | AX_STATE(MODAL);
    if (n->role != AX_ALERT && (n->role != AX_LABEL || (n->flags & AX_FOCUS))) state |= AX_STATE(FOCUSABLE);
    if (n->role == AX_ITEM || n->role == AX_TAB) state |= AX_STATE(SELECTABLE);
    if (n->role == AX_CHECK || n->role == AX_RADIO || n->role == AX_CHECK_MENU || n->role == AX_RADIO_MENU)
        state |= AX_STATE(CHECKABLE);
    if (n->role == AX_ENTRY || n->role == AX_TEXT || n->role == AX_PASSWORD) {
        state |= n->role == AX_TEXT ? AX_STATE(MULTI_LINE) : AX_STATE(SINGLE_LINE);
        state |= n->flags & AX_READONLY ? AX_STATE(READ_ONLY) : AX_STATE(EDITABLE);
    }
    if (tree.active && (n->flags & AX_FOCUS)) state |= AX_STATE(FOCUSED);
    if (n->flags & AX_SELECTED) state |= AX_STATE(SELECTED);
    if (n->flags & AX_CHECKED) state |= AX_STATE(CHECKED);
    if (n->flags & AX_INVALID) state |= AX_STATE(INVALID_ENTRY);
    return state;
}

static AccessNode *access_node(const char *path, int *index) {
    *index = 0;
    if (!strcmp(path, AX_ROOT)) return &app_node;
    if (!strcmp(path, AX_FRAME)) return &frame_node;
    for (int i = 0; i < tree.count; ++i) {
        if (!strcmp(tree.items[i].path, path)) { *index = i; return &tree.items[i]; }
    }
    *index = -1;
    return &removed_node;
}

static int access_children(BusMessage *call, int count, AccessNode *children) {
    BusMessage *msg;
    int rc = ax.message_new_method_return(call, &msg);
    if (rc < 0) return rc;
    rc = ax.message_open_container(msg, 'a', "(so)");
    for (int i = 0; rc >= 0 && i < count; ++i)
        rc = ax.message_append(msg, "(so)", tree.unique, children[i].path);
    if (rc >= 0) rc = ax.message_close_container(msg);
    if (rc >= 0) rc = ax.send(tree.bus, msg, NULL);
    ax.message_unref(msg);
    return rc;
}

static int char_count(const char *s, size_t bytes) {
    int count = 0;
    for (size_t i = 0; i < bytes && s[i]; ++i) count += (s[i] & 0xc0) != 0x80;
    return count;
}

static char *at_char(char *s, int offset) {
    while (*s && offset-- > 0) {
        do ++s; while ((*s & 0xc0) == 0x80);
    }
    return s;
}

static char *sentence_end(char *p, bool before_space) {
    while (*p) {
        if (*p == '\n') return p + 1;
        if (!strncmp(p, "。", 3) || !strncmp(p, "！", 3) || !strncmp(p, "？", 3)) {
            p += 3;
        } else if (strchr(".!?", *p)) {
            ++p;
            while (*p && strchr("\"')]}!?.", *p)) ++p;
            if (*p && !isspace((unsigned char)*p)) continue;
        } else {
            ++p;
            continue;
        }
        if (before_space) return p;
        while (*p && *p != '\n' && isspace((unsigned char)*p)) ++p;
        return *p == '\n' ? p + 1 : p;
    }
    return p;
}

#define AX_REPLY(...) ax.reply_method_return(call, __VA_ARGS__)
#define AX_METHOD(s) (!strcmp(method, s))

static int access_text(BusMessage *call, const char *method, AccessNode *n) {
    if (AX_METHOD("ScrollSubstringTo") || AX_METHOD("SetCaretOffset")) return AX_REPLY("b", 0);
    if (AX_METHOD("GetNSelections")) return AX_REPLY("i", n->caret != n->anchor);
    if (!n->text) return 0;
    if (AX_METHOD("GetSelection")) return AX_REPLY("ii",
        n->caret < n->anchor ? n->caret : n->anchor, n->caret > n->anchor ? n->caret : n->anchor);
    int start, end;
    unsigned boundary;
    if (AX_METHOD("GetText")) {
        if (bus_api.message_read(call, "ii", &start, &end) <= 0) return -EINVAL;
        if (end < 0 || end > n->length) end = n->length;
        if (start < 0 || start > end) start = end;
    } else if (AX_METHOD("GetCharacterAtOffset")) {
        if (bus_api.message_read(call, "i", &start) <= 0) return -EINVAL;
        wchar_t ch = 0;
        if (start >= 0 && start < n->length) mbtowc(&ch, at_char(n->text, start), 4);
        return AX_REPLY("i", (int)ch);
    } else if (AX_METHOD("GetStringAtOffset") || AX_METHOD("GetTextAtOffset")) {
        if (bus_api.message_read(call, "iu", &start, &boundary) <= 0) return -EINVAL;
        if (start < 0 || start > n->length) return AX_REPLY("sii", "", -1, -1);
        end = start;
        if (!boundary) {
            if (end < n->length) ++end;
        } else if (AX_METHOD("GetStringAtOffset") ? boundary == 2 : boundary == 3 || boundary == 4) {
            char *offset = at_char(n->text, start), *first = n->text, *next;
            while (*(next = sentence_end(first, boundary == 4)) && next <= offset) first = next;
            start = char_count(n->text, first - n->text);
            end = start + char_count(first, next - first);
        } else {
            bool word = boundary == 1 || (AX_METHOD("GetTextAtOffset") && boundary == 2);
            char *p = at_char(n->text, start), *q = p;
            while (p > n->text && p[-1] != '\n' && (!word || !isspace((unsigned char)p[-1]))) {
                do --p; while (p > n->text && (*p & 0xc0) == 0x80);
                --start;
            }
            while (*q && *q != '\n' && (!word || !isspace((unsigned char)*q))) { q = at_char(q, 1); ++end; }
            if (*q) ++end;
        }
    } else return 0;
    char *a = at_char(n->text, start), *b = at_char(a, end - start);
    char tail = *b;
    *b = 0;
    int rc = AX_METHOD("GetText") ? AX_REPLY("s", a) : AX_REPLY("sii", a, start, end);
    *b = tail;
    return rc;
}

static int access_call(BusMessage *call, void *data, BusError *err) {
    (void)data; (void)err;
    const char *method = ax.message_get_member(call), *iface = ax.message_get_interface(call);
    if (!method || !iface || !tree.unique) return 0;
    if (!strcmp(iface, AX "Cache") && AX_METHOD("GetItems")) return AX_REPLY("a((so)(so)(so)iiassusau)", 0);
    int index;
    AccessNode *n = access_node(ax.message_get_path(call), &index);
    bool root = n == &app_node, frame = n == &frame_node;
    const char *parent = root || frame ? AX_ROOT : n == &removed_node ? AX_NULL : AX_FRAME;
    int count = root ? 1 : frame ? tree.count : 0;
    AccessNode *children = root ? &frame_node : tree.items;
    if (tree.count && tree.items[0].role == AX_DIALOG) {
        if (frame) count = 1;
        else if (n == tree.items) { ++children; count = tree.count - 1; }
        else if (index > 0) { --index; parent = tree.items[0].path; }
    }
    if (!strcmp(iface, "org.freedesktop.DBus.Properties")) {
        const char *key, *prop;
        if (AX_METHOD("Set") && root && bus_api.message_read(call, "ssv", &key, &prop, "i", &tree.id) > 0)
            return AX_REPLY("");
        if (!AX_METHOD("Get") || bus_api.message_read(call, "ss", &key, &prop) <= 0) return 0;
        if (!strcmp(prop, "Name")) return AX_REPLY("v", "s", n->name);
        if (!strcmp(prop, "Parent")) return AX_REPLY("v", "(so)",
            root ? tree.registry : tree.unique, parent);
        if (!strcmp(prop, "ChildCount")) return AX_REPLY("v", "i", count);
        if (!strcmp(prop, "AccessibleId")) return AX_REPLY("v", "s", n->path);
        if (!strcmp(prop, "CharacterCount")) return AX_REPLY("v", "i", n->length);
        if (!strcmp(prop, "CaretOffset")) return AX_REPLY("v", "i", n->caret);
        if (!strcmp(prop, "Id")) return AX_REPLY("v", "i", tree.id);
        if (!strcmp(prop, "ToolkitName")) return AX_REPLY("v", "s", "Bloodmail");
        if (!strcmp(prop, "AtspiVersion")) return AX_REPLY("v", "s", "2.1");
        return AX_REPLY("v", "s", "");
    }
    if (!strcmp(iface, AX "Text")) return access_text(call, method, n);
    if (!strcmp(iface, AX "Component")) {
        unsigned coord;
        int x = n->x, y = n->y;
        if (AX_METHOD("GetSize")) return AX_REPLY("ii", n->w, n->h);
        if (AX_METHOD("GetLayer")) return AX_REPLY("u", frame ? 7u : 3u);
        if (AX_METHOD("GetMDIZOrder")) return AX_REPLY("n", 0);
        if (AX_METHOD("GetAlpha")) return AX_REPLY("d", 1.0);
        if (AX_METHOD("GrabFocus") || AX_METHOD("ScrollTo")) return AX_REPLY("b", 0);
        if (bus_api.message_read(call, "u", &coord) <= 0) return 0;
        if (!coord) {
            Window child;
            XTranslateCoordinates(D, W, DefaultRootWindow(D), x, y, &x, &y, &child);
        }
        if (AX_METHOD("GetExtents")) return AX_REPLY("(iiii)", x, y, n->w, n->h);
        if (AX_METHOD("GetPosition")) return AX_REPLY("ii", x, y);
        return 0;
    }
    if (strcmp(iface, AX "Accessible")) return 0;
    if (AX_METHOD("GetRole")) return AX_REPLY("u", (unsigned)n->role);
    if (AX_METHOD("GetRoleName") || AX_METHOD("GetLocalizedRoleName")) return AX_REPLY("s", role_name(n->role));
    if (AX_METHOD("GetInterfaces")) {
        if (root) return AX_REPLY("as", 2, AX "Accessible", AX "Application");
        if (n->text) return AX_REPLY("as", 3, AX "Accessible", AX "Component", AX "Text");
        return AX_REPLY("as", 2, AX "Accessible", AX "Component");
    }
    if (AX_METHOD("GetState")) {
        uint64_t state = access_state(n);
        return AX_REPLY("au", 2, (uint32_t)state, (uint32_t)(state >> 32));
    }
    if (AX_METHOD("GetApplication")) return AX_REPLY("(so)", tree.unique, AX_ROOT);
    if (AX_METHOD("GetIndexInParent")) return AX_REPLY("i", index);
    if (AX_METHOD("GetChildren")) return access_children(call, count, children);
    if (AX_METHOD("GetChildAtIndex")) {
        int i;
        if (bus_api.message_read(call, "i", &i) <= 0) return -EINVAL;
        if (i < 0 || i >= count) return AX_REPLY("(so)", "", AX_NULL);
        return AX_REPLY("(so)", tree.unique, children[i].path);
    }
    if (AX_METHOD("GetRelationSet")) return AX_REPLY("a(ua(so))", 0);
    if (AX_METHOD("GetAttributes")) {
        if (n->role == AX_ITEM) return AX_REPLY("a{ss}", 1, "unread", n->flags & AX_UNREAD ? "true" : "false");
        return AX_REPLY("a{ss}", 0);
    }
    return 0;
}
#undef AX_REPLY
#undef AX_METHOD

static void access_event(const char *path, const char *event, const char *detail, int a, int b, const char *value) {
    if (!tree.embedded) return;
    ax.emit_signal(tree.bus, path, AX "Event.Object", event, "siiva{sv}", detail, a, b, "s", value, 0);
}

static void access_focus(void) {
    if (!tree.embedded) return;
    const char *path = "";
    for (int i = 0; tree.foreground && i < tree.count; ++i) {
        if (tree.items[i].flags & AX_FOCUS) { path = tree.items[i].path; break; }
    }
    if (tree.active != tree.foreground) {
        tree.active = tree.foreground;
        ax.emit_signal(tree.bus, AX_FRAME, AX "Event.Window", tree.active ? "Activate" : "Deactivate",
                       "siiva{sv}", "", 0, 0, "s", "Bloodmail", 0);
        access_event(AX_FRAME, "StateChanged", "active", tree.active, 0, "");
    }
    if (!strcmp(tree.focus, path)) return;
    if (*tree.focus) access_event(tree.focus, "StateChanged", "focused", 0, 0, "");
    strcpy(tree.focus, path);
    if (*path) access_event(path, "StateChanged", "focused", 1, 0, "");
}

static int access_embedded(BusMessage *msg, void *data, BusError *err) {
    (void)data; (void)err;
    const char *name, *path;
    if (bus_api.message_read(msg, "(so)", &name, &path) <= 0 || strlen(name) >= sizeof tree.registry) return 0;
    strcpy(tree.registry, name);
    tree.embedded = true;
    access_focus();
    return 1;
}

static bool access_open(const char *address) {
    if (strncmp(address, "unix:", 5) || strchr(address, ';') || !load_bus()) return false;
#define AX_API(member) if (!(ax.member = dlsym(bus_api.library, "sd_bus_" #member))) return false
    AX_API(new); AX_API(set_address); AX_API(set_bus_client); AX_API(start); AX_API(is_ready);
    AX_API(get_unique_name); AX_API(add_fallback); AX_API(message_get_path); AX_API(message_get_member);
    AX_API(message_get_interface); AX_API(message_new_method_return); AX_API(message_open_container);
    AX_API(message_close_container); AX_API(message_append); AX_API(message_unref); AX_API(send);
    AX_API(reply_method_return); AX_API(emit_signal);
#undef AX_API
    return ax.new(&tree.bus) >= 0 && ax.set_address(tree.bus, address) >= 0 &&
           ax.set_bus_client(tree.bus, 1) >= 0 &&
           ax.add_fallback(tree.bus, NULL, "/org/a11y/atspi", access_call, NULL) >= 0 &&
           ax.start(tree.bus) >= 0;
}

static int access_address(BusMessage *msg, void *data, BusError *err) {
    (void)data; (void)err;
    const char *address;
    tree.resolved = true;
    if (bus_api.message_read(msg, "s", &address) > 0 && !access_open(address) && tree.bus)
        tree.bus = bus_api.flush_close_unref(tree.bus);
    return 1;
}

static bool access_lookup(void) {
    if (!getenv("DBUS_SESSION_BUS_ADDRESS") || !load_bus() || bus_api.open_user(&tree.lookup) < 0) return false;
    bus_api.set_method_call_timeout(tree.lookup, 2000000);
    return bus_api.call_method_async(tree.lookup, NULL, "org.a11y.Bus", "/org/a11y/bus", "org.a11y.Bus",
                                     "GetAddress", access_address, NULL, "") >= 0;
}

static void access_drop(AccessNode *n) {
    free(n->name);
    free(n->text);
    *n = (AccessNode){0};
}

static void access_close(void) {
    if (tree.lookup) bus_api.flush_close_unref(tree.lookup);
    if (tree.bus) bus_api.flush_close_unref(tree.bus);
    for (int i = 0; i < tree.count; ++i) access_drop(&tree.items[i]);
    free(tree.items);
    tree = (typeof(tree)){.tried=true, .foreground=tree.foreground};
}

static void access_poll(struct pollfd *fd, int *wait) {
    int rc;
    if (tree.lookup) {
        do rc = bus_api.process(tree.lookup, NULL); while (rc > 0 && !tree.resolved);
        if (!tree.resolved && rc >= 0 && bus_pollfd(tree.lookup, fd, wait)) return;
        tree.lookup = bus_api.flush_close_unref(tree.lookup);
        if (!tree.bus) { access_close(); return; }
    }
    if (!tree.bus) return;
    do rc = bus_api.process(tree.bus, NULL); while (rc > 0);
    if (rc < 0) { access_close(); return; }
    if (!tree.unique && ax.is_ready(tree.bus) > 0 &&
        (ax.get_unique_name(tree.bus, &tree.unique) < 0 ||
         bus_api.call_method_async(tree.bus, NULL, AX "Registry", AX_ROOT, AX "Socket", "Embed",
             access_embedded, NULL, "(so)", tree.unique, AX_ROOT) < 0)) {
        access_close();
        return;
    }
    if (!bus_pollfd(tree.bus, fd, wait)) access_close();
}

int32_t bm_access_begin(int32_t active) {
    if (!tree.bus && !tree.lookup && (!tree.tried || (active && !tree.foreground))) {
        const char *disabled = getenv("NO_AT_BRIDGE");
        if (disabled && !strcmp(disabled, "1")) return 0;
        tree.tried = true;
        const char *address = getenv("AT_SPI_BUS_ADDRESS");
        unsigned char *value = NULL;
        if (!address) {
            Atom actual;
            int format;
            unsigned long count, more;
            if (XGetWindowProperty(D, DefaultRootWindow(D), atom("AT_SPI_BUS"), 0, 1024, False, XA_STRING,
                    &actual, &format, &count, &more, &value) == Success && format == 8 && !more)
                address = (const char *)value;
        }
        if (!(address ? access_open(address) : access_lookup())) access_close();
        if (value) XFree(value);
    }
    tree.foreground = active;
    tree.used = 0;
    frame_node.w = desktop.width;
    frame_node.h = desktop.height;
    return tree.bus || tree.lookup;
}

static void access_child(int index, const char *op, const AccessNode *n) {
    if (!tree.embedded) return;
    const char *parent = AX_FRAME;
    if (index && tree.items[0].role == AX_DIALOG) { parent = tree.items[0].path; --index; }
    ax.emit_signal(tree.bus, parent, AX "Event.Object", "ChildrenChanged", "siiva{sv}",
                   op, index, 0, "(so)", tree.unique, n->path, 0);
}

static void access_trim(int used) {
    while (tree.count > used) {
        AccessNode *n = &tree.items[--tree.count];
        access_child(tree.count, "remove", n);
        access_drop(n);
    }
}

static void access_edit(AccessNode *n, char *text) {
    char *old = n->text;
    size_t prefix = 0, a = strlen(old), b = strlen(text);
    while (prefix < a && prefix < b && old[prefix] == text[prefix]) ++prefix;
    while (prefix && (old[prefix] & 0xc0) == 0x80) --prefix;
    while (a > prefix && b > prefix && old[a-1] == text[b-1]) { --a; --b; }
    while ((old[a] & 0xc0) == 0x80) { ++a; ++b; }
    int start = char_count(old, prefix);
    old[a] = 0;
    char tail = text[b];
    text[b] = 0;
    if (a > prefix) access_event(n->path, "TextChanged", "delete", start, char_count(old + prefix, a - prefix), old + prefix);
    if (b > prefix) access_event(n->path, "TextChanged", "insert", start, char_count(text + prefix, b - prefix), text + prefix);
    text[b] = tail;
    free(old);
}

void bm_access_item(int32_t role, int32_t flags, int64_t x, int64_t y, int64_t w, int64_t h,
                    SLICE(name), SLICE(text), uint64_t caret, uint64_t anchor) {
    if ((!tree.bus && !tree.lookup) || !name_len) return;
    if (tree.used >= tree.capacity) {
        int capacity = tree.capacity ? 2 * tree.capacity : 64;
        AccessNode *nodes = reallocarray(tree.items, capacity, sizeof(*nodes));
        if (!nodes) return;
        memset(nodes + tree.capacity, 0, (capacity - tree.capacity) * sizeof(*nodes));
        tree.capacity = capacity;
        tree.items = nodes;
    }
    int i = tree.used;
    AccessNode *n = &tree.items[i];
    bool fresh = !n->name || n->role != role || strlen(n->name) != name_len || memcmp(n->name, name, name_len);
    if (fresh) {
        if (i == 0 && (role == AX_DIALOG || n->role == AX_DIALOG)) access_trim(0);
        if (n->name) { access_child(i, "remove", n); access_drop(n); }
        n->name = copy_bytes(name, name_len);
        if (!n->name) return;
        snprintf(n->path, sizeof n->path, "/org/a11y/atspi/accessible/%d", ++tree.serial);
        n->role = role;
        access_child(i, "add", n);
    } else {
        if ((n->flags ^ flags) & AX_SELECTED) access_event(n->path, "StateChanged", "selected", !!(flags & AX_SELECTED), 0, "");
        if ((n->flags ^ flags) & AX_CHECKED) access_event(n->path, "StateChanged", "checked", !!(flags & AX_CHECKED), 0, "");
        if ((n->flags ^ flags) & AX_INVALID) access_event(n->path, "StateChanged", "invalid-entry", !!(flags & AX_INVALID), 0, "");
    }
    n->flags = flags;
#ifdef S
    n->x = x * S; n->y = y * S; n->w = w * S; n->h = h * S;
#else
    n->x = bm_px(x); n->y = bm_px(y); n->w = bm_span(x, w); n->h = bm_span(y, h);
#endif
    if (role == AX_ENTRY || role == AX_TEXT) {
        if (!n->text || strlen(n->text) != text_len || (text_len && memcmp(n->text, text, text_len))) {
            char *value = copy_bytes(text, text_len);
            if (value) {
                if (n->text) access_edit(n, value);
                n->text = value;
                n->length = char_count(value, text_len);
            }
        }
        if (n->text) {
            int pos = char_count(n->text, caret), mark = char_count(n->text, anchor);
            if (!fresh && (flags & AX_FOCUS)) {
                if (pos != n->caret) access_event(n->path, "TextCaretMoved", "", pos, 0, "");
                if ((pos != mark || n->caret != n->anchor) && (mark != n->anchor || pos != n->caret))
                    access_event(n->path, "TextSelectionChanged", "", 0, 0, "");
            }
            n->caret = pos;
            n->anchor = mark;
        }
    }
    if (fresh && role == AX_ALERT && tree.foreground) tree.alert = i + 1;
    ++tree.used;
}

void bm_access_end(void) {
    access_trim(tree.used);
    tree.count = tree.used;
    access_focus();
    if (tree.alert) {
        AccessNode *n = &tree.items[tree.alert - 1];
        access_event(n->path, "Announcement", "", 2, 0, n->name);
        tree.alert = 0;
    }
}
