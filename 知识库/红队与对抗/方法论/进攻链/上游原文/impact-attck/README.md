# 上游原文说明：影响与企业/工控影响战术页（TA0040、TA0105、TA0107 及代表技术）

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
| `文档/TA0040.html` | ATT&CK 官方页面快照（见主文档对应小节） |
| `文档/T1486.html` | ATT&CK 官方页面快照（见主文档对应小节） |
| `文档/T1485.html` | ATT&CK 官方页面快照（见主文档对应小节） |
| `文档/T1561.html` | ATT&CK 官方页面快照（见主文档对应小节） |
| `文档/T1489.html` | ATT&CK 官方页面快照（见主文档对应小节） |
| `文档/T1490.html` | ATT&CK 官方页面快照（见主文档对应小节） |
| `文档/T1529.html` | ATT&CK 官方页面快照（见主文档对应小节） |
| `文档/T1491.html` | ATT&CK 官方页面快照（见主文档对应小节） |
| `文档/T1496.html` | ATT&CK 官方页面快照（见主文档对应小节） |
| `文档/T1565.html` | ATT&CK 官方页面快照（见主文档对应小节） |
| `文档/T1495.html` | ATT&CK 官方页面快照（见主文档对应小节） |
| `文档/T1667.html` | ATT&CK 官方页面快照（见主文档对应小节） |
| `文档/TA0105.html` | ATT&CK 官方页面快照（见主文档对应小节） |
| `文档/T0831.html` | ATT&CK 官方页面快照（见主文档对应小节） |
| `文档/T0832.html` | ATT&CK 官方页面快照（见主文档对应小节） |
| `文档/T0826.html` | ATT&CK 官方页面快照（见主文档对应小节） |
| `文档/TA0107.html` | ATT&CK 官方页面快照（见主文档对应小节） |
| `文档/T0816.html` | ATT&CK 官方页面快照（见主文档对应小节） |

## 备注

- **v20.2 编号核对**：`T1485` 为 Data Destruction，`T1561` 为 Disk Wipe（子技术 `.001` Disk Content Wipe、`.002` Disk Structure Wipe）；`T1667` 为 Email Bombing；ICS 影响战术是 `TA0105` Impact，`TA0106` 为 Impair Process Control，`TA0107` 为 Inhibit Response Function（`T0816` Device Restart/Shutdown 属 `TA0107`），与 Enterprise `TA0040` 不同。
