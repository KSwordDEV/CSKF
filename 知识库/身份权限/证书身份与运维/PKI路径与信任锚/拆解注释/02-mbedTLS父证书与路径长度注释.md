# 02 mbedTLS 父证书与路径长度逐段注释

对应 [x509_crt.c](../上游原文/mbedtls-4.3.0/library/x509_crt.c)，证据状态：**静态摘录**。

## 1. `x509_get_basic_constraints`（第 492–567 行）

```c
static int x509_get_basic_constraints(unsigned char **p,
                                      const unsigned char *end,
                                      int *ca_istrue,
                                      int *max_pathlen)
{
    int ret = MBEDTLS_ERR_ERROR_CORRUPTION_DETECTED;
    size_t len;

    *ca_istrue = 0; /* DEFAULT FALSE */
    *max_pathlen = 0; /* endless */

    if ((ret = mbedtls_asn1_get_tag(p, end, &len,
                                    MBEDTLS_ASN1_CONSTRUCTED | MBEDTLS_ASN1_SEQUENCE)) != 0) {
        return MBEDTLS_ERROR_ADD(MBEDTLS_ERR_X509_INVALID_EXTENSIONS, ret);
    }
    if (*p == end) {
        /* Empty basicConstraints: valid, not a CA. */
        return 0;
    }
    if ((size_t) (end - *p) != len) {
        return MBEDTLS_ERR_X509_INVALID_EXTENSIONS;
    }
    if ((ret = mbedtls_asn1_get_bool(p, end, ca_istrue)) != 0) {
        if (ret != MBEDTLS_ERR_ASN1_UNEXPECTED_TAG) {
            return MBEDTLS_ERROR_ADD(MBEDTLS_ERR_X509_INVALID_EXTENSIONS, ret);
        }
    }
    if (*p == end) {
        return 0;
    }
    if ((ret = mbedtls_asn1_get_int(p, end, max_pathlen)) != 0) {
        return MBEDTLS_ERROR_ADD(MBEDTLS_ERR_X509_INVALID_EXTENSIONS, ret);
    }
    if (*p != end) {
        return MBEDTLS_ERROR_ADD(MBEDTLS_ERR_X509_INVALID_EXTENSIONS,
                                 MBEDTLS_ERR_ASN1_LENGTH_MISMATCH);
    }
    if (*max_pathlen == INT_MAX) {
        return MBEDTLS_ERROR_ADD(MBEDTLS_ERR_X509_INVALID_EXTENSIONS,
                                 MBEDTLS_ERR_ASN1_INVALID_LENGTH);
    }
    (*max_pathlen)++;
    return 0;
}
```

注释：第 505–506 行按 RFC 5280 §4.2.1.9 设定 `cA` 缺省 FALSE、`pathLenConstraint` 缺省“无限制”。第 518–523 行拒绝扩展内部 SEQUENCE 之外的尾随字节，避免越界读取或宽松解析。第 525–539 行：当首元素不是 BOOLEAN 时，只允许 `UNEXPECTED_TAG`（即 INTEGER 形式），保留 `ca_istrue=0` 由整数解析器继续校验；第 530–535 行注释记录了旧版把 `SEQUENCE { INTEGER n }` 的 `n!=0` 误判为 `cA=TRUE` 的历史问题。第 557–564 行拒绝 `INT_MAX` 防止有符号整数溢出，并用 `+1` 存储以区分“未设置（0）”与“pathLenConstraint=0（存储值 1）”。

## 2. `x509_crt_check_parent` 与路径长度过滤（第 2168–2197、2284–2288、2635–2641 行）

```c
static int x509_crt_check_parent(const mbedtls_x509_crt *child,
                                 const mbedtls_x509_crt *parent,
                                 int top)
{
    int need_ca_bit;

    if (x509_name_cmp(&child->issuer, &parent->subject) != 0) {
        return -1;
    }
    need_ca_bit = 1;

    if (top && parent->version < 3) {
        need_ca_bit = 0;
    }
    if (need_ca_bit && !parent->ca_istrue) {
        return -1;
    }
    if (need_ca_bit &&
        mbedtls_x509_crt_check_key_usage(parent, MBEDTLS_X509_KU_KEY_CERT_SIGN) != 0) {
        return -1;
    }
    return 0;
}
```

注释：`x509_crt_check_parent` 先匹配 child.issuer 与 parent.subject，再要求 v3 父证书 `cA=TRUE` 且 KeyUsage 允许 `keyCertSign`；`top && parent->version < 3` 是本地信任 v1/v2 旧根的例外。候选父证书遍历（第 2278–2288 行）随后比较 `parent->max_pathlen < 1 + path_cnt - self_cnt` 并执行签名校验；第 2635–2641 行累计 `self_cnt` 时特别说明自签发但非自签名的中间证书用于密钥轮换，应从路径长度计数中排除。第 1944–1967 行 `mbedtls_x509_crt_check_key_usage` 在缺少 KeyUsage 扩展时返回 0（不施加限制），与 RFC 5280 §6.1.3 对扩展可用性的处理一致。

来源与许可：Mbed-TLS/mbedtls 标签 `mbedtls-4.3.0`（提交 `eafb4a72592addfd5ba1326caad2f3e9adef49ad`），Apache-2.0，独立归档不并入自写 MIT 内容；取得 2026-12-24；本注释为项目补写（MIT）。
