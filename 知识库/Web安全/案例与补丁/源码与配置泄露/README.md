# 源码与配置泄露（R-AUDIT-12）

## 标题与范围

本文拆解 Web 与应用基础设施中七类源码、配置与秘密泄露面：`.git` 仓库暴露、备份与临时文件、环境变量与密钥文件、调试与管理接口、前端构建产物与 Sourcemap、云对象存储与预签名 URL、CI/CD 流水线残留；并基于 gitleaks 固定源码说明密钥扫描命中逻辑、白名单误杀/漏放与 CI 门禁边界。适用对象仅为已获书面授权的自研系统、自有云租户与隔离靶场；禁止向未授权第三方发起批量路径猜测、桶写入探针（PUT/POST）或下载其真实业务数据。

证据状态：**静态摘录**。上游原件与逐文件哈希见 [上游原文/README.md](上游原文/README.md) 与 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。本文未对任何外部站点执行扫描或 `gitleaks` 实跑，未下载真实备份或堆转储文件。上游 WSTG 为 CC BY-SA 4.0、gitleaks 为 MIT，均独立归档保留原许可证；WSTG **独立归档，不并入自写 MIT 内容**。库内入口导航另见 [案例与补丁](../README.md) 与 [源码与配置泄露](../../源码与配置泄露/README.md)，内网侧信道 SSRF 关联见 [SSRF 与出口控制](../../SSRF与出口控制/README.md)。

## 1. 泄露面总览与三条判定底线

1. **HTTP 200 与扩展名命中都只是候选**：自定义 404 页面仍返回 `200`（软 404）、SPA catch-all 回 `index.html`、WAF 挑战页回 `200` 都会制造假阳性；对象名为 `backup.sql` 也可能是空占位（WSTG 第 49、135、182 行，见下引）。
2. **「公开可读」与「设计内公开」要分开**：官网 JS/CSS、公开下载 PDF 本来就可读；只有业务配置、私钥、源码、数据库导出、非公开构建映射被非预期公开才算缺陷（WSTG `09-Cloud_Storage.md` 第 71 行）。
3. **「删除当前文件 ≠ 完成修复」**：版本控制旧对象、跨区复制副本、CDN 缓存、CI 历史 artifact、已落入日志的预签名 URL 和已提交到 Git 历史的秘密不会因为删掉当前文件而消失；凡已进入公开/半公开可读面的密钥与口令一律按**已泄露**轮换。

## 2. 机制与上游材料拆解

### 2.1 Git 仓库泄露与 gitleaks 扫描对象的边界

- **两条不同攻击面不要混为一谈**：
  - *Web 可访问 `.git/` 目录*：WSTG 把 `.git/`、`.docker/` 单列为「Special paths（目录名而非扩展名）」类别，提示它们本身不应由 Web 服务对外提供（[03-Review_Old_Backup...md](上游原文/wstg/document/06-Configuration_and_Deployment_Management/03-Review_Old_Backup_and_Unreferenced_Files_for_Sensitive_Information.md) 第 58 行）。攻击者按 `.git/HEAD`、`.git/config`、`.git/packed-refs` 与对象名拉取散列对象即可离线重组源码与工作区配置；若服务器允许目录列表则直接列出文件。
  - *历史提交残留秘密*：gitleaks 的 Git 扫描读的是提交对象与 diff，不会替你检查线上 Web 根目录能否下载 `.git/`。相反，默认配置在文件系统路径白名单中写入 `'''(?:^|/)\.git$'''`（[gitleaks.toml](上游原文/gitleaks/config/gitleaks.toml) 第 49 行），`detect/detect.go` 在 `fragment.FilePath` 层面先过 `checkCommitOrPathAllowed`（[detect.go](上游原文/gitleaks/detect/detect.go) 第 293–305 行）——因此「gitleaks 扫目录没报 `.git`」是规则预期跳过，**绝不能作为 Web 目录不泄露 `.git` 的证据**。修复必须把 `.git` 移出 document root 并在 Web 服务器/反代显式拒绝访问（见第 3.2 节）。
- **纯文本回源码是配置泄露最常见成因**：WSTG 示例中请求 `connection.inc` 直接返回 `<?php $pdo = new PDO("mysql:host=127.0.0.1;dbname=shop", "root", "password");`（[03-Review_Old_Backup...md](上游原文/wstg/document/06-Configuration_and_Deployment_Management/03-Review_Old_Backup_and_Unreferenced_Files_for_Sensitive_Information.md) 第 40–47 行）。原因是 Web 服务器只为 `.php` 注册解释器 handler，`.inc`、`.bak`、`.swp` 被当作静态文本下发，代码里硬编码的数据库口令原样泄露。这类文件 HTTP 状态码、长度与真实代码内容吻合，不需要复杂绕过就能确认。

### 2.2 备份与临时文件：分类风险、派生词表与短文件名

- **风险分类表逐行核对**（[03-Review_Old_Backup...md](上游原文/wstg/document/06-Configuration_and_Deployment_Management/03-Review_Old_Backup_and_Unreferenced_Files_for_Sensitive_Information.md) 第 51–58 行）：
  - *Credentials and secrets*（原则上绝不应公开）：`.env`、`.pem`、`.key`、`.p12`、`.pfx`、`.tfstate`、`.tfvars`、`.kdbx`、`.htpasswd`、`.npmrc`、`.dockercfg`、`.docker/config.json`、`.inc`、`.config`。
  - *Source/configuration*：Java 源文件、非预期公开路径下的 `.yaml`/`.yml`、`.json`（Kubernetes manifests、CI pipeline 定义、`docker-compose.yml`）。
  - *Backups and archives*：`.bak`、`.old`、`.orig`、`.save`、`.swp`、`~`、`.zip`、`.tar`、`.gz`、`.7z`。
  - *Data artifacts（敏感度取决于内容）*：`.db`、`.sqlite3`、`.csv`、`.ipynb`——notebook 输出单元格常夹带硬编码令牌或内网连接串。
  - *May be legitimately served*：`.txt`、`.md`、`.log`、`.pdf`、`.xlsx` 等，必须读到内容确认敏感度后才算发现（第 49 行）。
- **派生命名词表与盲猜注意点**（第 135–142 行）：盲猜建议用 `HEAD` 减少传输量，但不能只看 `200`（需防软 404），`301/302/401/403/500` 同样提示资源或目录存在。词表应以已发现真实文件名为种子，派生后缀包括 `~`、`bak`、`txt`、`src`、`dev`、`old`、`inc`、`orig`、`copy`、`tmp`、`swp`、`env`、`save`，分别拼在原扩展名之后、之前或替换原扩展名；Windows 资源管理器复制还会产生 `Copy of ` 前缀（第 142 行）——这类副本扩展名不变，若 handler 仍执行则不直接回源码，但可能触发报错栈泄露路径。
- **Windows 8.3 短文件名与解析差异**（第 64–74、162–174 行）：在启用 8.3 短文件名的 NTFS 卷上，`file.phtml` 可能对应 `FILE~1.PHT`；长文件名访问控制拦截了 `.phtml` 直链，短名路径却绕过基于正则/字符串长后缀的 deny 规则并命中 PHP handler。前 6 字符 + `~<NUM>` 命名规则在前 3 次重名后改变（第 172 行），不能固定假设 `~1` 永远命中。灰盒核对要求逐目录审查扩展名与 handler 映射，并重点核对**异构负载均衡后端节点配置不一致**（例如边缘加固了 `.bak` 而某台旧节点未加固，第 189–191 行）。

### 2.3 环境变量、密钥文件与调试/运维管理接口

- **环境变量与 IaC 状态**：`.env` 常被直接放在 Web 根或作为构建上下文 COPY 进镜像/静态目录；`.tfstate` / `.tfvars`（第 53 行）不仅是配置，Terraform state 的 resource attributes 往往明文保存数据库 master password、初始私钥与随机生成的口令。`.npmrc` 含 `_authToken`，`.docker/config.json` 含 base64 编码的 `auths` 凭据——base64 不是加密，等同明文。
- **Actuator 与框架调试面**（[04-Enumerate_Infrastructure...md](上游原文/wstg/document/06-Configuration_and_Deployment_Management/04-Enumerate_Infrastructure_and_Application_Admin_Interfaces.md) 第 139–147 行）：
  - Spring Boot Actuator 的 `/actuator/env` 直接列环境变量与配置属性（若未配 `management.endpoint.env.show-values` 脱敏策略会回明文秘密）、`/actuator/heapdump` 下载 JVM 堆转储（离线 strings/工具检索可还原已加载的口令与 token）；上游特别指出 `/actuator/loggers` 可改变日志级别，**不是纯只读接口**，探测与验证时不得发送 POST 改配置（第 141 行）。
  - 上游原文同时列出 `/actuator/httptrace`（近期请求头/URI，可能带 Authorization/Cookie）与 `/actuator/mappings`（内部路由表），并提醒 Django `DEBUG=True` 与弱/默认管理员口令叠加、API 网关管理 UI（例如 Kong Admin API 历史默认在 `8001` 端口无认证监听）可能独立开端口而非走主站路径（第 142–147 行）。
- **CI/CD 管理控制台与「内部可达」假象**（第 149–164 行）：Jenkins `/script` 脚本控制台、匿名 `read/build`、初始 admin 密码文件未清理、安装向导未完成可重复进入，均可从信息泄露升级为远程代码执行与部署密钥泄露（第 151–155 行）。核对「仅限内部」时不能只测域名，必须**同时直连服务器内网/公网 IP 与独立端口**确认绕过反代路径（第 162 行），并核对 TLS 强制与重跑安装向导防护（第 163–164 行）；默认口令测试仅限授权范围内极小的文档默认清单，不做爆破（第 161 行）。

### 2.4 构建产物、Sourcemap 与前端注入变量

- **HTML 注释与 JS 端点提取**：WSTG 指出 HTML `<!-- ... -->` 注释常遗留 SQL 代码、用户名密码、内网 IP 与调试说明（[05-Review_Web_Page_Content...md](上游原文/wstg/document/05-Information_Gathering/05-Review_Web_Page_Content_for_Information_Leakage.md) 第 23–27 行）；对 JS bundle 用 `jsluice urls bundle.js`、`jsluice secrets bundle.js` 和 LinkFinder 抽取隐藏端点与疑似秘密字符串（第 129–136 行），再与归档 URL 交叉核对。
- **Sourcemap 泄露面**（第 140–161 行）：在任意外部脚本 URL 后追加 `.map`（如 `/static/js/main.chunk.js.map`）即可尝试获取映射文件；上游示例 `sources` 数组暴露构建机绝对路径 `/home/sysadmin/cashsystem/src/actions/...`，直接暴露内部项目结构、用户名与目录命名，并使前端源码可读（第 151–161 行）。
- **补写机制（通用构建链事实，非上述 WSTG 原文）**：`.map` 若包含 `sourcesContent` 字段，则**未编译的原始 TypeScript/Vue/React 源文件全文**已随文件下发，与 `sources` 路径字符串泄露不是一个量级；前端构建时通过 `NEXT_PUBLIC_`、`VITE_`、`REACT_APP_` 等公开前缀注入的环境变量在编译期被静态替换进 bundle，tree-shaking 不会删除业务引用的常量——因此把数据库口令或第三方管理 API 密钥误加公开前缀后，密钥就永久存在于公开发布的压缩 JS 里，gitleaks 默认全局路径白名单还会跳过常见第三方库 `.min.js.map`（见 2.6 节）。

### 2.5 云对象存储：List/Get/ACL 差异、预签名 URL 与版本残留

来源：[09-Cloud_Storage.md](上游原文/wstg/document/06-Configuration_and_Deployment_Management/09-Cloud_Storage.md)（本节只做静态方法核对，未对任何真实桶发请求）。

- **三家公共读取语义差异**（第 25–69 行）：S3 未认证 list 成功返回 XML `<ListBucketResult>`（第 35 行）；Azure Blob 容器返回 `200` 和 `<EnumerationResults>` 才表示公共级别为 `Container`（可读可列），而 `Blob` 级别是**知道容器名和对象名即可读、但不能列目录**（第 47 行）——所以 list 返回 403 不等于对象不可直读，若对象名可猜（顺序 ID、时间戳文件名）仍泄露。GCS 常见误配是 IAM 绑定 `allAuthenticatedUsers`：它不是「仅本应用认证用户」，而是**任意持有 Google 账号的人**，极易被运维误认为「仍是私有」（第 69 行）。S3 Block Public Access 是账户/桶级兜底护栏，应在非必要公开场景默认开启（第 67 行）。
- **预签名 URL / SAS 四个审计点**（第 73–80 行）：① 过期时间看 `X-Amz-Expires`（S3）、`se=`（Azure SAS）、`Expires`/`X-Goog-Expires`（GCS），多日或多年期链接一旦泄露近似永久凭据；② 权限范围注意 Azure **账户级 SAS** 远大于 service/container/blob 级 SAS，S3/GCS 应限定单一对象与单一 HTTP 方法；③ 泄露与复用——带签名 query 的 URL 会被反代、CDN 与应用 access log 明文记录，多个用户共用同一 URL 放大泄露面；④ **提前吊销限制**——「most schemes have no way to revoke a single signed URL early short of rotating the underlying key/credential」（第 79 行），泄露后想单独废掉一条 URL 往往只能换签名密钥，代价是全部存量有效签名同时失效。篡改对象路径或参数而保留签名应被拒绝（第 80 行），属授权靶场基础校验项。
- **版本控制、生命周期与跨区复制绕过修复**（第 82–89 行、第 176–183 行）：开启 versioning 后，覆盖或删除当前对象只产生删除标记，旧版本仍可按 version ID 取回（S3 `aws s3api list-object-versions`、GCS `gsutil ls -a`、Azure blob 版本与软删除列表，第 86 行）；**事后把桶改为私有有时只作用于当前版本访问路径，旧版本仍可能可读**（第 87 行）；生命周期转储或跨区复制把对象搬到另一存储类别/目标桶后，目标桶权限可能不在原审计范围内（第 88 行）。发现侧同理：桶中 `terraform.tfstate`、部署上传的 `.env`、数据库导出与编译产物内嵌秘密是常见遗留物，但名为 `backup.sql` 的空占位文件「不是发现」，必须人工核实实际内容（第 181–182 行）。

### 2.6 CI 残留与 gitleaks 源码机制：命中、白名单与指纹盲区

CI 残留不只在代码里：流水线 YAML 本身泄露内网地址、bucket 名与部署拓扑（WSTG `03-Review_Old_Backup...md` 第 54、160 行提到公开代码托管与缓存 CI 日志可搜出内部文件名/路径/bucket 名）；CI 构建日志回显 `set -x` 调试命令、缓存与历史 artifact 打包 `.env` 与签名私钥，则是删库当前分支也清不掉的残留。下面用 gitleaks 固定源码说明「为什么扫了还不报」与「为什么误报/误豁免」：

- **规则结构与预过滤**（[gitleaks.toml](上游原文/gitleaks/config/gitleaks.toml) 第 205–220、637–656 行）：`aws-access-token` 正则匹配 `\b((?:A3T[A-Z0-9]|AKIA|ASIA|ABIA|ACCA)[A-Z2-7]{16})\b`，`entropy = 3`，keywords 为 `a3t`/`akia` 等，规则级 allowlist 排除 `.+EXAMPLE$` 示例串；`generic-api-key` 用宽关键词（`access|api|auth|key|password|secret|token` 等）加赋值符捕获组 `([\w.=-]{10,150}|...)`，`entropy = 3.5`，规则 allowlist 排除纯字母标识符 `^[a-zA-Z_.-]+$`（第 656 行）及 `csrf_token` 等命名。`config/rule.go` 的 `Validate()` 会拒绝 `secretGroup > NumSubexp()` 这类捕获组越界配置（[rule.go](上游原文/gitleaks/config/rule.go) 第 64–105 行）。
- **detectRule 判定链顺序**（[detect.go](上游原文/gitleaks/detect/detect.go) 第 293–367、530–567 行）：
  1. 片段路径等于配置文件或 baseline 文件自身时直接跳过（第 295–299 行）——**`.gitleaks.toml` 与 baseline JSON 里举例写的假密钥（或误写进去的真密钥）不会被本工具扫出来**；
  2. 全局 commit/path allowlist 放行文件（第 302–305 行）；
  3. 小写关键词预过滤：规则配了 `Keywords` 且当前解码轮次中一个关键词都没匹配到就不跑该规则正则（第 319–347 行）——所以秘密若被编码/拆字符串到关键词也不出现、且超出递归解码深度，就会漏报；
  4. 递归 `decoder.Decode` 至 `MaxDecodeDepth`（第 349–363 行）；
  5. 取 `SecretGroup` 指定捕获组，未指定则取第一个非空捕获组作为 `finding.Secret`（第 530–538 行）；对其算 Shannon 熵，`entropy <= r.Entropy` 时丢弃（注意是**小于等于**，恰好等于阈值也丢弃，第 542–554 行）；
  6. 先查全局 allowlist 再查规则 allowlist，任一放行即跳过（第 556–566 行），最后 `filter(findings, d.Redact)` 按脱敏参数生成结果（第 367 行）。
- **Allowlist 的三个易踩坑点**（[allowlist.go](上游原文/gitleaks/config/allowlist.go) 第 27–50、161–178 行；[config.go](上游原文/gitleaks/config/config.go) 第 153–275 行）：
  - `MatchCondition` **默认 `OR`**（第 33–34 行）：同时写 `paths` 和 `regexes` 时满足任一条就豁免，不是「限定在某路径下匹配某正则才豁免」；要表达交集必须显式设 `AND`。`RegexTarget` 决定正则在 `match`（整条规则匹配）、`line`（整行）还是空（仅 secret 子串）上执行（第 42–49 行），写错目标会把整行 `password = ...` 的判断变成对短 secret 判断。
  - `ContainsStopWord` 先 `strings.ToLower(s)` 再用 `strings.Contains` 做**子串匹配**（第 166–174 行）：stopword 写短词如 `key`、`test` 会误杀真随机密钥中恰好含这些连续字符的值，造成漏报。豁免审计应优先用精确锚定正则而非宽泛短 stopword。
  - 配置迁移与归并：旧 `[allowlist]` 与新 `[[allowlists]]` 同时存在会被拒绝；带 `targetRules` 的 `[[allowlists]]` 会被并入对应规则的 `allowlists`，否则进全局 `c.Allowlists`（`config/config.go` 第 153–275 行）——把本只想豁免单条规则的条目漏写 `targetRules` 会把它升级成**全局豁免**。
- **默认全局白名单与默认路径白名单的扫描盲区**（[gitleaks.toml](上游原文/gitleaks/config/gitleaks.toml) 第 24–59 行）：全局 `regexes` 排除 `$VAR`、`${VAR}`、`${{ secrets.* }}` 等变量/模板引用（第 54–58 行），因此流水线写 `password: ${{ secrets.DB_PASS }}` 不报属正常；反过来若有人把真秘密拆成 `${VAR}` 形式伪装，白名单也会挡掉。全局 `paths` 跳过 `node_modules`（第 36 行）、锁文件（第 37 行）、常见前端库 `.min.js.map`（第 39 行）与 `.git`（第 49 行）——这些位置若被人为放入自定义文件仍不会报警。
- **CLI 开关、指纹与基线细节**（[root.go](上游原文/gitleaks/cmd/root.go) 第 76–96 行；[detect.go](上游原文/gitleaks/detect/detect.go) 第 711–736 行）：
  - `--exit-code` 默认 1 表示发现泄露（第 76 行），CI 门禁用退出码而不是解析 stdout 文本。
  - `--redact` 为 Uint flag，`NoOptDefVal = "100"`（第 86–87 行）：**只写 `--redact` 等于 100% 脱敏**，但写 `--redact=0` 是不脱敏；不传该 flag 时默认 `0`（明文）。报告路径 `--report-path` 落盘的 JSON/SARIF 若未脱敏就成为新的秘密集中存储文件，必须限权且不进构建 artifact 公开页。
  - `--max-archive-depth` 默认 `0`（注释原文 `no archive traversal is done`，第 92 行）——**下载到本地的备份 `.zip`/`.tar` 默认不会被展开扫描**；排查压缩包泄露必须显式设 `--max-archive-depth`（如 `3`），并配合 `--max-target-megabytes` 限制超大文件跳过阈值（默认 `0` 不限制，第 84 行）。`--max-decode-depth` 默认 `5`（第 91 行）。
  - `--diagnostics http` 会启动 `net/http/pprof` 调试 HTTP 服务（第 96 行），只能在受控本机回环临时排障开启，严禁在共享 CI runner 对外网卡暴露。
  - 指纹拼接：有 commit 时为 `<COMMIT>:<FILE>:<RULE_ID>:<START_LINE>`，非 Git 模式为 `<FILE>:<RULE_ID>:<START_LINE>`（第 712–717 行）；先查 `.gitleaksignore` 的不带 commit 的 `globalFingerprint`，再查带 commit 指纹（第 721–733 行）。这意味着 `.gitleaksignore` 里的无 commit 条目会**跨后续提交持续豁免同一文件同一行号的同类规则命中**——文件编辑导致真秘密恰好移到被豁免行号时会被静默放过；`--ignore-gitleaks-allow`（第 85 行）可禁用代码行内 `# gitleaks:allow` 注释豁免，CI 严格门禁建议开启。

## 3. 发现方法、验证模板与修复核对闭环

### 3.1 仅授权环境使用的只读核对模板

下列模板只对本地回环靶场或明确授权自有环境执行；黑盒探测前先发 2–3 个高熵不存在路径校准软 404（记录状态码、`Content-Type`、响应长度与正文 SHA-256 基线），不执行 PUT/POST 写入桶或 `/actuator/loggers` 等变更端点：

```bash
# 目标仅限回环隔离靶场；<PORT> 与 <DOMAIN> 按实际替换
BASE="http://127.0.0.1:<PORT>"
for p in "/nonexistent-$(date +%s%N)" "/.git/HEAD" "/.git/config" "/.env" "/.env.bak" "/.npmrc" "/actuator/env"; do
  printf '%s ' "$p"
  curl -sS -o /tmp/resp.bin -w 'code=%{http_code} type=%{content_type} size=%{size_download}\n' "$BASE$p"
done
# 确认 sourcemap 是否存在且带 sourcesContent（只查键名，不把敏感内容打印到公共日志）
curl -sS "$BASE/static/js/<BUNDLE>.js.map" -o /tmp/app.js.map && python -c "import json;d=json.load(open('/tmp/app.js.map'));print('sources:',len(d.get('sources',[])),'has_sourcesContent:',bool(d.get('sourcesContent')))"

# 本地授权源码与下载备份审计（子命令名 git/dir 以 gitleaks --help 为准；上游配置 minVersion 见下）
gitleaks git --redact --max-archive-depth 3 --ignore-gitleaks-allow --report-format json --report-path gitleaks-report.json <仓库路径>
gitleaks dir --redact --max-archive-depth 3 --ignore-gitleaks-allow --report-format json --report-path gitleaks-dir-report.json <导出目录>
```

说明：gitleaks 归档配置 `gitleaks.toml` 顶部声明 `minVersion = "v8.25.0"`（[gitleaks.toml](上游原文/gitleaks/config/gitleaks.toml) 第 19 行）；`git`/`dir` 子命令实现文件未包含在本次 6 文件归档内，其精确子命令名与行为以所装二进制 `gitleaks --help` 输出为准。报告文件含文件路径与（若未脱敏）秘密片段，用后应受控销毁。

### 3.2 修复核对闭环（每一步都要有证据）

| 步骤 | 必做动作 | 核对证据（怎么确认真的修好了） |
| --- | --- | --- |
| 1. 阻断当前暴露入口 | `.git/`、`.env`、备份后缀在反代与 Web 服务器双层拒绝（不只靠路由层）；`.git` 与配置/数据移出 document root（WSTG `03-...` 第 201、210 行） | 从外部网络与内部直连 IP 双路径复测全部返回统一拒绝页且与软 404 基线比对；灰盒逐目录核对 handler 映射 |
| 2. 清理残留副本与快照 | 删除 Web 树内 `.bak`/`.old`/`~`/`.swp` 与临时打包 zip；文件系统 `.snapshot` 对 Web 拒绝（上游 Apache 示例 `<Location ~ ".snapshot"> Require all denied`，第 202–208 行） | 服务器磁盘与镜像层扫描确认无遗留；带 `~`/`bak`/`swp` 派生词表与 8.3 短文件名回归测试无命中 |
| 3. 处理云对象全版本与副本 | 删除或收敛桶策略并开启 Block Public Access；清理非当前版本、软删除与快照、跨区复制目标桶（WSTG `09-Cloud_Storage.md` 第 86–89、211 行） | 控制面导出桶策略/ACL、`list-object-versions` 清单与 IAM `allUsers`/`allAuthenticatedUsers` 绑定记录，确认目标桶权限等价收敛 |
| 4. 失效缓存与日志扩散 | 对 CDN/边缘缓存、反向代理缓存做定向 purge；确认代理 access log 是否记录了预签名 query 并按留存策略清理或隔离 | 多 PoP 节点请求同一 URL 均回拒绝；日志查询确认不再新增外部对泄露路径的 200 读取 |
| 5. 轮换已泄露秘密 | 凡曾被未授权面读取或进入前端 bundle/日志的秘密（云 AccessKey、DB 口令、API token、JWT 签名密钥、私钥）全部吊销并换发，更新所有消费方 | 云平台/IdP 侧密钥最后使用时间与旧 key ID 调用审计，确认旧凭据已停用而非仅改文件 |
| 6. 处理历史与防回归 | 清理 Git 历史中秘密（评估改写历史对协作者影响）并删除/清理 CI 历史 artifact 与缓存；节点间配置一致性核对 | 全节点并发复测一致；CI 重新运行 gitleaks 且开启 `--redact`、`--ignore-gitleaks-allow`，人工审阅所有 `.gitleaksignore`/baseline 增量条目 |

## 4. 检测观测与核对清单

### 4.1 信号、日志字段与误报边界

| 监测点 | 关键日志/事件字段 | 可疑信号组合 | 误报边界 |
| --- | --- | --- | --- |
| Web/CDN 访问日志 | `client_ip`、`host`、`uri`（去 query 敏感值后保留 path）、`http_status`、`response_bytes`、`content_type`、`user_agent`、上游节点 ID | 单源短时间请求大量 `.git/objects/`（40 位十六进制分片）、`.bak`、`.swp`、`~` 结尾路径，或固定 404 比例很低但大量命中软 404 基线外的 200 | 部署探针、爬虫、误配置监控与合法下载 `.zip` 发布包；软 404 站点大量随机路径都回 200，单看 200 计数必误报 |
| 反代与后端上游差异 | 请求入口边缘 ID、后端 upstream IP、`upstream_response_time` | 同一路径在负载均衡不同 upstream 节点上返回不同状态码/长度（WSTG `03-...` 第 191 行提示的节点不一致） | 蓝绿发布或滚动重启窗口期的短暂差异；需对齐部署事件时间线 |
| 管理/Actuator 审计 | 管理端口连接来源 IP、路径（`/actuator/heapdump`、`/env`、`/httptrace`）、认证主体、响应字节数 | 非运维网段/非堡垒机来源访问 `heapdump`（响应体常达数百 MB）或 `env`；绕过域名直接打节点 IP:port | 监控系统抓取 `/actuator/health`、Prometheus 抓取 `/actuator/prometheus` 属设计内高频行为，白名单按精确路径而非整个 `/actuator` 前缀 |
| 云对象存储审计（S3 CloudTrail data events / GCS audit logs） | `eventName`（`ListBucket`/`GetObject`/`PutObject`）、`bucketName`、`key`（哈希或脱敏前缀）、`principalId`/`userIdentity`、`sourceIPAddress`、`readOnly` | 匿名/外部 principal 调用 `ListBucket` 或批量 `GetObject` 命中 `.env`、`terraform.tfstate`、`.sql` 后缀对象 | 公开静态站点资源被浏览器批量拉取；开启 data events 成本较高，未开启时需结合桶策略静态审计 |
| CI 日志与 gitleaks 扫描产物 | CI job ID、runner 标签、pipeline 定义文件路径、触发者/事件类型（push/MR）、finding 的 `RuleID`/`File`/`StartLine`/`Entropy`/`Fingerprint`（**不要把 `Secret` 字段原文打进告警平台**） | 非发布分支/外部 fork MR 流水线打印环境变量全量；构建产物包含 `.env` 或私钥路径；同一文件反复出现 `gitleaks:allow` 注释 | 测试夹具（fixture）中的假密钥格式串；gitleaks 熵与白名单本身允许部分误报，必须人工核实该字符串是否对应真实有效凭据（不对外部服务实测爆破） |

ATT&CK 对照（防御分类参考，不凭单条日志定性）：明文凭据文件泄露与凭据搜寻方向对应 `T1552.001`（Unsecured Credentials: Credentials In Files）。公开 `.git` 拉取、Sourcemap 暴露、云桶误公开与预签名泄露在 ATT&CK Enterprise 中不宜硬套单编号，标注**写卡时核对**。

### 4.2 逐项核对清单

- [ ] 是否存在「`index.php` 被解析而 `index.php.bak`、`connection.inc`、`config.yaml~` 回纯文本」现象；逐目录核对 Web handler 映射并覆盖全部后端节点。
- [ ] 软 404 校准基线是否建立；自动化候选命中是否经过状态码 + `Content-Type` + 正文非空占位/非通用模板人工核实（排除空 `backup.sql` 类误报）。
- [ ] `.git`、`.docker`、`.env`、`.npmrc`、`.dockercfg`、`.tfstate` 是否已移出 document root 或被边缘与源站双层拒绝；Windows 8.3 短文件名是否关闭或做回归测试。
- [ ] Actuator 是否只暴露最小必要端点（`env`/`heapdump`/`httptrace`/`loggers` 默认不公开）；管理端口直连 IP:port 是否不可绕过反代访问；Jenkins/网关管理控制台是否禁匿名读/构建与未完成向导。
- [ ] 生产前端 bundle、HTML 注释与 `.map` 是否经过上线前检查；`.map` 若上传错误监控平台是否限制公网下载，bundle 中是否存在带公开前缀的敏感环境变量。
- [ ] 云桶是否默认拒绝公共 list/read、开启 S3 Block Public Access；IAM 是否误绑 `allAuthenticatedUsers`；Azure 公共级别是 `Private`/`Blob` 还是 `Container` 是否符合业务意图。
- [ ] 预签名/SAS 是否限制到单对象、单方法、短过期；是否误用账户级 SAS；URL query 是否进入反代/CDN access log；是否了解单条预签名无法单独提前吊销的约束。
- [ ] 开启 versioning / 跨区复制 / lifecycle 的桶在修复后是否同步清理了旧版本、软删除副本与目标桶权限。
- [ ] CI 仓库是否明文出现硬编码 token 而非 `${{ secrets.* }}` 引用；历史构建日志是否回显秘密、artifact 是否夹带 `.env`；`gitleaks` 在 CI 是否默认带 `--redact` 与 `--ignore-gitleaks-allow`。
- [ ] 每次 gitleaks 配置变更是否审查 `[[allowlists]]` 的 `MatchCondition`（默认 `OR`）、是否漏写 `targetRules` 而变成全局豁免、stopword 是否过短导致子串误杀。
- [ ] 凡确认公开暴露过的秘密是否已完成服务端吊销与轮换，且验证旧 key ID 不再产生有效调用。

## 5. 来源与许可

- **上游来源与固定版本**（取得时间均为 **2026-12-24**）：
  - `gitleaks/gitleaks`，`https://github.com/gitleaks/gitleaks`，固定 commit `5f6ec56cfa6f8c67648d863582c7ae2f206d5c1c`（提交时间 `2026-10-23T15:44:59-05:00`），MIT 许可（[LICENSE](上游原文/gitleaks/LICENSE)）；归档 6 个文件：`config/gitleaks.toml`、`config/config.go`、`config/rule.go`、`config/allowlist.go`、`detect/detect.go`、`cmd/root.go`，位于 `上游原文/gitleaks/`。
  - `OWASP/wstg`，`https://github.com/OWASP/wstg`，固定 commit `9416755578669d3ba84bfcd95b88f32581debaa3`（提交时间 `2026-12-23T17:51:44-05:00`），CC BY-SA 4.0 许可（[LICENSE](上游原文/wstg/LICENSE)）；归档 4 个文件：第 3 节引用链接所示的 `03-Review_Old_Backup...md`、`09-Cloud_Storage.md`、`04-Enumerate_Infrastructure_and_Application_Admin_Interfaces.md` 与 `05-Review_Web_Page_Content_for_Information_Leakage.md`，位于 `上游原文/wstg/`。
  - 逐文件哈希与清单说明见 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) 与 [上游原文/README.md](上游原文/README.md)。
- **许可**：上游 gitleaks 为 MIT；上游 WSTG 为 CC BY-SA 4.0（**独立归档，不并入自写 MIT 内容**），其文本仅作短句引用并标行号。本文自写中文拆解、命令模板、检测观测与修复核对表由本项目补写，采用 MIT 许可；文中主机与口令示例均为 `127.0.0.1` 回环与文档示意值，无真实凭据。
- **适用条件与证据状态**：证据状态为 **`静态摘录`**。gitleaks 行号与行为对应上述固定 commit，WSTG 引文对应固定 commit；未在本机运行 gitleaks、未对任何桶或 Actuator 发送测试请求。命令模板与工具子命令参数随版本可能变化，执行前须在隔离授权环境核对 `gitleaks --help` 与实际 Web 服务器/云厂商当前控制面行为；不得用本文方法对未授权第三方系统发起探测或下载数据。
