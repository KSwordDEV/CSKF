# 05 kmod `modprobe.d` 配置目录、加载钩子与屏蔽

对象：[`上游原文/kmod/man/modprobe.d.5.scd`](../上游原文/kmod/man/modprobe.d.5.scd) 全文 1–182 行，按 9–17（目录）、21–30（描述）、34–38（格式）、42–53（优先级）、57–69（alias）、71–87（blacklist）、89–118（install）、120–122（mask）、124–131（options）、133–135（remove）、137–152（softdep）、157–170（weakdep）分段注释。kmod 仓库固定提交 `dfdaf669bf2c432527911341db17dac68c9c2dca`，许可见 [COPYING](../上游原文/kmod/COPYING)（LGPL-2.1）。同目录的 [`depmod.d.5.scd`](../上游原文/kmod/man/depmod.d.5.scd) 已由 [03 篇](03-generators环境生成器与XDG自启动.md) 第 8 节覆盖，本文不再重复。

静态阅读，未在主机上执行 `modprobe`、`lsmod` 或 `modinfo`。手册给出的是 `modprobe` 侧的配置语义；**内核侧的 `.ko` 文件位置、签名强制（`modules_disabled`、`module.sig_enforce`）与 `init_module`/`finit_module` 系统调用入口在本目录未归档原文**，下文涉及处均标为“未归档/规范常识”。

## 1. 配置目录与查找顺序（9–17 行）

手册 SYNOPSIS 列出的路径与顺序（先列优先）：

| 行号 | 路径（占位符） | 说明（注释） |
|---|---|---|
| 9 | `@SYSCONFDIR@/modprobe.d/*.conf` | 编译期 `SYSCONFDIR`，发行版通常为 `/etc`，即 `/etc/modprobe.d/*.conf` |
| 11 | `/run/modprobe.d/*.conf` | 运行时目录 |
| 13 | `/usr/local/lib/modprobe.d/*.conf` | 本地安装的模块配置 |
| 15 | `@DISTCONFDIR@/modprobe.d/*.conf` | 发行版目录，通常为 `/usr/lib/modprobe.d` |
| 17 | `/lib/modprobe.d/*.conf` | 兼容旧路径（`/lib` 常是指向 `/usr/lib` 的符号链接，属规范常识） |

- **42–44 行**：按 SYNOPSIS 顺序读取；**某个文件名一旦被加载，后续目录里的同名文件就被忽略**（43–44 行）。
- **46–50 行**：所有配置文件**不分目录、统一按字典序排序**；高优先目录里的同名文件可整体替换后面的，也可通过字典序靠后的文件追加内容做部分替换（47–50 行）。
- **52–53 行**：目录可被环境变量 `MODPROBE_OPTIONS` 改写（细节指向 modprobe(8)，未归档）。

注释：

- 两条规则要合起来看：**同名文件以目录优先级取胜**（`/etc/modprobe.d/x.conf` 盖掉 `/usr/lib/modprobe.d/x.conf`），**不同名文件按文件名全局排序**（`/etc/modprobe.d/zz.conf` 排在 `/usr/lib/modprobe.d/aa.conf` 之后）。所以“往 `/etc/modprobe.d` 放一个字典序靠后的新文件”就能在不改任何现有文件的前提下追加 `alias`/`install` 指令。
- `MODPROBE_OPTIONS` 可改配置目录这一点，意味着**只查五个标准目录不够**；该变量出现在 `modprobe` 父进程环境里即可改变其读取路径（环境变量的具体可传入项在本目录未归档，属推断）。
- 检测上“清点 `/etc/modprobe.d`、`/usr/lib/modprobe.d`、`/run/modprobe.d` 三个常用目录 + 解析同名覆盖 + 按文件名排序合并”才算还原出真实生效的配置。

## 2. 配置格式（34–38 行）

- 每行一条命令；空行与 `#` 开头的行忽略；行尾 `\` 表示续到下一行（34–36 行）。
- 28–30 行：模块名与别名里的 `-` 与 `_` 互换（模块命令会自动做下划线转换）。

注释：

- `\` 续行意味着**单条 `install` 命令可以跨多行**，按行 grep `install` 后只看首行会截断命令内容；按行统计“每行一条”也不对。
- `-`/`_` 互换意味着用 `modprobe foo-bar` 与 `modprobe foo_bar` 会解析到同一条配置，检测规则匹配模块名时需把两种写法都归一化。

## 3. `alias`（57–69 行）

- **57–64 行**：`alias <通配> <模块名>` 给模块起别名；通配符可用（“alias my-mod* really_long_modulename” 让 `modprobe my-mod-something` 等价于加载该模块）；不能给别名再指别名；别名可以携带 options。
- **66–69 行**：模块自身内部也有别名（`modinfo` 可见），**内部别名是最后的兜底**——配置里没有同名的真正模块、`install`、`remove` 或 `alias` 时才会用到内部别名。

注释：

- `alias` 是“把某个名字重定向到另一个模块”的入口：`alias <目标名> <另一模块>` 可以劫持本来按名加载的模块。攻防上，把一个常用模块名 alias 到另一模块（或配合 `install`）是隐蔽的；官方语义里这是正当的兼容重命名手段。
- “配置里的 alias 优先于模块内部别名”（66–69 行的兜底顺序）意味着 `alias` 能覆盖硬件自动探测时的映射。

## 4. `blacklist` 与它的误解（71–87 行）

- **71–78 行**：`blacklist <module>` 只表示该模块的**内部别名**全部被忽略（设备支持的 `pci:` 等别名）；正常 `alias` 关键字可覆盖内部别名。
- **80–83 行**：`blacklist` **不阻止按模块名直接加载**（80–82 行）；要让它对直接加载也生效，需给 `modprobe` 传 `--use-blacklist`（83 行，libkmod 的 `KMOD_PROBE_APPLY_BLACKLIST`）。
- **84–87 行**：真正想彻底禁用应用 `mask`；历史上用 `install … /bin/true` 或 `/bin/false` 达到相同效果，但手册明确**不推荐**（85–87 行）。

注释（常见误解）：

- “`blacklist` 能禁止模块加载”是错的。它只管别名触发（例如硬件热插拔时按设备别名自动 `modprobe`），手动 `modprobe <name>`、`insmod`（不经 modprobe 配置）、以及按名请求的加载都不受影响。**把 `blacklist` 当作阻断手段会造成“以为禁用了”的假象**；反向地，检测上仅凭 `blacklist` 行也不能判定某模块不会被加载。
- `install <mod> /bin/true` 的“假禁用”只是一个特例：它既不比 `mask` 更强，也会在 `install` 检查中被当作普通 `install` 规则。

## 5. `install` / `remove`：由内核模块名触发的任意命令（89–118、133–135 行）

原文关键（89–99 行）：

> `install _modulename_ _command_` — This command instructs *modprobe* to run your command instead of inserting the module in the kernel as normal. The command can be any shell command. … `install fred /sbin/modprobe barney; /sbin/modprobe --ignore-install fred` … Note the *--ignore-install*, which stops the second *modprobe* from running the same *install* command again.

- **89–96 行**：`install <模块> <命令>` 让 `modprobe` 执行这条 shell 命令而不是正常插入模块；命令可以是任意 shell 命令（90–93 行）。示例用 `;` 串两条 `modprobe`，并在第二条加 `--ignore-install` 防止再次触发同一条 `install`（95–98 行）。
- **101–110 行**：手册说该命令的长期前景不确定，未来会弃用/告警（因为它让 `mkinitrd` 等工具无法自动推导依赖）。
- **112–118 行**：命令里写 `$CMDLINE_OPTS` 会被替换成 `modprobe` 命令行上的选项（示例：`install fred … $CMDLINE_OPTS`）。
- **133–135 行**：`remove <模块> <命令>` 与 `install` 类似，在 `modprobe -r` 时运行。

注释：

- 这是本目录中**最直白的持久化面**：`install <任意常用或将被请求的模块名> <任意命令>` 在用户态以 root 运行 shell 命令。触发点是“有人执行 `modprobe <该名>` 或内核请求该模块”，如开机阶段 `modules-load.d`/udev/硬件探测/其他服务拉起模块时（`modules-load.d` 与 udev 侧见 [03 篇](03-generators环境生成器与XDG自启动.md)；开机时 `systemd-modules-load.service` 读取 `/etc/modules-load.d/*.conf` 加载指定模块，这会让 `install` 行被触发这一点是**规范常识 + 预期推理**，本目录未归档 systemd-modules-load 源码）。
- 命令是 shell 字符串，所以可写多段、可带管道；`\` 续行可把整段隐藏到多行。
- 失败条件：`install` 行写的命令若失败，`modprobe` 返回非零——是否会影响触发它的服务取决于调用方是否检查返回值；系统启动阶段加载失败通常只记日志。`--ignore-install` 缺失会让嵌套 `modprobe` 递归触发（手册示例特意加了它），这是恶意配置里常见的一个自伤点（预期推理）。
- `remove` 是卸载方向的钩子，不属开机持久化，但会在 `modprobe -r` 时执行，适合做卸载时清理或反制。

## 6. `mask` 与 `options`（120–131 行）

- **120–122 行 `mask`**：禁止该模块被直接加载或经任何别名加载——这是真正的阻断命令。
- **124–131 行 `options`**：每次插入该模块（直接还是作为依赖）都附加这些选项；来自模块自身、别名、命令行的选项会全部相加（130–131 行）。

注释：

- `options` 可传模块参数，包括某些驱动/子系统在早期被当作配置面使用的参数；对检测来说，`options` 行里出现不常见参数（尤其与 `bin_path`、路径、模块行为开关相关的）值得留意，但**哪些模块参数能改变行为取决于具体模块，本目录未归档**，不下结论。
- `mask` 是发行版与管理员做阻断的正规方式；如果同一模块同时出现 `mask` 与 `install`/`alias`，哪个生效取决于配置合并后的结果（手册未说明冲突裁决，属未记录），不要假设 `mask` 一定压过 `install`。

## 7. `softdep` 与 `weakdep`（137–170 行）

- **137–152 行 `softdep <模块> pre: <模块…> post: <模块…>`**：软依赖；`pre:` 在主模块前尝试加载、`post:` 在其后；示例 `softdep c pre: a b post: d e` 等价于 `modprobe a b c d e`（148–150 行）；`--use-blacklist` 等标志对全部所列模块生效，而模块参数只作用于 `c`（150–152 行）。
- **154–155 行**：**同一模块名同时有 `install`/`remove` 与 `softdep` 时，`softdep` 优先**。
- **157–170 行 `weakdep <模块> <模块…>`**：弱依赖，与 `pre` 的差别是用户态不会主动在主模块前加载它，而是内核在探测期间按需 `request_module()`（161–162 行）；目的是让创建 initramfs 的工具知道要把这些模块放进镜像（163–165 行）。

注释：

- `softdep` 让 `modprobe c` 顺带拉起若干 `pre:` 模块——**开机时请求一个模块会连带请求 `pre:` 列表里的模块**，因此若 `pre:` 中的模块名命中了某条 `install` 行，命令链会被间接触发（预期推理）。清点 `install` 的触发面时要把 `softdep`/`weakdep` 的依赖图也算进去。
- `154–155 行` 的优先级规则说明：**若 `install` 想劫持的模块名在别处有 `softdep`，`softdep` 胜出**，这一条可用来研判“写了 install 却没生效”。
- `weakdep` 的 `request_module()` 依赖内核按需加载，需 `CONFIG_MODULES` 及相应支持（未归档内核源码，规范常识）。

## 8. 清点清单（由本文可得）

| 要看的点 | 依据行号 | 说明 |
|---|---|---|
| 五个配置目录（含 `/run/modprobe.d`） | 9–17、42–44 | 按顺序、同名覆盖 |
| 字典序合并后的完整配置 | 46–50 | 不同名文件全局排序 |
| 跨行续写的命令 | 34–36 | `\` 续行 |
| 所有 `install` / `remove` 行 | 89–99、133–135 | 任意 shell 命令 |
| `alias` 指向非同名的目标 | 57–64 | 名字重定向 |
| `blacklist` 是否被当作“已禁用” | 80–87 | 不阻断按名加载 |
| `mask` 行及其与 install 的并存 | 120–122 | 阻断手段 |
| `softdep`/`weakdep` 依赖图 | 137–170 | 间接触发面 |
| `MODPROBE_OPTIONS` 环境 | 52–53 | 可改配置目录 |

## 9. 未归档的相邻事实（缺口）

- 内核模块文件本身（`/lib/modules/<kernel>/…`、`/etc/modules-load.d`）的加载顺序与签名校验规则：本目录未归档 `modprobe(8)`、`init_module(2)`、`modules-load.d(5)` 以外无其他内核手册（`modules-load.d.xml` 已归档，见 [03 篇](03-generators环境生成器与XDG自启动.md) 第 6 节）。
- `depmod` 命令本身的执行时机（`/usr/lib/depmod.d` 搜索顺序等）：见 [`depmod.d.5.scd`](../上游原文/kmod/man/depmod.d.5.scd) 与 [03 篇](03-generators环境生成器与XDG自启动.md) 第 8 节。
- `/etc/modprobe.d` 在 initramfs 内也有一份并被 root 切换前读取，这一点本目录未归档相关文档（规范常识），检测时需同时看主系统与 initramfs 镜像内容。
