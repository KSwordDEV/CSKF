# 拆解注释：扩展机制与 Wasm 运行时

对应主文 [机制与源码拆解.md](../机制与源码拆解.md) 第七节。行号相对 `上游原文/sliver/`（提交 `42770b9b4fd47f2ad988cbcab95b3d3b4eb2b819`），“中文注”为自行补写。

## 1. 扩展的三个动作

服务端 `server/rpc/rpc-extensions.go` 暴露三个 RPC：`RegisterExtension`、`CallExtension`、`ListExtensions`；Wasm 另有 `server/rpc/rpc-wasm.go` 的 `RegisterWasmExtension`、`ListWasmExtensions`、`ExecWasmExtension`。六个 RPC 全部落在 `rpc.GenericHandler` 上——**扩展不是服务端直接执行，而是拼成 Envelope 发给植入体，由植入体侧处理器完成**。这一句决定了整个扩展模型的信任边界：扩展代码在目标主机上跑，服务端只做转发与校验。

`RegisterExtension` 与 `ListExtensions` 的处理器都在 `server/rpc/rpc-extensions.go` 内走 `rpc.GenericHandler`；`CallExtension` 在转发前多了一步能力检查：

```go
// server/rpc/rpc-extensions.go:40-53（节选，中文注：BOF 输出优先于 gRPC 错误）
func (rpc *Server) CallExtension(ctx context.Context, req *clientpb.CallExtensionReq) (resp *clientpb.CallExtensionResponse, err error) {
	resp = &clientpb.CallExtensionResponse{}
	err = rpc.GenericHandler(req, resp)
	if err != nil {
		// gRPC errors drop any BOF outputs that were produced, so prefer returning
		// the partial response if the implant already produced BOF output.
		if req.GetIsBOF() && req.GetWantBOFOutputs() && resp.GetResponse().GetErr() != "" {
			return resp, nil
		}
		return nil, err
	}
	return resp, nil
}
```

注释是上游原话（`:45-47`）：gRPC 错误会丢弃已经产出的 BOF 输出，所以带部分输出时宁可不返错。检测含义是**BOF 执行即使“失败”也常带着成功产出的输出**，不能只看 gRPC 状态。

能力检查在 `requireCallExtensionBOFCapabilityWithLookups`（`:55-88`）：

```go
// server/rpc/rpc-extensions.go:55-88（要点，中文注）
// IsBOF 时按 Session（sessionCapabilities）或异步 beacon（beaconCapabilities）取能力位
if capabilities&sliverpb.CapabilityBOFV1 == 0 {
	return status.Errorf(codes.FailedPrecondition, "target %s does not support built-in BOF execution", targetKind)
}
```

`CapabilityBOFV1 = 1` 在 `../Sliver/protobuf/sliverpb/sliver.proto:8-13` 的 `ImplantCapability` 枚举里定义，另有 `TUNNEL_TERMINAL_V1 = 2`、`SOCKS_FLOW_CONTROL_V1 = 4`。**能力位是植入体在 `Register.Capabilities` 里自报的**（`Register` 消息字段，`sliver.proto:49-68`），服务端只做位与；因此不支持 BOF 的旧植入体会被明确拒绝而不是静默失败。

## 2. 原生扩展：单次加载与并发等待

`implant/sliver/extension/extension.go` 的 `Extension` 接口只有五个方法：

```go
// implant/sliver/extension/extension.go:49-54（中文注：原生扩展的公共接口）
type Extension interface {
	Load() error
	Call(exportName string, arguments []byte, callback func([]byte)) error
	GetID() string
	GetArch() string
}
```

常量 `Success = 0`、`Failure = 1`（`:30-35`）是 `Call` 的约定返回码。全局状态是两张表加一把读写锁：

```go
// implant/sliver/extension/extension.go:37-47（中文注：加载中的扩展不能重复加载）
extensions      = map[string]Extension{}
extensionLoads  = map[string]*extensionLoad{}
extensionsMu    = sync.RWMutex{}

type extensionLoad struct {
	done    chan struct{}
	err     error
	waiters int
}
```

`Register`（`:62-93`）的语义值得细看：若 `extensions[id]` 已存在直接返回 `nil`（幂等）；若 `extensionLoads[id]` 存在说明另一个 goroutine 正在加载，则 `waiters++` 后 `<-loading.done`，醒来返回 `loading.err`（**共享同一次加载的结果，不会加载两次**）；否则自己也插一个 `extensionLoad` 标记，`Load()` 成功后写入 `extensions` 并 `close(done)`，失败则不发布并在 `defer` 里关闭以唤醒等待者。`Run`（`:105-120`）找不到扩展返回 `errors.New("{{if .Config.Debug}} extension not found{{end}}")`——注意这是一条 Go template 指令，生成时由 Debug 开关决定这句话留不留，属于上游有意把错误信息也模板化。

## 3. BOF 与非 BOF 的分野

`implant/sliver/handlers/handlers_extensions.go` 的 `callExtension`（`:52-102`）是植入体侧唯一的入口：

```go
// implant/sliver/handlers/handlers_extensions.go:52-102（要点，中文注）
if callReq.IsBOF {
	// 走 execute(BOFData, Export, Args)，逐条 output
	if callReq.WantBOFOutputs {
		// 每条 BOFOutput{Type: int32(output.Type), Data: append([]byte(nil), output.Data...)}
	} else {
		// 把 output.Data 依次拼成一段 Output
	}
} else {
	// extension.Run(callReq.Name, callReq.Export, callReq.Args, callback)
	// callback 只取第一个结果并拷贝，callExtension 返回之后才回包
}
```

- **BOF**（Beacon Object File）：请求自带 `BOFData`，每次执行都是“临时加载对象文件”，不依赖事先注册，因此可以一次性的跑任意 BOF；输出分段回传，`WantBOFOutputs` 为真时保留每段的 `Type`（这与 Cobalt Strike BOF 的 `BeaconOutput` 类型编号语义一致，便于客户端按类型解析）。
- **非 BOF**：必须先 `RegisterExtension` 把 `Data`（一个 `.so`/`.dll`/`.dylib`）存进扩展表，之后 `Call` 只能按 `Name` 取已注册的扩展；回调只取第一个输出。

`registerExtensionHandler`/`registerExtension`（`:32-50`）把 `RegisterExtensionReq` 反序列化后调 `extension.Register(factory(Data, Name, OS, Init))`，失败也照常回 `RegisterExtension{Response}` 并把 `Err` 填成 `err.Error()`——即**扩展加载失败是正常响应而不是 RPC 错误**。

## 4. Wasm 扩展：注册是缓存，执行才实例化

Wasm 那一路与 BOF 的同步模式完全不同。`implant/sliver/handlers/extensions-wasm.go` 有三个处理器：

- `registerWasmExtensionHandler`：**并不立即加载或执行**，只把 `RegisterWasmExtensionReq` 放进 `tunnel_handlers.WasmExtensionCache`，等随后的 `MsgExecWasmExtensionReq` 才真正实例化。注释的原意是允许“先注册、后按名字执行”，同时也意味着注册本身不产生可观测副作用。
- `listWasmExtensionsHandler`：返回缓存里的名字表。
- `deregisterWasmExtensionHandler`：从缓存删除；若不存在返回错误 `"Wasm extension not registered"`。

实际运行时在 `implant/sliver/extension/wasm.go`：

```go
// implant/sliver/extension/wasm.go:44-58（中文注：一个 Wasm 模块 + 三条管道）
type WasmExtension struct {
	Name    string
	ctx     context.Context
	lock    *sync.Mutex
	mod     api.Module
	config  wasi.ModuleConfig
	runtime wazero.Runtime
	closer  io.Closer
	Stdin   *wasmPipe
	Stdout  *wasmPipe
	Stderr  *wasmPipe
}

// implant/sliver/extension/wasm.go:61-63（中文注：TryLock 成功即返回 true，语义可疑）
func (w *WasmExtension) IsExecuting() bool { return w.lock.TryLock() }
```

`IsExecuting` 用 `TryLock()` 的返回值——尝试加锁成功说明“当前没人执行”，返回的却是 `true`。这是上游代码里一个语义可疑之处，本专题只如实记录，不做修正建议。`Execute`（`:66-93`）的流程是：`lock.Lock` 后把 `"wasi"` 拼在参数最前（wazero 的 WASI 约定），`conf.WithArgs(args...)`，`runtime.InstantiateModule(w.ctx, w.mod, w.config.WithStdout(...).WithStderr(...))`；若返回 `*sys.ExitError` 且退出码非零，则往 `w.Stderr.Writer` 写 `"exit_code: %d\n"` 并返回 `exitCode, nil`（**非零退出不算 Go 层错误**），其他错误才返回 `0, err`。`NewWasmExtension`（`:104-134`）用 `io.Pipe()` 建 stdin/stdout/stderr 三条管道，`wazero.NewRuntime` 创建运行时，`wasi_snapshot_preview1.Instantiate` 注册 WASI，再 `CompileModule` 编译 wasm 字节；可选内存文件系统由 `makeWasmMemFS(memFS)` 提供。文件头带 build 约束 `//go:build (windows && (amd64 || 386)) || (darwin && (arm64 || amd64)) || (linux && (amd64 || 386))`，Wasm 扩展只在 64/32 位 x86 与 arm64 上编入。

## 5. 从操作员到主机的完整路径

1. 操作员在 client 侧 `client/command/extensions/extensions.go` 里发 `RegisterExtension`（BOF/Wasm/原生的分支不同：BOF 不走注册，直接 `CallExtension` 带 `BOFData`）。
2. 服务端 `CallExtension` 做能力位校验，再 `GenericHandler` 序列化成 Envelope（`Type = MsgCallExtensionReq`）发给 session 或入 beacon 任务表。
3. 植入体 `callExtensionHandler` 反序列化 `CallExtensionReq`，按 `IsBOF` 或 `Name` 分派。
4. 回包同样走 `Response.Err` 或 `Output`，服务端 `getError` 把非空 `Err` 变成 gRPC `FailedPrecondition`——除非是带输出的 BOF（见第 1 节）。

## 6. 检测含义

| 机制 | 主机上可能的痕迹 | 说明 |
| --- | --- | --- |
| 原生扩展 `.so`/`.dll` | 释放到磁盘的扩展文件、`dlopen`/`LoadLibrary` | 路径由植入体决定，不在本专题归档的代码里 |
| BOF 执行 | 内存中临时加载对象文件、`VirtualAlloc`/`mmap` 类调用 | 不走磁盘，难有文件痕迹 |
| Wasm 扩展 | wazero 运行时、`wasm` 模块内存表 | 进程内，无文件落盘则仅内存可见 |
| 扩展加载失败 | 回包里 `Response.Err` 文本 | 不在审计日志里，仅在双端内存/网络 |

**审计日志并不记录扩展调用**：全仓只有 `server/handlers/sessions.go:118` 与 `server/handlers/beacons.go:120` 两处调用 `log.AuditLogger.Warn`（新会话、新 beacon），扩展与 BOF 的执行不会进入 `audit.json`，需要靠任务表（beacon 模式）或主机侧行为检测补上。

## 7. 出处

上游 BishopFox/sliver 提交 `42770b9b4fd47f2ad988cbcab95b3d3b4eb2b819`，GPL-3.0；本文为自行补写的源码注释，与主文 [机制与源码拆解.md](../机制与源码拆解.md) 第七节互为索引。取得日期 2026-12-20，编写日期 2026-12-21。静态阅读，未编译未运行；Wasm 与 BOF 的实际运行效果未验证。
