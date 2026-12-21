# 注释 03：密钥管理、Keyless OIDC、Fulcio 与信任根

本注释静态阅读 Cosign v3.1.7 的密钥与身份链路：`pkg/cosign/keys.go` 的密钥格式/生成/导入/加密加载，`pkg/signature/keys.go` 的 `kms://`/`pkcs11://`/`k8s://`/`gitlab://` 引用分派，`internal/auth/auth.go` 的 OIDC token 获取与 flow 选择，`pkg/cosign/bundle/sign.go` 的 `SignData` 证书提供者/TSA/Rekor 选择，`pkg/cosign/certextensions.go` 的 GitHub OIDC 扩展，`internal/pkg/cosign/fulcio/fulcioroots` 的根/中间证书加载，`pkg/cosign/tuf.go` 与 `cmd/cosign/cli/initialize/init.go` 的 TUF 缓存/初始化，`pkg/providers` 的注册表与 GitHub provider，`pkg/cosign/kubernetes/secret.go`、`pkg/cosign/pivkey`、`pkg/cosign/pkcs11key` 的集群/硬件密钥，以及 `signingconfig`/`options/{oidc,fulcio,trustedroot}.go` 与 `env/env.go` 的配置面。

固定上游：

- `sigstore/cosign`，标签 `v3.1.7`（附注标签对象 `f45ba0e796bc66c5674e7195a099ec9cde2dae3a`），提交 `b885999ed48e497e2d8992e9bb89a3b69eedf687`，许可 Apache License 2.0（根目录 `LICENSE`、`COPYRIGHT.txt`），取得日期 2026-12-21。

原文件（路径相对仓库根，原文在 [`../上游原文/Cosign-v3.1.7/`](../上游原文/Cosign-v3.1.7/LICENSE) 下同名位置）：

- `pkg/cosign/keys.go`（本页节选）
- `pkg/signature/keys.go`（本页节选）
- `internal/auth/auth.go`（本页节选）
- `pkg/cosign/bundle/sign.go`（本页节选）
- `pkg/cosign/certextensions.go`（本页节选）
- `internal/pkg/cosign/fulcio/fulcioroots/fulcioroots.go`（本页节选）
- `pkg/cosign/tuf.go`（本页节选）
- `cmd/cosign/cli/initialize/init.go`（本页节选）
- `pkg/providers/interface.go`（本页节选）
- `pkg/providers/github/github.go`（本页节选）
- `pkg/cosign/kubernetes/secret.go`（本页节选）
- `pkg/cosign/pivkey/pivkey.go`（本页节选）
- `pkg/cosign/pkcs11key/pkcs11key.go`（本页节选）
- `cmd/cosign/cli/signingconfig/signingconfig.go`（本页节选）
- `cmd/cosign/cli/options/oidc.go`（本页节选）
- `cmd/cosign/cli/options/fulcio.go`（本页节选）
- `pkg/cosign/env/env.go`（本页节选）
- `cmd/cosign/cli/options/trustedroot.go`（本页节选）

对应主文章节：第 6 章（密钥管理）、第 7 章（Keyless 与 OIDC 身份、签名配置加载）、第 8 章（Fulcio 证书、X.509 扩展、证书链）、第 13 章（TUF/trusted root 与工程接口）。

说明：代码块为上游原文逐行节选（已去掉行尾回车符），未改动代码字符；中文说明写在代码块后的条目里。行号均指固定提交中 `Cosign-v3.1.7/` 下的原文件行号，不是本页行号。上游含遗留标记注释的行（如 `cmd/cosign/cli/options/fulcio.go` L36、`pkg/providers/google/google.go` L42）未节选；正文如需提及只作文字说明，不复制该行。全部判断来自静态阅读，未安装、编译或运行 Cosign、任何子命令、密钥服务、Fulcio/Rekor/CT/TSA/OIDC/TUF 服务或检测步骤。

---

## 1. 密钥文件、KMS 与密钥引用

### 1.1 PEM 类型常量与 `SupportedKeyDetails`

原文件 `pkg/cosign/keys.go` L42-64：

```go
const (
	CosignPrivateKeyPemType   = "ENCRYPTED COSIGN PRIVATE KEY"
	SigstorePrivateKeyPemType = "ENCRYPTED SIGSTORE PRIVATE KEY"
	// PEM-encoded PKCS #1 RSA private key
	RSAPrivateKeyPemType = "RSA PRIVATE KEY"
	// PEM-encoded ECDSA private key
	ECPrivateKeyPemType = "EC PRIVATE KEY"
	// PEM-encoded PKCS #8 RSA, ECDSA or ED25519 private key
	PrivateKeyPemType   = "PRIVATE KEY"
	BundleKey           = static.BundleAnnotationKey
	RFC3161TimestampKey = static.RFC3161TimestampAnnotationKey
)

var SupportedKeyDetails = []v1.PublicKeyDetails{
	v1.PublicKeyDetails_PKIX_ECDSA_P256_SHA_256,
	v1.PublicKeyDetails_PKIX_ECDSA_P384_SHA_384,
	v1.PublicKeyDetails_PKIX_ECDSA_P521_SHA_512,
	v1.PublicKeyDetails_PKIX_RSA_PKCS1V15_2048_SHA256,
	v1.PublicKeyDetails_PKIX_RSA_PKCS1V15_3072_SHA256,
	v1.PublicKeyDetails_PKIX_RSA_PKCS1V15_4096_SHA256,
	// Ed25519ph is not supported by Fulcio, so we don't support it here for now.
	// v1.PublicKeyDetails_PKIX_ED25519_PH,
}
```

要点：

1. 常量区定义私钥/公钥/加密私钥等 PEM 类型标签（如 `ENCRYPTED SIGSTORE PRIVATE KEY`、`PUBLIC KEY` 等），`SupportedKeyDetails` 列出支持的密钥类型/位数及哈希算法：ECDSA P-256/P-384/P-521、RSA 2048/3072/4096（SHA-256）。
2. 列表中**没有** Ed25519ph 条目，但下方生成与导入代码单独处理 Ed25519（见 1.2、1.3）；这意味着“支持的密钥算法”在不同函数/路径中并不完全一致，检测上 Ed25519/Ed25519ph 签名需要结合加载选项与具体路径判断。
3. 支持的密钥约束主要服务于 `SignerVerifier` 与验签算法选择；`--key` 可以直接指定任意 PEM 密钥，CLI 不会先用 `SupportedKeyDetails` 做白名单拦截（具体算法支持由底层签名库决定）。

### 1.2 `GeneratePrivateKeyWithAlgorithm`

原文件 `pkg/cosign/keys.go` L95-129：

```go
func GeneratePrivateKeyWithAlgorithm(algo *signature.AlgorithmDetails) (crypto.PrivateKey, error) {
	var currentAlgo signature.AlgorithmDetails
	if algo == nil {
		var err error
		currentAlgo, err = signature.GetAlgorithmDetails(v1.PublicKeyDetails_PKIX_ECDSA_P256_SHA_256)
		if err != nil {
			return nil, fmt.Errorf("error getting algorithm details for default algorithm: %w", err)
		}
	} else {
		currentAlgo = *algo
	}

	switch currentAlgo.GetKeyType() {
	case signature.ECDSA:
		curve, err := currentAlgo.GetECDSACurve()
		if err != nil {
			return nil, fmt.Errorf("error getting ECDSA curve: %w", err)
		}
		return ecdsa.GenerateKey(*curve, rand.Reader)
	case signature.RSA:
		rsaKeySize, err := currentAlgo.GetRSAKeySize()
		if err != nil {
			return nil, fmt.Errorf("error getting RSA key size: %w", err)
		}
		return rsa.GenerateKey(rand.Reader, int(rsaKeySize))
	case signature.ED25519:
		_, priv, err := ed25519.GenerateKey(rand.Reader)
		if err != nil {
			return nil, fmt.Errorf("error generating ED25519 key: %w", err)
		}
		return priv, nil
	default:
		return nil, fmt.Errorf("unsupported key type: %v", currentAlgo.GetKeyType())
	}
}
```

要点：

1. 函数按传入算法生成私钥：默认（空或未知）为 ECDSA P-256；`ECDSA` 按位数选择 P-256/P-384/P-521；`RSA` 按位数选择 2048/3072/4096；`ED25519` 分支可生成 Ed25519 密钥。
2. 生成失败会返回错误；密钥生成在内存中完成，随后交由 `marshalKeyPair` 加密写出。`cosign generate-key-pair` 等命令会走此路径（相关命令未归档，本页只确认库函数）。
3. 由于 `SupportedKeyDetails` 未列 Ed25519，但生成函数支持它，说明 Ed25519 的可用性取决于具体选项/路径；同样，默认签名算法解析位于 `cmd/cosign/cli/signcommon/common.go:480-489`（默认 P256/SHA256）。

### 1.3 `marshalKeyPair`：PKCS#8 与加密

原文件 `pkg/cosign/keys.go` L199-240：

```go
func marshalKeyPair(ptype string, keypair Keys, pf PassFunc) (key *KeysBytes, err error) {
	x509Encoded, err := x509.MarshalPKCS8PrivateKey(keypair.private)
	if err != nil {
		return nil, fmt.Errorf("x509 encoding private key: %w", err)
	}

	password := []byte{}
	if pf != nil {
		password, err = pf(true)
		if err != nil {
			return nil, err
		}
	}

	encBytes, err := encrypted.Encrypt(x509Encoded, password)
	if err != nil {
		return nil, err
	}

	// default to SIGSTORE, but keep support of COSIGN
	if ptype != CosignPrivateKeyPemType {
		ptype = SigstorePrivateKeyPemType
	}

	// store in PEM format
	privBytes := pem.EncodeToMemory(&pem.Block{
		Bytes: encBytes,
		Type:  ptype,
	})

	// Now do the public key
	pubBytes, err := cryptoutils.MarshalPublicKeyToPEM(keypair.public)
	if err != nil {
		return nil, err
	}

	return &KeysBytes{
		PrivateBytes: privBytes,
		PublicBytes:  pubBytes,
		password:     password,
	}, nil
}
```

要点：

1. 私钥先按 PKCS#8 编码，再使用 `encrypted.Encrypt` 以给定密码加密；**即使 `password` 为空字符串，也仍会走加密编码**（L213 附近），因此生成的私钥文件会带有加密的 PEM 类型标签，读取时 `LoadPrivateKey` 会尝试解密。
2. 私钥 PEM 类型默认为 SIGSTORE 类型（L218-221），公钥以 PKIX/SubjectPublicKeyInfo 形式单独输出（L224-240）；这使 `cosign.key`/`cosign.pub` 具备固定的文件头特征。
3. 空密码仍然加密的设计避免了“无密码=明文私钥”的误解，但空密码本身并不提供保护；检测上应把 `encrypted.Encrypt` 调用/私钥 PEM 写入与弱/空 `COSIGN_PASSWORD` 一起观察。

### 1.4 `LoadPrivateKey` 与默认加载选项

原文件 `pkg/cosign/keys.go` L280-312：

```go
func LoadPrivateKey(key []byte, pass []byte, defaultLoadOptions *[]signature.LoadOption) (signature.SignerVerifier, error) {
	// Decrypt first
	p, _ := pem.Decode(key)
	if p == nil {
		return nil, errors.New("invalid pem block")
	}
	if p.Type != CosignPrivateKeyPemType && p.Type != SigstorePrivateKeyPemType {
		return nil, fmt.Errorf("unsupported pem type: %s", p.Type)
	}

	x509Encoded, err := encrypted.Decrypt(p.Bytes, pass)
	if err != nil {
		return nil, fmt.Errorf("decrypt: %w", err)
	}
	pk, err := x509.ParsePKCS8PrivateKey(x509Encoded)
	if err != nil {
		return nil, fmt.Errorf("parsing private key: %w", err)
	}
	defaultLoadOptions = GetDefaultLoadOptions(defaultLoadOptions)
	return signature.LoadDefaultSignerVerifier(pk, *defaultLoadOptions...)
}

func GetDefaultLoadOptions(defaultLoadOptions *[]signature.LoadOption) *[]signature.LoadOption {
	if defaultLoadOptions == nil {
		// Cosign uses ED25519ph by default for ED25519 keys, because that's the
		// only available option for hashedrekord entries. This behaviour is
		// configurable because we want to maintain compatibility with older
		// cosign versions that used PureEd25519 for ED25519 keys (but which did
		// not support TLog uploads).
		return &[]signature.LoadOption{options.WithED25519ph()}
	}
	return defaultLoadOptions
}
```

要点：

1. `LoadPrivateKey` 只接受 COSIGN/SIGSTORE 类型的加密私钥 PEM（L280-300）；读取后调用 `encrypted.Decrypt` 解密，再解析 PKCS#8 私钥；其它 PEM 类型或解密失败都会报错。
2. `GetDefaultLoadOptions`（L302-312）返回默认加载选项 `options.WithED25519ph()`；这解释了为何 `sign_blob` 在关闭 tlog 时要清空 `DefaultLoadOptions` 才能回到旧版纯 Ed25519（阶段注释 02）。
3. 密码来源通常是 `COSIGN_PASSWORD` 或 `--password` 等 CLI 选项/交互输入；`LoadPrivateKey` 本身不读取环境变量，检测需结合上层调用点（`cmd/cosign/cli/signcommon/common.go`）。

### 1.5 `VerifierForKeyRef`

原文件 `pkg/signature/keys.go` L43-76：

```go
func VerifierForKeyRef(ctx context.Context, keyRef string, hashAlgorithm crypto.Hash) (verifier signature.Verifier, err error) {
	// The key could be plaintext, in a file, at a URL, or in KMS.
	var perr *kms.ProviderNotFoundError
	kmsKey, err := kms.Get(ctx, keyRef, hashAlgorithm)
	switch {
	case err == nil:
		// KMS specified
		return kmsKey, nil
	case errors.As(err, &perr):
		// We can ignore ProviderNotFoundError; that just means the keyRef
		// didn't match any of the KMS schemes.
	default:
		// But other errors indicate something more insidious; pass those
		// through.
		return nil, err
	}

	raw, err := blob.LoadFileOrURL(keyRef)

	if err != nil {
		return nil, err
	}

	// PEM encoded file.
	pubKey, err := cryptoutils.UnmarshalPEMToPublicKey(raw)
	if err != nil {
		return nil, fmt.Errorf("pem to public key: %w", err)
	}

	if hashAlgorithm == 0 {
		return signature.LoadDefaultVerifier(pubKey)
	}
	return signature.LoadVerifier(pubKey, hashAlgorithm)
}
```

要点：

1. 函数先尝试 `kms.Get` 解析引用；若返回 `ProviderNotFoundError` 则忽略并继续当作文件/URL 处理，否则直接返回 KMS verifier/错误。
2. 否则通过 `blob.LoadFileOrURL` 读取引用内容（支持文件、URL 等），再调用 `loadKey` 按 PEM 构造 verifier；这意味着 `--key` 的“文件路径”也可以指向 HTTP(S) URL（取决于 `blob` 包实现，本页未归档该包）。
3. 该函数用于验签/公钥加载；当同时存在 KMS 与本地文件时，scheme 判定来自 `kms.Get` 内部（外部 `sigstore/sigstore` 模块），本专题未核对 KMS provider 细节。

### 1.6 `SignerVerifierFromKeyRef`

原文件 `pkg/signature/keys.go` L109-175：

```go
func SignerVerifierFromKeyRef(ctx context.Context, keyRef string, pf cosign.PassFunc, defaultLoadOptions *[]signature.LoadOption) (signature.SignerVerifier, error) {
	switch {
	case strings.HasPrefix(keyRef, pkcs11key.ReferenceScheme):
		pkcs11UriConfig := pkcs11key.NewPkcs11UriConfig()
		err := pkcs11UriConfig.Parse(keyRef)
		if err != nil {
			return nil, fmt.Errorf("parsing pkcs11 uri: %w", err)
		}

		// Since we'll be signing, we need to set askForPinIsNeeded to true
		// because we need access to the private key.
		sk, err := pkcs11key.GetKeyWithURIConfig(pkcs11UriConfig, true)
		if err != nil {
			return nil, fmt.Errorf("opening pkcs11 token key: %w", err)
		}

		sv, err := sk.SignerVerifier()
		if err != nil {
			return nil, fmt.Errorf("initializing pkcs11 token signer verifier: %w", err)
		}

		return sv, nil
	case strings.HasPrefix(keyRef, kubernetes.KeyReference):
		s, err := kubernetes.GetKeyPairSecret(ctx, keyRef)
		if err != nil {
			return nil, err
		}

		if len(s.Data) > 0 {
			return cosign.LoadPrivateKey(s.Data["cosign.key"], s.Data["cosign.password"], defaultLoadOptions)
		}
	case strings.HasPrefix(keyRef, gitlab.ReferenceScheme):
		split := strings.Split(keyRef, "://")

		if len(split) < 2 {
			return nil, errors.New("could not parse scheme, use <scheme>://<ref> format")
		}

		provider, targetRef := split[0], split[1]

		pk, err := git.GetProvider(provider).GetSecret(ctx, targetRef, "COSIGN_PRIVATE_KEY")
		if err != nil {
			return nil, err
		}

		pass, err := git.GetProvider(provider).GetSecret(ctx, targetRef, "COSIGN_PASSWORD")
		if err != nil {
			return nil, err
		}

		return cosign.LoadPrivateKey([]byte(pk), []byte(pass), defaultLoadOptions)
	}

	if strings.Contains(keyRef, "://") {
		sv, err := kms.Get(ctx, keyRef, crypto.SHA256)
		if err == nil {
			return sv, nil
		}
		var e *kms.ProviderNotFoundError
		if !errors.As(err, &e) {
			return nil, fmt.Errorf("kms get: %w", err)
		}
		// ProviderNotFoundError is okay; loadKey handles other URL schemes
	}

	return loadKey(keyRef, pf, defaultLoadOptions)
}
```

要点：

1. scheme 分派顺序：`pkcs11://` 走 PKCS#11（L111-130）；`k8s://` 读取 Kubernetes Secret 中的 `cosign.key`/`cosign.password`（L131-139）；GitLab scheme 读取环境变量 `COSIGN_PRIVATE_KEY`/`COSIGN_PASSWORD`（L140-160）；其它包含 `://` 的引用走 `kms.Get`（L162-172）；普通引用走 `loadKey`（L174）。
2. 每个分支构造的 signer/verifier 需要满足后续 `SignData`/`Sign` 接口；错误会中止签名。`k8s://` 与 GitLab 分支通过环境变量/Secret 取密码，未显式密码时也可能以空字符串尝试解密。
3. 检测上 `--key` 参数的具体字符串（scheme、路径、Kubernetes 引用、GitLab 环境变量）直接决定访问面：KMS API、Kubernetes Secret API、PKCS#11 模块、本地文件或环境变量。

### 1.7 `PublicKeyFromKeyRefWithHashAlgo`

原文件 `pkg/signature/keys.go` L181-233：

```go
func PublicKeyFromKeyRefWithHashAlgo(ctx context.Context, keyRef string, hashAlgorithm crypto.Hash) (signature.Verifier, error) {
	if strings.HasPrefix(keyRef, kubernetes.KeyReference) {
		s, err := kubernetes.GetKeyPairSecret(ctx, keyRef)
		if err != nil {
			return nil, err
		}

		if len(s.Data) > 0 {
			return LoadPublicKeyRaw(s.Data["cosign.pub"], hashAlgorithm)
		}
	}

	if strings.HasPrefix(keyRef, pkcs11key.ReferenceScheme) {
		pkcs11UriConfig := pkcs11key.NewPkcs11UriConfig()
		err := pkcs11UriConfig.Parse(keyRef)
		if err != nil {
			return nil, fmt.Errorf("parsing pkcs11 uri): %w", err)
		}

		// Since we'll be verifying a signature, we do not need to set askForPinIsNeeded to true
		// because we only need access to the public key.
		sk, err := pkcs11key.GetKeyWithURIConfig(pkcs11UriConfig, false)
		if err != nil {
			return nil, fmt.Errorf("opening pkcs11 token key: %w", err)
		}

		v, err := sk.Verifier()
		if err != nil {
			return nil, fmt.Errorf("initializing pkcs11 token verifier: %w", err)
		}

		return v, nil
	} else if strings.HasPrefix(keyRef, gitlab.ReferenceScheme) {
		split := strings.Split(keyRef, "://")

		if len(split) < 2 {
			return nil, errors.New("could not parse scheme, use <scheme>://<ref> format")
		}

		provider, targetRef := split[0], split[1]

		pubKey, err := git.GetProvider(provider).GetSecret(ctx, targetRef, "COSIGN_PUBLIC_KEY")
		if err != nil {
			return nil, err
		}

		if len(pubKey) > 0 {
			return LoadPublicKeyRaw([]byte(pubKey), hashAlgorithm)
		}
	}

	return VerifierForKeyRef(ctx, keyRef, hashAlgorithm)
}
```

要点：

1. 与签名者加载类似，公钥加载也按 scheme 分派：`k8s://` 读取 `cosign.pub`（L182-191）；`pkcs11://` 不需要 PIN 即可取公钥（L193-212）；GitLab 读取 `COSIGN_PUBLIC_KEY`（L213-230）；其余走 `VerifierForKeyRef`。
2. 传入了 `HashAlgo` 时，函数会据此选择签名哈希/验签选项；这对应 `verify` 中的 `--signature-hash` 以及未指定算法时按密钥类型推断（`cmd/cosign/cli/verify/verify.go:101-103` 的注释）。
3. `PublicKeyPem`（L235-241）把公钥编码为 PEM 返回，供 `verify` 输出/处理；公钥路径不涉及私钥解密，但 `pkcs11` 路径仍会访问模块/令牌设备。

## 2. OIDC token 获取与 flow 选择

### 2.1 `RetrieveIDToken`

原文件 `internal/auth/auth.go` L56-77：

```go
func RetrieveIDToken(ctx context.Context, c IDTokenConfig) (string, error) {
	idToken, err := ReadIDToken(ctx, c.TokenOrPath, c.DisableProviders, c.Provider)
	if err != nil {
		return "", fmt.Errorf("reading ID token: %w", err)
	}
	if idToken != "" {
		return idToken, nil
	}
	flow, err := GetOAuthFlow(c.AuthFlow, idToken)
	if err != nil {
		return "", fmt.Errorf("setting auth flow: %w", err)
	}
	oidcIssuerSvc, err := root.SelectService(c.OIDCServices, SigstoreOIDCIssuerAPIVersions, time.Now())
	if err != nil {
		return "", fmt.Errorf("selecting OIDC issuer: %w", err)
	}
	_, idToken, err = AuthenticateCaller(flow, idToken, oidcIssuerSvc.URL, c.ClientID, c.ClientSecret, c.RedirectURL)
	if err != nil {
		return "", fmt.Errorf("authenticating caller: %w", err)
	}
	return idToken, err
}
```

要点：

1. 流程顺序：`ReadIDToken` 获取 token（显式或 ambient provider）→ `GetOAuthFlow` 确定 flow → `root.SelectService` 选择 OIDC 服务 → `AuthenticateCaller` 完成认证并返回 token。
2. 如果 `ReadIDToken` 已经拿到 token，后续 flow 可能直接进入 `token` 分支或仍按显式 flow 校验；任何一步失败都会返回错误，keyless 签名中止。
3. `root` 与 `OIDC` 服务选择来自外部模块（`sigstore/sigstore` 的 `oauthflow`/`root`），本专题未归档其内部实现；本页只确认调用顺序与参数。

### 2.2 `ReadIDToken`

原文件 `internal/auth/auth.go` L80-102：

```go
func ReadIDToken(ctx context.Context, tokOrPath string, disableProviders bool, oidcProvider string) (string, error) {
	idToken, err := idToken(tokOrPath)
	if err != nil {
		return "", fmt.Errorf("getting id token: %w", err)
	}
	var provider providers.Interface
	// If token is not set in the options, get one from the provders
	if idToken == "" && providers.Enabled(ctx) && !disableProviders {
		if oidcProvider != "" {
			provider, err = providers.ProvideFrom(ctx, oidcProvider)
			if err != nil {
				return "", fmt.Errorf("getting provider: %w", err)
			}
			idToken, err = provider.Provide(ctx, "sigstore")
		} else {
			idToken, err = providers.Provide(ctx, "sigstore")
		}
		if err != nil {
			return "", fmt.Errorf("fetching ambient OIDC credentials: %w", err)
		}
	}
	return idToken, nil
}
```

要点：

1. 先解析显式传入的 `idToken`（可能是原始 JWT 或文件路径，见 2.4 的 `idToken` 辅助函数）。
2. 若 `providers.Enabled(ctx)` 为真且未禁用 ambient providers：如果指定了 provider 名称则调用 `providers.ProvideFrom(ctx, provider, "sigstore")`，否则调用 `providers.Provide(ctx, "sigstore")`；未启用 providers 时返回错误，提示需要提供 token 或启用 provider。
3. 注意这里只把 provider 的“启用状态”作为门控；`Provide` 内部逐个尝试已注册 provider，第一个成功的 token 被采用（见 5.1）。若环境同时存在多个来源，优先级由 `providers/all` 的导入顺序决定。

### 2.3 `GetOAuthFlow` 与 `AuthenticateCaller`

原文件 `internal/auth/auth.go` L105-143：

```go
func GetOAuthFlow(authFlow, idToken string) (string, error) {
	var flow string
	switch {
	case authFlow != "":
		// Caller manually set flow option.
		flow = authFlow
	case idToken != "":
		flow = flowToken
	case !term.IsTerminal(0):
		fmt.Fprintln(os.Stderr, "Non-interactive mode detected, using device flow.")
		flow = flowDevice
	default:
		flow = flowNormal
	}
	return flow, nil
}

// AuthenticateCaller performs an OpenID Connect authentication to exchange credentials for an identity token
func AuthenticateCaller(flow, idToken, oidcIssuer, oidcClientID, oidcClientSecret, oidcRedirectURL string) (string, string, error) {
	var tokenGetter oauthflow.TokenGetter
	switch flow {
	case flowClientCredentials:
		tokenGetter = oauthflow.NewClientCredentialsFlow(oidcIssuer)
	case flowDevice:
		tokenGetter = oauthflow.NewDeviceFlowTokenGetterForIssuer(oidcIssuer)
	case flowNormal:
		tokenGetter = oauthflow.DefaultIDTokenGetter
	case flowToken:
		tokenGetter = &oauthflow.StaticTokenGetter{RawToken: idToken}
	default:
		return "", "", fmt.Errorf("unsupported oauth flow: %s", flow)
	}

	tok, err := oauthflow.OIDConnect(oidcIssuer, oidcClientID, oidcClientSecret, oidcRedirectURL, tokenGetter)
	if err != nil {
		return "", "", err
	}
	return tok.Subject, tok.RawString, nil
}
```

要点：

1. `GetOAuthFlow`（L105-120）的顺序：显式 flow 优先；存在 token 时选 `token`；非终端交互且未显式指定时提示使用 device flow；否则选 `normal` 交互式浏览器流程。
2. `AuthenticateCaller`（L123-143）按 flow 分派：`client_credentials` 使用 `NewClientCredentialsFlow`；`device` 使用 `NewDeviceFlowTokenGetterForIssuer`；`normal` 使用 `DefaultIDTokenGetter`；`token` 使用 `StaticTokenGetter`；最终都经 `oauthflow.OIDConnect` 返回 token。
3. 非终端环境（CI/容器）若没有 token/provider 且未指定 device，`GetOAuthFlow` 会尝试 device flow 提示；这可能在日志中产生设备码/URL，检测上属于 OIDC 交互路径的线索。

### 2.4 `idToken` 的 JWT/文件启发式

原文件 `internal/auth/auth.go` L147-155：

```go
func idToken(s string) (string, error) {
	// If this is a valid raw token or is empty, just return it
	if _, err := jwt.ParseSigned(s, []jose.SignatureAlgorithm{"RS256"}); err == nil || s == "" {
		return s, nil
	}

	// Otherwise, if this is a path to a token return the contents
	c, err := os.ReadFile(s)
	return string(c), err
```

要点：

1. 当显式 token 字符串看起来是 RS256 JWT（三段式且头部 `alg` 为 RS256）时原样返回；否则把它当作文件路径读取。
2. 这意味着非 RS256 的 JWT（如 ES256）不会被识别为原始 token，而会被当文件名打开；如果路径不存在会报文件读取错误。该设计限制与检测特征都值得注意：异常 `--identity-token` 值可能表现为文件访问错误而非 token 解析错误。
3. 该辅助函数不访问网络；真正的 token 刷新/校验在 `oauthflow.OIDConnect` 内（外部模块）。

## 3. `SignData`、证书提供者与证书扩展

### 3.1 `SignData` 前半：信任根与证书/公钥提供者

原文件 `pkg/cosign/bundle/sign.go` L41-94：

```go
func SignData(ctx context.Context, content sign.Content, keypair sign.Keypair, idToken string, cert []byte, certChain []byte, signingConfig *root.SigningConfig, trustedMaterial root.TrustedMaterial, opts SignOptions) ([]byte, error) {
	var bundleOpts sign.BundleOptions

	if trustedMaterial != nil {
		bundleOpts.TrustedRoot = trustedMaterial
	}

	switch {
	case opts.CertificateProvider != nil:
		bundleOpts.CertificateProvider = opts.CertificateProvider
		if idToken != "" {
			bundleOpts.CertificateProviderOptions = &sign.CertificateProviderOptions{
				IDToken: idToken,
			}
		}
	case idToken != "":
		provider, err := newFulcioProvider(signingConfig)
		if err != nil {
			return nil, err
		}
		bundleOpts.CertificateProvider = provider
		bundleOpts.CertificateProviderOptions = &sign.CertificateProviderOptions{
			IDToken: idToken,
		}
	case cert != nil && len(certChain) > 0:
		bundleOpts.CertificateChainProvider = &localCertChainProvider{cert: cert, chain: certChain}
	case cert != nil:
		bundleOpts.CertificateProvider = &localCertProvider{cert}
	default:
		publicKeyPem, err := keypair.GetPublicKeyPem()
		if err != nil {
			return nil, err
		}
		block, _ := pem.Decode([]byte(publicKeyPem))
		pubKey, err := x509.ParsePKIXPublicKey(block.Bytes)
		if err != nil {
			log.Fatal(err)
		}
		verifier, err := signature.LoadDefaultVerifier(pubKey)
		if err != nil {
			log.Fatal(err)
		}
		key := root.NewExpiringKey(verifier, time.Time{}, time.Time{})
		keyTrustedMaterial := root.NewTrustedPublicKeyMaterial(func(_ string) (root.TimeConstrainedVerifier, error) {
			return key, nil
		})
		if bundleOpts.TrustedRoot != nil {
			trustedMaterial := &verifyTrustedMaterial{
				TrustedMaterial:    bundleOpts.TrustedRoot,
				keyTrustedMaterial: keyTrustedMaterial,
			}
			bundleOpts.TrustedRoot = trustedMaterial
		}
	}
```

要点：

1. 首先要求 `TrustedRoot` 非空（L44-46）；这体现 v3 签名的前提是具备 trusted root（TUF/显式 trusted-root/默认），用于选择 Fulcio/Rekor/TSA 服务与校验材料。
2. 证书来源按顺序选择：`CertificateProvider` 与 idToken 同时存在时创建 `newFulcioProvider` 并可选缓存（L48-64）；提供 cert+chain 时用 `localCertChainProvider`（L65-66）；仅提供 cert 时用 `localCertProvider`（L67-68）；否则进入公钥分支，用 `NewTrustedPublicKeyMaterial` 从验签者构造信任材料（L69-94）。
3. 公钥分支意味着非证书签名（长期密钥/KMS/硬件）不依赖 Fulcio；证书分支则把 Fulcio 返回的证书/链写入签名的 `VerificationMaterial`。这两条分支决定验证侧走 keyless 证书校验还是公钥校验。

### 3.2 TSA/Rekor 选择、v2 约束与序列化

原文件 `pkg/cosign/bundle/sign.go` L96-152：

```go
	if len(signingConfig.TimestampAuthorityURLs()) != 0 {
		tsaSvcs, err := root.SelectServices(signingConfig.TimestampAuthorityURLs(),
			signingConfig.TimestampAuthorityURLsConfig(), sign.TimestampAuthorityAPIVersions, time.Now())
		if err != nil {
			log.Fatal(err)
		}
		for _, tsaSvc := range tsaSvcs {
			tsaOpts := &sign.TimestampAuthorityOptions{
				URL:     tsaSvc.URL,
				Timeout: 30 * time.Second,
				Retries: 1,
			}
			if opts.TSAClientTransport != nil {
				tsaOpts.Transport = opts.TSAClientTransport
			}
			bundleOpts.TimestampAuthorities = append(bundleOpts.TimestampAuthorities, sign.NewTimestampAuthority(tsaOpts))
		}
	}

	var usingRekorV2 bool
	if len(signingConfig.RekorLogURLs()) != 0 {
		rekorSvcs, err := root.SelectServices(signingConfig.RekorLogURLs(),
			signingConfig.RekorLogURLsConfig(), sign.RekorAPIVersions, time.Now())
		if err != nil {
			return nil, err
		}
		for _, rekorSvc := range rekorSvcs {
			if rekorSvc.MajorAPIVersion == 2 {
				usingRekorV2 = true
			}
			rekorOpts := &sign.RekorOptions{
				BaseURL: rekorSvc.URL,
				Timeout: 90 * time.Second,
				Retries: 1,
				Version: rekorSvc.MajorAPIVersion,
			}
			bundleOpts.TransparencyLogs = append(bundleOpts.TransparencyLogs, sign.NewRekor(rekorOpts))
		}
	}
	// When requesting a short-lived Fulcio certificate, a timestamp must be provided during
	// verification. It can come from either Rekor v1 providing a signed entry timestamp, or
	// from a timestamp authority. Rekor v2 doesn't timestamp entries, so when a client
	// is configured to use Rekor v2 when retrieving a Fulcio certificate, we enforce
	// that a timestamp authority is provided as well.
	if usingRekorV2 && len(bundleOpts.TimestampAuthorities) == 0 && idToken != "" {
		return nil, fmt.Errorf("a timestamp authority must be provided to request a short-lived certificate that will be logged to Rekor")
	}

	spinner := ui.NewSpinner(ctx, "Signing artifact...")
	defer spinner.Stop()

	bundle, err := sign.Bundle(content, keypair, bundleOpts)
	if err != nil {
		return nil, fmt.Errorf("error signing bundle: %w", err)
	}
	return protojson.Marshal(bundle)
}
```

要点：

1. 先选择 TSA 服务并构造 client，超时 30s、重试 1 次（L96-113）；再选择 Rekor 服务，超时 90s、重试 1 次（L115-134）。这些超时/重试值是签名时服务交互的固定行为特征。
2. 特殊约束（L135-142）：当 Rekor 为 v2 且没有配置 TSA 且存在 idToken 时直接报错，因为 v2 模式依赖 TSA 提供可信时间；随后调用 `sign.Bundle`（L147）生成 protobuf bundle 并 `protojson.Marshal`（L151）返回。
3. `sign.Bundle` 与 TSA/Rekor client 内部实现来自外部 `sigstore/sigstore-go` 等模块，本专题未归档；本页确认的是 cosign 侧服务选择、超时/重试与约束条件。

### 3.3 `localCertChainProvider`

原文件 `pkg/cosign/bundle/sign.go` L175-202：

```go
type localCertChainProvider struct {
	cert  []byte
	chain []byte
}

func (c *localCertChainProvider) GetCertificateChain(_ context.Context, _ sign.Keypair, _ *sign.CertificateProviderOptions) ([][]byte, error) {
	leafCerts, err := cryptoutils.UnmarshalCertificatesFromPEM(c.cert)
	if err != nil || len(leafCerts) == 0 {
		return nil, fmt.Errorf("could not decode leaf certificate")
	}
	chainCerts, err := cryptoutils.UnmarshalCertificatesFromPEM(c.chain)
	if err != nil || len(chainCerts) == 0 {
		return nil, fmt.Errorf("could not decode certificate chain")
	}

	leaf := leafCerts[0]
	derChain := [][]byte{leaf.Raw}
	for _, cert := range chainCerts {
		if cert.Equal(leaf) {
			continue
		}
		if isSelfSigned(cert) {
			continue
		}
		derChain = append(derChain, cert.Raw)
	}
	return derChain, nil
}
```

要点：

1. 当调用方提供叶证书与证书链时，该 provider 去掉叶证书和自签根，只保留中间证书链（L175-202）；`isSelfSigned`（L204-209）通过 subject/issuer 与签名自校验判断根。
2. 该逻辑保证 bundle 的证书链字段不重复包含叶证书/根证书（根由验证方信任材料提供）；与 `pkg/cosign/tsa.go:134-154` 的证书链拆分方式类似，但作用对象是签名者证书而非 TSA 证书。
3. 若调用方提供的链顺序错乱或缺少根，可能导致中间链不完整；`SignData` 仅按证书/链字段序列化，不会重新验证链的合法性（验证发生在签发后的验证器/服务端）。

### 3.4 X.509 扩展 OID 与 `certExtensions`

原文件 `pkg/cosign/certextensions.go` L26-56：

```go
var (
	// Fulcio cert-extensions, documented here: https://github.com/sigstore/fulcio/blob/main/docs/oid-info.md
	CertExtensionOIDCIssuer               = "1.3.6.1.4.1.57264.1.1"
	CertExtensionGithubWorkflowTrigger    = "1.3.6.1.4.1.57264.1.2"
	CertExtensionGithubWorkflowSha        = "1.3.6.1.4.1.57264.1.3"
	CertExtensionGithubWorkflowName       = "1.3.6.1.4.1.57264.1.4"
	CertExtensionGithubWorkflowRepository = "1.3.6.1.4.1.57264.1.5"
	CertExtensionGithubWorkflowRef        = "1.3.6.1.4.1.57264.1.6"

	CertExtensionMap = map[string]string{
		CertExtensionOIDCIssuer:               "oidcIssuer",
		CertExtensionGithubWorkflowTrigger:    "githubWorkflowTrigger",
		CertExtensionGithubWorkflowSha:        "githubWorkflowSha",
		CertExtensionGithubWorkflowName:       "githubWorkflowName",
		CertExtensionGithubWorkflowRepository: "githubWorkflowRepository",
		CertExtensionGithubWorkflowRef:        "githubWorkflowRef",
	}
)

func (ce *CertExtensions) certExtensions() map[string]string {
	extensions := map[string]string{}
	for _, ext := range ce.Cert.Extensions {
		readableName, ok := CertExtensionMap[ext.Id.String()]
		if ok {
			extensions[readableName] = string(ext.Value)
		} else {
			extensions[ext.Id.String()] = string(ext.Value)
		}
	}
	return extensions
}
```

要点：

1. 定义 GitHub OIDC 扩展 OID `1.3.6.1.4.1.57264.1.1`～`.1.6`，依次对应 OIDC Issuer、Workflow Trigger、Workflow SHA、Workflow Name、Workflow Repository、Workflow Ref。
2. `certExtensions`（L45-56）遍历证书扩展，识别为命名字段；未识别的 OID 以 OID 字符串保存。`Get*`（L58-86）提供读取器。
3. 验证侧 `CheckCertificatePolicy`（`pkg/cosign/verify.go:510-575`）与 `validateCertExtensions`（L577-618）对 `Identities` 中的 issuer/subject 及五个 workflow 扩展做精确比对；检测上这些 OID 出现在证书中时可直接映射 GitHub Actions 工作流身份。

## 4. Fulcio roots、TUF 与 `initialize`

### 4.1 `initRoots`：root 与 intermediate 的拆分

原文件 `internal/pkg/cosign/fulcio/fulcioroots/fulcioroots.go` L66-103：

```go
func initRoots() (*x509.CertPool, *x509.CertPool, error) {
	rootPool := x509.NewCertPool()
	// intermediatePool should be nil if no intermediates are found
	var intermediatePool *x509.CertPool

	rootEnv := env.Getenv(env.VariableSigstoreRootFile)
	if rootEnv != "" {
		raw, err := os.ReadFile(rootEnv)
		if err != nil {
			return nil, nil, fmt.Errorf("error reading root PEM file: %w", err)
		}
		certs, err := cryptoutils.UnmarshalCertificatesFromPEM(raw)
		if err != nil {
			return nil, nil, fmt.Errorf("error unmarshalling certificates: %w", err)
		}
		for _, cert := range certs {
			// root certificates are self-signed
			if bytes.Equal(cert.RawSubject, cert.RawIssuer) {
				rootPool.AddCert(cert)
			} else {
				if intermediatePool == nil {
					intermediatePool = x509.NewCertPool()
				}
				intermediatePool.AddCert(cert)
			}
		}
	} else {
		var err error
		rootPool, err = fulcioroots.Get()
		if err != nil {
			return nil, nil, err
		}
		intermediatePool, err = fulcioroots.GetIntermediates()
		if err != nil {
			return nil, nil, err
		}
	}
	return rootPool, intermediatePool, nil
```

要点：

1. 单例 `Get`/`GetIntermediates` 首次调用 `initRoots`（L30-64 中定义单例与 `ReInit`）。`initRoots` 优先读取 `SIGSTORE_ROOT_FILE` 指向文件中的 PEM 证书（L71-91）。
2. 对每个证书，按 `RawSubject` 与 `RawIssuer` 是否相等区分自签根与中间证书：自签进入 `rootPool`，否则进入 `intermediatePool`（L71-91）。
3. 若未设置 `SIGSTORE_ROOT_FILE`，回退到外部 `fulcioroots.Get`/`GetIntermediates`（L92-102，来自 `sigstore/sigstore`）。该环境变量因此是替换/注入 Fulcio 信任根的直接入口，检测上应重点观察其文件内容与来源。

### 4.2 `setTUFOpts`、`setTUFMirror` 与 `setTUFRootJSON`

原文件 `pkg/cosign/tuf.go` L75-138：

```go
func setTUFOpts() (*tuf.Options, error) {
	opts := tuf.DefaultOptions()
	if tufCacheDir := env.Getenv(env.VariableTUFRootDir); tufCacheDir != "" { //nolint:forbidigo
		opts.CachePath = tufCacheDir
	}
	err := setTUFMirror(opts)
	if err != nil {
		return nil, fmt.Errorf("error setting TUF mirror: %w", err)
	}
	if opts.RepositoryBaseURL == tuf.DefaultMirror {
		// Using the default mirror, so just use the embedded root.json.
		return opts, nil
	}
	err = setTUFRootJSON(opts)
	if err != nil {
		return nil, fmt.Errorf("error setting root: %w", err)
	}
	return opts, nil
}

func setTUFMirror(opts *tuf.Options) error {
	if tufMirror := env.Getenv(env.VariableTUFMirror); tufMirror != "" { //nolint:forbidigo
		opts.RepositoryBaseURL = tufMirror
		return nil
	}
	// try using the mirror set by `cosign initialize`
	cachedRemote := filepath.Join(opts.CachePath, "remote.json")
	remoteBytes, err := os.ReadFile(cachedRemote)
	if errors.Is(err, os.ErrNotExist) {
		return nil // `cosign initialize` wasn't run, so use the default
	}
	if err != nil {
		return fmt.Errorf("error reading remote.json: %w", err)
	}
	remote := make(map[string]string)
	err = json.Unmarshal(remoteBytes, &remote)
	if err != nil {
		return fmt.Errorf("error unmarshalling remote.json: %w", err)
	}
	opts.RepositoryBaseURL = remote["mirror"]
	return nil
}

func setTUFRootJSON(opts *tuf.Options) error {
	// TUF root set by TUF_ROOT_JSON
	if tufRootJSON := env.Getenv(env.VariableTUFRootJSON); tufRootJSON != "" { //nolint:forbidigo
		rootJSONBytes, err := os.ReadFile(tufRootJSON)
		if err != nil {
			return fmt.Errorf("error reading root.json given by TUF_ROOT_JSON")
		}
		opts.Root = rootJSONBytes
		return nil
	}
	// Look for cached root.json
	cachedRootJSON := filepath.Join(opts.CachePath, tuf.URLToPath(opts.RepositoryBaseURL), "root.json")
	if _, err := os.Stat(cachedRootJSON); !os.IsNotExist(err) {
		rootJSONBytes, err := os.ReadFile(cachedRootJSON)
		if err != nil {
			return fmt.Errorf("error reading cached root.json")
		}
		opts.Root = rootJSONBytes
		return nil
	}
	return fmt.Errorf("could not find cached root.json")
```

要点：

1. `setTUFOpts`（L75-93）设置 TUF 缓存目录（`TUF_ROOT`）与 TUF 客户端选项：默认 mirror 使用内嵌 root；若使用自定义/远程 mirror，则要求本地缓存 `root.json`，否则后续会失败。
2. `setTUFMirror`（L95-116）优先读取 `TUF_MIRROR`，否则从 `remote.json` 读取 mirror 配置；`setTUFRootJSON`（L118-138）优先读取 `TUF_ROOT_JSON`，否则读取缓存目录下的 `root.json`，找不到时报 `could not find cached root.json`。
3. 这些覆盖变量与缓存文件直接决定 TUF 信任根/签名配置/公钥来源；`initialize` 缓存重置（见 4.3）后若未成功拉取新根，可能出现 `could not find cached root.json`。

### 4.3 `doInitialize`：缓存清理、remote.json 与回退

原文件 `cmd/cosign/cli/initialize/init.go` L47-115：

```go
func doInitialize(ctx context.Context, root, mirror, rootChecksum string, forceSkipChecksumValidation bool) error {
	// Get the initial trusted root contents.
	var rootFileBytes []byte
	var err error
	if root != "" {
		if !forceSkipChecksumValidation {
			if rootChecksum == "" && (strings.HasPrefix(root, "http://") || strings.HasPrefix(root, "https://")) {
				fmt.Fprintln(os.Stderr, options.RootWithoutChecksumDeprecation)
			}
		}
		verifyChecksum := !forceSkipChecksumValidation && (rootChecksum != "")
		if verifyChecksum {
			rootFileBytes, err = blob.LoadFileOrURLWithChecksum(root, rootChecksum)
		} else {
			rootFileBytes, err = blob.LoadFileOrURL(root)
		}
		if err != nil {
			return err
		}
	}

	opts := tuf.DefaultOptions()
	if root != "" {
		opts.Root = rootFileBytes
	}
	if mirror != "" {
		opts.RepositoryBaseURL = mirror
		if mirror == tuf.StagingMirror {
			opts.Root = tuf.StagingRoot()
		}
	}
	if tufCacheDir := env.Getenv(env.VariableTUFRootDir); tufCacheDir != "" { //nolint:forbidigo
		opts.CachePath = tufCacheDir
	}

	// Leave a hint for where the current remote is. Adopted from sigstore/sigstore TUF client.
	remote := map[string]string{"mirror": opts.RepositoryBaseURL}
	remoteBytes, err := json.Marshal(remote)
	if err != nil {
		return err
	}
	if err := os.RemoveAll(opts.CachePath); err != nil {
		return fmt.Errorf("clearing cache directory: %w", err)
	}
	if err := os.MkdirAll(opts.CachePath, 0o700); err != nil {
		return fmt.Errorf("creating cache directory: %w", err)
	}
	if err := os.WriteFile(filepath.FromSlash(filepath.Join(opts.CachePath, "remote.json")), remoteBytes, 0o600); err != nil {
		return fmt.Errorf("storing remote: %w", err)
	}

	// Cache the signing config from the TUF repository
	_, err = tufroot.FetchSigningConfigWithOptions(opts)
	if err != nil {
		ui.Warnf(ctx, "Could not fetch signing_config.json from the TUF mirror (encountered error: %v). It is recommended to use a signing config file rather than provide service URLs when signing.", err)
	}
	// Cache the trusted root from the TUF repository
	trustedRoot, err := tufroot.NewLiveTrustedRoot(opts)
	if err != nil {
		ui.Warnf(ctx, "Could not fetch trusted_root.json from the TUF mirror (encountered error: %v), falling back to individual targets. It is recommended to update your TUF metadata repository to include trusted_root.json.", err)
	}
	if trustedRoot != nil {
		return nil
	}

	// The mirror did not have a trusted_root.json, so initialize the legacy TUF targets.
	if err := tufv1.Initialize(ctx, mirror, rootFileBytes); err != nil {
		return err
	}
```

要点：

1. `doInitialize`（L47-127 的前半）可校验 root 的校验和（L51-66），设置 TUF 选项/mirror/staging/缓存环境（L68-80），读取/写入 `remote.json`（L83-96）。
2. 关键执行序列：先 `os.RemoveAll(opts.CachePath)`（L88-90），再 `MkdirAll(..., 0700)`（L91-93），以 0600 写 `remote.json`（L94-96）；随后尝试 `FetchSigningConfig`（L99-102）与 `NewLiveTrustedRoot`（L104-110），失败或没有 trusted_root 时回退 legacy `tufv1.Initialize`（L113-115），最后打印状态（L117-126）。
3. `RemoveAll` 属于破坏性缓存重置：若 `CachePath` 被错误配置/覆盖，可能删除非预期目录（取决于上层 CLI 校验）；检测上这是高风险的文件删除+重建事件。初始化后 trusted root/签名配置的写入权限与来源也是信任链起点的观测点。

## 5. providers 接口与 GitHub provider

### 5.1 注册表与 `Provide` 选择顺序

原文件 `pkg/providers/interface.go` L45-106：

```go
func Register(name string, p Interface) {
	m.Lock()
	defer m.Unlock()

	for _, pe := range providers {
		if pe.Name == name {
			panic(fmt.Sprintf("duplicate provider for name %q, %T and %T", name, pe.Provider, p))
		}
	}
	providers = append(providers, ProviderEntry{Name: name, Provider: p})
}

// Enabled checks whether any of the registered providers are enabled in this execution context.
func Enabled(ctx context.Context) bool {
	m.Lock()
	defer m.Unlock()

	for _, pe := range providers {
		if pe.Provider.Enabled(ctx) {
			return true
		}
	}
	return false
}

// Provide fetches an OIDC token from one of the active providers.
func Provide(ctx context.Context, audience string) (string, error) {
	m.Lock()
	defer m.Unlock()

	var id string
	var err error
	for _, pe := range providers {
		p := pe.Provider
		if !p.Enabled(ctx) {
			continue
		}
		id, err = p.Provide(ctx, audience)
		if err == nil {
			return id, nil
		}
	}
	// return the last id/err combo, unless there wasn't an error in
	// which case provider.Enabled() wasn't checked.
	if err == nil {
		err = errors.New("no providers are enabled, check providers.Enabled() before providers.Provide()")
	}
	return id, err
}

// ProvideFrom fetches the specified provider
func ProvideFrom(_ context.Context, provider string) (Interface, error) {
	m.Lock()
	defer m.Unlock()

	for _, p := range providers {
		if p.Name == provider {
			return p.Provider, nil
		}
	}
	return nil, fmt.Errorf("%s is not a valid provider", provider)
}
```

要点：

1. `Register` 把 provider 名与构造函数登记到全局 map，重名直接 panic（L45-55）；`Enabled` 调用 provider 的探测逻辑（L58-68）；`Provide` 遍历所有已启用且未被排除的 provider，第一个成功返回的 token 即被采用，全部失败返回最后一个错误（L71-93）。
2. `ProvideFrom`（L96-106）按名字精确调用指定 provider；`Providers`（L108-113）返回已注册名字列表。`pkg/providers/all/all.go:16-33` 的导入顺序决定优先级：github → buildkite → envvar → filesystem → google → spiffe。
3. 因此环境同时存在 `SIGSTORE_ID_TOKEN` 与 GitHub Actions 请求变量时，github 优先；`--oidc-disable-ambient-providers` 可整体关闭 ambient 探测，`--oidc-provider` 指定单一来源。检测上应记录各环境变量/文件/socket 的存在与取值来源，而不只看最终 token。

### 5.2 GitHub Actions provider

原文件 `pkg/providers/github/github.go` L52-116：

```go
// Enabled implements providers.Interface
func (ga *githubActions) Enabled(_ context.Context) bool {
	if env.Getenv(env.VariableGitHubRequestToken) == "" {
		return false
	}
	if env.Getenv(env.VariableGitHubRequestURL) == "" {
		return false
	}
	return true
}

// Provide implements providers.Interface
func (ga *githubActions) Provide(ctx context.Context, audience string) (string, error) {
	url := env.Getenv(env.VariableGitHubRequestURL) + "&audience=" + audience

	req, err := http.NewRequestWithContext(ctx, http.MethodGet, url, nil)
	if err != nil {
		return "", err
	}

	// May be replaced by a different client if we hit HTTP_1_1_REQUIRED.
	client := http.DefaultClient

	// Retry up to 3 times.
	for i := 0; ; i++ {
		req.Header.Set("Authorization", "bearer "+env.Getenv(env.VariableGitHubRequestToken))
		resp, err := client.Do(req)
		if err != nil {
			if i == 2 {
				return "", err
			}

			// This error isn't exposed by net/http, and retrying this with the
			// DefaultClient will fail because it will just use HTTP2 again.
			// I don't know why go doesn't do this for us.
			if strings.Contains(err.Error(), "HTTP_1_1_REQUIRED") {
				http1transport := http.DefaultTransport.(*http.Transport).Clone()
				http1transport.ForceAttemptHTTP2 = false

				client = &http.Client{
					Transport: http1transport,
				}
			}

			fmt.Fprintf(os.Stderr, "error fetching GitHub OIDC token (will retry): %v\n", err)
			time.Sleep(time.Second)
			continue
		}
		defer resp.Body.Close()

		if resp.StatusCode != http.StatusOK {
			body, _ := io.ReadAll(io.LimitReader(resp.Body, maxErrorBodyBytes))
			return "", fmt.Errorf("identity token request to provider %s failed with status %s: %q",
				providerName, resp.Status, strings.TrimSpace(string(body)))
		}

		var payload struct {
			Value string `json:"value"`
		}
		decoder := json.NewDecoder(resp.Body)
		if err := decoder.Decode(&payload); err != nil {
			return "", fmt.Errorf("invalid identity token response from provider %s: %w", providerName, err)
		}
		return payload.Value, nil
	}
```

要点：

1. provider 名为 `github-actions`（L32-61 定义）；`Enabled` 要求同时设置 `ACTIONS_ID_TOKEN_REQUEST_TOKEN` 与 `ACTIONS_ID_TOKEN_REQUEST_URL`。
2. `Provide`（L64-116）在请求 URL 后追加 `&audience=` 参数，使用 `Authorization: bearer <token>` 发起 GET/POST 请求；最多重试 3 次，遇到 `HTTP_1_1_REQUIRED` 错误时禁用 HTTP/2；非 200 响应会携带最多 256 字节 body 作为错误信息。
3. 响应解析 JSON 的 `value` 字段作为 OIDC token。检测上 GitHub OIDC 请求的 URL 主机、audience、bearer 认证与重试行为可作为 CI 身份获取特征；`ACTIONS_ID_TOKEN_REQUEST_*` 出现在非 GitHub runner 上尤其值得关注。

## 6. Kubernetes、PIV 与 PKCS#11

### 6.1 Kubernetes Secret 数据键与引用解析

原文件 `pkg/cosign/kubernetes/secret.go` L99-129：

```go
// creates a secret with the following data:
// * cosign.key
// * cosign.pub
// * cosign.password
func secret(keys *cosign.KeysBytes, namespace, name string, data map[string][]byte, immutable bool) *v1.Secret {
	if data == nil {
		data = map[string][]byte{}
	}
	data["cosign.key"] = keys.PrivateBytes
	data["cosign.pub"] = keys.PublicBytes
	data["cosign.password"] = keys.Password()

	obj := metav1.ObjectMeta{
		Name:      name,
		Namespace: namespace,
	}

	// For Kubernetes >= 1.21, set Immutable by default
	if immutable {
		return &v1.Secret{
			ObjectMeta: obj,
			Data:       data,
			Immutable:  ptr.To[bool](true),
		}
	}

	return &v1.Secret{
		ObjectMeta: obj,
		Data:       data,
	}
}
```

要点：

1. 该段给出 Secret 数据键常量/读取逻辑：`cosign.key`、`cosign.pub`、`cosign.password`；`GetKeyPairSecret`/`KeyPairSecret`（L35-97）负责生成、创建/更新 immutable Secret 并写出 0600 的 `cosign.pub`。
2. `parseRef`（L131-137）把 `k8s://<namespace>/<secret>` 解析为 namespace 与 secret 名；不合法格式报错。`pkg/signature/keys.go:131-139、182-191` 分别读取 `cosign.key`/`cosign.password` 与 `cosign.pub`。
3. Kubernetes API 的 Secret GET/CREATE/UPDATE 审计可直接反映这些键名与 namespace/secret 名；“更新 immutable Secret”在 Kubernetes 语义下通常失败，代码同时包含创建/更新路径，具体行为未实测。

### 6.2 PIV `SignerVerifier`

原文件 `pkg/cosign/pivkey/pivkey.go` L234-260：

```go
func (k *Key) SignerVerifier() (signature.SignerVerifier, error) {
	if k.card == nil {
		return nil, KeyNotInitialized
	}
	if k.slot == nil {
		return nil, SlotNotSet
	}
	cert, err := k.card.Attest(*k.slot)
	if err != nil {
		return nil, err
	}
	k.Pub = cert.PublicKey

	var auth piv.KeyAuth
	if k.pin == "" {
		auth.PINPrompt = getPin
	} else {
		auth.PIN = k.pin
	}
	privKey, err := k.card.PrivateKey(*k.slot, cert.PublicKey, auth)
	if err != nil {
		return nil, err
	}
	k.Priv = privKey

	return k, nil
}
```

要点：

1. `SignerVerifier` 通过 `Attest` 获取公钥、按需提示/使用已配置 PIN，并返回私钥实现；`pivkey.go` 顶部 build tag（L1-2）表明该功能只在支持的平台/构建启用。
2. `GetKey`（L53-69）要求当前恰好一张卡（否则报错），`GetKeyWithSlot`（L71-80）按 slot 选择，`Close`（L82-89）清除 PIN；`Sign`（L262-270）使用 SHA-256，`SignMessage`（L272-283）先摘要后签名。
3. 检测上 PIV/智能卡路径表现为对 PC/SC/设备节点的访问、证书读取、PIN 提示/缓存以及签名调用；`--sk`/`--slot` 参数是其显式入口。

### 6.3 PKCS#11 模块路径与安全校验

原文件 `pkg/cosign/pkcs11key/pkcs11key.go` L69-79：

```go
	// modulePath must be specified and must point to the absolute path of the PKCS11 module.
	if !filepath.IsAbs(config.ModulePath) {
		return nil, errors.New("modulePath does not point to an absolute path")
	}
	info, err := os.Stat(config.ModulePath)
	if err != nil {
		return nil, fmt.Errorf("access modulePath: %w", err)
	}
	if !info.Mode().IsRegular() {
		return nil, errors.New("modulePath does not point to a regular file")
	}
```

要点：

1. `GetKeyWithURIConfig` 要求 `modulePath` 非空、为绝对路径、且指向普通文件（symlink 解析后检查），否则报错；这避免了相对路径/目录/不存在模块的误用。
2. 函数先加载 PKCS#11 模块（具体加载库调用在外部），再解析 `keyLabel`/`KeyID`、token/slot；`pkg/cosign/pkcs11key/pkcs11key.go` 顶部 build tag（L1）表明仅在对应构建启用。
3. 模块路径来自配置/`COSIGN_PKCS11_MODULE_PATH`；检测上模块文件读取（`.dll`/`.so`/`.dylib`）与绝对路径是硬件密钥路径的明显信号，需确认模块文件哈希/来源是否可信。

### 6.4 PKCS#11 密钥查找判空与忽略证书

该段未单列节选，静态阅读要点如下（原文件 `pkg/cosign/pkcs11key/pkcs11key.go` L175-196）：

1. 查找密钥对后显式判断 nil（L175-180），避免把空对象继续传入签名/公钥接口导致 panic 或以错误密钥操作。
2. `COSIGN_PKCS11_IGNORE_CERTIFICATE=1` 时跳过证书读取（L186-194），只使用硬件私钥/公钥；这适用于无证书或证书不匹配的场景，但也意味着绕过了证书与私钥的绑定校验。
3. PIN 来源顺序在此段之前：配置值 → `COSIGN_PKCS11_PIN` → 当 token 要求登录（`CKF_LOGIN_REQUIRED`）时从终端读取（L81-150）；`SlotID` 优先（L152-158）。PIN/环境变量/模块路径属于敏感组合。

## 7. 签名配置、OIDC/Fulcio/trusted-root 选项与环境变量

### 7.1 `signingconfig` 的解析、构造与写盘

原文件 `cmd/cosign/cli/signingconfig/signingconfig.go` L126-186：

```go
	for _, spec := range c.FulcioSpecs {
		svc, err := parseService(spec)
		if err != nil {
			return fmt.Errorf("parsing fulcio spec: %w", err)
		}
		fulcioServices = append(fulcioServices, svc)
	}

	for _, spec := range c.RekorSpecs {
		svc, err := parseService(spec)
		if err != nil {
			return fmt.Errorf("parsing rekor spec: %w", err)
		}
		rekorServices = append(rekorServices, svc)
	}

	for _, spec := range c.OIDCProviderSpecs {
		svc, err := parseService(spec)
		if err != nil {
			return fmt.Errorf("parsing oidc-provider spec: %w", err)
		}
		oidcProviders = append(oidcProviders, svc)
	}

	for _, spec := range c.TSASpecs {
		svc, err := parseService(spec)
		if err != nil {
			return fmt.Errorf("parsing tsa spec: %w", err)
		}
		tsaServices = append(tsaServices, svc)
	}

	signingConfig, err := root.NewSigningConfig(
		root.SigningConfigMediaType02,
		fulcioServices,
		oidcProviders,
		rekorServices,
		rekorConfig,
		tsaServices,
		tsaConfig,
	)
	if err != nil {
		return fmt.Errorf("creating signing config: %w", err)
	}

	scBytes, err := signingConfig.MarshalJSON()
	if err != nil {
		return err
	}

	if c.Out != "" {
		err = os.WriteFile(c.Out, scBytes, 0600)
		if err != nil {
			return err
		}
	} else {
		fmt.Println(string(scBytes))
	}

	return nil
}
```

要点：

1. `Exec` 中该段解析 Rekor/TSA 服务规格（`parseService`，L188-227）与键值对（`parseKVs`，L229-240）；`parseServiceConfig`（L242-275）支持 `ANY`、`ALL`、`EXACT:count` 三种选择策略。
2. 调用 `root.NewSigningConfig` 构造 `mediaType02` 配置（L158-166），并以 0600 写出到指定路径（L176-180）；`CreateCmd`（L30-46）提供 CLI 入口，`WithDefaultServices` 可加入 Rekor v2 默认服务（L86-110）。
3. 服务规格要求 url、api-version、start-time、operator（end-time 可选）；该配置文件决定签名时选择哪些 Rekor/TSA/CT 服务，是信任链与网络行为的重要来源。

### 7.2 OIDC 选项与 client secret 读取

原文件 `cmd/cosign/cli/options/oidc.go` L27-53：

```go
const DefaultOIDCIssuerURL = "https://oauth2.sigstore.dev/auth"

// OIDCOptions is the wrapper for OIDC related options.
type OIDCOptions struct {
	Issuer                  string
	ClientID                string
	clientSecretFile        string
	RedirectURL             string
	Provider                string
	DisableAmbientProviders bool
}

func (o *OIDCOptions) ClientSecret() (string, error) {
	if o.clientSecretFile != "" {
		clientSecretBytes, err := os.ReadFile(o.clientSecretFile)
		if err != nil {
			return "", fmt.Errorf("reading OIDC client secret: %w", err)
		}
		if !utf8.Valid(clientSecretBytes) {
			return "", fmt.Errorf("OIDC client secret in file %s not valid utf8", o.clientSecretFile)
		}
		clientSecretString := string(clientSecretBytes)
		clientSecretString = strings.TrimSpace(clientSecretString)
		return clientSecretString, nil
	}
	return "", nil
}
```

要点：

1. 默认 OIDC issuer 为 `https://oauth2.sigstore.dev/auth`（L27）；`OIDCOptions` 保存 issuer、client ID、client secret 文件、redirect URL、provider、disable ambient 等字段（L30-37）。
2. `ClientSecret`（L39-53）从文件读取内容、校验 UTF-8 并 `TrimSpace`；非 UTF-8/读取失败会返回错误；flag 注册（L58-77）提供 `--oidc-provider` 可选值 `[spiffe, google, github-actions, filesystem, buildkite-agent]` 与 `--oidc-disable-ambient-providers`。
3. 默认 redirect URL 为 `http://localhost:0/auth/callback`；检测上对本地回环回调、issuer 覆盖、client secret 文件读取的观测可还原交互式 OAuth 流程。

### 7.3 Fulcio 默认值与选项

原文件 `cmd/cosign/cli/options/fulcio.go` L22-30：

```go
const DefaultFulcioURL = "https://fulcio.sigstore.dev"

// FulcioOptions is the wrapper for Fulcio related options.
type FulcioOptions struct {
	URL                      string
	AuthFlow                 string
	IdentityToken            string
	InsecureSkipFulcioVerify bool // Deprecated: SCT verification is no longer performed during signing/attestation.
}
```

要点：

1. 默认 Fulcio URL 为 `https://fulcio.sigstore.dev`（L22）；`FulcioOptions` 包含 `FulcioURL`、`IdentityToken`、`AuthFlow`、`InsecureSkipFulcioVerify`（已弃用）等（L25-30）。
2. 该段之后的 flag 注册（L35-50）含 `--fulcio-url`、`--identity-token`、`--fulcio-auth-flow` 与弃用的 `--insecure-skip-verify`；L36 含遗留标记注释，未节选。
3. `--fulcio-url` 是覆盖签发服务的直接入口；若指向非预期/自建 Fulcio，签出的证书可能来自不同信任域，验证时需对应根；`--insecure-skip-verify` 已弃用但仍可能存在于旧脚本中。

### 7.4 `env.go` 环境变量常量

原文件 `pkg/cosign/env/env.go` L45-82：

```go
const (
	// Cosign environment variables
	VariableExperimental            Variable = "COSIGN_EXPERIMENTAL"
	VariableDockerMediaTypes        Variable = "COSIGN_DOCKER_MEDIA_TYPES"
	VariablePassword                Variable = "COSIGN_PASSWORD"
	VariablePKCS11Pin               Variable = "COSIGN_PKCS11_PIN"
	VariablePKCS11ModulePath        Variable = "COSIGN_PKCS11_MODULE_PATH"
	VariablePKCS11IgnoreCertificate Variable = "COSIGN_PKCS11_IGNORE_CERTIFICATE"
	VariableRepository              Variable = "COSIGN_REPOSITORY"
	VariableMaxAttachmentSize       Variable = "COSIGN_MAX_ATTACHMENT_SIZE"

	// Sigstore environment variables
	VariableSigstoreCTLogPublicKeyFile Variable = "SIGSTORE_CT_LOG_PUBLIC_KEY_FILE"
	VariableSigstoreRootFile           Variable = "SIGSTORE_ROOT_FILE"
	VariableSigstoreRekorPublicKey     Variable = "SIGSTORE_REKOR_PUBLIC_KEY"
	VariableSigstoreIDToken            Variable = "SIGSTORE_ID_TOKEN" //nolint:gosec
	VariableSigstoreTSACertificateFile Variable = "SIGSTORE_TSA_CERTIFICATE_FILE"

	// TUF environment variables
	VariableTUFRootDir  Variable = "TUF_ROOT"
	VariableTUFMirror   Variable = "TUF_MIRROR"
	VariableTUFRootJSON Variable = "TUF_ROOT_JSON"

	// Other external environment variables
	VariableGitHubHost                Variable = "GITHUB_HOST"
	VariableGitHubToken               Variable = "GITHUB_TOKEN" //nolint:gosec
	VariableGitHubRequestToken        Variable = "ACTIONS_ID_TOKEN_REQUEST_TOKEN"
	VariableGitHubRequestURL          Variable = "ACTIONS_ID_TOKEN_REQUEST_URL"
	VariableSPIFFEEndpointSocket      Variable = "SPIFFE_ENDPOINT_SOCKET"
	VariableGoogleServiceAccountName  Variable = "GOOGLE_SERVICE_ACCOUNT_NAME"
	VariableGitLabHost                Variable = "GITLAB_HOST"
	VariableGitLabToken               Variable = "GITLAB_TOKEN"
	VariableBuildkiteAgentAccessToken Variable = "BUILDKITE_AGENT_ACCESS_TOKEN"
	VariableBuildkiteAgentEndpoint    Variable = "BUILDKITE_AGENT_ENDPOINT"
	VariableBuildkiteJobID            Variable = "BUILDKITE_JOB_ID"
	VariableBuildkiteAgentLogLevel    Variable = "BUILDKITE_AGENT_LOG_LEVEL"
	VariableSourceDateEpoch           Variable = "SOURCE_DATE_EPOCH"
)
```

要点：

1. 该段集中定义环境变量常量：`COSIGN_EXPERIMENTAL`、`COSIGN_PASSWORD`、`COSIGN_PKCS11_PIN`/`MODULE_PATH`/`IGNORE_CERTIFICATE`、`COSIGN_REPOSITORY`、`COSIGN_MAX_ATTACHMENT_SIZE`，以及 `SIGSTORE_CT_LOG_PUBLIC_KEY_FILE`、`SIGSTORE_ROOT_FILE`、`SIGSTORE_REKOR_PUBLIC_KEY`、`SIGSTORE_ID_TOKEN`、`SIGSTORE_TSA_CERTIFICATE_FILE`、`TUF_ROOT`/`TUF_MIRROR`/`TUF_ROOT_JSON`、`ACTIONS_ID_TOKEN_REQUEST_TOKEN`（别名 `GITHUB_REQUEST_TOKEN`）等。
2. 描述表（L87-255）标注敏感变量（PKCS#11 PIN、GitHub request token、Sigstore ID token）与含义；`mustRegisterEnv`（L262-270）校验注册名前缀，`Getenv`/`LookupEnv`（L272-282）封装系统读取。
3. 这些变量覆盖信任根、透明日志/CT/TSA 公钥、签名目标仓库、token、密钥与 payload 上限，几乎覆盖整条签名/验证链，是检测的高价值别名空间。

### 7.5 `TrustedRootCreateOptions`

原文件 `cmd/cosign/cli/options/trustedroot.go` L22-48：

```go
type TrustedRootCreateOptions struct {
	Fulcio []string
	CTFE   []string
	TSA    []string
	Rekor  []string

	WithDefaultServices bool
	NoDefaultFulcio     bool
	NoDefaultCTFE       bool
	NoDefaultTSA        bool
	NoDefaultRekor      bool

	// Deprecated flags
	CertChain        []string
	FulcioURI        []string
	CtfeKeyPath      []string
	CtfeStartTime    []string
	CtfeEndTime      []string
	CtfeURL          []string
	Out              string
	RekorKeyPath     []string
	RekorStartTime   []string
	RekorEndTime     []string
	RekorURL         []string
	TSACertChainPath []string
	TSAURI           []string
}
```

要点：

1. 该结构定义创建/配置 trusted root 时的服务选项：Fulcio、CTFE、TSA、Rekor 等服务规格与 `WithDefaultServices`/`NoDefault*` 系列开关；用于 `trusted-root create`（相关命令/库实现未全部归档，本页只节选选项结构）。
2. 后续 flag 注册（L52-131）提供各服务的主机/URL/证书/超时等参数并标记旧参数弃用；生成的 trusted root 将决定验证时信任的根证书、CT/Rekor/TSA 公钥集合。
3. 检测上 `trusted-root` 创建/下载/替换与 `--trusted-root` 使用都应纳入信任根变更审计；它与 TUF/`SIGSTORE_*` 覆盖共同构成“信任锚”变化面。

## 8. 未覆盖范围与静态观察

- **未覆盖范围**：`pkg/cosign/keys.go` 的 `ImportKeyPair`（L137-197）、`GenerateKeyPair`（L242-250）仅概述；`pkg/signature/keys.go` 的 `loadKey`（L78-91）、`PublicKeyPem`（L235-241）未节选；`internal/auth/auth.go` 的 flow 常量（L31-36）、`IDTokenConfig`（L40-49）未节选；`pkg/cosign/bundle/sign.go` 的 `verifyTrustedMaterial`（L154-161）、`localCertProvider`（L163-173）、`isSelfSigned`（L204-209）、`cachingCertProvider`（L211-224）、`newFulcioProvider`（L226-240）、`NewCachingFulcioProvider`（L245-251）仅概述；`pkg/providers/{all,google,spiffe,buildkite,envvar,filesystem}` 未在本页节选，仅在正文按行号引用其行为（其中 `google.go` L42 含遗留标记注释未提及该行内容）；`pkg/cosign/kubernetes/secret.go` 的生成/创建函数（L35-97）与 `pkcs11key.go` 的 PIN 读取（L81-150）、`SlotID`（L152-158）、签名/验签函数（L199-302）未逐段节选；`cmd/cosign/cli/initialize/init.go` 的尾部打印（L117-127）与 `pkg/cosign/tsa.go` 的 `GetTSACerts` 细节仅正文引用；`cmd/cosign/cli/options/oidc.go` 的 flag 注册（L58-77）、`fulcio.go` flag（L35-50）、`trustedroot.go` flag（L52-131）仅概述；`cmd/cosign/cli/signingconfig/signingconfig.go` 的 `CreateCmd`/`Exec` 前半（L30-125）与 `parseService` 细节（L188-275 部分）未节选。
- **静态观察 1（Ed25519 支持不一致）**：`pkg/cosign/keys.go:55-64` 的 `SupportedKeyDetails` 不列 Ed25519ph，但 `GeneratePrivateKeyWithAlgorithm`（L95-129）支持 ED25519；`GetDefaultLoadOptions`（L302-312）默认 `WithED25519ph()`，而 `sign_blob` 在 `!tlog` 时清空默认选项以回到旧版纯 Ed25519。算法可用性依赖加载选项与签名路径。
- **静态观察 2（空密码仍加密）**：`marshalKeyPair`（L199-240）即使密码为空也调用 `encrypted.Encrypt`；`LoadPrivateKey`（L280-300）只接受加密 PEM 类型并解密。空密码并非明文私钥，但不构成安全保护；使用空 `COSIGN_PASSWORD` 的密钥仍可被任何读到文件的人解密。
- **静态观察 3（`SIGSTORE_ROOT_FILE` 与 TUF 覆盖）**：`fulcioroots.go:66-103` 直接以 `SIGSTORE_ROOT_FILE` 拆分 root/intermediate；`tuf.go:75-138` 中自定义 mirror 需要缓存 `root.json`，`TUF_ROOT_JSON` 可覆盖根；`initialize/init.go:88-96` 先 `RemoveAll` 缓存目录再写入。三者共同说明：本地环境变量/文件/目录的写权限可以改变整个信任锚，检测需覆盖这些路径的内容与权限。
- **静态观察 4（provider 顺序与探测差异）**：`providers/interface.go:45-106` 的 `Provide` 返回首个成功/最后一个错误；`providers/all.go:16-33` 顺序为 github、buildkite、envvar、filesystem、google、spiffe；`google.Enabled` 以 `Provide(ctx, "garbage")` 探测（L39-47，邻近 L42 含遗留标记注释未节选）；`spiffe`/`filesystem` 仅 `os.Stat`（`spiffe.go:54-58`、`filesystem.go:41-45`）。这会产生“文件存在但读取失败”“元数据可达但探测异常”等边界。
- **静态观察 5（`idToken` 启发式）**：`internal/auth/auth.go:147-155` 把非 RS256 的字符串当文件路径读取，可能导致 ES256 等 token 被错误按文件处理；`GetOAuthFlow`（L105-120）在非终端无 token 时提示 device flow；`AuthenticateCaller`（L123-143）最终经 `oauthflow.OIDConnect`，其刷新/校验细节在外部模块。
- **静态观察 6（硬件/Kubernetes 密钥副作用）**：PIV `GetKey`（L53-69）要求恰好一张卡、`Close`（L82-89）清除 PIN；PKCS#11 `GetKeyWithURIConfig`（L69-196）要求绝对普通文件路径、PIN 多来源、`COSIGN_PKCS11_IGNORE_CERTIFICATE` 可跳过证书；Kubernetes `KeyPairSecret`（L54-97）包含 immutable Secret 更新路径。这些路径的运行时行为未实测，检测上应将设备/API 访问与 `--sk`/PKCS#11/k8s 引用关联。
- **静态观察 7（签名配置构造限制）**：`NewSigningConfigFromKeyOpts`（`cmd/cosign/cli/signcommon/common.go:683-739`，阶段注释 02）只支持 Rekor v1、selector ANY/count 1；`signingconfig.go` 可构造 v2 默认服务与复杂选择策略；二者生成的配置语义不同，检测上需区分配置来源（CLI 即时生成 vs 文件/TUF）。
