# `event.senderFrame`、帧索引与 `origin`：逐段注释

对应原文：
- `上游原文/electron/shell/browser/api/electron_api_ipc_event.cc`（原路径 `shell/browser/api/electron_api_ipc_event.cc`）
- `上游原文/electron/shell/browser/api/electron_api_web_frame_main.cc`（原路径 `shell/browser/api/electron_api_web_frame_main.cc`）
- `上游原文/electron/docs/tutorial/security.md`（原路径 `docs/tutorial/security.md`）
- `上游原文/electron/docs/api/web-frame-main.md`（原路径 `docs/api/web-frame-main.md`）

上游 `electron/electron`，标签 `v45.8.2`，提交 `829b69e8cb3579771a0412e5ba35f46aabc55de8`，MIT；事件与帧文件头署名 `Copyright (c) 2026 Anthropic, PBC.`，文档随仓库同许可。代码块保留原文，`//` 后中文为本库补写注释；行号指上游原文行号，节选中 `...` 表示省略的源码。

`同步/异步 IPC 事件上的 `senderFrame` 是官方安全指南要求校验的字段（`security.md` 第 17 条）。本版把事件对象也做成了 C++ 原生属性模板，`senderFrame` 是**每次读取时重新解析**的访问器，而不是创建事件时拍下的快照；理解这一点对判断“校验通过后帧是否已导航”至关重要。

## 1. `IpcMainEvent::Create`：创建时记录什么（`electron_api_ipc_event.cc` L88-105）

```cpp
// electron_api_ipc_event.cc L88-105
// static
IpcMainEvent* IpcMainEvent::Create(v8::Isolate* isolate,
                                   v8::Local<v8::Object> sender,
                                   content::RenderFrameHost* frame,
                                   ReplyCallback callback) {
  EnsureTemplate<IpcMainEvent>(isolate);                 // 惰性构建原型模板，属性访问器才有定义
  IpcMainEvent* event = New(isolate);                    // cppgc 分配
  event->sender_.Reset(isolate, sender);                 // 持有 WebContents 包装对象的全局句柄
  if (frame) {
    event->has_frame_ = true;
    event->frame_id_ = frame->GetGlobalId();             // GlobalRenderFrameHostId：跨进程/重导航稳定标识
    event->frame_tree_node_id_ = frame->GetFrameTreeNodeId().value();
  }
  if (callback) {
    event->reply_channel_ = gin_helper::internal::ReplyChannel::Create(
        isolate, std::move(callback));                     // 仅在需要回复通道时创建
  }
  return event;
}
```

创建时只保存 `sender`（WebContents 包装）、帧的全局 ID 与帧树节点 ID，以及可选的回复通道；**没有保存 `RenderFrameHost*` 指针**，所以后续读取 `senderFrame` 必须按 `frame_id_` 重新查。

## 2. 属性定义顺序与基础字段（L132-205）

```cpp
// L132-151（节选）
void IpcMainEvent::FillInstanceTemplate(v8::Isolate* isolate,
                                        v8::Local<v8::ObjectTemplate> templ) {
  // Defined in reverse: template properties enumerate last-defined first.
  Define(
      isolate, templ, "_replyChannel",
      [](v8::Local<v8::Name>, const v8::PropertyCallbackInfo<v8::Value>& info) {
        if (IpcMainEvent* self = HolderOf<IpcMainEvent>(info)) {
          info.GetReturnValue().Set(
              ReplyChannelWrapper(info.GetIsolate(), self->reply_channel()));
        }
      },
      v8::DontEnum);                                   // 内部回复通道，不可枚举
  Define(
      isolate, templ, "ports",
      [](v8::Local<v8::Name>, const v8::PropertyCallbackInfo<v8::Value>& info) {
        if (IpcMainEvent* self = HolderOf<IpcMainEvent>(info);
            self && !self->ports_.IsEmpty()) {
          info.GetReturnValue().Set(self->ports_.Get(info.GetIsolate()));   // 无 ports 时返回 undefined
        }
      });
```

```cpp
// L152-173（节选）
  Define(
      isolate, templ, "frameTreeNodeId",
      [](...) {
        IpcMainEvent* self = HolderOf<IpcMainEvent>(info);
        if (self && self->has_frame_)
          info.GetReturnValue().Set(self->frame_tree_node_id_);   // 帧树节点 ID，跨导航稳定
      });
  Define(
      isolate, templ, "processId",
      [](...) {
        IpcMainEvent* self = HolderOf<IpcMainEvent>(info);
        if (self && self->has_frame_) {
          info.GetReturnValue().Set(self->frame_id_.child_id.GetUnsafeValue());  // Chromium 内部 RenderProcessHost ID
        }
      });
  Define(
      isolate, templ, "frameId",
      [](...) {
        IpcMainEvent* self = HolderOf<IpcMainEvent>(info);
        if (self && self->has_frame_)
          info.GetReturnValue().Set(self->frame_id_.frame_routing_id);   // 当前渲染进程内的路由 ID
      });
```

这三者是**创建事件时**的值：`frameTreeNodeId` 在帧生命期内不变；`processId` 是 Chromium 的渲染进程 ID（不是 OS PID，后者要读 `senderFrame.osProcessId`）；`frameId` 是 routing ID，跨进程导航后旧值不再指向新帧。三个属性在 `has_frame_` 为 false 时（例如无帧的内部消息）返回 `undefined`。

## 3. `senderFrame`：每次读取都重新解析（L174-191）

```cpp
// L174-191
  Define(
      isolate, templ, "senderFrame",
      [](v8::Local<v8::Name>, const v8::PropertyCallbackInfo<v8::Value>& info) {
        IpcMainEvent* self = HolderOf<IpcMainEvent>(info);
        if (!self || !self->has_frame_)
          return;
        // Resolved on each read: the frame may since have gone away.
        content::RenderFrameHost* frame =
            content::RenderFrameHost::FromID(self->frame_id_);   // 按创建时的 GlobalRenderFrameHostId 查当前存活的 RFH
        if (!frame) {
          electron::util::EmitWarning(
              info.GetIsolate(),
              "Frame property was accessed after it navigated or was "
              "destroyed. Avoid asynchronous tasks prior to indexing.",
              "electron");                                   // 帧已销毁/已导航换帧：发出进程警告
        }
        info.GetReturnValue().Set(gin::ConvertToV8(info.GetIsolate(), frame));  // 查到则包装为 WebFrameMain，查不到为 null
      });
```

```cpp
// L192-205（节选）
  Define(
      isolate, templ, "sender",
      [](...) {
        if (IpcMainEvent* self = HolderOf<IpcMainEvent>(info);
            self && !self->sender_.IsEmpty()) {
          info.GetReturnValue().Set(self->sender_.Get(info.GetIsolate()));   // 发送方 WebContents
        }
      });
  Define(
      isolate, templ, "type",
      [](...) {
        info.GetReturnValue().Set(Symbol(info.GetIsolate(), "frame"));   // 固定字符串 "frame"
      });
```

行为要点：
- `senderFrame` 在 `has_frame_` 为 false 时直接返回 `undefined`；查到 RFH 时经 `gin::ConvertToV8` 转成 `WebFrameMain`（可在 JS 里访问 `origin`/`url`/`processId`/`osProcessId`/`frames` 等）；查不到时返回 `null` 并打印警告（每条事件只警告一次？不，是每次读取都警告——访问器没有缓存）。
- 读取发生在**什么时候**，决定它代表哪个帧：在 `ipcMain.handle` 里同步读取，通常仍是发送时的帧；若先 `await` 再做其他异步工作（如等 IO、等窗口创建）再读取，帧可能已销毁或跨站导航，返回 `null` 或新的 RFH——后者更危险，因为 `FromID` 用的是旧 RFH 的 ID，如果旧 RFH 只是被换下而进入 unload 状态，仍可能查到旧 RFH；一旦旧 RFH 销毁则为 `null`。
- 官方指南也提示 frame 可能为 `null`（“and the frame may be null if it has gone away”），校验函数必须判空。

## 4. Service Worker 事件（L239-352）

```cpp
// L239-255
IpcMainServiceWorkerEvent* IpcMainServiceWorkerEvent::Create(
    v8::Isolate* isolate, Session* session, int64_t version_id,
    int process_id, ReplyCallback callback) {
  EnsureTemplate<IpcMainServiceWorkerEvent>(isolate);
  IpcMainServiceWorkerEvent* event = New(isolate);
  event->session_ = session;          // 事件持有 Session（原始指针，Trace 中追踪）
  event->version_id_ = version_id;    // Service Worker 版本号
  event->process_id_ = process_id;    // 渲染进程 ID
  if (callback) {
    event->reply_channel_ = gin_helper::internal::ReplyChannel::Create(
        isolate, std::move(callback));
  }
  return event;
}
```

```cpp
// L286-352（节选）
void IpcMainServiceWorkerEvent::FillInstanceTemplate(...) {
  ...
  Define(isolate, templ, "_replyChannel", ... , v8::DontEnum);
  Define(isolate, templ, "serviceWorker",
      [](...) {
        Self* self = HolderOf<Self>(info);
        if (!self || !self->session_)
          return;
        if (ServiceWorkerContext* workers = self->session_->ServiceWorkerContext()) {
          v8::Local<v8::Value> worker = workers->GetWorkerFromVersionID(
              info.GetIsolate(), self->version_id_);   // 读取时才查 worker；可能已被销毁返回空
          if (!worker.IsEmpty())
            info.GetReturnValue().Set(worker);
        }
      },
      v8::DontEnum);                                   // serviceWorker 也是不可枚举属性
  Define(isolate, templ, "ports", ...);
  Define(isolate, templ, "session", ...);              // Session 包装对象
  Define(isolate, templ, "processId", ...);            // 创建时的 process_id_
  Define(isolate, templ, "versionId", ...);            // 创建时的 version_id_
  Define(isolate, templ, "type", [](...) {
    info.GetReturnValue().Set(Symbol(info.GetIsolate(), "service-worker"));
  });
}
```

Service Worker 事件没有 `senderFrame`/`sender`/`frameId`：它的发送方是 worker，只能通过 `event.serviceWorker`（不可枚举、读取时按版本号重新查）确认来源；该属性可能在 worker 销毁后变为 `undefined`。`ReplyChannelOf`（L369-378）同时支持两种事件类型，供主进程派发的 `event.reply`/`returnValue` 取回复通道。

## 5. `WebFrameMain` 的查找索引：两份弱引用表（`electron_api_web_frame_main.cc` L75-160）

```cpp
// electron_api_web_frame_main.cc L75-94
// RenderFrameHost (RFH) exists as a child of a FrameTreeNode. When a
// cross-origin navigation occurs, the FrameTreeNode swaps RFHs. ...
[[nodiscard]] bool IsDetachedFrameHost(const content::RenderFrameHost* rfh) {
  if (!rfh)
    return true;
  ...
  const auto* rfh_impl = static_cast<const content::RenderFrameHostImpl*>(rfh);
  return GetLifecycleState(rfh) == LifecycleState::kRunningUnloadHandlers ||
         rfh_impl->frame_tree_node()->current_frame_host() != rfh_impl;   // 正在跑 unload，或已不是节点当前的 RFH
}
```

```cpp
// L122-160（节选）
// These maps are non-owning lookup indices. cppgc objects cannot be stored as
// raw pointers outside the heap, and strong Persistents would retain frames
// after their lifecycle ends, so use weak handles that clear on collection.
// FrameTreeNodeId -> WebFrameMain*
using FrameTreeNodeIdMap =
    absl::flat_hash_map<content::FrameTreeNodeId,
                        cppgc::WeakPersistent<WebFrameMain>>;

// Token -> WebFrameMain*
// Maps exact RFH to a WebFrameMain instance.
using FrameTokenMap = std::map<content::GlobalRenderFrameHostToken,
                               cppgc::WeakPersistent<WebFrameMain>>;
...
WebFrameMain* WebFrameMain::FromFrameTreeNodeId(
    content::FrameTreeNodeId frame_tree_node_id) {
  return base::FindPtrOrNull(GetFrameTreeNodeIdMap(), frame_tree_node_id);   // IPC 派发按此查找发送帧
}

WebFrameMain* WebFrameMain::FromFrameToken(
    content::GlobalRenderFrameHostToken frame_token) {
  return base::FindPtrOrNull(GetFrameTokenMap(), frame_token);   // 精确到一次 RFH 生命周期
}
```

这里解释了主进程派发器为何能按 `frame_tree_node_id` 找到“发送该消息的帧”：索引按帧树节点 ID 建立，跨 `RenderFrameHost` 交换保持不变；`WeakPersistent` 意味着没有其它强引用时条目会被清理，查不到就跳过（`CollectFrameTargets` 中判断）。

## 6. 构造、更新与销毁（L178-266）

```cpp
// L178-203（节选）
WebFrameMain::WebFrameMain(content::RenderFrameHost* rfh)
    : frame_tree_node_id_(rfh->GetFrameTreeNodeId()),
      frame_token_(rfh->GetGlobalFrameToken()),
      render_frame_detached_(IsDetachedFrameHost(rfh)) {
  // Detached RFH should not insert itself in FTN lookup since it has been
  // swapped already.
  if (!render_frame_detached_) {
    auto& map = GetFrameTreeNodeIdMap();
    auto [it, inserted] = map.try_emplace(frame_tree_node_id_, this);
    if (!inserted) {
      WebFrameMain* stale = it->second.Get();
      it->second = this;                       // 同一节点已有实例：替换为新实例
      // A live entry here was never told its frame went away; dispose it
      // rather than leave two live instances for one node.
      if (stale)
        stale->MarkRenderFrameDisposed();      // 旧实例标记为已释放，避免双活
    }
  }

  const auto [_, inserted] = GetFrameTokenMap().emplace(frame_token_, this);
  DCHECK(inserted);                            // 同一 RFH 只应有一个 WebFrameMain

  // WebFrameMain should only be created for active or unloading frames.
  DCHECK(GetLifecycleState(rfh) == LifecycleState::kActive ||
         GetLifecycleState(rfh) == LifecycleState::kRunningUnloadHandlers);
}
```

```cpp
// L236-266（节选）
void WebFrameMain::MarkRenderFrameDisposed() {
  render_frame_detached_ = true;
  render_frame_disposed_ = true;
  weak_factory_.Invalidate();                  // 使挂起的异步回调（如 executeJavaScript）失效
  TeardownMojoConnection();                    // 断开到渲染帧的 Mojo

  if (FromFrameTreeNodeId(frame_tree_node_id_) != this) {
    GetFrameTokenMap().erase(frame_token_);    // 不是节点当前实例时，从 token 表移除
    keep_alive_.Clear();
  }
}

// Should only be called when swapping frames.
void WebFrameMain::UpdateRenderFrameHost(content::RenderFrameHost* rfh) {
  // From() may already have adopted |rfh| before RenderFrameHostChanged ran.
  if (!render_frame_disposed_ && frame_token_ == rfh->GetGlobalFrameToken())
    return;

  GetFrameTokenMap().erase(frame_token_);      // 换绑到新的 RFH token
  frame_token_ = rfh->GetGlobalFrameToken();
  const auto [_, inserted] = GetFrameTokenMap().emplace(frame_token_, this);
  DCHECK(inserted);

  render_frame_disposed_ = false;
  render_frame_detached_ = false;
  TeardownMojoConnection();
  MaybeSetupMojoConnection();
}
```

```cpp
// L800-848（节选）
WebFrameMain* WebFrameMain::From(v8::Isolate* isolate,
                                 content::RenderFrameHost* rfh) {
  if (!rfh)
    return nullptr;

  WebFrameMain* web_frame = nullptr;
  switch (GetLifecycleState(rfh)) {
    case LifecycleState::kSpeculative:
    case LifecycleState::kPendingCommit:
      // RFH is in the process of being swapped. Need to lookup by FTN to avoid
      // creating dangling WebFrameMain.
      web_frame = FromFrameTreeNodeId(rfh->GetFrameTreeNodeId());
      if (!web_frame) {
        auto* rfh_impl = static_cast<content::RenderFrameHostImpl*>(rfh);
        rfh = rfh_impl->frame_tree_node()->current_frame_host();   // 用当前生效的 RFH 建实例
      }
      break;
    case LifecycleState::kPrerendering:
    case LifecycleState::kActive:
    case LifecycleState::kInBackForwardCache:
      web_frame = FromRenderFrameHost(rfh);
      if (!web_frame && !IsDetachedFrameHost(rfh)) {
        web_frame = FromFrameTreeNodeId(rfh->GetFrameTreeNodeId());
        if (web_frame)
          web_frame->UpdateRenderFrameHost(rfh);   // 复用节点上的实例并换绑
      }
      break;
    case LifecycleState::kRunningUnloadHandlers:
      // Event/IPC emitted for a frame running unload handlers. Return the exact
      // RFH so the security origin will be accurate.
      web_frame = FromRenderFrameHost(rfh);        // unload 阶段按精确 RFH 返回，保证 origin 准确
      break;
    case LifecycleState::kReadyToBeDeleted:
      return nullptr;                              // 帧已销毁
  }
  if (web_frame)
    return web_frame;
  return cppgc::MakeGarbageCollected<WebFrameMain>(
      isolate->GetCppHeap()->GetAllocationHandle(), rfh);
}
```

这些分支说明：`senderFrame` 可能对应两种不同语义的实例——正常活跃帧（跨导航复用同一 `WebFrameMain`、内部换绑 RFH）与卸载中的帧（按精确 RFH 独立实例，保证 `origin` 是旧页面的）。对于 `unload`/`beforeunload` 里发出的 IPC，`senderFrame.origin` 反映的是**正在卸载的旧文档**，不是新导航到的页面；不能据此认为“新页面的权限请求也被允许”。

## 7. `url` 与 `origin`（L653-663）

```cpp
// L653-663
GURL WebFrameMain::URL() const {
  if (!CheckRenderFrame())
    return {};
  return render_frame_host()->GetLastCommittedURL();      // 最后提交的 URL
}

std::string WebFrameMain::Origin() const {
  if (!CheckRenderFrame())
    return {};
  return render_frame_host()->GetLastCommittedOrigin().Serialize();   // 按 RFC 6454 序列化 origin
}
```

```cpp
// L268-277
bool WebFrameMain::CheckRenderFrame() const {
  if (!HasRenderFrame()) {
    v8::Isolate* isolate = JavascriptEnvironment::GetIsolate();
    v8::HandleScope scope(isolate);
    gin_helper::ErrorThrower(isolate).ThrowError(
        "Render frame was disposed before WebFrameMain could be accessed");   // 已释放帧的属性访问抛错
    return false;
  }
  return true;
}
```

配合 `web-frame-main.md`（L273-285）的说明：`origin` 按 RFC 6454 序列化，**可能与 `url` 不同**：例如子窗口打开 `about:blank` 时 `origin` 是父帧的 origin 而 `url` 为空串；没有 scheme/host/port 三元组的文档序列化结果是字面字符串 `"null"`。`CheckRenderFrame` 失败时 `url`/`origin` 抛错而不是返回空串，JS 侧需要区分“抛错”和“空 origin（不透明源）”。

## 8. 官方文档与安全指南的对应（`web-frame-main.md` L248-268、`security.md` L730-765）

```md
<!-- docs/api/web-frame-main.md L248-268（节选） -->
#### `frame.ipc` _Readonly_

An [`IpcMain`](ipc-main.md) instance scoped to the frame.

IPC messages sent with `ipcRenderer.send`, `ipcRenderer.sendSync` or
`ipcRenderer.postMessage` will be delivered in the following order:

1. `contents.on('ipc-message')`
2. `contents.mainFrame.on(channel)`
3. `contents.ipc.on(channel)`
4. `ipcMain.on(channel)`

Handlers registered with `invoke` will be checked in the following order. The
first one that is defined will be called, the rest will be ignored.

1. `contents.mainFrame.handle(channel)`
2. `contents.handle(channel)`
3. `ipcMain.handle(channel)`
```

文档列的是主帧（`mainFrame`）场景，代码 `CollectFrameTargets` 用的是消息实际来自的帧树节点（`frame_tree_node_id`）；在启用 `nodeIntegrationInSubFrames` 时子帧也能收发，此时监听应挂在具体帧的 `ipc` 或 `webContents.ipc` 上。文档顺序与 C++ 实现（`Message` 先 `webContents.emit('ipc-message')` 再 `frame.ipc` → `webContents.ipc` → `ipcMain`）一致。

```md
<!-- docs/tutorial/security.md L752-764 -->
// Good
ipcMain.handle('get-secrets', (e) => {
  if (!validateSender(e.senderFrame)) return null
  return getSecrets()
})

function validateSender(frame) {
  // Validate the frame's origin against an allowlist. Use the origin, not the
  // URL: about:blank, blob: and sandboxed documents have URLs that do not
  // identify who controls them, and the frame may be null if it has gone away.
  if (frame && frame.origin === 'https://electronjs.org') return true
  return false
}
```

指南的核心要求是：用 `frame.origin` 做白名单，而不是 `frame.url`；判 `null`；并强调“所有 IPC 消息默认都要校验 `sender`”（L742 原文“You should be validating the `sender` of **all** IPC messages by default.”）。文档只给出了 `senderFrame` 一种写法；实现中还有 `event.sender`（WebContents）与 `event.frameTreeNodeId`/`processId`/`frameId` 可用，但后三个是创建时的值，不适合做导航后的权限判断。

## 9. 校验模式的边界

- `frame.origin === 'https://electronjs.org'` 是字符串比较，且仅允许这一个源；若应用同时从自定义协议（如 `app://`）加载页面，需要把该序列化 origin 一并列入白名单，否则页面内的 IPC 全会被拒。
- 子帧（iframe）也拥有 origin；若 handler 只检查“origin 属于自家域名”，未检查 `frame === webContents.mainFrame`，则被嵌入的第三方子帧若恰好出自该域名（或攻击者通过开放重定向拿到的页面）也能调用。哪些场景可能出现子帧的消息取决于 `nodeIntegrationInSubFrames`、preload 是否注入子帧等配置。
- `event.sender` 是 WebContents，不能区分同一 WebContents 内的不同帧；只校验 `event.sender.id === mainWindow.webContents.id` 不足以区分主帧与同窗口的 iframe。
- `origin` 为 `"null"` 的不透明源（`sandbox` 属性 iframe、`data:` 导航、部分 `blob:`）永远不应通过白名单比较，除非白名单显式写了 `"null"`——那等于放行所有不透明源。
- 校验与使用之间若跨了异步边界，应把校验结果（或把需要的值）在同一个同步段内取出，或重新校验；把 `senderFrame` 存起来供稍后使用，到使用时它可能已经指向被换绑的新 RFH（见第 6 节 `UpdateRenderFrameHost`）。
