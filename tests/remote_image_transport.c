#include "network.h"
#include "release.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

int bm_perform(struct Job *j) {
    int photo = j->kind == PHOTO_PERSON || j->kind == PHOTO_BRAND;
    if ((!photo && j->kind != MAIL_IMAGE) || strcmp(j->method, "GET") || *j->token || *j->etag || j->body_len) abort();
    FILE *log = fopen(getenv(photo ? "BM_PHOTO_LOG" : "BM_IMAGE_LOG"), "a");
    if (!log || fprintf(log, "%s\n", j->url) < 0 || fclose(log)) abort();
    static const uint8_t image[] = {
        #embed "../assets/bloodmail.png"
    };
    return bm_append(j, image, sizeof image) ? 200 : 500;
}

int bm_release_get(const char *url, atomic_bool *stop, BMReceive receive, void *context) {
    (void)url;
    (void)stop;
    (void)receive;
    (void)context;
    abort();
}
