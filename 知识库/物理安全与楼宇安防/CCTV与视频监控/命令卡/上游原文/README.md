# 上游原文说明（R-DEEP-155 设备与 NVR 只读核对命令卡）

本目录保存 R-DEEP-155 只读命令卡引用的厂商安全通报（官方 HTML，无开源仓库 commit，按官方页面原文下载）与 NVD CVE 2.0 API 原始 JSON。全部文件按下载原样保存，逐文件 SHA-256 见 [SHA256SUMS.txt](SHA256SUMS.txt)。非 MIT 材料独立归档，不并入自写 MIT 内容；版权说明详见 [LICENSE-NOTICE.txt](LICENSE-NOTICE.txt)。

## 官方 HTML 通报

| 本地文件 | 原始 URL | 文档编号与版本/日期 | 取得时间 | 许可与适用条件 |
| --- | --- | --- | --- | --- |
| [ICSA-17-124-01-hikvision.html](ICSA-17-124-01-hikvision.html) | <https://www.cisa.gov/news-events/ics-advisories/icsa-17-124-01> | ICSA-17-124-01，2017-05-04 修订（Hikvision Cameras） | 2026-12-24 | CISA 公开通报（美国政府作品，页内第三方权利归原主）；仅作版本区间与默认口令/固件差异核对 |
| [ICSA-17-124-02-dahua.html](ICSA-17-124-02-dahua.html) | <https://www.cisa.gov/news-events/ics-advisories/icsa-17-124-02> | ICSA-17-124-02，2017 年发布（Dahua DVR/IP Cameras） | 2026-12-24 | CISA 公开通报；含 CWE-836（哈希替代口令 CVE-2017-7927）、CWE-260（配置文件口令 CVE-2017-7925）与「立即更改默认口令」建议 |
| [HSRC-201703-04-hikvision.html](HSRC-201703-04-hikvision.html) | 页面 canonical：<https://www.hikvision.com/en/support/cybersecurity/security-advisory/security-notification--privilege-escalating-vulnerability-in-cer/> | HSRC-201703-04，2017-03-10 发布、2017-03-12 更新（CVE-2017-7921/7923） | 2026-12-24 | 海康威视 All Rights Reserved，独立归档，不并入自写 MIT 内容；用于对比厂商修订版本号（如 `V5.4.41`/`V5.4.71`）与 CISA 版本号差异 |
| [DHCC-SA-202603-001-dahua-nvr.html](DHCC-SA-202603-001-dahua-nvr.html) | 实际抓取 URL：<https://www.dahuatech.com/about-dahua/trust-center/dahua-psirt/security-advisory-%E2%80%93-vulnerability-found-in-dahua-nvr-xvr-device>（HTML 内 canonical 仅指向站点 `/global`） | DHCC-SA-202603-001，V1.0，2026-03-18（CVE-2025-31703） | 2026-12-24 | 大华股份 All Rights Reserved，独立归档；用于物理串口 shell 提权、编译时间 Build Time 与 `260304` 固件包命名核对 |
| [DHCC-SA-202606-001-dahua-ca.html](DHCC-SA-202606-001-dahua-ca.html) | 实际抓取 URL：<https://www.dahuatech.com/about-dahua/trust-center/dahua-psirt/dhcc-sa-202606-001:-security-advisory-%E2%80%93-vulnerabilities-found-in-some-dahua-products>（HTML 内 canonical 仅指向站点 `/global`） | DHCC-SA-202606-001，V1.0，2026-06-10（CVE-2026-29114/29115/29116） | 2026-12-24 | 大华股份 All Rights Reserved，独立归档；用于设备 CA 根证书签发伪造证书与编译时间阈值、Cloud Upgrade 通道核对 |

## NVD CVE 2.0 原始记录（来源报告用）

- [NVD-CVE-2021-36260.json](NVD-CVE-2021-36260.json)：NVD API `<https://services.nvd.nist.gov/rest/json/cves/2.0?cveId=CVE-2021-36260>`，海康威视部分型号 Web 命令注入（CPE 上界使用闭区间 `versionEndIncluding`，`versionEndExcluding` 非空为 0 条），取得 2026-12-24。
- [NVD-CVE-2021-33045.json](NVD-CVE-2021-33045.json)：NVD API `<https://services.nvd.nist.gov/rest/json/cves/2.0?cveId=CVE-2021-33045>`，大华部分 IPC/NVR/XVR/VTO/VTH 登录认证绕过，CPE 含 `2.820.0000000.5.r.210705`、`4.001.0000005.1.r.210709` 等精确构建串（另含 VTO/VTH 条目，对讲方向可交叉引用），取得 2026-12-24。
- [NVD-CVE-2023-28811.json](NVD-CVE-2023-28811.json)：NVD API `<https://services.nvd.nist.gov/rest/json/cves/2.0?cveId=CVE-2023-28811>`，海康威视部分 NVR/DVR 密码找回功能缓冲区溢出（同一 LAN 触发），`versionEndExcluding` 如 `4.1.60`（具体型号各异），取得 2026-12-24。

NVD JSON 中 `versionEndExcluding`（开区间）与 `versionEndIncluding`（闭区间）可能混用；两者皆空或 CPE 版本字段为 `*` 时，表示 NVD 未给出明确版本上界，必须回到厂商安全通报与具体型号 Release Notes 核对，不能据此判定安全或受影响。自写 README 与许可说明采用 MIT；官方通报与厂商网页版权归原机构所有。
