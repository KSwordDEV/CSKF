# 子域接管：上游原文清单

本目录归档三组互补上游：OWASP WSTG 的子域接管方法与攻击面 DNS 枚举章节（机制、流程与授权边界）、`EdOverflow/can-i-take-over-xyz` 的指纹 JSON 与说明 README（社区众包状态与误报/边界提示）、`projectdiscovery/nuclei-templates` 的 5 个代表性接管模板（真实 HTTP/DNS 匹配器与排除条件）。全部文件原样导出或复制，未改动行尾与末尾 `# digest:` 签名行；哈希见 [SHA256SUMS.txt](SHA256SUMS.txt)。

## 来源、固定版本与许可

| 项目子目录 | 来源 URL | 固定 commit | 提交时间 | 取得时间 | 许可 |
| --- | --- | --- | --- | --- | --- |
| `wstg/` | `https://github.com/OWASP/wstg`（`git clone --depth 1`） | `9416755578669d3ba84bfcd95b88f32581debaa3` | `2026-12-23T17:51:44-05:00` | 2026-12-24 | CC BY-SA 4.0（[wstg/LICENSE](wstg/LICENSE)，20,561 字节） |
| `can-i-take-over-xyz/` | `https://github.com/EdOverflow/can-i-take-over-xyz`（`git clone --depth 1`） | `f16132c2e09b6e7339a469139f8997b94bf4a566` | `2026-12-12T15:00:50Z` | 2026-12-24 | CC BY 4.0（Attribution 4.0 International，[can-i-take-over-xyz/LICENSE](can-i-take-over-xyz/LICENSE)，18,658 字节） |
| `nuclei-templates/` | `https://github.com/projectdiscovery/nuclei-templates`（`git clone --depth 1 --filter=blob:none --sparse`） | `3f130a3796fd5cccfddc640a7177ef9e90a493df` | `2026-12-24T03:08:17Z` | 2026-12-24 | MIT（原文件名为 `LICENSE.md`，归档复制为 [nuclei-templates/LICENSE](nuclei-templates/LICENSE)，1,079 字节，内容不变） |

- 非 MIT 上游（WSTG 的 CC BY-SA 4.0、`can-i-take-over-xyz` 的 CC BY 4.0）均**独立归档，不并入自写 MIT 内容**；其数据与文字保留原许可与署名条件。`nuclei-templates` 为 MIT。
- 三个上游都是“线索/候选生成器”而非接管事实裁判：`can-i-take-over-xyz` 在 README 明确声明不对正确性负责（`README.md:3–9`），不同项目对同一服务的结论可能冲突，正文专门逐条对照了这类冲突。

## 文件说明

### `wstg/`（2 个章节文件 + LICENSE）

| 库内文件 | 上游原始路径 | 角色 |
| --- | --- | --- |
| [08-Subdomain_Takeover.md](wstg/document/06-Configuration_and_Deployment_Management/08-Subdomain_Takeover.md) | `document/06-Configuration_and_Deployment_Management/08-Subdomain_Takeover.md` | 接管成立两条件（记录指向不存在/非活动外部资源 + 服务商域名归属验证不当）、`A`/`CNAME`/`MX`/`NS`/`TXT` 影响与 `NS` 接管最高危、CNAME 指向过期域名场景、三阶段测试（枚举→指纹→人工验证）、`nuclei -tags takeover`（旧 `-t takeovers/` 路径已不再匹配模板）、GitHub Pages 边缘案例原因、人工三步且“Do not claim it”、`NS` 委派域名过期核对、CNAME 目标 `NXDOMAIN`/`SERVFAIL`/空应答比 HTTP 指纹更强、TLS 证书异常、通配符 CNAME 放大风险、Cookie/CORS/OAuth redirect/CSP 跨信任外溢、断链劫持（第三方脚本被接管等同存储型 XSS）与修复 |
| [04-Attack_Surface_Identification.md](wstg/document/05-Information_Gathering/04-Attack_Surface_Identification.md) | `document/05-Information_Gathering/04-Attack_Surface_Identification.md` | 被动 DNS（A/AAAA/MX/TXT/NS、PTR、被动 DNS、CT 日志）与主动 DNS（爆破、区域传送）区别；`ANY` 查询常被 RFC 8482 最小化/拒绝，建议按具体类型查询（`dig +noall +answer example.com A ...` 示例中域名与 IP 为上游示例值，本文仅静态引用）；排列生成候选、区域传送 `dig`/`host` 与 `REFUSED` 失败现象 |
| [LICENSE](wstg/LICENSE) | `LICENSE` | WSTG CC BY-SA 4.0 许可证全文 |

### `can-i-take-over-xyz/`（2 个文件 + LICENSE）

| 库内文件 | 上游原始路径 | 角色 |
| --- | --- | --- |
| [fingerprints.json](can-i-take-over-xyz/fingerprints.json) | `fingerprints.json`（76 条服务记录） | 字段 `service`、`cname`（字符串数组）、`fingerprint`、`nxdomain`、`http_status`、`status`（`Vulnerable`/`Not vulnerable`/`Edge case`）、`vulnerable`（布尔）、`cicd_pass`、`discussion`、`documentation`；典型条目：`AWS/S3`（行 26–37，`s3.amazonaws.com` + `"The specified bucket does not exist"`，`Vulnerable`）、`Github`（行 314–325，`"There isn't a GitHub Pages site here."`，`Edge case`、`vulnerable: false`）、`Heroku`（行 410–421，`"No such app"`，`Edge case`、`vulnerable: false`）、`Microsoft Azure`（行 565–570，`cname` 数组包含 `database.windows.net` 等且 `fingerprint: "NXDOMAIN"`）、`Zendesk`（行 920–931，`"Help Center Closed"`，`Not vulnerable`、`vulnerable: false`）；个别条目存在数据卫生问题，如 Vercel `cname` 项混入 URL `https://nonexistent-example.vercel.com/`（行 850 附近） |
| [README.md](can-i-take-over-xyz/README.md) | `README.md` | 作者免责声明（行 3–9，强调由研究者与赏金项目自行确认可接管性；有些赏金项目接受纯悬空 DNS 报告而不要求证明控制）；机制定义（行 11–13）；安全演示建议（行 21–30）：如政策允许且获授权认领，用随机路径 HTML 注释放无害 PoC、不要放首页内容，并遵守目标赏金政策与澄清要求 |
| [LICENSE](can-i-take-over-xyz/LICENSE) | `LICENSE` | CC BY 4.0 许可证全文 |

### `nuclei-templates/`（5 个模板 + LICENSE）

| 库内文件 | 上游原始路径 | 角色 |
| --- | --- | --- |
| [aws-bucket-takeover.yaml](nuclei-templates/http/takeovers/aws-bucket-takeover.yaml) | `http/takeovers/aws-bucket-takeover.yaml` | `GET {{BaseURL}}`，`matchers-condition: and`：`Host != ip` + 同时含 `"The specified bucket does not exist"` 与 `"BucketName"` + 4 组 `negative: true`（排除含 `aliyunoss` 的头组合、排除特定 S3 账号哈希后缀命名形态、排除 `amazonaws.com` 直连及大量第三方 OSS/KS3/华为 OBS 主机列表）+ 正则提取 `BucketName`；演示“误报排除条件往往比正向词更关键” |
| [github-takeover.yaml](nuclei-templates/http/takeovers/github-takeover.yaml) | `http/takeovers/github-takeover.yaml` | `Host != ip` + 4 个 GitHub Pages 404 文案任一（`condition: or`）+ 排除 `host` 含 `githubapp.com`/`github.com`/`github.io` + 提取 `cname`；与 `can-i-take-over-xyz` 的 `Edge case`/`Not vulnerable` 判定形成直接对照 |
| [wasabi-bucket-takeover.yaml](nuclei-templates/http/takeovers/wasabi-bucket-takeover.yaml) | `http/takeovers/wasabi-bucket-takeover.yaml` | `metadata.verified: true`，同时检查 `header` 含 `"wasabis3"` 且响应体含两条 S3 未建桶文案并提取 `BucketName`；演示响应头指纹用于区分同后端兼容 S3 的不同服务 |
| [zendesk-takeover.yaml](nuclei-templates/http/takeovers/zendesk-takeover.yaml) | `http/takeovers/zendesk-takeover.yaml` | 匹配 `"this help centre no longer exists"` 或 `"Help Centre Closed"`（`case-insensitive: true`）；与 `can-i-take-over-xyz` 的 `"Help Center Closed"` 美式拼写、`vulnerable: false` 形成文案与状态双重差异 |
| [framer-takeover.yaml](nuclei-templates/http/takeovers/framer-takeover.yaml) | `http/takeovers/framer-takeover.yaml` | `Host != ip` + `body` 精确短语 `"Site Not Found | Framer"` + `content_type` 含 `text/html` + 提取 `cname`；演示限定 `part: body` 与 `content_type` 的基础降噪 |
| [LICENSE](nuclei-templates/LICENSE) | `LICENSE.md` | MIT 许可证全文（Copyright (c) 2025 ProjectDiscovery, Inc.） |

## 边界与核验

- `nuclei-templates` 采用稀疏检出仅取 `http/takeovers` 用于挑选样例，未把整个仓库复制进知识库；模板里的外部 `reference` URL 保持原文，不在本库自动访问。
- 模板末尾 `# digest:` 为上游 nuclei 模板签名摘要行，原样保留；任何修改都会改变文件哈希并可能使签名校验语义失效，故本库不改原件。
- 哈希用 PowerShell `Get-FileHash -Algorithm SHA256` 计算并写入 `SHA256SUMS.txt`（`<hash>  <相对本目录路径>`）。

证据状态：`静态摘录`。条目与模板字段按固定 commit 静态读取；未运行 `nuclei`/`subzy`/`dnsx` 扫描任何域名，也未注册任何第三方服务资源。
