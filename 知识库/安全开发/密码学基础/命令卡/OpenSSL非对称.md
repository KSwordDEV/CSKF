# OpenSSL 非对称操作（R-CRY-03）

- 服务：OpenSSL 非对称密钥与签名 ｜ 端口：— ｜ 动作：生成 RSA/EC 密钥、导出公钥、加密解密与摘要签名验签 ｜ 工具：`openssl` ｜ 适用系统与版本：OpenSSL 3.x（Linux/macOS/Windows） ｜ 前提：在自有目录生成密钥，不要把私钥写入知识库或提交到仓库 ｜ 占位符：`<INFILE>`、`<PRIVKEY>`、`<PUBKEY>`、`<ECKEY>`、`<SIGFILE>`、`<OUTFILE>` ｜ 证据状态：靶场实测

## 生成密钥

`openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:2048 -out <PRIVKEY>`
条件：生成 RSA 私钥时使用。
作用：`genpkey` 是 OpenSSL 3 的通用生成入口，`-algorithm RSA` 指定算法，`-pkeyopt rsa_keygen_bits:2048` 指定位数，`-out` 输出私钥。

`openssl genpkey -algorithm EC -pkeyopt ec_paramgen_curve:P-256 -pkeyopt ec_param_enc:named_curve -out <ECKEY>`
条件：生成 EC P-256 私钥用于签名或密钥协商时使用。
作用：`ec_paramgen_curve:P-256` 指定曲线，`ec_param_enc:named_curve` 让参数写成可互认的命名曲线。

`openssl pkey -in <PRIVKEY> -pubout -out <PUBKEY>`
条件：已有私钥，需要导出对应公钥分发给验签方或加密方时使用。
作用：`-in` 指定私钥，`-pubout` 输出公钥 PEM，`-out` 写入公钥文件。

## 加密与解密（仅 RSA）

`openssl pkeyutl -encrypt -pubin -inkey <PUBKEY> -in <INFILE> -out <INFILE>.enc`
条件：仅 RSA 密钥可直接用 `pkeyutl` 加密，且数据长度受密钥长度与 padding 限制。
作用：`-encrypt` 加密，`-pubin` 表示 `-inkey` 给的是公钥文件，`-in`/`-out` 指定明文与密文。

`openssl pkeyutl -decrypt -inkey <PRIVKEY> -in <INFILE>.enc -out <INFILE>.dec`
条件：持有对应 RSA 私钥时解密。
作用：`-decrypt` 用私钥解密，不需要 `-pubin`。

## 签名与验签

`openssl dgst -sha256 -sign <PRIVKEY> -out <SIGFILE> <INFILE>`
条件：需要用私钥对文件生成签名时使用。
作用：`-sha256` 指定摘要，`-sign` 用私钥签名，`-out` 输出裸签名字节。

`openssl dgst -sha256 -verify <PUBKEY> -signature <SIGFILE> <INFILE>`
条件：已有签名者公钥、原文件与签名文件时验签。
作用：`-verify` 用公钥验签，`-signature` 指定签名文件；成功打印 `Verified OK`，失败打印 `Verification failure`。

## 已弃用命令

`openssl rsautl -encrypt -pubin -inkey <PUBKEY> -in <INFILE> -out <OUTFILE>`
条件：仅在维护旧脚本时了解其行为；OpenSSL 3 中 `rsautl` 只是兼容入口，新脚本改用 `pkeyutl`。
作用：`-encrypt`/`-pubin`/`-inkey` 语义同前，运行时会打印弃用提示并继续输出二进制密文。

## 预期输出与失败分支

- RSA 加解密往返得到与输入一致的原文；`dgst` 验签成功输出 `Verified OK`。
- 对 EC 密钥执行 `pkeyutl -encrypt` 会失败：
  `pkeyutl: Error initializing context` / `evp_pkey_asym_cipher_init:operation not supported for this keytype`；EC 密钥不用于 `pkeyutl` 直接加密，应改用签名或 ECDH 协商。
- `openssl rsautl ...` 打印 `The command rsautl was deprecated in version 3.0. Use 'pkeyutl' instead.` 并继续输出二进制密文。
- `Verification failure`：文件被改动、私钥/公钥不匹配，或签名时用了不同摘要。
- 加密报数据过长：RSA 直接加密只适合小数据；大文件用对称密钥加密，再只加密对称密钥。

## 对应检测观测

- 进程命令行出现 `genpkey`/`pkeyutl`/`dgst -sign` 本身常见于运维；与私钥文件读写、`-pass` 参数同现时要关注。

## 来源与许可

- 命令依据 OpenSSL 3.x 实测；参数以 `openssl pkeyutl -help`、`openssl dgst -help` 与 man 为准；OpenSSL 采用 Apache-2.0 许可，项目补写部分按 MIT。
