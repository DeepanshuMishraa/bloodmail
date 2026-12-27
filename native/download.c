// Gmail attachment responses request exactly the size and data fields. Parse
// this small envelope incrementally, across arbitrary TLS read boundaries,
// without retaining the encoded response or allocating the entire file.
#include "network.h"
#include "attachments.h"
#ifdef _WIN32
#include <io.h>
#include <fcntl.h>
typedef wchar_t PathUnit;
int32_t bm_random(BUFFER(out));
#else
#include <unistd.h>
#include <fcntl.h>
typedef char PathUnit;
#endif

enum State { BEGIN, KEY, NAME, COLON, VALUE, NUMBER, DATA, AFTER, DONE };
struct Download {
    PathUnit *path, *temp;
    FILE *file;
    enum State state;
    uint8_t name[4], chars, bits, carry, padding, digits;
    bool expect_data, has_data, has_size, invalid, local_error, created;
    size_t size, received, wire, used;
    uint8_t bytes[8192];
};

bool bm_prepare_download(struct Job *j) {
    if (!j->body_len || j->body_len > 32000 || strlen(j->body) != j->body_len) return false;
    struct Download *d = j->download = calloc(1, sizeof *d);
    if (!d) return false;
#ifdef _WIN32
    d->path = wide(j->body, (int)j->body_len);
#else
    if (j->body[0] != '/') return false;
    d->path = copy_bytes((Bytes)j->body, j->body_len);
#endif
    // A selected local path is never part of the HTTP request.
    wipe(j->body, j->body_len);
    j->wire_len = j->body_len = 0;
    return d->path != NULL;
}

static bool open_output(struct Download *d) {
#ifdef _WIN32
    size_t n = wcslen(d->path);
    d->temp = calloc(n + 23, sizeof(wchar_t));
    if (!d->temp) return false;
    uint8_t random[32];
    if (!bm_random(random, sizeof random)) return false;
    memcpy(d->temp, d->path, n * sizeof(wchar_t));
    d->temp[n++] = L'.';
    for (int i = 0; i < 16; ++i) d->temp[n++] = L"0123456789abcdef"[random[i] & 15];
    wcscpy(d->temp + n, L".tmp");
    HANDLE handle = CreateFileW(d->temp, GENERIC_WRITE, 0, NULL, CREATE_NEW, FILE_ATTRIBUTE_NORMAL, NULL);
    if (handle == INVALID_HANDLE_VALUE) return false;
    d->created = true;
    int fd = _open_osfhandle((intptr_t)handle, _O_BINARY | _O_WRONLY | _O_NOINHERIT);
    if (fd < 0) { CloseHandle(handle); return false; }
    d->file = _fdopen(fd, "wb");
    if (!d->file) _close(fd);
#else
    const char *leaf = strrchr(d->path, '/');
    if (!leaf || !leaf[1]) return false;
    size_t dir = (size_t)(leaf - d->path) + 1;
    d->temp = malloc(dir + 32);
    if (!d->temp) return false;
    memcpy(d->temp, d->path, dir);
    strcpy(d->temp + dir, ".bloodmail-XXXXXX");
    int fd = mkstemp(d->temp);
    if (fd < 0) return false;
    d->created = true;
    fcntl(fd, F_SETFD, FD_CLOEXEC);
    d->file = fdopen(fd, "wb");
    if (!d->file) close(fd);
#endif
    return d->file != NULL;
}

static bool flush_bytes(struct Download *d) {
    if (!d->file && !open_output(d)) return false;
    if (d->used && fwrite(d->bytes, 1, d->used, d->file) != d->used) return false;
    d->used = 0;
    return true;
}

static bool payload(struct Download *d, uint8_t c) {
    if (c == '"') {
        if (d->bits == 6 || d->carry || (d->padding && d->padding * 2 != d->bits)) return false;
        d->state = AFTER;
        return true;
    }
    if (c == '=') return ++d->padding <= 2;
    if (d->padding) return false;
    unsigned digit;
    if (c >= 'A' && c <= 'Z') digit = c - 'A';
    else if (c >= 'a' && c <= 'z') digit = c - 'a' + 26;
    else if (c >= '0' && c <= '9') digit = c - '0' + 52;
    else if (c == '-') digit = 62;
    else if (c == '_') digit = 63;
    else return false;
    unsigned v = (unsigned)d->carry << 6 | digit;
    d->bits += 6;
    if (d->bits >= 8) {
        if (++d->received > BM_FILE_LIMIT) return false;
        d->bits -= 8;
        d->bytes[d->used++] = (uint8_t)(v >> d->bits);
        if (d->used == sizeof d->bytes && !flush_bytes(d)) { d->local_error = true; return false; }
    }
    d->carry = (uint8_t)(v & ((1u << d->bits) - 1));
    return true;
}

static bool consume(struct Download *d, uint8_t c) {
    if (d->state == DATA) return payload(d, c);
    if (d->state == NUMBER) {
        if (c >= '0' && c <= '9') {
            if (d->digits && !d->size) return false;
            ++d->digits;
            d->size = d->size * 10 + c - '0';
            return d->size <= BM_FILE_LIMIT;
        }
        if (!d->digits) return false;
        d->state = AFTER;
    }
    if (d->state != NAME && (c == ' ' || c == '\r' || c == '\n' || c == '\t')) return true;
    switch (d->state) {
        case BEGIN: d->state = KEY; return c == '{';
        case KEY: d->state = NAME; d->chars = 0; return c == '"';
        case NAME:
            if (d->chars < 4) { d->name[d->chars++] = c; return c != '"'; }
            if (c != '"') return false;
            if (!memcmp(d->name, "data", 4) && !d->has_data) d->has_data = d->expect_data = true;
            else if (!memcmp(d->name, "size", 4) && !d->has_size) {
                d->has_size = true;
                d->expect_data = false;
            } else return false;
            d->state = COLON;
            return true;
        case COLON: d->state = VALUE; return c == ':';
        case VALUE:
            if (d->expect_data) { d->state = DATA; return c == '"'; }
            d->state = NUMBER;
            return consume(d, c);
        case AFTER:
            if (c == ',') { d->state = KEY; return true; }
            d->state = DONE;
            return c == '}';
        default: return false;
    }
}

bool bm_download_chunk(struct Job *j, const uint8_t *bytes, size_t count) {
    struct Download *d = j->download;
    if (!d || atomic_load(&j->cancelled) || count > BM_UPLOAD_LIMIT - d->wire) return false;
    d->wire += count;
    if (!d->invalid) {
        for (size_t i = 0; i < count; ++i) {
            if (!consume(d, bytes[i])) { d->invalid = true; break; }
        }
    }
    // Preserve the actual HTTP status for OAuth refresh and retry decisions.
    return true;
}

int bm_finish_download(struct Job *j, int status) {
    struct Download *d = j->download;
    if (!d) return status;
    bool ok = status >= 200 && status < 300 && !atomic_load(&j->cancelled);
    if (ok && (d->invalid || d->state != DONE || !d->has_data || !d->has_size || d->size != d->received))
        status = d->local_error ? -6 : -5;
    ok = ok && status >= 200;
    if (ok && (!flush_bytes(d) || fflush(d->file))) ok = false;
    if (d->file) {
#ifdef _WIN32
        if (ok && _commit(_fileno(d->file))) ok = false;
#else
        if (ok && fsync(fileno(d->file))) ok = false;
#endif
        if (fclose(d->file)) ok = false;
    }
    if (atomic_load(&j->cancelled)) ok = false;
#ifdef _WIN32
    if (ok) ok = MoveFileExW(d->temp, d->path, MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH);
    if (!ok && d->created) DeleteFileW(d->temp);
#else
    if (ok) ok = !rename(d->temp, d->path);
    if (!ok && d->created) unlink(d->temp);
#endif
    if (!ok && status >= 200 && status < 300) status = -6;
    free(d->path);
    free(d->temp);
    wipe((char *)d, sizeof *d);
    free(d);
    j->download = NULL;
    return status;
}
