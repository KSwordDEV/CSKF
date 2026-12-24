# USB HID 注入与 Facedancer：BadUSB 机制、描述符与授权边界（R-DEEP-074）

范围：USB HID 键盘的报告描述符与输入报告编码、Facedancer 3.0 的键盘设备实现（描述符、端点、字符到扫描码、报告发送）、USB 枚举与按键注入前提、主机侧可观测特征及授权边界。本文补齐 [USB与物理媒介.md](../../../安全开发/公开漏洞分析/初始访问与多阶段利用/命令卡/初始访问命令卡/USB与物理媒介.md)（R-IA-09）未接入真实 USB/BadUSB 的空白，但自身同样不接入真实硬件。

- 上游原文与许可：Facedancer 固定提交源码与许可见 [上游原文/README.md](上游原文/README.md)，校验和见 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)；本文行号指 `上游原文/facedancer/` 内对应原仓库路径的行号。
- 证据状态：**静态摘录**。源码与描述符均来自固定提交的静态读取；本文未运行 Facedancer、未连接任何 USB 硬件、未在真实主机上注入按键，也未采集枚举或 `usbmon` 日志。文中的最小示例与命令为设计示意，须先替换 `<...>` 占位符。
- 授权边界：只能在自有或书面授权的隔离测试主机上做 USB 设备模拟与输入演练；禁止插入他人终端、生产终端、带真实凭据/敏感数据的系统，也不得在未授权场景投递脚本或 shell 命令。测试前记录主机基线、断网/隔离与恢复步骤；出现未知设备安装或进程启动立即停止并排查。

## 1. 机制与上游材料拆解

### 1.1 HID 报告描述符的短项编码

Facedancer 在 [descriptor.py](上游原文/facedancer/facedancer/classes/hid/descriptor.py) 中把 HID 1.1 报告描述符的短项（short item）编码为字节序列：

```python
def _hid_item_generator(constant) -> Tuple[int]:
    size_code_map = {0: 0b00, 1: 0b01, 2: 0b10, 4: 0b11}
    def hid_item(*octets):
        size = len(octets)
        size_code = size_code_map[size]
        prefix = constant | size_code
        return (prefix, *octets)
    return hid_item
```

- `_hid_item_generator`（第 19–44 行）把数据类型标签与数据长度编码进前缀字节：`size_code_map` 将 0/1/2/4 字节映射为低 2 位；`hid_item` 对非 0/1/2/4 字节直接抛出 `ValueError`。注释引用 HID1.1 `[6.2.2.1 Items Types and Tags]`。
- `_io_item_generator`（第 46–70 行）生成 Main 项的 Input/Output/Feature 标志位（constant/variable/relative/wrap/nonlinear/preferred_state/nullable），注释引用 HID1.1 `[6.2.2.4]`；第 73–108 行定义 `INPUT`、`OUTPUT`、`FEATURE`、`COLLECTION`、`END_COLLECTION` 以及 Global/Local 项构造器。
- `HIDReportDescriptor`（第 136–160 行）把 `fields` 元组中的各项直接拼接成原始字节；若提供 `raw` 则原样返回。描述符是否被主机接受取决于各项顺序、Global 状态与 Report Size/Count 的累计长度，而不是单个字节。

### 1.2 USBKeyboardDevice 的设备描述符、接口与端点

[devices/keyboard.py](上游原文/facedancer/facedancer/devices/keyboard.py) 定义 `USBKeyboardDevice(USBDevice)`（第 23 行）和 `KEY_ROLLOVER = 8`（第 19 行）：

- 通用默认标识来自 [device.py](上游原文/facedancer/facedancer/device.py) 第 61–73 行：`DESCRIPTOR_TYPE_NUMBER = 0x01`、`vendor_id = 0x610b`、`product_id = 0x4653`；`USBKeyboardDevice` 第 27 行把 `product_string` 设为 `"Non-suspicious Keyboard"`。这些是 Facedancer 自身的默认值，不等于所有固件的枚举值。
- HID 接口 `KeyboardInterface`：`class_number = 3`（第 35 行，USB HID 类），输入端点 `KeyEventEndpoint` 为 IN 方向、`INTERRUPT` 传输、端点号 3、`interval = 10`（第 39–43 行）。
- HID 类描述符 `HIDDescriptor`（第 53–56 行）使用原始字节 `b'\x09\x21\x10\x01\x00\x01\x22\x2b\x00'`：长度 9、类型 `0x21`（HID）、`bcdHID = 0x0110`、国家码 0、下级描述符数 1、报告描述符类型 `0x22`、长度 `0x2b`（43 字节）。这是固定描述符串，不是从字段自动拼出的。
- `ReportDescriptor`（第 60–119 行）从 `GENERIC_DESKTOP / KEYBOARD` 的 Application Collection 开始，依次声明：8 个修饰键位（`LEFTCTRL`–`RIGHTMETA`，`REPORT_SIZE(1)`、`REPORT_COUNT(8)`、Input Variable）、1 字节常量填充（源码注释指出 Windows 在该零字节缺失时会忽略报告）、以及 0–`COMPOSE` 范围的 8 个按键码（`REPORT_SIZE(8)`、`REPORT_COUNT(KEY_ROLLOVER)`）。因此输入报告为 1 字节修饰键 + 1 字节保留零 + 8 字节按键码，共 10 字节，而不是经典 Boot 键盘的 8 字节（6 键）格式。

### 1.3 字符到扫描码与按键注入时序

[classes/hid/keyboard.py](上游原文/facedancer/facedancer/classes/hid/keyboard.py) 定义：

- `KeyboardModifiers(IntFlag)`（第 149 行）与 `KeyboardKeys(IntEnum)`（第 160 行），包含 `LEFTCTRL=0xe0`、`LEFTSHIFT=0xe1`、`LEFTALT=0xe2`、`LEFTMETA=0xe3` 等 HID Usage 键码。
- `KeyboardKeys.get_scancode_for_ascii`（第 336–346 行）查 `_ASCII_TO_KEYCODE` 表；表的高位 `0x80` 表示需要 Shift，`composite & 0x7F` 取出 7 位键码，返回 `(modifiers, scancode)`；表来源注释标注为 Adafruit HID 库的事实性键码表。

[devices/keyboard.py](上游原文/facedancer/facedancer/devices/keyboard.py) 负责生成并发送报告：

- `_generate_hid_report`（第 125–133 行）返回 `bytes([self.modifiers, 0, *scancodes])`，`scancodes` 取当前 `active_keys` 前 8 个并用 0 补齐；`handle_data_requested`（第 136–138 行）在主机通过 IN 中断端点请求数据时调用 `endpoint.send(report)`。
- `type_scancode`（第 169–187 行）先 `modifier_down`/`key_down`，`await asyncio.sleep(duration)`，再 `key_up`/`modifier_up` 并再次休眠；`type_string`（第 225–237 行）对每个字符调用 `type_letter`。默认 `duration=0.1` 秒，即按下与释放各等待约 100 ms，形成比人工键入更规整的节奏。
- `examples/rubber-ducky.py`（第 10–23 行）是上游自带示例：构造 `USBKeyboardDevice()`，休眠 2 秒后调用 `device.type_string("echo Hello, Facedancer!\n")`。该示例只演示按键输入，不包含提权、绕过登录或投递逻辑；复现时应把示例文本改为隔离靶场占位串 `<TEST_TEXT>`。

### 1.4 按键注入前提

1. **USB 数据通道与枚举**：目标主机 USB 端口支持数据传输且未被策略禁用（部分终端只允许充电、禁用新 USB 设备或强制 USB 白名单）；设备枚举后由系统的 HID 类驱动绑定，HID 报告经中断 IN 端点被内核输入子系统读取。
2. **输入焦点**：HID 键盘事件进入当前活动会话的焦点窗口；要影响某个字段或命令入口，测试主机必须已处于授权测试的解锁会话且焦点位于预期输入位置。锁屏、UAC 安全桌面、应用沙箱与输入法状态都会改变按键落点。
3. **权限与安全边界**：USB 标准本身没有键盘设备身份认证；主机侧是否允许新 HID 设备、是否启用 USB 外设控制、是否要求登录复核，决定后续动作是否有效。物理访问仍是前提，远程无法枚举 USB 设备。
4. **测试窗口**：应使用无真实凭据、无生产挂载的隔离主机或虚拟机直通端口；插入前记录已连接 USB 设备清单，结束后安全弹出并移除设备、卸载临时驱动或测试策略。

### 1.5 最小示例（上游 API 的静态示意，未运行）

代码卡：语言/运行时：Python 3.11+（Facedancer 3.0） ｜ 平台与架构：Linux x86-64 宿主 + Facedancer 兼容 USB 硬件（如 GreatFET/GreatDancer，按硬件后端核对） ｜ 依赖与版本：`facedancer`（固定提交见来源） ｜ 前提与权限：仅自有或书面授权的隔离测试主机，目标已进入测试输入窗口且无真实凭据/生产数据 ｜ 动作：枚举为 HID 键盘并向目标输入固定占位串 `<TEST_TEXT>` ｜ 占位符：`<TEST_TEXT>` ｜ 证据状态：静态摘录

```python
#!/usr/bin/env python3
# 文件：facedancer_hid_lab.py（隔离靶场示意，未在本库执行）
# 作用：用 Facedancer 的 USBKeyboardDevice 向授权测试主机输入固定占位文本。
# 注意：本脚本只是上游 examples/rubber-ducky.py 的改写示意；不要在未授权主机运行。
import asyncio
import logging

from facedancer import main
from facedancer.devices.keyboard import USBKeyboardDevice

# 占位文本由靶场操作者替换；不含真实口令、令牌或命令。
TEST_TEXT = "<TEST_TEXT>"

# 创建一个 HID 键盘设备对象；其 VID/PID 与报告描述符来自上游默认实现。
device = USBKeyboardDevice()

async def type_authorized_text():
    logging.info("等待目标主机完成枚举并进入授权测试窗口...")
    # 给主机 HID 驱动绑定与用户切换焦点留出时间。
    await asyncio.sleep(2)
    # 逐字符发送按键报告；duration 控制按下/释放间隔。
    await device.type_string(TEST_TEXT, duration=0.1)
    # 发送完毕后释放所有按键与修饰键，避免残留按键状态。
    device.all_keys_up()
    logging.info("靶场输入完成，保持空闲处理 USB 请求。")

# main() 启动后端事件循环并持续处理 USB 请求。
main(device, type_authorized_text())
```

条件：仅在隔离授权主机上运行；`<TEST_TEXT>` 用无意义的靶场标记（例如 `LAB-INPUT-ONLY`），不输入真实凭据或自动执行命令；完成后停止脚本并移除设备。
检测/噪声：主机侧会留下 USB 设备安装/枚举事件、HID 驱动绑定与来自该设备的按键输入；同一 VID/PID 也用于其他 Facedancer 开发与测试板，不能仅凭默认 VID/PID 判定恶意。

## 2. 检测观测与核对清单

### 2.1 主机与端点信号

- **USB 设备枚举**：Linux `dmesg` 可见 `usb <bus>-<port>: new ... USB device number ... using ...`、`input: ... as /devices/.../input/inputN`；`lsusb -v -d <VID>:<PID>` 显示 `bInterfaceClass 3 Human Interface Device`、`bInterfaceSubClass 1 Boot Interface Subclass`、`bInterfaceProtocol 1 Keyboard`（具体子类/协议以设备报告为准）、`Endpoint Descriptor` 的 `bInterval` 与 HID Report Descriptor 原始字节。Windows 可核对系统日志中的设备安装/枚举事件与 `Microsoft-Windows-UserPnp/DeviceInstall` 事件（事件 ID 随系统版本核对），以及注册表中 `USB\VID_<VID>&PID_<PID>` 的设备实例。
- **HID 交互**：在隔离主机用 `usbmon` 抓取该设备的控制与中断端点；报告描述符读取（GET_DESCRIPTOR/Report）与后续中断 IN 报告长度、字段（首字节修饰键、第二个字节 0、其后按键码）是否与声明一致。
- **输入时间线**：把设备插入/枚举时间、HID 驱动绑定时间与终端审计日志（登录、PowerShell/Shell 历史、命令执行遥测）对齐；自动化脚本的按键间隔通常比人工键入更均匀，但 `type_scancode` 默认间隔固定、容易形成规律。
- **主机基线**：记录测试前 `lsusb`/设备管理器清单、USB 外设控制策略、是否存在 KVM/虚拟键盘/远程支持设备；演练后核对新增设备与进程是否已清除。

### 2.2 误报边界与局限

- 正常键盘、KVM 切换器、扩展坞、虚拟化工具、远程管理卡和企业测试板都会产生 HID 键盘设备，且 Facedancer 自身默认 VID/PID 也可在别的实验环境中出现；不能仅以 VID/PID 或 `class 3` 判定攻击。
- HID 报告描述符可被自研固件改写成与普通键盘完全一致；静态源码只能给出示例实现的特征，不能当作所有 BadUSB 设备的固定指纹。
- 主机未开启 USB 审计或端点采集时，只能看到设备安装记录而看不到按键报告；需要结合进程执行、输入焦点与会话审计。

### 2.3 ATT&CK 与写卡提示

- 设备接入类行为可对照 ATT&CK `T1200`（Hardware Additions，硬件接入）；HID 输入本身没有独立子技术编号，具体技术 ID 与名称在写卡时对照本地 ATT&CK 版本核对。
- 本文不提供针对第三方终端的投递脚本、登录绕过或持久化步骤；如后续补写检测规则，应区分设备插入、HID 枚举与终端执行三段证据，不把单一事件写成结论。

## 3. 来源与许可

- 上游项目：Facedancer（Great Scott Gadgets），<https://github.com/greatscottgadgets/facedancer>；固定提交 `98790aa1b70785b235bfb2a39344c128a7c24ba9`（2026-11-05，`git clone --depth 1` 取得）；取得时间 2026-12-24；许可 BSD-3-Clause（上游 `LICENSE` 为三条款 BSD，源码文件头含版权与免责声明）。
- 归档范围：`LICENSE`、`README.md`、`facedancer/device.py`、`facedancer/classes/hid/descriptor.py`、`facedancer/classes/hid/keyboard.py`、`facedancer/devices/keyboard.py`、`examples/rubber-ducky.py`。未复制完整仓库、测试、后端与第三方依赖。
- 许可边界：上游原文独立归档，不并入自写 MIT 内容；Facedancer 为 BSD-3-Clause，保留原版权头与许可文本。本文中文拆解、示例注释与核对清单为本库补写（MIT）。
- 适用条件：仅用于授权隔离靶场与教学；USB HID 1.11 规范原文未在本文归档，描述符字段按上游源码注释与实现静态核对；实际主机的驱动、策略与事件 ID 随系统版本变化，写卡时核对。
- 证据状态：`静态摘录`（未运行示例代码、未连接 USB 硬件、未采集真实日志）。
