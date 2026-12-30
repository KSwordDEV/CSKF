# 拆解注释 01：密封配置、barrier、keyring 与 seal 包

本篇围绕 OpenBao 标签 `v2.7.4`（lightweight commit tag，解引用提交 `d4c90227aed1b223f313500d5aaccef7c39fdc3f`，提交日期 2026-12-17）的密封概念文档、`seal` 配置段、`internal/vault/barrier` 包的接口与 AES-GCM 实现、`internal/vault/seal` 包的封装类型、`internal/vault/storage_access.go` 的存储访问分流以及版本声明与入口文件，节选 27 处上游原文并逐段说明。所有路径相对归档目录 `上游原文/openbao-v2.7.4/`，代码块按 1-based 闭区间逐行抽取，未改动任何字符。全部内容为静态阅读，未安装、未编译、未启动或执行 OpenBao、Go 工具链、任何依赖或测试，未运行任何服务、API 调用或密封操作，结论未执行、未实测。

## 一、概念文档与 seal 配置声明

### 1. concepts/seal.mdx：三层密钥关系与 Shamir 密封

原文件 `website/content/docs/concepts/seal.mdx` L21-49：
```mdx
## Why?

The data stored by OpenBao is encrypted. OpenBao needs the _encryption key_ in order
to decrypt the data. The encryption key is also stored with the data
(in the _keyring_), but encrypted with another encryption key known as the _root key_.

Therefore, to decrypt the data, OpenBao must decrypt the encryption key
which requires the root key. Unsealing is the process of getting access to
this root key. The root key is stored alongside all other OpenBao data,
but is encrypted by yet another mechanism: the unseal key.

To recap: most OpenBao data is encrypted using the encryption key in the keyring;
the keyring is encrypted by the root key; and the root key is encrypted by
the unseal key.

## Shamir seals

![Shahir seals](/img/openbao-shamir-seal.png)

The default OpenBao config uses a Shamir seal. Instead of distributing the unseal
key as a single key to an operator, OpenBao uses an algorithm known as
[Shamir's Secret Sharing](https://en.wikipedia.org/wiki/Shamir%27s_Secret_Sharing)
to split the key into shares. A certain threshold of shares is required to
reconstruct the unseal key, which is then used to decrypt the root key.

This is the _unseal_ process: the shares are added one at a time (in any
order) until enough shares are present to reconstruct the key and
decrypt the root key.

```

文档把密钥关系写成三层：数据由 keyring 中的加密密钥加密，keyring 由 root key 加密，root key 再由 unseal key 加密，因此“解封”被定义为取得 root key 的过程，而不是直接解密数据。默认配置使用 Shamir 密封，把 unseal key 拆成若干 share，达到阈值才能重建；文档明确 share 可以任意顺序逐个提交。这一层是本专题所有代码路径的语义前提：`barrier` 只负责用 root key 解开 keyring，真正的分片重组发生在 seal 层，两者在 `internal/vault/seal_manager.go` 中被串起来。检测上，“share 逐个提交、阈值未满不报错”意味着观测方看到的是多次未完成请求，而不是一次失败。

### 2. concepts/seal.mdx：Auto unseal 与 recovery key 的授权边界

原文件 `website/content/docs/concepts/seal.mdx` L93-137：
```mdx
## Auto unseal

Auto Unseal was developed to aid in reducing the operational complexity of
keeping the unseal key secure. This feature delegates the responsibility of
securing the unseal key from users to a trusted device or service. At startup
OpenBao will connect to the device or service implementing the seal and ask it
to decrypt the root key OpenBao read from storage.

![Auto Unseal](/img/openbao-auto-unseal.png)

There are certain operations in OpenBao besides unsealing that
require a quorum of users to perform, e.g. generating a root token. When
using a Shamir seal the unseal keys must be provided to authorize these
operations. When using Auto Unseal these operations require _recovery
keys_ instead.

Just as the initialization process with a Shamir seal yields unseal keys,
initializing with an Auto Unseal yields recovery keys.

It is still possible to seal an OpenBao node using the API. In this case OpenBao
will remain sealed until restarted, or the unseal API is used, which with Auto
Unseal requires the recovery key fragments instead of the unseal key fragments
that would be provided with Shamir. The process remains the same.

For a list of examples and supported providers, please see the
[seal documentation](../configuration/seal/index.mdx).

:::info

**Warning:** Recovery keys cannot decrypt the root key, and thus are not
sufficient to unseal OpenBao if the Auto Unseal mechanism isn't working. They
are purely an authorization mechanism.  Using Auto Unseal
creates a strict OpenBao lifecycle dependency on the underlying seal mechanism.
This means that if the seal mechanism (such as the Cloud KMS key) becomes unavailable,
or deleted before the seal is migrated, then there is no ability to recover
access to the OpenBao cluster until the mechanism is available again. **If the seal
mechanism or its keys are permanently deleted, then the OpenBao cluster cannot be recovered, even
from backups.**
To mitigate this risk, we recommend careful controls around management of the seal
mechanism, for example using
[AWS Service Control Policies](https://docs.aws.amazon.com/organizations/latest/userguide/orgs_manage_policies_scps.html)
or similar. 

:::

```

Auto Unseal 把 root key 的解密委托给外部设备或服务，启动时由 OpenBao 主动请求该机制解密从存储读到的 root key。文档同时说明：需要“法定人数”的操作（例如生成根令牌）在 Shamir 密封下用 unseal key 授权，在 Auto Unseal 下改用 recovery key；并用加粗警告写明 recovery key 不能解密 root key，因此在 seal 机制失效时不足以解封，若 KMS 密钥被永久删除则集群即使有备份也无法恢复。这段声明直接对应 `internal/vault/seal_autoseal.go` 中 `RecoveryKeySupported` 与 `VerifyRecoveryKey` 的实现边界，也解释了为什么恢复路径与解封路径在代码里是两条不同的调用链。

### 3. concepts/seal.mdx：recovery key 的生成时机与初始化参数

原文件 `website/content/docs/concepts/seal.mdx` L138-178：
```mdx
## Recovery key

When OpenBao is initialized while using an HSM or KMS, rather than unseal keys
being returned to the operator, recovery keys are returned. These are generated
from an internal recovery key that is split via Shamir's Secret Sharing, similar
to OpenBao's treatment of unseal keys when running without an HSM or KMS.

Details about initialization and rotation follow. When performing an operation
that uses recovery keys, such as `generate-root`, selection of the recovery
keys for this purpose, rather than the barrier unseal keys, is automatic.

:::info

Recovery key generation using auto-unseal [can be delayed](../api/system/init.mdx)
until after initialization by setting `recovery_shares=0` on the call to
`sys/init`. Generating them later requires a root or policy with `sudo` access
to the [`sys/rotate/recovery` endpoints](../api/system/rotate/init.mdx).

**Just don't forget to generate them well before you need them!**

:::

### Initialization

When initializing, the split is performed according to the following CLI flags
and their API equivalents in the [/sys/init](../api/system/init.mdx) endpoint:

- `recovery-shares`: The number of shares into which to split the recovery
  key. This value is equivalent to the `recovery_shares` value in the API
  endpoint.
- `recovery-threshold`: The threshold of shares required to reconstruct the
  recovery key. This value is equivalent to the `recovery_threshold` value in
  the API endpoint.
- `recovery-pgp-keys`: The PGP keys to use to encrypt the returned recovery
  key shares. This value is equivalent to the `recovery_pgp_keys` value in the
  API endpoint, although as with `pgp_keys` the object in the API endpoint is
  an array, not a string.

Additionally, OpenBao will refuse to initialize if the option has not been set to
generate a key, and no key is found.

```

文档说明使用 HSM/KMS 初始化时返回的是 recovery key 而非 unseal key，它由内部 recovery key 经 Shamir 拆分得到；`generate-root` 之类需要恢复密钥的操作会自动选用 recovery key。值得登记的是“可以延迟生成”这一条：`sys/init` 传 `recovery_shares=0` 时先不生成，之后必须用 root 或具备 `sudo` 的策略调用 `sys/rotate/recovery` 端点补生成，文档用加粗句子提醒不要等到需要时才生成。文档还写明若未设置生成选项且找不到密钥，OpenBao 会拒绝初始化。这一条与 `internal/vault/init.go` 中 recovery 配置校验、以及 `rotate.go` 的 `rotateRecoveryNoKeyShares` 分支相互印证。

### 4. configuration/seal/index.mdx：v2.6.0 起外部 KMS 插件与 v2.7.0 内置机制插件化

原文件 `website/content/docs/configuration/seal/index.mdx` L44-62：
```mdx
## Plugins

Starting with OpenBao v2.6.0, Auto Unseal mechanisms not built into
OpenBao may be installed as external KMS plugins via the [plugin
system](../../plugins/index.mdx).

:::warning

In OpenBao v2.7.0, many mechanisms that were previously
built-in will not be included in the standalone binary anymore
and remain available only as plugins. See the [deprecation
notice](/community/deprecation#vendor-specific-built-in-auto-unseal-mechanisms)
for details.

:::

To get started, register a plugin of type `kms` via [declarative plugin
configuration](../plugins.mdx) along with the `seal` stanza:

```

配置文档写明：自 v2.6.0 起，非内置的 Auto Unseal 机制可以经插件系统以 `kms` 类型插件安装；v2.7.0 的警告框进一步说明许多原先内置的机制不再随独立二进制分发，只以插件形式提供，并指向社区弃用说明页。随后的句子要求通过声明式插件配置注册 `kms` 插件并配合 `seal` 段使用。对静态分析而言，这意味着 v2.7.4 归档中的 seal 实现代码只能覆盖内置路径，外部 KMS 行为取决于插件，代码内不可见；`internal/vault/seal_autoseal.go` 里的健康检查与 `UpgradeKeys` 是对插件接口的通用封装，不含具体厂商语义。

### 5. configuration/seal/index.mdx：Auto Seal 健康检查的四个默认值

原文件 `website/content/docs/configuration/seal/index.mdx` L90-112：
```mdx
## Health Checks

When using an Auto Seal, OpenBao periodically performs a seal health check,
encrypting and decrypting a small, randomized payload via the seal mechanism.
When the health check fails, OpenBao emits warnings to the server logs,
notifying operators of a broken Auto Seal early before it is next required to
unseal the instance again.

The following `seal` stanza options allow tweaking the health check. This is
primarily useful when the chosen plugin does not play well with the defaults.

- `health_check_enabled` `(bool: true)` - Enable/disable the periodic health
  check.
- `health_check_timeout` `(duration: "1m")` - The timeout that a single health
  check operation is constrained to.
- `health_check_interval` `(duration: "10m")` - The interval that health checks
  run at under normal circumstances.
- `health_check_interval_unhealthy` `(duration: "1m")` - The interval that
  health checks start running at after a failed health check. On the next
  successful health check, the interval resets back to `health_check_interval`.

The above options use [duration format strings](../../concepts/duration-format.mdx)
to configure durations.
```

文档给出 Auto Seal 的周期性健康检查语义：对一小段随机负载做加密再解密，失败时在服务端日志发出警告，以便在下次真正需要解封前尽早发现 seal 机制损坏。四个可调参数及其默认值是本专题引用的关键数值：`health_check_enabled` 默认 true、`health_check_timeout` 默认 `1m`、`health_check_interval` 默认 `10m`、`health_check_interval_unhealthy` 默认 `1m`，且下一次成功后间隔会恢复为 `health_check_interval`。这些默认值与 `internal/vault/seal_autoseal.go` 的 `StartHealthCheck` 实现对应，检测方可以把日志中的健康检查告警频率与这些间隔对照，判断外部 KMS 的可用性抖动。

## 二、barrier 接口、存储路径与错误边界

### 6. barrier.go：六个错误常量与可识别的错误文本

原文件 `internal/vault/barrier/barrier.go` L15-42：
```go
var (
	// ErrBarrierSealed is returned if an operation is performed on
	// a sealed barrier. No operation is expected to succeed before unsealing
	//nolint:staticcheck // Vault is a proper name
	ErrBarrierSealed = errors.New("Vault is sealed")

	// ErrNamespaceSealed is returned if an operation is performed
	// on a sealed namespace barrier.
	// No operation is expected to succeed before unsealing
	ErrNamespaceSealed = errors.New("namespace is sealed")

	// ErrBarrierAlreadyInit is returned if the barrier is already
	// initialized. This prevents a re-initialization.
	//nolint:staticcheck // Vault is a proper name
	ErrBarrierAlreadyInit = errors.New("Vault is already initialized")

	// ErrBarrierNotInit is returned if a non-initialized barrier
	// is attempted to be unsealed.
	//nolint:staticcheck // Vault is a proper name
	ErrBarrierNotInit = errors.New("Vault is not initialized")

	// ErrBarrierInvalidKey is returned if the Unseal key is invalid
	ErrBarrierInvalidKey = errors.New("unseal failed, invalid key")

	// ErrPlaintextTooLarge is returned if a plaintext is offered for encryption
	// that is too large to encrypt in memory
	ErrPlaintextTooLarge = errors.New("plaintext value too large")
)
```

这六个错误是 barrier 层的可观测边界：`ErrBarrierSealed`（文本 `Vault is sealed`）、`ErrNamespaceSealed`（`namespace is sealed`）、`ErrBarrierAlreadyInit`（`Vault is already initialized`）、`ErrBarrierNotInit`（`Vault is not initialized`）、`ErrBarrierInvalidKey`（`unseal failed, invalid key`）与 `ErrPlaintextTooLarge`（`plaintext value too large`）。其中三个带 `//nolint:staticcheck // Vault is a proper name` 注释，说明文本沿用 Vault 命名是有意为之。HTTP 层会按错误类型映射状态码（见 `internal/http/sys_seal.go` 与命名空间解封端点），因此这些字符串是判断“密封状态”“密钥错误”“尚未初始化”三类情形的最直接判据；但同一错误也可能来自内部路径，观测时需结合请求路径区分。

### 7. barrier.go：keyring、root key 与系统前缀的存储路径常量

原文件 `internal/vault/barrier/barrier.go` L44-93：
```go
const (
	// KeyringPath is the location of the keyring data. This is encrypted
	// by the root key.
	KeyringPath = "core/keyring"

	// KeyringUpgradePrefix is the path used to store keyring update entries.
	// When running in HA mode, the active instance will install the new key
	// and re-write the keyring. Standby instances need an upgrade path from
	// key N to N+1. They cannot just use the root key because in the event
	// of a rotation, that root key can no longer decrypt the keyring.
	// When key N+1 is installed, we create an entry at "prefix/N" which uses
	// encryption key N to provide the N+1 key. The standby instances scan
	// for this periodically and refresh their keyring. The upgrade keys
	// are deleted after a few minutes, but this provides enough time for the
	// standby instances to upgrade without causing any disruption.
	KeyringUpgradePrefix = "core/upgrade/"

	// RootKeyPath is the location of the root key. This is encrypted
	// by the latest key in the keyring. This is only used by standby instances
	// to handle the case of a rotation. If the active instance does a rotation,
	// the standby instances can no longer reload the keyring since they
	// have the old root key. This key can be decrypted if you have the
	// keyring to discover the new root key. The new root key is then
	// used to reload the keyring itself.
	RootKeyPath = "core/root-key"

	// LegacyRootKeyPath is the former value of RootKeyPath and is replaced
	// on initialization or rotation.
	LegacyRootKeyPath = "core/master"

	// ShamirKekPath is used with Shamir in v1.3+ to store a copy of the
	// unseal key behind the barrier. As with RootKeyPath this is primarily
	// used by standbys to handle rotations. It also comes into play when
	// restoring raft snapshots.
	ShamirKekPath = "core/shamir-kek"

	// SystemBarrierPrefix is the prefix used for the
	// system logical backend.
	SystemBarrierPrefix = "sys/"

	// NamespacePrefix is the prefix to the UUID of a namespace
	// used in the barrier view for the namespace-owned backends.
	NamespacePrefix = "namespaces/"
)

const (
	// CredentialBarrierPrefix is the prefix to the UUID used in the
	// barrier view for the credential backends.
	CredentialBarrierPrefix = "auth/"
)
```

这组常量决定了物理存储里哪些键属于密封边界：`KeyringPath = "core/keyring"`（由 root key 加密）、`KeyringUpgradePrefix = "core/upgrade/"`（HA 模式下给 standby 的 N→N+1 升级路径，几分钟后删除）、`RootKeyPath = "core/root-key"`（由 keyring 当前密钥加密，供 standby 在轮换后重新加载 keyring）、`LegacyRootKeyPath = "core/master"`（初始化或轮换时被替换的旧路径）、`ShamirKekPath = "core/shamir-kek"`（v1.3+ 在 barrier 后存一份 unseal key）、以及 `SystemBarrierPrefix = "sys/"`、`NamespacePrefix = "namespaces/"` 与单独一组 `CredentialBarrierPrefix = "auth/"`。注释明确这些条目“主要供 standby 处理轮换”，也是 raft 快照恢复时会用到的路径，因此在存储层做键名审计时，这几个键的写入时间与轮换事件高度相关。

### 8. barrier.go：SecurityBarrierCore 接口前半段的语义约束

原文件 `internal/vault/barrier/barrier.go` L95-150：
```go
type SecurityBarrierCore interface {
	// Initialized checks if the barrier has been initialized
	// and has a root key set.
	Initialized(ctx context.Context) (bool, error)

	// Initialize works only if the barrier has not been initialized
	// and makes use of the given root key.  When sealKey is provided
	// it's because we're using a new-style Shamir seal, and rootKey
	// is to be stored using sealKey to encrypt it.
	Initialize(ctx context.Context, rootKey []byte, sealKey []byte) error

	// StoreShamirKEK stores the Shamir key-encryption key in the barrier's
	// namespace. If sealKey is empty, the operation is a no-op.
	StoreShamirKEK(ctx context.Context, sealKey []byte) error

	// GenerateKey is used to generate a new key
	GenerateKey() ([]byte, error)

	// KeyLength is used to sanity check a key
	KeyLength() (int, int)

	// Sealed checks if the barrier has been unlocked yet. The Barrier
	// is not expected to be able to perform any CRUD until it is unsealed.
	Sealed() bool

	// Unseal is used to provide the unseal key which permits the barrier
	// to be unsealed. If the key is not correct, the barrier remains sealed.
	Unseal(ctx context.Context, key []byte) error

	// VerifyRoot is used to check if the given key matches the root key
	VerifyRoot(key []byte) error

	// SetRootKey is used to directly set a new root key. This is used in
	// replicated scenarios due to the chicken and egg problem of reloading the
	// keyring from disk before we have the root key to decrypt it.
	SetRootKey(key []byte) error

	// ReloadKeyring is used to re-read the underlying keyring.
	// This is used for HA deployments to ensure the latest keyring
	// is present in the leader.
	ReloadKeyring(ctx context.Context) error

	// ReloadRootKey is used to re-read the underlying root key.
	// This is used for HA deployments to ensure the latest root key
	// is available for keyring reloading.
	ReloadRootKey(ctx context.Context) error

	// Seal is used to re-seal the barrier. This requires the barrier to
	// be unsealed again to perform any further operations.
	Seal() error

	// Rotate is used to create a new encryption key. All future writes
	// should use the new key, while old values should still be decryptable.
	Rotate(ctx context.Context) (uint32, error)

	// CreateUpgrade creates an upgrade path key to the given term from the previous term
```

`SecurityBarrierCore` 把“是否已初始化”“是否已解封”显式分成两个状态：`Initialized` 检查 barrier 是否已有 root key，`Sealed` 表示未解封前不应有任何 CRUD 成功。`Initialize(ctx, rootKey, sealKey)` 的注释说明 sealKey 非空代表使用新式 Shamir 密封，root key 将用 sealKey 加密后存放在 barrier 内；`StoreShamirKEK` 在 sealKey 为空时是空操作。`SetRootKey` 的注释点出复制场景下的“先有鸡还是先有蛋”问题——必须先设置 root key 才能从磁盘重新加载 keyring；`ReloadKeyring`/`ReloadRootKey` 则服务于 HA 部署让 leader 持有最新密钥。接口注释还写明 `Rotate` 之后新写入使用新 term 的密钥而旧值仍可解密，这是 keyring 保留历史 term 的原因。

## 三、keyring 结构、增删与轮换配置

### 9. keyring.go：轮换上下限、默认配置与 Keyring/Key 结构

原文件 `internal/vault/barrier/keyring.go` L17-64：
```go
const (
	// 10% shy of the NIST recommended maximum, leaving a buffer to account for
	// tracking losses.
	AbsoluteOperationMaximum = int64(3_865_470_566)
	AbsoluteOperationMinimum = int64(1_000_000)
	MinimumRotationInterval  = 24 * time.Hour
)

var defaultRotationConfig = KeyRotationConfig{
	MaxOperations: AbsoluteOperationMaximum,
}

// Keyring is used to manage multiple encryption keys used by
// the barrier. New keys can be installed and each has a sequential term.
// The term used to encrypt a key is prefixed to the key written out.
// All data is encrypted with the latest key, but storing the old keys
// allows for decryption of keys written previously. Along with the encryption
// keys, the keyring also tracks the root key. This is necessary so that
// when a new key is added to the keyring, we can encrypt with the root key
// and write out the new keyring.
type Keyring struct {
	rootKey        []byte
	keys           map[uint32]*Key
	activeTerm     uint32
	rotationConfig KeyRotationConfig
}

// EncodedKeyring is used for serialization of the keyring
type EncodedKeyring struct {
	RootKey        []byte `json:"MasterKey"`
	Keys           []*Key
	RotationConfig KeyRotationConfig
}

// Key represents a single term, along with the key used.
type Key struct {
	Term        uint32
	Version     int
	Value       []byte
	InstallTime time.Time
	Encryptions uint64 `json:"encryptions,omitempty"`
}

type KeyRotationConfig struct {
	Disabled      bool
	MaxOperations int64
	Interval      time.Duration
}
```

三个常量是自动轮换的硬边界：`AbsoluteOperationMaximum = int64(3_865_470_566)`，注释说明它比 NIST 建议上限低约 10% 以留出计数丢失的缓冲；`AbsoluteOperationMinimum = int64(1_000_000)`；`MinimumRotationInterval = 24 * time.Hour`。默认轮换配置只设置 `MaxOperations` 为上限值，即默认既不按时间轮换也把操作数阈值放在最高档。`Keyring` 保存 rootKey、按 term 索引的 keys、activeTerm 与 rotationConfig；序列化用的 `EncodedKeyring` 把 root key 字段命名为 `MasterKey`（JSON 兼容旧名），`Key` 记录 term、version、value、安装时间与 `Encryptions` 计数。术语 term 被写成密文前缀，这是解密时能定位密钥的前提。

### 10. keyring.go：AddKey 的冲突检查、activeTerm 更新与旧 term 计数清零

原文件 `internal/vault/barrier/keyring.go` L103-154：
```go
func (k *Keyring) AddKey(key *Key) (*Keyring, error) {
	// Ensure there is no conflict
	if exist, ok := k.keys[key.Term]; ok {
		if !bytes.Equal(key.Value, exist.Value) {
			return nil, fmt.Errorf("conflicting key for term %d already installed", key.Term)
		}
		return k, nil
	}

	// Add a time if none
	if key.InstallTime.IsZero() {
		key.InstallTime = time.Now()
	}

	// Make a new keyring
	clone := k.Clone()

	// Install the new key
	clone.keys[key.Term] = key

	// Update the active term if newer
	if key.Term > clone.activeTerm {
		clone.activeTerm = key.Term
	}

	// Zero out encryption estimates for previous terms
	for term, key := range clone.keys {
		if term != clone.activeTerm {
			key.Encryptions = 0
		}
	}

	return clone, nil
}

// RemoveKey removes a key from the keyring
func (k *Keyring) RemoveKey(term uint32) (*Keyring, error) {
	// Ensure this is not the active key
	if term == k.activeTerm {
		return nil, errors.New("cannot remove active key")
	}

	// Check if this term does not exist
	if _, ok := k.keys[term]; !ok {
		return k, nil
	}

	// Delete the key
	clone := k.Clone()
	delete(clone.keys, term)
	return clone, nil
}
```

`AddKey` 先做冲突检查：同 term 已存在且值不同则返回 `conflicting key for term %d already installed`，值相同则直接返回原 keyring（幂等）。安装时间为零时补当前时间；随后克隆 keyring、写入新 key，只有当 `key.Term > clone.activeTerm` 时才提升 activeTerm。关键细节是末尾的循环：除 activeTerm 之外的所有 term 的 `Encryptions` 被清零，这意味着轮换后旧 term 的加密计数不再参与自动轮换判定，只有当前 term 的累计值有意义。`RemoveKey` 拒绝删除 active key（`cannot remove active key`），term 不存在时返回原 keyring。两处都返回克隆对象，说明 keyring 在并发读路径上按不可变快照处理。

### 11. keyring.go：Zeroize 与 KeyRotationConfig.Sanitize 的取值夹逼

原文件 `internal/vault/barrier/keyring.go` L225-261：
```go
func (k *Keyring) Zeroize(keysToo bool) {
	if k == nil {
		return
	}
	if k.rootKey != nil {
		clear(k.rootKey)
	}
	if !keysToo || k.keys == nil {
		return
	}
	for _, key := range k.keys {
		clear(key.Value)
	}
}

func (c KeyRotationConfig) Clone() KeyRotationConfig {
	clone := KeyRotationConfig{
		MaxOperations: c.MaxOperations,
		Interval:      c.Interval,
		Disabled:      c.Disabled,
	}

	clone.Sanitize()
	return clone
}

func (c *KeyRotationConfig) Sanitize() {
	if c.MaxOperations == 0 || c.MaxOperations > AbsoluteOperationMaximum {
		c.MaxOperations = AbsoluteOperationMaximum
	}
	if c.MaxOperations < AbsoluteOperationMinimum {
		c.MaxOperations = AbsoluteOperationMinimum
	}
	if c.Interval > 0 && c.Interval < MinimumRotationInterval {
		c.Interval = MinimumRotationInterval
	}
}
```

`Zeroize(keysToo bool)` 在 keyring 为 nil 时直接返回；总是用 `clear` 清零 rootKey，只有在 `keysToo` 为真且 keys 非 nil 时才逐个清零各 term 的 key 值——重新密封（`Seal`）会调用 `Zeroize(true)`，而只清 root key 的场景保留历史密钥。`Clone` 先复制三个字段再调用 `Sanitize`，因此克隆出的配置一定是合法值。`Sanitize` 的夹逼顺序值得注意：`MaxOperations` 为 0 或超过上限时先被拉到上限，随后若低于下限再拉到下限；`Interval` 只有在大于 0 且小于 `MinimumRotationInterval` 时才被抬到 24 小时，即“0 表示不按时间轮换”不会被改写。写入路径与 API 层校验（`logical_system_rotate.go`）形成双重约束。

## 四、AESGCM barrier：常量、结构、初始化与持久化

### 12. aes_gcm.go：term/版本常量、自动轮换检查间隔与指标名

原文件 `internal/vault/barrier/aes_gcm.go` L30-67：
```go
const (
	// initialKeyTerm is the hard coded initial key term. This is
	// used only for values that are not encrypted with the keyring.
	initialKeyTerm = 1

	// termSize the number of bytes used for the key term.
	termSize = 4

	// AutoRotateCheckInterval is used as a timestep between
	// automatic barrier key rotation checks.
	AutoRotateCheckInterval = 5 * time.Minute
	legacyRotateReason      = "legacy rotation"

	// The keyring is persisted before the root key.
	keyringTimeout = 1 * time.Second

	// oneYear is the duration after which we deem keyring term 'legacy'.
	oneYear = 24 * 365 * time.Hour
)

// Versions of the AESGCM storage methodology
const (
	AESGCMVersion1 = 0x1
	AESGCMVersion2 = 0x2
)

// Validate AESGCMBarrier satisfies SecurityBarrier interface
var (
	_ SecurityBarrier              = &AESGCMBarrier{}
	_ TransactionalSecurityBarrier = &TransactionalAESGCMBarrier{}
	_ SecurityBarrierTransaction   = &AESGCMBarrierTransaction{}
)

// Barrier operation metrics.
var (
	barrierEncryptsMetric  = []string{"barrier", "estimated_encryptions"}
	BarrierRotationsMetric = []string{"barrier", "auto_rotation"}
)
```

这组常量决定密文布局与轮换节奏：`initialKeyTerm = 1`（仅用于不经 keyring 加密的值）、`termSize = 4`（term 占 4 字节）、`AutoRotateCheckInterval = 5 * time.Minute`、`legacyRotateReason = "legacy rotation"`、`keyringTimeout = 1 * time.Second`（注释说明 keyring 先于 root key 持久化）与 `oneYear = 24 * 365 * time.Hour`。存储格式版本只有 `AESGCMVersion1 = 0x1` 与 `AESGCMVersion2 = 0x2` 两个值。接口断言显示 `AESGCMBarrier` 同时满足 `SecurityBarrier`、`TransactionalSecurityBarrier` 与 `SecurityBarrierTransaction`。两个指标名 `barrier/estimated_encryptions` 与 `barrier/auto_rotation` 是观测自动轮换是否触发的直接计数。

### 13. aes_gcm.go：AESGCMBarrier 结构中的密封状态、AEAD 缓存与计数

原文件 `internal/vault/barrier/aes_gcm.go` L74-103：
```go
type AESGCMBarrier struct {
	backend    physical.Backend
	namespace  *namespace.Namespace
	metaPrefix string

	l        sync.RWMutex
	sealed   bool
	readOnly atomic.Bool

	// keyring is used to maintain all of the encryption keys, including
	// the active key used for encryption, but also prior keys to allow
	// decryption of keys encrypted under previous terms.
	keyring *Keyring

	// cache is used to reduce the number of AEAD constructions we do
	cache     map[uint32]cipher.AEAD
	cacheLock sync.RWMutex

	// currentAESGCMVersionByte is prefixed to a message to allow for
	// future versioning of barrier implementations. It's var instead
	// of const to allow for testing
	currentAESGCMVersionByte byte

	initialized atomic.Bool

	UnaccountedEncryptions *atomic.Int64
	// Used only for testing
	RemoteEncryptions     *atomic.Int64
	totalLocalEncryptions *atomic.Int64
}
```

结构里与信任边界直接相关的是 `sealed bool`（受 `l sync.RWMutex` 保护）、`readOnly atomic.Bool`、可空的 `keyring *Keyring` 以及按 term 缓存 AEAD 的 `cache map[uint32]cipher.AEAD`。注释说明缓存的目的是减少 AEAD 构造次数；`currentAESGCMVersionByte` 被声明为 var 而非 const，以便测试改写版本字节。`initialized atomic.Bool` 让 `Initialized` 的重复调用不必每次读物理存储。三个计数器 `UnaccountedEncryptions`、`RemoteEncryptions`（仅测试用）与 `totalLocalEncryptions` 共同支撑自动轮换的估算，其中未入账的加密次数会在 `persistEncryptions` 中被合并回 keyring。

### 14. aes_gcm.go：NewAESGCMBarrier 的默认密封态与命名空间前缀

原文件 `internal/vault/barrier/aes_gcm.go` L142-183：
```go
func NewAESGCMBarrier(storage physical.Backend, ns *namespace.Namespace) SecurityBarrier {
	b := &AESGCMBarrier{
		backend:                  storage,
		namespace:                cmp.Or(ns, namespace.RootNamespace),
		sealed:                   true,
		cache:                    make(map[uint32]cipher.AEAD),
		currentAESGCMVersionByte: byte(AESGCMVersion2),
		UnaccountedEncryptions:   &atomic.Int64{},
		RemoteEncryptions:        &atomic.Int64{},
		totalLocalEncryptions:    &atomic.Int64{},
	}

	if ns != nil && ns.UUID != namespace.RootNamespaceUUID {
		b.metaPrefix = path.Join(NamespacePrefix, ns.UUID) + "/"
	}

	if _, ok := storage.(physical.TransactionalBackend); ok {
		return &TransactionalAESGCMBarrier{
			b,
		}
	}

	return b
}

// Initialized checks if the barrier has been initialized
// and has a root key set.
func (b *AESGCMBarrier) Initialized(ctx context.Context) (bool, error) {
	if b.initialized.Load() {
		return true, nil
	}

	// Read the keyring file
	entry, err := b.backend.Get(ctx, b.metaPrefix+KeyringPath)
	if err != nil {
		return false, fmt.Errorf("failed to check for initialization: %w", err)
	}

	initialized := entry != nil
	b.initialized.Store(initialized)
	return initialized, nil
}
```

构造函数把 `sealed` 初始化为 true——即新建的 barrier 一律处于密封态，必须显式解封；默认版本字节为 `AESGCMVersion2`。命名空间参数为 nil 时回退到根命名空间，只有当传入的命名空间 UUID 不是根 UUID 时才设置 `metaPrefix = path.Join(NamespacePrefix, ns.UUID) + "/"`，这使子命名空间的 keyring 与 root key 与根命名空间在物理存储上隔离。若底层物理后端实现 `physical.TransactionalBackend`，则返回包了一层的 `TransactionalAESGCMBarrier`。`Initialized` 先读原子标志，未命中时读 `metaPrefix+KeyringPath` 是否存在，并把结果缓存，因此“是否已初始化”在存储层等价于“`core/keyring` 键是否存在”。

### 15. aes_gcm.go：Initialize 的密钥长度校验、Term 1 安装与 Shamir KEK 落盘

原文件 `internal/vault/barrier/aes_gcm.go` L187-239：
```go
func (b *AESGCMBarrier) Initialize(ctx context.Context, key, sealKey []byte) error {
	// Verify the key size
	min, max := b.KeyLength()
	if len(key) < min || len(key) > max {
		return fmt.Errorf("key size must be %d or %d", min, max)
	}

	// Check if already initialized
	if alreadyInit, err := b.Initialized(ctx); err != nil {
		return err
	} else if alreadyInit {
		return ErrBarrierAlreadyInit
	}

	// Generate encryption key
	encrypt, err := b.GenerateKey()
	if err != nil {
		return fmt.Errorf("failed to generate encryption key: %w", err)
	}

	// Create a new keyring, install the keys
	keyring := NewKeyring()
	keyring = keyring.SetRootKey(key)
	keyring, err = keyring.AddKey(&Key{
		Term:    1,
		Version: 1,
		Value:   encrypt,
	})
	if err != nil {
		return fmt.Errorf("failed to create keyring: %w", err)
	}

	err = b.persistKeyring(ctx, keyring)
	if err != nil {
		return err
	}

	if len(sealKey) > 0 {
		primary, err := b.aeadFromKey(encrypt)
		if err != nil {
			return err
		}

		if err = b.putInternal(ctx, b.backend, 1, primary, &logical.StorageEntry{
			Key:   b.metaPrefix + ShamirKekPath,
			Value: sealKey,
		}); err != nil {
			return fmt.Errorf("failed to store new seal key: %w", err)
		}
	}

	return nil
}
```

`Initialize` 先用 `KeyLength()` 校验 root key 长度，不在 [min,max] 内返回 `key size must be %d or %d`；再检查是否已初始化，已初始化则返回 `ErrBarrierAlreadyInit`，从而阻断重复初始化。随后生成加密密钥、构造新 keyring、安装 `Term: 1, Version: 1` 的密钥并 `persistKeyring`。若 `sealKey` 非空，则用刚生成的加密密钥构造 AEAD，把 sealKey 以 `metaPrefix + ShamirKekPath` 写入 barrier 内部，失败时返回 `failed to store new seal key`。这一段是“root key 与 unseal key 同时落盘”的唯一入口，也解释了为什么 Shamir 模式下 standby 能通过 `core/shamir-kek` 处理轮换。

### 16. aes_gcm.go：persistKeyringInternal 的加密、best-effort 超时与写入顺序

原文件 `internal/vault/barrier/aes_gcm.go` L256-310：
```go
func (b *AESGCMBarrier) persistKeyring(ctx context.Context, keyring *Keyring) error {
	return b.persistKeyringInternal(ctx, keyring, false)
}

// persistKeyringBestEffort is like persistKeyring but 'best effort', ie times out early
// for non critical keyring writes (encryption/rotation tracking)
func (b *AESGCMBarrier) persistKeyringBestEffort(ctx context.Context, keyring *Keyring) error {
	return b.persistKeyringInternal(ctx, keyring, true)
}

// persistKeyring is used to write out the keyring using the
// root key to encrypt it.
func (b *AESGCMBarrier) persistKeyringInternal(ctx context.Context, keyring *Keyring, bestEffort bool) error {
	// Create the keyring entry
	keyringBuf, err := keyring.Serialize()
	defer clear(keyringBuf)
	if err != nil {
		return fmt.Errorf("failed to serialize keyring: %w", err)
	}

	// Create the AES-GCM
	gcm, err := b.aeadFromKey(keyring.RootKey())
	if err != nil {
		return fmt.Errorf("failed to retrieve AES-GCM AEAD from root key: %w", err)
	}

	// Encrypt the barrier init value
	value, err := b.encrypt(b.metaPrefix+KeyringPath, initialKeyTerm, gcm, keyringBuf)
	if err != nil {
		return fmt.Errorf("failed to encrypt barrier initial value: %w", err)
	}

	ctxKeyring := ctx

	if bestEffort {
		// We reduce the timeout on the initial 'put' but if this succeeds we will
		// allow longer later on when we try to persist the root key.
		var cancelKeyring func()
		ctxKeyring, cancelKeyring = context.WithTimeout(ctx, keyringTimeout)
		defer cancelKeyring()
	}

	// Create the keyring physical entry
	pe := &physical.Entry{
		Key:   b.metaPrefix + KeyringPath,
		Value: value,
	}

	if err := b.backend.Put(ctxKeyring, pe); err != nil {
		return fmt.Errorf("failed to persist keyring: %w", err)
	}

	// Serialize the root key value
	key := &Key{
		Term:    1,
```

`persistKeyring` 与 `persistKeyringBestEffort` 只有一个区别：后者把 `bestEffort` 置真，用于加密计数与轮换跟踪这类非关键写入。`persistKeyringInternal` 先序列化 keyring 并 `defer clear(keyringBuf)` 清零明文，再用 root key 构造 AEAD、以 `initialKeyTerm` 加密并把 `metaPrefix+KeyringPath` 作为路径参数传入，然后写物理后端；best-effort 模式下为这一步单独套上 `keyringTimeout`（1 秒）的上下文超时，注释解释“先缩短首次 put 的超时，若成功则后续写 root key 时允许更长时间”。函数末尾开始序列化 root key（`Term: 1`），即 keyring 与 root key 分两次写入，顺序一旦被打断就会出现“新 keyring + 旧 root key”的组合，这正是 standby 需要升级路径的原因。

## 五、解封、密封、加解密与自动轮换检查

### 17. aes_gcm.go：Unseal 的 term 校验、认证失败映射与 Seal 的密钥清零

原文件 `internal/vault/barrier/aes_gcm.go` L518-580：
```go
func (b *AESGCMBarrier) Unseal(ctx context.Context, key []byte) error {
	b.l.Lock()
	defer b.l.Unlock()

	// Do nothing if already unsealed
	if !b.sealed {
		return nil
	}

	// Create the AES-GCM
	gcm, err := b.aeadFromKey(key)
	if err != nil {
		return err
	}

	// Read in the keyring
	out, err := b.backend.Get(ctx, b.metaPrefix+KeyringPath)
	if err != nil {
		return fmt.Errorf("failed to check for keyring: %w", err)
	}
	if out == nil {
		return ErrBarrierNotInit
	}

	// Verify the term is always just one
	term := binary.BigEndian.Uint32(out.Value[:4])
	if term != initialKeyTerm {
		return errors.New("term mis-match")
	}

	// Decrypt the barrier init key
	plain, err := b.decrypt(b.metaPrefix+KeyringPath, gcm, out.Value)
	defer clear(plain)
	if err != nil {
		if strings.Contains(err.Error(), "message authentication failed") {
			return ErrBarrierInvalidKey
		}
		return err
	}

	// Recover the keyring
	if err = b.recoverKeyring(plain); err != nil {
		return fmt.Errorf("keyring deserialization failed: %w", err)
	}

	b.sealed = false

	return nil
}

// Seal is used to re-seal the barrier. This requires the barrier to
// be unsealed again to perform any further operations.
func (b *AESGCMBarrier) Seal() error {
	b.l.Lock()
	defer b.l.Unlock()

	// Clear cache, remove primary key, and set sealed to true.
	b.cache = make(map[uint32]cipher.AEAD)
	b.keyring.Zeroize(true)
	b.keyring = nil
	b.sealed = true
	return nil
}
```

`Unseal` 持写锁进入，已解封则直接返回 nil（幂等）；用传入 key 构造 AEAD，读 `metaPrefix+KeyringPath`，条目为 nil 时返回 `ErrBarrierNotInit`。随后用大端读取前 4 字节 term，**必须等于 `initialKeyTerm`（1）**，否则返回 `term mis-match`——这意味着 keyring 密文只能由 root key 解开。解密失败时若错误文本包含 `message authentication failed` 则统一映射为 `ErrBarrierInvalidKey`，避免把底层密码学细节暴露给调用方；成功后 `recoverKeyring` 还原 keyring 并把 `sealed` 置 false。`Seal` 则重建空的 AEAD 缓存、调用 `keyring.Zeroize(true)` 并把 keyring 置 nil、置 `sealed` 为 true，即重新密封会把内存中的 root key 与全部 term 密钥清零。

### 18. aes_gcm.go：encrypt/decrypt 的 term 前缀、版本字节与 v2 的路径 AAD

原文件 `internal/vault/barrier/aes_gcm.go` L1029-1100：
```go
func (b *AESGCMBarrier) encrypt(path string, term uint32, gcm cipher.AEAD, plain []byte) ([]byte, error) {
	// Allocate the output buffer with room for term, version byte,
	// nonce, GCM tag and the plaintext

	extra := termSize + 1 + gcm.Overhead()
	if len(plain) > math.MaxInt-extra {
		return nil, ErrPlaintextTooLarge
	}

	capacity := len(plain) + extra
	size := termSize + 1
	out := make([]byte, size, capacity)

	// Set the key term
	binary.BigEndian.PutUint32(out[:4], term)

	// Set the version byte
	out[4] = b.currentAESGCMVersionByte

	// Seal the output
	switch b.currentAESGCMVersionByte {
	case AESGCMVersion1:
		out = gcm.Seal(out, nil, plain, nil)
	case AESGCMVersion2:
		aad := []byte(nil)
		if path != "" {
			aad = []byte(path)
		}
		out = gcm.Seal(out, nil, plain, aad)
	default:
		panic("Unknown AESGCM version")
	}

	return out, nil
}

func termLabel(term uint32) []metrics.Label {
	return []metrics.Label{
		{
			Name:  "term",
			Value: strconv.FormatUint(uint64(term), 10),
		},
	}
}

// decrypt is used to decrypt a value using the keyring
func (b *AESGCMBarrier) decrypt(path string, gcm cipher.AEAD, cipher []byte) ([]byte, error) {
	if len(cipher) <= 5 {
		return nil, errors.New("invalid cipher length")
	}

	raw := cipher[5:]

	// Pass a zero-length slice to gcm.Open to ensure that empty data decrypts
	// to an empty slice opposed to a nil slice, which is consistent with other
	// implementations of logical.Storage.
	out := []byte{}

	// Attempt to open
	switch cipher[4] {
	case AESGCMVersion1:
		return gcm.Open(out, nil, raw, nil)
	case AESGCMVersion2:
		aad := []byte(nil)
		if path != "" {
			aad = []byte(path)
		}
		return gcm.Open(out, nil, raw, aad)
	default:
		return nil, errors.New("version bytes mis-match")
	}
}
```

密文布局在这里被写死：前 4 字节是大端 term，第 5 字节是版本字节，其后是 GCM 输出（含随机 nonce 与标签）。`encrypt` 先检查 `len(plain) > math.MaxInt-extra` 并返回 `ErrPlaintextTooLarge`，再按版本分支：v1 不带 AAD，v2 在 `path` 非空时把路径作为 AAD 传入 `gcm.Seal`；未知版本直接 `panic("Unknown AESGCM version")`。`termLabel` 为指标打上 term 标签。`decrypt` 对长度小于等于 5 的输入返回 `invalid cipher length`，并刻意把输出初始化为空切片而非 nil，以与其它 `logical.Storage` 实现保持一致；版本字节既不是 1 也不是 2 时返回 `version bytes mis-match`。v2 的路径 AAD 意味着把密文搬到另一个键下会导致认证失败，这是存储层完整性的重要约束。

### 19. aes_gcm.go：CheckBarrierAutoRotate 的三条轮换理由与计数持久化修正

原文件 `internal/vault/barrier/aes_gcm.go` L1218-1285：
```go
func (b *AESGCMBarrier) CheckBarrierAutoRotate(ctx context.Context) (string, error) {
	reason, err := func() (string, error) {
		b.l.RLock()
		defer b.l.RUnlock()

		if b.keyring == nil {
			return "", nil
		}

		rc := b.keyring.rotationConfig.Clone()
		if rc.Disabled {
			return "", nil
		}

		activeKey := b.keyring.ActiveKey()
		switch {
		case activeKey.Encryptions == 0 && !activeKey.InstallTime.IsZero() && time.Since(activeKey.InstallTime) > oneYear:
			return legacyRotateReason, nil
		case b.encryptions() > rc.MaxOperations:
			return "reached max operations", nil
		case rc.Interval > 0 && time.Since(activeKey.InstallTime) > rc.Interval:
			return "rotation interval reached", nil
		default:
			return "", nil
		}
	}()
	if err != nil {
		return "", err
	}
	if reason != "" {
		return reason, nil
	}

	// either rotation is disabled or we do not fulfill
	// any of the rotation conditions.
	b.l.Lock()
	defer b.l.Unlock()
	if b.keyring != nil {
		return "", b.persistEncryptions(ctx)
	}

	return reason, nil
}

// Must be called with lock held
func (b *AESGCMBarrier) persistEncryptions(ctx context.Context) error {
	if !b.sealed {
		// Encryption count persistence
		upe := b.UnaccountedEncryptions.Load()
		if upe > 0 {
			activeKey := b.keyring.ActiveKey()
			// Move local (unpersisted) encryptions to the key and persist.
			// This prevents us from needing to persist if there has been no activity.
			// Since persistence performs an encryption, perversely we zero out after
			// persistence and add 1 to the count to avoid this operation guaranteeing
			// we need another autoRotateCheckInterval later.
			newEncs := upe + 1
			activeKey.Encryptions += uint64(newEncs)
			newKeyring := b.keyring.Clone()
			err := b.persistKeyringBestEffort(ctx, newKeyring)
			if err != nil {
				return err
			}
			b.UnaccountedEncryptions.Add(-newEncs)
		}
	}
	return nil
}
```

`CheckBarrierAutoRotate` 在读锁下判定：keyring 为 nil 或轮换被禁用时返回空理由；否则按顺序匹配三条理由——当前密钥 `Encryptions == 0` 且安装时间超过 `oneYear` 时返回 `legacy rotation`，加密次数超过 `MaxOperations` 时返回 `reached max operations`，配置了 `Interval` 且已超过时返回 `rotation interval reached`。没有命中任何条件时升级为写锁调用 `persistEncryptions`，把 `UnaccountedEncryptions` 合并进当前密钥的计数。注释解释了那个“+1”：持久化本身会做一次加密，因此先加 1 再清零未入账计数，避免这次写入必然导致下一个 `AutoRotateCheckInterval` 再次触发持久化。这三句理由文本会出现在轮换日志与指标 `barrier/auto_rotation` 附近，是判断轮换原因的直接线索。

## 六、barrier 视图、seal 访问封装与存储访问分流

### 20. view.go：View 的“chroot”语义与只读错误字段

原文件 `internal/vault/barrier/view.go` L22-40：
```go
// View wraps a SecurityBarrier and ensures all access is automatically
// prefixed. This is used to prevent anyone with access to the view to access
// any data in the durable storage outside of their prefix. Conceptually this
// is like a "chroot" into the barrier.
//
// View implements logical.Storage so it can be passed in as the
// durable storage mechanism for logical views.
type View interface {
	logical.Storage
	viewCore
}

type view struct {
	storage         logical.StorageView
	readOnlyErr     error
	readOnlyErrLock sync.RWMutex
}

var (
```

`View` 的注释把前缀隔离类比为“在 barrier 里 chroot”：持有 view 的一方无法访问其前缀之外的持久数据，并且 `View` 实现 `logical.Storage`，因此可以直接作为逻辑后端的存储实现传入。结构里除了底层 `storage logical.StorageView` 之外只有 `readOnlyErr` 及其读写锁，说明视图层的策略只有两条：前缀由 `SubView` 决定、写入是否被只读错误拦下由 `readOnlyErr` 决定。这一点在挂载流程里很关键：`internal/vault/auth.go` 的 `setupCredential` 会先把视图标记为只读，待后端构造完成后再解除，从而避免构造期间的写入。

### 21. view.go：Put/Delete 的只读检查、SubView 继承与事务视图

原文件 `internal/vault/barrier/view.go` L128-198：
```go
func (v *view) Put(ctx context.Context, entry *logical.StorageEntry) error {
	if entry == nil {
		return errors.New("cannot write nil entry")
	}

	roErr := v.GetReadOnlyErr()
	if roErr != nil {
		return roErr
	}

	return v.storage.Put(ctx, entry)
}

func (v *view) Delete(ctx context.Context, key string) error {
	roErr := v.GetReadOnlyErr()
	if roErr != nil {
		return roErr
	}

	return v.storage.Delete(ctx, key)
}

// SubView constructs a nested sub-view using the given prefix
func (v *view) SubView(prefix string) View {
	bv := newView(v.storage.SubView(prefix))
	bv.SetReadOnlyErr(v.GetReadOnlyErr())
	return bv
}

func (v *transactionalView) BeginReadOnlyTx(ctx context.Context) (logical.Transaction, error) {
	txn, err := v.view.storage.(logical.TransactionalStorage).BeginReadOnlyTx(ctx)
	if err != nil {
		return nil, err
	}

	return &viewTransaction{
		view{
			storage:     txn.(logical.StorageView),
			readOnlyErr: v.GetReadOnlyErr(),
		},
		true,
	}, nil
}

func (v *transactionalView) BeginTx(ctx context.Context) (logical.Transaction, error) {
	txn, err := v.view.storage.(logical.TransactionalStorage).BeginTx(ctx)
	if err != nil {
		return nil, err
	}

	return &viewTransaction{
		view{
			storage:     txn.(logical.StorageView),
			readOnlyErr: v.GetReadOnlyErr(),
		},
		false,
	}, nil
}

func (v *viewTransaction) Commit(ctx context.Context) error {
	roErr := v.GetReadOnlyErr()
	if roErr != nil && !v.wasReadOnly {
		return roErr
	}

	return v.view.storage.(logical.Transaction).Commit(ctx)
}

func (v *viewTransaction) Rollback(ctx context.Context) error {
	return v.view.storage.(logical.Transaction).Rollback(ctx)
}
```

`Put` 对 nil 条目返回 `cannot write nil entry`，随后与 `Delete` 一样先取 `GetReadOnlyErr()`，非空即返回该错误。`SubView` 在下层存储上再套一层前缀，并把当前的只读错误原样传给子视图，因此只读状态会随视图树向下传播。事务视图 `transactionalView` 的 `BeginReadOnlyTx`/`BeginTx` 分别把 `wasReadOnly` 置为 true/false，并在 `Commit` 时判断：若当前只读错误非空且该事务不是以只读方式开启，则拒绝提交；`Rollback` 直接透传。这意味着“只读”对读事务放行、对写事务在提交点拦截，而不是在语句开始时就失败。

### 22. seal/seal.go：Access 封装与 seal 加解密的指标维度

原文件 `internal/vault/seal/seal.go` L16-107：
```go
type Access interface {
	wrapping.Wrapper
	wrapping.InitFinalizer

	GetWrapper() wrapping.Wrapper
}

type access struct {
	w wrapping.Wrapper
}

var _ Access = (*access)(nil)

func NewAccess(w wrapping.Wrapper) Access {
	return &access{
		w: w,
	}
}

func (a *access) KeyId(ctx context.Context) (string, error) {
	return a.w.KeyId(ctx)
}

func (a *access) SetConfig(ctx context.Context, options ...wrapping.Option) (*wrapping.WrapperConfig, error) {
	return a.w.SetConfig(ctx, options...)
}

func (a *access) GetWrapper() wrapping.Wrapper {
	return a.w
}

func (a *access) Init(ctx context.Context, options ...wrapping.Option) error {
	if initWrapper, ok := a.w.(wrapping.InitFinalizer); ok {
		return initWrapper.Init(ctx, options...)
	}
	return nil
}

func (a *access) Type(ctx context.Context) (wrapping.WrapperType, error) {
	return a.w.Type(ctx)
}

// Encrypt uses the underlying seal to encrypt the plaintext and returns it.
func (a *access) Encrypt(ctx context.Context, plaintext []byte, options ...wrapping.Option) (blob *wrapping.BlobInfo, err error) {
	wTyp, err := a.w.Type(ctx)
	if err != nil {
		return nil, err
	}

	defer func(now time.Time) {
		metrics.MeasureSince([]string{"seal", "encrypt", "time"}, now)
		metrics.MeasureSince([]string{"seal", wTyp.String(), "encrypt", "time"}, now)

		if err != nil {
			metrics.IncrCounter([]string{"seal", "encrypt", "error"}, 1)
			metrics.IncrCounter([]string{"seal", wTyp.String(), "encrypt", "error"}, 1)
		}
	}(time.Now())

	metrics.IncrCounter([]string{"seal", "encrypt"}, 1)
	metrics.IncrCounter([]string{"seal", wTyp.String(), "encrypt"}, 1)

	return a.w.Encrypt(ctx, plaintext, options...)
}

// Decrypt uses the underlying seal to decrypt the cryptotext and returns it.
// Note that it is possible depending on the wrapper used that both pt and err
// are populated.
func (a *access) Decrypt(ctx context.Context, data *wrapping.BlobInfo, options ...wrapping.Option) (pt []byte, err error) {
	wTyp, err := a.w.Type(ctx)
	defer func(now time.Time) {
		metrics.MeasureSince([]string{"seal", "decrypt", "time"}, now)
		metrics.MeasureSince([]string{"seal", wTyp.String(), "decrypt", "time"}, now)

		if err != nil {
			metrics.IncrCounter([]string{"seal", "decrypt", "error"}, 1)
			metrics.IncrCounter([]string{"seal", wTyp.String(), "decrypt", "error"}, 1)
		}
	}(time.Now())

	metrics.IncrCounter([]string{"seal", "decrypt"}, 1)
	metrics.IncrCounter([]string{"seal", wTyp.String(), "decrypt"}, 1)

	return a.w.Decrypt(ctx, data, options...)
}

func (a *access) Finalize(ctx context.Context, options ...wrapping.Option) error {
	if finalizeWrapper, ok := a.w.(wrapping.InitFinalizer); ok {
		return finalizeWrapper.Finalize(ctx, options...)
	}
	return nil
}
```

`Access` 接口在 `wrapping.Wrapper` 之上再加 `wrapping.InitFinalizer` 与 `GetWrapper()`，`access` 结构只是薄封装：`Init` 与 `Finalize` 通过类型断言判断底层是否实现 `InitFinalizer`，未实现则返回 nil。`Encrypt`/`Decrypt` 的价值在指标：两者都先取 `a.w.Type(ctx)` 得到包装类型，然后同时记录 `seal/encrypt`、`seal/<type>/encrypt` 计数与 `.../time` 耗时，出错时再额外累加 `seal/encrypt/error` 与 `seal/<type>/encrypt/error`（解密同理）。注释特别提醒 `Decrypt` 可能同时返回明文与错误。因此在观测上，“seal 机制可用性”可以用 `seal/<type>/decrypt/error` 的增量来近似，而不是只看进程是否存活。

### 23. seal/envelope.go：信封加密的 AAD 与一次性初始化

原文件 `internal/vault/seal/envelope.go` L14-39：
```go
type Envelope struct {
	envelope *wrapping.EnvelopeInfo
	once     sync.Once
}

func NewEnvelope() *Envelope {
	return &Envelope{}
}

func (e *Envelope) init() {
	e.envelope = new(wrapping.EnvelopeInfo)
}

func (e *Envelope) Encrypt(plaintext, aad []byte) (*wrapping.EnvelopeInfo, error) {
	defer metrics.MeasureSince([]string{"seal", "envelope", "encrypt"}, time.Now())
	e.once.Do(e.init)

	return wrapping.EnvelopeEncrypt(plaintext, wrapping.WithAad(aad))
}

func (e *Envelope) Decrypt(data *wrapping.EnvelopeInfo, aad []byte) ([]byte, error) {
	defer metrics.MeasureSince([]string{"seal", "envelope", "decrypt"}, time.Now())
	e.once.Do(e.init)

	return wrapping.EnvelopeDecrypt(data, wrapping.WithAad(aad))
}
```

`Envelope` 用 `sync.Once` 懒初始化内部的 `wrapping.EnvelopeInfo` 槽位，`Encrypt`/`Decrypt` 分别委托 `wrapping.EnvelopeEncrypt`/`EnvelopeDecrypt` 并通过 `wrapping.WithAad(aad)` 传入附加认证数据，同时用 `seal/envelope/encrypt` 与 `seal/envelope/decrypt` 两个指标名测量耗时。这里的信封加密是“用一次性数据密钥加密负载、再用 seal 包装该数据密钥”的模式，与 barrier 的 AES-GCM 不同层：barrier 面向每个存储条目，信封面向需要整体保护的密钥材料。由于 AAD 由调用方提供，调用点若传入空 AAD 就等于放弃了这层绑定，静态阅读时需要逐个调用点确认 AAD 的取值来源。

### 24. seal/shamirwrapper.go：为兼容 Vault 而保留的 shamir 类型名

原文件 `internal/vault/seal/shamirwrapper.go` L13-31：
```go
const WrapperTypeShamir wrapping.WrapperType = "shamir"

// ShamirWrapper is here for backwards compatibility for Vault; it reports a
// type of "shamir" instead of "aead".
type ShamirWrapper struct {
	*aead.Wrapper
}

// NewShamirWrapper returns a type of "shamir" instead of "aead" and is for backwards
// compatibility with old versions of Vault.
func NewShamirWrapper() *ShamirWrapper {
	return &ShamirWrapper{
		Wrapper: aead.NewWrapper(),
	}
}

func (s *ShamirWrapper) Type(context.Context) (wrapping.WrapperType, error) {
	return WrapperTypeShamir, nil
}
```

`WrapperTypeShamir` 的值是字符串 `"shamir"`，而 `ShamirWrapper` 内嵌的是 `aead.Wrapper`；注释明确这是为了向后兼容 Vault：底层实现是 AEAD 包装器，但 `Type()` 报告为 `shamir`。这个细节在两条路径上都会生效：`internal/vault/seal_manager.go` 用 `seal.BarrierType() == vaultseal.WrapperTypeShamir` 判断是否走 Shamir 分支（决定是否需要分片重组、是否允许 PGP/backup），`internal/vault/rotate.go` 的 `updateRootRotation` 与 `performRootRotation` 也依赖同一判断。因此“类型名”与“实际密码学实现”在这里并不等价，判读日志或配置里的 seal 类型时需要注意这一点。

### 25. storage_access.go：根命名空间明文与子命名空间密文的存储分流

原文件 `internal/vault/storage_access.go` L14-92：
```go
// StorageAccess dispatches storage operations to either encrypted storage
// (via logical.Storage) or to raw storage (via physical.Backend). This is
// useful when the same codepath must operate on either encrypted or raw
// storage depending on context, such as is the case when operating on seal
// configurations which are stored in plaintext for the root namespace and as
// ciphertext for sealable child namespaces.
type StorageAccess interface {
	Put(context.Context, string, []byte) error
	Get(context.Context, string) ([]byte, error)
	Delete(context.Context, string) error
	ListPage(context.Context, string, string, int) ([]string, error)
}

var (
	_ StorageAccess = (*directStorageAccess)(nil)
	_ StorageAccess = (*secureStorageAccess)(nil)
)

type directStorageAccess struct {
	physical physical.Backend
}

func (p *directStorageAccess) Put(ctx context.Context, path string, value []byte) error {
	pe := &physical.Entry{
		Key:   path,
		Value: value,
	}
	return p.physical.Put(ctx, pe)
}

func (p *directStorageAccess) Get(ctx context.Context, path string) ([]byte, error) {
	pe, err := p.physical.Get(ctx, path)
	if err != nil {
		return nil, err
	}
	if pe == nil {
		return nil, nil
	}
	return pe.Value, nil
}

func (p *directStorageAccess) Delete(ctx context.Context, key string) error {
	return p.physical.Delete(ctx, key)
}

func (p *directStorageAccess) ListPage(ctx context.Context, prefix string, after string, limit int) ([]string, error) {
	return p.physical.ListPage(ctx, prefix, after, limit)
}

type secureStorageAccess struct {
	barrier barrier.SecurityBarrier
}

func (b *secureStorageAccess) Put(ctx context.Context, path string, value []byte) error {
	se := &logical.StorageEntry{
		Key:   path,
		Value: value,
	}
	return b.barrier.Put(ctx, se)
}

func (b *secureStorageAccess) Get(ctx context.Context, path string) ([]byte, error) {
	se, err := b.barrier.Get(ctx, path)
	if err != nil {
		return nil, err
	}
	if se == nil {
		return nil, nil
	}
	return se.Value, nil
}

func (b *secureStorageAccess) Delete(ctx context.Context, key string) error {
	return b.barrier.Delete(ctx, key)
}

func (b *secureStorageAccess) ListPage(ctx context.Context, prefix string, after string, limit int) ([]string, error) {
	return b.barrier.ListPage(ctx, prefix, after, limit)
}
```

`StorageAccess` 的注释直接说明了存在原因：同一条代码路径有时要操作加密存储（`logical.Storage`），有时要操作原始存储（`physical.Backend`），典型场景是 seal 配置——**根命名空间以明文存放，子命名空间以密文存放**。两个实现几乎对称：`directStorageAccess` 直接构造 `physical.Entry` 读写物理后端，`secureStorageAccess` 构造 `logical.StorageEntry` 走 barrier；两者的 `Get` 在条目为 nil 时都返回 `nil, nil` 而不是错误，`ListPage` 直接透传。这意味着 `core/seal-config` 一类键在根命名空间下可以从物理存储直接读到 JSON，而在可密封子命名空间里必须先解封对应 barrier——检测方在存储层看到的键名相同，语义却不同。

## 七、版本声明与入口

### 26. version_base.go：构建期 ldflags 变量与树内版本常量

原文件 `internal/version/version_base.go` L1-44：
```go
// Copyright (c) HashiCorp, Inc.
// SPDX-License-Identifier: MPL-2.0

package version

import (
	"strings"
)

// The following variables should be set via ldflags.
var (
	// The git commit being compiled.
	GitCommit   string
	GitDescribe string

	// The date of the commit.
	CommitDate string

	// The full version being compiled, e.g., "v2.7.0" or "v2.7.0-beta1".
	fullVersion = "2.0.0-HEAD"

	// Additional version metadata that will be shown as a version suffix behind
	// a "+" separator in various places. This is a good place for downstream to
	// insert a vendor-specific tag, such as "debian".
	VersionMetadata = ""
)

// The following variables should not be set via ldflags.
var (
	// Deprecated: Backwards-compatibility only, replaced by [CommitDate].
	BuildDate string

	// Whether cgo is enabled or not; set via cgo.go at build time.
	CgoEnabled bool

	// Base version and pre-release version, split out from [fullVersion].
	Version, VersionPrerelease, _ = strings.Cut(strings.TrimSpace(fullVersion), "-")
)

func init() {
	if CommitDate == "" {
		CommitDate = BuildDate
	}
}
```

文件头部是 `Copyright (c) HashiCorp, Inc.` 与 `SPDX-License-Identifier: MPL-2.0` 两行，与归档根 `LICENSE` 的 MPL-2.0 声明一致。变量区注释写明 `GitCommit`、`GitDescribe`、`CommitDate` 以及 `fullVersion` 都应由 ldflags 在构建期覆盖；`fullVersion` 的默认值是 `"2.0.0-HEAD"`，注释给出的示例是 `"v2.7.0"` 或 `"v2.7.0-beta1"`。这解释了为什么在固定提交的源码树里 grep 不到 `2.7.4` 常量：版本号来自构建参数，归档内唯一直接写出版本号的位置是 `CHANGELOG.md` L1 的 `## 2.7.4`。第二组变量不允许 ldflags 覆盖，`Version`/`VersionPrerelease` 由 `strings.Cut` 从 `fullVersion` 切出；`init()` 在 `CommitDate` 为空时回退到已弃用的 `BuildDate`。

### 27. main.go：唯一入口与进程退出码来源

原文件 `main.go` L1-14：
```go
// Copyright (c) HashiCorp, Inc.
// SPDX-License-Identifier: MPL-2.0

package main

import (
	"os"

	"github.com/openbao/openbao/v2/internal/command"
)

func main() {
	os.Exit(command.Run(os.Args[1:]))
}
```

整个可执行入口只有 14 行：导入 `os` 与 `github.com/openbao/openbao/v2/internal/command`，`main()` 里只有一行 `os.Exit(command.Run(os.Args[1:]))`。这意味着进程退出码完全由 `command.Run` 的返回值决定，子命令、参数解析与信号处理都在 `internal/command` 包内，而该包不在本专题的 90 个归档文件之内——因此本专题不对具体退出码数值做断言，只登记“退出码由命令层决定”这一事实。模块路径中的 `/v2` 也与 `go.mod` 的模块名一致，是判断大版本与导入路径的线索。
