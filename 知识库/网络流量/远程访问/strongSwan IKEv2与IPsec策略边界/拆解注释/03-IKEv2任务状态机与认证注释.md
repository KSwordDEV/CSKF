# 拆解注释 03：IKEv2 任务状态机、认证与密钥材料

本篇围绕 strongSwan 标签 `6.2.0`（解引用提交 `c9ee45a62acdf39abc0a4a8935d18e67901b8a00`，提交日期 2026-12-07）归档的 `src/libcharon/sa/ikev2/` 任务管理器、IKE_INIT、IKE_AUTH、公钥与 PSK 认证器、CHILD_SA 创建与重协商、MOBIKE 以及密钥材料派生，节选 22 处上游原文并逐段说明。

所有路径相对归档目录 `上游原文/strongswan-6.2.0/`，代码块按 1-based 闭区间逐行抽取，未改动任何字符。全部内容为静态阅读，未安装、未编译、未启动或执行 strongSwan、charon 或任何依赖，未发起任何 IKE 握手、EAP 轮次、CHILD_SA 协商或重协商，未运行任何测试，结论未执行、未实测。逐文件字节与行号可对照 [上游原文/README.md](../上游原文/README.md)，机制主线见 [机制与源码拆解.md](../机制与源码拆解.md)。

## 一、任务管理器与 IKE_INIT

### 1. task_manager_v2.c：重传放弃、MOBIKE 探测与告警

原文件 `src/libcharon/sa/ikev2/task_manager_v2.c` L371-440：
```c
METHOD(task_manager_t, retransmit, status_t,
	private_task_manager_t *this, uint32_t message_id)
{
	if (message_id == this->initiating.mid &&
		array_count(this->initiating.packets))
	{
		uint32_t timeout;
		job_t *job;
		enumerator_t *enumerator;
		packet_t *packet;
		task_t *task;
		ike_mobike_t *mobike = NULL;

		array_get(this->initiating.packets, 0, &packet);

		/* check if we are retransmitting a MOBIKE routability check */
		if (this->initiating.type == INFORMATIONAL)
		{
			enumerator = array_create_enumerator(this->active_tasks);
			while (enumerator->enumerate(enumerator, (void*)&task))
			{
				if (task->get_type(task) == TASK_IKE_MOBIKE)
				{
					mobike = (ike_mobike_t*)task;
					break;
				}
			}
			enumerator->destroy(enumerator);
		}

		if (!mobike || !mobike->is_probing(mobike))
		{
			if (this->initiating.retransmitted > this->retransmit.tries)
			{
				DBG1(DBG_IKE, "giving up after %d retransmits",
					 this->initiating.retransmitted - 1);
				charon->bus->alert(charon->bus, ALERT_RETRANSMIT_SEND_TIMEOUT,
								   packet);
				return DESTROY_ME;
			}
			timeout = retransmission_timeout(&this->retransmit,
											 this->initiating.retransmitted, TRUE);
			if (this->initiating.retransmitted)
			{
				DBG1(DBG_IKE, "retransmit %d of request with message ID %d",
					 this->initiating.retransmitted, message_id);
				charon->bus->alert(charon->bus, ALERT_RETRANSMIT_SEND, packet,
								   this->initiating.retransmitted);
				this->initiating.retransmit_sent = TRUE;
			}
			if (!mobike)
			{
				send_packets(this, this->initiating.packets,
							 this->ike_sa->get_my_host(this->ike_sa),
							 this->ike_sa->get_other_host(this->ike_sa));
			}
			else
			{
				if (!mobike->transmit(mobike, packet))
				{
					DBG1(DBG_IKE, "no route found to reach peer, MOBIKE update "
						 "deferred");
					this->ike_sa->set_condition(this->ike_sa, COND_STALE, TRUE);
					this->initiating.deferred = TRUE;
					return INVALID_STATE;
				}
				else if (mobike->is_probing(mobike))
				{
					timeout = ROUTABILITY_CHECK_INTERVAL;
				}
```

L374-L378 只在消息号等于发起侧 `mid` 且仍有待发报文时才进入重传逻辑；L386-L399 若当前发起的是 INFORMATIONAL 交换，会在活动任务中查找 `TASK_IKE_MOBIKE`，以判断这是否是一次 MOBIKE 可达性探测；L401-L410 在非探测情形下比较已重传次数与 `retransmit.tries`，超过则输出 `giving up after %d retransmits`、发出 `ALERT_RETRANSMIT_SEND_TIMEOUT` 并返回 `DESTROY_ME`。

L411-L420 按 `retransmission_timeout` 计算下次超时，非首次重传时输出 `retransmit %d of request with message ID %d`、发出 `ALERT_RETRANSMIT_SEND` 并置 `retransmit_sent`；L421-L440 区分普通发送与 MOBIKE 发送：后者调用 `mobike->transmit`，失败时输出 `no route found to reach peer, MOBIKE update deferred`、把 SA 标记为 `COND_STALE`、置 `deferred` 并返回 `INVALID_STATE`，探测中则把超时改为 `ROUTABILITY_CHECK_INTERVAL`。

这段代码给出两条不同的失败路径：重传耗尽导致 SA 被销毁（伴随超时告警），以及 MOBIKE 找不到路由导致更新被延后（SA 保留但标记为陈旧）。检测方在解释“重传很多次后仍无响应”时，应先确认是否处于 MOBIKE 探测，因为探测使用独立的间隔常量。

### 2. task_manager_v2.c：解析失败到通知与日志的映射

原文件 `src/libcharon/sa/ikev2/task_manager_v2.c` L1618-1680：
```c
static status_t parse_message(private_task_manager_t *this, message_t *msg)
{
	status_t parse_status, status;
	uint8_t type = 0;

	if (derive_keys(this, this->passive_tasks))
	{
		parse_status = msg->parse_body(msg, this->ike_sa->get_keymat(this->ike_sa));

		if (parse_status == SUCCESS)
		{
			parse_status = has_unsupported_critical_payload(msg, &type);
		}

		status = parse_status;
	}
	else
	{	/* there is no point in trying again */
		parse_status = INVALID_STATE;
		status = DESTROY_ME;
	}

	if (parse_status != SUCCESS)
	{
		bool is_request = msg->get_request(msg);

		switch (parse_status)
		{
			case NOT_SUPPORTED:
				DBG1(DBG_IKE, "critical unknown payloads found");
				if (is_request)
				{
					send_notify_response(this, msg,
										 UNSUPPORTED_CRITICAL_PAYLOAD,
										 chunk_from_thing(type));
					incr_mid(this, FALSE);
				}
				break;
			case PARSE_ERROR:
				DBG1(DBG_IKE, "message parsing failed");
				if (is_request)
				{
					status = send_invalid_syntax(this, msg);
				}
				break;
			case VERIFY_ERROR:
				DBG1(DBG_IKE, "message verification failed");
				if (is_request)
				{
					status = send_invalid_syntax(this, msg);
				}
				break;
			case FAILED:
				DBG1(DBG_IKE, "integrity check failed");
				/* ignored */
				break;
			case INVALID_STATE:
				DBG1(DBG_IKE, "found encrypted message, but no keys available");
			default:
				break;
		}
		DBG1(DBG_IKE, "%N %s with message ID %d processing failed",
			 exchange_type_names, msg->get_exchange_type(msg),
```

L1623-L1638 只有在 `derive_keys` 成功时才解析消息体并检查是否存在不受支持的关键负载；派生密钥失败时把解析状态置为 `INVALID_STATE`、整体状态置为 `DESTROY_ME`，注释明确写着“没有必要再试一次”。L1640-L1680 按解析状态分类处理：`NOT_SUPPORTED` 输出 `critical unknown payloads found`，若是请求则回 `UNSUPPORTED_CRITICAL_PAYLOAD` 通知并递增消息号；`PARSE_ERROR` 与 `VERIFY_ERROR` 分别输出 `message parsing failed` 与 `message verification failed`，请求则调用 `send_invalid_syntax`；`FAILED` 输出 `integrity check failed` 并注明“忽略”；`INVALID_STATE` 输出 `found encrypted message, but no keys available`；最后统一输出 `%N %s with message ID %d processing failed`。

这张映射表是网络侧可见拒绝原因的直接来源：关键未知负载会得到明确通知，语法与校验错误回 INVALID_SYNTAX，而完整性校验失败被静默忽略（不回复）。最后一种行为意味着攻击者可以无成本地探测完整性检查，而防守方在没有调试日志时看不到任何痕迹。

### 3. task_manager_v2.c：按交换类型与 SA 状态拒绝请求

原文件 `src/libcharon/sa/ikev2/task_manager_v2.c` L1711-1769：
```c
static inline bool reject_request(private_task_manager_t *this,
								  message_t *msg)
{
	ike_sa_state_t state;
	exchange_type_t type;
	ike_sa_id_t *ike_sa_id;
	bool reject = FALSE;

	state = this->ike_sa->get_state(this->ike_sa);
	type = msg->get_exchange_type(msg);

	/* reject messages if not received in specific states */
	switch (type)
	{
		case IKE_SA_INIT:
			reject = state != IKE_CREATED;
			break;
		case IKE_INTERMEDIATE:
			/* only accept this if we have not yet completed the KEs */
			reject = state != IKE_CONNECTING ||
					 !has_queued(this, TASK_QUEUE_PASSIVE, TASK_IKE_INIT);
			break;
		case IKE_AUTH:
			reject = state != IKE_CONNECTING;
			break;
		case INFORMATIONAL:
		case CREATE_CHILD_SA:
		case IKE_FOLLOWUP_KE:
		default:
			reject = state == IKE_CREATED || state == IKE_CONNECTING;
			break;
	}

	if (!reject)
	{
		switch (state)
		{
			/* after rekeying we only expect a DELETE in an INFORMATIONAL */
			case IKE_REKEYED:
				reject = type != INFORMATIONAL;
				break;
			/* also reject requests for half-open IKE_SAs as initiator */
			case IKE_CREATED:
			case IKE_CONNECTING:
				ike_sa_id = this->ike_sa->get_id(this->ike_sa);
				reject = ike_sa_id->is_initiator(ike_sa_id);
				break;
			default:
				break;
		}
	}

	if (reject)
	{
		DBG1(DBG_IKE, "ignoring %N in IKE_SA state %N", exchange_type_names,
			 type, ike_sa_state_names, state);
	}
	return reject;
}
```

L1722-L1742 按交换类型给出状态约束：`IKE_SA_INIT` 只在 `IKE_CREATED` 接受；`IKE_INTERMEDIATE` 要求状态为 `IKE_CONNECTING` 且被动队列中仍有 `TASK_IKE_INIT`（注释说明只有在密钥交换尚未完成时才接受）；`IKE_AUTH` 要求 `IKE_CONNECTING`；`INFORMATIONAL`、`CREATE_CHILD_SA`、`IKE_FOLLOWUP_KE` 等在 `IKE_CREATED` 或 `IKE_CONNECTING` 时一律拒绝。L1744-L1761 追加两条规则：状态为 `IKE_REKEYED` 时只接受 INFORMATIONAL（注释说明重协商后只期待删除）；状态为 `IKE_CREATED` 或 `IKE_CONNECTING` 且本端是发起方时拒绝所有请求。L1763-L1767 在拒绝时输出 `ignoring %N in IKE_SA state %N`。

这是状态机对“时序非法”报文的过滤，并且是静默忽略：不回复、不发通知，只留一条日志。检测方需要知道，乱序或跨状态投递的报文不会引发任何响应，因此“请求无响应”既可能是网络丢包，也可能是被状态机丢弃，必须结合日志中的 `ignoring` 行区分。

### 4. task_manager_v2.c：消息号窗口、重传识别与 mid 同步

原文件 `src/libcharon/sa/ikev2/task_manager_v2.c` L1856-1925：
```c
METHOD(task_manager_t, process_message, status_t,
	private_task_manager_t *this, message_t *msg)
{
	host_t *me, *other;
	status_t status;
	uint32_t mid, *expected_mid = NULL;
	bool schedule_delete_job = FALSE;

	me = msg->get_destination(msg);
	other = msg->get_source(msg);
	mid = msg->get_message_id(msg);

	charon->bus->message(charon->bus, msg, TRUE, FALSE);

	if (msg->get_request(msg))
	{
		bool potential_mid_sync = FALSE;

		switch (is_retransmit(this, msg))
		{
			case ALREADY_DONE:
				DBG1(DBG_IKE, "received retransmit of request with ID %d, "
					 "retransmitting response", mid);
				charon->bus->alert(charon->bus, ALERT_RETRANSMIT_RECEIVE, msg);
				send_packets(this, this->responding.packets,
							 msg->get_destination(msg), msg->get_source(msg));
				return SUCCESS;
			case INVALID_ARG:
				if (mid == 0 && is_potential_mid_sync(this, msg))
				{
					potential_mid_sync = TRUE;
				}
				else
				{
					expected_mid = &this->responding.mid;
					break;
				}
				/* check if it's actually an MID sync message */
			case NEED_MORE:
				status = parse_message(this, msg);
				if (potential_mid_sync && status == SUCCESS &&
					!is_mid_sync(this, msg))
				{
					expected_mid = &this->responding.mid;
				}
				break;
			case FAILED:
			default:
				return FAILED;
		}
	}
	else
	{
		if (mid == this->initiating.mid)
		{
			status = parse_message(this, msg);
		}
		else
		{
			expected_mid = &this->initiating.mid;
		}
	}

	if (expected_mid)
	{
		DBG1(DBG_IKE, "received message ID %d, expected %d, ignored",
			 mid, *expected_mid);
		return SUCCESS;
	}
	else if (status != SUCCESS)
```

L1868 先通过总线通知消息到达；L1870-L1906 处理请求：若被识别为已完成的重传（`ALREADY_DONE`），则输出 `received retransmit of request with ID %d, retransmitting response`、发出 `ALERT_RETRANSMIT_RECEIVE`、重发缓存的响应并直接返回成功；若消息号非法（`INVALID_ARG`）且消息号为 0 并可能是 mid 同步消息，则标记 `potential_mid_sync`，否则记录期望消息号；若需要更多处理则解析消息，并在确认不是真正的 mid 同步消息时回退为期望消息号不匹配；`FAILED` 等情况直接返回失败。L1907-L1917 处理响应：只有消息号等于发起侧 `mid` 才解析，否则记录期望值。L1919-L1924 一旦存在期望消息号，就输出 `received message ID %d, expected %d, ignored` 并返回成功。

消息号是 IKEv2 的窗口与顺序基础：实现既用它在收到重复请求时重发缓存响应（幂等），也用它丢弃窗口外的报文。mid 同步是消息号丢失后的补救路径，属于实现特有的宽松点。检测方在分析“为什么某个请求没有响应”时，应把消息号是否在窗口内作为首要判据。

### 5. task_manager_v2.h：IKEv2 任务管理器的最小公开接口

原文件 `src/libcharon/sa/ikev2/task_manager_v2.h` L25-47：
```c
typedef struct task_manager_v2_t task_manager_v2_t;

#include <sa/task_manager.h>

/**
 * Task manager, IKEv2 variant.
 */
struct task_manager_v2_t {

	/**
	 * Implements task_manager_t.
	 */
	task_manager_t task_manager;
};

/**
 * Create an instance of the task manager.
 *
 * @param ike_sa		IKE_SA to manage.
 */
task_manager_v2_t *task_manager_v2_create(ike_sa_t *ike_sa);

#endif /** TASK_MANAGER_V2_H_ @}*/
```

L25-L38 声明 `task_manager_v2_t` 仅包含 `task_manager_t` 基类，L40-L45 只暴露一个工厂函数 `task_manager_v2_create(ike_sa)`。

公开接口极小意味着所有队列、重传、消息号与任务状态都封装在实现文件中，外部只能通过 `task_manager_t` 的抽象方法驱动它。这解释了为什么本专题对任务管理器的机制判断全部落在 `task_manager_v2.c` 的具体行号上；同时也说明，除归档的这份实现外没有其它可见的配置面可以改变其行为。

### 6. ike_init.c：重试上限与多次密钥交换的状态字段

原文件 `src/libcharon/sa/ikev2/tasks/ike_init.c` L33-90：
```c
/** maximum retries to do with cookies/other ke methods */
#define MAX_RETRIES 5

/** maximum number of key exchanges (including the initial one) */
#define MAX_KEY_EXCHANGES (ADDITIONAL_KEY_EXCHANGE_7 - \
						   ADDITIONAL_KEY_EXCHANGE_1 + 2)

typedef struct private_ike_init_t private_ike_init_t;

/**
 * Private members of a ike_init_t task.
 */
struct private_ike_init_t {

	/**
	 * Public methods and task_t interface.
	 */
	ike_init_t public;

	/**
	 * Assigned IKE_SA.
	 */
	ike_sa_t *ike_sa;

	/**
	 * Are we the initiator?
	 */
	bool initiator;

	/**
	 * Key exchanges to perform
	 */
	struct {
		transform_type_t type;
		key_exchange_method_t method;
		bool done;
		bool derived;
	} key_exchanges[MAX_KEY_EXCHANGES];

	/**
	 * Current key exchange
	 */
	int ke_index;

	/**
	 * Key exchange method from the parsed or sent KE payload
	 */
	key_exchange_method_t ke_method;

	/**
	 * Current key exchange object
	 */
	key_exchange_t *ke;

	/**
	 * All key exchanges performed during rekeying (key_exchange_t)
	 */
	array_t *kes;
```

L33-L38 定义 `MAX_RETRIES 5`（使用 cookie 或其它密钥交换方法时的最大重试次数）以及 `MAX_KEY_EXCHANGES`，后者由 `ADDITIONAL_KEY_EXCHANGE_7 - ADDITIONAL_KEY_EXCHANGE_1 + 2` 计算得出，即包含初始交换在内的最大密钥交换次数；L45-L90 的私有结构包含 `initiator`、定长 `key_exchanges` 数组（每项含变换类型、方法、done 与 derived 标志）、当前索引 `ke_index`、从报文或配置得到的 `ke_method`、当前密钥交换对象 `ke` 以及重协商期间使用的 `kes` 数组。

这两个常量界定了 IKE_SA_INIT 阶段的降级空间：最多 5 次重试（cookie 挑战与 INVALID_KE_PAYLOAD 都会消耗重试次数），以及由附加密钥交换枚举决定的交换轮数上限。`done` 与 `derived` 两个标志说明实现区分“交换已完成”与“密钥已派生”，是多轮密钥交换的进度判据。

### 7. ike_init.c：发起方构建、重试放弃与 DH 组偏好

原文件 `src/libcharon/sa/ikev2/tasks/ike_init.c` L822-895：
```c
METHOD(task_t, build_i, status_t,
	private_ike_init_t *this, message_t *message)
{
	ike_cfg_t *ike_cfg;

	ike_cfg = this->ike_sa->get_ike_cfg(this->ike_sa);

	DBG0(DBG_IKE, "initiating IKE_SA %s[%u] to %H",
		 this->ike_sa->get_name(this->ike_sa),
		 this->ike_sa->get_unique_id(this->ike_sa),
		 this->ike_sa->get_other_host(this->ike_sa));
	this->ike_sa->set_state(this->ike_sa, IKE_CONNECTING);

	if (this->retry >= MAX_RETRIES)
	{
		DBG1(DBG_IKE, "giving up after %d retries", MAX_RETRIES);
		return FAILED;
	}

	/* if we are retrying after an INVALID_KE_PAYLOAD we already have one */
	if (!this->ke)
	{
		if (this->old_sa &&
			lib->settings->get_bool(lib->settings,
								"%s.prefer_previous_dh_group", TRUE, lib->ns))
		{	/* reuse the KE method we used for the old IKE_SA when rekeying */
			proposal_t *proposal;
			uint16_t ke_method;

			proposal = this->old_sa->get_proposal(this->old_sa);
			if (proposal->get_algorithm(proposal, KEY_EXCHANGE_METHOD,
										&ke_method, NULL))
			{
				this->ke_method = ke_method;
			}
			else
			{	/* this shouldn't happen, but let's be safe */
				this->ke_method = ike_cfg->get_algorithm(ike_cfg,
														 KEY_EXCHANGE_METHOD);
			}
		}
		else
		{
			this->ke_method = ike_cfg->get_algorithm(ike_cfg,
													 KEY_EXCHANGE_METHOD);
		}
		this->ke = this->keymat->keymat.create_ke(&this->keymat->keymat,
												  this->ke_method);
		if (!this->ke)
		{
			DBG1(DBG_IKE, "configured key exchange method %N not supported",
				 key_exchange_method_names, this->ke_method);
			return FAILED;
		}
	}
	else if (this->ke->get_method(this->ke) != this->ke_method)
	{	/* reset KE instance if method changed (INVALID_KE_PAYLOAD) */
		this->ke->destroy(this->ke);
		this->ke = this->keymat->keymat.create_ke(&this->keymat->keymat,
												  this->ke_method);
		if (!this->ke)
		{
			DBG1(DBG_IKE, "requested key exchange method %N not supported",
				 key_exchange_method_names, this->ke_method);
			return FAILED;
		}
	}

	/* generate nonce only when we are trying the first time */
	if (this->my_nonce.ptr == NULL)
	{
		if (!generate_nonce(this))
		{
			return FAILED;
```

L829-L833 输出 `initiating IKE_SA %s[%u] to %H` 并把状态置为 `IKE_CONNECTING`；L835-L839 在重试次数达到 `MAX_RETRIES` 时输出 `giving up after %d retries` 并返回失败。L841-L876 在尚无密钥交换对象时选择方法：若处于重协商且设置项 `%s.prefer_previous_dh_group`（默认 TRUE）启用，则复用旧 IKE_SA 提案中的密钥交换方法，取不到时回退到配置；否则直接使用配置的方法；创建失败输出 `configured key exchange method %N not supported`。L877-L888 在已有对象但方法变化时（INVALID_KE_PAYLOAD 之后的重试）销毁并重建，失败则输出 `requested key exchange method %N not supported`。L890-L895 说明只有在首次尝试时才生成 nonce。

这段实现把三类行为放在一起：重试上限决定握手最多尝试几次，`prefer_previous_dh_group` 决定重协商时是否沿用旧 DH 组，方法变化时重建密钥交换对象。nonce 只生成一次意味着重试不会更换本端 nonce，这是重传与重试语义的一部分；检测方若观察到同一 nonce 搭配不同 KE 方法的多次 IKE_SA_INIT，应判断为 INVALID_KE_PAYLOAD 重试而非新会话。

### 8. ike_init.c：响应方的三种拒绝与降级路径

原文件 `src/libcharon/sa/ikev2/tasks/ike_init.c` L1107-1175：
```c
METHOD(task_t, build_r, status_t,
	private_ike_init_t *this, message_t *message)
{
	identification_t *gateway;

	/* check if we have everything we need */
	if (this->proposal == NULL ||
		this->other_nonce.len == 0 || this->my_nonce.len == 0)
	{
		DBG1(DBG_IKE, "received proposals unacceptable");
		message->add_notify(message, TRUE, NO_PROPOSAL_CHOSEN, chunk_empty);
		return FAILED;
	}

	/* check if we'd have to redirect the client */
	if (!this->old_sa &&
		this->ike_sa->supports_extension(this->ike_sa, EXT_IKE_REDIRECTION) &&
		charon->redirect->redirect_on_init(charon->redirect, this->ike_sa,
										   &gateway))
	{
		chunk_t data;

		DBG1(DBG_IKE, "redirecting peer to %Y", gateway);
		data = redirect_data_create(gateway, this->other_nonce);
		message->add_notify(message, TRUE, REDIRECT, data);
		gateway->destroy(gateway);
		chunk_free(&data);
		return FAILED;
	}

	if (!this->ke ||
		!this->proposal->has_transform(this->proposal, KEY_EXCHANGE_METHOD,
									   this->ke_method))
	{
		uint16_t group;

		if (this->proposal->get_algorithm(this->proposal, KEY_EXCHANGE_METHOD,
										  &group, NULL) &&
			this->ke_method != group)
		{
			DBG1(DBG_IKE, "key exchange method %N unacceptable, requesting %N",
				 key_exchange_method_names, this->ke_method,
				 key_exchange_method_names, group);
			this->ke_method = group;
			group = htons(group);
			message->add_notify(message, FALSE, INVALID_KE_PAYLOAD,
								chunk_from_thing(group));
		}
		else
		{
			DBG1(DBG_IKE, "no acceptable proposal found");
			message->add_notify(message, TRUE, NO_PROPOSAL_CHOSEN, chunk_empty);
		}
		return FAILED;
	}

	if (this->ke_failed)
	{
		DBG1(DBG_IKE, "applying KE public value failed");
		message->add_notify(message, TRUE, NO_PROPOSAL_CHOSEN, chunk_empty);
		return FAILED;
	}

	if (!build_payloads(this, message))
	{
		message->add_notify(message, TRUE, NO_PROPOSAL_CHOSEN, chunk_empty);
		return FAILED;
	}

```

L1112-L1119 在提案为空或任一 nonce 缺失时输出 `received proposals unacceptable` 并附加 `NO_PROPOSAL_CHOSEN`；L1121-L1135 在支持 IKE 重定向扩展且重定向判定命中时输出 `redirecting peer to %Y`、构造重定向数据并附加 `REDIRECT` 通知后返回失败；L1137-L1161 在密钥交换对象缺失或提案不含所选方法时，若提案中存在另一 DH 组则输出 `key exchange method %N unacceptable, requesting %N`、把 `ke_method` 改为该组并附加网络字节序的 `INVALID_KE_PAYLOAD`，否则输出 `no acceptable proposal found` 并附加 `NO_PROPOSAL_CHOSEN`。L1163-L1174 在应用对端公钥失败时输出 `applying KE public value failed`，在构建负载失败时同样回 `NO_PROPOSAL_CHOSEN`。

响应方的三种回应方式在这里一目了然：重定向（把客户端导向另一网关）、`INVALID_KE_PAYLOAD`（要求换 DH 组重试）与 `NO_PROPOSAL_CHOSEN`（直接拒绝）。它们是网络侧最常见的握手失败信号，且各自对应不同的后续行为：前两者会让客户端继续尝试，第三种通常终止。检测方应把这三种通知分开统计，而不是笼统记为“握手失败”。

## 二、IKE_AUTH 与认证器

### 9. ike_auth.c：按身份与提案选择 peer 配置

原文件 `src/libcharon/sa/ikev2/tasks/ike_auth.c` L406-459：
```c
static bool load_cfg_candidates(private_ike_auth_t *this)
{
	enumerator_t *enumerator;
	peer_cfg_t *peer_cfg;
	ike_cfg_t *ike_cfg;
	host_t *me, *other;
	identification_t *my_id, *other_id;
	proposal_t *ike_proposal;
	bool private;

	me = this->ike_sa->get_my_host(this->ike_sa);
	other = this->ike_sa->get_other_host(this->ike_sa);
	my_id = this->ike_sa->get_my_id(this->ike_sa);
	other_id = this->ike_sa->get_other_id(this->ike_sa);
	ike_proposal = this->ike_sa->get_proposal(this->ike_sa);
	private = this->ike_sa->supports_extension(this->ike_sa, EXT_STRONGSWAN) ||
			  lib->settings->get_bool(lib->settings, "%s.accept_private_algs",
									  FALSE, lib->ns);

	DBG1(DBG_CFG, "looking for peer configs matching %H[%Y]...%H[%Y]",
		 me, my_id, other, other_id);
	enumerator = charon->backends->create_peer_cfg_enumerator(charon->backends,
											me, other, my_id, other_id, IKEV2);
	while (enumerator->enumerate(enumerator, &peer_cfg))
	{
		/* ignore all configs that have no matching IKE proposal */
		ike_cfg = peer_cfg->get_ike_cfg(peer_cfg);
		if (!ike_cfg->has_proposal(ike_cfg, ike_proposal, private))
		{
			DBG2(DBG_CFG, "ignore candidate '%s' without matching IKE proposal",
				 peer_cfg->get_name(peer_cfg));
			continue;
		}
		peer_cfg->get_ref(peer_cfg);
		if (!this->peer_cfg)
		{	/* best match */
			this->peer_cfg = peer_cfg;
		}
		else
		{
			this->candidates->insert_last(this->candidates, peer_cfg);
		}
	}
	enumerator->destroy(enumerator);
	if (this->peer_cfg)
	{
		this->ike_sa->set_peer_cfg(this->ike_sa, this->peer_cfg);
		DBG1(DBG_CFG, "selected peer config '%s'",
			 this->peer_cfg->get_name(this->peer_cfg));
		return TRUE;
	}
	DBG1(DBG_CFG, "no matching peer config found");
	return FALSE;
}
```

L421-L423 把“是否接受私有算法”定义为 `EXT_STRONGSWAN` 扩展支持或设置项 `%s.accept_private_algs`（默认 FALSE）；L425-L428 输出 `looking for peer configs matching %H[%Y]...%H[%Y]` 并按本端与对端地址、身份枚举后端中的 peer 配置；L431-L438 忽略没有匹配 IKE 提案的候选（`ignore candidate '%s' without matching IKE proposal`）；L439-L448 把第一个匹配项作为最佳配置，其余加入候选列表；L450-L458 选中后输出 `selected peer config '%s'`，否则输出 `no matching peer config found`。

连接配置的选择发生在 IKE_AUTH 阶段，依赖身份与提案两个维度；`accept_private_algs` 默认关闭意味着默认不接受非标准算法，属于配置层的收紧点。检测方在排查“为什么某条连接没有按预期建立”时，应先确认身份与提案是否使配置落入候选集合，再看后续的认证轮次判定。

### 10. ike_auth.c：认证轮次合规判定与候选配置回退

原文件 `src/libcharon/sa/ikev2/tasks/ike_auth.c` L488-545：
```c
static bool update_cfg_candidates(private_ike_auth_t *this, bool strict)
{
	do
	{
		if (this->peer_cfg)
		{
			char *comply_error = NULL;
			enumerator_t *e1, *e2, *tmp;
			auth_cfg_t *c1, *c2;

			e1 = this->ike_sa->create_auth_cfg_enumerator(this->ike_sa, FALSE);
			e2 = this->peer_cfg->create_auth_cfg_enumerator(this->peer_cfg, FALSE);

			if (strict)
			{	/* swap lists in strict mode: all configured rounds must be
				 * fulfilled. If !strict, we check only the rounds done so far. */
				tmp = e1;
				e1 = e2;
				e2 = tmp;
			}
			while (e1->enumerate(e1, &c1))
			{
				/* check if done authentications comply to configured ones */
				if (!e2->enumerate(e2, &c2))
				{
					comply_error = "insufficient authentication rounds";
					break;
				}
				if (!strict && !c1->complies(c1, c2, TRUE))
				{
					comply_error = "non-matching authentication done";
					break;
				}
				if (strict && !c2->complies(c2, c1, TRUE))
				{
					comply_error = "constraint checking failed";
					break;
				}
			}
			e1->destroy(e1);
			e2->destroy(e2);
			if (this->ppk_checked && !ppk_cfg_matches(this, this->peer_cfg))
			{
				comply_error = "PPK policy mismatch";
			}
			if (!comply_error)
			{
				break;
			}
			DBG1(DBG_CFG, "selected peer config '%s' unacceptable: %s",
				 this->peer_cfg->get_name(this->peer_cfg), comply_error);
			this->peer_cfg->destroy(this->peer_cfg);
		}
		if (this->candidates->remove_first(this->candidates,
										(void**)&this->peer_cfg) != SUCCESS)
		{
			DBG1(DBG_CFG, "no alternative config found");
			this->peer_cfg = NULL;
```

L498-L507 取出本端已完成认证与配置侧认证两个枚举器，在严格模式下交换二者（注释说明严格模式要求所有配置的轮次都被满足，非严格模式只检查已完成的轮次）；L508-L526 逐轮比较，三种失败原因分别是 `insufficient authentication rounds`（配置侧轮次不够）、`non-matching authentication done`（非严格模式下已完成认证与配置不符）与 `constraint checking failed`（严格模式下约束检查失败）；L529-L532 在已检查 PPK 的情况下追加 `PPK policy mismatch`；L533-L545 无错误则结束，否则输出 `selected peer config '%s' unacceptable: %s`、销毁当前配置并从候选列表取下一个，取不到则输出 `no alternative config found`。

这套逻辑解释了多轮认证（尤其是多轮 EAP）场景下配置被反复切换的现象：同一个对端可能匹配多个配置，实现会按顺序验证并回退。日志中的 `unacceptable` 与紧随其后的原因字符串是判断“最终用了哪条配置、为什么放弃前一条”的唯一证据，检测与排障都应保留这类文本。

### 11. ike_auth.c：严格模式与 EAP-only 的判定边界

原文件 `src/libcharon/sa/ikev2/tasks/ike_auth.c` L1484-1532：
```c
static bool require_strict(private_ike_auth_t *this, bool mutual_eap)
{
	auth_cfg_t *cfg;

	if (this->eap_acceptable)
	{
		return FALSE;
	}

	cfg = this->ike_sa->get_auth_cfg(this->ike_sa, TRUE);
	switch ((uintptr_t)cfg->get(cfg, AUTH_RULE_AUTH_CLASS))
	{
		case AUTH_CLASS_EAP:
			if (mutual_eap && this->my_auth)
			{
				this->eap_acceptable = TRUE;
				return !this->my_auth->is_mutual(this->my_auth);
			}
			return TRUE;
		case AUTH_CLASS_PSK:
			return TRUE;
		case AUTH_CLASS_PUBKEY:
		case AUTH_CLASS_ANY:
		default:
			return FALSE;
	}
}

/**
 * Check if EAP-only authentication is allowed for the next remote config
 */
static bool eap_only_allowed(private_ike_auth_t *this)
{
	auth_cfg_t *cfg;

	cfg = get_auth_cfg(this, FALSE);
	if (!cfg)
	{
		return FALSE;
	}
	switch ((uintptr_t)cfg->get(cfg, AUTH_RULE_AUTH_CLASS))
	{
		case AUTH_CLASS_EAP:
		case AUTH_CLASS_ANY:
			return TRUE;
		default:
			return FALSE;
	}
}
```

L1488-L1491 若 `eap_acceptable` 已为真则不再要求严格；L1493-L1509 读取本端认证配置的 `AUTH_RULE_AUTH_CLASS`：`AUTH_CLASS_EAP` 时若处于互 EAP 且本端认证对象已存在，则置 `eap_acceptable` 并返回“本端认证是否非互”的取反结果，否则返回 TRUE；`AUTH_CLASS_PSK` 返回 TRUE；公钥类、ANY 与其它情况返回 FALSE。L1515-L1531 的 `eap_only_allowed` 读取远端配置，为空则 FALSE，认证类别为 EAP 或 ANY 时返回 TRUE，其它返回 FALSE。

这两个函数共同界定了 EAP 的放宽条件：严格模式主要针对 EAP 与 PSK，而“仅 EAP”是否被允许取决于远端配置是否声明为 EAP 或 ANY 类。它们是理解下一处节选中“响应方省略 AUTH 负载”处理逻辑的前提，也说明默认的 ANY 类配置会放宽这一判定。

### 12. ike_auth.c：响应方省略 AUTH 负载与授权钩子

原文件 `src/libcharon/sa/ikev2/tasks/ike_auth.c` L1655-1704：
```c
				{
					goto peer_auth_failed;
				}
				if (this->int_auth.ptr && this->other_auth->set_int_auth)
				{
					this->other_auth->set_int_auth(this->other_auth,
												   this->int_auth);
				}
			}
			else
			{
				/* responder omitted AUTH payload, indicating EAP-only, which
				 * must be allowed by the remote auth config */
				if (!eap_only_allowed(this))
				{
					DBG1(DBG_IKE, "responder omitted AUTH payload without "
						"configured EAP-only authentication");
					goto peer_auth_failed;
				}
				mutual_eap = TRUE;
			}
		}
		if (this->other_auth)
		{
			if (ppk_id_received && is_first_round(this, FALSE) &&
				this->other_auth->use_ppk)
			{
				this->other_auth->use_ppk(this->other_auth, this->ppk, FALSE);
			}
			switch (this->other_auth->process(this->other_auth, message))
			{
				case SUCCESS:
					break;
				case NEED_MORE:
					return NEED_MORE;
				default:
					goto peer_auth_failed;
			}
			this->other_auth->destroy(this->other_auth);
			this->other_auth = NULL;
		}
		/* another auth round done, invoke authorize hook */
		if (!charon->bus->authorize(charon->bus, FALSE))
		{
			DBG1(DBG_IKE, "authorization forbids IKE_SA, canceling");
			goto peer_auth_failed;
		}

		if (!mutual_eap)
		{
```

L1664-L1675 处理“响应方省略 AUTH 负载、表示仅使用 EAP”的情形：若 `eap_only_allowed` 不成立，则输出 `responder omitted AUTH payload without configured EAP-only authentication` 并跳转到对端认证失败；否则把 `mutual_eap` 置真。L1677-L1694 在存在对端认证对象时处理 PPK（首轮且收到 PPK 标识时调用 `use_ppk`），随后调用其 `process`：`SUCCESS` 继续、`NEED_MORE` 直接返回、其它情况跳转到认证失败。L1696-L1701 在每一轮认证完成后调用总线授权钩子 `charon->bus->authorize(charon->bus, FALSE)`，失败则输出 `authorization forbids IKE_SA, canceling` 并跳转到认证失败。

这段代码与归档 `NEWS` L4-L6 描述的 CVE-2026-132811（缺少 AUTH 负载的 IKE_AUTH 响应在 EAP 场景下可能导致客户端口令或哈希泄露给未认证对端）属于同一处机制：判定顺序是“先看远端配置是否允许仅 EAP，再进入认证器处理”。本专题只做静态阅读，未比对修复前后的差异，也未验证该版本是否已完整覆盖所有分支；授权钩子则提供了认证之后的第二道否决点。

### 13. pubkey_authenticator.c：证书 keyUsage 合规检查

原文件 `src/libcharon/sa/ikev2/authenticators/pubkey_authenticator.c` L600-618：
```c
static bool is_compliant_cert(auth_cfg_t *auth)
{
	certificate_t *cert;
	x509_t *x509;

	cert = auth->get(auth, AUTH_RULE_SUBJECT_CERT);
	if (!cert || cert->get_type(cert) != CERT_X509)
	{
		return TRUE;
	}
	x509 = (x509_t*)cert;
	if (x509->get_flags(x509) & X509_IKE_COMPLIANT)
	{
		return TRUE;
	}
	DBG1(DBG_IKE, "rejecting certificate without digitalSignature or "
		 "nonRepudiation keyUsage flags");
	return FALSE;
}
```

L605-L609 取 `AUTH_RULE_SUBJECT_CERT`，证书不存在或类型不是 `CERT_X509` 时直接返回 TRUE（不做检查）；L610-L614 若 X.509 标志中含 `X509_IKE_COMPLIANT` 则通过；L615-L617 否则输出 `rejecting certificate without digitalSignature or nonRepudiation keyUsage flags` 并返回 FALSE。

这意味着公钥认证会拒绝缺少 digitalSignature 或 nonRepudiation 密钥用法标志的证书，属于证书合规性的显式检查点。检测方在分析“证书有效但认证失败”的案例时，应把 keyUsage 标志列入检查清单；非 X.509 类型的证书不经过这一检查，属于实现可见的分支差异。

### 14. psk_authenticator.c：共享密钥遍历、常量时间比较与失败文本

原文件 `src/libcharon/sa/ikev2/authenticators/psk_authenticator.c` L126-190：
```c
METHOD(authenticator_t, process, status_t,
	private_psk_authenticator_t *this, message_t *message)
{
	chunk_t auth_data, recv_auth_data;
	identification_t *my_id, *other_id;
	auth_payload_t *auth_payload;
	notify_payload_t *notify;
	auth_cfg_t *auth;
	shared_key_t *key;
	enumerator_t *enumerator;
	bool authenticated = FALSE;
	int keys_found = 0;
	keymat_v2_t *keymat;

	auth_payload = (auth_payload_t*)message->get_payload(message, PLV2_AUTH);
	if (!auth_payload)
	{
		return FAILED;
	}
	recv_auth_data = auth_payload->get_data(auth_payload);

	if (this->ike_sa->supports_extension(this->ike_sa, EXT_PPK) &&
		!this->ppk.ptr)
	{	/* look for a NO_PPK_AUTH notify if we have no PPK */
		notify = message->get_notify(message, NO_PPK_AUTH);
		if (notify)
		{
			DBG1(DBG_IKE, "no PPK available, using NO_PPK_AUTH notify");
			recv_auth_data = notify->get_notification_data(notify);
		}
	}

	keymat = (keymat_v2_t*)this->ike_sa->get_keymat(this->ike_sa);
	my_id = this->ike_sa->get_my_id(this->ike_sa);
	other_id = this->ike_sa->get_other_id(this->ike_sa);
	enumerator = lib->credmgr->create_shared_enumerator(lib->credmgr,
												SHARED_IKE, my_id, other_id);
	while (!authenticated && enumerator->enumerate(enumerator, &key, NULL, NULL))
	{
		keys_found++;

		if (!keymat->get_psk_sig(keymat, TRUE, this->ike_sa_init, this->nonce,
								 this->int_auth, key->get_key(key), this->ppk,
								 other_id, this->reserved, &auth_data))
		{
			continue;
		}
		if (auth_data.len && chunk_equals_const(auth_data, recv_auth_data))
		{
			DBG1(DBG_IKE, "authentication of '%Y' with %N successful",
				 other_id, auth_method_names, AUTH_PSK);
			authenticated = TRUE;
		}
		chunk_free(&auth_data);
	}
	enumerator->destroy(enumerator);

	if (!authenticated)
	{
		if (keys_found == 0)
		{
			DBG1(DBG_IKE, "no shared key found for '%Y' - '%Y'", my_id, other_id);
			return NOT_FOUND;
		}
		DBG1(DBG_IKE, "tried %d shared key%s for '%Y' - '%Y', but MAC mismatched",
```

L140-L144 要求消息中存在 `PLV2_AUTH` 负载，否则直接返回失败；L147-L156 在支持 PPK 扩展但本端没有 PPK 时查找 `NO_PPK_AUTH` 通知，找到则输出 `no PPK available, using NO_PPK_AUTH notify` 并改用通知数据作为待验证的 AUTH。L158-L181 按本端与对端身份枚举 `SHARED_IKE` 类型的共享密钥，对每个密钥调用 `keymat->get_psk_sig` 计算期望 AUTH，再用 `chunk_equals_const` 做常量时间比较，命中即输出 `authentication of '%Y' with %N successful` 并停止；L183-L190 在未认证时区分两种失败：没有任何密钥时输出 `no shared key found for '%Y' - '%Y'` 并返回 `NOT_FOUND`，否则输出 `tried %d shared key%s for '%Y' - '%Y', but MAC mismatched`。

三个细节值得记录：验证会遍历所有匹配密钥直到命中，因此“尝试了 N 个密钥但 MAC 不匹配”这条日志直接反映匹配密钥的数量；比较使用常量时间函数以避免时序侧信道；`NOT_FOUND` 与“MAC 不匹配”是可区分的返回状态，前者通常意味着身份未配置密钥，后者意味着密钥存在但不一致。

## 三、CHILD_SA 创建与重协商

### 15. child_create.c：附加密钥交换上限与 IP-TFS 标志

原文件 `src/libcharon/sa/ikev2/tasks/child_create.c` L38-74：
```c
/** Maximum number of key exchanges (including the initial one, if any) */
#define MAX_KEY_EXCHANGES (MAX_ADDITIONAL_KEY_EXCHANGES + 1)

typedef struct private_child_create_t private_child_create_t;

/** Assumed minimum CPU ID, used when searching for a CPU without SA */
#define CPU_ID_MIN 0

/**
 * Flags for IP-TFS
 */
typedef enum {
	/** Indicates that fragmentation across packets is not supported */
	IPTFS_DONT_FRAGMENT = (1 << 0),
	/** Requests periodic congestion control information from the peer */
	IPTFS_CONGESTION_CONTROL = (1 << 1),
} iptfs_flags_t;

/**
 * Private members of a child_create_t task.
 */
struct private_child_create_t {

	/**
	 * Public methods and task_t interface.
	 */
	child_create_t public;

	/**
	 * Assigned IKE_SA.
	 */
	ike_sa_t *ike_sa;

	/**
	 * Are we the initiator?
	 */
	bool initiator;
```

L38-L39 定义 `MAX_KEY_EXCHANGES` 为 `MAX_ADDITIONAL_KEY_EXCHANGES + 1`，即包含初始交换在内的密钥交换次数上限；L43-L44 的 `CPU_ID_MIN 0` 是在查找没有 SA 的 CPU 时假定的最小 CPU 编号；L49-L54 定义 IP-TFS 的两个标志位：`IPTFS_DONT_FRAGMENT`（不支持跨报文分片）与 `IPTFS_CONGESTION_CONTROL`（请求对端周期性提供拥塞控制信息）；L59-L74 的私有结构包含 `ike_sa` 与 `initiator`。

这些常量与标志说明 CHILD_SA 层同样支持多轮密钥交换与 IP-TFS 封装，并存在与 CPU 亲和相关的实现细节。IP-TFS 的两个标志位是网络侧可识别的能力声明，检测方若在报文中看到相关通知，应意识到该连接使用了非标准的隧道封装模式。

### 16. child_create.c：流量选择器收窄、模式检查与两条失败返回

原文件 `src/libcharon/sa/ikev2/tasks/child_create.c` L616-680：
```c
static status_t narrow_and_check_ts(private_child_create_t *this, bool ike_auth)
{
	linked_list_t *my_ts, *other_ts;
	host_t *me, *other;

	me = this->ike_sa->get_my_host(this->ike_sa);
	other = this->ike_sa->get_other_host(this->ike_sa);

	this->child_sa->set_proposal(this->child_sa, this->proposal);

	if (this->initiator)
	{
		my_ts = narrow_ts(this, TRUE, this->tsi);
		other_ts = narrow_ts(this, FALSE, this->tsr);
	}
	else
	{
		my_ts = narrow_ts(this, TRUE, this->tsr);
		other_ts = narrow_ts(this, FALSE, this->tsi);
	}

	if (this->initiator)
	{
		if (ike_auth)
		{
			charon->bus->narrow(charon->bus, this->child_sa,
								NARROW_INITIATOR_POST_NOAUTH, my_ts, other_ts);
		}
		else
		{
			charon->bus->narrow(charon->bus, this->child_sa,
								NARROW_INITIATOR_POST_AUTH, my_ts, other_ts);
		}
	}
	else
	{
		charon->bus->narrow(charon->bus, this->child_sa,
							NARROW_RESPONDER, my_ts, other_ts);
	}

	if (my_ts->get_count(my_ts) == 0 || other_ts->get_count(other_ts) == 0)
	{
		charon->bus->alert(charon->bus, ALERT_TS_MISMATCH, this->tsi, this->tsr);
		my_ts->destroy_offset(my_ts, offsetof(traffic_selector_t, destroy));
		other_ts->destroy_offset(other_ts, offsetof(traffic_selector_t, destroy));
		DBG1(DBG_IKE, "no acceptable traffic selectors found");
		return NOT_FOUND;
	}

	this->tsr->destroy_offset(this->tsr, offsetof(traffic_selector_t, destroy));
	this->tsi->destroy_offset(this->tsi, offsetof(traffic_selector_t, destroy));

	if (this->initiator)
	{
		this->tsi = my_ts;
		this->tsr = other_ts;

		if (!check_mode(this, me, other))
		{
			DBG1(DBG_IKE, "%N mode requested by responder is unacceptable",
				 ipsec_mode_names, this->mode);
			return FAILED;
		}
	}
	else
```

L624-L635 先把提案写入 CHILD_SA，再按角色选择收窄方向（发起方用 `tsi`/`tsr`，响应方交换使用）；L637-L654 按角色与是否处于 IKE_AUTH 内部调用总线收窄钩子，类型分别为 `NARROW_INITIATOR_POST_NOAUTH`、`NARROW_INITIATOR_POST_AUTH` 与 `NARROW_RESPONDER`；L656-L663 若任一侧收窄后为空，则发出 `ALERT_TS_MISMATCH`、销毁两个列表、输出 `no acceptable traffic selectors found` 并返回 `NOT_FOUND`。L665-L679 销毁原始选择器并替换为收窄结果，发起方随后调用 `check_mode`，失败则输出 `%N mode requested by responder is unacceptable` 并返回 `FAILED`。

TS 收窄与模式检查是 CHILD_SA 建立的必经关卡，两种失败的返回码不同（`NOT_FOUND` 与 `FAILED`），对应的日志文本也不同。检测方在分析“子网不匹配”时，应优先检索这两条日志与 `ALERT_TS_MISMATCH` 告警，而不是只看最终是否建立 SA。

### 17. child_create.c：响应方 POST 钩子、IP-TFS 标志与地址更新顺序

原文件 `src/libcharon/sa/ikev2/tasks/child_create.c` L698-750：
```c
static status_t install_child_sa(private_child_create_t *this)
{
	status_t status, status_i, status_o;
	chunk_t nonce_i, nonce_r;
	chunk_t encr_i = chunk_empty, encr_r = chunk_empty;
	chunk_t integ_i = chunk_empty, integ_r = chunk_empty;
	linked_list_t *my_ts, *other_ts;

	if (this->initiator)
	{
		nonce_i = this->my_nonce;
		nonce_r = this->other_nonce;

		my_ts = this->tsi;
		other_ts = this->tsr;
	}
	else
	{
		nonce_i = this->other_nonce;
		nonce_r = this->my_nonce;

		/* use a copy of the traffic selectors, as the POST hook should not
		 * change payloads */
		my_ts = this->tsr->clone_offset(this->tsr,
										offsetof(traffic_selector_t, clone));
		other_ts = this->tsi->clone_offset(this->tsi,
										offsetof(traffic_selector_t, clone));
		charon->bus->narrow(charon->bus, this->child_sa,
							NARROW_RESPONDER_POST, my_ts, other_ts);

		if (my_ts->get_count(my_ts) == 0 ||	other_ts->get_count(other_ts) == 0)
		{
			my_ts->destroy_offset(my_ts,
								  offsetof(traffic_selector_t, destroy));
			other_ts->destroy_offset(other_ts,
								  offsetof(traffic_selector_t, destroy));
			return NOT_FOUND;
		}
	}

	this->child_sa->set_ipcomp(this->child_sa, this->ipcomp);
	this->child_sa->set_mode(this->child_sa, this->mode);
	if (this->mode == MODE_IPTFS && this->iptfs_flags & IPTFS_DONT_FRAGMENT)
	{
		this->child_sa->set_iptfs_dont_fragment(this->child_sa);
	}
	this->child_sa->set_protocol(this->child_sa,
								 this->proposal->get_protocol(this->proposal));

	/* addresses might have changed since we originally sent the request, update
	 * them before we configure any policies and install the SAs */
	this->child_sa->update(this->child_sa,
						   this->ike_sa->get_my_host(this->ike_sa),
```

L706-L736 按角色分配发起方与响应方 nonce 以及本端与对端选择器；响应方使用选择器的克隆（注释说明 POST 钩子不应修改负载）并调用 `charon->bus->narrow` 的 `NARROW_RESPONDER_POST` 类型，收窄后任一侧为空则销毁克隆并返回 `NOT_FOUND`。L738-L745 写入 IPcomp、模式与协议，若模式为 `MODE_IPTFS` 且带 `IPTFS_DONT_FRAGMENT` 标志则设置不分片；L747-L750 的注释说明地址可能在最初发送请求后已经变化，因此在配置任何策略与安装 SA 之前必须先调用 `child_sa->update` 更新地址。

两处顺序约束值得强调：响应方给 POST 钩子的是克隆而不是原对象，避免钩子篡改已协商的负载；而“先更新地址、再装策略与 SA”的顺序保证策略与实际端点一致。违反这一顺序会导致策略指向过期地址，属于数据面静默失效的典型成因。

### 18. child_create.c：SAD 与 SPD 安装失败的分离告警与半安装状态

原文件 `src/libcharon/sa/ikev2/tasks/child_create.c` L818-870：
```c
	if (status_i != SUCCESS || status_o != SUCCESS)
	{
		DBG1(DBG_IKE, "unable to install %s%s%sIPsec SA (SAD) in kernel",
			(status_i != SUCCESS) ? "inbound " : "",
			(status_i != SUCCESS && status_o != SUCCESS) ? "and ": "",
			(status_o != SUCCESS) ? "outbound " : "");
		charon->bus->alert(charon->bus, ALERT_INSTALL_CHILD_SA_FAILED,
						   this->child_sa);
		status = FAILED;
	}
	else
	{
		status = this->child_sa->install_policies(this->child_sa);

		if (status != SUCCESS)
		{
			DBG1(DBG_IKE, "unable to install IPsec policies (SPD) in kernel");
			charon->bus->alert(charon->bus, ALERT_INSTALL_CHILD_POLICY_FAILED,
							   this->child_sa);
			status = NOT_FOUND;
		}
		else
		{
			charon->bus->child_derived_keys(charon->bus, this->child_sa,
											this->initiator, encr_i, encr_r,
											integ_i, integ_r);
			charon->bus->child_keys(charon->bus, this->child_sa,
								this->initiator, this->kes, nonce_i, nonce_r);
		}
	}
	chunk_clear(&integ_i);
	chunk_clear(&integ_r);
	chunk_clear(&encr_i);
	chunk_clear(&encr_r);

	if (status != SUCCESS)
	{
		return status;
	}

#if DEBUG_LEVEL >= 0
	child_sa_outbound_state_t out_state;

	out_state = this->child_sa->get_outbound_state(this->child_sa);
	my_ts = linked_list_create_from_enumerator(
				this->child_sa->create_ts_enumerator(this->child_sa, TRUE));
	other_ts = linked_list_create_from_enumerator(
				this->child_sa->create_ts_enumerator(this->child_sa, FALSE));

	DBG0(DBG_IKE, "%sCHILD_SA %s{%u} established "
		 "with SPIs %.8x_i %.8x_o and TS %#R === %#R",
		 (out_state == CHILD_OUTBOUND_INSTALLED) ? "" : "inbound ",
		 this->child_sa->get_name(this->child_sa),
```

L818-L827 若入向或出向 SA 安装失败，则输出 `unable to install %s%s%sIPsec SA (SAD) in kernel`（按失败侧拼接 inbound、and、outbound）、发出 `ALERT_INSTALL_CHILD_SA_FAILED` 并把状态置为 `FAILED`；L828-L838 在 SA 安装成功后才安装策略，失败则输出 `unable to install IPsec policies (SPD) in kernel`、发出 `ALERT_INSTALL_CHILD_POLICY_FAILED` 并返回 `NOT_FOUND`。L839-L846 在两步都成功时通过总线通知派生的加密与完整性密钥以及 nonce 与密钥交换材料；L848-L856 清理密钥块并返回状态。L858-L870 在调试级别可用时输出 `CHILD_SA %s{%u} established with SPIs %.8x_i %.8x_o and TS %#R === %#R`，若出向状态不是已安装则前缀 `inbound `。

这段实现把“SA 未装进内核”与“策略未装进内核”分成两个独立告警，对应不同的数据面后果：前者可能是内核参数或算法不支持，后者可能是选择器或路由问题。日志中的 `inbound ` 前缀表示只有入向生效，属于典型的半安装状态，检测方应把它单独归类，因为它既不阻断连接也不提供完整保护。

### 19. child_rekey.c：重协商碰撞的 nonce 字典序裁决

原文件 `src/libcharon/sa/ikev2/tasks/child_rekey.c` L560-600：
```c
static bool lost_collision(private_child_rekey_t *this)
{
	private_child_rekey_t *other = (private_child_rekey_t*)this->collision;
	chunk_t this_nonce, other_nonce;

	if (!other)
	{
		return FALSE;
	}

	this_nonce = this->child_create->get_lower_nonce(this->child_create);
	other_nonce = other->child_create->get_lower_nonce(other->child_create);

	return chunk_compare_prefix(this_nonce, other_nonce) < 0;
}

/**
 * Handle a rekey collision.  Returns TRUE if we won the collision or there
 * wasn't one.  Also returns the SA that should be deleted and the winning SA
 * of the collision, if any.
 */
static bool handle_collision(private_child_rekey_t *this,
							 child_sa_t **to_delete, child_sa_t **winning_sa,
							 bool multi_ke)
{
	private_child_rekey_t *other = (private_child_rekey_t*)this->collision;
	child_sa_t *other_sa;

	if (lost_collision(this))
	{
		*to_delete = this->child_create->get_child(this->child_create);
		if (multi_ke)
		{
			DBG1(DBG_IKE, "CHILD_SA rekey collision lost, abort incomplete "
				 "multi-KE rekeying");
		}
		else
		{
			DBG1(DBG_IKE, "CHILD_SA rekey collision lost, deleting "
				 "redundant child %s{%u}", (*to_delete)->get_name(*to_delete),
				 (*to_delete)->get_unique_id(*to_delete));
```

L560-L574 的 `lost_collision` 在没有碰撞对象时返回 FALSE，否则取双方 `child_create` 的较低 nonce，用 `chunk_compare_prefix(this_nonce, other_nonce) < 0` 判定本端是否输掉碰撞；L576-L600 的 `handle_collision` 在本端输掉时把本端新建的 child 标记为待删除，并按是否为多密钥交换输出不同日志：多 KE 场景为 `CHILD_SA rekey collision lost, abort incomplete multi-KE rekeying`，否则为 `CHILD_SA rekey collision lost, deleting redundant child %s{%u}`。

碰撞裁决完全基于 nonce 的前缀比较，是确定性的本地判定，不需要额外往返；这解释了为什么双方同时发起重协商时不会出现死锁。检测方在看到同一对端短时间内出现两条 CHILD_SA 协商时，可以预期其中一条会被删除，而删除的判定依据是 nonce 而不是时间或角色。

### 20. ike_rekey.c：四种暂时拒绝对端重协商的条件

原文件 `src/libcharon/sa/ikev2/tasks/ike_rekey.c` L364-406：
```c
METHOD(task_t, process_r, status_t,
	private_ike_rekey_t *this, message_t *message)
{
	bool follow_up_sent;

	if (this->ike_sa->get_state(this->ike_sa) == IKE_DELETING)
	{
		DBG1(DBG_IKE, "peer initiated rekeying, but we are deleting");
		this->flags |= IKE_REKEY_FAILED_TEMPORARILY;
		return NEED_MORE;
	}
	if (this->ike_sa->has_condition(this->ike_sa, COND_REAUTHENTICATING))
	{
		DBG1(DBG_IKE, "peer initiated rekeying, but we are reauthenticating");
		this->flags |= IKE_REKEY_FAILED_TEMPORARILY;
		return NEED_MORE;
	}
	if (have_half_open_children(this))
	{
		DBG1(DBG_IKE, "peer initiated rekeying, but a child is half-open");
		this->flags |= IKE_REKEY_FAILED_TEMPORARILY;
		return NEED_MORE;
	}
	if (actively_rekeying(this, &follow_up_sent) && follow_up_sent)
	{
		DBG1(DBG_IKE, "peer initiated rekeying, but we did too and already "
			 "sent IKE_FOLLOWUP_KE");
		this->flags |= IKE_REKEY_FAILED_TEMPORARILY;
		return NEED_MORE;
	}

	this->new_sa = charon->ike_sa_manager->create_new(charon->ike_sa_manager,
							this->ike_sa->get_version(this->ike_sa), FALSE);
	if (!this->new_sa)
	{	/* shouldn't happen */
		return FAILED;
	}
	this->new_sa->inherit_pre(this->new_sa, this->ike_sa);
	this->ike_init = ike_init_create(this->new_sa, FALSE, this->ike_sa);
	this->ike_init->task.process(&this->ike_init->task, message);
	charon->bus->set_sa(charon->bus, this->ike_sa);
	return NEED_MORE;
}
```

L369-L393 依次检查四个条件：当前状态为 `IKE_DELETING`、带有 `COND_REAUTHENTICATING` 条件、存在半开 child（`have_half_open_children`）、本端也在主动重协商且已发出 `IKE_FOLLOWUP_KE`；命中任一条件就输出对应日志（`peer initiated rekeying, but we are deleting`、`but we are reauthenticating`、`but a child is half-open`、`but we did too and already sent IKE_FOLLOWUP_KE`），置 `IKE_REKEY_FAILED_TEMPORARILY` 标志并返回 `NEED_MORE`。L395-L405 在条件都满足时创建新的 IKE_SA、继承前置状态、创建并驱动 IKE_INIT 任务、通过总线通知 SA 变更，并返回 `NEED_MORE`。

这四种情况都属于“暂时拒绝”而不是失败：SA 不会被销毁，对端稍后可重试。检测方若观察到对端反复发起 IKE 重协商而本端始终不建立新 SA，应对照这四条日志判断是删除中、重认证中、子 SA 半开还是双方同时重协商，而不是判定为协议错误。

### 21. ike_mobike.c：COOKIE2 长度、附加地址上限与任务状态

原文件 `src/libcharon/sa/ikev2/tasks/ike_mobike.c` L26-78：
```c
#define COOKIE2_SIZE 16
#define MAX_ADDITIONAL_ADDRS 8

typedef struct private_ike_mobike_t private_ike_mobike_t;

/**
 * Private members of a ike_mobike_t task.
 */
struct private_ike_mobike_t {

	/**
	 * Public methods and task_t interface.
	 */
	ike_mobike_t public;

	/**
	 * Assigned IKE_SA.
	 */
	ike_sa_t *ike_sa;

	/**
	 * Are we the initiator?
	 */
	bool initiator;

	/**
	 * cookie2 value to verify new addresses
	 */
	chunk_t cookie2;

	/**
	 * NAT discovery reusing the TASK_IKE_NATD task
	 */
	ike_natd_t *natd;

	/**
	 * use task to update addresses
	 */
	bool update;

	/**
	 * do routability check
	 */
	bool check;

	/**
	 * include address list update
	 */
	bool address;

	/**
	 * additional addresses got updated
	 */
```

L26-L27 定义 `COOKIE2_SIZE 16` 与 `MAX_ADDITIONAL_ADDRS 8`；L34-L78 的私有结构包含发起方标志、用于验证新地址的 `cookie2`、复用 `TASK_IKE_NATD` 任务做 NAT 发现的 `natd`，以及 `update`（是否更新地址）、`check`（是否做可达性检查）、`address`（是否包含地址列表更新）等布尔状态。

MOBIKE 的三项能力在这里可见：地址更新、可达性检查与附加地址列表，且附加地址数量上限为 8。`cookie2` 用于验证新地址的归属，是 MOBIKE 防止地址劫持的关键输入；检测方在分析 MOBIKE 流量时，应关注地址更新前后的可达性检查是否完成，而不是仅看地址是否变化。

## 四、密钥材料与 SK 派生

### 22. keymat_v2.c：PSK 的 AUTH 计算结构与密钥清理

原文件 `src/libcharon/sa/ikev2/keymat_v2.c` L736-787：
```c
#define IKEV2_KEY_PAD "Key Pad for IKEv2"
#define IKEV2_KEY_PAD_LENGTH 17

METHOD(keymat_v2_t, get_psk_sig, bool,
	private_keymat_v2_t *this, bool verify, chunk_t ike_sa_init,
	chunk_t nonce, chunk_t int_auth, chunk_t secret, chunk_t ppk,
	identification_t *id, char reserved[3], chunk_t *sig)
{
	chunk_t skp_ppk = chunk_empty, key = chunk_empty, octets = chunk_empty;
	chunk_t key_pad;
	bool success = FALSE;

	if (!secret.len)
	{	/* EAP uses SK_p if no MSK has been established */
		secret = verify ? this->skp_verify : this->skp_build;
		if (ppk.ptr)
		{
			if (!derive_ppk_key(this, "SK_p", ppk, secret, &skp_ppk))
			{
				return FALSE;
			}
			secret = skp_ppk;
		}
	}
	if (!get_auth_octets(this, verify, ike_sa_init, nonce, int_auth, ppk, id,
						 reserved, &octets, NULL))
	{
		goto failure;
	}
	/* AUTH = prf(prf(Shared Secret,"Key Pad for IKEv2"), <msg octets>) */
	key_pad = chunk_create(IKEV2_KEY_PAD, IKEV2_KEY_PAD_LENGTH);
	if (!this->prf->set_key(this->prf, secret) ||
		!this->prf->allocate_bytes(this->prf, key_pad, &key))
	{
		goto failure;
	}
	if (!this->prf->set_key(this->prf, key) ||
		!this->prf->allocate_bytes(this->prf, octets, sig))
	{
		goto failure;
	}
	DBG4(DBG_IKE, "secret %B", &secret);
	DBG4(DBG_IKE, "prf(secret, keypad) %B", &key);
	DBG3(DBG_IKE, "AUTH = prf(prf(secret, keypad), octets) %B", sig);
	success = TRUE;

failure:
	chunk_clear(&skp_ppk);
	chunk_clear(&key);
	chunk_free(&octets);
	return success;
}
```

L736-L737 定义填充串 `IKEV2_KEY_PAD` 为 `Key Pad for IKEv2`、长度 17；L748-L759 在共享密钥为空时（注释说明 EAP 在未建立 MSK 时使用 SK_p）改用 `skp_verify` 或 `skp_build`，若存在 PPK 则调用 `derive_ppk_key(this, "SK_p", ppk, secret, &skp_ppk)` 派生；L760-L764 生成待认证字节；L765 的注释给出公式 `AUTH = prf(prf(Shared Secret,"Key Pad for IKEv2"), <msg octets>)`；L766-L776 两次使用 PRF：先以共享密钥为密钥对填充串求中间密钥，再以中间密钥为密钥对认证字节求最终 AUTH。L777-L779 在 DBG4 级别输出共享密钥与中间密钥、DBG3 级别输出最终 AUTH；L782-L786 在失败路径清理中间密钥与认证字节。

这段实现给出了 PSK 认证的完整计算结构，并显示密钥清理使用 `chunk_clear`（清零后释放）。需要特别注意的是 DBG4 级别的日志会直接打印共享密钥，属于敏感输出：任何把调试级别开到 4 的部署都会把密钥写入日志，审计日志配置时应把这一项列为高风险。
