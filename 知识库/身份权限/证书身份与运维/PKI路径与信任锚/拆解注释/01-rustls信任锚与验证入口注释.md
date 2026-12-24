# 01 rustls 信任锚与验证入口逐段注释

对应 [anchors.rs](../上游原文/rustls-0.23.49/rustls/src/webpki/anchors.rs) 与 [verify.rs](../上游原文/rustls-0.23.49/rustls/src/webpki/verify.rs)，证据状态：**静态摘录**。

## 1. `RootCertStore::add_parsable_certificates`（anchors.rs 第 32–59 行）

```rust
pub fn add_parsable_certificates<'a>(
    &mut self,
    der_certs: impl IntoIterator<Item = CertificateDer<'a>>,
) -> (usize, usize) {
    let mut valid_count = 0;
    let mut invalid_count = 0;

    for der_cert in der_certs {
        match anchor_from_trusted_cert(&der_cert) {
            Ok(anchor) => {
                self.roots.push(anchor.to_owned());
                valid_count += 1;
            }
            Err(err) => {
                trace!("invalid cert der {:?}", der_cert.as_ref());
                debug!("certificate parsing failed: {err:?}");
                invalid_count += 1;
            }
        };
    }
    debug!("add_parsable_certificates processed {valid_count} valid and {invalid_count} invalid certs");
    (valid_count, invalid_count)
}
```

注释：第 25–31 行说明设计动机是大型根库中常含过期或语法无效的证书，因此逐条 best-effort 解析而非整批失败；第 41 行 `anchor_from_trusted_cert` 来自外部 `webpki` crate，把 DER 证书转换为 `TrustAnchor`（主题、SPKI、可选名称约束）。第 43 行 `to_owned()` 使锚脱离输入生命周期。返回值 `(valid_count, invalid_count)` 让调用方监控根库载入损耗；对新增根锚做审计时，应关注 `invalid_count` 异常增大，它可能意味着根库文件损坏或格式变更。与第 70–77 行 `add` 的区别：`add` 对单条 DER 直接 `map_err(pki_error)?`，任何解析失败都返回错误，适合小型可控锚集。

## 2. `verify_server_cert_signed_by_trust_anchor_impl`（verify.rs 第 245–266 行）

```rust
pub(crate) fn verify_server_cert_signed_by_trust_anchor_impl(
    cert: &ParsedCertificate<'_>,
    roots: &RootCertStore,
    intermediates: &[CertificateDer<'_>],
    revocation: Option<webpki::RevocationOptions<'_>>,
    now: UnixTime,
    supported_algs: &[&dyn SignatureVerificationAlgorithm],
) -> Result<(), Error> {
    let result = cert.0.verify_for_usage(
        supported_algs,
        &roots.roots,
        intermediates,
        now,
        webpki::KeyUsage::server_auth(),
        revocation,
        None,
    );
    match result {
        Ok(_) => Ok(()),
        Err(e) => Err(pki_error(e)),
    }
}
```

注释：第 253–261 行把六个要素交给 `webpki::EndEntityCert::verify_for_usage`：允许的算法集合、本地信任锚数组、服务端发来的中间证书切片（按 [verify.rs](../上游原文/rustls-0.23.49/rustls/src/webpki/verify.rs) 第 22–24 行说明保持发送顺序）、当前时间、用途 `KeyUsage::server_auth()`、可选吊销选项，最后一个 `None` 为主机名约束参数。第 26–41 行公开入口固定传 `None` 给 `revocation`，并在第 18–20 行写明不做吊销检查，因此把 rustls 当作通用 X.509 校验器使用时，必须自行实现 CRL/OCSP 与 `verify_server_name`（第 47–54 行）。对照 [client_verifier.rs](../上游原文/rustls-0.23.49/rustls/src/webpki/client_verifier.rs) 第 389–400 行，客户端证书校验同样调用 `verify_for_usage`，仅将用途换成 `KeyUsage::client_auth()` 并传入由 `RevocationOptionsBuilder` 构造的吊销参数。

来源与许可：rustls 标签 `v/0.23.49`（提交 `b2228364e2f5165f81be82d9d1e8f871a22cf190`），Apache-2.0 OR ISC OR MIT，独立归档不并入自写 MIT 内容；取得 2026-12-24；本注释为项目补写（MIT）。
