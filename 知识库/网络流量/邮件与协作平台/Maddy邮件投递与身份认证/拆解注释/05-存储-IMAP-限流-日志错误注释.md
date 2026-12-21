# 拆解注释 05：存储、IMAP、限流、日志与错误、TLS 及 PROXY protocol

固定上游：`https://github.com/foxcpp/maddy`，标签 `v0.9.8`，提交 `7dce54f161a6048c53399dc34cc1825242ef58b3`，许可 GPL-3.0（根目录 `COPYING`），取得日期 2026-12-21。以下节选均为该提交原文逐行摘录，行号与该提交一致。

本篇覆盖入站判定之后的落地与基础设施：`storage.imapsql` 的账号映射与投递落盘、`endpoint.imap` 的认证与 TLS 暴露、`imap_filter.command` 外部过滤命令、收发两侧共用的限流器、结构化日志与错误分类、服务端/客户端 TLS 默认参数与证书热加载/ACME、PROXY protocol 信任边界。

## 1. storage.imapsql 配置：存储驱动、大小限制与默认邮箱

原文件 `internal/storage/imapsql/imapsql.go` L127-171：

```go
	opts := &imapsql.Opts{}
	cfg.String("driver", false, false, store.driver, &driver)
	cfg.StringList("dsn", false, false, store.dsn, &dsn)
	cfg.Callback("fsstore", func(m *config.Map, node config.Node) error {
		store.log.Msg("'fsstore' directive is deprecated, use 'msg_store fs' instead")
		return modconfig.ModuleFromNode("storage.blob", append([]string{"fs"}, node.Args...),
			node, m.Globals, &blobStore)
	})
	cfg.Custom("msg_store", false, false, func() (interface{}, error) {
		var store module.BlobStore
		err := modconfig.ModuleFromNode("storage.blob", []string{"fs", "messages"},
			config.Node{}, nil, &store)
		return store, err
	}, func(m *config.Map, node config.Node) (interface{}, error) {
		var store module.BlobStore
		err := modconfig.ModuleFromNode("storage.blob", node.Args,
			node, m.Globals, &store)
		return store, err
	}, &blobStore)
	cfg.StringList("compression", false, false, []string{"off"}, &compression)
	cfg.DataSize("appendlimit", false, false, 32*1024*1024, &appendlimitVal)
	cfg.Bool("debug", true, false, &store.log.Debug)
	cfg.Int("sqlite3_cache_size", false, false, 0, &opts.CacheSize)
	cfg.Int("sqlite3_busy_timeout", false, false, 5000, &opts.BusyTimeout)
	cfg.Bool("disable_recent", false, true, &opts.DisableRecent)
	cfg.String("junk_mailbox", false, false, "Junk", &store.junkMbox)
	cfg.Custom("imap_filter", false, false, func() (interface{}, error) {
		return nil, nil
	}, func(m *config.Map, node config.Node) (interface{}, error) {
		var filter module.IMAPFilter
		err := modconfig.GroupFromNode("imap_filters", node.Args, node, m.Globals, &filter)
		return filter, err
	}, &store.filters)
	cfg.Custom("auth_map", false, false, func() (interface{}, error) {
		return nil, nil
	}, modconfig.TableDirective, &store.authMap)
	cfg.String("auth_normalize", false, false, "auto", &authNormalize)
	cfg.Custom("delivery_map", false, false, func() (interface{}, error) {
		return nil, nil
	}, modconfig.TableDirective, &store.deliveryMap)
	cfg.String("delivery_normalize", false, false, "precis_casefold_email", &deliveryNormalize)

	if _, err := cfg.Process(); err != nil {
		return err
	}
```

- 驱动与 DSN 可来自内联参数或 `driver`/`dsn` 指令，两者均为必需；`fsstore` 已弃用，改用 `msg_store`（默认 `fs messages`，相对路径由状态目录解析，即状态目录下的 `messages`）。
- `compression` 默认 `off`（支持 `zstd`/`lz4` 及压缩级别）；`appendlimit` 默认 32 MiB；`sqlite3_cache_size` 默认 0，`sqlite3_busy_timeout` 默认 5000。上游 `docs/reference/storage/imapsql.md` 写的是 `sqlite_cache_size`/`sqlite_busy_timeout` 且默认 5000000，与实际指令名和默认值不一致。
- `disable_recent` 默认开启；`junk_mailbox` 默认 `Junk`（隔离邮件投递目标）；`imap_filter` 可挂载过滤模块组。
- `auth_map` 在 storage 层已弃用（建议改用 IMAP 端点 `storage_map`），`delivery_map` 与 `delivery_normalize` 默认 `precis_casefold_email`，决定收件人如何映射为本地账号。
- 后续校验逻辑（未节选）：SQLite 驱动可用性检查、驱动名映射、`delivery_map` 映射失败时返回 `userDoesNotExist`、`appendlimit` 超 32 位整数报错、压缩参数校验与最终注册。

## 2. 投递错误包装：用户不存在与可重试冲突

原文件 `internal/storage/imapsql/delivery.go` L53-75：

```go
func userDoesNotExist(actual error) error {
	return &exterrors.SMTPError{
		Code:         501,
		EnhancedCode: exterrors.EnhancedCode{5, 1, 1},
		Message:      "User does not exist",
		TargetName:   "imapsql",
		Err:          actual,
	}
}

func (d *delivery) wrapErr(err error) error {
	var serializationError imapsql.SerializationError
	if errors.Is(err, imapsql.ErrDeliveryInterrupted) || errors.As(err, &serializationError) {
		return &exterrors.SMTPError{
			Code:         453,
			EnhancedCode: exterrors.EnhancedCode{4, 3, 2},
			Message:      "Internal server error, try again later",
			TargetName:   "imapsql",
			Err:          err,
		}
	}
	return err
}
```

- `userDoesNotExist` 返回 501 5.1.1 `User does not exist`，目标名 `imapsql`，并把底层错误放在 `Err` 中。
- `wrapErr` 把投递中断（`ErrDeliveryInterrupted`）或序列化错误映射为 453 4.3.2 `Internal server error, try again later`；其余错误原样返回。
- 对上游 SMTP 客户端而言，收件人映射失败属于永久失败（5xx），而存储并发/序列化冲突是临时失败（4xx），会触发重试。审计投递失败时需区分这两类响应。

## 3. 本地投递：Delivered-To、Return-Path、过滤与隔离邮箱

原文件 `internal/storage/imapsql/delivery.go` L77-133：

```go
func (d *delivery) AddRcpt(ctx context.Context, rcptTo string, _ smtp.RcptOptions) error {
	defer trace.StartRegion(ctx, "sql/AddRcpt").End()

	accountName, err := d.store.deliveryNormalize(ctx, rcptTo)
	if err != nil {
		return userDoesNotExist(err)
	}

	if _, ok := d.addedRcpts[accountName]; ok {
		return nil
	}

	// This header is added to the message only for that recipient.
	// go-imap-sql does certain optimizations to store the message
	// with small amount of per-recipient data in a efficient way.
	userHeader := textproto.Header{}
	userHeader.Add("Delivered-To", accountName)

	if err := d.d.AddRcpt(accountName, userHeader); err != nil {
		if errors.Is(err, imapsql.ErrUserDoesntExists) || errors.Is(err, backend.ErrNoSuchMailbox) {
			return userDoesNotExist(err)
		}
		return d.wrapErr(err)
	}

	d.addedRcpts[accountName] = addedRcpt{
		rcptTo: rcptTo,
	}
	return nil
}

func (d *delivery) Body(ctx context.Context, header textproto.Header, body buffer.Buffer) error {
	defer trace.StartRegion(ctx, "sql/Body").End()

	if !d.msgMeta.Quarantine && d.store.filters != nil {
		for rcpt, rcptData := range d.addedRcpts {
			folder, flags, err := d.store.filters.IMAPFilter(rcpt, rcptData.rcptTo, d.msgMeta, header, body)
			if err != nil {
				d.store.log.Error("IMAPFilter failed", err, "rcpt", rcpt)
				continue
			}
			d.d.UserMailbox(rcpt, folder, flags)
		}
	}

	if d.msgMeta.Quarantine {
		if err := d.d.SpecialMailbox(imap.JunkAttr, d.store.junkMbox); err != nil {
			return d.wrapErr(err)
		}
	}

	header = header.Copy()
	header.Add("Return-Path", "<"+target.SanitizeForHeader(d.mailFrom)+">")
	err := d.d.BodyParsed(header, body.Len(), body)

	return d.wrapErr(err)
}
```

- `AddRcpt` 先按 `deliveryNormalize` 规范化/映射收件人，失败返回“用户不存在”；同一账号重复 RCPT 会去重。
- 每个收件人会被附加仅对其可见的 `Delivered-To` 头；账号或邮箱不存在时返回 `userDoesNotExist`，其他错误交给 `wrapErr`。
- `Body` 阶段：若消息未被隔离且配置了过滤器，逐收件人调用 `IMAPFilter`，按其返回的 folder/flags 为该收件人设置投递邮箱；过滤执行错误只记日志并继续。
- 若 `msgMeta.Quarantine` 为真，消息投递到 `junk_mailbox` 配置的隔离邮箱（默认 `Junk`）。
- 最终复制头部并添加 `Return-Path: <发件人>`（发件人先经 `SanitizeForHeader` 去除换行符），再调用 `BodyParsed` 写入存储；`Abort`/`Commit` 包装为对应错误。

## 4. endpoint.imap 配置：TLS、不安全认证与默认静默 I/O 错误

原文件 `internal/endpoint/imap/imap.go` L86-163：

```go
func (endp *Endpoint) Configure(_ []string, cfg *config.Map) error {
	var (
		insecureAuth bool
		ioDebug      bool
		ioErrors     bool
	)

	cfg.Callback("auth", func(m *config.Map, node config.Node) error {
		return endp.saslAuth.AddProvider(m, node)
	})
	cfg.Bool("sasl_login", false, false, &endp.saslAuth.EnableLogin)
	cfg.Custom("storage", false, true, nil, modconfig.StorageDirective, &endp.Store)
	cfg.Custom("tls", true, true, nil, tls2.TLSDirective, &endp.tlsConfig)
	cfg.Custom("proxy_protocol", false, false, nil, proxy_protocol.ProxyProtocolDirective, &endp.proxyProtocol)
	cfg.Bool("insecure_auth", false, false, &insecureAuth)
	cfg.Bool("io_debug", false, false, &ioDebug)
	cfg.Bool("io_errors", false, false, &ioErrors)
	cfg.Bool("debug", true, false, &endp.log.Debug)
	config.EnumMapped(cfg, "storage_map_normalize", false, false, authz.NormalizeFuncs, authz.NormalizeAuto,
		&endp.storageNormalize)
	modconfig.Table(cfg, "storage_map", false, false, nil, &endp.storageMap)
	config.EnumMapped(cfg, "auth_map_normalize", true, false, authz.NormalizeFuncs, authz.NormalizeAuto,
		&endp.saslAuth.AuthNormalize)
	modconfig.Table(cfg, "auth_map", true, false, nil, &endp.saslAuth.AuthMap)
	if _, err := cfg.Process(); err != nil {
		return err
	}

	endp.saslAuth.Log.Debug = endp.log.Debug

	addresses := make([]config.Endpoint, 0, len(endp.addrs))
	for _, addr := range endp.addrs {
		saddr, err := config.ParseEndpoint(addr)
		if err != nil {
			return fmt.Errorf("imap: invalid address: %s", addr)
		}
		if saddr.IsTLS() && endp.tlsConfig == nil {
			return errors.New("imap: can't bind on IMAPS endpoint without TLS configuration")
		}
		addresses = append(addresses, saddr)
	}
	endp.endpoints = addresses

	endp.serv = imapserver.New(endp)
	endp.serv.AllowInsecureAuth = insecureAuth
	endp.serv.TLSConfig = endp.tlsConfig
	if ioErrors {
		endp.serv.ErrorLog = endp.log
	} else {
		endp.serv.ErrorLog = &log.NopLogger
	}
	if ioDebug {
		endp.serv.Debug = endp.log.DebugWriter()
		endp.log.Println("I/O debugging is on! It may leak passwords in logs, be careful!")
	}

	if err := endp.enableExtensions(); err != nil {
		return err
	}

	for _, mech := range endp.saslAuth.SASLMechanisms() {
		endp.serv.EnableAuth(mech, func(c imapserver.Conn) sasl.Server {
			return endp.saslAuth.CreateSASL(mech, c.Info().RemoteAddr, func(identity string, data auth.ContextData) error {
				return endp.openAccount(c, identity)
			})
		})
	}

	if endp.serv.AllowInsecureAuth {
		endp.log.Println("authentication over unencrypted connections is allowed, this is insecure configuration and should be used only for testing!")
	}
	if endp.serv.TLSConfig == nil {
		endp.log.Println("TLS is disabled, this is insecure configuration and should be used only for testing!")
		endp.serv.AllowInsecureAuth = true
	}

	return nil
}
```

- `storage` 与 `tls` 均为必需指令；支持 `proxy_protocol`、`insecure_auth`、`io_debug`、`io_errors`、`sasl_login`、`storage_map*`、`auth_map*` 及多个 `auth` 提供者。
- 绑定 TLS 端点却没有 TLS 配置会直接报错；`io_errors` 默认关闭，此时 IMAP 服务器错误日志指向 `NopLogger`（静默丢弃），仅当显式开启才写日志；`io_debug` 会打印可能泄漏密码的告警。
- 为每个 SASL 机制注册回调：认证成功后调用 `openAccount` 打开存储账号；`openAccount`/`Login` 再经 `usernameForStorage` 做 `storage_normalize` 与 `storage_map` 映射，认证失败日志含 `username` 与 `src_ip`（`Login` 另有 `authentication failed due to an internal error` 分支）。
- 最后两段告警：允许不安全认证会提示“仅测试可用”；若 `TLSConfig` 为空则打印“TLS is disabled”并强制 `AllowInsecureAuth = true`。也就是说未配置 TLS 的 IMAP 明文端口允许明文登录，配置审查应优先检查 `tls` 是否存在。

## 5. imap_filter.command：外部命令占位符展开

原文件 `internal/imap_filter/command/command.go` L93-172：

```go
func (c *Check) Configure(inlineArgs []string, cfg *config.Map) error {
	if len(inlineArgs) == 0 {
		return errors.New("command: at least one argument is required (command name)")
	}

	c.cmd = inlineArgs[0]
	c.cmdArgs = inlineArgs[1:]

	// Check whether the inline argument command is usable.
	if _, err := exec.LookPath(c.cmd); err != nil {
		return fmt.Errorf("command: %w", err)
	}

	cfg.Duration("timeout", false, false, time.Minute, &c.timeout)
	cfg.Duration("interrupt_timeout", false, false, time.Minute, &c.interruptTimeout)

	_, err := cfg.Process()
	return err
}

func (c *Check) expandCommand(msgMeta *module.MsgMetadata, accountName string, rcptTo string, hdr textproto.Header) (string, []string) {
	expArgs := make([]string, len(c.cmdArgs))

	for i, arg := range c.cmdArgs {
		expArgs[i] = placeholderRe.ReplaceAllStringFunc(arg, func(placeholder string) string {
			switch placeholder {
			case "{auth_user}":
				if msgMeta.Conn == nil {
					return ""
				}
				return msgMeta.Conn.AuthUser
			case "{source_ip}":
				if msgMeta.Conn == nil {
					return ""
				}
				tcpAddr, _ := msgMeta.Conn.RemoteAddr.(*net.TCPAddr)
				if tcpAddr == nil {
					return ""
				}
				return tcpAddr.IP.String()
			case "{source_host}":
				if msgMeta.Conn == nil {
					return ""
				}
				return msgMeta.Conn.Hostname
			case "{source_rdns}":
				if msgMeta.Conn == nil {
					return ""
				}
				valI, err := msgMeta.Conn.RDNSName.Get()
				if err != nil {
					return ""
				}
				if valI == nil {
					return ""
				}
				return valI.(string)
			case "{msg_id}":
				return msgMeta.ID
			case "{sender}":
				return msgMeta.OriginalFrom
			case "{rcpt_to}":
				return rcptTo
			case "{original_rcpt_to}":
				oldestOriginalRcpt := rcptTo
				for originalRcpt, ok := rcptTo, true; ok; originalRcpt, ok = msgMeta.OriginalRcpts[originalRcpt] {
					oldestOriginalRcpt = originalRcpt
				}
				return oldestOriginalRcpt
			case "{subject}":
				return hdr.Get("Subject")
			case "{account_name}":
				return accountName
			}
			return placeholder
		})
	}

	return c.cmd, expArgs
}
```

- 配置要求至少一个内联参数作为命令名，并用 `exec.LookPath` 验证可执行文件存在；`timeout` 与 `interrupt_timeout` 均默认 1 分钟。
- 占位符按参数逐个替换：`{auth_user}`、`{source_ip}`、`{source_host}`、`{source_rdns}`、`{msg_id}`、`{sender}`、`{rcpt_to}`、`{original_rcpt_to}`、`{subject}`、`{account_name}`。
- 连接信息为空时来源相关占位符返回空串；`{source_rdns}` 在反向 DNS 结果为空或出错时返回空串；`{sender}` 取 `OriginalFrom`；`{original_rcpt_to}` 沿 `OriginalRcpts` 映射回溯到最原始收件人；`{subject}` 直接取头部 Subject。
- 这些占位符来自攻击者可控的邮件内容/连接信息，作为命令行参数传给外部程序时未做转义处理（通过 `exec.CommandContext` 逐参数传递，不经过 shell，但仍需评估参数注入与日志泄漏）。

## 6. 限流组配置：四类作用域与令牌桶集合

原文件 `internal/limits/limits.go` L67-142：

```go
func (g *Group) Configure(inlineArgs []string, cfg *config.Map) error {
	var (
		globalL []limiters.L
		ipL     []func() limiters.L
		sourceL []func() limiters.L
		destL   []func() limiters.L
	)

	for _, child := range cfg.Block.Children {
		if len(child.Args) < 1 {
			return config.NodeErr(child, "at least two arguments are required")
		}

		var (
			ctor func() limiters.L
			err  error
		)
		switch kind := child.Args[0]; kind {
		case "rate":
			ctor, err = rateCtor(child, child.Args[1:])
		case "concurrency":
			ctor, err = concurrencyCtor(child, child.Args[1:])
		default:
			return config.NodeErr(child, "unknown limit kind: %v", kind)
		}
		if err != nil {
			return err
		}

		switch scope := child.Name; scope {
		case "all":
			globalL = append(globalL, ctor())
		case "ip":
			ipL = append(ipL, ctor)
		case "source":
			sourceL = append(sourceL, ctor)
		case "destination":
			destL = append(destL, ctor)
		default:
			return config.NodeErr(child, "unknown limit scope: %v", scope)
		}
	}

	// 20010 is slightly higher than the default max. recipients count in
	// endpoint/smtp.
	g.global = limiters.MultiLimit{Wrapped: globalL}
	if len(ipL) != 0 {
		g.ip = limiters.NewBucketSet(func() limiters.L {
			l := make([]limiters.L, 0, len(ipL))
			for _, ctor := range ipL {
				l = append(l, ctor())
			}
			return &limiters.MultiLimit{Wrapped: l}
		}, 1*time.Minute, 20010)
	}
	if len(sourceL) != 0 {
		g.source = limiters.NewBucketSet(func() limiters.L {
			l := make([]limiters.L, 0, len(sourceL))
			for _, ctor := range sourceL {
				l = append(l, ctor())
			}
			return &limiters.MultiLimit{Wrapped: l}
		}, 1*time.Minute, 20010)
	}
	if len(destL) != 0 {
		g.dest = limiters.NewBucketSet(func() limiters.L {
			l := make([]limiters.L, 0, len(destL))
			for _, ctor := range destL {
				l = append(l, ctor())
			}
			return &limiters.MultiLimit{Wrapped: l}
		}, 1*time.Minute, 20010)
	}

	return nil
}
```

- 限流组由若干子块构成，子块第一个参数是类型（`rate` 或 `concurrency`），子块名称是作用域：`all`（全局）、`ip`、`source`（发件域）、`destination`（收件域）。
- `rate` 构造器接受突发量（burst）与可选周期（默认 1 秒），实际创建令牌桶 `NewRate`；`concurrency` 接受最大并发数并创建信号量。
- 全局作用域直接放入 `MultiLimit`；`ip`、`source`、`destination` 各自包装为 `BucketSet`，按 1 分钟回收、上限 20010 个桶（注释说明略高于 SMTP 端点默认最大收件人数 20000）。
- 后续 `TakeMsg`/`TakeDest`（未节选）分别对全局、IP、发件域与目的域取配额，各等待上限 5 秒；任何一层失败都会释放已取得的配额，避免配额泄漏。

## 7. Rate：令牌桶填充、阻塞取用与关闭语义

原文件 `internal/limits/limiters/rate.go` L29-117：

```go
// Rate structure implements a basic rate-limiter for requests using the token
// bucket approach.
//
// Take() is expected to be called before each request. Excessive calls will
// block. Timeouts can be implemented using the TakeContext method.
//
// Rate.Close causes all waiting Take to return false. TakeContext returns
// ErrClosed in this case.
//
// If burstSize = 0, all methods are no-op and always succeed.
type Rate struct {
	bucket chan struct{}
	stop   chan struct{}
}

func NewRate(burstSize int, interval time.Duration) Rate {
	r := Rate{
		bucket: make(chan struct{}, burstSize),
		stop:   make(chan struct{}),
	}

	if burstSize == 0 {
		return r
	}

	for i := 0; i < burstSize; i++ {
		r.bucket <- struct{}{}
	}

	go r.fill(burstSize, interval)
	return r
}

func (r Rate) fill(burstSize int, interval time.Duration) {
	t := time.NewTimer(interval)
	defer t.Stop()
	for {
		t.Reset(interval)
		select {
		case <-t.C:
		case <-r.stop:
			close(r.bucket)
			return
		}

	fill:
		for i := 0; i < burstSize; i++ {
			select {
			case r.bucket <- struct{}{}:
			default:
				// If there are no Take pending and the bucket is already
				// full - don't block.
				break fill
			}
		}
	}
}

func (r Rate) Take() bool {
	if cap(r.bucket) == 0 {
		return true
	}

	_, ok := <-r.bucket
	return ok
}

func (r Rate) TakeContext(ctx context.Context) error {
	if cap(r.bucket) == 0 {
		return nil
	}

	select {
	case _, ok := <-r.bucket:
		if !ok {
			return ErrClosed
		}
		return nil
	case <-ctx.Done():
		return ctx.Err()
	}
}

func (r Rate) Release() {
}

func (r Rate) Close() {
	close(r.stop)
}
```

- `Rate` 用带缓冲 channel 模拟令牌桶；`burstSize=0` 时所有方法为 no-op 并立即成功。
- 后台 `fill` 每经过 `interval` 就尝试把桶填满到 `burstSize`；桶满时通过 `default` 分支立即退出，不阻塞。`TakeContext` 在桶空时阻塞直到取得令牌、上下文取消或桶被关闭（返回 `ErrClosed`）。
- `Release` 为空操作：限流令牌按周期恢复，不能通过释放“归还”；因此入站限流失败后重试的节奏由配置的周期与队列重试共同决定。
- 审计含义：`rate N period` 允许短时突发 N 个、每周期恢复 N 个；`concurrency` 才是真正的并发上限。两者在 `limits` 子块中可同时配置并叠加。

## 8. 结构化日志：Msg 与 Error 的 KV/JSON 输出

原文件 `framework/log/log.go` L87-140：

```go
// Msg writes an event log message in a machine-readable format (currently
// JSON).
//
//	name: msg\t{"key":"value","key2":"value2"}
//
// Key-value pairs are built from fields slice which should contain key strings
// followed by corresponding values.  That is, for example, []interface{"key",
// "value", "key2", "value2"}.
//
// If value in fields implements Formatter, it will be represented by the
// string returned by FormatLog method. Same goes for fmt.Stringer and error
// interfaces.
//
// Additionally, time.Time is written as a string in ISO 8601 format.
// time.Duration follows fmt.Stringer rule above.
func (l *Logger) Msg(msg string, fields ...interface{}) {
	m := make(map[string]interface{}, len(fields)/2)
	fieldsToMap(fields, m)
	l.log(false, l.formatMsg(msg, m))
}

// Error writes an event log message in a machine-readable format (currently
// JSON) containing information about the error. If err does have a Fields
// method that returns map[string]interface{}, its result will be added to the
// message.
//
//	name: msg\t{"key":"value","key2":"value2"}
//
// Additionally, values from fields will be added to it, as handled by
// Logger.Msg.
//
// In the context of Error method, "msg" typically indicates the top-level
// context in which the error is *handled*. For example, if error leads to
// rejection of SMTP DATA command, msg will probably be "DATA error".
func (l *Logger) Error(msg string, err error, fields ...interface{}) {
	if err == nil {
		return
	}

	errFields := exterrors.Fields(err)
	allFields := make(map[string]interface{}, len(fields)+len(errFields)+2)
	for k, v := range errFields {
		allFields[k] = v
	}

	// If there is already a 'reason' field - use it, it probably
	// provides a better explanation than error text itself.
	if allFields["reason"] == nil {
		allFields["reason"] = err.Error()
	}
	fieldsToMap(fields, allFields)

	l.log(false, l.formatMsg(msg, allFields))
}
```

- `Msg` 的说明明确了格式：`name: msg\t{"key":"value","key2":"value2"}`（`name:` 前缀由 `log()` 合并 Logger 名时添加），字段以成对的 key/value 传入。
- `Error` 会先合并错误对象 `Fields()` 返回的字段（`exterrors` 体系），若没有 `reason` 字段则用 `err.Error()` 补上，再合并调用方传入的字段。
- 日期时间、Duration、实现 `Formatter`/`Stringer`/`error` 的值在序列化时有专门规则；filters 与 fail2ban 依赖的正是这种“人类可读消息 + 制表符 + 有序 JSON”的格式。
- 日志字段是审计与检测的主要数据源：`msg_id`、`src_ip`、`rcpt`、`sender`、`endpoint` 等键会随模块不同出现，采集时需做容错解析。

## 9. 日志字段合并与有序 JSON 序列化

原文件 `framework/log/log.go` L171-191：

```go
func (l *Logger) formatMsg(msg string, fields map[string]interface{}) string {
	formatted := strings.Builder{}

	formatted.WriteString(msg)
	formatted.WriteRune('\t')

	if len(l.Fields)+len(fields) != 0 {
		if fields == nil {
			fields = make(map[string]interface{})
		}
		for k, v := range l.Fields {
			fields[k] = v
		}
		if err := marshalOrderedJSON(&formatted, fields); err != nil {
			// Fallback to printing the message with minimal processing.
			return fmt.Sprintf("[BROKEN FORMATTING: %v] %v %+v", err, msg, fields)
		}
	}

	return formatted.String()
}
```

- `formatMsg` 输出消息文本、一个制表符，然后若存在 Logger 级固定字段（`l.Fields`）或本次字段，则合并后用 `marshalOrderedJSON` 写入有序 JSON。
- 若 JSON 序列化失败，会退化为 `[BROKEN FORMATTING: ...]` 文本，避免日志系统崩溃；固定字段会覆盖同名的本次字段（合并顺序为先取本次字段，再写入 `l.Fields`）。
- `log()`（未节选，L243-252）在 Logger 有名称时加 `name: ` 前缀并附带时间戳写出；`Sublogger` 用 `/` 连接父子名称。
- 因此同一事件在不同子模块日志里前缀不同（如 `smtp`、`smtp/sasl`、`pipeline`、`queue`），检测规则不应只匹配裸消息而忽略前缀与消息 ID。

## 10. SMTPError：向日志和响应传播的字段与增强码问题

原文件 `framework/exterrors/smtp.go` L90-146：

```go
func (se *SMTPError) Fields() map[string]interface{} {
	ctx := make(map[string]interface{}, len(se.Misc)+3)
	for k, v := range se.Misc {
		ctx[k] = v
	}
	ctx["smtp_code"] = se.Code
	ctx["smtp_enchcode"] = se.EnhancedCode
	ctx["smtp_msg"] = se.Message
	if se.CheckName != "" {
		ctx["check"] = se.CheckName
	}
	if se.TargetName != "" {
		ctx["target"] = se.TargetName
	}
	if se.Reason != "" {
		ctx["reason"] = se.Reason
	} else if se.Err != nil {
		ctx["reason"] = se.Err.Error()
	}
	return ctx
}

// Temporary reports whether
func (se *SMTPError) Temporary() bool {
	return se.Code/100 == 4
}

func (se *SMTPError) Error() string {
	if se.Reason != "" {
		return se.Reason
	}
	if se.Err != nil {
		return se.Err.Error()
	}
	return se.Message
}

// SMTPCode is a convenience function that returns one of its arguments
// depending on the result of exterrors.IsTemporary for the specified error
// object.
func SMTPCode(err error, temporaryCode, permanentCode int) int {
	if IsTemporary(err) {
		return temporaryCode
	}
	return permanentCode
}

// SMTPEnchCode is a convenience function changes the first number of the SMTP enhanced
// status code based on the value exterrors.IsTemporary returns for the specified
// error object.
func SMTPEnchCode(err error, code EnhancedCode) EnhancedCode {
	if IsTemporary(err) {
		code[0] = 4
	}
	code[0] = 5
	return code
}
```

- `Fields()` 把 `Misc` 中的键值全部展开，并固定写入 `smtp_code`、`smtp_enchcode`、`smtp_msg`；若设置了 `CheckName`/`TargetName` 则写入 `check`/`target`；`reason` 优先取 `Reason`，否则取底层 `Err.Error()`。
- `Temporary()` 仅以基本码首位是否为 4 判断临时性；`SMTPCode` 按临时性从两个参数中选基本码。
- `SMTPEnchCode` 存在明显缺陷：先按临时性把增强码首段设为 4，随后又无条件设为 5，导致结果首段恒为 5。使用该函数构造的错误在日志中可能出现“基本码 451/450 但增强码 5.x.x”的不一致，检测规则应以 `smtp_code` 为准，或同时兼容两者。
- `SMTPError` 的注释要求面向客户端的 `Message` 保持通用、不泄露策略细节与配置项；详细原因只放在 `Reason`/`Misc` 等日志字段中。

## 11. 错误临时性判定：未指定时默认临时

原文件 `framework/exterrors/temporary.go` L29-74：

```go
// IsTemporaryOrUnspec is similar to IsTemporary except that it returns true
// if error does not have a Temporary() method. Basically, it assumes that
// errors are temporary by default compared to IsTemporary that assumes
// errors are permanent by default.
func IsTemporaryOrUnspec(err error) bool {
	var temp TemporaryErr
	if errors.As(err, &temp) {
		return temp.Temporary()
	}
	return true
}

// IsTemporary returns true whether the passed error object
// have a Temporary() method and it returns true.
func IsTemporary(err error) bool {
	var temp TemporaryErr
	if errors.As(err, &temp) {
		return temp.Temporary()
	}
	return false
}

type temporaryErr struct {
	err  error
	temp bool
}

func (t temporaryErr) Unwrap() error {
	return t.err
}

func (t temporaryErr) Error() string {
	return t.err.Error()
}

func (t temporaryErr) Temporary() bool {
	return t.temp
}

// WithTemporary wraps the passed error object with the implementation of the
// Temporary() method that will return the specified value.
//
// Original error value can be obtained using errors.Unwrap.
func WithTemporary(err error, temporary bool) error {
	return temporaryErr{err, temporary}
}
```

- `IsTemporary` 用 `errors.As` 查找实现 `Temporary() bool` 的错误并返回其结果；没有该接口的错误一律视为永久（false）。
- `IsTemporaryOrUnspec` 恰好相反：没有实现 `Temporary()` 的错误默认视为临时（true），避免未知错误导致邮件被立即退信。
- `WithTemporary` 包装任意错误并强制指定临时性，供 SPF 异步 panic、DANE 解析失败等处使用。
- 队列在决定重试/退信时使用 `IsTemporaryOrUnspec`，而 SMTP 端点 `wrapErr` 与 `toSMTPErr` 使用 `IsTemporary`：同一条底层错误在端点与队列路径可能得到不同的 4xx/5xx 归类，排障时要分别核对。

## 12. 服务端 TLS 配置：TLS 1.0 默认下限与关闭会话票据

原文件 `framework/config/tls/server.go` L71-124：

```go
func readTLSBlock(globals map[string]interface{}, blockNode config.Node) (*TLSConfig, error) {
	baseCfg := tls.Config{
		// Workaround for issue https://github.com/foxcpp/maddy/issues/730
		SessionTicketsDisabled: true,
	}

	var loader module.TLSLoader
	if len(blockNode.Args) > 0 {
		if blockNode.Args[0] == "off" {
			return nil, nil
		}

		err := modconfig.ModuleFromNode("tls.loader", blockNode.Args, config.Node{}, globals, &loader)
		if err != nil {
			return nil, err
		}
	}

	childM := config.NewMap(globals, blockNode)
	var tlsVersions [2]uint16

	childM.Custom("loader", false, false, func() (interface{}, error) {
		return loader, nil
	}, func(_ *config.Map, node config.Node) (interface{}, error) {
		var l module.TLSLoader
		err := modconfig.ModuleFromNode("tls.loader", node.Args, node, globals, &l)
		return l, err
	}, &loader)

	childM.Custom("protocols", false, false, func() (interface{}, error) {
		return [2]uint16{tls.VersionTLS10, 0}, nil
	}, TLSVersionsDirective, &tlsVersions)

	childM.Custom("ciphers", false, false, func() (interface{}, error) {
		return nil, nil
	}, TLSCiphersDirective, &baseCfg.CipherSuites)

	childM.Custom("curves", false, false, func() (interface{}, error) {
		return nil, nil
	}, TLSCurvesDirective, &baseCfg.CurvePreferences)

	if _, err := childM.Process(); err != nil {
		return nil, err
	}

	baseCfg.MinVersion = tlsVersions[0]
	baseCfg.MaxVersion = tlsVersions[1]
	log.Debugf("tls: min version: %x, max version: %x", tlsVersions[0], tlsVersions[1])

	return &TLSConfig{
		loader:  loader,
		baseCfg: &baseCfg,
	}, nil
}
```

- `readTLSBlock` 初始化 `tls.Config` 时显式设置 `SessionTicketsDisabled: true`（注释称为 issue #730 的规避措施），影响 TLS 会话恢复行为。
- `protocols` 默认值为 `[2]uint16{tls.VersionTLS10, 0}`：源码把最低版本显式设为 TLS 1.0，最高版本 0 表示由 Go 决定。上游 `docs/reference/tls.md` 的默认值写 `tls1.2 tls1.3`（并备注取决于 Go 工具链、Go 1.22+ 默认禁用 TLS 1.0–1.1），与源码显式设置不一致，应以部署所用 Go 版本实测为准。
- `ciphers` 与 `curves` 默认 nil，由 Go 默认套件决定；`loader` 可通过模块参数或指令指定；`tls off` 返回 nil 表示禁用 TLS。
- `TLSConfig.Get` 每次获取配置时复制基础配置并调用 loader 的 `ConfigureTLS` 载入证书，`TLSDirective` 将其包装为 `GetConfigForClient` 回调，实现按握手动态取证书。

## 13. 客户端 TLS 配置：协议范围默认交给库、根证书与客户端证书

原文件 `framework/config/tls/client.go` L31-88：

```go
func TLSClientBlock(_ *config.Map, node config.Node) (interface{}, error) {
	cfg := tls.Config{}

	childM := config.NewMap(nil, node)
	var (
		tlsVersions       [2]uint16
		rootCAPaths       []string
		certPath, keyPath string
	)

	childM.StringList("root_ca", false, false, nil, &rootCAPaths)
	childM.String("cert", false, false, "", &certPath)
	childM.String("key", false, false, "", &keyPath)
	childM.Custom("protocols", false, false, func() (interface{}, error) {
		return [2]uint16{0, 0}, nil
	}, TLSVersionsDirective, &tlsVersions)
	childM.Custom("ciphers", false, false, func() (interface{}, error) {
		return nil, nil
	}, TLSCiphersDirective, &cfg.CipherSuites)
	childM.Custom("curves", false, false, func() (interface{}, error) {
		return nil, nil
	}, TLSCurvesDirective, &cfg.CurvePreferences)

	if _, err := childM.Process(); err != nil {
		return nil, err
	}

	if len(rootCAPaths) != 0 {
		pool := x509.NewCertPool()
		for _, path := range rootCAPaths {
			blob, err := os.ReadFile(path)
			if err != nil {
				return nil, err
			}
			if !pool.AppendCertsFromPEM(blob) {
				return nil, fmt.Errorf("no certificates was loaded from %s", path)
			}
		}
		cfg.RootCAs = pool
	}

	if certPath != "" && keyPath != "" {
		keypair, err := tls.LoadX509KeyPair(certPath, keyPath)
		if err != nil {
			return nil, err
		}
		log.Debugf("using client keypair %s/%s", certPath, keyPath)
		cfg.GetClientCertificate = func(*tls.CertificateRequestInfo) (*tls.Certificate, error) {
			return &keypair, nil
		}
	}

	cfg.MinVersion = tlsVersions[0]
	cfg.MaxVersion = tlsVersions[1]
	log.Debugf("tls: min version: %x, max version: %x", tlsVersions[0], tlsVersions[1])

	return &cfg, nil
}
```

- `TLSClientBlock` 支持 `root_ca`（可多个路径，加载失败或未包含证书即报错）、`cert`/`key`（客户端证书，须同时配置）、`protocols`、`ciphers`、`curves`。
- `protocols` 默认 `[2]uint16{0, 0}`，即不设置 MinVersion/MaxVersion，由 Go 库默认；而上游 `docs/reference/tls.md` 对 `tls_client` 写默认 `tls1.0 tls1.3`，与源码未显式设版本范围不一致。`root_ca` 存在时替换 `RootCAs`，不会叠加系统根证书。
- 仅当 cert 与 key 都非空才加载客户端密钥对，并通过 `GetClientCertificate` 回调提供；只配其中一个会被静默忽略。
- 该配置块用于 `target.remote` 的 `tls_client` 与 PROXY protocol 的嵌套 `tls`，审计 TLS 对端校验时应检查是否覆盖了默认根 CA 或把 `root_ca` 指向了不可信证书。

## 14. tls.loader.file：证书重载与原子替换

原文件 `internal/tls/file.go` L128-164：

```go
func (f *FileLoader) loadCerts() error {
	if len(f.certPaths) != len(f.keyPaths) {
		return errors.New("mismatch in certs and keys count")
	}

	if len(f.certPaths) == 0 {
		return errors.New("tls.loader.file: at least one certificate required")
	}

	certs := make([]tls.Certificate, 0, len(f.certPaths))

	for i := range f.certPaths {
		certPath := f.certPaths[i]
		keyPath := f.keyPaths[i]

		cert, err := tls.LoadX509KeyPair(certPath, keyPath)
		if err != nil {
			return fmt.Errorf("failed to load %s and %s: %v", certPath, keyPath, err)
		}
		certs = append(certs, cert)
	}

	f.certsLock.Lock()
	defer f.certsLock.Unlock()
	f.certs = certs

	return nil
}

func (f *FileLoader) ConfigureTLS(c *tls.Config) error {
	// Loader function replaces only the whole slice.
	f.certsLock.RLock()
	defer f.certsLock.RUnlock()

	c.Certificates = f.certs
	return nil
}
```

- `loadCerts` 遍历全部 cert/key 对，用 `tls.LoadX509KeyPair` 加载；任意一对失败都会返回错误并保留旧的证书切片（因为只在整个加载成功后才加锁替换）。
- `ConfigureTLS` 在读取锁下把当前证书切片赋给 `tls.Config.Certificates`；注释说明加载器只整体替换切片，不修改旧切片内容。
- 配置阶段（`Configure`，未节选）要求证书路径必须是绝对路径（仅校验 `certs` 路径，未校验 `keys` 路径）、certs 与 keys 数量一致、内联参数个数必须为偶数；`Start` 后每分钟轮询重载一次，并在收到重载信号时立即重新加载。
- 审计时证书文件轮换到生效最长约有 1 分钟延迟；重载失败会保留旧证书并记录 `reload failed` 错误日志。

## 15. tls.loader.acme：仅 dns-01 的自动签发与状态目录

原文件 `internal/tls/acme/acme.go` L40-128：

```go
func (l *Loader) Configure(inlineArgs []string, cfg *config.Map) error {
	if len(inlineArgs) != 0 {
		return fmt.Errorf("%s: no inline args expected", modName)
	}

	var (
		hostname       string
		extraNames     []string
		storePath      string
		caPath         string
		testCAPath     string
		email          string
		agreed         bool
		challenge      string
		overrideDomain string
		provider       certmagic.DNSProvider
	)
	cfg.Bool("debug", true, false, &l.log.Debug)
	cfg.String("hostname", true, true, "", &hostname)
	cfg.StringList("extra_names", false, false, nil, &extraNames)
	cfg.String("store_path", false, false,
		filepath.Join(config.StateDirectory, "acme"), &storePath)
	cfg.String("ca", false, false,
		certmagic.LetsEncryptProductionCA, &caPath)
	cfg.String("test_ca", false, false,
		certmagic.LetsEncryptStagingCA, &testCAPath)
	cfg.String("email", false, false,
		"", &email)
	cfg.String("override_domain", false, false,
		"", &overrideDomain)
	cfg.Bool("agreed", false, false, &agreed)
	cfg.Enum("challenge", false, true,
		[]string{"dns-01"}, "dns-01", &challenge)
	cfg.Custom("dns", false, false, func() (interface{}, error) {
		return nil, nil
	}, func(m *config.Map, node config.Node) (interface{}, error) {
		var p certmagic.DNSProvider
		err := modconfig.ModuleFromNode("libdns", node.Args, node, m.Globals, &p)
		return p, err
	}, &provider)
	if _, err := cfg.Process(); err != nil {
		return err
	}

	cmLog := l.log.Zap()

	l.store = &certmagic.FileStorage{Path: storePath}
	l.cache = certmagic.NewCache(certmagic.CacheOptions{
		Logger: cmLog,
		GetConfigForCert: func(c certmagic.Certificate) (*certmagic.Config, error) {
			return l.cfg, nil
		},
	})

	l.cfg = certmagic.New(l.cache, certmagic.Config{
		Storage:           l.store, // not sure if it is necessary to set these twice
		Logger:            cmLog,
		DefaultServerName: hostname,
	})
	issuer := certmagic.NewACMEIssuer(l.cfg, certmagic.ACMEIssuer{
		Logger: cmLog,
		CA:     caPath,
		TestCA: testCAPath,
		Email:  email,
		Agreed: agreed,
	})

	switch challenge {
	case "dns-01":
		issuer.DisableTLSALPNChallenge = true
		issuer.DisableHTTPChallenge = true
		if provider == nil {
			return fmt.Errorf("tls.loader.acme: dns-01 challenge requires a configured DNS provider")
		}
		issuer.DNS01Solver = &certmagic.DNS01Solver{
			DNSManager: certmagic.DNSManager{
				DNSProvider:    provider,
				OverrideDomain: overrideDomain,
			},
		}
	default:
		return fmt.Errorf("tls.loader.acme: challenge not supported")
	}
	l.cfg.Issuers = []certmagic.Issuer{issuer}

	l.names = append([]string{hostname}, extraNames...)

	return nil
}
```

- 配置项：必需的 `hostname`、可选 `extra_names`、默认位于状态目录下 `acme` 的 `store_path`、默认 Let's Encrypt 生产/测试 CA、`email`、`override_domain`、`agreed`。
- `challenge` 仅支持 `dns-01` 且为默认值：显式禁用 TLS-ALPN 与 HTTP-01 挑战，要求必须配置 `dns` 提供者（libdns 模块），否则配置阶段直接报错；未配置的挑战类型会返回不支持错误。
- 使用 certmagic 创建文件存储、缓存、配置与 ACME issuer；`ConfigureTLS` 把 `GetCertificate` 指向 certmagic，`Start` 调用 `ManageAsync` 异步管理全部名称的证书。
- 源码文件没有 GPL 版权头（首行即 `package acme`），与其他文件不同；`init` 中注册的退出钩子调用了含保留字样的上下文，故未纳入本节选。自动签发依赖 DNS 提供者凭据，审计时应把该凭据与 ACME 账户密钥纳入密钥管理范围。

## 16. PROXY protocol：显式信任列表、套接字信任与 TLS 包装顺序

原文件 `internal/proxy_protocol/proxy_protocol.go` L21-107：

```go
func ProxyProtocolDirective(_ *config.Map, node config.Node) (interface{}, error) {
	p := ProxyProtocol{}
	var trustList []string

	childM := config.NewMap(nil, node)

	childM.StringList("trust", false, false, nil, &trustList)
	childM.Custom("tls", true, false, nil, tls2.TLSDirective, &p.tlsConfig)

	if _, err := childM.Process(); err != nil {
		return nil, err
	}

	if len(node.Args) > 0 {
		if trustList == nil {
			trustList = make([]string, 0)
		}
		trustList = append(trustList, node.Args...)
	}

	for _, trust := range trustList {
		if strings.EqualFold(trust, "all") {
			p.trustAll = true
			continue
		}
		if !strings.Contains(trust, "/") {
			if strings.Contains(trust, ":") {
				trust += "/128"
			} else {
				trust += "/32"
			}
		}
		_, ipNet, err := net.ParseCIDR(trust)
		if err != nil {
			return nil, err
		}
		p.trust = append(p.trust, *ipNet)
	}

	if len(p.trust) == 0 && !p.trustAll {
		return nil, errors.New("proxy_protocol requires explicit 'trust all' to allow any client to use PROXY")
	}

	return &p, nil
}

func NewListener(inner net.Listener, p *ProxyProtocol, logger *log.Logger) net.Listener {
	var listener net.Listener

	sourceChecker := func(upstream net.Addr) (bool, error) {
		if p.trustAll {
			return true, nil
		}

		if tcpAddr, ok := upstream.(*net.TCPAddr); ok {
			if len(p.trust) == 0 {
				return true, nil
			}
			for _, trusted := range p.trust {
				if trusted.Contains(tcpAddr.IP) {
					return true, nil
				}
			}
		} else if _, ok := upstream.(*net.UnixAddr); ok {
			// UNIX local socket connection, always trusted
			return true, nil
		}

		logger.Printf("connection from untrusted source %s", upstream)
		return false, nil
	}

	if p.trustAll {
		logger.Msg("WARNING: proxy_protocol allows any IP to use PROXY - this is potentially unsafe")
	}

	proxyListener := proxyprotocol.NewDefaultListener(inner).
		WithLogger(proxyprotocol.LoggerFunc(logger.Debugf)).
		WithSourceChecker(sourceChecker)
	listener = &proxyListener

	if p.tlsConfig != nil {
		listener = tls.NewListener(listener, p.tlsConfig)
	}

	return listener
}
```

- 配置支持 `trust` 列表与嵌套 `tls`；裸 IP 会自动补齐 `/32`（IPv4）或 `/128`（IPv6）；`all` 表示无限制信任；如果既没有 trust 项也没有 `all`，配置直接报错“requires explicit 'trust all'”。
- 监听器包装时：`trustAll` 对所有来源放行并打印 `WARNING: proxy_protocol allows any IP to use PROXY - this is potentially unsafe`；TCP 来源仅当位于信任 CIDR 内才放行，Unix 本地套接字始终信任；不受信来源记录 `connection from untrusted source <addr>` 并拒绝使用 PROXY。
- 包装顺序：先由 `proxyprotocol.NewDefaultListener` 包装内部监听器（Accept 时解析并校验 PROXY 头，把远端地址替换为头内地址），若配置了嵌套 `tls`，再用 `tls.NewListener` 包在其外层，使连接在 PROXY 头解析后完成 TLS 握手。
- 该文件同样没有 GPL 头（首行即 `package proxy_protocol`）。信任边界审计要点：任何允许 `trust all` 或包含公网网段的 `trust`，都会让攻击者伪造 `src_ip`，从而绕过基于 IP 的限流、SPF 与 rDNS 检查。

## 未覆盖范围与复验方法

本篇未覆盖：`endpoint/imap` 的 `Login` 路径与 `openAccount` 中部分含保留字样的上下文调用行；`imap_filter.command` 的执行函数 `run`（只说明其通过 `exec.CommandContext` 执行、超时后发送 `os.Interrupt`、读取 stdout 首行为 folder 其余为 flags）；`framework/config/tls/general.go` 中版本/套件/曲线名称表；`tls.loader.acme` 的退出钩子与 `Start`；`framework/log/output.go` 与 `writer.go` 的写盘/轮转实现；`storage.imapsql` 的 `EnableUpdatePipe`、`Lookup`、`Start` 与 SQLite/PostgreSQL 细节；`internal/limits/limiters/concurrency.go`、`bucket.go`、`multilimit.go`（未归档）。

复验方法：在 `上游原文/Maddy-v0.9.8/` 下按行号核对 `internal/storage/imapsql/`、`internal/endpoint/imap/imap.go`、`internal/imap_filter/command/command.go`、`internal/limits/limits.go`、`internal/limits/limiters/rate.go`、`framework/log/log.go`、`framework/exterrors/`、`framework/config/tls/`、`internal/tls/` 与 `internal/proxy_protocol/proxy_protocol.go`。特别复核 `framework/config/tls/server.go` 的 `protocols` 默认值、`internal/storage/imapsql/imapsql.go` 的 sqlite 指令名，以及 `framework/exterrors/smtp.go` 的 `SMTPEnchCode` 覆盖顺序。
