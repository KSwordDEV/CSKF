# JWT 签名验证（R-CRY-22）

- 适用系统与版本：Linux/macOS；实测 Python 3 + `hmac`/`hashlib` + OpenSSL 3.6.5（Kali Rolling 2026.3，WSL2）；未确认本地是否有 `pyjwt`（实测 `pyjwt ok`）。
- 前提：只对自己的测试 JWT 或授权目标签发的 token 验签；不要把口令和私钥放进仓库。
- 占位符：`<HEADER>`、`<PAYLOAD>`、`<SECRET>`、`<PUBKEY>`、`<TOKEN>`。
- 证据状态：靶场实测（`work/redteam/lab-20261223/raw8.txt` 第 44–53 行；`raw9.txt` 第 2 行）。

## 结构与算法区分

JWT 由 `base64url(header).base64url(payload).base64url(signature)` 三段组成，各段去掉 `=` 填充。`alg` 决定签名算法：

- `HS256`：HMAC-SHA256，密钥是共享口令；验签方和签发方共用同一密钥。
- `RS256`/`RS384`/`RS512`：RSA PKCS#1 v1.5，私钥签名、公钥验签。
- `ES256`：ECDSA P-256；签名是固定长度 r||s 拼接，不是 DER。
- `none`：无签名；合法的生产实现应拒绝。

## HS256 手工生成与验证

```bash
# 用 Python 生成 HS256 token 并自验（密钥为 <SECRET>）
python3 - <<'PY'
import base64, hmac, hashlib, json
def b64(b): return base64.urlsafe_b64encode(b).rstrip(b'=').decode()
h = b64(json.dumps({"alg":"HS256","typ":"JWT"},separators=(',',':')).encode())
p = b64(json.dumps({"sub":"alice","role":"admin"},separators=(',',':')).encode())
sig = b64(hmac.new(b'labsecret', f'{h}.{p}'.encode(), hashlib.sha256).digest())
print(f'{h}.{p}.{sig}')
print('verify:', hmac.compare_digest(sig, b64(hmac.new(b'labsecret', f'{h}.{p}'.encode(), hashlib.sha256).digest())))
PY
```

实测输出：`HS256 token: …` 与 `HS256 verify: True`。

## RS256 手工签名并用 openssl 验签

```bash
# 生成 RSA 密钥对与待签消息（header.payload 的字节）
openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:2048 -out jwt.key
openssl pkey -in jwt.key -pubout -out jwt.pub
printf '%s.%s' "<HEADER_B64>" "<PAYLOAD_B64>" > jwt_msg.txt
# 签名输出原始字节，再 base64url 编码成第三段
openssl dgst -sha256 -sign jwt.key -out jwt.sig jwt_msg.txt
# 验签：把第三段 base64url 解码回原始字节后校验
openssl dgst -sha256 -verify jwt.pub -signature jwt.sig jwt_msg.txt
```

实测：`openssl dgst -sha256 -verify` 输出 `Verified OK`。注意 base64url 与标准 base64 的 `+`/`/` 与 `-`/`_` 不同，而且整个 token 去掉了 `=` 填充；直接把 JWT 第三段喂给 `openssl dgst -signature` 会得到 `wrong signature length`（`raw8.txt` 第 51–53 行记录了该错误）——因为输出了正确 base64url 字符串而不是解码后的原始字节。

## 常见实现缺陷的验证思路

- 改 `alg` 为 `none` 并去掉签名：看服务端是否接受空签名（实测 `none token` 构造成功，是否被接受取决于目标实现）。
- 换 `RS256 → HS256`：把公钥文本当作 HMAC 临时密钥验签，看服务端是否按 header 的 `alg` 走了对称校验。
- 用密钥文件里导出的公钥重新签一个改过 `role` 的 payload，看服务端是否只按 `alg` 选校验方式。
- 这些验证都要在授权靶场进行；发现接受 `none` 或算法混淆即记录为高危。

## 失败输出与下一分支

- `wrong signature length`：签名未 base64url 解码，或签名算法与 `alg` 声明不一致。
- `Verification failure`：消息/签名/公钥不配对，或被改动过。
- 验签通过但业务不认：可能只验了签名没验 `exp`/`nbf`/`aud`/`iss`，检查 payload 声明。

## 对应检测观测

- 请求中 JWT 的 `alg` 突变、签名长度异常、同一 token 重复使用或租户错配，可在 WAF/网关日志中检索。

## 来源与许可

- HS256/RS256 手工流程在 Kali Rolling 2026.3 实测；相关机制见 [JWT 安全集成](../../../Web安全/JWT安全集成/README.md)。
