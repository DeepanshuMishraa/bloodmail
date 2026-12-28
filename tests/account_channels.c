// Hold a foreground request inside curl while the background mailbox refreshes.
// Keep the real worker, handle setup, cancellation and collection. No sockets.
#include "../native/network.c"
#include "../native/https.c"
#include <assert.h>

static atomic_bool blocked;
static CURL *foreground, *background;

static CURLcode intercept(CURL *handle) {
    if (atomic_load(&blocked)) {
        assert(handle != foreground && "background request reused an in-flight foreground handle");
        if (background) assert(handle == background);
        background = handle;
    } else {
        if (foreground) assert(handle == foreground);
        foreground = handle;
        atomic_store(&blocked, true);
        while (atomic_load(&blocked)) usleep(1000);
    }
    return CURLE_COULDNT_CONNECT;
}

#define STR(s) (Bytes)(s), sizeof(s) - 1
#define MAIL STR("GET"), STR("https://gmail.googleapis.com/gmail/v1/users/me/profile"), STR(""), STR("fixture")
#define REFRESH STR("POST"), STR("https://oauth2.googleapis.com/token"), STR("fixture"), STR("")

int main(void) {
    alarm(10);
    pthread_once(&curl_once, load_curl);
    assert(api.perform);
    api.perform = intercept;
    for (int i = 0; i < 4; ++i) {
        assert(i & 1 ? bm_submit(TOKEN_FORM, REFRESH, STR("")) : bm_submit(GOOGLE, MAIL, STR("")));
        while (!atomic_load(&blocked)) usleep(1000);
        assert(i & 1 ? bm_standby_submit(GOOGLE, MAIL) : bm_standby_submit(TOKEN_FORM, REFRESH));
        while (!bm_standby_status()) usleep(1000);
        assert(bm_standby_status() == -1 && !bm_status());
        bm_standby_collect(NULL, 0);
        bm_cancel();
        atomic_store(&blocked, false);
        while (!bm_status()) usleep(1000);
        assert(bm_status() == -2);
        bm_collect(NULL, 0);
    }
    assert(foreground && background);
}
