# 注释 02：密码哈希、密码策略、MFA、查找恢复码与恢复/验证链接

本注释静态阅读固定提交中的认证因素实现：Argon2 与 bcrypt 的生成格式、`hash.Compare` 对多种遗留哈希的分发；密码验证器的最小长度、标识符相似度与 HaveIBeenPwned k-anonymity 查询；密码登录、迁移、注册与设置流程；TOTP 密钥生成/校验与设置启用；WebAuthn 与 Passkey 登录验证；查找恢复码（lookup secret）的生成、确认与一次性消费；以及恢复码（code）与恢复/验证链接（link）的流程状态推进与会话签发。

固定上游：

- `ory/kratos`，标签 `v26.2.0`，提交 `9d7085948039ffb8960160d4979f71527b5cf4d5`，许可 Apache-2.0，取得日期 2026-12-21。

原文件（路径相对仓库根，原文在 [`../上游原文/Kratos-v26.2.0/`](../上游原文/Kratos-v26.2.0/LICENSE) 下同名位置）：

- `hash/hasher_argon2.go`
- `hash/hasher_bcrypt.go`
- `hash/hash_comparator.go`
- `selfservice/strategy/password/validator.go`
- `selfservice/strategy/password/login.go`
- `selfservice/strategy/password/registration.go`
- `selfservice/strategy/password/settings.go`
- `selfservice/strategy/totp/generator.go`
- `selfservice/strategy/totp/login.go`
- `selfservice/strategy/totp/settings.go`
- `selfservice/strategy/webauthn/login.go`
- `selfservice/strategy/webauthn/strategy.go`
- `selfservice/strategy/passkey/passkey_login.go`
- `selfservice/strategy/lookup/login.go`
- `selfservice/strategy/lookup/settings.go`
- `selfservice/strategy/code/strategy.go`
- `selfservice/strategy/code/strategy_recovery.go`
- `selfservice/strategy/link/strategy_recovery.go`
- `selfservice/strategy/link/strategy_verification.go`

对应主文章节：第 4 章（密码哈希、密码策略与迁移）、第 5 章（第二因素：TOTP、WebAuthn、Passkey、查找码与 AAL）、第 6 章（恢复与验证：验证码、链接、管理端恢复链接与恢复会话）、第 11 章（Courier、消息队列、模板与投递通道）、第 13 章（失败模式、默认配置与检测盲区）。

说明：代码块为上游原文节选，未改动代码字符；中文说明写在代码块后的条目里。行号均指固定提交中的原文件行号，不是本文件的页内行号。所有判断来自静态阅读，未安装、启动或执行 Kratos、Go 工具链、数据库或任何脚本。

---

## 1. 密码哈希生成与比较

原文件 `hash/hasher_argon2.go` L49-91：

```go
func (h *Argon2) Generate(ctx context.Context, password []byte) (_ []byte, err error) {
	conf := h.c.Config().HasherArgon2(ctx)

	_, span := otel.GetTracerProvider().Tracer(tracingComponent).Start(ctx, "hash.Generate", trace.WithAttributes(
		attribute.String("hash.type", "argon2id"),
		attribute.String("hash.config", fmt.Sprintf("%#v", conf)),
	))
	defer otelx.End(span, &err)

	salt := make([]byte, conf.SaltLength)
	if _, err := rand.Read(salt); err != nil {
		return nil, err
	}

	// ensure that the context is not canceled before doing the heavy lifting
	if ctx.Err() != nil {
		return nil, ctx.Err()
	}

	// Pass the plaintext password, salt and parameters to the argon2.IDKey
	// function. This will generate a hash of the password using the Argon2id
	// variant.
	hash := argon2.IDKey(password, salt, conf.Iterations, toKB(conf.Memory), conf.Parallelism, conf.KeyLength)

	var b bytes.Buffer
	if _, err := fmt.Fprintf(
		&b,
		"$argon2id$v=%d$m=%d,t=%d,p=%d$%s$%s",
		argon2.Version, toKB(conf.Memory), conf.Iterations, conf.Parallelism,
		base64.RawStdEncoding.EncodeToString(salt),
		base64.RawStdEncoding.EncodeToString(hash),
	); err != nil {
		span.RecordError(err)
		span.SetStatus(codes.Error, err.Error())
		return nil, errors.WithStack(err)
	}

	return b.Bytes(), nil
}

func (h *Argon2) Understands(hash []byte) bool {
	return IsArgon2idHash(hash)
}
```

- `Generate` 先按当前 `Argon2` 配置计算内存（字节转 KB）与线程数，用 `rand.Read` 生成 16 字节盐（`SaltLength` 默认配置；默认值见 `driver/config/config.go`），再调用 `argon2.IDKey` 派生密钥（L49-70）。
- 输出采用 PHC 字符串格式 `$argon2id$v=%d$m=%d,t=%d,p=%d$salt$hash`，盐与哈希使用 `RawStdEncoding`（无填充标准 Base64）编码（L72-86）。参数被编码进字符串，因此后续验证可以按旧参数复现，即使全局配置改变。
- `Understands` 通过 `strings.HasPrefix(hash, "$argon2id$")` 判断（L89-91）。密码登录时若旧哈希不被当前 hasher 识别，会触发重新哈希迁移（见第 2 节）。
- 默认配置：内存 128 MB、迭代 1、盐 16 字节、密钥 32 字节、预期耗时 500 ms、偏差 500 ms、并行度 `runtime.NumCPU()*2`（`driver/config/config.go` L204-212、L349）。这些默认值可被配置覆盖；`ExpectedDuration`/`ExpectedDeviation` 还被密码登录失败路径用于随机延时。

原文件 `hash/hasher_bcrypt.go` L36-77：

```go
func (h *Bcrypt) Generate(ctx context.Context, password []byte) (_ []byte, err error) {
	conf := h.c.Config().HasherBcrypt(ctx)

	_, span := otel.GetTracerProvider().Tracer(tracingComponent).Start(ctx, "hash.Generate", trace.WithAttributes(
		attribute.String("hash.type", "bcrypt"),
		attribute.String("hash.config", fmt.Sprintf("%#v", conf)),
	))
	defer otelx.End(span, &err)

	if err := validateBcryptPasswordLength(password); err != nil {
		return nil, err
	}

	// ensure that the context is not canceled before doing the heavy lifting
	if ctx.Err() != nil {
		return nil, ctx.Err()
	}

	hash, err := bcrypt.GenerateFromPassword(password, int(conf.Cost))
	if err != nil {
		return nil, err
	}

	return hash, nil
}

func validateBcryptPasswordLength(password []byte) error {
	// Bcrypt truncates the password to the first 72 bytes, following the OpenBSD implementation,
	// so if password is longer than 72 bytes, function returns an error
	// See https://en.wikipedia.org/wiki/Bcrypt#User_input
	if len(password) > 72 {
		return schema.NewPasswordPolicyViolationError(
			"#/password",
			text.NewErrorValidationPasswordMaxLength(72, len(password)),
		)
	}
	return nil
}

func (h *Bcrypt) Understands(hash []byte) bool {
	return IsBcryptHash(hash)
}
```

- `Generate` 先校验密码长度：bcrypt 只接受至多 72 字节的密码，超过时返回 `ErrPasswordTooLong`（由 `validateBcryptPasswordLength` 实现，L36-38、L62-73）。这解释了某些超长口令在导入/注册时被拒绝的具体边界。
- 成本参数来自配置（默认 12，非开发模式强制不低于 12，见 `driver/config/config.go` L554-561）；`bcrypt.GenerateFromPassword` 产生 `$2a$`/`$2b$` 形式哈希（L40-53）。
- `Understands` 用 `bcrypt.Cost` 判断哈希前缀是否可解析（L75-77）；因此历史 bcrypt 哈希即使 cost 低于当前默认，也会被接受并在登录成功后按新配置重新哈希。

原文件 `hash/hash_comparator.go` L141-154：

```go
func Compare(ctx context.Context, password, hash []byte) (err error) {
	ctx, span := otel.GetTracerProvider().Tracer(tracingComponent).Start(ctx, "hash.Compare")
	defer otelx.End(span, &err)

	for _, h := range supportedHashers {
		if h.Is(hash) {
			span.SetAttributes(attribute.String("hash.type", h.Name))
			return h.Comparator(ctx, password, hash)
		}
	}

	span.SetAttributes(attribute.String("hash.type", "unknown"))
	return errors.WithStack(ErrUnknownHashAlgorithm)
}
```

- `Compare` 遍历 `supportedHashers`（L141-154），对每个 `SupportedHasher` 先调 `Is(hash)` 识别格式，再调其 `Compare` 校验；都不匹配返回 `ErrUnknownHashAlgorithm`。
- `supportedHashers` 列表（L73-139，正文引用）覆盖 md5crypt、bcrypt、sha256crypt、sha512crypt、argon2id、argon2i、pbkdf2、scrypt、ssha、sha、firebasescrypt、md5 与 hmac。支持面很宽，意味着管理导入的预计算哈希可以是多种历史格式，而登录成功后再被 `Hasher.Understands` 触发迁移到当前算法。

原文件 `hash/hash_comparator.go` L424-432：

```go
func IsValidHashFormat(hash []byte) bool {
	for _, h := range supportedHashers {
		if h.Is(hash) {
			return true
		}
	}

	return false
}
```

- `IsValidHashFormat` 遍历所有受支持 hasher 的识别函数（L424-432），命中任意一种即返回真。管理端导入 `hashed_password` 时正是用它做格式前置校验（见注释 01 的 `handler_import.go` L69-71）。
- 该函数只判断“格式是否受支持”，不验证该哈希是否与某个密码匹配，也不验证参数是否安全（例如极低迭代次数或弱 scrypt 参数仍算合法格式）；因此导入路径的强度控制依赖上游提供方或后续登录迁移。

## 2. 密码登录、迁移与注册/设置

原文件 `selfservice/strategy/password/login.go` L51-157：

```go
func (s *Strategy) Login(w http.ResponseWriter, r *http.Request, f *login.Flow, _ *session.Session) (i *identity.Identity, err error) {
	ctx, span := s.d.Tracer(r.Context()).Tracer().Start(r.Context(), "selfservice.strategy.password.Strategy.Login")
	defer otelx.End(span, &err)

	if err := login.CheckAAL(f, identity.AuthenticatorAssuranceLevel1); err != nil {
		span.SetAttributes(attribute.String("not_responsible_reason", "requested AAL is not AAL1"))
		return nil, err
	}

	if err := flow.MethodEnabledAndAllowedFromRequest(r, f.GetFlowName(), s.ID().String(), s.d); err != nil {
		return nil, err
	}

	var p updateLoginFlowWithPasswordMethod
	if err := decoderx.Decode(r, &p,
		decoderx.HTTPDecoderSetValidatePayloads(true),
		decoderx.MustHTTPRawJSONSchemaCompiler(loginSchema),
		decoderx.HTTPDecoderJSONFollowsFormFormat()); err != nil {
		return nil, s.handleLoginError(r, f, p, err)
	}
	f.TransientPayload = p.TransientPayload

	if err := flow.EnsureCSRF(s.d, r, f.Type, s.d.Config().DisableAPIFlowEnforcement(ctx), s.d.GenerateCSRFToken, p.CSRFToken); err != nil {
		return nil, s.handleLoginError(r, f, p, err)
	}

	identifier := cmp.Or(p.Identifier, p.LegacyIdentifier)
	i, c, err := s.d.PrivilegedIdentityPool().FindByCredentialsIdentifier(ctx, s.ID(), identifier)
	if err != nil {
		time.Sleep(x.RandomDelay(s.d.Config().HasherArgon2(ctx).ExpectedDuration, s.d.Config().HasherArgon2(ctx).ExpectedDeviation))
		return nil, s.handleLoginError(r, f, p, errors.WithStack(schema.NewInvalidCredentialsError()))
	}

	var o identity.CredentialsPassword
	d := json.NewDecoder(bytes.NewBuffer(c.Config))
	if err := d.Decode(&o); err != nil {
		return nil, x.WrapWithIdentityIDError(errors.WithStack(herodot.ErrInternalServerError.WithReason("The password credentials could not be decoded properly").WithDebug(err.Error()).WithWrap(err)), i.ID)
	}

	if o.ShouldUsePasswordMigrationHook() {
		pwHook := s.d.Config().PasswordMigrationHook(ctx)
		if !pwHook.Enabled {
			return nil, x.WrapWithIdentityIDError(errors.WithStack(herodot.ErrMisconfiguration.WithReasonf("Password migration hook is not enabled but password migration is requested.")), i.ID)
		}

		migrationHook := hook.NewPasswordMigrationHook(s.d, &pwHook.Config)
		err = migrationHook.Execute(ctx, r, f, &hook.PasswordMigrationRequest{
			Identifier: identifier,
			Password:   p.Password,
			Identity:   i,
		})
		if err != nil {
			return nil, s.handleLoginError(r, f, p, x.WrapWithIdentityIDError(err, i.ID))
		}

		if err := s.migratePasswordHash(ctx, i.ID, []byte(p.Password)); err != nil {
			return nil, s.handleLoginError(r, f, p, x.WrapWithIdentityIDError(err, i.ID))
		}
	} else {
		if err := hash.Compare(ctx, []byte(p.Password), []byte(o.HashedPassword)); err != nil {
			return nil, s.handleLoginError(r, f, p, errors.WithStack(x.WrapWithIdentityIDError(schema.NewInvalidCredentialsError(), i.ID)))
		}

		if !s.d.Hasher(ctx).Understands([]byte(o.HashedPassword)) {
			if err := s.migratePasswordHash(ctx, i.ID, []byte(p.Password)); err != nil {
				s.d.Logger().Warnf("Unable to migrate password hash for identity %s: %s Keeping existing password hash and continuing.", i.ID, x.WrapWithIdentityIDError(err, i.ID))
			}
		}
	}

	f.Active = s.ID()
	if err = s.d.LoginFlowPersister().UpdateLoginFlow(ctx, f); err != nil {
		return nil, s.handleLoginError(r, f, p, errors.WithStack(x.WrapWithIdentityIDError(herodot.ErrInternalServerError.WithReason("Could not update flow").WithDebug(err.Error()), i.ID)))
	}

	return i, nil
}

func (s *Strategy) migratePasswordHash(ctx context.Context, identifier uuid.UUID, password []byte) (err error) {
	ctx, span := s.d.Tracer(ctx).Tracer().Start(ctx, "selfservice.strategy.password.Strategy.migratePasswordHash")
	defer otelx.End(span, &err)

	hpw, err := s.d.Hasher(ctx).Generate(ctx, password)
	if err != nil {
		return err
	}
	co, err := json.Marshal(&identity.CredentialsPassword{HashedPassword: string(hpw)})
	if err != nil {
		return errors.Wrap(err, "unable to encode password configuration to JSON")
	}

	i, err := s.d.PrivilegedIdentityPool().GetIdentityConfidential(ctx, identifier)
	if err != nil {
		return err
	}

	c, ok := i.GetCredentials(s.ID())
	if !ok {
		return errors.New("expected to find password credential but could not")
	}

	c.Config = co
	i.SetCredentials(s.ID(), *c)

	return s.d.IdentityManager().Update(ctx, i, identity.ManagerAllowWriteProtectedTraits)
}

```

- 登录策略要求流程 `RequestedAAL == aal1`（L55-58），再检查方法启用与请求体、CSRF（L60-75）。
- `FindByCredentialsIdentifier` 未找到身份时，先 `time.Sleep(x.RandomDelay(ExpectedDuration, ExpectedDeviation))` 再做无效凭证处理（L77-82）。这一步用 Argon2 的预期耗时/偏差模拟哈希计算时间，用于降低通过响应时间区分“用户不存在”与“密码错误”的风险；但随机延时的实际分布与配置有关。
- 若密码凭证带 `use_password_migration_hook` 标志（L90-108），必须配置启用 `PasswordMigrationHook`，否则返回 500 配置错误；执行迁移 hook 后调用 `migratePasswordHash` 把明文密码按当前 hasher 哈希并写回。
- 普通路径使用 `hash.Compare`（L110-112）校验，失败返回通用无效凭证错误；校验通过但当前 `Hasher.Understands` 不识别旧哈希时尝试 `migratePasswordHash`，迁移失败只记 Warn 并继续登录（L114-118），因此旧哈希仍可能长期保留。
- `f.Active` 设为 `password` 并更新 login flow（L121-124），返回身份对象。该策略没有在此处直接创建会话，会话激活由登录 hook 链完成（见注释 03）。

原文件 `selfservice/strategy/password/registration.go` L89-193：

```go
func (s *Strategy) Register(_ http.ResponseWriter, r *http.Request, f *registration.Flow, i *identity.Identity) (err error) {
	ctx, span := s.d.Tracer(r.Context()).Tracer().Start(r.Context(), "selfservice.strategy.password.Strategy.Register")
	defer otelx.End(span, &err)

	if err := flow.MethodEnabledAndAllowedFromRequest(r, f.GetFlowName(), s.ID().String(), s.d); err != nil {
		return err
	}

	ds, err := f.IdentitySchema.URL(ctx, s.d.Config())
	if err != nil {
		return err
	}

	var p UpdateRegistrationFlowWithPasswordMethod
	if err := s.decode(&p, r, ds); err != nil {
		return s.handleRegistrationError(r, f, p, err)
	}

	f.TransientPayload = p.TransientPayload

	if err := flow.EnsureCSRF(s.d, r, f.Type, s.d.Config().DisableAPIFlowEnforcement(ctx), s.d.GenerateCSRFToken, p.CSRFToken); err != nil {
		return s.handleRegistrationError(r, f, p, err)
	}

	if len(p.Password) == 0 {
		return s.handleRegistrationError(r, f, p, schema.NewRequiredError("#/password", "password"))
	}

	if len(p.Traits) == 0 {
		p.Traits = json.RawMessage("{}")
	}

	hpw := make(chan []byte)
	errC := make(chan error)
	go func() {
		defer close(hpw)
		defer close(errC)

		h, err := s.d.Hasher(ctx).Generate(ctx, []byte(p.Password))
		if err != nil {
			errC <- err
			return
		}
		hpw <- h
	}()

	if err != nil {
		return s.handleRegistrationError(r, f, p, err)
	}

	i.Traits = identity.Traits(p.Traits)
	// We have to set the credential here, so the identity validator can populate the identifiers.
	// The password hash is computed in parallel and set later.
	if err := i.SetCredentialsWithConfig(s.ID(), identity.Credentials{Type: s.ID(), Identifiers: []string{}}, json.RawMessage("{}")); err != nil {
		return s.handleRegistrationError(r, f, p, err)
	}

	if err := s.validateCredentials(ctx, i, p.Password); err != nil {
		return s.handleRegistrationError(r, f, p, err)
	}

	select {
	case err := <-errC:
		return s.handleRegistrationError(r, f, p, err)
	case h := <-hpw:
		co, err := json.Marshal(&identity.CredentialsPassword{HashedPassword: string(h)})
		if err != nil {
			return s.handleRegistrationError(r, f, p, errors.WithStack(herodot.ErrInternalServerError.WithReasonf("Unable to encode password options to JSON: %s", err)))
		}
		i.UpsertCredentialsConfig(s.ID(), co, 0)
	}

	return nil
}

func (s *Strategy) validateCredentials(ctx context.Context, i *identity.Identity, pw string) (err error) {
	ctx, span := s.d.Tracer(ctx).Tracer().Start(ctx, "selfservice.strategy.password.Strategy.validateCredentials")
	defer otelx.End(span, &err)

	if err := s.d.IdentityValidator().Validate(ctx, i); err != nil {
		return err
	}

	c, ok := i.GetCredentials(identity.CredentialsTypePassword)
	if !ok {
		// This should never happen
		return errors.WithStack(x.PseudoPanic.WithReasonf("identity object did not provide the %s CredentialType unexpectedly", identity.CredentialsTypePassword))
	} else if len(c.Identifiers) == 0 {
		return schema.NewMissingIdentifierError()
	}

	for _, id := range c.Identifiers {
		if err := s.d.PasswordValidator().Validate(ctx, id, pw); err != nil {
			if herodotErr := new(herodot.DefaultError); errors.As(err, &herodotErr) {
				return err
			}
			if message := new(text.Message); errors.As(err, &message) {
				return schema.NewPasswordPolicyViolationError("#/password", message)
			}
			return schema.NewPasswordPolicyViolationError("#/password", text.NewErrorValidationPasswordPolicyViolationGeneric(err.Error()))
		}
	}

	return nil
}
```

- 注册策略先检查方法、解码（使用该 flow 的 identity schema URL，L97-105）、校验 CSRF（L109-111），要求密码与 traits 非空（L113-119）。
- 哈希生成与凭证校验并行：goroutine 调 `Hasher.Generate`（L121-133），主路径先把 traits 写入身份并预置空的 password 凭证（L139-144），再调用 `validateCredentials`（L146-148）——顺序设计是为了让 identity schema 扩展先根据 traits 填充 `Identifiers`，再对每个标识符执行密码策略（L164-190）。
- 校验通过后从 channel 读取哈希，序列化 `CredentialsPassword{HashedPassword}` 并 `UpsertCredentialsConfig`（L150-159）。注意 `validateCredentials` 在标识符为空时返回 `schema.NewMissingIdentifierError()`（L176-178）；若 schema 未把任何字段标记为 password identifier，注册会在校验阶段失败。
- 策略错误映射（L180-190）：`herodot.DefaultError` 原样返回（视为服务端/上游错误），`text.Message` 包装为密码策略违规字段错误，其它错误再包一层通用策略违规。`validateCredentials` 内对 `IdentityValidator().Validate` 的调用（L168-170）同时触发 schema 扩展刷新可用 AAL 与地址。

原文件 `selfservice/strategy/password/settings.go` L142-214：

```go
func isNewPasswordSameAsOld(ctx context.Context, oldHashedPassword string, newPassword string) bool {
	if oldHashedPassword == "" {
		return false
	}

	// `hash.Compare` returns `nil` on 'success' i.e. old and new are the same.
	return hash.Compare(ctx, []byte(newPassword), []byte(oldHashedPassword)) == nil
}

func (s *Strategy) continueSettingsFlow(ctx context.Context, r *http.Request, ctxUpdate *settings.UpdateContext, p updateSettingsFlowWithPasswordMethod) error {
	if err := flow.MethodEnabledAndAllowed(ctx, flow.SettingsFlow, s.SettingsStrategyID(), p.Method, s.d); err != nil {
		return err
	}

	if err := flow.EnsureCSRF(s.d, r, ctxUpdate.Flow.Type, s.d.Config().DisableAPIFlowEnforcement(ctx), s.d.GenerateCSRFToken, p.CSRFToken); err != nil {
		return err
	}

	if ctxUpdate.Session.AuthenticatedAt.Add(s.d.Config().SelfServiceFlowSettingsPrivilegedSessionMaxAge(ctx)).Before(time.Now()) {
		return errors.WithStack(settings.NewFlowNeedsReAuth())
	}

	if len(p.Password) == 0 {
		return schema.NewRequiredError("#/password", "password")
	}

	i, err := s.d.PrivilegedIdentityPool().GetIdentityConfidential(ctx, ctxUpdate.Session.Identity.ID)
	if err != nil {
		return err
	}

	g, ctx := errgroup.WithContext(ctx)
	var newPasswordHash []byte
	// Extract an immutable value to avoid data races between goroutines.
	oldHashedPassword := getPasswordHashFromCredential(i.Credentials)

	// Do in parallel due to limitations of the `bcrypt` library and for performance:
	// - `hash(newPassword)` (expensive).
	// - Check that the new password is not the same as the old password,
	//   which internally computes `hash(newPassword)` (expensive).
	// - `validateCredentials` which may call the HaveIBeenPawned external API.
	g.Go(func() error {
		var err error
		newPasswordHash, err = s.d.Hasher(ctx).Generate(ctx, []byte(p.Password))
		return err
	})
	g.Go(func() error {
		if isNewPasswordSameAsOld(ctx, oldHashedPassword, p.Password) {
			return schema.NewPasswordPolicyViolationError("#/password", text.NewErrorValidationPasswordNewSameAsOld())
		}
		return nil
	})
	g.Go(func() error {
		// Note: this goroutine mutates `i` so careful not to share it with other goroutines!

		// The credentials could have been modified in many ways possible. To keep it simple, we reset, and the validators
		// will populate it correctly.
		i.UpsertCredentialsConfig(s.ID(), []byte("{}"), 0)
		return s.validateCredentials(ctx, i, p.Password)
	})
	if err := g.Wait(); err != nil {
		return err
	}

	co, err := json.Marshal(&identity.CredentialsPassword{HashedPassword: string(newPasswordHash)})
	if err != nil {
		return errors.WithStack(herodot.ErrInternalServerError.WithReasonf("Unable to encode password options to JSON: %s", err))
	}
	i.UpsertCredentialsConfig(s.ID(), co, 0)
	ctxUpdate.UpdateIdentity(i)

	return nil
}
```

- `isNewPasswordSameAsOld`（L142-150）用当前 hasher 与 `hash.Compare` 比较旧哈希；若旧哈希无法识别，比较失败返回 false，后续会允许改密。该函数用于防止把密码设成与当前相同。
- `continueSettingsFlow`（L151-214）先检查会话特权：`Session.AuthenticatedAt + SelfServiceFlowSettingsPrivilegedSessionMaxAge` 必须晚于当前时间，否则返回 `settings.NewFlowNeedsReAuth()`（L151-156，默认最大时长 1 小时，见 `driver/config/config.go` L1348-1350）。这是密码修改等敏感设置操作的再认证门槛。
- 新旧密码相同检查在并行生成新哈希之前执行（L160 起），随后并行调用 `Hasher.Generate` 与密码策略校验（L168-196），校验通过后写入新哈希并 `ctxUpdate.UpdateIdentity(i)`（L206-213）。若新密码策略失败，流程会返回对应的策略错误并保留原密码。
- 该文件前部（L77-140，正文引用）还实现 `Settings` 入口：要求 AAL1、CSRF、读取当前密码凭证并调用本函数。整个路径最终由 `PostSettingsHook` 在特权会话校验下落到 `IdentityManager().Update`（见注释 03）。

## 3. TOTP 生成、登录与设置启用

原文件 `selfservice/strategy/totp/generator.go` L27-46：

```go
const secretSize = 160 / 8
const digits = otp.DigitsSix

func NewKey(ctx context.Context, accountName string, d interface {
	config.Provider
}) (*otp.Key, error) {
	key, err := stdtotp.Generate(stdtotp.GenerateOpts{
		Issuer:      d.Config().TOTPIssuer(ctx),
		AccountName: accountName,
		SecretSize:  secretSize,
		Digits:      digits,
		Period:      30,
	})
	if err != nil {
		return nil, errors.WithStack(err)
	}

	return key, err
}

```

- 常量 `secretSize = 160 / 8` 即 20 字节（160 位）共享密钥，`digits = otp.DigitsSix`、周期 30 秒（`Period: 30`），签发者来自配置 `TOTPIssuer`（默认取 `SelfPublicURL` 的主机名，见 `driver/config/config.go` L601-603）。
- `NewKey(ctx, accountName, deps)` 生成随机密钥并返回 `otpauth://` URL（L30-45）；账户名通常是身份标识符（如邮箱），因此二维码/URL 会包含账户名与 issuer。`KeyToHTMLImage` 使用 `key.Image` 生成 PNG 再嵌入 HTML（L47-59）。
- 该密钥以 `totp_url` 字段保存在 `identity.CredentialsTOTPConfig` 中（`identity/credentials_totp.go` L6-12，正文引用），与密码哈希不同，它是可逆的共享密钥；数据库读权或备份泄露可导致 TOTP 被克隆。

原文件 `selfservice/strategy/totp/login.go` L92-143：

```go
func (s *Strategy) Login(_ http.ResponseWriter, r *http.Request, f *login.Flow, sess *session.Session) (i *identity.Identity, err error) {
	ctx, span := s.d.Tracer(r.Context()).Tracer().Start(r.Context(), "selfservice.strategy.totp.Strategy.Login")
	defer otelx.End(span, &err)

	if err := login.CheckAAL(f, identity.AuthenticatorAssuranceLevel2); err != nil {
		span.SetAttributes(attribute.String("not_responsible_reason", "requested AAL is not AAL2"))
		return nil, err
	}

	if err := flow.MethodEnabledAndAllowedFromRequest(r, f.GetFlowName(), s.ID().String(), s.d); err != nil {
		return nil, err
	}

	var p updateLoginFlowWithTotpMethod
	if err := decoderx.Decode(r, &p,
		decoderx.HTTPDecoderSetValidatePayloads(true),
		decoderx.MustHTTPRawJSONSchemaCompiler(loginSchema),
		decoderx.HTTPDecoderJSONFollowsFormFormat()); err != nil {
		return nil, s.handleLoginError(r, f, err)
	}
	f.TransientPayload = p.TransientPayload

	if err := flow.EnsureCSRF(s.d, r, f.Type, s.d.Config().DisableAPIFlowEnforcement(ctx), s.d.GenerateCSRFToken, p.CSRFToken); err != nil {
		return nil, s.handleLoginError(r, f, err)
	}

	i, c, err := s.d.PrivilegedIdentityPool().FindByCredentialsIdentifier(ctx, s.ID(), sess.IdentityID.String())
	if err != nil {
		return nil, s.handleLoginError(r, f, errors.WithStack(schema.NewNoTOTPDeviceRegistered()))
	}

	var o identity.CredentialsTOTPConfig
	if err := json.Unmarshal(c.Config, &o); err != nil {
		return nil, x.WrapWithIdentityIDError(errors.WithStack(herodot.ErrInternalServerError.WithReason("The TOTP credentials could not be decoded properly").WithDebug(err.Error()).WithWrap(err)), i.ID)
	}

	key, err := otp.NewKeyFromURL(o.TOTPURL)
	if err != nil {
		return nil, s.handleLoginError(r, f, x.WrapWithIdentityIDError(errors.WithStack(err), i.ID))
	}

	if !totp.Validate(p.TOTPCode, key.Secret()) {
		return nil, s.handleLoginError(r, f, x.WrapWithIdentityIDError(errors.WithStack(schema.NewTOTPVerifierWrongError("#/")), i.ID))
	}

	f.Active = s.ID()
	if err = s.d.LoginFlowPersister().UpdateLoginFlow(ctx, f); err != nil {
		return nil, s.handleLoginError(r, f, x.WrapWithIdentityIDError(errors.WithStack(herodot.ErrInternalServerError.WithReason("Could not update flow").WithDebug(err.Error())), i.ID))
	}

	return i, nil
}
```

- TOTP 登录只负责 AAL2：`login.CheckAAL(f, aal2)` 不匹配即返回不负责（L92-95）。流程需已通过第一因素并处于可升级状态（由登录流程与 `DoesSessionSatisfy` 控制）。
- 标识符使用 `sess.IdentityID.String()`（L113），即当前会话的身份 ID，而不是邮箱；这是 TOTP 作为第二因素的查找键。
- 调用 `otp.NewKeyFromURL` 解析凭证中的 `totp_url`，用 `totp.Validate(p.TOTPCode, key.Secret())` 校验（L120-138）；失败返回 `NewTOTPVerifierWrongError`。TOTP 校验通常容许相邻时间窗（由 `pquerna/otp` 实现，具体窗口未在本专题归档，列为依赖行为）。
- 成功后设置 `f.Active = s.ID()` 并更新 login flow（L139-143）。策略的 `CompletedAuthenticationMethod` 返回 `Method=totp, AAL=aal2`（`totp/strategy.go` L110-115，未归档，正文引用）。

原文件 `selfservice/strategy/totp/settings.go` L171-228：

```go
func (s *Strategy) continueSettingsFlowAddTOTP(ctx context.Context, ctxUpdate *settings.UpdateContext, p updateSettingsFlowWithTotpMethod) (*identity.Identity, error) {
	keyURL := gjson.GetBytes(ctxUpdate.Flow.InternalContext, flow.PrefixInternalContextKey(s.ID(), InternalContextKeyURL)).String()
	if len(keyURL) == 0 {
		return nil, errors.WithStack(herodot.ErrInternalServerError.WithReasonf("Could not find the TOTP key in the internal context. This is a code bug and should be reported to https://github.com/ory/kratos/."))
	}

	key, err := otp.NewKeyFromURL(keyURL)
	if err != nil {
		return nil, errors.WithStack(herodot.ErrInternalServerError.WithTrace(err).WithReasonf("Could not decode TOTP key from the internal context. This is a code bug and should be reported to https://github.com/ory/kratos/."))
	}

	if len(key.Secret()) == 0 {
		return nil, errors.WithStack(herodot.ErrInternalServerError.WithReasonf("TOTP secret is not set. This is a code bug and should be reported to https://github.com/ory/kratos/."))
	}

	if p.ValidationTOTP == "" {
		return nil, schema.NewRequiredError("#/totp_code", "totp_code")
	}

	if !totp.Validate(p.ValidationTOTP, key.Secret()) {
		return nil, schema.NewTOTPVerifierWrongError("#/totp_code")
	}

	co, err := json.Marshal(&identity.CredentialsTOTPConfig{TOTPURL: key.URL()})
	if err != nil {
		return nil, errors.WithStack(herodot.ErrInternalServerError.WithReasonf("Unable to encode totp options to JSON: %s", err))
	}

	i, err := s.d.PrivilegedIdentityPool().GetIdentityConfidential(ctx, ctxUpdate.Session.Identity.ID)
	if err != nil {
		return nil, err
	}

	// We do not really need the identifier, so we add the identity's ID
	c := &identity.Credentials{Type: s.ID(), Identifiers: []string{i.ID.String()}, Config: co}
	c.Config = co
	i.SetCredentials(s.ID(), *c)

	// Remove the TOTP URL from the internal context now that it is set!
	ctxUpdate.Flow.InternalContext, err = sjson.DeleteBytes(ctxUpdate.Flow.InternalContext, flow.PrefixInternalContextKey(s.ID(), InternalContextKeyURL))
	if err != nil {
		return nil, err
	}

	if err := s.d.SettingsFlowPersister().UpdateSettingsFlow(ctx, ctxUpdate.Flow); err != nil {
		return nil, err
	}

	// Since we added the method, it also means that we have authenticated it
	if err := s.d.SessionManager().SessionAddAuthenticationMethods(ctx, ctxUpdate.Session.ID, session.AuthenticationMethod{
		Method: s.ID(),
		AAL:    identity.AuthenticatorAssuranceLevel2,
	}); err != nil {
		return nil, err
	}

	return i, nil
}
```

- `continueSettingsFlowAddTOTP` 从 settings flow 的 `internal_context` 读取此前生成的 `totp_url`（键由 `flow.PrefixInternalContextKey(s.ID(), InternalContextKeyURL)` 组成），解析 `otp.Key` 并检查密钥非空（L171-184）。
- 用户提交的 `totp_code` 必填（L186-188），用 `totp.Validate(p.ValidationTOTP, key.Secret())` 校验，失败返回 `NewTOTPVerifierWrongError`（L190-192）；因此启用 TOTP 前必须先证明持有该密钥生成的当前验证码。
- 校验通过后构造 `CredentialsTOTPConfig{TOTPURL: key.URL()}`、以身份 ID 作为唯一标识符写入凭证（L194-207）。
- 写入后从 `internal_context` 删除该 URL（L209-213），并更新 settings flow（L215-217）；随后调用 `SessionAddAuthenticationMethods` 把当前会话追加 `Method=totp, AAL=aal2`（L219-225），并返回更新后的身份对象。也就是说“成功启用 TOTP”会立即把当前会话提升到 AAL2，同时清除内部上下文里的临时密钥 URL，防止后续重复展示。
- 文件前部 `Settings`/`continueSettingsFlow` 还会检查会话特权与设置流状态（L85-170，正文引用），并由 settings hook 统一执行只读/特权校验。

## 4. WebAuthn 与 Passkey 登录

原文件 `selfservice/strategy/webauthn/login.go` L251-306：

```go
func (s *Strategy) loginAuthenticate(ctx context.Context, r *http.Request, f *login.Flow, identityID uuid.UUID, p *updateLoginFlowWithWebAuthnMethod, aal identity.AuthenticatorAssuranceLevel) (_ *identity.Identity, err error) {
	ctx, span := s.d.Tracer(ctx).Tracer().Start(ctx, "selfservice.strategy.webauthn.Strategy.loginAuthenticate")
	defer otelx.End(span, &err)

	i, err := s.d.PrivilegedIdentityPool().GetIdentityConfidential(ctx, identityID)
	if err != nil {
		return nil, s.handleLoginError(r, f, errors.WithStack(schema.NewNoWebAuthnRegistered()))
	}

	c, ok := i.GetCredentials(s.ID())
	if !ok {
		return nil, s.handleLoginError(r, f, errors.WithStack(schema.NewNoWebAuthnRegistered()))
	}

	var o identity.CredentialsWebAuthnConfig
	if err := json.Unmarshal(c.Config, &o); err != nil {
		return nil, s.handleLoginError(r, f, errors.WithStack(herodot.ErrInternalServerError.WithReason("The WebAuthn credentials could not be decoded properly").WithDebug(err.Error()).WithWrap(err)))
	}

	web, err := webauthn.New(s.d.Config().WebAuthnConfig(ctx))
	if err != nil {
		return nil, s.handleLoginError(r, f, errors.WithStack(herodot.ErrInternalServerError.WithReasonf("Unable to get webAuthn config.").WithDebug(err.Error())))
	}

	webAuthnResponse, err := protocol.ParseCredentialRequestResponseBody(strings.NewReader(p.Login))
	if err != nil {
		return nil, s.handleLoginError(r, f, errors.WithStack(herodot.ErrBadRequest.WithReasonf("Unable to parse WebAuthn response.").WithDebug(err.Error())))
	}

	var webAuthnSess webauthn.SessionData
	if err := json.Unmarshal([]byte(gjson.GetBytes(f.InternalContext, flow.PrefixInternalContextKey(s.ID(), InternalContextKeySessionData)).Raw), &webAuthnSess); err != nil {
		return nil, s.handleLoginError(r, f, errors.WithStack(herodot.ErrInternalServerError.WithReasonf("Expected WebAuthN in internal context to be an object but got: %s", err)))
	}

	webAuthCreds := o.Credentials.ToWebAuthnFiltered(aal, &webAuthnResponse.Response.AuthenticatorData.Flags)
	if f.IsRefresh() {
		webAuthCreds = o.Credentials.ToWebAuthn()
	}

	if _, err := web.ValidateLogin(webauthnx.NewUser(o.UserHandle, webAuthCreds, web.Config), webAuthnSess, webAuthnResponse); err != nil {
		return nil, s.handleLoginError(r, f, errors.WithStack(schema.NewWebAuthnVerifierWrongError("#/")))
	}

	// Remove the WebAuthn URL from the internal context now that it is set!
	f.InternalContext, err = sjson.DeleteBytes(f.InternalContext, flow.PrefixInternalContextKey(s.ID(), InternalContextKeySessionData))
	if err != nil {
		return nil, s.handleLoginError(r, f, errors.WithStack(err))
	}

	f.Active = s.ID()
	if err = s.d.LoginFlowPersister().UpdateLoginFlow(ctx, f); err != nil {
		return nil, s.handleLoginError(r, f, errors.WithStack(herodot.ErrInternalServerError.WithReason("Could not update flow").WithDebug(err.Error())))
	}

	return i, nil
}
```

- `loginAuthenticate` 根据请求 AAL 用 `o.Credentials.ToWebAuthnFiltered(aal, ...)` 选择凭据：AAL1 只允许 `IsPasswordless` 凭据，AAL2 只允许非 passwordless 凭据；若为 refresh 流程则不过滤（L285-288）。这与身份模型中 `ToWebAuthnFiltered` 的过滤规则一致（见注释 01）。
- `web.ValidateLogin(...)` 的返回值被直接丢弃（L290：`if _, err := ...`），而该返回通常包含更新后的签名计数器与克隆警告；文件内未把新的 `SignCount`/`CloneWarning` 写回 `identity.CredentialsWebAuthn`（凭证结构中这两个字段存在，见注释 01）。这是静态可见的检测盲区：签名计数器不随登录更新，后续无法依靠该字段发现克隆认证器。
- 校验失败返回 `NewWebAuthnVerifierWrongError`（L291）；成功后从 `internal_context` 删除 WebAuthn session data（L294-298），设置 `f.Active = webauthn` 并更新 login flow（L300-305）。
- AAL1/AAL2 的分流入口在 `login.go` L194-248 与 L308-314（正文引用，未单独节选）；`strategy.CompletedAuthenticationMethod` 根据配置 `WebAuthnForPasswordless` 决定密码less用法是否登记为 AAL1，否则登记为 AAL2（`webauthn/strategy.go` 正文引用）。

原文件 `selfservice/strategy/passkey/passkey_login.go` L221-291：

```go
func (s *Strategy) loginAuthenticate(ctx context.Context, r *http.Request, f *login.Flow, p *updateLoginFlowWithPasskeyMethod, _ identity.AuthenticatorAssuranceLevel) (*identity.Identity, error) {
	web, err := webauthn.New(s.d.Config().PasskeyConfig(ctx))
	if err != nil {
		return nil, s.handleLoginError(r, f, errors.WithStack(herodot.ErrInternalServerError.WithReasonf("Unable to get webAuthn config.").WithDebug(err.Error())))
	}

	webAuthnResponse, err := protocol.ParseCredentialRequestResponseBody(strings.NewReader(p.Login))
	if err != nil {
		return nil, s.handleLoginError(r, f, errors.WithStack(herodot.ErrBadRequest.WithReasonf("Unable to parse WebAuthn response.").WithDebug(err.Error())))
	}

	var webAuthnSess webauthn.SessionData
	if err := json.Unmarshal([]byte(gjson.GetBytes(f.InternalContext, flow.PrefixInternalContextKey(s.ID(), InternalContextKeySessionData)).Raw), &webAuthnSess); err != nil {
		return nil, s.handleLoginError(r, f, errors.WithStack(herodot.ErrInternalServerError.
			WithReasonf("Expected WebAuthN in internal context to be an object but got: %s", err)))
	}
	webAuthnSess.UserID = nil

	userHandle := webAuthnResponse.Response.UserHandle
	credentialType := identity.CredentialsTypePasskey
	i, _, err := s.d.PrivilegedIdentityPool().FindByCredentialsIdentifier(ctx, identity.CredentialsTypePasskey, string(userHandle))
	if err != nil {
		// Migration strategy: Don't give up yet! If we don't find a "passkey" credential
		// here, look for a "webauthn" credential next
		if i, err = s.d.PrivilegedIdentityPool().FindIdentityByWebauthnUserHandle(ctx, userHandle); err != nil {
			return nil, s.handleLoginError(r, f, errors.WithStack(schema.NewNoWebAuthnCredentials()))
		}
		credentialType = identity.CredentialsTypeWebAuthn
	}
	err = s.d.PrivilegedIdentityPool().HydrateIdentityAssociations(ctx, i, identity.ExpandCredentials)
	if err != nil {
		return nil, s.handleLoginError(r, f, x.WrapWithIdentityIDError(errors.WithStack(herodot.ErrInternalServerError.
			WithReason("Could not load identity credentials").
			WithWrap(err)), i.ID))
	}

	c, ok := i.GetCredentials(credentialType)
	if !ok {
		return nil, s.handleLoginError(r, f, errors.WithStack(schema.NewNoWebAuthnRegistered()))
	}

	var o identity.CredentialsWebAuthnConfig
	if err := json.Unmarshal(c.Config, &o); err != nil {
		return nil, s.handleLoginError(r, f, x.WrapWithIdentityIDError(errors.WithStack(herodot.ErrInternalServerError.
			WithReason("The WebAuthn credentials could not be decoded properly").
			WithDebug(err.Error()).
			WithWrap(err)), i.ID))
	}

	webAuthCreds := o.Credentials.PasswordlessOnly(&webAuthnResponse.Response.AuthenticatorData.Flags)
	_, err = web.ValidateDiscoverableLogin(
		func(rawID, userHandle []byte) (user webauthn.User, err error) {
			return webauthnx.NewUser(userHandle, webAuthCreds, web.Config), nil
		}, webAuthnSess, webAuthnResponse)
	if err != nil {
		return nil, s.handleLoginError(r, f, x.WrapWithIdentityIDError(errors.WithStack(schema.NewWebAuthnVerifierWrongError("#/")), i.ID))
	}

	// Remove the WebAuthn URL from the internal context now that it is set!
	f.InternalContext, err = sjson.DeleteBytes(f.InternalContext, flow.PrefixInternalContextKey(s.ID(), InternalContextKeySessionData))
	if err != nil {
		return nil, s.handleLoginError(r, f, x.WrapWithIdentityIDError(errors.WithStack(err), i.ID))
	}

	f.Active = s.ID()
	if err = s.d.LoginFlowPersister().UpdateLoginFlow(ctx, f); err != nil {
		return nil, s.handleLoginError(r, f, x.WrapWithIdentityIDError(errors.WithStack(herodot.ErrInternalServerError.WithReason("Could not update flow").WithDebug(err.Error())), i.ID))
	}

	return i, nil
}
```

- Passkey 使用可发现登录（discoverable login）：解析认证器响应后清空 session 的 `UserID`（L227-237），由认证器返回的 `userHandle` 定位身份。
- 定位顺序（L239-249）：先按 `CredentialsTypePasskey` 与 `userHandle` 查 `FindByCredentialsIdentifier`；若失败则回退按 `FindIdentityByWebauthnUserHandle` 查 `CredentialsTypeWebAuthn`，作为从旧 webauthn 迁移到 passkey 的兼容路径。若两条都失败返回“无 WebAuthn 凭证”错误。
- 取出对应凭证并仅使用 `PasswordlessOnly` 过滤后的凭据调用 `ValidateDiscoverableLogin`（L257-277）；失败同样包装为 `NewWebAuthnVerifierWrongError`。与 webauthn 登录一样，这里只检查错误、没有把签名计数器写回。
- 成功后删除 flow `internal_context` 中的 passkey session data、设置 `f.Active = passkey` 并更新 flow（L279-290）。`passkey_strategy.go` 的 `CompletedAuthenticationMethod` 固定返回 AAL1（正文引用），且 `CheckAAL` 要求流程为 AAL1。

## 5. 查找恢复码（lookup secret）

原文件 `selfservice/strategy/lookup/login.go` L88-169：

```go
func (s *Strategy) Login(_ http.ResponseWriter, r *http.Request, f *login.Flow, sess *session.Session) (i *identity.Identity, err error) {
	ctx, span := s.d.Tracer(r.Context()).Tracer().Start(r.Context(), "selfservice.strategy.lookup.Strategy.Login")
	defer otelx.End(span, &err)

	if err := login.CheckAAL(f, identity.AuthenticatorAssuranceLevel2); err != nil {
		span.SetAttributes(attribute.String("not_responsible_reason", "requested AAL is not AAL2"))
		return nil, err
	}

	if err := flow.MethodEnabledAndAllowedFromRequest(r, f.GetFlowName(), s.ID().String(), s.d); err != nil {
		return nil, err
	}

	var p updateLoginFlowWithLookupSecretMethod
	if err := decoderx.Decode(r, &p,
		decoderx.HTTPDecoderSetValidatePayloads(true),
		decoderx.MustHTTPRawJSONSchemaCompiler(loginSchema),
		decoderx.HTTPDecoderJSONFollowsFormFormat()); err != nil {
		return nil, s.handleLoginError(r, f, err)
	}

	if err := flow.EnsureCSRF(s.d, r, f.Type, s.d.Config().DisableAPIFlowEnforcement(ctx), s.d.GenerateCSRFToken, p.CSRFToken); err != nil {
		return nil, s.handleLoginError(r, f, err)
	}

	i, c, err := s.d.PrivilegedIdentityPool().FindByCredentialsIdentifier(ctx, s.ID(), sess.IdentityID.String())
	if errors.Is(err, sqlcon.ErrNoRows) {
		return nil, s.handleLoginError(r, f, errors.WithStack(schema.NewNoLookupDefined()))
	} else if err != nil {
		return nil, s.handleLoginError(r, f, err)
	}

	var o identity.CredentialsLookupConfig
	if err := json.Unmarshal(c.Config, &o); err != nil {
		return nil, x.WrapWithIdentityIDError(errors.WithStack(herodot.ErrInternalServerError.WithReason("The lookup secrets could not be decoded properly").WithDebug(err.Error()).WithWrap(err)), i.ID)
	}

	var found bool
	for k, rc := range o.RecoveryCodes {
		if rc.Code == p.Code {
			if time.Time(rc.UsedAt).IsZero() {
				o.RecoveryCodes[k].UsedAt = sqlxx.NullTime(time.Now().UTC().Round(time.Second))
				found = true
			} else {
				return nil, s.handleLoginError(r, f, x.WrapWithIdentityIDError(errors.WithStack(schema.NewLookupAlreadyUsed()), i.ID))
			}
		}
	}

	if !found {
		return nil, s.handleLoginError(r, f, x.WrapWithIdentityIDError(errors.WithStack(schema.NewErrorValidationLookupInvalid()), i.ID))
	}

	// We can't use a transaction here because HydrateIdentityAssociations (used by update) does not support transactions.
	toUpdate, err := s.d.PrivilegedIdentityPool().GetIdentityConfidential(ctx, sess.IdentityID)
	if err != nil {
		return nil, s.handleLoginError(r, f, x.WrapWithIdentityIDError(err, i.ID))
	}

	encoded, err := json.Marshal(&o)
	if err != nil {
		return nil, s.handleLoginError(r, f, x.WrapWithIdentityIDError(errors.WithStack(herodot.ErrInternalServerError.WithReason("Unable to encode updated lookup secrets.").WithDebug(err.Error())), i.ID))
	}

	c.Config = encoded
	toUpdate.SetCredentials(s.ID(), *c)

	// We can't use a transaction here because HydrateIdentityAssociations (used by update) does not support transactions.
	if err := s.d.IdentityManager().Update(ctx, toUpdate,
		// We need to allow write protected traits because we are updating the lookup secrets.
		identity.ManagerAllowWriteProtectedTraits,
	); err != nil {
		return nil, s.handleLoginError(r, f, x.WrapWithIdentityIDError(errors.WithStack(herodot.ErrInternalServerError.WithReason("Unable to update identity.").WithDebug(err.Error())), i.ID))
	}

	f.Active = s.ID()
	if err = s.d.LoginFlowPersister().UpdateLoginFlow(ctx, f); err != nil {
		return nil, s.handleLoginError(r, f, x.WrapWithIdentityIDError(errors.WithStack(herodot.ErrInternalServerError.WithReason("Could not update flow.").WithDebug(err.Error())), i.ID))
	}

	return i, nil
}
```

- lookup secret 只用于 AAL2（L92-95），需通过方法启用检查、请求体解码与 CSRF 校验（L97-111）。
- 查找键是 `sess.IdentityID.String()`（L113），即当前会话身份 ID；凭证配置反序列化为 `identity.CredentialsLookupConfig`，其中 `RecoveryCodes` 是明文代码数组（L120-123）。
- 匹配使用直接字符串相等 `rc.Code == p.Code`（L126-127），没有任何哈希或恒定时间比较；命中后若 `UsedAt` 为空则把当前时间（截断到秒）写入 `UsedAt` 并标记 `found`（L128-130）；若命中但已使用，返回 `LookupAlreadyUsed`（L131-133）；未命中返回无效错误（L137-139）。
- 更新采用“重新读取保密身份 → 写回凭证 → `IdentityManager().Update(..., ManagerAllowWriteProtectedTraits)`”（L141-161）。注释明确说明这里无法使用事务，因为 `HydrateIdentityAssociations`（更新内部使用）不支持事务；因此在并发提交同一恢复码时，存在两个请求都读到未使用状态并同时通过的竞态窗口（静态风险）。
- 成功后设置 `f.Active = lookup_secret` 并更新 flow（L163-166）。`lookup/strategy.go` 的 `CompletedAuthenticationMethod` 返回 `Method=lookup_secret, AAL=aal2`（正文引用）。

原文件 `selfservice/strategy/lookup/settings.go` L40-54：

```go
const (
	internalContextKeyRevealed    = "revealed"
	InternalContextKeyRegenerated = "regenerated"
)

const numCodes = 12

var allSettingsNodes = []string{
	node.LookupRegenerate,
	node.LookupReveal,
	node.LookupRegenerate,
	node.LookupDisable,
	node.LookupCodes,
	node.LookupConfirm,
}
```

- `numCodes = 12`（L45）：每次生成 12 个恢复码。内部上下文的键为 `revealed` 与 `regenerated`（L40-43），用于暂存已生成或待展示的代码集合。
- `allSettingsNodes` 列出与 lookup 设置相关的 UI 节点（含 regenerate、reveal、disable、codes、confirm 等，其中 `LookupRegenerate` 在数组中重复出现两次，是静态可见的小瑕疵，不影响功能）。

原文件 `selfservice/strategy/lookup/settings.go` L282-328：

```go
func (s *Strategy) continueSettingsFlowConfirm(ctx context.Context, ctxUpdate *settings.UpdateContext) error {
	codes := gjson.GetBytes(ctxUpdate.Flow.InternalContext, flow.PrefixInternalContextKey(s.ID(), InternalContextKeyRegenerated)).Array()
	if len(codes) != numCodes {
		return errors.WithStack(herodot.ErrBadRequest.WithReasonf("You must (re-)generate recovery backup codes before you can save them."))
	}

	rc := make([]identity.RecoveryCode, len(codes))
	for k := range rc {
		rc[k] = identity.RecoveryCode{Code: codes[k].Get("code").String()}
	}

	co, err := json.Marshal(&identity.CredentialsLookupConfig{RecoveryCodes: rc})
	if err != nil {
		return errors.WithStack(herodot.ErrInternalServerError.WithReasonf("Unable to encode totp options to JSON: %s", err))
	}

	i, err := s.d.PrivilegedIdentityPool().GetIdentityConfidential(ctx, ctxUpdate.Session.Identity.ID)
	if err != nil {
		return err
	}

	// We do not really need the identifier, so we add the identity's ID
	c := &identity.Credentials{Type: s.ID(), Identifiers: []string{i.ID.String()}, Config: co}
	c.Config = co
	i.SetCredentials(s.ID(), *c)

	// Remove the TOTP URL from the internal context now that it is set!
	ctxUpdate.Flow.InternalContext, err = sjson.DeleteBytes(ctxUpdate.Flow.InternalContext, flow.PrefixInternalContextKey(s.ID(), InternalContextKeyRegenerated))
	if err != nil {
		return err
	}

	if err := s.d.SettingsFlowPersister().UpdateSettingsFlow(ctx, ctxUpdate.Flow); err != nil {
		return err
	}

	// Since we added the method, it also means that we have authenticated it
	if err := s.d.SessionManager().SessionAddAuthenticationMethods(ctx, ctxUpdate.Session.ID, session.AuthenticationMethod{
		Method: s.ID(),
		AAL:    identity.AuthenticatorAssuranceLevel2,
	}); err != nil {
		return err
	}

	ctxUpdate.UpdateIdentity(i)
	return nil
}
```

- `continueSettingsFlowConfirm` 从 `internal_context` 的 `regenerated` 键读取待确认代码数组，数量必须等于 `numCodes`，否则返回 400 要求先生成恢复码（L283-286）。
- 取出每项 `code` 字符串后序列化为 `CredentialsLookupConfig{RecoveryCodes: rc}`（L288-296），写入当前身份凭证，标识符同样使用身份 ID（L298-306）。
- 写入后清除 `internal_context` 中该键，更新 settings flow（L308-316），并把当前会话追加 `Method=lookup_secret, AAL=aal2`（L318-324）；最后 `ctxUpdate.UpdateIdentity(i)` 返回新身份对象（L326-327）。
- 生成逻辑在 `continueSettingsFlowRegenerate`（L256-280，紧邻上文）：用 `randx.MustString(8, randx.AlphaLowerNum)` 生成 8 位小写字母数字代码，明文暂存 `internal_context` 并展示节点。最终落库同样是明文 JSON，而非哈希；这与 TOTP 密钥一样属于可被数据库读权直接复用的认证因素。

## 6. 一次性代码、恢复与验证链接

原文件 `selfservice/strategy/code/strategy.go` L482-497：

```go
func SetDefaultFlowState(f flow.Flow, resend string) {
	// By Default the flow should be in the 'choose method' state.
	if f.GetState() == "" {
		f.SetState(flow.StateChooseMethod)
	}

	if strings.EqualFold(resend, "code") {
		f.SetState(flow.StateChooseMethod)
	}
}

const CodeLength = 6

func GenerateCode() string {
	return randx.MustString(CodeLength, randx.Numeric)
}
```

- `CodeLength = 6`，`GenerateCode()` 使用 `randx.MustString(CodeLength, randx.Numeric)` 生成 6 位数字验证码（L493-497）。6 位数字意味着单码空间仅 100 万，防暴力尝试依赖流程有效期、尝试次数限制与发送冷却；这些阈值由配置与持久层控制，未全部归档。
- `SetDefaultFlowState` 在 flow 状态为空或 `resend=code` 时把状态重置为 `choose_method`（L482-491），供重发验证码时重新开始状态机。

原文件 `selfservice/strategy/code/strategy_recovery.go` L260-341：

```go
func (s *Strategy) recoveryIssueSession(w http.ResponseWriter, r *http.Request, f *recovery.Flow, id *identity.Identity) error {
	ctx := r.Context()

	f.UI.Messages.Clear()
	f.State = flow.StatePassedChallenge
	f.RecoveredIdentityID = uuid.NullUUID{
		UUID:  id.ID,
		Valid: true,
	}

	if f.Type == flow.TypeBrowser {
		f.SetCSRFToken(s.deps.CSRFHandler().RegenerateToken(w, r))
	}

	if err := s.deps.RecoveryFlowPersister().UpdateRecoveryFlow(ctx, f); err != nil {
		return s.retryRecoveryFlow(w, r, f.Type, RetryWithError(err))
	}

	sess := session.NewInactiveSession()
	sess.CompletedLoginFor(identity.CredentialsTypeRecoveryCode, identity.AuthenticatorAssuranceLevel1)
	if err := s.deps.SessionManager().ActivateSession(r, sess, id, time.Now().UTC()); err != nil {
		return s.retryRecoveryFlow(w, r, f.Type, RetryWithError(err))
	}

	if err := s.deps.RecoveryExecutor().PostRecoveryHook(w, r, f, sess); err != nil {
		return s.retryRecoveryFlow(w, r, f.Type, RetryWithError(err))
	}

	switch f.Type {
	case flow.TypeBrowser:
		if err := s.deps.SessionManager().UpsertAndIssueCookie(ctx, w, r, sess); err != nil {
			return s.retryRecoveryFlow(w, r, f.Type, RetryWithError(err))
		}
	case flow.TypeAPI:
		if err := s.deps.SessionPersister().UpsertSession(r.Context(), sess); err != nil {
			return s.retryRecoveryFlow(w, r, f.Type, RetryWithError(err))
		}
		f.ContinueWith = append(f.ContinueWith, flow.NewContinueWithSetToken(sess.Token))
	}

	sf, err := s.deps.SettingsHandler().NewFlow(ctx, w, r, sess.Identity, sess, f.Type)
	if err != nil {
		return s.retryRecoveryFlow(w, r, f.Type, RetryWithError(err))
	}

	returnToURL := s.deps.Config().SelfServiceFlowRecoveryReturnTo(r.Context(), nil)
	returnTo := ""
	if returnToURL != nil {
		returnTo = returnToURL.String()
	}
	sf.RequestURL, err = redir.TakeOverReturnToParameter(f.RequestURL, sf.RequestURL, returnTo)
	if err != nil {
		return s.retryRecoveryFlow(w, r, f.Type, RetryWithError(err))
	}

	config := s.deps.Config()

	sf.UI.Messages.Set(text.NewRecoverySuccessful(time.Now().Add(config.SelfServiceFlowSettingsPrivilegedSessionMaxAge(ctx))))
	if err := s.deps.SettingsFlowPersister().UpdateSettingsFlow(r.Context(), sf); err != nil {
		return s.retryRecoveryFlow(w, r, f.Type, RetryWithError(err))
	}

	if s.deps.Config().UseContinueWithTransitions(ctx) {
		redirectTo := sf.AppendTo(s.deps.Config().SelfServiceFlowSettingsUI(r.Context())).String()
		switch {
		case f.Type.IsAPI(), x.IsJSONRequest(r):
			f.ContinueWith = append(f.ContinueWith, flow.NewContinueWithSettingsUI(sf, redirectTo))
			s.deps.Writer().Write(w, r, f)
		default:
			http.Redirect(w, r, redirectTo, http.StatusSeeOther)
		}
	} else {
		trace.SpanFromContext(r.Context()).AddEvent(semconv.NewDeprecatedFeatureUsedEvent(r.Context(), "no_continue_with_transition_recovery_issue_session"))
		if x.IsJSONRequest(r) {
			s.deps.Writer().WriteError(w, r, flow.NewBrowserLocationChangeRequiredError(sf.AppendTo(s.deps.Config().SelfServiceFlowSettingsUI(r.Context())).String()))
		} else {
			http.Redirect(w, r, sf.AppendTo(s.deps.Config().SelfServiceFlowSettingsUI(r.Context())).String(), http.StatusSeeOther)
		}
	}

	return errors.WithStack(flow.ErrCompletedByStrategy)
}
```

- `recoveryIssueSession` 在恢复码/恢复流程验证成功后调用：将 flow 状态设为 `passed_challenge`、写入 `RecoveredIdentityID`（L263-268），浏览器流程重新生成 CSRF token 并更新 recovery flow（L270-276）。
- 会话签发路径：`session.NewInactiveSession()` → `CompletedLoginFor(CredentialsTypeRecoveryCode, aal1)` → `ActivateSession`（L278-282）；随后执行 `PostRecoveryHook`（L284-286）。对于浏览器流程发放 cookie（`UpsertAndIssueCookie`），API 流程则 `UpsertSession` 并追加 `NewContinueWithSetToken(sess.Token)`（L288-298）。
- 恢复成功后会新建一个 settings flow（L300-303），把 recovery 的 `return_to` 接管到 settings flow 的请求 URL（L305-313），并在 UI 消息中提示恢复后可在 `SelfServiceFlowSettingsPrivilegedSessionMaxAge` 窗口内修改设置（L315-320）。
- 根据 `UseContinueWithTransitions` 配置决定返回 continue_with（API/JSON）或 303 重定向到 settings UI（L322-337）。恢复会话的 AAL 为 `aal1`，且事件 `NewRecoverySuccessful` 携带特权窗口截止时间；该窗口是恢复后立即改密/重绑 MFA 的敏感期。

原文件 `selfservice/strategy/code/strategy_recovery.go` L343-381：

```go
// NOTE: This function handles two cases:
//   - A code was submitted: try to use it
//   - No code was submitted: delete all existing codes, re-generate a new one, send it.
//     This corresponds to the user clicking on the 're-send code' button.
func (s *Strategy) recoveryUseCode(w http.ResponseWriter, r *http.Request, body *recoverySubmitPayload, f *recovery.Flow) error {
	ctx := r.Context()
	code, err := s.deps.RecoveryCodePersister().UseRecoveryCode(ctx, f.ID, body.Code)
	if errors.Is(err, ErrCodeNotFound) {
		f.UI.Messages.Clear()
		f.UI.Messages.Add(text.NewErrorValidationRecoveryCodeInvalidOrAlreadyUsed())
		if err := s.deps.RecoveryFlowPersister().UpdateRecoveryFlow(ctx, f); err != nil {
			return s.retryRecoveryFlow(w, r, f.Type, RetryWithError(err))
		}

		if f.Type == flow.TypeBrowser && !x.IsJSONRequest(r) {
			http.Redirect(w, r, f.AppendTo(s.deps.Config().SelfServiceFlowRecoveryUI(r.Context())).String(), http.StatusSeeOther)
		} else {
			s.deps.Writer().Write(w, r, f)
		}
		return errors.WithStack(flow.ErrCompletedByStrategy)
	} else if err != nil {
		return s.retryRecoveryFlow(w, r, f.Type, RetryWithError(err))
	}

	// Important to expand everything here, as we need the data for recovery.
	recovered, err := s.deps.IdentityPool().GetIdentity(ctx, code.IdentityID, identity.ExpandEverything)
	if err != nil {
		return s.HandleRecoveryError(w, r, f, nil, err)
	}

	// mark address as verified only for a self-service flow
	if code.CodeType == RecoveryCodeTypeSelfService {
		if err := s.markRecoveryAddressVerified(w, r, f, recovered, code.RecoveryAddress); err != nil {
			return s.HandleRecoveryError(w, r, f, body, err)
		}
	}

	return s.recoveryIssueSession(w, r, f, recovered)
}
```

- `recoveryUseCode` 调用 `RecoveryCodePersister().UseRecoveryCode(ctx, f.ID, body.Code)` 消费恢复码（L347-349）；若代码不存在/已用，返回“恢复码无效或已使用”的通用消息并重定向或写回 flow（L350-362），其它错误走重试流程。
- 消费成功后以 `identity.ExpandEverything` 重新加载身份（L367-371），因为后续需要地址与凭证数据；仅当 `code.CodeType == RecoveryCodeTypeSelfService` 时把对应恢复地址标记为已验证（L373-378），最后调用 `recoveryIssueSession`（L380）。
- “一次性消费 + 先把地址标验证 + 再发会话”是恢复码路径的顺序；实际消费在数据库事务内以 `used` 条件更新，但最终会话创建与其它 side effect 不在同一事务里（参见第 6 节恢复签发逻辑），失败时可能需要重试且代码已消耗（`UseRecoveryCode` 是否随后回滚取决于持久层实现，本专题未归档该文件，列为缺口）。

原文件 `selfservice/strategy/link/strategy_recovery.go` L151-221：

```go
func (s *Strategy) createRecoveryLinkForIdentity(w http.ResponseWriter, r *http.Request) {
	ctx := r.Context()

	var p createRecoveryLinkForIdentityBody
	if err := decoderx.Decode(r, &p, decoderx.HTTPJSONDecoder()); err != nil {
		s.d.Writer().WriteError(w, r, err)
		return
	}

	expiresIn := s.d.Config().SelfServiceLinkMethodLifespan(ctx)
	if len(p.ExpiresIn) > 0 {
		var err error
		expiresIn, err = time.ParseDuration(p.ExpiresIn)
		if err != nil {
			s.d.Writer().WriteError(w, r, errors.WithStack(herodot.ErrBadRequest.WithReasonf(`Unable to parse "expires_in" whose format should match "[0-9]+(ns|us|ms|s|m|h)" but did not: %s`, p.ExpiresIn)))
			return
		}
	}

	if expiresIn <= 0 {
		s.d.Writer().WriteError(w, r, errors.WithStack(herodot.ErrBadRequest.WithReasonf(`Value from "expires_in" must be result to a future time: %s`, p.ExpiresIn)))
		return
	}

	req, err := recovery.NewFlow(s.d.Config(), expiresIn, s.d.GenerateCSRFToken(r), r, recovery.Strategies{s}, flow.TypeBrowser)
	if err != nil {
		s.d.Writer().WriteError(w, r, err)
		return
	}

	id, err := s.d.IdentityPool().GetIdentity(ctx, p.IdentityID, identity.ExpandDefault)
	if errors.Is(err, sqlcon.ErrNoRows) {
		s.d.Writer().WriteError(w, r, errors.WithStack(herodot.ErrBadRequest.WithReasonf("The requested identity id does not exist.").WithWrap(err)))
		return
	} else if err != nil {
		s.d.Writer().WriteError(w, r, err)
		return
	}

	token := NewAdminRecoveryToken(id.ID, req.ID, expiresIn)
	if err := s.d.TransactionalPersisterProvider().Transaction(ctx, func(ctx context.Context, c *pop.Connection) error {
		if err := s.d.RecoveryFlowPersister().CreateRecoveryFlow(ctx, req); err != nil {
			return err
		}

		return s.d.RecoveryTokenPersister().CreateRecoveryToken(ctx, token)
	}); err != nil {
		s.d.Writer().WriteError(w, r, err)
		return
	}

	trace.SpanFromContext(ctx).AddEvent(
		events.NewRecoveryInitiatedByAdmin(ctx, req.ID, id.ID, req.Type.String(), "link"),
	)

	s.d.Logger().
		WithField("identity_id", id.ID).
		WithSensitiveField("recovery_link_token", token).
		Info("A recovery link has been created.")

	s.d.Writer().Write(w, r, &recoveryLinkForIdentity{
		ExpiresAt: req.ExpiresAt.UTC(),
		RecoveryLink: urlx.CopyWithQuery(
			urlx.AppendPaths(s.d.Config().SelfPublicURL(ctx), recovery.RouteSubmitFlow),
			url.Values{
				"token": {token.Token},
				"flow":  {req.ID.String()},
			}).String(),
	},
		herodot.UnescapedHTML)
}
```

- 管理端创建恢复链接的入口 `createRecoveryLinkForIdentity`（路由常量 `RouteAdminCreateRecoveryLink` 为 `/recovery/link`，L39）：解析请求体，`expires_in` 未提供时使用 `SelfServiceLinkMethodLifespan`（默认 1 小时，见 `driver/config/config.go` L1316-1318），并强制必须为正时长（L160-173）。
- 创建 browser 类型的 recovery flow（L175-179），按 `IdentityID` 获取身份，不存在时返回 400（L181-188）；构造 `NewAdminRecoveryToken(id.ID, req.ID, expiresIn)`（L190），并在一个数据库事务里同时创建 recovery flow 与恢复令牌（L191-200）。这种事务组合避免“令牌存在但 flow 不存在”的悬挂状态。
- 记录 `NewRecoveryInitiatedByAdmin` 事件（L202-204），日志用敏感字段记录令牌（L206-209），响应返回过期时间与带 `token`、`flow` 查询参数的恢复链接（L211-220）。管理端生成链接的权限与返回体是检测“管理员帮助恢复”行为的关键观测点。

原文件 `selfservice/strategy/link/strategy_recovery.go` L363-408：

```go
func (s *Strategy) recoveryUseToken(ctx context.Context, w http.ResponseWriter, r *http.Request, fID uuid.UUID, body *recoverySubmitPayload) error {
	token, err := s.d.RecoveryTokenPersister().UseRecoveryToken(r.Context(), fID, body.Token)
	if err != nil {
		if errors.Is(err, sqlcon.ErrNoRows) {
			return s.retryRecoveryFlowWithMessage(w, r, flow.TypeBrowser, text.NewErrorValidationRecoveryTokenInvalidOrAlreadyUsed())
		}

		return s.retryRecoveryFlowWithError(w, r, flow.TypeBrowser, err)
	}

	var f *recovery.Flow
	if !token.FlowID.Valid {
		f, err = recovery.NewFlow(s.d.Config(), time.Until(token.ExpiresAt), s.d.GenerateCSRFToken(r), r, recovery.Strategies{s}, flow.TypeBrowser)
		if err != nil {
			return s.retryRecoveryFlowWithError(w, r, flow.TypeBrowser, err)
		}

		if err := s.d.RecoveryFlowPersister().CreateRecoveryFlow(r.Context(), f); err != nil {
			return s.retryRecoveryFlowWithError(w, r, flow.TypeBrowser, err)
		}
	} else {
		f, err = s.d.RecoveryFlowPersister().GetRecoveryFlow(r.Context(), token.FlowID.UUID)
		if err != nil {
			return s.retryRecoveryFlowWithError(w, r, flow.TypeBrowser, err)
		}
	}

	if err := token.Valid(); err != nil {
		return s.retryRecoveryFlowWithError(w, r, flow.TypeBrowser, err)
	}

	// Important to expand everything here, as we need the data for recovery.
	recovered, err := s.d.IdentityPool().GetIdentity(r.Context(), token.IdentityID, identity.ExpandEverything)
	if err != nil {
		return s.HandleRecoveryError(r, f, nil, err)
	}

	// mark address as verified only for a self-service flow
	if token.TokenType == RecoveryTokenTypeSelfService {
		if err := s.markRecoveryAddressVerified(r, f, recovered, token.RecoveryAddress); err != nil {
			return s.HandleRecoveryError(r, f, body, err)
		}
	}

	return s.recoveryIssueSession(ctx, w, r, f, recovered)
}
```

- `recoveryUseToken` 调用 `UseRecoveryToken(fID, body.Token)` 一次性消费令牌（L364-371）；令牌无效/已用返回通用错误消息，其它错误重试。
- 若令牌未绑定 flow（`FlowID` 无效），则以剩余有效期新建 recovery flow 并持久化；否则加载既有 flow（L373-388）。随后再次调用 `token.Valid()` 检查过期、已用等约束（L390-392）。
- 以 `ExpandEverything` 加载身份（L394-398）；仅当 `TokenType == RecoveryTokenTypeSelfService` 时把恢复地址标记为已验证（L400-405），最后调用 `recoveryIssueSession`（L407）。管理端令牌（`NewAdminRecoveryToken`）不会自动把地址标为已验证，自服务令牌会。

原文件 `selfservice/strategy/link/strategy_verification.go` L124-159：

```go
func (s *Strategy) Verify(w http.ResponseWriter, r *http.Request, f *verification.Flow) (err error) {
	ctx, span := s.d.Tracer(r.Context()).Tracer().Start(r.Context(), "selfservice.strategy.link.Strategy.Verify")
	span.SetAttributes(attribute.String("selfservice_flows_verification_use", s.d.Config().SelfServiceFlowVerificationUse(ctx)))
	defer otelx.End(span, &err)

	body, err := s.decodeVerification(r)
	if err != nil {
		return s.handleVerificationError(r, nil, body, err)
	}
	f.TransientPayload = body.TransientPayload

	if len(body.Token) > 0 {
		if err := flow.MethodEnabledAndAllowed(ctx, f.GetFlowName(), s.VerificationStrategyID(), s.VerificationStrategyID(), s.d); err != nil {
			return s.handleVerificationError(r, nil, body, err)
		}

		return s.verificationUseToken(ctx, w, r, body, f)
	}

	if err := flow.MethodEnabledAndAllowed(ctx, f.GetFlowName(), s.VerificationStrategyID(), body.Method, s.d); err != nil {
		return s.handleVerificationError(r, f, body, err)
	}

	if err := f.Valid(); err != nil {
		return s.handleVerificationError(r, f, body, err)
	}

	switch f.State {
	case flow.StateChooseMethod, flow.StateEmailSent:
		return s.verificationHandleFormSubmission(ctx, r, f)
	case flow.StatePassedChallenge:
		return s.retryVerificationFlowWithMessage(ctx, w, r, f.Type, text.NewErrorValidationVerificationRetrySuccess())
	default:
		return s.retryVerificationFlowWithMessage(ctx, w, r, f.Type, text.NewErrorValidationVerificationStateFailure())
	}
}
```

- 验证链接策略的 `Verify` 先解码提交内容（含 `token`、`email`、`method`、`transient_payload`），若带 `token` 则检查方法启用并进入 `verificationUseToken`（L129-141）；否则检查方法启用与 flow 有效期，再按状态 `choose_method`/`sent_email` 走发送链接，`passed_challenge` 重试成功提示，其它状态返回失败提示（L143-158）。
- `verificationHandleFormSubmission`（L161-196，正文引用）要求 email、校验 CSRF，然后调用 `LinkSender().SendVerificationLink`；未知地址被吞掉并继续（不向调用方泄露地址是否存在），随后把 flow 状态置为 `sent_email` 并更新。
- `verificationUseToken`（L198-256，正文引用）消费验证令牌、检查 `token.Valid()`，把 `VerifiableAddress` 的 `Verified=true`、`VerifiedAt`、`Status=completed` 更新到数据库（仅更新指定的三个列），把 flow 状态置为 `passed_challenge`，再执行 post verification hook。验证链接与恢复链接共用“令牌一次性消费”的持久化模式。

## 7. 未覆盖范围与复验方法

- 未逐段节选但已归档的相关文件：`selfservice/strategy/webauthn/strategy.go`、`selfservice/strategy/passkey/passkey_strategy.go`、`selfservice/strategy/code/strategy_login.go` 与 `selfservice/strategy/link/strategy_verification.go` 的发送部分（L313 起）。它们分别定义 AAL 归属、AMR 方法名与 OTP/链接发送参数；主文第 5、6 章作概括说明。
- 未归档的相关实现：`selfservice/strategy/password/strategy.go`、`totp/strategy.go`、`lookup/strategy.go`、`code/strategy_verification.go`、`code/code_sender.go`、`link/sender.go`、`link/token_recovery.go`、`persistence/sql/persister_recovery_code.go`、`persistence/sql/persister_verification.go` 与 `persistence/sql/persister_code.go`。因此恢复码/验证码的 TTL、尝试次数、令牌 HMAC 存储细节与发送冷却未逐行核对；正文仅在已归档调用点范围内描述。
- 未归档的依赖：`pquerna/otp` 的 TOTP 时间窗/偏差参数、`go-webauthn/webauthn` 的验证细节、`randx` 的随机源实现、`levenshtein` 实现。本注释只描述 Kratos 源码传参与返回值。
- 复验方法：在 `上游原文/` 目录执行 `sha256sum -c SHA256SUMS.txt`（或 Python `hashlib.sha256`）核对 90 个归档文件；按每个代码块前的 `路径` 与 `L起-止` 在上游固定提交 `9d7085948039ffb8960160d4979f71527b5cf4d5` 中定位原文；若行号或字符不符，以固定提交原文为准并在专题修订时更正。
- 本注释未运行 Kratos、Go 工具链、数据库、SMTP 或任何认证请求；密码哈希格式、HIBP 查询、TOTP/WebAuthn/Passkey 验证、查找码与恢复/验证链接行为均来自上述静态原文与已标明配置默认值。
