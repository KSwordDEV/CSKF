# nuclei 模板语法版本（R-TRAP-09）

- 服务：nuclei 模板引擎与模板仓 ｜ 端口：—（按模板目标提供 HTTP 等协议） ｜ 动作：核对版本与模板仓状态、校验模板语法与 DSL 差异 ｜ 工具：`nuclei`、`find`、`ls` ｜ 适用系统与版本：nuclei v3.11.x（Kali Rolling 验证） ｜ 前提：模板仓或本地模板文件；校验时加 `-disable-update-check` 避免访问 GitHub API 限流 ｜ 占位符：`<TEMPLATE.yaml>` ｜ 证据状态：靶场实测

## 版本与模板仓状态

`nuclei -version`
条件：开始前确认引擎版本时使用。
作用：输出 `Nuclei Engine Version: v3.11.x`。
`find ~/.local/nuclei-templates -name '*.yaml' | wc -l`
条件：确认本地模板数量时使用。
作用：统计模板目录下 yaml 文件数；目录下有 `TEMPLATE-CREATION-GUIDE.md`、`TEMPLATE-REVIEW-GUIDE.md`、`cves.json`。
`ls ~/.local/nuclei-templates`
条件：查看模板仓库包含的协议/场景分类目录时使用。
作用：列出 `cloud`、`code`、`dast`、`dns`、`file`、`headless`、`helpers`、`http`、`javascript`、`network`、`profiles`、`ssl` 等目录；配置目录在 `~/.config/nuclei`。
`nuclei -validate -disable-update-check -t <TEMPLATE.yaml>`
条件：校验单个自定义模板的语法与必填字段时使用。
作用：`-validate` 只校验不扫描，`-disable-update-check` 跳过联网更新模板仓，`-t` 指定模板路径；通过时输出 `[INF] All templates validated successfully`、`rc=0`。

## 最小合法模板与校验

以下 YAML 模板为 v3 语法示例（`http:` 块），无法单行化，保留最小代码块：

```yaml
id: hello-check
info:
  name: Hello Check
  author: example
  severity: info
  tags: test
http:
  - method: GET
    path:
      - "{{BaseURL}}/"
    matchers-condition: and
    matchers:
      - type: status
        status:
          - 200
      - type: word
        part: body
        words:
          - "hello"
        condition: or
    extractors:
      - type: regex
        name: title
        regex:
          - "<title>([^<]+)</title>"
```
条件：编写或校验自定义模板时参考的最小结构；保存为 `<TEMPLATE.yaml>` 后用 `nuclei -validate -disable-update-check -t <TEMPLATE.yaml>` 校验。
作用：`id` 全局唯一且小写；`info.name/author/severity` 必填；`matchers` 组合状态码与关键字，`extractors` 提取标题。

判读：合法模板输出 `[INF] All templates validated successfully`、`rc=0`；缺 `author` 报 `Error occurred loading template ... cause="no template author field provided"`、`rc=1`；DSL 引用不存在的函数报 `could not compile DSL expression "unknown_function(status_code) && true": Undefined function unknown_function`、`rc=1`；常用 DSL 函数 `contains(body, 'hello') && status_code == 200 && len(body) > 0` 在 v3.11.x 中仍有效。

## 模板语法版本差异要点

- 校验入口 `-validate` 保持不变，但默认会尝试联网更新模板仓：GitHub API 未认证限流返回 403 → 警告 `failed to update nuclei templates: ... 403 API rate limit exceeded`，退出码仍是 0——容易误判为「校验通过」，校验时应加 `-disable-update-check`。
- v3 模板支持 `javascript:`、`code:`、`headless:`、`network:` 等新协议块（样例 `javascript/default-logins/ssh-default-logins.yaml`）；旧版 v2 模板的 `requests:` 字段已统一为 `http:`。
- `id` 必须全局唯一且为小写字母数字连字符；`info.name/author/severity` 都是必填。

## 预期输出与失败分支

- 退出码 0 但没看到 `All templates validated successfully`：被模板更新失败/进程抢先退出干扰，加 `-disable-update-check` 重跑并检查 stderr。
- `could not compile DSL expression ... Undefined function`：DSL 函数名拼错或版本不支持，对照 `TEMPLATE-CREATION-GUIDE.md` 或该版本内置函数表。
- `no template author field provided`：补 `info.author`。
- 模板仓无法更新：离线用本地 `~/.local/nuclei-templates`，校验/扫描加 `-disable-update-check`。

## 对应检测观测

- nuclei 扫描的 UA 与路径探测；模板中含 CVE 编号、`{{BaseURL}}`、大量路径枚举。
- 对自身模板的校验是纯本地行为，无网络副作用（`-disable-update-check` 下）。

## 来源与许可

- 项目自行补写（MIT）。依据 nuclei v3.11.x 实测；工具许可按上游仓库（nuclei 为 MIT）。
