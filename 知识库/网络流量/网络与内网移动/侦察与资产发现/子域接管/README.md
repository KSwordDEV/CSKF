# 子域接管：中文机制、跨源指纹复核与所有者确认（R-AUDIT-14）

## 标题与范围

本文解释悬空 DNS 记录（`CNAME`、`NS`、`A` 及其他受影响类型）如何演变为子域接管，拆解云静态托管与 SaaS 的「DNS 指向 + 控制面自定义域名声明 + 域名归属验证」绑定模型，对比 WSTG、`can-i-take-over-xyz` 与 `nuclei-templates` 三个上游在指纹文案、状态和字段上的真实冲突，并给出不依赖擅自认领的三层验证流程（L1 只读黑盒 / L2 所有者控制面灰盒 / L3 书面批准下受控验证）与所有者确认证据清单。

适用对象仅为已获书面授权的自建域名、企业自有云/SaaS 租户及明确授权的安全测试范围。证据状态：**静态摘录**。上游原件与逐文件哈希见 [上游原文/README.md](上游原文/README.md) 与 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)；本文未运行 `subfinder`、`dnsx`、`subzy`、`nuclei`，未注册任何域名、桶或 SaaS 项目，未向任何第三方服务商发送认领请求。上游 WSTG（CC BY-SA 4.0）与 `can-i-take-over-xyz`（CC BY 4.0）均非 MIT，**独立归档，不并入自写 MIT 内容**；`nuclei-templates` 为 MIT。

DNS 解析与响应码基础区分见库内 [区分 DNS NXDOMAIN 响应与未见响应](../../../DNS解析/区分%20DNS%20NXDOMAIN%20响应与未见响应.md)（NXDOMAIN 与超时/无响应不可混为一谈）和 [用 TShark 导出 DNS 查询名与查询类型](../../../DNS解析/用%20TShark%20导出%20DNS%20查询名与查询类型.md)；上级导航见 [网络与内网移动](../../README.md)。

## 1. 成立条件与受影响记录类型

### 1.1 两个必要条件缺一不可

WSTG `WSTG-CONF-08`（[08-Subdomain_Takeover.md](上游原文/wstg/document/06-Configuration_and_Deployment_Management/08-Subdomain_Takeover.md) 第 9–14 行）给出两个成立条件：

1. 受害者外部 DNS 的子域记录指向**不存在或非活动的外部资源/服务端点**（XaaS 或公有云资源，例如已删除的站点、已释放的托管配置）；
2. 托管该资源/端点的服务商**对子域所有权验证处理不当**（即别人能把这个已有 DNS 指向的自定义域名绑到自己账号下）。

原文明确指出 `A`、`CNAME`、`MX`、`NS`、`TXT` 都可能受影响，并强调严重性差异：「an `NS` subdomain takeover ... has the highest impact」，因为成功后可获得整个委派 DNS zone 的解析控制权（第 14 行）。

### 1.2 按记录类型区分成因与后果

| 记录类型 | 典型悬空链路 | 后果与边界 |
| --- | --- | --- |
| `CNAME` | `app.<DOMAIN>` CNAME 到已删除的 Pages/应用/桶端点（如 `<BUCKET>.s3.amazonaws.com` 或 GitHub Pages 端点，见 WSTG 第 18–20、40 行）；或 CNAME 指向另一域名而该域名过期（WSTG 第 24–25 行） | 多级 CNAME 链要追到**最终目标域名/终端服务**判断是「服务端点还在但自定义域名槽位未绑定」还是「CNAME 末端的独立域名已过期可被注册」（第 24–25 行：谁注册该过期域名，谁就控制指向它的 `www` 直到 DNS 记录被改） |
| `NS` | 子域被 NS 委派到若干 nameserver 主机名，而这些 nameserver 自身的域名过期/未注册 | WSTG 第 78 行：查 `dig NS <SUB>.<DOMAIN>` 后核对返回的 nameserver 所属域名是否可注册；若可注册，任何人注册该域名后就能以自己的权威服务器应答整个委派 zone，危害高于单页接管 |
| `A` / `AAAA` | 指向云厂商弹性公网 IP 或固定 VIP，实例释放后 IP 被回收池化（本节 IP 复用机制为本文补写，WSTG 第 14 行列 `A` 为可受影响类型） | 单纯 IP 已被别人分配 ≠ 一定能劫持自定义 Host 路由：只有接收方服务按目标 IP 直接接收流量且不做 Host/SNI 归属校验时才成立；CDN 共享 VIP 后无控制面域名绑定则通常只回平台 404 |
| `MX` / `TXT` 引用域 | `MX` 目标或 SPF 等 `TXT` 中包含的第三方域名过期可被注册（WSTG 第 14 行列出记录类型，邮件劫持链路为本文补写说明） | 影响面转为邮件投递路由或邮箱服务信任，不直接等于 HTTP 站点接管；同样先核记录指向的末端域名注册状态 |

## 2. 机制与上游材料拆解

### 2.1 枚举与解析链：被动/主动边界与记录查询细节

来源：[04-Attack_Surface_Identification.md](上游原文/wstg/document/05-Information_Gathering/04-Attack_Surface_Identification.md) 与 [08-Subdomain_Takeover.md](上游原文/wstg/document/06-Configuration_and_Deployment_Management/08-Subdomain_Takeover.md)。

- **被动与主动的边界**（`04-Attack_Surface_Identification.md` 第 143–159、175–181 行）：被动来源包括公开 DNS 记录、PTR、搜索引擎、被动 DNS 数据库、证书透明（CT）日志、`Chaos` 数据集与 `subfinder`（聚合 CT、被动 DNS 与 Chaos 等多源数据，第 159 行）；主动手段直接查询目标 DNS 基础设施并可能产生日志，包括字典爆破、区域传送尝试（`host -l`，正常应返回 `REFUSED`，第 215–242 行）与工具枚举。被动列表只给候选主机名，**不包含控制面是否已解绑资源的信息**，且常漏通配符覆盖的子域（`08-Subdomain_Takeover.md` 第 103 行）。
- **查询具体类型而非 `ANY`**（`04-Attack_Surface_Identification.md` 第 191–197 行）：上游原文明确写 `Query specific record types rather than ANY`，因为许多解析器与权威服务器按 RFC 8482 对 `ANY` 返回最小化或 `REFUSED` 应答——如果用 `dig ANY` 看到 `REFUSED` 就判断「无此记录」，属于方法错误。
- **批量解析脚本的格式与漏报坑**（`08-Subdomain_Takeover.md` 第 44–48 行）：上游用 `subfinder -d <DOMAIN> -o subdomains.txt` 枚举，再用 `dnsx -l subdomains.txt -cname -ns -mx -silent | sort -u > resolved.txt` 只筛有 `CNAME`/`NS`/`MX` 记录的主机，并专门提醒**不要加 `-resp`**：`-resp` 会把记录类型和值拼到每行后面，导致下一步工具读到的不再是纯主机名列表。补写注意：只按 A 记录过滤的解析器会丢掉「CNAME 存在但目标 A 为 NXDOMAIN」的悬空链，也可能把仅因 CNAME 末端解析失败而被误滤的域名排除；应单独保存「原始 CNAME RRset」与「终端 A/AAAA 解析结果」两份数据。
- **强信号与非强信号的区分**（`08-Subdomain_Takeover.md` 第 95–99 行）：上游列出三类非 HTTP 文案信号——① 目标 CNAME 指向的服务商自身主机名解析为 `NXDOMAIN`、`SERVFAIL` 或空 A 应答，比 HTTP 指纹匹配更强（说明上游资源本身已消失，而不只是返回「未找到」页）；② TLS 证书报错（hostname 不匹配、返回无关域证书）说明服务商已不再为该主机名配置证书，符合资源被回收的特征；③ 不在指纹库里的服务商专有错误页也值得按 `dig`/`curl` 流程人工排查。复核时务必区分 `NXDOMAIN`（名称确定不存在）与 `SERVFAIL`（DNSSEC 签名失效/委派配置损坏/权威不可达，原资源可能仍存在）——`SERVFAIL` 本身不等于资源已被释放。

### 2.2 云静态托管与 SaaS 域名声明、归属验证流程

当子域 `CNAME` 到 PaaS/对象存储/CDN 端点后，服务商共享边缘节点按 HTTP `Host`（或 SNI）把请求路由到租户资源。域名绑定通常有两层：数据面的 DNS 记录，与控制面的「自定义域名绑定到项目/桶/应用」记录。只有两层一致时才正常；数据面还在、控制面绑定被删，就出现悬空槽位。不同平台再绑定同一域名前是否有额外的归属校验，决定了接管是否成立：

- **桶名全局唯一型（AWS S3）**：WSTG 第 84 行描述 `NoSuchBucket` 场景——桶删除后返回 `The specified bucket does not exist`，此时「anyone who creates a bucket with the same name in any AWS account can claim the subdomain」。桶名不是按账号隔离的命名空间，全局同名先到先得是核心机制；但桶已存在（归属他人）时返回的多是 `AccessDenied`/`BucketAlreadyOwnedByYou` 等另一类错误，不能拿 `NoSuchBucket` 之外的内容套模板。
- **订阅/租户内资源重建型（Azure、GCP 等）**（WSTG 第 85–86 行）：Azure App Service、Azure CDN/Front Door 端点、Traffic Manager profile 删除后，悬空 CNAME 可能通过在另一 Azure 订阅中注册同名资源被认领；GCP 云存储桶和 Firebase Hosting 端点存在类似模式。注意不同 Azure 服务后缀的自定义域名校验严格程度不同，不能一概而论（见 2.3 Azure 条目复核）。
- **域名归属验证 TXT / 账户级已验证域阻止抢绑**（WSTG 第 68 行 + 本文补写机制说明）：GitHub Pages 返回 `404` 且正文含 `"There isn't a GitHub Pages site here."` 时，WSTG 指出 `can-i-take-over-xyz` 将其标为 edge case，原因是 **GitHub 允许所有者验证自定义域名并阻止其他人认领**——攻击者在自己仓库建 CNAME 文件并不能绑上一个已被他人验证或受保护的域。通用机制上，平台常要求父域发布特定前缀的 TXT 挑战记录（如 `_<PROVIDER>-challenge-<LABEL>`，具体前缀以厂商官方文档为准）来证明对父 zone 的控制权：如果平台在每次绑定新自定义域时都严格校验当前账号对应的挑战值，别人只依赖悬空 CNAME 通常抢不走；但若平台只在首次验证一次、后续绑定仅凭「DNS 已有指向本平台的 CNAME」放行，或历史验证 TXT 残留且缓存逻辑未按账号隔离，就仍可能留下抢绑窗口。因此**DNS 指向平台 ≠ 平台允许任意账号绑该域**。
- **平台策略随时间收紧**：WSTG 第 82 行明确提醒「This list changes as providers patch verification gaps」；第 89 行指出 Cloudflare Pages / Workers 自定义域（`*.pages.dev` 悬空指向）能否认领取决于账户级保护且平台已持续收紧。第 88–91 行列出的 Vercel/Netlify 已删除或改名项目（对应 `*.vercel.app`、`*.netlify.app`）、Heroku 已删 app 的 `"No such app"`、Fastly 与 Shopify 历史案例，都必须对照当前平台状态复核后再下结论。

### 2.3 三源交叉复核：同一指纹在三个上游结论互相矛盾

WSTG 推荐自动化初筛用 `subzy run --targets resolved.txt` 和 `nuclei -l resolved.txt -tags takeover`（`08-Subdomain_Takeover.md` 第 54–56 行），并特别说明模板现在位于 `http/takeovers/` 与 `dns/` 目录，旧的 `-t takeovers/` 路径已匹配不到任何模板。初筛命中后，对照下面三份上游归档可以看到**指纹命中绝不能直接等同于可接管**：

| 对象 | WSTG 表述 | `can-i-take-over-xyz` 指纹库（`fingerprints.json`） | `nuclei-templates` 模板（`http/takeovers/`） | 复核结论 |
| --- | --- | --- | --- | --- |
| GitHub Pages | 404 含 `There isn't a GitHub Pages site here.`（第 60–66 行），同时明确其因域验证机制标为 edge case（第 68 行） | 第 314–325 行：`cname: []`，`fingerprint` 同上，`status: "Edge case"`，`vulnerable: false`，`cicd_pass: false` | [github-takeover.yaml](上游原文/nuclei-templates/http/takeovers/github-takeover.yaml)：`severity: high`，4 条文案 `condition: or`（含该句，第 25–31 行），负向排除 `host` 含 `githubapp.com`/`github.com`/`github.io`（第 33–38 行）并提取 `cname` | 同一个 404 字符串，JSON 库判 `vulnerable: false`，nuclei 模板仍报 `high`——必须以控制面域名绑定状态与 GitHub 域验证为准 |
| Zendesk | 第 91 行仅泛指历史案例 | 第 920–931 行：指纹 `"Help Center Closed"`（美式 **Center**），`status: "Not vulnerable"`，`vulnerable: false` | [zendesk-takeover.yaml](上游原文/nuclei-templates/http/takeovers/zendesk-takeover.yaml)：匹配 `"this help centre no longer exists"` 或 `"Help Centre Closed"`（英式 **Centre**），`case-insensitive: true`，`condition: or`（第 27–32 行） | 双重不一致：① `case-insensitive` 只折叠大小写，**不能让 `Center` 匹配 `Centre`**，两套文案拼写不同导致结果集合不同；② 指纹库状态为 `Not vulnerable` 而模板定级 high 报告 takeover |
| Heroku | 第 90 行称 app 删除返回 `"No such app"` 且可按命名规则重建同名 app 认领 | 第 410–421 行：`fingerprint: "No such app"`，但 `status: "Edge case"`、`vulnerable: false` | 本次未归档 Heroku 模板（目录内另有模板，不凭记忆引用） | 同属文本资料的 WSTG 与 JSON 库已存在张力；需核对 Heroku 当前是否允许跨账号重建绑定该自定义域及域验证要求 |
| Vercel | 第 88 行泛称已删项目通常可重建认领 | 第 848–858 行：`cname: ["https://nonexistent-example.vercel.com/"]`（**把完整 URL 混进了 `cname` 数组而非纯域名后缀**），指纹 `"DEPLOYMENT_NOT_FOUND."`，`status: "Edge case"`，`vulnerable: false` | 本次未归档 Vercel 模板 | 数据卫生缺陷：自写脚本若用 `cname_target.endswith(entry.cname)` 匹配 CNAME 后缀，会把 `https://` 和末尾 `/` 算进去而永远匹配不到——入库前必须先规范化出纯主机名后缀 |
| AWS S3 | 第 84 行 `NoSuchBucket` 场景 | 第 26–37 行：`cname: ["s3.amazonaws.com"]`（只列全局后缀，漏 `s3.<REGION>.amazonaws.com` 区域后缀），`nxdomain: false`，`vulnerable: true` | [aws-bucket-takeover.yaml](上游原文/nuclei-templates/http/takeovers/aws-bucket-takeover.yaml)：正向要求两个 body 字符串同时存在并配 3 组负向匹配（详见下文） | 简单后缀匹配脚本只按 `s3.amazonaws.com` 匹配会漏区域端点 CNAME；自写匹配器需覆盖厂商官方全部终端后缀模式 |

此外三个具体字段与模板逻辑细节值得写进核对规范：

- **S3 与 Wasabi 模板如何降噪**：
  - [aws-bucket-takeover.yaml](上游原文/nuclei-templates/http/takeovers/aws-bucket-takeover.yaml) 第 18–85 行：顶层 `matchers-condition: and`，要求 DSL `Host != ip`（第 20–22 行，排除直接用 IP 访问命中的场景）、body 同时含 `"The specified bucket does not exist"` 和 `"BucketName"`（`condition: and`，第 24–28 行），再叠加 3 组 `negative: true` 负向条件：① 响应头同时满足 `x-guploader-uploadid` 与 `aliyunoss` 两条 DSL 才排除（第 30–34 行——多条 DSL 组合后整体取反的写法意在「仅在全部特征同时成立时豁免」，自定义负向块应拿已知真/假响应实测引擎行为，不要凭缩图猜逻辑）；② `part: host` 正则排除带 12 位账号 ID 模式的特定 `...-an.s3.<REGION>.amazonaws.com` 桶形态（第 36–40 行）；③ `part: host` 排除词列表含 `amazonaws.com`、金山云 `ks3`、华为云 `obs`、阿里云 `oss-cn-*` 等域名子串（第 42–77 行）。这里 `part: host` 指**HTTP 请求的目标 Host**，不是 DNS CNAME 目标——所以对 `assets.<DOMAIN>` 发起请求时 `host` 仍是 `assets.<DOMAIN>`，第 45 行的 `amazonaws.com` 负向词不会把自定义域 CNAME 场景误杀掉，它只是排除直接对 `*.amazonaws.com` URL 的扫描。`extractors` 用正则提取 `<BucketName>`（第 79–85 行）：**提取出桶名只是定位了名字，不等于你已在该桶名上验证了归属或可用性**。
  - [wasabi-bucket-takeover.yaml](上游原文/nuclei-templates/http/takeovers/wasabi-bucket-takeover.yaml) 第 11–34 行带 `metadata.verified: true`，并在正向 DSL 中额外要求响应头包含 `wasabis3`（`Host != ip` 与 `contains(tolower(header), "wasabis3")` 共同判断，第 24–28 行）再叠加两条 S3 风格 body 文案——因为 S3 兼容存储的错误 XML 文案高度雷同，**响应头/服务端标识是区分 AWS S3、Wasabi 与其他兼容后端的必要维度**。
  - [framer-takeover.yaml](上游原文/nuclei-templates/http/takeovers/framer-takeover.yaml) 第 24–36 行显式限定 `part: body` 匹配 `"Site Not Found | Framer"` 且 `part: content_type` 含 `text/html`：限定匹配部件可减少响应头或二进制流碰巧含该字符串的误报，但仍需确认域名在项目控制面是否已释放。所有 nuclei 模板末尾 `# digest:` 行均原样保留（上游签名校验用，归档未修改字节）。
- **`fingerprints.json` 字段模型混用问题**：`http_status` 在抽查条目中均为 `null`（如第 32、318、926 行），HTTP 状态码并未结构化成独立数值字段；更突出的是 Microsoft Azure 条目（第 542–570 行）把 `"fingerprint": "NXDOMAIN"`、`"nxdomain": true`（第 565–567 行）与 HTTP body 字符串放进同一个 `fingerprint` 字段，且 `cname` 列表含 `cloudapp.net`、`azurewebsites.net`、`blob.core.windows.net`、`database.windows.net`、`servicebus.windows.net` 等 17 项通用服务后缀（第 544–562 行，`cloudapp.azure.com` 等还有重复项，第 546 与 549 行）。后果：① 只用 `fingerprint in response.body` 的消费程序永远匹配不到 `"NXDOMAIN"`，而只看 `cname` 后缀的脚本又会对 `database.windows.net` 这类宽泛后端后缀误报警；② `nxdomain: true` 必须明确是 **CNAME 目标主机名的最终 A/AAAA 返回 NXDOMAIN**，而不是「任意一次无关查询 NXDOMAIN」。
- **上游自己承认的局限与讨论入口**：`can-i-take-over-xyz` 的 [README.md](上游原文/can-i-take-over-xyz/README.md) 第 5–9 行免责声明明确作者不保证正确性、是否 vulnerable 由研究者与赏金项目判断，且**有些赏金项目接受纯悬空 DNS 报告而不要求证明接管**；第 34 行建议到 Issues 标签页搜服务名看正在进行的讨论——`fingerprints.json` 每条 `discussion` 字段保存的 Issue 链接（如第 29、317、923 行）往往记录了「为什么从 Vulnerable 改成 Edge case」或平台修补细节，离线归档只有 JSON 快照时也应记下对应 Issue 编号供有网时核对。

## 3. 接管验证方法与所有者确认证据

WSTG 人工验证三步（`08-Subdomain_Takeover.md` 第 72–78 行）是底线：① `dig CNAME <SUB>.<DOMAIN>` 确认记录与指向；② `curl -i` 确认响应符合该服务商预期指纹；③ **在服务商平台确认资源未被占用，并明确要求“Do not claim it”**；对 `NS` 记录查 `dig NS` 后核对 nameserver 所属域名是否可注册。第 126 行再次强调「do not register it without written approval」——**未经授权不得注册资源**。下面在此基础上把验证分成三个证据等级，优先用 L1+L2 形成闭环，只有确有必要且书面许可时才进入 L3。

### 3.1 L1：只读黑盒核对（无第三方写操作，不产生认领）

以下命令在授权范围内执行，占位符 `<DOMAIN>`、`<SUB>`、`<TERMINAL_DOMAIN>` 按目标替换；输出保存原始时间戳便于与后续控制面日志对齐：

```bash
# 1) 分别查 CNAME 与最终 A/AAAA，避免只看最终解析失败漏掉中间链
dig +noall +answer CNAME <SUB>.<DOMAIN>
dig +noall +answer A <SUB>.<DOMAIN>
dig NS <SUB>.<DOMAIN> +noall +answer
# 2) 查 CNAME 末端域名或 NS 主机所属域名的注册状态（RDAP/WHOIS 只读查询）
whois <TERMINAL_DOMAIN>
# 3) 随机不存在 label 测通配符 CNAME（对比真实子域解析结果；<RANDOM_HEX> 为本次随机生成值）
dig +noall +answer CNAME <RANDOM_HEX>.<DOMAIN>
# 4) HTTP 头/体与证书链只读观察（HTTPS 可用 -k 仅为观察错误证书指纹，不代表信任其证书）
curl -sS -D - -o /tmp/body.html --max-time 15 "https://<SUB>.<DOMAIN>/" | head -n 30
openssl s_client -connect <SUB>.<DOMAIN>:443 -servername <SUB>.<DOMAIN> </dev/null 2>/dev/null | openssl x509 -noout -subject -issuer -dates -ext subjectAltName
```

L1 输出应固定这些证据项：完整 CNAME 链（逐跳主机名）、CNAME 目标自身的 A/AAAA 应答 RCODE（区分 `NXDOMAIN`/`SERVFAIL`/超时/空应答）、权威 NS 委派链与 NS 域名 WHOIS/RDAP 到期或注册状态、HTTP 状态码与响应头（含 `Server`、`x-cache`、云存储请求 ID 头）、错误页中关键字符串、TLS 证书 SAN/CN/签发者/有效期。**误报排除**：源站自定义 404 页或 CDN 自定义错误页可能掩盖底层桶未绑定文案（应结合响应头中的平台请求 ID 与真实源站对照）；内网 split-horizon DNS 在内部解析正常不代表公网外部解析正常（WSTG 第 11 行限定 external DNS）；刚迁移资源后的 CDN 全球节点配置同步延迟会造成短暂边缘 404。

### 3.2 L2：所有者灰盒控制面核对（首选闭环，零抢绑风险）

由**资产所有者**在自己拥有只读权限的账号/租户中导出控制面状态，与 L1 的 DNS 证据拼成闭环——这是企业内部整改与大多数赏金沟通中最有说服力且完全不需要认领的证据组合：

1. **DNS 侧所有权与时间线证据**：
   - 权威 zone 导出文件或 DNS 服务商 API 导出的 RRset 记录（含 `name`、`type`、`records`、`ttl`、`line`/分线路配置——多线路解析要确认默认线路也悬空）；
   - DNS 服务商操作审计日志与云资源删除审计日志（AWS CloudTrail 管理事件、Azure Activity Log、GCP Cloud Audit Logs）：找出「后端资源删除/桶删除发生在 T1」而「对应 CNAME/NS 记录未删除且在 T2 仍存在」的记录对，形成时间差证据。
2. **云/SaaS 控制面未绑定证据**（只读命令示例，参数以各 CLI 当前文档核对）：
   - AWS：所有者 `aws s3api list-buckets` 核对报错 XML 中 `<BucketName>` 是否属于本账号桶列表（注意跨账号桶名同名时返回语义需按实际响应判断），并核对 CloudFront 分配列表中的 `Aliases`（备用域名/CNAME）与 ACM 证书域名绑定是否已解绑；
   - Azure：`az webapp config hostname list --resource-group <RG> --name <APP>`（或对应 App Service 资源查询）与 Front Door/CDN 自定义域列表、Traffic Manager 端点列表，确认 `<SUB>.<DOMAIN>` 不在任何活跃资源绑定中；
   - SaaS 平台：GitHub 组织仓库 Pages 设置与组织已验证域名（Verified domains）列表、Vercel 项目 domains 列表、Cloudflare Pages/Workers Custom Domains 列表、Heroku `heroku domains --app <APP>` 导出。
   - 留存材料：脱敏后的只读 JSON 导出（保留 `accountId`/`subscriptionId`/`tenantId`、资源 ID、`customDomains`/`Aliases` 字段与查询时间，脱去无关密钥/私人信息）+ 控制台对应页面截图，证明**该自定义域名在当前所有者及（平台公开可验证范围内）其他控制面项下均无活跃绑定**。
3. **域名归属验证记录核对**：导出父 zone 的 TXT 记录，检查是否存在历史验证挑战记录（如 `_github-pages-challenge-*` 等厂商前缀记录）。区分三种情形并记录结论：平台强制每次绑定时按当前账号重新校验挑战值（悬空 CNAME 不易被抢）；TXT 已验证到具体账号/组织且绑定其他账号被阻止；平台只验 CNAME 指向或 TXT 校验逻辑宽松（风险最高，需立刻修）。核对时只陈述控制面看到的事实，不为了验证猜想而跑去别的账号尝试绑定。

### 3.3 L3：受控认领验证（仅限书面明确批准且政策允许）

只有当赏金政策或书面授权书明确允许「注册/认领资源以证明漏洞」、且 L1+L2 证据仍不足以让对方确认时才执行：

- **优先顺序**：先争取在**所有者自己的备用测试账号/测试租户**下绑定一个所有者专门指定的测试子域完成闭环演示（零第三方资源名争抢风险）；若政策只允许在真实悬空资源名上验证，确认该资源名当前确实无人认领后再操作。
- **最小无害 PoC 规范**：参照 `can-i-take-over-xyz` [README.md](上游原文/can-i-take-over-xyz/README.md) 第 21–30 行的「Safely demonstrating a subdomain takeover」：认领要低调、只在隐藏页面提供无害文件，**`Do not serve content on the index page`**——首页保持空白或平台默认无信息响应；PoC 放在高熵随机文件名如 `/<32位随机hex>.html`，内容仅为 HTML 注释 `<!-- PoC by <AUDITOR_ID> -->`（上游示例文件名 `aelfjj1or81uegj9ea8z31zro.html` 与注释格式见第 26–27 行）或纯文本无危害标记 `kb-verify-<RANDOM_HEX>`。
- **禁止事项**：不放钓鱼页面或品牌仿冒内容；不加收集键盘/表单/Token 的 JS；不读取、打印或落盘访问者带来的 `Cookie` 或 `Authorization` 头（若平台日志默认记录请求头，验证后立即关闭/删除相关日志访问）；不对真实用户群发链接；不劫持支付/登录流程。
- **证据留存与有序清理（防二次接管）**：验证时截取带时间戳的 HTTP 响应（200 且 body 恰含随机标记）、TLS 证书状态、服务商侧测试资源 ID 与**归属账号 ID**（证明资源在你获授权的测试账号而非他人账号）。清理时与 DNS 所有者同步执行：**先确认权威 DNS 中该悬空 CNAME/NS 记录已被删除或改为正确目标，再解绑并删除服务商侧测试资源**；如果反过来先解绑资源而 DNS 仍指着平台，子域会重新变成「悬空未绑定」状态，可能被第三方再次抢绑。最后复测 `dig` 与 `curl` 确认无残留，并保存服务商资源删除回执。

### 3.4 影响外溢评估：确认从「孤立子域」升级到「主应用信任域」

WSTG 第 105–114 行要求报告接管时评估以下四项，因为它决定危害是「孤立子域内容伪造」还是「主应用会话/授权/脚本信任受损」（示例中的父域统一写作 `<DOMAIN>`）：

1. **Cookie 作用域**（第 109 行）：主应用若设置 `Domain=<DOMAIN>` 属性的会话 Cookie，浏览器会把它发送给被接管的子域，导致会话被读取劫持；被接管子域还能反过来给父域写 Cookie（cookie tossing），触发会话固定或覆盖 CSRF token 等值。设置时省略 `Domain` 属性的 host-only Cookie 只发回设置它的确切主机，配合 `__Host-` 前缀可免疫（上游引用 RFC 6265 第 4.1.2.3 节）——核对主应用会话 Cookie 是否带 `Domain=` 及是否用 `__Host-`。
2. **CORS 信任**（第 110 行）：主应用 CORS 若允许包含该子域的通配源模式（如白名单/反射匹配 `*.<DOMAIN>`）并允许携带凭据，攻击者即可从被接管子域页面发起带凭据的跨域请求读取真实应用响应。静态核对主应用 CORS 正则是否允许任意多级子域且 `Access-Control-Allow-Credentials: true`。
3. **OAuth `redirect_uri`**（第 111 行）：OAuth 客户端若把 `redirect_uri` 配在被接管子域上，或授权服务器只用「父域后缀匹配」校验 `redirect_uri`（如宽松允许 `https://任意子域.<DOMAIN>/callback`），授权码或令牌会投递给被接管子域。核对授权服务器已登记的精确 `redirect_uri` 列表与后缀校验代码。
4. **CSP 白名单**（第 112 行）：主应用 `Content-Security-Policy` 若在 `script-src`/`connect-src` 中放行了 `*.<DOMAIN>`，被接管子域托管的脚本就变成策略信任源，可直接执行脚本或外发数据。结合本库 CSP 章节核对通配白名单是否覆盖非完全受控子域。

另外两类放大因素不可漏：
- **通配符 CNAME 放大**（第 101–103 行）：若 `*.<DOMAIN>` 本身 CNAME 到易被接管的服务，攻击者认领目标资源后可控制任意子名（如 `login.<DOMAIN>`、`admin.<DOMAIN>` 都会经通配符解析过去），被动子域列表里往往没有这些名字——必须像 L1 模板那样用随机不存在 label 主动探测通配符并与真实记录对比。
- **断链劫持（Broken Link Hijacking）**（第 116–126 行）：即使不涉及自有 DNS，页面或邮件里引用的外部域名、桶、代码仓库、包或社交账号失效后被人重新注册，若主站通过 `<script src>`、`<link href>`、`<iframe src>` 加载该资源，认领源即等同在应用上下文获得**存储型 XSS** 的代码执行能力（第 122 行）；邮件、文档、移动 App 内嵌链接也常不在 Web 爬虫范围内（第 124 行）。缓解：退役资源时同步删改引用、继续持有仍被引用的域名/账号，并对第三方脚本样式启用 SRI（第 136 行）。未经书面批准同样不得注册这些外部资源（第 126 行）。

### 3.5 所有者确认证据包清单（交付与修复验收模板）

提交给资产所有者或赏金团队时按下列顺序打包（只含非破坏性与最小必要证据）：

1. `01-dns-chain.txt`：带时间戳的完整 CNAME/NS/A 解析链、随机 label 通配符对照结果、终端域名或 NS 域名 WHOIS/RDAP 状态输出。
2. `02-http-tls-evidence.txt`：`curl -i` 原始响应头与关键 body 片段（含平台请求 ID 与错误文案）、`openssl` 证书 SAN/签发者输出；对应 `can-i-take-over-xyz` 条目 `service`、`status`、`vulnerable`、`discussion` Issue 号与所用 nuclei 模板 ID/版本的对照结论。
3. `03-owner-controlplane-proof`（L2 取得后补充）：DNS zone 导出与后端资源删除/绑定变更审计日志时间线、所有者账号下桶/应用/CDN/自定义域列表 JSON 导出（含账号/订阅 ID 与资源 ID），明确显示无活跃资源绑定该自定义域。
4. `04-impact-check.md`：父域 Cookie `Domain` 属性与 `__Host-` 使用情况、CORS 源白名单正则、OAuth `redirect_uri` 精确列表、CSP 是否含 `*.<DOMAIN>` 四项的代码/配置静态核对结果。
5. `05-poc-and-cleanup`（仅 L3 获批执行时提供）：授权文件编号、非首页随机路径 URL 与响应标记哈希、归属测试账号 ID 证明、DNS 记录删除与资源解绑删除的完成时间线与复测截图。若仅提交悬空 DNS 报告，依据上游免责声明第 9 行说明「未做认领、未部署 PoC」，请对方按项目政策或内部控制面核查。

## 4. 检测观测与核对清单

### 4.1 信号、日志字段与误报边界

| 监测点 | 关键日志/事件字段 | 可疑信号 | 误报边界 |
| --- | --- | --- | --- |
| DNS 权威变更与云审计日志 | `recordName`、`recordType`、`targetValue`（CNAME/NS）、`TTL`、操作者身份 ARN/账号、`eventTime`、`eventSource`（如 `route53.amazonaws.com`、DNS 服务商 API） | 后端资源删除事件后同子域 CNAME/NS 长时间未同步删除；新增 `NS` 委派到外部/新注册 nameserver 域名；`TTL` 异常短（如 30 秒）配合解析目标频繁变动 | 蓝绿切换、CDN 迁移期 CNAME 指向变更但目标绑定已同步完成；多线路智能解析（仅境外线路指向失效源）需按线路核对 |
| 递归/权威 DNS 查询日志 | `queryName`、`queryType`（CNAME/A/AAAA/NS）、`rcode`（`NOERROR`/`NXDOMAIN`/`SERVFAIL`）、`responseData`、客户端网段 | 外部视角下某子域 CNAME 链末端持续 `NXDOMAIN`；父域委派 NS 返回 `SERVFAIL` 或委派主机名解析失败 | 单次查询超时不是 NXDOMAIN（见库内 DNS NXDOMAIN 区分材料）；DNSSEC 签名过期导致 `SERVFAIL` 是配置故障而非资源未认领；内网视图解析正常但外网视图悬空 |
| 云 CDN / 对象存储 / WAF 边缘日志 | `host`（请求 Host）、`status`、`errorCode`（如 `NoSuchBucket`）、`serverRequestId`/`x-request-id`、`upstreamIP`、TLS `sni` 与证书指纹 | 带有效 Host 的大量请求返回平台级未绑定错误页（区别于源站业务 404）或出现桶名 XML 错误；TLS 握手告警主机名不匹配 | 业务源站自己的 404 页面文案恰含通用英文短词；CDN 回源失败默认错误页；灰度发布期间边缘节点未同步完域名证书绑定 |
| CT 证书透明日志与外部监控 | 证书 SAN 列表、签发 CA、`notBefore`/`notAfter`、新证书域名与既有资产清单差分 | 自有未主动申请的子域新证书突然出现在 CT 日志中，且同子域 DNS 刚变更或当前解析指向非预期主机 | 合法新购证书、CDN 自动签发共享证书、运维测试证书都会写 CT 日志——CT 证书出现本身不证明控制权被夺，必须与 DNS 变更和控制面变更做时间线交叉 |
| 持续外部资产监控（定时只读） | 每日 CNAME 目标快照、HTTP 状态码与标题/指纹哈希、NS 集合差分、域名到期日 | 新出现的悬空 CNAME 链、CNAME 目标由活跃错误页变成特定未绑定指纹、NS 域名临近过期或被掉期 | 监控从单一区域节点探测遇到区域故障误判全局悬空；指纹库旧条目未按厂商当前补丁状态更新（如 GitHub/Zendesk 误报） |

ATT&CK 对照：子域接管涉及外部 DNS 记录悬空与第三方服务资源重新注册/声明，其攻击侧对应技术在 ATT&CK Enterprise 中的具体条目与子技术编号本次未在本地 STIX 库中逐条核对，**写卡时核对**，不硬填编号。防御侧「使用被接管子域投递钓鱼或脚本」只有在日志行为支撑时才按实际行为映射，不因单条 404 指纹告警给事件定攻击技术编号。

### 4.2 逐项核对清单

- [ ] 枚举覆盖被动多源（CT、被动 DNS、Chaos/subfinder）与主动 DNS 查询，查询显式指定 `CNAME`/`NS`/`A`/`AAAA`/`MX` 类型而非 `ANY`；批量 `dnsx` 输出未加 `-resp` 且另存了原始 CNAME 目标值。
- [ ] 用随机高熵 label 显式测过 `*.<DOMAIN>` 通配符 CNAME 是否指向易被接管平台；对每个候选追到完整 CNAME 链末端，而非只看第一跳。
- [ ] 对 `NXDOMAIN` 与 `SERVFAIL`/超时做了区分；`NS` 委派记录额外查了 nameserver 所属域名的 WHOIS/RDAP 注册与到期状态。
- [ ] 自动化扫描使用正确的 nuclei 标签参数 `-tags takeover`（或显式模板目录 `http/takeovers/`），未沿用失效的旧 `-t takeovers/` 路径；所有 `nuclei`/`subzy` 阳性均按候选而非定案处理。
- [ ] 复核 GitHub Pages（`vulnerable: false` vs nuclei high）、Zendesk（美式 `Center` vs 英式 `Centre` 及 `Not vulnerable`）、Heroku（WSTG 可重建 vs JSON `Edge case`）等跨源冲突条目时，没有把单一指纹命中直接写为「已确认接管」。
- [ ] 自写脚本匹配 `fingerprints.json` 前做了字段清洗：`cname` 中混有 URL（Vercel 条目）的先解析主机名并剥离协议与路径；区分 `nxdomain: true` 与 HTTP body 指纹，不把所有 `cname` 后缀泛化成可注册桶名；留意 S3 区域端点后缀覆盖。
- [ ] 人工验证遵守 WSTG 第 76 行「Do not claim it」底线；未取得书面明确批准和赏金政策许可时没有任何注册域名、建同名桶、绑自定义域的写操作。
- [ ] 优先完成 L2 所有者控制面只读导出（桶列表/域名绑定列表 + 后端资源删除与 DNS 变更审计日志时间线），使「DNS 有指向 + 控制面无绑定」两条独立证据互相印证。
- [ ] 如经批准执行 L3 验证：只在随机非首页路径放无害 HTML 注释或纯文本标记，首页不发布内容，不读 Cookie/凭据，且清理顺序为先由所有者清理/修正 DNS 记录再解绑删除测试资源，防止留下二次接管窗口。
- [ ] 影响评估覆盖 `Domain=` Cookie 与 `__Host-`、CORS 子域通配信任、OAuth `redirect_uri` 后缀匹配、CSP `*.<DOMAIN>` 白名单四项，以及外部 `<script>`/`<link>` 断链劫持引用和 SRI 使用。
- [ ] 修复后同步删除多余 CNAME/NS 记录并清理平台侧旧自定义域绑定；建立持续监控把「后端资源删除」与「对应 DNS 记录 24 小时内未清理」做成自动对账告警。

## 5. 来源与许可

- **上游来源与固定版本**（取得时间均为 **2026-12-24**）：
  - `OWASP/wstg`，仓库 `https://github.com/OWASP/wstg`，固定 commit `9416755578669d3ba84bfcd95b88f32581debaa3`（提交时间 `2026-12-23T17:51:44-05:00`），CC BY-SA 4.0（[LICENSE](上游原文/wstg/LICENSE)）；归档 2 个 Markdown 文件：[08-Subdomain_Takeover.md](上游原文/wstg/document/06-Configuration_and_Deployment_Management/08-Subdomain_Takeover.md) 与 [04-Attack_Surface_Identification.md](上游原文/wstg/document/05-Information_Gathering/04-Attack_Surface_Identification.md)，位于 `上游原文/wstg/`。
  - `EdOverflow/can-i-take-over-xyz`，仓库 `https://github.com/EdOverflow/can-i-take-over-xyz`，固定 commit `f16132c2e09b6e7339a469139f8997b94bf4a566`（提交时间 `2026-12-12T15:00:50Z`），CC BY 4.0（Attribution 4.0 International，[LICENSE](上游原文/can-i-take-over-xyz/LICENSE)）；归档 [fingerprints.json](上游原文/can-i-take-over-xyz/fingerprints.json)（932 行，76 条记录）与 [README.md](上游原文/can-i-take-over-xyz/README.md)，位于 `上游原文/can-i-take-over-xyz/`。
  - `projectdiscovery/nuclei-templates`，仓库 `https://github.com/projectdiscovery/nuclei-templates`，固定 commit `3f130a3796fd5cccfddc640a7177ef9e90a493df`（提交时间 `2026-12-24T03:08:17Z`），MIT（上游原文件 `LICENSE.md` 复制为 [LICENSE](上游原文/nuclei-templates/LICENSE)，内容字节不变）；归档 `http/takeovers/` 下 5 个 YAML：`aws-bucket-takeover.yaml`、`github-takeover.yaml`、`wasabi-bucket-takeover.yaml`、`zendesk-takeover.yaml`、`framer-takeover.yaml`（保留原 `# digest:` 行），位于 `上游原文/nuclei-templates/`。
  - 逐文件 SHA-256 哈希见 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)，文件角色说明见 [上游原文/README.md](上游原文/README.md)。文中引用的 GitHub Issue 讨论链接仅作索引，未作为本地相对链接归档（上游 `discussion` 字段中的外链保持原样）。
- **许可**：WSTG 为 CC BY-SA 4.0、`can-i-take-over-xyz` 为 CC BY 4.0，均非 MIT，**独立归档，不并入自写 MIT 内容**；对上游的引用限于说明机制所需的短句摘录、指纹字符串、模板条件与行号定位，并在文内注明来源与行号（对 CC BY 4.0 与 CC BY-SA 4.0 材料均已做署名说明）。`nuclei-templates` 为 MIT。本文自写中文机制拆解、跨源复核表、L1/L2/L3 验证流程、证据包模板与检测清单由本项目补写，采用 MIT 许可。
- **适用条件与证据状态**：证据状态为 **`静态摘录`**。所有本地行号对应上述固定 commit/tag 文件；子域接管的实际可行性高度依赖**服务商在验证当天的域名绑定与归属校验规则**，上游 WSTG 文本、`fingerprints.json` 快照与 nuclei 模板之间已存在多处结论/文案不一致（本文第 2.3 节逐条列出），因此任何历史指纹结论都不能替代当前平台控制面核对。本文未执行任何枚举、扫描或认领操作；所有命令模板与验证步骤仅可在获明确书面授权的范围内使用。
