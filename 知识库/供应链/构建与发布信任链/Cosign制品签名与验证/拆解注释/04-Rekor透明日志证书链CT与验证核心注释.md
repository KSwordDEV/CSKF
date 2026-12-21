# 注释 04：Rekor 透明日志、证书链、CT/SCT 与验证核心

本注释静态阅读 Cosign v3.1.7 的验证基础设施：`pkg/cosign/tlog.go` 的 Rekor 公钥/TLog 条目/叶子哈希/UUID/离线包含证明与 SET 验证，`pkg/cosign/ctlog.go` 与 `pkg/cosign/verify_sct.go`、`pkg/cosign/fulcioverifier/ctutil/ctutil.go` 的 CT 公钥与 SCT 校验，`pkg/cosign/verify_bundle.go` 的 Rekor v2 判定，`pkg/cosign/verifiers.go` 的镜像/attestation claim 校验，`cmd/cosign/cli/options/{verify,certificate}.go` 的验证选项与阈值解析，以及 `pkg/cosign/verify.go` 的 `verificationOptions`、证书策略、证书链校验、`verifyInternal`、`CheckExpiry`、`VerifyBundle` 与 `TrustedCert`。

固定上游：

- `sigstore/cosign`，标签 `v3.1.7`（附注标签对象 `f45ba0e796bc66c5674e7195a099ec9cde2dae3a`），提交 `b885999ed48e497e2d8992e9bb89a3b69eedf687`，许可 Apache License 2.0（根目录 `LICENSE`、`COPYRIGHT.txt`），取得日期 2026-12-21。

原文件（路径相对仓库根，原文在 [`../上游原文/Cosign-v3.1.7/`](../上游原文/Cosign-v3.1.7/LICENSE) 下同名位置）：

- `pkg/cosign/tlog.go`（本页节选）
- `pkg/cosign/ctlog.go`（本页节选）
- `pkg/cosign/verify_sct.go`（本页节选）
- `pkg/cosign/fulcioverifier/ctutil/ctutil.go`（本页节选）
- `pkg/cosign/verify_bundle.go`（本页节选）
- `pkg/cosign/verifiers.go`（本页节选）
- `cmd/cosign/cli/options/verify.go`（本页节选）
- `cmd/cosign/cli/options/certificate.go`（本页节选）
- `pkg/cosign/verify.go`（本页节选）

对应主文章节：第 8 章（Fulcio 证书、X.509 扩展、证书链）、第 9 章（Rekor 透明日志）、第 10 章（CT 日志、SCT、证书链与 RFC3161）、第 11 章（legacy 验证核心）、第 12 章（sigstore-go 新 bundle 路径）。

说明：代码块为上游原文逐行节选（已去掉行尾回车符），未改动代码字符；中文说明写在代码块后的条目里。行号均指固定提交中 `Cosign-v3.1.7/` 下的原文件行号，不是本页行号。上游含遗留标记注释的行（如 `pkg/cosign/verify.go` L855/L1536/L1785/L1788/L1847/L2071、`pkg/cosign/verify_bundle.go` L28 等）未被节选或分段避开；正文如需提及只作文字说明，不复制该行。全部判断来自静态阅读，未安装、编译或运行 Cosign、任何子命令、密钥服务、Fulcio/Rekor/CT/TSA/OIDC/TUF 服务或检测步骤。

---

## 1. Rekor 公钥、条目与离线证明

### 1.1 可信 TLog 公钥集合、长度常量与 LogID

原文件 `pkg/cosign/tlog.go` L83-102：

```go
type TrustedTransparencyLogPubKeys struct {
	// A map of keys indexed by log ID
	Keys map[string]TransparencyLogPubKey
}

const treeIDHexStringLen = 16
const uuidHexStringLen = 64
const entryIDHexStringLen = treeIDHexStringLen + uuidHexStringLen

// GetTransparencyLogID generates a SHA256 hash of a DER-encoded public key.
// (see RFC 6962 S3.2)
// In CT V1 the log id is a hash of the public key.
func GetTransparencyLogID(pub crypto.PublicKey) (string, error) {
	pubBytes, err := x509.MarshalPKIXPublicKey(pub)
	if err != nil {
		return "", err
	}
	digest := sha256.Sum256(pubBytes)
	return hex.EncodeToString(digest[:]), nil
}
```

要点：

1. `TransparencyLogPubKey`/`TrustedTransparencyLogPubKeys` 封装 TLog 公钥与状态（如过期信息）；长度常量（L88-90）区分 treeID 16 字符、UUID 64 字符、entry ID 80 字符（带前缀）。
2. `GetTransparencyLogID`（L95-102）对公钥 PKIX DER 编码取 SHA-256，作为 Rekor LogID；LogID 用于把条目与对应公钥关联，验证时按 LogID 查找公钥。
3. 公钥集合可由 `NewTrustedTransparencyLogPubKeys`/`AddTransparencyLogPubKey`（L402-419）构造；在 `${SIGSTORE_REKOR_PUBLIC_KEY}` 覆盖路径下，LogID 随公钥内容变化，检测上观察公钥/LogID 是否偏离组织基线即可。

### 1.2 `GetRekorPubs`：环境覆盖与 TUF 目标

原文件 `pkg/cosign/tlog.go` L137-170：

```go
func GetRekorPubs(ctx context.Context) (*TrustedTransparencyLogPubKeys, error) {
	publicKeys := NewTrustedTransparencyLogPubKeys()
	altRekorPub := env.Getenv(env.VariableSigstoreRekorPublicKey)

	if altRekorPub != "" {
		raw, err := os.ReadFile(altRekorPub)
		if err != nil {
			return nil, fmt.Errorf("error reading alternate Rekor public key file: %w", err)
		}
		if err := publicKeys.AddTransparencyLogPubKey(raw, tuf.Active); err != nil {
			return nil, fmt.Errorf("AddRekorPubKey: %w", err)
		}
	} else {
		tufClient, err := tuf.NewFromEnv(ctx)
		if err != nil {
			return nil, err
		}
		targets, err := tufClient.GetTargetsByMeta(tuf.Rekor, []string{rekorTargetStr})
		if err != nil {
			return nil, err
		}
		for _, t := range targets {
			if err := publicKeys.AddTransparencyLogPubKey(t.Target, t.Status); err != nil {
				return nil, fmt.Errorf("AddRekorPubKey: %w", err)
			}
		}
	}

	if len(publicKeys.Keys) == 0 {
		return nil, errors.New("none of the Rekor public keys have been found")
	}

	return &publicKeys, nil
}
```

要点：

1. 优先读取环境变量 `SIGSTORE_REKOR_PUBLIC_KEY`：若已设置则从中加载公钥（L139-148）；否则经 TUF `GetTargetsByMeta(tuf.Rekor, []string{"rekor.pub"})` 获取（L150-162），结果为空时报错。
2. TUF 获取逻辑依赖 `tuf.NewFromEnv`/TUF 缓存与 mirror 配置（`pkg/cosign/tuf.go:75-138`）；若 TUF 初始化/缓存缺失，公钥加载可能失败或回退到环境覆盖。
3. 该函数是验证/签名时 Rekor 公钥的唯一来源之一；替换 `SIGSTORE_REKOR_PUBLIC_KEY` 会同时改变 SET/包含证明验证与 LogID 匹配，是检测的重点环境变量。

### 1.3 叶子哈希、UUID 与校验

原文件 `pkg/cosign/tlog.go` L204-248：

```go
func ComputeLeafHash(e *models.LogEntryAnon) ([]byte, error) {
	bodyStr, ok := e.Body.(string)
	if !ok {
		return nil, fmt.Errorf("invalid body type: expected string, got %T", e.Body)
	}
	entryBytes, err := base64.StdEncoding.DecodeString(bodyStr)
	if err != nil {
		return nil, err
	}
	return rfc6962.DefaultHasher.HashLeaf(entryBytes), nil
}

func getUUID(entryUUID string) (string, error) {
	switch len(entryUUID) {
	case uuidHexStringLen:
		if _, err := hex.DecodeString(entryUUID); err != nil {
			return "", fmt.Errorf("uuid %v is not a valid hex string: %w", entryUUID, err)
		}
		return entryUUID, nil
	case entryIDHexStringLen:
		uid := entryUUID[len(entryUUID)-uuidHexStringLen:]
		return getUUID(uid)
	default:
		return "", fmt.Errorf("invalid ID len %v for %v", len(entryUUID), entryUUID)
	}
}

func verifyUUID(entryUUID string, e models.LogEntryAnon) error {
	// Verify and get the UUID.
	uid, err := getUUID(entryUUID)
	if err != nil {
		return err
	}
	uuid, _ := hex.DecodeString(uid)

	// Verify leaf hash matches hash of the entry body.
	computedLeafHash, err := ComputeLeafHash(&e)
	if err != nil {
		return err
	}
	if !bytes.Equal(computedLeafHash, uuid) {
		return fmt.Errorf("computed leaf hash did not match UUID")
	}
	return nil
}
```

要点：

1. `ComputeLeafHash`（L204-214）按 RFC6962 的 `HashLeaf` 规则对条目 canonicalized body 计算叶子哈希；`getUUID`（L216-229）从 64 或 80 字符的 entry UUID 取最后 64 字符。
2. `verifyUUID`（L231-248）比较计算出的叶子哈希与 UUID 是否一致；不一致则该条目不能用于签名，`FindTlogEntry` 会过滤掉不匹配条目。
3. 该设计把 Rekor 条目 UUID 与条目内容（含签名/公钥/摘要）强绑定；检测上同一签名对应的条目 UUID 应稳定，若 UUID 与 LeafHash 不匹配则可能是伪造/错误条目。

### 1.4 `proposedEntries`：DSSE/intoto 与 hashedrekord

原文件 `pkg/cosign/tlog.go` L250-282：

```go
func proposedEntries(b64Sig string, payload, pubKey []byte) ([]models.ProposedEntry, error) {
	var proposedEntry []models.ProposedEntry
	signature, err := base64.StdEncoding.DecodeString(b64Sig)
	if err != nil {
		return nil, fmt.Errorf("decoding base64 signature: %w", err)
	}

	// The fact that there's no signature (or empty rather), implies
	// that this is an Attestation that we're verifying.
	if len(signature) == 0 {
		intotoEntry, err := intotoEntry(context.Background(), payload, pubKey)
		if err != nil {
			return nil, err
		}
		dsseEntry, err := dsseEntry(context.Background(), payload, pubKey)
		if err != nil {
			return nil, err
		}
		proposedEntry = []models.ProposedEntry{dsseEntry, intotoEntry}
	} else {
		sha256CheckSum := NewCryptoNamedHash(crypto.SHA256)
		if _, err := sha256CheckSum.Write(payload); err != nil {
			return nil, err
		}
		re := rekorEntry(sha256CheckSum, signature, pubKey)
		entry := &models.Hashedrekord{
			APIVersion: conv.Pointer(re.APIVersion()),
			Spec:       re.HashedRekordObj,
		}
		proposedEntry = []models.ProposedEntry{entry}
	}
	return proposedEntry, nil
}
```

要点：

1. `proposedEntries` 根据签名是否为空决定 proposed entry 集合：空签名时构造 DSSE 与 intoto 两种条目；否则对 SHA-256 摘要构造 hashedrekord 条目。
2. 空签名（`sigB64 == ""`）用于 attestation/DSSE 搜索：同时构造 `dsseEntry` 与 `intotoEntry`（L104-130）以兼容不同 Rekor schema；非空签名用于 blob/镜像签名搜索，构造 hashedrekord。
3. `FindTlogEntry` 会把上述 proposed entries 作为 `SearchLogQuery` 输入，因此在线查询的条目类型由签名/摘要形态决定；检测上同一签名的 Rekor 搜索可能产生 DSSE 与 intoto 两种条目结果，需要按 UUID 去重与筛选。

### 1.5 `FindTlogEntry`

原文件 `pkg/cosign/tlog.go` L284-317：

```go
func FindTlogEntry(ctx context.Context, rekorClient *client.Rekor,
	b64Sig string, payload, pubKey []byte) ([]models.LogEntryAnon, error) {
	searchParams := entries.NewSearchLogQueryParamsWithContext(ctx)
	searchLogQuery := models.SearchLogQuery{}
	proposedEntries, err := proposedEntries(b64Sig, payload, pubKey)
	if err != nil {
		return nil, err
	}

	searchLogQuery.SetEntries(proposedEntries)

	searchParams.SetEntry(&searchLogQuery)
	resp, err := rekorClient.Entries.SearchLogQuery(searchParams)
	if err != nil {
		return nil, fmt.Errorf("searching log query: %w", err)
	}
	if len(resp.Payload) == 0 {
		return nil, errors.New("signature not found in transparency log")
	}

	// This may accumulate multiple entries on multiple tree IDs.
	results := make([]models.LogEntryAnon, 0)
	for _, logEntry := range resp.GetPayload() {
		for k, e := range logEntry {
			// Check body hash matches uuid
			if err := verifyUUID(k, e); err != nil {
				continue
			}
			results = append(results, e)
		}
	}

	return results, nil
}
```

要点：

1. 函数把签名/摘要转换为 proposed entries，调用 Rekor 的 `SearchLogQuery`，对返回候选逐条调用 `verifyUUID` 过滤，收集匹配的 log entry。
2. 若没有匹配条目则返回空集合（由上层 `tlogValidateEntry`/`VerifyNewBundle` 等判定失败）；若请求/网络失败则返回错误。
3. 在线验证依赖 `co.RekorClient`（`cmd/cosign/cli/verify/common.go:131-170` 仅在 legacy 且 rekorURL 非空时创建旧客户端）；`--offline` 或无客户端时走本地 bundle/SET 路径，不能执行此函数。

### 1.6 `VerifyTLogEntryOffline`：包含证明与 SET

原文件 `pkg/cosign/tlog.go` L321-400：

```go
func VerifyTLogEntryOffline(ctx context.Context, e *models.LogEntryAnon, rekorPubKeys *TrustedTransparencyLogPubKeys, trustedMaterial root.TrustedMaterial) error {
	if e.Verification == nil || e.Verification.InclusionProof == nil {
		return errors.New("inclusion proof not provided")
	}
	if e.Verification.InclusionProof.RootHash == nil || e.Verification.InclusionProof.LogIndex == nil || e.Verification.InclusionProof.TreeSize == nil {
		return errors.New("inclusion proof fields not provided")
	}

	if trustedMaterial == nil && (rekorPubKeys == nil || rekorPubKeys.Keys == nil) {
		return errors.New("no trusted rekor public keys provided")
	}

	hashes := [][]byte{}
	for _, h := range e.Verification.InclusionProof.Hashes {
		hb, _ := hex.DecodeString(h)
		hashes = append(hashes, hb)
	}

	rootHash, _ := hex.DecodeString(*e.Verification.InclusionProof.RootHash)
	bodyStr, ok := e.Body.(string)
	if !ok {
		return fmt.Errorf("invalid body type: expected string, got %T", e.Body)
	}
	entryBytes, err := base64.StdEncoding.DecodeString(bodyStr)
	if err != nil {
		return err
	}
	leafHash := rfc6962.DefaultHasher.HashLeaf(entryBytes)

	// Verify the inclusion proof.
	if err := proof.VerifyInclusion(rfc6962.DefaultHasher, uint64(*e.Verification.InclusionProof.LogIndex), uint64(*e.Verification.InclusionProof.TreeSize),
		leafHash, hashes, rootHash); err != nil {
		return fmt.Errorf("verifying inclusion proof: %w", err)
	}

	// Verify rekor's signature over the SET.
	if trustedMaterial != nil {
		logID, err := hex.DecodeString(*e.LogID)
		if err != nil {
			return fmt.Errorf("decoding log ID: %w", err)
		}
		entry, err := tlog.NewEntry(entryBytes, *e.IntegratedTime, *e.LogIndex, logID, e.Verification.SignedEntryTimestamp, e.Verification.InclusionProof)
		if err != nil {
			return fmt.Errorf("converting tlog entry: %w", err)
		}
		if err := tlog.VerifySET(entry, trustedMaterial.RekorLogs()); err != nil {
			return fmt.Errorf("verifying SET offline: %w", err)
		}
		return nil
	}

	// No trusted root available, so verify the SET with legacy TUF metadata:

	payload := bundle.RekorPayload{
		Body:           e.Body,
		IntegratedTime: *e.IntegratedTime,
		LogIndex:       *e.LogIndex,
		LogID:          *e.LogID,
	}

	// Make sure all the rekorPubKeys are ecsda.PublicKeys
	for k, v := range rekorPubKeys.Keys {
		if _, ok := v.PubKey.(*ecdsa.PublicKey); !ok {
			return fmt.Errorf("rekor Public key for LogID %s is not type ecdsa.PublicKey", k)
		}
	}

	pubKey, ok := rekorPubKeys.Keys[payload.LogID]
	if !ok {
		return errors.New("rekor log public key not found for payload. Check your TUF root (see cosign initialize) or set a custom key with env var SIGSTORE_REKOR_PUBLIC_KEY")
	}
	err = VerifySET(payload, []byte(e.Verification.SignedEntryTimestamp), pubKey.PubKey.(*ecdsa.PublicKey))
	if err != nil {
		return fmt.Errorf("verifying signedEntryTimestamp: %w", err)
	}
	if pubKey.Status != tuf.Active {
		ui.Infof(ctx, "Successfully verified Rekor entry using an expired verification key")
	}
	return nil
}
```

要点：

1. 入口要求条目包含 `Verification` 与 `InclusionProof`（L322-327），且 `RootHash`/`LogIndex`/`TreeSize` 非空；缺少任一字段直接返回错误，说明离线验证必须依赖完整包含证明（除 SET 之外）。
2. 构造 proofs/rootHash/leafHash 后调用 `proof.VerifyInclusion`（L351-354）；随后若提供 `TrustedMaterial`，通过 `tlog.NewEntry` 包装并 `tlog.VerifySET` 验证（L357-370）。
3. 无 `TrustedMaterial` 时逐旧式公钥做类型检查（L381-386），按 LogID 查找公钥（L388-391）并 `VerifySET`（L392）；公钥过期只输出 Info（L396-398）而不直接判失败。并发检查（L329-331）会同时尝试候选公钥，错误按类型聚合。
4. 包含证明与 SET 同时验证意味着：仅有 SET（如 legacy `RekorBundle` 注记）不包含包含证明；`VerifyTLogEntryOffline` 用于带 inclusion proof 的新式条目（如 bundle tlog entries），二者证据字段不同。

## 2. CT 日志、SCT 与证书链

### 2.1 `GetCTLogPubs`

原文件 `pkg/cosign/ctlog.go` L30-68：

```go
// GetCTLogPubs retrieves trusted CTLog public keys from the embedded or cached
// TUF root. If expired, makes a network call to retrieve the updated targets.
// By default the public keys comes from TUF, but you can override this for test
// purposes by using an env variable `SIGSTORE_CT_LOG_PUBLIC_KEY_FILE`. If using
// an alternate, the file can be PEM, or DER format.
func GetCTLogPubs(ctx context.Context) (*TrustedTransparencyLogPubKeys, error) {
	publicKeys := NewTrustedTransparencyLogPubKeys()
	altCTLogPub := env.Getenv(env.VariableSigstoreCTLogPublicKeyFile)

	if altCTLogPub != "" {
		raw, err := os.ReadFile(altCTLogPub)
		if err != nil {
			return nil, fmt.Errorf("error reading alternate CTLog public key file: %w", err)
		}
		if err := publicKeys.AddTransparencyLogPubKey(raw, tuf.Active); err != nil {
			return nil, fmt.Errorf("AddCTLogPubKey: %w", err)
		}
	} else {
		tufClient, err := tuf.NewFromEnv(ctx)
		if err != nil {
			return nil, err
		}
		targets, err := tufClient.GetTargetsByMeta(tuf.CTFE, []string{ctPublicKeyStr})
		if err != nil {
			return nil, err
		}
		for _, t := range targets {
			if err := publicKeys.AddTransparencyLogPubKey(t.Target, t.Status); err != nil {
				return nil, fmt.Errorf("AddCTLogPubKey: %w", err)
			}
		}
	}

	if len(publicKeys.Keys) == 0 {
		return nil, errors.New("none of the CTLog public keys have been found")
	}

	return &publicKeys, nil
}
```

要点：

1. 定义 `ctPublicKeyStr="ctfe.pub"`（L28 附近）；优先读取 `SIGSTORE_CT_LOG_PUBLIC_KEY_FILE`（L37-46），否则通过 TUF `GetTargetsByMeta(tuf.CTFE, []string{"ctfe.pub"})` 获取（L48-60），为空时报错。
2. 公钥集合以 CT log 的 KeyID（由公钥派生）索引，供 `getCTPublicKey` 按 SCT 的 `LogID.KeyID` 查找。
3. 与 Rekor 公钥类似，CT 公钥可通过环境变量覆盖；若覆盖文件替换了 CT 日志公钥，验证方可能接受自签/伪造 SCT（静态风险观察）。

### 2.2 `ContainsSCT` 与 `getCTPublicKey`

原文件 `pkg/cosign/verify_sct.go` L36-55：

```go
func ContainsSCT(cert []byte) (bool, error) {
	embeddedSCTs, err := x509util.ParseSCTsFromCertificate(cert)
	if err != nil {
		return false, err
	}
	if len(embeddedSCTs) != 0 {
		return true, nil
	}
	return false, nil
}

func getCTPublicKey(sct *ct.SignedCertificateTimestamp,
	pubKeys *TrustedTransparencyLogPubKeys) (*TransparencyLogPubKey, error) {
	keyID := hex.EncodeToString(sct.LogID.KeyID[:])
	pubKeyMetadata, ok := pubKeys.Keys[keyID]
	if !ok {
		return nil, fmt.Errorf("ctfe public key not found for payload. Check your TUF root (see cosign initialize) or set a custom key with env var SIGSTORE_CT_LOG_PUBLIC_KEY_FILE")
	}
	return &pubKeyMetadata, nil
}
```

要点：

1. `ContainsSCT`（L36-45）调用 `x509util.ParseSCTsFromCertificate` 判断证书是否携带 embedded SCT list；解析失败或无 SCT 返回 false。
2. `getCTPublicKey`（L47-55）按 SCT 的 logID key ID 十六进制在可信 CT 公钥 map 中查找对应公钥；缺失时返回错误并提示检查 TUF 或 `SIGSTORE_CT_LOG_PUBLIC_KEY_FILE`。
3. 这两个函数是 SCT 验证的前置：没有嵌入 SCT 不代表一定无 SCT（还可能有分离 SCT），但 `VerifySCT` 会要求两者至少其一（见 2.3）。

### 2.3 `VerifySCT`：嵌入与分离 SCT

原文件 `pkg/cosign/verify_sct.go` L73-140：

```go
func VerifySCT(_ context.Context, certPEM, chainPEM, rawSCT []byte, pubKeys *TrustedTransparencyLogPubKeys) error {
	if pubKeys == nil || len(pubKeys.Keys) == 0 {
		return fmt.Errorf("none of the CTFE keys have been found")
	}

	// parse certificate and chain
	cert, err := x509util.CertificateFromPEM(certPEM)
	if err != nil {
		return err
	}
	certChain, err := x509util.CertificatesFromPEM(chainPEM)
	if err != nil {
		return err
	}
	if len(certChain) == 0 {
		return fmt.Errorf("no certificate chain found")
	}

	// fetch embedded SCT if present
	embeddedSCTs, err := x509util.ParseSCTsFromCertificate(certPEM)
	if err != nil {
		return err
	}
	// SCT must be either embedded or in header
	if len(embeddedSCTs) == 0 && len(rawSCT) == 0 {
		return fmt.Errorf("no SCT found")
	}

	// check SCT embedded in certificate
	if len(embeddedSCTs) != 0 {
		for _, sct := range embeddedSCTs {
			pubKeyMetadata, err := getCTPublicKey(sct, pubKeys)
			if err != nil {
				return err
			}
			err = ctutil.VerifySCT(pubKeyMetadata.PubKey, []*ctx509.Certificate{cert, certChain[0]}, sct, true)
			if err != nil {
				return fmt.Errorf("error verifying embedded SCT: %w", err)
			}
			if pubKeyMetadata.Status != tuf.Active {
				fmt.Fprintf(os.Stderr, "**Info** Successfully verified embedded SCT using an expired verification key\n")
			}
		}
		return nil
	}

	// check SCT in response header
	var addChainResp ct.AddChainResponse
	if err := json.Unmarshal(rawSCT, &addChainResp); err != nil {
		return fmt.Errorf("unmarshal")
	}
	sct, err := addChainResp.ToSignedCertificateTimestamp()
	if err != nil {
		return err
	}
	pubKeyMetadata, err := getCTPublicKey(sct, pubKeys)
	if err != nil {
		return err
	}
	err = ctutil.VerifySCT(pubKeyMetadata.PubKey, []*ctx509.Certificate{cert}, sct, false)
	if err != nil {
		return fmt.Errorf("error verifying SCT")
	}
	if pubKeyMetadata.Status != tuf.Active {
		fmt.Fprintf(os.Stderr, "**Info** Successfully verified SCT using an expired verification key\n")
	}
	return nil
}
```

要点：

1. 入口要求 CT 公钥表非空；解析证书后取出嵌入 SCT 与链，要求 embedded 或 raw SCT（`co.SCT`）至少存在一个，否则报错。
2. 嵌入路径：逐个 SCT 调用 `ctutil.VerifySCT(cert, certChain[0], sct, true)`；过期 CT 公钥输出 Info 而不直接失败（L73-140 中段）。
3. 分离路径：把原始 SCT 内容解析为 `AddChainResponse` 并转换为 signed certificate timestamp，再调用 `ctutil.VerifySCT(cert, sct, false)`；若解析失败报错。
4. 分离 SCT 通过 `--sct`/`SCTRef` 读取到 `co.SCT`（`cmd/cosign/cli/verify/verify.go:207-213`、`verify_blob.go:231-237`），通常与 keyless 证书验证配合；提供公钥/安全密钥或 `IgnoreSCT` 时 `shouldVerifySCT` 返回 false，可能根本不触发本函数。

### 2.4 `VerifyEmbeddedSCT`

原文件 `pkg/cosign/verify_sct.go` L143-156：

```go
func VerifyEmbeddedSCT(ctx context.Context, chain []*x509.Certificate, pubKeys *TrustedTransparencyLogPubKeys) error {
	if len(chain) < 2 {
		return fmt.Errorf("certificate chain must contain at least a certificate and its issuer")
	}
	certPEM, err := cryptoutils.MarshalCertificateToPEM(chain[0])
	if err != nil {
		return err
	}
	chainPEM, err := cryptoutils.MarshalCertificatesToPEM(chain[1:])
	if err != nil {
		return err
	}
	return VerifySCT(ctx, certPEM, chainPEM, []byte{}, pubKeys)
}
```

要点：

1. 该封装要求传入的证书链长度至少为 2（`len(chain) < 2` 报错）。在 legacy 路径中，`ValidateAndUnpackCertWithIntermediates` 也是先检查链长度≥2 才调用它（`pkg/cosign/verify.go:484-492`）。
2. 要求链长度≥2 的原因是需要向 `ctutil.createLeaf` 提供 issuer/中间证书以构造 precert 的 Merkle 叶；只有叶证书（链长 1）时无法完成该步。
3. 在 `TrustedMaterial` + 嵌入 SCT 的新路径中，`verify.VerifySignedCertificateTimestamp(chains, 1, TrustedMaterial)` 替代了此函数，链长度/校验库差异需要留意（静态观察）。

### 2.5 `ctutil.createLeaf`

原文件 `pkg/cosign/fulcioverifier/ctutil/ctutil.go` L161-195：

```go
func createLeaf(chain []*x509.Certificate, sct *ct.SignedCertificateTimestamp, embedded bool) (*ct.MerkleTreeLeaf, error) {
	if len(chain) == 0 {
		return nil, errors.New("chain is empty")
	}
	if sct == nil {
		return nil, errors.New("sct is nil")
	}

	if embedded {
		sctPresent, err := ContainsSCT(chain[0], sct)
		if err != nil {
			return nil, fmt.Errorf("error checking for SCT in leaf certificate: %w", err)
		}
		if !sctPresent {
			return nil, errors.New("SCT provided is not embedded within leaf certificate")
		}
	}

	certType := ct.X509LogEntryType
	if chain[0].IsPrecertificate() || embedded {
		certType = ct.PrecertLogEntryType
	}

	var leaf *ct.MerkleTreeLeaf
	var err error
	if embedded {
		leaf, err = ct.MerkleTreeLeafForEmbeddedSCT(chain, sct.Timestamp)
	} else {
		leaf, err = ct.MerkleTreeLeafFromChain(chain, certType, sct.Timestamp)
	}
	if err != nil {
		return nil, fmt.Errorf("error creating MerkleTreeLeaf: %w", err)
	}
	return leaf, nil
}
```

要点：

1. `createLeaf` 先判断证书是否已含嵌入 SCT（`ContainsSCT`），据此决定证书类型为 precert 还是 x509；随后根据嵌入/分离路径调用 `MerkleTreeLeafForEmbeddedSCT` 或 `MerkleTreeLeafFromChain` 构造 Merkle 叶子。
2. 叶子内容是 CT 校验的输入：对 embedded SCT，需要从证书/issuer 构造 precert 叶；对分离 SCT（`AddChainResponse` 已包含 leaf），用 `MerkleTreeLeafFromChain` 生成。
3. 若证书结构/链不满足期望，构造叶失败并返回错误；这也是链长度≥2 要求的原因之一。

### 2.6 `ctutil.ContainsSCT`

原文件 `pkg/cosign/fulcioverifier/ctutil/ctutil.go` L199-214：

```go
func ContainsSCT(cert *x509.Certificate, sct *ct.SignedCertificateTimestamp) (bool, error) {
	if cert == nil || sct == nil {
		return false, nil
	}

	sctBytes, err := tls.Marshal(*sct)
	if err != nil {
		return false, fmt.Errorf("error tls.Marshalling SCT: %w", err)
	}
	for _, s := range cert.SCTList.SCTList {
		if bytes.Equal(sctBytes, s.Val) {
			return true, nil
		}
	}
	return false, nil
}
```

要点：

1. `ContainsSCT` 对 `tls.Marshal(cert)` 的结果与 `cert.SCTList` 做比对，以判断证书是否嵌入 SCT；这种实现避免直接依赖 x509 扩展解析差异。
2. 该函数与 `pkg/cosign/verify_sct.go` 的同名函数是不同包内的相似逻辑：前者用于 ctutil 内部叶子构造，后者用于上层预检；两处实现细节不同（上层用 `x509util.ParseSCTsFromCertificate`）。
3. 检测上 SCT 嵌入由证书扩展/`SCTList` 体现，分离 SCT 则以 `--sct` 文件或外部输入体现；二者在日志中表现为不同的文件/参数组合。

## 3. 新 bundle 判定与 claim verifier

### 3.1 `rekorV2Bundle`

原文件 `pkg/cosign/verify_bundle.go` L58-80：

```go
func rekorV2Bundle(bundle verify.SignedEntity, co *CheckOpts) error {
	// Without a transparency log entry, users will need to opt in to verifying timestamps.
	// With a key, there's no need for timestamps.
	if co.IgnoreTlog || co.SigVerifier != nil {
		return nil
	}
	logEntries, err := bundle.TlogEntries()
	if err != nil {
		return err
	}
	var hasRekorV1, hasRekorV2 bool
	for _, logEntry := range logEntries {
		// Rekor v2 entries do not specify an integrated time
		if logEntry.IntegratedTime().IsZero() {
			hasRekorV2 = true
		} else {
			hasRekorV1 = true
		}
	}
	if hasRekorV2 && !hasRekorV1 {
		co.UseSignedTimestamps = true
	}
	return nil
```

要点：

1. 若 `IgnoreTlog` 为真或提供 `SigVerifier` 则直接返回，不调整选项；否则读取 bundle 的 tlog 条目。
2. 若条目 `IntegratedTime` 为零则认定为 Rekor v2；当所有条目都是 v2 时设置 `co.UseSignedTimestamps = true`；若同时存在 v1 与 v2 条目不在此处处理。
3. 该函数被 `VerifyNewBundle`（L25-43，本页未节选 L25-27/L29-43，因 L28 为遗留标记注释）调用；它使“仅 v2 证书 bundle”自动要求 signed timestamps，与 `SignData` 中“v2 且无 TSA 且 idToken 非空报错”的约束（`pkg/cosign/bundle/sign.go:135-142`）互相对应。

### 3.2 `SimpleClaimVerifier`

原文件 `pkg/cosign/verifiers.go` L33-56：

```go
func SimpleClaimVerifier(sig oci.Signature, imageDigest v1.Hash, annotations map[string]interface{}) error {
	p, err := sig.Payload()
	if err != nil {
		return err
	}

	ss := &payload.SimpleContainerImage{}
	if err := json.Unmarshal(p, ss); err != nil {
		return err
	}

	foundDgst := ss.Critical.Image.DockerManifestDigest
	if foundDgst != imageDigest.String() {
		return fmt.Errorf("invalid or missing digest in claim: %s", foundDgst)
	}

	if annotations != nil {
		if !correctAnnotations(annotations, ss.Optional) {
			return errors.New("missing or incorrect annotation")
		}
	}

	return nil
}
```

要点：

1. `SimpleClaimVerifier` 把签名 payload 反序列化为 `payload.SimpleContainerImage`，比较 `DockerManifestDigest` 与目标摘要（必须相等）；不等则返回错误。
2. 通过 `correctAnnotations` 检查期望注解（每个键都必须存在且值相等）；若 `Annotations` 为空则跳过注解检查。
3. 该 verifier 用于 legacy 镜像签名路径；若未设置 `ClaimVerifier`（例如非 `--check-claims` 或调用方不设置），验证只检查签名/证书/时间戳，不检查镜像摘要绑定，这是重要的配置盲区。

### 3.3 `IntotoSubjectClaimVerifier`

原文件 `pkg/cosign/verifiers.go` L59-97：

```go
func IntotoSubjectClaimVerifier(sig oci.Signature, imageDigest v1.Hash, annotations map[string]interface{}) error {
	p, err := sig.Payload()
	if err != nil {
		return err
	}

	// The payload here is an envelope. We already verified the signature earlier.
	e := dsse.Envelope{}
	if err := json.Unmarshal(p, &e); err != nil {
		return err
	}
	stBytes, err := base64.StdEncoding.DecodeString(e.Payload)
	if err != nil {
		return err
	}

	st := &attestation.Statement{}
	if err := st.UnmarshalJSON(stBytes); err != nil {
		return err
	}
	for _, subj := range st.Subject {
		if subj == nil {
			return errors.New("invalid in-toto statement: null subject entry")
		}
		dgst, ok := subj.Digest["sha256"]
		if !ok {
			continue
		}
		subjDigest := "sha256:" + dgst
		if subjDigest != imageDigest.String() {
			continue
		}
		if !correctAnnotations(annotations, subj.Annotations.AsMap()) {
			return errors.New("missing or incorrect annotation")
		}
		return nil
	}
	return errors.New("no matching subject digest found")
}
```

要点：

1. 把签名 payload 解析为 DSSE envelope，base64 解码 `Payload`，反序列化为 in-toto `Statement`；遍历 `subject`，仅支持 `sha256` 摘要类型。
2. 对每个 subject：若其 digest map 非空则取 `sha256` 值与目标摘要比较；相等后对 `subject.Annotations.AsMap()` 调用 `correctAnnotations`；不匹配则继续。若没有任何 subject 匹配，返回 `no matching subject digest found`。
3. 该 verifier 用于 attestation 与新格式验证（`verify_attestation.go:153-155`、`verify.go:184-190` 的新格式分支）；它实现了 `ATTESTATION_SPEC.md:47-54` 的 subject 与目标镜像绑定要求。注意如果 attestation 的 subject 为空或没有 sha256 digest，会被判为不匹配。

## 4. 验证选项与阈值解析

### 4.1 `CommonVerifyOptions`

原文件 `cmd/cosign/cli/options/verify.go` L28-48：

```go
type CommonVerifyOptions struct {
	Offline          bool // Force offline verification
	TSACertChainPath string
	IgnoreTlog       bool
	MaxWorkers       int
	// This is added to CommonVerifyOptions to provide a path to support
	// it for other verify options.
	ExperimentalOCI11     bool
	PrivateInfrastructure bool
	UseSignedTimestamps   bool
	NewBundleFormat       bool
	TrustedRootPath       string
	AllowCertificateChain bool
	// RekorThreshold is the minimum number of verified transparency log
	// entries. 0 skips transparency log verification.
	RekorThreshold int
	// TimestampThreshold is the minimum number of verified RFC3161 signed
	// timestamps. After ResolveThresholds, it is 0 unless
	// --timestamp-threshold was set explicitly.
	TimestampThreshold int
}
```

要点：

1. 结构体汇总通用验证选项：`Offline`、`TSACertChainPath`、`UseSignedTimestamps`、`IgnoreTlog`、`RekorThreshold`、`TimestampThreshold`、`MaxWorkers`、`TrustedRootPath`、`NewBundleFormat`、`AllowCertificateChain` 等。
2. 这些字段在 `verify`/`verify-attestation`/`verify-blob` 中被复制进 `CheckOpts`；`ResolveThresholds` 在 flag 解析后修正互斥关系与默认值（见 4.2）。
3. `MaxWorkers` 默认值由 `cosign.DefaultMaxWorkers` 决定（flag 定义处）；并发影响验证性能与请求时序，不改变密码学语义。

### 4.2 `ResolveThresholds`

原文件 `cmd/cosign/cli/options/verify.go` L113-147：

```go
func (o *CommonVerifyOptions) ResolveThresholds(flags *pflag.FlagSet) error {
	if o.RekorThreshold < 0 {
		return fmt.Errorf("--rekor-threshold must be at least 0")
	}
	if o.TimestampThreshold < 0 {
		return fmt.Errorf("--timestamp-threshold must be at least 0")
	}
	if o.PrivateInfrastructure && flags.Changed("rekor-threshold") && o.RekorThreshold > 0 {
		return fmt.Errorf("--private-infrastructure cannot be used with a non-zero --rekor-threshold")
	}
	if o.TSACertChainPath != "" && flags.Changed("timestamp-threshold") && o.TimestampThreshold == 0 {
		return fmt.Errorf("--timestamp-certificate-chain cannot be used with --timestamp-threshold=0")
	}

	if flags.Changed("rekor-threshold") {
		o.IgnoreTlog = o.RekorThreshold == 0
	} else if o.IgnoreTlog || o.PrivateInfrastructure {
		o.RekorThreshold = 0
	}
	if o.PrivateInfrastructure {
		o.IgnoreTlog = true
	}

	// When --timestamp-threshold is unset, keep the legacy behavior: signed
	// timestamps are verified if --use-signed-timestamps or
	// --timestamp-certificate-chain is set, or the bundle only has Rekor v2
	// entries, and non-bundle signatures without a timestamp are accepted.
	// A threshold of 0 in CheckOpts selects that behavior.
	if flags.Changed("timestamp-threshold") {
		o.UseSignedTimestamps = o.TimestampThreshold > 0
	} else {
		o.TimestampThreshold = 0
	}
	return nil
}
```

要点：

1. 负阈值直接报错（L113-118）；`private-infrastructure` 与显式正数 `rekor-threshold` 冲突（L120-122）；`timestamp-certificate-chain` 与显式 `timestamp-threshold=0` 冲突（L123-125）。
2. 显式设置 `rekor-threshold` 时，将 `IgnoreTlog` 写回为其是否为 0 的判定（L127-131）；`private-infrastructure` 置 `IgnoreTlog`（L132-134）；显式 `timestamp-threshold` 设置 `UseSignedTimestamps` 并写回字段（L138-140）。
3. 未显式设置 `timestamp-threshold` 时保持 `0` 并保留 legacy 行为（L141-145）；因此“默认值 1”只体现在 flag 帮助与某些新格式场景（如 `rekorV2Bundle` 对 v2-only bundle 自动启用 signed timestamps），不能简单按字段值理解。

### 4.3 `CertVerifyOptions`

原文件 `cmd/cosign/cli/options/certificate.go` L25-41：

```go
type CertVerifyOptions struct {
	Cert                         string
	CertIdentity                 string
	CertIdentityRegexp           string
	CertOidcIssuer               string
	CertOidcIssuerRegexp         string
	CertGithubWorkflowTrigger    string
	CertGithubWorkflowSha        string
	CertGithubWorkflowName       string
	CertGithubWorkflowRepository string
	CertGithubWorkflowRef        string
	CAIntermediates              string
	CARoots                      string
	CertChain                    string
	SCT                          string
	IgnoreSCT                    bool
}
```

要点：

1. `CertVerifyOptions` 保存证书/身份验证参数：`CertRef`、`CertIdentity`、`CertIdentityRegexp`、`CertOidcIssuer`、`CertOidcIssuerRegexp`、五个 GitHub workflow 扩展字段、CA roots/intermediates/certificate-chain、`IgnoreSCT` 等。
2. 这些字段最终映射到 `cosign.Identity` 和 `CheckOpts`；`Identities()`（见 4.4）负责在 keyless 模式下校验必填项并构造 `Identity` 列表。
3. `--certificate`/`--ca-roots`/`--ca-intermediates`/`--certificate-chain` 等 flag 在 `CheckSigstoreBundleUnsupportedOptions` 中可能被新格式拒绝（`cmd/cosign/cli/verify/common.go:46-70`），因此选项组合受格式限制。

### 4.4 `Identities()`

原文件 `cmd/cosign/cli/options/certificate.go` L125-133：

```go
func (o *CertVerifyOptions) Identities() ([]cosign.Identity, error) {
	if o.CertIdentity == "" && o.CertIdentityRegexp == "" {
		return nil, errors.New("--certificate-identity or --certificate-identity-regexp is required for verification in keyless mode")
	}
	if o.CertOidcIssuer == "" && o.CertOidcIssuerRegexp == "" {
		return nil, errors.New("--certificate-oidc-issuer or --certificate-oidc-issuer-regexp is required for verification in keyless mode")
	}
	return []cosign.Identity{{IssuerRegExp: o.CertOidcIssuerRegexp, Issuer: o.CertOidcIssuer, SubjectRegExp: o.CertIdentityRegexp, Subject: o.CertIdentity}}, nil
}
```

要点：

1. `Identities()` 要求至少提供 `--cert-identity` 或 `--cert-identity-regexp`，以及 `--cert-oidc-issuer` 或 `--cert-oidc-issuer-regexp`；缺失时报错并提示 keyless 验证需要这两类约束。
2. 返回单个 `cosign.Identity`（包含 Subject、Issuer、GitHub workflow 扩展等）；若同时给出等值与正则，优先级/冲突由字段解析逻辑决定（本页未展开全部 flag 解析）。
3. 该约束是防止 keyless 验证“任意证书都接受”的关键；如果提供 `--key`/`--sk`/`--certificate` 则 `Identities()` 不被调用（`verify.go:115-121`），验证语义转为公钥/证书校验。

## 5. `verify.go` 核心：verificationOptions、证书策略、日志校验与主流程

### 5.1 `verificationOptions`：legacy 配置到 sigstore-go 选项

原文件 `pkg/cosign/verify.go` L251-335：

```go
func (co *CheckOpts) verificationOptions() (trustedMaterial root.TrustedMaterial, verifierOptions []verify.VerifierOption, policyOptions []verify.PolicyOption, err error) {
	if co.TrustedMaterial == nil && co.SigVerifier == nil {
		return nil, nil, nil, fmt.Errorf("a trusted root is required for identity-based verification")
	}

	policyOptions = make([]verify.PolicyOption, 0)

	if len(co.Identities) > 0 {
		var sanMatcher verify.SubjectAlternativeNameMatcher
		var issuerMatcher verify.IssuerMatcher
		if len(co.Identities) > 1 {
			return nil, nil, nil, fmt.Errorf("unsupported: multiple identities are not supported at this time")
		}
		sanMatcher, err = verify.NewSANMatcher(co.Identities[0].Subject, co.Identities[0].SubjectRegExp)
		if err != nil {
			return nil, nil, nil, err
		}

		issuerMatcher, err = verify.NewIssuerMatcher(co.Identities[0].Issuer, co.Identities[0].IssuerRegExp)
		if err != nil {
			return nil, nil, nil, err
		}

		extensions := certificate.Extensions{
			GithubWorkflowTrigger:    co.CertGithubWorkflowTrigger,
			GithubWorkflowSHA:        co.CertGithubWorkflowSha,
			GithubWorkflowName:       co.CertGithubWorkflowName,
			GithubWorkflowRepository: co.CertGithubWorkflowRepository,
			GithubWorkflowRef:        co.CertGithubWorkflowRef,
		}

		certificateIdentities, err := verify.NewCertificateIdentity(sanMatcher, issuerMatcher, extensions)
		if err != nil {
			return nil, nil, nil, err
		}
		policyOptions = []verify.PolicyOption{verify.WithCertificateIdentity(certificateIdentities)}
	}

	// Wrap TrustedMaterial
	vTrustedMaterial := &verifyTrustedMaterial{TrustedMaterial: co.TrustedMaterial}

	verifierOptions = make([]verify.VerifierOption, 0)

	if co.SigVerifier != nil {
		// We are verifying with a public key
		policyOptions = append(policyOptions, verify.WithKey())
		newExpiringKey := root.NewExpiringKey(co.SigVerifier, time.Time{}, time.Time{})
		vTrustedMaterial.keyTrustedMaterial = root.NewTrustedPublicKeyMaterial(func(_ string) (root.TimeConstrainedVerifier, error) {
			return newExpiringKey, nil
		})
	} else { //nolint:gocritic
		// We are verifying with a certificate
		if !co.IgnoreSCT {
			verifierOptions = append(verifierOptions, verify.WithSignedCertificateTimestamps(1))
		}
	}

	if !co.IgnoreTlog {
		verifierOptions = append(verifierOptions, verify.WithTransparencyLog(co.rekorThreshold()))
		// If you aren't using a signed timestamp, use the time from the transparency log
		// to verify Fulcio certificates, or require no timestamp to verify a key.
		// For Rekor v2, a signed timestamp must be provided.
		if !co.useSignedTimestamps() {
			if co.SigVerifier == nil {
				verifierOptions = append(verifierOptions, verify.WithIntegratedTimestamps(1))
			} else {
				verifierOptions = append(verifierOptions, verify.WithNoObserverTimestamps())
			}
		}
	}
	if co.useSignedTimestamps() {
		verifierOptions = append(verifierOptions, verify.WithSignedTimestamps(co.timestampThreshold()))
	}
	// A time verification policy must be provided. Without a signed timestamp or integrated timestamp,
	// verify a certificate with the current time, or require no timestamp to verify a key.
	if co.IgnoreTlog && !co.useSignedTimestamps() {
		if co.SigVerifier == nil {
			verifierOptions = append(verifierOptions, verify.WithCurrentTime())
		} else {
			verifierOptions = append(verifierOptions, verify.WithNoObserverTimestamps())
		}
	}

	return vTrustedMaterial, verifierOptions, policyOptions, nil
}
```

要点：

1. 入口要求 `TrustedMaterial` 或 `SigVerifier` 至少一个（L252-254）；多个 `Identities` 报错（L261-263）；按 Identity 构造 SAN/Issuer 匹配器与 `NewCertificateIdentity` 并加入 `WithCertificateIdentity`（L264-286）。
2. 若提供 `SigVerifier`，加入 `WithKey` 与 `NewTrustedPublicKeyMaterial`（L294-300）；否则在非 `IgnoreSCT` 时加入 `WithSignedCertificateTimestamps(1)`（L303-305）。
3. `!IgnoreTlog` 时加入 `WithTransparencyLog(rekorThreshold)`（L308-309）；若未使用 signed timestamps：证书场景加 `WithIntegratedTimestamps(1)`，密钥场景加 `WithNoObserverTimestamps`（L315-317）。
4. 使用 signed timestamps 时加入 `WithSignedTimestamps(timestampThreshold)`（L321-323）；若 `IgnoreTlog` 且无 signed timestamps：证书场景用 `WithCurrentTime`，密钥场景用 `WithNoObserverTimestamps`（L326-330）。这些分支决定新格式验证的时间/透明日志要求。

### 5.2 `ValidateAndUnpackCertWithIntermediates`

原文件 `pkg/cosign/verify.go` L415-506：

```go
func ValidateAndUnpackCertWithIntermediates(cert *x509.Certificate, co *CheckOpts, intermediateCerts *x509.CertPool) (signature.Verifier, []*x509.Certificate, error) {
	verifier, err := signature.LoadVerifier(cert.PublicKey, crypto.SHA256)
	if err != nil {
		return nil, nil, fmt.Errorf("invalid certificate found on signature: %w", err)
	}

	// Handle certificates where the Subject Alternative Name is not set to a supported
	// GeneralName (RFC 5280 4.2.1.6). Go only supports DNS, IP addresses, email addresses,
	// or URIs as SANs. Fulcio can issue a certificate with an OtherName GeneralName, so
	// remove the unhandled critical SAN extension before verifying.
	if len(cert.UnhandledCriticalExtensions) > 0 {
		var unhandledExts []asn1.ObjectIdentifier
		for _, oid := range cert.UnhandledCriticalExtensions {
			if !oid.Equal(cryptoutils.SANOID) {
				unhandledExts = append(unhandledExts, oid)
			}
		}
		cert.UnhandledCriticalExtensions = unhandledExts
	}

	// Now verify the cert, then the signature.

	// If trusted root is available, use the verifiers from sigstore-go (preferred).
	var chains [][]*x509.Certificate
	if co.TrustedMaterial != nil {
		if chains, err = verify.VerifyLeafCertificate(cert.NotBefore, cert, co.TrustedMaterial); err != nil {
			return nil, nil, err
		}
	} else {
		// If the trusted root is not available, use the verifiers from cosign (legacy).
		chains, err = TrustedCert(cert, co.RootCerts, intermediateCerts)
		if err != nil {
			return nil, nil, err
		}
	}

	// handle if chains has more than one chain - grab first and print message
	if len(chains) > 1 {
		fmt.Fprintf(os.Stderr, "**Info** Multiple valid certificate chains found. Selecting the first for further verification.\n")
	}
	chain := chains[0]

	err = CheckCertificatePolicy(cert, co)
	if err != nil {
		return nil, nil, err
	}

	// If IgnoreSCT is set, skip the SCT check
	if co.IgnoreSCT {
		return &verifierWithCertChain{Verifier: verifier, cert: cert, chain: chains[0]}, chains[0], nil
	}
	contains, err := ContainsSCT(cert.Raw)
	if err != nil {
		return nil, nil, err
	}
	if !contains && len(co.SCT) == 0 {
		return nil, nil, &VerificationFailure{
			fmt.Errorf("certificate does not include required embedded SCT and no detached SCT was set"),
		}
	}

	// If trusted root is available and the SCT is embedded, use the verifiers from sigstore-go (preferred).
	if co.TrustedMaterial != nil && contains {
		if err := verify.VerifySignedCertificateTimestamp(chains, 1, co.TrustedMaterial); err != nil {
			return nil, nil, err
		}
		return &verifierWithCertChain{Verifier: verifier, cert: cert, chain: chain}, chain, nil
	}

	if len(chain) < 2 {
		return nil, nil, errors.New("certificate chain must contain at least a certificate and its issuer")
	}
	if contains {
		if err := VerifyEmbeddedSCT(context.Background(), chain, co.CTLogPubKeys); err != nil {
			return nil, nil, err
		}
		return &verifierWithCertChain{Verifier: verifier, cert: cert, chain: chain}, chain, nil
	}
	certPEM, err := cryptoutils.MarshalCertificateToPEM(chain[0])
	if err != nil {
		return nil, nil, err
	}
	chainPEM, err := cryptoutils.MarshalCertificatesToPEM(chain[1:])
	if err != nil {
		return nil, nil, err
	}
	if err := VerifySCT(context.Background(), certPEM, chainPEM, co.SCT, co.CTLogPubKeys); err != nil {
		return nil, nil, err
	}

	return &verifierWithCertChain{Verifier: verifier, cert: cert, chain: chain}, chain, nil
}
```

要点：

1. 先用 `LoadVerifier` 以 SHA-256 加载校验器（L416）；构造 `x509.VerifyOptions` 时去掉 `SANOID` 的 `UnhandledCriticalExtensions`（L425-433）。
2. 若存在 `TrustedMaterial`，调用 sigstore-go 的 `verify.VerifyLeafCertificate(cert.NotBefore, cert, intermediates)`（L439-442）；否则使用 `TrustedCert`（L445）。多条有效链时取第一条并写 stderr Info（L452-455）；随后调用 `CheckCertificatePolicy`（L457-460）。
3. SCT 校验：`IgnoreSCT` 为真直接跳过（L463-465）；证书含 SCT 且无分离 SCT 时报错（L466-474）；`TrustedMaterial` 且嵌入 SCT 时调用 `verify.VerifySignedCertificateTimestamp(chains, 1, TrustedMaterial)`（L477-482）；否则要求链长度≥2（L484-486），调用 `VerifyEmbeddedSCT`（L487-492）并对分离 SCT 调用 `VerifySCT`（L493-503）。
4. 静态观察：`TrustedMaterial` 路径的证书时间使用 `cert.NotBefore`（与 `TrustedCert` 类似，时间窗口由上层 `CheckExpiry` 或 sigstore-go 策略另行处理）；`SANOID` 关键扩展被移除是为了避免合法 SAN 证书因 critical 标记被 Go x509 拒绝。

### 5.3 `CheckCertificatePolicy`

原文件 `pkg/cosign/verify.go` L510-575：

```go
func CheckCertificatePolicy(cert *x509.Certificate, co *CheckOpts) error {
	ce := CertExtensions{Cert: cert}

	if err := validateCertExtensions(ce, co); err != nil {
		return err
	}
	oidcIssuer := ce.GetIssuer()
	sans := cryptoutils.GetSubjectAlternateNames(cert)
	// If there are identities given, go through them and if one of them
	// matches, call that good, otherwise, return an error.
	if len(co.Identities) > 0 {
		for _, identity := range co.Identities {
			issuerMatches := false
			switch {
			// Check the issuer first
			case identity.IssuerRegExp != "":
				if regex, err := regexp.Compile(identity.IssuerRegExp); err != nil {
					return fmt.Errorf("malformed issuer in identity: %s : %w", identity.IssuerRegExp, err)
				} else if regex.MatchString(oidcIssuer) {
					issuerMatches = true
				}
			case identity.Issuer != "":
				if identity.Issuer == oidcIssuer {
					issuerMatches = true
				}
			default:
				// No issuer constraint on this identity, so checks out
				issuerMatches = true
			}

			// Then the subject
			subjectMatches := false
			switch {
			case identity.SubjectRegExp != "":
				regex, err := regexp.Compile(identity.SubjectRegExp)
				if err != nil {
					return fmt.Errorf("malformed subject in identity: %s : %w", identity.SubjectRegExp, err)
				}
				for _, san := range sans {
					if regex.MatchString(san) {
						subjectMatches = true
						break
					}
				}
			case identity.Subject != "":
				for _, san := range sans {
					if san == identity.Subject {
						subjectMatches = true
						break
					}
				}
			default:
				// No subject constraint on this identity, so checks out
				subjectMatches = true
			}
			if subjectMatches && issuerMatches {
				// If both issuer / subject match, return verified
				return nil
			}
		}
		return &VerificationFailure{
			fmt.Errorf("none of the expected identities matched what was in the certificate, got subjects [%s] with issuer %s", strings.Join(sans, ", "), oidcIssuer),
		}
	}
	return nil
}
```

要点：

1. 先调用 `validateCertExtensions`（L577-618，本页未节选）比对五个 GitHub workflow 扩展；随后从证书 `CertExtensions.GetIssuer` 读取 issuer、读取 SANs（L516-517）。
2. 遍历 `Identities`：先按 issuer 的 regexp/等值/空约束匹配，再按 subject（SAN）的 regexp/等值/空约束匹配；任一 Identity 同时满足则通过。
3. 全部不匹配时报错 `none of the expected identities matched what was in the certificate`（L570-572）。因此 issuer 与 subject 的约束任一为空时都视为通配；若 `Identities` 为空列表，循环不执行直接失败（除非上层未调用该函数）。

### 5.4 `tlogValidateEntry`

原文件 `pkg/cosign/verify.go` L640-678：

```go
func tlogValidateEntry(ctx context.Context, client *client.Rekor, rekorPubKeys *TrustedTransparencyLogPubKeys, trustedMaterial root.TrustedMaterial,
	sig oci.Signature, pem []byte) (*models.LogEntryAnon, error) {
	b64sig, err := sig.Base64Signature()
	if err != nil {
		return nil, err
	}
	payload, err := sig.Payload()
	if err != nil {
		return nil, err
	}
	tlogEntries, err := FindTlogEntry(ctx, client, b64sig, payload, pem)
	if err != nil {
		return nil, err
	}
	if len(tlogEntries) == 0 {
		return nil, fmt.Errorf("no valid tlog entries found with proposed entry")
	}
	// Always return the earliest integrated entry. That
	// always suffices for verification of signature time.
	var earliestLogEntry models.LogEntryAnon
	var earliestLogEntryTime *time.Time
	entryVerificationErrs := make([]string, 0)
	for _, e := range tlogEntries {
		entry := e
		if err := VerifyTLogEntryOffline(ctx, &entry, rekorPubKeys, trustedMaterial); err != nil {
			entryVerificationErrs = append(entryVerificationErrs, err.Error())
			continue
		}
		entryTime := time.Unix(*entry.IntegratedTime, 0)
		if earliestLogEntryTime == nil || entryTime.Before(*earliestLogEntryTime) {
			earliestLogEntryTime = &entryTime
			earliestLogEntry = entry
		}
	}
	if earliestLogEntryTime == nil {
		return nil, fmt.Errorf("no valid tlog entries found %s", strings.Join(entryVerificationErrs, ", "))
	}
	return &earliestLogEntry, nil
}
```

要点：

1. 先把签名/载荷/公钥 PEM 交给 `FindTlogEntry`（`pkg/cosign/tlog.go:284-317`）搜索 Rekor 条目；若返回空则报错。
2. 逐条调用 `VerifyTLogEntryOffline`（传入 `TrustedMaterial` 或旧公钥集合）；成功条目中取最早的 `IntegratedTime` 作为可接受时间（L657-672）。
3. 若所有候选条目都验证失败，则合并各条目的错误返回；在线路径（`verifyInternal` 中 `!IgnoreTlog` 且无本地 bundle）依赖此函数。离线模式或 `IgnoreTlog` 不会走到这里。

### 5.5 `verifyInternal` 前半：阈值、时间戳、Rekor 与证书链

原文件 `pkg/cosign/verify.go` L872-975：

```go
func verifyInternal(ctx context.Context, sig oci.Signature, h v1.Hash,
	verifyFn signatureVerificationFn, attestation bool, co *CheckOpts) (
	bundleVerified bool, err error) {
	if err := co.checkLegacyThresholds(); err != nil {
		return false, err
	}

	var acceptableRFC3161Time, acceptableRekorBundleTime *time.Time // Timestamps for the signature we accept, or nil if not applicable.

	var acceptableRFC3161Timestamp *timestamp.Timestamp
	if co.useSignedTimestamps() {
		acceptableRFC3161Timestamp, err = verifyRFC3161Timestamp(sig, co, attestation)
		if err != nil {
			return false, fmt.Errorf("unable to verify RFC3161 timestamp bundle: %w", err)
		}
		if acceptableRFC3161Timestamp != nil {
			acceptableRFC3161Time = &acceptableRFC3161Timestamp.Time
		} else if co.TimestampThreshold > 0 {
			return false, &VerificationFailure{
				fmt.Errorf("signed timestamp threshold not met: 0 < %d", co.TimestampThreshold),
			}
		}
	}

	if !co.IgnoreTlog {
		bundleVerified, err = VerifyBundle(sig, co)
		if err != nil {
			return false, fmt.Errorf("error verifying bundle: %w", err)
		}

		if bundleVerified {
			// Update with the verified bundle's integrated time.
			t, err := getBundleIntegratedTime(sig)
			if err != nil {
				return false, fmt.Errorf("error getting bundle integrated time: %w", err)
			}
			acceptableRekorBundleTime = &t
		} else {
			// If the --offline flag was specified, fail here. bundleVerified returns false with
			// no error when there was no bundle provided.
			if co.Offline {
				return false, fmt.Errorf("offline verification failed")
			}

			// no Rekor client provided for an online lookup
			if co.RekorClient == nil {
				return false, fmt.Errorf("rekor client not provided for online verification")
			}

			pemBytes, err := keyBytes(sig, co)
			if err != nil {
				return false, err
			}

			e, err := tlogValidateEntry(ctx, co.RekorClient, co.RekorPubKeys, co.TrustedMaterial, sig, pemBytes)
			if err != nil {
				return false, err
			}
			t := time.Unix(*e.IntegratedTime, 0)
			acceptableRekorBundleTime = &t
			bundleVerified = true
		}
	}

	verifier := co.SigVerifier
	var verifierChain []*x509.Certificate
	if verifier == nil {
		// If we don't have a public key to check against, we can try a root cert.
		cert, err := sig.Cert()
		if err != nil {
			return false, err
		}
		if cert == nil {
			return false, &ErrNoCertificateFoundOnSignature{
				fmt.Errorf("no certificate found on signature"),
			}
		}
		// Create a certificate pool for intermediate CA certificates, excluding the root
		chain, err := sig.Chain()
		if err != nil {
			return false, err
		}
		// If there is no chain annotation present, we preserve the pools set in the CheckOpts.
		var pool *x509.CertPool
		if len(chain) > 1 {
			if co.IntermediateCerts == nil {
				// If the intermediate certs have not been loaded in by TUF
				pool = x509.NewCertPool()
				for _, cert := range chain[:len(chain)-1] {
					pool.AddCert(cert)
				}
			}
		}
		// In case pool is not set than set it from co.IntermediateCerts
		if pool == nil {
			pool = co.IntermediateCerts
		}
		verifier, chain, err = ValidateAndUnpackCertWithIntermediates(cert, co, pool)
		if err != nil {
			return false, err
		}
		// Remove the end-entity certificate from the chain, as that will come from sig.Cert()
		verifierChain = chain[1:]
	}
```

要点：

1. 入口先 `checkLegacyThresholds`（L875-877）；若启用 signed timestamps，调用 `verifyRFC3161Timestamp`，失败或阈值不满足时返回专用错误（L882-894）。
2. 若 `!IgnoreTlog`：调用 `VerifyBundle`（L896-900）；成功则用 `getBundleIntegratedTime` 取可接受 Rekor 时间（L902-908）；否则若 `Offline` 报 `offline verification failed`（L910-914），无 `RekorClient` 报错（L916-919），再取 `keyBytes` 并调用 `tlogValidateEntry`，设置时间与 `bundleVerified=true`（L921-933）。
3. 构建验签者：有 `SigVerifier` 直接用；否则取签名证书（缺失报 `ErrNoCertificateFoundOnSignature`），若证书链长度 >1 且 `IntermediateCerts` 为空，则用链中除根外的证书构建中间池，然后调用 `ValidateAndUnpackCertWithIntermediates`，最后从返回链中去掉叶证书（L936-975）。

### 5.6 `verifyInternal` 后半：加密验签、Claim 与过期检查

原文件 `pkg/cosign/verify.go` L977-1028：

```go
	// 1. Perform cryptographic verification of the signature using the certificate's public key.
	if err := verifyFn(ctx, verifier, sig); err != nil {
		return false, err
	}

	// We can't check annotations without claims, both require unmarshalling the payload.
	if co.ClaimVerifier != nil {
		if err := co.ClaimVerifier(sig, h, co.Annotations); err != nil {
			return false, err
		}
	}

	// 2. if a certificate was used, verify the certificate expiration against a time
	cert, err := sig.Cert()
	if err != nil {
		return false, err
	}
	if cert != nil {
		// use the provided Rekor bundle or RFC3161 timestamp to check certificate expiration
		expirationChecked := false

		if acceptableRFC3161Time != nil {
			// Verify the cert against the timestamp time.
			if err := CheckExpiry(cert, verifierChain, *acceptableRFC3161Time); err != nil {
				return false, fmt.Errorf("checking expiry on certificate with timestamp: %w", err)
			}
			expirationChecked = true
		}

		if acceptableRekorBundleTime != nil {
			if err := CheckExpiry(cert, verifierChain, *acceptableRekorBundleTime); err != nil {
				return false, fmt.Errorf("checking expiry on certificate with bundle: %w", err)
			}
			expirationChecked = true
		}

		// if no timestamp has been provided, use the current time
		if !expirationChecked {
			if err := CheckExpiry(cert, verifierChain, time.Now()); err != nil {
				// If certificate is expired and not signed timestamp was provided then error the following message. Otherwise throw an expiration error.
				if co.IgnoreTlog && acceptableRFC3161Time == nil {
					return false, &VerificationFailure{
						fmt.Errorf("expected a signed timestamp to verify an expired certificate"),
					}
				}
				return false, fmt.Errorf("checking expiry on certificate with bundle: %w", err)
			}
		}
	}

	return bundleVerified, nil
}
```

要点：

1. 调用 `verifyFn(ctx, verifier, sig)` 做密码学验签（镜像签名或 DSSE 证明的验证函数由调用方传入）；若 `ClaimVerifier` 非空，则检查镜像摘要/attestation subject 与注记（L982-987）。
2. 若证书存在，按 RFC3161 时间、Rekor 时间或当前时间调用 `CheckExpiry`（含 `verifierChain`）；`expirationChecked` 避免重复检查（L989-1025）。
3. 若没有可用时间戳/ReKor 时间而证书已过期，且 `IgnoreTlog` 为真、RFC3161 时间也为空，则返回专用错误 `expected a signed timestamp to verify an expired certificate`（L1017-1020）；其余过期错误附带 bundle 时间检查上下文。
4. 返回 `bundleVerified`（L1027）；该布尔值仅表示是否通过 Rekor bundle（本地或在线条目）验证，不代表策略通过或密钥/证书来源可信。

### 5.7 `CheckExpiry`

原文件 `pkg/cosign/verify.go` L1292-1323：

```go
func CheckExpiry(cert *x509.Certificate, issuingChain []*x509.Certificate, it time.Time) error {
	ft := func(t time.Time) string {
		return t.Format(time.RFC3339)
	}
	if cert.NotAfter.Before(it) {
		return &VerificationFailure{
			fmt.Errorf("certificate expired before observed time: %s is before %s",
				ft(cert.NotAfter), ft(it)),
		}
	}
	if cert.NotBefore.After(it) {
		return &VerificationFailure{
			fmt.Errorf("certificate was issued after observed time: %s is after %s",
				ft(cert.NotBefore), ft(it)),
		}
	}
	for _, c := range issuingChain {
		if c.NotAfter.Before(it) {
			return &VerificationFailure{
				fmt.Errorf("issuing CA certificate expired before observed time: %s is before %s",
					ft(c.NotAfter), ft(it)),
			}
		}
		if c.NotBefore.After(it) {
			return &VerificationFailure{
				fmt.Errorf("issuing CA certificate was issued after observed time: %s is after %s",
					ft(c.NotBefore), ft(it)),
			}
		}
	}
	return nil
}
```

要点：

1. 对叶证书检查 `NotAfter < it` 与 `NotBefore > it`，即验证参考时间 `it` 是否落在证书有效期内；若越界返回错误。
2. 对传入的 `issuingChain` 中每个证书做同样检查；这防止中间/根证书在签名时间已过期但仅检查叶证书时被忽略。
3. `it` 来自 RFC3161 时间、Rekor `integratedTime` 或 `time.Now()`；`getBundleIntegratedTime`（L1325-1333）在无 bundle 时返回 `time.Now()`。`TrustedCert` 本身用 `NotBefore` 且不检查时间，因此过期校验的正确性依赖调用链是否走到 `CheckExpiry`。

### 5.8 `VerifyBundle`

原文件 `pkg/cosign/verify.go` L1337-1423：

```go
func VerifyBundle(sig oci.Signature, co *CheckOpts) (bool, error) {
	bundle, err := sig.Bundle()
	if err != nil {
		return false, err
	} else if bundle == nil {
		return false, nil
	}

	if co.TrustedMaterial == nil && (co.RekorPubKeys == nil || co.RekorPubKeys.Keys == nil) {
		return false, errors.New("no trusted rekor public keys provided")
	}

	bundleBody, ok := bundle.Payload.Body.(string)
	if !ok {
		return false, errors.New("bundle payload body is not a string")
	}

	if err := compareSigs(bundleBody, sig); err != nil {
		return false, err
	}

	if err := comparePublicKey(bundleBody, sig, co); err != nil {
		return false, err
	}

	payload, err := sig.Payload()
	if err != nil {
		return false, fmt.Errorf("reading payload: %w", err)
	}
	signature, err := sig.Base64Signature()
	if err != nil {
		return false, fmt.Errorf("reading base64signature: %w", err)
	}

	alg, bundlehash, err := bundleHash(bundleBody, signature)
	if err != nil {
		return false, fmt.Errorf("computing bundle hash: %w", err)
	}
	h := sha256.Sum256(payload)
	payloadHash := hex.EncodeToString(h[:])

	if alg != "sha256" {
		return false, fmt.Errorf("unexpected algorithm: %q", alg)
	} else if bundlehash != payloadHash {
		return false, fmt.Errorf("matching bundle to payload: bundle=%q, payload=%q", bundlehash, payloadHash)
	}

	if co.TrustedMaterial != nil {
		payload := bundle.Payload
		logID, err := hex.DecodeString(payload.LogID)
		if err != nil {
			return false, fmt.Errorf("decoding log ID: %w", err)
		}
		body, _ := base64.StdEncoding.DecodeString(bundleBody)
		entry, err := tlog.NewEntry(body, payload.IntegratedTime, payload.LogIndex, logID, bundle.SignedEntryTimestamp, nil)
		if err != nil {
			return false, fmt.Errorf("converting tlog entry: %w", err)
		}
		if err := tlog.VerifySET(entry, co.TrustedMaterial.RekorLogs()); err != nil {
			return false, fmt.Errorf("verifying bundle with trusted root: %w", err)
		}

		return true, nil
	}
	// Make sure all the rekorPubKeys are ecsda.PublicKeys
	for k, v := range co.RekorPubKeys.Keys {
		if _, ok := v.PubKey.(*ecdsa.PublicKey); !ok {
			return false, fmt.Errorf("rekor Public key for LogID %s is not type ecdsa.PublicKey", k)
		}
	}

	pubKey, ok := co.RekorPubKeys.Keys[bundle.Payload.LogID]
	if !ok {
		return false, &VerificationFailure{
			fmt.Errorf("verifying bundle: rekor log public key not found for payload"),
		}
	}
	err = VerifySET(bundle.Payload, bundle.SignedEntryTimestamp, pubKey.PubKey.(*ecdsa.PublicKey))
	if err != nil {
		return false, err
	}
	if pubKey.Status != tuf.Active {
		fmt.Fprintf(os.Stderr, "**Info** Successfully verified Rekor entry using an expired verification key\n")
	}

	return true, nil
}
```

要点：

1. bundle 为空返回 `(false, nil)`；既无 `TrustedMaterial` 又无 `RekorPubKeys` 时报错（L1340-1343 附近）；比较签名与公钥（L1354、L1358）。
2. 把 bundle hash 与 payload 的 SHA-256 比对（L1371-1382）；有 `TrustedMaterial` 时用 `tlog.NewEntry` 包装并 `tlog.VerifySET`（L1384-1400）；否则逐旧式公钥按 LogID 查找并 `VerifySET`，过期 key 只输出 Info（L1401-1419）。
3. `VerifySET`（L1703-1724）把 JSON 做规范化后验签；它只验证 SET 本身，不包含 inclusion proof（见 `VerifyTLogEntryOffline` 的差异）。`VerifyBundle` 返回 `bundleVerified`，不负责证书有效期检查。

### 5.9 `TrustedCert`

原文件 `pkg/cosign/verify.go` L1726-1742：

```go
func TrustedCert(cert *x509.Certificate, roots *x509.CertPool, intermediates *x509.CertPool) ([][]*x509.Certificate, error) {
	chains, err := cert.Verify(x509.VerifyOptions{
		// THIS IS IMPORTANT: WE DO NOT CHECK TIMES HERE
		// THE CERTIFICATE IS TREATED AS TRUSTED FOREVER
		// WE CHECK THAT THE SIGNATURES WERE CREATED DURING THIS WINDOW
		CurrentTime:   cert.NotBefore,
		Roots:         roots,
		Intermediates: intermediates,
		KeyUsages: []x509.ExtKeyUsage{
			x509.ExtKeyUsageCodeSigning,
		},
	})
	if err != nil {
		return nil, fmt.Errorf("cert verification failed: %w. Check your TUF root (see cosign initialize) or set a custom root with env var SIGSTORE_ROOT_FILE", err)
	}
	return chains, nil
}
```

要点：

1. `TrustedCert` 使用 `x509.VerifyOptions{CurrentTime: cert.NotBefore}` 构造校验，并设置 `KeyUsages: []x509.ExtKeyUsage{x509.ExtKeyUsageCodeSigning}`；因此证书时间窗口在函数内部被“固定”为 `NotBefore`，不检查当前/签名时间。
2. 校验失败时错误信息会提示检查 TUF root 或 `SIGSTORE_ROOT_FILE`（L1739），说明其根证书池来自配置的信任根。
3. 该函数用于 `--certificate-chain` 校验（`cmd/cosign/cli/signcommon/common.go:360-391`）与 `ValidateAndUnpackCertWithIntermediates` 的 legacy 路径；若直接作为最终验证使用，必须额外执行有效期检查。静态观察，未运行验证。

## 6. 未覆盖范围与静态观察

- **未覆盖范围**：`pkg/cosign/tlog.go` 的 TLog 公钥注册/构造函数（L74-79、L402-419）与 `dsseEntry`/`intotoEntry`/`rekorEntry`/`rekorEntryHashAlgorithm`（L104-130、L172-202）仅概述；`pkg/cosign/ctlog.go` 的 `ctPublicKeyStr` 定义（L28）与 `init` 逻辑未单独节选；`pkg/cosign/fulcioverifier/ctutil/ctutil.go` 的 `LeafHashB64`/`LeafHash`/`VerifySCT`/`VerifySCTWithVerifier`（L39-45、L79-85、L113-120、L148-159）仅正文引用；`pkg/cosign/verify.go` 的 `Identity`/`CheckOpts`（L86-194）、`BundleOptions`/阈值方法（L197-248）、`verifyOCIAttestation`/`verifyOCISignature`/`verifierWithCertChain`（L349-401）、`validateCertExtensions`（L577-618）、`ValidateAndUnpackCertWithChain`（L623-638）、`VerifyImageSignatures`（L693-746）、`VerifyLocalImageSignatures`（L750-795）、`verifySignatures`（L797-863，含 L855 遗留标记注释未节选）、`keyBytes`（L1030-1051）、`VerifyImageAttestations`（L1137-1167）、`VerifyLocalImageAttestations`（L1172-1218）、`VerifyImageAttestation`（L1225-1288）、`getBundleIntegratedTime`（L1325-1333）、`VerifySET`（L1703-1724）、`correctAnnotations`（L1744-1751）、实验性 OCI 1.1 签名验证（L1755-1809）、`GetBundles`/`GetLocalBundles`（L1811-2026）与 `verifyImageAttestationsSigstoreBundle`（L2029-2116）未在本页节选（部分在阶段注释 05 节选）；`pkg/cosign/verify_bundle.go` 的 `VerifyNewBundle`（L25-43，含 L28 遗留标记注释）未节选；`pkg/cosign/verifiers.go` 的 `correctAnnotations` 调用关系已在 3.2/3.3 说明；`cmd/cosign/cli/options/verify.go` 的 `VerifyOptions`/`VerifyAttestationOptions`/`VerifyBlobOptions`（L150-387）与 `options/certificate.go` 的 flag 定义（L46-123）仅概述。
- **静态观察 1（`TrustedCert` 时间处理）**：`TrustedCert`（L1726-1742）以 `cert.NotBefore` 作为 `CurrentTime`，不检查证书有效期；有效期在 `verifyInternal`（L989-1025）经 `CheckExpiry`（L1292-1323）处理。若调用方直接复用 `TrustedCert` 而不执行 `CheckExpiry`，过期证书可能通过校验。
- **静态观察 2（Legacy 与新路径 SCT 差异）**：`ValidateAndUnpackCertWithIntermediates` 在 `TrustedMaterial` + 嵌入 SCT 时走 sigstore-go `VerifySignedCertificateTimestamp(chains, 1, TrustedMaterial)`（L477-482）；legacy 路径要求链长度≥2 并调用内部 `VerifyEmbeddedSCT`（L484-492）。两条路径对链长度/公钥来源的要求可能不同（未运行验证）。
- **静态观察 3（`IgnoreTlog` 与过期错误）**：`verifyInternal` 在证书过期且无可用时间戳时，若 `IgnoreTlog` 为真则返回专用错误 `expected a signed timestamp to verify an expired certificate`（L1017-1020），否则返回一般过期错误；`IgnoreTlog` 由 `ResolveThresholds` 与 `--insecure-ignore-tlog`/`--private-infrastructure`/`--rekor-threshold=0` 等共同影响（`cmd/cosign/cli/options/verify.go:113-147`）。
- **静态观察 4（`VerifyBundle` 证据范围）**：legacy `VerifyBundle` 仅校验 SET（`VerifySET` L1703-1724）与 bundle hash/payload 绑定，不含包含证明；带 inclusion proof 的条目需经 `VerifyTLogEntryOffline`（`pkg/cosign/tlog.go:321-400`）验证；`tlogValidateEntry`（L640-678）会要求包含证明并在所有候选失败时合并错误。
- **静态观察 5（`options/verify.go` 阈值语义）**：`--rekor-threshold` 默认 1 但 `ResolveThresholds` 仅在显式设置时将其 0 值反映到 `IgnoreTlog`（L127-131）；`--private-infrastructure` 置 `IgnoreTlog`（L132-134）；`--timestamp-threshold` 默认 1 但未显式设置时保持字段 0（L141-145），而 `rekorV2Bundle`（`verify_bundle.go:58-80`）对 v2-only 证书 bundle 自动启用 signed timestamps；`verify.go:240-248` 的 `checkLegacyThresholds` 在非 bundle 模式拒绝 >1 的阈值。阈值之间不是简单的数值叠加。
- **静态观察 6（`verificationOptions` 分支）**：`verificationOptions`（L251-335）在 `IgnoreTlog` 且无 signed timestamps 时按证书/公钥选择 `WithCurrentTime` 或 `WithNoObserverTimestamps`（L326-330）；在 `SigVerifier` 与证书同时存在时 legacy 路径有 `keyBytes` 的 `EqualKeys` 检查（L1042-1044），新路径则通过 `WithKey` 与 `NewTrustedPublicKeyMaterial` 处理，语义由外部 sigstore-go 决定（未归档）。
