# Responder 监听与输出（R-IDN-08，含 R-KALI-137 补写）

- 服务：LLMNR、NBT-NS、mDNS、DHCP/DHCPv6 与 WPAD 名称解析投毒及认证捕获 ｜ 端口：UDP 137/138/5355/5353/67/68，TCP 80/139/445/1433/5985 等 ｜ 动作：接口被动分析、投毒监听、WPAD/代理认证诱导、日志定位与 NetNTLM 哈希离线校验 ｜ 工具：`responder`、`hashcat` ｜ 适用系统与版本：Kali GNU/Linux Rolling（Responder 3.2.2.0，Kali 包 3.2.2.0-0kali2 源码核对；Hashcat 7.1.2） ｜ 前提：仅限明确授权的隔离靶场或受控网段；需要 root 与监听接口；投毒会改变名称解析并可能影响同网段主机；`--lm`/`--disable-ess` 仅用于旧客户端兼容测试 ｜ 占位符：`<IFACE>`、`<UPSTREAM_PROXY>`、`<RESPONDER_LOG_DIR>`、`<HASH_FILE>`、`<WORDLIST>` ｜ 证据状态：文档核对（含 R-KALI-137 补写；原 R-IDN-08 段落保留原核对结果）

## 被动分析与基础监听

`sudo responder -I <IFACE> -A -v`
条件：首次进入授权网段、只需观察 LLMNR/NBT-NS/mDNS 请求而不发送投毒响应时使用。
作用：以分析模式运行，输出请求来源、查询名和协议类型；用于确认是否存在名称解析流量和可观测的认证尝试。

`sudo responder -I <IFACE> -v`
条件：获得授权并确认可对同网段名称解析进行投毒时使用。
作用：启动 Responder 的默认投毒与伪造认证服务；捕获到的 NetNTLMv1/NetNTLMv2 以日志形式保存，应仅用于授权测试和后续离线校验。

`sudo responder -I <IFACE> -w -v`
条件：需要测试 WPAD 自动发现与代理认证路径时使用，且目标网段允许 WPAD 流量。
作用：启动 WPAD 伪造代理并监听认证请求；不要与 `-P` 同时使用，避免代理认证模式冲突。

`sudo responder -I <IFACE> -P -u <UPSTREAM_PROXY> -v`
条件：已配置授权上游代理，并明确测试代理认证（ProxyAuth）路径时使用。
作用：开启代理认证诱导并将上游请求转发到 `<UPSTREAM_PROXY>`；投毒范围与代理配置需提前登记在授权记录中。

`sudo responder -I <IFACE> -d -v`
条件：授权测试 DHCPv4 投毒且网络中无冲突 DHCP 服务时使用。
作用：启用 DHCPv4 投毒并在响应中注入 WPAD；可能干扰同网段主机获取地址，操作前确认回滚方式。

## 日志定位与离线校验

`grep -R "NTLMv2-SSP" <RESPONDER_LOG_DIR>`
条件：Responder 已产生捕获日志，准备确认输出格式与捕获账号时使用。
作用：在 Responder 日志目录中定位包含客户端、用户名与哈希的 `NTLMv2-SSP` 记录；日志目录以本机 `Responder.conf` 配置为准，原始哈希不得写入共享文档或工单。

`hashcat -m 5600 <HASH_FILE> <WORDLIST>`
条件：已从授权测试中取得 NetNTLMv2 哈希并确认格式，且获得离线校验授权时使用。
作用：以 Hashcat 模式 5600（NetNTLMv2）校验捕获的响应；若目标为 NetNTLMv1，需改用模式 5500 并确认测试授权。

`hashcat -m 5500 <HASH_FILE> <WORDLIST>`
条件：捕获格式确认为 NetNTLMv1，且明确需要验证弱口令或降级配置时使用。
作用：以模式 5500 处理 NetNTLMv1 哈希；不要用 5600 误跑 5500 格式，否则会出现格式错误或无效结果。

## 预期输出与失败分支

- `Error: None of the network interfaces found` 或接口不存在：用 `ip link` 核对接口名，必要时使用 `-I` 指定授权接口；不要盲目使用 `ALL`。
- 仅看到请求而无认证捕获：可能是客户端已使用 NTLM 阻止策略、没有触发认证，或投毒模式未开启；先用 `-A` 确认流量，再决定是否测试投毒。
- 日志中没有 `NTLMv2-SSP`：确认日志目录、日志级别和协议类型；NetNTLMv1 会以 `NTLMv1-SSP` 出现，不能按 NTLMv2 哈希处理。
- `hashcat` 报 `Token length exception` 或 `Separator unmatched`：哈希文件包含非哈希文本、格式不匹配或算法模式选错；只保留标准哈希行并用 `--show` 复核。
- DHCP/WPAD 测试导致同网段异常：立即停止 Responder 并回收投毒响应，检查受影响主机的地址租约与代理配置；在授权记录中登记影响。

## 对应检测观测

- 网络侧：异常的 LLMNR/NBT-NS/mDNS 应答、同一主机对大量名称查询的统一应答、WPAD 域名请求与代理认证挑战。
- 终端侧：名称解析失败后突然成功、代理设置异常、凭据弹窗或 NTLM 认证失败事件；结合 DNS 客户端事件和防火墙日志。
- 认证日志：来自非预期主机的 4624/4625、4776（NTLM 认证）和 4768（Kerberos 预认证）异常；Responder 捕获本身不会直接生成域控写事件，需结合网络流量与端点证据。
- WIDS/WIPS 与交换机端口监控可发现 ARP/名称解析投毒和异常广播流量。

## LM/ESS 降级与输出开关（R-KALI-137 补写）

`sudo responder -I <IFACE> --lm -v`
条件：授权靶场内存在 Windows XP/2003 等只发 LM 响应的旧客户端、需要验证旧系统兼容路径时使用。
作用：`--lm` 强制 LM 哈希降级（源码帮助原文 “Force LM hashing downgrade. (for Windows XP/2003)”）；现代 Windows 默认不发送 LM 响应，开了也拿不到对应哈希。
`sudo responder -I <IFACE> --disable-ess -v`
条件：需要验证旧系统能否被降级到未启用扩展会话安全（NTLMv1）的路径时使用。
作用：`--disable-ess` 关闭 Extended Session Security（帮助原文 “Disable Extended Session Security. (NTLMv1 downgrade)”），迫使客户端走 NTLMv1；捕获结果按 NetNTLMv1 用 Hashcat 5500 处理，不是 5600。
`sudo responder -I <IFACE> -w -F -v`
条件：测试 WPAD 自动发现并在取 `wpad.dat` 时强制认证弹窗时使用。
作用：`-w` 启动 WPAD 伪造代理，`-F`/`--ForceWpadAuth` 在 wpad.dat 请求上强制 NTLM/Basic 认证（帮助原文提示可能出现凭据弹窗）；不能与 `-P` 同时用。
`sudo responder -I <IFACE> -Q`
条件：投毒在跑但不需要刷屏输出、只关心日志文件时使用。
作用：`-Q`/`--quiet` 只保留投毒器的最小输出；排障时用 `-v`，`-Q` 与 `-v` 叠加时二者都会生效，输出以实际版本行为为准。
`sudo responder -I <IFACE> -E -v`
条件：目标是 WebDAV 等需要先返回登录失败再触发认证的场景时使用。
作用：`-E`/`--ErrorCode` 返回 `STATUS_LOGON_FAILURE`，帮助原文注明用于启用 WebDAV 认证捕获；与 `-b`（直接回 HTTP Basic 明文）不同，后者会暴露明文口令，仅限实验。

## 参数核对与勘误（R-KALI-137）

- `-r`、`-f` 与 `-wrf` 在 Responder 3.2.2.0 不存在：选项表只有 `-w/--wpad`、`-F/--ForceWpadAuth`、`-P/--ProxyAuth`；上游 master 的 `Responder.py` 也没有 `-r`/`-f`。任务候选里的 `-r`/`-wrf` 属旧版写法，`-wrf` 作为短选项簇会被拆成 `-w -r -f` 并因 `-r` 未定义而报错退出。
- `--disable-essential-tools` 同样不存在（3.2.2.0 源码与上游 README 均无该选项）；候选里的这个名字无法启用或禁用任何东西，若本意是换用简化工具集，应查看自定义配置文件而不是传该开关。
- `--lm` 与 `--disable-ess` 都是认证降级开关：前者只对 Windows XP/2003 有意义，后者是把客户端降到 NTLMv1（未启用 ESS）；两者都会改变捕获到的哈希类型，校验时分别用 5500（NTLMv1）或按实际格式选模式，不要一律当 5600。
- `-P` 与 `-w` 冲突：`-P` 帮助明确写 “can't use with -w”；测试代理认证（`-P`）时不要再加 `-w`。
- 输出开关：`-v` 提高详细度（帮助标注 recommended），`-Q` 最小化投毒器输出，`-b` 回 HTTP Basic（会看到明文口令），`-E` 回登录失败以触发 WebDAV 认证。
- 平台参数：`-i`/`--ip` 仅 macOS 有效；`-I` 可用接口名或 `ALL`，但 `ALL` 会覆盖所有接口，授权范围外不要使用。
- 运行前提：非 root 启动时源码直接打印 `Responder must be run as root.` 并退出，降级开关不改变这个前提。

## 补写失败分支与检测观测（R-KALI-137）

- `-wrf` 或 `-r`：启动即报未识别选项（optparse `no such option: -r`），没有进入监听；改用 `-w`/`-F`/`-P` 的组合。
- `--disable-essential-tools`：同样报未识别选项；确认拼写前先看 `responder --help` 或读包内 `Responder.py` 的 add_option 列表。
- `--lm` 打开后仍只捕获 NTLMv2/NTLMv1：客户端是现代 Windows，不再发 LM 响应；这是客户端策略，不是投毒失败。核对捕获日志里的哈希前缀后再选 Hashcat 模式。
- `--disable-ess` 后客户端直接认证失败：现代系统可能拒绝 NTLMv1；先确认授权测试对象支持旧协议，再决定是否继续降级测试。
- `-P` 与 `-w` 同时给：配置冲突（帮助注明不能同用），代理认证依赖的上游转发会不可用；二选一。
- 检测观测：`--disable-ess`/`--lm` 降级在流量上表现为 NTLM 协商版本变化（NTLMv1 响应、无 ESS 扩展），认证失败量与 4625/4776 事件结构随之变化；`-w -F` 会在 wpad.dat 请求上出现认证挑战（401）与后续 GET，主机侧可能弹出凭据对话框；`-E` 会产生一次登录失败后再认证的往返，可在 WebDAV/HTTP 日志中看到两次请求。

## 来源与许可

- Kali 软件包 `/usr/sbin/responder` 的 `-h` 输出（Responder 3.x）；Hashcat 7.1.2 文档中的 NetNTLMv1 模式 5500、NetNTLMv2 模式 5600；LLMNR/NBT-NS/WPAD 相关公开协议说明。本文仅用于授权测试；Responder 与 Hashcat 的许可按各自上游项目执行。
- 补写来源（R-KALI-137）：Kali `responder` `3.2.2.0-0kali2`（`pool/main/r/responder/responder_3.2.2.0-0kali2_all.deb`，SHA-256 `e2b2c908d6c947e02a23a45d06d48ff2aae5d8fda0f1d6dde96fa6559665f84b`）包内 `Responder.py` 的 optparse 选项表与帮助文本；上游 `lgandx/Responder` master 的 `Responder.py`、`README.md` 对照（均为 2026-12-30 UTC 取得）；仅静态核对，未运行 Responder、未向任何网络发包；Responder 为 GPL-3.0（GPLv3），项目补写部分采用 MIT。
