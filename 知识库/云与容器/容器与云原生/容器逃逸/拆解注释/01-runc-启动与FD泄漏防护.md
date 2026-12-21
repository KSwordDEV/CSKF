# 01：runc 启动与 FD 泄漏防护（CVE-2024-21626）

- 对应上游：`../上游原文/runc/libcontainer/standard_init_linux.go`（提交 `02120488a4c0fc487d1ed2867e901eeed7ce8ecf`，runc v1.1.12，Apache-2.0）
- 相关文件：`../上游原文/runc/libcontainer/nsenter/nsexec.c`、`../上游原文/runc/libcontainer/rootfs_linux.go`

## 1. 入口位置：`linuxStandardInit.Init()`

在 `standard_init_linux.go:49` 定义了容器初始化主流程 `func (l *linuxStandardInit) Init() error`。容器进程在完成命名空间切换、挂载 rootfs（`pivot_root`）、设置 AppArmor/SELinux/seccomp 与切换工作目录（`cwd`）后，最终通过 `system.Exec()` 替换为镜像指定的用户进程。

## 2. 漏洞背景与泄漏链条

在 `1.0.0-rc93 <= runc <= 1.1.11` 中，初始化阶段打开的宿主机目录文件描述符（例如 `/sys/fs/cgroup` 等内部句柄）若未正确标记 `O_CLOEXEC` 或在 `chdir` 之前未关闭，当容器配置的 `WORKDIR` 或 `runc exec --cwd` 指向 `/proc/self/fd/<n>` 时，内核会在执行 `chdir` 时沿该宿主目录 FD 将当前工作目录切换到宿主机文件系统视图，从而绕过 `pivot_root` 建立的容器根目录边界。

## 3. 执行前关闭多余 FD：`standard_init_linux.go:299-302`

在固定提交 `02120488a4c0fc487d1ed2867e901eeed7ce8ecf` 中，进入 `system.Exec` 前显式调用 `UnsafeCloseFrom` 清理多余描述符：

```go
// standard_init_linux.go:299-302
if err := utils.UnsafeCloseFrom(l.config.PassedFilesCount + 3); err != nil {
    return fmt.Errorf("error closing exec fds: %w", err)
}
return system.Exec(name, l.config.Args, os.Environ())
```

### 逐项注释
1. **`l.config.PassedFilesCount + 3`**：保留标准输入/输出/错误（FD `0`、`1`、`2`）以及调用方显式透传给容器的 `PassedFilesCount` 个描述符；其余更高编号的内部描述符（通信管道、宿主目录句柄等）在进入用户态程序前统一关闭。
2. **与 `cwd` 校验的配合**：仅在 `Exec` 处关闭 FD 并不足以阻止 `chdir("/proc/self/fd/<n>")` 在之前已经把进程工作目录切到宿主目录；因此 v1.1.12 修复链同时要求在打开内部 FD 时补齐 `O_CLOEXEC`、在 `chdir` 后校验当前工作目录仍位于容器根文件系统内，避免进程携带宿主目录引用进入用户进程。
3. **版本与部署注意**：升级 `runc` 二进制后，已运行的旧容器进程不会自动重建，需要重启或重建受影响容器实例才能确保新配置与新运行时生效。

## 来源与证据状态

- 来源：`opencontainers/runc` 提交 `02120488a4c0fc487d1ed2867e901eeed7ce8ecf`（Apache-2.0），取得日期 2026-12-21。
- 证据状态：静态源码阅读，未编译或运行 `runc`。
