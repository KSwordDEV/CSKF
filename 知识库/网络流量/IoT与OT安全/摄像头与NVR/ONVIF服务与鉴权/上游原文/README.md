# 上游原文说明：ONVIF 服务与 WS-Security 鉴权

本目录为 R-DEEP-012「摄像头与 NVR / ONVIF 服务与鉴权」的静态归档，保存 ONVIF 官方公开规范 PDF 与 Genivia gSOAP WS-Security 官方文档 HTML。全部内容仅做文档条款静态核对与 SHA-256 校验；未编译或运行 gSOAP，未向任何真实摄像头/NVR 发送 SOAP、RTSP 或 HTTP 请求，未做探测或抓包。

取得日期：2026-12-24。证据状态：`文档核对`。

## 版本说明与 2.12/2.13 缺口

任务要求引用 ONVIF Core Specification 2.12/2.13。核查 ONVIF 官方站与 Wayback Machine 时，`ONVIF-Core-Specification.pdf` 可取得的归档快照为 20.12、21.12、22.12、23.12、24.12 及当前的 26.06；未找到标题为 2.12/2.13 的公开 PDF（常见推测路径如 `ONVIF-Core-Specification-v212.pdf`、`-v213.pdf`、`DocMap-2.12.html` 均返回 404，Wayback 也无对应快照）。因此本目录不以推测版本号伪造原件，改为归档与主题直接相关的官方文档，并在主文档注明 2.12/2.13 未取得：

- ONVIF Core Specification 23.12（2023-12，归档自官方 PDF 的 Wayback 快照）：Device Management、WS-Security UsernameToken、HTTP Digest、发现与能力字段；
- ONVIF Media Service Specification 24.12（2024-12）：`GetStreamUri`、Profile 令牌与媒体访问类；
- ONVIF Streaming Specification 26.06（2026-06）：RTSP/RTSP over WebSocket、流鉴权与访问类；
- ONVIF Profile T v1.0、Profile S v1.3、Profile G v1.1 官方 PDF：三类 Profile 对实时流、录像回放与发现能力的强制要求。

若后续取得 2.12/2.13 官方 PDF，应以对应版本替换或补充后再引用条款页码。

## ONVIF 官方规范

- 许可：各 PDF 第 2 页版权声明为 “Copyright © 2008-2023/2024/2026 ONVIF™ All rights reserved.”，允许在保留版权声明、许可与免责声明的前提下复制、分发、发布或展示，但**不授予修改文档的许可**。`ONVIF/LICENSE.txt` 为 Core 23.12 PDF 第 2 页版权段的原文抽取。**独立归档，不并入自写 MIT 内容**。
- 归档文件（6 份 PDF + `LICENSE.txt`）：
  - `ONVIF/LICENSE.txt`
  - `ONVIF/ONVIF-Core-Specification-23.12.pdf`，来源：<https://web.archive.org/web/20240110074845id_/http://www.onvif.org/specs/core/ONVIF-Core-Specification.pdf>（原始 URL <https://www.onvif.org/specs/core/ONVIF-Core-Specification.pdf> 的 2024-01-10 快照；PDF 首页标注 Version 23.12、December 2023）
  - `ONVIF/ONVIF-Media-Service-Spec-24.12.pdf`，来源：<https://www.onvif.org/specs/srv/media/ONVIF-Media-Service-Spec.pdf>（PDF 首页标注 Version 24.12、December 2024）
  - `ONVIF/ONVIF-Streaming-Spec-26.06.pdf`，来源：<https://www.onvif.org/specs/stream/ONVIF-Streaming-Spec.pdf>（PDF 首页标注 Version 26.06、June 2026）
  - `ONVIF/ONVIF_Profile_T_Specification_v1-0.pdf`，来源：<https://www.onvif.org/wp-content/uploads/2018/09/ONVIF_Profile_T_Specification_v1-0.pdf>
  - `ONVIF/ONVIF_Profile_S_Specification_v1-3.pdf`，来源：<https://www.onvif.org/wp-content/uploads/2019/12/ONVIF_Profile_-S_Specification_v1-3.pdf>
  - `ONVIF/ONVIF_Profile_G_Specification_v1-1.pdf`，来源：<https://www.onvif.org/wp-content/uploads/2025/11/ONVIF-Profile-G-Specification-v1-1.pdf>

## gSOAP WS-Security 文档

- 上游仓库：<https://github.com/Genivia/gsoap>，分支 `master`，提交 `066ab115819d6bf640673c9fd9f3794a698868ae`（提交时间 `2023-12-22T10:08:53-05:00`）。该仓库仅含 README/文档入口，不含 `wsseapi.c` 等源码，故本目录改为归档 Genivia 官网公开文档页面，不声明已归档 gSOAP 源码。
- 许可：Genivia 官方 README 与产品页声明 gSOAP 采用商业许可或 GPLv2 双许可；文档页尾为 “Copyright (C) 2026, Robert van Engelen, Genivia Inc., All Rights Reserved.”。`LICENSE-GPL-2.0.txt` 为 GNU 官方 GPLv2 文本（<https://www.gnu.org/licenses/old-licenses/gpl-2.0.txt>），用于保留开源分支许可原文。**独立归档，不并入自写 MIT 内容**。
- 归档文件：
  - `gSOAP/gsoap-wsse.html`，来源：<https://www.genivia.com/doc/wsse/html/wsse.html>，gSOAP WS-Security 插件文档（用户名令牌、时间戳、密码摘要、防重放说明）
  - `gSOAP/gsoap-products.html`，来源：<https://www.genivia.com/products.html>，Genivia 产品与许可说明页
  - `gSOAP/LICENSE-GPL-2.0.txt`

## 文件与校验

全部归档文件见 `SHA256SUMS.txt`，共 10 个文件，格式为 64 位小写 SHA-256、两个空格、相对本目录路径（UTF-8，LF 换行）。在本目录可用 PowerShell 复核：

```powershell
Get-Content SHA256SUMS.txt | ForEach-Object {
  $hash, $path = $_ -split '  ', 2
  $actual = (Get-FileHash -Algorithm SHA256 -Path $path).Hash.ToLower()
  "{0}  {1}" -f ($(if ($hash -eq $actual) { 'OK  ' } else { 'FAIL' })), $path
}
```

## 适用条件与缺口

- 仅用于自有或已获授权的 ONVIF 设备/隔离实验网段的只读查询与日志核对；不得对第三方摄像头、NVR 或网络发起口令猜测、重放、未授权访问或配置修改。
- 2.12/2.13 条款编号未取得，主文档引用的是相邻版本（Core 23.12、Media 24.12、Streaming 26.06）与 Profile 规范页码；不同固件实现的命令子集、鉴权组合与默认访问策略可能不同，需写卡时核对。
- 未验证 gSOAP 二进制或插件功能；`gsoap-wsse.html` 中示例代码只作文档引用，不复制为可运行脚本。
