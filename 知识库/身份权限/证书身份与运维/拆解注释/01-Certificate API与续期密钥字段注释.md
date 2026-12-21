# `Certificate` API、续期与密钥字段：逐段注释

对应原文：`上游原文/cert-manager/pkg/apis/certmanager/v1/types_certificate.go`（原路径 `pkg/apis/certmanager/v1/types_certificate.go`）。上游 `cert-manager/cert-manager`，标签 `v1.22.0`，提交 `33474b711d73750e9b912e0a4f5daf22cb9aff4d`，Apache-2.0；文件头版权行为 `Copyright 2020 The cert-manager Authors.`。代码块保留原文，`//` 后中文为本库补写注释；行号指上游原文行号，节选中 `...` 表示省略的源码。本注释只覆盖 API 类型与字段注释，控制器如何使用这些字段见 `机制与源码拆解.md` 与其余注释。

## 1. `CertificateSpec`：续期三字段（L170-219）

```go
// types_certificate.go L170-219（节选）
	// Requested 'duration' (i.e. lifetime) of the Certificate. ...
	//
	// If unset, this defaults to 90 days.                       // 未写时默认请求 90 天，但最终期限仍取决于签发者实际签出的证书
	// Minimum accepted duration is 1 hour.                      // 校验下限 1 小时
	// +optional
	Duration *metav1.Duration `json:"duration,omitempty"`

	// How long before the currently issued certificate's expiry cert-manager should
	// renew the certificate. ...
	//
	// NOTE: The actual lifetime of the issued certificate is used to determine the
	// renewal time. If an issuer returns a certificate with a different lifetime than
	// the one requested, cert-manager will use the lifetime of the issued certificate. // 续期基准取签出证书的 NotBefore/NotAfter，而不是 spec.duration
	//
	// If unset, this defaults to 1/3 of the issued certificate's lifetime. // 默认在已过 2/3 有效期时续期
	// Minimum accepted value is 5 minutes.
	// Cannot be set if the `renewBeforePercentage` field is set.  // 与百分比写法互斥
	// +optional
	RenewBefore *metav1.Duration `json:"renewBefore,omitempty"`

	// `renewBeforePercentage` is like `renewBefore`, except it is a relative percentage
	// rather than an absolute duration. ...
	//
	// Value must be an integer in the range (0,100). The minimum effective
	// `renewBefore` derived from the `renewBeforePercentage` and `duration` fields is 5
	// minutes.                                                    // 百分比换算出的有效提前量同样不得短于 5 分钟
	// Cannot be set if the `renewBefore` field is set.
	// +kubebuilder:validation:Minimum=1
	// +kubebuilder:validation:Maximum=99
	// +optional
	RenewBeforePercentage *int32 `json:"renewBeforePercentage,omitempty"`

	// `renewal` allows configuration of how your certificate is renewed. If the policy mentioned is
	// `RenewBefore` then the controller respects `renewBefore` and `renewBeforePercentage`.
	// +optional
	Renewal *CertificateRenewal `json:"renewal,omitempty"`
```

这三组字段影响的是“什么时候尝试续期”，不是“证书到底能活多久”。`duration` 只是向签发者提出的请求值；`renewBefore` 写明“到期前多久”；`renewBeforePercentage` 按签出证书的实际寿命换算提前量；`renewal` 再叠加策略（`RenewBefore`/`Disabled`）与允许续期的时间窗。真正计算时使用 Secret 中已签发证书的 `NotBefore`/`NotAfter`（见 02 篇 `pkg/util/pki/renewaltime.go` L74-95）。

## 2. 主体标识、Secret 与签发目标（L252-303）

```go
// L252-303（节选）
	// Name of the Secret resource that will be automatically created and
	// managed by this Certificate resource. ... The Secret
	// resource lives in the same namespace as the Certificate resource.
	SecretName string `json:"secretName"`                        // 目标 Secret 名；不能跨命名空间

	// Defines annotations and labels to be copied to the Certificate's Secret.
	// ... SecretTemplate annotations are added
	// in conjunction with, and cannot overwrite, the base set of annotations
	// cert-manager sets on the Certificate's Secret.
	// +optional
	SecretTemplate *CertificateSecretTemplate `json:"secretTemplate,omitempty"` // 由用户提供的标签/注解，写入 Secret 时与控制器自己的注解合并

	// Additional keystore output formats to be stored in the Certificate's Secret.
	// +optional
	Keystores *CertificateKeystores `json:"keystores,omitempty"` // JKS / PKCS#12 额外输出

	// Reference to the issuer responsible for issuing the certificate.
	// If the issuer is namespace-scoped, it must be in the same namespace
	// as the Certificate. If the issuer is cluster-scoped, it can be used
	// from any namespace.
	//
	// The `name` field of the reference must always be specified.
	IssuerRef cmmeta.IssuerReference `json:"issuerRef"`          // 指定签发者，也决定 Secret 上的 issuer 注解

	// Requested basic constraints isCA value. ...
	// If true, this will automatically add the `cert sign` usage to the list
	// of requested `usages`.
	// +optional
	IsCA bool `json:"isCA,omitempty"`

	// Requested key usages and extended key usages. ...
	// If unset, defaults to `digital signature` and `key encipherment`, or to
	// `digital signature` alone for the `ECDSA`, `Ed25519` and `MLDSA` key
	// algorithms.                                                 // v1.22 起 ECDSA/Ed25519/ML-DSA 不再默认请求 key encipherment
	// +optional
	// +listType=atomic
	Usages []KeyUsage `json:"usages,omitempty"`

	// Private key options. These include the key algorithm and size, the used
	// encoding and the rotation policy.
	// +optional
	PrivateKey *CertificatePrivateKey `json:"privateKey,omitempty"`
```

`spec.secretName` 是证书、私钥与 CA 链的落地位置，也是“密钥归属”的关键：私钥的生成、复用与替换由 `privateKey.rotationPolicy` 决定，而 Secret 里已有的 `tls.key` 会被 `Never` 策略继续使用。`secretTemplate` 只负责标签/注解，不能覆盖控制器维护的证书详情与 issuer 注解。

## 3. 输出格式常量（L440-471）

```go
// L440-471（节选）
// CertificateOutputFormatType specifies which additional output formats should
// be written to the Certificate's target Secret.
// Allowed values are `DER` or `CombinedPEM`.
// When Type is set to `DER` an additional entry `key.der` will be written to
// the Secret, containing the binary format of the private key.
// When Type is set to `CombinedPEM` an additional entry `tls-combined.pem`
// will be written to the Secret, containing the PEM formatted private key and
// signed certificate chain (tls.key + tls.crt concatenated).
// +kubebuilder:validation:Enum=DER;CombinedPEM
type CertificateOutputFormatType string

const (
	// CertificateOutputFormatDERKey is the name of the data entry in the Secret
	// resource used to store the DER formatted private key.
	CertificateOutputFormatDERKey string = "key.der"             // DER 格式私钥的 Secret 键名

	CertificateOutputFormatDER CertificateOutputFormatType = "DER"

	// CertificateOutputFormatCombinedPEMKey is the name of the data entry in the Secret
	// resource used to store the combined PEM (key + signed certificate).
	CertificateOutputFormatCombinedPEMKey string = "tls-combined.pem" // 私钥+证书链合并文件的键名

	// CertificateOutputFormatCombinedPEM  writes the Certificate's signed
	// certificate chain and private key, in PEM format, to the
	// `tls-combined.pem` target Secret Data key. ...
	CertificateOutputFormatCombinedPEM CertificateOutputFormatType = "CombinedPEM"
)
```

这两个“附加输出格式”都写进同一个目标 Secret，且都会包含私钥（`key.der` 是私钥 DER，`tls-combined.pem` 是私钥加证书链）。开启后 Secret 的敏感面扩大，任何能读该 Secret 的主体都能拿到第二份私钥副本。

## 4. `CertificatePrivateKey`：算法、大小与轮换（L359-438）

```go
// L359-438（节选）
type CertificatePrivateKey struct {
	// RotationPolicy controls how private keys should be regenerated when a
	// re-issuance is being processed.
	//
	// If set to `Never`, a private key will only be generated if one does not
	// already exist in the target `spec.secretName`. If one does exist but
	// it does not have the correct algorithm or size, a warning will be raised
	// to await user intervention.                               // Never 下密钥不匹配时不自动替换，只告警
	// If set to `Always`, a private key matching the specified requirements
	// will be generated whenever a re-issuance occurs.           // Always 下每次重新签发都生成新密钥
	// Default is `Always`.
	// The default was changed from `Never` to `Always` in cert-manager >=v1.18.0. // 默认值在 v1.18.0 翻转
	// +optional
	RotationPolicy PrivateKeyRotationPolicy `json:"rotationPolicy,omitempty"`

	// The private key cryptography standards (PKCS) encoding ...
	// If provided, allowed values are `PKCS1` and `PKCS8` ...
	// Defaults to `PKCS1` if not specified.
	// `MLDSA` keys are always encoded as PKCS#8, whatever this field says.
	// +optional
	Encoding PrivateKeyEncoding `json:"encoding,omitempty"`

	// Algorithm is the private key algorithm of the corresponding private key
	// for this certificate.
	//
	// If provided, allowed values are either `RSA`, `ECDSA`, `Ed25519` or
	// `MLDSA`. `MLDSA` requires the `MLDSAPrivateKeys` feature gate.
	// If `algorithm` is specified and `size` is not provided,
	// key size of 2048 will be used for `RSA` key algorithm and
	// key size of 384 will be used for `ECDSA` key algorithm.   // v1.22 ECDSA 默认大小为 384（旧版为 256）
	// key size is ignored when using the `Ed25519` key algorithm.
	// If `algorithm` is `MLDSA` and `size` is not provided, the ML-DSA-44
	// parameter set will be used.
	// +optional
	Algorithm PrivateKeyAlgorithm `json:"algorithm,omitempty"`

	// Size is the key bit size of the corresponding private key for this certificate,
	// or the parameter set for the `MLDSA` key algorithm.
	//
	// If `algorithm` is set to `RSA`, valid values are between `2048` and `8192`,
	// for example `2048`, `3072` or `4096`, and will default to `2048` if not specified.
	// If `algorithm` is set to `ECDSA`, valid values are `256`, `384` or `521`,
	// and will default to `384` if not specified.               // 曲线默认 P-384
	// If `algorithm` is set to `Ed25519`, Size is ignored.
	// If `algorithm` is set to `MLDSA`, valid values are `44`, `65` or `87`,
	// selecting the ML-DSA-44, ML-DSA-65 or ML-DSA-87 parameter set, and will
	// default to `44` if not specified.
	// No other values are allowed.
	//
	// Default sizes are subject to change. An existing key on an old default
	// is kept, so upgrading cert-manager does not re-issue the Certificate:
	// the new default applies when it is next issued. Set `size` to opt out. // 默认值变化不会单独触发重签；显式写 size 才锁定曲线
	// +optional
	Size int `json:"size,omitempty"`
}

// +kubebuilder:validation:Enum=Never;Always
type PrivateKeyRotationPolicy string

var (
	// RotationPolicyNever ...
	RotationPolicyNever PrivateKeyRotationPolicy = "Never"
	// RotationPolicyAlways ...
	RotationPolicyAlways PrivateKeyRotationPolicy = "Always"
)
```

要点有三处：

- 默认值以固定版本源码为准：v1.22.0 的注释写明 `RotationPolicy` 默认是 `Always`（v1.18.0 起）；官网 `content/docs/usage/certificate.md` 的表格仍有 `Never (default)` 的旧字样（L584-590），同一页正文 L528-535 又写 `>= v1.18.0` 默认 `Always`，阅读时应以源码与升级说明为准。
- `size` 不写时，ECDSA 默认 P-384；已有 P-256 密钥在 `Always` 下要到下次续期才会换成新默认，在 `Never` 下会被继续复用并记录 `ReusedLegacyKey` 事件（`keymanager_controller.go` L275-285）。
- `MLDSA` 受 `MLDSAPrivateKeys` 特性门控约束；触发控制器在门控关闭时不会为 ML-DSA 证书发起签发（`trigger_controller.go` L252-262）。

## 5. 密钥库口令字段（L519-607 节选）

```go
// L519-529、L533-562、L566-607（节选）
type CertificateKeystores struct {
	JKS    *JKSKeystore    `json:"jks,omitempty"`                // JKS 密钥库与信任库
	PKCS12 *PKCS12Keystore `json:"pkcs12,omitempty"`             // PKCS#12 密钥库与信任库
}

type JKSKeystore struct {
	// Create enables JKS keystore creation for the Certificate.
	// If true, a file named `keystore.jks` will be created in the target
	// Secret resource, encrypted using the password stored in
	// `passwordSecretRef` or `password`. ...
	// If the issuer provided a CA certificate, a file named `truststore.jks`
	// will also be created ...
	Create bool `json:"create"`

	// Alias specifies the alias of the key in the keystore ... default alias `certificate` ...
	Alias *string `json:"alias,omitempty"`

	// PasswordSecretRef is a reference to a non-empty key in a Secret resource
	// containing the password used to encrypt the JKS keystore.
	// Mutually exclusive with password.
	// One of password or passwordSecretRef must provide a password with a non-zero length.
	PasswordSecretRef cmmeta.SecretKeySelector `json:"passwordSecretRef,omitempty"`

	// Password provides a literal password used to encrypt the JKS keystore.
	// Mutually exclusive with passwordSecretRef.
	Password *string `json:"password,omitempty"` // #nosec G117 -- ... // 字面量口令直接出现在清单与 CRD 对象里
}

type PKCS12Keystore struct {
	Create bool `json:"create"`
	// Profile specifies the key and certificate encryption algorithms and the HMAC algorithm
	// used to create the PKCS12 keystore. Default value is `LegacyRC2` for backward compatibility.
	// ...
	// `Modern2026`: ... PBES2 with PBKDF2-HMAC-SHA-256 and AES-256-CBC.
	// The MAC algorithm is PBMAC1 with PBKDF2-HMAC-SHA-256 and HMAC-SHA256.
	// Files produced with this profile can be read by OpenSSL 3.4.0 and higher, Java 26 and higher, ...
	Profile PKCS12Profile `json:"profile,omitempty"`
	PasswordSecretRef cmmeta.SecretKeySelector `json:"passwordSecretRef,omitempty"`
	Password *string `json:"password,omitempty"` // #nosec G117 -- ...
}
```

密钥库口令有两种来源：引用 Secret（`passwordSecretRef`）或直接写字面量（`password`），二者互斥且必须给出非空口令；控制器在 `issuing/internal/secret.go` L256-288、L311-343 检查这一点。字面量口令会进入 `Certificate` 资源本身（及其备份、GitOps 仓库、etcd 中的 CRD 对象），与放在专用 Secret 中的口令暴露面不同。`profile` 只决定 `.p12` 文件的加密算法，不改变 Secret 中同时存在的未加密 `tls.key`。

## 6. 续期策略与时间窗（L626-670）

```go
// L626-670（节选）
type CertificateRenewal struct {
	// `policy` must be one of `Disabled`, `RenewBefore`.
	// +kubebuilder:validation:Enum=RenewBefore;Disabled
	Policy CertificateRenewalPolicy `json:"policy,omitempty"`    // Disabled：不自动续期；RenewBefore：按常规时间并叠加窗口

	// `windows` mentions the behavior of when the renewal must happen.
	// +listType=atomic
	// +optional
	Windows []CertificateRenewalWindows `json:"windows,omitempty"`
}

type CertificateRenewalPolicy string

const (
	CertificateRenewalPolicyRenewBefore CertificateRenewalPolicy = "RenewBefore"
	CertificateRenewalPolicyDisabled    CertificateRenewalPolicy = "Disabled"
)

// CertificateRenewalWindows is the definition for renewal windows
type CertificateRenewalWindows struct {
	// `timezone` is IANA compliant timezone. For example America/Denver.
	// If this field is not set, timezone is treated as UTC.
	// +kubebuilder:validation:MinLength=1
	// +optional
	Timezone string `json:"timezone,omitempty"`

	// `windowDuration` is how long the cron definition is active for.
	// Value must be in units accepted by Go time.ParseDuration ...
	// +kubebuilder:validation:Type=string
	// +kubebuilder:validation:Pattern="^([0-9]+(\\.[0-9]+)?(s|m|h))+$"
	// +required
	WindowDuration *metav1.Duration `json:"windowDuration,omitempty"`

	// `cron` is a cron compliant string to allow when the renewal should be allowed. ...
	Cron string `json:"cron,omitempty"`
}
```

`policy: Disabled` 使 `RenewalTime` 返回 `nil`（`renewaltime.go` L102-104），触发策略链直接判为“不需要续期”（`checks.go` L278-281）；但手工改 spec、删除 Secret 或 `cmctl renew` 这类用户动作仍可触发重新签发，官网 `certificate.md` L457-471 也写明这一点。`windows` 不替代 `renewBefore`，而是在其之上把续期时刻裁剪到某个 cron 窗口内；若窗口配置错误或找不到合适窗口，函数返回“错误 + 回退时刻”，避免证书因窗口问题永久不续期（`renewaltime.go` L169-221）。

## 7. `CertificateStatus` 与 `Issuing` 条件（L672-742、L779-805）

```go
// L672-742（节选）
type CertificateStatus struct {
	// List of status conditions to indicate the status of certificates.
	// Known condition types are `Ready` and `Issuing`.
	Conditions []CertificateCondition `json:"conditions,omitempty"`

	// LastFailureTime is set only if the latest issuance for this
	// Certificate failed and contains the time of the failure. If an
	// issuance has failed, the delay till the next issuance will be
	// calculated using formula time.Hour * 2 ^ (failedIssuanceAttempts -
	// 1). If the latest issuance has succeeded this field will be unset. // 失败退避的基准时间
	LastFailureTime *metav1.Time `json:"lastFailureTime,omitempty"`

	// The time after which the certificate stored in the secret named
	// by this resource in `spec.secretName` is valid.
	NotBefore *metav1.Time `json:"notBefore,omitempty"`

	// The expiration time of the certificate stored in the secret named
	// by this resource in `spec.secretName`.
	NotAfter *metav1.Time `json:"notAfter,omitempty"`

	// RenewalTime is the time at which the certificate will be next
	// renewed.
	// If not set, no upcoming renewal is scheduled.             // 下一次续期时刻；为空表示当前未安排续期
	RenewalTime *metav1.Time `json:"renewalTime,omitempty"`

	// The current 'revision' of the certificate as issued. ...
	Revision *int `json:"revision,omitempty"`

	// The name of the Secret resource containing the private key to be used
	// for the next certificate iteration.
	// The keymanager controller will automatically set this field if the
	// `Issuing` condition is set to `True`.
	// It will automatically unset this field when the Issuing condition is
	// not set or False.                                         // next-private-key 临时 Secret 名，签发结束即清空
	NextPrivateKeySecretName *string `json:"nextPrivateKeySecretName,omitempty"`

	// The number of continuous failed issuance attempts up till now. ...
	FailedIssuanceAttempts *int `json:"failedIssuanceAttempts,omitempty"`

	// ACME stores information that is fetched from the ACME CA server.
	ACME *CertificateACMEStatus `json:"acme,omitempty"`
}
```

`Issuing` 条件（L779-805 的常量注释）列出会触发续期的典型原因：Secret 不存在、数据无法解码、私钥与证书公钥不匹配、当前 Secret 内容与当前 `CertificateRequest` 不一致、配置与 Secret 中证书不匹配；该条件也可被外部主体手工加上以强制重签，签发完成后由 issuing 控制器移除。`status.renewalTime` 由 readiness 控制器写入（`readiness_controller.go` L256-290），触发控制器读取它安排下一次重新入队（`trigger_controller.go` L230-234）。

## 8. ARI 状态结构（L861-909）

```go
// L861-909
type CertificateACMEStatus struct {
	// ARI stores the ACME Renewal Information that is fetched from the ACME server
	// in accordance with RFC 9773. This is only populated if the ARI feature gate is enabled.
	// +optional
	ARI *CertificateACMEARIStatus `json:"ari,omitempty"`
}

type CertificateACMEARIStatus struct {
	// SuggestedWindow is the suggested renewal window as returned by the ACME server in accordance with RFC 9773.
	SuggestedWindow *ACMERenewalWindow `json:"suggestedWindow,omitempty"`
	// ExplanationURL is a human-readable URL ...
	ExplanationURL string `json:"explanationURL,omitempty"`
	// LastChecked is the time at which the ACME server was last checked for renewal information.
	LastChecked *metav1.Time `json:"lastChecked,omitempty"`
	// NextCheck is the time at which the ACME server will next be checked for renewal information.
	NextCheck *metav1.Time `json:"nextCheck,omitempty"`
	// LastError is the last error encountered when checking the ACME server for renewal information, if any.
	LastError string `json:"lastError,omitempty"`

	// CertID is the ARI CertID (RFC 9773) of the certificate this renewal information was
	// fetched for. This is used to determine if we need to re-fetch the renewal information
	// as changed cert id means that ARI fetched before is stale.
	// +optional
	CertID string `json:"certID,omitempty"`
}

type ACMERenewalWindow struct {
	// Start is the start of the suggested renewal window.
	// +required
	Start *metav1.Time `json:"start"`
	// End is the end of the suggested renewal window.
	// +required
	End *metav1.Time `json:"end"`
}
```

`CertID` 绑定“这份 ARI 信息是对当前 Secret 里哪张证书取的”；证书一旦续期更换，CertID 变化，旧窗口不会被误用到新证书上。`gatherer.go` L328-353 与 `readiness_controller.go` L394-406 都用它做陈旧性判断。该状态存放在 `Certificate` 对象的 `status` 子资源里，任何能读 `certificates` 资源的主体都能读到窗口与错误信息，但其中不含私钥或证书正文。
