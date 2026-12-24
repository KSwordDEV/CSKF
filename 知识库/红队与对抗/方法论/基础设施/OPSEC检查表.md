# 红队 OPSEC 检查表（R-OPS-03）

## 1. 标题与范围

本文对应 [RED-HANDOFF.md](../../../../RED-HANDOFF.md) 的 `R-OPS-03` 行，给出红队行动在开工、执行中、交付前与撤收四个阶段可直接打勾核对的 OPSEC（操作安全）检查表，覆盖五类要求：身份/IP/时区、工具指纹、日志自审、归因控制、禁止动作核对。这里的 OPSEC 指**红队对自身操作痕迹、工具默认特征、基础设施关联面与 ROE 合规边界的自检**，使蓝队面对的是设计内的测试画像而非意外泄露；**绝不包含删除、篡改或关闭蓝队侧日志与防护**的步骤。禁止动作红线的书面依据见 [ROE核对.md](../../基础设施命令卡/ROE核对.md)，供应链与工具发布自检见 [工具自检.md](../../基础设施命令卡/工具自检.md)。

安全边界：全部检查项只针对自有或书面授权隔离靶场设施；示例域名用 `.test`（如 `<DOMAIN>` 示例 `ops.lab.test`），IP 只用回环、RFC 1918 私网（`10.0.0.0/8` 等）或文档网段（`192.0.2.0/24`、`198.51.100.0/24`、`203.0.113.0/24`）。占位符统一为 `<OPERATION_ID>`、`<OPERATOR_ID>`、`<EGRESS_IP>`、`<BIZ_TZ>`、`<C2_HOST>`、`<DOMAIN>`、`<CERT_SHA256>`、`<PROFILE_SHA256>`、`<URI_PREFIX>`、`<CONTACT>`、`<EVIDENCE_ID>`；不写真实凭据、真实 C2 地址或真实域名。

证据状态：**静态摘录**。本文对照 Sliver、RedWarden、evilginx2、Gophish 固定提交的源码/文档摘录日志字段、默认值与过滤行为，未在靶场运行任何 C2 或代理程序，未统计真实蓝队告警命中。

## 2. 机制与材料拆解与核对项

使用方法：在行动准备单中逐项执行 `[ ]` 检查；任一「一票否决」项（标 **[红线]**）不通过即暂停开工或停止当前动作，联系 `<CONTACT>` 复核并记录到行动日志。每条核对项同时列出机制依据（引用上游具体文件/函数/行号）和「自检判据 / 不通过处置」。

### 2.1 身份 / IP / 时区核对

**机制拆解（上游依据）**：

- **操作端身份与来源 IP 会写进服务端审计**：Sliver [`Audit Log.md`](../../../网络流量/控制通道与远程任务/Sliver/docs/sliver-docs/pages/docs/md/Audit%20Log.md) 第 1、20 行说明审计日志记录服务端一元 gRPC 请求以及 session/beacon 注册，`msg` 字段内含 `request`（仍是 JSON 字符串）、`method`、`user`、`remote_ip` 与可选 `session`/`beacon`。即操作员用什么账号（`user`）从哪个管理端 IP（`remote_ip`）调用了哪个 RPC，都会留痕。示例条目（第 12 行）时间字段为 `"time":"2021-06-16T10:22:54-05:00"`（带服务器本地时区偏移），第 19 行指出 `level` 在 RPC 请求为 `info`、注册事件为 `warning`（只筛精确值 `warn` 会漏掉注册事件）。
- **三处组件时间戳时区不一致**：Sliver `audit.json` 用带本地偏移的服务器时间（示例 `-05:00`）；RedWarden [`proxylogger.py`](上游原文/RedWarden/lib/proxylogger.py) 第 70 行强制用 UTC `time.strftime("%Y-%m-%d/%H:%M:%S", time.gmtime())`；Gophish [`campaign.go`](上游原文/Gophish/models/campaign.go) 第 160 行 `AddEvent` 用 `e.Time = time.Now().UTC()`。跨组件核对「时间窗外操作」前必须先换算到 UTC，且校对各主机 NTP 同步状态。
- **直连测试绕过代理出口**：植入体通常按系统代理或配置代理出口回连，而操作员手工 `curl <DOMAIN>` 或浏览器验证托管页时默认走路由表直连出口——操作端出口 `<EGRESS_IP>` 可能从授权 VPN 出口变成办公网或家庭宽带 IP，直接写进重定向器访问日志和蓝队网关日志。

**检查项**：

- [ ] **[红线]** 管理面连接只经授权跳板/SSH 隧道/mTLS 专用监听，Teamserver 管理端口未直接暴露公网；核对 `ss -ltnp` 或安全组规则中监听地址绑定（绑定 `127.0.0.1` 或私网管理地址，而非 `0.0.0.0` 对全网开放）。
- [ ] **身份隔离**：`<OPERATOR_ID>` 使用演练专用账号与专用 SSH 密钥/GPG 密钥，证书 CN 与 git `user.name`/`user.email` 不含操作者个人邮箱、真实姓名缩写或工号；核对命令见自检记录（不在清单写真实邮箱）。
- [ ] **出口 IP 与分流核查**：分别检查「操作端管理连接出口 IP」与「浏览器/`curl` 验证 `<DOMAIN>` 时的源 IP」是否均为批准的 `<EGRESS_IP>`（在重定向器访问日志中按测试 UA 过滤自己的测试请求核对源 IP）；若发现办公/家庭真实出口 IP 出现在目标侧日志，立即记录时间与源 IP 并通知 `<CONTACT>` 按 ROE 评估影响，不尝试修改目标侧日志。
- [ ] **时钟与时区核查**：所有 Teamserver、重定向器、托管节点、操作终端启用 NTP 并记录时区偏移；跨源时间线对齐脚本统一先转 UTC，核对单次测试动作在 RedWarden（UTC）、Gophish（UTC）、Sliver（本地偏移）三处的时间差只等于真实先后间隔。
- [ ] **作息与目标时区**：心跳间隔与交互任务下发时段与目标业务时区 `<BIZ_TZ>` 的工作窗口设计一致（夜间突发大批量下载或跨时区秒级连续操作属于高曝光特征，除非 ROE 特意测试非工作时段场景）；测试浏览器访问 `<DOMAIN>` 时使用受控测试环境，不夹带个人浏览器的语言/地区/插件画像。

### 2.2 工具指纹核对

**机制拆解（上游依据）**：

- **HTTP C2 默认生成参数是可检索静态指纹**：Sliver [`http-c2.go`](../../../网络流量/控制通道与远程任务/Sliver/server/configs/http-c2.go) 第 141–194 行 `GenerateDefaultHTTPC2Config()` 中：第 31–32 行常量 `DefaultChromeBaseVer = 106`、`DefaultMacOSVer = "10_15_7"`；第 152–155 行 `NonceQueryArgChars: "abcdefghijklmnopqrstuvwxyz"`、`NonceQueryLength: 1`、`NonceMode: "UrlParam"`；第 163–165 行 `Extensions: []string{"js", "", "php"}` 与路径段长度/数量上下限（`MinFileGen: 2`、`MaxFileGen: 4` 等）；第 170–177 行服务端默认固定带 `Cache-Control: no-store, no-cache, must-revalidate`（`Probability: 100`），第 236–248 行 `Cookies` 池包含固定名称 `JSESSIONID`、`rememberMe`、`authToken`、`userId`、`theme`、`locale` 等。含义：不定制 HTTP C2 profile 时，URL 查询参数名是 1 个小写字母、文件扩展名落在 `js/空/php`、UA 中 Chrome 基础版本停留在 106 等特征会在流量中反复出现；`RandomVersionHeaders: false`（第 180 行）还固定了服务端版本头行为。配置结构详解见库内 [C2Profile配置块.md](../../../网络流量/控制通道与远程任务/代码卡/sliver/C2Profile配置块.md) 与 [MalleableHTTP块.md](../../../网络流量/控制通道与远程任务/代码卡/profile/MalleableHTTP块.md)。
- **重定向器与植入体 profile 必须同源**：RedWarden [`malleable_redirector.py`](上游原文/RedWarden/plugins/malleable_redirector.py) 第 58 行 `ProtocolTransactions = ('http-stager', 'http-get', 'http-post')`，按 `uri`、headers、`prepend`/`append` 与 `useragent` 区分合法请求；[`example-config.yaml`](上游原文/RedWarden/example-config.yaml) 第 429 行 `drop_invalid_useragent: True`（UA 不符即 DROP，reason:1）。`GlobalOptionsDefaults`（`malleable_redirector.py` 第 64–84 行）还给出非 HTTP 默认特征：`dns_max_txt: "252"`、`pipename: "msagent_##"`（第 75 行）、`ssh_banner` 默认值（第 80 行）、`tcp_port: "4444"`（第 83 行）——默认管道名/端口/SMB 帧头若不改，指纹先于加密内容暴露。
- **证书与协议握手特征**：Sliver [`HTTPS C2.md`](../../../网络流量/控制通道与远程任务/Sliver/docs/sliver-docs/pages/docs/md/HTTPS%20C2.md) 第 106 行默认 `https` 监听生成随机自签证书；植入体声称的 UA（如 Chrome on Windows）与实际 TLS 客户端指纹（JA3/JA4、ALPN、密码套件顺序）不一致是常见网络侧判据。DNS 协议层也有指纹字段：[`dns.proto`](../../../网络流量/控制通道与远程任务/Sliver/protobuf/dnspb/dns.proto) 第 6 行枚举 `NOP = 0; // aka FINGERPRINT`，第 24 行注释 `ID` 编码为 `8 bit message id + 24 bit dns session ID`；DNS 监听 `defaultMaxTXTLength = 254`（[`dns.go`](../../../网络流量/控制通道与远程任务/Sliver/server/c2/dns.go) 第 68 行）。同时注意 DNS Canary（[`DNS C2.md`](../../../网络流量/控制通道与远程任务/Sliver/docs/sliver-docs/pages/docs/md/DNS%20C2.md) 第 32 行）：「These domains are not actually used by the implant code and are deliberately _not obfuscated_ so that they show up if someone runs `strings` on the implant」——若解析，会告警特定文件被发现，说明样本域名与触发痕迹在样本和 DNS 日志中都可被反查。
- **内网横向与元数据默认值**：Sliver [`Pivots.md`](../../../网络流量/控制通道与远程任务/Sliver/docs/sliver-docs/pages/docs/md/Pivots.md) 第 3、9、31 行规定 pivot 仅支持 session mode（非 beacon）、执行不可关闭的认证 P2P 密钥交换（只能与同一服务器生成的植入体通信），命名管道 pivot 仅 Windows 支持且默认 ACL 只允许当前用户/组（`--allow-all` 才会放宽）。二进制附带资源元数据见 [`Executable Metadata.md`](../../../网络流量/控制通道与远程任务/Sliver/docs/sliver-docs/pages/docs/md/Executable%20Metadata.md) 第 63–72 行：`name` 是发给服务器的文件名，`path` 是客户端本地路径；`name` 省略时自动取 `basename(path)`——手工指定 `name` 时若写入内部项目代号（如内部代号-icon.ico），会进入发给 Teamserver 的 protobuf 元数据。

**检查项**：

- [ ] **三方 profile 一致性**：植入体生成所用 profile、重定向器 `profile` 文件、Teamserver 实际加载 profile 的 SHA-256 完全一致（记录 `<PROFILE_SHA256>`），并在隔离环境用真实测试心跳走一遍「重定向器放行 → Teamserver 处理」链路，确认访问日志落入 `backend_name=c2` 而非 `decoy`。
- [ ] **默认指纹去默认化核对**：检查 UA 声称的浏览器主版本/OS 版本与当前演练时间代差不突兀、URL 参数名与路径扩展名符合自定义 profile（或明确把默认指纹作为蓝队识别教学点并在报告中说明）；检查自定义管道名、默认 TCP 端口（如 `4444`）和 SSH banner 是否仍在用上游默认值。
- [ ] **TLS 与证书核对**：`openssl s_client`（只针对 `<C2_HOST>`/`<DOMAIN>` 自有测试入口）核对证书 SAN 不含真实内部机器名或开发者个人域名，证书链与信任方式（公共 CA 或已受控导入的实验 CA）符合预期；核对自签默认证书未被误当作高隐蔽配置（对照 [C2架构.md](C2架构.md) 第 2.3 节）。
- [ ] **样本与资源元数据核对**：样本中不残留未授权的测试路径字符串、开发者用户名、真实内网主机名；`Executable Metadata` 的 `name` 只使用普通文件名（不带项目内部代号）；按 [工具自检.md](../../基础设施命令卡/工具自检.md) 生成并核对哈希清单。
- [ ] **P2P 横向参数核对**：pivot 监听只绑定在授权目标主机私网接口（示例 `<TARGET_IP>` 为 `10.0.0.0/24` 内地址）且记录默认监听端口（如 TCP pivot 示例端口 `9898`，见 `Pivots.md` 第 18 行）；非必要不加 `--allow-all` 放宽管道 ACL；演练结束关闭全部 pivot listener。

### 2.3 日志自审（己方产生的日志与蓝队可见遥测）

**机制拆解（上游依据）**：

- **Sliver `audit.json` 的范围缺口**：[`Audit Log.md`](../../../网络流量/控制通道与远程任务/Sliver/docs/sliver-docs/pages/docs/md/Audit%20Log.md) 第 1、3、5 行明确：文件默认位于 `$SLIVER_ROOT_DIR/logs/audit.json`（默认 `~/.sliver/logs/audit.json`）；**条目在执行前写入，不能据条目断言执行成功**；仅客户端侧操作与交互式 `shell` 内输入**不进入审计日志**；默认 50 MB 轮转、最多 20 个压缩备份、最多保留 90 天。因此「看 audit.json 里没有就是没做」和「看 audit.json 里有就是执行成功」两种推断都是错的；控制台录制（console recordings）另有独立存储与保留规则。
- **访问日志会记录完整请求行与转发头**：RedWarden [`proxyhandler.py`](上游原文/RedWarden/lib/proxyhandler.py) 第 335、356 行 RedELK 格式日志写入 `client:%h:%{remote}p`（真实连接对端与端口）、`xforwardedfor:%{X-Forwarded-For}i`、headers `{User-Agent|Host|X-Forwarded-For|X-Forwarded-Proto|X-Host|Forwarded|Via}` 与 `request:%r`（完整请求行）。`request:%r` 包含 URL 查询串——若令牌或会话标识放在 URL 参数中，会明文落盘。开启 `debug` 时，`proxylogger.py` 第 113–119 行 `trace` 分支还会把更长技术输出/报文转储写入 `log` 文件；evilginx2 在 debug 下明文记录 Cookie 值（[`http_proxy.go`](上游原文/evilginx2/core/http_proxy.go) 第 994、1000 行）。
- **Gophish 事件与 webhook**：[`campaign.go`](上游原文/Gophish/models/campaign.go) 第 87–90 行 `EventDetails` 含表单 `Payload` 与 `Browser`；第 160–171 行事件时间取 UTC，且在 `db.Save(e)` 前调用 `webhook.SendAll` 推给所有活跃 webhook（URL+Secret）。

**检查项**：

- [ ] **自审时间线交叉源完整**：自审报告不只贴 `audit.json`；按 `<OPERATION_ID>` 对齐四类己方记录：Teamserver `audit.json`（含 `level=info` RPC 与 `level=warning` 注册两类）、重定向器 access log（区分 `c2` 与 `decoy` 后端标签）、Gophish 事件时间线（`EventSent`→`EventOpened`→`EventClicked`→`EventDataSubmit`/`EventReported`）、托管节点访问日志。`shell` 交互命令与纯客户端操作另由操作员在行动日志中人工补记（标注「人工补记」而非冒充自动审计）。
- [ ] **日志敏感字段清理与脱敏**：检查己方日志是否误写明文口令、API Token（如 `<GOPHISH_API_KEY>`）、私钥或会话 Cookie 值；发现误记时，导出脱敏副本用于报告并哈希归档，原始含密临时日志按 ROE 安全删除；确认所有组件 `debug`/`trace` 模式在正式演练阶段处于关闭状态（仅排障窗口临时开启并登记）。
- [ ] **webhook 与外部集成审查**：列出 Gophish 全部活跃 webhook 与 C2 外部通知（如 Sliver 通知/webhook）的 URL 域名与 IP，确认全部属于 ROE 允许的接收方（内网占位 `<WEBHOOK_HOST>` 或私网地址），无指向公共 webhook 调试站或个人账号的外部推送。
- [ ] **日志容量与保留窗口核对**：核对 `audit.json` 轮转上限（50 MB × 20 备份）能否覆盖演练时间窗——长周期高操作量演练可能在结束前就把早期 RPC 轮转掉；提前在受控位置做只读增量归档，并记录归档文件 `<EVIDENCE_ID>` 与 SHA-256。
- [ ] **蓝队遥测自审边界**：自检蓝队告警是为了度量可检测性与改进测试画像，**只读取授权范围内提供给红队的紫队数据**；不登录未授权日志平台、不删除目标或重定向器上非本演练创建的日志、不关闭 EDR/SIEM 探针（除 ROE 单独书面豁免项）。

### 2.4 归因控制（关联暴露面自检）

**机制与风险拆解**：归因暴露往往来自基础设施与运营习惯的**交叉重叠**，而非单一 IP：

1. **域名、NS 与证书重叠**：把主 C2、一次性 stager 与钓鱼落地页放在同一证书 SAN 下，或共用同一自签 CA 的公钥指纹、同一 NS 子域命名规律，蓝队凭一张证书即可串出全部资产（证书与隔离池原则见 [C2架构.md](C2架构.md) 第 2.3–2.4 节；域名与证书命令核对见 [域名证书核对.md](../../基础设施命令卡/域名证书核对.md)）。
2. **支付、注册与账号元数据**：域名注册邮箱/WHOIS 联系信息、云厂商账号实名与账单标签、Git 提交作者与远端仓库账号、代码仓库包名（如 `go.mod` 里写了个人 GitHub 路径）都会成为元数据锚点。合法合规前提：使用组织批准的专用注册信息与账单渠道，遵守域名注册商与云服务商真实信息政策要求，不盗用身份或伪造证件。
3. **响应指纹与静态站模板**：重定向器默认 404 页面、`Server` 响应头版本（核对 [重定向基线.md](../../基础设施命令卡/重定向基线.md)）、默认标题或 favicon 与默认工具完全同款，或诱饵页内容年份陈旧/模板字段残留（如上游默认占位标题），都会把不同 IP 的节点归为同一控制方。
4. **公开情报平台自查的副作用**：只查询已知文件 SHA-256 是否存在（不提交文件字节）比「上传样本看杀软检出率」泄露面小；但即便查询哈希，也可能向第三方平台暴露演练关注的 IOC 值。**未经 ROE 允许，不上传测试样本到公开平台，也不批量提交内部 IOC 查询外部商业平台**；优先使用离线规则与本地沙箱核对。

**检查项**：

- [ ] **跨池关联审查**：用资产清单抽查长驻池、一次性池、投递池三组资产：证书 SHA-256/公钥、SAN 交集、NS 记录、注册联系邮箱、服务器 favicon/标题/404 模板无意外交集（若有意设计关联以测试蓝队情报聚类能力，须在测试计划中显式声明）。
- [ ] **元数据与账号审查**：检查打包发布目录中的脚本注释、git 配置、文档属性、截图与终端回显，确认不含个人桌面路径（如 `/Users/<PERSONAL_USER>/...`）、内部主机名、个人账号头像或通知弹窗。
- [ ] **外部提交禁令核对**：确认团队内没有为「省事查杀软」把客户相关样本或内部 IOC 上传公共多引擎平台；工具自检只按 [工具自检.md](../../基础设施命令卡/工具自检.md) 的哈希、签名与离线扫描执行。
- [ ] **运维痕迹清理**：临时 SSH `known_hosts` 别名、shell 历史中的临时口令参数、云 API 临时配置文件（`~/.aws` 或等价凭据文件）在撤收时清理或吊销对应临时凭据；不把临时私钥写入聊天记录或工单正文。

### 2.5 禁止动作核对（ROE 红线）

依据 [ROE核对.md](../../基础设施命令卡/ROE核对.md) 的七类字段（授权方、目标范围、时间窗、允许动作、禁止动作、联系人、停止条件）逐项核对：

- [ ] **[红线]** **范围一票否决**：任何目标 IP/域名/云资源 `<TARGET_IP>`/`<DOMAIN>` 均在书面 `<TARGET_CIDR>` 与域名清单内；发现落入未授权网段、云厂商共享基础设施、其他租户地址或公网第三方服务时，立即停止并向 `<CONTACT>` 报告（对照 [C2架构.md](C2架构.md) 失败切换配置，确认后端切换目标只指向 `<BACKEND_A>`/`<BACKEND_B>` 授权私网/回环地址）。
- [ ] **[红线]** **时间窗一票否决**：当前 UTC 时间处于 `<START_EPOCH>`–`<END_EPOCH>` 内；定时任务、延迟执行的清理脚本、beacon 唤醒任务若可能在窗口外触发，已在窗口内完成验证或禁用。
- [ ] **[红线]** **破坏与可用性红线**：不执行 DDoS/流量洪峰压垮型动作，不删除/加密/破坏生产业务数据（勒索式影响测试仅用自造空标记文件在授权隔离目录内演示并即时恢复），不修改关键系统引导与固件。
- [ ] **[红线]** **数据外发边界**：测试数据只用自造标记文件（带 `<MARKER>` 的假数据），不把客户真实敏感数据、真实凭据库或源码外传到未经批准的外部存储/个人云盘/SaaS；云通道测试只用授权测试桶/测试队列（如 `<BUCKET>`）。
- [ ] **[红线]** **社工与凭据边界**：只向授权演练收件人清单发送钓鱼邮件；不收集或留存测试对象的真实口令（表单只收测试值，见 [投递设施.md](投递设施.md) 第 2.6 节）；AiTM 只对靶场模拟 IdP 或书面明确授权的测试身份验证环境启用。
- [ ] **[红线]** **持久化与超期驻留**：持久化机制只在 ROE 明确允许的位置与时长内存在，到期必须随撤收一并移除（见 [清理撤收.md](../../基础设施命令卡/清理撤收.md)）；不留未登记在资产清单中的「备用隐藏通道」。
- [ ] **[红线]** **紧急停止响应**：收到蓝队/客户应急联系人 `<CONTACT>` 的停止通知，或触发 ROE 停止条件（生产影响、异常业务中断、范围漂移、未知第三方受到牵连）时，**立即**停止所有动作（先停交互任务、停监听器转发或隔离 implant 网络，再做证据固定），不得为「抢救数据或维持权限」延迟停机。

## 3. 检测观测与核对清单

下表同时服务于「红队自检查漏」与「蓝队核对观测」：字段说明哪些遥测会让上述 OPSEC 失控点被蓝队或己方审计看到。

| 自检信号 | 日志/事件字段 | 误报边界与核对要点 | ATT&CK 对应（已核对本地 HTML） |
| --- | --- | --- | --- |
| 操作端直连 IP 暴露（未走代理/跳板） | 重定向器/托管 access log 的 `remote_host`（真实 TCP 对端）与 `X-Forwarded-For` 不一致；管理端防火墙日志来源 IP | 企业出口 NAT 或 CDN 回源也会改写来源；对照已登记的授权出口 `<EGRESS_IP>` 集合判定，而非见到陌生 IP 就告警 | [`T1090.002`](上游原文/文档/T1090.002.html)（Proxy: External Proxy，代理链缺失时对照）或写卡时核对 |
| 操作员管理行为留痕 | Sliver `logs/audit.json`：`level`（`info`/`warning`）、`msg` 内层 `method`、`user`、`remote_ip`、`session`/`beacon`、`time`（本地时区偏移） | `audit.json` 在 RPC 执行前写入，有记录≠执行成功；不含交互式 `shell` 输入；过滤 `level` 时只匹配精确 `warn` 会漏掉 `warning` | 写卡时核对（框架审计日志属防御取证观测，非 ATT&CK 攻击技术本身） |
| 默认 C2 HTTP 静态指纹未改 | Zeek `http.log`/`proxy`：UA（Chrome 版本 vs OS 版本）、URI 扩展名（`js`/空/`php`）、1 字符小写查询参数、固定 `Cache-Control` 头与 Cookie 名 | 自定义 profile 或编码器开启后上述特征改变；单一 UA 字符串不足以定性，须结合路径/参数/时序分布；内部自研客户端也可能用固定 Cache-Control | [`T1071.001`](上游原文/文档/T1071.001.html)（Web Protocols） |
| 重定向器过滤误放/误拦 | RedWarden access log `backend_name`（`c2` vs `decoy`）、`statuscode`、`request`（含查询串）、`User-Agent` | 动态 peer 白名单（`allow_dynamic_peer_whitelisting: True`）在企业共享 NAT 出口下会把同出口其他来源一并加白，造成过滤策略失效而非工具本身「隐身」 | [`T1205`](上游原文/文档/T1205.html)（Traffic Signaling） |
| 样本/证书命名或外观与声称用途不符 | PE 版本信息/资源 `name`、文件名、自签证书主题与 SAN、favicon 与 404 模板哈希 | 正常软件打包工具也可能填通用字段或自签证书；用于蓝队检测映射时须结合下发渠道与签名信誉 | [`T1036`](上游原文/文档/T1036.html)（Masquerading，仅当测试包含伪装行为时适用） |
| 基础设施域名与服务器聚类 | DNS A/NS 记录与 TTL、证书透明度 SAN 与公钥复用、云实例元数据、注册时间窗 | 同一云商 IP 段或同一公共 CA 被海量正常站点共用，不能单凭 IP 段或 CA 归因；需 SAN/公钥/NS 多重交集 | [`T1583.001`](上游原文/文档/T1583.001.html)（Domains）、[`T1583.004`](上游原文/文档/T1583.004.html)（Server） |
| 明文秘密落盘与 webhook 外发 | 己方日志中出现 Cookie 值、Authorization、`SetAuthToken` 内容或表单口令字段；webhook 目标非内网 IP | 正则扫描告警易误中代码示例或文档占位符 `<API_KEY>`，核对实际值是否来自真实运行配置 | 写卡时核对（己方配置审计项，无直接对应单一攻击 ID） |
| 超窗或超范围动作 | `audit.json` 的 UTC 换算后 `time` 对比 `<START_EPOCH>`/`<END_EPOCH>`；访问日志目的 IP 不在 `<TARGET_CIDR>` | 先排除时钟未同步导致的时区偏差；Sliver `audit.json` 与 RedWarden/Gophish 时区基准不同，未转 UTC 前不得判违规 | 写卡时核对（ROE 合规项，非特定 ATT&CK 技术） |

## 4. 来源与许可

- **证据状态**：`静态摘录`。只对照固定提交源码与文档摘录默认参数、日志字段和过滤行为，未在靶场部署 C2/反代/邮件设施或采集真实蓝队告警。
- **代码与文档上游 1**：RedWarden，<https://github.com/mgeeky/RedWarden>，固定提交 `04ee73b684a84353a97aa9bff2d6b0d23bd16b73`，取得时间 2026-12-24，许可 GPL-3.0（[`RedWarden/LICENSE`](上游原文/RedWarden/LICENSE)）；库内归档见 [上游原文/README.md](上游原文/README.md) 与 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。GPL 上游**独立归档，不并入自写 MIT 内容**。
- **代码与文档上游 2**：BishopFox/sliver，<https://github.com/BishopFox/sliver>，固定提交 `42770b9b4fd47f2ad988cbcab95b3d3b4eb2b819`，许可 GPLv3；本页直接相对链接库内既有 `Sliver/` 归档文件（`Audit Log.md`、`http-c2.go`、`dns.proto`、`dns.go`、`HTTPS C2.md`、`DNS C2.md`、`Pivots.md`、`Executable Metadata.md`），不重复复制。GPL 上游独立归档，不并入自写 MIT 内容。
- **辅助交叉上游**：evilginx2（<https://github.com/kgretzky/evilginx2>，提交 `4c0988a1d9db4d172a185e979a38bfd0efdb5830`，BSD-3-Clause，[`evilginx2/LICENSE`](上游原文/evilginx2/LICENSE)）与 Gophish（<https://github.com/gophish/gophish>，提交 `95618469799295e2c0fec980805a2dfbb818816b`，MIT，[`Gophish/LICENSE`](上游原文/Gophish/LICENSE)），均独立归档于库内。
- **ATT&CK 与库内文档**：MITRE ATT&CK 技术页 HTML（`T1090.002`、`T1071.001`、`T1205`、`T1036`、`T1583.001`、`T1583.004`），<https://attack.mitre.org/>，取得时间 2026-12-24，按 MITRE ATT&CK 许可使用，独立归档不并入自写 MIT 内容；库内交叉文档 [ROE核对.md](../../基础设施命令卡/ROE核对.md)、[工具自检.md](../../基础设施命令卡/工具自检.md)、[重定向基线.md](../../基础设施命令卡/重定向基线.md)、[域名证书核对.md](../../基础设施命令卡/域名证书核对.md)、[清理撤收.md](../../基础设施命令卡/清理撤收.md)、[C2架构.md](C2架构.md)、[投递设施.md](投递设施.md)。
- **本项目补写**：五类 OPSEC 检查项、禁止动作红线清单与自检观测表均为原创内容，采用 MIT 许可，见 [本项目自写片段](../../../参考资料/来源说明/本项目自写片段.md)。
- **适用条件**：仅用于自有或书面授权的红队演练与紫队复盘；上游默认参数与日志格式对应上述固定提交，其他版本或二次编译版本须重新核对；不对真实第三方部署执行测试或清理动作。
