#include <curl/curl.h>
#include <stdint.h>
#include <string.h>

struct buffer {
    uint8_t *data;
    size_t capacity, length;
};

struct lengths {
    uint64_t headers, body;
};

static size_t collect(char *data, size_t size, size_t count, void *user) {
    struct buffer *out = user;
    if (size != 1 || count > out->capacity - out->length) return 0;
    memcpy(out->data + out->length, data, count);
    out->length += count;
    return count;
}

int32_t probe_http_init(void) {
    return curl_global_init(CURL_GLOBAL_DEFAULT);
}

int32_t probe_request(const char *url, int32_t head, const char *header,
                      const uint8_t *post, size_t post_len, int32_t timeout_ms,
                      uint8_t *headers, size_t headers_cap, uint8_t *body, size_t body_cap,
                      struct lengths *received) {
    CURL *easy = curl_easy_init();
    if (!easy) return 0;
    struct curl_slist *list = NULL;
    struct buffer fields = {headers, headers_cap, 0}, data = {body, body_cap, 0};
    long status = 0;
#define SET(option, value) if (curl_easy_setopt(easy, option, value) != CURLE_OK) goto done
    SET(CURLOPT_URL, url);
#if LIBCURL_VERSION_NUM >= 0x075500
    SET(CURLOPT_PROTOCOLS_STR, "https");
#else
    SET(CURLOPT_PROTOCOLS, CURLPROTO_HTTPS);
#endif
    SET(CURLOPT_FOLLOWLOCATION, 0L);
    SET(CURLOPT_PROXY, "");
    SET(CURLOPT_NOSIGNAL, 1L);
    SET(CURLOPT_TIMEOUT_MS, (long)timeout_ms);
    SET(CURLOPT_HEADERFUNCTION, collect);
    SET(CURLOPT_HEADERDATA, &fields);
    SET(CURLOPT_WRITEFUNCTION, collect);
    SET(CURLOPT_WRITEDATA, &data);
    if (head) {
        SET(CURLOPT_NOBODY, 1L);
    } else if (post_len) {
        list = curl_slist_append(NULL, header);
        if (!list) goto done;
        SET(CURLOPT_HTTPHEADER, list);
        SET(CURLOPT_POSTFIELDSIZE_LARGE, (curl_off_t)post_len);
        SET(CURLOPT_POSTFIELDS, (const char *)post);
    }
#undef SET
    if (curl_easy_perform(easy) == CURLE_OK &&
        curl_easy_getinfo(easy, CURLINFO_RESPONSE_CODE, &status) == CURLE_OK) {
        received->headers = fields.length;
        received->body = data.length;
    } else {
        status = 0;
    }
done:
    curl_easy_cleanup(easy);
    curl_slist_free_all(list);
    return (int32_t)status;
}
