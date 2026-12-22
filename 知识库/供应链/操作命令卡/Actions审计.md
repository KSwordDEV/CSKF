# GitHub Actions 工作流审计（R-SUP-05）

- 服务：GitHub Actions 工作流文件（`.github/workflows/*.yml`，静态审读） ｜ 端口：— ｜ 动作：避开 YAML 1.1 的 `on:` 解析陷阱，扫描危险触发器、权限、可移动 Action 引用与表达式注入 ｜ 工具：`python3`（PyYAML）、`grep`、`actionlint`、`yamllint`、`trivy` ｜ 适用系统与版本：Python 3.14.x + PyYAML 6.0.x；Kali Rolling（内核 6.x）；`actionlint`/`yamllint` 需另行安装 ｜ 前提：工作流文件放在本地测试仓库里；只做静态审读，不触发真实 runner ｜ 占位符：`<REPO_DIR>` ｜ 证据状态：靶场实测

## 先避开 YAML 1.1 的 `on:` 陷阱

```bash
python3 - <<'PY'
import yaml
d = yaml.safe_load(open('.github/workflows/ci.yml'))
print('top keys', list(d.keys()))
print('on keys', list((d.get('on') or d.get(True) or {}).keys()))
PY
```
条件：用 PyYAML 读取工作流、统计顶层键与触发器名时使用；在仓库根目录（`<REPO_DIR>`）下运行，直接 `d.get('on')` 会因 `on` 被解析成布尔 `True` 而取空。
作用：`safe_load` 解析 YAML，第一行打印顶层键，第二行兼容 `d.get(True)` 读取触发器下的键名。

判读：PyYAML 6 把未加引号的 `on` 读成键 `True`，脚本会打印 `on keys []` 而 `permissions`、`jobs` 等字段正常读出；写规则时必须同时兼容 `d.get(True)` 或改用 `yaml.BaseLoader`，否则会漏掉触发器。

`grep -nE '^on:|^permissions:|pull_request|uses:|run:' <REPO_DIR>/.github/workflows/*.yml`
条件：要看原始 `on:` 与权限块、避免解析器改写键名时使用。
作用：`-n` 显示行号，`-E` 在原始文本上定位触发器、权限、第三方 Action 与 `run:` 行。

## 高风险模式扫描

`grep -nE 'pull_request_target|permissions: *write-all|uses: [^#]+@(v[0-9]+|main|master)$|ref:.*head\.sha|\$\{\{.*(github\.event|github\.head_ref)' <REPO_DIR>/.github/workflows/*.yml`
条件：筛查危险触发器、`write-all` 权限、未钉 SHA 的 Action、PR 头提交引用与事件字段直插时使用。
作用：`-n` 输出行号，`-E` 一次匹配五类模式；每个命中都要回到对应工作流行人工确认。

`grep -n 'run:' <REPO_DIR>/.github/workflows/*.yml`
条件：补看 `run:` 步骤里是否直接拼接事件字段时使用。
作用：列出脚本步骤行，配合上一条的 `${{ ... }}` 命中判断是否存在命令注入。

判读：典型高危组合是 `pull_request_target` + `checkout` 拉取 PR 头提交 + `write-all` 权限 + `run` 里直接插入 `github.event.*`（如 PR 标题/正文）；`actions/checkout@v3`、`some-org/some-action@main`、`softprops/action-gh-release@v1` 这类短标签或分支名都是可移动引用，未钉 40 位提交 SHA，正面对照是 `actions/checkout@<40 位 SHA>`。`checkout` 默认会把 token 留在 `.git/config`，后面的第三方 Action 可以读到——见 [为只读 GitHub Actions 作业声明最小 token 权限.md](../GitHubActions工作流/为只读 GitHub Actions 作业声明最小 token 权限.md) 与 [固定 checkout 的完整提交引用并关闭凭据持久化.md](../GitHubActions工作流/固定 checkout 的完整提交引用并关闭凭据持久化.md)。`actionlint`/`yamllint` 缺失时，`trivy config` 对本类仓库的检测文件数为 0（该构建的 misconfig 规则集不覆盖工作流），只能靠上面的自写检查与人工审读。

## 逐项检查表

- 触发器：`pull_request_target`、`issue_comment`、`workflow_run` 是否必须；是否需要 `environment` 审批。
- 权限：顶层 `permissions:` 是否为最小集合（例如 `contents: read`、`id-token: write` 仅签名任务）；是否出现 `write-all`。
- 第三方 Action：`uses: org/repo@<40位SHA>` 是否钉死；`@main`/`@v1` 都是可移动引用。
- 表达式注入：`run:` 里是否直接拼接 `github.event.*`、`github.head_ref`、`inputs.*`；应经 `env:` 传递再引用。
- 产物与签名：上传 artifact 是否带保留期；发布是否固定 digest/提交；是否使用 `attestations`/`id-token`。

## 预期输出与失败分支

- `actionlint` 未安装 → 先装（Go 工具），或至少用上面的 grep + PyYAML 脚本兜底；不要把「grep 没命中」当作「安全」。
- PyYAML 找不到 `on` → 用 `d.get(True)` 或读原始文本；这是 YAML 1.1 解析器的行为，不是文件写错。
- `trivy config` 对 workflows 返回 0 个检测文件 → trivy 的结果不能证明工作流没问题；换 Trivy 的 Helm/K8s 规则或直接人工审读。

## 对应检测观测

- 仓库侧：`push`/`pull_request_target` 工作流文件变更应走必需评审；GitHub 审计日志记录工作流文件修改。
- 运行侧：`pull_request_target` 触发、`permissions: write-all`、`actions/checkout` 带 `ref: ...head.sha` 可作为告警特征；第三方 Action 首次出现也应告警。

## 相关

- 同批：[仓库配置检查.md](仓库配置检查.md)、[Runner检查.md](Runner检查.md)、[发布流程.md](发布流程.md)、[依赖源检查.md](依赖源检查.md)
- 机制正文：[供应链/GitHubActions工作流](../GitHubActions工作流/README.md)

## 来源与许可

- 项目自行补写，许可 MIT。PyYAML 6.0.x 与 grep 部分为靶场实测；`actionlint`/`yamllint` 为官方文档核对（测试环境未安装）。
