# MSAL Python 设备码流程函数注释

本文对库内 MSAL Python 快照中与设备码流程直接相关的函数做逐函数中文注释，代码未改动。行号分别对应 [oauth2.py](../上游原文/msal-python/msal/oauth2cli/oauth2.py) 与 [application.py](../上游原文/msal-python/msal/application.py)。代码片段只摘录讨论所需的最小部分。

## 1. 流程分层与常量

`oauth2cli/oauth2.py` 第 347–359 行的 `Client` 类定义设备码常量：

```python
DEVICE_FLOW = {  # lines 352-355
    "GRANT_TYPE": "urn:ietf:params:oauth:grant-type:device_code",
    "DEVICE_CODE": "device_code",
    }
DEVICE_FLOW_RETRIABLE_ERRORS = ("authorization_pending", "slow_down")  # line 356
```

- `GRANT_TYPE` 对应 RFC 8628 第 3.4 节要求的扩展授权类型。
- `DEVICE_FLOW_RETRIABLE_ERRORS` 决定轮询是否继续：`authorization_pending` 与 `slow_down` 都继续，其余错误返回调用方（第 356 行、第 444–445 行）。这与 RFC 8628 第 3.5 节一致，但把“增加 5 秒”从错误名中剥离，放到 `_obtain_token_by_device_flow` 的专门分支。

`Client` 是协议层；`application.py` 的 `PublicClientApplication` 包装器再叠加 Entra 的 claims、客户端能力和 telemetry。样例 `sample/device_flow_sample.py` 只是调用示例，不改变库协议行为。

## 2. `Client.initiate_device_flow`（oauth2.py 第 362–391 行）

函数参数为 `scope=None, *, data=None, **kwargs`。逐行说明：

| 行号 | 代码/条件 | 作用 | 注意点 |
| --- | --- | --- | --- |
| 377–379 | `DAE = "device_authorization_endpoint"`；若配置中不存在则抛 `ValueError` | 设备码端点必须由 `Client` 配置提供 | 使用前先核对 `configuration` 是否来自授权服务器的 metadata 或手工配置；错误提示是配置错误而非协议错误。 |
| 380–382 | `_data = {"client_id": ..., "scope": self._stringify(scope or [])}`；若 `data` 是 dict 则 `_data.update(data)` | 构造表单数据 | 传进来的 `data` 可以覆盖 `client_id`/scope；这是扩展点，也意味着调用方需要为覆盖负责。 |
| 383–386 | 向 `configuration[DAE]` POST，合并 `default_headers`、调用方 headers 与 kwargs | 发设备授权请求 | 没有内建重试或用户提示；调用方负责触发时机（RFC 8628 第 3.1 节建议由用户触发）。 |
| 387–390 | 解析 JSON；`interval` 转 int，缺省 5；`expires_in` 转 int，缺省 1800；计算 `expires_at = time.time() + expires_in` | 规范化响应并建立本地过期时间 | 缺省的 1800/5 是此客户端的默认，不代表服务端一定如此；`expires_at` 是本地的，受本机时钟偏移影响。 |

返回的 flow 是普通 dict，轮询函数会直接修改它。调用方保存它便可在后续重复使用或在异步回调中控制。

## 3. `Client._obtain_token_by_device_flow`（oauth2.py 第 393–411 行）

该函数执行单次 token 轮询并将结果原样返回；是否继续由外层循环决定。

| 行号 | 逻辑 | 说明 |
| --- | --- | --- |
| 396–399 | `now = time.time()`；若 `latest_attempt_at + interval - skew > now` 则仅 `warnings.warn(...)` | 它计算“上一次尝试时间 + interval”，提前调用时不睡眠，只警告 `Attempted too soon...`，随后仍可能发请求 |
| 400–404 | 复制 kwargs 中的 `data`，注入 `client_id` 与 `device_code=flow["device_code"]` | 轮询请求体来自 flow 的当前值 |
| 405–406 | 调用 `self._obtain_token(GRANT_TYPE, data=data, **kwargs)` | 委托给通用 token 获取逻辑；该层不在本文展开 |
| 407–409 | 若响应 `error == "slow_down"`，`flow["interval"] = flow.get("interval", 5) + 5` | 对 RFC 8628 `slow_down` 的实现：每遇到一次新增 5 秒；注意若调用方在同一 flow 上不断重试，这个增量会保留 |
| 410 | `flow["latest_attempt_at"] = now` | 记录本次尝试时间，供下一轮提前调用检查 |
| 411 | `return result` | 不再判断其他错误；由 `obtain_token_by_device_flow` 决定重试/退出 |

此函数的一个重要细节是：**“too soon” 只是警告而非阻塞**。如果调用方直接反复调用这个单次函数，它可能制造超出服务器期望的轮询频率；应使用下一节的循环或自行遵守 `interval`。这是代码阅读结论，不是对服务器的实测。

## 4. `Client.obtain_token_by_device_flow`（oauth2.py 第 413–449 行）

```python
while True:
    result = self._obtain_token_by_device_flow(flow, **kwargs)   # 442-443
    if result.get("error") not in self.DEVICE_FLOW_RETRIABLE_ERRORS:
        return result                                               # 444-445
    for i in range(flow.get("interval", 5)):                      # 446-449
        if exit_condition(flow):
            return result
        time.sleep(1)
```

- 首次调用立即发起一次 token 请求，在收到可重试错误后才按 `interval` 逐秒睡眠。RFC 8628 第 3.5 节要求“每次新请求前至少等待 interval（无 interval 时 5 秒）”，并对 `slow_down` 增加等待；`initiate_device_flow` 返回后立刻发第一次请求是否会被服务器判定过快，要看服务器的实际行为，不能从该库默认直接推断。这是基于规范文本和代码时序的预期推理，本专题未发请求验证。
- `exit_condition` 默认是 `flow.get("expires_at", 0) < time.time()`（第 415 行），所以到 `expires_at` 后返回最后一次结果而不是抛异常显得合理；调用方必须检查返回 dict 是否含 `access_token` 或含 `error`。
- 循环把 `interval` 拆成每秒一次，每秒检查退出条件，使长时间睡眠可以响应 deadline；它并没有为每轮重新计算 `expires_at`，过期后不会无限等待。
- 如果 `slow_down` 出现，内部 `_obtain_token_by_device_flow` 已将 `interval` 增加 5，下一轮 sleep 使用新值；外层不会再次加。

## 5. 应用层包装函数（application.py 第 2720–2778 行）

### 5.1 `PublicClientApplication.initiate_device_flow`（第 2720–2739 行）

- 第 2731 行生成 correlation id；2732–2737 行用 `_decorate_scope` 处理 scopes，传入 correlation header，并调用底层 `initiate_device_flow`。
- 第 2735–2736 行合并 `claims_challenge` 与 `_client_capabilities` 后通过 `data["claims"]` 发送。若资源服务器通过 `WWW-Authenticate` 发出 claims challenge（例如要求更严格认证/CAE），这里把挑战带入下一次设备授权请求。
- 第 2738 行把 correlation id 写入返回的 flow，后续 `acquire_token_by_device_flow` 用它生成 telemetry。

### 5.2 `PublicClientApplication.acquire_token_by_device_flow`（第 2741–2778 行）

- 2760–2762 行构造 telemetry context，correlation id 来自 flow。
- 2763–2774 行调用底层 `obtain_token_by_device_flow`，请求数据合并了 claims，并额外加入 `code=flow["device_code"]`。注释写明这是 2018-10-04 的过渡期兼容：服务当时似乎同时需要 `code` 和 `device_code`，因此同时发送两者（第 2766–2769 行）。
- 2775–2777 行在响应含 `access_token` 时把 `_TOKEN_SOURCE` 标记为 `_TOKEN_SOURCE_IDP`，并更新 telemetry。
- 函数 docstring 说明可以通过把 `flow["expires_at"]` 改为 0 来中止轮询（第 2747–2753 行）。

## 6. 与 RFC/Entra 文档的对照表

| 项目 | RFC 8628 | MSAL 代码行为 | Entra 文档 |
| --- | --- | --- | --- |
| pending 错误 | `authorization_pending` | `DEVICE_FLOW_RETRIABLE_ERRORS` 包含该错误（oauth2.py 第 356 行） | `/v2.0/token` 返回 `authorization_pending` 时按 interval 重试（v2-oauth2-device-code.md 第 87–92 行） |
| 过快递交 | `slow_down`，interval 增加 5 秒 | 每次收到 `slow_down` 就给 flow interval 加 5（oauth2.py 第 407–409 行） | Entra 文档错误表未列 `slow_down`；实现需兼容通用 RFC 字段 |
| 用户拒绝 | `access_denied` | 不在可重试列表，返回给调用方 | Entra 文档用 `authorization_declined`（第 87–92 行） |
| token 参数名 | `device_code` | `DEVICE_FLOW["DEVICE_CODE"]` 发 `device_code`，应用包装另兼容发 `code`（application.py 第 2766–2769 行） | 文档请求体用 `device_code`（第 70–81 行） |
| 首次 token 请求时机 | 新请求前至少等待 interval | 初始立即请求；提前调用单次函数仅警告 | 文档描述“在用户认证期间持续轮询”，未给出首次请求时间规范 |

## 7. 读源码时的可复用结论

1. **用 `interval` 和 `slow_down` 控制轮询**：客户端必须支持错误码分支，不应写死 `sleep(5)`；MSAL 的实现可作为结构参考。
2. **成功响应要检查字段**：设备码成功响应并不保证每次都返回所有令牌；`access_token`、`id_token`、`refresh_token` 取决于请求的 scope（Entra 文档第 114–116 行）。调用方要检查 `access_token` 及业务所需字段。
3. **claims challenge 是动态的**：设备码流程也可以带 `claims`，用于资源侧要求额外认证；在检测中，带有 claims 的令牌请求不是异常的充分条件。
4. **不要照搬兼容参数**：同时发送 `device_code` 与 `code` 是 Entra 兼容实现，不是 RFC 8628 通用规范；对其他授权服务器需核对协议。

## 出处、版本、取得时间与许可

- 来源：AzureAD/microsoft-authentication-library-for-python，固定提交 `58efb896bd5d332d0afc5c74230a1682187a4087`（MSAL Python 1.40.0 发布相关提交）。
- 库内目录：`上游原文/msal-python/`；许可：MIT，`上游原文/msal-python/LICENSE` 已保留。取得日期 2026-12-20。
- 本文仅为逐函数阅读注释，未编译、导入或执行库代码。
