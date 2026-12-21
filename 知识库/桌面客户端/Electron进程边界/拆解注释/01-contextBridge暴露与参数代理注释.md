# `contextBridge` 暴露、代理与参数转换：逐段注释

对应原文：`上游原文/electron/shell/renderer/api/electron_api_context_bridge.cc`（原路径 `shell/renderer/api/electron_api_context_bridge.cc`）。上游 `electron/electron`，标签 `v45.8.2`，提交 `829b69e8cb3579771a0412e5ba35f46aabc55de8`，MIT；文件头 `Copyright (c) 2019 Slack Technologies, Inc.`。代码块保留原文，`//` 后中文为本库补写注释；行号指上游原文行号，节选中 `...` 表示省略的源码。

## 1. 特性开关、递归上限与私有键（L36-62）

```cpp
// electron_api_context_bridge.cc L36-62（节选）
namespace features {
BASE_FEATURE(kContextBridgeMutability,
             "ContextBridgeMutability",
             base::FEATURE_DISABLED_BY_DEFAULT);   // 默认关闭：暴露后的 API 不可改
}

namespace electron {
namespace api {
namespace {
constexpr std::string_view kOriginalFunctionPrivateKey =
    "electron_contextBridge_original_fn";          // 私有键：在包装函数上记下它对应的原函数，原函数被送回创建上下文时可直接复用

// Slots of the array a proxy function carries as its v8::Function data.
enum ProxyFunctionState : uint32_t {
  kProxiedFunction = 0,          // 槽 0：被代理的原函数
  kProxiedFunctionReceiver,      // 槽 1：调用原函数时使用的 this（通常是 API 对象本身）
  kSupportsDynamicProperties,    // 槽 2：是否把 getter/setter 也代理过去
  kProxyFunctionStateLength,
};

static int kMaxRecursion = 1000; // 递归深度硬上限；超过会抛 TypeError
```

这里的“包装函数”在目标上下文中运行，但它自身不包含业务逻辑，只是把调用转回原上下文。状态数组随包装函数一起保存，避免使用全局变量，也便于每个代理函数独立持有接收者。

## 2. `DeepFreeze`：冻结暴露 API（L71-98）

```cpp
// L71-98（节选）
bool DeepFreeze(v8::Local<v8::Object>& object,          // 原文参数为 const 引用
                const v8::Local<v8::Context>& context,
                std::set<int> frozen = std::set<int>()) {
  int hash = object->GetIdentityHash();
  if (frozen.contains(hash))   // 同一对象（含环）已处理过，直接返回成功，避免无限递归
    return true;
  frozen.insert(hash);

  v8::Local<v8::Array> property_names;
  if (!object->GetOwnPropertyNames(context).ToLocal(&property_names))
    return false;

  for (uint32_t i = 0; i < property_names->Length(); ++i) {
    v8::Local<v8::Value> name;
    if (!property_names->Get(context, i).ToLocal(&name))
      return false;
    // 读取属性可能触发会抛错的 getter（例如页面装饰过的 DOM 元素）
    v8::Local<v8::Value> child;
    if (!object->Get(context, name).ToLocal(&child))
      return false;                                  // 失败时不做部分冻结后的继续处理
    if (child->IsObject() && !child->IsTypedArray()) {
      if (!DeepFreeze(child.As<v8::Object>(), context, frozen))
        return false;                                // TypedArray 不递归，其余对象递归冻结
    }
  }
  return IsTrue(object->SetIntegrityLevel(context, v8::IntegrityLevel::kFrozen));  // Object.freeze 的 V8 等价物
}
```

`DeepFreeze` 只针对对象属性做递归冻结，不处理函数内部的闭包状态。它的安全性依赖在**目标上下文**中执行（`ExposeAPI` 已切换到 `target_context`），所以冻结操作作用于页面能看到的代理对象。

## 3. 入口转换：先剪枝，再按类型分派（L161-240）

```cpp
// L161-192（节选）
v8::MaybeLocal<v8::Value> PassValueToOtherContextInner(
    v8::Isolate* const isolate,
    v8::Local<v8::Context> source_context,
    const blink::ExecutionContext* source_execution_context,
    v8::Local<v8::Context> destination_context,
    v8::Local<v8::Value> value,
    v8::Local<v8::Value> parent_value,            // 调用函数时的 this 来源
    context_bridge::ObjectCache* object_cache,
    bool support_dynamic_properties,
    int recursion_depth,
    BridgeErrorTarget error_target) {
  if (recursion_depth >= kMaxRecursion) {
    v8::Context::Scope error_scope(error_target == BridgeErrorTarget::kSource
                                       ? source_context
                                       : destination_context);   // 在正确的上下文里抛错
    isolate->ThrowException(v8::Exception::TypeError(
        gin::StringToV8(isolate,
                        "Electron contextBridge recursion depth exceeded.  "
                        "Nested objects deeper than 1000 are not supported.")));
    return {};
  }

  // 原始值在 V8 中本身不带对象原型，可以直接返回给目标上下文使用
  if (value->IsString() || value->IsNumber() || value->IsNullOrUndefined() ||
      value->IsBoolean() || value->IsSymbol() || value->IsBigInt()) {
    return v8::MaybeLocal<v8::Value>(value);
  }

  auto cached_value = object_cache->GetCachedProxiedObject(value);
  if (!cached_value.IsEmpty()) return cached_value;   // 同一源对象复用同一个目标对象（保持引用一致性）
```

原始值中的 Symbol 在第 189-192 行被直接返回，这与文档“Symbol 会被丢弃”并不矛盾：文档表格说的“Parameter/Return Value Support ❌”主要针对函数调用参数/返回值经过代理时的支持性；直接作为 `exposeInMainWorld` 的顶层 API 值或在对象属性中出现 Symbol 时，`CreateProxyForAPI` 使用 `GetOwnPropertyNames`（不带 `Symbol` 过滤）实际只枚举字符串键名与契约所需键名，Symbol 键不会作为命名属性复制。阅读时以具体路径为准，不要把原始值直通分支误当作 Symbol 可作为 API 数据跨上下文使用。

```cpp
// L200-240（节选）
  if (value->IsFunction()) {
    auto func = value.As<v8::Function>();
    v8::MaybeLocal<v8::Value> maybe_original_fn =
        GetPrivate(isolate, source_context, func, kOriginalFunctionPrivateKey);
    {
      v8::Context::Scope destination_scope(destination_context);   // 下面创建的 proxy 属于目标上下文
      v8::Local<v8::Value> proxy_func;

      // 若这个函数本来就是从目标上下文代理过去的，现在被送回来，直接还原原函数
      if (maybe_original_fn.ToLocal(&proxy_func) && proxy_func->IsFunction() &&
          proxy_func.As<v8::Object>()->GetCreationContextChecked(isolate) ==
              destination_context) {
        return v8::MaybeLocal<v8::Value>(proxy_func);
      }

      v8::Local<v8::Value> slots[kProxyFunctionStateLength];
      slots[kProxiedFunction] = func;
      slots[kProxiedFunctionReceiver] = parent_value;   // 记住 API 对象作为 this
      slots[kSupportsDynamicProperties] =
          v8::Boolean::New(isolate, support_dynamic_properties);
      v8::Local<v8::Array> state =
          v8::Array::New(isolate, slots, kProxyFunctionStateLength);

      if (!v8::Function::New(destination_context, ProxyFunctionWrapper, state)
               .ToLocal(&proxy_func))
        return {};
      SetPrivate(isolate, destination_context, proxy_func.As<v8::Object>(),
                 kOriginalFunctionPrivateKey, func);    // 供“再送回去”时识别
      object_cache->CacheProxiedObject(value, proxy_func);
      return v8::MaybeLocal<v8::Value>(proxy_func);
    }
  }
```

函数分支必须检查 `GetCreationContextChecked(isolate) == destination_context`，否则任意带私有键的函数都会绕过隔离。接收者 `parent_value` 在 `CreateProxyForAPI` 中传入的是 `api.GetHandle()`，在 `ExposeAPI` 顶层传入的是 `source_context->Global()`，所以顶层函数拿到的 `this` 是隔离世界的全局对象，而对象方法拿到的是该对象。

## 4. Promise 的桥接（L243-353）

```cpp
// L243-299（节选）
  if (value->IsPromise()) {
    v8::Context::Scope destination_scope(destination_context);
    auto source_promise = value.As<v8::Promise>();
    // 用 shared_ptr 持有目标 Promise，原 Promise 释放后仍能安全完成/拒绝
    auto proxied_promise =
        std::make_shared<gin_helper::Promise<v8::Local<v8::Value>>>(isolate);
    v8::Local<v8::Promise> proxied_promise_handle = proxied_promise->GetHandle();

    v8::Global<v8::Context> global_then_source_context(isolate, source_context);
    v8::Global<v8::Context> global_then_destination_context(isolate, destination_context);
    global_then_source_context.SetWeak();         // 弱引用：上下文被回收后回调直接结束
    global_then_destination_context.SetWeak();
    auto then_cb = base::BindOnce(
        [](std::shared_ptr<gin_helper::Promise<v8::Local<v8::Value>>> proxied_promise,
           v8::Isolate* isolate, v8::Global<v8::Context> global_source_context,
           v8::Global<v8::Context> global_destination_context,
           v8::Local<v8::Value> result) {
          if (global_source_context.IsEmpty() || global_destination_context.IsEmpty())
            return;
          v8::MaybeLocal<v8::Value> val;
          {
            v8::TryCatch try_catch(isolate);
            v8::Local<v8::Context> source_context = global_source_context.Get(isolate);
            val = PassValueToOtherContext(
                isolate, source_context, global_destination_context.Get(isolate),
                result, source_context->Global(), false,
                BridgeErrorTarget::kDestination);   // Promise 兑现值也要递归转换
            if (try_catch.HasCaught()) {
              proxied_promise->RejectWithErrorMessage(...); // 不能转换的值：拒绝并给出说明
              return;
            }
          }
          if (!val.IsEmpty()) proxied_promise->Resolve(val.ToLocalChecked());
        },
        proxied_promise, isolate, std::move(global_then_source_context),
        std::move(global_then_destination_context));

    // catch_cb 与 then_cb 对称：把拒绝原因转换后调用 proxied_promise->Reject(...)
    std::ignore = source_promise->Then(
        source_context,
        gin::ConvertToV8(isolate, std::move(then_cb)).As<v8::Function>(),
        gin::ConvertToV8(isolate, std::move(catch_cb)).As<v8::Function>());

    object_cache->CacheProxiedObject(value, proxied_promise_handle);
    return v8::MaybeLocal<v8::Value>(proxied_promise_handle);
  }
```

Promise 兑现值在目标上下文重新建立 Promise，`then`/`catch` 回调里用弱上下文引用防止跨上下文悬挂。`try_catch` 捕获的是“转换兑现值/拒绝原因时的异常”，不是原 Promise 的拒绝；原 Promise 的拒绝由 `catch_cb` 处理。

## 5. 数组、DOM 对象与可克隆对象（L378-471，节选）

```cpp
// L378-407（数组逐元素转换）
  if (IsPlainArray(value)) {
    v8::Context::Scope destination_context_scope(destination_context);
    v8::Local<v8::Array> arr = value.As<v8::Array>();
    size_t length = arr->Length();
    v8::LocalVector<v8::Value> cloned(isolate);
    cloned.reserve(length);
    for (size_t i = 0; i < length; i++) {
      v8::Local<v8::Value> element;
      if (!arr->Get(source_context, i).ToLocal(&element))   // 读取元素可能触发 getter 抛错
        return {};
      auto value_for_array = PassValueToOtherContextInner(
          isolate, source_context, source_execution_context,
          destination_context, element, value, object_cache,
          support_dynamic_properties, recursion_depth + 1, error_target);
      if (value_for_array.IsEmpty())
        return {};
      cloned.push_back(value_for_array.ToLocalChecked());
    }
    v8::Local<v8::Array> cloned_arr = v8::Array::New(isolate, cloned.data(), cloned.size());
    object_cache->CacheProxiedObject(value, cloned_arr);
    return v8::MaybeLocal<v8::Value>(cloned_arr);
  }

// L409-438（Element / Blob / VideoFrame 的 Blink 级桥接）
  if (source_execution_context->IsWindow() && value->IsObject() &&
      value.As<v8::Object>()->IsApiWrapper()) {
    blink::WebElement elem = blink::WebElement::FromV8Value(isolate, value);
    if (!elem.IsNull()) {
      v8::Context::Scope destination_context_scope(destination_context);
      return v8::MaybeLocal<v8::Value>(elem.ToV8Value(isolate));   // 在目标上下文重新包装
    }
    // 同样方式处理 WebBlob 与 blink::VideoFrame
  }
```

```cpp
// L441-470（普通对象与可克隆对象）
  if (IsPlainObject(value)) {
    auto object_value = value.As<v8::Object>();
    auto passed_value = CreateProxyForAPI(
        object_value, isolate, source_context, source_execution_context,
        destination_context, object_cache, support_dynamic_properties,
        recursion_depth + 1, error_target);
    if (passed_value.IsEmpty()) return {};
    return v8::MaybeLocal<v8::Value>(passed_value.ToLocalChecked());
  }

  // 其余类型交给 V8 的结构化克隆转换；失败时在 error_target 指定的上下文上报错
  blink::CloneableMessage ret;
  {
    v8::Local<v8::Context> error_context =
        error_target == BridgeErrorTarget::kSource ? source_context : destination_context;
    v8::Context::Scope error_scope{error_context};
    if (!gin::ConvertFromV8(isolate, value, &ret)) return {};
  }
  {
    v8::Context::Scope destination_context_scope(destination_context);
    v8::Local<v8::Value> cloned_value = gin::ConvertToV8(isolate, ret);
    object_cache->CacheProxiedObject(value, cloned_value);
    return v8::MaybeLocal<v8::Value>(cloned_value);
  }
```

`IsPlainObject`（L100-L117）排除了 `Map`、`Set`、`Promise`、`ArrayBuffer`、TypedArray、Proxy 等，所以这些类型不会被当作普通对象复制；能否通过取决于 Structured Clone 转换是否支持。数组和对象循环引用靠 `object_cache` 在递归前登记已创建的代理/数组来处理，避免无限递归。

## 6. `ProxyFunctionWrapper`：跨上下文调用与错误转写（L497-630，节选）

```cpp
// L497-540（节选）
void ProxyFunctionWrapper(const v8::FunctionCallbackInfo<v8::Value>& info) {
  CHECK(info.Data()->IsArray());
  v8::Local<v8::Array> state = info.Data().As<v8::Array>();
  gin::Arguments args{info};
  v8::Isolate* const isolate = args.isolate();
  v8::Local<v8::Context> calling_context = isolate->GetCurrentContext();   // 页面当前上下文

  v8::Local<v8::Value> func_value, recv, sdp_value;
  if (!state->Get(calling_context, kProxiedFunction).ToLocal(&func_value) ||
      !state->Get(calling_context, kProxiedFunctionReceiver).ToLocal(&recv) ||
      !state->Get(calling_context, kSupportsDynamicProperties).ToLocal(&sdp_value) ||
      !func_value->IsFunction())
    return;
  const bool support_dynamic_properties = sdp_value->IsTrue();

  v8::Local<v8::Function> func = func_value.As<v8::Function>();
  v8::Local<v8::Context> func_owning_context = func->GetCreationContextChecked(isolate);

  {
    v8::Context::Scope func_owning_context_scope(func_owning_context);
    context_bridge::ObjectCache object_cache;   // 一次函数调用内共享缓存，多个参数引用同一对象时保同一代理
    std::vector<v8::Local<v8::Value>> original_args, proxied_args;
    args.GetRemaining(&original_args);
    for (auto value : original_args) {
      auto arg = PassValueToOtherContext(
          isolate, calling_context, func_owning_context, value,
          calling_context->Global(), support_dynamic_properties,
          BridgeErrorTarget::kSource, &object_cache);   // 页面参数 → 原上下文
      if (arg.IsEmpty()) return;
      proxied_args.push_back(arg.ToLocalChecked());
    }
```

```cpp
// L546-577（执行原函数并转写异常，节选）
      v8::TryCatch try_catch(isolate);
      maybe_return_value = func->Call(func_owning_context, recv,
                                      proxied_args.size(), proxied_args.data());
      if (try_catch.HasCaught()) {
        did_error = true;
        v8::Local<v8::Value> exception = try_catch.Exception();
        const char err_msg[] =
            "An unknown exception occurred in the isolated context, an error "
            "occurred but a valid exception was not thrown.";
        if (!exception->IsNull() && exception->IsObject()) {
          v8::MaybeLocal<v8::Value> maybe_message =
              exception.As<v8::Object>()->Get(
                  func_owning_context, gin::ConvertToV8(isolate, "message"));
          if (!maybe_message.ToLocal(&error_message) || !error_message->IsString())
            error_message = gin::StringToV8(isolate, err_msg);
        } else {
          error_message = gin::StringToV8(isolate, err_msg);  // throw 原始值时也给出统一消息
        }
      }
      if (did_error) {
        v8::Context::Scope calling_context_scope(calling_context);
        isolate->ThrowException(v8::Exception::Error(error_message.As<v8::String>()));
        return;    // 在页面上下文抛出新 Error，只保留 message 字符串
      }
```

返回值在 L595-L628 再次调用 `PassValueToOtherContext(func_owning_context, calling_context, ...)`；如果转换返回值时抛错，同样在调用方上下文重新抛 `Error`。因此页面拿不到原上下文的异常对象/堆栈，也拿不到包含原对象引用的返回结构（除非它本身能代理或克隆）。

## 7. `CreateProxyForAPI`：自有可枚举键与 `__proto__`（L632-737，节选）

```cpp
// L644-657
  {
    v8::Context::Scope destination_context_scope(destination_context);
    auto proxy = gin_helper::Dictionary::CreateEmpty(isolate);
    object_cache->CacheProxiedObject(api.GetHandle(), proxy.GetHandle()); // 先登记，支持自引用
    auto maybe_keys = api.GetHandle()->GetOwnPropertyNames(
        source_context, static_cast<v8::PropertyFilter>(v8::ONLY_ENUMERABLE));
    // 只复制自有且可枚举的属性；原型链方法、不可枚举属性、Symbol 键不进入代理
    if (maybe_keys.IsEmpty())
      return v8::MaybeLocal<v8::Object>(proxy.GetHandle());
    auto keys = maybe_keys.ToLocalChecked();
    uint32_t length = keys->Length();
```

```cpp
// L705-733（读取属性并写入目标代理）
      v8::Local<v8::Value> value;
      {
        v8::Context::Scope source_context_scope(source_context);
        if (!api.GetHandle()->Get(source_context, key).ToLocal(&value))  // getter 抛错则中止
          return {};
      }
      auto passed_value = PassValueToOtherContextInner(
          isolate, source_context, source_execution_context,
          destination_context, value, api.GetHandle(), object_cache,
          support_dynamic_properties, recursion_depth + 1, error_target);
      if (passed_value.IsEmpty()) return {};

      // 不用 Set：名为 "__proto__" 的键若用 Set 会调用继承的 setter 改变原型；
      // CreateDataProperty 把它定义为普通自有数据属性
      v8::Local<v8::Value> proxied_value = passed_value.ToLocalChecked();
      if (key->IsName()) {
        std::ignore = proxy.GetHandle()->CreateDataProperty(
            destination_context, key.As<v8::Name>(), proxied_value);
      } else {
        std::ignore = proxy.GetHandle()->CreateDataProperty(
            destination_context, key.As<v8::Uint32>()->Value(), proxied_value);
      }
```

L659-L703 的 `support_dynamic_properties` 分支会把 getter/setter 也代理成目标对象上的访问器；但 `ExposeAPI` 在 L757-L759 以 `false` 调用 `PassValueToOtherContext`，所以标准 `exposeInMainWorld` 不进入该分支。即使如此，代码注释与 `CreateDataProperty` 的处理仍说明了跨上下文复制对象时的原型污染防御思路。

## 8. `ExposeAPI` 的写入流程与缺失前提（L741-774、L1145-1186）

```cpp
// L741-774（节选）
void ExposeAPI(v8::Isolate* isolate,
               v8::Local<v8::Context> source_context,
               v8::Local<v8::Context> target_context,
               const std::string& key,
               v8::Local<v8::Value> api) {
  DCHECK(!target_context.IsEmpty());
  v8::Context::Scope target_context_scope(target_context);   // 以下操作都在目标上下文
  gin_helper::Dictionary global(isolate, target_context->Global());

  if (global.Has(key)) {                                     // 不覆盖已有全局属性
    gin_helper::ErrorThrower{isolate}.ThrowError(
        "Cannot bind an API on top of an existing property on the window "
        "object");
    return;
  }

  v8::MaybeLocal<v8::Value> maybe_proxy = PassValueToOtherContext(
      isolate, source_context, target_context, api, source_context->Global(),
      false, BridgeErrorTarget::kSource);                    // 第三个布尔参数固定 false
  if (maybe_proxy.IsEmpty()) return;
  auto proxy = maybe_proxy.ToLocalChecked();

  if (base::FeatureList::IsEnabled(features::kContextBridgeMutability)) {
    global.Set(key, proxy);
    return;                                                  // 默认关闭，只有显式开启特性才可写
  }

  if (proxy->IsObject() && !proxy->IsTypedArray() &&
      !DeepFreeze(proxy.As<v8::Object>(), target_context))
    return;                                                  // 冻结失败则不暴露
  global.SetReadOnlyNonConfigurable(key, proxy);             // 页面无法重定义/篡改此属性
}
```

```cpp
// L1147-1170（节选）
bool CheckContextIsolated(v8::Isolate* isolate) {
  v8::Local<v8::Context> context = isolate->GetCurrentContext();
  blink::ExecutionContext* execution_context = blink::ExecutionContext::From(context);
  bool isolated = execution_context && !execution_context->IsWindow();   // 非 Window（如 service worker）按隔离处理
  if (!isolated) {
    auto* render_frame = electron::GetRenderFrame(isolate, context->Global());
    isolated = render_frame && render_frame->GetBlinkPreferences().context_isolation;
  }
  if (!isolated) {
    gin_helper::ErrorThrower(isolate).ThrowError(
        "contextBridge API can only be used when contextIsolation is enabled");
  }
  return isolated;
}

void ExposeInMainWorld(v8::Isolate* isolate, const std::string& key, v8::Local<v8::Value> api) {
  if (CheckContextIsolated(isolate))
    electron::api::ExposeAPIInWorld(isolate, electron::WorldIDs::MAIN_WORLD_ID, key, api);
}
```

`ExposeInIsolatedWorld` 同样先过 `CheckContextIsolated`；`ExecuteInMainWorld`（L1180-L1186）也调用 `CheckContextIsolated`。最后 `Initialize`（L1217-L1247）把 `exposeInMainWorld`、`exposeInIsolatedWorld`、`executeInMainWorld` 注册到 `contextBridge` 对象，并把绑定导出为 `electron_renderer_context_bridge`，由 `lib/renderer/api/context-bridge.ts` 取出 `contextBridge`。整条入口链可概括为：`contextBridge.exposeInMainWorld(key, api)` → `CheckContextIsolated` → `ExposeAPIInWorld` → `GetTargetContext` → `ExposeAPI` → `PassValueToOtherContext` → `DeepFreeze`/只读定义。
