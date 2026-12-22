# GitHub Actions 工作流审计（R-SUP-05）

- 适用系统与版本：Kali Rolling 2026.3（WSL2）；Python 3.14.8 + PyYAML 6.0.3；`actionlint`、`yamllint` 本机未安装；`trivy config` 不识别 `.github/workflows`（`num=0`）。
- 前提：工作流文件放在本地测试仓库里；只做静态审读，不触发真实 runner。
- 占位符：`<REPO_DIR>`。
- 证据状态：靶场实测（`work/redteam/lab-20261235/raw/run9.txt`、`run7.txt`、`run11.txt`；`actionlint`/`yamllint` 文档核对）。

## 先避开 YAML 1.1 的 `on:` 陷阱

```bash
# PyYAML 把未加引号的 on 解析成布尔 True（YAML 1.1），d.get('on') 会取不到触发器
python3 - <<'PY'
import yaml
d = yaml.safe_load(open('.github/workflows/ci.yml'))
print('top keys', list(d.keys()))
print('on keys', list((d.get('on') or d.get(True) or {}).keys()))
PY
# 要看原始 `on:` 与权限块，直接 grep 原始文本更稳妥
grep -nE '^on:|^permissions:|pull_request|uses:|run:' .github/workflows/*.yml
```

实测（`run9.txt:95-113`）：脚本打印 `on keys []`（因为 `d.get('on')` 为空，PyYAML 6 把 `on` 读成了键 `True`），两份工作流的 `permissions` 与 `jobs` 等字段正常读出。判读：用 PyYAML 审工作流必须处理 `d.get(True)`，或改 `yaml.BaseLoader`，否则写出的规则会漏掉触发器。

## 高风险模式扫描

```bash
# 触发器、权限、第三方 Action 是否钉到 40 位提交 SHA、run 里是否直接插入表达式
grep -nE 'pull_request_target|permissions: *write-all|uses: [^#]+@(v[0-9]+|main|master)$|ref:.*head\.sha|\$\{\{.*(github\.event|github\.head_ref)' .github/workflows/*.yml
grep -n 'run:' .github/workflows/*.yml
```

实测（`run9.txt:114-123`、`run9.txt:96-113`）：测试 `ci.yml` 命中 `pull_request_target`（第 3 行）、`permissions: write-all`（第 5 行）、`actions/checkout@v3`（第 10 行，未钉 SHA）、`ref: ${{ github.event.pull_request.head.sha }}`（第 12 行）、`some-org/some-action@main`（第 13 行，未钉版本）、两处 `run` 直接插入 `github.event.pull_request.title` 与 `body | bash`（第 14、17 行）、`actions/upload-artifact@v4`（第 18 行，未钉 SHA）；`release.yml` 为 `push` 触发、`permissions {'contents': 'read', 'id-token': 'write'}`、带 `environment production`、`actions/checkout@b4ffde65f46336ab88eb53be808477a3936bae11` 已钉 40 位 SHA（`run9.txt:107-113`），但 `softprops/action-gh-release@v1` 未钉 SHA（`run9.txt:123`、`run11.txt:54-65`）。

判读要点：`pull_request_target` 配合 `checkout` 拉取 PR 头提交 + `write-all` 权限 + `run` 里插入 `github.event.*` 字符串，是典型的「PR 标题/正文命令注入」组合；`checkout` 默认会把 token 留在 `.git/config`，后面第三方 Action 可以读到——见 [为只读 GitHub Actions 作业声明最小 token 权限.md](../GitHubActions工作流/为只读 GitHub Actions 作业声明最小 token 权限.md) 与 [固定 checkout 的完整提交引用并关闭凭据持久化.md](../GitHubActions工作流/固定 checkout 的完整提交引用并关闭凭据持久化.md)。`run9.txt:90-94` 与 `run7.txt:87-101`：`actionlint`/`yamllint` 缺失，`trivy config` 对 `.github/workflows` 检测文件数 `num=0`（该构建的 misconfig 规则集不覆盖工作流），所以工作流只能用自写检查与人工审读。

## 逐项检查表

- 触发器：`pull_request_target`、`issue_comment`、`workflow_run` 是否必须；是否需要 `environment` 审批。
- 权限：顶层 `permissions:` 是否为最小集合（例如 `contents: read`、`id-token: write` 仅签名任务）；是否出现 `write-all`。
- 第三方 Action：`uses: org/repo@<40位SHA>` 是否钉死；`@main`/`@v1` 都是可移动引用。
- 表达式注入：`run:` 里是否直接拼接 `github.event.*`、`github.head_ref`、`inputs.*`；应经 `env:` 传递再引用。
- 产物与签名：上传 artifact 是否带保留期；发布是否固定 digest/提交；是否使用 `attestations`/`id-token`。

## 失败输出与下一分支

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

- PyYAML 6.0.3、grep 实测；`actionlint`/`yamllint` 为文档核对（本机未安装）。项目自行补写，许可 MIT。原始输出 `work/redteam/lab-20261235/raw/run9.txt`、`run7.txt`、`run11.txt`。
