# Responder 监听与输出（R-IDN-08）

- 服务：LLMNR、NBT-NS、mDNS、DHCP/DHCPv6 与 WPAD 名称解析投毒及认证捕获 ｜ 端口：UDP 137/138/5355/5353/67/68，TCP 80/139/445/1433/5985 等 ｜ 动作：接口被动分析、投毒监听、WPAD/代理认证诱导、日志定位与 NetNTLM 哈希离线校验 ｜ 工具：`responder`、`hashcat` ｜ 适用系统与版本：Kali GNU/Linux Rolling（Responder 3.x、Hashcat 7.1.2） ｜ 前提：仅限明确授权的隔离靶场或受控网段；需要 root 与监听接口；投毒会改变名称解析并可能影响同网段主机 ｜ 占位符：`<IFACE>`、`<UPSTREAM_PROXY>`、`<RESPONDER_LOG_DIR>`、`<HASH_FILE>`、`<WORDLIST>` ｜ 证据状态：文档核对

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

## 来源与许可

- Kali 软件包 `/usr/sbin/responder` 的 `-h` 输出（Responder 3.x）；Hashcat 7.1.2 文档中的 NetNTLMv1 模式 5500、NetNTLMv2 模式 5600；LLMNR/NBT-NS/WPAD 相关公开协议说明。本文仅用于授权测试；Responder 与 Hashcat 的许可按各自上游项目执行。
