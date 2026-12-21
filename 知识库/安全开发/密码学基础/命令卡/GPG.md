# GPG 密钥与加解密（R-CRY-10）

- 适用系统与版本：Linux/macOS/Windows（GnuPG）；实测 GnuPG（Kali Rolling 2026.3，WSL2），独立 `GNUPGHOME=/tmp/lab3/gnupg`。
- 前提：独立 GNUPGHOME 演练，避免污染本机钥匙串；只对自有数据加密/签名。
- 占位符：`<UID>`、`<RECIP>`、`<INFILE>`、`<PASS>`。
- 证据状态：靶场实测（`work/redteam/lab-20261223/raw2.txt` 第 41–89 行；`raw2b.txt` 第 2–20 行）。

## 生成与查看密钥

```bash
# --quick-gen-key 免交互生成；这里生成 ed25519 主密钥（签名/认证）用默认期限
gpg --quick-gen-key '<UID>' ed25519 default default
# 为接收方生成带加密子密钥的密钥
gpg --quick-gen-key 'Lab Recv <recv@example.test>' ed25519 cert default
# 列出公钥/私钥；--keyid-format long 看完整 Key ID
gpg --list-keys
gpg --list-secret-keys --keyid-format long
```

实测 `pub ed25519/… [SC]` 与 `sub cv25519/… [E]`，`--list-secret-keys --keyid-format long` 打印 `sec:u:255:22:…` 与 `fpr`。

## 导出与导入

```bash
# --armor 输出 ASCII 便于贴文本；--export 只导公钥，--export-secret-keys 导私钥（敏感）
gpg --armor --export '<UID>' > pub.asc
gpg --export-secret-keys '<UID>' > secret.gpg
# --import-options show-only 先看包内容再决定是否导入
gpg --import-options show-only --import pub.asc
gpg --import pub.asc
# 保存/恢复信任级别
gpg --export-ownertrust > trust.txt
gpg --import-ownertrust trust.txt
```

实测：`--export-ownertrust` 输出 `# List of assigned trustvalues`；show-only 列出 `pub ed25519 2026-12-21 [SC]`。

## 非对称加密与解密

```bash
# -e 加密，-r 指定接收方 UID 或 Key ID；-a 输出 ASCII
gpg -e -r '<RECIP>' -o out.gpg <INFILE>
gpg -d out.gpg
# 查看加密包里用了哪个算法/密钥，不真正解密
gpg --list-packets out.gpg
```

实测：解密输出原文 `lab-secret`；`--list-packets` 见 `:pubkey enc packet: version 3, algo 18, keyid 41ED1824A9BDC539`（18 = cv25519）与 `:encrypted data packet:`。

## 签名与验证

```bash
# --detach-sign 生成独立签名文件；--clearsign 把签名与明文放在同一文件
gpg --detach-sign -o doc.sig doc.txt
gpg --verify doc.sig doc.txt
gpg --clearsign -o doc.asc doc.txt
gpg --verify doc.asc
```

实测两种方式都输出：`Good signature from "Lab User <lab@example.test>" [ultimate]`。

## 对称加密

```bash
# -c 对称加密；显式 --passphrase 避免非交互时无法弹出口令输入（so 实测：空口令会失败）
gpg --batch -c --passphrase '<PASS>' -o sym.gpg <INFILE>
gpg --batch -d --passphrase '<PASS>' sym.gpg
# 指定 AES256 与强 S2K 迭代计数
gpg --batch -c --cipher-algo AES256 --s2k-mode 3 --s2k-count 65011712 --passphrase '<PASS>' -o sym2.gpg <INFILE>
```

实测：

```text
gpg: AES256.CFB encrypted data
gpg: encrypted with 1 passphrase
:symkey enc packet: version 4, cipher 9, aead 0, s2k 3, hash 10
    salt 286A92FF0FE551D3, count 65011712 (255)
```

无口令交互时实测报 `gpg: error creating passphrase: Invalid passphrase`；错口令报 `gpg: decryption failed: Bad session key`。

## 失败输出与下一分支

- `gpg: decryption failed: Bad session key`：口令错或密文不完整。
- `gpg: error creating passphrase: Invalid passphrase`：非交互环境没有可用的口令输入，补 `--batch --passphrase`。
- `gpg: Can't check signature: No public key`：缺签名者公钥，先 `--import` 再验签。
- `Good signature` 但信任级别显示 `unknown`：已验签但该公钥尚未在本地信任库确认来源，需人工核对指纹。

## 对应检测观测

- 命令行带 `--passphrase` 会暴露明文口令，在进程审计中属于敏感特征；正规做法是用 gpg-agent 或 stdin。
- 出现 `--export-secret-keys` 与外传行为是凭据外泄信号。

## 来源与许可

- 命令来自 GnuPG 实测；参数以 `gpg --help` 与 man 为准，GPL-3.0。
