# Git 仓库泄露与历史凭据定位（R-KALI-270）

服务：暴露 `.git` 目录回收与历史凭据线索定位（HTTP/HTTPS 站点或本地离线仓库） ｜ 端口：无固定 IP 端口（访问授权站点的 `.git` 或本地仓库目录） ｜ 动作：在授权范围内回收暴露的 `.git` 数据，离线检查提交历史、已删文件与凭据线索 ｜ 工具：`git-dumper`、`git` ｜ 适用系统与版本：Linux；`git-dumper` 现代版本（含 `--any-status`/`-b`/`-X`）、Git 2.x ｜ 前提：仅限已获书面授权的自有站点、隔离靶场或明确授权的泄露处置；下载的 `.git` 内容不可信，必须在一次性容器/隔离 VM 或专用目录处理，不执行仓库 hooks、构建脚本或工作区代码；真实凭据只做脱敏记录并立即轮换 ｜ 占位符：`<URL>`、`<OUT_DIR>`、`<REPO_DIR>`、`<PATH>`、`<COMMIT>`、`<PATTERN>` ｜ 证据状态：文档核对

## 回收暴露的 .git 目录

`git-dumper <URL> <OUT_DIR>`
条件：已获授权对暴露 `.git` 的站点进行回收时使用；`<URL>` 指向站点根或 `.git` 路径，`<OUT_DIR>` 使用独立隔离目录，避免污染现有工作区。
作用：位置参数 `URL` 与输出目录 `DIR`；git-dumper 先检查目录列表，若无则枚举常见文件、refs、logs 与对象并递归下载，最后执行 `git checkout .` 恢复工作树；`-b` 可补充检查其他分支（默认检查 main/master/staging/production/development），`-j` 可控制并发请求数。
`git-dumper -X POST --any-status <URL> <OUT_DIR>`
条件：目标只接受非 GET 方法或返回非常规 HTTP 状态但正文仍为仓库内容时使用；仅在已确认授权范围与目标行为后使用，`--any-status` 会增加误收 HTML/错误页的风险。
作用：`-X/--method` 将所有请求改为指定 HTTP 方法；`--any-status` 接受任意状态码（只要正文非空且非 HTML）；`-u` 可设置 User-Agent，`-r`/`-t` 可控制重试次数与超时。

## 离线检查提交历史与已删文件

`git -C <REPO_DIR> log -p --all -- <PATH>`
条件：回收完成后，需要查看指定路径在所有分支/历史中的变更与删除记录时使用；只读本地对象库。
作用：`-C` 指定仓库目录，`log -p` 显示补丁差异，`--all` 包含全部引用，`-- <PATH>` 限定路径；输出可能含历史凭据，只在隔离环境查看并脱敏。
`git -C <REPO_DIR> show <COMMIT>:<PATH>`
条件：需要查看某次提交中已删除或修改前的文件内容时使用；提交中已删除的文件可查看父提交中的版本；只读，不检出或执行文件。
作用：`show <COMMIT>:<PATH>` 输出对应提交中该路径的 blob 内容到 stdout；路径不存在或提交无效时报错。
`git -C <REPO_DIR> grep -nE '<PATTERN>' $(git -C <REPO_DIR> rev-list --all)`
条件：需要在全部可达提交历史中检索疑似凭据关键字时使用；`<PATTERN>` 用占位符正则（如 `API_KEY|SECRET|TOKEN|PASSWORD`），不写真实值；命令替换需在 Bash 等支持 `$(...)` 的 shell 中执行。
作用：`grep -nE` 输出匹配路径与行号，`rev-list --all` 枚举所有可达提交作为搜索范围；结果可能大量且含误报，需结合提交上下文与授权范围复核。

## 预期输出与失败分支

- `git-dumper` 成功时把 `.git` 对象与工作树写入 `<OUT_DIR>` 并返回 0；目标无 `.git`、403/404、网络超时、登录/反自动化拦截、目录列表与常见路径均不可用时失败或只得到不完整目录，不绕过认证、WAF 或限速。
- `--any-status` 可能把错误页/HTML 当作内容保存并导致后续 `git checkout` 失败；`-X POST` 仅适用于确认响应方法的授权目标。高并发 `-j` 会加重目标负载并可能触发封禁，应使用保守值。
- git-dumper 下载的 `config`、hooks 与 `index` 来自不可信站点：现代版本会把 `config`/hooks 改名为 `*.disabled` 并拒绝越界写文件的 `index`，但运行 git 处理不可信仓库仍有风险；必须在一次性容器/隔离 VM 中执行，不运行仓库脚本。
- `git log`/`show`/`grep` 在损坏的对象库、缺少 refs 或提交不存在时报错；`grep` 无匹配时返回 1，不等于仓库无泄露。历史中命中真实令牌/密钥时视为已泄露，先轮换/吊销，再决定是否清理历史。
- 排查结果输出可能含真实凭据、内网地址与个人信息；报告只登记键名、提交/路径与处置状态，脱敏保存并限制访问。

## 判读要点

- 暴露 `.git` 会泄露完整历史、已删除文件与历史凭据；回收只是取证步骤，不能替代轮换凭据与修复站点配置。候选行中的 `git-dumper <URL> <OUT_DIR>` 用法与官方 README 一致。
- 拿到回收目录后优先只看元数据与历史：`git log --all`、`git show <COMMIT>:<PATH>`、`git grep` 枚举历史对象；不要在宿主机执行仓库中的构建、测试、钩子或脚本。
- 扫描到的凭据按「真实泄露」处理：先吊销/轮换并检查供应商审计日志，再考虑用 `git filter-repo` 等清理历史；仅删除历史不能撤销已暴露的密钥。
- 合法授权范围、目标 URL 与时间窗必须记录；不要对第三方站点尝试 `.git` 探测或使用通用爬虫绕过限制。`--any-status`/`-X` 只用于特定授权目标，不改变授权边界。

## 对应检测观测

- Web/WAF/CDN 日志：针对 `/.git/HEAD`、`/.git/config`、`/.git/index`、`/.git/logs/*`、`/.git/objects/*`、`/.git/packed-refs` 等路径的顺序或批量请求；出现大量 200/206 后可能转为 403/404 或触发限速。git-dumper 的 User-Agent 可通过 `-u` 修改，不能只按 UA 告警。
- 仓库与凭据侧：暴露站点若同时连接代码托管/CI，检查异常克隆或拉取记录；历史凭据一旦命中，检查对应 API/云服务的异常调用、令牌签发与撤销日志。
- 端点审计：`git-dumper` 与后续 `git` 进程、输出目录创建、对外 HTTP 请求；在隔离容器中保留操作时间、来源 IP、授权记录与输出目录哈希。
- 误报与数据保护：正常镜像或备份任务也可能下载 `.git`，需结合授权窗口与资产归属判断；回收目录、凭据线索与报告按敏感材料脱敏保存并清理副本，不提交真实 `.git` 数据、凭据或内网信息。

## 相关

- [密钥泄露扫描.md](密钥泄露扫描.md)、[仓库配置检查.md](仓库配置检查.md)、[静态审计.md](静态审计.md)。
- [供应链操作命令卡索引](README.md)、[供应链总览](../README.md)。
- 命令卡格式与边界见 [数据契约](../../../项目文档/数据契约.md)。

## 来源与许可

- 项目自行补写，MIT 许可。
- 来源：git-dumper README 与仓库（arthaud/git-dumper），<https://github.com/arthaud/git-dumper>，固定提交 `2bdae3c73d5ce3aa7b9e527a2b9f3fac99cb0b3c`；取得 2026-12-26；许可 MIT（仅核对参数、工作方式与安全说明，未复制代码）。
- 来源：Git 官方文档 `git-log`、`git-show`、`git-grep`、`git-rev-list`，<https://git-scm.com/docs/git-log>、<https://git-scm.com/docs/git-show>、<https://git-scm.com/docs/git-grep>、<https://git-scm.com/docs/git-rev-list>；取得 2026-12-26；仅核对选项与语义，许可 GPL-2.0（Git 文档按站点/项目许可）。
- 证据状态：文档核对；未对真实或第三方站点运行 `git-dumper`，未回收或执行真实仓库内容。
