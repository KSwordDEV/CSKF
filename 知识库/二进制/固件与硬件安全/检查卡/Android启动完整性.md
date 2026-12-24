# Android 启动完整性检查卡（B-DEEP-051）

适用系统与版本：Android 10+（AVB 2.0 / `libavb`、Linux dm-verity，对照 AOSP `external/avb` 默认分支提交 `0008bdd99e5fb385dfdc1d94c84e065eed271fc9` 与 Linux `19ccdec18fd37b0d8444f1eccf231f2e344450a2`）；工具 `adb`、离线 `avbtool`、`jq`、`rg` ｜ 权限与前提：仅对自有解锁测试设备、授权开发板、模拟器或自有构建镜像做只读核对；设备端需已授权 USB 调试（`adb`），`avbtool` 仅用于授权构建产物；不绕过 OEM 锁、不刷写分区、不解密或提取厂商签名密钥 ｜ 完整命令：见下文 `adb shell getprop`/`dmesg`/`logcat` 与离线 `avbtool info_image` 语句 ｜ 预期输出或字段样例：`ro.boot.vbmeta.device_state=locked`、`ro.boot.veritymode=enforcing`、`ro.boot.veritymode.managed`、`ro.boot.vbmeta.invalidate_on_error`、`ro.boot.slot_suffix`、`androidboot.vbmeta.digest`、`dm-verity device corrupted`、`Image rollback index is less than the stored rollback index.` ｜ 失败或空结果判据：`adb devices` 无 `device` 属连接/授权缺口，不等于设备不完整；`ro.boot.veritymode=logging`/`disabled` 在生产基线中为高风险偏差但可能是 userdebug/模拟器；AOSP 源码中无 `permanent` 错误模式枚举，厂商文档该字样须回查其实现；`dmesg` 权限受限时改用 `adb logcat -b kernel` 或授权 MDM 遥测 ｜ 对应事件与日志字段：Android 属性 `ro.boot.vbmeta.device_state`/`ro.boot.veritymode`/`ro.boot.veritymode.managed`/`ro.boot.vbmeta.invalidate_on_error`/`ro.boot.slot_suffix`、`/proc/cmdline`、内核 dm-verity 错误日志、引导程序验证日志（含 `Public key used to sign data rejected.`、`Image rollback index is less than the stored rollback index.`）、MDM 合规字段；`<LOG_PATH>`、`<IMAGE>`、`<EVENT_ID>`（厂商事件号写卡时核对） ｜ 来源与许可：AOSP `external/avb`（混合 MIT/Apache-2.0/BSD-3-Clause）与 Linux dm-verity（GPL-2.0）源码静态核对（2026-12-24 取得）＋项目补写 MIT ｜ 证据状态：文档核对

对应 BLUE-HANDOFF 条目 `B-DEEP-051`，落地 `B-MOB-05`、衔接 `B-AUDIT-30`；机制、错误模式映射与源码行号见 [AVB 2.0 与 dm-verity](../Android启动链/AVB与dm-verity.md)。本卡仅做只读属性、日志与自有镜像核对，不含解锁绕过、刷入自定义镜像或降级操作步骤。

## 适用系统与版本

- Android 启动链：BootROM → ABL/厂商引导程序 → AVB 2.0（`VBMeta struct`、hash/hashtree/chain partition descriptor、回滚索引）→ 内核 dm-verity 哈希树与 FEC。
- 关键错误模式映射（源自 AOSP `avb_cmdline.c`，写卡时按设备版本核对）：`RESTART_AND_INVALIDATE`/`RESTART` → `androidboot.veritymode=enforcing`（`restart_on_corruption`）；`EIO` → `eio`；`LOGGING` → `logging`（`ignore_corruption`，仅诊断）；`MANAGED_RESTART_AND_EIO` → `enforcing`/`eio` 状态机 + `androidboot.veritymode.managed=yes`；`PANIC` → `panicking`；顶层 vbmeta `HASHTREE_DISABLED` → `disabled`。
- 「permanent 模式」不是 AOSP `external/avb` 源码中的枚举或字符串；厂商 BSP 文档中的 `permanent` 通常指不可忽略的严格失败策略，写卡时回查其内核/RPMB 实现，不作为 AOSP 标准字段。
- 占位符：`<SERIAL>`、`<LOG_PATH>`、`<IMAGE>`、`<PUBLIC_KEY_DER>`、`<PARTITION>`、`<EVENT_ID>`；示例属性值为合成值，不写真实序列号、公钥或分区 UUID。

## 权限与前提

- 只读边界：仅运行 `getprop`、`cat /proc/cmdline`、`dmesg`、`logcat -d`、`avbtool info_image`；不执行 `fastboot flashing unlock`、不写入 vbmeta、不更改 `veritymode`、不调用 `avbtool make_vbmeta_image`。
- MDM 合规核对需设备已纳入组织管理并上报属性与补丁级别；设备侧 `adb` 调试开启本身可能偏离生产基线，需在台账中记录采集方式。
- 回滚索引写回由引导程序/上层在确认新系统成功启动后完成，`avb_slot_verify` 只读不写；因此「镜像中有回滚索引」不等于设备已持久化写回。

## 完整命令

```bash
# 0) 连接与设备标识（只确认授权状态，脱敏序列号）
adb devices
adb shell getprop ro.product.model | sed 's/^/MODEL=/'

# 1) 锁状态、Verified Boot 模式与槽位只读核对
adb shell getprop ro.boot.vbmeta.device_state
adb shell getprop ro.boot.veritymode
adb shell getprop ro.boot.veritymode.managed
adb shell getprop ro.boot.vbmeta.invalidate_on_error
adb shell getprop ro.boot.slot_suffix
adb shell getprop ro.build.version.security_patch
adb shell cat /proc/cmdline | tr ' ' '\n' | grep -E 'androidboot\.(vbmeta|veritymode|slot_suffix)'
```

参数就地说明：`getprop` 只读读取 boot 属性；`ro.boot.vbmeta.device_state` 区分 `locked`/`unlocked`，`ro.boot.veritymode` 为 `enforcing`/`eio`/`logging`/`panicking`/`disabled`；`/proc/cmdline` 用于核对内核实际收到的 `androidboot.*` 参数是否与属性一致。

```bash
# 2) dm-verity 与 AVB 校验失败日志（只读，不清除日志）
adb shell dmesg 2>/dev/null | grep -iE 'dm-verity|verity|corrupted|rollback' | tail -n 60 > <LOG_PATH>
adb logcat -d -b kernel 2>/dev/null | grep -iE 'dm-verity|corrupted' | tail -n 60 >> <LOG_PATH>
adb logcat -d -b bootloader 2>/dev/null | grep -iE 'Public key used to sign data rejected|rollback index|Magic is incorrect|libavb version' >> <LOG_PATH>
```

参数就地说明：`dmesg`/`logcat -d` 均为只读导出（`-d` 只 dump 后退出，不持续占用）；`grep` 关键字分别对应内核 dm-verity 块损坏（`data/metadata block <N> is corrupted`、`reached maximum errors`、`dm-verity device corrupted`）与引导程序 AVB 拒绝信息（源码字符串按 [AVB 与 dm-verity](../Android启动链/AVB与dm-verity.md) 核对）；不执行 `logcat -c` 清日志。

```bash
# 3) 自有构建镜像离线核对（仅在授权构建环境，不接真机分区）
avbtool info_image --image <IMAGE>
avbtool verify_image --image <IMAGE> --key <PUBLIC_KEY_DER>
```

参数就地说明：`info_image` 输出 VBMeta 头、`rollback_index`、`algorithm_type`、hash/hashtree/chain 描述符与 `root_digest`/`salt`；`verify_image --key` 用自有公钥验证签名，不接触设备私钥或厂商签名密钥。`OK_NOT_SIGNED`（`algorithm_type=NONE`）仅表示无签名，不代表可信。

## 预期输出或字段样例

设备属性合成样例：

```text
locked
enforcing
<MANAGED_STATE>
yes
a
2026-12-05
```

dm-verity 与 AVB 日志合成样例（仅示意源码字符串，非真实日志）：

```text
dm-verity: data block <N> is corrupted
dm-verity: reached maximum errors
dm-verity device corrupted
Public key used to sign data rejected.
Image rollback index is less than the stored rollback index.
```

MDM 合规台账合成样例（字段按组织 MDM 口径核对）：

```json
{"device_id_hash": "<DEVICE_ID_HASH>", "oem_lock_state": "locked", "veritymode": "enforcing", "veritymode_managed": false, "slot_suffix": "a", "security_patch": "<PATCH_LEVEL>", "vbmeta_digest": "<VBMETA_DIGEST>", "bootloader_version": "<BL_VERSION>", "compliance_status": "compliant", "log_path": "<LOG_PATH>"}
```

## 失败或空结果判据

- `adb devices` 显示 `unauthorized` 或空：USB 调试未授权或设备未连接，属采集缺口；改用 MDM 上报的 `oem_lock_state`/`veritymode`，不得判「设备已解锁」。
- `dmesg` 报权限拒绝且 `logcat -b kernel` 为空：内核日志不可见，记录为覆盖缺口；无法据此排除 dm-verity 错误。
- `ro.boot.veritymode=logging` 或 `disabled`：生产基线应包括 `enforcing`（或明确受管的 managed 状态）；出现这些值需先确认是 userdebug/工程机、模拟器或升级中的 managed 状态，再按高风险基线偏差处置。
- `ro.boot.vbmeta.device_state=unlocked`：解锁设备允许验证错误与自定义镜像，本身即偏离生产基线；与篡改证据分开记录，不把解锁状态直接等同于已植入恶意代码。
- 出现 `Image rollback index is less than the stored rollback index.`：表明镜像回滚索引低于持久化值，可能是合法降级防护拒绝，也可能是旧镜像回滚尝试；需结合 OTA 工单与成功启动后的索引写回记录判断。
- `dm-verity` 块损坏日志可能由 FEC 已纠正的少量坏块、硬件闪存老化、关机阶段 I/O 失败或读取未校验零块引起；与 `check_at_most_once`/`ignore_zero_blocks` 等选项及重启记录联合判读。
- `avbtool verify_image` 报 `UNSUPPORTED_VERSION` 或算法不支持：镜像与 `libavb` 版本/算法不配套（如 ML-DSA 新分支），属版本边界，需核对构建链而非直接判篡改。

## 对应事件与日志字段

| 观测面 | 字段/字符串 | 核对用途 |
| --- | --- | --- |
| 设备锁与槽位 | `ro.boot.vbmeta.device_state`、`ro.boot.slot_suffix`、`ro.boot.vbmeta.invalidate_on_error` | 生产应 `locked`；槽位切换与失效标记用于判定是否发生验证失败回切 |
| Verified Boot 模式 | `ro.boot.veritymode`、`ro.boot.veritymode.managed`、`/proc/cmdline` 中 `androidboot.veritymode*`、`$(ANDROID_VERITY_MODE)` | 区分 enforcing/eio/logging/panicking/disabled 与 managed 状态机 |
| AVB 引导日志 | `Public key used to sign data rejected.`、`Magic is incorrect.`、`Mismatch between image version and libavb version.`、`Image rollback index is less than the stored rollback index.`、`AVB_SLOT_VERIFY_RESULT_ERROR_ROLLBACK_INDEX` | 定位公钥拒绝、版本不匹配与回滚拒绝；字符串按源码版本核对 |
| 内核 dm-verity | `dm-verity: data/metadata block <N> is corrupted`、`reached maximum errors`、`dm-verity device corrupted`、uevent `DM_MSG_PREFIX` | 识别读块校验失败与错误模式处置（重启/panic/EIO）；区分 FEC 纠正与持续损坏 |
| VBMeta 与描述符 | `rollback_index`、`rollback_index_location`、`algorithm_type`、`AvbHashtreeDescriptor`（`hash_algorithm`、`data_block_size`、`tree_offset`/`tree_size`、`root_digest`、`salt`、FEC 参数）、chain descriptor | 离线核对自有镜像签名、哈希树根与防回滚配置 |
| MDM 合规 | `device_id_hash`、`oem_lock_state`、`veritymode`、`security_patch`、`bootloader_version`、`vbmeta_digest`、`compliance_status`、`<EVENT_ID>`（写卡时核对） | 设备组合规基线统计与偏离工单跟踪 |

## 规则方向与误报对照

- 规则方向：
  1. 基线偏离：`oem_lock_state != locked` 或 `veritymode` 不在 `enforcing`/受管 managed 集合；按机型与构建类型分层告警。
  2. 校验失败聚合：同一设备或同一机型短时多次出现 `dm-verity` 块损坏、重启或 `dm-verity device corrupted`；结合 `slot_suffix` 变化判定是否发生回切。
  3. 回滚/公钥拒绝：`Image rollback index is less than the stored rollback index.` 或 `Public key used to sign data rejected.` 出现在无 OTA/维护工单的时间窗，升级为复核。
  4. 补丁与版本滞后：`security_patch` 低于组织基线且 `vbmeta_digest` 与批准构建不一致。
- 误报与调优：
  - 解锁测试机、userdebug/工程机、模拟器与 OTA 过程中的 managed 状态切换会产生非 enforcing 值，应以设备资产分类与变更工单作白名单。
  - eMMC/UFS 坏块可由 FEC 纠正或触发一次正常重启，需看持续次数与是否伴随 slot 失效，而非单条日志告警。
  - `AVB_SLOT_VERIFY_FLAGS_ALLOW_VERIFICATION_ERROR` 解锁设备允许验证错误后继续启动；不同 SoC 的 BootROM/ABL 实现不在 AOSP 仓库内，具体日志字段须按厂商文档核对。
  - 本卡**未连接真实 Android 设备、未运行 `adb`/`avbtool` 采集或验签**；上线前需在自有测试机上做正负样本回归并核对 ATT&CK technique ID（写卡时核对）。

## 来源与许可

- 来源：AOSP `platform/external/avb`（<https://android.googlesource.com/platform/external/avb>，默认分支提交 `0008bdd99e5fb385dfdc1d94c84e065eed271fc9`，`libavb/*.c/.h` 为 MIT 式许可，根 `LICENSE` 含 Apache-2.0 与 BSD-3-Clause）；Linux mainline（<https://github.com/torvalds/linux>，提交 `19ccdec18fd37b0d8444f1eccf231f2e344450a2`，GPL-2.0）；库内归档与行号见 [AVB 与 dm-verity](../Android启动链/AVB与dm-verity.md) 及 [上游原文/README.md](../Android启动链/上游原文/README.md)、[SHA256SUMS.txt](../Android启动链/上游原文/SHA256SUMS.txt)。取得时间：2026-12-24。
- 许可：上游按各自许可独立归档，不并入自写内容；本卡项目补写部分采用 MIT 许可。
- 适用条件：仅用于自有解锁测试设备、授权开发板、模拟器或自有构建镜像的只读核对；不针对第三方手机、支付终端或生产设备执行刷写、解锁绕过或降级；BootROM/熔丝与 ABL 细节以 SoC 厂商文档为准。

## 证据状态

证据状态：文档核对。字段与字符串对照库内 AOSP/Linux 源码静态核对；未连接 Android 设备、未运行 `adb`/`dmesg`/`avbtool` 采集真实输出、未验证 MDM 规则命中。
