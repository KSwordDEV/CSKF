# katana 爬取响应留存与错误日志（R-KALI-683）

- 服务：Web 爬取请求/响应留存、JSONL 精简与请求错误日志 ｜ 端口：80/443（`<TARGET_URL>` 指定的自定义端口同） ｜ 动作：保存原始请求响应、精简 JSONL、记录请求错误、按状态文件续扫未完成输入 ｜ 工具：`katana`（v1.9.0） ｜ 适用系统与版本：Linux x86-64；katana v1.9.0（tag `v1.9.0`，提交 `886ef331`） ｜ 前提：仅对书面授权目标爬取；`-sr` 会落盘完整请求/响应（含 Cookie、Authorization、正文）；`-ncb` 只保护响应目录与索引，不保护 `-o`/`-elog`；`-resume` 需已有状态文件 ｜ 占位符：`<TARGET_URL>`、`<OUT>`、`<RESUME_STATE>` ｜ 证据状态：文档核对

## 响应留存与 JSONL 精简

`katana -u <TARGET_URL> -sr -srd <OUT>/responses -ob -or -j -o <OUT>/crawl.jsonl`
条件：需要保留原始请求/响应作为证据、同时让 JSONL 只保留精简字段时使用；`-sr` 落盘目录必须隔离并限制访问。
作用：`-sr` 保存请求响应，`-srd` 指定目录（会自动开启 `-sr`）；`-ob`/`-or` 只从 JSONL 中省略响应正文与原始报文，不裁剪 `<OUT>/responses` 下的原始文件；`-j` 写 JSONL，`-o` 写结果文件。

## 错误日志与续扫

`katana -u <TARGET_URL> -elog <OUT>/errors.log -resume <RESUME_STATE> -ncb -silent -o <OUT>/urls.txt`
条件：已有中断保存的 resume 状态文件，需要续扫未完成的初始输入并记录请求错误时使用；`-ncb` 不能防止 `urls.txt` 被覆盖。
作用：`-elog` 按 JSONL 写入请求错误（`timestamp`/`endpoint`/`source`/`error`），`-resume` 读取状态中的 in-flight URL 重新爬取；`-ncb` 只在 `-sr` 时给响应目录加数字后缀并追加 `index.txt`，对 `-o`/`-elog` 没有保护。

## 预期输出与失败分支

- `-resume` 的值是 JSON 状态文件路径，不是布尔开关；katana 在 Ctrl-C 时把状态写到 `~/.config/katana/resume-<随机>.cfg`，不会写到 `<OUT>/crawl.cfg`。要使用任务中的 `<RESUME_STATE>`，需先把默认状态文件复制/改名过去；路径不存在时 `os.ReadFile` 失败，runner 直接报错，不会自动从头扫。
- 状态文件只保存尚未完成的初始输入 URL（`InFlightUrls`），续扫会重新爬这些输入，不是逐链接检查点；已完成的输入不会重复，但同一输入内的已访问页面可能再次请求。
- `-ncb` 只影响 `-sr` 的响应目录：目录非空时创建 `<目录>1` 这类后缀目录并追加 `index.txt`；未开 `-sr` 时无效。`-o` 与 `-elog` 都用 `os.Create` 打开，重复运行会截断覆盖，`-ncb` 不能保护它们。
- 未指定 `-srd` 时默认响应目录是 `katana_response`，启动时会清理旧的同名/后缀目录并重建（除非 `-ncb`）；上一次的原始证据可能被删。自定义 `-srd` 的 `index.txt` 默认追加，重复批次会混在同一目录。
- `-ob`/`-or` 只作用于 JSONL 输出；`-sr` 保存的是完整请求/响应，包含 Cookie、令牌、表单值与个人信息。需要最小化落盘时不要开 `-sr`，或把响应目录放在加密/受限位置并在交付前脱敏。
- `-elog` 记录的是“已发送请求的错误”（超时、TLS、DNS、连接失败等），404/403 是正常响应，不会写入错误日志；错误行可用于区分网络失败与目标返回，但不能替代状态码字段。
- `-resume` 与 `-o` 同用时输出文件仍被截断，中断前已写入的结果会丢失；续扫前应复制旧输出或使用新文件名，不能依赖 `-ncb`。
- `-srd` 会自动开启 `-sr`，即使命令里漏写 `-sr` 也会落盘原始响应；看到目录出现后应立即确认授权与访问权限。

## 对应检测观测

- `-sr` 只在本地写文件，服务端看到的是正常爬取流量；但原始响应留存会把目标返回的令牌、Cookie、个人数据复制到分析机，检测/审计侧应关注证据目录的访问与拷贝。
- `-resume` 会重新请求中断时未完成的初始输入，服务端日志可能出现同一目标在短时间内的重复访问；与正常重试区分时看状态文件时间与批次。
- `-elog` 中的超时/连接失败可与代理、DNS、WAF 日志对照；404/403 不在此文件，需从 `crawl.jsonl` 的状态码核对。
- 本机：`katana_response`/自定义 `-srd` 目录、`index.txt`、`resume-*.cfg`、`errors.log` 与 `-o` 文件都可能含敏感数据；按批次隔离、限制权限并清理。

## 来源与许可

- 项目自行补写，MIT 许可；证据状态 `文档核对`，未在本机运行 katana，未对真实目标爬取或留存响应。
- katana v1.9.0（tag `v1.9.0`，提交 `886ef331c50a312f4494e4835aa5acf3614986c4`，MIT）：`cmd/katana/main.go` 的 `-sr/-srd/-ob/-or/-elog/-resume/-ncb` 定义与默认 resume 路径；`internal/runner/options.go` 的 `-srd` 自动开启 `-sr` 与路径检查；`internal/runner/runner.go` 的 `ShouldResume`/`InFlightUrls` 读取；`pkg/output/output.go` 的响应目录清理、`createDirNameNoClobber`、`index.txt` 追加与 `errorFile` 创建；`pkg/output/file_writer.go` 的 `os.Create` 截断语义；`pkg/output/error.go` 的错误行字段。
- 仅引用命令语法与行为，未复制源码；取得 2027-01-02 UTC；仅限书面授权的目标与隔离证据目录。
