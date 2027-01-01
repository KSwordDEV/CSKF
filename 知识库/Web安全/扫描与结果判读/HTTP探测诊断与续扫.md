# httpx 健康检查、诊断与续扫（R-KALI-677）

- 服务：HTTP/HTTPS 批量探测诊断、协议回退与断点续扫 ｜ 端口：80/443（列表 URL 指定的自定义 Web 端口同） ｜ 动作：运行本地健康检查、显示请求/响应与统计、续扫中断列表、对照双协议与输入 scheme ｜ 工具：`httpx-toolkit`（ProjectDiscovery httpx v1.13.1） ｜ 适用系统与版本：Linux x86-64；httpx v1.13.1（tag `v1.13.1`，提交 `ac49362e`）；`-tlsi` 需值（`chrome` 或 JA3 字符串） ｜ 前提：仅对书面授权目标探测；`-hc` 会连接 `scanme.sh:80` 检查外联，离线环境该项为 Ko；`-resume` 依赖当前目录 `resume.cfg` 且输入顺序一致 ｜ 占位符：`<URL_LIST>`、`<OUT_FILE>` ｜ 证据状态：文档核对

## 健康检查与诊断

`httpx-toolkit -hc`
条件：首次部署或探测结果异常，需要区分本机配置/网络问题与目标问题时使用；无需目标列表，执行后退出。
作用：输出 httpx 版本、OS/架构/Go 版本、配置文件读写权限，并主动连接 `scanme.sh:80` 检查 IPv4/IPv6 出站；离线或代理环境该项为 `Ko`，不代表目标不可达。

`httpx-toolkit -l <URL_LIST> -debug-resp -stats -resume -no-stdin -o <OUT_FILE>`
条件：需要查看实际响应内容、扫描统计与中断续扫状态时使用；`-debug-resp` 与 `-silent` 互斥，不能同用。
作用：`-debug-req`/`-debug-resp` 打印请求/响应内容，`-stats` 周期性显示统计，`-resume` 读取当前目录 `resume.cfg` 并按保存的 Index 跳过已处理输入，`-no-stdin` 禁止读取 stdin；`-o` 在 `-resume` 下追加而非覆盖，便于保留中断前结果。

## 协议回退与输入 scheme

`httpx-toolkit -l <URL_LIST> -nf -pr http11 -tlsi chrome -silent -o <OUT_FILE>`
条件：目标未写 scheme、需要同时查看 HTTP 与 HTTPS 两侧结果，并固定 HTTP/1.1 与 TLS 指纹时使用；`-tlsi` 必须显式给值。
作用：`-nf` 对每个目标探测 HTTPS 与 HTTP 两种协议，而非默认 `http|https` 回退后只保留一侧；`-pr http11` 固定 HTTP/1.1（`http2`/`http3` 为实验值）；`-tlsi chrome` 使用 Chrome ClientHello 指纹（实验特性），只影响 TLS 请求。

`httpx-toolkit -l <URL_LIST> -nfs -pr http11 -silent -o <OUT_FILE>`
条件：输入 URL 已带 `http://`/`https://` 或自定义端口指定 scheme，需要按输入 scheme 探测而不依赖默认回退时使用；不要与 `-nf` 混用来表达范围收窄。
作用：`-nfs` 优先使用输入中的 scheme（对自定义端口覆盖端口默认 scheme），未带 scheme 的目标仍走默认逻辑；与 `-nf` 同用时双协议探测优先，`-nfs` 不能把范围收窄为输入 scheme。

## 预期输出与失败分支

- `-hc` 输出逐行文本：`Version`、`Operative System`、`Architecture`、`Go Version`、`Compiler`、配置文件 `Read`/`Write`、`IPv4 connectivity to scanme.sh:80` 与 IPv6；任一项 `Ko` 只说明本机到 `scanme.sh:80` 或配置权限有问题，且健康检查仍以 0 退出，不能只看退出码。
- `-debug-resp` 会把响应头/正文打到终端，重定向或长正文会很快刷屏；与 `-silent` 同用会报 `debug-response flag is incompatible with silent flag`，`-debug`/`-debug-req`/`-verbose` 同理；需要静默结果时只保留正常输出。
- `-stats` 只改变显示，不改变请求；默认每 5 秒刷新，`-stats-interval` 可调，长扫描可据此判断限速与错误率。
- `-resume` 没有 `resume.cfg` 时不会报错，而是从头完整扫描；由于仍带 `-resume`，`-o` 会以追加模式打开输出，可能产生重复行。中断后再次运行必须使用同一 `<URL_LIST>` 且顺序不变，否则 Index 错位会跳过错误目标或重复处理。
- `resume.cfg` 只在中断时写入（含 `ResumeFrom` 与 `Index`），正常完成不会刷新旧文件；复用前应确认文件来源与时间，必要时删除或改名。
- `-o` 加 `-resume` 为追加（权限 0600），不加 `-resume` 则 `os.Create` 截断；同一文件反复跑会产生重复或覆盖，需按批次区分文件。
- `-nf` 会把每个目标的协议探测次数翻倍，放大请求量、限速与告警；`-nfs` 与 `-nf` 同时使用时不能达到“只按输入 scheme”的效果，需要二选一。
- `-tlsi` 裸写缺少值会报错或误吞后续参数；`-pr http2`/`http3` 为实验值，目标、代理或中间设备不支持时可能失败，排障先退回 `-pr http11`。
- 默认 `http|https` 回退只保留成功的一侧；缺少 HTTP 结果不等于端口关闭，需要 `-nf` 两侧对照或 `curl` 复核。

## 对应检测观测

- `-hc` 会解析并连接 `scanme.sh:80`（IPv4/IPv6），在出站审计、DNS 日志或代理日志中留下健康检查流量；隔离环境应预期 `Ko` 并记录为环境限制。
- 正常探测为固定节奏的 HTTP 请求；`-nf` 对同一主机先 HTTPS 后 HTTP（或反之）成对出现，请求量约翻倍；`-nfs` 只发输入 scheme。
- `-tlsi chrome` 使 TLS ClientHello 接近 Chrome，但源 IP/频次与真实浏览器不同；JA3 指纹可用于区分实验性探测与普通 httpx。
- 本机：`resume.cfg` 在当前目录创建/读取，`-o` 文件被追加或截断，`-debug-resp` 输出可能含响应正文、令牌与个人信息；检测侧关注异常 `resume.cfg` 与大体量调试输出落盘。

## 来源与许可

- 项目自行补写，MIT 许可；证据状态 `文档核对`，未在本机运行 httpx，未对真实目标探测或续扫。
- httpx v1.13.1（tag `v1.13.1`，提交 `ac49362e697d1fee1da9f800d5506ff9b4ce159b`，MIT）：`README.md` 的参数说明；`runner/options.go` 的标志定义与 `-silent` 互斥校验；`runner/healthcheck.go` 的健康检查项与 `scanme.sh` 外联；`runner/resume.go` 与 `runner/runner.go` 的 `resume.cfg` 读写、Index 跳过与输出追加；`cmd/httpx/httpx.go` 的中断保存；`common/httpx/http2.go` 的 `http|https`/`http&https` 常量。
- 仅引用命令语法与行为，未复制源码；取得 2027-01-02 UTC；仅限书面授权的测试目标。
