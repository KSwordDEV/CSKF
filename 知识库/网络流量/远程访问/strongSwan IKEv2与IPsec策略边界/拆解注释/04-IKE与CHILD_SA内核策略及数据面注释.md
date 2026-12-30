# 拆解注释 04：IKE_SA、CHILD_SA、内核接口与 IPsec 数据面

本篇围绕 strongSwan 标签 `6.2.0`（解引用提交 `c9ee45a62acdf39abc0a4a8935d18e67901b8a00`，提交日期 2026-12-07）归档的 `src/libcharon/sa/` 中 IKE_SA 与 CHILD_SA 生命周期、SA 管理器与 trap 管理、`src/libcharon/kernel/` 内核接口，以及 `src/libipsec/` 用户态数据面与 `src/_updown/_updown.in` 脚本，节选 24 处上游原文并逐段说明。

所有路径相对归档目录 `上游原文/strongswan-6.2.0/`，代码块按 1-based 闭区间逐行抽取，未改动任何字符。全部内容为静态阅读，未安装、未编译、未启动或执行 strongSwan、charon、libipsec 或任何依赖，未建立任何 IKE_SA 或 CHILD_SA，未安装任何内核策略，未执行 updown 脚本或 iptables 命令，结论未执行、未实测。逐文件字节与行号可对照 [上游原文/README.md](../上游原文/README.md)，机制主线见 [机制与源码拆解.md](../机制与源码拆解.md)。

## 一、IKE_SA 与 CHILD_SA 生命周期

### 1. ike_sa.h：IKE_SA 的八个状态

原文件 `src/libcharon/sa/ike_sa.h` L355-396：
```c
enum ike_sa_state_t {

	/**
	 * IKE_SA just got created, but is not initiating nor responding yet.
	 */
	IKE_CREATED,

	/**
	 * IKE_SA gets initiated actively or passively
	 */
	IKE_CONNECTING,

	/**
	 * IKE_SA is fully established
	 */
	IKE_ESTABLISHED,

	/**
	 * IKE_SA is managed externally and does not process messages
	 */
	IKE_PASSIVE,

	/**
	 * IKE_SA rekeying in progress
	 */
	IKE_REKEYING,

	/**
	 * IKE_SA has been rekeyed (or is redundant)
	 */
	IKE_REKEYED,

	/**
	 * IKE_SA is in progress of deletion
	 */
	IKE_DELETING,

	/**
	 * IKE_SA object gets destroyed
	 */
	IKE_DESTROYING,
};
```

L355-L396 定义 `ike_sa_state_t`：`IKE_CREATED`（刚创建、尚未发起或响应）、`IKE_CONNECTING`（正在主动或被动建立）、`IKE_ESTABLISHED`（完全建立）、`IKE_PASSIVE`（由外部管理、不处理消息）、`IKE_REKEYING`（重协商中）、`IKE_REKEYED`（已完成重协商或已冗余）、`IKE_DELETING`（删除中）、`IKE_DESTROYING`（对象销毁中）。

这八个状态是全专题状态机讨论的坐标系：任务管理器按状态拒绝非法交换类型，重协商与删除作业按状态决定是否延后，`IKE_PASSIVE` 则意味着该 SA 不参与消息处理与重传。检测方在解释日志中的状态名时，应先回到这张表确认它属于哪个阶段。

### 2. ike_sa.c：对端证书复核的状态与配置前提

原文件 `src/libcharon/sa/ike_sa.c` L540-600：
```c
METHOD(ike_sa_t, verify_peer_certificate, bool,
	private_ike_sa_t *this)
{
	enumerator_t *e1, *e2, *certs;
	auth_cfg_t *cfg, *cfg_done;
	certificate_t *peer, *cert;
	public_key_t *key;
	auth_cfg_t *auth;
	auth_cfg_wrapper_t *wrapper;
	time_t not_before, not_after;
	bool valid = TRUE, found;

	if (this->state != IKE_ESTABLISHED)
	{
		DBG1(DBG_IKE, "unable to verify peer certificate in state %N",
			 ike_sa_state_names, this->state);
		return FALSE;
	}

	if (!this->flush_auth_cfg &&
		lib->settings->get_bool(lib->settings,
								"%s.flush_auth_cfg", FALSE, lib->ns))
	{	/* we can do this check only once if auth configs are flushed */
		DBG1(DBG_IKE, "unable to verify peer certificate as authentication "
			 "information has been flushed");
		return FALSE;
	}
	this->public.set_condition(&this->public, COND_ONLINE_VALIDATION_SUSPENDED,
							   FALSE);

	e1 = this->peer_cfg->create_auth_cfg_enumerator(this->peer_cfg, FALSE);
	e2 = array_create_enumerator(this->other_auths);
	while (e1->enumerate(e1, &cfg))
	{
		if (!e2->enumerate(e2, &cfg_done))
		{	/* this should not happen as the authentication should never have
			 * succeeded */
			valid = FALSE;
			break;
		}
		if ((uintptr_t)cfg_done->get(cfg_done,
									 AUTH_RULE_AUTH_CLASS) != AUTH_CLASS_PUBKEY)
		{
			continue;
		}
		peer = cfg_done->get(cfg_done, AUTH_RULE_SUBJECT_CERT);
		if (!peer)
		{
			DBG1(DBG_IKE, "no subject certificate found, skipping certificate "
				 "verification");
			continue;
		}
		if (!peer->get_validity(peer, NULL, &not_before, &not_after))
		{
			DBG1(DBG_IKE, "peer certificate invalid (valid from %T to %T)",
				 &not_before, FALSE, &not_after, FALSE);
			valid = FALSE;
			break;
		}
		key = peer->get_public_key(peer);
		if (!key)
```

L552-L557 只允许在 `IKE_ESTABLISHED` 状态下复核对端证书，其它状态输出 `unable to verify peer certificate in state %N` 并返回 FALSE；L559-L566 若认证信息尚未被清空但设置项 `%s.flush_auth_cfg` 为真，则输出 `unable to verify peer certificate as authentication information has been flushed` 并返回 FALSE；L567-L568 清除“在线验证被挂起”条件。L570-L585 遍历配置侧与已完成认证两套认证配置，若已完成认证数量不足则判定失败，并只对公钥认证类别继续检查；L586-L598 在没有主体证书时输出 `no subject certificate found, skipping certificate verification` 并跳过，在证书有效期不合法时输出 `peer certificate invalid (valid from %T to %T)` 并判定失败。

这条路径有三个硬前提：状态必须是已建立、认证信息必须仍然保留、且只覆盖公钥认证。`flush_auth_cfg` 打开后复核能力即失效，这是内存与可验证性之间的取舍；检测方若依赖运行期证书复核做二次校验，必须确认该设置未开启。

### 3. ike_sa.c：进入已建立状态时的重协商、重认证与删除调度

原文件 `src/libcharon/sa/ike_sa.c` L905-975：
```c
METHOD(ike_sa_t, set_state, void,
	private_ike_sa_t *this, ike_sa_state_t state)
{
	bool trigger_dpd = FALSE, keepalives = FALSE;

	DBG2(DBG_IKE, "IKE_SA %s[%u] state change: %N => %N",
		 get_name(this), this->unique_id,
		 ike_sa_state_names, this->state,
		 ike_sa_state_names, state);

	switch (state)
	{
		case IKE_ESTABLISHED:
		{
			if (this->state == IKE_CONNECTING ||
				this->state == IKE_PASSIVE)
			{
				job_t *job;
				uint32_t t;

				/* calculate rekey, reauth and lifetime */
				this->stats[STAT_ESTABLISHED] = time_monotonic(NULL);

				/* schedule rekeying if we have a time which is smaller than
				 * an already scheduled rekeying */
				t = this->peer_cfg->get_rekey_time(this->peer_cfg, TRUE);
				if (t && (this->stats[STAT_REKEY] == 0 ||
					(this->stats[STAT_REKEY] > t + this->stats[STAT_ESTABLISHED])))
				{
					this->stats[STAT_REKEY] = t + this->stats[STAT_ESTABLISHED];
					job = (job_t*)rekey_ike_sa_job_create(this->ike_sa_id, FALSE);
					lib->scheduler->schedule_job(lib->scheduler, job, t);
					DBG1(DBG_IKE, "scheduling rekeying in %ds", t);
				}
				t = this->peer_cfg->get_reauth_time(this->peer_cfg, TRUE);
				if (t && (this->stats[STAT_REAUTH] == 0 ||
					(this->stats[STAT_REAUTH] > t + this->stats[STAT_ESTABLISHED])))
				{
					this->stats[STAT_REAUTH] = t + this->stats[STAT_ESTABLISHED];
					job = (job_t*)rekey_ike_sa_job_create(this->ike_sa_id, TRUE);
					lib->scheduler->schedule_job(lib->scheduler, job, t);
					DBG1(DBG_IKE, "scheduling reauthentication in %ds", t);
				}
				else if (this->stats[STAT_REAUTH])
				{
					t = this->stats[STAT_REAUTH] - this->stats[STAT_ESTABLISHED];
					DBG1(DBG_IKE, "reauthentication already scheduled in %ds", t);
				}
				t = this->peer_cfg->get_over_time(this->peer_cfg);
				if (this->stats[STAT_REKEY] || this->stats[STAT_REAUTH])
				{
					if (this->stats[STAT_REAUTH] == 0)
					{
						this->stats[STAT_DELETE] = this->stats[STAT_REKEY];
					}
					else if (this->stats[STAT_REKEY] == 0)
					{
						this->stats[STAT_DELETE] = this->stats[STAT_REAUTH];
					}
					else
					{
						this->stats[STAT_DELETE] = min(this->stats[STAT_REKEY],
													   this->stats[STAT_REAUTH]);
					}
					this->stats[STAT_DELETE] += t;
					t = this->stats[STAT_DELETE] - this->stats[STAT_ESTABLISHED];
					job = (job_t*)delete_ike_sa_job_create(this->ike_sa_id, TRUE);
					lib->scheduler->schedule_job(lib->scheduler, job, t);
					DBG1(DBG_IKE, "maximum IKE_SA lifetime %ds", t);
				}
				trigger_dpd = this->peer_cfg->get_dpd(this->peer_cfg);
```

L910-L916 输出状态迁移日志；L917-L974 在进入 `IKE_ESTABLISHED` 且此前为 `IKE_CONNECTING` 或 `IKE_PASSIVE` 时记录建立时间，并按配置调度三类作业：按 `get_rekey_time` 调度重协商（`scheduling rekeying in %ds`），按 `get_reauth_time` 调度重认证（`scheduling reauthentication in %ds`，若已有计划则输出 `reauthentication already scheduled in %ds`），再按 `get_over_time` 与重协商、重认证中较早者计算最大生存期并调度删除作业（`maximum IKE_SA lifetime %ds`）；L975 按配置决定是否触发 DPD。

生存期完全由配置驱动，日志直接给出秒数，因此“为什么这条 SA 在某个时刻被删除”可以从这三行日志回溯。需要注意删除时间取重协商与重认证中较早者再加超额时间，这意味着同时配置两者时实际生存期由较早的一项决定。

### 4. ike_sa.c：重定向的频次上限与三道闸门

原文件 `src/libcharon/sa/ike_sa.c` L2410-2469：
```c
static bool redirect_count_exceeded(private_ike_sa_t *this)
{
	time_t now, redirect;

	now = time_monotonic(NULL);
	/* remove entries outside the defined period */
	while (array_get(this->redirected_at, ARRAY_HEAD, &redirect) &&
		   now - redirect >= REDIRECT_LOOP_DETECT_PERIOD)
	{
		array_remove(this->redirected_at, ARRAY_HEAD, NULL);
	}
	if (array_count(this->redirected_at) < MAX_REDIRECTS)
	{
		if (!this->redirected_at)
		{
			this->redirected_at = array_create(sizeof(time_t), MAX_REDIRECTS);
		}
		array_insert(this->redirected_at, ARRAY_TAIL, &now);
		return FALSE;
	}
	return TRUE;
}

METHOD(ike_sa_t, handle_redirect, bool,
	private_ike_sa_t *this, identification_t *gateway)
{
	DBG1(DBG_IKE, "redirected to %Y", gateway);
	if (!has_condition(this, COND_ORIGINAL_INITIATOR))
	{
		DBG1(DBG_IKE, "ignoring REDIRECT as original responder");
		return FALSE;
	}
	if (!this->follow_redirects)
	{
		DBG1(DBG_IKE, "server sent REDIRECT even though we disabled it");
		return FALSE;
	}
	if (redirect_count_exceeded(this))
	{
		DBG1(DBG_IKE, "only %d redirects are allowed within %d seconds",
			 MAX_REDIRECTS, REDIRECT_LOOP_DETECT_PERIOD);
		return FALSE;
	}

	switch (this->state)
	{
		case IKE_CONNECTING:
			if (!has_condition(this, COND_AUTHENTICATED))
			{
				return redirect_connecting(this, gateway);
			}
			/* fall-through during IKE_AUTH if authenticated */
		case IKE_ESTABLISHED:
			return redirect_established(this, gateway);
		default:
			DBG1(DBG_IKE, "unable to handle redirect for IKE_SA in state %N",
				 ike_sa_state_names, this->state);
			return FALSE;
	}
}
```

L2410-L2431 的 `redirect_count_exceeded` 先按 `REDIRECT_LOOP_DETECT_PERIOD` 清理过期记录，未达到 `MAX_REDIRECTS` 时记录当前时间并返回 FALSE，达到上限则返回 TRUE；L2433-L2469 的 `handle_redirect` 先输出 `redirected to %Y`，随后依次检查三道闸门：不是原始发起方则输出 `ignoring REDIRECT as original responder`，未启用跟随则输出 `server sent REDIRECT even though we disabled it`，超过频次上限则输出 `only %d redirects are allowed within %d seconds`；通过后按状态分派：`IKE_CONNECTING` 且未认证走 `redirect_connecting`，已认证则落入 `redirect_established`，其它状态输出 `unable to handle redirect for IKE_SA in state %N`。

重定向是把客户端引导到另一网关的机制，也是最容易被滥用的引导面：这里用角色、配置开关与频次上限三重限制防止被恶意循环引导。检测方若观察到短时间内多次重定向，应先确认是否触及频次上限，而不是直接判定为攻击。

### 5. ike_sa.c：重传失败后的 keyingtries 重试与 IKEv1 重建

原文件 `src/libcharon/sa/ike_sa.c` L2510-2559：
```c
METHOD(ike_sa_t, retransmit, status_t,
	private_ike_sa_t *this, uint32_t message_id)
{
	if (this->state == IKE_PASSIVE)
	{
		return INVALID_STATE;
	}
	switch (this->task_manager->retransmit(this->task_manager, message_id))
	{
		case SUCCESS:
			this->stats[STAT_OUTBOUND] = time_monotonic(NULL);
			return SUCCESS;
		case INVALID_STATE:
			return INVALID_STATE;
		default:
			break;
	}
	/* send a proper signal to brief interested bus listeners */
	switch (this->state)
	{
		case IKE_CONNECTING:
		{
			/* retry IKE_SA_INIT/Main Mode if we have multiple keyingtries */
			uint32_t tries = this->peer_cfg->get_keyingtries(this->peer_cfg);
			charon->bus->alert(charon->bus, ALERT_PEER_INIT_UNREACHABLE,
							   this->keyingtry);
			this->keyingtry++;
			if (tries == 0 || tries > this->keyingtry)
			{
				DBG1(DBG_IKE, "peer not responding, trying again (%d/%d)",
					 this->keyingtry + 1, tries);
				reset(this, TRUE);
				resolve_hosts(this);
				return this->task_manager->initiate(this->task_manager);
			}
			DBG1(DBG_IKE, "establishing IKE_SA failed, peer not responding");

			if (this->version == IKEV1 && array_count(this->child_sas))
			{
				enumerator_t *enumerator;
				child_sa_t *child_sa;

				/* if reauthenticating an IKEv1 SA failed (assumed for an SA
				 * in this state with CHILD_SAs), try again from scratch */
				DBG1(DBG_IKE, "reauthentication failed, trying to "
					 "reestablish IKE_SA");
				reestablish(this);
				/* trigger down events for the CHILD_SAs, as no down event
				 * is triggered below for IKE SAs in this state */
				enumerator = array_create_enumerator(this->child_sas);
```

L2513-L2516 对 `IKE_PASSIVE` 状态直接返回 `INVALID_STATE`；L2517-L2526 委托任务管理器重传，成功时更新出向时间戳。L2528-L2546 在连接中状态失败时读取配置的 `keyingtries`、发出 `ALERT_PEER_INIT_UNREACHABLE` 并递增尝试计数：若配置为 0（不限）或仍大于当前次数，则输出 `peer not responding, trying again (%d/%d)`、重置状态、重新解析主机并再次发起；否则输出 `establishing IKE_SA failed, peer not responding`。L2547-L2559 在 IKEv1 且已有子 SA 时把失败视为重认证失败，输出 `reauthentication failed, trying to reestablish IKE_SA` 并重建 SA，同时为子 SA 触发 down 事件。

`keyingtries` 决定对端无响应时的重试次数，0 表示无限重试——这是排查“日志里反复出现 initiating IKE_SA”的首要检查项。IKEv1 重认证失败会连带重建 SA 并触发子 SA 事件，与 IKEv2 的行为不同，检测方在区分两代协议的重试行为时应注意这一点。

### 6. child_sa.c：安装内核 SA 时的 SPI、方向与端口处理

原文件 `src/libcharon/sa/child_sa.c` L965-1024：
```c
static status_t install_internal(private_child_sa_t *this, chunk_t encr,
	chunk_t integ, uint32_t spi, uint16_t cpi, bool initiator, bool inbound,
	bool tfcv3)
{
	uint16_t enc_alg = ENCR_UNDEFINED, int_alg = AUTH_UNDEFINED, size;
	uint16_t esn = NO_EXT_SEQ_NUMBERS;
	linked_list_t *my_ts, *other_ts, *src_ts, *dst_ts;
	time_t now;
	kernel_ipsec_sa_id_t id;
	kernel_ipsec_add_sa_t sa;
	lifetime_cfg_t *lifetime;
	uint32_t tfc = 0;
	host_t *src, *dst;
	status_t status;
	bool update = FALSE;

	/* BEET requires the bound address from the traffic selectors */
	my_ts = linked_list_create_from_enumerator(
									array_create_enumerator(this->my_ts));
	other_ts = linked_list_create_from_enumerator(
									array_create_enumerator(this->other_ts));

	/* now we have to decide which spi to use. Use self allocated, if "in",
	 * or the one in the proposal, if not "in" (others). Additionally,
	 * source and dest host switch depending on the role */
	if (inbound)
	{
		dst = this->my_addr;
		src = this->other_addr;
		if (this->my_spi == spi)
		{	/* alloc_spi has been called, do an SA update */
			update = TRUE;
		}
		this->my_spi = spi;
		this->my_cpi = cpi;
		dst_ts = my_ts;
		src_ts = other_ts;

		if (this->per_cpu && this->encap)
		{
			src = src->clone(src);
			/* accept inbound traffic from any port as we don't know if the
			 * peer uses random ports or not */
			src->set_port(src, 0);
		}
	}
	else
	{
		src = this->my_addr;
		dst = this->other_addr;
		this->other_spi = spi;
		this->other_cpi = cpi;
		src_ts = my_ts;
		dst_ts = other_ts;

		if (tfcv3)
		{
			tfc = this->config->get_tfc(this->config);
		}
		if (this->per_cpu && this->encap &&
```

L981-L985 从选择器构造本端与对端列表（注释说明 BEET 模式需要来自选择器的绑定地址）；L990-L1010 处理入向：目的为本端地址、源为对端地址，若本端 SPI 已等于传入值则说明此前已分配过 SPI、转为更新操作，随后记录本端 SPI 与 CPI；在按 CPU 分配且启用封装时克隆源地址并把端口置 0，注释说明这是为了接受来自任意端口的入向流量，因为无法确定对端是否使用随机端口。L1011-L1023 处理出向：源为本端地址、目的为对端地址，记录对端 SPI 与 CPI，并在启用 TFCv3 时读取配置的填充长度。

入向接受任意源端口是 NAT 穿越与随机端口场景的必要放宽，也是数据面过滤规则必须考虑的事实：只按固定端口匹配入向 ESP 会漏掉合法流量。更新与新建的区分则影响内核调用路径，检测方在核对内核 SA 数量时应注意同一 SPI 可能被更新而不是新增。

### 7. child_sa.c：策略安装的 reqid 分配、trap 优先级与逐对安装

原文件 `src/libcharon/sa/child_sa.c` L1488-1540：
```c
METHOD(child_sa_t, install_policies, status_t,
	   private_child_sa_t *this)
{
	enumerator_t *enumerator;
	traffic_selector_t *my_ts, *other_ts;
	status_t status = SUCCESS;
	bool install_outbound = FALSE;

	if (!this->reqid_allocated && !this->static_reqid)
	{
		status = alloc_reqid(this, this->my_ts, this->other_ts, &this->reqid);
		if (status != SUCCESS)
		{
			return status;
		}
		this->reqid_allocated = TRUE;
	}

	if (!(this->outbound_state & CHILD_OUTBOUND_REGISTERED))
	{
		install_outbound = TRUE;
		this->outbound_state |= CHILD_OUTBOUND_POLICIES;
	}

	if (require_policies(this))
	{
		policy_priority_t priority;
		ipsec_sa_cfg_t my_sa, other_sa;
		uint32_t manual_prio;

		prepare_sa_cfg(this, &my_sa, &other_sa);
		manual_prio = this->config->get_manual_prio(this->config);

		/* if we're not in state CHILD_INSTALLING (i.e. if there is no SAD
		 * entry) we install a trap policy */
		this->trap = this->state == CHILD_CREATED;
		priority = this->trap ? POLICY_PRIORITY_ROUTED
							  : POLICY_PRIORITY_DEFAULT;

		/* enumerate pairs of traffic selectors */
		enumerator = create_policy_enumerator(this);
		while (enumerator->enumerate(enumerator, &my_ts, &other_ts))
		{
			status |= install_policies_internal(this, this->my_addr,
									this->other_addr, my_ts, other_ts,
									&my_sa, &other_sa, POLICY_IPSEC, priority,
									manual_prio, install_outbound);
			if (status != SUCCESS)
			{
				break;
			}
		}
		enumerator->destroy(enumerator);
```

L1496-L1504 在未分配 reqid 且未静态指定时调用 `alloc_reqid`，失败直接返回；L1506-L1510 在出向尚未注册时置 `install_outbound` 并打上出向策略标记；L1512-L1525 在需要策略时准备 SA 配置、读取手动优先级，并把 `trap` 判定为状态是否仍为 `CHILD_CREATED`，trap 策略使用 `POLICY_PRIORITY_ROUTED`，正式策略使用 `POLICY_PRIORITY_DEFAULT`；L1527-L1540 枚举选择器对，逐对调用 `install_policies_internal` 安装 `POLICY_IPSEC` 类型策略，任一失败即中断。

trap 策略与正式策略使用不同优先级，这是“先放行触发、再收紧保护”的实现方式：trap 策略在 SA 建立前承担触发职责。reqid 分配失败会直接终止策略安装，属于静默失败路径之一；手动优先级为 0 表示自动，检测方在核对内核策略优先级时应区分这两类。

## 二、SA 管理器与 trap 管理

### 8. ike_sa_manager.c：半开表的地址聚合与发起/响应计数

原文件 `src/libcharon/sa/ike_sa_manager.c` L805-853：
```c
 * Put a half-open SA into the hash table.
 */
static void put_half_open(private_ike_sa_manager_t *this, host_t *ip,
						  bool initiator)
{
	table_item_t *item;
	u_int row, segment;
	rwlock_t *lock;
	half_open_t *half_open;
	chunk_t addr;

	addr = ip->get_address(ip);
	row = chunk_hash(addr) & this->table_mask;
	segment = row & this->segment_mask;
	lock = this->half_open_segments[segment].lock;
	lock->write_lock(lock);
	item = this->half_open_table[row];
	while (item)
	{
		half_open = item->value;

		if (chunk_equals(addr, half_open->other))
		{
			break;
		}
		item = item->next;
	}

	if (!item)
	{
		INIT(half_open,
			.other = chunk_clone(addr),
		);
		INIT(item,
			.value = half_open,
			.next = this->half_open_table[row],
		);
		this->half_open_table[row] = item;
	}
	half_open->count++;
	ref_get(&this->half_open_count);
	if (!initiator)
	{
		half_open->count_responder++;
		ref_get(&this->half_open_count_responder);
	}
	this->half_open_segments[segment].count++;
	lock->unlock(lock);
}
```

L816-L823 按对端地址哈希得到行与分段并加写锁；L824-L843 在该行链表中查找相同地址的条目，找不到则新建 `half_open` 记录与表项并插入表头；L844-L855 递增该地址的计数与全局半开计数引用，若当前不是发起方则额外递增响应方计数与响应方全局计数，最后递增分段计数并解锁。

半开表按对端地址聚合而不是按 SPI，说明限流针对的是“来自同一地址的未完成握手”，并且分别统计发起与响应方向。这两个计数正是 `charon.init_limit_half_open` 限流的输入，因此解释限流行为时必须区分方向。

### 9. ike_sa_manager.c：IKE_SA 数量上限与超限时的静默忽略

原文件 `src/libcharon/sa/ike_sa_manager.c` L1395-1432：
```c
			{	/* we've not seen this packet yet, create a new IKE_SA */
				if (!this->ikesa_limit ||
					this->public.get_count(&this->public) < this->ikesa_limit)
				{
					id->set_responder_spi(id, our_spi);
					ike_sa = ike_sa_create(id, FALSE, ike_version);
					if (ike_sa)
					{
						entry = entry_create();
						entry->ike_sa = ike_sa;
						entry->ike_sa_id = id;
						entry->processing = get_message_id_or_hash(message);
						entry->init_hash = hash;
						entry->half_open = TRUE;
						entry->other = message->get_source(message);
						entry->other = entry->other->clone(entry->other);
						untrack_half_open = FALSE;

						segment = put_entry(this, entry);
						entry->checked_out = thread_current();
						unlock_single_segment(this, segment);

						DBG2(DBG_MGR, "created IKE_SA %s[%u]",
							 ike_sa->get_name(ike_sa),
							 ike_sa->get_unique_id(ike_sa));
						goto out;
					}
					else
					{
						DBG1(DBG_MGR, "creating IKE_SA failed, ignoring message");
					}
				}
				else
				{
					DBG1(DBG_MGR, "ignoring %N, hitting IKE_SA limit (%u)",
						 exchange_type_names, message->get_exchange_type(message),
						 this->ikesa_limit);
				}
```

L1396-L1421 在未设置上限或当前数量小于 `ikesa_limit` 时才创建新的 IKE_SA：设置响应方 SPI、创建 SA、构造表项并记录待处理的消息号或哈希、初始哈希、半开标记与克隆的对端地址，写入表后解锁并输出 `created IKE_SA %s[%u]`；L1422-L1425 在创建失败时输出 `creating IKE_SA failed, ignoring message`；L1427-L1432 在达到上限时输出 `ignoring %N, hitting IKE_SA limit (%u)`。

`charon.ikesa_limit` 是资源硬上限，超限的报文只留一条日志而不回复，属于典型的“静默丢弃”路径。检测方若发现握手全部无响应且日志中出现 `hitting IKE_SA limit`，应把它归为资源耗尽而不是网络故障；默认配置下该上限为 0（不限制），因此是否生效完全取决于部署配置。

### 10. ike_sa_manager.c：唯一性策略、延迟删除与 INITIAL_CONTACT

原文件 `src/libcharon/sa/ike_sa_manager.c` L2208-2275：
```c
static status_t enforce_replace(private_ike_sa_manager_t *this,
								ike_sa_t *duplicate, ike_sa_t *new,
								identification_t *other, host_t *host)
{
	charon->bus->alert(charon->bus, ALERT_UNIQUE_REPLACE);

	if (host->equals(host, duplicate->get_other_host(duplicate)))
	{
		/* looks like a reauthentication attempt */
		if (!new->has_condition(new, COND_INIT_CONTACT_SEEN) &&
			new->get_version(new) == IKEV1)
		{
			/* IKEv1 implicitly takes over children, IKEv2 recreates them
			 * explicitly. */
			adopt_children_and_vips(duplicate, new);
		}
		/* For IKEv1 we have to delay the delete for the old IKE_SA. Some
		 * peers need to complete the new SA first, otherwise the quick modes
		 * might get lost. For IKEv2 we do the same, as we want overlapping
		 * CHILD_SAs to keep connectivity up. */
		lib->scheduler->schedule_job(lib->scheduler, (job_t*)
			delete_ike_sa_job_create(duplicate->get_id(duplicate), TRUE), 10);
		DBG1(DBG_IKE, "schedule delete of duplicate IKE_SA for peer '%Y' due "
			 "to uniqueness policy and suspected reauthentication", other);
		return SUCCESS;
	}
	DBG1(DBG_IKE, "deleting duplicate IKE_SA for peer '%Y' due to "
		 "uniqueness policy", other);
	return duplicate->delete(duplicate, FALSE);
}

METHOD(ike_sa_manager_t, check_uniqueness, bool,
	private_ike_sa_manager_t *this, ike_sa_t *ike_sa, bool force_replace)
{
	bool cancel = FALSE;
	peer_cfg_t *peer_cfg;
	unique_policy_t policy;
	enumerator_t *enumerator;
	ike_sa_id_t *id = NULL;
	identification_t *me, *other;
	host_t *other_host;

	peer_cfg = ike_sa->get_peer_cfg(ike_sa);
	policy = peer_cfg->get_unique_policy(peer_cfg);
	if (policy == UNIQUE_NEVER || (policy == UNIQUE_NO && !force_replace))
	{
		return FALSE;
	}
	me = ike_sa->get_my_id(ike_sa);
	other = ike_sa->get_other_eap_id(ike_sa);
	other_host = ike_sa->get_other_host(ike_sa);

	enumerator = create_id_enumerator(this, me, other,
									  other_host->get_family(other_host));
	while (enumerator->enumerate(enumerator, &id))
	{
		status_t status = SUCCESS;
		ike_sa_t *duplicate;

		duplicate = checkout(this, id);
		if (!duplicate)
		{
			continue;
		}
		if (force_replace)
		{
			DBG1(DBG_IKE, "destroying duplicate IKE_SA for peer '%Y', "
				 "received INITIAL_CONTACT", other);
```

L2212 先发出 `ALERT_UNIQUE_REPLACE`；L2214-L2232 若新 SA 的对端地址与重复 SA 相同，则视为重认证尝试：IKEv1 且未见过 `INITIAL_CONTACT` 时接管子 SA 与虚拟 IP（注释说明 IKEv1 隐式接管、IKEv2 显式重建），随后为旧 SA 调度一个 10 秒后执行的删除作业，并输出 `schedule delete of duplicate IKE_SA for peer '%Y' due to uniqueness policy and suspected reauthentication`；L2233-L2236 地址不同则立即输出 `deleting duplicate IKE_SA for peer '%Y' due to uniqueness policy` 并删除。L2239-L2255 的 `check_uniqueness` 在策略为 `UNIQUE_NEVER`、或策略为 `UNIQUE_NO` 且未强制替换时直接返回 FALSE；L2260-L2275 按身份枚举重复 SA，强制替换时输出 `destroying duplicate IKE_SA for peer '%Y', received INITIAL_CONTACT`。

10 秒延迟删除是为连通性服务的：注释明确说明 IKEv1 需要对端先完成新 SA，IKEv2 则为了让重叠的 CHILD_SA 保持连通。唯一性策略与 `INITIAL_CONTACT` 的组合决定了旧 SA 何时消失，检测方在解释“同一对端短暂存在两条 IKE_SA”时，应优先考虑这一机制。

### 11. trap_manager.c：trap 管理器的基础结构与禁用哨兵值

原文件 `src/libcharon/sa/trap_manager.c` L26-68：
```c
#define INSTALL_DISABLED ((u_int)~0)

typedef struct private_trap_manager_t private_trap_manager_t;
typedef struct trap_listener_t trap_listener_t;

/**
 * listener to track acquires
 */
struct trap_listener_t {

	/**
	 * Implements listener interface
	 */
	listener_t listener;

	/**
	 * points to trap_manager
	 */
	private_trap_manager_t *traps;
};

/**
 * Private data of an trap_manager_t object.
 */
struct private_trap_manager_t {

	/**
	 * Public trap_manager_t interface.
	 */
	trap_manager_t public;

	/**
	 * Installed traps, as entry_t
	 */
	linked_list_t *traps;

	/**
	 * read write lock for traps list
	 */
	rwlock_t *lock;

	/**
	 * listener to track acquiring IKE_SAs
```

L26 定义 `INSTALL_DISABLED` 为 `(u_int)~0`，作为“未安装”的哨兵值；L34-L45 的 `trap_listener_t` 实现监听器接口并回指 trap 管理器；L50-L68 的私有结构包含已安装 trap 的链表、保护该链表的读写锁以及跟踪正在获取的 IKE_SA 的监听器。

trap 管理器是“按需建立隧道”的核心：它在没有 SA 时先向内核安装捕获策略，收到 acquire 后再触发协商。`INSTALL_DISABLED` 这一哨兵值说明实现用整型最大值表示“未安装”，检测方在阅读相关日志或状态时应避免把它当作真实计数。

### 12. trap_manager.c：trap 安装的协议不确定性与传输模式通配

原文件 `src/libcharon/sa/trap_manager.c` L205-270：
```c
 * Install the given trap
 */
static status_t install_trap(child_sa_t *child_sa, linked_list_t *local,
							 linked_list_t *remote)
{
	linked_list_t *my_ts, *other_ts, *proposals;
	proposal_t *proposal;
	child_cfg_t *child;
	protocol_id_t proto = PROTO_ESP;

	child = child_sa->get_config(child_sa);

	my_ts = child->get_traffic_selectors(child, TRUE, local);
	other_ts = child->get_traffic_selectors(child, FALSE, remote);

	/* we don't know the finally negotiated protocol (ESP|AH), we install
	 * the SA with the protocol of the first proposal */
	proposals = child->get_proposals(child, TRUE, FALSE);
	if (proposals->get_first(proposals, (void**)&proposal) == SUCCESS)
	{
		proto = proposal->get_protocol(proposal);
	}
	proposals->destroy_offset(proposals, offsetof(proposal_t, destroy));

	child_sa->set_protocol(child_sa, proto);
	child_sa->set_mode(child_sa, child->get_mode(child));

	child_sa->set_policies(child_sa, my_ts, other_ts);
	my_ts->destroy_offset(my_ts, offsetof(traffic_selector_t, destroy));
	other_ts->destroy_offset(other_ts, offsetof(traffic_selector_t, destroy));

	return child_sa->install_policies(child_sa);
}

METHOD(trap_manager_t, install, bool,
	private_trap_manager_t *this, peer_cfg_t *peer, child_cfg_t *child)
{
	entry_t *entry, *found = NULL;
	ike_cfg_t *ike_cfg;
	child_sa_t *child_sa;
	host_t *me, *other;
	linked_list_t *local, *remote;
	enumerator_t *enumerator;
	status_t status;
	bool result = FALSE, wildcard = FALSE;

	/* try to resolve addresses */
	ike_cfg = peer->get_ike_cfg(peer);
	other = ike_cfg->resolve_other(ike_cfg, AF_UNSPEC);
	if (other && other->is_anyaddr(other) &&
		child->get_mode(child) == MODE_TRANSPORT)
	{
		/* allow wildcard for Transport Mode SAs */
		me = host_create_any(other->get_family(other));
		wildcard = TRUE;
	}
	else if (other && other->is_anyaddr(other))
	{
		other->destroy(other);
		DBG1(DBG_CFG, "installing trap failed, remote address unknown");
		return FALSE;
	}
	else
	{	/* depending on the traffic selectors we don't really need a remote
		 * host yet, but we might fail later if no IP can be resolved */
		if (!other && dynamic_remote_ts(child))
```

L217-L227 取本地与远端选择器，并在注释中说明最终协商出的协议（ESP 或 AH）此时未知，因此使用第一个提案的协议作为 trap 的协议；L229-L236 设置协议与模式、写入策略并调用 `install_policies`。L251-L270 的安装入口先解析远端地址：若为任意地址且模式为传输模式，则允许通配（本端使用任意地址并置 `wildcard`）；若为任意地址但不是传输模式，则输出 `installing trap failed, remote address unknown` 并返回 FALSE；否则在远端无法解析时检查是否使用动态远端选择器。

两个细节决定了 trap 的实际覆盖面：用第一个提案的协议意味着 trap 阶段安装的协议可能与最终协商结果不同；传输模式允许通配地址，而隧道模式不允许，这解释了为什么隧道模式的 trap 必须能解析出对端地址。审计 trap 策略时应把这两点纳入判断。

### 13. trap_manager.c：acquire 的 trap 查找、通配去重与序号分配

原文件 `src/libcharon/sa/trap_manager.c` L529-595：
```c
}

METHOD(trap_manager_t, acquire, void,
	private_trap_manager_t *this, uint32_t reqid, kernel_acquire_data_t *data)
{
	enumerator_t *enumerator;
	entry_t *entry, *found = NULL;
	acquire_t *acquire = NULL;
	peer_cfg_t *peer;
	child_cfg_t *child;
	ike_sa_t *ike_sa;
	host_t *host = NULL;
	uint32_t allocated_reqid, seq = 0;
	bool wildcard;

	this->lock->read_lock(this->lock);
	enumerator = this->traps->create_enumerator(this->traps);
	while (enumerator->enumerate(enumerator, &entry))
	{
		if (entry->child_sa &&
			entry->child_sa->get_reqid(entry->child_sa) == reqid)
		{
			found = entry;
			break;
		}
	}
	enumerator->destroy(enumerator);

	if (!found)
	{
		DBG1(DBG_CFG, "trap not found, unable to acquire reqid %d", reqid);
		this->lock->unlock(this->lock);
		return;
	}
	wildcard = found->wildcard;

	if (wildcard && (!data->dst || !data->src))
	{
		DBG1(DBG_CFG, "unable to process acquire without selectors for "
			 "trap without destination address (reqid %u)", reqid);
		this->lock->unlock(this->lock);
		return;
	}

	this->mutex->lock(this->mutex);
	if (wildcard)
	{
		/* for wildcard acquires we check that we don't have a pending acquire
		 * with the same peer */
		uint8_t mask;

		data->dst->to_subnet(data->dst, &host, &mask);
		if (this->acquires->find_first(this->acquires, acquire_by_dst,
									   (void**)&acquire, host))
		{
			host->destroy(host);
		}
	}
	else
	{
		this->acquires->find_first(this->acquires, acquire_by_reqid,
								   (void**)&acquire, reqid, data->cpu,
									data->label);
	}
	if (!acquire)
	{
		seq = data->seq = data->seq ?: ref_get_nonzero(&this->acquire_seq);
```

L544-L555 在读锁下按 reqid 查找对应 trap；L557-L562 找不到时输出 `trap not found, unable to acquire reqid %d` 并返回；L565-L571 对通配 trap 要求 acquire 数据必须带源与目的选择器，否则输出 `unable to process acquire without selectors for trap without destination address (reqid %u)`。L573-L592 加互斥锁后区分两种去重方式：通配时按目的子网查找是否已有同一对端的待处理 acquire，非通配时按 reqid、CPU 与标签查找；L593-L595 在没有可复用的 acquire 时分配序号，优先使用内核提供的序号，否则取全局非零递增序号。

acquire 是内核触发隧道建立的入口，这里的去重与序号逻辑决定了并发行为：同一对端的重复触发会被合并，而序号用于把内核事件与后续 SA 关联。检测方在分析“同一 reqid 反复触发”时，应结合 10 秒 acquire 超时与去重规则，而不是简单计数。

## 三、内核接口与策略边界

### 14. kernel_interface.h：SPI 请求范围与后端能力位域

原文件 `src/libcharon/kernel/kernel_interface.h` L59-86：
```c
/**
 * Default range for SPIs requested from kernels
 */
#define KERNEL_SPI_MIN 0xc0000000
#define KERNEL_SPI_MAX 0xcfffffff

/**
 * Bitfield of optional features a kernel backend supports.
 *
 * This feature-set is for both, kernel_ipsec_t and kernel_net_t. Each
 * backend returns a subset of these features.
 */
enum kernel_feature_t {
	/** IPsec can process ESPv3 (RFC 4303) TFC padded packets */
	KERNEL_ESP_V3_TFC = (1<<0),
	/** Networking requires an "exclude" route for IKE/ESP packets */
	KERNEL_REQUIRE_EXCLUDE_ROUTE = (1<<1),
	/** IPsec implementation requires UDP encapsulation of ESP packets */
	KERNEL_REQUIRE_UDP_ENCAPSULATION = (1<<2),
	/** IPsec backend does not require a policy reinstall on SA updates */
	KERNEL_NO_POLICY_UPDATES = (1<<3),
	/** IPsec backend supports installing SPIs on policies */
	KERNEL_POLICY_SPI = (1<<4),
	/** IPsec backend reports use time per SA via query_sa() */
	KERNEL_SA_USE_TIME = (1<<5),
	/** IPsec backend associates acquires and SAs with a sequence number */
	KERNEL_ACQUIRE_SEQ = (1<<6),
};
```

L59-L63 给出向内核请求 SPI 的默认范围 `KERNEL_SPI_MIN 0xc0000000` 到 `KERNEL_SPI_MAX 0xcfffffff`；L71-L86 定义后端能力位域 `kernel_feature_t`：支持 ESPv3 的 TFC 填充、需要为 IKE/ESP 报文配置排除路由、要求 ESP 使用 UDP 封装、SA 更新时不需要重装策略、支持在策略上安装 SPI、可通过查询报告每条 SA 的使用时间、可把 acquire 与 SA 关联到序号。

这些能力位是理解不同内核后端行为差异的钥匙：例如是否需要 UDP 封装决定了报文形态，是否需要排除路由决定了路由表配置，而 acquire 序号能力直接影响 reqid 复用策略（见 `kernel_interface.c` 的 reqid 分配）。检测方在对比不同部署的行为时，应先确认后端声明了哪些能力。

### 15. kernel_ipsec.h：内核策略的标识维度与安装参数

原文件 `src/libcharon/kernel/kernel_ipsec.h` L176-225：
```c
 * Data identifying a policy in the kernel
 */
struct kernel_ipsec_policy_id_t {
	/** Direction of traffic */
	policy_dir_t dir;
	/** Source traffic selector */
	traffic_selector_t *src_ts;
	/** Destination traffic selector */
	traffic_selector_t *dst_ts;
	/** Optional mark */
	mark_t mark;
	/** Optional interface ID */
	uint32_t if_id;
	/** Network interface restricting policy */
	char *interface;
	/** Security label restricting policy */
	sec_label_t *label;
};

/**
 * Data required to add/delete a policy to/from the kernel
 */
struct kernel_ipsec_manage_policy_t {
	/** Type of policy */
	policy_type_t type;
	/** Priority class */
	policy_priority_t prio;
	/** Manually-set priority (automatic if set to 0) */
	uint32_t manual_prio;
	/** HW offload mode */
	hw_offload_t hw_offload;
	/** Enable per-CPU acquires */
	bool pcpu_acquires;
	/** Whether to automatically forward certain ICMP error messages */
	bool forward_icmp;
	/** Source address of the SA(s) tied to this policy */
	host_t *src;
	/** Destination address of the SA(s) tied to this policy */
	host_t *dst;
	/** Details about the SA(s) tied to this policy */
	ipsec_sa_cfg_t *sa;
};

/**
 * Data required to query a policy in the kernel
 */
struct kernel_ipsec_query_policy_t {
};

/**
```

L178-L193 的 `kernel_ipsec_policy_id_t` 给出策略在内核中的标识：方向、源与目的流量选择器、可选 mark、可选接口 ID、限制策略的网络接口名、限制策略的安全标签。L198-L217 的 `kernel_ipsec_manage_policy_t` 给出安装或删除策略所需的参数：策略类型、优先级类、手动优先级（0 表示自动）、硬件卸载模式、是否启用按 CPU 的 acquire、是否自动转发某些 ICMP 错误消息、绑定 SA 的源与目的地址以及 SA 详情。L221-L223 的查询结构为空。

这张结构表就是“策略边界”的完整参数面：除选择器外，mark、接口 ID、接口名与安全标签都会参与策略匹配，而 ICMP 错误转发与按 CPU acquire 是容易被忽略的行为开关。审计内核策略时若只看选择器，会漏掉标签与接口维度的限制。

### 16. kernel_interface.c：reqid 的复用规则与耗尽返回

原文件 `src/libcharon/kernel/kernel_interface.c` L370-430：
```c
METHOD(kernel_interface_t, alloc_reqid, status_t,
	private_kernel_interface_t *this,
	linked_list_t *local_ts, linked_list_t *remote_ts,
	mark_t mark_in, mark_t mark_out, uint32_t if_id_in, uint32_t if_id_out,
	sec_label_t *label, uint32_t *reqid)
{
	reqid_entry_t *entry = NULL, *tmpl;

	INIT(tmpl,
		.local = array_from_ts_list(local_ts),
		.remote = array_from_ts_list(remote_ts),
		.mark_in = mark_in,
		.mark_out = mark_out,
		.if_id_in = if_id_in,
		.if_id_out = if_id_out,
		.label = label ? label->clone(label) : NULL,
		.reqid = *reqid,
	);

	this->mutex->lock(this->mutex);
	if (tmpl->reqid)
	{
		/* search by reqid if given */
		entry = this->reqids->get(this->reqids, tmpl);
	}

	/* if the IPsec stack supports sequence numbers for acquires, we can
	 * allocate a new reqid if narrowing occurred (otherwise, we get the same
	 * reqid back anyway).  if not, we want to reuse the existing reqid of
	 * the trap polices and explicitly don't want to match the traffic
	 * selectors.  another case where we want to reuse an existing reqid is
	 * when labels are used.  because we currently only install policies once
	 * with the generic label, the reqid has to stay the same even if narrowing
	 * occurs.  however, in either case we don't want to reuse the reqid if the
	 * additional selectors (e.g. marks) are different */
	if (entry && (label || !(get_features(this) & KERNEL_ACQUIRE_SEQ)) &&
		entry_equals_selectors(entry, tmpl))
	{
		reqid_entry_destroy(tmpl);
	}
	else
	{
		/* search by traffic and other selectors */
		entry = this->reqids_by_ts->get(this->reqids_by_ts, tmpl);
		if (entry)
		{
			reqid_entry_destroy(tmpl);
		}
		else
		{
			/* none found, create a new entry, allocating a reqid */
			entry = tmpl;
			if (!array_remove(this->released_reqids, ARRAY_HEAD, &entry->reqid))
			{
				if (!this->next_reqid)
				{
					this->mutex->unlock(this->mutex);
					reqid_entry_destroy(entry);
					return OUT_OF_RES;
				}
				entry->reqid = this->next_reqid++;
```

L378-L387 以本地与远端选择器、入出向 mark、接口 ID、标签与传入 reqid 构造模板；L389-L394 若指定了 reqid 则先按 reqid 查找。L396-L404 的注释详细解释复用策略：若内核支持 acquire 序号，则收窄后可分配新 reqid；否则希望复用 trap 策略的 reqid 且明确不匹配流量选择器；使用标签时因为策略只按通用标签安装一次，即使发生收窄也必须保持同一 reqid；但只要附加选择器（例如 mark）不同就不复用。L405-L430 在命中且条件满足时复用现有条目，否则按选择器查找；都没有时先尝试从已释放列表取回 reqid，再使用递增的 `next_reqid`，若后者已耗尽则解锁、销毁条目并返回 `OUT_OF_RES`。

reqid 是策略与 SA 之间的绑定键，这段注释解释了“为什么收窄后有时换 reqid、有时不换”。对检测方的意义是：不能假设一条连接对应一个 reqid，尤其在启用标签或内核不支持 acquire 序号时，多条策略可能共用同一 reqid。

## 四、libipsec 数据面与 updown 脚本

### 17. esp_context.c：用户态重放窗口的默认大小与上下文状态

原文件 `src/libipsec/esp_context.c` L27-74：
```c
/**
 * Should be a multiple of 8
 */
#define ESP_DEFAULT_WINDOW_SIZE 128

typedef struct private_esp_context_t private_esp_context_t;

/**
 * Private additions to esp_context_t.
 */
struct private_esp_context_t {

	/**
	 * Public members
	 */
	esp_context_t public;

	/**
	 * AEAD wrapper or method to encrypt/decrypt/authenticate ESP packets
	 */
	aead_t *aead;

	/**
	 * The highest sequence number that was successfully verified
	 * and authenticated, or assigned in an outbound context
	 */
	uint32_t last_seqno;

	/**
	 * The bit in the window of the highest authenticated sequence number
	 */
	u_int seqno_index;

	/**
	 * The size of the anti-replay window (in bits)
	 */
	u_int window_size;

	/**
	 * The anti-replay window buffer
	 */
	chunk_t window;

	/**
	 * TRUE in case of an inbound ESP context
	 */
	bool inbound;
};
```

L27-L30 定义 `ESP_DEFAULT_WINDOW_SIZE 128`，并注明它应为 8 的倍数；L37-L74 的私有结构包含 AEAD 封装、已成功验证或分配的最高序列号、该序列号在窗口中的位索引、窗口大小（以位计）、窗口缓冲区以及是否为入向上下文。

这里的默认值 128 与 `charon.replay_window` 的默认值 32 不同：前者是 libipsec 用户态数据面的默认重放窗口，后者是内核后端的默认配置。两者同时存在意味着部署中可能存在两套不同的重放窗口规模，审计时应区分数据路径由谁承担。

### 18. esp_packet.c：ESP 头解析与 RFC 4303 填充校验

原文件 `src/libipsec/esp_packet.c` L144-210：
```c
METHOD(esp_packet_t, parse_header, bool,
	private_esp_packet_t *this, uint32_t *spi)
{
	bio_reader_t *reader;
	uint32_t seq;

	reader = bio_reader_create(this->packet->get_data(this->packet));
	if (!reader->read_uint32(reader, spi) ||
		!reader->read_uint32(reader, &seq))
	{
		DBG1(DBG_ESP, "failed to parse ESP header: invalid length");
		reader->destroy(reader);
		return FALSE;
	}
	reader->destroy(reader);

	DBG2(DBG_ESP, "parsed ESP header with SPI %.8x [seq %u]", *spi, seq);
	*spi = htonl(*spi);
	return TRUE;
}

/**
 * Check padding as specified in RFC 4303
 */
static bool check_padding(chunk_t padding)
{
	size_t i;

	for (i = 0; i < padding.len; ++i)
	{
		if (padding.ptr[i] != (uint8_t)(i + 1))
		{
			return FALSE;
		}
	}
	return TRUE;
}

/**
 * Remove the padding from the payload and set the next header info
 */
static bool remove_padding(private_esp_packet_t *this, chunk_t plaintext)
{
	uint8_t next_header, pad_length;
	bio_reader_t *reader;
	chunk_t padding;

	reader = bio_reader_create(plaintext);
	if (!reader->read_uint8_end(reader, &next_header) ||
		!reader->read_uint8_end(reader, &pad_length))
	{
		DBG1(DBG_ESP, "parsing ESP payload failed: invalid length");
		goto failed;
	}
	if (!reader->read_data_end(reader, pad_length, &padding) ||
		!check_padding(padding))
	{
		DBG1(DBG_ESP, "parsing ESP payload failed: invalid padding");
		goto failed;
	}
	this->payload = ip_packet_create(reader->peek(reader));
	reader->destroy(reader);
	if (!this->payload)
	{
		DBG1(DBG_ESP, "parsing ESP payload failed: unsupported payload");
		return FALSE;
	}
```

L150-L163 的 `parse_header` 读取 SPI 与序列号，失败则输出 `failed to parse ESP header: invalid length`，成功则输出 `parsed ESP header with SPI %.8x [seq %u]` 并把 SPI 转为网络字节序。L168-L180 的 `check_padding` 按 RFC 4303 要求填充字节依次为 1、2、3……，任何一字节不符即返回 FALSE。L185-L210 的 `remove_padding` 从明文末尾读取下一头部与填充长度，读取失败输出 `parsing ESP payload failed: invalid length`，填充读取或校验失败输出 `parsing ESP payload failed: invalid padding`，随后用剩余数据构造 IP 报文，构造失败输出 `parsing ESP payload failed: unsupported payload`。

填充内容校验是 RFC 4303 的明确要求，也是本实现拒绝“填充内容异常”报文的依据。三条日志文本把长度错误、填充错误与不支持的负载区分开，检测方可以直接用它们分类数据面异常；其中“unsupported payload”表示内层协议不被支持，而不是报文损坏。

### 19. esp_packet.c：解密前的重放检查、AAD 构造与失败路径

原文件 `src/libipsec/esp_packet.c` L227-283：
```c
METHOD(esp_packet_t, decrypt, status_t,
	private_esp_packet_t *this, esp_context_t *esp_context)
{
	bio_reader_t *reader;
	uint32_t spi, seq;
	chunk_t data, iv, icv, aad, ciphertext, plaintext = chunk_empty;
	aead_t *aead;

	DESTROY_IF(this->payload);
	this->payload = NULL;

	data = this->packet->get_data(this->packet);
	aead = esp_context->get_aead(esp_context);

	reader = bio_reader_create(data);
	if (!reader->read_uint32(reader, &spi) ||
		!reader->read_uint32(reader, &seq) ||
		!reader->read_data(reader, aead->get_iv_size(aead), &iv) ||
		!reader->read_data_end(reader, aead->get_icv_size(aead), &icv) ||
		reader->remaining(reader) % aead->get_block_size(aead))
	{
		DBG1(DBG_ESP, "ESP decryption failed: invalid length");
		reader->destroy(reader);
		return PARSE_ERROR;
	}
	ciphertext = reader->peek(reader);
	reader->destroy(reader);

	if (!esp_context->verify_seqno(esp_context, seq))
	{
		DBG1(DBG_ESP, "ESP sequence number verification failed:\n  "
			 "src %H, dst %H, SPI %.8x [seq %u]",
			 get_source(this), get_destination(this), spi, seq);
		return VERIFY_ERROR;
	}
	DBG3(DBG_ESP, "ESP decryption:\n  SPI %.8x [seq %u]\n  IV %B\n  "
		 "encrypted %B\n  ICV %B", spi, seq, &iv, &ciphertext, &icv);

	/* include ICV in ciphertext for decryption/verification */
	ciphertext.len += icv.len;
	/* aad = spi + seq */
	aad = chunk_create(data.ptr, 8);

	if (!aead->decrypt(aead, ciphertext, aad, iv, &plaintext))
	{
		DBG1(DBG_ESP, "ESP decryption or ICV verification failed");
		chunk_free(&plaintext);
		return FAILED;
	}
	esp_context->set_authenticated_seqno(esp_context, seq);

	if (!remove_padding(this, plaintext))
	{
		return PARSE_ERROR;
	}
	return SUCCESS;
}
```

L241-L253 依次读取 SPI、序列号、IV 与末尾 ICV，并要求剩余密文长度是块大小的整数倍，否则输出 `ESP decryption failed: invalid length` 并返回 `PARSE_ERROR`。L255-L261 在解密之前先做重放检查，失败时输出 `ESP sequence number verification failed:` 加源目地址、SPI 与序列号并返回 `VERIFY_ERROR`；L262-L263 在 DBG3 级别打印 SPI、序列号、IV、密文与 ICV；L265-L268 把 ICV 并入密文、并把前 8 字节（SPI 加序列号）作为关联数据；L270-L275 AEAD 解密失败时输出 `ESP decryption or ICV verification failed` 并返回 `FAILED`；L276-L281 成功后才把序列号标记为已认证，随后移除填充。

两个顺序事实值得记住：重放检查发生在解密之前，因此重放报文不会消耗解密算力；只有解密成功才更新已认证序列号，解密失败不会推进窗口。关联数据仅包含 SPI 与序列号，意味着头部其余字段不受完整性保护，检测方在分析篡改尝试时应注意这一边界。

### 20. ipsec_policy.c：策略相等判定与报文匹配维度

原文件 `src/libipsec/ipsec_policy.c` L92-135：
```c
METHOD(ipsec_policy_t, match, bool,
	private_ipsec_policy_t *this, traffic_selector_t *src_ts,
	traffic_selector_t *dst_ts, policy_dir_t direction, uint32_t reqid,
	mark_t mark, policy_priority_t priority)
{
	return (this->direction == direction &&
			this->priority == priority &&
			this->sa.reqid == reqid &&
			memeq(&this->mark, &mark, sizeof(mark_t)) &&
			this->src_ts->equals(this->src_ts, src_ts) &&
			this->dst_ts->equals(this->dst_ts, dst_ts));
}

/**
 * Match the port of the given host against the given traffic selector.
 */
static inline bool match_port(traffic_selector_t *ts, host_t *host)
{
	uint16_t from, to, port;

	from = ts->get_from_port(ts);
	to = ts->get_to_port(ts);
	if ((from == 0 && to == 0xffff) ||
		(from == 0xffff && to == 0))
	{
		return TRUE;
	}
	port = host->get_port(host);
	return from <= port && port <= to;
}

METHOD(ipsec_policy_t, match_packet, bool,
	private_ipsec_policy_t *this, ip_packet_t *packet)
{
	uint8_t proto = packet->get_next_header(packet);
	host_t *src = packet->get_source(packet),
		   *dst = packet->get_destination(packet);

	return (!this->protocol || this->protocol == proto) &&
		   this->src_ts->includes(this->src_ts, src) &&
		   match_port(this->src_ts, src) &&
		   this->dst_ts->includes(this->dst_ts, dst) &&
		   match_port(this->dst_ts, dst);
}
```

L97-L102 的 `match` 要求方向、优先级、reqid、mark（按字节比较）与源目选择器全部相等才算同一条策略。L110-L121 的 `match_port` 把端口范围 0 到 0xffff 或 0xffff 到 0 视为“任意端口”，否则要求主机端口落在范围内。L126-L135 的 `match_packet` 要求协议为 0 或与报文下一头部一致，且源与目的地址分别被选择器包含、端口分别匹配。

这组函数定义了用户态策略匹配的全部维度：方向、优先级、reqid、mark、选择器、协议与端口。其中“任意端口”的两种编码（正向与反向）在实现上等价，检测方在解析内核或用户态策略时应把它们都识别为通配。

### 21. ipsec_sa_mgr.c：acquire 超时与 SA 管理器状态

原文件 `src/libipsec/ipsec_sa_mgr.c` L28-67：
```c
#include <collections/linked_list.h>

/**
 * Timeout in seconds for acquires for the same reqid (i.e. the interval used
 * to trigger acquires while no SA is established).
 */
#define ACQUIRE_TIMEOUT 10

typedef struct private_ipsec_sa_mgr_t private_ipsec_sa_mgr_t;

/**
 * Private additions to ipsec_sa_mgr_t.
 */
struct private_ipsec_sa_mgr_t {

	/**
	 * Public members of ipsec_sa_mgr_t.
	 */
	ipsec_sa_mgr_t public;

	/**
	 * Installed SAs
	 */
	linked_list_t *sas;

	/**
	 * SPIs allocated using get_spi()
	 */
	hashtable_t *allocated_spis;

	/**
	 * Pending acquires (uint32_t => acquire_entry_t)
	 */
	hashtable_t *acquires;

	/**
	 * Mutex used to synchronize access to the SA manager
	 */
	mutex_t *mutex;

```

L31-L34 定义 `ACQUIRE_TIMEOUT 10` 秒，注释说明这是同一 reqid 的 acquire 超时，即在没有 SA 建立时用于触发 acquire 的间隔；L41-L67 的私有结构包含已安装 SA 的链表、通过 `get_spi()` 分配的 SPI 哈希表、待处理 acquire 的哈希表以及保护这些结构的互斥锁。

10 秒间隔是可观测的时间特征：在没有 SA 的情况下，同一 reqid 的触发大约每 10 秒一次。检测方若在网络侧看到周期性的策略触发或重复的 ESP 试探，可以按这个间隔判断是否处于“无 SA 反复请求”的状态。

### 22. ipsec_sa_mgr.c：SPI 的随机生成范围与合法性约束

原文件 `src/libipsec/ipsec_sa_mgr.c` L450-501：
```c
METHOD(ipsec_sa_mgr_t, get_spi, status_t,
	private_ipsec_sa_mgr_t *this, host_t *src, host_t *dst, uint8_t protocol,
	uint32_t *spi)
{
	uint32_t spi_min, spi_max, spi_new;

	spi_min = lib->settings->get_int(lib->settings, "%s.spi_min",
									 0x00000100, lib->ns);
	spi_max = lib->settings->get_int(lib->settings, "%s.spi_max",
									 0xffffffff, lib->ns);
	if (spi_min > spi_max)
	{
		spi_new = spi_min;
		spi_min = spi_max;
		spi_max = spi_new;
	}
	/* make sure the SPI is valid (not in range 0-255) */
	spi_min = max(spi_min, 0x00000100);
	spi_max = max(spi_max, 0x00000100);

	this->mutex->lock(this->mutex);
	if (!this->rng)
	{
		this->rng = lib->crypto->create_rng(lib->crypto, RNG_WEAK);
		if (!this->rng)
		{
			this->mutex->unlock(this->mutex);
			DBG1(DBG_ESP, "failed to create RNG for SPI generation");
			return FAILED;
		}
	}

	do
	{
		if (!this->rng->get_bytes(this->rng, sizeof(spi_new),
								 (uint8_t*)&spi_new))
		{
			this->mutex->unlock(this->mutex);
			DBG1(DBG_ESP, "failed to allocate SPI");
			return FAILED;
		}
		spi_new = spi_min + spi_new % (spi_max - spi_min + 1);
		spi_new = htonl(spi_new);
	}
	while (!allocate_spi(this, spi_new));
	this->mutex->unlock(this->mutex);

	*spi = spi_new;

	DBG2(DBG_ESP, "allocated SPI %.8x", ntohl(*spi));
	return SUCCESS;
}
```

L456-L465 从设置读取 `%s.spi_min`（默认 `0x00000100`）与 `%s.spi_max`（默认 `0xffffffff`），若最小值大于最大值则交换；L466-L468 强制两者都不小于 `0x00000100`，注释说明这是为了保证 SPI 不落在 0 到 255 的保留区间。L470-L480 在需要时创建弱随机数发生器（`RNG_WEAK`），失败则输出 `failed to create RNG for SPI generation`。L482-L495 循环取随机字节并映射到配置区间、转为网络字节序，直到 `allocate_spi` 成功，取数失败则输出 `failed to allocate SPI`；L497-L500 成功后输出 `allocated SPI %.8x`。

SPI 由弱随机数生成而非强随机数，且区间可配置、但始终避开 0 到 255。这三点都属于静态可见的实现事实：弱随机数意味着 SPI 不可作为安全凭据使用，而可配置区间则允许部署方限制 SPI 取值范围。

### 23. ipsec_processor.c：入向报文处理顺序与策略查找

原文件 `src/libipsec/ipsec_processor.c` L92-150：
```c
static job_requeue_t process_inbound(private_ipsec_processor_t *this)
{
	esp_packet_t *packet;
	ip_packet_t *ip_packet;
	ipsec_sa_t *sa;
	uint8_t next_header;
	uint32_t spi, reqid;

	packet = (esp_packet_t*)this->inbound_queue->dequeue(this->inbound_queue);

	if (!packet->parse_header(packet, &spi))
	{
		packet->destroy(packet);
		return JOB_REQUEUE_DIRECT;
	}

	sa = ipsec->sas->checkout_by_spi(ipsec->sas, spi,
									 packet->get_destination(packet));
	if (!sa)
	{
		DBG2(DBG_ESP, "inbound ESP packet does not belong to an installed SA");
		packet->destroy(packet);
		return JOB_REQUEUE_DIRECT;
	}

	if (!sa->is_inbound(sa))
	{
		DBG1(DBG_ESP, "error: IPsec SA is not inbound");
		packet->destroy(packet);
		ipsec->sas->checkin(ipsec->sas, sa);
		return JOB_REQUEUE_DIRECT;
	}

	if (packet->decrypt(packet, sa->get_esp_context(sa)) != SUCCESS)
	{
		ipsec->sas->checkin(ipsec->sas, sa);
		packet->destroy(packet);
		return JOB_REQUEUE_DIRECT;
	}
	ip_packet = packet->get_payload(packet);
	sa->update_usestats(sa, ip_packet->get_encoding(ip_packet).len);
	reqid = sa->get_reqid(sa);
	ipsec->sas->checkin(ipsec->sas, sa);

	next_header = packet->get_next_header(packet);
	switch (next_header)
	{
		case IPPROTO_IPIP:
		case IPPROTO_IPV6:
		{
			ipsec_policy_t *policy;

			policy = ipsec->policies->find_by_packet(ipsec->policies,
													 ip_packet, TRUE, reqid);
			if (policy)
			{
				deliver_inbound(this, packet);
				policy->destroy(policy);
				break;
```

L100-L106 出队后先解析 ESP 头，失败即销毁并重新排队；L108-L115 按 SPI 与目的地址检出 SA，找不到时输出 `inbound ESP packet does not belong to an installed SA`；L117-L124 若检出的 SA 不是入向 SA，则输出 `error: IPsec SA is not inbound` 并归还 SA；L125-L130 解密失败时归还 SA、销毁报文并重新排队；L131-L135 解密成功后更新使用统计、取出 reqid 并归还 SA。L136-L150 按内层下一头部分支：IPIP 或 IPv6 时按报文与 reqid 查找策略，命中则投递入向并销毁策略对象。

这段代码给出了入向处理的固定顺序：解析头、找 SA、校验方向、解密、更新统计、按内层协议查策略。未安装 SA 的报文只留 DBG2 级别日志，方向错误留 DBG1，而解密失败由被调用的解密函数记录。检测方在排查“报文被丢弃但没有明显错误日志”时，应优先考虑未安装 SA 与方向错误这两条低噪声路径。

### 24. _updown.in：接口版本与参数校验、策略匹配串构造

原文件 `src/_updown/_updown.in` L157-220：
```text
# check interface version
case "$PLUTO_VERSION" in
1.[0|1])	# Older release?!?  Play it safe, script may be using new features.
	echo "$0: obsolete interface version \`$PLUTO_VERSION'," >&2
	echo "$0: 	called by obsolete release?" >&2
	exit 2
	;;
1.*)	;;
*)	echo "$0: unknown interface version \`$PLUTO_VERSION'" >&2
	exit 2
	;;
esac

# check parameter(s)
case "$1:$*" in
':')			# no parameters
	;;
iptables:iptables)	# due to (left/right)firewall; for default script only
	;;
custom:*)		# custom parameters (see above CAUTION comment)
	;;
*)	echo "$0: unknown parameters \`$*'" >&2
	exit 2
	;;
esac

IPSEC_POLICY="-m policy --pol ipsec --proto $PLUTO_PROTO --reqid $PLUTO_REQID"
IPSEC_POLICY_IN="$IPSEC_POLICY --dir in"
IPSEC_POLICY_OUT="$IPSEC_POLICY --dir out"

# use protocol specific options to set ports
case "$PLUTO_MY_PROTOCOL" in
1)	# ICMP
	ICMP_TYPE_OPTION="--icmp-type"
	;;
58)	# ICMPv6
	ICMP_TYPE_OPTION="--icmpv6-type"
	;;
*)
	;;
esac

# are there port numbers?
if [ "$PLUTO_MY_PORT" != 0 ]
then
	if [ -n "$ICMP_TYPE_OPTION" ]
	then
		S_MY_PORT="$ICMP_TYPE_OPTION $PLUTO_MY_PORT"
		D_MY_PORT="$ICMP_TYPE_OPTION $PLUTO_MY_PORT"
	else
		S_MY_PORT="--sport $PLUTO_MY_PORT"
		D_MY_PORT="--dport $PLUTO_MY_PORT"
	fi
fi
if [ "$PLUTO_PEER_PORT" != 0 ]
then
	if [ -n "$ICMP_TYPE_OPTION" ]
	then
		# the syntax is --icmp[v6]-type type[/code], so add it to the existing option
		S_MY_PORT="$S_MY_PORT/$PLUTO_PEER_PORT"
		D_MY_PORT="$D_MY_PORT/$PLUTO_PEER_PORT"
	else
		S_PEER_PORT="--sport $PLUTO_PEER_PORT"
		D_PEER_PORT="--dport $PLUTO_PEER_PORT"
```

L158-L168 校验 `PLUTO_VERSION`：`1.0` 与 `1.1` 被视为过时接口，输出提示并以退出码 2 结束；`1.*` 通过；其它未知版本同样以退出码 2 结束。L171-L181 校验参数：无参数、`iptables`（用于 left/rightfirewall 的默认脚本）与 `custom:*` 允许，其它输出 `unknown parameters` 并以退出码 2 结束。L183-L185 构造策略匹配串 `-m policy --pol ipsec --proto $PLUTO_PROTO --reqid $PLUTO_REQID` 及入向与出向变体。L188-L197 按本端协议号 1（ICMP）或 58（ICMPv6）选择类型选项；L199-L220 在端口非 0 时按 ICMP 类型或 `--sport`/`--dport` 构造端口匹配，对端端口同样处理（ICMP 场景以 type/code 形式追加）。

updown 脚本的参数来源全部是环境变量，因此它既是策略落地的一环，也是环境变量注入的潜在面：任何能影响这些变量的组件都会影响生成的防火墙规则。退出码 2 表示脚本级失败，检测方应把它与隧道协商失败区分开。
