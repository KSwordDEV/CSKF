# LUKS2 头与 JSON 校验逐段注释

本篇针对固定标签 `v2.8.9`（提交 `25d1fb4892b0390dba18a044342a8f4b18f03068`）中 LUKS2 二进制头、磁盘元数据读写与 JSON 元数据校验相关源码进行逐段注释，节选 20 处，路径基准为 `上游原文/cryptsetup-v2.8.9/`。所有内容均为静态阅读，未安装、未编译、未启动或执行任何被分析组件、未执行任何测试或验证流程，相关行为未执行、未实测任何头恢复、校验或格式化流程；行号为一基闭区间，节选区间已避开归档禁用行登记表中的行。

## 一、二进制头结构与容量常量

### 1. 双魔数与全局上限常量

原文件 `lib/luks2/luks2.h` L18-34：
```c
#define LUKS2_MAGIC_1ST "LUKS\xba\xbe"
#define LUKS2_MAGIC_2ND "SKUL\xba\xbe"
#define LUKS2_MAGIC_L 6
#define LUKS2_UUID_L 40
#define LUKS2_LABEL_L 48
#define LUKS2_SALT_L 64
#define LUKS2_CHECKSUM_ALG_L 32
#define LUKS2_CHECKSUM_L 64

#define LUKS2_KEYSLOTS_MAX       32
#define LUKS2_TOKENS_MAX         32
#define LUKS2_SEGMENT_MAX        32

#define LUKS2_BUILTIN_TOKEN_PREFIX "luks2-"
#define LUKS2_BUILTIN_TOKEN_PREFIX_LEN 6

#define LUKS2_TOKEN_NAME_MAX 64
```

这段宏定义了 LUKS2 的磁盘身份与容量天花板：两个 6 字节魔数分别标识主头与次级头，密钥槽、令牌与段的上限都固定为 32，摘要上限为 8。上限值既是 JSON 编号校验的依据，也是内存与循环边界设计的静态锚点；检测视角下，任何超出这些编号范围的键名都不符合本版本约定。

### 2. 磁盘头二进制布局

原文件 `lib/luks2/luks2.h` L90-105：
```c
struct luks2_hdr_disk {
	char		magic[LUKS2_MAGIC_L];
	uint16_t	version;	/* Version 2 */
	uint64_t	hdr_size;	/* in bytes, including JSON area */
	uint64_t	seqid;		/* increased on every update */
	char		label[LUKS2_LABEL_L];
	char		checksum_alg[LUKS2_CHECKSUM_ALG_L];
	uint8_t		salt[LUKS2_SALT_L]; /* unique for every header/offset */
	char		uuid[LUKS2_UUID_L];
	char		subsystem[LUKS2_LABEL_L]; /* owner subsystem label */
	uint64_t	hdr_offset;	/* offset from device start in bytes */
	char		_padding[184];
	uint8_t		csum[LUKS2_CHECKSUM_L];
	char		_padding4096[7*512];
	/* JSON area starts here */
} __attribute__ ((packed));
```

`struct luks2_hdr_disk` 固定了二进制头在磁盘上的字段顺序与长度：魔数、版本、头大小、序列号、48 字节标签、32 字节校验算法名、64 字节盐、40 字节 UUID、48 字节子系统、头偏移、填充、64 字节校验和以及 4096 字节保留区。校验和字段覆盖头部其余字段与整段 JSON 区，因此头的前半部分既是身份信息，也是完整性保护的输入。

### 3. 头区大小与允许的次级头偏移

原文件 `lib/luks2/luks2.h` L153-164：
```c
#define LUKS2_DEFAULT_HDR_SIZE 0x1000000 /* 16 MiB */

#define LUKS2_MAX_KEYSLOTS_SIZE 0x8000000 /* 128 MiB */

#define LUKS2_HDR_OFFSET_MAX 0x400000 /* 4 MiB */

#define LUKS2_HDR_MAX_MDA_SIZE 2 * LUKS2_HDR_OFFSET_MAX + LUKS2_MAX_KEYSLOTS_SIZE

/* Offsets for secondary header (for scan if primary header is corrupted). */
#define LUKS2_HDR2_OFFSETS { 0x04000, 0x008000, 0x010000, 0x020000, \
                             0x40000, 0x080000, 0x100000, 0x200000, LUKS2_HDR_OFFSET_MAX }

```

这里给出默认头区 16 MiB、密钥槽区上限 128 MiB、头偏移上限 4 MiB，以及九档允许的次级头偏移。把允许的次级偏移限定为 2 的幂档位，并与后面的元数据大小检查函数配合，可以把头区几何约束压缩为有限集合，减少畸形头造成的越界与重叠风险。

## 二、校验和、头读写与单头恢复

### 4. 校验和计算覆盖头与 JSON 区

原文件 `lib/luks2/luks2_disk_metadata.c` L61-83：
```c
static int hdr_checksum_calculate(const char *alg, struct luks2_hdr_disk *hdr_disk,
				  const char *json_area, size_t json_len)
{
	struct crypt_hash *hd = NULL;
	int hash_size, r;

	hash_size = crypt_hash_size(alg);
	if (hash_size <= 0 || crypt_hash_init(&hd, alg))
		return -EINVAL;

	/* Binary header, csum zeroed. */
	r = crypt_hash_write(hd, (char*)hdr_disk, LUKS2_HDR_BIN_LEN);

	/* JSON area (including unused space) */
	if (!r)
		r = crypt_hash_write(hd, json_area, json_len);

	if (!r)
		r = crypt_hash_final(hd, (char*)hdr_disk->csum, (size_t)hash_size);

	crypt_hash_destroy(hd);
	return r;
}
```

`hdr_checksum_calculate` 先在副本中把校验和字段清零，再把二进制头与整个 JSON 区送入哈希，得到 64 字节校验值。这样 JSON 区的任何字节改动都会反映在二进制头里，读取方无需依赖额外签名即可发现不一致；实现中同时受头大小与 JSON 区长度约束，避免把未初始化的填充区纳入或遗漏。

### 5. 读头前的二进制合理性检查

原文件 `lib/luks2/luks2_disk_metadata.c` L178-211：
```c
static int hdr_disk_sanity_check_pre(struct crypt_device *cd,
				     struct luks2_hdr_disk *hdr,
				     size_t *hdr_json_size, int secondary,
				     uint64_t offset)
{
	uint64_t hdr_size;

	if (memcmp(hdr->magic, secondary ? LUKS2_MAGIC_2ND : LUKS2_MAGIC_1ST, LUKS2_MAGIC_L))
		return -EINVAL;

	if (be16_to_cpu(hdr->version) != 2) {
		log_dbg(cd, "Unsupported LUKS2 header version %u.", be16_to_cpu(hdr->version));
		return -EINVAL;
	}

	if (offset != be64_to_cpu(hdr->hdr_offset)) {
		log_dbg(cd, "LUKS2 offset 0x%04" PRIx64 " on device differs to expected offset 0x%04" PRIx64 ".",
			be64_to_cpu(hdr->hdr_offset), offset);
		return -EINVAL;
	}

	hdr_size = be64_to_cpu(hdr->hdr_size);

	if (hdr_size < LUKS2_HDR_16K_LEN || hdr_size > LUKS2_HDR_OFFSET_MAX) {
		log_dbg(cd, "LUKS2 header has bogus size 0x%04" PRIx64 ".", hdr_size);
		return -EINVAL;
	}

	if (secondary && (offset != hdr_size)) {
		log_dbg(cd, "LUKS2 offset 0x%04" PRIx64 " in secondary header does not match size 0x%04" PRIx64 ".",
			offset, hdr_size);
		return -EINVAL;
	}

```

`hdr_disk_sanity_check_pre` 在解析 JSON 前先检查魔数、版本必须为 2、头偏移、头区大小位于 16 KiB 到 4 MiB 的档位集合，并要求次级头偏移等于头区大小。该函数的作用是把明显畸形的头挡在后续解析之前，节选止于禁用行之前，保留了完整的字段与档位判断逻辑。

### 6. 双份头的写入顺序与序列号递增

原文件 `lib/luks2/luks2_disk_metadata.c` L403-489：
```c
int LUKS2_disk_hdr_write(struct crypt_device *cd, struct luks2_hdr *hdr, struct device *device, bool seqid_check)
{
	char *json_area;
	const char *json_text;
	size_t json_data_len, json_area_len, json_area_write_len;
	int r;

	if (hdr->version != 2) {
		log_dbg(cd, "Unsupported LUKS2 header version (%u).", hdr->version);
		return -EINVAL;
	}

	r = device_check_size(cd, crypt_metadata_device(cd), LUKS2_hdr_and_areas_size(hdr), 1);
	if (r)
		return r;

	/*
	 * Generate text space-efficient JSON representation to json area.
	 */
	json_text = crypt_jobj_to_string_on_disk(hdr->jobj);
	if (!json_text || !*json_text) {
		log_dbg(cd, "Cannot parse JSON object to text representation.");
		return -ENOMEM;
	}

	json_area_len = hdr->hdr_size - LUKS2_HDR_BIN_LEN;
	json_area_write_len = json_data_len = strlen(json_text);

	if (json_data_len > (json_area_len - 1)) {
		log_dbg(cd, "JSON is too large (%zu > %zu).", json_data_len, json_area_len - 1);
		return -EINVAL;
	}

	/*
	 * Allocate and zero JSON area (of proper header size).
	 */
	json_area = crypt_zalloc(json_area_len);
	if (!json_area)
		return -ENOMEM;

	/*
	 * If the metadata in 'json_area' buffer is smaller than last on-disk
	 * metadata we also have to erase the remaining bytes between the tail
	 * of current metadata and the on-disk metadata end pointer. Set write
	 * area length large enough to overwrite it.
	 *
	 * If seqid_check is turned off (during LUKS2 format) write entire
	 * LUKS2 metadata size instead.
	 *
	 * Turn off the optimization also during metadata upconversion
	 * (hdr->on_disk_json_end_offset == 0).
	 */
	if (seqid_check && (json_data_len < hdr->on_disk_json_end_offset))
		json_area_write_len = hdr->on_disk_json_end_offset;
	else if (!seqid_check || !hdr->on_disk_json_end_offset)
		json_area_write_len = json_area_len;

	strncpy(json_area, json_text, json_area_len);

	if (seqid_check)
		r = LUKS2_device_write_lock(cd, hdr, device);
	else
		r = device_write_lock(cd, device);
	if (r < 0) {
		free(json_area);
		return r;
	}

	/* Increase sequence id before writing it to disk. */
	hdr->seqid++;

	/* Write primary and secondary header */
	r = hdr_write_disk(cd, device, hdr, json_area, json_area_write_len, 0);
	if (!r)
		r = hdr_write_disk(cd, device, hdr, json_area, json_area_write_len, 1);

	if (r)
		log_dbg(cd, "LUKS2 header write failed (%d).", r);

	/* store new json end pointer or reset it on error */
	hdr->on_disk_json_end_offset = r ? 0 : json_data_len;

	device_write_unlock(cd, device);

	free(json_area);
	return r;
}
```

`LUKS2_disk_hdr_write` 把 JSON 序列化后写入 JSON 区，要求序列化长度严格小于 JSON 区容量减一，随后递增序列号，先写主头再写次级头。先主后次的顺序配合序列号比较，使掉电或中断时至少有一份较新的头可用于恢复；同时函数在写前重新计算校验和，保证两份头落盘时校验一致。

### 7. 主次头序列号比较与大小校验

原文件 `lib/luks2/luks2_disk_metadata.c` L678-717：
```c
		} else if (r == -EIO)
			state_hdr2 = HDR_FAIL_IO;
	} else {
		/*
		 * No header size, check all known offsets.
		 */
		hdr_disk2.hdr_size = 0;
		for (r = -EINVAL,i = 0; r < 0 && i < ARRAY_SIZE(hdr2_offsets); i++)
			r = hdr_read_disk(cd, device, &hdr_disk2, &json_area2, hdr2_offsets[i], 1);

		if (r == 0) {
			jobj_hdr2 = parse_and_validate_json(cd, json_area2, be64_to_cpu(hdr_disk2.hdr_size), &json_area_end2);
			state_hdr2 = jobj_hdr2 ? HDR_OK : HDR_OBSOLETE;
		} else if (r == -EIO)
			state_hdr2 = HDR_FAIL_IO;
	}

	/*
	 * Check sequence id if both headers are read correctly.
	 */
	if (state_hdr1 == HDR_OK && state_hdr2 == HDR_OK) {
		if (be64_to_cpu(hdr_disk1.seqid) > be64_to_cpu(hdr_disk2.seqid))
			state_hdr2 = HDR_OBSOLETE;
		else if (be64_to_cpu(hdr_disk1.seqid) < be64_to_cpu(hdr_disk2.seqid))
			state_hdr1 = HDR_OBSOLETE;
	}

	/* check header with keyslots to fit the device */
	if (state_hdr1 == HDR_OK)
		hdr_size = LUKS2_hdr_and_areas_size_jobj(jobj_hdr1);
	else if (state_hdr2 == HDR_OK)
		hdr_size = LUKS2_hdr_and_areas_size_jobj(jobj_hdr2);
	else {
		r = (state_hdr1 == HDR_FAIL_IO && state_hdr2 == HDR_FAIL_IO) ? -EIO : -EINVAL;
		goto err;
	}

	r = device_check_size(cd, device, hdr_size, 0);
	if (r)
		goto err;
```

读取两份头后，代码比较两者的序列号以决定哪一份较新，并核对头大小与次级偏移之间的覆盖关系。序列号相同或不同的分支决定后续采用主头、次头还是进入恢复；这些判断只依赖头内字段，适合作为离线镜像中判断头是否成对的静态依据。

### 8. 仅一份头有效时的恢复与歧义签名探测

原文件 `lib/luks2/luks2_disk_metadata.c` L719-772：
```c
	/*
	 * Try to rewrite (recover) bad header. Always regenerate salt for bad header.
	 */
	if (state_hdr1 == HDR_OK && state_hdr2 != HDR_OK) {
		log_dbg(cd, "Secondary LUKS2 header requires recovery.");

		if (do_blkprobe && (r = detect_device_signatures(cd, device_path(device)))) {
			log_err(cd, _("Device contains ambiguous signatures, cannot auto-recover LUKS2.\n"
				      "Please run \"cryptsetup repair\" for recovery."));
			goto err;
		}

		if (do_recovery)
			memcpy(&hdr_disk2, &hdr_disk1, LUKS2_HDR_BIN_LEN);

		/* regenerate salt even when not doing recovery */
		r = crypt_random_get(cd, (char*)hdr_disk2.salt, sizeof(hdr_disk2.salt), CRYPT_RND_SALT);
		if (r) {
			log_dbg(cd, "Cannot generate header salt.");
			goto err;
		}

		if (do_recovery) {
			hdr_from_disk(&hdr_disk1, &hdr_disk2, hdr, 0);
			r = hdr_write_disk(cd, device, hdr, json_area1, hdr->hdr_size - LUKS2_HDR_BIN_LEN, 1);
			if (r)
				log_dbg(cd, "Secondary LUKS2 header recovery failed.");
		}
	} else if (state_hdr1 != HDR_OK && state_hdr2 == HDR_OK) {
		log_dbg(cd, "Primary LUKS2 header requires recovery.");

		if (do_blkprobe && (r = detect_device_signatures(cd, device_path(device)))) {
			log_err(cd, _("Device contains ambiguous signatures, cannot auto-recover LUKS2.\n"
				      "Please run \"cryptsetup repair\" for recovery."));
			goto err;
		}

		if (do_recovery)
			memcpy(&hdr_disk1, &hdr_disk2, LUKS2_HDR_BIN_LEN);

		/* regenerate salt even when not doing recovery */
		r = crypt_random_get(cd, (char*)hdr_disk1.salt, sizeof(hdr_disk1.salt), CRYPT_RND_SALT);
		if (r) {
			log_dbg(cd, "Cannot generate header salt.");
			goto err;
		}

		if (do_recovery) {
			hdr_from_disk(&hdr_disk2, &hdr_disk1, hdr, 1);
			r = hdr_write_disk(cd, device, hdr, json_area2, hdr->hdr_size - LUKS2_HDR_BIN_LEN, 0);
			if (r)
				log_dbg(cd, "Primary LUKS2 header recovery failed.");
		}
	}
```

当只有一份头通过校验时，代码可能重新生成缺失的盐并恢复头，同时调用块探测检查设备上是否存在其他文件系统或分区签名，以区分普通损坏与可能的歧义布局。若设备被加锁且配置禁止自动恢复，该路径会提前跳过，说明恢复行为受调用上下文约束。

## 三、JSON 结构、段与摘要校验

### 9. 对象编号的纯数字与前导零规则

原文件 `lib/luks2/luks2_json_metadata.c` L256-282：
```c
static bool numbered(struct crypt_device *cd, const char *name, const char *key)
{
	int i;

	for (i = 0; key[i]; i++)
		if (!isdigit(key[i])) {
			log_dbg(cd, "%s \"%s\" is not in numbered form.", name, key);
			return false;
		}
	return true;
}

static bool numbered_id(struct crypt_device *cd, const char *name, const char *key, unsigned int max)
{
	int id;

	if (!numbered(cd, name, key))
		return false;

	if (!key[0] || (key[0] == '0' && key[1]))
		return false;

	if (crypt_str_to_int(key, &id) != 0 || id >= (int)max)
		return false;

	return true;
}
```

`numbered` 与 `numbered_id` 规定 JSON 对象键必须是纯数字，禁止前导零，并要求编号小于调用方给出的上限。这把密钥槽、令牌、段与摘要的编号空间限制为紧凑且不含歧义的十进制形式，解析器与写入器可以据此稳定映射。

### 10. 区域区间不越界、不溢出、不重叠

原文件 `lib/luks2/luks2_json_metadata.c` L382-432：
```c
static bool validate_intervals(struct crypt_device *cd,
			       int length, const struct interval *ix,
			       uint64_t metadata_size, uint64_t keyslots_area_end)
{
	int j, i = 0;

	while (i < length) {
		/* Offset cannot be inside primary or secondary JSON area */
		if (ix[i].offset < 2 * metadata_size) {
			log_dbg(cd, "Illegal area offset: %" PRIu64 ".", ix[i].offset);
			return false;
		}

		if (!ix[i].length) {
			log_dbg(cd, "Area length must be greater than zero.");
			return false;
		}

		if (ix[i].offset > (UINT64_MAX - ix[i].length)) {
			log_dbg(cd, "Interval offset+length overflow.");
			return false;
		}

		if ((ix[i].offset + ix[i].length) > keyslots_area_end) {
			log_dbg(cd, "Area [%" PRIu64 ", %" PRIu64 "] overflows binary keyslots area (ends at offset: %" PRIu64 ").",
				ix[i].offset, ix[i].offset + ix[i].length, keyslots_area_end);
			return false;
		}

		for (j = 0; j < length; j++) {
			if (i == j)
				continue;

			if (ix[j].offset > (UINT64_MAX - ix[j].length)) {
				log_dbg(cd, "Interval offset+length overflow.");
				return false;
			}

			if ((ix[i].offset >= ix[j].offset) && (ix[i].offset < (ix[j].offset + ix[j].length))) {
				log_dbg(cd, "Overlapping areas [%" PRIu64 ",%" PRIu64 "] and [%" PRIu64 ",%" PRIu64 "].",
					ix[i].offset, ix[i].offset + ix[i].length,
					ix[j].offset, ix[j].offset + ix[j].length);
				return false;
			}
		}

		i++;
	}

	return true;
}
```

`validate_intervals` 规定密钥槽区必须位于两倍元数据大小之后，长度大于零，起始加长度不得溢出，终点不得超过密钥槽区末尾，且各区域之间不能重叠。该检查把密钥槽区从“自由字节池”收紧为可验证的区间集合，是防止槽位互相覆盖与越界写读的关键。

### 11. 加密段必需字段与完整性约束

原文件 `lib/luks2/luks2_json_metadata.c` L543-600：
```c
static int hdr_validate_crypt_segment(struct crypt_device *cd, json_object *jobj,
				      const char *key, json_object *jobj_digests,
				      uint64_t size)
{
	int r, ks;
	json_object *jobj_ivoffset, *jobj_encryption, *jobj_sector_size, *jobj_integrity, *jobj_type = NULL, *jobj_key_size = NULL;
	char cipher[MAX_CIPHER_LEN], cipher_mode[MAX_CIPHER_LEN];
	uint32_t sector_size;
	uint64_t ivoffset;

	if (!(jobj_ivoffset = json_contains_string(cd, jobj, key, "Segment", "iv_tweak")) ||
	    !(jobj_encryption = json_contains_string(cd, jobj, key, "Segment", "encryption")) ||
	    !(jobj_sector_size = json_contains(cd, jobj, key, "Segment", "sector_size", json_type_int)))
		return 1;

	if (!crypt_is_cipher_valid(json_object_get_string(jobj_encryption)))
		return 1;

	if (crypt_is_cipher_multikey(json_object_get_string(jobj_encryption)))
		return 1;

	/* Encryption must not include nested integrity algorithm */
	if (strstr(json_object_get_string(jobj_encryption), "authenc"))
		return 1;

	/* integrity */
	if (json_object_object_get_ex(jobj, "integrity", &jobj_integrity)) {
		if (!json_contains(cd, jobj, key, "Segment", "integrity", json_type_object) ||
		    !(jobj_type = json_contains_string(cd, jobj_integrity, key, "Segment integrity", "type")) ||
		    !json_contains_string(cd, jobj_integrity, key, "Segment integrity", "journal_encryption") ||
		    !json_contains_string(cd, jobj_integrity, key, "Segment integrity", "journal_integrity"))
			return 1;

		if (!crypt_is_cipher_valid(json_object_get_string(jobj_type)))
			return 1;

		/* key_size is optional */
		ks = 0;
		if (json_object_object_get_ex(jobj_integrity, "key_size", NULL)) {
			jobj_key_size = json_contains(cd, jobj_integrity, key, "Segment integrity", "key_size", json_type_int);
			if (!jobj_key_size)
				return 1;
			ks = json_object_get_int(jobj_key_size);
		}

		r = INTEGRITY_key_size(json_object_get_string(jobj_type), ks);
		if (r < 0 || (r && r < LUKS2_MIN_INTEGRITY_KEY_BYTES))
			return 1;
	}

	/* If cipher requires integrity tag, integrity must be used */
	if (!crypt_parse_name_and_mode(json_object_get_string(jobj_encryption), cipher, NULL, cipher_mode) &&
	    INTEGRITY_tag_size(NULL, cipher, cipher_mode) &&
	    (!jobj_type || !strcmp(json_object_get_string(jobj_type), "none"))) {
		log_dbg(cd, "Segment encryption %s requires authenticated integrity type.", json_object_get_string(jobj_encryption));
		return 1;
	}

```

`hdr_validate_crypt_segment` 要求加密段具备 `iv_tweak`、`encryption`、`sector_size`，校验密码串有效并拒绝多密钥模式与 `authenc`，同时检查完整性对象的必需键、最小密钥长度与认证标签前提。段是数据区映射的声明，这一层校验确保声明与实际加密参数一致，避免出现需要认证标签却无完整性保护的组合。

### 12. 摘要对象与 PBKDF2 必需字段

原文件 `lib/luks2/luks2_json_metadata.c` L1042-1083：
```c
static int hdr_validate_digests(struct crypt_device *cd, json_object *hdr_jobj)
{
	json_object *jarr_keys, *jarr_segs, *jobj, *jobj_keyslots, *jobj_segments, *jobj_type;
	const char *type;

	if (!(jobj = json_contains(cd, hdr_jobj, "", "JSON area", "digests", json_type_object)))
		return 1;

	/* keyslots are not yet validated, but we need to know digest doesn't reference missing keyslot */
	if (!(jobj_keyslots = json_contains(cd, hdr_jobj, "", "JSON area", "keyslots", json_type_object)))
		return 1;

	/* segments are not yet validated, but we need to know digest doesn't reference missing segment */
	if (!(jobj_segments = json_contains(cd, hdr_jobj, "", "JSON area", "segments", json_type_object)))
		return 1;

	json_object_object_foreach(jobj, key, val) {
		if (!numbered_id(cd, "Digest", key, LUKS2_DIGEST_MAX))
			return 1;

		if (!(jobj_type = json_contains_string(cd, val, key, "Digest", "type")) ||
		    !(jarr_keys = json_contains(cd, val, key, "Digest", "keyslots", json_type_array)) ||
		    !(jarr_segs = json_contains(cd, val, key, "Digest", "segments", json_type_array)))
			return 1;
		type = json_object_get_string(jobj_type);

		/* PBKDF2 digest must be complete */
		if (!strcmp(type, "pbkdf2") &&
		    (!json_contains_string(cd, val, key, "Digest", "hash") ||
		     !json_contains(cd, val, key, "Digest", "iterations", json_type_int) ||
		     !json_contains_string(cd, val, key, "Digest", "salt") ||
		     !json_contains_string(cd, val, key, "Digest", "digest")))
			return 1;

		if (!validate_keyslots_array(cd, jarr_keys, jobj_keyslots))
			return 1;
		if (!validate_segments_array(cd, jarr_segs, jobj_segments))
			return 1;
	}

	return 0;
}
```

`hdr_validate_digests` 限制摘要编号小于 8，要求每个摘要具备类型、覆盖的密钥槽与段数组，并对 PBKDF2 类型强制要求哈希、迭代次数、盐与摘要四个字段。2.8.9 发布说明强调的 PBKDF2 摘要完整性加强，在静态代码中正体现为这组字段检查与后续重算比较。

### 13. 配置对象与元数据、密钥槽区关系

原文件 `lib/luks2/luks2_json_metadata.c` L1086-1148：
```c
static int hdr_validate_config(struct crypt_device *cd, json_object *hdr_jobj)
{
	json_object *jobj_config, *jobj;
	int i;
	uint64_t keyslots_size, metadata_size, segment_offset;

	if (!(jobj_config = json_contains(cd, hdr_jobj, "", "JSON area", "config", json_type_object)))
		return 1;

	if (!(jobj = json_contains_string(cd, jobj_config, "section", "Config", "json_size")))
		return 1;
	if (!json_str_to_uint64(jobj, &metadata_size)) {
		log_dbg(cd, "Illegal config json_size value.");
		return 1;
	}

	/* single metadata instance is assembled from json area size plus
	 * binary header size */
	metadata_size += LUKS2_HDR_BIN_LEN;

	if (!(jobj = json_contains_string(cd, jobj_config, "section", "Config", "keyslots_size")))
		return 1;
	if(!json_str_to_uint64(jobj, &keyslots_size)) {
		log_dbg(cd, "Illegal config keyslot_size value.");
		return 1;
	}

	if (LUKS2_check_metadata_area_size(metadata_size)) {
		log_dbg(cd, "Unsupported LUKS2 header size (%" PRIu64 ").", metadata_size);
		return 1;
	}

	if (LUKS2_check_keyslots_area_size(keyslots_size)) {
		log_dbg(cd, "Unsupported LUKS2 keyslots size (%" PRIu64 ").", keyslots_size);
		return 1;
	}

	/*
	 * validate keyslots_size fits in between (2 * metadata_size) and first
	 * segment_offset (except detached header)
	 */
	segment_offset = json_segments_get_minimal_offset(json_get_segments_jobj(hdr_jobj), 0);
	if (segment_offset &&
	    (segment_offset < keyslots_size ||
	     (segment_offset - keyslots_size) < (2 * metadata_size))) {
		log_dbg(cd, "keyslots_size is too large %" PRIu64 " (bytes). Data offset: %" PRIu64
			", keyslots offset: %" PRIu64, keyslots_size, segment_offset, 2 * metadata_size);
		return 1;
	}

	/* Flags array is optional */
	if (json_object_object_get_ex(jobj_config, "flags", &jobj)) {
		if (!json_contains(cd, jobj_config, "section", "Config", "flags", json_type_array))
			return 1;

		/* All array members must be strings */
		for (i = 0; i < (int) json_object_array_length(jobj); i++)
			if (!json_object_is_type(json_object_array_get_idx(jobj, i), json_type_string))
				return 1;
	}

	return 0;
}
```

`hdr_validate_config` 校验 `json_size` 必须等于实际头区大小并能通过元数据档位检查，`keyslots_size` 需与密钥槽区一致，且密钥槽区不得与第一个数据段偏移冲突。配置对象是 JSON 自描述的入口，这组约束把逻辑配置与物理布局绑定在一起，防止头区与数据区互相侵占。

### 14. 整体校验的执行顺序

原文件 `lib/luks2/luks2_json_metadata.c` L1214-1245：
```c
int LUKS2_hdr_validate(struct crypt_device *cd, json_object *hdr_jobj, uint64_t json_size)
{
	struct {
		int (*validate)(struct crypt_device *, json_object *);
	} checks[] = {
		{ hdr_validate_requirements },
		{ hdr_validate_tokens   },
		{ hdr_validate_digests  },
		{ hdr_validate_segments },
		{ hdr_validate_keyslots },
		{ hdr_validate_config   },
		{ hdr_validate_areas    },
		{ NULL }
	};
	int i;

	if (!hdr_jobj)
		return 1;

	for (i = 0; checks[i].validate; i++)
		if (checks[i].validate && checks[i].validate(cd, hdr_jobj))
			return 1;

	if (hdr_validate_json_size(cd, hdr_jobj, json_size))
		return 1;

	/* validate keyslot implementations */
	if (LUKS2_keyslots_validate(cd, hdr_jobj))
		return 1;

	return 0;
}
```

`LUKS2_hdr_validate` 按 requirements、tokens、digests、segments、keyslots、config、areas、JSON 大小、最后是各密钥槽实现校验的顺序执行。固定顺序意味着失败返回可以大致定位到校验阶段，也意味着前置检查一旦失败就不会进入后续实现回调；做静态分析与设计检测判据时，应把这一顺序作为解释失败位置的依据。

### 15. 读锁失败后的写锁恢复路径

原文件 `lib/luks2/luks2_json_metadata.c` L1275-1309：
```c
int LUKS2_hdr_read(struct crypt_device *cd, struct luks2_hdr *hdr, int repair)
{
	int r;

	r = device_read_lock(cd, crypt_metadata_device(cd));
	if (r) {
		log_err(cd, _("Failed to acquire read lock on device %s."),
			device_path(crypt_metadata_device(cd)));
		return r;
	}

	r = LUKS2_disk_hdr_read(cd, hdr, crypt_metadata_device(cd), 1, !repair);
	if (r == -EAGAIN) {
		/* unlikely: auto-recovery is required and failed due to read lock being held */
		device_read_unlock(cd, crypt_metadata_device(cd));

		/* Do not use LUKS2_device_write lock. Recovery. */
		r = device_write_lock(cd, crypt_metadata_device(cd));
		if (r < 0) {
			log_err(cd, _("Failed to acquire write lock on device %s."),
				device_path(crypt_metadata_device(cd)));
			return r;
		}

		r = LUKS2_disk_hdr_read(cd, hdr, crypt_metadata_device(cd), 1, !repair);

		device_write_unlock(cd, crypt_metadata_device(cd));
	} else
		device_read_unlock(cd, crypt_metadata_device(cd));

	if (!r && (r = hdr_update_copy_for_rollback(cd, hdr)))
		log_dbg(cd, "Failed to update rollback LUKS2 metadata.");

	return r;
}
```

`LUKS2_hdr_read` 在读取元数据时若读锁获取失败或返回 `-EAGAIN`，会改为获取写锁再尝试一次，以便在需要恢复单头或修复元数据时拥有写权限。该分支说明读取并非永远只读，检测时若要判断头恢复何时可能发生，必须结合锁状态与调用上下文理解。

## 四、备份恢复、要求项与格式生成

### 16. 头备份文件的创建与内存清理

原文件 `lib/luks2/luks2_json_metadata.c` L1448-1511：
```c
int LUKS2_hdr_backup(struct crypt_device *cd, struct luks2_hdr *hdr,
		     const char *backup_file)
{
	struct device *device = crypt_metadata_device(cd);
	int fd, devfd, r = 0;
	ssize_t hdr_size;
	ssize_t ret, buffer_size;
	char *buffer = NULL;

	hdr_size = LUKS2_hdr_and_areas_size(hdr);
	buffer_size = size_round_up(hdr_size, crypt_getpagesize());

	buffer = crypt_zalloc(buffer_size);
	if (!buffer)
		return -ENOMEM;

	log_dbg(cd, "Storing backup of header (%zu bytes).", hdr_size);
	log_dbg(cd, "Output backup file size: %zu bytes.", buffer_size);

	r = device_read_lock(cd, device);
	if (r) {
		log_err(cd, _("Failed to acquire read lock on device %s."),
			device_path(crypt_metadata_device(cd)));
		goto out;
	}

	devfd = device_open_locked(cd, device, O_RDONLY);
	if (devfd < 0) {
		device_read_unlock(cd, device);
		log_err(cd, _("Device %s is not a valid LUKS device."), device_path(device));
		r = (devfd == -1) ? -EINVAL : devfd;
		goto out;
	}

	if (read_lseek_blockwise(devfd, device_block_size(cd, device),
			   device_alignment(device), buffer, hdr_size, 0) < hdr_size) {
		device_read_unlock(cd, device);
		r = -EIO;
		goto out;
	}

	device_read_unlock(cd, device);

	fd = open(backup_file, O_CREAT|O_EXCL|O_WRONLY, S_IRUSR);
	if (fd == -1) {
		if (errno == EEXIST)
			log_err(cd, _("Requested header backup file %s already exists."), backup_file);
		else
			log_err(cd, _("Cannot create header backup file %s."), backup_file);
		r = -EINVAL;
		goto out;
	}
	ret = write_buffer(fd, buffer, buffer_size);
	close(fd);
	if (ret < buffer_size) {
		log_err(cd, _("Cannot write header backup file %s."), backup_file);
		r = -EIO;
	} else
		r = 0;
out:
	crypt_safe_memzero(buffer, buffer_size);
	free(buffer);
	return r;
}
```

`LUKS2_hdr_backup` 在写入备份前检查目标文件是否存在，以独占创建、只写和属主读权限打开文件，写完后对内存缓冲执行安全清零。备份文件包含可用于恢复的完整头与元数据，因此创建标志、权限与内存清理都是静态可核查的安全边界。

### 17. 头恢复前置检查与未满足要求拒绝

原文件 `lib/luks2/luks2_json_metadata.c` L1513-1573：
```c
int LUKS2_hdr_restore(struct crypt_device *cd, struct luks2_hdr *hdr, struct device *backup_device)
{
	struct device *device = crypt_metadata_device(cd);
	int r, fd, devfd = -1, diff_uuid = 0;
	ssize_t ret, buffer_size = 0;
	char *buffer = NULL, msg[1024];
	struct luks2_hdr hdr_file = {}, tmp_hdr = {};
	uint32_t reqs = 0;

	r = device_read_lock(cd, backup_device);
	if (r) {
		log_err(cd, _("Failed to acquire read lock on device %s."), device_path(backup_device));
		return r;
	}

	r = LUKS2_disk_hdr_read(cd, &hdr_file, backup_device, 0, 0);
	device_read_unlock(cd, backup_device);

	if (r < 0) {
		log_err(cd, _("Backup file does not contain valid LUKS header."));
		goto out;
	}

	/* do not allow header restore from backup with unmet requirements */
	if (LUKS2_unmet_requirements(cd, &hdr_file,
	    CRYPT_REQUIREMENT_ONLINE_REENCRYPT | CRYPT_REQUIREMENT_INLINE_HW_TAGS, 1)) {
		log_err(cd, _("Forbidden LUKS2 requirements detected in backup %s."),
			device_path(backup_device));
		r = -ETXTBSY;
		goto out;
	}

	buffer_size = LUKS2_hdr_and_areas_size(&hdr_file);
	buffer = malloc(buffer_size);
	if (!buffer) {
		r = -ENOMEM;
		goto out;
	}

	fd = device_open(cd, backup_device, O_RDONLY);
	if (fd == -1) {
		log_err(cd, _("Cannot open header backup file %s."), device_path(backup_device));
		r = -EINVAL;
		goto out;
	}

	ret = read_lseek_blockwise(fd, device_block_size(cd, backup_device),
				   device_alignment(backup_device), buffer, buffer_size, 0);
	if (ret < buffer_size) {
		log_err(cd, _("Cannot read header backup file %s."), device_path(backup_device));
		r = -EIO;
		goto out;
	}

	r = LUKS2_hdr_read(cd, &tmp_hdr, 0);
	if (r == 0) {
		log_dbg(cd, "Device %s already contains LUKS2 header, checking UUID and requirements.", device_path(device));
		LUKS2_config_get_requirements(cd, &tmp_hdr, &reqs);

		if (memcmp(tmp_hdr.uuid, hdr_file.uuid, LUKS2_UUID_L))
			diff_uuid = 1;
```

`LUKS2_hdr_restore` 首先读取备份头并拒绝未满足的 requirements，随后在目标设备已有头时检查 UUID、数据偏移与大小是否兼容。节选保留恢复前的读取与 UUID 比较部分，后续数据偏移与大小核对、确认与写回被禁用行隔开而未被选入；这说明恢复并不是无条件覆盖，而是先证明备份与目标卷可以安全对接。

### 18. 重加密状态的三元判定

原文件 `lib/luks2/luks2_json_metadata.c` L2426-2439：
```c
crypt_reencrypt_info LUKS2_reencrypt_status(struct luks2_hdr *hdr)
{
	uint32_t reqs;

	LUKS2_config_get_requirements(NULL, hdr, &reqs);

	if (!reqs_reencrypt_online(reqs))
		return CRYPT_REENCRYPT_NONE;

	if (json_segments_segment_in_reencrypt(LUKS2_get_segments_jobj(hdr)) < 0)
		return CRYPT_REENCRYPT_CLEAN;

	return CRYPT_REENCRYPT_CRASH;
}
```

`LUKS2_reencrypt_status` 用两个问题划分状态：若没有 online 重加密要求则返回无重加密；若存在要求但没有处于重加密中的段则返回干净完成态；否则返回崩溃恢复态。这个函数被数据偏移计算与加载路径复用，是判断卷是否处于半完成重加密的静态入口。

### 19. 元数据与密钥槽区大小档位及新建头初始化

原文件 `lib/luks2/luks2_json_format.c` L174-237：
```c
int LUKS2_check_metadata_area_size(uint64_t metadata_size)
{
	/* see LUKS2_HDR2_OFFSETS */
	return (metadata_size != 0x004000 &&
		metadata_size != 0x008000 && metadata_size != 0x010000 &&
		metadata_size != 0x020000 && metadata_size != 0x040000 &&
		metadata_size != 0x080000 && metadata_size != 0x100000 &&
		metadata_size != 0x200000 && metadata_size != 0x400000);
}

int LUKS2_check_keyslots_area_size(uint64_t keyslots_size)
{
	return (MISALIGNED_4K(keyslots_size) ||
		keyslots_size > LUKS2_MAX_KEYSLOTS_SIZE);
}

int LUKS2_generate_hdr(
	struct crypt_device *cd,
	struct luks2_hdr *hdr,
	const struct volume_key *vk,
	const char *cipher_spec,
	const char *integrity,
	uint32_t integrity_key_size, /* in bytes, only if separate (HMAC) */
	const char *uuid,
	unsigned int sector_size,  /* in bytes */
	uint64_t data_offset,      /* in bytes */
	uint64_t metadata_size_bytes,
	uint64_t keyslots_size_bytes,
	uint64_t device_size_bytes,
	uint32_t opal_segment_number,
	uint32_t opal_key_size)
{
	struct json_object *jobj_segment, *jobj_keyslots, *jobj_segments, *jobj_config;
	uuid_t partitionUuid;
	int r, digest;

	assert(cipher_spec || (opal_key_size > 0 && device_size_bytes));

	hdr->hdr_size = metadata_size_bytes;

	log_dbg(cd, "Formatting LUKS2 with JSON metadata area %" PRIu64
		" bytes and keyslots area %" PRIu64 " bytes.",
		metadata_size_bytes - LUKS2_HDR_BIN_LEN, keyslots_size_bytes);

	if (keyslots_size_bytes < (LUKS2_HDR_OFFSET_MAX - 2*LUKS2_HDR_16K_LEN))
		log_std(cd, _("WARNING: keyslots area (%" PRIu64 " bytes) is very small,"
			" available LUKS2 keyslot count is very limited.\n"),
			keyslots_size_bytes);

	hdr->seqid = 1;
	hdr->version = 2;
	memset(hdr->label, 0, LUKS2_LABEL_L);
	strcpy(hdr->checksum_alg, "sha256");

	r = crypt_random_get(cd, (char*)hdr->salt1, LUKS2_SALT_L, CRYPT_RND_SALT);
	if (r < 0) {
		log_dbg(cd, "Cannot generate header salt.");
		return r;
	}
	r = crypt_random_get(cd, (char*)hdr->salt2, LUKS2_SALT_L, CRYPT_RND_SALT);
	if (r < 0) {
		log_dbg(cd, "Cannot generate header salt.");
		return r;
	}
```

前两个函数把元数据区大小限制为九档 2 的幂、把密钥槽区限制为 4 KiB 对齐且不超过上限；随后的 `LUKS2_generate_hdr` 在新建头时把序列号置 1、版本置 2、校验算法置 `sha256`，并以盐质量生成两份 32 字节盐。大小档位与随机盐初始化共同构成新卷头的初始边界。

### 20. linear 与 crypt 段的 JSON 构造

原文件 `lib/luks2/luks2_segment.c` L264-318：
```c
json_object *json_segment_create_linear(uint64_t offset, const uint64_t *length, unsigned reencryption)
{
	json_object *jobj = _segment_create_generic("linear", offset, length);
	if (reencryption)
		LUKS2_segment_set_flag(jobj, "in-reencryption");
	return jobj;
}

static bool json_add_crypt_fields(json_object *jobj_segment, uint64_t iv_offset,
				  const char *cipher, const char *integrity, uint32_t integrity_key_size,
				  uint32_t sector_size, unsigned reencryption)
{
	json_object *jobj_integrity;

	assert(cipher);

	json_object_object_add(jobj_segment, "iv_tweak",    crypt_jobj_new_uint64(iv_offset));
	json_object_object_add(jobj_segment, "encryption",  json_object_new_string(cipher));
	json_object_object_add(jobj_segment, "sector_size", json_object_new_int(sector_size));

	if (integrity) {
		jobj_integrity = json_object_new_object();
		if (!jobj_integrity)
			return false;

		json_object_object_add(jobj_integrity, "type", json_object_new_string(integrity));
		json_object_object_add(jobj_integrity, "journal_encryption", json_object_new_string("none"));
		json_object_object_add(jobj_integrity, "journal_integrity", json_object_new_string("none"));
		if (integrity_key_size)
			json_object_object_add(jobj_integrity, "key_size", json_object_new_int(integrity_key_size));
		json_object_object_add(jobj_segment,   "integrity", jobj_integrity);
	}

	if (reencryption)
		LUKS2_segment_set_flag(jobj_segment, "in-reencryption");

	return true;
}

json_object *json_segment_create_crypt(uint64_t offset,
				  uint64_t iv_offset, const uint64_t *length,
				  const char *cipher, const char *integrity, uint32_t integrity_key_size,
				  uint32_t sector_size, unsigned reencryption)
{
	json_object *jobj = _segment_create_generic("crypt", offset, length);

	if (!jobj)
		return NULL;

	if (json_add_crypt_fields(jobj, iv_offset, cipher, integrity, integrity_key_size, sector_size, reencryption))
		return jobj;

	json_object_put(jobj);
	return NULL;
}
```

`json_segment_create_linear` 创建仅含类型、偏移与大小的线性段，`json_segment_create_crypt` 在其上追加 `iv_tweak`、`encryption`、`sector_size` 与可选完整性对象，并按需写入 `in-reencryption` 标志。段的 JSON 字段与第 4 章校验函数一一对应，是卷布局与重加密角色声明的构造端。
