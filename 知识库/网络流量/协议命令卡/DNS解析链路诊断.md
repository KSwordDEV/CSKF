# DNS 解析链路诊断（R-KALI-684）

- 服务：DNS 逐跳解析链追踪、批量查询诊断与断点续扫 ｜ 端口：53/udp、53/tcp（解析器与权威服务器） ｜ 动作：追踪迭代解析链、控制重试/超时、使用系统 hosts 与原始响应、续扫中断列表 ｜ 工具：`dnsx`（v1.3.1） ｜ 适用系统与版本：Linux x86-64；dnsx v1.3.1（tag `v1.3.1`，提交 `01e315f2`） ｜ 前提：仅对书面授权域名/解析器查询；`-trace` 会从根/TLD 逐跳查询并产生外部流量；`-resume` 依赖当前目录 `resume.cfg` 且输入顺序一致 ｜ 占位符：`<SUB_LIST>`、`<OUT_FILE>` ｜ 证据状态：文档核对

## 逐跳解析链

`dnsx -l <SUB_LIST> -trace -trace-max-recursion 10 -json -silent`
条件：授权范围内需要观察域名从根/TLD、NS 到权威服务器的逐跳解析过程时使用；`-trace` 会产生额外外部查询，需确认出站与授权。
作用：`-trace` 对每个输入执行迭代追踪，`-trace-max-recursion 10` 限制跳数，`-json` 在结果的 `trace.chain[]` 中保留每跳的 `host`/`resolver`/记录/`status_code`；纯文本输出主要显示解析结果，不展示完整链路。

## 重试、超时与 hosts 诊断

`dnsx -l <SUB_LIST> -retry 3 -timeout 5s -hf -raw -stats -silent`
条件：批量解析出现超时、丢包或本地 hosts 干扰，需要区分重试、系统 hosts 与真实 DNS 响应时使用；`-raw` 输出原始报文，量较大。
作用：`-retry 3` 至少 1 次重试，`-timeout 5s` 单次查询超时（用带单位 duration），`-hf` 启用系统 hosts 文件（命中项带 `hosts_file` 标记），`-raw`（等价 `-debug`）显示原始 DNS 响应，`-stats` 输出运行统计；`-silent` 只保留结果行。

## 中断续扫

`dnsx -l <SUB_LIST> -resume -silent -o <OUT_FILE>`
条件：上次扫描被 Ctrl-C 中断、`resume.cfg` 仍保留且需要从记录位置继续时使用；必须使用同一 `<SUB_LIST>` 且顺序一致。
作用：`-resume` 读取当前目录 `resume.cfg` 的 `Index`/`ResumeFrom` 并跳过已处理输入；`resume.cfg` 在中断时写入（即使未加 `-resume` 也会生成）；`-o` 始终以追加模式写入（0644），重复运行会累积重复行。

## 预期输出与失败分支

- `-trace -json` 每条结果含 `host`、记录字段、`status_code` 与 `trace.chain[]`；链中每跳是独立 DNS 响应对象，含 `resolver`、`ns`、`a` 等。不加 `-json` 时看不到完整链，排障应保留 JSONL。
- `-trace` 由 dnsx 自己从根开始迭代，不是让递归解析器代查；到根/TLD/权威的 53 出站被阻断时链路会缺失或超时。`-trace-max-recursion` 的默认值在 v1.3.1 源码为 255、README 为 32767，存在版本漂移，卡内显式给 10，不依赖默认值。
- `-retry 3` 会放大失败查询的请求量；`-timeout 5s` 对慢权威可能仍超时，过小会制造假失败。`-retry 0` 不合法（必须至少 1）。
- `-hf` 命中系统 hosts 时不会产生真实 DNS 查询，输出 `hosts_file: true`；不能用这类结果判断 DNS 解析是否正常。hosts 中的私有/过期条目还会掩盖真实解析问题。
- `-raw` 输出原始 DNS 报文（JSON 的 `raw` 字段可能很大）；需要精简 JSONL 时加 `-or`（`-omit-raw`）。`-stats` 只显示扫描统计，不改变查询。
- `-resume` 没有 `resume.cfg` 时不会报错，而是从头完整扫描；由于 `-o` 始终追加，仍会产生重复行。`resume.cfg` 在任何 Ctrl-C 时都会写入，复用前要确认来源与时间；列表顺序变化会让 Index 错位。
- `-stream` 是另一场景：只从 stdin 读取（可展开 CIDR/ASN），不能与 `-l`/`-d`/`-w`、`-resume`、`-stats`、wildcard 同用；需要续扫的批次不要用 `-stream`。
- `-l` 是 hosts/子域列表，不能与 `-d`/`-w` 混用；`-d` 必须同时给 `-w`。输入列表每行一个域名，空行/注释会导致无效查询。

## 对应检测观测

- DNS 日志/解析器日志：单台主机直接向根/TLD/权威发起迭代查询、NS 查询与多次重试，模式类似递归解析器但源是非解析器主机；`-trace` 的链路查询尤其明显。
- `-hf` 命中的条目没有对应 DNS 查询，DNS 日志缺失不等于未解析；需要同时检查 `/etc/hosts` 与本地输出。
- `-resume` 只减少重复查询，不改变查询类型；`-o` 追加会保留多次运行记录，检测侧可按时间窗与源主机聚合。
- 本机：当前目录生成/读取 `resume.cfg`，`-o` 追加写入，`-raw`/`-trace` 输出含完整响应与链路，按敏感材料保护。

## 来源与许可

- 项目自行补写，MIT 许可；证据状态 `文档核对`，未在本机运行 dnsx，未对真实域名或解析器查询。
- dnsx v1.3.1（tag `v1.3.1`，提交 `01e315f216db7d36198ec326fac13dd7846b1bec`，MIT）：`README.md` 参数说明；`internal/runner/options.go` 的 `-trace/-retry/-timeout/-hf/-raw/-stats/-resume/-stream` 定义与 `-stream` 校验；`internal/runner/runner.go` 的 trace 调用、Index 跳过与 `os.O_APPEND` 输出；`internal/runner/resume.go` 与 `cmd/dnsx/dnsx.go` 的中断续扫；`libs/dnsx/dnsx.go` 的 Trace 调用。
- retryabledns v1.0.116 `client.go`：`DNSData.trace` 与 `TraceData.chain[]` 的 JSON 结构。
- 仅引用命令语法与行为，未复制源码；取得 2027-01-02 UTC；仅限书面授权的域名、解析器与测试目标。
