// Optional desktop notifications. Use the existing X11 wait loop and a
// private D-Bus connection: no helper process, argv mail text or poll timer.
#pragma once
#include <dlfcn.h>
#include <poll.h>

typedef struct sd_bus Bus;
typedef struct sd_bus_message BusMessage;
typedef struct sd_bus_slot BusSlot;
typedef struct sd_bus_error BusError;
typedef int (*BusHandler)(BusMessage *, void *, BusError *);

static struct {
    void *library;
    int (*open_user)(Bus **);
    Bus *(*flush_close_unref)(Bus *);
    int (*get_fd)(Bus *);
    int (*get_events)(Bus *);
    int (*get_timeout)(Bus *, uint64_t *);
    int (*set_method_call_timeout)(Bus *, uint64_t);
    int (*process)(Bus *, BusMessage **);
    int (*match_signal_async)(Bus *, BusSlot **, const char *, const char *, const char *, const char *,
                              BusHandler, BusHandler, void *);
    int (*call_method_async)(Bus *, BusSlot **, const char *, const char *, const char *, const char *,
                             BusHandler, void *, const char *, ...);
    int (*emit_signal)(Bus *, const char *, const char *, const char *, const char *, ...);
    int (*add_match_async)(Bus *, BusSlot **, const char *, BusHandler, BusHandler, void *);
    int (*message_read)(BusMessage *, const char *, ...);
    int (*message_is_method_error)(BusMessage *, const char *);
    const char *(*message_get_sender)(BusMessage *);
} bus_api;

static bool load_bus(void) {
    static void *lib;
    if (lib) return true;
    lib = dlopen("libsystemd.so.0", RTLD_LOCAL | RTLD_NOW);
    if (!lib) lib = dlopen("libelogind.so.0", RTLD_LOCAL | RTLD_NOW);
    if (!lib) return false;
#define BUS_API(member) if (!(bus_api.member = dlsym(lib, "sd_bus_" #member))) goto missing
    BUS_API(open_user); BUS_API(flush_close_unref); BUS_API(get_fd); BUS_API(get_events);
    BUS_API(get_timeout); BUS_API(set_method_call_timeout); BUS_API(process);
    BUS_API(match_signal_async); BUS_API(call_method_async); BUS_API(message_read); BUS_API(message_get_sender);
    BUS_API(message_is_method_error);
#undef BUS_API
    bus_api.emit_signal = dlsym(lib, "sd_bus_emit_signal");
    bus_api.add_match_async = dlsym(lib, "sd_bus_add_match_async");
    bus_api.library = lib;
    return true;
missing:
    dlclose(lib);
    lib = NULL;
    return false;
}

#define NOTIFICATIONS "org.freedesktop.Notifications"
#define NOTIFY_PATH "/org/freedesktop/Notifications"
static Bus *mail_bus;
static Input mail_input;
static struct MailSlot { int64_t token; uint32_t id; char owner[64]; } mail_slots[64];

static int on_mail_signal(BusMessage *msg, void *data, BusError *err) {
    (void)err;
    uint32_t id;
    const char *action, *owner = bus_api.message_get_sender(msg);
    if (!owner || bus_api.message_read(msg, "u", &id) <= 0 || !id) return 0;
    int64_t kind = 0;
    if (data) {
        if (bus_api.message_read(msg, "s", &action) <= 0) return 0;
        if (!strcmp(action, "default") || !strcmp(action, "open")) kind = BM_MAIL_OPEN;
        else if (!strcmp(action, "archive")) kind = BM_MAIL_ARCHIVE;
        else if (!strcmp(action, "read")) kind = BM_MAIL_READ;
        else if (!strcmp(action, "delete")) kind = BM_MAIL_DELETE;
        else return 0;
    }
    for (size_t i = 0; i < 64; ++i) {
        struct MailSlot *s = &mail_slots[i];
        if (s->id != id || strcmp(owner, s->owner)) continue;
        if (kind) mail_input = (Input){.kind=kind, .key=s->token};
        *s = (struct MailSlot){0};
        break;
    }
    return 0;
}

static int closed_mail(BusMessage *msg, void *data, BusError *err) {
    (void)msg; (void)data; (void)err;
    return 0;
}

static void close_mail(const char *owner, uint32_t id) {
    if (id && owner) bus_api.call_method_async(mail_bus, NULL, owner, NOTIFY_PATH, NOTIFICATIONS,
        "CloseNotification", closed_mail, NULL, "u", id);
}

static int mail_result(BusMessage *msg, void *data, BusError *err) {
    (void)err;
    int64_t token = (intptr_t)data;
    struct MailSlot *s = &mail_slots[token % 64];
    uint32_t id = 0;
    const char *owner = bus_api.message_get_sender(msg);
    if (bus_api.message_read(msg, "u", &id) <= 0 || !id || !owner || strlen(owner) >= sizeof(s->owner)) {
        if (s->token == token) {
            mail_input = (Input){.kind=BM_MAIL_FAILED, .key=token};
            *s = (struct MailSlot){0};
        }
    } else if (s->token != token) close_mail(owner, id);
    else {
        s->id = id;
        strcpy(s->owner, owner);
    }
    return 0;
}

static void drop_mail_bus(void) {
    if (mail_bus) mail_bus = bus_api.flush_close_unref(mail_bus);
    memset(mail_slots, 0, sizeof(mail_slots));
    mail_input = (Input){0};
}

int32_t bm_mail_enable(int32_t enable) {
    if (enable) return getenv("DBUS_SESSION_BUS_ADDRESS") && load_bus();
    if (mail_bus) {
        for (size_t i = 0; i < 64; ++i) close_mail(mail_slots[i].owner, mail_slots[i].id);
        drop_mail_bus();
    }
    return 1;
}

static bool start_mail_bus(void) {
    if (mail_bus) return true;
    if (!bm_mail_enable(1) || bus_api.open_user(&mail_bus) < 0) return false;
    bus_api.set_method_call_timeout(mail_bus, 4000000);
    if (bus_api.match_signal_async(mail_bus, NULL, NOTIFICATIONS, NOTIFY_PATH, NOTIFICATIONS,
            "ActionInvoked", on_mail_signal, NULL, (void *)1) < 0 ||
        bus_api.match_signal_async(mail_bus, NULL, NOTIFICATIONS, NOTIFY_PATH, NOTIFICATIONS,
            "NotificationClosed", on_mail_signal, NULL, NULL) < 0) {
        drop_mail_bus();
        return false;
    }
    return true;
}

static bool gnome_banners_enabled(void) {
    static void *gio;
    if (!gio) gio = dlopen("libgio-2.0.so.0", RTLD_LOCAL | RTLD_NOW);
    if (!gio) return false;
    void *(*source)(void) = dlsym(gio, "g_settings_schema_source_get_default");
    void *(*lookup)(void *, const char *, int) = dlsym(gio, "g_settings_schema_source_lookup");
    int (*has_key)(void *, const char *) = dlsym(gio, "g_settings_schema_has_key");
    void (*release)(void *) = dlsym(gio, "g_settings_schema_unref");
    void *(*create)(void *, void *, const char *) = dlsym(gio, "g_settings_new_full");
    int (*get)(void *, const char *) = dlsym(gio, "g_settings_get_boolean");
    void (*unref)(void *) = dlsym(gio, "g_object_unref");
    if (!source || !lookup || !has_key || !release || !create || !get || !unref) return false;
    void *schemas = source();
    void *schema = schemas ? lookup(schemas, "org.gnome.desktop.notifications", 1) : NULL;
    if (!schema) return false;
    void *settings = has_key(schema, "show-banners") ? create(schema, NULL, NULL) : NULL;
    release(schema);
    if (!settings) return false;
    bool enabled = get(settings, "show-banners");
    unref(settings);
    return enabled;
}

static int alert_policy(BusMessage *msg, void *data, BusError *err) {
    (void)err;
    intptr_t request = (intptr_t)data;
    int value = 0;
    if (bus_api.message_read(msg, "v", "b", &value) > 0) {
        if (value) return 0;
    } else if (bus_api.message_is_method_error(msg, "org.freedesktop.DBus.Error.NoReply") > 0 ||
               bus_api.message_is_method_error(msg, "org.freedesktop.DBus.Error.AccessDenied") > 0) return 0;
    bm_play(request & 255, request >> 8);
    return 0;
}

void bm_alert_sound(int32_t id, int32_t volume) {
    if (volume <= 0 || volume > 100 || (id != BM_SOUND_INBOX && id != BM_SOUND_EVENT)) return;
    const char *desktop_name = getenv("XDG_CURRENT_DESKTOP");
    if (desktop_name && strstr(desktop_name, "GNOME")) {
        if (gnome_banners_enabled()) bm_play(id, volume);
        return;
    }
    if (!start_mail_bus()) { bm_play(id, volume); return; }
    intptr_t request = (volume << 8) | id;
    bus_api.call_method_async(mail_bus, NULL, NOTIFICATIONS, NOTIFY_PATH, "org.freedesktop.DBus.Properties",
        "Get", alert_policy, (void *)request, "ss", NOTIFICATIONS, "Inhibited");
}

// The summary is plain text. The body can be interpreted as markup by
// the desktop, so never allow a sender to insert tags or remote resources.
static char *mail_escape(char *out, SLICE(text)) {
    for (size_t i = 0; i < text_len; ++i) {
        switch (text[i]) {
            case '&': memcpy(out, "&amp;", 5); out += 5; break;
            case '<': memcpy(out, "&lt;", 4); out += 4; break;
            case '>': memcpy(out, "&gt;", 4); out += 4; break;
            default: *out++ = (char)text[i]; break;
        }
    }
    return out;
}

int32_t bm_mail_alert(int64_t token, SLICE(sender), SLICE(subject), SLICE(preview), int32_t priority, int32_t volume) {
    if (token <= 0 || sender_len > 100 || subject_len > 180 || preview_len > 220 || !start_mail_bus()) return 0;
    char title[101] = {0}, body[2002];
    if (sender_len) memcpy(title, sender, sender_len);
    char *end = mail_escape(body, subject, subject_len);
    if (preview_len) *end++ = '\n';
    *mail_escape(end, preview, preview_len) = 0;
    struct MailSlot *s = &mail_slots[token % 64];
    close_mail(s->owner, s->id);
    *s = (struct MailSlot){.token=token};
    int result = bus_api.call_method_async(mail_bus, NULL, NOTIFICATIONS, NOTIFY_PATH, NOTIFICATIONS,
        "Notify", mail_result, (void *)(intptr_t)token, "susssasa{sv}i",
        "Bloodmail", 0u, "mail-unread", title, body, 8,
        "default", "Open", "archive", "Archive", "read", "Mark as read", "delete", "Delete",
        5, "category", "s", "email.arrived", "desktop-entry", "s", "bloodmail",
        "sound-name", "s", volume < 0 ? "message-new-email" : "",
        "suppress-sound", "b", volume >= 0, "urgency", "y", priority && volume >= 0 ? 2 : 1, -1);
    if (result < 0) { *s = (struct MailSlot){0}; return 0; }
    if (volume > 0) bm_alert_sound(BM_SOUND_INBOX, volume);
    return 1;
}

static bool bus_pollfd(Bus *bus, struct pollfd *fd, int *wait) {
    int events = bus_api.get_events(bus), socket_fd = bus_api.get_fd(bus);
    if (events < 0 || socket_fd < 0) return false;
    *fd = (struct pollfd){socket_fd, (short)events, 0};
    uint64_t until;
    if (bus_api.get_timeout(bus, &until) >= 0 && until != UINT64_MAX) {
        struct timespec ts;
        clock_gettime(CLOCK_MONOTONIC, &ts);
        uint64_t now = (uint64_t)ts.tv_sec * 1000000 + ts.tv_nsec / 1000;
        uint64_t ms = until > now ? (until - now + 999) / 1000 : 0;
        if (ms < (uint64_t)*wait) *wait = (int)ms;
    }
    return true;
}

static bool mail_poll(Input *ev, struct pollfd *fd, int *wait) {
    if (!mail_bus) return false;
    int rc;
    do {
        rc = bus_api.process(mail_bus, NULL);
        if (mail_input.kind) { *ev = mail_input; mail_input = (Input){0}; return true; }
    } while (rc > 0);
    if (rc < 0 || !bus_pollfd(mail_bus, fd, wait)) drop_mail_bus();
    return false;
}
#undef NOTIFICATIONS
#undef NOTIFY_PATH

static Bus *launcher_bus;
static int64_t launcher_count;
static int64_t launcher_retry_at;
static int launcher_delay = 250;

static int publish_badge(void) {
    return bus_api.emit_signal(launcher_bus, "/com/canonical/unity/launcherentry/bloodmail",
        "com.canonical.Unity.LauncherEntry", "Update", "sa{sv}", "application://bloodmail.desktop",
        2, "count", "x", launcher_count, "count-visible", "b", launcher_count > 0);
}

static int launcher_changed(BusMessage *msg, void *data, BusError *err) {
    (void)data; (void)err;
    const char *name, *old, *owner;
    if (launcher_count && bus_api.message_read(msg, "sss", &name, &old, &owner) > 0 && *owner) return publish_badge();
    return 0;
}

static void retry_launcher(void) {
    if (launcher_bus) launcher_bus = bus_api.flush_close_unref(launcher_bus);
    if (!launcher_count) return;
    launcher_retry_at = bm_millis() + launcher_delay;
    if (launcher_delay < 8000) launcher_delay *= 2;
}

void bm_badge(int64_t value) {
    int64_t next = value < 0 ? 1 : value;
    if (launcher_count == next && launcher_bus) return;
    launcher_count = next;
    if (!next) {
        launcher_retry_at = 0;
        launcher_delay = 250;
    }
    if (!launcher_bus) {
        if (!next || launcher_retry_at || !getenv("DBUS_SESSION_BUS_ADDRESS") || !load_bus() || !bus_api.emit_signal) return;
        if (bus_api.open_user(&launcher_bus) < 0) { retry_launcher(); return; }
        if (bus_api.add_match_async)
            bus_api.add_match_async(launcher_bus, NULL, "type='signal',sender='org.freedesktop.DBus',"
                "interface='org.freedesktop.DBus',member='NameOwnerChanged',arg0='com.canonical.Unity'",
                launcher_changed, NULL, NULL);
    }
    if (publish_badge() < 0) retry_launcher();
}

static void launcher_poll(struct pollfd *fd, int *wait) {
    if (launcher_retry_at && bm_millis() >= launcher_retry_at) {
        launcher_retry_at = 0;
        bm_badge(launcher_count);
    }
    if (launcher_bus) {
        int rc;
        do rc = bus_api.process(launcher_bus, NULL); while (rc > 0);
        if (rc < 0 || !bus_pollfd(launcher_bus, fd, wait)) retry_launcher();
        else launcher_delay = 250;
    }
    if (launcher_retry_at) {
        int64_t left = launcher_retry_at - bm_millis();
        if (*wait < 0 || left < *wait) *wait = left > 0 ? (int)left : 0;
    }
}
