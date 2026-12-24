# OCSP 与 CRL 本地校验（R-DEEP-120）

语言/运行时：Bash 脚本 + OpenSSL 3.6.5 子命令 ｜ 平台与架构：Linux x86_64（仅回环 `127.0.0.1`） ｜ 依赖与版本：`openssl` 3.6.5（`crl`、`ocsp`、`verify`、`s_client`）、`bash` 5.x ｜ 前提与权限：已授权的隔离靶场或自有单机；`openssl` 在 PATH 中；只在临时目录读写自签实验 CA，不接触真实信任库与生产 OCSP/CRL 服务 ｜ 动作：在本地实验 CA 上签发叶子证书、生成含吊销条目的 CRL 并执行 `verify -crl_check`，再用本地 OCSP 响应器生成并校验响应，核对 stapling 缺失分支 ｜ 占位符：`<LAB_DIR>`、`<OCSP_PORT>`、`<DOMAIN>`、`<CA_KEY>`、`<CA_CERT>` ｜ 证据状态：文档核对

机制依据见 [机制与源码拆解.md](../机制与源码拆解.md)：RFC 5280 §5/§6.1.3、RFC 6960 §2.1/§3.1/§4.2.2、RFC 6066 §8；OpenSSL 选项映射见 [opt.c](../上游原文/openssl-3.6.5/apps/lib/opt.c) 第 819–825 行与 [verify.c](../上游原文/openssl-3.6.5/apps/verify.c) 第 293–305 行。

### 1. 文件名 第 1/2 段：实验 CA、CRL 与 `verify -crl_check` 校验

下面两段按序拼合为 `verify_revocation.sh`。第一段建立仅用于回环的实验 CA、签发两张叶子证书、吊销其中一张并输出 CRL，随后用 `-crl_check` 分别验证两张证书；所有路径来自 `<LAB_DIR>`，默认 `<DOMAIN>` 为 `lab.test`，不写入真实域名或凭据。

```bash
#!/usr/bin/env bash
# verify_revocation.sh 第 1/2 段：实验 CA、吊销列表与 CRL 校验
set -euo pipefail

# 输入：LAB_DIR（临时目录）、DOMAIN（测试域名）、OCSP_PORT（回环端口）
# 输出：实验 CA 证书、CRL、OCSP 响应与校验结论；不修改系统信任库
LAB_DIR="${LAB_DIR:-<LAB_DIR>}"
DOMAIN="${DOMAIN:-lab.test}"
OCSP_PORT="${OCSP_PORT:-18080}"
CA_KEY="$LAB_DIR/<CA_KEY>"
CA_CERT="$LAB_DIR/<CA_CERT>"

# 仅在授权隔离环境创建临时目录；退出时不自动删除，便于核对后再清理
mkdir -p "$LAB_DIR/db" "$LAB_DIR/newcerts"
: > "$LAB_DIR/db/index.txt"
echo 1000 > "$LAB_DIR/db/serial"
echo 1000 > "$LAB_DIR/db/crlnumber"

# 生成实验 CA 私钥与自签根证书：CA:TRUE 且 keyCertSign,cRLSign
openssl genrsa -out "$CA_KEY" 2048
openssl req -x509 -new -key "$CA_KEY" -sha256 -days 7 \
  -subj "/CN=Lab Revocation Root" \
  -addext "basicConstraints=critical,CA:TRUE" \
  -addext "keyUsage=critical,keyCertSign,cRLSign" \
  -out "$CA_CERT"

# 写最小 ca 配置：database/index 跟踪签发序列，crlnumber 保证 CRL 编号递增
cat > "$LAB_DIR/ca.cnf" <<EOF
[ ca ]
default_ca = CA_default
[ CA_default ]
dir = $LAB_DIR
database = \$dir/db/index.txt
new_certs_dir = \$dir/newcerts
serial = \$dir/db/serial
crlnumber = \$dir/db/crlnumber
certificate = $CA_CERT
private_key = $CA_KEY
default_md = sha256
default_days = 7
default_crl_days = 1
policy = policy_any
unique_subject = no
copy_extensions = none
[ policy_any ]
commonName = supplied
[ v3_leaf ]
basicConstraints = critical,CA:FALSE
keyUsage = critical,digitalSignature
extendedKeyUsage = serverAuth
subjectAltName = DNS:$DOMAIN
EOF

# 签发两张叶子证书：good 与 revoked 各一，签发记录写入 index.txt
for name in good revoked; do
  openssl req -new -newkey rsa:2048 -noenc \
    -keyout "$LAB_DIR/$name.key" -out "$LAB_DIR/$name.csr" \
    -subj "/CN=$name.$DOMAIN"
  openssl ca -batch -config "$LAB_DIR/ca.cnf" -extensions v3_leaf \
    -in "$LAB_DIR/$name.csr" -out "$LAB_DIR/$name.crt"
done

# 吊销第二张证书并按 RFC 5280 §5.1 生成 CRL（含 thisUpdate/nextUpdate/CRL Number）
openssl ca -config "$LAB_DIR/ca.cnf" -revoke "$LAB_DIR/revoked.crt"
openssl ca -config "$LAB_DIR/ca.cnf" -gencrl -out "$LAB_DIR/ca.crl"
openssl crl -in "$LAB_DIR/ca.crl" -noout -text

# -crl_check 只查叶子；-crl_check_all 查整条链（opt.c 第 819–825 行）
if openssl verify -CAfile "$CA_CERT" -CRLfile "$LAB_DIR/ca.crl" \
    -crl_check "$LAB_DIR/good.crt"; then
  echo "EXPECT_OK: good leaf passes CRL check"
fi
if openssl verify -CAfile "$CA_CERT" -CRLfile "$LAB_DIR/ca.crl" \
    -crl_check "$LAB_DIR/revoked.crt"; then
  echo "UNEXPECTED: revoked leaf passed"
else
  echo "EXPECT_REVOKED: revoked leaf rejected"
fi
```
条件：仅在隔离靶场或自有单机执行；`<CA_KEY>`、`<CA_CERT>` 与 `<LAB_DIR>` 均为实验产物，不得使用生产 CA 或真实信任库。
检测/噪声：进程审计可见 `openssl ca`/`openssl verify` 与临时目录文件创建；回环内没有出站流量；无 CRL 分发点 HTTP 请求，覆盖的是本地 CRL 文件校验路径。

### 2. 文件名 第 2/2 段：OCSP 响应生成、离线校验与 stapling 核对

第二段复用第一段生成的实验 CA 与 `index.txt`，在 `127.0.0.1:<OCSP_PORT>` 启动一次性本地 OCSP 响应器，保存 DER 响应后离线校验签名与证书状态；最后给出 `s_client -status` 的 stapling 核对方向。

```bash
# verify_revocation.sh 第 2/2 段：本地 OCSP 响应与 stapling 核对
# 从 index.txt 提取两张叶子证书的序列号，用于分别构造 OCSP 请求
GOOD_SERIAL=$(openssl x509 -in "$LAB_DIR/good.crt" -noout -serial | cut -d= -f2)
REVOKED_SERIAL=$(openssl x509 -in "$LAB_DIR/revoked.crt" -noout -serial | cut -d= -f2)

# 用实验 CA 直接作为 OCSP 响应签名者（RFC 6960 §3.1 的 CA 直签形态）
# -index 指向 ca 数据库，-CA 提供签发者证书，-noverify 跳过对本地 CA 的重复链校验
openssl ocsp -index "$LAB_DIR/db/index.txt" -CA "$CA_CERT" \
  -rsigner "$CA_CERT" -rkey "$CA_KEY" \
  -port "127.0.0.1:$OCSP_PORT" \
  -text -out "$LAB_DIR/ocsp_responder.log" &
RESPONDER_PID=$!

# 等待响应器监听回环端口；只做有限次探测，避免无限挂起
for _ in $(seq 1 20); do
  if (echo > /dev/tcp/127.0.0.1/"$OCSP_PORT") 2>/dev/null; then
    break
  fi
  sleep 0.2
done

# 构造并保存响应：-respout 写 DER，-verify_other 指定响应签名者证书
openssl ocsp -issuer "$CA_CERT" -CAfile "$CA_CERT" \
  -cert "$LAB_DIR/good.crt" \
  -url "http://127.0.0.1:$OCSP_PORT" \
  -respout "$LAB_DIR/good.ocsp" -text
openssl ocsp -respin "$LAB_DIR/good.ocsp" \
  -CAfile "$CA_CERT" -verify_other "$CA_CERT" -text

#  revoked 证书应返回 revoked；响应器日志与 -text 输出需同时核对状态字段
openssl ocsp -issuer "$CA_CERT" -CAfile "$CA_CERT" \
  -cert "$LAB_DIR/revoked.crt" \
  -url "http://127.0.0.1:$OCSP_PORT" \
  -respout "$LAB_DIR/revoked.ocsp" -text
openssl ocsp -respin "$LAB_DIR/revoked.ocsp" \
  -CAfile "$CA_CERT" -verify_other "$CA_CERT" -text

# 停止本地响应器，避免遗留监听进程
kill "$RESPONDER_PID" 2>/dev/null || true
wait "$RESPONDER_PID" 2>/dev/null || true

# stapling 核对方向：实验服务器启用 OCSP stapling 后，从客户端观察
# CertificateStatus 消息中的 OCSP Response Data（Status/thisUpdate/nextUpdate）
# openssl s_client -connect 127.0.0.1:<PORT> -servername "$DOMAIN" -status </dev/null
echo "GOOD_SERIAL=$GOOD_SERIAL REVOKED_SERIAL=$REVOKED_SERIAL"
```
条件：`<OCSP_PORT>` 必须未被占用且仅绑定 `127.0.0.1`；`-port`/`-url` 组合只在授权本地环境使用；`s_client` 一行为核对方向注释，未在本卡执行。
检测/噪声：回环 TCP `<OCSP_PORT>` 短连接与 `openssl ocsp` 进程；响应器日志 `ocsp_responder.log` 含请求序列号与响应状态；不得把此日志提交入库。

## 预期输出与失败分支

- CRL 分支：`good.crt` 输出 `<file>: OK`，`revoked.crt` 输出 `error <serial> at 0 depth lookup: certificate revoked`；若两者都失败，先检查 `-CAfile` 与 CRL 签发者是否一致，再看 `nextUpdate` 是否过期。
- OCSP 分支：响应 `-text` 中 `Response Status: successful`、`Cert Status: good` 与 `Cert Status: revoked` 分别对应两张证书；`Verify Successful` 只证明响应签名有效，需再读 `Cert Status` 才得到吊销结论。
- 若 `-crl_check` 报 `unable to get certificate CRL`，说明 `-CRLfile` 未覆盖该签发者或 CRL 扩展不匹配；`-crl_download` 依赖证书 CDP 中的可达 URL，离线环境不要启用。
- 若 stapling 场景无 `OCSP Response Data`，先确认客户端是否发送 `status_request`、服务器是否配置 stapling，再核对叶子证书是否要求 must-staple（RFC 7633）。

## 对应检测观测

| 信号 | 字段/位置 | 误报边界 |
| --- | --- | --- |
| 吊销证书仍被接受 | `openssl verify` 错误 23；OCSP `Cert Status: revoked`；服务端 TLS 校验日志 | 离线校验跳过吊销时无该错误；先确认策略确实启用 |
| CRL 过期 | `error ... at <depth> depth lookup: CRL has expired`；CRL `nextUpdate` | 与叶子有效期无关，按刷新周期核对 |
| OCSP 响应新鲜度 | `producedAt`、`thisUpdate`、`nextUpdate`、nonce 匹配 | 预生成响应可能不带 nonce，需结合响应器策略判断 |
| stapling 缺失或失败 | TLS `CertificateStatus` 消息与 `OCSP Response Status` | 客户端未发 `status_request` 时缺席属正常 |

ATT&CK ID：写卡时核对。本卡只建立本地吊销校验基线，未绑定具体攻击技术。

## 清理与回滚

- 停止 `openssl ocsp -port` 后台进程并核对回环端口已释放；删除 `<LAB_DIR>` 下的实验 CA 私钥、CSR、CRL、OCSP 响应与日志。
- 不修改系统 CA 信任库、不写入 `/etc/ssl` 或 Windows 证书存储；若误导入实验 CA，按对应平台的证书删除流程移除并核对指纹。

## 来源与许可

- 来源与固定版本：RFC 5280、RFC 6960、RFC 6066、RFC 6962、RFC 9162；[openssl/openssl](https://github.com/openssl/openssl) 标签 `openssl-3.6.5`，提交 `c8bd5a57108599ac650bbae77fcabe3109dab2e8`；库内 [上游原文](../上游原文/README.md) 与 [SHA256SUMS.txt](../上游原文/SHA256SUMS.txt)。
- 取得时间：2026-12-24；许可：RFC 按 IETF Trust BCP 78，OpenSSL 为 Apache-2.0（`LICENSE.txt`），独立归档，不并入自写 MIT 内容。
- 适用条件：仅隔离靶场/自备单机；未在本机执行脚本、未启动 OCSP 响应器或 OpenSSL 子命令，字段与退出分支为静态推导。证据状态：**文档核对**。本卡为项目补写，许可 MIT。
