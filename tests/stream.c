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
