# Linux安全接口手册

本批新增`seccomp(2)`与`PR_SET_NO_NEW_PRIVS(2const)`两篇完整参考页，复用既有`capabilities(7)`原件，覆盖三项权限边界。原始HTML、精确排版阅读稿及来源位于本主题 `本地阅读/`；capabilities原件保持原路径，未重新下载或复制，不计新增。

## 先看权限，再看系统调用和execve边界

| 问题 | 本地参考页 | 阅读重点 |
| --- | --- | --- |
| 线程能执行哪些特权操作 | capabilities(7) | permitted、effective、inheritable、bounding与ambient集合，文件能力及execve变换；不能只看UID是否为0 |
| 允许进程发起哪些系统调用 | seccomp(2) | strict/filter操作、过滤动作、线程同步、架构及编号、错误条件；安装filter时的no_new_privs或user namespace内CAP_SYS_ADMIN前提 |
| execve后是否还能获得原先没有的权限 | PR_SET_NO_NEW_PRIVS(2const) | set-user-ID、set-group-ID与文件能力的约束，继承与跨execve保留，设置不能撤销；它不是系统调用允许清单 |

每项能力与接口都有版本条件。例如CAP_BPF从Linux 5.8引入；no_new_privs属性从3.5提供，而`/proc/pid/status`中的NoNewPrivs字段从4.10提供。seccomp系统调用的HISTORY与更早的prctl过滤接口起点也应分别理解。手册列有某能力不等于旧内核或本机一定支持。

## 示例与正文的计数

三篇参考页共32个排版pre，其中新增两篇25个，复用页7个；大多数pre为手册排版散文，不能当作32个代码示例。seccomp页包含1份C程序、3个主要运行场景及配套准备／输出；另外两页没有独立EXAMPLES章。正文明确img和缺图均为0。

seccomp页的EXAMPLES说明称架构不匹配返回ENOSYS，但程序相应分支为`SECCOMP_RET_KILL_PROCESS`，上游差异原样保留。程序还依赖`stdcountof.h`等构建条件，本库未补齐环境，也未编译、运行或改写程序。C库调用、实际系统调用和vDSO条件应结合NOTES阅读。

## 来源、版本与许可

发布者：Linux man-pages project及原页面贡献者；Michael Kerrisk署名为HTML渲染者，不推定为每篇唯一作者。三页均显示Linux man-pages 6.20，HTML渲染日期2026-12-13；手册版本不等于Linux内核版本。

| 参考页 | 原始地址 | 页末日期／本库取得时间UTC |
| --- | --- | --- |
| capabilities(7)，复用 | https://man7.org/linux/man-pages/man7/capabilities.7.html | 2026-09-17／2026-12-20 09:08:35 |
| seccomp(2)，新增 | https://man7.org/linux/man-pages/man2/seccomp.2.html | 2026-06-05／2026-12-20 13:41:39 |
| PR_SET_NO_NEW_PRIVS(2const)，新增 | https://man7.org/linux/man-pages/man2/PR_SET_NO_NEW_PRIVS.2const.html | 2026-02-08／2026-12-20 13:42:10 |

逐篇完整版权与许可头尚未核实；robots禁止的license页面未请求，全文继续仅本地。本文为本库原创导读，采用MIT。
