# age 与其它现代工具（R-CRY-11）

- 服务：age 文件加密（X25519） ｜ 端口：— ｜ 动作：安装/核对 age、生成密钥、加密与解密文件 ｜ 工具：`age`、`age-keygen`、`apt-get` ｜ 适用系统与版本：age 1.x（Linux/macOS） ｜ 前提：需要额外安装 `age`；只对自有或获授权文件加密 ｜ 占位符：`<RECIPIENT_PUBKEY>`、`<IDENTITY_FILE>`、`<INFILE>` ｜ 证据状态：文档核对

## 安装

`apt-get install -y age`
条件：Debian/Kali 系且软件源可用时安装 age。
作用：`apt-get install -y` 非交互安装 `age` 软件包（含 `age-keygen`）。

`age --version`
条件：安装后或使用前确认版本。
作用：打印 age 版本号。

## 生成密钥、加密、解密

`age-keygen -o <IDENTITY_FILE>`
条件：需要生成 X25519 身份（私钥）文件时使用；文件权限应保持仅本人可读。
作用：`-o` 指定身份文件，命令生成密钥对并把 `age1...` 公钥打印到 stderr。

`age-keygen -y <IDENTITY_FILE>`
条件：已有身份文件，只需查看对应公钥时使用。
作用：`-y` 从身份文件推导并打印 `age1...` 公钥。

`age -r '<RECIPIENT_PUBKEY>' -o out.age <INFILE>`
条件：已知接收方 `age1...` 公钥，需要加密文件时使用。
作用：`-r` 指定接收方公钥，`-o` 指定输出密文；未给 `-o` 时输出到 stdout。

`age -d -i <IDENTITY_FILE> out.age`
条件：持有与加密公钥配对的身份文件时解密。
作用：`-d` 解密，`-i` 指定身份文件，解密结果输出到 stdout。

## 与 GPG 的适用差异

- `age` 只做文件加密，没有 Web of Trust、密钥服务器、包签名与认证框架；设计目标是简单、少选项、少误用。
- `gpg` 功能全（签名、信任网、证书、子密钥、与邮件/PGP 生态互通），但选项多，容易出现口令交互、算法选择等问题。
- 传文件、CI 里加密凭据等单一场景 age 更不容易配错；需要签名发布包或对接 PGP 体系时用 GPG（见 [GPG.md](GPG.md)）。

## 预期输出与失败分支

- `age-keygen -o` 将公钥打印到 stderr、私钥写入 `<IDENTITY_FILE>`：公钥以 `age1` 开头，私钥以 `AGE-SECRET-KEY-1` 开头。
- `age --version` 输出版本号，`rc=0`。
- `age: error: unknown recipient type`：`-r` 后面不是合法的 `age1...` 公钥。
- `age: error: no identity matched any of the recipients`：私钥与加密时的公钥不配对。
- `age: error: failed to open input file`：路径或权限问题。
- age 没有口令派生，密文无法用普通口令爆破；私钥丢失后密文无法恢复。

## 对应检测观测

- `.age` 扩展名与 `age -d -i` 命令行可作为加密文件处理线索；拦截重点是私钥文件外传。

## 来源与许可

- age 未在离线环境安装，命令依 age 官方文档核对；age 采用 BSD-3-Clause 许可。
