#include "linux.c"
#include <assert.h>

uint64_t bm_desktop_key(int32_t demo) { return demo ? 2 : 1; }

static void launch(int expected) {
    pid_t pid = fork();
    assert(pid >= 0);
    if (!pid) _exit(bm_claim(0) == expected ? 0 : 1);
    int status;
    assert(waitpid(pid, &status, 0) == pid && WIFEXITED(status) && !WEXITSTATUS(status));
}

int main(int argc, char **argv) {
    assert(argc == 2 && chdir(argv[1]) == 0);
    assert(!setenv("XDG_RUNTIME_DIR", argv[1], 1));
    assert(!unsetenv("HOME") && !unsetenv("BLOODMAIL_HOME"));
    assert(!chmod(".", 0755));
    launch(-1);
    assert(!chmod(".", 0700));
    const char *path = "bloodmail-1.sock";
    assert(!symlink("/dev/null", path));
    launch(-1);
    struct stat st;
    assert(!lstat(path, &st) && S_ISLNK(st.st_mode));
    assert(!unlink(path));
    launch(1);
    assert(!lstat(path, &st) && S_ISSOCK(st.st_mode) && st.st_uid == geteuid());
    assert(bm_claim(0) == 1);
    launch(0);
    assert(reopen_requested());
    assert(!reopen_requested());
    assert(!unsetenv("XDG_RUNTIME_DIR"));
    char link[4096];
    assert(snprintf(link, sizeof link, "%s/link", argv[1]) < (int)sizeof link);
    assert(!symlink(argv[1], link) && !setenv("HOME", link, 1));
    assert(!setenv("BLOODMAIL_HOME", argv[1], 1));
    launch(1);
    assert(!lstat(".bloodmail-runtime/bloodmail-1.sock", &st) && S_ISSOCK(st.st_mode));
    assert(!chmod(".bloodmail-runtime", 0755));
    launch(-1);
    return 0;
}
