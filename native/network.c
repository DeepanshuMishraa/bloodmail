// One background request at a time, with queue policy owned by Blood.
// The UI thread sleeps in the OS event loop until the worker signals it.
#include "network.h"
#include "attachments.h"
#ifdef _WIN32
#include <ws2tcpip.h>
typedef int socklen;
#define close_socket closesocket
static HANDLE worker;
static bool winsock;
#else
#include <pthread.h>
#include <unistd.h>
#include <arpa/inet.h>
#include <sys/socket.h>
#include <sys/select.h>
#include <fcntl.h>
typedef socklen_t socklen;
typedef int SOCKET;
#define INVALID_SOCKET (-1)
#define close_socket close
static pthread_t worker;
#endif

static SOCKET listener = INVALID_SOCKET;
static struct Job current;
static bool active;
typedef void (*WakeWindow)(void);
static _Atomic(WakeWindow) signal_window;
void bm_set_waker(void (*wake)(void)) { atomic_store(&signal_window, wake); }
void bm_signal_window(void) {
    WakeWindow wake = atomic_load(&signal_window);
    if (wake) wake();
}

static bool has_prefix(const char *text, const char *prefix) {
    return strncmp(text, prefix, strlen(prefix)) == 0;
}

static bool allowed(const struct Job *j) {
    if (strpbrk(j->token, "\r\n") || strpbrk(j->etag, "\r\n") ||
        strpbrk(j->url, "\r\n\\ ") || strlen(j->url) > 16384) return false;
    switch (j->kind) {
        case GOOGLE:
            return has_prefix(j->url, "https://gmail.googleapis.com/gmail/v1/users/me/") ||
                   has_prefix(j->url, "https://www.googleapis.com/calendar/v3/");
        case TOKEN_FORM:
            return !strcmp(j->url, "https://oauth2.googleapis.com/token") && !*j->token;
        case MAIL_DOWNLOAD:
            return *j->token && !strcmp(j->method, "GET") && !*j->etag &&
                   has_prefix(j->url, "https://gmail.googleapis.com/gmail/v1/users/me/messages/") &&
                   !strstr(j->url, "..") && strstr(j->url, "/attachments/") && strstr(j->url, "?fields=size%2Cdata");
        case MAIL_UPLOAD:
            return *j->token && (!strcmp(j->method, "POST") || !strcmp(j->method, "PUT")) &&
                   has_prefix(j->url, "https://gmail.googleapis.com/upload/gmail/v1/users/me/") &&
                   !strstr(j->url, "..") && strstr(j->url, "?uploadType=multipart");
        case GMAIL_BATCH: return !strcmp(j->url, "https://gmail.googleapis.com/batch");
        case SHIPPO: return has_prefix(j->url, "https://api.goshippo.com/tracks/");
        case UNSUBSCRIBE:
            return !*j->token && !*j->etag && !strcmp(j->method, "POST") &&
                   has_prefix(j->url, "https://") && !strchr(j->url + 8, '@') &&
                   !strcmp(j->body, "List-Unsubscribe=One-Click");
        case LOOPBACK: return !*j->token && listener != INVALID_SOCKET;
    }
    return false;
}

const char *bm_content_type(int kind) {
    if (kind == TOKEN_FORM || kind == UNSUBSCRIBE) return "Content-Type: application/x-www-form-urlencoded";
    if (kind == MAIL_UPLOAD) return "Content-Type: multipart/related; boundary=bloodmail_upload_01";
    if (kind == GMAIL_BATCH) return "Content-Type: multipart/mixed; boundary=bloodmail_batch";
    return "Content-Type: application/json; charset=utf-8";
}

bool bm_public_v4(uint32_t ip) {
    unsigned a = ip >> 24, b = (ip >> 16) & 255;
    return a != 0 && a != 10 && a != 127 && a < 224 &&
        !(a == 100 && b >= 64 && b <= 127) && !(a == 169 && b == 254) &&
        !(a == 172 && b >= 16 && b <= 31) && !(a == 192 && (b == 0 || b == 168)) &&
        !(a == 198 && (b == 18 || b == 19)) && (ip >> 8) != 0xc63364 && (ip >> 8) != 0xcb0071;
}

bool bm_append(struct Job *j, const void *bytes, size_t n) {
    if (j->kind == UNSUBSCRIBE) return true;
    if (j->kind == MAIL_DOWNLOAD) return bm_download_chunk(j, bytes, n);
    const size_t limit = 16 * 1024 * 1024;
    if (n > limit - j->length || atomic_load(&j->cancelled)) return false;
    if (j->length + n > j->capacity) {
        size_t cap = j->capacity ? j->capacity : 2048;
        while (cap < j->length + n) cap *= 2;
        uint8_t *new_buf = realloc(j->response, cap);
        if (!new_buf) return false;
        j->response = new_buf;
        j->capacity = cap;
    }
    if (n) memcpy(j->response + j->length, bytes, n);
    j->length += n;
    return true;
}

static void close_listener(void) {
    if (listener != INVALID_SOCKET) close_socket(listener);
    listener = INVALID_SOCKET;
}

int32_t bm_listen(void) {
    if (active) return 0;
    close_listener();
#ifdef _WIN32
    WSADATA data;
    if (!winsock && WSAStartup(MAKEWORD(2, 2), &data)) return 0;
    winsock = true;
#endif
    listener = socket(AF_INET, SOCK_STREAM, IPPROTO_TCP);
    if (listener == INVALID_SOCKET) return 0;
#ifndef _WIN32
    fcntl(listener, F_SETFD, FD_CLOEXEC);
    if (listener >= FD_SETSIZE) { close_listener(); return 0; }
#endif
    struct sockaddr_in local = {0};
    local.sin_family = AF_INET;
    local.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
    socklen n = sizeof(local);
    if (bind(listener, (struct sockaddr *)&local, n) || listen(listener, 4) ||
        getsockname(listener, (struct sockaddr *)&local, &n)) {
        close_listener();
        return 0;
    }
    return ntohs(local.sin_port);
}

static bool readable(SOCKET fd) {
    fd_set input;
    FD_ZERO(&input);
    FD_SET(fd, &input);
    struct timeval interval = {0, 250000};
    return select((int)fd + 1, &input, NULL, NULL, &interval) > 0;
}

static int callback(struct Job *j) {
    time_t deadline = time(NULL) + 180;
    while (!atomic_load(&j->cancelled) && time(NULL) < deadline) {
        if (!readable(listener)) continue;
        SOCKET peer = accept(listener, NULL, NULL);
        if (peer == INVALID_SOCKET) continue;
#ifndef _WIN32
        if (peer >= FD_SETSIZE) { close_socket(peer); continue; }
#ifdef __APPLE__
        int one = 1;
        setsockopt(peer, SOL_SOCKET, SO_NOSIGPIPE, &one, sizeof(one));
#endif
#endif
        char request[8192] = {0};
        size_t used = 0;
        while (used < sizeof(request) - 1 && readable(peer) && !atomic_load(&j->cancelled)) {
            int n = (int)recv(peer, request + used, (int)(sizeof(request) - used - 1), 0);
            if (n <= 0) break;
            used += (size_t)n;
            if (strstr(request, "\r\n")) break;
        }
        char *end = has_prefix(request, "GET /?") ? strchr(request + 4, ' ') : NULL;
        bool valid = end && !strncmp(end, " HTTP/1.", 8);
        const char *response = valid ?
            "HTTP/1.1 200 OK\r\nContent-Type: text/plain; charset=utf-8\r\nCache-Control: no-store\r\nReferrer-Policy: no-referrer\r\nConnection: close\r\n\r\nReturn to Bloodmail to finish signing in. You may close this tab." :
            "HTTP/1.1 404 Not Found\r\nConnection: close\r\n\r\n";
#ifdef MSG_NOSIGNAL
        send(peer, response, (int)strlen(response), MSG_NOSIGNAL);
#else
        send(peer, response, (int)strlen(response), 0);
#endif
        close_socket(peer);
        if (valid && bm_append(j, request + 4, (size_t)(end - request - 4))) return 200;
    }
    return -2;
}

#ifdef _WIN32
static DWORD WINAPI run_job(void *ptr)
#else
static void *run_job(void *ptr)
#endif
{
    struct Job *j = ptr;
    int status = j->kind == LOOPBACK ? callback(j) : bm_perform(j);
    if (j->kind == LOOPBACK) close_listener();
    if (j->download) status = bm_finish_download(j, status);
    atomic_store(&j->status, atomic_load(&j->cancelled) ? -2 : (status ? status : -1));
    bm_signal_window();
    return 0;
}

static void destroy(struct Job *j) {
    bm_finish_upload(j);
    if (j->download) bm_finish_download(j, -1);
    if (j->token) wipe(j->token, strlen(j->token));
    if (j->body) wipe(j->body, j->body_len);
    if (j->response && j->kind == TOKEN_FORM) wipe((char *)j->response, j->length);
    free(j->method); free(j->url); free(j->body); free(j->etag); free(j->token); free(j->response);
    *j = (struct Job){0};
}

int32_t bm_submit(int32_t kind, SLICE(method), SLICE(url), SLICE(body), SLICE(token), SLICE(etag)) {
    if (active || method_len > 10 || url_len > 16384 || token_len > 8192 || etag_len > 1024) return 0;
    struct Job *j = &current;
    j->kind = kind;
    j->method = copy_bytes(method, method_len);
    j->url = copy_bytes(url, url_len);
    j->body = copy_bytes(body, body_len);
    j->token = copy_bytes(token, token_len);
    j->etag = copy_bytes(etag, etag_len);
    j->wire_len = j->body_len = body_len;
    if (!j->method || !j->url || !j->body || !j->token || !j->etag || strlen(j->url) != url_len || !allowed(j) ||
        (kind == MAIL_UPLOAD && !bm_prepare_upload(j)) ||
        (kind == MAIL_DOWNLOAD && !bm_prepare_download(j))) {
        destroy(j);
        return 0;
    }
    active = true;
#ifdef _WIN32
    worker = CreateThread(NULL, 0, run_job, j, 0, NULL);
    if (worker) return 1;
#else
    if (!pthread_create(&worker, NULL, run_job, j)) return 1;
#endif
    active = false;
    destroy(j);
    return 0;
}

void bm_cancel(void) {
    if (active) atomic_store(&current.cancelled, true);
    else close_listener();
}
int32_t bm_status(void) { return active ? atomic_load(&current.status) : 0; }
size_t bm_size(void) { return bm_status() ? current.length : 0; }

size_t bm_collect(BUFFER(out)) {
    if (!bm_status()) return 0;
#ifdef _WIN32
    WaitForSingleObject(worker, INFINITE);
    CloseHandle(worker);
#else
    pthread_join(worker, NULL);
#endif
    size_t n = copy_out(out, out_len, current.response, current.length);
    destroy(&current);
    active = false;
    return n;
}
