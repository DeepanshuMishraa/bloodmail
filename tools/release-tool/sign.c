#include <stdint.h>
#include <stdlib.h>

#ifdef __linux__
#include <openssl/evp.h>
#include <openssl/pem.h>
#include <openssl/rsa.h>
#endif

int32_t bm_release_digest(const uint8_t *data, size_t len, uint8_t *out, size_t capacity) {
#ifdef __linux__
    unsigned int written = 0;
    return capacity == 32 && EVP_Digest(data, len, out, &written, EVP_sha256(), NULL) == 1 && written == capacity;
#else
    return 0;
#endif
}

int32_t bm_release_sign(const uint8_t *der, size_t len, const uint8_t *payload, size_t size,
                        uint8_t *signature, size_t capacity) {
#ifdef __linux__
    const char *pem = getenv("BLOODMAIL_UPDATE_SIGNING_KEY");
    if (!pem || !*pem || size != 128 || capacity != 384 || len > 8192) return 0;
    BIO *bio = BIO_new_mem_buf(pem, -1);
    EVP_PKEY *key = bio ? PEM_read_bio_PrivateKey(bio, NULL, NULL, "") : NULL;
    BIO_free(bio);
    const uint8_t *cursor = der;
    EVP_PKEY *pub = d2i_PublicKey(EVP_PKEY_RSA, NULL, &cursor, (long)len);
    EVP_MD_CTX *ctx = EVP_MD_CTX_new();
    EVP_PKEY_CTX *rsa = NULL;
    int ok = ctx && key && pub && cursor == der + len &&
        EVP_PKEY_base_id(key) == EVP_PKEY_RSA && EVP_PKEY_bits(key) == 3072 &&
        EVP_DigestSignInit(ctx, &rsa, EVP_sha256(), NULL, key) == 1 &&
        EVP_PKEY_CTX_set_rsa_padding(rsa, RSA_PKCS1_PADDING) > 0 &&
        EVP_DigestSign(ctx, signature, &capacity, payload, size) == 1 && capacity == 384 &&
        EVP_MD_CTX_reset(ctx) == 1 &&
        EVP_DigestVerifyInit(ctx, &rsa, EVP_sha256(), NULL, pub) == 1 &&
        EVP_PKEY_CTX_set_rsa_padding(rsa, RSA_PKCS1_PADDING) > 0 &&
        EVP_DigestVerify(ctx, signature, capacity, payload, size) == 1;
    EVP_MD_CTX_free(ctx);
    EVP_PKEY_free(pub);
    EVP_PKEY_free(key);
    return ok;
#else
    return 0;
#endif
}
