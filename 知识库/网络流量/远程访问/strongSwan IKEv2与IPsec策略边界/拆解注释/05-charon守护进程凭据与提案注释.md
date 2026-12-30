# 拆解注释 05：charon 守护进程、凭据与加密提案

本篇围绕 strongSwan 标签 `6.2.0`（解引用提交 `c9ee45a62acdf39abc0a4a8935d18e67901b8a00`，提交日期 2026-12-07）归档的 `src/charon/charon.c` 启动流程、`src/libcharon/` 守护进程、接收与发送、总线与文件日志、消息处理作业，以及 `src/libstrongswan/credentials/` 凭据与证书、`src/libcharon/sa/eap/` EAP 接口和 `src/libstrongswan/crypto/` 提案与密钥交换，节选 24 处上游原文并逐段说明。

所有路径相对归档目录 `上游原文/strongswan-6.2.0/`，代码块按 1-based 闭区间逐行抽取，未改动任何字符。全部内容为静态阅读，未安装、未编译、未启动或执行 charon、strongSwan、任何插件或依赖，未启动守护进程、未绑定端口、未执行任何脚本或日志写入，未运行任何测试，结论未执行、未实测。逐文件字节与行号可对照 [上游原文/README.md](../上游原文/README.md)，机制主线见 [机制与源码拆解.md](../机制与源码拆解.md)。

## 一、charon 守护进程、接收与发送

### 1. charon.c：PID 文件路径、默认用户组与调试钩子

原文件 `src/charon/charon.c` L41-65：
```c
/**
 * PID file, in which charon stores its process id
 */
#define PID_FILE IPSEC_PIDDIR "/charon.pid"

/**
 * Default user and group
 */
#ifndef IPSEC_USER
#define IPSEC_USER NULL
#endif

#ifndef IPSEC_GROUP
#define IPSEC_GROUP NULL
#endif

/**
 * Global reference to PID file (required to truncate, if undeletable)
 */
static FILE *pidfile = NULL;

/**
 * hook in library for debugging messages
 */
extern void (*dbg) (debug_t group, level_t level, char *fmt, ...);
```

L41-L44 定义 PID 文件路径为 `IPSEC_PIDDIR "/charon.pid"`；L46-L55 说明默认用户与组由构建期宏 `IPSEC_USER` 与 `IPSEC_GROUP` 决定，未定义时为 NULL；L57-L60 的全局 `pidfile` 句柄用于在文件无法删除时截断；L62-L65 声明库中的调试输出钩子 `dbg`。

这组定义界定了守护进程的两个部署前提：PID 文件位置与运行身份。默认用户组为 NULL 意味着未在构建期指定时不会主动切换身份，实际运行身份完全取决于启动方式；检测方在核对进程属主时应以实际启动参数为准，而不是假设存在默认降权。

### 2. charon.c：PID 文件的符号链接防护与重复启动判定

原文件 `src/charon/charon.c` L186-240：
```c
static bool check_pidfile()
{
	struct stat stb;
	int fd, flags = 0;

#ifndef WIN32
	flags |= O_NOFOLLOW;
#endif
	fd = open(PID_FILE, O_RDONLY | flags);
	if (fd != -1)
	{
		if (fstat(fd, &stb) == 0 && S_ISREG(stb.st_mode))
		{
			char buf[64];
			pid_t pid = 0;

			pidfile = fdopen(fd, "r");
			if (pidfile)
			{
				memset(buf, 0, sizeof(buf));
				if (fread(buf, 1, sizeof(buf), pidfile))
				{
					buf[sizeof(buf) - 1] = '\0';
					pid = atoi(buf);
				}
				fclose(pidfile);
				pidfile = NULL;
			}
			else
			{
				close(fd);
			}
			if (pid && pid != getpid() && kill(pid, 0) == 0)
			{
				DBG1(DBG_DMN, "charon already running ('"PID_FILE"' exists)");
				return TRUE;
			}
		}
		else
		{
			close(fd);
		}
	}

	if (fd != -1 || errno != ENOENT)
	{
		DBG1(DBG_DMN, "removing pidfile '"PID_FILE"', process not running");
		unlink(PID_FILE);
	}

	/* create new pidfile securely without following symlinks */
	fd = open(PID_FILE, O_CREAT | O_EXCL | O_WRONLY, 0644);
	if (fd == -1)
	{
		DBG1(DBG_DMN, "unable to create pidfile '"PID_FILE"'");
```

L191-L194 在非 Windows 平台为打开操作加上 `O_NOFOLLOW`；L197-L223 要求目标是普通文件（`S_ISREG`），读取最多 64 字节并用 `atoi` 解析出进程号，若该进程号非零、不等于自身且 `kill(pid, 0)` 成功，则输出 `charon already running ('...' exists)` 并返回 TRUE。L230-L234 在文件存在但进程不在运行时输出 `removing pidfile '...', process not running` 并删除该文件；L236-L240 用 `O_CREAT | O_EXCL | O_WRONLY` 与 0644 权限创建新的 PID 文件，注释说明这是为了安全创建且不跟随符号链接，失败则输出 `unable to create pidfile '...'`。

`O_NOFOLLOW` 加 `O_EXCL` 与固定权限是防止 PID 文件符号链接攻击的经典组合：前者避免被引导到任意路径，后者保证不会复用已存在的文件。两条日志分别对应“已有实例在运行”与“残留 PID 文件被清理”，是排查启动失败的直接依据。

### 3. charon.c：启动序列、完整性测试输出与降权失败中止

原文件 `src/charon/charon.c` L415-456：
```c
	if (!lookup_uid_gid())
	{
		dbg_stderr(DBG_DMN, 1, "invalid uid/gid - aborting charon");
		goto deinit;
	}

	charon->set_default_loggers(charon, levels, !use_syslog);
	charon->load_loggers(charon);

	if (uname(&utsname) != 0)
	{
		memset(&utsname, 0, sizeof(utsname));
	}
	DBG1(DBG_DMN, "Starting IKE charon daemon (strongSwan "VERSION", %s %s, %s)",
		  utsname.sysname, utsname.release, utsname.machine);
	if (lib->integrity)
	{
		DBG1(DBG_DMN, "integrity tests enabled:");
		DBG1(DBG_DMN, "lib    'libstrongswan': passed file and segment integrity tests");
		DBG1(DBG_DMN, "lib    'libcharon': passed file and segment integrity tests");
		DBG1(DBG_DMN, "daemon 'charon': passed file integrity test");
	}

	/* initialize daemon */
	if (!charon->initialize(charon,
				lib->settings->get_str(lib->settings, "charon.load", PLUGINS)))
	{
		DBG1(DBG_DMN, "initialization failed - aborting charon");
		goto deinit;
	}
	lib->plugins->status(lib->plugins, LEVEL_CTRL);

	if (check_pidfile())
	{
		goto deinit;
	}

	if (!lib->caps->drop(lib->caps))
	{
		DBG1(DBG_DMN, "capability dropping failed - aborting charon");
		goto deinit;
	}
```

L415-L419 在用户组解析失败时输出 `invalid uid/gid - aborting charon` 并跳到清理；L421-L429 设置默认日志器、加载日志器，并在 `uname` 成功后输出 `Starting IKE charon daemon (strongSwan "VERSION", %s %s, %s)`（失败则清零结构）；L430-L436 在启用完整性测试时输出三条通过信息，分别对应两个库的文件与段完整性测试与守护进程自身的文件完整性测试。L439-L445 用设置项 `charon.load`（默认 `PLUGINS`）初始化守护进程，失败输出 `initialization failed - aborting charon`，成功后打印插件状态；L447-L456 检查 PID 文件，最后执行能力降权，失败输出 `capability dropping failed - aborting charon`。

启动顺序本身就是一个可审计的检查表：身份解析、日志、插件加载、PID 文件、能力降权，每个失败点都有独立的中止日志。完整性测试输出是判断是否启用完整性校验的标志；插件列表来自配置，属于可被配置影响的行为面。

### 4. daemon.h：默认线程数与 IKE 端口常量

原文件 `src/libcharon/daemon.h` L203-231：
```c
/**
 * Number of threads in the thread pool, if not specified in config.
 */
#define DEFAULT_THREADS 16

/**
 * Primary UDP port used by IKE.
 */
#define IKEV2_UDP_PORT 500

/**
 * UDP port defined for use in case a NAT is detected.
 */
#define IKEV2_NATT_PORT 4500

/**
 * UDP port on which the daemon will listen for incoming traffic (also used as
 * source port for outgoing traffic).
 */
#ifndef CHARON_UDP_PORT
#define CHARON_UDP_PORT IKEV2_UDP_PORT
#endif

/**
 * UDP port used by the daemon in case a NAT is detected.
 */
#ifndef CHARON_NATT_PORT
#define CHARON_NATT_PORT IKEV2_NATT_PORT
#endif
```

L206 定义 `DEFAULT_THREADS 16`，即配置未指定时的线程池大小；L211 与 L216 分别定义 `IKEV2_UDP_PORT 500` 与 `IKEV2_NATT_PORT 4500`；L222-L231 说明守护进程监听端口同时用作出站源端口，并允许通过 `CHARON_UDP_PORT` 与 `CHARON_NATT_PORT` 覆盖默认值。

默认 16 个工作线程决定了并发处理能力，而“监听端口同时作为源端口”意味着出站 IKE 报文通常也来自 500 或 4500。检测方在按端口归类流量时应记住这一点：源端口为 500 的报文未必是响应，也可能是本端主动发起。

### 5. daemon.c：自定义日志器与初始化函数的数量上限

原文件 `src/libcharon/daemon.c` L169-202：
```c
#define MAX_CUSTOM_LOGGERS 10

/**
 * Static array for logger registration using __attribute__((constructor))
 */
static custom_logger_entry_t custom_loggers[MAX_CUSTOM_LOGGERS];
static int custom_logger_count;

/**
 * Described in header
 */
void register_custom_logger(char *name,
							custom_logger_constructor_t constructor)
{
	if (custom_logger_count < MAX_CUSTOM_LOGGERS - 1)
	{
		custom_loggers[custom_logger_count].name = name;
		custom_loggers[custom_logger_count].constructor = constructor;
		custom_logger_count++;
	}
	else
	{
		fprintf(stderr, "failed to register custom logger, please increase "
				"MAX_CUSTOM_LOGGERS");
	}
}

#define MAX_LIBCHARON_INIT_FUNCTIONS 10

/**
 * Static array for init function registration using __attribute__((constructor))
 */
static library_init_t init_functions[MAX_LIBCHARON_INIT_FUNCTIONS];
static int init_function_count;
```

L169-L174 定义 `MAX_CUSTOM_LOGGERS 10` 与对应的静态数组；L180-L194 的 `register_custom_logger` 在计数小于 `MAX_CUSTOM_LOGGERS - 1` 时登记名称与构造函数，否则向标准错误输出 `failed to register custom logger, please increase MAX_CUSTOM_LOGGERS`；L196-L202 同样以 10 为上限定义库初始化函数数组。

这两处上限属于静态容量边界：可注册的自定义日志器实际最多 9 个，超出时既不中止启动也不返回错误，只在标准错误留一行提示。检测方若依赖自定义日志器采集事件，应确认注册数量没有触及该上限，否则会静默丢失后续注册。

### 6. daemon.c：启动与停止脚本的枚举与 popen 执行

原文件 `src/libcharon/daemon.c` L798-850：
```c
static void run_scripts(private_daemon_t *this, char *verb)
{
	struct {
		char *name;
		char *path;
	} *script;
	array_t *scripts = NULL;
	enumerator_t *enumerator;
	char *key, *value, *pos, buf[1024];
	FILE *cmd;

	/* copy the scripts so we don't hold any locks while executing them */
	enumerator = lib->settings->create_key_value_enumerator(lib->settings,
												"%s.%s-scripts", lib->ns, verb);
	while (enumerator->enumerate(enumerator, &key, &value))
	{
		INIT(script,
			.name = key,
			.path = value,
		);
		array_insert_create(&scripts, ARRAY_TAIL, script);
	}
	enumerator->destroy(enumerator);

	enumerator = array_create_enumerator(scripts);
	while (enumerator->enumerate(enumerator, &script))
	{
		DBG1(DBG_DMN, "executing %s script '%s' (%s)", verb, script->name,
			 script->path);
		cmd = popen(script->path, "r");
		if (!cmd)
		{
			DBG1(DBG_DMN, "executing %s script '%s' (%s) failed: %s",
				 verb, script->name, script->path, strerror(errno));
		}
		else
		{
			while (TRUE)
			{
				if (!fgets(buf, sizeof(buf), cmd))
				{
					if (ferror(cmd))
					{
						DBG1(DBG_DMN, "reading from %s script '%s' (%s) failed",
							 verb, script->name, script->path);
					}
					break;
				}
				else
				{
					pos = buf + strlen(buf);
					if (pos > buf && pos[-1] == '\n')
					{
```

L809-L820 从设置中枚举 `%s.%s-scripts`（`verb` 为脚本类别）下的键值，把脚本名称与路径复制到数组，注释说明复制是为了执行时不持有任何锁；L822-L845 逐个输出 `executing %s script '%s' (%s)` 并用 `popen` 执行，`popen` 失败输出 `executing %s script '%s' (%s) failed: %s`，随后循环读取脚本输出，读取出错时输出 `reading from %s script '%s' (%s) failed`；L846-L850 之后逐行处理输出（去掉末尾换行）。

这是配置到命令执行的最短路径：脚本路径来自配置项，并通过 `popen` 交给 shell 执行。任何能写入该配置节的主体都等同于获得命令执行能力，因此审计时必须把 `%s.start-scripts` 与 `%s.stop-scripts` 视为高权限配置项，并核对脚本文件本身的权限与属主。

### 7. receiver.c：cookie 阈值的滞回设计与密钥轮换

原文件 `src/libcharon/network/receiver.c` L322-400：
```c
/**
 * Check if we currently require cookies either globally or for the given IP
 */
static bool cookie_required(private_receiver_t *this,
							half_open_count_t *half_open, host_t *src,
							uint32_t now)
{
	u_int threshold = src ? this->cookie_threshold_ip : this->cookie_threshold;
	u_int idx = 0;

	if (!threshold)
	{
		return FALSE;
	}
	if (src)
	{
		/* keep track of IPs in segments so not all are affected if a single
		 * IP is targeted */
		idx = 1 + (chunk_hash(src->get_address(src)) & COOKIE_CALMDOWN_MASK);
	}
	if (get_half_open_count(half_open, src) >= threshold)
	{
		this->last_threshold[idx] = now;
		return TRUE;
	}
	if (this->last_threshold[idx] &&
		now < this->last_threshold[idx] + COOKIE_CALMDOWN_DELAY)
	{
		/* We don't disable cookies unless the threshold was not reached for
		 * COOKIE_CALMDOWN_DELAY seconds. This avoids jittering between
		 * cookie on / cookie off states, which is problematic. Consider the
		 * following: A legitimate initiator sends an IKE_SA_INIT while we
		 * are under a DoS attack. If we toggle our cookie behavior,
		 * multiple retransmits of this IKE_SA_INIT might get answered with
		 * and without cookies. The initiator goes on and retries with
		 * a cookie, but it can't know if the completing IKE_SA_INIT response
		 * is to its IKE_SA_INIT request with or without cookies. This is
		 * problematic, as the cookie is part of the AUTH payload data.
		 */
		return TRUE;
	}
	return FALSE;
}

/**
 * Check if we should drop IKE_SA_INIT because of cookie/overload checking
 */
static bool drop_ike_sa_init(private_receiver_t *this, message_t *message)
{
	half_open_count_t half_open = {}, half_open_ip = {};
	host_t *src;
	uint32_t now;

	src = message->get_source(message);
	now = time_monotonic(NULL);

	/* check for cookies in IKEv2 */
	if (message->get_major_version(message) == IKEV2_MAJOR_VERSION &&
		(cookie_required(this, &half_open, NULL, now) ||
		 cookie_required(this, &half_open_ip, src, now)) &&
		!check_cookie(this, message))
	{
		chunk_t cookie;

		DBG2(DBG_NET, "received packet: from %#H to %#H (%zu bytes)",
			 src, message->get_destination(message),
			 message->get_packet_data(message).len);

		if (!this->secret_first_use)
		{
			this->secret_first_use = now;
		}
		else if (now - this->secret_first_use > COOKIE_SECRET_SWITCH)
		{
			char secret[SECRET_LENGTH];

			DBG1(DBG_NET, "generating new cookie secret after %ds since first "
				 "use", now - this->secret_first_use);
			if (this->rng->get_bytes(this->rng, SECRET_LENGTH, secret))
```

L329-L342 按是否有源地址选择按 IP 的阈值或全局阈值（为 0 表示不要求 cookie），有源地址时按地址哈希分到若干段之一，注释说明分段是为了避免单个 IP 被针对时影响全部地址；L343-L346 在半开数量达到阈值时记录时间戳并返回 TRUE；L347-L362 在上次达到阈值后的 `COOKIE_CALMDOWN_DELAY` 秒内仍返回 TRUE，长注释解释这是为了避免在开启与关闭 cookie 之间抖动：合法发起方在遭受攻击期间发出的 IKE_SA_INIT 重传可能得到带与不带 cookie 的混合响应，而 cookie 是 AUTH 负载数据的一部分，抖动会让发起方无法判断响应对应哪种请求。L369-L400 的 `drop_ike_sa_init` 对 IKEv2 消息在需要 cookie 而未通过校验时打印报文信息，并在首次使用后超过 `COOKIE_SECRET_SWITCH` 秒时输出 `generating new cookie secret after %ds since first use` 并重新生成密钥。

这段实现是抗 DoS 的核心：滞回设计避免状态抖动，密钥定期轮换限制单个密钥的暴露时间。检测方在解释“同一请求得到不同响应”时，应考虑 cookie 开关的滞回窗口；而 `generating new cookie secret` 日志则标记了密钥轮换时刻。

### 8. receiver.c：NAT-T 保活、过短报文、接口过滤与 ESP 分流

原文件 `src/libcharon/network/receiver.c` L488-543：
```c
	{	/* silently drop NAT-T keepalives */
		packet->destroy(packet);
		return JOB_REQUEUE_DIRECT;
	}
	else if (data.len < marker.len)
	{	/* drop packets that are too small */
		DBG3(DBG_NET, "received packet is too short (%d bytes)", data.len);
		packet->destroy(packet);
		return JOB_REQUEUE_DIRECT;
	}

	dst = packet->get_destination(packet);
	src = packet->get_source(packet);
	if (!charon->kernel->all_interfaces_usable(charon->kernel)
		&& !charon->kernel->get_interface(charon->kernel, dst, NULL))
	{
		DBG3(DBG_NET, "received packet from %#H to %#H on ignored interface",
			 src, dst);
		packet->destroy(packet);
		return JOB_REQUEUE_DIRECT;
	}

	/* if neither source nor destination port is 500 we assume an IKE packet
	 * with Non-ESP marker or an ESP packet */
	if (dst->get_port(dst) != IKEV2_UDP_PORT &&
		src->get_port(src) != IKEV2_UDP_PORT)
	{
		if (memeq(data.ptr, marker.ptr, marker.len))
		{	/* remove Non-ESP marker */
			packet->skip_bytes(packet, marker.len);
		}
		else
		{	/* this seems to be an ESP packet */
			this->esp_cb_mutex->lock(this->esp_cb_mutex);
			if (this->esp_cb.cb)
			{
				this->esp_cb.cb(this->esp_cb.data, packet);
			}
			else
			{
				packet->destroy(packet);
			}
			this->esp_cb_mutex->unlock(this->esp_cb_mutex);
			return JOB_REQUEUE_DIRECT;
		}
	}

	/* parse message header */
	message = message_create_from_packet(packet);
	if (message->parse_header(message) != SUCCESS)
	{
		DBG1(DBG_NET, "received invalid IKE header from %H - ignored", src);
		charon->bus->alert(charon->bus, ALERT_PARSE_ERROR_HEADER, message);
		message->destroy(message);
		return JOB_REQUEUE_DIRECT;
	}
```

L488-L491 静默丢弃 NAT-T 保活报文；L492-L497 对长度小于 Non-ESP marker 的报文输出 `received packet is too short (%d bytes)` 并丢弃；L501-L508 在内核不是所有接口可用且目的地址不属于任何接口时输出 `received packet from %#H to %#H on ignored interface` 并丢弃。L510-L533 在源与目的端口都不是 500 时分流：若数据以 Non-ESP marker 开头则跳过该 marker，否则视为 ESP 报文交给注册的 ESP 回调（无回调则直接销毁）。L535-L543 解析 IKE 头，失败时输出 `received invalid IKE header from %H - ignored`、发出 `ALERT_PARSE_ERROR_HEADER` 并丢弃。

这里的分流规则决定了网络侧看到的报文如何被解释：非 500 端口的报文可能是带 marker 的 IKE，也可能是 ESP。无效 IKE 头会触发告警，而过短报文、忽略接口与 NAT-T 保活只留低级别日志或不留日志，属于低噪声丢弃路径。

### 9. receiver.c：DoS 防护开关与各阈值的读取与修正

原文件 `src/libcharon/network/receiver.c` L683-714：
```c
	if (lib->settings->get_bool(lib->settings,
								"%s.dos_protection", TRUE, lib->ns))
	{
		this->cookie_threshold = lib->settings->get_int(lib->settings,
					"%s.cookie_threshold", COOKIE_THRESHOLD_DEFAULT, lib->ns);
		this->cookie_threshold_ip = lib->settings->get_int(lib->settings,
					"%s.cookie_threshold_ip", COOKIE_THRESHOLD_IP_DEFAULT, lib->ns);
		this->block_threshold = lib->settings->get_int(lib->settings,
					"%s.block_threshold", BLOCK_THRESHOLD_DEFAULT, lib->ns);

		if (this->cookie_threshold_ip >= this->block_threshold)
		{
			this->block_threshold = this->cookie_threshold_ip + 1;
			DBG1(DBG_NET, "increasing block threshold to %u due to per-IP "
				 "cookie threshold of %u", this->block_threshold,
				 this->cookie_threshold_ip);
		}
	}
	this->init_limit_job_load = lib->settings->get_int(lib->settings,
					"%s.init_limit_job_load", 0, lib->ns);
	this->init_limit_half_open = lib->settings->get_int(lib->settings,
					"%s.init_limit_half_open", 0, lib->ns);
	this->receive_delay = lib->settings->get_int(lib->settings,
					"%s.receive_delay", 0, lib->ns);
	this->receive_delay_type = lib->settings->get_int(lib->settings,
					"%s.receive_delay_type", 0, lib->ns);
	this->receive_delay_request = lib->settings->get_bool(lib->settings,
					"%s.receive_delay_request", TRUE, lib->ns);
	this->receive_delay_response = lib->settings->get_bool(lib->settings,
					"%s.receive_delay_response", TRUE, lib->ns);
	this->initiator_only = lib->settings->get_bool(lib->settings,
					"%s.initiator_only", FALSE, lib->ns);
```

L683-L692 在设置项 `%s.dos_protection`（默认 TRUE）开启时读取 cookie 阈值、按 IP 的 cookie 阈值与阻断阈值；L693-L699 若按 IP 的 cookie 阈值不小于阻断阈值，则把阻断阈值提升为按 IP 阈值加一，并输出 `increasing block threshold to %u due to per-IP cookie threshold of %u`。L701-L715 继续读取作业负载限流、半开连接限流、接收延迟及其类型、请求与响应延迟开关（默认开启）以及仅作为发起方的开关（默认关闭）。

DoS 防护默认开启，且实现会主动修正两个阈值之间的冲突，避免按 IP 阈值永远达不到阻断阈值。检测方在核对配置时应注意实际生效的阻断阈值可能高于配置值；接收延迟相关开关默认开启但延迟为 0，属于只有在调试时才会产生实际影响的项。

### 10. sender.c：出站日志、发送延迟与 Non-ESP marker

原文件 `src/libcharon/network/sender.c` L93-136：
```c
METHOD(sender_t, send_, void,
	private_sender_t *this, packet_t *packet)
{
	host_t *src, *dst;

	src = packet->get_source(packet);
	dst = packet->get_destination(packet);

	DBG1(DBG_NET, "sending packet: from %#H to %#H (%zu bytes)", src, dst,
		 packet->get_data(packet).len);

	if (this->send_delay)
	{
		message_t *message;

		message = message_create_from_packet(packet->clone(packet));
		if (message->parse_header(message) == SUCCESS)
		{
			if (this->send_delay_type == 0 ||
				this->send_delay_type == message->get_exchange_type(message))
			{
				if ((message->get_request(message) && this->send_delay_request) ||
					(!message->get_request(message) && this->send_delay_response))
				{
					DBG1(DBG_NET, "using send delay: %dms", this->send_delay);
					usleep(this->send_delay * 1000);
				}
			}
		}
		message->destroy(message);
	}

	/* if neither source nor destination port is 500 we add a Non-ESP marker */
	if (dst->get_port(dst) != IKEV2_UDP_PORT &&
		src->get_port(src) != IKEV2_UDP_PORT)
	{
		chunk_t data, marker = chunk_from_chars(0x00, 0x00, 0x00, 0x00);

		data = chunk_cat("cc", marker, packet->get_data(packet));
		packet->set_data(packet, data);
	}

	send_no_marker(this, packet);
}
```

L101-L102 输出 `sending packet: from %#H to %#H (%zu bytes)`；L104-L123 在配置了发送延迟时克隆报文并解析头部，按延迟类型（0 表示任意交换类型）与请求或响应标志决定是否生效，命中时输出 `using send delay: %dms` 并 `usleep` 对应毫秒数。L125-L133 在源与目的端口都不是 500 时，在数据前拼接 4 个零字节的 Non-ESP marker；L135 最后调用不带 marker 的发送函数。

Non-ESP marker 的添加条件与接收端的剥离条件对称：只要两端端口都不是 500 就加 marker。这解释了为什么 NAT 穿越场景下报文长度会比预期多 4 字节；而发送延迟属于调试项，一旦在生产配置中出现，会改变报文时序并可能干扰时序类检测。

### 11. socket_manager.c：套接字缺失时的错误路径与取消安全

原文件 `src/libcharon/network/socket_manager.c` L58-95：
```c
METHOD(socket_manager_t, receiver, status_t,
	private_socket_manager_t *this, packet_t **packet)
{
	status_t status;
	this->lock->read_lock(this->lock);
	if (!this->socket)
	{
		DBG1(DBG_NET, "no socket implementation registered, receiving failed");
		this->lock->unlock(this->lock);
		return NOT_SUPPORTED;
	}
	/* receive is blocking and the thread can be canceled */
	thread_cleanup_push((thread_cleanup_t)this->lock->unlock, this->lock);
	status = this->socket->receive(this->socket, packet);
	thread_cleanup_pop(TRUE);
	return status;
}

METHOD(socket_manager_t, sender, status_t,
	private_socket_manager_t *this, packet_t *packet)
{
	status_t status;
	this->lock->read_lock(this->lock);
	if (!this->socket)
	{
		DBG1(DBG_NET, "no socket implementation registered, sending failed");
		this->lock->unlock(this->lock);
		return NOT_SUPPORTED;
	}
	status = this->socket->send(this->socket, packet);
	this->lock->unlock(this->lock);
	return status;
}

METHOD(socket_manager_t, get_port, uint16_t,
	private_socket_manager_t *this, bool nat_t)
{
	uint16_t port = 0;
```

L62-L68 的接收路径在读锁下检查套接字实现，缺失时输出 `no socket implementation registered, receiving failed` 并返回 `NOT_SUPPORTED`；L69-L77 用线程清理栈保证接收被取消时仍会解锁，注释说明接收是阻塞的且线程可被取消。L80-L90 的发送路径同样在缺失时输出 `no socket implementation registered, sending failed` 并返回 `NOT_SUPPORTED`，随后在解锁后返回发送状态。

两条错误文本把“未注册套接字实现”与“收发失败”区分开：前者是配置或插件问题，后者是运行期错误。接收路径的取消安全处理属于线程模型的实现细节，说明阻塞接收可以被取消而不会留下未释放的锁。

## 二、总线、日志与消息作业

### 12. bus.c：告警分发、重入保护与监听器自注销

原文件 `src/libcharon/bus/bus.c` L454-485：
```c
METHOD(bus_t, alert, void,
	private_bus_t *this, alert_t alert, ...)
{
	enumerator_t *enumerator;
	ike_sa_t *ike_sa;
	entry_t *entry;
	va_list args;
	bool keep;

	ike_sa = this->thread_sa->get(this->thread_sa);

	this->mutex->lock(this->mutex);
	enumerator = this->listeners->create_enumerator(this->listeners);
	while (enumerator->enumerate(enumerator, &entry))
	{
		if (entry->calling || !entry->listener->alert)
		{
			continue;
		}
		entry->calling++;
		va_start(args, alert);
		keep = entry->listener->alert(entry->listener, ike_sa, alert, args);
		va_end(args);
		entry->calling--;
		if (!keep)
		{
			unregister_listener(this, entry, enumerator);
		}
	}
	enumerator->destroy(enumerator);
	this->mutex->unlock(this->mutex);
}
```

L463 取当前线程关联的 IKE_SA；L465-L482 在互斥锁下遍历监听器，跳过正在被调用或没有告警方法的条目，递增调用计数后以可变参数调用监听器的告警回调，递减计数，若监听器返回“不保留”则当场注销；L483-L485 销毁枚举器并解锁。

所有 `ALERT_*` 事件都经由这条路径分发给监听器，文件日志与告警监听器都是它的消费者。调用计数提供重入保护，而监听器可以在回调中注销自己——这意味着监听器的生命周期由其自身返回值控制，审计告警链路时应确认监听器不会因返回假值而提前退出。

### 13. file_logger.c：日志文件的打开方式、权限与属主调整

原文件 `src/libcharon/bus/listeners/file_logger.c` L295-345：
```c
METHOD(file_logger_t, open_, void,
	private_file_logger_t *this, bool flush_line, bool append)
{
	FILE *file;

	if (streq(this->filename, "stderr"))
	{
		file = stderr;
	}
	else if (streq(this->filename, "stdout"))
	{
		file = stdout;
	}
	else
	{
		int fd, flags = O_WRONLY | O_CREAT | (append ? O_APPEND : O_TRUNC);

		fd = open(this->filename, flags, 0660);
		if (fd < 0)
		{
			DBG1(DBG_DMN, "opening file '%s' for logging failed: %s",
				 this->filename, strerror(errno));
			return;
		}
#ifdef HAVE_CHOWN
		if (lib->caps->check(lib->caps, CAP_CHOWN))
		{
			if (fchown(fd, lib->caps->get_uid(lib->caps),
					   lib->caps->get_gid(lib->caps)) != 0)
			{
				DBG1(DBG_DMN, "changing owner/group for '%s' failed: %s",
					 this->filename, strerror(errno));
			}
		}
		else
		{
			if (fchown(fd, -1, lib->caps->get_gid(lib->caps)) != 0)
			{
				DBG1(DBG_DMN, "changing group for '%s' failed: %s",
					 this->filename, strerror(errno));
			}
		}
#endif /* HAVE_CHOWN */
		file = fdopen(fd, append ? "a" : "w");
		if (!file)
		{
			DBG1(DBG_DMN, "opening file %s for logging failed: %s",
				 this->filename, strerror(errno));
			close(fd);
			return;
		}
```

L300-L307 对名为 `stderr` 或 `stdout` 的目标直接使用标准流；L310-L318 否则以只写、创建并按追加或截断标志打开文件，权限为 0660，失败输出 `opening file '%s' for logging failed: %s`。L319-L337 在具备 `CAP_CHOWN` 能力时把文件属主与属组改为配置的用户与组，否则只改属组，失败分别输出 `changing owner/group for '%s' failed: %s` 与 `changing group for '%s' failed: %s`；L338-L345 用追加或写入模式包装文件描述符，失败输出 `opening file %s for logging failed: %s` 并关闭描述符。

0660 的权限意味着日志文件默认可被同组读取，而属主调整依赖当前能力集合。若日志中包含敏感内容（参见密钥材料一节中 DBG4 级别的输出），同组可读就构成泄露面；检测方在核对日志留存策略时应同时检查文件权限与属主。

### 14. process_message_job.c：未加密 INFORMATIONAL 与 SA 检出

原文件 `src/libcharon/processing/jobs/process_message_job.c` L46-86：
```c
METHOD(job_t, execute, job_requeue_t,
	private_process_message_job_t *this)
{
	ike_sa_t *ike_sa;

#ifdef ME
	/* if this is an unencrypted INFORMATIONAL exchange it is likely a
	 * connectivity check. */
	if (this->message->get_exchange_type(this->message) == INFORMATIONAL &&
		this->message->get_first_payload_type(this->message) != PLV2_ENCRYPTED)
	{
		/* theoretically this could also be an error message
		 * see RFC 4306, section 1.5. */
		DBG1(DBG_NET, "received unencrypted informational: from %#H to %#H",
			 this->message->get_source(this->message),
			 this->message->get_destination(this->message));
		charon->connect_manager->process_check(charon->connect_manager, this->message);
		return JOB_REQUEUE_NONE;
	}
#endif /* ME */

	ike_sa = charon->ike_sa_manager->checkout_by_message(charon->ike_sa_manager,
														 this->message);
	if (ike_sa)
	{
		DBG1(DBG_NET, "received packet: from %#H to %#H (%zu bytes)",
			 this->message->get_source(this->message),
			 this->message->get_destination(this->message),
			 this->message->get_packet_data(this->message).len);
		if (ike_sa->process_message(ike_sa, this->message) == DESTROY_ME)
		{
			charon->ike_sa_manager->checkin_and_destroy(charon->ike_sa_manager,
														ike_sa);
		}
		else
		{
			charon->ike_sa_manager->checkin(charon->ike_sa_manager, ike_sa);
		}
	}
	return JOB_REQUEUE_NONE;
}
```

L51-L65 在 `ME` 宏定义下，若收到交换类型为 INFORMATIONAL 且首个负载不是加密负载的报文，则视为连通性检查（注释说明理论上也可能是错误消息，参见 RFC 4306 第 1.5 节），输出 `received unencrypted informational: from %#H to %#H`、交给连接管理器的 `process_check` 处理后直接返回。L67-L84 否则按消息检出 IKE_SA，输出 `received packet: from %#H to %#H (%zu bytes)`，若处理结果要求销毁则检入并销毁该 SA，否则仅检入；L85 返回不再排队。

未加密 INFORMATIONAL 被单独识别并转交连接管理器，这解释了为什么某些未经加密的通知不会进入常规的 IKE_SA 处理链。`DESTROY_ME` 是处理链中唯一会销毁 SA 的返回约定，检测方在追踪 SA 消失原因时应优先检查是哪一步返回了它。

## 三、凭据、证书与 EAP

### 15. auth_cfg.c：身份约束检查与宽松模式下的证书复核

原文件 `src/libstrongswan/credentials/auth_cfg.c` L1099-1149：
```c
			case AUTH_RULE_IDENTITY:
			case AUTH_RULE_EAP_IDENTITY:
			case AUTH_RULE_AAA_IDENTITY:
			case AUTH_RULE_XAUTH_IDENTITY:
			{
				identification_t *id1, *id2;

				id1 = (identification_t*)value;
				id2 = get(this, t1);
				if (!id2 || !id2->matches(id2, id1))
				{
					if (t1 == AUTH_RULE_IDENTITY &&
						constraints->get(constraints, AUTH_RULE_IDENTITY_LOOSE))
					{	/* also verify identity against subjectAltNames */
						certificate_t *cert;

						cert = get(this, AUTH_RULE_SUBJECT_CERT);
						if (cert && cert->has_subject(cert, id1))
						{
							break;
						}
						if (log_error)
						{
							DBG1(DBG_CFG, "constraint check failed: certificate"
								 " does not confirm identity '%Y' (%N)",
								 id1, id_type_names, id1->get_type(id1));
						}
						success = FALSE;
						break;
					}
					success = FALSE;
					if (!log_error)
					{
						break;
				    }
					if (id2)
					{
						DBG1(DBG_CFG, "constraint check failed: %sidentity '%Y'"
							 " (%N) required, not matched by '%Y' (%N)",
							 t1 == AUTH_RULE_IDENTITY ? "" : "EAP ",
							 id1, id_type_names, id1->get_type(id1),
							 id2, id_type_names, id2->get_type(id2));
					}
					else
					{
						DBG1(DBG_CFG, "constraint check failed: %sidentity '%Y'"
							 " (%N) required",
							 t1 == AUTH_RULE_IDENTITY ? "" : "EAP ",
							 id1, id_type_names, id1->get_type(id1));
					}
				}
```

L1099-L1108 对身份、EAP 身份、AAA 身份与 XAuth 身份四类规则取出期望值与实际值并调用 `matches`；L1110-L1128 在不匹配且规则为身份、同时约束中带有“宽松身份”选项时，改用主体证书的 `has_subject` 复核（注释说明这会同时针对 subjectAltNames 验证身份），命中则通过，否则在需要日志时输出 `constraint check failed: certificate does not confirm identity '%Y' (%N)`。L1129-L1149 在其它不匹配情形下判定失败，并按实际值是否存在输出 `constraint check failed: %sidentity '%Y' (%N) required, not matched by '%Y' (%N)` 或 `constraint check failed: %sidentity '%Y' (%N) required`（EAP 身份会带 `EAP ` 前缀）。

“宽松身份”选项把身份确认从“字符串相等”放宽为“证书主体或 SAN 包含该身份”，这在多域名与通配场景下更实用，但也扩大了可接受的身份集合。审计身份绑定强度时必须确认该选项是否启用，因为两种模式的失败日志文本不同，可以据此区分。

### 16. credential_manager.c：信任链最大长度常量

原文件 `src/libstrongswan/credentials/credential_manager.c` L30-47：
```c
/**
 * Maximum length of a certificate trust chain
 */
#define MAX_TRUST_PATH_LEN 7

typedef struct private_credential_manager_t private_credential_manager_t;

/**
 * private data of credential_manager
 */
struct private_credential_manager_t {

	/**
	 * public functions
	 */
	credential_manager_t public;

	/**
```

L30-L33 定义 `MAX_TRUST_PATH_LEN 7`，即证书信任链的最大长度；L35-L47 开始声明凭据管理器的私有结构。

这个常量决定了链验证的深度上限：超过 7 层会触发超限路径（见下一处节选）。它与归档 `NEWS` 中关于 CRL 处理的缺陷条目同属证书验证面，检测方在评估证书链异常时应把链深度纳入检查项。

### 17. credential_manager.c：信任链遍历的终止条件与超限钩子

原文件 `src/libstrongswan/credentials/credential_manager.c` L801-848：
```c
			else
			{
				DBG1(DBG_CFG, "no issuer certificate found for \"%Y\"",
					 current->get_subject(current));
				DBG1(DBG_CFG, "  issuer is \"%Y\"",
					 current->get_issuer(current));
				call_hook(this, CRED_HOOK_NO_ISSUER, current);
				if (trusted)
				{
					if (!check_lifetime(this, current,
										current != subject ? "issuer" : "subject",
										pathlen, FALSE, auth))
					{
						trusted = FALSE;
						break;
					}
					DBG1(DBG_CFG, "  reached end of incomplete trust chain for "
						 "trusted certificate \"%Y\"",
						 subject->get_subject(subject));
				}
				break;
			}
		}
		if (!check_certificate(this, current, issuer, pathlen, is_anchor, auth))
		{
			trusted = FALSE;
			issuer->destroy(issuer);
			break;
		}
		if (issuer)
		{
			get_key_strength(issuer, auth);
		}
		current->destroy(current);
		current = issuer;
		if (is_anchor)
		{
			DBG1(DBG_CFG, "  reached self-signed root ca with a "
				 "path length of %d", pathlen);
			break;
		}
	}
	current->destroy(current);
	if (pathlen > MAX_TRUST_PATH_LEN)
	{
		DBG1(DBG_CFG, "maximum path length of %d exceeded", MAX_TRUST_PATH_LEN);
		call_hook(this, CRED_HOOK_EXCEEDED_PATH_LEN, subject);
	}
```

L803-L807 在找不到签发者时输出 `no issuer certificate found for "%Y"` 与 `  issuer is "%Y"`，并调用 `CRED_HOOK_NO_ISSUER` 钩子；L808-L821 若当前证书受信则检查有效期，随后输出 `  reached end of incomplete trust chain for trusted certificate "%Y"` 并结束遍历。L824-L841 逐层校验证书，失败则判定不受信并中断，成功后记录签发者密钥强度、上移到签发者，若到达自签名根 CA 则输出 `  reached self-signed root ca with a path length of %d`。L844-L848 在路径长度超过 `MAX_TRUST_PATH_LEN` 时输出 `maximum path length of %d exceeded` 并调用 `CRED_HOOK_EXCEEDED_PATH_LEN` 钩子。

链遍历有三种正常终止：到达自签名根、到达受信但不完整的链、以及找不到签发者；超限则单独告警。钩子机制意味着外部插件可以在这些时刻介入，检测方若依赖链验证结论，应确认相关钩子是否被注册以及它们的判定是否会改变结果。

### 18. certificate.h：证书类型与验证结果枚举

原文件 `src/libstrongswan/credentials/certificates/certificate.h` L38-82：
```c
enum certificate_type_t {
	/** just any certificate */
	CERT_ANY,
	/** X.509 certificate */
	CERT_X509,
	/** X.509 certificate revocation list */
	CERT_X509_CRL,
	/** X.509 online certificate status protocol request */
	CERT_X509_OCSP_REQUEST,
	/** X.509 online certificate status protocol response */
	CERT_X509_OCSP_RESPONSE,
	/** X.509 attribute certificate */
	CERT_X509_AC,
	/** trusted, preinstalled public key */
	CERT_TRUSTED_PUBKEY,
	/** PKCS#10 certificate request */
	CERT_PKCS10_REQUEST,
	/** PGP certificate */
	CERT_GPG,
};

/**
 * Enum names for certificate_type_t
 */
extern enum_name_t *certificate_type_names;

/**
 * Result of a certificate validation.
 *
 * Order of values is relevant, sorted from good to bad.
 */
enum cert_validation_t {
	/** certificate has been validated successfully */
	VALIDATION_GOOD = 0,
	/** validation has been skipped due to missing validation information */
	VALIDATION_SKIPPED,
	/** certificate has been validated, but check based on stale information */
	VALIDATION_STALE,
	/** validation failed due to a processing error */
	VALIDATION_FAILED,
	/** certificate is on hold (i.e. temporary revocation) */
	VALIDATION_ON_HOLD,
	/** certificate has been revoked */
	VALIDATION_REVOKED,
};
```

L38-L57 定义证书类型：任意证书、X.509 证书、X.509 CRL、OCSP 请求与响应、X.509 属性证书、受信任的预置公钥、PKCS#10 请求与 PGP 证书。L66-L82 定义验证结果枚举，并在注释中明确“值的顺序有意义，从好到坏排列”：成功、因缺少验证信息而跳过、基于过期信息验证、处理错误失败、暂缓（临时吊销）与已吊销。

验证结果的顺序语义意味着实现或插件可以按数值比较严重程度，因此把“跳过”与“基于过期信息”排在“失败”之前是有意设计：它们表示验证未完成而不是验证失败。检测方在解读证书状态时应区分这两类，避免把“缺少 CRL 或 OCSP 信息”误判为证书被拒。

### 19. x509.h：X.509 标志位、IKE 合规标志与约束类型

原文件 `src/libstrongswan/credentials/certificates/x509.h` L28-85：
```c
/* constraints are currently restricted to the range 0..127 */
#define X509_NO_CONSTRAINT	255

typedef struct x509_t x509_t;
typedef struct x509_cert_policy_t x509_cert_policy_t;
typedef struct x509_policy_mapping_t x509_policy_mapping_t;
typedef struct x509_cdp_t x509_cdp_t;
typedef enum x509_flag_t x509_flag_t;
typedef enum x509_constraint_t x509_constraint_t;

/**
 * X.509 certificate flags.
 */
enum x509_flag_t {
	/** cert has no constraints */
	X509_NONE =	               0,
	/** cert has CA constraint */
	X509_CA =                 (1<<0),
	/** cert has AA constraint */
	X509_AA =                 (1<<1),
	/** cert has OCSP signer constraint */
	X509_OCSP_SIGNER =        (1<<2),
    /** cert has either CA, AA or OCSP constraint */
	X509_ANY = X509_CA | X509_AA | X509_OCSP_SIGNER,
	/** cert has serverAuth key usage */
	X509_SERVER_AUTH =        (1<<3),
	/** cert has clientAuth key usage */
	X509_CLIENT_AUTH =        (1<<4),
	/** cert is self-signed */
	X509_SELF_SIGNED =        (1<<5),
	/** cert has an ipAddrBlocks extension */
	X509_IP_ADDR_BLOCKS =     (1<<6),
	/** cert has CRL sign key usage */
	X509_CRL_SIGN =           (1<<7),
	/** cert has iKEIntermediate key usage */
	X509_IKE_INTERMEDIATE =   (1<<8),
	/** cert has Microsoft Smartcard Logon usage */
	X509_MS_SMARTCARD_LOGON = (1<<9),
	/** cert either lacks keyUsage bits, or includes either digitalSignature
	 *  or nonRepudiation as per RFC 4945, section 5.1.3.2. */
	X509_IKE_COMPLIANT =      (1<<10),
};

extern enum_name_t *x509_flag_names;

/**
 * Different numerical X.509 constraints.
 */
enum x509_constraint_t {
	/** pathLenConstraint basicConstraints */
	X509_PATH_LEN,
	/** inhibitPolicyMapping policyConstraint */
	X509_INHIBIT_POLICY_MAPPING,
	/** requireExplicitPolicy policyConstraint */
	X509_REQUIRE_EXPLICIT_POLICY,
	/** inhibitAnyPolicy constraint */
	X509_INHIBIT_ANY_POLICY,
};
```

L28-L29 说明约束当前限制在 0 到 127，`X509_NO_CONSTRAINT` 取 255。L41-L69 定义标志位：无约束、CA、属性权威、OCSP 签名者、三者任一、serverAuth、clientAuth、自签名、含 ipAddrBlocks 扩展、CRL 签名、iKEIntermediate、微软智能卡登录，以及 `X509_IKE_COMPLIANT`——注释说明该标志表示证书缺少 keyUsage 位或包含 digitalSignature 或 nonRepudiation，符合 RFC 4945 第 5.1.3.2 节。L76-L85 定义四类数值约束：路径长度、禁止策略映射、要求显式策略、禁止任意策略。

`X509_IKE_COMPLIANT` 正是公钥认证器在 `is_compliant_cert` 中检查的标志，两处形成呼应：证书侧设置标志、认证侧依据标志放行或拒绝。约束被限制在 0 到 127 并以 255 表示“无约束”，说明路径长度等约束值有明确的取值范围。

### 20. signature_params.c：后量子签名上下文的长度上限与前缀编码

原文件 `src/libstrongswan/credentials/keys/signature_params.c` L412-447：
```c
/**
 * Maximum length of the context string.
 */
#define PQC_MAX_CTX_LEN  255

/*
 * Described in header
 */
bool pqc_params_create(pqc_params_t *p_in, pqc_params_t *p_out)
{
	*p_out = (pqc_params_t){};

	if (!p_in)
	{
		p_out->pre_ctx = chunk_alloc(1);
		p_out->pre_ctx.ptr[0] = 0x00;
	}
	else
	{
		p_out->deterministic = p_in->deterministic;

		if (p_in->ctx.len > PQC_MAX_CTX_LEN)
		{
			DBG1(DBG_LIB, "error: context length of PQC signature is %zu "
				 "bytes, larger than the maximum of %u bytes", p_in->ctx.len,
				 PQC_MAX_CTX_LEN);
			return FALSE;
		}
		p_out->pre_ctx = chunk_alloc(p_in->ctx.len + 1);
		p_out->pre_ctx.ptr[0] = (uint8_t)p_in->ctx.len;
		memcpy(p_out->pre_ctx.ptr + 1, p_in->ctx.ptr, p_in->ctx.len);
	}
	p_out->ctx = chunk_skip(p_out->pre_ctx, 1);

	return TRUE;
}
```

L415 定义 `PQC_MAX_CTX_LEN 255`，即上下文串的最大长度；L420-L428 在输入参数为空时预置一个首字节为 0 的上下文块；L429-L443 否则继承确定性标志，并在上下文长度超过上限时输出 `error: context length of PQC signature is %zu bytes, larger than the maximum of %u bytes` 后返回失败，通过时分配“长度加一”字节、首字节写入长度、再拷贝上下文；L444-L447 让上下文指针跳过首字节。

这段实现给出后量子签名参数的两条硬边界：上下文最长 255 字节，且实际编码在上下文前加一个长度字节。长度前缀意味着上下文长度本身参与签名输入，检测方在分析后量子签名的互操作问题时，应把长度前缀的编码方式视为协议细节而不是实现偶然。

### 21. eap_method.h：EAP 方法接口与 AUTH 负载的防中间人作用

原文件 `src/libcharon/sa/eap/eap_method.h` L37-92：
```c
enum eap_role_t {
	EAP_SERVER,
	EAP_PEER,
};
/**
 * enum names for eap_role_t.
 */
extern enum_name_t *eap_role_names;

/**
 * Interface of an EAP method for server and client side.
 *
 * An EAP method initiates an EAP exchange and processes requests and
 * responses. An EAP method may need multiple exchanges before succeeding, and
 * the eap_authentication may use multiple EAP methods to authenticate a peer.
 * To accomplish these requirements, all EAP methods have their own
 * implementation while the eap_authenticator uses one or more of these
 * EAP methods. Sending of EAP(SUCCESS/FAILURE) message is not the job
 * of the method, the eap_authenticator does this.
 * An EAP method may establish a MSK, this is used the complete the
 * authentication. Even if a mutual EAP method is used, the traditional
 * AUTH payloads are required. Only these include the nonces and messages from
 * ike_sa_init and therefore prevent man in the middle attacks.
 * The EAP method must use an initial EAP identifier value != 0, as a preceding
 * EAP-Identity exchange always uses identifier 0.
 */
struct eap_method_t {

	/**
	 * Initiate the EAP exchange.
	 *
	 * initiate() is only usable for server implementations, as clients only
	 * reply to server requests.
	 * A eap_payload is created in "out" if result is NEED_MORE.
	 *
	 * @param out		eap_payload to send to the client
	 * @return
	 * 					- NEED_MORE, if an other exchange is required
	 * 					- FAILED, if unable to create eap request payload
	 */
	status_t (*initiate) (eap_method_t *this, eap_payload_t **out);

	/**
	 * Process a received EAP message.
	 *
	 * A eap_payload is created in "out" if result is NEED_MORE.
	 *
	 * @param in		eap_payload response received
	 * @param out		created eap_payload to send
	 * @return
	 * 					- NEED_MORE, if an other exchange is required
	 * 					- FAILED, if EAP method failed
	 * 					- SUCCESS, if EAP method succeeded
	 */
	status_t (*process) (eap_method_t *this, eap_payload_t *in,
						 eap_payload_t **out);
```

L37-L44 定义 EAP 角色（服务端与对端）；L46-L62 的接口注释说明：EAP 方法发起交换并处理请求与响应，可能需要多次交换，认证过程可能组合多个方法；发送 EAP 成功或失败消息不是方法的责任而由认证器负责；方法可能建立 MSK 用于完成认证；即使使用互 EAP 方法，传统的 AUTH 负载仍然必需，因为只有它们包含 nonce 与 IKE_SA_INIT 消息，从而防止中间人攻击；方法必须使用非 0 的初始 EAP 标识符，因为前置的 EAP-Identity 交换总是使用 0。L63-L92 给出 `initiate`（仅服务端可用，返回是否需要更多交换或失败）与 `process`（返回需要更多、失败或成功）两个方法。

这段注释是全专题中关于 EAP 信任边界最直接的表述：AUTH 负载之所以不可省略，是因为它绑定了 nonce 与初始交换内容。归档 `NEWS` 中关于缺少 AUTH 负载的 IKE_AUTH 响应可能导致口令泄露的条目，正是这一防线的实现细节问题；检测方在评估 EAP 部署时应把“AUTH 负载是否始终存在”作为核心检查项。

## 四、提案与密钥交换

### 22. proposal.c：提案的强制项检查与隐式 PRF 推导

原文件 `src/libstrongswan/crypto/proposal/proposal.c` L706-780：
```c
static bool check_proposal(private_proposal_t *this)
{
	enumerator_t *e;
	entry_t *entry;
	uint16_t alg, ks;
	bool all_aead = TRUE, any_aead = FALSE, any_enc = FALSE;
	int i;

	if (this->protocol == PROTO_IKE)
	{
		if (!get_algorithm(this, PSEUDO_RANDOM_FUNCTION, NULL, NULL))
		{	/* No explicit PRF found. We assume the same algorithm as used
			 * for integrity checking. */
			e = create_enumerator(this, INTEGRITY_ALGORITHM);
			while (e->enumerate(e, &alg, &ks))
			{
				for (i = 0; i < countof(integ_prf_map); i++)
				{
					if (alg == integ_prf_map[i].integ)
					{
						add_algorithm(this, PSEUDO_RANDOM_FUNCTION,
									  integ_prf_map[i].prf, 0);
						break;
					}
				}
			}
			e->destroy(e);
		}
		if (!get_algorithm(this, PSEUDO_RANDOM_FUNCTION, NULL, NULL))
		{
			DBG1(DBG_CFG, "a PRF algorithm is mandatory in IKE proposals");
			return FALSE;
		}
		/* remove KE_NONE from IKE proposal */
		e = array_create_enumerator(this->transforms);
		while (e->enumerate(e, &entry))
		{
			if (entry->type == KEY_EXCHANGE_METHOD && !entry->alg)
			{
				array_remove_at(this->transforms, e);
			}
		}
		e->destroy(e);
		if (!get_algorithm(this, KEY_EXCHANGE_METHOD, NULL, NULL))
		{
			DBG1(DBG_CFG, "a DH group is mandatory in IKE proposals");
			return FALSE;
		}
	}
	else
	{	/* remove PRFs from ESP/AH proposals */
		remove_transform(this, PSEUDO_RANDOM_FUNCTION);
	}

	if (this->protocol == PROTO_IKE || this->protocol == PROTO_ESP)
	{
		e = create_enumerator(this, ENCRYPTION_ALGORITHM);
		while (e->enumerate(e, &alg, &ks))
		{
			any_enc = TRUE;
			if (encryption_algorithm_is_aead(alg))
			{
				any_aead = TRUE;
				continue;
			}
			all_aead = FALSE;
		}
		e->destroy(e);

		if (!any_enc)
		{
			DBG1(DBG_CFG, "an encryption algorithm is mandatory in %N proposals",
				 protocol_id_names, this->protocol);
			return FALSE;
		}
```

L714-L733 对 IKE 提案在没有显式 PRF 时，按完整性算法查映射表推导 PRF；L734-L738 若仍没有 PRF 则输出 `a PRF algorithm is mandatory in IKE proposals` 并返回失败；L739-L748 移除 IKE 提案中算法号为 0 的密钥交换项；L749-L753 若没有 DH 组则输出 `a DH group is mandatory in IKE proposals` 并返回失败。L755-L758 对非 IKE 提案移除 PRF；L760-L780 对 IKE 与 ESP 提案遍历加密算法，统计是否存在加密算法与是否全部为 AEAD，若完全没有加密算法则输出 `an encryption algorithm is mandatory in %N proposals` 并返回失败。

这组检查决定了“什么样的提案字符串会被接受”：IKE 提案必须有 PRF 与 DH 组，IKE 与 ESP 提案必须有加密算法，而 PRF 可以由完整性算法隐式推导。检测方在审计提案配置时，应注意隐式推导的 PRF 可能与显式配置的意图不同，同时 AEAD 与非 AEAD 混用会触发后续的组合校验（本节选未覆盖其后半部分）。

### 23. proposal.h：协议号、提案选择标志与算法优先级语义

原文件 `src/libstrongswan/crypto/proposal/proposal.h` L30-90：
```c

#include <library.h>
#include <utils/identification.h>
#include <collections/linked_list.h>
#include <networking/host.h>
#include <crypto/transform.h>
#include <crypto/crypters/crypter.h>
#include <crypto/signers/signer.h>
#include <crypto/key_exchange.h>

/**
 * Protocol ID of a proposal.
 */
enum protocol_id_t {
	PROTO_NONE = 0,
	PROTO_IKE = 1,
	PROTO_AH = 2,
	PROTO_ESP = 3,
	PROTO_IPCOMP = 4, /* IKEv1 only */
};

/**
 * enum names for protocol_id_t
 */
extern enum_name_t *protocol_id_names;

/**
 * lower case enum names for protocol_id_t
 */
extern enum_name_t *protocol_id_lower_names;

/**
 * Flags for selecting proposals.
 */
enum proposal_selection_flag_t {
	/** Whether to prefer configured (default) or supplied proposals. */
	PROPOSAL_PREFER_SUPPLIED = (1<<0),
	/** Whether to skip and ignore algorithms from a private range. */
	PROPOSAL_SKIP_PRIVATE = (1<<1),
	/** Whether to skip and ignore key exchange methods. */
	PROPOSAL_SKIP_KE = (1<<2),
};

/**
 * Stores a set of algorithms used for an SA.
 *
 * A proposal stores algorithms for a specific protocol.
 * Proposals with multiple protocols are not supported, as that's not specified
 * in RFC 7296 anymore.
 */
struct proposal_t {

	/**
	 * Add an algorithm to the proposal.
	 *
	 * The algorithms are stored by priority, first added is the most preferred.
	 * Key size is only needed for encryption algorithms with variable key
	 * size (such as AES). Must be set to zero if the key size is not specified.
	 *
	 * @param type			kind of algorithm
	 * @param alg			identifier for algorithm
```

L43-L49 定义协议号：`PROTO_NONE 0`、`PROTO_IKE 1`、`PROTO_AH 2`、`PROTO_ESP 3`、`PROTO_IPCOMP 4`（仅 IKEv1）。L64-L71 定义提案选择标志：优先使用对端提供的提案、跳过并忽略私有区间的算法、跳过并忽略密钥交换方法。L76-L90 的结构注释说明：提案按优先级存储算法，先加入的最优先；密钥长度只对可变长度加密算法（如 AES）需要，未指定时必须为 0；不支持包含多个协议的提案，因为 RFC 7296 已不再规定。

协议号就是报文字段中的数值，可直接用于网络侧判读。选择标志中的“跳过私有算法”与 IKE_AUTH 阶段的 `accept_private_algs` 设置共同决定私有算法是否可能被接受；而“先加入的最优先”意味着提案字符串的书写顺序直接影响协商结果，审计时应把顺序视为配置语义的一部分。

### 24. key_exchange.c：DH 公钥值长度校验的默认拒绝

原文件 `src/libstrongswan/crypto/key_exchange.c` L700-715：
```c
		case MODP_NULL:
		case MODP_CUSTOM:
			valid = TRUE;
			break;
		case KE_NONE:
			/* fail */
			break;
		/* compile-warn unhandled methods, fail verification */
	}
	if (!valid)
	{
		DBG1(DBG_ENC, "invalid DH public value size (%zu bytes) for %N",
			 value.len, key_exchange_method_names, ke);
	}
	return valid;
}
```

L700-L708 表明只有 `MODP_NULL` 与 `MODP_CUSTOM` 在该分支被视为有效，`KE_NONE` 明确失败，未处理的方法同样失败，注释说明这会触发编译期告警但验证按失败处理；L709-L714 在无效时输出 `invalid DH public value size (%zu bytes) for %N` 并返回无效。

这条路径体现的是“默认拒绝”原则：没有显式列入有效集合的密钥交换方法一律判为无效，且校验对象是公钥值长度而不是内容。检测方在分析握手失败时，可以把这条日志作为“DH 公钥长度与协商方法不匹配”的直接证据。
