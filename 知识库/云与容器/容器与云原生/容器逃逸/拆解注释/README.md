# 容器逃逸代码拆解注释

本目录对 `../上游原文/` 中选定的 3 组关键源码与配置文件做逐段中文拆解，所有行号均相对固定提交原文，未改动上游文件。

| 序号 | 拆解文件 | 对应上游原文 | 拆解重点 |
| --- | --- | --- | --- |
| 01 | [01-runc-启动与FD泄漏防护.md](01-runc-启动与FD泄漏防护.md) | `runc/libcontainer/standard_init_linux.go`、`runc/libcontainer/nsenter/nsexec.c` | 容器 `Init()` 末期关闭继承 FD 与 `Exec` 衔接边界（CVE-2024-21626） |
| 02 | [02-linux-cgroup-v1-release_agent权限校验.md](02-linux-cgroup-v1-release_agent权限校验.md) | `linux/kernel/cgroup/cgroup-v1.c` | `cgroup_release_agent_write`、`cgroup1_release_agent` 与 `init_user_ns` 校验（CVE-2022-0492） |
| 03 | [03-moby-默认seccomp配置边界.md](03-moby-默认seccomp配置边界.md) | `moby/profiles/seccomp/default.json` | 默认 `SCMP_ACT_ERRNO` 白名单模型及按 `CAP_SYS_ADMIN` 放行的高危系统调用 |

<!-- kb-navigation:start -->

- [01-runc-启动与FD泄漏防护.md](01-runc-启动与FD泄漏防护.md)
- [02-linux-cgroup-v1-release_agent权限校验.md](02-linux-cgroup-v1-release_agent权限校验.md)
- [03-moby-默认seccomp配置边界.md](03-moby-默认seccomp配置边界.md)

<!-- kb-navigation:end -->
