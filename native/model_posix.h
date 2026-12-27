#pragma once
#include "network.h"
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <poll.h>
#include <signal.h>
#include <spawn.h>
#include <sys/socket.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <unistd.h>

struct ModelPipe { pid_t pid; int fd; int64_t deadline; };

static int64_t pipe_time(void) {
    struct timespec tick;
    clock_gettime(CLOCK_MONOTONIC, &tick);
    return tick.tv_sec * 1000LL + tick.tv_nsec / 1000000;
}

// A fresh process group, clean environment, no shell and no inherited
// mailbox, agent, network or Keychain handles. Pass prompts only on stdin.
static bool pipe_spawn(struct ModelPipe *p, char **args, int timeout) {
    if (!args || !args[0] || args[0][0] != '/' || p->pid) return false;
    int ends[2];
    if (socketpair(AF_UNIX, SOCK_STREAM, 0, ends)) return false;
    bool ok = false;
    for (int i = 0; i < 2; ++i) {
        if (ends[i] <= 2) {
            int higher = fcntl(ends[i], F_DUPFD, 3);
            if (higher < 0) goto cleanup;
            close(ends[i]);
            ends[i] = higher;
        }
        if (fcntl(ends[i], F_SETFD, FD_CLOEXEC)) goto cleanup;
    }
    if (fcntl(ends[0], F_SETFL, O_NONBLOCK)) goto cleanup;
#ifdef SO_NOSIGPIPE
    int yes = 1;
    if (setsockopt(ends[0], SOL_SOCKET, SO_NOSIGPIPE, &yes, sizeof yes)) goto cleanup;
#endif
    char *env[24] = {0};
    size_t count = 0;
    extern char **environ;
    const char *names[] = {"PATH=", "HOME=", "USER=", "LOGNAME=", "TMPDIR=", "LANG=", "LC_ALL=",
                           "LC_CTYPE=", "XDG_CONFIG_HOME=", "XDG_DATA_HOME=", "XDG_RUNTIME_DIR="};
    for (char **cur = environ; *cur && count < 22; ++cur) {
        for (size_t i = 0; i < sizeof names / sizeof *names; ++i) {
            if (!strncmp(*cur, names[i], strlen(names[i]))) { env[count++] = *cur; break; }
        }
    }
    env[count] = "NO_COLOR=1";

    posix_spawnattr_t attr;
    if (posix_spawnattr_init(&attr)) goto cleanup;
    posix_spawn_file_actions_t actions;
    if (posix_spawn_file_actions_init(&actions)) { posix_spawnattr_destroy(&attr); goto cleanup; }
    short flags = POSIX_SPAWN_SETPGROUP;
#ifdef POSIX_SPAWN_CLOEXEC_DEFAULT
    flags |= POSIX_SPAWN_CLOEXEC_DEFAULT;
#endif
    int rc = posix_spawnattr_setflags(&attr, flags);
    if (!rc) rc = posix_spawnattr_setpgroup(&attr, 0);
    if (!rc) rc = posix_spawn_file_actions_adddup2(&actions, ends[1], STDIN_FILENO);
    if (!rc) rc = posix_spawn_file_actions_adddup2(&actions, ends[1], STDOUT_FILENO);
    if (!rc) rc = posix_spawn_file_actions_addopen(&actions, STDERR_FILENO, "/dev/null", O_WRONLY, 0);
#if defined(__GLIBC__) && defined(__GLIBC_PREREQ)
#if __GLIBC_PREREQ(2, 34)
    if (!rc) rc = posix_spawn_file_actions_addclosefrom_np(&actions, 3);
#endif
#endif
#if defined(__APPLE__) || defined(__GLIBC__)
    if (!rc) rc = posix_spawn_file_actions_addchdir_np(&actions, "/");
#endif
    pid_t pid;
    if (!rc) rc = posix_spawn(&pid, args[0], &actions, &attr, args, env);
    posix_spawn_file_actions_destroy(&actions);
    posix_spawnattr_destroy(&attr);
    if (!rc) {
        *p = (struct ModelPipe){pid, ends[0], pipe_time() + timeout};
        ok = true;
    }
cleanup:
    close(ends[1]);
    if (!ok) close(ends[0]);
    return ok;
}

static bool pipe_ready(const struct ModelPipe *p, const struct Job *j, short events) {
    while (!atomic_load(&j->cancelled) && pipe_time() < p->deadline) {
        struct pollfd fd = { .fd = p->fd, .events = events };
        int n = poll(&fd, 1, 100);
        if (n > 0) return (fd.revents & (events | POLLHUP)) != 0;
        if (n < 0 && errno != EINTR) return false;
    }
    return false;
}

static bool pipe_write(const struct ModelPipe *p, const struct Job *j) {
    size_t pos = 0;
    while (pos < j->body_len) {
        if (!pipe_ready(p, j, POLLOUT)) return false;
        int flags = 0;
#ifdef MSG_NOSIGNAL
        flags = MSG_NOSIGNAL;
#endif
        ssize_t n = send(p->fd, j->body + pos, j->body_len - pos, flags);
        if (n < 0 && (errno == EINTR || errno == EAGAIN)) continue;
        if (n <= 0) return false;
        pos += (size_t)n;
    }
    return true;
}

static bool pipe_read(const struct ModelPipe *p, struct Job *j) {
    char buffer[8192];
    bool complete = false;
    while (pipe_ready(p, j, POLLIN)) {
        ssize_t n = recv(p->fd, buffer, sizeof buffer, 0);
        if (n < 0 && (errno == EINTR || errno == EAGAIN)) continue;
        if (!n) { complete = true; break; }
        if (n < 0 || !bm_append(j, buffer, (size_t)n)) break;
    }
    wipe(buffer, sizeof buffer);
    return complete;
}

static bool pipe_close(struct ModelPipe *p, struct Job *j, bool success) {
    if (!p->pid) return false;
    close(p->fd);
    int status = 0;
    pid_t rc = 0;
    while (success && !atomic_load(&j->cancelled) && pipe_time() < p->deadline) {
        rc = waitpid(p->pid, &status, WNOHANG);
        if (rc < 0 && errno == EINTR) { rc = 0; continue; }
        if (rc) break;
        poll(NULL, 0, 5);
    }
    if (!rc) {
        kill(-p->pid, SIGKILL);
        while (waitpid(p->pid, &status, 0) < 0 && errno == EINTR) {}
    }
    *p = (struct ModelPipe){0};
    return rc > 0 && WIFEXITED(status) && WEXITSTATUS(status) == 0;
}

static int pipe_command(struct Job *j, char **args, int timeout) {
    struct ModelPipe p = {0};
    if (!pipe_spawn(&p, args, timeout)) return -4;
    bool done = pipe_write(&p, j) && !shutdown(p.fd, SHUT_WR) && pipe_read(&p, j);
    return pipe_close(&p, j, done) && j->length ? 200 : -1;
}
