#pragma once
#include "bridge.h"
#include <stdatomic.h>

enum Transport { GOOGLE, TOKEN_FORM, GMAIL_BATCH, SHIPPO, UNSUBSCRIBE, LOOPBACK, MAIL_UPLOAD };

struct Job {
    int kind;
    char *method, *url, *body, *token, *etag;
    size_t body_len, wire_len;
    struct Upload *upload;
    uint8_t *response;
    size_t length, capacity;
    atomic_bool cancelled;
    atomic_int status;
};

bool bm_append(struct Job *j, const void *bytes, size_t n);
bool bm_public_v4(uint32_t ip);
const char *bm_content_type(int kind);
int bm_perform(struct Job *j);
void bm_set_waker(void (*wake)(void));
void bm_cancel(void);
void bm_signal_window(void);
