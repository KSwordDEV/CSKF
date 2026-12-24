# dalfox 自动 XSS 探测与结果判读（R-WEB-31）

- 服务：HTTP/Web 应用 ｜ 端口：`<PORT>` ｜ 动作：自动探测反射型与 DOM 型 XSS 并导出 JSON 结果 ｜ 工具：`dalfox`、`jq` ｜ 适用系统与版本：dalfox v3.2.4、jq 1.6+（Linux） ｜ 前提：获得授权；参数会反射或进入 DOM；扫描速率不触发目标限流 ｜ 占位符：`<TARGET_IP>`、`<PORT>`、`<OUTPUT_JSON>`、`<PARAM>`、`<AUTH_COOKIE>`、`<TARGET_URL>` ｜ 证据状态：靶场实测

## 运行扫描与提取结果

`dalfox scan "http://<TARGET_IP>:<PORT>/xss?q=test" --format json --output <OUTPUT_JSON> --silence --skip-mining --no-color --timeout 5`
条件：需要扫描明确参数的反射型/DOM 型 XSS，并把结构化结果保存到文件时使用。
作用：dalfox v3 使用 `scan` 子命令，`--format json` 输出结构化 findings，`--output` 落盘，`--silence` 减少日志，`--skip-mining` 跳过自动参数挖掘，`--no-color` 和 `--timeout` 便于自动化。
`dalfox scan "http://<TARGET_IP>:<PORT>/xss-escaped?q=test" --format json --output <OUTPUT_JSON> --silence --skip-mining --no-color --timeout 5`
条件：需要与未编码端点做对照、确认 HTML 实体化响应不会产生 findings 时使用。
作用：对已做输出编码的参数运行同一模板，预期 findings 为空，用于排除只凭反射就误报的情况。
`jq '{count:(.findings|length), findings:[.findings[]|{param,inject_type,confidence,payload,evidence}]}' <OUTPUT_JSON>`
条件：扫描完成后需要快速查看命中数量、参数、注入上下文、置信度和证据说明时使用。
作用：只保留判读字段，避免把完整 meta、请求和长 payload 直接输出到终端。
`dalfox scan "<TARGET_URL>" --headers "Cookie: <AUTH_COOKIE>" --method GET --format json --output <OUTPUT_JSON> --silence --no-color --rate-limit 10`
条件：需要测试带认证 Cookie 或需要限速的授权靶场时使用。
作用：`--headers` 注入认证头，`--method` 指定请求方法，`--rate-limit` 控制全局请求速率；该分支按 dalfox v3 帮助文档整理。

## 预期输出与失败分支

- 未编码端点的本地结果包含 `findings` 数组、`param` 为 `q`、`inject_type` 为 `inHTML`、`confidence` 为 `high`、`evidence` 为 DOM verification successful，payload 为带唯一 class 的 `<svg onload=...>`；可据此定位上下文。
- 已编码端点返回 `"findings": []`、`meta.findings_count: 0`、`target_summary.status: clean`，退出码为 0；未编码端点命中时 dalfox 可能返回非 0 退出码（本地为 1），自动化脚本应同时检查 JSON 内容而非只看退出码。
- 只反射但未进入可执行上下文、被 CSP/编码阻断、参数在 Cookie/Header/路径中但扫描未覆盖、需要交互/DOM 执行而未满足条件时都可能返回空结果；这类结果不等于“绝对不存在 XSS”。
- 目标速率限制可能产生 429/403、超时或 `failed_requests` 增加；应在授权范围内降低 `--rate-limit`、增大 `--timeout`，并避免对整个站点无边界扫描。

## 对应检测观测

- Web 日志中出现 dalfox 的探测请求、参数枚举、HTML 标签/事件属性 payload 与唯一标记 class；请求数量可能明显高于手工验证。
- 若使用 `--headers` 带上 Cookie，认证会话的访问日志会与普通匿名扫描不同；审计时应检查是否触发认证失败或会话锁定。
- WAF/反向代理可记录 `<script>`、`<svg onload>`、事件属性、`javascript:` 等关键字和突发速率；前端监控或 CSP 报告可能出现被拦截的脚本执行尝试。

## 来源与许可

- 项目自行补写，MIT 许可；在 Kali GNU/Linux Rolling（WSL2）本地授权隔离靶场用 dalfox v3.2.4 实测未编码与 HTML 编码端点及 JSON 提取；`--headers`/`--method`/`--rate-limit` 参数按 `dalfox scan --help` 核对；dalfox 为 MIT 许可（以项目仓库为准），相关机制见 [XSS与输出编码](../../XSS与输出编码/README.md)。
