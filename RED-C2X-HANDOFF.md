# C2 与免杀代码卡需求（R-C2X）

本清单承接原 RED-HANDOFF 中 C2（第三十二节）、本地免杀（第二十三节）、免杀进阶（第三十四节）里按代码卡交付的条目，以及新增的白加黑分支，拆成“一条函数调用链 / 一个具体变体 = 一张代码卡”的粒度。卡头、代码单元、构建/校验与收尾字段按 [数据契约](项目文档/数据契约.md) 的「代码卡」一节；原 RED-HANDOFF 中这些行已删除，旧编号中属代码卡的项不再复用，未移出的命令卡与方法/矩阵类条目仍留在原表。

- 编号 `R-C2X-xx` 只用于认领与交接，不写进卡文件名，不建磁盘索引；卡文件按语义命名，放在各节首给出的 `代码卡/` 目录，写完把该行状态改为 `已交付` 并回填实际链接，目录 README 同步列卡名与一句话用途。
- 每行对应一张卡；「调用链 / 关键 API 与步骤」是源码骨架，写卡须落实成可编译/可运行单元并配注释，只解释实际用到的参数与分支。卡名后括号内是相对节首目录的目标文件。
- 证据状态写卡时确定：无隔离靶场实测的只能标 `文档核对`（对照官方文档或库内源码）或 `静态摘录`；标 `靶场实测` 须有 `work/` 原始输出，正式卡只留卡头标签。检测观测回填 ATT&CK technique ID 并链接库内检测映射。
- 安全边界：全部仅限已授权隔离靶场、自有进程或本地模拟环境；不写真实 C2 地址、凭据、密钥；白加黑只用自备程序或可公开获取的合法宿主演示加载链路，签名相关只写自签证书与签名校验判读，不写伪造他人签名的步骤，不提供针对第三方软件真实投毒的做法。

## 一、C2 控制通道与植入体骨架

建议目录：`知识库/网络流量/控制通道与远程任务/代码卡/`

| 编号 | 卡名与目标文件 | 调用链 / 关键 API 与步骤 | 前提与占位符 | 检测观测 |
| --- | --- | --- | --- | --- |
| R-C2X-01 | HTTP beacon 轮询（WinHTTP）（`beacon/HTTP轮询WinHTTP.md`） | `WinHttpOpen → WinHttpConnect → WinHttpOpenRequest → WinHttpAddRequestHeaders → WinHttpSendRequest → WinHttpReceiveResponse → WinHttpQueryHeaders → WinHttpReadData → 解析任务 → Sleep(interval±jitter) → 回到 WinHttpOpenRequest`；结果用 POST 回传，处理超时、404、空响应与重连退避 | C++17、WinHTTP；Windows 10/11 x64；`<C2_HOST>`、`<C2_PORT>`、`<URI_GET>`、`<URI_POST>`、`<BEACON_INTERVAL>`、`<JITTER>`；出站 80/443 可达 | Sysmon 3/22 周期连接；DNS/代理日志；固定 UA 与 JA3/JA4；WinHTTP ETW |
| R-C2X-02 | HTTPS beacon 与会话封装（WinINet）（`beacon/HTTPS会话WinINet.md`） | `InternetOpen → InternetConnect(INTERNET_SERVICE_HTTP, INTERNET_FLAG_SECURE) → HttpOpenRequest → HttpSendRequest → InternetQueryDataAvailable → InternetReadFile → InternetCloseHandle`；说明默认证书校验与关闭校验的靶场条件 | C++17、WinINet；`<C2_HOST>`、`<C2_PORT>`、`<USER_AGENT>`、`<URI>` | TLS 指纹 JA3/JA4、SNI、证书异常；WinINet ETW |
| R-C2X-03 | Sliver HTTP C2 会话与信封编解码（`sliver/HTTP会话与信封.md`） | 对照库内 `Sliver/server/c2/http.go`、`envelope_reader.go`、`encoders/encoders.go`：`HTTP 处理入口 → readEnvelope → 解密/解压 → protobuf 解包 → 任务处理 → 写响应`，含 nonce 头、session 绑定与分块响应 | Go 1.21+；仅本地隔离部署；`<C2_HOST>`、`<ENCODER_KEY>` | 链接库内 Sliver 机制拆解与检测映射；JA3/JA4、HTTP 头顺序 |
| R-C2X-04 | Sliver DNS C2 标签编码与分片（`sliver/DNS标签编码与分片.md`） | 对照 `Sliver/server/c2/dns.go`：任务/结果编码 → 按 DNS 标签长度切分 → 构造 FQDN 子域 → A/AAAA/TXT 查询 → 按 seq 重组；处理丢片、TTL 与字符集 | Go 1.21+；自建权威域或本地解析器；`<DNS_DOMAIN>`、`<DNS_SERVER>`、`<CHUNK_SIZE>` | DNS 查询频率、子域长度与熵、TXT 响应异常、解析器日志 |
| R-C2X-05 | Caldera HTTP/DNS 接触点服务（`caldera/HTTP接触点服务.md`） | 对照 `Caldera/app/contacts/contact_http.py`、`contact_dns.py`：`beacon → ability 匹配 → 下发指令 → 回传结果`，`run_contact` 轮询与下次联系时间计算，`encryption`/`jitter` 字段 | Python 3.10+；本地隔离；`<C2_HOST>`、`<C2_PORT>`、`<BEACON_INTERVAL>`、`<JITTER>` | HTTP 服务端日志、`/api/rest` 重复请求特征、DNS 轮询周期 |
| R-C2X-06 | TCP 反向 shell 与监听骨架（WinSock2）（`channel/TCP反向Shell.md`） | `WSAStartup → socket → connect`；`CreatePipe` 建三管道 → `CreateProcess(CREATE_NO_WINDOW)` + `STARTUPINFO.hStd*` → `ReadFile`/`WriteFile` 双向转发；对端 `bind → listen → accept` | C++17、WinSock2；仅自有进程或靶场；`<C2_HOST>`、`<C2_PORT>` | Sysmon 3/1、防火墙日志、明文流量特征 |
| R-C2X-07 | 命名管道 P2P 通信（`channel/命名管道P2P.md`） | 服务端 `CreateNamedPipe → ConnectNamedPipe → ReadFile/WriteFile`；客户端 `CreateFile(\\\\.\\pipe\\<PIPE_NAME>) → WriteFile/ReadFile`；字节模式与 `PIPE_NOWAIT` 取舍 | C++17；`<PIPE_NAME>`；同机或 SMB 可达；仅靶场 | Sysmon 17/18、管道访问事件、5140 网络登录 |
| R-C2X-08 | WebSocket C2 收发（`channel/WebSocketC2.md`） | `WinHttpWebSocketCompleteUpgrade → WinHttpWebSocketSend/Receive → WinHttpWebSocketClose`；文本/二进制帧选择、心跳、断线重连与代理设置 | C++17、WinHTTP；`<C2_HOST>`、`<C2_PORT>`、`<URI>` | Upgrade 请求头、代理日志、长连接心跳、JA3/JA4 |
| R-C2X-09 | 云 SaaS API 轮询通道（`channel/云SaaS轮询.md`） | 轮询 GitHub Gist/Issues、Slack、S3、Notion：`GET 任务 → 解析 JSON → 执行 → POST 结果`；`GetTickCount64` 抖动、`If-None-Match`/`ETag` 条件请求降特征 | 任意 HTTP 客户端；授权测试账号与私有空间；`<SAAS_TOKEN>`、`<CHANNEL_ID>`、`<POLL_INTERVAL>` | 云审计日志、出站域名、令牌权限与作用域 |
| R-C2X-10 | 云函数/Serverless C2 端点（`channel/云函数C2.md`） | Lambda Function URL/API Gateway 或 Worker 作轮询端点：`GET /poll?id=<IMPLANT_ID> → 204 或任务 → POST /result`；说明 15 分钟超时、冷启动、配额 | Python/JS/Go；授权云账号或本地模拟；`<FUNCTION_URL>`、`<IMPLANT_ID>`、`<AUTH_TOKEN>` | CloudTrail/CloudWatch、API 网关访问日志、出站域名 |
| R-C2X-11 | 重定向器过滤与转发（nginx/iptables）（`redirector/nginx与iptables规则.md`） | nginx `map $http_user_agent` + `if` + `proxy_pass` + `proxy_next_upstream`；iptables `PREROUTING DNAT` 转发与 `-m recent` 限速；TLS 终止、SNI 判断、未命中回退诱饵站 | nginx 1.24+、iptables；`<C2_HOST>`、`<C2_PORT>`、`<ALLOWED_UA>`、`<DECOY_HOST>`；自有域名与证书 | 代理日志、TLS 证书/SNI、响应差异；`nginx -t` 校验 |
| R-C2X-12 | DNS 与 DoH 隧道客户端骨架（`channel/DNS与DoH隧道.md`） | 传统 DNS：`DnsQuery_A` 查询子域 → 解析 TXT/A；DoH：`WinHttpOpenRequest(POST application/dns-message)` + base64url；序列号、分片重组、超时重传 | C++17；自建域或本地解析器；`<TUNNEL_DOMAIN>`、`<RESOLVER_IP>`、`<CHUNK_SIZE>` | 解析日志、到公共解析器的 DoH 连接、TXT/EDNS 异常 |
| R-C2X-13 | Malleable C2 Profile http-get/http-post（`profile/MalleableHTTP块.md`） | `http-get { set uri "..."; client { header ...; metadata { ... } }; server { output { ... }; header ... } }` 与 `http-post` 对应块；`sleep`/`jitter`/`useragent`；用 `c2lint` 校验 | Cobalt Strike profile 语法；仅自有许可副本或公开模板改写；`<C2_HOST>`、`<URI>`、`<SLEEP_MS>` | profile 派生特征：固定 URI/UA/头顺序；链接检测映射；`c2lint` 通过 |

## 二、进程注入与执行链

建议目录：`知识库/检测响应/免杀与终端规避/代码卡/注入/`

| 编号 | 卡名与目标文件 | 调用链 / 关键 API 与步骤 | 前提与占位符 | 检测观测 |
| --- | --- | --- | --- | --- |
| R-C2X-14 | CreateRemoteThread 远程线程加载 DLL（`CreateRemoteThread加载DLL.md`） | `OpenProcess(PROCESS_CREATE_THREAD、PROCESS_QUERY_INFORMATION、PROCESS_VM_OPERATION、PROCESS_VM_WRITE) → GetModuleHandleW("kernel32.dll") → GetProcAddress("LoadLibraryW") → VirtualAllocEx(MEM_COMMIT、MEM_RESERVE、PAGE_READWRITE) → WriteProcessMemory(UTF-16 路径) → CreateRemoteThread → WaitForSingleObject → GetExitCodeThread → VirtualFreeEx → CloseHandle` | C++17、MSVC x64；Windows 10/11 x64；注入方与目标同架构；`<TARGET_PID>`、`<DLL_PATH>`；目标非 PPL/受保护进程 | Sysmon 8、10（PROCESS_VM_WRITE）、7（Image loaded）；EDR 的 `OpenProcess→VirtualAllocEx→WriteProcessMemory→CreateRemoteThread` 调用链 |
| R-C2X-15 | CreateRemoteThread 远程线程写 shellcode（`CreateRemoteThread写Shellcode.md`） | `OpenProcess → VirtualAllocEx(PAGE_READWRITE 或 PAGE_EXECUTE_READWRITE) → WriteProcessMemory → VirtualProtectEx(PAGE_EXECUTE_READ) → CreateRemoteThread → WaitForSingleObject`；对比直接 RWX 与先 RW 后改保护的无痕差异 | C++17；`<TARGET_PID>`、`<SHELLCODE_FILE>`；shellcode 仅自备/靶场；位数匹配 | Sysmon 8/10；内存扫描（RWX/无映像可执行页）；`VirtualProtectEx` 遥测 |
| R-C2X-16 | NtCreateThreadEx / RtlCreateUserThread 远程线程（`NtCreateThreadEx与RtlCreateUserThread.md`） | `OpenProcess → NtAllocateVirtualMemoryEx → NtWriteVirtualMemory → GetProcAddress(ntdll, "NtCreateThreadEx") → NtCreateThreadEx(THREAD_ALL_ACCESS, ...)`；对照经 `RtlCreateUserThread` 的等价路径 | C++17；`<TARGET_PID>`、`<SHELLCODE_FILE>`；`ntdll.dll` 调用需按系统版本核对签名 | 线程创建遥测（ETW/EDR，Sysmon 8 不覆盖全部原生调用）；内存写入与可执行页 |
| R-C2X-17 | QueueUserAPC 注入（`QueueUserAPC注入.md`） | `OpenProcess(PROCESS_VM_OPERATION、PROCESS_VM_WRITE) → OpenThread(THREAD_SET_CONTEXT) → VirtualAllocEx → WriteProcessMemory → QueueUserAPC → 等待目标线程进入可告警等待（`SleepEx`/`NtTestAlert` 目标行为）` | C++17；`<TARGET_PID>`、`<TID>`、`<SHELLCODE_FILE>`；目标须有可告警线程 | Sysmon 8/10；APC 相关遥测；跨进程内存写入 |
| R-C2X-18 | Early Bird APC 注入（`EarlyBird注入.md`） | `CreateProcess(CREATE_SUSPENDED、CREATE_UNICODE_ENVIRONMENT) → NtQueryInformationProcess(ProcessBasicInformation) → NtReadVirtualMemory(PEB→ImageBaseAddress) → NtUnmapViewOfSection 或 VirtualAllocEx → WriteProcessMemory(shellcode) → QueueUserAPC/NtQueueApcThread → ResumeThread` | C++17；`<PAYLOAD_PATH>`、`<SHELLCODE_FILE>`；子进程由本卡创建 | Sysmon 1/8/25；映像基址与磁盘文件不一致；进程创建后立即远程写入 |
| R-C2X-19 | NtMapViewOfSection 跨进程映射注入（`Section映射注入.md`） | `OpenProcess → NtCreateSection(SEC_COMMIT、PAGE_EXECUTE_READWRITE) → NtMapViewOfSection(目标进程) → 直接写映射视图或 memcpy → NtUnmapViewOfSection → RtlCreateUserThread` | C++17；`<TARGET_PID>`、`<SHELLCODE_FILE>` | 进程句柄与 Section 对象遥测；匿名可执行内存映射 |
| R-C2X-20 | Process Hollowing 映像替换（`ProcessHollowing.md`） | `CreateProcess(CREATE_SUSPENDED) → NtQueryInformationProcess(ProcessBasicInformation) → NtReadVirtualMemory(PEB→ImageBaseAddress) → NtUnmapViewOfSection → VirtualAllocEx(原基址, SizeOfImage) → WriteProcessMemory(PE 头与各节) → SetThreadContext(入口点) → ResumeThread` | C++17；`<HOST_EXE>`、`<PAYLOAD_PE>`；同一可执行映像做替身时位数匹配 | Sysmon 1/25（ProcessTampering）；映像路径与内存内容不符；4688 与模块加载差异 |
| R-C2X-21 | Process Ghosting（`ProcessGhosting.md`） | `CreateFile(临时文件, DELETE) → 写 payload PE → NtSetInformationFile(FileDispositionInformation) 置删除挂起 → NtCreateSection(SEC_IMAGE) → 关闭文件句柄 → NtCreateProcessEx(Section) → 构造进程参数后 NtCreateThreadEx` | C++17；`<PAYLOAD_PE>`；仅靶场 | 进程由 Section 创建、磁盘无可执行文件对应；内核/EDR 进程创建遥测 |
| R-C2X-22 | Process Doppelganging（TxF 事务）（`ProcessDoppelganging.md`） | `CreateTransaction → CreateFileTransacted → NtWriteFile → NtCreateSection(SEC_IMAGE) → NtRollbackTransaction → NtCreateProcessEx(Section) → NtCreateThreadEx` | C++17；`<PAYLOAD_PE>`；仅靶场；较新系统对 TxF 有限制 | 事务 API（`CreateTransaction`/`CreateFileTransacted`）遥测；进程映像与磁盘不符 |
| R-C2X-23 | Process Herpaderping（`ProcessHerpaderping.md`） | `CreateFile → 写 PE → NtCreateSection(SEC_IMAGE) → 关闭文件句柄 → 重新打开文件并覆写为另一内容 → NtCreateProcessEx(Section) → NtCreateThreadEx` | C++17；`<PAYLOAD_PE>`、`<DECOY_FILE>`；仅靶场 | 映像加载后磁盘文件被改写；Sysmon 11/2；签名与映像校验不一致 |
| R-C2X-24 | Module Stomping 与 Phantom DLL（`ModuleStomping.md`） | `LoadLibrary(合法 DLL) → 取模块基址与节范围 → VirtualProtect(.text, PAGE_READWRITE) → memcpy(shellcode) → VirtualProtect(PAGE_EXECUTE_READ) → CreateThread/触发调用`；对照「释放后再加载同名 DLL」的 Phantom DLL 变体 | C++17；`<TARGET_PID>`（跨进程）或本进程演示；`<SHELLCODE_FILE>`、`<DECOY_DLL>` | 模块加载后代码页被改写；Sysmon 7/内存完整性；已加载镜像哈希不符 |
| R-C2X-25 | PoolParty 线程池注入（`PoolParty线程池注入.md`） | 定位目标进程 `WorkerFactory` 与线程池结构（版本相关结构体偏移）→ `NtAllocateVirtualMemoryEx` → `NtWriteVirtualMemory` 写入伪造任务与起始例程 → 通过已有池线程队列触发 | C++17；`<TARGET_PID>`、`<SHELLCODE_FILE>`；仅 Windows 10/11 已知版本 | 无线程创建的异常执行；线程池结构写入与私有内存页 |
| R-C2X-26 | ThreadlessInject 无远程线程注入（`ThreadlessInject.md`） | `VirtualAllocEx → WriteProcessMemory → VirtualProtectEx(PAGE_EXECUTE_READWRITE) → 选取目标模块高频导出函数 → 覆写入口跳转到 shellcode → 等待目标自然调用` | C++17；`<TARGET_PID>`、`<SHELLCODE_FILE>`；目标函数需被稳定调用 | 已加载模块代码页修改、导出函数完整性校验、内存扫描 |
| R-C2X-27 | KernelCallbackTable 注入（`KernelCallbackTable注入.md`） | `OpenProcess → NtQueryInformationProcess(ProcessBasicInformation) → NtReadVirtualMemory(PEB→ProcessParameters→KernelCallbackTable) → VirtualAllocEx/WriteProcessMemory 写 shellcode → NtWriteVirtualMemory 覆写回调表槽位（如 `__fnCOPYDATA`）→ 向目标窗口 `SendMessage` 触发` | C++17；`<TARGET_PID>`、`<SHELLCODE_FILE>`；目标需有消息循环 | 跨进程 PEB 读、回调表内存写、跨进程 SendMessage |
| R-C2X-28 | 反射式 DLL 加载（反射加载器骨架）（`反射式DLL加载.md`） | 内存中解析 PE：`取 ImageBase → 处理重定位 → 解析导入表并 LoadLibrary/GetProcAddress → 逐节复制到 VirtualAlloc 内存 → 调 DllMain(DLL_PROCESS_ATTACH)`；对照 sRDI 的转换与远程线程注入变体 | C++17；`<REFLECTIVE_DLL>` 或手工构造的最小 PE；仅靶场 | Sysmon 7 缺失的无模块加载执行；无文件来源的 `.dll` 映射；EDR 反射加载检测 |

## 三、防御规避、加载器与内存（AMSI、ETW、系统调用、睡眠混淆）

建议目录：`知识库/检测响应/免杀与终端规避/代码卡/规避/`

| 编号 | 卡名与目标文件 | 调用链 / 关键 API 与步骤 | 前提与占位符 | 检测观测 |
| --- | --- | --- | --- | --- |
| R-C2X-29 | AMSI AmsiScanBuffer 内存补丁（`AMSI/AmsiScanBuffer补丁.md`） | `LoadLibraryW("amsi.dll") → GetProcAddress("AmsiScanBuffer") → VirtualProtect(PAGE_EXECUTE_READWRITE) → 写入补丁（返回 `E_INVALIDARG=0x80070057` 的桩） → VirtualProtect 恢复原权限`；对照库内 `AmsiScanBufferBypass` 的写法与 C# 版本 | C++17 或 C#；Windows 10/11 x64；PowerShell 5.1 适用性须注明；靶场进程 | AMSI operational 日志缺失/异常；amsi.dll 内存修改；EDR 内存扫描；脚本块日志对照 |
| R-C2X-30 | AMSI 初始化失败与反射降级（`AMSI/AMSI反射降级.md`） | PowerShell 5.1：`[Ref].Assembly.GetType('System.Management.Automation.AmsiUtils')` 取字段 `amsiContext`/`amsiInitFailed` → `SetValue` 置位；对照 `-Version 2` 降级与 ConstrainedLanguage 前提 | PowerShell 5.1；无约束语言模式；靶场会话；`<PATCH_FIELD>` 说明适用版本 | 400/4104 脚本块日志、PowerShell  Operational；进程命令行含 `-Version 2`；AMSI 初始化失败事件 |
| R-C2X-31 | ETW EtwEventWrite 补丁（`ETW/EtwEventWrite补丁.md`） | `GetProcAddress(ntdll, "EtwEventWrite") → VirtualProtect → 覆写为 `xor eax,eax; ret`（返回 0） → 恢复权限`；说明受影响与不受影响的 Provider 与 .NET/系统事件差异 | C++17；Windows 10/11 x64；仅靶场进程 | EtwEventWrite 代码页改写；遥测断档（缺 .NET/AMSI 关联事件）；ETW 自检与 EDR |
| R-C2X-32 | ETW EtwEventWriteFull 与 NtTraceEvent 变体（`ETW/NtTraceEvent与EtwEventWriteFull.md`） | 对照 `ntdll!EtwEventWriteFull`、`ntdll!NtTraceEvent` 的补丁位置与返回码；说明内核态 TI 与 `EtwpEventWriteFull` 路径不受用户态补丁影响 | C++17；Windows 10/11 x64；靶场进程 | 同上；不同 API 补丁对应的遥测覆盖差异 |
| R-C2X-33 | SysWhispers3 直接/间接系统调用（`syscall/SysWhispers3直接与间接.md`） | 生成汇编桩：`mov r10, rcx; mov eax, <SSN>; syscall; ret`；直接方式用户态汇编执行 `syscall`，间接方式跳到 `ntdll!Nt*` 内的 `syscall; ret`；依次调用 `NtAllocateVirtualMemory`、`NtWriteVirtualMemory`、`NtCreateThreadEx` 完成注入 | C++17、MASM/NASM；Windows 10/11 x64；SSN 表随系统版本更新 | 调用栈缺少 ntdll 返回帧；syscall 指令来自非 ntdll 内存；用户态钩子与 EDR 遥测缺失 |
| R-C2X-34 | Halo's Gate / Hell's Gate SSN 解析（`syscall/SSN解析.md`） | 读 `ntdll` 导出表取函数地址 → 读取前 5 字节匹配 `4C 8B D1 B8 ?? ?? ?? ??` 提取 SSN；被 hook 时按相邻导出序号推算 SSN | C++17；`ntdll` 未完全被 hook；Windows 版本差异 | ntdll 导出表访问、异常模式计算；与直接 syscall 检测合并判读 |
| R-C2X-35 | ntdll 重映射解除用户态钩子（`hook/ntdll重映射解除钩子.md`） | `CreateFileW("\\KnownDlls\\ntdll.dll") 或 \\SystemRoot\\System32\\ntdll.dll → NtCreateSection(SEC_IMAGE) → NtMapViewOfSection 得干净副本 → 逐节比对并回写目标进程 ntdll 的 .text`；或新映射一份私有副本并切换调用 | C++17；Windows 10/11 x64；仅靶场进程；注意与 CFG/CET 兼容 | ntdll 代码段被改写；跨视角钩子检测；EDR 对 ntdll 映射的监控 |
| R-C2X-36 | 调用栈伪造（`spoof/调用栈伪造.md`） | `RtlCaptureContext → 基于栈回溯构造伪造返回地址链（指向 `kernel32!BaseThreadInitThunk`/`ntdll!RtlUserThreadStart`）→ 用 `jmp` 跳入目标函数，保留原栈参数布局`；说明 x64 下栈帧展开与 CET 冲突 | C++17、MSVC x64；Windows 10/11 x64；靶场进程 | 线程栈与模块映射不符；ETW 调用栈缺失；内核检测调用来源 |
| R-C2X-37 | Ekko 计时器睡眠混淆（`sleep/Ekko计时器.md`） | `VirtualProtect(内存为 RW) → CreateTimerQueueTimer 回调 → RtlCaptureContext → 加密当前映像/载荷内存 → 等待后解密 → 恢复保护 → DeleteTimerQueueTimer`；说明需排除的栈与上下文区域 | C++17；Windows 10/11 x64；靶场进程 | 非可执行/改写内存页；定时器回调；内存扫描时的加密指纹变化 |
| R-C2X-38 | Foliage 与 Fiber 睡眠混淆（`sleep/Foliage与Fiber.md`） | `ConvertThreadToFiber → CreateFiber(延迟回调) → SwitchToFiber → 在不可告警等待中完成加密 → 回调内解密并切回`；对比 Foliage 的 APX 与多步封装 | C++17；Windows 10/11 x64；靶场进程 | Fiber 创建与切换痕迹；内存页保护翻转；C2 内存扫描 |
| R-C2X-39 | 载荷加密外壳与解密桩（`loader/加密载荷外壳.md`） | 生成侧：XOR/RC4/AES 加密 shellcode 并存资源节；运行侧：取资源 → 取密钥（环境/时间派生）→ 解密到 `VirtualAlloc` → `VirtualProtect(PAGE_EXECUTE_READ)` → 调用；对照 `SystemFunction032` 的 RC4/AES 用法 | C++17；`<SHELLCODE_FILE>`、`<KEY_SOURCE>`；仅靶场 | 高熵节区与资源；运行时 `VirtualAlloc` 可执行页；解密后内存扫描 |
| R-C2X-40 | .NET 反射加载器（`loader/DotNet反射加载器.md`） | `WebClient.DownloadData/资源读取 → Assembly.Load(byte[]) → EntryPoint.Invoke`；对照 `AppDomain.CurrentDomain.AssemblyResolve` 与 `Activator.CreateInstance` 变体；说明加载器自身混淆与 `Assembly.Load` 的可观测点 | C# .NET Framework 4.8 或 .NET 6+；Windows x64；靶场 | ETW .NET 加载事件、模块加载列表、脚本块日志；Sysmon 7 无落地 DLL |
| R-C2X-41 | BOF/COFF 内存加载器（`loader/BOF与COFF加载器.md`） | 读取 COFF 对象 → 解析符号表与节表 → `VirtualAlloc` 内存分配并复制各节 → 处理重定位 → 解析导入（`Beacon`/`KERNEL32`）→ 计算入口并调用；说明 `beacon` 自定义 API 的绑定 | C/C++17；Windows 10/11 x64；仅靶场；输入为公开/自写 BOF | 无文件 PE 对象内存加载；进程内存中的 COFF 特征；EDR 内存扫描 |
| R-C2X-42 | Go/Rust/Nim/Zig Shellcode 加载器（`loader/多语言加载器.md`） | 按语言各一张：`VirtualAlloc(RWX 或 RW→RX) → 复制 shellcode → 通过对应语言调用 `CreateThread`/`NtCreateThreadEx` → 等待`；编译参数与静态特征（体积、导入表、`Go` 构建 ID、`PDB` 路径）对照 | Go 1.22+ / Rust 1.7x / Nim / Zig；Windows x64；`<SHELLCODE_FILE>`；逐语言拆分 | 非典型编译器产物；Sysmon 1/8/10；可执行页分布与导入表异常 |

## 四、白加黑（合法签名宿主与加载链）

建议目录：`知识库/Windows/Windows端点攻防/代码卡/白加黑/`（该主题目录不存在时先按 [目录设计](项目文档/目录设计.md) 建 README）

| 编号 | 卡名与目标文件 | 调用链 / 关键 API 与步骤 | 前提与占位符 | 检测观测 |
| --- | --- | --- | --- | --- |
| R-C2X-43 | DLL 侧加载最小演示（自备宿主）（`DLL侧加载最小演示.md`） | 自备宿主 `LoadLibraryW("<DLL_NAME>")` → Windows 加载器按搜索顺序命中同目录恶意同名 DLL → 恶意 DLL 在 `DllMain(DLL_PROCESS_ATTACH)` 执行载荷并转发导出；演示 `GetModuleFileNameW` 定位宿主与 `SetDllDirectoryW` 的影响 | C++17；`<HOST_EXE>`、`<DLL_NAME>`、`<EXPORT_NAME>`；仅用自备或明确允许的靶场宿主，不替换第三方软件目录 | Sysmon 7（Image loaded 路径/签名不一致）、11；宿主进程加载未签名或路径异常 DLL；DLL 签名校验 |
| R-C2X-44 | DLL 导出转发代理 DLL 骨架（`DLL导出转发骨架.md`） | `.def` 写法 `EXPORTS <Func>=<ORIG_DLL>.<Func>` 生成转发，配合 `DllMain` 执行载荷；说明 `#pragma comment(linker, "/export:...")` 等价写法与转发目标 DllMain 递归风险 | C++17、MSVC；`<ORIG_DLL>`、`<EXPORT_NAME>`、`<DLL_NAME>`；仅自备 DLL | 模块加载树出现非预期目录同名 DLL；导出转发与签名校验失败 |
| R-C2X-45 | 缺失依赖 DLL 搜索顺序劫持（`搜索顺序劫持.md`） | 宿主调用 `LoadLibrary("missing.dll")` 或非全路径 `CreateProcess` → 按搜索顺序（应用目录 → 系统目录 → 当前目录/PATH，视 `SafeDllSearchMode`）放置同名 DLL → 触发加载；说明 `SetDefaultDllDirectories` 与 `LoadLibraryEx` 标志的影响 | C++17；自备宿主；`<MISSING_DLL>`；仅靶场 | Sysmon 7 的非系统目录加载；DLL 搜索顺序与安全模式日志；`LoadLibrary` 遥测 |
| R-C2X-46 | COM 劫持加载（`COM劫持.md`） | 写 `HKCU\Software\Classes\CLSID\{<CLSID>}\InprocServer32`（默认值指向恶意 DLL、`ThreadingModel`）→ 合法程序 `CoCreateInstance` 触发加载；或用 `Registry` API 写入与清理 | C++17 或 PowerShell；仅自备/已停产可写 CLSID；`<CLSID>`、`<DLL_PATH>` | Sysmon 12/13 注册表写入与 7 模块加载；COM 相关遥测；HKCU CLSID 覆盖检测 |
| R-C2X-47 | 服务白利用（`服务白利用.md`） | `CreateService(SERVICE_WIN32_OWN_PROCESS)` 或写 `HKLM\SYSTEM\CurrentControlSet\Services\<Svc>\ImagePath` 指向自备合法宿主 exe → `StartService` → 宿主目录侧加载恶意 DLL；给出停止、删除与恢复 | C++17 或 PowerShell；管理员权限；自备宿主；`<SERVICE_NAME>`、`<HOST_EXE>` | 7045/4697 服务安装、Sysmon 13/1/7；服务二进制路径与签名不一致 |
| R-C2X-48 | 计划任务与启动项白利用（`计划任务与启动项.md`） | `Register-ScheduledTask`/`schtasks /create /tr "<HOST_EXE>"` 或 `HKCU\...\Run` 指向宿主目录入口；说明触发条件、权限、清理命令 | PowerShell 5.1+；自备宿主；`<TASK_NAME>`、`<HOST_EXE>` | 4698/4699、Sysmon 1/13、任务计划日志；启动项路径与签名比对 |
| R-C2X-49 | 白加黑投递包结构（`投递包结构与启动链.md`） | 合法宿主 exe + 同名 DLL + 可选配置文件的目录与压缩包/LNK 启动链：`explorer → 宿主 exe → 侧加载 DLL`；说明 Mark-of-the-Web、Zone.Identifier、SmartScreen 与路径要求 | 自备宿主；`<HOST_EXE>`、`<DLL_NAME>`；仅靶场，不向真实用户投递 | 下载/解压日志、Attachment Manager 事件、Sysmon 1/7、SmartScreen 日志 |
| R-C2X-50 | 自备 PE 资源、版本信息与时间戳修整（`PE资源与时间戳修整.md`） | `BeginUpdateResourceW → UpdateResourceW(RT_VERSION/RT_ICON/RT_MANIFEST) → EndUpdateResourceW`；`SetFileTime` 改时间戳；仅用于自备/自制样本，说明改签名会导致签名失效，不伪造他人签名 | C++17；自备宿主与自签脚本；`<TARGET_EXE>` | PE 元数据不一致、签名失效、时间戳与文件系统时间矛盾；静态扫描 |
| R-C2X-51 | 自签证书与签名校验判读（`自签签名与校验判读.md`） | `New-SelfSignedCertificate`/`makecert` 生成证书 → `signtool sign /fd SHA256 /f <PFX>` 签自备宿主 → `Get-AuthenticodeSignature`/`WinVerifyTrust` 判读 `Valid`/`NotTrusted`/`HashMismatch`；说明自签不受信任不等于可信签名 | PowerShell 5.1+、Windows SDK；`<PFX_PATH>`、`<TARGET_EXE>`；仅自备程序 | 签名校验结果、Sysmon 7 签名信息、SmartScreen 与 AV 对自签样本的判读 |

## 待补齐范围

以上为样例，格式确认后按同一粒度扩充，覆盖以下分支：

- **C2**：Sliver/Caldera/Stockpile 其余协议与平台（HTTP/2、mTLS、QUIC、WireGuard、DNS、TCP stager）、Mythic/Havoc/Merlin/Pupy 公开源码中的 agent 与通道代码、隧道（ICMP/DoT/QUIC/P2P）、云 SaaS 与云函数更多服务、域前置与 CDN 配置、Sliver/Caldera 服务端脚本、各框架 profile 的每个配置块、Cobalt Strike Arsenal Kit（UDRL、Sleep Mask、Mutator）
- **免杀**：AMSI/ETW 的全部变体、PowerShell 混淆与编码执行（变量拆分、Base64、`iex`、`-EncodedCommand`）、用户态钩子解除、直接/间接系统调用进阶、注入家族补齐（APC/线程池/Callback/Section/Early Bird 的变体）、进程幽灵化 3 种、睡眠混淆实现、BOF/反射加载、CLR/JIT hook、多语言 loader、PE 混淆与加壳、签名滥用、脚本宿主/宏/HTA/VBS/JS、LOLBins、沙箱与环境指纹、持久化组合、BYOVD/内核回调/EDR Killer/EDR Freeze/驱动信任与 LOLDrivers/硬件断点 hook、CET 与 Shadow Stack 兼容性、跨平台规避与云日志对抗（Linux eBPF/auditd 削弱、macOS TCC/quarantine/dylib hijack、云日志与 K8s 隐藏）
- **白加黑**：DLL 侧加载与搜索顺序、COM 劫持、服务/计划任务/启动项、导出转发 DLL 骨架、投递包结构、PE 资源/时间戳、自签与校验判读；补充宿主选择清单与常见侧加载触发点（清单类写成文档，不占代码卡）。
- 原 RED-HANDOFF 三节中尚属纯命令卡、配置文档或测试矩阵的条目仍留在原表，不进本清单。
