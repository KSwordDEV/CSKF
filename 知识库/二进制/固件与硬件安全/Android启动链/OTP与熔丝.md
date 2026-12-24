# Android OTP/eFuse、解锁状态与 Anti-Rollback 机理（R-DEEP-064）

- 范围：解释 Android 启动信任链中的硬件一次性可编程熔丝（OTP/QFPROM）、高通 SECBOOT/SHK/DEBUG 熔丝位语义、SoC 唯一密钥与根密钥哈希锚定、AVB 防回滚计数器、bootloader 解锁状态判定（`is_unlocked`/`is_tampered`/`is_allow_unlock`）与不可逆风险，并给出隔离复现边界和检测核对清单。补 B-HW-03 熔丝项的机理面，衔接 [AVB与dm-verity.md](AVB与dm-verity.md) 与 [设备启动链与信任根/README.md](../设备启动链与信任根/README.md)。
- 证据状态：`静态摘录`（机理拆解均来自库内归档源码与官方 HTML 原文；涉及公开漏洞/量产机型案例的概括属于 `来源报告` 或机制推演，单独注明，未在真机执行熔丝烧写或刷机）。
- 安全边界：熔丝物理熔断（0→1 不可逆）与 bootloader 解锁（触发 userdata 擦除、持久安全属性改变）均有不可逆后果。本文不提供面向真实第三方设备的熔断写操作步骤；复现仅讨论隔离虚拟环境与离线文件核对，示例占位符一律用尖括号。

## 1. 四层概念区分（先分清「熔丝、计数器、软件标志、槽位元数据」）

| 对象 | 存储介质与物理性质 | 谁能写、何时变 | 典型攻击/失误后果 | 可逆性 |
| --- | --- | --- | --- | --- |
| QFPROM / OTP eFuse（SECBOOT、密钥哈希、调试锁等） | 芯片内一次性可编程熔丝阵列；部分位分 raw 与 ECC corrected 读空间 | 熔丝编程电压/时序满足后由安全启动代码或受控接口熔断；运行期一般只读 | 错烧根密钥哈希导致此后只接受错误密钥签名镜像（变砖）；误烧调试锁或解锁熔丝不可逆 | **物理不可逆** |
| AVB 防回滚计数器（`stored_rollback_index`） | 由 bootloader 的 `AvbOps` 回调持久化（常见实现放 eMMC/UFS RPMB 安全分区或专用持久区；具体后端由厂商实现决定） | 由 `avb_slot_verify` 的调用方在特定策略点写入；`avb_slot_verify` 自身**不写** | 计数器被抬升后，旧索引已签名镜像永久无法通过回滚检查 | 已存计数器**设计为单调不减** |
| `devinfo` / `misc` 软件标志 | `devinfo` 分区或 `misc` 分区中的普通块存储结构（如 `struct device_info`） | bootloader 在 fastboot 解锁/上锁命令流程中改写 | 解锁状态被篡改、`is_unlocked` 置真跳过验签；非 RPMB 存储抗回写能力弱于硬件 RPMB | 可被有块设备写权限的代码改写（非物理熔丝） |
| MDTP `VIRTUAL_FUSE`（仅参考实现特定测试路径） | eMMC 中 MDTP 分区参数（软件模拟的「虚拟熔丝」） | `mdtp_fs_set_param(VIRTUAL_FUSE, ...)` 一类软件参数写入 | 与真实 QFPROM 混同会误判设备是否已烧硬件防回滚熔丝 | 软件数据，可改 |

## 2. 机制与材料拆解

### 2.1 高通 SECBOOT 与熔丝位极性：`lk2nd` `mdtp_fuse.c`

上游 [上游原文/lk2nd/app/aboot/mdtp_fuse.c](上游原文/lk2nd/app/aboot/mdtp_fuse.c) 第 80–98 行给出测试态判定的具体位定义与极性：

- 常量定义：`#define SECBOOT_FUSE 0x01`、`#define SHK_FUSE 0x02`、`#define DEBUG_FUSE 0x04`。
- 关键语句摘录：注释 `/* (SECBOOT_FUSE | SHK_FUSE | DEBUG_FUSE) implies that none of the fuses are blown */`，判断条件为 `if((status_low & (SECBOOT_FUSE | SHK_FUSE | DEBUG_FUSE)) == (SECBOOT_FUSE | SHK_FUSE | DEBUG_FUSE)) { test_mode = 1; }`。
- 位极性解读：在这份代码中，三位**全为 1 被解释为「对应熔丝未熔断」**（即该安全态寄存器视图下未熔断=1、已熔断清位为 0 的读数约定），因此不能套用「所有寄存器里 1 都是开启」的直觉去反推物理位。不同 SoC 或经 SCM/TZ 返回的 `status_low` 位含义是否与裸 QFPROM 位一致，必须以对应芯片手册核对（写卡时核对）。

### 2.2 测试模式与虚拟熔丝：`is_test_mode` / `read_fuse` 分支（误报与误判核心来源）

同一文件 `mdtp_fuse.c` 第 74–80、110–170 行展示「测试模式」与「物理熔丝读取」的分流：

1. `is_test_mode()` 用 `static int test_mode_set = 0; static int test_mode = 0;` 缓存结果——**每次上电只判定一次**，后续调用直接返回缓存值，运行中安全态寄存器变化不会刷新该缓存。
2. `scm_svc_get_secure_state(&status_low, &status_high)` 返回非 0 错误时走 `else` 分支：打印 `qsee_get_secure_state returned error`，强制 `test_mode = 0`（错误分支回落到按物理熔丝模式处理，而非默认放行测试模式）。
3. `read_fuse()` 实现为 `if (is_test_mode()) return read_test_fuse(mask); else return read_QFPROM_fuse(mask);`。其中 `read_test_fuse` 调用 `read_metadata` → `mdtp_fs_get_param(VIRTUAL_FUSE)` 从 eMMC MDTP 分区读取软件模拟字节 `metadata.eFuses.mask`；而 `read_QFPROM_fuse` 才通过 `mdtp_get_target_efuse(&target_efuse)` 取得物理寄存器地址与位偏移，执行 `val = readl(target_efuse.address); *mask = (uint8_t)(val >> target_efuse.start);`。
4. `mdtp_fuse_get_enabled`（第 205–235 行）检查三组 `(enableN && !disableN)` 任一为真才认定 Firmware Lock 启用；若三组都不满足则 `*enabled = 0`。
5. 推论与边界：在测试态下，「MDTP 锁熔丝启用」反映的是 eMMC 里的虚拟参数，不能据此推断物理 QFPROM 防回滚已熔断；相反在生产态下，设备是否启用固件锁取决于目标平台 `mdtp_get_target_efuse` 对应的真实寄存器位段。这正是 B-HW-03 熔丝项必须区分「物理位、虚拟参数、软件结构字段」的源码依据。

### 2.3 QFPROM 读取的两条路径与 raw/corrected 差异

- 下游 bootloader 直读：`read_QFPROM_fuse` 直接 `readl` MMIO 地址（[mdtp_fuse.c](上游原文/lk2nd/app/aboot/mdtp_fuse.c)），前提是非安全世界对该寄存器地址有读权限。
- 主线 Linux 安全 QFPROM 走 SMC：在 [linux-qfprom/drivers/nvmem/sec-qfprom.c](上游原文/linux-qfprom/drivers/nvmem/sec-qfprom.c) 的 `sec_qfprom_reg_read` 中，内核调用 `qcom_scm_io_readl(priv->base + (reg & ~3), &read_val)`（每 4 字节对齐通过 Qualcomm SCM 接口读取一次，再取 `tmp[reg & 3]` 字节填入 `u8 *val`），失败时打印 `"Couldn't access fuse register"` 并返回 `-EINVAL`。该驱动只设置 `.reg_read = sec_qfprom_reg_read`，未注册 `.reg_write`。设备树绑定见 [qcom,sec-qfprom.yaml](上游原文/linux-qfprom/Documentation/devicetree/bindings/nvmem/qcom,sec-qfprom.yaml)，`compatible` 要求包含 `qcom,sec-qfprom`（示例 `"qcom,qdu1000-sec-qfprom", "qcom,sec-qfprom"`）。
- 通用 QFPROM 的 raw 与 ECC corrected：在 [linux-qfprom/drivers/nvmem/qfprom.c](上游原文/linux-qfprom/drivers/nvmem/qfprom.c) 中，`struct qfprom_priv` 同时持有 `qfpraw` 与 `qfpcorrected` 两个 iomem 基址，`probe` 注释写明 `The corrected section is always provided`；`qfprom_reg_read` 默认从 `qfpcorrected` 读，只有模块参数 `read_raw_data`（`MODULE_PARM_DESC(read_raw_data, "Read raw instead of corrected data")`）开启且 `qfpraw` 非空时才改读 raw 区。
- 检测核对含义：同一位 fuse 在 ECC 校正读（corrected）与原始读（raw）下数值可能不同，跨工具对比熔丝读数前必须先确认读的是哪个地址空间与接口（直读 MMIO 还是 SCM SMC），否则会把编码差异误报为熔丝被篡改。

### 2.4 熔丝写入路径与不可逆边界

`qfprom.c` 中存在 `qfprom_reg_write`：日志 `"Writing to raw qfprom region : %#010x of size: %zu\n"`，随后循环执行 `writel(value[i], priv->qfpraw + reg + (i * 4));`，并在 probe 末尾挂到 `econfig.reg_write = qfprom_reg_write`（nvmem 配置）。这说明：

- 通用 QFPROM nvmem provider 具备向 raw 地址空间执行 `writel` 的内核写接口（最终能否物理熔断还取决于 QFPROM 控制器是否要求额外编程脉冲/电压、电源状态及 TZ 权限门控；本文归档代码未展开控制器专用编程时序）。
- 安全 QFPROM 驱动（`sec-qfprom.c`）未注册 `.reg_write`，用户态普通 nvmem 写路径在安全 QFPROM 上不可用，但不排除 bootloader/TZ 内部另有编程接口。
- 不可逆风险定性（机制推演 + 公开硬件常识，标 `来源报告` 级常识说明）：OTP 熔丝一旦熔断无法恢复。若熔断的是 OEM 根公钥哈希（Root Key Hash）熔丝，此后只有哈希匹配的私钥签名镜像可通过硬件根验证；烧错公钥哈希或提前烧 SECBOOT/永久锁定位会导致设备永久拒绝官方或自研镜像，常规 fastboot 重刷无法修复。因此本文只收录离线阅读与只读观察，不提供真机熔断命令。

### 2.5 SoC 唯一密钥与根公钥哈希锚定

「SoC 唯一密钥」需拆成三个不同概念，避免文献混用：

1. **芯片唯一标识（UID/Serial Number）**：出厂写入 QFPROM 的一串只读编号，用于设备追踪或派生标识，本身**不等于秘密密钥**；公开可读性取决于 QFPROM 区域访问权限。
2. **硬件绑定的秘密派生密钥（chip-unique secret key）**：由熔丝中的秘密值（如 SHK —— Secure Hardware Key，见 `mdtp_fuse.c` 的 `SHK_FUSE` 位）结合芯片唯一信息派生或导出，常用于 RPMB 密钥派生、加密或安全存储绑定。其具体派生 KDF 位于芯片闭源 PBL/TrustZone 固件内，本文归档源码未包含该算法，**不得编造具体 KDF 或熔丝字偏移**（写卡时按 SoC 文档核对）。
3. **根公钥哈希锚定（Root Public Key Hash / SECBOOT 公钥校验）**：高通 SECBOOT 链路由 PBL 用熔断在 QFPROM 中的根公钥摘要校验后续可引导镜像签名；Android AVB 层则在软件侧再做 vbmeta 公钥与期望密钥比对。对应源码见 [avb/libavb/avb_slot_verify.c](上游原文/avb/libavb/avb_slot_verify.c) 第 972–979 行附近：公钥校验失败时置 `ret = AVB_SLOT_VERIFY_RESULT_ERROR_PUBLIC_KEY_REJECTED;`，并仅在 `allow_verification_error` 为假时 `goto out` 终止。

物理熔丝层（SECBOOT）校验的是「镜像是否由熔断锚定的密钥签发」，而 AVB 软件层校验的是「vbmeta/分区签名与期望公钥、回滚索引是否匹配」；解锁 `device.is_unlocked` 只能改变软件层行为，**不能擦除物理 QFPROM 中已熔断的根哈希或 SECBOOT 位**。

### 2.6 `devinfo` 解锁结构、验签跳过与篡改熔丝

[lk2nd/app/aboot/devinfo.h](上游原文/lk2nd/app/aboot/devinfo.h) 定义了持久化的 `struct device_info`：

- 头部魔数：`#define DEVICE_MAGIC "ANDROID-BOOT!"`、`DEVICE_MAGIC_SIZE 13`；解锁枚举 `enum unlock_type { UNLOCK = 0, UNLOCK_CRITICAL, };`。
- 关键字段：`bool is_unlocked; bool is_tampered; bool is_unlock_critical; bool charger_screen_enabled; ... bool verity_mode; uint64_t rollback_index[MAX_VB_PARTITIONS]; uint32_t user_public_key_length; uint8_t user_public_key[MAX_USER_KEY_SIZE];`（`MAX_VB_PARTITIONS` 为 32，`MAX_USER_KEY_SIZE` 为 2048）。
- 其中 `rollback_index[32]` 是这份下游 `devinfo` 结构中的软件存储字段，而 AVB `libavb` 的 `read_rollback_index(rollback_index_location)` 是抽象回调；具体厂商 bootloader 如何把 `rollback_index_location` 映射到 `devinfo` 数组、RPMB 或熔断计数器，本文未归档对应映射函数，写卡时按目标固件核对。

解锁态下的启动行为见 [lk2nd/app/aboot/aboot.c](上游原文/lk2nd/app/aboot/aboot.c)：

- 第 1551–1556 行：`/* Check if device unlock */ if(device.is_unlocked)` 分支打印 `boot_verify_send_event(DEV_UNLOCK);` 与 `dprintf(CRITICAL, "Device is unlocked! Skipping verification...\n");` 并跳过常规镜像验证；第 1885–1886 行注释 `if device is unlocked skip reading signature`（条件 `(!device.is_unlocked)` 才读签名）。
- 第 2007 行附近：屏幕/串口输出 `"Your device has been unlocked and can't be trusted.\nWait for 5 seconds before proceeding\n"`——对应 Android 解锁后橙色状态警告界面。
- 第 1493–1494、5668–5669 行：编译宏 `TZ_TAMPER_FUSE` 开启时调用 `set_tamper_fuse_cmd(HLOS_IMG_TAMPER_FUSE)`，把解锁/篡改事件上报给安全世界（HLOS 镜像篡改熔丝通知）；注意 `set_tamper_fuse_cmd` 的具体实现是否熔断物理位取决于编译配置与平台实现，仅凭函数名不能断言已物理熔断（需按 SoC 实现核对）。
- AVB 参考库侧的解锁处理见 [avb/libavb/avb_slot_verify.c](上游原文/avb/libavb/avb_slot_verify.c)：`avb_slot_verify` 第 1497–1498 行 `bool allow_verification_error = (flags & AVB_SLOT_VERIFY_FLAGS_ALLOW_VERIFICATION_ERROR);`（即由调用方传入 flag，不是库内自行把 unlocked 等同于允许错误）；第 234–249 行 `read_persistent_digest` 先调用 `ops->read_is_device_unlocked`，若 `is_device_unlocked` 为真则打印 `"Digest does not exist, device unlocked so not initializing digest."` 并返回 `AVB_SLOT_VERIFY_RESULT_ERROR_VERIFICATION`（而不是把新 digest 持久化）。
- 命令行暴露给内核的锁状态：姊妹条目归档的 [上游原文/AOSP-AVB/libavb/avb_cmdline.c](上游原文/AOSP-AVB/libavb/avb_cmdline.c) 第 285–297 行调用 `ops->read_is_device_unlocked` 后设置内核命令行参数 `"androidboot.vbmeta.device_state"` 为 `"unlocked"` 或 `"locked"`。这就是用户态读取 `/proc/cmdline` 中 `androidboot.vbmeta.device_state` 判断 AVB 锁状态的源码出处。

### 2.7 解锁许可、FRP 参考桩与恢复出厂数据擦除

`aboot.c` 中解锁命令链路与不可逆后果（静态摘录，附防误读边界）：

- 解锁许可位持久化：第 288 行 `static bool is_allow_unlock = 0;` 默认禁止；第 2659–2696 行 `read_allow_oem_unlock` 从持久块读出数据，注释 `/*is_allow_unlock is a bool value stored at the LSB of last byte*/`，赋值为 `is_allow_unlock = buf[blocksize-1] & 0x01;`（块最后一个字节的最低位，即 OEM unlocking 开关对应的持久标志）。第 2700–2734 行 `write_allow_oem_unlock` 将其写回。
- 命令执行与数据擦除：第 4884–4887 行 `cmd_oem_unlock` 直接 `set_device_unlock(UNLOCK, TRUE)`；第 4889–4911 行 `cmd_oem_unlock_go` 检查 `if(!device.is_unlocked)` 与 `if(!is_allow_unlock) { fastboot_fail("oem unlock is not allowed"); return; }`，随后执行 `set_device_unlock_value(UNLOCK, TRUE)`，向 `misc` 分区写入 `snprintf(msg.recovery, sizeof(msg.recovery), "recovery\n--wipe_data"); write_misc(0, &msg, sizeof(msg));`，最后 `reboot_device(RECOVERY_MODE)` 触发 recovery 擦除 userdata（`fastboot flashing unlock` 的现代命令分发在 `fastboot.c` 命令表中转发到上述处理逻辑）。
- FRP（Factory Reset Protection）参考桩：第 4914–4934 行 `aboot_frp_unlock` 注释明写 `Authentication method not implemented. OEM to implement...`，真正调用 `oem_specific_auth_mthd()` 的代码被 `#if 0 ... #endif` 包死，因此 `authentication_success` 恒为 `false`、返回 `1`。**边界说明**：这是 lk2nd 开源参考代码中的占位实现，只能证明「该公开参考代码未实现 FRP 认证」，不能据此推断任何市售机型的 FRP 形同虚设；量产机的 OEM 私有实现闭源（误报边界，须区分静态摘录与真机来源报告）。
- 官方契约对照：库内官方文档 [上游原文/android-docs/locking_unlocking.html](上游原文/android-docs/locking_unlocking.html) 说明现代 Android 要求解锁时清除用户数据（防止绕过用户数据保护）、区分普通解锁（`flashing unlock`）与关键分区解锁（`flashing lock_critical`）、通过 `flashing get_unlock_ability` 查询解锁许可，并描述自定义根信任（`avb_custom_key` / `user_public_key`）锁定模式。设备一旦解锁，引导链的信任模型从「厂商签名独占」变为「不强制验签或信任用户注入密钥」，且重新上锁（relock）到与当前固件签名不匹配的镜像会导致无法启动。

### 2.8 AVB 防回滚计数器比较与「何时递增」契约

[avb/libavb/avb_slot_verify.c](上游原文/avb/libavb/avb_slot_verify.c) 第 983–1003 行是 AVB 回滚检查的核心静态摘录：

```c
/* Check rollback index. */
io_ret = ops->read_rollback_index(
    ops, rollback_index_location_to_use, &stored_rollback_index);
/* 省略 OOM / IO 错误分支：失败分别返回 OOM 或 AVB_SLOT_VERIFY_RESULT_ERROR_IO */
if (vbmeta_header.rollback_index < stored_rollback_index) {
  avb_error(
      full_partition_name,
      ": Image rollback index is less than the stored rollback index.\n");
  ret = AVB_SLOT_VERIFY_RESULT_ERROR_ROLLBACK_INDEX;
  if (!allow_verification_error) {
    goto out;
  }
}
```

配套契约与工具链：

1. **只比不写**：[avb/libavb/avb_slot_verify.h](上游原文/avb/libavb/avb_slot_verify.h) 文档注释明确写出：`Note that avb_slot_verify() will NEVER modify stored_rollback_index[n] locations e.g. it will never use the write_rollback_index() AvbOps operation. Instead it is the job of the caller of avb_slot_verify() to do this based on e.g. A/B policy and other factors. See libavb_ab/avb_ab_flow.c for an example of how to do this.`（`libavb_ab/` 源码未在本目录复制，机制以头文件契约为准。）
2. **为什么不在验签时立即递增**：若 OTA 刚写入新槽、第一次重启就烧高回滚计数器，而新系统随后因非镜像原因启动失败需要回退旧槽，计数器会把原本合法的旧槽一并判死。把写入放到调用方策略点（如确认新系统成功启动后）正是「回滚窗口」存在的原因；窗口越依赖 `devinfo`/普通 `misc` 等非硬件单调存储，被降级固件配合写块权限重放就越需要注意（窗口长度与 RPMB 实现均为厂商策略，写卡时核对）。
3. **索引位置映射**：`rollback_index_location == 0` 表示主 vbmeta（`avb_slot_verify.c:632-640` `is_main_vbmeta` 判断处还受 `AVB_SLOT_VERIFY_FLAGS_NO_VBMETA_PARTITION` 影响），链式分区通过 descriptor 指定各自的 `rollback_index_location`，每个位置对应独立的已存单调计数器。
4. **制作含指定回滚索引的测试 vbmeta**：离线打包参数见 [avb/avbtool.py](上游原文/avb/avbtool.py) 第 5118 行 `--rollback_index`（默认与取值范围见该处 `add_argument`）与第 5122 行 `--rollback_index_location`，以及第 5753 行 `make_vbmeta_image` 子命令参数。静态查看已有测试 vbmeta 的头部字段（只读）可用 `python3 avbtool.py info_image --image <VBMETA_BIN>`（源码内 `info_image` 输出 header 与 `RollbackIndex` 字段，写卡时按部署版本核对子命令名）。

## 3. 案例复现边界与公开报告边界（`来源报告` 部分）

- 本机未执行任何真机操作：以下案例类型均标 `来源报告`（公开安全研究、OEM 支持文档与 Android 安全公告中反复报道的通用模式），不作为某型号实测结论；具体 CVE 与机型对应关系需另行核对原始公告（写卡时核对）：
  - **降级被防回滚拦截**：设备在厂商 OTA 中抬升了 `rollback_index` 后，通过 fastboot/下载模式刷入索引更低的旧版已签名 bootloader 或 boot 镜像，bootloader 报 `ERROR_ROLLBACK_INDEX` / `Image rollback index is less than the stored rollback index` 并拒绝启动。此类「旧版已签名包」即使密码学签名完全正确也会被单调计数器拦截——**验签通过不等于防回滚通过**。
  - **解锁与重新上锁变砖**：先解锁刷入第三方或自签镜像，再执行 relock（上锁）时 bootloader 回到强制验签且只信任 OEM 公钥，导致设备反复进入 fastboot 或死机；若 OEM 强制校验防回滚索引，跨分支/跨版本重锁风险更高。
  - **熔丝烧错永久变砖（工程样片/产线误配场景）**：公开产测与芯片手册报告反复强调 QFPROM 烧写顺序与电压限制；本文不展开具体烧写命令，只把「不可逆」作为产线双人复核与离线镜像验签的理由。
- 隔离环境安全复现设计（仅 QEMU/虚拟块存储或 RAM 模拟 `AvbOps`，不接触物理 eFuse）：
  1. 自建 RSA 测试密钥对（私钥只存隔离目录，不进知识库），用离线 Python 环境或已授权 Linux VM 运行库内 [avb/avbtool.py](上游原文/avb/avbtool.py) 的 `make_vbmeta_image --key <KEY_PEM> --algorithm SHA256_RSA2048 --rollback_index <N> --rollback_index_location 0` 分别生成 `N=1` 与 `N=2` 两份测试 vbmeta。
  2. 在模拟器或自写的 Python/C 宿主测试桩里实现 `AvbOps`（`read_from_partition` 从文件读、`read_rollback_index`/`write_rollback_index` 映射到宿主测试目录的计数器文件、`read_is_device_unlocked` 分别模拟返回 `true`/`false`），验证 `stored_rollback_index=2` 时 `N=1` 返回 `AVB_SLOT_VERIFY_RESULT_ERROR_ROLLBACK_INDEX`，解锁且显式传 `AVB_SLOT_VERIFY_FLAGS_ALLOW_VERIFICATION_ERROR` 时库层允许继续返回槽位数据。
  3. 边界：RAM/宿主文件模拟的 `write_rollback_index` 不具备硬件单调性；要验证 RPMB 抗回写必须在支持 RPMB 模拟（如带安全存储模拟的 QEMU/OP-TEE 测试环境）或专用硬件靶机上另行设计，且结果仍不能外推为物理 QFPROM 位行为。

## 4. 检测观测与核对清单

| 观测点 | 信号 / 日志 / 字段 | 判定含义 | 误报与漏报边界 | ATT&CK ID |
| --- | --- | --- | --- | --- |
| 内核启动命令行 | `/proc/cmdline` 中 `androidboot.vbmeta.device_state=unlocked` / `locked`（源码 `avb_cmdline.c:285-297`） | AVB 层报告的锁状态 | 厂商未走标准 `avb_cmdline` 或被补丁覆盖时字段可能缺失；只反映本次启动软件层状态，不证明物理熔丝位状态 | 写卡时核对 |
| 内核属性与 verity 状态 | `ro.boot.verifiedbootstate`（orange/green/yellow/red）、`ro.boot.flash.locked`、`ro.boot.veritymode`（平台相关，写卡时核对） | orange/解锁状态暴露引导信任降级 | 模拟器或工程 build 属性可能与量产语义不同 | 写卡时核对 |
| Bootloader 串口 / UART / last_kmsg | `"Device is unlocked! Skipping verification"`（`aboot.c:1556`）、`"Image rollback index is less than the stored rollback index"`（`avb_slot_verify.c:997`）、结果码字符串 `"ERROR_ROLLBACK_INDEX"`（`avb_slot_verify.c:1820`） | 直接证明发生了跳过验签或回滚索引拦截事件 | 串口日志可能被关断或覆盖；不同厂商下游分支字符串措辞有改动，建议同时匹配 `RollbackIndex`/`rollback_index` 子串 | 写卡时核对 |
| fastboot 只读查询 | `fastboot getvar unlocked`、`fastboot getvar secure`、`fastboot oem device-info`（返回 `Device unlocked:`、`Device tampered:` 等，对应 `aboot.c` `cmd_oem_devinfo`） | 引导模式下的锁与篡改标志 | 各 OEM fastboot 变量名不一致；`getvar` 失败 rc≠0 只说明命令未实现，不等于 locked | 写卡时核对 |
| 持久块/槽位元数据离线比对 | `devinfo` 魔数 `ANDROID-BOOT!`、`is_unlocked`、`is_tampered`、`rollback_index` 数组与 vbmeta `RollbackIndex`（离线 `info_image`） | 取证镜像中直接核对结构字段与回滚索引差值 | `device_info` 结构体版本与对齐随厂商变化，按偏移硬解前先校验魔数与大小；非 RPMB 存储可能被篡改后重新计算 CRC | 写卡时核对 |
| 物理熔丝只读核对 | nvmem 只读接口或厂商产测/诊断命令（具体节点名按 DT compatible `qcom,sec-qfprom` 等核对） | 核对 SECBOOT/根密钥哈希是否熔断 | `read_raw_data` 模块参数导致 raw 与 corrected 读值不同；测试模式虚拟 fuse 与物理 QFPROM 混淆 | 写卡时核对 |

核对清单（写规则或现场排查前逐项确认）：

- [ ] 明确观测的是物理 QFPROM、RPMB/持久计数器还是 `devinfo`/`misc` 软件字段，不跨层等价替代。
- [ ] 明确位极性：同一寄存器里 `1` 可能代表「未熔断」（见 `mdtp_fuse.c` 对 `SECBOOT_FUSE` 的判断），必须按目标 SoC 手册换算。
- [ ] 区分「解锁态允许 `allow_verification_error`」与「锁态拒绝错误」：前者是显式 flag 与策略共同决定，看到 unlocked 但验签失败计数仍记录并不矛盾。
- [ ] 区分「防回滚拒绝」与「签名公钥不匹配」：前者是 `vbmeta.rollback_index < stored_rollback_index`，后者是 `ERROR_PUBLIC_KEY_REJECTED` / 验签失败，二者处置流程不同。

## 5. 来源与许可

本正文（含概念分层表、检测清单与隔离复现设计）为项目补写，采用 MIT 许可；`devinfo`/`lk2nd`/`avb`/Linux 上游代码按各自原许可独立归档，**不并入自写 MIT 内容**，均未在本批执行编译或真机刷写。

- 来源 1：lk2nd（`msm8916-mainline/lk2nd`），<https://github.com/msm8916-mainline/lk2nd>，库内 [上游原文/lk2nd/](上游原文/lk2nd/LICENSE)（源文件列表见 [上游原文/README.md](上游原文/README.md) 补充来源 A）；版本 commit `de1b35f4bf19b2ea47339fa30e2fd54ca4d0cfca`；取得 2026-12-24；许可：根 `LICENSE` MIT，`app/aboot/` 源文件头 Linux Foundation BSD 3-Clause；适用条件：反映下游参考实现，非特定量产机型私有 XBL/ABL；证据状态：`静态摘录`。
- 来源 2：AOSP `platform/external/avb`，<https://android.googlesource.com/platform/external/avb>，库内 [上游原文/avb/](上游原文/avb/libavb/avb_slot_verify.c)（`avbtool.py`、`avb_slot_verify.h` 同目录）及同提交姊妹归档 [上游原文/AOSP-AVB/libavb/avb_cmdline.c](上游原文/AOSP-AVB/libavb/avb_cmdline.c)；版本 commit `0008bdd99e5fb385dfdc1d94c84e065eed271fc9`；取得 2026-12-24；许可：MIT 式许可（`avb/LICENSE`，仓库 `LICENSE` 另含 Apache-2.0/BSD 条款说明，逐文件以其文件头为准）；适用条件：参考实现不含具体厂商 `AvbOps` 持久化后端与闭源 PBL KDF；证据状态：`静态摘录`。
- 来源 3：Linux 主线 `torvalds/linux` QFPROM 驱动与绑定文档，<https://github.com/torvalds/linux>，库内 [上游原文/linux-qfprom/drivers/nvmem/qfprom.c](上游原文/linux-qfprom/drivers/nvmem/qfprom.c)（`sec-qfprom.c` 与 `qcom,sec-qfprom.yaml` 同项目目录）；版本 commit `19ccdec18fd37b0d8444f1eccf231f2e344450a2`；取得 2026-12-24；许可：GPL-2.0-only（`linux-qfprom/COPYING`）；适用条件：通用/安全 QFPROM 驱动代码，物理熔断还受硬件编程电压/时序约束，本文只引用读取与写接口存在性；证据状态：`静态摘录`。
- 来源 4：Android Source 官方文档，Bootloader locking and unlocking（`https://source.android.com/docs/core/architecture/bootloader/locking_unlocking`）与站点许可页（`https://source.android.com/license`），库内 HTML [上游原文/android-docs/locking_unlocking.html](上游原文/android-docs/locking_unlocking.html) 与 [上游原文/android-docs/license.html](上游原文/android-docs/license.html)；取得 2026-12-24；许可：CC BY 4.0（代码示例按 AOSP 源码头许可，通常 Apache-2.0）；适用条件：通用 bootloader 解锁契约，具体 OEM 命令与默认开关以厂商为准；证据状态：`静态摘录`（官方网页原文核对）。
- 来源 5：案例类型概括（回滚拒绝、解锁后重锁变砖、产线熔丝误烧风险）属于公开安全报告与硬件设计常识归纳，证据状态 `来源报告`；具体 CVE/机型/固件版本对应关系未在本批逐案核验，未伪造型号或 commit。
- 校验：上游文件完整性清单见 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)（SHA-256，2026-12-24 生成并复核一致）。
