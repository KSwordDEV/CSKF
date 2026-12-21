# 注释 02：CA、密钥与 X.509/JWT/WIT 签发轮换

固定上游：`spiffe/spire` 标签 `v1.16.1`（annotated tag 对象 `9f6b8f8e9b2e391c6c27d8b124edaa31d59fe750`），提交 `c81100d0ea9d9975dfdc12a378cdc3ad25b41a5a`，提交日期 `2026-12-14T12:18:17-03:00`，许可 Apache-2.0。本文为**静态阅读**：未安装、编译或运行上游代码、插件、数据库、CLI 或测试；全部签发、轮换、撤销行为**未执行、未实测**。

相关入口：[专题 README](../README.md)、[机制与源码拆解](../机制与源码拆解.md)、[检测映射](../检测映射.md)、[拆解注释索引](README.md)、[上游原文说明](../上游原文/README.md)。

本篇共 27 处节选，覆盖 `pkg/server/credtemplate`、`credvalidator`、`pkg/server/ca`（含 manager/rotator）、`pkg/server/api/svid/v1`、Agent 与 Server 的 SVID 轮换器，以及 `pkg/common/x509svid`、`x509util` 的 CSR 与 DNS 校验辅助。对应主文第 5、6、7 章。

---

## 1. 凭据构建器默认值：CA 24 小时、X.509-SVID 1 小时、JWT 5 分钟、WIT 1 小时

原文件 `pkg/server/credtemplate/builder.go` L28-49：

```go
const (
	// DefaultX509CATTL is the TTL given to X509 CAs if not overridden by
	// the server config.
	DefaultX509CATTL = time.Hour * 24

	// DefaultX509SVIDTTL is the TTL given to X509 SVIDs if not overridden by
	// the server config.
	DefaultX509SVIDTTL = time.Hour

	// DefaultJWTSVIDTTL is the TTL given to JWT SVIDs if a different TTL is
	// not provided in the signing request.
	DefaultJWTSVIDTTL = time.Minute * 5

	// DefaultWITSVIDTTL is the TTL given to WIT-SVIDs if a different TTL is
	// not provided in the signing request.
	DefaultWITSVIDTTL = time.Hour

	// NotBeforeCushion is how much of a cushion to subtract from the current
	// time when determining the notBefore field of certificates to account
	// for clock skew.
	NotBeforeCushion = 10 * time.Second
)
```

1. 常量 `DefaultX509CATTL=24h`、`DefaultX509SVIDTTL=1h`、`DefaultJWTSVIDTTL=5m`、`DefaultWITSVIDTTL=1h` 分别作为 CA 与三类 SVID 在未配置/未请求 TTL 时的默认值。
2. `NotBeforeCushion=10s` 是证书 `NotBefore` 向当前时间回退的时钟偏斜缓冲，并非证书总寿命的一部分。
3. 这些默认值是签发检测的基线：无 TTL 请求的条目/调用会产生 1 小时 X.509-SVID 或 5 分钟 JWT-SVID；若观察到明显偏离，需检查配置覆盖或条目自身的 TTL 字段。
4. 常量只对 Server 签发侧生效，Agent 侧 JWT 缓存和 Workload API 只接收签发结果，不自行决定默认 TTL。

## 2. NewBuilder：默认 Subject/TTL、Agent TTL 回退与 Server ID

原文件 `pkg/server/credtemplate/builder.go` L148-193：

```go
func NewBuilder(config Config) (*Builder, error) {
	if config.TrustDomain.IsZero() {
		return nil, errors.New("trust domain must be set")
	}
	if config.Clock == nil {
		config.Clock = clock.New()
	}
	if config.X509CASubject.String() == "" {
		config.X509CASubject = DefaultX509CASubject()
	}
	if config.X509CATTL == 0 {
		config.X509CATTL = DefaultX509CATTL
	}
	if config.X509SVIDSubject.String() == "" {
		config.X509SVIDSubject = DefaultX509SVIDSubject()
	}
	if config.X509SVIDTTL == 0 {
		config.X509SVIDTTL = DefaultX509SVIDTTL
	}
	if config.JWTSVIDTTL == 0 {
		config.JWTSVIDTTL = DefaultJWTSVIDTTL
	}
	if config.WITSVIDTTL == 0 {
		config.WITSVIDTTL = DefaultWITSVIDTTL
	}
	if config.AgentSVIDTTL == 0 {
		// config.X509SVIDTTL should be initialized by the code above and
		// therefore safe to use to initialize the AgentSVIDTTL.
		config.AgentSVIDTTL = config.X509SVIDTTL
	}
	if config.NewSerialNumber == nil {
		config.NewSerialNumber = x509util.NewSerialNumber
	}

	serverID, err := idutil.ServerID(config.TrustDomain)
	if err != nil {
		// This check is purely defensive; idutil.ServerID should not fail since the trust domain is valid.
		return nil, err
	}

	return &Builder{
		config:   config,
		x509CAID: config.TrustDomain.ID(),
		serverID: serverID,
	}, nil
}
```

1. 构造函数强制要求非零信任域，缺失 Clock 时使用系统时钟；缺失 CA/SVID Subject 与 TTL 时填入默认值。
2. `AgentSVIDTTL` 为零时回退到 `X509SVIDTTL`（L173-177），意味着单独配置 X.509-SVID TTL 会同时改变 Agent SVID 默认寿命，除非显式设置 `AgentSVIDTTL`。
3. `NewSerialNumber` 缺省为 `x509util.NewSerialNumber`，是证书序列号生成的注入点；最后构造缓存 `serverID` 与 `x509CAID`（信任域 ID 作为 X.509 CA 的 SPIFFE ID）。
4. 该构造阶段不做证书签发或 CA 校验；它建立的是后续所有模板共享的配置快照。

## 3. 自签 CA 模板与上游 CA CSR：Credential Composer 改写点

原文件 `pkg/server/credtemplate/builder.go` L199-232：

```go
func (b *Builder) BuildSelfSignedX509CATemplate(ctx context.Context, params SelfSignedX509CAParams) (*x509.Certificate, error) {
	tmpl, err := b.buildX509CATemplate(params.PublicKey, nil, 0, time.Time{})
	if err != nil {
		return nil, err
	}

	for _, cc := range b.config.CredentialComposers {
		attributes, err := cc.ComposeServerX509CA(ctx, x509CAAttributesFromTemplate(tmpl))
		if err != nil {
			return nil, err
		}
		applyX509CAAttributes(tmpl, attributes)
	}

	return tmpl, nil
}

func (b *Builder) BuildUpstreamSignedX509CACSR(ctx context.Context, params UpstreamSignedX509CAParams) (*x509.CertificateRequest, error) {
	tmpl, err := b.buildX509CATemplate(params.PublicKey, nil, 0, time.Time{})
	if err != nil {
		return nil, err
	}

	for _, cc := range b.config.CredentialComposers {
		attributes, err := cc.ComposeServerX509CA(ctx, x509CAAttributesFromTemplate(tmpl))
		if err != nil {
			return nil, err
		}
		applyX509CAAttributes(tmpl, attributes)
	}

	// Create the CertificateRequest from the Certificate template. The
	// Policies field is ignored since that can be applied by the
	// upstream signer and isn't a part of the native CertificateRequest type.
```

1. 自签 CA 模板以 `buildX509CATemplate(publicKey, nil, 0, zeroTime)` 构造，随后遍历 `CredentialComposers` 调用 `ComposeServerX509CA` 并把返回属性应用到模板；这允许外部插件改写 CA 证书属性。
2. `BuildUpstreamSignedX509CACSR` 同样先构造 CA 模板并经 Composer 改写，再将其转成 CSR；注释说明 `Policies` 字段被忽略，因为上游签名器可自行施加策略。
3. 两条路径在生成 CSR 前的模板字段相同，差异在于自签路径直接签证书、上游路径只输出 CSR 给 UpstreamAuthority。
4. 检测上无法从模板源码直接看到最终证书字段，因为 Composer 的实现与配置不在归档内；只能以最终证书和审计字段为准。

## 4. 下游 CA、Server/Agent/Workload X.509-SVID 模板

原文件 `pkg/server/credtemplate/builder.go` L243-329：

```go
func (b *Builder) BuildDownstreamX509CATemplate(ctx context.Context, params DownstreamX509CAParams) (*x509.Certificate, error) {
	if len(params.ParentChain) == 0 {
		return nil, errors.New("parent chain required to build downstream X509 CA template")
	}

	tmpl, err := b.buildX509CATemplate(params.PublicKey, params.ParentChain, params.TTL, params.ExpirationCap)
	if err != nil {
		return nil, err
	}
	tmpl.Subject = params.ParentChain[0].Subject
	tmpl.Subject.OrganizationalUnit = []string{fmt.Sprintf("DOWNSTREAM-%d", len(params.ParentChain))}

	for _, cc := range b.config.CredentialComposers {
		attributes, err := cc.ComposeServerX509CA(ctx, x509CAAttributesFromTemplate(tmpl))
		if err != nil {
			return nil, err
		}
		applyX509CAAttributes(tmpl, attributes)
	}

	return tmpl, nil
}

func (b *Builder) BuildServerX509SVIDTemplate(ctx context.Context, params ServerX509SVIDParams) (*x509.Certificate, error) {
	tmpl, err := b.buildX509SVIDTemplate(b.serverID, params.PublicKey, params.ParentChain, pkix.Name{}, 0, params.ExpirationCap)
	if err != nil {
		return nil, err
	}

	for _, cc := range b.config.CredentialComposers {
		attributes, err := cc.ComposeServerX509SVID(ctx, x509SVIDAttributesFromTemplate(tmpl))
		if err != nil {
			return nil, err
		}
		applyX509SVIDAttributes(tmpl, attributes)
	}

	return tmpl, nil
}

func (b *Builder) BuildAgentX509SVIDTemplate(ctx context.Context, params AgentX509SVIDParams) (*x509.Certificate, error) {
	tmpl, err := b.buildX509SVIDTemplate(params.SPIFFEID, params.PublicKey, params.ParentChain, pkix.Name{}, b.config.AgentSVIDTTL, params.ExpirationCap)
	if err != nil {
		return nil, err
	}

	for _, cc := range b.config.CredentialComposers {
		attributes, err := cc.ComposeAgentX509SVID(ctx, params.SPIFFEID, params.PublicKey, x509SVIDAttributesFromTemplate(tmpl))
		if err != nil {
			return nil, err
		}
		applyX509SVIDAttributes(tmpl, attributes)
	}

	return tmpl, nil
}

func (b *Builder) BuildWorkloadX509SVIDTemplate(ctx context.Context, params WorkloadX509SVIDParams) (*x509.Certificate, error) {
	subject := b.config.X509SVIDSubject
	if params.Subject.String() != "" {
		subject = params.Subject
	}

	tmpl, err := b.buildX509SVIDTemplate(params.SPIFFEID, params.PublicKey, params.ParentChain, subject, params.TTL, params.ExpirationCap)
	if err != nil {
		return nil, err
	}

	// The first DNS name is also added as the CN by default. This happens
	// even if the subject is provided explicitly in the params for backwards
	// compatibility. Ideally we wouldn't do override the subject in this
	// case. It is still overridable via the credential composers, however.
	if len(params.DNSNames) > 0 {
		tmpl.Subject.CommonName = params.DNSNames[0]
		tmpl.DNSNames = params.DNSNames
	}

	for _, cc := range b.config.CredentialComposers {
		attributes, err := cc.ComposeWorkloadX509SVID(ctx, params.SPIFFEID, params.PublicKey, x509SVIDAttributesFromTemplate(tmpl))
		if err != nil {
			return nil, err
		}
		applyX509SVIDAttributes(tmpl, attributes)
	}

	return tmpl, nil
}
```

1. 下游 CA 模板要求 `ParentChain` 非空，Subject 复制父证书 Subject 并把 OU 设为 `DOWNSTREAM-<父链长度>`（L252-253），随后经 `ComposeServerX509CA` 改写。链长度进入 OU 意味着下游 CA 的级数可从证书主题直接读出。
2. Server SVID 模板固定使用 `b.serverID`；Agent 模板使用 `b.config.AgentSVIDTTL`；工作负载模板使用调用传入的 TTL、Subject，并经 `ComposeWorkloadX509SVID` 改写。
3. 工作负载证书若有 DNSNames，则把第一个 DNS 名同时置为 Subject CommonName（即使调用方显式给了 Subject，注释说明这是为向后兼容，且 Composer 仍可覆盖）。
4. 所有模板都接受 `ExpirationCap`，用于把证书到期时间压到不超过调用方给出的上限（如 CA 轮换窗口或上游链到期）。

## 5. Workload JWT-SVID claims：TTL、`jti`、`iss` 与 Struct 类型修复

原文件 `pkg/server/credtemplate/builder.go` L331-393：

```go
func (b *Builder) BuildWorkloadJWTSVIDClaims(ctx context.Context, params WorkloadJWTSVIDParams) (map[string]any, error) {
	params.Audience = dropEmptyValues(params.Audience)

	if params.SPIFFEID.IsZero() {
		return nil, errors.New("invalid JWT-SVID ID: cannot be empty")
	}
	if err := api.VerifyTrustDomainMemberID(b.config.TrustDomain, params.SPIFFEID); err != nil {
		return nil, fmt.Errorf("invalid JWT-SVID ID: %w", err)
	}
	if len(params.Audience) == 0 {
		return nil, errors.New("invalid JWT-SVID audience: cannot be empty")
	}

	now := b.config.Clock.Now()

	ttl := params.TTL
	if ttl <= 0 {
		ttl = b.config.JWTSVIDTTL
	}
	_, expiresAt := computeCappedLifetime(b.config.Clock, ttl, params.ExpirationCap)

	attributes := credentialcomposer.JWTSVIDAttributes{
		Claims: map[string]any{
			"sub": params.SPIFFEID.String(),
			"exp": jwt.NewNumericDate(expiresAt),
			"aud": params.Audience,
			"iat": jwt.NewNumericDate(now),
		},
	}

	if params.IncludeJTI {
		jtiBytes, err := uuid.NewV4()
		if err != nil {
			return nil, fmt.Errorf("failed to generate jti: %w", err)
		}
		attributes.Claims["jti"] = base64.RawURLEncoding.EncodeToString(jtiBytes[:])
	}
	if b.config.JWTIssuer != "" {
		attributes.Claims["iss"] = b.config.JWTIssuer
	}

	for _, cc := range b.config.CredentialComposers {
		var err error
		attributes, err = cc.ComposeWorkloadJWTSVID(ctx, params.SPIFFEID, attributes)
		if err != nil {
			return nil, err
		}
	}

	// AWS will otherwise reject validating timestamps serialized in scientific notation.
	// Protobuf serializes large integers as float since Claims are represented as google.protobuf.Struct.
	if len(b.config.CredentialComposers) > 0 {
		if iat, ok := attributes.Claims["iat"].(float64); ok {
			attributes.Claims["iat"] = int64(iat)
		}

		if exp, ok := attributes.Claims["exp"].(float64); ok {
			attributes.Claims["exp"] = int64(exp)
		}
	}

	return attributes.Claims, nil
}
```

1. SPIFFE ID 必须非零且属于本信任域；空 audience 被剔除后必须仍非空，否则报错（L332-342）。
2. 默认 TTL 为 `DefaultJWTSVIDTTL`，若签名密钥有 `NotAfter` 则到期时间被截断到不晚于密钥到期（L346-350）；claims 必含 `sub`、`exp`、`aud`、`iat`（L352-358）。
3. `IncludeJTI` 为真时生成 UUIDv4 并以 base64url 无填充编码为 `jti`（L361-367）；`JWTIssuer` 非空时写入 `iss`（L368-370）。
4. 经 Composer 改写后，claims 会放入 protobuf Struct，数值可能被转成浮点；代码特意把 `iat`/`exp` 转回 `int64`（L372-390），避免出现在 JWT 中的科学计数法。这一细节对 JWT 解析类检测很关键：必须按整数时间接受。
5. 签发 claims 仅代表签发内容，签名头与最终序列化在后面的 `signJWTSVID` 完成。

## 6. Workload WIT-SVID claims：`cnf.jwk` 绑定与无 audience

原文件 `pkg/server/credtemplate/builder.go` L395-424：

```go
func (b *Builder) BuildWorkloadWITSVIDClaims(ctx context.Context, params WorkloadWITSVIDParams) (map[string]any, error) {
	if params.SPIFFEID.IsZero() {
		return nil, errors.New("invalid WIT-SVID ID: cannot be empty")
	}
	if err := api.VerifyTrustDomainMemberID(b.config.TrustDomain, params.SPIFFEID); err != nil {
		return nil, fmt.Errorf("invalid WIT-SVID ID: %w", err)
	}

	ttl := params.TTL
	if ttl <= 0 {
		ttl = b.config.WITSVIDTTL
	}

	now := b.config.Clock.Now()
	_, expiresAt := computeCappedLifetime(b.config.Clock, ttl, params.ExpirationCap)

	claims := map[string]any{
		"sub": params.SPIFFEID.String(),
		"exp": jwt.NewNumericDate(expiresAt),
		"iat": jwt.NewNumericDate(now),
		"cnf": map[string]any{
			"jwk": params.PublicKey,
		},
	}
	if b.config.WITIssuer != "" {
		claims["iss"] = b.config.WITIssuer
	}

	return claims, nil
}
```

1. WIT-SVID claims 要求 SPIFFE ID 属于本信任域；默认 TTL 1 小时，并受 WIT 签名密钥到期时间截断（L398-408）。
2. 核心字段为 `sub`、`exp`、`iat` 与 `cnf.jwk`（调用方公钥 JWK）。它没有 `aud` 字段，体现 WIT-SVID 用于证明持有者公钥而不是访问特定 audience 的语义。
3. `JWTIssuer` 存在时同样写 `iss`；与 JWT-SVID 不同，这里没有 JTI/audience 逻辑。
4. `cnf.jwk` 绑定意味着持有证书的客户端必须持有对应私钥才能完成 proof-of-possession；静态上未归档 WIT 验签方实现，协议扩展仅在文档与 Server 代码中可见。

## 7. CA 与 SVID 模板：BasicConstraints、KeyUsage 与 EKU

原文件 `pkg/server/credtemplate/builder.go` L426-476：

```go
func (b *Builder) buildX509CATemplate(publicKey crypto.PublicKey, parentChain []*x509.Certificate, ttl time.Duration, expirationCap time.Time) (*x509.Certificate, error) {
	tmpl, err := b.buildBaseTemplate(b.x509CAID, publicKey, parentChain)
	if err != nil {
		return nil, err
	}

	tmpl.Subject = b.config.X509CASubject
	if tmpl.Subject.SerialNumber == "" {
		tmpl.Subject.SerialNumber = tmpl.SerialNumber.String()
	}
	tmpl.NotBefore, tmpl.NotAfter = b.computeX509CALifetime(parentChain, ttl, expirationCap)
	tmpl.KeyUsage = x509.KeyUsageCertSign | x509.KeyUsageCRLSign
	tmpl.IsCA = true

	return tmpl, nil
}

func (b *Builder) buildX509SVIDTemplate(spiffeID spiffeid.ID, publicKey crypto.PublicKey, parentChain []*x509.Certificate, subject pkix.Name, ttl time.Duration, expirationCap time.Time) (*x509.Certificate, error) {
	if len(parentChain) == 0 {
		return nil, errors.New("parent chain required to build X509-SVID template")
	}
	if spiffeID.IsZero() {
		return nil, errors.New("invalid X509-SVID ID: cannot be empty")
	}
	if err := api.VerifyTrustDomainMemberID(b.config.TrustDomain, spiffeID); err != nil {
		return nil, fmt.Errorf("invalid X509-SVID ID: %w", err)
	}

	tmpl, err := b.buildBaseTemplate(spiffeID, publicKey, parentChain)
	if err != nil {
		return nil, err
	}

	tmpl.Subject = b.config.X509SVIDSubject
	if subject.String() != "" {
		tmpl.Subject = subject
	}

	tmpl.NotBefore, tmpl.NotAfter = b.computeX509SVIDLifetime(parentChain, ttl, expirationCap)
	tmpl.KeyUsage = x509.KeyUsageDigitalSignature
	// RFC 9881 forbids keyEncipherment and keyAgreement for ML-DSA keys.
	if _, ok := publicKey.(*mldsa.PublicKey); !ok {
		tmpl.KeyUsage |= x509.KeyUsageKeyEncipherment | x509.KeyUsageKeyAgreement
	}
	tmpl.ExtKeyUsage = []x509.ExtKeyUsage{
		x509.ExtKeyUsageServerAuth,
		x509.ExtKeyUsageClientAuth,
	}

	return tmpl, nil
}
```

1. `buildX509CATemplate` 以基础模板为底，要求公钥非空，设置 `IsCA=true`、`KeyUsageCertSign|KeyUsageCRLSign`，`KeyUsage` 不含 DigitalSignature；Subject 序列号缺省填入证书序列号。
2. `buildX509SVIDTemplate` 要求 SPIFFE ID 非空且属于本信任域，设置 `IsCA=false`、`DigitalSignature`；对非 ML-DSA 公钥追加 `KeyEncipherment|KeyAgreement`（注释指向 RFC 9881 对 ML-DSA 的约束）。
3. SVID 的 ExtKeyUsage 同时包含 `ServerAuth` 与 `ClientAuth`，因此一张 SVID 既能作为服务端证书也能作为客户端证书；这与 SPIRE 双向 mTLS 用途一致。
4. 模板在构造阶段校验公钥与 SPIFFE ID，真正的 DER 签名、链拼接与签发后校验在 `ca.go` 与 `credvalidator` 中完成。

## 8. 基础模板：随机序列号、SKID/AKI、单 URI SAN 与生命周期上限

原文件 `pkg/server/credtemplate/builder.go` L478-517：

```go
func (b *Builder) buildBaseTemplate(spiffeID spiffeid.ID, publicKey crypto.PublicKey, parentChain []*x509.Certificate) (*x509.Certificate, error) {
	serialNumber, err := b.config.NewSerialNumber()
	if err != nil {
		return nil, fmt.Errorf("failed to get new serial number: %w", err)
	}

	subjectKeyID, err := x509util.GetSubjectKeyID(publicKey)
	if err != nil {
		return nil, err
	}

	// Explicitly set the AKI on the signed certificate, otherwise it won't be
	// added if the subject and issuer match (however unlikely).
	var authorityKeyID []byte
	if len(parentChain) > 0 {
		authorityKeyID = parentChain[0].SubjectKeyId
	}

	return &x509.Certificate{
		SerialNumber:          serialNumber,
		URIs:                  []*url.URL{spiffeID.URL()},
		SubjectKeyId:          subjectKeyID,
		AuthorityKeyId:        authorityKeyID,
		BasicConstraintsValid: true,
		PublicKey:             publicKey,
	}, nil
}

func (b *Builder) computeX509CALifetime(parentChain []*x509.Certificate, ttl time.Duration, expirationCap time.Time) (notBefore, notAfter time.Time) {
	if ttl <= 0 {
		ttl = b.config.X509CATTL
	}
	return computeCappedLifetime(b.config.Clock, ttl, earliestExpiration(parentChainExpiration(parentChain), expirationCap))
}

func (b *Builder) computeX509SVIDLifetime(parentChain []*x509.Certificate, ttl time.Duration, expirationCap time.Time) (notBefore, notAfter time.Time) {
	if ttl <= 0 {
		ttl = b.config.X509SVIDTTL
	}
	return computeCappedLifetime(b.config.Clock, ttl, earliestExpiration(parentChainExpiration(parentChain), expirationCap))
```

1. `buildBaseTemplate` 生成新序列号、SubjectKeyId，并从父链第一个证书取 AuthorityKeyId；把 SPIFFE ID 放入唯一 URI SAN，设置 `BasicConstraintsValid=true`，`NotBefore` 为当前时间减 `NotBeforeCushion`。
2. 模板字段的 `NotAfter` 由 `computeCappedLifetime` 等函数计算，受请求 TTL、父链最早到期时间与调用方 `expiration cap` 限制（L506-517）；由于本函数节选中 `expiration` 的精确函数体只有末尾一行，静态能确认的是“取上限”语义，而非具体截断公式的全部边界。
3. 随机序列号与 SKID/AKI 是 X.509 证书关联、链构建、taint/revoke 定位的基础；`x509util/keyid.go`（未节选）还给出 FIPS/非 FIPS 兼容的 SKID 派生。
4. `NotBeforeCushion` 的 10 秒回退意味着对“刚签发证书即被拒绝”的时钟偏差分析时需考虑 10 秒窗口。

## 9. X.509 CA 与 SVID 签发后校验

原文件 `pkg/server/credvalidator/validator.go` L48-111：

```go
func (v *Validator) ValidateX509CA(ca *x509.Certificate) error {
	if !ca.BasicConstraintsValid {
		return errors.New("invalid X509 CA: basic constraints are not valid")
	}
	if !ca.IsCA {
		return errors.New("invalid X509 CA: cA constraint is not set")
	}
	if ca.KeyUsage&x509.KeyUsageCertSign == 0 {
		return errors.New("invalid X509 CA: keyCertSign key usage must be set")
	}
	if ca.KeyUsage&^(x509.KeyUsageCertSign|x509.KeyUsageCRLSign|x509.KeyUsageDigitalSignature) > 0 {
		return errors.New("invalid X509 CA: only keyCertSign, cRLSign, or digitalSignature key usage can be set")
	}
	if err := checkURISAN(ca, true, v.x509CAID); err != nil {
		return fmt.Errorf("invalid X509 CA: %w", err)
	}
	if err := checkX509CertificateExpiration(ca, v.clock.Now()); err != nil {
		return fmt.Errorf("invalid X509 CA: %w", err)
	}
	return nil
}

func (v *Validator) ValidateServerX509SVID(svid *x509.Certificate) error {
	return v.ValidateX509SVID(svid, v.serverID)
}

func (v *Validator) ValidateX509SVID(svid *x509.Certificate, id spiffeid.ID) error {
	if !svid.BasicConstraintsValid {
		return errors.New("invalid X509-SVID: basic constraints are not valid")
	}
	if svid.IsCA {
		return errors.New("invalid X509-SVID: cA constraint must not be set")
	}
	if svid.KeyUsage&x509.KeyUsageDigitalSignature == 0 {
		return errors.New("invalid X509-SVID: digitalSignature key usage must be set")
	}
	if svid.KeyUsage&^(x509.KeyUsageDigitalSignature|x509.KeyUsageKeyEncipherment|x509.KeyUsageKeyAgreement) > 0 {
		return errors.New("invalid X509-SVID: only digitalSignature, keyEncipherment, and keyAgreement key usage can be set")
	}
	if _, ok := svid.PublicKey.(*mldsa.PublicKey); ok && svid.KeyUsage&(x509.KeyUsageKeyEncipherment|x509.KeyUsageKeyAgreement) != 0 {
		return errors.New("invalid X509-SVID: keyEncipherment and keyAgreement key usage must not be set for ML-DSA keys")
	}

	if len(svid.ExtKeyUsage) > 0 {
		hasServerAuth := slices.Contains(svid.ExtKeyUsage, x509.ExtKeyUsageServerAuth)
		hasClientAuth := slices.Contains(svid.ExtKeyUsage, x509.ExtKeyUsageClientAuth)
		switch {
		case !hasServerAuth && hasClientAuth:
			return errors.New("invalid X509-SVID: missing serverAuth extended key usage")
		case hasServerAuth && !hasClientAuth:
			return errors.New("invalid X509-SVID: missing clientAuth extended key usage")
		case !hasServerAuth && !hasClientAuth:
			return errors.New("invalid X509-SVID: missing both serverAuth and clientAuth extended key usage")
		}
	}

	if err := checkURISAN(svid, false, id); err != nil {
		return fmt.Errorf("invalid X509-SVID: %w", err)
	}
	if err := checkX509CertificateExpiration(svid, v.clock.Now()); err != nil {
		return fmt.Errorf("invalid X509-SVID: %w", err)
	}
	return nil
}
```

1. `ValidateX509CA` 检查 `BasicConstraintsValid`、`IsCA` 为真、`KeyUsageCertSign` 存在，并限制 KeyUsage 只能在 `CertSign|CRLSign|DigitalSignature` 子集中（L48-68）。
2. `ValidateX509SVID` 检查非 CA、`DigitalSignature` 存在、KeyUsage 仅允许 `DigitalSignature|KeyEncipherment|KeyAgreement`；对 ML-DSA 公钥禁止后两者（L74-111）。
3. 若存在 ExtKeyUsage，必须同时包含 `ServerAuth` 与 `ClientAuth`；`checkURISAN` 对 CA 允许 URI SAN 为空（若存在则必须唯一且等于期望 CA ID），对 SVID 则要求 URI SAN 唯一且等于期望 SPIFFE ID；`checkURISAN` 本身只比较字符串，不额外解析信任域。
4. 两类校验最后都调用 `checkX509CertificateExpiration`：`NotBefore` 非零且当前时间早于它则“尚未生效”，`NotAfter` 非零且当前时间晚于它则“已过期”；时间为零值表示跳过对应检查。
5. 这些校验在签发后执行，是防止模板被 Composer 改成不安全形态的最后一道闸门；校验失败会导致签发失败，不会返回证书。

## 10. JWT-SVID 与 WIT-SVID 签发后校验

原文件 `pkg/server/credvalidator/validator.go` L113-167：

```go
func (v *Validator) ValidateWorkloadJWTSVID(rawToken string, id spiffeid.ID) error {
	token, err := jwt.ParseSigned(rawToken, jwtsvid.AllowedSignatureAlgorithms)
	if err != nil {
		return fmt.Errorf("failed to parse JWT-SVID for validation: %w", err)
	}

	var claims jwt.Claims
	if err := token.UnsafeClaimsWithoutVerification(&claims); err != nil {
		return fmt.Errorf("failed to extract JWT-SVID claims for validation: %w", err)
	}

	now := v.clock.Now()
	switch {
	case claims.Subject != id.String():
		return fmt.Errorf(`invalid JWT-SVID "sub" claim: expected %q but got %q`, id, claims.Subject)
	case claims.Expiry == nil:
		return errors.New(`invalid JWT-SVID "exp" claim: required but missing`)
	case !claims.Expiry.Time().After(now):
		return fmt.Errorf(`invalid JWT-SVID "exp" claim: already expired as of %s`, claims.Expiry.Time().Format(time.RFC3339))
	case claims.NotBefore != nil && claims.NotBefore.Time().After(now):
		return fmt.Errorf(`invalid JWT-SVID "nbf" claim: not yet valid until %s`, claims.NotBefore.Time().Format(time.RFC3339))
	case len(claims.Audience) == 0:
		return errors.New(`invalid JWT-SVID "aud" claim: required but missing`)
	case slices.Contains(claims.Audience, ""):
		return errors.New(`invalid JWT-SVID "aud" claim: contains empty value`)
	}
	return nil
}

func (v *Validator) ValidateWorkloadWITSVID(rawToken string, id spiffeid.ID) error {
	token, err := jwt.ParseSigned(rawToken, jwtsvid.AllowedSignatureAlgorithms)
	if err != nil {
		return fmt.Errorf("failed to parse WIT-SVID for validation: %w", err)
	}

	var claims jwt.Claims
	if err := token.UnsafeClaimsWithoutVerification(&claims); err != nil {
		return fmt.Errorf("failed to extract WIT-SVID claims for validation: %w", err)
	}

	now := v.clock.Now()
	switch {
	case claims.Subject != id.String():
		return fmt.Errorf(`invalid WIT-SVID "sub" claim: expected %q but got %q`, id, claims.Subject)
	case claims.Expiry == nil:
		return errors.New(`invalid WIT-SVID "exp" claim: required but missing`)
	case !claims.Expiry.Time().After(now):
		return fmt.Errorf(`invalid WIT-SVID "exp" claim: already expired as of %s`, claims.Expiry.Time().Format(time.RFC3339))
	case claims.NotBefore != nil && claims.NotBefore.Time().After(now):
		return fmt.Errorf(`invalid WIT-SVID "nbf" claim: not yet valid until %s`, claims.NotBefore.Time().Format(time.RFC3339))
	case slices.Contains(claims.Audience, ""):
		return errors.New(`invalid WIT-SVID "aud" claim: contains empty value`)
	}
	return nil
}
```

1. `ValidateWorkloadJWTSVID` 用 `jwt.ParseSigned(rawToken, jwtsvid.AllowedSignatureAlgorithms)` 只做受支持算法范围内的**解析**，随后 `UnsafeClaimsWithoutVerification` 读取 claims；它**不执行密码学验签**，这是签发后的形态校验而非最终信任校验。
2. 对 JWT-SVID：校验 `sub` 等于期望 SPIFFE ID、`exp` 存在且晚于当前时间、`nbf` 若存在不在未来、`aud` 非空且不含空字符串。代码不检查 `iss`。
3. `ValidateWorkloadWITSVID` 同样只解析不验签：校验 `sub`、`exp`、`nbf`，允许没有 `aud`，但若 `aud` 存在则不能有空字符串；代码也不检查 `iss` 或 `cnf.jwk`。
4. 两个校验函数都不调用 `checkX509CertificateExpiration`（那是证书路径），过期判断内联在各自 switch 中；真正的 JWT 验签发生在消费端（例如 Agent 的 `ValidateJWTSVID` 或 Server 之外的验证方）。

## 11. 上游 X.509 CA 验证：用一次性叶子验证完整链并取最晚到期时间

原文件 `pkg/server/ca/validation.go` L34-93：

```go
func (v *X509CAValidator) ValidateUpstreamX509CA(x509CA, upstreamRoots []*x509.Certificate) (time.Time, error) {
	return v.validateX509CA(x509CA[0], upstreamRoots, x509CA)
}

func (v *X509CAValidator) ValidateSelfSignedX509CA(x509CA *x509.Certificate) error {
	_, err := v.validateX509CA(x509CA, []*x509.Certificate{x509CA}, nil)
	return err
}

func (v *X509CAValidator) validateX509CA(x509CA *x509.Certificate, x509Roots, upstreamChain []*x509.Certificate) (time.Time, error) {
	if err := v.CredValidator.ValidateX509CA(x509CA); err != nil {
		return time.Time{}, fmt.Errorf("invalid upstream-signed X509 CA: %w", err)
	}

	spiffeID, err := spiffeid.FromPath(v.TrustDomain, "/spire/throwaway")
	if err != nil {
		return time.Time{}, fmt.Errorf("unexpected error making ID for validation: %w", err)
	}

	bundle := x509bundle.FromX509Authorities(v.TrustDomain, x509Roots)

	svid, err := x509util.CreateCertificate(&x509.Certificate{
		SerialNumber: big.NewInt(1),
		NotAfter:     x509CA.NotAfter,
		NotBefore:    x509CA.NotBefore,
		URIs:         []*url.URL{spiffeID.URL()},
	}, x509CA, validationPubkey, v.Signer)
	if err != nil {
		return time.Time{}, fmt.Errorf("failed to sign validation certificate: %w", err)
	}

	svidChain := append([]*x509.Certificate{svid}, upstreamChain...)

	var verifyOptions []x509svid.VerifyOption
	if v.Clock != nil {
		verifyOptions = append(verifyOptions, x509svid.WithTime(v.Clock.Now()))
	}
	_, verifiedChains, err := x509svid.Verify(svidChain, bundle, verifyOptions...)
	if err != nil {
		return time.Time{}, fmt.Errorf("X509 CA produced an invalid X509-SVID chain: %w", err)
	}
	return EffectiveX509ChainExpiry(verifiedChains), nil
}

// EffectiveX509ChainExpiry returns the latest expiration across verified paths.
func EffectiveX509ChainExpiry(chains [][]*x509.Certificate) time.Time {
	var effectiveExpiry time.Time
	for _, chain := range chains {
		var chainExpiry time.Time
		for _, cert := range chain {
			if chainExpiry.IsZero() || cert.NotAfter.Before(chainExpiry) {
				chainExpiry = cert.NotAfter
			}
		}
		if chainExpiry.After(effectiveExpiry) {
			effectiveExpiry = chainExpiry
		}
	}
	return effectiveExpiry
}
```

1. `ValidateUpstreamX509CA` 委托 `validateX509CA(x509CA[0], upstreamRoots, x509CA)`；`ValidateSelfSignedX509CA` 则把同一证书同时当作根与待验证 CA 调用。
2. `validateX509CA` 先调用 `CredValidator.ValidateX509CA` 检查 CA 证书字段，再构造一个 URI 为 `/spire/throwaway`、公钥为 `validationPubkey`、有效期复制自候选 CA 的子证书（`x509util.CreateCertificate(..., x509CA, validationPubkey, v.Signer)`），把候选 CA 与它的上游链一起交给 `x509svid.Verify` 对根集合验证。
3. 用临时叶子证书验证的意义在于：不仅检查 CA 自身字段，还实际检查了以该 CA 为签发者构造的链能否通过 SPIFFE X.509 验证，并验证签名关系。
4. `EffectiveX509ChainExpiry`（L78-93）对每条验证链取链内最早到期时间，再在所有验证路径中取最晚值，作为本地 CA 生命周期规划的有效上限，而不是简单取单张证书的 `NotAfter`。
5. 该函数依赖 `validationPubkey`（同文件 L20-25，固定公钥）与 `v.Signer`；候选 CA 的签名与链校验失败都会导致返回错误。

## 12. CA 签发：下游 X.509 CA 与 Server SVID

原文件 `pkg/server/ca/ca.go` L256-310：

```go
func (ca *CA) SignDownstreamX509CA(ctx context.Context, params DownstreamX509CAParams) ([]*x509.Certificate, error) {
	x509CA, caChain, err := ca.getX509CA()
	if err != nil {
		return nil, err
	}

	template, err := ca.c.CredBuilder.BuildDownstreamX509CATemplate(ctx, credtemplate.DownstreamX509CAParams{
		ParentChain:   caChain,
		PublicKey:     params.PublicKey,
		TTL:           params.TTL,
		ExpirationCap: x509CA.NotAfter,
	})
	if err != nil {
		return nil, err
	}
	downstreamCA, err := x509util.CreateCertificate(template, x509CA.Certificate, template.PublicKey, x509CA.Signer)
	if err != nil {
		return nil, fmt.Errorf("unable to create downstream X509 CA: %w", err)
	}

	if err := ca.c.CredValidator.ValidateX509CA(downstreamCA); err != nil {
		return nil, fmt.Errorf("invalid downstream X509 CA: %w", err)
	}

	telemetry_server.IncrServerCASignX509CACounter(ca.c.Metrics)

	return makeCertChain(x509CA, downstreamCA), nil
}

func (ca *CA) SignServerX509SVID(ctx context.Context, params ServerX509SVIDParams) ([]*x509.Certificate, error) {
	x509CA, caChain, err := ca.getX509CA()
	if err != nil {
		return nil, err
	}

	template, err := ca.c.CredBuilder.BuildServerX509SVIDTemplate(ctx, credtemplate.ServerX509SVIDParams{
		ParentChain:   caChain,
		PublicKey:     params.PublicKey,
		ExpirationCap: x509CA.NotAfter,
	})
	if err != nil {
		return nil, err
	}

	svidChain, err := ca.signX509SVID(x509CA, template)
	if err != nil {
		return nil, err
	}

	if err := ca.c.CredValidator.ValidateServerX509SVID(svidChain[0]); err != nil {
		return nil, fmt.Errorf("invalid server X509-SVID: %w", err)
	}

	return svidChain, nil
}
```

1. `SignDownstreamX509CA` 先 `getX509CA()` 取得当前活动 CA 与父链，以 `ParentChain: caChain`、`ExpirationCap: x509CA.NotAfter` 构造下游 CA 模板，再调用 `x509util.CreateCertificate` 用当前 CA 签发。
2. 签发后调用 `CredValidator.ValidateX509CA` 校验下游 CA，成功才递增签名计数并返回 `makeCertChain(x509CA, downstreamCA)`；密钥材料不在函数内生成，公钥来自参数。
3. `SignServerX509SVID` 以 `/spire/server` 为身份构造 Server 模板，`ExpirationCap` 同样为当前 CA 到期时间；调用 `signX509SVID` 后再 `ValidateServerX509SVID` 校验叶子。
4. 路径中的 `getX509CA` 未在本节选内，但它决定了当前活动 CA 与链；若没有可用 CA，这些签发函数会提前返回错误。

## 13. CA 签发：Agent 与 Workload X.509-SVID

原文件 `pkg/server/ca/ca.go` L312-369：

```go
func (ca *CA) SignAgentX509SVID(ctx context.Context, params AgentX509SVIDParams) ([]*x509.Certificate, error) {
	x509CA, caChain, err := ca.getX509CA()
	if err != nil {
		return nil, err
	}

	template, err := ca.c.CredBuilder.BuildAgentX509SVIDTemplate(ctx, credtemplate.AgentX509SVIDParams{
		ParentChain:   caChain,
		PublicKey:     params.PublicKey,
		SPIFFEID:      params.SPIFFEID,
		ExpirationCap: x509CA.NotAfter,
	})
	if err != nil {
		return nil, err
	}

	svidChain, err := ca.signX509SVID(x509CA, template)
	if err != nil {
		return nil, err
	}

	if err := ca.c.CredValidator.ValidateX509SVID(svidChain[0], params.SPIFFEID); err != nil {
		return nil, fmt.Errorf("invalid agent X509-SVID: %w", err)
	}

	return svidChain, nil
}

func (ca *CA) SignWorkloadX509SVID(ctx context.Context, params WorkloadX509SVIDParams) ([]*x509.Certificate, error) {
	x509CA, caChain, err := ca.getX509CA()
	if err != nil {
		return nil, err
	}

	template, err := ca.c.CredBuilder.BuildWorkloadX509SVIDTemplate(ctx, credtemplate.WorkloadX509SVIDParams{
		ParentChain:   caChain,
		PublicKey:     params.PublicKey,
		SPIFFEID:      params.SPIFFEID,
		DNSNames:      params.DNSNames,
		TTL:           params.TTL,
		Subject:       params.Subject,
		ExpirationCap: x509CA.NotAfter,
	})
	if err != nil {
		return nil, err
	}

	svidChain, err := ca.signX509SVID(x509CA, template)
	if err != nil {
		return nil, err
	}

	if err := ca.c.CredValidator.ValidateX509SVID(svidChain[0], params.SPIFFEID); err != nil {
		return nil, fmt.Errorf("invalid workload X509-SVID: %w", err)
	}

	return svidChain, nil
}
```

1. `SignAgentX509SVID` 传入 `ParentChain: caChain` 与 `SPIFFEID` 构造 Agent 模板；模板构造器要求 SPIFFE ID 非空且属于本信任域，签发后 `ValidateX509SVID(svidChain[0], params.SPIFFEID)` 再检查证书 URI SAN 等于 Agent ID。
2. `SignWorkloadX509SVID` 接受 SPIFFE ID、公钥、TTL、DNSNames、Subject 与 `ExpirationCap=x509CA.NotAfter`，构造工作负载模板并签名；SPIFFE ID 的信任域归属同样在 `buildX509SVIDTemplate` 中检查，随后用 `ValidateX509SVID` 二次校验。
3. 两个函数最后都调用 `signX509SVID`（内部 `x509util.CreateCertificate` 并 `makeCertChain`），返回切片首元素是叶子；调用方约定该顺序。
4. 静态边界：模板构造中的 Composer 可改字段，但签发后显式的 `ValidateX509SVID` 调用是最终闸门；`signX509SVID` 自身不执行这两条校验。

## 14. CA 签发：JWT-SVID 与 WIT-SVID

原文件 `pkg/server/ca/ca.go` L371-432：

```go
func (ca *CA) SignWorkloadJWTSVID(ctx context.Context, params WorkloadJWTSVIDParams) (string, error) {
	jwtKey := ca.JWTKey()
	if jwtKey == nil {
		return "", errors.New("JWT key is not available for signing")
	}

	claims, err := ca.c.CredBuilder.BuildWorkloadJWTSVIDClaims(ctx, credtemplate.WorkloadJWTSVIDParams{
		SPIFFEID:      params.SPIFFEID,
		Audience:      params.Audience,
		TTL:           params.TTL,
		ExpirationCap: jwtKey.NotAfter,
		IncludeJTI:    params.IncludeJTI,
	})
	if err != nil {
		return "", err
	}

	token, err := ca.signJWTSVID(jwtKey, claims)
	if err != nil {
		return "", fmt.Errorf("unable to sign JWT SVID: %w", err)
	}

	if err := ca.c.CredValidator.ValidateWorkloadJWTSVID(token, params.SPIFFEID); err != nil {
		return "", err
	}

	telemetry_server.IncrServerCASignJWTSVIDCounter(ca.c.Metrics)
	return token, nil
}

func (ca *CA) SignWorkloadWITSVID(ctx context.Context, params WorkloadWITSVIDParams) (string, error) {
	witKey := ca.WITKey()
	if witKey == nil {
		return "", errors.New("WIT key is not available for signing")
	}

	// We already validate in other places that a valid algorithm is given
	if params.PublicKey.Algorithm == "" {
		return "", errors.New("public key must have algorithm set")
	}

	claims, err := ca.c.CredBuilder.BuildWorkloadWITSVIDClaims(ctx, credtemplate.WorkloadWITSVIDParams{
		SPIFFEID:      params.SPIFFEID,
		PublicKey:     params.PublicKey,
		TTL:           params.TTL,
		ExpirationCap: witKey.NotAfter,
	})
	if err != nil {
		return "", err
	}

	token, err := ca.signWITSVID(witKey, claims)
	if err != nil {
		return "", fmt.Errorf("unable to sign JWT SVID: %w", err)
	}

	if err := ca.c.CredValidator.ValidateWorkloadWITSVID(token, params.SPIFFEID); err != nil {
		return "", err
	}

	return token, nil
}
```

1. `SignWorkloadJWTSVID` 取当前 JWT 签名密钥（`JWTKey()` 为 nil 时报错），构造 claims（SPIFFE ID、audience、TTL、`ExpirationCap: jwtKey.NotAfter`、includeJTI 等），调用 `signJWTSVID` 后再调用 `ValidateWorkloadJWTSVID` 做形态校验。
2. `SignWorkloadWITSVID` 取当前 WIT 密钥，要求传入的 `PublicKey.Algorithm` 非空（L407-410），构造 WIT claims（`ExpirationCap: witKey.NotAfter`）并签名，再调用 `ValidateWorkloadWITSVID`。
3. 两者都由签名密钥的 `NotAfter` 决定 Token 到期上限；JWT 与 WIT 的签名算法由公钥类型推导（`cryptoutil.JoseAlgFromPublicKey`）。
4. “JWT/WIT 功能是否禁用”由 API 层根据配置判断并返回 `Unimplemented`；`ca.go` 这里只处理密钥不可用与签发失败。

## 15. 底层签名：X.509 链、JWT 头与 WIT 头

原文件 `pkg/server/ca/ca.go` L443-514：

```go
func (ca *CA) signX509SVID(x509CA *X509CA, template *x509.Certificate) ([]*x509.Certificate, error) {
	x509SVID, err := x509util.CreateCertificate(template, x509CA.Certificate, template.PublicKey, x509CA.Signer)
	if err != nil {
		return nil, fmt.Errorf("failed to sign X509 SVID: %w", err)
	}
	telemetry_server.IncrServerCASignX509Counter(ca.c.Metrics)
	return makeCertChain(x509CA, x509SVID), nil
}

func (ca *CA) signJWTSVID(jwtKey *JWTKey, claims map[string]any) (string, error) {
	alg, err := cryptoutil.JoseAlgFromPublicKey(jwtKey.Signer.Public())
	if err != nil {
		return "", fmt.Errorf("failed to determine JWT key algorithm: %w", err)
	}

	jwtSigner, err := jose.NewSigner(
		jose.SigningKey{
			Algorithm: alg,
			Key: jose.JSONWebKey{
				Key:   cryptosigner.Opaque(jwtKey.Signer),
				KeyID: jwtKey.Kid,
			},
		},
		new(jose.SignerOptions).WithType("JWT"),
	)
	if err != nil {
		return "", fmt.Errorf("failed to configure JWT signer: %w", err)
	}

	signedToken, err := jwt.Signed(jwtSigner).Claims(claims).Serialize()
	if err != nil {
		return "", fmt.Errorf("failed to sign JWT SVID: %w", err)
	}

	return signedToken, nil
}

func (ca *CA) IsJWTSVIDsDisabled() bool {
	return ca.c.DisableJWTSVIDs
}

func (ca *CA) IsWITSVIDsDisabled() bool {
	return ca.c.DisableWITSVIDs
}

func (ca *CA) signWITSVID(witKey *WITKey, claims map[string]any) (string, error) {
	alg, err := cryptoutil.JoseAlgFromPublicKey(witKey.Signer.Public())
	if err != nil {
		return "", fmt.Errorf("failed to determine WIT key algorithm: %w", err)
	}

	jwtSigner, err := jose.NewSigner(
		jose.SigningKey{
			Algorithm: alg,
			Key: jose.JSONWebKey{
				Key:   cryptosigner.Opaque(witKey.Signer),
				KeyID: witKey.Kid,
			},
		},
		new(jose.SignerOptions).WithType("wit+jwt"),
	)
	if err != nil {
		return "", fmt.Errorf("failed to configure WIT signer: %w", err)
	}

	signedToken, err := jwt.Signed(jwtSigner).Claims(claims).Serialize()
	if err != nil {
		return "", fmt.Errorf("failed to sign WIT SVID: %w", err)
	}

	return signedToken, nil
}
```

1. `signX509SVID` 直接调用 `x509util.CreateCertificate(template, x509CA.Certificate, template.PublicKey, x509CA.Signer)`，递增签名计数后返回 `makeCertChain(x509CA, x509SVID)`；校验由各 `Sign*` 调用方在之后执行。
2. `signJWTSVID` 通过公钥推导 JOSE 算法，创建 JWT 并使用当前 `kid`，显式设置 header `typ=JWT`；claims 由调用方传入，签名密钥与算法必须匹配。
3. `signWITSVID` 结构类似，但设置 `typ=wit+jwt`，体现 WIT-SVID 与普通 JWT-SVID 的类型区分；检测可从 JWT header 的 `typ` 与 `kid` 区分。
4. `makeCertChain` 简单地把叶子追加在 `x509CA` 证书链前，不做链验证；链正确性由 `ValidateX509SVID`/`ValidateX509CA`（在调用方）与消费端验证负责。

## 16. MintX509SVID：CSR URI 约束、DNS 校验与 TTL 告警

原文件 `pkg/server/api/svid/v1/service.go` L87-171：

```go
func (s *Service) MintX509SVID(ctx context.Context, req *svidv1.MintX509SVIDRequest) (*svidv1.MintX509SVIDResponse, error) {
	log := rpccontext.Logger(ctx)
	rpccontext.AddRPCAuditFields(ctx, logrus.Fields{
		telemetry.Csr: api.HashByte(req.Csr),
		telemetry.TTL: req.Ttl,
	})

	if len(req.Csr) == 0 {
		return nil, commonapi.MakeErr(log, codes.InvalidArgument, "missing CSR", nil)
	}

	csr, err := x509.ParseCertificateRequest(req.Csr)
	if err != nil {
		return nil, commonapi.MakeErr(log, codes.InvalidArgument, "malformed CSR", err)
	}

	if err := csr.CheckSignature(); err != nil {
		return nil, commonapi.MakeErr(log, codes.InvalidArgument, "failed to verify CSR signature", err)
	}

	switch {
	case len(csr.URIs) == 0:
		return nil, commonapi.MakeErr(log, codes.InvalidArgument, "CSR URI SAN is required", nil)
	case len(csr.URIs) > 1:
		return nil, commonapi.MakeErr(log, codes.InvalidArgument, "only one URI SAN is expected", nil)
	}

	id, err := spiffeid.FromURI(csr.URIs[0])
	if err != nil {
		return nil, commonapi.MakeErr(log, codes.InvalidArgument, "CSR URI SAN is invalid", err)
	}

	if err := api.VerifyTrustDomainWorkloadID(s.td, id); err != nil {
		return nil, commonapi.MakeErr(log, codes.InvalidArgument, "CSR URI SAN is invalid", err)
	}

	dnsNames := make([]string, 0, len(csr.DNSNames))
	for _, dnsName := range csr.DNSNames {
		err := x509util.ValidateLabel(dnsName)
		if err != nil {
			return nil, commonapi.MakeErr(log, codes.InvalidArgument, "CSR DNS name is invalid", err)
		}
		dnsNames = append(dnsNames, dnsName)
	}

	if err := x509util.CheckForWildcardOverlap(dnsNames); err != nil {
		return nil, commonapi.MakeErr(log, codes.InvalidArgument, "CSR DNS name contains a wildcard that covers another non-wildcard name", err)
	}

	x509SVID, err := s.ca.SignWorkloadX509SVID(ctx, ca.WorkloadX509SVIDParams{
		SPIFFEID:  id,
		PublicKey: csr.PublicKey,
		TTL:       time.Duration(req.Ttl) * time.Second,
		DNSNames:  dnsNames,
		Subject:   csr.Subject,
	})
	if err != nil {
		return nil, commonapi.MakeErr(log, codes.Internal, "failed to sign X509-SVID", err)
	}

	commonX509SVIDLogFields := logrus.Fields{
		telemetry.SPIFFEID: id.String(),
		telemetry.DNSName:  strings.Join(csr.DNSNames, ","),
		telemetry.Subject:  csr.Subject,
	}
	ca.WarnOnIncompatibleTTL(log.WithFields(commonX509SVIDLogFields), s.caTTL, time.Duration(req.Ttl)*time.Second, telemetry.X509SVIDTTL)

	rpccontext.AddRPCAuditFields(ctx, logrus.Fields{
		telemetry.ExpiresAt: x509SVID[0].NotAfter.Format(time.RFC3339),
	})

	rpccontext.AuditRPCWithFields(ctx, commonX509SVIDLogFields)
	log.WithField(telemetry.Expiration, x509SVID[0].NotAfter.Format(time.RFC3339)).
		WithField(telemetry.SerialNumber, x509SVID[0].SerialNumber.String()).
		WithFields(commonX509SVIDLogFields).
		Debug("Signed X509 SVID")

	return &svidv1.MintX509SVIDResponse{
		Svid: &types.X509SVID{
			Id:        api.ProtoFromID(id),
			CertChain: x509util.RawCertsFromCertificates(x509SVID),
			ExpiresAt: x509SVID[0].NotAfter.Unix(),
		},
	}, nil
}
```

1. `MintX509SVID` 先写 `Csr` 哈希与 `TTL` 审计字段；CSR 为空、解析失败或 `CheckSignature` 失败均返回 `InvalidArgument`（L94-105）。
2. 要求 CSR 恰有一个 URI SAN（缺失或过多都拒绝），解析为 SPIFFE ID 后调用 `VerifyTrustDomainWorkloadID` 校验其属于本信任域的工作负载路径（L107-121）。
3. 对 CSR 的 DNS 名逐个调用 `x509util.ValidateLabel` 并做通配符重叠检查，再把 `DNSNames` 与 `Subject` 交给 `SignWorkloadX509SVID`；签发后调用 `WarnOnIncompatibleTTL(log, s.caTTL, 请求 TTL, X509SVIDTTL)` 告警，并记录 `SPIFFEID/DNSName/Subject/ExpiresAt` 审计字段与 Debug 日志。
4. 该 API 需要相应管理授权，CSR 在这里**必须**携带 URI SAN，与 Agent 节点证明路径“CSR 无 URI SAN”形成对比。
5. 注意 `WarnOnIncompatibleTTL` 只是告警，真正证书寿命由模板 TTL 与 CA 到期上限（`ExpirationCap`）共同截断；审计文本的最终格式由未归档中间件决定。

## 17. newX509SVID：按授权条目签发并逐条审计

原文件 `pkg/server/api/svid/v1/service.go` L280-350：

```go
func (s *Service) newX509SVID(ctx context.Context, param *svidv1.NewX509SVIDParams, entries map[string]api.ReadOnlyEntry) *svidv1.BatchNewX509SVIDResponse_Result {
	log := rpccontext.Logger(ctx)

	switch {
	case param.EntryId == "":
		return &svidv1.BatchNewX509SVIDResponse_Result{
			Status: commonapi.MakeStatus(log, codes.InvalidArgument, "missing entry ID", nil),
		}
	case len(param.Csr) == 0:
		return &svidv1.BatchNewX509SVIDResponse_Result{
			Status: commonapi.MakeStatus(log, codes.InvalidArgument, "missing CSR", nil),
		}
	}

	log = log.WithField(telemetry.RegistrationID, param.EntryId)

	entry, ok := entries[param.EntryId]
	if !ok {
		return &svidv1.BatchNewX509SVIDResponse_Result{
			Status: commonapi.MakeStatus(log, codes.NotFound, "entry not found or not authorized", nil),
		}
	}

	csr, err := x509.ParseCertificateRequest(param.Csr)
	if err != nil {
		return &svidv1.BatchNewX509SVIDResponse_Result{
			Status: commonapi.MakeStatus(log, codes.InvalidArgument, "malformed CSR", err),
		}
	}

	if err := csr.CheckSignature(); err != nil {
		return &svidv1.BatchNewX509SVIDResponse_Result{
			Status: commonapi.MakeStatus(log, codes.InvalidArgument, "invalid CSR signature", err),
		}
	}

	spiffeID, err := api.TrustDomainMemberIDFromProto(ctx, s.td, entry.GetSpiffeId())
	if err != nil {
		// This shouldn't be the case unless there is invalid data in the datastore
		return &svidv1.BatchNewX509SVIDResponse_Result{
			Status: commonapi.MakeStatus(log, codes.Internal, "entry has malformed SPIFFE ID", err),
		}
	}
	log = log.WithField(telemetry.SPIFFEID, spiffeID.String())

	x509Svid, err := s.ca.SignWorkloadX509SVID(ctx, ca.WorkloadX509SVIDParams{
		SPIFFEID:  spiffeID,
		PublicKey: csr.PublicKey,
		DNSNames:  entry.GetDnsNames(),
		TTL:       time.Duration(entry.GetX509SvidTtl()) * time.Second,
	})
	if err != nil {
		return &svidv1.BatchNewX509SVIDResponse_Result{
			Status: commonapi.MakeStatus(log, codes.Internal, "failed to sign X509-SVID", err),
		}
	}

	log.WithField(telemetry.Expiration, x509Svid[0].NotAfter.Format(time.RFC3339)).
		WithField(telemetry.SerialNumber, x509Svid[0].SerialNumber.String()).
		WithField(telemetry.RevisionNumber, entry.GetRevisionNumber()).
		Debug("Signed X509 SVID")

	return &svidv1.BatchNewX509SVIDResponse_Result{
		Svid: &types.X509SVID{
			Id:        entry.GetSpiffeId(),
			CertChain: x509util.RawCertsFromCertificates(x509Svid),
			ExpiresAt: x509Svid[0].NotAfter.Unix(),
		},
		Status: commonapi.OK(),
	}
}
```

1. `newX509SVID` 先要求 `EntryId` 与 `Csr` 非空，再在调用者授权条目集合 `entries` 中查目标条目；条目不存在或未授权时返回 `NotFound`（L296-301）。
2. 解析 CSR 并调用 `CheckSignature` 验证自签名（L303-314）。随后用 `TrustDomainMemberIDFromProto` 解析**条目**的 `SpiffeId`，不是读取 CSR 的 URI SAN；本函数中没有“CSR URI SAN 与条目 SPIFFE ID 一致”的检查。
3. 签发参数取条目的 `SpiffeId`、`X509SvidTtl`、`DnsNames` 以及 CSR 的 `PublicKey`（L325-330）；CSR 中的 URI SAN、Subject 等不会进入证书模板。
4. 签发后只写 Debug 日志（SPIFFE ID、Expiration、SerialNumber、RevisionNumber，L337-340），批量入口 `BatchNewX509SVID` 负责逐条写审计字段。
5. 与 `MintX509SVID` 对比：`MintX509SVID` 从 CSR URI SAN 取身份并校验为工作负载 ID，而 `BatchNewX509SVID` 从授权条目取身份、忽略 CSR URI SAN；两者都依赖调用者的管理授权，但输入信任点不同，这是检测与安全审查应关注的静态差异。

## 18. JWT-SVID 管理与签发入口

原文件 `pkg/server/api/svid/v1/service.go` L352-442：

```go
func (s *Service) mintJWTSVID(ctx context.Context, protoID *types.SPIFFEID, audience []string, ttl int32, includeJTI bool) (*types.JWTSVID, error) {
	log := rpccontext.Logger(ctx)

	id, err := api.TrustDomainWorkloadIDFromProto(ctx, s.td, protoID)
	if err != nil {
		return nil, commonapi.MakeErr(log, codes.InvalidArgument, "invalid SPIFFE ID", err)
	}

	log = log.WithField(telemetry.SPIFFEID, id.String())
	rpccontext.AddRPCAuditFields(ctx, logrus.Fields{
		telemetry.SPIFFEID: id,
	})

	if len(audience) == 0 {
		return nil, commonapi.MakeErr(log, codes.InvalidArgument, "at least one audience is required", nil)
	}

	token, err := s.ca.SignWorkloadJWTSVID(ctx, ca.WorkloadJWTSVIDParams{
		SPIFFEID:   id,
		TTL:        time.Duration(ttl) * time.Second,
		Audience:   audience,
		IncludeJTI: includeJTI,
	})
	if err != nil {
		return nil, commonapi.MakeErr(log, codes.Internal, "failed to sign JWT-SVID", err)
	}

	issuedAt, expiresAt, err := jwtsvid.GetTokenExpiry(token)
	if err != nil {
		return nil, commonapi.MakeErr(log, codes.Internal, "failed to get JWT-SVID expiry", err)
	}

	log.WithFields(logrus.Fields{
		telemetry.Audience:   audience,
		telemetry.Expiration: expiresAt.Format(time.RFC3339),
	}).Debug("Server CA successfully signed JWT SVID")

	return &types.JWTSVID{
		Token:     token,
		Id:        api.ProtoFromID(id),
		ExpiresAt: expiresAt.Unix(),
		IssuedAt:  issuedAt.Unix(),
	}, nil
}

func (s *Service) NewJWTSVID(ctx context.Context, req *svidv1.NewJWTSVIDRequest) (resp *svidv1.NewJWTSVIDResponse, err error) {
	log := rpccontext.Logger(ctx)
	rpccontext.AddRPCAuditFields(ctx, logrus.Fields{
		telemetry.RegistrationID: req.EntryId,
		telemetry.Audience:       strings.Join(req.Audience, ","),
	})

	if err := rpccontext.RateLimit(ctx, 1); err != nil {
		return nil, commonapi.MakeErr(log, status.Code(err), "rejecting request due to JWT signing request rate limiting", err)
	}

	if s.isJWTSVIDsDisabled() {
		return nil, commonapi.MakeErr(log, codes.Unimplemented, "JWT functionality is disabled", nil)
	}

	entries := map[string]struct{}{
		req.EntryId: {},
	}

	// Fetch authorized entries
	entriesMap, err := s.findEntries(ctx, log, entries)
	if err != nil {
		return nil, err
	}

	entry, ok := entriesMap[req.EntryId]
	if !ok {
		return nil, commonapi.MakeErr(log, codes.NotFound, "entry not found or not authorized", nil)
	}

	var includeJTI bool
	if attrs := entry.GetAdditionalAttributes(); attrs != nil {
		includeJTI = attrs.GetJwtSvidIncludeJti()
	}
	jwtsvid, err := s.mintJWTSVID(ctx, entry.GetSpiffeId(), req.Audience, entry.GetJwtSvidTtl(), includeJTI)
	if err != nil {
		return nil, err
	}
	rpccontext.AuditRPCWithFields(ctx, logrus.Fields{
		telemetry.TTL: entry.GetJwtSvidTtl(),
	})

	return &svidv1.NewJWTSVIDResponse{
		Svid: jwtsvid,
	}, nil
}
```

1. `mintJWTSVID` 先把 `protoID` 经 `TrustDomainWorkloadIDFromProto` 校验为信任域工作负载 ID（失败 `InvalidArgument`），并要求 `audience` 非空（L365-367），随后调用 `SignWorkloadJWTSVID`、用 `jwtsvid.GetTokenExpiry` 解析时间并返回 token、过期与签发时间（L369-394）；条目授权由上层完成。
2. `NewJWTSVID` 先按调用规模限流（L404），在 `isJWTSVIDsDisabled` 时返回未实现（L408）；查询调用者的授权条目（L417），若条目开启 `JwtSvidIncludeJti` 则把标志传入签发（L427-430）。
3. 成功后写审计（条目 ID、SPIFFE ID、audience、TTL、签发时间等）并返回响应；未授权条目映射为 `NotFound`，避免身份枚举。
4. 静态注意：JWT-SVID 的 `aud` 来自调用请求而非条目，条目只控制身份、TTL 与 JTI；因此“同一身份请求异常 audience”是审计/检测的重要维度。

## 19. mintWITSVID：PKIX 公钥与签名算法解析

原文件 `pkg/server/api/svid/v1/service.go` L499-545：

```go
func (s *Service) mintWITSVID(ctx context.Context, protoID *types.SPIFFEID, publicKeyDer []byte, signingAlgorithm string, ttl int32) (*types.WITSVID, error) {
	log := rpccontext.Logger(ctx)

	id, err := api.TrustDomainWorkloadIDFromProto(ctx, s.td, protoID)
	if err != nil {
		return nil, commonapi.MakeErr(log, codes.InvalidArgument, "invalid SPIFFE ID", err)
	}

	log = log.WithField(telemetry.SPIFFEID, id.String())

	publicKey, err := x509.ParsePKIXPublicKey(publicKeyDer)
	if err != nil {
		return nil, commonapi.MakeErr(log, codes.InvalidArgument, "invalid public key", err)
	}

	if err := ValidatePublicKeyAndSigningAlgorithm(publicKey, signingAlgorithm); err != nil {
		return nil, commonapi.MakeErr(log, codes.InvalidArgument, "invalid signing algorithm or key type", err)
	}

	token, err := s.ca.SignWorkloadWITSVID(ctx, ca.WorkloadWITSVIDParams{
		SPIFFEID: id,
		TTL:      time.Duration(ttl) * time.Second,
		PublicKey: jose.JSONWebKey{
			Algorithm: signingAlgorithm,
			Key:       publicKey,
		},
	})
	if err != nil {
		return nil, commonapi.MakeErr(log, codes.Internal, "failed to sign WIT-SVID", err)
	}

	issuedAt, expiresAt, err := jwtsvid.GetTokenExpiry(token)
	if err != nil {
		return nil, commonapi.MakeErr(log, codes.Internal, "failed to get WIT-SVID expiry", err)
	}

	log.WithFields(logrus.Fields{
		telemetry.Expiration: expiresAt.Format(time.RFC3339),
	}).Debug("Server CA successfully signed WIT-SVID")

	return &types.WITSVID{
		Token:     token,
		Id:        api.ProtoFromID(id),
		ExpiresAt: expiresAt.Unix(),
		IssuedAt:  issuedAt.Unix(),
	}, nil
}
```

1. `mintWITSVID` 先用 `TrustDomainWorkloadIDFromProto` 校验 SPIFFE ID（失败 `InvalidArgument`），再把 `publicKeyDer` 解析为 PKIX 公钥（失败 `InvalidArgument`）。
2. `ValidatePublicKeyAndSigningAlgorithm(publicKey, signingAlgorithm)` 拒绝不匹配的密钥类型或算法（L514-516）；随后调用 `SignWorkloadWITSVID`，传入 SPIFFE ID、TTL 与 `jose.JSONWebKey{Algorithm: signingAlgorithm, Key: publicKey}`。
3. 签发后用 `jwtsvid.GetTokenExpiry` 解析 `iat`/`exp`，返回 `WITSVID{Token, Id, ExpiresAt, IssuedAt}`；失败时将底层错误映射为 `Internal`。
4. 该函数不验证调用者是否实际持有对应私钥；WIT-SVID 的持有者证明由消费方完成。本例中函数只写 Debug 日志，未直接调用 `AddRPCAuditFields`，审计由上层 `BatchNewWITSVID` 调用方负责。

## 20. NewDownstreamX509CA：下游调用者授权、TTL 策略与缩短告警

原文件 `pkg/server/api/svid/v1/service.go` L626-680：

```go
func (s *Service) NewDownstreamX509CA(ctx context.Context, req *svidv1.NewDownstreamX509CARequest) (*svidv1.NewDownstreamX509CAResponse, error) {
	log := rpccontext.Logger(ctx)
	rpccontext.AddRPCAuditFields(ctx, logrus.Fields{
		telemetry.Csr:           api.HashByte(req.Csr),
		telemetry.TrustDomainID: s.td.IDString(),
	})

	if err := rpccontext.RateLimit(ctx, 1); err != nil {
		return nil, commonapi.MakeErr(log, status.Code(err), "rejecting request due to downstream CA signing rate limit", err)
	}

	downstreamEntries, isDownstream := rpccontext.CallerDownstreamEntries(ctx)
	if !isDownstream {
		return nil, commonapi.MakeErr(log, codes.Internal, "caller is not a downstream workload", nil)
	}

	entry := downstreamEntries[0]

	csr, err := parseAndCheckCSR(ctx, req.Csr)
	if err != nil {
		return nil, err
	}

	// Use the TTL offered by the downstream server (if any), unless we are
	// configured to use the legacy TTL.
	ttl := req.PreferredTtl
	if s.useLegacyDownstreamX509CATTL {
		// Legacy downstream TTL prefers the downstream workload entry
		// TTL (if any) and then the default workload TTL. We'll handle the
		// latter inside of the credbuilder package, which already has
		// knowledge of the default.
		ttl = entry.X509SvidTtl
	}

	requestedAt := s.clock.Now()
	x509CASvid, err := s.ca.SignDownstreamX509CA(ctx, ca.DownstreamX509CAParams{
		PublicKey: csr.PublicKey,
		TTL:       time.Duration(ttl) * time.Second,
	})
	if err != nil {
		return nil, commonapi.MakeErr(log, codes.Internal, "failed to sign downstream X.509 CA", err)
	}
	requestedTTL := time.Duration(ttl) * time.Second
	ca.WarnOnIncompatibleTTL(log.WithField(telemetry.SPIFFEID, x509CASvid[0].URIs[0].String()), s.caTTL, requestedTTL, "downstream_ca_ttl")
	if requestedTTL > 0 && x509CASvid[0].NotAfter.Add(time.Second).Before(requestedAt.Add(requestedTTL)) {
		log.WithFields(logrus.Fields{
			telemetry.Alert:        true,
			telemetry.AlertType:    telemetry.ShortenedLifetimeAlertType,
			telemetry.SPIFFEID:     x509CASvid[0].URIs[0].String(),
			telemetry.RequestedTTL: requestedTTL.Seconds(),
			telemetry.EffectiveTTL: x509CASvid[0].NotAfter.Sub(requestedAt).Seconds(),
			telemetry.Expiration:   x509CASvid[0].NotAfter.Format(time.RFC3339),
		}).Warn("Issued downstream X509 CA with a shorter lifetime than requested")
	}

```

1. `NewDownstreamX509CA` 要求调用者位于 `CallerDownstreamEntries`（L637-640），即对应注册条目带 `downstream` 标志且被调用者 SVID 认证；随后解析 CSR 并验签（L644）。
2. TTL 取值优先使用请求的 `PreferredTtl`；在 legacy 模式下退回调用者条目的 TTL（L649-658），使下游 CA 寿命可被调用方显式控制。
3. 调用 `SignDownstreamX509CA` 后，如果实际证书期限短于请求或低于预期，写 `shortened_lifetime` 告警（L668-679）并审计。
4. 下游 CA 权限极高（可签发本域身份），因此 `downstream` 条目标志、调用者身份与这里的检查构成管理面关键审计点。

## 21. Agent SVID 轮换：重证明与普通续期分支

原文件 `pkg/agent/svid/rotator.go` L223-345：

```go
func (r *rotator) rotateSVIDIfNeeded(ctx context.Context) (err error) {
	state, ok := r.state.Value().(State)
	if !ok {
		return fmt.Errorf("unexpected value type: %T", r.state.Value())
	}

	if r.c.RotationStrategy.ShouldRotateX509(r.clk.Now(), state.SVID[0]) || r.IsTainted() {
		if state.Reattestable {
			err = r.reattest(ctx)
		} else {
			err = r.rotateSVID(ctx)
		}

		if err == nil && r.hooks.rotationFinishedHook != nil {
			r.hooks.rotationFinishedHook()
		}
	}

	return err
}

// reattest goes through the full attestation process with the server and gets a new SVID.
func (r *rotator) reattest(ctx context.Context) (err error) {
	counter := telemetry_agent.StartReattestAgentCall(r.c.Metrics)
	defer counter.Done(&err)

	// Get the mtx before starting the reattestation
	// In this way, the client do not create new connections until the new SVID is received
	r.rotMtx.Lock()
	defer r.rotMtx.Unlock()
	r.c.Log.Debug("Reattesting node")

	bundle, err := r.getBundle()
	if err != nil {
		return err
	}

	key, err := r.generateKey(ctx)
	if err != nil {
		return err
	}

	csr, err := util.MakeCSRWithoutURISAN(key)
	if err != nil {
		return err
	}

	conn, err := r.serverConn(bundle)
	if err != nil {
		return err
	}
	defer conn.Close()

	stream := &node_attestor.ServerStream{Client: agentv1.NewAgentClient(conn), Csr: csr, Log: r.c.Log}
	if err := r.c.NodeAttestor.Attest(ctx, stream); err != nil {
		return err
	}
	r.c.Log.WithField(telemetry.SPIFFEID, stream.SVID[0].URIs[0].String()).Info("Successfully reattested node")

	s := State{
		SVID:         stream.SVID,
		Key:          key,
		Reattestable: stream.Reattestable,
	}

	r.state.Update(s)
	r.tainted = false

	// We must release the client because its underlying connection is tied to an
	// expired SVID, so next time the client is used, it will get a new connection with
	// the most up-to-date SVID.
	r.client.Release()

	return nil
}

// rotateSVID asks SPIRE's server for a new agent's SVID.
func (r *rotator) rotateSVID(ctx context.Context) (err error) {
	counter := telemetry_agent.StartRotateAgentSVIDCall(r.c.Metrics)
	defer counter.Done(&err)

	// Get the mtx before starting the rotation
	// In this way, the client do not create new connections until the new SVID is received
	r.rotMtx.Lock()
	defer r.rotMtx.Unlock()
	r.c.Log.Debug("Rotating agent SVID")

	key, err := r.generateKey(ctx)
	if err != nil {
		return err
	}

	csr, err := util.MakeCSRWithoutURISAN(key)
	if err != nil {
		return err
	}

	svid, err := r.client.RenewSVID(ctx, csr)
	if err != nil {
		return err
	}

	certs, err := x509.ParseCertificates(svid.CertChain)
	if err != nil {
		return err
	}
	r.c.Log.WithField(telemetry.SPIFFEID, certs[0].URIs[0].String()).Info("Successfully rotated agent SVID")

	s := State{
		SVID: certs,
		Key:  key,
	}

	r.state.Update(s)
	r.tainted = false

	// We must release the client because its underlying connection is tied to an
	// expired SVID, so next time the client is used, it will get a new connection with
	// the most up-to-date SVID.
	r.client.Release()

	return nil
}
```

1. `rotateSVIDIfNeeded` 按 `RotationStrategy.ShouldRotateX509` 或 SVID 标记 tainted 决定是否轮换；`Reattestable` 时进入 `reattest`，否则进入 `rotateSVID`。
2. `reattest` 先取得当前 bundle、生成新密钥与无 URI SAN 的 CSR（`MakeCSRWithoutURISAN` L265），通过 `NodeAttestor` 重新走一次 `ServerStream` 证明流程，成功后更新状态、保存 SVID 并释放旧 gRPC 连接（`client.Release`）。
3. `rotateSVID` 生成新密钥与 CSR（同样无 URI SAN，L315），调用 `client.RenewSVID` 并解析返回证书链，随后更新状态与释放连接。
4. 两条路径最终都替换本地 SVID 与私钥；若轮换失败且旧 SVID 到期，rotator 会打出 `svid_expired` 告警并退出（主文第 10 章）。检测上 `agent_identity` 告警与 Agent SVID 序列号变化是成对线索。
5. 该文件节选不含 `Reattest`/`NotifyTaintedAuthorities` 的完整实现，但本段清楚显示重证明与续期的入口条件。

## 22. Server SVID 轮换：半衰期、tainted 根与重新签发

原文件 `pkg/server/svid/rotator.go` L59-157：

```go
func (r *Rotator) Run(ctx context.Context) error {
	t := r.c.Clock.Ticker(r.c.Interval)
	defer t.Stop()

	bundleVerificationTicker := r.c.Clock.Ticker(defaultBundleVerificationTicker)
	defer bundleVerificationTicker.Stop()

	for {
		select {
		case <-ctx.Done():
			r.c.Log.Debug("Stopping SVID rotator")
			return nil
		case taintedAuthorities := <-r.c.ServerCA.TaintedAuthorities():
			isTainted := r.isX509AuthorityTainted(taintedAuthorities)
			if isTainted {
				r.triggerTaintedReceived(true)
				r.c.Log.Info("Server SVID signed using a tainted authority, forcing rotation of the Server SVID")
				r.isSVIDTainted = true
			}
		case <-t.C:
			if r.shouldRotate() {
				if err := r.rotateSVID(ctx); err != nil {
					r.c.Log.WithError(err).Error("Could not rotate server SVID")
				}
			}
		}
	}
}

// shouldRotate returns a boolean informing the caller of whether the
// SVID should be rotated.
func (r *Rotator) shouldRotate() bool {
	s := r.state.Value().(State)

	if len(s.SVID) == 0 {
		return true
	}

	return r.c.Clock.Now().After(certHalfLife(s.SVID[0])) ||
		r.isSVIDTainted
}

func (r *Rotator) isX509AuthorityTainted(taintedAuthorities []*x509.Certificate) bool {
	svid := r.State().SVID

	rootPool := x509.NewCertPool()
	for _, taintedKey := range taintedAuthorities {
		rootPool.AddCert(taintedKey)
	}

	intermediatePool := x509.NewCertPool()
	for _, intermediateCA := range svid[1:] {
		intermediatePool.AddCert(intermediateCA)
	}

	// Verify certificate chain, using tainted authority as root
	_, err := svid[0].Verify(x509.VerifyOptions{
		Intermediates: intermediatePool,
		Roots:         rootPool,
		CurrentTime:   r.c.Clock.Now(),
	})

	return err == nil
}

// rotateSVID cuts a new server SVID from the CA plugin and installs
// it on the endpoints struct. Also updates the CA certificates.
func (r *Rotator) rotateSVID(ctx context.Context) (err error) {
	counter := telemetry_server.StartRotateServerSVIDCall(r.c.Metrics)
	defer counter.Done(&err)
	r.c.Log.Debug("Rotating server SVID")

	signer, err := r.c.KeyType.GenerateSigner()
	if err != nil {
		return err
	}

	svid, err := r.c.ServerCA.SignServerX509SVID(ctx, ca.ServerX509SVIDParams{
		PublicKey: signer.Public(),
	})
	if err != nil {
		return err
	}

	r.c.Log.WithFields(logrus.Fields{
		telemetry.SPIFFEID:   svid[0].URIs[0].String(),
		telemetry.Expiration: svid[0].NotAfter.Format(time.RFC3339),
	}).Debug("Signed X509 SVID")

	r.state.Update(State{
		SVID: svid,
		Key:  signer,
	})
	// New SVID must not be tainted. Rotator is notified about tainted
	// authorities only when the intermediate is already rotated.
	r.isSVIDTainted = false

	return nil
}
```

1. `Run` 同时监听 CA tainted 通知与定时 ticker，收到 tainted 通知或定时器触发都检查 `shouldRotate`；出错则记录日志继续（不直接停止 Server）。
2. `shouldRotate` 在无 SVID、超过证书半衰期或 `isX509AuthorityTainted` 时返回真；`isX509AuthorityTainted`（L101-122）用当前 SVID 对 tainted 根做链验证，若受污染则促使轮换。
3. `rotateSVID` 生成新密钥并调用 `SignServerX509SVID`，成功后将新证书/密钥写回状态并清除 tainted 标志；签发失败则保留旧 SVID。
4. Server SVID 是管理 API 与 Agent/联邦端点的服务端身份，其轮换既主动（半衰期）又被动（taint）；检测上 Server 证书序列号变化频次与 `server` 自身日志可作侧证。

## 23. CA Journal：追加记录、状态更新与活动权威 ID

原文件 `pkg/server/ca/manager/journal.go` L58-123：

```go
func (j *Journal) AppendX509CA(ctx context.Context, slotID string, issuedAt time.Time, x509CA *ca.X509CA) error {
	j.mu.Lock()
	defer j.mu.Unlock()

	j.entries.X509CAs = append(j.entries.X509CAs, &journal.X509CAEntry{
		SlotId:              slotID,
		IssuedAt:            issuedAt.Unix(),
		NotAfter:            x509CA.NotAfter.Unix(),
		NotAfterIsEffective: true,
		Certificate:         x509CA.Certificate.Raw,
		UpstreamChain:       chainDER(x509CA.UpstreamChain),
		Status:              journal.Status_PREPARED,
		AuthorityId:         x509util.SubjectKeyIDToString(x509CA.Certificate.SubjectKeyId),
		UpstreamAuthorityId: x509util.SubjectKeyIDToString(x509CA.Certificate.AuthorityKeyId),
	})

	exceeded := len(j.entries.X509CAs) - journalCap
	if exceeded > 0 {
		j.entries.X509CAs = slices.Clone(j.entries.X509CAs[exceeded:])
	}

	return j.save(ctx)
}

// UpdateX509CAStatus updates a stored X509CA entry to have the given status,
// updating the CA journal.
func (j *Journal) UpdateX509CAStatus(ctx context.Context, authorityID string, status journal.Status) error {
	j.mu.Lock()
	defer j.mu.Unlock()

	var found bool
	for _, entry := range slices.Backward(j.entries.X509CAs) {
		if authorityID == entry.AuthorityId {
			found = true
			entry.Status = status
			if status == journal.Status_ACTIVE {
				j.activeX509AuthorityID = activeAuthorityID(entry)
			}
			break
		}
	}

	if !found {
		return fmt.Errorf("no journal entry found with authority ID %q", authorityID)
	}

	return j.save(ctx)
}

// activeAuthorityID returns the authority ID that identifies the CA journal of
// this server in the datastore. It is calculated from the public key of the CA
// certificate instead of taken from its subject key ID, since an upstream
// authority may have derived that one in a different way than findCAJournal
// does. If the certificate can't be parsed, the authority ID of the entry is
// used.
func activeAuthorityID(entry *journal.X509CAEntry) string {
	cert, err := x509.ParseCertificate(entry.Certificate)
	if err != nil {
		return entry.AuthorityId
	}
	subjectKeyID, err := x509util.GetSubjectKeyID(cert.PublicKey)
	if err != nil {
		return entry.AuthorityId
	}
	return x509util.SubjectKeyIDToString(subjectKeyID)
}
```

1. `AppendX509CA` 构造 `X509CAEntry` 记录 slot、签发时间、到期时间、证书 DER、上游链、SKID 与 AKID，追加到 journal 并在超过 `journalCap`（同文件 L21-25，值为 10）时从头部裁剪。
2. 状态初始为 `PREPARED`；`UpdateX509CAStatus` 从尾部向前按 `AuthorityId` 找到记录并更新状态，`ACTIVE` 时调用 `activeAuthorityID` 把 `activeX509AuthorityID` 设置为按证书公钥重新计算的 SKID。
3. 注释说明重新计算 SKID 是为了兼容上游可能用不同方式派生 SKID 的情况（L113-123）；这意味着 journal 中的 AuthorityId 与证书 SubjectKeyId 可能并非总一致，定位权威须以计算值为准。
4. journal 记录是重启恢复与轮换状态判断的依据；持久化细节在 `saveInDatastore`/`findCAJournal`（未在本节选），但 journal 上限 10 已决定历史记录不会无限增长。

## 24. 槽位阈值：准备、激活与空槽判断

原文件 `pkg/server/ca/manager/slot.go` L716-768：

```go
func preparationThreshold(issuedAt, notAfter time.Time) time.Time {
	lifetime := notAfter.Sub(issuedAt)
	threshold := min(lifetime/preparationThresholdDivisor, preparationThresholdCap)
	return notAfter.Add(-threshold)
}

func keyActivationThreshold(issuedAt, notAfter time.Time) time.Time {
	lifetime := notAfter.Sub(issuedAt)
	threshold := ca.MaxSVIDTTLForCATTL(lifetime)
	return notAfter.Add(-threshold)
}

type x509CASlot struct {
	id                  string
	issuedAt            time.Time
	x509CA              *ca.X509CA
	status              journal.Status
	authorityID         string
	publicKey           crypto.PublicKey
	notAfter            time.Time
	upstreamAuthorityID string
}

func newX509CASlot(id string) *x509CASlot {
	return &x509CASlot{
		id: id,
	}
}

func (s *x509CASlot) UpstreamAuthorityID() string {
	return s.upstreamAuthorityID
}

func (s *x509CASlot) KmKeyID() string {
	return x509CAKmKeyID(s.id)
}

func (s *x509CASlot) IsEmpty() bool {
	return s.x509CA == nil || s.status == journal.Status_OLD
}

func (s *x509CASlot) Reset() {
	s.x509CA = nil
	s.status = journal.Status_OLD
}

func (s *x509CASlot) ShouldPrepareNext(now time.Time) bool {
	return s.x509CA != nil && now.After(preparationThreshold(s.issuedAt, s.expiration()))
}

func (s *x509CASlot) ShouldActivateNext(now time.Time) bool {
	return s.x509CA != nil && now.After(keyActivationThreshold(s.issuedAt, s.expiration()))
}
```

1. `preparationThreshold(issuedAt, notAfter)` 计算 `notAfter - min(lifetime/2, 30d)`：寿命不超过 60 天时阈值是中点，超过 60 天时是到期前 30 天；这与文档只描述“1/6、7 天激活口径”形成静态差异（见主文第 14 章）。
2. `keyActivationThreshold` 调用 `ca.MaxSVIDTTLForCATTL(lifetime)`（该函数在未归档的 `ca/lifetime` 包），因此激活阈值的精确公式无法仅凭归档确认；`ShouldPrepareNext` 比较当前时间与准备阈值，`ShouldActivateNext` 比较激活阈值。
3. `IsEmpty`/`Reset` 等辅助函数判断槽位是否有权威并清空槽位字段；`Reset` 的具体清空范围由结构定义决定，本节选只展示调用。
4. 对检测而言，CA 准备/激活失败或频次异常反映在 `ca/manager` 的日志与 datastore CA Journal 行中，但归档不含运行日志格式与 SQL 表。

## 25. 轮换器：rotateX509CA 的准备、激活与重试退避

原文件 `pkg/server/ca/rotator/rotator.go` L227-283：

```go
func (r *Rotator) rotateX509CA(ctx context.Context) error {
	now := r.c.Clock.Now()

	currentX509CA := r.c.Manager.GetCurrentX509CASlot()
	// if there is no current keypair set, generate one
	if currentX509CA.IsEmpty() {
		if err := r.c.Manager.PrepareX509CA(ctx); err != nil {
			return err
		}
		r.c.Manager.ActivateX509CA(ctx)
	}
	if !r.x509CARenewalFor.Equal(currentX509CA.NotAfter()) {
		r.x509CARenewalFor = currentX509CA.NotAfter()
		r.x509CARenewalRetryDelay = 0
		r.x509CARenewalRetryAt = time.Time{}
	}

	// if there is no next keypair set and the current is within the
	// preparation threshold, generate one.
	if r.c.Manager.GetNextX509CASlot().IsEmpty() && currentX509CA.ShouldPrepareNext(now) {
		if err := r.c.Manager.PrepareX509CA(ctx); err != nil {
			return err
		}
	}

	if currentX509CA.ShouldActivateNext(now) {
		nextX509CA := r.c.Manager.GetNextX509CASlot()
		if nextX509CA.NotAfter().After(currentX509CA.NotAfter()) {
			r.x509CARenewalFor = nextX509CA.NotAfter()
			r.x509CARenewalRetryDelay = 0
			r.x509CARenewalRetryAt = time.Time{}
			return r.c.Manager.RotateX509CA(ctx)
		}

		if now.Before(r.x509CARenewalRetryAt) {
			return nil
		}

		if err := r.c.Manager.PrepareX509CA(ctx); err != nil {
			return err
		}
		nextX509CA = r.c.Manager.GetNextX509CASlot()
		if nextX509CA.NotAfter().After(currentX509CA.NotAfter()) {
			r.x509CARenewalFor = nextX509CA.NotAfter()
			r.x509CARenewalRetryDelay = 0
			r.x509CARenewalRetryAt = time.Time{}
			return r.c.Manager.RotateX509CA(ctx)
		}

		if r.x509CARenewalRetryDelay == 0 {
			r.x509CARenewalRetryDelay = x509CARenewalRetryDelay(now, currentX509CA.NotAfter())
		}
		r.x509CARenewalRetryAt = now.Add(r.x509CARenewalRetryDelay)
	}

	return nil
}
```

1. `rotateX509CA` 在当前 X.509 槽为空时执行准备并激活；若当前 CA 达到准备阈值且下一槽为空，则准备下一个 CA。
2. 当前 CA 达到激活阈值时，只有 `next.NotAfter > current.NotAfter` 才调用 `RotateX509CA` 切换到下一槽；否则先检查 `x509CARenewalRetryAt` 是否未来以跳过重复准备，到期后重新 `PrepareX509CA` 并再次比较，若仍不满足则以 `x509CARenewalRetryDelay(now, current.NotAfter)` 设置下次重试时间。
3. 这一系列条件避免切换到更短寿命的 CA 或在上游不可用时反复疯狂重试；但 `ShouldActivateNext` 的实际计算来自未归档的 `MaxSVIDTTLForCATTL`。
4. 轮换失败会累计到 `rotate` 的失败计数并影响是否继续轮换 JWT/WIT 密钥（主文第 7 章）；日志是主要外部观测手段。

## 26. CSR 校验：ParseAndValidateCSR 与单 URI SAN

原文件 `pkg/common/x509svid/csr.go` L11-40：

```go
func ParseAndValidateCSR(csrDER []byte, td spiffeid.TrustDomain) (csr *x509.CertificateRequest, err error) {
	csr, err = x509.ParseCertificateRequest(csrDER)
	if err != nil {
		return nil, fmt.Errorf("unable to parse CSR: %w", err)
	}

	if err := ValidateCSR(csr, td); err != nil {
		return nil, err
	}

	return csr, nil
}

func ValidateCSR(csr *x509.CertificateRequest, td spiffeid.TrustDomain) error {
	if err := csr.CheckSignature(); err != nil {
		return fmt.Errorf("CSR signature check failed: %w", err)
	}

	if len(csr.URIs) != 1 {
		return errors.New("CSR must have exactly one URI SAN")
	}

	id, err := spiffeid.FromURI(csr.URIs[0])
	if err != nil {
		return fmt.Errorf("CSR with SPIFFE ID %q is invalid: %w", csr.URIs[0], err)
	}
	if id != td.ID() {
		return fmt.Errorf("CSR with SPIFFE ID %q is invalid: must use the trust domain ID for trust domain %q", id, td)
	}
	return nil
```

1. `ParseAndValidateCSR` 解析 DER CSR，调用 `CheckSignature` 验证 CSR 自签名，再要求 URI SAN 数量恰为 1。
2. CSR 的唯一 URI 必须能解析为 SPIFFE ID，且其信任域等于传入的 `td`；否则返回明确错误（`invalid or missing URI SAN`、`URI SAN ... is not a member of trust domain ...`）。
3. 这比 `agent/v1` 的 `signSvid` 多了一层 URI SAN 检查，因此适用于需要 CSR 自带身份的场景（例如上游 CA CSR、管理面工作负载 CSR）；Agent 节点证明路径则不允许 CSR 预置身份。
4. 该辅助函数不校验 DNSNames 或公钥算法；调用方需额外校验（如 `x509util/dns.go`）。

## 27. DNS 标签与通配符重叠校验

原文件 `pkg/common/x509util/dns.go` L24-112：

```go
func ValidateLabel(domain string) error {
	if !utf8string.NewString(domain).IsASCII() {
		return ErrNameMustBeASCII
	}

	starCount := strings.Count(domain, "*")
	if starCount <= 0 {
		return validNonwildcardLabel(domain)
	}

	if starCount > 1 {
		return ErrTooManyWildcards
	}

	domain, hadPrefix := strings.CutPrefix(domain, "*.")

	if !hadPrefix {
		return ErrWildcardMustBeFirstLabel
	}

	return validNonwildcardLabel(domain)
}

func validNonwildcardLabel(domain string) error {
	domain = strings.TrimSpace(domain)
	if domain == "" {
		return ErrEmptyDomain
	}

	if strings.HasSuffix(domain, ".") {
		return ErrDomainEndsWithDot
	}

	if strings.HasPrefix(domain, "*.") {
		return errNoWildcardAllowed
	}

	// DNS names are case insensitive (RFC 4343), IDNA validation is not.
	domain = strings.ToLower(domain)

	// STD3 rules would reject characters that are common in practice, e.g.
	// underscores.
	profile := idna.New(
		idna.StrictDomainName(false),
		idna.ValidateLabels(true),
		idna.VerifyDNSLength(true),
		idna.CheckJoiners(true),
		idna.BidiRule(),
		idna.CheckHyphens(true),
	)

	checked, err := profile.ToASCII(domain)
	if err != nil {
		return errors.Join(ErrIDNAError, err)
	}

	// Defensive check.
	if domain != checked {
		return fmt.Errorf("input domain name %q does not match idna output %q: %w", domain, checked, ErrLabelMismatchAfterIDNA)
	}

	return nil
}

func CheckForWildcardOverlap(names []string) error {
	nm := map[string]struct{}{}

	// DNS names are case insensitive (RFC 4343), compare them folded.
	for _, name := range names {
		nm[strings.ToLower(name)] = struct{}{}
	}

	for _, name := range names {
		folded := strings.ToLower(name)

		// While we're checking, we don't need to care about wildcards
		if strings.HasPrefix(folded, "*") {
			continue
		}

		// Let's split this non-wildcard DNS name into its corresponding labels
		labels := strings.Split(folded, ".")
		labels[0] = "*" // Let's now replace the first label with a wildcard
		if _, ok := nm[strings.Join(labels, ".")]; ok {
			return fmt.Errorf("name %q overlaps with an existing wildcard name in the list: %w", name, ErrWildcardOverlap)
		}
	}

	return nil
```

1. `ValidateLabel` 检查 DNS 标签的 ASCII 约束、长度与非空；`ValidateDNSName` 对域名按标签拆分校验，并检查通配符规则。
2. 通配符必须是完整的首标签 `*`（即 `*.example.com` 形式），拒绝 `*` 出现在部分标签或非首标签；同时拒绝通配符重叠（一个通配符能覆盖另一个通配符名的情况）。
3. 这些校验用于 CSR/条目 DNSNames，避免过于宽泛或冲突的 SAN；检测上证书 SAN 中若出现非法通配符形态，应由校验器拦截而不会签发。
4. 本文件只做静态字符串规则校验，不解析国际化域名或真实的 DNS 解析；其拒绝路径依赖调用方正确接入。
