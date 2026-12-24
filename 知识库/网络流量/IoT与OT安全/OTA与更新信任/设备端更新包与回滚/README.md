# 设备端 OTA 更新包与回滚机制（R-DEEP-014）

## 1. 标题与范围

拆解三类设备端 OTA 更新包的验签、槽切换与回滚状态机：MCUboot v2.1.0 的 swap/rollback、RAUC v1.11 的 bundle 与 slot 标记、SWUpdate 2025.05 的 `sw-description` 签名与 `ustate` 持久化。面向签名失败、版本单调性破坏与回滚计数异常的检测字段设计，衔接 [设备启动链与信任根](../../../../二进制/固件与硬件安全/设备启动链与信任根/README.md)（R-DEEP-001，补 R-HW-13 与 B-HW-06）的启动信任根，但不重复其 U-Boot FIT / TF-A 内容。

- 上游原文与许可、固定提交见 [上游原文/README.md](上游原文/README.md)，逐文件 SHA-256 见 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。下文行号均指 `上游原文/<项目>/` 内对应原仓库路径的行号。
- 证据状态：**静态摘录**。只读固定版本源码与文档，未编译、未生成测试密钥、未启动隔离测试镜像，也未采集真实设备启动或更新日志。
- 安全边界：仅用于自建隔离测试镜像与一次性测试密钥；禁止对第三方设备刷入测试包、篡改槽状态或触发防回滚擦除。分发元数据侧见 [Uptane与TUF分发元数据.md](../Uptane与TUF分发元数据.md)。

## 2. 机制与材料拆解

### 2.1 MCUboot v2.1.0：镜像验证、版本单调性与 swap 状态

`bootutil_img_validate()` 在 [image_validate.c](上游原文/MCUboot-v2.1.0/boot/bootutil/src/image_validate.c) 第 381–520 行先算镜像哈希，再遍历 TLV：

- 第 415–433 行调用 `bootutil_img_hash()` 计算哈希，并检查 `it.tlv_end > bootutil_max_image_size(fap)` 以防越界。
- 第 468–485 行要求 `EXPECTED_HASH_TLV` 必须存在且长度等于 `sizeof(hash)`，否则 `goto out`。
- 第 447–466 行在 `ALLOW_ROGUE_TLVS` 未定义时限制非保护 TLV 只能出现在 `allowed_unprot_tlvs` 白名单内。
- 第 514–519 行对越界或未知 `key_id` 的签名直接忽略。

签名失败意味着该 secondary 槽镜像不会获得升级资格。

[loader.c](上游原文/MCUboot-v2.1.0/boot/bootutil/src/loader.c) 第 1137–1159 行 `boot_validated_swap_type()` 体现「先验签再决定 swap」：

> `swap_type = boot_swap_type_multi(BOOT_CURR_IMG(state));`
> `if (BOOT_IS_UPGRADE(swap_type)) { FIH_CALL(boot_validate_slot, fih_rc, state, BOOT_SECONDARY_SLOT, bs); ... if (FIH_EQ(fih_rc, FIH_NO_BOOTABLE_IMAGE)) swap_type = BOOT_SWAP_TYPE_NONE; else swap_type = BOOT_SWAP_TYPE_FAIL; }`

版本单调性由 [loader.c](上游原文/MCUboot-v2.1.0/boot/bootutil/src/loader.c) 第 254–289 行 `boot_version_cmp()` 按 `iv_major`、`iv_minor`、`iv_revision` 逐级比较，仅当编译时定义 `MCUBOOT_VERSION_CMP_USE_BUILD_NUMBER` 才比较 `iv_build_num`。

第 2035–2076 行 `check_downgrade_prevention()` 在 `MCUBOOT_DOWNGRADE_PREVENTION` 下有两种判据：

- 定义 `MCUBOOT_DOWNGRADE_PREVENTION_SECURITY_COUNTER` 时，比较 `bootutil_get_img_security_cnt()` 得到的槽 0 与槽 1 安全计数器（第 2042–2058 行）。
- 否则调用 `boot_version_cmp()` 比较 secondary 与 primary 版本（第 2059–2062 行）。

若 `rc < 0`，第 2065–2067 行输出 `Image %d in slot 1 erased due to downgrade prevention` 并擦除 secondary 槽整片区域。

交换进行中的中断恢复依赖 trailer 状态：[bootutil_misc.c](上游原文/MCUboot-v2.1.0/boot/bootutil/src/bootutil_misc.c) 第 99–168 行 `boot_trailer_sz()`、`boot_find_status()`、`boot_status_off()` 定义状态尾区偏移，[swap_move.c](上游原文/MCUboot-v2.1.0/boot/bootutil/src/swap_move.c) 实现 `MCUBOOT_SWAP_USING_MOVE` 的分扇区搬移；[design.md](上游原文/MCUboot-v2.1.0/docs/design.md) 第 177–277 行对照 swap-using-scratch（scratch 至少容纳最大扇区）、swap-using-move（在 primary 槽多用一个扇区）与 overwrite-only。第 352–358 行说明 boot swap types 决定是否需要 swap。因此「测试升级未确认而反复回到旧槽」既可能是正常回滚，也可能是中断 swap 的恢复路径，需结合状态尾区与确认动作区分。

### 2.2 RAUC v1.11：bundle 验签与 slot 尝试计数

[check_bundle()](上游原文/RAUC-v1.11/src/bundle.c) 第 1872–1893 行是安装前验签入口：

- `verify = !(params & CHECK_BUNDLE_NO_VERIFY)`（第 1876 行）。
- 若 `verify` 为真而 `keyring_path` 与 `keyring_directory` 均为空，第 1890 行报 `No keyring file or directory provided` 并中止。
- 第 1897–1942 行处理远程 URI：`ENABLE_STREAMING` 时经 NBD 流式加载，否则下载到临时目录 `download.raucb`，且受 `max_bundle_download_size` 限制。

slot 回滚计数集中在 [bootchooser.c](上游原文/RAUC-v1.11/src/bootchooser.c)：第 17–24 行给出 barebox 默认 `BAREBOX_STATE_DEFAULT_ATTEMPTS 3` 与 `UBOOT_DEFAULT_ATTEMPTS 3`；第 86–88 行读写 `bootstate.<bootname>.priority` 与 `bootstate.<bootname>.remaining_attempts`；第 212–229 行 `barebox_set_state()` 在标记 bad 时把 `attempts = 0` 并把 priority 置 0，第 281–294 行把「priority > 0 且 remaining_attempts > 0」判为 good。第 1663–1742 行 `r_boot_get_state`/`r_boot_set_state` 按 `system_bootloader` 分派 barebox、grub、uboot、efi、custom（以及仅写操作支持的 noop）。[mark.c](上游原文/RAUC-v1.11/src/mark.c) 第 8–70 行 `get_slot_by_identifier()` 解析 `booted`、`other` 或 `<sclass>.<name>`，失败时报 `Did not find booted slot`；[basic.rst](上游原文/RAUC-v1.11/docs/basic.rst) 第 279–280 行给出 `status mark-good` 与 `status mark-bad` 两个状态标记命令。

由此可得回滚计数语义：新槽安装后以有限 `remaining_attempts` 启动，未 `mark-good` 而耗尽次数即被判 bad 并回退到另一槽；反复 `mark-bad` 或 priority 被清零都指向启动失败/回滚。

### 2.3 SWUpdate 2025.05：`sw-description` 签名+哈希与 `ustate`

[signed_images.rst](上游原文/SWUpdate-2025.05/doc/source/signed_images.rst) 第 19–45 行逐项比较三种做法：整包签名要等全包加载后才能验证，断电可能残留未验证片段；仅签子镜像无法阻止把不同版本的已签名子镜像混搭；第 41–45 行给出最终方案——签名 `sw-description` 并在其中保存每个子镜像的哈希，由描述文件把「来源可信」与「镜像属于该发布」绑定。第 50–59 行列出 RSA、CMS、GPG 三种算法，RSA/CMS 密钥或证书通过 `-k` 传入。

状态持久化见 [state.h](上游原文/SWUpdate-2025.05/include/state.h) 第 11–36 行：

- `STATE_KEY` 默认取编译配置 `CONFIG_UPDATE_STATE_BOOTLOADER`（未配置时为 `"none"`）。
- `update_state_t` 用字符编码 `'0'`=`STATE_OK`、`'1'`=`STATE_INSTALLED`、`'2'`=`STATE_TESTING`、`'3'`=`STATE_FAILED`、`'4'`=`STATE_NOT_AVAILABLE`、`'5'`=`STATE_ERROR`、`'6'`=`STATE_WAIT`、`'7'`=`STATE_IN_PROGRESS`。

[state.c](上游原文/SWUpdate-2025.05/core/state.c) 第 33–95 行 `do_save_state()` 校验取值在 `STATE_OK..STATE_LAST` 后调用 `bootloader_env_set(key, value)`；`read_state()` 经 `bootloader_env_get(key)` 读取并在键缺失时记 `Key '%s' not found in Bootloader's environment.`。

[bootloader_interface.rst](上游原文/SWUpdate-2025.05/doc/source/bootloader_interface.rst) 第 11–66 行列出 U-Boot、GRUB、EFI Boot Guard 与 RAM 假后端，并要求实现 `env_get`/`env_set`/`env_unset`/`apply_list` 后调用 `register_bootloader()`。安装主流程见 [installer.c](上游原文/SWUpdate-2025.05/core/installer.c) 第 278–491 行 `install_single_image()`、`install_images()` 与 `run_prepost_scripts()`。

## 3. 检测观测与核对清单

| 观测面 | 信号与字段 | 误报边界 |
| --- | --- | --- |
| MCUboot 签名失败 | `bootutil_img_validate()` 失败；`boot_validated_swap_type()` 返回 `BOOT_SWAP_TYPE_FAIL` 或 `BOOT_SWAP_TYPE_NONE`；TLV 哈希长度不等、未知 `key_id`、非保护 TLV 越权 | 故意擦除 secondary 槽进行恢复、开发板关闭验签编译选项时失败属预期 |
| MCUboot 版本单调性 | `boot_version_cmp()` 结果 < 0；日志 `Image %d in slot 1 erased due to downgrade prevention`；安全计数器 `security_counter[0] > security_counter[1]` | 恢复出厂镜像、合法降级窗口需与发布单核对；未启用 `MCUBOOT_DOWNGRADE_PREVENTION` 时无该日志 |
| MCUboot 回滚与中断 swap | `swap` 状态尾区 `boot_status_off()`/`boot_find_status()` 指示未完成搬移，且多次重启后仍回到原 primary 槽 | 正常断电恢复会完成一次 partial swap；需按重启次数与确认标记区分 |
| RAUC bundle 验签 | `No keyring file or directory provided`；`check_bundle()` 中止；远程 URI 下载超 `max_bundle_download_size` | 离线调试用 `--no-verify` 或 keyring 未部署的测试台会触发，属配置错误而非攻击 |
| RAUC slot 与回滚计数 | `bootstate.<bootname>.remaining_attempts` 递减至 0、`priority` 归零；`status mark-bad` 频次；`Did not find booted slot` | 计划内回滚演练、bootloader 环境变量被人工清空会产生同类状态 |
| SWUpdate 描述与状态 | `sw-description` 验签失败、子镜像哈希不匹配；`ustate` 在 `'2'`(testing)/`'3'`(failed)/`'5'`(error) 间反复或长期停留；`Key '%s' not found in Bootloader's environment.` | 首次部署未配置 `CONFIG_UPDATE_STATE_BOOTLOADER` 时键缺失属配置问题；测试后未 `mark-good` 会短暂停留 testing |

### 3.1 隔离测试镜像核对流程（未执行）

1. 准备一次性自签密钥与回环/私网地址，占位符统一写作 `<TEST_IMAGE>`、`<KEYRING>`、`<SLOT>`、`<STATE_KEY>`；不得使用真实产品签名密钥或真实设备证书。
2. 为每次运行建立只读取证基点：记录镜像版本、槽配置、bootloader 后端与状态键名（MCUboot trailer 槽布局、RAUC `bootstate.<bootname>.*`、SWUpdate `ustate`）。
3. 分别构造「错误签名」「版本低于当前槽」「安装后不确认导致回滚计数耗尽」三类输入，逐项记录上述表格中的对应字段变化。
4. 导出状态后用 `Get-FileHash`/`sha256sum` 与基镜像比对，确认覆盖层未污染只读基镜像；崩溃或回滚日志仅保存在隔离实验台，不并入正式库。
- 日志来源口径：MCUboot 的 `BOOT_LOG_INF` 需串口或共享内存（见 `boot_record.c`）采集；RAUC 经 D-Bus/systemd journal；SWUpdate 经 syslog 与 IPC 进度接口。具体日志器字段名与 Suricata/YARA 规则写卡时核对。
- ATT&CK ID：写卡时核对（本页只给机制与字段，不强行映射 technique ID）。

## 4. 来源与许可

- 来源 1：mcu-tools/mcu-boot（仓库 `mcu-tools/mcuboot`，<https://github.com/mcu-tools/mcuboot>），库内 [上游原文/MCUboot-v2.1.0/](上游原文/MCUboot-v2.1.0/)；版本 tag `v2.1.0`，提交 `9c99326b9756dbcc35b524636d99ed5f3e6cb29b`；取得 2026-12-24；许可 Apache License 2.0（[LICENSE](上游原文/MCUboot-v2.1.0/LICENSE)）。
- 来源 2：rauc/rauc（<https://github.com/rauc/rauc>），库内 [上游原文/RAUC-v1.11/](上游原文/RAUC-v1.11/)；版本 tag `v1.11`，提交 `62100c1f54e933e25e8e893f719ff2cb0116fa72`；取得 2026-12-24；许可 GNU LGPL v2.1（[COPYING](上游原文/RAUC-v1.11/COPYING)）。**独立归档，不并入自写 MIT 内容**。
- 来源 3：sbabic/swupdate（<https://github.com/sbabic/swupdate>），库内 [上游原文/SWUpdate-2025.05/](上游原文/SWUpdate-2025.05/)；版本 tag `2025.05`，提交 `498de8f1c086fae1eeeb64b045d0f861575b1e66`；取得 2026-12-24；许可 GNU GPL v2（[COPYING](上游原文/SWUpdate-2025.05/COPYING)）。**独立归档，不并入自写 MIT 内容**。
- 自写正文：项目补写，MIT 许可；适用条件：仅静态摘录用于设备端 OTA 机制学习与检测字段设计，不编译上游、不在真实设备执行更新或回滚；现场槽名、状态键与日志器以设备配置为准。
- 证据状态：静态摘录。

蓝队检测交付（B-DEEP-019）：[检测映射与检查卡.md](检测映射与检查卡.md)（签名失败、版本单调性与回滚计数的只读检查卡、映射判据与隔离测试镜像核对流程）。
