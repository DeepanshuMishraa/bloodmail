#pragma once
#include "agent_apps.h"
#ifdef _WIN32
#include "model_windows.h"
#else
#include "model_posix.h"
#endif

static inline int pipe_command(struct Job *j, char **args, int timeout) {
    struct ModelPipe p = {0};
    if (!pipe_spawn(&p, args, timeout)) return -4;
    bool done = pipe_write(&p, j) && pipe_eof(&p) && pipe_read_bytes(&p, j, false);
    return pipe_close(&p, j, done) && j->length ? 200 : -1;
}
