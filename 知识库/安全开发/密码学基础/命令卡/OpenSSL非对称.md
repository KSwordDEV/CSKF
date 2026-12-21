# OpenSSL 非对称操作（R-CRY-03）

- 适用系统与版本：Linux/macOS/Windows；实测 OpenSSL 3.6.5。
- 前提：在自有目录生成密钥，不要把私钥写入知识库或提交到仓库。
- 占位符：`<INFILE>`、`<PRIVKEY>`、`<PUBKEY>`、`<SIGFILE>`。
- 证据状态：靶场实测（`work/redteam/lab-20261223/raw1.txt` 第 24–34 行）。

## 生成密钥

```bash
# RSA 2048 私钥；genpkey 是 OpenSSL 3 的通用生成入口
openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:2048 -out <PRIVKEY>
# EC P-256 私钥：-pkeyopt ec_paramgen_curve 指定曲线，ec_param_enc:named_curve 让参数写成可互认的命名曲线
openssl genpkey -algorithm EC -pkeyopt ec_paramgen_curve:P-256 -pkeyopt ec_param_enc:named_curve -out <ECKEY>
# 由私钥导出公钥
openssl pkey -in <PRIVKEY> -pubout -out <PUBKEY>
```

## 加密与解密（仅 RSA）

```bash
# -encrypt 用公钥加密小数据（受密钥长度和 padding 限制）；-pubin 表示输入的是公钥文件
openssl pkeyutl -encrypt -pubin -inkey <PUBKEY> -in <INFILE> -out <INFILE>.enc
# 解密用私钥，不需要 -pubin
openssl pkeyutl -decrypt -inkey <PRIVKEY> -in <INFILE>.enc -out <INFILE>.dec
```

实测：RSA 2048 加解密得到原文 `lab-secret`。
实测：对 EC 密钥执行 `pkeyutl -encrypt` 报错：

```text
pkeyutl: Error initializing context
evp_pkey_asym_cipher_init:operation not supported for this keytype
```

EC 密钥不用于 `pkeyutl` 的直接加密；EC 的用途是签名、密钥协商（ECDH）。

## 签名与验签

```bash
# -sha256 指定摘要；-sign 用私钥签名，输出裸签名字节
openssl dgst -sha256 -sign <PRIVKEY> -out <SIGFILE> <INFILE>
# -verify 用公钥验签，成功打印 Verified OK，失败打印 Verification failure
openssl dgst -sha256 -verify <PUBKEY> -signature <SIGFILE> <INFILE>
```

实测输出：`Verified OK`。

## 已弃用命令

```bash
# rsautl 在 OpenSSL 3 中只是兼容入口，不要在新脚本里使用
openssl rsautl -encrypt -pubin -inkey <PUBKEY> -in <INFILE> -out <OUTFILE>
```

实测会打印：`The command rsautl was deprecated in version 3.0. Use 'pkeyutl' instead.` 并继续输出二进制密文。

## 失败输出与下一分支

- `operation not supported for this keytype`：对 EC/Ed25519 密钥用了 `pkeyutl -encrypt`，改用签名或换 RSA。
- `Verification failure`：文件被改动、私钥/公钥不匹配，或签名时用了不同摘要。
- 加密报数据过长：RSA 直接加密只适合小数据；大文件用对称密钥加密，再只加密对称密钥。

## 对应检测观测

- 进程命令行出现 `genpkey`/`pkeyutl`/`dgst -sign` 本身常见于运维；与私钥文件读写、`-pass` 参数同现时要关注。

## 来源与许可

- 命令来自 OpenSSL 3.6.5 实测；参数以 `openssl pkeyutl -help`、`openssl dgst -help` 与 man 为准，Apache-2.0。
