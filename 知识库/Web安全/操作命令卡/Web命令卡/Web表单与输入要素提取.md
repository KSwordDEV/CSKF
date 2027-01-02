# katana 表单与输入要素提取（R-KALI-680）

- 服务：Web HTTP 服务 ｜ 端口：80/443（由 `<TARGET_URL>` 指定） ｜ 动作：爬取页面并提取表单结构与输入字段名，在隔离授权测试站按配置自动填表并提交 ｜ 工具：`katana`（v1.9.0） ｜ 适用系统与版本：Linux x86-64；katana v1.9.0（tag `v1.9.0`，提交 `886ef331`）；`-aff` 需纯无头 `-hl` 与 Chrome/Chromium ｜ 前提：仅对书面授权的测试目标爬取；`-aff` 会点击提交按钮并触发真实请求/状态变更，生产系统禁用；输出与配置目录隔离 ｜ 占位符：`<TARGET_URL>`、`<OUT_JSONL>`、`<FORM_CONFIG>`、`<CUSTOM_FIELD_YAML>` ｜ 证据状态：文档核对

## 表单与输入要素提取

`katana -u <TARGET_URL> -fx -j -o <OUT_JSONL>`
条件：已在授权范围内需要枚举页面表单、字段名与提交目标时使用；标准/混合引擎会解析表单并写入 JSONL，纯无头模式先以小页确认 `forms` 输出。
作用：`-fx`（`-form-extraction`）解析 `<form>` 的 `action`/`method`/`enctype` 及 `input, textarea, select` 的 `name`，写入每条结果的 `response.forms[]`；只读提取，不填值也不提交。

## 自动填表与配置

`katana -u <TARGET_URL> -hl -aff -fc <FORM_CONFIG> -retry 2 -j -o <OUT_JSONL>`
条件：仅在隔离、书面授权的自建测试站使用；`-aff` 为实验特性，只有在纯无头 `-hl` 下才会执行填表（`-hh` 混合模式会自动禁用该选项），且表单提交可能创建或修改数据。
作用：`-aff`（`-automatic-form-fill`）按字段语义/默认值或 `-fc` 的 `<FORM_CONFIG>` 填充输入框、选择下拉项，若存在首个提交按钮则点击；提交是真实写请求，生产系统禁用；`-retry 2` 对失败请求重试，`-j` 写 JSONL。

`katana -u <TARGET_URL> -j -flc <CUSTOM_FIELD_YAML> -o <OUT_JSONL>`
条件：需要按正则从响应中提取自定义字段并写入输出时使用；`-flc` 是输出字段配置，不是表单填写值配置。
作用：读取 `<CUSTOM_FIELD_YAML>` 的 `name`/`type: regex`/`part: header|body|response`/`group`/`regex` 列表注册自定义字段；字段名不能与内置字段冲突或重复；未指定时使用并可能生成 `~/.config/katana/field-config.yaml`。

## 预期输出与失败分支

- `-fx` 输出结构：`response.forms[]` 每项含 `method`、`action`、`enctype`、`parameters`；相对 `action` 会解析为绝对 URL，`method` 缺省为 `GET` 并转大写，非 GET 且未写 `enctype` 时补 `application/x-www-form-urlencoded`，`parameters` 仅收集带 `name` 属性的 `input/textarea/select`，不含字段值、类型、标签或 JS 动态表单。
- 不加 `-j` 时普通 URL 输出不展示表单细节；`-fx` 只提取不提交，页面渲染后的表单需无头/混合引擎才能看到。
- `-aff` 与 `-hh` 同用：启动时会提示 `Automatic form fill (-aff) has been disabled for headless navigation.` 并禁用，不会自动填表；改用 `-hl`。
- `-aff` 提交风险：代码会对表单字段填值、点击 `select` 并点击首个 `type=submit` 的按钮，可能触发 POST、创建/删除记录或退出登录；禁止用于生产系统，测试页应准备可回滚数据。
- `-fc` YAML 键为 `email`、`color`、`password`、`phone`、`placeholder`，值可为纯文本或 `rand_*` DSL 函数（如 `rand_email()`、`rand_phone()`、`rand_base(16, "")`）；未指定时启动会在 `~/.config/katana/` 生成示例配置；YAML 缩进/解码错误会启动失败。
- `-flc` 误用为表单配置：它只注册输出字段正则提取，不会改变填入表单的值；正则编译失败、字段重名或与内置字段冲突会报 `customfield` 错误；默认字段配置只含示例 email 正则。
- `-hl`/`-aff` 无可用 Chrome/Chromium 时无头填表失败；先确认浏览器与驱动环境，再在自建测试页验证。
- `-retry 2` 会增加失败请求重试次数，配合限速与会话范围控制；JSONL 默认含请求/响应内容（可用 `-ob`/`-or` 精简），输出与 `~/.config/katana/` 配置按敏感材料保护并清理。

## 对应检测观测

- 访问日志/WAF：`-fx` 表现为普通页面 GET 爬取，不产生表单 POST；`-aff` 会在页面加载后向表单 `action` 发起 POST，字段值带随机测试数据（如 `@example.org` 的随机邮箱、随机电话、占位文本），并可能连续点击下拉与提交按钮。
- 请求模式：自动填表多为“GET 页面 → POST 同源 action”成对出现；`-retry` 造成失败请求重复；表单 action 指向管理、注册、下单等写接口时应立即确认授权并停止。
- 本机：`-hl` 会启动无头 Chrome/Chromium 进程；katana 会创建/读取 `~/.config/katana/form-config.yaml` 与 `field-config.yaml`；`<OUT_JSONL>` 含页面 URL、表单字段名、请求响应与提取字段。
- 输出中的自定义字段（`-flc`）可能捕获邮箱、令牌名等敏感值；检测侧关注 katana 生成测试邮箱格式的 POST 提交与异常自动化来源，而非仅凭单个 200 响应判定。

## 来源与许可

- 项目自行补写，MIT 许可；证据状态 `文档核对`，未在本机运行 katana，未对真实或测试站点执行填表/提交。
- katana v1.9.0（tag `v1.9.0`，提交 `886ef331c50a312f4494e4835aa5acf3614986c4`，MIT）：README 的 `-aff`/DSL 配置说明；`cmd/katana/main.go` 参数定义；`pkg/utils/formfields.go` 表单解析；`pkg/navigation/response.go` 的 `forms` 字段与 `Form` 结构；`pkg/engine/headless/crawler/formfill.go` 填表与提交点击；`pkg/utils/formfill.go` 默认值与 DSL 解析；`internal/runner/options.go` 混合模式禁用 `-aff`；`pkg/output/custom_field.go` 输出字段配置结构与校验。
- 仅引用命令语法与行为，未复制源码；取得 2027-01-02 UTC；仅限书面授权的测试目标。
