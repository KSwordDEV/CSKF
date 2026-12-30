# LUKS1、密码后端与密钥环令牌逐段注释

本篇针对固定标签 `v2.8.9`（提交 `25d1fb4892b0390dba18a044342a8f4b18f03068`）中 LUKS1 格式、AF 拆分、密码后端、内核密钥环与令牌相关源码进行逐段注释，节选 23 处，路径基准为 `上游原文/cryptsetup-v2.8.9/`。全文为静态阅读所得，未安装、未编译、未启动或执行任何被分析组件、未执行任何测试或验证流程，未实测密钥派生、密钥环调用或随机数行为；节选区间已避开归档禁用行登记表中的行。

## 一、LUKS1 头、AF 拆分与密钥材料

### 1. LUKS1 固定头常量与槽位标记

原文件 `lib/luks1/luks.h` L18-51：
```c
#define LUKS_CIPHERNAME_L 32
#define LUKS_CIPHERMODE_L 32
#define LUKS_HASHSPEC_L 32
#define LUKS_DIGESTSIZE 20 // since SHA1
#define LUKS_HMACSIZE 32
#define LUKS_SALTSIZE 32
#define LUKS_NUMKEYS 8

// Minimal number of iterations
#define LUKS_MKD_ITERATIONS_MIN  1000
#define LUKS_SLOT_ITERATIONS_MIN 1000

// Iteration time for digest in ms
#define LUKS_MKD_ITERATIONS_MS 125

#define LUKS_KEY_DISABLED_OLD 0
#define LUKS_KEY_ENABLED_OLD 0xCAFE

#define LUKS_KEY_DISABLED 0x0000DEAD
#define LUKS_KEY_ENABLED  0x00AC71F3

#define LUKS_KEY_BYTES_MIN 8

#define LUKS_STRIPES 4000

// partition header starts with magic
#define LUKS_MAGIC {'L','U','K','S', 0xba, 0xbe};
#define LUKS_MAGIC_L 6

/* Actually we need only 37, but we don't want struct autoaligning to kick in */
#define UUID_STRING_L 40

/* Offset to keyslot area [in bytes] */
#define LUKS_ALIGN_KEYSLOTS 4096
```

这些宏固定了 LUKS1 的字段长度与运行下限：算法名 32 字节、摘要 20 字节、盐 32 字节、槽位 8 个，主摘要与槽位迭代均不得低于 1000，槽位启用与禁用标记分别为两个固定值，卷密钥最小 8 字节，AF 条带固定 4000，槽位按 4096 对齐。检测与离线解析时可据此判断头字段是否落在合法取值与下限内。

### 2. LUKS1 磁盘头结构

原文件 `lib/luks1/luks.h` L63-90：
```c
struct luks_phdr {
	char		magic[LUKS_MAGIC_L];
	uint16_t	version;
	char		cipherName[LUKS_CIPHERNAME_L];
	char		cipherMode[LUKS_CIPHERMODE_L];
	char            hashSpec[LUKS_HASHSPEC_L];
	uint32_t	payloadOffset;
	uint32_t	keyBytes;
	char		mkDigest[LUKS_DIGESTSIZE];
	char		mkDigestSalt[LUKS_SALTSIZE];
	uint32_t	mkDigestIterations;
	char            uuid[UUID_STRING_L];

	struct {
		uint32_t active;

		/* parameters used for password processing */
		uint32_t passwordIterations;
		char     passwordSalt[LUKS_SALTSIZE];

		/* parameters used for AF store/load */
		uint32_t keyMaterialOffset;
		uint32_t stripes;
	} keyblock[LUKS_NUMKEYS];

	/* Align it to 512 sector size */
	char		_padding[432];
};
```

`struct luks_phdr` 按磁盘顺序描述算法名、密码模式、哈希规格、20 字节主密钥摘要、32 字节主摘要盐、主摘要迭代次数、UUID 与 8 个 keyblock。每个 keyblock 记录启用状态、口令迭代次数、口令盐、材料偏移与条带数，全部是离线分析 LUKS1 头的核心字段。

### 3. AF 扩散函数

原文件 `lib/luks1/af.c` L55-85：
```c
static int diffuse(char *src, char *dst, size_t size, const char *hash_name)
{
	int r, hash_size = crypt_hash_size(hash_name);
	unsigned int digest_size;
	unsigned int i, blocks, padding;

	if (hash_size <= 0)
		return -EINVAL;
	digest_size = hash_size;

	blocks = size / digest_size;
	padding = size % digest_size;

	for (i = 0; i < blocks; i++) {
		r = hash_buf(src + digest_size * i,
			    dst + digest_size * i,
			    i, (size_t)digest_size, hash_name);
		if (r < 0)
			return r;
	}

	if (padding) {
		r = hash_buf(src + digest_size * i,
			    dst + digest_size * i,
			    i, (size_t)padding, hash_name);
		if (r < 0)
			return r;
	}

	return 0;
}
```

`diffuse` 把哈希结果扩散到整个数据块，使每个条带位置的内容都依赖块号与输入，从而让条带不可交换、不可局部推断。它是 AF 拆分与合并的基础步骤，配合 4 字节大端块号参与哈希，形成位置相关的抗分析结构。

### 4. AF 拆分、合并与扇区换算

原文件 `lib/luks1/af.c` L92-162：
```c
int AF_split(struct crypt_device *ctx, const char *src, char *dst,
	     size_t blocksize, unsigned int blocknumbers, const char *hash)
{
	unsigned int i;
	char *bufblock;
	int r;

	bufblock = crypt_safe_alloc(blocksize);
	if (!bufblock)
		return -ENOMEM;

	/* process everything except the last block */
	for (i = 0; i < blocknumbers - 1; i++) {
		r = crypt_random_get(ctx, dst + blocksize * i, blocksize, CRYPT_RND_NORMAL);
		if (r < 0)
			goto out;

		XORblock(dst + blocksize * i, bufblock, bufblock, blocksize);
		r = diffuse(bufblock, bufblock, blocksize, hash);
		if (r < 0)
			goto out;
	}
	/* the last block is computed */
	XORblock(src, bufblock, dst + blocksize * i, blocksize);
	r = 0;
out:
	crypt_safe_free(bufblock);
	return r;
}

int AF_merge(const char *src, char *dst,
	     size_t blocksize, unsigned int blocknumbers, const char *hash)
{
	unsigned int i;
	char *bufblock;
	int r;

	bufblock = crypt_safe_alloc(blocksize);
	if (!bufblock)
		return -ENOMEM;

	for (i = 0; i < blocknumbers - 1; i++) {
		XORblock(src + blocksize * i, bufblock, bufblock, blocksize);
		r = diffuse(bufblock, bufblock, blocksize, hash);
		if (r < 0)
			goto out;
	}
	XORblock(src + blocksize * i, bufblock, dst, blocksize);
	r = 0;
out:
	crypt_safe_free(bufblock);
	return r;
}

/* Size of final split data including sector alignment */
size_t AF_split_sectors(size_t blocksize, unsigned int blocknumbers)
{
	size_t af_size;

	if (!blocknumbers || blocksize >= (SIZE_MAX / blocknumbers))
		return 0;

	/* data material * stripes */
	af_size = blocksize * blocknumbers;

	if (af_size >= (SIZE_MAX - SECTOR_SIZE + 1))
		return 0;

	/* round up to sector */
	return (af_size + (SECTOR_SIZE - 1)) / SECTOR_SIZE;
}
```

`AF_split` 先为前 n-1 个条带生成随机数据，再通过迭代异或与扩散生成后续条带，最后一块由源数据与前面条带异或累积得到；`AF_merge` 逆向合并；`AF_split_sectors` 把条带数换算为扇区数。该结构保证缺少任意关键条带都无法还原卷密钥，同时被 LUKS2 密钥槽复用。

### 5. LUKS1 头检查与端序转换

原文件 `lib/luks1/keymanage.c` L505-579：
```c
static int _check_and_convert_hdr(const struct device *device,
				  struct luks_phdr *hdr,
				  int require_luks_device,
				  int repair,
				  struct crypt_device *ctx)
{
	int r = 0;
	unsigned int i;
	char luksMagic[] = LUKS_MAGIC;
	char cipher_spec[LUKS_CIPHERNAME_L + LUKS_CIPHERMODE_L];

	hdr->version = be16_to_cpu(hdr->version);
	if (memcmp(hdr->magic, luksMagic, LUKS_MAGIC_L)) { /* Check magic */
		log_dbg(ctx, "LUKS header not detected.");
		if (require_luks_device)
			log_err(ctx, _("Device %s is not a valid LUKS device."), device_path(device));
		return -EINVAL;
	} else if (hdr->version != 1) {
		log_err(ctx, _("Unsupported LUKS version %d."), hdr->version);
		return -EINVAL;
	}

	hdr->hashSpec[LUKS_HASHSPEC_L - 1] = '\0';
	if (crypt_hmac_size(hdr->hashSpec) < LUKS_DIGESTSIZE) {
		log_err(ctx, _("Requested LUKS hash %s is not supported."), hdr->hashSpec);
		r = -EINVAL;
	}

	/* Header detected */
	hdr->payloadOffset      = be32_to_cpu(hdr->payloadOffset);
	hdr->keyBytes           = be32_to_cpu(hdr->keyBytes);
	hdr->mkDigestIterations = be32_to_cpu(hdr->mkDigestIterations);

	for (i = 0; i < LUKS_NUMKEYS; ++i) {
		hdr->keyblock[i].active             = be32_to_cpu(hdr->keyblock[i].active);
		hdr->keyblock[i].passwordIterations = be32_to_cpu(hdr->keyblock[i].passwordIterations);
		hdr->keyblock[i].keyMaterialOffset  = be32_to_cpu(hdr->keyblock[i].keyMaterialOffset);
		hdr->keyblock[i].stripes            = be32_to_cpu(hdr->keyblock[i].stripes);
	}

	if (LUKS_check_keyslots(ctx, hdr))
		r = -EINVAL;

	/* Avoid unterminated strings */
	hdr->cipherName[LUKS_CIPHERNAME_L - 1] = '\0';
	hdr->cipherMode[LUKS_CIPHERMODE_L - 1] = '\0';
	hdr->uuid[UUID_STRING_L - 1] = '\0';

	if (snprintf(cipher_spec, sizeof(cipher_spec), "%s-%s", hdr->cipherName, hdr->cipherMode) < 0)
		r = -EINVAL;
	else if (!crypt_is_cipher_valid(cipher_spec) ||
		 crypt_is_cipher_multikey(cipher_spec)) {
		log_err(ctx, _("LUKS cipher mode %s is invalid."), hdr->cipherMode);
		r = -EINVAL;
	}

	if (repair) {
		if (!strncmp(hdr->cipherMode, "ecb-", 4)) {
			log_err(ctx, _("LUKS cipher mode %s is invalid."), hdr->cipherMode);
			r = -EINVAL;
		}

		if (_is_not_lower(hdr->hashSpec, LUKS_HASHSPEC_L)) {
			log_err(ctx, _("LUKS hash %s is invalid."), hdr->hashSpec);
			r = -EINVAL;
		}

		if (r == -EINVAL)
			r = _keyslot_repair(hdr, ctx);
		else
			log_verbose(ctx, _("No known problems detected for LUKS header."));
	}

	return r;
}
```

`_check_and_convert_hdr` 检查魔数与版本必须为 1，校验并截断哈希规格，若后端 HMAC 长度小于头中声明则拒绝，随后把网络序字段转为主机序并检查槽位与密码算法合法性；修复模式还禁止 `ecb` 并要求哈希名小写。这段代码是 LUKS1 读头路径的第一道边界。

### 6. LUKS1 头写入与复读核验

原文件 `lib/luks1/keymanage.c` L654-712：
```c
int LUKS_write_phdr(struct luks_phdr *hdr,
		    struct crypt_device *ctx)
{
	struct device *device = crypt_metadata_device(ctx);
	ssize_t hdr_size = sizeof(struct luks_phdr);
	int devfd = 0;
	unsigned int i;
	struct luks_phdr convHdr;
	int r;

	log_dbg(ctx, "Updating LUKS header of size %zu on device %s",
		sizeof(struct luks_phdr), device_path(device));

	r = LUKS_check_device_size(ctx, hdr, 1);
	if (r)
		return r;

	devfd = device_open(ctx, device, O_RDWR);
	if (devfd < 0) {
		if (errno == EACCES)
			log_err(ctx, _("Cannot write to device %s, permission denied."),
				device_path(device));
		else
			log_err(ctx, _("Cannot open device %s."), device_path(device));
		return -EINVAL;
	}

	memcpy(&convHdr, hdr, hdr_size);
	memset(&convHdr._padding, 0, sizeof(convHdr._padding));

	/* Convert every uint16/32_t item to network byte order */
	convHdr.version            = cpu_to_be16(hdr->version);
	convHdr.payloadOffset      = cpu_to_be32(hdr->payloadOffset);
	convHdr.keyBytes           = cpu_to_be32(hdr->keyBytes);
	convHdr.mkDigestIterations = cpu_to_be32(hdr->mkDigestIterations);
	for(i = 0; i < LUKS_NUMKEYS; ++i) {
		convHdr.keyblock[i].active             = cpu_to_be32(hdr->keyblock[i].active);
		convHdr.keyblock[i].passwordIterations = cpu_to_be32(hdr->keyblock[i].passwordIterations);
		convHdr.keyblock[i].keyMaterialOffset  = cpu_to_be32(hdr->keyblock[i].keyMaterialOffset);
		convHdr.keyblock[i].stripes            = cpu_to_be32(hdr->keyblock[i].stripes);
	}

	r = write_lseek_blockwise(devfd, device_block_size(ctx, device), device_alignment(device),
			    &convHdr, hdr_size, 0) < hdr_size ? -EIO : 0;
	if (r)
		log_err(ctx, _("Error during update of LUKS header on device %s."), device_path(device));

	device_sync(ctx, device);

	/* Re-read header from disk to be sure that in-memory and on-disk data are the same. */
	if (!r) {
		r = LUKS_read_phdr(hdr, 1, 0, ctx);
		if (r)
			log_err(ctx, _("Error re-reading LUKS header after update on device %s."),
				device_path(device));
	}

	return r;
}
```

`LUKS_write_phdr` 清零填充、把字段转换为网络序写盘，随后重新读取并核对写入结果。写后复读使静默写入错误或短写有机会被立即发现，避免以错误的头继续后续格式化或密钥写入步骤。

### 7. LUKS1 写槽前置检查

原文件 `lib/luks1/keymanage.c` L865-905：
```c
int LUKS_set_key(unsigned int keyIndex,
		 const char *password, size_t passwordLen,
		 struct luks_phdr *hdr, struct volume_key *vk,
		 struct crypt_device *ctx)
{
	struct volume_key *derived_vk = NULL;
	char *AfKey = NULL;
	void *derived_key = NULL;
	size_t AFEKSize;
	struct crypt_pbkdf_type *pbkdf;
	int r;

	if(hdr->keyblock[keyIndex].active != LUKS_KEY_DISABLED) {
		log_err(ctx, _("Key slot %d active, purge first."), keyIndex);
		return -EINVAL;
	}

	/* LUKS keyslot has always at least 4000 stripes according to specification */
	if(hdr->keyblock[keyIndex].stripes < 4000) {
	        log_err(ctx, _("Key slot %d material includes too few stripes. Header manipulation?"),
			keyIndex);
	         return -EINVAL;
	}

	/* Allow only empty passphrase with null cipher */
	if (crypt_is_cipher_null(crypt_get_cipher_spec(ctx)) && passwordLen)
		return -EINVAL;

	log_dbg(ctx, "Calculating data for key slot %d", keyIndex);
	pbkdf = crypt_get_pbkdf(ctx);
	r = crypt_benchmark_pbkdf_internal(ctx, pbkdf, crypt_volume_key_length(vk));
	if (r < 0)
		return r;
	assert(pbkdf->iterations);

	/*
	 * Final iteration count is at least LUKS_SLOT_ITERATIONS_MIN
	 */
	hdr->keyblock[keyIndex].passwordIterations =
		AT_LEAST(pbkdf->iterations, LUKS_SLOT_ITERATIONS_MIN);
	log_dbg(ctx, "Key slot %d use %" PRIu32 " password iterations.", keyIndex,
```

`LUKS_set_key` 要求目标槽位必须处于禁用状态，条带数不得少于 4000（否则报出 `Header manipulation?` 文本），`null` 算法只允许空口令，迭代次数不得低于 1000。这些前置条件把手工篡改头与正常调用区分开来，也是静态检测中最明确的文本锚点之一。

### 8. LUKS1 写槽：PBKDF2、AF 拆分与加密落盘

原文件 `lib/luks1/keymanage.c` L906-981：
```c
		hdr->keyblock[keyIndex].passwordIterations);

	derived_key = crypt_safe_alloc(hdr->keyBytes);
	if (!derived_key) {
		r = -ENOMEM;
		goto out;
	}

	r = crypt_random_get(ctx, hdr->keyblock[keyIndex].passwordSalt,
		       LUKS_SALTSIZE, CRYPT_RND_SALT);
	if (r < 0)
		goto out;

	r = crypt_pbkdf(CRYPT_KDF_PBKDF2, hdr->hashSpec, password, passwordLen,
			hdr->keyblock[keyIndex].passwordSalt, LUKS_SALTSIZE,
			derived_key, hdr->keyBytes,
			hdr->keyblock[keyIndex].passwordIterations, 0, 0);
	if (r < 0) {
		if ((crypt_backend_flags() & CRYPT_BACKEND_PBKDF2_INT) &&
		     hdr->keyblock[keyIndex].passwordIterations > INT_MAX)
			log_err(ctx, _("PBKDF2 iteration value overflow."));
		goto out;
	}

	derived_vk = crypt_alloc_volume_key_by_safe_alloc(&derived_key);
	if (!derived_vk) {
		r = -ENOMEM;
		goto out;
	}

	/*
	 * AF splitting, the volume key stored in vk->key is split to AfKey
	 */
	assert(crypt_volume_key_length(vk) == hdr->keyBytes);
	AFEKSize = AF_split_sectors(crypt_volume_key_length(vk), hdr->keyblock[keyIndex].stripes) * SECTOR_SIZE;
	AfKey = crypt_safe_alloc(AFEKSize);
	if (!AfKey) {
		r = -ENOMEM;
		goto out;
	}

	log_dbg(ctx, "Using hash %s for AF in key slot %d, %d stripes",
		hdr->hashSpec, keyIndex, hdr->keyblock[keyIndex].stripes);
	r = AF_split(ctx, crypt_volume_key_get_key(vk), AfKey, crypt_volume_key_length(vk),
			hdr->keyblock[keyIndex].stripes, hdr->hashSpec);
	if (r < 0)
		goto out;

	log_dbg(ctx, "Updating key slot %d [0x%04" PRIx64 "] area.", keyIndex,
		(uint64_t)hdr->keyblock[keyIndex].keyMaterialOffset * SECTOR_SIZE);
	/* Encryption via dm */
	r = LUKS_encrypt_to_storage(AfKey,
				    AFEKSize,
				    hdr->cipherName, hdr->cipherMode,
				    derived_vk,
				    hdr->keyblock[keyIndex].keyMaterialOffset,
				    ctx);
	if (r < 0)
		goto out;

	/* Mark the key as active in phdr */
	r = LUKS_keyslot_set(hdr, (int)keyIndex, 1, ctx);
	if (r < 0)
		goto out;

	r = LUKS_write_phdr(hdr, ctx);
	if (r < 0)
		goto out;

	r = 0;
out:
	crypt_safe_free(AfKey);
	crypt_safe_free(derived_key);
	crypt_free_volume_key(derived_vk);
	return r;
}
```

通过前置检查后，代码生成随机盐，以 `hashSpec` 与迭代次数调用 PBKDF2 派生密钥，执行 AF 拆分，经 `LUKS_encrypt_to_storage` 写入密钥材料区，最后把槽位标为启用并写回头。该流程把口令、盐、迭代、拆条带与扇区写入串成完整链路。

### 9. LUKS1 主密钥摘要校验

原文件 `lib/luks1/keymanage.c` L984-1003：
```c
int LUKS_verify_volume_key(const struct luks_phdr *hdr,
			   const struct volume_key *vk)
{
	char checkHashBuf[LUKS_DIGESTSIZE];

	if (crypt_pbkdf(CRYPT_KDF_PBKDF2, hdr->hashSpec, crypt_volume_key_get_key(vk),
			crypt_volume_key_length(vk),
			hdr->mkDigestSalt, LUKS_SALTSIZE,
			checkHashBuf, LUKS_DIGESTSIZE,
			hdr->mkDigestIterations, 0, 0) < 0)
		return -EINVAL;

	if (crypt_backend_memeq(checkHashBuf, hdr->mkDigest, LUKS_DIGESTSIZE))
		return -EPERM;

	if (hdr->keyBytes != crypt_volume_key_length(vk))
		return -EPERM;

	return 0;
}
```

`LUKS_verify_volume_key` 用头中的主密钥摘要盐与迭代次数对卷密钥再做一次 PBKDF2，取 20 字节结果与主摘要做恒定时间比较，不一致返回 `-EPERM`，并要求传入密钥长度与头声明一致。该检查独立于槽位解密，用于确认解出的卷密钥确为该卷主密钥。

### 10. LUKS1 密钥材料加解密的临时映射路径

原文件 `lib/luks1/keyencryption.c` L37-100：
```c
static int LUKS_endec_template(char *src, size_t srcLength,
			       const char *cipher, const char *cipher_mode,
			       struct volume_key *vk,
			       unsigned int sector,
			       ssize_t (*func)(int, size_t, size_t, void *, size_t),
			       int mode,
			       struct crypt_device *ctx)
{
	char name[PATH_MAX], path[PATH_MAX];
	char cipher_spec[MAX_CIPHER_LEN * 3];
	struct crypt_dm_active_device dmd = {
		.flags = CRYPT_ACTIVATE_PRIVATE,
	};
	int r, devfd = -1, remove_dev = 0;
	size_t bsize, keyslot_alignment, alignment;

	log_dbg(ctx, "Using dmcrypt to access keyslot area.");

	bsize = device_block_size(ctx, crypt_metadata_device(ctx));
	alignment = device_alignment(crypt_metadata_device(ctx));
	if (!bsize || !alignment)
		return -EINVAL;

	if (bsize > LUKS_ALIGN_KEYSLOTS)
		keyslot_alignment = LUKS_ALIGN_KEYSLOTS;
	else
		keyslot_alignment = bsize;
	dmd.size = size_round_up(srcLength, keyslot_alignment) / SECTOR_SIZE;

	if (mode == O_RDONLY)
		dmd.flags |= CRYPT_ACTIVATE_READONLY;

	if (snprintf(name, sizeof(name), "temporary-cryptsetup-%d", getpid()) < 0)
		return -ENOMEM;
	if (snprintf(path, sizeof(path), "%s/%s", dm_get_dir(), name) < 0)
		return -ENOMEM;
	if (snprintf(cipher_spec, sizeof(cipher_spec), "%s-%s", cipher, cipher_mode) < 0)
		return -ENOMEM;

	r = device_block_adjust(ctx, crypt_metadata_device(ctx), DEV_OK,
				sector, &dmd.size, &dmd.flags);
	if (r < 0) {
		log_err(ctx, _("Device %s does not exist or access denied."),
			device_path(crypt_metadata_device(ctx)));
		return -EIO;
	}

	if (mode != O_RDONLY && dmd.flags & CRYPT_ACTIVATE_READONLY) {
		log_err(ctx, _("Cannot write to device %s, permission denied."),
			device_path(crypt_metadata_device(ctx)));
		return -EACCES;
	}

	r = dm_crypt_target_set(&dmd.segment, 0, dmd.size,
			crypt_metadata_device(ctx), vk, cipher_spec, 0, sector,
			NULL, 0, 0, SECTOR_SIZE);
	if (r)
		goto out;

	r = dm_create_device(ctx, name, "TEMP", &dmd);
	if (r < 0) {
		if (r != -EACCES && r != -ENOTSUP)
			_error_hint(ctx, device_path(crypt_metadata_device(ctx)),
				    cipher, cipher_mode, crypt_volume_key_length(vk) * 8);
```

`LUKS_endec_template` 创建名称前缀为 `temporary-cryptsetup-%d` 的临时设备映射，调用设备映射层，再以直接 I/O 与同步方式访问目标区域，结束后强制移除临时映射。节选展示临时设备命名与创建调用，是静态分析 LUKS1 写读材料时最具体的系统交互锚点。

## 二、密码后端、PBKDF2 与用户态存储

### 11. 后端能力标志、随机质量与 KDF 接口

原文件 `lib/crypto_backend/crypto_backend.h` L36-83：
```c
#define CRYPT_BACKEND_KERNEL     (1 << 0) /* Crypto uses kernel part, for benchmark */
#define CRYPT_BACKEND_PBKDF2_INT (1 << 1) /* Iteration in PBKDF2 is signed int and can overflow */
#define CRYPT_BACKEND_ARGON2     (1 << 2) /* Backend provides native Argon2 implementation */

uint32_t crypt_backend_flags(void);
const char *crypt_backend_version(void);
const char *crypt_argon2_version(void);

/* HASH */
int crypt_hash_size(const char *name);
int crypt_hash_init(struct crypt_hash **ctx, const char *name);
int crypt_hash_write(struct crypt_hash *ctx, const char *buffer, size_t length);
int crypt_hash_final(struct crypt_hash *ctx, char *buffer, size_t length);
void crypt_hash_destroy(struct crypt_hash *ctx);

/* HMAC */
int crypt_hmac_size(const char *name);
int crypt_hmac_init(struct crypt_hmac **ctx, const char *name,
		    const void *key, size_t key_length);
int crypt_hmac_write(struct crypt_hmac *ctx, const char *buffer, size_t length);
int crypt_hmac_final(struct crypt_hmac *ctx, char *buffer, size_t length);
void crypt_hmac_destroy(struct crypt_hmac *ctx);

/* RNG (if fips parameter set, must provide FIPS compliance) */
enum { CRYPT_RND_NORMAL = 0, CRYPT_RND_KEY = 1, CRYPT_RND_SALT = 2 };
int crypt_backend_rng(char *buffer, size_t length, int quality, int fips);


/* PBKDF*/
struct crypt_pbkdf_limits {
	uint32_t min_iterations, max_iterations;
	uint32_t min_memory, max_memory, min_bench_memory;
	uint32_t min_parallel, max_parallel;
};

int crypt_pbkdf_get_limits(const char *kdf, struct crypt_pbkdf_limits *l);
int crypt_pbkdf(const char *kdf, const char *hash,
		const char *password, size_t password_length,
		const char *salt, size_t salt_length,
		char *key, size_t key_length,
		uint32_t iterations, uint32_t memory, uint32_t parallel);
int crypt_pbkdf_perf(const char *kdf, const char *hash,
		const char *password, size_t password_size,
		const char *salt, size_t salt_size,
		size_t volume_key_size, uint32_t time_ms,
		uint32_t max_memory_kb, uint32_t parallel_threads,
		uint32_t *iterations_out, uint32_t *memory_out,
		int (*progress)(uint32_t time_ms, void *usrptr), void *usrptr);
```

头文件定义后端是否使用内核实现、PBKDF2 迭代计数是否可能溢出、是否提供原生 Argon2 三个能力标志，并定义普通、密钥与盐三种随机质量等级，以及 `crypt_pbkdf`、`crypt_pbkdf_perf` 等统一接口。所有格式通过这些抽象调用密码原语，避免直接绑定具体后端。

### 12. 内部 PBKDF2、Argon2 与内核密码回退声明

原文件 `lib/crypto_backend/crypto_backend_internal.h` L15-50：
```c
int pkcs5_pbkdf2(const char *hash,
		 const char *P, size_t Plen,
		 const char *S, size_t Slen,
		 unsigned int c,
		 unsigned int dkLen, char *DK,
		 unsigned int hash_block_size);

/* Argon2 implementation wrapper */
int argon2(const char *type, const char *password, size_t password_length,
	   const char *salt, size_t salt_length,
	   char *key, size_t key_length,
	   uint32_t iterations, uint32_t memory, uint32_t parallel);

/* Block ciphers: fallback to kernel crypto API */

struct crypt_cipher_kernel {
	int tfmfd;
	int opfd;
};

int crypt_cipher_init_kernel(struct crypt_cipher_kernel *ctx, const char *name,
			     const char *mode, const void *key, size_t key_length);
int crypt_cipher_encrypt_kernel(struct crypt_cipher_kernel *ctx,
				const char *in, char *out, size_t length,
				const char *iv, size_t iv_length);
int crypt_cipher_decrypt_kernel(struct crypt_cipher_kernel *ctx,
				const char *in, char *out, size_t length,
				const char *iv, size_t iv_length);
void crypt_cipher_destroy_kernel(struct crypt_cipher_kernel *ctx);
int crypt_bitlk_decrypt_key_kernel(const void *key, size_t key_length,
				   const char *in, char *out, size_t length,
				   const char *iv, size_t iv_length,
				   const char *tag, size_t tag_length);

/* Internal implementation for constant time memory comparison */
int crypt_internal_memeq(const void *m1, const void *m2, size_t n);
```

内部头声明通用 PBKDF2 与 Argon2 包装函数，以及使用内核加密 API 的块密码回退上下文与初始化、加解密、销毁、BITLK 密钥解密接口。它为“后端提供原生实现、否则回退内核路径”的分层提供统一原型。

### 13. 通用 PBKDF2 的边界检查

原文件 `lib/crypto_backend/pbkdf2_generic.c` L69-168：
```c
#define MAX_PRF_BLOCK_LEN 80

int pkcs5_pbkdf2(const char *hash,
			const char *P, size_t Plen,
			const char *S, size_t Slen,
			unsigned int c, unsigned int dkLen,
			char *DK, unsigned int hash_block_size)
{
	struct crypt_hmac *hmac;
	char U[MAX_PRF_BLOCK_LEN];
	char T[MAX_PRF_BLOCK_LEN];
	char P_hash[MAX_PRF_BLOCK_LEN];
	int i, k, rc = -EINVAL;
	unsigned int u, hLen, l, r;
	size_t tmplen = Slen + 4;
	char *tmp;

	tmp = alloca(tmplen);
	if (tmp == NULL)
		return -ENOMEM;

	hLen = crypt_hmac_size(hash);
	if (hLen == 0 || hLen > MAX_PRF_BLOCK_LEN)
		return -EINVAL;

	if (c == 0)
		return -EINVAL;

	if (dkLen == 0)
		return -EINVAL;

	/*
	 *
	 *  Steps:
	 *
	 *     1. If dkLen > (2^32 - 1) * hLen, output "derived key too long" and
	 *        stop.
	 */

	if (dkLen > 4294967295U)
		return -EINVAL;

	/*
	 *     2. Let l be the number of hLen-octet blocks in the derived key,
	 *        rounding up, and let r be the number of octets in the last
	 *        block:
	 *
	 *                  l = CEIL (dkLen / hLen) ,
	 *                  r = dkLen - (l - 1) * hLen .
	 *
	 *        Here, CEIL (x) is the "ceiling" function, i.e. the smallest
	 *        integer greater than, or equal to, x.
	 */

	l = dkLen / hLen;
	if (dkLen % hLen)
		l++;
	r = dkLen - (l - 1) * hLen;

	/*
	 *     3. For each block of the derived key apply the function F defined
	 *        below to the password P, the salt S, the iteration count c, and
	 *        the block index to compute the block:
	 *
	 *                  T_1 = F (P, S, c, 1) ,
	 *                  T_2 = F (P, S, c, 2) ,
	 *                  ...
	 *                  T_l = F (P, S, c, l) ,
	 *
	 *        where the function F is defined as the exclusive-or sum of the
	 *        first c iterates of the underlying pseudorandom function PRF
	 *        applied to the password P and the concatenation of the salt S
	 *        and the block index i:
	 *
	 *                  F (P, S, c, i) = U_1 \xor U_2 \xor ... \xor U_c
	 *
	 *        where
	 *
	 *                  U_1 = PRF (P, S || INT (i)) ,
	 *                  U_2 = PRF (P, U_1) ,
	 *                  ...
	 *                  U_c = PRF (P, U_{c-1}) .
	 *
	 *        Here, INT (i) is a four-octet encoding of the integer i, most
	 *        significant octet first.
	 *
	 *     4. Concatenate the blocks and extract the first dkLen octets to
	 *        produce a derived key DK:
	 *
	 *                  DK = T_1 || T_2 ||  ...  || T_l<0..r-1>
	 *
	 *     5. Output the derived key DK.
	 *
	 *  Note. The construction of the function F follows a "belt-and-
	 *  suspenders" approach. The iterates U_i are computed recursively to
	 *  remove a degree of parallelism from an opponent; they are exclusive-
	 *  ored together to reduce concerns about the recursion degenerating
	 *  into a small set of values.
	 *
	 */
```

通用实现把 PRF 块长度上限定为 80 字节，检查 HMAC 输出长度、迭代次数与派生密钥长度均不为零，并拒绝超过 32 位上限的派生长度，然后按标准步骤计算分块数与末块长度。参数边界在分配缓冲与进入迭代前完成，避免非法参数导致越界或空循环。

### 14. Argon2 通用包装

原文件 `lib/crypto_backend/argon2_generic.c` L23-69：
```c
int argon2(const char *type, const char *password, size_t password_length,
	   const char *salt, size_t salt_length,
	   char *key, size_t key_length,
	   uint32_t iterations, uint32_t memory, uint32_t parallel)
{
	argon2_type atype;
	argon2_context context = {
		.flags = ARGON2_DEFAULT_FLAGS,
		.version = ARGON2_VERSION_NUMBER,
		.t_cost = (uint32_t)iterations,
		.m_cost = (uint32_t)memory,
		.lanes = (uint32_t)parallel,
		.threads = (uint32_t)parallel,
		.out = (uint8_t *)key,
		.outlen = (uint32_t)key_length,
		.pwd = CONST_CAST(uint8_t *)password,
		.pwdlen = (uint32_t)password_length,
		.salt = CONST_CAST(uint8_t *)salt,
		.saltlen = (uint32_t)salt_length,
	};
	int r;

	/* This code must not be run if crypt backend library natively supports Argon2 */
	assert(!(crypt_backend_flags() & CRYPT_BACKEND_ARGON2));

	if (!strcmp(type, "argon2i"))
		atype = Argon2_i;
	else if(!strcmp(type, "argon2id"))
		atype = Argon2_id;
	else
		return -EINVAL;

	switch (argon2_ctx(&context, atype)) {
	case ARGON2_OK:
		r = 0;
		break;
	case ARGON2_MEMORY_ALLOCATION_ERROR:
	case ARGON2_FREE_MEMORY_CBK_NULL:
	case ARGON2_ALLOCATE_MEMORY_CBK_NULL:
		r = -ENOMEM;
		break;
	default:
		r = -EINVAL;
	}

	return r;
}
```

该包装函数把统一接口参数转换为 32 位无符号值后调用 Argon2 上下文，断言当前后端不是原生实现，并在内存不足时返回 `-ENOMEM`、其他错误返回 `-EINVAL`。它把不同后端的错误语义归一化，供上层 KDF 校验与密钥槽解锁使用。

### 15. 用户态扇区加解密的初始化与扇区大小约束

原文件 `lib/crypto_backend/crypto_storage.c` L210-271：
```c
int crypt_storage_init(struct crypt_storage **ctx,
		       size_t sector_size,
		       const char *cipher,
		       const char *cipher_mode,
		       const void *key, size_t key_length,
		       bool large_iv)
{
	struct crypt_storage *s;
	char cipher_name[MAX_CAPI_LEN], mode_name[MAX_CAPI_LEN], mode_tmp[MAX_CAPI_LEN];
	char *cipher_iv = NULL;
	int r;

	if (sector_size < (1 << SECTOR_SHIFT) ||
	    sector_size > (1 << (SECTOR_SHIFT + 3)) ||
	    sector_size & (sector_size - 1))
		return -EINVAL;

	/* Convert from capi mode */
	if (!strncmp(cipher, "capi:", 5)) {
		r = sscanf(cipher, "capi:%" MAX_CAPI_LEN_STR "[^(](%" MAX_CAPI_LEN_STR "[^)])", mode_tmp, cipher_name);
		if (r != 2)
			return -EINVAL;
		r = snprintf(mode_name, sizeof(mode_name), "%s-%s", mode_tmp, cipher_mode);
		if (r < 0 || (size_t)r >= sizeof(mode_name))
			return -EINVAL;
	} else {
		strncpy(cipher_name, cipher, sizeof(cipher_name));
		cipher_name[sizeof(cipher_name) - 1] = 0;
		strncpy(mode_name, cipher_mode, sizeof(mode_name));
		mode_name[sizeof(mode_name) - 1] = 0;
	}

	/* Remove IV if present */
	cipher_iv = strchr(mode_name, '-');
	if (cipher_iv) {
		*cipher_iv = '\0';
		cipher_iv++;
	}

	s = malloc(sizeof(*s));
	if (!s)
		return -ENOMEM;
	memset(s, 0, sizeof(*s));

	r = crypt_cipher_init(&s->cipher, cipher_name, mode_name, key, key_length);
	if (r) {
		crypt_storage_destroy(s);
		return r;
	}

	r = crypt_sector_iv_init(&s->cipher_iv, cipher_name, mode_name, cipher_iv, key, key_length, sector_size);
	if (r) {
		crypt_storage_destroy(s);
		return r;
	}

	s->sector_size = sector_size;
	s->iv_shift = large_iv ? (unsigned)int_log2(sector_size) - SECTOR_SHIFT : 0;

	*ctx = s;
	return 0;
}
```

`crypt_storage_init` 要求扇区大小在 512 字节到 4096 字节之间且为 2 的幂，解析带 `capi:` 前缀的算法名，否则直接使用传入的密码名与模式名，并初始化扇区 IV 上下文。它构成不依赖内核映射时的用户态存储加密入口，与 LUKS1 的临时映射路径互为回退。

### 16. CRC32 与 CRC32C 计算

原文件 `lib/crypto_backend/crc32.c` L158-181：
```c
static uint32_t compute_crc32(
	const uint32_t *crc32_table,
	uint32_t seed,
	const unsigned char *buf,
	size_t len)
{
	uint32_t crc = seed;
	const unsigned char *p = buf;

	while(len-- > 0)
		crc = crc32_table[(crc ^ *p++) & 0xff] ^ (crc >> 8);

	return crc;
}

uint32_t crypt_crc32(uint32_t seed, const unsigned char *buf, size_t len)
{
	return compute_crc32(crc32_tab, seed, buf, len);
}

uint32_t crypt_crc32c(uint32_t seed, const unsigned char *buf, size_t len)
{
	return compute_crc32(crc32c_tab, seed, buf, len);
}
```

文件末尾的 `compute_crc32`、`crypt_crc32` 与 `crypt_crc32c` 提供两种 CRC 变体的通用计算，供需要校验和保护的磁盘结构使用（例如 FileVault2 元数据块校验）。CRC 只能检测偶发错误，不能替代密码学完整性保护。

## 三、内核密钥环、密钥环令牌与随机源

### 17. `/proc/keys` 行解析与有效 UID 过滤

原文件 `lib/utils_keyring.c` L91-147：
```c
static key_serial_t keyring_process_proc_keys_line(char *line, const char *type, const char *desc)
{
	char typebuf[41], rdesc[1024], *kdesc, *cp;
	int ndesc, n;
	unsigned int uid;
	key_serial_t id;
	int dlen;

	assert(desc);
	dlen = strlen(desc);
	cp = line + strlen(line);

	ndesc = 0;
	n = sscanf(line, "%x %*s %*u %*s %*x %*d %*d %40s %n",
			&id, typebuf, &ndesc);
	if (n == 2 && ndesc > 0 && ndesc <= cp - line) {
		if (strcmp(typebuf, type) != 0)
			return 0;
		kdesc = line + ndesc;
		if (memcmp(kdesc, desc, dlen) != 0)
			return 0;
		if (kdesc[dlen] != ':' &&
				kdesc[dlen] != '\0' &&
				kdesc[dlen] != ' ')
			return 0;
		kdesc[dlen] = '\0';

		/* The key type appends extra stuff to the end of the
		 * description after a colon in /proc/keys.  Colons,
		 * however, are allowed in descriptions, so we need to
		 * make a further check. */
		n = keyctl_describe(id, rdesc, sizeof(rdesc) - 1);
		if (n < 0)
			return 0;
		if ((size_t)n >= sizeof(rdesc) - 1)
			return 0;
		rdesc[n] = '\0';

		/* /proc/keys lists also keys of other users (any key with
		 * view permission for others). Such a key is not reachable
		 * via our keyrings, so never trust it by description only
		 * and accept just keys owned by us (type;uid;gid;perm;desc). */
		if (sscanf(rdesc, "%*[^;];%u;", &uid) != 1 || uid != geteuid())
			return 0;

		cp = strrchr(rdesc, ';');
		if (!cp)
			return 0;
		cp++;
		if (strcmp(cp, desc) != 0)
			return 0;

		return id;
	}

	return 0;
}
```

`keyring_process_proc_keys_line` 解析 `/proc/keys` 每行并提取序列号、权限、UID、类型与描述，其中只接受 UID 等于当前进程有效 UID 的键。该过滤对应 2.8.9 发布说明中拒绝访问他人密钥环键的修复，是防止跨用户读取密钥的关键边界。

### 18. 按特殊密钥环名与类型描述查找键

原文件 `lib/utils_keyring.c` L360-419：
```c
key_serial_t keyring_find_key_id_by_name(const char *key_name)
{
	key_serial_t id = 0;
	char *end;
	char *name_copy, *name_copy_p;

	assert(key_name);

	if (key_name[0] == '@') {
		if (strcmp(key_name, "@t" ) == 0) return KEY_SPEC_THREAD_KEYRING;
		if (strcmp(key_name, "@p" ) == 0) return KEY_SPEC_PROCESS_KEYRING;
		if (strcmp(key_name, "@s" ) == 0) return KEY_SPEC_SESSION_KEYRING;
		if (strcmp(key_name, "@u" ) == 0) return KEY_SPEC_USER_KEYRING;
		if (strcmp(key_name, "@us") == 0) return KEY_SPEC_USER_SESSION_KEYRING;
		if (strcmp(key_name, "@g" ) == 0) return KEY_SPEC_GROUP_KEYRING;
		if (strcmp(key_name, "@a" ) == 0) return KEY_SPEC_REQKEY_AUTH_KEY;

		return 0;
	}

	/* handle a lookup-by-name request "%<type>:<desc>", eg: "%keyring:_ses" */
	name_copy = strdup(key_name);
	if (!name_copy)
		goto out;
	name_copy_p = name_copy;

	if (name_copy_p[0] == '%') {
		const char *type;

		name_copy_p++;
		if (!*name_copy_p)
			goto out;

		if (*name_copy_p == ':') {
			type = "keyring";
			name_copy_p++;
		} else {
			type = name_copy_p;
			name_copy_p = strchr(name_copy_p, ':');
			if (!name_copy_p)
				goto out;
			*(name_copy_p++) = '\0';
		}

		if (!*name_copy_p)
			goto out;

		id = find_key_by_type_and_desc(type, name_copy_p);
		goto out;
	}

	id = strtoul(key_name, &end, 0);
	if (*end)
		id = 0;

out:
	free(name_copy);

	return id;
}
```

`keyring_find_key_id_by_name` 支持 `@t`、`@p`、`@s`、`@u`、`@us`、`@g`、`@a` 等特殊密钥环名，也支持 `%type:description` 形式；查找时结合系统调用结果与 `/proc/keys` 扫描。该函数把用户提供的描述映射到具体键编号，是密钥环令牌与卷密钥加载的入口。

### 19. 密钥环令牌的打开与字段校验

原文件 `lib/luks2/luks2_token_keyring.c` L11-68：
```c
int keyring_open(struct crypt_device *cd,
				int token,
				char **buffer,
				size_t *buffer_len,
				void *usrptr __attribute__((unused)))
{
	json_object *jobj_token, *jobj_key;
	struct luks2_hdr *hdr;
	int r;

	if (!(hdr = crypt_get_hdr(cd, CRYPT_LUKS2)))
		return -EINVAL;

	jobj_token = LUKS2_get_token_jobj(hdr, token);
	if (!jobj_token)
		return -EINVAL;

	json_object_object_get_ex(jobj_token, "key_description", &jobj_key);

	r = crypt_keyring_get_user_key(cd, json_object_get_string(jobj_key), buffer, buffer_len);
	if (r == -ENOTSUP)
		return -ENOENT;
	else if (r < 0)
		return -EPERM;

	return 0;
}

int keyring_validate(struct crypt_device *cd __attribute__((unused)),
				    const char *json)
{
	enum json_tokener_error jerr;
	json_object *jobj_token, *jobj_key;
	int r = 1;

	log_dbg(cd, "Validating keyring token json");

	jobj_token = json_tokener_parse_verbose(json, &jerr);
	if (!jobj_token) {
		log_dbg(cd, "Keyring token JSON parse failed.");
		return r;
	}

	if (json_object_object_length(jobj_token) != 3) {
		log_dbg(cd, "Keyring token is expected to have exactly 3 fields.");
		goto out;
	}

	if (!json_object_object_get_ex(jobj_token, "key_description", &jobj_key)) {
		log_dbg(cd, "missing key_description field.");
		goto out;
	}

	if (!json_object_is_type(jobj_key, json_type_string)) {
		log_dbg(cd, "key_description is not a string.");
		goto out;
	}

```

`keyring_open` 读取 `key_description` 后从用户密钥环取键，并把 `ENOTSUP` 转换为 `ENOENT`、其他错误转换为 `EPERM`；`keyring_validate` 要求令牌 JSON 恰好包含三个字段且 `key_description` 为非空字符串。节选避开紧随其后的禁用行，保留完整的错误映射与字段约束。

### 20. 外部令牌名称白名单

原文件 `lib/luks2/luks2_token.c` L136-148：
```c
static bool external_token_name_valid(const char *name)
{
	if (!*name || strlen(name) > LUKS2_TOKEN_NAME_MAX)
		return false;

	while (*name) {
		if (!isalnum(*name) && *name != '-' && *name != '_')
			return false;
		name++;
	}

	return true;
}
```

`external_token_name_valid` 只允许字母、数字、连字符与下划线，并限制名称长度不超过 64 字节。名称白名单避免把任意字符串直接拼入库查找路径，同时配合内置前缀规则防止外部库覆盖内置令牌类型。

### 21. 令牌打开流程与错误转换

原文件 `lib/luks2/luks2_token.c` L516-572：
```c
static int token_open(struct crypt_device *cd,
	struct luks2_hdr *hdr,
	int keyslot,
	int token,
	json_object *jobj_token,
	const char *type,
	int segment,
	crypt_keyslot_priority priority,
	const char *pin,
	size_t pin_size,
	char **buffer,
	size_t *buffer_len,
	void *usrptr,
	bool requires_keyslot)
{
	const struct crypt_token_handler_v2 *h;
	json_object *jobj_type;
	int r;

	assert(token >= 0);
	assert(jobj_token);
	assert(priority >= 0);

	if (type) {
		if (!json_object_object_get_ex(jobj_token, "type", &jobj_type))
			return -EINVAL;
		if (strcmp(type, json_object_get_string(jobj_type)))
			return -ENOENT;
	}

	r = token_is_usable(hdr, jobj_token, keyslot, segment, priority, requires_keyslot);
	if (r < 0) {
		if (r == -ENOENT)
			log_dbg(cd, "Token %d unusable for segment %d with desired keyslot priority %d.",
				token, segment, priority);
		return r;
	}

	if (!(h = LUKS2_token_handler(cd, token)))
		return -ENOENT;

	if (h->validate && h->validate(cd, crypt_jobj_to_string_on_disk(jobj_token))) {
		log_dbg(cd, "Token %d (%s) validation failed.", token, h->name);
		return -ENOENT;
	}

	if (pin && !h->open_pin)
		r = -ENOENT;
	else if (pin)
		r = translate_errno(cd, h->open_pin(cd, token, pin, pin_size, buffer, buffer_len, usrptr), h->name);
	else
		r = translate_errno(cd, h->open(cd, token, buffer, buffer_len, usrptr), h->name);
	if (r < 0)
		log_dbg(cd, "Token %d (%s) open failed with %d.", token, h->name, r);

	return r;
}
```

`token_open` 核对令牌类型、调用令牌自校验，再根据是否有 PIN 选择 `open_pin` 或 `open`，最后把令牌实现的返回值归一为标准错误码。该流程把外部令牌与内置令牌置于同一调用协议下，使上层解锁编排无需区分处理器来源。

### 22. 官方文档中的卷密钥内核密钥环设计

原文件 `docs/Keyring.txt` L15-36：
```c
Currently, cryptsetup loads VK in 'logon' type kernel key so that VK is passed in
the kernel and can't be read from userspace afterwards. Also, cryptsetup loads VK in
the thread keyring (before passing the reference to dm-crypt target) so that the key
lifetime is directly bound to the process that performs the dm-crypt setup. When
cryptsetup process exits (for whatever reason) the key gets unlinked in the kernel
automatically. In summary, the key description visible in dm-crypt table line is
a reference to VK that usually no longer exists in kernel keyring service if you
used cryptsetup for device activation.

Using this feature dm-crypt no longer maintains a direct key copy (but there's
always at least one copy in the kernel crypto layer).

Additionally, libcryptsetup supports the linking of volume keys to
user-specified kernel keyring with crypt_set_keyring_to_link(). The user may
specify keyring name, key type ('user' or 'logon') and key description where
libcryptsetup should link the verified volume key upon subsequent device
activation (or key verification alone).

The volume key(s) (provided the key type is 'user') linked in the user keyring
can be later used to activate the device via crypt_activate_by_keyslot_context()
with CRYPT_KC_TYPE_VK_KEYRING type keyslot context
(acquired by crypt_keyslot_context_init_by_vk_in_keyring()).
```

设计文档说明卷密钥可以默认以日志型键保存到内核密钥环，`crypt_set_keyring_to_link` 用于指定要链接的密钥环，配合 `crypt_activate_by_keyslot_context` 与卷密钥密钥环上下文类型可直接用密钥环中的卷密钥激活。文档还给出调用流程示例的入口，本文只把它视为设计声明。

### 23. 随机数质量等级与随机源分流

原文件 `lib/random.c` L161-202：
```c
int crypt_random_get(struct crypt_device *ctx, char *buf, size_t len, int quality)
{
	int status, rng_type;

	switch(quality) {
	case CRYPT_RND_NORMAL:
		status = _get_urandom(buf, len);
		break;
	case CRYPT_RND_SALT:
		if (crypt_fips_mode())
			status = crypt_backend_rng(buf, len, quality, 1);
		else
			status = _get_urandom(buf, len);
		break;
	case CRYPT_RND_KEY:
		if (crypt_fips_mode()) {
			status = crypt_backend_rng(buf, len, quality, 1);
			break;
		}
		rng_type = ctx ? crypt_get_rng_type(ctx) :
				 crypt_random_default_key_rng();
		switch (rng_type) {
		case CRYPT_RNG_URANDOM:
			status = _get_urandom(buf, len);
			break;
		case CRYPT_RNG_RANDOM:
			status = _get_random(ctx, buf, len);
			break;
		default:
			abort();
		}
		break;
	default:
		log_err(ctx, _("Unknown RNG quality requested."));
		return -EINVAL;
	}

	if (status)
		log_err(ctx, _("Error reading from RNG."));

	return status;
}
```

`crypt_random_get` 依据普通、密钥、盐三种质量等级选择随机源：普通随机读取 `urandom`，盐在 FIPS 模式下改走后端随机数，密钥在 FIPS 模式下走后端，否则依据上下文或默认配置选择 `urandom` 或 `random`，非法等级直接报错。该分流决定头盐与卷密钥的随机来源偏好。
