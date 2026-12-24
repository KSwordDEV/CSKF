# JWT 签名验证（R-CRY-22）

- 服务：JWT 签名验证（HS256/RS256） ｜ 端口：— ｜ 动作：手工生成并验证 JWT 签名、验证算法混淆缺陷 ｜ 工具：`python3`、`openssl` ｜ 适用系统与版本：Python 3.x、OpenSSL 3.x（Linux/macOS） ｜ 前提：只对自己的测试 JWT 或授权目标签发的 token 验签；不要把口令和私钥写进仓库 ｜ 占位符：`<SECRET>`、`<USER>`、`<HEADER_B64>`、`<PAYLOAD_B64>`、`<SIG>` ｜ 证据状态：靶场实测

JWT 由 `base64url(header).base64url(payload).base64url(signature)` 三段组成，各段去掉 `=` 填充：

- `HS256`：HMAC-SHA256，签发方与验签方共享同一密钥。
- `RS256`/`RS384`/`RS512`：RSA PKCS#1 v1.5，私钥签名、公钥验签。
- `ES256`：ECDSA P-256，签名为固定长度 `r||s` 拼接，不是 DER。
- `none`：无签名；合法的生产实现应拒绝。

## HS256 手工生成与验证

```bash
python3 - <<'PY'
import base64, hmac, hashlib, json
def b64(b): return base64.urlsafe_b64encode(b).rstrip(b'=').decode()
h = b64(json.dumps({"alg":"HS256","typ":"JWT"},separators=(',',':')).encode())
p = b64(json.dumps({"sub":"<USER>","role":"admin"},separators=(',',':')).encode())
sig = b64(hmac.new(b'<SECRET>', f'{h}.{p}'.encode(), hashlib.sha256).digest())
print(f'{h}.{p}.{sig}')
print('verify:', hmac.compare_digest(sig, b64(hmac.new(b'<SECRET>', f'{h}.{p}'.encode(), hashlib.sha256).digest())))
PY
```
条件：需要用共享密钥生成 HS256 token 并自验时使用；`<SECRET>` 只放在演练环境，不要写进仓库。
作用：标准库构造 header/payload 的 base64url 段并以 HMAC-SHA256 签名，`hmac.compare_digest` 比较自制签名与重算值，输出 token 与 `verify: True/False`；Python 多行 heredoc 无法安全单行化，保留最小代码块。

## RS256 手工签名并用 openssl 验签

`openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:2048 -out jwt.key`
条件：没有现成 RSA 密钥对时，生成测试用签名私钥。
作用：`-algorithm RSA` 指定算法，`-pkeyopt rsa_keygen_bits:2048` 指定位数，`-out` 写入私钥。

`openssl pkey -in jwt.key -pubout -out jwt.pub`
条件：需要从私钥导出公钥供验签时使用。
作用：`-pubout` 输出公钥 PEM，`-in`/`-out` 指定输入私钥与输出公钥。

`printf '%s.%s' '<HEADER_B64>' '<PAYLOAD_B64>' > jwt_msg.txt`
条件：准备待签名字节串，即 `base64url(header).base64url(payload)`（不含第三段）。
作用：`printf` 用 `.` 拼接两段 base64url 文本，重定向写出待签消息文件。

`openssl dgst -sha256 -sign jwt.key -out jwt.sig jwt_msg.txt`
条件：已有 RSA 私钥与待签消息时使用。
作用：`-sha256` 指定摘要，`-sign` 用私钥签名，`-out` 输出原始签名字节。

`openssl dgst -sha256 -verify jwt.pub -signature jwt.sig jwt_msg.txt`
条件：验签时消息文件必须与签名时字节完全一致；签名文件应是第三段 base64url 解码后的原始字节。
作用：`-verify` 用公钥校验，`-signature` 指定签名文件，成功输出 `Verified OK`，失败输出 `Verification failure`。

说明：把 `jwt.sig` 做 base64url 编码即 token 第三段；验签前要先把第三段 base64url 解码回原始字节。base64url 与标准 base64 的 `+`/`/` 与 `-`/`_` 不同且去掉了 `=` 填充；直接把 JWT 第三段字符串喂给 `openssl dgst -signature` 会报 `wrong signature length`。

## 常见实现缺陷的验证思路

- 改 `alg` 为 `none` 并去掉签名：看服务端是否接受空签名。
- 换 `RS256 → HS256`：把公钥文本当作 HMAC 临时密钥验签，看服务端是否按 header 的 `alg` 走了对称校验。
- 用导出的公钥或私钥重签一个改过 `role` 的 payload，看服务端是否只按 `alg` 选校验方式。
- 这些验证都要在授权靶场进行；发现接受 `none` 或算法混淆即记录为高危。

## 预期输出与失败分支

- HS256 脚本输出 `<HEADER_B64>.<PAYLOAD_B64>.<SIG>` 与 `verify: True`。
- RS256 验签成功输出 `Verified OK`；签名或消息被改输出 `Verification failure`。
- `wrong signature length`：签名未做 base64url 解码，或签名算法与 `alg` 声明不一致。
- 验签通过但业务不认：可能只验了签名没验 `exp`/`nbf`/`aud`/`iss`，检查 payload 声明。

## 对应检测观测

- 请求中 JWT 的 `alg` 突变、签名长度异常、同一 token 重复使用或租户错配，可在 WAF/网关日志中检索。

## 来源与许可

- 项目补写，MIT 许可；HS256/RS256 手工流程经 Python 3 与 OpenSSL 3.x 实测核对；相关机制见 [JWT 安全集成](../../../Web安全/JWT安全集成/README.md)。
