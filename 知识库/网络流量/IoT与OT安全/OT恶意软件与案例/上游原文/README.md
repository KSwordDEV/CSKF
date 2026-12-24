# 上游原文说明：Pipedream / Incontroller 公开分析与 ATT&CK ICS 映射

本目录归档「OT 恶意软件与案例 / Pipedream 与 ICS 映射」专题引用的公开文档页面，取得日期均为 **2026-12-24**。页面按抓取原样保存，未改动字符；校验和见 [SHA256SUMS.txt](SHA256SUMS.txt)。

## 来源 1：CISA 联合网络安全公告 AA22-103A

- 文档：*APT Cyber Tools Targeting ICS/SCADA Devices*（2022-04-13），DOE、CISA、NSA、FBI 联合发布
- 原始地址：<https://www.cisa.gov/news-events/cybersecurity-advisories/aa22-103a>
- 取得方式：PowerShell `Invoke-WebRequest` 抓取官方 HTML 后原样保存
- 许可与使用：美国政府与发布机构版权；公告为公开防御通报，仅作离线对照与引用，**独立归档，不并入自写 MIT 内容**

| 文件 | 内容 |
| --- | --- |
| [cisa-aa22-103a.html](cisa-aa22-103a.html) | 公告正文、三大工具模块（Schneider Electric、OMRON、OPC UA）与附录 TTP 表 1–3 |

## 来源 2：MITRE ATT&CK for ICS 技术页面

- 文档：ATT&CK for ICS 技术 T0831、T0832、T0836、T0840、T0845 页面
- 原始地址：`https://attack.mitre.org/techniques/<ID>/`（T0831、T0832、T0836、T0840、T0845）
- 取得方式：PowerShell `Invoke-WebRequest` 抓取官方 HTML 后原样保存
- 许可与使用：页面与内容版权归 The MITRE Corporation；ATT&CK 为 MITRE 注册商标，按发布方条款引用，**独立归档，不并入自写 MIT 内容**

| 文件 | 技术名称 |
| --- | --- |
| [attack-T0831.html](attack-T0831.html) | Manipulation of Control（控制操纵） |
| [attack-T0832.html](attack-T0832.html) | Manipulation of View（视图操纵） |
| [attack-T0836.html](attack-T0836.html) | Modify Parameter（参数修改） |
| [attack-T0840.html](attack-T0840.html) | Network Connection Enumeration（网络连接枚举） |
| [attack-T0845.html](attack-T0845.html) | Program Upload（程序上传） |

## 未取得项

- Mandiant *INCONTROLLER* 与 Dragos *PIPEDREAM* 原始博客为商业分析页面，本目录未抓取正文，仅在主文档材料拆解中引用 CISA 公告的转述与链接；需要原报告细节时按发布方页面查阅。
- ATT&CK T0855 页面在 2026-12-24 抓取时重定向至 T1692/001，本目录未保存该重定向页。

## 来源 3：Industroyer / Industroyer2 与 TRITON 公开报告（本批新增）

以下页面与开源规则均为第三方材料，取得时间均为 **2026-12-24**，按抓取/克隆原样保存，独立归档，不并入自写 MIT 内容；对应正文 [Industroyer复盘.md](../Industroyer复盘.md) 与 [Triton复盘.md](../Triton复盘.md)。

### 官方公开报告 HTML（`文档/`）

| 文件 | 原始 URL | 发布者 / 用途 |
| --- | --- | --- |
| [文档/ESET-Industroyer-2017.html](文档/ESET-Industroyer-2017.html) | https://www.welivesecurity.com/2017/06/12/industroyer-biggest-threat-industrial-control-systems-since-stuxnet/ | ESET Research，2017-06-12，Industroyer 模块化结构与四类协议载荷 |
| [文档/ESET-Industroyer2-2022.html](文档/ESET-Industroyer2-2022.html) | https://www.welivesecurity.com/2022/04/12/industroyer2-industroyer-reloaded/ | ESET Research，2022-04-12，Industroyer2 仅 IEC 104、硬编码配置与时间线 |
| [文档/MITRE-ATT&CK-S0604-Industroyer.html](文档/MITRE-ATT&CK-S0604-Industroyer.html) | https://attack.mitre.org/software/S0604/ | MITRE ATT&CK，Industroyer（S0604）ICS/Enterprise 技术映射 |
| [文档/MITRE-ATT&CK-S1072-Industroyer2.html](文档/MITRE-ATT&CK-S1072-Industroyer2.html) | https://attack.mitre.org/software/S1072/ | MITRE ATT&CK，Industroyer2（S1072）ICS 技术映射 |
| [文档/MITRE-ATT&CK-C0030-Triton.html](文档/MITRE-ATT&CK-C0030-Triton.html) | https://attack.mitre.org/campaigns/C0030/ | MITRE ATT&CK，Triton Safety Instrumented System Attack（C0030）与 TEMP.Veles（G0088） |
| [文档/FireEye-TRITON-TriStation-2018.html](文档/FireEye-TRITON-TriStation-2018.html) | https://web.archive.org/web/20200618231942/https://www.fireeye.com/blog/threat-research/2018/06/totally-tubular-treatise-on-triton-and-tristation.html | FireEye / Mandiant，2018-06-07，经 Wayback Machine 存档的 TriStation 协议与 TRITON 脚本静态分析 |

许可与适用条件：ESET 与 FireEye/Mandiant 博客文章版权归原发布者，仅作离线阅读与事实核对，不转载为自写内容；MITRE ATT&CK 页面按发布方使用条款引用（© The MITRE Corporation，ATT&CK® 为注册商标）。

### DFIR_Resources_Industroyer2（Industroyer2 伴随擦除器 YARA 规则）

- 来源 URL：https://github.com/cado-security/DFIR_Resources_Industroyer2
- 固定提交：`7133b61f23954990d22c6bd85de0e26871427425`（`main` 浅克隆，无 tag）；取得时间 2026-12-24
- 许可：Apache 2.0（见 `DFIR_Resources_Industroyer2/LICENSE`）；独立归档，不并入自写 MIT 内容
- 适用条件：仅静态摘录 YARA 规则名称、匹配字符串与伴随擦除器关系；不运行规则扫描真实资产，不包含恶意样本二进制

| 文件 | 用途 |
| --- | --- |
| `DFIR_Resources_Industroyer2/LICENSE` | Apache 2.0 许可全文 |
| `DFIR_Resources_Industroyer2/README.md` | 项目说明 |
| `DFIR_Resources_Industroyer2/YARA/AWFULSHRED.yara` | AWFULSHRED 擦除器 YARA 规则 |
| `DFIR_Resources_Industroyer2/YARA/ORCSHRED.yara` | ORCSHRED 擦除器 YARA 规则 |
| `DFIR_Resources_Industroyer2/YARA/POWERGAP.yara` | POWERGAP 加载器 YARA 规则 |
| `DFIR_Resources_Industroyer2/YARA/SOLOSHRED.yara` | SOLOSHRED 擦除器 YARA 规则 |

### 本批未取得项

- ESET 白皮书 `Win32/Industroyer: A new threat for industrial control systems` 完整 PDF 与 Mandiant `TRITON: The First ICS Cyber Attack on Safety Instrument Systems` 报告 PDF：仅保存官方公开 HTML 页面与 ATT&CK 技术映射，未复制 PDF 全文；未核对的字段标为「写卡时核对」。
- TriStation 协议官方规范与 Triconex 控制器固件：闭源，本库只引用 FireEye 公开静态分析中的报文字段，不提供协议实现或复现步骤。

## 校验

在 `上游原文/` 目录内核对：

```powershell
Get-Content SHA256SUMS.txt | ForEach-Object {
  $hash, $path = $_ -split '  ', 2
  (Get-FileHash -Algorithm SHA256 -Path $path).Hash.ToLower() -eq $hash
}
```

全部返回 `True` 表示归档文件与清单一致；`SHA256SUMS.txt` 自身未列入清单。
