# Web 命令卡（第三批）

本目录收录 [RED-HANDOFF](../../../../RED-HANDOFF.md) Web 任务中新增的命令卡，覆盖请求构造、目录与参数枚举、WAF 识别、模板扫描、文件包含、Host/转发头、CRLF 注入与路径规范化。每张卡遵循统一格式：单行八字段卡头、三行命令单元（命令、条件、作用）、`预期输出与失败分支`、`对应检测观测`、`来源与许可`。

## 证据状态

- 本批 12 张卡均为 `靶场实测`：在 Kali GNU/Linux Rolling（WSL2，curl 8.22.0、ffuf 2.3.0、feroxbuster 2.13.1、wafw00f 2.4.2、nuclei v3.11.1、arjun v2.2.7、wget 1.25.0、httpie 3.2.4、PHP 8.4.27）的本地授权隔离靶场上执行并记录输出。
- 靶场包括 Flask HTTP 服务、原始 HTTP 回显服务、自签 TLS 服务与 PHP 文件包含服务，只监听回环地址；源码保存在仓库忽略目录，不提交。卡中命令统一使用 `<TARGET_IP>`、`<PORT>` 等占位符。
- 靶场命令与真实目标命令的差别主要是主机、端口、字典和响应内容；预期输出中的长度、耗时与页面文本会随目标变化。涉及外部 WAF、未安装工具或环境开关的分支在卡内单独标注。

## 命令卡索引

| 编号 | 命令卡 | 内容 |
| --- | --- | --- |
| R-WEB-04 | [curl代理与TLS.md](curl代理与TLS.md) | `--resolve`、代理请求行、`--http1.0`、限速超时、自签证书与 `--cacert` |
| R-WEB-05 | [原始HTTP报文.md](原始HTTP报文.md) | 自定义头与重复头、分块请求、`--raw` 观察分块响应 |
| R-WEB-06 | [下载与替代工具.md](下载与替代工具.md) | wget 递归限速下载、httpie GET/POST 与下载保存 |
| R-WEB-08 | [ffuf主机与参数.md](ffuf主机与参数.md) | Host 虚拟主机枚举、JSON 字段名枚举与 jq 提取 |
| R-WEB-10 | [feroxbuster.md](feroxbuster.md) | 递归扫描、状态码白名单/黑名单、JSON Lines 结果 |
| R-WEB-15 | [WAF识别.md](WAF识别.md) | wafw00f 通用检测、路径探测与请求计数 |
| R-WEB-17 | [nuclei模板.md](nuclei模板.md) | 自定义 YAML 模板、JSONL 输出与 matcher/extractor 判读 |
| R-WEB-22 | [参数枚举.md](参数枚举.md) | arjun 的 GET、POST、JSON 隐藏参数发现 |
| R-WEB-35 | [文件包含.md](文件包含.md) | PHP 本地文件包含、目录遍历、`php://filter` 与日志包含 |
| R-WEB-49 | [主机与转发头.md](主机与转发头.md) | Host、X-Forwarded-Host、Forwarded、X-Forwarded-For 回显 |
| R-WEB-52 | [CRLF注入.md](CRLF注入.md) | 响应头 CRLF 注入、双重编码与框架拒绝行为 |
| R-WEB-54 | [路径规范化.md](路径规范化.md) | 默认规范化、`--path-as-is`、双斜杠、`;` 参数与编码点段 |

## 判读要点

- 枚举类工具（ffuf、feroxbuster、arjun）都要先记录基线响应：`FUZZ` 必须放在真正变化的位置，否则所有候选会得到相同长度而误报；过滤长度或状态码后再读取 JSON 结果。
- `--resolve`、`--path-as-is`、`--globoff` 等参数会改变 curl 默认行为，原始回显与访问日志的路径/请求行差异本身就是规范化或路由结论的一部分。
- 响应头可被伪造：wafw00f 的指纹、`Server`/`CF-RAY` 等头要与原始 `curl -i` 响应交叉核对；nuclei 自定义模板应保留模板与原始响应，避免把状态码命中直接当成漏洞。
- CRLF、Host 转发头和路径规范化卡片先确认“请求是否真正到达应用并产生差异”，再延伸检查重定向、密码重置、缓存或访问控制影响；不要仅凭回显下结论。
- 文件包含卡片中的 `php://filter` 对读取源码更可靠；`data://` 依赖 `allow_url_include`，默认关闭时返回空白，日志包含需要日志可写且包含路径可控。

## 链接与来源

- 上级：[Web 操作命令卡](../README.md)
- 相关机制：[Host与重定向](../../Host与重定向/README.md)、[路径与文件包含](../../路径与文件包含/README.md)、[WAF与CRS](../../WAF与CRS/README.md)、[扫描与结果判读](../../扫描与结果判读/README.md)、[HTTP协议](../../HTTP协议/README.md)、[代理与请求解析](../../代理与请求解析/README.md)
- 同类命令卡：[curl基础.md](../curl基础.md)、[ffuf目录枚举.md](../ffuf目录枚举.md)、[nuclei基础.md](../nuclei基础.md)、[敏感文件发现.md](../敏感文件发现.md)
- 待办入口：[RED-HANDOFF.md](../../../../RED-HANDOFF.md)
- 来源与许可：项目自行补写，MIT 许可；工具版本与命令按各自 `--help` 及本地靶场实测整理，第三方工具许可以各自仓库为准。
