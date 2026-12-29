// UI commands contain only a cue number. A burst needs one short-lived
// worker, with no audio callbacks or background timers once the tail ends.
#include "bridge.h"
#include <stdatomic.h>
#include "sound_bank.h"
#include "speakers.h"
#ifndef _WIN32
#include <pthread.h>
#endif

extern int64_t bm_millis(void);

static const uint8_t bank[] = {
#embed "../assets/interactions.pcm"
};
static_assert(BM_AUDIO_CREDITS < sizeof bank && BM_SOUND_COUNT < 32);
static_assert(sizeof clips / sizeof clips[0] == BM_SOUND_COUNT + 1);

typedef struct { unsigned cue, frame; } Voice;
typedef struct { Voice voices[4]; } Mix;
static atomic_uint pending, generation;
static atomic_bool running;
static atomic_bool enabled = true;
static atomic_llong unavailable_until;
static int64_t last[BM_SOUND_COUNT+1]; // window thread only

bool bm_sounds_enabled(void) { return atomic_load(&enabled); }

static void play(Mix *mix, unsigned id) {
    if (!id || id > BM_SOUND_COUNT || clips[id].offset + clips[id].frames*4u > BM_AUDIO_CREDITS) return;
    Voice *slot = &mix->voices[0];
    for (unsigned i=0; i<4; ++i) {
        Voice *v = &mix->voices[i];
        if (v->cue == id) { slot = v; break; }
        if (!v->cue || (slot->cue && clips[v->cue].frames-v->frame < clips[slot->cue].frames-slot->frame)) slot = v;
    }
    *slot = (Voice){.cue=id};
}

static unsigned mix_block(Mix *mix, int16_t *out) {
    int32_t sum[2*BLOCK_FRAMES] = {0};
    unsigned length = 0;
    for (unsigned i=0; i<4; ++i) {
        Voice *v = &mix->voices[i];
        if (!v->cue) continue;
        unsigned n = clips[v->cue].frames - v->frame;
        if (n > BLOCK_FRAMES) n = BLOCK_FRAMES;
        const uint8_t *p = bank + clips[v->cue].offset + v->frame*4;
        for (unsigned j=0; j<2*n; ++j) {
            sum[j] += (int16_t)(p[2*j] | (unsigned)p[2*j+1]<<8);
        }
        v->frame += n;
        if (v->frame == clips[v->cue].frames) v->cue = 0;
        if (n > length) length = n;
    }
    for (unsigned i=0; i<2*length; ++i)
        out[i] = (int16_t)(sum[i] < -32768 ? -32768 : sum[i] > 32767 ? 32767 : sum[i]);
    return length;
}

static void drain_sounds(void) {
    unsigned epoch = atomic_load(&generation);
    Mix mix = {0};
    Speakers out = {0};
    bool ok = speakers_open(&out);
    while (ok && atomic_load(&generation) == epoch) {
        unsigned mask = atomic_exchange(&pending, 0);
        for (unsigned id=1; mask; ++id, mask >>= 1) if (mask & 1) play(&mix,id);
        int16_t block[BLOCK_FRAMES*2];
        unsigned count = mix_block(&mix,block);
        if (!count || atomic_load(&generation) != epoch) break;
        ok = speakers_write(&out,block,count);
    }
    speakers_close(&out, ok && atomic_load(&generation) == epoch);
    if (!ok) {
        atomic_store(&unavailable_until, bm_millis() + 10000);
        atomic_store(&pending,0);
    }
}

#ifdef _WIN32
static DWORD WINAPI run_sounds(void *unused) {
#else
static void *run_sounds(void *unused) {
#endif
    (void)unused;
    do {
        if (atomic_load(&pending)) drain_sounds();
        // Hand off atomically if a tap arrives while the device is closing.
        atomic_store(&running, false);
    } while (atomic_load(&pending) && !atomic_exchange(&running,true));
    return 0;
}

void bm_sound(int32_t id) {
    if (id <= 0) {
        atomic_store(&enabled,id == -1);
        atomic_store(&pending,0);
        atomic_fetch_add(&generation,1);
        memset(last,0,sizeof last);
        if (id == -1) atomic_store(&unavailable_until,0);
        return;
    }
    if (id > BM_SOUND_COUNT || !bm_sounds_enabled()) return;
    int64_t now = bm_millis();
    if (now < atomic_load(&unavailable_until) || (last[id] && now-last[id]<clips[id].cooldown)) return;
    last[id] = now;
    atomic_fetch_or(&pending, 1u<<(id-1));
    if (atomic_exchange(&running,true)) return;
#ifdef _WIN32
    HANDLE thread = CreateThread(NULL,0,run_sounds,NULL,0,NULL);
    if (thread) { CloseHandle(thread); return; }
#else
    pthread_t thread;
    if (!pthread_create(&thread,NULL,run_sounds,NULL)) { pthread_detach(thread); return; }
#endif
    atomic_store(&pending,0);
    atomic_store(&running,false);
}
