# Android 运行时动态分析与 Frida Hook（R-MOB-08）

语言/运行时：JavaScript（Frida 16.x 脚本，运行于目标进程的 V8/QJS 运行时） ｜ 平台与架构：Android 8.0+ ARM64/ARM32/x86_64（需已 root 或可注入的授权测试包）；脚本在宿主机加载 ｜ 依赖与版本：Frida Python/CLI 16.x（本机核对脚本语法用 Node.js；`frida` 命令需另行安装并与目标架构匹配的 frida-server） ｜ 前提与权限：仅限授权测试设备与自有应用；需要 USB 调试、与目标进程匹配的 frida-server 或可调试应用；禁止在未经授权设备或真实用户应用上注入 ｜ 动作：动态 Hook Android 日志、Activity 生命周期、SharedPreferences 打开与文件写流构造，输出结构化事件并通过 RPC 查询 Hook 状态 ｜ 占位符：`<TARGET_PACKAGE>`、`<APP_PROCESS>`、`<SCRIPT_PATH>` ｜ 证据状态：文档核对

## 用途与边界

本卡保存为 `frida_hook.js`，用于授权 Android 动态分析。脚本在目标应用进程内 Hook `android.util.Log.println`、`android.app.Activity.onCreate`、`android.content.ContextWrapper.getSharedPreferences` 与 `java.io.FileOutputStream` 构造函数，记录调用参数摘要和返回值类型；不修改返回值、不伪造业务逻辑、不读取或上传应用数据到外部网络。

脚本只通过 Frida `send()` 把事件发送到本机 Frida 客户端，并通过 `rpc.exports` 暴露 `ping`、`listHooked`、`getConfig`、`setMaxArgs` 四个只读或参数调整接口。真实设备运行需要安装 frida-server 并以授权方式启动；本机未安装 Frida CLI 与 Android 设备，因此本卡仅对 JavaScript 代码做 `node --check` 语法核对，证据状态为 `文档核对`。

## 占位符与校验

| 占位符 | 本卡用途 |
| --- | --- |
| `<TARGET_PACKAGE>` | 授权测试应用的 Android 包名，如 `frida -U -f <TARGET_PACKAGE>` |
| `<APP_PROCESS>` | 已运行授权应用的进程名，如 `frida -U -n <APP_PROCESS>` |
| `<SCRIPT_PATH>` | 从本卡代码块拼合保存后的 `frida_hook.js` 路径 |

校验：将三段代码按序拼合保存为 `frida_hook.js`，执行 `node --check frida_hook.js`；语法检查通过不代表真实设备注入成功。

### 1. 事件日志与安全 Hook 辅助函数

本段定义事件发送、参数截断、类名格式化和通用 Hook 包装器；所有捕获异常都在脚本内部转为 `hook_error` 事件，避免单个 API 不兼容导致整个脚本退出。

```javascript
// frida_hook.js 第 1/3 段：配置、日志与安全 Hook 辅助函数
'use strict';

var CONFIG = {
  logTag: 'cs-audit',
  maxArgs: 512,
  maxMethodName: 120
};
var HOOKED = [];

function safeString(value) {
  // Never let a hostile toString() break event delivery.
  try {
    if (value === null || value === undefined) {
      return String(value);
    }
    return String(value);
  } catch (err) {
    return '<unprintable>';
  }
}

function truncate(text, limit) {
  // Bound each argument so large payloads do not flood the Frida channel.
  var s = safeString(text);
  if (s.length <= limit) {
    return s;
  }
  return s.slice(0, limit) + '...<truncated>';
}

function logEvent(kind, data) {
  // Emit one structured event to the Frida client using send().
  var event = { kind: kind };
  if (data && typeof data === 'object') {
    Object.keys(data).forEach(function (key) {
      event[key] = data[key];
    });
  }
  try {
    send(event);
  } catch (err) {
    console.log(JSON.stringify(event));
  }
}

function describeHook(className, methodName, overload) {
  // Store a short identifier for listHooked RPC queries.
  return className + '#' + methodName + '(' + overload.join(',') + ')';
}

function hookMethod(className, methodName, overload, callbacks) {
  // Wrap one Java method while preserving its return value and exceptions.
  try {
    var clazz = Java.use(className);
    var methods = clazz[methodName];
    if (methods === undefined || methods === null) {
      logEvent('hook_missing', { className: className, methodName: methodName });
      return false;
    }
    var target = overload.length > 0 ? methods.overload.apply(methods, overload) : methods;
    var id = describeHook(className, methodName, overload);
    target.implementation = function () {
      var args = [];
      var i = 0;
      for (i = 0; i < arguments.length; i += 1) {
        args.push(truncate(arguments[i], CONFIG.maxArgs));
      }
      var call = {
        id: id,
        className: className,
        methodName: methodName,
        args: args
      };
      if (callbacks && callbacks.onEnter) {
        try {
          callbacks.onEnter.call(this, call);
        } catch (err) {
          logEvent('hook_callback_error', { id: id, phase: 'enter' });
        }
      }
      var result = target.apply(this, arguments);
      if (callbacks && callbacks.onLeave) {
        try {
          callbacks.onLeave.call(this, call, result);
        } catch (err) {
          logEvent('hook_callback_error', { id: id, phase: 'leave' });
        }
      }
      return result;
    };
    HOOKED.push(id);
    logEvent('hook_installed', { id: id });
    return true;
  } catch (err) {
    logEvent('hook_error', {
      className: className,
      methodName: methodName,
      message: truncate(err && err.message ? err.message : err, 240)
    });
    return false;
  }
}
```
条件：脚本仅在 Frida 注入的授权进程运行；`Java` 全局对象由 Frida 提供，普通 Node.js 只做 `--check` 语法检查而不执行。
检测/噪声：Hook Java 方法可能被应用完整性校验或反调试逻辑察觉；测试前确认授权范围并在测试后卸载注入。

### 2. Android 日志、Activity 与文件打开 Hook

本段安装四类常见监控点：日志输出、Activity 创建、SharedPreferences 打开和 FileOutputStream 构造；参数只做截断摘要，文件路径与偏好文件名可能含敏感信息，输出须按证据规范保存。

```javascript
// frida_hook.js 第 2/3 段：Android 日志、Activity、SharedPreferences 与文件流 Hook
function installAndroidHooks() {
  // Capture Log.println calls with tag, level and bounded message summary.
  hookMethod('android.util.Log', 'println', ['int', 'java.lang.String', 'java.lang.String'], {
    onEnter: function (call) {
      logEvent('log_println', {
        level: call.args[0],
        tag: call.args[1],
        message: call.args[2]
      });
    }
  });

  // Record Activity lifecycle entry with the concrete Activity class name.
  hookMethod('android.app.Activity', 'onCreate', ['android.os.Bundle'], {
    onEnter: function (call) {
      var activityName = '<unknown>';
      try {
        activityName = this.getClass().getName();
      } catch (err) {
        activityName = '<class-unavailable>';
      }
      logEvent('activity_oncreate', { activity: activityName });
    }
  });

  // Capture SharedPreferences file name without reading stored values.
  hookMethod('android.content.ContextWrapper', 'getSharedPreferences',
    ['java.lang.String', 'int'], {
      onEnter: function (call) {
        logEvent('sharedpreferences_open', {
          name: call.args[0],
          mode: call.args[1]
        });
      }
    });

  // Capture file output path chosen by the app; do not inspect written bytes.
  hookMethod('java.io.FileOutputStream', '$init', ['java.lang.String'], {
    onEnter: function (call) {
      logEvent('fileoutputstream_open', { path: call.args[0] });
    }
  });
}

function installFailSafe() {
  // Keep a lightweight marker so client can confirm script bootstrap ran.
  logEvent('script_loaded', {
    platform: safeString(Java.androidVersion || 'unknown'),
    maxArgs: CONFIG.maxArgs,
    logTag: CONFIG.logTag
  });
}
```
条件：`Java.androidVersion` 与 Java 类仅存在于 Frida 注入的 Android 进程；若类或重载签名随 Android 版本变化，钩子会发出 `hook_missing` 或 `hook_error`。
检测/噪声：日志与 Activity 钩子可能被应用反调试、Frida 检测或完整性校验识别；SharedPreferences 与文件流钩子只记录路径，不输出存储内容。

### 3. RPC 接口与启动入口

本段导出只读或调节参数的 RPC 接口，并在 `Java.perform` 中安装 Hook；若当前注入环境没有 Java 运行时，脚本发出 `bootstrap_error` 并保持可安全退出。

```javascript
// frida_hook.js 第 3/3 段：RPC 接口与启动入口
function installRpc() {
  rpc.exports = {
    ping: function () {
      // Simple liveness probe for local frida client scripts.
      return 'pong';
    },
    listHooked: function () {
      // Return a copy so the client cannot mutate script state.
      return HOOKED.slice();
    },
    getConfig: function () {
      // Expose only non-sensitive script configuration.
      return {
        logTag: CONFIG.logTag,
        maxArgs: CONFIG.maxArgs,
        maxMethodName: CONFIG.maxMethodName
      };
    },
    setMaxArgs: function (value) {
      // Clamp argument summary size to a safe range.
      var next = Number(value);
      if (isNaN(next) || next < 64) {
        return false;
      }
      CONFIG.maxArgs = Math.min(Math.floor(next), 4096);
      return true;
    }
  };
}

function bootstrap() {
  // Register RPC before Java.perform so client can call ping immediately.
  installRpc();
  if (typeof Java === 'undefined' || Java === null) {
    logEvent('bootstrap_error', { message: 'Java runtime unavailable' });
    return;
  }
  Java.perform(function () {
    try {
      installFailSafe();
      installAndroidHooks();
      logEvent('bootstrap_done', { hooked: HOOKED.length });
    } catch (err) {
      logEvent('bootstrap_error', {
        message: truncate(err && err.message ? err.message : err, 240)
      });
    }
  });
}

bootstrap();
```
条件：通过授权 Frida 会话加载，例如 `frida -U -f <TARGET_PACKAGE> -l <SCRIPT_PATH> --no-pause` 或 `frida -U -n <APP_PROCESS> -l <SCRIPT_PATH>`；需本机 `frida` 与目标设备 frida-server 版本兼容。
检测/噪声：Frida 注入会在目标进程中留下脚本线程、内存映射与 Hook 跳板；进程完整性检查、`frida-server` 端口探测或父进程审计可能记录到测试行为。

## 预期行为与失败分支

- 脚本加载后先发送 `script_loaded`（包含 `platform`、`maxArgs`、`logTag`），随后为每个成功 Hook 的类/方法发送 `hook_installed`，最后发送 `bootstrap_done`；客户端可调用 `ping` 收到 `pong`。
- 应用调用 `Log.println`、`Activity.onCreate`、`ContextWrapper.getSharedPreferences` 或 `FileOutputStream(String)` 时，发送对应 `log_println`、`activity_oncreate`、`sharedpreferences_open`、`fileoutputstream_open` 事件；参数被截断到 `maxArgs`，`onLeave` 不改写程序返回值。
- 类不存在、重载签名不匹配或权限受限时发送 `hook_missing`/`hook_error`，其他 Hook 继续尝试；若注入环境无 Java 运行时发送 `bootstrap_error` 并停止安装，不影响 Frida 会话其他脚本。
- 运行前检查失败分支：设备未授权 USB 调试、frida-server 未启动或架构不匹配会由 Frida CLI 报连接/协议错误；脚本未在真实 Android 设备上验证，不能据此断言特定应用可 Hook 或数据可读。

## 对应检测观测

- 目标进程与端点侧可关注异常的 `frida-server` 启动、进程内存中加载的 Frida agent、调试/注入线程、应用对 `Debug.isDebuggerConnected` 的日志与完整性校验失败事件。
- 网络与主机侧可关注测试期间本机 Frida 客户端与设备端口（默认 `27042`/`27043` 或 USB 转发）的连接；仅限授权测试环境，日志中应避免记录真实账号、token 或用户数据。
- 应用可通过多层反调试、Root 检测、Hook 框架检测与服务端完整性校验降低 Hook 成功率；若 Hook 失效，应通过 `frida-ps -Ua`、客户端错误信息与应用崩溃日志区分注入失败、签名变化或目标主动退出。
- 检测映射与规范参考 [macOS 持久化检测映射](../../../检测响应/持久化与启动链/macOS持久化/检测映射.md) 及 [RED-HANDOFF](../../../../RED-HANDOFF.md) 的移动端规则；本卡不提供绕过检测或篡改业务逻辑的脚本。

## 清理与回滚

- 停止 Frida 会话后脚本随注入进程结束；如需终止 frida-server，仅在其由本次测试启动的设备上停止，并恢复测试前进程状态。
- 删除本机拼合的 `frida_hook.js`、会话日志、RPC 输出和临时脚本；卸载测试包或恢复应用快照，避免测试后残留 Hook 线程。
- 如果测试中启用了调试或代理配置，结束前恢复网络代理、USB 调试设置与原始应用数据；不保留真实用户凭据或密钥材料。

## 来源与许可

库内出处：项目补写（MIT）；Frida JavaScript API（`Java.perform`、`Java.use`、`.overload`、`send()`、`rpc.exports`）依据 Frida 16.x 官方文档核对；Android `Log`、`Activity`、`SharedPreferences` 与 `FileOutputStream` 类名参考 Android 公开 API 文档；动态分析边界参考 [objection 命令卡](../移动命令卡/objection.md) 与 [移动抓包命令卡](../移动命令卡/移动抓包.md)。脚本在本机用 Node.js 做语法检查，未在真实 Android 设备或目标应用运行，证据状态为 `文档核对`。

相关入口：[移动代码卡](./README.md)、[移动命令卡](../移动命令卡/README.md)、[移动安全目录](../../README.md)、[RED-HANDOFF](../../../../RED-HANDOFF.md)、[数据契约](../../../../项目文档/数据契约.md)。
