# 拆解注释 05：WASI/SSP、共享堆、线程与构建安全

本篇围绕 WAMR 标签 `WAMR-2.4.6`（固定提交 `0fa421193212b3fb45c7f59ec53662cc2851fcc7`，取得与归档日期 2026-12-23）的 WASI 原生包装、权限位定义、SSP 头与路径/文件/套接字实现、共享堆包装与构建片段、libc-builtin 字符串转换、pthread 与 WASI 线程入口校验、POSIX 平台内存映射，以及 CMake 默认开关和安全/内存文档，节选 28 处上游源码与文档并逐段说明。所有路径相对归档目录 `上游原文/wamr-2.4.6/`，代码块由构建脚本按 1-based 闭区间逐行抽取，未改动任何字符；核对入口见 [上游原文说明](../上游原文/README.md) 与 [SHA256SUMS.txt](../上游原文/SHA256SUMS.txt)。全部内容为静态阅读，未安装、未编译、未启动或执行 WAMR、WASI、SSP、CMake 或任何依赖，未运行任何系统调用、文件/网络操作或测试，结论未执行、未实测。

## 一、WASI 包装层与权限位

### 1. `libc_wasi_wrapper.c` 的地址转换与校验宏

原文件 `core/iwasm/libraries/libc-wasi/libc_wasi_wrapper.c` L20-53：
```
#define get_module_inst(exec_env) \
    wasm_runtime_get_module_inst(exec_env)

#define get_wasi_ctx(module_inst) \
    wasm_runtime_get_wasi_ctx(module_inst)

#define validate_app_addr(offset, size) \
    wasm_runtime_validate_app_addr(module_inst, offset, size)

#define validate_native_addr(addr, size) \
    wasm_runtime_validate_native_addr(module_inst, addr, size)

#define addr_app_to_native(offset) \
    wasm_runtime_addr_app_to_native(module_inst, offset)

#define addr_native_to_app(ptr) \
    wasm_runtime_addr_native_to_app(module_inst, ptr)

#define module_malloc(size, p_native_addr) \
    wasm_runtime_module_malloc(module_inst, size, p_native_addr)

#define module_free(offset) \
    wasm_runtime_module_free(module_inst, offset)
/* clang-format on */

typedef struct wasi_prestat_app {
    wasi_preopentype_t pr_type;
    uint32 pr_name_len;
} wasi_prestat_app_t;

typedef struct iovec_app {
    uint32 buf_offset;
    uint32 buf_len;
} iovec_app_t;
```

这些宏封装从 guest 应用地址到宿主指针的转换：先用 `validate_app_addr` 或 `validate_app_str_addr` 检查偏移与长度，再调用地址转换函数；失败时返回错误码或跳转到统一错误出口。WASI 包装层所有导入函数只通过这组宏接触 guest 内存，避免直接解引用未经检查的偏移。

### 2. `wasi_fd_read` 校验 iovec/nread 并逐字段快照

原文件 `core/iwasm/libraries/libc-wasi/libc_wasi_wrapper.c` L477-534：
```
wasi_fd_read(wasm_exec_env_t exec_env, wasi_fd_t fd,
             const iovec_app_t *iovec_app, uint32 iovs_len, uint32 *nread_app)
{
    wasm_module_inst_t module_inst = get_module_inst(exec_env);
    wasi_ctx_t wasi_ctx = get_wasi_ctx(module_inst);
    struct fd_table *curfds = wasi_ctx_get_curfds(wasi_ctx);
    wasi_iovec_t *iovec, *iovec_begin;
    uint64 total_size;
    size_t nread;
    uint32 i;
    wasi_errno_t err;

    if (!wasi_ctx)
        return (wasi_errno_t)-1;

    total_size = sizeof(iovec_app_t) * (uint64)iovs_len;
    if (!validate_native_addr(nread_app, (uint64)sizeof(uint32))
        || total_size >= UINT32_MAX
        || !validate_native_addr((void *)iovec_app, total_size))
        return (wasi_errno_t)-1;

    total_size = sizeof(wasi_iovec_t) * (uint64)iovs_len;
    if (total_size == 0) {
        total_size = 1; /* avoid user-triggered 0-sized allocation */
    }
    if (total_size >= UINT32_MAX
        || !(iovec_begin = wasm_runtime_malloc((uint32)total_size)))
        return (wasi_errno_t)-1;

    iovec = iovec_begin;

    for (i = 0; i < iovs_len; i++, iovec_app++, iovec++) {
        /* read each field once, the guest may modify it at any time */
        uint32 buf_offset = iovec_app->buf_offset;
        uint32 buf_len = iovec_app->buf_len;

        if (!validate_app_addr((uint64)buf_offset, (uint64)buf_len)) {
            err = (wasi_errno_t)-1;
            goto fail;
        }
        iovec->buf = (void *)addr_app_to_native((uint64)buf_offset);
        iovec->buf_len = buf_len;
    }

    err = wasmtime_ssp_fd_read(exec_env, curfds, fd, iovec_begin, iovs_len,
                               &nread);
    if (err)
        goto fail;

    *nread_app = (uint32)nread;

    /* success */
    err = 0;

fail:
    wasm_runtime_free(iovec_begin);
    return err;
}
```

`wasi_fd_read` 先校验 `nread` 指针与 iovec 数组范围，使用 `snapshot_iovec_app` 把 guest 的 iovec 数组一次性复制到宿主缓冲，再调用 `allocate_iovec_app_buffer` 为每个缓冲区分配宿主暂存区并调用 SSP 读函数。代码注释强调在多线程下 guest 可在任意时刻修改 iovec 数组，因此后续检查与拷贝必须只用快照而不再读取 guest 原数组。

### 3. `wasi_fd_write` 的 iovec 快照、逐段写与长度回写

原文件 `core/iwasm/libraries/libc-wasi/libc_wasi_wrapper.c` L652-710：
```
wasi_fd_write(wasm_exec_env_t exec_env, wasi_fd_t fd,
              const iovec_app_t *iovec_app, uint32 iovs_len,
              uint32 *nwritten_app)
{
    wasm_module_inst_t module_inst = get_module_inst(exec_env);
    wasi_ctx_t wasi_ctx = get_wasi_ctx(module_inst);
    struct fd_table *curfds = wasi_ctx_get_curfds(wasi_ctx);
    wasi_ciovec_t *ciovec, *ciovec_begin;
    uint64 total_size;
    size_t nwritten;
    uint32 i;
    wasi_errno_t err;

    if (!wasi_ctx)
        return (wasi_errno_t)-1;

    total_size = sizeof(iovec_app_t) * (uint64)iovs_len;
    if (!validate_native_addr(nwritten_app, (uint64)sizeof(uint32))
        || total_size >= UINT32_MAX
        || !validate_native_addr((void *)iovec_app, total_size))
        return (wasi_errno_t)-1;

    total_size = sizeof(wasi_ciovec_t) * (uint64)iovs_len;
    if (total_size == 0) {
        total_size = 1; /* avoid user-triggered 0-sized allocation */
    }
    if (total_size >= UINT32_MAX
        || !(ciovec_begin = wasm_runtime_malloc((uint32)total_size)))
        return (wasi_errno_t)-1;

    ciovec = ciovec_begin;

    for (i = 0; i < iovs_len; i++, iovec_app++, ciovec++) {
        /* read each field once, the guest may modify it at any time */
        uint32 buf_offset = iovec_app->buf_offset;
        uint32 buf_len = iovec_app->buf_len;

        if (!validate_app_addr((uint64)buf_offset, (uint64)buf_len)) {
            err = (wasi_errno_t)-1;
            goto fail;
        }
        ciovec->buf = (char *)addr_app_to_native((uint64)buf_offset);
        ciovec->buf_len = buf_len;
    }

    err = wasmtime_ssp_fd_write(exec_env, curfds, fd, ciovec_begin, iovs_len,
                                &nwritten);
    if (err)
        goto fail;

    *nwritten_app = (uint32)nwritten;

    /* success */
    err = 0;

fail:
    wasm_runtime_free(ciovec_begin);
    return err;
}
```

`wasi_fd_write` 同样先对 iovec 与 `nwritten` 做地址校验，把 guest iovec 数组快照到宿主内存，再校验每个缓冲区段偏移与长度并把内容写入宿主缓冲后交给 SSP；写成功后把实际写入字节数写回 guest 的 `nwritten`。快照策略防止并发线程在检查后替换 iovec 导致越界或 TOCTOU。

### 4. `wasi_path_open` 的参数校验与打开标志转换

原文件 `core/iwasm/libraries/libc-wasi/libc_wasi_wrapper.c` L775-799：
```
wasi_path_open(wasm_exec_env_t exec_env, wasi_fd_t dirfd,
               wasi_lookupflags_t dirflags, const char *path, uint32 path_len,
               wasi_oflags_t oflags, wasi_rights_t fs_rights_base,
               wasi_rights_t fs_rights_inheriting, wasi_fdflags_t fs_flags,
               wasi_fd_t *fd_app)
{
    wasm_module_inst_t module_inst = get_module_inst(exec_env);
    wasi_ctx_t wasi_ctx = get_wasi_ctx(module_inst);
    struct fd_table *curfds = wasi_ctx_get_curfds(wasi_ctx);
    wasi_fd_t fd = (wasi_fd_t)-1; /* set fd_app -1 if path open failed */
    wasi_errno_t err;

    if (!wasi_ctx)
        return (wasi_errno_t)-1;

    if (!validate_native_addr(fd_app, (uint64)sizeof(wasi_fd_t)))
        return (wasi_errno_t)-1;

    err = wasmtime_ssp_path_open(exec_env, curfds, dirfd, dirflags, path,
                                 path_len, oflags, fs_rights_base,
                                 fs_rights_inheriting, fs_flags, &fd);

    *fd_app = fd;
    return err;
}
```

包装函数校验路径字符串的 guest 地址、长度与 `path_open` 输出 fd 指针，把 WASI 的打开标志映射为 SSP 使用的标志位，再调用 `wasmtime_ssp_path_open`。路径长度与字符串边界在进入 SSP 前先校验，避免宿主在解析路径时越过线性内存。

### 5. Guest iovec 快照与每段缓冲区累计分配的辅助函数

原文件 `core/iwasm/libraries/libc-wasi/libc_wasi_wrapper.c` L2040-2102：
```
/**
 * Copy the guest iovec array into host memory in one pass. The guest may
 * modify the array at any time through another wasm thread, so all checks and
 * copies must use this snapshot instead of reading the guest array again.
 */
static wasi_errno_t
snapshot_iovec_app(wasm_module_inst_t module_inst, const iovec_app_t *data,
                   uint32 data_len, iovec_app_t **snapshot_ptr)
{
    uint64 total_size = sizeof(iovec_app_t) * (uint64)data_len;
    iovec_app_t *snapshot;

    if (data_len == 0) {
        return __WASI_EINVAL;
    }

    if (total_size >= UINT32_MAX
        || !validate_native_addr((void *)data, total_size))
        return __WASI_EINVAL;

    if (!(snapshot = wasm_runtime_malloc((uint32)total_size)))
        return __WASI_ENOMEM;

    bh_memcpy_s(snapshot, (uint32)total_size, data, (uint32)total_size);

    *snapshot_ptr = snapshot;
    return __WASI_ESUCCESS;
}

/* data is a host snapshot made by snapshot_iovec_app() */
static wasi_errno_t
allocate_iovec_app_buffer(wasm_module_inst_t module_inst,
                          const iovec_app_t *data, uint32 data_len,
                          uint8 **buf_ptr, uint64 *buf_len)
{
    uint64 total_size = 0;
    uint32 i;
    uint8 *buf_begin = NULL;

    if (data_len == 0) {
        return __WASI_EINVAL;
    }

    for (total_size = 0, i = 0; i < data_len; i++, data++) {
        if (!validate_app_addr((uint64)data->buf_offset, (uint64)data->buf_len))
            return __WASI_EINVAL;
        total_size += data->buf_len;
    }

    if (total_size == 0) {
        return __WASI_EINVAL;
    }

    if (total_size >= UINT32_MAX
        || !(buf_begin = wasm_runtime_malloc((uint32)total_size))) {
        return __WASI_ENOMEM;
    }

    *buf_len = total_size;
    *buf_ptr = buf_begin;

    return __WASI_ESUCCESS;
}
```

`snapshot_iovec_app` 对 `data_len == 0` 返回 `EINVAL`，用 64 位乘法检查数组字节数是否达到 `UINT32_MAX`，再以 `validate_native_addr` 确认 guest iovec 数组整体可读并用 `bh_memcpy_s` 复制到宿主堆；`allocate_iovec_app_buffer` 遍历快照逐段 `validate_app_addr` 并累加长度，拒绝零长度与超过 `UINT32_MAX` 的总分配。两个函数把 iovec 的数组边界与每段数据边界分开校验。

### 6. WASI 导入符号表与签名列表

原文件 `core/iwasm/libraries/libc-wasi/libc_wasi_wrapper.c` L2398-2493：
```
static NativeSymbol native_symbols_libc_wasi[] = {
    REG_NATIVE_FUNC(args_get, "(**)i"),
    REG_NATIVE_FUNC(args_sizes_get, "(**)i"),
    REG_NATIVE_FUNC(clock_res_get, "(i*)i"),
    REG_NATIVE_FUNC(clock_time_get, "(iI*)i"),
    REG_NATIVE_FUNC(environ_get, "(**)i"),
    REG_NATIVE_FUNC(environ_sizes_get, "(**)i"),
    REG_NATIVE_FUNC(fd_prestat_get, "(i*)i"),
    REG_NATIVE_FUNC(fd_prestat_dir_name, "(i*~)i"),
    REG_NATIVE_FUNC(fd_close, "(i)i"),
    REG_NATIVE_FUNC(fd_datasync, "(i)i"),
    REG_NATIVE_FUNC(fd_pread, "(i*iI*)i"),
    REG_NATIVE_FUNC(fd_pwrite, "(i*iI*)i"),
    REG_NATIVE_FUNC(fd_read, "(i*i*)i"),
    REG_NATIVE_FUNC(fd_renumber, "(ii)i"),
    REG_NATIVE_FUNC(fd_seek, "(iIi*)i"),
    REG_NATIVE_FUNC(fd_tell, "(i*)i"),
    REG_NATIVE_FUNC(fd_fdstat_get, "(i*)i"),
    REG_NATIVE_FUNC(fd_fdstat_set_flags, "(ii)i"),
    REG_NATIVE_FUNC(fd_fdstat_set_rights, "(iII)i"),
    REG_NATIVE_FUNC(fd_sync, "(i)i"),
    REG_NATIVE_FUNC(fd_write, "(i*i*)i"),
    REG_NATIVE_FUNC(fd_advise, "(iIIi)i"),
    REG_NATIVE_FUNC(fd_allocate, "(iII)i"),
    REG_NATIVE_FUNC(path_create_directory, "(i*~)i"),
    REG_NATIVE_FUNC(path_link, "(ii*~i*~)i"),
    REG_NATIVE_FUNC(path_open, "(ii*~iIIi*)i"),
    REG_NATIVE_FUNC(fd_readdir, "(i*~I*)i"),
    REG_NATIVE_FUNC(path_readlink, "(i*~*~*)i"),
    REG_NATIVE_FUNC(path_rename, "(i*~i*~)i"),
    REG_NATIVE_FUNC(fd_filestat_get, "(i*)i"),
    REG_NATIVE_FUNC(fd_filestat_set_times, "(iIIi)i"),
    REG_NATIVE_FUNC(fd_filestat_set_size, "(iI)i"),
    REG_NATIVE_FUNC(path_filestat_get, "(ii*~*)i"),
    REG_NATIVE_FUNC(path_filestat_set_times, "(ii*~IIi)i"),
    REG_NATIVE_FUNC(path_symlink, "(*~i*~)i"),
    REG_NATIVE_FUNC(path_unlink_file, "(i*~)i"),
    REG_NATIVE_FUNC(path_remove_directory, "(i*~)i"),
    REG_NATIVE_FUNC(poll_oneoff, "(**i*)i"),
    REG_NATIVE_FUNC(proc_exit, "(i)"),
    REG_NATIVE_FUNC(proc_raise, "(i)i"),
    REG_NATIVE_FUNC(random_get, "(*~)i"),
    REG_NATIVE_FUNC(sock_accept, "(ii*)i"),
    REG_NATIVE_FUNC(sock_addr_local, "(i*)i"),
    REG_NATIVE_FUNC(sock_addr_remote, "(i*)i"),
    REG_NATIVE_FUNC(sock_addr_resolve, "($$**i*)i"),
    REG_NATIVE_FUNC(sock_bind, "(i*)i"),
    REG_NATIVE_FUNC(sock_close, "(i)i"),
    REG_NATIVE_FUNC(sock_connect, "(i*)i"),
    REG_NATIVE_FUNC(sock_get_broadcast, "(i*)i"),
    REG_NATIVE_FUNC(sock_get_keep_alive, "(i*)i"),
    REG_NATIVE_FUNC(sock_get_linger, "(i**)i"),
    REG_NATIVE_FUNC(sock_get_recv_buf_size, "(i*)i"),
    REG_NATIVE_FUNC(sock_get_recv_timeout, "(i*)i"),
    REG_NATIVE_FUNC(sock_get_reuse_addr, "(i*)i"),
    REG_NATIVE_FUNC(sock_get_reuse_port, "(i*)i"),
    REG_NATIVE_FUNC(sock_get_send_buf_size, "(i*)i"),
    REG_NATIVE_FUNC(sock_get_send_timeout, "(i*)i"),
    REG_NATIVE_FUNC(sock_get_tcp_fastopen_connect, "(i*)i"),
    REG_NATIVE_FUNC(sock_get_tcp_keep_idle, "(i*)i"),
    REG_NATIVE_FUNC(sock_get_tcp_keep_intvl, "(i*)i"),
    REG_NATIVE_FUNC(sock_get_tcp_no_delay, "(i*)i"),
    REG_NATIVE_FUNC(sock_get_tcp_quick_ack, "(i*)i"),
    REG_NATIVE_FUNC(sock_get_ip_multicast_loop, "(ii*)i"),
    REG_NATIVE_FUNC(sock_get_ip_multicast_ttl, "(i*)i"),
    REG_NATIVE_FUNC(sock_get_ip_ttl, "(i*)i"),
    REG_NATIVE_FUNC(sock_get_ipv6_only, "(i*)i"),
    REG_NATIVE_FUNC(sock_listen, "(ii)i"),
    REG_NATIVE_FUNC(sock_open, "(iii*)i"),
    REG_NATIVE_FUNC(sock_recv, "(i*ii**)i"),
    REG_NATIVE_FUNC(sock_recv_from, "(i*ii**)i"),
    REG_NATIVE_FUNC(sock_send, "(i*ii*)i"),
    REG_NATIVE_FUNC(sock_send_to, "(i*ii**)i"),
    REG_NATIVE_FUNC(sock_set_broadcast, "(ii)i"),
    REG_NATIVE_FUNC(sock_set_keep_alive, "(ii)i"),
    REG_NATIVE_FUNC(sock_set_linger, "(iii)i"),
    REG_NATIVE_FUNC(sock_set_recv_buf_size, "(ii)i"),
    REG_NATIVE_FUNC(sock_set_recv_timeout, "(iI)i"),
    REG_NATIVE_FUNC(sock_set_reuse_addr, "(ii)i"),
    REG_NATIVE_FUNC(sock_set_reuse_port, "(ii)i"),
    REG_NATIVE_FUNC(sock_set_send_buf_size, "(ii)i"),
    REG_NATIVE_FUNC(sock_set_send_timeout, "(iI)i"),
    REG_NATIVE_FUNC(sock_set_tcp_fastopen_connect, "(ii)i"),
    REG_NATIVE_FUNC(sock_set_tcp_keep_idle, "(ii)i"),
    REG_NATIVE_FUNC(sock_set_tcp_keep_intvl, "(ii)i"),
    REG_NATIVE_FUNC(sock_set_tcp_no_delay, "(ii)i"),
    REG_NATIVE_FUNC(sock_set_tcp_quick_ack, "(ii)i"),
    REG_NATIVE_FUNC(sock_set_ip_multicast_loop, "(iii)i"),
    REG_NATIVE_FUNC(sock_set_ip_multicast_ttl, "(ii)i"),
    REG_NATIVE_FUNC(sock_set_ip_add_membership, "(i*i)i"),
    REG_NATIVE_FUNC(sock_set_ip_drop_membership, "(i*i)i"),
    REG_NATIVE_FUNC(sock_set_ip_ttl, "(ii)i"),
    REG_NATIVE_FUNC(sock_set_ipv6_only, "(ii)i"),
    REG_NATIVE_FUNC(sock_shutdown, "(ii)i"),
    REG_NATIVE_FUNC(sched_yield, "()i"),
};
```

`native_symbols_libc_wasi[]` 以“名称 + 签名字符串 + 函数指针”列出 WASI snapshot 接口，签名中 `i`/`I`/`*` 等字符分别描述整数、指针与上下文参数。`get_libc_wasi_export_apis` 返回该表并写出元素数量，供 `wasm_native_init` 注册到 `wasi_unstable` 与 `wasi_snapshot_preview1` 模块名下；实际绑定时还会经过 `check_symbol_signature` 校验。

### 7. `rights.h` 的 `RIGHTS_ALL` 与标准 fd、目录、文件、套接字、TTY 权限集合

原文件 `core/iwasm/libraries/libc-wasi/sandboxed-system-primitives/src/rights.h` L1-113：
```
// Part of the Wasmtime Project, under the Apache License v2.0 with LLVM
// Exceptions. See
// https://github.com/bytecodealliance/wasmtime/blob/main/LICENSE for license
// information.
//
// Significant parts of this file are derived from cloudabi-utils. See
// https://github.com/bytecodealliance/wasmtime/blob/main/lib/wasi/sandboxed-system-primitives/src/LICENSE
// for license information.
//
// The upstream file contains the following copyright notice:
//
// Copyright (c) 2016 Nuxi, https://nuxi.nl/

#ifndef RIGHTS_H
#define RIGHTS_H

/* clang-format off */

#define RIGHTS_ALL                                                         \
  (__WASI_RIGHT_FD_DATASYNC | __WASI_RIGHT_FD_READ |                       \
   __WASI_RIGHT_FD_SEEK | __WASI_RIGHT_FD_FDSTAT_SET_FLAGS |               \
   __WASI_RIGHT_FD_SYNC | __WASI_RIGHT_FD_TELL | __WASI_RIGHT_FD_WRITE |   \
   __WASI_RIGHT_FD_ADVISE | __WASI_RIGHT_FD_ALLOCATE |                     \
   __WASI_RIGHT_PATH_CREATE_DIRECTORY | __WASI_RIGHT_PATH_CREATE_FILE |    \
   __WASI_RIGHT_PATH_LINK_SOURCE | __WASI_RIGHT_PATH_LINK_TARGET |         \
   __WASI_RIGHT_PATH_OPEN | __WASI_RIGHT_FD_READDIR |                      \
   __WASI_RIGHT_PATH_READLINK | __WASI_RIGHT_PATH_RENAME_SOURCE |          \
   __WASI_RIGHT_PATH_RENAME_TARGET | __WASI_RIGHT_PATH_FILESTAT_GET |      \
   __WASI_RIGHT_PATH_FILESTAT_SET_SIZE |                                   \
   __WASI_RIGHT_PATH_FILESTAT_SET_TIMES |                                  \
   __WASI_RIGHT_FD_FILESTAT_GET | __WASI_RIGHT_FD_FILESTAT_SET_TIMES |     \
   __WASI_RIGHT_FD_FILESTAT_SET_SIZE |                                     \
   __WASI_RIGHT_PATH_SYMLINK | __WASI_RIGHT_PATH_UNLINK_FILE |             \
   __WASI_RIGHT_PATH_REMOVE_DIRECTORY |                                    \
   __WASI_RIGHT_POLL_FD_READWRITE | __WASI_RIGHT_SOCK_CONNECT |            \
   __WASI_RIGHT_SOCK_LISTEN | __WASI_RIGHT_SOCK_BIND |                     \
   __WASI_RIGHT_SOCK_ACCEPT | __WASI_RIGHT_SOCK_RECV |                     \
   __WASI_RIGHT_SOCK_SEND | __WASI_RIGHT_SOCK_ADDR_LOCAL |                 \
   __WASI_RIGHT_SOCK_ADDR_REMOTE | __WASI_RIGHT_SOCK_RECV_FROM |           \
   __WASI_RIGHT_SOCK_SEND_TO)


// Block and character device interaction is outside the scope of
// CloudABI. Simply allow everything.
#define RIGHTS_BLOCK_DEVICE_BASE RIGHTS_ALL
#define RIGHTS_BLOCK_DEVICE_INHERITING RIGHTS_ALL
#define RIGHTS_CHARACTER_DEVICE_BASE RIGHTS_ALL
#define RIGHTS_CHARACTER_DEVICE_INHERITING RIGHTS_ALL

#define RIGHTS_STDIN \
  (__WASI_RIGHT_FD_ADVISE | __WASI_RIGHT_FD_FILESTAT_GET | \
  __WASI_RIGHT_FD_READ | __WASI_RIGHT_FD_WRITE | \
  __WASI_RIGHT_POLL_FD_READWRITE)

#define RIGHTS_STDOUT \
  (__WASI_RIGHT_FD_ADVISE | __WASI_RIGHT_FD_DATASYNC | \
  __WASI_RIGHT_FD_FILESTAT_GET | __WASI_RIGHT_FD_SYNC | \
  __WASI_RIGHT_FD_READ | __WASI_RIGHT_FD_WRITE | \
  __WASI_RIGHT_POLL_FD_READWRITE)

#define RIGHTS_STDERR RIGHTS_STDOUT

// Only allow directory operations on directories. Directories can only
// yield file descriptors to other directories and files.
#define RIGHTS_DIRECTORY_BASE                                          \
  (__WASI_RIGHT_FD_FDSTAT_SET_FLAGS | __WASI_RIGHT_FD_SYNC |           \
   __WASI_RIGHT_FD_ADVISE | __WASI_RIGHT_PATH_CREATE_DIRECTORY |       \
   __WASI_RIGHT_PATH_CREATE_FILE | __WASI_RIGHT_PATH_LINK_SOURCE |     \
   __WASI_RIGHT_PATH_LINK_TARGET | __WASI_RIGHT_PATH_OPEN |            \
   __WASI_RIGHT_FD_READDIR | __WASI_RIGHT_PATH_READLINK |              \
   __WASI_RIGHT_PATH_RENAME_SOURCE | __WASI_RIGHT_PATH_RENAME_TARGET | \
   __WASI_RIGHT_PATH_FILESTAT_GET |                                    \
   __WASI_RIGHT_PATH_FILESTAT_SET_SIZE |                               \
   __WASI_RIGHT_PATH_FILESTAT_SET_TIMES |                              \
   __WASI_RIGHT_FD_FILESTAT_GET | __WASI_RIGHT_FD_FILESTAT_SET_TIMES | \
   __WASI_RIGHT_PATH_SYMLINK | __WASI_RIGHT_PATH_UNLINK_FILE |         \
   __WASI_RIGHT_PATH_REMOVE_DIRECTORY |                                \
   __WASI_RIGHT_POLL_FD_READWRITE)
#define RIGHTS_DIRECTORY_INHERITING \
  (RIGHTS_DIRECTORY_BASE | RIGHTS_REGULAR_FILE_BASE)

// Operations that apply to regular files.
#define RIGHTS_REGULAR_FILE_BASE                                           \
  (__WASI_RIGHT_FD_DATASYNC | __WASI_RIGHT_FD_READ |                       \
   __WASI_RIGHT_FD_SEEK | __WASI_RIGHT_FD_FDSTAT_SET_FLAGS |               \
   __WASI_RIGHT_FD_SYNC | __WASI_RIGHT_FD_TELL | __WASI_RIGHT_FD_WRITE |   \
   __WASI_RIGHT_FD_ADVISE | __WASI_RIGHT_FD_ALLOCATE |                     \
   __WASI_RIGHT_FD_FILESTAT_GET | __WASI_RIGHT_FD_FILESTAT_SET_SIZE |      \
   __WASI_RIGHT_FD_FILESTAT_SET_TIMES | __WASI_RIGHT_POLL_FD_READWRITE)
#define RIGHTS_REGULAR_FILE_INHERITING 0

// Operations that apply to sockets and socket pairs.
#define RIGHTS_SOCKET_BASE                                              \
  (__WASI_RIGHT_FD_READ | __WASI_RIGHT_FD_FDSTAT_SET_FLAGS |            \
   __WASI_RIGHT_FD_WRITE | __WASI_RIGHT_FD_FILESTAT_GET |               \
   __WASI_RIGHT_POLL_FD_READWRITE | __WASI_RIGHT_SOCK_CONNECT |         \
   __WASI_RIGHT_SOCK_LISTEN | __WASI_RIGHT_SOCK_BIND |                  \
   __WASI_RIGHT_SOCK_ACCEPT | __WASI_RIGHT_SOCK_RECV |                  \
   __WASI_RIGHT_SOCK_SEND | __WASI_RIGHT_SOCK_ADDR_LOCAL |              \
   __WASI_RIGHT_SOCK_ADDR_REMOTE | __WASI_RIGHT_SOCK_RECV_FROM |        \
   __WASI_RIGHT_SOCK_SEND_TO)
#define RIGHTS_SOCKET_INHERITING RIGHTS_ALL

// Operations that apply to TTYs.
#define RIGHTS_TTY_BASE                                        \
  (__WASI_RIGHT_FD_READ | __WASI_RIGHT_FD_FDSTAT_SET_FLAGS |   \
   __WASI_RIGHT_FD_WRITE | __WASI_RIGHT_FD_FILESTAT_GET |      \
   __WASI_RIGHT_POLL_FD_READWRITE)
#define RIGHTS_TTY_INHERITING 0

/* clang-format on */

#endif
```

该头文件用位操作宏定义 WASI 权限集合：`RIGHTS_ALL` 汇总全部权限位，随后分别给出标准输入、标准输出、标准错误、目录基础权限与可继承权限、普通文件、套接字与 TTY 的默认权限。SSP 在 `fd_table_get_entry` 与 `path_open` 后按对象类型裁剪权限，文件描述符只拥有这些集合规定的操作能力。

### 8. SSP 对外接口声明与参数类型

原文件 `core/iwasm/libraries/libc-wasi/sandboxed-system-primitives/include/wasmtime_ssp.h` L35-100：
```
wasmtime_ssp_args_get(struct argv_environ_values *arg_environ, char **argv,
                      char *argv_buf)
    WASMTIME_SSP_SYSCALL_NAME(args_get) WARN_UNUSED;

__wasi_errno_t
wasmtime_ssp_args_sizes_get(struct argv_environ_values *arg_environ,
                            size_t *argc, size_t *argv_buf_size)
    WASMTIME_SSP_SYSCALL_NAME(args_sizes_get) WARN_UNUSED;

__wasi_errno_t
wasmtime_ssp_environ_get(struct argv_environ_values *arg_environ,
                         char **environs, char *environ_buf)
    WASMTIME_SSP_SYSCALL_NAME(environ_get) WARN_UNUSED;

__wasi_errno_t
wasmtime_ssp_environ_sizes_get(struct argv_environ_values *arg_environ,
                               size_t *environ_count, size_t *environ_buf_size)
    WASMTIME_SSP_SYSCALL_NAME(environ_sizes_get) WARN_UNUSED;

__wasi_errno_t
wasmtime_ssp_fd_prestat_get(struct fd_prestats *prestats, __wasi_fd_t fd,
                            __wasi_prestat_t *buf)
    WASMTIME_SSP_SYSCALL_NAME(fd_prestat_get) WARN_UNUSED;

__wasi_errno_t
wasmtime_ssp_fd_prestat_dir_name(struct fd_prestats *prestats, __wasi_fd_t fd,
                                 char *path, size_t path_len)
    WASMTIME_SSP_SYSCALL_NAME(fd_prestat_dir_name) WARN_UNUSED;

__wasi_errno_t
wasmtime_ssp_fd_close(wasm_exec_env_t exec_env, struct fd_table *curfds,
                      struct fd_prestats *prestats, __wasi_fd_t fd)
    WASMTIME_SSP_SYSCALL_NAME(fd_close) WARN_UNUSED;

__wasi_errno_t
wasmtime_ssp_fd_datasync(wasm_exec_env_t exec_env, struct fd_table *curfds,
                         __wasi_fd_t fd)
    WASMTIME_SSP_SYSCALL_NAME(fd_datasync) WARN_UNUSED;

__wasi_errno_t
wasmtime_ssp_fd_pread(wasm_exec_env_t exec_env, struct fd_table *curfds,
                      __wasi_fd_t fd, const __wasi_iovec_t *iovs,
                      size_t iovs_len, __wasi_filesize_t offset, size_t *nread)
    WASMTIME_SSP_SYSCALL_NAME(fd_pread) WARN_UNUSED;

__wasi_errno_t
wasmtime_ssp_fd_pwrite(wasm_exec_env_t exec_env, struct fd_table *curfds,
                       __wasi_fd_t fd, const __wasi_ciovec_t *iovs,
                       size_t iovs_len, __wasi_filesize_t offset,
                       size_t *nwritten)
    WASMTIME_SSP_SYSCALL_NAME(fd_pwrite) WARN_UNUSED;

__wasi_errno_t
wasmtime_ssp_fd_read(wasm_exec_env_t exec_env, struct fd_table *curfds,
                     __wasi_fd_t fd, const __wasi_iovec_t *iovs,
                     size_t iovs_len, size_t *nread)
    WASMTIME_SSP_SYSCALL_NAME(fd_read) WARN_UNUSED;

__wasi_errno_t
wasmtime_ssp_fd_renumber(wasm_exec_env_t exec_env, struct fd_table *curfds,
                         struct fd_prestats *prestats, __wasi_fd_t from,
                         __wasi_fd_t to)
    WASMTIME_SSP_SYSCALL_NAME(fd_renumber) WARN_UNUSED;

__wasi_errno_t
wasmtime_ssp_fd_seek(wasm_exec_env_t exec_env, struct fd_table *curfds,
```

头文件声明 `args_get`、`args_sizes_get`、`environ_get`、`fd_prestat_get`、`fd_close`、`fd_read`、`fd_renumber` 等 SSP 系统调用接口，每个函数以 `__wasi_errno_t` 返回错误码并把读写长度通过指针参数输出；函数经 `WASMTIME_SSP_SYSCALL_NAME` 宏生成实际符号名。接口层不包含实现细节，但固定了包装层与 SSP 之间的错误传输与缓冲区契约。

## 二、SSP 文件描述符、路径与网络边界

### 9. `fd_table_get_entry` 的 fd 越界、空对象与权限检查

原文件 `core/iwasm/libraries/libc-wasi/sandboxed-system-primitives/src/posix.c` L334-371：
```
struct fd_entry {
    struct fd_object *object;
    __wasi_rights_t rights_base;
    __wasi_rights_t rights_inheriting;
};

bool
fd_table_init(struct fd_table *ft)
{
    if (!rwlock_initialize(&ft->lock))
        return false;
    ft->entries = NULL;
    ft->size = 0;
    ft->used = 0;
    return true;
}

// Looks up a file descriptor table entry by number and required rights.
static __wasi_errno_t
fd_table_get_entry(struct fd_table *ft, __wasi_fd_t fd,
                   __wasi_rights_t rights_base,
                   __wasi_rights_t rights_inheriting, struct fd_entry **ret)
    REQUIRES_SHARED(ft->lock)
{
    // Test for file descriptor existence.
    if (fd >= ft->size)
        return __WASI_EBADF;
    struct fd_entry *fe = &ft->entries[fd];
    if (fe->object == NULL)
        return __WASI_EBADF;

    // Validate rights.
    if ((~fe->rights_base & rights_base) != 0
        || (~fe->rights_inheriting & rights_inheriting) != 0)
        return __WASI_ENOTCAPABLE;
    *ret = fe;
    return 0;
}
```

`fd_table_get_entry` 先确认 fd 小于表长度且对应 `fd_object` 非空，否则返回 `EBADF`；随后比较调用所需权限与对象持有的 `rights_base`/`rights_inheriting`，不足时返回 `ENOTCAPABLE`。它是 SSP 所有文件/套接字操作访问 fd 表时的统一入口，把越界索引与权限拒绝统一转换为 WASI errno。

### 10. SSP `fd_read` 与 `fd_renumber` 的读写/重编号语义

原文件 `core/iwasm/libraries/libc-wasi/sandboxed-system-primitives/src/posix.c` L894-1001：
```
__wasi_errno_t
wasmtime_ssp_fd_read(wasm_exec_env_t exec_env, struct fd_table *curfds,
                     __wasi_fd_t fd, const __wasi_iovec_t *iov, size_t iovcnt,
                     size_t *nread)
{
    struct fd_object *fo;
    __wasi_errno_t error =
        fd_object_get(curfds, &fo, fd, __WASI_RIGHT_FD_READ, 0);

    if (error != 0)
        return error;

    error =
        blocking_op_readv(exec_env, fo->file_handle, iov, (int)iovcnt, nread);

    fd_object_release(exec_env, fo);

    return error;
}

__wasi_errno_t
wasmtime_ssp_fd_renumber(wasm_exec_env_t exec_env, struct fd_table *curfds,
                         struct fd_prestats *prestats, __wasi_fd_t from,
                         __wasi_fd_t to)
{
    struct fd_table *ft = curfds;
    rwlock_wrlock(&ft->lock);
    rwlock_wrlock(&prestats->lock);

    struct fd_entry *fe_from;
    __wasi_errno_t error = fd_table_get_entry(ft, from, 0, 0, &fe_from);
    if (error != 0) {
        rwlock_unlock(&prestats->lock);
        rwlock_unlock(&ft->lock);
        return error;
    }
    if (from == to) {
        rwlock_unlock(&prestats->lock);
        rwlock_unlock(&ft->lock);
        return __WASI_ESUCCESS;
    }
    struct fd_entry *fe_to;
    error = fd_table_get_entry(ft, to, 0, 0, &fe_to);
    if (error != 0) {
        rwlock_unlock(&prestats->lock);
        rwlock_unlock(&ft->lock);
        return error;
    }

    struct fd_object *fo;
    fd_table_detach(ft, to, &fo);
    refcount_acquire(&fe_from->object->refcount);
    fd_table_attach(ft, to, fe_from->object, fe_from->rights_base,
                    fe_from->rights_inheriting);
    fd_object_release(exec_env, fo);

    // Remove the old fd from the file descriptor table.
    fd_table_detach(ft, from, &fo);
    fd_object_release(exec_env, fo);

    // Handle renumbering of any preopened resources
    struct fd_prestat *prestat_from;
    __wasi_errno_t prestat_from_error =
        fd_prestats_get_entry(prestats, from, &prestat_from);

    struct fd_prestat *prestat_to;
    __wasi_errno_t prestat_to_error =
        fd_prestats_get_entry(prestats, to, &prestat_to);

    // Renumbering over two preopened resources.
    if (prestat_from_error == __WASI_ESUCCESS
        && prestat_to_error == __WASI_ESUCCESS) {
        (void)fd_prestats_remove_entry(prestats, to);

        error = fd_prestats_insert_locked(prestats, prestat_from->dir, to);

        if (error == __WASI_ESUCCESS) {
            (void)fd_prestats_remove_entry(prestats, from);
        }
        else {
            (void)fd_prestats_remove_entry(prestats, to);
        }
    }
    // Renumbering from a non-preopened fd to a preopened fd. In this case,
    // we can't a keep the destination fd entry in the preopened table so
    // remove it entirely.
    else if (prestat_from_error != __WASI_ESUCCESS
             && prestat_to_error == __WASI_ESUCCESS) {
        (void)fd_prestats_remove_entry(prestats, to);
    }
    // Renumbering from a preopened fd to a non-preopened fd
    else if (prestat_from_error == __WASI_ESUCCESS
             && prestat_to_error != __WASI_ESUCCESS) {
        error = fd_prestats_insert_locked(prestats, prestat_from->dir, to);

        if (error == __WASI_ESUCCESS) {
            (void)fd_prestats_remove_entry(prestats, from);
        }
        else {
            (void)fd_prestats_remove_entry(prestats, to);
        }
    }

    rwlock_unlock(&prestats->lock);
    rwlock_unlock(&ft->lock);

    return error;
}
```

`wasmtime_ssp_fd_read` 按 iovec 逐段调用 `os_readv` 或循环读并把累计字节写入 `nread`；`fd_renumber` 校验 from/to fd，from 等于 to 时直接成功，否则替换目标槽位并释放旧对象，同时更新 preopen 表中的 fd 编号。重编号同时维护普通 fd 表与 preopen 目录记录，避免 preopen 项指向已关闭或换号的 fd。

### 11. SSP `fd_write` 的 iovec 写出与字节计数

原文件 `core/iwasm/libraries/libc-wasi/sandboxed-system-primitives/src/posix.c` L1143-1180：
```
__wasi_errno_t
wasmtime_ssp_fd_write(wasm_exec_env_t exec_env, struct fd_table *curfds,
                      __wasi_fd_t fd, const __wasi_ciovec_t *iov, size_t iovcnt,
                      size_t *nwritten)
{
    struct fd_object *fo;
    __wasi_errno_t error =
        fd_object_get(curfds, &fo, fd, __WASI_RIGHT_FD_WRITE, 0);
    if (error != 0)
        return error;

#ifndef BH_VPRINTF
    error = blocking_op_writev(exec_env, fo->file_handle, iov, (int)iovcnt,
                               nwritten);
#else
    /* redirect stdout/stderr output to BH_VPRINTF function */
    if (fo->is_stdio) {
        int i;
        *nwritten = 0;
        for (i = 0; i < (int)iovcnt; i++) {
            if (iov[i].buf_len > 0 && iov[i].buf != NULL) {
                char format[16];

                /* make up format string "%.ns" */
                snprintf(format, sizeof(format), "%%.%ds", (int)iov[i].buf_len);
                *nwritten += (size_t)os_printf(format, iov[i].buf);
            }
        }
    }
    else {
        error = blocking_op_writev(exec_env, fo->file_handle, iov, (int)iovcnt,
                                   nwritten);
    }
#endif /* end of BH_VPRINTF */
    fd_object_release(exec_env, fo);

    return error;
}
```

`wasmtime_ssp_fd_write` 检查 fd 权限后遍历 iovec，调用平台 `os_writev` 或循环写，并累计实际写出字节数返回给调用者；写失败时返回转换后的 errno。它只处理已经由包装层校验并快照过的宿主 iovec，不再接触 guest 地址，因此边界检查集中在包装层。

### 12. `path_get` 的手工路径解析：绝对路径、`..` 越界与目录 fd 栈

原文件 `core/iwasm/libraries/libc-wasi/sandboxed-system-primitives/src/posix.c` L1302-1410：
```
static __wasi_errno_t
path_get(wasm_exec_env_t exec_env, struct fd_table *curfds,
         struct path_access *pa, __wasi_fd_t fd, __wasi_lookupflags_t flags,
         const char *upath, size_t upathlen, __wasi_rights_t rights_base,
         __wasi_rights_t rights_inheriting, bool needs_final_component)
    TRYLOCKS_EXCLUSIVE(0, pa->fd_object->refcount)
{
    char *path = str_nullterminate(upath, upathlen);
    if (path == NULL)
        return convert_errno(errno);

    // Fetch the directory file descriptor.
    struct fd_object *fo;
    __wasi_errno_t error =
        fd_object_get(curfds, &fo, fd, rights_base, rights_inheriting);
    if (error != 0) {
        wasm_runtime_free(path);
        return error;
    }

#if CONFIG_HAS_CAP_ENTER
    // Rely on the kernel to constrain access to automatically constrain
    // access to files stored underneath this directory.
    pa->fd = fo->file_handle;
    pa->path = pa->path_start = path;
    pa->follow = (flags & __WASI_LOOKUP_SYMLINK_FOLLOW) != 0;
    pa->fd_object = fo;
    return 0;
#else
    // The implementation provides no mechanism to constrain lookups to a
    // directory automatically. Emulate this logic by resolving the
    // pathname manually.

    // Stack of directory file descriptors. Index 0 always corresponds
    // with the directory provided to this function. Entering a directory
    // causes a file descriptor to be pushed, while handling ".." entries
    // causes an entry to be popped. Index 0 cannot be popped, as this
    // would imply escaping the base directory.
    os_file_handle fds[128];
    fds[0] = fo->file_handle;
    size_t curfd = 0;

    // Stack of pathname strings used for symlink expansion. By using a
    // stack, there is no need to concatenate any pathname strings while
    // expanding symlinks.
    char *paths[32];
    char *paths_start[32];
    paths[0] = paths_start[0] = path;
    size_t curpath = 0;
    size_t expansions = 0;
    char *symlink = NULL;
    size_t symlink_len;
#ifdef BH_PLATFORM_WINDOWS
#define PATH_SEPARATORS "/\\"
#else
#define PATH_SEPARATORS "/"
#endif

    for (;;) {
        // Extract the next pathname component from 'paths[curpath]', null
        // terminate it and store it in 'file'. 'ends_with_slashes' stores
        // whether the pathname component is followed by one or more
        // trailing slashes, as this requires it to be a directory.
        char *file = paths[curpath];
        char *file_end = file + strcspn(file, PATH_SEPARATORS);
        paths[curpath] = file_end + strspn(file_end, PATH_SEPARATORS);
        bool ends_with_slashes =
            (*file_end != '\0' && strchr(PATH_SEPARATORS, *file_end));
        *file_end = '\0';

        // Test for empty pathname strings and absolute paths.
        if (file == file_end) {
            error = ends_with_slashes ? __WASI_ENOTCAPABLE : __WASI_ENOENT;
            goto fail;
        }

        if (strcmp(file, ".") == 0) {
            // Skip component.
        }
        else if (strcmp(file, "..") == 0) {
            // Pop a directory off the stack.
            if (curfd == 0) {
                // Attempted to go to parent directory of the directory file
                // descriptor.
                error = __WASI_ENOTCAPABLE;
                goto fail;
            }
            error = os_close(fds[curfd--], false);

            if (error != __WASI_ESUCCESS)
                goto fail;
        }
        else if (curpath > 0 || *paths[curpath] != '\0'
                 || (ends_with_slashes && !needs_final_component)) {
            // A pathname component whose name we're not interested in that is
            // followed by a slash or is followed by other pathname
            // components. In other words, a pathname component that must be a
            // directory. First attempt to obtain a directory file descriptor
            // for it.
            os_file_handle newdir;
            error = blocking_op_openat(
                exec_env, fds[curfd], file, __WASI_O_DIRECTORY, 0, 0,
                WASI_LIBC_ACCESS_MODE_READ_ONLY, &newdir);
            if (error == __WASI_ESUCCESS) {
                // Success. Push it onto the directory stack.
                if (curfd + 1 == sizeof(fds) / sizeof(fds[0])) {
                    os_close(newdir, false);
                    error = __WASI_ENAMETOOLONG;
                    goto fail;
```

未启用 `CONFIG_HAS_CAP_ENTER` 时，`path_get` 用 fd 栈 `fds[128]` 与路径栈 `paths[32]` 手工逐段解析路径：空路径按尾斜杠返回 `ENOTCAPABLE`/`ENOENT`，`.` 跳过，`..` 在栈底时返回 `ENOTCAPABLE` 禁止越出基准目录，普通目录段则打开目录 fd 压栈；栈满返回 `ENAMETOOLONG`。该实现把目录限制从内核能力委托改为用户态逐段检查。

### 13. `wasmtime_ssp_path_open` 的权限推导、`path_get` 调用与打开后权限裁剪

原文件 `core/iwasm/libraries/libc-wasi/sandboxed-system-primitives/src/posix.c` L1673-1757：
```
wasmtime_ssp_path_open(wasm_exec_env_t exec_env, struct fd_table *curfds,
                       __wasi_fd_t dirfd, __wasi_lookupflags_t dirflags,
                       const char *path, size_t pathlen, __wasi_oflags_t oflags,
                       __wasi_rights_t fs_rights_base,
                       __wasi_rights_t fs_rights_inheriting,
                       __wasi_fdflags_t fs_flags, __wasi_fd_t *fd)
{
    // Rights that should be installed on the new file descriptor.
    __wasi_rights_t rights_base = fs_rights_base;
    __wasi_rights_t rights_inheriting = fs_rights_inheriting;

    // Which open() mode should be used to satisfy the needed rights.
    bool read =
        (rights_base & (__WASI_RIGHT_FD_READ | __WASI_RIGHT_FD_READDIR)) != 0;
    bool write =
        (rights_base
         & (__WASI_RIGHT_FD_DATASYNC | __WASI_RIGHT_FD_WRITE
            | __WASI_RIGHT_FD_ALLOCATE | __WASI_RIGHT_FD_FILESTAT_SET_SIZE))
        != 0;

    wasi_libc_file_access_mode access_mode =
        write ? read ? WASI_LIBC_ACCESS_MODE_READ_WRITE
                     : WASI_LIBC_ACCESS_MODE_WRITE_ONLY
              : WASI_LIBC_ACCESS_MODE_READ_ONLY;

    // Which rights are needed on the directory file descriptor.
    __wasi_rights_t needed_base = __WASI_RIGHT_PATH_OPEN;
    __wasi_rights_t needed_inheriting = rights_base | rights_inheriting;

    // Convert open flags.
    if ((oflags & __WASI_O_CREAT) != 0) {
        needed_base |= __WASI_RIGHT_PATH_CREATE_FILE;
    }
    if ((oflags & __WASI_O_TRUNC) != 0) {
        needed_base |= __WASI_RIGHT_PATH_FILESTAT_SET_SIZE;
    }

    // Convert file descriptor flags.
    if ((fs_flags & __WASI_FDFLAG_SYNC) != 0) {
        needed_inheriting |= __WASI_RIGHT_FD_SYNC;
    }
    if ((fs_flags & __WASI_FDFLAG_RSYNC) != 0) {
        needed_inheriting |= __WASI_RIGHT_FD_SYNC;
    }
    if ((fs_flags & __WASI_FDFLAG_DSYNC) != 0) {
        needed_inheriting |= __WASI_RIGHT_FD_DATASYNC;
    }

    if (write
        && !((fs_flags & __WASI_FDFLAG_APPEND) || (__WASI_O_TRUNC & oflags)))
        needed_inheriting |= __WASI_RIGHT_FD_SEEK;

    struct path_access pa;
    __wasi_errno_t error = path_get(
        exec_env, curfds, &pa, dirfd, dirflags, path, pathlen, needed_base,
        needed_inheriting, (oflags & __WASI_O_CREAT) != 0);

    if (error != 0)
        return error;

    os_file_handle handle;
    error = blocking_op_openat(exec_env, pa.fd, pa.path, oflags, fs_flags,
                               dirflags, access_mode, &handle);

    path_put(&pa);

    if (error != __WASI_ESUCCESS)
        return error;

    // Determine the type of the new file descriptor and which rights
    // contradict with this type.
    __wasi_filetype_t type;
    __wasi_rights_t max_base, max_inheriting;

    error = fd_determine_type_rights(handle, &type, &max_base, &max_inheriting);

    if (error != __WASI_ESUCCESS) {
        os_close(handle, false);
        return error;
    }

    return fd_table_insert_fd(exec_env, curfds, handle, type,
                              rights_base & max_base,
                              rights_inheriting & max_inheriting, fd);
}
```

`path_open` 根据请求的 open flags 与 rights 推导读写访问模式、所需的底座权限与可继承权限，调用 `path_get` 解析路径并取得目标目录对象，再通过平台 `os_openat` 打开文件；打开后按实际文件类型重新计算并设置 `rights_base`/`rights_inheriting`。权限裁剪防止目录权限被继承给普通文件或套接字。

### 14. SSP `sock_bind` 的地址格式、地址池与权限检查

原文件 `core/iwasm/libraries/libc-wasi/sandboxed-system-primitives/src/posix.c` L2488-2518：
```
__wasi_errno_t
wasi_ssp_sock_bind(wasm_exec_env_t exec_env, struct fd_table *curfds,
                   struct addr_pool *addr_pool, __wasi_fd_t fd,
                   __wasi_addr_t *addr)
{
    char buf[48] = { 0 };
    struct fd_object *fo;
    __wasi_errno_t error;
    int port = addr->kind == IPv4 ? addr->addr.ip4.port : addr->addr.ip6.port;
    int ret;

    if (!wasi_addr_to_string(addr, buf, sizeof(buf))) {
        return __WASI_EPROTONOSUPPORT;
    }

    if (!addr_pool_search(addr_pool, buf)) {
        return __WASI_EACCES;
    }

    error = fd_object_get(curfds, &fo, fd, __WASI_RIGHT_SOCK_BIND, 0);
    if (error != __WASI_ESUCCESS)
        return error;

    ret = os_socket_bind(fo->file_handle, buf, &port);
    fd_object_release(exec_env, fo);
    if (BHT_OK != ret) {
        return convert_errno(errno);
    }

    return __WASI_ESUCCESS;
}
```

`wasi_ssp_sock_bind` 先把 WASI 地址转成字符串，检查 `addr_pool_search` 是否允许该地址（不允许返回 `EACCES`），再用 `fd_object_get` 要求 `__WASI_RIGHT_SOCK_BIND` 权限，最后调用平台 `os_socket_bind` 并释放 fd 对象。地址池与权限检查在下发系统调用前完成，形成网络访问的两层限制。

### 15. SSP `sock_addr_resolve` 的主机白名单与结果拷贝

原文件 `core/iwasm/libraries/libc-wasi/sandboxed-system-primitives/src/posix.c` L2520-2570：
```
__wasi_errno_t
wasi_ssp_sock_addr_resolve(wasm_exec_env_t exec_env, struct fd_table *curfds,
                           char **ns_lookup_list, const char *host,
                           const char *service, __wasi_addr_info_hints_t *hints,
                           __wasi_addr_info_t *addr_info,
                           __wasi_size_t addr_info_size,
                           __wasi_size_t *max_info_size)
{
    bh_addr_info_t *wamr_addr_info =
        wasm_runtime_malloc(addr_info_size * sizeof(bh_addr_info_t));
    uint8_t hints_is_ipv4 = hints->family == INET4;
    uint8_t hints_is_tcp = hints->type == SOCKET_STREAM;
    size_t _max_info_size;
    size_t actual_info_size;

    if (!wamr_addr_info) {
        return __WASI_ENOMEM;
    }

    if (!ns_lookup_list_search(ns_lookup_list, host)) {
        wasm_runtime_free(wamr_addr_info);
        return __WASI_EACCES;
    }

    int ret = blocking_op_socket_addr_resolve(
        exec_env, host, service,
        hints->hints_enabled && hints->type != SOCKET_ANY ? &hints_is_tcp
                                                          : NULL,
        hints->hints_enabled && hints->family != INET_UNSPEC ? &hints_is_ipv4
                                                             : NULL,
        wamr_addr_info, addr_info_size, &_max_info_size);

    if (ret != BHT_OK) {
        wasm_runtime_free(wamr_addr_info);
        return convert_errno(errno);
    }

    *max_info_size = _max_info_size;
    actual_info_size =
        addr_info_size < *max_info_size ? addr_info_size : *max_info_size;

    for (size_t i = 0; i < actual_info_size; i++) {
        addr_info[i].type =
            wamr_addr_info[i].is_tcp ? SOCKET_STREAM : SOCKET_DGRAM;
        bh_sockaddr_to_wasi_addr(&wamr_addr_info[i].sockaddr,
                                 &addr_info[i].addr);
    }

    wasm_runtime_free(wamr_addr_info);
    return __WASI_ESUCCESS;
}
```

`wasi_ssp_sock_addr_resolve` 分配宿主地址信息缓冲后，先通过 `ns_lookup_list_search` 检查主机名是否在解析白名单中，不在则返回 `EACCES`；随后调用平台解析函数，把结果按 `addr_info_size` 截断并逐项转换为 WASI 地址格式，最后释放宿主缓冲。主机白名单在 DNS 查询前生效。

### 16. SSP `sock_connect` 的地址池与权限位请求（静态观察）

原文件 `core/iwasm/libraries/libc-wasi/sandboxed-system-primitives/src/posix.c` L2572-2603：
```
__wasi_errno_t
wasi_ssp_sock_connect(wasm_exec_env_t exec_env, struct fd_table *curfds,
                      struct addr_pool *addr_pool, __wasi_fd_t fd,
                      __wasi_addr_t *addr)
{
    char buf[48] = { 0 };
    struct fd_object *fo;
    __wasi_errno_t error;
    int ret;

    if (!wasi_addr_to_string(addr, buf, sizeof(buf))) {
        return __WASI_EPROTONOSUPPORT;
    }

    if (!addr_pool_search(addr_pool, buf)) {
        return __WASI_EACCES;
    }

    error = fd_object_get(curfds, &fo, fd, __WASI_RIGHT_SOCK_BIND, 0);
    if (error != __WASI_ESUCCESS)
        return error;

    ret = blocking_op_socket_connect(exec_env, fo->file_handle, buf,
                                     addr->kind == IPv4 ? addr->addr.ip4.port
                                                        : addr->addr.ip6.port);
    fd_object_release(exec_env, fo);
    if (BHT_OK != ret) {
        return convert_errno(errno);
    }

    return __WASI_ESUCCESS;
}
```

`wasi_ssp_sock_connect` 先转换地址并检查地址池，随后调用 `fd_object_get` 请求权限并执行平台连接。静态阅读可见此处传入的权限位是 `__WASI_RIGHT_SOCK_BIND` 而不是 `__WASI_RIGHT_SOCK_CONNECT`（与 `sock_bind` 使用同一权限位），这是源码层面的静态可见现象；专题未编译、未运行，未验证其可利用性或实际影响，只把它列为权限审计时需要核对的一条线索。

### 17. SSP `sock_send_to` 的地址池、权限检查与平台发送

原文件 `core/iwasm/libraries/libc-wasi/sandboxed-system-primitives/src/posix.c` L2904-2941：
```
__wasi_errno_t
wasmtime_ssp_sock_send_to(wasm_exec_env_t exec_env, struct fd_table *curfds,
                          struct addr_pool *addr_pool, __wasi_fd_t sock,
                          const void *buf, size_t buf_len,
                          __wasi_siflags_t si_flags,
                          const __wasi_addr_t *dest_addr, size_t *sent_len)
{
    char addr_buf[48] = { 0 };
    struct fd_object *fo;
    __wasi_errno_t error;
    int ret;
    bh_sockaddr_t sockaddr;

    if (!wasi_addr_to_string(dest_addr, addr_buf, sizeof(addr_buf))) {
        return __WASI_EPROTONOSUPPORT;
    }

    if (!addr_pool_search(addr_pool, addr_buf)) {
        return __WASI_EACCES;
    }

    error = fd_object_get(curfds, &fo, sock, __WASI_RIGHT_FD_WRITE, 0);
    if (error != 0) {
        return error;
    }

    wasi_addr_to_bh_sockaddr(dest_addr, &sockaddr);

    ret = blocking_op_socket_send_to(exec_env, fo->file_handle, buf, buf_len, 0,
                                     &sockaddr);
    fd_object_release(exec_env, fo);
    if (-1 == ret) {
        return convert_errno(errno);
    }

    *sent_len = (size_t)ret;
    return __WASI_ESUCCESS;
}
```

`wasi_ssp_sock_send_to` 检查目标地址是否在地址池中，按套接字 fd 获取对象并确认发送权限，然后调用平台 `os_socket_send_to` 发送数据，并在返回后释放 fd 对象与宿主缓冲。与 `sock_connect`/`sock_bind` 相同，它在系统调用前同时执行地址池过滤与 fd 权限检查。

## 三、共享堆、字符串转换与线程入口

### 18. 共享堆包装器：malloc/free 转发与 native 地址校验

原文件 `core/iwasm/libraries/shared-heap/shared_heap_wrapper.c` L1-57：
```
/*
 * Copyright (C) 2024 Xiaomi Corporation.  All rights reserved.
 * SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
 */

#include "bh_common.h"
#include "bh_log.h"
#include "wasm_export.h"
#include "../interpreter/wasm.h"
#include "../common/wasm_runtime_common.h"
/* clang-format off */
#define validate_native_addr(addr, size) \
    wasm_runtime_validate_native_addr(module_inst, addr, size)

#define module_shared_malloc(size, p_native_addr) \
    wasm_runtime_shared_heap_malloc(module_inst, size, p_native_addr)

#define module_shared_free(offset) \
    wasm_runtime_shared_heap_free(module_inst, offset)
/* clang-format on */

static uint32
shared_heap_malloc_wrapper(wasm_exec_env_t exec_env, uint32 size)
{
    wasm_module_inst_t module_inst = get_module_inst(exec_env);
    return (uint32)module_shared_malloc((uint64)size, NULL);
}

static void
shared_heap_free_wrapper(wasm_exec_env_t exec_env, void *ptr)
{
    wasm_module_inst_t module_inst = get_module_inst(exec_env);

    if (!validate_native_addr(ptr, (uint64)sizeof(uintptr_t))) {
        LOG_WARNING("Invalid app address");
        return;
    }

    module_shared_free(addr_native_to_app(ptr));
}

/* clang-format off */
#define REG_NATIVE_FUNC(func_name, signature) \
    { #func_name, func_name##_wrapper, signature, NULL }
/* clang-format on */

static NativeSymbol native_symbols_shared_heap[] = {
    REG_NATIVE_FUNC(shared_heap_malloc, "(i)i"),
    REG_NATIVE_FUNC(shared_heap_free, "(*)"),
};

uint32
get_lib_shared_heap_export_apis(NativeSymbol **p_shared_heap_apis)
{
    *p_shared_heap_apis = native_symbols_shared_heap;
    return sizeof(native_symbols_shared_heap) / sizeof(NativeSymbol);
}
```

包装器导出 `shared_heap_malloc` 与 `shared_heap_free` 两个原生函数：`malloc` 调用 `wasm_runtime_module_malloc` 分配 guest 可见共享堆内存，`free` 先通过 `validate_native_addr` 校验传入指针落在线性内存范围内，再转发到 `wasm_runtime_module_free`，校验失败时记录警告并直接返回。它防止 guest 传入任意宿主指针触发越界释放。

### 19. 共享堆构建片段：启用宏与源文件收集

原文件 `core/iwasm/libraries/shared-heap/shared_heap.cmake` L1-8：
```
# Copyright (C) 2024 Xiaomi Corporation.  All rights reserved.
# SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception

set (LIB_SHARED_HEAP ${CMAKE_CURRENT_LIST_DIR})
add_definitions (-DWASM_ENABLE_SHARED_HEAP=1)
include_directories(${LIB_SHARED_HEAP_DIR})
file (GLOB source_all ${LIB_SHARED_HEAP}/*.c)
set (LIB_SHARED_HEAP_SOURCE ${source_all})
```

该 CMake 片段定义 `LIB_SHARED_HEAP` 目录，追加 `-DWASM_ENABLE_SHARED_HEAP=1` 编译定义，加入头文件包含路径，并用 `file(GLOB ...)` 收集该目录下所有 `.c` 源文件到 `LIB_SHARED_HEAP_SOURCE`。归档中此文件末尾没有换行，节选保留原始字节并在围栏内原样展示。

### 20. libc-builtin `strtol`/`strtoul` 的 endptr 边界与地址回写

原文件 `core/iwasm/libraries/libc-builtin/libc_builtin_wrapper.c` L730-772：
```
static int32
strtol_wrapper(wasm_exec_env_t exec_env, const char *nptr, char **endptr,
               int32 base)
{
    wasm_module_inst_t module_inst = get_module_inst(exec_env);
    char *endptr_native = NULL;
    int32 num;

    /* nptr has been checked by runtime */
    num = (int32)strtol(nptr, &endptr_native, base);

    /* guest offset 0 is NULL: no validation, no write-back */
    if ((void *)endptr == addr_app_to_native(0))
        return num;

    if (!validate_native_addr(endptr, (uint64)sizeof(uint32)))
        return 0;

    *(uint32 *)endptr = (uint32)addr_native_to_app(endptr_native);
    return num;
}

static uint32
strtoul_wrapper(wasm_exec_env_t exec_env, const char *nptr, char **endptr,
                int32 base)
{
    wasm_module_inst_t module_inst = get_module_inst(exec_env);
    char *endptr_native = NULL;
    uint32 num;

    /* nptr has been checked by runtime */
    num = (uint32)strtoul(nptr, &endptr_native, base);

    /* guest offset 0 is NULL: no validation, no write-back */
    if ((void *)endptr == addr_app_to_native(0))
        return num;

    if (!validate_native_addr(endptr, (uint64)sizeof(uint32)))
        return 0;

    *(uint32 *)endptr = (uint32)addr_native_to_app(endptr_native);
    return num;
}
```

`strtol_wrapper` 与 `strtoul_wrapper` 调用宿主转换函数前假定 `nptr` 已由运行时检查；若 guest 传入的 `endptr` 等于应用偏移 0（即空指针语义）则直接返回数值，否则先用 `validate_native_addr` 确认 `endptr` 指向可写 4 字节，再把宿主 `endptr_native` 转换回应用偏移写回 guest。该函数对应 2.4.6 发布说明中提到的 endptr 越界写修复位置。

### 21. `pthread_create_wrapper` 的线程入口解析与 `(param i32) (result i32)` 签名检查

原文件 `core/iwasm/libraries/lib-pthread/lib_pthread_wrapper.c` L535-654：
```
static void *
pthread_start_routine(void *arg)
{
    wasm_exec_env_t exec_env = (wasm_exec_env_t)arg;
    wasm_exec_env_t parent_exec_env;
    ThreadRoutineArgs *routine_args = exec_env->thread_arg;
    ThreadInfoNode *info_node = routine_args->info_node;
    uint32 argv[1];

    parent_exec_env = info_node->parent_exec_env;
    os_mutex_lock(&parent_exec_env->wait_lock);
    info_node->exec_env = exec_env;
    info_node->u.thread = exec_env->handle;
    if (!append_thread_info_node(info_node)) {
        delete_thread_info_node(info_node);
        os_cond_signal(&parent_exec_env->wait_cond);
        os_mutex_unlock(&parent_exec_env->wait_lock);
        return NULL;
    }

    info_node->status = THREAD_RUNNING;
    os_cond_signal(&parent_exec_env->wait_cond);
    os_mutex_unlock(&parent_exec_env->wait_lock);

    wasm_exec_env_set_thread_info(exec_env);
    argv[0] = routine_args->arg;

    /* The routine is resolved and its signature is checked in
       pthread_create_wrapper(), so one cell of argv is enough for its
       parameter and its result */
    if (!wasm_runtime_call_wasm(exec_env, routine_args->routine_func, 1,
                                argv)) {
        /* Exception has already been spread during throwing */
    }

    /* destroy pthread key values */
    call_key_destructor(exec_env);

    wasm_runtime_free(routine_args);

    /* if the thread is joinable, store the result in its info node,
       if the other threads join this thread after exited, then we
       can return the stored result */
    if (!info_node->joinable) {
        delete_thread_info_node(info_node);
    }
    else {
        info_node->u.ret = (void *)(uintptr_t)argv[0];
#ifdef OS_ENABLE_HW_BOUND_CHECK
        if (WASM_SUSPEND_FLAGS_GET(exec_env->suspend_flags)
            & WASM_SUSPEND_FLAG_EXIT)
            /* argv[0] isn't set after longjmp(1) to
               invoke_native_with_hw_bound_check */
            info_node->u.ret = exec_env->thread_ret_value;
#endif
        /* Update node status after ret value was set */
        info_node->status = THREAD_EXIT;
    }

    return (void *)(uintptr_t)argv[0];
}

static int
pthread_create_wrapper(wasm_exec_env_t exec_env,
                       uint32 *thread,    /* thread_handle */
                       const void *attr,  /* not supported */
                       uint32 elem_index, /* entry function */
                       uint32 arg)        /* arguments buffer */
{
    wasm_module_t module = get_module(exec_env);
    wasm_module_inst_t module_inst = get_module_inst(exec_env);
    wasm_module_inst_t new_module_inst = NULL;
    ThreadInfoNode *info_node = NULL;
    ThreadRoutineArgs *routine_args = NULL;
    wasm_function_inst_t routine_func;
    uint32 thread_handle;
    uint32 stack_size = 8192;
    uint32 aux_stack_size;
    uint64 aux_stack_start = 0;
    int32 ret = -1;

    bh_assert(module);
    bh_assert(module_inst);

#if WASM_ENABLE_INTERP != 0
    if (module_inst->module_type == Wasm_Module_Bytecode) {
        stack_size =
            ((WASMModuleInstance *)module_inst)->default_wasm_stack_size;
    }
#endif

#if WASM_ENABLE_AOT != 0
    if (module_inst->module_type == Wasm_Module_AoT) {
        stack_size =
            ((AOTModuleInstance *)module_inst)->default_wasm_stack_size;
    }
#endif

    if (!(new_module_inst = wasm_runtime_instantiate_internal(
              module, module_inst, exec_env, stack_size, 0, 0, NULL, 0)))
        return -1;

    /* Set custom_data to new module instance */
    wasm_runtime_set_custom_data_internal(
        new_module_inst, wasm_runtime_get_custom_data(module_inst));

    wasm_native_inherit_contexts(new_module_inst, module_inst);

    if (!(wasm_cluster_dup_c_api_imports(new_module_inst, module_inst)))
        goto fail;

    routine_func =
        wasm_runtime_get_table_func_inst(new_module_inst, elem_index);
    if (!routine_func
        || !check_routine_func_type(routine_func, new_module_inst)) {
        LOG_ERROR("Thread routine (table index %u) must be (param i32) (result "
                  "i32)",
                  elem_index);
        goto fail;
    }
```

`pthread_create_wrapper` 为新线程实例化模块实例，复制自定义数据、继承 native 上下文并复制 C API 导入，然后按表索引 `elem_index` 查找入口函数；找不到或签名不是 `(param i32) (result i32)` 时记录错误并失败。`pthread_start_routine` 在新线程中登记线程信息、调用 `wasm_runtime_call_wasm` 并传入单元素 argv，返回后清理 pthread key 与线程节点。

### 22. WASI 线程入口签名检查：两参数 i32、无返回值

原文件 `core/iwasm/libraries/lib-wasi-threads/lib_wasi_threads_wrapper.c` L51-77：
```
static bool
check_thread_start_func_type(wasm_function_inst_t start_func,
                             wasm_module_inst_t module_inst)
{
    WASMFuncType *type =
        wasm_runtime_get_function_type(start_func, module_inst->module_type);

    /* thread_start() passes a 2-cell argv on the host stack, and the results
       of the callee are written back into it, so any other signature overflows
       that buffer. Read the raw types, since wasm_func_get_param_types() cannot
       convert GC reference types */
    return type && type->param_count == 2 && type->result_count == 0
           && type->types[0] == VALUE_TYPE_I32
           && type->types[1] == VALUE_TYPE_I32;
}

static void *
thread_start(void *arg)
{
    wasm_exec_env_t exec_env = (wasm_exec_env_t)arg;
    ThreadStartArg *thread_arg = exec_env->thread_arg;
    uint32 argv[2];

    wasm_exec_env_set_thread_info(exec_env);
    argv[0] = thread_arg->thread_id;
    argv[1] = thread_arg->arg;

```

`check_thread_start_func_type` 直接读取函数类型结构，要求参数数量为 2、返回值数量为 0 且两个参数都是 `i32`；注释说明 `thread_start` 在宿主栈上只准备两格 `argv`，其它签名会写越该缓冲。`thread_start` 随后把线程 ID 与启动参数放入 `argv[0]`、`argv[1]`，为调用入口函数做准备；节选在真正调用之前结束。

### 23. `thread_spawn_wrapper` 的实例化、入口查找、签名检查与线程创建

原文件 `core/iwasm/libraries/lib-wasi-threads/lib_wasi_threads_wrapper.c` L92-168：
```
static int32
thread_spawn_wrapper(wasm_exec_env_t exec_env, uint32 start_arg)
{
    wasm_module_t module = wasm_exec_env_get_module(exec_env);
    wasm_module_inst_t module_inst = get_module_inst(exec_env);
    wasm_module_inst_t new_module_inst = NULL;
    ThreadStartArg *thread_start_arg = NULL;
    wasm_function_inst_t start_func;
    int32 thread_id;
    uint32 stack_size = 8192;
    int32 ret = -1;

    bh_assert(module);
    bh_assert(module_inst);

    stack_size = ((WASMModuleInstance *)module_inst)->default_wasm_stack_size;

    if (!(new_module_inst = wasm_runtime_instantiate_internal(
              module, module_inst, exec_env, stack_size, 0, 0, NULL, 0)))
        return -1;

    wasm_runtime_set_custom_data_internal(
        new_module_inst, wasm_runtime_get_custom_data(module_inst));

    if (!(wasm_cluster_dup_c_api_imports(new_module_inst, module_inst)))
        goto thread_preparation_fail;

    wasm_native_inherit_contexts(new_module_inst, module_inst);

    start_func =
        wasm_runtime_lookup_function(new_module_inst, THREAD_START_FUNCTION);
    if (!start_func) {
        LOG_ERROR("Failed to find thread start function %s",
                  THREAD_START_FUNCTION);
        goto thread_preparation_fail;
    }

    if (!check_thread_start_func_type(start_func, new_module_inst)) {
        LOG_ERROR("Thread start function %s must be (param i32 i32) with no "
                  "results",
                  THREAD_START_FUNCTION);
        goto thread_preparation_fail;
    }

    if (!(thread_start_arg = wasm_runtime_malloc(sizeof(ThreadStartArg)))) {
        LOG_ERROR("Runtime args allocation failed");
        goto thread_preparation_fail;
    }

    thread_start_arg->thread_id = thread_id = allocate_thread_id();
    if (thread_id < 0) {
        LOG_ERROR("Failed to get thread identifier");
        goto thread_preparation_fail;
    }
    thread_start_arg->arg = start_arg;
    thread_start_arg->start_func = start_func;

    ret = wasm_cluster_create_thread(exec_env, new_module_inst, false, 0, 0,
                                     thread_start, thread_start_arg);
    if (ret != 0) {
        LOG_ERROR("Failed to spawn a new thread");
        goto thread_spawn_fail;
    }

    return thread_id;

thread_spawn_fail:
    deallocate_thread_id(thread_id);

thread_preparation_fail:
    if (new_module_inst)
        wasm_runtime_deinstantiate_internal(new_module_inst, true);
    if (thread_start_arg)
        wasm_runtime_free(thread_start_arg);

    return -1;
}
```

`thread_spawn_wrapper` 为线程创建新模块实例并继承自定义数据、C API 导入与 native 上下文，随后按 `THREAD_START_FUNCTION` 名称查找入口函数并调用上面的签名检查；通过后分配 `ThreadStartArg`、分配线程 ID 并调用 `wasm_cluster_create_thread`。失败路径会回收新实例、线程参数与线程 ID，避免部分创建泄漏。

## 四、平台内存映射、构建默认与安全文档

### 24. POSIX `os_mmap`：页对齐、地址空间上限、保护位与 MAP_JIT

原文件 `core/shared/platform/common/posix/posix_memmap.c` L41-120：
```
os_mmap(void *hint, size_t size, int prot, int flags, os_file_handle file)
{
    int map_prot = PROT_NONE;
#if (defined(__APPLE__) || defined(__MACH__)) && defined(__arm64__) \
    && defined(TARGET_OS_OSX) && TARGET_OS_OSX != 0
    int map_flags = MAP_ANONYMOUS | MAP_PRIVATE | MAP_JIT;
#else
    int map_flags = MAP_ANONYMOUS | MAP_PRIVATE;
#endif
    uint64 request_size, page_size;
    uint8 *addr = MAP_FAILED;
    uint32 i;

    page_size = (uint64)getpagesize();
    request_size = (size + page_size - 1) & ~(page_size - 1);

#if !defined(__APPLE__) && !defined(__NuttX__) && defined(MADV_HUGEPAGE)
    /* huge page isn't supported on MacOS and NuttX */
    if (request_size >= HUGE_PAGE_SIZE)
        /* apply one extra huge page */
        request_size += HUGE_PAGE_SIZE;
#endif

    if ((size_t)request_size < size) {
        os_printf("mmap failed: request size overflow due to paging\n");
        return NULL;
    }

#if WASM_ENABLE_MEMORY64 == 0
    if (request_size > 16 * (uint64)UINT32_MAX) {
        os_printf("mmap failed: for memory64 at most 64G is allowed\n");
        return NULL;
    }
#endif

    if (prot & MMAP_PROT_READ)
        map_prot |= PROT_READ;

    if (prot & MMAP_PROT_WRITE)
        map_prot |= PROT_WRITE;

    if (prot & MMAP_PROT_EXEC)
        map_prot |= PROT_EXEC;

#if defined(BUILD_TARGET_X86_64) || defined(BUILD_TARGET_AMD_64)
#ifndef __APPLE__
    if (flags & MMAP_MAP_32BIT)
        map_flags |= MAP_32BIT;
#endif
#endif

    if (flags & MMAP_MAP_FIXED)
        map_flags |= MAP_FIXED;

#if defined(BUILD_TARGET_RISCV64_LP64D) || defined(BUILD_TARGET_RISCV64_LP64)
    /* As AOT relocation in RISCV64 may require that the code/data mapped
     * is in range 0 to 2GB, we try to map the memory with hint address
     * (mmap's first argument) to meet the requirement.
     */
    if (!hint && !(flags & MMAP_MAP_FIXED) && (flags & MMAP_MAP_32BIT)) {
        uint8 *stack_addr = (uint8 *)&map_prot;
        uint8 *text_addr = (uint8 *)os_mmap;
        /* hint address begins with 1MB */
        static uint8 *hint_addr = (uint8 *)(uintptr_t)BH_MB;

        if ((hint_addr - text_addr >= 0 && hint_addr - text_addr < 100 * BH_MB)
            || (text_addr - hint_addr >= 0
                && text_addr - hint_addr < 100 * BH_MB)) {
            /* hint address is possibly in text section, skip it */
            hint_addr += 100 * BH_MB;
        }

        if ((hint_addr - stack_addr >= 0 && hint_addr - stack_addr < 8 * BH_MB)
            || (stack_addr - hint_addr >= 0
                && stack_addr - hint_addr < 8 * BH_MB)) {
            /* hint address is possibly in native stack area, skip it */
            hint_addr += 8 * BH_MB;
        }

        /* try 10 times, step with 1MB each time */
```

`os_mmap` 把请求大小按页向上取整并检查回绕，非 memory64 配置拒绝超过 64 GiB 的映射；随后把 MMAP 保护位转换为 `PROT_READ/WRITE/EXEC`，按平台加入 `MAP_PRIVATE|MAP_ANONYMOUS`，macOS arm64 加 `MAP_JIT`，并支持 `MAP_32BIT`、`MAP_FIXED` 与大页额外预留。代码还对 RISC-V64 AOT 重定位地址范围做提示地址避让，失败时返回空指针。

### 25. POSIX `os_mremap`/`os_mprotect`/`os_icache_flush` 的扩页与可执行权限接口

原文件 `core/shared/platform/common/posix/posix_memmap.c` L252-302：
```
os_mremap(void *old_addr, size_t old_size, size_t new_size)
{
    void *ptr = mremap(old_addr, old_size, new_size, MREMAP_MAYMOVE);

    if (ptr == MAP_FAILED) {
#if BH_ENABLE_TRACE_MMAP != 0
        os_printf("mremap failed: %d\n", errno);
#endif
        return os_mremap_slow(old_addr, old_size, new_size);
    }

    return ptr;
}
#endif

int
os_mprotect(void *addr, size_t size, int prot)
{
    int map_prot = PROT_NONE;
    uint64 page_size = (uint64)getpagesize();
    uint64 request_size = (size + page_size - 1) & ~(page_size - 1);

    if (!addr)
        return 0;

    if (prot & MMAP_PROT_READ)
        map_prot |= PROT_READ;

    if (prot & MMAP_PROT_WRITE)
        map_prot |= PROT_WRITE;

    if (prot & MMAP_PROT_EXEC)
        map_prot |= PROT_EXEC;

    return mprotect(addr, request_size, map_prot);
}

void
os_dcache_flush(void)
{}

void
os_icache_flush(void *start, size_t len)
{
#if defined(__APPLE__) || defined(__MACH__)
    sys_icache_invalidate(start, len);
#else
    (void)start;
    (void)len;
#endif
}
```

`os_mremap` 优先调用 `mremap` 并允许移动，失败时退回 `os_mremap_slow` 复制映射；`os_mprotect` 按页对齐长度并转换读写执行保护位，地址为空时直接成功；`os_icache_flush` 在 Apple 平台调用 `sys_icache_invalidate`，其它平台为空实现。它们被线性内存扩页、AOT 加载与 JIT 代码缓存初始化复用。

### 26. CMake 默认开关：解释器/AOT/WASI/Fast 解释器默认开启，JIT 与多模块默认关闭

原文件 `CMakeLists.txt` L52-90：
```
if (NOT DEFINED WAMR_BUILD_INTERP)
  # Enable Interpreter by default
  set (WAMR_BUILD_INTERP 1)
endif ()

if (NOT DEFINED WAMR_BUILD_AOT)
  # Enable AOT by default.
  set (WAMR_BUILD_AOT 1)
endif ()

if (NOT DEFINED WAMR_BUILD_JIT)
  # Disable JIT by default.
  set (WAMR_BUILD_JIT 0)
endif ()

if (NOT DEFINED WAMR_BUILD_FAST_JIT)
  # Disable Fast JIT by default
  set (WAMR_BUILD_FAST_JIT 0)
endif ()

if (NOT DEFINED WAMR_BUILD_LIBC_BUILTIN)
  # Enable libc builtin support by default
  set (WAMR_BUILD_LIBC_BUILTIN 1)
endif ()

if (NOT DEFINED WAMR_BUILD_LIBC_WASI)
  # Enable libc wasi support by default
  set (WAMR_BUILD_LIBC_WASI 1)
endif ()

if (NOT DEFINED WAMR_BUILD_FAST_INTERP)
  # Enable fast interpreter
  set (WAMR_BUILD_FAST_INTERP 1)
endif ()

if (NOT DEFINED WAMR_BUILD_MULTI_MODULE)
  # Disable multiple modules by default
  set (WAMR_BUILD_MULTI_MODULE 0)
endif ()
```

根 `CMakeLists.txt` 用 `option` 声明 WAMR 功能开关：`WAMR_BUILD_INTERP`、`WAMR_BUILD_AOT`、`WAMR_BUILD_LIBC_WASI`、`WAMR_BUILD_FAST_INTERP` 默认 ON，`WAMR_BUILD_JIT`、`WAMR_BUILD_FAST_JIT`、`WAMR_BUILD_MULTI_MODULE` 默认 OFF，并列出共享内存、线程、GC、调试等开关。默认构建因此以解释器 + AOT 为主，JIT/Fast JIT 需要显式开启并引入额外依赖。

### 27. 官方安全说明：WASI 能力边界、安全报告渠道与不破坏沙箱原则

原文件 `doc/security_need_to_know.md` L5-33：
```
## identifying a security issue

It is commonly stated that a security issue is an issue that:

- Exposes sensitive information to unauthorized parties.
- Allows unauthorized modification of data or system state.
- Affects the availability of the system or its services.
- Permits unauthorized access to the system.
- Enables users to perform actions they should not be able to.
- Allows users to deny actions they have performed.

Given that WASI is a set of Capability-based APIs, all unauthorized actions are not supposed to happen. Most of the above security concerns can be alleviated. What remains for us is to ensure that the execution of Wasm modules is secure. In other words, do not compromise the sandbox. Unless it is explicitly disabled beforehand.

Thus, we share most of the criteria for judging security issues with [the Bytecode Alliance](https://github.com/bytecodealliance/rfcs/blob/main/accepted/what-is-considered-a-security-bug.md#definition).

> [!NOTE]
> keep updating this document as the project evolves.

## reporting a security issue

Follow the [same guidelines](https://bytecodealliance.org/security) as other projects within the Bytecode Alliance.

## managing a security issue

Before reporting an issue, particularly one related to crashing, consult [the cheat sheet](https://github.com/bytecodealliance/rfcs/blob/main/accepted/what-is-considered-a-security-bug.md#cheat-sheet-is-this-bug-considered-a-security-vulnerability), _Report a security vulnerability_ if it qualifies.

Upon receiving an issue, thoroughly review [the cheat sheet](https://github.com/bytecodealliance/rfcs/blob/main/accepted/what-is-considered-a-security-bug.md#cheat-sheet-is-this-bug-considered-a-security-vulnerability) to assess and _Report a security vulnerability_ if the issue is indeed a security vulnerability.

Once a security issue is confirmed, please refer to [the runbook](./security_issue_runbook.md) for the subsequent steps to take.
```

文档说明 WAMR 的安全模型建立在 WASI 能力式沙箱上：宿主显式提供目录、文件与网络能力，运行时不打破沙箱边界，除非用户显式禁用相关检查；对本质在沙箱外执行原生代码的嵌入式集成，需要按自有威胁模型评估。文档还指向 Bytecode Alliance 漏洞报告流程与管理要求，强调漏洞披露与修复协作。

### 28. 内存模型与调优文档：全局堆、操作数栈、线性内存、应用堆与 `WAMR_BUILD_SHRUNK_MEMORY`

原文件 `doc/memory_tune.md` L7-35：
```
## The memory model

The memory model of WAMR can be basically described as below:

<center><img src="./pics/wamr_memory_model.png" width="75%" height="75%"></img></center>

Note:
- **global heap**: the heap to allocate memory for runtime data structures, including wasm module, wasm module instance, exec env, wasm operand stack and so on. It is initialized by `wasm_runtime_init` or `wasm_runtime_full_init`. And for `wasm_runtime_full_init`, developer can specify the memory allocation mode with `RuntimeInitArgs *init_args`: allocate memory from a user defined byte buffer, from user defined allocation function, or from the platform's os_malloc function. Refer to [wasm_export.h](../core/iwasm/include/wasm_export.h#L98-L141) and [Embedding WAMR guideline](./embed_wamr.md#the-runtime-initialization) for more details. And developer can use `wasm_runtime_malloc/wasm_runtime_free` to allocate/free memory from/to the global heap.
- **wasm operand stack**: the stack to store the operands required by wasm bytecodes as WebAssembly is based on a stack machine. If the exec_env is created by developer with `wasm_runtime_create_exec_env`, then its size is specified by `wasm_runtime_create_exec_env`, otherwise if the exec_env is created by runtime internally, e.g. by `wasm_application_execute_main` or `wasm_application_execute_func`, then the size is specified by `wasm_runtime_instantiate`.
- **linear memory**: a contiguous, mutable array of raw bytes. It is created with an initial size but might be grown dynamically. For most compilers, e.g. wasi-sdk, emsdk, rustc or asc, normally it includes three parts, data area, auxiliary stack area and heap area. For wasi-sdk, the initial/max size can be specified with `-Wl,--initial-memory=n1,--max-memory=n2`, for emsdk, the initial/max size can be specified with `-s INITIAL_MEMORY=n1 -s MAXIMUM_MEMORY=n2 -s ALLOW_MEMORY_GROWTH=1` or `-s TOTAL_MEMORY=n`, and for asc, they can be specified with `--initialMemory` and `--maximumMemory` flags.
  - If the memory access boundary check with hardware trap feature is enabled, e.g. in Linux/MacOS/Windows x86-64 by default, the linear memory is allocated by `os_mmap` from virtual address space instead of global heap.
- **aux stack**: the auxiliary stack resides in linear memory to store some temporary data when calling wasm functions, for example, calling a wasm function with complex struct arguments. For wasi-sdk, the size can be specified with `-z stack-size=n`, for emsdk, the size can be specified with `-s TOTAL_STACK=n`.
- **app heap and libc heap**: the heap to allocate memory for wasm app, note that app heap is created only when the malloc/free functions (or __new/__release functions for AssemblyScript) are not exported and runtime can not detect the libc heap. To export the malloc/free functions, for wasi-sdk and emsdk, developer can use `-Wl,--export=malloc -Wl,--export=free` options, for asc, developer can use `--exportRuntime` option. For app heap, the size is specified by `wasm_runtime_instantiate`. It is recommended to export the malloc/free functions and disable app heap. However, if you are using [the old pthread implementation](./pthread_impls.md), you might need some workaround to avoid the libc heap as mentioned in [WAMR pthread library](./pthread_library.md). And developer can use `wasm_runtime_module_malloc/wasm_runtime_module_free` to allocate/free memory from/to app heap (or libc heap if malloc/free functions are exported).
- **__data_end global and __heap_base global**: two globals exported by wasm application to indicate the end of data area and the base address of libc heap. For WAMR, it is recommended to export them as when there are no possible memory grow operations, runtime will truncate the linear memory into the size indicated by `__heap_base`, so as to reduce the footprint, or at least one page (64KB) is required by linear memory.

## Tune the memory usage

Normally there are some methods to tune the memory usage:
- set the global heap size with `wasm_runtime_full_init`
- set the wasm operand stack size with `wasm_runtime_create_exec_env` or `wasm_runtime_instantiate`
- set the linear memory size
- set the auxiliary stack size
- export `malloc/free` functions to use libc heap and disable app heap
- set the app heap size with `wasm_runtime_instantiate`
- use `nostdlib` mode, add `-Wl,--strip-all`: refer to [How to reduce the footprint](./build_wasm_app.md#2-how-to-reduce-the-footprint) of building wasm app for more details
- use XIP mode, refer to [WAMR XIP (Execution In Place) feature introduction](./xip.md) for more details
- when using the Wasm C API in fast interpreter or AOT mode, set `clone_wasm_binary=false` in `LoadArgs` and free the wasm binary buffer (with `wasm_byte_vec_delete`) after module loading; `wasm_module_is_underlying_binary_freeable` can be queried to check if the wasm binary buffer can be safely freed (see [the example](../samples/basic/src/free_buffer_early.c)); after the buffer is freed, `wasm_runtime_get_custom_section` cannot be called anymore
- when using the wasm/AOT loader in fast interpreter or AOT mode, set `wasm_binary_freeable=true` in `LoadArgs` and free the wasm binary buffer (with `wasm_byte_vec_delete`) after module loading; `wasm_runtime_is_underlying_binary_freeable` can be queried to check if the wasm binary buffer can be safely freed; after the buffer is freed, `wasm_runtime_get_custom_section` cannot be called anymore
- `WAMR_BUILD_SHRUNK_MEMORY` can be used to reduce the memory usage of WAMR, but it might affect the standard expected behavior of WAMR.
```

`doc/memory_tune.md` 将 WAMR 内存分为全局堆、WASM 操作数栈、线性内存、辅助栈、应用堆/libc 堆与 `__data_end`/`__heap_base` 全局变量，并列出调优手段：设置全局堆、栈与线性内存大小，导出 `malloc`/`free` 使用 libc 堆而关闭应用堆，使用 `nostdlib` 与 strip，启用 XIP 或设置可释放二进制缓冲区；末尾提醒 `WAMR_BUILD_SHRUNK_MEMORY` 虽能降低内存占用，但可能改变 WAMR 的标准预期行为。归档中此文件末尾没有换行，围栏保留原始字节。
