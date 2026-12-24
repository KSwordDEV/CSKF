# libc 匹配与 one_gadget 命令卡（R-CTF-04）

- 服务：本地 ELF/libc 版本识别与偏移核对 ｜ 端口：不适用 ｜ 动作：读取符号偏移与 Build ID、查找 one-gadget、用泄漏地址查询 libc 候选 ｜ 工具：`readelf`、`ldd`、`one_gadget`、`LibcSearcher`、`libc-database` ｜ 适用系统与版本：Linux x86-64；one_gadget 2.1.1、LibcSearcher 1.1.5、readelf/ldd 随 binutils/glibc ｜ 前提：已取得目标进程的 libc 文件或至少两个函数泄漏地址；联网查询仅访问可信 libc.rip API 或在隔离环境使用本地数据库 ｜ 占位符：`<BINARY>`、`<LIBC>`、`<LEAK_ADDR>`、`<SYMBOL>`、`<ADDR>`、`<LIBC_ID>`、`<PID>`、`<SECOND_LEAK_ADDR>` ｜ 证据状态：靶场实测

## 读取符号与 one-gadget

`ldd <BINARY>`
条件：需要确认样本当前链接的动态库路径与 libc 文件位置时使用。
作用：列出运行时装载的动态库；在非本机 libc 的靶场中应把 `<LIBC>` 指向实际提供的副本，而不是直接使用 `ldd` 输出的系统库。
`readelf -Ws <LIBC> | grep -E " puts@@| system@@| environ@@"`
条件：需要从 libc 符号表读取 `puts`、`system` 等函数偏移及 `environ` 地址时使用。
作用：输出符号值与大小；本机实测本地 libc 中 `puts@@` 为 `0x81be0`、`system@@` 为 `0x541b0`、`environ@@` 为 `0x1eede8`。
`readelf -n <LIBC> | grep -A1 "Build ID"`
条件：需要核对 libc 构建标识、用 Build ID 与目标 libc 数据库或发行版包比对时使用。
作用：输出 ELF 的 GNU Build ID；不同发行版或补丁版本的 libc 即使函数低 12 位相同，Build ID 也可能不同。
`one_gadget <LIBC>`
条件：已确认 libc 版本并希望直接得到可满足约束的 `execve`/`posix_spawn` 入口时使用。
作用：枚举 one-gadget 及约束；本机实测 libc 输出 `0xdff8f execve("/bin/sh", r9, r10)`、`0xfd409 posix_spawn(...)`、`0xfd4ea posix_spawn(...)` 及每个入口的寄存器/栈约束。

## 通过泄漏地址匹配 libc

`python3 -c "from LibcSearcher import LibcSearcher; l=LibcSearcher('puts', <LEAK_ADDR>); print(l)"`
条件：已有 `puts` 等已解析函数运行时地址，且允许访问 libc.rip API 或已配置等价数据库时使用。
作用：按符号名和地址查询候选 libc；本机实测返回多个候选时输出 `Current constraints are not enough to determine a libc.`，需要增加第二个函数泄漏或显式选择候选。
`python3 -c "from LibcSearcher import LibcSearcher; l=LibcSearcher('puts', <LEAK_ADDR>); l.add_condition('system', <SECOND_LEAK_ADDR>); print(len(l)); print(l.select_libc(0))"`
条件：已取得两个函数地址以缩小候选范围，并能在交互环境下选择候选时使用；`<SECOND_LEAK_ADDR>` 需额外在占位符中约定。
作用：追加第二个约束并打印候选数量，再选择索引 0；如果程序要求交互输入，需用 `select_libc(0)` 或在 Python 中遍历候选后调用 `dump('system')`。
`./find puts <ADDR>`
条件：已克隆 libc-database 到本地，希望完全离线按函数地址后缀查找匹配 libc 时使用；本机未安装该仓库，命令为文档核对。
作用：在本地数据库目录中运行查找脚本，返回匹配的 libc 文件名；随后可用 `./dump <LIBC_ID>` 导出符号偏移。

## 预期输出与失败分支

- `readelf -Ws` 输出的三个符号偏移必须除以 libc 基址计算；泄漏地址通常只保留低 12 位用于匹配，直接使用高位拼接错误会导致候选过多或没有候选。
- `one_gadget` 的每个入口都附带约束，例如寄存器为 NULL、栈上 argv/envp 有效或 `rax == 0`；不满足约束时跳到 one-gadget 可能崩溃，不能只看地址是否存在。
- `LibcSearcher` 本机实测只给出 `Current constraints are not enough`，这表示约束不足而不是工具失败；应追加 `system`、`read`、`environ` 等第二个泄漏，或人工选择候选。该库通过 `https://libc.rip/api/find` 查询，离线环境会请求失败。
- `ldd` 可能执行目标动态链接器的部分逻辑；对不可信二进制优先用 `readelf -d` 查看 `NEEDED`，或在隔离环境中查看 libc 副本。
- `libc-database` 未在本机安装，`./find`/`./dump` 分支为文档核对；`one_gadget` 依赖 Ruby 环境，缺少 gem 时会提示命令不存在。

## 对应检测观测

- `readelf`、`ldd`、`one_gadget` 都是本地文件读取/解析；`LibcSearcher` 会向 libc.rip 发起 HTTPS POST，使用外部查询时网络侧可见目标域名与查询载荷。
- 真正利用 libc 偏移进行 ROP 时会执行 `execve` 或 `posix_spawn` 等系统调用，并与样本栈行为、父进程链关联；结合 [栈溢出与ROP](../漏洞利用基础/栈溢出与ROP.md) 与调试器观察。
- `ldd` 读取动态链接器配置并可能加载外部库；在受限容器中可通过 `/proc/<PID>/maps` 或进程内存映射交叉核对实际 libc 路径。

## 来源与许可

- 项目自行补写，MIT 许可；命令依据 readelf/ldd、one_gadget 2.1.1 和 LibcSearcher 1.1.5 在隔离样本与本地 libc 上的实测结果整理。
- one_gadget 为 MIT 许可，LibcSearcher 与 libc-database 以各自仓库许可证为准；libc 符号偏移仅适用于对应构建，示例偏移不代表其他系统。
