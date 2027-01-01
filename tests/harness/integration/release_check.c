#include "https.c"
#include <assert.h>

static bool receive(void *context, Bytes bytes, size_t count) {
    size_t *at = context;
    for (size_t i=0; i<count; ++i) if (bytes[i]!=(uint8_t)(*at+i)) return false;
    *at+=count; return true;
}

int main(void) {
    atomic_bool stop = false; size_t n = 0;
    assert(bm_release_get(BM_RELEASE_ROOT "start",&stop,receive,&n)==200 && n==257*256);
    n = 0;
    assert(bm_release_get(BM_RELEASE_ROOT "missing",&stop,receive,&n)==404 && !n);
    assert(bm_release_get(BM_RELEASE_ROOT "outside",&stop,receive,&n)==-1 && !n);
    assert(bm_release_get(BM_RELEASE_ROOT "loop",&stop,receive,&n)==-1 && !n);
    atomic_store(&stop,true);
    assert(bm_release_get(BM_RELEASE_ROOT "start",&stop,receive,&n)==-1 && !n);
}
