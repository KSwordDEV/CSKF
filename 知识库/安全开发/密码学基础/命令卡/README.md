# 密码学命令卡（R-CRY）

本目录把 [RED-HANDOFF](../../../../RED-HANDOFF.md) 第七节「命令卡：密码学与 PKI」的 29 条任务（R-CRY-01 至 R-CRY-29）落成完整可复制语句。命令统一用占位符（`<TARGET_IP>`、`<TARGET_PORT>`、`<FILE>`、`<PASS>`、`<CA>`、`<WORDLIST>` 等），不写真实目标或真实凭据；参数释义写在语句行内注释，具体选项以工具自身的 `--help`/man 为准。

## 证据状态与靶场说明

- 本批卡片在 Kali GNU/Linux Rolling 2026.3（WSL2）的本地授权靶场执行，原始输出保存在 `work/redteam/lab-20261223/raw1.txt`–`raw10.txt`（本地，被 `.gitignore` 忽略）。靶场全部在 `127.0.0.1` 或 `/tmp/lab3` 内操作，未访问外部目标。
- 靶场内容：自签 CA 与服务器证书（CN=lab.local，SAN 含 DNS 与 IP）、`openssl s_server` 于 `127.0.0.1:9443`（仅 TLS1.2）、CRL 生成、SSH 密钥与 SSH 用户证书、独立 GNUPGHOME 的 GPG 密钥、PKCS12 与 Java keystore、`hashcat`/`john`/`hashid`、`crunch`/`CeWL`、本地 `secret.txt` 与加密 zip。
- 本机环境限制（影响证据状态）：hashcat 无 OpenCL/CUDA 后端，只能运行 `--identify` 与 `--example-hashes`，实际破解以 `john` 为主；`age` 未安装；`pyhanko` 缺失导致 `pdf2john` 不可用；靶场未部署 OCSP responder、SMTP/IMAP 服务与 NTP 服务；未联网查询 crt.sh。
- 每条卡开头写明「证据状态」：`靶场实测` 附 raw 文件行号；未执行或依赖外部环境的条目标注 `文档核对`。

## 实测得到的判读要点

- 口令错时 `openssl enc` 会打印 `bad decrypt`，但在 shell 管道/子 shell 下退出码可能仍是 `0`，不能只看 `$?`，要看 stderr 与输出文件。
- EC 密钥不能执行 `pkeyutl -encrypt`（`operation not supported for this keytype`）；`rsautl` 在 OpenSSL 3 已弃用，签名验签统一用 `pkeyutl`/`dgst`。
- `openssl verify` 不认识 `-verify_return_error`（这是 `s_client` 的选项）；证书链顺序问题由 `sslyze` 的 `Received Chain Order` 检出。
- `openssl s_client -tls1_1` 连接仅开 TLS1.2 的服务端会得到 `tlsv1 alert protocol version`（alert number 70），属于版本不匹配的正常拒绝。
- `testssl` 在 WSL/非交互环境需加 `5</dev/null </dev/null` 关闭 fd 5，否则报 `unable to open a socket because of a tty conflict`；脚本还会打印 `127.0.0.1:0: command not found` 的 WSL 分支噪声。
- WSL 中 hashcat 无后端时 `-I` 输出 `clGetPlatformIDs(): CL_PLATFORM_NOT_FOUND_KHR`；`john` 纯 CPU 可用，且对 zip 哈希**不能**加 `--format=ZIP`（会报 `No password hashes loaded`），去掉 `--format` 自动识别才成功。
- NTLM 哈希必须按 `md4(utf-16le(口令))` 生成；普通 MD4 或 UTF-8 编码会得到错误值，john 显示 `0 password hashes cracked, 1 left`。
- `hashid` 不识别 Windows NTLM 的 32 位十六进制；`hashcat --identify` 作为补充。
- `gpg --batch -c` 在无 tty 时不能交互输入口令，须显式 `--passphrase`，否则报 `error creating passphrase: Invalid passphrase`。
- `openssl enc -nosalt` 两次加密输出完全相同，可作为缺少随机 IV/盐的复现证据；默认带盐时前 16 字节（`Salted__` 头与盐）不同。
- `cewl` 必须给完整 `http://` URL，否则报 `Couldn't hit the site http://page.html`。
- LDAP 389 端口执行 `openssl s_client -starttls ldap` 返回 `STARTTLS failed, LDAP Result Code: 2`，是服务端未配置 TLS 的配置结论，不是工具故障。
- JWT 的 RS256 验签必须先对第三段做 base64url 解码再喂给 `openssl dgst -verify`，直接传字符串会报 `wrong signature length`。

## 命令卡索引

| 编号 | 命令卡 | 内容 | 证据状态 |
| --- | --- | --- | --- |
| R-CRY-01 | [哈希与校验.md](哈希与校验.md) | `sha256sum`/`md5sum`/`b2sum`、`-c` 校验、base64/xxd 转换 | 靶场实测 |
| R-CRY-02 | [OpenSSL对称加密.md](OpenSSL对称加密.md) | `enc` 加解密、PBKDF2、`-a`、错误与退出码陷阱 | 靶场实测 |
| R-CRY-03 | [OpenSSL非对称.md](OpenSSL非对称.md) | RSA/EC 生成、`pkeyutl`、`rsautl` 弃用、`dgst` 签名验签 | 靶场实测 |
| R-CRY-04 | [证书解析.md](证书解析.md) | `x509 -text`、SAN、有效期、DER/PEM 互转、`verify` | 靶场实测 |
| R-CRY-05 | [CSR与CA.md](CSR与CA.md) | 自签 CA、CSR、用 CA 签发、链拼接 | 靶场实测 |
| R-CRY-06 | [TLS连接验证.md](TLS连接验证.md) | `s_client`、SNI、`-showcerts`、`-verify_return_error`、版本不匹配告警 | 靶场实测 |
| R-CRY-07 | [TLS配置检查.md](TLS配置检查.md) | `-tls1_2`/`-cipher`、testssl `--full`/`--severity`/`--jsonfile`、sslscan `--show-certificate`/`--xml`、sslyze 默认集/`--json_out` 参数与退出码 | 靶场实测（原卡）；文档核对（R-KALI-159 补写） |
| R-CRY-08 | [吊销检查.md](吊销检查.md) | CA 吊销、生成 CRL、`verify -crl_check`、OCSP 查询 | 靶场实测（OCSP 文档核对） |
| R-CRY-09 | [SSH密钥.md](SSH密钥.md) | `ssh-keygen` 密钥、指纹、改口令、known_hosts、SSH 用户证书 | 靶场实测 |
| R-CRY-10 | [GPG.md](GPG.md) | 密钥生成/导出、加解密、签名验证、对称加密与 S2K | 靶场实测 |
| R-CRY-11 | [age.md](age.md) | age 密钥、加密、解密、与 GPG 的差异 | 文档核对（age 未安装） |
| R-CRY-12 | [hashcat模式.md](hashcat模式.md) | 模式号表、`--identify`、`--example-hashes` | 模式存在性靶场实测；破解文档核对 |
| R-CRY-13 | [hashcat攻击方式.md](hashcat攻击方式.md) | 字典/规则、掩码、组合、混合、`--show` | 语法靶场实测；执行文档核对 |
| R-CRY-14 | [hashcat运行管理.md](hashcat运行管理.md) | `-I`/无后端报错、`-d`、基准、`--status`、`--restore` | 无后端报错靶场实测；其余文档核对 |
| R-CRY-15 | [John用法.md](John用法.md) | 自动识别、`--format`、`--wordlist`、与 hashcat 取舍 | 靶场实测 |
| R-CRY-16 | [文档口令.md](文档口令.md) | `zip2john` 与 john、其他 `*2john` 工具与 pyhanko | 靶场实测（zip）；其余文档核对 |
| R-CRY-17 | [字典生成.md](字典生成.md) | `crunch`、`cewl`、词表合并与后缀规则 | 靶场实测 |
| R-CRY-18 | [哈希识别.md](哈希识别.md) | `hashid`、`hashcat --identify`、长度/字符集判断 | 靶场实测 |
| R-CRY-19 | [系统凭据哈希.md](系统凭据哈希.md) | NTLM 生成与 john 破解、hashcat/john 模式对应、导出流程 | NTLM 靶场实测；导出文档核对 |
| R-CRY-20 | [密钥查找.md](密钥查找.md) | `find`/`grep` 查找 `.pem`/`.key`/`.p12`、口令检查、常见位置 | 靶场实测 |
| R-CRY-21 | [PKCS12与Keystore.md](PKCS12与Keystore.md) | `pkcs12 -export/-info/-nodes`、`keytool` 导入与列表 | 靶场实测 |
| R-CRY-22 | [JWT验签.md](JWT验签.md) | HS256/RS256 手工验签、`none`/算法混淆验证思路 | 靶场实测 |
| R-CRY-23 | [弱随机与弱密钥.md](弱随机与弱密钥.md) | `-nosalt` 同密文复现、代码弱随机线索 | 靶场实测 |
| R-CRY-24 | [口令存储格式.md](口令存储格式.md) | bcrypt/scrypt/argon2/PBKDF2 前缀、`openssl passwd -6/-5` | 靶场实测 |
| R-CRY-25 | [配置误用检查.md](配置误用检查.md) | 弱协议/弱套件检测、固定盐复现、代码误用清单 | 网络侧靶场实测；代码清单文档核对 |
| R-CRY-26 | [证书透明度.md](证书透明度.md) | crt.sh 查询、SAN 核对、结果时效 | 文档核对（未联网） |
| R-CRY-27 | [STARTTLS检查.md](STARTTLS检查.md) | `s_client -starttls`（LDAP/SMTP/IMAP）、失败码判读 | LDAP 靶场实测；其余文档核对 |
| R-CRY-28 | [签名验证流程.md](签名验证流程.md) | GPG detached/clearsign、`openssl dgst` 验签、发布包核对顺序 | 靶场实测 |
| R-CRY-29 | [授权与证据.md](授权与证据.md) | 授权边界、证据等级、耗时与上报 | 流程说明 |
| R-KALI-083 | [候选词预处理.md](候选词预处理.md) | hashcat-utils `combinator.bin`/`generate-rules.bin`、`sort -u`、pipal 统计 | 文档核对 |

## 失败输出与判读

各卡在「失败输出与下一分支」小节给出实测错误原文、成因与下一步；共性原则：先区分客户端环境问题（缺 MIB、缺 pyhanko、无 OpenCL、无 tty 口令输入）与服务端配置问题（不支持 TLS、弱套件、吊销、链不完整）。

## 对应检测观测

- 命令本身多为离线操作，不触达网络；主机侧观测点是敏感文件读取（私钥、`/etc/shadow`）、高资源占用（字典生成/破解）与命令行中的 `-pass`/`--passphrase` 明文。
- 网络侧观测见各卡「对应检测观测」小节（TLS 握手异常、扫描器 TLS 指纹等）。

## 相关

- 上级：[密码学基础](../README.md)
- 证书运维机制：[证书身份与运维](../../../身份权限/证书身份与运维/README.md)
- 口令攻击：[口令攻击与凭据复用](../../../身份权限/凭据获取与身份攻击/口令攻击与凭据复用/README.md)

## 来源与许可

- OpenSSL 3.6.5、GnuPG、OpenSSH、hashcat v7.1.2、John jumbo、hashid、sslyze、testssl 3.2.4、sslscan 2.1.5、CeWL 6.2.1、crunch 在 Kali GNU/Linux Rolling 2026.3 实测；各工具许可按上游仓库（OpenSSL Apache-2.0、GPG GPL-3.0、OpenSSH BSD、hashcat MIT、John GPLv2、sslyze Apache-2.0、testssl GPLv2、sslscan GPLv3）。
- 靶场配置、脚本与原始输出在 `work/redteam/lab-20261223/`（本地，被 `.gitignore` 忽略）。

<!-- kb-navigation:start -->

- [CSR与CA.md](CSR与CA.md)
- [GPG.md](GPG.md)
- [JWT验签.md](JWT验签.md)
- [John用法.md](John用法.md)
- [OpenSSL对称加密.md](OpenSSL对称加密.md)
- [OpenSSL非对称.md](OpenSSL非对称.md)
- [PKCS12与Keystore.md](PKCS12与Keystore.md)
- [SSH密钥.md](SSH密钥.md)
- [STARTTLS检查.md](STARTTLS检查.md)
- [TLS连接验证.md](TLS连接验证.md)
- [TLS配置检查.md](TLS配置检查.md)
- [age.md](age.md)
- [hashcat攻击方式.md](hashcat攻击方式.md)
- [hashcat模式.md](hashcat模式.md)
- [hashcat运行管理.md](hashcat运行管理.md)
- [候选词预处理.md](候选词预处理.md)
- [口令存储格式.md](口令存储格式.md)
- [吊销检查.md](吊销检查.md)
- [哈希与校验.md](哈希与校验.md)
- [哈希识别.md](哈希识别.md)
- [字典生成.md](字典生成.md)
- [密钥查找.md](密钥查找.md)
- [弱随机与弱密钥.md](弱随机与弱密钥.md)
- [授权与证据.md](授权与证据.md)
- [文档口令.md](文档口令.md)
- [签名验证流程.md](签名验证流程.md)
- [系统凭据哈希.md](系统凭据哈希.md)
- [证书解析.md](证书解析.md)
- [证书透明度.md](证书透明度.md)
- [配置误用检查.md](配置误用检查.md)

<!-- kb-navigation:end -->
