# Suricata 配置模板与内置协议事件规则拆解

对应归档原文：
- [`../上游原文/suricata/suricata.yaml.in`](../上游原文/suricata/suricata.yaml.in)（2,494 行，提交 `1699232e2e7565f30823dbc2964ce0639dc382a1`）
- [`../上游原文/suricata/http-events.rules`](../上游原文/suricata/http-events.rules)（103 行，同提交）
- [`../上游原文/suricata/tls-events.rules`](../上游原文/suricata/tls-events.rules)（40 行，同提交）
- [`../上游原文/suricata/dns-events.rules`](../上游原文/suricata/dns-events.rules)（同提交）

## 1. `suricata.yaml.in` 关键配置锚点

- **L100 `- eve-log:`**：定义统一 JSON 日志输出入口。生产部署通常将 `filetype` 设为 `regular` 交由 Filebeat/Vector 采集，并按需开启子类型：
  - **L164 `community-id: false`**：默认关闭！如需与 Zeek 日志按流关联，**必须显式改为 `true`**，否则 `eve.json` 中不会输出 `community_id` 字段。
  - **L258 `- http:`**、**L266 `- dns:`**、**L292 `- tls:`**：分别控制是否将 HTTP/DNS/TLS 协议元数据写入 `eve.json`；开启 `extended: yes` 可补充主机名、响应头、证书摘要等关键调查字段，但会增加日志体积。
- **L946 `app-layer:` 与 L948 `protocols:`**：控制应用层协议解析引擎。
  - **L973 `tls:`**：控制 TLS 握手与证书解析（包含 `encryption-handling` 策略：默认 `bypass` 在握手完成后跳过后续加密载荷的无效检测以节省 CPU）。
  - **L1133 `dns:`**：同时覆盖 UDP 与 TCP DNS 解析，需注意配置事务数上限防止 DNS 洪泛耗尽状态内存。
  - **L1142 `http:`**：基于 `libhtp` 解析 HTTP/1.x，内置针对 Apache/IIS/Nginx 等不同服务端解析差异的 `personality` 规范化配置，对抗 HTTP 请求走私与路径混淆。
- **L1720 `# stream:`**：TCP 流跟踪与重组参数区（如 `memcap`、`midstream`、`reassembly.depth`）。若旁路存在非对称路由或抓包滞后，需权衡是否开启 `midstream`（允许从非 SYN 包建立流状态，但会降低状态校验严格度）。

## 2. 内置协议异常规则拆解（`http-events.rules` / `tls-events.rules` / `dns-events.rules`）

这类官方内置规则不依赖具体恶意软件特征，而是直接捕获协议解析器在解码过程中发现的**协议违规与畸形报文**——往往对应扫描器、粗糙的自定义 C2 协议栈或协议走私尝试：

- **`http-events.rules` L9–L11**：
  - `sid:2221000` 匹配 `app-layer-event:http.unknown_error`，并在同一条规则中通过 `flowint:http.anomaly.count,+,1` 对当前流的异常次数加 1。
  - L10（gzip 解压失败）与 L11（HTTP 请求头缺失冒号）同样采用 `flow:established` + `app-layer-event` + `flowint` 组合，便于后续关联规则按“单流异常计数超阈值”统一升级告警，减少单次畸形浏览器包的噪声。
- **`tls-events.rules` L9–L11**：
  - `sid:2230000`（L9 `tls.invalid_ssl2_header`）、L10（`tls.invalid_tls_header`）、L11（`tls.invalid_record_version`）直接检测伪装在 443 端口上的非标准二进制协议或手工构造的畸形 TLS 握手，常用于发现自研加密隧道。
- **`dns-events.rules`**：捕获 DNS 报文截断、压缩指针循环、未请求响应等异常结构，是识别低质量 DNS 隧道实现或缓存投毒尝试的重要补充信号。
