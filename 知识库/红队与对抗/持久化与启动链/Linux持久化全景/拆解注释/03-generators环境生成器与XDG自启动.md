# 03 生成器、环境生成器、XDG 自启动、模块加载与 udev

对象（均属上游原文，固定提交见 [上游原文/README.md](../上游原文/README.md)）：

- [`systemd/man/systemd.generator.xml`](../上游原文/systemd/man/systemd.generator.xml) 33–45、50–78、83–95、98–110
- [`systemd/man/systemd.environment-generator.xml`](../上游原文/systemd/man/systemd.environment-generator.xml) 34–46、51–72
- [`systemd/man/systemd-xdg-autostart-generator.xml`](../上游原文/systemd/man/systemd-xdg-autostart-generator.xml) 24、30–49、65–88
- [`systemd/man/modules-load.d.xml`](../上游原文/systemd/man/modules-load.d.xml) 26–29、36–45、51–54、61–65
- [`systemd/man/udev.xml`](../上游原文/systemd/man/udev.xml) 53–62、231–234、1351–1361
- [`kmod/man/modprobe.d.5.scd`](../上游原文/kmod/man/modprobe.d.5.scd) 52–69、71–87、89–118、120–135
- [`kmod/man/depmod.d.5.scd`](../上游原文/kmod/man/depmod.d.5.scd) 52–65、67–80、82–88、90–95

静态注释；未在主机上验证生成器或 udev 规则。

## 1. 生成器的路径与定位（systemd.generator.xml 33–45、50–78）

- **33–38 行**系统生成器路径：`/run/systemd/system-generators/*`、`/etc/systemd/system-generators/*`、`/usr/local/lib/systemd/system-generators/*`、`&SYSTEM_GENERATOR_DIR;/*`（编译期默认目录）。
- **40–45 行**用户生成器路径：`/run/systemd/user-generators/*`、`/etc/systemd/user-generators/*`、`/usr/local/lib/systemd/user-generators/*`、`&USER_GENERATOR_DIR;/*`。
- **50–57 行**描述：生成器是放在上述目录的可执行文件，systemd 在**启动极早期与配置重载时、在单元文件被加载之前**执行它们；用途是把“服务管理器不原生的配置与执行上下文参数”转换成动态生成的单元文件、符号链接或 drop-in。
- **59–65 行**：systemd 以三个目录参数调用每个生成器（early / normal / late），生成器在这三个目录里动态生成单元文件（普通、实例、模板）、`.d/` drop-in、或指向其它单元的符号链接以增加依赖、创建别名、实例化模板。**这三个目录都在单元加载路径内**。测试时可能只传一个参数，此时生成器须把三个路径视为相同。
- **67–69 行**：系统管理器执行的生成器运行在**私有可写 `/tmp`、其余文件系统只读（除生成器输出目录）**的沙箱里。
- **71–78 行**：`generator.early` 优先级高于 `/etc`；`generator` 低于 `/etc` 但高于 `/usr`；`generator.late` 低于所有其它配置。
- **83–88 行**：前面的生成器目录覆盖后面的同名生成器；**指向 `/dev/null` 的符号链接或空文件可屏蔽一个生成器**；**最高优先级的两个目录的顺序与单元加载路径相反——`/run` 下的生成器覆盖 `/etc` 下的**（87–88 行）。
- **90–95 行**：安装新生成器或改配置后，`systemctl daemon-reload` 会删除旧的生成结果、重跑所有生成器，并让 systemd 重新从磁盘加载单元。

注释：

- “生成器目录的 `/run` 覆盖 `/etc`”与“单元目录的 `/etc` 覆盖 `/usr`”方向相反，是很容易搞错的一点。检测上 `/run/systemd/system-generators` 里的可执行文件优先级最高，应当优先检查（它是内存文件系统，但可在启动早期被写入——写入来自谁需要结合实际启动链判断，本目录未归档相关机制，属预期推理）。
- 生成器输出的单元是动态的、先于单元加载的；`systemd-analyze cat-config`/`systemd-analyze dump`（规范常识，本目录未归档该工具手册）是查看它们的手段之一。
- 生成器是**可执行文件持久化**面：放在 `/etc/systemd/system-generators/` 或 `/usr/local/lib/systemd/system-generators/` 的可执行程序会在每次启动及 `daemon-reload` 时执行。只 grep `.service` 文件的清单看不到它。

## 2. 生成器输出的优先级（generator.xml 98–110 行）

本节行号范围 98–110 为上述优先级/输出目录的延续小节（见 [文件](../上游原文/systemd/man/systemd.generator.xml)；具体表格行以文件为准），与 71–78 行所给出的三段结论一致：early > `/etc` > normal > `/usr` > late。与 [01 篇](01-systemd-unit加载路径与Install段.md) 的系统加载路径表（395–436 行）合并阅读即可得到完整的覆盖顺序。

## 3. 环境生成器（environment-generator.xml 34–46、51–72）

- **34–46 行**路径：系统侧 `/run/systemd/system-environment-generators/*`、`/etc/systemd/system-environment-generators/*`、`/usr/local/lib/systemd/system-environment-generators/*`、编译期目录；用户侧 `/run/systemd/user-environment-generators/*`、`/etc/systemd/user-environment-generators/*`、`/usr/local/lib/systemd/user-environment-generators/*` 等。
- **51–58 行**：在每个管理器启动的极早期与配置重载时执行，**在 `systemd.generator` 之前、在启动任何单元之前**；环境生成器能覆盖管理器导出给服务及其它进程的环境。
- **60–65 行**：排在前的目录覆盖排在后的同名文件。
- **66–69 行**：同生成器，指向 `/dev/null` 的符号链接或空文件可屏蔽；`/run` 覆盖 `/etc`。
- **71–72 行**：`systemctl daemon-reload` 会重跑所有环境生成器并更新环境。

注释：环境生成器输出的环境变量会被 manager 导出给服务——**这是通过环境变量影响所有服务的面**（例如设置会进入每个服务的变量）。它与直接写 unit 的 `Environment=` 不同，没有单个 unit 文件可查。检测上应把 `*-environment-generators` 目录纳入文件完整性范围，并在意 `systemd` 管理器环境是否被其改写（预期推理；导出环境的具体字段属规范常识，未归档）。

## 4. XDG autostart 生成器（systemd-xdg-autostart-generator.xml 24、30–49、65–88）

- **24 行**：生成器路径 `/usr/lib/systemd/user-generators/systemd-xdg-autostart-generator`（用户生成器）。
- **30–36 行**：为 XDG autostart 文件创建 `.service` 单元，使桌面环境可把自启动委托给 systemd。
- **38–42 行**：生成的单元可由桌面环境通过 `xdg-desktop-autostart.target` 启动。
- **44–49 行**：XDG autostart 可用标准化与非标准化键作条件；生成器会为这些键创建一个或多个 `ExecCondition=` 条目；非标准键使用桌面环境提供的辅助程序；**所有 `ExecCondition=` 必须成功，应用才会启动**（49 行）。
- **65–88 行**转换表：

| 键 | 行为（行号） |
| --- | --- |
| `Hidden=`、`X-systemd-skip=` | 为真时不生成服务（66–67） |
| `OnlyShowIn=`、`NotShowIn=` | 生成 `ExecCondition=`，用 `systemd-xdg-autostart-condition`（70–71） |
| `TryExec=` | 二进制不存在或不可执行时不生成（74–75） |
| `AutostartCondition=`（GNOME 扩展） | 生成 `ExecCondition=`，用 `gnome-systemd-autostart-condition`（78–79） |
| `X-GNOME-Autostart-Phase=` | 为任意值都不生成（82–83） |
| `X-KDE-autostart-condition=` | 生成 `ExecCondition=`，用 `kde-systemd-start-condition`（86–87） |

注释：XDG autostart 的目录位置（`~/.config/autostart`、`/etc/xdg/autostart`）来自 freedesktop autostart 规范，本目录未归档该规范，属规范常识。观测上的汇合点：用户 autostart 文件写入后，用户 `systemd` 侧会出现由生成器创建的 `app-*.service` 与 `ExecCondition=` 条目（规范常识补充命名）。只看 `~/.config/autostart` 看不到生成的 `ExecCondition=`；只看 `~/.config/systemd/user` 看不到源头的 `.desktop`；两边要对照看。

## 5. `modules-load.d`（modules-load.d.xml 26–29、36–45、51–54、61–65）

- **26–29 行**四个目录：`/etc/modules-load.d/*.conf`、`/run/modules-load.d/*.conf`、`/usr/local/lib/modules-load.d/*.conf`、`/usr/lib/modules-load.d/*.conf`。
- **36–45 行**：`systemd-modules-load.service` 在开机时读取这些文件，按静态列表加载内核模块；文件命名风格 `/etc/modules-load.d/<program>.conf`；手册指出“通常更好的做法是依赖内核模块自带的 PCI/USB/DMI ID 自动加载，而非静态配置”，并表示多数现代内核模块已为自动加载做好准备（41–45 行）。
- **51–54 行**格式：每行一个模块名；空行及首个非空白字符为 `#` 或 `;` 的行被忽略。
- **61–65 行**示例：`/etc/modules-load.d/virtio-net.conf`，注释行加一行 `virtio-net`。

注释：静态模块列表本身合法且常见（虚拟化、容器镜像里尤其多）；“列出模块名”不等于恶意。检测上应把“该目录出现新 `.conf` 且其中模块官方仓库不存在/不在包清单内”当作更强信号（预期推理）。另外加载模块的副作用可经 `modprobe.d` 的 `install` 指令执行命令（下节）。

## 6. udev 规则的路径与外部程序执行（udev.xml 53–62、231–234、1351–1361）

- **53–62 行**：规则从 `/usr/lib/udev/rules.d`、`/usr/local/lib/udev/rules.d`、`/run/udev/rules.d`、`/etc/udev/rules.d` 读取；所有规则文件不论目录**统一按字典序排序处理**；**同名文件互相替换**；`/etc` 优先级最高，`/run` 高于 `/usr` 同名；在 `/etc` 放一个与 `/usr/lib` 规则同名的、指向 `/dev/null` 的符号链接可禁用该规则（61–62 行）。
- **231–234 行**：`RUN{builtin}`、`RUN{program}` 赋值键。
- **1351–1361 行 `Program Execution`**：`PROGRAM`、`IMPORT{program}` 匹配键与 `RUN{program}` 赋值键在事件处理过程中执行外部程序（1354–1355）；`IMPORT{builtin}`、`RUN{builtin}` 使用内置程序（1356–1357）；程序名与参数以空格分隔，单引号可用于带空格的参数；未给绝对路径时程序应在 `/usr/lib/udev` 下，否则必须用绝对路径（1359–1361）。

注释：

- udev 规则在**设备事件**（插拔、驱动加载等）发生时由 `systemd-udevd` 执行，不是只在开机时（规范常识）。`RUN{program}+=` 是向已分配的值**追加**而非覆盖（`+=` 的语义，规范常识，udev 的赋值运算符表未在本节引用）——一条追加规则的改动很不起眼。
- 检测上应监控 `/etc/udev/rules.d/` 与 `/run/udev/rules.d/` 的写入（新增/修改 `RUN{program}` 或 `IMPORT{program}` 的行）；`/run` 下的规则重启后消失，`/etc` 下的持续存在。

## 7. `modprobe.d`：`install`、`blacklist`、`mask`（modprobe.d.5.scd 52–69、71–87、89–118、120–135）

- **52–53 行**：配置目录可经 `MODPROBE_OPTIONS` 环境变量改变（详见 `modprobe(8)`，本目录未归档）。
- **57–69 行 `alias`**：给模块别名，支持通配；别名不能指向另一个别名，但别名可带选项。
- **71–87 行 `blacklist`**：`blacklist` 只忽略该模块的内部别名；**不阻止按模块名直接加载**（80–82 行）：例如 `modprobe net-pf-10` 不消音，但 `modprobe af_key` 仍可。仅在 `modprobe --use-blacklist` 时让黑名单生效；**若想彻底禁止加载，用 `mask`**（84–85 行）。手册注明过去常用的 `install <mod> /bin/true` 或 `/bin/false` 办法现已不推荐（85–87 行）。
- **89–118 行 `install`**：命令指示 `modprobe` 在原本应插入模块时改为运行任意 shell 命令；示例 `install fred /sbin/modprobe barney; /sbin/modprobe --ignore-install fred`，并提醒第二个 `modprobe` 需带 `--ignore-install` 以免再次触发同一 `install`（95–99 行）。该指令的长期前景不保证，手册表示未来会以弃用警告取代（101–110 行）。`$CMDLINE_OPTS` 会被替换为命令行上的选项（112–118 行）。
- **120–122 行 `mask`**：彻底禁止按名或别名加载。
- **124–131 行 `options`**：每次插入时附加模块参数。
- **133–135 行 `remove`**：`modprobe -r` 时执行的命令（同 `install` 的机制）。

注释：

- `install <名> <任意命令>` 是“加载模块”被替换为任意命令执行的入口；触发条件是有人/内核请求该模块（`modprobe <名>` 或内核的模块请求——后者在 `modules.alias` 命中后由 `modprobe` 处理，属规范常识）。写 `/etc/modprobe.d/*.conf` 需 root。
- 检测重点：`/etc/modprobe.d/`、`/run/modprobe.d/`、`/usr/local/lib/modprobe.d/`、`/usr/lib/modprobe.d/` 下文件出现 `install`/`remove` 行（尤其是路径或命令不在包清单中）；同时注意 `options` 可改模块行为而不执行命令。

## 8. `depmod.d`（depmod.d.5.scd 52–65、67–80、82–88、90–95）

- **52–65 行 `search`**：给出 `depmod` 处理模块目录子目录的顺序，先列高优先、后列低优先；特殊关键字 `built-in` 指内核安装的标准模块目录，`external` 指 `external` 命令定义的外部目录列表（57–60 行）；**默认搜索串是 `"updates built-in"`**（62–64 行）。
- **67–80 行 `override`**：在两个以上同名模块被处理时，强制指定取哪一份；`kernelversion` 可用 `*`；示例 `override kmod * extra` 让 `extra` 子目录下的同名模块优先于内核自带的（75–80 行）。
- **82–88 行 `external`**：指定外部模块目录列表，这些目录**按 `search` 给出的优先级顺序检查**，列表内先列高优先；`kernelversion` 是 POSIX 正则或 `*` 通配（84–88 行）。
- **90–95 行 `exclude`**：排除尾部子目录，不参与模块搜索。

注释：`updates` 排在 `built-in` 之前（默认搜索串），意味着 `/lib/modules/<ver>/updates/` 下的同名模块会遮住内核自带的；只比对 `/lib/modules/<ver>/kernel/` 的原始模块会漏掉被替换的 `.ko`（预期推理）。`depmod` 在模块安装或内核更新时运行（规范常识，本目录未归档 depmod.8）。
