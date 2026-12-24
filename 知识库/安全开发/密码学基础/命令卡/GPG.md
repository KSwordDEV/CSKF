# GPG 密钥与加解密（R-CRY-10）

- 服务：GnuPG 文件加密与签名（OpenPGP） ｜ 端口：— ｜ 动作：生成/导出密钥、非对称与对称加解密、签名与验签 ｜ 工具：`gpg` ｜ 适用系统与版本：GnuPG 2.4.x（Linux/macOS/Windows） ｜ 前提：使用独立 GNUPGHOME 演练，避免污染本机钥匙串；只对自有数据加密或签名 ｜ 占位符：`<UID>`、`<RECIP>`、`<INFILE>`、`<PASS>`、`<KEY_ID>`、`<SALT>` ｜ 证据状态：靶场实测

## 生成与查看密钥

`gpg --quick-gen-key '<UID>' ed25519 default default`
条件：在独立 GNUPGHOME 中生成用于签名/认证的主密钥时使用。
作用：`--quick-gen-key` 免交互生成，`ed25519` 指定算法，后两个 `default` 分别用默认用途与默认期限。

`gpg --quick-gen-key '<RECIP>' ed25519 cert default`
条件：为接收方生成带加密子密钥的密钥对时使用。
作用：`cert` 限定主密钥用途为认证，GnuPG 同时生成默认的加密子密钥 `[E]`。

`gpg --list-keys`
条件：查看本地钥匙串中的公钥时使用。
作用：列出公钥以及 UID、子密钥与用途标记（`[SC]` 签名/认证，`[E]` 加密）。

`gpg --list-secret-keys --keyid-format long`
条件：需要查看私钥、长 Key ID 或指纹时使用。
作用：`--list-secret-keys` 只列私钥，`--keyid-format long` 以长格式显示 Key ID，输出含 `sec`、`ssb` 与 `fpr` 行。

## 导出与导入

`gpg --armor --export '<UID>' > pub.asc`
条件：需要把公钥分发给他人或贴入文本时使用；只导出公钥，可公开分享。
作用：`--armor` 输出 ASCII-armored 文本，`--export` 导出指定 UID 的公钥，重定向写入 `pub.asc`。

`gpg --export-secret-keys '<UID>' > secret.gpg`
条件：仅在自己控制的机器间迁移私钥时使用；产物是敏感私钥材料，不得提交或外传。
作用：`--export-secret-keys` 导出私钥（含子密钥），重定向写入 `secret.gpg`。

`gpg --import-options show-only --import pub.asc`
条件：导入来历不明的密钥包前，先只查看包内条目而不写入钥匙串。
作用：`--import-options show-only` 让 `--import` 只列包内容，不实际导入。

`gpg --import pub.asc`
条件：已核对包内 UID 与指纹后导入公钥。
作用：把 `pub.asc` 中的公钥/证书写入本地钥匙串。

`gpg --export-ownertrust > trust.txt`
条件：需要备份或迁移本地信任级别设置时使用。
作用：`--export-ownertrust` 导出 ownertrust 记录，输出以 `# List of assigned trustvalues` 注释开头。

`gpg --import-ownertrust trust.txt`
条件：已有 ownertrust 备份、需要恢复信任设置时使用。
作用：`--import-ownertrust` 读入信任级别记录。

## 非对称加密与解密

`gpg -e -r '<RECIP>' -o out.gpg <INFILE>`
条件：已有接收方公钥，需要加密文件给指定接收方时使用。
作用：`-e` 加密，`-r` 指定接收方 UID 或 Key ID，`-o` 指定输出密文。

`gpg -d out.gpg`
条件：本地有对应私钥、需要解密时使用。
作用：`-d` 解密并输出明文；未指定 `-o` 时输出到 stdout。

`gpg --list-packets out.gpg`
条件：只想查看密文包结构、不真正解密时使用。
作用：`--list-packets` 打印包类型与算法，可见 `:pubkey enc packet:`（含 `version`、`algo`、`keyid`）与 `:encrypted data packet:`。

## 签名与验证

`gpg --detach-sign -o doc.sig doc.txt`
条件：需要把签名与原文分开存放时使用；签名使用本地私钥。
作用：`--detach-sign` 生成独立签名文件，`-o` 指定输出 `doc.sig`，输入为 `doc.txt`。

`gpg --verify doc.sig doc.txt`
条件：验证分离签名时，签名文件与被签文件都要给出。
作用：`--verify` 用公钥校验签名与数据，成功打印 `Good signature from ...`。

`gpg --clearsign -o doc.asc doc.txt`
条件：希望签名与明文放在同一个可读文件中时使用。
作用：`--clearsign` 生成明文签名文件。

`gpg --verify doc.asc`
条件：验证 clearsign 文件只需该文件本身。
作用：`--verify` 校验内嵌签名并输出签名者、信任级别与结论。

## 对称加密

`gpg --batch -c --passphrase '<PASS>' -o sym.gpg <INFILE>`
条件：用口令而非公钥加密时使用；非交互环境必须显式给 `--passphrase`，否则无法弹出口令输入。
作用：`--batch` 禁用交互，`-c` 对称加密，`--passphrase` 提供口令，`-o` 指定输出。

`gpg --batch -d --passphrase '<PASS>' sym.gpg`
条件：已知对称加密口令、需要非交互解密时使用。
作用：`-d` 解密，`--passphrase` 提供与加密相同的口令。

`gpg --batch -c --cipher-algo AES256 --s2k-mode 3 --s2k-count 65011712 --passphrase '<PASS>' -o sym2.gpg <INFILE>`
条件：需要显式指定对称算法与强 S2K 迭代计数时使用。
作用：`--cipher-algo AES256` 指定算法，`--s2k-mode 3` 与 `--s2k-count 65011712` 指定加盐迭代式 S2K 及其迭代次数。

## 预期输出与失败分支

- 密钥列表：`pub ed25519/... [SC]` 与 `sub cv25519/... [E]`；`--list-secret-keys --keyid-format long` 输出 `sec`/`ssb` 与 `fpr` 行。
- `--export-ownertrust` 输出以 `# List of assigned trustvalues` 开头；`show-only --import` 列出 `pub ed25519 ... [SC]` 而不写入钥匙串。
- 非对称解密输出原文；`--list-packets` 可见 `:pubkey enc packet: version 3, algo 18, keyid <KEY_ID>` 与 `:encrypted data packet:`。
- 签名验证成功：`Good signature from "<UID>"`；分离签名 `--verify` 必须同时给签名文件与明文文件。
- 对称加密：`gpg: AES256.CFB encrypted data`、`gpg: encrypted with 1 passphrase`；`--list-packets` 见 `:symkey enc packet: version 4, cipher 9, aead 0, s2k 3, hash 10` 及 `salt <SALT>, count 65011712`。
- `gpg: decryption failed: Bad session key`：口令错或密文不完整。
- `gpg: error creating passphrase: Invalid passphrase`：非交互环境没有可用的口令输入，补 `--batch --passphrase`。
- `gpg: Can't check signature: No public key`：缺签名者公钥，先 `--import` 再验签。
- `Good signature` 但信任级别显示 `unknown`：已验签但该公钥尚未在本地信任库确认来源，需人工核对指纹。

## 对应检测观测

- 命令行带 `--passphrase` 会暴露明文口令，在进程审计中属于敏感特征；正规做法是用 gpg-agent 或 stdin。
- 出现 `--export-secret-keys` 与外传行为是凭据外泄信号。

## 来源与许可

- 命令依据 GnuPG 实测；参数以 `gpg --help` 与 man 为准；GnuPG 采用 GPL-3.0 许可，项目补写部分按 MIT。
