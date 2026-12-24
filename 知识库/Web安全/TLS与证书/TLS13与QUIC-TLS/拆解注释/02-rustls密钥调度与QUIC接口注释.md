# 拆解注释 02：rustls TLS 1.3 密钥调度与 QUIC 接口

依据固定标签 `v/0.23.49`（提交 `b2228364e2f5165f81be82d9d1e8f871a22cf190`，归档根 `上游原文/rustls/`）的 `rustls/src/tls13/key_schedule.rs` 与 `rustls/src/quic.rs`。以下为静态阅读摘录，未编译或运行 rustls；行号指归档原文件。

## 1. Early Secret 与 0-RTT 密钥（`key_schedule.rs` L49-79）

```text
// 原文件 tls13/key_schedule.rs L49-79（节选）
    pub(crate) fn client_early_traffic_secret(
        &self,
        hs_hash: &hash::Output,
        key_log: &dyn KeyLog,
        client_random: &[u8; 32],
        common: &mut CommonState,
    ) {
        let client_early_traffic_secret = self.ks.derive_logged_secret(
            SecretKind::ClientEarlyTrafficSecret,
            hs_hash.as_ref(),
            key_log,
            client_random,
        );

        match common.side {
            Side::Client => self
                .ks
                .set_encrypter(&client_early_traffic_secret, common),
            Side::Server => self
                .ks
                .set_decrypter(&client_early_traffic_secret, common),
        }

        if common.is_quic() {
            // If 0-RTT should be rejected, this will be clobbered by ExtensionProcessing
            // before the application can see.
            common.quic.early_secret = Some(client_early_traffic_secret);
        }
    }
```

注释要点：`derive_logged_secret` 以 `SecretKind::ClientEarlyTrafficSecret` 选择 `c e traffic` 标签与转录哈希，传入 `hs_hash` 即 `Transcript-Hash(ClientHello)`；客户端立即安装 early 写密钥，服务端安装 early 读密钥。QUIC 模式下把 early secret 缓存在 `common.quic.early_secret`，注释提醒若 0-RTT 被拒绝，`ExtensionProcessing` 会在应用读取前覆盖该值，说明**应用不能只凭曾经生成 early secret 判断 0-RTT 已被接受**，必须看握手结束后的 `is_early_data_accepted()`。TLS 记录层不进入该分支时 `common.is_quic()` 为 false，early secret 不写入 QUIC 结构。

## 2. Handshake Secret 与应用流量密钥（`key_schedule.rs` L132-260、L375-415）

```text
// 原文件 tls13/key_schedule.rs L132-140（节选）
    pub(crate) fn into_handshake(
        mut self,
        shared_secret: SharedSecret,
    ) -> KeyScheduleHandshakeStart {
        self.ks
...
// 原文件 tls13/key_schedule.rs L226-250（节选）
    pub(crate) fn into_handshake(
...
            SecretKind::ClientHandshakeTrafficSecret,
...
            SecretKind::ServerHandshakeTrafficSecret,
...
// 原文件 tls13/key_schedule.rs L375-415（节选）
            SecretKind::ClientApplicationTrafficSecret,
            SecretKind::ServerApplicationTrafficSecret,
            SecretKind::ExporterMasterSecret,
```

注释要点：`KeySchedulePreHandshake` 由 Early Secret 进入 `into_handshake(shared_secret)`，把 `(EC)DHE` 共享秘密作为 `HKDF-Extract` 的 IkM 派生 Handshake Secret；随后按 `SecretKind` 选择 `c hs traffic`/`s hs traffic` 与 `c ap traffic`/`s ap traffic`，并在 L415 派生 `ResumptionMasterSecret`。`derive()`（L693-712）与 `derive_for_empty_hash()`（L728-735）的区别在于是否使用完整握手转录哈希：binder key、derived secret 使用空哈希，traffic secret 使用对应阶段转录哈希；注释行 L724-727 明确列出仅三类 SecretKind 适合空哈希，误用会导致密钥标签/上下文不匹配。

## 3. 应用流量密钥更新（`key_schedule.rs` L547-570）

```text
// 原文件 tls13/key_schedule.rs L547-556（节选）
    pub(crate) fn next_application_traffic_secret(&mut self, side: Side) -> OkmBlock {
```

注释要点：`next_application_traffic_secret` 以 `traffic upd` 标签推进当前应用流量 secret；TLS 1.3（RFC 8446 第 7.2 节）与 QUIC（RFC 9001 第 6 章）的密钥更新都复用该派生，但 QUIC 的 key phase 位与包号空间由 QUIC 层维护，rustls 只负责给出新 secret；调用方必须在新旧密钥切换期间保留旧接收密钥处理乱序包。

## 4. QUIC 握手消息与包号空间对齐（`quic.rs` L391-422）

```text
// 原文件 quic.rs L397-422（节选）
        pub fn read_hs_in_space(&mut self, plaintext: &[u8], space: Space) -> Result<(), Error> {
            if space != self.space {
                // Changing the packet number space must not split a handshake message.
                if !self.core.hs_deframer.is_aligned() {
                    if let Err(err) = &self.core.state {
                        return Err(err.clone());
                    }

                    let err = self.core.common_state.send_fatal_alert(
                        AlertDescription::UnexpectedMessage,
                        PeerMisbehaved::KeyEpochWithPendingFragment,
                    );
                    self.core.state = Err(err.clone());
                    return Err(err);
                }
                self.space = space;
            }

            #[allow(deprecated)]
            self.read_hs(plaintext)
        }
```

注释要点：`Space` 表示包号空间（Initial/Handshake/Application）；当调用方传入不同空间的数据而当前握手消息尚未对齐（`hs_deframer.is_aligned()` 为 false）时，rustls 发送 `AlertDescription::UnexpectedMessage` 致命告警并返回错误，而不是把半条消息拼到新空间。这对应 RFC 9001 第 4 章“TLS 握手消息不得跨加密级别”的要求；旧 API `read_hs` 在 L424-431 标记为 deprecated（0.23.47 起），不再检查空间。检测实现若自己拆 QUIC 包，应按空间调用新接口并检查 `alert()`。

## 5. `write_hs` 的密钥切换信号（`quic.rs` L452-468、L513-541）

```text
// 原文件 quic.rs L513-537（节选）
    pub(crate) fn write_hs(&mut self, buf: &mut Vec<u8>) -> Option<KeyChange> {
        while let Some((_, msg)) = self.hs_queue.pop_front() {
            buf.extend_from_slice(&msg);
            if let Some(&(true, _)) = self.hs_queue.front() {
                if self.hs_secrets.is_some() {
                    // Allow the caller to switch keys before proceeding.
                    break;
                }
            }
        }

        if let Some(secrets) = self.hs_secrets.take() {
            return Some(KeyChange::Handshake {
                keys: Keys::new(&secrets),
            });
        }

        if let Some(mut secrets) = self.traffic_secrets.take() {
            if !self.returned_traffic_keys {
                self.returned_traffic_keys = true;
                let keys = Keys::new(&secrets);
                secrets.update();
                return Some(KeyChange::OneRtt {
                    keys,
                    next: secrets,
                });
            }
        }

        None
    }
```

注释要点：`write_hs` 把已排队握手消息写入 `buf`；当队首下一条是“需要切换密钥后再继续”（`hs_queue` 的标记）且 `hs_secrets` 已就绪时提前中断，让调用方先安装 Handshake 密钥。首次返回 `KeyChange::Handshake` 后取走 `traffic_secrets`，用 `Keys::new` 生成本轮 1-RTT 密钥并 `secrets.update()` 预生成下一轮 secret 放入 `next`，`returned_traffic_keys` 保证只返回一次 1-RTT `KeyChange`。调用方收到 `KeyChange` 必须立即切换后续包的加密级别，否则握手消息会被错误级别保护。

## 6. QUIC 构造、传输参数与 0-RTT 查询（`quic.rs` L194-232、L363-370）

```text
// 原文件 quic.rs L194-224（节选）
        pub fn new_with_alpn(
            config: Arc<ClientConfig>,
            quic_version: Version,
            name: ServerName<'static>,
            params: Vec<u8>,
            alpn_protocols: Vec<Vec<u8>>,
        ) -> Result<Self, Error> {
            config.check_quic()?;

            let exts = ClientExtensionsInput {
                transport_parameters: Some(match quic_version {
                    Version::V1Draft => TransportParameters::QuicDraft(Payload::new(params)),
                    Version::V1 | Version::V2 => TransportParameters::Quic(Payload::new(params)),
                }),
                ..ClientExtensionsInput::from_alpn(alpn_protocols)
            };

            let mut inner = ConnectionCore::for_client(config, name, exts, Protocol::Quic)?;
            inner.common_state.quic.version = quic_version;
            Ok(Self { inner: inner.into() })
        }
```

注释要点：构造前 `check_quic()` 校验配置（例如 TLS 1.2、不兼容的恢复/early data 配置会被拒绝，具体条件见实现）；QUIC 传输参数编码为 `TransportParameters` 扩展并放入 ClientHello，`Version::V1Draft` 与 `V1/V2` 使用不同编码类型以匹配版本；`Protocol::Quic` 让记录层不按 TLS 记录格式处理，改由 QUIC 层加解密。`quic_transport_parameters()`（L363-370）返回对端参数供 QUIC 栈校验；`is_early_data_accepted()`（L224-226）只在握手结束后可信。`export_keying_material` 注释（L132-142）说明导出在握手完成前会失败，QUIC 密钥更新不要依赖 early exporter。
