# 01 systemd 单元加载路径与 `[Install]` 段（systemd.unit.xml）

对象：[`上游原文/systemd/man/systemd.unit.xml`](../上游原文/systemd/man/systemd.unit.xml)，systemd 仓库固定提交 `d478e6a6fdb87a18ae4c4a0587a31e5d863e2417`。逐段注释以下行范围：172–200、364–380、395–436、456–480、2394–2464。静态阅读，未执行 `systemctl`。许可见 [LICENSE.LGPL2.1](../上游原文/systemd/LICENSE.LGPL2.1) 与 [LICENSE.GPL2](../上游原文/systemd/LICENSE.GPL2)。

## 1. `Alias=` 与“运行时不看 `[Install]`”（172–182 行）

原文关键句（181–182 行）：

> `systemd` does not look at the [Install] section at all during normal operation, so any directives in that section only have an effect through the symlinks created during enablement.

注释：

- 这一段用 `reboot.target` 的 `Alias=ctrl-alt-del.target` 举例：`enable` 时在 `/etc/systemd/system/ctrl-alt-del.target` 建一个指向 `reboot.target` 的符号链接（176–177 行），按下 Ctrl-Alt-Del 时 systemd 去找 `ctrl-alt-del.target`，顺着链接执行 `reboot.service`。
- 对“持久化清点”的直接含义：**unit 文件正文里的 `[Install]` 段本身不会在启动时被读取**，它只是一份给 `systemctl enable` 看的安装说明。没有对应的符号链接，就只能靠 `Wants=`/`Requires=`/`.wants/`/生成器/激活方式被拉起。
- `Alias=` 建出来的链接是“别名”，unit 名和文件名不同；只按 `*.service` 文件名清点会漏掉别名入口。

## 2. `foo.service.wants/` 目录的隐式依赖（184–200 行）

原文（184–190 行）：

> Along with a unit file `foo.service`, the directory `foo.service.wants/` may exist. All unit files symlinked from such a directory are implicitly added as dependencies of type `Wants=` to the unit. … This functionality is useful to hook units into the start-up of other units, without having to modify their unit files.

注释：

- 目录名规则：`<unit>.wants/` 与 `<unit>.requires/`（187–188 行），链接进去的单元会被隐式当作 `Wants=`/`Requires=` 依赖。手册明说其用途就是“不改别人 unit 文件而把单元挂进启动链”（188–189 行）。
- 推荐方式是目标单元的 `[Install]` 里写 `WantedBy=`，再由 `enable`/`preset` 建链接（190–194 行）；但目录本身**不要求链接是按这个方式产生的**——手工 `ln -s` 到 `.wants/` 同样生效。
- 链接的目标必须是合法单元名且位于单元搜索路径内（197–200 行），否则无效链接不会产生依赖。检测上“有链接但目标不存在”是一个值得注意的残留，但不一定被执行。
- 模板单元作源单元时实例会被“传播”到目标（195–197 行）；例如 `foo@.service.wants/` 里的模板链接会对每个实例生效。清点 `.wants/` 时需同时看模板和实例两种形态。

## 3. `SYSTEMD_UNIT_PATH` 与加载优先级（364–378 行）

原文（367–378 行）：

> Unit files found in directories listed earlier override files with the same name in directories lower in the list … When the variable `$SYSTEMD_UNIT_PATH` is set, the contents of this variable overrides the unit load path. If `$SYSTEMD_UNIT_PATH` ends with an empty component (`:`), the usual unit load path will be appended to the contents of the variable.

注释：

- “同名覆盖”是**按文件名**的：在 `/etc/systemd/system` 放一个与 `/usr/lib/systemd/system` 同名的 unit 即可整体替换发行版的定义，不需要删除原文件。这既是最常见的正当运维覆写方式，也是最容易藏在“看起来正常的单位名”下的手法。
- `SYSTEMD_UNIT_PATH` 会把默认路径整个替换掉（374–375 行）；结尾冒号才追加默认路径（376–378 行）。该变量对 systemd 自身（PID 1）与 `systemctl` 进程各不相同，若在 `/proc/1/environ` 或某个 `systemd --user` 进程的环境里看到它，属于需要单独研判的非常规配置。
- 检测时应核对 `PID 1` 与 `systemd --user` 的启动环境，`/proc/1/environ` 是可读的（规范常识）。

## 4. 系统模式加载路径表（395–436 行）

按行摘录（行号 → 路径 → 手册说明）：

| 行号 | 路径 | 说明 |
| --- | --- | --- |
| 396–400 | `/etc/systemd/system.control`、`/run/systemd/system.control` | 通过 D-Bus API 创建的持久/临时配置 |
| 403–404 | `/run/systemd/transient` | 临时（transient）单元 |
| 407–409 | `/run/systemd/generator.early` | 高优先级生成单元 |
| 412–413 | `/etc/systemd/system` | 管理员创建的系统单元 |
| 416–417 | `/run/systemd/system` | 运行时单元 |
| 420–422 | `/run/systemd/generator` | 中优先级生成单元 |
| 425–426 | `/usr/local/lib/systemd/system` | 管理员安装的系统单元 |
| 429–430 | `/usr/lib/systemd/system` | 发行版包管理器安装的单元 |
| 433–435 | `/run/systemd/generator.late` | 低优先级生成单元 |

注释：

- 顺序即覆盖关系，越靠前越优先。`/run/systemd/generator.early` 排在 `/etc/systemd/system` 之前（407 行 vs 412 行）——生成器产生的 early 单元可以覆盖管理员放在 `/etc` 的同名单元，这与常见直觉相反。
- `/etc/systemd/system.control` 与 `/run/systemd/system.control` 是 `systemctl set-property`/`systemd-run` 类 D-Bus 操作写配置的位置，**平时不看这个目录就漏掉了经 D-Bus 持久化的单元**。这些位置通常没有 unit 文本文件，清点“文件名”前需要先知道路径。
- `/usr/local/lib/systemd/system`（425 行）介于 `/etc` 与 `/usr/lib` 之间，是管理员安装的非包管单元的另一落点；很多清点只覆盖 `/etc/systemd/system`（412 行）与 `/usr/lib/systemd/system`（429 行）两头。
- `/run` 是内存文件系统（规范常识），重启即失；但生成器会在每次启动重建 `/run/systemd/generator*`，所以**“重启后 /run 里没有”不等于“没有生成器”**，生成器源码在 `/etc/systemd/system-generators` 等目录（见 [03 篇](03-generators环境生成器与XDG自启动.md)）。

## 5. 用户模式加载路径（456–480 行）

手册列出的用户（`systemd --user`）路径及示例行号（全文 456–480 行）：

- `$XDG_CONFIG_HOME/systemd/user.control` 或 `~/.config/systemd/user.control`；`$XDG_RUNTIME_DIR/systemd/user.control`；
- `$XDG_RUNTIME_DIR/systemd/transient`；
- `$XDG_RUNTIME_DIR/systemd/generator.early`；
- `$XDG_CONFIG_HOME/systemd/user` 或 `$HOME/.config/systemd/user`（474 行）；
- `$XDG_CONFIG_DIRS/systemd/user` 或 `/etc/xdg/systemd/user`（478 行）。

注释：

- 对普通用户而言，**`~/.config/systemd/user/` 与 `~/.config/systemd/user/*.wants/` 是用户级持久化的核心落点**，写入它不需要 root。是否执行取决于是否有一个属于该用户的 `systemd --user` 管理器实例在运行——登录会话会拉起它，未登录用户的实例需 `loginctl enable-linger`（规范常识，本目录未归档 logind 手册）。
- 用户单元只能以该用户身份执行（[02 篇第 3 节](02-systemd-service-timer与exec执行面.md) 引 systemd.exec.xml 729–730 行）；所以“普通用户目录下的用户单元”本身不构成提权，但如果它被 root 的 `systemctl --user` 或某个 root 服务间接拉起，要另论。
- 检测用户级持久化：`~/.config/systemd/user/` 下的 unit 文件、`.wants/` 链接、以及 `/run/user/<uid>/systemd/` 下的生成单元（generator 产物）都要看；只看系统侧就会漏掉这类“没有 root 的持久化”。

## 6. `[Install]` 段各指令（2394–2464 行）

- **2396–2401 行**：`[Install]` 段“carries installation information”，运行时不解释，只被 `systemctl enable/disable` 使用。与第 1 节 181–182 行呼应。
- **2405–2412 行（`Alias=`）**：额外名称列表，名称后缀须与原 unit 后缀相同；install 时由 `systemctl enable` 建符号链接；`mount`、`slice`、`swap`、`automount` 不支持别名（2411–2412 行）。
- **2418–2428 行（`WantedBy=`/`RequiredBy=`/`UpheldBy=`）**：可多次指定或空格分隔多个；在列出的各单元的 `.wants/`、`.requires/`、`.upholds/` 目录建符号链接；效果是从被列单元到当前单元加一条 `Wants=`/`Requires=`/`UpheldBy=` 依赖。
- **2430–2445 行（模板）**：模板单元列非模板单元时需 `DefaultInstance=` 或显式实例名；示例 `getty@.service` 的 `WantedBy=getty.target`，`systemctl enable getty@tty2.service` 会创建 `getty.target.wants/getty@tty2.service` → `getty@.service`（2434–2437 行）；模板列模板时，每个实例依赖同实例值的被列模板实例（2440–2445 行，例子 `monitor@.service` 的 `WantedBy=container@.target`）。

注释：

- `enable` 的产物 = **符号链接**，不是对 unit 文件的修改；`disable` 也只是删这些链接。因此残留的 unit 文件（“已 disable 但仍在磁盘”）完全正常，是否执行要看链接/依赖方向。
- `UpheldBy=` 是较新的依赖类型，出现在较旧发行版上会不识别；检测 `.upholds/` 目录时也要考虑版本差异（规范常识，systemd.unit.xml 的版本信息未逐条核对）。
- 2451–2462 行的 `Also=`（本节未展开引用）会让 `enable` 连带启用其它单元；清点 enable 结果时应把 `Also=` 指向的单元一并纳入，而不是只看文件里的 `WantedBy=`。

## 7. 清点清单（由以上行号归纳）

依据上述原文，可列出的持久化落点（相对文件系统路径）：

- 系统级 unit 文件：`/etc/systemd/system/`、`/usr/local/lib/systemd/system/`、`/run/systemd/system/`、`/usr/lib/systemd/system/`；D-Bus 配置目录 `/etc/systemd/system.control/`、`/run/systemd/system.control/`；transient `/run/systemd/transient/`。
- 依赖链接：上述目录内的 `*.wants/`、`*.requires/`、`*.upholds/`（含 `/etc/systemd/system/*.wants/` 及 `/usr/lib/systemd/system/*.wants/` 中由 enable 生成的部分）。
- 用户级：`~/.config/systemd/user/`、`/etc/xdg/systemd/user/`、`$XDG_CONFIG_HOME/systemd/user/`、`$XDG_CONFIG_DIRS/systemd/user/` 及对应的 `.wants/`、`.requires/`、`.upholds/`。
- 生成器输出：`/run/systemd/generator.early/`、`/run/systemd/generator/`、`/run/systemd/generator.late/` 以及用户侧的 generator 目录。
- 进程环境：`SYSTEMD_UNIT_PATH` 是否出现在 PID 1 或 `systemd --user` 的环境里。

这些路径的判断依据是上文引用的手册行；哪些目录在目标发行版上实际存在、加载情况如何，需要现场 `systemctl`/`systemd-analyze` 查看（规范常识，未执行）。
