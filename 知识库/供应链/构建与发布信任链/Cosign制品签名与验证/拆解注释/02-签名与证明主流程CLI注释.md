# 注释 02：签名与证明主流程 CLI

本注释静态阅读 Cosign v3.1.7 的签发主流程：`cosign sign` 的镜像直签/普通引用分支与 `signDigestBundle`/`signDigest` 两条路径，`cosign sign-blob` 的 tlog 绕过、旧 Ed25519 兼容与文件输出，隐私声明（`sign/privacy`），`signcommon` 的密钥/token/tlog/隐私/证书链/签名配置/组件转换公共函数，`cosign attest` 的 DSSE 生产与附着流程，以及 `options/sign.go` 的 v3 默认值与互斥约束。

固定上游：

- `sigstore/cosign`，标签 `v3.1.7`（附注标签对象 `f45ba0e796bc66c5674e7195a099ec9cde2dae3a`），提交 `b885999ed48e497e2d8992e9bb89a3b69eedf687`，许可 Apache License 2.0（根目录 `LICENSE`、`COPYRIGHT.txt`），取得日期 2026-12-21。

原文件（路径相对仓库根，原文在 [`../上游原文/Cosign-v3.1.7/`](../上游原文/Cosign-v3.1.7/LICENSE) 下同名位置）：

- `cmd/cosign/cli/sign/sign.go`（本页节选）
- `cmd/cosign/cli/sign/sign_blob.go`（本页节选）
- `cmd/cosign/cli/sign/privacy/privacy.go`（本页节选）
- `cmd/cosign/cli/signcommon/common.go`（本页节选）
- `cmd/cosign/cli/attest/attest.go`（本页节选）
- `cmd/cosign/cli/options/sign.go`（本页节选）

对应主文章节：第 4 章（普通签名与 blob 签名）、第 6 章（密钥管理）、第 7 章（Keyless 与 OIDC 身份、签名配置加载）、第 12 章（新 bundle 组装与 CLI 分发）。

说明：代码块为上游原文逐行节选（已去掉行尾回车符），未改动代码字符；中文说明写在代码块后的条目里。行号均指固定提交中 `Cosign-v3.1.7/` 下的原文件行号，不是本页行号。少量上游行含遗留标记注释（`sign.go` L391、`signcommon/common.go` L496、`options/sign.go` L28-29 等），本页节选避开这些行；正文如需提及只作文字说明，不复制该行。全部判断来自静态阅读，未安装、编译或运行 Cosign、任何子命令、密钥服务、Fulcio/Rekor/CT/TSA/OIDC/TUF 服务或检测步骤。

---

## 1. 镜像签名命令与 `signDigestBundle`

### 1.1 `SignCmd` 入口：参数、payload 文件与注解

原文件 `cmd/cosign/cli/sign/sign.go` L68-100：

```go
func SignCmd(ctx context.Context, ro *options.RootOptions, ko options.KeyOpts, signOpts options.SignOptions, imgs []string) error {
	if options.NOf(ko.KeyRef, ko.Sk) > 1 {
		return &options.KeyParseError{}
	}

	ctx, cancel := context.WithTimeout(ctx, ro.Timeout)
	defer cancel()

	var staticPayload []byte
	var err error
	if signOpts.PayloadPath != "" {
		ui.Infof(ctx, "Using payload from: %s", signOpts.PayloadPath)
		staticPayload, err = os.ReadFile(filepath.Clean(signOpts.PayloadPath))
		if err != nil {
			return fmt.Errorf("payload from file: %w", err)
		}
	}

	// Set up an ErrDone consideration to return along "success" paths
	var ErrDone error
	if !signOpts.Recursive {
		ErrDone = mutate.ErrSkipChildren
	}
	regOpts := signOpts.Registry
	opts, err := regOpts.ClientOpts(ctx)
	if err != nil {
		return fmt.Errorf("constructing client options: %w", err)
	}
	am, err := signOpts.AnnotationsMap()
	if err != nil {
		return fmt.Errorf("getting annotations: %w", err)
	}
	annotations := am.Annotations
```

要点：

1. 入口先校验 `--key` 与 `--sk` 互斥（L69-70）；两者代表普通签名密钥引用与安全密钥/PIV，不能同时给出。
2. 若提供 payload 文件路径则打开/读取（L78-84）；检测到 `ErrDone` 时返回（L88-90）；随后解析 CLI 注解（L96-100），用于后续 Simple Signing `optional` 或 in-toto subject annotations。
3. 该函数同时服务 `sign` 的镜像/blob/本地签名等分支，后续按是否指定 digest/本地文件等进入新格式或旧格式；阅读时需结合 `SignOptions` 的默认值（见本页 4.5）。

### 1.2 digest 直签分支

原文件 `cmd/cosign/cli/sign/sign.go` L111-127：

```go
		if digest, ok := ref.(name.Digest); ok && !signOpts.Recursive {
			se, err := ociremote.SignedEntity(ref, opts...)
			if _, isEntityNotFoundErr := err.(*ociremote.EntityNotFoundError); isEntityNotFoundErr {
				se = ociremote.SignedUnknown(digest)
			} else if err != nil {
				return fmt.Errorf("accessing image: %w", err)
			}
			if signOpts.NewBundleFormat {
				err = signDigestBundle(ctx, digest, ko, signOpts, annotations)
			} else {
				err = signDigest(ctx, digest, staticPayload, ko, signOpts, annotations, se)
			}
			if err != nil {
				return fmt.Errorf("signing digest: %w", err)
			}
			continue
		}
```

要点：

1. 当目标可以解析成 digest（或显式使用 digest 签名）时，代码按新/旧格式分流：`NewBundleFormat` 为真调用 `signDigestBundle`，否则调用 `signDigest`。
2. 这一分支是 v3 默认行为的核心：由于 `options/sign.go` 中 `--new-bundle-format` 默认为 true，未显式关闭时走的是 `signDigestBundle`（in-toto 形式的新 bundle），而不是旧版 Simple Signing 注记层。
3. 分支选择还受 signing config/兼容参数影响；`ValidateSigningOptions` 会对不兼容的旧输出 flag 与配置冲突报错（见 3.9）。

### 1.3 `signDigestBundle`：注解、in-toto 语句与序列化

原文件 `cmd/cosign/cli/sign/sign.go` L158-180：

```go
func signDigestBundle(ctx context.Context, digest name.Digest, ko options.KeyOpts, signOpts options.SignOptions, annotations map[string]any) error {
	digestParts := strings.Split(digest.DigestStr(), ":")
	if len(digestParts) != 2 {
		return fmt.Errorf("unable to parse digest %s", digest.DigestStr())
	}

	annoStruct, _ := structpb.NewStruct(annotations)
	subject := intotov1.ResourceDescriptor{
		Digest:      map[string]string{digestParts[0]: digestParts[1]},
		Annotations: annoStruct,
	}

	statement := &intotov1.Statement{
		Type:          intotov1.StatementTypeUri,
		Subject:       []*intotov1.ResourceDescriptor{&subject},
		PredicateType: types.CosignSignPredicateType,
		Predicate:     &structpb.Struct{},
	}

	payload, err := protojson.Marshal(statement)
	if err != nil {
		return err
	}
```

要点：

1. 该段把 CLI 注解转换为 `structpb.Struct` 并放入 subject（L164-168），subject 的 digest 绑定目标镜像摘要；注解随后还可被 `ClaimVerifier` 检查。
2. 构造 in-toto `Statement`，`PredicateType` 设为 `types.CosignSignPredicateType`（`https://sigstore.dev/cosign/sign/v1`），`Predicate` 为空对象（L170-175），因此“镜像签名”在新格式里是一个空谓词的 in-toto 证明；`protojson.Marshal` 序列化（L177）。
3. 该设计与 `verify` 新格式的 `transformOutput` 相对应：后者只把 predicateType 等于 `CosignSignPredicateType` 的 DSSE 证明转回 `SimpleContainerImage` 输出（阶段注释 05）。

### 1.4 签名配置、tlog 与 bundle 写回

原文件 `cmd/cosign/cli/sign/sign.go` L191-232：

```go
	bundleOpts := signcommon.CommonBundleOpts{
		Payload:       payload,
		Digest:        digest,
		PredicateType: types.CosignSignPredicateType,
		BundlePath:    signOpts.BundlePath,
		Upload:        signOpts.Upload,
		OCIRemoteOpts: ociremoteOpts,
	}

	if ko.SigningConfig == nil {
		ko.SigningConfig, err = signcommon.NewSigningConfigFromKeyOpts(ko)
		if err != nil {
			return fmt.Errorf("creating signing config: %w", err)
		}
	}
	if !signcommon.ShouldUploadToTlog(ctx, ko, digest, signOpts.TlogUpload) {
		ko.SigningConfig = ko.SigningConfig.WithRekorLogURLs()
	}
	if err := signcommon.ConfirmPrivacyStatement(ctx, ko); err != nil {
		return err
	}

	bundleBytes, _, _, err := signcommon.NewAttestationBundle(ctx, ko, signOpts.Cert, signOpts.CertChain, bundleOpts, ko.SigningConfig, ko.TrustedMaterial)
	if err != nil {
		return err
	}

	if signOpts.BundlePath != "" {
		if err := os.WriteFile(signOpts.BundlePath, bundleBytes, 0600); err != nil {
			return fmt.Errorf("create bundle file: %w", err)
		}
		ui.Infof(ctx, "Wrote bundle to file %s", signOpts.BundlePath)
	}

	if signOpts.Upload {
		ui.Infof(ctx, "Pushing signature to: %s", digest.Repository)
		if err := ociremote.WriteAttestationNewBundleFormat(digest, bundleBytes, bundleOpts.PredicateType, bundleOpts.OCIRemoteOpts...); err != nil {
			return err
		}
	}

	return nil
```

要点：

1. `CommonBundleOpts`（L191-198）汇总证书、链、TSA、签名配置等选项；随后加载默认签名配置（L200-205，v3 中 `--use-signing-config` 默认 true）。
2. 当关闭 tlog 时，代码把 Rekor URL 置空并调用隐私声明确认（L206-211）；`NewAttestationBundle`（L213）按 `SignData` 生成 protobuf bundle 并在需要时把结果写入文件，权限为 0600（L218-223）。
3. `WriteAttestationNewBundleFormat`（L225-230）把 bundle 作为 OCI referrer 写入 registry：内部调用 `WriteReferrer`，layer mediaType 为 sigstore bundle v0.3、manifest 带相应注释与 subject（阶段注释 05 的 5.3）。
4. 与 legacy 不同，这里没有 `AttachSignatureToEntity` 或 layer 注记构造步骤；整份 bundle 就是落盘的签名对象。

### 1.5 legacy `signDigest`：Simple Signing payload

原文件 `cmd/cosign/cli/sign/sign.go` L235-258：

```go
func signDigest(ctx context.Context, digest name.Digest, payload []byte, ko options.KeyOpts, signOpts options.SignOptions,
	annotations map[string]interface{}, se oci.SignedEntity) error {
	var err error
	var payloads [][]byte
	// The payload can be passed to skip generation.
	if len(payload) == 0 {
		identities := signOpts.SignContainerIdentities
		if len(identities) == 0 {
			identities = append(identities, "")
		}
		for _, identity := range identities {
			payload, err = (&sigPayload.Cosign{
				Image:           digest,
				ClaimedIdentity: identity,
				Annotations:     annotations,
			}).MarshalJSON()
			if err != nil {
				return fmt.Errorf("payload: %w", err)
			}
			payloads = append(payloads, payload)
		}
	} else {
		payloads = append(payloads, payload)
	}
```

要点：

1. `signDigest` 先构造 `sigPayload.Cosign{Image, ClaimedIdentity, Annotations}` 并调用 `MarshalJSON()`（L240-258），产出符合 `SIGNATURE_SPEC.md:18-32` 的 Simple Signing payload。
2. `Image` 中携带目标镜像摘要（`DockerManifestDigest`），`ClaimedIdentity` 仅在指定时包含，`Annotations` 来自 CLI；这些字段最终被 `SimpleClaimVerifier` 校验（`pkg/cosign/verifiers.go:33-56`）。
3. 该分支仅在显式关闭新 bundle 格式或走旧兼容路径时触发；其输出是 legacy OCI 注记层，而非 bundle referrer。

### 1.6 密钥/token、TSA 与 Fulcio 缓存 provider

原文件 `cmd/cosign/cli/sign/sign.go` L260-311：

```go
	if ko.SigningConfig == nil {
		ko.SigningConfig, err = signcommon.NewSigningConfigFromKeyOpts(ko)
		if err != nil {
			return fmt.Errorf("creating signing config: %w", err)
		}
	}
	if !signcommon.ShouldUploadToTlog(ctx, ko, digest, signOpts.TlogUpload) {
		ko.SigningConfig = ko.SigningConfig.WithRekorLogURLs()
	}
	if err := signcommon.ConfirmPrivacyStatement(ctx, ko); err != nil {
		return err
	}

	keypair, certBytes, chainBytes, idToken, err := signcommon.GetKeypairAndToken(ctx, ko, signOpts.Cert, signOpts.CertChain)
	if err != nil {
		return fmt.Errorf("getting keypair and token: %w", err)
	}
	if closer, ok := keypair.(interface{ Close() }); ok {
		defer closer.Close()
	}

	var tsaClientTransport http.RoundTripper
	if ko.TSAClientCACert != "" || (ko.TSAClientCert != "" && ko.TSAClientKey != "") {
		tsaClientTransport, err = client.GetHTTPTransport(ko.TSAClientCACert, ko.TSAClientCert, ko.TSAClientKey, ko.TSAServerName, 30*time.Second)
		if err != nil {
			return fmt.Errorf("getting TSA client transport: %w", err)
		}
	}
	var certProvider sign.CertificateProvider
	if idToken != "" {
		certProvider, err = cbundle.NewCachingFulcioProvider(ko.SigningConfig)
		if err != nil {
			return fmt.Errorf("creating caching Fulcio provider: %w", err)
		}
	}

	cbundleOpts := cbundle.SignOptions{
		TSAClientTransport:  tsaClientTransport,
		CertificateProvider: certProvider,
	}

	ociSigs := make([]oci.Signature, len(payloads))
	b64sigs := make([]string, len(payloads))

	var leafCertPem []byte

	for i, payload := range payloads {
		content := &sign.PlainData{
			DataReader: bytes.NewReader(payload),
		}

		bundleBytes, err := cbundle.SignData(ctx, content, keypair, idToken, certBytes, chainBytes, ko.SigningConfig, ko.TrustedMaterial, cbundleOpts)
```

要点：

1. 代码读取签名配置、判断 tlog 并在需要时确认隐私声明（L260-271），`GetKeypairAndToken` 按密钥选项得到签名者并可能向 Fulcio 申请证书/获取 token（L273-299）。
2. 若配置了 TSA，则准备 TSA HTTP transport；若获取到 idToken，则构造 `NewCachingFulcioProvider` 以缓存 Fulcio 证书（L273-299），避免同一命令内重复申请；后续（L300-311）继续准备 `SignData` 所需选项/摘要。
3. `SignData` 的输入包括 payload、签名者/证书提供者、idToken、TSA 与 Rekor 选择；它在 `pkg/cosign/bundle/sign.go:41-152` 完成证书/公钥、RFC3161 与 Rekor 证据的组装（阶段注释 03）。

### 1.7 `SignData` 结果拆解与 `static.NewSignature`

原文件 `cmd/cosign/cli/sign/sign.go` L316-352：

```go
		var pb protobundle.Bundle
		if err := protojson.Unmarshal(bundleBytes, &pb); err != nil {
			return fmt.Errorf("unmarshalling bundle: %w", err)
		}

		bundleComponents, err := signcommon.ExtractComponentsFromProtoBundle(&pb)
		if err != nil {
			return fmt.Errorf("extracting components from bundle: %w", err)
		}

		certPem, chainPem := signcommon.EncodeCertificatesToPEM(bundleComponents.Certificates)
		if i == 0 {
			leafCertPem = certPem
		}

		b64sig := base64.StdEncoding.EncodeToString(bundleComponents.Signature)
		b64sigs[i] = b64sig

		var opts []static.Option
		if certPem != nil {
			opts = append(opts, static.WithCertChain(certPem, chainPem))
		}

		if len(bundleComponents.RFC3161Timestamps) > 0 {
			opts = append(opts, static.WithRFC3161Timestamp(cbundle.TimestampToRFC3161Timestamp(bundleComponents.RFC3161Timestamps[0].GetSignedTimestamp())))
		}

		if len(bundleComponents.RekorEntries) > 0 {
			opts = append(opts, static.WithBundle(signcommon.RekorBundleFromProtoTlogEntry(bundleComponents.RekorEntries[0])))
		}

		ociSig, err := static.NewSignature(payload, b64sig, opts...)
		if err != nil {
			return fmt.Errorf("creating signature: %w", err)
		}

		ociSigs[i] = ociSig
```

要点：

1. 调用 `SignData` 得到 protobuf bundle（JSON），`protojson.Unmarshal` 后用 `ExtractComponentsFromProtoBundle` 拆出签名、证书/链、Rekor 条目与 RFC3161 时间戳（L316-333 附近）。
2. 证书经 `EncodeCertificatesToPEM` 转 PEM，再通过 `static.WithCertChain`、`static.WithRFC3161Timestamp`、`static.WithBundle` 设置注记，最后 `static.NewSignature` 构造 legacy 签名 layer（L336-352）。
3. 从新 bundle 拆回 legacy 注记的关键点在于：`ExtractComponentsFromProtoBundle` 需同时兼容 DSSE 与 `MessageSignature`（见 3.10），证书链与时间戳的表示要与 `pkg/oci/static/options.go` 的注记格式一致。

### 1.8 非上传、公钥/证书验签、去重、附加与写入

原文件 `cmd/cosign/cli/sign/sign.go` L415-456：

```go
	if !signOpts.Upload {
		return nil
	}

	hashAlgo := signcommon.ProtoHashAlgoToHash(keypair.GetHashAlgorithm())
	ddVerifier, err := signature.LoadVerifier(keypair.GetPublicKey(), hashAlgo)
	if err != nil {
		return fmt.Errorf("loading verifier: %w", err)
	}
	dd := cremote.NewDupeDetector(ddVerifier)

	// Attach the signature to the entity.
	var newSE oci.SignedEntity
	for _, ociSig := range ociSigs {
		newSE, err = mutate.AttachSignatureToEntity(se, ociSig, mutate.WithDupeDetector(dd), mutate.WithRecordCreationTimestamp(signOpts.RecordCreationTimestamp))
		if err != nil {
			return err
		}
		se = newSE
	}

	// Publish the signatures associated with this entity
	walkOpts, err := signOpts.Registry.ClientOpts(ctx)
	if err != nil {
		return fmt.Errorf("constructing client options: %w", err)
	}

	// Check if we are overriding the signatures repository location
	repo, _ := ociremote.GetEnvTargetRepository()
	if repo.RepositoryStr() == "" {
		ui.Infof(ctx, "Pushing signature to: %s", digest.Repository)
	} else {
		ui.Infof(ctx, "Pushing signature to: %s", repo.RepositoryStr())
	}

	// Publish the signatures associated with this entity (using OCI 1.1+ behavior)
	if signOpts.RegistryExperimental.RegistryReferrersMode == options.RegistryReferrersModeOCI11 {
		return ociremote.WriteSignaturesExperimentalOCI(digest, newSE, walkOpts...)
	}

	// Publish the signatures associated with this entity
	return ociremote.WriteSignatures(digest.Repository, newSE, walkOpts...)
```

要点：

1. 若 `!Upload`（仅本地输出），在此返回，不写 registry（L415-417）；否则根据密钥/证书构造 verifier，并创建去重器 `NewDupeDetector`（L419-434）。
2. `AttachSignatureToEntity` 把签名附加到目标 `SignedEntity`，`mutate.Signature` 可替换/保留注记（阶段注释 05）；若检测到 `COSIGN_REPOSITORY` 提示或 `RegistryReferrersModeOCI11` 启用，则调用 `WriteSignaturesExperimentalOCI`，否则调用传统 tag 的 `WriteSignatures`（L442-456）。
3. 这里的写入选择同时受环境变量与 flag 影响；`COSIGN_REPOSITORY` 可把签名写到另一完整 repository（`pkg/oci/remote/options.go:142-164`），是检测重定向行为的重点。

## 2. `sign_blob` 与隐私声明

### 2.1 `SignBlobCmd`：tlog 开关与旧 Ed25519 兼容

原文件 `cmd/cosign/cli/sign/sign_blob.go` L65-108：

```go
	if ko.SigningConfig == nil {
		ko.SigningConfig, err = signcommon.NewSigningConfigFromKeyOpts(ko)
		if err != nil {
			return nil, fmt.Errorf("creating signing config: %w", err)
		}
	}
	uploadToTlog = signcommon.ShouldUploadToTlog(ctx, ko, nil, tlogUpload)

	if !uploadToTlog {
		ko.SigningConfig = ko.SigningConfig.WithRekorLogURLs()
		// To maintain backwards compatibility with older cosign versions,
		// we do not use ed25519ph for ed25519 keys when the signatures are not
		// uploaded to the Tlog.
		ko.DefaultLoadOptions = &[]signature.LoadOption{}
	}

	if err := signcommon.ConfirmPrivacyStatement(ctx, ko); err != nil {
		return nil, err
	}

	keypair, certBytes, chainBytes, idToken, err := signcommon.GetKeypairAndToken(ctx, ko, certPath, certChainPath)
	if err != nil {
		return nil, fmt.Errorf("getting keypair and token: %w", err)
	}
	if closer, ok := keypair.(interface{ Close() }); ok {
		defer closer.Close()
	}

	hashFunction := signcommon.ProtoHashAlgoToHash(keypair.GetHashAlgorithm())
	payload, closePayload, err := getPayload(ctx, payloadPath, hashFunction)
	if err != nil {
		return nil, fmt.Errorf("getting payload: %w", err)
	}
	defer closePayload()

	if hashFunction != crypto.SHA256 && !ko.NewBundleFormat && (uploadToTlog || (!ko.Sk && ko.KeyRef == "")) {
		ui.Infof(ctx, "Non SHA256 hash function is not supported for old bundle format. Use --new-bundle-format to use the new bundle format or use different signing key/algorithm.")
		if !ko.SkipConfirmation {
			if err := ui.ConfirmContinue(ctx); err != nil {
				return nil, err
			}
		}
		ui.Infof(ctx, "Continuing with non SHA256 hash function and old bundle format")
	}
```

要点：

1. 默认加载签名配置并调用 `ShouldUploadToTlog`（L65-71）；当 `!tlog` 时追加 `WithRekorLogURLs` 并**清空 `DefaultLoadOptions`**（L72-79），从而回到旧版纯 Ed25519 加载行为；这是与默认验签加载启用 Ed25519ph（`pkg/cosign/keys.go:302-312`）的刻意兼容差异。
2. 必要时确认隐私声明（L81-83）；`GetKeypairAndToken` 准备签名者与 token（L85-91）；对 payload 计算哈希（L93-98）。
3. 若使用非 SHA-256 哈希且准备输出旧版 bundle，会发出警告并交互确认（L100-108）；这一分支避免新哈希算法在旧 bundle 中不可验证。

### 2.2 TSA transport、`SignData` 与 bundle 格式分支

原文件 `cmd/cosign/cli/sign/sign_blob.go` L118-159：

```go
	var tsaClientTransport http.RoundTripper
	if ko.TSAClientCACert != "" || (ko.TSAClientCert != "" && ko.TSAClientKey != "") {
		tsaClientTransport, err = client.GetHTTPTransport(ko.TSAClientCACert, ko.TSAClientCert, ko.TSAClientKey, ko.TSAServerName, 30*time.Second)
		if err != nil {
			return nil, fmt.Errorf("getting TSA client transport: %w", err)
		}
	}
	signOpts := cbundle.SignOptions{TSAClientTransport: tsaClientTransport}
	bundleBytes, err := cbundle.SignData(ctx, content, keypair, idToken, certBytes, chainBytes, ko.SigningConfig, ko.TrustedMaterial, signOpts)
	if err != nil {
		return nil, fmt.Errorf("signing bundle: %w", err)
	}

	if ko.NewBundleFormat {
		if err := os.WriteFile(ko.BundlePath, bundleBytes, 0600); err != nil {
			return nil, fmt.Errorf("create bundle file: %w", err)
		}
		ui.Infof(ctx, "Wrote bundle to file %s", ko.BundlePath)
		return nil, nil
	}

	var pb protobundle.Bundle
	if err := protojson.Unmarshal(bundleBytes, &pb); err != nil {
		return nil, fmt.Errorf("unmarshalling bundle: %w", err)
	}

	bundleComponents, err := signcommon.ExtractComponentsFromProtoBundle(&pb)
	if err != nil {
		return nil, fmt.Errorf("extracting components from bundle: %w", err)
	}

	if ko.BundlePath != "" {
		contents, err := signcommon.NewLegacyBundleFromProtoBundleComponents(bundleComponents)
		if err != nil {
			return nil, fmt.Errorf("creating legacy bundle: %w", err)
		}

		if err := os.WriteFile(ko.BundlePath, contents, 0600); err != nil {
			return nil, fmt.Errorf("create bundle file: %w", err)
		}
		ui.Infof(ctx, "Wrote bundle to file %s", ko.BundlePath)
	}
```

要点：

1. 若配置了 TSA，则准备 HTTP transport 并调用 `SignData` 生成 bundle（L118-126）；新格式把 bundle JSON 以 0600 写出（L131-137）。
2. legacy 分支用 `ExtractComponentsFromProtoBundle` 拆分证书/链/时间戳/Rekor 组件，再调用 `NewLegacyBundle` 生成兼容旧格式的 bundle 文件（L139-159）。
3. 与镜像签名不同，blob 签名的“签名对象”是本地文件，不经过 OCI 写入；输出文件权限同样为 0600。

### 2.3 输出文件与返回

原文件 `cmd/cosign/cli/sign/sign_blob.go` L161-206：

```go
	if outputSignature != "" {
		bts := bundleComponents.Signature
		if b64 {
			bts = []byte(base64.StdEncoding.EncodeToString(bundleComponents.Signature))
		}
		if err := os.WriteFile(outputSignature, bts, 0600); err != nil {
			return nil, fmt.Errorf("create signature file: %w", err)
		}
		ui.Infof(ctx, "Wrote signature to file %s", outputSignature)
	} else {
		bts := bundleComponents.Signature
		if b64 {
			bts = []byte(base64.StdEncoding.EncodeToString(bundleComponents.Signature))
			fmt.Println(string(bts))
		} else {
			if _, err := os.Stdout.Write(bts); err != nil {
				return nil, err
			}
		}
	}

	if outputCertificate != "" && len(bundleComponents.Certificates) > 0 {
		certPem, _ := signcommon.EncodeCertificatesToPEM(bundleComponents.Certificates)
		var bts []byte
		if b64 {
			bts = []byte(base64.StdEncoding.EncodeToString(certPem))
		} else {
			bts = certPem
		}
		if err := os.WriteFile(outputCertificate, bts, 0600); err != nil {
			return nil, fmt.Errorf("create certificate file: %w", err)
		}
		ui.Infof(ctx, "Wrote certificate to file %s", outputCertificate)
	}

	if len(bundleComponents.RFC3161Timestamps) > 0 && ko.RFC3161TimestampPath != "" {
		legacyTimestamp := cbundle.TimestampToRFC3161Timestamp(bundleComponents.RFC3161Timestamps[0].GetSignedTimestamp())
		ts, err := json.Marshal(legacyTimestamp)
		if err != nil {
			return nil, fmt.Errorf("marshalling timestamp: %w", err)
		}
		if err := os.WriteFile(ko.RFC3161TimestampPath, ts, 0600); err != nil {
			return nil, fmt.Errorf("create timestamp file: %w", err)
		}
		ui.Infof(ctx, "Wrote timestamp to file %s", ko.RFC3161TimestampPath)
	}
```

要点：

1. 按需写出 signature、certificate、RFC3161 timestamp 文件，均以 0600 权限创建（L161-206）；未指定的输出则跳过。
2. 最后返回签名字节（L208-211 起），供调用方（上层命令或库）使用；`sign` 命令的退出码/错误由此路径传播。
3. 输出文件不加密、不自动清理；检测上应关注这些文件是否被写到共享目录或临时目录，以及后续是否被上传/复制。

### 2.4 隐私声明的文案与一次性提示

原文件 `cmd/cosign/cli/sign/privacy/privacy.go` L19-33：

```go
const (
	// spacing is intentional to have this indented
	Statement = `
	The sigstore service, hosted by sigstore a Series of LF Projects, LLC, is provided pursuant to the Hosted Project Tools Terms of Use, available at https://lfprojects.org/policies/hosted-project-tools-terms-of-use/.
	Note that if your submission includes personal data associated with this signed artifact, it will be part of an immutable record.
	This may include the email address associated with the account with which you authenticate your contractual Agreement.
	This information will be used for signing this artifact and will be stored in public transparency logs and cannot be removed later, and is subject to the Immutable Record notice at https://lfprojects.org/policies/hosted-project-tools-immutable-records/.
`

	StatementConfirmation = "By typing 'y', you attest that (1) you are not submitting the personal data of any other person; and (2) you understand and agree to the statement and the Agreement terms at the URLs listed above."
)

var (
	StatementOnce sync.Once
)
```

要点：

1. `Statement` 是隐私声明文本，说明签名/透明日志会公开记录签名与相关元数据（个人数据/不可变日志提示）；`StatementConfirmation` 是确认提示文案。
2. `StatementOnce` 是包级 `sync.Once`，同一进程内只提示一次；结合 `signcommon.ConfirmPrivacyStatement`（见 3.3），批量签名/多次调用不会重复输出。
3. 该包只输出文本，不进行网络或文件操作；但其文案在检测上可作为 CLI stderr/stdout 的特征线索（注意本地化/换行可能不同，且仅在特定 public-good 条件下出现）。

## 3. `signcommon`：密钥、隐私、验证与转换

### 3.1 `GetKeypairAndToken`

原文件 `cmd/cosign/cli/signcommon/common.go` L80-117：

```go
func GetKeypairAndToken(ctx context.Context, ko options.KeyOpts, cert, certChain string) (sign.Keypair, []byte, []byte, string, error) {
	var keypair sign.Keypair
	var ephemeralKeypair bool
	var idToken string
	var sv *SignerVerifier
	var err error

	sv, ephemeralKeypair, err = signerFromKeyOpts(ctx, cert, certChain, ko)
	if err != nil {
		return nil, nil, nil, "", fmt.Errorf("getting signer: %w", err)
	}
	keypair, err = key.NewSignerVerifierKeypair(sv, ko.DefaultLoadOptions)
	if err != nil {
		sv.Close()
		return nil, nil, nil, "", fmt.Errorf("creating signerverifier keypair: %w", err)
	}
	certBytes := sv.Cert
	chainBytes := sv.Chain

	if ephemeralKeypair || ko.IssueCertificateForExistingKey {
		idToken, err = auth.RetrieveIDToken(ctx, auth.IDTokenConfig{
			TokenOrPath:      ko.IDToken,
			DisableProviders: ko.OIDCDisableProviders,
			Provider:         ko.OIDCProvider,
			AuthFlow:         ko.FulcioAuthFlow,
			OIDCServices:     ko.SigningConfig.OIDCProviderURLs(),
			ClientID:         ko.OIDCClientID,
			ClientSecret:     ko.OIDCClientSecret,
			RedirectURL:      ko.OIDCRedirectURL,
		})
		if err != nil {
			sv.Close()
			return nil, nil, nil, "", fmt.Errorf("retrieving ID token: %w", err)
		}
	}

	return keypair, certBytes, chainBytes, idToken, nil
}
```

要点：

1. 若 `Sk` 或 `KeyRef` 已给出，调用 `signerFromKeyOpts` 得到签名者/验签者；否则走 ephemeral 密钥或对已有密钥调用 Fulcio 证书申请逻辑。
2. 在 keyless/证书路径中调用 `auth.RetrieveIDToken` 获取 OIDC token，并把证书、链、token、签名配置等字段写入调用方的公共状态结构。
3. 该函数是 `sign`/`sign-blob`/`attest` 共用的签名者准备入口；其错误会导致整个命令中止，检测上对应“签名命令触发 OIDC/Fulcio 流程后失败”。

### 3.2 `ShouldUploadToTlog`

原文件 `cmd/cosign/cli/signcommon/common.go` L120-148：

```go
func ShouldUploadToTlog(ctx context.Context, ko options.KeyOpts, ref name.Reference, tlogUpload bool) bool {
	// return false if not uploading to the tlog has been requested
	if !tlogUpload {
		return false
	}

	if ko.SigningConfig != nil && len(ko.SigningConfig.RekorLogURLs()) == 0 {
		return false
	}

	if ko.SkipConfirmation {
		return true
	}

	// We don't need to validate the ref, just return true
	if ref == nil {
		return true
	}

	// Check if the image is public (no auth in Get)
	if _, err := remote.Get(ref, remote.WithContext(ctx)); err != nil {
		ui.Warnf(ctx, "%q appears to be a private repository, please confirm uploading to the transparency log at %q", ref.Context().String(), ko.RekorURL)
		if ui.ConfirmContinue(ctx) != nil {
			ui.Infof(ctx, "not uploading to transparency log")
			return false
		}
	}
	return true
}
```

要点：

1. 显式 `--tlog-upload=false` 直接返回 false（L122-124）；签名配置未定义 Rekor 服务返回 false（L126-128）；配置标记 skip 返回 false（L130-132）；否则默认返回 true。
2. 当目标为私有仓库时，尝试 `remote.Get` 探测可达性；失败时交互确认是否继续上传透明日志（L139-146），用户可拒绝从而返回 false。
3. 该函数与 `ValidateSigningOptions` 的冲突检查配合：使用签名配置时不允许 `--tlog-upload=false`（L524-526），避免配置/用户意图冲突。

### 3.3 隐私确认与 public-good 判定

原文件 `cmd/cosign/cli/signcommon/common.go` L152-178：

```go
func ConfirmPrivacyStatement(ctx context.Context, ko options.KeyOpts) error {
	isKeyless := (ko.KeyRef == "" && !ko.Sk) || ko.IssueCertificateForExistingKey
	// The privacy statement applies when publishing to the public Rekor
	// transparency log or the public Fulcio Certificate Transparency (CT) log.
	if hasPublicGoodRekorURL(ko.SigningConfig) ||
		(isKeyless && hasPublicGoodFulcioURL(ko.SigningConfig)) {
		var statementErr error
		privacy.StatementOnce.Do(func() {
			ui.Infof(ctx, privacy.Statement)
			ui.Infof(ctx, privacy.StatementConfirmation)
			if !ko.SkipConfirmation {
				if err := ui.ConfirmContinue(ctx); err != nil {
					statementErr = err
				}
			}
		})
		return statementErr
	}
	return nil
}

// publicGoodHostSuffixes are the hostname suffixes of services operated as part
// of the sigstore public good instance (production and staging). A literal
// comparison against options.DefaultRekorURL or options.DefaultFulcioURL is not
// sufficient because the public good instance is served from multiple region-
// and year-specific hostnames.
var publicGoodHostSuffixes = []string{".sigstore.dev", ".sigstage.dev"}
```

要点：

1. `ConfirmPrivacyStatement` 只在 `isKeyless` 为真时继续判断；若使用 public-good Rekor（`hasPublicGoodRekorURL`）或 keyless + public-good Fulcio（`hasPublicGoodFulcioURL`），调用 `privacy.StatementOnce.Do(...)` 打印一次声明（L152-171）。
2. `publicGoodHostSuffixes` 为 `.sigstore.dev` 与 `.sigstage.dev`（L178）；`isPublicGoodURL`（L208-225）对 host 做精确/后缀匹配，避免把 `evil-sigstore.dev` 之类的域名误判为 public-good。
3. 该策略意味着私有 Fulcio/Rekor 部署不会触发相同提示，检测上不能把“没有隐私声明输出”当作没有 keyless 流程。

### 3.4 `signerFromKeyOpts`

原文件 `cmd/cosign/cli/signcommon/common.go` L227-245：

```go
func signerFromKeyOpts(ctx context.Context, certPath string, certChainPath string, ko options.KeyOpts) (*SignerVerifier, bool, error) {
	var sv *SignerVerifier
	var err error
	genKey := false
	switch {
	case ko.Sk:
		sv, err = signerFromSecurityKey(ctx, ko.Slot)
	case ko.KeyRef != "":
		sv, err = signerFromKeyRef(ctx, certPath, certChainPath, ko.KeyRef, ko.PassFunc, ko.DefaultLoadOptions)
	default:
		genKey = true
		ui.Infof(ctx, "Generating ephemeral keys...")
		sv, err = signerFromNewKey(ko.SigningAlgorithm, ko.DefaultLoadOptions)
	}
	if err != nil {
		return nil, false, err
	}
	return sv, genKey, nil
}
```

要点：

1. 参数优先级：`Sk` 走 `signerFromSecurityKey`（PIV）；`KeyRef` 走 `signerFromKeyRef`；两者都为空时调用 `signerFromNewKey` 生成 ephemeral 密钥。
2. 该函数不直接读取文件或网络，具体加载/生成在各自实现中；错误会向上传播并终止签名。
3. 因为 ephemeral 密钥最终会通过 Fulcio（若配置）或直接用于本地签名，检测上 `--key`/`--sk` 缺失并不代表“没有密钥操作”，可能对应 Fulcio 签发与内存临时密钥。

### 3.5 `signerFromKeyRef`：PKCS#11 证书与公钥匹配

原文件 `cmd/cosign/cli/signcommon/common.go` L281-321：

```go
func signerFromKeyRef(ctx context.Context, certPath, certChainPath, keyRef string, passFunc cosign.PassFunc, defaultLoadOptions *[]signature.LoadOption) (*SignerVerifier, error) {
	k, err := sigs.SignerVerifierFromKeyRef(ctx, keyRef, passFunc, defaultLoadOptions)
	if err != nil {
		return nil, fmt.Errorf("reading key: %w", err)
	}
	certSigner := &SignerVerifier{
		SignerVerifier: k,
	}

	var leafCert *x509.Certificate

	// Attempt to extract certificate from PKCS11 token
	// With PKCS11, we assume the certificate is in the same slot on the PKCS11
	// token as the private key. If it's not there, show a warning to the
	// user.
	if pkcs11Key, ok := k.(*pkcs11key.Key); ok {
		certFromPKCS11, _ := pkcs11Key.Certificate()
		certSigner.close = pkcs11Key.Close

		if certFromPKCS11 == nil {
			ui.Warnf(ctx, "no x509 certificate retrieved from the PKCS11 token")
		} else {
			pemBytes, err := cryptoutils.MarshalCertificateToPEM(certFromPKCS11)
			if err != nil {
				pkcs11Key.Close()
				return nil, err
			}
			// Check that the provided public key and certificate key match
			pubKey, err := k.PublicKey()
			if err != nil {
				pkcs11Key.Close()
				return nil, err
			}
			if cryptoutils.EqualKeys(pubKey, certFromPKCS11.PublicKey) != nil {
				pkcs11Key.Close()
				return nil, errors.New("pkcs11 key and certificate do not match")
			}
			leafCert = certFromPKCS11
			certSigner.Cert = pemBytes
		}
	}
```

要点：

1. `KeyRef` 含 `pkcs11://` 时走 PKCS#11 加载；当同时提供证书/公钥时，代码用 `cryptoutils.EqualKeys` 校验硬件密钥公钥与证书公钥是否一致（L292-321）。
2. 若不匹配则报错，防止“证书与私钥不配对”导致签名与证书分离；若未提供证书，则由硬件密钥自身提供证书/公钥。
3. 该段还包含 KMS/其他 scheme 的通用分派准备；具体 scheme 解析在 `pkg/signature/keys.go:109-175`（阶段注释 03）。

### 3.6 `--certificate` 读取与公钥匹配

原文件 `cmd/cosign/cli/signcommon/common.go` L323-358：

```go
	// Handle --cert flag
	if certPath != "" {
		// Allow both DER and PEM encoding
		certBytes, err := os.ReadFile(certPath)
		if err != nil {
			return nil, fmt.Errorf("read certificate: %w", err)
		}
		// Handle PEM
		if bytes.HasPrefix(certBytes, []byte("-----")) {
			decoded, _ := pem.Decode(certBytes)
			if decoded.Type != "CERTIFICATE" {
				return nil, fmt.Errorf("supplied PEM file is not a certificate: %s", certPath)
			}
			certBytes = decoded.Bytes
		}
		parsedCert, err := x509.ParseCertificate(certBytes)
		if err != nil {
			return nil, fmt.Errorf("parse x509 certificate: %w", err)
		}
		pk, err := k.PublicKey()
		if err != nil {
			return nil, fmt.Errorf("get public key: %w", err)
		}
		if cryptoutils.EqualKeys(pk, parsedCert.PublicKey) != nil {
			return nil, errors.New("public key in certificate does not match the provided public key")
		}
		pemBytes, err := cryptoutils.MarshalCertificateToPEM(parsedCert)
		if err != nil {
			return nil, fmt.Errorf("marshaling certificate to PEM: %w", err)
		}
		if certSigner.Cert != nil {
			ui.Warnf(ctx, "overriding x509 certificate retrieved from the PKCS11 token")
		}
		leafCert = parsedCert
		certSigner.Cert = pemBytes
	}
```

要点：

1. 当提供 `--certificate` 时，代码读取文件内容，按 PEM/DER 解析证书；若证书与已有签名者的公钥不匹配则报错（L323-358）。
2. 对于文件/参考密钥，这提供了“用指定证书约束签名者身份”的能力；对于 ephemeral/keyless，证书通常由 Fulcio 返回，不走此分支。
3. 解析错误/不匹配错误都会终止签名；检测上表现为读取证书文件后失败退出，可能对应错误配置或证书轮换未同步。

### 3.7 `--certificate-chain`：root/intermediate 拆分与 `TrustedCert`

原文件 `cmd/cosign/cli/signcommon/common.go` L360-391：

```go
	if certChainPath == "" {
		return certSigner, nil
	} else if certSigner.Cert == nil {
		return nil, errors.New("no leaf certificate found or provided while specifying chain")
	}

	// Handle --cert-chain flag
	// Accept only PEM encoded certificate chain
	certChainBytes, err := os.ReadFile(certChainPath)
	if err != nil {
		return nil, fmt.Errorf("reading certificate chain from path: %w", err)
	}
	certChain, err := cryptoutils.LoadCertificatesFromPEM(bytes.NewReader(certChainBytes))
	if err != nil {
		return nil, fmt.Errorf("loading certificate chain: %w", err)
	}
	if len(certChain) == 0 {
		return nil, errors.New("no certificates in certificate chain")
	}
	// Verify certificate chain is valid
	rootPool := x509.NewCertPool()
	rootPool.AddCert(certChain[len(certChain)-1])
	subPool := x509.NewCertPool()
	for _, c := range certChain[:len(certChain)-1] {
		subPool.AddCert(c)
	}
	if _, err := cosign.TrustedCert(leafCert, rootPool, subPool); err != nil {
		return nil, fmt.Errorf("unable to validate certificate chain: %w", err)
	}
	certSigner.Chain = certChainBytes

	return certSigner, nil
```

要点：

1. `--certificate-chain` 读取 PEM 证书链，最后一张作为 root、其余作为 intermediate（L360-391）；随后用 `cosign.TrustedCert` 校验签名者证书。
2. `TrustedCert`（`pkg/cosign/verify.go:1726-1742`）以证书 `NotBefore` 作为 `CurrentTime`，因此在这里的用途是检查证书链/密钥用途等属性而非当前有效期；这一点需要在审计/验证语义上特别注意。
3. 拆分逻辑要求链文件以“叶证书到根证书”的常见顺序排列；顺序错误会导致 root/intermediate 角色颠倒并校验失败。

### 3.8 `NewAttestationBundle`

原文件 `cmd/cosign/cli/signcommon/common.go` L430-459：

```go
func NewAttestationBundle(ctx context.Context, ko options.KeyOpts, cert, certChain string, bundleOpts CommonBundleOpts, signingConfig *root.SigningConfig, trustedMaterial root.TrustedMaterial) ([]byte, crypto.PublicKey, pb_go_v1.HashAlgorithm, error) {
	keypair, certBytes, chainBytes, idToken, err := GetKeypairAndToken(ctx, ko, cert, certChain)
	if err != nil {
		return nil, nil, pb_go_v1.HashAlgorithm_HASH_ALGORITHM_UNSPECIFIED, fmt.Errorf("getting keypair and token: %w", err)
	}
	if closer, ok := keypair.(interface{ Close() }); ok {
		defer closer.Close()
	}

	content := &sign.DSSEData{
		Data:        bundleOpts.Payload,
		PayloadType: "application/vnd.in-toto+json",
	}

	var tsaClientTransport http.RoundTripper
	if ko.TSAClientCACert != "" || (ko.TSAClientCert != "" && ko.TSAClientKey != "") {
		tsaClientTransport, err = client.GetHTTPTransport(ko.TSAClientCACert, ko.TSAClientCert, ko.TSAClientKey, ko.TSAServerName, 30*time.Second)
		if err != nil {
			return nil, nil, pb_go_v1.HashAlgorithm_HASH_ALGORITHM_UNSPECIFIED, fmt.Errorf("getting TSA client transport: %w", err)
		}
	}
	signOpts := cbundle.SignOptions{TSAClientTransport: tsaClientTransport}

	bundle, err := cbundle.SignData(ctx, content, keypair, idToken, certBytes, chainBytes, signingConfig, trustedMaterial, signOpts)
	if err != nil {
		return nil, nil, pb_go_v1.HashAlgorithm_HASH_ALGORITHM_UNSPECIFIED, fmt.Errorf("signing bundle: %w", err)
	}

	return bundle, keypair.GetPublicKey(), keypair.GetHashAlgorithm(), nil
}
```

要点：

1. 该函数组装 DSSE envelope：`PayloadType` 为 `application/vnd.in-toto+json`，`Payload` 为 base64 编码的 in-toto Statement（或已编码的载荷），随后准备 TSA 与签名配置并调用 `SignData`。
2. `CommonBundleOpts`（L420-427）提供证书、链、TSA、签名配置、Rekor 选项等；`SignData` 的证书/公钥分支决定 bundle 的 `VerificationMaterial` 是证书还是公钥提示，以及是否附加 RFC3161/Rekor 条目（`pkg/cosign/bundle/sign.go:41-152`）。
3. 所有新格式签发路径（`signDigestBundle`、`sign_blob` 新格式、`attest` 新格式）最终都经此函数生成 bundle；因此 DSSE 的 `payloadType` 与签名内容格式是统一的。

### 3.9 `ValidateSigningOptions` 的 flag 冲突与弃用告警

原文件 `cmd/cosign/cli/signcommon/common.go` L497-533：

```go
	if newBundleFormat && outputSignature != "" {
		ui.Warnf(ctx, "--output-signature is deprecated when using --new-bundle-format and will be ignored")
	}
	if newBundleFormat && outputAttestation != "" {
		ui.Warnf(ctx, "--output-attestation is deprecated when using --new-bundle-format and will be ignored")
	}
	if newBundleFormat && outputCertificate != "" {
		ui.Warnf(ctx, "--output-certificate is deprecated when using --new-bundle-format and will be ignored")
	}
	if newBundleFormat && outputPayload != "" {
		ui.Warnf(ctx, "--output-payload is deprecated when using --new-bundle-format and will be ignored")
	}
	if newBundleFormat && outputTimestamp != "" {
		ui.Warnf(ctx, "--rfc3161-timestamp is deprecated when using --new-bundle-format and will be ignored")
	}
	if newBundleFormat && output != "" {
		ui.Warnf(ctx, "--output is deprecated when using --new-bundle-format and will be ignored")
	}

	// If a signing config is used, then service URLs cannot be specified
	if (useSigningConfig || signingConfigPath != "") &&
		((rekorURL != "" && rekorURL != options.DefaultRekorURL) ||
			(fulcioURL != "" && fulcioURL != options.DefaultFulcioURL) ||
			(oidcIssuer != "" && oidcIssuer != options.DefaultOIDCIssuerURL) ||
			tsaServerURL != "") {
		return fmt.Errorf("cannot specify service URLs and use signing config")
	}
	if (useSigningConfig || signingConfigPath != "") && !tlogUpload {
		return fmt.Errorf("--tlog-upload=false is not supported with --signing-config or --use-signing-config. Provide a signing config with --signing-config without a transparency log service, which can be created with `cosign signing-config create` or `curl https://raw.githubusercontent.com/sigstore/root-signing/refs/heads/main/targets/signing_config.v0.2.json | jq 'del(.rekorTlogUrls)'` for the public instance")
	}
	// Signing config requires a bundle as output for verification materials since sigstore-go is used
	if (useSigningConfig || signingConfigPath != "") && !newBundleFormat && bundlePath == "" {
		return fmt.Errorf("must provide --new-bundle-format or --bundle where applicable with --signing-config or --use-signing-config")
	}

	return nil
}
```

要点：

1. 新 bundle 格式下，旧的输出 flag（如单独输出签名/payload/cert 等）不再适用；函数对其发出弃用/忽略警告（L497-514；L496 为遗留标记注释，注释中未节选）。
2. 若同时配置签名配置与显式 Rekor/TSA 等服务 URL，则报错（L516-523）；若使用签名配置又设置 `--tlog-upload=false`，也直接报错（L524-526），因为签名配置已定义服务行为。
3. 使用签名配置时要求新 bundle 格式（L527-530）；这防止把签名配置语义带入 legacy 注记路径。检测/运维在看到这些错误时，应回查 CLI flags 与签名配置文件是否混用。

### 3.10 `ExtractComponentsFromProtoBundle`

原文件 `cmd/cosign/cli/signcommon/common.go` L580-621：

```go
func ExtractComponentsFromProtoBundle(bundle *protobundle.Bundle) (*BundleComponents, error) {
	if bundle == nil {
		return nil, fmt.Errorf("bundle is nil")
	}

	var sig []byte
	if dsseEnv := bundle.GetDsseEnvelope(); dsseEnv != nil {
		var err error
		sig, err = json.Marshal(dsseEnv)
		if err != nil {
			return nil, fmt.Errorf("marshalling dsse envelope: %w", err)
		}
	} else if ms := bundle.GetMessageSignature(); ms != nil {
		sig = ms.GetSignature()
	}

	if sig == nil {
		return nil, fmt.Errorf("bundle does not contain a message signature or dsse envelope")
	}

	bc := &BundleComponents{
		Signature: sig,
	}

	if vm := bundle.GetVerificationMaterial(); vm != nil {
		if chain := vm.GetX509CertificateChain(); chain != nil && len(chain.GetCertificates()) > 0 {
			bc.Certificates = chain.GetCertificates()
		} else if cert := vm.GetCertificate(); cert != nil {
			bc.Certificates = []*pb_go_v1.X509Certificate{cert}
		}
		if tlogEntries := vm.GetTlogEntries(); len(tlogEntries) > 0 {
			bc.RekorEntries = tlogEntries
		}
		if tvd := vm.GetTimestampVerificationData(); tvd != nil {
			if timestamps := tvd.GetRfc3161Timestamps(); len(timestamps) > 0 {
				bc.RFC3161Timestamps = timestamps
			}
		}
	}

	return bc, nil
}
```

要点：

1. 输入是 protobuf bundle（`protojson.Unmarshal` 之前或之后的结构，视调用点）；若 `Content` 为 DSSE envelope，则从 envelope 取 payload 与签名，否则取 `MessageSignature` 的摘要与签名字节。
2. 证书：优先取 `VerificationMaterial` 中的证书，否则取证书链；证书用 `EncodeCertificatesToPEM` 转 PEM（L624-648），返回叶证书/链字符串。
3. 透明日志与时间戳：`RekorBundleFromProtoTlogEntry`（L651-661）把 tlog 条目转 legacy `RekorBundle`；`Rfc3161Timestamps` 取首条转 `bundle.RFC3161Timestamp`；`NewLegacyBundleFromProtoBundleComponents`（L664-679）把上述组件组合为 legacy `LocalSignedPayload`/bundle 结构。

### 3.11 `NewSigningConfigFromKeyOpts`：只支持 Rekor v1 的配置构造

原文件 `cmd/cosign/cli/signcommon/common.go` L683-739：

```go
func NewSigningConfigFromKeyOpts(ko options.KeyOpts) (*root.SigningConfig, error) {
	var fulcioServices []root.Service
	if ko.FulcioURL != "" {
		fulcioServices = append(fulcioServices, root.Service{
			URL:                 ko.FulcioURL,
			MajorAPIVersion:     1,
			ValidityPeriodStart: time.Now(),
		})
	}

	var oidcServices []root.Service
	if ko.OIDCIssuer != "" {
		oidcServices = append(oidcServices, root.Service{
			URL:                 ko.OIDCIssuer,
			MajorAPIVersion:     1,
			ValidityPeriodStart: time.Now(),
		})
	}

	var rekorServices []root.Service
	var rekorConfig root.ServiceConfiguration
	if ko.RekorURL != "" {
		rekorServices = append(rekorServices, root.Service{
			URL:                 ko.RekorURL,
			MajorAPIVersion:     1,
			ValidityPeriodStart: time.Now(),
		})
		rekorConfig = root.ServiceConfiguration{
			Selector: prototrustroot.ServiceSelector_ANY,
			Count:    1,
		}
	}

	var tsaServices []root.Service
	var tsaConfig root.ServiceConfiguration
	if ko.TSAServerURL != "" {
		tsaServices = append(tsaServices, root.Service{
			URL:                 ko.TSAServerURL,
			MajorAPIVersion:     1,
			ValidityPeriodStart: time.Now(),
		})
		tsaConfig = root.ServiceConfiguration{
			Selector: prototrustroot.ServiceSelector_ANY,
			Count:    1,
		}
	}

	return root.NewSigningConfig(
		root.SigningConfigMediaType02,
		fulcioServices,
		oidcServices,
		rekorServices,
		rekorConfig,
		tsaServices,
		tsaConfig,
	)
}
```

要点：

1. 该函数从 CLI 密钥/服务选项构造签名配置：显式 `--rekor-url`/`--tsa-*` 等服务信息被写入配置；但代码只处理 Rekor v1 服务模型（检查 MajorAPIVersion 1，selector 为 ANY、count 为 1）。
2. 若同时要求 Rekor v2 或复杂 selector，需通过 `signingconfig create` 与手工配置/TUF 提供；本函数不生成 v2 选择策略（`SigningConfigRekorV2` 在 `pkg/cosign/tuf.go:53-67` 与 `signingconfig.go` 中定义）。
3. 构造出的配置交给 `SignData` 选择服务与超时重试；检测上配置文件的生成/读取路径与 `--signing-config` 参数是观察重点。

## 4. `attest` 命令与签名选项 flag

### 4.1 `Attest` 入口校验

原文件 `cmd/cosign/cli/attest/attest.go` L61-78：

```go
func (c *AttestCommand) Exec(ctx context.Context, imageRef string) error {
	// We can't have both a key and a security key
	if options.NOf(c.KeyRef, c.Sk) > 1 {
		return &options.KeyParseError{}
	}

	if c.PredicatePath == "" {
		return fmt.Errorf("predicate cannot be empty")
	}

	if c.RekorEntryType != "dsse" && c.RekorEntryType != "intoto" {
		return fmt.Errorf("unknown value for rekor-entry-type")
	}

	predicateURI, err := options.ParsePredicateType(c.PredicateType)
	if err != nil {
		return err
	}
```

要点：

1. 入口检查 `--key` 与 `--sk` 互斥（L61-78 内）；要求 predicate 类型/文件参数合法；对 `--rekor-entry-type` 做取值校验（允许的条目类型由实现常量约束）。
2. 不满足条件时立即返回错误，不进入后续解析/网络流程；这些校验是区分“误用/测试”与真正签发尝试的第一层线索。
3. 与 `sign` 类似，`attest` 也需要目标镜像与载荷；但载荷是 in-toto Statement 而非 Simple Signing。

### 4.2 引用解析、Statement 生成与 bundle 选项

原文件 `cmd/cosign/cli/attest/attest.go` L90-135：

```go
	ociremoteOpts, err := c.RegistryOptions.ClientOpts(ctx)
	if err != nil {
		return err
	}
	if c.RegistryOptions.AllowHTTPRegistry || c.RegistryOptions.AllowInsecure {
		ociremoteOpts = append(ociremoteOpts, ociremote.WithNameOptions(name.Insecure))
	}
	digest, err := ociremote.ResolveDigest(ref, ociremoteOpts...)
	if err != nil {
		return err
	}
	h, _ := v1.NewHash(digest.Identifier())
	// Overwrite "ref" with a digest to avoid a race where we use a tag
	// multiple times, and it potentially points to different things at
	// each access.
	ref = digest // nolint

	predicate, err := predicateReader(c.PredicatePath)
	if err != nil {
		return fmt.Errorf("getting predicate reader: %w", err)
	}
	defer predicate.Close()

	sh, err := attestation.GenerateStatement(attestation.GenerateOpts{
		Predicate: predicate,
		Type:      c.PredicateType,
		Digest:    h.Hex,
		Repo:      digest.Repository.String(),
	})
	if err != nil {
		return err
	}

	payload, err := sh.MarshalJSON()
	if err != nil {
		return err
	}

	bundleOpts := signcommon.CommonBundleOpts{
		Payload:       payload,
		Digest:        digest,
		PredicateType: predicateURI,
		BundlePath:    c.BundlePath,
		Upload:        !c.NoUpload,
		OCIRemoteOpts: ociremoteOpts,
	}
```

要点：

1. 代码解析目标 OCI 引用（非 digest 时仅警告），并调用 `ResolveDigest` 将引用替换为当前 digest（L90-105）；这保证 attestation 的 subject digest 与实际镜像一致。
2. `GenerateStatement` 生成 in-toto Statement 并 `MarshalJSON`（L107-126），谓词类型由 `--type`/`--predicate` 参数决定；predicate 文件内容会被嵌入（`pkg/cosign/attestation/attestation.go:164-196`）。
3. `CommonBundleOpts` 汇合证书、链、TSA、签名配置（L128-135），为 `NewAttestationBundle`/`SignData` 准备参数。

### 4.3 配置、tlog、隐私与新格式输出

原文件 `cmd/cosign/cli/attest/attest.go` L137-169：

```go
	if c.SigningConfig == nil {
		c.SigningConfig, err = signcommon.NewSigningConfigFromKeyOpts(c.KeyOpts)
		if err != nil {
			return fmt.Errorf("creating signing config: %w", err)
		}
	}
	if !signcommon.ShouldUploadToTlog(ctx, c.KeyOpts, digest, c.TlogUpload) {
		c.SigningConfig = c.SigningConfig.WithRekorLogURLs()
	}
	if err := signcommon.ConfirmPrivacyStatement(ctx, c.KeyOpts); err != nil {
		return err
	}

	bundleBytes, pubKey, hashAlgProto, err := signcommon.NewAttestationBundle(ctx, c.KeyOpts, c.CertPath, c.CertChainPath, bundleOpts, c.SigningConfig, c.TrustedMaterial)
	if err != nil {
		return fmt.Errorf("creating bundle: %w", err)
	}

	if c.NewBundleFormat {
		if c.BundlePath != "" {
			if err := os.WriteFile(c.BundlePath, bundleBytes, 0600); err != nil {
				return fmt.Errorf("create bundle file: %w", err)
			}
			ui.Infof(ctx, "Wrote bundle to file %s", c.BundlePath)
		}

		if !c.NoUpload {
			if err := ociremote.WriteAttestationNewBundleFormat(digest, bundleBytes, bundleOpts.PredicateType, ociremoteOpts...); err != nil {
				return fmt.Errorf("writing bundle: %w", err)
			}
		}
		return nil
	}
```

要点：

1. 加载签名配置/默认配置、判断 tlog 并确认隐私声明（L137-148）；`NewAttestationBundle` 生成 bundle（L150）。
2. 新格式分支把 bundle 以 0600 写入文件并按需调用 `WriteAttestationNewBundleFormat` 写回 registry（L155-169）。
3. 该分支与 `signDigestBundle` 共用 `signcommon` 的打包与写入逻辑，唯一差异在于生成的 payload/predicate 来自 attestation 生成器。

### 4.4 legacy DSSE 附着、去重与写入

原文件 `cmd/cosign/cli/attest/attest.go` L197-254：

```go
	certPem, chainPem := signcommon.EncodeCertificatesToPEM(bundleComponents.Certificates)

	opts := []static.Option{
		static.WithLayerMediaType(types.DssePayloadType),
		static.WithAnnotations(map[string]string{
			"predicateType": predicateURI,
		}),
	}
	if certPem != nil {
		opts = append(opts, static.WithCertChain(certPem, chainPem))
	}

	if len(bundleComponents.RFC3161Timestamps) > 0 {
		opts = append(opts, static.WithRFC3161Timestamp(cbundle.TimestampToRFC3161Timestamp(bundleComponents.RFC3161Timestamps[0].GetSignedTimestamp())))
	}

	predicateTypeAnnotation := map[string]string{
		"predicateType": predicateURI,
	}
	// Add predicateType as manifest annotation
	opts = append(opts, static.WithAnnotations(predicateTypeAnnotation))

	if len(bundleComponents.RekorEntries) > 0 {
		opts = append(opts, static.WithBundle(signcommon.RekorBundleFromProtoTlogEntry(bundleComponents.RekorEntries[0])))
	}

	ociSig, err := static.NewAttestation(bundleComponents.Signature, opts...)
	if err != nil {
		return fmt.Errorf("creating attestation: %w", err)
	}

	// We don't actually need to access the remote entity to attach things to it
	// so we use a placeholder here.
	se := ociremote.SignedUnknown(digest, ociremoteOpts...)

	ddVerifier, err := signature.LoadVerifier(pubKey, signcommon.ProtoHashAlgoToHash(hashAlgProto))
	if err != nil {
		return fmt.Errorf("loading verifier: %w", err)
	}
	dd := cremote.NewDupeDetector(ddVerifier)
	signOpts := []mutate.SignOption{
		mutate.WithDupeDetector(dd),
		mutate.WithRecordCreationTimestamp(c.RecordCreationTimestamp),
	}

	if c.Replace {
		ro := cremote.NewReplaceOp(predicateURI)
		signOpts = append(signOpts, mutate.WithReplaceOp(ro))
	}

	// Attach the attestation to the entity.
	newSE, err := mutate.AttachAttestationToEntity(se, ociSig, signOpts...)
	if err != nil {
		return fmt.Errorf("attaching attestation: %w", err)
	}

	// Publish the attestations associated with this entity
	return ociremote.WriteAttestations(digest.Repository, newSE, ociremoteOpts...)
```

要点：

1. legacy 分支用 `static.Attestation` 构造 DSSE 证明：设置 layer mediaType 为 `DssePayloadType`、写入 `predicateType` 注记，并附加证书/RFC3161/bundle（L197-226）。
2. 使用 `placeholder.SignedUnknown` 作为实体占位，构造 `NewDupeDetector` 去重，并按是否指定 `--replace`（predicate URI）创建 `ReplaceOp`；`AttachAttestationToEntity` 附加后调用 `WriteAttestations` 写回（L228-254）。
3. `ReplaceOp` 允许按 predicate URI 替换已有证明，属于覆盖式操作；检测上应关注“删除/覆盖已有 attestation”语义与仓库写入请求。

### 4.5 `options/sign.go`：v3 默认值与弃用迁移

原文件 `cmd/cosign/cli/options/sign.go` L161-174：

```go
	cmd.Flags().BoolVar(&o.NewBundleFormat, "new-bundle-format", true, "expect the signature/attestation to be packaged in a Sigstore bundle")
	_ = cmd.Flags().MarkDeprecated("new-bundle-format", "this will be the only supported format in future versions")

	cmd.Flags().BoolVar(&o.UseSigningConfig, "use-signing-config", true,
		"whether to use a TUF-provided signing config for the service URLs")
	_ = cmd.Flags().MarkDeprecated("use-signing-config", "an offline signing flag will be added in the future; TUF will continue to provide a signing config by default if one is not provided manually")

	cmd.Flags().StringVar(&o.SigningConfigPath, "signing-config", "",
		"path to a signing config file")

	cmd.MarkFlagsMutuallyExclusive("use-signing-config", "signing-config")

	cmd.Flags().StringVar(&o.TrustedRootPath, "trusted-root", "",
		"optional path to a TrustedRoot JSON file to verify a signature after signing")
```

要点：

1. v3 中 `--new-bundle-format` 与 `--use-signing-config` 默认值均为 true，并标注为已弃用（deprecated）；说明默认行为已经切换，保留 flag 仅用于迁移/兼容。
2. `--signing-config` 与 `--rekor-url`/`--tsa-url` 等显式服务参数之间存在互斥标记（L168-171）；`--trusted-root` 在 L173 新增。
3. 读取签名默认值必须特别注意：不显式写 `--new-bundle-format` 时新格式生效；若要复现 legacy 注记层，必须显式关闭或走不支持新格式的分支（例如旧版兼容逻辑）。

## 5. 未覆盖范围与静态观察

- **未覆盖范围**：`cmd/cosign/cli/sign/sign.go` 的其余分支（本地文件签名、`GetAttachedImageRef` 等辅助函数、L459-481 的 `fetchLocalSignedPayload`）未节选；`sign_blob.go` 的 `getPayload`（L43-53）只在正文提及；`signcommon/common.go` 的 `SignerVerifier` 定义（L61-74）、`signerFromSecurityKey`（L247-279）、`signerFromNewKey`（L394-418）、`CommonBundleOpts`（L420-427）、`ParseOCIReference`/`ParseSignatureAlgorithmFlag`（L469-489）、`LoadSigningConfigAndTrustedMaterial`（L536-568）、`signingConfigHasServices`（L570-577）、`EncodeCertificatesToPEM`（L624-648）、`RekorBundleFromProtoTlogEntry`（L651-661）、`NewLegacyBundleFromProtoBundleComponents`（L664-679）、`ProtoHashAlgoToHash`（L742-753）仅概述或正文引用；`attest.go` 的字段定义/legacy 拆包（L171-194）与 `AttestCommand` 结构（L44-58）未节选；`options/sign.go` 的其余 flag（L63-175 除了 L161-174）未节选，且 L28-29 含遗留标记注释未节选。
- **静态观察 1（默认新格式）**：`options/sign.go:161-166` 显示 `--new-bundle-format` 与 `--use-signing-config` 默认 true，故不显式加 flag 的 v3 `cosign sign` 默认走 `signDigestBundle` 并写 OCI referrer bundle；仅当显式关闭或参数组合触发旧路径时才生成传统注记层。检测需以实际版本/参数为准，不能仅凭命令名判断产物格式。
- **静态观察 2（`sign_blob` 旧 Ed25519 兼容）**：`sign_blob.go:65-79` 在 `!tlog` 时清空 `DefaultLoadOptions`，而 `pkg/cosign/keys.go:302-312` 默认加载选项含 `WithED25519ph()`；这意味着是否上传透明日志会影响密钥加载算法选项，是一个容易被忽略的语义分叉。
- **静态观察 3（隐私确认一次性）**：`privacy.StatementOnce` 与 `ConfirmPrivacyStatement` 的 `sync.Once` 使同一进程内只提示一次；`ShouldUploadToTlog` 在私有仓库探测失败时可交互拒绝上传；这些设计降低了提示噪音，但检测上不能假设每次 keyless 操作都会打印隐私声明。
- **静态观察 4（签名配置与 tlog/服务冲突）**：`ValidateSigningOptions`（L497-533）在签名配置下禁止 `--tlog-upload=false` 和显式服务 URL，且要求新格式；`NewSigningConfigFromKeyOpts`（L683-739）只支持 Rekor v1、selector ANY/count 1，说明从密钥参数快速生成配置并不覆盖 Rekor v2/复杂选择策略。
- **静态观察 5（写回路径与 COSIGN_REPOSITORY）**：`signDigest` 的写入选择（`sign.go:415-456`）同时受 `COSIGN_REPOSITORY` 提示与 `RegistryReferrersModeOCI11` 影响；`attest` 的 `ReplaceOp` 可按 predicate URI 覆盖已有证明。这些写入语义在检测上对应跨仓库写入、OCI 1.1 实验路径与覆盖式声明更新。
- **静态观察 6（0600 输出）**：`sign.go:218-223`、`sign.go:355-393`、`sign_blob.go:131-137`、`sign_blob.go:161-206`、`attest.go:155-169` 对输出的 bundle/签名/证书/时间戳文件使用 0600（具体函数在对应源码内）；0600 仅限制本机其他用户读取，不提供加密，也不限制同用户/root/备份系统的访问。
