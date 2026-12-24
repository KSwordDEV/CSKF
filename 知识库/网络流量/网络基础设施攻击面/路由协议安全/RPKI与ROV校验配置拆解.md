# RPKI 与 ROV 校验配置拆解（R-DEEP-107）

范围：按 RFC 6480 核对 RPKI 架构，按 RFC 6811 核对 BGP 前缀源验证（ROV）的 VRP 与状态判定，按 RFC 6810/8210 核对 RPKI 到路由器协议，并拆解 NLnetLabs/routinator 与 RIPE-NCC/rpki-validator-3 的配置默认值、ROV 状态计算与只读校验命令；同时说明 IRR/AS-SET 的辅助核对边界。所有命令只读取本地缓存或隔离环境配置，不向生产路由器推送 RTR 数据，不向公网仓库写入对象。

## 机制与材料拆解

### 1. RPKI 架构与资源授权（RFC 6480）

- RFC 6480 第 1 节列出三项核心要素：Resource Public Key Infrastructure（RPKI）、带数字签名的路由对象、存放 PKI 对象与签名路由对象的分布式仓库；目标是让资源持有者可验证地声明自己合法持有 IP 地址块或 AS 号，并授权一个或多个 AS 源起路由。
- 第 2 节说明资源分配呈层级结构：根为 IANA，其下五个 RIR，再下是 NIR、LIR/ISP 与持有独立分配资源的订阅者；证书沿分配层级签发，把 IP 地址与 AS 号资源绑定到公钥基础设施。
- 初始应用是由地址持有者发布路由源授权（ROA），让其他 AS 可据此构建更安全的 BGP 路由过滤；RFC 6480 只给出架构与对象类型，具体校验语义以 RFC 6811 与 RPKI 相关标准为准。

### 2. ROV、VRP 与三态判定（RFC 6811）

- RFC 6811 第 2 节定义 VRP（Validated ROA Payload）：从已验证 ROA 得到 `(IP address, prefix length, maximum length, origin AS number)`；Route Origin ASN 取 AS_PATH 最后一个段中 AS_SEQUENCE 最右侧 AS，AS_SET 场景按原文规则处理。
- 第 2.1 节伪代码给出三态：若存在覆盖该路由前缀的 VRP，且路由前缀长度不超过 `max_length` 且源 AS 匹配，则为 Valid；若存在覆盖 VRP 但 AS 或长度不匹配，则为 Invalid；若没有任何覆盖该路由的 VRP，则为 NotFound。实现与 [routinator/src/validity.rs](上游原文/routinator/src/validity.rs) 的 `RouteValidity::new`/`state()` 一致：分别累计 `matched`、`bad_asn`、`bad_len`，`matched` 非空为 `Valid`，`matched` 为空且有 `bad_*` 为 `Invalid`，三者为空为 `NotFound`。
- 第 3 节要求实现必须支持按验证状态匹配并设置路由策略，且必须支持四字节 AS 号。注意：ROV 只验证“源 AS 是否有权发布该前缀”，不验证整条 AS_PATH，也不阻止合法对等体异常导出路由；路由泄露仍需 IRR/AS-SET 与对等体策略过滤。

### 3. RPKI 到路由器协议（RFC 6810/8210）

- RFC 6810 定义 RPKI-RTR v0，RFC 8210 定义 v1 并更新 RFC 6810；RFC 8210 第 5.1 节字段包含 Protocol Version（当前 1）、PDU Type、Serial Number、Session ID。缓存完成一次经过严格验证的更新后递增 Serial Number；缓存启动时生成 Session ID 标识实例，路由器据此判断序列号是否仍与同一缓存实例对应。
- Routinator 手册说明内置 RTR 服务器同时支持 RFC 6810（v0）与 RFC 8210（v1），但不支持 v1 引入的 router keys。配置或排障时需记录客户端协商的版本与会话参数。
- 核对说明：批次条目列出的 RFC 8218 经核对是 MP-OLSRv2（MANET 多路径 OLSRv2 扩展），与 RPKI/ROV 无关，未归档；本页使用 RFC 6480/6811/6810/8210。原文清单见 [上游原文清单](上游原文/README.md)。

### 4. IRR 与 AS-SET 的辅助边界

- 互联网路由注册库（IRR）保存 RPSL 对象，常见类型包括 `aut-num`、`as-set`、`route`、`route6`；`as-set` 用于展开成员 AS，`route`/`route6` 记录某 AS 对前缀的源起声明。IRR 数据由各注册库维护，语法与查询方式不一致，且可能滞后或缺失。
- 工程上常用 IRR 与 AS-SET 生成 BGP 前缀/AS_PATH 过滤策略，再与 RPKI ROV 互为补充：RPKI 给出密码学可验证的源授权，IRR 提供更细的对等体与成员关系；两者不一致时不能默认 IRR 正确，也不能把 IRR 缺失直接判为劫持。
- 只读查询可用各 IRR 的 `whois` 客户端或网页查询；不同 IRR 的 `-T` 过滤与主机名不同，写卡时按所选 IRR 的官方查询说明核对。

### 5. Routinator 配置与代码拆解

- 固定提交 `dca02552cfdde601ff81b3ec00b484002e7e1962`（BSD-3-Clause，见 [上游原文/routinator/LICENSE](上游原文/routinator/LICENSE)）。
- [routinator.conf.example](上游原文/routinator/etc/routinator.conf.example) 定义 TOML 配置：`repository-dir` 为必填缓存目录；支持附加 TAL（`tals`、`extra-tals-dir`）、`exceptions`（RFC 8416 SLURM 本地例外）、`strict`、`stale`、`refresh`、`retry`、`expire`、`history-size`、`rtr-listen`、`http-listen`、`log-level` 等；说明 `repository-dir` 的相对路径相对于配置文件所在目录解释。
- [routinator.conf.system-service](上游原文/routinator/etc/routinator.conf.system-service) 的最小服务配置只设置 `repository-dir = "/var/lib/routinator/rpki-cache"`、`rtr-listen = ["127.0.0.1:3323"]`、`http-listen = ["127.0.0.1:8323"]`，默认只监听回环地址。
- [src/config.rs](上游原文/routinator/src/config.rs) 第 33/42/48/51/54/85/88 行给出默认值：`DEFAULT_STRICT = true`、`DEFAULT_REFRESH = 600`、`DEFAULT_RETRY = 600`、`DEFAULT_EXPIRE = 7200`、`DEFAULT_HISTORY_SIZE = 10`、`DEFAULT_STALE_POLICY = Reject`、`DEFAULT_UNSAFE_VRPS_POLICY = Accept`；还有 `DEFAULT_RTR_TCP_KEEPALIVE = 60s`、`DEFAULT_MAX_OBJECT_SIZE = 20_000_000`、`DEFAULT_MAX_CA_DEPTH = 32`。
- 版本差异提示：配置示例注释里写有 `#strict = false`、`#stale = "warn"`、`#refresh = 3600`，与本提交源码默认值不一致；未显式配置时以源码默认值为准，写卡时应附上实际运行版本 `routinator --version` 并核对对应 tag 的 `config.rs`。
- 手册说明 `server` 模式只有显式指定监听地址才打开套接字，并定期更新本地仓库；`vrps` 命令输出 VRP 列表，默认 `csv` 格式字段为 AS、前缀、maxLength、TAL 缩写；`validate` 可对单条或批量路由输出 `valid`/`invalid`/`not found`，`-j` 给出包含原因与 VRP 列表的 JSON。

```toml
# routinator.conf 示意（字段与默认值基于源码固定提交及配置示例）
repository-dir = "<REPO_DIR>"            # 必填；本地 RPKI 缓存目录
exceptions = []                          # RFC 8416 SLURM 本地例外；无则留空
strict = true                            # config.rs 默认 true；关闭前评估宽松校验影响
stale = "reject"                         # config.rs 默认拒绝过期 manifest/CRL
rtr-listen = ["127.0.0.1:3323"]          # 仅监听回环，供本地授权验证器测试
http-listen = ["127.0.0.1:8323"]         # 仅监听回环，供本地状态/VRP 查询
refresh = 600                            # 源码默认 600 秒，示例注释 3600 已过时
retry = 600
expire = 7200
```

条件：仅用于授权隔离环境的 Routinator 配置核对；`<REPO_DIR>` 使用自备本地路径，不把 RTR/HTTP 监听改为公网地址。
检测/噪声：配置本身不产生协议日志；启动后应观察初始校验日志、TAL 告警与监听端口，仅本地回环访问属正常。

### 6. RIPE RPKI Validator 3 配置对照

- 固定提交 `41f6fd719793ba2ded8b0dedd318d51b83ac9583`（BSD-3-Clause，见 [上游原文/ripe-validator/LICENSE.txt](上游原文/ripe-validator/LICENSE.txt)）。其 README 声明：“From 1st July 2021 this project is no longer maintained! ... Please migrate to an alternative RPKI Relying Party software!” 并列出 Routinator、FORT、OctoRPKI、RPKI-client、Prover、Rpstir2 等替代品。
- `rpki-validator/src/main/resources/application.properties`：`server.port=9176`，`rpki.validator.data.path=/tmp/rpki-validator-3-data/`，`rpki.validator.preconfigured.trust.anchors.directory` 指向预置 TAL 目录，配置了 RIPE RIS 路由视图转储与可见性阈值、rsync 下载间隔 `PT10M`、`rpki.validator.rrdp.trust.all.tls.certificates=false`、`rpki.validator.strict-validation=true`、`rpki.validator.rsync-only=false`。
- `rpki-rtr-server/src/main/resources/application.properties`：API/健康检查端口 `server.port=8081`，RTR 端口 `rtr.server.port=8323`，`rtr.server.address=localhost` 与 `server.address=localhost` 默认仅回环；`rpki.validator.validated.objects.uri` 指向本地校验器 `http://localhost:9176/api/objects/validated`；`rtr.client.refresh.interval=3600`、`retry=600`、`expire=7200` 与 RFC 8210 默认推荐值一致。文件注释还明确不建议把 API 或 RTR 服务直接暴露到外部。
- 与 Routinator 对照：RIPE Validator 使用 Spring properties + 独立 RTR 进程（8081 API、8323 RTR、9176 校验器），Routinator 使用单个 TOML 配置并在 `server` 模式内置 RTR/HTTP；两者都不应把管理/查询端口直接暴露到不可信网络。

## 只读命令卡

服务：RPKI/ROV 校验与 IRR 查询 ｜ 端口：本地 RTR 3323/tcp、HTTP 8323/tcp（示例配置） ｜ 动作：只读输出 VRP、校验单条路由、查询 IRR AS-SET ｜ 工具：`routinator`、`whois` ｜ 适用系统与版本：Routinator 0.x（手册标注 0.16.3-dev，固定提交 `dca0255`）；BIND/whois 客户端 ｜ 前提：本机已有授权缓存副本或隔离靶场配置；不向生产路由器推送数据 ｜ 占位符：`<CONFIG>`、`<REPO_DIR>`、`<OUTPUT_CSV>`、`<PREFIX>`、`<ORIGIN_AS>`、`<IRR_HOST>`、`<AS_SET>` ｜ 证据状态：文档核对

`routinator -c <CONFIG> -r <REPO_DIR> vrps -f csv -o <OUTPUT_CSV>`
条件：本地缓存已按 `<CONFIG>` 初始化且只需只读导出 VRP 时使用；`-o -` 可改为标准输出。
作用：输出 CSV 格式的 VRP（AS、前缀、maxLength、TAL），用于与 IRR/前缀清单离线比对。
`routinator -c <CONFIG> -r <REPO_DIR> validate -p <PREFIX> -a <ORIGIN_AS> -j -n`
条件：只校验一条已知路由、且不希望触发仓库更新时使用；`-n` 表示不更新本地仓库。
作用：输出该路由的 RPKI 校验状态与原因 JSON（`valid`/`invalid`/`not found`，含匹配或拒绝的 VRP 列表）。
`whois -h <IRR_HOST> <AS_SET>`
条件：所选 IRR 支持 RPSL 对象查询且允许匿名只读查询时使用；不同 IRR 的过滤参数写卡时按其查询文档核对。
作用：展开 AS-SET 成员，与 BGP AS_PATH 和 RPKI ROA 交叉核对。

预期输出与失败分支：CSV 每行含 AS 号、前缀、maxLength 与 TAL 缩写；`validate` 正常输出状态文本或 JSON，退出码 `0`；`-c` 指向不存在的配置、缓存目录不可读或参数错误时退出码非 `0`；`whois` 无结果或连接不到 `<IRR_HOST>` 时输出为空或超时，应与“对象不存在”区分。
检测/噪声：上述命令产生本地 CLI 输出与 Routinator 日志，不直接触发路由器告警；若在监测平台上定期运行相同查询，应纳入正常基线。

## 检测观测与核对清单

- RPKI 校验器信号：启动时的 TAL 获取/仓库同步失败、`stale` 对象告警（按配置可能拒绝导致连锁失效）、`unsafe-vrps` 过滤或告警、被拒绝 CA 影响子 CA 的日志、缓存更新后 VRP 数量骤降、`max-object-size`/`max-ca-depth` 限制触发的拒绝。
- ROV 路由信号：自有或客户前缀突然从 Valid 变为 Invalid（常见为源 AS 变化或更具体前缀超过 `maxLength`）、大量路由变为 NotFound、同一维护窗口内多前缀状态同时变化、RTR 会话断开后路由校验状态回退、路由器日志中的 RPKI 校验策略命中。
- RTR 会话字段：缓存地址与端口、Session ID 是否变化、Serial Number 是否回退/跳变、Protocol Version（v0/v1）、连接重试与过期计时；Routinator 不支持 v1 router keys 属已知边界，不应误报为故障。
- IRR/AS-SET 信号：AS-SET 展开缺失成员、`route`/`route6` 对象与 RPKI ROA 或实际源 AS 不一致、IRR 对象长期未更新、同一前缀出现多个冲突源 AS 声明；IRR 仅作辅助证据，不单独作为劫持结论。
- 误报边界：新发布的 ROA 尚未被所有缓存同步、RIR 仓库或 rsync/RRDP 暂时不可达、本地 `exceptions`/SLURM 例外、计划内切换严格校验或 stale 策略、路由聚合导致前缀长度变化、监控探活访问本地 `/status` 或 `/metrics`；这些情况应结合变更窗口与缓存时间判断。
- 关联核对：[BGP 机制与劫持复现边界](BGP机制与劫持复现边界.md) 说明前缀劫持与路由泄露差异；[BGP 路由协议检测](../../防守检查命令卡/路由协议与分段绕过检测.md) 与 [网络检测与协议日志检测映射](../../../检测响应/检测工程与证据/网络检测与协议日志/检测映射.md) 给出路由侧观测字段。
- ATT&CK ID：写卡时核对（本页未逐条映射 technique ID）。

## 来源与许可

- 来源：NLnetLabs/routinator（https://github.com/NLnetLabs/routinator），固定提交 `dca02552cfdde601ff81b3ec00b484002e7e1962`，许可 BSD 3-Clause（[上游原文/routinator/LICENSE](上游原文/routinator/LICENSE)）。
- 来源：RIPE-NCC/rpki-validator-3（https://github.com/RIPE-NCC/rpki-validator-3），固定提交 `41f6fd719793ba2ded8b0dedd318d51b83ac9583`，许可 BSD 3-Clause（[上游原文/ripe-validator/LICENSE.txt](上游原文/ripe-validator/LICENSE.txt)）；上游已停止维护，仅作历史配置对照。
- 来源：IETF RFC 6480（RPKI 架构）、RFC 6811（BGP Prefix Origin Validation）、RFC 6810（RPKI-RTR v0）、RFC 8210（RPKI-RTR v1），https://www.rfc-editor.org/ ，许可见 RFC 文档版权条款；RFC 8218 经核对为 MP-OLSRv2，未纳入。
- 取得时间：2026-12-24；文件清单与校验值见 [上游原文清单](上游原文/README.md) 与 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。
- 适用条件：仅作 RPKI/ROV 机制与配置静态核对；不向公网 RPKI 仓库发布对象，不在生产路由器上执行 RTR 推送或策略变更，不写真实缓存路径与凭据。
- 证据状态：文档核对（配置字段与状态计算均已对照固定提交源码、配置示例与 RFC，未在本机启动 Routinator/RIPE Validator 或连接 RTR 客户端）。
