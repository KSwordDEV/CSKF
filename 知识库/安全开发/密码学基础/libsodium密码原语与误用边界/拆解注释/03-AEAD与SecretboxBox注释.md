# 拆解注释 03：AEAD、Secretbox 与 Box

本篇围绕 libsodium 标签 `1.0.23-RELEASE`（annotated tag 对象 `4d3871db9490f069a136fd280ce9a5dc74f22dcd`，解引用提交 `b31e16007ab367999aa20228e6e47bb069dd0693`，提交日期 2026-12-21）的固定快照，围绕ChaCha20-Poly1305 原始与 IETF 构造、XChaCha20 扩展、AES-256-GCM 头文件与 AESNI 实现、XSalsa20-Poly1305 secretbox、Curve25519 密钥封装与 easy/detached 包装层，节选 27 处上游源码并逐段说明，覆盖 12 个归档文件。所有路径相对归档目录 `上游原文/libsodium-1.0.23-RELEASE/`，代码块由构建脚本按 1-based 闭区间逐行抽取，未改动任何字符。全部内容为静态阅读，未安装、未编译、未启动或执行 libsodium、构建工具、编译器或任何依赖，未运行任何编译、测试或探测，结论未执行、未实测。

## 一、ChaCha20-Poly1305 与 XChaCha20 构造

### 1. IETF 构造的密钥、nonce、标签与消息上限

原文件 `src/libsodium/include/sodium/crypto_aead_chacha20poly1305.h` L14-35：
```
/* -- IETF ChaCha20-Poly1305 construction with a 96-bit nonce and a 32-bit internal counter -- */

#define crypto_aead_chacha20poly1305_ietf_KEYBYTES 32U
SODIUM_EXPORT
size_t crypto_aead_chacha20poly1305_ietf_keybytes(void);

#define crypto_aead_chacha20poly1305_ietf_NSECBYTES 0U
SODIUM_EXPORT
size_t crypto_aead_chacha20poly1305_ietf_nsecbytes(void);

#define crypto_aead_chacha20poly1305_ietf_NPUBBYTES 12U

SODIUM_EXPORT
size_t crypto_aead_chacha20poly1305_ietf_npubbytes(void);

#define crypto_aead_chacha20poly1305_ietf_ABYTES 16U
SODIUM_EXPORT
size_t crypto_aead_chacha20poly1305_ietf_abytes(void);

#define crypto_aead_chacha20poly1305_ietf_MESSAGEBYTES_MAX \
    SODIUM_MIN(SODIUM_SIZE_MAX - crypto_aead_chacha20poly1305_ietf_ABYTES, \
               (64ULL * ((1ULL << 32) - 1ULL)))
```

IETF ChaCha20-Poly1305 使用 32 字节密钥、12 字节 nonce，无独立秘密 nonce（`NSECBYTES` 为 0），认证标签 16 字节；消息上限取 `SODIUM_SIZE_MAX - 16` 与 `64 * (2^32 - 1)` 的较小值，即约 256 GiB。头文件把加密、解密、分离标签、附加数据与密钥生成接口一并列出，调用方必须把 `clen`、`maclen` 与上限比较。

### 2. 原始 ChaCha20-Poly1305 构造的 64 位 nonce

原文件 `src/libsodium/include/sodium/crypto_aead_chacha20poly1305.h` L92-113：
```
/* -- Original ChaCha20-Poly1305 construction with a 64-bit nonce and a 64-bit internal counter -- */

#define crypto_aead_chacha20poly1305_KEYBYTES 32U
SODIUM_EXPORT
size_t crypto_aead_chacha20poly1305_keybytes(void);

#define crypto_aead_chacha20poly1305_NSECBYTES 0U
SODIUM_EXPORT
size_t crypto_aead_chacha20poly1305_nsecbytes(void);

#define crypto_aead_chacha20poly1305_NPUBBYTES 8U
SODIUM_EXPORT
size_t crypto_aead_chacha20poly1305_npubbytes(void);

#define crypto_aead_chacha20poly1305_ABYTES 16U
SODIUM_EXPORT
size_t crypto_aead_chacha20poly1305_abytes(void);

#define crypto_aead_chacha20poly1305_MESSAGEBYTES_MAX \
    (SODIUM_SIZE_MAX - crypto_aead_chacha20poly1305_ABYTES)
SODIUM_EXPORT
size_t crypto_aead_chacha20poly1305_messagebytes_max(void);
```

原始构造仍使用 32 字节密钥与 16 字节标签，但 nonce 为 8 字节、内部计数器 64 位，`MESSAGEBYTES_MAX` 为 `SODIUM_SIZE_MAX - 16`。它与 IETF 构造不可混用，nonce 长度、计数器布局和 Poly1305 输入格式都不同；归档同时保留两者，是因为旧协议和 NaCl 生态中仍有调用。

### 3. 原始构造的加密分离路径

原文件 `src/libsodium/crypto_aead/chacha20poly1305/aead_chacha20poly1305.c` L20-58：
```
int
crypto_aead_chacha20poly1305_encrypt_detached(unsigned char *c,
                                              unsigned char *mac,
                                              unsigned long long *maclen_p,
                                              const unsigned char *m,
                                              unsigned long long mlen,
                                              const unsigned char *ad,
                                              unsigned long long adlen,
                                              const unsigned char *nsec,
                                              const unsigned char *npub,
                                              const unsigned char *k)
{
    crypto_onetimeauth_poly1305_state state;
    unsigned char                     block0[64U];
    unsigned char                     slen[8U];

    (void) nsec;
    crypto_stream_chacha20(block0, sizeof block0, npub, k);
    crypto_onetimeauth_poly1305_init(&state, block0);
    sodium_memzero(block0, sizeof block0);

    crypto_onetimeauth_poly1305_update(&state, ad, adlen);
    STORE64_LE(slen, (uint64_t) adlen);
    crypto_onetimeauth_poly1305_update(&state, slen, sizeof slen);

    crypto_stream_chacha20_xor_ic(c, m, mlen, npub, 1U, k);

    crypto_onetimeauth_poly1305_update(&state, c, mlen);
    STORE64_LE(slen, (uint64_t) mlen);
    crypto_onetimeauth_poly1305_update(&state, slen, sizeof slen);

    crypto_onetimeauth_poly1305_final(&state, mac);
    sodium_memzero(&state, sizeof state);

    if (maclen_p != NULL) {
        *maclen_p = crypto_aead_chacha20poly1305_ABYTES;
    }
    return 0;
}
```

原始构造先用 `crypto_stream_chacha20()` 在第 0 块生成 64 字节流，前 32 字节初始化为 Poly1305 状态后立即擦除块；随后依次认证附加数据、其 8 字节小端长度、从计数器 1 开始的 ChaCha20 密文与密文长度，最后写出 16 字节标签并擦除状态。该构造没有 IETF 的 16 字节对齐补零步骤。

### 4. IETF 构造的加密分离路径

原文件 `src/libsodium/crypto_aead/chacha20poly1305/aead_chacha20poly1305.c` L91-133：
```
int
crypto_aead_chacha20poly1305_ietf_encrypt_detached(unsigned char *c,
                                                   unsigned char *mac,
                                                   unsigned long long *maclen_p,
                                                   const unsigned char *m,
                                                   unsigned long long mlen,
                                                   const unsigned char *ad,
                                                   unsigned long long adlen,
                                                   const unsigned char *nsec,
                                                   const unsigned char *npub,
                                                   const unsigned char *k)
{
    crypto_onetimeauth_poly1305_state state;
    unsigned char                     block0[64U];
    unsigned char                     slen[8U];

    (void) nsec;
    crypto_stream_chacha20_ietf(block0, sizeof block0, npub, k);
    crypto_onetimeauth_poly1305_init(&state, block0);
    sodium_memzero(block0, sizeof block0);

    crypto_onetimeauth_poly1305_update(&state, ad, adlen);
    crypto_onetimeauth_poly1305_update(&state, _pad0, (0x10 - adlen) & 0xf);

    crypto_stream_chacha20_ietf_xor_ic(c, m, mlen, npub, 1U, k);

    crypto_onetimeauth_poly1305_update(&state, c, mlen);
    crypto_onetimeauth_poly1305_update(&state, _pad0, (0x10 - mlen) & 0xf);

    STORE64_LE(slen, (uint64_t) adlen);
    crypto_onetimeauth_poly1305_update(&state, slen, sizeof slen);

    STORE64_LE(slen, (uint64_t) mlen);
    crypto_onetimeauth_poly1305_update(&state, slen, sizeof slen);

    crypto_onetimeauth_poly1305_final(&state, mac);
    sodium_memzero(&state, sizeof state);

    if (maclen_p != NULL) {
        *maclen_p = crypto_aead_chacha20poly1305_ietf_ABYTES;
    }
    return 0;
}
```

IETF 路径先在 12 字节 nonce 下生成首个 64 字节 ChaCha20 块，取前 32 字节作 Poly1305 一次性密钥并清零块。认证输入按规范排列为附加数据、附加数据零填充到 16 字节边界、密文、密文零填充、附加数据小端 64 位长度、密文小端 64 位长度；加密使用计数器 1 起始的 IETF 流，完成后清零认证状态。

### 5. IETF 组合接口的超限检查

原文件 `src/libsodium/crypto_aead/chacha20poly1305/aead_chacha20poly1305.c` L135-164：
```
int
crypto_aead_chacha20poly1305_ietf_encrypt(unsigned char *c,
                                          unsigned long long *clen_p,
                                          const unsigned char *m,
                                          unsigned long long mlen,
                                          const unsigned char *ad,
                                          unsigned long long adlen,
                                          const unsigned char *nsec,
                                          const unsigned char *npub,
                                          const unsigned char *k)
{
    unsigned long long clen = 0ULL;
    int                ret;

    if (mlen > crypto_aead_chacha20poly1305_ietf_MESSAGEBYTES_MAX) {
        sodium_misuse(); /* LCOV_EXCL_LINE */
    }
    ret = crypto_aead_chacha20poly1305_ietf_encrypt_detached(c,
                                                             c + mlen, NULL,
                                                             m, mlen,
                                                             ad, adlen,
                                                             nsec, npub, k);
    if (clen_p != NULL) {
        if (ret == 0) {
            clen = mlen + crypto_aead_chacha20poly1305_ietf_ABYTES;
        }
        *clen_p = clen;
    }
    return ret;
}
```

`crypto_aead_chacha20poly1305_ietf_encrypt()` 在消息长度超过 `MESSAGEBYTES_MAX` 时调用 `sodium_misuse()`，否则委托分离接口把标签写到 `c + mlen`；只有返回成功时才把 `clen_p` 设为明文长度加 16，失败时写回 0。这种“超限即误用、普通失败写零输出长度”的约定在多个组合 AEAD 接口中重复出现。

### 6. IETF 解密先验标签再释放明文

原文件 `src/libsodium/crypto_aead/chacha20poly1305/aead_chacha20poly1305.c` L247-300：
```
int
crypto_aead_chacha20poly1305_ietf_decrypt_detached(unsigned char *m,
                                                   unsigned char *nsec,
                                                   const unsigned char *c,
                                                   unsigned long long clen,
                                                   const unsigned char *mac,
                                                   const unsigned char *ad,
                                                   unsigned long long adlen,
                                                   const unsigned char *npub,
                                                   const unsigned char *k)
{
    crypto_onetimeauth_poly1305_state state;
    unsigned char                     block0[64U];
    unsigned char                     slen[8U];
    unsigned char                     computed_mac[crypto_aead_chacha20poly1305_ietf_ABYTES];
    unsigned long long                mlen;
    int                               ret;

    (void) nsec;
    crypto_stream_chacha20_ietf(block0, sizeof block0, npub, k);
    crypto_onetimeauth_poly1305_init(&state, block0);
    sodium_memzero(block0, sizeof block0);

    crypto_onetimeauth_poly1305_update(&state, ad, adlen);
    crypto_onetimeauth_poly1305_update(&state, _pad0, (0x10 - adlen) & 0xf);

    mlen = clen;
    crypto_onetimeauth_poly1305_update(&state, c, mlen);
    crypto_onetimeauth_poly1305_update(&state, _pad0, (0x10 - mlen) & 0xf);

    STORE64_LE(slen, (uint64_t) adlen);
    crypto_onetimeauth_poly1305_update(&state, slen, sizeof slen);

    STORE64_LE(slen, (uint64_t) mlen);
    crypto_onetimeauth_poly1305_update(&state, slen, sizeof slen);

    crypto_onetimeauth_poly1305_final(&state, computed_mac);
    sodium_memzero(&state, sizeof state);

    COMPILER_ASSERT(sizeof computed_mac == 16U);
    ret = crypto_verify_16(computed_mac, mac);
    sodium_memzero(computed_mac, sizeof computed_mac);
    if (m == NULL) {
        return ret;
    }
    if (ret != 0) {
        memset(m, 0, mlen);
        return -1;
    }
    ACQUIRE_FENCE;
    crypto_stream_chacha20_ietf_xor_ic(m, c, mlen, npub, 1U, k);

    return 0;
}
```

`..._ietf_decrypt_detached()` 用 nonce 与密钥重建 Poly1305 密钥，复算覆盖附加数据、密文与长度的标签，再用 `crypto_verify_16()` 常量时间比较并清零计算值。`m == NULL` 时只做认证并返回结果；认证失败时把 `mlen` 字节的明文缓冲区全部清零并返回 -1；认证成功后插入 `ACQUIRE_FENCE` 才调用 ChaCha20 解密。

### 7. IETF 组合解密的短输入处理

原文件 `src/libsodium/crypto_aead/chacha20poly1305/aead_chacha20poly1305.c` L302-330：
```
int
crypto_aead_chacha20poly1305_ietf_decrypt(unsigned char *m,
                                          unsigned long long *mlen_p,
                                          unsigned char *nsec,
                                          const unsigned char *c,
                                          unsigned long long clen,
                                          const unsigned char *ad,
                                          unsigned long long adlen,
                                          const unsigned char *npub,
                                          const unsigned char *k)
{
    unsigned long long mlen = 0ULL;
    int                ret = -1;

    if (clen >= crypto_aead_chacha20poly1305_ietf_ABYTES) {
        ret = crypto_aead_chacha20poly1305_ietf_decrypt_detached
            (m, nsec,
             c, clen - crypto_aead_chacha20poly1305_ietf_ABYTES,
             c + clen - crypto_aead_chacha20poly1305_ietf_ABYTES,
             ad, adlen, npub, k);
    }
    if (mlen_p != NULL) {
        if (ret == 0) {
            mlen = clen - crypto_aead_chacha20poly1305_ietf_ABYTES;
        }
        *mlen_p = mlen;
    }
    return ret;
}
```

组合解密接口先在 `clen >= 16` 时把最后 16 字节当作标签、其余作为密文交给分离解密；`clen` 过短时保持初始 `ret = -1`，不做指针运算。无论成功还是失败，只要调用方提供 `mlen_p`，失败时写 0、成功时写 `clen - 16`。这避免调用方在认证失败后读取未初始化的明文长度。

### 8. XChaCha20 构造的 24 字节 nonce

原文件 `src/libsodium/include/sodium/crypto_aead_xchacha20poly1305.h` L14-33：
```
#define crypto_aead_xchacha20poly1305_ietf_KEYBYTES 32U
SODIUM_EXPORT
size_t crypto_aead_xchacha20poly1305_ietf_keybytes(void);

#define crypto_aead_xchacha20poly1305_ietf_NSECBYTES 0U
SODIUM_EXPORT
size_t crypto_aead_xchacha20poly1305_ietf_nsecbytes(void);

#define crypto_aead_xchacha20poly1305_ietf_NPUBBYTES 24U
SODIUM_EXPORT
size_t crypto_aead_xchacha20poly1305_ietf_npubbytes(void);

#define crypto_aead_xchacha20poly1305_ietf_ABYTES 16U
SODIUM_EXPORT
size_t crypto_aead_xchacha20poly1305_ietf_abytes(void);

#define crypto_aead_xchacha20poly1305_ietf_MESSAGEBYTES_MAX \
    (SODIUM_SIZE_MAX - crypto_aead_xchacha20poly1305_ietf_ABYTES)
SODIUM_EXPORT
size_t crypto_aead_xchacha20poly1305_ietf_messagebytes_max(void);
```

XChaCha20-Poly1305 接口保持 32 字节密钥与 16 字节标签，但 nonce 扩展到 24 字节，消息上限为 `SODIUM_SIZE_MAX - 16`。更长 nonce 允许随机生成而显著降低碰撞概率，代价是要先从大 nonce 派生内部子密钥与 12 字节 IETF nonce；头文件末尾另给出 `IETF` 风格别名。

### 9. HChaCha20 派生与加密入口

原文件 `src/libsodium/crypto_aead/xchacha20poly1305/aead_xchacha20poly1305.c` L121-173：
```
int
crypto_aead_xchacha20poly1305_ietf_encrypt_detached(unsigned char *c,
                                                    unsigned char *mac,
                                                    unsigned long long *maclen_p,
                                                    const unsigned char *m,
                                                    unsigned long long mlen,
                                                    const unsigned char *ad,
                                                    unsigned long long adlen,
                                                    const unsigned char *nsec,
                                                    const unsigned char *npub,
                                                    const unsigned char *k)
{
    unsigned char k2[crypto_core_hchacha20_OUTPUTBYTES];
    unsigned char npub2[crypto_aead_chacha20poly1305_ietf_NPUBBYTES] = { 0 };
    int           ret;

    crypto_core_hchacha20(k2, npub, k, NULL);
    memcpy(npub2 + 4, npub + crypto_core_hchacha20_INPUTBYTES,
           crypto_aead_chacha20poly1305_ietf_NPUBBYTES - 4);
    ret = _encrypt_detached(c, mac, maclen_p, m, mlen, ad, adlen,
                            nsec, npub2, k2);
    sodium_memzero(k2, crypto_core_hchacha20_OUTPUTBYTES);

    return ret;
}

int
crypto_aead_xchacha20poly1305_ietf_encrypt(unsigned char *c,
                                           unsigned long long *clen_p,
                                           const unsigned char *m,
                                           unsigned long long mlen,
                                           const unsigned char *ad,
                                           unsigned long long adlen,
                                           const unsigned char *nsec,
                                           const unsigned char *npub,
                                           const unsigned char *k)
{
    unsigned long long clen = 0ULL;
    int                ret;

    if (mlen > crypto_aead_xchacha20poly1305_ietf_MESSAGEBYTES_MAX) {
        sodium_misuse(); /* LCOV_EXCL_LINE */
    }
    ret = crypto_aead_xchacha20poly1305_ietf_encrypt_detached
        (c, c + mlen, NULL, m, mlen, ad, adlen, nsec, npub, k);
    if (clen_p != NULL) {
        if (ret == 0) {
            clen = mlen + crypto_aead_xchacha20poly1305_ietf_ABYTES;
        }
        *clen_p = clen;
    }
    return ret;
}
```

XChaCha20 加密分离路径调用 `crypto_core_hchacha20()`，以 24 字节 nonce 的前 16 字节和主密钥派生 32 字节子密钥 `k2`，并构造 12 字节 `npub2`：前 4 字节为零，后 8 字节复制 nonce 从输入常量偏移起的字节。内部调用 IETF 加密分离实现后立即清零 `k2`。组合入口在消息超过上限时调用 `sodium_misuse()`，成功才写出长度。

### 10. XChaCha20 解密与组合包装

原文件 `src/libsodium/crypto_aead/xchacha20poly1305/aead_xchacha20poly1305.c` L175-227：
```
int
crypto_aead_xchacha20poly1305_ietf_decrypt_detached(unsigned char *m,
                                                    unsigned char *nsec,
                                                    const unsigned char *c,
                                                    unsigned long long clen,
                                                    const unsigned char *mac,
                                                    const unsigned char *ad,
                                                    unsigned long long adlen,
                                                    const unsigned char *npub,
                                                    const unsigned char *k)
{
    unsigned char k2[crypto_core_hchacha20_OUTPUTBYTES];
    unsigned char npub2[crypto_aead_chacha20poly1305_ietf_NPUBBYTES] = { 0 };
    int           ret;

    crypto_core_hchacha20(k2, npub, k, NULL);
    memcpy(npub2 + 4, npub + crypto_core_hchacha20_INPUTBYTES,
           crypto_aead_chacha20poly1305_ietf_NPUBBYTES - 4);
    ret = _decrypt_detached(m, nsec, c, clen, mac, ad, adlen, npub2, k2);
    sodium_memzero(k2, crypto_core_hchacha20_OUTPUTBYTES);

    return ret;
}

int
crypto_aead_xchacha20poly1305_ietf_decrypt(unsigned char *m,
                                           unsigned long long *mlen_p,
                                           unsigned char *nsec,
                                           const unsigned char *c,
                                           unsigned long long clen,
                                           const unsigned char *ad,
                                           unsigned long long adlen,
                                           const unsigned char *npub,
                                           const unsigned char *k)
{
    unsigned long long mlen = 0ULL;
    int                ret  = -1;

    if (clen >= crypto_aead_xchacha20poly1305_ietf_ABYTES) {
        ret = crypto_aead_xchacha20poly1305_ietf_decrypt_detached
            (m, nsec,
             c, clen - crypto_aead_xchacha20poly1305_ietf_ABYTES,
             c + clen - crypto_aead_xchacha20poly1305_ietf_ABYTES,
             ad, adlen, npub, k);
    }
    if (mlen_p != NULL) {
        if (ret == 0) {
            mlen = clen - crypto_aead_xchacha20poly1305_ietf_ABYTES;
        }
        *mlen_p = mlen;
    }
    return ret;
}
```

解密分离路径执行同样的 HChaCha20 派生与 `npub2` 构造，把工作委托给内部 IETF 分离解密函数，返回前清零子密钥。组合入口要求 `clen` 至少为 16，否则保持 -1，并把最后 16 字节作为标签；`mlen_p` 在失败时写 0、成功时写 `clen - 16`。内部 IETF 路径的失败清零与 `ACQUIRE_FENCE` 同样适用于 XChaCha20。

## 二、AES-256-GCM 头文件、回退与 AESNI 实现

### 11. AES-GCM 使用警告与替代建议

原文件 `src/libsodium/include/sodium/crypto_aead_aes256gcm.h` L4-22：
```
/*
 * WARNING: Despite being the most popular AEAD construction due to its
 * use in TLS, safely using AES-GCM in a different context is tricky.
 *
 * No more than ~ 350 GB of input data should be encrypted with a given key.
 * This is for ~ 16 KB messages -- Actual figures vary according to
 * message sizes.
 *
 * In addition, nonces are short and repeated nonces would totally destroy
 * the security of this scheme.
 *
 * Nonces should thus come from atomic counters, which can be difficult to
 * set up in a distributed environment.
 *
 * Unless you absolutely need AES-GCM, use crypto_aead_xchacha20poly1305_ietf_*()
 * instead. It doesn't have any of these limitations.
 * Or, if you don't need to authenticate additional data, just stick to
 * crypto_secretbox().
 */
```

头文件开头用大段警告说明 AES-GCM 虽流行但安全使用困难：同一密钥加密数据总量建议不超过约 350 GB（按约 16 KiB 消息估算），nonce 只有 12 字节，重复 nonce 会彻底破坏安全性，因而 nonce 需要原子计数器并带来分布式环境配置问题。注释建议除非确实需要 AES-GCM，否则改用 XChaCha20-Poly1305，若不需要认证附加数据则可直接用 secretbox。

### 12. AES-256-GCM 参数、消息上限与状态结构

原文件 `src/libsodium/include/sodium/crypto_aead_aes256gcm.h` L37-61：
```
#define crypto_aead_aes256gcm_KEYBYTES  32U
SODIUM_EXPORT
size_t crypto_aead_aes256gcm_keybytes(void);

#define crypto_aead_aes256gcm_NSECBYTES 0U
SODIUM_EXPORT
size_t crypto_aead_aes256gcm_nsecbytes(void);

#define crypto_aead_aes256gcm_NPUBBYTES 12U
SODIUM_EXPORT
size_t crypto_aead_aes256gcm_npubbytes(void);

#define crypto_aead_aes256gcm_ABYTES    16U
SODIUM_EXPORT
size_t crypto_aead_aes256gcm_abytes(void);

#define crypto_aead_aes256gcm_MESSAGEBYTES_MAX \
    SODIUM_MIN(SODIUM_SIZE_MAX - crypto_aead_aes256gcm_ABYTES, \
               (16ULL * ((1ULL << 32) - 2ULL)))
SODIUM_EXPORT
size_t crypto_aead_aes256gcm_messagebytes_max(void);

typedef struct CRYPTO_ALIGN(16) crypto_aead_aes256gcm_state_ {
    unsigned char opaque[512];
} crypto_aead_aes256gcm_state;
```

该构造定义 32 字节密钥、12 字节 nonce、16 字节标签，消息上限取 `SODIUM_SIZE_MAX - 16` 与 `16 * (2^32 - 2)` 的较小值，约 64 GiB；另定义 16 字节对齐、512 字节不透明容器的 `crypto_aead_aes256gcm_state` 用于 `beforenm` 预计算。头文件同时提供一次性密钥接口、分离/组合接口以及 `afternm` 变体，运行前必须用 `is_available()` 判断实现是否可用。

### 13. 未启用实现时的 ENOSYS 回退

原文件 `src/libsodium/crypto_aead/aes256gcm/aead_aes256gcm.c` L50-76：
```
#if !((defined(HAVE_ARMCRYPTO) && defined(NATIVE_LITTLE_ENDIAN)) || \
      (defined(HAVE_TMMINTRIN_H) && defined(HAVE_WMMINTRIN_H)))

#ifndef ENOSYS
#define ENOSYS ENXIO
#endif

int
crypto_aead_aes256gcm_encrypt_detached(unsigned char *c, unsigned char *mac,
                                       unsigned long long *maclen_p, const unsigned char *m,
                                       unsigned long long mlen, const unsigned char *ad,
                                       unsigned long long adlen, const unsigned char *nsec,
                                       const unsigned char *npub, const unsigned char *k)
{
    errno = ENOSYS;
    return -1;
}

int
crypto_aead_aes256gcm_encrypt(unsigned char *c, unsigned long long *clen_p, const unsigned char *m,
                              unsigned long long mlen, const unsigned char *ad,
                              unsigned long long adlen, const unsigned char *nsec,
                              const unsigned char *npub, const unsigned char *k)
{
    errno = ENOSYS;
    return -1;
}
```

当编译期既没有 ARMCRYPTO 小端支持，也没有 `tmmintrin.h` 与 `wmmintrin.h` 时，该文件编入一组占位函数：加密、解密与 `beforenm` 均把 `errno` 设为 `ENOSYS` 并返回 -1；若系统未定义 `ENOSYS`，则用 `ENXIO` 代替。调用方不能只检查链接成功，必须在运行期调用 `crypto_aead_aes256gcm_is_available()` 或处理 `ENOSYS`。

### 14. 回退实现的可用性查询

原文件 `src/libsodium/crypto_aead/aes256gcm/aead_aes256gcm.c` L151-157：
```
int
crypto_aead_aes256gcm_is_available(void)
{
    return 0;
}

#endif
```

回退分支的 `crypto_aead_aes256gcm_is_available()` 固定返回 0。真正的 AESNI 实现位于 `aesni/aead_aes256gcm_aesni.c`，由构建系统按条件加入；因此同一个公开头可能对应“始终不可用”的占位目标文件或“按 CPU 特性运行”的加速目标文件，源码层的可用性判断必须结合所选编译单元。

### 15. AESNI 源文件的编译守卫与目标属性

原文件 `src/libsodium/crypto_aead/aes256gcm/aesni/aead_aes256gcm_aesni.c` L7-30：
```
#include "core.h"
#include "crypto_aead_aes256gcm.h"
#include "crypto_verify_16.h"
#include "export.h"
#include "private/common.h"
#include "private/sse2_64_32.h"
#include "randombytes.h"
#include "runtime.h"
#include "utils.h"

#if defined(HAVE_TMMINTRIN_H) && defined(HAVE_WMMINTRIN_H)

# ifdef __clang__
#  pragma clang attribute push(__attribute__((target("aes,avx,pclmul"))), apply_to = function)
# elif defined(__GNUC__)
#  pragma GCC target("aes,avx,pclmul")
# endif

#if !defined(_MSC_VER) || _MSC_VER < 1800
#define __vectorcall
#endif

#include <tmmintrin.h>
#include <wmmintrin.h>
```

AESNI 实现只在同时具备 `tmmintrin.h` 与 `wmmintrin.h` 时编译；对 clang 使用 `target("aes,avx,pclmul")` 属性推送，对 GCC 使用 `#pragma GCC target`，并引入对应 intrinsics 头。它说明该实现依赖 AES、AVX 与 PCLMUL 指令集，运行期还必须通过可用性检查，不能在缺少这些特性的 CPU 上直接调用。

### 16. AESNI 参数常量与 7 块并行

原文件 `src/libsodium/crypto_aead/aes256gcm/aesni/aead_aes256gcm_aesni.c` L32-45：
```
#define ABYTES    crypto_aead_aes256gcm_ABYTES
#define NPUBBYTES crypto_aead_aes256gcm_NPUBBYTES
#define KEYBYTES  crypto_aead_aes256gcm_KEYBYTES

#define PARALLEL_BLOCKS 7
#undef USE_KARATSUBA_MULTIPLICATION

typedef __m128i BlockVec;

#define LOAD128(a)                       _mm_loadu_si128((const BlockVec *) (a))
#define STORE128(a, b)                   _mm_storeu_si128((BlockVec *) (a), (b))
#define AES_ENCRYPT(block_vec, rkey)     _mm_aesenc_si128((block_vec), (rkey))
#define AES_ENCRYPTLAST(block_vec, rkey) _mm_aesenclast_si128((block_vec), (rkey))
#define AES_KEYGEN(block_vec, rc)        _mm_aeskeygenassist_si128((block_vec), (rc))
```

文件开头把标签、nonce、密钥长度映射到公开宏，定义 `PARALLEL_BLOCKS` 为 7，并用 `__m128i` 作为块向量类型与加载、存储、AES 轮函数宏。7 块并行是该实现组织 CTR 与 GHASH 运算的静态参数，注释未在归档代码中给出选择推导；阅读时只需知道它影响吞吐和内部块批处理，不改变公开接口语义。

### 17. AESNI 加密分离路径的边界与计数器设置

原文件 `src/libsodium/crypto_aead/aes256gcm/aesni/aead_aes256gcm_aesni.c` L736-776：
```
int
crypto_aead_aes256gcm_encrypt_detached_afternm(unsigned char *c, unsigned char *mac,
                                               unsigned long long *maclen_p, const unsigned char *m,
                                               unsigned long long m_len_, const unsigned char *ad,
                                               unsigned long long   ad_len_,
                                               const unsigned char *nsec, const unsigned char *npub,
                                               const crypto_aead_aes256gcm_state *st_)
{
    const State                   *st = (const State *) (const void *) st_;
    GHash                          sth;
    CRYPTO_ALIGN(16) unsigned char j[16];
    size_t                         gh_required_blocks;
    const size_t                   ad_len = (size_t) ad_len_;
    const size_t                   m_len  = (size_t) m_len_;

    (void) nsec;
    if (maclen_p != NULL) {
        *maclen_p = 0;
    }
    if (ad_len_ > SODIUM_SIZE_MAX || m_len_ > SODIUM_SIZE_MAX) {
        sodium_misuse();
    }
    gh_required_blocks = required_blocks(ad_len, m_len);
    if (gh_required_blocks == 0) {
        memset(mac, 0xd0, ABYTES);
        memset(c, 0, m_len);
        return -1;
    }

    gh_init(&sth);

    memcpy(j, npub, NPUBBYTES);
    STORE32_BE(j + NPUBBYTES, 2);

    aes_gcm_encrypt_generic(st, &sth, mac, c, m, m_len, ad, ad_len, j);

    if (maclen_p != NULL) {
        *maclen_p = ABYTES;
    }
    return 0;
}
```

`..._encrypt_detached_afternm()` 先把 `maclen_p` 清零，检查附加数据与明文长度是否超出 `SODIUM_SIZE_MAX`，超限调用 `sodium_misuse()`。`required_blocks()` 返回 0 时把标签填 `0xd0`、密文清零并返回 -1；正常路径把 nonce 复制到 16 字节计数器块，在大端第 12 字节后写入初值 2，再调用通用加密流程。

### 18. AESNI 解密分离路径的先算后验

原文件 `src/libsodium/crypto_aead/aes256gcm/aesni/aead_aes256gcm_aesni.c` L901-944：
```
int
crypto_aead_aes256gcm_decrypt_detached_afternm(unsigned char *m, unsigned char *nsec,
                                               const unsigned char *c, unsigned long long c_len_,
                                               const unsigned char *mac, const unsigned char *ad,
                                               unsigned long long                 ad_len_,
                                               const unsigned char               *npub,
                                               const crypto_aead_aes256gcm_state *st_)
{
    const State                   *st = (const State *) (const void *) st_;
    GHash                          sth;
    CRYPTO_ALIGN(16) unsigned char j[16];
    unsigned char                  computed_mac[16];
    size_t                         gh_required_blocks;
    const size_t                   ad_len = (size_t) ad_len_;
    const size_t                   c_len  = (size_t) c_len_;
    const size_t                   m_len  = c_len;

    (void) nsec;
    if (ad_len_ > SODIUM_SIZE_MAX || c_len_ > SODIUM_SIZE_MAX) {
        sodium_misuse();
    }
    if (m == NULL) {
        return crypto_aead_aes256gcm_verify_mac(nsec, c, c_len, mac, ad, ad_len, npub, st_);
    }
    gh_required_blocks = required_blocks(ad_len, m_len);
    if (gh_required_blocks == 0) {
        return -1;
    }

    gh_init(&sth);

    memcpy(j, npub, NPUBBYTES);
    STORE32_BE(j + NPUBBYTES, 2);

    aes_gcm_decrypt_generic(st, &sth, computed_mac, m, c, m_len, ad, ad_len, j);

    if (crypto_verify_16(mac, computed_mac) != 0) {
        sodium_memzero(computed_mac, sizeof computed_mac);
        memset(m, 0xd0, m_len);
        return -1;
    }
    ACQUIRE_FENCE;
    return 0;
}
```

`..._decrypt_detached_afternm()` 先做长度上限检查；`m == NULL` 时转交只验标签的辅助函数。否则计算所需 GHASH 块数，为 0 直接返回 -1，然后执行解密与标签计算；`crypto_verify_16()` 不匹配时清零计算标签、用 `0xd0` 覆盖明文并返回 -1，匹配后执行 `ACQUIRE_FENCE` 再返回 0。它与 ChaCha20 路径失败清零 `0x00` 的填充值不同。

### 19. AESNI 运行期可用性与属性弹出

原文件 `src/libsodium/crypto_aead/aes256gcm/aesni/aead_aes256gcm_aesni.c` L1014-1024：
```
int
crypto_aead_aes256gcm_is_available(void)
{
    return sodium_runtime_has_pclmul() & sodium_runtime_has_aesni() & sodium_runtime_has_avx();
}

#ifdef __clang__
# pragma clang attribute pop
#endif

#endif
```

`crypto_aead_aes256gcm_is_available()` 返回 `sodium_runtime_has_pclmul() & sodium_runtime_has_aesni() & sodium_runtime_has_avx()`，三个条件同时满足才可使用；文件末尾在 clang 下弹出目标属性并结束编译守卫。这意味着即使 CPU 支持 AES-NI，只要编译时未启用对应头文件或缺少任一 PCLMUL/AVX 特性，公开接口仍可能返回不可用或回退。

## 三、Secretbox 与 NaCl 兼容实现

### 20. Secretbox 参数与最大消息长度

原文件 `src/libsodium/include/sodium/crypto_secretbox_xsalsa20poly1305.h` L15-29：
```
#define crypto_secretbox_xsalsa20poly1305_KEYBYTES 32U
SODIUM_EXPORT
size_t crypto_secretbox_xsalsa20poly1305_keybytes(void);

#define crypto_secretbox_xsalsa20poly1305_NONCEBYTES 24U
SODIUM_EXPORT
size_t crypto_secretbox_xsalsa20poly1305_noncebytes(void);

#define crypto_secretbox_xsalsa20poly1305_MACBYTES 16U
SODIUM_EXPORT
size_t crypto_secretbox_xsalsa20poly1305_macbytes(void);

/* Only for the libsodium API - The NaCl compatibility API would require BOXZEROBYTES extra bytes */
#define crypto_secretbox_xsalsa20poly1305_MESSAGEBYTES_MAX \
    (crypto_stream_xsalsa20_MESSAGEBYTES_MAX - crypto_secretbox_xsalsa20poly1305_MACBYTES)
```

XSalsa20-Poly1305 secretbox 使用 32 字节密钥、24 字节 nonce 与 16 字节 MAC；库风格接口的最大消息长度定义为 `crypto_stream_xsalsa20_MESSAGEBYTES_MAX - 16`，即流密码上限扣除标签。头文件明确区分普通接口与需要额外零填充的 NaCl 兼容接口，两者输入长度与输出布局不同。

### 21. NaCl 兼容接口的零字节常量

原文件 `src/libsodium/include/sodium/crypto_secretbox_xsalsa20poly1305.h` L53-63：
```
/* -- NaCl compatibility interface ; Requires padding -- */

#define crypto_secretbox_xsalsa20poly1305_BOXZEROBYTES 16U
SODIUM_EXPORT
size_t crypto_secretbox_xsalsa20poly1305_boxzerobytes(void);

#define crypto_secretbox_xsalsa20poly1305_ZEROBYTES \
    (crypto_secretbox_xsalsa20poly1305_BOXZEROBYTES + \
     crypto_secretbox_xsalsa20poly1305_MACBYTES)
SODIUM_EXPORT
size_t crypto_secretbox_xsalsa20poly1305_zerobytes(void);
```

NaCl 兼容接口要求调用方在密文和明文前预留 `BOXZEROBYTES` 为 16 字节的零块，`ZEROBYTES` 等于 16 加 16 字节 MAC 即 32。这里的常量只描述旧接口的填充布局；普通 `crypto_secretbox_easy()` 返回的密文直接是“16 字节 MAC 后接密文”，不需要调用方额外补零。

### 22. 库风格 secretbox 加密分离路径

原文件 `src/libsodium/crypto_secretbox/crypto_secretbox_easy.c` L16-68：
```
int
crypto_secretbox_detached(unsigned char *c, unsigned char *mac,
                          const unsigned char *m,
                          unsigned long long mlen, const unsigned char *n,
                          const unsigned char *k)
{
    crypto_onetimeauth_poly1305_state state;
    unsigned char                     block0[64U];
    unsigned char                     subkey[crypto_stream_salsa20_KEYBYTES];
    unsigned long long                i;
    unsigned long long                mlen0;

    crypto_core_hsalsa20(subkey, n, k, NULL);

    if (((uintptr_t) c > (uintptr_t) m &&
         (uintptr_t) c - (uintptr_t) m < mlen) ||
        ((uintptr_t) m > (uintptr_t) c &&
         (uintptr_t) m - (uintptr_t) c < mlen)) { /* LCOV_EXCL_LINE */
        memmove(c, m, mlen);
        m = c;
    }
    memset(block0, 0U, crypto_secretbox_ZEROBYTES);
    COMPILER_ASSERT(64U >= crypto_secretbox_ZEROBYTES);
    mlen0 = mlen;
    if (mlen0 > 64U - crypto_secretbox_ZEROBYTES) {
        mlen0 = 64U - crypto_secretbox_ZEROBYTES;
    }
    for (i = 0U; i < mlen0; i++) {
        block0[i + crypto_secretbox_ZEROBYTES] = m[i];
    }
    crypto_stream_salsa20_xor(block0, block0,
                              mlen0 + crypto_secretbox_ZEROBYTES,
                              n + 16, subkey);
    COMPILER_ASSERT(crypto_secretbox_ZEROBYTES >=
                    crypto_onetimeauth_poly1305_KEYBYTES);
    crypto_onetimeauth_poly1305_init(&state, block0);

    for (i = 0U; i < mlen0; i++) {
        c[i] = block0[crypto_secretbox_ZEROBYTES + i];
    }
    sodium_memzero(block0, sizeof block0);
    if (mlen > mlen0) {
        crypto_stream_salsa20_xor_ic(c + mlen0, m + mlen0, mlen - mlen0,
                                     n + 16, 1U, subkey);
    }
    sodium_memzero(subkey, sizeof subkey);

    crypto_onetimeauth_poly1305_update(&state, c, mlen);
    crypto_onetimeauth_poly1305_final(&state, mac);
    sodium_memzero(&state, sizeof state);

    return 0;
}
```

该路径先用 HSalsa20 从 24 字节 nonce 与密钥派生 32 字节子密钥，处理明文与密文重叠的内存区间；构造 32 字节零前缀加首段明文的 64 字节首块，用 `counter = 0` 的 Salsa20 密钥流异或首块，前 32 字节作为 Poly1305 密钥，复制首段密文后以计数器 1 加密剩余明文。最后对全部密文计算标签，并清零首块、子密钥与认证状态。

### 23. 库风格 secretbox 解密分离路径

原文件 `src/libsodium/crypto_secretbox/crypto_secretbox_easy.c` L82-136：
```
int
crypto_secretbox_open_detached(unsigned char *m, const unsigned char *c,
                               const unsigned char *mac,
                               unsigned long long clen,
                               const unsigned char *n,
                               const unsigned char *k)
{
    unsigned char      block0[64U];
    unsigned char      subkey[crypto_stream_salsa20_KEYBYTES];
    unsigned long long i;
    unsigned long long mlen0;

    crypto_core_hsalsa20(subkey, n, k, NULL);
    crypto_stream_salsa20(block0, crypto_stream_salsa20_KEYBYTES,
                          n + 16, subkey);
    if (crypto_onetimeauth_poly1305_verify(mac, c, clen, block0) != 0) {
        sodium_memzero(subkey, sizeof subkey);
        sodium_memzero(block0, sizeof block0);
        return -1;
    }
    if (m == NULL) {
        sodium_memzero(subkey, sizeof subkey);
        sodium_memzero(block0, sizeof block0);
        return 0;
    }
    ACQUIRE_FENCE;
    if (((uintptr_t) c > (uintptr_t) m &&
         (uintptr_t) c - (uintptr_t) m < clen) ||
        ((uintptr_t) m > (uintptr_t) c &&
         (uintptr_t) m - (uintptr_t) c < clen)) { /* LCOV_EXCL_LINE */
        memmove(m, c, clen);
        c = m;
    }
    mlen0 = clen;
    if (mlen0 > 64U - crypto_secretbox_ZEROBYTES) {
        mlen0 = 64U - crypto_secretbox_ZEROBYTES;
    }
    for (i = 0U; i < mlen0; i++) {
        block0[crypto_secretbox_ZEROBYTES + i] = c[i];
    }
    crypto_stream_salsa20_xor(block0, block0,
                              crypto_secretbox_ZEROBYTES + mlen0,
                              n + 16, subkey);
    for (i = 0U; i < mlen0; i++) {
        m[i] = block0[i + crypto_secretbox_ZEROBYTES];
    }
    sodium_memzero(block0, sizeof block0);
    if (clen > mlen0) {
        crypto_stream_salsa20_xor_ic(m + mlen0, c + mlen0, clen - mlen0,
                                     n + 16, 1U, subkey);
    }
    sodium_memzero(subkey, sizeof subkey);

    return 0;
}
```

解密先用 HSalsa20 派生子密钥并生成首块密钥流，再调用 Poly1305 验证标签；验证失败只清零子密钥与首块并返回 -1，不改写调用方的 `m`。`m == NULL` 时仅验证并返回 0。验证成功后执行 `ACQUIRE_FENCE`，处理重叠区间并按与加密相反的流程解密首块和剩余数据，最后清零临时秘密。

### 24. NaCl 兼容 secretbox 的加密与验证顺序

原文件 `src/libsodium/crypto_secretbox/xsalsa20poly1305/secretbox_xsalsa20poly1305.c` L8-55：
```
int
crypto_secretbox_xsalsa20poly1305(unsigned char *c, const unsigned char *m,
                                  unsigned long long mlen,
                                  const unsigned char *n,
                                  const unsigned char *k)
{
    int i;

    if (mlen < 32) {
        return -1;
    }
    crypto_stream_xsalsa20_xor(c, m, mlen, n, k);
    crypto_onetimeauth_poly1305(c + 16, c + 32, mlen - 32, c);
    for (i = 0; i < 16; ++i) {
        c[i] = 0;
    }
    return 0;
}

int
crypto_secretbox_xsalsa20poly1305_open(unsigned char *m, const unsigned char *c,
                                       unsigned long long clen,
                                       const unsigned char *n,
                                       const unsigned char *k)
{
    unsigned char subkey[32];
    int           i;

    if (clen < 32) {
        return -1;
    }
    crypto_stream_xsalsa20(subkey, 32, n, k);
    if (crypto_onetimeauth_poly1305_verify(c + 16, c + 32,
                                           clen - 32, subkey) != 0) {
        sodium_memzero(subkey, sizeof subkey);
        return -1;
    }
    sodium_memzero(subkey, sizeof subkey);
    if (m == NULL) {
        return 0;
    }
    ACQUIRE_FENCE;
    crypto_stream_xsalsa20_xor(m, c, clen, n, k);
    for (i = 0; i < 32; ++i) {
        m[i] = 0;
    }
    return 0;
}
```

NaCl 兼容加密要求明文至少 32 字节，先用 XSalsa20 对全部数据异或，再把 `c[16..]` 起始的 `c+32` 与长度 `mlen-32` 交给 Poly1305，标签写入 `c+16`，并把前 16 字节清零。打开时要求密文至少 32 字节，先派生 32 字节子密钥验证标签，成功后清零子密钥；`m == NULL` 只验签，否则执行 `ACQUIRE_FENCE` 后再解密并清零前 32 字节。

## 四、Box 的非对称密钥封装与 easy 包装

### 25. Curve25519 密钥对与共享前置密钥派生

原文件 `src/libsodium/crypto_box/curve25519xsalsa20poly1305/box_curve25519xsalsa20poly1305.c` L11-49：
```
int
crypto_box_curve25519xsalsa20poly1305_seed_keypair(unsigned char *pk,
                                                   unsigned char *sk,
                                                   const unsigned char *seed)
{
    unsigned char hash[64];

    crypto_hash_sha512(hash, seed, 32);
    memcpy(sk, hash, 32);
    sodium_memzero(hash, sizeof hash);

    return crypto_scalarmult_curve25519_base(pk, sk);
}

int
crypto_box_curve25519xsalsa20poly1305_keypair(unsigned char *pk,
                                              unsigned char *sk)
{
    randombytes_buf(sk, 32);

    return crypto_scalarmult_curve25519_base(pk, sk);
}

int
crypto_box_curve25519xsalsa20poly1305_beforenm(unsigned char *k,
                                               const unsigned char *pk,
                                               const unsigned char *sk)
{
    static const unsigned char zero[16] = { 0 };
    unsigned char s[32];

    if (crypto_scalarmult_curve25519(s, sk, pk) != 0) {
        return -1;
    }
    crypto_core_hsalsa20(k, zero, s, NULL);
    sodium_memzero(s, sizeof s);

    return 0;
}
```

种子密钥对把 32 字节种子做 SHA-512，取前 32 字节作 Curve25519 私钥并立即清零摘要，再调用 `crypto_scalarmult_curve25519_base()` 生成公钥；随机密钥对直接用 32 字节随机数作私钥。`beforenm()` 执行 `crypto_scalarmult_curve25519()` 取得共享点，失败返回 -1，随后用 16 字节零 nonce 的 HSalsa20 把共享点扩展成 32 字节 `k`，最后清零共享点。

### 26. box_detached 与 box_easy 的共享密钥包装

原文件 `src/libsodium/crypto_box/crypto_box_easy.c` L20-61：
```
int
crypto_box_detached(unsigned char *c, unsigned char *mac,
                    const unsigned char *m, unsigned long long mlen,
                    const unsigned char *n, const unsigned char *pk,
                    const unsigned char *sk)
{
    unsigned char k[crypto_box_BEFORENMBYTES];
    int           ret;

    COMPILER_ASSERT(crypto_box_BEFORENMBYTES >= crypto_secretbox_KEYBYTES);
    if (crypto_box_beforenm(k, pk, sk) != 0) {
        return -1;
    }
    ret = crypto_box_detached_afternm(c, mac, m, mlen, n, k);
    sodium_memzero(k, sizeof k);

    return ret;
}

int
crypto_box_easy_afternm(unsigned char *c, const unsigned char *m,
                        unsigned long long mlen, const unsigned char *n,
                        const unsigned char *k)
{
    if (mlen > crypto_box_MESSAGEBYTES_MAX) {
        sodium_misuse(); /* LCOV_EXCL_LINE */
    }
    return crypto_box_detached_afternm(c + crypto_box_MACBYTES, c, m, mlen, n,
                                       k);
}

int
crypto_box_easy(unsigned char *c, const unsigned char *m,
                unsigned long long mlen, const unsigned char *n,
                const unsigned char *pk, const unsigned char *sk)
{
    if (mlen > crypto_box_MESSAGEBYTES_MAX) {
        sodium_misuse(); /* LCOV_EXCL_LINE */
    }
    return crypto_box_detached(c + crypto_box_MACBYTES, c, m, mlen, n,
                               pk, sk);
}
```

`crypto_box_detached()` 先调用 `beforenm()` 得到 32 字节 `k`，失败直接返回 -1，否则委托 `crypto_box_detached_afternm()` 并清零 `k`。`crypto_box_easy_afternm()` 与 `crypto_box_easy()` 在消息超过 `MESSAGEBYTES_MAX` 时调用 `sodium_misuse()`，成功时把标签写在前 16 字节、密文紧随其后；easy 接口把底层 secretbox 的布局隐藏起来。

### 27. box_open_easy 的短输入与分离包装

原文件 `src/libsodium/crypto_box/crypto_box_easy.c` L91-115：
```
int
crypto_box_open_easy_afternm(unsigned char *m, const unsigned char *c,
                             unsigned long long clen, const unsigned char *n,
                             const unsigned char *k)
{
    if (clen < crypto_box_MACBYTES) {
        return -1;
    }
    return crypto_box_open_detached_afternm(m, c + crypto_box_MACBYTES, c,
                                            clen - crypto_box_MACBYTES,
                                            n, k);
}

int
crypto_box_open_easy(unsigned char *m, const unsigned char *c,
                     unsigned long long clen, const unsigned char *n,
                     const unsigned char *pk, const unsigned char *sk)
{
    if (clen < crypto_box_MACBYTES) {
        return -1;
    }
    return crypto_box_open_detached(m, c + crypto_box_MACBYTES, c,
                                    clen - crypto_box_MACBYTES,
                                    n, pk, sk);
}
```

`crypto_box_open_easy_afternm()` 与 `crypto_box_open_easy()` 在 `clen < 16` 时直接返回 -1，否则把前 16 字节当作标签、剩余部分当作密文交给对应的分离打开函数。它们不预先清零明文缓冲；是否改写明文取决于底层 secretbox 路径，而库风格 secretbox 的 MAC 失败路径本身不改写 `m`，调用方不能假定失败后缓冲被擦除。
