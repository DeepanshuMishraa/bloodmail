#include "linux.h"
#include "launch.h"
#include "sound_bank.h"
#include <X11/Xatom.h>
#include <X11/cursorfont.h>
#include <X11/extensions/shape.h>
#include <X11/extensions/XInput2.h>
#include <X11/keysym.h>
#include <X11/Xutil.h>
#include <errno.h>
#include <time.h>
#include <fcntl.h>
#include <locale.h>
#ifdef __GLIBC__
#include <malloc.h>
#endif
#include <poll.h>
#include <signal.h>
#include <spawn.h>
#include <sys/file.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/un.h>
#include <sys/wait.h>
#include <unistd.h>
#include <string.h>

Desktop desktop;
#define D desktop.display
#define W desktop.window
static bool initial;
enum { MAXIMIZED_X = 1, MAXIMIZED_Y = 2 };
static int maximized;
static int reopen_fd = -1;
static int reopen_dir = -1;
static char reopen_name[48];
// Matches the 65536-byte mailto limit in src/mail/mailto.blood.
#define LAUNCH_MAX 65536
static char launch_buf[LAUNCH_MAX];
static size_t launch_len;
static volatile sig_atomic_t shutdown_requested;
static Atom atom(const char *s) { return XInternAtom(D, s, False); }

#include "linux_drop.h"

static void notify(void) {
    char byte = 1;
    ssize_t n = write(desktop.pipe_fd[1], &byte, 1);
    (void)n;
}

static bool private_dir(int fd) {
    struct stat st;
    return !fstat(fd, &st) && S_ISDIR(st.st_mode) && st.st_uid == geteuid() && (st.st_mode & 0777) == 0700;
}

static int home_runtime_dir(const char *home) {
    if (!home || *home != '/') return -1;
    const int flags = O_RDONLY | O_CLOEXEC | O_DIRECTORY | O_NOFOLLOW;
    int parent = open(home, flags);
    if (parent < 0) return -1;
    int dir = -1;
    struct stat st;
    if (!fstat(parent, &st) && st.st_uid == geteuid() && !(st.st_mode & 022) &&
        (!mkdirat(parent, ".bloodmail-runtime", 0700) || errno == EEXIST)) {
        dir = openat(parent, ".bloodmail-runtime", flags);
        if (dir >= 0 && !private_dir(dir)) { close(dir); dir = -1; }
    }
    close(parent);
    return dir;
}

static int runtime_dir(void) {
    const char *runtime = getenv("XDG_RUNTIME_DIR");
    if (runtime && *runtime == '/') {
        int fd = open(runtime, O_RDONLY | O_CLOEXEC | O_DIRECTORY | O_NOFOLLOW);
        if (fd >= 0) {
            if (private_dir(fd)) return fd;
            close(fd);
        }
    }
    int dir = home_runtime_dir(getenv("HOME"));
    return dir >= 0 ? dir : home_runtime_dir(getenv("BLOODMAIL_HOME"));
}

static bool own_peer(int fd) {
    struct ucred peer;
    socklen_t size = sizeof(peer);
    return !getsockopt(fd, SOL_SOCKET, SO_PEERCRED, &peer, &size) && peer.uid == geteuid();
}

static int64_t launch_millis(void) {
    struct timespec now;
    clock_gettime(CLOCK_MONOTONIC, &now);
    return (int64_t)now.tv_sec * 1000 + now.tv_nsec / 1000000;
}

static bool write_deadline(int fd, const void *data, size_t len, int64_t deadline) {
    size_t sent = 0;
    while (sent < len) {
        ssize_t part = write(fd, (const char *)data + sent, len - sent);
        if (part > 0) { sent += (size_t)part; continue; }
        if (part < 0 && errno == EINTR) continue;
        if (part < 0 && (errno == EAGAIN || errno == EWOULDBLOCK)) {
            int64_t left = deadline - launch_millis();
            if (left <= 0) return false;
            struct pollfd pfd = {.fd = fd, .events = POLLOUT};
            if (poll(&pfd, 1, (int)left) <= 0) return false;
            continue;
        }
        return false;
    }
    return true;
}

static bool read_deadline(int fd, void *data, size_t len, int64_t deadline) {
    size_t got = 0;
    while (got < len) {
        ssize_t part = recv(fd, (char *)data + got, len - got, 0);
        if (part > 0) { got += (size_t)part; continue; }
        if (part < 0 && errno == EINTR) continue;
        if (part < 0 && (errno == EAGAIN || errno == EWOULDBLOCK)) {
            int64_t left = deadline - launch_millis();
            if (left <= 0) return false;
            struct pollfd pfd = {.fd = fd, .events = POLLIN};
            if (poll(&pfd, 1, (int)left) <= 0) return false;
            continue;
        }
        return false;
    }
    return true;
}

static int claim_socket(int dir, int fd, SLICE(target)) {
    struct sockaddr_un addr = {.sun_family=AF_UNIX};
    int n = snprintf(addr.sun_path, sizeof(addr.sun_path), "/proc/self/fd/%d/%s", dir, reopen_name);
    if (n < 0 || (size_t)n >= sizeof(addr.sun_path)) return -1;
    socklen_t size = offsetof(struct sockaddr_un, sun_path) + n + 1;
    struct stat st;
    if (!fstatat(dir, reopen_name, &st, AT_SYMLINK_NOFOLLOW)) {
        if (!S_ISSOCK(st.st_mode) || st.st_uid != geteuid()) return -1;
        if (!connect(fd, (struct sockaddr *)&addr, size)) {
            if (!own_peer(fd) || target_len > LAUNCH_MAX) return -1;
            int64_t deadline = launch_millis() + 250;
            unsigned char header[4] = {(unsigned char)(target_len >> 24), (unsigned char)(target_len >> 16),
                (unsigned char)(target_len >> 8), (unsigned char)target_len};
            if (!write_deadline(fd, header, sizeof header, deadline)) return -1;
            return write_deadline(fd, target, target_len, deadline) ? 0 : -1;
        }
        if (errno != ECONNREFUSED || unlinkat(dir, reopen_name, 0)) return -1;
    } else if (errno != ENOENT) return -1;
    if (bind(fd, (struct sockaddr *)&addr, size) || listen(fd, 16)) return -1;
    return 1;
}

int32_t bm_claim_target(int32_t demo, SLICE(target)) {
    snprintf(reopen_name, sizeof(reopen_name), "bloodmail-%llx.sock", (unsigned long long)bm_desktop_key(demo));
    int dir = runtime_dir();
    if (dir < 0) return -1;
    int fd = socket(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC | SOCK_NONBLOCK, 0);
    int result = -1;
    if (fd >= 0 && !flock(dir, LOCK_EX)) {
        result = claim_socket(dir, fd, target, target_len);
        flock(dir, LOCK_UN);
    }
    if (result == 1) { reopen_dir = dir; reopen_fd = fd; }
    else { close(dir); if (fd >= 0) close(fd); }
    return result;
}

int32_t bm_claim(int32_t demo) {
    return bm_claim_target(demo, NULL, 0);
}

static bool reopen_requested(void) {
    int fd = accept4(reopen_fd, NULL, NULL, SOCK_CLOEXEC | SOCK_NONBLOCK);
    if (fd < 0) return false;
    bool ok = own_peer(fd);
    launch_len = 0;
    if (ok) {
        int64_t deadline = launch_millis() + 80;
        unsigned char header[4];
        if (read_deadline(fd, header, sizeof header, deadline)) {
            size_t n = ((size_t)header[0] << 24) | ((size_t)header[1] << 16) | ((size_t)header[2] << 8) | header[3];
            if (n && n <= sizeof(launch_buf) && read_deadline(fd, launch_buf, n, deadline)) launch_len = n;
        }
    }
    close(fd);
    return ok;
}

static void end_session(int signal) {
    int saved = errno;
    shutdown_requested = signal;
    notify();
    errno = saved;
}

static void wm_message(Atom type, long a, long b, long c, long d, long e) {
    XEvent msg = {0};
    msg.xclient.type = ClientMessage;
    msg.xclient.display = D;
    msg.xclient.window = W;
    msg.xclient.message_type = type;
    msg.xclient.format = 32;
    long *p = msg.xclient.data.l;
    p[0] = a; p[1] = b; p[2] = c; p[3] = d; p[4] = e;
    XSendEvent(D, DefaultRootWindow(D), False, SubstructureRedirectMask | SubstructureNotifyMask, &msg);
    XFlush(D);
}

static void round_window(void) {
    int r = maximized ? 0 : bm_px(13), w = desktop.width, h = desktop.height;
    if (r > 48 || w < r*2 || h < r*2) return;
    XRectangle rects[98];
    int n = 0;
    for (int i = 0; i < r; ++i) {
        double dy = r - i - .5;
        int inset = (int)(r + .5 - bm_corner_sqrt(r*r - dy*dy));
        rects[n++] = (XRectangle){inset, i, w - inset*2, 1};
        rects[n++] = (XRectangle){inset, h - 1 - i, w - inset*2, 1};
    }
    rects[n++] = (XRectangle){0, r, w, h - r*2};
    XShapeCombineRectangles(D, W, ShapeBounding, 0, 0, rects, n, ShapeSet, Unsorted);
}

static void install_icon(void) {
    static const uint8_t bytes[] = {
#embed "../assets/bloodmail.argb"
    };
    _Static_assert(sizeof bytes % 4 == 0, "Expected whole ARGB words");
    Atom icon = atom("_NET_WM_ICON");
    enum { min_request_words = 4096, property_header_words = 6, chunk = min_request_words - property_header_words };
    unsigned long data[chunk];
    for (size_t offset = 0; offset < sizeof bytes / 4; offset += chunk) {
        size_t count = sizeof bytes / 4 - offset;
        if (count > chunk) count = chunk;
        for (size_t i = 0; i < count; ++i) {
            const uint8_t *p = bytes + (offset + i) * 4;
            data[i] = (uint32_t)p[0] << 24 | (uint32_t)p[1] << 16 | (uint32_t)p[2] << 8 | p[3];
        }
        XChangeProperty(D, W, icon, XA_CARDINAL, 32, offset ? PropModeAppend : PropModeReplace,
                        (const unsigned char *)data, (int)count);
    }
}

#include "linux_scale.h"

static int mods(unsigned int state);

// XInput2 smooth scrolling: XWayland exposes scroll valuators that change
// continuously for touchpads and wheels. Keep the latest absolute value and
// turn differences into the same pixel steps used by the rest of the UI.
static bool xi_active;
static int xi_opcode = -1;
static int xi_vscroll = -1, xi_hscroll = -1;
static double xi_last_v, xi_last_h;
static double xi_frac_v, xi_frac_h;
static struct timespec xi_scroll_at;
static int64_t xi_pending_delta, xi_pending_x, xi_pending_y, xi_pending_mods;
static bool xi_move_pending;
static int xi_move_x, xi_move_y, xi_move_mods;

static bool xi_recent_scroll(void) {
    if (!xi_scroll_at.tv_sec && !xi_scroll_at.tv_nsec) return false;
    struct timespec now;
    clock_gettime(CLOCK_MONOTONIC, &now);
    long ms = (now.tv_sec - xi_scroll_at.tv_sec) * 1000L +
        (now.tv_nsec - xi_scroll_at.tv_nsec) / 1000000L;
    return ms >= 0 && ms < 150;
}

static void xi_note_scroll(void) { clock_gettime(CLOCK_MONOTONIC, &xi_scroll_at); }

static void xi_init_scroll(void) {
    int count = 0;
    XIDeviceInfo *info = XIQueryDevice(D, XIAllMasterDevices, &count);
    if (!info) return;
    for (int i = 0; i < count; i++) {
        if (info[i].use != XIMasterPointer) continue;
        for (int c = 0; c < info[i].num_classes; c++) {
            XIAnyClassInfo *any = info[i].classes[c];
            if (any->type != XIScrollClass) continue;
            XIScrollClassInfo *scroll = (XIScrollClassInfo *)any;
            double value = 0;
            bool found = false;
            for (int v = 0; v < info[i].num_classes; v++) {
                XIAnyClassInfo *other = info[i].classes[v];
                if (other->type != XIValuatorClass) continue;
                XIValuatorClassInfo *val = (XIValuatorClassInfo *)other;
                if (val->number == scroll->number) { value = val->value; found = true; break; }
            }
            if (!found) continue;
            if (scroll->scroll_type == XIScrollTypeVertical && xi_vscroll < 0) {
                xi_vscroll = scroll->number;
                xi_last_v = value;
            } else if (scroll->scroll_type == XIScrollTypeHorizontal && xi_hscroll < 0) {
                xi_hscroll = scroll->number;
                xi_last_h = value;
            }
        }
        if (xi_vscroll >= 0 || xi_hscroll >= 0) break;
    }
    XIFreeDeviceInfo(info);
}

static int xi_mods(const XIDeviceEvent *e) {
    int m = mods((unsigned int)e->mods.effective);
    if (e->buttons.mask_len > 0 && XIMaskIsSet(e->buttons.mask, 1)) m |= BM_BUTTON;
    return m;
}

static void xi_extract_scroll(const XIDeviceEvent *e, double *dx, double *dy) {
    *dx = 0;
    *dy = 0;
    if (e->valuators.mask_len <= 0 || !e->valuators.mask || !e->valuators.values) return;
    int n = 0;
    int bits = e->valuators.mask_len * 8;
    for (int i = 0; i < bits; i++) {
        if (!XIMaskIsSet(e->valuators.mask, i)) continue;
        double value = e->valuators.values[n++];
        if (i == xi_vscroll) {
            *dy = value - xi_last_v;
            xi_last_v = value;
        } else if (i == xi_hscroll) {
            *dx = value - xi_last_h;
            xi_last_h = value;
        }
    }
    if (*dy > 50 || *dy < -50) *dy = 0;
    if (*dx > 50 || *dx < -50) *dx = 0;
}

static double xi_scroll_gain(double delta) {
    return fabs(delta) < 0.75 ? 168.0 : 56.0;
}

static void input_method_destroyed(XIM method, XPointer, XPointer) {
    if (method != desktop.method) return;
    desktop.input = NULL;
    desktop.method = NULL;
}

int32_t bm_window(int64_t width, int64_t height) {
#ifdef __GLIBC__
    // Fixed-size mail batches coexist with occasional large JSON buffers.
    // Return those pages when freed instead of raising glibc's adaptive
    // mmap threshold and retaining the largest transfer on the UI heap.
    if (!getenv("MALLOC_ARENA_MAX")) mallopt(M_ARENA_MAX, 2);
    if (!getenv("MALLOC_MMAP_THRESHOLD_")) mallopt(M_MMAP_THRESHOLD, 128 * 1024);
    if (!getenv("MALLOC_TRIM_THRESHOLD_")) mallopt(M_TRIM_THRESHOLD, 128 * 1024);
#endif
    setlocale(LC_CTYPE, "");
    D = XOpenDisplay(NULL);
    if (!D) return 0;
    desktop.screen = DefaultScreen(D);
    desktop.visual = DefaultVisual(D, desktop.screen);
    desktop.depth = DefaultDepth(D, desktop.screen);
    desktop.colors = DefaultColormap(D, desktop.screen);
    init_scaling();
    XRRMonitorInfo monitor = monitor_for(0, 0, 0, 0);
    desktop.scale = monitor_scale(monitor);
    scaling.ideal_w = width;
    scaling.ideal_h = height;
    XSizeHints hints = window_size(monitor, monitor.x + monitor.width/2, monitor.y + monitor.height/2 - 24);
    hints.flags |= USPosition;
    char selection[64];
    snprintf(selection, sizeof(selection), "_NET_WM_CM_S%d", desktop.screen);
    XVisualInfo visual;
    if (XGetSelectionOwner(D, atom(selection)) != None && XMatchVisualInfo(D, desktop.screen, 32, TrueColor, &visual)) {
        XRenderPictFormat *f = XRenderFindVisualFormat(D, visual.visual);
        if (f && f->direct.alphaMask && !getenv("BLOODMAIL_OPAQUE")) {
            desktop.visual = visual.visual;
            desktop.depth = 32;
            desktop.colors = XCreateColormap(D, DefaultRootWindow(D), visual.visual, AllocNone);
            desktop.argb = true;
        }
    }
    XSetWindowAttributes setup = {0};
    setup.colormap = desktop.colors;
    setup.event_mask = ExposureMask | StructureNotifyMask | KeyPressMask | KeyReleaseMask | ButtonPressMask |
        ButtonReleaseMask | PointerMotionMask | FocusChangeMask | EnterWindowMask | LeaveWindowMask | PropertyChangeMask;
    W = XCreateWindow(D, DefaultRootWindow(D), hints.x, hints.y,
        hints.width, hints.height, 0, desktop.depth, InputOutput, desktop.visual,
        CWColormap | CWEventMask | CWBorderPixel | CWBackPixel, &setup);
    XStoreName(D, W, "Bloodmail");
    unsigned long pid = (unsigned long)getpid();
    XChangeProperty(D, W, atom("_NET_WM_PID"), XA_CARDINAL, 32, PropModeReplace, (unsigned char *)&pid, 1);
    install_icon();
    init_file_drops();
    XClassHint class_hint = {"bloodmail", "Bloodmail"};
    XSetClassHint(D, W, &class_hint);
    XSetWMNormalHints(D, W, &hints);
    Atom motif = atom("_MOTIF_WM_HINTS");
    unsigned long decorations[5] = {2, 0, 0, 0, 0};
    XChangeProperty(D, W, motif, motif, 32, PropModeReplace, (unsigned char *)decorations, 5);
    if (desktop.argb)
        XChangeProperty(D, W, atom("_KDE_NET_WM_BLUR_BEHIND_REGION"), XA_CARDINAL, 32, PropModeReplace, NULL, 0);
    desktop.wm_delete = atom("WM_DELETE_WINDOW");
    XSetWMProtocols(D, W, &desktop.wm_delete, 1);
    int xi_event, xi_error;
    if (XQueryExtension(D, "XInputExtension", &xi_opcode, &xi_event, &xi_error)) {
        int major = 2, minor = 2;
        if (XIQueryVersion(D, &major, &minor) == Success && (major > 2 || major == 2 && minor >= 1)) {
            xi_init_scroll();
            if (xi_vscroll >= 0 || xi_hscroll >= 0) {
                unsigned char mask[XIMaskLen(XI_LASTEVENT)];
                memset(mask, 0, sizeof mask);
                XISetMask(mask, XI_Motion);
                XIEventMask events = { XIAllMasterDevices, (int)sizeof mask, mask };
                XISelectEvents(D, W, &events, 1);
                xi_active = true;
            }
        }
    }
    desktop.net_state = atom("_NET_WM_STATE");
    desktop.max_x = atom("_NET_WM_STATE_MAXIMIZED_HORZ");
    desktop.max_y = atom("_NET_WM_STATE_MAXIMIZED_VERT");
    desktop.moveresize = atom("_NET_WM_MOVERESIZE");
    desktop.clipboard = atom("CLIPBOARD");
    desktop.utf8 = atom("UTF8_STRING");
    desktop.targets = atom("TARGETS");
    desktop.paste = atom("BLOODMAIL_PASTE");
    XSetLocaleModifiers("");
    desktop.method = XOpenIM(D, NULL, NULL, NULL);
    if (desktop.method) {
        XIMCallback destroy = {.callback = input_method_destroyed};
        XSetIMValues(desktop.method, XNDestroyCallback, &destroy, NULL);
        desktop.input = XCreateIC(desktop.method, XNInputStyle, XIMPreeditNothing | XIMStatusNothing,
                                  XNClientWindow, W, XNFocusWindow, W, NULL);
    }
    if (pipe2(desktop.pipe_fd, O_CLOEXEC | O_NONBLOCK) < 0) return 0;
    struct sigaction action = {.sa_handler=end_session};
    sigemptyset(&action.sa_mask);
    sigaction(SIGTERM, &action, NULL);
    sigaction(SIGHUP, &action, NULL);
    bm_set_waker(notify);
    bm_allocate(hints.width, hints.height);
    round_window();
    XMapRaised(D, W);
    XFlush(D);
    initial = true;
    return 1;
}

int32_t bm_haptic(int32_t command) { (void)command; return 0; }

int32_t bm_reduce_motion(void) {
    const char *home = getenv("HOME"), *config = getenv("XDG_CONFIG_HOME");
    if ((!config || !*config) && !home) return 0;
    for (int version = 4; version >= 3; --version) {
        char path[4096], line[512];
        if (config && *config) snprintf(path, sizeof(path), "%s/gtk-%d.0/settings.ini", config, version);
        else snprintf(path, sizeof(path), "%s/.config/gtk-%d.0/settings.ini", home, version);
        FILE *file = fopen(path, "r");
        if (!file) continue;
        while (fgets(line, sizeof(line), file)) {
            char value[8];
            if (sscanf(line, " gtk-enable-animations = %7s", value) == 1) {
                fclose(file);
                return !strcasecmp(value, "false") || !strcmp(value, "0");
            }
        }
        fclose(file);
    }
    return 0;
}

int32_t bm_dark(void) {
    const char *theme = getenv("GTK_THEME");
    if (theme) return strcasestr(theme, "dark") != NULL;
    const char *home = getenv("HOME");
    if (!home) return 0;
    char path[4096];
    snprintf(path, sizeof(path), "%s/.config/gtk-3.0/settings.ini", home);
    FILE *f = fopen(path, "r");
    if (!f) return 0;
    char line[512];
    int dark = 0;
    while (fgets(line, sizeof(line), f)) {
        if (strstr(line, "gtk-application-prefer-dark-theme") && (strstr(line, "true") || strchr(line, '1'))) dark = 1;
        if (strstr(line, "gtk-theme-name") && strcasestr(line, "dark")) dark = 1;
    }
    fclose(f);
    return dark;
}

static bool recording_keys;

static void start_drag(int direction) {
    XUngrabPointer(D, CurrentTime);
    wm_message(desktop.moveresize, desktop.root_x, desktop.root_y, direction, 1, 1);
}

void bm_command(int64_t command) {
    switch (command) {
        case BM_RECORD_START: case BM_RECORD_END: recording_keys = command == BM_RECORD_START; break;
        case BM_MINIMIZE: XIconifyWindow(D, W, desktop.screen); break;
        case BM_HIDE: XWithdrawWindow(D, W, desktop.screen); break;
        case BM_MAXIMIZE: wm_message(desktop.net_state, 2, desktop.max_x, desktop.max_y, 1, 0); break;
        case BM_DRAG: start_drag(8); break;
        case BM_PASTE: XConvertSelection(D, desktop.clipboard, desktop.utf8, desktop.paste, W, CurrentTime); break;
        case BM_FOCUS:
            XMapRaised(D, W);
            wm_message(atom("_NET_ACTIVE_WINDOW"), 1, CurrentTime, 0, 0, 0);
            XWindowAttributes state;
            if (XGetWindowAttributes(D, W, &state) && state.map_state == IsViewable)
                XSetInputFocus(D, W, RevertToParent, CurrentTime);
            break;
        case BM_BEEP: if (bm_sounds_enabled()) XBell(D, 0); break;
    }
    XFlush(D);
}

static int hover_edge = -1;

static void show_cursor(Cursor cursor) {
    XDefineCursor(D, W, cursor);
    XFlush(D);
}

void bm_cursor(int64_t style) {
    if (style < 0 || style > 5 || desktop.pointer == style) return;
    static const unsigned shapes[] = {XC_left_ptr, XC_hand2, XC_xterm, XC_fleur, XC_sb_v_double_arrow, XC_sb_h_double_arrow};
    if (style && !desktop.cursors[style]) desktop.cursors[style] = XCreateFontCursor(D, shapes[style]);
    desktop.pointer = (int)style;
    if (hover_edge < 0) show_cursor(desktop.cursors[style]);
}

static bool private_copy;

static void release_selection(void) {
    if (desktop.selection && private_copy) wipe(desktop.selection, strlen(desktop.selection));
    free(desktop.selection);
    desktop.selection = NULL;
    private_copy = false;
}

int32_t bm_copy(SLICE(text)) {
    release_selection();
    desktop.selection = copy_bytes(text, text_len);
    if (!desktop.selection) return 0;
    XSetSelectionOwner(D, desktop.clipboard, W, CurrentTime);
    XFlush(D);
    return XGetSelectionOwner(D, desktop.clipboard) == W;
}

int32_t bm_private_copy(SLICE(text)) {
    bm_copy(text, text_len);
    private_copy = desktop.selection != NULL;
    return private_copy;
}

void bm_expire_copy(void) {
    // Drop only the bytes we own. Never replace another application's
    // selection, even if it just took ownership on the X server.
    if (private_copy) release_selection();
}

static void selection_request(XSelectionRequestEvent *req) {
    XEvent reply = {0};
    reply.xselection = (XSelectionEvent){ .type = SelectionNotify, .display = D,
        .requestor = req->requestor, .selection = req->selection, .target = req->target,
        .time = req->time, .property = None };
    Atom prop = req->property == None ? req->target : req->property;
    if (req->target == desktop.targets) {
        Atom types[] = {desktop.utf8, XA_STRING, desktop.targets};
        XChangeProperty(D, req->requestor, prop, XA_ATOM, 32, PropModeReplace, (unsigned char *)types, 3);
        reply.xselection.property = prop;
    } else if (desktop.selection && (req->target == desktop.utf8 || req->target == XA_STRING)) {
        XChangeProperty(D, req->requestor, prop, req->target, 8, PropModeReplace,
            (unsigned char *)desktop.selection, (int)strlen(desktop.selection));
        reply.xselection.property = prop;
    }
    XSendEvent(D, req->requestor, False, 0, &reply);
}

static int mods(unsigned int state) {
    return ((state & (ControlMask | Mod4Mask)) ? BM_CTRL : 0) |
           ((state & ShiftMask) ? BM_SHIFT : 0) | ((state & Mod1Mask) ? BM_ALT : 0) |
           ((state & Button1Mask) ? BM_BUTTON : 0);
}

static int keycode(KeySym sym) {
    if (sym >= XK_F2 && sym <= XK_F12) return BM_MENU + 1 + (int)(sym - XK_F2);
    switch (sym) {
        case XK_BackSpace: return 8;
        case XK_Tab: case XK_ISO_Left_Tab: return 9;
        case XK_Return: case XK_KP_Enter: return 13;
        case XK_Escape: return 27;
        case XK_Delete: return 127;
        case XK_Up: return BM_UP; case XK_Down: return BM_DOWN;
        case XK_Left: return BM_LEFT; case XK_Right: return BM_RIGHT;
        case XK_Home: return BM_HOME; case XK_End: return BM_END;
        case XK_Page_Up: return BM_PGUP; case XK_Page_Down: return BM_PGDOWN;
        case XK_F1: return BM_F1; case XK_Menu: return BM_MENU;
        default: return sym >= 32 && sym < 127 ? (int)sym : 0;
    }
}

static int edge(int x, int y) {
    int w = desktop.width, h = desktop.height;
    if (x < 0 || y < 0 || x >= w || y >= h) return -1;
    int margin = bm_px(8), corner = bm_px(20);
    if (maximized == MAXIMIZED_X) return y < margin ? 1 : y >= h - margin ? 5 : -1;
    if (maximized == MAXIMIZED_Y) return x < margin ? 7 : x >= w - margin ? 3 : -1;
    if (maximized) return -1;
    if (x >= margin && x < w - margin && y >= margin && y < h - margin) return -1;
    bool left = x < corner, right = x >= w - corner;
    if (y < corner) return left ? 0 : right ? 2 : 1;
    if (y >= h - corner) return left ? 6 : right ? 4 : 5;
    return left ? 7 : 3;
}

static void resize_cursor(int direction) {
    if (direction == hover_edge) return;
    static const unsigned shapes[] = {
        XC_top_left_corner, XC_top_side, XC_top_right_corner, XC_right_side,
        XC_bottom_right_corner, XC_bottom_side, XC_bottom_left_corner, XC_left_side
    };
    static Cursor cursors[8];
    hover_edge = direction;
    if (direction < 0) { show_cursor(desktop.cursors[desktop.pointer]); return; }
    if (!cursors[direction]) cursors[direction] = XCreateFontCursor(D, shapes[direction]);
    show_cursor(cursors[direction]);
}

static void pointer_position(Input *ev, int x, int y, int state) {
    resize_cursor(state & BM_BUTTON ? -1 : edge(x, y));
    ev->x = bm_point(x);
    ev->y = bm_point(y);
    ev->mods = state;
}

static void pointer_move(Input *ev, int x, int y, int state) {
    pointer_position(ev, x, y, state);
    ev->kind = BM_MOVE;
    if (hover_edge >= 0) ev->x = ev->y = -1;
}

// Keep spawned desktop tools separate from the keyring and chooser processes,
// which own their wait statuses. No timer or background thread is necessary.
static pid_t children[16];
static unsigned child_count;

static void collect_desktop_tools(void) {
    for (unsigned i = 0; i < child_count;) {
        int status;
        pid_t rc = waitpid(children[i], &status, WNOHANG);
        if (rc > 0 || (rc < 0 && errno == ECHILD)) children[i] = children[--child_count];
        else ++i;
    }
}

static int32_t start_tool(char *path, char **args, bool silent) {
    collect_desktop_tools();
    if (child_count == sizeof children / sizeof *children) return 0;
    posix_spawn_file_actions_t actions;
    if (posix_spawn_file_actions_init(&actions)) return 0;
    int rc = 0;
    if (silent) {
        rc = posix_spawn_file_actions_addopen(&actions, STDOUT_FILENO, "/dev/null", O_WRONLY, 0);
        if (!rc) rc = posix_spawn_file_actions_adddup2(&actions, STDOUT_FILENO, STDERR_FILENO);
    }
    pid_t pid;
    if (!rc) rc = bm_launch(&pid, path, args, &actions);
    posix_spawn_file_actions_destroy(&actions);
    if (!rc) children[child_count++] = pid;
    return rc == 0;
}

int32_t bm_alert(int32_t deliver, int32_t volume) {
    if (!getenv("DBUS_SESSION_BUS_ADDRESS") || access("/usr/bin/gdbus", X_OK)) return 0;
    if (!deliver) return 1;
    char *args[] = { "gdbus", "call", "--session", "--timeout", "4", "--dest", "org.freedesktop.Notifications",
        "--object-path", "/org/freedesktop/Notifications", "--method", "org.freedesktop.Notifications.Notify",
        "Bloodmail", "0", "x-office-calendar", "Calendar reminder", "Open Bloodmail for event details.",
        "[]", volume < 0 ? "{'sound-name': <'alarm-clock-elapsed'>}" : "{'suppress-sound': <true>}", "10000", NULL };
    if (!start_tool("/usr/bin/gdbus", args, true)) return 0;
    if (volume > 0) bm_alert_sound(BM_SOUND_EVENT, volume);
    return 1;
}

#include "linux_notifications.h"
#include "linux_access.h"

void bm_next(Input *ev, BUFFER(text), int64_t timeout, uint64_t owner) {
    (void)owner; // X11 delivers ConfigureNotify directly to the outer loop.
    if (child_count) collect_desktop_tools();
    static Time last_click;
    static int last_x, last_y;
    int64_t deadline = timeout < 0 ? 0 : bm_millis() + timeout;
    *ev = (Input){0};
    for (;;) {
        if (shutdown_requested) { ev->kind = BM_SHUTDOWN; return; }
        if (xi_pending_delta != 0) {
            ev->kind = BM_HORIZONTAL; ev->key = 4; ev->delta = xi_pending_delta;
            ev->x = xi_pending_x; ev->y = xi_pending_y; ev->mods = xi_pending_mods;
            xi_pending_delta = 0;
            return;
        }
        if (xi_move_pending) {
            pointer_move(ev, xi_move_x, xi_move_y, xi_move_mods);
            xi_move_pending = false;
            return;
        }
        if (scaling.pending && refresh_scale()) { initial = true; last_click = 0; }
        ev->width = bm_logical(desktop.width); ev->height = bm_logical(desktop.height);
        if (initial) { initial = false; ev->kind = BM_RESIZE; ev->delta = desktop.scale; return; }
        if (drop_event(ev, text, text_len)) return;
        if (!XPending(D)) {
            struct pollfd fds[] = {{ConnectionNumber(D), POLLIN, 0}, {desktop.pipe_fd[0], POLLIN, 0},
                                   {-1, 0, 0}, {reopen_fd, POLLIN, 0}, {-1, 0, 0}, {-1, 0, 0}};
            int64_t left = deadline ? deadline - bm_millis() : -1;
            int wait = left < 0 && deadline ? 0 : (int)left;
            if (mail_poll(ev, &fds[2], &wait)) return;
            access_poll(&fds[4], &wait);
            launcher_poll(&fds[5], &wait);
            if (XPending(D)) continue;
            int rc = poll(fds, sizeof(fds) / sizeof(fds[0]), wait);
            if (rc < 0 && errno == EINTR) continue;
            if (rc > 0 && (fds[3].revents & POLLIN)) {
                if (reopen_requested()) {
                    if (launch_len) {
                        size_t n = launch_len < text_len ? launch_len : text_len;
                        memcpy(text, launch_buf, n);
                        ev->kind = BM_MAIL_LAUNCH;
                        ev->length = (int64_t)n;
                        launch_len = 0;
                    } else { ev->kind = BM_REOPEN; }
                    return;
                }
                continue;
            }
            if (rc <= 0 || (fds[1].revents & POLLIN) || fds[2].revents) {
                if (rc > 0) { char buf[64]; ssize_t n = read(desktop.pipe_fd[0], buf, sizeof(buf)); (void)n; }
                ev->kind = rc == 0 ? BM_TIMEOUT : BM_WAKE;
                return;
            }
            if (!fds[0].revents) {
                if (deadline && bm_millis() >= deadline) { ev->kind = BM_TIMEOUT; return; }
                continue;
            }
        }
        XEvent x;
        XNextEvent(D, &x);
        if (XFilterEvent(&x, None)) continue;
        if (x.type == GenericEvent) {
            if (xi_active && x.xcookie.extension == xi_opcode && XGetEventData(D, &x.xcookie)) {
                if (x.xcookie.evtype == XI_Motion) {
                    XIDeviceEvent *e = (XIDeviceEvent *)x.xcookie.data;
                    double dx = 0, dy = 0;
                    xi_extract_scroll(e, &dx, &dy);
                    desktop.root_x = (int)e->root_x;
                    desktop.root_y = (int)e->root_y;
                    int px = (int)e->event_x, py = (int)e->event_y, state = xi_mods(e);
                    if (dx == 0 && dy == 0) {
                        pointer_move(ev, px, py, state);
                        XFreeEventData(D, &x.xcookie);
                        return;
                    }
                    double total_px = dx * xi_scroll_gain(dx);
                    double total_py = dy * xi_scroll_gain(dy);
                    XFreeEventData(D, &x.xcookie);
                    xi_note_scroll();
                    while (XPending(D)) {
                        XEvent next;
                        XPeekEvent(D, &next);
                        if (next.type == ButtonPress && next.xbutton.button >= 4 && next.xbutton.button <= 7) {
                            XNextEvent(D, &next);
                            continue;
                        }
                        if (next.type == ButtonRelease && next.xbutton.button >= 4 && next.xbutton.button <= 7) {
                            XNextEvent(D, &next);
                            continue;
                        }
                        if (next.type != GenericEvent || next.xcookie.extension != xi_opcode ||
                            next.xcookie.evtype != XI_Motion) break;
                        XNextEvent(D, &next);
                        if (!XGetEventData(D, &next.xcookie)) break;
                        XIDeviceEvent *more = (XIDeviceEvent *)next.xcookie.data;
                        double mdx = 0, mdy = 0;
                        xi_extract_scroll(more, &mdx, &mdy);
                        desktop.root_x = (int)more->root_x;
                        desktop.root_y = (int)more->root_y;
                        if (mdx != 0 || mdy != 0) {
                            total_px += mdx * xi_scroll_gain(mdx);
                            total_py += mdy * xi_scroll_gain(mdy);
                            px = (int)more->event_x;
                            py = (int)more->event_y;
                            state = xi_mods(more);
                            xi_note_scroll();
                            XFreeEventData(D, &next.xcookie);
                            continue;
                        }
                        xi_move_pending = true;
                        xi_move_x = (int)more->event_x;
                        xi_move_y = (int)more->event_y;
                        xi_move_mods = xi_mods(more);
                        XFreeEventData(D, &next.xcookie);
                        break;
                    }
                    pointer_position(ev, px, py, state);
                    xi_frac_v += total_py;
                    xi_frac_h += total_px;
                    if (xi_frac_v >= 1.0 || xi_frac_v <= -1.0) {
                        int64_t step = (int64_t)xi_frac_v;
                        xi_frac_v -= (double)step;
                        ev->kind = BM_WHEEL;
                        ev->delta = step;
                        if (xi_pending_delta == 0 && (xi_frac_h >= 1.0 || xi_frac_h <= -1.0)) {
                            int64_t hstep = (int64_t)xi_frac_h;
                            xi_frac_h -= (double)hstep;
                            xi_pending_delta = hstep;
                            xi_pending_x = ev->x;
                            xi_pending_y = ev->y;
                            xi_pending_mods = ev->mods;
                        }
                        return;
                    }
                    if (xi_frac_h >= 1.0 || xi_frac_h <= -1.0) {
                        int64_t step = (int64_t)xi_frac_h;
                        xi_frac_h -= (double)step;
                        ev->kind = BM_HORIZONTAL;
                        ev->key = 4;
                        ev->delta = step;
                        return;
                    }
                    continue;
                }
                XFreeEventData(D, &x.xcookie);
            }
            continue;
        }
        if (scaling.randr && (x.type == scaling.randr + RRScreenChangeNotify || x.type == scaling.randr + RRNotify)) {
            XRRUpdateConfiguration(&x);
            read_monitors();
            scaling.pending = true;
            continue;
        }
        switch (x.type) {
            case Expose:
                if (!x.xexpose.count) bm_restore();
                break;
            case ConfigureNotify: {
                while (XCheckTypedWindowEvent(D, W, ConfigureNotify, &x)) {}
                if (scaling.count > 1 && !scaling.preference && !scaling.wayland && !scaling.dpi_scale)
                    scaling.pending = true;
                if (!configured_size(&x.xconfigure)) break;
                bm_allocate(x.xconfigure.width, x.xconfigure.height);
                round_window();
                initial = true;
                break;
            }
            case PropertyNotify:
                if (x.xproperty.window == RootWindow(D, 0) && x.xproperty.atom == XA_RESOURCE_MANAGER) {
                    scaling.dpi_scale = resource_scale();
                    scaling.pending = true;
                    break;
                }
                if (x.xproperty.atom == desktop.net_state) {
                    Atom actual; int format; unsigned long count, remaining; unsigned char *values = NULL;
                    int axes = 0;
                    if (XGetWindowProperty(D, W, desktop.net_state, 0, 64, False, XA_ATOM, &actual,
                        &format, &count, &remaining, &values) == Success && values) {
                        for (unsigned long i = 0; i < count; ++i) {
                            Atom state = ((Atom *)values)[i];
                            if (state == desktop.max_x) axes |= MAXIMIZED_X;
                            if (state == desktop.max_y) axes |= MAXIMIZED_Y;
                        }
                        XFree(values);
                    }
                    if (axes != maximized) resize_cursor(-1);
                    maximized = axes;
                    round_window();
                }
                break;
            case ClientMessage:
                if ((Atom)x.xclient.data.l[0] == desktop.wm_delete) { ev->kind = BM_CLOSE_WINDOW; return; }
                drag_message(&x.xclient);
                break;
            case DestroyNotify: W = None; ev->kind = BM_SHUTDOWN; return;
            case FocusIn: case FocusOut:
                if (x.xfocus.mode == NotifyGrab || x.xfocus.mode == NotifyUngrab) break;
                if (desktop.input) {
                    if (x.type == FocusIn) XSetICFocus(desktop.input);
                    else XUnsetICFocus(desktop.input);
                }
                ev->kind = BM_ACTIVATION;
                ev->key = x.type == FocusIn;
                return;
            case EnterNotify: pointer_move(ev, x.xcrossing.x, x.xcrossing.y, mods(x.xcrossing.state)); return;
            case LeaveNotify: pointer_move(ev, -1, -1, 0); return;
            case MotionNotify: {
                while (XEventsQueued(D, QueuedAlready)) {
                    XEvent next;
                    XPeekEvent(D, &next);
                    if (next.type != MotionNotify) break;
                    XNextEvent(D, &x);
                }
                pointer_move(ev, x.xmotion.x, x.xmotion.y, mods(x.xmotion.state));
                return;
            }
            case ButtonRelease:
                if (x.xbutton.button != 1) break;
                resize_cursor(edge(x.xbutton.x, x.xbutton.y));
                ev->kind = BM_RELEASE;
                ev->x = bm_point(x.xbutton.x); ev->y = bm_point(x.xbutton.y);
                return;
            case ButtonPress: {
                XButtonEvent b = x.xbutton;
                desktop.root_x = b.x_root; desktop.root_y = b.y_root;
                ev->x = bm_point(b.x); ev->y = bm_point(b.y);
                ev->mods = mods(b.state);
                if ((b.button == 4 || b.button == 5 || b.button == 6 || b.button == 7) && xi_recent_scroll()) break;
                if (b.button == 6 || b.button == 7) {
                    ev->kind = BM_HORIZONTAL; ev->key = 4;
                    ev->delta = b.button == 6 ? -56 : 56;
                    return;
                }
                if (b.button == 4 || b.button == 5) {
                    ev->kind = BM_WHEEL; ev->delta = b.button == 4 ? -56 : 56;
                    return;
                }
                if (b.button != 1 && b.button != 3) break;
                int direction = edge(b.x, b.y);
                if (direction >= 0 && b.button == 1) { last_click = 0; start_drag(direction); break; }
                ev->kind = b.button == 3 ? BM_SECONDARY : BM_PRIMARY;
                if (b.button == 1 && b.time - last_click < 320 && abs(b.x - last_x) <= bm_px(4) && abs(b.y - last_y) <= bm_px(4)) {
                    ev->kind = BM_DOUBLE;
                    last_click = 0;
                } else last_click = b.button == 1 ? b.time : 0;
                last_x = b.x; last_y = b.y;
                return;
            }
            case KeyRelease:
            case KeyPress: {
                KeySym base = XLookupKeysym(&x.xkey, 0);
                if (recording_keys && IsModifierKey(base)) {
                    int bit = (base == XK_Control_L || base == XK_Control_R || base == XK_Super_L || base == XK_Super_R) ? BM_CTRL :
                              (base == XK_Shift_L || base == XK_Shift_R) ? BM_SHIFT :
                              (base == XK_Alt_L || base == XK_Alt_R) ? BM_ALT : 0;
                    if (!bit) break;
                    int flags = mods(x.xkey.state);
                    *ev = (Input){.kind=BM_MODIFIERS, .mods=x.type == KeyPress ? flags | bit : flags & ~bit};
                    return;
                }
                if (x.type == KeyRelease) break;
                KeySym sym;
                Status status = 0;
                int n = desktop.input ?
                    Xutf8LookupString(desktop.input, &x.xkey, (char *)text, (int)text_len, &sym, &status) :
                    XLookupString(&x.xkey, (char *)text, (int)text_len, &sym, NULL);
                if (status == XBufferOverflow || n < 0) n = 0;
                ev->key = keycode(base);
                ev->mods = mods(x.xkey.state);
                if (!ev->key && !n) break;
                ev->kind = BM_KEY;
                if (n > 0 && text[0] >= 32 && text[0] != 127 && !(ev->mods & BM_CTRL)) ev->length = n;
                return;
            }
            case SelectionRequest: selection_request(&x.xselectionrequest); break;
            case SelectionClear: release_selection(); break;
            case SelectionNotify:
                if (x.xselection.selection == xdnd[SELECTION]) { handle_file_selection(&x.xselection); break; }
                if (x.xselection.property == desktop.paste) {
                    Atom actual; int format; unsigned long count, more; unsigned char *value = NULL;
                    if (XGetWindowProperty(D, W, desktop.paste, 0, (long)(text_len/4), True, AnyPropertyType,
                        &actual, &format, &count, &more, &value) == Success && value) {
                        if (format == 8 && !more) ev->length = (int64_t)copy_out(text, text_len, value, count);
                        XFree(value);
                        ev->kind = BM_TEXT;
                        return;
                    }
                }
                break;
        }
    }
}

int32_t bm_open(SLICE(url)) {
    if (url_len < 9 || memcmp(url, "https://", 8) || url_len > 16384) return 0;
    char *s = copy_bytes(url, url_len);
    if (!s) return 0;
    char *args[] = { "xdg-open", s, NULL };
    int32_t ok = start_tool("xdg-open", args, false);
    free(s);
    return ok;
}

size_t bm_choose(int32_t save, SLICE(name), BUFFER(output)) {
    int fds[2];
    if (pipe2(fds, O_CLOEXEC)) return 0;
    char filename[512] = "--filename=";
    if (name_len < 400 && name_len && !memchr(name, '/', name_len))
        memcpy(filename + strlen(filename), name, name_len);
    char *args[] = {"zenity", "--file-selection", save ? "--save" : NULL, save ? filename : NULL, NULL};
    posix_spawn_file_actions_t actions;
    pid_t pid;
    int rc = posix_spawn_file_actions_init(&actions);
    if (!rc) {
        rc = posix_spawn_file_actions_adddup2(&actions, fds[1], STDOUT_FILENO);
        if (!rc) rc = bm_launch(&pid, "zenity", args, &actions);
        posix_spawn_file_actions_destroy(&actions);
    }
    close(fds[1]);
    ssize_t n = rc ? 0 : read(fds[0], output, output_len);
    close(fds[0]);
    if (rc) return 0;
    int status;
    if (waitpid(pid, &status, 0) < 0 || !WIFEXITED(status) || WEXITSTATUS(status)) return 0;
    if (n <= 0 || (size_t)n == output_len) return 0;
    if (output[n - 1] == '\n') --n;
    return (size_t)n;
}

void bm_close(void) {
    if (reopen_dir >= 0) {
        unlinkat(reopen_dir, reopen_name, 0);
        close(reopen_dir);
        close(reopen_fd);
        reopen_dir = reopen_fd = -1;
    }
    bm_mail_enable(0);
    if (launcher_bus) launcher_bus = bus_api.flush_close_unref(launcher_bus);
    access_close();
    bm_drop_zone(0, 0, 0, 0, 0);
    XSetErrorHandler(previous_error);
    bm_set_waker(NULL);
    bm_cancel();
    if (desktop.input) XDestroyIC(desktop.input);
    if (desktop.method) XCloseIM(desktop.method);
    if (scaling.monitors) XRRFreeMonitors(scaling.monitors);
    bm_dispose_fonts();
    XRenderFreePicture(D, desktop.canvas);
    XFreePixmap(D, desktop.pixels);
    XFreeGC(D, desktop.gc);
    if (W) XDestroyWindow(D, W);
    XCloseDisplay(D);
    bm_dispose_outlines();
    release_selection();
}
