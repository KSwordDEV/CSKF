# 拆解注释：tcache poisoning（glibc 2.31 与 2.35）

两段示例来自 how2heap 公开教学仓库（MIT，Copyright (c) 2020 Shellphish）。归档固定提交见 [上游原文/README.md](../上游原文/README.md)。本页逐段解释归档原代码的意图；行号均指归档文件。代码未在本库编译或运行。

- 2.31 版：[glibc_2.31/tcache_poisoning.c](../上游原文/how2heap/glibc_2.31/tcache_poisoning.c)
- 2.35 版：[glibc_2.35/tcache_poisoning.c](../上游原文/how2heap/glibc_2.35/tcache_poisoning.c)

## 一、共同对象与分配尺寸

通用解释（x86-64 glibc）：`malloc(128)` 的请求长度为 0x80；glibc 块大小要包含块头并对齐，实际块大小为 0x90（16 字节对齐下，`(0x80 + 8 + 15) & ~15 = 0x90`）。`malloc` 返回的是块头之后、可给调用者写的指针（`chunk + 0x10`）。被释放进 tcache（每线程缓存）的同类块，缓存项的 `next`/`fd` 就写在其用户区开头，即 `b[0]` 所在的 8 字节。

两段代码都执行同一组动作：分配 `a`、`b`，依次 `free(a)`、`free(b)`，形成 `b -> a` 的 LIFO 链表（`free(b)` 后 `b` 是链头，它的 `next` 指向 `a`），再改写 `b[0]` 把链头指向另一个地址。此后两次 `malloc(128)`：第一次拿走 `b`，第二次拿走被注入的目标。最后用 `assert` 验证第二次 `malloc` 返回的指针等于目标。

该手法的共同前提是：在 `b` 已被释放、但其数据仍可被写入（释放后使用，或对相邻块的越界写能到达 `b` 的用户区首 8 字节）时，能改写它的 `next`。目标地址所在区域应允许后续程序按正常内存访问进行写入；本页只说明机制，不断言任何目标环境可写。

## 二、glibc 2.31 版逐段读法

| 原代码行 | 内容 | 说明 |
| --- | --- | --- |
| [L8-L10](../上游原文/how2heap/glibc_2.31/tcache_poisoning.c#L8-L10) | `setbuf(stdin/stdout, NULL)` | 关闭缓冲，让 printf 顺序即输出顺序 |
| [L12-L16](../上游原文/how2heap/glibc_2.31/tcache_poisoning.c#L12-L16) | 说明目标与补丁 | 打印“要返回任意位置（这里为栈）”并引用提交 `77dc0d8643aa99c92bf671352b0a8adde705896f`；文字称该补丁后要额外分配并释放一块做 padding |
| [L18](../上游原文/how2heap/glibc_2.31/tcache_poisoning.c#L18) | `size_t stack_var;` | 目标为栈上变量；其地址随 ASLR 变化 |
| [L22-L25](../上游原文/how2heap/glibc_2.31/tcache_poisoning.c#L22-L25) | `a = malloc(128); b = malloc(128);` | 分配两块同类块 |
| [L28-L29](../上游原文/how2heap/glibc_2.31/tcache_poisoning.c#L28-L29) | `free(a); free(b);` | 得到链 `b -> a` |
| [L31](../上游原文/how2heap/glibc_2.31/tcache_poisoning.c#L31) | 打印 `[ b -> a ]` | 由程序输出给出 b、a 地址 |
| [L34](../上游原文/how2heap/glibc_2.31/tcache_poisoning.c#L34) | `b[0] = (intptr_t)&stack_var;` | 直接写绝对地址：早期版本不编码 tcache 的 `next` |
| [L37](../上游原文/how2heap/glibc_2.31/tcache_poisoning.c#L37) | `printf(..., malloc(128))` | 第一次分配返回 `b`，同时把链头更新为 `b->next`，即 `&stack_var`；该返回值仅打印，未保存 |
| [L40](../上游原文/how2heap/glibc_2.31/tcache_poisoning.c#L40) | `c = malloc(128)` | 第二次分配返回目标 |
| [L44](../上游原文/how2heap/glibc_2.31/tcache_poisoning.c#L44) | `assert((long)&stack_var == (long)c)` | 证明返回目标 |

需要如实说明的两点：

1. 打印文字（L15-L16）说需要一个额外块做 padding，但实际代码（L22-L29）只分配并释放了两块 `a`、`b`，随后就覆盖 `b[0]`。本页以可执行代码为准，不将打印中的“padding”说成实际发生的步骤。补丁说明只是在转述注释，未独立核对提交内容。
2. 第二次 `malloc(128)` 弹出 `stack_var` 时，glibc 还会把 `stack_var` 所在内容当作新的 `next` 读走，因此缓存链头在此之后可能是任意值；示例在该次分配后不再从该 bin 申请，所以只用断言验证返回值。

## 三、glibc 2.35 版逐段读法

| 原代码行 | 内容 | 说明 |
| --- | --- | --- |
| [L15-L16](../上游原文/how2heap/glibc_2.35/tcache_poisoning.c#L15-L16) | 保留前一个补丁的打印 | 与 2.31 版的打印文本相同；仍称要一个 padding 块，但代码同样只分配 a、b 两块 |
| [L17-L19](../上游原文/how2heap/glibc_2.35/tcache_poisoning.c#L17-L19) | 第二处补丁打印（提交 `a1a486d70ebcc47a686ff5846875eacad0940e41`） | 明确指出两点：执行 tcache poisoning 需要堆地址泄露；返回的块必须对齐 |
| [L21-L22](../上游原文/how2heap/glibc_2.35/tcache_poisoning.c#L21-L22) | `stack_var[0x10]` 与 `target` | 从 16 个槽中找满足条件者 |
| [L24-L31](../上游原文/how2heap/glibc_2.35/tcache_poisoning.c#L24-L31) | 循环找 `((long)&stack_var[i] & 0xf) == 0` | 选择 16 字节对齐的栈地址作为目标；`assert(target != NULL)` |
| [L36-L43](../上游原文/how2heap/glibc_2.35/tcache_poisoning.c#L36-L43) | 同 2.31：分配 a、b，释放 a、b | 形成 `b -> a` |
| [L46-L47](../上游原文/how2heap/glibc_2.35/tcache_poisoning.c#L46-L47) | 打印“覆盖 b 的前 8 字节” | 指向 `target` |
| [L48-L51](../上游原文/how2heap/glibc_2.35/tcache_poisoning.c#L48-L51) | `b[0] = (intptr_t)((long)target ^ (long)b >> 12);` | `// VULNERABILITY` 注释位于此处；这 8 字节不是绝对地址，而是编码值 |
| [L54-L58](../上游原文/how2heap/glibc_2.35/tcache_poisoning.c#L54-L58) | 两次 `malloc(128)` | 第一次返回 b 后链头解码出 `target`；第二次返回 target |
| [L61](../上游原文/how2heap/glibc_2.35/tcache_poisoning.c#L61) | `assert((long)target == (long)c)` | 返回值与所选对齐目标一致 |

### 编码公式怎么读

L50 中 C 的运算符优先级是移位高于按位异或，所以表达式等价于：

```text
b[0] = target ^ (b >> 12)
```

其中 `b` 是已释放块的用户区指针（8 字节对齐的变量地址），`b >> 12` 是页号部分。glibc 2.32 起的 safe-linking 在写入链接指针时保存 `ptr ^ (存储位置 >> 12)`；在本例里存储位置就是 `b` 指向的 `next` 字段，所以代码要存 `target ^ (b >> 12)`。读取时 glibc 用同一位置的页号再异或一次即可还原 `target`：`(target ^ (b>>12)) ^ (b>>12) == target`。因此需要知道 `b` 的地址（本示例直接把它打印出来，即 L38；在真实利用场景中对应“堆泄露”条件），只知道 `target` 不够。

目标对齐要求同理来自解码后的返回块校验：只有 `target & 0xf == 0` 才通过，所以 L24-L31 在栈上搜一个对齐槽。b 是正常分配出来的块，其用户区已满足对齐，不需要另找。

### 2.31 与 2.35 对照

| 维度 | 2.31 文件 | 2.35 文件 |
| --- | --- | --- |
| 写入 `b[0]` 的值 | `&stack_var`（原始绝对地址） | `target ^ (b >> 12)`（编码值） |
| 需要的地址信息 | 只需知道目标栈地址 | 还需知道 `b`（堆块地址）才能编码 |
| 目标约束 | 文件名与代码没有对齐选择步骤 | L24-L31 显式选 16 字节对齐目标；L17-L19 说明新补丁强制对齐 |
| 代码行数 | 46 | 63 |
| 打印中的 padding 说法 | 有，但代码未分配额外 padding 块 | 仍保留同一打印，同样未分配额外 padding 块 |
| 断言 | `&stack_var == c`（L44） | `target == c`（L61） |

## 四、构建与运行条件（未实测）

how2heap [README](../上游原文/how2heap/README.md)（固定提交 `0205b88e1da730f582de259f59638b10da4956e7`）说明它用 Ubuntu 的 libc 作为基准，每项技术在与目录对应的 release 上验证；生成方式有两类：用 `H2H_USE_SYSTEM_LIBC=N make v2.31` 这类目标，或用仓库提供的 Docker 包装脚本。本页没有执行这些命令；在宿主 glibc 上直接编译运行，实际分配器行为可能与目录标注版本不同。若要在本地复现，先确认进程实际加载的 libc，再在调试器中断言中的两处观察点（指定 `b[0]` 前后、两次 `malloc` 返回处）核对链表值。

## 五、证据与限制

- 代码事实来自归档源码的逐行阅读和 how2heap README；分配器内部细节（块大小 0x90、tcache LIFO、编码公式）为通用 glibc 知识，并仅按源码注释与公式交叉说明。
- 以上内容只讨论教学示例中的块大小和单线程主分配器场景；未覆盖多线程竞争、`tcache_count` 上限、其他块大小 bin、或 32 位构建。
- 执行后自动断言成立是原程序的设计；本库的归档状态是“未编译、未运行”，不报告本机输出。