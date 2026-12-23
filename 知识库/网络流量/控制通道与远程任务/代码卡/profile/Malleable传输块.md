# Cobalt Strike Malleable C2 的传输块（R-C2X-91）
语言/运行时：Python 3.11+（仅标准库；生成并静态校验 Malleable C2 Profile 传输块骨架，不调用 Cobalt Strike） ｜ 平台与架构：Cobalt Strike teamserver（自有许可副本，Linux/Windows）+ Windows 植入体（x86/x64）与 DNS/SMB/TCP/SSH 监听 ｜ 依赖与版本：Cobalt Strike 4.x（以自有许可版本实际支持为准）、`c2lint`（随许可副本提供）、Python 3.11+（`json`/`os`/`re`/`sys`/`dataclasses`/`datetime`/`pathlib`/`string`） ｜ 前提与权限：仅自有许可副本或公开模板改写，仅本地隔离靶场与自有 `.test` 测试域，不写真实域名、公网 IP、凭据与密钥；不需要管理员权限 ｜ 动作：四层读取配置与五个占位符 → 校验域名、解析器、管道名、TCP 端口与 SSH 横幅 → 渲染 `dns-beacon`、`http-config`、SMB/TCP/SSH 顶层选项与最小 HTTP 事务骨架 → 轻量词法、块归属与键名检查 → 输出 profile 文本并用授权副本 `c2lint` 校验 ｜ 占位符：`<CONFIG_FILE>`、`<LOG_LEVEL>`、`<DNS_DOMAIN>`、`<DNS_RESOLVER>`、`<PIPENAME>`、`<TCP_PORT>`、`<SSH_BANNER>` ｜ 证据状态：文档核对

## 用途与边界

本卡对应 [RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md) 的需求行 R-C2X-91，面向防守方与学习者说明 Cobalt Strike Malleable C2 profile 中决定**非 HTTP 主传输外观与监听参数**的配置：`dns-beacon` 块（`set dns_idle`、`set dns_max_txt`、`set dns_sleep`、`set dns_ttl`、`set maxdns`、`set dns_strategy` 与 `beacon { dns_query ...; dns_record_type ...; }` 等按官方文档核对项）、SMB 命名管道（`set pipename`、`set pipename_stager` 与 `set smb_frame_header`）、TCP 监听键（`set tcp_port`、`set tcp_frame_header`）、SSH 监听键（`set ssh_banner`、`set ssh_pipename`），以及 `http-config` 的 `set headers`、`set trust_x_forwarded_for`、`set block_useragents`、`set header_order` 对照。HTTP 事务 `http-get`/`http-post` 与全局 `sleeptime`/`jitter` 见 [MalleableHTTP块.md](MalleableHTTP块.md)（R-C2X-13）；`stage`/`process-inject`/`post-ex`/`http-stager` 见 [Malleable注入与后渗透块.md](Malleable注入与后渗透块.md)（R-C2X-90），本卡只给最小 HTTP 事务使整份 profile 可被 `c2lint` 校验，不重复展开事务字段。

本卡提供 `profile_transport_builder.py`（Python 3.11+，仅标准库）与它生成的原创最小传输块骨架：脚本按 D02 四层优先级读取占位符，校验取值只在隔离靶场范围，替换模板变量并做轻量词法、块归属、键名与取值范围检查，把 profile 文本输出到标准输出。它**不是 `c2lint` 的替代品**：不加载 teamserver、不生成 payload、不创建监听器、不发送 DNS/SMB/TCP/SSH 流量。用途是在隔离靶场中把「profile 键 → 流量可观测字段 → 主机事件」这条链讲清楚，便于防守方按字段写检测、核对误报条件。

安全与许可边界：

- Cobalt Strike 是商业软件，运行 teamserver、Beacon 与随附 `c2lint` 需要有效许可。本卡不提供破解、盗版、许可文件或绕过许可的步骤，不复制、不分发其二进制、`c2lint` 或完整商业 profile。
- 示例骨架为本卡原创，依据库内归档的公开 4.9 风格 profile（`jquery-c2.4.9.profile`、`MalleableExplained.md`）、[机制与源码拆解](../../C2流量与协议特征/机制与源码拆解.md) 第 3.3 节与公开语法说明整理，不是官方完整模板；也可改用公开模板自行改写，但须遵守原模板许可并核对版本。
- 所有示例只使用本机回环地址（`127.0.0.1`）、保留测试域（`lab.test`）、虚构管道名与测试横幅，不写真实域名、公网 IP、令牌、凭据、密钥与外部服务地址。
- Malleable C2 只改变监听器与 Beacon 的通信外观，不改变 Beacon 的任务执行、注入与内存逻辑；把某个键改成与基线一致只降低简单规则命中，不能据此声称绕过检测。

配置注入、JSON Lines 日志与退出码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」；写法与注释按 [写作规范](../../../../../项目文档/写作规范.md)。本卡为静态撰写与文档核对，**本机没有授权的 Cobalt Strike 副本，`c2lint` 未运行；辅助脚本未运行、未采集实机事件或流量**，证据状态为 `文档核对`，不写成 `靶场实测`。

### 调用链关键约定与易错点

1. **块归属与版本差异（最容易写错的地方）**。Malleable C2 profile 的语句以 `;` 结尾、块用 `{ ... }` 包裹、`#` 到行尾为注释，字符串必须双引号。按库内归档的 `jquery-c2.4.9.profile` 第 180–255 行与 `MalleableExplained.md` 第 96–138 行核对：**`dns-beacon` 与 `http-config` 是独立块**；而 `tcp_port`、`tcp_frame_header`、`smb_frame_header`、`pipename`、`pipename_stager`、`ssh_banner`、`ssh_pipename` 都是**顶层全局 `set` 选项**，Cobalt Strike 4.x 没有 `tcp-beacon`、`smb-beacon`、`ssh-beacon` 块。清单行中的 `smb-beacon`、`TCP 监听`、`SSH 监听` 指配置的协议用途，不是花括号块名。库内归档的 Empire `malleable/profile.py` 第 40–46、51–127 行说明其解析器把块内 `set` 当作顶层信号处理，不能拿它反推 Cobalt Strike 的块归属。不同 4.x 版本选项有增减；`dns_strategy`、`beacon { set dns_query ...; set dns_record_type ...; }` 与 `http-config` 的 `header_order` 在本卡标注**“按官方文档核对”**，默认以注释形式保留在骨架中，脚本对启用这些键给 `WARN` 而不是 `ERROR`，最终以自有许可版本随附文档与 `c2lint` 为准。

2. **`dns-beacon` 的键与语义（CS 4.3 起集中到块内）**。下表按 `jquery-c2.4.9.profile` 第 203–243 行与 `MalleableExplained.md` 核对；标“按官方文档核对”的项不写进默认生效行：

| 键 | 骨架取值与单位 | 语义与观测映射 | 核对状态 |
| --- | --- | --- | --- |
| `set dns_idle` | `"127.0.0.1"`（IPv4） | 无任务时 DNS A 应答返回的固定地址；它决定空闲应答内容，不是解析器地址 | `jquery-c2.4.9.profile:226`；本卡取回环 |
| `set dns_max_txt` | `"252"`（字节） | 单条 TXT 应答携带数据的上限（DNS TXT 单串 255 字节边界内） | `jquery-c2.4.9.profile:227` |
| `set dns_sleep` | `"0"`（毫秒） | 每条 DNS 请求前强制休眠；设非 0 会拉长查询间隔 | `jquery-c2.4.9.profile:228` |
| `set dns_ttl` | `"5"`（秒） | 应答 TTL；短 TTL 使缓存快速过期、查询反复回源 | `jquery-c2.4.9.profile:229` |
| `set maxdns` | `"255"`（字节） | 单次 DNS 事务可承载的数据上限，影响请求分片与查询量 | `jquery-c2.4.9.profile:230` |
| `set dns_stager_prepend` / `set dns_stager_subhost` | `".resources."` / `".stage."` | DNS stager 子域前缀与 stage 子域前缀，拼在 `<DNS_DOMAIN>` 前 | `jquery-c2.4.9.profile:231–232` |
| `set beacon` / `get_A` / `get_AAAA` / `get_TXT` / `put_metadata` / `put_output` | `"a.bc."` 等 | 4.3 起的子域覆盖选项，区分心跳、下行 A/AAAA/TXT 与上行元数据/输出的子域前缀 | `jquery-c2.4.9.profile:235–240` |
| `set ns_response` | `"zero"` | 对 NS 类型查询的应答策略（公开示例为 `zero` / `drop`） | `jquery-c2.4.9.profile:241` |
| `set dns_strategy` | 骨架中注释 | 清单行要求核对的新增键；按官方文档核对 | 按官方文档核对 |
| `beacon { set dns_query ...; set dns_record_type ...; }` | 骨架中注释 | 清单行给出的嵌套写法；键名、取值与嵌套层级按官方文档核对，不与 `get_A`/`get_TXT` 等子域覆盖同时启用 | 按官方文档核对 |

   DNS beacon 请求量高，公开 profile 注释把它定位为低慢备份通道（见 `jquery-c2.4.9.profile:223`）；因此检测侧应看查询名结构、qtype 分布、TTL、TXT 长度与查询节律的组合，而不是单条查询。

3. **`smb-beacon` 与管道名（顶层选项，非独立块）**。`set pipename "<PIPENAME>"` 配置 SMB beacon 的命名管道名，`set pipename_stager` 配置 stager 管道名；名字里的每个 `#` 会被替换成随机十六进制字符，用于区分 teamserver 与会话（`jquery-c2.4.9.profile:195–199`、`MalleableExplained.md:101–102`）。公开 profile 明确提示 **Beacon 不检查目标主机上是否已有同名管道**，复用系统或第三方软件管道会造成冲突或被检测到。本卡 `<PIPENAME>` 默认 `cskf_lab_##`，派生 `pipename_stager` 与 `ssh_pipename` 都保持 `##` 随机后缀且不覆盖原名。`set smb_frame_header "\x80"` 是 CS 4.1 起给 SMB beacon 消息前置的帧头字节，在命名管道字节流中划界；处理方式与 TCP 帧头相同。SMB beacon 是点对点（P2P）通道，父 Beacon 通过 `link <host> <pipename>` 接入，stdin/stdout 不直接出现在父 Beacon 的 HTTP 事务里。

4. **TCP 监听相关键（顶层选项）**。`set tcp_port "<TCP_PORT>"` 指定 TCP 监听器的优先端口（公开注释记默认 `4444`，并说明 profile 端口优先于动态端口切换，见 `jquery-c2.4.9.profile:168–180`）；`set tcp_frame_header "\x80"`（CS 4.1 起）在每个 TCP beacon 消息前加固定字节序列作为帧头。检测侧可在非标端口的 TCP 流里观察同一帧头反复出现、帧长分布与周期回连；但 Zeek 等只解析 HTTP/DNS/SSL 的日志看不到自定义 TCP 帧内容，须用 `conn.log` 的字节/包计数兜底（见 [检测映射](../../C2流量与协议特征/检测映射.md) 第 4 节盲区表）。

5. **SSH 监听相关键（顶层选项）**。`set ssh_banner "<SSH_BANNER>"` 设定 SSH beacon 客户端横幅，默认是 `Cobalt Strike <版本>`，公开资料建议改成与伪装服务一致的 Linux/OpenSSH 横幅（`MalleableExplained.md:104,116`）；`set ssh_pipename` 设定 SSH P2P 通道使用的命名管道名（`MalleableExplained.md:105,117`）。SSH beacon 是横向移动用的伪 SSH 通道，握手后的应用数据并非标准 SSH 子系统，因此「横幅像 OpenSSH、但会话内容与时序不符合 SSH 基线」是跨层观测点。本卡示例横幅 `OpenSSH_8.9p1 LabTest (protocol 2.0)` 含虚构 `LabTest` 标记，仅作靶场占位，不冒充真实发行版。

6. **与 `http-config` 的对照**（作用于 teamserver 的所有 HTTP 响应，见 `MalleableExplained.md:121–138` 与 [MalleableHTTP块.md](MalleableHTTP块.md)）：

| 键 | 本卡骨架取值 | 语义与检测对照 |
| --- | --- | --- |
| `set headers` | `"Date, Server, Content-Length, Content-Type, Connection"` | 响应头集合与顺序；JA4H 类指纹与响应头顺序基线可对照。清单行的 `set header_order` **按官方文档核对**，默认注释，不替 `set headers` 断言 |
| `header "Name" "Value"` | `Server: nginx`、`Connection: keep-alive` | 固定响应头取值，与真实站点基线不符或自洽是弱信号；ともに `http-get`/`http-post` 的事务头共同构成指纹 |
| `set trust_x_forwarded_for` | `"false"` | 只有自有可信重定向器后才设 `"true"`，否则客户端可伪造 `X-Forwarded-For` 影响日志与访问判断；开启时须由重定向器覆盖该头 |
| `set block_useragents` | `"curl*,lynx*,wget*"` | 命中的 UA 返回 404 或诱饵页；与 `allow_useragents` 配合，观测代理/重定向器日志中的拦截记录 |

7. **块骨架与 `c2lint` 校验行**。`c2lint` 随授权副本分发，检查整份 profile 的语法、模拟事务与单元检查，输出 `[+]` 通过、`[!]`/`[OPSEC]` 警告、`[-]` 错误；它不按单个块单独运行。下表给出每块的最小骨架与「保留该块 + 最小 `http-get`/`http-post` 后」的校验命令；每块骨架也由 `profile_transport_builder.py` 一次性渲染为完整文件：

| 块/用途 | 最小骨架（占位符版） | `c2lint` 校验行（在自有许可副本目录执行） |
| --- | --- | --- |
| `dns-beacon` | `dns-beacon { set dns_idle "<DNS_RESOLVER_IP>"; set dns_max_txt "252"; set dns_sleep "0"; set dns_ttl "5"; set maxdns "255"; }` | `./c2lint "$work/dns-beacon.profile"`（另在靶机用 `dig @<DNS_RESOLVER> <DNS_DOMAIN> TXT` 核对查询与 TTL） |
| SMB（顶层） | `set pipename "<PIPENAME>"; set pipename_stager "<PIPENAME_STAGER>"; set smb_frame_header "\x80";` | `./c2lint "$work/smb-beacon.profile"`（主机侧用 Sysmon/ETW 管道事件核对命名管道） |
| TCP（顶层） | `set tcp_port "<TCP_PORT>"; set tcp_frame_header "\x80";` | `./c2lint "$work/tcp-beacon.profile"`（靶场抓包核对端口与帧头字节） |
| SSH（顶层） | `set ssh_banner "<SSH_BANNER>"; set ssh_pipename "<PIPENAME_SSH>";` | `./c2lint "$work/ssh-beacon.profile"`（核对横幅与 SSH 会话内容是否自洽） |
| `http-config` 对照 | `http-config { set headers "Date, Server, Content-Length, Content-Type, Connection"; set trust_x_forwarded_for "false"; set block_useragents "curl*,lynx*,wget*"; }` | `./c2lint "$work/http-config.profile"`（并对照 [MalleableHTTP块.md](MalleableHTTP块.md) 的事务预览） |
| 整份传输骨架 | 上列各项 + 最小 `http-get`/`http-post`（`/api/v1/feed`、`/api/v1/feed/submit`） | `./c2lint "$work/cskf-transport.profile"`；只有 `[-]` 行消失且退出码 0 才算通过，`[!]`/`[OPSEC]` 逐条判断 |

   表中 `<DNS_RESOLVER_IP>`、`<PIPENAME_STAGER>`、`<PIPENAME_SSH>` 是由 `<DNS_RESOLVER>`、`<PIPENAME>` 派生的说明性写法，不是新增 D02 占位符；脚本渲染时填入实际靶场值。`$work` 为系统临时目录，用完删除，不提交入库。

8. **失败分支口径**。脚本不联网、不写文件：参数/枚举/格式/长度错误按 `E_ARG` 退出 1；JSON 语法、BOM、非 UTF-8、重复键、顶层非对象、超过 1 MiB、字段类型不符或渲染后结构错误按 `E_JSON`/`E_VERIFY` 退出 3；配置文件读取权限被拒按 `E_PERM` 退出 4；未预期内部异常按 `E_INTERNAL` 退出 2。`c2lint` 失败不归脚本退出码，按输出行处理后重跑；本卡不修改、不绕过 `c2lint` 与 teamserver。

## 配置、占位符与日志

占位符按 [公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）第 2 节取值与四层合并：`命令行参数 > CSKF_* 环境变量 > JSON 字段 > 编译期默认值`。`<CONFIG_FILE>`、`<LOG_LEVEL>` 是 D02 固定表项；`<DNS_DOMAIN>`、`<DNS_RESOLVER>`、`<PIPENAME>`、`<TCP_PORT>`、`<SSH_BANNER>` 为 R-C2X-91 清单行要求的本卡补充项，沿用 D02 尖括号命名、JSON 小写下划线与 `CSKF_` 前缀规则（若晋升为公共占位符，需同步 D02 与 D18 术语表，本卡不改公共文件）。

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 默认常量/命令行 | 本卡用途与格式约束 |
| --- | --- | --- | --- | --- | --- |
| `<CONFIG_FILE>` | path，默认 `./cskf.json`；`--config` > `CSKF_CONFIG` > 默认；显式指定但不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `DEFAULT_CONFIG_FILE` / `--config` | JSON 配置文件路径；≤1 MiB、UTF-8 无 BOM、顶层须为对象 |
| `<LOG_LEVEL>` | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR`（D02 2.4） | `log_level` | `CSKF_LOG_LEVEL` | `DEFAULT_LOG_LEVEL` / `--log-level` | JSON Lines 日志过滤阈值 |
| `<DNS_DOMAIN>` | host，默认 `lab.test`（本卡补充） | `dns_domain` | `CSKF_DNS_DOMAIN` | `DEFAULT_DNS_DOMAIN` / `--dns-domain` | DNS beacon 查询后缀与 stager 子域拼接；小写 FQDN、≤253 字符、至少两个标签、必须以 `.test` 结尾，仅 `[a-z0-9.-]` 且标签不以 `-` 开头或结尾 |
| `<DNS_RESOLVER>` | ip[:port]，默认 `127.0.0.1:53`（本卡补充） | `dns_resolver` | `CSKF_DNS_RESOLVER` | `DEFAULT_DNS_RESOLVER` / `--dns-resolver` | 本地测试解析器 `IP:端口`；仅允许 IPv4 回环/私网段与 1–65535 端口；IPv4 部分用于 `dns-beacon` 的 `set dns_idle` 空闲应答，端口用于 `dig` 核对命令 |
| `<PIPENAME>` | string，默认 `cskf_lab_##`（本卡补充） | `pipename` | `CSKF_PIPENAME` | `DEFAULT_PIPENAME` / `--pipename` | `set pipename` 与派生 `pipename_stager`/`ssh_pipename` 的基名；1–61 字符、仅 `[A-Za-z0-9._#-]`、至少含一个 `#` 随机十六进制占位，不含 `\\.\pipe\` 前缀 |
| `<TCP_PORT>` | uint16，默认 `8443`（本卡补充） | `tcp_port` | `CSKF_TCP_PORT` | `DEFAULT_TCP_PORT` / `--tcp-port` | `set tcp_port` TCP 监听优先端口；十进制 1024–65535，避开特权端口与默认 4444 |
| `<SSH_BANNER>` | string，默认 `OpenSSH_8.9p1 LabTest (protocol 2.0)`（本卡补充） | `ssh_banner` | `CSKF_SSH_BANNER` | `DEFAULT_SSH_BANNER` / `--ssh-banner` | `set ssh_banner` SSH beacon 客户端横幅；1–128 字符、仅 `[A-Za-z0-9 ._()+:/-]`，不含 `"`、`;`、花括号、`#`、尖括号与控制字符 |

合并与校验规则：默认 `./cskf.json` 不存在时跳过文件层并记 `config.missing` `WARN`；显式 `--config`/`CSKF_CONFIG` 不存在退出 1（`E_ARG`），读取被拒退出 4（`E_PERM`）；JSON 语法错误、BOM、非 UTF-8、重复键、空文件、顶层非对象或超 1 MiB 退出 3（`E_JSON`）；字段类型不符（如 `tcp_port` 为布尔、字符串字段为数字）或环境变量端口解析失败退出 3（`E_VERIFY`）；`log_level` 非枚举、域名非 `.test` 结尾、解析器非回环/私网 IPv4、管道名非法、端口越界、横幅含非法字符或命令行参数非法退出 1（`E_ARG`）；未知 JSON 字段忽略并记一次 `config.unknown_fields` `WARN`，不打印字段值。派生关系：`pipename_stager` 与 `ssh_pipename` 由 `<PIPENAME>` 末尾 `#` 串替换为 `st##` / `ssh##` 得到，长度上限 61 字符；`dns_idle` 取 `<DNS_RESOLVER>` 的 IPv4 部分。

隔离靶场 `cskf.json` 示例（仅本卡字段；所有值均为虚构靶场值）：

```json
{
  "log_level": "INFO",
  "dns_domain": "lab.test",
  "dns_resolver": "127.0.0.1:53",
  "pipename": "cskf_lab_##",
  "tcp_port": 8443,
  "ssh_banner": "OpenSSH_8.9p1 LabTest (protocol 2.0)"
}
```
条件：仅在隔离靶场临时目录使用；不含真实域名、公网地址、令牌、凭据与密钥；测试后删除，不提交入库；可用 `jq -e . cskf.json >/dev/null` 校验语法；`tcp_port` 在 JSON 中可为整数，在命令行/环境变量中为十进制字符串。
检测/噪声：读取配置文件不产生网络或主机改动；`config.loaded` 只记合并后的日志级别、端口与长度计数，不打印配置全文、真实路径与任何凭据。

`stderr` 日志按 D02 第 4 节输出 JSON Lines（UTF-8 无 BOM，每行一个完整 JSON 对象，单条 ≤4 KiB）：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `c2-profile`）、`event`、`session_id`（空串）、`task_id`（空串）、`rc`（0–4）、`msg`（单行 ≤256 字符）；可选字段 `err`、`bytes`、`duration_ms`，不新增扩展字段。事件名：`config.missing`、`config.unknown_fields`、`config.loaded`、`profile.render`、`profile.verify`、`profile.warn`、`profile.emit`、`selftest.begin`、`selftest.ok`、`selftest.failed`、`fatal`。

一条虚构的成功流程日志示例（时间戳、字节数为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-23T08:00:00.100Z","level":"INFO","component":"c2-profile","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config resolved: log_level=INFO dns_domain=lab.test tcp_port=8443 pipe_chars=11 banner_chars=39"}
{"ts":"2026-12-23T08:00:00.105Z","level":"INFO","component":"c2-profile","event":"profile.render","session_id":"","task_id":"","rc":0,"msg":"transport profile skeleton rendered","bytes":3180}
{"ts":"2026-12-23T08:00:00.110Z","level":"INFO","component":"c2-profile","event":"profile.verify","session_id":"","task_id":"","rc":0,"msg":"structure checks passed: errors=0 warnings=0"}
{"ts":"2026-12-23T08:00:00.115Z","level":"INFO","component":"c2-profile","event":"profile.emit","session_id":"","task_id":"","rc":0,"msg":"profile written to stdout","bytes":3180}
```
条件：仅在已授权隔离靶场运行；`stderr` 由调用方重定向到仅当前用户可读写的受控文件，用完删除，不提交入库；每行可用 `jq -c .` 校验。
检测/噪声：日志为本脚本自产记录，不是系统遥测；`msg` 只含阶段、计数与结果，不含配置原文、真实域、载荷字节或凭据。

| 退出码 | 短码 | 触发场景（本卡脚本实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 内置自检通过；配置合并、骨架渲染与结构检查无错误；`--emit-profile` 成功输出 profile |
| 1 | `E_ARG` | 未知参数或缺值；显式 `--config`/`CSKF_CONFIG` 不存在；`log_level` 非枚举；`<DNS_DOMAIN>` 非 `.test` FQDN；`<DNS_RESOLVER>` 非回环/私网 IPv4 或端口越界；`<PIPENAME>` 缺 `#` 或含非法字符；`<TCP_PORT>` 越界；`<SSH_BANNER>` 含非法字符 |
| 2 | `E_INTERNAL` | 未预期内部异常（不联网，不产生 `E_NET`/`E_TIMEOUT`） |
| 3 | `E_JSON` / `E_VERIFY` | JSON 语法错误、BOM、非 UTF-8、重复键、空文件、顶层非对象、超 1 MiB（`E_JSON`）；字段类型不符、环境变量整数解析失败、模板替换失败、渲染结果花括号/分号/引号错误、块归属或键名检查失败、自检失败（`E_VERIFY`） |
| 4 | `E_PERM` | 配置文件读取被权限拒绝 |

构建：`python -m py_compile profile_transport_builder.py`（Python 3.11+，仅标准库；不提交 `.pyc` 与任何 profile 替换副本）。

校验：`python profile_transport_builder.py --selftest && jq -e . cskf.json >/dev/null && python profile_transport_builder.py --config cskf.json --emit-profile > "$work/cskf-transport.profile"`（在自有许可的 Cobalt Strike 4.x 目录再执行 `./c2lint "$work/cskf-transport.profile"`；`c2lint` 随许可副本提供，本机未运行；`$work` 为系统临时目录，结束后删除）。

## 代码单元

辅助脚本按职责分为 11 段，下方每段依次给出解析、代码块与 `条件：`/`检测/噪声：` 两行；各段按源码顺序拼合（去掉各块首行段标注注释）即得 `profile_transport_builder.py`。模板中的 `${dns_domain}`、`${dns_resolver_ip}`、`${pipename}`、`${pipename_stager}`、`${ssh_pipename}`、`${tcp_port}`、`${ssh_banner}` 分别对应卡头五个传输占位符及派生值，由 `render_profile` 替换；源码常量不写真实地址、令牌、凭据与密钥。

### 1. 文件头、常量与错误类型

本段给出脚本的用途与边界说明、标准库导入、D02 退出码常量、回环靶场默认占位符值、已知 JSON 字段与环境变量映射，以及把退出码与短码带到 `main` 统一记日志的 `CardError`。所有默认值仅作隔离靶场示例，运行期由四层配置覆盖。

```python
# profile_transport_builder.py 第 1/11 段：文件头、常量与错误类型
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Malleable C2 传输块骨架生成与静态检查（R-C2X-91 自带辅助脚本，不是 Cobalt Strike 官方 c2lint）。

用途：按 R-C2X-D02 四层配置读取占位符，生成只含 dns-beacon、http-config、SMB/TCP/SSH
      顶层选项与最小 http-get/http-post 事务的 Malleable C2 Profile 文本，
      并对生成结果做轻量词法、块归属、键名与取值范围检查。
边界：只读本地配置，不联网、不加载 Cobalt Strike、不执行 profile、不创建监听器或载荷；
      不能替代授权副本随附的 c2lint，也不判断运行时 DNS/SMB/TCP/SSH 行为。
输入：--config/CSKF_CONFIG（JSON）、CSKF_* 环境变量、命令行参数与内置靶场默认值。
输出：stderr 上 JSON Lines 日志（D02 第 4 节）；--emit-profile 时向 stdout 输出 profile 文本。
退出码（沿用 R-C2X-D02 第 5 节）：0 成功（E_OK）；1 参数或格式错误（E_ARG）；
      2 未预期内部错误（E_INTERNAL）；3 配置 JSON 或结构校验失败（E_JSON/E_VERIFY）；
      4 配置读取权限被拒（E_PERM）。
用法：python profile_transport_builder.py [--config <CONFIG_FILE>] [--log-level <LOG_LEVEL>]
      [--dns-domain <DNS_DOMAIN>] [--dns-resolver <DNS_RESOLVER>] [--pipename <PIPENAME>]
      [--tcp-port <TCP_PORT>] [--ssh-banner <SSH_BANNER>] [--emit-profile] [--selftest] [--help]
"""
from __future__ import annotations

import json
import os
import re
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from string import Template

# D02 第 5.1 节进程退出码：0 成功、1 参数、2 网络/内部、3 校验、4 权限。
EXIT_OK, EXIT_ARG, EXIT_INTERNAL, EXIT_VERIFY, EXIT_PERM = 0, 1, 2, 3, 4
COMPONENT = "c2-profile"  # 日志固定组件名，同一张卡内保持一致

# 以下默认值全部为单机回环/隔离靶场示例，不得作为对外部署值。
DEFAULT_CONFIG_FILE = "./cskf.json"
DEFAULT_LOG_LEVEL = "INFO"
DEFAULT_DNS_DOMAIN = "lab.test"                    # .test 保留域，不写真实域名
DEFAULT_DNS_RESOLVER = "127.0.0.1:53"              # 本地测试解析器
DEFAULT_PIPENAME = "cskf_lab_##"                   # ## 由 Beacon 替换为随机十六进制字符
DEFAULT_TCP_PORT = "8443"                          # 避开 TCP 默认 4444 与特权端口
DEFAULT_SSH_BANNER = "OpenSSH_8.9p1 LabTest (protocol 2.0)"  # 含虚构 LabTest 标记

MAX_CONFIG_BYTES = 1048576  # D02 第 2.4 节 JSON 配置上限 1 MiB
MAX_LOG_LINE_BYTES = 4096   # D02 第 4.1 节单条日志上限 4 KiB

# 本卡 JSON 层允许的字段；其余字段忽略并只记一次字段名 WARN，不打印字段值。
KNOWN_JSON_FIELDS = frozenset({
    "log_level", "dns_domain", "dns_resolver", "pipename", "tcp_port", "ssh_banner",
})
# D02 第 2 节四层合并中的环境变量名；config_path 是入口，不出现在 JSON 内。
ENV_KEYS = {
    "config_path": "CSKF_CONFIG",
    "log_level": "CSKF_LOG_LEVEL",
    "dns_domain": "CSKF_DNS_DOMAIN",
    "dns_resolver": "CSKF_DNS_RESOLVER",
    "pipename": "CSKF_PIPENAME",
    "tcp_port": "CSKF_TCP_PORT",
    "ssh_banner": "CSKF_SSH_BANNER",
}


class CardError(Exception):
    """受控错误：code 为 D02 退出码（0–4），short_code 为 E_* 短码，detail 写入 fatal 日志的 err 字段。"""

    def __init__(self, code: int, short_code: str, detail: str) -> None:
        super().__init__(detail)  # 保留可读描述供日志与调用方定位
        self.code = code
        self.short_code = short_code
        self.detail = detail
```
条件：见卡头前提；以 Python 3.11+ 标准库运行，无需安装第三方包，不读取 Cobalt Strike 安装目录。
检测/噪声：无独立行为，随主流程（配置读取、骨架渲染与校验）触发；本段只有导入与静态常量，不产生文件、网络或主机事件。

### 2. 配置结构、选项结构与取值正则

本段定义 `Options`（命令行收集）、`ProfileConfig`（合并与校验后的最终配置）与 `Issue`（结构检查问题），并集中声明域名、IPv4、管道名与横幅的取值正则。正则只表达字符集合与标签边界，长度、网段与端口范围在校验函数中另行判断。

```python
# profile_transport_builder.py 第 2/11 段：配置结构、选项结构与取值正则
@dataclass
class Options:
    """命令行解析结果；None 表示命令行未提供该字段，交由下层合并。"""
    config_path: str | None = None
    log_level: str | None = None
    dns_domain: str | None = None
    dns_resolver: str | None = None
    pipename: str | None = None
    tcp_port: str | None = None
    ssh_banner: str | None = None
    emit_profile: bool = False  # 向 stdout 输出替换后的完整 profile 文本
    selftest: bool = False      # 只读内置自检，不读配置文件
    help_requested: bool = False


@dataclass
class ProfileConfig:
    """四层合并与格式校验之后的最终配置；所有字符串可直接嵌入 profile 双引号值。"""
    log_level: str = DEFAULT_LOG_LEVEL
    dns_domain: str = DEFAULT_DNS_DOMAIN
    dns_resolver: str = DEFAULT_DNS_RESOLVER
    dns_idle: str = "127.0.0.1"  # 由 <DNS_RESOLVER> 的 IPv4 部分派生，仅作空闲 A 应答
    resolver_port: int = 53      # 由 <DNS_RESOLVER> 的端口部分派生，用于 dig 校验提示
    pipename: str = DEFAULT_PIPENAME
    pipename_stager: str = "cskf_lab_st##"   # 由 <PIPENAME> 派生，不与主管道重名
    ssh_pipename: str = "cskf_lab_ssh##"     # 由 <PIPENAME> 派生，不与主管道重名
    tcp_port: int = 8443
    ssh_banner: str = DEFAULT_SSH_BANNER


@dataclass
class Issue:
    """轻量结构检查报告的一条问题；level 取 ERROR（阻断）或 WARN（需对照官方文档/c2lint）。"""
    level: str
    line: int      # 源码行号，便于回查骨架模板
    message: str


# 小写 FQDN：每个标签以字母数字开头/结尾，中间可含连字符；至少两个标签。
RE_DOMAIN = re.compile(
    r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+$"
)
# IPv4 四段十进制；数值范围（0–255）与回环/私网约束在 validate_dns_resolver 中检查。
RE_IPV4 = re.compile(r"^(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})$")
# 命名管道允许字符集；不含反斜杠与双引号，避免拼进 profile 值时破坏语法或路径语义。
RE_PIPE = re.compile(r"^[A-Za-z0-9._#-]+$")
# SSH 横幅允许字符集：覆盖 OpenSSH 版本串常见字符，排除引号、分号、花括号与注释符。
RE_BANNER = re.compile(r"^[A-Za-z0-9 ._()+:/-]+$")
# 十进制无符号整数；用于解析端口与 dns_* 数值选项。
RE_UINT = re.compile(r"^[0-9]+$")
```
条件：见卡头前提；本段数据结构只承载靶场取值，不保存真实地址、凭据或密钥；`Issue` 同时服务校验与自检。
检测/噪声：无独立行为，随主流程（占位符校验与结构检查）触发；正则匹配不产生日志之外的可观测事件。

### 3. JSON Lines 日志与 UTC 时间戳

本段实现 D02 第 4 节固定字段的 JSON Lines 日志：`utc_now_ms` 生成带 `Z` 的 UTC 毫秒时间戳，`json_escape` 转义文本字段，`Logger.emit` 按级别阈值过滤并截断过长 `msg`，保证单行 ≤4 KiB 且不含换行。

```python
# profile_transport_builder.py 第 3/11 段：JSON Lines 日志与 UTC 时间戳
LOG_LEVELS = {"DEBUG": 0, "INFO": 1, "WARN": 2, "ERROR": 3}


def utc_now_ms() -> str:
    """返回 RFC 3339 UTC 毫秒时间戳（YYYY-MM-DDTHH:MM:SS.mmmZ）；输入为系统时钟，无失败分支。"""
    now = datetime.now(timezone.utc)
    return now.strftime("%Y-%m-%dT%H:%M:%S.") + f"{now.microsecond // 1000:03d}Z"


def json_escape(text: str) -> str:
    """按 RFC 8259 转义单行 JSON 字符串内容；输入含任意文本，返回不含外层引号的安全文本。"""
    out: list[str] = []
    # 逐字符处理：控制字符统一转 \u00XX，引号与反斜杠前置转义，其余 UTF-8 原样保留。
    for ch in text:
        if ch == '"' or ch == "\\":
            out.append("\\" + ch)
        elif ord(ch) < 0x20:
            out.append(f"\\u{ord(ch):04x}")
        else:
            out.append(ch)
    return "".join(out)


class Logger:
    """输出 D02 第 4 节 JSON Lines 到 stderr；按 log_level 过滤，不新增扩展字段。"""

    def __init__(self, level: str = DEFAULT_LOG_LEVEL) -> None:
        self.threshold = LOG_LEVELS.get(level, LOG_LEVELS[DEFAULT_LOG_LEVEL])

    def emit(self, level: str, event: str, rc: int, msg: str,
             err: str | None = None, bytes_: int | None = None,
             duration_ms: int | None = None) -> None:
        """写一条固定字段日志；输入级别/事件名/rc/消息与可选 err、bytes、duration_ms，无返回值。
        失败分支：低于阈值直接返回；msg 截断到 256 字符、整行超 4 KiB 时截断 msg；写 stderr 失败不影响退出码。
        """
        if LOG_LEVELS.get(level, LOG_LEVELS[DEFAULT_LOG_LEVEL]) < self.threshold:
            return  # 低于当前日志阈值的消息直接丢弃
        safe_msg = json_escape(msg[:256].replace("\n", " ").replace("\r", " "))
        parts = [
            f'"ts":"{utc_now_ms()}"',
            f'"level":"{level}"',
            f'"component":"{COMPONENT}"',
            f'"event":"{event}"',
            '"session_id":""',  # 本配置脚本无会话上下文，恒为空串
            '"task_id":""',     # 本配置脚本无任务上下文，恒为空串
            f'"rc":{rc}',
            f'"msg":"{safe_msg}"',
        ]
        # 可选字段仅在有值时追加；err 同样限长并转义，避免短码说明破坏单行 JSON。
        if err:
            parts.append(f'"err":"{json_escape(err[:256].replace(chr(10), " "))}"')
        if bytes_ is not None:
            parts.append(f'"bytes":{bytes_}')
        if duration_ms is not None:
            parts.append(f'"duration_ms":{duration_ms}')
        line = "{" + ",".join(parts) + "}"
        if len(line.encode("utf-8")) > MAX_LOG_LINE_BYTES:
            line = line.replace(safe_msg, safe_msg[:64])  # 极端长消息二次截断保证行数上限
        print(line, file=sys.stderr, flush=True)
```
条件：见卡头前提；日志只写到 `stderr`，由调用方重定向到仅当前用户可读写的受控文件；`level` 仅取 `DEBUG`/`INFO`/`WARN`/`ERROR`。
检测/噪声：日志为本脚本自产记录，不是系统遥测；固定字段中不含配置全文、真实域名或凭据，`session_id`/`task_id` 恒空串。

### 4. JSON 配置读取与错误映射

本段实现 `load_json_config`：按 D02 第 3.2 节区分显式配置缺失（`E_ARG`）、默认配置缺失（`WARN` 后跳过文件层）、权限拒绝（`E_PERM`）、其他读取失败（`E_INTERNAL`）与 JSON 非法（`E_JSON`）；同时拒绝 UTF-8 BOM、重复键、空文件与非对象顶层。

```python
# profile_transport_builder.py 第 4/11 段：JSON 配置读取与错误映射
def _no_duplicate_keys(pairs: list[tuple[str, object]]) -> dict:
    """json.loads 的 object_pairs_hook：遇到重复键抛 ValueError，由调用方归为 E_JSON。"""
    obj: dict = {}
    for key, val in pairs:
        if key in obj:
            raise ValueError(f"duplicate JSON key: {key}")  # RFC 8259 不定义重复键，统一拒绝
        obj[key] = val
    return obj


def load_json_config(path_text: str, explicit: bool, logger: Logger) -> dict:
    """读取并校验 JSON 配置文件；输入路径、是否显式指定与日志器，返回解码后的顶层对象。
    失败分支：显式路径不存在 E_ARG(1)；拒绝访问 E_PERM(4)；其他读取失败 E_INTERNAL(2)；
             超过 1 MiB、BOM、非 UTF-8、空文件、语法错误、重复键、顶层非对象 E_JSON(3)。
    """
    config_path = Path(path_text)
    try:
        raw = config_path.read_bytes()  # 先按字节读取，便于检查 1 MiB 上限与 BOM
    except PermissionError as exc:
        raise CardError(EXIT_PERM, "E_PERM", "config read denied") from exc
    except FileNotFoundError:
        if explicit:
            raise CardError(EXIT_ARG, "E_ARG", "explicit --config not found")
        logger.emit("WARN", "config.missing", 1, "default config missing; skipped")
        return {}
    except OSError as exc:
        raise CardError(EXIT_INTERNAL, "E_INTERNAL", "config open failed") from exc

    if len(raw) > MAX_CONFIG_BYTES:
        raise CardError(EXIT_VERIFY, "E_JSON", "config exceeds 1 MiB limit")  # D02 第 2.4 节
    if raw.startswith(b"\xef\xbb\xbf"):
        raise CardError(EXIT_VERIFY, "E_JSON", "UTF-8 BOM is not allowed")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise CardError(EXIT_VERIFY, "E_JSON", "config is not valid UTF-8") from exc
    if not text.strip():
        raise CardError(EXIT_VERIFY, "E_JSON", "config is empty")
    try:
        obj = json.loads(text, object_pairs_hook=_no_duplicate_keys)
    except (ValueError, json.JSONDecodeError) as exc:
        raise CardError(EXIT_VERIFY, "E_JSON", "config JSON syntax invalid") from exc
    if not isinstance(obj, dict):
        raise CardError(EXIT_VERIFY, "E_JSON", "config top-level must be an object")
    return obj
```
条件：见卡头前提；默认 `./cskf.json` 不存在时跳过文件层，显式 `--config` 或 `CSKF_CONFIG` 不存在按 `E_ARG` 退出；配置文件仅当前用户可读写，测试后删除。
检测/噪声：只读本地文件，不写盘、不联网；`config.missing` 只记缺失级别与阶段，不打印路径与文件内容。

### 5. 占位符取值校验：域名、解析器、管道名、端口与横幅

本段逐个校验五个传输占位符与 `<LOG_LEVEL>`：域名限定 `.test` 保留域，解析器限定回环/私网 IPv4 与端口范围，管道名要求含 `#` 随机后缀且不含路径前缀，TCP 端口避开特权端口与默认 4444，SSH 横幅排除会破坏 profile 引号与注释语法的字符。所有失败均按 `E_ARG` 退出 1。

```python
# profile_transport_builder.py 第 5/11 段：占位符取值校验
def validate_log_level(value: str) -> str:
    """校验日志级别枚举；输入字符串，返回原值，非法抛 E_ARG(1)。"""
    if value not in LOG_LEVELS:
        raise CardError(EXIT_ARG, "E_ARG", "log_level must be DEBUG/INFO/WARN/ERROR")
    return value


def validate_dns_domain(value: str) -> str:
    """校验 <DNS_DOMAIN>；输入小写 FQDN，返回原值，非 .test 测试域或格式非法抛 E_ARG(1)。"""
    if len(value) > 253 or "<" in value or ">" in value or ".." in value:
        raise CardError(EXIT_ARG, "E_ARG", "dns_domain length or characters invalid")
    if not RE_DOMAIN.match(value) or not value.endswith(".test"):
        raise CardError(EXIT_ARG, "E_ARG", "dns_domain must be a lowercase FQDN ending with .test")
    return value


def _is_private_or_loopback_ipv4(octets: tuple[int, int, int, int]) -> bool:
    """判断 IPv4 四元组是否属于回环或 RFC 1918 私网段；仅用于隔离靶场边界。"""
    a, b, _, _ = octets
    # 127.0.0.0/8 回环、10.0.0.0/8、172.16.0.0/12、192.168.0.0/16。
    return a == 127 or a == 10 or (a == 172 and 16 <= b <= 31) or (a == 192 and b == 168)


def validate_dns_resolver(value: str) -> tuple[str, int]:
    """校验 <DNS_RESOLVER>；输入 ip[:port]，返回 (IPv4 字符串, 端口)，非法抛 E_ARG(1)。"""
    host, _, port_text = value.partition(":")
    m = RE_IPV4.match(host)
    if not m:
        raise CardError(EXIT_ARG, "E_ARG", "dns_resolver requires an IPv4 address")
    octets = tuple(int(x) for x in m.groups())
    if any(x > 255 for x in octets) or not _is_private_or_loopback_ipv4(octets):
        raise CardError(EXIT_ARG, "E_ARG", "dns_resolver must be loopback or private IPv4")
    port = 53
    if ":" in value:
        # 显式端口必须为十进制 1–65535；省略端口时默认 53。
        if not RE_UINT.match(port_text):
            raise CardError(EXIT_ARG, "E_ARG", "dns_resolver port must be decimal")
        port = int(port_text)
        if not 1 <= port <= 65535:
            raise CardError(EXIT_ARG, "E_ARG", "dns_resolver port out of range")
    return host, port


def validate_pipename(value: str) -> str:
    """校验 <PIPENAME>；输入命名管道基名，返回原值，非法抛 E_ARG(1)。"""
    if not 1 <= len(value) <= 61 or "#" not in value or not RE_PIPE.match(value):
        raise CardError(EXIT_ARG, "E_ARG", "pipename must be 1-61 chars from [A-Za-z0-9._#-] with #")
    if value.startswith("\\") or r"\\.\pipe" in value:
        raise CardError(EXIT_ARG, "E_ARG", "pipename must be a bare name without pipe prefix")
    return value


def validate_tcp_port(value: int) -> int:
    """校验 <TCP_PORT>；输入十进制整数，返回原值，越界或默认 4444 抛 E_ARG(1)。"""
    if not isinstance(value, int) or isinstance(value, bool) or not 1024 <= value <= 65535:
        raise CardError(EXIT_ARG, "E_ARG", "tcp_port must be an integer in 1024-65535")
    if value == 4444:
        # 公开 profile 注释指出 4444 是 TCP beacon 默认端口，靶场也避开以免误命中通用规则。
        raise CardError(EXIT_ARG, "E_ARG", "tcp_port 4444 is the Beacon default; choose another port")
    return value


def validate_ssh_banner(value: str) -> str:
    """校验 <SSH_BANNER>；输入横幅字符串，返回原值，非法字符或超长抛 E_ARG(1)。"""
    if not 1 <= len(value) <= 128 or not RE_BANNER.match(value):
        raise CardError(EXIT_ARG, "E_ARG", "ssh_banner length or characters invalid")
    if "<" in value or ">" in value:
        raise CardError(EXIT_ARG, "E_ARG", "ssh_banner must not contain placeholder brackets")
    return value
```
条件：见卡头前提；域名只允许 `.test` 保留域，解析器只允许回环/私网 IPv4，端口只允许 1024–65535 且排除 4444；本段不修改任何文件或系统状态。
检测/噪声：无独立行为，随主流程（四层配置合并）触发；非法取值只记 `fatal` 日志并返回退出码 1，不产生网络或主机事件。

### 6. 四层配置合并、派生值与 profile 字符串转义

本段按 D02 优先级（命令行 > `CSKF_*` 环境变量 > JSON > 编译期默认常量）合并配置，校验字段类型与枚举，并由 `<DNS_RESOLVER>`、`<PIPENAME>` 派生 `dns_idle`、`pipename_stager` 与 `ssh_pipename`。`escape_profile_string` 在渲染前转义反斜杠与双引号，避免值破坏 profile 字符串语法。

```python
# profile_transport_builder.py 第 6/11 段：四层配置合并、派生值与 profile 字符串转义
def escape_profile_string(value: str) -> str:
    """把逻辑值转义为 Malleable C2 双引号字符串内容；输入不含未转义引号，无失败分支。"""
    return value.replace("\\", "\\\\").replace('"', '\\"')


def derive_stager_pipe(pipename: str) -> str:
    """由 <PIPENAME> 派生 stager 管道名：替换末尾 # 串为 st##，保持 61 字符上限。"""
    base = pipename.rstrip("#")
    # 预留 st## 四个字符，必要时截断基名，避免与 pipename 同名或超长。
    tail = "st##"
    return base[:61 - len(tail)] + tail


def derive_ssh_pipe(pipename: str) -> str:
    """由 <PIPENAME> 派生 SSH 管道名：替换末尾 # 串为 ssh##，保持 61 字符上限。"""
    base = pipename.rstrip("#")
    tail = "ssh##"
    return base[:61 - len(tail)] + tail


def resolve_config(opts: Options, logger: Logger) -> ProfileConfig:
    """按 D02 四层优先级合并并校验全部占位符；返回 ProfileConfig，失败按 D02 退出码抛 CardError。"""
    cli = {k: getattr(opts, k) for k in ENV_KEYS if getattr(opts, k) is not None}
    env = {k: os.environ.get(name, "") for k, name in ENV_KEYS.items()}
    env = {k: v for k, v in env.items() if v}  # 空环境变量视为未设置，不覆盖下层

    # 入口配置路径按 --config > CSKF_CONFIG > 编译期默认常量解析。
    config_path = cli.get("config_path", env.get("config_path", DEFAULT_CONFIG_FILE))
    explicit = "config_path" in cli or "config_path" in env
    json_obj = load_json_config(str(config_path), explicit, logger)
    unknown = sorted(key for key in json_obj if key not in KNOWN_JSON_FIELDS)
    if unknown:
        # 只记字段名，不打印字段值（可能含本地路径或其他敏感内容）。
        logger.emit("WARN", "config.unknown_fields", 0, "unknown JSON fields ignored: " + ",".join(unknown))

    def pick(name: str, default):
        """按 命令行 > 环境变量 > JSON > 默认值 返回 (逻辑值, 来源)，来源用于区分退出码。"""
        if name in cli:
            return cli[name], "cli"
        if name in env:
            return env[name], "env"
        if name in json_obj:
            return json_obj[name], "json"
        return default, "default"

    def require_str(name: str, value, source: str) -> str:
        """字符串类型检查：JSON 中给出数字/布尔/数组等按 E_VERIFY 退出。"""
        if not isinstance(value, str):
            raise CardError(EXIT_VERIFY, "E_VERIFY", f"{name} from {source} must be a string")
        return value

    raw, src = pick("log_level", DEFAULT_LOG_LEVEL)
    log_level = validate_log_level(require_str("log_level", raw, src))
    raw, src = pick("dns_domain", DEFAULT_DNS_DOMAIN)
    dns_domain = validate_dns_domain(require_str("dns_domain", raw, src))
    raw, src = pick("dns_resolver", DEFAULT_DNS_RESOLVER)
    dns_idle, resolver_port = validate_dns_resolver(require_str("dns_resolver", raw, src))
    raw, src = pick("pipename", DEFAULT_PIPENAME)
    pipename = validate_pipename(require_str("pipename", raw, src))
    raw, src = pick("tcp_port", DEFAULT_TCP_PORT)
    # tcp_port 在 JSON 中可为整数；在命令行/环境变量中为十进制字符串。
    if isinstance(raw, bool):
        raise CardError(EXIT_VERIFY, "E_VERIFY", f"tcp_port from {src} must be an integer")
    if isinstance(raw, str):
        if not RE_UINT.match(raw):
            raise CardError(EXIT_VERIFY if src == "json" else EXIT_ARG,
                            "E_VERIFY" if src == "json" else "E_ARG",
                            f"tcp_port from {src} must be decimal")
        port_value = int(raw)
    elif isinstance(raw, int):
        port_value = raw
    else:
        raise CardError(EXIT_VERIFY, "E_VERIFY", f"tcp_port from {src} must be an integer")
    tcp_port = validate_tcp_port(port_value)
    raw, src = pick("ssh_banner", DEFAULT_SSH_BANNER)
    ssh_banner = validate_ssh_banner(require_str("ssh_banner", raw, src))

    # 日志只记长度与格式计数，不打印配置原文、域或路径。
    logger.emit("INFO", "config.loaded", EXIT_OK,
                f"config resolved: log_level={log_level} dns_domain_chars={len(dns_domain)} "
                f"dns_idle_private=1 pipe_chars={len(pipename)} tcp_port={tcp_port} "
                f"banner_chars={len(ssh_banner)}")
    return ProfileConfig(
        log_level=log_level, dns_domain=dns_domain, dns_resolver=f"{dns_idle}:{resolver_port}",
        dns_idle=dns_idle, resolver_port=resolver_port, pipename=pipename,
        pipename_stager=derive_stager_pipe(pipename), ssh_pipename=derive_ssh_pipe(pipename),
        tcp_port=tcp_port, ssh_banner=ssh_banner,
    )
```
条件：见卡头前提；环境变量只在当前进程临时设置，不写入用户级或系统级；派生管道名长度上限 61 字符，不与主管道重名。
检测/噪声：无网络或写文件；`config.loaded` 只记长度、端口与布尔标记，不打印域名、横幅全文或任何凭据。

### 7. 骨架模板：顶层传输选项与 `dns-beacon` 块

本段给出原创最小骨架的前半部分：顶层全局 `set`（SMB/TCP/SSH 监听参数与节奏）与 `dns-beacon` 块。`dns-beacon` 中 `set dns_idle` 由 `<DNS_RESOLVER>` 的 IPv4 派生，`set dns_strategy` 与嵌套 `beacon { set dns_query ...; set dns_record_type ...; }` 以注释保留并标注“按官方文档核对”，避免默认渲染出当前版本可能不接受的键。

```python
# profile_transport_builder.py 第 7/11 段：骨架模板：顶层传输选项与 dns-beacon 块
# 原始模板使用 raw 字符串，保证 "\x80" 在渲染后仍是 profile 的字面转义序列而非 Python 字节。
GLOBAL_TRANSPORT_TEMPLATE = r"""# cskf-transport.profile
# R-C2X-91 原创最小传输块骨架（不是 Cobalt Strike 官方完整模板，也不复制商业 profile）。
# 语法与块归属核对自库内归档的 jquery-c2.4.9.profile、MalleableExplained.md 与公开文档。
# 仅用于隔离靶场与自有 .test 测试域；替换占位符后须用授权副本的 c2lint 校验。

set sample_name "CSKF Lab Transport Profile";
set sleeptime "60000";
set jitter "20";
set host_stage "false";

# TCP 监听（顶层选项，不是 tcp-beacon 块）：端口优先于动态端口，帧头划界字节流。
set tcp_port "${tcp_port}";
set tcp_frame_header "\x80";

# SMB 命名管道（顶层选项，不是 smb-beacon 块）：每个 # 由 Beacon 替换为随机十六进制字符。
# 公开 profile 提示 Beacon 不检查管道名冲突，靶场先核对现有管道再启用。
set pipename "${pipename}";
set pipename_stager "${pipename_stager}";
set smb_frame_header "\x80";

# SSH 伪 Beacon（顶层选项，不是 ssh-beacon 块）：横幅为虚构靶场值，管道由主管道名派生。
set ssh_banner "${ssh_banner}";
set ssh_pipename "${ssh_pipename}";
"""

DNS_BEACON_TEMPLATE = r"""# DNS Beacon 块：CS 4.3 起把 DNS 选项集中到 dns-beacon 内。
# dns_idle 取本地测试解析器的 IPv4（回环地址），作为无任务时的空闲 A 应答，不是公网地址。
dns-beacon {
    set dns_idle "${dns_idle}";
    set dns_max_txt "252";
    set dns_sleep "0";
    set dns_ttl "5";
    set maxdns "255";
    set dns_stager_prepend ".resources.";
    set dns_stager_subhost ".stage.";

    # 4.3 起的子域覆盖选项：区分心跳、下行记录类型与上行元数据/输出。
    set beacon       "a.bc.";
    set get_A        "b.1a.";
    set get_AAAA     "c.4a.";
    set get_TXT      "d.tx.";
    set put_metadata "e.md.";
    set put_output   "f.po.";
    set ns_response  "zero";

    # 按官方文档核对：下列键名与嵌套 beacon 块随 Cobalt Strike 4.x 版本变化。
    # 启用前先对照自有许可版本随附文档与 c2lint；若报未知键则保持注释，
    # 不要与上面的 get_A/get_AAAA/get_TXT/put_* 子域覆盖同时生效。
    # set dns_strategy "round-robin";   # 按官方文档核对
    # beacon {
    #     set dns_query "${dns_domain}"; # 按官方文档核对
    #     set dns_record_type "A";       # 按官方文档核对
    # }
}
"""


def render_global_and_dns(cfg: ProfileConfig) -> str:
    """渲染全局传输选项与 dns-beacon 块；输入最终配置，返回替换后的 profile 片段。
    失败分支：模板变量缺失或含非法 $ 形式时由 string.Template 抛 KeyError/ValueError，
    由调用方归为 E_VERIFY(3)；本函数不写文件、不联网。
    """
    values = {
        "tcp_port": str(cfg.tcp_port),
        "pipename": escape_profile_string(cfg.pipename),
        "pipename_stager": escape_profile_string(cfg.pipename_stager),
        "ssh_pipename": escape_profile_string(cfg.ssh_pipename),
        "ssh_banner": escape_profile_string(cfg.ssh_banner),
        "dns_idle": cfg.dns_idle,
        "dns_domain": cfg.dns_domain,
    }
    # substitute 在缺少占位符时直接抛异常，比 safe_substitute 更容易发现模板错误。
    return Template(GLOBAL_TRANSPORT_TEMPLATE).substitute(values) + "\n" + Template(DNS_BEACON_TEMPLATE).substitute(values)
```
条件：见卡头前提；`\x80` 是帧头字面转义，不改 Beacon 逻辑；注释中的 `dns_strategy` 与 `beacon { ... }` 默认不生效，启用前须“按官方文档核对”。
检测/噪声：无独立行为，随主流程（骨架渲染）触发；渲染文本中的 `set dns_ttl`、`set dns_max_txt`、`set tcp_frame_header` 与管道名就是后续网络/主机检测的字段来源。

### 8. 骨架模板：`http-config` 对照与最小 HTTP 事务

本段给出 `http-config` 块（含 `set headers`、`set trust_x_forwarded_for`、`set block_useragents` 与注释中的 `set header_order` 按官方文档核对项），以及仅用于让 `c2lint` 有完整 HTTP 事务可校验的最小 `http-get`/`http-post`；HTTP 事务详细字段见 R-C2X-13。`render_profile` 把三段拼接为完整可校验 profile。

```python
# profile_transport_builder.py 第 8/11 段：骨架模板：http-config 对照与最小 HTTP 事务
HTTP_CONFIG_TEMPLATE = r"""# http-config 对照：作用于 teamserver 的所有 HTTP 响应，与上面的非 HTTP 传输键并列。
# set headers 决定响应头集合与顺序；trust_x_forwarded_for 只在自有可信重定向器后设 true。
http-config {
    set headers "Date, Server, Content-Length, Content-Type, Connection";
    header "Server" "nginx";
    header "Connection" "keep-alive";
    set trust_x_forwarded_for "false";
    set block_useragents "curl*,lynx*,wget*";

    # 按官方文档核对：部分版本提供 allow_useragents 与 header_order；
    # 响应头顺序通常由 set headers 决定，启用前对照自有许可版本文档与 c2lint。
    # set allow_useragents "*Mozilla*";
    # set header_order "Date, Server, Content-Length, Content-Type, Connection";
}
"""

# 最小 HTTP 事务只保证 c2lint 可运行完整模拟；URI 与变换细节见 R-C2X-13（MalleableHTTP块.md）。
HTTP_TRANSACTIONS_TEMPLATE = r"""http-get {
    set uri "/api/v1/feed";
    client {
        header "Accept" "application/json";
        metadata {
            base64url;
            prepend "sid=";
            header "Cookie";
        }
    }
    server {
        header "Content-Type" "application/json; charset=utf-8";
        output {
            mask;
            base64url;
            prepend "{\"data\":\"";
            append "\"}";
            print;
        }
    }
}

http-post {
    set uri "/api/v1/feed/submit";
    client {
        header "Content-Type" "application/json; charset=utf-8";
        id {
            base64url;
            parameter "id";
        }
        output {
            mask;
            base64url;
            print;
        }
    }
    server {
        header "Content-Type" "application/json; charset=utf-8";
        output {
            base64url;
            print;
        }
    }
}
"""


def render_profile(cfg: ProfileConfig) -> str:
    """把全局/dns-beacon、http-config 与最小 HTTP 事务拼接为完整原创 profile 文本。
    输入为最终配置，返回 UTF-8 无 BOM 文本；失败分支同 render_global_and_dns（模板变量错误归 E_VERIFY）。
    """
    # 三段之间以空行分隔，保留 # 注释；脚本本身不写文件，由调用方重定向到临时目录。
    return "\n".join([
        render_global_and_dns(cfg).rstrip(),
        HTTP_CONFIG_TEMPLATE.strip(),
        HTTP_TRANSACTIONS_TEMPLATE.strip(),
    ]) + "\n"
```
条件：见卡头前提；`set trust_x_forwarded_for "false"` 保持关闭，只有自有可信重定向器后才按 R-C2X-13 改 `"true"` 并覆盖该头；`header_order` 与 `allow_useragents` 默认注释并标注“按官方文档核对”。
检测/噪声：无独立行为，随主流程（骨架渲染）触发；`set headers` 的顺序、`Server`/`Connection` 头以及最小事务的 URI/Cookie 外壳对应 [检测映射](../../C2流量与协议特征/检测映射.md) 第 2.2 节观测点。

### 9. 轻量词法与块结构解析

本段把 profile 文本切成行内记号并解析为嵌套 `Node` 树：`strip_comment` 去掉引号外的 `#` 注释，`tokenize` 校验双引号、转义和每句分号，`parse_profile` 用栈维护块层级并收集 `set` 键值对与语句。解析结果供下一段做块归属与键名检查，不执行 profile。

```python
# profile_transport_builder.py 第 9/11 段：轻量词法与块结构解析
@dataclass
class Token:
    """一个词法记号；kind 取 WORD/STR/{/}/;，line 为 1 起始行号。"""
    kind: str
    text: str
    line: int


@dataclass
class Node:
    """profile 的一个块（root 的 name 为空串）；sets 保存 set 键到 (值, 行号) 的映射。"""
    name: str
    line: int
    sets: dict[str, tuple[str, int]] = field(default_factory=dict)
    statements: list[tuple[str, list[str], int]] = field(default_factory=list)
    children: list[Node] = field(default_factory=list)


def strip_comment(line: str) -> str:
    """去掉双引号之外的 # 行尾注释；输入单行文本，返回参与词法分析的片段。"""
    in_string, escaped = False, False
    for idx, ch in enumerate(line):
        if escaped:
            escaped = False
        elif in_string and ch == "\\":
            escaped = True  # 引号内的 \# 等转义不属于注释起点
        elif ch == '"':
            in_string = not in_string
        elif ch == "#" and not in_string:
            return line[:idx]
    return line


def _decode_string(raw: str, line_no: int, issues: list[Issue]) -> str:
    """解码 profile 双引号字符串内容；输入不含外层引号，返回逻辑字符串，非法转义记 ERROR。"""
    out: list[str] = []
    i = 0
    simple = {"n": "\n", "r": "\r", "t": "\t", '"': '"', "\\": "\\"}
    while i < len(raw):
        ch = raw[i]
        if ch != "\\":
            out.append(ch)
            i += 1
            continue
        # 转义序列：\xHH、\uHHHH 或单字符简写；无法识别时报错并跳过反斜杠。
        if i + 1 >= len(raw):
            issues.append(Issue("ERROR", line_no, "trailing backslash in string"))
            break
        code = raw[i + 1]
        if code in ("x", "u"):
            width = 2 if code == "x" else 4
            hex_part = raw[i + 2:i + 2 + width]
            if len(hex_part) == width and re.match(rf"^[0-9a-fA-F]{{{width}}}$", hex_part):
                out.append(chr(int(hex_part, 16)))
                i += 2 + width
                continue
            issues.append(Issue("ERROR", line_no, f"invalid \\{code} escape"))
            i += 2
            continue
        if code in simple:
            out.append(simple[code])
            i += 2
        else:
            issues.append(Issue("ERROR", line_no, f"unsupported escape \\{code}"))
            i += 2
    return "".join(out)


def tokenize(text: str) -> tuple[list[Token], list[Issue]]:
    """把 profile 文本转为记号列表；输入 UTF-8 文本，返回 (tokens, issues)，不抛业务异常。"""
    tokens: list[Token] = []
    issues: list[Issue] = []
    for line_no, raw_line in enumerate(text.splitlines(), 1):
        line = strip_comment(raw_line).strip()
        if not line:
            continue  # 空行或纯注释行直接跳过
        i = 0
        while i < len(line):
            ch = line[i]
            if ch.isspace():
                i += 1
                continue
            if ch in "{};":
                # 花括号与分号是结构记号，直接单字符成 token。
                tokens.append(Token(ch, ch, line_no))
                i += 1
                continue
            if ch == "'":
                issues.append(Issue("ERROR", line_no, "single-quoted string is not allowed"))
                break
            if ch == '"':
                # 读取到下一个未转义双引号；未闭合时记 ERROR 并结束本行扫描。
                j, escaped = i + 1, False
                while j < len(line):
                    if escaped:
                        escaped = False
                    elif line[j] == "\\":
                        escaped = True
                    elif line[j] == '"':
                        break
                    j += 1
                if j >= len(line):
                    issues.append(Issue("ERROR", line_no, "unterminated string"))
                    break
                decoded = _decode_string(line[i + 1:j], line_no, issues)
                tokens.append(Token("STR", decoded, line_no))
                i = j + 1
                continue
            m = re.match(r"[A-Za-z_][A-Za-z0-9_.-]*", line[i:])
            if not m:
                issues.append(Issue("ERROR", line_no, f"unexpected character {ch!r}"))
                break
            tokens.append(Token("WORD", m.group(0), line_no))
            i += m.end()
        # 非空语句行必须以 ;、{ 或 } 结束；否则缺分号，交给 c2lint 也会失败。
        if tokens and tokens[-1].line == line_no and tokens[-1].kind not in (";", "{", "}"):
            issues.append(Issue("ERROR", line_no, "missing ';' at end of statement"))
    return tokens, issues
```
条件：见卡头前提；词法规则取自 Malleable C2 公开书写约束（双引号、分号、`\xHH`/`\uHHHH` 转义、`#` 注释），支持整个渲染后的 profile 文本。
检测/噪声：无独立行为，随主流程（结构检查）触发；解析只处理内存文本，不产生文件、网络或主机事件。

### 10. 块结构解析、块级校验与内置自检

本段包含 `parse_profile`（栈式建树）、`validate_profile`（块归属、键名、取值范围、占位符残留与“按官方文档核对”提示）和 `run_selftest`（只对内置靶场默认值渲染并校验，不读配置文件）。`validate_profile` 是本卡的核心静态检查：把 DNS 键误写到顶层、把 TCP/SMB/SSH 键误写进不存在的块、或启用未核对的 `dns_strategy`/`header_order` 都能给出明确提示。

```python
# profile_transport_builder.py 第 10/11 段：块结构解析、块级校验与内置自检
def parse_profile(tokens: list[Token]) -> tuple[Node, list[Issue]]:
    """把记号列表解析为嵌套块树；输入 tokenize 结果，返回 (root, issues)，不抛业务异常。"""
    issues: list[Issue] = []
    root = Node("", 0)
    stack = [root]
    pending: list[Token] = []

    def flush(line_no: int) -> None:
        """把分号前累积的记号登记到当前块的 sets 或 statements；重复 set 键记 ERROR。"""
        if not pending:
            return
        keyword, args = pending[0].text, pending[1:]
        if pending[0].kind != "WORD":
            issues.append(Issue("ERROR", line_no, "statement must start with a keyword"))
        elif keyword == "set":
            if len(args) != 2 or args[0].kind != "WORD":
                issues.append(Issue("ERROR", line_no, "set requires a key and a quoted value"))
            elif args[0].text in stack[-1].sets:
                issues.append(Issue("ERROR", line_no, f"duplicate set key: {args[0].text}"))
            else:
                stack[-1].sets[args[0].text] = (args[1].text, line_no)
        else:
            stack[-1].statements.append((keyword, [t.text for t in args], line_no))
        pending.clear()

    for tok in tokens:
        if tok.kind == "{":
            # 块名由左花括号前的单个关键字给出；关键字已在 pending 中。
            if len(pending) != 1 or pending[0].kind != "WORD":
                issues.append(Issue("ERROR", tok.line, "block must be preceded by a single name"))
                pending.clear()
                continue
            child = Node(pending[0].text, pending[0].line)
            stack[-1].children.append(child)
            stack.append(child)
            pending.clear()
        elif tok.kind == "}":
            flush(tok.line)  # 允许 } 前省略分号
            if len(stack) == 1:
                issues.append(Issue("ERROR", tok.line, "unmatched '}'"))
            else:
                stack.pop()
        elif tok.kind == ";":
            flush(tok.line)
        else:
            pending.append(tok)
    if pending:
        issues.append(Issue("ERROR", pending[-1].line, "missing ';' at end of profile"))
    if len(stack) > 1:
        issues.append(Issue("ERROR", stack[-1].line, f"unterminated block: {stack[-1].name}"))
    return root, issues


GLOBAL_SET_KEYS = frozenset({
    "sample_name", "sleeptime", "sleep", "jitter", "useragent", "data_jitter",
    "host_stage", "headers_remove", "tcp_port", "tcp_frame_header", "smb_frame_header",
    "pipename", "pipename_stager", "ssh_banner", "ssh_pipename",
})
DNS_SET_KEYS = frozenset({
    "dns_idle", "dns_max_txt", "dns_sleep", "dns_ttl", "maxdns",
    "dns_stager_prepend", "dns_stager_subhost", "beacon", "get_A", "get_AAAA",
    "get_TXT", "put_metadata", "put_output", "ns_response",
})
DNS_UNCERTAIN_KEYS = frozenset({"dns_strategy", "dns_query", "dns_record_type"})
HTTP_CONFIG_SET_KEYS = frozenset({"headers", "trust_x_forwarded_for", "block_useragents", "allow_useragents"})
HTTP_CONFIG_UNCERTAIN_KEYS = frozenset({"header_order"})


def _require_keys(node: Node, keys: frozenset[str], label: str, issues: list[Issue]) -> None:
    """检查块内是否缺少必需 set 键；输入块节点与键集合，无返回值。"""
    missing = sorted(key for key in keys if key not in node.sets)
    if missing:
        issues.append(Issue("ERROR", node.line, f"{label} missing required set: {', '.join(missing)}"))


def _check_int_value(entries: dict[str, tuple[str, int]], key: str, lo: int, hi: int,
                     label: str, issues: list[Issue]) -> None:
    """检查 set 键的整数取值区间；越界或非十进制记 ERROR。"""
    if key not in entries:
        return
    value, line_no = entries[key]
    if not RE_UINT.match(value) or not lo <= int(value) <= hi:
        issues.append(Issue("ERROR", line_no, f"{label}.{key} must be {lo}-{hi}"))


def validate_profile(text: str) -> list[Issue]:
    """对渲染后的 profile 做轻量结构、块归属与键名检查；输入文本，返回 Issue 列表。"""
    tokens, issues = tokenize(text)
    root, parsed_issues = parse_profile(tokens)
    issues.extend(parsed_issues)
    # 占位符残留检查：去掉注释后仍出现 <...> 说明四层配置未替换干净。
    for line_no, raw_line in enumerate(text.splitlines(), 1):
        if re.search(r"<[A-Z_]+>", strip_comment(raw_line)):
            issues.append(Issue("ERROR", line_no, "unreplaced placeholder remains in profile"))

    # 顶层 set 键归属：DNS 专属键在 CS 4.3 起移入 dns-beacon，顶层出现需提示版本差异。
    for key, (_, line_no) in root.sets.items():
        if key in DNS_SET_KEYS or key in DNS_UNCERTAIN_KEYS:
            issues.append(Issue("WARN", line_no, f"top-level {key} belongs to dns-beacon in CS 4.3+; 按官方文档核对"))
        elif key not in GLOBAL_SET_KEYS:
            issues.append(Issue("ERROR", line_no, f"unknown global set key: {key}"))
    _check_int_value(root.sets, "tcp_port", 1024, 65535, "global", issues)
    _require_keys(root, frozenset({"tcp_port", "tcp_frame_header", "pipename", "pipename_stager",
                                   "smb_frame_header", "ssh_banner", "ssh_pipename"}), "global", issues)

    blocks = {node.name: node for node in root.children}
    if len(blocks) != len(root.children):
        issues.append(Issue("ERROR", root.line, "duplicate top-level block name"))
    known_blocks = {"dns-beacon", "http-config", "http-get", "http-post"}
    for name, node in blocks.items():
        if name not in known_blocks:
            issues.append(Issue("ERROR", node.line, f"unknown top-level block: {name} (no tcp/smb/ssh-beacon block in CS 4.x)"))

    if "dns-beacon" in blocks:
        dns = blocks["dns-beacon"]
        _require_keys(dns, frozenset({"dns_idle", "dns_max_txt", "dns_sleep", "dns_ttl", "maxdns"}), "dns-beacon", issues)
        for key, (_, line_no) in dns.sets.items():
            if key in DNS_UNCERTAIN_KEYS:
                issues.append(Issue("WARN", line_no, f"dns-beacon.{key}: 按官方文档核对后再启用"))
            elif key not in DNS_SET_KEYS:
                issues.append(Issue("ERROR", line_no, f"unknown dns-beacon set key: {key}"))
        _check_int_value(dns.sets, "dns_max_txt", 1, 252, "dns-beacon", issues)
        _check_int_value(dns.sets, "dns_ttl", 1, 86400, "dns-beacon", issues)
        _check_int_value(dns.sets, "maxdns", 1, 255, "dns-beacon", issues)
        _check_int_value(dns.sets, "dns_sleep", 0, 60000, "dns-beacon", issues)
        # 嵌套 beacon 块属于清单行中“按官方文档核对”的写法，出现时仅告警不阻断。
        for child in dns.children:
            issues.append(Issue("WARN", child.line, f"dns-beacon nested block '{child.name}': 按官方文档核对"))

    if "http-config" in blocks:
        hc = blocks["http-config"]
        _require_keys(hc, frozenset({"headers", "trust_x_forwarded_for", "block_useragents"}), "http-config", issues)
        for key, (_, line_no) in hc.sets.items():
            if key in HTTP_CONFIG_UNCERTAIN_KEYS:
                issues.append(Issue("WARN", line_no, f"http-config.{key}: 按官方文档核对后再启用"))
            elif key not in HTTP_CONFIG_SET_KEYS:
                issues.append(Issue("ERROR", line_no, f"unknown http-config set key: {key}"))
        if "trust_x_forwarded_for" in hc.sets and hc.sets["trust_x_forwarded_for"][0] not in ("true", "false"):
            issues.append(Issue("ERROR", hc.sets["trust_x_forwarded_for"][1], "trust_x_forwarded_for must be true/false"))

    for tx in ("http-get", "http-post"):
        if tx in blocks:
            _require_keys(blocks[tx], frozenset({"uri"}), tx, issues)
    return issues


def run_selftest(logger: Logger) -> int:
    """只读内置自检：用默认靶场值渲染并校验骨架，不读配置文件、不写文件、不联网。
    返回 0 表示通过；结构校验失败记 selftest.failed 并按 E_VERIFY(3) 返回。
    """
    logger.emit("INFO", "selftest.begin", EXIT_OK, "built-in lab defaults self-test started")
    cfg = ProfileConfig()
    text = render_profile(cfg)
    issues = validate_profile(text)
    errors = [i for i in issues if i.level == "ERROR"]
    warns = [i for i in issues if i.level == "WARN"]
    if errors:
        logger.emit("ERROR", "selftest.failed", EXIT_VERIFY,
                    f"self-test failed: errors={len(errors)} warnings={len(warns)}",
                    err="E_VERIFY: " + errors[0].message)
        return EXIT_VERIFY
    logger.emit("INFO", "selftest.ok", EXIT_OK,
                f"self-test passed: errors=0 warnings={len(warns)}", bytes_=len(text.encode("utf-8")))
    return EXIT_OK
```
条件：见卡头前提；`validate_profile` 只做本卡骨架的轻量检查，`proxy` 之外的 `c2lint` 单元检查与编译后体积仍以许可版本为准；`--selftest` 不读 `cskf.json`。
检测/噪声：无独立行为，随主流程（结构检查与自检）触发；`WARN` 提示“按官方文档核对”的键名与块嵌套，不直接写系统日志或产生流量。

### 11. 命令行解析、主流程与 `main` 入口

本段实现 `parse_args`（无值开关与带值选项手工解析，未知参数按 `E_ARG` 退出 1）、`run`（配置合并 → 骨架渲染 → 结构检查 → 可选输出）与 `main`（把所有受控异常映射为 D02 退出码与 `fatal` 日志）。`--selftest` 不读配置文件；`--emit-profile` 只向标准输出写文本，不写磁盘。

```python
# profile_transport_builder.py 第 11/11 段：命令行解析、主流程与 main 入口
BOOL_FLAGS = {
    "--emit-profile": "emit_profile",  # 向 stdout 输出完整传输块 profile
    "--selftest": "selftest",          # 用内置靶场默认值做只读自检
    "--help": "help_requested",
}
VALUE_FLAGS = {
    "--config": "config_path",
    "--log-level": "log_level",
    "--dns-domain": "dns_domain",
    "--dns-resolver": "dns_resolver",
    "--pipename": "pipename",
    "--tcp-port": "tcp_port",
    "--ssh-banner": "ssh_banner",
}
HELP_TEXT = """用法：python profile_transport_builder.py [选项]
  --config <CONFIG_FILE>         JSON 配置文件（默认 ./cskf.json）
  --log-level <LOG_LEVEL>        DEBUG/INFO/WARN/ERROR（默认 INFO）
  --dns-domain <DNS_DOMAIN>      小写 .test FQDN（默认 lab.test）
  --dns-resolver <DNS_RESOLVER>  本地 IPv4[:端口]（默认 127.0.0.1:53）
  --pipename <PIPENAME>          命名管道基名，含 # 随机后缀（默认 cskf_lab_##）
  --tcp-port <TCP_PORT>          TCP 监听端口 1024-65535（默认 8443）
  --ssh-banner <SSH_BANNER>      SSH 横幅（默认 OpenSSH_8.9p1 LabTest (protocol 2.0)）
  --emit-profile                 向 stdout 输出替换后的 profile 文本
  --selftest                     只读自检（不读配置文件）
  --help                         显示本帮助
合并顺序：命令行 > CSKF_* 环境变量 > JSON > 内置靶场默认值。
校验后仍须在自有许可的 Cobalt Strike 4.x 目录执行 ./c2lint <profile>。
"""


def parse_args(argv: list[str]) -> Options:
    """解析 main 传入的参数列表；返回 Options，未知参数或缺值抛 E_ARG(1)。"""
    opts = Options()
    i = 1  # argv[0] 为脚本路径
    while i < len(argv):
        arg = argv[i]
        if arg in BOOL_FLAGS:
            setattr(opts, BOOL_FLAGS[arg], True)
            i += 1
            continue
        if arg in VALUE_FLAGS:
            # 带值选项必须紧跟一个不以 -- 开头的值，否则报缺值。
            if i + 1 >= len(argv) or argv[i + 1].startswith("--"):
                raise CardError(EXIT_ARG, "E_ARG", f"option {arg} requires a value")
            setattr(opts, VALUE_FLAGS[arg], argv[i + 1])
            i += 2
            continue
        raise CardError(EXIT_ARG, "E_ARG", f"unknown argument: {arg}")
    return opts


def run(argv: list[str], logger: Logger) -> int:
    """执行参数解析到骨架校验的完整流程；返回 D02 退出码 0–4，失败抛 CardError。"""
    opts = parse_args(argv)
    if opts.help_requested:
        print(HELP_TEXT, end="")  # 帮助信息直接到 stdout，不产生 profile 文本
        return EXIT_OK
    # --selftest 只读内置默认值，不依赖配置文件；若命令行给了日志级别则提前生效。
    if opts.selftest:
        if opts.log_level is not None:
            logger.threshold = LOG_LEVELS.get(opts.log_level, LOG_LEVELS[DEFAULT_LOG_LEVEL])
        return run_selftest(logger)

    cfg = resolve_config(opts, logger)
    # 配置文件中的 log_level 在四层合并完成后生效，影响后续校验事件的输出。
    logger.threshold = LOG_LEVELS.get(cfg.log_level, LOG_LEVELS[DEFAULT_LOG_LEVEL])
    text = render_profile(cfg)
    logger.emit("INFO", "profile.render", EXIT_OK, "transport profile skeleton rendered",
                bytes_=len(text.encode("utf-8")))
    issues = validate_profile(text)
    for issue in issues:
        if issue.level == "WARN":
            # 提示“按官方文档核对”的键与块归属，不阻断渲染。
            logger.emit("WARN", "profile.warn", EXIT_OK, f"line {issue.line}: {issue.message}")
    errors = [i for i in issues if i.level == "ERROR"]
    if errors:
        logger.emit("ERROR", "profile.verify", EXIT_VERIFY,
                    f"structure checks failed: errors={len(errors)} warnings={len(issues) - len(errors)}",
                    err="E_VERIFY: " + errors[0].message)
        return EXIT_VERIFY
    logger.emit("INFO", "profile.verify", EXIT_OK,
                f"structure checks passed: errors=0 warnings={len(issues)}")
    if opts.emit_profile:
        sys.stdout.write(text)
        logger.emit("INFO", "profile.emit", EXIT_OK, "profile written to stdout",
                    bytes_=len(text.encode("utf-8")))
    return EXIT_OK


def main(argv: list[str] | None = None) -> int:
    """程序入口：把受控与未预期异常统一映射为 D02 退出码与 fatal 日志，返回 0–4。"""
    logger = Logger()
    try:
        return run(sys.argv if argv is None else argv, logger)
    except CardError as exc:
        # 受控异常：rc 与退出码一致，err 仅含短码与单行截断描述。
        logger.emit("ERROR", "fatal", exc.code, "transport profile build failed",
                    err=f"{exc.short_code}: {exc.detail[:200]}")
        return exc.code
    except (KeyError, ValueError) as exc:
        # 模板替换或数值转换失败归校验错误，不产生真实地址或配置原文。
        logger.emit("ERROR", "fatal", EXIT_VERIFY, "template or value verification failed",
                    err="E_VERIFY: " + str(exc)[:200])
        return EXIT_VERIFY
    except Exception as exc:
        # 未预期内部异常只记类型名，避免把本地路径或配置值写入日志。
        logger.emit("ERROR", "fatal", EXIT_INTERNAL, "unexpected internal error",
                    err="E_INTERNAL: " + type(exc).__name__)
        return EXIT_INTERNAL


if __name__ == "__main__":
    sys.exit(main())
```
条件：见卡头前提；`--emit-profile` 只写标准输出，由调用方重定向到系统临时目录；`--selftest` 不读配置文件、不写盘、不联网。
检测/噪声：无独立行为，随主流程（配置读取、骨架渲染与检查）触发；`fatal` 日志按 D02 脱敏，只含短码与单行原因，不含配置原文、真实域名与凭据。

## 预期行为与失败分支

正常链路：替换占位符（或提供 `cskf.json`）→ `profile_transport_builder.py --selftest` 返回 0 → `--emit-profile` 输出完整原创传输骨架且 `profile.verify` 报 `errors=0` → 在自有许可的 Cobalt Strike 4.x 目录执行 `./c2lint "$work/cskf-transport.profile"`，检查全为 `[+]`、退出 0 → teamserver 加载 profile 后按 listener 类型分别形成 DNS 查询、SMB 命名管道、自定义 TCP 帧或 SSH 横幅；HTTP 事务仍走 `/api/v1/feed` 与 `/api/v1/feed/submit`。

| 情况 | 表现 | 处理 |
| --- | --- | --- |
| 语法错误：缺分号、花括号不配对、字符串未闭合、单引号 | 脚本报 `missing ';'`、`unterminated block`、`unterminated string`、`single-quoted string is not allowed`；`c2lint` 报编译失败与行号 | 按行号补齐；值一律双引号，转义 `\"`、`\\`、`\xHH`、`\uHHHH` |
| 把 `dns_idle`、`dns_max_txt` 等写到顶层，或创建 `tcp-beacon`/`smb-beacon`/`ssh-beacon` 块 | 脚本报 `top-level ... belongs to dns-beacon in CS 4.3+` 或 `unknown top-level block`；`c2lint` 可能报未知键 | 按库内归档 profile 的块归属改写：DNS 进 `dns-beacon`，TCP/SMB/SSH 为顶层 `set`；最终按许可版本文档核对 |
| 启用 `dns_strategy`、`beacon { set dns_query ...; set dns_record_type ...; }` 或 `header_order` | 脚本给 `WARN` 并标“按官方文档核对”；`c2lint` 可能报未知选项 | 对照自有许可版本随附文档与 `c2lint`；不接受时保持注释，回退到 `get_*`/`put_*` 子域覆盖与 `set headers` |
| 占位符未替换或仍含 `<...>` | 脚本报 `unreplaced placeholder remains in profile`；带 `<DNS_DOMAIN>` 的查询会发往字面量域名，teamserver 无法解码 | 用四层配置合并后重新 `--emit-profile`，不把带尖括号的文本交给 `c2lint` 或 teamserver |
| `<DNS_DOMAIN>` 不是 `.test` FQDN、含空格、大写或连续点 | 脚本按 `E_ARG` 退出 1，`fatal` 记 `E_ARG: dns_domain must be a lowercase FQDN ending with .test` | 换用自有 `.test` 测试域，如 `lab.test`；不写真实域名与公网 IP |
| `<DNS_RESOLVER>` 为公网 IP、IPv6 或端口越界 | 脚本按 `E_ARG` 退出 1，提示仅允许回环/私网 IPv4 | 使用 `127.0.0.1:53` 或隔离网段自建解析器；`dns_idle` 取该 IPv4 |
| `<PIPENAME>` 缺 `#`、含反斜杠或与已有管道同名 | 脚本按 `E_ARG` 退出 1；运行时若无 `#` 则多个会话无法区分，若与已存在管道冲突则 Beacon 不检查冲突直接失败 | 使用带 `##`/`###` 的独有基名；靶场先枚举现有管道再启动监听器 |
| `<TCP_PORT>` 为 4444、特权端口或超出 65535 | 脚本按 `E_ARG` 退出 1 | 选 1024–65535 内未被占用的端口，并与防火墙/监听器一致 |
| `<SSH_BANNER>` 含引号、分号、花括号、尖括号或超过 128 字符 | 脚本按 `E_ARG` 退出 1；若强行写入会破坏 profile 字符串或被当作注释 | 去掉非法字符，只用虚构靶场横幅；不冒充真实发行版指纹 |
| `dns_max_txt`、`maxdns`、`dns_ttl`、`dns_sleep` 越界 | 脚本报 `dns-beacon.<key> must be ...`；`c2lint` 或 teamserver 拒绝 | 保持骨架区间（1–252、1–255、1–86400、0–60000），与许可版本文档核对 |
| `trust_x_forwarded_for` 设为 `"true"` 但没有可信重定向器 | 客户端可伪造 `X-Forwarded-For` 影响日志与访问判断 | 仅在自有重定向器覆盖该头时设 `"true"`，否则保持 `"false"` |
| `set headers` 与真实站点响应头顺序不符，`block_useragents` 误拦自检客户端 | `c2lint` 预览与代理/重定向器实际收到的头不一致，正常核对请求被 404 | 对照 R-C2X-13 调整头集合与 UA 过滤；`c2lint` 只生成模拟事务，不替代真实代理核对 |
| 使用未授权副本或第三方二进制运行 `c2lint` | 违反许可，且无法保证与目标版本一致 | 只用自有许可副本；本卡不提供替代校验器 |

## 对应检测观测

以下为写卡时按公开文档、库内归档 profile 与检测资料整理的观测点，**未在隔离靶场抓包或采集主机事件**；具体字段与阈值需按 D15/D16 在靶场核对。

- **DNS 查询与应答（Zeek `dns.log`、Suricata `eve.json` 的 `dns` 字段、解析器日志、Sysmon 事件 ID 22 DnsQuery）**：查询名由 `<DNS_DOMAIN>` 与 `beacon`/`get_A`/`get_AAAA`/`get_TXT`/`put_metadata`/`put_output`/`dns_stager_prepend`/`dns_stager_subhost` 约定的固定短前缀加高熵编码子域组成，标签长度接近上限、qname 接近 255 字符；qtype 在 `A`/`AAAA`/`TXT` 间按用途切换（下行取任务、上行回传元数据/输出）；应答 TTL 等于 `dns_ttl`（骨架为 5 秒，短 TTL 导致反复回源），空闲 A 应答固定为 `dns_idle`（骨架为 `127.0.0.1`），TXT 应答长度受 `dns_max_txt`（252）约束；`dns_sleep` 非 0 时在每条查询间形成可测的最小间隔。查询名字符集、长度与 qtype 分布判据见 [检测映射](../../C2流量与协议特征/检测映射.md) 第 2.1 节与第 3.4 节；Sysmon 事件字段见 [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)。
- **SMB 命名管道（主机侧 Sysmon/ETW 管道事件、文件审计、SMB 会话日志）**：`\\.\pipe\<PIPENAME>` 与 `\\.\pipe\<PIPENAME_STAGER>` 中的 `##` 被替换为随机十六进制字符，形成「固定前缀 + 随机十六进制后缀」的管道名族；`smb_frame_header`（骨架 `0x80`）在管道字节流里反复作为帧首字节出现。误报条件：正常软件也使用随机化 Mojo/Chrome 类管道（公开 profile 常模仿 `mojo.5688.8052.*`），需结合创建进程的路径、父子关系与 SMB 连接方向判断；检测映射中已有 `mojo.5688.8052.*`、`msagent_*`、`status_*` 的命名管道方向（[检测映射](../../C2流量与协议特征/检测映射.md) 第 3.2 节）。
- **自定义 TCP 端口与帧头（Zeek `conn.log`、NetFlow、Suricata `eve.json`、主机 Sysmon 事件 ID 3 NetworkConnect）**：`tcp_port`（骨架 8443，避开默认 4444）上的周期连接；`tcp_frame_header`（骨架 `0x80`）在每个 TCP beacon 消息前重复出现，若抓包可见则表现为「同一字节反复作为帧界」的字节流。Zeek 默认不解析该自定义应用帧，此时只能用 `conn.log` 的 `duration`、`orig_bytes`/`resp_bytes`、`orig_pkts` 做周期与长度分布聚类（[检测映射](../../C2流量与协议特征/检测映射.md) 第 4 节盲区表）。
- **SSH 横幅与端口（Zeek `ssl.log`/`conn.log` 或 SSH 解析日志、Suricata SSH 字段、代理与跳板机审计）**：`ssh_banner` 决定客户端横幅字符串（骨架含 `LabTest` 虚构标记）；若横幅声称 Linux/OpenSSH，但握手版本、密钥交换、认证流程或会话数据在 `conn.log` 中不符合标准 SSH 客户端基线，或随后出现命名管道 `ssh_pipename` 与 P2P 连接，则构成跨层关联信号。SSH 应用数据加密，单靠横幅不足以定性。
- **`http-config` 对照观测（Zeek `http.log`、Suricata `eve.json` 的 `http` 字段、代理访问日志）**：`set headers` 与 `header` 决定所有 HTTP 响应的头集合、顺序和取值（骨架 `Server: nginx`、`Connection: keep-alive`）；`block_useragents` 使 `curl*`/`lynx*`/`wget*` 等探测请求得到 404 或诱饵页，形成「同一路径大多数请求返回 C2 响应、探测 UA 返回 404」的差异；`trust_x_forwarded_for` 为 `"true"` 时日志中的客户端地址来源变为 `X-Forwarded-For`，需与重定向器覆盖规则一起核对。头组合与最小事务的 `Cookie: sid=<base64url>`、`?id=<base64url>`、JSON 外壳见 [检测映射](../../C2流量与协议特征/检测映射.md) 第 2.2 节与 [MalleableHTTP块.md](MalleableHTTP块.md)。
- **配置文本与主机侧关联（文件扫描/YARA、Sysmon 事件 ID 1/3/7/11/22）**：靶机或操作端保存的 profile 文本会出现 `dns-beacon`、`set dns_idle`、`set tcp_frame_header`、`set pipename`、`set ssh_banner`、`http-config` 等字段共现；此类字面量也大量出现在文档与本库卡片中，必须限定扫描范围并用字段共现降误报（[检测映射](../../C2流量与协议特征/检测映射.md) 第 3.1 节）。主机侧 Sysmon 事件 ID 3 与 22 把周期 DNS/TCP 连接和发起进程关联，事件 ID 11 与 7 辅助定位落盘配置与加载模块；profile 不改变 Beacon 内存与执行逻辑，相关行为由 R-C2X-90 与终端检测覆盖。
- **跨层关联**：同一主机在相近周期内同时出现「大量高熵 `.test` 子域查询 + 短 TTL/TXT 应答 + 非浏览器进程发 UDP/53」，或「非标 TCP 端口周期连接 + 固定帧头 + 随机命名管道」，比单层字面量命中更有判别力；把 DNS 查询量、管道创建进程与 TCP/HTTP 回连时间对齐后再评估。
- **ATT&CK 回填（按官方块语义，写卡时回填库内映射条目）**：`T1071.004`（Application Layer Protocol: DNS，对应 `dns-beacon`；清单行标注“待核对”，MITRE 页面未单独抓取）、`T1071.001`（Application Layer Protocol: Web Protocols，对应 `http-config` 与最小 HTTP 事务，见 R-C2X-13）、`T1095`（Non-Application Layer Protocol，对应自定义 TCP 帧头监听，按官方语义核对）、`T1572`（Protocol Tunneling，对应 SMB/SSH P2P 传输，按官方语义核对）；横向移动若实际使用 SMB/SSH 服务，另按场景核对 `T1021.002`/`T1021.004`。库内专门的 ATT&CK 技术映射条目：写卡时回填。
- **库内衔接**：[C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md)（§2.1 DNS、§2.2 HTTP(S)/Malleable profile、§3.1 YARA、§3.2 Sigma、§3.3 Suricata、§3.4 Zeek、§4 盲区）、[机制与源码拆解](../../C2流量与协议特征/机制与源码拆解.md)（§3 Malleable C2 profile，含 §3.3 其他协议字段）、[Malleable-C2-jQuery-profile注释](../../C2流量与协议特征/拆解注释/Malleable-C2-jQuery-profile注释.md)（§164–255 行对照表）、[控制通道的审计、隔离、可停止性与检测关联](../../控制通道审计隔离与停止条件.md)。

## 清理与回滚

- 停止 teamserver 与监听器：在运行 teamserver 的终端按 Ctrl+C，或用 `taskkill`/`kill` 结束自建进程；确认管理端口与本次 `<TCP_PORT>`、DNS 53、SMB 445 及 SSH 监听端口不再被自建进程占用（`ss -ltnp`/`netstat -ano`），P2P 子 Beacon 不再回连。
- 删除测试 profile 与脚本产物：删除系统临时目录中的 `cskf-transport.profile`、按块拆出的 `dns-beacon.profile`/`smb-beacon.profile`/`tcp-beacon.profile`/`ssh-beacon.profile`/`http-config.profile`、`cskf.json`、`cskf.jsonl` 与 `__pycache__`；确认仓库与共享目录中没有填了靶场真实值的 profile。
- 清理 DNS 与管道状态：删除本地测试 DNS 解析器中 `<DNS_DOMAIN>` 的测试区与 `dns_idle` 回环记录，清缓存（`ipconfig /flushdns` 或本地解析器重载）；关闭自建 SMB 命名管道监听与 SSH P2P 会话，确认 `\\.\pipe\<PIPENAME>` 族不再存在；若临时放开防火墙端口，删除对应规则。
- 恢复 `http-config` 与重定向器：若曾把 `trust_x_forwarded_for` 设为 `"true"`，改回 `"false"` 并恢复重定向器对 `X-Forwarded-For` 的覆盖、UA 与路径过滤规则；删除 teamserver 运行目录本次生成的日志、证书/keystore、生成的 payload 与 `.cobaltstrike` 数据文件（按所用版本实际生成物核对）。
- 快照复核：用实验前快照恢复测试虚拟机，复核端口、DNS 区、命名管道、profile 副本与日志均已不存在；不提交编译产物、样本二进制、真实凭据与密钥。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)：代码卡卡头、代码单元、收尾四节与写入边界。
- [写作规范](../../../../../项目文档/写作规范.md)：写法与详尽注释要求。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：占位符、配置合并、日志字段、退出码与证据状态。
- [MalleableHTTP块.md](MalleableHTTP块.md)（R-C2X-13）：`http-get`/`http-post`、全局 `sleeptime`/`jitter` 与 `http-config` 的事务级对照。
- [Malleable注入与后渗透块.md](Malleable注入与后渗透块.md)（R-C2X-90）：`http-stager`、`stage`、`process-inject`、`post-ex` 的边界划分。
- [协议与帧格式约定](../协议与帧格式约定.md)（R-C2X-D03）、[自研 HTTP(S) C2 服务端 API 契约](../server/API契约.md)（R-C2X-D04）：自研 C2 信封与 API，与 Malleable C2 不兼容，仅作差异对照。
- [控制通道与远程任务代码卡 README](../README.md)：目录导航与 R-C2X-91 的用途、依赖说明。
- [C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md)、[机制与源码拆解](../../C2流量与协议特征/机制与源码拆解.md)、[Malleable-C2-jQuery-profile注释](../../C2流量与协议特征/拆解注释/Malleable-C2-jQuery-profile注释.md)、[控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)、[Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)。
- 库内归档的上游原文：[MalleableExplained.md](../../C2流量与协议特征/上游原文/malleable-c2-threatexpress/MalleableExplained.md)、[jquery-c2.4.9.profile](../../C2流量与协议特征/上游原文/malleable-c2-threatexpress/jquery-c2.4.9.profile)（threatexpress/malleable-c2，commit `a08f7b2c0e9ad70fc5bdbda5acac97b1152d54b8`，GPL-3.0；仅作语法、键名与行号对照，未复制其内容到本卡示例）；[Empire malleable profile.py](../../网络流量/控制通道与远程任务/开源C2框架架构/上游原文/Empire/empire/server/common/malleable/profile.py) 仅用于说明第三方解析器与 Cobalt Strike 块归属不同。
- [RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)：R-C2X-91 需求行、使用说明与完成标准。

### 公开文档与页面（取得日期 2026-12-22；库内规范 2026-12-23）

| 来源 | URL | 核对内容 |
| --- | --- | --- |
| Cobalt Strike：Malleable C2 | https://www.cobaltstrike.com/features/malleable-c2 | Malleable C2 用于设定回连节奏与流量外观；`c2lint` 随 Cobalt Strike 分发并做语法、检查与单元测试 |
| Cobalt-Strike/Malleable-C2-Profiles 仓库 | https://github.com/Cobalt-Strike/Malleable-C2-Profiles | 官方公开 profile 集合；推荐从修改现有 profile 入手 |
| 仓库 reference.profile | https://raw.githubusercontent.com/Cobalt-Strike/Malleable-C2-Profiles/master/normal/reference.profile | 顶层与块级语法、`http-config` 的 `headers`/`trust_x_forwarded_for`/`block_useragents`/`allow_useragents` 等 |
| Cobalt Strike：DNS Beacon / TCP Beacon 帮助页 | https://www.cobaltstrike.com/help-dns-beacon ；https://www.cobaltstrike.com/help-tcp-beacon | `dns-beacon` 与 TCP 监听选项的官方说明入口；本次部分手册页访问受限，`dns_strategy`、`dns_query`/`dns_record_type` 与 `header_order` 标“按官方文档核对”，以许可版本随附文档为准 |
| Cobalt Strike 博客：Broken Promises and Malleable C2 Profiles | https://www.cobaltstrike.com/?p=2772 | 代理或 CDN 改写头与 Cookie 会破坏变换链的还原 |
| BlueScreenofJeff：How to Write Malleable C2 Profiles for Cobalt Strike | https://bluescreenofjeff.com/2017-01-24-how-to-write-malleable-c2-profiles-for-cobalt-strike/ | `./c2lint <profile>` 用法、URI 唯一性与客户端体积约束 |
| MITRE ATT&CK：T1071.001 / T1071.004 | https://attack.mitre.org/techniques/T1071/001/ ；https://attack.mitre.org/techniques/T1071/004/ | Application Layer Protocol: Web Protocols 与 DNS；本次未单独抓取页面，按官方块语义回填 |
| MITRE ATT&CK：T1095 / T1572 | https://attack.mitre.org/techniques/T1095/ ；https://attack.mitre.org/techniques/T1572/ | Non-Application Layer Protocol 与 Protocol Tunneling；按官方块语义核对 |

Cobalt Strike 官方文档站点的部分手册页在本次核对时返回拒绝访问，未引用其正文；`c2lint` 的预览文字与退出行为以公开资料和库内归档为参照，**未在本机运行**。

### 许可

Cobalt Strike 及其 `c2lint`、官方与第三方示例 profile 归各自发布方所有，使用需有效许可；本卡不复制、不分发其二进制、`c2lint` 或完整商业 profile。库内归档的 threatexpress/malleable-c2 材料保留其 GPL-3.0 许可，本卡仅作语法与行号对照，未复制其配置内容。本卡的示例骨架、`profile_transport_builder.py` 与说明文字为项目原创内容，采用 MIT 许可，编写日期 2026-12-23。示例中的 `lab.test`、`127.0.0.1`、`cskf_lab_##`、`8443`、`OpenSSH_8.9p1 LabTest (protocol 2.0)` 均为虚构靶场值；文中不含真实 C2 地址、域名、令牌、凭据与密钥。

取得日期：2026-12-23。
