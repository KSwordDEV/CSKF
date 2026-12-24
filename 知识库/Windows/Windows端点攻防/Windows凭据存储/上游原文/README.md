# 上游原文：ghostpack/SharpDPAPI（Credential Manager、DPAPI 主密钥与 LSA 存储）

本目录保存 Windows 凭据管理器条目、DPAPI 用户/机器主密钥、Vault 与 LSA `DPAPI_SYSTEM` 存储路径及解密前提的公开实现原文，原文未改写、未翻译，保留上游 `LICENSE`。取得日期 2026-12-24；逐文件 SHA-256 见 [SHA256SUMS.txt](SHA256SUMS.txt)。仅静态保存与阅读，未编译或运行任何代码，未对任何主机执行凭据枚举或解密。

## 来源

| 项目 | 来源 URL | 固定提交 | 许可 | 文件说明 |
| --- | --- | --- | --- | --- |
| `SharpDPAPI/` | <https://github.com/ghostpack/SharpDPAPI> | `4428263fe85bb1fde1640b6208d11dff6db4fb55` | BSD-3-Clause（`LICENSE`，Copyright (c) 2018, Will Schroeder） | `LICENSE`（许可全文），以及 `SharpDPAPI/` 下 6 个 C# 源文件 |

选取文件：

- `SharpDPAPI/Commands/Credentials.cs`：`credentials` 命令入口，按 `/pvk`、`/mkfile`、`/password`、`/ntlm`、`/credkey` 取得主密钥后 triage 用户凭据条目。
- `SharpDPAPI/Commands/Masterkeys.cs`：`masterkeys` 命令入口，用户 DPAPI 主密钥文件 triage 与 `/pvk`（域备份密钥）、`/rpc`（MS-BKUP）等前提分支。
- `SharpDPAPI/Commands/Machinemasterkeys.cs`：`machinemasterkeys` 命令入口，调用 `Triage.TriageSystemMasterKeys(false)` 读取系统主密钥缓存。
- `SharpDPAPI/Commands/Vaults.cs`：`vaults` 命令入口，用户 DPAPI Vault triage 与主密钥来源分支。
- `SharpDPAPI/lib/LSADump.cs`：`LSADump.GetDPAPIKeys()` 读取 LSA `DPAPI_SYSTEM` 秘密并拆为前 20 字节机器密钥与后 20 字节用户密钥；`GetLSASecret()` 的 SYSTEM 提权前提。
- `SharpDPAPI/lib/Triage.cs`：用户/机器主密钥、`AppData\Local|Roaming\Microsoft\Credentials`、`...\Vault`、`System32\config\systemprofile`、`ServiceProfiles\LocalService|NetworkService`、`Policy.vpol` 等路径枚举逻辑。

## 许可说明

- 上游为 BSD-3-Clause，非 MIT：**独立归档，不并入自写 MIT 内容**。本目录原文保留原 `LICENSE` 与版权声明，中文补写另按本项目 MIT 许可撰写，不对上游代码做改写或再授权。
- 选取的是静态源码与许可文本，不含编译产物、二进制、`.git` 历史与 >5 MB 文件。

## 取得与校验

- 取得方式：`git clone --depth 1 https://github.com/ghostpack/SharpDPAPI.git` 到 `work/20261223-orchestrator/tmp/b07/SharpDPAPI`，按上表复制 6 个源文件 + `LICENSE`，未携带 Git 历史。
- 校验：在 `上游原文/` 目录用 PowerShell `Get-FileHash -Algorithm SHA256` 生成 `SHA256SUMS.txt`，格式 `<hash>  ./相对路径`；类 Unix 环境可用 `sha256sum -c SHA256SUMS.txt` 复验。
- 状态：仅静态摘录与阅读，无凭据提取、解密或实机审计输出。
