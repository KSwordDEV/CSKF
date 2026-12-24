# 调试接口与 Flash 保护基线（B-DEEP-054）

适用系统与版本：嵌入式 MCU/SoC（STM32 类 RDP/选项字、ESP32 类 eFuse、通用 25xx SPI NOR Flash）；工具 OpenOCD 0.12.x、`esptool`/`espefuse` 5.4.x、`flashrom` 1.x/2.x、`st-info`、断电目测与万用表连通性检查；合规登记 `jq`/Python 3.11+ ｜ 权限与前提：仅对自有或书面授权板卡/设备做只读检查；断电目测与电平测量在目标板完全断电下进行，JTAG/SWD 连接须核对 VTref/目标电平（1.8V/3.3V）与共地，UART 被动监听只接 GND 与目标 TX→探针 RX；**严禁执行熔丝烧写、选项字节修改、mass erase、flashrom `-w`/`-E`/`--wp-enable`、esptool `write-flash`/`burn-efuse`** ｜ 完整命令：见下文 OpenOCD/esptool/flashrom 只读语句与合规基线核对脚本 ｜ 预期输出或字段样例：`JTAG tap: ... tap/device found: 0x<IDCODE>`、`STM32 RDP Level 0/1/2`、`espefuse` 的 `SECURE_BOOT`/`DIS_USB_JTAG`/`DIS_PAD_JTAG`/`JTAG_DISABLE`/`DIS_DOWNLOAD_*`/`FLASH_CRYPT_CNT` 类字段、`flashrom --wp-status` 的 `Protection range`/`Protection mode`、SR1/SR2 的 `WEL`/`BP*`/`TB`/`SEC`/`CMP`/`SRP0`/`SRP1` 位与 SPI `WP#`/`HOLD#` 板级电平、BootROM 锁定位登记 ｜ 失败或空结果判据：`Error: open failed` 是探针/USB 权限问题，不是芯片已锁；`TAP ... does not have valid IDCODE (idcode=0x0)` 需结合保护状态区分硬件断连与调试禁用；`WEL=0` 不代表永久写保护（任何主控发 `WREN` 可置 1）；`SRP0=0` 时仅软件保护可被改写；字段存在与否随芯片型号变化，未登记项标「待核实」而非「已保护」 ｜ 对应事件与日志字段：调试熔丝/eFuse 摘要、MCU 选项字与 RDP 级别、SPI 状态寄存器与保护范围、板级 WP#/HOLD# 与 BootROM 锁定位、主机侧探针接入审计；`<LOG_PATH>`、`<EFUSE_JSON>`、`<OUT>`、`<EVENT_ID>`、`<ASSET_BASELINE_JSON>`（厂商事件号写卡时核对） ｜ 来源与许可：OpenOCD v0.12.0（GPL-2.0-or-later）、esptool v5.4.0（MIT）、flashrom（GPL-2.0-or-later）、芯片参考手册与库内调试/Flash 保护卡（2026-12-24 取得）＋项目补写 MIT ｜ 证据状态：文档核对

对应 BLUE-HANDOFF 条目 `B-DEEP-054`，落地 `B-HW-03/04`、链 `B-HW-08`；详细命令与失败分支见 [调试接口与熔丝状态](../../../固件检查卡/调试接口.md)、[Flash 写入保护与备份](../../../固件检查卡/Flash保护.md)、[JTAG-SWD 机制与配置](../调试与电路/JTAG-SWD机制与配置.md) 与 [板级总线与电平判读](../命令卡/固件命令卡/板级总线与电平判读.md)。本卡只给蓝队基线字段、只读核对口径与合规告警方向，不含任何解锁或烧写步骤。

## 适用系统与版本

- 调试接口暴露评估：JTAG（IEEE 1149.1 TAP）、SWD（ARM ADI v5/v6 DP/AP）、UART 控制台；板级关注测试点/排针是否外露、是否可通过跳线或电阻选通、启动日志是否输出交互式 shell 提示符。
- 芯片保护位：STM32 类 RDP（常见语义 `0xAA` Level 0 未保护、`0xCC` Level 2 不可逆全保护、其余有效值 Level 1 读保护，**地址与编码按具体芯片参考手册核对**）；ESP32 类 eFuse 字段命名随系列差异大（`JTAG_DISABLE` vs `DIS_USB_JTAG`/`DIS_PAD_JTAG`、`SECURE_BOOT`、`FLASH_CRYPT_CNT`、`DIS_DOWNLOAD_*`、`UART_PRINT_CONTROL` 等）；BootROM 锁定位与secure debug 认证以 SoC 厂商文档为准。
- SPI NOR 写保护：状态寄存器 `WIP`/`WEL` 与块保护位 `BP0/BP1/BP2` 配合 `TB`/`SEC`/`CMP`，`SRP0`/`SRP1` 决定保护位修改权限；`SRP0=1` 且硬件 `WP#` 脚拉低时为硬件保护，`SRP0=0` 为软件保护；`HOLD#` 用于暂停总线操作，不能与 `WP#` 混淆。真写保护需「保护范围覆盖 Bootloader/分区表等关键分区 + SRP 置位 + WP# 硬件有效」共同成立。
- 占位符：`<ADAPTER_CFG>`、`<TARGET_CFG>`、`<OPENOCD_SCRIPTS_DIR>`、`<OPTION_ADDR>`、`<CHIP>`、`<SERIAL_PORT>`、`<PROGRAMMER>`、`<EFUSE_JSON>`、`<LOG_PATH>`、`<OUT>`、`<ASSET_BASELINE_JSON>`、`<EVENT_ID>`；示例值为合成占位，不写真实芯片 UID、密钥或保护密钥内容。

## 权限与前提

- 只读边界：OpenOCD 只用 `init; targets; shutdown` 与手册确认地址的 `mdw <OPTION_ADDR>`；esptool 只用 `get-security-info`/`flash-id`/`read-flash-status`，espefuse 只用 `summary`；flashrom 只用 `--wp-status`/`--wp-list`；UART 被动监听须 `dtr=False`/`rts=False` 避免触发自动复位或进入下载模式。
- 审验自定义 `target/*.cfg` 不含自动复位/写寄存器片段；优先使用上游标准配置脚本。
- 合规登记按资产型号建立 `<ASSET_BASELINE_JSON>`，记录期望 RDP/eFuse/保护范围/接入点封禁状态；未确认字段标「待核实」，禁止用「工具无输出」推断「已保护」。

## 完整命令

```bash
# 0) 离线核对工具版本与适配器支持（不接硬件）
openocd --version 2>&1 | head -n 3
openocd -c "adapter list" 2>&1 | head -n 50
flashrom --version 2>&1 | head -n 3

# 1) 授权板卡 JTAG/SWD 只读 TAP 识别（不 halt、不读 Flash 内容、不写寄存器）
openocd -s <OPENOCD_SCRIPTS_DIR> -f <ADAPTER_CFG> -f <TARGET_CFG> \
  -c "adapter speed 1000" -c "init; targets; shutdown" -l <LOG_PATH>.openocd.log 2>&1 | tee <LOG_PATH>.openocd.stdout

# 2) 芯片参考手册确认地址后的只读选项字/保护寄存器读取（不可盲读未知地址）
# openocd -f <ADAPTER_CFG> -f <TARGET_CFG> -c "init; mdw <OPTION_ADDR>; shutdown" 2>&1 | tee -a <LOG_PATH>.openocd.stdout
```

参数就地说明：`-s` 指定脚本搜索目录，`-f` 加载接口与目标脚本，`-c "init; targets; shutdown"` 只初始化并读取 TAP 链后退出；`mdw <OPTION_ADDR>` 按 32 位只读内存映射选项字，地址必须来自芯片参考手册，未确认时保持注释。

```bash
# 3) ESP32 类 eFuse 与安全信息只读摘要（禁止 burn-efuse / write-protect-efuse）
esptool -c <CHIP> -p <SERIAL_PORT> get-security-info
espefuse -c <CHIP> -p <SERIAL_PORT> summary --format json --file <EFUSE_JSON>

# 4) 外置 SPI NOR 写保护只读查询（禁止 --wp-range / --wp-enable / -w / -E）
flashrom -p <PROGRAMMER> --wp-status 2>&1 | tee <LOG_PATH>.wp-status.txt
flashrom -p <PROGRAMMER> --wp-list 2>&1 | tee <LOG_PATH>.wp-list.txt
esptool -c <CHIP> -p <SERIAL_PORT> read-flash-status --bytes 2
```

参数就地说明：全局选项 `-c`/`-p` 放在 esptool/espefuse 子命令之前；`summary --format json --file` 输出 eFuse 摘要 JSON，字段名保留芯片原样，不写死单一型号映射；`flashrom --wp-status`/`--wp-list` 只读查询保护范围与支持的保护模式；`read-flash-status --bytes 2` 读 SR1/SR2，状态位含义按具体芯片手册核对。

```bash
# 5) 合规基线核对：只读汇总登记字段与保护状态（合成输入，不写回设备）
python3 - <EFUSE_JSON> <LOG_PATH>.wp-status.txt <ASSET_BASELINE_JSON> <OUT> <<'PY'
import json, re, sys

efuse_path, wp_path, baseline_path, out_path = sys.argv[1:5]
efuse = json.load(open(efuse_path, encoding='utf-8'))
baseline = json.load(open(baseline_path, encoding='utf-8'))
wp_text = open(wp_path, encoding='utf-8', errors='replace').read()

def flatten(node, prefix=''):
    if isinstance(node, dict):
        for k, v in node.items():
            yield from flatten(v, f'{prefix}.{k}' if prefix else str(k))
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from flatten(v, f'{prefix}[{i}]')
    else:
        yield prefix, node

efuse_fields = {k: v for k, v in flatten(efuse)}
findings = []
for key, expected in baseline.get('expected_efuse', {}).items():
    actual = efuse_fields.get(key, '<MISSING>')
    if actual != expected:
        findings.append({'field': key, 'expected': expected, 'actual': actual, 'rule': 'efuse_baseline_mismatch'})

if re.search(r'Protection mode:\s*disabled', wp_text, re.I):
    findings.append({'field': 'spi_wp_status', 'actual': 'disabled', 'rule': 'spi_write_protection_disabled'})
if not baseline.get('sw_point_restricted', False):
    findings.append({'field': 'debug_header', 'rule': 'physical_access_review_required'})
if not baseline.get('bootrom_lock_registered', False):
    findings.append({'field': 'bootrom_lock', 'rule': 'bootrom_lock_unregistered'})

summary = {'efuse_field_count': len(efuse_fields), 'findings': findings}
with open(out_path, 'w', encoding='utf-8') as out:
    json.dump(summary, out, ensure_ascii=False, indent=2)
print(json.dumps(summary, ensure_ascii=False))
PY
```

参数就地说明：`flatten()` 把 eFuse JSON 展开为键路径以适配不同芯片的嵌套结构；`expected_efuse` 来自资产基线，缺字段记 `<MISSING>` 而不是当作通过；`Protection mode: disabled` 按 flashrom 文案匹配（不同版本文案写卡时核对）；物理测试点封禁与 BootROM 锁定位属于台账/目测登记项，脚本只输出复核提示，不自动判定合规。

## 预期输出或字段样例

OpenOCD 合成样例：

```text
Info : JTAG tap: <TARGET> tap/device found: 0x<IDCODE> (mfg: 0x<MFG>, part: 0x<PART>, ver: 0x<VER>)
```

eFuse 与 Flash 状态合成样例（字段名随芯片系列变化，值为占位）：

```json
{"SECURE_BOOT": "<ENABLED>", "DIS_USB_JTAG": "<ENABLED>", "DIS_PAD_JTAG": "<ENABLED>", "DIS_DOWNLOAD_*": "<ENABLED>", "FLASH_CRYPT_CNT": "<VALUE>"}
```

```text
Protection range: start=0x00000000 length=0x00000000 (none)
Protection mode: disabled
```

基线台账合成样例：

```json
{"asset_id": "<ASSET_ID>", "model": "<MODEL>", "debug_header_restricted": true, "sw_point_restricted": true, "rdp_level": "<LEVEL>", "expected_efuse": {"SECURE_BOOT": "<ENABLED>"}, "spi_protection_range": "<BOOTLOADER_AND_PART_TABLE>", "wp_pin_hardware_low": true, "hold_pin_state": "<DOCUMENTED>", "bootrom_lock_registered": true, "evidence": "<LOG_PATH>"}
```

## 失败或空结果判据

- `Error: open failed`：探针打不开、USB 权限/驱动占用或目标未供电，属采集失败，不能判「调试口已禁用」。
- `TAP ... does not have valid IDCODE (idcode=0x0)`：可能是硬件断连、调试口禁用或保护生效；须结合板级连通性、eFuse/RDP 与制造商文档判断，不单凭 IDCODE 推断。
- `WEL=0` 不是永久写保护：任何 SPI 主控发 `WREN` 都会置 1；只有 `BP*`/`TB`/`SEC`/`CMP` 覆盖范围与 `SRP0=1` + `WP#` 硬件拉低共同成立才是硬件写保护。
- `Protection mode: disabled` 或 `Protection range` 为 0：未启用写保护，需核对是否由主控侧其他机制保护及资产基线要求；不得据 `flashrom` 不支持 `--wp-*` 判定「已保护」。
- `SRP0=0` 时状态寄存器为软件保护，可被主控改写；`SRP1=1` 在部分芯片为一次性 OTP 锁定，不可逆，核对前须确认是否授权测试件。
- eFuse 字段名随芯片系列差异大：脚本中 `<MISSING>` 表示基线字段在本型号不适用或未导出，需按具体芯片手册建立映射后再判偏差；`UNTESTED`/未登记项记「待核实」。
- 串口被动监听出现 `=>`（U-Boot 命令行）、`login:`、`#`/`$` 提示符或 bootargs 含 `console=ttyS0`、`init=/bin/sh`：交互控制台暴露线索，须按产品基线核对是否允许；采集时未接 TX 不会向设备发送命令。

## 对应事件与日志字段

| 基线域 | 字段 | 来源与前提 |
| --- | --- | --- |
| 物理暴露评估 | `debug_header_restricted`、`sw_point_restricted`、`jtag_swd_accessible`、`uart_console_enabled`、`uart_tx_only_observed`、`voltage_vtref_match`、`board_power_state` | 断电目测、万用表连通性与资产台账；测量必须断电，UART 被动监听只接 GND 与目标 TX |
| 芯片调试保护 | `tap_idcode`、`rdp_level`、`option_word_hex`、`option_addr`、`secure_debug_enabled`、`efuse_fields`（按芯片原名保留）、`bootrom_lock_registered` | OpenOCD 只读 TAP 识别、手册确认地址的 `mdw`、esptool/espefuse 摘要；字段编码按芯片参考手册核对 |
| SPI Flash 保护 | `flash_model`、`wp_status_mode`、`protection_range_start`/`length`、`sr1_hex`/`sr2_hex`、`bp_bits`、`tb`/`sec`/`cmp`、`srp0`/`srp1`、`wp_pin_hardware_low`、`hold_pin_state` | `flashrom --wp-status`/`--wp-list`、`read-flash-status` 与板级电平检查；`HOLD#` 与 `WP#` 分开登记 |
| 主机侧审计 | `lsusb` 设备标识、Sysmon `1`（`Image`/`CommandLine`/`Hashes`）、Linux auditd `EXECVE`/`SYSCALL`、`<LOG_PATH>` 与 `<EFUSE_JSON>` 哈希、`<EVENT_ID>`（写卡时核对） | 记录探针接入与工具执行，用于分析侧取证；不保存芯片唯一 UID 或密钥材料 |

## 规则方向与误报对照

- 规则方向：
  1. 暴露面偏离：生产资产的 JTAG/SWD 排针或 UART 控制台未受限，或 `rdp_level=0`、eFuse 调试禁用位未生效，且无授权开发/返修登记。
  2. 保护位缺口：关闭 `SECURE_BOOT`/调试禁用 eFuse、RDP 从 Level 2 降为 Level 1/0、SPI `Protection mode: disabled` 或保护范围未覆盖 Bootloader/分区表。
  3. 硬件保护失效：`SRP0=0`、`WP#` 上拉而非硬件拉低、或 `BP*` 保护范围与批准基线不一致。
  4. 变更留痕：熔丝/选项字/SPI 保护状态相对 `<ASSET_BASELINE_JSON>` 变化但无返修/维护工单，升级为复核。
- 误报与调优：
  - 开发板、工程样机与授权返修设备常保留调试口与 `rdp_level=0`，须按资产类型与生命周期分层设基线，不把开发板按量产标准告警。
  - `Error: open failed`、探针驱动缺失与自定义 cfg 自动复位属于采集/环境问题，先排除工具链再判保护状态。
  - 不同芯片系列 eFuse 字段与 RDP 编码不同，跨型号套用会产生大量误报；基线按精确型号维护。
  - 本卡**未连接真实探针、板卡或 SPI 编程器、未执行熔丝/选项字读取**；上线前需在授权测试板上做只读回归并核对 ATT&CK technique ID（写卡时核对）。

## 来源与许可

- 来源：库内 [调试接口与熔丝状态](../../../固件检查卡/调试接口.md)（文档核对，OpenOCD 0.12.0、esptool/espefuse 5.4.0 帮助核对）与 [Flash 写入保护与备份](../../../固件检查卡/Flash保护.md)（文档核对，flashrom 1.8.0、JEDEC 25xx 状态寄存器口径）；机制见 [JTAG-SWD 机制与配置](../调试与电路/JTAG-SWD机制与配置.md) 与 [板级总线与电平判读](../命令卡/固件命令卡/板级总线与电平判读.md)；上游原件与许可见 [调试与电路/上游原文/README.md](../调试与电路/上游原文/README.md) 与 [芯片级攻击/上游原文/README.md](../芯片级攻击/上游原文/README.md)。取得时间：2026-12-24。
- 许可：OpenOCD GPL-2.0-or-later、esptool MIT、flashrom GPL-2.0-or-later，上游独立归档，不并入自写内容；本卡项目补写部分采用 MIT 许可。
- 适用条件：仅用于自有或书面授权板卡的只读暴露评估、保护位核对与合规登记；不提供解锁、烧断熔丝、mass erase 或写入 Flash 的操作方法；具体寄存器地址与位定义以芯片参考手册为准。

## 证据状态

证据状态：文档核对。字段与只读命令口径对照库内既有检查卡与上游工具帮助核对；未连接真实探针、板卡或 SPI 编程器，未读取真实熔丝/选项字/状态寄存器。
