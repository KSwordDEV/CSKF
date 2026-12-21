# 注释 01：身份模型、Schema 扩展、凭证存储与管理 API

本注释静态阅读固定提交中的身份实体与凭证存储主线：`Identity` 如何承载状态、特征、地址与凭证映射；`Credentials` 如何以类型、标识符与 JSON `config` 保存密码哈希、TOTP 密钥、WebAuthn 凭据与 OIDC 令牌；identity schema 校验器如何通过扩展在验证特征的同时生成凭证标识符与可验证地址；身份管理器如何在创建、更新与删除路径上处理唯一冲突、受保护字段和管理端导入。管理 API 的创建、JSON Patch、删除与凭证删除分支，以及 SQL 持久层的批量创建和硬删除语句也一并覆盖。

固定上游：

- `ory/kratos`，标签 `v26.2.0`，提交 `9d7085948039ffb8960160d4979f71527b5cf4d5`，许可 Apache-2.0，取得日期 2026-12-21。

原文件（路径相对仓库根，原文在 [`../上游原文/Kratos-v26.2.0/`](../上游原文/Kratos-v26.2.0/LICENSE) 下同名位置）：

- `identity/identity.go`
- `identity/credentials.go`
- `identity/credentials_password.go`
- `identity/credentials_code.go`
- `identity/credentials_oidc.go`
- `identity/credentials_totp.go`
- `identity/credentials_webauthn.go`
- `identity/credentials_lookup.go`
- `identity/manager.go`
- `identity/handler.go`
- `identity/handler_import.go`
- `identity/extension_credentials.go`
- `identity/extension_verification.go`
- `schema/schema.go`
- `schema/validator.go`
- `persistence/sql/identity/persister_identity.go`

对应主文章节：第 2 章（身份模型、identity schema 与凭证类型）、第 3 章（凭证存储、管理 API、补丁/导入/删除与 SQL 持久层）、第 13 章（失败模式、默认配置与检测盲区）。

说明：代码块为上游原文节选，未改动代码字符；中文说明写在代码块后的条目里。行号均指固定提交中的原文件行号，不是本文件的页内行号。所有判断来自静态阅读，未安装、启动或执行 Kratos、数据库、SMTP、Go 工具链或任何脚本。

---

## 1. 身份实体：状态、特征、地址与元数据

原文件 `identity/identity.go` L52-142：

```go
type Identity struct {
	// ID is the identity's unique identifier.
	//
	// The Identity ID can not be changed and can not be chosen. This ensures future
	// compatibility and optimization for distributed stores such as CockroachDB.
	//
	// required: true
	ID uuid.UUID `json:"id" faker:"-" db:"id"`

	// ExternalID is an optional external ID of the identity. This is used to link
	// the identity to an external system. If set, the external ID must be unique
	// across all identities.
	//
	// required: false
	ExternalID sqlxx.NullString `json:"external_id,omitempty" faker:"-" db:"external_id"`

	// Credentials represents all credentials that can be used for authenticating this identity.
	Credentials map[CredentialsType]Credentials `json:"credentials,omitempty" faker:"-" db:"-"`

	// InternalAvailableAAL defines the maximum available AAL for this identity.
	//
	// - If the user has at least one two-factor authentication method configured, the AAL will be 2.
	// - If the user has only a password configured, the AAL will be 1.
	//
	// This field is AAL2 as soon as a second factor credential is found. A first factor is not required for this
	// field to return `aal2`.
	//
	// This field is primarily used to determine whether the user needs to upgrade to AAL2 without having to check
	// all the credentials in the database. Use with caution!
	InternalAvailableAAL NullableAuthenticatorAssuranceLevel `json:"-" faker:"-" db:"available_aal"`

	// // IdentifierCredentials contains the access and refresh token for oidc identifier
	// IdentifierCredentials []IdentifierCredential `json:"identifier_credentials,omitempty" faker:"-" db:"-"`

	// SchemaID is the ID of the JSON Schema to be used for validating the identity's traits.
	//
	// required: true
	SchemaID string `json:"schema_id" faker:"-" db:"schema_id"`

	// SchemaURL is the URL of the endpoint where the identity's traits schema can be fetched from.
	//
	// format: url
	// required: true
	SchemaURL string `json:"schema_url" faker:"-" db:"-"`

	// State is the identity's state.
	//
	// This value has currently no effect.
	State State `json:"state" faker:"-" db:"state"`

	// StateChangedAt contains the last time when the identity's state changed.
	StateChangedAt *sqlxx.NullTime `json:"state_changed_at,omitempty" faker:"-" db:"state_changed_at"`

	// Traits represent an identity's traits. The identity is able to create, modify, and delete traits
	// in a self-service manner. The input will always be validated against the JSON Schema defined
	// in `schema_url`.
	//
	// required: true
	Traits Traits `json:"traits" faker:"-" db:"traits"`

	// VerifiableAddresses contains all the addresses that can be verified by the user.
	//
	// Extensions:
	// ---
	// x-omitempty: true
	// ---
	VerifiableAddresses []VerifiableAddress `json:"verifiable_addresses,omitempty" faker:"-" has_many:"identity_verifiable_addresses" fk_id:"identity_id" order_by:"id asc"`

	// RecoveryAddresses contains all the addresses that can be used to recover an identity.
	//
	// Extensions:
	// ---
	// x-omitempty: true
	// ---
	RecoveryAddresses []RecoveryAddress `json:"recovery_addresses,omitempty" faker:"-" has_many:"identity_recovery_addresses" fk_id:"identity_id" order_by:"id asc"`

	// Store metadata about the identity which the identity itself can see when calling for example the
	// session endpoint. Do not store sensitive information (e.g. credit score) about the identity in this field.
	MetadataPublic sqlxx.NullJSONRawMessage `json:"metadata_public" faker:"-" db:"metadata_public"`

	// Store metadata about the user which is only accessible through admin APIs such as `GET /admin/identities/<id>`.
	MetadataAdmin sqlxx.NullJSONRawMessage `json:"metadata_admin,omitempty" faker:"-" db:"metadata_admin"`

	// CreatedAt is a helper struct field for gobuffalo.pop.
	CreatedAt time.Time `json:"created_at" db:"created_at"`

	// UpdatedAt is a helper struct field for gobuffalo.pop.
	UpdatedAt      time.Time     `json:"updated_at" db:"updated_at"`
	NID            uuid.UUID     `json:"-"  faker:"-" db:"nid"`
	OrganizationID uuid.NullUUID `json:"organization_id,omitempty"  faker:"-" db:"organization_id"`
}
```

- `Identity` 的主键 `ID` 在注释中明确不可更改、不可由调用方指定（L53-59）；`ExternalID` 是可选外部系统标识，设置后要求全局唯一（L61-66）。
- `Credentials` 是以 `CredentialsType` 为键的映射（L68-69），因此一个身份可以同时持有 password、oidc、totp、webauthn 等多种凭证，而不是单一“密码字段”。
- `InternalAvailableAAL` 映射到数据库列 `available_aal`（L71-81），由身份校验/刷新逻辑根据已配置凭证计算，供会话升级 AAL 时快速判断，避免每次遍历全部凭证。
- `SchemaID` 与 `SchemaURL` 分离（L86-95）：前者是配置里的 schema 标识，后者在持久化或读取时注入。
- `State` 的注释写着“This value has currently no effect.”（L97-100），但后续静态阅读可见该字段并非完全无效果：`Identity.IsActive()` 与 Session 管理在多处读取它。这里应把它当作上游注释与实际运行路径存在偏差的例子，而不能仅凭注释判定状态字段无效。
- `StateChangedAt` 记录状态变更时间（L102-103）；`Traits` 为用户可自服务的 JSON 特征（L105-110）；`VerifiableAddresses` 与 `RecoveryAddresses` 分别通过 `has_many` 关联到 `identity_verifiable_addresses` 与 `identity_recovery_addresses`（L112-126）。
- `MetadataPublic` 会出现在 `/sessions/whoami` 等身份可见响应里，注释明确警告不要放入敏感信息（L128-130）；`MetadataAdmin` 只在管理 API 返回（L132-133）。这两个字段的读取边界在管理端与自服务端响应包装上有重要区别。
- `OrganizationID` 在 L141 存在，用于多组织场景；`NID` 为网络 ID，用于多租户/数据隔离查询条件（本专题只分析单网络语义）。

原文件 `identity/identity.go` L192-227：

```go
func (i *Identity) IsActive() bool {
	return i.State == StateActive
}

func (i *Identity) SetCredentials(t CredentialsType, c Credentials) {
	if i.Credentials == nil {
		i.Credentials = make(map[CredentialsType]Credentials)
	}

	c.Type = t
	c.IdentityID = i.ID
	i.Credentials[t] = c
}

func (i *Identity) SetCredentialsWithConfig(t CredentialsType, c Credentials, conf any) (err error) {
	if i.Credentials == nil {
		i.Credentials = make(map[CredentialsType]Credentials)
	}

	c.Config, err = json.Marshal(conf)
	if err != nil {
		return errors.WithStack(herodot.ErrInternalServerError.WithReasonf("Unable to encode %s credentials to JSON: %s", t, err))
	}

	c.Type = t
	i.Credentials[t] = c
	return nil
}

func (i *Identity) DeleteCredentialsType(t CredentialsType) {
	if i.Credentials == nil {
		return
	}

	delete(i.Credentials, t)
}
```

- `IsActive()` 只在 `i.State == StateActive` 时为真（L192-194）。结合后文 `session.ManagerHTTP.ActivateSession` 与 `Session.IsActive`，`inactive` 身份既不能新建活动会话，也会使既有会话在鉴权判断中失效。
- `SetCredentials` 写入时会把 `c.Type` 强制设为 map 键，并把 `c.IdentityID` 设为当前身份 ID（L196-204）；`SetCredentialsWithConfig` 额外把配置结构序列化为 JSON（L206-219）。这种“类型与 map 键必须一致”的约束降低了错放凭证类型的风险，但不会验证 `Config` 内容本身。
- `DeleteCredentialsType` 只是从内存 map 删除（L221-227）；是否落库取决于调用方随后是否 `Update`，例如管理端删除凭证后使用 `ManagerAllowWriteProtectedTraits` 调 `IdentityManager().Update`（见第 5 节）。
- `GetCredentialsOr` 在 map 无对应类型时返回调用方提供的回退对象（L229-235），schema 扩展用它生成默认结构。

## 2. 凭证类型、AAL 与凭证结构

原文件 `identity/credentials.go` L36-97：

```go
const (
	NoAuthenticatorAssuranceLevel AuthenticatorAssuranceLevel = "aal0"
	AuthenticatorAssuranceLevel1  AuthenticatorAssuranceLevel = "aal1"
	AuthenticatorAssuranceLevel2  AuthenticatorAssuranceLevel = "aal2"
)

type NullableAuthenticatorAssuranceLevel struct {
	sql.NullString
}

// NewNullableAuthenticatorAssuranceLevel returns a new NullableAuthenticatorAssuranceLevel
func NewNullableAuthenticatorAssuranceLevel(aal AuthenticatorAssuranceLevel) NullableAuthenticatorAssuranceLevel {
	switch aal {
	case NoAuthenticatorAssuranceLevel:
		fallthrough
	case AuthenticatorAssuranceLevel1:
		fallthrough
	case AuthenticatorAssuranceLevel2:
		return NullableAuthenticatorAssuranceLevel{sql.NullString{
			String: string(aal),
			Valid:  true,
		}}
	default:
		return NullableAuthenticatorAssuranceLevel{sql.NullString{}}
	}
}

// ToAAL returns the AuthenticatorAssuranceLevel value of the given NullableAuthenticatorAssuranceLevel.
func (n NullableAuthenticatorAssuranceLevel) ToAAL() (AuthenticatorAssuranceLevel, bool) {
	if !n.Valid {
		return "", false
	}
	switch n.String {
	case string(NoAuthenticatorAssuranceLevel):
		return NoAuthenticatorAssuranceLevel, true
	case string(AuthenticatorAssuranceLevel1):
		return AuthenticatorAssuranceLevel1, true
	case string(AuthenticatorAssuranceLevel2):
		return AuthenticatorAssuranceLevel2, true
	default:
		return "", false
	}
}

// CredentialsType  represents several different credential types, like password credentials, passwordless credentials,
// and so on.
//
// swagger:enum CredentialsType
type CredentialsType string

// Please make sure to add all of these values to the test that ensures they are created during migration
const (
	CredentialsTypePassword CredentialsType = "password"
	CredentialsTypeOIDC     CredentialsType = "oidc"
	CredentialsTypeTOTP     CredentialsType = "totp"
	CredentialsTypeLookup   CredentialsType = "lookup_secret"
	CredentialsTypeWebAuthn CredentialsType = "webauthn"
	CredentialsTypeCodeAuth CredentialsType = "code"
	CredentialsTypePasskey  CredentialsType = "passkey"
	CredentialsTypeProfile  CredentialsType = "profile"
	CredentialsTypeSAML     CredentialsType = "saml"
)
```

- AAL 常量只有 `aal0`、`aal1`、`aal2` 三档（L36-40）；`aal1` 代表单一认证因素，`aal2` 代表多因素，`aal0` 在会话 AAL 推导中表示无认证方法。
- `CredentialsType` 枚举列出九种：`password`、`oidc`、`totp`、`lookup_secret`、`webauthn`、`code`、`passkey`、`profile`、`saml`（L87-97）。其中 `profile` 不是认证方式而是管理资料特征用的伪凭证类型；`code` 既可作 passwordless 登录也可作 MFA，取决于配置；`saml` 在本版本已出现在凭证枚举与导入路径中，但自服务登录策略的完整实现不在本专题归档范围。
- 文件头部注释提示新增枚举值时必须同步迁移测试（L86），说明凭证类型不仅是内存枚举，还映射到数据库中的 `identity_credential_types` 表。

原文件 `identity/credentials.go` L160-213：

```go
// Credentials represents a specific credential type
//
// swagger:model identityCredentials
type Credentials struct {
	ID uuid.UUID `json:"-" db:"id"`

	// Type discriminates between different types of credentials.
	Type                     CredentialsType `json:"type" db:"-"`
	IdentityCredentialTypeID uuid.UUID       `json:"-" db:"identity_credential_type_id"`

	// Identifiers represent a list of unique identifiers this credential type matches.
	Identifiers []string `json:"identifiers" db:"-"`

	// Config contains the concrete credential payload. This might contain the bcrypt-hashed password, the email
	// for passwordless authentication or access_token and refresh tokens from OpenID Connect flows.
	Config sqlxx.JSONRawMessage `json:"config,omitempty" db:"config"`

	// Version refers to the version of the credential. Useful when changing the config schema.
	Version int `json:"version" db:"version"`

	IdentityID uuid.UUID `json:"-" faker:"-" db:"identity_id"`

	// CreatedAt is a helper struct field for gobuffalo.pop.
	CreatedAt time.Time `json:"created_at" db:"created_at"`

	// UpdatedAt is a helper struct field for gobuffalo.pop.
	UpdatedAt time.Time `json:"updated_at" db:"updated_at"`
	NID       uuid.UUID `json:"-"  faker:"-" db:"nid"`
}

func (c Credentials) TableName(context.Context) string {
	return "identity_credentials"
}

func (c Credentials) GetID() uuid.UUID {
	return c.ID
}

// Signature returns a unique string signature for the credential.
func (c Credentials) Signature() string {
	sortedIdentifiers := slices.Clone(c.Identifiers)
	slices.Sort(sortedIdentifiers)
	identifiersStr := strings.Join(sortedIdentifiers, ",")

	// Normalize JSON config to remove whitespace and key ordering differences
	var normalizedConfig any
	if len(c.Config) > 0 {
		if err := json.Unmarshal(c.Config, &normalizedConfig); err != nil {
			// there is not much we can do when unmarshal fails except use the raw value
			normalizedConfig = c.Config
		}
	}
	return fmt.Sprintf("%v|%v|%d|%+v|%v|%v", c.Type, identifiersStr, c.Version, normalizedConfig, c.IdentityID, c.NID)
}
```

- `Credentials` 的持久化字段包括 `ID`、`IdentityCredentialTypeID`、`Config`（`sqlxx.JSONRawMessage`）、`Version`、`IdentityID`、`NID` 与时间戳（L163-188）；`Identifiers` 与 `Type` 标为 `db:"-"`，说明标识符单独存入 `identity_credential_identifiers` 表、类型通过类型表关联，而不是把搜索键和整块 JSON 一起放在主表里。
- `Config` 注释直接说明其内容可能是 bcrypt 哈希后的密码、passwordless 邮箱或 OpenID Connect 的访问/刷新令牌（L173-175）。这决定了数据库读权、备份与日志脱敏的敏感级别：该列并非只存不可逆哈希，也存 TOTP 共享密钥、OIDC 令牌与查找恢复码。
- `Signature()`（L198-213）把类型、排序后的标识符、版本、规范化 JSON 配置、身份 ID 与 NID 拼成字符串，用于识别凭证内容变化或比较差异；它不是密码学校验，不应被用于判断密码是否相同——密码比较在 `hash.Compare` 与 `isNewPasswordSameAsOld` 中完成。
- `CredentialsEqual`（L255-293，正文引用）通过 `jsondiff.CompareJSON` 比较 `Config`，并把 `Identifiers` 转成集合比较，供身份管理器判断非特权更新是否改动了凭证。

## 3. identity schema 校验与凭证/地址扩展

原文件 `schema/schema.go` L68-100：

```go
type IdentitySchemaList interface {
	GetByID(id string) (*Schema, error)
	Total() int
	List(page, perPage int) Schemas
}

func (s Schemas) GetByID(id string) (*Schema, error) {
	id = cmp.Or(id, config.DefaultIdentityTraitsSchemaID)

	if ss, ok := s.findSchemaByID(id); ok {
		return ss, nil
	}

	if decodedID, ok := TryDecodeID(id); ok {
		if ss, ok := s.findSchemaByID(decodedID); ok {
			return ss, nil
		}
	}
	return nil, errors.WithStack(herodot.ErrBadRequest.WithReasonf("Unable to find JSON Schema ID: %s", id))
}

func (s Schemas) Total() int {
	return len(s)
}

func (s Schemas) List(page, perPage int) Schemas {
	if page < 0 {
		page = 0
	}
	if perPage < 1 {
		perPage = 1
	}
	start, end := pagination.Index((page+1)*perPage, page*perPage, len(s))
```

- `Schemas.GetByID` 在 ID 为空时回退到 `config.DefaultIdentityTraitsSchemaID`（默认值 `default`，见 `driver/config/config.go` L49）。它先按原 ID 查找，再尝试 `TryDecodeID` 解码（可能是 base64/URL 形式的 schema ID），找不到返回 400（L74-86）。
- 该函数决定身份创建与更新时使用哪份 JSON Schema；若配置了多份 schema，`schema_id` 的实际解析结果就是后续 `Traits` 校验与扩展执行的基础。

原文件 `schema/validator.go` L41-85：

```go
func (v *Validator) Validate(
	ctx context.Context,
	href string,
	document json.RawMessage,
	opts ...func(*validatorOptions),
) error {
	var o validatorOptions
	for _, opt := range opts {
		opt(&o)
	}

	compiler := jsonschema.NewCompiler()
	resource, err := jsonschema.LoadURL(ctx, href)
	if err != nil {
		return errors.WithStack(herodot.ErrMisconfiguration.WithReasonf("Unable to load or parse the JSON schema.").WithWrap(err).WithDebugf("%s", err))
	}

	if o.e != nil {
		o.e.Register(compiler)
	}

	if err := compiler.AddResource(href, resource); err != nil {
		return errors.WithStack(herodot.ErrMisconfiguration.WithReasonf("Unable to parse validate JSON object against JSON schema.").WithWrap(err).WithDebugf("%s", err))
	}

	schema, err := compiler.Compile(ctx, href)
	if err != nil {
		return errors.WithStack(herodot.ErrMisconfiguration.WithReasonf("Unable to parse validate JSON object against JSON schema.").WithWrap(err).WithDebugf("%s", err))
	}

	// we decode explicitly here, so we can handle the error, and it is not lost in the schema validation
	dec, err := jsonschema.DecodeJSON(bytes.NewBuffer(document))
	if err != nil {
		return errors.WithStack(herodot.ErrBadRequest.WithReasonf("Unable to parse validate JSON object against JSON schema.").WithWrap(err).WithDebugf("%s", err))
	}
	if err := schema.ValidateInterface(dec); err != nil {
		return errors.WithStack(err)
	}

	if o.e != nil {
		return o.e.Finish()
	}

	return nil
}
```

- `Validator.Validate` 每次调用都新建 JSON Schema 编译器并加载 `href`（L52-66）；加载或编译失败返回 `ErrMisconfiguration`（500 类），而文档 JSON 解码或校验失败返回 `ErrBadRequest`（L72-78），两类错误语义不同。
- 若传入 `WithExtensionRunner`，编译器会注册扩展运行器（L58-60），并在校验成功后调用扩展的 `Finish()`（L80-82）；第 3 节的凭证标识符与可验证地址正是在 `Run()` 阶段被收集、`Finish()` 阶段合并回身份对象。
- 由于 `href` 可为本地/远程 URL，schema 加载行为受配置 `identity.default_schema_url` 与 `identity.schemas` 影响；本专题未归档配置加载 handler，故只就校验器语义作结论。

原文件 `identity/extension_credentials.go` L54-125：

```go
func (r *SchemaExtensionCredentials) Run(ctx jsonschema.ValidationContext, s schema.ExtensionConfig, value interface{}) error {
	r.l.Lock()
	defer r.l.Unlock()

	if s.Credentials.Password.Identifier {
		r.setIdentifier(CredentialsTypePassword, value)
	}

	if s.Credentials.WebAuthn.Identifier {
		r.setIdentifier(CredentialsTypeWebAuthn, value)
	}

	if s.Credentials.Code.Identifier {
		via, err := NewCodeChannel(s.Credentials.Code.Via)
		if err != nil {
			return ctx.Error("ory.sh~/kratos/credentials/code/via", "channel type %q must be one of %s", s.Credentials.Code.Via, strings.Join([]string{
				string(CodeChannelEmail),
				string(CodeChannelSMS),
			}, ", "))
		}

		cred := r.i.GetCredentialsOr(CredentialsTypeCodeAuth, &Credentials{
			Type:        CredentialsTypeCodeAuth,
			Identifiers: []string{},
			Config:      sqlxx.JSONRawMessage("{}"),
			Version:     1,
		})

		var conf CredentialsCode
		conf.Addresses = r.addresses
		value, err := x.NormalizeIdentifier(fmt.Sprintf("%s", value), string(via))
		if err != nil {
			return &jsonschema.ValidationError{Message: err.Error()}
		}

		conf.Addresses = append(conf.Addresses, CredentialsCodeAddress{
			Channel: via,
			Address: value,
		})

		conf.Addresses = lo.UniqBy(conf.Addresses, func(item CredentialsCodeAddress) string {
			return fmt.Sprintf("%x:%s", item.Address, item.Channel)
		})

		sort.SliceStable(conf.Addresses, func(i, j int) bool {
			if conf.Addresses[i].Address == conf.Addresses[j].Address {
				return conf.Addresses[i].Channel < conf.Addresses[j].Channel
			}
			return conf.Addresses[i].Address < conf.Addresses[j].Address
		})

		if r.v == nil {
			r.v = make(map[CredentialsType][]string)
		}

		r.v[CredentialsTypeCodeAuth] = stringslice.Unique(append(r.v[CredentialsTypeCodeAuth],
			lo.Map(conf.Addresses, func(item CredentialsCodeAddress, _ int) string {
				return item.Address
			})...,
		))
		r.addresses = conf.Addresses

		cred.Identifiers = r.v[CredentialsTypeCodeAuth]
		cred.Config, err = json.Marshal(conf)
		if err != nil {
			return errors.WithStack(err)
		}

		r.i.SetCredentials(CredentialsTypeCodeAuth, *cred)
	}

	return nil
```

- 扩展依据 schema 里的 `credentials.password.identifier`、`credentials.webauthn.identifier` 与 `credentials.code.identifier` 标记决定哪个特征字段成为凭证标识符（L58-64）；`setIdentifier` 会把值转小写并去重（同文件 L35-52），因此邮箱类标识符在比较时大小写不敏感。
- `code` 分支读取 `credentials.code.via` 并要求是 `email` 或 `sms`（L66-73），随后调用 `x.NormalizeIdentifier` 规范化地址、构造 `CredentialsCodeAddress` 列表并按地址和通道去重排序（L82-114）。
- 最终写入 `CredentialsTypeCodeAuth` 的 `Identifiers` 为地址列表，`Config` 为包含通道与地址的 JSON（L116-122）。这里意味着 Schema 一旦定义 `code.identifier`，身份校验成功即会生成或更新 `code` 凭证结构；但真正发送验证码仍取决于策略与流程状态。
- 扩展只在 `Run()` 中修改 `r.i` 的凭证；若校验后续失败，是否会持久化取决于调用链（创建/更新失败时不会落库）。

原文件 `identity/extension_verification.go` L40-91：

```go
func (r *SchemaExtensionVerification) Run(ctx jsonschema.ValidationContext, s schema.ExtensionConfig, value interface{}) error {
	r.l.Lock()
	defer r.l.Unlock()

	if s.Verification.Via == "" {
		return nil
	}

	format, ok := s.RawSchema["format"]
	if !ok {
		format = ""
	}
	formatString, ok := format.(string)
	if !ok {
		return nil
	}

	if formatString == "" {
		switch s.Verification.Via {
		case ChannelTypeEmail:
			formatString = "email"
			formatter, ok := jsonschema.Formats[formatString]
			if !ok {
				supportedKeys := slices.Collect(maps.Keys(jsonschema.Formats))
				return ctx.Error("format", "format %q is not supported. Supported formats are [%s]", formatString, strings.Join(supportedKeys, ", "))
			}

			if !formatter(value) {
				return ctx.Error("format", "%q is not valid %q", value, formatString)
			}
		default:
			return ctx.Error("format", "no format specified. A format is required if verification is enabled. If this was intentional, please set \"format\" to \"no-validate\"")
		}
	}

	var normalized string
	switch formatString {
	case "email":
		normalized = strings.ToLower(strings.TrimSpace(fmt.Sprintf("%s", value)))
	default:
		normalized = strings.TrimSpace(fmt.Sprintf("%s", value))
	}

	address := NewVerifiableAddress(normalized, r.i.ID, s.Verification.Via)
	r.appendAddress(address)
	return nil
}

func (r *SchemaExtensionVerification) Finish() error {
	r.i.VerifiableAddresses = merge(r.v, r.i.VerifiableAddresses)
	return nil
}
```

- 当 schema 节点设置 `verification.via` 时，扩展读取节点 `format`：若未写 format，`email` 通道默认按 `email` 格式验证，其它通道必须显式指定 format，否则报错并提示可用 `no-validate` 跳过（L44-73）。
- 邮箱地址统一 `TrimSpace` 并转小写（L75-81）；其他格式只去首尾空白。
- `NewVerifiableAddress(normalized, r.i.ID, s.Verification.Via)` 追加到待合并列表（L83-84）；`Finish()` 通过 `merge(r.v, r.i.VerifiableAddresses)` 把已有地址的验证状态覆盖回新列表（L88-91、L93-102），因此重新校验 traits 不会把已有地址的 `verified` 状态清空。这个合并语义对判断“更新 traits 后已验证地址是否仍被信任”很关键。

## 4. 身份管理器：冲突发现与受保护字段

原文件 `identity/manager.go` L103-157：

```go
func (m *Manager) ConflictingIdentity(ctx context.Context, i *Identity) (found *Identity, foundConflictAddress string, conflictAddressType string, err error) {
	for ct, cred := range i.Credentials {
		for _, id := range cred.Identifiers {
			found, _, err = m.r.PrivilegedIdentityPool().FindByCredentialsIdentifier(ctx, ct, id)
			if err != nil {
				continue
			}

			// FindByCredentialsIdentifier does not expand identity credentials.
			if err = m.r.PrivilegedIdentityPool().HydrateIdentityAssociations(ctx, found, ExpandCredentials); err != nil {
				return nil, "", "", err
			}

			return found, id, ct.String(), nil
		}
	}

	// If the conflict is not in the identifiers table, it is coming from the verifiable or recovery address.
	for _, va := range i.VerifiableAddresses {
		conflictingAddress, err := m.r.PrivilegedIdentityPool().FindVerifiableAddressByValue(ctx, va.Via, va.Value)
		if errors.Is(err, sqlcon.ErrNoRows) {
			continue
		} else if err != nil {
			return nil, "", "", err
		}

		foundConflictAddress = conflictingAddress.Value
		found, err = m.r.PrivilegedIdentityPool().GetIdentity(ctx, conflictingAddress.IdentityID, ExpandCredentials)
		if err != nil {
			return nil, "", "", err
		}

		return found, foundConflictAddress, va.Via, nil
	}

	// Last option: check the recovery address
	for _, va := range i.RecoveryAddresses {
		conflictingAddress, err := m.r.PrivilegedIdentityPool().FindRecoveryAddressByValue(ctx, va.Via, va.Value)
		if errors.Is(err, sqlcon.ErrNoRows) {
			continue
		} else if err != nil {
			return nil, "", "", err
		}

		foundConflictAddress = conflictingAddress.Value
		found, err = m.r.PrivilegedIdentityPool().GetIdentity(ctx, conflictingAddress.IdentityID, ExpandCredentials)
		if err != nil {
			return nil, "", "", err
		}

		return found, foundConflictAddress, string(va.Via), nil
	}

	return nil, "", "", sqlcon.ErrNoRows
}
```

- `ConflictingIdentity` 依次按凭证标识符、可验证地址、恢复地址查找已有身份（L104-154）：先遍历 `i.Credentials` 的每个 `Identifiers` 调 `FindByCredentialsIdentifier`，命中后补全凭证关联并返回冲突标识符与类型；未命中再查 `identity_verifiable_addresses`，最后查 `identity_recovery_addresses`。
- 返回的 `conflictAddressType` 对凭证冲突是凭证类型字符串，对地址冲突是地址通道（`verifiable` 的 `via` 或 recovery 的 `via`），调用方据此决定错误文案与是否显示登录提示（见 `manager.go` L159 起的 `findExistingAuthMethod`）。
- 该函数只查“是否冲突”，不自动合并；合并/拒绝策略由自服务注册与 OIDC 登录路径分别处理（见注释 03 与注释 05）。

原文件 `identity/manager.go` L417-459：

```go
func (m *Manager) requiresPrivilegedAccess(ctx context.Context, original, updated *Identity, o *ManagerOptions) (err error) {
	_, span := m.r.Tracer(ctx).Tracer().Start(ctx, "identity.Manager.requiresPrivilegedAccess")
	defer otelx.End(span, &err)

	if !o.AllowWriteProtectedTraits {
		if !CredentialsEqual(updated.Credentials, original.Credentials) {
			// reset the identity
			*updated = *original

			return errors.WithStack(ErrProtectedFieldModified)
		}

		if !reflect.DeepEqual(original.VerifiableAddresses, updated.VerifiableAddresses) &&
			/* prevent nil != []string{} */
			len(original.VerifiableAddresses)+len(updated.VerifiableAddresses) != 0 {
			// reset the identity
			*updated = *original
			return errors.WithStack(ErrProtectedFieldModified)
		}
	}
	return nil
}

func (m *Manager) Update(ctx context.Context, updated *Identity, opts ...ManagerOption) (err error) {
	ctx, span := m.r.Tracer(ctx).Tracer().Start(ctx, "identity.Manager.Update")
	defer otelx.End(span, &err)

	o := newManagerOptions(opts)
	if err := m.ValidateIdentity(ctx, updated, o); err != nil {
		return err
	}

	original, err := m.r.PrivilegedIdentityPool().GetIdentityConfidential(ctx, updated.ID)
	if err != nil {
		return err
	}

	if err := m.requiresPrivilegedAccess(ctx, original, updated, o); err != nil {
		return err
	}

	return m.r.PrivilegedIdentityPool().UpdateIdentity(ctx, updated, DiffAgainst(original))
}
```

- `requiresPrivilegedAccess` 在 `AllowWriteProtectedTraits` 未设置时检查两类受保护字段：凭证映射变化（用 `CredentialsEqual` 做 JSON 语义比较）与可验证地址列表变化（`reflect.DeepEqual`，但排除双方都为空切片的 nil/空差异）（L421-436）。
- 任一受保护字段被改动时，函数会把 `*updated = *original` 回滚为原身份并返回 `ErrProtectedFieldModified`（L423-434）。这防止了自服务设置流程在未重新认证的情况下写入新凭证或篡改可验证地址。
- `Update`（L440-459）顺序为：校验身份（含 schema 扩展与可用 AAL 刷新）→ 读取保密版原身份 → `requiresPrivilegedAccess` → 带 `DiffAgainst(original)` 调用持久层更新。若调用方未传特权选项，任何凭证变更都会在此被拒绝并回滚；管理员导入、密钥轮换、删除凭证等路径必须显式传入 `ManagerAllowWriteProtectedTraits`。
- 注意回滚是“整对象覆盖”，若更新请求同时包含合法 traits 变更与非法凭证变更，traits 变更也会一起被丢弃，调用方需重新提交不含非法字段的更新。

## 5. 管理 API：创建、Patch、删除与凭证删除

原文件 `identity/handler.go` L670-737：

```go
func (h *Handler) create(w http.ResponseWriter, r *http.Request) {
	var cr CreateIdentityBody
	if err := jsonx.NewStrictDecoder(r.Body).Decode(&cr); err != nil {
		h.r.Writer().WriteError(w, r, errors.WithStack(herodot.ErrBadRequest.WithError(err.Error())))
		return
	}

	i, err := h.identityFromCreateIdentityBody(r.Context(), &cr)
	if err != nil {
		h.r.Writer().WriteError(w, r, err)
		return
	}

	if err := h.r.IdentityManager().Create(r.Context(), i); err != nil {
		if errors.Is(err, sqlcon.ErrUniqueViolation) {
			h.r.Writer().WriteError(w, r, errors.WithStack(herodot.ErrConflict.WithReason("This identity conflicts with another identity that already exists.")))
		} else {
			h.r.Writer().WriteError(w, r, err)
		}
		return
	}

	h.r.Writer().WriteCreated(w, r,
		urlx.AppendPaths(
			h.r.Config().SelfAdminURL(r.Context()),
			"identities",
			i.ID.String(),
		).String(),
		WithCredentialsNoConfigAndAdminMetadataInJSON(*i),
	)
}

func (h *Handler) identityFromCreateIdentityBody(ctx context.Context, cr *CreateIdentityBody) (*Identity, error) {
	stateChangedAt := sqlxx.NullTime(time.Now())
	state := StateActive
	if cr.State != "" {
		if err := cr.State.IsValid(); err != nil {
			return nil, errors.WithStack(herodot.ErrBadRequest.WithReasonf("%s", err).WithWrap(err))
		}
		state = cr.State
	}

	i := &Identity{
		SchemaID:            cr.SchemaID,
		Traits:              []byte(cr.Traits),
		State:               state,
		StateChangedAt:      &stateChangedAt,
		VerifiableAddresses: cr.VerifiableAddresses,
		RecoveryAddresses:   cr.RecoveryAddresses,
		MetadataAdmin:       []byte(cr.MetadataAdmin),
		MetadataPublic:      []byte(cr.MetadataPublic),
		OrganizationID:      cr.OrganizationID,
		ExternalID:          sqlxx.NullString(cr.ExternalID),
	}
	// Lowercase all emails, because the schema extension will otherwise not find them.
	for k := range i.VerifiableAddresses {
		i.VerifiableAddresses[k].Value = strings.ToLower(i.VerifiableAddresses[k].Value)
	}
	for k := range i.RecoveryAddresses {
		i.RecoveryAddresses[k].Value = strings.ToLower(i.RecoveryAddresses[k].Value)
	}

	if err := h.importCredentials(ctx, i, cr.Credentials); err != nil {
		return nil, err
	}

	return i, nil
}
```

- 管理端 `create` 用严格 JSON 解码 `CreateIdentityBody`（L670-675）；先由 `identityFromCreateIdentityBody` 构造身份，再调 `IdentityManager().Create`，遇到唯一约束冲突返回 409（L683-690），成功返回 201 与不含凭证 config、不含 admin metadata 的响应（L692-699）。
- `identityFromCreateIdentityBody` 默认把新身份设为 `StateActive`，若请求显式提供 `state` 则先校验合法性（当前只允许 `active`/`inactive`，见 `identity.go` 中 `IsValid`），并总是写入 `StateChangedAt`（L702-716）。
- `VerifiableAddresses` 与 `RecoveryAddresses` 的 `Value` 被统一转小写（L724-730），随后调用 `importCredentials`（L732-734）。注意地址小写化发生在 schema 校验之前；如果 schema 扩展再次规范化，大小写一致性由两处共同保证。
- `ExternalID` 直接转换为 `sqlxx.NullString` 写入（L722），唯一性由数据库约束与 `Create` 冲突处理承担。

原文件 `identity/handler.go` L1044-1051：

```go
func (h *Handler) delete(w http.ResponseWriter, r *http.Request) {
	if err := h.r.PrivilegedIdentityPool().DeleteIdentity(r.Context(), x.ParseUUID(r.PathValue("id"))); err != nil {
		h.r.Writer().WriteError(w, r, err)
		return
	}

	w.WriteHeader(http.StatusNoContent)
}
```

- `DELETE /admin/identities/{id}` 直接调用 `PrivilegedIdentityPool().DeleteIdentity`（L1044-1051），没有在此处显式撤销会话或级联清理其它表，也没有像删除凭证那样做前置计数校验。
- 持久层 `DeleteIdentity` 只执行 `DELETE FROM identities WHERE id = ? AND nid = ?`（见第 6 节），因此删除后关联的凭证、地址、会话能否消失依赖数据库迁移中的外键级联定义；本专题未归档迁移文件，故“删除身份是否同步删除会话”不能仅凭该 handler 断言，列为缺口。

原文件 `identity/handler.go` L1097-1155：

```go
func (h *Handler) patch(w http.ResponseWriter, r *http.Request) {
	requestBody, err := io.ReadAll(r.Body)
	if err != nil {
		h.r.Writer().WriteError(w, r, err)
		return
	}

	id := x.ParseUUID(r.PathValue("id"))
	identity, err := h.r.PrivilegedIdentityPool().GetIdentityConfidential(r.Context(), id)
	if err != nil {
		h.r.Writer().WriteError(w, r, err)
		return
	}

	oldState := identity.State

	patchedIdentity, err := jsonx.ApplyJSONPatch(requestBody, WithCredentialsAndAdminMetadataInJSON(*identity), "/id", "/stateChangedAt", "/credentials", "/credentials/oidc/**")
	if err != nil {
		h.r.Writer().WriteError(w, r, errors.WithStack(
			herodot.
				ErrBadRequest.
				WithReasonf("An error occured when applying the JSON patch").
				WithErrorf("%v", err).
				WithWrap(err),
		))
		return
	}

	if oldState != patchedIdentity.State {
		// Check if the changed state was actually valid
		if err := patchedIdentity.State.IsValid(); err != nil {
			h.r.Writer().WriteError(w, r, errors.WithStack(
				herodot.
					ErrBadRequest.
					WithReasonf("The supplied state ('%s') was not valid. Valid states are ('%s', '%s').", string(patchedIdentity.State), StateActive, StateInactive).
					WithErrorf("%v", err).
					WithWrap(err),
			))
			return
		}

		// If the state changed, we need to update the timestamp of it
		stateChangedAt := sqlxx.NullTime(time.Now())
		patchedIdentity.StateChangedAt = &stateChangedAt
	}

	updatedIdentity := Identity(patchedIdentity)

	if err := h.r.IdentityManager().Update(
		r.Context(),
		&updatedIdentity,
		ManagerAllowWriteProtectedTraits,
	); err != nil {
		h.r.Writer().WriteError(w, r, err)
		return
	}

	h.r.Writer().Write(w, r, WithCredentialsNoConfigAndAdminMetadataInJSON(updatedIdentity))
}
```

- `PATCH /admin/identities/{id}` 先用 JSON Patch 库对身份应用补丁，禁止修改 `/id`、`/stateChangedAt`、`/credentials` 与 `/credentials/oidc/**`（L1113），随后单独校验 `state`：`oldState != patchedIdentity.State` 时才检查新值合法性并写入当前时间的 `StateChangedAt`（L1111、L1125-1141）。
- Patch 更新通过 `IdentityManager().Update(..., ManagerAllowWriteProtectedTraits)`（L1145-1149），因此这里可以绕过第 4 节的受保护字段检查，但 JSON Patch 已先把 `/credentials` 等路径排除，形成“补丁层禁止 + 管理器层放行”的组合约束。
- 返回体使用 `WithCredentialsNoConfigAndAdminMetadataInJSON`（L1154），避免把 `MetadataAdmin` 回显给调用方；但管理端读取身份时另有 `WithCredentialsAndAdminMetadataInJSON` 用于计算补丁，需注意响应模式差异。
- 该补丁路径是修改 `state` 的受支持入口之一；把 `active` 改为 `inactive` 后，既有会话在 `FetchFromRequest` 的 `ExpandEverything` + `IsActive()` 检查中不再满足活动条件（见注释 04）。

原文件 `identity/handler.go` L1206-1260：

```go
func (h *Handler) deleteIdentityCredentials(w http.ResponseWriter, r *http.Request) {
	ctx := r.Context()
	identity, err := h.r.PrivilegedIdentityPool().GetIdentityConfidential(ctx, x.ParseUUID(r.PathValue("id")))
	if err != nil {
		h.r.Writer().WriteError(w, r, err)
		return
	}

	cred, ok := identity.GetCredentials(CredentialsType(r.PathValue("type")))
	if !ok {
		h.r.Writer().WriteError(w, r, errors.WithStack(herodot.ErrNotFound.WithReasonf("You tried to remove a %s but this user have no %s set up.", r.PathValue("type"), r.PathValue("type"))))
		return
	}

	switch cred.Type {
	case CredentialsTypeLookup, CredentialsTypeTOTP:
		identity.DeleteCredentialsType(cred.Type)
	case CredentialsTypeWebAuthn:
		if err = identity.deleteCredentialWebAuthFromIdentity(); err != nil {
			h.r.Writer().WriteError(w, r, err)
			return
		}
	case CredentialsTypePassword, CredentialsTypeOIDC, CredentialsTypeSAML:
		firstFactor, err := h.r.IdentityManager().CountActiveFirstFactorCredentials(ctx, identity)
		if err != nil {
			h.r.Writer().WriteError(w, r, err)
			return
		}
		if firstFactor < 2 {
			h.r.Writer().WriteError(w, r, errors.WithStack(herodot.ErrBadRequest.WithReason("You cannot remove the last first factor credential.")))
			return
		}
		switch cred.Type {
		case CredentialsTypePassword:
			if err := identity.deleteCredentialPassword(); err != nil {
				h.r.Writer().WriteError(w, r, err)
				return
			}
		case CredentialsTypeOIDC, CredentialsTypeSAML:
			if err := identity.deleteCredentialOIDCSAMLFromIdentity(cred.Type, r.URL.Query().Get("identifier")); err != nil {
				h.r.Writer().WriteError(w, r, err)
				return
			}
		}
	default:
		// A bunch of credential type deletions are not yet implemented, e.g. passkeys, etc.
		h.r.Writer().WriteError(w, r, errors.WithStack(herodot.ErrBadRequest.WithReasonf("Credentials type %s cannot be deleted.", cred.Type)))
		return
	}

	if err := h.r.IdentityManager().Update(
		ctx,
		identity,
		ManagerAllowWriteProtectedTraits,
	); err != nil {
```

- `DELETE /admin/identities/{id}/credentials/{type}` 先读取保密版身份并查找对应凭证类型（L1206-1218）；未设置该凭证返回 404。
- 删除分支按类型区分（L1220-1254）：`lookup_secret` 与 `totp` 直接从 map 删除；`webauthn` 走专门的 `deleteCredentialWebAuthFromIdentity`；`password`、`oidc`、`saml` 必须先确认 `CountActiveFirstFactorCredentials >= 2`，否则返回 400 “You cannot remove the last first factor credential.”，避免把身份锁死在无法登录的状态。
- `passkey` 等类型落入 `default` 分支返回 400 “Credentials type %s cannot be deleted.”（L1250-1253）。因此同一身份若仅有 passkey 作为登录方式，管理端无法用此端点删除其 passkey，只能通过其它路径或删除身份；这是静态可见的功能缺口。
- 删除后调用 `IdentityManager().Update(..., ManagerAllowWriteProtectedTraits)`（L1256-1260）落库；`oidc`/`saml` 通过查询参数 `identifier` 指定要删除的提供方标识符（L1245）。

## 6. 管理导入与 SQL 持久层

原文件 `identity/handler_import.go` L17-74：

```go
func (h *Handler) importCredentials(ctx context.Context, i *Identity, creds *IdentityWithCredentials) error {
	if creds == nil {
		return nil
	}

	// This method only support password and OIDC import at the moment.
	// If other methods are added please ensure that the available AAL is set correctly in the identity.
	//
	// It would actually be good if we would validate the identity post-creation to see if the credentials are working.
	if creds.Password != nil {
		// This method is somewhat hacky, because it does not set the credential's identifier. It relies on the
		// identity validation to set the identifier, which is called after this method.
		//
		// It would be good to make this explicit.
		if err := h.importPasswordCredentials(ctx, i, creds.Password); err != nil {
			return err
		}
	}

	if creds.OIDC != nil {
		if err := h.importOIDCCredentials(ctx, i, creds.OIDC); err != nil {
			return err
		}
	}

	if creds.SAML != nil {
		if err := h.importSAMLCredentials(ctx, i, creds.SAML); err != nil {
			return err
		}
	}

	return nil
}

func (h *Handler) importPasswordCredentials(ctx context.Context, i *Identity, creds *AdminIdentityImportCredentialsPassword) (err error) {
	if creds.Config.UsePasswordMigrationHook {
		return i.SetCredentialsWithConfig(CredentialsTypePassword, Credentials{}, CredentialsPassword{UsePasswordMigrationHook: true})
	}

	// In here we deliberately ignore any password policies as the point here is to import passwords, even if they
	// are not matching the policy, as the user needs to able to sign in with their old password.
	hashed := []byte(creds.Config.HashedPassword)
	if len(creds.Config.Password) > 0 {
		// Importing a clear text password
		hashed, err = h.r.Hasher(ctx).Generate(ctx, []byte(creds.Config.Password))
		if err != nil {
			return err
		}

		creds.Config.HashedPassword = string(hashed)
	}

	if !(hash.IsValidHashFormat(hashed)) {
		return errors.WithStack(herodot.ErrBadRequest.WithReasonf("The imported password does not match any known hash format. For more information see https://www.ory.sh/dr/2"))
	}

	return i.SetCredentialsWithConfig(CredentialsTypePassword, Credentials{}, CredentialsPassword{HashedPassword: string(hashed)})
}
```

- `importCredentials` 当前支持 password、OIDC、SAML 三类（L17-48）；注释明确提醒新增方法时需同步设置可用 AAL。密码导入依赖身份校验随后补齐标识符（L26-34 的注释）。
- `importPasswordCredentials` 有两种模式（L51-74）：若 `use_password_migration_hook` 为真，仅写入带该标志的空密码凭证，登录时由迁移 hook 处理（见注释 02）；否则若提供明文密码，用当前 `Hasher` 生成哈希（不检查密码策略，注释 L56-57 明确说明导入场景允许不符合策略的旧密码），再对最终哈希调用 `hash.IsValidHashFormat`，不合法返回 400（L69-71）。
- 最终写入 `CredentialsPassword` 结构（`hashed_password` 字段，见 `identity/credentials_password.go` L6-21，正文引用）。这意味着管理端可以导入任意受支持格式的预计算哈希（bcrypt、argon2、pbkdf2、scrypt、md5crypt 等，取决于 `hash.IsValidHashFormat` 支持列表），以及用当前算法哈希的明文密码。
- OIDC/SAML 导入在 L76-162（正文引用，未节选）使用 `OIDCUniqueID(provider, subject)` 构造标识符，格式为 `provider:subject`（见 `identity/credentials_oidc.go` L111-113）；该格式也被自服务 OIDC 登录查询复用。

原文件 `persistence/sql/identity/persister_identity.go` L623-653：

```go
func (p *IdentityPersister) CreateIdentities(ctx context.Context, identities ...*identity.Identity) (err error) {
	ctx, span := p.r.Tracer(ctx).Tracer().Start(ctx, "persistence.sql.CreateIdentities",
		trace.WithAttributes(
			attribute.Int("identities.count", len(identities)),
			attribute.Stringer("network.id", p.NetworkID(ctx))))
	defer otelx.End(span, &err)

	for _, ident := range identities {
		ident.NID = p.NetworkID(ctx)

		if ident.SchemaID == "" {
			ident.SchemaID = p.r.Config().DefaultIdentityTraitsSchemaID(ctx)
		}

		stateChangedAt := sqlxx.NullTime(time.Now())
		ident.StateChangedAt = &stateChangedAt
		if ident.State == "" {
			ident.State = identity.StateActive
		}

		if len(ident.Traits) == 0 {
			ident.Traits = identity.Traits("{}")
		}

		if err = p.InjectTraitsSchemaURL(ctx, ident); err != nil {
			return err
		}

		if err = p.validateIdentity(ctx, ident); err != nil {
			return err
		}
```

- `CreateIdentities` 在批量插入前逐条补齐默认值（L630-654）：写入 `NID`；`SchemaID` 为空时使用配置默认 schema ID；总是把 `StateChangedAt` 设为当前时间；`State` 为空时默认 `identity.StateActive`；`Traits` 为空时置为 `{}`。
- 随后注入 traits schema URL（`InjectTraitsSchemaURL`）、执行 `validateIdentity`（L647-653）。这说明批量导入/持久层写入同样走 schema 校验与扩展，不只是 API 层校验。
- 该函数从 L623 开始（节选自 L623 起）；批量创建用于管理端批量 Patch 创建身份，单身份 API 创建走 `IdentityManager().Create` → `CreateIdentity`，两者默认值策略需保持一致。

原文件 `persistence/sql/identity/persister_identity.go` L1264-1288：

```go
func (p *IdentityPersister) DeleteIdentity(ctx context.Context, id uuid.UUID) (err error) {
	ctx, span := p.r.Tracer(ctx).Tracer().Start(ctx, "persistence.sql.DeleteIdentity",
		trace.WithAttributes(
			attribute.Stringer("identity.id", id),
			attribute.Stringer("network.id", p.NetworkID(ctx))))
	defer otelx.End(span, &err)

	tableName := new(identity.Identity).TableName(ctx)
	if p.c.Dialect.Name() == "cockroach" {
		tableName += "@primary"
	}
	nid := p.NetworkID(ctx)
	count, err := p.GetConnection(ctx).RawQuery(fmt.Sprintf("DELETE FROM %s WHERE id = ? AND nid = ?", tableName),
		id,
		nid,
	).ExecWithCount()
	if err != nil {
		return sqlcon.HandleError(err)
	}
	if count == 0 {
		return errors.WithStack(sqlcon.ErrNoRows)
	}
	span.AddEvent(events.NewIdentityDeleted(ctx, id))
	return nil
}
```

- `DeleteIdentity` 根据方言在 CockroachDB 下表名加 `@primary` 提示（L1271-1274），执行 `DELETE FROM identities WHERE id = ? AND nid = ?` 并返回受影响行数（L1276-1279）。
- 受影响行数为 0 时返回 `sqlcon.ErrNoRows`，由上层映射为 404（L1283-1285）；删除成功记录 `NewIdentityDeleted` 事件（L1286）。
- 源码未在此处显式删除 sessions、credentials、addresses 或 flows，也未撤销会话；删除后的级联行为依赖数据库外键定义，本专题归档范围不含 `persistence/sql/migrations`，因此不能从该文件断言“删除身份后会话表立即清空”。检测上应把“身份消失但会话表仍有行”的情况视为依赖级联/清理作业的潜在中间态，列为已知缺口。
- `DeleteIdentities`（L1290 起，正文引用）在批创建失败时用于回滚已创建身份，而非普通管理删除路径；它同样只删除身份主表行。

原文件 `identity/credentials_webauthn.go` L77-99：

```go
// ToWebAuthnFiltered returns only the appropriate credentials for the requested
// AAL. For AAL1, only passwordless credentials are returned, for AAL2, only
// non-passwordless credentials are returned.
//
// authenticatorResponseFlags should be passed  if the response is from an authenticator. It will be used to
// upgrade legacy webauthn credentials' BackupEligible and BackupState flags.
func (c CredentialsWebAuthn) ToWebAuthnFiltered(aal AuthenticatorAssuranceLevel, authenticatorResponseFlags *protocol.AuthenticatorFlags) (result []webauthn.Credential) {
	for k, cc := range c {
		// Upgrade path for legacy webauthn credentials. Only possible if we are handling a response from an authenticator.
		if c[k].Flags == nil && authenticatorResponseFlags != nil {
			c[k].Flags = &CredentialWebAuthnFlags{
				BackupEligible: authenticatorResponseFlags.HasBackupEligible(),
				BackupState:    authenticatorResponseFlags.HasBackupState(),
			}
		}

		if (aal == AuthenticatorAssuranceLevel1 && cc.IsPasswordless) ||
			(aal == AuthenticatorAssuranceLevel2 && !cc.IsPasswordless) {
			result = append(result, *c[k].ToWebAuthn())
		}
	}
	return result
}
```

- `ToWebAuthnFiltered` 按 AAL 过滤 WebAuthn 凭据：AAL1 只返回 `IsPasswordless=true` 的条目，AAL2 只返回非 passwordless 条目（L93-95）。这解释了同一 `webauthn` 凭证类型下，passwordless 登录与二次验证如何被拆开选择。
- 对历史遗留凭证（`Flags == nil`），若本次带回了认证器响应标志，则回填 `BackupEligible` 与 `BackupState`（L85-91）。
- 结构上 `CredentialWebAuthn` 保存 `ID`、`PublicKey`、`AttestationType`、`Authenticator`（含 `SignCount`、`CloneWarning` 等）、`DisplayName`、`AddedAt`、`IsPasswordless`、`Flags`、`Transport` 与 `Attestation`（同文件 L16-171，正文引用）。静态阅读显示登录验证后并未把新的签名计数器回写凭证（见注释 02），这些字段当前只读多于更新。

## 7. 未覆盖范围与复验方法

- 未逐段节选但仍被正文引用的归档文件：`identity/credentials_password.go`、`identity/credentials_code.go`、`identity/credentials_totp.go`、`identity/credentials_lookup.go`、`schema/extension.go` 与 `schema/loader.go`。它们分别定义密码/TOTP/查找码 config 结构、schema 扩展配置解析与加载器；相关字段在主文第 2、3 章说明。
- 未归档的相关实现：`identity/identity_recovery.go`、`identity/identity_verification.go`、`identity/validator.go`、`identity/pool.go`、`persistence/sql/migrations/**`、`schema/handler.go`、`schema/errors.go`。因此地址验证状态的具体数据库列、外键级联与 schema 远程加载细节未逐行核对。
- 复验方法：在 `上游原文/` 目录用 `sha256sum -c SHA256SUMS.txt`（或 Python `hashlib.sha256`）核对 90 个归档文件；按每个代码块前的 `路径` 与 `L起-止` 在上游固定提交 `9d7085948039ffb8960160d4979f71527b5cf4d5` 的 `ory/kratos` 工作树中定位原文；若行号或字符不符，以固定提交原文为准并在专题修订时更正。
- 本注释未运行 Kratos、数据库、Go 测试或任何 API 请求；所有关于冲突处理、受保护字段回滚、JSON Patch 结果、凭证删除分支与 SQL 级联的判断均来自上述静态原文。
