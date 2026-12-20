# ROADtools roadlib 设备码实现对照（Entra ID 端点）

本文对库内 [auth.py](../上游原文/ROADtools/roadlib/roadtools/roadlib/auth.py) 第 271–378 行做逐段中文注释，并把它与 RFC 8628、MSAL Python 的表现并排对照。原文未改动；该实现用于 Entra ID 的 v1 `/oauth2/devicecode` 与 v2 `/oauth2/v2.0/devicecode` 端点。

## 1. 入口与 v1/v2 分支

| 行号 | 方法/语句 | 作用 |
| --- | --- | --- |
| 271–276 | `authenticate_device_code` 只 `return self.authenticate_device_code_native()` | 默认入口走 v1 原生实现，不读取参数决定版本；v2 方法需要显式调用 `authenticate_device_code_native_v2`。 |
| 278–296 | v1 `authenticate_device_code_native(additionaldata=None, returnreply=False)`；先 `get_authority_url()`，构造 `data = {client_id, resource}`，可选 `scope`，合并 `additionaldata`，存在 `has_force_mfa()` 时加 `amr_values='ngcmfa'`，POST `/oauth2/devicecode` | v1 设备授权请求；`additionaldata` 的最后 merge 可以覆盖前面的键。`resource` 来自 `self.resource_uri`。 |
| 297–301 | 非 200 抛 `AuthenticationException(res.text)`；解析 JSON，打印 `message`，取 `interval=float(...)`、`device_code=...` | `message` 通常是给用户的提示文本（可能含 user_code 和验证 URL），这里直接打印到标准输出，不是结构化日志。`interval` 未缺省保护，响应缺少该字段会抛 `KeyError`。 |
| 303–307 | 轮询体固定为 `client_id`、`grant_type=urn:ietf:params:oauth:grant-type:device_code`、`code=device_code` | token 请求用 `code` 字段，而不是 RFC 8628 的 `device_code` 字段；这与同目录 MSAL 默认发 `device_code` 不同。 |
| 308–323 | `while True`：先 `time.sleep(interval)`，POST `/oauth2/token`，非 200 按错误码分支；200 则 break | 首次轮询前先完整等待一个 interval；循环内没有独立的最大时长/次数。 |
| 312–321 | 非 200 时：`authorization_pending` 继续；`expired_token` 或 `code_expired` 抛“The code has expired.”；`authorization_declined` 抛“The user declined the sign-in.”；其他错误抛 `AuthenticationException(res.text)` | 这里用 Entra 的 `authorization_declined`，而非 RFC 8628 的 `access_denied`。没有 `slow_down` 分支，也没有对非 JSON 错误响应的防御。 |
| 324–327 | `returnreply` 为真返回原始 dict；否则 `self.tokendata = self.tokenreply_to_tokendata(tokenreply)` 并返回 | 返回原始回复时可绕过本地 token 存储；默认路径更新实例的 `tokendata`。 |

v2 方法（第 329–378 行）与 v1 结构的差异：

| 行号 | 语句 | 解释 |
| --- | --- | --- |
| 334–344 | `data={client_id, scope}`，合并 `additionaldata`；`use_cae` 时调用 `set_cae()`；`claims` 存在时 `data['claims'] = json.dumps(self.claims)` | v2 用 `scope` 取代 v1 的 `resource`；CAE 与 claims challenge 在设备授权请求阶段就带入。 |
| 345–352 | POST `/oauth2/v2.0/devicecode`；非 200 抛异常；解析 JSON、打印 `message`、取 interval 和 device_code | 与 v1 相同的输出约定；端点不同。 |
| 354–358 | 轮询体仍使用 `code=device_code` 而非 `device_code` | 两个版本都沿用同一字段名写法。 |
| 359–378 | 先睡 `interval` 再 POST `/oauth2/v2.0/token`；错误码与 v1 相同 | 仍只处理 `authorization_pending`、`expired_token`、`code_expired`、`authorization_declined`，不处理 `slow_down`。 |

## 2. 与 RFC 8628/MSAL 的实现差异

| 关注点 | RFC 8628 | ROADtools roadlib | MSAL Python（见 [02 注释](02-Microsoft-MSAL设备码流程函数注释.md)） |
| --- | --- | --- | --- |
| 授权请求参数 | `client_id`、`scope` | v1 `resource`（可选 scope）；v2 `scope`；两者都可被 `additionaldata` 覆盖 | `client_id`、`scope`，可合 `claims` |
| token 请求字段 | `device_code` | 两版都用 `code` | 默认 `device_code`；应用包装层额外加 `code` 做兼容（application.py 第 2766–2769 行） |
| 首次轮询时机 | 新请求前至少等 interval，默认 5 秒 | 先 `time.sleep(interval)` 再发 | 立即发一次，再在 pending 后睡 interval |
| `slow_down` | 必须对本次及后续请求增加 5 秒 | 未处理，回落到通用异常 | 处理，给 flow 的 `interval` 增加 5 |
| 用户拒绝错误名 | `access_denied` | `authorization_declined` | 非可重试，原样返回（可接受服务器实际错误名） |
| 过期错误名 | `expired_token` | 同时接受 `expired_token`、`code_expired` | 非可重试，返回调用方 |
| 缺少 `interval` | 必须用默认 5 秒 | 直接 `responsedata['interval']`，缺字段异常 | 缺省 5 秒 |
| 提前调用单次轮询 | 不允许超过频率 | 不暴露单次轮询，只有内部循环 | 单次函数仅警告 `too soon` 仍可能发请求 |
| 轮询退出条件 | 用户完成/拒绝/过期/其他错误，超时需退避 | 无本地 deadline；依赖服务器返回非 pending | 默认按响应 `expires_at` 退出 |

注：`slow_down` 是否在 Entra 端点出现、token 请求的 `code` 字段能在哪个 API 版本被接受，属于服务端兼容行为；本专题只读源码，没有发送过请求验证。这里判断的是本地代码有哪些处理分支。

## 3. 控制流对照（阅读性伪代码）

```text
ROADtools v1/v2:
  resp ← POST devicecode {client_id, resource|scope, [claims]}
  if status != 200: raise
  interval ← float(resp.interval); dc ← resp.device_code
  loop:
    sleep(interval)                          # 第一次也睡
    r ← POST token {client_id, grant_type=device_code, code=dc}
    if r.status != 200:
      if r.error == authorization_pending: continue
      if r.error in {expired_token, code_expired}: raise
      if r.error == authorization_declined: raise
      raise other
    break
  return r or store(tokenreply_to_tokendata(r))
```

这段伪代码是为了阅读重写，不是可执行代码；没有加入原文不存在的错误处理。

## 4. 阅读结论与边界

- **针对 Entra 的兼容写法**：`resource`/v1 端点与 `scope`/v2 端点并存，`authorization_declined`、`code_expired` 等命名也体现 Entra 服务行为；不能把这段代码当作 RFC 8628 参考实现。
- **`additionaldata` 合并顺序**：它在默认字段之后展开，能覆盖 `client_id`、`resource`/`scope`；调用方若传入，应检查实际发包内容。
- **对检测/观测的影响**：授权请求可用 `resource`（v1）或 `scope`（v2），token 轮询用 `code`；如果只按 `device_code` 参数或只按 v2 路径检索，会漏掉这个公开工具的发包形态。这是基于源码的预期检测点，未在真实 Entra 租户验证。
- **异常路径**：响应非 JSON 或缺少 `error` 键时，访问 `tokenreply['error']` 可能抛出 Python 异常而不是 `AuthenticationException`；轮询遇到 `slow_down` 会退出并抛出原响应文本。

## 出处、版本、取得时间与许可

- 来源：dirkjanm/ROADtools 仓库，固定提交 `4932c3fa3e52a15f8c81d7dfeef9e04b6690452c`（roadlib 1.7.0）。
- 库内路径：[auth.py](../上游原文/ROADtools/roadlib/roadtools/roadlib/auth.py)；上游许可：MIT，`上游原文/ROADtools/LICENSE`。取得日期 2026-12-20。
- 阅读范围：`roadlib/roadtools/roadlib/auth.py` 第 271–378 行；未执行该库。
