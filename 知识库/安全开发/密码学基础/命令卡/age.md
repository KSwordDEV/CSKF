# age 与其它现代工具（R-CRY-11）

- 适用系统与版本：Linux/macOS；**本机未安装 age**（实测 `which age` 无输出，`apt` 可用但未安装），以下命令为文档核对。
- 前提：需要额外安装 `age`（Go 写的现代文件加密工具）。
- 占位符：`<RECIPIENT_PUBKEY>`、`<IDENTITY_FILE>`、`<INFILE>`。
- 证据状态：文档核对（`work/redteam/lab-20261223/raw6.txt` 第 62–63 行：`age NOT installed`）。

## 安装

```bash
# Debian/Kali 系
apt-get install -y age
# 或直接取上游 release 二进制，核对校验值后放入 PATH
age --version
```

## 生成密钥、加密、解密

```bash
# 生成 X25519 密钥对，输出以 age1 开头的公钥与 AGE-SECRET-KEY-1 开头的私钥
age-keygen -o <IDENTITY_FILE>
# 公钥会打印在 stderr，可单独查看
age-keygen -y <IDENTITY_FILE>
# 用公钥加密；-o 指定输出，默认输出到 stdout
age -r '<RECIPIENT_PUBKEY>' -o out.age <INFILE>
# 用私钥解密；-d 加 -i 指定身份文件
age -d -i <IDENTITY_FILE> out.age
```

说明：以上按 age 官方文档核对，未在本机执行。加密后的文件无法用普通口令爆破，因为没有口令派生；私钥丢了就无法恢复。

## 与 GPG 的适用差异

- `age` 只做文件加密，没有 Web of Trust、没有密钥服务器、没有包签名与认证框架；设计目标是「简单、少选项、少误用」。
- `gpg` 功能全（签名、信任网、证书、子密钥、与邮件/PGP 生态互通），但选项多，容易出现口令交互、算法选择等问题。
- 传文件、CI 里加密凭据这类单一场景，age 更不容易配错；需要签名发布包或对接 PGP 体系时用 GPG（见 [GPG.md](GPG.md)）。

## 失败输出与下一分支

- `age: error: unknown recipient type`：`-r` 后面不是合法的 `age1…` 公钥。
- `age: error: no identity matched any of the recipients`：私钥与加密时的公钥不配对。
- `age: error: failed to open input file`：路径或权限问题。

## 对应检测观测

- `.age` 扩展名与 `age -d -i` 命令行可作为加密文件处理线索；拦截重点是私钥文件外传。

## 来源与许可

- 本机未安装 age，命令依 age 官方文档核对；age 采用 BSD-3-Clause 许可。
