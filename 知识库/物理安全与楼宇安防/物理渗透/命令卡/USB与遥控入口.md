# USB 与 315/433 MHz 遥控入口核对（R-DEEP-149，含 R-KALI-253 补写）

服务：USB HID/大容量存储与 315/433 MHz 无线遥控（本地外设与 RF 旁路） ｜ 端口：本地 USB 总线；RF 接收 315/433.92 MHz（无网络端口，SDR 输入） ｜ 动作：只读枚举 HID 报告描述符与大容量存储接口、usbmon 抓包与 usbrip 历史审计、离线解码遥控帧并核对滚动码重放边界 ｜ 工具：`lsusb`、`usbhid-dump`、`usbmon`、`usbrip`、`lsblk`、`blkid`、`findmnt`、`rtl_433`、`Get-PnpDevice`、`pnputil` ｜ 适用系统与版本：Linux（usbutils、usbhid-dump、usbmon、usbrip 2.2.2、rtl_433 25.12）；Windows 10/11（PowerShell 5.1+） ｜ 前提：仅限自有设备、书面授权与隔离终端；不插入未知 USB，不对第三方遥控/门禁/车辆发射；测试前记录主机基线、离网与恢复步骤；usbmon/usbrip 数据含本机 USB 设备与使用痕迹，按敏感材料处理 ｜ 占位符：`<VID>`、`<PID>`、`<BUS>`、`<DEV>`、`<DEVICE_NODE>`、`<MOUNT_POINT>`、`<RF_CAPTURE_FILE>`、`<CAPTURE_SECONDS>`、`<DECODER_ID>`、`<AUTH_JSON>` ｜ 证据状态：文档核对

## 1. 标题与范围

本卡对应 `RED-HANDOFF.md` 的 R-DEEP-149，补齐 [USB与物理媒介.md](../../../安全开发/公开漏洞分析/初始访问与多阶段利用/命令卡/初始访问命令卡/USB与物理媒介.md)（R-IA-09，仅卷/镜像/策略演练）未触及物理 USB 入口的空白；HID 描述符与按键注入的进一步机制见 [BadUSB与Facedancer.md](../../../二进制/固件与硬件安全/外设接口/BadUSB与Facedancer.md)（R-DEEP-074，`静态摘录`）。本卡覆盖三类入口的**只读核对**：USB HID 描述符（报告长度、修饰键与按键数组）、USB 大容量存储（MSC/BOT 接口与 SCSI 命令面）、315/433 MHz 固定码/滚动码遥控帧（仅离线解码与理论重放边界）；R-KALI-253 补写 `usbmon` 抓包与 `usbrip` 日志审计命令见第 3 节末尾。不提供面向第三方终端的投递脚本、自动按键或实际发射步骤。证据状态：**文档核对**。

## 2. 机制与材料拆解

### 2.1 HID 报告描述符与设备描述

Facedancer 用短项编码器生成 HID 1.1 报告描述符（[descriptor.py L19-L44](../上游原文/facedancer/facedancer/classes/hid/descriptor.py#L19-L44)）：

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

- 前缀低 2 位表示后续数据长度（0/1/2/4 字节），`size_code_map` 之外的长度直接报错；`HIDReportDescriptor`（L136-L160）把 `fields` 顺序拼为原始字节。
- 键盘示例的 HID 类描述符是固定 9 字节 `b'\x09\x21\x10\x01\x00\x01\x22\x2b\x00'`（[keyboard.py L53-L56](../上游原文/facedancer/facedancer/devices/keyboard.py#L53-L56)）：长度 9、类型 `0x21`（HID）、`bcdHID=0x0110`、报告描述符类型 `0x22`、长度 `0x2b`（43 字节）。
- 报告描述符（L60-L107）先声明 8 个修饰键位（`REPORT_SIZE(1)`、`REPORT_COUNT(8)`），再声明 1 字节常量零填充（源码注释说明 Windows 在该零字节缺失时会忽略报告），最后声明 `REPORT_COUNT(KEY_ROLLOVER)` 个 8 位按键码；设备每份报告由修饰键字节、零字节和按键码数组组成。
- `_generate_hid_report`（L125-L134）与 `type_scancode`（L169-L187）说明报告在主机 IN 中断请求后经端点发送，按键按下/释放间以固定 `duration` 休眠；这解释了 HID 设备既可是键盘也可伪装成其他 HID 功能，不能仅凭“USB 键盘”名称判断来源。

### 2.2 大容量存储（MSC/BOT）接口与命令面

Facedancer 的 U 盘模拟（[umass.py L35-L52](../上游原文/facedancer/facedancer/devices/umass/umass.py#L35-L52)）直接给出 USB Mass Storage Class 的三元组：`class_number = MASS_STORAGE`（`0x08`）、`subclass_number = 0x06`（SCSI transparent command set）、`protocol_number = 0x50`（Bulk-Only Transport，BOT），数据端点均为 Bulk IN/OUT，批量包 64 字节。默认描述符借用常见 U 盘 VID/PID（L55-L60），说明枚举标识可被任意固件改写，不能作为设备可信依据。

SCSI 命令处理在 `handle_scsi_command`（L186-L214）按 CBW 的 `cb[0]` opcode 分派；`handle_inquiry`（L249-L275）返回设备类型/可移动位/厂商与产品字符串，`handle_get_read_capacity`（L320-L332）返回最后 LBA 与 512 字节块大小；`handle_data_received`（L154-L183）在数据阶段后发送带 `USBS` 签名的 CSW。镜像侧 `DiskImage` 固定 512 字节扇区（[disk_image.py L6-L35](../上游原文/facedancer/facedancer/devices/umass/disk_image.py#L6-L35)），`RawDiskImage`/`FAT32DiskImage` 分别对应文件镜像与合成 FAT32 镜像；这要求终端侧同时观察 USB 枚举、块设备创建、文件系统识别与自动挂载，而不是只看“发现新盘”。

```udev
# /etc/udev/rules.d/99-lab-usb-only.rules（仅隔离测试机使用，测试后删除）
# 说明：规则只用于记录/冻结测试期间的新 USB 设备，不替代终端白名单；
# ACTION=="add" 与 ATTR{idVendor}/ATTR{idProduct} 需按自有测试设备替换占位符。
ACTION=="add", SUBSYSTEM=="usb", ATTR{idVendor}=="<VID>", ATTR{idProduct}=="<PID>", ENV{LAB_USB_SEEN}="1", RUN+="/bin/sh -c 'logger -t lab-usb \"seen <VID>:<PID> bus %s dev %s\"'"
# 对未知大容量存储可临时置位 authorized=0 阻止驱动绑定（恢复时删除规则或置回 1）。
ACTION=="add", SUBSYSTEM=="usb", ENV{DEVTYPE}=="usb_device", ATTR{authorized}="0"
```

### 2.3 315/433 MHz 固定码与滚动码边界

`rtl_433` 是通用 ISM 频段接收解码器，覆盖 433.92 MHz、315 MHz 等频段，支持 RTL-SDR/SoapySDR 输入（[rtl_433/README.md L3-L6](../上游原文/rtl_433/README.md#L3-L6)），其 CLI 提供 `-f` 频率、`-R` 解码器、`-T` 抓取时长与 `-F json` 输出（L33-L57）。它是**只接收**工具，本卡不引入任何发射链路。

- **固定码**：[generic_remote.c L1-L17](../上游原文/rtl_433/src/devices/generic_remote.c#L1-L17) 对应 PT2260/PT2262、SC2260/SC2262、EV1527 等固定码/学习码遥控，解出 16 位 ID 与 8 位命令；无滚动计数器，重放同一帧即可重复同一动作，因此“能否重放”的关键在接收端是否配对白名单、是否只在门禁/限位控制器内接受。
- **滚动码**：Somfy RTS 在 [somfy_rts.c L40-L48](../上游原文/rtl_433/src/devices/somfy_rts.c#L40-L48) 的注释给出 56 位（7 字节）Manchester 数据：每后续字节与上一扰码字节 XOR；字段依次为 `byte0` 随机种子（扰码器密钥）、`byte1` 高半字节控制命令/低半字节校验、`byte2-3` 大端重放计数器、`byte4-6` 遥控器地址。滚动计数器和扰码种子意味着原样重放通常只在极少数窗口内被接受，拷录完整序列也不等于能生成“下一帧”。
- **待核实与例子**：`chamberlain_cwpirc.c L20-L36` 说明某类传感器消息每 30/35 分钟变化，作者不敢断言其为滚动码；[somfy_iohc.c L1-L40](../上游原文/rtl_433/src/devices/somfy_iohc.c#L1-L40) 则包含 MAC 计数器、48 位 MAC 与 CRC。复现仅限于自有遥控器、自有接收器与屏蔽/低功率台架，不向第三方设备、车辆、门禁发射；测试前确认本地无线电发射法规与授权范围。

```conf
# rtl_433 离线/台架抓取配置示例（保存为 <LAB_CONF>，占位符替换后使用）
# 仅被动接收；不要加入任何 TX/重放模块。
frequency 433.92M
sample_rate 1024k
gain auto
output json
convert si
# 通过 -R <DECODER_ID> 只启用自有测试遥控对应的解码器；-A 可看脉冲时序。
# 原始 IQ 抓包使用 RTL-SDR/SoapySDR 自带工具保存，解码时用 rtl_433 -r <RF_CAPTURE_FILE> 离线读取。
```

## 3. 只读命令单元

`lsusb -d <VID>:<PID> -v 2>&1 | tee usb_descriptor_<VID>_<PID>.txt`
条件：仅需核对已知自有设备的设备/配置/接口描述符，不触发驱动绑定或数据写入。
作用：`-d` 按 `VID:PID` 过滤，`-v` 展开描述符，`tee` 留存核对文件。

`usbhid-dump -e descriptor -d <VID>:<PID>`
条件：设备为 HID 类且允许用户态读取报告描述符；仅在隔离测试机执行。
作用：`-e descriptor` 以只读控制传输取 HID 报告描述符，避免直接写系统输入设备。

`lsblk -o NAME,SIZE,TYPE,TRAN,MOUNTPOINTS` 与 `blkid <DEVICE_NODE>` 与 `findmnt <MOUNT_POINT>`
条件：已插入自有 U 盘/镜像设备，仅列属性；不要对未知介质执行挂载或 `fsck`。
作用：确认新增块设备、传输类型、文件系统与挂载点，核对是否自动挂载。

`rtl_433 -C si -F json -f 433.92M -T <CAPTURE_SECONDS> -R <DECODER_ID>`
条件：仅在屏蔽/自有台架被动接收，使用自有遥控器；<CAPTURE_SECONDS> 至少覆盖一次按键与重复帧。
作用：固定频率与单一解码器采集，JSON 输出便于离线（对比重放计数器/校验字段）而不必运行未知脚本。

`rtl_433 -C si -F json -r <RF_CAPTURE_FILE>`
条件：已有离线抓取文件 `<RF_CAPTURE_FILE>`，无需再开 SDR。
作用：离线重新解码已保存的 IQ/数据文件，避免现场再次发射或采集。

`Get-PnpDevice -PresentOnly | Where-Object { $_.Class -in 'USB','HIDClass','DiskDrive' } | Select-Object Status,Class,FriendlyName,InstanceId`
条件：Windows 测试机只读枚举；替换 `-PresentOnly` 可对比历史设备。
作用：列出当前 USB/HID/磁盘设备实例，记录演练前基线。

`pnputil /enum-drivers | Select-String -Pattern '<VID>|<PID>|USB|HID'`
条件：只需核对已安装驱动包线索；只读命令，不安装/删除驱动。
作用：`/enum-drivers` 枚举已发布驱动包，配合设备实例判断是否有异常驱动残留。

### usbmon 抓包与 usbrip 历史审计（R-KALI-253 补写）

usbmon 是 Linux 内核 USB 总线跟踪设施，通过 debugfs 的文本接口读取 URB 事件；usbrip 分析 Linux 系统日志或 `journalctl` 输出，构建 USB 事件历史并按可信设备基线查找未列入的事件。两者只观察本机 USB 活动，不阻断设备接入，也不替代终端白名单；日志和抓包包含本机设备与使用痕迹，需按敏感数据保护。

`sudo modprobe usbmon`
条件：确认内核 usbmon 模块未加载且需要抓取 USB 总线文本事件时使用；若 usbmon 已内置则可跳过，`ls /sys/kernel/debug/usb/usbmon` 应出现 `0u`/`<BUS>u` 等文件。
作用：加载内核 usbmon 模块并在 debugfs 下创建总线事件文件；需 debugfs 已挂载（必要时 `sudo mount -t debugfs none_debugs /sys/kernel/debug`），读取事件需要 root 权限。
`sudo cat /sys/kernel/debug/usb/usbmon/<BUS>u | head -n 40`
条件：需要查看指定 USB 总线（或用 `0u` 查看全部总线）的原始 URB 文本事件且只保留前 40 行时使用；`<BUS>` 可从 `/sys/kernel/debug/usb/devices` 的 `T: Bus=` 行或 `lsusb` 获取。
作用：`cat` 持续读取 `<BUS>u` 文本流，`head -n 40` 达到 40 行后关闭管道并结束；每行含 URB tag、微秒时间戳、事件类型（S/C/E）、地址（类型方向:总线:设备:端点）、状态/长度与十六进制数据；长时间抓包应改用重定向与 `timeout`，避免无限输出。
`sudo usbrip events history -q -t -f /var/log/syslog*`
条件：需要从 Linux 系统日志（或默认 `journalctl`）构建 USB 连接/断开历史表时使用；仅在已授权主机上读取日志，结果含设备序列号等敏感信息。
作用：`events history` 解析 USB 事件历史，`-q` 抑制横幅/提示/交互，`-t` 输出表格，`-f` 指定日志文件（支持多个文件或通配符展开）；不传 `-f` 时按工具逻辑优先使用 `journalctl` 或 `/var/log/syslog*`/`messages*`。`-c` 是列选择，不是 CSV 输出文件。
`sudo usbrip events genauth <AUTH_JSON> -a vid pid serial`
条件：需要把已核对的可信 USB 设备属性导出为基线文件时使用；`<AUTH_JSON>` 放在受控目录并限制访问；先确认历史日志未受污染。
作用：`events genauth` 生成可信设备列表，`-a vid pid serial` 指定比对属性（可按实际需求增减）；结果写入 `<AUTH_JSON>` 供 `events violations` 使用。
`sudo usbrip events violations <AUTH_JSON> -t -q`
条件：需要按可信设备基线筛选历史日志中未列入 `<AUTH_JSON>` 的 USB 事件时使用；只读日志，不阻断设备接入。
作用：`events violations` 读取基线并按属性比较历史事件，`-t` 输出表格、`-q` 抑制横幅/提示；未列入基线的正常测试设备也会被报出，需人工复核。
`usbrip ids search --vid <VID> --pid <PID>`
条件：需要按 VID/PID 查询 USB 设备厂商与产品描述补充识别时使用；可离线使用本地 usb.ids 数据库。
作用：`ids search` 查询本地 USB ID 数据库；数据库缺失或过期时执行 `usbrip ids download`（会联网下载）或在离线环境部署授权副本。

## 4. 预期输出与失败分支

- `lsusb -d` 显示设备描述符、`bInterfaceClass`（HID 为 3、Mass Storage 为 8）与端点；`usbhid-dump` 输出原始报告描述符字节，若内核已绑定 `usbhid` 可能返回 `LIBUSB_ERROR_ACCESS`，需要停止占用或在隔离机核对，不应强行卸载生产键盘/存储驱动。
- `blkid`/`lsblk` 无新增行说明设备未枚举或未绑定块设备驱动；出现 `TYPE=iso9660`/`vfat` 且带挂载点说明主机已自动挂载，应立刻按第 6 节卸载并检查自动播放策略。
- `rtl_433` 无输出可能是频点/调制/解码器不匹配、天线未接、抓取窗口太短或遥控电池不足；输出中的 `mic` 为 `CHECKSUM`/`CRC` 时说明校验通过，不代表帧一定来自合法/授权遥控器。`rtl_433` 不能靠输出证明“滚动码可重放”，需要核对计数器与接收端配对状态。
- 若检出 `HID` 报告包含键盘 Usage 且非本机已知键盘，仅列为异常线索；正常 KVM、扩展坞、带 HID 的 U 盘/加密狗、虚拟化管理卡都会出现类似枚举。
- `usbmon` 模块未加载或 debugfs 未挂载时 `/sys/kernel/debug/usb/usbmon` 不存在，先按第 3 节加载/挂载；`cat` 不会自动结束，长时间抓包会生成大量文本并可能含键盘输入等敏感数据，需用 `head`/`timeout` 限时并限权保存。usbmon 记录的是 HCD 看到的 URB，HCD 自身缺陷时与实际总线事务可能有差异；文本接口自 2.6.35 起标记为弃用但仍可用，新工具应核对二进制接口或 `tshark` 的 usbmon 支持。
- `usbrip` 只分析已有 Linux 日志或 `journalctl`，不抓包、不阻断 USB；日志缺失、轮转、传统 syslog 缺年份、非 root 无法读取或序列号重复都会造成漏报/误并；`genauth` 生成的基线若包含未核实设备，`violations` 会把其当作可信。候选行里的 `usbrip events history -q /var/log/syslog* -c OUT_CSV` 与 `events violations -j <AUTH_JSON>` 语法不适用于 2.2.2：日志用 `-f`，`-c` 是列选择，`violations` 的认证文件为位置参数且未见 `-j`；以 `usbrip -h`/子命令 `-h` 与本机版本为准。

## 5. 检测观测与核对清单

| 信号 | 日志/事件字段 | 误报边界 | ATT&CK ID |
| --- | --- | --- | --- |
| 新 USB 设备枚举/驱动绑定 | Linux `dmesg`/`journalctl -k` 的 `usb ... new ... device`、`input: ...`；Windows PnP/DeviceInstall 事件（事件 ID 随版本核对）；`lsusb -t` | 正常键盘/鼠标、扩展坞、KVM、存储盘、测试板均会出现；需结合设备白名单、接入时段与操作人 | T1200（硬件接入）；其余写卡时核对 |
| HID 报告描述符与键盘 Usage 异常 | `usbhid-dump -e descriptor` 原始字节、`/sys/kernel/debug/usb/usbmon/<BUS>u`、USB 设备 `idVendor/idProduct` | 自定义键盘、宏键盘、条码枪、KVM 均可声明键盘 Usage；同一 VID/PID 也可能被测试板复用 | 写卡时核对 |
| 大容量存储自动挂载/SCSI 枚举 | `blkid`、`findmnt`、`lsblk`、`/var/log/kern.log` 块设备行；Windows 存储/驱动事件与 `Microsoft-Windows-UserPnp` | 正常 U 盘、读卡器、光驱、虚拟磁盘与备份盘；需按设备来源与是否允许可移动存储判断 | 写卡时核对 |
| 遥控帧重复/异常节奏 | `rtl_433 -F json` 输出 `model`、`id`、`cmd`、`mic`（CHECKSUM/CRC）、`somfy_rts` 的地址与控制字段；SDR IQ 文件时间戳 | 邻近住宅/同频段车库门、气象站、无线门铃、轮胎传感器均会出现在 315/433 MHz；必须先在屏蔽/隔离台架确认信号源 | 写卡时核对 |
| 策略/审计缺口 | Windows `NoDriveTypeAutoRun`、组策略/USB 外设控制日志；Linux `udev` 规则与服务日志 | 策略未启用不代表攻击成功；正常维护插拔也会记录 | 写卡时核对 |
| usbrip 历史/违规审计 | `usbrip events history`/`violations` 输出的 Connected、Disconnected、VID、PID、Serial、Port 列；`auth.json` 基线；`journalctl`/syslog 的 USB 行 | 正常新设备或未纳入基线的测试介质会报违规；日志缺失、年份格式与序列号重复会漏报或误并，需结合授权设备台账 | 写卡时核对 |

核对清单：只使用自有键盘/U 盘/遥控器与隔离接收器；记录 `<VID>:<PID>`、序列号、HID 报告描述符十六进制、MSC 接口三元组、RF 频点/调制/解码器与保存文件的 SHA-256；核对 USB 外设控制、自动播放、文件系统自动挂载与终端白名单是否开启；遥控测试只解码不发射，若确需自测重放，仅对自有接收器并在屏蔽/低功率条件下进行，禁止针对第三方设备。

## 6. 设备移除与策略恢复

1. 停止抓包/枚举命令，记录本机 `lsusb`、`lsblk`、`Get-PnpDevice` 的输出与时间窗；保存的抓取文件覆盖敏感字段后留档或删除。
2. 安全弹出并物理移除自有 USB 设备；若曾自动挂载，先 `findmnt` 核对挂载点，再按主机的安全卸载流程处理，不对未知介质执行写操作。
3. 删除测试期间写入的 udev 规则/配置样例，执行 `udevadm control --reload-rules` 与 `udevadm trigger` 或重启测试机；Windows 恢复临时 `NoDriveTypeAutoRun`/策略组值并重新运行 `gpresult /h` 核对。
4. 卸载临时镜像（若测试机挂载过 `RawDiskImage`/VHD），删除临时盘符与测试目录；核对无残留后台进程、无新增未知 USB 设备、无新安装的测试驱动。
5. 将设备移除时间、操作人、授权范围、观测结果与恢复核对结果记入演练记录；证据状态保持 `文档核对`，除非另做有记录的台架实测。

## 7. 来源与许可

- 来源项目：greatscottgadgets/facedancer，<https://github.com/greatscottgadgets/facedancer>；固定提交 `98790aa1b70785b235bfb2a39344c128a7c24ba9`；取得时间 2026-12-24；许可 BSD-3-Clause（[facedancer/LICENSE](../上游原文/facedancer/LICENSE)）。
- 来源项目：merbanan/rtl_433，<https://github.com/merbanan/rtl_433>；固定标签 `25.12`，提交 `ea7d504877df751a202432d47dbb0c425ab0a93c`；取得时间 2026-12-24；许可 GPL-2.0-or-later（[rtl_433/COPYING](../上游原文/rtl_433/COPYING)）。
- 来源：Linux 内核文档 `usbmon`，<https://docs.kernel.org/usb/usbmon.html>；取得 2026-12-26；仅核对 debugfs 文本接口、总线选择、事件格式与权限说明，未复制正文；许可 GPL-2.0（内核文档）。
- 来源项目：snovvcrash/usbrip，<https://github.com/snovvcrash/usbrip>，固定提交 `5093c84b2c6c0e7c6ce7f2235b6a32d5cb094ed3`；README 标注版本 2.2.2；取得 2026-12-26；许可 GPL-3.0（仅核对 `events`/`ids` 用法与限制，未复制代码）。
- 上游原文说明与校验：[上游原文/README.md](../上游原文/README.md)、[上游原文/SHA256SUMS.txt](../上游原文/SHA256SUMS.txt)。第三方材料独立归档，不并入自写 MIT 内容；本卡自写部分采用 MIT 许可（见 [本项目自写片段](../../../参考资料/来源说明/本项目自写片段.md)）。
- 适用条件：仅限自有设备、书面授权的隔离终端与自有 RF 台架；不提供真实投递、发射或绕过步骤，不含真实设备序列号、凭据或第三人目标；315/433 MHz 发射须遵守当地无线电法规并在测试前另行确认。证据状态：**文档核对**（仅对照固定提交源码、工具帮助与既有命令卡核对，未在本机插入真实 BadUSB/RF 硬件）。
