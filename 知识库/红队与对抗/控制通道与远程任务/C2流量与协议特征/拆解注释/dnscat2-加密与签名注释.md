# 拆解注释：dnscat2 加密与签名（encryptor.c）

- 原文件：`上游原文/dnscat2/client/libs/crypto/encryptor.c`（C），行范围 24–284（全文 285 行）。
- 配套规范：`上游原文/dnscat2/doc/protocol.md` 第 315–490 行。
- 调用点：`上游原文/dnscat2/client/controller/session.c:241-242`（发送前加密+签名）、`480`（验签）、`487`（解密）。
- 上游与许可：iagox86/dnscat2，commit `42f8d783488836c0e24ff25571684170be0a0cc2`，BSD-3-Clause。
- 说明：仅静态阅读；未编译、未运行。

## 1. 常量与缓冲区布局

`encryptor.c:24-27`：

```c
#define SAS_AUTHSTRING "authstring"
#define HEADER_LENGTH 5
#define SIGNATURE_LENGTH 6
```

- `HEADER_LENGTH 5`：就是 `packet.rb` 的 5 字节帧头（`packet_id` 2 + `type` 1 + `session_id` 2）。加密层不解密头，只把 header 原样作为签名输入的一部分。
- `SIGNATURE_LENGTH 6`：签名只取 SHA3-256 输出的前 6 字节（48 位）。
- `SAS_AUTHSTRING "authstring"`：用于计算 SAS（short authentication string，供人类核对）的固定前缀，不参与线上的密钥派生。

`protocol.md:469-474` 的封装顺序是：`header(5) | signature(6) | nonce(2) | encrypted_body`。C 侧的 `encryptor_sign_buffer` 直接把签名插在 header 后面（`243-245 行`），正好对上这一顺序。

## 2. 密钥派生

`encryptor.c:29-37`：

```c
static void make_key(uint8_t *key, const uint8_t *shared_secret, const char *key_name)
{
  ... sha3_256 从 shared_secret 开始，追加 key_name 的字节 ...
}
```

- 派生方式：`SHA3-256(shared_secret || key_name)`。
- 四个 key_name 字符串在 `encryptor_set_their_public_key`（`64-84 行`）里分别调用：`"client_write_key"`、`"client_mac_key"`、`"server_write_key"`、`"server_mac_key"`。
- `protocol.md:344-361` 的规范说的就是这个：`client_write = SHA3-256(shared_secret || "client_write_key")` 等。
- `encryptor_create`（`52-57 行`）调用 `uECC_make_key` + `uECC_secp256r1` 生成 P-256 密钥对；`encryptor_set_their_public_key` 用 `uECC_shared_secret` 得到共享密钥，再派生四把 key。

> 观察点：`shared_secret` 是 ECDH 的 x 坐标（32 字节），所以四个 key 的长度都是 32 字节。这个“用 SHA3 做 KDF、每方向一写一 MAC”的对称结构，跟 TLS 的 key block 很像，但没有版本号/标签长度，属于简化实现——这也意味着如果端点泄露 shared_secret，四把 key 都能直接重算。

## 3. 认证串（authenticator）

`encryptor.c:39-50` 的 `make_authenticator`：

```c
sha3_256(authstring || shared_secret || my_public || their_public || preshared)
```

- 这是 ENC|AUTH 包里 32 字节 `authenticator` 的计算方式（`packet.c:226` 的 `packet_enc_set_auth`）。它把双方公钥与可选的预共享密钥揉在一起，防止中间人。
- `protocol.md:369-393` 给的是同一个公式；`390-393` 的说明里区分了“有预共享”和“无预共享”两种情形。
- 在 `encryptor_set_their_public_key` 里，`preshared` 非空时会分别用 `"client"`/`"server"` 作为名字去算两边各自的 authenticator（`64-84 行` 内的分支）。

## 4. nonce 与重协商

- `encryptor_get_nonce`（`86 行`）：返回 `nonce++`，每次加密递增。
- `encryptor_should_we_renegotiate`（`91 行`）：`nonce > 0xFFF0` 时要求重协商——nonce 是 16 位，接近回绕前必须换密钥，否则 Salsa20 的同一(密钥,nonce)可能重复。`protocol.md:476-490` 描述了重协商流程。
- 写进包里的 nonce 是 2 字节大端：`encryptor_encrypt_buffer` 的 `267-268 行` 把 `(nonce >> 8) & 0xFF` 放到 `nonce_str[6]`、`nonce & 0xFF` 放到 `nonce_str[7]`。前 6 字节留给签名，所以 `nonce_str` 是一个 8 字节的拼装缓冲（`nonce_str[6..7]` 才是线上 nonce 的位置，`protocol.md:426-441`）。

## 5. 签名

`encryptor_sign_buffer`（`216-249 行`）：

```c
sha3_256(my_mac_key || header || body)   // 235-239 行附近
// 取前 6 字节，插到 header 之后                     // 242-245 行
```

- 注意签名输入是 `header || body`，**不含 nonce**。`protocol.md:462` 写的是 `SHA3(mac_key || packet_header || nonce || encrypted_body)[0,6]`——这和 C 实现看起来有出入。按 C 代码 `235-239` 行，签名是在加密前对明文 body 算的，然后加密层再在前面放 nonce；`encryptor_check_signature`（`133-178 行`）的验证顺序是先读出 5 字节 header + 6 字节 signature，再重建被签名的 buffer（去掉 signature）重算，`memcmp` 前 6 字节（`177 行`）。以 `encryptor.c` 的实现为准，规范文本此处可视为描述性近似。
- 验证是常数时间不够严格的前 6 字节比较（`memcmp`），48 位截断在“每次握手一个密钥”的前提下够用，但属于设计取舍。

## 6. 解密与加密的边界

- `encryptor_decrypt_buffer`（`180-214 行`）：读 5 字节 header，再把 2 字节 nonce 读入 `nonce_str[6..7]`，然后对 `body` 调 `s20_crypt(their_write_key, S20_KEYLEN_256, nonce_str, 0, body, body_length)`（`205 行`）。
- `encryptor_encrypt_buffer`（`251-284 行`）：先 `s20_crypt(my_write_key, ...)`（`274 行`），再重组 `header + nonce + body`（`277-280 行`）。
- Salsa20 用 256 位密钥（`S20_KEYLEN_256`），所以 key length 与上面的 32 字节吻合。
- 因为 Salsa20 是流密码，密文长度 == 明文长度；解密后的 body 仍然是 `packet.rb` 的 MSG 结构（含 seq/ack）。

## 7. 线上可见性（检测视角）

| 数据 | 明文/密文 | 依据 |
| --- | --- | --- |
| packet_id（2B） | 明文 | 未进签名/加密，仅作头 |
| packet_type（1B） | 明文 | 同上 |
| session_id（2B） | 明文 | 同上 |
| signature（6B） | 明文（伪随机） | `encryptor_sign_buffer:242-245` |
| nonce（2B） | 明文 | `encryptor_encrypt_buffer:267-268` |
| 其余 body | Salsa20 密文 | `encryptor_encrypt_buffer:274` |

- 在 DNS 隧道里，整包被 hex 编码后放进查询名，所以“头部字节”会以 hex 出现在域名的最前面，可作为不依赖密钥的观测点（`protocol.md:327-335` 明确列出这三项为明文）。
- 监听者即使解密不了 body，也能看到 ENC|INIT 的固定长度（73 字节含头）与 ENC|AUTH 的固定长度（41 字节含头）——见包格式注释第 5 节。

## 8. 可引用的检查点

| 检查点 | 行号 |
| --- | --- |
| 常量 `HEADER_LENGTH`/`SIGNATURE_LENGTH`/`SAS_AUTHSTRING` | `encryptor.c:24-27` |
| KDF `make_key` | `encryptor.c:29-37` |
| authenticator 计算 | `encryptor.c:39-50` |
| ECDH 与四把 key 派生 | `encryptor.c:52-84` |
| nonce 递增与重协商阈值 | `encryptor.c:86-91` |
| 验签 | `encryptor.c:133-178` |
| 解密 `s20_crypt` | `encryptor.c:180-214` |
| 签名与插入 | `encryptor.c:216-249` |
| 加密与重组 | `encryptor.c:251-284` |
| 规范封装顺序 | `protocol.md:443-474` |
