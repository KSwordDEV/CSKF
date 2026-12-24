# Sliver 与 Caldera 本地实验套件（R-C2X-D09）

本文是「Sliver/Caldera 本地框架实验」配方的装配文档，对应 [RED-C2X-HANDOFF.md](../../RED-C2X-HANDOFF.md) 的 `R-C2X-D09`。内容依据库内归档源码、上游文档和 2026-12-22 联网核对的官方页面整理；证据状态为**文档核对**，未在本机安装、启动 Sliver、Caldera，也未执行任何任务与载荷。

## 目标

- 按固定提交在隔离靶场或单机回环内部署 Sliver、Caldera 与 Stockpile，并完成监听、最小任务/能力验证、网络与主机观测、停止销毁的闭环。
- 列出两套框架与自研 [D03 信封](../../知识库/网络流量/控制通道与远程任务/代码卡/协议与帧格式约定.md)、[D04 服务端 API](../../知识库/网络流量/控制通道与远程任务/代码卡/server/API契约.md) 的不兼容点与适配边界，避免把框架字段当自研信封字段使用。
- 给出配合的代码卡、观测点表、停止与销毁检查表和联网核对记录。

## 边界与证据状态

- 仅用于已授权隔离靶场或单机回环；不执行真实攻击，不连接真实目标；不写真实地址、真实域名、真实令牌与密钥。文中的 `127.0.0.1`、`8888`、`8080`、`8443`、`lab.test`、`<...>` 均为靶场示例或占位符。
- 上游配置里的演示口令、API key 与 `encryption_key` 不是部署值；实验时改用本次临时生成的值，不提交、不入库、不写日志。
- 库内 `Sliver/`、`Caldera/`、`Stockpile/` 是选定文件的静态归档（389 个文件，见 [校验清单.sha256](../../知识库/网络流量/控制通道与远程任务/校验清单.sha256)），不是完整可运行树：Sliver 归档缺 `implant/`、`Makefile` 等；Caldera 归档缺 `server.py`、`plugins/`、`app/api` 等。实际部署需按固定提交从上游取得完整源码或发行包，再用校验清单核对已归档文件。
- 本文是文档核对与操作顺序说明，不是靶场实测记录；靶场执行后的原始输出按 [公共约定.md](公共约定.md)（D02）和 D17（[隔离靶场与证据规范.md](隔离靶场与证据规范.md)，已交付）留存，不写回本文件。

## 一、对比总览

| 项目 | Sliver | Caldera 与 Stockpile |
| --- | --- | --- |
| 固定提交/版本 | BishopFox/sliver `42770b9b4fd47f2ad988cbcab95b3d3b4eb2b819`（2026-12-20 取得时为上游 `HEAD`；官方 releases 页 2026-12-22 最新为 v1.7.9，归档提交不对应 release tag，部署按提交号固定） | Caldera `c6de8f6ae31e4913e7fe7903cf04e6923bb0296b`（2026-12-20 取得时为上游 `HEAD`；官方 releases 页最新为 5.3.0，归档提交在 5.3.0 之后，非 release tag）；Stockpile `996ec41cd1c5d1c7cc09e620fc55dabe5aefd9cc`（`VERSION.txt` 为 `2.9.0-70f4d5475f63faec164aeaf9f49d8ad7`，与 Caldera `.gitmodules` 中 `plugins/stockpile` 锁定值一致） |
| 语言/运行时与依赖 | Go 1.27.3+（源码构建，见官方 Compile from Source）；监听器与服务端为 Go，模块依赖含 `hashicorp/yamux`、`google.golang.org/protobuf`、`filippo.io/age` 等 | Python 3.11+（Caldera README；`requirements.txt` 固定 `aiohttp==3.14.4`、`websockets==15.0` 等）；动态编译 agent 可选 Go 1.24+；`--build` 需 NodeJS 16+ |
| 协议 | mTLS（TLS 1.3 + yamux）、WireGuard、HTTP(S)、DNS、TCP stager 等 | HTTP `/beacon`、DNS UDP 53、TCP/UDP/WebSocket/FTP/Gist/Slack/HTML 等接触点；HTTP 与 DNS 源码均未配置 TLS |
| 任务模型 | 会话（长连接交互）与 beacon（周期回连，`seconds`/`jitter`）；`generate` 将 C2 端点、会话密钥与签名材料写入植入体 | operation → adversary（`atomic_ordering`）→ planner → link → 心跳响应中的 `instructions`；agent 按 `sleep` 回连，结果放在同一请求的 `results` 数组 |
| 观测点 | 服务端 `audit.json`（注册事件 `warning`）、`sliver.json`、`sliver.log`、`sliver.db`；HTTP/DNS/mTLS 线缆特征；主机进程、文件、网络 | 应用文本日志（`contact_http`、`contact_dns` 等 logger）、`/beacon` 与 `/api/rest`/`/api/v2` 请求记录、`reports_dir`/`exfil_dir`、数据库中的 operation/link；agent 与 ability 子进程 |
| 清理方式 | `jobs -k` 停监听器，退出服务端，删除 `SLIVER_ROOT_DIR`（默认 `~/.sliver`）、`~/.sliver-client`、自签证书与生成物 | 停止服务端或 Docker 容器，删除 `conf/local.yml`、`data/`、临时报告与 `exfil_dir` 文件、插件 `__pycache__`、自定义 ability/adversary 与测试 agent |
| 许可 | GPL-3.0（[LICENSE](../../知识库/网络流量/控制通道与远程任务/Sliver/LICENSE)） | Caldera Apache-2.0（[LICENSE](../../知识库/网络流量/控制通道与远程任务/Caldera/LICENSE)、[NOTICE](../../知识库/网络流量/控制通道与远程任务/Caldera/NOTICE)）；Stockpile Apache-2.0（[LICENSE](../../知识库/网络流量/控制通道与远程任务/Stockpile/LICENSE)） |
| 库内入口 | [控制通道与远程任务](../../知识库/网络流量/控制通道与远程任务/README.md)、[Sliver/](../../知识库/网络流量/控制通道与远程任务/Sliver/README.md)、[来源说明](../../知识库/参考资料/来源说明/红队与对抗/控制通道与远程任务.md) | [Caldera/](../../知识库/网络流量/控制通道与远程任务/Caldera/README.md)、[Stockpile/](../../知识库/网络流量/控制通道与远程任务/Stockpile/README.md)、[来源说明](../../知识库/参考资料/来源说明/红队与对抗/控制通道与远程任务.md) |

版本核对说明：官方 releases 页显示 Sliver 最新为 v1.7.9（提交 `6cf3ad7`）、Caldera 最新为 5.3.0（提交 `b24f6e7`，2025-04-24）；两个归档提交分别是 `Update Reflektor to v0.0.10 (#2462)` 和 `fix(app_svc): resume only the operations restored at startup (#3465)`，均非 release tag。实验不以 `latest` 镜像或主分支替代固定提交；取到完整树后先执行 `sha256sum -c 知识库/网络流量/控制通道与远程任务/校验清单.sha256`，核对已归档的 389 个文件。

## 二、Sliver 本地实验

### 2.1 固定版本与库内对照入口

- 源码固定提交 `42770b9b4fd47f2ad988cbcab95b3d3b4eb2b819`，GPL-3.0。库内原文入口：[Sliver/README.md](../../知识库/网络流量/控制通道与远程任务/Sliver/README.md)、[上游原文说明](../../知识库/网络流量/控制通道与远程任务/Sliver源码架构/上游原文/README.md)。
- 中文拆解：[Sliver架构与C2配置拆解.md](../../知识库/网络流量/控制通道与远程任务/Sliver架构与C2配置拆解.md)、[Sliver源码架构/机制与源码拆解.md](../../知识库/网络流量/控制通道与远程任务/Sliver源码架构/机制与源码拆解.md)、[Sliver源码架构/检测映射.md](../../知识库/网络流量/控制通道与远程任务/Sliver源码架构/检测映射.md)、[控制通道审计隔离与停止条件.md](../../知识库/网络流量/控制通道与远程任务/控制通道审计隔离与停止条件.md)。
- 上游文档页：[Getting Started](../../知识库/网络流量/控制通道与远程任务/Sliver/docs/sliver-docs/pages/docs/md/Getting%20Started.md)、[HTTPS C2](../../知识库/网络流量/控制通道与远程任务/Sliver/docs/sliver-docs/pages/docs/md/HTTPS%20C2.md)、[DNS C2](../../知识库/网络流量/控制通道与远程任务/Sliver/docs/sliver-docs/pages/docs/md/DNS%20C2.md)、[mTLS C2](../../知识库/网络流量/控制通道与远程任务/Sliver/docs/sliver-docs/pages/docs/md/mTLS%20C2.md)、[Configuration Files](../../知识库/网络流量/控制通道与远程任务/Sliver/docs/sliver-docs/pages/docs/md/Configuration%20Files.md)、[Environment Variables](../../知识库/网络流量/控制通道与远程任务/Sliver/docs/sliver-docs/pages/docs/md/Environment%20Variables.md)、[Compile from Source](../../知识库/网络流量/控制通道与远程任务/Sliver/docs/sliver-docs/pages/docs/md/Compile%20from%20Source.md)、[Audit Log](../../知识库/网络流量/控制通道与远程任务/Sliver/docs/sliver-docs/pages/docs/md/Audit%20Log.md)。

### 2.2 部署与最小验证步骤

以下命令中的 `<SLIVER_ROOT_DIR>`、`<LAB_DIR>`、`<IMPLANT_ID>`、`<JOB_ID>` 为占位符。实验只在一台隔离主机或回环地址上做，不填写公网域名、真实邮箱与生产地址。

1. **准备隔离主机与快照。** 记录系统版本、Go 版本与网络策略，只允许靶场网段或回环；新建快照。源码构建需要 Go 1.27.3+、`make` 与 `git`；仅运行发行包时按官方发行页取得对应版本并记录 SHA-256，离线靶场先在联网准备机取好再拷入。
2. **构建或获取服务端并启动。** 按固定提交构建：
   ```bash
   git clone https://github.com/BishopFox/sliver.git
   cd sliver && git checkout 42770b9b4fd47f2ad988cbcab95b3d3b4eb2b819
   make    # 生成 sliver-server 与 sliver-client；需要 Go 1.27.3+
   export SLIVER_ROOT_DIR="<SLIVER_ROOT_DIR>"   # 例如 /tmp/cskf-sliver；默认 ~/.sliver
   ./sliver-server
   ```
   首次启动会在 `<SLIVER_ROOT_DIR>` 下生成配置（`configs/server.yaml`、`configs/http-c2.json`）、植入体 CA 与证书、SQLite 数据库（`sliver.db`）和日志目录（`logs/`）。实验结束后整个目录删除即可清除服务端状态与证书。
3. **创建监听器。** 在控制台按需启动，建议只绑定回环：
   ```text
   mtls --lhost 127.0.0.1 --lport 8888
   http --lhost 127.0.0.1 --lport 8080
   https --lhost 127.0.0.1 --lport 8443 --domain lab.test
   dns --domains 1.lab.test.
   jobs
   ```
   `mtls`、`http`、`https` 的端口与主机参数以 `--help` 为准；`https` 未指定 `--cert`/`--key` 时使用随机自签证书；`dns` 默认使用 UDP 53，需要管理员/root 或本地隔离解析器，靶场可先只做 mTLS/HTTP 监听。`jobs` 列出监听器与端口。
4. **配置 profile 并生成测试植入体（仅回环/隔离靶场）。** HTTP C2 默认 profile 位于 `<SLIVER_ROOT_DIR>/configs/http-c2.json`，默认值（扩展名 `js`/空/`php`、`NonceQueryLength: 1`、`NonceMode: UrlParam`、随机路径段数 2–4、`Cache-Control: no-store, no-cache, must-revalidate`）来自 `server/configs/http-c2.go`，文档与代码字段命名不一致处按源码核对；改动 profile 应在生成植入体之前完成，`c2profiles` 命令用于导出/导入。生成示例：
   ```text
   generate --mtls 127.0.0.1:8888 --os windows --arch amd64 --save <LAB_DIR>/implants
   generate beacon --http 127.0.0.1:8080 --os linux --arch amd64 --seconds 60 --jitter 20 --save <LAB_DIR>/implants
   ```
   生成的植入体只复制到同一隔离主机/靶场虚拟机运行；`httpclient` 对 `--http` 端点按 HTTPS→HTTP 尝试，并会探测系统代理。实验记录植入体名称与哈希，结束一并删除，不提交二进制。
5. **自签证书（HTTPS 监听与校验用）。** Sliver 首次启动生成的植入体 CA 与客户端证书保存在 `<SLIVER_ROOT_DIR>` 内，mTLS 监听自动使用；需要固定 HTTPS 证书时用 openssl 生成自签证书并重启监听：
   ```bash
   mkdir -p <LAB_DIR>/certs
   openssl req -x509 -newkey rsa:2048 -nodes -days 7 -subj "/CN=lab.test" \
     -addext "subjectAltName=DNS:lab.test,IP:127.0.0.1" \
     -keyout <LAB_DIR>/certs/lab.key -out <LAB_DIR>/certs/lab.crt
   ```
   然后在控制台用 `https --lhost 127.0.0.1 --lport 8443 --domain lab.test --cert <LAB_DIR>/certs/lab.crt --key <LAB_DIR>/certs/lab.key` 替换监听；证书 SAN 必须包含植入体访问的主机名。不使用 `--lets-encrypt`（需要公网与公共域名）。私钥不写入源码、文档、配置库或日志，实验结束删除 `<LAB_DIR>/certs` 与 `<SLIVER_ROOT_DIR>`。
6. **最小任务验证（非破坏）。** 植入体在隔离主机启动后，在控制台执行：
   ```text
   beacons
   sessions
   use <IMPLANT_ID>
   info
   whoami
   pwd
   ls
   tasks
   ```
   beacon 模式的任务在下次回连时执行，`interactive` 可把 beacon 切换为会话；`whoami`、`pwd`、`ls`、`info` 均为只读操作，不执行持久化、凭据访问、横向或下载外部文件。核对 `tasks` 状态与返回输出即可。
7. **观察网络与主机事件。** 按第四节逐项核对：服务端 `logs/audit.json` 中的注册事件（`level` 为 `warning`，含 `Register.ActiveC2`、`Pid`、`Filename` 等）、`sliver.json`/`sliver.log`、`sliver.db` 任务行；代理或 Zeek 中的随机路径/`_=` 数字参数/编码形态；DNS 日志中的长子域；主机 Sysmon 的进程、网络、DNS 与文件事件。
8. **停止并销毁。** 在控制台用 `jobs -k <JOB_ID>` 停止监听器，结束测试植入体进程与会话，然后退出服务端；若用一键脚本安装了 `sliver` 服务，另行 `systemctl stop sliver`（本配方建议直接运行 `./sliver-server` 以便清理）。删除 `<LAB_DIR>/implants`、`<LAB_DIR>/certs`、`<SLIVER_ROOT_DIR>`（包含 CA、证书、配置、数据库与日志）以及 `~/.sliver-client`（若用过客户端）；按第五节核对端口、进程与快照。

### 2.3 配合的代码卡与文档

| 编号 | 卡名与路径 | 状态 | 在本配方中的用途 |
| --- | --- | --- | --- |
| R-C2X-03 | [Sliver HTTP C2 会话与信封编解码](../../知识库/网络流量/控制通道与远程任务/代码卡/sliver/HTTP会话与信封.md) | 已交付 | HTTP 监听会话识别、nonce 与编码器、请求体解码解密、protobuf 信封与响应写入的源码对照；其自检单元只做本机回环离线校验 |
| R-C2X-04 | [Sliver DNS C2 标签编码与分片](../../知识库/网络流量/控制通道与远程任务/代码卡/sliver/DNS标签编码与分片.md) | 已交付 | DNSMessage 字段、Base32 标签切分、A/AAAA/TXT 应答、Start/Stop 偏移重组与 TTL 影响 |
| R-C2X-75 | [mTLS会话与证书.md](../../知识库/网络流量/控制通道与远程任务/代码卡/sliver/mTLS会话与证书.md) | 已交付 | mTLS 监听、TLS 1.3 双向证书、`MUX/1` 前缀、yamux 与 74 字节签名信封 |
| R-C2X-76 | [WireGuard通道.md](../../知识库/网络流量/控制通道与远程任务/代码卡/sliver/WireGuard通道.md) | 已交付 | WireGuard 监听、NetTUN 与隧道内信封收发 |
| R-C2X-77 | [TCP分阶段载荷投递.md](../../知识库/网络流量/控制通道与远程任务/代码卡/sliver/TCP分阶段载荷投递.md) | 已交付 | TCP stager 接入后写出 stage2 并关闭的流程与失败分支 |
| R-C2X-78 | [C2Profile配置块.md](../../知识库/网络流量/控制通道与远程任务/代码卡/sliver/C2Profile配置块.md) | 已交付 | `http-c2.json`、`server.yaml`、`c2profiles` 与 `generate` 选项；决定本配方第 4 步的 profile 取值 |
| R-C2X-79 | [流量编码器与压缩.md](../../知识库/网络流量/控制通道与远程任务/代码卡/sliver/流量编码器与压缩.md) | 已交付 | 编码器编号、nonce 取模、gzip/base64 等形态变化 |
| R-C2X-80 | [Protobuf信封与会话帧.md](../../知识库/网络流量/控制通道与远程任务/代码卡/sliver/Protobuf信封与会话帧.md) | 已交付 | `Envelope`、`Register`/`Beacon`/`DNSMessage` 字段与消息类型 |
| R-C2X-97 | [SNI分流与TLS透传.md](../../知识库/网络流量/控制通道与远程任务/代码卡/重定向器/SNI分流与TLS透传.md) | 已交付 | 可选的 nginx `stream` SNI 分流前置；只预读 SNI、不终止 TLS，适合给 Sliver HTTPS/mTLS 监听做本地入口对照 |
| R-C2X-D05 | [源码对照与部署.md](../../知识库/网络流量/控制通道与远程任务/代码卡/sliver/源码对照与部署.md) | 已交付 | 固定提交的源码入口与本地部署说明；落盘后作为本节的部署依据 |

### 2.4 与自研 D03/D04 的不兼容点及适配方式

[D03](../../知识库/网络流量/控制通道与远程任务/代码卡/协议与帧格式约定.md) 使用紧凑 UTF-8 JSON 信封（`v/type/sid/tid/seq/total/enc/ts/data`，`result`/`error` 带 `rc`/`err`）与 4 字节大端长度前缀；[D04](../../知识库/网络流量/控制通道与远程任务/代码卡/server/API契约.md) 使用 `/register`、`/poll`、`/result` 与 `Authorization: Bearer <AUTH_TOKEN>`。**Sliver 固定提交与 D03/D04 不兼容**，具体差异如下：

| 层面 | Sliver 固定提交的实际形态 | D03/D04 约定 | 适配要求 |
| --- | --- | --- | --- |
| 信封 | protobuf `sliverpb.Envelope{ID int64, Type uint32, Data bytes, UnknownMessageType bool}`（`Sliver/protobuf/sliverpb/sliver.proto`） | JSON 对象字段 `v/type/sid/tid/seq/total/enc/ts/data/rc/err` | 不把 protobuf 字段名、字段号或 `Type` 枚举当 D03 字段；如要承载 D03 信封，把 D03 JSON 字节原样放入 `Envelope.Data` 并另行分配自定义 `Type` |
| mTLS 帧 | TLS 1.3 双向证书；`MUX/1` yamux 前言；单流为 74 字节原始 minisign 签名 + `uint32` 小端长度 + protobuf 负载（`server/c2/mtls.go`） | 4 字节大端长度 + JSON 信封；无签名头 | 保留 74 字节签名、小端长度、`MUX/1` 与 yamux 分层；D03 的 `seq/total` 不得占用外层长度字段 |
| HTTP 鉴权与会话 | 首次 POST 做 Age 密钥交换；会话 ID 为 32 位小写十六进制 Cookie 值（Cookie 名取自 profile）；后续请求体先会话密钥加密（ChaCha20Poly1305）再随机编码器编码并 gzip 压缩；无 D04 令牌头 | 16 位十六进制 `sid`、令牌头、`enc` 字段、`Content-Type: application/json` | 需单独维护 `sid ↔ 32 位会话 ID` 映射；保留 Cookie、`_` 查询参数中的 nonce 与编码器选择；不能把加密体当 D03 JSON 直接解析 |
| HTTP 分帧与上限 | 响应按 Go `net/http` 的 `Content-Length` 或 `chunked` 分帧；匿名读取上限 8 MiB、已认证 2 GiB（`http.go`） | 单帧上限 `<MAX_FRAME>`（最大 4 MiB）与 4 字节长度前缀 | D03 的 4 MiB 与分片规则只能在 `Envelope.Data` 内部或适配层执行；不要把 HTTP chunk 边界当 D03 分片边界 |
| DNS | `dnspb.DNSMessage{Type, ID, Start, Stop, Size, Data}`；24 位 DNS 会话 ID + 8 位消息 ID；Base32 标签（按 63 字符切分，文档称可回退 Base58）；A 记录回填 4 字节小端 CRC32，AAAA 用固定 16 字节分片并以 TTL 携带片序，TXT 用自定义 Base64、每串 ≤254 字节 | Base32（RFC 4648 §6）小写、`seq/total` 分片、`(sid,tid)` 重组与 120 秒超时、TXT 承载信封 | 偏移 `Start/Stop` 与 `seq` 需换算，不得用 8 位消息 ID 代替 `tid`；`util/encoders` 字母表未归档，是否与 RFC 4648 一致标为**待核实**，适配前须核对实际源码 |
| 日志与错误码 | Sliver 自有日志格式与退出行为，不使用 D02 JSON Lines 与 `E_*` 短码 | D02 日志字段与退出码 0–4 | D02 约定只作用于自研辅助单元与适配层；不把 Sliver 日志当 D02 日志 |

适配方式（仅作设计约束，不宣称在线兼容）：若要把自研 D03 信封接入 Sliver 风格承载，需要**另写适配层**（Sliver 扩展/处理器或独立 sidecar），并保留两组字段：

- 必须保留的 D03 字段：`v`、`type`、`sid`、`tid`、`seq`、`total`、`enc`、`ts`、`data`，以及 `result`/`error` 的 `rc`、`err`；这些字段只存在于 D03 JSON 内，序列化为 UTF-8 字节后放入 Sliver 负载（HTTP/mTLS 为 `Envelope.Data`，DNS 为 `DNSMessage.Data`）。
- 必须保留的 Sliver 字段：HTTP 的 Cookie、nonce 查询参数与编码器编号、Age 会话密钥与加密顺序；mTLS 的 74 字节签名、小端长度、`MUX/1`、yamux 流；DNS 的 `ID`、`Start`、`Stop`、`Size`、记录类型与 TTL 编码；`Envelope.ID` 与 `Envelope.Type` 继续由 Sliver 路由使用。
- 调整点：在适配层维护 `sid ↔ Sliver 会话/消息 ID`、`tid ↔ Envelope.ID` 映射表（D03 的 `sid`/`tid` 仍是 16 位小写十六进制）；D03 的 120 秒重组超时、幂等去重与 `<MAX_FRAME>` 校验由适配层自行实现；`type` 映射到自定义 `Envelope.Type` 时不得与 Sliver 既有消息类型冲突；日志与错误码按 D02 输出，但不得在负载中增删 D03 必填字段。

## 三、Caldera 与 Stockpile 本地实验

### 3.1 固定版本与库内对照入口

- Caldera 固定提交 `c6de8f6ae31e4913e7fe7903cf04e6923bb0296b`，Apache-2.0；Stockpile 固定提交 `996ec41cd1c5d1c7cc09e620fc55dabe5aefd9cc`，Apache-2.0。Caldera `.gitmodules` 还锁定 `plugins/sandcat` 为 `ec3e2db425eb6333b9e1fa4fd03e9b94ef05c082`（库内未收录其内容）。
- 库内入口：[Caldera/README.md](../../知识库/网络流量/控制通道与远程任务/Caldera/README.md)、[Caldera/requirements.txt](../../知识库/网络流量/控制通道与远程任务/Caldera/requirements.txt)、[Caldera/docker-compose.yml](../../知识库/网络流量/控制通道与远程任务/Caldera/docker-compose.yml)、[Caldera/conf/agents.yml](../../知识库/网络流量/控制通道与远程任务/Caldera/conf/agents.yml)、[Caldera/conf/default.yml](../../知识库/网络流量/控制通道与远程任务/Caldera/conf/default.yml)、[Stockpile/README.md](../../知识库/网络流量/控制通道与远程任务/Stockpile/README.md)、[Stockpile/VERSION.txt](../../知识库/网络流量/控制通道与远程任务/Stockpile/VERSION.txt)。
- 中文拆解：[Caldera能力链与adversary配置注释.md](../../知识库/网络流量/控制通道与远程任务/Caldera能力链与adversary配置注释.md)、[控制通道审计隔离与停止条件.md](../../知识库/网络流量/控制通道与远程任务/控制通道审计隔离与停止条件.md)、[开源C2框架架构/检测映射.md](../../知识库/网络流量/控制通道与远程任务/开源C2框架架构/检测映射.md)。源码入口：[contact_http.py](../../知识库/网络流量/控制通道与远程任务/Caldera/app/contacts/contact_http.py)、[contact_dns.py](../../知识库/网络流量/控制通道与远程任务/Caldera/app/contacts/contact_dns.py)、[contact_svc.py](../../知识库/网络流量/控制通道与远程任务/Caldera/app/service/contact_svc.py)、[c_agent.py](../../知识库/网络流量/控制通道与远程任务/Caldera/app/objects/c_agent.py)、[c_ability.py](../../知识库/网络流量/控制通道与远程任务/Caldera/app/objects/c_ability.py)、[c_adversary.py](../../知识库/网络流量/控制通道与远程任务/Caldera/app/objects/c_adversary.py)。

### 3.2 部署与最小验证步骤

以下命令中的 `<CALDERA_DIR>`、`<ABILITY_ID>`、`<ADVERSARY_ID>`、`<AGENT_PAW>` 为占位符；示例值只用于本机回环。

1. **准备隔离主机与快照。** 上游文档面向 Linux/macOS，Python 3.11+（README），建议 8 GB 内存、2 核以上；记录版本与网络策略并建快照。Windows 需自行确认依赖兼容性，不在本文保证范围。
2. **取得固定提交的完整树并核对。** 库内归档不含 `server.py`、`plugins/`、`app/api`，需从上游取得完整仓库并递归拉取插件，或取得同版本发行归档后按 `plugin-revisions.txt` 检出插件：
   ```bash
   git clone https://github.com/apache/caldera.git --recursive <CALDERA_DIR>
   cd <CALDERA_DIR>
   git checkout c6de8f6ae31e4913e7fe7903cf04e6923bb0296b
   git submodule update --init --recursive
   # 核对归档文件（在库内目录执行）
   sha256sum -c <库内路径>/校验清单.sha256
   ```
   核对 `plugins/stockpile` 处于 `996ec41cd1c5d1c7cc09e620fc55dabe5aefd9cc`；不使用 `latest` 镜像。若插件提交与记录不一致，停止部署并在交接记录中登记缺口。
3. **安装依赖。** 在虚拟环境中安装；默认启用的 `debrief` 插件还需要其自身依赖；离线环境用 `pip download` 准备同平台 wheel：
   ```bash
   cd <CALDERA_DIR>
   python3 -m venv .calderavenv && . .calderavenv/bin/activate
   pip install -r requirements.txt
   pip install -r plugins/debrief/requirements.txt   # 启用 debrief 时
   ```
   只有使用 `--build` 构建 VueJS 界面时才需要 NodeJS 16+。
4. **配置 `conf/agents.yml` 与管理面。** `conf/agents.yml` 默认 `sleep_min: 30`、`sleep_max: 60`、`untrusted_timer: 90`、`watchdog: 0`，`bootstrap_abilities` 与 `deployments` 引用的 ability ID 必须在已启用插件中存在（Ragdoll、54ndc47、Manx 等）。配置 `conf/local.yml`（推荐）或隔离环境下的 `conf/default.yml`：把 `host` 与 `port` 限制为回环或靶场网段（默认 `0.0.0.0:8888`），把 `app.contact.http`、`app.contact.dns.socket`（默认 `0.0.0.0:53`）、`app.contact.html`（默认 `/weather`）限制在隔离范围；把上游演示的口令、`api_key_red`/`api_key_blue`、`crypt_salt`、`encryption_key` 替换为本次生成的测试占位值并限制文件权限。`reports_dir` 与 `exfil_dir` 默认 `/tmp`，实验后按第五节清理。
5. **启动服务端。** 本机进程：首次构建界面用 `python3 server.py --insecure --build`（`--insecure` 使用 `conf/default.yml`，仅限隔离靶场；使用 `conf/local.yml` 时去掉 `--insecure`），排障加 `--log DEBUG`。Docker：`docker build --build-arg VARIANT=full -t caldera:<lab-tag> .` 或 `docker-compose build && docker-compose up`；`docker-compose.yml` 映射 8888、8443、7010、7011/udp、7012、8853、8022、2222，靶场只绑定回环或实验网卡。停止时用 Ctrl+C（SIGINT）或 `docker stop <容器>`，不要直接 `kill -9`。
6. **加载 Stockpile ability 与 adversary。** Stockpile 插件从 `plugins/stockpile/data/abilities/<tactic>/*.yml` 与 `plugins/stockpile/data/adversaries/*.yml` 加载对象，`ability_refresh` 默认 60 秒刷新磁盘变更；也可用 `/api/rest`（`PUT`，`index` 为 `abilities` 或 `adversaries`）或当前版本的 `/api/v2` 接口写入。对照库内 [Ragdoll 能力 YAML](../../知识库/网络流量/控制通道与远程任务/Stockpile/data/abilities/command-and-control/0ab383be-b819-41bf-91b9-1bd4404d83bf.yml) 与 [Worm adversary](../../知识库/网络流量/控制通道与远程任务/Stockpile/data/adversaries/78e7504d-968f-477d-8806-4d6c04b94431.yml) 的字段，只在实验环境新增一份自建只读测试对象（示例 ID 为占位，按需替换为新 UUID）：
   ```yaml
   # plugins/stockpile/data/abilities/discovery/<测试 ability UUID>.yml
   - id: 11111111-1111-4111-8111-111111111111
     name: LocalReadOnlyCheck
     description: 隔离靶场只读检查，不修改主机状态
     tactic: discovery
     technique:
       attack_id: T1082
       name: "System Information Discovery"
     platforms:
       linux:
         sh:
           command: |
             id; hostname; uname -a
           cleanup: |
             true
   ```
   ```yaml
   # plugins/stockpile/data/adversaries/<测试 adversary UUID>.yml
   id: 22222222-2222-4222-8222-222222222222
   name: LocalReadOnlyAdversary
   description: 仅包含一条本地只读测试能力
   atomic_ordering:
     - 11111111-1111-4111-8111-111111111111
   ```
   不直接使用包含下载、安装、提权、持久化或横向命令的 Stockpile 能力；这些能力会访问外部源或修改主机状态。
7. **最小 ability 验证。** 启动测试 agent：可用 Sandcat 插件（`plugins/sandcat`，锁定提交 `ec3e2db425eb6333b9e1fa4fd03e9b94ef05c082`），或按 [contact_http.py](../../知识库/网络流量/控制通道与远程任务/Caldera/app/contacts/contact_http.py) 写一个只访问 `127.0.0.1:8888` 的最小测试 agent：每轮向 `POST /beacon` 发送 profile JSON 的标准 Base64（首次可不带 `paw`，由服务端生成 6 位 `paw`；字段含 `host`、`username`、`platform`、`architecture`、`pid`、`ppid`、`executors`（如 `["sh"]`）、`contact`），读取响应的 `paw`、`sleep`、`watchdog`、`instructions`，按 `sleep` 秒等待后再回连，并在下一轮 profile 副本中带 `results` 数组回传结果。在界面或 API 中创建 operation（绑定上述 adversary 与测试 agent），核对 `instructions` 中出现 `LocalReadOnlyCheck` 与只读命令文本、`results` 中 `status`/`output` 与命令输出一致、link 进入结束状态即可。不要为测试切换 `watchdog` 或部署 `persistence` 能力。
8. **观察日志与真实路径。** 核对 `contact_http` 与 `contact_dns` 的 logger 输出（`--log DEBUG` 时包含 `Incoming http beacon from <paw>`、`Received result for link ...` 等文本）；访问路径包括 `POST /beacon`、`GET/POST /api/rest`（v1，官方文档标注已弃用，请求体带 `index`）、`/api/v2/operations` 等 v2 端点、`/file/download`（需 `file` 头）与 HTML 接触点 `/weather`。服务端 `ContactService.report` 只在内存中，重启即失，长期证据依赖访问日志与 `reports_dir`/数据库记录，需在实验前配置采集。
9. **停止与清理。** 结束/暂停 operation，停止测试 agent 进程（或执行 cleanup link）；停止服务端或容器；删除 `<CALDERA_DIR>/conf/local.yml`、`data/`（operation、agent 与临时数据）、`reports_dir` 与 `exfil_dir` 下的实验文件、`plugins/**/__pycache__` 与 `.pyc`、本次新增的测试 ability/adversary YAML、`.calderavenv` 与离线 wheel 目录；若用 Docker，删除实验容器、卷与本地镜像；按第五节核对端口与快照。

### 3.3 配合的代码卡与文档

| 编号 | 卡名与路径 | 状态 | 在本配方中的用途 |
| --- | --- | --- | --- |
| R-C2X-05 | [Caldera HTTP/DNS 接触点服务](../../知识库/网络流量/控制通道与远程任务/代码卡/caldera/HTTP接触点服务.md) | 已交付 | `contact_http.py` 的 `/beacon` Base64 JSON 心跳、`contact_dns.py` 的 QNAME/TXT 分片、`sleep` 与 `jitter`/`encryption` 字段辨析，以及标准库自检单元 |
| R-C2X-81 | [TCP接触点.md](../../知识库/网络流量/控制通道与远程任务/代码卡/caldera/TCP接触点.md) | 已交付 | 可选接触点对照：TCP 行 JSON 握手与 20 秒探活（本配方默认只开 HTTP/DNS） |
| R-C2X-82 | [UDP接触点.md](../../知识库/网络流量/控制通道与远程任务/代码卡/caldera/UDP接触点.md) | 已交付 | 可选接触点对照：UDP 数据报 JSON 与 `roger` 回执 |
| R-C2X-83 | [WebSocket接触点.md](../../知识库/网络流量/控制通道与远程任务/代码卡/caldera/WebSocket接触点.md) | 已交付 | 可选接触点对照：WebSocket 升级与路径前缀 |
| R-C2X-84 | [FTP接触点.md](../../知识库/网络流量/控制通道与远程任务/代码卡/caldera/FTP接触点.md) | 已交付 | 可选接触点对照：FTP 文件约定与心跳 |
| R-C2X-85 | [Gist接触点.md](../../知识库/网络流量/控制通道与远程任务/代码卡/caldera/Gist接触点.md) | 已交付 | 可选接触点对照：GitHub Gist 轮询（需测试租户，不在本地默认实验内） |
| R-C2X-86 | [Slack接触点.md](../../知识库/网络流量/控制通道与远程任务/代码卡/caldera/Slack接触点.md) | 已交付 | 可选接触点对照：Slack 轮询与删除（需测试租户，不在本地默认实验内） |
| R-C2X-87 | [HTML接触点.md](../../知识库/网络流量/控制通道与远程任务/代码卡/caldera/HTML接触点.md) | 已交付 | 可选接触点对照：`/weather` 页面模板与 base64 JSON 往返 |
| R-C2X-88 | [Agent心跳与指令协议.md](../../知识库/网络流量/控制通道与远程任务/代码卡/caldera/Agent心跳与指令协议.md) | 已交付 | 首次注册、`sleep`/`watchdog`、`instructions` 与 `results` 字段对照；编写最小测试 agent 时以此为准 |
| R-C2X-89 | [Ability与payload配置.md](../../知识库/网络流量/控制通道与远程任务/代码卡/profile/Ability与payload配置.md) | 已交付 | ability YAML 字段、`cleanup`、`payloads` 与 `#{}` 变量替换；第 6 步自建 ability 的字段依据 |
| R-C2X-D06 | [部署与contact对照.md](../../知识库/网络流量/控制通道与远程任务/代码卡/caldera/部署与contact对照.md) | 已交付 | 固定版本部署、各 `contact_*.py` 入口与配置键对照；落盘后作为本节的部署依据 |

### 3.4 与自研 D03/D04 的不兼容点及适配方式

**Caldera 固定提交与 D03/D04 不兼容**：它使用扁平 JSON profile 与单入口 `/beacon`，没有 D03 信封字段与 D04 端点划分。主要差异：

| 层面 | Caldera HTTP/DNS contact 的实际形态 | D03/D04 约定 | 适配要求 |
| --- | --- | --- | --- |
| 信封与包装 | HTTP 请求与响应均为 `Base64(JSON)` 文本，单层扁平对象；DNS 请求为 `message_id.message_type.chunk_index.total_chunks.hexdata.<domain>` 的 QNAME，响应为 TXT（Base64 分片，`max_txt_size=255`，续传/结束后缀 `.`/`,`）或 A/AAAA | 紧凑 JSON 信封与 4 字节大端长度前缀；DNS 按 `seq/total` 与 `(sid,tid)` 重组 | 不把 Base64 解码后的 profile 当 D03 信封；如要承载 D03，另设字段并把 D03 JSON 字节放入其中，保留原 `paw/sleep/watchdog/instructions` |
| 标识与任务字段 | `paw`（6 位小写字母或经 `_sanitize_paw` 过滤的 `\w.-` 字符串）、`sleep`（整数秒）、`watchdog`（0/1）、`instructions`（字符串形式的 JSON 数组，元素也是 JSON 字符串）、可选 `new_contact`、`executor_change`；指令 `id` 为 link 的 `unique`，结果在 `results`（`id`、`output`、`status`、`agent_reported_time` 等） | `sid`/`tid` 为 16 位小写十六进制，`data` 承载任务/结果，`rc` 取 0–4，`err` 取 `E_*` | 适配层维护 `paw ↔ sid`、指令 `id ↔ tid` 映射；`instructions` 与 `results` 的结构和顺序不得改动；`status` 与 `rc` 的对应表由适配层定义并记录 |
| 端点与动作 | 只有 `POST /beacon`；首次无已知 `paw` 视为注册，取指令与回传结果共用该入口；结果随下一轮心跳的 `results` 回传 | `/register`、`/poll`（无任务 204）、`/result` 分立 | 不把 `/beacon` 直接当 D04 任一单端点；如要接入 D04，需在代理或 contact 插件层按 `paw` 与会话状态拆分请求 |
| 鉴权与 TLS | `contact_http.py` 与 `contact_dns.py` 不校验令牌，HTTP 源码无 TLS 配置，DNS 为明文 UDP；`conf/default.yml` 的 `encryption_key` 为演示值，两个 contact 文件均未引用它 | `Authorization: Bearer <AUTH_TOKEN>`、`<TLS_CA>`/`<TLS_CERT>`/`<TLS_KEY>`、`<AUTH_TOKEN>` 注入校验 | 不能假定 Caldera 报文有加密字段或令牌校验；需要 TLS 时在外部反向代理终止，适配层负责 D04 鉴权；`encryption_key` 不得当 D04 会话密钥 |
| DNS 分片 | QNAME 标签携带十六进制数据，按 `chunk_index`/`num_chunks` 重组，A 记录表示服务端就绪，AAAA 返回随机 IPv6，TTL 300 | Base32 字母表、`seq/total`、空任务空 TXT 或 `NXDOMAIN`、TTL 0 或 ≤5 秒 | 适配层换算分片计数与消息类型（`be`/`id`/`pr`/`pf`/`pd`/`ur`/`ud`），不把 DNS 报文 ID 当 `tid`；TTL 与记录类型差异需在适配层显式处理 |
| 日志与错误码 | Python `logging` 文本日志；HTTP 异常时未返回响应、由 aiohttp 以 500 结束；无 D02 JSON Lines 与 `E_*` 短码 | D02 第 4、5 节日志字段、退出码 0–4 与 `E_*` | D02 约定只用于自研测试 agent、适配层与自检脚本；Caldera 日志按文本采集并用时间/`paw`/`link id` 关联 |

适配方式（仅作设计约束，不宣称在线兼容）：若要把 Caldera 接入自研编排，需要在服务端或代理层**另写适配层**。必须保留的原生字段：`paw`、`sleep`、`watchdog`、`instructions`、`instructions[].id`、`instructions[].command`、`instructions[].executor`、`instructions[].timeout`、`instructions[].payloads`、`instructions[].uploads`、`delete_payload`、`results[].id`、`results[].output`、`results[].status`、`results[].agent_reported_time`、`contact`。必须保留的 D03/D04 字段：`v/type/sid/tid/seq/total/enc/ts/data/rc/err` 与 D04 的端点语义、令牌校验、租约与超时。调整点：`sid` 无法直接等于 `paw`，需要在会话表中做双向映射；`tid` 与 link `unique` 做双向映射；D03 分片/重组与 `<MAX_FRAME>`/`<MAX_CHUNK>` 校验由适配层执行；`sleep` 保持 30–60 秒随机区间时，不能套用 D02 的百分比 jitter 公式；适配层日志与错误码按 D02 输出，但不改写 Caldera 原生响应字段。

## 四、网络与主机观测点表

下表把两套框架的操作映射到可观测点。观测事实来自库内源码、上游文档与 Microsoft Sysmon 事件文档；库内检测资料是通用读法或映射，不是针对 Sliver/Caldera 的成品规则，均未在本机实测；ATT&CK 只回填有把握的 technique。

| 框架/操作 | 网络（代理/DNS/HTTP 头/URI/周期/TLS） | 主机（Sysmon 事件/进程/文件/日志） | 库内检测资料与 ATT&CK |
| --- | --- | --- | --- |
| Sliver HTTP(S) 会话与 beacon（卡 03、75–80） | 任意路径进入 HTTP 处理器；URL 每次随机路径段与扩展名（默认 `js`/空/`php`），查询参数 `_` 为纯数字 nonce；编码器由 `nonce % 65537` 选定，请求体加密后按随机编码器编码（可含 gzip）；POST 成功返回 `202`，GET 轮询无数据返回 `204`、有数据返回 `200`，服务端长轮询默认为 1 秒量级加抖动；默认响应头 `Cache-Control: no-store, no-cache, must-revalidate`；植入体按 HTTPS 代理→HTTP 代理→HTTPS 直连→HTTP 直连尝试；TLS 为 Go 栈，JA3/JA4、SNI、证书可见 | Sysmon 1（植入体进程与命令行）、3（周期出站连接）、22（解析）、11（植入体落盘，若投递）；sideload 或注入时另看 7（ImageLoad）、8（CreateRemoteThread）、10（ProcessAccess）；服务端 `logs/audit.json` 的 `warning` 注册条目含 `Register.ActiveC2`/`Pid`/`Filename`，`sliver.json`、`sliver.log` 与 `sliver.db` 任务行 | [Sliver源码架构/检测映射.md](../../知识库/网络流量/控制通道与远程任务/Sliver源码架构/检测映射.md)、[C2流量与协议特征/检测映射.md](../../知识库/网络流量/控制通道与远程任务/C2流量与协议特征/检测映射.md)、[Zeek HTTP 请求响应字段](../../知识库/网络流量/Zeek日志/ZeekHTTP请求响应字段/说明.md)、[Zeek 连接方向与计数](../../知识库/网络流量/Zeek日志/Zeek连接方向与计数/说明.md)；T1071.001、T1573.002 |
| Sliver mTLS 会话（卡 75） | TLS 1.3 且要求客户端证书；握手后发送 yamux 前言 `MUX/1`（仅在可解密实验链路或端点可见），每信封为 74 字节 minisign 原始签名 + 4 字节小端长度 + protobuf；yamux 多流；会话长连接与 beacon 周期短连接形态不同；文档称 mTLS 会话每 2 分钟发送一次 Ping | Sysmon 3（长连接）、1/11（植入体与落盘）、22；sideload/注入对照 7/8/10；服务端 `audit.json` 中 `ActiveC2` 以 `mtls://` 开头 | [Sliver源码架构/检测映射.md](../../知识库/网络流量/控制通道与远程任务/Sliver源码架构/检测映射.md)、[控制通道审计隔离与停止条件.md](../../知识库/网络流量/控制通道与远程任务/控制通道审计隔离与停止条件.md)、[Zeek 隧道与封装](../../知识库/网络流量/Zeek日志/Zeek隧道与封装/说明.md)；T1573.002 |
| Sliver WireGuard 与 TCP stager（卡 76、77） | WireGuard 走 UDP 端口，含密钥交换短连接与隧道内再套 yamux 的双重封装；TCP stager 为入站短连接，服务端一次性写出固定长度二进制后立即 `FIN`，无后续应用层交互 | Sysmon 3（TCP/UDP 连接；UDP 事件以 3 覆盖情况按本机配置核对）、1（落端执行）、11（写入 stage2）、22；服务端 `sliver.log` 的监听器与 accept 记录 | [Sliver源码架构/检测映射.md](../../知识库/网络流量/控制通道与远程任务/Sliver源码架构/检测映射.md)、[Zeek 连接方向与计数](../../知识库/网络流量/Zeek日志/Zeek连接方向与计数/说明.md)；T1095、T1105 |
| Sliver DNS C2（卡 04） | 长子域 QNAME，标签按 63 字符切分、总长不超过 254/255；`decodeSubdata` 去点转小写后 Base32 解码；A 应答为 4 字节小端 CRC32，AAAA 为 16 字节分片并用 TTL 携带片序，TXT 为自定义 Base64 且单串 ≤254 字节；A/TXT 默认 TTL 0 以减少缓存，依赖重复查询重传 | Sysmon 22（进程 DNS 查询，Windows 8.1+）、3（UDP/TCP 53）；递归解析器或出口 DNS 日志中的完整 QNAME、QTYPE 与响应码；服务端 `audit.json` 的 `ActiveC2` 为 `dns://` | [sliver/DNS标签编码与分片.md](../../知识库/网络流量/控制通道与远程任务/代码卡/sliver/DNS标签编码与分片.md)、[用 TShark 导出 DNS 查询名与查询类型](../../知识库/网络流量/DNS解析/用%20TShark%20导出%20DNS%20查询名与查询类型.md)、[区分 DNS NXDOMAIN 响应与未见响应](../../知识库/网络流量/DNS解析/区分%20DNS%20NXDOMAIN%20响应与未见响应.md)、[用 Zeek uid 回查同一连接的 DNS 事务](../../知识库/网络流量/DNS解析/用%20Zeek%20uid%20回查同一连接的%20DNS%20事务.md)；T1071.004 |
| Sliver HTTPS 前置的 SNI 分流（可选，卡 97） | nginx `stream` 只预读 ClientHello 的 SNI，不终止 TLS；stream access log 记录 `$ssl_preread_server_name` 与 `$upstream_addr`，未命中 SNI 转发到诱饵后端；JA3/JA4 由后端 Sliver 决定 | 前置主机 nginx 日志与连接记录；后端 Sliver 监听日志；主机侧只看得到到前置地址的连接（Sysmon 3/22） | [控制通道审计隔离与停止条件.md](../../知识库/网络流量/控制通道与远程任务/控制通道审计隔离与停止条件.md)、[Zeek 连接方向与计数](../../知识库/网络流量/Zeek日志/Zeek连接方向与计数/说明.md)；T1090.004、T1573.002 |
| Caldera HTTP contact `/beacon`（卡 05、88） | 固定 `POST /beacon` 明文 HTTP（源码无 TLS），请求体与响应体均为 `Base64(JSON)`；响应字段 `paw`、`sleep`、`watchdog`、`instructions`，可选 `new_contact`、`executor_change`；默认心跳间隔为 `agents.yml` 的 30–60 秒随机，不是固定周期；结果随下一轮心跳的 `results` 数组回传；`/file/download` 用于能力按需拉取文件 | Sysmon 1（测试 agent 与 ability 子进程树）、3（到 8888 的周期连接）、22；服务端 Python 文本日志（`contact_http` logger 的 `Incoming http beacon`、`Received result for link` 等）、访问日志、`reports_dir`/`exfil_dir` 与数据库中的 operation/link | [开源C2框架架构/检测映射.md](../../知识库/网络流量/控制通道与远程任务/开源C2框架架构/检测映射.md)、[控制通道审计隔离与停止条件.md](../../知识库/网络流量/控制通道与远程任务/控制通道审计隔离与停止条件.md)、[Zeek HTTP 请求响应字段](../../知识库/网络流量/Zeek日志/ZeekHTTP请求响应字段/说明.md)、[Caldera能力链与adversary配置注释.md](../../知识库/网络流量/控制通道与远程任务/Caldera能力链与adversary配置注释.md)；T1071.001 |
| Caldera DNS contact UDP 53（卡 05） | QNAME 标签格式 `message_id.message_type.chunk_index.total_chunks.hexdata.<domain>`，消息类型 `be`/`id`/`pr`/`pf`/`pd`/`ur`/`ud`；非该域的查询回 `NXDOMAIN`；TXT 分片每片 ≤254 字节并以 `.`（续传）或 `,`（结束）结尾，TTL 300；A 记录返回就绪或随机 IPv4，AAAA 返回随机 IPv6；源码只开 UDP 数据报端点 | Sysmon 22、3（UDP 53）；递归/权威解析器日志中的长 QNAME 与 TXT 应答；`contact_dns` logger 的 `Incoming ... beacon` 与 NXDOMAIN 告警 | [caldera/HTTP接触点服务.md](../../知识库/网络流量/控制通道与远程任务/代码卡/caldera/HTTP接触点服务.md)、[用 TShark 导出 DNS 查询名与查询类型](../../知识库/网络流量/DNS解析/用%20TShark%20导出%20DNS%20查询名与查询类型.md)、[开源C2框架架构/检测映射.md](../../知识库/网络流量/控制通道与远程任务/开源C2框架架构/检测映射.md)；T1071.004 |
| Caldera ability 执行（卡 81–89） | 指令经心跳响应下发；`payloads` 触发 `/file/download` 拉取；能力命令自身可产生下载、解析、横向或服务安装流量（本配方只用只读命令） | Sysmon 1（`sh`/`psh`/`cmd`/`python` 子进程与命令行）、11（落盘）、3/22（网络）、13（注册表写入，若能力触发）、17/18（命名管道，若涉及）；Windows 4688、System 7045；应用日志与 `reports_dir` 结果文件 | [Sysmon 日志采集](../../知识库/检测响应/Sysmon日志采集/README.md)、[为 4688 PowerShell 筛选规则写清 Sigma 字段前提](../../知识库/检测响应/Sigma规则/为%204688%20PowerShell%20筛选规则写清%20Sigma%20字段前提.md)、[为 System 7045 写服务路径候选规则](../../知识库/检测响应/Sigma规则/为%20System%207045%20写服务路径候选规则.md)、[按主机统计五分钟内的服务路径候选事件](../../知识库/检测响应/Sigma规则/按主机统计五分钟内的服务路径候选事件.md)、[Caldera能力链与adversary配置注释.md](../../知识库/网络流量/控制通道与远程任务/Caldera能力链与adversary配置注释.md)；T1059、T1105 |
| Caldera 管理面与 REST 路径 | `/api/rest`（v1，已弃用，请求体带 `index`）、`/api/v2/operations` 等 v2 端点、`/weather`（HTML 接触点）与 Web 界面请求；`conf/default.yml` 演示 API key 不应出现在正式环境 | 服务端访问日志、Web 登录与 API 调用记录、操作前后进程/端口变化；应用日志文本 | [控制通道审计隔离与停止条件.md](../../知识库/网络流量/控制通道与远程任务/控制通道审计隔离与停止条件.md)、[威胁狩猎](../../知识库/检测响应/威胁狩猎/README.md)、[事件响应](../../知识库/检测响应/事件响应/README.md)；授权演练与日常运维需对照，避免把正常红队演练当入侵 |

观测补充：

- Sysmon 事件号依据 Microsoft Learn：1 进程创建、3 网络连接（默认禁用）、7 映像加载（默认禁用）、8 CreateRemoteThread、10 ProcessAccess、11 FileCreate、12–14 注册表事件、17/18 命名管道、22 DNS 查询（Windows 8.1+）、25 进程篡改。未安装或未启用对应事件时，对应行只能依赖其他数据源。
- Sliver 与 Caldera 的默认配置都可能被修改（profile、端口、扩展名、TTL、`agents.yml` 与 `http-c2.json`），单点特征只作线索，需结合周期、主机进程与多源日志；误报面见 [控制通道审计隔离与停止条件.md](../../知识库/网络流量/控制通道与远程任务/控制通道审计隔离与停止条件.md) 第四节。
- 通用规则写法可参考 [Sigma 规则说明](../../知识库/检测响应/Sigma规则/README.md)、[SigmaHQ 原文规则库](../../知识库/检测响应/Sigma规则/跨平台日志检测规则-SigmaHQ/README.md)、[Suricata 流量检测](../../知识库/检测响应/Suricata流量检测/README.md)、[Suricata 官方手册：规则语法与测试导读](../../知识库/检测响应/网络入侵检测/Suricata官方手册/规则语法与测试导读.md)、[YARA 文件规则](../../知识库/检测响应/YARA文件规则/README.md)；这些均不是针对本配方的成品规则。

## 五、停止与销毁检查表

| 检查项 | Sliver | Caldera 与 Stockpile | 复验方法 |
| --- | --- | --- | --- |
| 进程/容器 | 停止测试植入体与会话；退出 `sliver-server` 控制台；若用一键脚本安装过 `sliver` 服务则 `systemctl stop sliver` 并确认服务状态；不留 `sliver-client` | 停止测试 agent（或执行 cleanup link）；停止 `server.py` 进程（Ctrl+C/SIGINT）；Docker 用 `docker stop <容器>`，删除实验容器、卷与本地镜像；不留 `sandcat`/测试 agent 进程 | `ps`/`Get-Process` 核对；`docker ps -a` 与 `docker images` 核对 |
| 监听端口 | 8888（mTLS）、8080（HTTP）、8443（HTTPS）、UDP 53（DNS）等本次启动的端口全部关闭 | 8888、UDP 53、7010、UDP 7011、7012、8443、8853、8022、2222 等本次映射的端口全部关闭 | Linux `ss -ltnup`；Windows `Get-NetTCPConnection -State Listen`；外部端口扫描仅限本机回环 |
| 数据目录 | 删除 `<SLIVER_ROOT_DIR>`（默认 `~/.sliver`，含 `sliver.db`、`configs/`、`logs/`、植入体与 CA 材料）与 `~/.sliver-client`；删除 `<LAB_DIR>/implants` | 删除 `<CALDERA_DIR>/data/`（operation、agent 与运行数据）、`conf/local.yml`、`reports_dir` 与 `exfil_dir` 下的实验文件、离线 wheel 目录与 `.calderavenv` | `test -e`/`Test-Path` 逐个确认；对比实验前目录清单 |
| 证书与密钥 | 删除 `<SLIVER_ROOT_DIR>` 内的植入体 CA、mTLS 证书与操作员配置；删除 `<LAB_DIR>/certs` 自签证书与私钥；不提交、不归档私钥 | 删除 `conf/local.yml` 中本次生成的 `crypt_salt`、`encryption_key` 与 API key；删除 `data/` 中加密数据；删除自签代理证书（如有） | 目录与文件存在性核对；检查 `conf/` 只剩原始 `default.yml`、`agents.yml`、`payloads.yml` |
| 日志与证据 | `audit.json`、`sliver.json`、`sliver.log` 与测试记录按 D17 归档到 `work/` 后删除工作目录；正式文档只留标签与可迁移描述 | 应用文本日志、`reports_dir` 报告、Web/API 访问日志与数据库记录按 D17 归档后删除；不在文档中粘贴令牌、载荷内容或私钥 | 核对归档目录与脱敏结果；确认文档与配置无真实令牌 |
| 自定义对象与缓存 | 删除本次生成的所有植入体、stager、监听器配置与 profile 改动（恢复 `http-c2.json` 或随目录删除） | 删除新增的测试 ability/adversary YAML（`plugins/stockpile/data/` 下）、插件 `__pycache__` 与 `.pyc`、下载的 payload 与测试脚本 | `find` 检索新增文件名与缓存目录；核对 `plugins/stockpile/data/` 只含原始归档对象 |
| 网络与基础设施 | 撤销靶场防火墙临时放行、DNS 测试域委派与解析记录（如做过 DNS 监听） | 撤销 `app.contact.*` 的监听放行、防火墙规则与测试域记录 | 核对防火墙规则与 DNS 记录；确认无遗留监听与出站规则 |
| 快照核对 | 恢复部署前快照或逐项比对新增文件、注册表项、服务、计划任务与端口；记录结果 | 同左；额外确认 Docker 容器/卷/镜像与 `/tmp` 报告目录无残留 | 快照差异报告；未恢复快照时列出残留与处理结论并登记在交接记录 |

## 六、联网核对记录（2026-12-22）

| 来源 | URL | 核对内容 | 取得日期 |
| --- | --- | --- | --- |
| Sliver Getting Started | https://sliver.sh/docs?name=Getting+Started | 下载发行版或一键安装、推荐 Linux 服务端、`generate`（`--mtls`/`--http`/`--dns`/`--save`/`--os`）、`mtls`/`jobs`/`beacons` 命令与页面所示 v1.7.9 信息 | 2026-12-22 |
| Sliver Compile from Source（库内归档同页） | https://github.com/BishopFox/sliver | 源码构建要求 Go v1.27.3+ 与 `make`；`make` 生成 `sliver-server`/`sliver-client` | 2026-12-22 |
| Sliver Releases | https://github.com/BishopFox/sliver/releases | 最新 release 为 v1.7.9（提交 `6cf3ad7`，页面显示 10 月 25 日发布）；归档提交不在该 tag | 2026-12-22 |
| Sliver 归档提交 | https://github.com/BishopFox/sliver/commit/42770b9b4fd47f2ad988cbcab95b3d3b4eb2b819 | 提交标题 `Update Reflektor to v0.0.10 (#2462)`，页面未标 release tag | 2026-12-22 |
| Caldera Installing Caldera | https://caldera.readthedocs.io/en/latest/Installing-Caldera.html | Python、Node、Go 要求；venv、`pip3 install -r requirements.txt`、`python3 server.py --insecure --build`；Docker 构建与端口映射；离线安装 | 2026-12-22 |
| Caldera Server Configuration | https://caldera.readthedocs.io/en/latest/Server-Configuration.html | `--insecure`/`--build`/`--fresh`/`--environment`/`--log` 参数；`conf/local.yml` 与 `conf/default.yml`；`app.contact.*` 默认值、`plugins`、`reports_dir`、`exfil_dir` | 2026-12-22 |
| Caldera REST API | https://caldera.readthedocs.io/en/latest/The-REST-API.html | `/api/rest` 端点、`index` 参数与 `KEY` 头；v1 已弃用并指向 API v2；`/file/upload`、`/file/download` | 2026-12-22 |
| Caldera Releases | https://github.com/apache/caldera/releases | 最新 release 5.3.0（2025-04-24，提交 `b24f6e7`）；5.x 说明包含 REST API v2 与 CVE-2025-27364 修复（5.1.0+） | 2026-12-22 |
| Caldera 归档提交 | https://github.com/apache/caldera/commit/c6de8f6ae31e4913e7fe7903cf04e6923bb0296b | 提交标题 `fix(app_svc): resume only the operations restored at startup (#3465)`，位于 5.3.0 之后，非 release tag | 2026-12-22 |
| Stockpile 归档提交 | https://github.com/mitre/stockpile/commit/996ec41cd1c5d1c7cc09e620fc55dabe5aefd9cc | 提交标题为合并 PR #612（README 更新）；与 Caldera 锁定子模块一致 | 2026-12-22 |
| Microsoft Learn：了解 Sysmon 事件 | https://learn.microsoft.com/zh-cn/windows/security/operating-system-security/sysmon/sysmon-events | Sysmon 1/3/7/8/10/11/22/25 等事件含义与默认启用状态 | 2026-12-22 |
| Microsoft Sysinternals：Sysmon | https://learn.microsoft.com/zh-cn/sysinternals/downloads/sysmon | 事件 ID 筛选表（1–29），其中 3 默认禁用、7 默认禁用、22 自 Windows 8.1 起可用 | 2026-12-22 |

## 来源与许可

### 库内文件

- 契约与约定：[协议与帧格式约定.md](../../知识库/网络流量/控制通道与远程任务/代码卡/协议与帧格式约定.md)（D03）、[server/API契约.md](../../知识库/网络流量/控制通道与远程任务/代码卡/server/API契约.md)（D04）、[公共约定.md](公共约定.md)（D02）、[代码卡 README](../../知识库/网络流量/控制通道与远程任务/代码卡/README.md)。
- 已交付代码卡：[Sliver HTTP C2 会话与信封编解码](../../知识库/网络流量/控制通道与远程任务/代码卡/sliver/HTTP会话与信封.md)（R-C2X-03）、[Sliver DNS C2 标签编码与分片](../../知识库/网络流量/控制通道与远程任务/代码卡/sliver/DNS标签编码与分片.md)（R-C2X-04）、[Caldera HTTP/DNS 接触点服务](../../知识库/网络流量/控制通道与远程任务/代码卡/caldera/HTTP接触点服务.md)（R-C2X-05）。
- 上游归档与导读：[控制通道与远程任务/README.md](../../知识库/网络流量/控制通道与远程任务/README.md)、[校验清单.sha256](../../知识库/网络流量/控制通道与远程任务/校验清单.sha256)、[来源说明](../../知识库/参考资料/来源说明/红队与对抗/控制通道与远程任务.md)、[Sliver架构与C2配置拆解.md](../../知识库/网络流量/控制通道与远程任务/Sliver架构与C2配置拆解.md)、[Sliver源码架构/机制与源码拆解.md](../../知识库/网络流量/控制通道与远程任务/Sliver源码架构/机制与源码拆解.md)、[Sliver源码架构/检测映射.md](../../知识库/网络流量/控制通道与远程任务/Sliver源码架构/检测映射.md)、[Caldera能力链与adversary配置注释.md](../../知识库/网络流量/控制通道与远程任务/Caldera能力链与adversary配置注释.md)、[控制通道审计隔离与停止条件.md](../../知识库/网络流量/控制通道与远程任务/控制通道审计隔离与停止条件.md)、[C2流量与协议特征/检测映射.md](../../知识库/网络流量/控制通道与远程任务/C2流量与协议特征/检测映射.md)、[开源C2框架架构/检测映射.md](../../知识库/网络流量/控制通道与远程任务/开源C2框架架构/检测映射.md)。
- 库内许可原文：[Sliver/LICENSE](../../知识库/网络流量/控制通道与远程任务/Sliver/LICENSE)、[Caldera/LICENSE](../../知识库/网络流量/控制通道与远程任务/Caldera/LICENSE)、[Caldera/NOTICE](../../知识库/网络流量/控制通道与远程任务/Caldera/NOTICE)、[Stockpile/LICENSE](../../知识库/网络流量/控制通道与远程任务/Stockpile/LICENSE)。
- 未交付文件（行内代码，不链接）：`知识库/网络流量/控制通道与远程任务/代码卡/sliver/源码对照与部署.md`（D05）、`.../代码卡/caldera/部署与contact对照.md`（D06）、`项目文档/代码卡组装/隔离靶场与证据规范.md`（D17）、卡 75–89 与 97 的计划文件。

### 官方文档、上游仓库与标准（取得日期 2026-12-22）

- Sliver 官方文档：https://sliver.sh/docs?name=Getting+Started （库内同页归档 [Getting Started.md](../../知识库/网络流量/控制通道与远程任务/Sliver/docs/sliver-docs/pages/docs/md/Getting%20Started.md)）；上游仓库 https://github.com/BishopFox/sliver ，提交 `42770b9b4fd47f2ad988cbcab95b3d3b4eb2b819`；发布页 https://github.com/BishopFox/sliver/releases 。
- Apache Caldera 文档：https://caldera.readthedocs.io/en/latest/Installing-Caldera.html 、https://caldera.readthedocs.io/en/latest/Server-Configuration.html 、https://caldera.readthedocs.io/en/latest/The-REST-API.html ；上游仓库 https://github.com/apache/caldera （原 https://github.com/mitre/caldera ），提交 `c6de8f6ae31e4913e7fe7903cf04e6923bb0296b`；发布页 https://github.com/apache/caldera/releases 。
- Stockpile 上游仓库：https://github.com/mitre/stockpile ，提交 `996ec41cd1c5d1c7cc09e620fc55dabe5aefd9cc`。
- Microsoft Learn：[了解 Sysmon 事件](https://learn.microsoft.com/zh-cn/windows/security/operating-system-security/sysmon/sysmon-events)、[Sysmon 下载与事件表](https://learn.microsoft.com/zh-cn/sysinternals/downloads/sysmon)；RFC 1035（DNS 标签与 TXT 长度）、RFC 4648（Base32/Base64）、RFC 9112（HTTP/1.1 分帧）等协议语义见 D03 来源节。
- 上述 URL 均在 2026-12-22 联网检索或抓取；归档原文的取得日期为 2026-12-20。

### 许可

- Sliver：GPL-3.0（库内 `Sliver/LICENSE` 为 GPLv3 全文）；复制、修改或分发其衍生物须遵守 GPLv3 的源码提供与署名义务。
- Caldera 与 Stockpile：Apache License 2.0（库内 `Caldera/LICENSE`、`Caldera/NOTICE` 与 `Stockpile/LICENSE`）；保留版权与许可文本，修改文件须标注。
- 本文为项目原创内容，采用 MIT 许可；文中引用的工具名称、提交号、URL、协议与事件编号归各自发布方所有，仅作出处标注。示例中的测试 ID、端口、域名与路径均为占位或靶场示例。

取得日期：2026-12-22。
