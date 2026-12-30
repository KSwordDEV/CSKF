# 拆解注释 02：IKEv2 消息编码框架与负载

本篇围绕 strongSwan 标签 `6.2.0`（解引用提交 `c9ee45a62acdf39abc0a4a8935d18e67901b8a00`，提交日期 2026-12-07）归档的 `src/libcharon/encoding/` 消息编码框架与 `src/libcharon/encoding/payloads/` 负载实现，节选 24 处上游原文并逐段说明：消息规则表与负载数量上限、解析器与生成器的边界、IKE 头与交换类型常量，以及通知、SA、提案、变换、流量选择器、加密、ID 与删除负载的 verify 校验链。

所有路径相对归档目录 `上游原文/strongswan-6.2.0/`，代码块按 1-based 闭区间逐行抽取，未改动任何字符。全部内容为静态阅读，未安装、未编译、未启动或执行 strongSwan、charon 或任何依赖，未构造、发送或解析任何 IKE 报文，未运行任何测试，结论未执行、未实测。逐文件字节与行号可对照 [上游原文/README.md](../上游原文/README.md)，机制主线见 [机制与源码拆解.md](../机制与源码拆解.md)。

## 一、消息、解析器与生成器框架

### 1. message.c：单条消息的负载数量硬上限

原文件 `src/libcharon/encoding/message.c` L41-74：
```c
/**
 * Max number of notify payloads per IKEv2 message
 */
#define MAX_NOTIFY_PAYLOADS 20

/**
 * Max number of delete payloads per IKEv2 message
 */
#define MAX_DELETE_PAYLOADS 20

/**
 * Max number of certificate payloads per IKEv2 message
 */
#define MAX_CERT_PAYLOADS 8

/**
 * Max number of vendor ID payloads per IKEv2 message
 */
#define MAX_VID_PAYLOADS 20

/**
 * Max number of certificate request payloads per IKEv1 message
 */
#define MAX_CERTREQ_PAYLOADS 20

/**
 * Max number of NAT-D payloads per IKEv1 message
 */
#define MAX_NAT_D_PAYLOADS 10

/**
 * Max number of unknown payloads per message
 */
#define MAX_UNKNOWN_PAYLOADS 5
```

L41-L74 集中定义了一组编译期常量：每条 IKEv2 消息最多 20 个通知负载（`MAX_NOTIFY_PAYLOADS`）、20 个删除负载（`MAX_DELETE_PAYLOADS`）、8 个证书负载（`MAX_CERT_PAYLOADS`）、20 个 Vendor ID 负载（`MAX_VID_PAYLOADS`），IKEv1 消息最多 20 个证书请求负载与 10 个 NAT-D 负载，任何消息最多 5 个未知负载（`MAX_UNKNOWN_PAYLOADS`）。

这些常量是解析阶段的资源边界：它们既限制正常报文的最大规模，也限制了攻击者用大量同类负载堆积消息的空间。未知负载被单独限制为 5 个，说明实现允许携带但不鼓励未知负载。检测方在分析异常报文时，可以把“单条消息内同类负载数量接近或超过这些上限”作为畸形报文判据；本专题未解析任何真实报文。

### 2. message.c：IKE_SA_INIT 发起方的负载规则表与输出顺序

原文件 `src/libcharon/encoding/message.c` L126-153：
```c

/**
 * Message rule for IKE_SA_INIT from initiator.
 */
static payload_rule_t ike_sa_init_i_rules[] = {
/*	payload type					min	max						encr	suff */
	{PLV2_NOTIFY,					0,	MAX_NOTIFY_PAYLOADS,	FALSE,	FALSE},
	{PLV2_SECURITY_ASSOCIATION,		1,	1,						FALSE,	FALSE},
	{PLV2_KEY_EXCHANGE,				1,	1,						FALSE,	FALSE},
	{PLV2_NONCE,					1,	1,						FALSE,	FALSE},
	{PLV2_VENDOR_ID,				0,	MAX_VID_PAYLOADS,		FALSE,	FALSE},
	{PL_UNKNOWN,					0,  MAX_UNKNOWN_PAYLOADS,   FALSE,  FALSE},
};

/**
 * payload order for IKE_SA_INIT initiator
 */
static payload_order_t ike_sa_init_i_order[] = {
/*	payload type					notify type */
	{PLV2_NOTIFY,					COOKIE},
	{PLV2_SECURITY_ASSOCIATION,		0},
	{PLV2_KEY_EXCHANGE,				0},
	{PLV2_NONCE,					0},
	{PLV2_NOTIFY,					NAT_DETECTION_SOURCE_IP},
	{PLV2_NOTIFY,					NAT_DETECTION_DESTINATION_IP},
	{PLV2_NOTIFY,					0},
	{PLV2_VENDOR_ID,				0},
};
```

L130-L138 的 `ike_sa_init_i_rules` 以“负载类型、最少个数、最多个数、是否必须加密、是否后缀”的形式描述发起方 IKE_SA_INIT 消息：通知负载 0 到 20 个、SA 负载恰好 1 个、KE 负载恰好 1 个、NONCE 负载恰好 1 个、Vendor ID 0 到 20 个、未知负载 0 到 5 个；L143-L153 的 `ike_sa_init_i_order` 规定生成顺序为 COOKIE 通知、SA、KE、NONCE、NAT_DETECTION_SOURCE_IP、NAT_DETECTION_DESTINATION_IP、其它通知、Vendor ID。

规则表与顺序表是“代码可见行为”的典型：必填负载缺失或数量越界会在校验阶段失败，而 COOKIE 被放在最前面意味着实现希望对端在收到首个分片或首个报文时就能看到 COOKIE，从而避免无谓的完整解析与重传。检测方据此可以判断，一条缺少 NONCE 或 KE 的 IKE_SA_INIT 在实现侧必然被拒绝，而不是被容忍。

### 3. message.c：接受未加密主模式消息的开关与加密负载互斥

原文件 `src/libcharon/encoding/message.c` L2660-2700：
```c
 */
static bool accept_unencrypted_mm(private_message_t *this, payload_type_t type)
{
	if (this->exchange_type == ID_PROT)
	{
		if (type == PLV1_ID || type == PLV1_HASH)
		{
			return lib->settings->get_bool(lib->settings,
									"%s.accept_unencrypted_mainmode_messages",
									FALSE, lib->ns);
		}
	}
	return FALSE;
}

/**
 * Decrypt payload from the encrypted payload
 */
static status_t decrypt_payloads(private_message_t *this, keymat_t *keymat)
{
	payload_t *payload, *previous = NULL;
	enumerator_t *enumerator;
	payload_rule_t *rule;
	payload_type_t type;
	status_t status = SUCCESS;
	char *was_encrypted = NULL;

	enumerator = this->payloads->create_enumerator(this->payloads);
	while (enumerator->enumerate(enumerator, &payload))
	{
		type = payload->get_type(payload);

		DBG2(DBG_ENC, "process payload of type %N", payload_type_names, type);

		if (type == PLV2_ENCRYPTED || type == PLV1_ENCRYPTED ||
			type == PLV2_FRAGMENT)
		{
			if (was_encrypted)
			{
				DBG1(DBG_ENC, "%s can't contain other payloads of type %N",
					 was_encrypted, payload_type_names, type);
```

L2661-L2673 的 `accept_unencrypted_mm` 只在交换类型为 `ID_PROT`（IKEv1 主模式）且负载类型为 `PLV1_ID` 或 `PLV1_HASH` 时，才读取设置项 `%s.accept_unencrypted_mainmode_messages`（默认 `FALSE`），其它情况一律返回 FALSE；L2678-L2700 的 `decrypt_payloads` 在遍历负载时先输出 `process payload of type %N`，遇到 `PLV2_ENCRYPTED`、`PLV1_ENCRYPTED` 或 `PLV2_FRAGMENT` 时，如果此前已经出现过加密负载，就输出 `%s can't contain other payloads of type %N`。

两点直接关系到信任边界：接受未加密的主模式 ID/HASH 负载是一个默认关闭的放宽开关，一旦开启就意味着明文身份与哈希可被网络侧读取与伪造；加密负载不可嵌套是结构性约束，违反时消息被判为畸形。审计配置时应显式确认该开关未被打开。

### 4. message.c：IKEv2 分片重组的总数上限与静默丢弃

原文件 `src/libcharon/encoding/message.c` L3050-3099：
```c
}

METHOD(message_t, add_fragment_v2, status_t,
	private_message_t *this, message_t *message)
{
	encrypted_fragment_payload_t *encrypted_fragment;
	encrypted_payload_t *encrypted;
	payload_t *payload;
	aead_t *aead;
	enumerator_t *enumerator;
	chunk_t data;
	uint16_t total, num;
	status_t status;

	if (!this->frag)
	{
		return INVALID_STATE;
	}
	payload = message->get_payload(message, PLV2_FRAGMENT);
	if (!payload || this->message_id != message->get_message_id(message))
	{
		return INVALID_ARG;
	}
	encrypted_fragment = (encrypted_fragment_payload_t*)payload;
	total = encrypted_fragment->get_total_fragments(encrypted_fragment);
	if (total > MAX_FRAGMENTS)
	{
		DBG1(DBG_IKE, "maximum fragment count exceeded");
		reset_defrag(this);
		return FAILED;
	}
	if (!this->fragments || total > this->frag->last)
	{
		reset_defrag(this);
		this->frag->last = total;
		this->fragments = array_create(0, total);
	}
	else if (total < this->frag->last)
	{	/* drop these silently as mandated by RFC 7383, section 2.6 */
		return INVALID_ARG;
	}
	num = encrypted_fragment->get_fragment_number(encrypted_fragment);
	data = encrypted_fragment->get_content(encrypted_fragment);
	status = add_fragment(this, num, data);
	if (status != SUCCESS)
	{
		return status;
	}

	if (num == 1)
```

L3064-L3072 要求当前消息处于分片状态（`this->frag` 存在，否则 `INVALID_STATE`），且传入消息含 `PLV2_FRAGMENT` 负载并且 `message_id` 与当前消息一致（否则 `INVALID_ARG`）；L3074-L3080 取出分片总数，超过 `MAX_FRAGMENTS` 时输出 `maximum fragment count exceeded`、调用 `reset_defrag` 并返回 `FAILED`；L3081-L3090 在总数大于已记录的 `last` 时重建分片数组，在总数小于 `last` 时按 RFC 7383 第 2.6 节静默丢弃（直接返回 `INVALID_ARG`，不输出日志）；L3091-L3097 再按分片编号调用 `add_fragment`。

这里的边界值得单独记下：分片总数上限与 message_id 绑定防止跨消息拼接，而“总数变小”的分片被静默丢弃且不留日志，属于检测盲区——网络侧看到的是“分片不全”，实现侧不会给出任何日志线索。排查分片相关问题时必须结合 `reset_defrag` 的调用位置与后续日志，而不能只等错误行。

### 5. message.h：消息接口的职责与版本、消息号访问器

原文件 `src/libcharon/encoding/message.h` L40-90：
```c
 *
 * The message handles parsing and generation of payloads
 * via parser_t/generator_t. Encryption is done transparently
 * via the encrypted_payload_t. A set of rules for messages
 * and payloads does check parsed messages.
 */
struct message_t {

	/**
	 * Sets the IKE major version of the message.
	 *
	 * @param major_version	major version to set
	 */
	void (*set_major_version) (message_t *this, uint8_t major_version);

	/**
	 * Gets the IKE major version of the message.
	 *
	 * @return				major version of the message
	 */
	uint8_t (*get_major_version) (message_t *this);

	/**
	 * Sets the IKE minor version of the message.
	 *
	 * @param minor_version	minor version to set
	 */
	void (*set_minor_version) (message_t *this, uint8_t minor_version);

	/**
	 * Gets the IKE minor version of the message.
	 *
	 * @return				minor version of the message
	 */
	uint8_t (*get_minor_version) (message_t *this);

	/**
	 * Sets the Message ID of the message.
	 *
	 * @param message_id	message_id to set
	 */
	void (*set_message_id) (message_t *this, uint32_t message_id);

	/**
	 * Gets the Message ID of the message.
	 *
	 * @return				message_id type of the message
	 */
	uint32_t (*get_message_id) (message_t *this);

	/**
```

L40-L45 的注释说明消息对象通过 `parser_t` 与 `generator_t` 解析和生成负载，加密由 `encrypted_payload_t` 透明完成，并且用一组消息与负载规则校验解析后的消息；L46-L88 给出 `message_t` 的方法表开头部分，包括主版本、次版本与消息号的 setter/getter。

把版本与消息号暴露为可读写访问器，说明这些值在消息对象生命周期内仍可被上层调整：解析出的消息号既用于分片归属，也用于重传与窗口判断。检测方在理解“同一条消息的不同分片如何被归并”时，应以 message_id 为关联键，而不是以源目地址或 SPI 单独判断。

### 6. parser.c：长度不足与位位置异常的统一失败出口

原文件 `src/libcharon/encoding/parser.c` L93-122：
```c
/**
 * Log invalid length error
 */
static bool short_input(private_parser_t *this, int number)
{
	DBG1(DBG_ENC, "  not enough input to parse rule %d %N",
		 number, encoding_type_names, this->rules[number].type);
	return FALSE;
}

/**
 * Log unaligned rules
 */
static bool bad_bitpos(private_parser_t *this, int number)
{
	DBG1(DBG_ENC, "  found rule %d %N on bitpos %d",
		 number, encoding_type_names, this->rules[number].type, this->bit_pos);
	return FALSE;
}

/**
 * Parse a 4-Bit unsigned integer from the current parsing position.
 */
static bool parse_uint4(private_parser_t *this, int rule_number,
						uint8_t *output_pos)
{
	if (this->byte_pos + sizeof(uint8_t) > this->input_roof)
	{
		return short_input(this, rule_number);
	}
```

L96-L101 的 `short_input` 输出 `not enough input to parse rule %d %N` 并返回 FALSE；L106-L111 的 `bad_bitpos` 输出 `found rule %d %N on bitpos %d` 并返回 FALSE；L116-L122 的 `parse_uint4` 在 `byte_pos + sizeof(uint8_t) > input_roof` 时直接调用 `short_input`。

这两条日志是所有负载解析错误的公共出口：长度不足与位域未对齐都会被归为“解析失败”，且只留下一条 DBG1 级文本。它们不区分“报文被截断”与“实现不支持的编码”，因此在排查时需要结合上层的报文来源与分片状态；本专题未产生任何真实日志。

### 7. parser.c：parse_payload 的已知/未知负载分支与规则遍历

原文件 `src/libcharon/encoding/parser.c` L366-410：
```c
METHOD(parser_t, parse_payload, status_t,
	private_parser_t *this, payload_type_t payload_type, payload_t **payload)
{
	payload_t *pld;
	void *output;
	int payload_length = 0, spi_size = 0, attribute_length = 0, header_length;
	bool attribute_format = FALSE;
	int rule_number, rule_count;
	encoding_rule_t *rule;

	/* create instance of the payload to parse */
	if (payload_is_known(payload_type, this->major_version))
	{
		pld = payload_create(payload_type);
	}
	else
	{
		pld = (payload_t*)unknown_payload_create(payload_type);
	}

	DBG2(DBG_ENC, "parsing %N payload, %d bytes left",
		 payload_type_names, payload_type, this->input_roof - this->byte_pos);

	DBG3(DBG_ENC, "parsing payload from %b",
		 this->byte_pos, (u_int)(this->input_roof - this->byte_pos));

	/* base pointer for output, avoids casting in every rule */
	output = pld;
	/* parse the payload with its own rules */
	rule_count = pld->get_encoding_rules(pld, &this->rules);
	for (rule_number = 0; rule_number < rule_count; rule_number++)
	{
		/* update header length for each rule, as it is dynamic (SPIs) */
		header_length = pld->get_header_length(pld);

		rule = &(this->rules[rule_number]);
		if (rule->type < PAYLOAD_LIST)
		{
			DBG2(DBG_ENC, "  parsing rule %d %N",
				 rule_number, encoding_type_names, rule->type);
		}
		else
		{
			DBG2(DBG_ENC, "  parsing rule %d LIST of %N",
				 rule_number, payload_type_names, rule->type - PAYLOAD_LIST);
```

L377-L384 按 `payload_is_known(payload_type, this->major_version)` 决定用 `payload_create` 还是 `unknown_payload_create` 实例化负载；L386-L390 输出 `parsing %N payload, %d bytes left` 与 `parsing payload from %b`；L395-L410 逐条遍历负载自身的编码规则，每条规则都重新取一次 `header_length`（因为 SPI 长度是动态的），规则类型小于 `PAYLOAD_LIST` 时输出 `parsing rule %d %N`，否则输出 `parsing rule %d LIST of %N`。

未知负载被降级为 `unknown_payload` 而不是直接拒绝，这与消息规则表中“未知负载最多 5 个”的上限相互配合：实现允许对端携带少量未知负载，同时限制其数量。调试输出里的剩余字节数是判断“报文是否被截断”的直接线索，属于静态可见的诊断信息。

### 8. parser.h：解析器的有状态契约与返回码

原文件 `src/libcharon/encoding/parser.h` L32-77：
```c
/**
 * A parser_t class to parse IKE payloads.
 *
 * A parser is used for parsing one chunk of data. Multiple
 * payloads can be parsed out of the chunk using parse_payload.
 * The parser remains the state until destroyed.
 */
struct parser_t {

	/**
	 * Parses the next payload.
	 *
	 * @warning Caller is responsible for freeing allocated payload.
	 *
	 * Rules for parsing are described in the payload definition.
	 *
	 * @param payload_type	payload type to parse
	 * @param payload		pointer where parsed payload was allocated
	 * @return
	 * 						- SUCCESSFUL if succeeded,
	 * 						- PARSE_ERROR if corrupted/invalid data found
	 */
	status_t (*parse_payload) (parser_t *this, payload_type_t payload_type,
							   payload_t **payload);

	/**
	 * Gets the remaining byte count which is not currently parsed.
	 */
	int (*get_remaining_byte_count) (parser_t *this);

	/**
	 * Resets the current parser context.
	 */
	void (*reset_context) (parser_t *this);

	/**
	 * Set the major IKE version.
	 *
	 * @param major_version	the major IKE version
	 */
	void (*set_major_version) (parser_t *this, uint8_t major_version);

	/**
	 * Destroys a parser_t object.
	 */
	void (*destroy) (parser_t *this);
```

L32-L38 说明解析器用于解析一个数据块，可从中多次调用 `parse_payload` 解析多个负载，并在销毁前保持状态；L41-L55 明确 `parse_payload` 返回成功或 `PARSE_ERROR`（数据损坏或非法），并警告调用方负责释放解析出的负载；L57-L77 给出 `get_remaining_byte_count`、`reset_context`、`set_major_version` 与 `destroy`。

两个契约值得强调：解析器是有状态的，主版本在解析器上显式设置，因此同一报文内混用版本不会被自动纠正；`PARSE_ERROR` 与上层 `VERIFY_ERROR` 是不同层级的失败，前者表示结构无法解析，后者表示结构合法但语义校验不通过。检测与排障时区分这两类错误，才能判断问题出在编码层还是策略层。

### 9. generator.c：生成缓冲的起始与增量大小

原文件 `src/libcharon/encoding/generator.c` L47-88：
```c
/**
 * Generating is done in a data buffer.
 * This is the start size of this buffer in bytes.
 */
#define GENERATOR_DATA_BUFFER_SIZE 500

/**
 * Number of bytes to increase the buffer, if it is too small.
 */
#define GENERATOR_DATA_BUFFER_INCREASE_VALUE 500

typedef struct private_generator_t private_generator_t;

/**
 * Private part of a generator_t object.
 */
struct private_generator_t {
	/**
	 * Public part of a generator_t object.
	 */
	 generator_t public;

	/**
	 * Buffer used to generate the data into.
	 */
	uint8_t *buffer;

	/**
	 * Current write position in buffer (one byte aligned).
	 */
	uint8_t *out_position;

	/**
	 * Position of last byte in buffer.
	 */
	uint8_t *roof_position;

	/**
	 * Current bit writing to in current byte (between 0 and 7).
	 */
	uint8_t current_bit;

```

L47-L56 定义生成缓冲的起始大小 `GENERATOR_DATA_BUFFER_SIZE 500` 字节与不足时的增量 `GENERATOR_DATA_BUFFER_INCREASE_VALUE 500` 字节；L63-L88 给出私有结构 `private_generator_t`，包含缓冲区指针、当前写位置、缓冲区末尾位置以及当前位位置 `current_bit`。

缓冲区按 500 字节步进扩容，是生成侧的内存与性能边界；`current_bit` 的存在说明生成器需要按位写入字段（IKE 头中的标志位与版本字段即属此类）。这两点都属于实现细节，静态可见但未实测其扩容次数与内存占用。

## 二、IKE 头、通知负载与 SA 负载

### 10. ike_header.c：IKE 头私有字段与标志位

原文件 `src/libcharon/encoding/payloads/ike_header.c` L30-79：
```c
 * Private data of an ike_header_t object.
 */
struct private_ike_header_t {
	/**
	 * Public interface.
	 */
	ike_header_t public;

	/**
	 * SPI of the initiator.
	 */
	uint64_t initiator_spi;

	/**
	 * SPI of the responder.
	 */
	uint64_t responder_spi;

	/**
	 * Next payload type.
	 */
	uint8_t  next_payload;
	/**
	 * IKE major version.
	 */
	uint8_t  maj_version;

	/**
	 * IKE minor version.
	 */
	uint8_t  min_version;

	/**
	 * Exchange type .
	 */
	uint8_t  exchange_type;

	/**
	 * Flags of the Message.
	 */
	struct {
		/**
		 * Sender is initiator of the associated IKE_SA_INIT-Exchange.
		 */
		bool initiator;

		/**
		 * Is protocol supporting higher version?
		 */
		bool version;
```

L32-L46 定义发起方与响应方 SPI（均为 `uint64_t`），L47-L65 依次是下一负载类型、主版本、次版本与交换类型（均为 `uint8_t`），L67-L79 开始定义标志位结构，其中 `initiator` 表示发送方是否为关联 IKE_SA_INIT 交换的发起方，`version` 表示协议是否支持更高版本。

这些字段构成报文的身份要素：两个 64 位 SPI 决定消息属于哪条 IKE_SA，交换类型决定它处于握手的哪一步，而 `initiator` 标志决定方向判定。检测方在关联同一会话的多条报文时，应以两个 SPI 的组合为主键，并把 `initiator` 标志用于区分请求与响应，而不是仅凭端口或地址。

### 11. ike_header.h：版本常量与固定头长度

原文件 `src/libcharon/encoding/payloads/ike_header.h` L33-62：
```c
/**
 * Major Version of IKEv1 we implement.
 */
#define IKEV1_MAJOR_VERSION 1

/**
 * Minor Version of IKEv1 we implement.
 */
#define IKEV1_MINOR_VERSION 0

/**
 * Major Version of IKEv2 we implement.
 */
#define IKEV2_MAJOR_VERSION 2

/**
 * Minor Version of IKEv2 we implement.
 */
#define IKEV2_MINOR_VERSION 0

/**
 * Length of IKE Header in Bytes.
 */
#define IKE_HEADER_LENGTH 28

/**
 * Different types of IKE-Exchanges.
 *
 * See RFC for different types.
 */
```

L36-L51 给出实现支持的版本常量：IKEv1 主版本 1、次版本 0，IKEv2 主版本 2、次版本 0；L53-L56 给出 IKE 头长度 `IKE_HEADER_LENGTH 28` 字节。

28 字节的固定头长度意味着所有 IKE 报文的最小合法长度可直接计算（UDP 载荷至少 28 字节），小于该长度的报文必然在解析前被丢弃；版本常量则说明实现只承认 1.0 与 2.0，任何声称其它主版本的报文都会走版本不匹配路径。检测规则可以据此把“UDP 载荷不足 28 字节”与“版本字段异常”分别归类。

### 12. ike_header.h：交换类型枚举与线上的数值

原文件 `src/libcharon/encoding/payloads/ike_header.h` L63-110：
```c
enum exchange_type_t{

	/**
	 * Identity Protection (Main mode).
	 */
	ID_PROT = 2,

	/**
	 * Authentication Only.
	 */
	AUTH_ONLY = 3,

	/**
	 * Aggressive (Aggressive mode)
	 */
	AGGRESSIVE = 4,

	/**
	 * Informational in IKEv1
	 */
	INFORMATIONAL_V1 = 5,

	/**
	 * Transaction (ISAKMP Cfg Mode "draft-ietf-ipsec-isakmp-mode-cfg-05")
	 */
	TRANSACTION = 6,

	/**
	 * Quick Mode
	 */
	QUICK_MODE = 32,

	/**
	 * New Group Mode
	 */
	NEW_GROUP_MODE = 33,

	/**
	 * IKE_SA_INIT.
	 */
	IKE_SA_INIT = 34,

	/**
	 * IKE_AUTH.
	 */
	IKE_AUTH = 35,

	/**
```

L63-L108 定义 `exchange_type_t`：`ID_PROT = 2`（身份保护/主模式）、`AUTH_ONLY = 3`、`AGGRESSIVE = 4`、`INFORMATIONAL_V1 = 5`、`TRANSACTION = 6`、`QUICK_MODE = 32`、`NEW_GROUP_MODE = 33`、`IKE_SA_INIT = 34`、`IKE_AUTH = 35`。

这些数值就是报文头中的交换类型字段值，可直接用于网络侧判读：IKEv1 使用 2、3、4、5、6、32、33，IKEv2 使用 34 与 35（以及后续未在本节选内的 INFORMATIONAL 等）。把 IKEv1 与 IKEv2 放在同一枚举空间意味着实现用单一字段区分两代协议，检测方按数值即可分流，无需解析负载内容。

### 13. notify_payload.c：协议号白名单与通知数据长度校验（上）

原文件 `src/libcharon/encoding/payloads/notify_payload.c` L441-482：
```c
METHOD(payload_t, verify, status_t,
	private_notify_payload_t *this)
{
	bool bad_length = FALSE;

	switch (this->protocol_id)
	{
		case PROTO_NONE:
		case PROTO_IKE:
		case PROTO_AH:
		case PROTO_ESP:
			break;
		default:
			DBG1(DBG_ENC, "Unknown protocol (%d)", this->protocol_id);
			return FAILED;
	}

	switch (this->notify_type)
	{
		case INVALID_KE_PAYLOAD:
		{
			if (this->type == PLV2_NOTIFY && this->notify_data.len != 2)
			{
				bad_length = TRUE;
			}
			break;
		}
		case NAT_DETECTION_SOURCE_IP:
		case NAT_DETECTION_DESTINATION_IP:
		case ME_CONNECTAUTH:
		{
			if (this->notify_data.len != HASH_SIZE_SHA1)
			{
				bad_length = TRUE;
			}
			break;
		}
		case INVALID_SYNTAX:
		case INVALID_MAJOR_VERSION:
		case NO_PROPOSAL_CHOSEN:
		{
			if (this->type == PLV2_NOTIFY && this->notify_data.len != 0)
```

L446-L456 先校验 `protocol_id`，只接受 `PROTO_NONE`、`PROTO_IKE`、`PROTO_AH`、`PROTO_ESP`，其它值输出 `Unknown protocol (%d)` 并返回 `FAILED`；L458-L482 开始按通知类型校验数据长度：`INVALID_KE_PAYLOAD` 在 IKEv2 通知下必须恰好 2 字节，`NAT_DETECTION_SOURCE_IP`、`NAT_DETECTION_DESTINATION_IP` 与 `ME_CONNECTAUTH` 必须恰好 `HASH_SIZE_SHA1` 字节，`INVALID_SYNTAX`、`INVALID_MAJOR_VERSION` 与 `NO_PROPOSAL_CHOSEN` 在 IKEv2 通知下必须为 0 字节。

这组校验把通知负载的长度与语义绑定：NAT 检测与 ME_CONNECTAUTH 依赖 SHA1 长度的哈希，错误通知不允许携带数据。违反任意一条都会让整条消息在解析期失败，而不是仅丢弃该通知。检测方可以据此判断，一条携带 4 字节 NAT 检测数据或带数据的 NO_PROPOSAL_CHOSEN 的报文，在实现侧必然被拒。

### 14. notify_payload.c：扩展通知与 DPD、聚合分片的长度边界（下）

原文件 `src/libcharon/encoding/payloads/notify_payload.c` L540-570：
```c
			{
				bad_length = TRUE;
			}
			break;
		case ME_CONNECTID:
			if (this->notify_data.len < 4 ||
				this->notify_data.len > 16)
			{
				bad_length = TRUE;
			}
			break;
		case ME_CONNECTKEY:
			if (this->notify_data.len < 16 ||
				this->notify_data.len > 32)
			{
				bad_length = TRUE;
			}
			break;
		case DPD_R_U_THERE:
		case DPD_R_U_THERE_ACK:
			if (this->notify_data.len != 4)
			{
				bad_length = TRUE;
			}
			break;
		case USE_AGGFRAG:
			if (this->notify_data.len != 1)
			{
				bad_length = TRUE;
			}
			break;
```

L544-L549 要求 `ME_CONNECTID` 的数据长度在 4 到 16 字节之间，L551-L556 要求 `ME_CONNECTKEY` 在 16 到 32 字节之间，L558-L564 要求 `DPD_R_U_THERE` 与 `DPD_R_U_THERE_ACK` 恰好 4 字节，L565-L569 要求 `USE_AGGFRAG` 恰好 1 字节。

这些是与 strongSwan 扩展能力相关的长度边界：ME 系列通知用于多端点与连接密钥扩展，DPD 通知固定携带 4 字节序列号，USE_AGGFRAG 是单字节开关。它们同时构成网络侧识别 strongSwan 行为的稳定特征——例如 DPD 通知的 4 字节数据与固定通知类型可用于确认对端实现族；本专题未抓取任何报文。

### 15. notify_payload.c：长度违规的统一失败日志

原文件 `src/libcharon/encoding/payloads/notify_payload.c` L574-583：
```c
	}
	if (bad_length)
	{
		DBG1(DBG_ENC, "invalid notify data length for %N (%d)",
			 notify_type_names, this->notify_type,
			 this->notify_data.len);
		return FAILED;
	}
	return SUCCESS;
}
```

L575-L583 是所有长度校验的收敛点：`bad_length` 为真时输出 `invalid notify data length for %N (%d)`（带通知类型名与实际长度）并返回 `FAILED`，否则返回 `SUCCESS`。

这条日志文本是解析期异常最直接的检索关键词，且它携带实际长度值，便于把网络侧观测到的报文长度与实现侧的拒绝原因对应起来。需要注意的是这是 DBG1 级别，是否出现在日志中取决于日志级别配置；本专题未实测日志输出。

### 16. sa_payload.c：提案编号必须非递减

原文件 `src/libcharon/encoding/payloads/sa_payload.c` L160-195：
```c
METHOD(payload_t, verify, status_t,
	private_sa_payload_t *this)
{
	int expected_number = 0, current_number;
	status_t status = SUCCESS;
	enumerator_t *enumerator;
	proposal_substructure_t *substruct;

	if (this->type == PLV2_SECURITY_ASSOCIATION)
	{
		expected_number = 1;
	}

	/* check proposal numbering */
	enumerator = this->proposals->create_enumerator(this->proposals);
	while (enumerator->enumerate(enumerator, (void**)&substruct))
	{
		current_number = substruct->get_proposal_number(substruct);
		if (current_number < expected_number)
		{
			DBG1(DBG_ENC, "proposal number smaller than previous");
			status = FAILED;
			break;
		}

		status = substruct->payload_interface.verify(&substruct->payload_interface);
		if (status != SUCCESS)
		{
			DBG1(DBG_ENC, "PROPOSAL_SUBSTRUCTURE verification failed");
			break;
		}
		expected_number = current_number;
	}
	enumerator->destroy(enumerator);
	return status;
}
```

L168-L171 在 IKEv2 的 SA 负载下把期望编号初始化为 1；L174-L192 遍历提案子结构，若当前提案编号小于期望编号则输出 `proposal number smaller than previous` 并标记失败，随后对每个子结构调用 verify，失败则输出 `PROPOSAL_SUBSTRUCTURE verification failed` 并中断，成功则把期望编号更新为当前编号。

这条规则实现的是提案编号的单调性约束：编号倒退会被直接拒绝，而不是被重新排序或忽略。检测方在分析包含多个提案的 SA 负载时，可以把编号乱序视为必然被拒的畸形报文；同时，子结构校验失败会向上冒泡为整条 SA 负载失败，说明实现采用“全或无”的提案校验策略。

## 三、提案、变换与流量选择器

### 17. proposal_substructure.c：next payload、变换计数与 SPI 长度校验

原文件 `src/libcharon/encoding/payloads/proposal_substructure.c` L326-375：
```c
METHOD(payload_t, verify, status_t,
	private_proposal_substructure_t *this)
{
	status_t status = SUCCESS;
	enumerator_t *enumerator;
	payload_t *current;

	if (this->next_payload != PL_NONE && this->next_payload != 2)
	{
		/* must be 0 or 2 */
		DBG1(DBG_ENC, "inconsistent next payload");
		return FAILED;
	}
	if (this->transforms_count != this->transforms->get_count(this->transforms))
	{
		/* must be the same! */
		DBG1(DBG_ENC, "transform count invalid");
		return FAILED;
	}

	switch (this->protocol_id)
	{
		case PROTO_IPCOMP:
			if (this->spi.len != 2 && this->spi.len != 4)
			{
				DBG1(DBG_ENC, "invalid CPI length in IPCOMP proposal");
				return FAILED;
			}
			break;
		case PROTO_AH:
		case PROTO_ESP:
			if (this->spi.len != 4)
			{
				DBG1(DBG_ENC, "invalid SPI length in %N proposal",
					 protocol_id_names, this->protocol_id);
				return FAILED;
			}
			break;
		case PROTO_IKE:
			if (this->type == PLV1_PROPOSAL_SUBSTRUCTURE)
			{
				if (this->spi.len <= 16)
				{	/* according to RFC 2409, section 3.5 anything between
					 * 0 and 16 is fine */
					break;
				}
			}
			else if (this->spi.len == 0 || this->spi.len  == 8)
			{
				break;
```

L333-L338 要求 `next_payload` 只能是 `PL_NONE` 或 2，否则输出 `inconsistent next payload`；L339-L344 要求声明的变换数量与实际变换列表长度一致，否则输出 `transform count invalid`；L346-L375 按协议校验 SPI 长度：IPCOMP 提案的 CPI 长度必须是 2 或 4 字节，AH 与 ESP 提案的 SPI 必须恰好 4 字节，IKE 提案在 IKEv1 下 SPI 长度不超过 16 即可通过（注释引用 RFC 2409 第 3.5 节说明 0 到 16 均可），IKEv2 下则要求长度为 0 或 8。

SPI 长度与协议强绑定是提案校验的核心：任何试图用错误长度 SPI 混淆协议类型的报文都会在这一层被拒绝。IKEv1 允许 0 到 16 字节的宽松 SPI 是历史兼容点，也是与 IKEv2 严格长度要求的差异所在，检测方在比对两代协议行为时应注意这一差别。

### 18. transform_substructure.c：变换属性的逐个校验

原文件 `src/libcharon/encoding/payloads/transform_substructure.c` L138-165：
```c
METHOD(payload_t, verify, status_t,
	private_transform_substructure_t *this)
{
	status_t status = SUCCESS;
	enumerator_t *enumerator;
	payload_t *attribute;

	if (this->next_payload != PL_NONE && this->next_payload != 3)
	{
		DBG1(DBG_ENC, "inconsistent next payload");
		return FAILED;
	}

	enumerator = this->attributes->create_enumerator(this->attributes);
	while (enumerator->enumerate(enumerator, &attribute))
	{
		status = attribute->verify(attribute);
		if (status != SUCCESS)
		{
			DBG1(DBG_ENC, "TRANSFORM_ATTRIBUTE verification failed");
			break;
		}
	}
	enumerator->destroy(enumerator);

	/* proposal number is checked in SA payload */
	return status;
}
```

L145-L149 要求 `next_payload` 只能是 `PL_NONE` 或 3，否则输出 `inconsistent next payload` 并返回 `FAILED`；L151-L161 逐个遍历属性并调用其 verify，任一失败即输出 `TRANSFORM_ATTRIBUTE verification failed` 并中断；L163 的注释明确说明提案编号由 SA 负载负责检查。

这体现了分层校验的边界：变换子结构只关心自身结构与属性，不重复检查编号一致性，编号问题留给上层。这种分层使错误定位更清晰（属性错误与编号错误分别在不同层报告），也意味着日志中出现的错误文本可以反推问题发生在哪一层。

### 19. traffic_selector_substructure.c：地址范围选择器的精确长度解析

原文件 `src/libcharon/encoding/payloads/traffic_selector_substructure.c` L107-155：
```c
/**
 * Parse the data of a regular address range traffic selector.
 */
static bool parse_ts_data(private_traffic_selector_substructure_t *this,
						  uint16_t *start_port, uint16_t *end_port,
						  chunk_t *start_addr, chunk_t *end_addr)
{
	bio_reader_t *reader;
	int addr_len;

	switch (this->ts_type)
	{
		case TS_IPV4_ADDR_RANGE:
			addr_len = 4;
			break;
		case TS_IPV6_ADDR_RANGE:
			addr_len = 16;
			break;
		default:
			return FALSE;
	}

	reader = bio_reader_create(this->ts_data);
	if (!reader->read_uint16(reader, start_port) ||
		!reader->read_uint16(reader, end_port) ||
		!reader->read_data(reader, addr_len, start_addr) ||
		!reader->read_data(reader, addr_len, end_addr) ||
		reader->remaining(reader) > 0)
	{
		reader->destroy(reader);
		return FALSE;
	}
	reader->destroy(reader);
	return TRUE;
}

METHOD(payload_t, verify, status_t,
	private_traffic_selector_substructure_t *this)
{
	switch (this->ts_type)
	{
		case TS_IPV4_ADDR_RANGE:
		case TS_IPV6_ADDR_RANGE:
		{
			uint16_t start_port, end_port;
			chunk_t start_addr, end_addr;

			if (!parse_ts_data(this, &start_port, &end_port, &start_addr,
							   &end_addr))
```

L117-L127 按 `ts_type` 决定地址长度：`TS_IPV4_ADDR_RANGE` 为 4 字节、`TS_IPV6_ADDR_RANGE` 为 16 字节，其它类型直接返回 FALSE；L129-L141 用 `bio_reader` 依次读取起始端口、结束端口、起始地址、结束地址，并要求读取后剩余字节数为 0，否则销毁 reader 返回 FALSE；L143-L155 的 verify 对两种地址范围类型调用该解析函数。

“必须恰好填满”是这条解析路径的关键：多出的任何字节都会让整个流量选择器判为非法，因此攻击者无法通过附加数据来构造“看起来合法但含隐藏信息”的选择器。端口与地址范围是策略协商的最小单位，这一层的严格解析直接支撑了后续 CHILD_SA 流量选择器比较的可靠性。

### 20. ts_payload.c：子结构计数不一致时的静默失败

原文件 `src/libcharon/encoding/payloads/ts_payload.c` L124-147：
```c
METHOD(payload_t, verify, status_t,
	private_ts_payload_t *this)
{
	enumerator_t *enumerator;
	payload_t *substr;
	status_t status = SUCCESS;

	if (this->ts_num != this->substrs->get_count(this->substrs))
	{
		return FAILED;
	}
	enumerator = this->substrs->create_enumerator(this->substrs);
	while (enumerator->enumerate(enumerator, &substr))
	{
		status = substr->verify(substr);
		if (status != SUCCESS)
		{
			break;
		}
	}
	enumerator->destroy(enumerator);

	return status;
}
```

L131-L134 要求声明的选择器数量 `ts_num` 与实际子结构数量一致，不一致时直接返回 `FAILED`；L135-L145 逐个子结构调用 verify，任一失败即中断并返回该失败状态，成功则返回 `SUCCESS`。

值得注意的是第一条分支没有任何日志输出：计数不一致属于“无日志失败”路径，排查时只能靠上层错误或网络侧报文对比发现。这也说明在 strongSwan 的解析层，日志覆盖并不完整，检测方不能假设“所有被拒绝的报文都会留下日志”。

## 四、加密负载、ID 负载与删除负载

### 21. encrypted_payload.c：解密后明文的解析与校验链

原文件 `src/libcharon/encoding/payloads/encrypted_payload.c` L572-613：
```c
/**
 * Parse the payloads after decryption.
 */
static status_t parse(private_encrypted_payload_t *this, chunk_t plain)
{
	parser_t *parser;
	payload_type_t type = this->next_payload;

	if (type != PL_NONE &&
		(plain.len < 4 || untoh16(plain.ptr + 2) > plain.len))
	{
		DBG1(DBG_ENC, "invalid %N payload length, decryption failed?",
			 payload_type_names, type);
		return PARSE_ERROR;
	}

	parser = parser_create(plain);
	parser->set_major_version(parser, this->type == PLV1_ENCRYPTED ? 1 : 2);
	while (type != PL_NONE)
	{
		payload_t *payload;

		if (parser->parse_payload(parser, type, &payload) != SUCCESS)
		{
			parser->destroy(parser);
			return PARSE_ERROR;
		}
		if (payload->verify(payload) != SUCCESS)
		{
			DBG1(DBG_ENC, "%N verification failed",
				 payload_type_names, payload->get_type(payload));
			payload->destroy(payload);
			parser->destroy(parser);
			return VERIFY_ERROR;
		}
		type = payload->get_next_type(payload);
		this->payloads->insert_last(this->payloads, payload);
	}
	parser->destroy(parser);
	DBG2(DBG_ENC, "parsed content of encrypted payload");
	return SUCCESS;
}
```

L580-L586 在解析前先做长度 sanity 检查：若下一负载类型非空且明文长度小于 4 字节、或明文中声明的负载长度超过明文总长，则输出 `invalid %N payload length, decryption failed?` 并返回 `PARSE_ERROR`；L588-L589 创建解析器并按负载类型设置主版本（`PLV1_ENCRYPTED` 为 1，否则为 2）；L590-L609 循环解析后续负载，解析失败返回 `PARSE_ERROR`，verify 失败则输出 `%N verification failed`、销毁负载并返回 `VERIFY_ERROR`，成功则按 next type 继续并插入负载列表。

这段代码说明解密后的明文与明文报文走同一条解析与校验链，没有任何“内层负载放宽检查”的路径；错误码区分结构错误与语义错误，日志把长度异常归因为“解密失败?”，属于实现给出的推测性提示。检测方应注意：内层负载违规同样会导致整条消息失败，而不会只丢弃内层负载。

### 22. encrypted_payload.c：AEAD 解密的布局切分与长度、完整性边界

原文件 `src/libcharon/encoding/payloads/encrypted_payload.c` L615-660：
```c
/**
 * Decrypts the given data in-place and returns a chunk pointing to the
 * resulting plaintext.
 */
static status_t decrypt_content(char *label, aead_t *aead, chunk_t encrypted,
								chunk_t assoc, chunk_t *plain)
{
	chunk_t iv, padding, icv, crypt;
	size_t bs;

	/* prepare data to authenticate-decrypt:
	 * | IV | plain | padding | ICV |
	 *       \____crypt______/   ^
	 *              |           /
	 *              v          /
	 *     assoc -> + ------->/
	 */
	bs = aead->get_block_size(aead);
	iv.len = aead->get_iv_size(aead);
	iv.ptr = encrypted.ptr;
	icv.len = aead->get_icv_size(aead);
	icv.ptr = encrypted.ptr + encrypted.len - icv.len;
	crypt.ptr = iv.ptr + iv.len;
	crypt.len = encrypted.len - iv.len;

	if (iv.len + icv.len >= encrypted.len ||
		(crypt.len - icv.len) % bs)
	{
		DBG1(DBG_ENC, "decrypting %s payload failed, invalid length", label);
		return FAILED;
	}

	DBG3(DBG_ENC, "%s decryption:", label);
	DBG3(DBG_ENC, "IV %B", &iv);
	DBG3(DBG_ENC, "encrypted %B", &crypt);
	DBG3(DBG_ENC, "ICV %B", &icv);
	DBG3(DBG_ENC, "assoc %B", &assoc);

	if (!aead->decrypt(aead, crypt, assoc, iv, NULL))
	{
		DBG1(DBG_ENC, "verifying %s integrity failed", label);
		return FAILED;
	}

	*plain = chunk_create(crypt.ptr, crypt.len - icv.len);
	padding.len = plain->ptr[plain->len - 1] + 1;
```

L625-L631 用注释图说明数据布局为 `| IV | plain | padding | ICV |`，其中 IV 与 ICV 之外的密文部分与关联数据一起参与认证解密；L632-L638 取块大小、IV 长度与 ICV 长度，ICV 位于密文末尾，密文从 IV 之后开始；L640-L645 若 `iv.len + icv.len >= encrypted.len` 或密文长度去掉 ICV 后不是块大小的整数倍，则输出 `decrypting %s payload failed, invalid length` 并返回 `FAILED`；L647-L657 在 DBG3 级别打印 IV、密文、ICV 与关联数据，AEAD 解密失败则输出 `verifying %s integrity failed`；L659-L660 计算明文长度并由最后一字节加一得出填充长度。

这是整条消息的密码学边界：长度校验先于解密，避免对畸形输入做密码运算；填充长度完全由明文最后一字节决定，因此该字节是解析填充的关键输入。DBG3 级别的 IV、密文与 ICV 输出属于调试信息，若在生产日志中开启会泄露报文内容，审计日志级别时应关注这一点。

### 23. id_payload.c：ID 类型与数据长度的绑定校验

原文件 `src/libcharon/encoding/payloads/id_payload.c` L163-193：
```c
METHOD(payload_t, verify, status_t,
	private_id_payload_t *this)
{
	bool bad_length = FALSE;

	if ((this->type == PLV1_NAT_OA || this->type == PLV1_NAT_OA_DRAFT_00_03) &&
		this->id_type != ID_IPV4_ADDR && this->id_type != ID_IPV6_ADDR)
	{
		DBG1(DBG_ENC, "invalid ID type %N for %N payload", id_type_names,
			 this->id_type, payload_type_short_names, this->type);
		return FAILED;
	}
	switch (this->id_type)
	{
		case ID_IPV4_ADDR_RANGE:
		case ID_IPV4_ADDR_SUBNET:
			bad_length = this->id_data.len != 8;
			break;
		case ID_IPV6_ADDR_RANGE:
		case ID_IPV6_ADDR_SUBNET:
			bad_length = this->id_data.len != 32;
			break;
	}
	if (bad_length)
	{
		DBG1(DBG_ENC, "invalid %N length (%d bytes)",
			 id_type_names, this->id_type, this->id_data.len);
		return FAILED;
	}
	return SUCCESS;
}
```

L168-L174 对 IKEv1 的 NAT OA 负载（含 draft-00-03 变体）要求 ID 类型必须是 IPv4 或 IPv6 地址，否则输出 `invalid ID type %N for %N payload` 并返回 `FAILED`；L175-L185 规定 IPv4 地址范围与子网类型的 ID 数据必须恰好 8 字节，IPv6 对应类型必须恰好 32 字节；L186-L191 在长度违规时输出 `invalid %N length (%d bytes)`。

ID 负载是身份判定的输入，长度与类型强绑定意味着实现不接受“类型声明与数据长度不符”的身份。NAT OA 的类型限制属于 IKEv1 特有路径，IKEv2 不经过这一分支。检测方在分析身份伪造尝试时，可以把类型与长度不匹配的 ID 负载视为必然被拒的输入。

### 24. delete_payload.c：删除负载的 SPI 尺寸与数量自洽校验

原文件 `src/libcharon/encoding/payloads/delete_payload.c` L168-205：
```c
METHOD(payload_t, verify, status_t,
	private_delete_payload_t *this)
{
	switch (this->protocol_id)
	{
		case PROTO_AH:
		case PROTO_ESP:
			if (this->spi_size != 4)
			{
				return FAILED;
			}
			break;
		case PROTO_IKE:
		case 0:
			if (this->type == PLV2_DELETE)
			{	/* IKEv2 deletion has no spi assigned! */
				if (this->spi_size != 0)
				{
					return FAILED;
				}
			}
			else
			{	/* IKEv1 uses the two concatenated ISAKMP cookies as SPI */
				if (this->spi_size != 16)
				{
					return FAILED;
				}
			}
			break;
		default:
			return FAILED;
	}
	if (this->spis.len != (this->spi_count * this->spi_size))
	{
		return FAILED;
	}
	return SUCCESS;
}
```

L171-L179 要求 AH 与 ESP 的 `spi_size` 恰好为 4；L180-L196 对 IKE 协议（或协议号 0）区分两代行为：IKEv2 删除负载不允许携带 SPI（`spi_size` 必须为 0），IKEv1 则使用两个 ISAKMP cookie 拼接成的 16 字节 SPI；其它协议号直接返回 `FAILED`；L200-L203 最后要求 SPI 数据总长度恰好等于 `spi_count * spi_size`。

删除负载直接决定哪些 SA 被销毁，因此这里的校验是“静默但严格”的：任何不一致都会返回失败而不输出日志。IKEv1 与 IKEv2 的差异（16 字节 cookie SPI 与 0 字节）也在此显式区分。检测方需要知道，删除类报文的异常不会在日志中留下解析错误行，只能从 SA 状态变化或后续重协商行为推断。
