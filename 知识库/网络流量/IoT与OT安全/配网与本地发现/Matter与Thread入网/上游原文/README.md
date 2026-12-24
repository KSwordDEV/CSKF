# 上游原文说明：Matter 与 Thread 入网

本目录归档「Matter 与 Thread 入网」引用的 connectedhomeip、OpenThread 上游源码及官方规范公开页面，取得与归档日期均为 **2026-12-24**。所有文件按上游原样保存，未改动字符；校验和见 [SHA256SUMS.txt](SHA256SUMS.txt)。

## 来源 1：connectedhomeip（Matter SDK）

- 仓库：<https://github.com/project-chip/connectedhomeip>
- 固定标签：`v1.4.2.0`，标签对象 `06523c22640ceb8b89f9a11ff2325a4481a178a3`（`git clone --depth 1 --filter=blob:none --no-checkout --branch v1.4.2.0`，再按路径 `git archive` 提取）
- 取得方式：仅提取与入网、设备证明、证书转换相关的 4 个源文件与 `LICENSE`；排除 vendor、二进制、私钥与 >5 MB 文件
- 许可：Apache License 2.0，原文见 [connectedhomeip-v1.4.2.0/LICENSE](connectedhomeip-v1.4.2.0/LICENSE)
- 说明：**独立归档，不并入自写 MIT 内容**；保留署名、许可与专利条款说明。

| 文件 | 内容 |
| --- | --- |
| [connectedhomeip-v1.4.2.0/src/app/clusters/administrator-commissioning-server/AdministratorCommissioningLogic.cpp](connectedhomeip-v1.4.2.0/src/app/clusters/administrator-commissioning-server/AdministratorCommissioningLogic.cpp) | `OpenCommissioningWindow`/`OpenBasicCommissioningWindow` 的窗口占用、`commissioningTimeout` 上下限与 PAKE 校验器检查 |
| [connectedhomeip-v1.4.2.0/src/credentials/DeviceAttestationConstructor.cpp](connectedhomeip-v1.4.2.0/src/credentials/DeviceAttestationConstructor.cpp) | `ConstructAttestationElements`/`DeconstructAttestationElements` 的 CD、attestation nonce、timestamp TLV 组装与完整性检查 |
| [connectedhomeip-v1.4.2.0/src/credentials/CHIPCertFromX509.cpp](connectedhomeip-v1.4.2.0/src/credentials/CHIPCertFromX509.cpp) | X.509 到 Matter 证书 TLV 的转换，检查主题公钥算法、Authority/Subject Key Identifier 与 KeyUsage |
| [connectedhomeip-v1.4.2.0/src/credentials/attestation_verifier/DefaultDeviceAttestationVerifier.cpp](connectedhomeip-v1.4.2.0/src/credentials/attestation_verifier/DefaultDeviceAttestationVerifier.cpp) | PAA/PAI/DAC 与 CD 签名公钥、开发/正式 CD 信任根常量与验证入口 |
| [connectedhomeip-v1.4.2.0/LICENSE](connectedhomeip-v1.4.2.0/LICENSE) | Apache-2.0 许可原文 |

## 来源 2：OpenThread（Thread 认证参考实现）

- 仓库：<https://github.com/openthread/openthread>
- 固定标签：`thread-reference-20250612`，标签对象 `0a46eb7a0b4230ca9fc7f10609f70da5d6925a7f`，检出提交 `8a19434b8ae56ed5ffbc931d3f1aa212823633c6`（`git clone --depth 1 --filter=blob:none --no-checkout --branch thread-reference-20250612`）
- 取得方式：按路径 `git archive` 提取 3 个 MeshCoP 源文件与 `LICENSE`；排除 vendor、二进制与 >5 MB 文件
- 许可：BSD 3-Clause License，原文见 [openthread-thread-reference-20250612/LICENSE](openthread-thread-reference-20250612/LICENSE)
- 说明：**独立归档，不并入自写 MIT 内容**；保留版权声明与免责条款。

| 文件 | 内容 |
| --- | --- |
| [openthread-thread-reference-20250612/src/core/meshcop/joiner.cpp](openthread-thread-reference-20250612/src/core/meshcop/joiner.cpp) | `Joiner::Start`、`SetDiscerner`、`PrepareJoinerFinalizeMessage` 与 steering data 哈希过滤 |
| [openthread-thread-reference-20250612/src/core/meshcop/commissioner.cpp](openthread-thread-reference-20250612/src/core/meshcop/commissioner.cpp) | `SignalJoinerEvent`、加入者会话/过期定时器与连接事件回调 |
| [openthread-thread-reference-20250612/src/core/meshcop/joiner_router.cpp](openthread-thread-reference-20250612/src/core/meshcop/joiner_router.cpp) | Joiner Router 转发与 DTLS 会话中继 |
| [openthread-thread-reference-20250612/LICENSE](openthread-thread-reference-20250612/LICENSE) | BSD 3-Clause 许可原文 |

## 来源 3：官方规范公开页面（HTML 原样保存）

Matter 1.4 Core Spec、Thread 1.4 与 Zigbee 3.0 规范全文需 CSA / Thread Group / Connectivity Standards Alliance 成员下载，本目录仅保存官方公开页面 HTML 作版本与范围核对，不伪造规范条款原文。

| 文件 | 原始 URL | 内容 |
| --- | --- | --- |
| [Matter-CSA.html](Matter-CSA.html) | <https://csa-iot.org/all-solutions/matter/> | CSA Matter 官方介绍页（取得日期 2026-12-24） |
| [Thread-Group.html](Thread-Group.html) | <https://www.threadgroup.org/What-is-Thread/Thread-Benefits> | Thread Group 官方介绍页（取得日期 2026-12-24） |

许可与使用：页面版权归 CSA 与 Thread Group；**独立归档，不并入自写 MIT 内容**。

## 校验

在 `上游原文/` 目录内核对：

```powershell
Get-Content SHA256SUMS.txt | ForEach-Object {
  $hash, $path = $_ -split '  ', 2
  (Get-FileHash -Algorithm SHA256 -Path $path).Hash.ToLower() -eq $hash
}
```

全部返回 `True` 表示归档文件与清单一致；`SHA256SUMS.txt` 自身未列入清单。
