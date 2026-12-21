# LiME：合法 LKM 读取全部物理内存并导出（取证/对照样例）

本文只做静态注释，绑定 `上游原文/LiME/src/main.c` 的实际行号。代码块是上游原文节选（标题标出源行范围），保留语句未改动，`// ...` 表示删去中间行；代码块外段落是补写说明。完整原文见 [main.c](../上游原文/LiME/src/main.c)。上游 GPL-2.0-only（`src/main.c:9` 的 `SPDX-License-Identifier: GPL-2.0-only`，`LICENSE` 为 GPLv2 全文），`MODULE_LICENSE("GPL")`（`main.c:452`），提交 `7511bffe797df9d87ae4db853ef123745cc5bc2c`。**未编译，未加载，未执行。**

## 1. 为什么把 LiME 放在 rootkit 专题

LiME 是内存取证（memory forensics）工具：通过把内核模块 `insmod` 进目标机，在**内核态直接遍历物理内存**并把整机内存导出到磁盘文件或 TCP 流，供 Volatility 等工具分析。它和 rootkit 共享的全部“能力底座”完全一样——一个拥有内核态执行权的模块可以读任意物理页、读 `iomem_resource`、访问 `pfn_to_page()`。不同只在用途和是否透明：LiME 以参数驱动、一次性运行（`lime_init_module` 完成后即 `cleanup`），而 rootkit 长期驻留。因此 LiME 是说明“**任何 LKM 都能读全内存**”和“为什么 Rootkit 隐藏可以把内核内存作为最后依据”的最佳对照样例。

## 2. 参数契约：`module_param`

原文摘录，`main.c:106-120`：

```c
module_param(path, charp, S_IRUGO);
module_param(dio, int, S_IRUGO);
module_param(format, charp, S_IRUGO);
module_param(localhostonly, int, S_IRUGO);
module_param(digest, charp, S_IRUGO);

#ifdef LIME_SUPPORTS_TIMING
static long timeout = 1000;
module_param(timeout, long, S_IRUGO);
#endif

#ifdef LIME_SUPPORTS_DEFLATE
static int compress = 0;
module_param(compress, int, S_IRUGO);
#endif
```

注释：

- `module_param(path, charp, S_IRUGO)` 等是内核 `module_param` 宏生成的“模块参数”；`insmod lime.ko "path=/dev/lime format=lime"` 这种 `name=value` 串由内核的 `parse_args()`（`kernel/module/main.c:2979`）解析后填进变量。参数权限 `S_IRUGO` 会在 `/sys/module/lime/parameters/<name>` 生成只读文件——**模块参数的读写入口是 `/sys/module/<mod>/parameters/`**，这是模块检测里的可观测面（`kernel/module/sysfs.c` 的 `module_param_sysfs_setup` 在 `mod_sysfs_setup` 顺序里的 `388` 行）。
- `format` 必须提供（`149-155` 只接受 `"raw"`/`"lime"`/`"padded"`）；`path` 必须提供，`tcp:<port>` 决定走网络，否则走磁盘。

## 3. 入口：两段式（`lime_init_module` → `init`）

原文摘录，`main.c:122-160`（节选）：

```c
static int __init lime_init_module (void)
{
    if(!path) {
        DBG("No path parameter specified");
        return -EINVAL;
    }

    if(!format) {
        DBG("No format parameter specified");
        return -EINVAL;
    }
...
    if (!strcmp(format, "raw")) mode = LIME_MODE_RAW;
    else if (!strcmp(format, "lime")) mode = LIME_MODE_LIME;
    else if (!strcmp(format, "padded")) mode = LIME_MODE_PADDED;
    else {
        DBG("Invalid format parameter specified.");
        return -EINVAL;
    }

    method = (sscanf(path, "tcp:%d", &port) == 1) ? LIME_METHOD_TCP : LIME_METHOD_DISK;

    return init();
}
```

注释：

- `__init` 段函数仅在内核初始化完成后可释放；`module_init(lime_init_module)`（`main.c:449`）即 `do_init_module` 调用的 `mod->init`（`kernel/module/main.c:2542-2543`）。返回 `-EINVAL` 会让 `do_init_module` 失败，模块从 `/proc/modules` 消失（`load_module` 失败路径）。
- `sscanf(path, "tcp:%d", &port) == 1` 判断走 TCP，`localhostonly` 参数只在 `setup_tcp()` 里生效（不在本段）。**用 `tcp:<port>` 意味着把整机物理内存往一个 TCP 端口导出**——取证时是特性，安全审计时是“任意模块可任意外传内存”的证据。
- `return init()` 把真正导出放进内部函数 `init`，因此模块加载过程本身（`insmod` 返回前）就完成了整段内存拷贝：`insmod` 的阻塞时长取决于内存大小与带宽。

## 4. 遍历 `iomem_resource`：按物理地址区间导出

原文摘录，`main.c:205-227`：

```c
    for (p = iomem_resource.child; p; ) {

        if (!lime_is_ram(p)) {
            /* Not RAM — descend into children to find nested RAM. */
            p = lime_next_resource(p);
            continue;
        }

        if (mode == LIME_MODE_LIME && write_lime_header(p) < 0) {
            DBG("Error writing header 0x%llx - 0x%llx", (unsigned long long) p->start, (unsigned long long) p->end);
            break;
        } else if (mode == LIME_MODE_PADDED && write_padding((size_t) ((p->start - 1) - p_last)) < 0) {
            DBG("Error writing padding 0x%llx - 0x%llx", (unsigned long long) p_last, (unsigned long long) (p->start - 1));
            break;
        }

        write_range(p);

        p_last = p->end;

        /* Children are sub-ranges already covered — skip them. */
        p = lime_skip_subtree(p);
    }
```

注释：

- `iomem_resource` 是内核全局的 I/O 内存资源根节点；`iomem_resource.child` 起沿兄弟/子节点遍历（`lime_next_resource`，`61-66`；`lime_skip_subtree`，`53-58`）。`lime_is_ram(p)`（`76-80`）用 `IORESOURCE_SYSTEM_RAM | IORESOURCE_BUSY` 过滤出系统 RAM 区间，非 RAM 区间下探子节点。
- `mode == LIME_MODE_LIME` 时每个区间先写 `lime_mem_range_header`：`magic=LIME_MAGIC`、`version=1`、`s_addr=res->start`、`e_addr=res->end`（`write_lime_header`，`277-287`）——段头记录了地址范围，供离线工具重建物理内存布局。
- `mode == LIME_MODE_PADDED` 用 `write_padding((p->start - 1) - p_last)` 把区间之间的空洞补零，输出一个从 0 起、连续的地址空间视图；`p_last` 初值 `-1`（`166`/`168`）。
- 注意 `write_range(p)` 的返回被忽略，且 `write_range` 内部失败只 `break` 出本区间循环（`365-368`），`init` 仍继续；导出成功与否靠返回值/调用方观察。作为“检测”角度看，这种**长时间内核态循环 + 大块拷贝**对宿主机 CPU/IO 有明显扰动，但无用户态可见的稳定痕迹。

## 5. 逐页读物理内存

原文摘录，`main.c:326-382`（节选）：

```c
    for (i = res->start; i <= res->end; i += is) {
...
        is = min((resource_size_t) PAGE_SIZE, (resource_size_t) (res->end - i + 1));
...
        if (is < PAGE_SIZE) {
            // We can't map partial pages and
            // the linux kernel doesn't use them anyway
            DBG("Padding partial page: addr 0x%llx size: %lu", (unsigned long long) i, (unsigned long) is);
            write_padding(is);
        } else if (unlikely(!pfn_valid(i >> PAGE_SHIFT))) {
            // Guard against invalid PFNs which can occur on SPARSEMEM
            // configs, during memory hotremove, or on unusual NUMA layouts
            DBG("Invalid PFN 0x%llx, writing padding", (unsigned long long)(i >> PAGE_SHIFT));
            write_padding(is);
        } else {
            p = pfn_to_page(i >> PAGE_SHIFT);
            v = lime_map_page(p);
#ifdef copy_mc_to_kernel
            {
                unsigned long mc_err;
                mc_err = copy_mc_to_kernel(vpage, v, PAGE_SIZE);
                if (mc_err) {
                    DBG("Hardware memory error at PFN 0x%llx (%lu bytes unreadable)",
                        (unsigned long long)(i >> PAGE_SHIFT), mc_err);
                    memset((char *)vpage + PAGE_SIZE - mc_err, 0, mc_err);
                }
            }
#else
            copy_page(vpage, v);
#endif
            lime_unmap_page(v, p);

            s = write_vaddr(vpage, is);
            if (s < 0) {
                DBG("Failed to write page: addr 0x%llx. Skipping Range...", (unsigned long long) i);
                break;
            }
        }
```

注释：

- 地址 `i` 是物理地址；页帧号 `pfn = i >> PAGE_SHIFT`。`pfn_to_page(pfn)`（`347`）拿到 `struct page *`，`lime_map_page(p)`（`348`）把它映射到内核可读虚拟地址 `v`（x86 上通常为 `page_address`/直接映射），`copy_page(vpage, v)` 把页拷到临时页 `vpage`（`__get_free_page`，`182`），`lime_unmap_page` 解除映射（`362`），再 `write_vaddr(vpage, is)` 写出（`364`）。
- `copy_mc_to_kernel` 分支（`349-358`）处理硬件内存错误：`mc_err` 是出错后未读到的字节数，补零保持导出长度一致。`pfn_valid` 过滤掉无效页帧（`341-345`），在 `SPARSEMEM`/内存热插拔下必须有。
- `vpage` 是“中转缓冲区”：**模块自己的页表映射 + `copy_page` 可以读到不属于任何进程的物理页**信息（内核栈、页缓存、已释放进程残留）。这是“内核内存扫描”作为 rootkit 检测最终手段（也是对手可主动抹除痕迹的层面）的同一事实的两面——Volatility 在离线内存镜像里做进程/模块枚举，依据是内存里残留的结构（`task_struct`、`modules` 链表、`mod_*` 段等），LiME 提供的正是这些物理页。

## 6. 写出：`write_vaddr` / `try_write` 与 TCP/磁盘分流

原文摘录，`main.c:384-432`（节选）：

```c
static ssize_t write_vaddr(void * v, size_t is) {
    ssize_t ret;

    if (compute_digest == LIME_DIGEST_COMPUTE)
        compute_digest = ldigest_update(v, is);

#ifdef LIME_SUPPORTS_DEFLATE
    if (compress) {
        /* Run deflate() on input until output buffer is not full. */
        do {
            ret = try_write(deflate_page_buf, deflate(v, is));
            if (ret < 0)
                return ret;
        } while (ret == PAGE_SIZE);
        return is;
    }
#endif

    return try_write(v, is);
}
...
static ssize_t try_write(void * v, ssize_t is) {
    ssize_t ret;

    if (is <= 0)
        return is;

    ret = RETRY_IF_INTERRUPTED(
        (method == LIME_METHOD_TCP) ? write_vaddr_tcp(v, is) : write_vaddr_disk(v, is)
    );

    if (ret < 0) {
        DBG("Write error: %zd", ret);
    } else if (ret != is) {
        DBG("Short write %zd instead of %zd.", ret, is);
        ret = -1;
    }

    return ret;
}
```

注释：

- 可选摘要：`digest` 参数存在时 `ldigest_init()`（`180`），每页 `ldigest_update(v, is)`（`388`），全部写完 `ldigest_final()` 并写摘要（`235-248`）——**摘要让取证方验证镜像完整性**，也正说明镜像来源是可被模块伪造的（能读全内存的模块也能改摘要）。
- 可选压缩：`compress` 时每页 `deflate()` 后写出（`391-398`），`write_flush()` 收尾（`405-412`）。压缩与摘要都只在编译宏 `LIME_SUPPORTS_DEFLATE` 下存在。
- `try_write` 的 `RETRY_IF_INTERRUPTED` 包装处理 `-EINTR`/短写重试；`write_vaddr_tcp`/`write_vaddr_disk` 分别在 `src/tcp.c`、`src/disk.c`。`short write` 被当作 `-1` 返回。
- 观测价值：**导入 `LiME.ko` 的过程等价于“内核模块 + 全内存读 + 可能的网络外传”**。在 EDR/审计侧，`finit_module`/`init_module` 调用本身、`/sys/module/lime/parameters/*`、模块加载后被置的 `taint`（out-of-tree/unsigned）以及 TCP 连接的接收端，都是可对齐的观测点——见 [检测映射.md](../检测映射.md)。

## 7. 收尾与清理

原文摘录，`main.c:434-452`：

```c
static int setup(void) {
    return (method == LIME_METHOD_TCP) ? setup_tcp() : setup_disk(path, dio);
}

static void cleanup(void) {
    if (method == LIME_METHOD_TCP)
        cleanup_tcp();
    else
        cleanup_disk();
}

static void __exit lime_cleanup_module(void) {

}


module_init(lime_init_module);
module_exit(lime_cleanup_module);

MODULE_LICENSE("GPL");
```

注释：

- `setup()`/`cleanup()` 对称地按 `method` 分流到 TCP 或磁盘；`init` 在 `setup` 失败时 `cleanup()` 后返回错误（`173-177`），成功后 `cleanup()` 在导出结束处（`233`）。
- `lime_cleanup_module` 为空（`445-447`）：导出在 `lime_init_module` 内一次完成，卸载时无事可做。这意味着**模块加载完成后仍驻留内核**（`lime` 在 `/proc/modules` 中、`/sys/module/lime/` 存在），直到显式 `rmmod lime`——残留时间是可检测的。
- `MODULE_LICENSE("GPL")`（`452`）→ 不触发 `TAINT_PROPRIETARY_MODULE`；out-of-tree → `TAINT_OOT_MODULE`；未签名 → `TAINT_UNSIGNED_MODULE`（`kernel/module/main.c:2032-2037`, `2061-2069`）。

## 8. 机制点与可观测痕迹

| 机制点 | 源行（`main.c`） | 内核侧依据 | 用户态可见痕迹 |
| --- | --- | --- | --- |
| 模块参数 `path/format/...` | `106-120` | `module_param` + `parse_args`（`kernel/module/main.c:2979`）；`sysfs.c:388` | `/sys/module/lime/parameters/` 下出现对应文件 |
| 加载即完成导出 | `122-160`, `449` | `do_init_module` 调 `mod->init`（`main.c:2542-2543`） | `insmod` 阻塞直到导出结束；`dmesg` 有 LiME 的 `DBG` 日志（若开调试） |
| 遍历 `iomem_resource` | `205-227` | `iomem_resource` 全局资源树 | 无直接用户态痕迹；`/proc/iomem` 与模块遍历结果同源 |
| 逐页读物理内存 | `326-382` | `pfn_to_page`/`copy_page` | 无（内核态）；大内存时 CPU/IO 明显 |
| TCP 导出 | `157`, `414-432` | `write_vaddr_tcp`（`src/tcp.c`） | 本机或远端监听端口上有大流量连接；`ss`/`tcpdump` 可见 |
| 残留模块 | `445-447` | — | `/proc/modules` 与 `/sys/module/lime/` 存在直到 `rmmod`；`taint` 位 `O` 与 `E` |

未编译、未加载、未执行。
