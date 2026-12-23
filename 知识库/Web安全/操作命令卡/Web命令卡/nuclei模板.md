# nuclei 自定义模板运行与结果提取（R-WEB-17）

- 服务：HTTP 服务 ｜ 端口：`<PORT>` ｜ 动作：运行自定义 YAML 模板匹配响应并导出命中结果 ｜ 工具：`nuclei`、`jq` ｜ 适用系统与版本：nuclei v3.11.1、jq 1.6+（Linux） ｜ 前提：获得授权；准备包含 `id`、`info`、`http` 请求与 matcher 的模板文件 ｜ 占位符：`<TARGET_IP>`、`<PORT>`、`<TEMPLATE_FILE>`、`<OUTPUT_JSONL>` ｜ 证据状态：靶场实测

## 运行模板与精简输出

`nuclei -u http://<TARGET_IP>:<PORT> -t <TEMPLATE_FILE> -jsonl -nc -duc -silent -o <OUTPUT_JSONL>`
条件：需要执行自定义 YAML 模板并把命中保存为 JSONL 时使用。
作用：`-t` 指定模板，`-jsonl` 每条命中输出一行 JSON，`-nc` 关闭颜色，`-duc` 关闭更新检查，`-silent` 静默冗余输出，`-o` 写入结果文件。
`jq -c '{id:."template-id",url:."matched-at",extracted:."extracted-results"}' <OUTPUT_JSONL>`
条件：需要从 nuclei JSONL 中提取模板 ID、命中 URL 和提取值时使用。
作用：避开 `template-encoded` 等大字段，只保留判读所需三列。

## 模板命中结构

`jq -c 'select(."matcher-status"==true) | {id:."template-id",url:."matched-at",status:."matcher-status"}' <OUTPUT_JSONL>`
条件：需要在多条结果中只保留 matcher 状态为 true 的命中时使用。
作用：按 `matcher-status` 过滤，确认模板的逻辑条件（status、header word、body DSL 等）全部满足。

## 预期输出与失败分支

- 命中时 JSONL 含 `template-id`、`info`（name/severity/tags）、`matched-at`、`matcher-status: true`、`extracted-results`、`request`、`response` 等字段；本地实验模板匹配健康检查路径，`extracted-results` 为响应中提取的标记字符串，并记录命中 URL。
- 模板未命中时 `<OUTPUT_JSONL>` 为空文件（0 字节），终端无命中输出；缺模板路径或模板无效时输出 `[FTL] Could not run nuclei: no templates provided for scan`。
- 自定义模板通常使用 `matchers-condition: and` 组合状态码、响应头 word 与 body DSL，并可用 regex extractor 提取标记；应先用 `curl -i` 确认目标响应满足全部条件，避免仅凭状态码误报。
- `-jsonl` 会包含 base64 的 `template-encoded` 与完整 request/response，结果文件可能较大；用 `-o` 落盘后再用 `jq` 取字段，避免直接把整行输出到终端。

## 对应检测观测

- 目标访问日志中 nuclei 的请求序列（模板路径、User-Agent 与并发请求）、`matched-at` 对应的路径访问以及响应长度变化。
- 模板内包含的 header/body/DSL 匹配会产生明确的探测请求，可与 [nuclei基础](../nuclei基础.md) 的内置模板扫描区分；`-duc` 只关闭更新检查，不关闭模板请求。
- WAF/反向代理日志可按 User-Agent、请求路径和突发速率关联；自定义模板命中时，应保留模板与响应原文用于复核，见 [扫描与结果判读](../../扫描与结果判读/README.md)。

## 来源与许可

- 项目自行补写，MIT 许可；命令在 nuclei v3.11.1（Kali GNU/Linux Rolling，WSL2）的本地授权靶场实测，参数以 `nuclei -h` 核对；nuclei 为 MIT 许可，jq 为 MIT 许可（以仓库为准）。
