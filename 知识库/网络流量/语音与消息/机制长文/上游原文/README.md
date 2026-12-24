# 上游原文说明：IMS/VoLTE/SIP 机制长文（IETF RFC 与 3GPP 条款引用）

本目录归档 `机制长文/IMS_VoLTE与SIP注册呼叫.md` 引用的上游材料，取得与归档日期均为 **2026-12-24**。RFC 文件按上游原样保存；校验和见 [SHA256SUMS.txt](SHA256SUMS.txt)。各上游均非 MIT 许可，**独立归档，不并入自写 MIT 内容**。

## 来源 1：IETF RFC 纯文本

- 原始地址：`https://www.rfc-editor.org/rfc/rfc<编号>.txt`
- 取得方式：PowerShell `Invoke-WebRequest` 抓取 RFC Editor 官方纯文本后原样保存
- 许可与使用：版权归 IETF Trust 与各 RFC 作者，按 RFC 发布条款引用；独立归档，不并入自写 MIT 内容

| 文件 | 标题与时点 | 本专题用途 |
| --- | --- | --- |
| [RFC/rfc3261.txt](RFC/rfc3261.txt) | *SIP: Session Initiation Protocol*，Standards Track，2002-06 | SIP 注册（§10）、会话发起与 INVITE 事务（§13、§17）、HTTP Digest 认证与安全考虑（§22、§26.1.1） |
| [RFC/rfc3310.txt](RFC/rfc3310.txt) | *HTTP Digest Authentication Using Authentication and Key Agreement (AKA)*，Informational，2002-09 | IMS AKA 的认证向量、RAND/AUTN nonce、RES/XRES 与 AUTS 重同步（§2、§3.2–3.5） |
| [RFC/rfc3711.txt](RFC/rfc3711.txt) | *The Secure Real-time Transport Protocol (SRTP)*，Standards Track，2004-03 | SRTP 上下文、分组处理、重放保护与 SRTCP（§3、§3.3.2） |
| [RFC/rfc5764.txt](RFC/rfc5764.txt) | *The Secure Real-time Transport Protocol (SRTP) Extension for DTLS*，Standards Track，2010-05 | DTLS-SRTP 流程、`use_srtp` 扩展、密钥导出与 SDP 指纹（§3、§4、§8） |

## 来源 2：3GPP TS 23.228 与 TS 24.229（Rel-20，k20，仅条款引用）

- 原始地址：
  - `https://www.3gpp.org/ftp/Specs/archive/23_series/23.228/23228-k20.zip`
  - `https://www.3gpp.org/ftp/Specs/archive/24_series/24.229/24229-k20.zip`
- 取得方式：2026-12-24 通过 PowerShell `Invoke-WebRequest` 下载官方 zip，在工作暂存 `work/20261223-orchestrator/tmp/b23/` 中提取 docx 文本核对条款号与短句；**规范全文不归档、不入库**（3GPP 封面声明 `No part may be reproduced except as authorized by written permission` 与版权保留），主文档只作带条款号的短句引用与机制转述。
- 引用范围：TS 23.228 §4.0/4.2（IMS 参考架构、CSCF/HSS/AS 功能）、§4.2.4（ISC 接口）、§E.2.1/§Y.2.1（QCI/5QI 信令要求）、§W.4.1（初始注册流程）；TS 24.229 §5.1.1.2.2（IMS AKA 初始注册）、§5.1.1.4.2（IMS AKA 安全机制）、§5.2.2（P-CSCF 安全协商与 `Security-Client`/`Security-Server`/`Security-Verify`）。
- 许可与使用：版权归 3GPP Organizational Partners 所有；仅作短句引用，不复制规范全文。

## 未取得项

- GSMA RCC.07（RCS Universal Profile）需 GSMA 门户/注册下载，未归档；主文档按公开资料说明 RCS 的 SIP/MSRP 与能力发现机制，不引用其具体条款号。
- 3GPP TS 33.203（IMS 接入安全）、TS 23.203/23.501（QCI/5QI 映射表）、TS 26.114（AMR/MMTel 媒体）未单独下载；QCI/5QI 与 AMR 细节按 TS 23.228/24.229 的引用与公开资料整理。

## 校验

在 `上游原文/` 目录内核对：

```powershell
Get-Content SHA256SUMS.txt | ForEach-Object {
  $hash, $path = $_ -split '  ', 2
  (Get-FileHash -Algorithm SHA256 -Path $path).Hash.ToLower() -eq $hash
}
```

全部返回 `True` 表示归档文件与清单一致；`SHA256SUMS.txt` 自身未列入清单。
