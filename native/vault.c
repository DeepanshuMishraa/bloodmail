#include "bridge.h"

// op 0 = get, 1 = replace, 2 = remove. No plaintext fallback.
#ifdef __APPLE__
#include <Security/Security.h>

int64_t bm_vault(int32_t op, SLICE(data), BUFFER(out)) {
    const void *keys[] = { kSecClass, kSecAttrService, kSecAttrAccount };
    const void *values[] = { kSecClassGenericPassword, CFSTR("com.bloodmail.desktop"), CFSTR("Google") };
    CFMutableDictionaryRef query = CFDictionaryCreateMutable(NULL, 0,
        &kCFTypeDictionaryKeyCallBacks, &kCFTypeDictionaryValueCallBacks);
    for (int i = 0; i < 3; i++) CFDictionarySetValue(query, keys[i], values[i]);
    int64_t result = -1;
    if (op == 0) {
        CFDataRef found = NULL;
        CFDictionarySetValue(query, kSecReturnData, kCFBooleanTrue);
        OSStatus status = SecItemCopyMatching(query, (CFTypeRef *)&found);
        if (status == errSecItemNotFound) result = 0;
        if (status == errSecSuccess && found) {
            result = (int64_t)copy_out(out, out_len, CFDataGetBytePtr(found), (size_t)CFDataGetLength(found));
            CFRelease(found);
        }
    } else if (op == 1) {
        CFDataRef blob = CFDataCreate(NULL, data, (CFIndex)data_len);
        const void *attributes[] = { kSecValueData, kSecAttrAccessible };
        const void *contents[] = { blob, kSecAttrAccessibleWhenUnlockedThisDeviceOnly };
        CFDictionaryRef update = CFDictionaryCreate(NULL, attributes, contents, 2,
            &kCFTypeDictionaryKeyCallBacks, &kCFTypeDictionaryValueCallBacks);
        OSStatus status = SecItemUpdate(query, update);
        if (status == errSecItemNotFound) {
            CFDictionarySetValue(query, kSecValueData, blob);
            CFDictionarySetValue(query, kSecAttrAccessible, kSecAttrAccessibleWhenUnlockedThisDeviceOnly);
            status = SecItemAdd(query, NULL);
        }
        if (status == errSecSuccess) result = 1;
        CFRelease(update);
        CFRelease(blob);
    } else if (op == 2) {
        OSStatus status = SecItemDelete(query);
        if (status == errSecSuccess || status == errSecItemNotFound) result = 1;
    }
    CFRelease(query);
    return result;
}

#elif defined(_WIN32)
#include <wincred.h>
int64_t bm_vault(int32_t op, SLICE(data), BUFFER(out)) {
    wchar_t target[] = L"Bloodmail:Google";
    if (op == 0) {
        PCREDENTIALW item;
        if (!CredReadW(target, CRED_TYPE_GENERIC, 0, &item)) return GetLastError() == ERROR_NOT_FOUND ? 0 : -1;
        size_t n = copy_out(out, out_len, item->CredentialBlob, item->CredentialBlobSize);
        CredFree(item);
        return (int64_t)n;
    }
    if (op == 1 && data_len <= CRED_MAX_CREDENTIAL_BLOB_SIZE) {
        CREDENTIALW item = {0};
        item.Type = CRED_TYPE_GENERIC;
        item.TargetName = target;
        item.UserName = L"Google";
        item.Persist = CRED_PERSIST_LOCAL_MACHINE;
        item.CredentialBlob = (LPBYTE)data;
        item.CredentialBlobSize = (DWORD)data_len;
        return CredWriteW(&item, 0) ? 1 : -1;
    }
    if (op == 2) return CredDeleteW(target, CRED_TYPE_GENERIC, 0) || GetLastError() == ERROR_NOT_FOUND ? 1 : -1;
    return -1;
}
#else
#include <dlfcn.h>
// Lazy binding keeps GLib, D-Bus and their thread pools out of a sample
// session. Keep the module loaded once used, as GLib owns worker threads.
int64_t bm_vault(int32_t op, SLICE(data), BUFFER(out)) {
    static void *lib;
    if (!lib) lib = dlopen("libsecret-1.so.0", RTLD_NOW | RTLD_LOCAL);
    if (!lib) return -1;
    void *(*make)(const char *, int, ...) = dlsym(lib, "secret_schema_new");
    void (*drop)(void *) = dlsym(lib, "secret_schema_unref");
    char *(*lookup)(void *, void *, void *, ...) = dlsym(lib, "secret_password_lookup_sync");
    int (*store)(void *, const char *, const char *, const char *, void *, void *, ...) = dlsym(lib, "secret_password_store_sync");
    int (*clear)(void *, void *, void *, ...) = dlsym(lib, "secret_password_clear_sync");
    void (*release)(char *) = dlsym(lib, "secret_password_free");
    if (!make || !drop || !lookup || !store || !clear || !release) return -1;
    void *schema = make("com.bloodmail.desktop", 0, "provider", 0, NULL);
    if (!schema) return -1;
    int64_t result = -1;
    if (op == 0) {
        char *found = lookup(schema, NULL, NULL, "provider", "Google", NULL);
        result = found ? (int64_t)copy_out(out, out_len, found, strlen(found)) : 0;
        if (found) release(found);
    } else if (op == 1) {
        char *s = copy_bytes(data, data_len);
        if (s) {
            if (store(schema, NULL, "Bloodmail · Google", s, NULL, NULL, "provider", "Google", NULL)) result = 1;
            wipe(s, data_len);
            free(s);
        }
    } else if (op == 2) {
        if (clear(schema, NULL, NULL, "provider", "Google", NULL)) result = 1;
    }
    drop(schema);
    return result;
}
#endif
