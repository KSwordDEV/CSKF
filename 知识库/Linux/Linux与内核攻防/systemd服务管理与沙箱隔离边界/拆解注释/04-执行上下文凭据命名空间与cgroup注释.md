# systemd 执行上下文、凭据、命名空间与 cgroup 注释

本篇围绕 systemd 标签 `v263` 固定提交中的 `ExecContext` 结构字段、挂载命名空间需求判定、`exec_invoke` 的子进程装配顺序、系统调用过滤与命名空间限制、凭据目录的挂载与权限、命名空间挂载表应用、执行上下文的 D-Bus 属性表与临时属性写入，以及 cgroup 设备过滤与资源属性应用，摘取 1-based 行号区间原文并逐段导读。全部内容为静态阅读；未安装、未编译、未启动或执行 systemd、任何服务、沙箱、命名空间、cgroup 或凭据工具，未运行任何测试；全部机制判断未执行、未实测。行号均相对 `上游原文/systemd-v263/`。本篇节选 20 处。

## 一、执行上下文与沙箱字段

### 1. ExecContext 结构的开头字段

原文件 `src/core/execute.h` L201-230：
```c
typedef struct ExecContext {
        char **environment;
        char **environment_files;
        char **pass_environment;
        char **unset_environment;

        struct rlimit *rlimit[_RLIMIT_MAX];
        char *working_directory;
        char *root_directory;
        char *root_image, *root_verity, *root_hash_path, *root_hash_sig_path;
        struct iovec root_hash, root_hash_sig;
        MountOptions *root_image_options;
        char *root_mstack;
        bool root_ephemeral;
        bool working_directory_missing_ok:1;
        bool working_directory_home:1;

        bool oom_score_adjust_set:1;
        bool coredump_filter_set:1;
        bool nice_set:1;
        bool ioprio_is_set:1;
        bool cpu_sched_set:1;

        /* This is not exposed to the user but available internally. We need it to make sure that whenever we
         * spawn /usr/bin/mount it is run in the same process group as us so that the autofs logic detects
         * that it belongs to us and we don't enter a trigger loop. */
        bool same_pgrp;

        bool cpu_sched_reset_on_fork;
        bool non_blocking;
```

`src/core/execute.h` 第 201-230 行是 `ExecContext` 的开头：环境变量与相关列表、全部 rlimit 数组、工作目录与根目录、根镜像及其 verity 哈希与签名、挂载选项，以及一组“是否已设置”位域（OOM 分数、coredump 过滤器、nice、IO 优先级、CPU 调度）。第 224-227 行注释说明 `same_pgrp` 不对用户暴露，仅用于保证 `/usr/bin/mount` 与管理器同组，避免 autofs 触发循环。

### 2. ExecContext 中的沙箱与过滤字段

原文件 `src/core/execute.h` L280-395：
```c
        char **supplementary_groups;

        int set_login_environment;

        char *pam_name;

        char *utmp_id;
        ExecUtmpMode utmp_mode;

        bool no_new_privileges;

        bool selinux_context_ignore;
        bool apparmor_profile_ignore;
        bool smack_process_label_ignore;

        char *selinux_context;
        char *apparmor_profile;
        char *smack_process_label;

        char **read_write_paths, **read_only_paths, **inaccessible_paths, **exec_paths, **no_exec_paths;
        char **exec_search_path;
        unsigned long mount_propagation_flag;
        BindMount *bind_mounts;
        size_t n_bind_mounts;
        TemporaryFileSystem *temporary_filesystems;
        size_t n_temporary_filesystems;
        MountImage *mount_images;
        size_t n_mount_images;
        MountImage *extension_images;
        size_t n_extension_images;
        char **extension_directories;

        uint64_t capability_bounding_set;
        uint64_t capability_ambient_set;
        int secure_bits;

        int syslog_priority;
        bool syslog_level_prefix;
        char *syslog_identifier;

        struct iovec* log_extra_fields;
        size_t n_log_extra_fields;
        Set *log_filter_allowed_patterns;
        Set *log_filter_denied_patterns;

        RateLimit log_ratelimit;

        int log_level_max;

        char *log_namespace;

        ProtectProc protect_proc;  /* hidepid= */
        ProcSubset proc_subset;    /* subset= */

        PrivateBPF private_bpf;
        uint64_t bpf_delegate_commands, bpf_delegate_maps, bpf_delegate_programs, bpf_delegate_attachments;

        int private_mounts;
        int mount_apivfs;
        int bind_log_sockets;
        int memory_ksm;
        ExecMemoryTHP memory_thp;
        PrivateTmp private_tmp;     /* Those are not independent parameters, but are calculated from */
        PrivateTmp private_var_tmp; /* other parameters in unit_patch_contexts(). */

        bool private_network;
        bool private_devices;
        PrivateUsers private_users;
        bool private_ipc;
        bool protect_kernel_tunables;
        bool protect_kernel_modules;
        bool protect_kernel_logs;
        bool protect_clock;
        ProtectControlGroups protect_control_groups;
        ProtectSystem protect_system;
        ProtectHome protect_home;
        PrivatePIDs private_pids;
        ProtectHostname protect_hostname;
        char *private_hostname;

        bool dynamic_user;
        bool remove_ipc;

        bool memory_deny_write_execute;
        bool restrict_realtime;
        bool restrict_suid_sgid;

        bool lock_personality;
        unsigned long personality;

        unsigned long restrict_namespaces; /* The CLONE_NEWxyz flags permitted to the unit's processes */
        unsigned long delegate_namespaces; /* The CLONE_NEWxyz flags delegated to the unit's processes */

        Set *restrict_filesystems;
        bool restrict_filesystems_allow_list:1;

        Hashmap *syscall_filter;
        Set *syscall_archs;
        int syscall_errno;
        bool syscall_allow_list:1;

        Hashmap *syscall_log;
        bool syscall_log_allow_list:1; /* Log listed system calls */

        bool address_families_allow_list:1;
        Set *address_families;

        bool io_uring_filter_allow_list:1;
        Set *io_uring_filter; /* io_uring opcodes plus one */

        char *user_namespace_path;
        char *network_namespace_path;
        char *ipc_namespace_path;

        ExecDirectory directories[_EXEC_DIRECTORY_TYPE_MAX];
        ExecPreserveMode runtime_directory_preserve_mode;
```

第 280-395 行集中给出沙箱相关字段：`no_new_privileges`、三个 MAC 标签与其忽略开关、读写与不可访问路径、绑定挂载、临时文件系统、镜像与扩展、能力边界集与环境集、secure bits、日志字段与限流、`ProtectProc`/`ProcSubset`/`PrivateBPF` 与 BPF 委托、`private_mounts`/`mount_apivfs`/`private_tmp`/`private_network`/`private_devices`/`private_users`/`private_ipc`、`protect_kernel_tunables`/`protect_kernel_modules`/`protect_kernel_logs`/`protect_clock`/`protect_control_groups`/`protect_system`/`protect_home`/`protect_pids`/`protect_hostname`，以及 `restrict_namespaces`、`restrict_filesystems`、`syscall_filter`/`syscall_archs`/`syscall_errno`/`syscall_allow_list`、`syscall_log`、`address_families` 与 `io_uring_filter`。字段注释说明 `restrict_namespaces` 保存的是“允许保留的 CLONE_NEWxyz 标志”。

### 3. exec_needs_mount_namespace 的触发条件

原文件 `src/core/execute.c` L269-330：
```c
bool exec_needs_pid_namespace(const ExecContext *context, const ExecParameters *params) {
        assert(context);

        /* PID namespaces don't really make sense for control processes so let's not use them for those. */
        if (params && FLAGS_SET(params->flags, EXEC_IS_CONTROL))
                return false;

        return context->private_pids != PRIVATE_PIDS_NO && namespace_type_supported(NAMESPACE_PID);
}

bool exec_needs_mount_namespace(const ExecContext *context, const ExecParameters *params) {
        assert(context);

        if (context->root_image ||
            context->root_mstack)
                return true;

        if (context->root_directory_as_fd)
                return true;

        if (!strv_isempty(context->read_write_paths) ||
            !strv_isempty(context->read_only_paths) ||
            !strv_isempty(context->inaccessible_paths) ||
            !strv_isempty(context->exec_paths) ||
            !strv_isempty(context->no_exec_paths))
                return true;

        if (context->n_bind_mounts > 0)
                return true;

        if (context->n_temporary_filesystems > 0)
                return true;

        if (context->n_mount_images > 0)
                return true;

        if (context->n_extension_images > 0)
                return true;

        if (!strv_isempty(context->extension_directories))
                return true;

        if (!IN_SET(context->mount_propagation_flag, 0, MS_SHARED))
                return true;

        if (context->private_devices ||
            context->private_tmp != PRIVATE_TMP_NO || /* no need to check for private_var_tmp here, private_tmp is never demoted to "no" */
            context->private_mounts > 0 ||
            (context->private_mounts < 0 && exec_needs_network_namespace(context)) ||
            context->protect_system != PROTECT_SYSTEM_NO ||
            context->protect_home != PROTECT_HOME_NO ||
            context->protect_kernel_tunables ||
            context->protect_kernel_modules ||
            context->protect_kernel_logs ||
            exec_needs_cgroup_mount(context) ||
            context->protect_proc != PROTECT_PROC_DEFAULT ||
            context->proc_subset != PROC_SUBSET_ALL ||
            context->private_bpf != PRIVATE_BPF_NO ||
            exec_needs_ipc_namespace(context) ||
            exec_needs_pid_namespace(context, params))
                return true;

```

`src/core/execute.c` 第 269-277 行说明控制进程不使用 PID 命名空间；第 279-330 行的 `exec_needs_mount_namespace` 列出需要独立挂载命名空间的全部条件：根镜像或根目录描述符、任何读写/只读/不可访问/可执行/不可执行路径、绑定挂载、临时文件系统、挂载镜像、扩展镜像或扩展目录、挂载传播标志既非 0 也非 `MS_SHARED`，以及一长串命名空间与保护开关（私有设备、私有 tmp、私有挂载、网络、IPC、PID、cgroup 挂载、ProtectSystem、ProtectHome、内核可调项、模块、日志、ProtectProc、ProcSubset、PrivateBPF）。这是判断“沙箱是否真正建立”的入口清单。

### 4. exec_invoke 的接口声明

原文件 `src/core/exec-invoke.h` L1-12：
```c
/* SPDX-License-Identifier: LGPL-2.1-or-later */
#pragma once

#include "core-forward.h"

int exec_invoke(
                const ExecCommand *command,
                const ExecContext *context,
                ExecParameters *params,
                ExecRuntime *runtime,
                const CGroupContext *cgroup_context,
                int *exit_status);
```

`src/core/exec-invoke.h` 全文只有 12 行，声明 `exec_invoke` 接收待执行的命令、执行上下文、执行参数、执行运行时、cgroup 上下文与一个用于回传退出码的指针。退出码指针是理解后续所有失败分支的关键：子进程装配失败时通过它返回 `EXIT_*` 常量，而不是直接退出。

## 二、子进程装配与系统调用过滤

### 5. enforce_user 的凭据切换与安全位

原文件 `src/core/exec-invoke.c` L1248-1281：
```c
static int enforce_user(
                const ExecContext *context,
                uid_t uid,
                uint64_t capability_ambient_set) {

        int r;

        assert(context);

        if (!uid_is_valid(uid))
                return 0;

        /* Sets (but doesn't look up) the UIS and makes sure we keep the capabilities while doing so. For
         * setting secure bits the capability CAP_SETPCAP is required, so we also need keep-caps in this
         * case. */

        if ((capability_ambient_set != 0 || context->secure_bits != 0) && uid != 0) {

                /* First step: If we need to keep capabilities but drop privileges we need to make sure we
                 * keep our caps, while we drop privileges. Add KEEP_CAPS to the securebits */
                r = set_securebits(1U << SECURE_KEEP_CAPS, /* mask= */ 0);
                if (r < 0)
                        return r;
        }

        /* Second step: actually set the uids */
        if (setresuid(uid, uid, uid) < 0)
                return -errno;

        /* At this point we should have all necessary capabilities but are otherwise a normal user. However,
         * the caps might got corrupted due to the setresuid() so we need clean them up later. This is done
         * outside of this call. */
        return 0;
}
```

`src/core/exec-invoke.c` 第 1248-1281 行的 `enforce_user` 只在 uid 有效时工作：若需要保留环境能力集或设置了 secure bits 且目标不是 root，先设置 `SECURE_KEEP_CAPS`（注释说明设置安全位需要 CAP_SETPCAP），再调用 `setresuid` 一次性切换三个 uid；注释提醒 setresuid 可能破坏能力集，因此后续清理在函数之外完成。函数不查询用户数据库。

### 6. apply_syscall_filter 的黑白名单与 write 例外

原文件 `src/core/exec-invoke.c` L2065-2104：
```c
static int apply_syscall_filter(const ExecContext *c, const ExecParameters *p) {
        uint32_t negative_action, default_action, action;
        int r;

        assert(c);
        assert(p);

        if (!exec_context_has_syscall_filters(c))
                return 0;

        if (skip_seccomp_unavailable("SystemCallFilter="))
                return 0;

        negative_action = c->syscall_errno == SECCOMP_ERROR_NUMBER_KILL ? SCMP_ACT_KILL_PROCESS : SCMP_ACT_ERRNO(c->syscall_errno);

        if (c->syscall_allow_list) {
                default_action = negative_action;
                action = SCMP_ACT_ALLOW;
        } else {
                default_action = SCMP_ACT_ALLOW;
                action = negative_action;
        }

        /* Sending over exec_fd or handoff_timestamp_fd requires write() syscall.
         *
         * Note: this mutates c->syscall_filter despite the 'const ExecContext *c' qualifier.
         * That is intentional and safe here because apply_syscall_filter() runs only in the
         * post-fork child, which holds a private copy of the address space; the hashmap
         * change is never visible to the manager process. */
        if (p->exec_fd >= 0 || p->handoff_timestamp_fd >= 0) {
                if (c->syscall_allow_list)
                        log_debug("SystemCallFilter= allow-list in effect; adding 'write' syscall required for exec handoff.");

                r = seccomp_filter_set_add_by_name(c->syscall_filter, c->syscall_allow_list, "write");
                if (r < 0)
                        return r;
        }

        return seccomp_load_syscall_filter_set_raw(default_action, c->syscall_filter, action, /* log_missing= */ false);
}
```

第 2065-2104 行的 `apply_syscall_filter` 在没有过滤配置或 seccomp 不可用时直接返回；`syscall_errno` 为 `SECCOMP_ERROR_NUMBER_KILL` 时用 `SCMP_ACT_KILL_PROCESS`，否则用错误码动作。白名单模式下默认动作是拒绝、允许动作是放行，黑名单模式相反。若存在 exec fd 或交接时间戳 fd，会额外把 `write` 加入过滤表（注释说明这是对 `const` 上下文的刻意修改，因为该函数只在 fork 后的子进程副本中运行）。

### 7. apply_restrict_namespaces 的入口

原文件 `src/core/exec-invoke.c` L2339-2350：
```c
static int apply_restrict_namespaces(const ExecContext *c, const ExecParameters *p) {
        assert(c);
        assert(p);

        if (!exec_context_restrict_namespaces_set(c))
                return 0;

        if (skip_seccomp_unavailable("RestrictNamespaces="))
                return 0;

        return seccomp_restrict_namespaces(c->restrict_namespaces);
}
```

第 2339-2350 行只有三步：未设置限制时返回、seccomp 不可用时按 `skip_seccomp_unavailable` 处理、否则把 `c->restrict_namespaces` 交给 `seccomp_restrict_namespaces`。该字段保存的是“允许保留的命名空间标志”，因此配置层的布尔语义与这里的位掩码语义相反，实际过滤规则在 `src/shared/seccomp-util.c` 第 1449 行之后生成。

### 8. 执行目录与凭据装配的调用点

原文件 `src/core/exec-invoke.c` L6736-6748：
```c
        needs_mount_namespace = exec_needs_mount_namespace(context, params);

        for (ExecDirectoryType dt = 0; dt < _EXEC_DIRECTORY_TYPE_MAX; dt++) {
                r = setup_exec_directory(context, params, uid, gid, dt, needs_mount_namespace, exit_status);
                if (r < 0)
                        return log_error_errno(r, "Failed to set up special execution directory in %s: %m", params->prefix[dt]);
        }

        r = exec_setup_credentials(context, cgroup_context, params, uid, gid);
        if (r < 0) {
                *exit_status = EXIT_CREDENTIALS;
                return log_error_errno(r, "Failed to set up credentials: %m");
        }
```

第 6736-6748 行位于 `exec_invoke` 主流程：先计算是否需要挂载命名空间，再对全部执行目录类型逐一调用 `setup_exec_directory`，随后调用 `exec_setup_credentials`，失败时把退出码设为 `EXIT_CREDENTIALS` 并记录 `Failed to set up credentials`。这说明凭据目录的建立发生在执行目录之后、环境变量构建之前。

### 9. 特权禁用与多项 seccomp 限制的顺序

原文件 `src/core/exec-invoke.c` L7481-7560：
```c
                if (context_has_no_new_privileges(context)) {
                        r = proc_set_nnp();
                        if (r < 0) {
                                *exit_status = EXIT_NO_NEW_PRIVILEGES;
                                return log_error_errno(r, "Failed to disable new privileges: %m");
                        }
                }

#if HAVE_SECCOMP
                r = apply_address_families(context, params);
                if (r < 0) {
                        *exit_status = EXIT_ADDRESS_FAMILIES;
                        return log_error_errno(r, "Failed to restrict address families: %m");
                }

                r = apply_memory_deny_write_execute(context, params);
                if (r < 0) {
                        *exit_status = EXIT_SECCOMP;
                        return log_error_errno(r, "Failed to disable writing to executable memory: %m");
                }

                r = apply_restrict_realtime(context, params);
                if (r < 0) {
                        *exit_status = EXIT_SECCOMP;
                        return log_error_errno(r, "Failed to apply realtime restrictions: %m");
                }

                r = apply_restrict_suid_sgid(context, params);
                if (r < 0) {
                        *exit_status = EXIT_SECCOMP;
                        return log_error_errno(r, "Failed to apply SUID/SGID restrictions: %m");
                }

                r = apply_restrict_namespaces(context, params);
                if (r < 0) {
                        *exit_status = EXIT_SECCOMP;
                        return log_error_errno(r, "Failed to apply namespace restrictions: %m");
                }

                r = apply_protect_sysctl(context, params);
                if (r < 0) {
                        *exit_status = EXIT_SECCOMP;
                        return log_error_errno(r, "Failed to apply sysctl restrictions: %m");
                }

                r = apply_protect_kernel_modules(context, params);
                if (r < 0) {
                        *exit_status = EXIT_SECCOMP;
                        return log_error_errno(r, "Failed to apply module loading restrictions: %m");
                }

                r = apply_protect_kernel_logs(context, params);
                if (r < 0) {
                        *exit_status = EXIT_SECCOMP;
                        return log_error_errno(r, "Failed to apply kernel log restrictions: %m");
                }

                r = apply_protect_clock(context, params);
                if (r < 0) {
                        *exit_status = EXIT_SECCOMP;
                        return log_error_errno(r, "Failed to apply clock restrictions: %m");
                }

                r = apply_private_devices(context, params);
                if (r < 0) {
                        *exit_status = EXIT_SECCOMP;
                        return log_error_errno(r, "Failed to set up private devices: %m");
                }

                r = apply_syscall_archs(context, params);
                if (r < 0) {
                        *exit_status = EXIT_SECCOMP;
                        return log_error_errno(r, "Failed to apply syscall architecture restrictions: %m");
                }

                r = apply_lock_personality(context, params);
                if (r < 0) {
                        *exit_status = EXIT_SECCOMP;
                        return log_error_errno(r, "Failed to lock personalities: %m");
                }
```

第 7481-7560 行展示装配尾部的固定顺序：先按配置设置 `proc_set_nnp()`（失败返回 `EXIT_NO_NEW_PRIVILEGES`），随后在 `#if HAVE_SECCOMP` 保护下依次应用地址族限制（`EXIT_ADDRESS_FAMILIES`）、禁止写可执行内存、实时限制、SUID/SGID 限制、命名空间限制、sysctl 保护、内核模块保护、内核日志保护、时钟保护、私有设备、系统调用架构限制与锁定 personality，后面这些失败统一返回 `EXIT_SECCOMP`。顺序本身决定了哪些失败先被观测到。

### 10. 贴近 execve 的最终系统调用过滤

原文件 `src/core/exec-invoke.c` L7597-7620：
```c
#if HAVE_SECCOMP
                r = apply_io_uring_syscall_filter(context, params);
                if (r < 0) {
                        *exit_status = EXIT_SECCOMP;
                        return log_error_errno(r, "Failed to apply system call filters to io_uring: %m");
                }

                /* This really should remain as close to the execve() as possible, to make sure our own code is affected
                 * by the filter as little as possible. */
                r = apply_syscall_filter(context, params);
                if (r < 0) {
                        *exit_status = EXIT_SECCOMP;
                        return log_error_errno(r, "Failed to apply system call filters: %m");
                }

                if (keep_seccomp_privileges) {
                        /* Restore the capability bounding set with what's expected from the service + the
                         * ambient capabilities hack */
                        if (!cap_test_all(saved_bset)) {
                                r = capability_bounding_set_drop(saved_bset, /* right_now= */ false);
                                if (r < 0) {
                                        *exit_status = EXIT_CAPABILITIES;
                                        return log_error_errno(r, "Failed to drop bset capabilities: %m");
                                }
```

第 7597-7620 行处理 io_uring 相关过滤后调用 `apply_syscall_filter`，第 7604 行注释明确写着这一步“应尽量靠近 `execve()`，以尽量减少自身代码被过滤器影响”；随后若需要保留 seccomp 特权，则按保存的边界集重新收敛能力边界集，失败返回 `EXIT_CAPABILITIES`。这是整个子进程装配中最后一道系统调用级限制。

## 三、凭据目录与命名空间挂载

### 11. setup_credentials_internal 的凭据文件系统

原文件 `src/core/exec-credential.c` L1055-1115：
```c
static int setup_credentials_internal(
                const SetupCredentialsContext *context,
                bool may_reuse,
                const char *cred_dir) {

        _cleanup_close_ int fs_fd = -EBADF, mfd = -EBADF, dfd = -EBADF;
        bool dir_mounted;
        int r;

        assert(context);
        assert(cred_dir);

        r = path_is_mount_point(cred_dir);
        if (r < 0)
                return log_debug_errno(r, "Failed to determine if '%s' is a mountpoint: %m", cred_dir);
        dir_mounted = r > 0;

        if (may_reuse) {
                bool populated;

                /* If the cred dir is a mount, let's treat it as populated, and only look at the contents
                 * if it's a plain dir, where we can't reasonably differentiate populated yet empty vs
                 * not set up. */

                if (dir_mounted)
                        populated = true;
                else {
                        r = dir_is_empty(cred_dir, /* ignore_hidden_or_backup= */ false);
                        if (r < 0)
                                return r;
                        populated = r == 0;
                }
                if (populated) {
                        log_debug("Credential dir for unit '%s' already set up, skipping.", context->unit);
                        return 0;
                }
        }

        mfd = fsmount_credentials_fs(&fs_fd);
        if (ERRNO_IS_NEG_PRIVILEGE(mfd) && !dir_mounted) {
                log_debug_errno(mfd, "Lacking privilege to mount credentials fs, falling back to plain directory.");
                return setup_credentials_plain_dir(context, cred_dir);
        }
        if (mfd < 0)
                return log_debug_errno(mfd, "Failed to mount credentials fs: %m");

        dfd = fd_reopen(mfd, O_DIRECTORY);
        if (dfd < 0)
                return dfd;

        (void) label_fix_full(dfd, /* inode_path= */ NULL, cred_dir, /* flags= */ 0, /* label_context= */ NULL);

        r = acquire_credentials(context, dfd, /* ownership_ok= */ true);
        if (r < 0)
                return r;

        r = credentials_dir_finalize_permissions(dfd, context->uid, context->gid, /* ownership_ok= */ true);
        if (r < 0)
                return log_debug_errno(r, "Failed to adjust ACLs of credentials dir: %m");

        // Work around a kernel bug that results in tmpfs reconfiguration failure.
```

第 1055-1115 行的 `setup_credentials_internal` 先判断凭据目录是否已是挂载点；若允许复用且目录已挂载或非空，则直接跳过。挂载凭据文件系统缺少权限且目录不是挂载点时回退到普通目录实现；随后打开挂载、写凭据、调整 ACL，并依次设置 `noswap` 与 `ro` 标志把文件系统重新配置为只读，失败分别返回错误。节选在此处截断，后续是把新挂载移动到目标位置的逻辑。

### 12. exec_setup_credentials 的目录权限

原文件 `src/core/exec-credential.c` L1152-1209：
```c
int exec_setup_credentials(
                const ExecContext *context,
                const CGroupContext *cgroup_context,
                const ExecParameters *params,
                uid_t uid,
                gid_t gid) {

        _cleanup_free_ char *p = NULL, *q = NULL;
        int r;

        assert(context);
        assert(params);

        if (!exec_params_need_credentials(params) || !exec_context_has_credentials(context))
                return 0;

        if (!params->prefix[EXEC_DIRECTORY_RUNTIME])
                return -EINVAL;

        /* This is where we'll place stuff when we are done; the main credentials directory is world-readable,
         * and the subdir we mount over with a read-only file system readable by the service's user. */
        q = path_join(params->prefix[EXEC_DIRECTORY_RUNTIME], "credentials");
        if (!q)
                return -ENOMEM;

        r = mkdir_label(q, 0755); /* top-level dir: world readable/searchable */
        if (r < 0 && r != -EEXIST)
                return r;

        p = path_join(q, params->unit_id);
        if (!p)
                return -ENOMEM;

        r = mkdir_label(p, 0700); /* per-unit dir: private to user */
        if (r < 0 && r != -EEXIST)
                return r;

        SetupCredentialsContext ctx = {
                .scope = params->runtime_scope,
                .exec_context = context,
                .unit = params->unit_id,

                .runtime_prefix = params->prefix[EXEC_DIRECTORY_RUNTIME],
                .received_credentials_directory = params->received_credentials_directory,
                .received_encrypted_credentials_directory = params->received_encrypted_credentials_directory,

                .always_ipc = device_nodes_restricted(context, cgroup_context),

                .uid = uid,
                .gid = gid,
        };

        r = setup_credentials_internal(&ctx, /* may_reuse = */ !FLAGS_SET(params->flags, EXEC_SETUP_CREDENTIALS_FRESH), p);
        if (r < 0)
                (void) rmdir(p);

        return r;
}
```

第 1152-1209 行说明：不需要凭据或上下文没有凭据时直接返回；缺少运行时前缀返回 `-EINVAL`。随后在运行时目录下创建 0755 的 `credentials` 顶层目录（注释说明它对所有人可读可搜索），再创建以单元 ID 命名的 0700 子目录（仅服务用户可访问），并把运行时范围、接收到的凭据目录、是否总是使用 IPC 传递（与设备节点是否受限相关）以及目标 uid/gid 填入 `SetupCredentialsContext` 后调用内部实现，失败时清理刚创建的子目录。

### 13. 凭据配置的三类结构

原文件 `src/core/exec-credential.h` L1-56：
```c
/* SPDX-License-Identifier: LGPL-2.1-or-later */
#pragma once

#include "core-forward.h"

/* A credential configured with LoadCredential= */
typedef struct ExecLoadCredential {
        char *id;
        char *path;
        bool encrypted;
} ExecLoadCredential;

/* A credential configured with SetCredential= */
typedef struct ExecSetCredential {
        char *id;
        bool encrypted;
        void *data;
        size_t size;
} ExecSetCredential;

typedef struct ExecImportCredential {
        char *glob;
        char *rename;
} ExecImportCredential;

ExecSetCredential* exec_set_credential_free(ExecSetCredential *sc);
DEFINE_TRIVIAL_CLEANUP_FUNC(ExecSetCredential*, exec_set_credential_free);

ExecLoadCredential* exec_load_credential_free(ExecLoadCredential *lc);
DEFINE_TRIVIAL_CLEANUP_FUNC(ExecLoadCredential*, exec_load_credential_free);

ExecImportCredential* exec_import_credential_free(ExecImportCredential *ic);
DEFINE_TRIVIAL_CLEANUP_FUNC(ExecImportCredential*, exec_import_credential_free);

int exec_context_put_load_credential(ExecContext *c, const char *id, const char *path, bool encrypted);
int exec_context_put_set_credential(
                ExecContext *c,
                const char *id,
                void *data_consume,
                size_t size,
                bool encrypted);
int exec_context_put_import_credential(ExecContext *c, const char *glob, const char *rename);

bool exec_params_need_credentials(const ExecParameters *p);

bool exec_context_has_credentials(const ExecContext *c);

int exec_context_get_credential_directory(
                const ExecContext *context,
                const ExecParameters *params,
                const char *unit,
                char **ret);

int exec_context_destroy_credentials_workspace(const char *runtime_prefix, const char *unit);
int exec_context_destroy_credentials(const ExecContext *c, const char *runtime_prefix, const char *unit);

```

`src/core/exec-credential.h` 第 1-56 行定义三类凭据配置：`ExecLoadCredential`（ID、路径、是否加密）、`ExecSetCredential`（ID、是否加密、数据与长度）与 `ExecImportCredential`（glob 与重命名），并声明放入、释放、目录获取与销毁接口。第 44-46 行提供 `exec_params_need_credentials` 与 `exec_context_has_credentials` 两个判定，是装配阶段的前置开关。

### 14. apply_mounts 的挂载表应用

原文件 `src/core/namespace.c` L2362-2420：
```c
static int apply_mounts(
                MountList *ml,
                const char *root,
                const NamespaceParameters *p,
                char **reterr_path) {

        _cleanup_fclose_ FILE *proc_self_mountinfo = NULL;
        _cleanup_free_ char **deny_list = NULL;
        int r;

        assert(ml);
        assert(root);
        assert(p);

        if (ml->n_mounts == 0) /* Shortcut: nothing to do */
                return 0;

        /* Open /proc/self/mountinfo now as it may become unavailable if we mount anything on top of
         * /proc. For example, this is the case with the option: 'InaccessiblePaths=/proc'. */
        proc_self_mountinfo = fopen("/proc/self/mountinfo", "re");
        if (!proc_self_mountinfo) {
                r = -errno;

                if (reterr_path)
                        *reterr_path = strdup("/proc/self/mountinfo");

                return log_debug_errno(r, "Failed to open %s: %m", "/proc/self/mountinfo");
        }

        /* First round, establish all mounts we need */
        for (;;) {
                bool again = false;

                FOREACH_ARRAY(m, ml->mounts, ml->n_mounts) {

                        if (m->state != MOUNT_PENDING)
                                continue;

                        /* ExtensionImages/Directories are first opened in the propagate directory, not in
                         * the root_directory. */
                        r = follow_symlink(!IN_SET(m->mode, MOUNT_EXTENSION_IMAGE, MOUNT_EXTENSION_DIRECTORY) ? root : NULL, m);
                        if (r < 0) {
                                mount_entry_path_debug_string(root, m, reterr_path);
                                return r;
                        }
                        if (r == 0) {
                                /* We hit a symlinked mount point. The entry got rewritten and might
                                 * point to a very different place now. Let's normalize the changed
                                 * list, and start from the beginning. After all to mount the entry
                                 * at the new location we might need some other mounts first */
                                again = true;
                                break;
                        }

                        /* On success, returns the new state of the entry, which tells us whether and how
                         * to post-process it below. */
                        r = apply_one_mount(root, m, p);
                        if (r < 0) {
                                /* For these modes ENOENT means that the source is missing, so report
```

`src/core/namespace.c` 第 2362-2420 行的 `apply_mounts` 在没有待处理挂载时直接返回；它先打开 `/proc/self/mountinfo`（注释说明必须在覆盖 `/proc` 之前打开，例如配置了 `InaccessiblePaths=/proc` 时），然后第一轮遍历所有待处理条目：遇到符号链接导致的路径改写就重新归一化并从头再来，否则调用 `apply_one_mount` 并按返回状态决定后续处理。路径不存在等错误会带上下文上报。

### 15. setup_namespace 的镜像与挂载标志

原文件 `src/core/namespace.c` L2553-2620：
```c
int setup_namespace(const NamespaceParameters *p, char **reterr_path) {

        _cleanup_(loop_device_unrefp) LoopDevice *loop_device = NULL;
        _cleanup_(dissected_image_unrefp) DissectedImage *dissected_image = NULL;
        _cleanup_strv_free_ char **hierarchies = NULL;
        _cleanup_(mount_list_done) MountList ml = {};
        _cleanup_close_ int userns_fd = -EBADF;
        const char *root;
        DissectImageFlags dissect_image_flags =
                DISSECT_IMAGE_GENERIC_ROOT |
                DISSECT_IMAGE_REQUIRE_ROOT |
                DISSECT_IMAGE_DISCARD_ON_LOOP |
                DISSECT_IMAGE_RELAX_VAR_CHECK |
                DISSECT_IMAGE_FSCK |
                DISSECT_IMAGE_USR_NO_ROOT |
                DISSECT_IMAGE_GROWFS |
                DISSECT_IMAGE_ADD_PARTITION_DEVICES |
                DISSECT_IMAGE_PIN_PARTITION_DEVICES |
                DISSECT_IMAGE_ALLOW_USERSPACE_VERITY |
                DISSECT_IMAGE_VERITY_SHARE;
        MStackFlags mstack_flags = 0;
        int r;

        assert(p);

        /* Make sure that all mknod(), mkdir() calls we do are unaffected by the umask, and the access modes
         * we configure take effect */
        BLOCK_WITH_UMASK(0000);

        bool setup_propagate = !isempty(p->propagate_dir) && !isempty(p->incoming_dir);
        unsigned long mount_propagation_flag = p->mount_propagation_flag != 0 ? p->mount_propagation_flag : MS_SHARED;

        /* Make the whole image read-only if we can determine that we only access it in a read-only fashion. */
        bool ro = namespace_read_only(p);
        if (ro) {
                dissect_image_flags |= DISSECT_IMAGE_READ_ONLY;
                mstack_flags |= MSTACK_RDONLY;
        }

        _cleanup_close_ int _root_mount_fd = -EBADF;
        int root_mount_fd = -EBADF;
        if (pinned_resource_is_set(p->rootfs)) {
                if (p->rootfs->directory_fd >= 0) {

                        /* In "managed" mode we need to map from foreign UID/GID space, hence go via mountfsd */
                        if (p->private_users == PRIVATE_USERS_MANAGED) {
                                userns_fd = namespace_open_by_type(NAMESPACE_USER);
                                if (userns_fd < 0)
                                        return log_debug_errno(userns_fd, "Failed to open our own user namespace: %m");

                                r = mountfsd_mount_directory_fd(
                                                p->mountfsd_link,
                                                p->rootfs->directory_fd,
                                                userns_fd,
                                                dissect_image_flags,
                                                &_root_mount_fd);
                                if (r < 0)
                                        return r;

                                root_mount_fd = _root_mount_fd;
                        }

                        /* Try to clone the directory mount if we have privs to, so that we can apply the
                         * MS_SLAVE propagation settings right-away. */
                        if (root_mount_fd < 0) {
                                _root_mount_fd = open_tree_attr_with_fallback(
                                                p->rootfs->directory_fd,
                                                "",
```

第 2553-2620 行的 `setup_namespace` 先用 `BLOCK_WITH_UMASK(0000)` 让所有 mknod 与 mkdir 不受 umask 影响，随后组装一长串 `DissectImageFlags`（要求根分区、丢弃、放松 /var 检查、fsck、usr 无根、扩容、添加与固定分区设备、允许用户态 verity、共享 verity）。若只读访问则追加只读标志；根文件系统为固定资源时，在“托管”用户命名空间模式下通过 mountfsd 与用户命名空间描述符完成挂载，否则尝试克隆目录挂载。

### 16. 命名空间参数与访问挂载模式

原文件 `src/core/namespace.h` L130-200：
```c
typedef enum AccessMountMode {
        ACCESS_MOUNT_READ_WRITE,
        ACCESS_MOUNT_READ_ONLY,
        ACCESS_MOUNT_INACCESSIBLE,
        ACCESS_MOUNT_EXEC,
        ACCESS_MOUNT_NOEXEC,
        _ACCESS_MOUNT_MAX,
        _ACCESS_MOUNT_INVALID = -EINVAL,
} AccessMountMode;

typedef struct AccessMount {
        char *path; /* Path relative to the root directory, '+' prefix is resolved. */
        AccessMountMode mode;
        bool ignore; /* if '-' prefix is specified */
} AccessMount;

typedef struct TemporaryFileSystem {
        char *path;
        char *options;
} TemporaryFileSystem;

typedef enum MountImageType {
        MOUNT_IMAGE_DISCRETE,
        MOUNT_IMAGE_EXTENSION,
        _MOUNT_IMAGE_TYPE_MAX,
        _MOUNT_IMAGE_TYPE_INVALID = -EINVAL,
} MountImageType;

typedef struct MountImage {
        char *source;
        char *destination; /* Unused if MountImageType == MOUNT_IMAGE_EXTENSION */
        MountOptions *mount_options;
        bool ignore_enoent;
        MountImageType type;
} MountImage;

typedef struct NamespaceParameters {
        RuntimeScope runtime_scope;

        const PinnedResource *rootfs;
        const MountOptions *root_image_options;
        const ImagePolicy *root_image_policy;

        const AccessMount *access_mounts;
        size_t n_access_mounts;

        char **empty_directories;
        char **symlinks;

        const BindMount *bind_mounts;
        size_t n_bind_mounts;

        const TemporaryFileSystem *temporary_filesystems;
        size_t n_temporary_filesystems;

        const MountImage *mount_images;
        size_t n_mount_images;
        const ImagePolicy *mount_image_policy;

        const char *tmp_dir;
        const char *var_tmp_dir;

        const char *creds_path;
        const char *log_namespace;

        unsigned long mount_propagation_flag;
        VeritySettings *verity;

        const MountImage *extension_images;
        size_t n_extension_images;
        const ImagePolicy *extension_image_policy;
```

`src/core/namespace.h` 第 130-200 行定义 `AccessMountMode`（读写、只读、不可访问、可执行、不可执行）、`AccessMount`（相对根目录的路径、以 `-` 前缀表示忽略）、`TemporaryFileSystem`、`MountImageType` 与 `MountImage`，以及 `NamespaceParameters` 的前半部分字段：运行范围、根文件系统、根镜像选项与策略、访问挂载数组、空目录与符号链接、绑定挂载、临时文件系统、挂载镜像与策略、tmp 与 var/tmp 目录、凭据路径、日志命名空间与挂载传播标志。

## 四、执行属性的总线接口与 cgroup 应用

### 17. 执行上下文 D-Bus 属性表中的沙箱条目

原文件 `src/core/dbus-execute.c` L1375-1425：
```c
        SD_BUS_PROPERTY("PrivateMounts", "b", bus_property_get_tristate, offsetof(ExecContext, private_mounts), SD_BUS_VTABLE_PROPERTY_CONST),
        SD_BUS_PROPERTY("PrivateIPC", "b", bus_property_get_bool, offsetof(ExecContext, private_ipc), SD_BUS_VTABLE_PROPERTY_CONST),
        SD_BUS_PROPERTY("PrivatePIDs", "s", property_get_private_pids, offsetof(ExecContext, private_pids), SD_BUS_VTABLE_PROPERTY_CONST),
        SD_BUS_PROPERTY("ProtectHome", "s", property_get_protect_home, offsetof(ExecContext, protect_home), SD_BUS_VTABLE_PROPERTY_CONST),
        SD_BUS_PROPERTY("ProtectSystem", "s", property_get_protect_system, offsetof(ExecContext, protect_system), SD_BUS_VTABLE_PROPERTY_CONST),
        SD_BUS_PROPERTY("SameProcessGroup", "b", bus_property_get_bool, offsetof(ExecContext, same_pgrp), SD_BUS_VTABLE_PROPERTY_CONST),
        SD_BUS_PROPERTY("UtmpIdentifier", "s", NULL, offsetof(ExecContext, utmp_id), SD_BUS_VTABLE_PROPERTY_CONST),
        SD_BUS_PROPERTY("UtmpMode", "s", property_get_exec_utmp_mode, offsetof(ExecContext, utmp_mode), SD_BUS_VTABLE_PROPERTY_CONST),
        SD_BUS_PROPERTY("SELinuxContext", "(bs)", property_get_selinux_context, 0, SD_BUS_VTABLE_PROPERTY_CONST),
        SD_BUS_PROPERTY("AppArmorProfile", "(bs)", property_get_apparmor_profile, 0, SD_BUS_VTABLE_PROPERTY_CONST),
        SD_BUS_PROPERTY("SmackProcessLabel", "(bs)", property_get_smack_process_label, 0, SD_BUS_VTABLE_PROPERTY_CONST),
        SD_BUS_PROPERTY("IgnoreSIGPIPE", "b", bus_property_get_bool, offsetof(ExecContext, ignore_sigpipe), SD_BUS_VTABLE_PROPERTY_CONST),
        SD_BUS_PROPERTY("NoNewPrivileges", "b", bus_property_get_bool, offsetof(ExecContext, no_new_privileges), SD_BUS_VTABLE_PROPERTY_CONST),
        SD_BUS_PROPERTY("SystemCallFilter", "(bas)", property_get_syscall_filter, 0, SD_BUS_VTABLE_PROPERTY_CONST),
        SD_BUS_PROPERTY("SystemCallArchitectures", "as", property_get_syscall_archs, 0, SD_BUS_VTABLE_PROPERTY_CONST),
        SD_BUS_PROPERTY("SystemCallErrorNumber", "i", bus_property_get_int, offsetof(ExecContext, syscall_errno), SD_BUS_VTABLE_PROPERTY_CONST),
        SD_BUS_PROPERTY("SystemCallLog", "(bas)", property_get_syscall_log, 0, SD_BUS_VTABLE_PROPERTY_CONST),
        SD_BUS_PROPERTY("Personality", "s", property_get_personality, offsetof(ExecContext, personality), SD_BUS_VTABLE_PROPERTY_CONST),
        SD_BUS_PROPERTY("LockPersonality", "b", bus_property_get_bool, offsetof(ExecContext, lock_personality), SD_BUS_VTABLE_PROPERTY_CONST),
        SD_BUS_PROPERTY("RestrictAddressFamilies", "(bas)", property_get_address_families, 0, SD_BUS_VTABLE_PROPERTY_CONST),
        SD_BUS_PROPERTY("IOUringFilter", "(bas)", property_get_io_uring_filter, 0, SD_BUS_VTABLE_PROPERTY_CONST),
        SD_BUS_PROPERTY("RuntimeDirectorySymlink", "a(sst)", property_get_exec_dir_symlink, offsetof(ExecContext, directories[EXEC_DIRECTORY_RUNTIME]), SD_BUS_VTABLE_PROPERTY_CONST),
        SD_BUS_PROPERTY("RuntimeDirectoryPreserve", "s", bus_property_get_exec_preserve_mode, offsetof(ExecContext, runtime_directory_preserve_mode), SD_BUS_VTABLE_PROPERTY_CONST),
        SD_BUS_PROPERTY("RuntimeDirectoryMode", "u", bus_property_get_mode, offsetof(ExecContext, directories[EXEC_DIRECTORY_RUNTIME].mode), SD_BUS_VTABLE_PROPERTY_CONST),
        SD_BUS_PROPERTY("RuntimeDirectory", "as", property_get_exec_dir, offsetof(ExecContext, directories[EXEC_DIRECTORY_RUNTIME]), SD_BUS_VTABLE_PROPERTY_CONST),
        SD_BUS_PROPERTY("StateDirectorySymlink", "a(sst)", property_get_exec_dir_symlink, offsetof(ExecContext, directories[EXEC_DIRECTORY_STATE]), SD_BUS_VTABLE_PROPERTY_CONST),
        SD_BUS_PROPERTY("StateDirectoryMode", "u", bus_property_get_mode, offsetof(ExecContext, directories[EXEC_DIRECTORY_STATE].mode), SD_BUS_VTABLE_PROPERTY_CONST),
        SD_BUS_PROPERTY("StateDirectoryAccounting", "b", bus_property_get_bool, offsetof(ExecContext, directories[EXEC_DIRECTORY_STATE].exec_quota.quota_accounting), SD_BUS_VTABLE_PROPERTY_CONST),
        SD_BUS_PROPERTY("StateDirectoryQuota", "(tus)", property_get_exec_quota, offsetof(ExecContext, directories[EXEC_DIRECTORY_STATE].exec_quota), SD_BUS_VTABLE_PROPERTY_CONST),
        SD_BUS_PROPERTY("StateDirectory", "as", property_get_exec_dir, offsetof(ExecContext, directories[EXEC_DIRECTORY_STATE]), SD_BUS_VTABLE_PROPERTY_CONST),
        SD_BUS_PROPERTY("CacheDirectorySymlink", "a(sst)", property_get_exec_dir_symlink, offsetof(ExecContext, directories[EXEC_DIRECTORY_CACHE]), SD_BUS_VTABLE_PROPERTY_CONST),
        SD_BUS_PROPERTY("CacheDirectoryMode", "u", bus_property_get_mode, offsetof(ExecContext, directories[EXEC_DIRECTORY_CACHE].mode), SD_BUS_VTABLE_PROPERTY_CONST),
        SD_BUS_PROPERTY("CacheDirectoryAccounting", "b", bus_property_get_bool, offsetof(ExecContext, directories[EXEC_DIRECTORY_CACHE].exec_quota.quota_accounting), SD_BUS_VTABLE_PROPERTY_CONST),
        SD_BUS_PROPERTY("CacheDirectoryQuota", "(tus)", property_get_exec_quota, offsetof(ExecContext, directories[EXEC_DIRECTORY_CACHE].exec_quota), SD_BUS_VTABLE_PROPERTY_CONST),
        SD_BUS_PROPERTY("CacheDirectory", "as", property_get_exec_dir, offsetof(ExecContext, directories[EXEC_DIRECTORY_CACHE]), SD_BUS_VTABLE_PROPERTY_CONST),
        SD_BUS_PROPERTY("LogsDirectorySymlink", "a(sst)", property_get_exec_dir_symlink, offsetof(ExecContext, directories[EXEC_DIRECTORY_LOGS]), SD_BUS_VTABLE_PROPERTY_CONST),
        SD_BUS_PROPERTY("LogsDirectoryMode", "u", bus_property_get_mode, offsetof(ExecContext, directories[EXEC_DIRECTORY_LOGS].mode), SD_BUS_VTABLE_PROPERTY_CONST),
        SD_BUS_PROPERTY("LogsDirectoryAccounting", "b", bus_property_get_bool, offsetof(ExecContext, directories[EXEC_DIRECTORY_LOGS].exec_quota.quota_accounting), SD_BUS_VTABLE_PROPERTY_CONST),
        SD_BUS_PROPERTY("LogsDirectoryQuota", "(tus)", property_get_exec_quota, offsetof(ExecContext, directories[EXEC_DIRECTORY_LOGS].exec_quota), SD_BUS_VTABLE_PROPERTY_CONST),
        SD_BUS_PROPERTY("LogsDirectory", "as", property_get_exec_dir, offsetof(ExecContext, directories[EXEC_DIRECTORY_LOGS]), SD_BUS_VTABLE_PROPERTY_CONST),
        SD_BUS_PROPERTY("ConfigurationDirectorySymlink", "a(sst)", property_get_exec_dir_symlink, offsetof(ExecContext, directories[EXEC_DIRECTORY_CONFIGURATION]), SD_BUS_VTABLE_PROPERTY_CONST),
        SD_BUS_PROPERTY("ConfigurationDirectoryMode", "u", bus_property_get_mode, offsetof(ExecContext, directories[EXEC_DIRECTORY_CONFIGURATION].mode), SD_BUS_VTABLE_PROPERTY_CONST),
        SD_BUS_PROPERTY("ConfigurationDirectory", "as", property_get_exec_dir, offsetof(ExecContext, directories[EXEC_DIRECTORY_CONFIGURATION]), SD_BUS_VTABLE_PROPERTY_CONST),
        SD_BUS_PROPERTY("TimeoutCleanUSec", "t", bus_property_get_usec, offsetof(ExecContext, timeout_clean_usec), SD_BUS_VTABLE_PROPERTY_CONST),
        SD_BUS_PROPERTY("MemoryDenyWriteExecute", "b", bus_property_get_bool, offsetof(ExecContext, memory_deny_write_execute), SD_BUS_VTABLE_PROPERTY_CONST),
        SD_BUS_PROPERTY("RestrictRealtime", "b", bus_property_get_bool, offsetof(ExecContext, restrict_realtime), SD_BUS_VTABLE_PROPERTY_CONST),
        SD_BUS_PROPERTY("RestrictSUIDSGID", "b", bus_property_get_bool, offsetof(ExecContext, restrict_suid_sgid), SD_BUS_VTABLE_PROPERTY_CONST),
        SD_BUS_PROPERTY("RestrictNamespaces", "t", bus_property_get_ulong, offsetof(ExecContext, restrict_namespaces), SD_BUS_VTABLE_PROPERTY_CONST),
        SD_BUS_PROPERTY("DelegateNamespaces", "t", bus_property_get_ulong, offsetof(ExecContext, delegate_namespaces), SD_BUS_VTABLE_PROPERTY_CONST),
        SD_BUS_PROPERTY("RestrictFileSystems", "(bas)", property_get_restrict_filesystems, 0, SD_BUS_VTABLE_PROPERTY_CONST),
        SD_BUS_PROPERTY("BindPaths", "a(ssbt)", property_get_bind_paths, 0, SD_BUS_VTABLE_PROPERTY_CONST),
```

`src/core/dbus-execute.c` 第 1375-1425 行是执行上下文属性表的一段：`PrivateMounts`、`PrivateIPC`、`PrivatePIDs`、`ProtectHome`、`ProtectSystem` 以字符串或布尔导出，`SELinuxContext`、`AppArmorProfile`、`SmackProcessLabel` 以 `(bs)` 结构导出，`NoNewPrivileges`、`SystemCallFilter`、`SystemCallArchitectures`、`SystemCallErrorNumber`、`SystemCallLog`、`LockPersonality`、`RestrictAddressFamilies`、`IOUringFilter` 与 `RestrictNamespaces`、`DelegateNamespaces`、`RestrictFileSystems` 均有对应属性。属性只读（`SD_BUS_VTABLE_PROPERTY_CONST`），写入必须走临时单元路径。

### 18. SystemCallFilter 临时属性的写入与落盘

原文件 `src/core/dbus-execute.c` L2880-2960：
```c
        if (streq(name, "SystemCallFilter")) {
                int allow_list;
                _cleanup_strv_free_ char **l = NULL;

                r = sd_bus_message_enter_container(message, 'r', "bas");
                if (r < 0)
                        return r;

                r = sd_bus_message_read(message, "b", &allow_list);
                if (r < 0)
                        return r;

                r = sd_bus_message_read_strv(message, &l);
                if (r < 0)
                        return r;

                r = sd_bus_message_exit_container(message);
                if (r < 0)
                        return r;

                if (!UNIT_WRITE_FLAGS_NOOP(flags)) {
                        _cleanup_free_ char *joined = NULL;
                        SeccompParseFlags invert_flag = allow_list ? 0 : SECCOMP_PARSE_INVERT;

                        if (strv_isempty(l)) {
                                c->syscall_allow_list = false;
                                c->syscall_filter = hashmap_free(c->syscall_filter);

                                unit_write_settingf(u, flags, name, "SystemCallFilter=");
                                return 1;
                        }

                        if (!c->syscall_filter) {
                                c->syscall_filter = hashmap_new(/* hash_ops= */ NULL);
                                if (!c->syscall_filter)
                                        return log_oom();

                                c->syscall_allow_list = allow_list;

                                if (c->syscall_allow_list) {
                                        r = seccomp_parse_syscall_filter("@default",
                                                                         -1,
                                                                         c->syscall_filter,
                                                                         SECCOMP_PARSE_PERMISSIVE |
                                                                         SECCOMP_PARSE_ALLOW_LIST,
                                                                         u->id,
                                                                         /* filename= */ NULL, /* line= */ 0);
                                        if (r < 0)
                                                return r;
                                }
                        }

                        STRV_FOREACH(s, l) {
                                _cleanup_free_ char *n = NULL;
                                int e;

                                r = parse_syscall_and_errno(*s, &n, &e);
                                if (r < 0)
                                        return r;

                                if (allow_list && e >= 0)
                                        return -EINVAL;

                                r = seccomp_parse_syscall_filter(n,
                                                                 e,
                                                                 c->syscall_filter,
                                                                 SECCOMP_PARSE_LOG | SECCOMP_PARSE_PERMISSIVE |
                                                                 invert_flag |
                                                                 (c->syscall_allow_list ? SECCOMP_PARSE_ALLOW_LIST : 0),
                                                                 u->id,
                                                                 /* filename= */ NULL, /* line= */ 0);
                                if (r < 0)
                                        return r;
                        }

                        joined = strv_join(l, " ");
                        if (!joined)
                                return -ENOMEM;

                        unit_write_settingf(u, flags, name, "SystemCallFilter=%s%s", allow_list ? "" : "~", joined);
                }
```

第 2880-2960 行处理通过 D-Bus 设置的 `SystemCallFilter` 临时属性：空列表时清空过滤表并写入空的 `SystemCallFilter=`；首次非空时新建哈希表并记录是白名单还是黑名单，白名单会先以宽松模式装入 `@default` 组；随后逐项解析“系统调用名加可选错误码”，白名单模式下带错误码的条目直接返回 `-EINVAL`；最后把合并后的字符串以 `SystemCallFilter=` 或 `SystemCallFilter=~` 形式写回单元设置文件。

### 19. cgroup_apply_devices 的设备访问控制

原文件 `src/core/cgroup.c` L1415-1485：
```c
static int cgroup_apply_devices(Unit *u) {
        _cleanup_(bpf_program_freep) BPFProgram *prog = NULL;
        CGroupContext *c;
        CGroupDevicePolicy policy;
        int r;

        assert_se(c = unit_get_cgroup_context(u));

        CGroupRuntime *crt = unit_get_cgroup_runtime(u);
        if (!crt || !crt->cgroup_path)
                return -EOWNERDEAD;

        policy = c->device_policy;

        r = bpf_devices_cgroup_init(&prog, policy, c->device_allow);
        if (r < 0)
                return log_unit_warning_errno(u, r, "Failed to initialize device control bpf program: %m");

        bool allow_list_static = policy == CGROUP_DEVICE_POLICY_CLOSED ||
                (policy == CGROUP_DEVICE_POLICY_AUTO && c->device_allow);

        bool any = false;
        if (allow_list_static) {
                r = bpf_devices_allow_list_static(prog, crt->cgroup_path);
                if (r > 0)
                        any = true;
        }

        LIST_FOREACH(device_allow, a, c->device_allow) {
                const char *val;

                if (a->permissions == 0)
                        continue;

                if (path_startswith(a->path, "/dev/"))
                        r = bpf_devices_allow_list_device(prog, crt->cgroup_path, a->path, a->permissions);
                else if ((val = startswith(a->path, "block-")))
                        r = bpf_devices_allow_list_major(prog, crt->cgroup_path, val, 'b', a->permissions);
                else if ((val = startswith(a->path, "char-")))
                        r = bpf_devices_allow_list_major(prog, crt->cgroup_path, val, 'c', a->permissions);
                else {
                        log_unit_debug(u, "Ignoring device '%s' while writing cgroup attribute.", a->path);
                        continue;
                }

                if (r > 0)
                        any = true;
        }

        if (prog && !any) {
                log_unit_warning(u, "No devices matched by device filter.");

                /* The kernel verifier would reject a program we would build with the normal intro and outro
                   but no allow-listing rules (outro would contain an unreachable instruction for successful
                   return). */
                policy = CGROUP_DEVICE_POLICY_STRICT;
        }

        r = bpf_devices_apply_policy(&prog, policy, any, crt->cgroup_path, &crt->bpf_device_control_installed);
        if (r < 0) {
                static bool warned = false;

                log_full_errno(warned ? LOG_DEBUG : LOG_WARNING, r,
                               "Unit %s configures device ACL, but the local system doesn't seem to support the BPF-based device controller.\n"
                               "Proceeding WITHOUT applying ACL (all devices will be accessible)!\n"
                               "(This warning is only shown for the first loaded unit using device ACL.)", u->id);

                warned = true;
        }
        return r;
}
```

`src/core/cgroup.c` 第 1415-1485 行的 `cgroup_apply_devices` 用 BPF 程序实现设备访问控制：按策略初始化程序，在 `closed` 策略或 `auto` 策略且存在条目时装入静态白名单，再逐条处理 `DeviceAllow=`（`/dev/` 路径、`block-` 与 `char-` 设备组，其它形式只记调试日志并跳过）。若没有任何规则命中则把策略降级为 `strict`（注释说明内核校验器会拒绝没有白名单规则的程序）。应用失败时只对第一个使用设备 ACL 的单元打印警告，并明确写着“继续执行但不应用 ACL（所有设备可访问）”。

### 20. cgroup_context_apply 的控制器属性写入

原文件 `src/core/cgroup.c` L1498-1599：
```c
static void cgroup_context_apply(
                Unit *u,
                CGroupMask apply_mask,
                ManagerState state) {

        bool is_host_root, is_local_root;
        CGroupContext *c;
        int r;

        assert(u);

        /* Nothing to do? Exit early! */
        if (apply_mask == 0)
                return;

        /* Some cgroup attributes are not supported on the host root cgroup, hence silently ignore them here. And other
         * attributes should only be managed for cgroups further down the tree. */
        is_local_root = unit_has_name(u, SPECIAL_ROOT_SLICE);
        is_host_root = unit_has_host_root_cgroup(u);

        assert_se(c = unit_get_cgroup_context(u));

        CGroupRuntime *crt = unit_get_cgroup_runtime(u);
        if (!crt || !crt->cgroup_path)
                return;

        /* We generally ignore errors caused by read-only mounted cgroup trees (assuming we are running in a container
         * then), and missing cgroups, i.e. EROFS and ENOENT. */

        /* These attributes don't exist on the host cgroup root. */
        if ((apply_mask & CGROUP_MASK_CPU) && !is_local_root) {
                uint64_t weight;

                if (cgroup_context_has_cpu_weight(c))
                        weight = cgroup_context_cpu_weight(c, state);
                else
                        weight = CGROUP_WEIGHT_DEFAULT;

                cgroup_apply_cpu_idle(u, weight);
                cgroup_apply_cpu_weight(u, weight);
                cgroup_apply_cpu_quota(u, c->cpu_quota_per_sec_usec, c->cpu_quota_period_usec);
        }

        if ((apply_mask & CGROUP_MASK_CPUSET) && !is_local_root) {
                cgroup_apply_cpuset(u, "cpuset.cpus", cgroup_context_allowed_cpus(c, state));
                cgroup_apply_cpuset(u, "cpuset.mems", cgroup_context_allowed_mems(c, state));

                if (c->cpuset_partition >= 0)
                        cgroup_apply_cpuset_partition(u, "cpuset.cpus.partition", cpuset_partition_to_string(c->cpuset_partition));
        }

        /* The 'io' controller attributes are not exported on the host's root cgroup (being a pure cgroup v2
         * controller), and in case of containers we want to leave control of these attributes to the container manager
         * (and we couldn't access that stuff anyway, even if we tried if proper delegation is used). */
        if ((apply_mask & CGROUP_MASK_IO) && !is_local_root) {
                bool has_io;
                uint64_t weight;

                has_io = cgroup_context_has_io_config(c);

                if (has_io)
                        weight = cgroup_context_io_weight(c, state);
                else
                        weight = CGROUP_WEIGHT_DEFAULT;

                set_io_weight(u, weight);

                if (has_io) {
                        LIST_FOREACH(device_weights, w, c->io_device_weights)
                                cgroup_apply_io_device_weight(u, w->path, w->weight);

                        LIST_FOREACH(device_limits, limit, c->io_device_limits)
                                cgroup_apply_io_device_limit(u, limit->path, limit->limits);

                        LIST_FOREACH(device_latencies, latency, c->io_device_latencies)
                                cgroup_apply_io_device_latency(u, latency->path, latency->target_usec);
                }
        }

        /* 'memory' attributes do not exist on the root cgroup. */
        if ((apply_mask & CGROUP_MASK_MEMORY) && !is_local_root) {
                uint64_t low = CGROUP_LIMIT_MIN, max = CGROUP_LIMIT_MAX, swap_max = CGROUP_LIMIT_MAX, zswap_max = CGROUP_LIMIT_MAX, high = CGROUP_LIMIT_MAX;

                if (cgroup_context_has_memory_config(c)) {
                        bool startup = IN_SET(state, MANAGER_STARTING, MANAGER_INITIALIZING, MANAGER_STOPPING);

                        low = startup && c->startup_memory_low_set ? c->startup_memory_low : c->memory_low;
                        high = startup && c->startup_memory_high_set ? c->startup_memory_high : c->memory_high;
                        max = startup && c->startup_memory_max_set ? c->startup_memory_max : c->memory_max;
                        swap_max = startup && c->startup_memory_swap_max_set ? c->startup_memory_swap_max : c->memory_swap_max;
                        zswap_max = startup && c->startup_memory_zswap_max_set ? c->startup_memory_zswap_max : c->memory_zswap_max;
                }

                cgroup_apply_memory_limit(u, "memory.min", c->memory_min);
                cgroup_apply_memory_limit(u, "memory.low", low);
                cgroup_apply_memory_limit(u, "memory.high", high);
                cgroup_apply_memory_limit(u, "memory.max", max);
                cgroup_apply_memory_limit(u, "memory.swap.max", swap_max);
                cgroup_apply_memory_limit(u, "memory.zswap.max", zswap_max);

                (void) set_attribute_and_warn(u, "memory.oom.group", one_zero(c->memory_oom_group));
                (void) set_attribute_and_warn(u, "memory.zswap.writeback", one_zero(c->memory_zswap_writeback));
```

第 1498-1599 行的 `cgroup_context_apply` 在掩码为零时直接返回，并把主机根 cgroup 与本地根 slice 区别对待（这些属性在主机根上不存在故静默忽略）；注释说明一般忽略只读挂载的 cgroup 树与缺失 cgroup 造成的 EROFS 与 ENOENT。随后按控制器分批写入：CPU 权重与配额、cpuset 与分区、IO 权重与设备级限制，内存部分在启动阶段优先使用 `startup_*` 变体，并写入 `memory.min`、`memory.low`、`memory.high`、`memory.max`、`memory.swap.max`、`memory.zswap.max` 与 `memory.oom.group`。
