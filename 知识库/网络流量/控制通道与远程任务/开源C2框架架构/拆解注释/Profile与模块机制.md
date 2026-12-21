# 拆解注释：Profile 与模块机制

对应主文 [机制与源码拆解.md](../机制与源码拆解.md) 第五、六节。所有路径相对 `上游原文/<repo>/`，上游为 Empire `51d6a6a5`、Havoc `c84f7755`、Mythic `94fc3df4`。以下代码为原文节选，行内“中文注”为自行补写，不是上游注释。

## 1. Profile 机制对照

| 维度 | Empire | Havoc | Mythic |
| --- | --- | --- | --- |
| 格式 | Malleable C2（CS 语法） | yaotl（HCL 风格） | 独立 C2 profile 容器 + JSON 参数 |
| 解析位置 | `common/malleable/profile.py` | `pkg/profile/{config,profile}.go` | 容器侧；框架只存元数据 |
| 是否有 frame/transform | 有（`implementation.py` 的 `construct_*`/`extract_*`） | 无（监听器固定） | 由容器实现 |
| 默认安全项 | `trust_x_forwarded_for=False` | `TrustXForwardedFor=false` | 取决于容器 |
| 流量伪装点 | `http-get`/`http-post` URI + header 模板 | 固定 404 + `X-Havoc: true` 头 | 容器自定 |

## 2. Empire：Malleable C2 的解析与安全默认

`empire/server/common/malleable/profile.py:266` 的 `HttpConfig` 的 docstring（:267-300）解释了 Cobalt Strike `http-config` 块的语义。默认值在 `_defaults`（:307-314）：

```python
# profile.py:307-314（中文注：四组默认值）
self.trust_x_forwarded_for = False   # :311 默认不信任 XFF
self.block_useragents = ()
self.headers = []
self.header_order = []
```

注释（:274-278）直言默认 `True` 是伪造向量。`block_useragents` 用 fnmatch 通配（:279-285），并说明不用完整正则“避免公共 CS profile 的 ReDoS”。`_parse` 语义（:296-299）：`header` 指令**累积**，`set block_useragents` 与 `set headers` **替换**。

`Profile`（:602）包括 `_defaults`（:615）、`_serialize`（:654）、`_deserialize`（:678）、`_pattern`（:728）、`_parse`（:744）、`_apply_set_directive`（:780）、`validate`（:858）、`serialize_for_agent`（:981）、`ingest`（:1160）。`is_default`/`is_unconfigured`（:573/589）用于判断 profile 是否被修改。

`implementation.py` 把 profile 变成收发事务：

- `Get`（:20）：`construct_client`（:125）、`extract_client`（:143）、`construct_server`（:162）、`extract_server`（:177）
- `Post`（:190）：对应的四个方法在 :310/:330/:354/:369
- `Stager`（:382）：`add_default_uri`（:398）、`construct_client`（:499）、`extract_client`（:516）、`construct_server`（:531）、`extract_server`（:546）、`get_random_string`（:558）

`construct_server` 负责在响应里嵌入 data（头/body/cookie 等），`extract_client` 负责从请求里取回。**这意味着 Empire 流量的 URI/头/编码完全由 operator 提供的 profile 决定**，没有固定指纹；但 `http-config` 的 `block_useragents` 是把双刃剑：被拦截的 UA 会收到 404，反而证明监听器存在。

## 3. Havoc：yaotl 与固定 404

Havoc 的 profile 是 yaotl。`profiles/http_smb.yaotl:23-62` 的 `Listeners.Http` 给出了可配置字段：`Name`、`Hosts`、`HostBind`、`HostRotation`、`PortBind`、`PortConn`、`Secure`、`KillDate`、`UserAgent`、`Uris`、`Headers`、`Response.Headers`。`Listeners.Smb`（:65-68）只有 `Name` 与 `PipeName`（示例 `demon_pipe`）。

监听器在 `teamserver/pkg/handlers/http.go` 实现。启动（:203-222）：

```go
// http.go:211-212（中文注：只有 POST 接入代理请求，其余一律 404）
h.GinEngine.POST("/*endpoint", h.request)
h.GinEngine.GET("/*endpoint", h.fake404)
```

`request`（:93）的校验顺序（:119-173）：

```go
// http.go:119-173（要点，中文注：Headers/Uris/UserAgent 三重校验，任一失败 fake404）
// :119-147 Headers：忽略 Connection、Accept-Encoding；值 toLower 比较；缺失即失败
// :150-164 Uris：RequestURI 精确匹配
// :167-173 UserAgent：精确比较
// :80-91 fake404：StatusNotFound + 读取 404.html + 头 Server: nginx / Content-Type: text/html / X-Havoc: true
```

`fake404` 的响应头（:87-89）是**显眼的指纹**：`Server: nginx` 与 `X-Havoc: true` 同时出现。`http_smb.yaotl` 的 `Response.Headers`（:51-60）可以覆盖响应头，但 `fake404` 分支写的是固定头（除非之后被 `Response.Headers` 合并，代码顺序是 `:179-184` 在校验通过后才写 `Response.Headers`，`fake404` 直接返回，故失败路径不会带 `Response.Headers`）。**正常代理请求（校验通过）才带 `Response.Headers`**，这是区分“命中”与“未命中”的旁证。

`X-Forwarded-For` 处理（:102-106）：`BehindRedir == true` 时取 `X-Forwarded-For`，否则取 `RemoteAddr` 主机部分。`Demon.TrustXForwardedFor` 与 `HTTPConfig.BehindRedir` 都影响真实客户端 IP 的判定，**在反向代理后面部署时 IP 归属要按配置核对**。

## 4. Mythic：C2 profile 容器

Mythic 的 C2 profile 不解析协议、不做加解密，只存元数据并运行容器。`database/structs/C2profile.go:8-19`：`Name`、`Running`、`ContainerRunning`、`Author`、`IsP2p`、`IsServerRouted`、`Deleted`、`SemVer`。

`Payloadtype.go` 的 `SupportedC2`（:34）与 `C2ParameterDeviations`（:33）让一个 payloadtype 声明自己支持哪些 C2、哪些参数与默认不同。`pushC2GRPC.proto:6-27` 的 `PushC2` 服务是容器与后端之间的通道：`StartPushC2Streaming`/`StartPushC2StreamingOneToMany`（:8-9），消息 `PushC2MessageFromAgent{C2ProfileName, RemoteIP, Message, OuterUUID, Base64Message, TrackingID, AgentDisconnected}`。**`OuterUUID` 用于服务端路由到 callback，`Message`/`Base64Message` 是容器解出的明文或 base64**。

`translationContainerGRPC.proto:6-11` 的 `TranslationContainer` 服务提供 `TranslateFromCustomToMythicFormat`、`TranslateFromMythicToCustomFormat`、`GenerateEncryptionKeys`。**翻译容器把自定义 agent 的二进制协议转成 Mythic 的 JSON**，所以 Mythic 的“网络指纹”本质是容器和 payloadtype 的组合，而非框架本体。

## 5. 模块/扩展机制对照

| 维度 | Empire | Havoc | Mythic |
| --- | --- | --- | --- |
| 扩展单位 | 模块（脚本/BOF/PE/.NET/Go） | 原生命令 + BOF/.NET | payloadtype 注册的命令 |
| 模型文件 | `core/module_models.py` | `pkg/agent/commands.go` 常量 | `database/structs/Command.go` |
| 生成/下发 | 服务端生成脚本，下行任务 | teamserver 下发，Demon 执行 | 命令容器执行，服务端状态机 |
| 前置校验 | `validate`（`_validate_module_params:381`） | 无（命令直接进队列） | `CreateTask` 多重校验 |
| 输出回收 | `get_tasks` 分类 | `TaskDispatch` | `post_response` 多结构 |

### 5.1 Empire 模块模型

`core/module_models.py` 的 `EmpireModule` 字段（见主文 6.1）决定一个模块包含什么；`EmpireModuleAdvanced`（:23-33）的 `option_format_string = '-{{ KEY }} "{{ VALUE }}"'` 与 `boolean` 分支说明脚本参数怎么拼。`LanguageEnum`（:14-20）决定走哪条生成分支。

`core/module_service.py:157` 的 `execute_module` 步骤：`validate`（:186）→ `_generate_script`（:193）→ PowerShell 剥注释（:210-211）/Python（:213-214）→ 按 `agent.language × module.language × background` 选任务类型（:224-276）→ `add_task`。`_generate_script_powershell`（:765）与 `_generate_script_python`（:736）分别拼脚本；`generate_script_bof`（:545）与 `generate_go_bof`（:643）/`generate_go_pe`（:684）处理原生载荷；`generate_script_csharp`（:883）处理 C#。`finalize_module`（:1269）负责收尾与混淆（`obfuscate_module:1219`）。

模板与示例：`modules/powershell_template.py` 的 `generate`（带 `@auto_get_source @auto_finalize`）把 params 拼成 `script_end`；`modules/powershell/management/invoke_bypass.py` 从 `params["Bypasses"]` 取代码并调用 `finalize_module`。**模块属性里的 `opsec_safe`、`needs_admin`、`tactics`、`techniques` 是自查信息，仅供 operator 判断，不参与执行**。

### 5.2 Havoc 扩展

Havoc 在 Demon 侧执行扩展。`payloads/Demon/src/core/Dotnet.c`（22,930 字节）与 `include/core/Dotnet.h` 承载 .NET；`payloads/Demon/src/core/Command.c`（120,067 字节）是命令实现主体。teamserver 侧 `pkg/packager/types.go` 的 `Type` 码表含 `Module 0x6`、`Credentials 0x3` 等事件类型。**Havoc 没有服务端模块模型**：命令由 teamserver 下发、Demon 本地分派（`Agent.TaskDispatch`，`handlers.go:108`）。

### 5.3 Mythic 命令模型

`database/structs/Command.go:8-21` 的字段定义了命令能做什么：`NeedsAdmin`、`HelpCmd`、`Description`、`Cmd`、`PayloadTypeID`、`SupportedUiFeatures`、`Author`、`Attributes`、`ScriptOnly`。

创建任务的校验在 `rabbitmq/util_create_task.go:271` 的 `CreateTask`：callback 与 operation 校验（:306）、`Locked`（:311）、`NonPayloadCommands`（:316）、`loadedCommands` 查命令（:318-337）、payloadtype 匹配（:338-364）、`DisabledCommand` 阻止表（:366-386）。通过后赋 `AgentTaskID = uuid.New().String()`（:394），状态初值：非交互 `PT_TASK_FUNCTION_STATUS_OPSEC_PRE`、交互 `PT_TASK_FUNCTION_STATUS_SUBMITTED`（:435-439），`TaskingLocation` 默认 `"command_line"`（:441），`SupportedOS` 检查（:487-490），`SupportedUiFeatures` 含 `TASK_PROCESS_INTERACTIVE_TASKS` 时转 `PT_TASK_CREATE_TASKING`（:494-496）。落库 `addTaskToDatabase`（:497/535），发事件 `EventingChannel <- EventNotification{Trigger: eventing.TriggerTaskCreate}`（:503），再 `submitTaskToContainerOpsecPre`（:881）与 `submitTaskToContainerCreateTasking`（:893）。**Mythic 的命令执行在命令容器里，服务端维护的是一套可审计的状态机**。

## 6. 可观测点小结

| 位置 | 能看到什么 | 局限 |
| --- | --- | --- |
| Empire profile | `http-config` 的 `block_useragents`、`headers`、`trust_x_forwarded_for`（:296-314） | 需 profile 文件；实际响应由 `construct_server` 决定 |
| Havoc 监听器 | `X-Havoc: true` + `Server: nginx` 的 404（`http.go:87-89`）；`Response.Headers` 仅命中时出现 | 可被 yaotl 的 `Headers`/`Uris` 改写 |
| Mythic profile | `C2profile.{IsP2p, IsServerRouted, SemVer}`；`pushC2` gRPC 事件 | 需服务端访问；框架不产生网络指纹 |
| Empire 模块 | `downloads/` 下的生成脚本；`module_service` 日志 | 需服务端文件系统 |
| Mythic 命令 | `task` 表 + `EventingChannel` 事件 | 需服务端数据库/内部通道 |

## 7. 出处

上游源码：BC-SECURITY/Empire `51d6a6a59c6b596b11acf8d305887c58c89b9a2e`（BSD-3-Clause）、HavocFramework/Havoc `c84f7755a8b1c0f737576bdd3a0e982a296012f1`（GPL-3.0）、its-a-feature/Mythic `94fc3df4dbfe78c7e8208099d157f48c9723b5d8`（BSD-3-Clause）。源码行号相对 `上游原文/<repo>/`。本文为自行补写的注释，与主文互为索引；取得日期 2026-12-20，编写日期 2026-12-21。静态阅读，未编译未运行。
