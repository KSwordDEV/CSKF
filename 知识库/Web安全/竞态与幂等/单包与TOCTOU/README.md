# 单包攻击与 TOCTOU 竞态测试（R-AUDIT-06）

本页拆解三类并发/竞态问题：HTTP/2 单包并发（single-packet attack）与 HTTP/1.1 last-byte 同步的成立条件、限流与业务配额竞态，以及文件或权限检查中的 TOCTOU（time-of-check to time-of-use）窗口；重点在复现前提、失败分支和可审计记录，不针对真实第三方系统。

证据状态：**文档核对**。机制与条款来自 RFC 9113、OWASP CheatSheetSeries、OWASP WSTG 与库内已有竞态摘录的静态阅读；未运行并发工具、未启动靶场服务、未实测任何竞态命中。所有测试仅限已授权的隔离靶场或自建回环/私网环境（`127.0.0.1`、`10.0.0.0/8`、`172.16.0.0/12`、`192.168.0.0/16`、`192.0.2.0/24`、`lab.test`）。

## 1. 范围与占位符

- 覆盖：HTTP/2 多流并发与帧顺序；HTTP/1.1 last-byte 同步；业务不变量与配额竞态；文件/权限检查 TOCTOU；测试记录与检测观测。
- 不在范围：真实站点并发轰炸、拒绝服务、绕过真实计费/配额、对第三方系统做单包攻击、未授权文件系统提权。
- 占位符：`<TARGET_URL>`、`<TARGET_HOST>`、`<PORT>`、`<PATH>`、`<SESSION_ID>`、`<SHARED_FILE>`、`<ATTEMPT_ID>`、`<WINDOW_MS>`、`<CONCURRENCY_N>`。示例域名使用 `lab.test`。
- 相关入口：[Race Condition 摘录](../../漏洞机制与输入边界/Web漏洞载荷与边界示例/Race%20Condition/README.md)；本地阅读目录 `安全测试方法/本地阅读/HackTricks-Web专题/src/pentesting-web/business-logic-vulnerabilities.md` 含业务逻辑与竞态摘录（受 Git 忽略规则管理，不纳入公开导航链接）。
- 上游原文：[上游原文/README.md](上游原文/README.md)、[SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。

## 2. 机制与材料拆解

### 2.1 HTTP/2 单包并发与帧顺序

RFC 9113 第 5 节（[rfc9113.txt](上游原文/RFC9113/rfc9113.txt) 第 636-655 行）定义流与多路复用：

> A single HTTP/2 connection can contain multiple concurrently open streams, with either endpoint interleaving frames from multiple streams.
> The order in which frames are sent is significant. Recipients process frames in the order they are received. In particular, the order of HEADERS and DATA frames is semantically significant.

这给出单包攻击的协议基础：客户端可在同一条 HTTP/2 连接上并行打开多条请求流，把每条请求的最后一个关键字节（或带 `END_STREAM` 的帧）暂存后一起发送，使服务器在同一批读取中接收多个本应“先检查后写入”的请求。HTTP/1.1 下对应做法是跨多个连接暂存请求最后一字节再同步释放（last-byte synchronization），本地摘录 [Race Condition](../../漏洞机制与输入边界/Web漏洞载荷与边界示例/Race Condition/README.md) 的 “HTTP/1.1 Last-byte Synchronization” 与 “HTTP/2 Single-packet Attack” 两节列出该技术脉络。

**必须同时满足的复现前提**：

1. 服务端实际协商 HTTP/2（ALPN `h2`）或接受同源多连接并发；请求能被拆到最后一个字节/帧之前。
2. 受影响操作存在“读取—判断—写入”窗口，且多个请求会命中同一后端实例与同一共享状态；若前置负载均衡按连接/流做一致性哈希或轮询到不同实例，竞态窗口不成立。
3. 配额/业务检查不是单一原子操作；若数据库唯一约束、行锁、条件更新或网关原子计数器已生效，最终只应有一次副作用。
4. 测试使用隔离靶场自建账号与自建资源，且能通过应用日志、数据库影响行数、审计日志确认实际结果；不能只看两个 `200` 响应就判为成功。

**常见失败分支（应记入记录而不是隐去）**：

- 服务端按连接串行处理、单 worker 或存在全局锁，多个流被排队执行。
- 请求被网关限流/配额层提前拒绝（429/503/超时），未到达应用层。
- 各并发请求落到不同后端实例，共享存储未同步或未复用同一事务。
- 请求需要一次性 CSRF/会话校验，或模板/参数不同导致部分请求 4xx。
- 单包释放时间差仍大于应用窗口（事件循环调度、TLS 分片、代理改写、Nagle/拥塞控制），仅得到串行结果。
- 应用虽接受多个请求，但副作用由幂等键/唯一索引合并，响应均为 200 而实际只执行一次。

### 2.2 限流与业务配额竞态

OWASP CheatSheet（[Business_Logic_Security_Cheat_Sheet.md](上游原文/CheatSheetSeries/Business_Logic_Security_Cheat_Sheet.md) 第 88-111 行）把竞态根因写成：

> Any operation that reads a value, makes a decision, and then writes a value is a potential race condition. If two requests can run at the same time, they can both read the old value, both decide the same thing, and both write.
> Each of these is a race condition waiting to happen unless the check and the act are inside a single atomic operation.

同文第 105-111 行给出修复方向：`SERIALIZABLE` 事务隔离、`SELECT ... FOR UPDATE` 行锁、带谓词的 `UPDATE ... WHERE balance >= amount` 并检查受影响行数；第 113-119 行要求外部副作用使用幂等键并限制键的作用域、参数绑定与保留窗口。WSTG-BUSL-05（[05-Test_Number_of_Times_a_Function_Can_Be_Used_Limits.md](上游原文/WSTG-v4.2/05-Test_Number_of_Times_a_Function_Can_Be_Used_Limits.md) 第 7-22 行）将“优惠券重复使用、功能调用超过允许次数”列为业务限制测试对象；WSTG-BUSL-04（[04-Test_for_Process_Timing.md](上游原文/WSTG-v4.2/04-Test_for_Process_Timing.md) 第 28-32 行）则提示“占位/报价在超时前不释放或超时后仍有效”的时间窗口问题。

对检测与测试而言，要区分两类计数：**入口速率限制**（每 IP/每会话单位时间请求数）与**业务唯一性约束**（每优惠券、每订单、每资源只能成功一次）。限流层能降低窗口被命中的概率，但不能替代数据库层的原子唯一性；反过来，原子唯一约束也不会自动阻止高频探测与资源消耗。

### 2.3 TOCTOU 文件/权限检查窗口

OWASP CheatSheet（[Path_Traversal_Prevention_Cheat_Sheet.md](上游原文/CheatSheetSeries/Path_Traversal_Prevention_Cheat_Sheet.md) 第 96-104 行）指出，基于路径字符串的检查不覆盖目录内已存在或运行时创建的符号链接，即使先解析链接也仍留有 TOCTOU 窗口：

> A check on the path string doesn't account for symbolic links that exist, or are created, inside the base directory. Resolving links before the check helps, but leaves a time-of-check to time-of-use (TOCTOU) race: an attacker who can write to the directory can replace a component with a link after the check and before the file is opened ...

同文的修复方向包括：不信任的用户不得在应用按路径读写的目录内创建文件或链接；优先使用在打开时同时强制限制的 API（如 Go `os.Root` 或 Linux 5.6+ 的 `openat2` + `RESOLVE_BENEATH`）；应用以最小文件系统权限运行。考虑“权限检查”时同理：先 `stat`/`access` 检查再 `open`、先检查属主再 `chmod`、可预测临时文件名先写后改权限，都会产生检查与使用之间的对象替换窗口。核对时应以本地内核/发行版手册确认具体 errno 与 API 语义（例如 `O_NOFOLLOW` 与 `RESOLVE_BENEATH` 的拒绝行为）。

### 2.4 复现环境与观测条件

- 测试目标部署在 `127.0.0.1:<PORT>` 或授权私网靶机，应用与数据库日志可读；测试前记录版本、拓扑、单实例/多实例、连接复用与超时配置。
- 并发前先做串行基线：同一 `<PATH>` 串行 `<CONCURRENCY_N>` 次，确认预期只允许一次副作用；再增加并发与单包同步，对比副作用计数。
- 记录 `<ATTEMPT_ID>`、请求时间窗、实际后端实例、响应状态码列表、业务表影响行数与唯一约束错误；若任一环节缺失，将结果记为“条件不满足/未复现”，不得推测漏洞成立。
- 文件 TOCTOU 测试只在自建目录（如 `127.0.0.1` 容器内的 `/tmp/cskf-lab/`）进行，不修改系统目录或真实服务文件。

## 3. 检测观测与核对清单

### 3.1 日志与事件字段

| 观测面 | 关键字段 | 判读方向 |
| --- | --- | --- |
| 代理/访问日志 | `ts`、`request_id`、`connection_id`、`http_version`、`method`、`uri`、`status`、`upstream_addr`、`request_time` | 同一连接短时间多请求/多流、同一资源并发请求；子毫秒级时间聚集只作线索 |
| 应用审计/业务日志 | `account_id`、`operation`、`resource_id`、`idempotency_key`、`before_state`、`after_state`、`affected_rows`、`result`、`error_code` | 判断业务不变量是否被破坏；`affected_rows=0` 与成功响应需交叉核对 |
| 数据库/存储日志 | 唯一约束冲突、死锁/序列化失败、事务重试、更新条件、影响行数 | 区分“原子拒绝”与“竞态成功”；记录失败也是证据 |
| 网关/限流指标 | `rate_limit_key`、窗口内计数、`over_limit`、重置时间、后端实例标签 | 识别入口限流是否生效、是否被多实例拆分 |
| 文件/权限审计 | 系统调用名（`openat`/`openat2`/`statx`/`rename`/`link`/`symlink`/`chmod` 等）、`path`、`inode`、`uid/euid`、`flags`、`success`、`exit`、`comm` | 检查与使用之间路径 inode/类型变化、符号链接创建与打开重叠；具体审计事件 ID 写卡时核对 |
| 故障注入/应用日志 | 执行耗时、重试次数、锁等待、超时、回滚标记 | 证明并发窗口与串行化条件；不把延迟差异当唯一证据 |

### 3.2 复现测试记录模板

| 字段 | 记录内容 |
| --- | --- |
| `<ATTEMPT_ID>` | 测试编号、日期、环境版本、单实例/多实例拓扑 |
| 目标与前置 | `<TARGET_URL>` / `<PATH>`、协商协议（`h2`/`http/1.1`）、认证测试账号占位、是否同一后端 |
| 并发参数 | `<CONCURRENCY_N>`、发送方式（按序/并发/单包或 last-byte）、`<WINDOW_MS>`、连接数 |
| 观察结果 | 状态码分布、业务影响计数、`affected_rows`、唯一约束/锁错误、实际执行次数 |
| 结论分支 | `serialized` / `idempotent_rejected` / `gateway_limited` / `no_shared_state` / `partial_success` / `as_expected` |
| 失败原因 | 未命中窗口的原因（排队、分离实例、时间差过大、校验失败等）与可复现次数 |
| 复验动作 | 修复后的原子约束、回归断言与再次测试结果 |

### 3.3 检测判据与误报边界

- **可疑信号**：同一账号/会话在极短时间窗对同一业务资源发起多次相同请求；多个请求均返回成功但资源只应消费一次；`UPDATE ... WHERE` 影响行数与成功响应不匹配；同一路径在短时间出现检查后 inode 变化或符号链接替换。
- **误报边界**：浏览器对静态资源的并行 HTTP/2 请求、客户端重试、负载测试、队列批量消费、防病毒/索引器并发扫描文件、合法包管理的符号链接、应用正常的幂等重试都会产生类似形态；必须结合业务不变量、会话/账号隔离、后端实例和副作用记录判定。
- ATT&CK 映射：不凭并发形态直接填 Technique ID，**写卡时核对**。

### 3.4 核对清单

- [ ] 先验证业务不变量与唯一约束，再设计并发用例；只在授权隔离靶场执行，使用自建账号与资源。
- [ ] 确认协议协商、连接复用、后端实例归属与共享存储；记录多实例/队列导致的失败分支。
- [ ] HTTP/2 场景核对应用是否真正并发执行，以及单包/同批请求是否被网关或 TLS 分片拆分。
- [ ] 限流与配额检查是否原子化（唯一索引、条件更新、行锁、事务隔离、原子计数器），并检查外部副作用是否使用幂等键。
- [ ] 文件与权限检查使用沙箱目录/容器；核对 `openat2`、`RESOLVE_BENEATH`、`O_NOFOLLOW`、`fstat`/fd 校验等版本与 errno 行为。
- [ ] 检查记录包含成功与失败两类结果；任何“未复现”都写明缺失前提，不用单次时间差下结论。
- [ ] 审计日志保留操作者、资源、结果和时间；不记录 `<SESSION_ID>` 等敏感值。

## 4. 来源与许可

- 上游原文：OWASP CheatSheetSeries（<https://github.com/OWASP/CheatSheetSeries>，固定提交 `43afc3e61edbd454d7ac72597a95602bd13d16f0`，取得日期 2026-12-24，CC BY-SA 4.0，见 [LICENSE.md](上游原文/CheatSheetSeries/LICENSE.md)）；OWASP WSTG（<https://github.com/OWASP/wstg>，标签 `v4.2`，提交 `dd33419e10edb22b78d89325a6c2aad9f184e3a2`，取得日期 2026-12-24，CC BY-SA 4.0，见 [WSTG LICENSE](上游原文/WSTG-v4.2/LICENSE)）；RFC 9113（<https://www.rfc-editor.org/rfc/rfc9113.txt>，2022 年 6 月，取得日期 2026-12-24）。上游为非 MIT 许可，**独立归档，不并入自写 MIT 内容**；详见 [上游原文/README.md](上游原文/README.md) 与 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。
- 自写部分：本库原创，MIT 许可；证据状态为**文档核对**，未执行验证。适用条件：仅用于已授权隔离靶场、代码审计和防御检测设计。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)

<!-- kb-navigation:end -->
