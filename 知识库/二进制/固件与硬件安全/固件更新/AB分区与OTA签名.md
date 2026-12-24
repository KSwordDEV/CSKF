# Android A/B 分区、OTA 签名与回滚窗口机理（R-DEEP-066）

- 范围：拆解 AOSP `update_engine` 的 `CrAU` payload 二进制布局、`metadata_signature_message`/`payload_signatures_message` 签名验证路径、`InstallOperation` 差分类型、`max_timestamp` 防降级时间戳，以及 `bootctrl` HAL 的 `bootloader_control` 槽位元数据、优先级/剩余尝试次数与回滚窗口；内嵌 OTA 包、payload 与 vbmeta 静态签名核对命令卡。补 R-HW-13（[签名与更新.md](../命令卡/固件命令卡/签名与更新.md)）版本比较与 B-HW-06 机理面，与 [UEFI-capsule与fwupd.md](UEFI-capsule与fwupd.md) 并列。
- 证据状态：`静态摘录`（源码均取自固定 AOSP commit 并逐行核对；命令卡依据上游脚本与 CLI 参数静态摘录，`avbtool.py info_image --help` 在本机验证可用；未在真机执行 OTA 刷写）。
- 安全边界：A/B OTA 包签名有效只代表「由持有该密钥者签发」，不代表包适合当前设备分区表、也不会自动阻止回滚；刷写与槽位切换只应在自有测试设备或模拟器上进行，示例只用尖括号占位符。

## 1. 四层校验与时间窗口对比（先区分「谁防什么」）

| 机制 | 所在层与代码位置 | 验证/比较对象 | 失败结果 | 防回滚边界 |
| --- | --- | --- | --- | --- |
| OTA ZIP 整包签名 | recovery / `check_ota_package_signature.py` `VerifyPackage`（releasetools） | ZIP 除 comment 长度与签名数据外的字节摘要，RSA 证书（SHA-256 或旧 SHA-1） | 拒收整包，返回非 0 | 签名本身**不带防回滚语义**；只要密钥不变，旧签名包签名永远有效 |
| OTA `payload.bin` 元数据签名 | `update_engine` `PayloadMetadata::ValidateMetadataSignature` | `CrAU` 头部 + manifest 的 SHA-256（payload 前 `metadata_size_` 字节） | `kDownloadMetadataSignatureMissingError` 或 `kDownloadMetadataSignatureVerificationError` | 先保证 manifest 未被篡改，才谈得上信任其中的 `max_timestamp` |
| OTA `payload.bin` 数据签名 | `PayloadVerifier::VerifySignature` + `ExtractSignatureMessage` | 除 `metadata_signature_message` 外的整个 payload 摘要，`Signatures` protobuf 内可含多个签名 | 校验失败（强制模式下中止下载） | 防数据 blob 篡改；支持多签名共存以支持密钥过渡 |
| `max_timestamp` 与分区 `timestamp` | `update_metadata.proto` 字段 14；`delta_performer.cc` 时间戳检查 | manifest `max_timestamp`（非 partial）与各分区 `timestamp` 对比 `hardware_->GetBuildTimestamp()` / 源分区构建时间戳 | `ErrorCode::kPayloadTimestampError` | 时间戳防降级由构建时间比较实现，**不受 RTC 当前时钟影响**，但受「设备当前已装系统构建时间戳」约束 |
| AVB `rollback_index` | libavb `avb_slot_verify` 与 bootloader `AvbOps` | vbmeta 头中的 `rollback_index` 与持久存储 `stored_rollback_index` | `AVB_SLOT_VERIFY_RESULT_ERROR_ROLLBACK_INDEX` | 硬件/安全存储单调计数器防回滚，详见 [OTP与熔丝.md](../Android启动链/OTP与熔丝.md)；它与 OTA `max_timestamp` 是两套独立机制 |

## 2. `payload.bin`（`CrAU`）布局与差分操作类型

### 2.1 头部、manifest 与两段签名位置

依据 [update_metadata.proto](上游原文/update_engine/update_metadata.proto) 第 22–51 行注释给出的精确字节布局：

```text
uint64 magic = "CrAU"（4 字节 ASCII，大端 uint64 常量）
uint64 major_version（format_version；当前 A/B 流式更新通常为 2）
uint64 manifest_size
uint32 metadata_signature_size        // 仅 format_version >= 2 存在
char   manifest[manifest_size]        // DeltaArchiveManifest protobuf，未压缩
char   metadata_signature_message[metadata_signature_size]  // Signatures protobuf
struct { char data[]; } blobs[]       // 数据块，偏移与长度在 manifest 中给出
uint64 payload_signatures_message_size // 仅结尾字段不计入被签数据
char   payload_signatures_message[payload_signatures_message_size]
```

- 解析安全（[payload_metadata.cc](上游原文/update_engine/payload_consumer/payload_metadata.cc) 第 108–133 行）：`manifest_size_ = be64toh(manifest_size_)`、`metadata_signature_size_ = be32toh(...)`（大端转主机序）；随后显式做两处整数溢出检查——`metadata_size_ < manifest_size_`（第 111 行）返回 `kDownloadInvalidMetadataSize`，`metadata_size_ + metadata_signature_size_ < metadata_size_`（第 128 行）同样拒绝。
- 两段签名覆盖范围（第 33–49 行注释）：`metadata_signature_message` 签的是「从 payload 起始到本字段之前」的全部字节；`payload_signatures_message` 签的是「整个 payload，但跳过 `metadata_signature_message` 这段」的字节。因此在自写脚本核对 payload 数据签名时，必须拼接 `payload[:metadata_size]` + `blobs` 区（即跳过 `[metadata_size : metadata_size + metadata_signature_size]`），不能简单地整文件 `sha256sum`（这也是通用 `openssl dgst` 不能直接替代 `delta_generator` 的原因）。

### 2.2 `minor_version` 与 `InstallOperation.Type`

- 全量 vs 增量：`update_metadata.proto` 第 416–418 行 `optional uint32 minor_version = 12 [default = 0];`，注释明确 `Minor version 0 is full payload, everything else is delta payload.`。全量包只依赖目标分区新数据（`REPLACE*`），增量包（delta OTA）依赖源槽位（当前运行分区）的指定块内容，因此增量更新前必须校验源块哈希（`source_extents` + 哈希检查），源分区被改动或跨版本混刷会失败。
- 操作类型（`update_metadata.proto` 第 149–176 行，`InstallOperation.Type`）与所需最低 `minor_version`：
  - `REPLACE = 0`、`REPLACE_BZ = 1`（v1 基础操作，始终支持）；`MOVE = 2`、`BSDIFF = 3` 已标 `[deprecated = true]`。
  - `SOURCE_COPY = 4`、`SOURCE_BSDIFF = 5`：注释要求 `minor version 2 or newer`（典型增量包核心操作，从源分区读块做差分或拷贝）。
  - `ZERO = 6`、`DISCARD = 7`（minor >= 4）、`REPLACE_XZ = 8`（minor >= 3）、`PUFFDIFF = 9`（minor >= 5）、`BROTLI_BSDIFF = 10`（minor >= 4）。
  - `ZUCCHINI = 11`（minor >= 8，针对 PE 二进制位移敏感补丁）、`LZ4DIFF_BSDIFF = 12` 与 `LZ4DIFF_PUFFDIFF = 13`（minor >= 9）。
- 审计含义：当解析第三方/未知 `payload.bin` 时，先离线读取头部 24 字节（magic、`major_version`、`manifest_size`）并用 protobuf 解析 manifest 头部（**不执行写盘**），核对 `minor_version` 是否支持包内声明的最高 `type`；声明 `minor_version=0` 却包含 `SOURCE_BSDIFF`（type 5）属于自相矛盾或恶意构造信号，应停止导入（写卡时核对：`update_engine` 内部对操作类型/版本组合的具体拒绝分支未全部展开归档，以真机 `update_engine` 日志为准）。

## 3. 签名验证代码链路拆解

### 3.1 `ValidateMetadataSignature`：Base64 Omaha 签名与内嵌签名优先级

- 函数位于 [payload_metadata.cc](上游原文/update_engine/payload_consumer/payload_metadata.cc) 第 156 行起，接收 `metadata_signature`（来自 Omaha 更新服务器响应 XML 的 Base64 字符串，或空字符串）和 `payload_verifier`：
  1. 第 160–161 行：`payload.size() < metadata_size_ + metadata_signature_size_` 直接返回 `kDownloadMetadataSignatureError`。
  2. 第 168–180 行：若 `metadata_signature` 非空，做 `Base64Decode`（失败报 `"Unable to decode base64 metadata signature"`）；**为空时**才从 payload 偏移 `metadata_size_` 处截取 `metadata_signature_size_` 字节作为内嵌 `Signatures` protobuf。即存在外部 Omaha 签名时优先使用外部签名，内嵌段不混用。
  3. 第 182–186 行：两者都为空返回 `kDownloadMetadataSignatureMissingError`（原文日志 `"Missing mandatory metadata signature in both Omaha response and payload."`）。
  4. 第 188–195 行起：对 `payload.data()` 的前 `metadata_size_` 字节计算 `HashCalculator::RawHashOfBytes`（SHA-256），随后交给 `payload_verifier.VerifySignature`（后续行）。

### 3.2 `PayloadVerifier::VerifySignature` 与 `VerifyRawSignature`：RSA / ECDSA 分支差异

见 [payload_verifier.cc](上游原文/update_engine/payload_consumer/payload_verifier.cc) 第 96–190 行：

- 第 96–135 行 `VerifySignature`：解析 `Signatures` protobuf；循环遍历每个签名（第 111 行），支持 `unpadded_signature_size` 截断签名尾部填充（第 114–121 行，且强制检查 `unpadded_signature_size() <= signature.data().size()`）。**任意一个签名验证通过即返回 `true`**（第 127–131 行）——多签名数组语义是「任一匹配即可」，不是多重签名门限（M-of-N）。全部失败时把期望哈希与解密得到的哈希 hex dump 到日志（第 136–142 行）再返回 `false`。
- 第 146–189 行 `VerifyRawSignature` 按 `EVP_PKEY_id(public_key)` 分支：
  - `EVP_PKEY_RSA`：调 `GetRawHashFromSignature` 恢复 RSA 公钥操作后的原始块；随后用 `PadRSASHA256Hash` 把本地 `sha256_hash_data` 填充成 PKCS#1 v1.5（含 ASN.1 `kSHA256DigestInfoPrefix`，定义在第 47 行）后与解密块做逐字节比较 `padded_hash_data == sig_hash_data`（第 167–172 行）。该流程等价于 OpenSSL 的 `openssl rsautl -verify` / `pkeyutl -verifyrecover` 解出 DigestInfo 再比对，因此 `openssl dgst -sha256 -verify`（走 EVP_DigestVerify）在默认 RSA padding 匹配时也可独立核对裸签名。
  - `EVP_PKEY_EC`：直接调 `ECDSA_verify(0, sha256_hash_data.data(), ..., sig_data.data(), ..., ec_key) == 1`（第 177–182 行）返回 `true`——注意 EC 分支直接对 SHA-256 摘要调 `ECDSA_verify`，签名格式是 DER ECDSA-Sig-Structure。
  - 其他密钥类型（例如 Ed25519 `EVP_PKEY_ED25519`）：第 185–187 行 `LOG(ERROR) << "Unsupported key type " << key_type; return false;` 明确拒绝。不要把 Android OTA payload 签名默认为支持 Ed25519（写卡时按固件 `public_keys_` 配置核对）。

### 3.3 `delta_performer.cc` 中「强制 vs 非强制」校验分支（误判来源）

- [delta_performer.cc](上游原文/update_engine/payload_consumer/delta_performer.cc) 第 353–370 行：`CreatePayloadVerifier()` 返回 `(payload_verifier, perform_verification)`。若创建 verifier 失败，先置 `*error = kDownloadMetadataSignatureVerificationError`，**只有 `perform_verification` 为真才立即 `return kError`**；`ValidateMetadataSignature` 返回非 `kSuccess` 时（第 366 行起），检查 `install_plan_->hash_checks_mandatory`——为真记录 `LOG(ERROR) << "Mandatory metadata signature validation failed"` 中止，非强制路径记录 UMA 统计/日志后继续。
- 生产 `install_plan_->hash_checks_mandatory` 通常为真（公开生产 release 强制签名），但在工程测试构建或特定测试配置下可能非强制（`perform_verification`/`hash_checks_mandatory` 逻辑与构建 flavor 相关，具体赋值点见 `install_plan` 初始化处，写卡时核对）。**因此「设备日志出现 `Ignoring missing/incorrect metadata size` 或签名校验 warning 但仍刷机」在测试构建上可能发生**，不能只靠客户端是否启动下载推断签名有效——离线核对签名必须用下节命令独立验证。

### 3.4 `max_timestamp` 防降级检查（`delta_performer.cc:1210-1250`）

源码第 1231–1238 行（非 partial 更新路径）：
`if (manifest_.max_timestamp() < hardware_->GetBuildTimestamp())` → 日志打印 `The current OS build timestamp (...) is newer than the maximum timestamp in the manifest (...)`，返回 `ErrorCode::kPayloadTimestampError`。
- 非 partial 更新：要求 `max_timestamp >= 设备当前已构建系统的 build timestamp`（payload 自带 `max_timestamp` 若缺失默认为 0，在第 1216 行注释 `max_timestamp can be empty` 指 partial 路径例外；非 partial 缺省 0 小于正常时间戳会被拒，写卡时核对具体默认初始化）。
- partial（增量差分）更新（第 1214–1228 行）：要求每个 `partition` 的 `timestamp` 非空（`allow_empty_version = false`）且不低于源分区构建时间戳，发现 `downgrade_detected` 即返回 `kPayloadTimestampError`。
- 与 `bootloader` 层 `rollback_index` 的差别：`max_timestamp` 在 `update_engine` 用户态下载阶段判定，只要攻击者能让更新器跑的是旧系统（未更新系统）或绕过 `update_engine`（如 fastboot 直刷已签名旧分区），`max_timestamp` 不会执行；真正跨 fastboot/解锁态防旧系统启动要靠 [OTP与熔丝.md](../Android启动链/OTP与熔丝.md) 中的 AVB 回滚索引。

## 4. A/B 槽位元数据、切换与回滚窗口（`bootctrl`）

### 4.1 `bootloader_control` 二进制结构（存于 `misc` 尾部）

见 [boot_control_definition.h](上游原文/boot_control_hal/boot/1.1/default/boot_control/include/private/boot_control_definition.h) 第 59–113 行：

- 常量 `BOOT_CTRL_MAGIC = 0x42414342`（`"BCAB"` 小端字节序）、`BOOT_CTRL_VERSION = 1`。
- `struct bootloader_control` 恰好等于 `bootloader_message_ab.slot_suffix`（4096 字节结构中 `slot_suffix` 字段大小，通常 32 字节；`static_assert` 保证大小一致）：
  - `char slot_suffix[4]`（NUL 结尾槽位后缀如 `_a`/`_b`）；`uint32_t magic`；`uint8_t version`；
  - 位域字节：`nb_slot : 3`、`recovery_tries_remaining : 3`、`merge_status : 3`（注意该注释/位宽组合在 32 字节布局内，具体字节位宽按编译器 packed 布局，分析原始字节时以 `sizeof` 与 CRC 字段偏移为准）；
  - `struct slot_metadata slot_info[4]`（每个 2 字节）：
    - `priority : 4`（15 最高，1 最低，0 不可启动）；
    - `tries_remaining : 3`（剩余启动尝试次数）；
    - `successful_boot : 1`（1 表示该槽已成功启动并自我标记）；
    - `verity_corrupted : 1`（1 表示被 dm-verity 标为损坏）；
    - `reserved : 7`（源码按 packed bitfield 排列）。
  - `uint32_t crc32_le`：对 `offsetof(bootloader_control, crc32_le)` 之前的字节做 CRC32（`BootloaderControlLECRC`，`libboot_control.cpp` 第 75–77 行）。

### 4.2 读改写规则（`libboot_control.cpp`）

见 [libboot_control.cpp](上游原文/boot_control_hal/boot/1.1/default/boot_control/libboot_control.cpp)：

- 读取与 CRC 校验：`LoadBootloaderControl`（第 80 行起）从 `misc_device_` 读固定大小结构；`BootControl::Init` 流程（第 200–232 行）读取属性 `ro.boot.slot_suffix` 确定当前槽 `current_slot_`；第 228–231 行校验 `boot_ctrl.crc32_le != computed_crc32` 时打 `LOG(WARNING) << "Invalid boot control found... Re-initializing."` 并**重新初始化默认控制结构**（`InitDefaultBootloaderControl`，第 115 行起），而不是直接报错停机。
  - 审计含义：CRC 不匹配会把元数据重置为默认值（例如把自定义优先级重置），看到 `"Re-initializing"` 日志应追查是否有人直接 `dd` 写了 `/dev/block/by-name/misc` 半字节导致 CRC 失效。
- `SetActiveBootSlot(slot)`（第 282–314 行）：
  - 常量 `kActivePriority = 15`、`kActiveTries = 6`（第 292–293 行）。其他槽若 `priority >= 15` 降为 `14`；目标槽设 `priority = 15, tries_remaining = 6`。
  - 注释（第 301 行）明确 `setting a slot as active doesn't change the successful bit`（切槽**不会**清除旧槽 `successful_boot`）；仅当 `slot != current_slot_` 时清目标槽 `verity_corrupted = 0`（第 311 行）。
  - 写回统一走 `UpdateAndSaveBootloaderControl`（第 97–108 行）：先重算 `crc32_le` 再 `WriteFully` 写回 `misc`。
- `MarkBootSuccessful()`（第 252–262 行）：仅改**当前槽** `successful_boot = 1; tries_remaining = 1;`（注释解释：即使第 6 次也是最后一次尝试成功，也把 tries 设为 1 保证可再启动）。它**不会清除**另一槽的 `priority = 15`——新槽刚切过去时 priority=15，旧槽 priority≤14，随后新槽自我 `MarkBootSuccessful` 后稳定启动。
- `SetSlotAsUnbootable`（第 325–329 行）：`successful_boot = 0; tries_remaining = 0;`（注释：`The only way to mark a slot as unbootable, regardless of the priority is to set the tries_remaining to 0.`）。`IsSlotBootable`（第 332–342 行）只看 `tries_remaining != 0`——**即便 `priority` 仍是 15，只要 `tries_remaining` 被减到 0 就不再可启动**（bootloader 每次失败启动会递减 `tries_remaining`）。

### 4.3 `update_engine` 侧切槽与「回滚窗口」时序

- 抽象接口定义见 [boot_control_interface.h](上游原文/update_engine/common/boot_control_interface.h)：`GetCurrentSlot`、`SetActiveBootSlot`、`MarkBootSuccessfulAsync`、`SetSlotAsUnbootable` 等；AIDL HAL 定义见 [IBootControl.aidl](上游原文/boot_control_hal/boot/aidl/android/hardware/boot/IBootControl.aidl)。
- **实际切槽点不在 `update_attempter_android.cc` 主函数里**，而在 postinstall 完成回调（上游固定提交 `payload_consumer/postinstall_runner_action.cc` 第 465–476 行，固定链接：<https://android.googlesource.com/platform/system/update_engine/+/dc84c2552b2d4cf00d2a843cb1c091d99d0499f1/payload_consumer/postinstall_runner_action.cc#465>）：
  当 `error_code == ErrorCode::kSuccess` 且 `switch_slot_on_reboot` 为真，依次调 `FinishUpdate`（结束动态分区快照合并阶段）和 `boot_control_->SetActiveBootSlot(install_plan_.target_slot)`，随后 `SetWarmReset(true)`、`SetVbmetaDigestForInactiveSlot(false)`。若 `switch_slot_on_reboot` 为假，返回 `ErrorCode::kUpdatedButNotActive`（对应状态 `kUpdatedButNotActive`，见 `update_attempter_android.cc:798`）。
- **取消切槽/回退到当前槽**：[update_attempter_android.cc](上游原文/update_engine/aosp/update_attempter_android.cc) `resetShouldSwitchSlotOnReboot`（第 1429–1459 行）在更新 processor 未运行时调 `SetActiveBootSlot(GetCurrentSlot())` + `MarkBootSuccessfulAsync` + `SetWarmReset(false)` + `SetVbmetaDigestForInactiveSlot(true)`，最后打印 `"Slot switch cancelled."`。
- 「回滚窗口」的两层时间含义（必须分开）：
  1. **启动尝试窗口（boot retry window）**：OTA 写入 B 槽并 `SetActiveBootSlot` 后，`tries_remaining=6`、B 槽 `successful_boot=0`。在用户重启进入 B 槽并让其系统服务把 B 槽标为 `MarkBootSuccessful` 之前，如果新系统连续启动失败耗尽 6 次，bootloader 切回旧 A 槽（旧 A 槽 priority 仍 ≤14 且可启动）——这是**槽位自动回退窗口**。窗口的长短取决于 `tries_remaining` 初始值（`libboot_control` 默认 6，部分设备 bootloader 自己的默认值不同，写卡时核对）和 `bootloader` 何时递减。
  2. **更新回退窗口（update rollback window / Virtual A/B 合并窗口）**：对 Virtual A/B 设备，动态分区 COW 快照在 `MarkBootSuccessful` 后仍需完成 merge；合并未完成前调用旧的 OTA 或刷入另一槽位可能失败或触发 `merge_status` 错误。`IBootControl.aidl` 含快照合并状态接口；具体 `snapshot` 合并状态机不在本批归档源码内（未覆盖缺口见交接说明）。
  3. 安全上的反直觉点：若攻击者已能改写 `/misc`（如拥有块设备写权限），把非当前槽 `priority` 改高、`tries_remaining` 改大、清 `verity_corrupted` 并重算 CRC32 即可诱导 bootloader 优先尝试某槽——但**只要 AVB/Secure Boot 处于锁定态，伪造的槽位元数据仍过不了 vbmeta/镜像签名与回滚索引校验**；它绕不过密码学验证，只能造成拒绝服务（反复尝试坏槽后回退）或激活另一个已签名但存在已知漏洞的旧槽（若该槽 AVB rollback index 未被持久计数器拒绝）。

## 5. 签名验证与版本核对命令卡（静态摘录）

- 卡头（一行）：
- 服务：Android A/B OTA 包、payload 与 vbmeta 离线签名核对 ｜ 端口：不适用 ｜ 动作：验证 OTA ZIP 全文件签名、验证 `payload.bin` 元数据与数据签名、查看 vbmeta 回滚索引与公钥信息 ｜ 工具：`python3`（`check_ota_package_signature.py`）、`delta_generator`、`avbtool.py`、`openssl` ｜ 适用系统与版本：Linux x86-64（AOSP `main` 对应 commit `045a3d6a3e359633a14853a5a5e1e4f2a11cbdae` / `dc84c2552b2d4cf00d2a843cb1c091d99d0499f1`；avbtool `0008bdd99e5fb385dfdc1d94c84e065eed271fc9`）；OpenSSL 1.1.1–3.x（含 `rsautl` 命令） ｜ 前提：证书 `.x509.pem` 从可信渠道单独取得并核对指纹；脚本依赖 AOSP `releasetools/common.py` 在 `PYTHONPATH` 可用 ｜ 占位符：`<CERT_PEM>`、`<OTA_ZIP>`、`<PAYLOAD_BIN>`、`<PUBKEY_PEM>`、`<VBMETA_IMG>` ｜ 证据状态：静态摘录
`python3 check_ota_package_signature.py <CERT_PEM> <OTA_ZIP>`
条件：拿到完整 OTA zip（含 payload 或无 payload 的传统包）并要从包级与 payload 级两层验证时使用；对应 `check_ota_package_signature.py` 第 169–178 行 `main` 依次调用 `VerifyPackage` 和 `VerifyAbOtaPayload`。
作用：先查尾部 6 字节 `footer[2]==0xff and footer[3]==0xff` 和签名偏移，再用 `openssl asn1parse`/`openssl rsautl -verify -certin` 解出签名者摘要与本地 SHA-256（或证书为 SHA-1 时 SHA-1）比对；随后若 ZIP 内有 `payload.bin` 则解到临时目录调 `delta_generator` 校验。通过打印 `Whole package signature VERIFIED` 与 `Payload signatures VERIFIED` 退出码 `0`；失败触发 `assert` 或 `common.RunAndCheckOutput` 异常退出非 0。
`delta_generator --in_file=<PAYLOAD_BIN> --public_key=<PUBKEY_PEM>`
条件：已经从 OTA zip 中提取出 `payload.bin`，需要单独核对 payload 内嵌 `metadata_signature_message` 与末尾 `payload_signatures_message` 而不验证 ZIP 外壳时使用；参数名见 `check_ota_package_signature.py` 第 159–161 行 `cmd`。
作用：调用 `update_engine` 构建出的 `delta_generator` 工具做 payload 与元数据签名校验（该脚本未给 `--in_file` 传解压密码，因为是离线裸 payload 文件）；无输出错误且退出码 `0` 表示签名匹配所给公钥。注意公钥必须手工导出且来自可信渠道，不能从不验证的包里自取。
`openssl x509 -in <CERT_PEM> -pubkey -noout > <PUBKEY_PEM>`
条件：只有 AOSP `.x509.pem` 签名证书、需要先提取 DER/PEM 公钥供 `delta_generator` 或 `openssl` 使用（与脚本 `VerifyAbOtaPayload` 第 150–153 行 `common.ExtractPublicKey` 等效）时使用。
作用：只读导出 PEM 公钥；导出后应人工核对证书 SHA-256 指纹（`openssl x509 -in <CERT_PEM> -noout -fingerprint -sha256`）与发布方官方指纹一致。绝不用包里附带的未认证证书自证。
`python3 avbtool.py info_image --image <VBMETA_IMG>`
条件：需要查看 `vbmeta.img`（或链式 vbmeta 分区镜像）内记录的 `rollback_index`、`rollback_index_location`、公钥与 descriptor，而不启动设备时使用；参数已通过归档 `avbtool.py info_image --help` 实测确认。
作用：只解析镜像并打印元信息（包括 `Rollback Index` 与描述符列表），**不验证镜像是否被 bootloader 信任**，也不验证持久存储里的 `stored_rollback_index`；判断 AVB 防回滚是否生效必须结合 [OTP与熔丝.md](../Android启动链/OTP与熔丝.md) 的 `avb_slot_verify` 比较逻辑与设备持久计数器。
`openssl rsautl -verify -certin -inkey <CERT_PEM> -in <SIGNATURE_BIN> -out <RECOVERED_ASN1>`（或 OpenSSL 3 等效命令 `openssl pkeyutl -verifyrecover -certin -inkey <CERT_PEM> -pkeyopt rsa_padding_mode:pkcs1 -in <SIGNATURE_BIN> -out <RECOVERED_ASN1>`）
条件：手工核对 RSA PKCS#1 v1.5 签名解密后的 DigestInfo（对应 `VerifyPackage` 第 123–128 行流程）时使用；仅用于理解/复核签名内部结构，整包长度覆盖计算仍优先跑官方脚本。
作用：公钥操作恢复签名中的 ASN.1 摘要结构，随后与 `sha256sum` 计算出的 32 字节摘要对比；若提示 `rsautl` deprecated 是 OpenSSL 3 的正常告警，不代表签名失败。SHA-1 旧证书包不要硬套 `-sha256` 预期（脚本第 96–100 行 `CertUsesSha256` 会切回 `sha1()`）。
- 命令卡使用注意：不要给 `check_ota_package_signature.py` 加 Python `-O`（`python3 -O`）运行——脚本关键校验（footer、长度、`package_digest == digest_string`）使用 `assert`（第 75、78、81、135 行），`-O` 会把 `assert` 全部剥离，导致错误包也可能走完流程！这是静态源码审查中极关键的坑。

## 6. 检测观测与核对清单

| 信号/场景 | 日志或事件字段 | 误报边界与核对动作 | ATT&CK 映射 |
| --- | --- | --- | --- |
| `payload.bin` 元数据或数据签名失败 | `update_engine` logcat：`kDownloadMetadataSignatureError`、`kDownloadMetadataSignatureMissingError`、`Mandatory metadata signature validation failed`（`delta_performer.cc:369`）、`None of the N signatures is correct`、`Failed to verify the signature with ...` | 更新包下载不完整、HTTP 代理/缓存返回 HTML 错误页、或非强制构建下 `perform_verification=false` 也会打印前序 error 日志；需看最终 ErrorCode 与后续 `UPDATE_STATE` 是否进入 `APPLYING` | 写卡时核对（可关联 T1195 Supply Chain Compromise 或 T1552 凭据/信任材料方向，具体 ID 写卡时核对） |
| 防降级 `max_timestamp` 拒绝 | `The current OS build timestamp (...) is newer than the maximum timestamp in the manifest (...)`、`ErrorCode::kPayloadTimestampError` | 在开发测试机上 `ro.build.date.utc` 被设为异常大的自定义构建时间，会导致官方旧 OTA 被拒；不一定是攻击 | 不适用（防御拦截信号） |
| `/misc` 中 `bootloader_control` 被篡改或损坏 | logcat / dmesg：`Invalid boot control found, expected CRC-32 ... but found ... Re-initializing.`（`libboot_control.cpp:230`）、`avb` 槽位切换日志、`ro.boot.slot_suffix` 与预期不符 | 强断电恰好落在 `WriteFully` 写 `misc` 中途也可能损坏 CRC 触发重初始化；需要结合掉电记录与写块设备进程审计（`auditd` 对 `/dev/block/.../misc` 的写打开） | 写卡时核对（可关联 T1561.002 Disk Wipe / T1490 Inhibit System Recovery 或 T1542 Pre-OS Boot，写卡时核对） |
| 槽位 `tries_remaining` 耗尽自动回退 | `bootctrl` 槽信息中 `priority=15` 但 `tries_remaining=0`、`successful_boot=0`；bootloader 串口日志 slot fallback | OTA 后新系统启动崩溃（如 dm-verity 损坏置 `verity_corrupted=1`、应用启动脚本崩溃）是常见良性原因；若反复出现需检查新槽分区哈希与内核 panic | 不适用（需结合回退后分区哈希判定） |
| AVB `rollback_index` 拒绝 | 启动链错误 `AVB_SLOT_VERIFY_RESULT_ERROR_ROLLBACK_INDEX`（详见 [OTP与熔丝.md](../Android启动链/OTP与熔丝.md)） | 即使 OTA 签名合法，只要 vbmeta 内 `rollback_index` 小于持久计数器就拒绝——签名通过 ≠ 允许启动 | 写卡时核对 |

离线核对清单：① 核对 `.x509.pem` 指纹白名单；② 不加 `-O` 跑 `check_ota_package_signature.py`；③ 检查 `minor_version` 与 `InstallOperation` 类型是否匹配目标设备 `update_engine` 支持范围；④ 用 `avbtool.py info_image` 对比新旧包内 vbmeta 的 `rollback_index`（防静默降级到低安全补丁计数器）与 `max_timestamp`；⑤ 真机升级前备份槽位状态（`bootctl hal` 或 OEM 只读接口）。

## 7. 来源与许可

- **AOSP `system/update_engine`**：仓库 <https://android.googlesource.com/platform/system/update_engine>，固定 commit `dc84c2552b2d4cf00d2a843cb1c091d99d0499f1`，许可 Apache-2.0（[LICENSE](上游原文/update_engine/LICENSE) 与上游 [NOTICE](上游原文/update_engine/NOTICE)）。归档于 [上游原文/update_engine/](上游原文/update_engine/)：`update_metadata.proto`、`payload_consumer/{payload_metadata.cc,payload_verifier.cc,delta_performer.cc}`、`common/boot_control_interface.h`、`aosp/update_attempter_android.cc`。`postinstall_runner_action.cc` 第 465–476 行仅按同一 commit 链接引用（未单独复制入库）。Apache-2.0 材料独立归档，不并入自写 MIT 内容。
- **AOSP `hardware/interfaces`（bootctrl HAL）**：仓库 <https://android.googlesource.com/platform/hardware/interfaces>，固定 commit `1a56e38edc2f2f6189ef405ee1edce554e15cbc0`，许可 Apache-2.0（[LICENSE](上游原文/boot_control_hal/LICENSE)）。归档于 `上游原文/boot_control_hal/`：`boot/1.1/default/boot_control/include/private/boot_control_definition.h`、`boot/1.1/default/boot_control/libboot_control.cpp`、`boot/aidl/android/hardware/boot/IBootControl.aidl`。
- **AOSP `platform/build`（releasetools）**：仓库 <https://android.googlesource.com/platform/build>，固定 commit `045a3d6a3e359633a14853a5a5e1e4f2a11cbdae`，许可 Apache-2.0（[LICENSE](上游原文/ota_signing/LICENSE)）。归档于 [上游原文/ota_signing/tools/releasetools/](上游原文/ota_signing/tools/releasetools/)：`check_ota_package_signature.py`、`payload_signer.py`。注意 `check_ota_package_signature.py` 运行时还依赖同目录 `common.py`（未归档，执行命令卡时需在有 AOSP releasetools 环境运行，或把 `common.py` 路径加入 `PYTHONPATH`）。
- **AOSP AVB `avbtool.py`**：commit `0008bdd99e5fb385dfdc1d94c84e065eed271fc9`，文件头第 3–21 行与归档 [LICENSE](../Android启动链/上游原文/avb/LICENSE) 均为 MIT 许可（已本机核对文件头），链接 [avbtool.py](../Android启动链/上游原文/avb/avbtool.py)。
- **取得时间与适用条件**：取得/核对时间均为 **2026-12-24**。本文自写部分为 MIT；所有第三方源码均为独立归档并遵循各自原许可证（Apache-2.0 归档不并入自写 MIT 内容）。适用于授权设备 OTA 机制学习、离线升级包审计与防御核对；不用于绕过第三方设备签名校验或向他人设备推送非授权更新。
