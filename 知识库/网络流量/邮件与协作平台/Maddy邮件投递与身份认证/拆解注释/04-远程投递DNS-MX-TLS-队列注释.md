# 拆解注释 04：远程投递、DNS、MX 认证、TLS 与队列

固定上游：`https://github.com/foxcpp/maddy`，标签 `v0.9.8`，提交 `7dce54f161a6048c53399dc34cc1825242ef58b3`，许可 GPL-3.0（根目录 `COPYING`），取得日期 2026-12-21。以下节选均为该提交原文逐行摘录，行号与该提交一致。

本篇覆盖出站邮件的完整链路：`target.remote` 的策略与限流入口、DNS 规范化与 MX 查询、STARTTLS 回退与 MX 认证策略（MTA-STS、DANE、本地策略、REQUIRETLS）、连接池复用、`target.queue` 的磁盘队列/重试/DSN，以及 `Received` 头生成和 `auth forward` 凭据转发。

## 1. target.remote 配置：默认无 MX 认证策略与连接池参数

原文件 `internal/target/remote/remote.go` L103-188：

```go
func (rt *Target) Configure(inlineArgs []string, cfg *config.Map) error {
	if len(inlineArgs) != 0 {
		return errors.New("remote: inline arguments are not used")
	}

	if rt.extResolver == nil {
		rt.log.Msg("DNSSEC-aware resolver unavailable; falling back to standard library DNS")
	}
	var err error

	cfg.String("hostname", true, true, "", &rt.hostname)
	cfg.String("local_ip", false, false, "", &rt.localIP)
	cfg.Bool("force_ipv4", false, false, &rt.ipv4)
	cfg.Bool("debug", true, false, &rt.log.Debug)
	cfg.Custom("tls_client", true, false, func() (interface{}, error) {
		return &tls.Config{}, nil
	}, tls2.TLSClientBlock, &rt.tlsConfig)
	cfg.Custom("mx_auth", false, false, func() (interface{}, error) {
		// Default is "no policies" to follow the principles of explicit
		// configuration (if it is not requested - it is not done).
		return nil, nil
	}, func(cfg *config.Map, n config.Node) (interface{}, error) {
		// Module instance is &PolicyGroup.
		var p *PolicyGroup
		if err := modconfig.GroupFromNode("mx_auth", n.Args, n, cfg.Globals, &p); err != nil {
			return nil, err
		}
		return p.L, nil
	}, &rt.policies)
	cfg.Custom("limits", false, false, func() (interface{}, error) {
		return limits.Empty(rt.log.Sublogger("limits")), nil
	}, func(cfg *config.Map, n config.Node) (interface{}, error) {
		var g *limits.Group
		if err := modconfig.GroupFromNode("limits", n.Args, n, cfg.Globals, &g); err != nil {
			return nil, err
		}
		return g, nil
	}, &rt.limits)
	cfg.Bool("requiretls_override", false, true, &rt.allowSecOverride)
	cfg.Bool("relaxed_requiretls", false, true, &rt.relaxedREQUIRETLS)
	cfg.Int("conn_reuse_limit", false, false, 10, &rt.connReuseLimit)
	cfg.Duration("connect_timeout", false, false, 5*time.Minute, &rt.connectTimeout)
	cfg.Duration("command_timeout", false, false, 5*time.Minute, &rt.commandTimeout)
	cfg.Duration("submission_timeout", false, false, 5*time.Minute, &rt.submissionTimeout)

	poolCfg := pool.Config{
		MaxKeys:             5000,
		MaxConnsPerKey:      5,      // basically, max. amount of idle connections in cache
		MaxConnLifetimeSec:  150,    // 2.5 mins, half of recommended idle time from RFC 5321
		StaleKeyLifetimeSec: 60 * 4, // make sure that cleanup runs before recommended idle time from RFC 5321
	}
	cfg.Int("conn_max_idle_count", false, false, 5, &poolCfg.MaxConnsPerKey)
	cfg.Int64("conn_max_idle_time", false, false, 150, &poolCfg.MaxConnLifetimeSec)

	if _, err := cfg.Process(); err != nil {
		return err
	}
	rt.pool = pool.New(poolCfg)

	// INTERNATIONALIZATION: See RFC 6531 Section 3.7.1.
	rt.hostname, err = idna.ToASCII(rt.hostname)
	if err != nil {
		return fmt.Errorf("remote: cannot represent the hostname as an A-label name: %w", err)
	}

	if rt.localIP != "" {
		addr, err := net.ResolveTCPAddr("tcp", rt.localIP+":0")
		if err != nil {
			return fmt.Errorf("remote: failed to parse local IP: %w", err)
		}
		rt.dialer = (&net.Dialer{
			LocalAddr: addr,
		}).DialContext
	}
	if rt.ipv4 {
		dial := rt.dialer
		rt.dialer = func(ctx context.Context, network, addr string) (net.Conn, error) {
			if network == "tcp" {
				network = "tcp4"
			}
			return dial(ctx, network, addr)
		}
	}

	return nil
}
```

- `mx_auth` 默认返回空策略（注释强调“未要求就不做”）；若未启用 DNSSEC 感知解析器（`extResolver` 为空），启动时打印 `DNSSEC-aware resolver unavailable; falling back to standard library DNS`，DANE 因此无效。
- `tls_client` 是必需指令；`requiretls_override` 默认开启（允许带 `TLS-Required: No` 覆盖的邮件跳过策略），`relaxed_requiretls` 默认开启；`conn_reuse_limit` 默认 10；连接、命令、提交超时均默认 5 分钟。
- 连接池：`MaxKeys` 5000、`MaxConnsPerKey` 5、空闲连接寿命 150 秒、陈旧键清理 240 秒；`conn_max_idle_count` 默认绑定为 5。上游文档 `docs/reference/targets/remote.md` 记载的默认值与此不同（文档为 10），以源码为准。
- `hostname` 转 A-label；配置 `local_ip` 时限定拨号源地址；`force_ipv4` 把网络强制改为 `tcp4`。

## 2. StartDelivery：TLS-Required 覆盖与发件域限流

原文件 `internal/target/remote/remote.go` L221-283：

```go
func (rt *Target) StartDelivery(ctx context.Context, msgMeta *module.MsgMetadata, mailFrom string) (module.Delivery, error) {
	policies := make([]module.DeliveryMXAuthPolicy, 0, len(rt.policies))
	secOverride := false
	if !msgMeta.TLSRequireOverride || !rt.allowSecOverride {
		for _, p := range rt.policies {
			policies = append(policies, p.StartDelivery(msgMeta))
		}
	} else {
		secOverride = true
	}

	var (
		ratelimitDomain string
		err             error
	)
	// This will leave ratelimitDomain = "" for null return path which is fine
	// for purposes of ratelimiting.
	if mailFrom != "" {
		_, ratelimitDomain, err = address.Split(mailFrom)
		if err != nil {
			return nil, &exterrors.SMTPError{
				Code:         501,
				EnhancedCode: exterrors.EnhancedCode{5, 1, 8},
				Message:      "Malformed sender address",
				TargetName:   "remote",
				Err:          err,
			}
		}
	}

	// Domain is already should be normalized by the message source (e.g.
	// endpoint/smtp).
	region := trace.StartRegion(ctx, "remote/limits.Take")
	addr := net.IPv4(127, 0, 0, 1)
	if msgMeta.Conn != nil && msgMeta.Conn.RemoteAddr != nil {
		tcpAddr, ok := msgMeta.Conn.RemoteAddr.(*net.TCPAddr)
		if ok {
			addr = tcpAddr.IP
		}
	}
	if err := rt.limits.TakeMsg(ctx, addr, ratelimitDomain); err != nil {
		region.End()
		return nil, &exterrors.SMTPError{
			Code:         451,
			EnhancedCode: exterrors.EnhancedCode{4, 4, 5},
			Message:      "High load, try again later",
			Reason:       "Global limit timeout",
			TargetName:   "remote",
			Err:          err,
		}
	}
	region.End()

	return &remoteDelivery{
		rt:          rt,
		mailFrom:    mailFrom,
		msgMeta:     msgMeta,
		log:         target.DeliveryLogger(rt.log, msgMeta),
		connections: map[string]*mxConn{},
		policies:    policies,
		secOverride: secOverride,
	}, nil
}
```

- 若消息带 `TLSRequireOverride` 且配置允许 `requiretls_override`，则不启动任何 `mx_auth` 策略，并置 `secOverride = true`；后续提交/关闭阶段据此把连接排除出策略保护。
- 发件人拆域用于限流键（空发件人域为空），拆分失败返回 501 5.1.8；取连接远端 IP（本地生成或非 TCP 时用 127.0.0.1）调用 `limits.TakeMsg`。
- 限流获取失败（包括等待超时）返回 451 4.4.5 `High load, try again later`，原因 "Global limit timeout"；成功后返回 `remoteDelivery`。

## 3. AddRcpt：隔离邮件、特殊地址与首连接

原文件 `internal/target/remote/remote.go` L285-334：

```go
func (rd *remoteDelivery) AddRcpt(ctx context.Context, to string, opts smtp.RcptOptions) error {
	defer trace.StartRegion(ctx, "remote/AddRcpt").End()

	if rd.msgMeta.Quarantine {
		return &exterrors.SMTPError{
			Code:         550,
			EnhancedCode: exterrors.EnhancedCode{5, 7, 0},
			Message:      "Refusing to deliver a quarantined message",
			TargetName:   "remote",
		}
	}

	_, domain, err := address.Split(to)
	if err != nil {
		return err
	}

	// Special-case for <postmaster> address. If it is not handled by a rewrite rule before
	// - we should not attempt to do anything with it and reject it as invalid.
	if domain == "" {
		return &exterrors.SMTPError{
			Code:         550,
			EnhancedCode: exterrors.EnhancedCode{5, 1, 1},
			Message:      "<postmaster> address it no supported",
			TargetName:   "remote",
		}
	}

	if strings.HasPrefix(domain, "[") {
		return &exterrors.SMTPError{
			Code:         550,
			EnhancedCode: exterrors.EnhancedCode{5, 1, 1},
			Message:      "IP address literals are not supported",
			TargetName:   "remote",
		}
	}

	conn, err := rd.connectionForDomain(ctx, domain)
	if err != nil {
		return err
	}

	if err := conn.Rcpt(ctx, to, opts); err != nil {
		return moduleError(err)
	}
	conn.lastUseAt = time.Now()

	rd.recipients = append(rd.recipients, to)
	return nil
}
```

- 消息若已被标记隔离（`msgMeta.Quarantine`），对外投递一律返回 550 5.7.0 `Refusing to deliver a quarantined message`，避免把隔离邮件转发出去。
- 收件人无域（如 `<postmaster>` 未被重写规则处理）或域以 `[` 开头（IP 字面量）都返回 550 5.1.1。
- 其余情况调用 `connectionForDomain` 建立/复用连接并在该连接上执行 `RCPT`；失败经 `moduleError` 映射，成功记录使用时间与收件人。
- 连接是按目标域缓存的，同一收件域多个 RCPT 复用同一 `mxConn`，收件人列表在 `AddRcpt` 中逐个发送。

## 4. connect 前半：STARTTLS 失败与首次证书验证失败

原文件 `internal/target/remote/connect.go` L86-134：

```go
func (rd *remoteDelivery) connect(ctx context.Context, conn mxConn, host string, tlsCfg *tls.Config) (tlsLevel module.TLSLevel, tlsErr, err error) {
	tlsLevel = module.TLSAuthenticated
	if rd.rt.tlsConfig != nil {
		tlsCfg = rd.rt.tlsConfig.Clone()
		tlsCfg.ServerName = host
	}

	rd.log.DebugMsg("trying", "remote_server", host, "domain", conn.domain)

retry:
	// smtpconn.C default TLS behavior is not useful for us, we want to handle
	// TLS errors separately hence starttls=false.
	_, err = conn.Connect(ctx, config.Endpoint{
		Host: host,
		Port: smtpPort,
	}, false, nil)
	if err != nil {
		return module.TLSNone, nil, err
	}

	starttlsOk, _ := conn.Client().Extension("STARTTLS")
	if starttlsOk && tlsCfg != nil {
		if err := conn.Client().StartTLS(tlsCfg); err != nil {
			// Here we just issue STARTTLS command. If it fails for some
			// reason - this is either a connection problem or server actively
			// rejecting STARTTLS (despite advertising STARTTLS).
			// We err on the caution side here and do not perform any fallbacks.
			if err := conn.DirectClose(); err != nil {
				rd.log.Error("conn.DirectClose failed", err)
			}
			return module.TLSNone, nil, err
		}

		// TLS handshake is deferred to here, this is where we check errors and allow fallback.
		if err := conn.Client().Hello(rd.rt.hostname); err != nil {
			tlsErr = err

			// Attempt TLS without authentication. It is still better than
			// plaintext and we might be able to actually authenticate the
			// server using DANE-EE/DANE-TA later.
			//
			// Check tlsLevel is to avoid looping forever if the same verify
			// error happens with InsecureSkipVerify too (e.g. certificate is
			// *too* broken).
			if isVerifyError(err) && tlsLevel == module.TLSAuthenticated {
				rd.log.Error("TLS verify error, trying without authentication", err, "remote_server", host, "domain", conn.domain)
				tlsCfg.InsecureSkipVerify = true
				tlsLevel = module.TLSEncrypted

```

- 若配置了全局 `tls_client`，复制配置并把 `ServerName` 设为目标 MX 主机名；随后以 `starttls=false` 建立普通 SMTP 连接，由本函数自己控制 STARTTLS。
- 若服务端广告 `STARTTLS` 且存在 TLS 配置，则发送 `STARTTLS`；若该命令本身失败，直接关闭连接并返回错误（不做任何回退）。
- `Hello` 触发 TLS 握手；握手失败若是证书验证错误且当前级别为 `TLSAuthenticated`，记录 `TLS verify error, trying without authentication`，把 `InsecureSkipVerify` 置真、级别降为 `TLSEncrypted`，关闭连接后跳回重试。
- 后续代码（L137 起）会再次连接并以不校验证书的方式完成加密握手；若仍失败则继续降级为明文。

## 5. connect 后半：降级后的重试与明文回退

原文件 `internal/target/remote/connect.go` L137-158：

```go
				if err := conn.DirectClose(); err != nil {
					rd.log.Error("conn.DirectClose failed", err)
				}

				goto retry
			}

			rd.log.Error("TLS error, trying plaintext", err, "remote_server", host, "domain", conn.domain)
			tlsCfg = nil
			tlsLevel = module.TLSNone
			if err := conn.DirectClose(); err != nil {
				rd.log.Error("conn.DirectClose failed", err)
			}

			goto retry
		}
	} else {
		tlsLevel = module.TLSNone
	}

	return tlsLevel, tlsErr, nil
}
```

- 节选略去的两行是说明 go-smtp 验证错误粘滞问题的遗留标记注释（位于 L135-136）。
- 证书验证失败后，关闭当前连接并 `goto retry` 重新拨号；`tlsLevel` 已降为 `TLSEncrypted`，因此即使再次验证失败也不会无限循环，而是进入明文回退分支。
- 非验证类 TLS 错误（或已降级后仍失败）会记录 `TLS error, trying plaintext`，清空 `tlsCfg`、级别置 `TLSNone`，再次 `goto retry`。
- 若始发者未广告 STARTTLS 或没有 TLS 配置，则直接以 `TLSNone` 返回成功。由此 `connect` 本身不拒绝明文，是否允许明文完全由后续 `mx_auth` 策略决定。

## 6. attemptMX：按策略链检查 MX 与连接

原文件 `internal/target/remote/connect.go` L160-237：

```go
func (rd *remoteDelivery) attemptMX(ctx context.Context, conn *mxConn, record *net.MX) error {
	mxLevel := module.MXNone

	connCtx, cancel := context.WithCancel(ctx)
	// Cancel async policy lookups if rd.connect fails.
	defer cancel()

	for i, p := range rd.policies {
		policyLevel, err := p.CheckMX(connCtx, mxLevel, conn.domain, record.Host, conn.dnssecOk)
		if err != nil {
			rd.log.Error("mx_auth policy rejected MX", err,
				"policy", module.DisplayName(rd.rt.policies[i]),
				"domain", conn.domain,
				"remote_server", record.Host,
				"effective_mx_level", mxLevel.String())

			return err
		}
		if policyLevel > mxLevel {
			rd.log.Msg("MX security level increased by policy",
				"policy", module.DisplayName(rd.rt.policies[i]),
				"domain", conn.domain,
				"remote_server", record.Host,
				"previous_mx_level", mxLevel.String(),
				"mx_level", policyLevel.String())

			mxLevel = policyLevel
		}

		p.PrepareConn(ctx, record.Host)
	}

	tlsLevel, tlsErr, err := rd.connect(connCtx, *conn, record.Host, rd.rt.tlsConfig)
	if err != nil {
		return err
	}

	// Make decision based on the policy and connection state.
	//
	// Note: All policy errors are marked as temporary to give the local admin
	// chance to troubleshoot them without losing messages.

	tlsState, _ := conn.Client().TLSConnectionState()
	for i, p := range rd.policies {
		policyLevel, err := p.CheckConn(connCtx, mxLevel, tlsLevel, conn.domain, record.Host, tlsState)
		if err != nil {
			err = exterrors.WithFields(err, map[string]any{"tls_err": tlsErr})
			rd.log.DebugMsg("mx_auth policy rejected connection",
				"err", err,
				"policy", module.DisplayName(rd.rt.policies[i]),
				"domain", conn.domain,
				"remote_server", record.Host,
				"effective_mx_level", mxLevel.String(),
				"effective_tls_level", tlsLevel.String())

			rd.closeConn(conn)
			return err
		}
		if policyLevel > tlsLevel {
			rd.log.Msg("TLS security level increased by mx_auth policy",
				"policy", module.DisplayName(rd.rt.policies[i]),
				"domain", conn.domain,
				"remote_server", record.Host,
				"previous_tls_level", tlsLevel.String(),
				"tls_level", policyLevel.String())

			tlsLevel = policyLevel
		}
	}

	conn.mxLevel = mxLevel
	conn.tlsLevel = tlsLevel

	mxLevelCnt.WithLabelValues(rd.rt.Name(), mxLevel.String()).Inc()
	tlsLevelCnt.WithLabelValues(rd.rt.Name(), tlsLevel.String()).Inc()

	return nil
}
```

- 对每个 MX，先依次调用各策略的 `CheckMX`：任何策略返回错误即终止并记录 `mx_auth policy rejected MX`；若策略返回值高于当前 `mxLevel` 则提升级别并记录日志；每次检查后调用 `PrepareConn` 预取连接所需数据（如 DANE 的 TLSA）。
- 实际建立连接后，再依次调用各策略的 `CheckConn`：拒绝时把 `tls_err` 加入错误字段并关闭连接；通过时可按策略返回值提升 `tlsLevel`。
- 最终把 `mxLevel`/`tlsLevel` 写入连接并累加 `mx_level`、`tls_level` 指标；日志与 `Misc` 字段保留有效级别，便于追查降级发生在哪一步。
- 源码注释声称所有策略错误都被标记为临时错误，以便管理员排障而不丢邮件；但各策略实现并不一致：`local_policy` 与 MTA-STS 的 `CheckConn` 返回 451（临时），而 MTA-STS 的 `CheckMX` 与 `verifyDANE` 返回 550 5.7.0（永久）。队列重试以 `Temporary()` 为准，需逐策略核对。

## 7. connectionForDomain：连接池、REQUIRETLS 与目标限流

原文件 `internal/target/remote/connect.go` L249-336：

```go
func (rd *remoteDelivery) connectionForDomain(ctx context.Context, domain string) (*mxConn, error) {
	if c, ok := rd.connections[domain]; ok {
		return c, nil
	}

	pooledConn, err := rd.rt.pool.Get(ctx, domain)
	if err != nil {
		return nil, err
	}

	var conn *mxConn
	// Ignore pool for connections with REQUIRETLS to avoid "pool poisoning"
	// where attacker can make messages indeliverable by forcing reuse of old
	// connection with weaker security.
	if pooledConn != nil && !rd.msgMeta.SMTPOpts.RequireTLS {
		conn = pooledConn.(*mxConn)
		rd.log.Msg("reusing cached connection", "domain", domain, "transactions_counter", conn.transactions,
			"local_addr", conn.LocalAddr(), "remote_addr", conn.RemoteAddr())
	} else {
		rd.log.DebugMsg("opening new connection", "domain", domain, "cache_ignored", pooledConn != nil)
		conn, err = rd.newConn(ctx, domain)
		if err != nil {
			return nil, err
		}
	}

	if rd.msgMeta.SMTPOpts.RequireTLS {
		if conn.tlsLevel < module.TLSAuthenticated {
			rd.closeConn(conn)
			return nil, &exterrors.SMTPError{
				Code:         550,
				EnhancedCode: exterrors.EnhancedCode{5, 7, 30},
				Message:      "TLS it not available or unauthenticated but required (REQUIRETLS)",
				Misc: map[string]any{
					"tls_level":     conn.tlsLevel,
					"domain":        domain,
					"remote_server": conn.ServerName(),
				},
			}
		}
		if conn.mxLevel < module.MX_MTASTS {
			rd.closeConn(conn)
			return nil, &exterrors.SMTPError{
				Code:         550,
				EnhancedCode: exterrors.EnhancedCode{5, 7, 30},
				Message:      "Failed to establish the MX record authenticity (REQUIRETLS)",
				Misc: map[string]any{
					"mx_level":      conn.mxLevel,
					"domain":        domain,
					"remote_server": conn.ServerName(),
				},
			}
		}
	}

	region := trace.StartRegion(ctx, "remote/limits.TakeDest")
	if err := rd.rt.limits.TakeDest(ctx, domain); err != nil {
		region.End()
		rd.closeConn(conn)
		return nil, err
	}
	region.End()
	conn.takeDest = true

	// Relaxed REQUIRETLS mode is not conforming to the specification strictly
	// but allows to start deploying client support for REQUIRETLS without the
	// requirement for servers in the whole world to support it. The assumption
	// behind it is that MX for the recipient domain is the final destination
	// and all other forwarders behind it already have secure connection to
	// each other. Therefore it is enough to enforce strict security only on
	// the path to the MX even if it does not support the REQUIRETLS to propagate
	// this requirement further.
	if ok, _ := conn.Client().Extension("REQUIRETLS"); rd.rt.relaxedREQUIRETLS && !ok {
		rd.log.Msg("reset REQUIRETLS due to relaxed_requiretls and missing extension support",
			"domain", domain, "remote_server", conn.ServerName())

		rd.msgMeta.SMTPOpts.RequireTLS = false
	}

	if err := conn.Mail(ctx, rd.mailFrom, rd.msgMeta.SMTPOpts); err != nil {
		rd.closeConn(conn)
		return nil, err
	}
	conn.lastUseAt = time.Now()

	rd.connections[domain] = conn
	return conn, nil
}
```

- 同一投递内按域缓存连接；连接池取到空闲连接时，只要消息未要求 REQUIRETLS 就直接复用，并记录 `reusing cached connection`（含事务计数与本地/远端地址）。
- 注释指出忽略 REQUIRETLS 连接池是为了避免“连接池投毒”：攻击者可能让后续更高安全要求的邮件被迫复用较弱安全级别的旧连接。
- 对 REQUIRETLS 邮件：连接 `tlsLevel` 必须达到 `authenticated`，否则返回 550 5.7.30；`mxLevel` 必须达到 `MX_MTASTS`，否则同样 550 5.7.30（`Misc` 带级别、域、远端服务器）。
- 获取目的地限流 `limits.TakeDest` 后调用 `MAIL FROM`；若 `relaxed_requiretls` 开启且服务端未提供 `REQUIRETLS` 扩展，会清除消息的 `RequireTLS` 标记并记录日志（注释说明这是便于逐步部署的宽松模式，不完全符合规范）。

## 8. lookupMX：DNSSEC 感知查询、优先级排序与 A/AAAA 回退

原文件 `internal/target/remote/connect.go` L411-444：

```go
func (rd *remoteDelivery) lookupMX(ctx context.Context, domain string) (dnssecOk bool, records []*net.MX, err error) {
	if rd.rt.extResolver != nil {
		dnssecOk, records, err = rd.rt.extResolver.AuthLookupMX(context.Background(), domain)
	} else {
		records, err = rd.rt.resolver.LookupMX(ctx, dns.FQDN(domain))
	}
	if err != nil {
		reason, misc := exterrors.UnwrapDNSErr(err)
		return false, nil, &exterrors.SMTPError{
			Code:         exterrors.SMTPCode(err, 451, 554),
			EnhancedCode: exterrors.SMTPEnchCode(err, exterrors.EnhancedCode{0, 4, 4}),
			Message:      "MX lookup error",
			TargetName:   "remote",
			Reason:       reason,
			Err:          err,
			Misc:         misc,
		}
	}

	sort.Slice(records, func(i, j int) bool {
		return records[i].Pref < records[j].Pref
	})

	// Fallback to A/AAA RR when no MX records are present as
	// required by RFC 5321 Section 5.1.
	if len(records) == 0 {
		records = append(records, &net.MX{
			Host: domain,
			Pref: 0,
		})
	}

	return dnssecOk, records, err
}
```

- 若存在扩展解析器则调用 `AuthLookupMX`，同时得到 DNSSEC 认证标志 `dnssecOk`；否则回退普通解析器的 `LookupMX`，`dnssecOk` 为假。
- 查询出错统一包装为 `MX lookup error`；基本码由错误临时性决定（451 或 554），增强码模板为 0.4.4，并附带原因与 DNS 细节。
- 返回记录按优先级 `Pref` 升序排序；若没有任何 MX 记录，按 RFC 5321 第 5.1 节回退为“把域名本身当作 MX（Pref=0）”，由后续拨号使用 A/AAAA 地址完成投递。
- 注意 `lookupMX` 的 SIG 分支（见第 6 节 `newConn`）对空 MX（`.`）返回 556 5.1.10，对全部 MX 失败返回“无可用 MX”，而不是回退 A 记录。

## 9. MTA-STS 策略：非强制模式告警与强制模式连接检查

原文件 `internal/target/remote/security.go` L177-232：

```go
func (c *mtastsDelivery) CheckMX(ctx context.Context, mxLevel module.MXLevel, domain, mx string, dnssec bool) (module.MXLevel, error) {
	policyI, err := c.policyFut.GetContext(ctx)
	if err != nil {
		c.log.DebugMsg("MTA-STS error", "err", err)
		return module.MXNone, nil
	}
	policy := policyI.(*mtasts.Policy)

	if !policy.Match(mx) {
		if policy.Mode == mtasts.ModeEnforce {
			return module.MXNone, &exterrors.SMTPError{
				Code:         550,
				EnhancedCode: exterrors.EnhancedCode{5, 7, 0},
				Message:      "Failed to establish the MX record authenticity (MTA-STS)",
			}
		}
		c.log.Msg("MX does not match published non-enforced MTA-STS policy", "mx", mx, "domain", c.domain)
		return module.MXNone, nil
	}
	return module.MX_MTASTS, nil
}

func (c *mtastsDelivery) CheckConn(ctx context.Context, mxLevel module.MXLevel, tlsLevel module.TLSLevel, domain, mx string, tlsState tls.ConnectionState) (module.TLSLevel, error) {
	policyI, err := c.policyFut.GetContext(ctx)
	if err != nil {
		c.c.log.DebugMsg("MTA-STS error", "err", err)
		return module.TLSNone, nil
	}
	policy := policyI.(*mtasts.Policy)

	if policy.Mode != mtasts.ModeEnforce {
		return module.TLSNone, nil
	}

	if !tlsState.HandshakeComplete {
		return module.TLSNone, &exterrors.SMTPError{
			Code:         451,
			EnhancedCode: exterrors.EnhancedCode{4, 7, 1},
			Message:      "TLS is required but unavailable or failed (MTA-STS)",
		}
	}

	if tlsState.VerifiedChains == nil {
		return module.TLSNone, &exterrors.SMTPError{
			Code:         451,
			EnhancedCode: exterrors.EnhancedCode{4, 7, 1},
			Message: "Recipient server TLS certificate is not trusted but " +
				"authentication is required by MTA-STS",
			Misc: map[string]interface{}{
				"tls_level": tlsLevel,
			},
		}
	}

	return module.TLSNone, nil
}
```

- 策略对象在 `PrepareDomain` 中异步获取域名的 MTA-STS 策略；`CheckMX` 时若取策略失败只记调试日志并按无策略放行。
- MX 不匹配策略时：`enforce` 模式返回 550 5.7.0 `Failed to establish the MX record authenticity (MTA-STS)`；非强制模式仅记录 `MX does not match published non-enforced MTA-STS policy` 并放行（该日志引用 `c.domain`，而 `PrepareDomain` 未见给该字段赋值，且 `CheckConn` 使用了 `c.c.log` 而非投递日志器，属于上游诊断信息不完整的实现细节）。
- MX 匹配则提升 MX 级别为 `MX_MTASTS`（策略内部权重为 10，配置默认 `cache=fs`、`fs_dir=mtasts_cache`，后台每 12 小时刷新一次）。
- `CheckConn` 仅对 `enforce` 模式生效：未完成 TLS 握手，或 `VerifiedChains` 为空（使用了 `InsecureSkipVerify`/证书不受信），都返回 451 4.7.1（临时错误），迫使队列重试而不是明文/不认证投递。

## 10. 本地策略：默认最低 TLS 加密与可配置 MX 最低级别

原文件 `internal/target/remote/security.go` L553-631：

```go
func (c *localPolicy) Configure(inlineArgs []string, cfg *config.Map) error {
	var (
		minTLSLevel string
		minMXLevel  string
	)

	cfg.Enum("min_tls_level", false, false,
		[]string{"none", "encrypted", "authenticated"}, "encrypted", &minTLSLevel)
	cfg.Enum("min_mx_level", false, false,
		[]string{"none", "mtasts", "dnssec"}, "none", &minMXLevel)
	if _, err := cfg.Process(); err != nil {
		return err
	}

	// Enum checks the value against allowed list, no 'default' necessary.
	switch minTLSLevel {
	case "none":
		c.minTLSLevel = module.TLSNone
	case "encrypted":
		c.minTLSLevel = module.TLSEncrypted
	case "authenticated":
		c.minTLSLevel = module.TLSAuthenticated
	}
	switch minMXLevel {
	case "none":
		c.minMXLevel = module.MXNone
	case "mtasts":
		c.minMXLevel = module.MX_MTASTS
	case "dnssec":
		c.minMXLevel = module.MX_DNSSEC
	}

	c.log.DebugMsg("local MX authentication policy configured",
		"policy", module.DisplayName(c),
		"min_tls_level", c.minTLSLevel.String(),
		"min_mx_level", c.minMXLevel.String())

	return nil
}

func (l *localPolicy) StartDelivery(msgMeta *module.MsgMetadata) module.DeliveryMXAuthPolicy {
	return l
}

func (l *localPolicy) Reset(*module.MsgMetadata)                        {}
func (l *localPolicy) PrepareDomain(ctx context.Context, domain string) {}
func (l *localPolicy) PrepareConn(ctx context.Context, mx string)       {}

func (l *localPolicy) CheckMX(ctx context.Context, mxLevel module.MXLevel, domain, mx string, dnssec bool) (module.MXLevel, error) {
	if mxLevel < l.minMXLevel {
		return module.MXNone, &exterrors.SMTPError{
			// Err on the side of caution if policy evaluation was messed up by
			// a temporary error (we can't know with the current design).
			Code:         451,
			EnhancedCode: exterrors.EnhancedCode{4, 7, 0},
			Message:      "Failed to establish the MX record authenticity",
			Misc: map[string]interface{}{
				"mx_level":          mxLevel,
				"required_mx_level": l.minMXLevel,
			},
		}
	}
	return module.MXNone, nil
}

func (l *localPolicy) CheckConn(ctx context.Context, mxLevel module.MXLevel, tlsLevel module.TLSLevel, domain, mx string, tlsState tls.ConnectionState) (module.TLSLevel, error) {
	if tlsLevel < l.minTLSLevel {
		return module.TLSNone, &exterrors.SMTPError{
			Code:         451,
			EnhancedCode: exterrors.EnhancedCode{4, 7, 1},
			Message:      "TLS it not available or unauthenticated but required (local policy)",
			Misc: map[string]any{
				"tls_level":          tlsLevel,
				"required_tls_level": l.minTLSLevel,
			},
		}
	}
	return module.TLSNone, nil
}
```

- `mx_auth.local_policy` 的 `min_tls_level` 默认 `encrypted`、`min_mx_level` 默认 `none`；权重 1000，位于策略链末尾用于最终兜底。
- `CheckMX`：若已建立的 MX 级别低于配置要求，返回 451 4.7.0 `Failed to establish the MX record authenticity`，`Misc` 带当前与要求级别；注释说明这是为在临时错误导致级别不确定时保守处理。
- `CheckConn`：若 TLS 级别低于配置要求，返回 451 4.7.1 `TLS it not available or unauthenticated but required (local policy)`（原文拼写如此）。
- 默认配置下，任何未加密（`TLSNone`）连接都会被本地策略以 451 拒绝，而 `encrypted`（含 `InsecureSkipVerify`）即可通过；要强制证书验证需设为 `authenticated`。

## 11. verifyDANE：TLSA 校验与对 PKIX 结论的覆盖

原文件 `internal/target/remote/dane.go` L40-158：

```go
func verifyDANE(recs []dns.TLSA, connState tls.ConnectionState) (overridePKIX bool, err error) {
	tlsErr := &exterrors.SMTPError{
		Code:         550,
		EnhancedCode: exterrors.EnhancedCode{5, 7, 1},
		Message:      "TLS is required but unsupported or failed (enforced by DANE)",
		TargetName:   "remote",
		Misc: map[string]interface{}{
			"remote_server": connState.ServerName,
		},
	}

	// See https://tools.ietf.org/html/rfc7672#section-2.2 for requirements of
	// TLS discovery.
	// We assume upstream resolver will generate an error if the DNSSEC
	// signature is bogus so this case is "DNSSEC-authenticated denial of existence".
	if len(recs) == 0 {
		return false, nil
	}

	// Require TLS even if all records are not usable, per Section 2.2 of RFC 7672.
	if !connState.HandshakeComplete {
		return false, tlsErr
	}

	// Ignore invalid records.
	var (
		eeRecs []dns.TLSA
		taRecs []dns.TLSA
	)
	for _, rec := range recs {
		switch rec.MatchingType {
		case 0, 1, 2:
		default:
			continue
		}
		switch rec.Selector {
		case 0, 1:
		default:
			continue
		}

		switch rec.Usage {
		case 2:
			taRecs = append(taRecs, rec)
		case 3:
			eeRecs = append(eeRecs, rec)
		default:
			continue
		}
	}

	// Authentication is not required if all records are unusable, see
	// RFC 7672 Section 2.1.1.
	if len(eeRecs) == 0 && len(taRecs) == 0 {
		return false, nil
	}

	for _, rec := range eeRecs {
		if rec.Verify(connState.PeerCertificates[0]) == nil {
			// https://tools.ietf.org/html/rfc7672#section-3.1.1
			// - SAN/CN are not considered.
			// - Expired certificates are fine too.
			return true, nil
		}
	}

	// Don't bother building a temporary certificate pool if there are no
	// records to check.
	if len(taRecs) == 0 {
		return true, &exterrors.SMTPError{
			Code:         550,
			EnhancedCode: exterrors.EnhancedCode{5, 7, 0},
			Message:      "No matching TLSA records",
			TargetName:   "remote",
			Misc: map[string]interface{}{
				"remote_server": connState.ServerName,
			},
		}
	}

	// Collect certificates presented by the server as possible intermediates.
	// Add all certificates from the chain that match any record to the root
	// pool.
	opts := x509.VerifyOptions{
		DNSName:       connState.ServerName,
		Intermediates: x509.NewCertPool(),
		Roots:         x509.NewCertPool(),
		CurrentTime:   verifyDANETime,
	}
	for _, cert := range connState.PeerCertificates {
		root := false
		for _, rec := range taRecs {
			if cert.IsCA && rec.Verify(cert) == nil {
				opts.Roots.AddCert(cert)
				root = true
			}
		}
		if !root {
			opts.Intermediates.AddCert(cert)
		}
	}

	// ... then run the standard X.509 verification. This will verify that the
	// server certificate chains to any of asserted TA certificates.
	if _, err := connState.PeerCertificates[0].Verify(opts); err == nil {
		return true, nil
	}

	// There are valid records, but none matched.
	return false, &exterrors.SMTPError{
		Code:         550,
		EnhancedCode: exterrors.EnhancedCode{5, 7, 0},
		Message:      "No matching TLSA records",
		TargetName:   "remote",
		Misc: map[string]interface{}{
			"remote_server": connState.ServerName,
		},
	}
}
```

- 没有 TLSA 记录时返回 `overridePKIX=false, err=nil`（不强制 TLS）；一旦存在任何 TLSA 记录但未完成 TLS 握手，返回 550 5.7.1 `TLS is required but unsupported or failed (enforced by DANE)`。
- 只接受匹配类型 0/1/2、选择器 0/1、用途 2（TA）与 3（EE）；其他记录忽略。若过滤后没有可用记录，按 RFC 7672 第 2.1.1 节不要求认证并放行。
- 先用 EE 记录逐一匹配服务端叶子证书：匹配成功即返回 `overridePKIX=true`（不检查 SAN/CN，也允许过期证书）。
- 若只有 TA 记录或 EE 未匹配：把证书链中满足任一 TA 记录且为 CA 的证书加入临时根池，其余加入中间证书池，再走标准 X.509 校验；成功返回 `overridePKIX=true`，否则返回 550 5.7.0 `No matching TLSA records`。
- 该函数返回的 `overridePKIX=true` 会在策略层把 TLS 级别提升为 `authenticated`，即 DANE 可以“救回”此前 PKIX 验证失败而降级的连接。

## 12. 队列配置：重试参数与退避基础值

原文件 `internal/target/queue/queue.go` L203-244：

```go
func (q *Queue) Configure(inlineArgs []string, cfg *config.Map) error {
	switch len(inlineArgs) {
	case 0:
		// Not inline definition.
	case 1:
		q.location = inlineArgs[0]
	default:
		return errors.New("queue: wrong amount of inline arguments")
	}

	cfg.Bool("debug", true, false, &q.log.Debug)
	cfg.Int("max_tries", false, false, 20, &q.maxTries)
	cfg.Int("max_parallelism", false, false, 16, &q.maxParallelism)
	cfg.Duration("post_init_delay", false, false, q.postInitDelay, &q.postInitDelay)
	cfg.Duration("initial_retry_time", false, false, q.initialRetryTime, &q.initialRetryTime)
	cfg.Float("retry_time_scale", false, false, q.retryTimeScale, &q.retryTimeScale)
	cfg.String("location", false, false, q.location, &q.location)
	cfg.Custom("target", false, true, nil, modconfig.DeliveryDirective, &q.Target)
	cfg.String("hostname", true, true, "", &q.hostname)
	cfg.String("autogenerated_msg_domain", true, false, "", &q.autogenMsgDomain)
	cfg.Custom("bounce", false, false, nil, func(m *config.Map, node config.Node) (interface{}, error) {
		return msgpipeline.New(m.Globals, node.Children)
	}, &q.dsnPipeline)
	if _, err := cfg.Process(); err != nil {
		return err
	}

	if q.dsnPipeline != nil {
		if q.autogenMsgDomain == "" {
			return errors.New("queue: autogenerated_msg_domain is required if bounce {} is specified")
		}

		q.dsnPipeline.(*msgpipeline.MsgPipeline).Hostname = q.hostname
		q.dsnPipeline.(*msgpipeline.MsgPipeline).Log = q.log.Sublogger("pipeline")
	}
	if q.location == "" && q.name == "" {
		return errors.New("queue: need explicit location directive or inline argument if defined inline")
	}
	if q.location == "" {
		q.location = filepath.Join(config.StateDirectory, q.name)
	}

```

- 队列路径可来自内联参数或 `location` 指令；两者皆无时，若实例有名称则默认用状态目录下的同名子目录；最后创建目录（未检查写权限）。
- 默认重试参数：`max_tries` 20、`max_parallelism` 16、`post_init_delay` 10 秒、`initial_retry_time` 5 分钟、`retry_time_scale` 1.25。
- `target` 为必需指令；`hostname` 为必需；配置 `bounce {}` 时必须提供 `autogenerated_msg_domain`，DSN 管线的 `Hostname` 与日志器在此处初始化。
- 重试延迟在 `retryDelay` 中按 `initial_retry_time * retry_time_scale^(tries-1)` 计算，即首次重试间隔 5 分钟，随后按 1.25 倍递增。

## 13. tryDelivery：逐收件人结果、退避重排与 DSN 触发

原文件 `internal/target/queue/queue.go` L392-475：

```go
func (q *Queue) tryDelivery(ctx context.Context, meta *QueueMetadata, header textproto.Header, body buffer.Buffer) {
	dl := target.DeliveryLogger(q.log, meta.MsgMeta)

	partialErr := q.deliver(ctx, meta, header, body)
	dl.Debugf("errors: %v", partialErr.Errs)

	// While iterating the list of recipients we also pick the smallest tries count
	// and use it to calculate the delay for the next attempt.
	smallestTriesCount := 999999

	if meta.TriesCount == nil {
		meta.TriesCount = make(map[string]int)
	}

	// Check attempted recipients and corresponding errors.
	// Split list into two parts: recipients that should be retried (newRcpts)
	// and recipients DSN will be generated for.
	newRcpts := make([]string, 0, len(partialErr.Errs))
	failedRcpts := make([]string, 0, len(partialErr.Errs))
	for _, rcpt := range meta.To {
		rcptErr, ok := partialErr.Errs[rcpt]
		if !ok {
			dl.Msg("delivered", "rcpt", rcpt, "attempt", meta.TriesCount[rcpt]+1)
			continue
		}

		// Save last error (either temporary or permanent) for reporting in the DSN.
		dl.Error("delivery attempt failed", rcptErr, "rcpt", rcpt)
		meta.RcptErrs[rcpt] = toSMTPErr(rcptErr)

		temporary := exterrors.IsTemporaryOrUnspec(rcptErr)
		if !temporary || meta.TriesCount[rcpt]+1 >= q.maxTries {
			delete(meta.TriesCount, rcpt)
			dl.Msg("not delivered, permanent error", "rcpt", rcpt)
			failedRcpts = append(failedRcpts, rcpt)
			continue
		}

		// Temporary error, increase tries counter and requeue.
		meta.TriesCount[rcpt]++
		newRcpts = append(newRcpts, rcpt)

		// See smallestTriesCount comment.
		if count := meta.TriesCount[rcpt]; count < smallestTriesCount {
			smallestTriesCount = count
		}
	}

	// Generate DSN for recipients that failed permanently this time.
	if len(failedRcpts) != 0 {
		q.emitDSN(meta, header, failedRcpts)
	}
	// No recipients to try, either all failed or all succeeded.
	if len(newRcpts) == 0 {
		q.removeFromDisk(meta.MsgMeta)
		return
	}

	meta.To = newRcpts
	meta.LastAttempt = time.Now()

	if err := q.updateMetadataOnDisk(meta); err != nil {
		dl.Error("meta-data update", err)
	}

	// Delay between retries grows exponentially, the formula is:
	// initialRetryTime * retryTimeScale ^ (smallestTriesCount - 1)
	dl.Debugf("delay: %v * %v ^ (%v - 1)", q.initialRetryTime, q.retryTimeScale, smallestTriesCount)
	nextTryTime := time.Now().Add(q.retryDelay(smallestTriesCount))
	dl.Msg("will retry",
		"attempts_count", meta.TriesCount,
		"next_try_delay", time.Until(nextTryTime),
		"rcpts", meta.To)

	q.wheel.Add(nextTryTime, queueSlot{
		ID: meta.MsgMeta.ID,

		// Do not keep (meta-)data in memory to reduce usage.  At this point,
		// it is safe on disk and next try will reread it.
		Meta: nil,
		Hdr:  nil,
		Body: nil,
	})
}
```

- 调用 `deliver` 得到逐收件人错误映射；遍历 `meta.To`：无错误的收件人记录 `delivered`（带尝试次数）；有错误的记录 `delivery attempt failed`（错误级别日志）并把错误转成 SMTP 错误存入 `RcptErrs`。
- 对失败收件人：若错误非临时、或尝试次数加一已达到 `max_tries`，删除计数并归入 `failedRcpts`（永久失败）；否则计数加一，加入待重试列表 `newRcpts`，并记录最小计数用于计算下一轮延迟。
- 有永久失败收件人时调用 `emitDSN` 生成退信；若没有收件人需要重试，则从磁盘删除该消息；否则更新磁盘元数据并计算下一次时间、加入时间轮。
- 日志 `will retry` 含 `attempts_count`、`next_try_delay`、`rcpts`；时间轮条目有意不保留元数据/正文指针，下一轮从磁盘重新读取以节省内存。

## 14. updateMetadataOnDisk：队列元数据不落盘连接凭据

原文件 `internal/target/queue/queue.go` L823-864：

```go
func (q *Queue) updateMetadataOnDisk(meta *QueueMetadata) error {
	metaPath := filepath.Join(q.location, meta.MsgMeta.ID+".meta")

	var file *os.File
	var err error
	if runtime.GOOS == "windows" {
		file, err = os.Create(metaPath)
		if err != nil {
			return err
		}
	} else {
		file, err = os.Create(metaPath + ".new")
		if err != nil {
			return err
		}
	}
	defer func() {
		if err := file.Close(); err != nil {
			q.log.Error("metadata file close failed", err)
		}
	}()

	metaCopy := *meta
	metaCopy.MsgMeta = meta.MsgMeta.DeepCopy()
	metaCopy.MsgMeta.Conn = nil

	if err := json.NewEncoder(file).Encode(metaCopy); err != nil {
		return err
	}

	if err := file.Sync(); err != nil {
		return err
	}

	if runtime.GOOS != "windows" {
		if err := os.Rename(metaPath+".new", metaPath); err != nil {
			return err
		}
	}

	return nil
}
```

- 非 Windows 平台先写 `.meta.new` 临时文件，编码 JSON、`Sync` 后再 `os.Rename` 原子替换；Windows 直接写 `.meta`（不重命名）。
- 关键安全动作：编码前对 `MsgMetadata` 做深拷贝，并把 `Conn` 置为 `nil`，因此连接状态（包括 `AuthUser` 与 `AuthPassword`）不会写入磁盘队列元数据。
- 这也解释了为什么队列重试投递时 `MsgMetadata.Conn` 为空：依赖连接状态进行判断的检查器（如 `authorize_sender`、SPF、`DontTraceSender` 逻辑）在队列重试阶段行为会与首次入站不同。
- 写盘错误会返回给调用方；`storeNewMessage` 在 `updateMetadataOnDisk` 失败时会清理已写入的 header/body，但随后 `headerFile.Sync` 或 `bodyFile.Sync` 失败时直接返回错误、不再清理；且元数据在两次 `Sync` 之前写入。

## 15. emitDSN：退信信封、发送者追踪与原始收件人还原

原文件 `internal/target/queue/queue.go` L950-1000：

```go
func (q *Queue) emitDSN(meta *QueueMetadata, header textproto.Header, failedRcpts []string) {
	// If, apparently, we have no DSN msgpipeline configured - do nothing.
	if q.dsnPipeline == nil {
		return
	}

	// Null return-path, used in DSNs.
	if meta.MsgMeta.OriginalFrom == "" {
		return
	}

	dsnID, err := module.GenerateMsgID()
	if err != nil {
		q.log.Error("rand.Rand error", err)
		return
	}

	dsnEnvelope := dsn.Envelope{
		MsgID: "<" + dsnID + "@" + q.autogenMsgDomain + ">",
		From:  "MAILER-DAEMON@" + q.autogenMsgDomain,
		To:    meta.MsgMeta.OriginalFrom,
	}
	mtaInfo := dsn.ReportingMTAInfo{
		ReportingMTA:    q.hostname,
		XSender:         meta.From,
		XMessageID:      meta.MsgMeta.ID,
		ArrivalDate:     meta.FirstAttempt,
		LastAttemptDate: meta.LastAttempt,
	}
	if !meta.MsgMeta.DontTraceSender && meta.MsgMeta.Conn != nil {
		mtaInfo.ReceivedFromMTA = meta.MsgMeta.Conn.Hostname
	}

	rcptInfo := make([]dsn.RecipientInfo, 0, len(meta.RcptErrs))
	for _, rcpt := range failedRcpts {
		rcptErr := meta.RcptErrs[rcpt]
		// rcptErr is stored in RcptErrs using the effective recipient address,
		// not the original one.

		originalRcpt := meta.MsgMeta.OriginalRcpts[rcpt]
		if originalRcpt != "" {
			rcpt = originalRcpt
		}

		rcptInfo = append(rcptInfo, dsn.RecipientInfo{
			FinalRecipient: rcpt,
			Action:         dsn.ActionFailed,
			Status:         rcptErr.EnhancedCode,
			DiagnosticCode: rcptErr,
		})
	}
```

- 未配置 `bounce` 管线或原发件人为空时不生成 DSN。
- DSN 信封为：`From` = `MAILER-DAEMON@<autogenerated_msg_domain>`，`To` = 原始发件人；消息 ID 为随机 ID 加自动域；`ReportingMTA` 为本机主机名，并附 `XSender`、`XMessageID`、到达/最后尝试时间。
- 若未设置 `DontTraceSender` 且连接信息存在，会把客户端主机名写入 DSN 的 `ReceivedFromMTA`；但连接信息在队列写盘时已被清空，重试产生的 DSN 通常为 nil。
- 对每个失败收件人，先从 `OriginalRcpts` 映射还原为客户端原始收件人（避免泄露别名映射），再构造 `FinalRecipient`、`Action failed`、`Status` 为增强状态码、`DiagnosticCode` 为错误文本。
- 之后用 `dsn.GenerateDSN` 生成 DSN 头与正文，通过 `dsnPipeline` 以空发件人（`MAIL FROM:<>`）入队投递；DSN 消息继承原消息的 UTF8 与 RequireTLS 选项。

## 16. Received 头生成：来源信息与反垃圾/伪造头清洗

原文件 `internal/target/received.go` L33-107：

```go
func SanitizeForHeader(raw string) string {
	return strings.ReplaceAll(raw, "\n", "")
}

func GenerateReceived(ctx context.Context, msgMeta *module.MsgMetadata, ourHostname, mailFrom string) (string, error) {
	if msgMeta.Conn == nil {
		return "", errors.New("can't generate Received for a locally generated message")
	}

	builder := strings.Builder{}

	// Empirically guessed value that should be enough to fit
	// the entire value in most cases.
	builder.Grow(256 + len(msgMeta.Conn.Hostname))

	if !msgMeta.DontTraceSender && (strings.Contains(msgMeta.Conn.Proto, "SMTP") ||
		strings.Contains(msgMeta.Conn.Proto, "LMTP")) {
		// INTERNATIONALIZATION: See RFC 6531 Section 3.7.3.
		hostname, err := dns.SelectIDNA(msgMeta.SMTPOpts.UTF8, msgMeta.Conn.Hostname)
		if err == nil {
			builder.WriteString("from ")
			builder.WriteString(hostname)
		}

		if tcpAddr, ok := msgMeta.Conn.RemoteAddr.(*net.TCPAddr); ok {
			builder.WriteString(" (")
			if msgMeta.Conn.RDNSName != nil {
				rdnsName, err := msgMeta.Conn.RDNSName.GetContext(ctx)
				if err == nil && rdnsName != nil && rdnsName.(string) != "" {
					// INTERNATIONALIZATION: See RFC 6531 Section 3.7.3.
					encoded, err := dns.SelectIDNA(msgMeta.SMTPOpts.UTF8, rdnsName.(string))
					if err == nil {
						builder.WriteString(encoded)
						builder.WriteRune(' ')
					}
				}
			}
			builder.WriteRune('[')
			builder.WriteString(tcpAddr.IP.String())
			builder.WriteString("])")
		}
	}

	if ourHostname != "" {
		ourHostname, err := dns.SelectIDNA(msgMeta.SMTPOpts.UTF8, ourHostname)
		if err == nil {
			builder.WriteString(" by ")
			builder.WriteString(SanitizeForHeader(ourHostname))
		}
	}

	if mailFrom != "" {
		// INTERNATIONALIZATION: See RFC 6531 Section 3.7.3.
		mailFrom, err := address.SelectIDNA(msgMeta.SMTPOpts.UTF8, mailFrom)
		if err == nil {
			builder.WriteString(" (envelope-sender <")
			builder.WriteString(SanitizeForHeader(mailFrom))
			builder.WriteString(">)")
		}
	}

	if msgMeta.Conn.Proto != "" {
		builder.WriteString(" with ")
		if msgMeta.SMTPOpts.UTF8 {
			builder.WriteString("UTF8")
		}
		builder.WriteString(msgMeta.Conn.Proto)
	}
	builder.WriteString(" id ")
	builder.WriteString(msgMeta.ID)
	builder.WriteString("; ")
	builder.WriteString(time.Now().Format(time.RFC1123Z))

	return strings.TrimSpace(builder.String()), nil
}
```

- `SanitizeForHeader` 删除换行符，防止畸形字符串注入 `Received` 头。
- 仅当未设置 `DontTraceSender` 且协议名包含 `SMTP` 或 `LMTP` 时写入 `from <hostname>`；主机名经 IDNA 按 SMTPUTF8 选择 U-label/A-label；若是 TCP 远端地址则写 `(<rDNS名> [IP])`，rDNS 结果仍在异步查询时槽等待（受上下文约束）。
- 总是尝试写 `by <ourHostname>`；非空发件人写 `(envelope-sender <地址>)`；协议非空时写 `with [UTF8]<Proto>`；最后追加 `id <msg_id>; <RFC1123Z 时间>`。
- 该格式把 `msg_id` 写入头中，方便收件人侧日志与 Maddy 本地日志关联；`DontTraceSender` 由 submission 端点设置（见第 01 篇），因此提交邮件不会在 `Received` 中暴露客户端 EHLO/IP。

## 17. auth forward：把客户端凭据转发给下游 SMTP

原文件 `internal/target/smtp/sasl.go` L34-83：

```go
func saslAuthDirective(_ *config.Map, node config.Node) (interface{}, error) {
	if len(node.Children) != 0 {
		return nil, config.NodeErr(node, "can't declare a block here")
	}
	if len(node.Args) == 0 {
		return nil, config.NodeErr(node, "at least one argument required")
	}
	switch node.Args[0] {
	case "off":
		return nil, nil
	case "forward":
		if len(node.Args) > 1 {
			return nil, config.NodeErr(node, "no additional arguments required")
		}
		return func(msgMeta *module.MsgMetadata) (sasl.Client, error) {
			if msgMeta.Conn == nil || msgMeta.Conn.AuthUser == "" || msgMeta.Conn.AuthPassword == "" {
				return nil, &exterrors.SMTPError{
					Code:         530,
					EnhancedCode: exterrors.EnhancedCode{5, 7, 0},
					Message:      "Authentication is required",
					TargetName:   "target.smtp",
					Reason:       "Credentials forwarding is requested but the client is not authenticated",
				}
			}
			return sasl.NewPlainClient("", msgMeta.Conn.AuthUser, msgMeta.Conn.AuthPassword), nil
		}, nil
	case "plain", "login":
		if len(node.Args) != 3 {
			return nil, config.NodeErr(node, "two additional arguments are required (username, password)")
		}
		return func(*module.MsgMetadata) (sasl.Client, error) {
			if node.Args[0] == "plain" {
				return sasl.NewPlainClient("", node.Args[1], node.Args[2]), nil
			}
			if node.Args[0] == "login" {
				return sasl.NewLoginClient(node.Args[1], node.Args[2]), nil
			}
			return nil, config.NodeErr(node, "unknown authentication mechanism: %s", node.Args[0])
		}, nil
	case "external":
		if len(node.Args) > 1 {
			return nil, config.NodeErr(node, "no additional arguments required")
		}
		return func(*module.MsgMetadata) (sasl.Client, error) {
			return sasl.NewExternalClient(""), nil
		}, nil
	default:
		return nil, config.NodeErr(node, "unknown authentication mechanism: %s", node.Args[0])
	}
}
```

- `saslAuthDirective` 生成 `saslClientFactory`，支持 `off`、`forward`、`plain`、`login`、`external` 五种模式；`plain`/`login` 需额外提供用户名与口令，`external` 使用空外部身份。
- `forward` 模式下，若连接信息为空、`AuthUser` 或 `AuthPassword` 为空，返回 530 5.7.0 `Authentication is required`，原因 “Credentials forwarding is requested but the client is not authenticated”。
- 满足条件时用客户端原始 `AuthUser` 与明文 `AuthPassword` 构造 `PLAIN` 客户端。由于队列重试时 `Conn=nil`，该模式只对同步直投目标有意义，且把上游密码暴露给下游服务器。
- 该文件位于 `internal/target/smtp` 包（`target.smtp`/`target.lmtp` 目标），在归档范围内仅选取该 SASL 指令实现用于说明凭据扩散面。

## 18. DNS 规范化与域名比较

原文件 `framework/dns/norm.go` L33-89：

```go
// ForLookup converts the domain into a canonical form suitable for table
// lookups and other comparisons.
//
// TL;DR Use this instead of strings.ToLower to prepare domain for lookups.
//
// Domains that contain invalid UTF-8 or invalid A-label
// domains are simply converted to local-case using strings.ToLower, but the
// error is also returned.
func ForLookup(domain string) (string, error) {
	uDomain, err := idna.ToUnicode(domain)
	if err != nil {
		return strings.ToLower(domain), err
	}

	// Side note: strings.ToLower does not support full case-folding, so it is
	// important to apply NFC normalization first.
	uDomain = norm.NFC.String(uDomain)
	uDomain = strings.ToLower(uDomain)
	uDomain = strings.TrimSuffix(uDomain, ".")
	return uDomain, nil
}

// ForLookupASCII converts the domain into a canonical form suitable for
// table lookups and other comparisons.
//
// As compared to ForLookup (returning U-labels), this function returns
// A-labels representation.
func ForLookupASCII(domain string) (string, error) {
	domain = norm.NFC.String(domain)
	domain = strings.ToLower(domain)
	domain = strings.TrimSuffix(domain, ".")

	aDomain, err := idna.Lookup.ToASCII(domain)
	if err != nil {
		return strings.ToLower(domain), err
	}
	return aDomain, nil
}

// Equal reports whether domain1 and domain2 are equivalent as defined by
// IDNA2008 (RFC 5890).
//
// TL;DR Use this instead of strings.EqualFold to compare domains.
//
// Equivalence for malformed A-label domains is defined using regular
// byte-string comparison with case-folding applied.
func Equal(domain1, domain2 string) bool {
	// Short circult. If they are bit-equivalent, then they are also semantically
	// equivalent.
	if domain1 == domain2 {
		return true
	}

	uDomain1, _ := ForLookup(domain1)
	uDomain2, _ := ForLookup(domain2)
	return uDomain1 == uDomain2
}
```

- `ForLookup` 先经 `idna.ToUnicode` 转 U-label，再做 NFC 规范化、小写化、去尾点，用于表查询与比较；转换失败时退化为小写并返回错误。
- `ForLookupASCII` 做 NFC、小写、去尾点后用 `idna.Lookup.ToASCII` 转 A-label，供 DMARC 对齐等要求 A-label 的场景使用。
- `Equal` 先做逐字节相等短路，否则两侧都经 `ForLookup` 后比较，实现 IDNA2008 语义等价；畸形域名退化为小写字节比较。
- 上游代码在查询前会套用这些函数，审计时要警惕不同系统的规范化差异导致“看起来同域却未对齐”或“看起来不同域却命中表”。

## 未覆盖范围与复验方法

本篇未覆盖：`internal/target/remote/metrics.go`（未归档，指标名未逐条列出）、`mx_auth.policy_group`（未归档，排序由各策略 `Weight` 推导）、`mx_auth.sts_preload`（源码中已为 no-op 桩）、MTA-STS 缓存实现与 `framework/dns/dnssec.go` 中 `exchange` 的 AD 位校验细节、`internal/target/smtp/smtp_downstream.go` 的拨号与 LMTP 实现、`target.queue` 的时间轮实现与 `readDiskQueue`/`storeNewMessage` 的完整清理分支。

复验方法：在 `上游原文/Maddy-v0.9.8/` 中按行号核对 `internal/target/remote/`、`internal/target/queue/`、`internal/target/received.go`、`internal/target/smtp/sasl.go`、`framework/dns/norm.go`；对照 `docs/reference/targets/remote.md` 与 `docs/reference/targets/queue.md` 时注意 `conn_max_idle_count` 等默认值差异。
