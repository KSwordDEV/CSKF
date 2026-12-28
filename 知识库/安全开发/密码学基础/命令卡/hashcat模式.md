# hashcat 模式选择（R-CRY-12，含 R-KALI-067 补写）

- 服务：离线哈希破解（hashcat 模式选择） ｜ 端口：— ｜ 动作：查询哈希模式号与示例、用 `--identify` 反查候选模式、核对文档/归档与 EncFS/bcrypt/WPA 模式边界 ｜ 工具：`hashcat` ｜ 适用系统与版本：hashcat 7.x（Linux/Windows/macOS；示例模式按官方 example hashes 文档核对） ｜ 前提：只对自有或授权样本破解；哈希值来自已授权证据；不要用 `--example-hashes` 示例哈希代替真实证据 ｜ 占位符：`<HASHFILE>`、`<N>` ｜ 证据状态：靶场实测（既有卡）/文档核对（R-KALI-067 补写）

## 常用模式号

`hashcat --example-hashes -m 1000`
条件：需要确认某模式号是否存在、查看名称与示例哈希时使用；不依赖 GPU/OpenCL。
作用：`--example-hashes -m <N>` 打印 `Hash mode #<N>`、名称与示例哈希，用于核对模式与哈希格式是否对应。

`hashcat --identify <HASHFILE>`
条件：给出未知哈希或哈希文件，需要反查候选模式时使用。
作用：`--identify` 按长度与字符集给出候选模式编号与名称，不依赖计算后端。

已核对存在的模式号（输出均含 `Hash mode #<N>`）：`0`、`100`、`200`、`500`、`900`、`1000`、`1400`、`1700`、`1800`、`2200`、`3200`、`5600`、`7300`、`7500`、`9600`、`11600`、`13100`、`13400`、`16500`、`18200`、`22000`、`22001`。对应常见用途：

- 0：MD5
- 100：SHA-1；200：MySQL323；500：md5crypt
- 900：MD4（可用于验证 NT 哈希生成是否正确）
- 1000：NTLM；1400：SHA-256；1700：SHA-512；1800：sha512crypt
- 2200：EncFS (AES)（**不是** bcrypt）；3200：bcrypt（`$2a$`/`$2b$` 等）；5600：NetNTLMv2；7500：Kerberos 5 AS-REQ Pre-Auth
- 7300：IPMI2 RAKP HMAC-SHA1（同族 7350 为 HMAC-MD5）；9600：MS Office 2013；11600：7-Zip；13400：KeePass (KDBX v2/v3)
- 13100：Kerberos 5 TGS-REP（RC4）；18200：Kerberos 5 AS-REP（RC4）；22000：WPA-PBKDF2-PMKID+EAPOL；22001：WPA-PMK-PMKID+EAPOL
- 16500：JWT（HS256 等，受签名体长度影响）

## 选择模式的原则

- 模式必须与哈希字面长度和格式完全对应；拿 NTLM（32 位 hex）去跑 MD5 模式会得到假阴性。先用 `--identify` 或 [哈希识别.md](哈希识别.md)，再按 `--example-hashes -m N` 核对示例格式。
- 同一个摘要长度可能有多个算法候选（如 32 位 hex 可能是 MD5/MD4/NTLM），要结合来源判断。
- 带盐格式（`$1$…`、`$2b$…`、`$6$…`）必须用对应模式，不能剥离前缀。

## 文档与归档模式核对（R-KALI-067 补写）

以下模式号与示例格式按 hashcat 官方 `docs/hashcat-example-hashes.md`、帮助与 wiki 核对，未在本机重新执行（文档核对）；`--example-hashes` 仅查询帮助/示例，不运行破解，展示的示例哈希是公开测试向量，不要当成真实证据。

`hashcat --example-hashes -m 13400`
条件：核对 KeePass（KDBX v2/v3）哈希模式与示例格式时使用；`keepass2john` 提取的 `$keepass$*...` 行对应此模式。
作用：`--example-hashes -m 13400` 显示 `KeePass (KDBX v2/v3)` 及示例；`-m` 一次只接受一个模式号，不要写 `13400/11600` 这种斜杠组合。
`hashcat --example-hashes -m 11600`
条件：核对 7-Zip 加密归档哈希模式时使用；`7z2john` 输出 `$7z$...` 行对应此模式。
作用：显示 `7-Zip` 及示例；与 `$7z$` 前缀、盐/迭代字段一起核对，避免拿 ZIP/Office 模式套用。
`hashcat --example-hashes -m 9600`
条件：核对 MS Office 2013 文档哈希模式时使用；Office 2007/2010/更旧版本使用不同模式（9400/9500/9700/9800 等），先看 `office2john` 输出前缀与版本。
作用：显示 `MS Office 2013` 及 `$office$*2013*...` 示例；`$office$*2007*`/`*2010*`/`oldoffice$` 不能用 9600。
`hashcat --example-hashes -m 7300`
条件：核对 IPMI2 RAKP HMAC-SHA1 认证哈希模式时使用；同族 HMAC-MD5 为 7350。
作用：显示 `IPMI2 RAKP HMAC-SHA1` 及挑战/响应格式示例；先用 `--identify` 或示例结构核对长度/分隔符。
`hashcat --example-hashes -m 3200`
条件：核对 bcrypt 模式（`$2a$`/`$2b$`/`$2y$` 等 `$2*$` 前缀）时使用；不要与 2200（EncFS）或 WPA 模式混淆。
作用：显示 `bcrypt $2*$, Blowfish (Unix)` 及示例；bcrypt 是 3200，**不是 2200**。
`hashcat --example-hashes -m 2200`
条件：核对 EncFS (AES) 模式时使用；`$encfs$` 前缀属于 EncFS，不是 WPA 也不是 bcrypt。
作用：显示 `EncFS (AES)` 及 `$encfs$...` 示例；旧资料里“2200 bcrypt”的写法与当前模式表冲突，应按本命令核实并改用 3200 表示 bcrypt。
`hashcat --example-hashes -m 22000`
条件：核对 WPA-PBKDF2-PMKID+EAPOL 模式时使用；PMK 模式为 22001（候选为 64 位十六进制 PMK）。
作用：显示 `WPA-PBKDF2-PMKID+EAPOL` 及 `WPA*01*...`/`WPA*02*...` 示例；22000 不用于 bcrypt/EncFS。

## 无计算后端时的可用子集

- 无 OpenCL/CUDA 时，`--identify` 与 `--example-hashes` 仍可用；实际破解需先安装 OpenCL 运行时（如 `pocl-opencl-icd`），见 [hashcat运行管理.md](hashcat运行管理.md)。
- 无后端时 `hashcat -I` 会输出 `clGetPlatformIDs(): CL_PLATFORM_NOT_FOUND_KHR` 与 `ATTENTION! No OpenCL, HIP or CUDA compatible platform found.`。

## 预期输出与失败分支

- `--example-hashes -m <N>` 输出以 `Hash mode #<N>` 开头，后接模式名称与示例哈希。
- `--identify` 输出候选列表，形如 `模式号 | 名称 | 类型`（如 `900 | MD4 | Raw Hash`），无后端时结尾可能提示 `no potfile (hashcat did not run)`。
- `No devices found/left`：无可用计算后端，安装 OpenCL 或换 CPU 版 john（见 [John用法.md](John用法.md)）。
- `Token length exception`：哈希长度与该模式期望不符；核对是否漏了盐或前缀。
- `Exhausted`：字典跑完未命中，换字典或规则，或核对模式是否选对。
- `--example-hashes -m 13400/11600` 这类写法报参数错误：`-m` 一次只接受一个模式号；需要核对多个模式时逐条执行或写循环逐个调用，不要传斜杠组合。
- 模式号冲突导致 `Token length exception`/哈希无法加载：`2200` 是 EncFS (AES)，`3200` 是 bcrypt，`22000`/`22001` 是 WPA；Office 2013 为 `9600`（2007/2010/旧版分别用 9400/9500/9700/9800 等）；KeePass 为 `13400`、7-Zip 为 `11600`、IPMI2 HMAC-SHA1 为 `7300`（HMAC-MD5 为 7350）。按 `$encfs$`/`$2*$`/`$office$*2013*`/`$keepass$`/`$7z$` 前缀与 `--example-hashes -m <N>` 交叉核对，旧资料中的“2200 bcrypt”写法已与新表冲突。
- `--example-hashes` 打印的是公开测试向量，不是待破解的真实哈希；它不需要 GPU/OpenCL，核对完成后不要把示例哈希写入证据文件或与真实样本混用。

## 对应检测观测

- 离线破解不产生目标侧日志；在终端审计中关注对导出的 `*.hash`/`ntds.dit` 的读取与 hashcat 命令行。

## 来源与许可

- 模式号存在性依据 hashcat 7.x 实测；模式含义以 `hashcat --example-hashes` 与官方 wiki 为准；hashcat 采用 MIT 许可，项目补写部分按 MIT。
- 来源：hashcat 官方 `docs/hashcat-example-hashes.md`（模式号、名称与示例格式，核对 2200、3200、7300、7350、9600、11600、13400、22000、22001），<https://github.com/hashcat/hashcat/blob/master/docs/hashcat-example-hashes.md>；hashcat wiki，<https://hashcat.net/wiki/doku.php?id=hashcat>；Debian `hashcat(1)` 手册，<https://manpages.debian.org/testing/hashcat/hashcat.1.en.html>；取得 2026-12-28；R-KALI-067 补写命令为文档核对，仅核对模式号与示例前缀，未复制源码；许可按上游仓库。
