# 设备启动链与信任根：U-Boot FIT、MCUboot 与 TF-A

## 1. 标题与范围

本文对应红队补缺条目 R-DEEP-001（补 B-HW-02、衔接 R-HW-13 与 B-HW-06），拆解三类设备侧启动信任根实现：U-Boot v2025.10 的 FIT 哈希与签名验证（`boot/image-fit-sig.c`）、MCUboot v2.1.0 的镜像槽/测试切换/确认回滚机制、TF-A v2.13 的 BL2 加载认证与 BL31 EL3 运行时交接。

- 上游原件位置与许可：全部固定提交源码和许可文件已归档在 [上游原文/README.md](上游原文/README.md)，SHA-256 清单见 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。本文行号均指 `上游原文/<项目>/` 内对应原仓库路径的行号。
- 证据状态：**静态摘录**。源码与文档片段来自固定提交的静态读取；本文未编译 U-Boot/MCUboot/TF-A，未启动 QEMU，未烧写任何熔丝（eFuse/OTP）或 NV 计数器，未采集真实启动日志。第 4 节的 QEMU 靶场流程为实验设计，命令中的尖括号 `<...>` 为占位符（原样输入 shell 会被当作重定向，必须先替换）。
- 安全边界：只用于隔离授权靶场与自建测试密钥。熔丝、NV 计数器与回滚保护只允许在 QEMU 虚拟板或一次性专用测试板上操作；禁止对第三方或生产设备烧写熔断位、刷入测试密钥或触发防回滚擦除。通用验签命令卡见 [签名与更新.md](../命令卡/固件命令卡/签名与更新.md)，仿真与 Qemu-user 用法见 [固件仿真.md](../命令卡/固件命令卡/固件仿真.md) 与 [qemu-user.md](../命令卡/固件命令卡/qemu-user.md)。

## 2. 机制与源码拆解（静态摘录）

### 2.1 U-Boot FIT 镜像哈希与镜像级必填签名

U-Boot 的 FIT（Flattened Image Tree）是带 `images` 和 `configurations` 子树的 FDT 结构。镜像级校验分两层：哈希完整性 `fit_image_check_hash` 与签名验证 `fit_image_verify_with_data`。哈希子节点即使匹配也不等于来源可信——只有哈希值本身受签名保护时才有信任根意义。

1. **哈希节点可被 `ignore` 属性跳过**：[image-fit.c](上游原文/U-Boot/boot/image-fit.c) `boot/image-fit.c:1293-1338`（`fit_image_check_hash`）在读取 `hash` 节点时检查 `ignore` 属性；同时 `memcmp` 结果非 0 才判 `"Bad hash value"`：

```c
	if (!tools_build()) {
		fit_image_hash_get_ignore(fit, noffset, &ignore);
		if (ignore) {
			printf("-skipped ");
			return 0;
		}
	}
	...
	} else if (memcmp(value, fit_value, value_len) != 0) {
		*err_msgp = "Bad hash value";
		return -1;
	}
```

核对点：串口日志出现 `hash@...-skipped`（或 `-skipped` 字样）表示该哈希节点未参与比较。如果设备启动链只依赖哈希而不做签名，修改 FIT 中 `hash` 的 `value` 或加 `ignore` 就能掩盖载荷篡改；这也是签名必须覆盖配置或哈希元数据的原因。

2. **非 `required` 签名失败只打印 `- `，不阻断启动**：[image-fit.c](上游原文/U-Boot/boot/image-fit.c) `boot/image-fit.c:1341-1403`（`fit_image_verify_with_data`）先调用 `fit_image_verify_required_sigs`；随后遍历 `hash*` 和 `signature*` 子节点，非必填 `signature-*` 失败被刻意吞掉：

```c
	/* Verify all required signatures */
	if (FIT_IMAGE_ENABLE_VERIFY &&
	    fit_image_verify_required_sigs(fit, image_noffset, data, size,
					   key_blob, &verify_all)) {
		err_msg = "Unable to verify required signature";
		goto error;
	}
	...
		} else if (FIT_IMAGE_ENABLE_VERIFY && verify_all &&
				!strncmp(name, FIT_SIG_NODENAME,
					strlen(FIT_SIG_NODENAME))) {
			ret = fit_image_check_sig(fit, noffset, data, size,
						  gd_fdt_blob(), -1, &err_msg);
			/*
			 * Show an indication on failure, but do not return
			 * an error. Only keys marked 'required' can cause
			 * an image validation failure. ...
			 */
			if (ret)
				puts("- ");
			else
				puts("+ ");
```

3. **单镜像入口的节点名 `@` 限制与入口函数**：[image-fit.c](上游原文/U-Boot/boot/image-fit.c) `fit_image_verify`（L1419–1447）在 `CONFIG_FIT_SIGNATURE` 开启且节点名含 `@`（unit address）时直接报 `"Node name contains @"` 失败，防止 libfdt 把同名不同 `@` 后缀节点视为相等而混淆哈希目标；通过后把 `gd_fdt_blob()`（U-Boot 自身控制 FDT，公钥所在处）传给 `fit_image_verify_with_data`。

4. **必填签名遍历以控制 FDT 的 `/signature` 节点为准**：[image-fit-sig.c](上游原文/U-Boot/boot/image-fit-sig.c) `boot/image-fit-sig.c:186-230`（`fit_image_verify_required_sigs`）读取的是 `key_blob`（控制 FDT，而非 FIT 自身）下的 `signature` 子节点，只挑 `required` 属性等于 `"image"` 的公钥：

```c
	*no_sigsp = 1;
	key_node = fdt_subnode_offset(key_blob, 0, FIT_SIG_NODENAME);
	if (key_node < 0) {
		debug("%s: No signature node found: %s\n", __func__,
		      fdt_strerror(key_node));
		return 0;
	}
	...
		required = fdt_getprop(key_blob, noffset, FIT_KEY_REQUIRED,
				       NULL);
		if (!required || strcmp(required, "image"))
			continue;
		ret = fit_image_verify_sig(fit, image_noffset, data, size,
					   key_blob, noffset);
		if (ret) {
			printf("Failed to verify required signature '%s'\n",
			       fit_get_name(key_blob, noffset, NULL));
			return ret;
```

核对点：如果控制 FDT 没有 `/signature` 节点，该函数返回 `0`（成功）且 `*no_sigsp=1`（debug 日志默认不输出），后续只有 `verify_all` 仍为 1 时才会逐个检查 `signature-*` 子节点并同样不强制失败。**生产配置不能只看固件开了 `CONFIG_FIT_SIGNATURE`，必须核对控制 FDT 中公钥节点的 `required` 值与实际生效的验签调用链（`bootm`/`fit_image_load` 或 verified boot 配置）**。

### 2.2 U-Boot FIT 配置签名（config signature）与防混合搭配

官方文档 [signature.rst](上游原文/U-Boot/doc/usage/fit/signature.rst)（`doc/usage/fit/signature.rst:206-213`）直接说明了只签单镜像不够的原因：

> While signing images is useful, it does not provide complete protection against several types of attack. For example, it is possible to create a FIT with the same signed images, but with the configuration changed such that a different one is selected (mix and match attack). It is also possible to substitute a signed image from an older FIT version into a newer FIT (roll-back attack).

同文档 L105–111 说明 `required = "conf"` 的语义是强制验证被选中配置（再靠镜像哈希验证镜像），`mkimage` 打包时加 `-r` 会把公钥写入控制 DTB 并设为 `required`（L143–152 示例 `tools/mkimage -f fit.its -K control.dtb -k keys -r image.fit`）。源码核对如下：

1. **`hashed-nodes` 必须包含被选中的 `conf-<name>` 节点**：[image-fit-sig.c](上游原文/U-Boot/boot/image-fit-sig.c) `fit_config_check_sig`（`boot/image-fit-sig.c:262-390`）在签名区域计算前做格式与绑定检查：L301–309 缺 `hashed-nodes` 报 `"Can't get hashed-nodes property"`；L311–314 最后一个字节不是 `'\0'` 报 `"hashed-nodes property must be null-terminated"`；L317–320 节点数超过 `IMAGE_MAX_HASHED_NODES` 报错。最关键的防替换判断在 L330–340：

```c
	for (name = prop, i = 0; name < end; name += strlen(name) + 1, i++) {
		debug("   '%s'\n", name);
		node_inc[i] = (char *)name;
		if (!strncmp(FIT_CONFS_PATH, name, strlen(FIT_CONFS_PATH)) &&
		    name[sizeof(FIT_CONFS_PATH) - 1] == '/' &&
		    !strcmp(name + sizeof(FIT_CONFS_PATH), config_name)) {
			debug("      (found config node %s)", config_name);
			found_config = true;
		}
	}
	if (!found_config) {
		*err_msgp = "Selected config not in hashed nodes";
		return -1;
	}
```

2. **签名哈希排除 `data` 属性，靠配置绑定引用**：L266–271 的 `exc_prop` 数组把 `FIT_DATA_PROP`、`FIT_DATA_SIZE_PROP`、`FIT_DATA_POSITION_PROP`、`FIT_DATA_OFFSET_PROP` 排除在 FDT 区域哈希之外，再用 `fdt_find_regions`（L350–353）取配置及被引用节点的结构区域做签名验签（`info.crypto->verify`，L383–387）。这意味着配置签名保护的是“内核节点 X + FDT 节点 Y”的引用关系与元数据，而各镜像节点内的 `data` 摘要由哈希子节点/镜像签名保证。

3. **`required-mode` 决定 `all` 还是 `any`，`key_node` 缺失仍返回 0**：`fit_config_verify_required_keys`（`boot/image-fit-sig.c:474-554`）L500–505 当控制 FDT 无 `/signature` 节点时直接 `return 0`；L507–510 只有 `required-mode` 等于 `"any"` 才把默认 `reqd_policy_all` 改为 `false`；L526–545 遍历控制 FDT 公钥，只统计 `required` 等于 `"conf"` 的项，`all` 模式下任一失败立即返回错误，`any` 模式下任一成功即 `verified++` 并 `break`；L548–551：

```c
	if (reqd_sigs && !verified) {
		printf("Failed to verify 'any' of the required signature(s)\n");
		return -EPERM;
	}
```

4. **官方配置警告（旧格式绕过与编译开关）**：`signature.rst` L414–431 明确依赖必填签名时需开 `CONFIG_FIT_SIGNATURE` 及对应 `CONFIG_RSA`/`CONFIG_ECDSA`，并给出警告原文：

> WARNING: When relying on signed FIT images with required signature check the legacy image format is default disabled by not defining CONFIG_LEGACY_IMAGE_FORMAT

核对点：若设备同时保留 legacy uImage 引导路径（`CONFIG_LEGACY_IMAGE_FORMAT` 被启用或脚本回退引导 legacy 格式），FIT 验签配置本身不能阻止绕过。做基线核对时要同时检查 U-Boot 命令行/脚本环境变量（如 `bootcmd`）和编译 `.config`，不能只看 `.its` 文件里有签名节点。

### 2.3 MCUboot v2.1.0 镜像槽与槽内版本/防回滚前置检查

MCUboot 典型布局为 `BOOT_PRIMARY_SLOT`（slot 0，正常执行）与 `BOOT_SECONDARY_SLOT`（slot 1，待升级镜像），可选 scratch 区。升级模式由编译宏决定（swap-using-move / swap-using-scratch / overwrite-only / direct-xip / ram-load），不同模式下“回滚”语义不同。

1. **槽头擦除态与不可启动标志**：[loader.c](上游原文/MCUboot/boot/bootutil/src/loader.c) `boot_validate_slot`（`boot/bootutil/src/loader.c:963-1015`）：`boot_check_header_erased(...) == 0`（头区域为擦除态）或 `ih_flags & IMAGE_F_NON_BOOTABLE` 非零时返回 `FIH_NO_BOOTABLE_IMAGE`，并只对非 primary 槽在 `SCRATCH`/`MOVE` 模式下调用 `swap_erase_trailer_sectors` 清理残留 trailer（L982–1000）。

2. **overwrite-only 降级检查直接擦除 slot 1**：同一函数 L1003–1015（编译条件 `MCUBOOT_OVERWRITE_ONLY && MCUBOOT_DOWNGRADE_PREVENTION`）用 `boot_version_cmp` 比较槽 1 与槽 0 的 `ih_ver`（major.minor.revision 结构版本），若槽 1 版本更低且槽 0 头存在，打印 `"insufficient version in secondary slot"` 并调用 `flash_area_erase` 擦除整个槽 1，回退从主槽启动。

3. **swap 测试升级的降级防护比较安全计数器或版本号**：`check_downgrade_prevention`（`loader.c:2035-2076`）仅在 `MCUBOOT_DOWNGRADE_PREVENTION` 且为 `SWAP_USING_MOVE`/`SWAP_USING_SCRATCH` 时编译生效。若 `MCUBOOT_DOWNGRADE_PREVENTION_SECURITY_COUNTER` 非零，读取两槽的 `security_counter` 并比较 `security_counter[0] > security_counter[1]`（槽 0 计数器更高则拒换，L2042–2057）；否则比较 `boot_version_cmp`（L2060–2061）。结果为负时擦除槽 1 并打日志：

```c
    if (rc < 0) {
        /* Image in slot 0 prevents downgrade, delete image in slot 1 */
        BOOT_LOG_INF("Image %d in slot 1 erased due to downgrade prevention", BOOT_CURR_IMG(state));
        flash_area_erase(BOOT_IMG(state, 1).area, 0,
                         flash_area_get_size(BOOT_IMG(state, 1).area));
```

核对点：降级保护不是“总能拒绝低版本”的默认行为。未开启 `MCUBOOT_DOWNGRADE_PREVENTION`、或纯 `ih_ver` 比较（未启用 `MCUBOOT_DOWNGRADE_PREVENTION_SECURITY_COUNTER`）时，重打包但伪造更高语义版本号的旧固件仍可能通过版本检查；带硬件 NV 计数器时还要满足下面的 `MCUBOOT_HW_ROLLBACK_PROT` 条件。

### 2.4 MCUboot TLV 验签、非保护 TLV 白名单与安全计数器 TLV

MCUboot 在镜像头（`image_header`）后放代码体，尾部是 TLV 区（含受保护 TLV 与非保护 TLV 两段）。受保护段本身参与签名/哈希计算，非保护段不参与。

- **安全计数器在受保护 TLV 中且要求 `ih_protect_tlv_size != 0`**：[image_validate.c](上游原文/MCUboot/boot/bootutil/src/image_validate.c) `bootutil_get_img_security_cnt`（`boot/bootutil/src/image_validate.c:303-345`）L319–322：

```c
    /* The security counter TLV is in the protected part of the TLV area. */
    if (hdr->ih_protect_tlv_size == 0) {
        return BOOT_EBADIMAGE;
    }
    rc = bootutil_tlv_iter_begin(&it, hdr, fap, IMAGE_TLV_SEC_CNT, true);
```

随后只接受 `len == sizeof(uint32_t)` 的 `IMAGE_TLV_SEC_CNT`（L339–342），否则返回 `BOOT_EBADIMAGE`。

- **整镜像 TLV 边界、非保护 TLV 白名单与哈希检查**：`bootutil_img_validate`（`image_validate.c:381-525`）先 `bootutil_img_hash` 计算镜像哈希（L415–419），检查 `it.tlv_end > bootutil_max_image_size(fap)` 越界直接报错（L430–433）；遍历 TLV 时，除非编译定义了 `ALLOW_ROGUE_TLVS`，非保护 TLV 的类型必须出现在 `allowed_unprot_tlvs` 允许列表中（L447–465）：

```c
#ifndef ALLOW_ROGUE_TLVS
        if (!bootutil_tlv_iter_is_prot(&it, off)) {
             bool found = false;
             for (const uint16_t *p = allowed_unprot_tlvs; *p != IMAGE_TLV_ANY; p++) {
                  if (type == *p) {
                       found = true;
                       break;
                  }
             }
             if (!found) {
                  FIH_SET(fih_rc, FIH_FAILURE);
                  goto out;
             }
        }
#endif
```

哈希匹配（`EXPECTED_HASH_TLV` 分支，L468–485）通过 `FIH_CALL(boot_fih_memequal, ...)` 用 FIH（fault injection hardening）方式比对 `hash` 与镜像 TLV 中携带的哈希值并设置 `image_hash_valid = 1`；`EXPECTED_KEY_TLV`/`EXPECTED_SIG_TLV` 分支（L486–525）支持多签名，未知 key 的签名被跳过（`key_id < 0 || key_id >= bootutil_key_cnt` 时 `continue`），未匹配任何已知 key 时签名不成立。核对安全基线时要把“允许加密 TLV/公钥哈希 TLV 出现在非保护区”与“允许攻击者塞入任意未签名 TLV”区分开：前者由 `allowed_unprot_tlvs` 精确限定，后者才是风险。

### 2.5 MCUboot 槽切换与回滚状态机（pending / confirm / image_ok / swap_type）

1. **测试启动（一次性）与永久启动在 API 层只差 `permanent` 参数**：[bootutil_public.c](上游原文/MCUboot/boot/bootutil/src/bootutil_public.c) `boot_set_pending_multi`（`boot/bootutil/src/bootutil_public.c:656-670`）对 **secondary slot** 调 `boot_set_next(fap, false, !(permanent == 0))`：

```c
    rc = boot_set_next(fap, false, !(permanent == 0));
```

`boot_set_pending` 的注释（L673–681）写得很直白：`0=run image once, then confirm or revert`，`1=run image forever`。而确认接口 `boot_set_confirmed_multi`（L701–715）对 **primary slot** 调 `boot_set_next(fap, true, true)`，即写入主槽 magic 并置确认（image OK 语义）。

2. **trailer 标志与 swap 状态来源**：同文件与 [swap_misc.c](上游原文/MCUboot/boot/bootutil/src/swap_misc.c) 中，`swap_set_copy_done`（`swap_misc.c:189-203`）写 `copy_done`，`swap_set_image_ok`（L206–225）在 `image_ok == BOOT_FLAG_UNSET` 时写 `image_ok`（`boot_write_image_ok`），两者都在 `FLASH_AREA_IMAGE_PRIMARY` 上操作。`swap_read_status`（`swap_misc.c:131-186`）按 `swap_status_source` 从 `BOOT_STATUS_SOURCE_SCRATCH` 或 `BOOT_STATUS_SOURCE_PRIMARY_SLOT` 读取状态字节（L139–157）；若 `swap_info` 字节为擦除态，则置 `BOOT_SET_SWAP_INFO(swap_info, 0, BOOT_SWAP_TYPE_NONE)`（L173–176），否则用 `BOOT_GET_SWAP_TYPE(swap_info)` 取出 swap 类型（L179）。

3. **硬件防回滚计数器只在 `BOOT_SWAP_TYPE_NONE` 时推进**：[loader.c](上游原文/MCUboot/boot/bootutil/src/loader.c) `boot_update_hw_rollback_protection`（`loader.c:1988-2022`，编译条件 `MCUBOOT_HW_ROLLBACK_PROT`）的注释与代码给出了 TEST 回滚窗口的设计原因：

```c
    /* Update the stored security counter with the active image's security
    * counter value. It will only be updated if the new security counter is
    * greater than the stored value.
    * ... In case of a successful image swapping when the swap type is TEST the
    * security counter can be increased only after a reset, when the swap
    * type is NONE and the image has marked itself "OK" (the image_ok flag
    * has been set). This way a "revert" can be performed when it's
    * necessary.
    */
    if (BOOT_SWAP_TYPE(state) == BOOT_SWAP_TYPE_NONE) {
        rc = boot_update_security_counter(
                                BOOT_CURR_IMG(state),
                                BOOT_PRIMARY_SLOT,
                                boot_img_hdr(state, BOOT_PRIMARY_SLOT));
```

机制结论：处于 TEST 交换窗口时（`swap_type == TEST`），即使新固件镜像 TLV 携带了更高 `IMAGE_TLV_SEC_CNT`，Bootloader 也刻意不推进硬件 NV/熔丝计数器；只有新固件自己调用 `boot_set_confirmed`（或启动后 `boot_set_pending` 永久模式使后续 `BOOT_SWAP_TYPE_NONE`）确认后，计数器才会单调上调。若新固件启动后一直不确认，下一次复位 MCUboot 看到未确认 trailer 就把槽 0 旧镜像与槽 1 新镜像换回（revert）并回到旧固件。因此“重启次数/反复回滚到旧版本”本身就是高价值观测信号。

### 2.6 TF-A v2.13 BL2 加载认证、BL31 交接与防回滚计数器

1. **BL2 主流程初始化认证模块再加载后续镜像**：[bl2_main.c](上游原文/TF-A/bl2/bl2_main.c) `bl2_main`（`bl2/bl2_main.c:78-113`）顺序执行 `crypto_mod_init()`（L96）→ `auth_mod_init()`（L99，检查 CoT 指针并初始化 image parser）→ Measured Boot 初始化（L102）→ `bl2_load_images()`（L108）加载 BL31/BL32/BL33 → `bl2_plat_mboot_finish()`（L111）→ `crypto_mod_finish()`（L113），最后通过 SMC 经 BL1/BL2 交接（L136–140 起）。BL31 侧 [bl31_main.c](上游原文/TF-A/bl31/bl31_main.c) `bl31_main`（`bl31/bl31_main.c:120-210`）执行 EL3 架构扩展寄存器设置（L123）、`bl31_platform_setup`（L147）、GIC 初始化（L154–158）、`runtime_svc_init()`（L171，注册 PSCI 等 EL3 运行时服务），随后若有 SPD 注册的 `bl32_init` 钩子则先进入安全世界初始化 BL32（`"BL31: Initializing BL32"`，L189–198；源码中 `rc == 0` 打印 `"BL31: BL32 initialization failed\n"`，该返回约定写卡时核对具体 SPD），可选 RMM 初始化后再准备进入非安全世界 BL33。BL31 常驻 EL3 提供 SMC 服务面，BL2 验签一旦绕过，后续 BL31/TEE/内核都会在被篡改或不受信的上下文中交接执行。

2. **递归父镜像认证、失败清零与开发用动态关闭开关**：[bl_common.c](上游原文/TF-A/common/bl_common.c) `load_auth_image_recursive`（`common/bl_common.c:152-187`）先 `auth_mod_get_parent_id` 找父镜像并递归认证父链（L158–165），再 `load_image` 把镜像从启动介质加载到内存（L168），然后调 `auth_mod_verify_img`（L174–176）。认证失败时立即清零并刷缓存，返回 `-EAUTH`：

```c
	if (rc != 0) {
		/* Authentication error, zero memory and flush it right away. */
		zero_normalmem((void *)image_data->image_base,
			       image_data->image_size);
		flush_dcache_range(image_data->image_base,
				   image_data->image_size);
		return -EAUTH;
	}
```

但外层 `load_auth_image_internal`（L190–200）只有 `#if TRUSTED_BOARD_BOOT` 编译为真且 `dyn_is_auth_disabled() == 0` 时才走上述认证链，否则直接 `return load_image(image_id, image_data)`。`dyn_disable_auth`（L25–48）注释明确写 `"Only meant for development systems. This is only invoked if DYN_DISABLE_AUTH is defined."`，调用时输出 `INFO("Disabling authentication of images dynamically\n")`。`load_auth_image`（L209–235）还包含平台重试钩子 `plat_try_img_ops->next_instance`（L213–224，尝试下一存储副本/实例）以及认证后的度量启动测量 `plat_mboot_measure_image`（L232，`MEASURED_BOOT` 开启时）。

3. **CoT 认证方法枚举与 NV 计数器升级前提**：[auth_mod.c](上游原文/TF-A/drivers/auth/auth_mod.c) `auth_mod_get_parent_id`（`drivers/auth/auth_mod.c:418-440`）用 `FCONF_GET_PROPERTY(tbbr, cot, img_id)` 查信任链（Chain of Trust）描述符；若父镜像已带 `IMG_FLAG_AUTHENTICATED` 标志则跳过重复认证（L432–436）。`auth_mod_verify_img`（L459–535）先做 `img_parser_check_integrity` 结构完整性检查（L478），再遍历 `img_desc->img_auth_methods`（最多 `AUTH_METHOD_NUM` 项，L489–514）：

```c
		case AUTH_METHOD_NONE:
			rc = 0;
			break;
		case AUTH_METHOD_HASH:
			rc = auth_hash(&auth_method->param.hash,
					img_desc, img_ptr, img_len);
			break;
		case AUTH_METHOD_SIG:
			rc = auth_signature(&auth_method->param.sig,
					img_desc, img_ptr, img_len);
			sig_auth_done = true;
			break;
		case AUTH_METHOD_NV_CTR:
			nv_ctr_param = &auth_method->param.nv_ctr;
			rc = auth_nvctr(nv_ctr_param,
					img_desc, img_ptr, img_len,
					&cert_nv_ctr, &need_nv_ctr_upgrade);
			break;
```

任何一步 `rc != 0` 立即返回错误（L515–519）。NV 计数器只有在 `need_nv_ctr_upgrade && sig_auth_done` 同时为真时才调 `plat_set_nv_ctr2` 写入平台非易失计数器（L526–533）——即“只验了哈希、没验签名”的配置不会把平台防回滚计数器推高。同时若描述符被配成 `AUTH_METHOD_NONE`，该方法分支直接 `rc = 0` 返回成功，因此审计 CoT 描述表中的认证方法组合与熔丝/ROTPK 烧录状态是基线核对核心。

## 3. 机制→风险与核对关系小结

| 机制层 | 信任边界依赖的关键条件 | 常见配置/理解误区 |
| --- | --- | --- |
| U-Boot FIT | `CONFIG_FIT_SIGNATURE` 开启、控制 FDT 公钥 `required="conf"`（及必要镜像键）、配置含 `hashed-nodes`、未启用 legacy 回退 | 以为有 `signature-1` 节点就强制验签（非 required 失败只打 `- `）；以为 `/signature` 缺失会报错（源码返回 0） |
| MCUboot 镜像槽 | `image_validate` 校验签名 TLV、受保护 `IMAGE_TLV_SEC_CNT`、`MCUBOOT_DOWNGRADE_PREVENTION` 与 `MCUBOOT_HW_ROLLBACK_PROT` 开启 | 以为 `boot_set_pending(0)` 失败后永不重启；或反过来以为所有模式都自动防降级（`OVERWRITE_ONLY` 与 swap 分支编译条件不同） |
| MCUboot 回滚状态 | `image_ok`/`copy_done`/magic trailer 写入正确，`BOOT_SWAP_TYPE_NONE` 时才推 NV 计数器 | 测试期把“重启后回到旧版本”误判为固件损坏；或未确认前升级平台计数器导致旧槽也无法启动（变砖风险） |
| TF-A BL2/BL31 | `TRUSTED_BOARD_BOOT=1`、CoT 方法用 SIG/NV_CTR 而非 `AUTH_METHOD_NONE`、不定义 `DYN_DISABLE_AUTH` | 开发固件遗留 `DYN_DISABLE_AUTH` 宏；`AUTH_METHOD_HASH` 仅做完整性无身份绑定；把度量启动（Measured Boot）当作验证启动（Verified Boot） |

## 4. QEMU 虚拟板与自建测试密钥实验设计（未执行，文档核对）

以下方案只用于隔离主机上的 QEMU 虚拟机与自建临时目录，私钥仅用于测试且实验后删除；所有尖括号占位符执行前替换。

### 4.1 U-Boot FIT（QEMU `-M virt` + 自建 RSA/ECDSA 测试密钥）

1. 自建测试密钥（RSA-2048 或 ECDSA P-256，仅测试用）：
   `openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:2048 -out <LAB_KEY_PRIV>`；公钥证书提取命令与写卡时核对的 `mkimage` 参数以 [上游原文/U-Boot/doc/usage/fit/signature.rst](上游原文/U-Boot/doc/usage/fit/signature.rst) L488 以后及 `mkimage -h` 为准。
2. 构建 U-Boot `v2025.10`（`qemu_arm_defconfig` 或对应 `qemu_arm64_defconfig`），确认 `.config` 中 `CONFIG_FIT_SIGNATURE=y`、`CONFIG_RSA=y`（或 `CONFIG_ECDSA=y`），并按第 2.2 节核对 `CONFIG_LEGACY_IMAGE_FORMAT` 状态。
3. 准备最小测试 FIT：仅含自建内核/载荷占位文件（可用自建最小 payload 或 Linux 镜像 `<TEST_KERNEL>`）与 `conf-1`（`kernel` + `fdt` 引用），用 `tools/mkimage -f <LAB_ITS> -K <UBOOT_CONTROL_DTB> -k <LAB_KEY_DIR> -r <LAB_FIT_ITB>` 打包并把公钥写入控制 DTB；确认控制 DTB 的 `/signature/<key>` 中 `required` 为 `"conf"`。
4. 在 QEMU 中从安全存储介质（SD/eMMC 镜像文件或 `-kernel <LAB_FIT_ITB>` 配合 `bootm` 流程）启动，串口日志保存到本地 `<LAB_SERIAL_LOG>`（只读观测文件，不在宿主外发网络流量）。对照三组输入：
   - 正常签名 `conf-1`：预期验签通过并启动到测试载荷。
   - 翻转 `<LAB_FIT_ITB>` 载荷区 1 字节（保持哈希不变）：预期出现 `Bad hash value` 或签名失败（取决于所改位置是否在签名哈希区域内）。
   - 复制 `conf-1` 改引用到另一未授权组合的 `conf-2` 并设 `default = "conf-2"`：预期出现 `Selected config not in hashed nodes` 或 `Failed to verify 'any' of the required signature(s)`（对应 `fit_config_check_sig` L338 与 `fit_config_verify_required_keys` L549）。

### 4.2 MCUboot 槽切换与回滚（QEMU 支持内部 Flash 分区或 mcu-boot 模拟器 + imgtool）

1. 在 MCUboot `v2.1.0` 中使用 `scripts/imgtool.py` 与自建测试 ECDSA/RSA 密钥（`imgtool keygen -k <LAB_KEY>`，keygen 生成文件仅存临时测试目录），分别构建带 `IMAGE_TLV_SEC_CNT`（如 1、2）与版本号（`--version 1.0.0`、`--version 1.1.0`）的测试镜像；确认 Bootloader 配置启用 `MCUBOOT_VALIDATE_SLOT0`/`bootutil` 验签（具体 Kconfig 名随版本核对，写卡时核对）、`MCUBOOT_HW_ROLLBACK_PROT` 与 `MCUBOOT_DOWNGRADE_PREVENTION`。
2. 用 QEMU 可用的 flash-backed 板型（或 Zephyr/原生 POSIX 模拟器把 slot0/slot1 映射到本地 flash 文件）做三组对照：
   - `boot_set_pending(0)` 后复位：观察 swap 执行、新镜像在 primary 槽运行一次但未置 `image_ok`；下一次复位未确认则 revert 回旧镜像。核对串口日志与 slot trailer 字节变化。
   - 新镜像启动后调用 `boot_set_confirmed()`：观察 `image_ok` 写入、`swap_type` 进入 `BOOT_SWAP_TYPE_NONE` 后 `boot_nv_security_counter_update` 推进 NV 计数器（在支持模拟 NV 计数器的后端观察其值单调不减）。
   - 塞入 `security_counter` 低于当前 NV 计数器但 `ih_ver` 更高的镜像（防“伪造高语义版本”绕过）：观察 `boot_validate_slot`/防降级分支拒绝或擦除（日志 `insufficient version in secondary slot` 或 `Image %d in slot 1 erased due to downgrade prevention`）。

### 4.3 TF-A（QEMU `-M virt` 构建 BL2/BL31 与 TBB 负样本）

1. 用 TF-A `v2.13` 构建 `PLAT=qemu` 的 `bl31` 及 BL2（例如 `QEMU_BL_IMAGE_SOURCE`/`TRUSTED_BOARD_BOOT` 相关参数按 `docs/design/` 平台构建文档核对，写卡时核对具体 make 变量名），`TRUSTED_BOARD_BOOT=1` 并使用自建的 ROTPK 测试哈希（**只写 QEMU 虚拟介质或测试 FIP 内 ROTPK 哈希字段，绝不写物理熔丝**）。
2. 对照两个负样本：
   - 把 FIP 中某证书/镜像签名字节翻转：预期 `auth_mod_verify_img` 返回非 0，`load_auth_image_recursive` 执行 `zero_normalmem` 后返回 `-EAUTH`，串口出现 `[TBB] ... failed with error code` 且启动中止。
   - 仅用于对照的开发构建定义 `DYN_DISABLE_AUTH` 并调用 `dyn_disable_auth()`：串口应出现 `Disabling authentication of images dynamically` 与 `INFO("BL2: ...")` 后续继续加载。生产基线审计看到该字符串即说明运行了非生产认证策略固件。

## 5. 检测观测与核对清单

下表中的串口/日志关键字均摘录自第 2 节源码行；ATT&CK ID 对固件引导链覆盖差异较大，未在此武断指定，统一标「写卡时核对」（防御映射以现场行为与 ATT&CK 版本核对为准）。

| 阶段/层 | 信号源与字段 | 异常/关注特征 | 误报与边界 | ATT&CK ID |
| --- | --- | --- | --- | --- |
| U-Boot 串口验签 | UART/串口日志文本；FIT `hash` 子节点 `ignore` 属性、`signature` 子节点 `required` 属性 | `"Bad hash value"`、`"Bad hash value len"`、`"Failed to verify required signature"`、`"Unable to verify required signature"`、`"Selected config not in hashed nodes"`、`"Failed to verify 'any' of the required signature(s)"`、`"Configuration node ... contains '@'"`、`"-skipped"` | 非 required 签名失败只打 `- ` 后继续启动；控制 FDT 无 `/signature` 时 `return 0` 无报错；开发主机工具 `USE_HOSTCC`/`tools_build` 分支行为与板端不同 | 写卡时核对 |
| U-Boot 配置基线 | 控制 DTB `/signature` 节点（`fdtdump`/`dtc` 只读解析）：`required`、`required-mode`；`.config` | `required-mode="any"` 与预期多签策略不符；`required` 为 `"image"` 但启动路径实际只验单镜像；`CONFIG_LEGACY_IMAGE_FORMAT` 被启用且 `bootcmd` 有回退分支 | 单密钥 `all`/`any` 等价；厂商签密钥轮换期故意设 `any`（需核对密钥数量与指纹） | 写卡时核对 |
| MCUboot 槽与日志 | Bootloader 日志通道（`BOOT_LOG_INF/ERR` 输出到 UART/RTT/日志后端）：版本拒绝、降级擦除、安全计数器更新失败 | `"insufficient version in secondary slot"`、`"Image %d in slot 1 erased due to downgrade prevention"`、`"Security counter update failed after image validation."` | slot 1 为空/被擦除在正常未升级设备上属常态；降级擦除可能是合法固件拒绝旧版回滚的防御动作，不能直接等同于入侵成功 | 写卡时核对 |
| MCUboot trailer 与 NV 计数器 | slot trailer 字节（magic、`copy_done`、`image_ok`、swap status 字节，见 `bootutil_public.c`/`swap_misc.c`）与平台 NV/OTP 计数器值、镜像 TLV `IMAGE_TLV_SEC_CNT` | 同一窗口内反复出现 `swap_type` 非 `NONE` 后回切（多次 revert）、长时间 `image_ok` 未置位、镜像声明的 `IMAGE_TLV_SEC_CNT` 低于当前 NV 计数器 | OTA 测试启动后的 1–2 次自动回滚是 `boot_set_pending(0)` 设计行为；`ih_protect_tlv_size=0` 的镜像根本无受保护安全计数器，比对前先看镜像格式 | 写卡时核对 |
| TF-A BL2/BL31 | UART 串口日志：BL2/BL31 `NOTICE` 构建版本字符串、BL31 `- early` 前的 TF-A `INFO` 行、`[TBB]` 错误行 | `"Disabling authentication of images dynamically"`、`[TBB] ... failed with error code` 后系统不再进入 BL31/NS、构建版本字符串与发布基线不符 | `TRUSTED_BOARD_BOOT` 编译为 0 时根本没有 TBB 日志也不做认证；某些平台重试下一个启动副本（`plat_try_img_ops`）前会先打印一次失败后成功，需按完整启动序列判断 | 写卡时核对 |
| 平台熔丝/密钥绑定 | ROTPK 哈希/公钥指纹烧录状态、安全启动使能位（只读核对） | ROTPK 未烧录或调试熔断位未闭合却声称开启安全启动；烧录的测试公钥哈希与自建测试指纹一致 | 不同 SoC 熔丝位名称与编码（重码/redundancy）差异大；QEMU 虚拟平台无真实 OTP 熔丝语义，只作流程演练 | 写卡时核对 |

核对清单（离线或授权靶场只读执行）：

1. 源码/二进制构建配置核对：U-Boot `.config`（`CONFIG_FIT_SIGNATURE`、`CONFIG_LEGACY_IMAGE_FORMAT`）、MCUboot 编译宏（`MCUBOOT_OVERWRITE_ONLY` vs `MCUBOOT_SWAP_USING_*`、`MCUBOOT_DOWNGRADE_PREVENTION`、`MCUBOOT_HW_ROLLBACK_PROT`）、TF-A `TRUSTED_BOARD_BOOT` 与 `DYN_DISABLE_AUTH` 宏。二进制字符串中检索 `Disabling authentication of images dynamically` 可初筛带 `DYN_DISABLE_AUTH` 代码路径的镜像（字符串存在仍需确认是否被调用，属线索而非定论）。
2. 控制 DTB / 密钥指纹核对：用只读工具解析控制 FDT `/signature` 下公钥节点（`algo`、`required`、`key-name-hint`、模数/曲线点哈希），与发布公钥指纹比对；注意 `key-name-hint` 文档明确“只是提示，名字可改”（`signature.rst` L100–103），不能拿 key 名字当信任依据。
3. 镜像槽与回滚只读快照：对授权测试镜像文件或 QEMU flash 转储做字节快照，记录槽头 `ih_ver`、受保护 TLV `IMAGE_TLV_SEC_CNT`（是否存在及长度是否为 4）与 trailer 状态字节，再与日志中的 swap/revert 事件对齐时间线。
4. 安全计数器边界核对：确认现场计数器单调递增且不会降低旧槽可启动性；硬件熔丝不可逆，生产环境只读查询，不在核对脚本中执行任何烧写/擦除命令。

## 6. 来源与许可

- **证据状态**：`静态摘录`。本文所有代码片段与日志字符串均摘自 `上游原文/` 下固定提交原件（行号见正文），未在本机编译或执行；第 4 节 QEMU 流程仅为实验方案（`文档核对` 级设计说明，未实测）。
- **取得时间**：2026-12-24（上游克隆与复制）；适用条件：仅用于授权隔离靶场、自建测试密钥与离线源码阅读。上游原件**独立归档，不并入自写 MIT 内容**；本文补写文字采用 MIT。

| 来源项目 | 原始地址与库内路径 | 固定 tag / commit | 许可与署名条件 | 适用条件 |
| --- | --- | --- | --- | --- |
| Das U-Boot | <https://github.com/u-boot/u-boot>；库内 [image-fit-sig.c](上游原文/U-Boot/boot/image-fit-sig.c)、[image-fit.c](上游原文/U-Boot/boot/image-fit.c)、[signature.rst](上游原文/U-Boot/doc/usage/fit/signature.rst)、[COPYING](上游原文/U-Boot/COPYING) | tag `v2025.10`；commit `e50b1e8715011def8aff1588081a2649a2c6cd47` | `GPL-2.0+`（GPL-2.0-or-later），源文件头版权含 Google (2013)、Denx/其他贡献者；`COPYING` 保留 GPL-2.0 全文；衍生修改须按 GPL 提供源码并保留声明 | 源码语义对应 v2025.10；`FIT_IMAGE_ENABLE_VERIFY`、`CONFIG_FIT_SIGNATURE` 与具体 `bootm`/verified boot 路径依编译配置而定 |
| MCUboot | <https://github.com/mcu-tools/mcuboot>；库内 [loader.c](上游原文/MCUboot/boot/bootutil/src/loader.c)、[image_validate.c](上游原文/MCUboot/boot/bootutil/src/image_validate.c)、[swap_misc.c](上游原文/MCUboot/boot/bootutil/src/swap_misc.c)、[bootutil_public.c](上游原文/MCUboot/boot/bootutil/src/bootutil_public.c)、[LICENSE](上游原文/MCUboot/LICENSE)、[NOTICE](上游原文/MCUboot/NOTICE) | tag `v2.1.0`；commit `9c99326b9756dbcc35b524636d99ed5f3e6cb29b` | Apache-2.0；保留 `LICENSE`、`NOTICE`、文件版权头（Linaro、JUUL Labs、Arm、Nordic Semiconductor 等）与修改说明义务（分发修改版需声明修改） | 行为受编译模式宏（swap/overwrite/direct-xip、downgrade prevention、HW rollback prot）强烈影响，跨配置套用结论前须重核 |
| Trusted Firmware-A (TF-A) | <https://github.com/ARM-software/arm-trusted-firmware>；库内 [bl2_main.c](上游原文/TF-A/bl2/bl2_main.c)、[bl31_main.c](上游原文/TF-A/bl31/bl31_main.c)、[bl_common.c](上游原文/TF-A/common/bl_common.c)、[auth_mod.c](上游原文/TF-A/drivers/auth/auth_mod.c)、[docs/license.rst](上游原文/TF-A/docs/license.rst) | tag `v2.13`（同 commit 含 `v2.13.0`）；commit `c17351450c8a513ca3f30f936e26a71db693a145` | BSD-3-Clause（Arm Limited and Contributors 等，保留版权声明、条件列表与免责声明） | BL2 加载路径（`bl2_image_load_v2` 或平台自定义）、CoT 描述表与平台 NV 计数器后端由 `plat/` 决定，本文只归档通用层源码 |

## 蓝队检查卡

- [启动链与防回滚检查卡.md](启动链与防回滚检查卡.md)：FIT/MCUboot/TF-A 离线验签、串口验签失败与防降级日志统计、规则方向与误报基线（B-DEEP-001，文档核对）。
