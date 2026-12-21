# C2 框架：Empire 监听器、Stager 与配置拆解

本页拆解 [Empire](../Empire/README.md) 的监听器、Stager、Bypass 与 Staging 文档，并对照 [Mythic](../Mythic/README.md) 的文档结构。Empire 与 Mythic 均为公开的 C2/对抗模拟框架，许可为 BSD-3-Clause。页面中的配置值来自上游文档示例，本库没有启动监听器、生成 Stager 或连接任何目标。

## 1. HTTP 监听器：字段与默认值

来源：[Empire/docs/listeners/http.md](../Empire/docs/listeners/http.md)。上游说明 HTTP 监听器以 HTTP/HTTPS 的 GET/POST 在 Agent 与服务器之间传递数据，默认端口为 HTTP 80、HTTPS 443，可按需更改。原文列出的关键配置项整理如下，含义与检测意义为本库补写：

| 字段（原文名称） | 原文说明 | 读取/检测时的意义（本库补写） |
| --- | --- | --- |
| Staging Key | 用于协商会话密钥并分配 Session ID | 预共享密钥；同一监听器生成的多个 Stager 共享它，泄露后可解密 staging 流量 |
| Delay & Jitter | Delay 为回连间隔秒数；Jitter 为 0–1 的随机系数 | 心跳周期与抖动可在 NetFlow/代理日志中观察；固定周期或异常规律的 GET/POST 是候选特征 |
| DefaultLostLimit | 连续未回连次数达到该值后 Agent 退出 | 影响失联主机上的残留时间，用于估计清理窗口 |
| Default Profile | 端点、请求头、User-Agent，以 `\|` 分隔 | 决定 URI 与请求头形态；与 IIS 默认页混淆时重点看 URI 集合与 UA 一致性 |
| 自定义请求头 | 原文示例 `Server:Microsoft-IIS/7.5` | 响应头伪装；与真实 IIS 的报头顺序、错误页差异可作指纹 |
| JA3 Evasion | 原文链接 BC Security 的 JA3 研究 | 客户端 TLS 指纹随机化/伪装；单看 JA3 告警需结合证书与流量周期 |
| CertPath / KillDate / WorkingHours / Cookie / UserAgent / Proxy / ProxyCreds | HTTPS 证书、到期自动退出日期、工作时段、Cookie 名、UA、代理 | 工作时段与到期日限制了活动窗口；证书自签名、有效期异常可作网络线索 |

原文给出的默认 Profile 示例（原样摘录）：

```plaintext
/admin/get.php,/news.php,/login/process.php|Mozilla/5.0 (Windows NT 6.1; WOW64; Trident/7.0; rv:11.0) like Gecko
```

读取方式：`|` 左侧是三个 URI 路径，右侧是伪造的 IE11/Windows 7 兼容 UA；请求头示例为：

```plaintext
Server:Microsoft-IIS/7.5
```

原文还说明直接访问监听器时会返回类似 IIS7 的默认响应页（配图 `welcome.png` 已原样保存在 [Empire/docs/.gitbook/assets/welcome.png](../Empire/docs/.gitbook/assets/welcome.png)）。分析时要区分“HTTP 响应伪装成 IIS”和“TLS 指纹、证书、请求节奏仍不匹配”这两层。

## 2. Malleable C2：配置块与实际生效范围

来源：[Empire/docs/listeners/malleable-c2.md](../Empire/docs/listeners/malleable-c2.md)。要点（原文声明）：

- Malleable C2 通过 profile 脚本告诉监听器如何存放、解释和提取数据；Empire 复用 Cobalt Strike 的 profile 格式，由 BC-SECURITY 从 Johneiser 的 Python 2.7 解析器重构而来。
- 当前可读入的块：`Global Options`、`HTTP/S`、`http-config`、`https-certificate`；Cobalt Strike 4.0 的 `stage`、`process-inject`、`post-ex` 等块尚未接入。
- 7.0 起 `http-config` 的行为：`trust_x_forwarded_for`（默认 `false`）控制是否解析并校验 `X-Forwarded-For`；`block_useragents` 用 `fnmatch` 通配拒绝匹配的 User-Agent，并返回统一的 IIS 7.5 404；`header` 合并进每个响应；`set headers` 的顺序会被解析但尚未强制执行。
- `https-certificate` 块为**只解析**：证书仍从监听器的 `CertPath` 加载，启动时会打印警告；不会按块内字段在运行期生成证书。
- 7.0 新增 `host_stage` 指令（`set host_stage "false";`）可关闭监听器的 stager URI，默认 `true` 保持旧 profile 行为；序列化 profile 带 schema 版本，C#（Sharpire）与 Go（Gopire）Agent 在解析前校验，版本不匹配会拒绝。
- 同一实例一次只能加载一个 profile；内建 profile 位于 `empire/server/data/profiles`。

分析用法（本库补写）：评估一份 profile 时先确认它针对哪个 Empire 版本（6.0/7.0 行为不同），再逐块核对哪些字段会改变线上流量、哪些只是被解析。例如 `https-certificate` 仅解析，所以证书仍取决于 `CertPath`，不能据 profile 文本推断证书字段；`block_useragents` 会让匹配 UA 收到 404，可被用来区分扫描器与正常客户端。

## 3. Bypasses：按语言匹配的启动前拼接

来源：[Empire/docs/settings/bypasses.md](../Empire/docs/settings/bypasses.md)。原文说明：Bypass 存放在 `/empire/server/bypasses/` 的 YAML 中，含 `language:` 字段；PowerShell bypass 要求 PowerShell 3 及以上，Python bypass 只在启动器语言匹配时拼接。Bypass 只在语言匹配时注入启动器，不匹配会被跳过并记录日志。

原文“Bundled Bypasses”表（摘录，用途为上游描述）：

| 名称 | 语言 | 上游描述的用途 |
| --- | --- | --- |
| `etw` | powershell | Disables ETW logging via reflection |
| `mattifestation` | powershell | Reflective AMSI disable (PS session) |
| `Liberman` | powershell | AMSI buffer patching |
| `RastaMouse` | powershell | AMSI memory patching |
| `ScriptBlockLogBypass` | powershell | Disables ScriptBlock logging |
| `SafeChecksPS` | powershell | PowerShell 低于 3 时中止启动器，并关闭 `Expect: 100-Continue` |
| `SafeChecksPython` | python | 在运行 Little Snitch 的 macOS 主机上退出启动器 |

默认 Bypass 配置示例（原文 YAML，原样摘录）：

```yaml
database:
  defaults:
    bypasses:
      - mattifestation
      - etw
```

单个 Bypass 的 YAML 结构（原文示例）：

```yaml
name: ''
authors:
  - ''
description: ''
comments:
  - ''
language: powershell
min_language_version: '3'
script: ''
```

注释（本库补写）：`language` 决定注入目标；`min_language_version` 是最低 PowerShell 版本门槛；`script` 为拼接进启动器的代码。`SafeChecksPS`/`SafeChecksPython` 在 7.0 中取代旧的按 Stager `SafeChecks` 选项，旧默认启用的行为现在需要显式加入 `Bypasses`。检测时，这些名称是配置层概念，不是网络特征；可观测的是启动器执行后 4104/AMSI/ETW 遥测是否缺失（见 [01-AMSI与ETW](01-AMSI与ETW：检测接口、绕过记录与观测线索.md)），以及同源 Stager 在不同主机上的遥测差异。

## 4. Stager：Office 宏与 C# 编译链

来源：[Empire/docs/stagers/office-macro.md](../Empire/docs/stagers/office-macro.md) 与 [csharp.md](../Empire/docs/stagers/csharp.md)。

Office 宏 Stager（原文流程，`windows/macro`）：

1. 按所选 `Language`（`powershell`、`ironpython`、`csharp`）生成 stage0 启动器；`powershell` 走 `generate_launcher`，另两者走 `generate_exe_oneliner_routed`，并应用 `Bypasses`、`Base64` 与（仅 PowerShell）`Obfuscate`/`ObfuscateCommand`。
2. 启动器按约 50 字符切块，拼成 VBA 字符串连接形式。
3. 按 `Trigger`/`DocType` 生成对应生命周期的 `Sub`/`Function`（Word 为 `AutoOpen`/`AutoClose`，Excel 为 `Workbook_Open`/`Workbook_BeforeClose`），通过 `CreateObject("WScript.Shell").Run(...)` 执行。
4. 启用 `OutlookEvasion` 时，前置 WMI 查询检查特定 `IdentifyingNumber` 与已知沙箱磁盘大小，命中则 `End` 退出。

兼容性（原文）：`windows/macro` 支持 Office 97-2003 与 2007+；`osx/macro`（内部名 AppleScript）按 Mac Office 15.26 之前/之后区分 `Declare` 调用 `libc.dylib` 的写法（`system()` 对旧版，`popen()` 包装对 15.26+），只支持 `python`；`multi/macro` 用 `#If Mac Then ... #Else ... #End If` 同时嵌入 Windows PowerShell 与 Mac Python 载荷，可选 `PixelTrackURL` 回连标记 `Mac2011`/`Mac2016`/`Windows`。

C# Stager（原文流程，`windows/csharp_exe`）：`Language` 选三条模板之一——`powershell` 用 `CSharpPS.yaml`（C# 包装进程内 `PowerShell.Create().AddScript(...).Invoke()`）、`ironpython` 用 `CSharpPy.yaml`、`csharp`（默认）用 `Sharpire.yaml` 直接渲染为原生 C# Agent；`DotNetVersion` 仅取 `net40`/`net45`，各模板支持的框架不同（`CSharpPS`: Net40/Net35；`CSharpPy`: Net40；`Sharpire`: Net40/Net45）；`Staged` 只影响 `powershell`/`ironpython` 路径；`--confuse` 调用 ConfuserEx 2 做混淆，`csharp`/`ironpython` 的混淆由全局 C# 混淆配置控制。

检测线索（本库补写，非上游声明）：

- Office 侧：`WINWORD.EXE`/`EXCEL.EXE` 派生 `powershell.exe`、`wscript.exe`、`cmd.exe` 或 `mshta.exe`；WMI `Win32_Process.Create` 调用（`multi/macro` 的 Windows 分支）；宏启用告警与 4104 中约 50 字符拼接的长字符串、`CreateObject("WScript.Shell")`、`AutoOpen`/`Workbook_Open` 结构。
- 编译与加载侧：Roslyn/`csc.exe` 编译痕迹、临时目录中的 `.exe`/`.dll`、`CSharpPS` 包装器的 `AddScript`/`Invoke` 调用栈；`DotNetVersion` 与可执行文件头中的 CLR 版本可用于缩小版本范围。
- 沙箱规避逻辑：WMI 查询 `Win32_ComputerSystemProduct.IdentifyingNumber` 或磁盘大小异常查询，是 `OutlookEvasion` 流程的可观测副产品。

## 5. SMB 监听器与 Staging 会话协商

[SMB 监听器](../Empire/docs/listeners/smb.md)（原文）：点对点转发器，经 SMB 命名管道中继 Agent 流量，用于内部跳板；当前仅支持 IronPython Agent。配置项为承载 SMB 服务的现有 Agent 与 `PipeName`（默认 `empire_pipe`）。原文建议选择融入环境的管道名——对应防守方应把非系统进程创建的命名管道监听、`\\.\pipe\*` 访问与异常 SMB 会话列为线索。

[Staging](../Empire/docs/agents/staging.md)（原文声明）：Empire 使用加密密钥交换（EKE）；现代实现中所有 Agent 用 Diffie-Hellman，预共享 staging key 以 AES-256-GCM 加密路由包，双方用绑定交换转录（transcript）的 Ed25519 证书互相认证，DH 共享秘密经 HKDF-SHA256 派生出 256 位会话密钥，AES-CBC 载荷层再分别派生 AES 与 HMAC 子密钥（`empire-enc`/`empire-mac`）。流程分三段：

```text
Stage 0  Client → Server: GET /<stage0>（携带 staging key）
         Server → Client: 加密 stager（PSK + AES-256-GCM，大小写随机化）
Stage 1  Client → Server: DH 公钥 + 对 "empire-stage1-agent || client_pub" 的证书
         Server → Client: nonce + DH 公钥 + 会话 ID + 对 "empire-stage1-server || session_id || nonce || server_pub" 的证书
         双方验证证书后派生会话密钥；验证失败则中止
Stage 2  Client → Server: 加密的系统信息
         Server → Client: 完整 Agent（含密钥、延迟、路由配置），随后进入任务轮询
```

这些是上游文档的设计说明，本库未抓包验证。分析网络流量时，能直接观察的仍是：首次 GET 请求的 URI、后续 POST/GET 周期、TLS 指纹与证书、内容长度分布和响应页面伪装；协议内部证书字段不透明时不要仅凭 payload 长度下结论。

## 6. Mythic：同类框架的文档结构

[Mythic README](../Mythic/README.md) 与文档站索引（[总览](../Mythic/documentation-docker/content/_index.md)、[Agents](../Mythic/documentation-docker/content/Agents/_index.md)、[C2 Profiles](../Mythic/documentation-docker/content/C2%20Profiles/_index.md)、[Wrappers](../Mythic/documentation-docker/content/Wrappers/_index.md)）体现了另一类 C2 的组织方式：Agent（植入体）、C2 Profile（通信配置，可替换为 HTTP/S、SMB 等）与 Wrapper（输出封装，如生成特定格式载荷）分离；README 提供安装与基础使用说明，文档站按上述三类索引。完整内容见原文；本目录只保存索引页与 README，未复制其文档站全部页面。与 Empire 的对照点：Empire 把监听器、Stager 与 Bypass 放在服务端配置中，Mythic 把通信配置（C2 Profile）与载荷封装（Wrapper）拆成独立组件，评估网络特征时应分别落到“Profile 的流量形态”和“Wrapper 的落盘/加载形态”。

## 7. 汇总与边界

- **来源声明**：第 1–6 节中带“原文”字样的字段、流程、版本行为与配置片段来自 Empire `51d6a6a5` 与 Mythic `94fc3df4` 的文档；版本行为以 Empire 7.0 文档为准。
- **本库补写**：字段的检测意义、误报/区分方法、检测线索与对照结论。未部署 Empire、Mythic，也未生成真实的 Stager。
- **检测关联**：网络侧见 [Suricata 流量检测](../../../../检测响应/网络入侵检测/Suricata官方手册/README.md)（文档许可 CC BY-NC 4.0，仅本地保存）；主机侧见 [Sysmon 日志采集](../../../../检测响应/Sysmon日志采集/README.md)、[Sigma 规则](../../../../检测响应/Sigma规则/README.md) 与 [ATT&CK T1071](../MITRE-ATTACK/网页转换稿/T1071.md)；对抗测试见 [控制通道与远程任务](../../../../网络流量/控制通道与远程任务/README.md)。
