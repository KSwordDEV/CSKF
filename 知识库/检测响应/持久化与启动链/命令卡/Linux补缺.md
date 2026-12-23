# Linux 持久化补缺核对（R-PERS-04）

服务：Linux 启动、登录与包管理扩展点 ｜ 端口：— ｜ 动作：核对并验证 udev、Python startup、APT/DNF 钩子、motd、XDG autostart、initramfs、git hooks 与 cgroup release_agent ｜ 工具：`udevadm`、`python3`、`apt-config`、`run-parts`、`desktop-file-validate`、`update-initramfs`、`git`、`findmnt`、`sh` ｜ 适用系统与版本：Linux（systemd 发行版）；靶场实测 Kali Rolling 2026.3、内核 6.18.33.2、Python 3.14.8、git 2.53.0 ｜ 前提：写入类验证需 root 并仅在授权快照主机执行；cgroup release_agent 仅 cgroup v1 或具备委托权限的环境存在 ｜ 占位符：`<RULE_FILE>`、`<MARK_FILE>`、`<PY_SITE>`、`<HOOK_FILE>`、`<REPO_DIR>` ｜ 证据状态：靶场实测

## udev、Python 与 APT

`ls /etc/udev/rules.d; udevadm control --reload`
条件：枚举 udev 规则文件并重新加载规则库时使用。
作用：列出规则目录，reload 让新增规则生效。
`udevadm trigger --action=change /dev/null; cat <MARK_FILE>`
条件：用 change 事件验证 udev 规则是否触发时使用。
作用：对 /dev/null 发出 change 事件，再读取规则写入的标记文件。
`python3 -c "import site; print(site.getsitepackages())"`
条件：确认当前解释器会搜索的 site-packages 目录时使用。
作用：输出 dist-packages/site-packages 路径列表。
`ls <PY_SITE>/sitecustomize.py <PY_SITE>/usercustomize.py`
条件：检查 Python 启动时自动导入的钩子文件时使用。
作用：列出 sitecustomize 与 usercustomize，不存在时报错。
`PYTHONUSERBASE=<DIR> python3 -c "print('run')"`
条件：验证用户级 usercustomize 是否被加载时使用。
作用：指定用户级包目录后启动 Python，观察钩子输出。
`apt-config dump | grep -nE 'Post-Invoke|Pre-Invoke'`
条件：枚举 APT 钩子配置项时使用。
作用：列出所有 APT 前后置钩子及其对应命令。
`ls /etc/apt/apt.conf.d`
条件：查看 APT 配置片段目录时使用。
作用：列出 apt.conf.d 下的文件，观察非默认钩子文件。

## motd、autostart 与 initramfs

`ls /etc/update-motd.d; run-parts --report /etc/update-motd.d`
条件：检查登录时 motd 脚本并手动执行时使用。
作用：列出 motd 脚本并逐个运行，打印输出与失败项。
`desktop-file-validate <DESKTOP_FILE>`
条件：写入 XDG autostart 的 .desktop 文件后校验语法时使用。
作用：检查 Desktop Entry 语法；Exec 中含未转义单引号时报 reserved character 错误并返回 rc=1。
`ls /etc/xdg/autostart ~/.config/autostart 2>/dev/null`
条件：枚举系统级与用户级 XDG 自启动项时使用。
作用：列出两处 autostart 目录中的 .desktop 文件。
`ls /etc/initramfs-tools/hooks; sh -n <HOOK_FILE>`
条件：检查 initramfs 钩子目录并校验脚本语法时使用。
作用：列出钩子脚本，sh -n 只做语法检查不执行。
`update-initramfs -u -k "$(uname -r)"`
条件：验证 initramfs 钩子加入镜像流程时使用。
作用：按当前内核重建 initramfs，钩子输出会出现在日志中。

## git hooks 与其他扩展点

`git -C <REPO_DIR> config --get core.hooksPath; ls -l <REPO_DIR>/.git/hooks`
条件：核对仓库钩子路径与可执行钩子文件时使用。
作用：输出自定义 hooksPath 并列出 .git/hooks 条目。
`git -C <REPO_DIR> commit -m test`
条件：验证 pre-commit 钩子是否被触发时使用。
作用：提交测试文件并观察钩子输出与退出码。
`ls /etc/profile.d; ls /etc/ld.so.preload; ls /usr/lib/systemd/system-generators`
条件：补查 shell 启动、动态预加载与 systemd 生成器扩展点时使用。
作用：分别列出 profile.d 脚本、ld.so.preload 是否存在、生成器列表。
`ls /sys/fs/cgroup/release_agent; findmnt -t cgroup2`
条件：判断 cgroup release_agent 可写性与挂载类型时使用。
作用：检查 release_agent 文件是否存在并输出 cgroup2 挂载参数。
`ls /etc/cron.d /etc/systemd/system | head -20`
条件：基线核对 cron 与 systemd unit 目录时使用。
作用：列出 cron.d 条目与本地 systemd unit 前 20 项。

## 预期输出与失败分支

- udev 规则命中时标记文件出现写入内容；删除规则并 reload 后不再产生。
- sitecustomize 写在 `/usr/local/lib/python3.14/dist-packages` 下未产生输出，说明该目录未被自动导入；用户级 `PYTHONUSERBASE` 下 `usercustomize.py` 生效并输出标记。
- APT 钩子通过 `apt-get update -o Dir::Etc::sourcelist=/dev/null -o Dir::Etc::sourceparts=- -o APT::Get::List-Cleanup=0` 触发，失败分支会输出 `W: Unable to read /etc/apt/-/` 等告警但仍执行钩子。
- motd 脚本需可执行；`run-parts --report` 只执行可执行脚本。
- `.desktop` 的 `Exec=/bin/sh -c 'echo x'` 含单引号，`desktop-file-validate` 返回 rc=1 并报 reserved character 错误。
- initramfs 钩子缺少 `/boot/config-<kernel>` 时输出 `W: Kernel configuration ... is missing`，仍可执行并返回 rc=0。
- 本机 cgroup 为 cgroup2，`/sys/fs/cgroup/release_agent` 不存在，写入路径报 `Permission denied`；cgroup2 挂载参数含 `nsdelegate`。
- 钩子删除后第二次 `git commit` 不再输出钩子文本。

## 判读要点

- udev 规则中的 `RUN+=` 以 root 执行，仅需 reload 与事件即可触发，是无条件持久化的高危口。
- `sitecustomize.py` 只有在 Python 搜索路径中才会自动导入，需先用 `site.getsitepackages()` 确认实际目录；用户级钩子受 `usercustomize` 开关约束。
- APT 的 `Post-Invoke`、`Pre-Invoke`、`Post-Invoke-Success` 在包管理操作时执行，文件只需 root 所有。
- XDG autostart 只在图形会话登录时执行，命令行验证时先过 `desktop-file-validate`。
- initramfs 钩子进入所有内核镜像构建流程，需核对 `update-initramfs` 输出是否包含钩子文本。
- git hooks 在仓库内实际可执行；全局配置需检查 `core.hooksPath`。
- cgroup v1 的 `release_agent` 可在容器逃逸场景使用；cgroup2 默认无此文件，按挂载类型判断。

## 对应检测观测

- Linux 持久化机制与检测映射见 [Linux 持久化全景检测映射](../Linux持久化全景/检测映射.md) 与 [Linux 持久化全景机制与源码拆解](../Linux持久化全景/机制与源码拆解.md) §2.1–§2.5。
- 文件类变更查 auditd 文件监控/FIM 与文件完整性校验；钩子执行查进程谱与 journal 中的包管理/内核更新日志。

## 相关

- 上级索引：[命令卡 README](README.md)；同批：[检测映射与回滚](检测映射与回滚.md)。
- 已有命令卡：[Linux 持久化核对](../../../Linux/Linux攻击面/命令卡/持久化.md)、[Linux 权限维持](../../../身份权限/凭据获取与身份攻击/后渗透命令卡/Linux持久化.md)、[Linux 审计日志](../../../Linux/审计日志/README.md)。

## 来源与许可

库内出处：项目补写（MIT）；命令依据隔离 Kali WSL 环境中的规则、钩子与 autostart 写入/回滚实测及 `man` 页整理。
