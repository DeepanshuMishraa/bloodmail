#pragma once
#include "bridge.h"
#include <CoreFoundation/CoreFoundation.h>
#include <Security/Security.h>

// This is the public release certificate. A local development or ad hoc
// identity is never treated as the publisher of a downloaded app.
static const unsigned char mac_signer[] = {
#embed "../assets/macos-release.cer"
};

static bool mac_field(CFDictionaryRef fields, CFStringRef name, CFStringRef value) {
    CFTypeRef actual=CFDictionaryGetValue(fields,name);
    return value && actual && CFGetTypeID(actual)==CFStringGetTypeID() && CFEqual(actual,value);
}

static bool mac_release_metadata(CFDictionaryRef info, const char *version) {
    CFArrayRef certificates=CFDictionaryGetValue(info,kSecCodeInfoCertificates);
    CFDictionaryRef plist=CFDictionaryGetValue(info,kSecCodeInfoPList);
    CFStringRef identity=CFSTR("com.bloodmail.desktop");
    if (!certificates || CFGetTypeID(certificates)!=CFArrayGetTypeID() || !CFArrayGetCount(certificates) ||
        !plist || CFGetTypeID(plist)!=CFDictionaryGetTypeID() ||
        !mac_field(info,kSecCodeInfoIdentifier,identity) ||
        !mac_field(plist,CFSTR("CFBundleIdentifier"),identity) ||
        !mac_field(plist,CFSTR("CFBundleExecutable"),CFSTR("bloodmail"))) return false;
    SecCertificateRef leaf=(SecCertificateRef)CFArrayGetValueAtIndex(certificates,0);
    if (!leaf || CFGetTypeID(leaf)!=SecCertificateGetTypeID()) return false;
    CFDataRef der=SecCertificateCopyData(leaf);
    CFStringRef expected=CFStringCreateWithCString(NULL,version,kCFStringEncodingASCII);
    bool ok=der && CFDataGetLength(der)==(CFIndex)sizeof mac_signer &&
            !memcmp(CFDataGetBytePtr(der),mac_signer,sizeof mac_signer) &&
            mac_field(plist,CFSTR("CFBundleShortVersionString"),expected);
    if (expected) CFRelease(expected);
    if (der) CFRelease(der);
    return ok;
}

// Validate the nested executable signatures and sealed resources first.
// Compare the whole leaf certificate without changing any system trust list.
static bool trusted_mac_release(const char *path, const char *version) {
    CFURLRef url=CFURLCreateFromFileSystemRepresentation(NULL,(Bytes)path,(CFIndex)strlen(path),true);
    SecStaticCodeRef code=NULL;
    CFDictionaryRef info=NULL;
    SecCSFlags flags=kSecCSCheckAllArchitectures|kSecCSCheckNestedCode|kSecCSStrictValidate;
    bool ok=url && !SecStaticCodeCreateWithPath(url,kSecCSDefaultFlags,&code) && code &&
            !SecStaticCodeCheckValidity(code,flags,NULL) &&
            !SecCodeCopySigningInformation(code,kSecCSSigningInformation,&info) &&
            info && mac_release_metadata(info,version);
    if (info) CFRelease(info);
    if (code) CFRelease(code);
    if (url) CFRelease(url);
    return ok;
}
