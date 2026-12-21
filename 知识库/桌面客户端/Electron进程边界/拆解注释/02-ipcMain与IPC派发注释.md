# `ipcMain` 注册表与主进程 IPC 派发：逐段注释

对应原文：
- `上游原文/electron/lib/browser/api/ipc-main.ts`（原路径 `lib/browser/api/ipc-main.ts`）
- `上游原文/electron/lib/browser/ipc-main-impl.ts`（原路径 `lib/browser/ipc-main-impl.ts`）
- `上游原文/electron/lib/browser/ipc-dispatch.ts`（原路径 `lib/browser/ipc-dispatch.ts`）
- `上游原文/electron/lib/browser/ipc-main-internal.ts`（原路径 `lib/browser/ipc-main-internal.ts`）
- `上游原文/electron/lib/common/ipc-messages.ts`（原路径 `lib/common/ipc-messages.ts`）
- `上游原文/electron/lib/browser/rpc-server.ts`（原路径 `lib/browser/rpc-server.ts`）
- `上游原文/electron/shell/common/api/api.mojom`（原路径 `shell/common/api/api.mojom`）
- `上游原文/electron/shell/browser/api/electron_api_ipc_dispatch.cc`（原路径 `shell/browser/api/electron_api_ipc_dispatch.cc`）

上游 `electron/electron`，标签 `v45.8.2`，提交 `829b69e8cb3579771a0412e5ba35f46aabc55de8`，MIT。TS 文件为 Electron 项目原创；C++ 文件头署名 `Copyright (c) 2026 Anthropic, PBC.`，同按 MIT 许可。代码块保留原文，`//` 后中文为本库补写注释；行号指上游原文行号，节选中 `...` 表示省略的源码。

本版的一个关键事实：在较早的 Electron 中，渲染进程发来的 IPC 会先变成主进程 JS 里的 `ipc` 事件，由 `lib/browser/rpc-server.ts` 等脚本用 JavaScript 逐层 `emit` 转发；而在 `v45.8.2` 中，公开 IPC 的派发已经下沉到 C++ 的 `electron_api_ipc_dispatch.cc`，由绑定对象在启动时接收 `ipcMain` 与 `ipcMainInternal` 两个 JS `IpcMainImpl` 实例（`%Promise%` 构造器由 C++ 在自己的 `Setup` 里取得，见第 2 节），之后直接在 C++ 里查注册表、调用 JS 函数、组装回复。JS 层只剩 `IpcMainImpl` 这个轻量注册表加几行引导脚本；`lib/browser/rpc-server.ts` 在本提交仍然存在，但只剩 14 行，只负责在 `ipcMainInternal` 上处理 `BROWSER_GET_PROCESS_MEMORY_INFO` 与 `BROWSER_PRELOAD_ERROR` 两条内部通道（见第 1.2 节）。看旧文章或旧版源码里的 `rpc-server.ts` 调用链，不能直接套用到本提交。

## 1. JS 侧：`ipcMain` 只是单例 + 一张 `Map`（`ipc-main.ts` L1-5，`ipc-main-impl.ts` L1-35）

```ts
// lib/browser/api/ipc-main.ts L1-5（全文）
import { IpcMainImpl } from '@electron/internal/browser/ipc-main-impl';

const ipcMain = new IpcMainImpl();   // 主进程模块加载时只创建一个实例

export default ipcMain;
```

```ts
// lib/browser/ipc-main-impl.ts L5-35（节选）
export class IpcMainImpl extends EventEmitter implements Electron.IpcMain {
  private _invokeHandlers: Map<string, (e: IpcMainInvokeEvent, ...args: any[]) => void> = new Map();
  // 私有 Map：通道名 → 处理器。C++ 派发代码后面就是直接读这个属性（见第 6 节）

  constructor() {
    super();

    // Do not throw exception when channel name is "error".
    this.on('error', () => {});      // 注册空 error 监听器，避免有人把通道命名为 'error' 时 EventEmitter 抛未处理错误
  }

  handle: Electron.IpcMain['handle'] = (method, fn) => {
    if (this._invokeHandlers.has(method)) {
      throw new Error(`Attempted to register a second handler for '${method}'`);   // 重复注册直接抛错
    }
    if (typeof fn !== 'function') {
      throw new TypeError(`Expected handler to be a function, but found type '${typeof fn}'`);  // 非函数直接抛 TypeError
    }
    this._invokeHandlers.set(method, fn);   // 校验通过后才写入 Map
  };

  handleOnce: Electron.IpcMain['handleOnce'] = (method, fn) => {
    this.handle(method, (e, ...args) => {
      this.removeHandler(method);   // 先移除再调用：处理器执行期间若处理器内部再 handle 同名通道，不会被“残留”占用挡住
      return fn(e, ...args);        // 转发返回值或 Promise，由 C++ 侧等待其 settle
    });
  };

  removeHandler(method: string) {
    this._invokeHandlers.delete(method);   // 仅删除；不存在时 delete 不抛错
  }
}
```

要点：`handle` 的校验发生在 JS 层，C++ 派发时只检查 `_invokeHandlers` 是不是 `Map`、取出的值是不是 `Function`（第 6 节），不会再次验证注册参数。`_invokeHandlers` 没有用真正的私有字段 `#`，所以 C++ 可以通过属性名读取。

### 1.1 引导脚本：把两个 `IpcMainImpl` 实例交给 C++（`ipc-dispatch.ts` L1-7，`ipc-main-internal.ts` L1-3）

```ts
// lib/browser/ipc-dispatch.ts L1-7（全文）
import { ipcMainInternal } from '@electron/internal/browser/ipc-main-internal';

import { ipcMain } from 'electron/main';

// IPC from renderers and service workers is delivered to its listeners by
// api::ipc_dispatch; it only needs these JS-side objects.
process._linkedBinding('electron_browser_ipc_dispatch').setup({ ipcMain, ipcMainInternal });
// 取链接进二进制的内部绑定，把公开 ipcMain 与内部 ipcMainInternal 交给 C++ 的 Setup
```

```ts
// lib/browser/ipc-main-internal.ts L1-3（全文）
import { IpcMainImpl } from '@electron/internal/browser/ipc-main-impl';

export const ipcMainInternal = new IpcMainImpl() as ElectronInternal.IpcMainInternal;
// 另一份独立实例：只用于 internal 消息，应用代码无法通过 require('electron').ipcMain 拿到它
```

```ts
// lib/common/ipc-messages.ts L1-14（全文）
export const enum IPC_MESSAGES {
  BROWSER_PRELOAD_ERROR = 'BROWSER_PRELOAD_ERROR',
  BROWSER_GET_PROCESS_MEMORY_INFO = 'BROWSER_GET_PROCESS_MEMORY_INFO',

  GUEST_VIEW_INTERNAL_DISPATCH_EVENT = 'GUEST_VIEW_INTERNAL_DISPATCH_EVENT',

  GUEST_VIEW_MANAGER_CREATE_AND_ATTACH_GUEST = 'GUEST_VIEW_MANAGER_CREATE_AND_ATTACH_GUEST',
  GUEST_VIEW_MANAGER_DETACH_GUEST = 'GUEST_VIEW_MANAGER_DETACH_GUEST',
  GUEST_VIEW_MANAGER_CALL = 'GUEST_VIEW_MANAGER_CALL',
  GUEST_VIEW_MANAGER_PROPERTY_GET = 'GUEST_VIEW_MANAGER_PROPERTY_GET',
  GUEST_VIEW_MANAGER_PROPERTY_SET = 'GUEST_VIEW_MANAGER_PROPERTY_SET',

  IMPORT_SHARED_TEXTURE_RELEASE_RENDERER_TO_MAIN = 'IMPORT_SHARED_TEXTURE_RELEASE_RENDERER_TO_MAIN'
}
```

`IPC_MESSAGES` 是 `const enum`，只在编译期内联为字符串字面量；其中 `BROWSER_PRELOAD_ERROR`、`BROWSER_GET_PROCESS_MEMORY_INFO` 与 `preload_environment.cc` 中硬编码的通道名一致（见 `05-沙箱预加载与模块白名单注释.md`）。`ipc-dispatch.ts` 自身只做注入，不注册任何通道监听器；本提交中 `ipcMainInternal` 的两条内部通道处理器位于 `lib/browser/rpc-server.ts` L1-L14（见第 1.2 节）。

C++ 侧接收这些 Mojo 调用的接口定义在 [`shell/common/api/api.mojom`](../上游原文/electron/shell/common/api/api.mojom) L100-L128（中文注释为补写）：

```mojom
// api.mojom L100-128（原文；中文为补写注释）
interface ElectronApiIPC {
  // Emits an event on |channel| from the ipcMain JavaScript object in the main
  // process.
  Message(
      bool internal,
      string channel,
      SerializedValue arguments);   // 单向消息（send/sendSync 的传输）；internal 决定只投给 ipcMainInternal 还是公开派发

  // Emits an event on |channel| from the ipcMain JavaScript object in the main
  // process, and returns the response.
  Invoke(
      bool internal,
      string channel,
      SerializedValue arguments) => (SerializedValue result);   // invoke：单次回复，result 内部是 {result}/{error} 序列化对象

  ReceivePostMessage(string channel, blink.mojom.TransferableMessage message);   // postMessage：可携带转移的端口

  // Emits an event on |channel| from the ipcMain JavaScript object in the main
  // process, and waits synchronously for a response.
  [Sync]
  MessageSync(
    bool internal,
    string channel,
    SerializedValue arguments) => (SerializedValue result);   // 同步阻塞：渲染线程等待主进程写入 returnValue

  MessageHost(
      string channel,
      SerializedValue arguments);   // sendToHost：发往 <webview> 宿主
}
```

接口注释仍使用“from the ipcMain JavaScript object”的旧说法，实际浏览器侧实现已把这些调用转给 `ipc_dispatch` 的 C++ 函数（第 8～12 节）。四个 `internal` 布尔参数对应 `IpcMainEvent`/`SendMessage` 等调用中的 `internal` 实参，决定消息只投递给 `ipcMainInternal` 还是走公开派发面。

### 1.2 `ipcMainInternal` 的内部通道处理器（`lib/browser/rpc-server.ts` L1-14）

`ipc-dispatch.ts` 只注入两个 `IpcMainImpl` 实例，并不注册监听器；本提交中 `ipcMainInternal` 的通道处理器位于 `lib/browser/rpc-server.ts`，全文只有 14 行：

```ts
// lib/browser/rpc-server.ts L1-14（全文）
import { ipcMainInternal } from '@electron/internal/browser/ipc-main-internal';
import { IPC_MESSAGES } from '@electron/internal/common/ipc-messages';

ipcMainInternal.handle(IPC_MESSAGES.BROWSER_GET_PROCESS_MEMORY_INFO, function (event) {
  if (event.type !== 'frame') return;
  // Report the calling frame's own renderer process, which for an
  // out-of-process iframe is not the main frame's.
  return event.sender._getProcessMemoryInfo(event.processId);
});

ipcMainInternal.on(IPC_MESSAGES.BROWSER_PRELOAD_ERROR, function (event, preloadPath: string, error: Error) {
  if (event.type !== 'frame') return;
  event.sender?.emit('preload-error', event, preloadPath, error);
});
```

- L4-L9：`BROWSER_GET_PROCESS_MEMORY_INFO` 用 `handle` 注册，对应渲染端 `preload_environment.cc` L120-L150 经 `ipcRendererInternal` 发出的 `invoke`；只处理 `event.type === 'frame'` 的事件，并把调用交给 `event.sender._getProcessMemoryInfo(event.processId)`。源码注释提醒：进程外 iframe 应报告调用 frame 自己的渲染进程，而不是主框架的进程。
- L11-L14：`BROWSER_PRELOAD_ERROR` 用 `on` 注册，对应渲染端 `ReportPreloadError`（`preload_environment.cc` L173-L187）经 `ipcRendererInternal` 发出的 `send`；同样只接受 frame 事件，随后在 `event.sender` 上触发 `preload-error` 事件，参数为 `(event, preloadPath, error)`。这与 `api.mojom` L10-L23 中 `PreloadScriptData.error` 的注释“surfaced via the 'preload-error' event”相呼应。

这两条通道都只通过 `ipcRendererInternal`（`internal=true`）发送、只进入 `ipcMainInternal`，应用用 `ipcMain.on(...)`/`ipcMain.handle(...)` 注册的同名通道收不到。`rpc-server.ts` 未处理 `IPC_MESSAGES` 枚举中的其余条目（`GUEST_VIEW_*`、`IMPORT_SHARED_TEXTURE_RELEASE_RENDERER_TO_MAIN` 等）；`event.sender._getProcessMemoryInfo` 的实现与 `preload-error` 事件的公开文档不在本专题已归档的 28 个文件中。

## 2. C++ 侧注册表：`Registry` 与一次性注入（`electron_api_ipc_dispatch.cc` L34-45、L880-909）

```cpp
// electron_api_ipc_dispatch.cc L34-45
// The JS objects dispatch needs, handed over once by
// lib/browser/ipc-dispatch.ts.
struct Registry {
  v8::Global<v8::Object> ipc_main;             // ipcMain 对象
  v8::Global<v8::Object> ipc_main_internal;    // ipcMainInternal：仅 Electron 内部通道使用
  v8::Global<v8::Value> promise_constructor;   // %Promise% 构造器，用于判断“原生 Promise”
};

Registry& GetRegistry() {
  static base::NoDestructor<Registry> registry; // 进程级单例；不析构，避免退出顺序问题
  return *registry;
}
```

```cpp
// L880-909（节选）
void Setup(v8::Isolate* isolate, const gin_helper::Dictionary& options) {
  auto& registry = electron::ipc_dispatch::GetRegistry();
  v8::Local<v8::Object> object;
  if (options.Get("ipcMain", &object))
    registry.ipc_main.Reset(isolate, object);            // 保存 ipcMain 的全局句柄
  if (options.Get("ipcMainInternal", &object))
    registry.ipc_main_internal.Reset(isolate, object);   // 保存内部派发对象
  v8::Local<v8::Context> context = isolate->GetCurrentContext();
  v8::Local<v8::Promise::Resolver> resolver;
  v8::Local<v8::Value> constructor;
  if (v8::Promise::Resolver::New(context).ToLocal(&resolver) &&
      resolver->GetPromise()
          ->Get(context, gin::StringToSymbol(isolate, "constructor"))
          .ToLocal(&constructor)) {
    registry.promise_constructor.Reset(isolate, constructor);  // 记录 %Promise%，而不是从全局抄一个可被改写的引用
  }
}

void Initialize(v8::Local<v8::Object> exports, v8::Local<v8::Value> unused,
                v8::Local<v8::Context> context, void* priv) {
  v8::Isolate* const isolate = electron::JavascriptEnvironment::GetIsolate();
  gin_helper::Dictionary dict{isolate, exports};
  dict.SetMethod<&Setup>("setup");   // 只对主进程暴露 setup，由 JS 引导阶段调用一次
}
```

说明：`Setup` 由 `lib/browser/ipc-dispatch.ts` L7 以 `{ ipcMain, ipcMainInternal }` 两个属性调用（见第 1.1 节）。`Registry` 注释说三个对象都由该脚本交出，但从上面代码可见 `promise_constructor` 并不在 options 里，而是 `Setup` 新建 `Promise::Resolver` 后从 `promise.constructor` 取得（L887-L895），这样渲染端无法向主进程注入伪造的 `%Promise%`。`IsReady()`（L570-573）只检查 `ipc_main` 与 `ipc_main_internal` 是否非空，不检查 `promise_constructor`。

## 3. 参数展开：`BuildArgv`（L121-142）

```cpp
// L121-142
// argv = [channel, event, ...args], or [event, ...args] without |channel|.
void BuildArgv(v8::Local<v8::Context> context,
               const std::string* channel,
               v8::Local<v8::Object> event,
               v8::Local<v8::Value> args,
               v8::LocalVector<v8::Value>* argv) {
  v8::Isolate* isolate = JavascriptEnvironment::GetIsolate();
  if (channel)
    argv->push_back(gin::StringToV8(isolate, *channel));   // send/sendSync 形态：第一个参数是 channel
  argv->push_back(event);                                  // 第二个（invoke 时为第一个）是事件对象
  if (args->IsArray()) {                                   // 序列化后的参数必须仍是 V8 数组，否则一个都不展开
    v8::Local<v8::Array> array = args.As<v8::Array>();
    const uint32_t length = array->Length();
    argv->reserve(2 + length);
    for (uint32_t i = 0; i < length; ++i) {
      v8::Local<v8::Value> item;
      if (!array->Get(context, i).ToLocal(&item))
        item = v8::Undefined(isolate);                     // 取值失败用 undefined 占位，不中断派发
      argv->push_back(item);
    }
  }
}
```

两套参数形状：`Message`/`PostMessage` 用带 `channel` 的版本，`RunInvokeHandler`（L421）传 `nullptr` 作为 `channel`，因此处理器收到的签名是 `(event, ...args)`，通道名只用于查找处理器。

## 4. 事件对象装饰：`returnValue` 与 `reply`（L144-220）

```cpp
// L146-177（节选）
// event._replyChannel.sendReply(value)
void SendReply(v8::Local<v8::Context> context,
               v8::Local<v8::Object> event,
               v8::Local<v8::Value> value) {
  v8::Isolate* isolate = JavascriptEnvironment::GetIsolate();
  if (gin_helper::internal::ReplyChannel* channel =
          api::ReplyChannelOf(isolate, event)) {   // 从事件的内部字段取出回复通道
    channel->SendReply(isolate, value);            // 把回复交给 C++ 通道，跨进程送回渲染端
  }
}

void ReturnValueGetter(v8::Local<v8::Name> name,
                       const v8::PropertyCallbackInfo<v8::Value>& info) {
  info.GetReturnValue().SetUndefined();            // 读取 event.returnValue 永远是 undefined
}

void ReturnValueSetter(v8::Local<v8::Name> name,
                       v8::Local<v8::Value> value,
                       const v8::PropertyCallbackInfo<v8::Boolean>& info) {
  v8::Isolate* isolate = info.GetIsolate();
  SendReply(isolate->GetCurrentContext(), info.Holder(), value);  // 赋值即回复同步消息
}

void AddReturnValue(v8::Local<v8::Context> context,
                    v8::Local<v8::Object> event) {
  std::ignore = event->SetNativeDataProperty(
      context, Str(JavascriptEnvironment::GetIsolate(), "returnValue"),
      ReturnValueGetter, ReturnValueSetter, v8::Local<v8::Value>(),
      v8::DontEnum);                               // 不可枚举的原生访问器，借用 JS setter 语义
}
```

```cpp
// L179-220（节选）
// event.reply(channel, ...args) =>
//     event.sender.sendToFrame([event.processId, event.frameId], channel, ...args)
void ReplyImpl(const v8::FunctionCallbackInfo<v8::Value>& info) {
  v8::Isolate* isolate = info.GetIsolate();
  v8::Local<v8::Context> context = isolate->GetCurrentContext();
  if (!info.Data()->IsObject())
    return;
  v8::Local<v8::Object> event = info.Data().As<v8::Object>();   // 数据槽里存的是事件对象
  v8::Local<v8::Value> sender = GetProperty(context, event, "sender");
  if (!sender->IsObject())
    return;
  v8::Local<v8::Value> frame_parts[] = {
      GetProperty(context, event, "processId"),
      GetProperty(context, event, "frameId")};                  // 回复目标 = 消息来源的 (processId, frameId)
  v8::LocalVector<v8::Value> argv(isolate);
  argv.reserve(info.Length() + 1);
  argv.push_back(v8::Array::New(isolate, frame_parts, 2));
  for (int i = 0; i < info.Length(); ++i)
    argv.push_back(info[i]);
  std::ignore = CallMethod(context, sender.As<v8::Object>(), "sendToFrame",
                           argv.size(), argv.data());           // 实际转调 webContents.sendToFrame
}

void ReplyGetter(v8::Local<v8::Name> name,
                 const v8::PropertyCallbackInfo<v8::Value>& info) {
  v8::Isolate* isolate = info.GetIsolate();
  v8::Local<v8::Context> context = isolate->GetCurrentContext();
  v8::Local<v8::Function> reply;
  if (v8::Function::New(context, ReplyImpl, info.Holder(), 0,
                        v8::ConstructorBehavior::kThrow)
          .ToLocal(&reply)) {
    info.GetReturnValue().Set(reply);   // 产生一个不可 new 的函数，数据为其所属事件
  }
}

void AddReply(v8::Local<v8::Context> context, v8::Local<v8::Object> event) {
  std::ignore = event->SetLazyDataProperty(
      context, Str(JavascriptEnvironment::GetIsolate(), "reply"), ReplyGetter);
}
```

`reply` 用 `SetLazyDataProperty` 挂成自有数据属性，首次读取时才创建函数；`returnValue` 只在 `sync` 时添加（L605-606），`reply` 只在非 `internal` 时添加（L607-608），因此内部通道的事件对象没有 `reply`。`event.reply` 回复的是“发送该消息的那个 frame”，而不是任意窗口。

## 5. invoke 应答：错误字符串化、结果序列化与 Promise 等待（L224-380）

```cpp
// L224-259（节选）
void ReplyWithError(v8::Local<v8::Context> context,
                    v8::Local<v8::Object> event,
                    v8::Local<v8::Value> channel,
                    v8::Local<v8::Value> error) {
  v8::Isolate* isolate = JavascriptEnvironment::GetIsolate();
  std::string channel_name;
  gin::ConvertFromV8(isolate, channel, &channel_name);
  Console(context, "error",
          {gin::StringToV8(isolate, base::StrCat({"Error occurred in handler for '",
                                                  channel_name, "':"})),
           error});                                   // 主进程控制台先打印一行带通道名的错误
  // error.toString(), which unlike abstract ToString also works for a Symbol;
  // anything that still throws is reported as a plain "Error".
  v8::Local<v8::Value> message;
  {
    v8::TryCatch try_catch(isolate);
    v8::Local<v8::Value> string;
    if (error->IsObject() &&
        CallMethod(context, error.As<v8::Object>(), "toString", 0, nullptr)
            .ToLocal(&string) &&
        string->IsString()) {
      message = string;                               // 对象：调用 toString()，要求返回字符串
    } else if (!try_catch.HasCaught() && !error->IsObject() &&
               error->ToDetailString(context).ToLocal(&string)) {
      message = string;                               // 原始值 / Symbol：DetailString
    } else {
      message = Str(isolate, "Error");                // 其它情况统一折叠成 "Error"
    }
    if (try_catch.HasCaught() && !try_catch.HasTerminated())
      try_catch.Reset();                              // 清理异常状态，不把异常带出
  }
  v8::Local<v8::Object> reply = v8::Object::New(isolate);
  std::ignore = reply->Set(context, Str(isolate, "error"), message);   // 回复只带字符串 error
  SendReply(context, event, reply);
}
```

```cpp
// L261-299（节选）
// Replies {result}, or {error} if the result cannot be serialised (the
// "An object could not be cloned" case), as the JS try/catch did.
void ReplyWithResult(v8::Local<v8::Context> context,
                     v8::Local<v8::Object> event,
                     v8::Local<v8::Value> channel,
                     v8::Local<v8::Value> result) {
  v8::Isolate* isolate = JavascriptEnvironment::GetIsolate();
  v8::Local<v8::Object> reply = v8::Object::New(isolate);
  std::ignore = reply->Set(context, Str(isolate, "result"), result);   // 期望走 {result}
  v8::TryCatch try_catch(isolate);
  SendReply(context, event, reply);     // SendReply 内部会做结构化克隆，不可克隆时在这里抛异常
  if (try_catch.HasCaught() && !try_catch.HasTerminated()) {
    v8::Local<v8::Value> error = try_catch.Exception();
    try_catch.Reset();
    ReplyWithError(context, event, channel, error);   // 失败则改为回复 {error}
  }
}
```

`ReplyWithError` 把任何抛出值压成字符串后放进 `{error: string}`，所以渲染进程在 `invoke` 的 Promise rejection 里拿到的是普通 `Error`，`message` 前会被 JS 层加上 `Error invoking remote method '<channel>': ` 前缀（见 `机制与源码拆解.md` 的 invoke 小节）；原始错误对象、堆栈与自定义字段都丢失了，这是设计上的限制而非 bug。

```cpp
// L307-364（节选）
// Replies in a microtask, where `await`ing the result used to put it, so
// microtasks the handler queued still run first.
void QueueInvokeReply(v8::Local<v8::Context> context,
                      v8::Local<v8::Object> event,
                      v8::Local<v8::Value> channel,
                      v8::Local<v8::Value> value,
                      bool rejected) {
  v8::Isolate* isolate = JavascriptEnvironment::GetIsolate();
  auto pending = std::make_unique<PendingInvokeReply>();   // 跨微任务保持 JS 引用
  pending->event.Reset(isolate, event);
  pending->channel.Reset(isolate, channel);
  pending->value.Reset(isolate, value);
  pending->rejected = rejected;
  context->GetMicrotaskQueue()->EnqueueMicrotask(
      isolate, SendInvokeReplyMicrotask, pending.release());  // 排到微任务，而不是同步回复
}

void OnInvokeFulfilled(const v8::FunctionCallbackInfo<v8::Value>& info) {
  ... // data = [event, channel]；成功时 ReplyWithResult(event, channel, info[0])
}

void OnInvokeRejected(const v8::FunctionCallbackInfo<v8::Value>& info) {
  ... // data = [event, channel]；失败时 ReplyWithError(event, channel, info[0])
}

// promise.then(reply, replyWithError)
void ReplyWhenSettled(v8::Local<v8::Context> context,
                      v8::Local<v8::Promise> promise,
                      v8::Local<v8::Object> event,
                      v8::Local<v8::Value> channel) {
  ... // 创建两个 Function（数据为 [event, channel]），promise->Then(on_fulfilled, on_rejected)
}
```

```cpp
// L366-380
// Whether Promise.resolve(value) would return |value| itself: a Promise whose
// `constructor` is %Promise%. Instances of Promise subclasses are not; they
// are adopted through their own then() like any other thenable.
bool IsNativePromise(v8::Local<v8::Context> context,
                     v8::Local<v8::Value> value) {
  if (!value->IsPromise())
    return false;
  v8::Isolate* isolate = JavascriptEnvironment::GetIsolate();
  v8::Local<v8::Value> constructor;
  return value.As<v8::Object>()
             ->Get(context, Str(isolate, "constructor"))
             .ToLocal(&constructor) &&
         constructor->StrictEquals(
             GetRegistry().promise_constructor.Get(isolate));   // 严格等于记录下来的 %Promise%
}
```

`IsNativePromise` 的作用是避开 Promise 子类自定义 `then` 的可能副作用：原生 Promise 直接读 `State()/Result()`，不是原生 Promise 的对象（含子类、thenable）走 `Resolver::Resolve` 异步采纳。

## 6. 查找并执行 invoke 处理器（L382-469）

```cpp
// L382-398
// The first of |targets| whose _invokeHandlers map has |channel|.
v8::Local<v8::Value> FindInvokeHandler(v8::Local<v8::Context> context,
                                       v8::LocalVector<v8::Object>& targets,
                                       v8::Local<v8::Value> channel) {
  for (v8::Local<v8::Object> target : targets) {   // 顺序：发送帧的 frame.ipc → webContents.ipc → ipcMain
    v8::Local<v8::Value> handlers =
        GetProperty(context, target, "_invokeHandlers");   // 直接读属性；普通对象没有就跳过
    if (!handlers->IsMap())
      continue;
    v8::Local<v8::Value> handler;
    if (handlers.As<v8::Map>()->Get(context, channel).ToLocal(&handler) &&
        handler->IsFunction()) {
      return handler;                              // 第一个命中即返回，后面的目标不再查找
    }
  }
  return v8::Undefined(JavascriptEnvironment::GetIsolate());
}
```

```cpp
// L400-469（节选）
// Calls the handler and replies with {result} once its (possibly promised)
// value settles, or {error} if there is none or it throws/rejects.
void RunInvokeHandler(v8::Local<v8::Context> context,
                      v8::LocalVector<v8::Object>& targets,
                      v8::Local<v8::Object> event,
                      const std::string& channel,
                      v8::Local<v8::Value> args) {
  v8::Isolate* isolate = JavascriptEnvironment::GetIsolate();
  v8::Local<v8::Value> channel_value = gin::StringToV8(isolate, channel);
  v8::Local<v8::Value> handler =
      FindInvokeHandler(context, targets, channel_value);
  if (!handler->IsFunction()) {
    ReplyWithError(context, event, channel_value,
                   v8::Exception::Error(gin::StringToV8(
                       isolate, base::StrCat({"No handler registered for '",
                                              channel, "'"}))));   // 找不到处理器：Node 侧 "No handler registered"，随后经前缀包装
    return;
  }

  // handler(event, ...args)
  v8::LocalVector<v8::Value> argv(isolate);
  BuildArgv(context, nullptr, event, args, &argv);     // 注意：这里 channel 传 nullptr，处理器不收通道名
  v8::TryCatch try_catch(isolate);
  v8::Local<v8::Value> result;
  if (!handler.As<v8::Function>()
           ->Call(context, v8::Undefined(isolate), argv.size(), argv.data())
           .ToLocal(&result)) {
    if (try_catch.HasCaught() && !try_catch.HasTerminated()) {
      v8::Local<v8::Value> error = try_catch.Exception();
      try_catch.Reset();
      ReplyWithError(context, event, channel_value, error);   // 同步抛出：立即回复错误
    }
    return;
  }

  // await result, then reply. ...
  v8::Local<v8::Promise> promise;
  if (IsNativePromise(context, result)) {
    promise = result.As<v8::Promise>();
  } else if (try_catch.HasCaught()) {
    ...
    QueueInvokeReply(context, event, channel_value, error, /*rejected=*/true);
    return;
  } else if (result->IsObject()) {
    v8::Local<v8::Promise::Resolver> resolver;
    if (!v8::Promise::Resolver::New(context).ToLocal(&resolver) ||
        resolver->Resolve(context, result).IsNothing()) {
      return;
    }
    promise = resolver->GetPromise();                  // thenable 通过 Resolver 采纳
  } else {
    QueueInvokeReply(context, event, channel_value, result, /*rejected=*/false);  // 原始值：下个微任务回复
    return;
  }
  if (promise->State() == v8::Promise::kFulfilled) {
    QueueInvokeReply(context, event, channel_value, promise->Result(),
                     /*rejected=*/false);              // 已兑现的原生 Promise 不挂 then，直接排微任务
  } else {
    ReplyWhenSettled(context, promise, event, channel_value);   // pending / rejected：挂反应函数
  }
}
```

这里能确定的行为约束：
- 处理器中的 `this` 是 `undefined`（`Call` 的 receiver 显式传 `v8::Undefined`），在严格模式下 `this` 不会变成 `ipcMain`。
- 同一个通道在 `frame.ipc`、`webContents.ipc`、`ipcMain` 都注册了处理器时，只有最靠前的那个被执行，**不会**广播、也不会回退；其余处理器不会被调用，也不会报错。
- 返回值是 rejected 的原生 Promise 时，`ReplyWhenSettled` 挂的拒绝处理器会被视为“已处理”，因此主进程不会触发 `unhandledRejection`。
- 回复总是异步（微任务或 Promise 反应），所以处理器里同步抛错也不会在 `Invoke` 返回前回复。

## 7. Session 私有观察事件、派发作用域与目标收集（L471-566）

```cpp
// L473-495（节选）
// The private '-ipc-*' Session events the JS dispatcher used to be driven by
// are still emitted, after delivery, when something listens for them (IPC
// inspectors such as Devtron do). Decided from the emitter's listener table
// without calling into JS.
void NotifySessionObservers(v8::Local<v8::Context> context,
                            v8::Local<v8::Value> session,
                            const char* event_name,
                            std::initializer_list<v8::Local<v8::Value>> args) {
  ... // session 不是对象直接返回
  v8::Local<v8::Value> events = GetProperty(context, session_object, "_events");
  if (!events->IsObject() || !events.As<v8::Object>()
                                  ->HasOwnProperty(context, name)
                                  .FromMaybe(false)) {
    return;   // 没人监听该名称：不 emit，省掉一次 JS 调用（先查 _events 自身属性，不调用 JS）
  }
  argv.insert(argv.begin(), name);
  std::ignore = Emit(context, session_object, argv);   // 有监听才真正 emit
}
```

`-ipc-message`、`-ipc-message-sync`、`-ipc-invoke`、`-ipc-ports`、`-ipc-message-host` 都是 Session 对象上的私有事件名，仅当有监听器（例如 Devtron 这类调试工具）时才被发出。它们不是默认的审计日志，不会持久化，也不包含回复内容。

```cpp
// L499-522
// One node callback scope around a whole dispatch: pending microtasks and
// ticks run when it closes, once, as they did when a single JS listener did
// the fan-out.
class DispatchScope {
  STACK_ALLOCATED();
 public:
  DispatchScope(v8::Isolate* isolate, v8::Local<v8::Object> resource)
      : context_scope_(resource->GetCreationContextChecked(isolate)),
        callback_scope_(isolate, resource, node::async_context{0, 0}),
        microtasks_scope_(resource->GetCreationContextChecked(isolate),
                          v8::MicrotasksScope::kRunMicrotasks) {}

  static bool Possible(v8::Isolate* isolate, v8::Local<v8::Object> resource) {
    v8::Local<v8::Context> context;
    return resource->GetCreationContext(isolate).ToLocal(&context) &&
           node::Environment::GetCurrent(context) != nullptr;   // 包装对象必须仍关联 Node 环境
  }
  ...
};
```

一次派发只建一个 `CallbackScope` 与微任务作用域：所有监听器执行完、作用域析构时才统一执行排队的微任务和 `process.nextTick`。这意味着某个监听器排进微任务的工作，不会插到其它监听器之间执行。

```cpp
// L524-548
// The emitters a non-internal frame IPC is delivered to after the
// WebContents itself, in dispatch order: the sending frame's ipc (looked up
// by frame tree node so a frame that is mid-swap still receives it), the
// WebContents' ipc, then ipcMain.
void CollectFrameTargets(v8::Local<v8::Context> context,
                         v8::Local<v8::Object> sender,
                         int frame_tree_node_id,
                         v8::LocalVector<v8::Object>* out) {
  v8::Isolate* isolate = JavascriptEnvironment::GetIsolate();
  if (frame_tree_node_id) {
    if (auto* frame = api::WebFrameMain::FromFrameTreeNodeId(
            content::FrameTreeNodeId(frame_tree_node_id))) {
      v8::Local<v8::Object> wrapper;
      v8::Local<v8::Object> ipc;
      if (frame->GetWrapper(isolate).ToLocal(&wrapper) &&
          IpcOf(context, wrapper).ToLocal(&ipc)) {    // 读取 frame.ipc 属性（懒创建）
        out->push_back(ipc);
      }
    }
  }
  v8::Local<v8::Object> wc_ipc;
  if (IpcOf(context, sender).ToLocal(&wc_ipc))
    out->push_back(wc_ipc);                           // webContents.ipc
  out->push_back(GetRegistry().ipc_main.Get(isolate)); // ipcMain
}
```

`IpcOf`（L113-119）读取 `holder.ipc` 属性并要求其为对象。这里用帧树节点 ID 而不是 `RenderFrameHost*` 查找发送帧，所以即使帧正在换进程（swap）仍能找到对应 `WebFrameMain`。

## 8. 常规消息：`Message`（L577-658）

```cpp
// L577-658（节选）
void Message(v8::Isolate* isolate,
             api::WebContents* sender,
             api::IpcMainEvent* ipc_event,
             bool internal,
             const std::string& channel,
             v8::Local<v8::Value> args,
             bool sync) {
  TRACE_EVENT1("electron",
               sync ? "IpcDispatcher::MessageSync" : "IpcDispatcher::Message",
               "channel", channel);              // 仅在启用 tracing 时写入，不是日志
  v8::HandleScope handle_scope(isolate);
  v8::Local<v8::Object> event;
  if (!ipc_event->GetWrapper(isolate).ToLocal(&event))
    return;
  // |sender| may be destroyed by a listener below ...
  v8::Local<v8::Object> sender_wrapper;
  if (!sender->GetWrapper(isolate).ToLocal(&sender_wrapper) ||
      !DispatchScope::Possible(isolate, sender_wrapper)) {
    return;                                   // WebContents 或 Node 环境已不可用：静默丢弃
  }
  v8::Local<v8::Value> session = sender->Session(isolate);
  const int32_t sender_id = sender->ID();
  DispatchScope dispatch_scope(isolate, sender_wrapper);
  v8::Local<v8::Context> context = isolate->GetCurrentContext();
  Registry& registry = GetRegistry();

  if (sync)
    AddReturnValue(context, event);           // sendSync 才有 event.returnValue
  if (!internal)
    AddReply(context, event);                 // 内部通道没有 event.reply

  v8::LocalVector<v8::Value> argv(isolate);
  BuildArgv(context, &channel, event, args, &argv);
  const char* session_event = sync ? "-ipc-message-sync" : "-ipc-message";

  if (internal) {
    if (Emit(context, registry.ipc_main_internal.Get(isolate), argv).IsEmpty())
      return;
    NotifySessionObservers(context, session, session_event,
                           {event, argv[0], args});
    return;                                   // 内部通道：只发给 ipcMainInternal
  }

  bool handled = false;
  // webContents.emit('ipc-message[-sync]', event, channel, ...args)
  {
    v8::LocalVector<v8::Value> wc_argv(isolate);
    ...
    v8::Local<v8::Value> result;
    if (!Emit(context, sender_wrapper, wc_argv).ToLocal(&result))
      return;  // a listener threw; leave the exception to propagate
    handled = result->IsTrue();               // EventEmitter.emit 返回是否至少有一个监听器
  }
  // Looked up after the WebContents listeners ran, as before, so an ipc
  // emitter one of them creates (e.g. event.senderFrame.ipc) still receives
  // this message.
  v8::LocalVector<v8::Object> targets(isolate);
  CollectFrameTargets(context, sender_wrapper, ipc_event->frame_tree_node_id(),
                      &targets);
  for (v8::Local<v8::Object> target : targets) {
    v8::Local<v8::Value> result;
    if (!Emit(context, target, argv).ToLocal(&result))
      return;
    handled = handled || result->IsTrue();
  }

  if (sync && !handled) {
    v8::Local<v8::String> warning = gin::StringToV8(
        isolate, base::StrCat({"WebContents #", base::NumberToString(sender_id),
                               " called ipcRenderer.sendSync() with '", channel,
                               "' channel without listeners."}));
    Console(context, "warn", {warning});      // 同步消息无监听器：控制台警告（渲染端会一直等，除非另有机制解除）
  }
  NotifySessionObservers(context, session, session_event,
                         {event, argv[0], args});
}
```

可确定的行为：
- 非内部消息的投递顺序是：先 `webContents.emit('ipc-message' 或 'ipc-message-sync', event, channel, ...args)` → 再收集目标并依次 `emit` 到 `frame.ipc` → `webContents.ipc` → `ipcMain`。因此注册在 `webContents.on('ipc-message')` 的监听器先于 `ipcMain.on(channel)`；`frame.ipc` 的查找在 `webContents` 监听器之后，监听器里新建的 `ipc` 对象能收到本条消息。
- 任一监听器抛出异常时，`Emit` 返回空，函数立即 `return`，后续目标收不到消息，异常留给 Node 的 uncaughtException 路径。
- 无论有无监听器，非内部消息都会继续发给全部三个目标（`handled` 只用于同步消息警告），不存在“先到先得”停止传播。
- `event.sender` 存在但对 `frame.ipc` 的查找用的是 `frame_tree_node_id`，而不是 `senderFrame` 的当前 URL 或 origin。

## 9. invoke、postMessage 与宿主消息（L660-755）

```cpp
// L660-691（节选）
void Invoke(v8::Isolate* isolate,
            api::WebContents* sender,
            api::IpcMainEvent* ipc_event,
            bool internal,
            const std::string& channel,
            v8::Local<v8::Value> args) {
  TRACE_EVENT1("electron", "IpcDispatcher::Invoke", "channel", channel);
  ...
  v8::LocalVector<v8::Object> targets(isolate);
  if (internal) {
    targets.push_back(registry.ipc_main_internal.Get(isolate));   // 内部 invoke 只查内部对象
  } else {
    CollectFrameTargets(context, sender_wrapper,
                        ipc_event->frame_tree_node_id(), &targets);  // frame.ipc → webContents.ipc → ipcMain
  }
  RunInvokeHandler(context, targets, event, channel, args);
  NotifySessionObservers(context, session, "-ipc-invoke",
                         {event, gin::StringToV8(isolate, channel), args});
}
```

与 `Message` 不同，`Invoke` 既不给事件加 `returnValue`，也不加 `reply`；回复全靠 `RunInvokeHandler` 的 `{result}`/`{error}` 单次应答。

```cpp
// L693-728（节选）
void PostMessage(v8::Isolate* isolate, api::WebContents* sender,
                 api::IpcMainEvent* ipc_event, const std::string& channel,
                 v8::Local<v8::Value> message, v8::LocalVector<v8::Value> ports) {
  TRACE_EVENT1("electron", "IpcDispatcher::ReceivePostMessage", "channel", channel);
  ...
  v8::Local<v8::Value> ports_array =
      v8::Array::New(isolate, ports.data(), ports.size());
  ipc_event->SetPorts(isolate, ports_array);    // event.ports = MessagePort 数组
  v8::LocalVector<v8::Object> targets(isolate);
  CollectFrameTargets(context, sender_wrapper, ipc_event->frame_tree_node_id(), &targets);
  v8::LocalVector<v8::Value> argv(isolate, {gin::StringToV8(isolate, channel), event, message});
  for (v8::Local<v8::Object> target : targets) {
    if (Emit(context, target, argv).IsEmpty())
      return;                                   // 只投递给 frame.ipc / webContents.ipc / ipcMain，不触发 webContents 'ipc-message'
  }
  NotifySessionObservers(context, session, "-ipc-ports", {event, argv[0], message, ports_array});
}
```

`PostMessage` 的监听器签名是 `(event, message, ports)`（通道名只用于 `emit` 分派），且**不**调用 `webContents.emit('ipc-message')`，与 `ipcRenderer.send` 的投递面不同。

```cpp
// L730-755（节选）
void MessageHost(...) {
  TRACE_EVENT1("electron", "IpcDispatcher::MessageHost", "channel", channel);
  ...
  v8::Local<v8::Value> channel_value = gin::StringToV8(isolate, channel);
  v8::LocalVector<v8::Value> argv(
      isolate, {Str(isolate, "-ipc-message-host"), event, channel_value, args});
  if (Emit(context, sender_wrapper, argv).IsEmpty())
    return;                                   // 只发到 webContents 的私有事件 '-ipc-message-host'
  NotifySessionObservers(context, session, "-ipc-message-host", {event, channel_value, args});
}
```

`sendToHost`（渲染端发往 `<webview>` 宿主）在本版走 `webContents` 上的私有事件名 `-ipc-message-host`，不会进 `ipcMain`，也不是公开 API 事件名；依赖它做监控需注意下划线前缀与版本差异。

## 10. Service Worker 变体（L759-874）

```cpp
// L759-802（节选）
void ServiceWorkerMessage(v8::Isolate* isolate,
                          api::IpcMainServiceWorkerEvent* ipc_event,
                          bool internal, const std::string& channel,
                          v8::Local<v8::Value> args, bool sync) {
  TRACE_EVENT1("electron", sync ? "IpcDispatcher::MessageSync" : "IpcDispatcher::Message",
               "channel", channel);
  ...
  api::Session* session = ipc_event->session();
  if (!session)
    return;
  ...
  DispatchScope dispatch_scope(isolate, session_wrapper);   // 作用域挂在 Session 包装对象上
  ...
  if (sync)
    AddReturnValue(context, event);
  v8::LocalVector<v8::Object> targets(isolate);
  if (internal) {
    targets.push_back(registry.ipc_main_internal.Get(isolate));
  } else {
    CollectServiceWorkerTargets(context, session, ipc_event->version_id(), &targets);
  }
  v8::LocalVector<v8::Value> argv(isolate);
  BuildArgv(context, &channel, event, args, &argv);
  for (v8::Local<v8::Object> target : targets) {
    if (Emit(context, target, argv).IsEmpty())
      return;
  }
  NotifySessionObservers(context, session_wrapper,
                         sync ? "-ipc-message-sync" : "-ipc-message",
                         {event, argv[0], args});
}
```

```cpp
// L550-566
// The worker's ServiceWorkerMain.ipc, if the worker (still) exists.
void CollectServiceWorkerTargets(v8::Local<v8::Context> context,
                                 api::Session* session,
                                 int64_t version_id,
                                 v8::LocalVector<v8::Object>* out) {
  v8::Isolate* isolate = JavascriptEnvironment::GetIsolate();
  api::ServiceWorkerContext* workers = session->ServiceWorkerContext();
  if (!workers)
    return;
  v8::Local<v8::Value> worker =
      workers->GetWorkerFromVersionIDIfExists(isolate, version_id);  // 只按版本号找存活的 worker
  v8::Local<v8::Object> ipc;
  if (!worker.IsEmpty() && worker->IsObject() &&
      IpcOf(context, worker.As<v8::Object>()).ToLocal(&ipc)) {
    out->push_back(ipc);
  }
}
```

Service Worker 的 IPC 投递目标只有 `ServiceWorkerMain.ipc`（如果该 worker 仍存在），**没有** `ipcMain` 这一层，也不会进 `webContents`。`ServiceWorkerInvoke`（L804-836）、`ServiceWorkerPostMessage`（L838-874）与对应帧版本的逻辑一致，只是目标收集换成 `CollectServiceWorkerTargets`、事件包装对象换成 Session。

## 11. 这套实现带来的几处易误判点

- `ipcMain.on(channel, fn)` 与 `webContents.on('ipc-message', fn)` 的先后：前者注册在 `ipcMain`，而 `webContents` 层的 `emit` 在 `CollectFrameTargets` 之前，所以 `webContents` 的通用监听器先执行。
- `handle` 对同一通道的重复注册在 JS 层抛错；但通过 `frame.ipc.handle` 与 `ipcMain.handle` 各注册一次同名通道不会抛错，只是查找顺序决定谁被调用。
- 处理器返回值不可结构化克隆（如函数、Symbol）时，`ReplyWithResult` 捕获克隆异常并改回 `{error}`，渲染端看到的是 rejection。
- 主进程控制台中的 `Error occurred in handler for '<channel>':` 由 `ReplyWithError` 打印，通道名会出现在主进程 stdout/stderr；如果主进程被重定向到文件，这构成一条有限的运行时痕迹，但它不是结构化日志，渲染端可控的错误文本也会被打印。
- `NotifySessionObservers` 只在监听器存在时 `emit`，因此“挂一个 Devtron 风格的 Session 监听器”本身会改变主进程行为路径（多了 JS 调用），做检测或调试时需意识到这一点。
