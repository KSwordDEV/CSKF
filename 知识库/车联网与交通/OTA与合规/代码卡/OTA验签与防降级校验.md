# 车端 OTA 验签与防降级校验（R-DEEP-088）

语言/运行时：C11（OpenSSL 3.5.0 `libcrypto`） ｜ 平台与架构：Linux x86_64 / ARM64（车端隔离测试环境） ｜ 依赖与版本：OpenSSL 3.5.0（`CMS_verify`、`EVP_Digest`、`EVP_PKEY_is_a`）、POSIX `fsync`/`rename` ｜ 前提与权限：仅对自有隔离台架与一次性自签 CA 操作；可读 `<OTA_MANIFEST>`、`<CMS_SIG>`、`<IMAGE_FILE>`、`<CA_BUNDLE>`，可写 `<STAGING_IMAGE>` 与 `<STATE_FILE>`；版本号与防降级计数器下限由只读启动槽/安全计数器提供 ｜ 动作：以 CMS/ECDSA 分离签名校验清单、校验镜像 SHA-256、检查版本与防降级计数器单调性、先落盘暂存镜像再原子提交状态文件 ｜ 占位符：`<OTA_MANIFEST>`、`<CMS_SIG>`、`<IMAGE_FILE>`、`<CA_BUNDLE>`、`<STATE_FILE>`、`<STAGING_IMAGE>`、`<TRUSTED_VERSION>`、`<TRUSTED_COUNTER>` ｜ 证据状态：文档核对

本卡把 [Uptane 2.1.0 机制](../../../网络流量/IoT与OT安全/OTA与更新信任/Uptane与TUF分发元数据.md) 与 [车端 Uptane 机制](../Uptane与车端OTA/机制与源码拆解.md) 中的 `release counter`、双仓库一致性与安全时间之外的「单包验签 + 防降级 + 中断恢复」落到一段可审计的 C 程序：清单以 CMS 分离签名绑定（签名者须为由 `<CA_BUNDLE>` 签发且密钥长度 ≥256 位的 ECDSA 公钥），镜像以 SHA-256 与清单绑定，版本和计数器同时受只读下限与状态文件约束，暂存镜像落盘并 `fsync` 后才原子替换状态文件，以确保掉电后不会把未完整写入的镜像标记为已安装。`CMS_verify()` 的语义依据 [openssl-3.5.0/crypto/cms/cms_smime.c](上游原文/openssl-3.5.0/crypto/cms/cms_smime.c) 第 307–381 行：分离签名须提供 `dcont`，未设置 `CMS_NO_SIGNER_CERT_VERIFY` 时校验证书链，无签名者报 `CMS_R_NO_SIGNERS`、签名者证书缺失报 `CMS_R_SIGNER_CERTIFICATE_NOT_FOUND`。本卡未编译、未运行、未生成密钥或签名，所有输出为可迁移表述。

### ota_verify.c 第 1/3 段：常量、文件读取与清单解析

解析以下按职责切分的三段代码，按序拼合为一个 `ota_verify.c`。本段定义清单结构、带上限的文件读取与三字段文本清单解析；清单采用 `version=<uint64>`、`security_counter=<uint64>`、`image_sha256=<64 位十六进制>` 三行格式，字段名与键名由本卡自定，实际车端须与发布端约定并核对。

```c
/* ota_verify.c 第 1/3 段：头、常量与清单解析。输入为文本清单，输出为结构体。 */
#include <openssl/cms.h>
#include <openssl/err.h>
#include <openssl/evp.h>
#include <openssl/x509.h>
#include <errno.h>
#include <fcntl.h>
#include <inttypes.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#define OTA_MANIFEST_MAX (64 * 1024)   /* 清单上限，防内存耗尽 */
#define OTA_SIG_MAX (256 * 1024)       /* CMS 签名上限，防内存耗尽 */
#define OTA_SHA256_HEX_LEN 64          /* SHA-256 十六进制长度 */
#define OTA_COPY_CHUNK (64 * 1024)     /* 镜像流式拷贝块大小 */

typedef struct {
    uint64_t version;                  /* 镜像版本号，须不低于可信下限 */
    uint64_t counter;                  /* 防降级计数器，须严格递增 */
    uint8_t image_sha256[32];          /* 镜像二进制 SHA-256 摘要 */
} ota_manifest_t;

/* 读取整个文件到调用方提供的缓冲区；cap 为最大字节数，buf 须至少 cap+1 字节。 */
static int read_entire_file(const char *path, size_t cap, uint8_t *buf, size_t *len) {
    FILE *fp = fopen(path, "rb");      /* 以二进制打开，避免文本模式改写换行 */
    if (fp == NULL) {
        fprintf(stderr, "OTA_ERR open=%s errno=%d\n", path, errno);
        return -1;
    }
    size_t n = fread(buf, 1, cap, fp); /* 最多读 cap 字节，留 1 字节写 NUL */
    if (ferror(fp)) {
        fprintf(stderr, "OTA_ERR read=%s errno=%d\n", path, errno);
        fclose(fp);
        return -1;
    }
    if (n == cap) {                    /* 读满上限即视为超限，防止截断后继续解析 */
        fprintf(stderr, "OTA_ERR oversize=%s\n", path);
        fclose(fp);
        return -1;
    }
    fclose(fp);
    buf[n] = '\0';                     /* 保证后续 strtok 看到合法 C 字符串 */
    *len = n;
    return 0;
}

/* 把 64 个十六进制字符解析为 32 字节摘要；任一字符非法即失败。 */
static int hex_to_bytes(const char *hex, uint8_t out[32]) {
    if (strlen(hex) != OTA_SHA256_HEX_LEN) {
        return -1;                     /* 长度不符直接拒绝，不做补齐 */
    }
    for (size_t i = 0; i < 32; i++) {
        char c[3] = {hex[2 * i], hex[2 * i + 1], '\0'};
        char *end = NULL;
        unsigned long v = strtoul(c, &end, 16);
        if (end != c + 2 || *end != '\0') {
            return -1;                 /* 非十六进制字符 */
        }
        out[i] = (uint8_t)v;
    }
    return 0;
}

/* 解析清单三字段；返回 0 表示三字段齐全且数值合法。 */
static int parse_manifest(const uint8_t *buf, ota_manifest_t *m) {
    char *copy = strdup((const char *)buf); /* strtok 会原地修改，先复制 */
    if (copy == NULL) {
        return -1;
    }
    int seen_version = 0, seen_counter = 0, seen_hash = 0;
    char *line = strtok(copy, "\r\n");      /* 同时兼容 LF 与 CRLF 清单 */
    while (line != NULL) {
        char *eq = strchr(line, '=');
        if (eq != NULL) {
            *eq = '\0';
            const char *key = line, *val = eq + 1;
            if (strcmp(key, "version") == 0) {
                errno = 0;
                char *end = NULL;
                m->version = strtoull(val, &end, 10);
                if (errno != 0 || end == val || *end != '\0') goto fail;
                seen_version = 1;          /* 版本必须是纯十进制无符号整数 */
            } else if (strcmp(key, "security_counter") == 0) {
                errno = 0;
                char *end = NULL;
                m->counter = strtoull(val, &end, 10);
                if (errno != 0 || end == val || *end != '\0') goto fail;
                seen_counter = 1;          /* 计数器必须是纯十进制无符号整数 */
            } else if (strcmp(key, "image_sha256") == 0) {
                if (hex_to_bytes(val, m->image_sha256) != 0) goto fail;
                seen_hash = 1;             /* 摘要必须为 64 位十六进制 */
            }
        }
        line = strtok(NULL, "\r\n");
    }
    free(copy);
    return (seen_version && seen_counter && seen_hash) ? 0 : -1;
fail:
    free(copy);
    return -1;
}
```

  条件：仅处理自建隔离台架生成的一次性文本清单，清单上限 64 KiB；字段键名须与发布端约定一致。
  检测/噪声：解析失败打印 `OTA_ERR oversize=` 或直接返回非 0；清单格式错误也可能是版本升级引入新字段，须与发布单核对，不单凭失败判攻击。

### ota_verify.c 第 2/3 段：CMS/ECDSA 分离签名验签

本段用 `<CA_BUNDLE>` 建立信任库，对 `<CMS_SIG>` 调用 `CMS_verify()` 验证 `<OTA_MANIFEST>` 原始字节，并额外要求每个签名者证书使用 ≥256 位 EC 公钥；`CMS_BINARY` 保证按原字节计算摘要而不做文本规范化。

```c
/* ota_verify.c 第 2/3 段：CMS/ECDSA 验签。输入为签名 DER、清单字节与 CA 文件。 */
static int verify_cms_ecdsa(const uint8_t *sig, size_t sig_len,
                            const uint8_t *manifest, size_t manifest_len,
                            const char *ca_bundle) {
    const unsigned char *p = sig;      /* d2i 会推进指针，故用副本保存起点 */
    CMS_ContentInfo *cms = d2i_CMS_ContentInfo(NULL, &p, (long)sig_len);
    if (cms == NULL) {
        fprintf(stderr, "OTA_ERR cms_parse\n");
        return -1;                     /* DER 结构非法 */
    }
    X509_STORE *store = X509_STORE_new();
    if (store == NULL || X509_STORE_load_locations(store, ca_bundle, NULL) != 1) {
        fprintf(stderr, "OTA_ERR ca_load=%s\n", ca_bundle);
        CMS_ContentInfo_free(cms);
        X509_STORE_free(store);        /* store 可能为 NULL，free 允许 NULL */
        return -1;
    }
    BIO *dcont = BIO_new_mem_buf(manifest, (int)manifest_len);
    if (dcont == NULL) {
        fprintf(stderr, "OTA_ERR bio_alloc\n");
        CMS_ContentInfo_free(cms);
        X509_STORE_free(store);
        return -1;
    }
    /* 分离签名必须传 dcont；不设置 CMS_NO_SIGNER_CERT_VERIFY 以强制验证书链。 */
    int ok = CMS_verify(cms, NULL, store, dcont, NULL, CMS_BINARY);
    BIO_free(dcont);
    if (ok != 1) {
        unsigned long e = ERR_get_error();
        char errbuf[256] = {0};
        ERR_error_string_n(e, errbuf, sizeof(errbuf));
        fprintf(stderr, "OTA_ERR cms_verify=%s\n", errbuf);
        CMS_ContentInfo_free(cms);
        X509_STORE_free(store);
        return -1;                     /* 签名、证书链或内容摘要任一失败即中止 */
    }
    STACK_OF(CMS_SignerInfo) *sinfos = CMS_get0_SignerInfos(cms);
    int n = sinfos == NULL ? 0 : sk_CMS_SignerInfo_num(sinfos);
    if (n <= 0) {
        fprintf(stderr, "OTA_ERR no_signers\n");
        CMS_ContentInfo_free(cms);
        X509_STORE_free(store);
        return -1;                     /* 理论由 CMS_verify 覆盖，此处显式防御 */
    }
    for (int i = 0; i < n; i++) {
        EVP_PKEY *pkey = NULL;
        X509 *signer = NULL;
        CMS_SignerInfo *si = sk_CMS_SignerInfo_value(sinfos, i);
        if (CMS_SignerInfo_get0_algs(si, &pkey, &signer, NULL, NULL) != 1 ||
            pkey == NULL || signer == NULL || !EVP_PKEY_is_a(pkey, "EC") ||
            EVP_PKEY_bits(pkey) < 256) {
            fprintf(stderr, "OTA_ERR signer_not_ecdsa256\n");
            CMS_ContentInfo_free(cms);
            X509_STORE_free(store);
            return -1;                 /* 限制为 ECDSA P-256 及以上，拒绝 RSA 弱密钥 */
        }
    }
    CMS_ContentInfo_free(cms);
    X509_STORE_free(store);
    return 0;
}
```

  条件：`<CA_BUNDLE>` 只含本台架一次性自签 CA；`<CMS_SIG>` 为分离签名 DER，且签名覆盖清单原始字节。
  检测/噪声：`OTA_ERR cms_verify=` 与 `OTA_ERR signer_not_ecdsa256` 为核心告警字段；证书轮换窗口、测试 CA 误配会产生同类失败，须与已部署 CA 指纹和签名者证书白名单核对。

### ota_verify.c 第 3/3 段：镜像哈希、防降级判定与中断恢复

本段先校验镜像 SHA-256，再比对只读下限与状态文件中的版本/计数器，随后流式写入 `<STAGING_IMAGE>` 并 `fsync`，最后原子替换 `<STATE_FILE>`；只有状态文件提交成功才视为本次更新完成。

```c
/* ota_verify.c 第 3/3 段：哈希、防降级与原子提交。输入为镜像与状态文件。 */
static int sha256_file(const char *path, uint8_t out[32]) {
    unsigned char buf[OTA_COPY_CHUNK]; /* 流式读取，避免大镜像整包入内存 */
    EVP_MD_CTX *ctx = EVP_MD_CTX_new();
    FILE *fp = fopen(path, "rb");
    if (ctx == NULL || fp == NULL || EVP_DigestInit_ex(ctx, EVP_sha256(), NULL) != 1) {
        fprintf(stderr, "OTA_ERR hash_init=%s\n", path);
        if (fp != NULL) fclose(fp);
        EVP_MD_CTX_free(ctx);
        return -1;
    }
    size_t n;
    while ((n = fread(buf, 1, sizeof(buf), fp)) > 0) {
        if (EVP_DigestUpdate(ctx, buf, n) != 1) goto fail;
    }
    unsigned int out_len = 0;
    if (ferror(fp) || EVP_DigestFinal_ex(ctx, out, &out_len) != 1 || out_len != 32) {
        goto fail;                     /* 读错或摘要长度异常均拒绝 */
    }
    fclose(fp);
    EVP_MD_CTX_free(ctx);
    return 0;
fail:
    fprintf(stderr, "OTA_ERR hash_read=%s\n", path);
    fclose(fp);
    EVP_MD_CTX_free(ctx);
    return -1;
}

/* 写入临时文件、fsync 后原子替换目标，避免掉电留下半截状态或镜像。 */
static int write_atomic(const char *dst, const uint8_t *data, size_t len) {
    char tmp[4096];
    if (snprintf(tmp, sizeof(tmp), "%s.tmp", dst) >= (int)sizeof(tmp)) return -1;
    int fd = open(tmp, O_WRONLY | O_CREAT | O_TRUNC, 0600);
    if (fd < 0) return -1;
    size_t off = 0;
    while (off < len) {                /* 短写需循环补齐，不能假设一次写完 */
        ssize_t w = write(fd, data + off, len - off);
        if (w <= 0) { close(fd); unlink(tmp); return -1; }
        off += (size_t)w;
    }
    if (fsync(fd) != 0 || close(fd) != 0) { unlink(tmp); return -1; }
    if (rename(tmp, dst) != 0) { unlink(tmp); return -1; }
    const char *slash = strrchr(dst, '/'); /* 同步目标所在目录而非固定当前目录 */
    char dir[4096];
    if (slash == NULL) {
        snprintf(dir, sizeof(dir), ".");
    } else {
        size_t dlen = (size_t)(slash - dst);
        if (dlen == 0) dlen = 1;            /* 根目录 "/..." 情形 */
        if (dlen >= sizeof(dir)) return -1;
        memcpy(dir, dst, dlen);
        dir[dlen] = '\0';
    }
    int dirfd = open(dir, O_RDONLY);
    if (dirfd >= 0) { fsync(dirfd); close(dirfd); }
    return 0;
}

/* 流式拷贝镜像到暂存路径，同样采用临时文件 + fsync + rename。 */
static int stage_image(const char *src, const char *dst) {
    char tmp[4096];
    if (snprintf(tmp, sizeof(tmp), "%s.tmp", dst) >= (int)sizeof(tmp)) return -1;
    FILE *in = fopen(src, "rb");
    int fd = open(tmp, O_WRONLY | O_CREAT | O_TRUNC, 0600);
    if (in == NULL || fd < 0) {
        if (in != NULL) fclose(in);
        if (fd >= 0) close(fd);
        unlink(tmp);
        return -1;
    }
    unsigned char buf[OTA_COPY_CHUNK];
    size_t n;
    while ((n = fread(buf, 1, sizeof(buf), in)) > 0) {
        size_t off = 0;
        while (off < n) {
            ssize_t w = write(fd, buf + off, n - off);
            if (w <= 0) goto fail;
            off += (size_t)w;
        }
    }
    if (ferror(in) || fsync(fd) != 0 || close(fd) != 0) goto fail;
    fclose(in);
    if (rename(tmp, dst) != 0) { unlink(tmp); return -1; }
    return 0;
fail:
    fprintf(stderr, "OTA_ERR stage_io=%s\n", dst);
    fclose(in);
    close(fd);
    unlink(tmp);
    return -1;
}

int main(int argc, char **argv) {
    if (argc != 9) {                   /* 程序名 + 8 个必需参数 */
        fprintf(stderr, "usage: ota_verify <MANIFEST> <CMS_SIG> <IMAGE> <CA_BUNDLE> "
                        "<STATE_FILE> <STAGING_IMAGE> <TRUSTED_VERSION> <TRUSTED_COUNTER>\n");
        return 2;
    }
    uint8_t mbuf[OTA_MANIFEST_MAX + 1], sbuf[OTA_SIG_MAX + 1], digest[32];
    size_t mlen = 0, slen = 0;
    ota_manifest_t m = {0};
    if (read_entire_file(argv[1], OTA_MANIFEST_MAX, mbuf, &mlen) != 0 ||
        read_entire_file(argv[2], OTA_SIG_MAX, sbuf, &slen) != 0 ||
        parse_manifest(mbuf, &m) != 0) {
        fprintf(stderr, "OTA_ERR manifest_parse\n");
        return 1;
    }
    if (verify_cms_ecdsa(sbuf, slen, mbuf, mlen, argv[4]) != 0) return 1;
    uint64_t floor_ver = strtoull(argv[7], NULL, 10);
    uint64_t floor_cnt = strtoull(argv[8], NULL, 10);
    if (m.version < floor_ver) {
        fprintf(stderr, "OTA_ERR version_rollback version=%" PRIu64 " floor=%" PRIu64 "\n",
                m.version, floor_ver);
        return 1;                      /* 低于只读启动槽版本即拒绝 */
    }
    if (m.counter <= floor_cnt) {
        fprintf(stderr, "OTA_ERR counter_rollback counter=%" PRIu64 " floor=%" PRIu64 "\n",
                m.counter, floor_cnt);
        return 1;                      /* 计数器必须严格大于安全下限 */
    }
    uint8_t sbuf_state[OTA_MANIFEST_MAX + 1];
    size_t slen_state = 0;
    if (read_entire_file(argv[5], OTA_MANIFEST_MAX, sbuf_state, &slen_state) == 0) {
        ota_manifest_t st = {0};
        if (parse_manifest(sbuf_state, &st) == 0 &&
            (m.version < st.version || m.counter <= st.counter)) {
            fprintf(stderr, "OTA_ERR state_rollback version=%" PRIu64 " counter=%" PRIu64 "\n",
                    st.version, st.counter);
            return 1;                  /* 状态文件存在时不得降级或复用计数器 */
        }
    }
    if (sha256_file(argv[3], digest) != 0 ||
        memcmp(digest, m.image_sha256, 32) != 0) {
        fprintf(stderr, "OTA_ERR image_hash_mismatch\n");
        return 1;                      /* 镜像与清单摘要不一致即拒绝暂存 */
    }
    if (stage_image(argv[3], argv[6]) != 0) return 1;
    char state_text[256];
    int n = snprintf(state_text, sizeof(state_text),
                     "version=%" PRIu64 "\nsecurity_counter=%" PRIu64 "\n",
                     m.version, m.counter);
    if (n <= 0 || (size_t)n >= sizeof(state_text) || write_atomic(argv[5], (uint8_t *)state_text, (size_t)n) != 0) {
        fprintf(stderr, "OTA_ERR state_commit\n");
        return 1;                      /* 状态未提交时暂存镜像不会被视为已安装 */
    }
    printf("OTA_OK version=%" PRIu64 " counter=%" PRIu64 "\n", m.version, m.counter);
    return 0;
}
```

  条件：`<TRUSTED_VERSION>` 与 `<TRUSTED_COUNTER>` 来自只读启动槽或安全计数器，不得取自可写状态文件；`<STATE_FILE>` 位于可原子替换的本地文件系统。
  检测/噪声：`OTA_ERR version_rollback`、`OTA_ERR counter_rollback`、`OTA_ERR state_rollback`、`OTA_ERR image_hash_mismatch`、`OTA_ERR state_commit` 分别对应不同原因域；合法恢复出厂镜像、状态文件损坏或掉电会触发同类日志，须与发布单和维修记录核对。

校验：`cc -std=c11 -Wall -Wextra -O2 ota_verify.c -lcrypto -o ota_verify`（依赖 OpenSSL 3.5.0 开发头文件与 `libcrypto`；本卡未编译、未运行，命令为构建方向而非已执行结果）。

## 预期输出与失败分支

- 成功：标准输出 `OTA_OK version=<VERSION> counter=<COUNTER>`，退出码 0；`<STAGING_IMAGE>` 已 `fsync` 且 `<STATE_FILE>` 已原子更新。
- 参数错误：`usage: ota_verify ...`，退出码 2；未读取任何文件。
- 清单超限或字段缺失：`OTA_ERR oversize=`、`OTA_ERR manifest_parse`，退出码 1；不进入验签。
- 验签或证书链失败：`OTA_ERR cms_parse`、`OTA_ERR cms_verify=`、`OTA_ERR signer_not_ecdsa256`，退出码 1；不写暂存镜像与状态文件。
- 版本/计数器回退：`OTA_ERR version_rollback`、`OTA_ERR counter_rollback`、`OTA_ERR state_rollback`，退出码 1；只读下限与状态文件双重约束。
- 镜像哈希或 I/O 失败：`OTA_ERR image_hash_mismatch`、`OTA_ERR stage_io=`、`OTA_ERR state_commit`，退出码 1；临时文件被 `unlink`，不覆盖已提交状态。
- 中断恢复：掉电发生在 `stage_image` 的 `rename` 前时保留旧 `<STAGING_IMAGE>` 与旧 `<STATE_FILE>`；发生在状态 `rename` 前时 `<STATE_FILE>.tmp` 残留但不生效，下次运行覆盖该临时文件。

## 对应检测观测

字段与误报边界见 [检测映射.md](../检测映射.md)。核心关联字段：`OTA_ERR cms_verify=`（验签失败）、`OTA_ERR signer_not_ecdsa256`（签名者密钥不符合基线）、`OTA_ERR version_rollback`/`counter_rollback`/`state_rollback`（降级与计数器复用）、`OTA_ERR image_hash_mismatch`（镜像与清单不一致）、`OTA_OK version=... counter=...`（写入窗口完成标记）；应与 Uptane 的 Director/Image 双仓库元数据一致性、`release counter` 与安全时间源告警分列记录。ATT&CK ID：写卡时核对。

## 清理与回滚

测试结束后删除一次性自签 CA、签名私钥、`<OTA_MANIFEST>`、`<CMS_SIG>`、`<IMAGE_FILE>`、`<STAGING_IMAGE>`、`<STATE_FILE>` 与残留 `.tmp` 文件，仅保留脱敏日志片段；二进制 `ota_verify` 不入库。回滚只能在隔离台架用只读基镜像恢复启动槽与状态文件，禁止对真实车辆执行降级或擦除防回滚计数器。

## 来源与许可

- 上游原文：OpenSSL 3.5.0 `openssl-3.5.0` / `636dfadc70ce26f2473870570bfd9ec352806b1d`，[上游原文/openssl-3.5.0/](上游原文/openssl-3.5.0/)（含 `LICENSE.txt`、[cms_smime.c](上游原文/openssl-3.5.0/crypto/cms/cms_smime.c)、[cms.c](上游原文/openssl-3.5.0/apps/cms.c)、[cms.h.in](上游原文/openssl-3.5.0/include/openssl/cms.h.in)）；取得 2026-12-24；许可 Apache License 2.0。**独立归档，不并入自写 MIT 内容**。
- 机制依据：[Uptane 2.1.0 机制与源码拆解](../Uptane与车端OTA/机制与源码拆解.md)、[设备端 OTA 更新包与回滚机制](../../../网络流量/IoT与OT安全/OTA与更新信任/设备端更新包与回滚/README.md)。
- 自写正文与代码：项目补写，MIT 许可；适用条件：仅静态核对与隔离台架实现参考，未编译、未运行、未生成密钥或签名、未接真实车辆。
- 证据状态：文档核对。
