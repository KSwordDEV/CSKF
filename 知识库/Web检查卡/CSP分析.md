# CSP 策略分析

适用系统与版本：任意 HTTP(S) 站点与浏览器端 CSP Level 2/3；检查工具 `curl` 7.x–8.x、`python3` 3.8+ ｜ 权限与前提：仅对已授权目标发起只读请求，能访问目标 URL，无需登录或使用已授权的测试会话；不向生产报告端点批量灌入报告 ｜ 完整命令：见「完整命令」 ｜ 预期输出或字段样例：见「预期输出或字段样例」 ｜ 失败或空结果判据：见「失败或空结果判据」 ｜ 对应事件与日志字段：CSP 违规报告端点（`document-uri`、`violated-directive`、`blocked-uri`、`source-file`、`line-number`、`script-sample`）、Web 访问日志状态码与响应头、浏览器控制台 ｜ 来源与许可：见「来源与许可」 ｜ 证据状态：文档核对

## 适用系统与版本

- 服务端：任意返回 `Content-Security-Policy` 或 `Content-Security-Policy-Report-Only` 响应头的 Web 服务、反向代理、CDN 或应用框架中间件。
- 浏览器：支持 CSP Level 2/3 的 Chrome、Edge、Firefox、Safari 主流版本；`report-to` 与 `Reporting-Endpoints` 的浏览器覆盖有限，以目标浏览器版本实测为准。
- 工具：`curl` 7.x–8.x（`-D`、`-G`、`-L`、`--data-urlencode`）、`python3` 3.8+ 标准库；不需要额外依赖。

## 权限与前提

- 只对已获得书面授权的站点或隔离靶场执行；检查命令只发 GET 请求并读取响应头。
- 能解析 `<TARGET_HOST>` 并直连或经授权代理访问；如需检查登录后页面的 CSP，使用授权的测试账户 Cookie。
- 需要核对报告端点时只读取配置与已有报告，不在生产端点注入伪造报告；验证报告链路须在隔离环境进行。
- 多个 CSP 响应头按交集生效，检查时必须保留全部响应头，不能只取第一条。

## 完整命令

抓取并解析响应中的全部 CSP 头（含仅报告模式），对常见风险指令输出判据。

```bash
# 1) 抓取响应头：-D - 把响应头写到标准输出，-o /dev/null 丢弃正文，-L 跟随重定向
#    重定向会产生多个 HTTP 响应块，脚本取最后一个 2xx/3xx 最终响应块
curl -sS -L -D headers.txt -o /dev/null "https://<TARGET_HOST>/"

# 2) 解析全部 CSP 策略并标记风险指令
python3 - <<'PY'
import re

raw = open("headers.txt", "r", encoding="utf-8", errors="replace").read()
blocks = [b for b in re.split(r"\r?\n\r?\n", raw) if b.strip()]
# 只保留 HTTP 响应块，取最后一个响应（跟随重定向后的页面）
resp = [b for b in blocks if b.lstrip().upper().startswith("HTTP/")][-1]
headers = resp.splitlines()[1:]

policies = []
for line in headers:
    if ":" not in line:
        continue
    name, value = line.split(":", 1)
    name = name.strip().lower()
    if name in ("content-security-policy", "content-security-policy-report-only"):
        # 一个响应头可含多个以逗号分隔的策略；逐个策略解析
        policies.append((name, value.strip()))

if not policies:
    print("NO_CSP_HEADER")
    raise SystemExit(0)

for name, value in policies:
    for policy in value.split(","):
        policy = policy.strip()
        if not policy:
            continue
        mode = "enforced" if name == "content-security-policy" else "report-only"
        print(f"== {mode} ==")
        print(policy)
        directives = {}
        for part in policy.split(";"):
            tokens = part.strip().split()
            if tokens:
                directives[tokens[0].lower()] = tokens[1:]
        # 逐项判据：缺失或宽松时给出提示，不替代人工确认业务是否需要
        if "default-src" not in directives:
            print("[WARN] 缺少 default-src，未列出的资源类型不受限")
        for d in ("object-src", "base-uri", "frame-ancestors", "form-action"):
            if d not in directives and not (d == "object-src" and "default-src" in directives and directives["default-src"] == ["'none'"]):
                print(f"[WARN] 缺少 {d}")
        for d, vals in directives.items():
            low = [v.lower() for v in vals]
            if "'unsafe-inline'" in low:
                print(f"[FAIL] {d} 允许 'unsafe-inline'")
            if "'unsafe-eval'" in low:
                print(f"[FAIL] {d} 允许 'unsafe-eval'")
            if "*" in low or any(v in ("http:", "https:") for v in low):
                print(f"[WARN] {d} 含通配或宽泛协议源：{' '.join(vals)}")
            if d in ("script-src", "script-src-elem") and any(
                v.startswith("'nonce-") or v.startswith("'sha256-") or v.startswith("'sha384-") or v.startswith("'sha512-")
                for v in low
            ):
                print(f"[INFO] {d} 使用 nonce/hash")
PY
```

补充检查：页面内 `<meta http-equiv="Content-Security-Policy">` 声明的策略无法通过响应头发现，且不支持 `frame-ancestors`、`report-uri` 等指令，需要单独读取 HTML。

```bash
curl -sS "https://<TARGET_HOST>/" -o page.html
grep -inE '<meta[^>]+http-equiv=["'"'"']?Content-Security-Policy' page.html || true
grep -iE '^(reporting-endpoints|report-to|content-security-policy)' headers.txt || true
```

## 预期输出或字段样例

```text
== enforced ==
default-src 'self'; script-src 'nonce-<NONCE>' 'strict-dynamic'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'; report-uri /csp-report
[INFO] script-src 使用 nonce/hash

== report-only ==
default-src 'self'; img-src https://<CDN_HOST>
[WARN] 缺少 object-src
```

- 合规样例通常具备 `default-src`（或完整资源指令）、`object-src 'none'`、`base-uri`、`frame-ancestors`、`form-action`，脚本指令使用 nonce/hash 或严格白名单，并设置 `report-uri`/`report-to`。
- 报告字段（CSP3 报告 JSON）：`document-uri`、`referrer`、`violated-directive`、`effective-directive`、`original-policy`、`blocked-uri`、`source-file`、`line-number`、`column-number`、`status-code`、`script-sample`（可能被截断）。

## 失败或空结果判据

- 输出 `NO_CSP_HEADER`：站点未配置 CSP；先确认是否由 WAF/CDN 注入、是否仅在错误页或部分路径返回，再按站点入口页逐路径检查。
- `curl` 退出码 6/7/28：DNS 解析失败、连接被拒或超时，核对 `<TARGET_HOST>`、端口、网络与代理配置，不视为站点缺陷。
- 只有 `report-only` 头：浏览器只上报不拦截；应区分“仅监控”和“已执行”，不能按已防护结论记录。
- 多个 CSP 头或单头逗号分隔多个策略：所有策略同时生效，取更严格交集；任一策略含 `'unsafe-inline'` 时应按该资源类型实际放行情况人工确认是否被 nonce 覆盖。
- 仅在 `<meta>` 声明：`frame-ancestors`、`report-uri`、`sandbox` 等指令无效，且策略对早于该 meta 加载的资源不生效。
- `report-to` 已配置但缺少 `Reporting-Endpoints` 响应头或端点返回 4xx/5xx：报告链路未验证成功，检查端点鉴权、CORS 预检和 HTTPS。
- 报告端点收到大量 `blocked-uri: data` 或浏览器扩展来源：多为扩展或内联 data URI 噪声，先按 `effective-directive` 与 `source-file` 归类，再决定是否调整策略。
- `'strict-dynamic'` 出现时白名单源在支持该指令的浏览器中被忽略，需确认旧浏览器回退策略符合预期。

## 对应事件与日志字段

- CSP 违规报告：由 `report-uri` 或 `report-to` 指向的端点接收，常见字段 `document-uri`、`violated-directive`、`effective-directive`、`blocked-uri`、`source-file`、`line-number`、`status-code`、`script-sample`；浏览器控制台同样显示违规来源。
- Web 访问日志：`status`、`uri`、`user_agent`、`referer`、`response_size`；报告端点请求通常为 `POST`，状态码 204/200/4xx/5xx。
- 反向代理/CDN 日志：记录原始 `Content-Security-Policy` 与响应状态，确认边缘是否改写或剥离该头。
- 浏览器端无统一事件 ID；若使用浏览器管理策略或 EDR 浏览器扩展，以产品自身日志字段为准。

## 来源与许可

- 来源：MDN Web Docs，`Content-Security-Policy` 及指令页面，`https://developer.mozilla.org/en-US/docs/Web/HTTP/Headers/Content-Security-Policy`；版本：在线文档，取得时间 2026-12-24；许可：MDN 文档 CC BY-SA 2.5。
- 来源：W3C，Content Security Policy Level 2/3，`https://www.w3.org/TR/CSP2/`、`https://www.w3.org/TR/CSP3/`；版本：W3C 推荐/工作草案，取得时间 2026-12-24；许可：W3C 文档许可（引用核对）。
- 来源：OWASP Web Security Testing Guide，WSTG-CONF-10「Content Security Policy」与 WSTG-CONF-12「Additional Browser Security Controls」，`https://owasp.org/www-project-web-security-testing-guide/`；版本：WSTG v4.2（以官网当前发布版为准），取得时间 2026-12-24；许可：CC BY-SA 4.0。
- 来源：OWASP Cheat Sheet Series，「Content Security Policy Cheat Sheet」，`https://cheatsheetseries.owasp.org/cheatsheets/Content_Security_Policy_Cheat_Sheet.html`；版本：在线文档，取得时间 2026-12-24；许可：CC BY-SA 4.0。
- 本卡命令与判据为项目补写，按 MIT 许可；仅适用于已授权的站点检查与隔离靶场，不替代浏览器兼容性实测。相关机制可参考库内 [Web 安全目录](../Web安全/README.md) 与 [XSS 与输出编码](../Web安全/XSS与输出编码/README.md)。

证据状态：文档核对
