// Exercise the exact encrypted-file reader without opening a network socket.
#include "attachments.h"
#include "network.h"

int64_t read_fixture(SLICE(body), size_t step, BUFFER(output)) {
    if (!step || !output_len) return -1;
    struct Job j = {.body=(char *)body, .body_len=body_len};
    int64_t result = -1;
    if (!bm_prepare_upload(&j) || j.wire_len >= output_len) goto done;
    size_t written = 0;
    while (written < output_len) {
        size_t left = output_len - written;
        size_t count = bm_upload_read(&j, output + written, left < step ? left : step);
        if (count > left || count > step) goto done;
        if (!count) {
            if (written == j.wire_len) result = (int64_t)written;
            break;
        }
        written += count;
    }
done:
    bm_finish_upload(&j);
    return result;
}

int save_fixture(SLICE(path), SLICE(body), size_t step, int status, int cancelled) {
    if (!step) return -1;
    struct Job j = {.body=copy_bytes(path, path_len), .body_len=path_len, .kind=MAIL_DOWNLOAD};
    if (!j.body || !bm_prepare_download(&j) || j.body_len || j.body[0]) status = -2;
    if (j.download && status != -2) {
        size_t i = 0;
        while (i < body_len) {
            size_t n = body_len - i;
            if (n > step) n = step;
            if (!bm_append(&j, body + i, n)) { status = -3; break; }
            i += n;
        }
    }
    if (cancelled) atomic_store(&j.cancelled, true);
    status = bm_finish_download(&j, status);
    free(j.body);
    return status;
}
