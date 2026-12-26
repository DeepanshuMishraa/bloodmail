// Narrow OS boundary. Only fixed slot names are accepted for application data.
// OAuth refresh tokens take a separate path through the platform keyring.
#include "bridge.h"
#include <errno.h>
#include <limits.h>
#ifdef _WIN32
#include <bcrypt.h>
#include <wincred.h>
#include <direct.h>
#include <io.h>
#else
#include <unistd.h>
#include <sys/stat.h>
#include <fcntl.h>
#ifdef __APPLE__
#include <CommonCrypto/CommonDigest.h>
#include <Security/Security.h>
#else
#include <dlfcn.h>
#include <sys/random.h>
#endif
#endif

int64_t bm_now(void) { return (int64_t)time(NULL); }

int64_t bm_millis(void) {
#ifdef _WIN32
    return (int64_t)GetTickCount64();
#else
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec * 1000 + t.tv_nsec / 1000000;
#endif
}

int64_t bm_offset(int64_t seconds) {
    time_t instant = (time_t)seconds;
    struct tm tm;
#ifdef _WIN32
    if (localtime_s(&tm, &instant)) return 0;
    return (_mkgmtime64(&tm) - seconds) / 60;
#else
    if (!localtime_r(&instant, &tm)) return 0;
    return tm.tm_gmtoff / 60;
#endif
}

size_t bm_zone(BUFFER(out)) {
    const char *name = NULL;
#ifdef _WIN32
    // Windows 10 ships ICU with the Windows-to-IANA zone name mapping.
    HMODULE icu = LoadLibraryExW(L"icu.dll", NULL, LOAD_LIBRARY_SEARCH_SYSTEM32);
    if (icu) {
        typedef int32_t (*Convert)(const wchar_t *, int32_t, const char *, wchar_t *, int32_t, int32_t *);
        Convert convert = (Convert)(uintptr_t)GetProcAddress(icu, "ucal_getTimeZoneIDForWindowsID");
        DYNAMIC_TIME_ZONE_INFORMATION info;
        wchar_t result[256]; int32_t error = 0;
        if (convert && GetDynamicTimeZoneInformation(&info) != TIME_ZONE_ID_INVALID) {
            int32_t len = convert(info.TimeZoneKeyName, -1, NULL, result, 256, &error);
            if (len > 0 && len < 256 && error <= 0) {
                int n = WideCharToMultiByte(CP_UTF8, 0, result, len, (char *)out, (int)out_len, NULL, NULL);
                FreeLibrary(icu);
                return (size_t)n;
            }
        }
        FreeLibrary(icu);
    }
#else
    char path[PATH_MAX];
    const char *tz = getenv("TZ");
    if (tz && strchr(tz, '/') && tz[0] != ':' && tz[0] != '/') name = tz;
    if (!name && realpath("/etc/localtime", path)) {
        const char *pos = strstr(path, "/zoneinfo/");
        if (pos) name = pos + strlen("/zoneinfo/");
    }
#endif
    if (!name || !*name) name = "Etc/UTC";
    return copy_out(out, out_len, name, strlen(name));
}

int32_t bm_random(BUFFER(out)) {
    if (out_len != 32) return 0;
#ifdef _WIN32
    return BCryptGenRandom(NULL, out, (ULONG)out_len, BCRYPT_USE_SYSTEM_PREFERRED_RNG) >= 0;
#elif defined(__APPLE__)
    return SecRandomCopyBytes(kSecRandomDefault, out_len, out) == errSecSuccess;
#else
    ssize_t n;
    do { n = getrandom(out, out_len, 0); } while (n < 0 && errno == EINTR);
    return n == (ssize_t)out_len;
#endif
}

int32_t bm_sha256(SLICE(data), BUFFER(out)) {
    if (out_len != 32 || data_len > 4096) return 0;
#ifdef _WIN32
    BCRYPT_ALG_HANDLE alg = NULL;
    if (BCryptOpenAlgorithmProvider(&alg, BCRYPT_SHA256_ALGORITHM, NULL, 0) < 0) return 0;
    NTSTATUS status = BCryptHash(alg, NULL, 0, (PUCHAR)data, (ULONG)data_len, out, 32);
    BCryptCloseAlgorithmProvider(alg, 0);
    return status >= 0;
#elif defined(__APPLE__)
    return CC_SHA256(data, (CC_LONG)data_len, out) != NULL;
#else
    void *lib = dlopen("libcrypto.so.3", RTLD_NOW | RTLD_LOCAL);
    if (!lib) lib = dlopen("libcrypto.so.1.1", RTLD_NOW | RTLD_LOCAL);
    if (!lib) return 0;
    unsigned char *(*sha)(const unsigned char *, size_t, unsigned char *) = dlsym(lib, "SHA256");
    int ok = sha && sha(data, data_len, out);
    dlclose(lib);
    return ok;
#endif
}

static const char *const slots[] = {
    "preferences.bm", "client_secret.json", "mailbox.bm", "pending.bm",
    "agent.sock", "agent.lock", "draft.bm", "audit.bm", "session", "calendar.bm"
};

#ifdef _WIN32
typedef wchar_t Path[4096];
static bool path_for(int slot, Path out, bool temporary) {
    if (slot < 0 || (size_t)slot >= sizeof(slots)/sizeof(slots[0])) return false;
    const wchar_t *dir = _wgetenv(L"BLOODMAIL_HOME");
    const wchar_t *default_dir = _wgetenv(L"LOCALAPPDATA");
    if (!dir && !default_dir) return false;
    if (swprintf(out, 4000, L"%ls%ls", dir ? dir : default_dir, dir ? L"" : L"\\Bloodmail") <= 0) return false;
    if (_wmkdir(out) && errno != EEXIST) return false;
    size_t n = wcslen(out);
    return swprintf(out + n, 4096 - n, L"\\%hs%ls", slots[slot], temporary ? L".new" : L"") > 0;
}
#else
typedef char Path[PATH_MAX];
static bool path_for(int slot, Path out, bool temporary) {
    if (slot < 0 || (size_t)slot >= sizeof(slots)/sizeof(slots[0])) return false;
    const char *dir = getenv("BLOODMAIL_HOME");
    const char *home = getenv("HOME");
    if (!dir && !home) return false;
#ifdef __APPLE__
    const char *suffix = "/Library/Application Support/Bloodmail";
#else
    const char *suffix = "/.config/bloodmail";
    const char *config = getenv("XDG_CONFIG_HOME");
    if (!dir && config && config[0] == '/') { home = config; suffix = "/bloodmail"; }
#endif
    int len = snprintf(out, PATH_MAX, "%s%s", dir ? dir : home, dir ? "" : suffix);
    if (len <= 0 || len >= PATH_MAX - 80 || out[0] != '/') return false;
    if (mkdir(out, 0700) && errno != EEXIST) {
        if (errno != ENOENT) return false;
        char *slash = strrchr(out, '/');
        if (!slash) return false;
        *slash = 0;
        int ok = !mkdir(out, 0700) || errno == EEXIST;
        *slash = '/';
        if (!ok || (mkdir(out, 0700) && errno != EEXIST)) return false;
    }
    struct stat s;
    if (lstat(out, &s) || !S_ISDIR(s.st_mode) || s.st_uid != geteuid()) return false;
    if (s.st_mode & 077) return false;
    snprintf(out + len, PATH_MAX - (size_t)len, "/%s%s", slots[slot], temporary ? ".new" : "");
    return true;
}

bool bm_agent_path(bool lock, char *out, size_t cap) {
    Path path;
    if (!path_for(lock ? 5 : 4, path, false) || strlen(path) >= cap) return false;
    strcpy(out, path);
    return true;
}
#endif

int64_t bm_read(int32_t slot, BUFFER(out)) {
    Path path;
    if (!path_for(slot, path, false)) return -1;
#ifdef _WIN32
    FILE *f = _wfopen(path, L"rb");
#else
    int fd = open(path, O_RDONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK);
    if (fd < 0) return -1;
    struct stat st;
    if (fstat(fd, &st) || !S_ISREG(st.st_mode) || st.st_uid != geteuid()) { close(fd); return -1; }
    FILE *f = fdopen(fd, "rb");
    if (!f) close(fd);
#endif
    if (!f) return -1;
    if (fseek(f, 0, SEEK_END)) { fclose(f); return -1; }
    long n = ftell(f);
    if (n < 0 || n > 16 * 1024 * 1024) { fclose(f); return -1; }
    if (out_len) {
        rewind(f);
        if ((size_t)n > out_len || fread(out, 1, (size_t)n, f) != (size_t)n) n = -1;
    }
    fclose(f);
    return n;
}

int32_t bm_save(int32_t slot, SLICE(data)) {
    Path dest, tmp;
    if (data_len > 16 * 1024 * 1024 || !path_for(slot, dest, false) || !path_for(slot, tmp, true)) return 0;
#ifdef _WIN32
    if (!data_len) return DeleteFileW(dest) || GetLastError() == ERROR_FILE_NOT_FOUND;
    FILE *f = _wfopen(tmp, L"wb");
    if (!f) return 0;
    bool ok = fwrite(data, 1, data_len, f) == data_len && !fflush(f) && !_commit(_fileno(f));
    ok = !fclose(f) && ok;
    if (ok && MoveFileExW(tmp, dest, MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH)) return 1;
    DeleteFileW(tmp);
#else
    if (!data_len) return unlink(dest) == 0 || errno == ENOENT;
    size_t n = strlen(tmp);
    memcpy(tmp + n, ".XXXXXX", 8);
    int fd = mkstemp(tmp);
    if (fd < 0) return 0;
    size_t at = 0;
    while (at < data_len) {
        ssize_t wrote = write(fd, data + at, data_len - at);
        if (wrote < 0 && errno == EINTR) continue;
        if (wrote <= 0) break;
        at += (size_t)wrote;
    }
    bool ok = at == data_len && !fsync(fd);
    ok = !close(fd) && ok;
    if (ok && !rename(tmp, dest)) return 1;
    unlink(tmp);
#endif
    return 0;
}
