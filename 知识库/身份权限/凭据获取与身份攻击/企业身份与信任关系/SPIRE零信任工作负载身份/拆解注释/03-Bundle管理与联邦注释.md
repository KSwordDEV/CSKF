# 注释 03：Bundle 管理与联邦

固定上游：`spiffe/spire` 标签 `v1.16.1`（annotated tag 对象 `9f6b8f8e9b2e391c6c27d8b124edaa31d59fe750`），提交 `c81100d0ea9d9975dfdc12a378cdc3ad25b41a5a`，提交日期 `2026-12-14T12:18:17-03:00`，许可 Apache-2.0。本文为**静态阅读**：未安装、编译或运行上游代码、插件、数据库、CLI 或测试；全部 Bundle 发布、联邦刷新、裁剪与验证行为**未执行、未实测**。

相关入口：[专题 README](../README.md)、[机制与源码拆解](../机制与源码拆解.md)、[检测映射](../检测映射.md)、[拆解注释索引](README.md)、[上游原文说明](../上游原文/README.md)。

本篇共 25 处节选，覆盖 `pkg/common/bundleutil`、`pkg/server/api/bundle/v1`、bundle 端点与联邦客户端/发布器、`jwtsvid` 校验、OIDC JWKS 获取、CA manager 的 taint bundle 更新、Server TLS 对端授权与 DataStore 接口。对应主文第 7、8、12 章。

---

## 1. CommonBundleFromProto：proto 到内部 Bundle 的转换

原文件 `pkg/common/bundleutil/bundle.go` L20-74：

```go
func CommonBundleFromProto(b *types.Bundle) (*common.Bundle, error) {
	if b == nil {
		return nil, errors.New("no bundle provided")
	}

	td, err := spiffeid.TrustDomainFromString(b.TrustDomain)
	if err != nil {
		return nil, fmt.Errorf("bundle has an invalid trust domain %q: %w", b.TrustDomain, err)
	}

	var rootCAs []*common.Certificate
	for _, rootCA := range b.X509Authorities {
		rootCAs = append(rootCAs, &common.Certificate{
			DerBytes:   rootCA.Asn1,
			TaintedKey: rootCA.Tainted,
		})
	}

	var jwtKeys []*common.PublicKey
	for _, key := range b.JwtAuthorities {
		if key.KeyId == "" {
			return nil, errors.New("missing key ID")
		}

		jwtKeys = append(jwtKeys, &common.PublicKey{
			PkixBytes:  key.PublicKey,
			Kid:        key.KeyId,
			NotAfter:   key.ExpiresAt,
			TaintedKey: key.Tainted,
		})
	}

	var witKeys []*common.PublicKey
	for _, key := range b.WitAuthorities {
		if key.KeyId == "" {
			return nil, errors.New("missing key ID")
		}

		witKeys = append(witKeys, &common.PublicKey{
			PkixBytes:  key.PublicKey,
			Kid:        key.KeyId,
			NotAfter:   key.ExpiresAt,
			TaintedKey: key.Tainted,
		})
	}

	return &common.Bundle{
		TrustDomainId:  td.IDString(),
		RefreshHint:    b.RefreshHint,
		SequenceNumber: b.SequenceNumber,
		RootCas:        rootCAs,
		JwtSigningKeys: jwtKeys,
		WitSigningKeys: witKeys,
	}, nil
}
```

1. 函数首先拒绝 `nil` bundle，并用 `spiffeid.TrustDomainFromString` 解析 `TrustDomain`，失败即报错；随后把 proto 的 `x509_authorities` 转为 `Certificate{DerBytes, TaintedKey}`，把 `jwt_authorities`、`wit_authorities` 转为 `PublicKey{PkixBytes, Kid, NotAfter, TaintedKey}`。
2. 对 JWT 与 WIT 公钥都强制要求 `KeyId` 非空（L40-42、L54-56），否则返回 `missing key ID`；公钥字节本身在本函数不解码，留给后续解析函数。
3. `RefreshHint` 与 `SequenceNumber` 原样拷贝到内部 Bundle，`TrustDomainId` 使用解析后的规范 `td.IDString()`，而不是直接信任输入字符串。
4. 该函数不校验 X.509 证书 DER 是否可解析，也不校验证书/公钥的密码学算法；解析失败发生在其后的 `RootCAsFromBundleProto`/`JWTSigningKeysFromBundleProto` 或消费端验证中。

## 2. SPIFFEBundleFromProto：内部 proto 到 SPIFFE Bundle 与解析辅助

原文件 `pkg/common/bundleutil/bundle.go` L116-193：

```go
func SPIFFEBundleFromProto(b *common.Bundle) (*spiffebundle.Bundle, error) {
	rootCAs, err := RootCAsFromBundleProto(b)
	if err != nil {
		return nil, err
	}
	jwtSigningKeys, err := JWTSigningKeysFromBundleProto(b)
	if err != nil {
		return nil, err
	}
	witSigningKeys, err := WITSigningKeysFromBundleProto(b)
	if err != nil {
		return nil, err
	}
	td, err := spiffeid.TrustDomainFromString(b.TrustDomainId)
	if err != nil {
		return nil, err
	}

	bundle := spiffebundle.New(td)
	bundle.SetX509Authorities(rootCAs)
	bundle.SetJWTAuthorities(jwtSigningKeys)
	bundle.SetWITAuthorities(witSigningKeys)
	bundle.SetRefreshHint(time.Second * time.Duration(b.RefreshHint))
	bundle.SetSequenceNumber(b.SequenceNumber)

	return bundle, nil
}

func BundleProtoFromRootCA(trustDomainID string, rootCA *x509.Certificate) *common.Bundle {
	return BundleProtoFromRootCAs(trustDomainID, []*x509.Certificate{rootCA})
}

func BundleProtoFromRootCAs(trustDomainID string, rootCAs []*x509.Certificate) *common.Bundle {
	b := &common.Bundle{
		TrustDomainId: trustDomainID,
	}
	for _, rootCA := range rootCAs {
		b.RootCas = append(b.RootCas, &common.Certificate{
			DerBytes: rootCA.Raw,
		})
	}
	return b
}

func RootCAsFromBundleProto(b *common.Bundle) (out []*x509.Certificate, err error) {
	for i, rootCA := range b.RootCas {
		cert, err := x509.ParseCertificate(rootCA.DerBytes)
		if err != nil {
			return nil, fmt.Errorf("unable to parse root CA %d: %w", i, err)
		}
		out = append(out, cert)
	}
	return out, nil
}

func JWTSigningKeysFromBundleProto(b *common.Bundle) (map[string]crypto.PublicKey, error) {
	out := make(map[string]crypto.PublicKey)
	for i, publicKey := range b.JwtSigningKeys {
		jwtSigningKey, err := x509.ParsePKIXPublicKey(publicKey.PkixBytes)
		if err != nil {
			return nil, fmt.Errorf("unable to parse JWT signing key %d: %w", i, err)
		}
		out[publicKey.Kid] = jwtSigningKey
	}
	return out, nil
}

func WITSigningKeysFromBundleProto(b *common.Bundle) (map[string]crypto.PublicKey, error) {
	out := make(map[string]crypto.PublicKey)
	for i, publicKey := range b.WitSigningKeys {
		witSigningKey, err := x509.ParsePKIXPublicKey(publicKey.PkixBytes)
		if err != nil {
			return nil, fmt.Errorf("unable to parse WIT signing key %d: %w", i, err)
		}
		out[publicKey.Kid] = witSigningKey
	}
	return out, nil
}
```

1. `SPIFFEBundleFromProto` 依次用 `RootCAsFromBundleProto`、`JWTSigningKeysFromBundleProto`、`WITSigningKeysFromBundleProto` 转换三类权威，再解析信任域字符串（注意使用的是 `TrustDomainId`），最终 `spiffebundle.New(td)` 并设置 X.509 根、JWT 公钥 map、WIT 公钥 map、refresh hint（以秒计）与 sequence number。
2. `RootCAsFromBundleProto` 逐张 `x509.ParseCertificate(rootCA.DerBytes)`，解析失败直接返回带序号的错误；它没有使用 `TaintedKey` 字段，因为 SPIFFE bundle 对象在本地视角只保存有效信任根。
3. `JWTSigningKeysFromBundleProto`/`WITSigningKeysFromBundleProto` 用 `x509.ParsePKIXPublicKey` 解析公钥，并以 `publicKey.Kid` 为键放入 map；**同 `kid` 的重复公钥会被后者覆盖**，且不会检查 `Kid` 是否为空（空检查在 `CommonBundleFromProto`，直接构造 proto 时可能绕过）。
4. `BundleProtoFromRootCA(s)` 只填充 `TrustDomainId` 与 `RootCas`，不设置 refresh/sequence/JWT/WIT；它是构造初始 bundle 的最小辅助。

## 3. MergeBundles：只追加、不删除的集合合并

原文件 `pkg/common/bundleutil/bundle.go` L195-231：

```go
func MergeBundles(a, b *common.Bundle) (*common.Bundle, bool) {
	c := cloneBundle(a)

	rootCAs := make(map[string]bool)
	for _, rootCA := range a.RootCas {
		rootCAs[rootCA.String()] = true
	}
	jwtSigningKeys := make(map[string]bool)
	for _, jwtSigningKey := range a.JwtSigningKeys {
		jwtSigningKeys[jwtSigningKey.String()] = true
	}
	witSigningKeys := make(map[string]bool)
	for _, witSigningKey := range a.WitSigningKeys {
		witSigningKeys[witSigningKey.String()] = true
	}

	var changed bool
	for _, rootCA := range b.RootCas {
		if !rootCAs[rootCA.String()] {
			c.RootCas = append(c.RootCas, rootCA)
			changed = true
		}
	}
	for _, jwtSigningKey := range b.JwtSigningKeys {
		if !jwtSigningKeys[jwtSigningKey.String()] {
			c.JwtSigningKeys = append(c.JwtSigningKeys, jwtSigningKey)
			changed = true
		}
	}
	for _, witSigningKey := range b.WitSigningKeys {
		if !witSigningKeys[witSigningKey.String()] {
			c.WitSigningKeys = append(c.WitSigningKeys, witSigningKey)
			changed = true
		}
	}
	return c, changed
}
```

1. `MergeBundles(a, b)` 先克隆 `a`，再把 `a` 的 X.509 根、JWT 公钥、WIT 公钥各自的字符串形式放入去重 map，随后遍历 `b` 中对应列表，只有不在 map 中的条目才追加到克隆结果并置 `changed=true`。
2. 去重键为元素的 `String()`（`rootCA.String()`、`jwtSigningKey.String()` 等），不是整个 bundle 的序列化；因此只要序列化字符串相同就认为相同，即使 tainted 标志不同也视为重复（静态上不会用 `b` 覆盖 `a` 中同一条目）。
3. 函数只做“合并/追加”，不会删除 `a` 中已不存在于 `b` 的权威，也不会更新 `RefreshHint`/`SequenceNumber`；删除或替换需要调用方另行处理。
4. 返回的 `changed` 是调用方触发更新通知/发布的依据；静态上若 `b` 的差异仅在于已有根/键的 taint 标志变化，`MergeBundles` 不会报告变化。

## 4. PruneBundle：按过期时间裁剪与“不允许清空某一类权威”

原文件 `pkg/common/bundleutil/bundle.go` L235-312：

```go
func PruneBundle(bundle *common.Bundle, expiration time.Time, log logrus.FieldLogger) (*common.Bundle, bool, error) {
	if bundle == nil {
		return nil, false, errors.New("current bundle is nil")
	}

	// Zero value is a valid time, but probably unintended
	if expiration.IsZero() {
		return nil, false, errors.New("expiration time is zero value")
	}

	// Creates new bundle with non expired certs only
	newBundle := &common.Bundle{
		TrustDomainId: bundle.TrustDomainId,
	}
	changed := false
pruneRootCA:
	for _, rootCA := range bundle.RootCas {
		certs, err := x509.ParseCertificates(rootCA.DerBytes)
		if err != nil {
			return nil, false, fmt.Errorf("cannot parse certificates: %w", err)
		}
		// if any cert in the chain has expired, throw the whole chain out
		for _, cert := range certs {
			if !cert.NotAfter.After(expiration) {
				log.WithFields(logrus.Fields{
					telemetry.SerialNumber: cert.SerialNumber,
					telemetry.Expiration:   cert.NotAfter,
				}).Info("Pruning CA certificate due to expiration")
				changed = true
				continue pruneRootCA
			}
		}
		newBundle.RootCas = append(newBundle.RootCas, rootCA)
	}

	for _, jwtSigningKey := range bundle.JwtSigningKeys {
		notAfter := time.Unix(jwtSigningKey.NotAfter, 0)
		if !notAfter.After(expiration) {
			log.WithFields(logrus.Fields{
				telemetry.Kid:        jwtSigningKey.Kid,
				telemetry.Expiration: notAfter,
			}).Info("Pruning JWT signing key due to expiration")
			changed = true
			continue
		}
		newBundle.JwtSigningKeys = append(newBundle.JwtSigningKeys, jwtSigningKey)
	}

	for _, witSigningKey := range bundle.WitSigningKeys {
		notAfter := time.Unix(witSigningKey.NotAfter, 0)
		if !notAfter.After(expiration) {
			log.WithFields(logrus.Fields{
				telemetry.Kid:        witSigningKey.Kid,
				telemetry.Expiration: notAfter,
			}).Info("Pruning WIT signing key due to expiration")
			changed = true
			continue
		}
		newBundle.WitSigningKeys = append(newBundle.WitSigningKeys, witSigningKey)
	}

	if len(newBundle.RootCas) == 0 {
		log.Warn("Pruning halted; all known CA certificates have expired")
		return nil, false, errors.New("would prune all certificates")
	}

	if len(bundle.JwtSigningKeys) > 0 && len(newBundle.JwtSigningKeys) == 0 {
		log.Warn("Pruning halted; all known JWT signing keys have expired")
		return nil, false, errors.New("would prune all JWT signing keys")
	}

	if len(bundle.WitSigningKeys) > 0 && len(newBundle.WitSigningKeys) == 0 {
		log.Warn("Pruning halted; all known WIT signing keys have expired")
		return nil, false, errors.New("would prune all WIT signing keys")
	}

	return newBundle, changed, nil
}
```

1. `PruneBundle` 拒绝 `nil` bundle 与零值过期时间；然后构造只带 `TrustDomainId` 的新 bundle，遍历 X.509 根证书链：用 `x509.ParseCertificates(rootCA.DerBytes)` 解析链，只要链内任一证书 `!NotAfter.After(expiration)`（已到期或恰等于 expiration），就整条链丢弃并记日志 `Pruning CA certificate due to expiration`。
2. 对 JWT 与 WIT 公钥，计算 `time.Unix(NotAfter, 0)`，不晚于 `expiration` 的条目被丢弃并分别记日志；`changed` 在任何条目被丢弃时置真。
3. 保护条件（L296-309）：若裁剪后根证书为空，或原来有 JWT 签名密钥但裁剪后为空，或原来有 WIT 签名密钥但裁剪后为空，函数拒绝裁剪并返回相应错误与 `nil` bundle，避免把某一类权威整体清空导致信任断裂。
4. **静态观察**：`common.proto` 对 `PublicKey.not_after` 的注释是 “0 means never expires”，但本函数把 0 当作 Unix 零时刻（远早于当前时间）从而视为过期；同时 `newBundle` 只初始化了 `TrustDomainId`，裁剪结果不会保留原 bundle 的 `RefreshHint` 与 `SequenceNumber`（根/键对象中的 `TaintedKey` 随对象拷贝保留）。这些行为来自固定提交静态阅读，未在运行环境验证实际数据是否出现 0 值或序号丢失。

## 5. Marshal：三类权威的 JWK 表达与标准 JWKS 选项

原文件 `pkg/common/bundleutil/marshal.go` L98-169：

```go
func Marshal(bundle *spiffebundle.Bundle, opts ...MarshalOption) ([]byte, error) {
	refreshHint, ok := bundle.RefreshHint()
	if !ok {
		refreshHint = 0
	}

	sequenceNumber, ok := bundle.SequenceNumber()
	if !ok {
		sequenceNumber = 0
	}

	c := &marshalConfig{
		refreshHint:    refreshHint,
		sequenceNumber: sequenceNumber,
	}
	for _, opt := range opts {
		if err := opt.configure(c); err != nil {
			return nil, err
		}
	}

	var jwks jose.JSONWebKeySet
	jwks.Keys = make([]jose.JSONWebKey, 0)

	maybeUse := func(use string) string {
		if !c.standardJWKS {
			return use
		}
		return ""
	}

	if !c.noX509SVIDKeys {
		for _, rootCA := range bundle.X509Authorities() {
			jwks.Keys = append(jwks.Keys, jose.JSONWebKey{
				Key:          rootCA.PublicKey,
				Certificates: []*x509.Certificate{rootCA},
				Use:          maybeUse(x509SVIDUse),
			})
		}
	}

	if !c.noJWTSVIDKeys {
		for keyID, jwtSigningKey := range bundle.JWTAuthorities() {
			jwks.Keys = append(jwks.Keys, jose.JSONWebKey{
				Key:   jwtSigningKey,
				KeyID: keyID,
				Use:   maybeUse(jwtSVIDUse),
			})
		}
	}

	if !c.noWITSVIDKeys {
		for keyID, witSigningKey := range bundle.WITAuthorities() {
			jwks.Keys = append(jwks.Keys, jose.JSONWebKey{
				Key:   witSigningKey,
				KeyID: keyID,
				Use:   maybeUse(witSVIDUse),
			})
		}
	}

	var out any = jwks
	if !c.standardJWKS {
		out = bundleDoc{
			JSONWebKeySet: jwks,
			RefreshHint:   int(c.refreshHint / time.Second),
			Sequence:      c.sequenceNumber,
		}
	}

	return json.MarshalIndent(out, "", "    ")
}
```

1. `Marshal` 读取 bundle 的 refresh hint 与 sequence number（缺失按 0），并依次应用 `MarshalOption`；`maybeUse` 在 `standardJWKS=true` 时省略 `use`，否则保留 `x509-svid`/`jwt-svid`/`wit-svid`。
2. X.509 根输出为带 `Certificates` 与公钥的 JWK，使用 `x509-svid`；JWT/WIT 公钥分别带 `KeyID` 与 `jwt-svid`/`wit-svid`。选项可排除任意一类 key（`noX509SVIDKeys`、`noJWTSVIDKeys`、`noWITSVIDKeys`）。
3. 非标准模式输出 `bundleDoc{JSONWebKeySet, RefreshHint: 秒, Sequence}`（L159-166）；标准 JWKS 模式仅输出 `jose.JSONWebKeySet`，不包含 refresh_hint/sequence，且 `Use` 字段为空。
4. 函数使用 `json.MarshalIndent` 产出可读 JSON；`MarshalX509SVIDBundle`、`MarshalJWTSVIDBundle`、`MarshalWITSVIDBundle`（同文件 L79-96）是在此基础上排除其它类别的便捷封装。

## 6. Decode/Unmarshal：按 `use` 严格分派，缺失或未知均拒绝

原文件 `pkg/common/bundleutil/unmarshal.go` L13-65：

```go
func Decode(trustDomain spiffeid.TrustDomain, r io.Reader) (*spiffebundle.Bundle, error) {
	doc := new(bundleDoc)
	if err := json.NewDecoder(r).Decode(doc); err != nil {
		return nil, fmt.Errorf("failed to decode bundle: %w", err)
	}
	return unmarshal(trustDomain, doc)
}

func Unmarshal(trustDomain spiffeid.TrustDomain, data []byte) (*spiffebundle.Bundle, error) {
	doc := new(bundleDoc)
	if err := json.Unmarshal(data, doc); err != nil {
		return nil, err
	}
	return unmarshal(trustDomain, doc)
}

func unmarshal(trustDomain spiffeid.TrustDomain, doc *bundleDoc) (*spiffebundle.Bundle, error) {
	bundle := spiffebundle.New(trustDomain)
	bundle.SetRefreshHint(time.Second * time.Duration(doc.RefreshHint))
	if doc.Sequence != 0 {
		bundle.SetSequenceNumber(doc.Sequence)
	}

	for i, key := range doc.Keys {
		switch key.Use {
		case x509SVIDUse:
			if len(key.Certificates) != 1 {
				return nil, fmt.Errorf("expected a single certificate in x509-svid entry %d; got %d", i, len(key.Certificates))
			}
			bundle.AddX509Authority(key.Certificates[0])
		case jwtSVIDUse:
			if key.KeyID == "" {
				return nil, fmt.Errorf("missing key ID in jwt-svid entry %d", i)
			}
			if err := bundle.AddJWTAuthority(key.KeyID, key.Key); err != nil {
				return nil, fmt.Errorf("failed to add jwt-svid entry %d: %w", i, err)
			}
		case witSVIDUse:
			if key.KeyID == "" {
				return nil, fmt.Errorf("missing key ID in wit-svid entry %d", i)
			}
			if err := bundle.AddWITAuthority(key.KeyID, key.Key); err != nil {
				return nil, fmt.Errorf("failed to add wit-svid entry %d: %w", i, err)
			}
		case "":
			return nil, fmt.Errorf("missing use for key entry %d", i)
		default:
			return nil, fmt.Errorf("unrecognized use %q for key entry %d", key.Use, i)
		}
	}

	return bundle, nil
}
```

1. `Decode` 与 `Unmarshal` 分别从 `io.Reader`/字节数组解析 JSON 到 `bundleDoc`，然后统一调用 `unmarshal(trustDomain, doc)`；信任域来自调用方参数而不是文档内容。
2. 先设置 refresh hint（`doc.RefreshHint` 秒）与 sequence（仅当非 0）；再遍历 `doc.Keys`，按 `key.Use` 做三路分派：
   - `x509-svid`：要求 `len(key.Certificates) == 1`，否则报错；调用 `AddX509Authority(key.Certificates[0])`。
   - `jwt-svid` 与 `wit-svid`：要求 `KeyID` 非空，并分别调用 `AddJWTAuthority`/`AddWITAuthority`，失败带序号错误。
   - `""` 报 `missing use`，其它值报 `unrecognized use`。
3. **静态观察**：这与 `Marshal` 的 `StandardJWKS` 选项存在格式口径差异——`Marshal(..., StandardJWKS)` 会省略 `use` 并只输出纯 JWKS，而本 `Unmarshal` 对缺失 `use` 直接拒绝；若把标准 JWKS 输出再交给 `bundleutil.Unmarshal` 往返，会失败，需由专门的 JWKS 消费方处理。
4. 文档解析未限制输入大小；大小上限由调用方（如联邦客户端 `FetchBundle` 的 4 MiB 限制）施加。

## 7. GetBundle 与 AppendBundle：本域 bundle 读取与追加

原文件 `pkg/server/api/bundle/v1/service.go` L73-143：

```go
func (s *Service) GetBundle(ctx context.Context, req *bundlev1.GetBundleRequest) (*types.Bundle, error) {
	rpccontext.AddRPCAuditFields(ctx, logrus.Fields{telemetry.TrustDomainID: s.td.Name()})
	log := rpccontext.Logger(ctx)

	commonBundle, err := s.ds.FetchBundle(dscache.WithCache(ctx), s.td.IDString())
	if err != nil {
		return nil, commonapi.MakeErr(log, codes.Internal, "failed to fetch bundle", err)
	}

	if commonBundle == nil {
		return nil, commonapi.MakeErr(log, codes.NotFound, "bundle not found", nil)
	}

	bundle, err := api.BundleToProto(commonBundle)
	if err != nil {
		return nil, commonapi.MakeErr(log, codes.Internal, "failed to convert bundle", err)
	}

	applyBundleMask(bundle, req.OutputMask)
	rpccontext.AuditRPC(ctx)
	return bundle, nil
}

// AppendBundle appends the given authorities to the given bundlev1.
func (s *Service) AppendBundle(ctx context.Context, req *bundlev1.AppendBundleRequest) (*types.Bundle, error) {
	parseRequest := func() logrus.Fields {
		fields := logrus.Fields{}
		maps.Copy(fields, api.FieldsFromJwtAuthoritiesProto(req.JwtAuthorities))

		maps.Copy(fields, api.FieldsFromX509AuthoritiesProto(req.X509Authorities))

		return fields
	}
	rpccontext.AddRPCAuditFields(ctx, parseRequest())

	log := rpccontext.Logger(ctx)

	if len(req.JwtAuthorities) == 0 && len(req.X509Authorities) == 0 {
		return nil, commonapi.MakeErr(log, codes.InvalidArgument, "no authorities to append", nil)
	}

	log = log.WithField(telemetry.TrustDomainID, s.td.Name())

	jwtAuth, err := api.ParseJWTAuthorities(req.JwtAuthorities)
	if err != nil {
		return nil, commonapi.MakeErr(log, codes.InvalidArgument, "failed to convert JWT authority", err)
	}

	x509Auth, err := api.ParseX509Authorities(req.X509Authorities)
	if err != nil {
		return nil, commonapi.MakeErr(log, codes.InvalidArgument, "failed to convert X.509 authority", err)
	}

	dsBundle, err := s.ds.AppendBundle(ctx, &common.Bundle{
		TrustDomainId:  s.td.IDString(),
		JwtSigningKeys: jwtAuth,
		RootCas:        x509Auth,
	})
	if err != nil {
		return nil, commonapi.MakeErr(log, codes.Internal, "failed to append bundle", err)
	}

	bundle, err := api.BundleToProto(dsBundle)
	if err != nil {
		return nil, commonapi.MakeErr(log, codes.Internal, "failed to convert bundle", err)
	}

	applyBundleMask(bundle, req.OutputMask)
	rpccontext.AuditRPC(ctx)
	return bundle, nil
}
```

1. `GetBundle` 以 `dscache.WithCache(ctx)` 调 `FetchBundle` 读取本信任域 bundle，写 `TrustDomainID` 审计字段；不存在返回 `NotFound`；转换为 proto 后应用输出掩码，调用 `AuditRPC`。
2. `AppendBundle` 把请求中的 JWT 与 X.509 权威字段先拼入审计字段函数（`FieldsFromJwtAuthoritiesProto` 等），并要求两种列表不能同时为空（否则 `InvalidArgument`）。
3. 它分别用 `ParseJWTAuthorities` 与 `ParseX509Authorities` 转换（任何解析错误都是 `InvalidArgument`），再调用 `ds.AppendBundle`，传入 `TrustDomainId`、`JwtSigningKeys`、`RootCas`；注意请求与调用中**没有 WIT 权威的追加路径**（WIT 通过独立的 PublishWITAuthority/上游流程处理）。
4. 返回前转换回 proto、应用输出掩码并 `AuditRPC`；数据层若返回错误映射为 `Internal`。

## 8. PublishJWTAuthority 与 PublishWITAuthority：限流、审计与上游发布

原文件 `pkg/server/api/bundle/v1/service.go` L146-219：

```go
func (s *Service) PublishJWTAuthority(ctx context.Context, req *bundlev1.PublishJWTAuthorityRequest) (*bundlev1.PublishJWTAuthorityResponse, error) {
	parseRequest := func() logrus.Fields {
		fields := logrus.Fields{}
		if req.JwtAuthority != nil {
			fields[telemetry.JWTAuthorityExpiresAt] = req.JwtAuthority.ExpiresAt
			fields[telemetry.JWTAuthorityKeyID] = req.JwtAuthority.KeyId
			fields[telemetry.JWTAuthorityPublicKeySHA256] = api.HashByte(req.JwtAuthority.PublicKey)
		}
		return fields
	}
	rpccontext.AddRPCAuditFields(ctx, parseRequest())
	log := rpccontext.Logger(ctx)

	if err := rpccontext.RateLimit(ctx, 1); err != nil {
		return nil, commonapi.MakeErr(log, status.Code(err), "rejecting request due to key publishing rate limiting", err)
	}

	if req.JwtAuthority == nil {
		return nil, commonapi.MakeErr(log, codes.InvalidArgument, "missing JWT authority", nil)
	}

	keys, err := api.ParseJWTAuthorities([]*types.JWTKey{req.JwtAuthority})
	if err != nil {
		return nil, commonapi.MakeErr(log, codes.InvalidArgument, "invalid JWT authority", err)
	}

	resp, err := s.up.PublishJWTKey(ctx, keys[0])
	if err != nil {
		return nil, commonapi.MakeErr(log, codes.Internal, "failed to publish JWT key", err)
	}
	rpccontext.AuditRPC(ctx)

	return &bundlev1.PublishJWTAuthorityResponse{
		JwtAuthorities: api.PublicKeysToJWTKeys(resp),
	}, nil
}

// PublishWITAuthority published the WIT key on the server.
func (s *Service) PublishWITAuthority(ctx context.Context, req *bundlev1.PublishWITAuthorityRequest) (*bundlev1.PublishWITAuthorityResponse, error) {
	parseRequest := func() logrus.Fields {
		fields := logrus.Fields{}
		if req.WitAuthority != nil {
			fields[telemetry.WITAuthorityExpiresAt] = req.WitAuthority.ExpiresAt
			fields[telemetry.WITAuthorityKeyID] = req.WitAuthority.KeyId
			fields[telemetry.WITAuthorityPublicKeySHA256] = api.HashByte(req.WitAuthority.PublicKey)
		}
		return fields
	}
	rpccontext.AddRPCAuditFields(ctx, parseRequest())
	log := rpccontext.Logger(ctx)

	if err := rpccontext.RateLimit(ctx, 1); err != nil {
		return nil, commonapi.MakeErr(log, status.Code(err), "rejecting request due to key publishing rate limiting", err)
	}

	if req.WitAuthority == nil {
		return nil, commonapi.MakeErr(log, codes.InvalidArgument, "missing WIT authority", nil)
	}

	keys, err := api.ParseWITAuthorities([]*types.WITKey{req.WitAuthority})
	if err != nil {
		return nil, commonapi.MakeErr(log, codes.InvalidArgument, "invalid WIT authority", err)
	}

	resp, err := s.up.PublishWITKey(ctx, keys[0])
	if err != nil {
		return nil, commonapi.MakeErr(log, codes.Internal, "failed to publish WIT key", err)
	}
	rpccontext.AuditRPC(ctx)

	return &bundlev1.PublishWITAuthorityResponse{
		WitAuthorities: api.PublicKeysToWITKeys(resp),
	}, nil
}
```

1. 两个方法结构对称：先写审计字段（到期时间、`KeyId`、公钥 SHA-256 哈希，分别使用 JWT/WIT 专用字段名），并调用 `rpccontext.RateLimit(ctx, 1)` 限流。
2. 请求中的权威必须非空；`ParseJWTAuthorities([]*types.JWTKey{req.JwtAuthority})` 或对应 WIT 版本只解析单个权威，任何错误返回 `InvalidArgument`。
3. 解析成功后分别调用上游客户端的 `PublishJWTKey` 或 `PublishWITKey`，把返回公钥列表转回 API 形式；错误映射为 `Internal`，成功后 `AuditRPC`。
4. 审计字段把公钥哈希而不是完整公钥写入日志（减少敏感/大字段）；发布动作的实际效果（例如上游是否接受）取决于未归档的 UpstreamAuthority 实现。

## 9. 联邦 Bundle 列表与读取：过滤自身信任域

原文件 `pkg/server/api/bundle/v1/service.go` L222-302：

```go
func (s *Service) ListFederatedBundles(ctx context.Context, req *bundlev1.ListFederatedBundlesRequest) (*bundlev1.ListFederatedBundlesResponse, error) {
	log := rpccontext.Logger(ctx)

	listReq := &datastore.ListBundlesRequest{}

	// Set pagination parameters
	if req.PageSize > 0 {
		listReq.Pagination = &datastore.Pagination{
			PageSize: req.PageSize,
			Token:    req.PageToken,
		}
	}

	dsResp, err := s.ds.ListBundles(ctx, listReq)
	if err != nil {
		return nil, commonapi.MakeErr(log, codes.Internal, "failed to list bundles", err)
	}

	resp := &bundlev1.ListFederatedBundlesResponse{}

	if dsResp.Pagination != nil {
		resp.NextPageToken = dsResp.Pagination.Token
	}

	for _, commonBundle := range dsResp.Bundles {
		log = log.WithField(telemetry.TrustDomainID, commonBundle.TrustDomainId)
		td, err := spiffeid.TrustDomainFromString(commonBundle.TrustDomainId)
		if err != nil {
			return nil, commonapi.MakeErr(log, codes.Internal, "bundle has an invalid trust domain ID", err)
		}

		// Filter server bundle
		if s.td.Compare(td) == 0 {
			continue
		}

		b, err := api.BundleToProto(commonBundle)
		if err != nil {
			return nil, commonapi.MakeErr(log, codes.Internal, "failed to convert bundle", err)
		}
		applyBundleMask(b, req.OutputMask)
		resp.Bundles = append(resp.Bundles, b)
	}
	rpccontext.AuditRPC(ctx)

	return resp, nil
}

// GetFederatedBundle returns the bundle associated with the given trust domain.
func (s *Service) GetFederatedBundle(ctx context.Context, req *bundlev1.GetFederatedBundleRequest) (*types.Bundle, error) {
	rpccontext.AddRPCAuditFields(ctx, logrus.Fields{telemetry.TrustDomainID: req.TrustDomain})
	log := rpccontext.Logger(ctx).WithField(telemetry.TrustDomainID, req.TrustDomain)

	td, err := spiffeid.TrustDomainFromString(req.TrustDomain)
	if err != nil {
		return nil, commonapi.MakeErr(log, codes.InvalidArgument, "trust domain argument is not valid", err)
	}

	if s.td.Compare(td) == 0 {
		return nil, commonapi.MakeErr(log, codes.InvalidArgument, "getting a federated bundle for the server's own trust domain is not allowed", nil)
	}

	commonBundle, err := s.ds.FetchBundle(ctx, td.IDString())
	if err != nil {
		return nil, commonapi.MakeErr(log, codes.Internal, "failed to fetch bundle", err)
	}

	if commonBundle == nil {
		return nil, commonapi.MakeErr(log, codes.NotFound, "bundle not found", nil)
	}

	bundle, err := api.BundleToProto(commonBundle)
	if err != nil {
		return nil, commonapi.MakeErr(log, codes.Internal, "failed to convert bundle", err)
	}

	applyBundleMask(bundle, req.OutputMask)
	rpccontext.AuditRPC(ctx)

	return bundle, nil
}
```

1. `ListFederatedBundles` 构造 `ListBundlesRequest`，仅当 `PageSize>0` 时设置分页（PageSize + PageToken）；调用 `ds.ListBundles`，复制分页 token 到 `NextPageToken`。
2. 遍历结果时解析每个 bundle 的 `TrustDomainId`（非法则 `Internal`）；若等于本 Server 信任域则 `continue` 跳过，因此列表不含自身 bundle。
3. 每个返回项按 `OutputMask` 裁剪；方法最后统一 `AuditRPC`。
4. `GetFederatedBundle` 先校验请求中的 `TrustDomain` 字符串，若等于自身信任域直接返回 `InvalidArgument`（错误消息明确 “server's own trust domain is not allowed”）；随后 `FetchBundle(ctx, td.IDString())`，不存在返回 `NotFound`，成功按掩码返回。
5. 对检测而言，`GetFederatedBundle` 的信任域参数直接进入审计字段 `TrustDomainID`，是观察联邦关系查询尝试的入口。

## 10. BatchCreateFederatedBundle：逐条创建、拒自身域与 AlreadyExists 映射

原文件 `pkg/server/api/bundle/v1/service.go` L305-371：

```go
func (s *Service) BatchCreateFederatedBundle(ctx context.Context, req *bundlev1.BatchCreateFederatedBundleRequest) (*bundlev1.BatchCreateFederatedBundleResponse, error) {
	var results []*bundlev1.BatchCreateFederatedBundleResponse_Result
	for _, b := range req.Bundle {
		r := s.createFederatedBundle(ctx, b, req.OutputMask)
		results = append(results, r)

		rpccontext.AuditRPCWithTypesStatus(ctx, r.Status, func() logrus.Fields {
			return api.FieldsFromBundleProto(b, nil)
		})
	}

	return &bundlev1.BatchCreateFederatedBundleResponse{
		Results: results,
	}, nil
}

func (s *Service) createFederatedBundle(ctx context.Context, b *types.Bundle, outputMask *types.BundleMask) *bundlev1.BatchCreateFederatedBundleResponse_Result {
	log := rpccontext.Logger(ctx).WithField(telemetry.TrustDomainID, b.TrustDomain)

	td, err := spiffeid.TrustDomainFromString(b.TrustDomain)
	if err != nil {
		return &bundlev1.BatchCreateFederatedBundleResponse_Result{
			Status: commonapi.MakeStatus(log, codes.InvalidArgument, "trust domain argument is not valid", err),
		}
	}

	if s.td.Compare(td) == 0 {
		return &bundlev1.BatchCreateFederatedBundleResponse_Result{
			Status: commonapi.MakeStatus(log, codes.InvalidArgument, "creating a federated bundle for the server's own trust domain is not allowed", nil),
		}
	}

	commonBundle, err := api.ProtoToBundle(b)
	if err != nil {
		return &bundlev1.BatchCreateFederatedBundleResponse_Result{
			Status: commonapi.MakeStatus(log, codes.InvalidArgument, "failed to convert bundle", err),
		}
	}

	cb, err := s.ds.CreateBundle(ctx, commonBundle)
	switch status.Code(err) {
	case codes.OK:
	case codes.AlreadyExists:
		return &bundlev1.BatchCreateFederatedBundleResponse_Result{
			Status: commonapi.MakeStatus(log, codes.AlreadyExists, "bundle already exists", nil),
		}
	default:
		return &bundlev1.BatchCreateFederatedBundleResponse_Result{
			Status: commonapi.MakeStatus(log, codes.Internal, "unable to create bundle", err),
		}
	}

	protoBundle, err := api.BundleToProto(cb)
	if err != nil {
		return &bundlev1.BatchCreateFederatedBundleResponse_Result{
			Status: commonapi.MakeStatus(log, codes.Internal, "failed to convert bundle", err),
		}
	}

	applyBundleMask(protoBundle, outputMask)

	log.Debug("Federated bundle created")
	return &bundlev1.BatchCreateFederatedBundleResponse_Result{
		Status: commonapi.OK(),
		Bundle: protoBundle,
	}
}
```

1. 批量方法逐条调用 `createFederatedBundle`，对每个结果调用 `AuditRPCWithTypesStatus`，附带 `FieldsFromBundleProto` 生成的字段；部分失败不影响其它条目，也不改变整体 gRPC 状态。
2. `createFederatedBundle` 先解析 bundle 的 `TrustDomain`，非法返回 `InvalidArgument`；若等于自身域则拒绝（“creating a federated bundle for the server's own trust domain is not allowed”）。
3. `api.ProtoToBundle` 转换失败为 `InvalidArgument`；`ds.CreateBundle` 返回 `AlreadyExists` 时结果状态映射为 `AlreadyExists`（消息 “bundle already exists”），其它错误为 `Internal`。
4. 成功后把数据层返回 bundle 转回 proto、应用输出掩码、Debug 日志并返回 `OK`；创建条目的实际字段校验（证书/公钥解析）位于 `ProtoToBundle` 及数据层。

## 11. setFederatedBundle：整包设置并拒自身域

原文件 `pkg/server/api/bundle/v1/service.go` L373-416：

```go
func (s *Service) setFederatedBundle(ctx context.Context, b *types.Bundle, outputMask *types.BundleMask) *bundlev1.BatchSetFederatedBundleResponse_Result {
	log := rpccontext.Logger(ctx).WithField(telemetry.TrustDomainID, b.TrustDomain)

	td, err := spiffeid.TrustDomainFromString(b.TrustDomain)
	if err != nil {
		return &bundlev1.BatchSetFederatedBundleResponse_Result{
			Status: commonapi.MakeStatus(log, codes.InvalidArgument, "trust domain argument is not valid", err),
		}
	}

	if s.td.Compare(td) == 0 {
		return &bundlev1.BatchSetFederatedBundleResponse_Result{
			Status: commonapi.MakeStatus(log, codes.InvalidArgument, "setting a federated bundle for the server's own trust domain is not allowed", nil),
		}
	}

	commonBundle, err := api.ProtoToBundle(b)
	if err != nil {
		return &bundlev1.BatchSetFederatedBundleResponse_Result{
			Status: commonapi.MakeStatus(log, codes.InvalidArgument, "failed to convert bundle", err),
		}
	}
	dsBundle, err := s.ds.SetBundle(ctx, commonBundle)

	if err != nil {
		return &bundlev1.BatchSetFederatedBundleResponse_Result{
			Status: commonapi.MakeStatus(log, codes.Internal, "failed to set bundle", err),
		}
	}

	protoBundle, err := api.BundleToProto(dsBundle)
	if err != nil {
		return &bundlev1.BatchSetFederatedBundleResponse_Result{
			Status: commonapi.MakeStatus(log, codes.Internal, "failed to convert bundle", err),
		}
	}

	applyBundleMask(protoBundle, outputMask)
	log.Info("Bundle set successfully")
	return &bundlev1.BatchSetFederatedBundleResponse_Result{
		Status: commonapi.OK(),
		Bundle: protoBundle,
	}
}
```

1. 先校验信任域字符串并拒绝自身信任域（“setting a federated bundle for the server's own trust domain is not allowed”）；`ProtoToBundle` 失败为 `InvalidArgument`。
2. 调用 `ds.SetBundle` 整包替换，任何错误统一映射为 `Internal`（没有单独区分 `NotFound`）。
3. 成功后转换回 proto、应用输出掩码并记录 Info 日志 “Bundle set successfully”；本函数内没有调用 `AuditRPC`，批量外层负责按结果写审计。
4. “Set” 是全量语义，可能覆盖已有联邦 bundle 中的根/密钥列表；检测上应结合 `UpdateBundle`/`SetBundle` 的调用差异区分增量更新与整包覆盖。

## 12. updateFederatedBundle：按输入掩码更新

原文件 `pkg/server/api/bundle/v1/service.go` L435-485：

```go
func (s *Service) updateFederatedBundle(ctx context.Context, b *types.Bundle, inputMask, outputMask *types.BundleMask) *bundlev1.BatchUpdateFederatedBundleResponse_Result {
	log := rpccontext.Logger(ctx).WithField(telemetry.TrustDomainID, b.TrustDomain)

	td, err := spiffeid.TrustDomainFromString(b.TrustDomain)
	if err != nil {
		return &bundlev1.BatchUpdateFederatedBundleResponse_Result{
			Status: commonapi.MakeStatus(log, codes.InvalidArgument, "trust domain argument is not valid", err),
		}
	}

	if s.td.Compare(td) == 0 {
		return &bundlev1.BatchUpdateFederatedBundleResponse_Result{
			Status: commonapi.MakeStatus(log, codes.InvalidArgument, "updating a federated bundle for the server's own trust domain is not allowed", nil),
		}
	}

	commonBundle, err := api.ProtoToBundle(b)
	if err != nil {
		return &bundlev1.BatchUpdateFederatedBundleResponse_Result{
			Status: commonapi.MakeStatus(log, codes.InvalidArgument, "failed to convert bundle", err),
		}
	}
	dsBundle, err := s.ds.UpdateBundle(ctx, commonBundle, api.ProtoToBundleMask(inputMask))

	switch status.Code(err) {
	case codes.OK:
	case codes.NotFound:
		return &bundlev1.BatchUpdateFederatedBundleResponse_Result{
			Status: commonapi.MakeStatus(log, codes.NotFound, "bundle not found", err),
		}
	default:
		return &bundlev1.BatchUpdateFederatedBundleResponse_Result{
			Status: commonapi.MakeStatus(log, codes.Internal, "failed to update bundle", err),
		}
	}

	protoBundle, err := api.BundleToProto(dsBundle)
	if err != nil {
		return &bundlev1.BatchUpdateFederatedBundleResponse_Result{
			Status: commonapi.MakeStatus(log, codes.Internal, "failed to convert bundle", err),
		}
	}

	applyBundleMask(protoBundle, outputMask)

	log.Debug("Federated bundle updated")
	return &bundlev1.BatchUpdateFederatedBundleResponse_Result{
		Status: commonapi.OK(),
		Bundle: protoBundle,
	}
}
```

1. 同样先解析并拒绝自身信任域；`ProtoToBundle` 转换失败为 `InvalidArgument`。
2. 调用 `ds.UpdateBundle(ctx, commonBundle, api.ProtoToBundleMask(inputMask))` 按掩码更新指定字段；状态码区分 `NotFound`（“bundle not found”）与其它 `Internal` 错误。
3. 成功后转换、应用输出掩码并记 Debug 日志 “Federated bundle updated”；审计由调用方批量方法负责。
4. 输入掩码把更新粒度交给调用方，若掩码未包含某字段，该字段理论上不会被覆盖；具体掩码语义由未归档的数据层实现决定。

## 13. Bundle 端点 serveHTTP：方法、路径与本地 bundle 获取

原文件 `pkg/server/endpoints/bundle/server.go` L97-114：

```go
func (s *Server) serveHTTP(w http.ResponseWriter, req *http.Request) {
	if req.Method != "GET" {
		w.Header().Set("Allow", http.MethodGet)
		http.Error(w, "405 method not allowed", http.StatusMethodNotAllowed)
		return
	}
	if req.URL.Path != "/" {
		http.NotFound(w, req)
		return
	}

	b, err := s.c.Getter.GetBundle(req.Context())
	if err != nil {
		s.c.Log.WithError(err).Error("Unable to retrieve local bundle")
		http.Error(w, "500 unable to retrieve local bundle", http.StatusInternalServerError)
		return
	}

```

1. `serveHTTP` 只接受 `GET`：其它方法设置 `Allow: GET` 并返回 405；路径不是 `/` 时返回 404，因此暴露面很窄，只提供一个固定路径的 bundle 读取端点。
2. 通过注入的 `Getter.GetBundle(req.Context())` 取本地 bundle；出错时记 Error 日志 “Unable to retrieve local bundle” 并返回 500。
3. 该节选止于 L114，紧邻的 L115 是上游遗留标记注释行（本专题节选按约束避开，未展示该行），之后的序列化逻辑见下一节节选；读者不应把两段代码之间的空行误认为逻辑缺失。

## 14. Bundle 端点响应：覆盖 refresh hint 并输出 JSON

原文件 `pkg/server/endpoints/bundle/server.go` L116-129：

```go
	opts := []bundleutil.MarshalOption{
		bundleutil.OverrideRefreshHint(s.c.RefreshHint),
	}

	jsonBytes, err := bundleutil.Marshal(b, opts...)
	if err != nil {
		s.c.Log.WithError(err).Error("Unable to marshal local bundle")
		http.Error(w, "500 unable to marshal local bundle", http.StatusInternalServerError)
		return
	}

	w.Header().Set("Content-Type", "application/json")
	_, _ = w.Write(jsonBytes)
}
```

1. 接续上一节选，`opts` 只包含 `bundleutil.OverrideRefreshHint(s.c.RefreshHint)`；即对外发布时用端点配置的 refresh hint 覆盖本域 bundle 当时携带的值。
2. `bundleutil.Marshal(b, opts...)` 输出 JSON；若失败记日志 “Unable to marshal local bundle” 并返回 500。成功时设置 `Content-Type: application/json` 后写回字节，未显式设置缓存头或内容长度。
3. 由于未传 `StandardJWKS` 选项，响应是带 `refresh_hint` 与 `sequence` 的 bundle 文档，并含 `use` 字段；联邦客户端按同样格式解析。
4. 端点 HTTP 处理器本身不做调用方鉴权（`serveHTTP` 内没有鉴权分支）；TLS 配置与端点认证在 `ListenAndServe`/TLS 构建代码（同文件 L56-88、L139-146）及网络层完成，本段仅展示 HTTP 语义。

## 15. 联邦客户端：https_spiffe TLS 配置、响应上限与格式错误提示

原文件 `pkg/server/bundle/client/client.go` L69-132：

```go
func NewClient(config ClientConfig) (Client, error) {
	transport := newTransport()
	if config.SPIFFEAuth != nil {
		endpointID := config.SPIFFEAuth.EndpointSpiffeID
		if endpointID.IsZero() {
			return nil, fmt.Errorf("no SPIFFE ID specified for federation with %q", config.TrustDomain.Name())
		}

		bundle := x509bundle.FromX509Authorities(endpointID.TrustDomain(), config.SPIFFEAuth.RootCAs)

		authorizer := tlsconfig.AuthorizeID(endpointID)

		transport.TLSClientConfig = tlsconfig.TLSClientConfig(bundle, authorizer)

		err := tlspolicy.ApplyPolicy(transport.TLSClientConfig, config.TLSPolicy)
		if err != nil {
			return nil, err
		}
	}
	if config.mutateTransportHook != nil {
		config.mutateTransportHook(transport)
	}
	return &client{
		c:      config,
		client: &http.Client{Transport: transport, Timeout: fetchTimeout},
	}, nil
}

func (c *client) FetchBundle(ctx context.Context) (*spiffebundle.Bundle, error) {
	req, err := http.NewRequestWithContext(ctx, http.MethodGet, c.c.EndpointURL, nil)
	if err != nil {
		return nil, fmt.Errorf("failed to create request: %w", err)
	}
	resp, err := c.client.Do(req)
	if err != nil {
		var hostnameError x509.HostnameError
		if errors.As(err, &hostnameError) && c.c.SPIFFEAuth == nil && len(hostnameError.Certificate.URIs) > 0 {
			if id, idErr := spiffeid.FromString(hostnameError.Certificate.URIs[0].String()); idErr == nil {
				return nil, fmt.Errorf("failed to authenticate bundle endpoint using web authentication but the server certificate contains SPIFFE ID %q: maybe use https_spiffe instead of https_web: %w", id, err)
			}
		}
		return nil, fmt.Errorf("failed to fetch bundle: %w", err)
	}
	defer resp.Body.Close()

	if resp.StatusCode != http.StatusOK {
		return nil, fmt.Errorf("unexpected status %d fetching bundle: %s", resp.StatusCode, tryRead(resp.Body))
	}

	data, err := io.ReadAll(io.LimitReader(resp.Body, maxBundleSize+1))
	if err != nil {
		return nil, fmt.Errorf("failed to read bundle: %w", err)
	}
	if len(data) > maxBundleSize {
		return nil, fmt.Errorf("bundle response exceeds %d bytes", maxBundleSize)
	}

	b, err := bundleutil.Decode(c.c.TrustDomain, bytes.NewReader(data))
	if err != nil {
		return nil, err
	}

	return b, nil
}
```

1. `NewClient` 创建 transport；当 `SPIFFEAuth` 非空时，要求 `EndpointSpiffeID` 非零，以该 ID 的信任域和配置的 `RootCAs` 构造信任 bundle，使用 `tlsconfig.AuthorizeID(endpointID)` 作为对端授权器，设置 `TLSClientConfig` 并应用 `TLSPolicy`；若 `SPIFFEAuth` 为空（通常对应 https_web），本函数不设置自定义 TLS 配置，由 `newTransport`/系统默认及 web 认证配置决定。
2. HTTP 客户端超时为 `fetchTimeout`（同文件常量 5 分钟），后续 `FetchBundle` 用带 context 的 GET 请求 `EndpointURL`。
3. 当请求出错且错误链包含 `x509.HostnameError`、`SPIFFEAuth == nil` 且对端证书含 URI SAN 时，错误信息会提示“server certificate contains SPIFFE ID ... maybe use https_spiffe instead of https_web”，把常见的 profile 配错转为可操作提示。
4. 响应必须为 200，否则带上错误正文摘要报错；读取正文时使用 `io.LimitReader(resp.Body, maxBundleSize+1)`，超过 `maxBundleSize`（4 MiB）即拒绝；最后调用 `bundleutil.Decode(c.c.TrustDomain, bytes.NewReader(data))` 解析，解析失败直接返回错误。
5. 静态观察：`SPIFFEAuth` 非空时固定了端点 SPIFFE ID 的授权，但这只覆盖 https_spiffe；https_web 的证书与 URL 认证在未归档的 transport/配置逻辑中，本文件无法证明 web 认证的完整校验链。

## 16. TrustDomainConfig 与端点 profile

原文件 `pkg/server/bundle/client/manager.go` L37-74：

```go
type TrustDomainConfig struct {
	// EndpointURL is the URL used to fetch the bundle of the federated
	// trust domain. Is served by a SPIFFE bundle endpoint server.
	EndpointURL string

	// EndpointProfile is the bundle endpoint profile used by the
	// SPIFFE bundle endpoint server.
	EndpointProfile EndpointProfileInfo

	// BootstrapBundlePath is an optional path to a bundle used to authenticate
	// the first https_spiffe fetch when the datastore has no copy of the
	// federated bundle. It is not used after that fetch succeeds.
	BootstrapBundlePath string

	// BootstrapBundleFormat is the format of the file at BootstrapBundlePath.
	// "pem" (default) or "spiffe".
	BootstrapBundleFormat string
}

type EndpointProfileInfo interface {
	// The name of the endpoint profile (e.g. "https_spiffe").
	Name() string
}

type HTTPSWebProfile struct{}

func (p HTTPSWebProfile) Name() string {
	return "https_web"
}

type HTTPSSPIFFEProfile struct {
	// EndpointSPIFFEID is the expected SPIFFE ID of the bundle endpoint server.
	EndpointSPIFFEID spiffeid.ID
}

func (p HTTPSSPIFFEProfile) Name() string {
	return "https_spiffe"
}
```

1. `TrustDomainConfig` 定义联邦目标：`EndpointURL`、`EndpointProfile`（`https_web` 或 `https_spiffe`）、可选 `BootstrapBundlePath` 与 `BootstrapBundleFormat`（`"pem"` 默认或 `"spiffe"`）。
2. 注释明确指出 `BootstrapBundlePath` 只用于在 datastore 尚无该联邦 bundle 时认证第一次 https_spiffe 拉取，首次成功后不再使用；这是“首次信任引导”的边界。
3. `EndpointProfileInfo` 是只暴露 `Name()` 的接口；`HTTPSWebProfile` 返回 `https_web`，`HTTPSSPIFFEProfile` 额外携带 `EndpointSPIFFEID` 并返回 `https_spiffe`。
4. 静态观察：配置结构把目标 URL、profile 与引导 bundle 路径放在一起，但配置合法性（如 URL scheme、profile 与配置字段匹配）由未在本节选的解析/校验函数负责。

## 17. Manager.Run 与 RefreshBundleFor：配置刷新循环与单域刷新

原文件 `pkg/server/bundle/client/manager.go` L147-195：

```go
func (m *Manager) Run(ctx context.Context) error {
	// Initialize the timer that will reload the configs. The initial duration
	// isn't very important since we'll reset it after the reload has
	// completed.
	timer := m.clock.Timer(configRefreshInterval)
	defer timer.Stop()

	for {
		if err := m.refreshConfigs(ctx); err != nil {
			m.log.WithError(err).Error("Failed to reload configs")
		}
		timer.Reset(configRefreshInterval)
		m.notifyConfigRefreshed(ctx, configRefreshInterval)
		select {
		case <-m.configRefreshCh:
		case <-timer.C:
		case <-ctx.Done():
			m.log.Info("Shutting down")
			return ctx.Err()
		}
	}
}

// TriggerConfigReload triggers the manager to reload the configuration
func (m *Manager) TriggerConfigReload() {
	select {
	case m.configRefreshCh <- struct{}{}:
	default:
	}
}

// RefreshBundleFor refreshes the trust domain bundle for the given trust
// domain. If the trust domain is not managed by the manager, false is returned.
func (m *Manager) RefreshBundleFor(ctx context.Context, td spiffeid.TrustDomain) (bool, error) {
	if err := m.refreshConfigs(ctx); err != nil {
		m.log.WithError(err).Error("Failed to reload configs")
	}

	m.updatersMtx.RLock()
	updater, ok := m.updaters[td]
	m.updatersMtx.RUnlock()

	if !ok {
		return false, nil
	}

	_, _, err := updater.UpdateBundle(ctx)
	return true, err
}
```

1. `Run` 以 `configRefreshInterval` 创建 timer；循环先调用 `refreshConfigs(ctx)`（失败记录 “Failed to reload configs” 但不退出），重置 timer，通知配置刷新观察者，然后等待手动触发信号 `configRefreshCh`、timer 到期或上下文取消。
2. 取消时记录 “Shutting down” 并返回 `ctx.Err()`；这说明 Manager 的正常关闭经由 context 取消。
3. `RefreshBundleFor(ctx, td)` 先主动 `refreshConfigs`（失败只记录），再在读锁下查找该信任域对应的 updater；不存在返回 `(false, nil)`，存在则调用 `updater.UpdateBundle(ctx)` 并返回 `(true, err)`。
4. 该方法把配置刷新与单域 bundle 更新串联：如果配置中刚新增某联邦域，调用方触发刷新后可立即拉取；`refreshConfigs`/updater 创建的实现未在本节选内，后续节选只展示 `runUpdateOnce` 的下游逻辑。

## 18. runUpdateOnce：更新结果决定下一次轮询间隔

原文件 `pkg/server/bundle/client/manager.go` L300-329：

```go
func (m *Manager) runUpdateOnce(ctx context.Context, log *logrus.Entry, trustDomain spiffeid.TrustDomain, updater BundleUpdater) time.Duration {
	log.Debug("Polling for bundle update")

	counter := telemetry_server.StartBundleManagerFetchFederatedBundleCall(m.metrics)
	counter.AddLabel(telemetry.TrustDomainID, trustDomain.Name())
	var err error
	defer counter.Done(&err)

	var localBundle, endpointBundle *spiffebundle.Bundle
	localBundle, endpointBundle, err = updater.UpdateBundle(ctx)
	if err != nil {
		log.WithError(err).Error("Error updating bundle")
	}

	if endpointBundle != nil {
		telemetry_server.IncrBundleManagerUpdateFederatedBundleCounter(m.metrics, trustDomain.Name())
		log.Info("Bundle refreshed")

		return calculateNextUpdate(endpointBundle)
	}

	if localBundle != nil {
		return calculateNextUpdate(localBundle)
	}

	// We have no bundle to use to calculate the refresh hint. Since
	// the endpoint cannot be reached without the local bundle (until
	// we implement web auth), we can retry more aggressively. This
	// refresh period determines how fast we'll respond to the local
	// bundle being bootstrapped.
```

1. `runUpdateOnce` 记录 Debug “Polling for bundle update”，启动遥测计数；调用 `updater.UpdateBundle(ctx)` 返回本地 bundle 与端点 bundle。
2. 出错时只记录 Error “Error updating bundle”，不提前返回；因此即使远端拉取失败，只要还有本地或端点 bundle，仍会据此计算下一次刷新间隔。
3. 若 `endpointBundle != nil`，递增联邦 bundle 更新计数，记 Info “Bundle refreshed”，并按 `calculateNextUpdate(endpointBundle)` 返回间隔。
4. 否则若 `localBundle != nil`，按 `calculateNextUpdate(localBundle)` 返回；两者都为空时落入下一节选的“无任何 bundle 可用”分支。
5. 节选在 L329 的注释后被截断（L330 为上游遗留标记注释行，按约束避开），完整返回语句见下一节选开头。

## 19. calculateNextUpdate：refresh hint 的四分之一与默认回退

原文件 `pkg/server/bundle/client/manager.go` L331-357：

```go
	return bundleutil.MinimumRefreshHint
}

func (m *Manager) notifyConfigRefreshed(ctx context.Context, nextRefresh time.Duration) {
	if m.configRefreshedCh != nil {
		select {
		case m.configRefreshedCh <- nextRefresh:
		case <-ctx.Done():
		}
	}
}

func (m *Manager) notifyBundleRefreshed(ctx context.Context, nextRefresh time.Duration) {
	if m.bundleRefreshedCh != nil {
		select {
		case m.bundleRefreshedCh <- nextRefresh:
		case <-ctx.Done():
		}
	}
}

func calculateNextUpdate(b *spiffebundle.Bundle) time.Duration {
	if _, ok := b.RefreshHint(); !ok {
		return defaultRefreshInterval
	}
	return bundleutil.CalculateRefreshHint(b) / attemptsPerRefreshHint
}
```

1. 节选首行 `return bundleutil.MinimumRefreshHint` 是上一节无本地/远端 bundle 分支的返回值：以最小刷新提示作为激进重试周期，等待本地 bundle 被引导后再恢复正常节奏。
2. `notifyConfigRefreshed`/`notifyBundleRefreshed` 在对应 channel 非空时发送下一次刷新间隔，发送受 `ctx.Done()` 保护，避免观察者退出时阻塞。
3. `calculateNextUpdate` 若无 refresh hint 返回 `defaultRefreshInterval`；否则返回 `bundleutil.CalculateRefreshHint(b) / attemptsPerRefreshHint`（4 次尝试），即把 refresh hint 分成 4 份作为轮询间隔。
4. 结合上一节，刷新节奏由“有效 bundle 的 refresh hint / 4”或默认值决定，而失败/无 bundle 的更短重试由 `MinimumRefreshHint` 决定；这为检测联邦流量频率提供了静态预期，但实际间隔还受 `refreshConfigInterval` 与调度影响。

## 20. Bundle 发布管理器：30 秒定时与更新事件的并发发布

原文件 `pkg/server/bundle/pubmanager/pubmanager.go` L61-133：

```go
func (m *Manager) Run(ctx context.Context) error {
	ticker := m.clock.Ticker(refreshInterval)
	defer ticker.Stop()

	for {
		select {
		case <-ticker.C:
			m.callPublishBundle(ctx)
		case <-m.bundleUpdatedCh:
			m.callPublishBundle(ctx)
		case <-ctx.Done():
			return nil
		}
	}
}

// BundleUpdated tells the bundle publishing manager that the bundle has been
// updated and forces a PublishBundle operation on all the plugins.
func (m *Manager) BundleUpdated() {
	m.drainBundleUpdated()
	m.bundleUpdatedCh <- struct{}{}
}

// callPublishBundle calls the publishBundle function and logs if there was an
// error.
func (m *Manager) callPublishBundle(ctx context.Context) {
	if err := m.publishBundle(ctx); err != nil && ctx.Err() == nil {
		m.log.WithError(err).Error("Failed to publish bundle")
	}
}

// publishBundle iterates through the configured bundle publishers and calls
// PublishBundle with the fetched bundle. This function only returns an error
// if bundle publishers can't be called due to a failure fetching the bundle
// from the datastore.
func (m *Manager) publishBundle(ctx context.Context) (err error) {
	defer func() {
		m.publishDone(err)
	}()

	if len(m.bundlePublishers) == 0 {
		return nil
	}

	bundle, err := m.dataStore.FetchBundle(ctx, m.trustDomain.IDString())
	if err != nil {
		return fmt.Errorf("failed to fetch bundle from datastore: %w", err)
	}

	var wg sync.WaitGroup
	for _, bp := range m.bundlePublishers {
		wg.Go(func() {
			log := m.log.WithField(bp.Type(), bp.Name())
			err := bp.PublishBundle(ctx, bundle)
			if err != nil {
				log.WithError(err).Error("Failed to publish bundle")
			}

			m.triggerPublishResultHook(&publishResult{
				pluginName: bp.Name(),
				bundle:     bundle,
				err:        err,
			})
		})
	}

	wg.Wait()

	// PublishBundle was called on all the plugins. Is the responsibility of
	// each plugin to handle failure conditions and implement a retry logic if
	// needed.
	return nil
}
```

1. `Run` 同时监听 `refreshInterval` ticker（同文件常量 30 秒）与 `bundleUpdatedCh`，任一触发即调用 `callPublishBundle`；上下文取消时退出。`BundleUpdated()` 先 drain 旧信号再发送新信号，避免积压重复触发。
2. `publishBundle` 在没有配置插件时直接返回；否则从 datastore 拉取本信任域 bundle，失败则返回错误（这是唯一会向上返回的错误）。
3. 对每个 `BundlePublisher` 插件并发启动 goroutine（`sync.WaitGroup.Go`）调用 `PublishBundle(ctx, bundle)`；每个插件失败只记录 Error “Failed to publish bundle”并触发结果 hook，不汇总为函数错误；注释明确每个插件自行处理失败条件与重试逻辑。
4. 静态观察：发布是“把当前 Bundle 推给所有配置插件”的广播模型，管理器不维护每插件任务队列或超时；检测上若插件持续失败，日志里会周期性出现 “Failed to publish bundle”。

## 21. jwtsvid.ValidateToken：按未验签 `sub` 找信任域密钥，再验签与 audience 校验

原文件 `pkg/common/jwtsvid/validate.go` L40-103：

```go
func ValidateToken(ctx context.Context, token string, keyStore KeyStore, audience []string) (spiffeid.ID, map[string]any, error) {
	tok, err := jwt.ParseSigned(token, AllowedSignatureAlgorithms)
	if err != nil {
		return spiffeid.ID{}, nil, fmt.Errorf("unable to parse JWT token: %w", err)
	}

	if len(tok.Headers) != 1 {
		return spiffeid.ID{}, nil, fmt.Errorf("expected a single token header; got %d", len(tok.Headers))
	}

	// Obtain the key ID from the header
	keyID := tok.Headers[0].KeyID
	if keyID == "" {
		return spiffeid.ID{}, nil, errors.New("token header missing key id")
	}

	// Parse out the unverified claims. We need to look up the key by the trust
	// domain of the SPIFFE ID. We'll verify the signature on the claims below
	// when creating the generic map of claims that we return to the caller.
	var claims jwt.Claims
	if err := tok.UnsafeClaimsWithoutVerification(&claims); err != nil {
		return spiffeid.ID{}, nil, err
	}
	if claims.Subject == "" {
		return spiffeid.ID{}, nil, errors.New("token missing subject claim")
	}
	if claims.Expiry == nil {
		return spiffeid.ID{}, nil, errors.New("token missing exp claim")
	}
	spiffeID, err := spiffeid.FromString(claims.Subject)
	if err != nil {
		return spiffeid.ID{}, nil, fmt.Errorf("token has in invalid subject claim: %w", err)
	}

	// Construct the trust domain id from the SPIFFE ID and look up key by ID
	key, err := keyStore.FindPublicKey(ctx, spiffeID.TrustDomain(), keyID)
	if err != nil {
		return spiffeid.ID{}, nil, err
	}

	// Now obtain the generic claims map verified using the obtained key
	claimsMap := make(map[string]any)
	if err := tok.Claims(key, &claimsMap); err != nil {
		return spiffeid.ID{}, nil, err
	}

	// Now that the signature over the claims has been verified, validate the
	// standard claims.
	if err := claims.Validate(jwt.Expected{
		AnyAudience: audience,
		Time:        time.Now(),
	}); err != nil {
		// Convert expected validation errors for pretty errors
		switch {
		case errors.Is(err, jwt.ErrExpired):
			err = errors.New("token has expired")
		case errors.Is(err, jwt.ErrInvalidAudience):
			err = fmt.Errorf("expected audience in %q (audience=%q)", audience, claims.Audience)
		}
		return spiffeid.ID{}, nil, err
	}

	return spiffeID, claimsMap, nil
}
```

1. 先 `jwt.ParseSigned(token, AllowedSignatureAlgorithms)`，要求恰好一个 token header，且 `KeyID` 非空；否则直接返回错误。
2. 随后 `UnsafeClaimsWithoutVerification` 取 claims，要求 `sub` 非空、`exp` 存在，并把 `sub` 解析为 SPIFFE ID；然后用该 SPIFFE ID 的信任域与 header `kid` 调 `keyStore.FindPublicKey(ctx, spiffeID.TrustDomain(), keyID)`。
3. 找到密钥后调用 `tok.Claims(key, &claimsMap)` 用密钥验签并解出通用 claims map；最后用 `claims.Validate(jwt.Expected{AnyAudience: audience, Time: time.Now()})` 校验时间与 audience，并对过期/invalid audience 做友好错误转换。
4. 返回值是 `(spiffeID, claimsMap, err)`；`claimsMap` 来源于验签后的 token，而返回的 `spiffeID` 来自未验签的 `sub` 并在成功后与验签 key 所属信任域匹配。
5. **静态观察**：校验器本身不要求 `sub` 属于某个固定本域，信任域完全取自未验签的 `sub`，再用该域在 keyStore 找 key；调用方若不额外限制信任域，就可能接受 keyStore 内任意联邦域签发的、audience 匹配的 token。`time.Now()` 直接取系统时间而非注入 Clock，是另一处静态实现细节。

## 22. OIDC 密钥集发现与获取：两次简单 GET 与默认 HTTP 客户端

原文件 `pkg/common/jwtutil/keyset.go` L97-148：

```go
func DiscoverKeySetURI(ctx context.Context, configURL string) (string, error) {
	req, err := http.NewRequest("GET", configURL, nil)
	if err != nil {
		return "", err
	}
	req = req.WithContext(ctx)

	resp, err := http.DefaultClient.Do(req)
	if err != nil {
		return "", err
	}
	defer resp.Body.Close()
	if resp.StatusCode != http.StatusOK {
		return "", fmt.Errorf("unexpected status code %d: %s", resp.StatusCode, tryRead(resp.Body))
	}

	config := &struct {
		JWKSURI string `json:"jwks_uri"`
	}{}
	if err := json.NewDecoder(resp.Body).Decode(config); err != nil {
		return "", fmt.Errorf("failed to decode configuration: %w", err)
	}
	if config.JWKSURI == "" {
		return "", errors.New("configuration missing JWKS URI")
	}

	return config.JWKSURI, nil
}

func FetchKeySet(ctx context.Context, jwksURI string) (*jose.JSONWebKeySet, error) {
	req, err := http.NewRequest("GET", jwksURI, nil)
	if err != nil {
		return nil, err
	}
	req = req.WithContext(ctx)

	resp, err := http.DefaultClient.Do(req)
	if err != nil {
		return nil, err
	}
	defer resp.Body.Close()
	if resp.StatusCode != http.StatusOK {
		return nil, fmt.Errorf("unexpected status code %d: %s", resp.StatusCode, tryRead(resp.Body))
	}

	jwks := new(jose.JSONWebKeySet)
	if err := json.NewDecoder(resp.Body).Decode(jwks); err != nil {
		return nil, fmt.Errorf("failed to decode key set: %w", err)
	}

	return jwks, nil
}
```

1. `DiscoverKeySetURI(ctx, configURL)` 用 `http.NewRequest("GET", configURL)` + `http.DefaultClient.Do` 获取配置，只接受 200，解析 JSON 中的 `jwks_uri`，为空即报错并返回该 URI。
2. `FetchKeySet(ctx, jwksURI)` 同样用默认客户端 GET JWKS URI，只接受 200，把 JSON 解码为 `jose.JSONWebKeySet` 并返回。
3. 两个函数在节选内都没有显式设置响应体大小上限、超时或 URL scheme 白名单，除传入的 context 外依赖 `http.DefaultClient` 的默认行为；这属于静态资源/SSRF 边界观察（调用方是否限制配置来源与 context 超时不在本文件节选内）。
4. 同文件未节选的 `CachingKeySetProvider`（L49-95）负责缓存与刷新失败回退旧 JWKS；本段仅展示底层发现与拉取函数，未执行网络请求或验证实际 OIDC 服务器响应。

## 23. CA manager 的 bundle 根同步：taint 标记通知与撤销消失的 tainted 根

原文件 `pkg/server/ca/manager/manager.go` L1201-1252：

```go
	for _, root := range roots {
		skID := x509util.SubjectKeyIDToString(root.Certificate.SubjectKeyId)
		// Collect all skIDs
		newAuthorities[skID] = struct{}{}

		// Verify if new root ca is tainted
		if root.Tainted {
			// Taint x.509 authority, if required
			if found, ok := x509Authorities[skID]; ok && !found.Tainted {
				_, alreadyProcessed := u.processedTaintedAuthorities[skID]
				if !alreadyProcessed {
					u.processedTaintedAuthorities[skID] = struct{}{}
					// Add to the list of new tainted authorities
					taintedAuthorities = append(taintedAuthorities, found.Certificate)
					u.log.WithField(telemetry.SubjectKeyID, skID).Info("X.509 authority tainted")
				}
				// Prevent to add tainted keys, since status is updated before
				continue
			}
		}

		bundle.RootCas = append(bundle.RootCas, &common.Certificate{
			DerBytes:   root.Certificate.Raw,
			TaintedKey: root.Tainted,
		})
	}

	// Notify about tainted authorities to force the rotation of
	// intermediates and update the database. This is done in a separate thread
	// to prevent agents and downstream servers to start the rotation before the
	// current server starts the rotation of the intermediate.
	if len(taintedAuthorities) > 0 {
		u.upstreamAuthoritiesTainted(taintedAuthorities)
	}

	for skID, authority := range x509Authorities {
		// Only tainted keys can ke revoked
		if authority.Tainted {
			// In case a stored tainted authority is not found,
			// from latest bundle update, then revoke it
			if _, found := newAuthorities[skID]; !found {
				if err := u.ds.RevokeX509CA(ctx, u.trustDomainID, skID); err != nil {
					return fmt.Errorf("failed to revoke a tainted key %q: %w", skID, err)
				}
				u.log.WithField(telemetry.SubjectKeyID, skID).Info("X.509 authority revoked")
			}
		}
	}

	_, err = u.appendBundle(ctx, bundle)
	return err
}
```

1. 这是 `SyncX509Roots` 函数体的后半段（函数开头不在节选内）：遍历上游返回的 `roots`，按证书 `SubjectKeyId` 转字符串得到 `skID`，先记录 `newAuthorities[skID]`；随后处理 `root.Tainted`。
2. 当新根带 `Tainted`、本地 `x509Authorities[skID]` 存在且尚未 tainted、且 SKID 未在 `processedTaintedAuthorities` 中时：标记已处理、把本地旧证书加入 `taintedAuthorities` 供告警/通知，并记 Info “X.509 authority tainted”；随后 `continue`，**不把该根写入新 bundle 的 RootCas**。
3. 若新根没有 tainted，或本地不存在/已经 tainted，则 `append` 到 `bundle.RootCas`（附带 `TaintedKey: root.Tainted`）；这意味着“新出现的、从未在本地见过的 tainted 根”在静态代码中仍会被加入 bundle（带 tainted 标志），只有命中本地未 tainted 权威时才跳过。
4. 遍历后，若收集到待通知权威，调用 `upstreamAuthoritiesTainted(taintedAuthorities)`（L1232-1234，注释说明异步通知以防 Agent/下游先于当前 Server 开始轮换）。
5. 最后遍历本地 `x509Authorities`：仅对 `authority.Tainted` 且不在 `newAuthorities` 中的条目调用 `ds.RevokeX509CA(ctx, trustDomainID, skID)`，并记 Info “X.509 authority revoked”；随后（L1250，节选末行仅到 `_, err = u.appendBundle(ctx, bundle)` 的前半）写回 bundle。全局结论需结合未节选的前半段与 `appendBundle` 实现理解。

## 24. Server TLS 对端验证：同信任域或 admin_ids，且无证书时放行

原文件 `pkg/server/endpoints/auth.go` L64-99：

```go
// serverSpiffeVerificationFunc returns a function that is used for peer certificate verification on TLS connections.
// The returned function will verify that the peer certificate is valid, and apply a custom authorization with matchMemberOrOneOf.
// If the peer certificate is not provided, the function will not make any verification and return nil.
func (e *Endpoints) serverSpiffeVerificationFunc(bundleSource x509bundle.Source) func(_ [][]byte, _ [][]*x509.Certificate) error {
	verifyPeerCertificate := tlsconfig.VerifyPeerCertificate(
		bundleSource,
		tlsconfig.AdaptMatcher(matchMemberOrOneOf(e.TrustDomain, e.AdminIDs...)),
	)

	return func(rawCerts [][]byte, _ [][]*x509.Certificate) error {
		if rawCerts == nil {
			return nil
		}

		return verifyPeerCertificate(rawCerts, nil)
	}
}

// matchMemberOrOneOf is a custom spiffeid.Matcher which will validate that the peerSpiffeID belongs to the server
// trust domain or if it is included in the admin_ids configuration permissive list.
func matchMemberOrOneOf(trustDomain spiffeid.TrustDomain, adminIds ...spiffeid.ID) spiffeid.Matcher {
	permissiveIDsSet := make(map[spiffeid.ID]struct{})
	for _, adminID := range adminIds {
		permissiveIDsSet[adminID] = struct{}{}
	}

	return func(peerID spiffeid.ID) error {
		if !peerID.MemberOf(trustDomain) {
			if _, ok := permissiveIDsSet[peerID]; !ok {
				return fmt.Errorf("unexpected trust domain in ID %q", peerID)
			}
		}

		return nil
	}
}
```

1. `serverSpiffeVerificationFunc` 用 `tlsconfig.VerifyPeerCertificate(bundleSource, tlsconfig.AdaptMatcher(matchMemberOrOneOf(...)))` 构造标准校验：基于 bundle 验证客户端证书链，并应用 SPIFFE ID matcher。
2. 返回的闭包在 `rawCerts == nil` 时**直接返回 nil**（注释明确：未提供对端证书时不做任何验证）。因此 TLS 层本身不拒绝无客户端证书的连接；真正的调用者身份缺失会在后续授权/中间件处理（相关实现部分在未归档 `rpccontext`），这是重要静态边界。
3. `matchMemberOrOneOf` 允许两类 SPIFFE ID：属于 Server 信任域的成员（`peerID.MemberOf(trustDomain)`），或精确出现在 `adminIds` 宽松列表中的 ID；其它信任域 ID 返回 `unexpected trust domain in ID %q`。
4. `adminIds` 让跨信任域管理员可访问管理 API，因此 `admin_ids` 配置与联邦管理员身份是检测重点；bundleSource 决定信任域根从何而来（Server 启动时注入当前 bundle 缓存）。

## 25. DataStore 接口：Bundle、Key、Entry、Node、JoinToken、Federation 与 CA Journal 契约

原文件 `pkg/server/datastore/datastore.go` L14-83：

```go
type DataStore interface {
	// Bundles
	AppendBundle(context.Context, *common.Bundle) (*common.Bundle, error)
	CountBundles(context.Context) (int32, error)
	CreateBundle(context.Context, *common.Bundle) (*common.Bundle, error)
	DeleteBundle(ctx context.Context, trustDomainID string, mode DeleteMode) error
	FetchBundle(ctx context.Context, trustDomainID string) (*common.Bundle, error)
	ListBundles(context.Context, *ListBundlesRequest) (*ListBundlesResponse, error)
	PruneBundle(ctx context.Context, trustDomainID string, expiresBefore time.Time) (changed bool, err error)
	SetBundle(context.Context, *common.Bundle) (*common.Bundle, error)
	UpdateBundle(context.Context, *common.Bundle, *common.BundleMask) (*common.Bundle, error)

	// Keys
	TaintX509CA(ctx context.Context, trustDomainID string, subjectKeyIDToTaint string) error
	RevokeX509CA(ctx context.Context, trustDomainID string, subjectKeyIDToRevoke string) error
	TaintJWTKey(ctx context.Context, trustDomainID string, authorityID string) (*common.PublicKey, error)
	RevokeJWTKey(ctx context.Context, trustDomainID string, authorityID string) (*common.PublicKey, error)

	// Entries
	CountRegistrationEntries(context.Context, *CountRegistrationEntriesRequest) (int32, error)
	CreateRegistrationEntry(context.Context, *common.RegistrationEntry) (*common.RegistrationEntry, error)
	CreateOrReturnRegistrationEntry(context.Context, *common.RegistrationEntry) (*common.RegistrationEntry, bool, error)
	DeleteRegistrationEntry(ctx context.Context, entryID string) (*common.RegistrationEntry, error)
	FetchRegistrationEntries(ctx context.Context, entryIDs []string) (map[string]*common.RegistrationEntry, error)
	ListRegistrationEntries(context.Context, *ListRegistrationEntriesRequest) (*ListRegistrationEntriesResponse, error)
	PruneRegistrationEntries(ctx context.Context, expiresBefore time.Time) error
	UpdateRegistrationEntry(context.Context, *common.RegistrationEntry, *common.RegistrationEntryMask) (*common.RegistrationEntry, error)

	// Entries Events
	ListRegistrationEntryEvents(ctx context.Context, req *ListRegistrationEntryEventsRequest) (*ListRegistrationEntryEventsResponse, error)
	PruneRegistrationEntryEvents(ctx context.Context, olderThan time.Duration) error
	FetchRegistrationEntryEvent(ctx context.Context, eventID uint) (*RegistrationEntryEvent, error)

	// Nodes
	CountAttestedNodes(context.Context, *CountAttestedNodesRequest) (int32, error)
	CreateAttestedNode(context.Context, *common.AttestedNode) (*common.AttestedNode, error)
	DeleteAttestedNode(ctx context.Context, spiffeID string) (*common.AttestedNode, error)
	FetchAttestedNode(ctx context.Context, spiffeID string) (*common.AttestedNode, error)
	ListAttestedNodes(context.Context, *ListAttestedNodesRequest) (*ListAttestedNodesResponse, error)
	UpdateAttestedNode(context.Context, *common.AttestedNode, *common.AttestedNodeMask) (*common.AttestedNode, error)
	PruneAttestedExpiredNodes(ctx context.Context, expiredBefore time.Time, includeNonReattestable bool, batchSize int) error

	// Nodes Events
	ListAttestedNodeEvents(ctx context.Context, req *ListAttestedNodeEventsRequest) (*ListAttestedNodeEventsResponse, error)
	PruneAttestedNodeEvents(ctx context.Context, olderThan time.Duration) error
	FetchAttestedNodeEvent(ctx context.Context, eventID uint) (*AttestedNodeEvent, error)

	// Node selectors
	GetNodeSelectors(ctx context.Context, spiffeID string, dataConsistency DataConsistency) ([]*common.Selector, error)
	ListNodeSelectors(context.Context, *ListNodeSelectorsRequest) (*ListNodeSelectorsResponse, error)
	SetNodeSelectors(ctx context.Context, spiffeID string, selectors []*common.Selector) error

	// Tokens
	CreateJoinToken(context.Context, *JoinToken) error
	DeleteJoinToken(ctx context.Context, token string) error
	FetchJoinToken(ctx context.Context, token string) (*JoinToken, error)
	PruneJoinTokens(context.Context, time.Time) error

	// Federation Relationships
	CreateFederationRelationship(context.Context, *FederationRelationship) (*FederationRelationship, error)
	FetchFederationRelationship(context.Context, spiffeid.TrustDomain) (*FederationRelationship, error)
	ListFederationRelationships(context.Context, *ListFederationRelationshipsRequest) (*ListFederationRelationshipsResponse, error)
	DeleteFederationRelationship(context.Context, spiffeid.TrustDomain) error
	UpdateFederationRelationship(context.Context, *FederationRelationship, *types.FederationRelationshipMask) (*FederationRelationship, error)

	// CA Journals
	SetCAJournal(ctx context.Context, caJournal *CAJournal) (*CAJournal, error)
	FetchCAJournal(ctx context.Context, activeX509AuthorityID string) (*CAJournal, error)
	PruneCAJournals(ctx context.Context, allCAsExpireBefore int64) error
}
```

1. **Bundles**：`AppendBundle`、`CountBundles`、`CreateBundle`、`DeleteBundle(DeleteMode)`、`FetchBundle`、`ListBundles`、`PruneBundle`、`SetBundle`、`UpdateBundle(BundleMask)`，覆盖了前文 API 用到的全部 bundle 操作。
2. **Keys**：`TaintX509CA`、`RevokeX509CA`、`TaintJWTKey`、`RevokeJWTKey`；**Entries** 包含创建/获取或返回已有/删除/批量查询/分页/过期清理/带掩码更新与注册条目事件流接口；**Nodes** 包含 AttestedNode 的增删查改、过期清理与节点事件流。
3. **Node selectors** 提供 `GetNodeSelectors`/`List`/`SetNodeSelectors`；**Tokens** 提供 `CreateJoinToken`/`DeleteJoinToken`/`FetchJoinToken`/`PruneJoinTokens`，说明 Join Token 与注册条目一样有独立存储与过期清理路径。
4. **Federation Relationships** 提供联邦关系的创建、获取、列表、删除、掩码更新；与前述 `GetFederatedBundle`/`setFederatedBundle` 的 bundle 数据不同，联邦关系（如 endpoint URL、信任域、端点 SPIFFE ID）是独立实体，具体字段在未归档的 `FederationRelationship` 定义与 SQL schema 中。
5. **CA Journals** 提供 `SetCAJournal`、`FetchCAJournal(activeX509AuthorityID)` 与 `PruneCAJournals(allCAsExpireBefore)`，是第 02 篇 CA Journal 持久化的数据层契约；接口本身不含实现，SQL 表名列名未在归档中出现，检测映射只能按实体与字段语义描述。
