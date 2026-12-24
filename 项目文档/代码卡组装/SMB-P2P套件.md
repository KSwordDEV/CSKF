# SMB P2P 套件组装配方（R-C2X-D22）

配方编号：R-C2X-D22（D 文档编号续在现有最大编号 D20 之后；D01–D20 清单见 [RED-C2X-HANDOFF.md](../../RED-C2X-HANDOFF.md)「配套文档与组装任务」）。配方登记：已登记在同文件「组装配方总表」的「SMB P2P 套件」行。姊妹配方：[纯 DNS C2 套件](纯DNS-C2套件.md)（D21）、[供应链投递演示包](供应链投递演示包.md)（D23）。

证据状态：**文档核对**（核对日期 2026-12-24）。本文逐张核对了卡 07 与卡 64 的卡头、命令行参数、SDDL/帧处理源码、构建命令、退出码与「预期行为与失败分支」，并核对了 D03 帧格式、D16 管道事件映射与 D17 靶场规范。未在本机编译 07/64，未在 Windows 双机 SMB 环境运行本配方或采集实机 Sysmon/安全日志，不把任何卡内示例 JSONL 或本表预期写成 `靶场实测`。

## 1. 目标、适用范围与安全边界

### 1.1 目标

用库内已有的两张命名管道代码卡——[命名管道P2P.md](../../知识库/网络流量/控制通道与远程任务/代码卡/channel/命名管道P2P.md)（R-C2X-07）与 [SMB命名管道远程通道.md](../../知识库/网络流量/控制通道与远程任务/代码卡/transport/SMB命名管道远程通道.md)（R-C2X-64）——组装可从零复现的 SMB/命名管道 P2P 验证套件：

1. **本机命名管道回环**（07↔07）：验证默认拒绝远程客户端（`PIPE_REJECT_REMOTE_CLIENTS`）、单实例唯一性与多会话顺序回显。
2. **本机与 SMB 远程管道访问控制**（64↔64）：验证受保护 DACL（`D:P`、显式拒绝匿名）、`<ALLOWED_SID>` 令牌 User SID 白名单、`SECURITY_SQOS_PRESENT` 下的模拟与 `RevertToSelf`、单帧 4 字节长度前缀回显。
3. **跨机 SMB（445/TCP、`IPC$`）P2P 通信**：在隔离私网两台 Windows VM 之间跑通 07（`--allow-remote`）与 64 的远程客户端连接，并核对 Sysmon 17/18 与安全日志 4624/5140（及启用审核后的 5145）。
4. **把不兼容处写成预期失败断言**：07 与 64 虽共用 `4 字节大端 N + 载荷` 的帧外壳，但应答语义不同（07 原样回显 vs 64 固定回 `{"status":"ok",...}`），跨卡配对客户端会按卡内校验逻辑失败退出，本文将其作为负向断言而不是假闭环。

### 1.2 适用范围

- 平台：Windows 10 22H2 / Windows 11 x64（64 为单文件双模式 C++17；07 为 C++17 MSVC x64）。依赖 MSVC 19.3x（VS 2022 17.x x64 工具集）与 Windows SDK 10.0.22621，无第三方库依赖。
- 网络：本机命名管道（`<HOST>` = `.`）走 NPFS 不经网卡；本机 SMB 回环（`<HOST>` = `localhost`）或跨机隔离私网走 TCP 445 `IPC$`。本配方只使用现代 SMB 2/3 的 445/TCP，**不启用 SMBv1、NetBIOS 139 或匿名来宾访问**。
- 权限：普通用户可建本机 07 管道并连接；64 服务端卡头要求**管理员权限**建管道与模拟查询（本配方按卡头在管理员 PowerShell 运行 64 服务端），64 客户端为普通用户权限（本机验证时也可与管理员服务端同账号运行）。跨机 SMB 需要目标机有效登录凭据，**不写明文密码到命令行或配置文件**。

### 1.3 安全边界与禁止项

1. **只在授权隔离靶场使用**：不扫描内网命名管道、不对第三方主机或服务爆破 SMB 凭据、不安装服务、不写注册表持久化、不写计划任务、不修改既有系统命名管道（如 `lsass`、`srvsvc`、`winreg`）的 ACL。
2. **只用自己的管道名**：本配方管道名固定用带实验前缀的 `cskf-lab-pipe07`、`cskf-lab-pipe64`（或统一 `<PIPE_NAME>` = `cskf-lab-pipe`），只允许字符 `[A-Za-z0-9._-]`、长度 1–247，不用 `.`/`..`、空格或反斜杠。
3. **不关闭安全监控**：不为让远程 SMB 成功去关闭 Windows 防火墙、关闭 SMB 签名策略、开启来宾账户（Guest）或清空安全日志（**不执行 `wevtutil cl`**）。跨机防火墙按需新增一条**精确限定源 IP 与 TCP 445** 的实验入站规则，并在清理时按名称删除；防火墙与审核策略改动前先导出备份。
4. **07 远程开关最小开启时间**：07 默认带 `PIPE_REJECT_REMOTE_CLIENTS` 拒绝远程连接，只在跨机远程负向/正向测试的短窗口内对指定管道显式加 `--allow-remote`（此时 07 卡会把管道 SDDL 放宽给 Authenticated Users），测完立即停止进程。日常本机实验保持默认不加 `--allow-remote`。

## 2. 拓扑、帧与协议对接矩阵

### 2.1 拓扑与组件

```text
本机阶段 A（单 VM、无网卡流量）：
  07 client (命名管道P2P.exe --client)  ── \\.\pipe\cskf-lab-pipe07 ──▶  07 server (--server)
      ◀──────────────── 4B 大端 N + 原样回显载荷（字节模式 PIPE_TYPE_BYTE）────────────────┘

本机阶段 B（单 VM、NPFS 本地命名管道）：
  64 client (--client --host .) ── \\.\pipe\cskf-lab-pipe64 ──▶ 64 server (--server，管理员)
      ◀──────── 4B N + 固定 {"status":"ok","pipe":...} 响应 ────────┘
      （服务端：CreateNamedPipeW → ConnectNamedPipe → ImpersonateNamedPipeClient → 校验 SID → RevertToSelf）

本机 SMB 回环阶段 C（单 VM、经过 SMB 重定向器 TCP 445 与 IPC$）：
  64 client (--client --host localhost) ── \\localhost\pipe\cskf-lab-pipe64 ──▶ 64 server（同上）
  注：卡 64 记录部分 Windows 构建对 \\127.0.0.1\pipe\... 返回 ERROR_INVALID_PARAMETER(87)，故本机回环用 localhost 或主机名。

跨机阶段 D（两台隔离 Windows VM：Client 与 Server 在同一私网 <PEER_IP>/<TARGET_IP>）：
  分支 D1（64↔64，主跨机基线）：Client:64 client ── TCP 445 \\<HOST>\pipe\cskf-lab-pipe64 ──▶ Server:64 server
  分支 D2（07↔07，远程回显对照）：Server:07 server --allow-remote；Client:07 client --server-name <SERVER_HOST>
  服务端系统观测：Sysmon 17（CreatePipe）/18（ConnectPipe，客户端侧亦产生）、安全日志 4624(LogonType 3)、5140(IPC$)、
                 可选 5145(Detailed File Share 开启时，目标 pipe\<PIPE_NAME>)；客户端网络观测 Sysmon 3 到 445。
```

### 2.2 帧、权限与载荷兼容性矩阵（组装前必读）

| 对比维度 | R-C2X-07（命名管道 P2P） | R-C2X-64（SMB 命名管道远程通道） | 跨卡直接拼接结论 |
| --- | --- | --- | --- |
| 源码文件名 / 输出 EXE | `命名管道P2P.cpp` → `命名管道P2P.exe` | `SMB命名管道远程通道.cpp` → `SMB命名管道远程通道.exe` | 分目录编译，避免混淆同名 EXE 或参数集 |
| 离线 `--selftest` | **没有该选项**：误传 `--selftest` 会按未知参数退出 1（`E_ARG`） | 有：`--server --selftest` 与 `--client --selftest` 只读校验配置与 SDDL，退出 0，不建管道 | 07 预检只用 `--help`（退出 0）+ 最小 1 会话本机回显，不能照抄 64 的 `--selftest` 命令 |
| 帧外壳 | `4 字节大端 N + N 字节载荷`，`0 < N <= <MAX_FRAME>`（默认 1048576） | 相同：`4B N + N B`，默认 `<MAX_FRAME>` 同为 1048576 | 外层长度前缀一致 |
| 管道模式 | 固定 `PIPE_TYPE_BYTE | PIPE_READMODE_BYTE` | 默认字节模式；加 `--message-mode` 才切 `PIPE_TYPE_MESSAGE`（客户端始终把 `4B+载荷` 一次写出） | 与 07 搭配或交叉测试时 **64 不要加 `--message-mode`**（只用各自默认字节模式做配对验证） |
| 服务端应答 | **原样回显**客户端收到的载荷 | **固定应答**：`{"status":"ok","pipe":"<PIPE_NAME>",...}`（不回显请求内容） | 见下面两行互测结论 |
| 客户端校验 | 把读回载荷与发送载荷**逐字节比较**，不一致抛 `echo reply mismatch` → 退出 3（`E_VERIFY`） | 在响应串里查找子串 `"status":"ok"`，找不到抛 `response missing status ok` → 退出 3（`E_VERIFY`） | **07 client → 64 server**：响应是固定 JSON 非原样 → 07 客户端退出 3；**64 client → 07 server**：07 原样回显的 `{"demo":"smb-pipe",...}` 不含 `"status":"ok"` → 64 客户端退出 3。两者只能各自同卡配对做正向闭环 |
| 默认负载 | `{"demo":"named-pipe","seq":{seq}}`（可用 `--payload` 覆盖） | `{"demo":"smb-pipe","host":"...","pipe":"...","round":N}`（由 `buildDemoFrame` 固定生成，客户端无 `--payload` 参数） | 若把一条不含 `"status":"ok"` 的自定义 D03 JSON 用 64 客户端发送，64 客户端校验仍取决于服务端回包，07 回显不保证含该子串 |
| 远程拒绝与 SDDL | 默认 SDDL 只授 SYSTEM、Administrators 与所有者，且带 `PIPE_REJECT_REMOTE_CLIENTS`；只有显式 `--allow-remote` 才接受远程客户端并授 Authenticated Users | 服务端**不设置** `PIPE_REJECT_REMOTE_CLIENTS`，允许本地与 SMB 连接；SDDL 模板 `D:P(D;;GA;;;AN)(A;;GA;;;<ALLOWED_SID>)`（受保护 DACL、拒匿名、只给白名单 SID 授权） | 07 跨机必须服务端加 `--allow-remote`；64 跨机不需要额外开关，但必须给对 `<ALLOWED_SID>` 并完成 SMB `IPC$` 认证 |
| 客户端 SQOS | 常规 `CreateFileW` | 默认带 `SECURITY_SQOS_PRESENT | SECURITY_IDENTIFICATION`（`--no-sqos` 可关） | `--no-sqos` 在 64 上**不会导致鉴权失败**：源码中 `GetNamedPipeClientProcessId` 失败只记 WARN `client.pid` 并置 `client_pid=0`，只要 SID 匹配仍正常完成往返。断言时不要把 `--no-sqos` 写成「必拒绝」 |
| 多实例与服务端重连模型 | 单实例句柄循环 `DisconnectNamedPipe` 后再 `ConnectNamedPipe`（同一管道实例顺序服务多会话）；建管道带 `FILE_FLAG_FIRST_PIPE_INSTANCE` | 每轮会话结束 `CloseHandle`，下轮重新 `CreateNamedPipeW`（`PIPE_UNLIMITED_INSTANCES` 上限但循环每次建 1 个实例，首轮带 `FILE_FLAG_FIRST_PIPE_INSTANCE`） | 同名服务端同时只能有一个成功建管道：重复启动同名服务端触发 `ERROR_ACCESS_DENIED` → 退出 4（`E_PERM`） |
| 任务信封 / 命令执行 | 只回显载荷；D03 JSON 信封可放进载荷传输但服务端不解析，不接 D04 | 只回显固定演示响应；不解析 D03、不实现 D04 `/register`/`/poll`/`/result` | 两者都是 P2P 传输与访问控制验证骨架，**不是**开箱即用的 C2 命令下发服务端 |

## 3. 卡清单与缺口清单

### 3.1 按组装顺序的库内卡与文档清单

| 顺序 | 编号与库内相对链接 | 语言 / 依赖与版本 | 本配方中的装配职责 | 权限前提 | 必选 / 可选 | 证据状态 |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | [公共约定](公共约定.md)（D02）、[协议与帧格式约定](../../知识库/网络流量/控制通道与远程任务/代码卡/协议与帧格式约定.md)（D03） | Markdown 契约 | 4 字节大端长度前缀帧（D03 §2、§4.2 命名管道默认 `length-prefix`）、JSON Lines 字段、退出码 0–4 与错误短码 | 只读 | 必选契约 | 文档核对 |
| 1 | [命名管道P2P.md](../../知识库/网络流量/控制通道与远程任务/代码卡/channel/命名管道P2P.md)（R-C2X-07） | C++17 MSVC 19.3x、SDK 10.0.22621、`kernel32.lib`/`advapi32.lib` | 本机字节管道默认拒绝远程基线、多会话顺序回显、跨机 `--allow-remote` 远程回显 | 本机普通用户；服务端管理员可授权更宽 ACL 非必需，跨机服务端本机普通用户即可建带 Authenticated Users ACE 的管道（SMB 认证另需 IPC$ 凭据） | **必选** | 文档核对 |
| 2 | [SMB命名管道远程通道.md](../../知识库/网络流量/控制通道与远程任务/代码卡/transport/SMB命名管道远程通道.md)（R-C2X-64） | C++17 MSVC 19.3x、`advapi32.lib`/`kernel32.lib` | DACL/SID 白名单、`SECURITY_SQOS_PRESENT` 与模拟身份核对、本机回环与 SMB UNC（本机 `localhost` / 跨机 `<TARGET_IP>`）访问 | 服务端管理员；客户端普通用户 | **必选** | 文档核对 |
| 3 | [检测映射-主机与内存](../../知识库/检测响应/免杀与终端规避/代码卡/检测映射-主机与内存.md)（D16）、[检测映射-C2网络](../../知识库/检测响应/免杀与终端规避/代码卡/检测映射-C2网络.md)（D15）、[隔离靶场与证据规范](隔离靶场与证据规范.md)（D17） | Markdown 参考 | Sysmon 17/18 `PipeEvent` XML 过滤片段、安全日志 4624/5140/5145 与 SMB 网络侧字段、证据保存与脱敏 | 只读参考 | 必选参考 | 文档核对 |
| 4 | [命令执行与管道捕获.md](../../知识库/网络流量/控制通道与远程任务/代码卡/implant/命令执行与管道捕获.md)（R-C2X-130）、[内嵌SOCKS5代理.md](../../知识库/网络流量/控制通道与远程任务/代码卡/implant/内嵌SOCKS5代理.md)（R-C2X-137）、[SOCKS5中继握手与转发.md](../../知识库/网络流量/控制通道与远程任务/代码卡/代理链/SOCKS5中继握手与转发.md)（R-C2X-108） | 各自代码卡 | 仅作「命名管道之后如何接任务或转发」的下游机制参考阅读，不在本配方内直接连线运行 | 只读参考 | 可选阅读 | 文档核对 |

### 3.2 缺口清单（库内未交付对应卡，明确标注、不编造链接）

| 缺口编号 | 缺失的卡 / 组件能力 | 为什么现有卡不能替代 | 本配方的处理 |
| --- | --- | --- | --- |
| G-SMB-1 | **多跳 SMB P2P 中继 / link 转发器卡**：在跳板 A 上监听本地/管道连接并把字节流原样桥接到内层 B 的命名管道（类似 C2 框架的 SMB pivot listener/link） | 07 与 64 的 server 只做回显或固定应答，client 只做一问一答后关闭；没有任何一张卡把「管道收到的帧」转发到另一根管道 | 本配方的 P2P 指「点对点双端通信与访问控制」验证；多级 SMB 中继列为缺口，不用两个客户端手工互拷输出冒充自动中继 |
| G-SMB-2 | **管道 ↔ D03 任务信封桥接卡**（管道服务端解析 D03 `beacon`/`task` 并回传 `result`/`ack`） | 07 服务端只原样回显、64 服务端固定回 `{"status":"ok"}`；两者都不维护任务队列、租约或 `<AUTH_TOKEN>` | 本配方验收管道帧与访问控制，不断言 D04 会话任务闭环 |
| G-SMB-3 | **管道传输接入真实任务执行模块的整合卡**（把 07 `serve_session()` 回显段替换为 129/130 任务路由与执行，并统一 129 的 16 字节二进制信封与 D03 差异） | 129 使用自有二进制信封（与 D03 不一致已在 RED-C2X-HANDOFF 记录），130 只负责管道捕获子进程输出，不会自己连接 SMB 管道 | 列为后续改造缺口；本配方只运行卡自带的无害演示 JSON 载荷，不执行系统命令 |
| G-SMB-4 | **SOCKS5 over SMB 命名管道桥接卡**（把 TCP SOCKS5 连接流封装进 SMB 管道帧并在对端还原为 TCP 连接） | 137 内嵌 SOCKS5 与 108 SOCKS5 中继讲的是 SOCKS5 TCP 协议字节流；07/64 是离散 4B 长度前缀帧且每次 client 结束即断开，两者没有现成流式 TCP-over-pipe 适配器 | 明确列为缺口，不在必选配方里强接 137/108；若教学展示桥接，须另写显式适配器并单独做背压与半关闭测试 |

## 4. 装配前置与占位符取值

### 4.1 隔离网络、系统与遥测前置

1. **网络隔离**：跨机阶段两台 Windows VM 接同一「仅主机/内部网络」虚拟交换机，网卡配置隔离私网地址（示例：`192.168.56.10` 作为 Client，`<TARGET_IP>` = `192.168.56.20` 作为 Server，均为私网示例，可用 `<TARGET_IP>` 替换；主机名可用 `CSKF-SRV-LAB` 等虚构测试名，勿写真实域内主机名）。不需要外网与默认网关；DNS 解析目标主机名不可靠时，命令行直接用私网 IPv4 `<TARGET_IP>` 即可（`CreateFileW` 走 UNC IP 或 `net use` IP 均支持 NTLM 认证）。
2. **时间同步**：两台 VM 开启 Hyper-V/VMware 时间同步（或统一离线校时），保证 UTC 时间差 <1 秒，便于把客户端 Sysmon 18、服务端 Sysmon 17 与安全日志 4624/5140 对齐；按 D17 记录时钟偏差。
3. **SMB 服务检查（只读）**：确认服务端 `LanmanServer`（Server 服务）正在运行、`445` 在监听，SMB 服务状态命令如下。不需要也不允许启动 SMBv1：

```powershell
# 校验：服务端只读检查（PowerShell 管理员窗口）
Get-Service LanmanServer, LanmanWorkstation | Format-Table Name, Status, StartType
Get-NetTCPConnection -LocalPort 445 -State Listen -ErrorAction SilentlyContinue | Format-Table LocalAddress, LocalPort, OwningProcess
Get-SmbServerConfiguration | Select-Object EnableSMB1Protocol, EnableSMB2Protocol, RequireSecuritySignature, EnableSecuritySignature
```

4. **Sysmon 17/18 配置（先备份，后修改，最后恢复）**：按 D17 记录，精简采集配置常未默认包含 `PipeEvent`（事件 17/18）。若靶机**已安装** Sysmon，先用 `sysmon64.exe -c` 导出原配置（例如 `sysmon_config_before.xml`）并记录哈希；再基于原配置在 `<EventFiltering>` 内合并下面 `<PipeEvent>` 规则组（与 D16 §3.5 的示例片段一致，覆盖本配方所有 `cskf-lab-*` 管道名），保存为 UTF-8 无 BOM `sysmon_pipe_lab.xml` 后热更新，**不要不备份就覆盖原配置**；若靶机未安装 Sysmon，在一次性隔离 VM 安装时随 `-accepteula` 带上合并后的配置，清理时卸载本次新装的 Sysmon（仅本次新装场景卸载，不卸载别人预装的监控）。

```xml
<!-- 片段示意：合并进现有 Sysmon XML 的 <EventFiltering> 节点内，不要单独当作完整 XML 文件 -->
<PipeEvent onmatch="include">
  <PipeName condition="contains">cskf-lab</PipeName>
</PipeEvent>
```

```powershell
# 校验/热更新：管理员 PowerShell；假设 sysmon64.exe 已在 PATH 且原配置已备份为 sysmon_config_before.xml
& sysmon64.exe -c   # 先单独运行一次导出并人工核对非空；正式保存用：& sysmon64.exe -c > sysmon_config_before.xml
# 合并 XML 时用 PowerShell XML 解析器或人工插入上面的 PipeEvent 块，避免破坏命名空间（Sysmon schema 根节点属性保持原样）
[xml]$cfg = Get-Content -Raw .\sysmon_pipe_lab.xml
$ns = New-Object System.Xml.XmlNamespaceManager($cfg.NameTable)
$ns.AddNamespace('s', 'http://schemas.microsoft.com/sysmon/2010/evildesc')  # 命名空间 URI 以原 XML 根节点实际 xmlns 为准
# 应用配置并复核版本/规则
& sysmon64.exe -c .\sysmon_pipe_lab.xml
& sysmon64.exe -c > .\sysmon_after_apply.xml
```

注意：Sysmon XML 根命名空间通常为 `http://schemas.microsoft.com/sysmon/2010/evildesc`，若热更新报 schema 错误（例如把片段单独当成完整 XML 或根节点命名空间写错），`sysmon64.exe -c` 会拒绝且不改原配置，核对根节点 `xmlns` 与 `schemaversion` 后再试，不要跳过校验强装。清理时**恢复原配置**：`& sysmon64.exe -c .\sysmon_config_before.xml`（仅当本实验热更新过配置）；若 Sysmon 是本次新安装，执行 `& sysmon64.exe -u` 卸载并核对服务与驱动消失（按 D17 说明处理常规卸载受阻情形，仍只在一次性隔离 VM 操作）。

5. **安全日志审核策略（跨机 5140/5145 需要，用 auditpol 备份/恢复最稳）**：5140 属「文件共享（File Share）」审核，5145 属「详细文件共享（Detailed File Share）」审核（默认多数 Windows 未开启 Detailed File Share），4624 属「登录（Logon）」审核。为避免中英文系统子类别名差异，备份与恢复用 `auditpol /backup`、`auditpol /restore`（CSV 文件级整体还原），开启子类别用官方固定 GUID：

| 子类别 | GUID（稳定不受语言影响） | 对应事件 ID |
| --- | --- | --- |
| Logon | `{0CCE9215-69AE-11D9-BED3-505054503030}` | 4624（成功/失败按参数，下面开 Success） |
| File Share | `{0CCE9224-69AE-11D9-BED3-505054503030}` | 5140（访问 `IPC$` 共享） |
| Detailed File Share | `{0CCE9225-69AE-11D9-BED3-505054503030}` | 5145（细化到 `pipe\<PIPE_NAME>` 目标） |

```powershell
# 备份与应用：服务端 VM 管理员 PowerShell 执行（只开启 Success 审核，不改失败策略与对象级 SACL）
auditpol /backup /file:C:\cskf-lab\smb\logs\auditpol_before.csv
auditpol /set /subcategory:"{0CCE9215-69AE-11D9-BED3-505054503030}" /success:enable
auditpol /set /subcategory:"{0CCE9224-69AE-11D9-BED3-505054503030}" /success:enable
auditpol /set /subcategory:"{0CCE9225-69AE-11D9-BED3-505054503030}" /success:enable
# 复验当前生效值（只读）
auditpol /get /subcategory:* /v | Select-String -Pattern '0CCE9215|0CCE9224|0CCE9225'
```

6. **跨机防火墙规则（按需、精确限定）**：若隔离私网 Windows 防火墙拦截入站 TCP 445，只在服务端新增一条允许来自 `<PEER_IP>`（客户端私网 IP）的 TCP 445 入站规则，使用独立显示名 `CSKF-Lab-SMB-445`，不改内置规则的启用状态，结束后用 `Remove-NetFirewallRule -DisplayName 'CSKF-Lab-SMB-445'` 删除。

7. **虚拟机快照**：两台 VM 在开始实验前都创建干净快照 `<SNAPSHOT_NAME>`（例如 `cskf-pre-smb-baseline`），用于最后的兜底恢复。

### 4.2 占位符与变量取值表

| 占位符 | 本配方取值 | 说明与对应参数 |
| --- | --- | --- |
| `<PIPE_NAME>`（07 用） | `cskf-lab-pipe07` | 07 `--pipe-name` / JSON `pipe_name` / `CSKF_PIPE_NAME`；`[A-Za-z0-9._-]`，1–247 字符 |
| `<PIPE_NAME>`（64 用） | `cskf-lab-pipe64` | 64 `--pipe-name`；两张卡同时实验时用不同名字避免任何混淆；跨卡对照实验也分别给各自名字 |
| `<MAX_FRAME>` | `1048576` | 07/64 的 `--max-frame`；范围 1024–4194304；与 D02 `<MAX_FRAME>` 同名 |
| `<ALLOWED_SID>` | 靶场测试账号 SID（如 `whoami /user` 输出的 `S-1-5-21-...-1001`） | 64 `--allowed-sid`；不得为 `S-1-1-0`（Everyone）或 `S-1-5-7`（Anonymous），禁止用卡内全零示例 SID 直接上线运行 |
| `<HOST>`（64 客户端） | 本机 NPFS：`.`；本机 SMB 回环：`localhost`；跨机：`<TARGET_IP>`（`192.168.56.20`）或测试主机名 | 64 客户端 `--host` / JSON `host` / `CSKF_HOST`；拼出 `\\<HOST>\pipe\<PIPE_NAME>` |
| `<SERVER_HOST>`（07 客户端） | 本机：`.`；跨机：`<TARGET_IP>` 或主机名 | 07 客户端 `--server-name`；允许 `[A-Za-z0-9.-]` 与 `.`，不能写 `\\` 前缀 |
| `<PIPE_WAIT_MS>` | `5000` | 64 `--pipe-wait-ms`（100–60000）；`ERROR_PIPE_BUSY` 单次等待毫秒与重试间隔参数 |
| `<TARGET_IP>` | `192.168.56.20`（私网示例） | 跨机目标服务端 IP |
| `<PEER_IP>` | `192.168.56.10`（私网示例） | 跨机客户端 IP，用于防火墙 `-RemoteAddress` 收敛 |
| `<USER>` / `<HOSTNAME>` | 靶场本地测试账号名 / 服务端测试主机名 | 凭据交互输入；文档与配置不写真实密码、令牌 |
| `<LAB_ROOT>` | `C:\cskf-lab\smb`（示例，仓库外） | 编译产物、备份、配置与日志目录；事件查询辅助脚本可临时放其 `tools` 子目录 |

## 5. 构建、配置与分步装配

### 5.1 准备目录并拼合源码

按 [离线小模型使用说明](离线小模型使用说明.md)（D20）第 5.5.1 节的 `extract_card_blocks.py` 拼合源码（脚本检查「第 n/N 段」连续且无缺段）。把 D20 的脚本另存为 `C:\cskf-lab\smb\aux\extract_card_blocks.py`（UTF-8 无 BOM），然后在仓库根目录打开 PowerShell 执行：

```powershell
$RepoRoot = (Get-Location).Path
$LabRoot = 'C:\cskf-lab\smb'
foreach ($d in @('aux','07','64','logs','backup')) {
    New-Item -ItemType Directory -Force -Path (Join-Path $LabRoot $d) | Out-Null
}
$Ex = Join-Path $LabRoot 'aux\extract_card_blocks.py'
$C2 = Join-Path $RepoRoot '知识库\网络流量\控制通道与远程任务\代码卡'
python -B $Ex (Join-Path $C2 'channel\命名管道P2P.md') '命名管道P2P.cpp' (Join-Path $LabRoot '07\命名管道P2P.cpp')
python -B $Ex (Join-Path $C2 'transport\SMB命名管道远程通道.md') 'SMB命名管道远程通道.cpp' (Join-Path $LabRoot '64\SMB命名管道远程通道.cpp')
```

预期判据：两次 Python 命令退出码 0，两个 `.cpp` 文件生成且各自包含 `main` 函数。若拼合脚本报缺段/重段，按报错段号打开卡内对应小节核对，不改卡文件。

### 5.2 编译 07 与 64 并做预检

在 **VS 2022 x64 Native Tools 命令提示符**（或已初始化 `VsDevCmd.bat -arch=x64` 的 PowerShell）中执行：

```bat
rem 构建：07 与 64 各自输出到指定目录（加 /Fe: 避免中文默认输出路径混淆）
cd /d C:\cskf-lab\smb\07
cl /nologo /EHsc /std:c++17 /utf-8 命名管道P2P.cpp advapi32.lib kernel32.lib /Fe:命名管道P2P.exe
cd /d C:\cskf-lab\smb\64
cl /nologo /EHsc /std:c++17 /utf-8 /DUNICODE /D_UNICODE SMB命名管道远程通道.cpp /link advapi32.lib kernel32.lib /out:SMB命名管道远程通道.exe
```

上面两条 `cl` 命令分别与卡 07、卡 64 给出的编译参数一致（仅显式加 `/Fe:` 或 `/link /out:` 固定输出文件名，均输出到各自子目录，编译产物不提交入库）。

预检与配置查询（**普通 PowerShell 窗口即可做 07 预检与 64 自检**）：

```powershell
# 校验：07 没有 --selftest（传了会退出 1），用 --help 退出 0 做参数面预检
& 'C:\cskf-lab\smb\07\命名管道P2P.exe' --help
"07 help exit=$LASTEXITCODE"   # 预期 0
# 负向验证 07 无 --selftest：预期退出码 1 且 stderr 日志 err 为 E_ARG
& 'C:\cskf-lab\smb\07\命名管道P2P.exe' --selftest 2>$null
"07 selftest misuse exit=$LASTEXITCODE"   # 预期 1

# 校验：64 双模式 --selftest（不建管道、不连网），--allowed-sid 传入合法 SID 或先默认跑配置合并
# 取当前用户 SID 的稳妥方式：whoami /user 解析最后一行，或 .NET 主体内核翻译
$curSid = ([System.Security.Principal.WindowsIdentity]::GetCurrent()).User.Value
$curSid
& 'C:\cskf-lab\smb\64\SMB命名管道远程通道.exe' --server --selftest --allowed-sid $curSid 2>$null
"64 server selftest exit=$LASTEXITCODE"   # 预期 0
& 'C:\cskf-lab\smb\64\SMB命名管道远程通道.exe' --client --selftest --allowed-sid $curSid 2>$null
"64 client selftest exit=$LASTEXITCODE"   # 预期 0
```

预期判据：`07 --help` 退出 0；`07 --selftest` 退出 1（这是预期负向结果，不要误判为编译坏掉）；64 server/client `--selftest` 均退出 0。

### 5.3 日志采集与事件查询准备

07 与 64 都把 D02 JSON Lines 日志写到 **stderr**（stdout 无日志）。为避免 PowerShell 5.1 `2>` 把 stderr 包成 `ErrorRecord` 并写出多余空行或编码标记，推荐使用 Python 子进程包装器或 `Start-Process -RedirectStandardError`（后者直接落原始字节，前面 D21 也采用此法）。本机交互测试也可用 `cmd /c` 重定向，或者在仓库外实验目录用下面的 `run_with_log.py`（约 25 行，Python 3.11+ 标准库）启动命令并逐行收集原始 stderr JSONL，退出后写 `exit_code.txt`：

```python
# run_with_log.py — 隔离靶场临时辅助器：执行一条实验命令并把 stderr 原样字节写入 .jsonl，退出码写 .rc.txt
# 用法：python -B run_with_log.py <stderr_jsonl_path> <cmd> [args...]
# 边界：只执行调用者显式传入的命令，不做 shell 拼接解释；不写日志目录以外的路径。
import json
import subprocess
import sys
from pathlib import Path

if len(sys.argv) < 3:
    raise SystemExit('usage: run_with_log.py <stderr_jsonl> <cmd> [args...]')

log_path = Path(sys.argv[1])
cmd = sys.argv[2:]
log_path.parent.mkdir(parents=True, exist_ok=True)
# stderr 直接继承二进制文件句柄写入，不经 PowerShell 编码转换，保证 UTF-8 无 BOM 原始字节。
with log_path.open('wb') as fh:
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=fh)
# stdout 若为程序结构化输出则打印前 200 字符供人工核对，主判据在 .rc.txt 与 jsonl 文件。
if proc.stdout:
    sys.stdout.buffer.write(proc.stdout[:200])
log_path.with_suffix('.rc.txt').write_text(str(proc.returncode), encoding='ascii')
raise SystemExit(0 if proc.returncode == 0 else proc.returncode)
```

JSONL 校验（Git Bash 或装有 `jq` 的环境）：`jq -c . 'C:/cskf-lab/smb/logs/xxx.jsonl' >/dev/null` 应退出 0。PowerShell 无 jq 时用逐行解析函数（保存为 `<LAB_ROOT>\tools\assert_jsonl.ps1` 并复用）：

```powershell
# assert_jsonl.ps1 — 校验日志文件每行都是合法 JSON 对象，且 rc 在 0..4 内（D02 第 4 节固定字段核对）
param([Parameter(Mandatory=$true)][string]$Path, [string]$RequireEvent = '')
$lines = [System.IO.File]::ReadAllLines((Resolve-Path $Path).Path, [System.Text.Encoding]::UTF8) |
    Where-Object { $_.Trim().Length -gt 0 }
if ($lines.Count -eq 0) { Write-Error 'empty JSONL'; exit 3 }
$hit = 0
foreach ($l in $lines) {
    try { $o = $l | ConvertFrom-Json } catch { Write-Error "bad json: $l"; exit 3 }
    if ($null -eq $o.rc -or [int]$o.rc -lt 0 -or [int]$o.rc -gt 4) { Write-Error "bad rc: $l"; exit 3 }
    if ($RequireEvent -and $o.event -eq $RequireEvent) { $hit++ }
}
if ($RequireEvent -and $hit -lt 1) { Write-Error "event not found: $RequireEvent"; exit 3 }
Write-Output ("jsonl ok: lines=" + $lines.Count + " hit=" + $hit)
exit 0
```

事件查询辅助（`<LAB_ROOT>\tools\query_pipe_events.ps1`）：按「实验开始 UTC 时间窗 + 管道名或进程路径」过滤 Sysmon 17/18 与安全日志 4624/5140/5145，避免把历史日志算进断言。**不清空事件日志**；每次实验前记录 `$t0 = (Get-Date).ToUniversalTime()` 即可。

```powershell
# query_pipe_events.ps1 — 只读按起始 UTC 时间与 PipeName 片段统计 Sysmon 17/18 与安全日志 4624/5140/5145
param(
    [Parameter(Mandatory=$true)][string]$SinceUtc,   # 形如 2026-12-24T08:00:00.000Z（实验开始时的 UTC 时间）
    [string]$PipeLike = '*cskf-lab*'
)
$startLocal = [DateTime]::Parse($SinceUtc).ToUniversalTime().ToLocalTime()
# Sysmon 17/18：按事件 XML 的 Data Name="PipeName" 精确匹配管道名
$sysmon = @(Get-WinEvent -FilterHashtable @{ LogName = 'Microsoft-Windows-Sysmon/Operational'; Id = @(17, 18); StartTime = $startLocal } -ErrorAction SilentlyContinue |
    Where-Object {
        [xml]$x = $_.ToXml()
        $p = ($x.Event.EventData.Data | Where-Object { $_.Name -eq 'PipeName' } | Select-Object -First 1).'#text'
        $p -and ($p -like $PipeLike)
    })
# 安全日志 4624/5140/5145：先按事件号和时间缩窗，再本地筛 IPC$ 或管道名
$sec = @(Get-WinEvent -FilterHashtable @{ LogName = 'Security'; Id = @(4624, 5140, 5145); StartTime = $startLocal } -ErrorAction SilentlyContinue |
    Where-Object { $_.Id -eq 4624 -or $_.Message -match 'IPC\$' -or $_.Message -like $PipeLike })
[ordered]@{
    sysmon17 = @($sysmon | Where-Object Id -eq 17).Count
    sysmon18 = @($sysmon | Where-Object Id -eq 18).Count
    sec4624  = @($sec | Where-Object Id -eq 4624).Count
    sec5140  = @($sec | Where-Object Id -eq 5140).Count
    sec5145  = @($sec | Where-Object Id -eq 5145).Count
} | ConvertTo-Json -Compress
exit 0
```

用法：`powershell -NoProfile -ExecutionPolicy Bypass -File query_pipe_events.ps1 -SinceUtc $t0`。若返回计数为 0 但管道确实往返成功，按顺序排查：① Sysmon 配置是否包含 `PipeEvent`（`sysmon64 -c` 核对）；② `Microsoft-Windows-Sysmon/Operational` 通道是否启用；③ `SinceUtc` 是否晚于事件发生时刻（重新记录更靠前的 `$t0` 重查）；④ 安全日志查询需管理员权限且审核策略已生效。事件 XML 解析与字段映射写法亦可参考 D17 与 [注入与内存规避验证套件](注入与内存规避验证套件.md)。

## 6. 正向组装路径（按难度递进）

以下每组命令都给出 Windows PowerShell 写法。为清晰展示后台服务端与多客户端交互，服务端用 `Start-Process ... -RedirectStandardError` 启动并记录 `PID`，客户端同步运行。所有管道名都以 `cskf-lab` 开头，命中第 4.1 节的 Sysmon 过滤条件。

### 6.1 阶段 A：07↔07 本机命名管道多会话回显（必选基线）

07 服务端默认带 `PIPE_REJECT_REMOTE_CLIENTS`（拒绝远程 SMB 客户端）并限制 ACL。服务端 `--max-sessions 2` 处理两个客户端会话后自动退出 0，无需 Ctrl+C。

前置：把 5.3 的 `run_with_log.py` 与 `assert_jsonl.ps1` 保存到 `C:\cskf-lab\smb\tools\`（`New-Item -ItemType Directory -Force C:\cskf-lab\smb\tools`），避免 PowerShell 5.1 `2>` 重编码 stderr。`run_with_log.py` 会把 stderr 原样写入第一个参数指定的 `.jsonl`，退出码写入同名 `.rc.txt`，并原样透传子进程退出码作为 Python 进程退出码。

```powershell
# 运行与校验：在普通 PowerShell 窗口执行（本机 07 无需管理员）
$LabRoot = 'C:\cskf-lab\smb'
$exe07 = Join-Path $LabRoot '07\命名管道P2P.exe'
$rw = Join-Path $LabRoot 'tools\run_with_log.py'
$aj = Join-Path $LabRoot 'tools\assert_jsonl.ps1'
$t0 = (Get-Date).ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ss.fffZ')
$p = Start-Process -FilePath $exe07 -WorkingDirectory (Join-Path $LabRoot '07') `
  -ArgumentList '--server','--pipe-name','cskf-lab-pipe07','--max-sessions','2','--idle-timeout','30' `
  -RedirectStandardError (Join-Path $LabRoot 'logs\a07_server.jsonl') -PassThru
Start-Sleep -Milliseconds 500
# 客户端 1：发 3 帧并逐字节比对回显；--payload 含 {seq} 占位会替换为帧序号
python -B $rw (Join-Path $LabRoot 'logs\a07_c1.jsonl') $exe07 --client --pipe-name cskf-lab-pipe07 --count 3 --timeout 5 --payload '{"lab":"cskf07","n":{seq}}'
$rc1 = $LASTEXITCODE
# 客户端 2：同一管道第二个会话（服务端在同一句柄上 Disconnect 后再次等待连接）
python -B $rw (Join-Path $LabRoot 'logs\a07_c2.jsonl') $exe07 --client --pipe-name cskf-lab-pipe07 --count 2 --timeout 5
$rc2 = $LASTEXITCODE
Wait-Process -Id $p.Id -Timeout 10
$p.Refresh()
$serverRc = $p.ExitCode
"client1=$rc1 client2=$rc2 server=$serverRc"
# 校验三份 JSONL 格式及关键事件
& powershell -NoProfile -ExecutionPolicy Bypass -File $aj -Path (Join-Path $LabRoot 'logs\a07_c1.jsonl') -RequireEvent 'frame.reply'
& powershell -NoProfile -ExecutionPolicy Bypass -File $aj -Path (Join-Path $LabRoot 'logs\a07_c2.jsonl') -RequireEvent 'frame.reply'
& powershell -NoProfile -ExecutionPolicy Bypass -File $aj -Path (Join-Path $LabRoot 'logs\a07_server.jsonl') -RequireEvent 'pipe.stop'
# 供第 8 节事件查询复用本次起点
$t0
```

预期成功判据：

- `$rc1 -eq 0`、`$rc2 -eq 0`、`$serverRc -eq 0`（服务端达到 2 会话后自动退出，日志末尾有 `pipe.stop` 且 `rc=0`；无残留 `命名管道P2P.exe` 进程）。注意 `Start-Process` 启动的对象在某些 PowerShell 版本需先 `$p.Refresh()` 或 `Get-Process -Id $p.Id` 后再读 `ExitCode`，若 `$serverRc` 为空用 `Get-Content` 查看 `logs\a07_server.jsonl` 末尾 `pipe.stop` 的 `rc` 复核。
- 两份客户端 stderr JSONL 含 `pipe.connect` 与 `frame.reply`；服务端 stderr JSONL 含 `pipe.create`（`msg` 含 `remote=reject`）、`frame.echo`、2 次 `pipe.session.end` 与末尾 `pipe.stop`。
- Sysmon（若已按 4.1 配置 PipeEvent 且管道名含 `cskf-lab`）：在 `$t0` 之后至少 1 条事件 17（`EventType=CreatePipe`）与至少 2 条事件 18（`EventType=ConnectPipe`），`PipeName` 字段含 `\cskf-lab-pipe07`（或去掉 `\\.\pipe\` 前缀后的 `cskf-lab-pipe07`），`Image` 指向 `...\命名管道P2P.exe`。

### 6.2 阶段 B：64↔64 本机命名管道 SID 白名单与 SQOS 对照（必选基线）

64 服务端在**管理员 PowerShell** 启动，客户端在**普通 PowerShell**（或同机另一窗口）运行。`<ALLOWED_SID>` 取实际运行客户端的账号 SID（例如客户端与服务端都用当前测试账号运行时，即当前账号 SID）。`<HOST>` 用 `.` 走本地 NPFS，不经过 TCP 445。

**卡 64 会话模型（已按 `runServer`/`runClient` 源码核对，必须先理解再执行）**：

- `runServer` 每个 `session` 循环：新建管道实例 → `ConnectNamedPipe` → 模拟校验 SID → `readFrame` **只读 1 帧** → `writeFrame` 回固定应答 → `DisconnectNamedPipe` 并关闭句柄 → 下一轮重建实例。因此服务端 `--max-sessions N` 表示「服务 N 次连接后自动退出 0」（日志末尾 `pipe.stop` 且 `msg` 含 `sessions=N`）。
- `runClient` 每次进程只调用一次 `clientConnect` 建立**一条**连接，然后在该连接句柄上循环 `cfg.rounds` 次发送/接收帧。
- 因此**标准配对方法**：让客户端每次都传 `--rounds 1`（一条连接只往返 1 帧就关闭），连续运行 N 个客户端进程对应服务端 `--max-sessions N`。若只起 1 个 `--rounds 2` 客户端去连多会话服务端，第 1 帧后服务端就会主动断开重建实例，客户端第 2 帧写/读旧句柄会遇到断管错误而退出 2（`E_NET`）。多帧长连接测试可另起专用实验，但本基线固定用「N 次 `--rounds 1` 进程 ↔ `--max-sessions N`」保证确定性退出。

```powershell
# 本段放在同一个管理员 PowerShell 窗口执行（客户端普通权限已由 DACL 覆盖测试，也可另开普通窗口按相同参数执行）
$LabRoot = 'C:\cskf-lab\smb'
$exe64 = Join-Path $LabRoot '64\SMB命名管道远程通道.exe'
$rw = Join-Path $LabRoot 'tools\run_with_log.py'
$allowed = ([System.Security.Principal.WindowsIdentity]::GetCurrent()).User.Value
# 若实际客户端在另一个普通用户账号下运行，$allowed 必须填那个客户端账号的 SID（在客户端窗口用同一行命令查出）
$cfgPath = Join-Path $LabRoot '64\cskf.json'
# 字段严格取自卡 64 JSON 字段表（out_buf/in_buf 省略即取默认 65536，不写入未知字段以免出现 config.unknown）
$cfg = [ordered]@{
  host = '.'
  pipe_name = 'cskf-lab-pipe64'
  allowed_sid = $allowed
  pipe_wait_ms = 5000
  max_frame = 1048576
  log_level = 'INFO'
}
[System.IO.File]::WriteAllText($cfgPath, ($cfg | ConvertTo-Json), (New-Object System.Text.UTF8Encoding($false)))
python -B -c "import json,sys; d=open(sys.argv[1],'rb').read(); assert not d.startswith(b'\xef\xbb\xbf'); json.loads(d)" $cfgPath
if ($LASTEXITCODE -ne 0) { throw 'cskf.json invalid' }

# 服务端 --selftest 先离线自检配置与 SDDL（退出 0，不建管道）
python -B $rw (Join-Path $LabRoot 'logs\b64_selftest.jsonl') $exe64 --server --selftest --pipe-name cskf-lab-pipe64 --allowed-sid $allowed --config $cfgPath
if ($LASTEXITCODE -ne 0) { throw '64 server selftest failed' }

$t0 = (Get-Date).ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ss.fffZ')
# 服务端跑 2 个会话后自动退出
$srv = Start-Process -FilePath $exe64 -WorkingDirectory (Join-Path $LabRoot '64') `
  -ArgumentList '--server','--pipe-name','cskf-lab-pipe64','--allowed-sid',$allowed,'--max-sessions','2','--config',$cfgPath `
  -RedirectStandardError (Join-Path $LabRoot 'logs\b64_server.jsonl') -PassThru
Start-Sleep -Milliseconds 600

# 会话 1：客户端默认带 SECURITY_SQOS_PRESENT，--rounds 1（1 个连接 1 帧），预期退出 0
python -B $rw (Join-Path $LabRoot 'logs\b64_c1.jsonl') $exe64 --client --host . --pipe-name cskf-lab-pipe64 --allowed-sid $allowed --rounds 1 --config $cfgPath
$rcA = $LASTEXITCODE

# 会话 2：客户端加 --no-sqos（不传 SQOS 标志），--rounds 1，预期仍退出 0
python -B $rw (Join-Path $LabRoot 'logs\b64_c2.jsonl') $exe64 --client --host . --pipe-name cskf-lab-pipe64 --allowed-sid $allowed --no-sqos --rounds 1 --config $cfgPath
$rcB = $LASTEXITCODE

Wait-Process -Id $srv.Id -Timeout 10
Start-Sleep -Milliseconds 200
$srvLines = Get-Content (Join-Path $LabRoot 'logs\b64_server.jsonl') -Encoding UTF8
$lastSrv = $srvLines[-1] | ConvertFrom-Json
"client sqos rc=$rcA, no-sqos rc=$rcB; server last event=$($lastSrv.event) rc=$($lastSrv.rc) msg=$($lastSrv.msg)"
```

预期成功判据：

1. 两次客户端 `$rcA -eq 0`、`$rcB -eq 0`，`b64_c1.jsonl` 与 `b64_c2.jsonl` 均含 `pipe.connect`、`frame.reply` 与 `channel.ok`。
2. `b64_server.jsonl` 有 2 次 `client.authorized`（`msg` 中 `sid=` 等于 `$allowed`）和 2 次 `pipe.echo` 与 2 次 `pipe.session.end`（`rc=0`），最后一行是 `pipe.stop` 且 `rc=0`、`msg` 含 `sessions=2`（服务端在 10 秒内自行退出，`Wait-Process` 不超时）。
3. 会话 2（`--no-sqos`）对应服务端该轮出现 WARN 级 `client.pid`（`client PID unavailable (check SECURITY_SQOS_PRESENT)`，`rc` 字段按卡内 WARN 约定记 2），随后仍有该轮的 `client.authorized` 与 `pipe.echo`；而会话 1 对应 `client.authorized` 的 `msg` 含 `client_pid=` 大于 0 的真实 PID。这是卡 64 源码核实的行为边界：**`--no-sqos` 只影响服务端取客户端 PID，不影响 SID 白名单授权**。
4. Sysmon 17（管道实例重建，服务端侧）与 18（客户端连接，客户端侧）在 `$t0` 后均有 `PipeName` 含 `cskf-lab-pipe64` 的记录。

### 6.3 阶段 C：单机经 SMB 重定向器的管道访问（`--host localhost`）

同一台 VM 上，让 64 客户端把 `<HOST>` 设为 `localhost`（不是 `.`），访问路径变为 `\\localhost\pipe\cskf-lab-pipe64`，流量经过 SMB 客户端重定向器（`LanmanWorkstation`）→ TCP 445（loopback 接口）→ SMB 服务端 `IPC$`。下面重起一个新端口名（`cskf-lab-pipe64-lb`，也可沿用 `cskf-lab-pipe64` 只要 6.2 服务端已退出）避免与上一阶段混淆：

```powershell
$LabRoot = 'C:\cskf-lab\smb'
$exe64 = Join-Path $LabRoot '64\SMB命名管道远程通道.exe'
$rw = Join-Path $LabRoot 'tools\run_with_log.py'
$allowed = ([System.Security.Principal.WindowsIdentity]::GetCurrent()).User.Value
$t0 = (Get-Date).ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ss.fffZ')

# 正向：--host localhost，服务端 --max-sessions 1 配对 1 个 --rounds 1 客户端
$srv1 = Start-Process -FilePath $exe64 -WorkingDirectory (Join-Path $LabRoot '64') `
  -ArgumentList '--server','--pipe-name','cskf-lab-pipe64-lb','--allowed-sid',$allowed,'--max-sessions','1' `
  -RedirectStandardError (Join-Path $LabRoot 'logs\c64_lb_server.jsonl') -PassThru
Start-Sleep -Milliseconds 600
python -B $rw (Join-Path $LabRoot 'logs\c64_lb_client.jsonl') $exe64 --client --host localhost --pipe-name cskf-lab-pipe64-lb --allowed-sid $allowed --rounds 1 --pipe-wait-ms 5000
$rcLb = $LASTEXITCODE
Wait-Process -Id $srv1.Id -Timeout 10

# 对照观察：--host 127.0.0.1（部分 Windows 构建对 \\IP\pipe 返回 ERROR_INVALID_PARAMETER(87)，属卡 64 已记录平台差异）
# 若客户端在 CreateFileW 阶段就失败，服务端尚未收到连接，会停在等待中，10 秒观察后由 Ctrl+C 或 Stop-Process（仅该 PID）收尾。
$srv2 = Start-Process -FilePath $exe64 -WorkingDirectory (Join-Path $LabRoot '64') `
  -ArgumentList '--server','--pipe-name','cskf-lab-pipe64-lb','--allowed-sid',$allowed,'--max-sessions','1' `
  -RedirectStandardError (Join-Path $LabRoot 'logs\c64_ip_server.jsonl') -PassThru
Start-Sleep -Milliseconds 600
python -B $rw (Join-Path $LabRoot 'logs\c64_ip_client.jsonl') $exe64 --client --host 127.0.0.1 --pipe-name cskf-lab-pipe64-lb --allowed-sid $allowed --rounds 1 --pipe-wait-ms 3000
$rcIp = $LASTEXITCODE
if (-not $srv2.HasExited) { Stop-Process -Id $srv2.Id -Force }
"localhost client exit=$rcLb; 127.0.0.1 client exit=$rcIp"
```

判据与注意：

- 主断言：`--host localhost` 客户端 `$rcLb -eq 0`，`c64_lb_client.jsonl` 含 `channel.ok`；`srv1` 在 10 秒内自行退出，服务端 `c64_lb_server.jsonl` 末尾 `pipe.stop` `rc=0`。若开启 5140 审核，安全日志可观察到 `IPC$` 访问（单机 loopback 对 5140 的可见性因 Windows 构建而异，所以 5140 的硬断言放在 6.5 跨主机段，本机只做加分观察）。
- `--host 127.0.0.1` 若客户端退出 2（`E_NET`）或参数错误 1，而 `localhost` 成功，属于卡 64 明确记录的 Windows `\\IP\pipe` 行为差异，不判配方失败；记录实际退出码与 `err` 短码即可。若它意外退出 0 也属正常（该构建接受 IP UNC），只需如实记录结果。
- 若 `localhost` 也失败且 `net use` 报系统错误 5/53/67，先查 `LanmanWorkstation`、`LanmanServer` 服务与 SMB 回环是否被第三方安全软件拦截（在隔离 VM 查日志判读，不关闭安全软件）。

### 6.4 负向与访问控制断言（确定性零副作用优先）

| 断言编号 | 操作 | 预期可观察结果 | 说明 |
| --- | --- | --- | --- |
| D22-N01 | 确认 07 server 未运行时运行 07 client：`命名管道P2P.exe --client --pipe-name cskf-lab-pipe07 --timeout 2` | 退出码 **2**（`E_NET`）；stderr 有 `pipe.retry` 重试与最终 `fatal`；总耗时约 2 秒级（不作精确毫秒断言） | 管道不存在按 200ms 起指数退避到 `--timeout` |
| D22-N02 | 07 服务端运行 `--pipe-name cskf-lab-pipe07 --max-sessions 0` 时，再启动第二个同名 07 服务端（同样 `--pipe-name`） | 第二个服务端在 `CreateNamedPipeW` 阶段立即失败退出 **4**（`E_PERM`），原服务端仍正常运行 | `FILE_FLAG_FIRST_PIPE_INSTANCE` 拒绝同名实例被抢占；测完 Ctrl+C 停原服务端 |
| D22-N03 | 64 服务端命令行给非法白名单 SID：`--server --allowed-sid S-1-1-0 --selftest` 以及 `S-1-5-7` | 两次均在建管道前退出 **1**（`E_ARG`） | 卡 64 明确禁止 Everyone 与 Anonymous 作为 `<ALLOWED_SID>`；`--selftest` 即可离线触发，无需管理员建真管道 |
| D22-N04 | DACL 拒绝测试：64 服务端（管理员）设 `--allowed-sid S-1-5-21-1111111111-2222222222-3333333333-4444`（合法格式但未分配给当前用户的虚构 SID；不要用 Everyone/Anonymous）启动常驻 server；当前用户运行 64 客户端 `--client --host . --pipe-name cskf-lab-pipe64 --allowed-sid S-1-5-21-1111111111-2222222222-3333333333-4444 --rounds 1`（同样传入服务端那个 SID 参数以便通过客户端本地格式校验） | 客户端 `CreateFileW` 得 `ERROR_ACCESS_DENIED(5)`，日志有 `clientConnect` 抛出的 `fatal`（`E_AUTH: CreateFileW denied by pipe DACL`），**无 `pipe.retry` 重试**（`pipe.retry` 只在 `ERROR_PIPE_BUSY` 分支出现），立即退出 **4**（短码 `E_AUTH`）；服务端继续存活等待后续客户端，日志无对应 `client.authorized` | 由于卡 64 的 DACL 只给 `<ALLOWED_SID>` GA 权限，非该 SID 用户在内核打开管道句柄时即被 DACL 拒绝；若特殊令牌映射下连接先建立再被模拟 SID 拒绝，服务端会记 `client.rejected` 与 `pipe.session.end`（`rc=4`）并重建立实例（不计入 `served`）。无论哪种路径，硬判据都是**客户端非零退出（DACL 路径为 4/`E_AUTH`）、无成功回显、服务端无该客户端 `client.authorized`**。测完在服务端窗口 Ctrl+C 收尾 |
| D22-N05 | 客户端参数越界：64 `--client --allowed-sid S-1-1-0` 或 `--pipe-name "bad name"` 或 07 `--pipe-name ".."` | 均在创建/连接前退出 **1**（`E_ARG`），不产生管道连接事件 | 配置层白名单校验（注意给 64 客户端配 `--pipe-name` 时若不在合法字符集，在 `loadConfig` 即被拒） |
| D22-N06 | 07 服务端默认（**不加** `--allow-remote`）在双机环境对远程客户端的连接 | 远程 07 client（`--server-name <SERVER_HOST>`）连接失败/访问被拒，最终非零退出（`E_NET` 或 `E_PERM`，07 对访问被拒类映射 4 `E_PERM`、网络路径类映射 2 `E_NET`）；本机 07 client 在同一时刻仍能连上并退出 0 | 证明默认 `PIPE_REJECT_REMOTE_CLIENTS` 与安全描述符对远程连接生效；硬判据以「远程客户端非零退出、服务端 `pipe.create` 日志 `msg` 含 `remote=reject`（且 `config.loaded` 的 `msg` 含 `allow_remote=no`）」为准 |

D22-N04 客户端命令里 `--config` 若指向 `allowed_sid` 不同的 JSON，命令行 `--allowed-sid` 会覆盖 JSON，所以命令行显式传服务端同一 SID 字符串即可，客户端不会拿该参数去服务端比对，仅用于自身配置校验和日志。

### 6.5 阶段 D：双机跨主机 SMB（445/TCP `IPC$`）组装（必选跨机闭环）

拓扑：VM-S（服务端，私网 `<TARGET_IP>` = `192.168.56.20`，主机名示例 `CSKF-SRV-LAB`）与 VM-C（客户端，私网 `<PEER_IP>` = `192.168.56.10`）。两台 VM 都完成第 4.1 节基线检查与快照。

#### D1：64↔64 跨主机 SMB（主跨机基线）

1. **在 VM-S 上执行（管理员 PowerShell）**：
   - 新建靶场专用本地测试账号（仅隔离 VM，密码只在交互提示或内存 SecureString 中设置，不写入文档/命令历史）或复用已存在的靶场测试账号。为简单可复现且可彻底清理，推荐新建临时本地测试用户 `cskf-smb-t`：
     `New-LocalUser -Name 'cskf-smb-t' -Password (Read-Host -AsSecureString 'Lab test password') -PasswordNeverExpires`（密码长度/复杂度按本机本地策略，若策略拒绝弱密码则换一个合规测试口令；`Read-Host` 不回显明文）。
   - 获取该用户 SID：`$u = Get-LocalUser -Name 'cskf-smb-t'; $labSid = $u.SID.Value`，记下 `$labSid` 供后续 `<ALLOWED_SID>` 使用。
   - 防火墙若拦截 445，执行：`New-NetFirewallRule -DisplayName 'CSKF-Lab-SMB-445' -Direction Inbound -Protocol TCP -LocalPort 445 -RemoteAddress 192.168.56.10 -Action Allow -Profile Private`（确认当前网络连接配置文件类别匹配，可用 `Get-NetConnectionProfile` 查看；若网络类别为 Public 则把规则 `-Profile` 限定为实际类别或只改 `-RemoteAddress` 不加 `-Profile` 参数）。
   - 编译好的 `SMB命名管道远程通道.exe` 放到 `C:\cskf-lab\smb\64\`（两台 VM 各自离线拷贝同一二进制到实验目录，不共享公共写目录）。
   - 以管理员启动 64 服务端，`--allowed-sid` 填 `$labSid`（下面示例用变量直接展开；`--max-sessions 3` 对应下方 3 个独立 `--rounds 1` 客户端进程，服务完 3 次连接后服务端自动退出 0）：
     ```powershell
     $exe = 'C:\cskf-lab\smb\64\SMB命名管道远程通道.exe'
     & $exe --server --pipe-name cskf-lab-pipe64 --allowed-sid $labSid --max-sessions 3
     ```

2. **在 VM-C 上执行（普通 PowerShell）**：
   - 建立到服务端 `IPC$` 的显式认证（**用 `net use` 交互提示输入密码，不把密码写在 `/pass:` 后面以免留在命令行日志/Sysmon 1 中**）：
     ```powershell
     # 先记录实验开始时间 $t0（UTC），便于后面精确筛 4624/5140/5145
     $t0 = (Get-Date).ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ss.fffZ')
     net use \\192.168.56.20\IPC$ /user:cskf-smb-t
     # 按提示输入刚才在 VM-S 设置的测试口令；成功后 net use 应列出 \\192.168.56.20\IPC$
     net use
     ```
   - 用 `cskf-smb-t` 身份运行客户端（因为 64 服务端校验的是模拟客户端令牌的 **User SID** 是否等于 `<ALLOWED_SID>`，不是 `IPC$` 用了谁的会话字符串那么简单——`CreateFileW` 用当前登录会话关联的 SMB 凭据访问远端管道，服务端 `ImpersonateNamedPipeClient` 拿到的远端登录令牌即 `cskf-smb-t`）：
     - 方式一（若 VM-C 当前用户就是 `cskf-smb-t` 同名同口令账号，走 pass-through 认证）：直接以该用户登录会话运行客户端。
     - 方式二（VM-C 当前交互用户不是 `cskf-smb-t`）：SMB 重定向器复用上面 `net use` 建立的到该服务器 IP 的 `IPC$` 会话凭据访问 `\\192.168.56.20\pipe\...`，远端服务端模拟后拿到的 User SID 即 `$labSid`。若 Windows 报「不允许同一用户使用多个用户名对一个服务器进行多重连接（错误 1219）」，说明已存在同主机其它凭据会话：先执行 `net use \\192.168.56.20\IPC$ /delete` 清掉旧会话再重新 `net use`（只删本实验目标 IP 的连接，别用 `net use * /delete /y` 误断其它挂载）。
   - 运行 3 次客户端断言命令（每次独立进程 `--rounds 1`，正好对应服务端 `--max-sessions 3`；每次输出重定向建议用 5.3 `run_with_log.py`，下面用变量直接代入 VM-S 的 `$labSid` 值）：
     ```powershell
     $exe = 'C:\cskf-lab\smb\64\SMB命名管道远程通道.exe'
     $labSid = '<与VM-S一致的labSid>'   # 代入 D1 第 1 步查得的 S-1-5-21-... 字符串
     1..3 | ForEach-Object {
         & $exe --client --host 192.168.56.20 --pipe-name cskf-lab-pipe64 --allowed-sid $labSid --rounds 1
         "remote 64 client run $_ exit=$LASTEXITCODE"   # 预期 3 次均为 0
     }
     ```
     注：64 客户端 `--allowed-sid` 参数也参与本地配置合并与格式校验，给它传服务端相同的 `$labSid` 值合法；SID 拒绝逻辑只在服务端。

   **D1 成功判据**：
   - VM-C 3 次客户端调用退出码均为 **0**，每次 stderr JSONL 各含 `pipe.connect`、`channel.ok` 各 1 条（3 次独立连接各自返回含 `"status":"ok"` 的响应）。
   - VM-S 服务端在 3 个会话后自动退出 **0**：stderr JSONL 有 3 次 `client.authorized`（`msg` 中 `sid=` 等于 `$labSid`）、3 次 `pipe.session.end`（`rc=0`），末尾 `pipe.stop` 且 `rc=0`、`msg` 含 `sessions=3`。
   - VM-C 在 `$t0` 后有 Sysmon 18（`ConnectPipe`，`PipeName` 含 `cskf-lab-pipe64`，`Image` 为客户端 EXE 路径）与 `NetworkConnect`（若启用事件 3）到 `192.168.56.20:445`；VM-S 有 Sysmon 17（`CreatePipe`）。
   - VM-S 安全日志（按 `$t0` 时间窗过滤）：有针对 `cskf-smb-t` 的 **4624** 且 `LogonType = 3`（Network）、针对共享名 `\\*\IPC$` 或目标 `\pipe\cskf-lab-pipe64` 的 **5140**；因开启了 Detailed File Share 审核，预期还有 **5145** 事件（`Share Name` 为 `\\*\IPC$`，`Relative Target Name` 形如 `pipe\cskf-lab-pipe64`）。若 5145 为 0，先查 `auditpol /get /subcategory:"{0CCE9225-69AE-11D9-BED3-505054503030}"` 是否生效、事件是否落在时间窗内，不要把未开审核导致的 5145 缺失判为「攻击未发生」。Zeek 镜像口（若部署）可看 `smb_mapping.log`/`conn.log` 或 pcap 中 445 会话（字段与规则对照见 [检测映射-C2网络](../../知识库/检测响应/免杀与终端规避/代码卡/检测映射-C2网络.md)）。

#### D2：07↔07 跨主机 SMB 回显（对照正向）

VM-S 的 64 server 先 Ctrl+C 停掉（或保留 64 用不同管道名并行，串行最清晰）：

1. **VM-S** 普通/管理员 PowerShell 启动 07 服务端并**显式允许远程**（`--max-sessions 1` 跑完一个远程会话后自动退出，缩小 `--allow-remote` 暴露窗口）：
   ```powershell
   $exe07 = 'C:\cskf-lab\smb\07\命名管道P2P.exe'
   & $exe07 --server --pipe-name cskf-lab-pipe07 --allow-remote --max-sessions 1 --idle-timeout 30
   ```
   启动后 stderr 的 `config.loaded` 消息 `msg` 中应含 `allow_remote=yes`，`pipe.create` 消息 `msg` 含 `remote=accept`（卡 07 源码对应 `cfg.allow_remote ? "accept" : "reject"`）。同时确认防火墙 445 对 `<PEER_IP>` 仍放行。
2. **VM-C** 普通 PowerShell（已完成对 VM-S 的有效 `IPC$` 认证——注意：若 `net use` 用的是 `cskf-smb-t`，而 07 `--allow-remote` 的 SDDL 授给的是 **Authenticated Users**（认证用户组），`cskf-smb-t` 属于认证用户，因此可通过 ACL；若用匿名会话连接则会因非认证用户失败）：
   ```powershell
   & 'C:\cskf-lab\smb\07\命名管道P2P.exe' --client --server-name 192.168.56.20 `
     --pipe-name cskf-lab-pipe07 --count 3 --timeout 10 --payload '{"demo":"cskf-remote07","seq":{seq}}'
   "remote 07 client exit=$LASTEXITCODE"
   ```
   **判据**：客户端退出 0，stderr 含 `frame.reply` 与 `pipe.stop`；VM-S 服务端处理完该 1 个会话后自动退出 0（日志 `pipe.disconnect`/`pipe.session.end` 与 `pipe.stop`）；客户端 Sysmon 18 与服务端 Sysmon 17 均含 `cskf-lab-pipe07`。若客户端退出 4（`E_PERM`），检查远程会话是否走了来宾/匿名认证（用 `net use \\192.168.56.20\IPC$` 显式以真实测试用户重连）；若退出 2（`E_NET`）查 `<SERVER_HOST>` 网络可达性与 445 防火墙。

## 7. 跨卡互测：预期失败的负向断言（必做教学点）

这组断言专门防止读者误以为「两张卡都是 4B 长度前缀帧就能无缝互连」。每组都让被测服务端设 `--max-sessions 1`（或跑完后 Ctrl+C），使其在单个会话结束后正常退出 0，便于断言服务端的正常会话收尾与客户端的非零退出同时成立：

| 断言编号 | 组合与命令（先起 server 后起 client） | 客户端预期（硬判据） | 服务端预期 | 根因 |
| --- | --- | --- | --- | --- |
| D22-X01 | 服务端：07 `命名管道P2P.exe --server --pipe-name cskf-lab-pipe64 --max-sessions 1`；客户端：64 `SMB命名管道远程通道.exe --client --host . --pipe-name cskf-lab-pipe64 --allowed-sid <当前账号SID> --rounds 1` | 64 客户端退出码 **3**（`E_VERIFY`），stderr `fatal`/`err` 含 `response missing status ok` | 07 服务端收到 1 个会话并原样回显，客户端关闭后正常断开会话；达到 `--max-sessions 1` 后退出码 **0**（`pipe.stop`） | 64 客户端要求响应含 `"status":"ok"`；07 服务端原样回显的 64 请求 `{"demo":"smb-pipe",...}` 不含该子串 |
| D22-X02 | 服务端（管理员）：64 `SMB命名管道远程通道.exe --server --pipe-name cskf-lab-pipe07 --allowed-sid <当前账号SID> --max-sessions 1`；客户端：07 `命名管道P2P.exe --client --pipe-name cskf-lab-pipe07 --count 1 --timeout 5` | 07 客户端退出码 **3**（`E_VERIFY`），stderr JSONL `err` 含 `echo reply mismatch` | 64 服务端 `client.authorized` 后回写固定 `{"status":"ok",...}` 响应，记 `pipe.echo` 与 `pipe.session.end`（`rc=0`）并主动断开；因 `--max-sessions 1` 随后输出 `pipe.stop`（`rc=0`）并自行退出 0 | 07 客户端要求响应与发送载荷逐字节相等；64 服务端返回固定状态 JSON 而非回显请求。注意 X02 与 X01 管道名不同，若两个测试串行执行不会冲突 |

执行 X01/X02 时用 5.3 的 `run_with_log.py` 采集原始 UTF-8 stderr 并核对退出码（`run_with_log.py` 把子进程退出码作为自身退出码返回）：

```powershell
# X01 完整执行示例（07 server 后台跑 --max-sessions 1，64 client 预期退出 3，server 随后自行退出 0）
$LabRoot = 'C:\cskf-lab\smb'
$exe07 = Join-Path $LabRoot '07\命名管道P2P.exe'
$exe64 = Join-Path $LabRoot '64\SMB命名管道远程通道.exe'
$rw = Join-Path $LabRoot 'tools\run_with_log.py'
$allowed = ([Security.Principal.WindowsIdentity]::GetCurrent()).User.Value

$s1 = Start-Process -FilePath $exe07 -WorkingDirectory (Join-Path $LabRoot '07') `
  -ArgumentList '--server','--pipe-name','cskf-lab-pipe64','--max-sessions','1' `
  -RedirectStandardError (Join-Path $LabRoot 'logs\x01_server.jsonl') -PassThru
Start-Sleep -Milliseconds 500
python -B $rw (Join-Path $LabRoot 'logs\x01_client.jsonl') $exe64 --client --host . --pipe-name cskf-lab-pipe64 --allowed-sid $allowed --rounds 1
$cx1 = $LASTEXITCODE   # 预期 3
Wait-Process -Id $s1.Id -Timeout 10
$m1 = Select-String -Path (Join-Path $LabRoot 'logs\x01_client.jsonl') -Pattern 'response missing status ok' -SimpleMatch
"x01 client rc=$cx1 (expect 3); err matched=$([bool]$m1)"   # 预期 True

# X02 完整执行示例（请在管理员 PowerShell 窗口执行本段；64 server --max-sessions 1，07 client 预期退出 3，server 自行退出 0）
$s2 = Start-Process -FilePath $exe64 -WorkingDirectory (Join-Path $LabRoot '64') `
  -ArgumentList '--server','--pipe-name','cskf-lab-pipe07','--allowed-sid',$allowed,'--max-sessions','1' `
  -RedirectStandardError (Join-Path $LabRoot 'logs\x02_server.jsonl') -PassThru
Start-Sleep -Milliseconds 800
python -B $rw (Join-Path $LabRoot 'logs\x02_client.jsonl') $exe07 --client --pipe-name cskf-lab-pipe07 --count 1 --timeout 5
$cx2 = $LASTEXITCODE   # 预期 3
Wait-Process -Id $s2.Id -Timeout 10
$m2 = Select-String -Path (Join-Path $LabRoot 'logs\x02_client.jsonl') -Pattern 'echo reply mismatch' -SimpleMatch
"x02 client rc=$cx2 (expect 3); err matched=$([bool]$m2)"   # 预期 True；$s2 也已自行退出
```

X01/X02 的 PASS 条件 = **客户端非零退出（精确为 3）且 stderr 日志出现对应校验失败短码 `E_VERIFY`**。如果某次互测客户端退出 0，反而说明改动了卡内代码或连到了错误进程，应立即停止排查管道名/进程占用。

## 8. 检测观测与误报边界

| 观测层 | 数据源与关键字段 | 本配方哪一步触发 | 误报条件与覆盖盲区（判读规则时必须写清） |
| --- | --- | --- | --- |
| Sysmon 17（CreatePipe） | `Microsoft-Windows-Sysmon/Operational`，字段 `PipeName`、`Image`、`ProcessGuid`、`EventType` | 07/64 服务端建管道实例（64 每会话后重建实例可能产生多条 17） | 正常软件大量使用命名管道（RPC、SQL Server、Office、系统服务）；`PipeName` 命名本身没有唯一恶意性，且管道名不含 `\` 前缀时要按后缀/包含匹配，不要只精确匹配 `\\.\pipe\` 前缀 |
| Sysmon 18（ConnectPipe） | `EventType=ConnectPipe`、`PipeName`、`Image`（客户端进程路径）、`ProcessGuid` | 07/64 客户端 `CreateFileW` 连接（含失败前的部分尝试视内核/驱动捕获点） | 只覆盖命名管道连接，不覆盖所有 SMB 访问；若 Sysmon `PipeEvent` 规则组未启用（D17 精简配置常见遗漏）则完全没有 17/18，不能用「无 17/18」证明未通信 |
| Sysmon 3 / 网络抓包与 Zeek | Sysmon 3 目标 `DestinationIp`/`DestinationPort=445`；Zeek `conn.log`、`smb_mapping.log`（管道名映射 `IPC$`/`pipe\...`）与离线 pcap | 跨机 6.5 D1/D2（单机 `.` 本地 NPFS 不产生 TCP 445 网络流量） | 网络抓包只能证明 TCP 445 会话与 SMB 会话存在，看不到明文管道帧内容（除非 SMB 未加密或做会话解密），所以 D22-X01/X02 这类负载语义失败要靠主机侧程序自产日志判定 |
| Windows 安全日志 4624 | `TargetUserName`、`TargetDomainName`、`LogonType=3`、`IpAddress`、`ProcessName` | 跨机 `net use \\IP\IPC$` 建立认证会话（每次新建 SMB 认证） | 已有持久 SMB 会话复用时不会每次都新产生 4624（先断开本实验 `IPC$` 再重测才能干净归因）；正常域文件访问也大量产生 4624 Type 3 |
| Windows 安全日志 5140 / 5145 | 5140：`Share Name`（含 `IPC$`）；5145：`Share Name`、`Relative Target Name`（如 `pipe\cskf-lab-pipe64`）、`AccessMask` | 跨机访问 `IPC$` 与具体管道；5145 需 `Detailed File Share` 审核成功开启 | 未开审核策略时 5145 为 0 是**配置缺失**而非「管道未被访问」；部分系统对 named pipe 细粒度访问只记 5140 或 5145 组合视访问模式与 OS 版本差异而定，结合 Sysmon 18 互补 |
| 卡片自产日志（D02 JSONL） | `event`、`rc`、`err`（`E_ARG`/`E_NET`/`E_TIMEOUT`/`E_FRAME`/`E_VERIFY`/`E_PERM`/`E_AUTH`） | 所有 07/64 步骤与负向断言 | 自产日志由被测进程写出，证明「程序走到哪个分支并返回什么码」，不能替代独立内核/网络遥测证明网络包确实发出；两者以 UTC 时间戳、管道名与 PID 关联 |

ATT&CK 对照（按实际机制引用，不改写卡内映射）：SMB/命名管道网络共享执行与横向移动语义常见对应 **T1021.002**（Remote Services: SMB/Windows Admin Shares，注意本配方只做 `IPC$` 管道通信、不写 ADMIN$ 可执行文件或远程服务）、**T1071.002**（Application Layer Protocol: SMB）与 **T1572**（Protocol Tunneling，当载荷与外层协议语义不符时参考）。具体映射口径以 [检测映射-主机与内存](../../知识库/检测响应/免杀与终端规避/代码卡/检测映射-主机与内存.md)（D16）与 [检测映射-C2网络](../../知识库/检测响应/免杀与终端规避/代码卡/检测映射-C2网络.md)（D15）为准。

## 9. 验收断言汇总清单（勾选用）

按顺序完成并全部满足以下条件，才可把本次实验记录标为 `靶场实测`（在实验室证据单中记录，不回改本文的证据状态标签）：

- [ ] **A-ENV**：两台 VM 隔离私网无公网出口；Sysmon 原配置、auditpol、防火墙规则、DNS/系统服务与 `net use` 会话基线均已备份；快照 `<SNAPSHOT_NAME>` 已建立。
- [ ] **A-BUILD**：07 与 64 源码经 `extract_card_blocks.py` 无缺段拼合；`cl` 编译均退出 0；07 `--help` 退出 0、误传 `--selftest` 退出 1；64 `--server --selftest` 与 `--client --selftest` 均退出 0。
- [ ] **A-07-LOCAL**（D22-A1）：6.1 两个客户端退出 0，服务端 `--max-sessions 2` 达到后退出 0；日志含 `pipe.create`/`pipe.connect`/`frame.reply`/`pipe.stop`；Sysmon 窗口内 `PipeName` 含 `cskf-lab-pipe07` 的 17/18 事件齐全（或已记录明确的无 Sysmon 原因）。
- [ ] **A-64-LOCAL**（D22-A2）：6.2 两个 `--rounds 1` 客户端（默认 SQOS 与 `--no-sqos`）均退出 0（各 1 条 `channel.ok`）；服务端 `--max-sessions 2` 有 2 次 `client.authorized` 匹配 `$allowed` 后自行退出（末尾 `pipe.stop` `rc=0`）；`--no-sqos` 对应会话出现 `client.pid` WARN 但不影响授权与回显。
- [ ] **A-64-SMB-LOOP**（D22-A3）：6.3 `--host localhost` 客户端退出 0，服务端 `--max-sessions 1` 自行退出 0；`--host 127.0.0.1` 结果按实际退出码与卡内差异说明记录。
- [ ] **A-NEG-ACL**（D22-A4）：N01 无服务端客户端退出 2；N02 同名第二服务端退出 4 且原服务端存活；N03 `S-1-1-0`/`S-1-5-7` 自检退出 1；N04 非白名单 SID 客户端非零退出（DACL 路径为 4/`E_AUTH` 且无 `pipe.retry`）且服务端无该客户端 `client.authorized`。
- [ ] **A-REMOTE-64**（D22-A5）：6.5 D1 三个 `--rounds 1` 跨机客户端各退出 0（各 1 条 `channel.ok`），服务端 `--max-sessions 3` 有 3 次 `client.authorized` 后自行退出 0；客户端 Sysmon 18 与服务端 17 命中；服务端安全日志窗口内有 4624（LogonType 3）、5140 `IPC$`，且 5145 审核已生效并有对应管道记录。
- [ ] **A-REMOTE-07**（D22-A6）：6.5 D2 `07 --allow-remote` 远程客户端退出 0、服务端 `--max-sessions 1` 退出 0；随后立即复测不带 `--allow-remote` 的 07 服务端拒绝远程（N06）。
- [ ] **A-CROSS-FAIL**（D22-A7）：X01 与 X02 两组跨卡配对客户端**均退出 3** 且日志分别含 `response missing status ok` 与 `echo reply mismatch`，服务端按表正常收尾；证明协议差异判断无误。
- [ ] **A-CLEANUP**：完成第 10 节全部清理项，无残留实验进程/监听/IPC$ 会话/测试账号/防火墙规则/测试证书或注册表改动（本配方默认不写注册表），Sysmon 与 auditpol 恢复后复测无异常，证据已脱敏归档或快照已恢复。

## 10. 清理与回滚

### 10.1 进程、管道与 SMB 会话清理

1. **客户端先行**：确认所有 07/64 客户端已退出（`Get-Process 命名管道P2P,SMB命名管道远程通道 -ErrorAction SilentlyContinue` 若仍存在，**逐条用 `Get-CimInstance Win32_Process -Filter "ProcessId=<PID>"` 核对 `ExecutablePath` 在 `C:\cskf-lab\smb\` 下后**再 `Stop-Process -Id <PID>`，不按名字杀任何同名系统路径进程——本配方 EXE 名是中文卡名，不在系统目录，双重路径核对足够安全）。
2. **停止服务端**：在运行 07/64 server 的前台管理员窗口按 `Ctrl+C` 让其走优雅关闭路径（07 退出 0 并记 `pipe.stop`；64 首轮 Ctrl+C 置 `g_stop`，若阻塞在 `ConnectNamedPipe` 再次按 Ctrl+C 按卡内说明终止）。若后台启动，只按记录的本实验 PID 终止。进程退出后命名管道内核对象随之销毁，无需手动删文件（命名管道不是磁盘文件）。
3. **断开 SMB `IPC$` 会话**：在 VM-C 执行（只断开本实验服务端 IP 的会话，绝不用通配 `*` 断全网连接）：
   ```powershell
   net use \\192.168.56.20\IPC$ /delete
   net use   # 复核列表中不再包含 192.168.56.20
   ```
   若提示会话仍被占用（本机 64 客户端刚关闭句柄会有短暂 SMB 断连宽限），等 10–30 秒后再执行一次 `/delete`；必要时在 VM-S 用 `Get-SmbSession` 只读查看确认属于测试用户与测试 IP 后关闭对应会话（`Close-SmbSession` 仅指定该会话，生产环境不用）。

### 10.2 系统改动逐项还原

| 本实验改动项 | 备份物 | 恢复命令与复核判据 |
| --- | --- | --- |
| Sysmon 配置热更新（若做了） | `sysmon_config_before.xml`（原始完整配置） | 管理员执行 `& sysmon64.exe -c <路径>\sysmon_config_before.xml`；复核 `& sysmon64.exe -c` 导出内容不含本次新增且原配置无的 `cskf` PipeEvent 规则。若 Sysmon 为本次新装：先恢复/删除临时配置，再 `sysmon64.exe -u` 卸载，确认 `Get-Service Sysmon64,SysmonDrv` 不存在（或系统无对应服务报错 1060） |
| `auditpol` 审核子类别 | `auditpol_before.csv` | 管理员执行 `auditpol /restore /file:C:\cskf-lab\smb\logs\auditpol_before.csv`；复核 `auditpol /get /subcategory:"{0CCE9225-69AE-11D9-BED3-505054503030}"` 恢复原设置（不是强行 `/success:disable` 一刀切——若原本已开启 Detailed File Share，备份还原会保留原开启值，这就是用整体备份的好处）。本配方**不执行 `wevtutil cl`** 清空安全日志 |
| 防火墙规则 `CSKF-Lab-SMB-445` | 创建前记录显示名（默认不存在） | `Remove-NetFirewallRule -DisplayName 'CSKF-Lab-SMB-445' -ErrorAction SilentlyContinue`；复核 `Get-NetFirewallRule -DisplayName 'CSKF-Lab-SMB-445'` 无结果；其他内置防火墙规则未被修改（若改过内置规则启用状态，按基线导出清单恢复） |
| 临时本地测试用户 `cskf-smb-t` | 创建前确认不存在同名用户 | 先确认无该用户登录进程，再 `Remove-LocalUser -Name 'cskf-smb-t' -ErrorAction SilentlyContinue`；复核 `Get-LocalUser -Name 'cskf-smb-t' -ErrorAction SilentlyContinue` 返回空（报错「找不到用户」属预期）。**若测试前已存在同名账号则绝不删除，只跳过本步骤并检查为何未清理其密码/组改动** |
| 会话环境变量 / 临时 JSON 配置 | 默认 `CSKF_*` 只设在实验终端会话 | 关闭实验 PowerShell/CMD 窗口即清除会话环境变量；删除 `cskf.json`、`cskf.json.tmp` 与日志中不再需要的临时副本 |

### 10.3 文件、证据与快照兜底

- 先按 D17 保存脱敏证据（把 `logs/*.jsonl` 中不含凭据的事件字段、事件查询计数 JSON、退出码记录复制到靶场证据目录；本配方日志不含 `<AUTH_TOKEN>` 或密码，但仍应去掉 `ProcessId` 之外的无关主机用户名/真实域成员信息）。保留证据到清理复验通过后再决定是否删除实验根目录。
- 删除实验根目录 `C:\cskf-lab\smb`（含编译出的 `.exe`、`.obj`、`.pdb`、源码副本、`run_with_log.py`、`extract_card_blocks.py` 和全部日志），确认仓库目录内 `git status` 没有任何编译产物或日志文件。
- **快照恢复兜底**：若遇到以下任一情况，不必手工逐项纠结，直接关机恢复两台 VM 的 `<SNAPSHOT_NAME>` 基线快照并复核：
  - 误改了非本实验的 SMB/防火墙/审核设置或误删既有账号；
  - 第三方安全软件在实验期间弹窗隔离了文件或拦截了 SMB 服务；
  - Sysmon 配置恢复失败或驱动状态异常；
  - 清理后仍发现非预期的 445 连接、残留管道服务端进程或实验管道名仍被占用。
  恢复快照后，重新打开 PowerShell 只读核对 `Get-LocalUser`、`Get-NetFirewallRule`、`auditpol /get` 与服务状态与实验前基线一致，再宣布回滚完成。

## 11. 来源与许可

### 库内文件（链接均已核对存在）

- 契约与规范：[数据契约](../数据契约.md)、[写作规范](../写作规范.md)、[公共约定](公共约定.md)（R-C2X-D02）、[协议与帧格式约定](../../知识库/网络流量/控制通道与远程任务/代码卡/协议与帧格式约定.md)（R-C2X-D03，§2 长度前缀帧与 §4.2 命名管道编码）。
- 配方与靶场规范：[隔离靶场与证据规范](隔离靶场与证据规范.md)（R-C2X-D17）、[交付验收清单](交付验收清单.md)（R-C2X-D19）、[离线小模型使用说明](离线小模型使用说明.md)（R-C2X-D20，第 5.5.1 节拼合脚本）、[白加黑投递演示包](白加黑投递演示包.md)（R-C2X-D10，系统改动备份/恢复写法参照）、[注入与内存规避验证套件](注入与内存规避验证套件.md)（R-C2X-D11，事件 XML 解析与时间窗查询写法参照）、[纯DNS-C2套件](纯DNS-C2套件.md)（R-C2X-D21）、[供应链投递演示包](供应链投递演示包.md)（R-C2X-D23）。
- 代码卡：[命名管道P2P.md](../../知识库/网络流量/控制通道与远程任务/代码卡/channel/命名管道P2P.md)（R-C2X-07）、[SMB命名管道远程通道.md](../../知识库/网络流量/控制通道与远程任务/代码卡/transport/SMB命名管道远程通道.md)（R-C2X-64）、[命令执行与管道捕获.md](../../知识库/网络流量/控制通道与远程任务/代码卡/implant/命令执行与管道捕获.md)（R-C2X-130）、[内嵌SOCKS5代理.md](../../知识库/网络流量/控制通道与远程任务/代码卡/implant/内嵌SOCKS5代理.md)（R-C2X-137）、[SOCKS5中继握手与转发.md](../../知识库/网络流量/控制通道与远程任务/代码卡/代理链/SOCKS5中继握手与转发.md)（R-C2X-108）、[术语表](../../知识库/网络流量/控制通道与远程任务/代码卡/术语表.md)（R-C2X-D18）、[控制通道与远程任务代码卡 README](../../知识库/网络流量/控制通道与远程任务/代码卡/README.md)。
- 检测与遥测：[检测映射-主机与内存](../../知识库/检测响应/免杀与终端规避/代码卡/检测映射-主机与内存.md)（R-C2X-D16，§3.5 Sysmon 17/18 与 `<PipeEvent>` XML 片段）、[检测映射-C2网络](../../知识库/检测响应/免杀与终端规避/代码卡/检测映射-C2网络.md)（R-C2X-D15）、[Sysmon 日志采集 README](../../知识库/检测响应/Sysmon日志采集/README.md)。
- 任务来源：[RED-C2X-HANDOFF.md](../../RED-C2X-HANDOFF.md)「待补齐范围与后续演化」的「组装配方与验收缺口」行与「组装配方总表」。

### 官方文档与标准（转引自库内卡已列来源，核对日期 2026-12-24；本次未重新联网抓取）

| 来源 | URL | 核对内容 | 许可 |
| --- | --- | --- | --- |
| CreateFileW（Win32 API） | <https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-createfilew> | UNC 命名管道路径、`OPEN_EXISTING`、`SECURITY_SQOS_PRESENT`、`ERROR_PIPE_BUSY` 与 `ERROR_FILE_NOT_FOUND` | Microsoft 文档 CC BY 4.0 |
| CreateNamedPipeW 与 ConnectNamedPipe / WaitNamedPipeW / DisconnectNamedPipe | <https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-createnamedpipea>、<https://learn.microsoft.com/en-us/windows/win32/api/namedpipeapi/nf-namedpipeapi-connectnamedpipe> | `PIPE_ACCESS_DUPLEX`、字节/消息模式、`FILE_FLAG_FIRST_PIPE_INSTANCE`、`PIPE_REJECT_REMOTE_CLIENTS` 放置位置与重连语义 | Microsoft 文档 CC BY 4.0 |
| ImpersonateNamedPipeClient 与 OpenThreadToken / GetTokenInformation | <https://learn.microsoft.com/en-us/windows/win32/api/namedpipeapi/nf-namedpipeapi-impersonatenamedpipeclient> | 管道模拟、`TokenUser`/`TokenGroups` SID 读取与 `RevertToSelf` 顺序 | Microsoft 文档 CC BY 4.0 |
| ConvertStringSecurityDescriptorToSecurityDescriptorW 与 SDDL 格式 | <https://learn.microsoft.com/en-us/windows/win32/api/sddl/nf-sddl-convertstringsecuritydescriptortosecuritydescriptorw> | SDDL `D:P`、`(D;;GA;;;AN)`、`(A;;GA;;;SID)` 字符串语法 | Microsoft 文档 CC BY 4.0 |
| Sysmon 与 Sysmon 事件 | <https://learn.microsoft.com/en-us/sysinternals/downloads/sysmon>、<https://learn.microsoft.com/en-us/windows/security/operating-system-security/sysmon/sysmon-events> | 事件 17/18 命名管道创建与连接字段、`sysmon64 -c` 配置导出与热更新/`-u` 卸载 | Microsoft 文档与工具各按其页面许可 |
| Windows 审核策略（auditpol）子类别与事件 4624/5140/5145 | 以 Microsoft Learn「Audit File Share / Detailed File Share / Logon」与 `auditpol /?` 官方文档及本机 GUID 输出为准（本配方命令直接用稳定 GUID，具体在线 URL 本次未重新核对，不猜写链接） | 子类别 GUID、备份/恢复方式与事件字段含义 | Microsoft 文档 CC BY 4.0 |

适用条件：上述 API 与命令参数适用于 Windows 10 22H2 / Windows 11 x64、MSVC 19.3x、Windows SDK 10.0.22621 与当前主流 Sysmon v15.x 版本；若 Sysmon 大版本 schemaversion 升级或组策略覆盖本地 `auditpol` 设置，按域/组策略优先级与官方版本说明调整。

### 许可

本文正文与自写的 `run_with_log.py`、PowerShell 辅助脚本片段均为项目原创内容，采用 **MIT 许可**（项目补写），编写日期 2026-12-24。07、64 代码卡及 `extract_card_blocks.py` 归库内原有作者与项目所有，按项目 MIT 约定使用。Microsoft Windows SDK、Sysmon 与 Microsoft Learn 文档、MITRE ATT&CK 归各自发布方所有并遵守其原许可，本文仅作引用。文中 `192.168.56.10`、`192.168.56.20` 为私网示例，SID、管道名、主机名与账号名均为隔离靶场虚构测试值，不含真实凭据、真实令牌或真实内网目标信息。
