# 构建环境与 Runner 检查（R-SUP-07）

- 适用系统与版本：Kali Rolling 2026.3（WSL2）；本机没有自建 Runner。
- 前提：检查自建 Runner 主机需要登录该主机；检查 GitHub 侧 Runner 注册需要只读 token。
- 占位符：`<RUNNER_HOST>`、`<USER>`、`<RUNNER_DIR>`。
- 证据状态：本地环境排查实测（`work/redteam/lab-20261235/raw/run11.txt` 第 43–46 行）；其余为文档核对。

## 本机是否有 Runner 残留

```bash
# 当前环境变量里是否带 runner 上下文
env | grep -iE 'RUNNER|GITHUB_|CI=' || echo "no runner env vars"
# 常见 Runner 目录与注册文件
ls -d /opt/actions-runner /opt/runner /home/*/actions-runner /tmp/runner 2>/dev/null || echo "no runner dirs"
ls ~/.runner ~/.credentials ~/.credentials_rsaparams 2>/dev/null || echo "no .runner files"
find / -maxdepth 3 -type d -name '*actions-runner*' 2>/dev/null | head
```

实测（`run11.txt:43-46`）：本机输出 `no runner env vars`、`no runner dirs`、`no .runner files`，没有自建 Runner 安装。判读：CI 步骤里 `env` 会显示 `CI=true`、`GITHUB_ACTIONS=true`、`RUNNER_NAME` 等；若在本地 shell 看到这些，说明当前进程是从 Runner 环境泄漏出来的。

## 自建 Runner 检查项（文档核对）

```bash
# 在 Runner 主机上以只读方式检查（示例路径按安装位置调整）
ls -la <RUNNER_DIR> | head
cat <RUNNER_DIR>/.runner 2>/dev/null        # Runner 名称、pool、服务 URL
ls -la <RUNNER_DIR>/.credentials* 2>/dev/null  # 注册凭据（含私钥类文件，需限权）
cat <RUNNER_DIR>/.credentials_rsaparams 2>/dev/null | head -c 80
# Runner 以哪个用户运行（不应是 root/高权限）
ps -eo user,pid,args | grep -i '[R]unner.Listener'
# 工作目录残留：上一个作业留下的文件和凭据
ls -la <RUNNER_DIR>/_work
find <RUNNER_DIR>/_work -maxdepth 2 -name '.env' -o -name '*.key' 2>/dev/null
```

判读要点：自建 Runner 若以 root 运行、或 `_work` 目录可被其他本地用户写，等于把 CI 执行权交给本机任意账户；`.credentials_rsaparams` 与 `.credentials` 能用来注册/takeover Runner，权限应仅限 Runner 用户。托管 Runner 应优先，自建 Runner 不应对「公开仓库的 fork PR」直接开放（`pull_request` 事件下不可信代码会跑到自建主机上）。

## 失败输出与下一分支

- 找到 `.runner` 但无对应服务 → 检查 `systemd`/服务状态，确认是否为残留注册（GitHub 侧仍显示 Online 时该 Runner 可能被复用）。
- 接入远程 API 列 Runner：`gh api repos/<OWNER>/<REPO>/actions/runners`，需要 `repo` 权限；本机无 `gh`，未实测。
- 在云 CI（GitHub-hosted / GitLab shared）上无法检查宿主 → 记录为「托管」，改看工作流是否用了自建 `runs-on` 标签。

## 对应检测观测

- Runner 主机侧：下载的 `actions-runner` 包、`config.sh` 执行、`Runner.Listener` 进程、`_work` 下的临时脚本。
- 持久化风险：自建 Runner 重启后恢复执行（服务注册），被攻击者控制的 PR 可在后续作业里再次执行。

## 相关

- 同批：[Actions审计.md](Actions审计.md)、[仓库配置检查.md](仓库配置检查.md)、[镜像扫描.md](镜像扫描.md)
- 机制正文：[供应链/GitHubActions工作流](../GitHubActions工作流/README.md)、[供应链/构建与发布信任链](../构建与发布信任链/README.md)

## 来源与许可

- 本地环境排查实测；自建 Runner 检查项为文档核对。项目自行补写，许可 MIT。原始输出 `work/redteam/lab-20261235/raw/run11.txt`。
