# 上游原文说明：外传通道（TA0010 及 C2/替代协议/DNS/云存储/Webhook/USB 外传技术页）

本目录取得日期 **2026-12-24**。HTML 文件由 `Invoke-WebRequest` / `urllib` 从 MITRE ATT&CK 官网原样抓取保存，未改动；文件校验见同目录 `SHA256SUMS.txt`（`<sha256>  <相对路径>` 两空格分隔，路径相对本目录，不含 `README.md` 与 `SHA256SUMS.txt`）。

## 来源、版本与许可

- 原始 URL 规则：战术页 `https://attack.mitre.org/tactics/<TA####>/`，技术页 `https://attack.mitre.org/techniques/<T####>/`，子技术页 `https://attack.mitre.org/techniques/<T####>/<###>/`；抓取日期 2026-12-24。
- 版本：页面底部标注 `ATT&CK content v20.2`（网站 `v5.2.2`）；对应 `mitre-attack/attack-stix-data` 标签 `v20.2`、提交 `1a83e72713353005cd271abcf6a7ff18dae2e80f`。
- 许可：MITRE ATT&CK 许可（全文见 [ATTACK-LICENSE.txt](ATTACK-LICENSE.txt)，逐字节复制自库内 `方法论/ATT&CK/上游原文/attack-stix-data-v20.2/LICENSE.txt`）。许可要求再分发时复现版权声明与许可声明：`© 2026 The MITRE Corporation. This work is reproduced and distributed with the permission of The MITRE Corporation.` **独立归档，不并入自写 MIT 内容**。
- 适用条件：仅用于授权演练、隔离靶场与检测规则设计的静态查阅；页面为带导航栏与页脚的 HTML 快照，未抓取内嵌 JS/CSS/图片与外部参考文献全文。

## 文件说明

| 相对路径 | 内容 |
| --- | --- |
| `ATTACK-LICENSE.txt` | MITRE ATT&CK 许可原文。 |
| `文档/TA0010.html` | ATT&CK 官方页面快照（见主文档对应小节） |
| `文档/T1041.html` | ATT&CK 官方页面快照（见主文档对应小节） |
| `文档/T1048.html` | ATT&CK 官方页面快照（见主文档对应小节） |
| `文档/T1048.001.html` | ATT&CK 官方页面快照（见主文档对应小节） |
| `文档/T1048.002.html` | ATT&CK 官方页面快照（见主文档对应小节） |
| `文档/T1048.003.html` | ATT&CK 官方页面快照（见主文档对应小节） |
| `文档/T1071.004.html` | ATT&CK 官方页面快照（见主文档对应小节） |
| `文档/T1567.html` | ATT&CK 官方页面快照（见主文档对应小节） |
| `文档/T1567.001.html` | ATT&CK 官方页面快照（见主文档对应小节） |
| `文档/T1567.002.html` | ATT&CK 官方页面快照（见主文档对应小节） |
| `文档/T1567.004.html` | ATT&CK 官方页面快照（见主文档对应小节） |
| `文档/T1052.html` | ATT&CK 官方页面快照（见主文档对应小节） |
| `文档/T1052.001.html` | ATT&CK 官方页面快照（见主文档对应小节） |
| `文档/T1030.html` | ATT&CK 官方页面快照（见主文档对应小节） |
| `文档/T1020.html` | ATT&CK 官方页面快照（见主文档对应小节） |
| `文档/T1537.html` | ATT&CK 官方页面快照（见主文档对应小节） |

## 备注

- v20.2 中 `T1567.001` 为 Exfiltration to Code Repository（非旧版 Dropbox 标题）；`T1048` 仅有 `.001`–`.003` 三个子技术（`.004` 页面返回 404，未取得）。邮件/SMTP 外传归在 `T1048` 替代协议描述（FTP、SMTP、HTTP/S、DNS、SMB 等）与 `T1048.003` 明文非 C2 协议下，SMTP 邮件网关与代理观测点结合主文档表格核对。
