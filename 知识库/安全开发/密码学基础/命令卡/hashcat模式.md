# hashcat 模式选择（R-CRY-12）

- 适用系统与版本：Linux/Windows/macOS；实测 hashcat v7.1.2（Kali Rolling 2026.3，WSL2，**无 OpenCL/CUDA 后端**，只能运行信息查询与 `--example-hashes`，实际破解命令在本机跑不起来）。
- 前提：只对自有或授权样本破解；哈希值来自已授权证据。
- 占位符：`<HASHFILE>`、`<WORDLIST>`。
- 证据状态：`--example-hashes` 模式号存在性为靶场实测（`work/redteam/lab-20261223/raw10.txt` 第 1–22 行、`raw3.txt` 第 37–55 行）；实际破解命令为文档核对（本机缺计算后端）。

## 常用模式号

```bash
# 用 --example-hashes -m <模式号> 查看该模式的名称和示例哈希，不依赖 GPU/OpenCL
hashcat --example-hashes -m 1000
# 按摘要值反查应该用哪个模式（本机可用的识别方式）
hashcat --identify <HASHFILE>
```

实测存在性（`--example-hashes -m <N>` 均输出 `Hash mode #N`）：`0`、`100`、`200`、`500`、`900`、`1000`、`1400`、`1700`、`1800`、`3200`、`5600`、`7500`、`13100`、`16500`、`18200`、`22000`。对应常见用途：

- 0：MD5（`raw3.txt` 中 `hashid` 也给出 `MD5 [Hashcat Mode: 0]`）
- 100：SHA-1；200：MySQL323；500：md5crypt
- 900：MD4（练习时用于验证 NT 哈希生成是否正确）
- 1000：NTLM；1400：SHA-256；1700：SHA-512；1800：sha512crypt
- 3200：bcrypt；5600：NetNTLMv2；7500：Kerberos 5 AS-REQ Pre-Auth
- 13100：Kerberos 5 TGS-REP（RC4）；18200：Kerberos 5 AS-REP（RC4）；22000：WPA-PBKDF2-PMKID+EAPOL
- 16500：JWT（HS256 等，受签名体长度影响）

## 选择模式的原则

- 模式必须与哈希字面长度和格式完全对应；拿 NTLM（32 位 hex）去跑 MD5 模式会得到假阴性。先用 `--identify` 或 [哈希识别.md](哈希识别.md)，再按 `--example-hashes -m N` 核对示例格式。
- 同一个摘要长度可能有多个算法候选（如 32 位 hex 可能是 MD5/MD4/NTLM），要结合来源判断。
- 带盐格式（`$1$…`、`$2b$…`、`$6$…`）必须用对应模式，不能剥离前缀。

## 本机限制（实测）

```text
clGetPlatformIDs(): CL_PLATFORM_NOT_FOUND_KHR
ATTENTION! No OpenCL, HIP or CUDA compatible platform found.
```

因此本机只做 `--identify` 与 `--example-hashes`；真正运行 `hashcat -m 0 -a 0` 这类破解命令前需先装 OpenCL 运行时（如 `pocl-opencl-icd`），见 [hashcat运行管理.md](hashcat运行管理.md)。

## 失败输出与下一分支

- `No devices found/left`：无可用计算后端，安装 OpenCL 或换 CPU 版 `john`（见 [John用法.md](John用法.md)）。
- `Token length exception`：哈希长度与该模式期望不符；核对是否漏了盐或前缀。
- `Exhausted`：字典跑完未命中，换字典或规则，或核对模式是否选对。

## 对应检测观测

- 离线破解不产生目标侧日志；在终端审计中关注对导出的 `*.hash`/`ntds.dit` 的读取与 hashcat 命令行。

## 来源与许可

- 模式存在性来自 hashcat v7.1.2 实测；模式含义以 `hashcat --example-hashes` 与官方 wiki 为准，MIT 许可。
