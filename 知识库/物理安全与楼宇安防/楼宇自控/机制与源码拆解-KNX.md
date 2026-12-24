# KNX 与 KNXnet/IP Secure 报文结构及 Device Authentication Code 拆解（R-DEEP-150）

## 1. 标题与范围

本文对应 `RED-HANDOFF.md` 的 R-DEEP-150，拆解 KNXnet/IP（UDP/TCP 3671）的报文头与服务族、cEMI 隧道/路由封装、KNX IP Secure 的 Secure Wrapper 与会话建立（Session Request/Response/Authenticate）、设备认证码（Device Authentication Code）与 ETS keyring 的派生方式，以及 hashcat 模式 `25900` 如何从截获的会话握手离线核对认证码。上游规范为 KNX Association 的 KNXnet/IP 系统规范与 ISO/IEC 22510:2019（收费标准），本文未归档规范全文；机制核对取自固定提交的 Wireshark 解析器、Calimero Core 实现与 hashcat 模块源码（行号均指本地归档文件）。适用范围为授权隔离仿真/自有 KNX 设备的离线抓包分析与密钥强度核对，不连接生产楼宇总线。证据状态：**静态摘录**。

## 2. KNXnet/IP 3671 报文头与服务族

Wireshark 在 [packet-knxip.c L43](上游原文/wireshark/epan/dissectors/packet-knxip.c#L43) 将 3671 标为 IANA 分配的 KNXnet/IP 端口（L44-L46 说明 3672 等非注册端口也常见）：

```c
#define KIP_DEFAULT_PORT_RANGE "3671" /* IANA-assigned (EIBnet aka KNXnet) */
#define KIP_HDR_LEN 6
```

- 6 字节报文头字段在显示过滤器中暴露为 `knxip.headerlength`、`knxip.version`、`knxip.service`、`knxip.totallength`（[packet-knxip.c L3908-L3913](上游原文/wireshark/epan/dissectors/packet-knxip.c#L3908-L3913)）。`knxip.service` 是 16 位服务标识，`knxip.totallength` 是整包长度。
- 服务族由高字节划分：[packet-knxip.c L55-L62](上游原文/wireshark/epan/dissectors/packet-knxip.c#L55-L62) 定义 Core `0x02`、Management `0x03`、Tunneling `0x04`、Routing `0x05`、Remote Logging `0x06`、Remote Diag/Config `0x07`、Object Server `0x08`、Security `0x09`。
- 常用服务码（[packet-knxip.c L68-L106](上游原文/wireshark/epan/dissectors/packet-knxip.c#L68-L106)）：Core 中发现用 `0x0201` Search Request / `0x0202` Search Response、描述用 `0x0203/0x0204`、连接管理用 `0x0205` Connect Request / `0x0206` Connect Response、状态与断连用 `0x0207-0x020A`，扩展发现用 `0x020B/0x020C`；Tunneling 用 `0x0420` Tunneling Request / `0x0421` Ack（`0x0422-0x0425` 为特性查询/设置）；Routing 用 `0x0530` Routing Indication、`0x0531` Lost Message、`0x0532` Busy、`0x0533` System Broadcast。这些服务与 cEMI 帧承载实际设备读写；只读核对应优先解析 Search/Description 与抓包中的 cEMI，不对总线发写请求。
- 名称映射示例（[packet-knxip.c L323-L355](上游原文/wireshark/epan/dissectors/packet-knxip.c#L323-L355)）包括 `Search Request`、`Connect Request`、`Secure Wrapper`、`Session Request`、`Session Response`、`Session Authenticate`。显示过滤可先用 `knxip.service` / `knxip.service.type` 统计服务分布，再展开 `knxip` 子树查看 cEMI 与安全字段。

## 3. KNX IP Secure：Secure Wrapper 与安全会话

KNX IP Secure 的服务码定义在 [packet-knxip.c L115-L122](上游原文/wireshark/epan/dissectors/packet-knxip.c#L115-L122)：

| 服务 | 服务码 | 作用 |
| --- | --- | --- |
| Secure Wrapper | `0x0950` | 封装并加密普通 KNXnet/IP 服务，附 MAC |
| Session Request | `0x0951` | 客户端发起安全会话并携带 ECDH 公钥 |
| Session Response | `0x0952` | 服务端返回会话号、服务端公钥与认证 MAC |
| Session Authenticate | `0x0953` | 客户端提交用户号与认证 MAC |
| Session Status | `0x0954` | 会话认证结果 |
| Timer Notify | `0x0955` | 时间同步/计时器通知 |

Wireshark 的 [packet-knxip.c L48](上游原文/wireshark/epan/dissectors/packet-knxip.c#L48) 给出曲线公钥长度 `ECDH_PUBLIC_VALUE_SIZE 32`；安全包装的解密与 CBC-MAC 验证在 [packet-knxip_decrypt.c L39-L142](上游原文/wireshark/epan/dissectors/packet-knxip_decrypt.c#L39-L142) 实现（AES-128 块加密、B0/Ctr0 构造与 CBC-MAC），支持从 keyring 读取组密钥/设备/接口密钥（结构体 L33-L37）。

Calimero Core 给出更完整的报文布局。`SecureConnection.newSecurePacket`（[SecureConnection.java L229-L255](上游原文/calimero-core/src/io/calimero/knxnetip/SecureConnection.java#L229-L255)）在 6 字节 KNXnet/IP 头之后依次写入：

```java
buffer.putShort((short) sessionId);          // 2 字节安全会话号
buffer.putShort((short) (seq >> 32));        // 6 字节发送序列号的高 16 位
buffer.putInt((int) seq);                    // 6 字节序列号的低 32 位
buffer.put(sno.array());                     // 6 字节设备序列号
buffer.putShort((short) msgTag);             // 2 字节消息标签
buffer.put(knxipPacket);                     // 内层 KNXnet/IP 报文
byte[] mac = cbcMac(buffer.array(), 0, buffer.position(), secretKey, secInfo);
buffer.put(mac);                             // 16 字节 MAC
```

`unwrap`（L257-L286）按 `hdrLength + 2 + 6 + 6 + 2 + hdrLength + macSize` 计算最小长度，读取 `sid/seq/sno/tag`，用 AES-CTR 流（`cipher`/`cipherStream`，L309-L337）解密载荷，再用 AES-CBC 计算 MAC 并比较（`cbcMacVerify`/`cbcMac`，L339-L380）。注释 L225-L228 说明：多播会话说 `session=0`，单播 `seq` 单调递增、多播 `seq` 为毫秒时间戳、单播 `msg tag` 为 0；这决定了重放检测必须结合 `sessionId`、`seq`、`serial number` 与设备时间窗口，而不能只看密文重复。

会话握手在 [SecureSessionUdp.java L108-L216](上游原文/calimero-core/src/io/calimero/knxnetip/SecureSessionUdp.java#L108-L216)：

- 客户端生成 ECDH 密钥对并发送 `Session Request`（L113-L128），服务端返回的 `Session Response` 长度只能是 `0x38` 或 `0x08`（L173-L174）。
- 读取 `sessionId` 与服务端公钥后，以 `keyAgreement` 生成共享密钥并派生会话密钥（L178-L187）。
- 若设备认证码为空（16 字节全 0），L189-L192 明确打印 `skipping device authentication ... (no device key)` 并跳过认证；否则用设备认证码解密响应中的 16 字节 MAC，构造 `16 字节零 || 0x00 || msgLen || 头 || sessionId || XOR(serverPublicKey, publicKey)` 并用 `cbcMacSimple` 比较（L194-L212），不匹配即抛出 `authentication failed for session response`。
- 随后发送 `Session Authenticate`（L218-L230 起），携带用户号与用户 MAC；用户密钥与设备认证码是两类独立凭据。

## 4. 设备认证码、用户密码与 ETS keyring

Calimero 的 `SecureConnection` 对两种口令使用同一 PBKDF2-HMAC-SHA256 流程，仅盐不同（[SecureConnection.java L182-L223](上游原文/calimero-core/src/io/calimero/knxnetip/SecureConnection.java#L182-L223)）：

```java
public static byte[] hashUserPassword(final char[] password) {
    final byte[] salt = "user-password.1.secure.ip.knx.org".getBytes(StandardCharsets.US_ASCII);
    return pbkdf2WithHmacSha256(password, salt);
}
public static byte[] hashDeviceAuthenticationPassword(final char[] password) {
    final byte[] salt = "device-authentication-code.1.secure.ip.knx.org".getBytes(StandardCharsets.US_ASCII);
    return pbkdf2WithHmacSha256(password, salt);
}
```

`pbkdf2WithHmacSha256`（L201-L223）把 `0x20-0x7E` 之外的字符替换为 `?`，迭代 `65_536` 次，输出 16 字节（`16 * 8` 位），并在 `finally` 清空 `password` 数组。`module_25900.c L100-L105` 注释说明 ETS 5 对派生设备认证码的密码上限是 20 个 ASCII 字符，与哈希模式 `module_pw_max = 20` 一致。

ETS keyring 解析在 [Keyring.java L173-L185](上游原文/calimero-core/src/io/calimero/secure/Keyring.java#L173-L185)：接口项先解密接口用户密码并用 `hashUserPassword` 派生 `userKey`，再解密设备认证密码并调用 `hashDeviceAuthenticationPassword` 得到 `deviceAuthCode`。keyring 自身密码的盐为 `1.keyring.ets.knx.org`（L386），同样走 PBKDF2-HMAC-SHA256（L756-L817 中的 `hashKeyringPwd` 与 `pbkdf2WithHmacSha256`），条目解密使用 AES-128-CBC 无填充（`aes128Cbc` L777-L786）。因此泄露 ETS keyring 且弱口令可离线爆破时，影响同时覆盖用户密码与设备认证码；检测上需把 keyring 文件访问、导出与复制纳入审计。

## 5. hashcat 25900（KNX IP Secure Device Authentication Code）

`module_25900.c`（[module_25900.c L40-L62](上游原文/hashcat/src/modules/module_25900.c#L40-L62)）声明：

- `HASH_NAME = "KNX IP Secure - Device Authentication Code"`、`KERN_TYPE = 25900`；
- 签名 `$knx-ip-secure-device-authentication-code$`；
- 固定盐 `device-authentication-code.1.secure.ip.knx.org`、迭代 `65536`；
- 注释指向 ISO 22510:2019 与 KNX Association 应用说明。

哈希行格式在 `module_hash_decode`（L120-L210）解析为四段：签名、`Secure Session Identifier`（4 hex，来自 `SESSION_RESPONSE`）、`XOR(Client Public Value X, Server Public Value Y)`（64 hex，客户端 `SESSION_REQUEST` 与服务端 `SESSION_RESPONSE` 的公钥异或）、`Message Authentication Code`（32 hex，来自 `SESSION_RESPONSE`）。L180-L202 按固定头 `00 28 06 10 09 52 00 38`、会话号、公钥异或值拼出 CBC-MAC 的 `b1/b2/b3` 块；`OpenCL/m25900-pure.cl` L354-L416 先用 PBKDF2 得到 16 字节设备认证码作 AES-128 密钥，再对 `b0..b3` 做 CBC-MAC，与 AES-ECB 的 `s0` 异或后和消息 MAC 比较。可以据此离线核对某个 ETS 项目密码是否与抓包中的安全会话匹配，但必须仅对自有或书面授权项目使用；`docs/hashcat-example-hashes.md` 中的 `25900` 行只是上游测试向量（口令为 `hashcat`），不是真实项目凭据。既有口令攻击说明见 [口令攻击与凭据复用](../../身份权限/凭据获取与身份攻击/口令攻击与凭据复用/机制与源码拆解.md)。

## 6. 检测观测与核对清单

| 信号 | 日志/事件字段 | 误报边界 | ATT&CK ID |
| --- | --- | --- | --- |
| 大量 Search Request/Description 或异常来源 Connect Request | `tshark -Y 'knxip.service == 0x0201 || knxip.service == 0x0205'`；`knxip.ipaddr`、`knxip.port`、`knxip.knxaddr` | ETS 调试、IP 网关/NAT 映射、合法调试工具会周期性发现与重连；需按授权网段和白名单判断 | 写卡时核对 |
| 安全会话失败/异常设备认证 | Calimero/网关日志 `authentication failed for session response`、`skipping device authentication`（无设备密钥）；`tshark` 中 `knxip.service == 0x0952/0x0953` 多次往返 | 首次调试、错误密码、设备密钥变更、证书/时间不同步都会失败；抓包看不到明文密钥，单次失败不等于攻击 | 写卡时核对 |
| 未知来源读取 ETS keyring 或敏感项目文件 | ETS 主机文件审计、EDR 文件访问/归档事件、备份日志 | 项目迁移、备份、版本管理是常态；需关联进程、账号与外发通道 | 写卡时核对 |
| 安全包装重放/序列号异常 | `knxip.session`、安全序列号（6 字节）、序列号设备 ID、时间戳；Wireshark 解析出的 MAC 校验失败/重复帧 | 多播时间戳与单播计数器语义不同；抓包设备重启、时钟漂移与重复采集会造重复表象 | 写卡时核对 |

核对清单：只在授权隔离环境或自有 KNX 仿真台抓包；优先使用 `knxip.service` 统计只读发现与连接管理，再解析 Secure Wrapper；对安全会话记录会话号、设备序列号、公钥异或值、MAC 与时间窗，不保存明文口令；检查 ETS keyring 的存放位置、共享目录与备份权限；核对 KNX IP Secure 是否真正启用（是否有 secure routing/tunneling 与 secured service families），不要把“端口开放”当作已启用加密。标准条款号（ISO/IEC 22510:2019、KNXnet/IP 规范章节）与实现差异写卡时核对。

## 7. 来源与许可

- 来源项目：Wireshark，<https://github.com/wireshark/wireshark>；固定提交 `770e4131e6513d1b5f956fb2ec7a39f417e7fc0c`；取得时间 2026-12-24；许可 GPL-2.0-or-later（[wireshark/COPYING](上游原文/wireshark/COPYING)）。引用文件：`packet-knxip.c`、`packet-knxip_decrypt.c` 等。
- 来源项目：calimero-project/calimero-core，<https://github.com/calimero-project/calimero-core>；固定提交 `56f73fd78bd1aa30bd52dab5cc4705cce57f5d66`；取得时间 2026-12-24；许可 GPL-2.0 with Classpath Exception（[calimero-core/LICENSE.txt](上游原文/calimero-core/LICENSE.txt)）。引用文件：`SecureConnection.java`、`SecureSessionUdp.java`、`Keyring.java`、`Security.java`。
- 来源项目：hashcat，<https://github.com/hashcat/hashcat>；固定提交 `8d168facaf89fee10992e32f561de8943aedee2b`；取得时间 2026-12-24；许可 MIT（[hashcat/docs/license.txt](上游原文/hashcat/docs/license.txt)）。引用文件：`src/modules/module_25900.c`、`OpenCL/m25900-pure.cl`；复用现有 [hashcat 模式说明](../../身份权限/凭据获取与身份攻击/口令攻击与凭据复用/机制与源码拆解.md)。
- 上游原文说明与校验：[上游原文/README.md](上游原文/README.md)、[上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。未取得材料：ISO/IEC 22510:2019 与 KNX Association 规范正文（收费/需授权）；未执行 Wireshark 解密或 hashcat 爆破，未在真实 KNX 设备上做安全会话测试。第三方原文独立归档，不并入自写 MIT 内容；本文自写部分采用 MIT 许可。证据状态：**静态摘录**。
