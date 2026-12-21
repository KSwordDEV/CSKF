# `ipcRenderer` 绑定、方法解包与结构化克隆：逐段注释

对应原文：`上游原文/electron/shell/renderer/api/electron_api_ipc_renderer.cc`（原路径 `shell/renderer/api/electron_api_ipc_renderer.cc`）、`上游原文/electron/lib/renderer/api/ipc-renderer.ts`（原路径 `lib/renderer/api/ipc-renderer.ts`）与 `上游原文/electron/shell/common/api/api.mojom`（原路径 `shell/common/api/api.mojom`）。上游 `electron/electron`，标签 `v45.8.2`，提交 `829b69e8cb3579771a0412e5ba35f46aabc55de8`，MIT；C++ 文件头 `Copyright (c) 2013 GitHub, Inc.`。代码块保留原文，`//` 后中文为本库补写注释；行号指上游原文行号，节选中 `...` 表示省略的源码。

与主进程侧类似，本版的 `ipcRenderer` 也不再是 JS 类：`lib/renderer/api/ipc-renderer.ts` 只剩一行取值，真正的对象由 C++ 绑定 `electron_renderer_ipc` 构造，`send`/`sendSync`/`invoke` 等函数直接挂在原型上并与 Mojo 远程接口通信。缓存旧版 `lib/renderer/api/ipc-renderer.ts` 里 `class IpcRenderer extends EventEmitter` 的源码来对照参数处理，会与 `v45.8.2` 不符。

## 1. 入口：只剩一行取值（`ipc-renderer.ts` L1-3）

```ts
// lib/renderer/api/ipc-renderer.ts L1-3（全文）
const { ipcRenderer } = process._linkedBinding('electron_renderer_ipc');

export default ipcRenderer;
```

`_linkedBinding` 取的是链接进 Electron 二进制的内部绑定，不是 npm 模块。绑定同时导出 `ipcRenderer` 与 `ipcRendererInternal`（见第 8 节），此处只取公开的那个。

## 2. 传输基类 `IPCBase<T>`：序列化后交给 Mojo（L66-212）

```cpp
// electron_api_ipc_renderer.cc L66-90（节选）
template <typename T>
class IPCBase : public gin::Wrappable<T> {
 public:
  static gin::WrapperInfo kWrapperInfo;

  static T* Create(v8::Isolate* isolate) {
    return cppgc::MakeGarbageCollected<T>(
        isolate->GetCppHeap()->GetAllocationHandle(), isolate);   // 由 V8 cppgc 管理生命周期
  }

  void SendMessage(v8::Isolate* isolate,
                   gin_helper::ErrorThrower thrower,
                   bool internal,
                   const std::string& channel,
                   v8::Local<v8::Value> arguments) {
    if (!electron_ipc_remote_) {
      thrower.ThrowError(kIPCMethodCalledAfterContextReleasedError);  // 上下文释放后 Mojo 远程被打断：抛错
      return;
    }
    electron::SerializedValue message;
    if (!electron::SerializeV8Value(isolate, arguments, &message)) {
      return;   // 序列化失败：异常已由 SerializeV8Value 设置，这里直接返回
    }
    electron_ipc_remote_->Message(internal, channel, std::move(message));  // 走 Mojo AssociatedRemote 发往浏览器进程
  }
```

```cpp
// L92-116（节选）
  v8::Local<v8::Promise> Invoke(v8::Isolate* isolate,
                                gin_helper::ErrorThrower thrower,
                                bool internal,
                                const std::string& channel,
                                v8::Local<v8::Value> arguments) {
    ...
    electron::SerializedValue message;
    if (!electron::SerializeV8Value(isolate, arguments, &message)) {
      return {};
    }
    gin_helper::Promise<electron::SerializedValue> p(isolate);   // 渲染端 Promise，保存结果序列化值
    auto handle = p.GetHandle();

    electron_ipc_remote_->Invoke(
        internal, channel, std::move(message),
        base::BindOnce(
            [](gin_helper::Promise<electron::SerializedValue> p,
               electron::SerializedValue result) { p.Resolve(result); },  // 浏览器进程回复 {result}/{error} 后兑现
            std::move(p)));

    return handle;
  }
```

```cpp
// L118-157（节选）
  void PostMessage(v8::Isolate* isolate,
                   gin_helper::ErrorThrower thrower,
                   const std::string& channel,
                   v8::Local<v8::Value> message_value,
                   std::optional<v8::Local<v8::Value>> transfer) {
    ...
    blink::TransferableMessage transferable_message;
    if (!electron::SerializeV8Value(isolate, message_value,
                                    &transferable_message)) {
      // SerializeV8Value sets an exception.
      return;
    }

    std::vector<v8::Local<v8::Object>> transferables;
    if (transfer && !transfer.value()->IsUndefined()) {
      if (!gin::ConvertFromV8(isolate, *transfer, &transferables)) {
        thrower.ThrowTypeError("Invalid value for transfer");   // transfer 必须是数组，否则 TypeError
        return;
      }
    }

    std::vector<blink::MessagePortChannel> ports;
    for (auto& transferable : transferables) {
      std::optional<blink::MessagePortChannel> port =
          blink::WebMessagePortConverter::
              DisentangleAndExtractMessagePortChannel(isolate, transferable);
      if (!port.has_value()) {
        thrower.ThrowTypeError("Invalid value for transfer");   // 只接受 MessagePort；其它可转移对象同样报错
        return;
      }
      ports.emplace_back(port.value());
    }

    transferable_message.ports = std::move(ports);
    electron_ipc_remote_->ReceivePostMessage(channel,
                                             std::move(transferable_message));   // 与 invoke 不同：没有 internal 参数
  }
```

```cpp
// L159-192（节选）
  void SendToHost(v8::Isolate* isolate,
                  gin_helper::ErrorThrower thrower,
                  const std::string& channel,
                  v8::Local<v8::Value> arguments) {
    ...
    electron::SerializedValue message;
    if (!electron::SerializeV8Value(isolate, arguments, &message)) {
      return;
    }
    electron_ipc_remote_->MessageHost(channel, std::move(message));   // 发往 <webview> 宿主
  }

  v8::Local<v8::Value> SendSync(v8::Isolate* isolate,
                                gin_helper::ErrorThrower thrower,
                                bool internal,
                                const std::string& channel,
                                v8::Local<v8::Value> arguments) {
    ...
    electron::SerializedValue result;
    electron_ipc_remote_->MessageSync(internal, channel, std::move(message),
                                      &result);   // 同步 Mojo 调用：阻塞渲染线程直到主进程写完 returnValue
    return electron::DeserializeV8Value(isolate, result);   // 把返回的序列化值还原成 V8 值
  }
```

```cpp
// L194-211（节选）
  // gin::Wrappable:
  const gin::WrapperInfo* wrapper_info() const override {
    return &kWrapperInfo;
  }

  gin::ObjectTemplateBuilder GetObjectTemplateBuilder(
      v8::Isolate* isolate) override {
    return gin::Wrappable<T>::GetObjectTemplateBuilder(isolate)
        .SetMethod("send", &T::SendMessage)
        .SetMethod("sendSync", &T::SendSync)
        .SetMethod("sendToHost", &T::SendToHost)
        .SetMethod("invoke", &T::Invoke)
        .SetMethod("postMessage", &T::PostMessage);
  }

 protected:
  GC_PLUGIN_IGNORE("Renderer IPC remotes do not need GC tracing.")
  mojo::AssociatedRemote<electron::mojom::ElectronApiIPC> electron_ipc_remote_;   // 与 RenderFrame/Worker 关联的 Mojo 远程
};
```

`electron_ipc_remote_` 的类型 `electron::mojom::ElectronApiIPC` 定义在 `shell/common/api/api.mojom` L100-L128：`Message`、`Invoke`、`ReceivePostMessage`、`[Sync] MessageSync`、`MessageHost` 五个方法，`internal` 均为 `bool`，`arguments`/`result` 均为 `SerializedValue`。同一文件 L35-L40 定义 `SerializedValue { mojo_base.mojom.BigBuffer buffer; uint64 size; }`，注释明确它装的是 `electron::SerializeV8Value()` 的输出，`buffer` 可能大于实际写入的 `size` 字节；L47-L51 的接口注释解释了为什么用关联接口（associated interface）：消息与回复按帧与导航顺序排列。`ReceivePostMessage` 走的是 `blink.mojom.TransferableMessage`，因此端口转移由 Blink 的消息结构承载，而其它四个方法共用 `SerializedValue`。

注意 `SerializeV8Value` 失败时，`SendMessage`/`Invoke`/`SendSync` 等各自直接 `return`，但抛错的是 `SerializeV8Value` 内部（注释“SerializeV8Value sets an exception”）。也就是说，向 `ipcRenderer.send` 传入函数、Symbol、被代理的 `contextBridge` 对象等不可克隆值时，调用点同步抛出序列化错误，主进程不会收到该消息。

## 3. `IPCRenderFrame`：绑定帧、随上下文释放而断开（L214-263）

```cpp
// L214-259（节选）
class IPCRenderFrame final : public IPCBase<IPCRenderFrame>,
                             private content::RenderFrameObserver {
  CPPGC_USING_PRE_FINALIZER(IPCRenderFrame, Dispose);

 public:
  explicit IPCRenderFrame(v8::Isolate* isolate)
      : content::RenderFrameObserver(GetCurrentRenderFrame()) {
    v8::Local<v8::Context> context = isolate->GetCurrentContext();
    blink::ExecutionContext* execution_context =
        blink::ExecutionContext::From(context);

    if (execution_context->IsWindow()) {       // 只允许窗口上下文（主帧/iframe 的 preload 世界）
      RenderFrame* render_frame = GetCurrentRenderFrame();
      DCHECK(render_frame);
      render_frame->GetRemoteAssociatedInterfaces()->GetInterface(
          &electron_ipc_remote_);              // 取得当前 RenderFrame 的 ElectronApiIPC 远程
    } else {
      NOTREACHED();
    }

    weak_context_ =
        v8::Global<v8::Context>(isolate, isolate->GetCurrentContext());
    weak_context_.SetWeak();                   // 弱引用当前 V8 上下文
  }

  void OnDestruct() override { electron_ipc_remote_.reset(); }   // 析构时断开 Mojo 远程

  // Deregister from the RenderFrame's observer list before cppgc reclaims this
  // object.
  void Dispose() { content::RenderFrameObserver::Dispose(); }

  void WillReleaseScriptContext(v8::Local<v8::Context> context,
                                int32_t world_id) override {
    if (weak_context_.IsEmpty() ||
        weak_context_.Get(v8::Isolate::GetCurrent()) == context) {
      OnDestruct();   // 被绑定上下文释放时立即重置远程
    }
  }
  ...
};
```

```cpp
// L261-263
template <>
gin::WrapperInfo IPCBase<IPCRenderFrame>::kWrapperInfo =
    electron::MakeWrapperInfo(electron::kElectronIPCRenderFrame);
```

`GetInterface` 取得的是当前 `RenderFrame` 的 associated 接口：`ipcRenderer` 不能把消息“发给另一个窗口”，它的目标由自身所在的 `RenderFrame` 内嵌的 Mojo 通道决定；要指定目标只能靠 `webContents.send` 一类的主进程 API，或 `event.reply`。

## 4. `IPCServiceWorker`：同一基类用于 worker 线程（L265-309）

```cpp
// L265-297（节选）
class IPCServiceWorker final : public IPCBase<IPCServiceWorker>,
                               public content::WorkerThread::Observer {
  CPPGC_USING_PRE_FINALIZER(IPCServiceWorker, Dispose);

 public:
  explicit IPCServiceWorker(v8::Isolate* isolate) {
    DCHECK(IsWorkerThread());
    content::WorkerThread::AddObserver(this);   // 监听 worker 线程停止
    observing_worker_thread_ = true;

    electron::ServiceWorkerData* service_worker_data =
        electron::preload_realm::GetServiceWorkerData(
            isolate->GetCurrentContext());
    DCHECK(service_worker_data);
    service_worker_data->proxy()->GetRemoteAssociatedInterface(
        electron_ipc_remote_.BindNewEndpointAndPassReceiver());   // worker 的 Mojo 端点
  }

  void Dispose() { ... }                        // 摘除线程观察者，避免线程关闭时通知已回收对象

  void WillStopCurrentWorkerThread() override {
    observing_worker_thread_ = false;
    electron_ipc_remote_.reset();
  }
  ...
};
```

公共 API 只暴露 `send`/`sendSync`/`invoke`，Service Worker 里没有 `sendToHost`/`postMessage`（第 7 节 `CreateEmitter` 的 `internal` 与调用点共同决定）。

## 5. 方法解包：`Unpack` 与 `Rest`（L311-354）

```cpp
// L311-343（节选）
// The `ipcRenderer` / `ipcRendererInternal` objects: native EventEmitters whose
// send/invoke/... methods talk to an IPC transport (`T`) directly. Each method
// carries the transport's wrapper and the `internal` flag in its data object,
// so the functions work unbound (`const { send } = ipcRenderer`) as the
// JavaScript implementation's closures did.
enum MethodData { kTransport, kInternal, kMethodDataCount };

template <typename T>
struct EmitterMethods {
  static bool Unpack(const v8::FunctionCallbackInfo<v8::Value>& info,
                     const char* method,
                     T** transport,
                     bool* internal,
                     std::string* channel) {
    v8::Isolate* isolate = info.GetIsolate();
    v8::Local<v8::Object> data = info.Data().As<v8::Object>();
    *internal = data->GetInternalField(kInternal).As<v8::Value>()->IsTrue();  // 从函数的数据对象读 internal 标志
    if (!gin::ConvertFromV8(isolate,
                            data->GetInternalField(kTransport).As<v8::Value>(),
                            transport) ||
        !*transport) {
      gin_helper::ErrorThrower(isolate).ThrowError(
          kIPCMethodCalledAfterContextReleasedError);   // 传输对象已释放：与 IPCBase 相同的错误文案
      return false;
    }
    if (info.Length() < 1 || !gin::ConvertFromV8(isolate, info[0], channel)) {
      gin_helper::ErrorThrower(isolate).ThrowTypeError(
          base::StrCat({"Error processing argument at index 0 of ", method,
                        ", conversion failure: channel must be a string"}));  // 通道不是字符串：TypeError，带方法名
      return false;
    }
    return true;
  }

  // info[start..] as an array, for the transport's `args` parameter.
  static v8::Local<v8::Value> Rest(
      const v8::FunctionCallbackInfo<v8::Value>& info,
      int start) {
    v8::Isolate* isolate = info.GetIsolate();
    v8::LocalVector<v8::Value> rest(isolate);
    for (int i = start; i < info.Length(); ++i)
      rest.push_back(info[i]);
    return v8::Array::New(isolate, rest.data(), rest.size());   // 剩余实参打包成真实 V8 数组
  }
};
```

两个细节：方法把传输对象与 `internal` 存进函数自身的 `data`（内部字段），不依赖 `this`，所以 `const { send } = ipcRenderer; send(...)` 解构后仍可用；得到的 `args` 始终是数组，即使调用时一个多余参数都没传（`Rest(info, 1)` 返回空数组，`BuildArgv` 展开为零个参数）。

## 6. 各方法的薄封装（L356-429）

```cpp
// L356-365
  static void Send(const v8::FunctionCallbackInfo<v8::Value>& info) {
    T* transport;
    bool internal;
    std::string channel;
    if (!Unpack(info, "send", &transport, &internal, &channel))
      return;
    v8::Isolate* isolate = info.GetIsolate();
    transport->SendMessage(isolate, gin_helper::ErrorThrower(isolate), internal,
                           channel, Rest(info, 1));   // 从第 2 个实参起全部作为 args 数组
  }
```

```cpp
// L367-379
  static void SendSync(const v8::FunctionCallbackInfo<v8::Value>& info) {
    ...
    v8::Local<v8::Value> result =
        transport->SendSync(isolate, gin_helper::ErrorThrower(isolate),
                            internal, channel, Rest(info, 1));
    if (!result.IsEmpty())
      info.GetReturnValue().Set(result);   // 反序列化结果作为返回值；空则保持 undefined（异常已抛）
  }
```

```cpp
// L381-404（节选）
  static void SendToHost(...) {
    ...
    transport->SendToHost(isolate, gin_helper::ErrorThrower(isolate), channel,
                          Rest(info, 1));
  }

  static void PostMessage(...) {
    ...
    std::optional<v8::Local<v8::Value>> transfer;
    if (info.Length() > 2)
      transfer = info[2];                  // 第三个实参才是 transfer 列表
    transport->PostMessage(isolate, gin_helper::ErrorThrower(isolate), channel,
                           info[1], transfer);   // 注意：第二个实参直接作为 message，不经 Rest 包装
  }
```

`postMessage(channel, message, transfer)` 与其它方法不同：它不把后续参数打包为数组，而是把 `info[1]` 原样作为单条消息，`info.length > 2` 才读 `transfer`。所以 `postMessage('ch', a, b, c)` 只发送 `a`，`b` 被当作 transfer 列表（若不是 MessagePort 数组则抛 `Invalid value for transfer`），`c` 被忽略。

```cpp
// L406-429
  // invoke() resolves with the handler's return value or rejects with the
  // error the browser reported for `channel`.
  static void Invoke(const v8::FunctionCallbackInfo<v8::Value>& info) {
    T* transport;
    bool internal;
    std::string channel;
    if (!Unpack(info, "invoke", &transport, &internal, &channel))
      return;
    v8::Isolate* isolate = info.GetIsolate();
    v8::Local<v8::Context> context = isolate->GetCurrentContext();
    v8::Local<v8::Promise> reply =
        transport->Invoke(isolate, gin_helper::ErrorThrower(isolate), internal,
                          channel, Rest(info, 1));   // 浏览器进程的回复是 {result} 或 {error} 对象
    if (reply.IsEmpty())
      return;
    v8::Local<v8::Function> unwrap;
    v8::Local<v8::Promise> result;
    if (v8::Function::New(context, UnwrapInvokeResult, info[0], 1,
                          v8::ConstructorBehavior::kThrow)
            .ToLocal(&unwrap) &&
        reply->Then(context, unwrap).ToLocal(&result)) {   // 链上一个 then：解包或抛出
      info.GetReturnValue().Set(result);   // 返回的是派生 Promise，调用方拿到的是解包后的值
    }
  }
```

```cpp
// L431-458
  static void UnwrapInvokeResult(
      const v8::FunctionCallbackInfo<v8::Value>& info) {
    v8::Isolate* isolate = info.GetIsolate();
    v8::Local<v8::Context> context = isolate->GetCurrentContext();
    v8::Local<v8::Value> error, result;
    if (info.Length() < 1 || !info[0]->IsObject() ||
        !info[0].As<v8::Object>()->Get(context, Str(isolate, "error")).ToLocal(&error) ||
        !info[0].As<v8::Object>()->Get(context, Str(isolate, "result")).ToLocal(&result)) {
      return;   // 回复不是预期对象：这个 then 回调什么都不返回，外层 Promise 兑现为 undefined
    }
    if (error->BooleanValue(isolate)) {
      v8::Local<v8::String> error_string;
      if (!error->ToString(context).ToLocal(&error_string))
        return;
      isolate->ThrowException(v8::Exception::Error(gin::StringToV8(
          isolate, base::StrCat({"Error invoking remote method '",
                                 gin::V8ToString(isolate, info.Data()), "': ",
                                 gin::V8ToString(isolate, error_string)}))));   // 前缀由渲染端拼上
      return;
    }
    info.GetReturnValue().Set(result);   // 没有 error 就把 result 字段作为兑现值
  }
```

（为便于阅读，上一段把原文中较长的 `info[0].As<v8::Object>()->Get(...)` 链式调用按同义排版，实际行内容以 `上游原文` 为准。）

三个可观察后果：
- `invoke` 在渲染端**一定**返回新的 Promise（`reply->Then(...)` 的结果），即使 `reply` 本身已是已兑现 Promise；少一次同步抛出，但多一层微任务。
- 错误在渲染端被重建为 `new Error("Error invoking remote method '<channel>': " + 字符串)`，原始 `name`、`code`、`stack` 均不保留；通道名来自 `UnwrapInvokeResult` 的 `data`（即 `info[0]`，首个实参 channel，经 V8 字符串化）。
- 若主进程 handler 返回 `undefined`，浏览器侧回复 `{result: undefined}`，`error` 属性为 `undefined`（`BooleanValue` 为 false），兑现值也是 `undefined`。

## 7. 发射器构造：原型链与不可枚举方法（L461-519）

```cpp
// L461-499（节选）
template <typename T>
v8::Local<v8::Object> CreateEmitter(v8::Local<v8::Context> context,
                                    v8::Local<v8::Value> transport,
                                    bool internal) {
  v8::Isolate* isolate = v8::Isolate::GetCurrent();
  v8::Local<v8::ObjectTemplate> data_template =
      v8::ObjectTemplate::New(isolate);
  data_template->SetInternalFieldCount(kMethodDataCount);
  v8::Local<v8::Object> data =
      data_template->NewInstance(context).ToLocalChecked();
  data->SetInternalField(kTransport, transport);   // 数据槽 0：传输对象
  data->SetInternalField(kInternal, v8::Boolean::New(isolate, internal));   // 数据槽 1：是否内部发射器

  // emitter -> { send, invoke, ... } -> EventEmitter.prototype, mirroring the
  // old `class IpcRenderer extends EventEmitter` so the methods stay off the
  // instance (contextBridge copies own properties only).
  v8::Local<v8::Object> emitter = gin_helper::NewNodeEventEmitter(context);
  v8::Local<v8::Object> proto = v8::Object::New(isolate);
  proto->SetPrototype(context, emitter->GetPrototype()).Check();
  emitter->SetPrototype(context, proto).Check();   // 插入一层原型放方法，实例自身保持干净
  auto method = [&](const char* name, v8::FunctionCallback callback,
                    int length) {
    v8::Local<v8::String> key = gin::StringToSymbol(isolate, name);
    v8::Local<v8::Function> fn =
        v8::Function::New(context, callback, data, length,
                          v8::ConstructorBehavior::kThrow)
            .ToLocalChecked();
    fn->SetName(key);
    proto->DefineOwnProperty(context, key, fn, v8::DontEnum).Check();  // 方法定义在原型上且不可枚举
  };
  method("send", EmitterMethods<T>::Send, 1);
  method("sendSync", EmitterMethods<T>::SendSync, 1);
  method("invoke", EmitterMethods<T>::Invoke, 1);
  if (!internal) {
    method("sendToHost", EmitterMethods<T>::SendToHost, 1);
    method("postMessage", EmitterMethods<T>::PostMessage, 3);
  }
  return emitter;
}
```

```cpp
// L501-519
template <typename T>
void CreateEmitters(v8::Local<v8::Context> context,
                    v8::Local<v8::Object> exports) {
  v8::Isolate* isolate = v8::Isolate::GetCurrent();
  v8::Local<v8::Value> transport;
  if (!gin::ConvertToV8(isolate, T::Create(isolate)).ToLocal(&transport))
    return;
  v8::Local<v8::Object> ipc_renderer =
      CreateEmitter<T>(context, transport, /*internal=*/false);   // 公开发射器
  v8::Local<v8::Object> ipc_renderer_internal =
      CreateEmitter<T>(context, transport, /*internal=*/true);    // 内部发射器：同一 transport，仅三个方法
  gin_helper::Dictionary dict{isolate, exports};
  dict.Set("ipcRenderer", ipc_renderer);
  dict.Set("ipcRendererInternal", ipc_renderer_internal);

  // ipc_native::EmitIPCEvent() delivers incoming messages to these.
  gin_helper::Dictionary(isolate, context->Global())
      .SetHidden("ipcNative", exports);   // 隐藏全局 ipcNative，供 C++ 接收事件时投递到这两个 emitter
}
```

```cpp
// L521-529
void Initialize(v8::Local<v8::Object> exports,
                v8::Local<v8::Value> unused,
                v8::Local<v8::Context> context, void* priv) {
  if (IsWorkerThread())
    CreateEmitters<IPCServiceWorker>(context, exports);   // worker 线程：ServiceWorker 传输
  else
    CreateEmitters<IPCRenderFrame>(context, exports);     // 窗口线程：RenderFrame 传输
}
```

“方法在原型上”这一点直接影响 `contextBridge.exposeInMainWorld('ipc', ipcRenderer)` 的结果：`contextBridge` 只枚举对象自身属性（见 `01-contextBridge暴露与参数代理注释.md`），`send`/`invoke` 等都在原型上、`DontEnum`，因此暴露出去的对象只剩 EventEmitter 自身属性，表现为空壳对象；这正是官方教程要求只暴露包装函数而非 `ipcRenderer` 整对象的实现层原因。

## 8. 与结构化克隆相关的边界

- `send`/`sendSync`/`invoke`/`sendToHost` 都把 `Rest(info, 1)` 得到的数组整体交给 `SerializeV8Value`。因此 `ipcRenderer.send('ch', 1, 2)` 在主进程侧表现为 `args` 数组 `[1, 2]`，由 `BuildArgv`（主进程派发）展开为 `(event, 1, 2)`。
- 结构化克隆不保留函数、Symbol、`Error` 的堆栈、DOM 节点、代理对象，也不保留原型链；`Date`/`RegExp`/`Map`/`Set`/`ArrayBuffer`/TypedArray 保留内建类型。`MessagePort` 只能通过 `postMessage` 的 `transfer` 列表转移，且转移后渲染端原端口失效。
- 克隆失败发生在发送端且是同步异常，渲染端可以用 try/catch 捕获；主进程 `ReplyWithResult` 的克隆失败则发生在回复时，渲染端只看到 rejection。
- `sendSync` 是同步阻塞调用，且主进程无监听器时由 `Message` 打印警告；在 UI 线程或处理用户输入期间调用会卡住页面与主进程的交互，检测上容易表现为渲染线程长等待而非日志事件。
- `postMessage` 的 `transfer` 参数在 C++ 侧被强制校验为 MessagePort，传 `ArrayBuffer` 等其它可转移对象会得到 `TypeError: Invalid value for transfer`，这是 `v45.8.2` 的实现边界，不应推及所有 Electron 版本。
