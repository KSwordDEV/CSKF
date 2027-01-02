# httpx 响应证据保存与多格式输出（R-KALI-675）

- 服务：HTTP 响应证据留存、响应头/跳转链保留与多格式输出 ｜ 端口：80/443（列表 URL 指定的自定义端口同） ｜ 动作：保存原始请求响应、在 JSON 中保留响应头与跳转链、按大小裁剪、输出 JSONL/CSV/全格式 ｜ 工具：`httpx-toolkit`（ProjectDiscovery httpx v1.13.1） ｜ 适用系统与版本：Linux x86-64；httpx v1.13.1（tag `v1.13.1`，提交 `ac49362e`） ｜ 前提：仅对书面授权目标探测；`-sr/-srd` 会落盘完整请求/响应（含 Cookie、令牌、正文）；`-oa` 是布尔开关，路径写 `-o`；`-irh/-include-chain` 只影响 JSON 输出 ｜ 占位符：`<URL_LIST>`、`<OUT>`、`<OUT_BASE>` ｜ 证据状态：文档核对

## 原始响应与 JSON 证据

`httpx-toolkit -l <URL_LIST> -sc -title -json -irh -include-chain -sr -srd <OUT>/responses -silent -o <OUT>/live.jsonl`
条件：需要同时保留 JSONL 元数据、响应头与重定向链，并把原始响应落盘作证据时使用；`-irh`/`-include-chain` 只在 `-json` 下生效。
作用：`-sc` 状态码、`-title` 标题、`-json` JSONL、`-irh` 响应头、`-include-chain` 跳转链、`-sr` 保存原始响应到 `-srd` 目录；`-store-chain` 可把跳转链写入原始响应文件（需 `-sr`），`-svrc` 视觉聚类需同时开 `-ss` 与 `-sr`。

## 全格式与 CSV 输出

`httpx-toolkit -l <URL_LIST> -o <OUT_BASE> -oa -silent`
条件：需要一次生成纯文本、JSON、CSV、Markdown 四种格式时使用；`-oa` 不能跟路径。
作用：`-oa` 以 `-o <OUT_BASE>` 为基名写出 `<OUT_BASE>`、`<OUT_BASE>.json`、`<OUT_BASE>.csv`、`<OUT_BASE>.md`；`-silent` 只输出结果。任务式 `-oa <OUT>/alive` 把路径当成额外参数，实际应写成 `-o <OUT>/alive -oa`。

`httpx-toolkit -l <URL_LIST> -csv -o <OUT>/alive.csv -silent`
条件：只需要 CSV（表格/导入）时使用；`-csv` 与 `-o` 直接给出目标文件。
作用：`-csv` 输出 CSV 到 `-o` 指定文件；字段含 URL、状态码、标题、技术栈等，不含 `-irh` 的响应头（该开关只作用于 JSON）；可配 `-ob` 省略正文、`-rstr/-rsts` 限制读取/保存字节。

## 预期输出与失败分支

- `-oa` 是布尔型 `-output-all`，不接受路径；`-oa <OUT>/alive` 会被当成额外输入。正确写法是 `-o <OUT_BASE> -oa`，输出四个文件，路径基名由 `-o` 决定。
- `-irh` 与 `-include-chain` 只把响应头/跳转链写入 JSON 输出；不加 `-json` 时对纯文本/CSV 无效，CSV 也不会因此多出这些列。
- `-sr` 会把原始请求与响应写入 `-srd` 目录（默认 `-srd` 为 httpx 的响应目录）；原始文件含 Cookie、Authorization、表单值与正文，必须隔离、限制权限并脱敏。
- `-ob` 不仅省略输出正文：在 `-sr` 场景下保存的原始响应也会被裁剪为响应头；需要完整正文证据时不要开 `-ob`。
- `-rstr` 限制读取的响应体字节，`-rsts` 限制保存的响应体字节；两者默认较大，原始响应目录可能迅速膨胀，按证据需要显式设置并在报告中记录上限。
- `-store-chain` 只在 `-sr` 时把跳转链写入原始响应；`-svrc` 需要同时开 `-ss`（截图）和 `-sr`，否则不产生视觉聚类。
- `-oa`/`-csv` 的 `-o` 文件在不加 `-resume` 时用 `os.Create` 截断，重复运行会覆盖同名基名；按批次使用不同 `<OUT_BASE>`，不要把多次结果混在一个文件。
- `-resume` 会让输出文件以追加方式打开，但也会读取 `resume.cfg` 的 Index；需要续扫时保持同一输入顺序，普通重跑不要用 `-resume` 以免重复。
- JSON/CSV/原始响应都可能含敏感数据；交付证据前过滤 Cookie、令牌、个人数据，并保留原始文件的访问记录。

## 对应检测观测

- `-sr`/`-oa`/`-csv` 只改变本地写盘，不改变服务端请求；服务端看到的仍是普通 httpx 探测流量。
- `-include-chain` 会跟随重定向，跳转链可能暴露内部主机名/路径；检测侧可按重定向目标与响应头关联。
- `-svrc`/`-ss` 会启动无头浏览器并产生额外资源请求；与纯 HTTP 探测的流量特征不同。
- 本机：`<OUT>/responses`、`<OUT_BASE>*`、`<OUT>/alive.csv` 与 `resume.cfg` 都可能含凭据/正文；按敏感证据管理。

## 来源与许可

- 项目自行补写，MIT 许可；证据状态 `文档核对`，未在本机运行 httpx，未对真实目标探测或保存响应。
- httpx v1.13.1（tag `v1.13.1`，提交 `ac49362e697d1fee1da9f800d5506ff9b4ce159b`，MIT）：`runner/options.go` 的 `-irh/-include-chain/-sr/-srd/-store-chain/-svrc/-oa/-csv/-ob/-rstr/-rsts` 定义；`runner/runner.go` 的 `OutputAll` 四格式写出、`openOrCreateFile` 截断/追加、原始响应保存与 `OmitBody` 裁剪、大小上限；`runner/md_output.go` 的 Markdown 输出。
- 仅引用命令语法与行为，未复制源码；取得 2027-01-02 UTC；仅限书面授权的目标与隔离证据目录。
