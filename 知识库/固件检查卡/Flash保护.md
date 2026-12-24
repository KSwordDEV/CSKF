# Flash 写入保护与备份

适用系统与版本：外置 SPI NOR Flash（25xx 系列，编程器如 CH341A、FTDI、Bus Pirate 或板载 SPI 控制器 `linux_spi`）与 MCU/ESP32 片上或外接 SPI Flash 只读备份场景；Linux x86-64（flashrom 1.x/2.x，参考既有卡实测口径 `v1.8.0`）或跨平台 Python esptool `v5.4.0`（本机已核对 `esptool --help` 及 `read-flash`/`read-flash-status`/`read-flash-sfdp`/`flash-id` 子命令帮助）与 OpenOCD `0.12.0`（`mdw`/`dump_image` 只读转储）；Windows 需 CH341A 驱动或 WSL2 USB 透传（本卡以 Linux 命令为主，Windows 上 esptool 命令同样适用） ｜ 权限与前提：仅对自有或书面授权设备/拆下的 Flash 芯片操作；外置 SPI 编程器在片（in-circuit）读取前确认目标主板断电、电压匹配（1.8V/3.3V，严禁 5V 直灌 1.8V/3.3V Flash）、必要时用稳压电源供电并断开主控复位或保持主控处于复位（避免主控并发驱动 SPI 总线导致读数损坏）；esptool 串口读取只使用 `flash-id`/`read-flash-status`/`read-flash-sfdp`/`read-flash`/`verify-flash` 只读或校验子命令，**绝不执行 `write-flash`、`erase-flash`、`erase-region`、`write-flash-status` 或 `flashrom -w`/`-E`/`--wp-enable`**；输出目录须为本次专用隔离目录 ｜ 完整命令：`flashrom --version`、`flashrom -L`（支持芯片与编程器列表）、`flashrom -p <PROGRAMMER> [--wp-status]`、`--wp-list`（只读查看写保护范围与保护模式）、两次独立完整读取 `flashrom -p <PROGRAMMER> -r <BACKUP_1>` 与 `-r <BACKUP_2>`、`cmp` 与 `sha256sum` 比对、`stat -c %s` 核对字节容量、`flashrom -p <PROGRAMMER> -v <BACKUP_1>`（只读比对校验）；esptool 只读读取与状态寄存器查询：`esptool -c <CHIP> -p <SERIAL_PORT> flash-id`、`esptool ... read-flash-status --bytes 2`、`esptool ... read-flash-sfdp 0 16`、`esptool ... read-flash <ADDR_DEC> <SIZE_DEC> <BACKUP_BIN>`、`esptool ... verify-flash <ADDR_DEC> <BIN_FILE>`（回读与文件校验）；Python 全 0xFF/0x00 检测（识别假读取/空芯片/未上电）与熵值/非 0xFF 字节占比统计 ｜ 预期输出或字段样例：`flashrom` 芯片识别行 `Found ... flash chip "<CHIP_MODEL>" (<KB> kB, SPI) on <PROGRAMMER>`、`Reading flash... done.`、`Verifying flash... VERIFIED.`；`--wp-status` 输出 `Protection range: start=0x00000000 length=0x00000000 (none)` 与 `Protection mode: disabled`（受保护时 `Protection mode: hardware` 或写保护范围非零，具体文案随 flashrom 版本与芯片而定）；状态寄存器 SR1/SR2 十六进制字节（`read-flash-status` 输出 `0x00 0x02` 之类两位或三位状态值；状态位 WIP=`bit0` Busy、`WEL=bit1` Write Enable Latch（0 表示当前禁止写使能）、`BP0/BP1/BP2` 与 `TB`/`SEC`/`CMP` 保护位、`SRP0` 状态寄存器保护位，具体位位置随芯片手册核对）；esptool `flash-id` 输出 `Manufacturer: <ID>`、`Device: <ID>`、`Detected flash size: <SIZE>`；两次备份 `sha256sum` 两行哈希完全相同、文件字节数等于芯片容量 ｜ 失败或空结果判据：全片几乎全 `0xFF` 是最典型「假读取」（MISO 悬空/上拉、芯片未供电、电压不对、夹具接触不良或 8pin 线序颠倒），全片 `0x00` 同理（MISO 短路到 GND）；两次读取哈希不一致（接触抖动、主控未断电在跑 SPI、VCC 不稳、读取频率过高）；备份文件大小不等于芯片容量（截断文件、编程器容量识别错误）；`--wp-status` 报 `not supported`（部分芯片的写保护寄存器布局 flashrom 不支持查询）；esptool `read-flash` 在 Flash 加密启用时读出的是密文（哈希比对仍证明物理位一致性，但不能当明文联换件；离线解密不可行时不为备份而关闭加密）；启用 RDP/读保护后 OpenOCD `dump_image` 读 Flash 区返回全 0 或报错（保护生效，不要执行解锁擦除） ｜ 对应事件与日志字段：编程器读取过程控制台日志 `<LOG_PATH>`（字段 `timestamp`、`programmer`（如 `ch341a_spi`）、`chip`/`chip_model`、`flash_size_bytes`、`read_attempt`（1/2）、`output_file`、`sha256`、`size_match`（bool）、`wp_mode`/`wp_range_start`/`wp_range_len`、`status_reg_hex`（如 `sr1`/`sr2`）、`exit_code`、无标准数字 `<EVENT_ID>`）；设备固件自身更新日志/安全启动日志字段（若设备侧可观测写保护拦截）：`flash_write_protect`/`write_protected`/`flash_unlock`/`status_register`/`error`（写入失败或擦除失败错误码 `<ERR_CODE>`，具体字段名按固件日志核对）；主机侧 USB 串口编程器插拔事件（Linux `journalctl -k` USB 文本日志）、分析主机进程审计（Sysmon `EventID=1`：`Image` 为 `flashrom.exe`/`esptool.exe`/`openocd.exe`，`CommandLine` 含 `-r`/`read-flash` 等参数与文件路径、`Hashes`、`User`；Windows Security `EventID=4688`：`NewProcessName`、`CommandLine`；Linux `auditd` `EXECVE` 消息类型号 `1309` 字段 `comm`/`exe`/`a0`–`aN`/`uid`/`key`）；备份证据清单文件字段：`manifest_id`、设备资产编号 `<ASSET_ID>`、芯片型号与丝印批次、备份人、UTC 时间戳、原始只读命令原文、两次备份 SHA-256、偏移与长度、只读与防写措施说明、文件保存位置与保留权限 ｜ 来源与许可：flashrom 官方文档与 `flashrom(8)` 手册（`-p`/`-r`/`-w`/`-v`/`-E`、`-L`、`--wp-status`/`--wp-list` 写保护查询参数及输出结构；参考本库既有 flashrom v1.8.0 实测卡输出）、JEDEC JESD216 SFDP（Serial Flash Discoverable Parameters）公开规范摘要（SFDP 签名 `"SFDP"` = 字节 `53 46 44 50`）与 25xx SPI NOR 通用状态寄存器位定义概念（SR1 中 WIP/WEL/BP 位、SRP 保护位，具体位序号随芯片厂商如 Winbond W25Q、Macronix MX25L、Micron N25Q 系列数据手册核对）、Espressif esptool 官方文档与本机 `esptool v5.4.0` 实际核对帮助（`flash-id`、`read-flash ADDRESS SIZE OUTPUT` 三个位置参数、`read-flash-status --bytes [1|2|3]`、`read-flash-sfdp ADDRESS BYTES`、`verify-flash` 存在性）、OpenOCD 0.12.0 用户手册 `dump_image`/`mdw` 只读命令说明（2026-12-24 取得与核对）；本卡补写 MIT，flashrom GPL-2.0、esptool GPL-2.0、OpenOCD GPL-2.0 ｜ 证据状态：文档核对

本卡用于两类任务：一是**确认 SPI Flash 的写入保护是否有效**（状态寄存器保护位、保护范围、硬件保护脚 WP# 配置与 flashrom 状态输出），二是**在不改变芯片内容的前提下完成可信的完整备份并验证备份可靠性**（两次独立读取、哈希与字节容量核对、全 `0xFF`/`0x00` 假备份识别、`-v` 只读回读校验）。与侧重命令链介绍的 [Flash提取](../二进制/固件与硬件安全/命令卡/固件命令卡/Flash提取.md) 互补，本卡更强调保护状态字段与备份验收判据。涉及 RDP/选项字背景见 [调试接口](调试接口.md)。

## 适用系统与版本

- flashrom（1.x 至 2.x，参考既有实测 `v1.8.0`）：`-p` 指定 programmer（如 `ch341a_spi`、`ft2232_spi:type=...`、`linux_spi:dev=/dev/spidev0.0` 或 `dummy:emulate=<CHIP>` 离线演练），`-r <FILE>` 只读保存芯片内容，`-v <FILE>` 读取芯片并与 `<FILE>` 做内容比对（不写芯片），`--wp-status`/`--wp-list` 只读查询写保护状态与支持的保护范围，`--wp-range=<...>`/`--wp-enable` 为修改命令（本卡不使用）。不同 flashrom 版本对新款 25xx 芯片的 `--wp-*` 支持程度不同，不支持时工具会明确提示。
- SPI NOR 保护机制原理（跨厂商通用概念 + 芯片差异点）：
  - 状态寄存器（Status Register，常见 1–3 字节，命令 `RDSR1 0x05`/`RDSR2 0x35`/`RDSR3 0x15`）：`WIP`（Write In Progress，忙标志，读保护或写入擦除期间置 1，只在瞬时动作中出现）、`WEL`（Write Enable Latch，写使能锁存位，`0` 表示编程器本次会话未使能写入/上电默认态为 0；注意 `WEL=0` **不代表**芯片有永久写保护，因为任何 SPI 主控发 `WREN` 命令都能把 `WEL` 置 1！真正决定「能写哪些区域」的是下面的保护位）。
  - 块保护位（`BP0/BP1/BP2` 等）配合 `TB`（Top/Bottom 保护方向）与 `SEC`（小扇区保护）决定**哪段地址区间禁止擦写**；`CMP`（Complement，保护范围取反位）在部分芯片存在；`SRP0`/`SRP1`（Status Register Protect）决定保护位的修改权限：`SRP0=0` 为软件保护（有 `WREN` 就能改状态寄存器解保护）、`SRP0=1` 且硬件 WP# 脚拉低时为**硬件保护**（WP# 被外部拉低期间禁止改写 SR，保护位不可绕）、`SRP0=1` 且 WP# 脚拉高时为硬件未保护（主控仍可改 SR）；`SRP1=1` 在部分芯片为一次性编程 OTP（One-Time Programmable）锁定状态寄存器，不可逆。
  - 因此「WP# 脚硬件上拉（板载上拉电阻） + SRP 置位 + BP 保护范围覆盖关键分区（如 Bootloader/分区表）」才是真写保护；只看 `WEL=0` 不能证明写保护已启用。
- esptool `v5.4.0`（本机核对 `--help`）：
  - `esptool [OPTIONS] COMMAND`：`-c`/`--chip`、`-p`/`--port` 等全局选项放子命令前。
  - `read-flash` 三个必选位置参数：`ADDRESS SIZE OUTPUT`（参数类型 `INTEGER` 与 `PATH`；用十进制最稳妥，如 `0` 与 `16777216` 代表从 0 地址读 16 MiB；下标地址按分区表偏移也可选十六进制若本版本支持，脚本统一用十进制整数）。
  - `read-flash-status` 参数 `--bytes [1|2|3]`（默认读取字节数以本机执行帮助/手册核对，本卡显式传 `--bytes 2` 读取前两字节 SR1/SR2，再视芯片数据手册决定是否加第三字节）。
  - `read-flash-sfdp ADDRESS BYTES`：读取 SFDP 参数空间（JEDEC JESD216），地址 `0` 长度 `16` 字节可用于读取 SFDP 签名头确认物理 SPI 读通路正常（注意：部分 SoC 封装内嵌 flash 或 ROM 加载器不暴露裸 SFDP 读取路径时 `read-flash-sfdp` 可能不支持，失败以 `flash-id`/`read-flash` 交叉判断）。
  - `verify-flash ADDRESS FILENAME`：将指定 flash 区域内容与给定二进制文件逐字节比较（只读校验，不擦写）。

## 权限与前提

- 所有 `<...>` 执行前整体替换；Bash 下未替换的 `<`/`>` 会触发重定向。
- 占位符：`<PROGRAMMER>`（如 `ch341a_spi`、`dummy:emulate=<CHIP_MODEL>`）、`<CHIP_MODEL>`（25xx 具体型号）、`<BACKUP_1>`、`<BACKUP_2>`（两份独立读取输出文件）、`<IMAGE_FILE>`（参考比对镜像文件，仅用于 `-v`/`verify-flash`，不用来刷写）、`<SPI_DEV>`（如 `/dev/spidev0.0`）、`<LOG_PATH>`（只读日志文件）、`<AUDIT_KEY>`、`<EVENT_ID>`、`<ASSET_ID>`（资产编号）、`<MANIFEST_JSON>`（证据清单 JSON）。
- 芯片容量期望字节数 `<EXPECTED_SIZE_BYTES>`（如 16 MiB = `16777216`）：执行 `flashrom` 前先记录从芯片丝印或 `flashrom -L`/规格书查得的容量；`flashrom` 输出 `(16384 kB, SPI)` 中的 kB 是 1024 字节（KiB），`16384 * 1024 = 16777216` 字节，换算时不能用 1000 乘。
- 电气安全前提：
  - 拆片（off-board，热风枪/烙铁拆下 Flash 放烧录座）：读数最干净可靠，适用于高价值取证与精确哈希备份。
  - 在片夹具（in-circuit，SOIC8 测试夹）：目标板必须断电、断电池；若主板 3.3V 轨挂了大电容或其它 IC，CH341A 的 3.3V 供电电流可能拉不动整板导致电压跌落（读取忽高忽低），表现为两次读取哈希不一致或全 `0xFF`；此时应给目标板提供稳定额定电压并在确认安全前提下保持 MCU 处于复位（RESET 拉低，需查电路手册）或改用拆片方式，不要靠提高夹具力度蛮试。

## 完整命令

1. 工具版本、编程器/芯片支持与写保护状态只读查询：

```bash
# 版本与芯片表核对（只读）
flashrom --version
flashrom -L 2>&1 | head -n 40

# 查询芯片与 programmer 初始化、只读写保护状态（<PROGRAMMER> 可为 dummy:emulate=<CHIP_MODEL> 离线演练或 ch341a_spi 真实硬件）
flashrom -p <PROGRAMMER> --wp-status 2>&1 | tee <LOG_PATH>.wp-status.txt

# 列出该芯片支持的可选写保护范围（只读列表）
flashrom -p <PROGRAMMER> --wp-list 2>&1 | tee <LOG_PATH>.wp-list.txt
```

2. 两次独立完整读取与容量/一致性验收（核心备份命令，纯 `-r` 只读）：

```bash
# 第一次完整读取（不在芯片上执行 -E 擦除或 -w 写入）
flashrom -p <PROGRAMMER> -r <BACKUP_1> 2>&1 | tee <LOG_PATH>.read1.txt

# 完全断开/重新夹紧或重启 flashrom 进程后做第二次独立完整读取（避免同一次缓存误判）
flashrom -p <PROGRAMMER> -r <BACKUP_2> 2>&1 | tee <LOG_PATH>.read2.txt

# 字节数、逐字节 cmp 与 SHA-256 对比
stat -c '%n %s bytes' <BACKUP_1> <BACKUP_2>
cmp <BACKUP_1> <BACKUP_2> && echo "cmp_identical=yes" || echo "cmp_identical=no"
sha256sum <BACKUP_1> <BACKUP_2> | tee <LOG_PATH>.sha256.txt

# 只读回读校验：用 flashrom -v 确认芯片当前内容与第一份备份完全一致（-v 只读验证，不写片）
flashrom -p <PROGRAMMER> -v <BACKUP_1> 2>&1 | tee <LOG_PATH>.verify.txt
```

3. 假备份识别、全片填充比例与保护位检查（Python 离线只读分析备份文件）：

```bash
python3 - <BACKUP_1> <BACKUP_2> <EXPECTED_SIZE_BYTES> <<'PY'
import collections, hashlib, sys

p1, p2, exp_size = sys.argv[1], sys.argv[2], int(sys.argv[3])

def info(path):
    with open(path, 'rb') as f:
        data = f.read()
    total = len(data)
    n_ff = data.count(0xFF)
    n_00 = data.count(0x00)
    other = total - n_ff - n_00
    h = hashlib.sha256(data).hexdigest()
    # 分块统计全 0xFF 连续扇区（4KB 块），区分固件未使用空间与「整片都是 0xFF」
    blk = 4096
    ff_blocks = sum(1 for i in range(0, total - total % blk + 1, blk) if data[i:i+blk] == b'\xff' * blk)
    total_blocks = total // blk
    return total, h, n_ff / max(total, 1), n_00 / max(total, 1), other, ff_blocks, total_blocks

s1, h1, rff1, r00_1, other1, ffb1, tb1 = info(p1)
s2, h2, rff2, r00_2, other2, _, _ = info(p2)
print(f'file1_size={s1} expected={exp_size} size_match={s1 == exp_size}')
print(f'file2_size={s2} size_match={s2 == exp_size}')
print(f'sha256_1={h1}')
print(f'sha256_2={h2}')
print(f'hashes_equal={h1 == h2}')
print(f'0xff_ratio={rff1:.4f} 0x00_ratio={r00_1:.4f} other_bytes={other1} full_ff_4k_blocks={ffb1}/{tb1}')
if rff1 > 0.99 or r00_1 > 0.99:
    print('CRITICAL_SUSPECT: >99% bytes are 0xFF or 0x00 - typical of unpowered/floating MISO or dead chip; do NOT accept as valid backup')
elif other1 < 1024 and s1 > 65536:
    print('WARN: unusually few non-trivial bytes; inspect whether flash really stores only a small data blob')
PY
```

4. ESP32 / esptool 只读状态与备份（不连串口假数据时用真实授权板卡；每步均为只读）：

```bash
# flash-id 读取 SPI Flash 厂商 ID、器件 ID 与识别容量（只读）
esptool -c <CHIP> -p <SERIAL_PORT> flash-id

# 读取状态寄存器（--bytes 2 读 SR1 与 SR2 两字节；支持 1|2|3，参数已在本机 esptool 5.4.0 --help 核对）
esptool -c <CHIP> -p <SERIAL_PORT> read-flash-status --bytes 2

# 读 SFDP 参数头前 16 字节（JEDEC JESD216：前 4 字节签名应为 ASCII "SFDP" 即 hex 53 46 44 50）
esptool -c <CHIP> -p <SERIAL_PORT> read-flash-sfdp 0 16

# 完整读取 SPI flash：ADDRESS=0（十进制），SIZE=<EXPECTED_SIZE_BYTES>（十进制字节数），OUTPUT=<BACKUP_1>
esptool -c <CHIP> -p <SERIAL_PORT> read-flash 0 <EXPECTED_SIZE_BYTES> <BACKUP_1> --no-progress

# 第二次独立读取到 <BACKUP_2> 并与第一份做 sha256/cmp（命令同 flashrom 验收段）
esptool -c <CHIP> -p <SERIAL_PORT> read-flash 0 <EXPECTED_SIZE_BYTES> <BACKUP_2> --no-progress
cmp <BACKUP_1> <BACKUP_2> && echo "esp_cmp_identical=yes"
sha256sum <BACKUP_1> <BACKUP_2>

# 只读回读校验已有镜像文件是否与芯片当前内容一致（verify-flash 参数：ADDRESS FILENAME；本卡对刚生成的备份文件做自校验确认读通路）
esptool -c <CHIP> -p <SERIAL_PORT> verify-flash 0 <BACKUP_1> --no-progress 2>&1 | tail -n 20

# 生成机器可读证据清单 JSON（哈希与状态摘要落盘）
python3 - <BACKUP_1> <BACKUP_2> <MANIFEST_JSON> <<'PY'
import hashlib, json, sys
from datetime import datetime, timezone

b1, b2, out = sys.argv[1], sys.argv[2], sys.argv[3]
def sha(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for chunk in iter(lambda: f.read(1024*1024), b''):
            h.update(chunk)
    return h.hexdigest()

rec = {
    'asset_id': '<ASSET_ID>',
    'captured_at_utc': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
    'method': 'read-only double read (esptool read-flash / flashrom -r)',
    'files': [{'path': b1, 'size_bytes': len(open(b1,'rb').read()), 'sha256': sha(b1)},
              {'path': b2, 'size_bytes': len(open(b2,'rb').read()), 'sha256': sha(b2)}],
    'operator_note': 'Fill in tool version, chip model, programmer serial and WP# wiring notes in controlled log.'
}
with open(out, 'w', encoding='utf-8') as f:
    json.dump(rec, f, ensure_ascii=False, indent=2)
print('manifest_written', out, rec['files'][0]['sha256'] == rec['files'][1]['sha256'])
PY
```

参数要点：`flashrom -r` 成功结束时退出码为 0 且日志含 `Reading flash... done.` 与 `done.` 状态，仅看脚本外层 `tee` 退出码会被管道吞掉真实 flashrom 退出码——在 `bash` 中应开启 `set -o pipefail`（让 `tee` 管道返回左侧 `flashrom` 的失败码），本卡判据同时要求检查日志末尾成功字样；esptool `--no-progress` 只是抑制进度条避免日志被百分比刷屏，不影响读取结果；`len(open(b1,'rb').read())` 在生成清单时一次性读入内存，16 MiB–32 MiB Flash 常规主机完全可承受。

## 预期输出或字段样例

flashrom 输出样例（合成格式 + 既有 flashrom v1.8.0 实测卡已验证文案结构）：

```text
# 芯片识别与读取（合成芯片型号占位，行格式按 flashrom）
flashrom v1.8.0 on Linux ...
Found <VENDOR> flash chip "<CHIP_MODEL>" (16384 kB, SPI) on ch341a_spi.
Reading flash... done.

# --wp-status 输出（无保护状态样例，来自既有 v1.8.0 卡结构）
Protection range: start=0x00000000 length=0x00000000 (none)
Protection mode: disabled

# --wp-status 输出（有保护范围示意，具体数值与 mode 字符串以实际芯片手册和 flashrom 输出为准）
Protection range: start=0x00000000 length=0x00100000 (boot area 1 MB)
Protection mode: hardware

# 回读校验成功（既有实测卡确认格式）
Verifying flash... VERIFIED.
```

esptool 状态与 SFDP 输出样例（合成值）：

```text
# flash-id（合成格式示意，具体字段以 esptool 5.x 输出为准）
Manufacturer: <MANUFACTURER_ID>
Device: <DEVICE_ID>
Detected flash size: <SIZE_MiB>

# read-flash-status --bytes 2（合成 hex 输出）
0x02 0x00
# 若 SR1=0x02：仅 WEL 位为 1 的瞬时状态或特定默认值需对照芯片手册；若 SR1=0x00：WIP=0、WEL=0
# read-flash-sfdp 0 16（合成：首 4 字节 ASCII "SFDP"）
53 46 44 50 05 01 00 ff 00 00 00 00 <...>   # "SFDP" + 版本/参数表指针字段（按 JESD216 解释）
```

验收与清单输出（合成）：

```text
file1_size=16777216 expected=16777216 size_match=True
file2_size=16777216 size_match=True
sha256_1=<SHA256_HEX_A>
sha256_2=<SHA256_HEX_A>
hashes_equal=True
0xff_ratio=0.3842 0x00_ratio=0.0121 other_bytes=9955000 full_ff_4k_blocks=1550/4096
manifest_written <MANIFEST_JSON> True
```

判读基线（验收清单）：

- **备份可信判据（全部满足才算有效原始备份）**：
  1. 命令退出码为 `0` 且日志末尾出现 `Reading flash... done.`（或 esptool 正常完成无 hash mismatch 报错）；
  2. 两份独立完整备份文件字节数等于芯片物理容量（`size_match=True`）；
  3. 两份文件 `cmp` 完全一致且 `sha256` 相同（`hashes_equal=True`），并且 `flashrom -v` 或 `esptool verify-flash` 复核通过；
  4. 非全片 `0xFF`/全片 `0x00`（未触发 `CRITICAL_SUSPECT`），且提取的文件头/分区表能被 `binwalk` 或 `file` 识别（对确实全空的全新芯片另记为「空片」，不能当固件备份）；
  5. 证据清单 JSON 记录资产号、芯片丝印型号、编程器型号/序列号、工具版本、时间戳与两份哈希。
- **写保护基线判据**：
  - 关键引导区（Bootloader、分区表、安全密钥头所在区域）在 `flashrom --wp-status` 中显示覆盖该地址范围的非零 `Protection range`（`start` 与 `length` 覆盖关键扇区）或设备数据手册定义的锁定区域已锁；
  - 若业务要求防现场拆机刷写：保护模式需达到硬件级（`Protection mode: hardware` 对应 WP# 引脚电路与状态寄存器保护逻辑配合，且 SR 本身有写保护 `SRP` 设置，使攻击者不能仅用通用 SPI 适配器发 `WREN + WRSR` 清掉 BP 位）；只有软件级保护（`SRP=0`）时，任何能在 SPI 总线上发命令的攻击者都可自行清除 BP 位，报告必须注明保护级别局限。
  - 若未刷写加密或安全启动，Flash 写保护也不能单独保证启动可信（攻击者可换整颗预刷恶意固件的兼容 Flash 芯片）；写保护须与 Secure Boot / 固件签名（见 [签名与安全启动](签名与安全启动.md)）配合。

## 失败或空结果判据

- `flashrom` 报 `Found Generic flash chip "unknown SPI chip (RDID)"` 或 `No EEPROM/flash device found`：编程器能跑但没读到有效 JEDEC ID（典型原因：夹具接触不良/线序夹反、目标未供电或电压不足、WP#/HOLD# 脚悬空被拉低导致芯片无法通信——注意 SPI Flash 的 `/WP` 或 `/HOLD` 引脚在低速模式下有 HOLD 功能，悬空时噪声可能触发 HOLD 冻结输出，必须确保上拉有效！），也可能是芯片在深度掉电模式（Deep Power-down，需发 Release from Power-down 命令，flashrom 对部分芯片会自动处理）。先检查 1–8 脚供电与上拉，再换低速或拆片读，不要写入或擦除试探。
- 两次读取哈希不同（`cmp_identical=no`）：典型为夹具接触微动、目标主控 MCU 仍在跑并驱动 SPI 总线（数据被主控干扰）、电源电压抖动、SPI 时钟过快或芯片本身是 NAND/坏块/磨损均衡动态区；**不得**任选一份当「正确备份」。改用稳定电源、降速/拆片、确认主控完全断电（或处于硬件复位），连续三次读取直至两两一致再继续。
- 全片 `0xFF`（`rff1 > 0.99`）但容量正常（16 MiB 一个不少）：最常见「假读取成功」——文件大小是编程器按标称容量读出来的长度，内容却全是总线空闲上拉电平。必须按 `CRITICAL_SUSPECT` 判失败重做，不能靠「文件大小对、SHA-256 已记录」蒙混过关。唯一例外是芯片原本就是全新未写入空片，可通过对比同型号已知良品或检查出厂标签确认。
- `--wp-status` 报 `The specified feature is not supported by this flash chip` 或 `read status register` 失败：flashrom 未实现该芯片保护寄存器映射，不代表芯片本身没有写保护功能；应查该具体型号芯片 datasheet 的 Status Register 位定义，用编程器底层读寄存器命令或专用厂商工具读取后按手册位定义解析（并核对 SR1/SR2 各字节位含义，不照搬 Winbond 位表到 Macronix）。
- esptool `read-flash` 报 `Flash encryption is enabled` 提示或读出的 bin 找不到任何正常字符串/分区表：ESP32 Flash 加密开启时，通过 ROM/串口下载器读取 flash 默认返回**密文**（取决于是否允许下载模式读加密数据），两份密文哈希一致仍证明物理备份忠实，但若想离线分析明文，应使用构建产物的原始明文 bin 或在设备受控安全环境下由固件自行读取验证，**不要**为了拿明文去擦除 eFuse 或关闭 Flash 加密（这会不可逆改变安全状态并可能触发销毁保护）。
- 启用 MCU 读保护（如 STM32 RDP1）后 OpenOCD `dump_image` 备份 Flash：读保护生效时调试接口读内部 Flash 返回总线错误或全 `0x00`/固定值（大小可能仍写满 `SIZE` 字节），用本卡「全 0x00 或特征异常」检测识别；**不要**执行解锁选项字节（RDP 从 Level 1 降到 Level 0 在多数 STM32 上会触发全片 Flash 自动擦除，数据直接消失，反而毁证）。
- 备份生成后未做只读属性/权限保护：证据副本应及时设只读权限或存只读介质（`chmod a-w <BACKUP_1> <BACKUP_2>` 只是轻量防误覆盖，不构成防篡改；防篡改靠记录在清单中的 SHA-256 与离线签名），避免后续解包/比对脚本原地覆盖。

## 对应事件与日志字段

- 写保护状态字段（由 `--wp-status` 与状态寄存器字节映射）：`wp_mode`（`disabled`/`hardware`/`power-cycle` 或按 flashrom 原文记录，flashrom `--wp-status` 实际输出 `Protection mode: ...` 后跟枚举文本，具体值以本机 flashrom 输出为准）、`wp_range_start`（hex 起始地址）、`wp_range_length`（保护长度字节数）、`sr1_hex`/`sr2_hex`（状态寄存器原始十六进制字节）、解析位字段：`wip`（0/1 忙）、`wel`（0/1 写使能锁存，**注意仅为瞬时状态不能当防写证据**）、`bp_bits`（BP0–BP2 等块保护位组合值，位宽随型号）、`tb`/`sec`/`cmp`（范围方向/扇区大小/取反位，若芯片有）、`srp`（状态寄存器保护位 `SRP0`/`SRP1`，若芯片有）、`wp_pin_strapped`（物理 WP# 上拉/下拉实测说明：硬件高/低/由编程器驱动——文本记录，因为状态寄存器无法直接告诉你外部引脚电平，必须结合电路万用表测量或原理图判断）。
- 备份执行与校验日志字段（`<LOG_PATH>`，控制台 `tee` 文件或 SIEM 归一化 JSON）：`timestamp`、`asset_id`（`<ASSET_ID>`）、`chip_model`、`chip_jedec_id`（厂商+器件 ID hex）、`programmer`、`programmer_serial`（多编程器管理必要）、`command`（原始只读命令原文，确保无 `-w`/`-E`）、`offset`、`length`、`file_path`、`size_bytes`、`size_expected`、`size_match`、`sha256`、`cmp_equal`、`verify_exit_code`、`sr_status_hex`、`exit_code`、`result`（`accepted`/`rejected_invalid_dump`/`rejected_mismatch`/`error`）。无统一数字 `<EVENT_ID>`（写「不适用」或由证据管理系统自定义 `<EVENT_ID>`）。
- 设备侧固件安全日志（若设备自身记录 Flash 写保护拦截，固件自定义 syslog/UART 事件）：字段 `timestamp`、`event_type`（如 `flash_write_blocked`/`flash_unlock_attempt`/`boot_partition_write`）、`partition`/`flash_offset`、`caller`（任务/进程名或来源 IP，若来自网络管理接口）、`status_reg`（拦截时 SR 值）、`result`（`denied`/`allowed`）、`<EVENT_ID>`（固件自定义编号，写卡时按设备手册核对，不编造具体整数）。与设备普通升级日志区分：正常 OTA 升级会写 Flash（升级前临时解除写保护或升级 slot B），关键是核对写保护解除的时间窗是否与批准变更单一致。
- 主机侧审计事件：Windows Sysmon `EventID=1`（`Image` 如 `flashrom.exe`/`esptool.exe`/`python.exe`、`CommandLine`、`ParentCommandLine`、`Hashes`、`User`、`ProcessGuid`）与 Sysmon `EventID=11`（`<BACKUP_1>` 文件创建时间 `CreationUtcTime` 与 `TargetFilename`）；Windows Security `EventID=4688`（`NewProcessName`、`CommandLine`）；Linux `auditd` `type=EXECVE`（消息类型号 `1309`）记录 `flashrom`/`esptool` 调用参数与 `type=PATH`（`1302`）记录 `-r` 输出文件创建（`name`、`nametype=CREATE`、`inode`）。USB 串口编程器热插拔在内核日志中体现为 `ch341`/`usbserial`/`ftdi` 驱动绑定日志（`<LOG_PATH>` 字段 `timestamp`、设备 `idVendor`/`idProduct` 如 CH341 `1a86:5512`、串口 ttyUSB 编号）。

## 来源与许可

来源：项目补写，依据 flashrom 官方手册 `flashrom(8)`（`-p`、`-r`、`-v`、`-E` 写保护范围查询 `--wp-status`/`--wp-list` 与修改 `--wp-enable`/`--wp-range` 参数边界）及本库既有 flashrom `v1.8.0` 实测卡已验证的输出字符串（`Protection range: start=... length=...`、`Protection mode: ...`、`Reading flash... done.`、`Verifying flash... VERIFIED.`、CH341A VID:PID `1a86:5512` 与 16 MiB = `16777216` 字节尺寸不匹配报错行为；本卡未重复在实体硬件上读取，标记为 `文档核对` 而非沿用旧卡 `靶场实测` 标签），JEDEC JESD216 SFDP 规范公开定义（`"SFDP"` 签名 ASCII 字节 `53 46 44 50`），通用 SPI NOR 25xx 数据手册公开状态寄存器概念（WIP/WEL/BP/TB/SEC/CMP/SRP 位含义及 SRP0 硬件 WP# 配合机制；具体位号强调以芯片 datasheet 为准），Espressif `esptool` 官方文档与本机实际核对的 `esptool v5.4.0` `--help` 及子命令 `--help`（全局 `-c`/`-p` 位置、`flash-id`、`read-flash ADDRESS SIZE OUTPUT`、`read-flash-status --bytes [1|2|3]`、`read-flash-sfdp ADDRESS BYTES`、`verify-flash` 命令存在与参数说明）、OpenOCD `dump_image`/`mdw` 只读命令手册与 STM32 RDP 降级擦除公开机制说明、Linux `bash` `pipefail`/`cmp(1)`/`sha256sum(1)`/`stat(1)` 手册与 Microsoft Sysmon/Linux audit（`AUDIT_SYSCALL=1300`、`AUDIT_PATH=1302`、`AUDIT_EXECVE=1309`）文档；本机执行了 `esptool` 各子命令 `--help` 离线核对，未连接实体 Flash 芯片读取，所有输出示例均标为合成；取得时间 2026-12-24；许可：项目原创补写 MIT，flashrom 与 esptool 为 GPL-2.0，JEDEC 规范版权归 JEDEC（按公开摘要引用概念），Linux 手册按原 GPL 许可；适用条件：仅用于自有或书面授权芯片的只读备份与写保护审计，严禁使用擦除、写入或解锁降级命令，in-circuit 读取须做好断电、电压匹配与主控复位隔离，损坏或关键取证场景优先拆片读取。

证据状态：文档核对

## 证据状态

证据状态：文档核对
