# 核心入口、设备与命令行逐段注释

本篇针对固定标签 `v2.8.9`（提交 `25d1fb4892b0390dba18a044342a8f4b18f03068`）中核心入口、卷密钥密钥环、设备锁与块读写、其他卷格式、命令行工具与手册契约相关源码进行逐段注释，节选 24 处，路径基准为 `上游原文/cryptsetup-v2.8.9/`。全文为静态阅读所得，未安装、未编译、未启动或执行任何被分析组件、未执行任何测试或验证流程，未实测任何格式化、激活、锁竞争或格式兼容行为；节选区间已避开归档禁用行登记表中的行。

## 一、核心入口、加载与加密参数校验

### 1. LUKS 家族加载与 LUKS1 强制 PBKDF2

原文件 `lib/setup.c` L819-908：
```c
static int _crypt_load_luks(struct crypt_device *cd, const char *requested_type,
			    bool quiet, bool repair)
{
	char *cipher_spec;
	struct luks_phdr hdr = {};
	int r, version;

	r = init_crypto(cd);
	if (r < 0)
		return r;

	/* This will return 0 if primary LUKS2 header is damaged */
	version = LUKS2_hdr_version_unlocked(cd, crypt_metadata_device(cd));

	if ((isLUKS1(requested_type) && version == 2) ||
	    (isLUKS2(requested_type) && version == 1))
		return -EINVAL;

	if (requested_type)
		version = 0;

	if (isLUKS1(requested_type) || version == 1) {
		if (isLUKS2(cd->type)) {
			log_dbg(cd, "Context is already initialized to type %s", cd->type);
			return -EINVAL;
		}

		if (verify_pbkdf_params(cd, &cd->pbkdf) || strcmp(cd->pbkdf.type, CRYPT_KDF_PBKDF2)) {
			r = init_pbkdf_type(cd, NULL, CRYPT_LUKS1);
			if (r)
				return r;
		}

		r = LUKS_read_phdr(&hdr, !quiet, repair, cd);
		if (r)
			goto out;

		if (!cd->type && !(cd->type = strdup(CRYPT_LUKS1))) {
			r = -ENOMEM;
			goto out;
		}

		/* Set hash to the same as in the loaded header */
		if (!cd->pbkdf.hash || strcmp(cd->pbkdf.hash, hdr.hashSpec)) {
			free(CONST_CAST(void*)cd->pbkdf.hash);
			cd->pbkdf.hash = strdup(hdr.hashSpec);
			if (!cd->pbkdf.hash) {
				r = -ENOMEM;
				goto out;
			}
		}

		if (asprintf(&cipher_spec, "%s-%s", hdr.cipherName, hdr.cipherMode) < 0) {
			r = -ENOMEM;
			goto out;
		}

		free(cd->u.luks1.cipher_spec);
		cd->u.luks1.cipher_spec = cipher_spec;

		memcpy(&cd->u.luks1.hdr, &hdr, sizeof(hdr));
	} else if (isLUKS2(requested_type) || version == 2 || version == 0) {
		if (isLUKS1(cd->type)) {
			log_dbg(cd, "Context is already initialized to type %s", cd->type);
			return -EINVAL;
		}

		/*
		 * Current LUKS2 repair just overrides blkid probes
		 * and perform auto-recovery if possible. This is safe
		 * unless future LUKS2 repair code do something more
		 * sophisticated. In such case we would need to check
		 * for LUKS2 requirements and decide if it's safe to
		 * perform repair.
		 */
		r =  _crypt_load_luks2(cd, cd->type != NULL, repair);
		if (!r)
			device_set_block_size(crypt_data_device(cd), LUKS2_get_sector_size(&cd->u.luks2.hdr));
		else if (!quiet)
			log_err(cd, _("Device %s is not a valid LUKS device."), mdata_device_path(cd));
	} else {
		if (version > 2)
			log_err(cd, _("Unsupported LUKS version %d."), version);
		r = -EINVAL;
	}
out:
	crypt_safe_memzero(&hdr, sizeof(hdr));

	return r;
}
```

`_crypt_load_luks` 先用未加锁版本读取接口识别头版本，若调用方指定的类型与实际版本冲突则拒绝；检测为 LUKS1 时把 PBKDF 强制重置为 `pbkdf2`，随后读头、设置哈希并构造密码规格，对 LUKS2 损坏场景给出修复提示。该函数集中体现了版本分派与 2.8.9 对 LUKS1 的兼容修复。

### 2. 认证标签必须配套完整性保护

原文件 `lib/setup.c` L1856-1882：
```c
static int LUKS2_check_encryption_params(struct crypt_device *cd,
	const char *cipher,
	const char *cipher_mode,
	const char *integrity,
	size_t required_integrity_key_size,
	size_t volume_key_size,
	const struct crypt_params_luks2 *params,
	const char **ret_integrity,
	size_t *ret_integrity_key_size)
{
	int r, integrity_key_size = 0;

	assert(cipher);
	assert(cipher_mode);
	assert(ret_integrity);

	/* If cipher requires integrity tag, integrity must be used */
	if (INTEGRITY_tag_size(NULL, cipher, cipher_mode) && (!integrity || !strcmp(integrity, "none"))) {
		log_err(cd, _("Cipher %s-%s requires authenticated integrity mode."), cipher, cipher_mode);
		return -EINVAL;
	}

	if (integrity) {
		if (params->integrity_params) {
			/* Standalone dm-integrity must not be used */
			if (params->integrity_params->integrity)
				return -EINVAL;
```

`LUKS2_check_encryption_params` 开头检查密码规格是否需要认证标签，若需要但完整性参数缺失或为 `none` 则返回格式错误并给出提示；随后还拒绝独立完整性设备与尚未支持的日志加密或日志 MAC 组合。节选止于禁用行之前，保留了核心拒绝逻辑。

### 3. 完整性密钥长度、剩余卷密钥与密码检查

原文件 `lib/setup.c` L1884-1924：
```c
			if (params->integrity_params->journal_crypt ||
			params->integrity_params->journal_integrity)
				return -ENOTSUP;
		}
		if (!INTEGRITY_tag_size(integrity, cipher, cipher_mode)) {
			/* merge "none" string into NULL to make branching logic is easier */
			if (!strcmp(integrity, "none"))
				integrity = NULL;
			else
				return -EINVAL;
		}
		integrity_key_size = INTEGRITY_key_size(integrity, required_integrity_key_size);
		if ((integrity_key_size < 0) || (integrity_key_size >= (int)volume_key_size) ||
		    (integrity_key_size && (volume_key_size - integrity_key_size) < LUKS2_MIN_KEYSLOT_KEY_BYTES)) {
			log_err(cd, _("Volume key is too small for encryption with integrity extensions."));
			return -EINVAL;
		}
		if (integrity_key_size && integrity_key_size < LUKS2_MIN_INTEGRITY_KEY_BYTES) {
			log_err(cd, _("Integrity key size is too small."));
			return -EINVAL;
		}

		if (integrity && integrity_key_size == 0 && !crypt_cipher_aead_known(cipher, cipher_mode, integrity, volume_key_size))
			log_err(cd, _("Cipher %s-%s (key size %zd bits) is not recognized as a known authenticated cipher, activation could fail."),
				cipher, cipher_mode, volume_key_size * 8);
	}

	if ((!integrity || integrity_key_size) && !crypt_cipher_wrapped_key(cipher, cipher_mode) &&
	    !INTEGRITY_tag_size(NULL, cipher, cipher_mode)) {
		r = crypt_check_cipher(cd, volume_key_size - integrity_key_size,
				      cipher, cipher_mode);
		if (r < 0)
			return r;
	}

	*ret_integrity = integrity;
	if (ret_integrity_key_size)
		*ret_integrity_key_size = required_integrity_key_size ? integrity_key_size : 0;

	return 0;
}
```

代码继续检查 `integrity` 字符串与标签大小、计算完整性密钥长度，要求其小于卷密钥长度且剩余部分至少 8 字节、完整性密钥自身至少 16 字节，并在需要时调用 `crypt_check_cipher` 校验密码。该组规则与 JSON 段的完整性约束前后呼应，同时保护新卷创建与已有卷校验。

### 4. 加密扇区大小校验

原文件 `lib/setup.c` L1926-1972：
```c
static int LUKS2_check_encryption_sector(struct crypt_device *cd, uint64_t device_size_bytes,
		uint64_t data_offset_bytes, uint32_t sector_size, bool modify_sector_size,
		bool verify_data_area_alignment, uint32_t *ret_sector_size)
{
	uint64_t dmc_flags;

	assert(ret_sector_size);

	if (sector_size < SECTOR_SIZE || sector_size > MAX_SECTOR_SIZE ||
	    NOTPOW2(sector_size)) {
		log_err(cd, _("Unsupported encryption sector size."));
		return -EINVAL;
	}

	if (sector_size != SECTOR_SIZE && !dm_flags(cd, DM_CRYPT, &dmc_flags) &&
	    !(dmc_flags & DM_SECTOR_SIZE_SUPPORTED)) {
		if (modify_sector_size) {
			log_dbg(cd, "dm-crypt does not support encryption sector size option. Reverting to 512 bytes.");
			sector_size = SECTOR_SIZE;
		} else
			log_std(cd, _("WARNING: The device activation will fail, dm-crypt is missing "
				      "support for requested encryption sector size.\n"));
	}

	if (modify_sector_size) {
		if (data_offset_bytes && MISALIGNED(data_offset_bytes, sector_size)) {
			log_dbg(cd, "Data offset not aligned to sector size. Reverting to 512 bytes.");
			sector_size = SECTOR_SIZE;
		} else if (MISALIGNED(device_size_bytes - data_offset_bytes, sector_size)) {
			/* underflow does not affect misalignment checks */
			log_dbg(cd, "Device size is not aligned to sector size. Reverting to 512 bytes.");
			sector_size = SECTOR_SIZE;
		}
	}

	/* underflow does not affect misalignment checks */
	if (verify_data_area_alignment &&
	    sector_size > SECTOR_SIZE &&
	    MISALIGNED(device_size_bytes - data_offset_bytes, sector_size)) {
	       log_err(cd, _("Device size is not aligned to requested sector size."));
	       return -EINVAL;
	}

	*ret_sector_size = sector_size;

	return 0;
}
```

`LUKS2_check_encryption_sector` 要求扇区大小在 512 到上限之间且为 2 的幂，检查设备映射器是否支持指定扇区大小，不支持时给出警告并回退，同时校验数据区对齐。扇区大小既影响内核映射，也影响 LUKS2 段中的 `sector_size` 字段。

### 5. 密钥槽销毁的统一分派

原文件 `lib/setup.c` L5036-5061：
```c
int crypt_keyslot_destroy(struct crypt_device *cd, int keyslot)
{
	crypt_keyslot_info ki;
	int r;

	log_dbg(cd, "Destroying keyslot %d.", keyslot);

	if ((r = onlyLUKSunrestricted(cd)))
		return r;

	ki = crypt_keyslot_status(cd, keyslot);
	if (ki == CRYPT_SLOT_INVALID) {
		log_err(cd, _("Key slot %d is invalid."), keyslot);
		return -EINVAL;
	}

	if (isLUKS1(cd->type)) {
		if (ki == CRYPT_SLOT_INACTIVE) {
			log_err(cd, _("Keyslot %d is not active."), keyslot);
			return -EINVAL;
		}
		return LUKS_del_key(keyslot, &cd->u.luks1.hdr, cd);
	}

	return LUKS2_keyslot_wipe(cd, &cd->u.luks2.hdr, keyslot);
}
```

`crypt_keyslot_destroy` 按卷类型分派销毁动作，LUKS1 调用删除密钥槽接口，LUKS2 调用密钥槽擦除接口。统一入口避免调用方绕过擦除或错误处理不同格式的槽位销毁。

## 二、卷密钥密钥环、设备锁与块设备读写

### 6. 卷密钥在内核密钥环中的冲突检测

原文件 `lib/setup.c` L7715-7761：
```c
static bool crypt_volume_key_kernel_conflict(struct crypt_device *cd, const struct volume_key *vk)
{
	key_serial_t kid, kid_in_cd;

	/* this is invalid use of the function so return true to stop the key upload */
	if (!cd || !vk || !crypt_volume_key_description(vk) || crypt_volume_key_kernel_key_type(vk) == INVALID_KEY)
		return true;

	kid = keyring_request_key_id(crypt_volume_key_kernel_key_type(vk),
				     crypt_volume_key_description(vk));

	/* key was unreachable from thread keyring tree */
	if (kid < 0)
		return false;

	log_dbg(cd, "Key (type %s, name %s) reachable in keyring search tree.",
		key_type_name(crypt_volume_key_kernel_key_type(vk)),
		crypt_volume_key_description(vk));

	/* key was reachable and current context does not have intermediary keyring yet */
	if (!cd->keyring_description) {
		log_dbg(cd, "Per context keyring is missing.");
		return true;
	}

	kid_in_cd = keyring_search_key_id(cd->keyring_id, crypt_volume_key_kernel_key_type(vk),
					    crypt_volume_key_description(vk));
	if (kid_in_cd < 0) {
		log_dbg(cd, "keyring_search_key_id failed with errno %d.", errno);
		log_dbg(cd, "Key (type %s, name %s) is missing in %s keyring.",
			    key_type_name(crypt_volume_key_kernel_key_type(vk)),
			    crypt_volume_key_description(vk),
			    cd->keyring_description);
		return true;
	}

	if (kid_in_cd != kid) {
		log_dbg(cd, "Duplicate key (type %s, name %s) reachable from keyring tree and %s keyring.",
			    key_type_name(crypt_volume_key_kernel_key_type(vk)),
			    crypt_volume_key_description(vk),
			    cd->keyring_description);

		return true;
	}

	return false;
}
```

`crypt_volume_key_kernel_conflict` 检查同 UUID 的密钥是否已存在于内核密钥环：若没有按上下文的专用密钥环、键不在该密钥环中或键编号不同，都判定为冲突。该逻辑防止不同卷或不同上下文误用已有键，对应发布说明中的冲突检测修复。

### 7. 卷密钥写入密钥环的描述生成与类型选择

原文件 `lib/setup.c` L7764-7826：
```c
int crypt_volume_key_load_in_keyring(struct crypt_device *cd, struct volume_key *vk)
{
	key_serial_t keyring_id;
	char *keyring_description;
	char rnd[4];
	const char *uuid;

	if (!vk || !cd)
		return -EINVAL;

	if (!crypt_volume_key_description(vk)) {
		log_dbg(cd, "Invalid key description");
		return -EINVAL;
	}

	if (crypt_volume_key_kernel_conflict(cd, vk)) {
		log_err(cd, _("Failed to load key in kernel keyring."));
		return -EINVAL;
	}

	if (!cd->keyring_description) {
		uuid = crypt_get_uuid(cd);
		if (!uuid)
			return -EINVAL;

		if (crypt_random_get(cd, rnd, sizeof(rnd), CRYPT_RND_NORMAL) < 0)
			return -EINVAL;

		if (asprintf(&keyring_description, "cryptsetup-%.8s-%02x%02x%02x%02x",
			     uuid, (unsigned char)rnd[0], (unsigned char)rnd[1],
			     (unsigned char)rnd[2], (unsigned char)rnd[3]) < 0)
			return -ENOMEM;

		log_dbg(cd, "Loading key (type keyring, name %s) in thread keyring.", keyring_description);
		keyring_id = keyring_add_key_in_thread_keyring(KEYRING_KEY, keyring_description, NULL, 0);
		if (keyring_id < 0) {
			free(keyring_description);
			log_dbg(cd, "keyring_add_key_in_thread_keyring failed (error %d)", errno);
			log_err(cd, _("Failed to load key in kernel keyring."));
			return -EINVAL;
		}
		cd->keyring_id = keyring_id;
		cd->keyring_description = keyring_description;
	}

	log_dbg(cd, "Loading key (type logon, name %s) in %s keyring.",
		crypt_volume_key_description(vk), cd->keyring_description);

	if (crypt_volume_key_upload_kernel_key(vk, cd->keyring_id)) {
		if (crypt_volume_key_loaded_in_keyring(cd, vk)) {
			crypt_set_key_in_keyring(cd, 1);
			return 0;
		} else {
			crypt_volume_key_drop_uploaded_kernel_key(cd, vk);
			log_err(cd, _("Failed to load key in kernel keyring."));
			return -EINVAL;
		}
	} else {
		log_dbg(cd, "keyring_add_key_to_keyring failed (error %d)", errno);
		log_err(cd, _("Failed to load key in kernel keyring."));
		return -EINVAL;
	}
}
```

`crypt_volume_key_load_in_keyring` 生成 `cryptsetup-<uuid8>-<四字节随机十六进制>` 描述，按标志把密钥加入线程或用户密钥环，并以日志型键保存卷密钥，同时区分“已加载”与真正失败。描述格式与键类型是静态检索 `/proc/keys` 时最直接的线索。

### 8. 取消链接失败后的密钥失效

原文件 `lib/setup.c` L7965-8006：
```c
void crypt_unlink_key_by_description_from_keyring(struct crypt_device *cd,
		const char *key_description,
		key_type_t ktype)
{
	key_serial_t kid;
	const char *type_name = key_type_name(ktype);

	if (!key_description || !type_name)
		return;

	log_dbg(cd, "Requesting kernel key %s (type %s).", key_description, type_name);

	crypt_set_key_in_keyring(cd, 0);

	kid = keyring_request_key_id(ktype, key_description);
	if (kid == -ENOTSUP) {
		log_dbg(cd, "Kernel keyring features disabled.");
		return;
	} else if (kid < 0) {
		log_dbg(cd, "keyring_request_key_id failed with errno %d.", errno);
		return;
	}

	while (kid >= 0) {
		if (!cd->keyring_id || !unlink_key_from_keyring(cd, kid, cd->keyring_id)) {
			/*
			 * If the key was not loaded by a current context but it is still
			 * reachable from the keyring tree, invalidate it. It searches
			 * thread-specific keyring, process-specific keyring, and
			 * then session keyring.
			 */
			log_dbg(cd, "Invalidating volume key (id: %" PRIi32 ").", kid);

			if (keyring_invalidate_key(kid)) {
				log_dbg(cd, "keyring_invalidate_key failed with errno %d.", errno);
				return;
			}
		}

		kid = keyring_request_key_id(ktype, key_description);
	}
}
```

`crypt_unlink_key_by_description_from_keyring` 尝试从密钥环移除指定描述的键，若无法取消链接则尝试使键失效，并记录结果。该路径对应挂起或停用时清理卷密钥的边界，防止映射停止后旧键继续留在密钥环。

### 9. 锁获取与句柄验证

原文件 `lib/utils_device_locking.c` L296-342：
```c
static int acquire_and_verify(struct crypt_device *cd, struct device *device, const char *resource, int flock_op, struct crypt_lock_handle **lock)
{
	int r;
	struct crypt_lock_handle *h;

	if (device && resource)
		return -EINVAL;

	if (!(h = malloc(sizeof(*h))))
		return -ENOMEM;

	do {
		r = device ? acquire_lock_handle(cd, device, h) : acquire_lock_handle_by_name(cd, resource, h);
		if (r < 0)
			break;

		if (flock(h->flock_fd, flock_op)) {
			log_dbg(cd, "Flock on fd %d failed with errno %d.", h->flock_fd, errno);
			r = (errno == EWOULDBLOCK) ? -EBUSY : -EINVAL;
			release_lock_handle(cd, h);
			break;
		}

		log_dbg(cd, "Verifying lock handle for %s.", device ? device_path(device) : resource);

		/*
		 * check whether another libcryptsetup process removed resource file before this
		 * one managed to flock() it. See release_lock_handle() for details
		 */
		r = verify_lock_handle(h);
		if (r < 0) {
			if (flock(h->flock_fd, LOCK_UN))
				log_dbg(cd, "flock on fd %d failed.", h->flock_fd);
			release_lock_handle(cd, h);
			log_dbg(cd, "Lock handle verification failed.");
		}
	} while (r == -EAGAIN);

	if (r < 0) {
		free(h);
		return r;
	}

	*lock = h;

	return 0;
}
```

`acquire_and_verify` 对锁文件执行 `flock`，把 `EWOULDBLOCK` 转换为 `-EBUSY`，取得锁后验证资源文件是否仍与句柄对应，避免把锁加在已被替换的 inode 上。这个验证步骤让锁在设备重开或路径替换后仍然可靠。

### 10. 读写锁重入与升级

原文件 `lib/utils_device_locking.c` L344-403：
```c
int device_read_lock_internal(struct crypt_device *cd, struct device *device)
{
	int r;
	struct crypt_lock_handle *h;

	if (!device)
		return -EINVAL;

	h = device_get_lock_handle(device);

	if (device_locked(h)) {
		device_lock_inc(h);
		log_dbg(cd, "Device %s READ lock (or higher) already held.", device_path(device));
		return 0;
	}

	log_dbg(cd, "Acquiring read lock for device %s.", device_path(device));

	r = acquire_and_verify(cd, device, NULL, LOCK_SH, &h);
	if (r < 0)
		return r;

	h->type = DEV_LOCK_READ;
	h->refcnt = 1;
	device_set_lock_handle(device, h);

	log_dbg(cd, "Device %s READ lock taken.", device_path(device));

	return 0;
}

int device_write_lock_internal(struct crypt_device *cd, struct device *device)
{
	int r;
	struct crypt_lock_handle *h;

	if (!device)
		return -EINVAL;

	h = device_get_lock_handle(device);

	if (device_locked(h)) {
		log_dbg(cd, "Device %s WRITE lock already held.", device_path(device));
		return device_lock_inc(h);
	}

	log_dbg(cd, "Acquiring write lock for device %s.", device_path(device));

	r = acquire_and_verify(cd, device, NULL, LOCK_EX, &h);
	if (r < 0)
		return r;

	h->type = DEV_LOCK_WRITE;
	h->refcnt = 1;
	device_set_lock_handle(device, h);

	log_dbg(cd, "Device %s WRITE lock taken.", device_path(device));

	return 1;
}
```

读锁内部函数在已持锁时递增引用计数，写锁内部函数在已有读锁时尝试升级并返回一表示升级成功。重入计数与升级语义使同一进程内的多层调用不会互相死锁，同时保证写操作获得独占。

### 11. 设备容量检查

原文件 `lib/utils_device.c` L722-757：
```c
int device_check_size(struct crypt_device *cd,
		      struct device *device,
		      uint64_t req_offset, int falloc)
{
	int r;
	uint64_t dev_size;

	if (device_size(device, &dev_size)) {
		log_dbg(cd, "Cannot get device size for device %s.", device_path(device));
		return -EIO;
	}

	log_dbg(cd, "Device size %" PRIu64 ", offset %" PRIu64 ".", dev_size, req_offset);

	if (req_offset > dev_size) {
		/* If it is header file, increase its size */
		if (falloc) {
			if (!(r = device_fallocate(device, req_offset)))
				return 0;

			/* posix_fallocate returns positive errno on error */
			if (r > 0) {
				log_err(cd, _("Cannot grow %s to %" PRIu64 " bytes (%s)."),
					device_path(device), req_offset, strerror(r));
				return -EINVAL;
			}
		}

		log_err(cd, _("Device %s is too small. Need at least %" PRIu64 " bytes."),
			device_path(device), req_offset);
		return -EINVAL;
	}

	return 0;
}

```

`device_check_size` 计算设备容量是否覆盖所需偏移与长度，并在不足时返回明确错误；它被格式化、打开与调整大小等路径复用，是设备空间约束的统一检查点。

### 12. 块对齐写入与边界读改写

原文件 `lib/utils_io.c` L87-138：
```c
ssize_t write_blockwise(int fd, size_t bsize, size_t alignment,
			void *orig_buf, size_t length)
{
	void *hangover_buf = NULL, *buf = NULL;
	size_t hangover, solid;
	ssize_t r, ret = -1;

	if (fd == -1 || !orig_buf || !bsize || !alignment)
		return -1;

	hangover = length % bsize;
	solid = length - hangover;

	if ((size_t)orig_buf & (alignment - 1)) {
		if (posix_memalign(&buf, alignment, length))
			return -1;
		memcpy(buf, orig_buf, length);
	} else
		buf = orig_buf;

	if (solid) {
		r = write_buffer(fd, buf, solid);
		if (r < 0 || r != (ssize_t)solid)
			goto out;
	}

	if (hangover) {
		if (posix_memalign(&hangover_buf, alignment, bsize))
			goto out;
		memset(hangover_buf, 0, bsize);

		r = read_buffer(fd, hangover_buf, bsize);
		if (r < 0)
			goto out;

		if (lseek(fd, -(off_t)r, SEEK_CUR) < 0)
			goto out;

		memcpy(hangover_buf, (char*)buf + solid, hangover);

		r = write_buffer(fd, hangover_buf, bsize);
		if (r < 0 || r < (ssize_t)hangover)
			goto out;
	}
	ret = length;
out:
	free(hangover_buf);
	if (buf != orig_buf)
		free(buf);
	return ret;
}

```

`write_blockwise` 把写入请求按块大小与对齐拆分，必要时先读取边界块、合并后写回，循环直到全部数据写入完成。块对齐写入保证对裸设备的头、密钥槽区与数据区访问不会因非对齐或短写造成部分更新。

## 三、其他卷格式与完整性、校验检查

### 13. 完整性标签长度与算法参数

原文件 `lib/integrity/integrity.c` L179-224：
```c
int INTEGRITY_hash_tag_size(const char *integrity)
{
	char hash[MAX_CIPHER_LEN];
	int r;

	if (!integrity)
		return 0;

	if (!strcmp(integrity, "crc32") || !strcmp(integrity, "crc32c"))
		return 4;

	if (!strcmp(integrity, "xxhash64"))
		return 8;

	r = sscanf(integrity, "hmac(%" MAX_CIPHER_LEN_STR "[^)]", hash);
	if (r != 1)
		r = sscanf(integrity, "phmac(%" MAX_CIPHER_LEN_STR "[^)]", hash);
	if (r == 1)
		r = crypt_hash_size(hash);
	else
		r = crypt_hash_size(integrity);

	return r < 0 ? 0 : r;
}

int INTEGRITY_tag_size(const char *integrity,
		       const char *cipher,
		       const char *cipher_mode)
{
	int iv_tag_size = 0, auth_tag_size = 0;

	if (!cipher_mode)
		iv_tag_size = 0;
	else if (!strcmp(cipher_mode, "xts-random"))
		iv_tag_size = 16;
	else if (!strcmp(cipher_mode, "gcm-random"))
		iv_tag_size = 12;
	else if (!strcmp(cipher_mode, "ccm-random"))
		iv_tag_size = 8;
	else if (!strcmp(cipher_mode, "ctr-random"))
		iv_tag_size = 16;
	else if (!strcmp(cipher, "aegis256") && !strcmp(cipher_mode, "random"))
		iv_tag_size = 32;
	else if (!strcmp(cipher_mode, "random"))
		iv_tag_size = 16;

```

`INTEGRITY_hash_tag_size` 与 `INTEGRITY_tag_size` 根据完整性算法和密码规格返回标签长度，供格式化、参数校验与设备映射计算使用。节选避开后续禁用行，只保留标签长度计算与算法判断部分。

### 14. 完整性设备映射参数构造

原文件 `lib/integrity/integrity.c` L253-288：
```c
int INTEGRITY_create_dmd_device(struct crypt_device *cd,
		       const struct crypt_params_integrity *params,
		       struct volume_key *vk,
		       struct volume_key *journal_crypt_key,
		       struct volume_key *journal_mac_key,
		       struct crypt_dm_active_device *dmd,
		       uint32_t flags, uint32_t sb_flags)
{
	int r;

	if (!dmd)
		return -EINVAL;

	*dmd = (struct crypt_dm_active_device) {
		.flags = flags,
	};

	/* Workaround for kernel dm-integrity table bug */
	if (sb_flags & SB_FLAG_RECALCULATING)
		dmd->flags |= CRYPT_ACTIVATE_RECALCULATE;

	if (sb_flags & SB_FLAG_INLINE)
		dmd->flags |= (CRYPT_ACTIVATE_NO_JOURNAL | CRYPT_ACTIVATE_INLINE_MODE);

	r = INTEGRITY_data_sectors(cd, INTEGRITY_metadata_device(cd),
				   crypt_get_data_offset(cd) * SECTOR_SIZE, &dmd->size);
	if (r < 0)
		return r;

	return dm_integrity_target_set(cd, &dmd->segment, 0, dmd->size,
			INTEGRITY_metadata_device(cd), crypt_data_device(cd),
			crypt_get_integrity_tag_size(cd), crypt_get_data_offset(cd),
			crypt_get_sector_size(cd), vk, journal_crypt_key,
			journal_mac_key, params);
}

```

`INTEGRITY_create_dmd_device` 根据已读取的超级块与调用参数构造设备映射设备对象，设置算法、标签、扇区与密钥等字段，为激活或格式化提供统一描述。该函数把 integrity 元数据转换为内核映射参数。

### 15. verity 参数校验、根哈希与 FEC 修复路径

原文件 `lib/verity/verity.c` L241-287：
```c
int VERITY_verify_params(struct crypt_device *cd,
	struct crypt_params_verity *hdr,
	bool signed_root_hash,
	struct device *fec_device,
	struct volume_key *root_hash)
{
	bool userspace_verification;
	int r;
	unsigned int fec_errors = 0;

	assert(cd);
	assert(hdr);
	assert(root_hash);

	log_dbg(cd, "Verifying VERITY device using hash %s.",
		hdr->hash_name);

	userspace_verification = hdr->flags & CRYPT_VERITY_CHECK_HASH;

	if (userspace_verification && signed_root_hash) {
		log_err(cd, _("Root hash signature verification is not supported."));
		return -EINVAL;
	}

	if ((hdr->flags & CRYPT_VERITY_ROOT_HASH_SIGNATURE) && !signed_root_hash) {
		log_err(cd, _("Root hash signature required."));
		return -EINVAL;
	}

	if (!userspace_verification)
		return 0;

	log_dbg(cd, "Verification of VERITY data in userspace required.");
	r = VERITY_verify(cd, hdr, crypt_volume_key_get_key(root_hash),
			  crypt_volume_key_length(root_hash));

	if ((r == -EPERM || r == -EFAULT) && fec_device) {
		log_dbg(cd, "Verification failed, trying to repair with FEC device.");
		if (VERITY_FEC_process(cd, hdr, fec_device, 1, &fec_errors) < 0)
			log_err(cd, _("Errors cannot be repaired with FEC device."));
		else if (fec_errors)
			log_err(cd, _("Found %u repairable errors with FEC device."),
				fec_errors);
	}

	return r;
}
```

`VERITY_verify_params` 检查用户态校验与签名根哈希是否矛盾、所需签名根哈希是否存在，在用户态校验失败为权限或访存错误且提供 FEC 设备时尝试纠删修复并统计可修复错误数。它把校验模式、签名要求与冗余修复串在同一入口。

### 16. FEC 参数校验与纠删处理

原文件 `lib/verity/verity_fec.c` L192-280：
```c
static int VERITY_FEC_validate(struct crypt_device *cd, struct crypt_params_verity *params)
{
	if (params->data_block_size != params->hash_block_size) {
		log_err(cd, _("Block sizes must match for FEC."));
		return -EINVAL;
	}

	if (params->fec_roots > FEC_RSM - FEC_MIN_RSN ||
		params->fec_roots < FEC_RSM - FEC_MAX_RSN) {
		log_err(cd, _("Invalid number of parity bytes."));
		return -EINVAL;
	}

	return 0;
}

int VERITY_FEC_process(struct crypt_device *cd,
		      struct crypt_params_verity *params,
		      struct device *fec_device, int check_fec,
		      unsigned int *errors)
{
	int r = -EIO, fd = -1;
	size_t ninputs = FEC_INPUT_DEVICES;
	struct fec_input_device inputs[FEC_INPUT_DEVICES] = {
		{
			.device = crypt_data_device(cd),
			.fd = -1,
			.start = 0,
			.count =  params->data_size * params->data_block_size
		},{
			.device = crypt_metadata_device(cd),
			.fd = -1,
			.start = VERITY_hash_offset_block(params) * params->data_block_size,
			.count = (VERITY_FEC_blocks(cd, fec_device, params) - params->data_size) * params->data_block_size
		}
	};

	/* validate parameters */
	r = VERITY_FEC_validate(cd, params);
	if (r < 0)
		return r;

	if (!inputs[0].count) {
		log_err(cd, _("Invalid FEC segment length."));
		return -EINVAL;
	}
	if (!inputs[1].count)
		ninputs--;

	if (check_fec)
		fd = open(device_path(fec_device), O_RDONLY);
	else
		fd = open(device_path(fec_device), O_RDWR);

	if (fd == -1) {
		log_err(cd, _("Cannot open device %s."), device_path(fec_device));
		goto out;
	}

	if (lseek(fd, params->fec_area_offset, SEEK_SET) < 0) {
		log_dbg(cd, "Cannot seek to requested position in FEC device.");
		goto out;
	}

	/* input devices */
	inputs[0].fd = open(device_path(inputs[0].device), O_RDONLY);
	if (inputs[0].fd == -1) {
		log_err(cd, _("Cannot open device %s."), device_path(inputs[0].device));
		goto out;
	}
	inputs[1].fd = open(device_path(inputs[1].device), O_RDONLY);
	if (inputs[1].fd == -1) {
		log_err(cd, _("Cannot open device %s."), device_path(inputs[1].device));
		goto out;
	}

	r = FEC_process_inputs(cd, params, inputs, ninputs, fd, check_fec, errors);
out:
	if (inputs[0].fd != -1)
		close(inputs[0].fd);
	if (inputs[1].fd != -1)
		close(inputs[1].fd);
	if (fd != -1)
		close(fd);

	return r;
}

/* All blocks that are covered by FEC */
```

`VERITY_FEC_validate` 校验根节点数位于 231 到 253 之间、符号数固定为 255，`VERITY_FEC_process` 按交错布局读取数据与校验块并执行 Reed-Solomon 纠删处理。FEC 为 verity 哈希树提供有限冗余恢复能力，参数上限限制冗余规模。

### 17. BITLK 密钥派生

原文件 `lib/bitlk/bitlk.c` L1133-1206：
```c
static int bitlk_kdf(const char *password,
		     size_t passwordLen,
		     bool recovery,
		     const uint8_t *salt,
		     struct volume_key **vk)
{
	struct bitlk_kdf_data kdf = {};
	struct crypt_hash *hd = NULL;
	int len = 0;
	char16_t *utf16Password = NULL;
	size_t utf16Len = 0;
	int i = 0;
	int r = 0;

	if (!password)
		return -EINVAL;

	memcpy(kdf.salt, salt, 16);

	r = crypt_hash_init(&hd, BITLK_KDF_HASH);
	if (r < 0)
		return r;
	len = crypt_hash_size(BITLK_KDF_HASH);
	if (len < 0) {
		crypt_hash_destroy(hd);
		return len;
	}

	if (!recovery) {
		/* passphrase: convert to UTF-16 first, then sha256(sha256(pw)) */
		utf16Password = crypt_safe_alloc(sizeof(char16_t) * (passwordLen + 1));
		if (!utf16Password) {
			r = -ENOMEM;
			goto out;
		}
		r = crypt_utf8_to_utf16(&utf16Password, &utf16Len, CONST_CAST(char*)password, passwordLen);
		if (r < 0)
			goto out;

		crypt_hash_write(hd, (char*)utf16Password, utf16Len);
		r = crypt_hash_final(hd, kdf.initial_sha256, len);
		if (r < 0)
			goto out;

		crypt_hash_write(hd, kdf.initial_sha256, len);
		r = crypt_hash_final(hd, kdf.initial_sha256, len);
		if (r < 0)
			goto out;
	} else {
		/* recovery passphrase: already converted in #get_recovery_key, now just sha256(rpw) */
		crypt_hash_write(hd, password, passwordLen);
		r = crypt_hash_final(hd, kdf.initial_sha256, len);
		if (r < 0)
			goto out;
	}

	for (i = 0; i < BITLK_KDF_ITERATION_COUNT; i++) {
		crypt_hash_write(hd, (const char*) &kdf, sizeof(kdf));
		r = crypt_hash_final(hd, kdf.last_sha256, len);
		if (r < 0)
			goto out;
		kdf.count = cpu_to_le64(le64_to_cpu(kdf.count) + 1);
	}

	*vk = crypt_alloc_volume_key(len, kdf.last_sha256);

out:
	crypt_safe_memzero(&kdf, sizeof(kdf));
	crypt_safe_free(utf16Password);
	if (hd)
		crypt_hash_destroy(hd);
	return r;
}

```

`bitlk_kdf` 按 BITLK 元数据选择哈希与迭代参数，通常使用 `sha256` 与 0x100000 次迭代派生密钥，并检查输出长度与错误返回。该函数位于恢复密钥、启动密钥与口令解锁路径的共同底层。

### 18. TCRYPT 解密头初始化

原文件 `lib/tcrypt/tcrypt.c` L520-631：
```c
static int TCRYPT_init_hdr(struct crypt_device *cd,
			   struct tcrypt_phdr *hdr,
			   struct crypt_params_tcrypt *params)
{
	unsigned char *pwd = NULL;
	size_t passphrase_size, max_passphrase_size;
	char *key = NULL;
	unsigned int i, iterations;
	int r = -EPERM, keyfiles_pool_length;

	pwd = crypt_safe_alloc(VCRYPT_KEY_POOL_LEN);
	key = crypt_safe_alloc(TCRYPT_HDR_KEY_LEN);
	if (!pwd || !key) {
		r = -ENOMEM;
		goto out;
	}

	if (params->flags & CRYPT_TCRYPT_VERA_MODES &&
	    params->passphrase_size > TCRYPT_KEY_POOL_LEN) {
		/* Really. Keyfile pool length depends on passphrase size in Veracrypt. */
		max_passphrase_size = VCRYPT_KEY_POOL_LEN;
		keyfiles_pool_length = VCRYPT_KEY_POOL_LEN;
	} else {
		max_passphrase_size = TCRYPT_KEY_POOL_LEN;
		keyfiles_pool_length = TCRYPT_KEY_POOL_LEN;
	}

	if (params->keyfiles_count)
		passphrase_size = max_passphrase_size;
	else
		passphrase_size = params->passphrase_size;

	if (params->passphrase_size > max_passphrase_size) {
		log_err(cd, _("Maximum TCRYPT passphrase length (%zu) exceeded."),
			      max_passphrase_size);
		goto out;
	}

	/* Calculate pool content from keyfiles */
	for (i = 0; i < params->keyfiles_count; i++) {
		r = TCRYPT_pool_keyfile(cd, pwd, params->keyfiles[i], keyfiles_pool_length);
		if (r < 0)
			goto out;
	}

	/* If provided password, combine it with pool */
	for (i = 0; i < params->passphrase_size; i++)
		pwd[i] += params->passphrase[i];

	r = -EPERM;
	for (i = 0; tcrypt_kdf[i].name; i++) {
		if (params->hash_name && !strstr(tcrypt_kdf[i].hash, params->hash_name))
			continue;
		if (!(params->flags & CRYPT_TCRYPT_LEGACY_MODES) && tcrypt_kdf[i].legacy)
			continue;
		if (!(params->flags & CRYPT_TCRYPT_VERA_MODES) && tcrypt_kdf[i].veracrypt)
			continue;
		if ((params->flags & CRYPT_TCRYPT_VERA_MODES) && params->veracrypt_pim) {
			/* Do not try TrueCrypt modes if we have PIM value */
			if (!tcrypt_kdf[i].veracrypt)
				continue;
			/* adjust iterations to given PIM cmdline parameter */
			iterations = tcrypt_kdf[i].veracrypt_pim_const +
				    (tcrypt_kdf[i].veracrypt_pim_mult * params->veracrypt_pim);
		} else
			iterations = tcrypt_kdf[i].iterations;
		/* Derive header key */
		log_dbg(cd, "TCRYPT: trying KDF: %s-%s-%d%s.",
			tcrypt_kdf[i].name, tcrypt_kdf[i].hash, tcrypt_kdf[i].iterations,
			params->veracrypt_pim && tcrypt_kdf[i].veracrypt ? "-PIM" : "");
		r = crypt_pbkdf(tcrypt_kdf[i].name, tcrypt_kdf[i].hash,
				(char*)pwd, passphrase_size,
				hdr->salt, TCRYPT_HDR_SALT_LEN,
				key, TCRYPT_HDR_KEY_LEN,
				iterations, 0, 0);
		if (r < 0) {
			log_verbose(cd, _("PBKDF2 hash algorithm %s not available, skipping."),
				      tcrypt_kdf[i].hash);
			r = -EPERM;
			continue;
		}

		/* Decrypt header */
		r = TCRYPT_decrypt_hdr(cd, hdr, key, params);
		if (r == -ENOENT) {
			r = -EPERM;
			continue;
		}
		if (r != -EPERM)
			break;
	}

	if (r < 0)
		goto out;

	r = TCRYPT_hdr_from_disk(cd, hdr, params, i, r);
	if (!r) {
		log_dbg(cd, "TCRYPT: Magic: %s, Header version: %d, req. %d, sector %d"
			", mk_offset %" PRIu64 ", hidden_size %" PRIu64
			", volume size %" PRIu64, tcrypt_kdf[i].veracrypt ?
			VCRYPT_HDR_MAGIC : TCRYPT_HDR_MAGIC,
			(int)hdr->d.version, (int)hdr->d.version_tc, (int)hdr->d.sector_size,
			hdr->d.mk_offset, hdr->d.hidden_volume_size, hdr->d.volume_size);
		log_dbg(cd, "TCRYPT: Header cipher %s-%s, key size %zu",
			params->cipher, params->mode, params->key_size);
	}
out:
	crypt_safe_free(pwd);
	crypt_safe_free(key);
	return r;
}

```

`TCRYPT_init_hdr` 协调多条算法解密头：处理小端交换、去除白化、按瀑布组合逐个解密并验证头签名，失败时继续尝试下一组参数，成功则填充头结构。它展示了 TrueCrypt/VeraCrypt 兼容层对旧格式头部的多假设尝试逻辑。

### 19. FileVault2 密钥解包

原文件 `lib/fvault2/fvault2.c` L203-291：
```c
static int _unwrap_key(
	const void *kek,
	size_t kek_size,
	const void *key_wrapped,
	size_t key_wrapped_size,
	void *key_buf,
	size_t key_buf_size)
{
	/* Algorithm and notation taken from NIST Special Publication 800-38F:
	https://nvlpubs.nist.gov/nistpubs/SpecialPublications/NIST.SP.800-38F.pdf

	This implementation supports only 128-bit KEKs and wrapped keys. */

	int r = 0;
	struct crypt_cipher *cipher = NULL;
	void *cipher_in = NULL;
	void *cipher_out = NULL;
	uint64_t a;
	uint64_t r2;
	uint64_t r3;
	uint64_t t;
	uint64_t r2_prev;

	assert(kek_size == 16 && key_wrapped_size == 24 && key_buf_size == 16);

	r = crypt_cipher_init(&cipher, "aes", "ecb", kek, kek_size);
	if (r < 0)
		goto out;

	cipher_in = crypt_safe_alloc(16);
	if (cipher_in == NULL) {
		r = -ENOMEM;
		goto out;
	}

	cipher_out = crypt_safe_alloc(16);
	if (cipher_out == NULL) {
		r = -ENOMEM;
		goto out;
	}

	/* CHAPTER 6.1, ALGORITHM 2: W^-1(C) */

	/* initialize variables */
	a = ((const uint64_t *)key_wrapped)[0]; /* A = C_1 (see step 1c) */
	r2 = ((const uint64_t *)key_wrapped)[1]; /* R_1 = C_2 (see step 1d) */
	r3 = ((const uint64_t *)key_wrapped)[2]; /* R_2 = C_3 (see step 1d) */

	/* calculate intermediate values for each t = s, ..., 1 (see step 2),
	where s = 6 * (n - 1) (see step 1a) */
	for (t = 6 * (3 - 1); t > 0; t--) {
		/* store current R2 for later assignment (see step 2c) */
		r2_prev = r2;

		/* prepare input for CIPH^{-1}_K (see steps 2a, 2b) */
		((uint64_t *)cipher_in)[0] = a ^ cpu_to_be64(t);
		((uint64_t *)cipher_in)[1] = r3;

		/* A||R2 = CIPH^{-1}_K(...) (see steps 2a, 2b) */
		r = crypt_cipher_decrypt(cipher, cipher_in, cipher_out, 16, NULL, 0);
		if (r < 0)
			goto out;
		a = ((uint64_t *)cipher_out)[0];
		r2 = ((uint64_t *)cipher_out)[1];

		/* assign previous R2 (see step 2c) */
		r3 = r2_prev;
	}

	/* note that A||R_1||R_2 holds the result S (see step 3) */

	/* CHAPTER 6.2, ALGORITHM 4: KW-AD(C) */

	/* check whether MSB_{64}(S) (= A) matches ICV1 (see step 3) */
	if (a != 0xA6A6A6A6A6A6A6A6) {
		r = -EPERM;
		goto out;
	}

	/* return LSB_{128}(S) (= R_1||R_2) (see step 4) */
	((uint64_t *)key_buf)[0] = r2;
	((uint64_t *)key_buf)[1] = r3;
out:
	crypt_safe_free(cipher_in);
	crypt_safe_free(cipher_out);
	if (cipher != NULL)
		crypt_cipher_destroy(cipher);
	return r;
}
```

`_unwrap_key` 按 NIST SP 800-38F 的密钥包装思路实现解包，注释明确该实现只支持 128 位密钥加密密钥与包装密钥，并按尺寸检查输入输出缓冲。它位于 FileVault2 口令解锁与卷密钥恢复的关键路径。

## 四、命令行、JSON 输入限额、辅助检查与手册契约

### 20. luksFormat 动作的参数准备

原文件 `src/cryptsetup.c` L1503-1563：
```c
int luksFormat(struct crypt_device **r_cd, struct crypt_keyslot_context **r_kc)
{
	bool wipe_signatures = false;
	int encrypt_type, r = -EINVAL, integrity_keysize = 0, required_integrity_key_size = 0, fd, created = 0;
	struct stat st;
	const char *header_device, *type;
	char *msg = NULL, *key = NULL;
	char cipher [MAX_CIPHER_LEN], cipher_mode[MAX_CIPHER_LEN], integrity[MAX_CIPHER_LEN];
	size_t keysize, signatures = 0;
	struct crypt_device *cd = NULL;
	struct crypt_params_luks1 params1 = {
		.hash = ARG_STR(OPT_HASH_ID) ?: DEFAULT_LUKS1_HASH,
		.data_alignment = ARG_UINT32(OPT_ALIGN_PAYLOAD_ID),
		.data_device = ARG_SET(OPT_HEADER_ID) ? action_argv[0] : NULL,
	};
	struct crypt_params_luks2 params2 = {
		.data_alignment = params1.data_alignment,
		.data_device = params1.data_device,
		.sector_size = ARG_UINT32(OPT_SECTOR_SIZE_ID),
		.label = ARG_STR(OPT_LABEL_ID),
		.subsystem = ARG_STR(OPT_SUBSYSTEM_ID)
	};
	struct crypt_params_hw_opal opal_params = {
		.user_key_size = DEFAULT_LUKS1_KEYBITS / 8
	};
	struct crypt_params_integrity integrity_params = {};
	void *params;
	struct crypt_keyslot_context *kc = NULL, *new_kc = NULL;

	type = luksType(device_type);
	if (!type)
		type = crypt_get_default_type();

	if (isLUKS2(type)) {
		if (ARG_SET(OPT_HW_OPAL_ONLY_ID) && (ARG_SET(OPT_CIPHER_ID) || ARG_SET(OPT_KEY_SIZE_ID))) {
			log_err(_("OPAL hw-only encryption does not support --cipher and --key-size, options ignored."));
		}

		params = &params2;
	} else if (isLUKS1(type)) {
		params = &params1;

		if (ARG_UINT32(OPT_SECTOR_SIZE_ID) > SECTOR_SIZE) {
			log_err(_("Unsupported encryption sector size."));
			return -EINVAL;
		}

		if (ARG_SET(OPT_INTEGRITY_ID)) {
			log_err(_("Integrity option can be used only for LUKS2 format."));
			return -EINVAL;
		}

		if (ARG_SET(OPT_LUKS2_KEYSLOTS_SIZE_ID) || ARG_SET(OPT_LUKS2_METADATA_SIZE_ID)) {
			log_err(_("Unsupported LUKS2 metadata size options."));
			return -EINVAL;
		}

		if (ARG_SET(OPT_HW_OPAL_ID) || ARG_SET(OPT_HW_OPAL_ONLY_ID)) {
			log_err(_("OPAL is supported only for LUKS2 format."));
			return -EINVAL;
		}
```

`luksFormat` 动作入口解析设备、密码规格、密钥大小、完整性、PBKDF、标签与数据偏移等参数，并准备调用库的格式化接口。节选覆盖动作前半段，未涉及含禁用字面量的后续行；它体现命令行参数如何转成库层调用。

### 21. 令牌 JSON 文件读取与 4 MiB 上限

原文件 `src/utils_luks.c` L161-223：
```c
int tools_read_json_file(const char *file, char **json, size_t *json_size, bool batch_mode)
{
	ssize_t ret;
	int fd, block, r;
	void *buf = NULL;
	bool close_fd = false;

	block = tools_signals_blocked();
	if (block)
		set_int_block(0);

	if (tools_is_stdin(file)) {
		fd = STDIN_FILENO;
		log_dbg("STDIN descriptor JSON read requested.");
	} else {
		log_dbg("File descriptor JSON read requested.");
		fd = open(file, O_RDONLY);
		if (fd < 0) {
			log_err(_("Failed to open file %s in read-only mode."), file);
			r = -EINVAL;
			goto out;
		}
		close_fd = true;
	}

	buf = malloc(LUKS2_MAX_MDA_SIZE);
	if (!buf) {
		r = -ENOMEM;
		goto out;
	}

	if (isatty(fd) && !batch_mode)
		log_std(_("Provide valid LUKS2 token JSON:\n"));

	/* we expect JSON (string) */
	r = 0;
	ret = read_buffer_intr(fd, buf, LUKS2_MAX_MDA_SIZE - 1, &quit);
	if (ret < 0) {
		r = -EIO;
		log_err(_("Failed to read JSON file."));
		goto out;
	}
	check_signal(&r);
	if (r) {
		log_err(_("\nRead interrupted."));
		goto out;
	}

	*json_size = (size_t)ret;
	*json = buf;
	*(*json + ret) = '\0';
out:
	if (block && !quit)
		set_int_block(1);
	if (close_fd)
		close(fd);
	if (r && buf) {
		memset(buf, 0, LUKS2_MAX_MDA_SIZE);
		free(buf);
	}
	return r;
}

```

文件前部定义 JSON 元数据文件上限 4 MiB，`tools_read_json_file` 在读取导入文件时执行文件大小、可读性与 JSON 解析检查并给出错误提示。给外部输入设定固定上限，可以避免超大文件耗尽内存或被误当作合法令牌数据。

### 22. 密钥槽卡方统计与结果分析

原文件 `src/utils_keyslot_check.c` L55-131：
```c
static double chisquared_bytes(unsigned char *N, uint64_t count)
{
	size_t i;
	double f[256] = {0};
	double tmp, t = 0, e = count / (double)ARRAY_SIZE(f);

	for (i = 0; i < count; i++)
		f[N[i]]++;

	for (i = 0; i < ARRAY_SIZE(f); i++) {
		/* t += pow(f[i] - e, 2) / e; */
		tmp = f[i] - e;
		tmp = tmp * tmp;
		tmp = tmp / e;
		t += tmp;
	}

	return t;
}

/*
 * The keyslot area is encrypted, it should contain pseudorandom data.
 * This function performs randomness analysis to detect a possible overwrite
 * with a low-entropy data  (causing keyslot corruption).
 * To limit false positives, it performs these checks:
 *    - splits the keyslot area to 4096-byte blocks
 *    - if the last block is a partial, it uses the last 4096 bytes instead
 *    - with 4096-byte blocks, run Chi-squared test (alpha 0.001 with right tail only)
 *      that expects uniform bytes distribution
 *    - if the test value is larger than the critical value,
 *      it tries to search in 128-byte subblocks
 *    - with 128-byte blocks, run Chi-squared test (alpha 0.0001 with right tail only)
 *      that expects uniform bits distribution
 *
 * Note: this test cannot detect all corruptions and can produce false positives.
 *       It is just a hint for the user.
 */
static void run_analysis(int keyslot, unsigned char *buffer,
			 uint64_t length, uint64_t start,
			 bool *hexdump_hint, int hint_max)
{
	const unsigned int BLOCK = 4096, SUBBLOCK = 128;
	uint64_t ofs, ofs2;
	bool suspected = false;
	int hint_count;

	log_dbg("Keyslot %d [0x%06" PRIx64 " - 0x%06" PRIx64 "] randomness analysis", keyslot, start, start + length);

	for (ofs = 0, hint_count = 0; ofs < length; ofs += BLOCK) {

		/* For the last incomplete block just use the last BLOCK bytes */
		if ((ofs + BLOCK) > length)
			ofs = length - BLOCK;

		/* Chi-squared: 256 buckets (bytes), alpha 0.001, right tail */
		if (chisquared_bytes(buffer + ofs, BLOCK) <= 330.5197)
			continue;

		if (!suspected)
			log_std(_("Keyslot %d binary data could be corrupted.\n"),  keyslot);
		suspected = true;

		for (ofs2 = 0; ofs2 < BLOCK && hint_count < hint_max; ofs2 += SUBBLOCK) {

			/* Chi-squared: 2 buckets (bits), alpha 0.0001, right tail */
			if (chisquared_bits(buffer + ofs + ofs2, SUBBLOCK) <= 15.1367)
				continue;

			if (hint_count < hint_max)
				log_std(_("  Suspected offset: 0x%" PRIx64 "\n"), start + ofs + ofs2);
			*hexdump_hint = true;
			if (++hint_count == hint_max)
				log_std(_("  Subsequent suspected offsets are suppressed.\n"), start + ofs + ofs2);
		}
	}
}

```

`chisquared_bytes` 计算字节分布的卡方值，`run_analysis` 根据统计结果标记密钥槽数据是否呈现异常分布。该辅助工具提供的是启发式线索，不能替代摘要校验或密钥材料检查，其结果需要结合上下文解释。

### 23. SSH 令牌的 PIN 打开流程

原文件 `tokens/ssh/libcryptsetup-token-ssh.c` L67-117：
```c
int cryptsetup_token_open_pin(struct crypt_device *cd, int token, const char *pin,
	size_t pin_size __attribute__((unused)), char **password, size_t *password_len,
	void *usrptr __attribute__((unused)))
{
	int r;
	json_object *jobj_server, *jobj_user, *jobj_path, *jobj_token, *jobj_keypath;
	ssh_key pkey;
	ssh_session ssh;

	jobj_token = get_token_jobj(cd, token);
	if (!jobj_token)
		return -ENOMEM;

	json_object_object_get_ex(jobj_token, "ssh_server", &jobj_server);
	json_object_object_get_ex(jobj_token, "ssh_user",   &jobj_user);
	json_object_object_get_ex(jobj_token, "ssh_path",   &jobj_path);
	json_object_object_get_ex(jobj_token, "ssh_keypath",&jobj_keypath);

	r = ssh_pki_import_privkey_file(json_object_get_string(jobj_keypath), pin, NULL, NULL, &pkey);
	if (r != SSH_OK) {
		json_object_put(jobj_token);
		if (r == SSH_EOF) {
			crypt_log(cd, CRYPT_LOG_ERROR, "Failed to open and import private key.\n");
			return -EINVAL;
		}
		crypt_log(cd, CRYPT_LOG_ERROR, "Failed to import private key (password protected?).\n");
		return -EAGAIN;
	}

	ssh = sshplugin_session_init(cd, json_object_get_string(jobj_server),
				   json_object_get_string(jobj_user));
	if (!ssh) {
		json_object_put(jobj_token);
		ssh_key_free(pkey);
		return -EINVAL;
	}

	r = sshplugin_public_key_auth(cd, ssh, pkey);
	ssh_key_free(pkey);

	if (r == SSH_AUTH_SUCCESS)
		r = sshplugin_download_password(cd, ssh, json_object_get_string(jobj_path),
					      password, password_len);

	ssh_disconnect(ssh);
	ssh_free(ssh);
	json_object_put(jobj_token);

	return r ? -EINVAL : r;
}

```

`cryptsetup_token_open_pin` 读取令牌 JSON 中的服务器、用户、路径与密钥路径参数，通过外部 SSH 程序取得口令并返回给库；令牌还实现版本查询、缓冲释放、导出与 JSON 校验函数。该示例说明外部令牌 ABI 的调用方向，但本文未编译、未加载也未执行它。

### 24. 手册页对工具定位与支持格式的说明

原文件 `man/cryptsetup.8.adoc` L7-31：
```c
== Name

cryptsetup - utility for configuring and managing encrypted storage devices

== SYNOPSIS

*cryptsetup <action> [<options>] <action args>*

== DESCRIPTION

*Cryptsetup* is a utility for configuring and managing full-disk encryption on storage devices.
It can encrypt block devices (such as hard drives or partitions) and containers (disk images stored as files).

When you unlock an encrypted volume, *cryptsetup* creates a new device mapping that applications can access like any regular storage device.
The actual encryption and decryption work is performed transparently by the kernel's device-mapper dm-crypt driver.

*Cryptsetup* works with two main volume types: plain encrypted volumes and LUKS (Linux Unified Key Setup) volumes.
Plain volumes provide basic encryption, while LUKS volumes include a metadata header that enables advanced features like multiple keyslots and key management.
Additionally, LUKS can be used to manage hardware-based encryption on OPAL-capable storage drives.

*Cryptsetup* also provides limited support for volumes created by other encryption systems, including *loop-AES*, *TrueCrypt*, *VeraCrypt*, *BitLocker*, and *FileVault2*.

For more information about a specific cryptsetup action, see *cryptsetup-<action>*(8), where *<action>* is the name of the cryptsetup action.

Cryptsetup devices can be activated during boot through *crypttab*(5), which is part of *systemd*(1) or other system init scripts.
```

手册页说明 cryptsetup 用于配置和管理加密存储设备，实际加解密由内核设备映射器完成，主要支持 plain 与 LUKS 两种卷类型并可管理 OPAL 硬件，另外对 loop-AES、TrueCrypt、VeraCrypt、BitLocker 与 FileVault2 提供有限支持，并可通过 crypttab 在启动时激活。该文本属于用户文档契约，与源码行为需分别看待。
