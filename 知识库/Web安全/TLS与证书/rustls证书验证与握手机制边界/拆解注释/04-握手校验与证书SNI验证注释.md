# 拆解注释 04：握手校验与证书、SNI 验证

本篇围绕 rustls 标签 `v/0.23.49`（提交 `b2228364e2f5165f81be82d9d1e8f871a22cf190`）的客户端 ServerHello/HRR 校验、服务端 ClientHello 与套件/密钥交换组选择、TLS1.3 的服务端处理与 0-RTT/HRR 边界、WebPKI 证书链与主机名验证、客户端证书验证器、证书错误映射，以及验证能力标记类型与关闭客户端认证实现，节选 23 处上游源码并逐段说明。所有行号均对应固定提交的仓库相对路径，代码块由脚本从归档原文按 1-based 闭区间逐行抽取，未改动任何字符。全部内容为静态阅读，未安装、未编译、未启动或执行 rustls、Cargo、Rust 编译器或其任何依赖，未运行任何握手、测试或模糊器，结论未执行、未实测。

## 一、客户端 ServerHello 与 HelloRetryRequest 校验

### 1. ExpectServerHello 的版本判定与 0-RTT 降级拒绝

原文件 `rustls/src/client/hs.rs` L655-718：
```rust
impl State<ClientConnectionData> for ExpectServerHello {
    fn handle<'m>(
        mut self: Box<Self>,
        cx: &mut ClientContext<'_>,
        m: Message<'m>,
    ) -> NextStateOrError<'m>
    where
        Self: 'm,
    {
        let server_hello =
            require_handshake_msg!(m, HandshakeType::ServerHello, HandshakePayload::ServerHello)?;
        trace!("We got ServerHello {server_hello:#?}");

        use crate::ProtocolVersion::{TLSv1_2, TLSv1_3};
        let config = &self.input.config;
        let tls13_supported = config.supports_version(TLSv1_3, cx.common.protocol);

        let server_version = if server_hello.legacy_version == TLSv1_2 {
            server_hello
                .selected_version
                .unwrap_or(server_hello.legacy_version)
        } else {
            server_hello.legacy_version
        };

        let version = match server_version {
            TLSv1_3 if tls13_supported => TLSv1_3,
            TLSv1_2 if config.supports_version(TLSv1_2, cx.common.protocol) => {
                if cx.data.early_data.is_enabled() && cx.common.early_traffic {
                    // The client must fail with a dedicated error code if the server
                    // responds with TLS 1.2 when offering 0-RTT.
                    return Err(PeerMisbehaved::OfferedEarlyDataWithOldProtocolVersion.into());
                }

                if server_hello.selected_version.is_some() {
                    return Err({
                        cx.common.send_fatal_alert(
                            AlertDescription::IllegalParameter,
                            PeerMisbehaved::SelectedTls12UsingTls13VersionExtension,
                        )
                    });
                }

                TLSv1_2
            }
            _ => {
                let reason = match server_version {
                    TLSv1_2 | TLSv1_3 => PeerIncompatible::ServerTlsVersionIsDisabledByOurConfig,
                    _ => PeerIncompatible::ServerDoesNotSupportTls12Or13,
                };
                return Err(cx
                    .common
                    .send_fatal_alert(AlertDescription::ProtocolVersion, reason));
            }
        };

        if server_hello.compression_method != Compression::Null {
            return Err({
                cx.common.send_fatal_alert(
                    AlertDescription::IllegalParameter,
                    PeerMisbehaved::SelectedUnofferedCompression,
                )
            });
        }
```

`ExpectServerHello::handle` 先用 `require_handshake_msg!` 要求消息为 ServerHello，再从 `legacy_version` 与 `selected_version` 计算实际版本：TLS1.3 必须配置允许；选择 TLS1.2 时，如果客户端已启用 early data 且已进入 early traffic，则返回 `OfferedEarlyDataWithOldProtocolVersion`；TLS1.2 若带 `selected_version` 扩展则发送 `IllegalParameter` 与 `SelectedTls12UsingTls13VersionExtension`。压缩方法不是 `Null` 时同样发送 `IllegalParameter` 与 `SelectedUnofferedCompression`。

### 2. 非请求扩展、ALPN、ECPointFormats 与套件版本一致

原文件 `rustls/src/client/hs.rs` L720-778：
```rust
        let allowed_unsolicited = [ExtensionType::RenegotiationInfo];
        if self
            .input
            .hello
            .server_sent_unsolicited_extensions(server_hello, &allowed_unsolicited)
        {
            return Err(cx.common.send_fatal_alert(
                AlertDescription::UnsupportedExtension,
                PeerMisbehaved::UnsolicitedServerHelloExtension,
            ));
        }

        cx.common.negotiated_version = Some(version);

        // Extract ALPN protocol
        if !cx.common.is_tls13() {
            process_alpn_protocol(
                cx.common,
                &self.input.hello.alpn_protocols,
                server_hello
                    .selected_protocol
                    .as_ref()
                    .map(|s| s.as_ref()),
                self.input.config.check_selected_alpn,
            )?;
        }

        // If ECPointFormats extension is supplied by the server, it must contain
        // Uncompressed.  But it's allowed to be omitted.
        if let Some(point_fmts) = &server_hello.ec_point_formats {
            if !point_fmts.uncompressed {
                return Err(cx.common.send_fatal_alert(
                    AlertDescription::HandshakeFailure,
                    PeerMisbehaved::ServerHelloMustOfferUncompressedEcPoints,
                ));
            }
        }

        let Some(Some(suite)) = self
            .input
            .hello
            .offered_cipher_suites
            .contains(&server_hello.cipher_suite)
            .then(|| config.find_cipher_suite(server_hello.cipher_suite, cx.common.protocol))
        else {
            return Err(cx.common.send_fatal_alert(
                AlertDescription::HandshakeFailure,
                PeerMisbehaved::SelectedUnofferedCipherSuite,
            ));
        };

        if version != suite.version().version {
            return Err({
                cx.common.send_fatal_alert(
                    AlertDescription::IllegalParameter,
                    PeerMisbehaved::SelectedUnusableCipherSuiteForVersion,
                )
            });
        }
```

服务端仅允许非请求的 `RenegotiationInfo`；其他多余扩展会触发 `UnsupportedExtension` 与 `UnsolicitedServerHelloExtension`。TLS1.2 在此提取并核对 ALPN；若服务端提供 `ECPointFormats` 必须含 uncompressed；套件必须同时出现在客户端报价中且由配置的提供者支持，否则 `HandshakeFailure` 与 `SelectedUnofferedCipherSuite`；套件版本与协商版本不一致则 `IllegalParameter` 与 `SelectedUnusableCipherSuiteForVersion`。

### 3. HRR 的空变化、已报价组与空 Cookie 拒绝

原文件 `rustls/src/client/hs.rs` L838-892：
```rust
    fn handle_hello_retry_request(
        mut self,
        cx: &mut ClientContext<'_>,
        m: Message<'_>,
    ) -> NextStateOrError<'static> {
        let hrr = require_handshake_msg!(
            m,
            HandshakeType::HelloRetryRequest,
            HandshakePayload::HelloRetryRequest
        )?;
        trace!("Got HRR {hrr:?}");

        cx.common.check_aligned_handshake()?;

        // A retry request is illegal if it contains no cookie and asks for
        // retry of a group we already sent.
        let config = &self.next.input.config;

        if let (None, Some(req_group)) = (&hrr.cookie, hrr.key_share) {
            if self
                .next
                .key_shares
                .as_ref()
                .is_some_and(|shares| shares.offers(req_group))
            {
                return Err({
                    cx.common.send_fatal_alert(
                        AlertDescription::IllegalParameter,
                        PeerMisbehaved::IllegalHelloRetryRequestWithOfferedGroup,
                    )
                });
            }
        }

        // Or has an empty cookie.
        if let Some(cookie) = &hrr.cookie {
            if cookie.0.is_empty() {
                return Err({
                    cx.common.send_fatal_alert(
                        AlertDescription::IllegalParameter,
                        PeerMisbehaved::IllegalHelloRetryRequestWithEmptyCookie,
                    )
                });
            }
        }

        // Or asks us to change nothing.
        if hrr.cookie.is_none() && hrr.key_share.is_none() {
            return Err({
                cx.common.send_fatal_alert(
                    AlertDescription::IllegalParameter,
                    PeerMisbehaved::IllegalHelloRetryRequestWithNoChanges,
                )
            });
        }
```

`handle_hello_retry_request` 先要求握手消息对齐。若 HRR 没有 Cookie 却要求客户端重试一个已经报价过的组，返回 `IllegalHelloRetryRequestWithOfferedGroup`；Cookie 存在但内容为空返回 `IllegalHelloRetryRequestWithEmptyCookie`；既无 Cookie 也无 key_share 则返回 `IllegalHelloRetryRequestWithNoChanges`。三者均先发送 `IllegalParameter` 致命告警。

### 4. HRR 的会话 ID、TLS1.3 版本与套件校验

原文件 `rustls/src/client/hs.rs` L894-940：
```rust
        // Or does not echo the session_id from our ClientHello:
        //
        // > the HelloRetryRequest has the same format as a ServerHello message,
        // > and the legacy_version, legacy_session_id_echo, cipher_suite, and
        // > legacy_compression_method fields have the same meaning
        // <https://www.rfc-editor.org/rfc/rfc8446#section-4.1.4>
        //
        // and
        //
        // > A client which receives a legacy_session_id_echo field that does not
        // > match what it sent in the ClientHello MUST abort the handshake with an
        // > "illegal_parameter" alert.
        // <https://www.rfc-editor.org/rfc/rfc8446#section-4.1.3>
        if hrr.session_id != self.next.input.session_id {
            return Err({
                cx.common.send_fatal_alert(
                    AlertDescription::IllegalParameter,
                    PeerMisbehaved::IllegalHelloRetryRequestWithWrongSessionId,
                )
            });
        }

        // Or asks us to talk a protocol we didn't offer, or doesn't support HRR at all.
        match hrr.supported_versions {
            Some(ProtocolVersion::TLSv1_3) => {
                cx.common.negotiated_version = Some(ProtocolVersion::TLSv1_3);
            }
            _ => {
                return Err({
                    cx.common.send_fatal_alert(
                        AlertDescription::IllegalParameter,
                        PeerMisbehaved::IllegalHelloRetryRequestWithUnsupportedVersion,
                    )
                });
            }
        }

        // Or asks us to use a ciphersuite we didn't offer.
        let Some(cs) = config.find_cipher_suite(hrr.cipher_suite, cx.common.protocol) else {
            return Err({
                cx.common.send_fatal_alert(
                    AlertDescription::IllegalParameter,
                    PeerMisbehaved::IllegalHelloRetryRequestWithUnofferedCipherSuite,
                )
            });
        };

```

HRR 的 `session_id` 必须等于客户端在 ClientHello 中发送的会话 ID，否则返回 `IllegalHelloRetryRequestWithWrongSessionId`；`supported_versions` 必须为 TLS1.3，否则返回 `IllegalHelloRetryRequestWithUnsupportedVersion`；套件必须可由当前配置找到，否则返回 `IllegalHelloRetryRequestWithUnofferedCipherSuite`。这说明 HRR 在客户端被当作严格的状态迁移而非宽松提示。

## 二、服务端 ClientHello 处理、SNI 与套件/组选择

### 5. 可用密钥交换算法与组集合判定

原文件 `rustls/src/server/hs.rs` L549-606：
```rust
    fn choose_suite_and_kx_group(
        &self,
        selected_version: ProtocolVersion,
        sig_key_algorithm: SignatureAlgorithm,
        protocol: Protocol,
        client_groups: &[NamedGroup],
        client_suites: &[CipherSuite],
    ) -> Result<(SupportedCipherSuite, &'static dyn SupportedKxGroup), PeerIncompatible> {
        // Determine which `KeyExchangeAlgorithm`s are theoretically possible, based
        // on the offered and supported groups.
        let mut ecdhe_possible = false;
        let mut ffdhe_possible = false;
        let mut ffdhe_offered = false;
        let mut supported_groups = Vec::with_capacity(client_groups.len());

        for offered_group in client_groups {
            let supported = self
                .config
                .provider
                .kx_groups
                .iter()
                .find(|&&skxg| {
                    skxg.usable_for_version(selected_version) && skxg.name() == *offered_group
                });

            match offered_group.key_exchange_algorithm() {
                KeyExchangeAlgorithm::DHE => {
                    ffdhe_possible |= supported.is_some();
                    ffdhe_offered = true;
                }
                KeyExchangeAlgorithm::ECDHE => {
                    ecdhe_possible |= supported.is_some();
                }
            }

            if let Some(&supported) = supported {
                supported_groups.push(supported);
            }
        }

        let first_supported_dhe_kxg = if selected_version == ProtocolVersion::TLSv1_2 {
            // https://datatracker.ietf.org/doc/html/rfc7919#section-4 (paragraph 2)
            let first_supported_dhe_kxg = self
                .config
                .provider
                .kx_groups
                .iter()
                .find(|skxg| skxg.name().key_exchange_algorithm() == KeyExchangeAlgorithm::DHE);
            ffdhe_possible |= !ffdhe_offered && first_supported_dhe_kxg.is_some();
            first_supported_dhe_kxg
        } else {
            // In TLS1.3, the server may only directly negotiate a group.
            None
        };

        if !ecdhe_possible && !ffdhe_possible {
            return Err(PeerIncompatible::NoKxGroupsInCommon);
        }
```

`choose_suite_and_kx_group` 遍历客户端报价组，与提供者中 `usable_for_version` 且名称匹配的组求交，记录 ECDHE/FFDHE 是否可能以及 FFDHE 是否被报价。TLS1.2 下即使客户端未报 FFDHE 组，只要服务端提供者含 FFDHE 组就允许单方选择；TLS1.3 不启用该捷径。两者均不可用时返回 `NoKxGroupsInCommon`。

### 6. 套件过滤、客户端/服务端顺序与最终组选择

原文件 `rustls/src/server/hs.rs` L608-687：
```rust
        let mut suitable_suites_iter = self
            .config
            .provider
            .cipher_suites
            .iter()
            .filter(|suite| {
                // Reduce our supported ciphersuites by the certified key's algorithm.
                suite.usable_for_signature_algorithm(sig_key_algorithm)
                // And version
                && suite.version().version == selected_version
                // And protocol
                && suite.usable_for_protocol(protocol)
                // And support one of key exchange groups
                && (ecdhe_possible && suite.usable_for_kx_algorithm(KeyExchangeAlgorithm::ECDHE)
                || ffdhe_possible && suite.usable_for_kx_algorithm(KeyExchangeAlgorithm::DHE))
            });

        // RFC 7919 (https://datatracker.ietf.org/doc/html/rfc7919#section-4) requires us to send
        // the InsufficientSecurity alert in case we don't recognize client's FFDHE groups (i.e.,
        // `suitable_suites` becomes empty). But that does not make a lot of sense (e.g., client
        // proposes FFDHE4096 and we only support FFDHE2048), so we ignore that requirement here,
        // and continue to send HandshakeFailure.

        let suite = if self.config.ignore_client_order {
            suitable_suites_iter.find(|suite| client_suites.contains(&suite.suite()))
        } else {
            let suitable_suites = suitable_suites_iter.collect::<Vec<_>>();
            client_suites
                .iter()
                .find_map(|client_suite| {
                    suitable_suites
                        .iter()
                        .find(|x| *client_suite == x.suite())
                })
                .copied()
        }
        .ok_or(PeerIncompatible::NoCipherSuitesInCommon)?;

        // Finally, choose a key exchange group that is compatible with the selected cipher suite.
        // Determine the preferred key exchange group based on our preference ranking.
        let mut preferred_group = None::<&'static dyn SupportedKxGroup>;
        supported_groups.retain(|&skxg| {
            if !suite.usable_for_kx_algorithm(skxg.name().key_exchange_algorithm()) {
                return false;
            }

            match preferred_group {
                // Higher `rank()` means worse, so overwrite if `preferred` > current `skxg`
                Some(preferred) if preferred.name().rank() > skxg.name().rank() => {
                    preferred_group = Some(skxg)
                }
                None => preferred_group = Some(skxg),
                Some(_) => {}
            }

            true
        });

        let skxg = preferred_group.or(supported_groups.first().copied());
        if selected_version == ProtocolVersion::TLSv1_3 {
            // This unwrap is structurally guaranteed by the early return for `!ffdhe_possible && !ecdhe_possible`
            return Ok((*suite, skxg.unwrap()));
        }

        // For TLS1.2, the server can unilaterally choose a DHE group if it has one and
        // there was no better option.
        match skxg {
            Some(skxg) => Ok((*suite, skxg)),
            None if suite.usable_for_kx_algorithm(KeyExchangeAlgorithm::DHE) => {
                // If kx for the selected cipher suite is DHE and no DHE groups are specified in the extension,
                // the server is free to choose DHE params, we choose the first DHE kx group of the provider.
                if let Some(server_selected_ffdhe_skxg) = first_supported_dhe_kxg {
                    Ok((*suite, *server_selected_ffdhe_skxg))
                } else {
                    Err(PeerIncompatible::NoKxGroupsInCommon)
                }
            }
            None => Err(PeerIncompatible::NoKxGroupsInCommon),
        }
    }
```

候选套件同时满足签名算法、协商版本、TCP/QUIC 协议与可用密钥交换算法。`ignore_client_order` 为 true 时按服务端套件顺序取第一个客户端也支持的套件，否则按客户端顺序挑选；无交集返回 `NoCipherSuitesInCommon`。注释说明 RFC 7919 要求的 `InsufficientSecurity` 告警被有意忽略，仍发送 `HandshakeFailure`。最后按 `rank()` 选择较优组，TLS1.2 在无交集且套件为 DHE 时可选提供者首个 DHE 组。

### 7. process_client_hello：Null 压缩、对齐与 SNI 规范化

原文件 `rustls/src/server/hs.rs` L722-790：
```rust
pub(super) fn process_client_hello<'m>(
    m: &'m Message<'m>,
    done_retry: bool,
    cx: &mut ServerContext<'_>,
) -> Result<(&'m ClientHelloPayload, Vec<SignatureScheme>), Error> {
    let client_hello =
        require_handshake_msg!(m, HandshakeType::ClientHello, HandshakePayload::ClientHello)?;
    trace!("we got a clienthello {client_hello:?}");

    if !client_hello
        .compression_methods
        .contains(&Compression::Null)
    {
        return Err(cx.common.send_fatal_alert(
            AlertDescription::IllegalParameter,
            PeerIncompatible::NullCompressionRequired,
        ));
    }

    // No handshake messages should follow this one in this flight.
    cx.common.check_aligned_handshake()?;

    // Extract and validate the SNI DNS name, if any, before giving it to
    // the cert resolver. In particular, if it is invalid then we should
    // send an Illegal Parameter alert instead of the Internal Error alert
    // (or whatever) that we'd send if this were checked later or in a
    // different way.
    //
    // [RFC6066][] specifies that literal IP addresses are illegal in
    // `ServerName`s with a `name_type` of `host_name`.
    //
    // Some clients incorrectly send such extensions: we choose to
    // successfully parse these (into `ServerNamePayload::IpAddress`)
    // but then act like the client sent no `server_name` extension.
    //
    // [RFC6066]: https://datatracker.ietf.org/doc/html/rfc6066#section-3
    let sni = match &client_hello.server_name {
        Some(ServerNamePayload::SingleDnsName(dns_name)) => Some(dns_name.to_lowercase_owned()),
        Some(ServerNamePayload::IpAddress) => None,
        Some(ServerNamePayload::Invalid) => {
            return Err(cx.common.send_fatal_alert(
                AlertDescription::IllegalParameter,
                PeerMisbehaved::ServerNameMustContainOneHostName,
            ));
        }
        None => None,
    };

    // save only the first SNI
    if let (Some(sni), false) = (&sni, done_retry) {
        // Save the SNI into the session.
        // The SNI hostname is immutable once set.
        assert!(cx.data.sni.is_none());
        cx.data.sni = Some(sni.clone());
    } else if cx.data.sni != sni {
        return Err(PeerMisbehaved::ServerNameDifferedOnRetry.into());
    }

    let sig_schemes = client_hello
        .signature_schemes
        .as_ref()
        .ok_or_else(|| {
            cx.common.send_fatal_alert(
                AlertDescription::HandshakeFailure,
                PeerIncompatible::SignatureAlgorithmsExtensionRequired,
            )
        })?;

    Ok((client_hello, sig_schemes.to_owned()))
```

`process_client_hello` 要求压缩方法列表包含 `Compression::Null`，否则发送 `IllegalParameter` 与 `NullCompressionRequired`；随后调用 `check_aligned_handshake`。SNI 解析结果若为 `SingleDnsName` 则转小写，`IpAddress` 视作未发送，`Invalid` 发送 `IllegalParameter` 与 `ServerNameMustContainOneHostName`。SNI 在首次 ClientHello 时写入会话且此后不可变，HRR 后不一致返回 `ServerNameDifferedOnRetry`；缺少签名算法扩展则发送 `HandshakeFailure` 与 `SignatureAlgorithmsExtensionRequired`。

## 三、服务端 TLS1.3：PSK、HRR、0-RTT 与客户端认证

### 8. max_early_data_size 与 PSK binder 校验

原文件 `rustls/src/server/tls13.rs` L79-119：
```rust
    fn max_early_data_size(configured: u32) -> usize {
        if configured != 0 {
            configured as usize
        } else {
            // The relevant max_early_data_size may in fact be unknowable: if
            // we (the server) have turned off early_data but the client has
            // a stale ticket from when we allowed early_data: we'll naturally
            // reject early_data but need an upper bound on the amount of data
            // to drop.
            //
            // Use a single maximum-sized message.
            16384
        }
    }

    impl CompleteClientHelloHandling {
        fn check_binder(
            &self,
            suite: &'static Tls13CipherSuite,
            client_hello: &Message<'_>,
            psk: &[u8],
            binder: &[u8],
        ) -> bool {
            let binder_plaintext = match &client_hello.payload {
                MessagePayload::Handshake { parsed, encoded } => &encoded.bytes()[..encoded
                    .bytes()
                    .len()
                    .saturating_sub(parsed.total_binder_length())],
                _ => unreachable!(),
            };

            let handshake_hash = self
                .transcript
                .hash_given(binder_plaintext);

            let key_schedule = KeyScheduleEarly::new(suite, psk);
            let real_binder =
                key_schedule.resumption_psk_binder_key_and_sign_verify_data(&handshake_hash);

            ConstantTimeEq::ct_eq(real_binder.as_ref(), binder).into()
        }
```

`max_early_data_size(configured)` 在配置非零时返回配置值，否则返回 16384，注释解释过期票据可能在服务端关闭 0-RTT 后仍被客户端使用，因此必须保留丢弃数据的单个最大记录上界。`check_binder` 从握手消息编码中截去 `total_binder_length()` 字节，基于该前缀计算转录摘要，再用 `KeyScheduleEarly::new(suite, psk).resumption_psk_binder_key_and_sign_verify_data` 派生真实 binder，最后以 `ConstantTimeEq::ct_eq` 比较。

### 9. 压缩方法数量、密钥共享与证书压缩重复检查

原文件 `rustls/src/server/tls13.rs` L138-178：
```rust
        pub(in crate::server) fn handle_client_hello(
            mut self,
            cx: &mut ServerContext<'_>,
            server_key: ActiveCertifiedKey<'_>,
            chm: &Message<'_>,
            client_hello: &ClientHelloPayload,
            selected_kxg: &'static dyn SupportedKxGroup,
            mut sigschemes_ext: Vec<SignatureScheme>,
        ) -> hs::NextStateOrError<'static> {
            if client_hello.compression_methods.len() != 1 {
                return Err(cx.common.send_fatal_alert(
                    AlertDescription::IllegalParameter,
                    PeerMisbehaved::OfferedIncorrectCompressions,
                ));
            }

            sigschemes_ext.retain(SignatureScheme::supported_in_tls13);

            let shares_ext = client_hello
                .key_shares
                .as_ref()
                .ok_or_else(|| {
                    cx.common.send_fatal_alert(
                        AlertDescription::HandshakeFailure,
                        PeerIncompatible::KeyShareExtensionRequired,
                    )
                })?;

            if client_hello.has_keyshare_extension_with_duplicates() {
                return Err(cx.common.send_fatal_alert(
                    AlertDescription::IllegalParameter,
                    PeerMisbehaved::OfferedDuplicateKeyShares,
                ));
            }

            if client_hello.has_certificate_compression_extension_with_duplicates() {
                return Err(cx.common.send_fatal_alert(
                    AlertDescription::IllegalParameter,
                    PeerMisbehaved::OfferedDuplicateCertificateCompressions,
                ));
            }
```

`handle_client_hello` 要求压缩方法恰好一个，否则发送 `IllegalParameter` 与 `OfferedIncorrectCompressions`；签名方案列表只保留 `supported_in_tls13`；缺少 `key_share` 扩展发送 `HandshakeFailure` 与 `KeyShareExtensionRequired`；重复密钥共享返回 `OfferedDuplicateKeyShares`，重复证书压缩算法返回 `OfferedDuplicateCertificateCompressions`。

### 10. 第二次 ClientHello 的 early_data、HRR 与丢弃状态

原文件 `rustls/src/server/tls13.rs` L192-255：
```rust
            let early_data_requested = client_hello
                .early_data_request
                .is_some();

            // EarlyData extension is illegal in second ClientHello
            if self.previous_hello.is_some() && early_data_requested {
                return Err({
                    cx.common.send_fatal_alert(
                        AlertDescription::IllegalParameter,
                        PeerMisbehaved::EarlyDataAttemptedInSecondClientHello,
                    )
                });
            }

            // See if there is a KeyShare for the selected kx group.
            let chosen_share_and_kxg = shares_ext.iter().find_map(|share| {
                (share.group == selected_kxg.name()).then_some((share, selected_kxg))
            });

            let Some(chosen_share_and_kxg) = chosen_share_and_kxg else {
                // We don't have a suitable key share.  Send a HelloRetryRequest
                // for the mutually_preferred_group.
                self.transcript.add_message(chm);

                if self.previous_hello.is_some() {
                    return Err(cx.common.send_fatal_alert(
                        AlertDescription::IllegalParameter,
                        PeerMisbehaved::RefusedToFollowHelloRetryRequest,
                    ));
                }

                emit_hello_retry_request(
                    &mut self.transcript,
                    self.suite,
                    client_hello.session_id,
                    cx.common,
                    selected_kxg.name(),
                );
                emit_fake_ccs(cx.common);

                let skip_early_data = max_early_data_size(self.config.max_early_data_size);

                let next = Box::new(hs::ExpectClientHello {
                    config: self.config,
                    transcript: HandshakeHashOrBuffer::Hash(self.transcript),
                    #[cfg(feature = "tls12")]
                    session_id: SessionId::empty(),
                    #[cfg(feature = "tls12")]
                    using_ems: false,
                    previous_hello: Some(PreviousClientHello {
                        suite: self.suite.common.suite,
                    }),
                    send_tickets: self.send_tickets,
                    extra_exts: self.extra_exts,
                });

                return if early_data_requested {
                    Ok(Box::new(ExpectAndSkipRejectedEarlyData {
                        skip_data_left: skip_early_data,
                        next,
                    }))
                } else {
                    Ok(next)
                };
```

若客户端在 HRR 后的第二个 ClientHello 再带 early_data，返回 `EarlyDataAttemptedInSecondClientHello`。若没有与选中组匹配的 key share，则把当前 ClientHello 写入转录、检查是否已处于第二次 ClientHello（是则 `RefusedToFollowHelloRetryRequest`），发送 HRR 与伪 CCS，并在客户端曾请求 early_data 时转入 `ExpectAndSkipRejectedEarlyData`，其 `skip_data_left` 取 `max_early_data_size(config)`。

### 11. PSK 扩展、票据解密与 binder 不匹配

原文件 `rustls/src/server/tls13.rs` L258-322：
```rust
            let mut chosen_psk_index = None;
            let mut resumedata = None;

            if let Some(psk_offer) = &client_hello.preshared_key_offer {
                // "A client MUST provide a "psk_key_exchange_modes" extension if it
                //  offers a "pre_shared_key" extension. If clients offer
                //  "pre_shared_key" without a "psk_key_exchange_modes" extension,
                //  servers MUST abort the handshake." - RFC8446 4.2.9
                if client_hello
                    .preshared_key_modes
                    .is_none()
                {
                    return Err(cx.common.send_fatal_alert(
                        AlertDescription::MissingExtension,
                        PeerMisbehaved::MissingPskModesExtension,
                    ));
                }

                if psk_offer.binders.is_empty() {
                    return Err(cx.common.send_fatal_alert(
                        AlertDescription::DecodeError,
                        PeerMisbehaved::MissingBinderInPskExtension,
                    ));
                }

                if psk_offer.binders.len() != psk_offer.identities.len() {
                    return Err(cx.common.send_fatal_alert(
                        AlertDescription::IllegalParameter,
                        PeerMisbehaved::PskExtensionWithMismatchedIdsAndBinders,
                    ));
                }

                let now = self.config.current_time()?;

                for (i, psk_id) in psk_offer.identities.iter().enumerate() {
                    let maybe_resume_data = self
                        .attempt_tls13_ticket_decryption(&psk_id.identity.0)
                        .map(|resumedata| {
                            resumedata.set_freshness(psk_id.obfuscated_ticket_age, now)
                        })
                        .filter(|resumedata| {
                            hs::can_resume(self.suite.into(), &cx.data.sni, false, resumedata)
                        });

                    let Some(resume) = maybe_resume_data else {
                        continue;
                    };

                    if !self.check_binder(
                        self.suite,
                        chm,
                        &resume.master_secret.0,
                        psk_offer.binders[i].as_ref(),
                    ) {
                        return Err(cx.common.send_fatal_alert(
                            AlertDescription::DecryptError,
                            PeerMisbehaved::IncorrectBinder,
                        ));
                    }

                    chosen_psk_index = Some(i);
                    resumedata = Some(resume);
                    break;
                }
            }
```

处理 `pre_shared_key` 时先要求存在 `psk_key_exchange_modes`（否则 `MissingExtension` 与 `MissingPskModesExtension`），binder 列表为空返回 `DecodeError` 与 `MissingBinderInPskExtension`，binder 与 identity 数量不等返回 `PskExtensionWithMismatchedIdsAndBinders`。服务端逐个 identity 尝试 `ticketer` 或 `session_storage` 解密，应用 `set_freshness` 与 `can_resume` 过滤；找到可用票据后校验 binder，不匹配返回 `DecryptError` 与 `IncorrectBinder`，匹配则记录索引与恢复数据并停止。

### 12. 恢复数据、完整握手标记与服务端握手消息发送

原文件 `rustls/src/server/tls13.rs` L353-385：
```rust
            if let Some(resume) = &resumedata {
                cx.data.received_resumption_data = Some(resume.application_data.0.clone());
                cx.common
                    .peer_certificates
                    .clone_from(&resume.client_cert_chain);
            }

            let full_handshake = resumedata.is_none();
            self.transcript.add_message(chm);
            let key_schedule = emit_server_hello(
                &mut self.transcript,
                &self.randoms,
                self.suite,
                cx,
                &client_hello.session_id,
                chosen_share_and_kxg,
                chosen_psk_index,
                resumedata
                    .as_ref()
                    .map(|x| &x.master_secret.0[..]),
                &self.config,
            )?;
            if !self.previous_hello.is_some() {
                emit_fake_ccs(cx.common);
            }

            if full_handshake {
                cx.common
                    .handshake_kind
                    .get_or_insert(HandshakeKind::Full);
            } else {
                cx.common.handshake_kind = Some(HandshakeKind::Resumed);
            }
```

若恢复成功，服务端把 `resume.application_data` 复制到 `received_resumption_data`，并用票据中的 `client_cert_chain` 更新对端证书链；`full_handshake` 由 `resumedata.is_none()` 决定，并相应设置 `HandshakeKind::Full` 或 `Resumed`。随后 `emit_server_hello` 写入转录并派生握手密钥，首次 ClientHello 时发送伪 CCS。

### 13. 客户端认证、early_data 决策与 0.5-RTT 条件

原文件 `rustls/src/server/tls13.rs` L401-460：
```rust
            let doing_client_auth = if full_handshake {
                let client_auth = emit_certificate_req_tls13(&mut flight, &self.config)?;

                if let Some(compressor) = cert_compressor {
                    emit_compressed_certificate_tls13(
                        &mut flight,
                        &self.config,
                        server_key.get_cert(),
                        ocsp_response,
                        compressor,
                    );
                } else {
                    emit_certificate_tls13(&mut flight, server_key.get_cert(), ocsp_response);
                }
                emit_certificate_verify_tls13(
                    &mut flight,
                    cx.common,
                    server_key.get_key(),
                    &sigschemes_ext,
                )?;
                client_auth
            } else {
                false
            };

            // If we're not doing early data, then the next messages we receive
            // are encrypted with the handshake keys.
            match doing_early_data {
                EarlyDataDecision::Disabled => {
                    key_schedule.set_handshake_decrypter(None, cx.common);
                    cx.data.early_data.reject();
                }
                EarlyDataDecision::RequestedButRejected => {
                    debug!(
                        "Client requested early_data, but not accepted: switching to handshake keys with trial decryption"
                    );
                    key_schedule.set_handshake_decrypter(
                        Some(max_early_data_size(self.config.max_early_data_size)),
                        cx.common,
                    );
                    cx.data.early_data.reject();
                }
                EarlyDataDecision::Accepted => {
                    cx.data
                        .early_data
                        .accept(self.config.max_early_data_size as usize);
                }
            }

            cx.common.check_aligned_handshake()?;
            let key_schedule_traffic =
                emit_finished_tls13(flight, &self.randoms, cx, key_schedule, &self.config);

            if !doing_client_auth && self.config.send_half_rtt_data {
                // Application data can be sent immediately after Finished, in one
                // flight.  However, if client auth is enabled, we don't want to send
                // application data to an unauthenticated peer.
                cx.common
                    .start_outgoing_traffic(&mut cx.sendable_plaintext);
            }
```

仅在完整握手时发送 CertificateRequest、证书（可压缩）与 CertificateVerify，并把是否请求客户端认证存入 `doing_client_auth`。`doing_early_data` 的三种结果分别处理：`Disabled` 切回握手密钥并拒绝 early data；`RequestedButRejected` 以 `Some(max_early_data_size)` 设置握手解密器并允许尝试解密；`Accepted` 接受并记录上限。只有未启用客户端认证且 `send_half_rtt_data` 为 true 时，才在 Finished 之后立即启动出站应用流量。

## 四、WebPKI 证书链、主机名、签名与错误映射

### 14. WebPkiSupportedAlgorithms 的映射语义

原文件 `rustls/src/webpki/verify.rs` L56-104：
```rust
/// Describes which `webpki` signature verification algorithms are supported and
/// how they map to TLS [`SignatureScheme`]s.
#[derive(Clone, Copy)]
#[allow(unreachable_pub)]
pub struct WebPkiSupportedAlgorithms {
    /// A list of all supported signature verification algorithms.
    ///
    /// Used for verifying certificate chains.
    ///
    /// The order of this list is not significant.
    pub all: &'static [&'static dyn SignatureVerificationAlgorithm],

    /// A mapping from TLS `SignatureScheme`s to matching webpki signature verification algorithms.
    ///
    /// This is one (`SignatureScheme`) to many ([`SignatureVerificationAlgorithm`]) because
    /// (depending on the protocol version) there is not necessary a 1-to-1 mapping.
    ///
    /// For TLS1.2, all `SignatureVerificationAlgorithm`s are tried in sequence.
    ///
    /// For TLS1.3, only the first is tried.
    ///
    /// The supported schemes in this mapping is communicated to the peer and the order is significant.
    /// The first mapping is our highest preference.
    pub mapping: &'static [(
        SignatureScheme,
        &'static [&'static dyn SignatureVerificationAlgorithm],
    )],
}

impl WebPkiSupportedAlgorithms {
    /// Return all the `scheme` items in `mapping`, maintaining order.
    pub fn supported_schemes(&self) -> Vec<SignatureScheme> {
        self.mapping
            .iter()
            .map(|item| item.0)
            .collect()
    }

    /// Return the first item in `mapping` that matches `scheme`.
    fn convert_scheme(
        &self,
        scheme: SignatureScheme,
    ) -> Result<&[&'static dyn SignatureVerificationAlgorithm], Error> {
        self.mapping
            .iter()
            .filter_map(|item| if item.0 == scheme { Some(item.1) } else { None })
            .next()
            .ok_or_else(|| PeerMisbehaved::SignedHandshakeWithUnadvertisedSigScheme.into())
    }
```

`WebPkiSupportedAlgorithms` 分别保存用于证书链验证的 `all` 与把 TLS `SignatureScheme` 映射到验证算法的 `mapping`。注释明确 TLS1.2 会依次尝试映射中的所有算法，TLS1.3 只尝试第一个，且映射顺序就是发给对端的签名方案偏好顺序；`convert_scheme` 找不到方案时返回 `SignedHandshakeWithUnadvertisedSigScheme`。

### 15. TLS1.2/TLS1.3 握手签名验证差异

原文件 `rustls/src/webpki/verify.rs` L155-209：
```rust
pub fn verify_tls12_signature(
    message: &[u8],
    cert: &CertificateDer<'_>,
    dss: &DigitallySignedStruct,
    supported_schemes: &WebPkiSupportedAlgorithms,
) -> Result<HandshakeSignatureValid, Error> {
    if dss.scheme.algorithm().is_none() {
        return Err(PeerMisbehaved::SignedHandshakeWithUnadvertisedSigScheme.into());
    }

    let possible_algs = supported_schemes.convert_scheme(dss.scheme)?;
    let cert = webpki::EndEntityCert::try_from(cert).map_err(pki_error)?;

    let mut error = None;
    for alg in possible_algs {
        match cert.verify_signature(*alg, message, dss.signature()) {
            Err(err @ webpki::Error::UnsupportedSignatureAlgorithmForPublicKeyContext(_)) => {
                error = Some(err);
                continue;
            }
            Err(e) => return Err(pki_error(e)),
            Ok(()) => return Ok(HandshakeSignatureValid::assertion()),
        }
    }

    #[allow(deprecated)] // The `unwrap_or()` should be statically unreachable
    Err(pki_error(error.unwrap_or(
        webpki::Error::UnsupportedSignatureAlgorithmForPublicKey,
    )))
}

/// Verify a message signature using the `cert` public key and the first TLS 1.3 compatible
/// supported scheme.
///
/// This function verifies the `dss` signature over `message` using the subject public key from
/// `cert`. Unlike [verify_tls12_signature], this function only tries the first matching scheme. See
/// [WebPkiSupportedAlgorithms::mapping] for more information.
pub fn verify_tls13_signature(
    msg: &[u8],
    cert: &CertificateDer<'_>,
    dss: &DigitallySignedStruct,
    supported_schemes: &WebPkiSupportedAlgorithms,
) -> Result<HandshakeSignatureValid, Error> {
    if !dss.scheme.supported_in_tls13() {
        return Err(PeerMisbehaved::SignedHandshakeWithUnadvertisedSigScheme.into());
    }

    let alg = supported_schemes.convert_scheme(dss.scheme)?[0];

    let cert = webpki::EndEntityCert::try_from(cert).map_err(pki_error)?;

    cert.verify_signature(alg, msg, dss.signature())
        .map_err(pki_error)
        .map(|_| HandshakeSignatureValid::assertion())
}
```

`verify_tls12_signature` 先拒绝无算法映射的方案，再对映射中的候选算法循环尝试，遇到 `UnsupportedSignatureAlgorithmForPublicKeyContext` 时继续下一个，其他错误立即返回，全部失败返回最后一个错误。`verify_tls13_signature` 先检查 `dss.scheme.supported_in_tls13()`，只取 `convert_scheme(...)[0]` 调用证书验签，不进行候选回退。

### 16. 信任锚链验证与 server_auth 用途

原文件 `rustls/src/webpki/verify.rs` L245-266：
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

`verify_server_cert_signed_by_trust_anchor_impl` 调用 `cert.0.verify_for_usage`，固定传入 `webpki::KeyUsage::server_auth()`，把信任锚切片、中间证书、当前时间、可选 CRL 吊销参数与最后一项 `None` 一并交给 webpki；成功返回 `Ok(())`，失败经 `pki_error` 映射为 rustls 的 `Error`。

### 17. WebPkiServerVerifier 默认吊销策略

原文件 `rustls/src/webpki/server_verifier.rs` L34-47：
```rust
impl ServerCertVerifierBuilder {
    pub(crate) fn new(
        roots: Arc<RootCertStore>,
        supported_algs: WebPkiSupportedAlgorithms,
    ) -> Self {
        Self {
            roots,
            crls: Vec::new(),
            revocation_check_depth: RevocationCheckDepth::Chain,
            unknown_revocation_policy: UnknownStatusPolicy::Deny,
            revocation_expiration_policy: ExpirationPolicy::Ignore,
            supported_algs,
        }
    }
```

构建器默认 `crls` 为空、`revocation_check_depth` 为 `RevocationCheckDepth::Chain`、`unknown_revocation_policy` 为 `UnknownStatusPolicy::Deny`、`revocation_expiration_policy` 为 `ExpirationPolicy::Ignore`。也就是说未提供 CRL 时不做吊销检查，一旦提供 CRL，默认检查整条链且把未知状态视为拒绝，但默认不强制 CRL 过期时间。

### 18. 构建阶段拒绝空信任锚

原文件 `rustls/src/webpki/server_verifier.rs` L114-128：
```rust
    pub fn build(self) -> Result<Arc<WebPkiServerVerifier>, VerifierBuilderError> {
        if self.roots.is_empty() {
            return Err(VerifierBuilderError::NoRootAnchors);
        }

        Ok(WebPkiServerVerifier::new(
            self.roots,
            parse_crls(self.crls)?,
            self.revocation_check_depth,
            self.unknown_revocation_policy,
            self.revocation_expiration_policy,
            self.supported_algs,
        )
        .into())
    }
```

`ServerCertVerifierBuilder::build` 在 `roots.is_empty()` 时返回 `VerifierBuilderError::NoRootAnchors`；否则解析 CRL 列表构造 `WebPkiServerVerifier`。因此使用默认 WebPKI 验证器时，空的 `RootCertStore` 无法在构建阶段被静默接受。

### 19. verify_server_cert：链、CRL、OCSP 日志与主机名

原文件 `rustls/src/webpki/server_verifier.rs` L236-282：
```rust
    fn verify_server_cert(
        &self,
        end_entity: &CertificateDer<'_>,
        intermediates: &[CertificateDer<'_>],
        server_name: &ServerName<'_>,
        ocsp_response: &[u8],
        now: UnixTime,
    ) -> Result<ServerCertVerified, Error> {
        let cert = ParsedCertificate::try_from(end_entity)?;

        let crl_refs = self.crls.iter().collect::<Vec<_>>();

        let revocation = if self.crls.is_empty() {
            None
        } else {
            // Note: unwrap here is safe because RevocationOptionsBuilder only errors when given
            //       empty CRLs.
            Some(
                webpki::RevocationOptionsBuilder::new(crl_refs.as_slice())
                    // Note: safe to unwrap here - new is only fallible if no CRLs are provided
                    //       and we verify this above.
                    .unwrap()
                    .with_depth(self.revocation_check_depth)
                    .with_status_policy(self.unknown_revocation_policy)
                    .with_expiration_policy(self.revocation_expiration_policy)
                    .build(),
            )
        };

        // Note: we use the crate-internal `_impl` fn here in order to provide revocation
        // checking information, if applicable.
        verify_server_cert_signed_by_trust_anchor_impl(
            &cert,
            &self.roots,
            intermediates,
            revocation,
            now,
            self.supported.all,
        )?;

        if !ocsp_response.is_empty() {
            trace!("Unvalidated OCSP response: {:?}", ocsp_response.to_vec());
        }

        verify_server_name(&cert, server_name)?;
        Ok(ServerCertVerified::assertion())
    }
```

`verify_server_cert` 先把终端证书解析为 `ParsedCertificate`；若配置了 CRL，则以 `RevocationOptionsBuilder` 设置检查深度、未知状态策略与过期策略；随后执行 `verify_server_cert_signed_by_trust_anchor_impl`。非空 OCSP 响应只记录 `Unvalidated OCSP response` trace 日志，并不在此验证；最后调用 `verify_server_name` 核对主机名并返回 `ServerCertVerified::assertion()`。

### 20. WebPkiClientVerifier 的认证策略与 client_auth 用途

原文件 `rustls/src/webpki/client_verifier.rs` L348-401：
```rust
impl ClientCertVerifier for WebPkiClientVerifier {
    fn offer_client_auth(&self) -> bool {
        true
    }

    fn client_auth_mandatory(&self) -> bool {
        match self.anonymous_policy {
            AnonymousClientPolicy::Allow => false,
            AnonymousClientPolicy::Deny => true,
        }
    }

    fn root_hint_subjects(&self) -> &[DistinguishedName] {
        &self.root_hint_subjects
    }

    fn verify_client_cert(
        &self,
        end_entity: &CertificateDer<'_>,
        intermediates: &[CertificateDer<'_>],
        now: UnixTime,
    ) -> Result<ClientCertVerified, Error> {
        let cert = ParsedCertificate::try_from(end_entity)?;

        let crl_refs = self.crls.iter().collect::<Vec<_>>();

        let revocation = if self.crls.is_empty() {
            None
        } else {
            Some(
                webpki::RevocationOptionsBuilder::new(&crl_refs)
                    // Note: safe to unwrap here - new is only fallible if no CRLs are provided
                    //       and we verify this above.
                    .unwrap()
                    .with_depth(self.revocation_check_depth)
                    .with_status_policy(self.unknown_revocation_policy)
                    .with_expiration_policy(self.revocation_expiration_policy)
                    .build(),
            )
        };

        cert.0
            .verify_for_usage(
                self.supported_algs.all,
                &self.roots.roots,
                intermediates,
                now,
                webpki::KeyUsage::client_auth(),
                revocation,
                None,
            )
            .map_err(pki_error)
            .map(|_| ClientCertVerified::assertion())
    }
```

`WebPkiClientVerifier` 的 `offer_client_auth` 恒为 true，`client_auth_mandatory` 由 `AnonymousClientPolicy::Allow/Deny` 决定；`verify_client_cert` 解析终端证书、按需构造 CRL 参数，再以 `webpki::KeyUsage::client_auth()` 调用 `verify_for_usage`，失败经 `pki_error` 映射，成功返回 `ClientCertVerified::assertion()`。

### 21. pki_error 对证书与吊销错误的映射

原文件 `rustls/src/webpki/mod.rs` L59-104：
```rust
fn pki_error(error: webpki::Error) -> Error {
    use webpki::Error::*;
    match error {
        BadDer | BadDerTime | TrailingData(_) => CertificateError::BadEncoding.into(),
        CertNotValidYet { time, not_before } => {
            CertificateError::NotValidYetContext { time, not_before }.into()
        }
        CertExpired { time, not_after } => {
            CertificateError::ExpiredContext { time, not_after }.into()
        }
        InvalidCertValidity => CertificateError::Expired.into(),
        UnknownIssuer => CertificateError::UnknownIssuer.into(),
        CertNotValidForName(InvalidNameContext {
            expected,
            presented,
        }) => CertificateError::NotValidForNameContext {
            expected,
            presented,
        }
        .into(),
        CertRevoked => CertificateError::Revoked.into(),
        UnknownRevocationStatus => CertificateError::UnknownRevocationStatus.into(),
        CrlExpired { time, next_update } => {
            CertificateError::ExpiredRevocationListContext { time, next_update }.into()
        }
        IssuerNotCrlSigner => CertRevocationListError::IssuerInvalidForCrl.into(),

        InvalidSignatureForPublicKey => CertificateError::BadSignature.into(),
        #[allow(deprecated)]
        UnsupportedSignatureAlgorithm | UnsupportedSignatureAlgorithmForPublicKey => {
            CertificateError::UnsupportedSignatureAlgorithm.into()
        }
        UnsupportedSignatureAlgorithmContext(cx) => {
            CertificateError::UnsupportedSignatureAlgorithmContext {
                signature_algorithm_id: cx.signature_algorithm_id,
                supported_algorithms: cx.supported_algorithms,
            }
            .into()
        }
        UnsupportedSignatureAlgorithmForPublicKeyContext(cx) => {
            CertificateError::UnsupportedSignatureAlgorithmForPublicKeyContext {
                signature_algorithm_id: cx.signature_algorithm_id,
                public_key_algorithm_id: cx.public_key_algorithm_id,
            }
            .into()
        }
```

`pki_error` 把 `BadDer`/`BadDerTime`/`TrailingData` 归为 `CertificateError::BadEncoding`；把 `CertNotValidYet` 与 `CertExpired` 映射到带时间上下文的变体，`InvalidCertValidity` 映射为 `Expired`；未知签发者、名称不匹配、已吊销、未知吊销状态、CRL 过期分别映射为对应证书错误；签名算法不支持按是否带上下文区分，未被显式匹配的错误落入 `CertificateError::Other`。

## 五、验证能力标记与关闭客户端认证

### 22. 不可伪造的验证能力标记类型

原文件 `rustls/src/verify.rs` L12-64：
```rust
// Marker types.  These are used to bind the fact some verification
// (certificate chain or handshake signature) has taken place into
// protocol states.  We use this to have the compiler check that there
// are no 'goto fail'-style elisions of important checks before we
// reach the traffic stage.
//
// These types are public, but cannot be directly constructed.  This
// means their origins can be precisely determined by looking
// for their `assertion` constructors.

/// Zero-sized marker type representing verification of a signature.
#[derive(Debug)]
pub struct HandshakeSignatureValid(());

impl HandshakeSignatureValid {
    /// Make a `HandshakeSignatureValid`
    pub fn assertion() -> Self {
        Self(())
    }
}

#[derive(Debug)]
pub(crate) struct FinishedMessageVerified(());

impl FinishedMessageVerified {
    pub(crate) fn assertion() -> Self {
        Self(())
    }
}

/// Zero-sized marker type representing verification of a server cert chain.
#[allow(unreachable_pub)]
#[derive(Debug)]
pub struct ServerCertVerified(());

#[allow(unreachable_pub)]
impl ServerCertVerified {
    /// Make a `ServerCertVerified`
    pub fn assertion() -> Self {
        Self(())
    }
}

/// Zero-sized marker type representing verification of a client cert chain.
#[derive(Debug)]
pub struct ClientCertVerified(());

impl ClientCertVerified {
    /// Make a `ClientCertVerified`
    pub fn assertion() -> Self {
        Self(())
    }
}
```

模块注释说明这些零大小标记把“证书链或握手签名已验证”的事实绑定到协议状态中，使编译器阻止 `goto fail` 式跳过验证。`HandshakeSignatureValid`、`FinishedMessageVerified`、`ServerCertVerified` 与 `ClientCertVerified` 的字段均为私有单元，只能通过各自的 `assertion()` 构造，注释指出审查者可据此追踪所有构造点。

### 23. NoClientAuth 关闭客户端认证

原文件 `rustls/src/verify.rs` L277-325：
```rust
/// Turns off client authentication.
///
/// In contrast to using
/// `WebPkiClientVerifier::builder(roots).allow_unauthenticated().build()`, the `NoClientAuth`
/// `ClientCertVerifier` will not offer client authentication at all, vs offering but not
/// requiring it.
#[derive(Debug)]
pub struct NoClientAuth;

impl ClientCertVerifier for NoClientAuth {
    fn offer_client_auth(&self) -> bool {
        false
    }

    fn root_hint_subjects(&self) -> &[DistinguishedName] {
        unimplemented!();
    }

    fn verify_client_cert(
        &self,
        _end_entity: &CertificateDer<'_>,
        _intermediates: &[CertificateDer<'_>],
        _now: UnixTime,
    ) -> Result<ClientCertVerified, Error> {
        unimplemented!();
    }

    fn verify_tls12_signature(
        &self,
        _message: &[u8],
        _cert: &CertificateDer<'_>,
        _dss: &DigitallySignedStruct,
    ) -> Result<HandshakeSignatureValid, Error> {
        unimplemented!();
    }

    fn verify_tls13_signature(
        &self,
        _message: &[u8],
        _cert: &CertificateDer<'_>,
        _dss: &DigitallySignedStruct,
    ) -> Result<HandshakeSignatureValid, Error> {
        unimplemented!();
    }

    fn supported_verify_schemes(&self) -> Vec<SignatureScheme> {
        unimplemented!();
    }
}
```

`NoClientAuth` 是关闭客户端认证的验证器：`offer_client_auth` 返回 false，从而服务端不发送 CertificateRequest；其余必须实现的方法使用 `unimplemented!()`，因为在未提供客户端认证时协议状态机不应调用它们。注释强调它与 `allow_unauthenticated()` 的差别：前者不提供认证，后者提供但不强制。
