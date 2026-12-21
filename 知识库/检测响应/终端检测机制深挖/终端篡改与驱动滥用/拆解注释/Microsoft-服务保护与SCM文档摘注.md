# Microsoft 服务保护与 SCM 文档摘注

> 对象：Win32-docs `desktop-src/Services/` 的 13 篇文档与 sdk-api `sdk-api-src/content/winsvc/` 的 5 篇 API 参考。固定提交：Win32-docs `bc82a65f74ef2c4f2f44a43d7db5f7cfebfdc3583`（CC BY 4.0），sdk-api `656e9656bfaef34dd29cd7ee9e1146aec17e924c`（文档 CC BY 4.0，代码 MIT）。取得日期 2026-12-20。以下为补写摘注，按固定提交行号引用；原文保存在 `上游原文/Win32-docs/` 与 `上游原文/sdk-api/`。

## 1. 受保护反恶意软件服务：从 ELAM 到 PPL

### 1.1 模型与代码加载策略（`protecting-anti-malware-services-.md:26-39`）

- `:26-28`：Windows 8.1 引入“受保护服务”概念，反恶意软件厂商以 ELAM 驱动为前提选择启用；服务以受保护方式启动后，Windows 使用 Code Integrity 只允许受信任代码加载到该进程，并阻止管理员进程发起的代码注入等攻击。
- `:32-37`：系统受保护进程模型把过去用于 DRM 等特定场景的 protected process 基础设施扩展给第三方反恶意软件厂商；`:35` 列出受保护进程内由 CodeIntegrity 禁止的脚本 DLL：`scrobj.dll`、`scrrun.dll`、`jscript.dll`、`jscript9.dll`、`vbscript.dll`，直接加载或经 `WinVerifyTrust`/`WinVerifyTrustEx` 间接加载都包括在内。
- `:39`：每个 system protected process 有 protection level/attribute，决定允许加载到进程的签名代码策略；反恶意软件服务启用保护模式后，只允许 Windows 签名代码或使用反恶意软件厂商证书签名的代码加载。

### 1.2 ELAM 与签名前提（`:41-58`）

- `:43-48`：受保护运行的前提是机器上已安装 ELAM 驱动；ELAM 驱动除原有认证要求外，还必须包含一个嵌入式资源节，保存签名用户态服务二进制所用证书的信息。启动时系统从 ELAM 驱动抽取该资源节并注册反恶意软件服务；安装阶段也可调用专用 API 注册。
- `:50-52`：注册成功后服务可按受保护方式启动；其他非保护进程向受保护进程注入线程或写入其虚拟内存的请求会被访问检查拦截；加载到受保护进程的非 Windows DLL 也必须用合适证书签名。
- `:58`：服务 EXE 必须经过 page hash 签名，加载到服务的非 Windows DLL 也必须使用相同证书签名；这些证书的哈希要写入 ELAM 驱动的资源文件。

### 1.3 资源格式与注册方式（`:93-104`、`:160-170`）

- `:95-100`：ELAM 驱动中必须创建并链接一个资源文件，资源布局包含 `MicrosoftElamCertificateInfo`、`MSElamCertInfoID` 等标识与证书信息字段，供系统提取并验证。
- `:164-166`：服务必须先向系统注册，才能以受保护方式启动。安装 ELAM 驱动后重启，系统在启动时自动从资源文件提取证书信息并注册；安装阶段也可避免重启。
- `:168-170`：安装程序可调用 `InstallELAMCertificateInfo` 并传入 ELAM 驱动文件句柄；系统打开驱动、检查签名、抽取资源节中的证书信息并完成注册。

### 1.4 创建、配置、启动与 CI 校验（`:193-222`）

安装程序的四步流程（`:195-222`）：

1. `CreateService` 创建服务对象并加入 SCM 数据库（`:197`）。
2. `SetServiceObjectSecurity` 设置服务对象的安全描述符（`:198`）。
3. `ChangeServiceConfig2` 传入 `SERVICE_CONFIG_LAUNCH_PROTECTED`（值为 12，Windows 8.1 起支持），`lpInfo` 指向 `SERVICE_LAUNCH_PROTECTED_INFO`，示例把 `dwLaunchProtected` 设为 `SERVICE_LAUNCH_PROTECTED_ANTIMALWARE_LIGHT`（`:199-217`；字段定义见 sdk-api `ns-winsvc-service_launch_protected_info.md:61-79`）。
4. `StartService` 启动服务；SCM 向 Code Integrity 子系统确认证书信息有效后，以保护方式启动服务（`:219-222`）。

失败与排障前提：`:220-222` 说明若未通过 `InstallELAMCertificateInfo` 注册，这个启动步骤会失败；若服务配置为开机自动启动，可跳过显式 `StartService`，重启时系统会在 ELAM 驱动成功启动后自动注册并以保护模式启动；启动失败时查 Code integrity 事件日志，日志会给出 Code Integrity 阻止启动的原因及尝试加载但未成功的 DLL 线索。

### 1.5 运行时边界与停止/升级流程（`:299-307`）

- `:301`：服务以受保护方式启动后，其他非保护进程（包括管理员）的停止请求受保护边界阻挡。升级服务二进制时，安装程序需要回调受保护服务，由服务自身停止；随后安装程序再按注册与保护启动流程操作。
- `:303`：服务应保证只有受信任调用者可以请求其停止，否则保护目的落空。
- `:305-307`：卸载受保护服务时，必须由受保护服务自身调用 `ChangeServiceConfig2` 把自己标记为未保护；系统不允许非保护进程修改受保护服务的配置；完成重配置后，卸载程序再执行移除。
- `:323-329`：微软列出可对受保护反恶意软件服务使用的 SC 命令：`sc config start=Auto`、`sc qc`、`sc start`、`sc interrogate`、`sc sdshow`。停止/删除等动作不在允许清单中，和 `:301` 的边界一致。

### 1.6 调试器视角与限制（`:309-344`）

- `:311-321`：KD 可调试受保护服务并查看 `_EPROCESS` 的 `Protection` 字段。示例 `dt -r1 nt!_EPROCESS <Process Address>` 输出 `Level : 0x31`、`Type : 0y0001`、`Signer : 0y0011`；`Type` 为 `0y0001` 表示服务以受保护方式运行。
- `:331-338`：KD 附加时，可在 `HKLM\SYSTEM\CurrentControlSet\Control\CI` 下设置 `DebugFlags`（`REG_DWORD`）为 `00000400`，使未签名或签名不适当的二进制加载到受保护服务时断入调试器。该注册表示调试配置，不是运行时检测规则。
- `:340-344`：限制包括：带 UI/GUI 的进程由于内核锁定进程内存并阻止写入的机制，不可设为受保护；Windows 10 1703 之前，受保护进程因 LSA 与受保护进程的证书共享限制，未支持 TLS/SSL 通信。

### 1.7 与检测、驱动链的关系

1. **服务停止失败的系统含义**：`OpenService` 缺少 `SERVICE_STOP` 权限、`ControlService` 返回 `ERROR_ACCESS_DENIED`、`ERROR_SERVICE_CANNOT_ACCEPT_CTRL` 或受保护服务边界造成的失败，属于不同原因；检测时需把“调用者权限不足”“服务未接受 STOP 控制码”“服务处于 STOPPED/PENDING 状态”“受保护服务被非保护调用者操作”分开。
2. **SCM 数据库与注册表**：受保护服务仍登记在 SCM 数据库中；服务配置、启动类型、安全描述符与保护标志是持久状态。仅看服务进程存在，会漏掉保护标志、失败恢复动作与配置修改。
3. **ELAM/签名与 PPL 写入**：文档规定受保护服务的启动校验依赖 ELAM 注册与 CI 证书校验；内核侧直接改写 `_EPROCESS` 保护字段属于另一路径（见 EDRSandblast 注释），其可见性依赖内存遥测，不依赖这些用户态服务 API。
4. **证据状态**：本节全部为微软文档的静态摘注（来源报告/文档）；本机未启用受保护服务、未修改注册表、未运行 KD 或 `sc` 命令。

## 2. SCM 数据库、控制请求与安全描述符

### 2.1 SCM 的职责与启动时机（`service-control-manager.md:11-20`）

- `:11`：服务控制管理器（SCM）是 Windows 启动时由 `Services.exe` 启动的 RPC 服务器，因此 SCM 在开机早期即运行。
- `:13-20`：SCM 维护已安装服务与驱动服务的数据库，并在系统启动时启动自动启动的服务和驱动；提供枚举、状态维护、控制请求转发、数据库锁接口等。对检测而言，驱动服务与用户态服务共用该控制面。

### 2.2 已安装服务数据库（`database-of-installed-services.md:11-26`）

- `:11-12`：已安装服务保存在注册表 `HKLM\SYSTEM\CurrentControlSet\Services` 下，SCM 同时在注册表与内部状态中维护数据库视图。
- `:18-23`：每个服务/驱动服务条目包含启动类型、依赖关系与加载顺序/tag、运行账户（驱动服务在系统启动早期默认用 LocalSystem）、驱动对象名（示例 `\FileSystem\Rdr`、`\Driver\Xns`）等字段。
- `:26`：数据库别名 `ServicesActive`、`SCM` 用于管理 API；文档要求通过 SCM API 操作，而不是直接修改注册表，因为直接改注册表绕过 SCM 的锁与状态协调。
- **检测含义**：服务/驱动服务在注册表与运行时对象之间有双重表现；注册表中的条目可能在删除后残留，或由 `NtLoadDriver`/`sc create` 短暂创建再删除（见 KDU/Backstab 链），单看注册表持久键可能错过短窗口，单看进程/设备对象也可能错过配置面。

### 2.3 控制请求与状态机（`service-control-requests.md:11-20`）

- `:11`：控制程序用 `ControlService` 向服务发送控制码，SCM 将其转发到服务的 `HandlerEx` 处理函数。
- `:16-18`：`INTERROGATE` 是例行的状态查询控制码；`dwControlsAccepted` 表示服务接受哪些控制（停止、暂停、继续等），可通过 `QueryServiceStatusEx` 或 `INTERROGATE` 查询；所有服务都接受 `INTERROGATE`。
- `:20`：`QueryServiceStatusEx` 返回服务最近报告给 SCM 的状态。
- SDK `nf-winsvc-controlservice.md` 的错误码（`:255-332`）帮助区分停止失败原因：`ERROR_ACCESS_DENIED`（缺少访问权限，`:266-270`）、`ERROR_DEPENDENT_SERVICES_RUNNING`（仍有依赖服务在运行，`:277-281`）、`ERROR_INVALID_SERVICE_CONTROL`（控制码无效或服务不接受，`:313-317`）、`ERROR_SERVICE_CANNOT_ACCEPT_CTRL`（服务处于 STOPPED、START_PENDING 或 STOP_PENDING，`:324-330`）。`nf-winsvc-controlserviceexw.md` 在 `:232-247`、`:278-282`、`:289-293` 给出对应的扩展接口语义。
- **证据边界**：这些错误码来自 SDK 文档，不含对受保护服务专门返回码的单独说明；受保护服务边界由 `protecting-anti-malware-services-.md:301` 与 `ns-winsvc-service_launch_protected_info.md:89-109` 描述。

### 2.4 安全描述符与访问权限（`service-security-and-access-rights.md:24-30`；`modifying-the-dacl-for-a-service.md:11-13`、`:72-145`）

- `:24-30`：SCM 对象与服务对象的访问掩码定义，例如 `SC_MANAGER_ALL_ACCESS` 为 `0xF003F`，`SC_MANAGER_CONNECT` 为 `0x0001`，`SC_MANAGER_CREATE_SERVICE` 为 `0x0002`，`SC_MANAGER_ENUMERATE_SERVICE` 为 `0x0004`，`SC_MANAGER_LOCK` 为 `0x0008`，`SC_MANAGER_QUERY_LOCK_STATUS` 为 `0x0010`，`SC_MANAGER_MODIFY_BOOT_CONFIG` 为 `0x0020`。
- `service-security-and-access-rights.md:81`：创建服务、锁数据库等操作要求管理员权限。
- `modifying-the-dacl-for-a-service.md:11-13`：通过 `QueryServiceObjectSecurity`/`SetServiceObjectSecurity` 读写服务 DACL；变更持久保留，直到服务被移除；示例授予 Guest 启动、停止、删除、`READ_CONTROL` 等权限。
- `:72-99`：查询服务安全描述符的流程；`:115-145`：用 `BuildExplicitAccessWithName` 构建 ACE、`SetEntriesInAcl` 合并 ACL、`SetSecurityDescriptorDacl` 设置 DACL，再调 `SetServiceObjectSecurity` 写回。
- **检测含义**：服务 DACL 是“谁可以停止/修改服务”的独立维度；即使服务没有 PPL 保护，配置变更也会留下持久状态。服务保护启用后，低权限尝试会被访问检查或受保护边界拦下；仅从返回码 `ERROR_ACCESS_DENIED` 看不出是 DACL 还是保护模型，需要结合服务配置与保护标志。

### 2.5 版本差异与 SCM 相邻文档（`:service-changes-for-windows-vista.md` 等）

- `service-changes-for-windows-vista.md:26` 等记录 Windows Vista 起 Session 0 隔离等变化：服务与服务、服务与交互式用户之间的窗口消息和 UI 交互行为改变；这说明服务进程与普通用户桌面进程在会话与桌面权限上分离，检测时需结合会话号、服务身份与权限，仅按会话内进程关系作推断不充分。
- `nf-winsvc-changeserviceconfig2w.md:203-213`：`SERVICE_CONFIG_LAUNCH_PROTECTED` 的值是 12，Windows 8.1 起支持；`lpInfo` 指向 `SERVICE_LAUNCH_PROTECTED_INFO`。
- `nf-winsvc-changeserviceconfig2w.md:234`：`SERVICE_CONFIG_FAILURE_ACTIONS` 不适用于与服务控制管理器共享进程（`Services.exe`）的服务。
- `nf-winsvc-changeserviceconfig2w.md:240`：若服务配置为出错后重启，SCM 会在指定延迟后排队重启动作；排队的重启动作不可取消；若服务被手动重启后又停止，延迟到期时可能意外再次启动；需要显式禁用才停止这一行为。
- `nf-winsvc-changeserviceconfig2w.md:242`：以受保护方式启动服务需要特殊证书签名。
- `ns-winsvc-service_launch_protected_info.md:61-79`：`SERVICE_LAUNCH_PROTECTED_NONE (0)`、`WINDOWS (1)`、`WINDOWS_LIGHT (2)`、`ANTIMALWARE_LIGHT (3)`；`:83-87` 说明结构由 `ChangeServiceConfig2` 设置、`QueryServiceConfig2` 查询，服务必须用适当证书签名，`WINDOWS` 与 `WINDOWS_LIGHT` 保留给 Windows 内部，`ANTIMALWARE_LIGHT` 给反恶意软件厂商；`:89-109` 列出保护启动后非保护进程不可调用的 API：`ChangeServiceConfig`、`ChangeServiceConfig2`、`ControlService`、`ControlServiceEx`、`DeleteService`、`SetServiceObjectSecurity`。

## 3. 对终端篡改检测的落点

| 文档事实 | 系统观测点（预期推理） | 盲区/边界 |
| --- | --- | --- |
| 受保护服务由 ELAM 注册、CI 校验签名（`:43-58`、`:195-222`） | SCM 服务配置查询、`SERVICE_CONFIG_LAUNCH_PROTECTED` 配置读取、Code Integrity 事件日志、服务启动失败记录 | 配置可被查询和审计，但服务进程内代码加载行为需另由 AMSI/EDR 等传感器观测 |
| 非保护进程（包括管理员）停止受保护服务受限（`:301`） | 服务控制请求的调用者身份、返回错误码、SCM 操作审计 | 失败尝试本身可能只留下调用方日志，需与受保护标志和服务状态关联 |
| 服务自身可调用 `ChangeServiceConfig2` 解除保护（`:307`） | 服务配置变更审计（保护标志由 3 改为 0） | 需要区分服务自身合法升级/卸载与外部进程篡改配置；仅看配置变化不足以归因 |
| 允许 `sc config start=Auto`、`sc start` 等（`:323-329`） | 服务启动类型和启动事件、控制码序列 | 允许命令集合不是检测白名单；服务名可相似或被复制 |
| 失败恢复动作排队重启（SDK `:240`） | 服务恢复动作配置、服务停止后短时间重启 | 需区分合法监控恢复与恶意重启；延迟队列在重启前可能未产生新配置事件 |
| 服务 DACL 可持久修改（`modifying...:11-13`、`:72-145`） | 服务安全描述符变更、`SetServiceObjectSecurity` 行为审计 | 默认审计策略可能不覆盖服务对象 DACL 变更，需验证审计子类别与 SACL |

## 4. 未执行与资料定位

- 本节为微软文档的静态对照，未在 Windows 上创建/停止/修改服务，未启用 ELAM 保护服务，未运行 KD、`sc` 或任何控制请求。
- 文中“预期推理”项为基于 API/状态机文档的检测设计推断，不等同于实测结论。
- 行号按固定提交计算，可通过 `上游原文/README.md` 的文件清单定位原始文件。

## 5. 出处、版本与许可

- MicrosoftDocs/win32（Win32-docs）：固定提交 `bc82a65f74ef2c4f2f44a3d7db5f7cfebfdc3583`，CC BY 4.0；选取 `desktop-src/Services/` 下 13 篇文档，清单见 `上游原文/README.md`。
- MicrosoftDocs/sdk-api：固定提交 `656e9656bfaef34dd29cd7ee9e1146aec17e924c`；文档内容 CC BY 4.0，仓库代码 MIT（`LICENSE-CODE`）；选取 `winsvc` 5 篇文档。
- 取得日期：2026-12-20。本注释为补写，原文未改动。
