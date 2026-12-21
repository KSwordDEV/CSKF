# 拆解注释：任务模型与 Envelope 往返

对应主文 [机制与源码拆解.md](../机制与源码拆解.md) 第二节与第三节。所有路径相对 `上游原文/sliver/`，提交 `42770b9b4fd47f2ad988cbcab95b3d3b4eb2b819`。以下代码为原文节选，行内“中文注”为自行补写，不是上游注释。

## 1. 三种 ID，各自解决不同问题

一次 RPC 调用最终变成一串字节发给植入体，中间有三层标识：

| 标识 | 产生位置 | 作用 |
| --- | --- | --- |
| `Request.SessionID` / `Request.BeaconID` | 客户端填写 | 服务端路由到哪个会话或 beacon |
| `Envelope.ID` | 服务端 `core.EnvelopeID()` | 一次请求-响应的配对键，同时是 gRPC 响应中的超级信封 ID |
| beacon 任务行 ID（`task.ID.String()`） | 服务端数据库 | 异步任务持久化与事后查询 |

`server/rpc/rpc.go:183-214` 的 `GenericHandler` 是同步路径的唯一入口。它只做四件事：取 `req.GetRequest()`（空则 `ErrMissingRequestField`），若 `Async` 为真转 `asyncGenericHandler`，否则按 `SessionID` 取连接（空则 `ErrInvalidSessionID`），`proto.Marshal(req)` 后交给 `session.Request(...)`，最后 `proto.Unmarshal` 到响应并检查植入体返回的 `Err`。

```go
// server/rpc/rpc.go:195-213（节选，中文注：同步请求的完整往返）
session := core.Sessions.Get(request.SessionID)
if session == nil {
	return ErrInvalidSessionID
}
reqData, err := proto.Marshal(req)                       // 请求体是“整个 RPC 请求消息”
...
data, err := session.Request(sliverpb.MsgNumber(req), rpc.getTimeout(req), reqData)
...
err = proto.Unmarshal(data, resp)                        // 植入体回的就是同类型的响应消息
...
return rpcError(rpc.getError(resp))                      // 植入体 Err 字段 → gRPC FailedPrecondition
```

三个细节值得单独解释：

- `sliverpb.MsgNumber(req)`：Envelope 的 `Type` 字段不是单独的参数，而是**用 protobuf 消息的全名数字编号**（`MsgLsReq` 等常量），这样服务端与植入体各自 switch 同一个整数，新增消息不需要改信封结构。
- `rpc.getTimeout`（`server/rpc/rpc.go:281-287`）：`Timeout` 小于 1 秒时取 `minTimeout`（`:51`，30 秒），避免客户端用 `Timeout: 0` 制造永不结束的等待。
- `rpc.getError`（`:290-296`）：`respHeader.Err != ""` 时返回 `status.Error(codes.FailedPrecondition, respHeader.Err)`。**错误文本来自植入体所在主机**，这解释了客户端报错里为什么会出现目标机的路径、用户名或系统错误。

## 2. 信封的形态：为什么不用 gRPC

`protobuf/sliverpb/sliver.proto:31-39`（在 `../Sliver/protobuf/sliverpb/sliver.proto`）注释写得很直接：Envelope 不能用 gRPC，因为植入体侧有多种传输：

```go
// sliver.proto:33-39（其 .pb.go 在 上游原文/sliver/protobuf/sliverpb/sliver.pb.go）
message Envelope {
	int64 ID = 1;                     // 配对键
	uint32 Type = 2;                  // 消息类型编号（MsgNumber）
	bytes Data = 3;                   // 序列化后的 protobuf
	bool UnknownMessageType = 4;      // 未知类型回执
}
```

服务端与植入体之间因此只有两种形态：**Envelope 流**（mTLS、HTTP 会话、DNS 等各自把 Envelope 装进自己的帧格式）和**不经过 gRPC 的 gRPC 边界**（client ↔ server 用 gRPC，server ↔ implant 用 Envelope）。这一点是理解整个架构的钥匙：所有会话命令（`Ls`、`Ps`、`ExecuteAssembly`…）在 gRPC 层是类型明确的 RPC，到了植入体侧又退化成 `Type + Data`。

## 3. 请求-响应配对：`RequestContext` 与单容量回包通道

```go
// server/core/sessions.go:175-224（节选，中文注：一次同步请求的阻塞与超时）
resp := make(chan *sliverpb.Envelope, 1) // :184 回包通道，容量 1
reqID := EnvelopeID()                    // :185 8 字节随机数
connection.Resp[reqID] = resp            // :189 登记
defer delete(connection.Resp, reqID)     // :190 无论成败都清理
...
err := connection.SendEnvelopeUntil(&sliverpb.Envelope{ID: reqID, Type: msgType, Data: data}, ctx.Done(), sendTimeout)
...
select {
case respEnvelope := <-resp:
	if respEnvelope.UnknownMessageType {
		return nil, ErrUnknownMessageType // :208 植入体不认识这个 Type
	}
	return respEnvelope.Data, nil
case <-ctx.Done():
	return nil, ErrImplantTimeout
}
```

`EnvelopeID()`（`server/core/core.go:26-31`）用 8 字节 `crypto/rand` 小端解释为 `int64`，不是自增计数器，所以被植入体猜中的概率可以忽略。回包通道容量为 1 配合 `DeliverResponse`（`server/core/connnection.go:264-284`）的“重复或迟到回包拒绝”逻辑：植入体若对同一个 ID 回两次，第二次会被丢弃，不会被误当作另一个请求的响应。`SendEnvelopeUntil`（`server/core/connnection.go:200-262`）的注释（`:207-210`）强调“所有生产者都必须走这个方法而不是直接写 `Send`，否则阻塞的传输会永久卡住生产者”，发送超时取默认 `DefaultImplantSendTimeout`，超时返回 `ErrImplantSendTimeout`。

**检测含义**：同步请求在 `ImplantConnection.Resp` 里只留一次性条目，进程崩溃或断线后没有持久痕迹；持久痕迹在审计日志与 beacon 任务表里（见第 5 节）。

## 4. 异步路径：`asyncGenericHandler` 与 beacon 任务表

```go
// server/rpc/rpc.go:217-260（节选，中文注：beacon 任务不是直接发，而是入库）
beacon, err := db.BeaconByID(request.BeaconID)
if beacon == nil || err != nil {
	rpcLog.Errorf("Invalid beacon ID in request: %s", err)
	return ErrInvalidBeaconID
}
request.SessionID = ""                                // :232 清掉无用字段
request.BeaconID = ""
reqData, err := proto.Marshal(req)                    // :234 重新序列化
taskResponse := resp.GetResponse()
taskResponse.Async = true                             // :239 告诉客户端“这是异步任务”
taskResponse.BeaconID = beacon.ID.String()
task, err := beacon.Task(&sliverpb.Envelope{Type: sliverpb.MsgNumber(req), Data: reqData}) // :241-244
...
parts := strings.Split(string(req.ProtoReflect().Descriptor().FullName().Name()), ".")
task.Description = parts[len(parts)-1]                // :249-251 “LsReq” 这类描述从消息全名截取
db.Session().Save(task)                               // :252 落库
taskResponse.TaskID = task.ID.String()                // :257 客户端用 TaskID 轮询结果
```

`beacon.Task` 与 `beacon.Register` 走的数据库模型不在本专题归档范围内，但 `server/handlers/beacons.go:124-186` 的取任务逻辑显示了它的字段语义：`PendingBeaconTasksByBeaconID` 返回的行在发出时被置 `State = models.SENT`、写 `SentAt`，回包时置 `State = models.COMPLETED`、写 `CompletedAt`（`:188-217`）。也就是说 **beacon 模式下每个任务都有一行带请求体、状态与时间的数据库记录**，这是服务端取证最有价值的位置之一；`task.Description` 只记消息类型名，不含参数，参数要解开 `Request` 字段。

## 5. 植入体侧：session 主循环与 beacon 主循环的分叉

`implant/sliver/runner/runner.go` 的两个入口在 `Main()` 里由 Go template 静态选择（`:119-125`）：`{{if .Config.IsBeacon}} beaconStartup() {{else}} sessionStartup() {{end}}`，服务模式走 `svc.Run`。这行是模板指令，生成时被替换成常量分支，所以**同一份源码能编出 session 或 beacon 两种植入体，行为差异不来自运行期开关**。

session 主循环（`runner.go:621-727`）：

```go
// implant/sliver/runner/runner.go:653-660（节选，中文注：session 上线第一件事是登记）
register := registerSliver()
register.ActiveC2 = connection.URL()
register.ProxyURL = connection.ProxyURL()
err = connection.SendEnvelope(wrapEnvelope(sliverpb.MsgRegister, register))
```

上线后进入 `select`（`:663-726`）：`specialHandlers`（`MsgCloseSession` 等）命中即 `return ErrTerminate`（`:673`），由 `sessionStartup` 做 `connection.Cleanup`；`pivotHandlers`/`rportfwdHandlers` 以 `go handler(envelope, connection)` 并发派发；`sysHandlers` 在 Windows 上用 `handlers.WrapperHandler(handler, envelope.Data, callback)` 并注释说明 `ImpersonateLoggedOnUser` 只作用于调用线程（`:685-689`），因此必须把整个处理器连同回包放在同一 goroutine；非 Windows 则 `go handler(envelope.Data, func(data []byte, err error){ connection.SendEnvelope(&sliverpb.Envelope{ID: responseID, Data: data}) })`（`:692-696`）。最后 `default` 分支回 `Envelope{ID: envelope.ID, UnknownMessageType: true}`（`:722-724`）。

beacon 主循环与任务派发的完整走读见主文 3.5 节，这里只补一条与任务模型直接相关的结论：**beacon 的回包不走 `Resp[reqID]` 配对**，而是把 `Envelope` 整个塞进 `BeaconTasks.Tasks` 数组批量带回，再由 `beaconTaskResults` 按 `EnvelopeID` 反查任务行（`server/handlers/beacons.go:188-217`）。这解释了为什么 beacon 任务没有 `RequestContext` 的 30 秒等待：它的“响应”要等下一次回连。

## 6. 这条链路上的可观测点

| 位置 | 能看到什么 | 局限 |
| --- | --- | --- |
| 服务端 `sliver.json`/`sliver.log` | `rpcLog.Debugf("Successfully tasked beacon: %#v", taskResponse)`（`server/rpc/rpc.go:258`）等调试级记录 | 默认级别下 Debug 不落盘 |
| 服务端 `audit.json` | 新会话、新 beacon 两条 `AuditLogger.Warn`，含 Register 字段 | 不含具体任务参数 |
| 服务端数据库 | beacon 任务行（Type、Request、State、SentAt、CompletedAt） | 需数据库读取权限，属服务端取证 |
| 植入体进程内存 | `connection.Resp` map、`pendingResults` 队列 | 需内存取证，易失 |
| 网络 | Envelope 帧（mTLS 有 Ed25519 签名头，HTTP 有会话密钥与 nonce） | 各传输各自编码，无单一定式 |

## 7. 出处

上游 BishopFox/sliver 提交 `42770b9b4fd47f2ad988cbcab95b3d3b4eb2b819`，GPL-3.0；源码行号相对 `上游原文/sliver/`，`sliver.proto` 行号相对 `../Sliver/`。本文为自行补写的注释，与主文互为索引；取得日期 2026-12-20，编写日期 2026-12-21。静态阅读，未编译未运行。
