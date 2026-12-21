# `poisoners/LLMNR.py` 逐段注释

本注释针对 [上游原文 LLMNR.py](../上游原文/responder/poisoners/LLMNR.py)（Responder 提交 `424fbe53d6a61824e3c7685fe5f69668721b821e`，GPL-3.0），全文 127 行。下文把“原文定位/短摘录”与“补写的解释”分开；短摘录仅为定位，完整原码以归档文件为准。所有解释是静态阅读，没有运行该脚本。

## 1. 模块导入与 IPv6 开关（L17–L26）

**原文摘录（L17–L26）**

```python
from packets import LLMNR_Ans, LLMNR6_Ans
from utils import *
# ...
Have_IPv6 = settings.Config.IPv6
```

**补写注释**

- L17 从共享的 `packets.py` 引入两个应答类，类定义不在本文件内；因此只看 `LLMNR.py` 能看到“发什么类”，看不到具体字段布局。本专题不重复保存 `packets.py`，其字段在 [共享归档的 packets.py](../../../../../身份权限/凭据获取与身份攻击/NTLM与认证中继/上游原文/responder/packets.py#L247-L304) 中。
- L20–L23 在 Python 3 使用 `socketserver.BaseRequestHandler`，在 Python 2 使用 `SocketServer.BaseRequestHandler`。请求处理器收到 `self.request` 元组 `(data, socket)`；实际绑定端口与组播成员由核心进程完成，本文件只处理单次请求。
- L26 的 `Have_IPv6` 是**模块导入时**从 `settings.Config.IPv6` 取的快照；后续配置变化不会更新这个局部变量。它决定 L105 的 IPv6 分支能否进入。
- `from utils import *` 提供 `settings`、`RespondToThisHost`、`Parse_IPV6_Addr`、`SavePoisonersToDb`、`NetworkRecvBufferPython2or3`、`NetworkSendBufferPython2or3`、`color`、`text` 等名字，具体实现不在本文件。

## 2. `Parse_LLMNR_Name(data)`（L28–L35）

**原文摘录**

```python
NameLen = data[12]
if (sys.version_info > (3, 0)):
    return data[13:13+NameLen]
else:
    NameLen2 = int(codecs.encode(NameLen, 'hex'), 16)
    return data[13:13+int(NameLen2)]
```

**补写注释**

- LLMNR 报文从 L0 开始是 12 字节 DNS 风格头；`data[12]` 是第一个问题的标签长度，名字字节紧随其后（L13 起）。这里没有读取问题计数、type/class，也不处理压缩指针、多标签名或转义标签。
- Python 3 中 `bytes[12]` 直接是 0–255 的整数，因此 `data[13:13+NameLen]` 得到标签字节。Python 2 的 `str[12]` 是单字符，所以用 `codecs.encode(..., "hex")` 再转成整数；这是 Python 2 兼容写法，不是校验。
- 若 `NameLen` 超过剩余长度，切片会静默变短；若数据长度不足 12 字节，读取 `data[12]` 抛 `IndexError`，由外层裸 `except` 吞掉。
- 返回值是**字节串**，调用者在 L60 再按 latin-1 解码；latin-1 可一对一表示 0–255。

## 3. `IsICMPRedirectPlausible(IP)`（L37–L50）与导入时执行（L52–L53）

**原文摘录**

```python
with open('/etc/resolv.conf', 'r') as file:
    # ... 收集 nameserver ...
    if x != "127.0.0.1" and IsIPv6IP(x) is False and IsOnTheSameSubnet(x,IP) is False:
        print(color("[Analyze mode: ICMP] You can ICMP Redirect on this network.", 5))
```

**补写注释**

- 它读取本机 `/etc/resolv.conf` 的 `nameserver` 行，过滤 `127.0.0.1` 与 IPv6 地址，判断配置 DNS 是否和传入 `IP` 不在同一子网；如果不在同一子网，打印“可能可以做 ICMP Redirect”的提示。
- 这是 **Analyze 模式下的人机提示**，不做实际重定向，也不修改配置；其假设是离网 DNS 响应可被 ICMP 重定向影响，和本文件后续的 LLMNR 投毒是两件事。
- L52–L53 在模块被导入时执行：仅当 `settings.Config.AnalyzeMode` 为真，以 `Config.Bind_To` 为参数运行该检查。它会在启动时对文件系统 `/etc/resolv.conf` 进行只读访问；文件不存在时异常在模块导入阶段抛出，不在 L126 的 `try` 内。

## 4. `class LLMNR.handle()`：进入与过滤（L56–L69）

**原文摘录**

```python
data, soc = self.request
Name = Parse_LLMNR_Name(data).decode("latin-1")
if settings.Config.AnswerName is None:
    AnswerName = Name
else:
    AnswerName = settings.Config.AnswerName
LLMNRType = Parse_IPV6_Addr(data)
if RespondToThisHost(self.client_address[0].replace("::ffff:",""), Name) is not True:
    return None
```

**补写注释**

- `handle` 没有先检查 `len(data)`；它默认核心分发器收到的都是格式足够长的 LLMNR 查询。解析失败在 L126–L127 被直接吞掉。
- `Name` 是从第一个标签截取的字节串；解码成 latin-1 字符串用于匹配规则、日志和构造响应。
- `AnswerName` 默认等于 `Name`（回显查询名）；如果配置为某个固定名字，则问题段仍写查询名、答案段写固定名。该字段来自全局配置，不是每包独立推导。
- `Parse_IPV6_Addr(data)` 的返回值在这个文件里被当作三态使用：真值/精确 `True` 走 IPv4 分支，字符串 `"IPv6"` 走 IPv6 分支，其余忽略。它是否同时查看查询类型与配置以共享实现为准；本文件只展示消费方式。
- `RespondToThisHost(源 IP, Name)` 为 `is not True` 时直接返回；因此 `DontRespondToName`、`RespondTo` 等配置会在发包前生效。`::ffff:` 前缀被去掉，以便 IPv4-mapped IPv6 来源与配置中的 IPv4 匹配。

## 5. IPv4 分支：Analyze 与 Poisoning（L70–L103）

**原文摘录**

```python
if data[2:4] == b'\x00\x00' and LLMNRType:
    if settings.Config.AnalyzeMode:
        # 打印、SavePoisonersToDb(AnalyzeMode=1)，不回复
    elif LLMNRType == True:
        Buffer1 = LLMNR_Ans(Tid=NetworkRecvBufferPython2or3(data[0:2]),
                            QuestionName=Name, AnswerName=AnswerName)
        Buffer1.calculate()
        soc.sendto(NetworkSendBufferPython2or3(Buffer1), self.client_address)
```

**补写注释**

- L71 同时检查 `data[2:4] == b"\x00\x00"` 与 `LLMNRType` 为真。前两字节是 DNS 头里的 flags 高 16 位；对 LLMNR 查询通常为 0，此条件把非零 flags（例如已置 QR 的包或带非零 opcode 的包）排除在本分支之外。这里不解析 flags 的每个位，只做整段字节相等比较。
- Analyze 分支只打印（`Quiet_Mode` 关闭时）并写入数据库，字段 `AnalyzeMode: "1"`；**不发响应**。这适合先观察基线时使用，也解释了为什么在 Analyze 模式下不会造成客户端解析到 Responder。
- 非 Analyze 分支再要求 `LLMNRType == True`；`LLMNRType` 为 `"IPv6"` 或假值时不会进入。
- TTL 来源：`settings.Config.TTL is None` 时不传 TTL，使用应答类默认值；否则把配置 TTL 传给 `LLMNR_Ans`。共享包构造中默认 TTL 为 30 秒（[packets.py L248–L275](../../../../../身份权限/凭据获取与身份攻击/NTLM与认证中继/上游原文/responder/packets.py#L248-L275)）。
- `Tid=data[0:2]` 原样回显查询的 Transaction ID；`NetworkRecvBufferPython2or3` 用于 Python 2/3 之间的字符串/字节转换。`LLMNR_Ans.calculate()` 将 Responder IP 填进 A 记录并计算 RDLENGTH/名字长度。
- `soc.sendto(..., self.client_address)` 使用收到查询的套接字回给查询源地址与源端口，而不是组播。`self.client_address` 是 `(ip, port)`；源端口可能不是 5355（LLMNR 查询方可用任意本地端口），响应必须按 RFC 发到查询源端口。
- 发送后写 `Poisoners` 数据库（`Poisoner: LLMNR`, `SentToIp`, `ForName`, `AnalyzeMode: "0"`），日志包含 `spoofed answer name` 选项；落库发生在 `sendto` 之后，不是发送前。若 `sendto` 抛错，异常被外层吞掉，数据库记录不会写入。

## 6. IPv6 分支（L105–L124）与异常收尾（L126–L127）

**原文摘录**

```python
elif LLMNRType == 'IPv6' and Have_IPv6:
    if settings.Config.TTL == None:
        Buffer1 = LLMNR6_Ans(Tid=..., QuestionName=Name, AnswerName=AnswerName)
    # ...
    Buffer1.calculate()
    soc.sendto(NetworkSendBufferPython2or3(Buffer1), self.client_address)
except:
    pass
```

**补写注释**

- 进入条件有两个：查询被识别成 IPv6 类型且模块导入时的 `Have_IPv6` 为真。若系统只有 IPv4 或未启用 IPv6，即便收到 AAAA 查询也不会走该分支。
- `LLMNR6_Ans` 产生 AAAA 答案：flags 同为 `0x8000`，type 为 `0x001c`（AAAA），TTL 默认 30 秒，地址来自 `RespondWithIPPton()`（见 [packets.py L277–L304](../../../../../身份权限/凭据获取与身份攻击/NTLM与认证中继/上游原文/responder/packets.py#L277-L304)）。数据库里的 `Poisoner` 写作 `LLMNR6`。
- L126–L127 的裸 `except: pass` 会把解析、构造、发送、数据库操作中的所有异常都静默吞掉，包括短包 `IndexError`、`sendto` 网络错误。排障时缺少错误日志会表现为“服务在跑，但没有回应”。
- 本文件没有实现 LLMNR 的冲突检测/名字所有权检查，也没有按 RFC 对“不是自己权威名字”返回空答案；它按配置对收到的查询回自己的 A/AAAA。

## 7. 静态阅读要点

- **可接受条件**：客户端只需看到组播查询，并向其源端口发回匹配 TID/问题名的单播响应；Responder 恰好满足这条最短路径。
- **配置相关行为**：`AnswerName`、`RespondToThisHost`、`TTL`、`IPv6`、`AnalyzeMode`、`Quiet_Mode` 会直接改变是否回复、回复什么名字、TTL 和日志，检测时需要把这些变量考虑在内。
- **未覆盖**：本文件不显示监听 socket 是否加入 224.0.0.252 组播组、端口 5355 绑定及并发模型，这些在共享的 `Responder.py`/`utils.py`；不要把本文件当成完整网络栈实现。

## 出处与许可

- 源码：Responder，提交 `424fbe53d6a61824e3c7685fe5f69668721b821e`，GPL-3.0；归档于 [上游原文/responder/poisoners/LLMNR.py](../上游原文/responder/poisoners/LLMNR.py)，同目录保留上游 [LICENSE](../上游原文/responder/LICENSE)。取得日期 2026-12-20。
- 注释为原创补写，未修改上游正文；短摘录仅用于逐行定位。