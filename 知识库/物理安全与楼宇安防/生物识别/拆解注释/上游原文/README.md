# 活体与 UV 信任链拆解上游原文说明

本目录归档 [活体与UV信任链.md](../活体与UV信任链.md) 依据的规范源码、库源码与官方公开文档；取得时间 2026-12-24，逐文件 SHA-256 见 [SHA256SUMS.txt](SHA256SUMS.txt)。

## 来源、固定提交与许可

| 目录/文件 | 来源与 URL | 固定提交 / 版本 | 许可 | 适用条件 |
| --- | --- | --- | --- | --- |
| `w3c-webauthn/` | `w3c/webauthn`，<https://github.com/w3c/webauthn> | `2769f8cc0573b64b46c466ed3c84b087f59f74d3` | W3C Software and Document License（`LICENSE.md`） | 独立归档，不并入自写 MIT 内容；仅作 UV/UP 标志与 `uvInitialized` 信任关系的静态摘录 |
| `duo-labs-py_webauthn/` | `duo-labs/py_webauthn`，<https://github.com/duo-labs/py_webauthn> | `79ff4533e6b1d54271a9da45ac5d91d51f198104` | BSD-3-Clause（`LICENSE`） | 独立归档，不并入自写 MIT 内容；仅作 `authData` 解析与 UV 强校验的静态摘录 |
| `Microsoft-WindowsHello-EnhancedSignInSecurity.html` | Microsoft Learn 官方页面，<https://learn.microsoft.com/en-us/windows-hardware/design/device-experiences/windows-hello-enhanced-sign-in-security> | 2026-12-24 抓取 | 微软文档使用条款（原文保留，仅作引用） | 官方公开文档；用于核对 VBS/TPM 2.0 与生物特征模板加密绑定 |
| `Microsoft-WindowsHello.html` | Microsoft Learn 官方页面，<https://learn.microsoft.com/en-us/windows-hardware/design/device-experiences/windows-hello> | 2026-12-24 抓取 | 微软文档使用条款（原文保留，仅作引用） | 官方公开文档；用于核对 Windows Hello 与伴随设备框架 |

## 文件说明

- `w3c-webauthn/index.bs`：WebAuthn 规范源文件，含 `authData` 布局与 bit 0（UP）/bit 2（UV）定义（L4704-4726、L4763-4778）、`uvInitialized` 与首次 UV 信任建立（L1113-1127）、`UserVerificationRequirement`（L4381-4397）。
- `duo-labs-py_webauthn/webauthn/helpers/parse_authenticator_data.py`：`parse_authenticator_data` 对 37 字节最小结构、`flags.uv = flags_bytes & (1 << 2)` 与 AAGUID/credentialId 的解析。
- `duo-labs-py_webauthn/webauthn/authentication/verify_authentication_response.py`：`require_user_verification` 参数与 `if require_user_verification and not auth_data.flags.uv` 拒绝分支。
- `duo-labs-py_webauthn/webauthn/helpers/structs.py`：`AuthenticatorDataFlags` 等数据结构定义。
- `Microsoft-WindowsHello-EnhancedSignInSecurity.html`：ESS 的 VBS 内存隔离、人脸模板在 VBS 内生成并加密落盘、match-on-sensor 指纹传感器证书与会话、VBS 到 TPM 2.0 安全通道授权 Windows Hello 密钥。
- `Microsoft-WindowsHello.html`：Windows Hello 概览与伴随设备框架说明。

## 排除范围与校验

未复制 `vendor/`、二进制、测试向量与构建脚本；单文件均小于 5 MB。ISO/IEC 30107-3 PAD 等级概述见 [机制与源码拆解.md](../../机制与源码拆解.md)，本目录未复制 ISO 标准正文（官方页面 403）。

复验方式：在本目录逐文件比对 [SHA256SUMS.txt](SHA256SUMS.txt)，或在克隆目录执行 `git -C <克隆目录> rev-parse HEAD` 核对提交号。
