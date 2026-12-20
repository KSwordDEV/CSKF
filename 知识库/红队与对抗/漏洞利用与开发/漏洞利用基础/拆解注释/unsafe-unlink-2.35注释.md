# 拆解注释：unsafe unlink（glibc 2.35 教学示例）

示例来自 how2heap 公开教学仓库（MIT，Copyright (c) 2020 Shellphish），固定提交 `0205b88e1da730f582de259f59638b10da4956e7`。归档原文见 [unsafe_unlink.c](../上游原文/how2heap/glibc_2.35/unsafe_unlink.c) 与 [LICENSE](../上游原文/how2heap/LICENSE)。本页逐段解释归档代码的意图与前提；行号均指归档文件。代码未在本库编译或运行，断言成立是原程序的设计输出，不是本机实测。

## 一、适用前提与全局指针

| 原代码行 | 内容 | 说明 |
| --- | --- | --- |
| [L7](../上游原文/how2heap/glibc_2.35/unsafe_unlink.c#L7) | `uint64_t *chunk0_ptr;` | 全局指针，保存 chunk0 用户区起始地址。示例注释（[L14-L15](../上游原文/how2heap/glibc_2.35/unsafe_unlink.c#L14-L15)）说明该手法需要一个已知位置的指针，指向一块可对其调用 unlink 的区域；最常见场景是可越界写的脆弱缓冲区旁边存在全局指针。 |
| [L17-L18](../上游原文/how2heap/glibc_2.35/unsafe_unlink.c#L17-L18) | `malloc_size = 0x420; header_size = 2;` | 0x420 足够大，使两块不进入 tcache/fastbin，而走普通大块的合并路径；`header_size = 2` 是因为用户指针到块头相差 0x10 字节，即两个 `uint64_t`（prev_size 与 size）。 |
| [L22-L25](../上游原文/how2heap/glibc_2.35/unsafe_unlink.c#L22-L25) | 分配 chunk0、chunk1 并打印地址 | `chunk0_ptr` 是全局用户指针，`chunk1_ptr` 是局部用户指针；打印 `&chunk0_ptr`、`chunk0_ptr` 与 `chunk1_ptr`，把全局指针变量地址、chunk0 用户区地址和待破坏的 chunk1 位置都交给观察者。 |

## 二、在 chunk0 用户区布置假块

假块头放在 chunk0 用户数据开头：`chunk0_ptr[0]` 对应假 prev_size，`chunk0_ptr[1]` 对应假 size，`chunk0_ptr[2]` 是 fd，`chunk0_ptr[3]` 是 bk。用户指针位于真实块头之后 0x10，因此 `chunk0_ptr[-1]` 正好读到真实 chunk0 的 size 字段（真实块头 +0x8）。

| 原代码行 | 写入 | 意图 |
| --- | --- | --- |
| [L29](../上游原文/how2heap/glibc_2.35/unsafe_unlink.c#L29) | `chunk0_ptr[1] = chunk0_ptr[-1] - 0x10;` | 用真实 size 减去 0x10 构造假块 size。示例打印（[L27-L28](../上游原文/how2heap/glibc_2.35/unsafe_unlink.c#L27-L28)）称该尺寸用于绕过 glibc 提交 `d6db68e66dff25d12c3bc5641b60cbd7fb6ab44f` 加入的检查。真实请求 0x420 加 0x10 块头后块大小约为 0x430，size 字段低位还带 PREV_INUSE 标志；减 0x10 与假块位于用户数据区的偏移对应。该数值与 glibc 版本、块头标志强相关，不能外推到所有 libc。 |
| [L31](../上游原文/how2heap/glibc_2.35/unsafe_unlink.c#L31) | `chunk0_ptr[2] = &chunk0_ptr - sizeof(uint64_t)*3;` | 假 fd 指向全局指针变量附近，使 `P->fd->bk` 落在 `&chunk0_ptr`。 |
| [L34](../上游原文/how2heap/glibc_2.35/unsafe_unlink.c#L34) | `chunk0_ptr[3] = &chunk0_ptr - sizeof(uint64_t)*2;` | 假 bk 指向全局指针变量附近，使 `P->bk->fd` 落在 `&chunk0_ptr`。 |
| [L35-L36](../上游原文/how2heap/glibc_2.35/unsafe_unlink.c#L35-L36) | 打印假 fd、bk | 便于在调试器中核对两个指针与 `&chunk0_ptr` 的相对位置。 |

unlink 的核心链表校验是 `P->fd->bk == P && P->bk->fd == P`（示例打印见 [L30-L33](../上游原文/how2heap/glibc_2.35/unsafe_unlink.c#L30-L33)）。这里 P 是假块，其地址就是 `chunk0_ptr` 保存的 chunk0 用户区地址；而全局变量 `chunk0_ptr` 的内容正好也是 P。令 `FD = P->fd = &chunk0_ptr - 24`、`BK = P->bk = &chunk0_ptr - 16`，则：

- `FD->bk` 位于 `FD + 0x18`（free 块中 bk 的偏移），`FD + 0x18 = &chunk0_ptr`，所以 `FD->bk` 读到 `[&chunk0_ptr] = P`；
- `BK->fd` 位于 `BK + 0x10`（fd 的偏移），`BK + 0x10 = &chunk0_ptr`，所以 `BK->fd` 读到 `[&chunk0_ptr] = P`。

两个等式因此成立。这不是绕过校验本身，而是把 fd/bk 精心指向“保存了 P 的全局指针变量”，让正常链表检查读到自洽值。

## 三、收缩前一块并触发向后合并

| 原代码行 | 内容 | 说明 |
| --- | --- | --- |
| [L39](../上游原文/how2heap/glibc_2.35/unsafe_unlink.c#L39) | `chunk1_hdr = chunk1_ptr - header_size;` | 从 chunk1 用户指针回退 0x10，定位 chunk1 的 prev_size/size 块头。 |
| [L42-L43](../上游原文/how2heap/glibc_2.35/unsafe_unlink.c#L42-L43) | `chunk1_hdr[0] = malloc_size;` | 把 chunk1 的 prev_size 改成 0x420。示例注释：正常释放 chunk0 时 chunk1.previous_size 应为 0x430，这里改写后，free(chunk1) 的向后合并会认为前一个空闲块从假块所在位置开始。 |
| [L45](../上游原文/how2heap/glibc_2.35/unsafe_unlink.c#L45) | `chunk1_hdr[1] &= ~1;` | 清掉 chunk1 size 的 PREV_INUSE 位，告诉分配器“前一块处于空闲”，从而在释放 chunk1 时走 consolidate backward / unlink 路径。 |
| [L47-L49](../上游原文/how2heap/glibc_2.35/unsafe_unlink.c#L47-L49) | `free(chunk1_ptr);` | 触发向后合并与 `unlink_chunk`。示例注释（[L48](../上游原文/how2heap/glibc_2.35/unsafe_unlink.c#L48)）引用 glibc 提交 `1ecba1fafc160ca70f81211b23f688df8676e612` 的 `unlink_chunk` 源码。 |

## 四、unlink 写原语与指针重定向

经典 unlink 在通过检查后执行链表写：`FD->bk = BK` 与 `BK->fd = FD`。由于 FD、BK 都被布置在 `&chunk0_ptr` 附近，这两次写会落到保存全局指针的位置，把 `chunk0_ptr` 改成接近 `&chunk0_ptr` 的值（具体是 FD 还是 BK 取决于 glibc unlink 的写顺序与版本）。示例随后：

| 原代码行 | 内容 | 说明 |
| --- | --- | --- |
| [L51-L54](../上游原文/how2heap/glibc_2.35/unsafe_unlink.c#L51-L54) | `chunk0_ptr[3] = (uint64_t) victim_string;` | 此时被破坏的 `chunk0_ptr` 指向自身附近；索引 `[3]`（偏移 0x18）与全局指针变量所在槽位别名，于是这次写把 `victim_string` 的地址写进全局 `chunk0_ptr`，即注释所说“用 chunk0_ptr 覆盖自身，使其指向任意位置”。 |
| [L58-L59](../上游原文/how2heap/glibc_2.35/unsafe_unlink.c#L58-L59) | `chunk0_ptr[0] = 0x4141414142424242LL;` | 重定向后的 `chunk0_ptr` 指向栈上 `victim_string`，该写覆盖局部字符串。 |
| [L62](../上游原文/how2heap/glibc_2.35/unsafe_unlink.c#L62) | `assert(*(long *)victim_string == 0x4141414142424242L);` | 程序自带的结果断言。它证明示例设计的任意写成立；本库未编译运行，不报告本机输出。 |

## 五、版本、前提与限制

- 示例打印标注 “Tested in Ubuntu 20.04 64bit.”（[L13](../上游原文/how2heap/glibc_2.35/unsafe_unlink.c#L13)），并引用两处 glibc 提交说明尺寸检查与 unlink 源码。glibc 版本、编译选项、块大小与 tcache/fastbin 路径变化都会改变可利用性；较新 glibc 对 tcache/fastbin 的 next 使用 safe-linking 编码，对 unsorted/合并路径也有额外校验。
- 必要前提是：存在已知地址的全局/间接指针、对相邻块元数据的越界写、以及能触发向后合并的释放路径。缺少已知指针或无法改写 prev_size/PREV_INUSE 时，该教学路径不成立。
- 本页只做静态源码阅读与通用 glibc 块布局解释，未覆盖多线程 arena、32 位、其他 bin 或现代 glibc 的全部检查；逐行拆解仅针对归档的 `glibc_2.35/unsafe_unlink.c`，同仓库其他示例见 [堆利用基础.md](../堆利用基础.md) 的示例地图。
- 检测与调试观察点见 [检测映射.md](../检测映射.md) 与 [调试与实验记录.md](../调试与实验记录.md)；本专题不针对真实目标运行，也不提供绕过授权或探测外部服务的步骤。