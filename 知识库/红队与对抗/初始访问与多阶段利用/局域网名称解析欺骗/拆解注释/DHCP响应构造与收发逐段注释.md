# `poisoners/DHCP.py` 逐段注释

对象为 [上游原文 DHCP.py](../上游原文/responder/poisoners/DHCP.py)（Responder 提交 `424fbe53d6a61824e3c7685fe5f69668721b821e`，GPL-3.0），全文 354 行。以下“原文摘录”用于定位，“补写注释”为静态说明；移植/复核时以归档源码为准。未运行该模块，未在真实 DHCP 客户端上验证。

## 1. 文件入口、兼容层与全局常量（L1–L100）

**原文定位**：L1–L16 为 GPL 头；L17–L19 检测 Python 版本并要求 Python 3；L21–L33 导入 `struct`、`random`、`configparser`、`netifaces`、`binascii`、`utils` 等；L78–L91 从 `Responder.conf` 读取 `RespondTo`/`DontRespondTo`，并定义本模块的全局变量。

```python
NETMASK = "255.255.255.0"
DNSIP = "0.0.0.0"
DNSIP2 = "0.0.0.0"
DNSNAME = "local"
WPADSRV = "http://" + Responder_IP + "/wpad.dat"
DHCPClient = []
```

**补写注释**

- 与 LLMNR/mDNS 不同，这个文件显式 `sys.exit("This script is meant to be run with Python3")`（L18–L19）；后续代码同时保留 Python 2 条件分支（`PY2OR3`），属于多版本适配遗留，但入口在 Python 2 就退出。
- L83 `Responder_IP = RespondWithIP()` 是当前接口/配置选出的地址；L84 把初始 `ROUTERIP` 设为它。这样在未观察到真实 DHCP Offer 的静态网络或独立测试中，也有一个可用源地址；一旦看到 type 2 的 Offer，`ROUTERIP` 会被改成真实服务器源 IP（L265–L267）。
- L85 固定掩码 `/24`、L88 固定域 `local`，只是这个工具方便实验的默认值，不是自适应目标网段。L89 组出 WPAD URL；`DHCP_DNS` 为假时它会作为 Option 252 被发送（L216–L219）。
- `DHCPClient` 是进程内字符串列表，只保存曾被回应的 MAC 地址；没有租约池、没有 IP 冲突探测、没有撤销机制。L262–L263 用 `count >= 4` 限制对同一 MAC 的重复响应，避免自己反复骚扰同一客户端。
- `GetMacAddress(Interface)`（L93–L99）用 `netifaces` 取本接口链路层 MAC，转成 6 字节 latin-1 字符串；失败时退回 6 个 `00` 字节。
- `StructWithLenPython2or3` / `NetworkSendBufferPython2or3` / `NetworkRecvBufferPython2or3`（L44–L62）是 Python 2/3 字符串/字节转换工具：Python 3 下 `struct.pack` 的 `bytes` 会被解码成 latin-1 字符串拼接，发送前再编码回字节；接收时反向解码。

## 2. `Packet`、`IPHead`、`UDP`（L64–L126）

**补写注释**

- `Packet`（L64–L76）用 `OrderedDict` 保持字段定义顺序；初始化时把关键字值赋给字段，可调用值则执行变换；`__str__` 直接拼接所有字段。这里不是标准的字节序列类，依赖 latin-1 字符串；字段值必须已经是适当字节的字符串表示。
- `IPHead`（L102–L114）固定 `Version=0x45`、`DiffServices=0`、`TTL=0x40`、`Protocol=0x11`（UDP），源/目的 IP 由调用者传入。`TotalLen`、`Ident`、`Flags`、`Checksum` 初始全 0。**本文件没有计算 IP 校验和或总长度**；发送用的是 `IPPROTO_RAW` socket，Linux 内核对 `IP_HDRINCL` 原始报文的补齐行为属于内核实现，本文件不保证。
- `UDP`（L116–L126）默认 `SrcPort=0x0043`（67）、`DstPort=0x0044`（68）、`Len` 由 `calculate` 写成 `len(Data)+8`，`Checksum` 初始为 0。`SendDiscover` 在创建时显式改为 68→67（L333）。本文件同样没有给出 UDP 伪头校验和计算；不能把这里的 `Checksum=0` 当成 IPv4 UDP 允许零校验和的规范保证（IPv6 才要求非零），在实机上依赖内核或抓包结果需要另有验证。
- `DHCPDiscover`（L128–L160）是 `SendDiscover` 的探测报文：BOOTP op=1，`xid` 来自 `os.urandom(4)`（L134），`BootpFlags=0x8000` 广播位（L136），初始 `ClientMac` 随机（L141），但 `calculate` 又用本接口真实 MAC 覆盖它（L160）；options 带 Message Type 1、Parameter Request List（L149–L151）和 Hostname（L152–L154），以 `0xff` 结束。该报文不包含服务器身份认证。
- `DHCPACK`（L162–L206）同时用于 ACK 与 Offer：BOOTP `MessType=0x02` 是 BOOTREPLY，`HdwType=1`/`HdwLen=6` 表示以太网，16 字节 `ClientMac` 含 6 字节地址加 10 字节零填充，`ServerHostname` 64 字节和 `BootFileName` 128 字节全 0，随后 `MagicCookie=63 82 53 63`，选项区带的第一个选项是 `35 01 05`（Message Type 5，ACK）。`GiveClientIP` 对应 yiaddr，`ActualClientIP` 对应 ciaddr。

## 3. `DHCPACK.calculate(DHCP_DNS)`（L208–L222）

**原文摘录（关键分支）**

```python
self.fields["Op54Str"] = socket.inet_aton(ROUTERIP).decode('latin-1')
self.fields["Op3Str"]  = socket.inet_aton(ROUTERIP).decode('latin-1')
self.fields["Op6Str"]  = socket.inet_aton(DNSIP)... + socket.inet_aton(DNSIP2)...
if DHCP_DNS:
    self.fields["Op6Str"] = socket.inet_aton(RespondWithIP())... + socket.inet_aton(DNSIP2)...
else:
    self.fields["Op252Str"] = WPADSRV
    self.fields["Op252Len"] = StructWithLenPython2or3(">b", len(...))
self.fields["Op51Str"] = StructWithLenPython2or3('>L', random.randrange(10, 20))
```

**补写注释**

- Option 54 server identifier、Option 3 router 和（默认时的）IP 源地址全部取全局 `ROUTERIP`。也就是说，当观察到真实服务器 Offer 后，Responder 把自己伪装成那台服务器；不是另设一个 "server id" 字段。
- Option 6 DNS servers 长度固定 8 字节（`Op6Len="\x08"`，L199），内容是两个 IPv4 地址。`DHCP_DNS` 为真时填 `RespondWithIP()` 和 `DNSIP2=0.0.0.0`；为假时保持两个 `0.0.0.0`，同时添加 Option 252（`0xfc`）WPAD URL。`Op252Str` 长度在 L219 用 `>b` 写入，因此 WPAD URL 长度必须 ≤255；正常界面地址满足，但这是隐含边界。
- Option 1 mask 固定 `/24`；Option 15 域名 `local` 并动态写长度；Option 51 lease 用 `random.randrange(10, 20)` 生成 **10–19 秒**（Python `randrange` 上界不包含），不是“10–20 秒”。
- L213 把 `DNSNAME` 直接赋给 `Op15Str`，没有写 `Op15Len`；长度在 L222 补写。这只是本文件看到的顺序；完整构造还依赖 `Packet` 初始化时按字段顺序拼接，`Op15Len` 在最后计算不影响最终字符串输出，因为所有字段在 `calculate` 完成后才 `str(Packet)`。

## 4. `RespondToThisIP(ClientIp)` 与 `FindIP(data)`（L224–L248）

**补写注释**

- `RespondToThisIP`（L224–L232）拒绝 `127.0.0.*` 回环地址；若 `RespondTo` 列表非空且 IP 不在其中，返回 False；若 IP 在 `RespondTo` 或列表为空，再排除 `DontRespondTo` 后返回 True。它只检查 IP 字符串，不校验 DHCP 请求来源的真实性。
- `ParseSrcDSTAddr`（L234–L239）从收到的原始以太帧偏移读 IPv4 源/目的地址（`data[0][26:30]`、`[30:34]`）与 UDP 源/目的端口（`[34:36]`、`[36:38]`）；这假设帧是标准以太网 + IPv4 头，没有 VLAN 标签、IPv6 或 IP 选项。
- `FindIP`（L241–L248）用 `data.find(b"\x32\x04") + 2` 找 Option 50（Requested IP）。这里的 `find` 是全文任意位置搜索，不解析 TLV 边界；若找到且位置有效，返回其后 4 字节，否则退回 `data[12:16]`（由调用者传入的包起点）。注释自述“Probably not present ... grab from IP header”，但注意这里的 `data` 是 DHCP 报文而不是 IP 头，`data[12:16]` 对应 `ciaddr`；这是启发式回退，复杂选项下可能取错位置。

## 5. `ParseDHCPCode(data, ClientIP, DHCP_DNS)`（L250–L325）

**原文摘录（头部与 Offer）**

```python
PTid        = data[4:8]
CurrentIP   = socket.inet_ntoa(data[12:16])
RequestedIP = socket.inet_ntoa(data[16:20])
MacAddr     = data[28:34]
OpCode      = data[242:243]
if DHCPClient.count(MacAddrStr) >= 4:
    return "'%s' has been poisoned more than 4 times. Ignoring..." % MacAddrStr
if OpCode == b"\x02" and Respond_To_Requests:  # DHCP Offer
    ROUTERIP = ClientIP
```

**补写注释**

- 调用者传入 `data[0][42:]`：以太帧 14 字节 + IPv4 头 20 字节 + UDP 头 8 字节 = 42。DHCP 固定头从 op(1)、htype(1)、hlen(1)、hops(1)、xid(4) 开始：`data[4:8]` 是 xid（L253），`data[12:16]` 是 ciaddr（L255），`data[16:20]` 是 yiaddr（L256），`data[28:34]` 是 chaddr 前 6 字节（L257）。固定头 236 字节后是 4 字节 magic cookie，再后面是 options TLV。`data[240:241]` 通常是 Option 53 的 code `0x35`，`data[241:242]` 是长度 `0x01`，`data[242:243]` 才是 Message Type 的值；源码直接取这个值（L259），因此假设 Option 53 位于第一个选项位置，并不解析 TLV 顺序。若此前有别的选项或顺序不同，这个偏移会取错。
- `MacAddrStr` 把 6 字节 chaddr 格式化为大写冒号分隔字符串，用于 `DHCPClient.count` 与数据库。`CurrentIP` 是 ciaddr，`RequestedIP` 是 yiaddr；对 DISCOVER/REQUEST 这两个字段不一定都有意义，仅作日志/记录。
- `Respond_To_Requests` 是模块级常量 `True`（L90），本文件没有读出配置开关；要看运行路径是否通过全局配置改变它，需要看核心代码。
- **Offer（`OpCode == b"\x02"`）**：不构造回复，只把 `ROUTERIP = ClientIP`。`ClientIP` 是 L351 从 IP 头取出的**源 IP**，也就是 Offer 发送方真实 DHCP 服务器地址；这样 Responder 后续把源 IP 设成该地址以取得客户端信任。
- **Request（`b"\x03"`）**：`FindIP` 得到请求 IP；经 `RespondToThisIP` 过滤后，构造 `IPHead(SrcIP=ROUTERIP, DstIP=IP)`、`DHCPACK(Tid=PTid, ClientMac=MacAddr, GiveClientIP=IP, ElapsedSec=Seconds)`，`DHCPOpCode` 保持默认 `0x05`（ACK），`calculate(DHCP_DNS)`，再 `UDP(Data=Packet).calculate()`，通过 `SendDHCP(..., (IPConv, 68))` 发送到客户端 68 端口；追加 `DHCPClient` 并 `SaveDHCPToDb`（L269–L286）。
- **Inform（`b"\x08"`）**：不检查 `Respond_To_Requests`；构造 ACK，`ActualClientIP=CurrentIP`、`GiveClientIP=0.0.0.0`，发到 `(CurrentIP,68)`（L288–L306）。RFC 2131 §4.3.5 的 INFORM 回复通常 `yiaddr=0`，本处行为与此方向一致；但同样无认证。
- **Discover（`b"\x01"`）**：把 `DHCPACK` 构造为 `DHCPOpCode="\x02"`（Offer，Message Type 2），发送到 `(IPConv, 0)`，端口号为 0 是源码原样；对端能否接受取决于客户端/内核实际解复用，不能假定这是合规广播实现（[L308–L325](../上游原文/responder/poisoners/DHCP.py#L308-L325)）。此处直接构造 Offer，不需要先观察真实 OFFER；`ROUTERIP` 可能还是本接口 IP。
- **异常/边界**：整段没有长度检查；如果 DHCP 包太短或 `data[242:243]` 不存在，会抛 `IndexError`，由 `DHCP()` 外层？`DHCP()` 没有 try；`Handle` 的调用栈可能吞异常/core 打印，本文件未展示。`RespondToThisIP` 不能排除来自其他子网或中继的请求；源 IP 校验不能代替交换机 DHCP snooping。

## 6. `SendDiscover`、`SendDHCP` 与 `DHCP()` 循环（L327–L354）

**补写注释**

- `SendDiscover()`（L327–L335）：创建 `AF_INET, SOCK_RAW, IPPROTO_RAW`，设 `SO_BROADCAST=1`；`IPHead` 源 `0.0.0.0`、目的 `255.255.255.255`；`DHCPDiscover.calculate()` 把 ClientMac 设成真实网卡 MAC；UDP 源端口 68、目的端口 67；最后 `sendto(..., ("255.255.255.255", 67))`。在带地址的普通网卡上，客户端源地址 0.0.0.0 可能需要内核允许，文件不检查逻辑接口、源地址绑定或 DHCP 端口权限。
- `SendDHCP(packet, Host)`（L337–L340）：每个响应新建 raw socket 并设广播；已构造好的 IP+UDP+DHCP 字节串直接 `sendto` 到 `Host`。它没有重传、序列号跟踪或对客户端是否已接受 ACK 的确认。
- `DHCP(DHCP_DNS)`（L342–L354）：用 `socket.PF_PACKET, SOCK_RAW`（未指定 `SOCK_RAW` 协议的第三个参数）绑定 `(Interface, 0x0800)`；先主动 `SendDiscover()`，然后无限循环 `recvfrom(65535)`。它检查 `data[0][23:24] == b"\x11"`（IPv4 头的协议字段为 17，即 UDP），解析 TCP/IP 计数偏移，若 UDP 源或目的端口等于 67，则取 IP 源地址作为 `ClientIP`，并以 `data[0][42:]` 调用 `ParseDHCPCode`。
- 该循环只认端口 67，**不检查目的/源 IP 是否广播、是否来自 Relay、是否带 DHCP option 55 等**；VLAN 标签或 IPv6 会使固定偏移失效。收到合法 OFFER 的源 IP 会覆盖全局 `ROUTERIP`，因此“先伪造自己为服务器”还是“利用真实服务器身份”取决于这个竞态和收到包的类型。
- 这是单线程阻塞循环，打印由 `settings.Config.Quiet_Mode` 控制；没有任何持久化租约表，数据库 `SaveDHCPToDb` 记录 MAC、当前 IP 与请求 IP（L281–L285、L301–L304、L320–L324），属于审计痕迹而不是协议状态。

## 7. 静态结论

- Responder 的 DHCP 伪造不改变 IPv4 协议头中“无认证”的事实；它依赖客户端 client 端口 68、事务 ID 回显、服务器 Offer 源地址嗅探与选项字段。最关键的伪装字段是 `ROUTERIP`：先向网络发探测 DISCOVER，再偷听真实服务器 OFFER 的源地址，再用该地址发响应。
- `DHCP_DNS` 切换了两种配置污染路径：伪 DNS（Option 6）或 WPAD（Option 252）；默认全局 DNS 字段为 `0.0.0.0`，实际要启用哪条路径由调用者参数控制。
- 检测此实现时，除了看 DHCP 服务器事件，还应看网络中是否有**同时出现的 OFFER/ACK**、客户端是否收到短租期（10–19 秒）配置、Option 54/源 IP 与实际服务器表项是否一致、以及后来 DNS 查询是否发往异常地址。

## 出处与许可

- 源码：Responder，提交 `424fbe53d6a61824e3c7685fe5f69668721b821e`，GPL-3.0；归档于 [上游原文/responder/poisoners/DHCP.py](../上游原文/responder/poisoners/DHCP.py)，许可证见 [上游原文/responder/LICENSE](../上游原文/responder/LICENSE)。取得日期 2026-12-20。
- 本注释未修改上游源码；短摘录仅为位置参照。
