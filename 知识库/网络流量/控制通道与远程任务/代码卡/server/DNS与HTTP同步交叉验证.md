# DNS 与 HTTP 同步交叉验证（96 与 D04 对齐）

本文给出 [自研DNS与HTTP混合C2服务端](自研DNS与HTTP混合C2服务端.md)（R-C2X-96，下称 **96**）与 [API契约](API契约.md)（R-C2X-D04，下称 **D04**）在 DNS 与 HTTPS 双通道上的同步交叉验证步骤。按任务约定，96 原文件内容**保持不动**，对齐差异、验证矩阵与适配层步骤全部集中在本文说明。信封字段按 [协议与帧格式约定](../协议与帧格式约定.md)（R-C2X-D03，下称 **D03**）与 [D03 编码约束](../协议与帧格式约定.md) 核对，日志字段按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）核对。

**证据状态：文档核对。** 本文所有“预期输出”“预期 RCODE/HTTP 状态码”均摘自 96 卡内写明的自检常量与代码逻辑、以及 D04 规范条款的静态核对，**写本文时未重新运行 96 的 `--selftest`/`--labcheck`，也未启动真实监听端口发送 DNS/HTTPS 请求**。只有在隔离靶场按本文命令实际执行并保存原始终端输出与日志文件后，相关证据才可标为 `靶场实测`。

## 1. 先明确：96 原生线格式与 D04 不是同一套线上编码

直接拿 D04 的 HTTP 路径或 D04 的 JSON Base32 查询名去请求未改动的 96 二进制，**预期会失败**：HTTP 会返回 `404`，DNS 会返回 `NXDOMAIN`。这不是缺陷，而是两份文档各自定位不同：

- **96 原生**是贴近 Sliver DNS 协议的紧凑二进制帧实现：把 17 字节二进制帧头（`Type` 1 字节、`ID` 4 字节、`Start` 4 字节、`Stop` 4 字节、`Size` 4 字节）加 ≤21 字节上行数据拼成字节串，再转小写无填充 Base32 放进单个 `<seq>` 标签，查询名为 `<seq>.<session>.<domain>`（`<session>` 是客户端提出并直接使用的 16 位小写十六进制会话标签；`<domain>` 默认 `lab.test`）。服务端下行按 QTYPE（A / AAAA / TXT）与 `Start`/`Stop` 字节切片切分同一份 `NextTask.Data`。
- **D04 §10.1 + D03 §4.3** 定义的是 D03 JSON 信封的 DNS 语义映射：注册是紧凑 register JSON、其余是 `beacon`/`result` 等 D03 信封 JSON，序列化为紧凑 UTF-8 后按 Base32 编码进标签/查询名，应答 TXT 承载 `register` 响应 JSON、`task`、`ack` 或 `error` 信封；A/AAAA 只用于短确认，不把 4 字节 A 记录当作任务分片载荷。D04 §10 开头也明确写明“两者都是语义映射，不声称与 Sliver、Caldera 或其它框架的线缆格式兼容”。

因此交叉验证必须分成**三层**，不能混用断言：

1. **L1：96 原生基线验证**——证明未改动的 96 自身 DNS↔HTTP 配对逻辑正常（用 96 的 `dns_idle`、`NXDOMAIN`、17 字节帧、`/task`/`/result` 原生字段断言）。
2. **L2：D04 HTTP 契约验证**——对实现了 D04 的 HTTP 服务端（如本目录 [多会话并发与重启恢复](多会话并发与重启恢复.md)、[会话与令牌限流](会话与令牌限流.md)，或专门适配器）验证 `<URI>` 前缀、状态码、信封与租约分片。
3. **L3：D04 语义适配层上的 DNS↔HTTP 交叉同步验证**——在把 96 的共享状态存储（或对齐后的共享存储）接入 D04 DNS 语义网关之后，验证同一 `sid`/`tid` 在 DNS 与 HTTP 两侧看到的是同一个状态机、不会重复投递或重复计数。这一层验证的是**语义对齐与共享状态**，不要求 96 原生 `msgPOLL` 二进制帧与 D04 Base32 TXT 字节级互通。

## 2. 差异对照表（写断言前逐项核对）

| 对比项 | 96 原生实现（未改动） | D04 标准契约 | 交叉验证时的处理口径 |
| --- | --- | --- | --- |
| HTTPS 监听与证书 | `MinVersion` 固定 TLS 1.3；监听 `<DNS_LISTEN_ADDR>` 同 IP 的 `<HTTP_PORT>`（默认 `8443`）；无 `<URI>` 路径前缀 | TLS 最低 1.2、优先 1.3（`MinVersion` 1.2）；路径在 `<URI>`（默认 `/api/v1`）下 | L1 用 96 的 `https://127.0.0.1:<HTTP_PORT>/...`；L2/L3 用 `<URI>` 前缀，curl 用 `--cacert <TLS_CA>` |
| 探活接口 | `GET /healthz` 无鉴权，返回 `200` + `{"v":1,"type":"ack","rc":0,"err":"E_OK","data":"ok"}` | `GET <URI>/healthz` 无鉴权，返回 `200` + `{"status":"ok","version":"1.0"}`（`ack` 信封不能用于 healthz） | 两个断言分开写；L3 适配层若把 `<URI>/healthz` 映射到 96，也必须把响应体重写为 D04 形状 |
| 会话创建与 `sid` | 由 DNS `msgNOP`（Type=0）或 `msgINIT`（Type=2）查询创建；`<session>` 标签本身就是 16 位小写 hex 的会话 ID（如 `--labcheck` 固定用 `a1b2c3d4e5f60718`）；内存 `sessionTTL` 默认 300 秒 | `POST <URI>/register` 独立 JSON 对象（`implant_id` 等），服务端分配/复用 `sid`（16 hex），同 `implant_id` 复用 `sid`；`active`/`stale`（`3×interval`）/`closed` 状态机 | 适配层要维护 `implant_id ↔ 96 SessionID` 映射；首次 HTTP 注册时同步在 96 `Store` 建同名会话，首次原生 DNS `msgINIT` 建会话时分配或绑定 D04 `sid`。禁止把 `dnsFrame.ID`（4 字节消息 ID）当 `sid` |
| 操作端入队 | `POST /task`，Bearer `<AUTH_TOKEN>`，体 `{"session_id","task_id","data_b64"}`；成功 `201`；写入单槽位 `Session.NextTask`（`task_id` 由调用方给出）；会话未建返回 `404` | `POST <URI>/operator/tasks`，体 `{"sid","command","args"?,"timeout_s"?}`；成功 `201` + `Location: <URI>/operator/tasks/<tid>`，体 `{"tid","state":"pending"}`，`tid` 由服务端生成 | 适配层把 D04 入队的 `command/args/timeout_s` 紧凑 JSON 编码为任务字节放进 `data_b64`/`NextTask.Data`，保存服务端生成的 `tid` 映射；L1 原生测试直接断言 `POST /task` 返回 `201` |
| 轮询方法与请求体 | 下行取任务走 DNS `msgPOLL`（Type=3，17 字节帧带 `Start`/`Size` 偏移切片），HTTP 没有 `/poll` | `POST <URI>/poll`，体为 `type="beacon"` 的 D03 信封（`tid=""`、`seq=0`、`total=1`、`enc="json"`） | L2/L3 的 HTTP 断言一律 `POST` + `beacon` JSON，不要套用 [自研HTTPC2服务端](自研HTTPC2服务端.md)（95）的 `GET /poll` |
| 无任务与空闲 | `msgPOLL` 无任务或 `Start >= len` → `NXDOMAIN`（RCODE=3）；`msgNOP`/`msgINIT` 回 `dns_idle` 哨兵应答（NOERROR 带特定载荷）；均无 HTTP 204 | HTTP 无任务回 `204`（无 body、无 `Content-Type`、无 `Content-Length`）；D04 DNS 无任务回空 TXT（不含记录或零长度字符串）或 `NXDOMAIN`（RCODE=3），**不能把 `SERVFAIL` 当无任务** | 96 原生 `msgPOLL` 断言 `RCODE=3`；D04 适配层 DNS 断言空 TXT 或 `RCODE=3`（两种都接受，但选定配置后核对一致） |
| 租约与任务队列 | 内存单 `NextTask` 指针（下发后由 `msgCLOSE` Type=4 清空并置 `Acked=true`）；无 `lease_seconds`/`max_attempts`/`attempts` 租约重投；无任务持久队列 | 六态机 `pending`/`leased`/`delivered`/`completed`/`failed`/`expired`；`lease_seconds`（默认 60）、`max_attempts`（默认 3）、1 秒周期清理；按 `created_at` 从队列选任务 | 若要让 96 数据面对齐 D04，必须在外层适配器或共享库中实现任务队列与租约状态机，不能只靠 `NextTask` 单槽位宣称“已支持 D04 租约” |
| 429 与轮询限速 | 无 `poll_min_gap_s` 与 429 响应；过快查询只会消耗 `NextTask` 或得 NXDOMAIN | `poll_min_gap_s = max(1, floor(interval/2))`，超速返回 HTTP `429` + 整数 `Retry-After` + `error` 信封 `E_RATE_LIMIT`（`rc=2`），且不更新 `last_poll_at`；DNS 侧无 HTTP 状态码，按 D04 10.1 回空应答/`REFUSED`（RCODE=5）并在 TXT `error` 信封表达 `E_RATE_LIMIT`（`err` 为准），客户端退避 | 对 96 原生接口**不要**断言 429；对 D04 适配层 HTTP `/poll` 断言 429 三要素；对 D04 适配层 DNS 高频 beacon 断言错误短码/REFUSED 或空应答与日志 WARN，不断言 HTTP 头 |
| 长轮询 | 无 HTTP `/poll?wait=`（下行靠 DNS `msgPOLL` 重查） | HTTP `?wait=` 0–30 秒，上限 30，非法 `400 E_ARG`；DNS 无 `wait`（客户端按 `interval ± jitter` 周期查） | 只对 HTTP `<URI>/poll?wait=` 测长轮询 |
| 结果上传与回执 | 两条路：① DNS 上行 `msgDataFromImplant`（Type=8）按 `Start` 偏移把 `Data` 写入会话 `Chunks` 缓冲，回 `dns_idle`；`msgClear`（Type=9）清缓冲。② HTTPS `POST /result`（Bearer），体 `{"session_id","task_id","result_b64"}`，成功 `200` 返回自定义 `ack`：`{"v":1,"type":"ack","rc":0,"err":"E_OK","data":...}`（`rc`/`err` 在顶层、`data` 为字符串），内部把 HTTP 结果与 DNS 重装字节数配对（`dns_reasm_bytes`）；重复回传幂等 `200` | `POST <URI>/result`（Bearer），体为 D03 `result` 信封（`seq`/`total`/`enc`/`data`/`rc`/`err`，`rc` 与 `err` 同分类）。未收齐 `202` + `ack`（`data={"received_chunks":n,"total":m}`）；收齐 `200` + `ack`（`data={"received":true,"task_state":"completed"|"failed"}`）。`ack` 的 `rc`/`err` **不在顶层**（`type="ack"` 信封没有顶层 `rc`/`err` 字段，只有 `error` 和请求 `result` 帧有 `rc`/`err`） | L1 断言 96 的顶层 `rc=0,err="E_OK"` 自定义 ack；L2/L3 断言 D04 `ack` 信封的 `seq=0,total=1,enc="json"` 与 `data` 对象，绝不能拿 96 的 `obj["rc"] == 0` 去断言 D04 回执（D04 的 `ack` 顶层没有 `rc`） |
| 分片坐标与冲突 | 坐标是字节偏移 `Start`/`Size` 与总长（而非 D03 `seq` 序号）；偏移越界（`Start+len(Data) > Size`）或同偏移内容冲突时**丢弃该分片、重装字节数不增、仍回 `dns_idle` 确认**，不返回 `E_FRAG` HTTP 409 | 坐标是 `seq`（`0 <= seq < total`），`total` 1–1024；同 `seq` 同字节幂等忽略，同 `seq` 异字节或头部不一致返回 HTTP `409` `E_FRAG` 并保留原缓冲；`enc=json` 仅单片；64 MiB 上限与 120 秒重组超时 | 适配层若把 DNS 收到的内容转成 D04 结果帧，必须先把完整字节流按 `seq` 重切并在适配层调用 D04 重组器；96 原生冲突回 `dns_idle` 的测试只能验证“缓冲未被污染”（字节数不变），不能期望 DNS 包里有 409 |
| 超时与重启持久化 | 会话 300 秒未活动过期；`sessions`、`NextTask`、`Chunks` 全在内存，重启全部清空 | 会话 `active/stale/closed` 状态持久化；任务 `leased` 重启后按 `lease_expires_at` 恢复重投；分片重组 120 秒超时与缓冲可恢复（按存储后端能力） | L1 验证重启清空（属 96 原生预期，不要误判为 bug）；L2/L3 若后端用 [多会话并发与重启恢复](多会话并发与重启恢复.md) 或 [存储后端选型与一致性](存储后端选型与一致性.md) 中的持久方案，才验证重启后 `sid` 与未完成任务恢复 |

## 3. L1：96 原生基线交叉验证步骤（不改动 96）

在隔离靶场临时目录操作（不要在知识库目录内执行 `go mod init` 或编译，避免留下 `go.mod`、二进制与 `certs/`）。把 96 的 16 段代码块拼回单文件 `自研DNS与HTTP混合C2服务端.go` 后执行：

构建与自检（构建命令取自 96 卡）：`go mod init cskf-lab && go get golang.org/x/net@v0.33.0 && go build -o dc2server 自研DNS与HTTP混合C2服务端.go`（需要离线模块缓存或靶场预先下载好的 `golang.org/x/net` v0.33.0；Go 1.22+）。

- **L1-A 离线自检（无网络套接字）**：
  - 命令（bash）：`CSKF_AUTH_TOKEN=$(openssl rand -hex 16) ./dc2server --selftest`；PowerShell 等价做法是先设 `$env:CSKF_AUTH_TOKEN` 为 32 位随机十六进制字符串，再执行 `.\dc2server.exe --selftest`。
  - 预期退出码：`0`。
  - 预期 stdout 最后一行（摘自 96 卡内 `fmt.Println` 语句，属预期值非本次实测）：`selftest ok: seq_codec=1 tls13=1 store=1 no_network=1`。
  - 交叉核对点：它验证了 `<seq>` Base32 编解码与 63 字节标签上限（17 字节头 + 21 字节 Data = 38 字节原始字节 → 61 字符 Base32 标签）、TLS 1.3 `MinVersion`、严格 JSON 重复键拒绝、内存 Store 与幂等配对；全程不打开监听端口，因此 Zeek/抓包此时应**看不到**任何 DNS 或 TCP 18443/8443 流量。

- **L1-B 回环 DNS↔HTTPS 自动配对（`--labcheck`）**：
  - 命令示例（显式指定非特权回环端口，避免 53 端口权限与端口占用）：`CSKF_AUTH_TOKEN=<随机令牌> ./dc2server --labcheck --dns-listen-addr 127.0.0.1:15353 --http-port 18443 --dns-domain lab.test --dns-server 127.0.0.1:15353`（注意 `CSKF_AUTH_TOKEN=<随机令牌>` 在 bash 中需去掉尖括号换成真实随机值，例如 `$(openssl rand -hex 16)`，只在本 shell 生效）。
  - 预期退出码：`0`（若监听或配对失败为 `2`/`3`，分别对应 `E_NET`/`E_VERIFY` 等分类）。
  - 预期 stdout 最后一行（摘自 96 卡内 `fmt.Println`）：`labcheck ok: dns_chunk_types=TXT/A/AAAA http_result=1 paired=1`。
  - 这条自检内部已经按顺序做完了跨协议链：`msgINIT`（`ID=1`，会话标签 `a1b2c3d4e5f60718`）→ `POST /task`（`task_id` 为 `0f1e2d3c4b5a6978`，`201`）→ `msgPOLL` 按 TXT/A/AAAA 三类 QTYPE 切片收齐任务 → `msgCLOSE` 确认 → HTTPS `POST /result` 与 DNS 侧重装字节数配对。因此 `--labcheck` 通过本身就是 96 原生层“DNS 下发、HTTP 回传结果”跨通道配对的最小闭环证据。

- **L1-C 手工常驻服务端交叉核对（抓包与日志证据）**：
  1. 启动常驻服务端：`CSKF_AUTH_TOKEN=<随机令牌> ./dc2server --dns-listen-addr 127.0.0.1:15353 --http-port 18443 --dns-domain lab.test --log-file ./cskf.jsonl --log-level INFO`（前台另开终端）。启动阶段 96 会在当前目录不存在时本地生成 `./certs/ca.crt`、`server.crt`、`server.key` 自签测试证书（TLS 1.3 固定）。
  2. 探活（验证 96 原生 healthz 形状）：`curl -sS --cacert ./certs/ca.crt https://127.0.0.1:18443/healthz`，预期 HTTP 200，JSON 含 `"type":"ack"`、`"rc":0`、`"err":"E_OK"`、`"data":"ok"`；**不要**按 D04 断言 `status=="ok"`。
  3. 先发一条 `msgINIT` DNS 查询建立内存会话。没有 `dig` 的 Windows 靶场可用 Python 3 标准库 `socket`+`struct` 直接构造 UDP DNS 包（`Type=2` 写入 `raw[0]`，`ID=1` 大端写入 `raw[1:5]`，其余字节 0，Base32 无填充小写后拼接为 `<label>.a1b2c3d4e5f60718.lab.test.`）。构造与解析 DNS 报文的纯标准库脚本只需约 50 行：报文头 `struct.pack(">HHHHHH", 0x1234, 0x0100, 1, 0, 0, 0)`（`RD=1`，单个 Question），QNAME 各标签加长度前缀、根标签 `b"\x00"`，再 `struct.pack(">HH", 1, 1)`（QTYPE=A, QCLASS=IN）发往 `127.0.0.1:15353`。发送后检查响应 DNS 头 `Flags` 的 RCODE 低 4 位为 `0`（NOERROR，即 `dns_idle` 应答而非 NXDOMAIN）。
  4. 用原生 `POST /task` 入队：`curl -sS --cacert ./certs/ca.crt -H 'Content-Type: application/json' -H "Authorization: Bearer $env:CSKF_AUTH_TOKEN" -d '{"session_id":"a1b2c3d4e5f60718","task_id":"0f1e2d3c4b5a6978","data_b64":"Y3NrZi1sYWItMTIzNDU2Nzg5MA=="}' https://127.0.0.1:18443/task`（`data_b64` 示例为字符串 `cskf-lab-1234567890` 的标准 Base64，可换任意字节的 Base64）。预期 HTTP **`201`**。再对未建立的会话标签 `0123456789abcdef` 发 `POST /task`，预期 HTTP `404`。
  5. 发 `msgPOLL`（`Type=3`、`ID=1`、`Start=0`、`Size=<任务总字节数>`）收下行分片：QTYPE 依次试 TXT(16)、A(1)、AAAA(28)，确认三类应答都按 `Start`/`Size` 切片承载 `NextTask.Data` 且 TTL 等于 `--dns-ttl`（默认 0）；全部切片按 `Start` 拼接后应等于第 4 步入队的原始字节。然后发 `msgCLOSE`（Type=4，`Start` 或 `ID` 对齐入队任务确认字段——按 96 第 9 段 `msgCLOSE` 分支处理核对），确认 `NextTask` 清空。
  6. 交叉负例核对：未入新任务时再发 `msgPOLL`，预期 RCODE=`3`（NXDOMAIN）而不是 `dns_idle`；再发 `msgNOP`（Type=0）心跳，预期回到 NOERROR 的 `dns_idle` 哨兵。这条区分（NXDOMAIN vs `dns_idle`）是 96 原生检测与行为断言的关键点，D04 DNS 语义层则允许空 TXT 或 NXDOMAIN 两种无任务表达。
  7. 核对日志与抓包：读取 `./cskf.jsonl`（每行独立 JSON，含 D02 的 `ts`、`level`、`component="server"`、`event`、`session_id`、`task_id`、`rc`、`msg`），按 `event` 过滤应看到 `dns.started`、`http.started`、`http.task`、`dns.task_chunk`（以及下行完成/确认事件）、`http.result` 或配对相关记录；对未知后缀（如 `foo.example.org.`）或标签数不对的 QNAME 查询应看到 `dns.nxdomain` WARN/INFO 记录且响应无 SOA。Zeek 侧在 UDP 5353/15353 与 A/AAAA/TXT 查询上应记录长 base32 首标签（27–61 字符，字符集 `[a-z2-7]`）与 HTTPS 443/18443 上的 TLS 握手（TLS 1.3 密码套件、自签证书指纹）。可用 [检测映射-C2网络](../../../../检测响应/免杀与终端规避/代码卡/检测映射-C2网络.md) 中的 ATT&CK `T1071.004`（DNS）与 `T1071.001`（Web Protocols）标注这两类遥测。

## 4. L2：D04 HTTP 端点对齐验证（适配层或 D04 原生服务端）

这一层验证 D04 的 HTTP 接口形状。可以直接对实现了 D04 的自研服务端运行 [D04契约测试](D04契约测试.md)（`python -B d04_contract_test.py --base-url https://127.0.0.1:8443 --ca-file ./certs/ca.crt --uri /api/v1 --skip-api-alias`；若服务端挂了 `/api/*` 别名则去掉 `--skip-api-alias`）。若用 curl 手工交叉验证，按下面顺序断言（令牌只从环境变量读）：

1. `GET https://<C2_HOST>:<C2_PORT><URI>/healthz`（无 `Authorization`）→ `200`，体严格为 `{"status":"ok","version":"1.0"}`（不带 `type`/`rc`/`err`）。
2. 无令牌 `POST <URI>/register` → `401`，头 `WWW-Authenticate` 以 `Bearer realm="cskf"` 开头，体为 `type="error"`、`err="E_AUTH"`、`rc=4`。
3. 带 `<AUTH_TOKEN>` 的 `POST <URI>/register`，体为 `{"v":1,"implant_id":"imp-xval-0001","hostname":"lab-win01","username":"labuser","os":"windows","arch":"x64","pid":4321,"interval":10,"jitter":20}` → `200`，返回 `sid`（16 位小写 hex）、`interval=10`、`jitter=20`、`lease_seconds`（默认 60）、`max_frame`、`server_ts`。同 `implant_id` 再发一次 → `sid` 不变（供跨通道会话关联）。
4. 带 `beacon` 信封 `POST <URI>/poll` → 队列空时 `204` 且无响应体/无 `Content-Type`；随后不等间隔立即再 `POST` 一次 → `429`，带整数 `Retry-After`（对 `interval=10`，`poll_min_gap_s=5`，`Retry-After` 在 1–5 之间）且 `error` 信封 `err="E_RATE_LIMIT"`、`rc=2`。
5. `POST <URI>/operator/tasks` 体 `{"sid":"<第3步的sid>","command":"whoami","args":[],"timeout_s":30}` → `201`，头 `Location` 以 `<URI>/operator/tasks/<tid>` 结尾，体为 `{"tid":"...","state":"pending"}`。随后按满 `poll_min_gap_s` 间隔 `/poll` → `200` `task` 信封，`tid` 与入队一致，`data` 含 `command/args/timeout_s`。
6. 结果两片（如 `enc="b64"` 传 D04 6.3 原例 `Q1NLRg==`、`TFdQ`）到 `POST <URI>/result`：第一片 `202` 且 `ack.data` 为 `{"received_chunks":1,"total":2}`；第二片 `200` 且 `ack.data` 为 `{"received":true,"task_state":"completed"}`。`GET <URI>/operator/tasks/<TASK_ID>` 应返回 `task.state="completed"`、`result_bytes=7` 与对应 `result_sha256`（`60007b95…` 完整值由脚本用 SHA-256 计算核对）。
7. 若跨通道适配层把上面这些接口桥接到 96 的 `Store`，第 1、3、4、5、6 步依然必须全部成立——**不能因为底下用的是 96 就把 `/healthz` 变成 `ack` 信封、把 `/operator/tasks` 改成 `/task` 或在 `ack` 顶层塞 `rc`/`err`**。适配器必须在出口处把 96 的 `ResultRecord`/`Session`/`NextTask` 视图翻译成 D04 的响应 schema。

## 5. L3：DNS 与 HTTP 双通道同步交叉验证矩阵

只有 D04 原生 DNS 语义或接入了共享状态存储的 D04 DNS 适配器才能执行 L3。执行前先锁定适配器使用的 QNAME 语法并写进实验记录（D03 4.3 只规定 Base32/Base64url、≤63 字节标签、FQDN ≤253 字符、按信封 `seq`/`total` 分片与幂等，D04 §10.1 规定 TXT 下行与 RCODE 映射，未规定唯一前缀标签顺序）。本文示例采用如下显式语法做交叉验证，便于复现：

- 查询名结构：`<b32>.<part>.<sid-or-zero>.<kind>.<domain>`（例如 `kind` 为 `r` 表示 register 载荷、`b` 表示 beacon 信封、`s` 表示 result 信封分片；`<b32>` 为该段紧凑 JSON 字节或信封分片字节的小写无填充 Base32；若单个信封 JSON 超过 63 字符标签能容纳的长度，先把信封序列化字节切为多片 `<b32>`，用 `<part>` 标记 0 基段序并在该 QNAME 携带的分片信封 `seq`/`total` 中保持一致，接收端按 `<part>` 拼回字节解 JSON）。**这只是交叉验证适配器自选的、写明在测试夹具里的标签语法**，不要拿去查询未改动的 96 原生监听器（96 只认恰好 `<seq>.<session>` 两个前缀标签且 `<seq>` 解码后首字节为 0/2/3/4/8/9 等 96 枚举的 17 字节帧）。

所有 L3 用例共享一条前置原则：**DNS 和 HTTP 必须操作同一份权威存储（同一张 `sessions`/`tasks`/`results` 表或共享 Store）**。如果 DNS 进程用一份内存 map、HTTP 进程用另一份内存 map，跨通道用例全部没有意义。

| 编号 | 场景与操作顺序 | 预期结果（D04 语义） | 交叉核对证据 |
| --- | --- | --- | --- |
| L3-1 同 `implant_id` 跨通道同 `sid` | 先经 HTTP `POST <URI>/register`（`implant_id="imp-cross-1"`）拿 `sid1`；再经 DNS 发 D04 映射的 register JSON（同 `implant_id`）收 TXT 返回的 register 响应 JSON | 两次得到同一个 `sid`（`sid_dns == sid1`）；`GET <URI>/operator/sessions` 中该 `implant_id` 只出现一行，且 `interval`/`jitter` 被第二次注册更新 | DNS TXT 解码 JSON、HTTP `/operator/sessions` JSON、服务端 `sessions` 表行数 |
| L3-2 HTTP 入队 → DNS 取走 → HTTP 不再见 | HTTP `POST <URI>/operator/tasks` 入队任务拿 `tid`；植入侧改用 DNS 发 `beacon` 信封查询并收 TXT 分片重组出 `task` 信封；随后立刻在间隔满足后从 HTTP `POST <URI>/poll` 再取 | DNS 取回的 `task.tid` 等于 HTTP 入队 `tid`；任务状态转 `leased` 且 `attempts=1`；之后 HTTP `/poll` 返回 `204`（或下一个别的 `tid`，绝不重发该 `tid`） | DNS TXT 重组 JSON、HTTP poll 响应码、共享库 `tasks.attempts=1` |
| L3-3 DNS 取走 → HTTP 回传分片 | HTTP 入队 → DNS `/poll` 语义取走任务（得到 `sid`、`tid`）→ 改用 HTTP `POST <URI>/result` 发 `seq=0,total=2` 与 `seq=1,total=2` 两片 | 第一片 HTTP `202` ack `received_chunks=1`（任务转 `delivered`，不再受租约重投），第二片 `200` ack `task_state="completed"`；跨通道未产生第二份缓冲 | 操作端 `GET <URI>/operator/tasks/<tid>` 的 `state`/`result_sha256`、服务端 `result.complete` 日志 |
| L3-4 HTTP 取走 → DNS 回传分片 | HTTP `/poll` 领取任务 → DNS 查询名携带 `result` 信封第 0、1 片（Base32 JSON） | 第 0 片应答 TXT 解出 `ack` 信封 `data={"received_chunks":1,"total":2}`（等价 D04 202），第 1 片应答 TXT 解出 `data={"received":true,"task_state":"completed"}`（等价 200） | 逐包保存 TXT RDATA 原文并解码为 JSON 比对 |
| L3-5 DNS 重传幂等（模拟 UDP 重试） | 对 L3-4 的 `seq=0` 查询名**原样再发一次** DNS 查询（模拟 UDP 超时重传）再发 `seq=1` | `seq=0` 重传应答仍是 `received_chunks=1`（计数不变成 2），随后 `seq=1` 正常完成；全程同一 `tid` 只执行/入库一份结果 | 三次应答 TXT 对比 + `result_bytes`/`result_sha256` 与单次上传相同 |
| L3-6 冲突跨通道保留缓冲 | 第 1 片经 DNS 上传后，换用 HTTP `POST <URI>/result` 对同一 `(sid,tid)` 发 `seq=0` 但**不同载荷** | HTTP 返回 `409` + `error` 信封 `E_FRAG`（`rc=3`）；共享缓冲保留原第 1 片；随后 HTTP 补发合法 `seq=1` 能收齐并算出与“原始两片”一致的 `result_sha256` | HTTP 409 状态码、后续 200 完成及哈希比对 |
| L3-7 归属隔离跨通道 | 注册第二个会话 `sid2`（HTTP 或 DNS），用 `sid2` 对属于 `sid1` 的 `tid` 发 `/result` 结果（分别走 HTTP 与 DNS） | HTTP 返回 `401` + `WWW-Authenticate` + `err="E_PERM"`（`rc=4`）；D04 DNS 按 10.1 映射为 `REFUSED`（RCODE=5）或 TXT 中的 `error` 信封 `err="E_PERM"`；任务内容与状态不被泄露或改变 | HTTP 状态与 DNS RCODE/TXT 解码 `err` |
| L3-8 限速跨通道一致 | 连续在 `< poll_min_gap_s` 内分别从 HTTP 和 DNS 对同一 `sid` 发 `beacon` | HTTP 侧收到 `429` + `Retry-After`（`err="E_RATE_LIMIT"`），DNS 侧按 D04 10.1 收到空应答或 `REFUSED`（及 TXT `error` 信封 `E_RATE_LIMIT` 时 `err` 为准）；关键交叉断言：**任一侧的 429/拒绝都不更新 `last_poll_at`**，满间隔后另一侧第一次轮询必须正常放行 | HTTP `429` 头、DNS 应答 RCODE/TXT、间隔满后的正常取任务结果 |
| L3-9 下线/重启后会话与队列恢复（若后端持久） | 重启整个服务端（同时提供 HTTP 与 DNS 监听），重启后植入体沿用旧 `sid` 先走 DNS `beacon` 再走 HTTP `/poll` | 已完成的 `completed` 任务不重发；`leased` 未过期任务在 `lease_expires_at` 到期前不重复下发、到期后按 `max_attempts` 规则重投；同 `implant_id` 重注册仍得原 `sid` | 重启前后共享快照/数据库导出对比、两侧日志 `server` 启动记录 |
| L3-10 无任务与 `dns_idle` 不混淆 | D04 适配层无任务时发 `beacon` 查询 | 返回空 TXT 或 `NXDOMAIN`（`SERVFAIL` 视为服务端故障而非无任务）；适配器把 D04 响应回译给原生 96 客户端时，才映射为 96 的 `NXDOMAIN` 或 `dns_idle`（按 96 的 `msgPOLL` vs `msgNOP` 区分） | 抓包记录 DNS `Flags` 低 4 位 RCODE 值与 Answer 区段记录数 |

### L3 离线编码辅助校验（不碰网络的预检查）

在真正向适配器发查询之前，可以在本地用 Python 标准库离线验证测试夹具自身的 Base32 分片数学，避免把“夹具编码错了”误判成“服务端不兼容”。例如对一条紧凑 JSON 字节串 `b` 做无填充小写 Base32 编码：`base64.b32encode(b).decode("ascii").rstrip("=").lower()`；接收端解码时用 `base64.b32decode(s.upper() + "=" * ((8 - len(s) % 8) % 8))` 补回填充。离线自检只需断言两点：每个切分后的 `<b32>` 标签长度 ≤63（按整片切分时 ≤38 原始字节对应 ≤61 字符 Base32 标签，若加 `<part>.<sid>` 等其他前缀标签须把每个标签控制在 63 字符以内且整条 FQDN ≤253 字符）；`b"".join(各标签解码字节) == b`。这段夹具自检是纯本地字符串运算，不产生网络流量，可以把断言输出写进实验准备记录，但不能替代对服务端的真实查询验证。

## 6. 证据留存、判定规则与常见误判

要在隔离靶场把某条用例从 `文档核对` 升级为 `靶场实测`，每条用例至少保存四类原始证据：

1. 执行元数据：执行时间（UTC ISO 8601）、执行命令全文（把 `Authorization` 头或 `<AUTH_TOKEN>` 用 `***` 脱敏后再存证据文件）、被测二进制或源码文件的 SHA-256、监听配置（`<DNS_LISTEN_ADDR>`、`<DNS_DOMAIN>`、`<HTTP_PORT>`、`<URI>`、`<CHUNK_SIZE>`、`<DNS_TTL>`）。
2. 未裁剪输出：HTTP 客户端完整状态行与响应头/体（`curl -i` 输出存文件）、DNS 原始响应的 RCODE/Flags/Answer/Authority 区段记录、进程 stdout/stderr 与最终退出码（PowerShell 用 `$LASTEXITCODE` 立即读取，不要在中途插入其他命令覆盖）。
3. 服务端 JSONL 日志片段：按测试窗口 `ts` 或 `request_id` 过滤（96 日志字段见 96 第 1.7/配置节说明，事件含 `dns.started`、`http.started`、`dns.task_chunk`、`dns.result_chunk`、`http.task`、`http.result`、`dns.nxdomain`、`dns.truncated`、`dns.shutdown`、`http.result` 配对标记等）。注意 96 原生 `ResultRecord` 只记元数据与配对证据（`bytes`、`dns_reasm_bytes`、`completed_at`）而不保存任务/结果原文，因此核对结果内容一致性要用客户端收到的字节和哈希，不要去日志里找明文结果。
4. 流量侧旁证（可选增强）：Zeek `dns.log`（`query`、`qtype_name`、`rcode_name`、`answers`）与 `http.log`/`conn.log`，核对同一 `sid` 在 DNS 与 TCP 18443 两侧的时间邻近性与 IP 对端一致（都为回环或靶场私网 IP）。

常见误判清单：

- 把 96 原生 `POST /task` 的 `201` 当成 D04 入队语义完备的证明：96 入队后还要靠 `msgCLOSE` 确认与 300 秒会话 TTL 维护生命周期，没有 D04 `max_attempts` 自动重投。
- 把 96 的 `NXDOMAIN` 一律当成“会话不存在”：在 96 原生里，`msgPOLL` 队列空也返回 `NXDOMAIN`；只有对非 `lab.test` 后缀或 `<seq>`/`<session>` 标签格式非法的 `NXDOMAIN` 才是名字解析失败。D04 DNS 语义同样把 `NXDOMAIN` 列为无任务可选表达之一，客户端要结合 `msg` 类型或空 TXT 语义区分，不能把 RCODE=3 直接当作鉴权失败退出（权限/认证失败在 D04 DNS 用 `REFUSED` 或 `error` 信封）。
- 忽略 TTL 与递归缓存：D04 建议动态应答 TTL=0（96 默认 `<DNS_TTL>` 也是 0）。交叉验证脚本必须**直连权威监听地址**（本机 UDP socket 或 `Resolve-DnsName -Server 127.0.0.1 -Port ...`，注意 Windows PowerShell `Resolve-DnsName` 不支持非 53 端口参数时改用 Python UDP socket 直连指定端口），不要经过本机 DNS 客户端缓存或内网递归服务器，否则重复查询可能拿到缓存的旧 `task` 或缓存的 `NXDOMAIN`，造成“重复投递”假象。如果确实经过缓存，验证第一步应是确认响应 TTL 为 0 且每条 QNAME 唯一（随机查询名后缀标签或在受控配置内验证——注意 96 `parseQueryName` 只接受恰好两个前缀标签，加随机标签会变成三个标签而直接 `NXDOMAIN`）。
- 在 96 原生层测 D04 幂等：96 原生上行 `msgDataFromImplant` 对同偏移冲突分片的预期行为是“丢弃冲突片、保留缓冲、仍回 `dns_idle`”，不是报错——按这个预期写断言才算测对 96。

## 清理与回滚

1. 停止常驻 `dc2server` 或 D04 适配器进程（`Ctrl+C` 或发送 `SIGTERM`）：96 原生会先 `Shutdown(ctx)` 关 HTTPS 再关 DNS 并以退出码 `0` 结束（超时强关则为 `2`，见 96 退出码表）。`--selftest` 与 `--labcheck` 自行退出，不需手动停止。
2. 清理临时实验目录（**只在临时目录操作，不删知识库内文件**）：临时编译生成的 `dc2server`/`dc2server.exe`、`go.mod`/`go.sum`、运行时自动生成的 `./certs/` 自签证书与私钥、`./out/` 测试快照（若用了持久适配器）、以及实验日志 `./cskf.jsonl`。如需归档证据，先把日志与抓包复制到靶场证据目录并计算 SHA-256，再清理临时目录。
3. 清除 shell 中设置的 `CSKF_AUTH_TOKEN` 等环境变量并轮换实验令牌；恢复靶场 DNS 解析器配置（若临时改过系统 DNS 指向，测试完改回原值或恢复 DHCP 自动获取；本文建议直连回环 IP 不修改系统 DNS 设置，因此通常无系统 DNS 改动需要回滚）。

## 来源与许可

本文文字与测试步骤为本项目原创，采用 MIT 许可。规范与事实依据如下，写卡核对/取得日期为 2026-12-24：

- [自研DNS与HTTP混合C2服务端](自研DNS与HTTP混合C2服务端.md)（R-C2X-96，本仓库当前工作区版本，取得日期 2026-12-24，MIT）：第 2–8 项易错点、`Config`/`Session`/`Task`/`ResultRecord` 结构、17 字节 `dnsFrame` 与 `encodeSeqLabel`/`parseQueryName`（第 8 段代码块）、`msgNOP=0`/`msgINIT=2`/`msgPOLL=3`/`msgCLOSE=4`/`msgDataFromImplant=8`/`msgClear=9` 常量、`maxChunkSize=21` 与 63 字节标签限制、HTTP `POST /task`/`/result`/`GET /healthz` 处理逻辑、第 13–14 段 `--selftest` 与 `--labcheck` 的预期输出字符串、`sessionTTL` 300 秒、冲突丢分片仍回 `dns_idle` 分支及预期行为表。本文未修改该文件任何字节。
- [API契约](API契约.md)（R-C2X-D04，本仓库工作区版本，2026-12-24，MIT）：第 1.1、1.4–1.6 节路径、鉴权、错误信封与状态码映射，第 3–7 节 register/poll/result/operator 接口与分片规则，第 9.1–9.4 节 TLS 1.2+ 与证书校验要求，第 10 节“语义映射不声称与 Sliver 等线缆格式兼容”的声明及第 10.1 节 DNS 记录类型（下行 TXT）、Base32 编码、标签 63/域名 255 字节限制、空 TXT 或 NXDOMAIN 无任务、限流与错误 `RCODE`/`error` 信封映射。
- [协议与帧格式约定](../协议与帧格式约定.md)（R-C2X-D03，本仓库工作区版本，2026-12-24，MIT）：第 1 节 `<MAX_FRAME>`、`<MAX_CHUNK>` 与 `sid`/`tid` 格式，第 4.3 节 DNS Base32 无填充/小写、标签 ≤63 字节、FQDN ≤253 字符与“不得用 DNS 报文 ID 代替 `tid`”规则，第 5 节分片 `seq`/`total` 约束。
- [多会话并发与重启恢复](多会话并发与重启恢复.md)、[会话与令牌限流](会话与令牌限流.md)、[存储后端选型与一致性](存储后端选型与一致性.md)、[D04契约测试](D04契约测试.md)（本批补缺文档，2026-12-24，MIT）：提供实现 D04 HTTP 契约、租约与共享持久状态的被测基线及自动化断言脚本。
- RFC 1035（DNS 报文头、QNAME 标签与 RCODE 编码，https://www.rfc-editor.org/rfc/rfc1035）、RFC 4648 §6（Base32 `A–Z2–7` 字母表与填充，https://www.rfc-editor.org/rfc/rfc4648）、Go 1.22 `encoding/base32`、`golang.org/x/net` `dns/dnsmessage` 与 `net.Resolver` 文档（https://go.dev/doc/ 与 https://pkg.go.dev/golang.org/x/net/dns/dnsmessage ，BSD 许可文档引用，取得日期 2026-12-24）。RFC 版权归 IETF Trust 所有。
