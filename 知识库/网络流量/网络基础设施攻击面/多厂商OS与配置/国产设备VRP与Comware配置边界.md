# 国产设备 VRP 5.20/8.x、Comware 7、RGOS 11.x 配置边界（R-DEEP-102）

范围：华为 VRP 5.20 / VRP 8.x、华三 Comware 7、锐捷 RGOS 11.x 的管理员级别、AAA 认证回退、配置模式切换、保存与导出审计。机制拆解依据开源驱动源码静态摘录；厂商手册正文未取得，级别名称、AAA 命令与导出语法标「写卡时核对」。仅用于授权资产核对，不含绕过或攻击步骤。

## 机制与材料拆解

### 1. 平台与驱动映射

- [上游原文/netmiko/ssh_dispatcher.py](上游原文/netmiko/ssh_dispatcher.py) 第 313、320–321、358 行将 `hp_comware`、`huawei_vrp`、`huawei_vrpv8`、`ruijie_os` 映射到 `HPComwareSSH`、`HuaweiSSH`、`HuaweiVrpv8SSH`、`RuijieOSSSH`；对应 Telnet 变体在同文件后半段注册。说明三类设备在 CLI 交互层被视作不同平台，不能把 Cisco IOS 的 `enable 15` 模型直接套用。
- [上游原文/netmiko/LICENSE](上游原文/netmiko/LICENSE) 为 MIT 许可；目录总说明见 [上游原文/README.md](上游原文/README.md)。
- 继承关系差异：`HuaweiBase` 继承 `NoEnable` + `CiscoBaseConnection`，`HPComwareBase` 继承 `CiscoSSHConnection` 并重写 `enable()`，`RuijieOSBase` 直接使用 `CiscoBaseConnection.enable()`；三者对“enable 语义”的实现不同，自动化核对时不可共用同一套模式判定正则。

### 2. 华为 VRP 5.20 / VRP 8.x：视图层级、登录提示与配置保存

- [上游原文/netmiko/huawei.py](上游原文/netmiko/huawei.py) 的 `HuaweiBase`（第 13–16 行）继承 `NoEnable` 与 `CiscoBaseConnection`，`prompt_pattern = r"[\]>]"`，`password_change_prompt = r"(?:Change now|Please choose)"`。`NoEnable` 表明 VRP 不使用 Cisco 式 `enable` 提权，而是以用户视图 `<HOSTNAME>` 与系统视图 `[HOSTNAME]` 区分操作上下文。
- 同文件 `config_mode()`（第 42–50 行）默认 `config_command="system-view"`，`exit_config_mode()`（第 52–54 行）默认 `exit_config="return"`、`pattern=r">"`，`check_config_mode()`（第 56–60 行）以 `]` 判定系统视图。`set_base_prompt()`（第 62–95 行）注释说明剥离 `< >` 或 `[ ]` 提示符，并针对 USGv5 HA 去掉前导 `HRP_.` 字符。
- 同文件 `session_preparation()`（第 18–26 行）使用 `screen-length 0 temporary` 临时关闭分页；`strip_ansi_escape_codes()`（第 28–40 行）注释指出 VRP 会在输出中插入空格加 `ESC[1D` 左移光标，解析审计文本时需先清理该序列，否则命令与参数之间出现多余空格。
- 配置保存：`HuaweiBase.save_config()`（第 97–147 行）默认 `cmd="save"`、`confirm=True`、`confirm_response="y"`，文档字符串列出实际提示“Warning: The current configuration will be written to the device. Are you sure to continue?[Y/N]:y”及两种成功输出“Configuration file had been saved successfully”与“Info: Save the configuration successfully.”；另有“Note: The configuration file will take effect after being activated.”，说明配置文件保存与生效可分离。
- 登录态审计线索：`HuaweiSSH.special_login_handler()`（第 156–168 行）处理首次登录强制改密提示（`Change now|Please choose`，驱动回复 `N`）以及“security risks in the configuration file”保存提示；这些提示会在登录审计与会话记录中留下痕迹。
- VRP 8.x 差异：`HuaweiVrpv8SSH`（第 222–275 行）注释“Huawei VRPv8 requires you not exit from configuration mode.”，`send_config_set()` 默认 `exit_config_mode=False`；`commit()`（第 234–274 行）默认 `commit`，可带 `comment "<comment>"`，并以 `Failed to generate committed config` 判定失败。VRP 8.x 的候选配置提交模型与 VRP 5.x 的即时生效不同，配置回退审计需分开处理。
- 登录风险提示（VRP）：`HuaweiSSH.special_login_handler()` 中“security risks in the configuration file”提示会连续发送两次 `Y` 并等待 `saved successfully`，这意味着某些 VRP 版本在首次登录时会主动保存配置文件；审计设备首次上线或账号首次登录时的配置时间戳变化，应把该行为纳入误报边界。

| VRP 分支 | 驱动类 | 配置模式与保存/提交 |
| --- | --- | --- |
| VRP 5.x（5.20 系列） | `HuaweiSSH` | `system-view` 进入系统视图；`save` 写盘并需 `y` 确认；无 `HuaweiVrpv8SSH.commit()` 候选配置提交流程 |
| VRP 8.x | `HuaweiVrpv8SSH` | 同用 `system-view`；配置会话不主动退出系统视图；`commit` / `commit comment "<comment>"` 提交候选配置 |

注：具体管理员级别号与 AAA 命令因厂商手册未取得，标「写卡时核对」，上表只记录驱动源码可证实的交互差异。

### 3. 华三 Comware 7：system-view 与 save force

- [上游原文/netmiko/hp_comware.py](上游原文/netmiko/hp_comware.py) 的 `HPComwareBase`（第 7–15 行）继承 `CiscoSSHConnection`，`prompt_pattern = r"[>\]]"`；构造参数注释“Comware doesn't have a way to set terminal width which breaks cmd_verify”，故默认 `global_cmd_verify=False`。
- 同文件 `session_preparation()`（第 22–33 行）处理“Press Y or ENTER to continue, N to exit.”横幅，随后用 `screen-length disable` 关闭分页；`config_mode()`（第 35–40 行）默认 `system-view`，`exit_config_mode()`（第 42–44 行）默认 `return`，`check_config_mode()`（第 46–62 行）以 `]` 判定系统视图。
- 同文件 `enable()`（第 137–144 行）注释“enable mode on Comware is system-view.”，`check_enable_mode()`（第 150–152 行）同样以 `]` 判定；`save_config()`（第 159–163 行）默认 `cmd="save force"`，即保存配置时跳过交互确认。因此 Comware 的“提权”与“配置模式”在驱动层是同一概念，审计时不能把进入 `system-view` 与账号权限提升混为一谈。
- `set_base_prompt()`（第 104–135 行）注释说明剥离 `< >` 或 `[ ]`，并针对防火墙 HA 去掉前导 `RBM_.` 字符；与 VRP 的 `HRP_.` 处理对应，避免把 HA 前缀误判为不同设备。
- `_prompt_handler()`（第 96–103 行）注释指出 Comware 在 `find_prompt()` 之后可能残留 `<HOSTNAME>` 提示符片段，需 `clear_buffer()` 后再读命令输出；解析 Comware 审计文本时若首行出现孤立提示符，应作为解析噪声剔除，不应记为命令回显。

### 4. 锐捷 RGOS 11.x：enable 与 write

- [上游原文/netmiko/ruijie_os.py](上游原文/netmiko/ruijie_os.py) 的 `RuijieOSBase`（第 9–10 行）继承 `CiscoBaseConnection`，`prompt_pattern = r"[>#]"`。与 VRP/Comware 不同，RGOS 保留 Cisco 式 `>`/`#` 提示符与 `enable` 提权。
- 同文件 `session_preparation()`（第 12–27 行）先检测 `Do you want to change the password` 提示并回复 `n`，随后注释“Ruijie OS requires enable mode to set terminal width”，调用 `self.enable()` 后执行 `terminal width 256` 与 `terminal length 0`。这说明只读巡检在 RGOS 上也可能触发 `enable`，需在授权范围内进行。
- 同文件 `save_config()`（第 29–33 行）默认 `cmd="write"`；`RuijieOSTelnet` 默认 `default_enter="\r\n"`（第 40–43 行）。

### 5. 管理员级别、AAA 与配置导出审计边界

- 三平台共同点：账号权限由本地用户级别/角色与 AAA（RADIUS/TACACS+）下发共同决定；配置模式切换、保存与配置文件导出均应纳入变更审计。
- AAA 核对边界：外部 RADIUS/TACACS+ 失效时是否回退到本地用户、回退后本地用户级别是否受限，属于与账号级别同等重要的控制项；具体 `authentication-scheme`、`authorization-scheme` 与服务器组语法需按厂商手册核对（写卡时核对）。
- 只读核对边界：在 RGOS 上设置终端宽度需要 `enable`，在 VRP/Comware 上读取配置通常在用户视图即可；自动化巡检前应按平台区分是否需要提权，避免把巡检工具自身行为计为权限提升事件。
- 未取得厂商手册正文（见 [上游原文/README.md](上游原文/README.md)）：VRP 的管理员级别编号与 `local-user ... privilege level`、Comware 7 的 `authorization-attribute level`、RGOS 11.x 的 `privilege` 与 `aaa authorization` 语法、以及配置文件导出命令（如 TFTP/FTP/SCP 导出）均为「写卡时核对」，不得凭经验补全具体级别号或命令参数。
- 配置拆解关注点：①当前生效配置文件名与下次启动配置文件名是否一致；②保存操作是否产生确认提示或 `save force` 式的免确认行为；③VRP 8.x `commit` 记录是否带 comment；④配置导出目标地址、账户与时间点是否在运行配置或审计日志中留痕。
- 保存行为差异汇总：VRP 5.x/8.x 的 `save` 带 `Continue? [Y/N]` 交互确认（由驱动 `confirm=True` 处理）；Comware 7 的 `save force` 默认免确认；RGOS 11.x 的 `write` 默认无确认交互。审计“无工单配置变更”时，Comware 与 RGOS 的保存动作更容易在单次会话内完成，需结合登录来源与命令审计回溯。
- 导出审计落点：设备侧配置导出常通过 FTP/TFTP/SCP 或管理面页面完成；无论具体命令为何（写卡时核对），审计记录至少应包含操作账户、源/目的 `<DEVICE_IP>`、文件名、时间戳与传输协议，并将导出文件按包含凭据哈希与拓扑的敏感资料管理。

## 检测观测与核对清单

- 信号：VRP/Comware 系统视图内出现新建高权限本地用户或修改 AAA 方案；VRP 8.x 出现无 comment 或来源异常的 `commit`；Comware `save force` 后配置文件时间戳变化但无对应工单；RGOS 异常 `enable` 成功与 `write` 保存；配置文件被导出到非管理网段地址。
- 日志与事件字段：优先核对设备本地日志/审计中的用户登录、命令记录、配置保存与 FTP/TFTP/SCP 传输记录；具体字段名与 SIEM 映射写卡时核对。
- 核对顺序：①采集 `<DEVICE_IP>`、`<VENDOR>`、`<OS_VERSION>`、`<USER_LEVEL>`、`<AAA_METHOD>`、`<STARTUP_CONFIG_FILE>`；②比对运行配置与启动配置的最后保存时间与文件大小；③核对本地用户级别/角色与 AAA 授权下发的差异；④核对导出目标与登录来源是否属于管理网段。

| 核对项 | 只读证据（或待核对入口） | 需关联判断 |
| --- | --- | --- |
| 当前视图与会话模式 | 提示符 `<...>` / `[...]` / `>` / `#`；VRP `]`、Comware `]`、RGOS `#` | 是否处于配置视图，是否与账号应有权限匹配 |
| 本地用户与级别 | 厂商命令写卡时核对；结合 `show`/`display` 类只读输出 | 是否存在超出授权基线的高级别本地账号 |
| AAA 认证与授权 | 运行配置中 AAA 方案与服务器组；具体命令写卡时核对 | 外部 AAA 不可用时是否回退到本地高权限账号 |
| 配置保存与生效 | 启动配置文件名、文件大小、时间戳；VRP 8.x 提交记录 | 保存与生效是否分离，是否存在无工单提交 |
| 配置导出与传输 | 设备日志中的 FTP/TFTP/SCP 传输记录 | 目标地址是否属于管理网段，文件内容是否加密保管 |

- 误报边界一：VRP 输出中的 `ESC[1D` 光标左移序列会在文本中插入空格，可能使命令匹配规则漏报或误报（见 `strip_ansi_escape_codes()` 注释）。
- 误报边界二：Comware 进入 `system-view` 是配置模式而非独立的 `enable` 提权动作；驱动把两者都映射到 `enable()` 仅是为统一接口。
- 误报边界三：RGOS 只读采集前自动执行 `enable` 以设置终端宽度，不能把该 `enable` 直接判为提权滥用，应结合账号授权与后续命令。
- 误报边界四：设备 HA 主备切换后提示符出现 `HRP_.` 或 `RBM_.` 前缀（见 `huawei.py` 与 `hp_comware.py` 的 `set_base_prompt()`），不代表主机名或设备身份被替换。
- 权限/检测映射：ATT&CK ID 写卡时核对（本批未逐条映射 technique ID）。

## 来源与许可

- 来源：netmiko（https://github.com/ktbyers/netmiko），固定提交 `228851505114e80ab4bbac382751262af0819196`，MIT 许可，库内 [上游原文/netmiko/LICENSE](上游原文/netmiko/LICENSE)；目录总说明见 [上游原文/README.md](上游原文/README.md)。
- 厂商官方配置指南：上游原文未取得（原因：华为支持站点返回 HTTP 403；H3C、锐捷文档中心需 JS/检索，静态抓取未取得对应手册正文）。管理员级别编号、AAA 与导出命令待取得授权手册后补齐。
- 取得时间：2026-12-24。
- 适用条件：仅用于授权资产的配置模式与保存行为核对；本文不替代厂商手册，具体命令与级别写卡时核对。
- 证据状态：文档核对。
