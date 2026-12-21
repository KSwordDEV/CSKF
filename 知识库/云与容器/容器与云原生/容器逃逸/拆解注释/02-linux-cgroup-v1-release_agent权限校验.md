# 02：Linux cgroup v1 `release_agent` 权限校验（CVE-2022-0492）

- 对应上游：`../上游原文/linux/kernel/cgroup/cgroup-v1.c`（提交 `24f6008564183aa120d07c03d9289519c2fe02af`，Linux 5.17-rc3 修复提交，GPL-2.0）

## 1. 写入入口权限校验：`cgroup_release_agent_write()`

位于 `cgroup-v1.c:545-565`，由 cgroupfs 的 `release_agent` 文件写回调（`cgroup-v1.c:659` `.write = cgroup_release_agent_write`）触发：

```c
// cgroup-v1.c:545-558（节选）
static ssize_t cgroup_release_agent_write(struct kernfs_open_file *of,
                                          char *buf, size_t nbytes, loff_t off)
{
    ...
    if ((of->file->f_cred->user_ns != &init_user_ns) ||
        !capable(CAP_SYS_ADMIN))
        return -EPERM;
```

### 逐项注释
1. **漏洞根因**：在提交 `24f6008564183aa120d07c03d9289519c2fe02af` 之前，内核未在此处检查写入者是否处于初始用户命名空间（`&init_user_ns`）并具备全局 `CAP_SYS_ADMIN`。当容器允许非特权 `unshare(CLONE_NEWUSER | CLONE_NEWCGROUP)` 且未被 Seccomp/AppArmor 拦阻时，容器内进程可在新的用户命名空间中获得局部 `CAP_SYS_ADMIN`、重新挂载 cgroup v1 层级并写入 `release_agent`。
2. **补丁双条件校验**：
   - `of->file->f_cred->user_ns != &init_user_ns`：要求打开文件时的凭据必须属于宿主机初始用户命名空间，防止容器内借子 `user_ns` 绕过。
   - `!capable(CAP_SYS_ADMIN)`：使用全局 `capable()` 而非 `ns_capable()`，要求调用者在全局命名空间具备 `CAP_SYS_ADMIN`。
3. **挂载点同源校验**：在 `cgroup-v1.c:969` 处理挂载选项 `release_agent=` 时也加入了同一检查：
   `if ((fc->user_ns != &init_user_ns) || !capable(CAP_SYS_ADMIN))`
   防止通过 `mount -o release_agent=...` 绕过写入接口。

## 2. 宿主根权限回调：`cgroup1_release_agent()`

位于 `cgroup-v1.c:779-816`：

```c
// cgroup-v1.c:779, 816（节选）
void cgroup1_release_agent(struct work_struct *work)
{
    ...
    call_usermodehelper(argv[0], argv, envp, UMH_WAIT_EXEC);
}
```

### 逐项注释
1. **为何构成逃逸**：`cgroup1_release_agent` 运行在内核工作队列线程（宿主根命名空间），调用 `call_usermodehelper()` 启动的进程直接以宿主机 `root` 权限、宿主挂载命名空间与宿主网络命名空间执行 `argv[0]`（即 `release_agent` 路径）。
2. **触发前提与缓解**：
   - 仅存在于 **cgroup v1**；宿主机切换到纯 **cgroup v2** 后该代码路径不启用。
   - 即使在未打补丁的 cgroup v1 内核上，Docker/containerd 默认 Seccomp 配置（拦截 `unshare` 与 `mount`）和 AppArmor/SELinux 也会阻断无特权容器触发该链条；只有关闭 Seccomp/MAC 或授予额外能力时才可触发。

## 来源与证据状态

- 来源：`torvalds/linux` 提交 `24f6008564183aa120d07c03d9289519c2fe02af`（GPL-2.0），取得日期 2026-12-21。
- 证据状态：静态源码阅读，未编译内核或运行验证脚本。
