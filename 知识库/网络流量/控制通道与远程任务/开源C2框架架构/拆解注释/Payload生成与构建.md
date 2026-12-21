# 拆解注释：Payload 生成与构建

对应主文 [机制与源码拆解.md](../机制与源码拆解.md) 第四节。所有路径相对 `上游原文/<repo>/`，上游为 Empire `51d6a6a5`、Havoc `c84f7755`、Mythic `94fc3df4`。以下代码为原文节选，行内“中文注”为自行补写，不是上游注释。

## 1. 三种生成方式对照

| 维度 | Empire | Havoc | Mythic |
| --- | --- | --- | --- |
| 产物 | 脚本（PowerShell/Python/C#/VBS/BOF/PE/Go） | 原生二进制（PE/DLL/EXE/服务） | 由 payloadtype 容器决定 |
| 生成时机 | 请求时同步渲染模板 | 请求时同步编译 | 数据库驱动的异步多步流水线 |
| 配置注入 | 渲染进脚本字符串 | 编成 `CONFIG_BYTES` 宏，编译期固化 | 参数存数据库，容器读取 |
| 暂存 | `downloads/generated-stagers/` | `/tmp/<id>/` 编译目录 | 构建容器输出回传 |
| 失败处理 | 异常转 `(None, err)` | 编译错误返回 | 写 `BuildPhase`/`BuildStderr` |

## 2. Empire：`generate_stager` 与模板

入口 `empire/server/core/stager_service.py:170` 的 `generate_stager(template_instance)`：

```python
# stager_service.py:170-211（节选，中文注：调模板 generate，自定义文件名或 uuid 兜底）
try:
    output, err = template_instance.generate()          # :170 起，调模板生成
except Exception as e:
    return None, str(e)
...
# :198-206 写到 empire_config.directories.downloads / "generated-stagers" / filename
# filename 取自 OutFile 的 basename；未提供时用 f"{uuid4()}.txt"
```

暂存器的“参数”由 `stagers/multi/launcher.py` 的 `Stager` 定义：`Listener`（必填）、`Language`（默认 powershell，可选 python/ironpython/csharp/go，`SuggestedValues` + `Strict`）、`OutFile`、`Base64`（默认 True）、`Obfuscate`（`DependsOn Language=powershell`）、`ObfuscateCommand`（默认 `Token\All\1`）、`UserAgent`（默认 `default`）、`Proxy`、`ProxyCreds`、`Bypasses`（空格分隔）。`stagers/windows/launcher_vbs.py` 默认 `OutFile="launcher.vbs"`，`Language` 可选 powershell/ironpython/csharp。

HTTP 监听器是生成的实际承载：`listeners/http/listener.py` 的 `generate_stager`（:387）、`generate_agent`（:504）、`generate_comms`（:591）拼出可下发的 stager 与 agent 脚本；`generate_launcher`（:93）生成一行式 launcher。**`handle_get`（:823）响应 `?stager=` 请求**（:841-866 校验参数并返回），`handle_post`（:1013）开头把 body 当 routing packet（:1028）。agent 本体脚本 `data/agent/agent.ps1`（55,516 字节）随环境生成时由 `generate_comms` 注入 comms 配置。

## 3. Havoc：`Build()` 编译链与配置固化

`teamserver/pkg/common/builder/builder.go:217` 的 `Build()` 是主线，按时序：

```go
// builder.go:217-454（要点节选，中文注：编译目录→配置宏→编译器→nasm→链接）
// :223 CompileDir = "/tmp/" + utils.GenerateID(10) + "/"
// :244 PatchConfig()                    ; :561 定义，把 yaotl 配置转 C 结构体字节
// :255-266 CONFIG_BYTES={0x..} 数组；编译时作为 -D CONFIG_BYTES=... 传入
// :270  SendLogs → -D SEND_LOGS
// :274  DebugDev → -D DEBUG；否则 x86/x64 加 -nostdlib -mwindows
// :285-309 按 Architect 选 Compiler64 / Compiler86
// :322-329 SourceDirs 中 .asm 用 nasm -f win64|win32 -o
// :341   CompileCommand += "src/Demon.c "
// :344-346 -I 包含每个 SourceDir
// :349   CFlags
// :352-355 Defines + GetListenerDefines
// :361   EXE: -D MAIN_THREADED -e WinMain
// :381   DLL: -shared -e DllMain
// :447   -o outputPath
// :454   CompileCmd(...)
```

`PatchConfig`（:561）把 `profiles/*.yaotl` 的 `Demon` 块编译进二进制：`Sleep`/`Jitter`（`jitter` 限 0-100）、`IndirectSyscall`、`SERVICE_NAME`（:616-631）、`DemonConfig.AddInt(Sleep, Jitter)`（:635-636）。**因此 Havoc 的 `Sleep`/`Jitter`/`TrustXForwardedFor`/注入进程在汇编时就定死**；`teamserver/pkg/profile/config.go` 的 `Demon` 结构只是读取 yaotl 用的中间表示。

`profiles/http_smb.yaotl:77-87` 展示了这些字段的取值形态：`Sleep=2`、`Jitter=20`、`Injection.Spawn64=C:\Windows\System32\Werfault.exe`。`profiles/havoc.yaotl:28-38` 则用 `Spawn64=notepad.exe` 与 `Jitter=15`。**不同 yaotl 产物不同指纹**，检测时应以二进制里的配置常量与字符串为准，而非猜想。

构建目录固定在 `/tmp/<10位ID>/`，`DeletePayload`（:1122）清理；`GetPayloadBytes`（:1024）读产物。**编译期配置注入意味着“同一源代码不同 yaotl 会产出不同哈希的二进制”**，YARA 规则不能依赖编译时间或单字节常量。

## 4. Mythic：异步构建流水线

Mythic 的构建从 HTTP 请求开始。`webserver/controllers/payload_create_webhook.go:22` 的 `CreatePayloadWebhook` 解析 `payloadDefinition` JSON，调 `rabbitmq.RegisterNewPayload`（:44），返回 `uuid`（:50）。`webserver/controllers/payload_rebuild_webhook.go`（3,350 字节）是重建入口。

`send_pt_payload_build.go:17` 的 `RegisterNewPayload` 做查重与校验：payloadtype 查询（:21-24）、`TranslationContainerID`（:29）、`Wrapper` 是否为 wrapped payload（:40-57）、`SupportedOs`（:58-63）、自动生成描述（:64-69）、UUID 生成（:72-74）、写 filemeta（:76-105）。

真正的“构建步骤”来自数据库表。`registerPayloadBuildSteps`（:232-260）：

```go
// send_pt_payload_build.go:234-259（中文注：把 payloadtype 的步骤模板复制到该 payload）
SELECT * FROM payload_build_step
WHERE payload_id IS NULL and payloadtype_id=$1 ORDER BY step_number ASC
// 逐条 INSERT INTO payload_build_step (payload_id, step_number, step_name, step_description, start_time)
// 第 1 步 start_time = now；后续步骤 StepStartTime.Valid = false
```

发送到构建容器前先做 C2 检查（`SendPayloadBuildMessage`，:263）：

```go
// send_pt_payload_build.go:278-301（节选，中文注：每类 C2 依次 OPSEC 与 Config 检查）
if opsecCheckResponse, err := RabbitMQConnection.SendC2RPCOpsecCheck(C2OPSECMessage{...}); err != nil {
    buildOutput += err.Error() + "\n"          // :283 网络/通道错误不阻断（注释掉的 checksPassed=false）
} else if !opsecCheckResponse.Success {
    checksPassed = false                       // :285 OPSEC 不通过才阻断
    buildOutput += "[-] !!! C2 OPSEC check failed !!! \n" + opsecCheckResponse.Error
}
buildOutput += fmt.Sprintf("Step 2/%d - Issuing Config Check\n", totalSteps) // :290
if configCheckResponse, err := ... SendC2RPCConfigCheck(...); err != nil { ... }
else if !configCheckResponse.Success { checksPassed = false }               // :298
```

`totalSteps` 对 P2P profile 是 2，否则 3（:272-275）。检查结果写进 payload 的 `BuildOutput`；`checksPassed` 为 false 时中止构建。**这是 Mythic 特有的“构建前 OPSEC/配置校验”阶段**，Empire 与 Havoc 无对应。

构建结果与后续操作：`recv_pt_payload_build_response.go` 处理构建回执（写入 `BuildPhase`/`BuildMessage`/`BuildStdout`/`BuildStderr`，对应 `Payload.go:22-26`）；`recv_pt_on_new_callback_response.go:14` 的 `PTOnNewCallbackResponse` 处理新回调事件。**`Payload` 的 `BuildContainer`、`BuildPhase`、`BuildMessage`（`Payload.go:22-24`）是追踪“构建到哪一步”的字段**。

## 5. 三个“生成”各自的可观测点

| 框架 | 生成期产物/痕迹 | 观察位置 |
| --- | --- | --- |
| Empire | `downloads/generated-stagers/<name 或 uuid>.txt`；监听器返回的脚本 | 服务端文件系统 |
| Havoc | `/tmp/<id>/` 编译目录；`CONFIG_BYTES` 数组常量；nasm/gcc 命令行 | 服务端进程与临时目录；产物二进制常量 |
| Mythic | `payload_build_step` 行、`Payload.Build*` 字段、构建容器日志 | 服务端数据库与容器日志 |

Havoc 编译期的命令行（gcc/nasm 参数）是主机侧最直接的痕迹：`x86_64-w64-mingw32-gcc`、`-nostdlib -mwindows`、`-e WinMain`、`nasm -f win64` 同时出现。

## 6. 出处

上游源码：BC-SECURITY/Empire `51d6a6a59c6b596b11acf8d305887c58c89b9a2e`（BSD-3-Clause）、HavocFramework/Havoc `c84f7755a8b1c0f737576bdd3a0e982a296012f1`（GPL-3.0）、its-a-feature/Mythic `94fc3df4dbfe78c7e8208099d157f48c9723b5d8`（BSD-3-Clause）。源码行号相对 `上游原文/<repo>/`。本文为自行补写的注释，与主文互为索引；取得日期 2026-12-20，编写日期 2026-12-21。静态阅读，未编译未运行。
