#pragma once
#include "network.h"

#ifdef __APPLE__
#include "model_posix.h"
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
