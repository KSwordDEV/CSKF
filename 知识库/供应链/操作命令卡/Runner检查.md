# 构建环境与 Runner 检查（R-SUP-07）

- 服务：GitHub Actions Runner（托管与自建） ｜ 端口：— ｜ 动作：排查本地 Runner 环境残留，核对自建 Runner 的注册文件、运行用户、工作目录与托管替代方案 ｜ 工具：`env`、`ls`、`find`、`ps`、`gh` ｜ 适用系统与版本：Linux（coreutils、procps）；GitHub Actions Runner 2.x ｜ 前提：检查自建 Runner 主机需要登录该主机；检查 GitHub 侧 Runner 注册需要只读 `repo` 权限 token ｜ 占位符：`<RUNNER_DIR>`、`<OWNER>`、`<REPO>` ｜ 证据状态：文档核对

## 本地环境是否有 Runner 残留

`env | grep -iE 'RUNNER|GITHUB_|CI=' || echo "no runner env vars"`
条件：判断当前 shell 是否处于 Runner 环境或从 Runner 环境泄漏出来时使用。
作用：`grep -iE` 匹配 Runner 相关环境变量；CI 步骤里会出现 `CI=true`、`GITHUB_ACTIONS=true`、`RUNNER_NAME`，本地 shell 应为 `no runner env vars`。

`ls -d /opt/actions-runner /opt/runner /home/*/actions-runner /tmp/runner 2>/dev/null || echo "no runner dirs"`
条件：检查常见安装位置是否有 Runner 目录残留时使用。
作用：`-d` 只列目录，`2>/dev/null` 吞掉不存在的报错，全部不存在时输出 `no runner dirs`。

`ls ~/.runner ~/.credentials ~/.credentials_rsaparams 2>/dev/null || echo "no .runner files"`
条件：检查当前用户家目录是否留有 Runner 注册文件时使用。
作用：`.runner` 存 Runner 注册信息，`.credentials*` 含注册凭据；均不存在时输出 `no .runner files`。

`find / -maxdepth 3 -type d -name '*actions-runner*' 2>/dev/null | head`
条件：前三条无结果时做浅层兜底搜索时使用。
作用：`-maxdepth 3` 限制深度避免全盘遍历，`-type d` 只找目录，`head` 截断输出。

判读：若在普通 shell 中看到 `CI=true`、`GITHUB_ACTIONS=true`、`RUNNER_NAME`，说明当前进程是从 Runner 环境泄漏出来的；自建 Runner 安装会在上述常见路径留下目录与 `.runner` 文件。

## 自建 Runner 检查项

以下检查在 Runner 主机上以只读方式执行（示例路径按安装位置调整）：

`ls -la <RUNNER_DIR> | head`
条件：登录 Runner 主机后先看安装目录结构与权限时使用。
作用：`-la` 显示隐藏文件与权限，`head` 截断。

`cat <RUNNER_DIR>/.runner`
条件：核对 Runner 名称、Runner 组/池与注册的服务地址时使用；其中含身份信息，只读字段名，原文不入报告。
作用：`.runner` 为 JSON，记录 Runner 名称、URL、工作目录等注册信息。

`ls -la <RUNNER_DIR>/.credentials*`
条件：核对注册凭据文件权限是否仅限 Runner 用户时使用。
作用：`-la` 显示权限；`<RUNNER_DIR>/.credentials` 与 `<RUNNER_DIR>/.credentials_rsaparams` 可用来注册或接管 Runner，不应为其他用户可读。

`head -c 80 <RUNNER_DIR>/.credentials_rsaparams`
条件：确认 RSA 参数文件存在与格式时使用；只读开头若干字节，不输出完整内容。
作用：`-c 80` 限制输出字节数，避免私钥参数进入记录。

`ps -eo user,pid,args | grep -i '[R]unner.Listener'`
条件：确认 Runner 以哪个用户运行时使用（不应是 root/高权限）。
作用：`-eo` 指定输出用户、PID 与命令；`[R]` 写法避免 grep 进程自身出现在结果里。

`ls -la <RUNNER_DIR>/_work`
条件：核对上一个作业遗留的工作目录内容与权限时使用。
作用：`-la` 列出作业工作目录与残留文件。

`find <RUNNER_DIR>/_work -maxdepth 2 \( -name '.env' -o -name '*.key' \) 2>/dev/null`
条件：在 Runner 工作目录里查找可能残留的 `.env` 与密钥文件时使用。
作用：`-maxdepth 2` 限制深度，两个 `-name` 用 `-o` 组合并加括号，保证与 `-maxdepth` 一起生效。

判读：自建 Runner 若以 root 运行、或 `_work` 目录可被其他本地用户写，等于把 CI 执行权交给宿主上的任意账户；`.credentials_rsaparams` 与 `.credentials` 权限应仅限 Runner 用户。托管 Runner 应优先，自建 Runner 不应对「公开仓库的 fork PR」直接开放（`pull_request` 事件下不可信代码会跑到自建主机上）。

## 预期输出与失败分支

- 找到 `.runner` 但无对应服务 → 检查 `systemd`/服务状态，确认是否为残留注册（GitHub 侧仍显示 Online 时该 Runner 可能被复用）。
- 接入远程 API 列 Runner：`gh api repos/<OWNER>/<REPO>/actions/runners`，需要 `repo` 权限；未安装 `gh` 时改用 `curl -H "Authorization: Bearer $GH_TOKEN"` 调用同一接口。
- 在云 CI（GitHub-hosted / GitLab shared）上无法检查宿主 → 记录为「托管」，改看工作流是否用了自建 `runs-on` 标签。

## 对应检测观测

- Runner 主机侧：下载的 `actions-runner` 包、`config.sh` 执行、`Runner.Listener` 进程、`_work` 下的临时脚本。
- 持久化风险：自建 Runner 重启后恢复执行（服务注册），被攻击者控制的 PR 可在后续作业里再次执行。

## 相关

- 同批：[Actions审计.md](Actions审计.md)、[仓库配置检查.md](仓库配置检查.md)、[镜像扫描.md](镜像扫描.md)
- 机制正文：[供应链/GitHubActions工作流](../GitHubActions工作流/README.md)、[供应链/构建与发布信任链](../构建与发布信任链/README.md)

## 来源与许可

- 项目自行补写，许可 MIT。自建 Runner 检查项依据 GitHub Actions Runner 官方文档核对；本地环境排查部分在隔离靶场实测。
