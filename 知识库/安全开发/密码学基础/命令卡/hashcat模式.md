# hashcat 模式选择（R-CRY-12）

- 服务：离线哈希破解（hashcat 模式选择） ｜ 端口：— ｜ 动作：查询哈希模式号与示例、用 `--identify` 反查候选模式 ｜ 工具：`hashcat` ｜ 适用系统与版本：hashcat 7.x（Linux/Windows/macOS） ｜ 前提：只对自有或授权样本破解；哈希值来自已授权证据 ｜ 占位符：`<HASHFILE>`、`<N>` ｜ 证据状态：靶场实测

## 常用模式号

`hashcat --example-hashes -m 1000`
条件：需要确认某模式号是否存在、查看名称与示例哈希时使用；不依赖 GPU/OpenCL。
作用：`--example-hashes -m <模式号>` 打印 `Hash mode #<N>`、名称与示例哈希，用于核对模式与哈希格式是否对应。

`hashcat --identify <HASHFILE>`
条件：给出未知哈希或哈希文件，需要反查候选模式时使用。
作用：`--identify` 按长度与字符集给出候选模式编号与名称，不依赖计算后端。

已核对存在的模式号（输出均含 `Hash mode #<N>`）：`0`、`100`、`200`、`500`、`900`、`1000`、`1400`、`1700`、`1800`、`3200`、`5600`、`7500`、`13100`、`16500`、`18200`、`22000`。对应常见用途：

- 0：MD5
- 100：SHA-1；200：MySQL323；500：md5crypt
- 900：MD4（可用于验证 NT 哈希生成是否正确）
- 1000：NTLM；1400：SHA-256；1700：SHA-512；1800：sha512crypt
- 3200：bcrypt；5600：NetNTLMv2；7500：Kerberos 5 AS-REQ Pre-Auth
- 13100：Kerberos 5 TGS-REP（RC4）；18200：Kerberos 5 AS-REP（RC4）；22000：WPA-PBKDF2-PMKID+EAPOL
- 16500：JWT（HS256 等，受签名体长度影响）

## 选择模式的原则

- 模式必须与哈希字面长度和格式完全对应；拿 NTLM（32 位 hex）去跑 MD5 模式会得到假阴性。先用 `--identify` 或 [哈希识别.md](哈希识别.md)，再按 `--example-hashes -m N` 核对示例格式。
- 同一个摘要长度可能有多个算法候选（如 32 位 hex 可能是 MD5/MD4/NTLM），要结合来源判断。
- 带盐格式（`$1$…`、`$2b$…`、`$6$…`）必须用对应模式，不能剥离前缀。

## 无计算后端时的可用子集

- 无 OpenCL/CUDA 时，`--identify` 与 `--example-hashes` 仍可用；实际破解需先安装 OpenCL 运行时（如 `pocl-opencl-icd`），见 [hashcat运行管理.md](hashcat运行管理.md)。
- 无后端时 `hashcat -I` 会输出 `clGetPlatformIDs(): CL_PLATFORM_NOT_FOUND_KHR` 与 `ATTENTION! No OpenCL, HIP or CUDA compatible platform found.`。

## 预期输出与失败分支

- `--example-hashes -m <N>` 输出以 `Hash mode #<N>` 开头，后接模式名称与示例哈希。
- `--identify` 输出候选列表，形如 `<模式号> | <名称> | <类型>`（如 `900 | MD4 | Raw Hash`），无后端时结尾可能提示 `no potfile (hashcat did not run)`。
- `No devices found/left`：无可用计算后端，安装 OpenCL 或换 CPU 版 john（见 [John用法.md](John用法.md)）。
- `Token length exception`：哈希长度与该模式期望不符；核对是否漏了盐或前缀。
- `Exhausted`：字典跑完未命中，换字典或规则，或核对模式是否选对。

## 对应检测观测

- 离线破解不产生目标侧日志；在终端审计中关注对导出的 `*.hash`/`ntds.dit` 的读取与 hashcat 命令行。

## 来源与许可

- 模式号存在性依据 hashcat 7.x 实测；模式含义以 `hashcat --example-hashes` 与官方 wiki 为准；hashcat 采用 MIT 许可，项目补写部分按 MIT。
