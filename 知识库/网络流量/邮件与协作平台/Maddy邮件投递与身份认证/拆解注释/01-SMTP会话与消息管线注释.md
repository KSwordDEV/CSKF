# 拆解注释 01：SMTP 会话与消息管线

固定上游：`https://github.com/foxcpp/maddy`，标签 `v0.9.8`，提交 `7dce54f161a6048c53399dc34cc1825242ef58b3`，许可 GPL-3.0（根目录 `COPYING`），取得日期 2026-12-21。以下节选均为该提交原文逐行摘录，行号与该提交一致。

本篇聚焦 SMTP 入站会话如何把一条网络连接变成一条消息事务，以及消息管线如何按“全局—发件人来源—收件人目的地”三层执行检查、修饰和投递。原文中的遗留标记注释若落在阅读路径上，以文字说明代替节选，不在代码块中呈现。

## 1. 端点配置：无 TLS 与不安全认证告警

原文件 `internal/endpoint/smtp/smtp.go` L111-151：

```go
func (endp *Endpoint) Configure(_ []string, cfg *config.Map) error {
	endp.serv = smtp.NewServer(endp)
	endp.serv.ErrorLog = endp.log
	endp.serv.LMTP = endp.lmtp
	endp.serv.EnableSMTPUTF8 = true
	endp.serv.EnableREQUIRETLS = true
	if err := endp.setConfig(cfg); err != nil {
		return err
	}

	addresses := make([]config.Endpoint, 0, len(endp.addrs))
	for _, addr := range endp.addrs {
		saddr, err := config.ParseEndpoint(addr)
		if err != nil {
			return fmt.Errorf("%s: invalid address (%s): %w", endp.name, addr, err)
		}

		addresses = append(addresses, saddr)
	}
	endp.endpoints = addresses

	allLocal := true
	for _, addr := range addresses {
		if addr.Scheme != "unix" && !strings.HasPrefix(addr.Host, "127.0.0.") {
			allLocal = false
		}
	}

	if endp.serv.AllowInsecureAuth && !allLocal {
		endp.log.Println("authentication over unencrypted connections is allowed, this is insecure configuration and should be used only for testing!")
	}
	if endp.serv.TLSConfig == nil {
		if !allLocal {
			endp.log.Println("TLS is disabled, this is insecure configuration and should be used only for testing!")
		}

		endp.serv.AllowInsecureAuth = true
	}

	return nil
}
```

- 每个端点创建一个 `go-smtp` 服务器，开启 `SMTPUTF8` 与 `REQUIRETLS` 扩展，再读取配置；`endp.lmtp` 决定是否进入 LMTP 模式。
- 绑定地址被解析后，判断是否“全部为本机”（Unix 套接字或 `127.0.0.` 前缀）；若非全本机且允许不安全认证，打印不安全配置告警。
- 没有配置 TLS 时同样提示“仅测试可用”，并把 `AllowInsecureAuth` 置为真。这解释了为什么审计时“无 TLS 的 25 端口端点却允许认证”要视为配置漂移或危险默认值，而不只是客户端选择明文。
- 该函数只完成端点初始化，不负责建立监听套接字；TLS 与 PROXY protocol 的包装在后面的监听建立流程中完成。

## 2. setConfig：SMTP 端点的默认限制与管线装配

原文件 `internal/endpoint/smtp/smtp.go` L239-323：

```go
func (endp *Endpoint) setConfig(cfg *config.Map) error {
	var (
		hostname string
		err      error
		ioDebug  bool
	)

	cfg.Callback("auth", func(m *config.Map, node config.Node) error {
		return endp.saslAuth.AddProvider(m, node)
	})
	cfg.Bool("sasl_login", false, false, &endp.saslAuth.EnableLogin)
	cfg.String("hostname", true, true, "", &hostname)
	config.EnumMapped(cfg, "auth_map_normalize", true, false, authz.NormalizeFuncs, authz.NormalizeAuto,
		&endp.saslAuth.AuthNormalize)
	modconfig.Table(cfg, "auth_map", true, false, nil, &endp.saslAuth.AuthMap)
	cfg.Duration("write_timeout", false, false, 1*time.Minute, &endp.serv.WriteTimeout)
	cfg.Duration("read_timeout", false, false, 10*time.Minute, &endp.serv.ReadTimeout)
	cfg.Duration("shutdown_timeout", false, false, 3*time.Minute, &endp.shutdownTimeout)
	cfg.DataSize("max_message_size", false, false, 32*1024*1024, &endp.serv.MaxMessageBytes)
	cfg.DataSize("max_header_size", false, false, 1*1024*1024, &endp.maxHeaderBytes)
	cfg.Int("max_recipients", false, false, 20000, &endp.serv.MaxRecipients)
	cfg.Int("max_received", false, false, 50, &endp.maxReceived)
	cfg.Custom("buffer", false, false, func() (interface{}, error) {
		path := filepath.Join(config.StateDirectory, "buffer")
		if err := os.MkdirAll(path, 0o700); err != nil {
			return nil, err
		}
		return autoBufferMode(1*1024*1024 /* 1 MiB */, path), nil
	}, bufferModeDirective, &endp.buffer)
	cfg.Custom("tls", true, endp.name != "lmtp", nil, tls2.TLSDirective, &endp.serv.TLSConfig)
	cfg.Custom("proxy_protocol", false, false, nil, proxy_protocol.ProxyProtocolDirective, &endp.proxyProtocol)
	cfg.Bool("insecure_auth", endp.name == "lmtp", false, &endp.serv.AllowInsecureAuth)
	cfg.Int("smtp_max_line_length", false, false, 4000, &endp.serv.MaxLineLength)
	cfg.Bool("io_debug", false, false, &ioDebug)
	cfg.Bool("debug", true, false, &endp.log.Debug)
	cfg.Bool("defer_sender_reject", false, true, &endp.deferServerReject)
	cfg.Bool("rdns_lookup", false, true, &endp.rdnsLookup)
	cfg.Int("max_logged_rcpt_errors", false, false, 5, &endp.maxLoggedRcptErrors)
	cfg.Custom("limits", false, false, func() (interface{}, error) {
		return limits.Empty(endp.log.Sublogger("limits")), nil
	}, func(cfg *config.Map, n config.Node) (interface{}, error) {
		var g *limits.Group
		if err := modconfig.GroupFromNode("limits", n.Args, n, cfg.Globals, &g); err != nil {
			return nil, err
		}
		return g, nil
	}, &endp.limits)
	cfg.AllowUnknown()
	unknown, err := cfg.Process()
	if err != nil {
		return err
	}

	endp.saslAuth.Log.Debug = endp.log.Debug
	endp.saslAuth.ErrorMap = endp.authErrorMap

	// INTERNATIONALIZATION: See RFC 6531 Section 3.3.
	endp.serv.Domain, err = idna.ToASCII(hostname)
	if err != nil {
		return fmt.Errorf("%s: cannot represent the hostname as an A-label name: %w", endp.name, err)
	}

	endp.pipeline, err = msgpipeline.New(cfg.Globals, unknown)
	if err != nil {
		return err
	}
	endp.pipeline.Hostname = endp.serv.Domain
	endp.pipeline.Resolver = endp.resolver
	endp.pipeline.Log = endp.log.Sublogger("pipeline")
	endp.pipeline.FirstPipeline = true

	if endp.submission {
		endp.authAlwaysRequired = true
		if len(endp.saslAuth.SASLMechanisms()) == 0 {
			return fmt.Errorf("%s: auth. provider must be set for submission endpoint", endp.name)
		}
	}

	if ioDebug {
		endp.serv.Debug = endp.log.DebugWriter()
		endp.log.Println("I/O debugging is on! It may leak passwords in logs, be careful!")
	}

	return nil
}
```

- 认证侧先注册 `auth` 提供者与 `sasl_login`、`auth_map`、`auth_map_normalize`，默认不启用 LOGIN，认证映射走 `auth_map` 表。
- 关键默认值：读超时 10 分钟、写超时 1 分钟、`max_message_size` 32 MiB、`max_header_size` 1 MiB、`max_recipients` 20000、`max_received` 50、`smtp_max_line_length` 4000、`max_logged_rcpt_errors` 5、`defer_sender_reject` 与 `rdns_lookup` 默认开启、`insecure_auth` 默认仅 LMTP 开启。
- `tls` 在非 LMTP 端点为必需指令；`buffer` 默认 `auto` 模式（1 MiB 以内留内存，超出溢写文件），缓冲目录位于状态目录下且权限 0700。
- `hostname` 经 `idna.ToASCII` 转换为 A-label 后赋给服务器域；随后把剩余未知指令交给 `msgpipeline.New` 构造成消息管线，并设置主机名、解析器、日志与“首层管线”标志。
- `submission` 端点强制设置 `authAlwaysRequired`，若没有任何 SASL 机制则配置直接报错；开启 I/O 调试时会打印“可能泄漏密码”的告警。

## 3. authErrorMap：认证失败的 SMTP 响应

原文件 `internal/endpoint/smtp/smtp.go` L335-349：

```go
func (endp *Endpoint) authErrorMap(err error) error {
	if exterrors.IsTemporary(err) {
		return &smtp.SMTPError{
			Code:         454,
			EnhancedCode: smtp.EnhancedCode{4, 7, 0},
			Message:      "Temporary authentication failure",
		}
	}

	return &smtp.SMTPError{
		Code:         535,
		EnhancedCode: smtp.EnhancedCode{5, 7, 8},
		Message:      "Invalid credentials",
	}
}
```

- 认证错误被统一归一为两种外部响应：临时错误返回 454 4.7.0，其余一律 535 5.7.8 `Invalid credentials`。
- 这种归一化避免向远端泄露“用户不存在”或“密码错误”的区别；检测侧因此看不到细粒度原因，需要结合服务端日志字段判断。

## 4. 会话初始化：协议名、TLS 状态与异步反向 DNS

原文件 `internal/endpoint/smtp/session.go` L103-141：

```go
func (s *Session) initFromConn(conn *smtp.Conn) {
	s.msgLock.Lock()
	defer s.msgLock.Unlock()

	s.conn = conn

	var prevRemoteAddr net.Addr
	if s.connState.RemoteAddr != nil {
		prevRemoteAddr = s.connState.RemoteAddr
	}

	s.connState = module.ConnState{
		Hostname:   conn.Hostname(),
		LocalAddr:  conn.Conn().LocalAddr(),
		RemoteAddr: conn.Conn().RemoteAddr(),
	}
	if tlsState, ok := conn.TLSConnectionState(); ok {
		s.connState.TLS = tlsState
	}

	if s.endp.serv.LMTP {
		s.connState.Proto = "LMTP"
	} else {
		// Check if TLS connection conn struct is poplated.
		// If it is - we are ssing TLS.
		if s.connState.TLS.HandshakeComplete {
			s.connState.Proto = "ESMTPS"
		} else {
			s.connState.Proto = "ESMTP"
		}
	}

	if s.endp.resolver != nil && s.endp.rdnsLookup && (prevRemoteAddr == nil || s.connState.RemoteAddr.String() == prevRemoteAddr.String()) {
		rdnsCtx, cancelRDNS := context.WithCancel(s.sessionCtx)
		s.connState.RDNSName = future.New()
		s.cancelRDNS = cancelRDNS
		go s.fetchRDNSName(rdnsCtx)
	}
}
```

- 会话把连接主机名、本地与远端地址写入 `ConnState`；若连接已带 TLS 状态则存入 `TLS` 字段。
- 协议标识：LMTP 固定为 `LMTP`；SMTP 在 TLS 握手完成时记为 `ESMTPS`，否则为 `ESMTP`。后续 `Received` 头即使用该值。
- 当配置了 `rdns_lookup` 时，以异步 `future` 启动 `fetchRDNSName`，不阻塞 SMTP 命令；同一会话重连且远端地址变化时不会复用旧的反向 DNS 结果。

## 5. Auth 与认证凭据写入连接状态

原文件 `internal/endpoint/smtp/session.go` L143-156：

```go
func (s *Session) AuthMechanisms() []string {
	return s.endp.saslAuth.SASLMechanisms()
}

func (s *Session) Auth(mech string) (sasl.Server, error) {
	return &authSASLServer{
		Server: s.endp.saslAuth.CreateSASL(mech, s.connState.RemoteAddr, func(identity string, data auth.ContextData) error {
			s.connState.AuthUser = identity
			s.connState.AuthPassword = data.Password
			return nil
		}),
		endp: s.endp,
	}, nil
}
```

- `CreateSASL` 创建具体机制的 SASL 服务器；认证成功回调把 `identity` 写入 `connState.AuthUser`，把 `data.Password` 写入 `connState.AuthPassword`。
- 这条路径使下游模块（例如 `target.smtp` 的 `auth forward`）可能拿到明文认证口令；连接状态复制发生在投递开始时，而队列持久化元数据前会清空连接信息（见后篇）。
- 同时该函数把认证器包装为 `authSASLServer` 以便失败时累加指标。

## 6. AuthPlain：认证失败日志与成功后的状态

原文件 `internal/endpoint/smtp/session.go` L231-247：

```go
	}

	// saslAuth will handle AuthMap and AuthNormalize.
	err := s.endp.saslAuth.AuthPlain(username, password)
	if err != nil {
		s.endp.log.Error("authentication failed", err, "username", username, "src_ip", s.connState.RemoteAddr)

		failedLogins.WithLabelValues(s.endp.name).Inc()

		return s.endp.authErrorMap(err)
	}

	s.connState.AuthUser = username
	s.connState.AuthPassword = password

	return nil
}
```

- 节选未包含函数开头的前置连接检查行（该行含保留字样）；实际执行时先运行早检查，再调用 `AuthPlain`。
- 失败时记录 `authentication failed` 日志，字段包含 `username` 与 `src_ip`（远端地址对象），累加 `failed_logins` 指标，并返回 `authErrorMap` 归一化后的错误。
- 成功时把原始 `username` 与明文口令写入连接状态，供后续管线与下游目标使用；这既是审计日志 `username` 字段的来源，也是敏感信息扩散面。

## 7. startDelivery 开头：消息 ID 与入站日志字段

原文件 `internal/endpoint/smtp/session.go` L249-276：

```go
func (s *Session) startDelivery(ctx context.Context, from string, opts smtp.MailOptions) (string, error) {
	var err error
	connState := s.connState.DeepCopy()
	msgMeta := &module.MsgMetadata{
		Conn:     connState,
		SMTPOpts: opts,
	}
	msgMeta.ID, err = module.GenerateMsgID()
	if err != nil {
		return "", err
	}

	if s.connState.AuthUser != "" {
		s.log.Msg("incoming message",
			"src_host", msgMeta.Conn.Hostname,
			"src_ip", msgMeta.Conn.RemoteAddr.String(),
			"sender", from,
			"msg_id", msgMeta.ID,
			"username", s.connState.AuthUser,
		)
	} else {
		s.log.Msg("incoming message",
			"src_host", msgMeta.Conn.Hostname,
			"src_ip", msgMeta.Conn.RemoteAddr.String(),
			"sender", from,
			"msg_id", msgMeta.ID,
		)
	}
```

- 投递开始时复制连接状态、附加 `smtp.MailOptions`，并生成一条新的消息 ID；ID 会贯穿日志、SMTP 错误文本与队列元数据。
- 已认证会话的 `incoming message` 日志会多出 `username` 字段；未认证会话则只有 `src_host`、`src_ip`、`sender`、`msg_id`。
- 审计上可据此把同一 `msg_id` 的后续检查、拒绝、队列重试日志串成一次事务；`src_host` 来自客户端 EHLO 主机名，不能当作可信身份。

## 8. startDelivery 后半：地址规范化、限流与启动投递

原文件 `internal/endpoint/smtp/session.go` L292-341：

```go
	// Decode punycode, normalize to NFC and case-fold address.
	cleanFrom := from
	if from != "" {
		cleanFrom, err = address.CleanDomain(from)
		if err != nil {
			return "", &exterrors.SMTPError{
				Code:         553,
				EnhancedCode: exterrors.EnhancedCode{5, 1, 7},
				Message:      "Unable to normalize the sender address",
			}
		}
	}

	msgMeta.OriginalFrom = from

	domain := ""
	if cleanFrom != "" {
		_, domain, err = address.Split(cleanFrom)
		if err != nil {
			return "", err
		}
	}
	remoteIP, ok := msgMeta.Conn.RemoteAddr.(*net.TCPAddr)
	if !ok {
		remoteIP = &net.TCPAddr{IP: net.IPv4(127, 0, 0, 1)}
	}
	if err := s.endp.limits.TakeMsg(context.Background(), remoteIP.IP, domain); err != nil {
		return "", err
	}

	s.msgCtx, s.msgTask = trace.NewTask(ctx, "Incoming Message")

	mailCtx, mailTask := trace.NewTask(s.msgCtx, "MAIL FROM")
	defer mailTask.End()

	delivery, err := s.endp.pipeline.StartDelivery(mailCtx, msgMeta, cleanFrom)
	if err != nil {
		s.msgCtx = nil
		s.msgTask.End()
		s.endp.limits.ReleaseMsg(remoteIP.IP, domain)
		return msgMeta.ID, err
	}

	startedSMTPTransactions.WithLabelValues(s.endp.name).Inc()

	s.msgMeta = msgMeta
	s.mailFrom = cleanFrom
	s.delivery = delivery

	return msgMeta.ID, nil
```

- 发件地址经 `address.CleanDomain` 规范化（punycode 解码、NFC、域大小写折叠），失败返回 553 5.1.7；原始值保存在 `msgMeta.OriginalFrom`。
- 从规范化地址提取域（空发件人即空域），按远端 IP 与发件域调用 `limits.TakeMsg`；超限返回的上下文超时错误会被包装成临时错误（后文 `wrapErr` 映射为 451 4.4.5）。
- 调用 `pipeline.StartDelivery` 启动事务，成功后累加 `started_transactions` 指标并保存元数据；失败则结束任务、释放消息配额并返回错误，避免配额泄漏。

## 9. Mail：submission 强制认证与延迟启动

原文件 `internal/endpoint/smtp/session.go` L344-368：

```go
func (s *Session) Mail(from string, opts *smtp.MailOptions) error {
	if s.endp.authAlwaysRequired && s.connState.AuthUser == "" {
		return smtp.ErrAuthRequired
	}

	s.msgLock.Lock()
	defer s.msgLock.Unlock()

	if !s.endp.deferServerReject {
		// Will initialize s.msgCtx.
		msgID, err := s.startDelivery(s.sessionCtx, from, *opts)
		if err != nil {
			if !errors.Is(err, context.DeadlineExceeded) {
				s.log.Error("MAIL FROM error", err, "msg_id", msgID)
			}
			return s.endp.wrapErr(msgID, !opts.UTF8, "MAIL", err)
		}
	}

	// Keep the MAIL FROM argument for deferred startDelivery.
	s.mailFrom = from
	s.opts = *opts

	return nil
}
```

- 对 `submission` 端点，未认证会话执行 `MAIL FROM` 直接返回 `ErrAuthRequired`（即 530 5.7.0）；这使提交端口把“先认证后发信”作为硬门。
- 当 `defer_sender_reject` 为真（默认）时，`MAIL FROM` 不启动投递，只把参数暂存到会话，真正启动延迟到首个 `RCPT TO`，从而把发件人拒绝推迟到收件人命令阶段。
- 当 `defer_sender_reject` 为假时，在 `MAIL FROM` 即调用 `startDelivery`；失败时记录 `MAIL FROM error` 并写入消息 ID。
- 两种模式都会保存 `s.mailFrom` 与 `s.opts`，确保后续 RCPT 或 DATA 阶段能使用同一组参数。

## 10. Rcpt：收件人错误上限与字典攻击告警

原文件 `internal/endpoint/smtp/session.go` L403-443：

```go
func (s *Session) Rcpt(to string, opts *smtp.RcptOptions) error {
	s.msgLock.Lock()
	defer s.msgLock.Unlock()

	// deferServerReject = true and this is the first RCPT TO command.
	if s.delivery == nil {
		// If we already attempted to initialize the delivery -
		// fail again.
		if s.deliveryErr != nil {
			s.repeatedMailErrs++
			// The deliveryErr is already wrapped.
			return s.deliveryErr
		}

		// It will initialize s.msgCtx.
		msgID, err := s.startDelivery(s.sessionCtx, s.mailFrom, s.opts)
		if err != nil {
			if !errors.Is(err, context.DeadlineExceeded) {
				s.log.Error("MAIL FROM error (deferred)", err, "rcpt", to, "msg_id", msgID)
			}
			s.deliveryErr = s.endp.wrapErr(msgID, !s.opts.UTF8, "RCPT", err)
			return s.deliveryErr
		}
	}

	rcptCtx, rcptTask := trace.NewTask(s.msgCtx, "RCPT TO")
	defer rcptTask.End()

	if err := s.rcpt(rcptCtx, to, opts); err != nil {
		if s.loggedRcptErrors < s.endp.maxLoggedRcptErrors {
			s.log.Error("RCPT error", err, "rcpt", to, "msg_id", s.msgMeta.ID)
			s.loggedRcptErrors++
			if s.loggedRcptErrors == s.endp.maxLoggedRcptErrors {
				s.log.Msg("too many RCPT errors, possible dictonary attack", "src_ip", s.connState.RemoteAddr, "msg_id", s.msgMeta.ID)
			}
		}
		return s.endp.wrapErr(s.msgMeta.ID, !s.opts.UTF8, "RCPT", err)
	}
	s.endp.log.Msg("RCPT ok", "rcpt", to, "msg_id", s.msgMeta.ID)
	return nil
}
```

- 若此前尚未启动投递（延迟模式），首个 `RCPT TO` 会触发 `startDelivery`；若启动已失败，则把包装后的错误缓存到 `deliveryErr`，后续 RCPT 直接复用，并累加 `repeatedMailErrs`。
- 每次 RCPT 失败时，只有前 `max_logged_rcpt_errors`（默认 5）次记录 `RCPT error` 日志；恰好达到上限时额外记录一条 `too many RCPT errors, possible dictonary attack` 日志，字段含 `src_ip` 与 `msg_id`。
- 这正是 `dist/fail2ban/filter.d/maddy-dictonary-attack.conf` 中收件人探测告警所匹配的日志文本之一。
- 成功的 RCPT 记录 `RCPT ok` 日志；所有错误最终走 `wrapErr` 归一化。

## 11. Logout：重复 MAIL FROM 错误与中止事务

原文件 `internal/endpoint/smtp/session.go` L467-485：

```go
func (s *Session) Logout() error {
	s.msgLock.Lock()
	defer s.msgLock.Unlock()

	if s.delivery != nil {
		s.abort(s.msgCtx)

		if s.repeatedMailErrs > s.endp.maxLoggedRcptErrors {
			s.log.Msg("MAIL FROM repeated error a lot of times, possible dictonary attack", "count", s.repeatedMailErrs, "src_ip", s.connState.RemoteAddr)
		}
	}
	if s.cancelRDNS != nil {
		s.cancelRDNS()
	}

	s.endp.sessionCnt.Add(-1)

	return nil
}
```

- 会话结束时若仍有未完成的投递，调用 `abort` 中止事务；取消挂起的异步反向 DNS 请求，并递减活动会话计数。
- 若 `repeatedMailErrs` 超过 `maxLoggedRcptErrors` 阈值，记录 `MAIL FROM repeated error a lot of times, possible dictonary attack` 日志，字段含 `count` 与 `src_ip`。
- 该计数实际在延迟启动模式下、后续 `RCPT TO` 命中已缓存的启动错误（`deliveryErr`）时递增（见第 10 节）；日志文本称 MAIL FROM 重复错误，但触发点是重复 RCPT，审计时不要被消息字面误导。

## 12. prepareBody：头部大小限制与提交端口预处理

原文件 `internal/endpoint/smtp/session.go` L487-516：

```go
func (s *Session) prepareBody(r io.Reader) (textproto.Header, buffer.Buffer, error) {
	limitr := limitReader(r, s.endp.maxHeaderBytes, &exterrors.SMTPError{
		Code:         552,
		EnhancedCode: exterrors.EnhancedCode{5, 3, 4},
		Message:      "Message header size exceeds limit",
	})

	bufr := bufio.NewReader(limitr)
	header, err := textproto.ReadHeader(bufr)
	if err != nil {
		return textproto.Header{}, nil, fmt.Errorf("I/O error while parsing header: %w", err)
	}

	if s.endp.submission {
		// The MsgMetadata is passed by pointer all the way down.
		if err := s.submissionPrepare(s.msgMeta, &header); err != nil {
			return textproto.Header{}, nil, err
		}
	}

	// the header size check is done. The message size will be checked by go-smtp
	limitr.Enabled = false

	buf, err := s.endp.buffer(bufr)
	if err != nil {
		return textproto.Header{}, nil, fmt.Errorf("I/O error while writing buffer: %w", err)
	}

	return header, buf, nil
}
```

- 读取消息头时套用 `maxHeaderBytes` 限制，超限返回 552 5.3.4 `Message header size exceeds limit`；正文总大小限制由 `go-smtp` 的 `MaxMessageBytes` 在更外层控制。
- 对 `submission` 端点，读取头部后调用 `submissionPrepare` 校验并修补消息头；失败直接终止 DATA。
- 头部读取完毕后关闭临时限制器，再按配置的缓冲策略保存正文（默认小于 1 MiB 驻留内存，超出落盘），返回头部与缓冲对象。

## 13. checkRoutingLoops：按 Received 数量检测转发循环

原文件 `internal/endpoint/smtp/session.go` L609-627：

```go
func (s *Session) checkRoutingLoops(header textproto.Header) error {
	// RFC 5321 Section 6.3:
	// >Simple counting of the number of "Received:" header fields in a
	// >message has proven to be an effective, although rarely optimal,
	// >method of detecting loops in mail systems.
	receivedCount := 0
	for f := header.FieldsByKey("Received"); f.Next(); {
		receivedCount++
	}
	if receivedCount > s.endp.maxReceived {
		return &exterrors.SMTPError{
			Code:         554,
			EnhancedCode: exterrors.EnhancedCode{5, 4, 6},
			Message:      fmt.Sprintf("Too many Received header fields (%d), possible forwarding loop", receivedCount),
		}
	}

	return nil
}
```

- 依据 RFC 5321 第 6.3 节的建议，统计消息头中 `Received` 字段数量。
- 超过 `max_received`（默认 50）时返回 554 5.4.6，提示 `Too many Received header fields, possible forwarding loop`。
- 该检查在 `DATA` 阶段、调用 `delivery.Body` 之前执行，因此既覆盖入站 25 端口，也覆盖 submission 与 LMTP；审计时大量 `Received` 头部被拒可能来自转发环路或刻意头部填充。

## 14. wrapErr：错误归一、消息 ID 追加与指标

原文件 `internal/endpoint/smtp/session.go` L629-702：

```go
func (endp *Endpoint) wrapErr(msgId string, mangleUTF8 bool, command string, err error) error {
	if err == nil {
		return nil
	}

	if errors.Is(err, context.DeadlineExceeded) {
		return &smtp.SMTPError{
			Code:         451,
			EnhancedCode: smtp.EnhancedCode{4, 4, 5},
			Message:      "High load, try again later",
		}
	}

	res := &smtp.SMTPError{
		Code:         554,
		EnhancedCode: smtp.EnhancedCodeNotSet,
		// Err on the side of caution if the error lacks SMTP annotations. If
		// we just pass the error text through, we might accidenetally disclose
		// details of server configuration.
		Message: "Internal server error",
	}

	if exterrors.IsTemporary(err) {
		res.Code = 451
	}

	ctxInfo := exterrors.Fields(err)
	ctxCode, ok := ctxInfo["smtp_code"].(int)
	if ok {
		res.Code = ctxCode
	}
	ctxEnchCode, ok := ctxInfo["smtp_enchcode"].(exterrors.EnhancedCode)
	if ok {
		res.EnhancedCode = smtp.EnhancedCode(ctxEnchCode)
	}
	ctxMsg, ok := ctxInfo["smtp_msg"].(string)
	if ok {
		res.Message = ctxMsg
	}

	var smtpErr *smtp.SMTPError
	if errors.As(err, &smtpErr) {
		endp.log.Printf("plain SMTP error returned, this is deprecated")
		res.Code = smtpErr.Code
		res.EnhancedCode = smtpErr.EnhancedCode
		res.Message = smtpErr.Message
	}

	if msgId != "" {
		res.Message += " (msg ID = " + msgId + ")"
	}

	failedCmds.WithLabelValues(endp.name, command, strconv.Itoa(res.Code),
		fmt.Sprintf("%d.%d.%d",
			res.EnhancedCode[0],
			res.EnhancedCode[1],
			res.EnhancedCode[2])).Inc()

	// INTERNATIONALIZATION: See RFC 6531 Section 3.7.4.1.
	if mangleUTF8 {
		b := strings.Builder{}
		b.Grow(len(res.Message))
		for _, ch := range res.Message {
			if ch > 128 {
				b.WriteRune('?')
			} else {
				b.WriteRune(ch)
			}
		}
		res.Message = b.String()
	}

	return res
}
```

- 超时错误（`context.DeadlineExceeded`）统一映射为 451 4.4.5 `High load, try again later`。
- 默认响应是 554 `Internal server error`，避免把内部错误文本直接回显；`exterrors.IsTemporary` 为真时基本码改为 451。
- 随后从错误字段读取 `smtp_code`、`smtp_enchcode`、`smtp_msg` 覆盖响应；若错误是直接返回的 `*smtp.SMTPError` 则兼容读取并打印弃用提示。
- 若存在消息 ID，响应文本追加 ` (msg ID = ...)`；每次失败累加 `failed_commands` 指标，标签为模块名、命令、基本码与增强码。
- 当 `mangleUTF8` 为真（非 SMTPUTF8 会话）时，把响应文本中码点大于 128 的字符替换为 `?`，满足 RFC 6531 对非 UTF-8 会话的要求。

## 15. submissionPrepare：提交端口的头部保底处理

原文件 `internal/endpoint/smtp/submission.go` L47-73：

```go
func (s *Session) submissionPrepare(msgMeta *module.MsgMetadata, header *textproto.Header) error {
	msgMeta.DontTraceSender = true

	if strings.EqualFold(header.Get("TLS-Required"), "No") {
		s.msgMeta.TLSRequireOverride = true
	}

	if header.Get("Message-ID") == "" {
		msgId, err := msgIDField()
		if err != nil {
			return errors.New("Message-ID generation failed")
		}
		s.log.Msg("adding missing Message-ID")
		header.Set("Message-ID", "<"+msgId+"@"+s.endp.serv.Domain+">")
	}

	if header.Get("From") == "" {
		return &exterrors.SMTPError{
			Code:         554,
			EnhancedCode: exterrors.EnhancedCode{5, 6, 0},
			Message:      "Message does not contain a From header field",
			Misc: map[string]interface{}{
				"modifier": "submission_prepare",
			},
		}
	}

```

- `submissionPrepare` 首先把 `msgMeta.DontTraceSender` 置为真，后续追踪与 `Received` 生成会据此区别对待提交端口。
- 若客户端发送 `TLS-Required: No`，则设置 `TLSRequireOverride`；结合后面的 `authorize_sender` 逻辑，提交端口可据此覆盖“必须 TLS”的约束，审计时应关注该头是否被恶意客户端滥用。
- 缺少 `Message-ID` 时用随机 UUID 补全并写入日志 `adding missing Message-ID`，格式为 `<uuid@服务器域>`。
- 缺少 `From` 头时直接返回 554 5.6.0；`Misc.modifier` 字段标记为 `submission_prepare`，便于从错误字段定位来源。

## 16. submissionPrepare：From 多地址与 Date 头修复

原文件 `internal/endpoint/smtp/submission.go` L121-144：

```go
	// https://tools.ietf.org/html/rfc5322#section-3.6.2
	// If From contains multiple addresses, Sender field must be present.
	if len(addrs) > 1 && header.Get("Sender") == "" {
		return &exterrors.SMTPError{
			Code:         554,
			EnhancedCode: exterrors.EnhancedCode{5, 6, 0},
			Message:      "Missing Sender header field",
			Misc: map[string]interface{}{
				"modifier": "submission_prepare",
				"from":     header.Get("From"),
			},
		}
	}

	dateHdr := header.Get("Date")
	if dateHdr == "" {
		s.log.Msg("adding missing Date header")
		header.Set("Date", now().UTC().Format(dateHeaderLayout))
	} else if _, err := parseMessageDateTime(dateHdr); err != nil {
		s.log.Msg("replacing malformed Date header", "date", dateHdr, "reason", err)
		header.Set("Date", now().UTC().Format(dateHeaderLayout))
	}

	return nil
```

- 依据 RFC 5322 第 3.6.2 节，`From` 含多个地址时必须存在 `Sender` 头，否则返回 554 5.6.0 `Missing Sender header field`。
- 缺失 `Date` 头时自动补当前 UTC 时间并记日志；存在但无法解析的 `Date` 会被替换为当前时间，日志字段保留原 `date` 与 `reason`。
- 这两类修补会改变客户端提交的原始消息头，审计时应在 `Received` 之外的日志（`adding missing Date header`、`replacing malformed Date header`）中留痕。

## 17. 管线启动：全局到来源层的事务状态

原文件 `internal/msgpipeline/msgpipeline.go` L145-182：

```go
func (dd *msgpipelineDelivery) start(ctx context.Context, msgMeta *module.MsgMetadata, mailFrom string) error {
	var err error

	if err := dd.checkRunner.checkConnSender(ctx, dd.d.globalChecks, mailFrom); err != nil {
		return err
	}

	if mailFrom, err = dd.initRunGlobalModifiers(ctx, msgMeta, mailFrom); err != nil {
		return err
	}

	sourceBlock, err := dd.srcBlockForAddr(ctx, mailFrom)
	if err != nil {
		return err
	}
	if sourceBlock.rejectErr != nil {
		dd.log.Debugf("sender %s rejected with error: %v", mailFrom, sourceBlock.rejectErr)
		return sourceBlock.rejectErr
	}
	dd.sourceBlock = sourceBlock

	if err := dd.checkRunner.checkConnSender(ctx, sourceBlock.checks, mailFrom); err != nil {
		return err
	}

	sourceModifiersState, err := sourceBlock.modifiers.ModStateForMsg(ctx, msgMeta)
	if err != nil {
		return err
	}
	mailFrom, err = sourceModifiersState.RewriteSender(ctx, mailFrom)
	if err != nil {
		return err
	}
	dd.sourceModifiersState = sourceModifiersState

	dd.sourceAddr = mailFrom
	return nil
}
```

- 先对全局检查器执行连接与发件人检查，再初始化全局修饰器状态并重写发件人地址。
- 然后用重写后的发件人地址匹配来源块（`srcBlockForAddr`）；若来源块本身就带拒绝错误，直接返回该错误（例如默认配置中对非本地发件人的 501 拒绝）。
- 来源块确定后，对来源块的检查器再执行一次连接与发件人检查，随后初始化来源块修饰器并再次重写发件人地址，最终记录 `sourceAddr`。
- 三层（global、source、per-rcpt）共享同一个检查运行器状态，后续收件人与正文检查在此基础上累积。

## 18. 来源块匹配：source_in 表优先，再看完整地址与域

原文件 `internal/msgpipeline/msgpipeline.go` L200-259：

```go
func (dd *msgpipelineDelivery) srcBlockForAddr(ctx context.Context, mailFrom string) (sourceBlock, error) {
	cleanFrom := mailFrom
	if mailFrom != "" {
		var err error
		cleanFrom, err = address.ForLookup(mailFrom)
		if err != nil {
			return sourceBlock{}, &exterrors.SMTPError{
				Code:         501,
				EnhancedCode: exterrors.EnhancedCode{5, 1, 7},
				Message:      "Unable to normalize the sender address",
				Err:          err,
			}
		}
	}

	for _, srcIn := range dd.d.sourceIn {
		_, ok, err := srcIn.t.Lookup(ctx, cleanFrom)
		if err != nil {
			dd.log.Error("source_in lookup failed", err, "key", cleanFrom)
			continue
		}
		if !ok {
			continue
		}
		return srcIn.block, nil
	}

	// First try to match against complete address.
	srcBlock, ok := dd.d.perSource[cleanFrom]
	if !ok {
		// Then try domain-only.
		_, domain, err := address.Split(cleanFrom)
		// mailFrom != "" is added as a special condition
		// instead of extending address.Split because ""
		// is not a valid RFC 282 address and only a special
		// value for SMTP.
		if err != nil && cleanFrom != "" {
			return sourceBlock{}, &exterrors.SMTPError{
				Code:         501,
				EnhancedCode: exterrors.EnhancedCode{5, 1, 3},
				Message:      "Invalid sender address",
				Err:          err,
				Reason:       "Can't extract local-part and host-part",
			}
		}

		// domain is already case-folded and normalized by the message source.
		srcBlock, ok = dd.d.perSource[domain]
		if !ok {
			// Fallback to the default source block.
			srcBlock = dd.d.defaultSource
			dd.log.Debugf("sender %s matched by default rule", mailFrom)
		} else {
			dd.log.Debugf("sender %s matched by domain rule '%s'", mailFrom, domain)
		}
	} else {
		dd.log.Debugf("sender %s matched by address rule '%s'", mailFrom, cleanFrom)
	}
	return srcBlock, nil
}
```

- 发件人先经 `address.ForLookup` 规范化；失败返回 501 5.1.7 `Unable to normalize the sender address`。
- 匹配顺序为：`source_in` 表（按表顺序依次查询，查询错误只记日志并继续）→ 完整地址键 `perSource[cleanFrom]` → 域键 `perSource[domain]` → `defaultSource`。
- 空发件人（退信）作为特例允许走查表；若地址无法拆分且非空，返回 501 5.1.3。
- 日志会记录命中的是地址规则、域规则还是默认规则；检测侧可借助 `sender ... matched by default rule` 调试日志判断是否存在“未明确列出域即落入默认策略”的宽松配置。

## 19. AddRcpt：收件人链路的多层检查与重写

原文件 `internal/msgpipeline/msgpipeline.go` L285-332：

```go
func (dd *msgpipelineDelivery) AddRcpt(ctx context.Context, to string, opts smtp.RcptOptions) error {
	if err := dd.checkRunner.checkRcpt(ctx, dd.d.globalChecks, to); err != nil {
		return err
	}
	if err := dd.checkRunner.checkRcpt(ctx, dd.sourceBlock.checks, to); err != nil {
		return err
	}

	originalTo := to

	newTo, err := dd.globalModifiersState.RewriteRcpt(ctx, to)
	if err != nil {
		return err
	}
	dd.log.Debugln("global rcpt modifiers:", to, "=>", newTo)
	resultTo := newTo
	newTo = []string{}

	for _, to = range resultTo {
		var tempTo []string
		tempTo, err = dd.sourceModifiersState.RewriteRcpt(ctx, to)
		if err != nil {
			return err
		}
		newTo = append(newTo, tempTo...)
	}
	dd.log.Debugln("per-source rcpt modifiers:", to, "=>", newTo)
	resultTo = newTo

	for _, to = range resultTo {
		wrapErr := func(err error) error {
			return exterrors.WithFields(err, map[string]interface{}{
				"effective_rcpt": to,
			})
		}

		rcptBlock, err := dd.rcptBlockForAddr(ctx, to)
		if err != nil {
			return wrapErr(err)
		}

		if rcptBlock.rejectErr != nil {
			return wrapErr(rcptBlock.rejectErr)
		}

		if err := dd.checkRunner.checkRcpt(ctx, rcptBlock.checks, to); err != nil {
			return wrapErr(err)
		}
```

- 收件人先分别经过全局与来源块的 RCPT 检查；随后先做全局收件人重写，把结果逐个送入来源块收件人重写。
- 对重写后的每个收件人：
  - 包装器会给错误添加 `effective_rcpt` 字段，标明实际生效的收件人地址。
  - 匹配目的地块（`rcptBlockForAddr`）；若块自带拒绝错误则直接返回。
  - 对目的地块检查器执行 RCPT 检查，再获取/初始化该块的修饰器状态。
- 后续代码继续执行目的地级 `RewriteRcpt`，并在 `OriginalRcpts` 中记录“重写后的地址 → 原始地址”的映射，供 DSN 与 LMTP 状态回报还原原始收件人（见 `StatusCollector` 的反向翻译）。

## 20. Body：先检查、再加 Received、再做 DMARC 判定与修饰签名

原文件 `internal/msgpipeline/msgpipeline.go` L385-435：

```go
func (dd *msgpipelineDelivery) Body(ctx context.Context, header textproto.Header, body buffer.Buffer) error {
	if err := dd.checkRunner.checkBody(ctx, dd.d.globalChecks, header, body); err != nil {
		return err
	}
	if err := dd.checkRunner.checkBody(ctx, dd.sourceBlock.checks, header, body); err != nil {
		return err
	}
	for blk := range dd.rcptModifiersState {
		if err := dd.checkRunner.checkBody(ctx, blk.checks, header, body); err != nil {
			return err
		}
	}

	if dd.d.FirstPipeline {
		// Add Received *after* checks to make sure they see the message literally
		// how we received it BUT place it below any other field that might be
		// added by applyResults (including Authentication-Results)
		// per recommendation in RFC 7001, Section 4 (see GH issue #135).
		received, err := target.GenerateReceived(ctx, dd.msgMeta, dd.d.Hostname, dd.msgMeta.OriginalFrom)
		if err != nil {
			return err
		}
		header.Add("Received", received)
	}

	if err := dd.checkRunner.applyResults(dd.d.Hostname, &header); err != nil {
		return err
	}

	// Run modifiers after Authentication-Results addition to make
	// sure signatures, etc will cover it.
	if err := dd.globalModifiersState.RewriteBody(ctx, &header, body); err != nil {
		return err
	}
	if err := dd.sourceModifiersState.RewriteBody(ctx, &header, body); err != nil {
		return err
	}
	for _, modifiers := range dd.rcptModifiersState {
		if err := modifiers.RewriteBody(ctx, &header, body); err != nil {
			return err
		}
	}

	for _, delivery := range dd.deliveries {
		if err := delivery.Body(ctx, header, body); err != nil {
			return err
		}
		dd.log.Debugf("delivery.Body ok, Delivery object = %T", delivery)
	}
	return nil
}
```

- 正文到达后依次执行全局、来源块、每个已激活目的地块的正文检查。
- 仅首层管线（`FirstPipeline`）添加 `Received` 头，且刻意放在检查之后（让检查看到原始消息）而在 `applyResults` 写入 `Authentication-Results` 之前（遵循 RFC 7001 第 4 节的头部顺序建议）。
- `applyResults` 统一处理隔离/拒绝与认证结果头；之后才运行全局、来源、目的地修饰器的 `RewriteBody`，因此 DKIM 签名可以覆盖 `Authentication-Results`。
- 最后把（可能已修改的）头部与正文交给本次投递涉及的所有目标投递对象。

## 21. runAndMergeResults：并发检查与隔离优先于拒绝

原文件 `internal/msgpipeline/check_runner.go` L163-239：

```go
func (cr *checkRunner) runAndMergeResults(states []module.CheckState, runner func(module.CheckState) module.CheckResult) error {
	data := struct {
		authResLock sync.Mutex
		headerLock  sync.Mutex

		quarantineErr    error
		quarantineCheck  string
		setQuarantineErr sync.Once

		rejectErr    error
		rejectCheck  string
		setRejectErr sync.Once

		wg sync.WaitGroup
	}{}

	for _, state := range states {
		data.wg.Add(1)
		go func() {
			defer func() {
				data.wg.Done()
				if err := recover(); err != nil {
					stack := debug.Stack()
					log.Printf("panic during check execution: %v\n%s", err, stack)
				}
			}()

			subCheckRes := runner(state)

			// We check the length because we don't want to take locks
			// when it is not necessary.
			if len(subCheckRes.AuthResult) != 0 {
				data.authResLock.Lock()
				cr.mergedRes.AuthResult = append(cr.mergedRes.AuthResult, subCheckRes.AuthResult...)
				data.authResLock.Unlock()
			}
			if subCheckRes.Header.Len() != 0 {
				data.headerLock.Lock()
				for field := subCheckRes.Header.Fields(); field.Next(); {
					formatted, err := field.Raw()
					if err != nil {
						cr.log.Error("malformed header field added by check", err)
					}
					cr.mergedRes.Header.AddRaw(formatted)
				}
				data.headerLock.Unlock()
			}

			if subCheckRes.Quarantine {
				data.setQuarantineErr.Do(func() {
					data.quarantineErr = subCheckRes.Reason
				})
			} else if subCheckRes.Reject {
				data.setRejectErr.Do(func() {
					data.rejectErr = subCheckRes.Reason
				})
			} else if subCheckRes.Reason != nil {
				// 'action ignore' case. There is Reason, but action.Apply set
				// both Reject and Quarantine to false. Log the reason for
				// purposes of deployment testing.
				cr.log.Error("no check action", subCheckRes.Reason)
			}
		}()
	}

	data.wg.Wait()
	if data.rejectErr != nil {
		return data.rejectErr
	}

	if data.quarantineErr != nil {
		cr.log.Error("quarantined", data.quarantineErr)
		cr.mergedRes.Quarantine = true
	}

	return nil
}
```

- 每个检查状态在独立 goroutine 中执行，带 `recover` 防止单个检查器崩溃拖垮进程；结果中的 `AuthResult` 与附加 `Header` 分别加锁合并。
- 动作合并顺序：若任一检查要求隔离（`Quarantine`），用 `sync.Once` 只保留第一个隔离原因；否则若要求拒绝（`Reject`），只保留第一个拒绝原因；若两者皆否但有原因，视为 `action ignore` 并记录 `no check action` 日志。
- 函数返回时：存在拒绝错误则优先返回拒绝（即使同时有隔离）；否则若有隔离原因则记录 `quarantined` 日志并设置 `mergedRes.Quarantine=true`。
- 由于拒绝先于隔离返回，管理员在排查“为何同时命中 SPF 隔离与 DKIM 拒绝却只看到拒绝”时，要理解这一合并优先级。

## 22. applyResults：DMARC 策略落地与 Authentication-Results

原文件 `internal/msgpipeline/check_runner.go` L293-344：

```go
func (cr *checkRunner) applyResults(hostname string, header *textproto.Header) error {
	if cr.mergedRes.Quarantine {
		cr.msgMeta.Quarantine = true
	}

	if cr.doDMARC {
		dmarcRes, policy := cr.dmarcVerify.Apply(cr.mergedRes.AuthResult)
		cr.mergedRes.AuthResult = append(cr.mergedRes.AuthResult, &dmarcRes.Authres)
		switch policy {
		case dmarc.PolicyReject:
			code := 550
			enchCode := exterrors.EnhancedCode{5, 7, 1}
			if dmarcRes.Authres.Value == authres.ResultTempError {
				code = 450
				enchCode[0] = 4
			}
			return &exterrors.SMTPError{
				Code:         code,
				EnhancedCode: enchCode,
				Message:      "DMARC check failed",
				CheckName:    "dmarc",
				Misc: map[string]interface{}{
					"reason":      dmarcRes.Authres.Reason,
					"dkim_res":    dmarcRes.DKIMResult.Value,
					"dkim_domain": dmarcRes.DKIMResult.Domain,
					"spf_res":     dmarcRes.SPFResult.Value,
					"spf_from":    dmarcRes.SPFResult.From,
				},
			}
		case dmarc.PolicyQuarantine:
			cr.msgMeta.Quarantine = true

			// Mimick the message structure for regular checks.
			cr.log.Msg("quarantined", "reason", dmarcRes.Authres.Reason, "check", "dmarc")
		}
	}

	// After results for all checks are checked, authRes will be populated with values
	// we should put into Authentication-Results header.
	if len(cr.mergedRes.AuthResult) != 0 {
		header.Add("Authentication-Results", authres.Format(hostname, cr.mergedRes.AuthResult))
	}

	for field := cr.mergedRes.Header.Fields(); field.Next(); {
		formatted, err := field.Raw()
		if err != nil {
			cr.log.Error("malformed header field added by check", err)
		}
		header.AddRaw(formatted)
	}
	return nil
}
```

- 若合并结果已含隔离，先把 `msgMeta.Quarantine` 置真（存储层据此投递到 Junk 等隔离邮箱）。
- 启用 DMARC 时调用 `dmarcVerify.Apply` 评估合并后的认证结果，并把 DMARC 结果追加进 `Authentication-Results`：
  - 策略为拒绝时：默认 550 5.7.1 `DMARC check failed`；若 DMARC 结果为临时错误（`ResultTempError`），基本码改为 450、增强码首段改为 4。
  - 拒绝错误的 `Misc` 字段携带 `reason`、`dkim_res`、`dkim_domain`、`spf_res`、`spf_from`、`check` 名称 `dmarc`。
  - 策略为隔离时：置 `msgMeta.Quarantine=true` 并记录 `quarantined` 日志（附带 `reason` 与 `check=dmarc`）。
- 最后用 `authres.Format` 把本次会话合并的全部认证结果写为 `Authentication-Results` 头，并附加各检查器提供的其他头部字段。

## 未覆盖范围与复验方法

本篇未覆盖：`go-smtp` 依赖库内部的命令解析与 DATA 读取细节；端点监听、TLS 包装、PROXY protocol 解析（见第 04、05 篇）；SMTP 检查器内部实现（SPF/DKIM/发件人授权分别见第 02、03 篇）；队列与远程投递（第 04 篇）；指标注册文件（第 05 篇）。

复验方法：在仓库专题目录下查看归档副本 `上游原文/Maddy-v0.9.8/internal/endpoint/smtp/`、`internal/msgpipeline/` 中对应文件与行号；或对固定提交 `7dce54f161a6048c53399dc34cc1825242ef58b3` 检出后按相同行号复核。节选范围可用 `sed -n '起,止p' 文件`（类 Unix）或编辑器行号跳转核对。
