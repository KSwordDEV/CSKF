# 拆解注释 04：签名、曲线、哈希与 KDF

本篇围绕 libsodium 标签 `1.0.23-RELEASE`（annotated tag 对象 `4d3871db9490f069a136fd280ce9a5dc74f22dcd`，解引用提交 `b31e16007ab367999aa20228e6e47bb069dd0693`，提交日期 2026-12-21）的固定快照，围绕Ed25519 密钥对、确定性签名、验证与组合打开，Ed25519/X25519 转换，Curve25519 小阶点拒绝与 Montgomery 阶梯，BLAKE2b 通用哈希、SipHash-2-4 短哈希与 BLAKE2b KDF，节选 26 处上游源码并逐段说明，覆盖 16 个归档文件。所有路径相对归档目录 `上游原文/libsodium-1.0.23-RELEASE/`，代码块由构建脚本按 1-based 闭区间逐行抽取，未改动任何字符。全部内容为静态阅读，未安装、未编译、未启动或执行 libsodium、构建工具、编译器或任何依赖，未运行任何编译、测试或探测，结论未执行、未实测。

## 一、Ed25519 密钥、签名与验证

### 1. Ed25519 长度常量与最大消息长度

原文件 `src/libsodium/include/sodium/crypto_sign_ed25519.h` L22-40：
```
#define crypto_sign_ed25519_BYTES 64U
SODIUM_EXPORT
size_t crypto_sign_ed25519_bytes(void);

#define crypto_sign_ed25519_SEEDBYTES 32U
SODIUM_EXPORT
size_t crypto_sign_ed25519_seedbytes(void);

#define crypto_sign_ed25519_PUBLICKEYBYTES 32U
SODIUM_EXPORT
size_t crypto_sign_ed25519_publickeybytes(void);

#define crypto_sign_ed25519_SECRETKEYBYTES (32U + 32U)
SODIUM_EXPORT
size_t crypto_sign_ed25519_secretkeybytes(void);

#define crypto_sign_ed25519_MESSAGEBYTES_MAX (SODIUM_SIZE_MAX - crypto_sign_ed25519_BYTES)
SODIUM_EXPORT
size_t crypto_sign_ed25519_messagebytes_max(void);
```

Ed25519 签名固定 64 字节，种子与公钥各 32 字节，私钥是 32 字节种子拼接 32 字节公钥共 64 字节；`MESSAGEBYTES_MAX` 为 `SODIUM_SIZE_MAX - 64`，因为组合签名接口把 64 字节签名放在消息之前。头文件还声明组合签名/打开、分离签名/验证、随机与种子密钥对、密钥转换及预哈希流式接口。

### 2. Ed25519 与 Curve25519 转换及 ed25519ph 接口

原文件 `src/libsodium/include/sodium/crypto_sign_ed25519.h` L78-118：
```
SODIUM_EXPORT
int crypto_sign_ed25519_pk_to_curve25519(unsigned char *curve25519_pk,
                                         const unsigned char *ed25519_pk)
            __attribute__ ((warn_unused_result)) __attribute__ ((nonnull));

SODIUM_EXPORT
int crypto_sign_ed25519_sk_to_curve25519(unsigned char *curve25519_sk,
                                         const unsigned char *ed25519_sk)
            __attribute__ ((nonnull));

SODIUM_EXPORT
int crypto_sign_ed25519_sk_to_seed(unsigned char *seed,
                                   const unsigned char *sk)
            __attribute__ ((nonnull));

SODIUM_EXPORT
int crypto_sign_ed25519_sk_to_pk(unsigned char *pk, const unsigned char *sk)
            __attribute__ ((nonnull));

SODIUM_EXPORT
int crypto_sign_ed25519ph_init(crypto_sign_ed25519ph_state *state)
            __attribute__ ((nonnull));

SODIUM_EXPORT
int crypto_sign_ed25519ph_update(crypto_sign_ed25519ph_state *state,
                                 const unsigned char *m,
                                 unsigned long long mlen)
            __attribute__ ((nonnull(1)));

SODIUM_EXPORT
int crypto_sign_ed25519ph_final_create(crypto_sign_ed25519ph_state *state,
                                       unsigned char *sig,
                                       unsigned long long *siglen_p,
                                       const unsigned char *sk)
            __attribute__ ((nonnull(1, 2, 4)));

SODIUM_EXPORT
int crypto_sign_ed25519ph_final_verify(crypto_sign_ed25519ph_state *state,
                                       const unsigned char *sig,
                                       const unsigned char *pk)
            __attribute__ ((warn_unused_result)) __attribute__ ((nonnull));
```

转换接口包括公钥转 Curve25519、私钥转 Curve25519、从 64 字节私钥提取 32 字节种子与 32 字节公钥；预哈希接口 `crypto_sign_ed25519ph_init/update/final_create/final_verify` 使用 SHA-512 状态保存中间结果。所有验证与打开函数都带 `warn_unused_result`，调用方必须检查返回码，不能只凭计算完成就认为签名有效。

### 3. 私钥拆分、公钥提取与 ed25519ph 预哈希流程

原文件 `src/libsodium/crypto_sign/ed25519/sign_ed25519.c` L44-96：
```
int
crypto_sign_ed25519_sk_to_seed(unsigned char *seed, const unsigned char *sk)
{
    memmove(seed, sk, crypto_sign_ed25519_SEEDBYTES);

    return 0;
}

int
crypto_sign_ed25519_sk_to_pk(unsigned char *pk, const unsigned char *sk)
{
    memmove(pk, sk + crypto_sign_ed25519_SEEDBYTES,
            crypto_sign_ed25519_PUBLICKEYBYTES);
    return 0;
}

int
crypto_sign_ed25519ph_init(crypto_sign_ed25519ph_state *state)
{
    crypto_hash_sha512_init(&state->hs);
    return 0;
}

int
crypto_sign_ed25519ph_update(crypto_sign_ed25519ph_state *state,
                             const unsigned char *m, unsigned long long mlen)
{
    return crypto_hash_sha512_update(&state->hs, m, mlen);
}

int
crypto_sign_ed25519ph_final_create(crypto_sign_ed25519ph_state *state,
                                   unsigned char               *sig,
                                   unsigned long long          *siglen_p,
                                   const unsigned char         *sk)
{
    unsigned char ph[crypto_hash_sha512_BYTES];

    crypto_hash_sha512_final(&state->hs, ph);

    return _crypto_sign_ed25519_detached(sig, siglen_p, ph, sizeof ph, sk, 1);
}

int
crypto_sign_ed25519ph_final_verify(crypto_sign_ed25519ph_state *state,
                                   const unsigned char         *sig,
                                   const unsigned char         *pk)
{
    unsigned char ph[crypto_hash_sha512_BYTES];

    crypto_hash_sha512_final(&state->hs, ph);

    return _crypto_sign_ed25519_verify_detached(sig, ph, sizeof ph, pk, 1);
```

`sk_to_seed()` 复制私钥前 32 字节，`sk_to_pk()` 复制后 32 字节公钥；ed25519ph 初始化 SHA-512 状态，更新阶段累积消息，最终签名时先完成摘要得到 64 字节 `ph`，再以 `prehashed = 1` 调用内部签名函数，验证阶段同样先取摘要并以 `prehashed = 1` 调用内部验证。预哈希因此把任意长消息压缩为固定 64 字节输入，但域分离前缀由底层处理。

### 4. Ed25519 种子密钥对的哈希、夹紧与打包

原文件 `src/libsodium/crypto_sign/ed25519/ref10/keypair.c` L12-30：
```
int
crypto_sign_ed25519_seed_keypair(unsigned char *pk, unsigned char *sk,
                                 const unsigned char *seed)
{
    ge25519_p3 A;

    crypto_hash_sha512(sk, seed, 32);
    sk[0] &= 248;
    sk[31] &= 127;
    sk[31] |= 64;

    ge25519_scalarmult_base(&A, sk);
    ge25519_p3_tobytes(pk, &A);

    memmove(sk, seed, 32);
    memmove(sk + 32, pk, 32);

    return 0;
}
```

`crypto_sign_ed25519_seed_keypair()` 把 32 字节种子哈希成 64 字节，把低 32 字节解释为标量并按 Ed25519 规范夹紧：最低字节清零低 3 位、最高字节清最高位并置倒数第二高位；随后用夹紧标量乘基点得到公钥点并序列化。最后把私钥覆盖为“原始种子 32 字节 + 公钥 32 字节”，因此私钥中保存的种子并未被夹紧，便于再次派生。

### 5. Ed25519 公钥/私钥转为 Curve25519

原文件 `src/libsodium/crypto_sign/ed25519/ref10/keypair.c` L45-84：
```
int
crypto_sign_ed25519_pk_to_curve25519(unsigned char *curve25519_pk,
                                     const unsigned char *ed25519_pk)
{
    ge25519_p3 A;
    fe25519    x;
    fe25519    one_minus_y;

    if (ge25519_has_small_order(ed25519_pk) != 0 ||
        ge25519_frombytes_negate_vartime(&A, ed25519_pk) != 0 ||
        ge25519_is_on_main_subgroup(&A) == 0) {
        return -1;
    }
    fe25519_1(one_minus_y);
    /* assumes A.Z=1 */
    fe25519_sub(one_minus_y, one_minus_y, A.Y);
    fe25519_1(x);
    fe25519_add(x, x, A.Y);
    fe25519_invert(one_minus_y, one_minus_y);
    fe25519_mul(x, x, one_minus_y);
    fe25519_tobytes(curve25519_pk, x);

    return 0;
}

int
crypto_sign_ed25519_sk_to_curve25519(unsigned char *curve25519_sk,
                                     const unsigned char *ed25519_sk)
{
    unsigned char h[crypto_hash_sha512_BYTES];

    crypto_hash_sha512(h, ed25519_sk, 32);
    h[0] &= 248;
    h[31] &= 127;
    h[31] |= 64;
    memcpy(curve25519_sk, h, crypto_scalarmult_curve25519_BYTES);
    sodium_memzero(h, sizeof h);

    return 0;
}
```

公钥转换先拒绝小阶点、无法解码或不在主子群的输入，再按爱德华点坐标计算 Montgomery 横坐标 `(1 + y) / (1 - y)` 并序列化。私钥转换对 Ed25519 私钥前 32 字节做 SHA-512，夹紧前 32 字节摘要并复制为 Curve25519 私钥，最后清零 64 字节摘要。两条转换都只在满足前置条件时成功，不能把任意字节串直接当有效公钥。

### 6. ed25519ph 域分离前缀与标量夹紧

原文件 `src/libsodium/crypto_sign/ed25519/ref10/sign.c` L11-33：
```
void
_crypto_sign_ed25519_ref10_hinit(crypto_hash_sha512_state *hs, int prehashed)
{
    static const unsigned char DOM2PREFIX[32 + 2] = {
        'S', 'i', 'g', 'E', 'd', '2', '5', '5', '1', '9', ' ',
        'n', 'o', ' ',
        'E', 'd', '2', '5', '5', '1', '9', ' ',
        'c', 'o', 'l', 'l', 'i', 's', 'i', 'o', 'n', 's', 1, 0
    };

    crypto_hash_sha512_init(hs);
    if (prehashed) {
        crypto_hash_sha512_update(hs, DOM2PREFIX, sizeof DOM2PREFIX);
    }
}

static inline void
_crypto_sign_ed25519_clamp(unsigned char k[32])
{
    k[0] &= 248;
    k[31] &= 127;
    k[31] |= 64;
}
```

`_crypto_sign_ed25519_ref10_hinit()` 初始化 SHA-512；只有 `prehashed` 为真时先吸收 34 字节 `DOM2PREFIX`，其中包含字符串 `SigEd25519 no Ed25519 collisions` 和尾字节 `1, 0`。普通 Ed25519 不吸收该前缀，因此预哈希签名与普通签名即使消息字节相同也不会产生同一哈希输入。旁边辅助函数对 32 字节标量执行与密钥对相同的夹紧操作。

### 7. Ed25519 确定性签名核心步骤

原文件 `src/libsodium/crypto_sign/ed25519/ref10/sign.c` L49-94：
```
int
_crypto_sign_ed25519_detached(unsigned char *sig, unsigned long long *siglen_p,
                              const unsigned char *m, unsigned long long mlen,
                              const unsigned char *sk, int prehashed)
{
    crypto_hash_sha512_state hs;
    unsigned char            az[64];
    unsigned char            nonce[64];
    unsigned char            hram[64];
    ge25519_p3               R;

    _crypto_sign_ed25519_ref10_hinit(&hs, prehashed);

    crypto_hash_sha512(az, sk, 32);
#ifdef ED25519_NONDETERMINISTIC
    _crypto_sign_ed25519_synthetic_r_hv(&hs, nonce /* tmp */, az);
#else
    crypto_hash_sha512_update(&hs, az + 32, 32);
#endif

    crypto_hash_sha512_update(&hs, m, mlen);
    crypto_hash_sha512_final(&hs, nonce);

    memmove(sig + 32, sk + 32, 32);

    sc25519_reduce(nonce);
    ge25519_scalarmult_base(&R, nonce);
    ge25519_p3_tobytes(sig, &R);

    _crypto_sign_ed25519_ref10_hinit(&hs, prehashed);
    crypto_hash_sha512_update(&hs, sig, 64);
    crypto_hash_sha512_update(&hs, m, mlen);
    crypto_hash_sha512_final(&hs, hram);

    sc25519_reduce(hram);
    _crypto_sign_ed25519_clamp(az);
    sc25519_muladd(sig + 32, hram, az, nonce);

    sodium_memzero(az, sizeof az);
    sodium_memzero(nonce, sizeof nonce);

    if (siglen_p != NULL) {
        *siglen_p = 64U;
    }
    return 0;
}
```

内部健壮签名先初始化哈希状态，对私钥前 32 字节种子做 SHA-512 得到 `az`，吸收 `az` 后 32 字节与消息得到 nonce 摘要，经 `sc25519_reduce()` 约减后作为标量乘基点得到点 `R` 并写入签名前 32 字节；随后重新初始化哈希，吸收 `R`、公钥与消息得到 `hram` 并约减，夹紧 `az` 后以 `hram * a + nonce` 计算 `S` 写入签名后 32 字节。函数最后清零 `az` 与 nonce。

### 8. 分离签名包装与组合签名失败清理

原文件 `src/libsodium/crypto_sign/ed25519/ref10/sign.c` L96-128：
```
int
crypto_sign_ed25519_detached(unsigned char *sig, unsigned long long *siglen_p,
                             const unsigned char *m, unsigned long long mlen,
                             const unsigned char *sk)
{
    return _crypto_sign_ed25519_detached(sig, siglen_p, m, mlen, sk, 0);
}

int
crypto_sign_ed25519(unsigned char *sm, unsigned long long *smlen_p,
                    const unsigned char *m, unsigned long long mlen,
                    const unsigned char *sk)
{
    unsigned long long siglen;

    memmove(sm + crypto_sign_ed25519_BYTES, m, mlen);
    /* LCOV_EXCL_START */
    if (crypto_sign_ed25519_detached(
            sm, &siglen, sm + crypto_sign_ed25519_BYTES, mlen, sk) != 0 ||
        siglen != crypto_sign_ed25519_BYTES) {
        if (smlen_p != NULL) {
            *smlen_p = 0;
        }
        memset(sm, 0, mlen + crypto_sign_ed25519_BYTES);
        return -1;
    }
    /* LCOV_EXCL_STOP */

    if (smlen_p != NULL) {
        *smlen_p = mlen + siglen;
    }
    return 0;
}
```

`crypto_sign_ed25519_detached()` 调用内部函数并传入 `prehashed = 0`；组合签名先把消息移到输出缓冲 `sm + 64` 处，再在起点写分离签名。若内部函数失败或签名长度不等于 64，组合接口把 `smlen_p` 置零、用零覆盖 `sm` 的 `mlen + 64` 字节并返回 -1；成功时写回总长度。组合模式下消息与签名共处一个缓冲区。

### 9. Ed25519 验证的规范性与小阶点检查

原文件 `src/libsodium/crypto_sign/ed25519/ref10/open.c` L14-57：
```
int
_crypto_sign_ed25519_verify_detached(const unsigned char *sig,
                                     const unsigned char *m,
                                     unsigned long long   mlen,
                                     const unsigned char *pk,
                                     int prehashed)
{
    crypto_hash_sha512_state hs;
    unsigned char            h[64];
    unsigned char            rcheck[32];
    ge25519_p3               A;
    ge25519_p2               R;

    ACQUIRE_FENCE;
#ifdef ED25519_COMPAT
    if (sig[63] & 224) {
        return -1;
    }
#else
    if (sc25519_is_canonical(sig + 32) == 0 ||
        ge25519_has_small_order(sig) != 0) {
        return -1;
    }
    if (ge25519_is_canonical(pk) == 0 ||
        ge25519_has_small_order(pk) != 0) {
        return -1;
    }
#endif
    if (ge25519_frombytes_negate_vartime(&A, pk) != 0) {
        return -1;
    }
    _crypto_sign_ed25519_ref10_hinit(&hs, prehashed);
    crypto_hash_sha512_update(&hs, sig, 32);
    crypto_hash_sha512_update(&hs, pk, 32);
    crypto_hash_sha512_update(&hs, m, mlen);
    crypto_hash_sha512_final(&hs, h);
    sc25519_reduce(h);

    ge25519_double_scalarmult_vartime(&R, h, &A, sig + 32);
    ge25519_tobytes(rcheck, &R);

    return crypto_verify_32(rcheck, sig) | (-(rcheck == sig)) |
           sodium_memcmp(sig, rcheck, 32);
}
```

验证入口先执行 `ACQUIRE_FENCE`。默认配置检查 `S` 是否为规范标量、`R` 与公钥是否为非小阶点，并拒绝非规范公钥编码；`ED25519_COMPAT` 路径只检查签名最高字节高三位。公钥在解码时取负，哈希 `R || pk || m` 并约减得到标量，执行双标量乘并序列化检查点，最后用 `crypto_verify_32()`、指针比较与 `sodium_memcmp()` 的组合结果返回 0 或非零。

### 10. 组合签名打开的失败清零与成功搬移

原文件 `src/libsodium/crypto_sign/ed25519/ref10/open.c` L68-97：
```
int
crypto_sign_ed25519_open(unsigned char *m, unsigned long long *mlen_p,
                         const unsigned char *sm, unsigned long long smlen,
                         const unsigned char *pk)
{
    unsigned long long mlen;

    if (smlen < 64 || smlen - 64 > crypto_sign_ed25519_MESSAGEBYTES_MAX) {
        goto badsig;
    }
    mlen = smlen - 64;
    if (crypto_sign_ed25519_verify_detached(sm, sm + 64, mlen, pk) != 0) {
        if (m != NULL) {
            memset(m, 0, mlen);
        }
        goto badsig;
    }
    if (mlen_p != NULL) {
        *mlen_p = mlen;
    }
    if (m != NULL) {
        memmove(m, sm + 64, mlen);
    }
    return 0;

badsig:
    if (mlen_p != NULL) {
        *mlen_p = 0;
    }
    return -1;
```

`crypto_sign_ed25519_open()` 要求输入至少 64 字节且扣除签名后的长度不超过消息上限；验证失败时若 `m` 非空，先把 `mlen` 字节全部清零，再跳到失败标签写 `mlen_p = 0` 并返回 -1。成功时先写回长度，再把位于 `sm + 64` 的消息搬移到 `m`。这种失败清零策略与 secretbox 打开失败不改写明文缓冲的行为不同，调用方需按原语分别处理。

## 二、Curve25519 标量乘与 X25519 边界

### 11. 标量乘结果不能直接当会话密钥

原文件 `src/libsodium/include/sodium/crypto_scalarmult.h` L29-40：
```
/*
 * NOTE: Do not use the result of this function directly for key exchange.
 *
 * Hash the result with the public keys in order to compute a shared
 * secret key: H(q || client_pk || server_pk)
 *
 * Or unless this is not an option, use the crypto_kx() API instead.
 */
SODIUM_EXPORT
int crypto_scalarmult(unsigned char *q, const unsigned char *n,
                      const unsigned char *p)
            __attribute__ ((warn_unused_result)) __attribute__ ((nonnull));
```

公开头用注释警告：不要把 `crypto_scalarmult()` 的输出直接用于密钥交换，应把结果与双方公钥一起哈希成会话密钥，形式为 `H(q || client_pk || server_pk)`；若不方便自行构造，可使用 `crypto_kx()`。这对应 X25519 原始共享点缺少上下文绑定与密钥确认的问题。归档未包含 `crypto_kx` 实现，但该警告本身是固定版本的重要调用契约。

### 12. 标量乘后的全零输出检查与基点路径

原文件 `src/libsodium/crypto_scalarmult/curve25519/scalarmult_curve25519.c` L14-35：
```
int
crypto_scalarmult_curve25519(unsigned char *q, const unsigned char *n,
                             const unsigned char *p)
{
    size_t                 i;
    volatile unsigned char d = 0;

    if (implementation->mult(q, n, p) != 0) {
        return -1; /* LCOV_EXCL_LINE */
    }
    for (i = 0; i < crypto_scalarmult_curve25519_BYTES; i++) {
        d |= q[i];
    }
    return -(1 & ((d - 1) >> 8));
}

int
crypto_scalarmult_curve25519_base(unsigned char *q, const unsigned char *n)
{
    return crypto_scalarmult_curve25519_ref10_implementation
        .mult_base(q, n);
}
```

通用标量乘先调用当前实现的 `mult()`，底层失败则返回 -1；随后逐字节累积输出，若结果全零则通过掩码返回 -1，防止低阶点导致共享秘密为零。`crypto_scalarmult_curve25519_base()` 固定调用 ref10 实现的基点乘法，不经过可替换的通用实现指针；这是因为 sandy2x 路径只替换任意点乘法，基点路径仍由 ref10 完成。

### 13. X25519 的七项小阶点黑名单

原文件 `src/libsodium/crypto_scalarmult/curve25519/ref10/x25519_ref10.c` L16-70：
```
static int
has_small_order(const unsigned char s[32])
{
    CRYPTO_ALIGN(16)
    static const unsigned char blocklist[][32] = {
        /* 0 (order 4) */
        { 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
          0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
          0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00 },
        /* 1 (order 1) */
        { 0x01, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
          0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
          0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00 },
        /* 325606250916557431795983626356110631294008115727848805560023387167927233504
           (order 8) */
        { 0xe0, 0xeb, 0x7a, 0x7c, 0x3b, 0x41, 0xb8, 0xae, 0x16, 0x56, 0xe3,
          0xfa, 0xf1, 0x9f, 0xc4, 0x6a, 0xda, 0x09, 0x8d, 0xeb, 0x9c, 0x32,
          0xb1, 0xfd, 0x86, 0x62, 0x05, 0x16, 0x5f, 0x49, 0xb8, 0x00 },
        /* 39382357235489614581723060781553021112529911719440698176882885853963445705823
           (order 8) */
        { 0x5f, 0x9c, 0x95, 0xbc, 0xa3, 0x50, 0x8c, 0x24, 0xb1, 0xd0, 0xb1,
          0x55, 0x9c, 0x83, 0xef, 0x5b, 0x04, 0x44, 0x5c, 0xc4, 0x58, 0x1c,
          0x8e, 0x86, 0xd8, 0x22, 0x4e, 0xdd, 0xd0, 0x9f, 0x11, 0x57 },
        /* p-1 (order 2) */
        { 0xec, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff,
          0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff,
          0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0x7f },
        /* p (=0, order 4) */
        { 0xed, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff,
          0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff,
          0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0x7f },
        /* p+1 (=1, order 1) */
        { 0xee, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff,
          0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff,
          0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0x7f }
    };
    unsigned char c[7] = { 0 };
    unsigned int  k;
    size_t        i, j;

    COMPILER_ASSERT(7 == sizeof blocklist / sizeof blocklist[0]);
    for (j = 0; j < 31; j++) {
        for (i = 0; i < sizeof blocklist / sizeof blocklist[0]; i++) {
            c[i] |= s[j] ^ blocklist[i][j];
        }
    }
    for (i = 0; i < sizeof blocklist / sizeof blocklist[0]; i++) {
        c[i] |= (s[j] & 0x7f) ^ blocklist[i][j];
    }
    k = 0;
    for (i = 0; i < sizeof blocklist / sizeof blocklist[0]; i++) {
        k |= (c[i] - 1);
    }
    return (int) ((k >> 8) & 1);
}
```

`has_small_order()` 内置 7 个 32 字节屏蔽值，包括全零、1、两个 8 阶点、p-1、p 与 p+1，并用 7 路累积异或逐字节比较，不做提前退出；最后一位单独掩掉符号位后比较，使带最高位变化的编码也归入同一判定。头注释说明提前拒绝小阶点是抵御 ref10 优化差异影响的手段。

### 14. X25519 Montgomery 阶梯与常量时间交换

原文件 `src/libsodium/crypto_scalarmult/curve25519/ref10/x25519_ref10.c` L72-145：
```
static int
crypto_scalarmult_curve25519_ref10(unsigned char *q,
                                   const unsigned char *n,
                                   const unsigned char *p)
{
    unsigned char  t[32];
    unsigned int   i;
    fe25519        x1;
    fe25519        x2;
    fe25519        z2;
    fe25519        x3;
    fe25519        z3;
    fe25519        tmp0;
    fe25519        tmp1;
    int            pos;
    fe25519_limb   mask;
    unsigned int   swap;
    unsigned int   b;

    if (has_small_order(p)) {
        return -1;
    }
    for (i = 0; i < 32; i++) {
        t[i] = n[i];
    }
    t[0] &= 248;
    t[31] &= 127;
    t[31] |= 64;
    fe25519_frombytes(x1, p);
    fe25519_1(x2);
    fe25519_0(z2);
    fe25519_copy(x3, x1);
    fe25519_1(z3);

    swap = 0;
    for (pos = 254; pos >= 0; --pos) {
        b = t[pos / 8] >> (pos & 7);
        b &= 1;
        swap ^= b;
        mask = fe25519_mask(swap);
        fe25519_cswap_masked(x2, x3, mask);
        fe25519_cswap_masked(z2, z3, mask);
        swap = b;
        fe25519_sub(tmp0, x3, z3);
        fe25519_sub(tmp1, x2, z2);
        fe25519_add(x2, x2, z2);
        fe25519_add(z2, x3, z3);
        fe25519_mul(z3, tmp0, x2);
        fe25519_mul(z2, z2, tmp1);
        fe25519_sq(tmp0, tmp1);
        fe25519_sq(tmp1, x2);
        fe25519_add(x3, z3, z2);
        fe25519_sub(z2, z3, z2);
        fe25519_mul(x2, tmp1, tmp0);
        fe25519_sub(tmp1, tmp1, tmp0);
        fe25519_sq(z2, z2);
        fe25519_mul32(z3, tmp1, 121666);
        fe25519_sq(x3, x3);
        fe25519_add(tmp0, tmp0, z3);
        fe25519_mul(z3, x1, z2);
        fe25519_mul(z2, tmp1, tmp0);
    }
    mask = fe25519_mask(swap);
    fe25519_cswap_masked(x2, x3, mask);
    fe25519_cswap_masked(z2, z3, mask);

    fe25519_invert(z2, z2);
    fe25519_mul(x2, x2, z2);
    fe25519_tobytes(q, x2);

    sodium_memzero(t, sizeof t);

    return 0;
}
```

ref10 标量乘先拒绝黑名单中的小阶公钥，复制并夹紧 32 字节标量，然后从位 254 向下迭代到 0：根据当前位与上一轮交换状态计算掩码，用 `fe25519_cswap_masked()` 条件交换 `x2/x3` 与 `z2/z3`，再执行一轮 Montgomery 阶梯的加减乘平方与乘 121666。循环结束后再按最终交换位交换并求逆，写出 32 字节结果并清零临时标量。

## 三、BLAKE2b 通用哈希与 SipHash 短哈希

### 15. BLAKE2b 状态布局与公开长度范围

原文件 `src/libsodium/include/sodium/crypto_generichash_blake2b.h` L25-67：
```
typedef struct CRYPTO_ALIGN(64) crypto_generichash_blake2b_state {
    unsigned char opaque[384];
} crypto_generichash_blake2b_state;

#ifdef __IBMC__
# pragma pack(pop)
#elif defined(__SUNPRO_C) || defined(__SUNPRO_CC)
# pragma pack()
#else
# pragma pack(pop)
#endif

#define crypto_generichash_blake2b_BYTES_MIN     16U
SODIUM_EXPORT
size_t crypto_generichash_blake2b_bytes_min(void);

#define crypto_generichash_blake2b_BYTES_MAX     64U
SODIUM_EXPORT
size_t crypto_generichash_blake2b_bytes_max(void);

#define crypto_generichash_blake2b_BYTES         32U
SODIUM_EXPORT
size_t crypto_generichash_blake2b_bytes(void);

#define crypto_generichash_blake2b_KEYBYTES_MIN  16U
SODIUM_EXPORT
size_t crypto_generichash_blake2b_keybytes_min(void);

#define crypto_generichash_blake2b_KEYBYTES_MAX  64U
SODIUM_EXPORT
size_t crypto_generichash_blake2b_keybytes_max(void);

#define crypto_generichash_blake2b_KEYBYTES      32U
SODIUM_EXPORT
size_t crypto_generichash_blake2b_keybytes(void);

#define crypto_generichash_blake2b_SALTBYTES     16U
SODIUM_EXPORT
size_t crypto_generichash_blake2b_saltbytes(void);

#define crypto_generichash_blake2b_PERSONALBYTES 16U
SODIUM_EXPORT
size_t crypto_generichash_blake2b_personalbytes(void);
```

`crypto_generichash_blake2b_state` 用 384 字节不透明数组保存状态并要求 64 字节对齐，跨编译器用 pack 指令保证布局；公开常量声明默认摘要 32 字节、最小 16、最大 64，密钥默认 32、最小 16、最大 64，盐与个人化字段各 16 字节。状态大小和对齐要求是语言绑定必须遵守的 ABI 约束，不能改用 `sizeof` 猜测对齐。

### 16. 通用哈希别名与 64 字节对齐提示

原文件 `src/libsodium/include/sodium/crypto_generichash.h` L16-48：
```
#define crypto_generichash_BYTES_MIN crypto_generichash_blake2b_BYTES_MIN
SODIUM_EXPORT
size_t  crypto_generichash_bytes_min(void);

#define crypto_generichash_BYTES_MAX crypto_generichash_blake2b_BYTES_MAX
SODIUM_EXPORT
size_t  crypto_generichash_bytes_max(void);

#define crypto_generichash_BYTES crypto_generichash_blake2b_BYTES
SODIUM_EXPORT
size_t  crypto_generichash_bytes(void);

#define crypto_generichash_KEYBYTES_MIN crypto_generichash_blake2b_KEYBYTES_MIN
SODIUM_EXPORT
size_t  crypto_generichash_keybytes_min(void);

#define crypto_generichash_KEYBYTES_MAX crypto_generichash_blake2b_KEYBYTES_MAX
SODIUM_EXPORT
size_t  crypto_generichash_keybytes_max(void);

#define crypto_generichash_KEYBYTES crypto_generichash_blake2b_KEYBYTES
SODIUM_EXPORT
size_t  crypto_generichash_keybytes(void);

#define crypto_generichash_PRIMITIVE "blake2b"
SODIUM_EXPORT
const char *crypto_generichash_primitive(void);

/*
 * Important when writing bindings for other programming languages:
 * the state address should be 64-bytes aligned.
 */
typedef crypto_generichash_blake2b_state crypto_generichash_state;
```

通用哈希头把 BLAKE2b 的摘要与密钥长度常量全部映射为 `crypto_generichash_*` 名称，声明原语名为 `blake2b`，并把 `crypto_generichash_state` 定义为 BLAKE2b 状态别名；注释特别提醒其他语言绑定状态地址应按 64 字节对齐。该层提供一次性、流式与密钥生成接口，承载库中默认的通用哈希角色。

### 17. 一次性 BLAKE2b 的参数校验

原文件 `src/libsodium/crypto_generichash/blake2b/ref/generichash_blake2b.c` L12-26：
```
int
crypto_generichash_blake2b(unsigned char *out, size_t outlen,
                           const unsigned char *in, unsigned long long inlen,
                           const unsigned char *key, size_t keylen)
{
    if (outlen <= 0U || outlen > BLAKE2B_OUTBYTES ||
        keylen > BLAKE2B_KEYBYTES || inlen > UINT64_MAX) {
        return -1;
    }
    assert(outlen <= UINT8_MAX);
    assert(keylen <= UINT8_MAX);

    return blake2b((uint8_t *) out, in, key, (uint8_t) outlen, (uint64_t) inlen,
                   (uint8_t) keylen);
}
```

`crypto_generichash_blake2b()` 只拒绝 `outlen` 为零或超过 64、`keylen` 超过 64 以及 `inlen` 超过 64 位上限，随后断言两长度不超过 255 并调用 `blake2b()`。注意公开头声明密钥最小 16 字节，但这里没有强制下界，只有“密钥为空或长度为 0”才走无密钥路径；调用方应自行遵守公开最小值，不能依赖实现补做检查。

### 18. 流式初始化的密钥分支

原文件 `src/libsodium/crypto_generichash/blake2b/ref/generichash_blake2b.c` L46-67：
```
int
crypto_generichash_blake2b_init(crypto_generichash_blake2b_state *state,
                                const unsigned char *key, const size_t keylen,
                                const size_t outlen)
{
    if (outlen <= 0U || outlen > BLAKE2B_OUTBYTES ||
        keylen > BLAKE2B_KEYBYTES) {
        return -1;
    }
    assert(outlen <= UINT8_MAX);
    assert(keylen <= UINT8_MAX);
    COMPILER_ASSERT(sizeof(blake2b_state) <= sizeof *state);
    if (key == NULL || keylen <= 0U) {
        if (blake2b_init((blake2b_state *) (void *) state, (uint8_t) outlen) != 0) {
            return -1; /* LCOV_EXCL_LINE */
        }
    } else if (blake2b_init_key((blake2b_state *) (void *) state, (uint8_t) outlen, key,
                                (uint8_t) keylen) != 0) {
        return -1; /* LCOV_EXCL_LINE */
    }
    return 0;
}
```

`crypto_generichash_blake2b_init()` 同样只拒绝 `outlen` 不在 1 至 64 以及 `keylen > 64`，并断言两者能用 8 位保存，再以编译期断言确认内部 `blake2b_state` 不超过公开状态容器。当 `key == NULL` 或 `keylen <= 0` 时调用无密钥初始化，否则调用带密钥初始化。它没有单独校验 `keylen` 小于公开最小值 16 的情况。

### 19. 带密钥初始化的 128 字节零块

原文件 `src/libsodium/crypto_generichash/blake2b/ref/blake2b-ref.c` L178-213：
```
int
blake2b_init_key(blake2b_state *S, const uint8_t outlen, const void *key,
                 const uint8_t keylen)
{
    blake2b_param P[1];

    if ((!outlen) || (outlen > BLAKE2B_OUTBYTES)) {
        sodium_misuse(); /* LCOV_EXCL_LINE */
    }
    if (!key || !keylen || keylen > BLAKE2B_KEYBYTES) {
        sodium_misuse(); /* LCOV_EXCL_LINE */
    }
    P->digest_length = outlen;
    P->key_length    = keylen;
    P->fanout        = 1;
    P->depth         = 1;
    STORE32_LE(P->leaf_length, 0);
    STORE64_LE(P->node_offset, 0);
    P->node_depth   = 0;
    P->inner_length = 0;
    memset(P->reserved, 0, sizeof(P->reserved));
    memset(P->salt, 0, sizeof(P->salt));
    memset(P->personal, 0, sizeof(P->personal));

    if (blake2b_init_param(S, P) < 0) {
        sodium_misuse(); /* LCOV_EXCL_LINE */
    }
    {
        uint8_t block[BLAKE2B_BLOCKBYTES];
        memset(block, 0, BLAKE2B_BLOCKBYTES);
        memcpy(block, key, keylen); /* key and keylen cannot be 0 */
        blake2b_update(S, block, BLAKE2B_BLOCKBYTES);
        sodium_memzero(block, BLAKE2B_BLOCKBYTES); /* Burn the key from stack */
    }
    return 0;
}
```

`blake2b_init_key()` 校验输出与密钥长度后填写参数块，并把密钥长度写入参数块；初始化完成后，在栈上创建 128 字节全零块，把密钥复制到块首，调用 `blake2b_update()` 吸收整块，再用 `sodium_memzero()` 擦除临时块。这符合 BLAKE2b 规范：带密钥哈希先处理一个由密钥填充到块长的首块。

### 20. 最终化、重复调用拒绝与状态清零

原文件 `src/libsodium/crypto_generichash/blake2b/ref/blake2b-ref.c` L291-331：
```
int
blake2b_final(blake2b_state *S, uint8_t *out, uint8_t outlen)
{
    unsigned char buffer[BLAKE2B_OUTBYTES];

    if (!outlen || outlen > BLAKE2B_OUTBYTES) {
        sodium_misuse(); /* LCOV_EXCL_LINE */
    }
    if (blake2b_is_lastblock(S)) {
        return -1;
    }
    if (S->buflen > BLAKE2B_BLOCKBYTES) {
        blake2b_increment_counter(S, BLAKE2B_BLOCKBYTES);
        blake2b_compress(S, S->buf);
        S->buflen -= BLAKE2B_BLOCKBYTES;
        assert(S->buflen <= BLAKE2B_BLOCKBYTES);
        memcpy(S->buf, S->buf + BLAKE2B_BLOCKBYTES, S->buflen);
    }

    blake2b_increment_counter(S, S->buflen);
    blake2b_set_lastblock(S);
    memset(S->buf + S->buflen, 0,
           2 * BLAKE2B_BLOCKBYTES - S->buflen); /* Padding */
    blake2b_compress(S, S->buf);

    COMPILER_ASSERT(sizeof buffer == 64U);
    STORE64_LE(buffer + 8 * 0, S->h[0]);
    STORE64_LE(buffer + 8 * 1, S->h[1]);
    STORE64_LE(buffer + 8 * 2, S->h[2]);
    STORE64_LE(buffer + 8 * 3, S->h[3]);
    STORE64_LE(buffer + 8 * 4, S->h[4]);
    STORE64_LE(buffer + 8 * 5, S->h[5]);
    STORE64_LE(buffer + 8 * 6, S->h[6]);
    STORE64_LE(buffer + 8 * 7, S->h[7]);
    memcpy(out, buffer, outlen); /* outlen <= BLAKE2B_OUTBYTES (64) */

    sodium_memzero(S->h, sizeof S->h);
    sodium_memzero(S->buf, sizeof S->buf);

    return 0;
}
```

`blake2b_final()` 拒绝零长度或超过 64 的输出长度，并用 `blake2b_is_lastblock()` 拒绝重复最终化；随后把剩余缓冲压缩到最后一个块，填充零、设置最后块标志并压缩，按小端写出 8 个 64 位链值，再复制所需前缀到输出。函数最后清零内部链值与缓冲，使状态不可被再次利用，也减少摘要材料残留。

### 21. 一次性 BLAKE2b 的误用策略

原文件 `src/libsodium/crypto_generichash/blake2b/ref/blake2b-ref.c` L334-369：
```
int
blake2b(uint8_t *out, const void *in, const void *key, const uint8_t outlen,
        const uint64_t inlen, uint8_t keylen)
{
    CRYPTO_ALIGN(64) blake2b_state S[1];

    /* Verify parameters */
    if (NULL == in && inlen > 0) {
        sodium_misuse(); /* LCOV_EXCL_LINE */
    }
    if (NULL == out) {
        sodium_misuse(); /* LCOV_EXCL_LINE */
    }
    if (!outlen || outlen > BLAKE2B_OUTBYTES) {
        sodium_misuse(); /* LCOV_EXCL_LINE */
    }
    if (NULL == key && keylen > 0) {
        sodium_misuse(); /* LCOV_EXCL_LINE */
    }
    if (keylen > BLAKE2B_KEYBYTES) {
        sodium_misuse(); /* LCOV_EXCL_LINE */
    }
    if (keylen > 0) {
        if (blake2b_init_key(S, outlen, key, keylen) < 0) {
            sodium_misuse(); /* LCOV_EXCL_LINE */
        }
    } else {
        if (blake2b_init(S, outlen) < 0) {
            sodium_misuse(); /* LCOV_EXCL_LINE */
        }
    }

    blake2b_update(S, (const uint8_t *) in, inlen);
    blake2b_final(S, out, outlen);
    return 0;
}
```

`blake2b()` 在输入为空但长度非零、输出为空、输出长度越界、密钥为空但长度非零或密钥过长时直接 `sodium_misuse()`，随后按是否有密钥调用初始化、更新并最终化。与上层包装返回 -1 的某些路径不同，这里的参数违规进入不可返回的误用回调，说明同一个公开原语在不同入口层级可能有不同错误处理方式。

### 22. BLAKE2b 压缩函数的 CPU 选择

原文件 `src/libsodium/crypto_generichash/blake2b/ref/blake2b-ref.c` L410-438：
```
int
blake2b_pick_best_implementation(void)
{
/* LCOV_EXCL_START */
#if defined(HAVE_AVX2INTRIN_H) && defined(HAVE_TMMINTRIN_H) && \
    defined(HAVE_SMMINTRIN_H)
    if (sodium_runtime_has_avx2()) {
        blake2b_compress = blake2b_compress_avx2;
        return 0;
    }
#endif
#if defined(HAVE_EMMINTRIN_H) && defined(HAVE_TMMINTRIN_H) && \
    defined(HAVE_SMMINTRIN_H)
    if (sodium_runtime_has_sse41()) {
        blake2b_compress = blake2b_compress_sse41;
        return 0;
    }
#endif
#if defined(HAVE_EMMINTRIN_H) && defined(HAVE_TMMINTRIN_H)
    if (sodium_runtime_has_ssse3()) {
        blake2b_compress = blake2b_compress_ssse3;
        return 0;
    }
#endif
    blake2b_compress = blake2b_compress_ref;

    return 0;
    /* LCOV_EXCL_STOP */
}
```

`blake2b_pick_best_implementation()` 在编译启用且运行期支持时按 AVX2、SSE4.1、SSSE3 的顺序把全局压缩函数指针切换到对应 SIMD 实现，否则使用 ref 压缩函数。选择在 `sodium_init()` 期间完成，之后一次性与流式哈希共享同一个压缩入口；归档只包含 ref 压缩实现，SIMD 压缩后端未复制。

### 23. SipHash-2-4 与 128 位扩展的常量

原文件 `src/libsodium/include/sodium/crypto_shorthash_siphash24.h` L16-43：
```
#define crypto_shorthash_siphash24_BYTES 8U
SODIUM_EXPORT
size_t crypto_shorthash_siphash24_bytes(void);

#define crypto_shorthash_siphash24_KEYBYTES 16U
SODIUM_EXPORT
size_t crypto_shorthash_siphash24_keybytes(void);

SODIUM_EXPORT
int crypto_shorthash_siphash24(unsigned char *out, const unsigned char *in,
                               unsigned long long inlen, const unsigned char *k)
            __attribute__ ((nonnull(1, 4)));

#ifndef SODIUM_LIBRARY_MINIMAL
/* -- 128-bit output -- */

#define crypto_shorthash_siphashx24_BYTES 16U
SODIUM_EXPORT
size_t crypto_shorthash_siphashx24_bytes(void);

#define crypto_shorthash_siphashx24_KEYBYTES 16U
SODIUM_EXPORT
size_t crypto_shorthash_siphashx24_keybytes(void);

SODIUM_EXPORT
int crypto_shorthash_siphashx24(unsigned char *out, const unsigned char *in,
                                unsigned long long inlen, const unsigned char *k)
            __attribute__ ((nonnull(1, 4)));
```

公开头定义 SipHash-2-4 输出 8 字节、密钥 16 字节；在非最小构建下另有 `siphashx24` 输出 16 字节、密钥同样 16 字节。短哈希用于哈希表键或短消息防碰撞，不提供像通用哈希那样的抗碰撞安全强度，也不适合当 MAC 或 KDF 替代品。

### 24. SipHash-2-4 参考实现的核心循环

原文件 `src/libsodium/crypto_shorthash/siphash24/ref/shorthash_siphash24_ref.c` L5-71：
```
int
crypto_shorthash_siphash24(unsigned char *out, const unsigned char *in,
                           unsigned long long inlen, const unsigned char *k)
{
    /* "somepseudorandomlygeneratedbytes" */
    uint64_t       v0 = 0x736f6d6570736575ULL;
    uint64_t       v1 = 0x646f72616e646f6dULL;
    uint64_t       v2 = 0x6c7967656e657261ULL;
    uint64_t       v3 = 0x7465646279746573ULL;
    uint64_t       b;
    uint64_t       k0 = LOAD64_LE(k);
    uint64_t       k1 = LOAD64_LE(k + 8);
    uint64_t       m;
    const uint8_t *end  = inlen ? in + inlen - (inlen % sizeof(uint64_t)) : in;
    const int      left = inlen & 7;

    b = ((uint64_t) inlen) << 56;
    v3 ^= k1;
    v2 ^= k0;
    v1 ^= k1;
    v0 ^= k0;
    for (; in != end; in += 8) {
        m = LOAD64_LE(in);
        v3 ^= m;
        SIPROUND;
        SIPROUND;
        v0 ^= m;
    }
    switch (left) {
    case 7:
        b |= ((uint64_t) in[6]) << 48;
        /* FALLTHRU */
    case 6:
        b |= ((uint64_t) in[5]) << 40;
        /* FALLTHRU */
    case 5:
        b |= ((uint64_t) in[4]) << 32;
        /* FALLTHRU */
    case 4:
        b |= ((uint64_t) in[3]) << 24;
        /* FALLTHRU */
    case 3:
        b |= ((uint64_t) in[2]) << 16;
        /* FALLTHRU */
    case 2:
        b |= ((uint64_t) in[1]) << 8;
        /* FALLTHRU */
    case 1:
        b |= ((uint64_t) in[0]);
        break;
    case 0:
        break;
    }
    v3 ^= b;
    SIPROUND;
    SIPROUND;
    v0 ^= b;
    v2 ^= 0xff;
    SIPROUND;
    SIPROUND;
    SIPROUND;
    SIPROUND;
    b = v0 ^ v1 ^ v2 ^ v3;
    STORE64_LE(out, b);

    return 0;
}
```

实现把小端密钥拆成 `k0/k1` 初始化四个 64 位状态字，把消息长度左移 56 位放入尾块 `b`；每 8 字节消息块异或进 `v3`，做两轮 `SIPROUND` 后异或进 `v0`，尾块按剩余字节数逐字节填入后同样两轮。最后 `v2` 异或 `0xff` 再做四轮并输出四字异或的小端结果。短输入与长输入都经过相同轮函数，长度域在尾块中编码。

## 四、BLAKE2b KDF 的上下文与子密钥编号

### 25. KDF 子密钥长度、上下文与密钥常量

原文件 `src/libsodium/include/sodium/crypto_kdf_blake2b.h` L17-38：
```
#define crypto_kdf_blake2b_BYTES_MIN 16
SODIUM_EXPORT
size_t crypto_kdf_blake2b_bytes_min(void);

#define crypto_kdf_blake2b_BYTES_MAX 64
SODIUM_EXPORT
size_t crypto_kdf_blake2b_bytes_max(void);

#define crypto_kdf_blake2b_CONTEXTBYTES 8
SODIUM_EXPORT
size_t crypto_kdf_blake2b_contextbytes(void);

#define crypto_kdf_blake2b_KEYBYTES 32
SODIUM_EXPORT
size_t crypto_kdf_blake2b_keybytes(void);

SODIUM_EXPORT
int crypto_kdf_blake2b_derive_from_key(unsigned char *subkey, size_t subkey_len,
                                       uint64_t subkey_id,
                                       const char ctx[crypto_kdf_blake2b_CONTEXTBYTES],
                                       const unsigned char key[crypto_kdf_blake2b_KEYBYTES])
            __attribute__ ((nonnull));
```

`crypto_kdf_blake2b` 规定子密钥长度范围 16 至 64 字节，上下文标识固定 8 字节，主密钥 32 字节，并声明 `derive_from_key()` 接受 64 位子密钥编号。把上下文与编号同时作为参数，使得同一主密钥可以按用途、角色或会话派生互不相同的子密钥。

### 26. KDF 用盐与个人化字段绑定编号和上下文

原文件 `src/libsodium/crypto_kdf/blake2b/kdf_blake2b.c` L31-52：
```
int crypto_kdf_blake2b_derive_from_key(unsigned char *subkey, size_t subkey_len,
                                       uint64_t subkey_id,
                                       const char ctx[crypto_kdf_blake2b_CONTEXTBYTES],
                                       const unsigned char key[crypto_kdf_blake2b_KEYBYTES])
{
    unsigned char ctx_padded[crypto_generichash_blake2b_PERSONALBYTES];
    unsigned char salt[crypto_generichash_blake2b_SALTBYTES];

    memcpy(ctx_padded, ctx, crypto_kdf_blake2b_CONTEXTBYTES);
    memset(ctx_padded + crypto_kdf_blake2b_CONTEXTBYTES, 0, sizeof ctx_padded - crypto_kdf_blake2b_CONTEXTBYTES);
    STORE64_LE(salt, subkey_id);
    memset(salt + 8, 0, (sizeof salt) - 8);
    if (subkey_len < crypto_kdf_blake2b_BYTES_MIN ||
        subkey_len > crypto_kdf_blake2b_BYTES_MAX) {
        errno = EINVAL;
        return -1;
    }
    return crypto_generichash_blake2b_salt_personal(subkey, subkey_len,
                                                    NULL, 0,
                                                    key, crypto_kdf_blake2b_KEYBYTES,
                                                    salt, ctx_padded);
}
```

`crypto_kdf_blake2b_derive_from_key()` 把 8 字节上下文复制到 16 字节个人化字段并补零，把小端编码的 64 位 `subkey_id` 写入 16 字节盐并补零；子密钥长度不在 16 至 64 时置 `errno = EINVAL` 并返回 -1。最后调用 BLAKE2b 的 `salt_personal` 接口，消息为空、主密钥 32 字节、盐对应编号、个人化字段对应上下文。
