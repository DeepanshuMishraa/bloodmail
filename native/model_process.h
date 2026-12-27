#pragma once
#include "network.h"

#include "model_pipe.h"
#ifdef __APPLE__
#include <mach-o/dyld.h>

// Only the signed helper next to this executable qualifies. Never resolve
// the default on-device model through user preferences or the search path.
static int apple_model(struct Job *j) {
    if (__builtin_available(macOS 26.0, *)) {
        char binary[PATH_MAX], path[PATH_MAX];
        uint32_t n = sizeof binary;
        if (_NSGetExecutablePath(binary, &n) || !realpath(binary, path)) return -4;
        char *base = strrchr(path, '/');
        const char part[] = "/MacOS";
        if (!base || base - path < (ptrdiff_t)(sizeof part - 1)) return -4;
        base -= sizeof part - 1;
        if (strncmp(base, part, sizeof part - 1)) return -4;
        const char helper[] = "/Helpers/BloodmailIntelligence";
        if (base - path > (ptrdiff_t)(sizeof path - sizeof helper)) return -4;
        memcpy(base, helper, sizeof helper);
        const bool probe = !strcmp(j->method, "PROBE");
        char *args[] = {path, probe ? "--probe" : NULL, NULL};
        return pipe_command(j, args, probe ? 12000 : 45000);
    }
    return -4;
}
#endif

static bool client_setup_allowed(const struct Job *j) {
    return !*j->token && !*j->etag && preset(j->url) &&
        (!strcmp(j->method, "REGISTER") || !strcmp(j->method, "REMOVE")) &&
        j->body_len == 22 && strspn(j->body, "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-") == 22;
}

// A unique config name avoids overwriting or removing a hand-configured
// server. The public registration ID cannot authorize a different launcher.
static int client_setup(struct Job *j) {
    AppPath program, self;
    if (!find_program(j->url, program) || !own_program(self)) return -4;
    const bool add = !strcmp(j->method, "REGISTER");
    const bool claude = !strcmp(j->url, "claude");
    char name[32], registration[48];
    snprintf(name, sizeof name, "bloodmail-%.8s", j->body);
    snprintf(registration, sizeof registration, "--registration=%s", j->body);
    char *args[16] = {program, "mcp", add ? "add" : "remove"};
    int at = 3;
    if (claude) {
        args[at++] = "--scope"; args[at++] = "user";
        if (add) { args[at++] = "--transport"; args[at++] = "stdio"; }
    }
    args[at++] = name;
    if (add) {
        args[at++] = "--"; args[at++] = self;
        args[at++] = "--mcp"; args[at++] = registration;
    }
    struct ModelPipe p = {0};
    if (!pipe_spawn(&p, args, 18000)) return -4;
    bool done = pipe_eof(&p) && pipe_read_bytes(&p, j, false);
    bool ok = pipe_close(&p, j, done);
    // CLI logs can include private config. Return only the program path.
    bm_discard(j);
    return ok && bm_append(j, program, strlen(program)) ? 200 : -1;
}

static bool local_model_allowed(const struct Job *j) {
    if (*j->token || *j->etag || *j->url || strlen(j->body) != j->body_len) return false;
    return (!strcmp(j->method, "PROBE") && !j->body_len) ||
           (!strcmp(j->method, "APPLE") && j->body_len > 0);
}

static int local_model(struct Job *j) {
#ifdef __APPLE__
    return apple_model(j);
#else
    (void)j;
    return -4;
#endif
}
