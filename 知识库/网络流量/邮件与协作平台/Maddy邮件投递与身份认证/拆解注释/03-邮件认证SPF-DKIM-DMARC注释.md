# 拆解注释 03：邮件认证 SPF、DKIM 与 DMARC

固定上游：`https://github.com/foxcpp/maddy`，标签 `v0.9.8`，提交 `7dce54f161a6048c53399dc34cc1825242ef58b3`，许可 GPL-3.0（根目录 `COPYING`），取得日期 2026-12-21。以下节选均为该提交原文逐行摘录，行号与该提交一致。

本篇按“入站判定（SPF、DKIM、DNS 前置检查）→ DMARC 对齐与策略 → 出站 DKIM 签名与密钥落盘”的顺序组织。这里的动作（`reject`/`quarantine`/`ignore` 及自定义状态码）最终由第 01 篇的检查运行器合并并写入 SMTP 响应或 `Authentication-Results`。

## 1. SPF 配置默认值

原文件 `internal/check/spf/spf.go` L81-114：

```go
func (c *Check) Configure(inlineArgs []string, cfg *config.Map) error {
	cfg.Bool("debug", true, false, &c.log.Debug)
	cfg.Bool("enforce_early", true, false, &c.enforceEarly)
	cfg.Custom("none_action", false, false,
		func() (interface{}, error) {
			return modconfig.FailAction{}, nil
		}, modconfig.FailActionDirective, &c.noneAction)
	cfg.Custom("neutral_action", false, false,
		func() (interface{}, error) {
			return modconfig.FailAction{}, nil
		}, modconfig.FailActionDirective, &c.neutralAction)
	cfg.Custom("fail_action", false, false,
		func() (interface{}, error) {
			return modconfig.FailAction{Quarantine: true}, nil
		}, modconfig.FailActionDirective, &c.failAction)
	cfg.Custom("softfail_action", false, false,
		func() (interface{}, error) {
			return modconfig.FailAction{}, nil
		}, modconfig.FailActionDirective, &c.softfailAction)
	cfg.Custom("permerr_action", false, false,
		func() (interface{}, error) {
			return modconfig.FailAction{}, nil
		}, modconfig.FailActionDirective, &c.permerrAction)
	cfg.Custom("temperr_action", false, false,
		func() (interface{}, error) {
			return modconfig.FailAction{}, nil
		}, modconfig.FailActionDirective, &c.temperrAction)
	_, err := cfg.Process()
	if err != nil {
		return err
	}

	return nil
}
```

- `enforce_early` 默认关闭：SPF 结果不阻塞 `MAIL FROM`/`RCPT TO`，而是在后台并发查询、到正文阶段再决定动作。
- 六个结果动作中只有 `fail_action` 默认带 `Quarantine: true`；`none_action`、`neutral_action`、`softfail_action`、`permerr_action`、`temperr_action` 默认都是空动作（既不拒绝也不隔离，只产生 `Authentication-Results` 与日志）。
- 这与 `docs/reference/checks/spf.md` 中“部分结果默认 reject”的描述不一致；实际部署中若希望 strict SPF 拒绝，必须显式配置对应 `*_action`。
- 所有动作仍可附带自定义 SMTP 码、增强码与文本，由 `FailActionDirective` 解析。

## 2. SPF 结果映射与 SMTP 状态码

原文件 `internal/check/spf/spf.go` L139-241：

```go
func (s *state) spfResult(res spf.Result, err error) module.CheckResult {
	_, fromDomain, _ := address.Split(s.msgMeta.OriginalFrom)
	spfAuth := &authres.SPFResult{
		Value: authres.ResultNone,
		Helo:  s.msgMeta.Conn.Hostname,
		From:  fromDomain,
	}

	if err != nil {
		spfAuth.Reason = err.Error()
	} else if res == spf.None {
		spfAuth.Reason = "no policy"
	}

	switch res {
	case spf.None:
		spfAuth.Value = authres.ResultNone
		return s.c.noneAction.Apply(module.CheckResult{
			Reason: &exterrors.SMTPError{
				Code:         550,
				EnhancedCode: exterrors.EnhancedCode{5, 7, 23},
				Message:      "No SPF policy",
				CheckName:    modName,
				Err:          err,
			},
			AuthResult: []authres.Result{spfAuth},
		})
	case spf.Neutral:
		spfAuth.Value = authres.ResultNeutral
		return s.c.neutralAction.Apply(module.CheckResult{
			Reason: &exterrors.SMTPError{
				Code:         550,
				EnhancedCode: exterrors.EnhancedCode{5, 7, 23},
				Message:      "Neutral SPF result is not permitted",
				CheckName:    modName,
				Err:          err,
			},
			AuthResult: []authres.Result{spfAuth},
		})
	case spf.Pass:
		spfAuth.Value = authres.ResultPass
		return module.CheckResult{AuthResult: []authres.Result{spfAuth}}
	case spf.Fail:
		spfAuth.Value = authres.ResultFail
		return s.c.failAction.Apply(module.CheckResult{
			Reason: &exterrors.SMTPError{
				Code:         550,
				EnhancedCode: exterrors.EnhancedCode{5, 7, 23},
				Message:      "SPF authentication failed",
				CheckName:    modName,
				Err:          err,
			},
			AuthResult: []authres.Result{spfAuth},
		})
	case spf.SoftFail:
		spfAuth.Value = authres.ResultSoftFail
		return s.c.softfailAction.Apply(module.CheckResult{
			Reason: &exterrors.SMTPError{
				Code:         550,
				EnhancedCode: exterrors.EnhancedCode{5, 7, 23},
				Message:      "SPF authentication soft-failed",
				CheckName:    modName,
				Err:          err,
			},
			AuthResult: []authres.Result{spfAuth},
		})
	case spf.TempError:
		spfAuth.Value = authres.ResultTempError
		return s.c.temperrAction.Apply(module.CheckResult{
			Reason: &exterrors.SMTPError{
				Code:         451,
				EnhancedCode: exterrors.EnhancedCode{4, 7, 23},
				Message:      "SPF authentication failed with a temporary error",
				CheckName:    modName,
				Err:          err,
			},
			AuthResult: []authres.Result{spfAuth},
		})
	case spf.PermError:
		spfAuth.Value = authres.ResultPermError
		return s.c.permerrAction.Apply(module.CheckResult{
			Reason: &exterrors.SMTPError{
				Code:         550,
				EnhancedCode: exterrors.EnhancedCode{5, 7, 23},
				Message:      "SPF authentication failed with a permanent error",
				CheckName:    modName,
				Err:          err,
			},
			AuthResult: []authres.Result{spfAuth},
		})
	}

	return module.CheckResult{
		Reason: &exterrors.SMTPError{
			Code:         550,
			EnhancedCode: exterrors.EnhancedCode{4, 7, 23},
			Message:      fmt.Sprintf("Unknown SPF status: %s", res),
			CheckName:    modName,
			Err:          err,
		},
		AuthResult: []authres.Result{spfAuth},
	}
}
```

- `spfResult` 先以原始 `MAIL FROM` 拆出域构造 `authres.SPFResult`（`From` 为发件域、`Helo` 为连接主机名），错误或无策略时写入 `Reason`。
- 各结果与错误码：
  - `None` → `none`，原因 "No SPF policy"，错误 550 5.7.23（受 `none_action` 控制）；
  - `Neutral` → `neutral`，550 5.7.23 "Neutral SPF result is not permitted"；
  - `Pass` → `pass`，直接返回认证结果；
  - `Fail` → `fail`，550 5.7.23 "SPF authentication failed"（默认被 `fail_action` 置为隔离）；
  - `SoftFail` → `softfail`，550 5.7.23；
  - `TempError` → `temperror`，451 4.7.23；
  - `PermError` → `permerror`，550 5.7.23；
  - 未知状态兜底为 550 4.7.23（基本码与增强码首段不一致，属于源码原样）。
- 每个分支都返回 `Reason`（即使动作是 `ignore`，检查运行器也会记录 `no check action`），并始终附带 SPF 的 `AuthResult`。

## 3. SPF 依赖 DMARC：存在非 none 策略时延后动作

原文件 `internal/check/spf/spf.go` L243-268：

```go
func (s *state) relyOnDMARC(ctx context.Context, hdr textproto.Header) bool {
	fromDomain, err := maddydmarc.ExtractFromDomain(hdr)
	if err != nil {
		s.log.Error("DMARC domains extract", err)
		return false
	}

	policyDomain, record, err := maddydmarc.FetchRecord(ctx, s.c.resolver, fromDomain)
	if err != nil {
		s.log.Error("DMARC fetch", err, "from_domain", fromDomain)
		return false
	}
	if record == nil {
		return false
	}

	policy := record.Policy
	// We check for subdomain using non-equality since fromDomain is either the
	// subdomain of policyDomain or policyDomain itself (due to the way
	// FetchRecord handles it).
	if !dns.Equal(policyDomain, fromDomain) && record.SubdomainPolicy != "" {
		policy = record.SubdomainPolicy
	}

	return policy != dmarc.PolicyNone
}
```

- `relyOnDMARC` 从正文头提取 `From` 域，查询 DMARC 记录；提取失败、查询失败或无记录都返回假。
- 若 `From` 域是 DMARC 策略域的子域且记录设置了 `SubdomainPolicy`，以子域策略为准；只有策略不是 `p=none` 时返回真。
- 返回真表示“SPF 自己的拒绝/隔离动作要让位给 DMARC 对齐结果”，这是 `enforce_early` 关闭时的关键联动。
- 审计时若看到 SPF fail 但邮件未被隔离，需要结合 `Authentication-Results` 中是否有生效的 DMARC 策略与最终 DMARC 结论判断。

## 4. SPF 连接检查：空发件人与同步/异步两种模式

原文件 `internal/check/spf/spf.go` L303-369：

```go
func (s *state) CheckConnection(ctx context.Context) module.CheckResult {
	defer trace.StartRegion(ctx, "check.spf/CheckConnection").End()

	if s.msgMeta.Conn == nil {
		s.skip = true
		s.log.Println("locally generated message, skipping")
		return module.CheckResult{}
	}

	ip, ok := s.msgMeta.Conn.RemoteAddr.(*net.TCPAddr)
	if !ok {
		s.skip = true
		s.log.Println("non-IP SrcAddr")
		return module.CheckResult{}
	}

	mailFromOriginal := s.msgMeta.OriginalFrom
	if mailFromOriginal == "" {
		// RFC 7208 Section 2.4.
		// >When the reverse-path is null, this document
		// >defines the "MAIL FROM" identity to be the mailbox composed of the
		// >local-part "postmaster" and the "HELO" identity (which might or might
		// >not have been checked separately before).
		mailFromOriginal = "postmaster@" + s.msgMeta.Conn.Hostname
	}

	mailFrom, err := prepareMailFrom(mailFromOriginal)
	if err != nil {
		s.skip = true
		return module.CheckResult{
			Reason: err,
			Reject: true,
		}
	}

	if s.c.enforceEarly {
		res, err := spf.CheckHostWithSender(ip.IP,
			dns.FQDN(s.msgMeta.Conn.Hostname), mailFrom,
			spf.WithContext(ctx), spf.WithResolver(s.c.resolver))
		s.log.Debugf("result: %s (%v)", res, err)
		return s.spfResult(res, err)
	}

	// We start evaluation in parallel to other message processing,
	// once we get the body, we fetch DMARC policy and see if it exists
	// and not p=none. In that case, we rely on DMARC alignment to define result.
	// Otherwise, we take action based on SPF only.

	go func() {
		defer func() {
			if err := recover(); err != nil {
				stack := debug.Stack()
				log.Printf("panic during spf.CheckHostWithSender: %v\n%s", err, stack)
				close(s.spfFetch)
			}
		}()

		defer trace.StartRegion(ctx, "check.spf/CheckConnection (Async)").End()

		res, err := spf.CheckHostWithSender(ip.IP, dns.FQDN(s.msgMeta.Conn.Hostname), mailFrom,
			spf.WithContext(ctx), spf.WithResolver(s.c.resolver))
		s.log.Debugf("result: %s (%v)", res, err)
		s.spfFetch <- spfRes{res, err}
	}()

	return module.CheckResult{}
}
```

- 本地生成的消息、无法取到 TCP 远端地址的连接会置 `skip` 并跳过。
- 空反向路径（`MAIL FROM:<>`）按 RFC 7208 第 2.4 节将身份替换为 `postmaster@<HELO 主机名>`。
- `prepareMailFrom` 把域转成 A-label；对非 ASCII 的 local-part 会直接清空 local-part，只保留 `@域` 供 SPF 库使用。
- `enforce_early` 为真时在连接阶段同步执行 `CheckHostWithSender` 并立刻返回结果；否则启动 goroutine 异步查询，结果通过带缓冲通道 `spfFetch` 交给正文阶段，并带 panic 恢复（失败时关闭通道）。

## 5. SPF 正文检查：依赖 DMARC 时清除拒绝/隔离

原文件 `internal/check/spf/spf.go` L379-414：

```go
func (s *state) CheckBody(ctx context.Context, header textproto.Header, body buffer.Buffer) module.CheckResult {
	if s.c.enforceEarly || s.skip {
		// Already applied in CheckConnection.
		return module.CheckResult{}
	}

	defer trace.StartRegion(ctx, "check.spf/CheckBody").End()

	res, ok := <-s.spfFetch
	if !ok {
		return module.CheckResult{
			Reject: true,
			Reason: exterrors.WithTemporary(
				exterrors.WithFields(errors.New("panic recovered"), map[string]interface{}{
					"check":    "spf",
					"smtp_msg": "Internal error during policy check",
				}),
				true,
			),
		}
	}
	if s.relyOnDMARC(ctx, header) {
		if res.res != spf.Pass {
			s.log.Msg("deferring action due to a DMARC policy", "result", res.res, "err", res.err)
		} else {
			s.log.DebugMsg("deferring action due to a DMARC policy", "result", res.res, "err", res.err)
		}

		checkRes := s.spfResult(res.res, res.err)
		checkRes.Quarantine = false
		checkRes.Reject = false
		return checkRes
	}

	return s.spfResult(res.res, res.err)
}
```

- 早期模式或已跳过的会话在正文阶段直接返回空结果。
- 若异步通道已关闭（查询 goroutine 发生 panic），返回带临时标记的拒绝，`smtp_msg` 为 `Internal error during policy check`。
- 收到异步结果后调用 `relyOnDMARC`：若存在生效的 DMARC 策略，则无论 SPF 结果是什么，都把 `Quarantine` 与 `Reject` 清零，只保留 SPF 的 `AuthResult` 与 `Reason`，并记录 `deferring action due to a DMARC policy`（fail 结果用 `Msg` 级别，pass 用调试级别）。此时因 `Reason` 非空而动作均为假，检查运行器还会追加一条 `no check action` 错误日志。
- 无 DMARC 依赖时按第 2 节映射执行 SPF 动作。

## 6. DKIM 检查配置默认值

原文件 `internal/check/dkim/dkim.go` L65-94：

```go
func (c *Check) Configure(inlineArgs []string, cfg *config.Map) error {
	if len(inlineArgs) != 0 {
		return errors.New("check.dkim: inline arguments are not used")
	}

	var requiredFields []string

	cfg.Bool("debug", true, false, &c.log.Debug)
	cfg.StringList("required_fields", false, false, []string{"From", "Subject"}, &requiredFields)
	cfg.Bool("fail_open", false, false, &c.failOpen)
	cfg.Custom("broken_sig_action", false, false,
		func() (interface{}, error) {
			return modconfig.FailAction{}, nil
		}, modconfig.FailActionDirective, &c.brokenSigAction)
	cfg.Custom("no_sig_action", false, false,
		func() (interface{}, error) {
			return modconfig.FailAction{}, nil
		}, modconfig.FailActionDirective, &c.noSigAction)
	_, err := cfg.Process()
	if err != nil {
		return err
	}

	c.requiredFields = make(map[string]struct{})
	for _, field := range requiredFields {
		c.requiredFields[nettextproto.CanonicalMIMEHeaderKey(field)] = struct{}{}
	}

	return nil
}
```

- `required_fields` 默认要求 `From` 与 `Subject` 都被签名；`fail_open` 默认关闭。
- `broken_sig_action` 与 `no_sig_action` 默认都是空动作：无签名或签名损坏时，检查器会给出 550 5.7.20 的 `Reason`，但默认不拒绝、不隔离，仅留下 `Authentication-Results` 与日志。
- 头字段名经 `CanonicalMIMEHeaderKey` 规范化存入集合，避免大小写导致误判。
- `fail_open` 只影响验证过程中出现的临时错误（见下节）。

## 7. DKIM 无签名分支与正文读取错误

原文件 `internal/check/dkim/dkim.go` L122-160：

```go
func (d *dkimCheckState) CheckBody(ctx context.Context, header textproto.Header, body buffer.Buffer) module.CheckResult {
	defer trace.StartRegion(ctx, "check.dkim/CheckBody").End()

	if !header.Has("DKIM-Signature") {
		if d.c.noSigAction.Reject || d.c.noSigAction.Quarantine {
			d.log.Printf("no signatures present")
		} else {
			d.log.Debugf("no signatures present")
		}
		return d.c.noSigAction.Apply(module.CheckResult{
			Reason: &exterrors.SMTPError{
				Code:         550,
				EnhancedCode: exterrors.EnhancedCode{5, 7, 20},
				Message:      "No DKIM signatures",
				CheckName:    "check.dkim",
			},
			AuthResult: []authres.Result{
				&authres.DKIMResult{
					Value: authres.ResultNone,
				},
			},
		})
	}

	b := bytes.Buffer{}
	_ = textproto.WriteHeader(&b, header)
	bodyRdr, err := body.Open()
	if err != nil {
		return module.CheckResult{
			Reject: true,
			Reason: exterrors.WithTemporary(
				exterrors.WithFields(err, map[string]interface{}{
					"check":    "check.dkim",
					"smtp_msg": "Internal I/O error",
				}),
				true,
			),
		}
	}
```

- 消息头中没有 `DKIM-Signature` 时返回 550 5.7.20 `No DKIM signatures`，认证结果为 `none`，并应用 `no_sig_action`（默认空动作）。
- 若配置的动作含拒绝或隔离，日志用 `Printf` 记录 `no signatures present`，否则只记调试日志。
- 读取正文失败时返回临时性拒绝（`smtp_msg = Internal I/O error`），由上层映射为临时 SMTP 错误。
- 验证时把头部重新序列化后与正文流拼接，使用框架解析器的 `LookupTXT` 查询公钥。

## 8. DKIM 验证循环：临时错误、必需字段与通过判定

原文件 `internal/check/dkim/dkim.go` L180-254：

```go
	goodSigs := false

	res := module.CheckResult{AuthResult: make([]authres.Result, 0, len(verifications))}
	for _, verif := range verifications {
		val := authres.ResultValue(authres.ResultPass)
		reason := ""
		if verif.Err != nil {
			val = authres.ResultFail

			reason = strings.TrimPrefix(verif.Err.Error(), "dkim: ")
			if !d.c.brokenSigAction.Reject || !d.c.brokenSigAction.Quarantine {
				d.log.DebugMsg("bad signature", "domain", verif.Domain, "identifier", verif.Identifier)
			}
			if dkim.IsPermFail(verif.Err) {
				val = authres.ResultPermError
			}
			if dkim.IsTempFail(verif.Err) {
				if !d.c.failOpen {
					return module.CheckResult{
						Reject: true,
						Reason: &exterrors.SMTPError{
							Code:         421,
							EnhancedCode: exterrors.EnhancedCode{4, 7, 20},
							Message:      "Temporary error during DKIM verification",
							CheckName:    "check.dkim",
							Err:          verif.Err,
						},
					}
				}
				val = authres.ResultTempError
			}

			res.AuthResult = append(res.AuthResult, &authres.DKIMResult{
				Value:      val,
				Reason:     reason,
				Domain:     verif.Domain,
				Identifier: verif.Identifier,
			})
			continue
		}

		signedFields := make(map[string]struct{}, len(verif.HeaderKeys))
		for _, field := range verif.HeaderKeys {
			signedFields[nettextproto.CanonicalMIMEHeaderKey(field)] = struct{}{}
		}
		for field := range d.c.requiredFields {
			if _, ok := signedFields[field]; !ok {
				val = authres.ResultPermError
				reason = "some header fields are not signed"
			}
		}

		if val == authres.ResultPass {
			goodSigs = true
			d.log.DebugMsg("good signature", "domain", verif.Domain, "identifier", verif.Identifier)
		}

		res.AuthResult = append(res.AuthResult, &authres.DKIMResult{
			Value:      val,
			Reason:     reason,
			Domain:     verif.Domain,
			Identifier: verif.Identifier,
		})
	}

	if !goodSigs {
		res.Reason = &exterrors.SMTPError{
			Code:         550,
			EnhancedCode: exterrors.EnhancedCode{5, 7, 20},
			Message:      "No passing DKIM signatures",
			CheckName:    "check.dkim",
		}
		return d.c.brokenSigAction.Apply(res)
	}
	return res
```

- 对每条验证结果：出错时记为 `fail`，若为永久失败记 `permerror`；若为临时失败且 `fail_open` 为假，立即返回 421 4.7.20 拒绝，不继续评估其他签名；若 `fail_open` 为真则记为 `temperror` 并继续。
- 对验证通过的签名，检查其覆盖的头字段集合是否包含所有 `required_fields`；缺失时把该签名的结果降为 `permerror`，原因 "some header fields are not signed"。
- 只有至少一个签名的最终结果为 `pass` 时才置 `goodSigs`；循环结束后若没有任何通过签名，返回 550 5.7.20 `No passing DKIM signatures` 并应用 `broken_sig_action`。
- 因此默认配置下“无签名 / 签名损坏”只是记录结果而不拒绝；要形成强制拦截需显式把 `no_sig_action`/`broken_sig_action` 配成 `reject`。

## 9. 前置 DNS 检查：反向 DNS 与 HELO 匹配

原文件 `internal/check/dns/dns.go` L32-86：

```go
func requireMatchingRDNS(ctx check.StatelessCheckContext) module.CheckResult {
	if ctx.MsgMeta.Conn == nil {
		ctx.Logger.Msg("locally-generated message, skipping")
		return module.CheckResult{}
	}
	if ctx.MsgMeta.Conn.RDNSName == nil {
		ctx.Logger.Msg("rDNS lookup is disabled, skipping")
		return module.CheckResult{}
	}

	rdnsNameI, err := ctx.MsgMeta.Conn.RDNSName.Get()
	if err != nil {
		reason, misc := exterrors.UnwrapDNSErr(err)
		return module.CheckResult{
			Reason: &exterrors.SMTPError{
				Code:         exterrors.SMTPCode(err, 450, 550),
				EnhancedCode: exterrors.SMTPEnchCode(err, exterrors.EnhancedCode{0, 7, 25}),
				Message:      "DNS error during policy check",
				CheckName:    "require_matching_rdns",
				Err:          err,
				Reason:       reason,
				Misc:         misc,
			},
		}
	}
	if rdnsNameI == nil {
		return module.CheckResult{
			Reason: &exterrors.SMTPError{
				Code:         550,
				EnhancedCode: exterrors.EnhancedCode{5, 7, 25},
				Message:      "No PTR record found",
				CheckName:    "require_matching_rdns",
				Err:          err,
			},
		}
	}
	rdnsName := rdnsNameI.(string)

	srcDomain := strings.TrimSuffix(ctx.MsgMeta.Conn.Hostname, ".")
	rdnsName = strings.TrimSuffix(rdnsName, ".")

	if dns.Equal(rdnsName, srcDomain) {
		ctx.Logger.Debugf("PTR record %s matches source domain, OK", rdnsName)
		return module.CheckResult{}
	}

	return module.CheckResult{
		Reason: &exterrors.SMTPError{
			Code:         550,
			EnhancedCode: exterrors.EnhancedCode{5, 7, 25},
			Message:      "rDNS name does not match source hostname",
			CheckName:    "require_matching_rdns",
		},
	}
}
```

- `require_matching_rdns` 对本地消息或未开启 rDNS 查询的会话直接跳过。
- PTR 查询出错时包装 DNS 错误并附 `reason`/`misc`，基本码由错误临时性决定（450 或 550）；增强码模板为 0.7.25，经 `exterrors.SMTPEnchCode` 后首段恒被置为 5（见第 05 篇），即使基本码为 450 也会出现 450 与 5.7.25 并存。
- 无 PTR 记录返回 550 5.7.25 `No PTR record found`；有 PTR 时与连接 EHLO 主机名去尾点后按 `dns.Equal` 比较，不匹配返回 550 5.7.25 `rDNS name does not match source hostname`。
- 该检查只验证“PTR 名与 EHLO 名一致”，不做正向 A 记录再匹配；审计时应理解其强度低于 FCrDNS 完整校验。

## 10. 前置 DNS 检查：发件域 MX 要求

原文件 `internal/check/dns/dns.go` L88-157：

```go
func requireMXRecord(ctx check.StatelessCheckContext, mailFrom string) module.CheckResult {
	if mailFrom == "" {
		// Permit null reverse-path for bounces.
		return module.CheckResult{}
	}

	_, domain, err := address.Split(mailFrom)
	if err != nil {
		return module.CheckResult{
			Reason: &exterrors.SMTPError{
				Code:         501,
				EnhancedCode: exterrors.EnhancedCode{5, 1, 8},
				Message:      "Malformed sender address",
				CheckName:    "require_mx_record",
			},
		}
	}
	if domain == "" {
		return module.CheckResult{
			Reason: &exterrors.SMTPError{
				Code:         501,
				EnhancedCode: exterrors.EnhancedCode{5, 1, 8},
				Message:      "No domain part in address",
				CheckName:    "require_mx_record",
			},
		}
	}

	srcMx, err := ctx.Resolver.LookupMX(ctx, domain)
	if err != nil {
		reason, misc := exterrors.UnwrapDNSErr(err)
		return module.CheckResult{
			Reason: &exterrors.SMTPError{
				Code:         exterrors.SMTPCode(err, 450, 550),
				EnhancedCode: exterrors.SMTPEnchCode(err, exterrors.EnhancedCode{0, 7, 0}),
				Message:      "DNS error during policy check",
				CheckName:    "require_mx_record",
				Err:          err,
				Reason:       reason,
				Misc:         misc,
			},
		}
	}

	if len(srcMx) == 0 {
		return module.CheckResult{
			Reason: &exterrors.SMTPError{
				Code:         501,
				EnhancedCode: exterrors.EnhancedCode{5, 7, 27},
				Message:      "Domain in MAIL FROM does not have any MX records",
				CheckName:    "require_mx_record",
			},
		}
	}

	for _, mx := range srcMx {
		if mx.Host == "." {
			return module.CheckResult{
				Reason: &exterrors.SMTPError{
					Code:         501,
					EnhancedCode: exterrors.EnhancedCode{5, 7, 27},
					Message:      "Domain in MAIL FROM has null MX record",
					CheckName:    "require_mx_record",
				},
			}
		}
	}

	return module.CheckResult{}
}
```

- 空发件人（退信）直接放行；地址拆分失败或无域返回 501 5.1.8。
- 查询 `MAIL FROM` 域的 MX：DNS 出错按临时性映射为 450/550 与 0.7.0 增强码；无 MX 记录返回 501 5.7.27 `Domain in MAIL FROM does not have any MX records`。
- 存在空 MX（`Host == "."`，RFC 7505 null MX）同样返回 501 5.7.27。
- 该检查只查发件域的 MX 是否存在，不验证 HELO 域，也不回退 A 记录；`check.dns` 的 `require_matching_rdns` 与 `require_mx_record` 默认动作在文件末尾注册为 `Quarantine: true`，可通过指令覆盖。

## 11. 无状态检查器的动作套用

原文件 `internal/check/stateless_check.go` L86-144：

```go
func (s *statelessCheckState) CheckConnection(ctx context.Context) module.CheckResult {
	if s.c.connCheck == nil {
		return module.CheckResult{}
	}
	defer trace.StartRegion(ctx, s.c.modName+"/CheckConnection").End()

	originalRes := s.c.connCheck(StatelessCheckContext{
		Context:  ctx,
		Resolver: s.c.resolver,
		MsgMeta:  s.msgMeta,
		Logger:   target.DeliveryLogger(s.c.logger, s.msgMeta),
	})
	return s.c.failAction.Apply(originalRes)
}

func (s *statelessCheckState) CheckSender(ctx context.Context, mailFrom string) module.CheckResult {
	if s.c.senderCheck == nil {
		return module.CheckResult{}
	}
	defer trace.StartRegion(ctx, s.c.modName+"/CheckSender").End()

	originalRes := s.c.senderCheck(StatelessCheckContext{
		Context:  ctx,
		Resolver: s.c.resolver,
		MsgMeta:  s.msgMeta,
		Logger:   target.DeliveryLogger(s.c.logger, s.msgMeta),
	}, mailFrom)
	return s.c.failAction.Apply(originalRes)
}

func (s *statelessCheckState) CheckRcpt(ctx context.Context, rcptTo string) module.CheckResult {
	if s.c.rcptCheck == nil {
		return module.CheckResult{}
	}
	defer trace.StartRegion(ctx, s.c.modName+"/CheckRcpt").End()

	originalRes := s.c.rcptCheck(StatelessCheckContext{
		Context:  ctx,
		Resolver: s.c.resolver,
		MsgMeta:  s.msgMeta,
		Logger:   target.DeliveryLogger(s.c.logger, s.msgMeta),
	}, rcptTo)
	return s.c.failAction.Apply(originalRes)
}

func (s *statelessCheckState) CheckBody(ctx context.Context, header textproto.Header, body buffer.Buffer) module.CheckResult {
	if s.c.bodyCheck == nil {
		return module.CheckResult{}
	}
	defer trace.StartRegion(ctx, s.c.modName+"/CheckBody").End()

	originalRes := s.c.bodyCheck(StatelessCheckContext{
		Context:  ctx,
		Resolver: s.c.resolver,
		MsgMeta:  s.msgMeta,
		Logger:   target.DeliveryLogger(s.c.logger, s.msgMeta),
	}, header, body)
	return s.c.failAction.Apply(originalRes)
}
```

- 无状态检查器（如 `require_matching_rdns`、`require_mx_record`）在四个阶段都先调用对应函数，再统一交给 `failAction.Apply` 处理。
- 检查函数只需在失败时填写 `Reason`，不需要关心配置的是拒绝、隔离还是忽略；动作的统一入口避免了逐个检查器重复实现。
- `RegisterStatelessCheck` 注册时传入的 `defaultFailAction` 构成默认动作，配置中的 `fail_action` 可覆盖；这也是 `require_*` 检查默认 `quarantine` 的来源。
- 上下文里注入解析器、消息元数据与已附带消息 ID 的日志器，保证检查日志可以与事务关联。

## 12. DMARC 记录查找：从 From 域回退到组织域

原文件 `internal/dmarc/evaluate.go` L38-88：

```go
func FetchRecord(ctx context.Context, r Resolver, fromDomain string) (policyDomain string, rec *Record, err error) {
	fromDomain, _ = dns.ForLookupASCII(fromDomain)

	policyDomain = fromDomain

	// 1. Lookup using From Domain.
	txts, err := r.LookupTXT(ctx, dns.FQDN("_dmarc."+fromDomain))
	if err != nil {
		dnsErr, ok := err.(*net.DNSError)
		if !ok || !dnsErr.IsNotFound {
			return "", nil, err
		}
	}
	if len(txts) == 0 {
		// No records or 'no such host', try orgDomain.
		orgDomain, err := publicsuffix.EffectiveTLDPlusOne(fromDomain)
		if err != nil {
			return "", nil, err
		}

		policyDomain = orgDomain

		txts, err = r.LookupTXT(ctx, dns.FQDN("_dmarc."+orgDomain))
		if err != nil {
			dnsErr, ok := err.(*net.DNSError)
			if !ok || !dnsErr.IsNotFound {
				return "", nil, err
			}
		}
		// Still nothing? Bail out.
		if len(txts) == 0 {
			return "", nil, nil
		}
	}

	// Exclude records that are not DMARC policies.
	records := txts[:0]
	for _, txt := range txts {
		if strings.HasPrefix(txt, "v=DMARC1") {
			records = append(records, txt)
		}
	}
	// Multiple records => no record.
	if len(records) > 1 || len(records) == 0 {
		return "", nil, nil
	}

	rec, err = dmarc.Parse(records[0])

	return policyDomain, rec, err
}
```

- 先把 `From` 域规范化为查询形式，优先查 `_dmarc.<From域>` 的 TXT；DNS 错误若不是“未找到”则直接返回错误（上层按临时/永久处理）。
- 若查不到记录，用 `publicsuffix.EffectiveTLDPlusOne` 取组织域，改查 `_dmarc.<组织域>`，并返回实际命中的 `policyDomain`。
- 仅保留以 `v=DMARC1` 开头的 TXT；过滤后记录数为 0 或多于 1 都按“无记录”处理（返回空记录且无错误），多条记录不会合并也不会报错。
- 解析失败把错误向上返回，由 `Verifier.Apply` 映射为 `permerror`（或临时错误）。

## 13. DMARC 对齐评估与认证结果生成

原文件 `internal/dmarc/evaluate.go` L118-211：

```go
func EvaluateAlignment(fromDomain string, record *Record, results []authres.Result) EvalResult {
	// RFC 7489 6.6.1 Requires A-labels for any matching or comparisons.
	fromDomain, _ = dns.ForLookupASCII(fromDomain)

	var (
		spfAligned   = false
		spfResult    = authres.SPFResult{}
		dkimAligned  = false
		dkimResult   = authres.DKIMResult{}
		dkimPresent  = false
		dkimTempFail = false
	)
	for _, res := range results {
		if dkimRes, ok := res.(*authres.DKIMResult); ok {
			dkimPresent = true

			// We want to return DKIM result for a signature provided by the orgDomain,
			// in case there is none - return any (possibly misaligned) for reference.
			if dkimResult.Value == "" {
				dkimResult = *dkimRes
			}
			if isAligned(fromDomain, dkimRes.Domain, record.DKIMAlignment) {
				dkimResult = *dkimRes
				switch dkimRes.Value {
				case authres.ResultPass:
					dkimAligned = true
				case authres.ResultTempError:
					dkimTempFail = true
				}
			}
		}
		if spfRes, ok := res.(*authres.SPFResult); ok {
			spfResult = *spfRes

			var spfDomain string
			// Should be in A-labels already, but normalize just in case.
			if spfRes.From == "" {
				spfDomain, _ = dns.ForLookupASCII(spfRes.Helo)
			} else {
				spfDomain, _ = dns.ForLookupASCII(spfRes.From)
			}

			aligned := isAligned(fromDomain, spfDomain, record.SPFAlignment)

			if aligned && spfRes.Value == authres.ResultPass {
				spfAligned = true
			}
		}
	}

	res := EvalResult{
		SPFResult:   spfResult,
		SPFAligned:  spfAligned,
		DKIMResult:  dkimResult,
		DKIMAligned: dkimAligned,
	}

	if !dkimPresent || spfResult.Value == "" {
		res.Authres = authres.DMARCResult{
			Value:  authres.ResultNone,
			Reason: "Not enough information (required checks are disabled)",
			From:   fromDomain,
		}
		return res
	}

	if dkimTempFail && !dkimAligned && !spfAligned {
		// We can't be sure whether it is aligned or not. Bail out.
		res.Authres = authres.DMARCResult{
			Value:  authres.ResultTempError,
			Reason: "DKIM authentication temp error",
			From:   fromDomain,
		}
		return res
	}
	if !dkimAligned && spfResult.Value == authres.ResultTempError {
		// We can't be sure whether it is aligned or not. Bail out.
		res.Authres = authres.DMARCResult{
			Value:  authres.ResultTempError,
			Reason: "SPF authentication temp error",
			From:   fromDomain,
		}
		return res
	}

	res.Authres.From = fromDomain
	if dkimAligned || spfAligned {
		res.Authres.Value = authres.ResultPass
	} else {
		res.Authres.Value = authres.ResultFail
		res.Authres.Reason = "No aligned identifiers"
	}
	return res
}
```

- 将 `From` 域规范化为 A-label；遍历全部认证结果：
  - DKIM 结果：记录“首个或对齐签名”的摘要；若签名域与 `From` 域满足记录的 `DKIMAlignment`，则保存该签名，遇 `pass` 置已对齐，遇 `temperror` 记录临时失败。
  - SPF 结果：保存结果并取 `SPF From`（为空则取 `HELO`），若域对齐且结果为 `pass` 则置已对齐。
- 若未出现任何 DKIM 结果或 SPF 结果缺失（即所需检查未启用），DMARC 结论为 `none`，原因 "Not enough information (required checks are disabled)"。
- 若 DKIM 出现临时失败且无任何对齐，或 SPF 为临时错误且 DKIM 未对齐，结论为 `temperror`（由上层 fail closed 转为拒绝）。
- 否则任一认证对齐即 `pass`，都不对齐则 `fail` 且原因 "No aligned identifiers"。

## 14. DMARC 对齐算法：严格与宽松模式

原文件 `internal/dmarc/evaluate.go` L213-232：

```go
func isAligned(fromDomain, authDomain string, mode AlignmentMode) bool {
	if mode == dmarc.AlignmentStrict {
		return strings.EqualFold(fromDomain, authDomain)
	}

	tld, _ := publicsuffix.PublicSuffix(fromDomain)
	if strings.EqualFold(fromDomain, tld) {
		return strings.EqualFold(fromDomain, authDomain)
	}
	orgDomainFrom, err := publicsuffix.EffectiveTLDPlusOne(fromDomain)
	if err != nil {
		return false
	}
	authDomainFrom, err := publicsuffix.EffectiveTLDPlusOne(authDomain)
	if err != nil {
		return false
	}

	return strings.EqualFold(orgDomainFrom, authDomainFrom)
}
```

- 严格模式（`AlignmentStrict`）要求两个域名大小写不敏感完全相等。
- 宽松模式（默认）先取 `From` 域的组织域（public suffix list 的 eTLD+1）；若 `From` 域本身就是公共后缀则退化为严格相等；再将认证域取组织域后比较。
- 该实现依赖内置/加载的公共后缀表，因此特殊 TLD 或私有后缀域名下的对齐结果可能与管理员直觉不同；审计中应核对实际 `pct`/对齐配置与 `From` 域。
- `isAligned` 不处理空串认证域时的报错路径（直接返回 false），防止异常结果被误判为对齐。

## 15. DMARC 策略应用：fail closed、拒绝畸形 From 与 pct 采样

原文件 `internal/dmarc/verifier.go` L137-187：

```go
func (v *Verifier) Apply(authRes []authres.Result) (EvalResult, Policy) {
	data := <-v.fetchCh
	if data.recordErr != nil {
		result := authres.DMARCResult{
			Value:  authres.ResultPermError,
			Reason: "Policy lookup failed: " + data.recordErr.Error(),
			// If may be empty, but it is fine (it will not be included in the field then).
			From: data.fromDomain,
		}
		if dnsErr, ok := data.recordErr.(*net.DNSError); ok && dnsErr.Temporary() {
			result.Value = authres.ResultTempError
			// 'fail closed' behavior, reject the message if a temporary error
			// occurs.
			return EvalResult{
				Authres: result,
			}, dmarc.PolicyReject
		}
		if v.rejectInvalidFrom && errors.Is(data.recordErr, ErrNoAuthorDomain) {
			return EvalResult{
				Authres: result,
			}, dmarc.PolicyReject
		}
		return EvalResult{
			Authres: result,
		}, dmarc.PolicyNone
	}
	if data.record == nil {
		return EvalResult{
			Authres: authres.DMARCResult{
				Value: authres.ResultNone,
				From:  data.fromDomain,
			},
		}, dmarc.PolicyNone
	}

	result := EvaluateAlignment(data.fromDomain, data.record, authRes)
	if result.Authres.Value == authres.ResultPass || result.Authres.Value == authres.ResultNone {
		return result, dmarc.PolicyNone
	}

	if data.record.Percent != nil && rand.Int31n(100) > int32(*data.record.Percent) {
		return result, dmarc.PolicyNone
	}

	policy := data.record.Policy
	if !strings.EqualFold(data.policyDomain, data.fromDomain) && data.record.SubdomainPolicy != "" {
		policy = data.record.SubdomainPolicy
	}

	return result, policy
}
```

- `Apply` 等待异步查询结果：若记录查询出错，结果为 `permerror`；若错误为临时 DNS 错误（`DNSError.Temporary()`），将结果改为 `temperror` 并按“fail closed”返回策略 `PolicyReject`（上层映射为 450）。
- 若启用了 `reject_invalid_from` 且错误是“无有效作者域”（`ErrNoAuthorDomain`），同样返回 `PolicyReject`；否则策略为 `PolicyNone`。
- 无记录时返回 `none` 与 `PolicyNone`；评估结果为 `pass` 或 `none` 时不执行策略。
- `pct` 存在且随机数大于 `pct` 时跳过策略（返回 `PolicyNone`）；否则取记录策略，若 `From` 域是子域且设置了 `SubdomainPolicy` 则采用子域策略。
- 注意 `PolicyReject` 的细节：`FetchRecord` 临时错误的 fail closed 与 `reject_invalid_from` 都属于该分支；而在没有 DMARC 记录且未启用 `reject_invalid_from` 时，畸形 `From` 头不会触发 DMARC 拒绝。

## 16. modify.dkim 配置：密钥路径模板与签名参数

原文件 `internal/modify/dkim/dkim.go` L134-220：

```go
func (m *Modifier) Configure(inlineArgs []string, cfg *config.Map) error {
	if len(inlineArgs) != 0 {
		if len(inlineArgs) == 1 {
			return errors.New("modify.dkim: at least two arguments required")
		}

		m.domains = inlineArgs[0 : len(inlineArgs)-1]
		m.selector = inlineArgs[len(inlineArgs)-1]
	}

	var (
		hashName        string
		keyPathTemplate string
		newKeyAlgo      string
	)

	cfg.Bool("debug", true, false, &m.log.Debug)
	cfg.StringList("domains", false, false, m.domains, &m.domains)
	cfg.String("selector", false, false, m.selector, &m.selector)
	cfg.String("key_path", false, false, "dkim_keys/{domain}_{selector}.key", &keyPathTemplate)
	cfg.StringList("oversign_fields", false, false, oversignDefault, &m.oversignHeader)
	cfg.StringList("sign_fields", false, false, signDefault, &m.signHeader)
	cfg.Enum("header_canon", false, false,
		[]string{string(dkim.CanonicalizationRelaxed), string(dkim.CanonicalizationSimple)},
		dkim.CanonicalizationRelaxed, (*string)(&m.headerCanon))
	cfg.Enum("body_canon", false, false,
		[]string{string(dkim.CanonicalizationRelaxed), string(dkim.CanonicalizationSimple)},
		dkim.CanonicalizationRelaxed, (*string)(&m.bodyCanon))
	cfg.Duration("sig_expiry", false, false, 5*Day, &m.sigExpiry)
	cfg.Enum("hash", false, false,
		[]string{"sha256"}, "sha256", &hashName)
	cfg.Enum("newkey_algo", false, false,
		[]string{"rsa4096", "rsa2048", "ed25519"}, "rsa2048", &newKeyAlgo)
	cfg.Bool("allow_multiple_from", false, false, &m.multipleFromOk)
	cfg.Bool("sign_subdomains", false, false, &m.signSubdomains)

	if _, err := cfg.Process(); err != nil {
		return err
	}

	if len(m.domains) == 0 {
		return errors.New("sign_domain: at least one domain is needed")
	}
	if m.selector == "" {
		return errors.New("sign_domain: selector is not specified")
	}
	if m.signSubdomains && len(m.domains) > 1 {
		return errors.New("sign_domain: only one domain is supported when sign_subdomains is enabled")
	}

	m.hash = hashFuncs[hashName]
	if m.hash == 0 {
		panic("modify.dkim.Init: Hash function allowed by config matcher but not present in hashFuncs")
	}

	for _, domain := range m.domains {
		if _, err := idna.ToASCII(domain); err != nil {
			m.log.Printf("warning: unable to convert domain %s to A-labels form, non-EAI messages will not be signed: %v", domain, err)
		}

		keyValues := strings.NewReplacer("{domain}", domain, "{selector}", m.selector)
		keyPath := keyValues.Replace(keyPathTemplate)

		signer, newKey, err := m.loadOrGenerateKey(keyPath, newKeyAlgo)
		if err != nil {
			return err
		}

		if newKey {
			dnsPath := keyPath + ".dns"
			if filepath.Ext(keyPath) == ".key" {
				dnsPath = keyPath[:len(keyPath)-4] + ".dns"
			}
			m.log.Printf("generated a new %s keypair, private key is in %s, TXT record with public key is in %s,\n"+
				"put its contents into TXT record for %s._domainkey.%s to make signing and verification work",
				newKeyAlgo, keyPath, dnsPath, m.selector, domain)
		}

		normDomain, err := dns.ForLookup(domain)
		if err != nil {
			return fmt.Errorf("sign_skim: unable to normalize domain %s: %w", domain, err)
		}
		m.signers[normDomain] = signer
	}

	return nil
}
```

- 域列表与选择器可来自内联参数（最后一个参数为选择器）或 `domains`/`selector` 指令；未提供域或选择器会在配置阶段报错；启用 `sign_subdomains` 时只允许一个域。
- 默认 `key_path` 模板为 `dkim_keys/{domain}_{selector}.key`；`sig_expiry` 默认 5 天；哈希固定只允许 `sha256`；新密钥算法默认 `rsa2048`（可选 `rsa4096`、`ed25519`）。
- 每个域按模板加载或生成密钥（加载失败会报错）；若生成了新密钥，则打印提示：私钥路径、附带的 `.dns` 公钥记录路径，以及需要发布的 `selector._domainkey.domain` TXT 名称。
- 域规范化后登记到 `signers`；域转为 A-label 失败只告警，非 EAI 邮件将不会被该域签名。
- 上游 `docs/reference/modifiers/dkim.md` 提到的 `require_sender_match` 指令未在此 Configure 中注册；`allow_multiple_from` 只绑定到 `multipleFromOk` 字段，在该文件中未见使用，属于文档与实现差异。

## 17. modify.dkim 正文签名：按信封发件域选 key

原文件 `internal/modify/dkim/dkim.go` L279-368：

```go
func (s *state) RewriteBody(ctx context.Context, h *textproto.Header, body buffer.Buffer) error {
	defer trace.StartRegion(ctx, "modify.dkim/RewriteBody").End()

	var domain string
	if s.from != "" {
		var err error
		_, domain, err = address.Split(s.from)
		if err != nil {
			return err
		}
	}
	// Use first key for null return path (<>) and postmaster (<postmaster>)
	if domain == "" {
		domain = s.m.domains[0]
	}
	selector := s.m.selector

	if s.m.signSubdomains {
		topDomain := s.m.domains[0]
		if strings.HasSuffix(domain, "."+topDomain) {
			domain = topDomain
		}
	}
	normDomain, err := dns.ForLookup(domain)
	if err != nil {
		s.log.Error("unable to normalize domain from envelope sender", err, "domain", domain)
		return nil
	}
	keySigner := s.m.signers[normDomain]
	if keySigner == nil {
		s.log.Msg("no key for domain", "domain", normDomain)
		return nil
	}

	// If the message is non-EAI, we are not allowed to use domains in U-labels,
	// attempt to convert.
	if !s.meta.SMTPOpts.UTF8 {
		var err error
		domain, err = idna.ToASCII(domain)
		if err != nil {
			return nil
		}

		selector, err = idna.ToASCII(selector)
		if err != nil {
			return nil
		}
	}

	opts := dkim.SignOptions{
		Domain:                 domain,
		Selector:               selector,
		Identifier:             "@" + domain,
		Signer:                 keySigner,
		Hash:                   s.m.hash,
		HeaderCanonicalization: s.m.headerCanon,
		BodyCanonicalization:   s.m.bodyCanon,
		HeaderKeys:             s.m.fieldsToSign(h),
	}
	if s.m.sigExpiry != 0 {
		opts.Expiration = time.Now().Add(s.m.sigExpiry)
	}
	signer, err := dkim.NewSigner(&opts)
	if err != nil {
		return exterrors.WithFields(err, map[string]interface{}{"modifier": "modify.dkim"})
	}
	if err := textproto.WriteHeader(signer, *h); err != nil {
		_ = signer.Close()
		return exterrors.WithFields(err, map[string]interface{}{"modifier": "modify.dkim"})
	}
	r, err := body.Open()
	if err != nil {
		_ = signer.Close()
		return exterrors.WithFields(err, map[string]interface{}{"modifier": "modify.dkim"})
	}
	if _, err := io.Copy(signer, r); err != nil {
		_ = signer.Close()
		return exterrors.WithFields(err, map[string]interface{}{"modifier": "modify.dkim"})
	}

	if err := signer.Close(); err != nil {
		return exterrors.WithFields(err, map[string]interface{}{"modifier": "modify.dkim"})
	}

	h.AddRaw([]byte(signer.Signature()))

	s.m.log.DebugMsg("signed", "domain", domain)

	return nil
}
```

- 从 `RewriteSender` 记录的发件地址拆出域；空发件人或无域时选第一个配置域；启用 `sign_subdomains` 时若域名以 `.顶层域` 结尾则折叠为配置的顶层域。
- 规范化域后在 `signers` 中查找密钥；找不到时记录 `no key for domain` 并直接返回（不签名，也不报错）。
- 非 EAI（未使用 SMTPUTF8）会话会把域与选择器转为 ASCII（A-label），失败则放弃签名。
- 组装 `dkim.SignOptions`：签名域、选择器、标识 `@域`、哈希、头/体规范化方式（默认均 relaxed）、待签头字段列表（来自 `fieldsToSign`：对配置字段做去重、按出现次数计入，并对 `oversign_fields` 多追加一次实现“oversign”）；配置了过期时间则设置绝对过期。
- 写入头与正文流后关闭签名器并追加 `DKIM-Signature` 头；出错时通过 `exterrors.WithFields` 标记 `modifier = modify.dkim`。

## 18. DKIM 密钥生成：目录与私钥权限

原文件 `internal/modify/dkim/keys.go` L98-155：

```go
func (m *Modifier) generateAndWrite(keyPath, newKeyAlgo string) (crypto.Signer, error) {
	wrapErr := func(err error) error {
		return fmt.Errorf("modify.dkim: generate %s: %w", keyPath, err)
	}

	m.log.Printf("generating a new %s keypair...", newKeyAlgo)

	var (
		pkey     crypto.Signer
		dkimName = newKeyAlgo
		err      error
	)
	switch newKeyAlgo {
	case "rsa4096":
		dkimName = "rsa"
		pkey, err = rsa.GenerateKey(rand.Reader, 4096)
	case "rsa2048":
		dkimName = "rsa"
		pkey, err = rsa.GenerateKey(rand.Reader, 2048)
	case "ed25519":
		_, pkey, err = ed25519.GenerateKey(rand.Reader)
	default:
		err = fmt.Errorf("unknown key algorithm: %s", newKeyAlgo)
	}
	if err != nil {
		return nil, wrapErr(err)
	}

	keyBlob, err := x509.MarshalPKCS8PrivateKey(pkey)
	if err != nil {
		return nil, wrapErr(err)
	}

	// 0777 because we have public keys in here too and they don't
	// need protection. Individual private key files have 0600 perms.
	if err := os.MkdirAll(filepath.Dir(keyPath), 0o777); err != nil {
		return nil, wrapErr(err)
	}

	_, err = writeDNSRecord(keyPath, dkimName, pkey)
	if err != nil {
		return nil, wrapErr(err)
	}

	f, err := os.OpenFile(keyPath, os.O_WRONLY|os.O_CREATE|os.O_EXCL, 0o600)
	if err != nil {
		return nil, wrapErr(err)
	}

	if err := pem.Encode(f, &pem.Block{
		Type:  "PRIVATE KEY",
		Bytes: keyBlob,
	}); err != nil {
		return nil, wrapErr(err)
	}

	return pkey, nil
}
```

- 按 `newkey_algo` 生成 RSA 4096、RSA 2048 或 Ed25519 密钥；RDNS 名映射：RSA 记作 `rsa`，Ed25519 原样。
- 私钥以 PKCS#8 编码，写入 PEM 块 `PRIVATE KEY`；文件以 `O_CREATE|O_EXCL` 独占创建，权限 `0600`，已存在时不会覆盖。
- 密钥目录使用 `0777` 创建（注释说明目录中还有公钥文件，不需要保护）；而私钥文件单独为 `0600`，符合“目录可列但私钥仅属主可读”的布局。
- 生成密钥前先写 `.dns` 公钥文件；若写私钥失败会留下 `.dns` 文件，运维清理时需注意。

## 19. DKIM 公钥 TXT 记录格式

原文件 `internal/modify/dkim/keys.go` L157-188：

```go
func writeDNSRecord(keyPath, dkimAlgoName string, pkey crypto.Signer) (string, error) {
	var (
		keyBlob []byte
		pubkey  = pkey.Public()
	)
	switch pubkey := pubkey.(type) {
	case *rsa.PublicKey:
		var err error
		keyBlob, err = x509.MarshalPKIXPublicKey(pubkey)
		if err != nil {
			return "", err
		}
	case ed25519.PublicKey:
		keyBlob = pubkey
	default:
		panic("modify.dkim.writeDNSRecord: unknown key algorithm")
	}

	dnsPath := keyPath + ".dns"
	if filepath.Ext(keyPath) == ".key" {
		dnsPath = keyPath[:len(keyPath)-4] + ".dns"
	}
	dnsF, err := os.Create(dnsPath)
	if err != nil {
		return "", err
	}
	keyRecord := fmt.Sprintf("v=DKIM1; k=%s; p=%s", dkimAlgoName, base64.StdEncoding.EncodeToString(keyBlob))
	if _, err := io.WriteString(dnsF, keyRecord); err != nil {
		return "", err
	}
	return dnsPath, nil
}
```

- 公钥按算法编码：RSA 使用 PKIX SubjectPublicKeyInfo，Ed25519 直接使用 32 字节公钥。
- `.dns` 路径规则：若密钥路径以 `.key` 结尾则替换为 `.dns`，否则在路径后追加 `.dns`。
- 文件内容为 `v=DKIM1; k=<算法>; p=<Base64 公钥>`，缺少 `h=` 等限定；管理员需把该内容发布到 `selector._domainkey.<domain>` 的 TXT 记录。
- 代码未对 `.dns` 文件权限做限制，也未调用 `Sync`/`Close`（文件用完未显式关闭，依赖 GC），属于实现层面的资源细节。

## 20. 消息元数据：隔离、原始收件人与敏感连接字段

原文件 `framework/module/msgmetadata.go` L84-139：

```go
type MsgMetadata struct {
	// Unique identifier for this message. Randomly generated by the
	// message source module.
	ID string

	// Original message sender address as it was received by the message source.
	//
	// Note that this field is meant for use for tracing purposes.
	// All routing and other decisions should be made based on the sender address
	// passed separately (for example, mailFrom argument for CheckSender function)
	// Note that addresses may contain unescaped Unicode characters.
	OriginalFrom string

	// If set - no SrcHostname and SrcAddr will be added to Received
	// header. These fields are still written to the server log.
	DontTraceSender bool

	// Quarantine is a message flag that is should be set if message is
	// considered "suspicious" and should be put into "Junk" folder
	// in the storage.
	//
	// This field should not be modified by the checks that verify
	// the message. It is set only by the message pipeline.
	Quarantine bool

	// OriginalRcpts contains the mapping from the final recipient to the
	// recipient that was presented by the client.
	//
	// MsgPipeline will update that field when recipient modifiers
	// are executed.
	//
	// It should be used when reporting information back to client (via DSN,
	// for example) to prevent disclosing information about aliases
	// which is usually unwanted.
	OriginalRcpts map[string]string

	// SMTPOpts contains the SMTP MAIL FROM command arguments, if the message
	// was accepted over SMTP or SMTP-like protocol (such as LMTP).
	//
	// Note that the Size field should not be used as source of information about
	// the body size. Especially since it counts the header too whereas
	// Buffer.Len does not.
	SMTPOpts smtp.MailOptions

	// Conn contains the information about the underlying protocol connection
	// that was used to accept this message. The referenced instance may be shared
	// between multiple messages.
	//
	// It can be nil for locally generated messages.
	Conn *ConnState

	// This is set by endpoint/smtp to indicate that body contains "TLS-Required: No"
	// header. It is only meaningful if server has seen the body at least once
	// (e.g. the message was passed via queue).
	TLSRequireOverride bool
}
```

- `MsgMetadata` 是贯穿管线、检查、修饰、投递与队列持久化的核心结构；注释明确模块应避免持有引用并应使用 `DeepCopy`，且该结构会被队列以 JSON 序列化到磁盘，新增字段需考虑兼容性。
- `DontTraceSender` 被设置后，`Received` 头不写入来源主机名与地址（仍写服务端日志）；`Quarantine` 只应由管线设置；`OriginalRcpts` 保存“最终收件人 → 客户端原始收件人”的映射用于 DSN 隐藏别名。
- `TLSRequireOverride` 由 SMTP 端点根据正文中的 `TLS-Required: No` 设置，注释强调它只有在服务端至少见过一次正文（例如经队列）时才有意义。
- 注意连接状态 `Conn.AuthPassword` 的注释要求序列化前清除；具体清空动作在队列元数据写盘路径完成（见第 04 篇）。

## 未覆盖范围与复验方法

本篇未覆盖：`internal/dmarc/dmarc.go`（策略常量与记录包装）、`internal/check/requiretls` 检查器（未归档）、SPF 库 `blitiri.com.ar/go/spf` 与 `go-msgauth` 内部的验签/规范化算法、`modify/envelope` 与收件人重写、队列与远程投递（第 04 篇）。上游文档 `docs/reference/checks/spf.md` 与 `docs/reference/modifiers/dkim.md` 的默认值/指令差异已在此标出。

复验方法：在 `上游原文/Maddy-v0.9.8/` 下核对该篇引用的每个文件与行号；重点复核 `spf.go` Configure 的默认动作与 `docs/reference/checks/spf.md` 的文字描述，`modify/dkim/dkim.go` Configure 中出现的指令名与 `struct` 字段使用情况，以及 `dmarc/verifier.go` 中临时错误与 `reject_invalid_from` 的分支。
