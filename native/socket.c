// Opaque, worker-owned byte streams. Blood owns all mail protocols,
// STARTTLS sequencing, request framing, credentials and response parsing.
#include "network.h"
#ifdef _WIN32
#include <ws2tcpip.h>
#include <wincrypt.h>
#define SECURITY_WIN32
#include <security.h>
#include <schannel.h>
#define BM_SOCKET_IO
static _Thread_local struct MailTLS *tls;
static _Thread_local struct {
    bool idling;
    uint64_t deadline;
    size_t cursor, end;
    char input[16384];
} stream;
static bool imap_live(struct Job *j) {
    return !atomic_load(&j->cancelled) && GetTickCount64() < stream.deadline;
}
static int imap_timeout(void) { return 200; }
#include "gmail_schannel.h"
#else
#include <arpa/inet.h>
#include <netdb.h>
#include <unistd.h>
#include <fcntl.h>
#include <errno.h>
#include <poll.h>
#include <signal.h>
#include <pthread.h>
#ifdef __APPLE__
#include <Security/SecCertificate.h>
#include <Security/SecPolicy.h>
#include <Security/SecTrust.h>
#include <Security/SecureTransport.h>
#else
#include <openssl/ssl.h>
#include <openssl/x509v3.h>
#endif
#endif

struct Peer {
    struct Job *job;
    char host[254];
    enum { PEER_PLAIN, PEER_FAILED, PEER_TLS } state;
#ifdef _WIN32
    struct MailTLS *session;
    size_t at, end;
    char pending[16384];
#else
    int fd;
    uint64_t deadline;
#ifdef __APPLE__
    SSLContextRef ssl;
#else
    SSL *ssl;
#endif
#endif
};

#ifdef _WIN32
static bool bridge_ip(PCERT_INFO info) {
    PCERT_EXTENSION san = CertFindExtension(szOID_SUBJECT_ALT_NAME2,info->cExtension,info->rgExtension);
    PCERT_ALT_NAME_INFO names = NULL;
    DWORD size = 0, ip = htonl(INADDR_LOOPBACK);
    if (!san || !CryptDecodeObjectEx(X509_ASN_ENCODING,X509_ALTERNATE_NAME,san->Value.pbData,
            san->Value.cbData,CRYPT_DECODE_ALLOC_FLAG,NULL,&names,&size)) return false;
    bool ok = false;
    for (DWORD i=0; i<names->cAltEntry; ++i) {
        PCERT_ALT_NAME_ENTRY entry = &names->rgAltEntry[i];
        if (entry->dwAltNameChoice == CERT_ALT_NAME_IP_ADDRESS && entry->IPAddress.cbData == sizeof ip &&
            !memcmp(entry->IPAddress.pbData,&ip,sizeof ip)) ok = true;
    }
    LocalFree(names);
    return ok;
}

static bool bridge_certificate(SLICE(cert)) {
    PCCERT_CONTEXT peer = NULL;
    if (QueryContextAttributesW(&tls->context,SECPKG_ATTR_REMOTE_CERT_CONTEXT,&peer) != SEC_E_OK || !peer) return false;
    HCERTSTORE roots = CertOpenStore(CERT_STORE_PROV_MEMORY,0,0,0,NULL);
    CERT_CHAIN_ENGINE_CONFIG config = { .cbSize=sizeof config, .hExclusiveRoot=roots };
    HCERTCHAINENGINE engine = NULL;
    PCCERT_CHAIN_CONTEXT chain = NULL;
    LPSTR usage = szOID_PKIX_KP_SERVER_AUTH;
    CERT_CHAIN_PARA params = { .cbSize=sizeof params, .RequestedUsage={USAGE_MATCH_TYPE_AND,{1,&usage}} };
    SSL_EXTRA_CERT_CHAIN_POLICY_PARA ssl = { .cbSize=sizeof ssl, .dwAuthType=AUTHTYPE_SERVER, .pwszServerName=L"127.0.0.1" };
    CERT_CHAIN_POLICY_PARA policy = { .cbSize=sizeof policy, .pvExtraPolicyPara=&ssl };
    CERT_CHAIN_POLICY_STATUS status = { .cbSize=sizeof status };
    DWORD flags = CERT_CHAIN_CACHE_ONLY_URL_RETRIEVAL | CERT_CHAIN_DISABLE_AIA | CERT_CHAIN_DISABLE_AUTH_ROOT_AUTO_UPDATE;
    bool ok = peer->cbCertEncoded == cert_len && !memcmp(peer->pbCertEncoded,cert,cert_len) &&
        bridge_ip(peer->pCertInfo) && roots && CertAddCertificateContextToStore(roots,peer,CERT_STORE_ADD_NEW,NULL) &&
        CertCreateCertificateChainEngine(&config,&engine) &&
        CertGetCertificateChain(engine,peer,NULL,NULL,&params,flags,NULL,&chain) &&
        chain->TrustStatus.dwErrorStatus == CERT_TRUST_NO_ERROR &&
        CertVerifyCertificateChainPolicy(CERT_CHAIN_POLICY_SSL,chain,&policy,&status) && !status.dwError;
    if (chain) CertFreeCertificateChain(chain);
    if (engine) CertFreeCertificateChainEngine(engine);
    if (roots) CertCloseStore(roots,0);
    CertFreeCertificateContext(peer);
    return ok;
}
#else
static uint64_t clock_ms(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return ts.tv_sec * 1000ULL + ts.tv_nsec / 1000000;
}
static bool ready(struct Peer *p, short events) {
    struct pollfd fd = { .fd=p->fd, .events=events };
    while (!atomic_load(&p->job->cancelled) && clock_ms() < p->deadline) {
        int n = poll(&fd, 1, 200);
        if (n > 0) return (fd.revents & events) != 0;
        if (n < 0 && errno != EINTR) break;
    }
    return false;
}
static ssize_t transfer(struct Peer *p, void *data, size_t n, bool writing) {
    for (;;) {
        ssize_t got = writing ? send(p->fd,data,n,0) : recv(p->fd,data,n,0);
        if (got >= 0) return got;
        if (errno == EINTR) continue;
        if ((errno != EAGAIN && errno != EWOULDBLOCK) || !ready(p,writing ? POLLOUT : POLLIN)) return -1;
    }
}
#ifdef __APPLE__
static OSStatus secure_read(SSLConnectionRef ref, void *data, size_t *n) {
    ssize_t got = transfer((struct Peer *)ref, data, *n, false);
    bool partial = got > 0 && (size_t)got < *n;
    *n = got > 0 ? (size_t)got : 0;
    return got <= 0 ? errSSLClosedAbort : partial ? errSSLWouldBlock : noErr;
}
static OSStatus secure_write(SSLConnectionRef ref, const void *data, size_t *n) {
    ssize_t got = transfer((struct Peer *)ref, (void *)data, *n, true);
    bool partial = got > 0 && (size_t)got < *n;
    *n = got > 0 ? (size_t)got : 0;
    return got <= 0 ? errSSLClosedAbort : partial ? errSSLWouldBlock : noErr;
}
static OSStatus handshake(struct Peer *p) {
    OSStatus rc;
    do { rc = SSLHandshake(p->ssl); } while (rc==errSSLWouldBlock && clock_ms()<p->deadline);
    return rc;
}
static bool bridge_certificate(SSLContextRef ssl, SLICE(cert)) {
    SecTrustRef trust = NULL;
    if (SSLCopyPeerTrust(ssl,&trust) || !trust) return false;
    CFDataRef der = CFDataCreate(NULL,cert,cert_len);
    SecCertificateRef anchor = der ? SecCertificateCreateWithData(NULL,der) : NULL;
    CFDataRef issuer = anchor ? SecCertificateCopyNormalizedIssuerSequence(anchor) : NULL;
    CFDataRef subject = anchor ? SecCertificateCopyNormalizedSubjectSequence(anchor) : NULL;
    CFArrayRef roots = anchor ? CFArrayCreate(NULL,(const void **)&anchor,1,&kCFTypeArrayCallBacks) : NULL;
    SecPolicyRef policy = SecPolicyCreateSSL(true,CFSTR("127.0.0.1"));
    bool ok = roots && policy && issuer && subject && CFEqual(issuer,subject) &&
        !SecTrustSetPolicies(trust,policy) && !SecTrustSetNetworkFetchAllowed(trust,false);
    if (ok && !SecTrustEvaluateWithError(trust,NULL)) {
        ok = !SecTrustSetAnchorCertificates(trust,roots) && !SecTrustSetAnchorCertificatesOnly(trust,true) &&
            SecTrustEvaluateWithError(trust,NULL);
    }
    CFArrayRef chain = ok ? SecTrustCopyCertificateChain(trust) : NULL;
    CFDataRef leaf = chain && CFArrayGetCount(chain)==1 ?
        SecCertificateCopyData((SecCertificateRef)CFArrayGetValueAtIndex(chain,0)) : NULL;
    ok = leaf && CFEqual(leaf,der);
    if (leaf) CFRelease(leaf);
    if (chain) CFRelease(chain);
    if (policy) CFRelease(policy);
    if (roots) CFRelease(roots);
    if (issuer) CFRelease(issuer);
    if (subject) CFRelease(subject);
    if (anchor) CFRelease(anchor);
    if (der) CFRelease(der);
    CFRelease(trust);
    return ok;
}
#else
static bool bridge_trust(SSL_CTX *ctx, SLICE(cert)) {
    const unsigned char *cursor = cert;
    X509 *anchor = d2i_X509(NULL,&cursor,(long)cert_len);
    X509_STORE *store = SSL_CTX_get_cert_store(ctx);
    SSL_CTX_set_options(ctx,SSL_OP_NO_RENEGOTIATION);
    bool ok = anchor && cursor==cert+cert_len && X509_STORE_add_cert(store,anchor) &&
        X509_STORE_set_flags(store,X509_V_FLAG_CHECK_SS_SIGNATURE);
    X509_free(anchor);
    return ok;
}
static bool bridge_certificate(SSL *ssl, SLICE(cert)) {
    X509 *leaf = SSL_get_peer_certificate(ssl);
    unsigned char *der = NULL;
    bool ok = leaf && i2d_X509(leaf,&der)==(int)cert_len && !memcmp(der,cert,cert_len);
    OPENSSL_free(der);
    X509_free(leaf);
    return ok;
}
static bool ssl_wait(struct Peer *p, int code) {
    int error = SSL_get_error(p->ssl, code);
    return error == SSL_ERROR_WANT_READ ? ready(p, POLLIN) :
           error == SSL_ERROR_WANT_WRITE && ready(p, POLLOUT);
}
#endif
#endif

void bm_socket_close(uint64_t handle) {
    struct Peer *p = (struct Peer *)(uintptr_t)handle;
    if (!p) return;
#ifdef _WIN32
    tls = p->session;
    imap_disconnect();
    wipe(stream.input,sizeof stream.input);
#else
#ifdef __APPLE__
    if (p->ssl) CFRelease(p->ssl);
#else
    SSL_free(p->ssl);
#endif
    if (p->fd >= 0) close(p->fd);
#endif
    wipe((char *)p,sizeof *p);
    free(p);
}

uint64_t bm_socket_open(uint64_t job, SLICE(host), int32_t port) {
    if (!job || !host_len || host_len > 253 || memchr(host,0,host_len) || port < 1 || port > 65535) return 0;
    struct Peer *p = calloc(1,sizeof *p);
    if (!p) return 0;
    p->job = (struct Job *)(uintptr_t)job;
    memcpy(p->host,host,host_len);
    char service[8];
    snprintf(service,sizeof service,"%d",port);
#ifdef _WIN32
    tls = NULL;
    stream.deadline = GetTickCount64()+20000;
    bool ok = socket_connect(p->job,p->host,service);
    p->session = tls;
    if (ok) return (uintptr_t)p;
#else
    sigset_t blocked;
    sigemptyset(&blocked);
    sigaddset(&blocked,SIGPIPE);
    pthread_sigmask(SIG_BLOCK,&blocked,NULL);
    p->fd = -1;
    struct addrinfo hints = { .ai_family=AF_UNSPEC, .ai_socktype=SOCK_STREAM }, *all=NULL;
    if (!getaddrinfo(p->host,service,&hints,&all)) {
        int tries = 0;
        for (struct addrinfo *a=all; a && ++tries<=4 && !atomic_load(&p->job->cancelled); a=a->ai_next) {
            p->fd = socket(a->ai_family,a->ai_socktype,a->ai_protocol);
            if (p->fd < 0) continue;
            p->deadline = clock_ms()+5000;
            int err = 0;
            socklen_t len = sizeof err;
            if (fcntl(p->fd,F_SETFD,FD_CLOEXEC) == 0 && fcntl(p->fd,F_SETFL,O_NONBLOCK) == 0 &&
                (!connect(p->fd,a->ai_addr,a->ai_addrlen) ||
                (errno==EINPROGRESS && ready(p,POLLOUT) && !getsockopt(p->fd,SOL_SOCKET,SO_ERROR,&err,&len) && !err))) break;
            close(p->fd);
            p->fd = -1;
        }
        freeaddrinfo(all);
        if (p->fd >= 0) return (uintptr_t)p;
    }
#endif
    bm_socket_close((uintptr_t)p);
    return 0;
}

static bool bridge_peer(struct Peer *p) {
    if (strcmp(p->host,"127.0.0.1")) return false;
    struct sockaddr_in addr;
    socklen_t len = sizeof addr;
#ifdef _WIN32
    SOCKET fd = p->session->fd;
#else
    int fd = p->fd;
#endif
    return !getpeername(fd,(struct sockaddr *)&addr,&len) && len==sizeof addr &&
        addr.sin_family==AF_INET && addr.sin_addr.s_addr==htonl(INADDR_LOOPBACK);
}

static int32_t start_tls(uint64_t handle, bool bridge, SLICE(cert)) {
    struct Peer *p = (struct Peer *)(uintptr_t)handle;
    if (!p || p->state != PEER_PLAIN) return 0;
    p->state = PEER_FAILED;
    if (atomic_load(&p->job->cancelled)) return 0;
    if (bridge && (!cert || !cert_len || cert_len>8192 || !bridge_peer(p))) return 0;
#ifdef _WIN32
    tls = p->session;
    stream.deadline = GetTickCount64()+20000;
    wchar_t *host = wide(p->host,-1);
    bool ok = host && imap_negotiate(p->job,host,bridge) && (!bridge || bridge_certificate(cert,cert_len));
    free(host);
    if (!ok) return 0;
#else
    p->deadline = clock_ms()+20000;
#ifdef __APPLE__
    SSLContextRef ssl = p->ssl = SSLCreateContext(NULL,kSSLClientSide,kSSLStreamType);
    if (!ssl || SSLSetIOFuncs(ssl,secure_read,secure_write) || SSLSetConnection(ssl,p) ||
        SSLSetPeerDomainName(ssl,p->host,strlen(p->host)) ||
        SSLSetProtocolVersionMin(ssl,kTLSProtocol12)) return 0;
    if (bridge && (SSLSetSessionOption(ssl,kSSLSessionOptionBreakOnServerAuth,true) ||
        handshake(p)!=errSSLServerAuthCompleted || !bridge_certificate(ssl,cert,cert_len))) return 0;
    if (handshake(p)) return 0;
#else
    SSL_CTX *ctx = SSL_CTX_new(TLS_client_method());
    if (!ctx) return 0;
    SSL_CTX_set_verify(ctx,SSL_VERIFY_PEER,NULL);
    if (SSL_CTX_set_min_proto_version(ctx,TLS1_2_VERSION) &&
        (bridge ? bridge_trust(ctx,cert,cert_len) : SSL_CTX_set_default_verify_paths(ctx))) p->ssl = SSL_new(ctx);
    SSL_CTX_free(ctx);
    if (!p->ssl || !SSL_set_fd(p->ssl,p->fd)) return 0;
    struct in_addr ip;
    if (inet_pton(AF_INET,p->host,&ip) == 1) {
        if (!X509_VERIFY_PARAM_set1_ip_asc(SSL_get0_param(p->ssl),p->host)) return 0;
    } else if (!SSL_set_tlsext_host_name(p->ssl,p->host) || !SSL_set1_host(p->ssl,p->host)) return 0;
    int rc;
    while ((rc=SSL_connect(p->ssl)) != 1) if (!ssl_wait(p,rc)) return 0;
    if (bridge && !bridge_certificate(p->ssl,cert,cert_len)) return 0;
#endif
#endif
    p->state = PEER_TLS;
    return 1;
}

int32_t bm_socket_secure(uint64_t handle) {
    return start_tls(handle,false,NULL,0);
}

int32_t bm_socket_bridge_tls(uint64_t handle, SLICE(cert)) {
    return start_tls(handle,true,cert,cert_len);
}

// A read returns one available fragment. A write accepts the entire slice.
static int64_t exchange_bytes(uint64_t handle, uint8_t *bytes, size_t len, bool write, int32_t timeout) {
    struct Peer *p = (struct Peer *)(uintptr_t)handle;
    if (!p || p->state == PEER_FAILED || !len || len > 64*1024*1024 || timeout < 1 || timeout > 1500) return -1;
#ifdef _WIN32
    tls = p->session;
    stream.deadline = GetTickCount64() + timeout*1000;
#else
    p->deadline = clock_ms()+timeout*1000;
#endif
    size_t off = 0;
    while (off < len && !atomic_load(&p->job->cancelled)) {
        size_t n = len-off > 16384 ? 16384 : len-off;
        uint8_t *data = bytes+off;
#ifdef _WIN32
        if (p->state == PEER_PLAIN && write) {
            if (!imap_wire_out(p->job,(char *)data,n)) return -1;
        } else if (p->state == PEER_PLAIN) {
            int got = recv(tls->fd,(char *)data,(int)n,0);
            if (got<0 && WSAGetLastError()==WSAEWOULDBLOCK && imap_wait(p->job,POLLRDNORM)) continue;
            return got;
        } else if (write) {
            if (!imap_send(p->job,(char *)data,n)) return -1;
        } else {
            if (p->at==p->end) {
                if (!imap_read(p->job)) return tls->closed ? 0 : -1;
                p->at=0;
                p->end=stream.end;
                memcpy(p->pending,stream.input,p->end);
            }
            if (n>p->end-p->at) n=p->end-p->at;
            memcpy(data,p->pending+p->at,n);
            p->at+=n;
        }
#else
        if (p->state == PEER_PLAIN) {
            ssize_t got = transfer(p,data,n,write);
            if (got<=0) return -1;
            n=(size_t)got;
        } else {
#ifdef __APPLE__
            size_t done=0;
            OSStatus status = write ? SSLWrite(p->ssl,data,n,&done) : SSLRead(p->ssl,data,n,&done);
            if (status==errSSLWouldBlock && !done && clock_ms()<p->deadline) continue;
            if (!done) return status==errSSLClosedGraceful ? 0 : -1;
            n=done;
#else
            int got = write ? SSL_write(p->ssl,data,(int)n) : SSL_read(p->ssl,data,(int)n);
            if (got<=0) {
                if (ssl_wait(p,got)) continue;
                return !write && SSL_get_shutdown(p->ssl)&SSL_RECEIVED_SHUTDOWN ? 0 : -1;
            }
            n=(size_t)got;
#endif
        }
#endif
        if (!write) return (int64_t)n;
        off+=n;
#ifdef _WIN32
        stream.deadline = GetTickCount64() + (uint64_t)timeout*1000;
#else
        p->deadline = clock_ms() + (int64_t)timeout*1000;
#endif
    }
    return off==len ? (int64_t)len : -1;
}
int64_t bm_socket_send(uint64_t handle, SLICE(data)) {
    return exchange_bytes(handle,(uint8_t *)data,data_len,true,20);
}
int64_t bm_socket_receive(uint64_t handle, BUFFER(data), int32_t timeout) {
    return exchange_bytes(handle,data,data_len,false,timeout);
}
