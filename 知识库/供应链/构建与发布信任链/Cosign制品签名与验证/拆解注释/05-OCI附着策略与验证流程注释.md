# 注释 05：OCI 附着、策略评估与验证流程

本注释静态阅读 Cosign v3.1.7 的 OCI 交互、策略与验证 CLI：`pkg/oci/remote` 的签名/bundle 读取（层数/大小上限、版本检查）、tag/attachment/referrers 定位与写入（legacy tag、实验性 OCI 1.1、新 bundle referrer、空 config/layer title 注记），`pkg/oci/mutate/signature.go` 的注记级签名变更，`cmd/cosign/cli/attach/sig.go` 的附件命令，`bundle/create_from_container.go` 的旧证明转新 bundle，`pkg/cosign/fetch.go` 的并发拉取上限，`pkg/policy/attestation.go` 与 `pkg/cosign/{cue,rego}.go` 的谓词转换与策略求值，`internal/pkg/cosign/payload/size/size.go` 的 payload 上限，以及 `verify`/`verify-attestation`/`verify-blob`/`verify_bundle.go`/`verify/common.go`/`pkg/cosign/verify.go` 的验证分发、`transformOutput`、bundle 发现与新格式并发校验。

固定上游：

- `sigstore/cosign`，标签 `v3.1.7`（附注标签对象 `f45ba0e796bc66c5674e7195a099ec9cde2dae3a`），提交 `b885999ed48e497e2d8992e9bb89a3b69eedf687`，许可 Apache License 2.0（根目录 `LICENSE`、`COPYRIGHT.txt`），取得日期 2026-12-21。

原文件（路径相对仓库根，原文在 [`../上游原文/Cosign-v3.1.7/`](../上游原文/Cosign-v3.1.7/LICENSE) 下同名位置）：

- `pkg/oci/remote/signatures.go`（本页节选）
- `pkg/oci/remote/write.go`（本页节选）
- `pkg/oci/remote/remote.go`（本页节选）
- `pkg/oci/remote/referrers.go`（本页节选）
- `pkg/oci/mutate/signature.go`（本页节选）
- `cmd/cosign/cli/attach/sig.go`（本页节选）
- `cmd/cosign/cli/bundle/create_from_container.go`（本页节选）
- `cmd/cosign/cli/verify/verify.go`（本页节选）
- `cmd/cosign/cli/verify/verify_attestation.go`（本页节选）
- `cmd/cosign/cli/verify/verify_blob.go`（本页节选）
- `cmd/cosign/cli/verify/verify_bundle.go`（本页节选）
- `cmd/cosign/cli/verify/common.go`（本页节选）
- `pkg/cosign/fetch.go`（本页节选）
- `pkg/policy/attestation.go`（本页节选）
- `pkg/cosign/cue/cue.go`（本页节选）
- `pkg/cosign/rego/rego.go`（本页节选）
- `internal/pkg/cosign/payload/size/size.go`（本页节选）
- `pkg/cosign/verify.go`（本页节选）

对应主文章节：第 5 章（容器镜像签名、attestation 与 OCI 存储）、第 11 章（legacy 验证核心）、第 12 章（sigstore-go 新 bundle 路径与 CLI 分发）、第 13 章（策略评估与工程接口）。

说明：代码块为上游原文逐行节选（已去掉行尾回车符），未改动代码字符；中文说明写在代码块后的条目里。行号均指固定提交中 `Cosign-v3.1.7/` 下的原文件行号，不是本页行号。上游含遗留标记注释的行（如 `pkg/oci/remote/remote.go` L273-274/L277、`pkg/oci/remote/write.go` L43-44/L276、`cmd/cosign/cli/verify/verify.go` L219、`verify_attestation.go` L192/L280、`pkg/cosign/verify.go` L1847/L2071 等）未被节选或分段避开；正文如需提及只作文字说明，不复制该行。全部判断来自静态阅读，未安装、编译或运行 Cosign、任何子命令、密钥服务、Fulcio/Rekor/CT/TSA/OIDC/TUF 服务或检测步骤。

---

## 1. OCI remote 读取与定位

### 1.1 `Signatures`：404 空集合与层数上限

原文件 `pkg/oci/remote/signatures.go` L37-56：

```go
const maxLayers = 1000

// Signatures fetches the signatures image represented by the named reference.
// If the tag is not found, this returns an empty oci.Signatures.
func Signatures(ref name.Reference, opts ...Option) (oci.Signatures, error) {
	o := makeOptions(ref.Context(), opts...)
	img, err := remoteImage(ref, o.ROpt...)
	var te *transport.Error
	if errors.As(err, &te) {
		if te.StatusCode != http.StatusNotFound {
			return nil, te
		}
		return empty.Signatures(), nil
	} else if err != nil {
		return nil, err
	}
	return &sigs{
		Image: img,
	}, nil
}
```

要点：

1. 常量 `maxLayers=1000`（L37）限制单个签名/证明 manifest 的层数；`Signatures`（L41-56）按 tag 读取签名镜像的层列表，返回 404 时返回空签名集合（`empty.Signatures()`）而非错误。
2. 404 返回空集合使上层调用方可以区分“没有签名对象”与“读取错误”；`fetch.FetchSignatures` 则在空集合时直接报错（`pkg/cosign/fetch.go:84-138`）。
3. 层数上限在 `sigs.Get`（L141-159）中检查并返回 `MaxLayersExceeded`；结合上层 `maxLayers=1000` 的 `mutate/signatures.go`，读写两侧都设定了相同量级的上限。

### 1.2 `readCapped`：解压后字节上限

原文件 `pkg/oci/remote/signatures.go` L58-73：

```go
// readCapped reads r fully, refusing to grow past the configured maximum layer
// size. It exists because a decompressed stream is not bounded by the size a
// registry declares for the layer, so a small compressed blob can otherwise
// expand without limit. One byte past the maximum is read so that reaching the
// limit is distinguishable from a payload that is exactly the maximum size.
func readCapped(r io.Reader) ([]byte, error) {
	maxSize := payloadsize.MaxSize()
	b, err := io.ReadAll(io.LimitReader(r, int64(maxSize)+1))
	if err != nil {
		return nil, err
	}
	if uint64(len(b)) > maxSize {
		return nil, payloadsize.NewMaxLayerSizeExceeded(uint64(len(b)), maxSize)
	}
	return b, nil
}
```

要点：

1. `readCapped` 用 `io.LimitReader(r, max+1)` 读取，读取字节数超过 `max` 时返回 `MaxLayerSizeExceeded` 错误。
2. 该函数用于解压后的流读取（`Bundle` 中 `Uncompressed()` 后调用），因为 registry 声明的 `Size` 是压缩大小，不能限制解压后实际字节数（参见 `internal/pkg/cosign/payload/size/size.go:24-26` 的注释）。
3. `max` 来自 `payload.MaxSize()`（默认 128 MiB，可由 `COSIGN_MAX_ATTACHMENT_SIZE` 覆盖）；这提供对压缩炸弹（高压缩比 layer）的防护。

### 1.3 `Bundle`：单层、媒体类型、压缩与版本检查

原文件 `pkg/oci/remote/signatures.go` L75-126：

```go
func Bundle(ref name.Reference, opts ...Option) (*sgbundle.Bundle, error) {
	o := makeOptions(ref.Context(), opts...)
	img, err := remoteImage(ref, o.ROpt...)
	if err != nil {
		return nil, err
	}
	layers, err := img.Layers()
	if err != nil {
		return nil, err
	}
	if len(layers) != 1 {
		return nil, errors.New("expected exactly one layer")
	}
	mediaType, err := layers[0].MediaType()
	if err != nil {
		return nil, err
	}
	if !strings.HasPrefix(string(mediaType), "application/vnd.dev.sigstore.bundle") {
		return nil, errors.New("expected bundle layer")
	}
	size, err := layers[0].Size()
	if err != nil {
		return nil, err
	}
	if err := payloadsize.CheckSize(uint64(size)); err != nil {
		return nil, err
	}
	layer0, err := layers[0].Uncompressed()
	if err != nil {
		return nil, err
	}
	defer layer0.Close()
	// The size checked above is the compressed size the registry declares, and this
	// is the only bundle read that goes through Uncompressed, so that check alone
	// does not bound the result.
	bundleBytes, err := readCapped(layer0)
	if err != nil {
		return nil, err
	}
	pb := &protobundle.Bundle{}
	if err := protojson.Unmarshal(bundleBytes, pb); err != nil {
		return nil, err
	}
	b, err := sgbundle.NewBundle(pb, o.BundleOpts...)
	if err != nil {
		return nil, err
	}
	if !b.MinVersion("v0.3") {
		return nil, errors.New("bundle version too old")
	}
	return b, nil
}
```

要点：

1. 该函数要求恰好一个 layer（L85-87）；校验 layer mediaType 以 `application/vnd.dev.sigstore.bundle` 开头（L92-94）。
2. 先按压缩声明大小 `CheckSize(compressed size)`（L99-101），再 `Uncompressed()` 并用 `readCapped` 读取解压内容（L102-113）；随后 `protojson.Unmarshal` 解析 bundle（L114-117）、`sgbundle.NewBundle` 构造（L118-121），最后 `MinVersion("v0.3")` 检查版本（L122-124）。
3. 多层、错误 mediaType、超限、JSON/protobuf 解析失败或版本低于 v0.3 都会报错；`GetBundles` 会静默跳过这些失败（`pkg/cosign/verify.go:1844-1849`），因此“没有有效 bundle”与“存在坏 bundle 被跳过”在客户端错误信息上可能相同。

### 1.4 签名/证明/摘要 tag 构造

原文件 `pkg/oci/remote/remote.go` L117-138：

```go
func SignatureTag(ref name.Reference, opts ...Option) (name.Tag, error) {
	o := makeOptions(ref.Context(), opts...)
	return suffixTag(ref, o.SignatureSuffix, "-", o)
}

// AttestationTag returns the name.Tag that associated attestations with a particular digest.
func AttestationTag(ref name.Reference, opts ...Option) (name.Tag, error) {
	o := makeOptions(ref.Context(), opts...)
	return suffixTag(ref, o.AttestationSuffix, "-", o)
}

// SBOMTag returns the name.Tag that associated SBOMs with a particular digest.
func SBOMTag(ref name.Reference, opts ...Option) (name.Tag, error) {
	o := makeOptions(ref.Context(), opts...)
	return suffixTag(ref, o.SBOMSuffix, "-", o)
}

// DigestTag returns the name.Tag that associated SBOMs with a particular digest.
func DigestTag(ref name.Reference, opts ...Option) (name.Tag, error) {
	o := makeOptions(ref.Context(), opts...)
	return suffixTag(ref, "", ":", o)
}
```

要点：

1. `SignatureTag`/`AttestationTag`/`SBOMTag`/`DigestTag` 在目标 repository 与 digest 上生成 `sha256-<hex>` 形式的 tag，再附加 `.sig`/`.att`/`.sbom` 或自定义后缀。
2. `normalize` 与 `suffixTag`（L103-114、L154-170）保证同名 digest 的 tag 一致；`TargetRepository` 覆盖（`COSIGN_REPOSITORY`）时由 `Referrers`/写入路径替换 repo。
3. 检测上这些 tag 名是 legacy 路径最直接的 registry 观测字段；新格式 bundle 则使用 `subject` digest + referrers，不一定生成 `.sig`/`.att` tag。

### 1.5 `attachment`：实验性 OCI 1.1 优先与 legacy 回退

原文件 `pkg/oci/remote/remote.go` L191-217：

```go
func attachment(digestable oci.SignedEntity, attName string, o *options) (oci.File, error) {
	// Try using OCI 1.1 behavior
	if file, err := attachmentExperimentalOCI(digestable, attName, o); err == nil {
		return file, nil
	}

	h, err := digestable.Digest()
	if err != nil {
		return nil, err
	}
	img, err := SignedImage(o.TargetRepository.Tag(normalize(h, o.TagPrefix, attName)), o.OriginalOptions...)
	if err != nil {
		return nil, err
	}
	ls, err := img.Layers()
	if err != nil {
		return nil, err
	}
	if len(ls) != 1 {
		return nil, fmt.Errorf("expected exactly one layer in attachment, got %d", len(ls))
	}

	return &attached{
		SignedImage: img,
		layer:       ls[0],
	}, nil
}
```

要点：

1. `attachment` 先尝试 `attachmentExperimentalOCI`（按 artifactType 查 referrers）；若失败则回退到传统 tag 附件读取。
2. 回退路径要求恰好一个 layer（L217 附近）；而 `attachmentExperimentalOCI`（L255-295）同样要求恰好一个 layer，但多条结果时只警告并取最后一条，且其内部有 L273-274/L277 的遗留标记注释未被节选。
3. 该“先实验后回退”策略影响 `cosign attachment` 类命令与 `verification` 相关附件读取；检测上同一对象可能先触发 referrers 请求再触发 tag 请求，形成可识别的 404/200 序列。

## 2. OCI 写入、referrers 与 mutate

### 2.1 `WriteSignedImageIndexImages`：扫描本地 blob 中的 bundle referrer

原文件 `pkg/oci/remote/write.go` L100-166：

```go

	// Look for any referring artifacts
	digest, ok := ref.(name.Digest)
	if !ok {
		var err error
		digest, err = ResolveDigest(ref, opts...)
		if err != nil {
			return fmt.Errorf("resolving digest: %w", err)
		}
	}
	blobPath := filepath.Join(directory, "blobs", "sha256")

	files, err := os.ReadDir(blobPath)
	if err != nil {
		return err
	}

	for _, file := range files {
		fd, err := os.Open(filepath.Join(blobPath, file.Name()))
		if err != nil {
			return err
		}
		manifest, err := v1.ParseManifest(fd)
		fd.Close()
		if err != nil || manifest.Subject == nil {
			continue
		}
		if strings.Compare(manifest.Subject.Digest.String(), digest.DigestStr()) == 0 {
			// Get the predicate type
			predicateType := ""
			if manifest.Annotations != nil {
				if v, ok := manifest.Annotations[BundlePredicateType]; ok {
					predicateType = v
				}
			}
			if predicateType != "" {
				// Write the empty config layer
				_, _, err := writeEmptyConfigLayer(o)
				if err != nil {
					return err
				}

				// Write bundle layers before the manifest (registries require blobs first)
				for _, layer := range manifest.Layers {
					bundlePath := filepath.Join(directory, "blobs", "sha256", layer.Digest.Hex)
					bundleBytes, err := os.ReadFile(bundlePath)
					if err != nil {
						return err
					}
					layer := static.NewLayer(bundleBytes, types.MediaType(bundle.BundleV03MediaType))
					if err := remoteWriteLayer(o.TargetRepository, layer, o.ROpt...); err != nil {
						return err
					}
				}

				// Write the manifest
				m := referrerManifest{*manifest, bundle.BundleV03MediaType}
				targetRef, err := m.targetRef(o.TargetRepository, opts...)
				if err != nil {
					return fmt.Errorf("failed to create target reference: %w", err)
				}
				if err := remotePut(targetRef, m, o.ROpt...); err != nil {
					return fmt.Errorf("failed to upload manifest: %w", err)
				}
			}
		}
	}
```

要点：

1. 该函数在写 index/image 签名与 attestation tag 的同时，扫描本地 OCI layout/blobs 中的 manifest，查找 `Subject.Digest == digest` 且 manifest 注记含 `BundlePredicateType` 的 referrer（L100-166 范围内）。
2. 对每个匹配的 bundle referrer，它写入空 config、以 `BundleV03MediaType` 为 mediaType 的 bundle layer，并写出新的 referrer manifest 后 `remotePut`；这使 `WriteSignedImageIndexImages` 可以把本地已有 bundle 一并发布到 registry。
3. 该扫描依赖 `BundlePredicateType`（`dev.sigstore.bundle.predicateType`）注记与 subject 匹配；如果本地 bundle 缺少该注记或 subject 不一致，不会被此路径识别。

### 2.2 `WriteSignaturesExperimentalOCI`

原文件 `pkg/oci/remote/write.go` L217-272：

```go
func WriteSignaturesExperimentalOCI(d name.Digest, se oci.SignedEntity, opts ...Option) error {
	o := makeOptions(d.Repository, opts...)
	signTarget := d.String()
	ref, err := name.ParseReference(signTarget, o.NameOpts...)
	if err != nil {
		return err
	}
	desc, err := remoteHead(ref, o.ROpt...)
	if err != nil {
		return err
	}
	sigs, err := se.Signatures()
	if err != nil {
		return err
	}

	// Write the signature blobs
	s, err := sigs.Get()
	if err != nil {
		return err
	}
	for _, v := range s {
		if err := remoteWriteLayer(d.Repository, v, o.ROpt...); err != nil {
			return err
		}
	}

	// Write the config
	configBytes, err := sigs.RawConfigFile()
	if err != nil {
		return err
	}
	var configDesc v1.Descriptor
	if err := json.Unmarshal(configBytes, &configDesc); err != nil {
		return err
	}
	configLayer := static.NewLayer(configBytes, configDesc.MediaType)
	if err := remoteWriteLayer(d.Repository, configLayer, o.ROpt...); err != nil {
		return err
	}

	// Write the manifest containing a subject
	b, err := sigs.RawManifest()
	if err != nil {
		return err
	}
	var m v1.Manifest
	if err := json.Unmarshal(b, &m); err != nil {
		return err
	}

	artifactType := ociexperimental.ArtifactType("sig")
	m.Config.MediaType = types.MediaType(artifactType)
	m.Subject = desc
	rm := referrerManifest{m, artifactType}
	targetRef, err := rm.targetRef(d.Repository, opts...)
```

要点：

1. 实验性 OCI 1.1 路径：先 HEAD 获取 subject descriptor，上传签名 blob 与空 config，再解包/构造 manifest，把 `Config.MediaType` 设为 `artifactType("sig")`（L268-269）、`Subject` 设为 subject descriptor（L270）。
2. 之后构造 referrer manifest 并 `remotePut`，在 stderr 打印提示（L277；L276 为遗留标记注释，注释中未节选）。
3. 与 legacy `WriteSignatures`（L173-191）不同，该路径不使用 `.sig` tag，而是把签名作为 subject 的 OCI referrer；`attachmentExperimentalOCI`/`verifyImageSignaturesExperimentalOCI` 读取时按 artifactType `("sig")` 查询并只取最后一条结果（多条警告）。

### 2.3 `writeEmptyConfigLayer`

原文件 `pkg/oci/remote/write.go` L295-310：

```go
func writeEmptyConfigLayer(o *options) (v1.Hash, int64, error) {
	configLayer := static.NewLayer([]byte("{}"), "application/vnd.oci.image.config.v1+json")
	configDigest, err := configLayer.Digest()
	if err != nil {
		return v1.Hash{}, 0, fmt.Errorf("failed to calculate digest: %w", err)
	}
	configSize, err := configLayer.Size()
	if err != nil {
		return v1.Hash{}, 0, fmt.Errorf("failed to calculate size: %w", err)
	}
	err = remoteWriteLayer(o.TargetRepository, configLayer, o.ROpt...)
	if err != nil {
		return v1.Hash{}, 0, fmt.Errorf("failed to upload layer: %w", err)
	}
	return configDigest, configSize, nil
}
```

要点：

1. 该函数上传内容为 `{}` 的空 config layer，并声明其媒体类型为 `application/vnd.oci.image.config.v1+json`。
2. `BUNDLE_SPEC.md:81-93` 描述空 config 为 `application/vnd.oci.empty.v1+json`；而 `WriteReferrer`（L374-390）在 manifest 的 Config descriptor 上把 mediaType 覆写为 `application/vnd.oci.empty.v1+json`，并设置 `Config.ArtifactType`。
3. 因此 config blob 自身声明的媒体类型与 manifest descriptor 的声明不一致；检测上可同时观察 blob 上传的 mediaType 与 manifest 的 config descriptor 字段，这种差异可能被某些扫描器/客户端利用或忽略。

### 2.4 `WriteReferrer`

原文件 `pkg/oci/remote/write.go` L314-390：

```go
func WriteReferrer(d name.Digest, artifactType string, layers []v1.Layer, annotations map[string]string, opts ...Option) error {
	o := makeOptions(d.Repository, opts...)

	signTarget := d.String()
	ref, err := name.ParseReference(signTarget, o.NameOpts...)
	if err != nil {
		return err
	}
	desc, err := remoteHead(ref, o.ROpt...)
	if err != nil {
		return err
	}

	// Write the empty config layer
	configDigest, configSize, err := writeEmptyConfigLayer(o)
	if err != nil {
		return err
	}

	layerDescriptors := make([]v1.Descriptor, len(layers))
	for i, layer := range layers {
		mediaType, err := layer.MediaType()
		if err != nil {
			return fmt.Errorf("failed to get media type: %w", err)
		}
		layerDigest, err := layer.Digest()
		if err != nil {
			return fmt.Errorf("failed to calculate digest: %w", err)
		}
		layerSize, err := layer.Size()
		if err != nil {
			return fmt.Errorf("failed to calculate size: %w", err)
		}

		err = remoteWriteLayer(o.TargetRepository, layer, o.ROpt...)
		if err != nil {
			return fmt.Errorf("failed to upload layer: %w", err)
		}
		layerDescriptors[i] = v1.Descriptor{
			MediaType: mediaType,
			Digest:    layerDigest,
			Size:      layerSize,
			Annotations: map[string]string{
				"org.opencontainers.image.title": fmt.Sprintf("%s-%s.sigstore.json", layerDigest.Algorithm, layerDigest.Hex),
			},
		}
		// Preserve per-layer annotations when available (e.g. from oci.Signature
		// objects that carry certificate, chain, and RFC3161 timestamp annotations).
		if al, ok := layer.(interface {
			Annotations() (map[string]string, error)
		}); ok {
			if ann, err := al.Annotations(); err == nil && len(ann) > 0 {
				for k, v := range ann {
					layerDescriptors[i].Annotations[k] = v
				}
			}
		}
	}

	// Create a manifest that includes the blob as a layer
	manifest := referrerManifest{v1.Manifest{
		SchemaVersion: 2,
		MediaType:     types.OCIManifestSchema1,
		Config: v1.Descriptor{
			MediaType:    types.MediaType("application/vnd.oci.empty.v1+json"),
			ArtifactType: artifactType,
			Digest:       configDigest,
			Size:         configSize,
		},
		Layers: layerDescriptors,
		Subject: &v1.Descriptor{
			MediaType: desc.MediaType,
			Digest:    desc.Digest,
			Size:      desc.Size,
		},
		Annotations: annotations,
	}, artifactType}
```

要点：

1. `WriteReferrer` 先 HEAD subject 获取 descriptor；然后上传空 config 与每个 layer；对 layer descriptor 设置 `title` 注记（`{alg}-{hex}.sigstore.json` 形式，L356-358），并保留 layer 原生注记（L360-370）。
2. 构造 manifest：SchemaVersion 2、`MediaType` 为 `OCIManifestSchema1`、`Config.MediaType` 为 `application/vnd.oci.empty.v1+json`、`Config.ArtifactType` 为传入的 artifactType、包含 Layers/Subject/Annotations（L374-390）。
3. `targetRef` 取 manifest digest 后 `remotePut`（L470-481 的辅助函数）；`WriteAttestationNewBundleFormat` 与 `WriteAttestationsReferrer` 都以它为基础。任何 subject 不存在或权限错误都会在 HEAD/PUT 阶段失败。

### 2.5 `WriteAttestationNewBundleFormat`

原文件 `pkg/oci/remote/write.go` L404-421：

```go
func WriteAttestationNewBundleFormat(d name.Digest, bundleBytes []byte, predicateType string, opts ...Option) error {
	// generate bundle media type string
	bundleMediaType, err := sgbundle.MediaTypeString("0.3")
	if err != nil {
		return fmt.Errorf("failed to generate bundle media type string: %w", err)
	}

	// Write the bundle layer
	layer := static.NewLayer(bundleBytes, types.MediaType(bundleMediaType))

	annotations := map[string]string{
		"org.opencontainers.image.created": time.Now().UTC().Format(time.RFC3339),
		"dev.sigstore.bundle.content":      "dsse-envelope",
		BundlePredicateType:                predicateType,
	}

	return WriteReferrer(d, bundleMediaType, []v1.Layer{layer}, annotations, opts...)
}
```

要点：

1. 该函数把新格式 bundle 作为 layer 写入：layer mediaType 使用 `sgbundle.MediaTypeString("0.3")`（L406）；layer 内容为 bundle 字节。
2. 生成 manifest 注记：创建时间、`dev.sigstore.bundle.content=dsse-envelope`、`dev.sigstore.bundle.predicateType`（L414-418）；随后调用 `WriteReferrer(d, bundleMediaType, [layer], annotations)`。
3. 这些注记与 bundle 内部内容（DSSE envelope/签名）可能不一致（注记是调用方提供的摘要信息）；验证仍以 bundle 内部字段为准，但检测上注记可用于分类/筛选。

### 2.6 `Referrers` 的 artifactType 过滤与目标仓库覆盖

原文件 `pkg/oci/remote/referrers.go` L24-41：

```go
var remoteReferrers = remote.Referrers

// Referrers fetches references using registry options.
func Referrers(d name.Digest, artifactType string, opts ...Option) (*v1.IndexManifest, error) {
	o := makeOptions(name.Repository{}, opts...)
	if (o.TargetRepository != name.Repository{}) {
		d = o.TargetRepository.Digest(d.DigestStr())
	}

	rOpt := o.ROpt
	if artifactType != "" {
		rOpt = append(rOpt, remote.WithFilter("artifactType", artifactType))
	}
	idx, err := remoteReferrers(d, rOpt...)
	if err != nil {
		return nil, err
	}
	return idx.IndexManifest()
```

要点：

1. `Referrers` 先按选项构造 `options`；若设置 `TargetRepository`（来自 `COSIGN_REPOSITORY` 等），把查询的 digest 替换为目标 repository 下的 digest（L29-31）。
2. 仅当 `artifactType` 非空时添加 `remote.WithFilter("artifactType", artifactType)`（L34-36）；否则向底层 `remoteReferrers` 发送无过滤请求（L37-41）。
3. `GetBundles` 调用的 `Referrers(digest, "", ...)` 因此不过滤 artifactType，会返回所有类型的 referrer；`attachmentExperimentalOCI` 会传 `("sig")` 过滤，`WriteAttestationsReferrer` 以 `ctypes.IntotoPayloadType` 写入。

### 2.7 `mutate.Signature`：注记级变更与证书/链/时间戳

原文件 `pkg/oci/mutate/signature.go` L143-219：

```go
// Signature returns a new oci.Signature based on the provided original, plus the requested mutations.
func Signature(original oci.Signature, opts ...SignatureOption) (oci.Signature, error) {
	newSig := sigWrapper{wrapped: original}

	so := makeSignatureOption(opts...)
	oldAnn, err := original.Annotations()
	if err != nil {
		return nil, fmt.Errorf("could not get annotations from signature to mutate: %w", err)
	}

	var newAnn map[string]string
	if so.annotations != nil {
		newAnn = copyAnnotations(so.annotations)
		newAnn[static.SignatureAnnotationKey] = oldAnn[static.SignatureAnnotationKey]
		for _, key := range []string{static.BundleAnnotationKey, static.CertificateAnnotationKey, static.ChainAnnotationKey, static.RFC3161TimestampAnnotationKey} {
			if val, isSet := oldAnn[key]; isSet {
				newAnn[key] = val
			} else {
				delete(newAnn, key)
			}
		}
	} else {
		newAnn = copyAnnotations(oldAnn)
	}

	if so.bundle != nil {
		newSig.bundle = so.bundle
		b, err := json.Marshal(so.bundle)
		if err != nil {
			return nil, err
		}
		newAnn[static.BundleAnnotationKey] = string(b)
	}

	if so.rfc3161Timestamp != nil {
		newSig.rfc3161Timestamp = so.rfc3161Timestamp
		b, err := json.Marshal(so.rfc3161Timestamp)
		if err != nil {
			return nil, err
		}
		newAnn[static.RFC3161TimestampAnnotationKey] = string(b)
	}

	if so.cert != nil {
		var cert *x509.Certificate
		var chain []*x509.Certificate

		certs, err := cryptoutils.LoadCertificatesFromPEM(bytes.NewReader(so.cert))
		if err != nil {
			return nil, err
		}
		if len(certs) == 0 {
			return nil, errors.New("no certificates found in the provided certificate PEM")
		}
		newAnn[static.CertificateAnnotationKey] = string(so.cert)
		cert = certs[0]

		delete(newAnn, static.ChainAnnotationKey)
		if so.chain != nil {
			chain, err = cryptoutils.LoadCertificatesFromPEM(bytes.NewReader(so.chain))
			if err != nil {
				return nil, err
			}
			newAnn[static.ChainAnnotationKey] = string(so.chain)
		}

		newSig.cert = cert
		newSig.chain = chain
	}

	if so.mediaType != "" {
		newSig.mediaType = so.mediaType
	}

	newSig.annotations = newAnn

	return &newSig, nil
```

要点：

1. `Signature(original, opts...)` 构造 `sigWrapper`；若传入了注解选项，则复制新注解，强制保留原签名注记 `SignatureAnnotationKey`，并对 bundle/certificate/chain/rfc3161 四个键按“原存在则保留、原缺失则删除”处理（L153-166）。
2. 若设置 bundle 或 RFC3161，则把对象 JSON 序列化写入对应注记（L168-184）；若设置证书，则解析 PEM 取首张为叶证书、删除旧链注记、按需写入新链并保留原始 PEM 字符串（L186-211）；mediaType 可在传入时覆盖（L213-215）。
3. 该函数不修改 payload/签名字节（`Payload`/`Signature` 委托原对象）；它改变的是注记元数据。因此替换证书/链/bundle 并不改变被签名的 payload，但会改变验证时使用的证书/时间证据——这可能被用于替换/擦除证据（需与签名原文一致性校验结合）。

## 3. attach、bundle 转换、fetch 与策略评估

### 3.1 `attach signature` 命令

原文件 `cmd/cosign/cli/attach/sig.go` L37-77：

```go
func SignatureCmd(ctx context.Context, regOpts options.RegistryOptions, sigRef, payloadRef, certRef, certChainRef, timeStampedSigRef, rekorBundleRef, imageRef string) error {
	ref, err := name.ParseReference(imageRef, regOpts.NameOptions()...)
	if err != nil {
		return err
	}
	ociremoteOpts, err := regOpts.ClientOpts(ctx)
	if err != nil {
		return err
	}
	digest, err := ociremote.ResolveDigest(ref, ociremoteOpts...)
	if err != nil {
		return err
	}

	// Detect if we are using new bundle format
	b, err := sgbundle.LoadJSONFromPath(payloadRef)
	if err == nil {
		return attachAttestationNewBundle(ociremoteOpts, b, digest)
	}

	var payload []byte
	if payloadRef == "" {
		payload, err = cosign.ObsoletePayload(ctx, digest, nil)
	} else {
		payload, err = os.ReadFile(filepath.Clean(payloadRef))
	}
	if err != nil {
		return err
	}

	b64SigBytes, err := signatureBytes(sigRef)
	if err != nil {
		return err
	} else if len(b64SigBytes) == 0 {
		return errors.New("empty signature")
	}

	sig, err := static.NewSignature(payload, string(b64SigBytes))
	if err != nil {
		return err
	}
```

要点：

1. 入口先 `ResolveDigest` 解析目标；当 `payloadRef` 非空且 `sgbundle.LoadJSONFromPath` 解析成功时，转 `attachAttestationNewBundle`（L52-55）走新格式附件路径。
2. 若 `payloadRef` 为空，使用 `ObsoletePayload`（L58-59）；随后读取签名文件/字节，构造 `static.NewSignature`。
3. 该分支表明 `attach signature` 既能附 legacy 签名也能附新 bundle：判断依据是 payload 文件是否能被 `sgbundle.LoadJSONFromPath`（携带 bundle options）成功解析，属于内容嗅探而非显式 flag。

### 3.2 `signatureBytes` 与 `signatureType`

原文件 `cmd/cosign/cli/attach/sig.go` L149-177：

```go
func signatureBytes(sigRef string) ([]byte, error) {
	// sigRef can be "-", a string or a file.
	var sig []byte
	var err error
	switch signatureType(sigRef) {
	case StdinSignature:
		sig, err = io.ReadAll(os.Stdin)
	case RawSignature:
		return []byte(sigRef), nil
	case FileSignature:
		sig, err = os.ReadFile(filepath.Clean(sigRef))
	default:
		return nil, errors.New("unknown signature arg type")
	}
	if err != nil {
		return nil, err
	}
	// Files and stdin commonly carry a trailing newline (e.g. from `jq -r ... >
	// file` or `echo`). Strip surrounding whitespace so it isn't stored verbatim
	// as part of the signature annotation value.
	return bytes.TrimSpace(sig), nil
}

func signatureType(sigRef string) SignatureArgType {
	if sigRef == "-" {
		return StdinSignature
	}
	return FileSignature
}
```

要点：

1. `signatureBytes`（L149-170）支持 `-` 从 stdin 读取、从文件读取并 `TrimSpace`；若对象是 base64 字符串则直接使用，否则当作原始签名字节（`RawSignature` 分支）。
2. `signatureType`（L172-177）仅在参数为 `-` 时返回 `Stdin`，其它情况返回 `FileSignature`；`RawSignature` 分支在静态阅读中不可达（参数无法被识别为 `RawSignature`）。
3. `signatureBytes` 的 `TrimSpace` 会去掉文件首尾空白（包括换行/base64 padding 周围空白），可能影响“原始签名字节”的精确性；对于从文件读取的 base64 签名通常无影响。

### 3.3 `create-from-container` 的组装循环

原文件 `cmd/cosign/cli/bundle/create_from_container.go` L126-178：

```go
	if len(sigLayers) != 0 {
		ui.Warnf(ctx, "unable to convert signatures into attestations; skipping")
	}

	if len(attLayers) == 0 {
		return fmt.Errorf("no attestations found for %s", digest.String())
	}

	var converted, skipped int

	for _, layer := range attLayers {
		payload, err := layer.Payload()
		if err != nil {
			return err
		}
		var envelope dsse.Envelope
		if err := json.Unmarshal(payload, &envelope); err != nil {
			return fmt.Errorf("parsing attestation envelope: %w", err)
		}
		if len(envelope.Signatures) == 0 {
			return fmt.Errorf("attestation envelope has no signatures")
		}
		sigBytes, err := base64.StdEncoding.DecodeString(envelope.Signatures[0].Sig)
		if err != nil {
			return err
		}
		if _, ok := existing[string(sigBytes)]; ok {
			skipped++
			continue
		}

		predicateType, err := predicateTypeFromEnvelope(&envelope)
		if err != nil {
			return err
		}

		b, err := c.assemble(ctx, layer, payload, nil, &envelope, sigVerifier, rekorClient)
		if err != nil {
			return fmt.Errorf("assembling attestation bundle: %w", err)
		}
		bundleBytes, err := b.MarshalJSON()
		if err != nil {
			return err
		}
		if err := ociremote.WriteAttestationNewBundleFormat(digest, bundleBytes, predicateType, ociremoteOpts...); err != nil {
			return fmt.Errorf("writing attestation bundle: %w", err)
		}
		existing[string(sigBytes)] = struct{}{}
		converted++
	}

	ui.Infof(ctx, "Converted %d legacy attestation(s) for %s; skipped %d already present", converted, digest.String(), skipped)
	return nil
```

要点：

1. 如果容器已有签名（`existingSignatures` 非空），仅警告并继续（L126-128）；若没有 attestation 则报错（L130-132）。
2. 遍历层：取 `Payload` 解析 DSSE envelope；要求 `Signatures` 非空并取 `Signatures[0].Sig` 做 base64 解码（L148）；若签名已存在于已有集合则跳过（L152-155）；读取 `predicateTypeFromEnvelope`（L157）后调用 `assemble`、`MarshalJSON`、`WriteAttestationNewBundleFormat`（L170），最后汇总 Info。
3. 该流程只处理每个 DSSE 的第一个签名（`Signatures[0]`），多签 attestation 的其它签名会被丢弃；对已有 bundle 的判重按签名原始字节集合（见 3.4 后的 `existingSignatures` 说明）。这是静态观察到的功能边界。

### 3.4 `FetchSignatures`：空、上限与并发

原文件 `pkg/cosign/fetch.go` L84-138：

```go
func FetchSignatures(se oci.SignedEntity) ([]SignedPayload, error) {
	sigs, err := se.Signatures()
	if err != nil {
		return nil, fmt.Errorf("remote image: %w", err)
	}
	l, err := sigs.Get()
	if err != nil {
		return nil, fmt.Errorf("fetching signatures: %w", err)
	}
	if len(l) == 0 {
		return nil, errors.New("no signatures associated")
	}
	if len(l) > maxAllowedSigsOrAtts {
		return nil, fmt.Errorf("maximum number of signatures on an image is %d, found %d", maxAllowedSigsOrAtts, len(l))
	}

	signatures := make([]SignedPayload, len(l))
	var g errgroup.Group
	g.SetLimit(runtime.NumCPU())
	for i, sig := range l {
		i, sig := i, sig
		g.Go(func() error {
			var err error
			signatures[i].Payload, err = sig.Payload()
			if err != nil {
				return err
			}
			signatures[i].Base64Signature, err = sig.Base64Signature()
			if err != nil {
				return err
			}
			signatures[i].Cert, err = sig.Cert()
			if err != nil {
				return err
			}
			signatures[i].Chain, err = sig.Chain()
			if err != nil {
				return err
			}

			signatures[i].RFC3161Timestamp, err = sig.RFC3161Timestamp()
			if err != nil {
				return err
			}

			signatures[i].Bundle, err = sig.Bundle()
			return err
		})
	}
	if err := g.Wait(); err != nil {
		return nil, err
	}

	return signatures, nil
}
```

要点：

1. 先取签名集合；空集合直接报错；`len > maxAllowedSigsOrAtts`（100，L37）报错；随后按 `runtime.NumCPU()` 创建 `errgroup` 并发读取每个签名的 payload、base64 签名、证书、链、RFC3161 与 bundle。
2. 并发读取结果写入同一结果切片（按下标）以避免锁；任一子任务失败会使 `errgroup.Wait()` 返回错误；成功时返回 `SignedPayload` 列表。
3. `FetchAttestations`（L148-210）结构类似，但对空集合返回空切片，并支持按 `predicateType` 过滤（base64 解码 payload + `Statement.Unmarshal` 检查）；两个函数共用 100 条上限，但空值语义不同。

### 3.5 `AttestationToPayloadJSON`：谓词类型映射与解码

原文件 `pkg/policy/attestation.go` L58-101：

```go
func AttestationToPayloadJSON(_ context.Context, predicateType string, verifiedAttestation PayloadProvider) ([]byte, string, error) {
	if predicateType == "" {
		return nil, "", errors.New("missing predicate type")
	}
	predicateURI, ok := options.PredicateTypeMap[predicateType]
	if !ok {
		// Not a custom one, use it as is.
		predicateURI = predicateType
	}
	var payloadData map[string]interface{}

	p, err := verifiedAttestation.Payload()
	if err != nil {
		return nil, "", fmt.Errorf("getting payload: %w", err)
	}

	err = json.Unmarshal(p, &payloadData)
	if err != nil {
		return nil, "", fmt.Errorf("unmarshaling payload data")
	}

	var decodedPayload []byte
	val, ok := payloadData["payload"]
	if !ok {
		return nil, "", fmt.Errorf("could not find payload in payload data")
	}
	payloadStr, ok := val.(string)
	if !ok {
		return nil, "", fmt.Errorf("invalid payload: payload field is not a string (got %T)", val)
	}
	decodedPayload, err = base64.StdEncoding.DecodeString(payloadStr)
	if err != nil {
		return nil, "", fmt.Errorf("decoding payload: %w", err)
	}

	// Only apply the policy against the requested predicate type
	statement := &attestation.Statement{}
	if err := statement.UnmarshalJSON(decodedPayload); err != nil {
		return nil, "", fmt.Errorf("unmarshal in-toto statement: %w", err)
	}
	if statement.PredicateType != predicateURI {
		// This is not the predicate we're looking for, so skip it.
		return nil, statement.PredicateType, nil
	}
```

要点：

1. 要求 `predicateType` 非空；`options.PredicateTypeMap` 可把短名映射为完整 URI（否则原样使用）；从 attestation payload JSON 中取出 `payload` 字段做 base64 解码（L74-91）。
2. 解码后反序列化为 `Statement`；若 `statement.PredicateType != 期望 URI`，返回 `nil, statement.PredicateType, nil` 让调用方跳过该 attestation（L98-101）。
3. 后续（L107-164，本页未节选）按 `PredicateCustom`/`Link`/`SLSA`/`SPDX`/`SPDXJSON`/`CycloneDX`/`Vuln` 反序列化并重新 marshal；谓词不匹配的跳过行为在 `verify-attestation` 中与 `checked` 为空时的错误配合，决定“没有匹配谓词”不算成功。

### 3.6 CUE 策略求值

原文件 `pkg/cosign/cue/cue.go` L24-45：

```go
func ValidateJSON(jsonBody []byte, entrypoints []string) error {
	ctx := cuecontext.New()
	bis := load.Instances(entrypoints, nil)

	for _, bi := range bis {
		if bi.Err != nil {
			return bi.Err
		}

		value := ctx.BuildInstance(bi)
		if value.Err() != nil {
			return value.Err()
		}

		err := cuejson.Validate(jsonBody, value)
		if err != nil {
			return err
		}
	}

	return nil
}
```

要点：

1. `ValidateJSON` 创建 CUE context，`load.Instances(entrypoints, nil)` 加载策略文件；逐实例构建 `value`，`cuejson.Validate(jsonBody, value)` 校验输入 JSON。
2. 任一实例加载/构建/校验失败即返回该错误；成功返回 nil。它不返回部分错误列表，与 Rego 的 `[]error` 语义不同。
3. `verify-attestation` 对每个 attestation 先跑 CUE，失败则 `continue` 跳过 Rego 并累积错误；因此 CUE 失败不会同时给出 Rego 结果（`cmd/cosign/cli/verify/verify_attestation.go:247-254`）。

### 3.7 Rego 策略求值

原文件 `pkg/cosign/rego/rego.go` L28-78：

```go
// The query below should meet the following requirements:
// * Provides no Bindings. Do not use a query that sets a variable, e.g. x := data.signature.allow
// * Queries for a single value.
const QUERY = "data.signature.allow"

func ValidateJSON(jsonBody []byte, entrypoints []string) []error {
	ctx := context.Background()

	r := rego.New(
		rego.Query(QUERY),
		rego.Load(entrypoints, nil),
		rego.SetRegoVersion(ast.RegoV0),
	)

	query, err := r.PrepareForEval(ctx)
	if err != nil {
		return []error{err}
	}

	var input interface{}
	dec := json.NewDecoder(bytes.NewBuffer(jsonBody))
	dec.UseNumber()
	if err := dec.Decode(&input); err != nil {
		return []error{err}
	}

	rs, err := query.Eval(ctx, rego.EvalInput(input))
	if err != nil {
		return []error{err}
	}

	// Ensure the resultset contains a single result where the Expression contains a single value
	// which is true and there are no Bindings.
	if rs.Allowed() {
		return nil
	}

	var errs []error
	for _, result := range rs {
		for _, expression := range result.Expressions {
			errs = append(errs, fmt.Errorf("expression value, %v, is not true", expression))
		}
	}

	// When rs.Allowed() is not true and len(rs) is 0, the result is undefined. This is a policy
	// check failure.
	if len(errs) == 0 {
		errs = append(errs, fmt.Errorf("result is undefined for query '%s'", QUERY))
	}
	return errs
}
```

要点：

1. 固定查询 `data.signature.allow`（L28-31），并显式 `SetRegoVersion(ast.RegoV0)`（L39）；输入 JSON 用 `json.Decoder` + `UseNumber` 解码（L47-52）。
2. `PrepareForEval`/`Eval` 出错或非 true 时返回错误列表；只有 `rs.Allowed()` 为真才返回 nil（L59-63）。否则逐表达式收集 `expression value, %v, is not true`；若结果集为空（undefined）返回 `result is undefined for query 'data.signature.allow'`（L65-77）。
3. 静态观察：策略必须是 Rego V0 语法、只暴露单值 `data.signature.allow` 且无绑定变量；返回 `true` 之外的任何值（对象、数组、多结果）都会失败。这是严格的策略契约，误用会导致误拒绝/误报。

### 3.8 payload 大小上限

原文件 `internal/pkg/cosign/payload/size/size.go` L22-45：

```go
const defaultMaxSize = uint64(134217728) // 128MiB

// MaxSize returns the configured maximum layer size in bytes. Callers that read
// a decompressed stream need the limit itself, because the size a registry
// declares is the compressed size and so does not bound what the read produces.
func MaxSize() uint64 {
	maxSize := defaultMaxSize
	maxSizeOverride, exists := env.LookupEnv(env.VariableMaxAttachmentSize)
	if exists {
		parsed, err := humanize.ParseBytes(maxSizeOverride)
		if err == nil {
			maxSize = parsed
		}
	}
	return maxSize
}

func CheckSize(size uint64) error {
	maxSize := MaxSize()
	if size > maxSize {
		return NewMaxLayerSizeExceeded(size, maxSize)
	}
	return nil
}
```

要点：

1. 默认 `defaultMaxSize` 为 134,217,728 字节（128 MiB，L22）；`MaxSize()` 读取 `COSIGN_MAX_ATTACHMENT_SIZE` 并通过 `humanize.ParseBytes` 解析（解析失败则用默认值，L27-37）。
2. `CheckSize(size)` 大于上限时返回 `MaxLayerSizeExceeded`（L39-45）；被 `pkg/oci/internal/signature/layer.go:60-81`、`pkg/oci/remote/signatures.go:99-113`、`pkg/oci/remote/remote.go:232-252` 等调用。
3. 静态观察：`remote.Signatures` 同时限制压缩大小（`CheckSize`）和解压后大小（`readCapped`）；`attached.Payload` 仅做声明大小 `CheckSize` 后读取 raw 层，未做解压后字节上限（两者在阶段注释 04/05 均有源码依据）。`COSIGN_MAX_ATTACHMENT_SIZE` 可调大/调小上限，影响拒绝服务面与兼容性。

## 4. 验证 CLI 分发与 sigstore bundle 验证流程

### 4.1 `verify` 的新/旧分发与输出

原文件 `cmd/cosign/cli/verify/verify.go` L250-282：

```go
		} else {
			ref, err := name.ParseReference(img, c.NameOptions...)
			if err != nil {
				return fmt.Errorf("parsing reference: %w", err)
			}

			if co.NewBundleFormat {
				// OCI bundle always contains attestation
				verified, bundleVerified, err = cosign.VerifyImageAttestations(ctx, ref, co, c.NameOptions...)
				if err != nil {
					return err
				}

				verifiedOutput, err := transformOutput(verified, ref.Name())
				if err != nil {
					return err
				}
				if len(verifiedOutput) == 0 {
					return fmt.Errorf("no matching signatures exist")
				}
				verified = verifiedOutput
			} else {
				ref, err = sign.GetAttachedImageRef(ref, c.Attachment, ociremoteOpts...)
				if err != nil {
					return fmt.Errorf("resolving attachment type %s for image %s: %w", c.Attachment, img, err)
				}

				verified, bundleVerified, err = cosign.VerifyImageSignatures(ctx, ref, co)
				if err != nil {
					return cosignError.WrapError(err)
				}
			}

```

要点：

1. 非本地镜像分支解析引用；若 `NewBundleFormat` 为真，调用 `cosign.VerifyImageAttestations`（注释：OCI bundle 总是包含 attestation，L256-258），再 `transformOutput` 把签名型 in-toto 语句转回 `SimpleContainerImage`；输出列表为空则报 `no matching signatures exist`（L262-270）。
2. 若 `NewBundleFormat` 为假（legacy），先 `GetAttachedImageRef` 解析附件类型（`sbom` 等），再 `VerifyImageSignatures`（L271-281）；legacy 路径的错误经 `cosignError.WrapError` 包装后返回（L279）。
3. 之后 `PrintVerificationHeader` 与 `PrintVerification` 打印结果（L283-284）。L219 的遗留标记注释（逻辑重构注释）未被节选；该段之前 L227-247 处理本地镜像的对应分支。

### 4.2 `transformOutput`

原文件 `cmd/cosign/cli/verify/verify.go` L291-347：

```go
func transformOutput(verified []oci.Signature, name string) (verifiedOutput []oci.Signature, err error) {
	for _, v := range verified {
		dssePayload, err := v.Payload()
		if err != nil {
			continue
		}
		var dsseEnvelope dsse.Envelope
		err = json.Unmarshal(dssePayload, &dsseEnvelope)
		if err != nil {
			continue
		}
		if dsseEnvelope.PayloadType != in_toto.PayloadType {
			continue
		}
		intotoStatement := &attestation.Statement{}
		err = intotoStatement.UnmarshalJSON(dsseEnvelope.Payload)
		if err != nil {
			continue
		}
		if len(intotoStatement.Subject) < 1 || len(intotoStatement.Subject[0].Digest) < 1 {
			continue
		}
		if intotoStatement.PredicateType != types.CosignSignPredicateType {
			continue
		}

		var digest string
		for k, v := range intotoStatement.Subject[0].Digest {
			digest = k + ":" + v
		}
		annotations := intotoStatement.Subject[0].Annotations.AsMap()

		sci := payload.SimpleContainerImage{
			Critical: payload.Critical{
				Identity: payload.Identity{
					DockerReference: name,
				},
				Image: payload.Image{
					DockerManifestDigest: digest,
				},
				Type: intotoStatement.PredicateType,
			},
			Optional: annotations,
		}
		p, err := json.Marshal(sci)
		if err != nil {
			return nil, err
		}
		att, err := static.NewAttestation(p)
		if err != nil {
			return nil, err
		}
		verifiedOutput = append(verifiedOutput, att)
	}

	return verifiedOutput, nil
}
```

要点：

1. 对每个已验证对象取 payload，解析 DSSE envelope，要求 `PayloadType` 为 in-toto；解析 `Statement`，要求 subject 至少一个且 digest 非空；仅当 `PredicateType == types.CosignSignPredicateType` 时转换，其它谓词跳过。
2. 取第一个 subject 的 Digest map 拼出 `alg:digest`（L317-320：循环直接覆盖局部变量 `digest`，多个算法键时最终取值取决于 map 遍历顺序，属于静态观察到的非确定性）；取 `subject.Annotations.AsMap()` 作为 `Optional`，构造 `payload.SimpleContainerImage` 并 marshal，再 `static.NewAttestation` 包装（L323-343）。
3. 转换后的对象以 `simple.Signing`/`SimpleContainerImage` 格式输出，使新格式 `verify` 的输出形状与 legacy 兼容；如果 DSSE payload 不是 in-toto、predicateType 不同或 subject 为空，该 attestation 不会出现在 `verifiedOutput` 中，可能导致“签名有效但 `verify` 报 no matching signatures”的现象。

### 4.3 `verify-attestation` 策略循环

原文件 `cmd/cosign/cli/verify/verify_attestation.go` L230-278：

```go
		var checked []oci.Signature
		var validationErrors []error
		// To aid in determining if there's a mismatch in what predicateType
		// we're looking for and what we checked, keep track of them here so
		// that we can help the user figure out if there's a typo, etc.
		checkedPredicateTypes := []string{}
		for _, vp := range verified {
			payload, gotPredicateType, err := policy.AttestationToPayloadJSON(ctx, c.PredicateType, vp)
			if err != nil {
				return fmt.Errorf("converting to consumable policy validation: %w", err)
			}
			checkedPredicateTypes = append(checkedPredicateTypes, gotPredicateType)
			if len(payload) == 0 {
				// This is not the predicate type we're looking for.
				continue
			}

			if len(cuePolicies) > 0 {
				ui.Infof(ctx, "will be validating against CUE policies: %v", cuePolicies)
				cueValidationErr := cue.ValidateJSON(payload, cuePolicies)
				if cueValidationErr != nil {
					validationErrors = append(validationErrors, cueValidationErr)
					continue
				}
			}

			if len(regoPolicies) > 0 {
				ui.Infof(ctx, "will be validating against Rego policies: %v", regoPolicies)
				regoValidationErrs := rego.ValidateJSON(payload, regoPolicies)
				if len(regoValidationErrs) > 0 {
					validationErrors = append(validationErrors, regoValidationErrs...)
					continue
				}
			}

			checked = append(checked, vp)
		}

		if len(validationErrors) > 0 {
			ui.Infof(ctx, "There are %d number of errors occurred during the validation:\n", len(validationErrors))
			for _, v := range validationErrors {
				ui.Infof(ctx, "- %v", v)
			}
			return fmt.Errorf("%d validation errors occurred", len(validationErrors))
		}

		if len(checked) == 0 {
			return fmt.Errorf("none of the attestations matched the predicate type: %s, found: %s", c.PredicateType, strings.Join(checkedPredicateTypes, ","))
		}
```

要点：

1. 对每个已验证 attestation 调用 `policy.AttestationToPayloadJSON(ctx, c.PredicateType, vp)`；错误直接返回；实际 predicateType 记入 `checkedPredicateTypes`；payload 为空（predicate 不匹配）则跳过（L230-245）。
2. 若配置了 CUE 策略，`ui.Infof` 后 `cue.ValidateJSON`；失败则累积错误并 `continue` 跳过 Rego。若配置了 Rego，`rego.ValidateJSON` 返回的错误全部累积；通过者加入 `checked`（L247-266）。
3. 若有 `validationErrors`，打印错误数量与详情并返回 `%d validation errors occurred`（L268-274）；若 `checked` 为空，返回 `none of the attestations matched the predicate type: %s, found: %s`（L276-278）；L280 为遗留标记注释（未节选），L281-283 打印 header 与 text 输出。注意这个循环对每个 attestation 独立校验，但错误/通过是全局集合语义。

### 4.4 `verify-blob` 新 bundle 分支

原文件 `cmd/cosign/cli/verify/verify_blob.go` L122-169：

```go
	co.NewBundleFormat = c.KeyOpts.NewBundleFormat && checkNewBundle(c.BundlePath, co.BundleOptions()...)
	vOfflineKey := verifyOfflineWithKey(c.KeyRef, c.CertRef, c.Sk, co)

	// User provides a key or certificate. Otherwise, verification requires a Fulcio certificate
	// provided in an attached bundle or OCI annotation.
	var closeSV func()
	var cert *x509.Certificate
	co.SigVerifier, cert, closeSV, err = LoadVerifierFromKeyOrCert(ctx, c.KeyRef, c.Slot, c.CertRef, "", c.HashAlgorithm, c.Sk, true, co)
	if err != nil {
		return fmt.Errorf("loading verifier from key opts: %w", err)
	}
	defer closeSV()

	err = SetTrustedMaterial(ctx, c.TrustedRootPath, c.CertChain, c.CARoots, c.CAIntermediates, c.TSACertChainPath, vOfflineKey, co)
	if err != nil {
		return fmt.Errorf("setting trusted material: %w", err)
	}

	if err = CheckSigstoreBundleUnsupportedOptions(*c, vOfflineKey, co); err != nil {
		return err
	}

	if co.NewBundleFormat {
		bundle, err := sgbundle.LoadJSONFromPath(c.BundlePath, co.BundleOptions()...)
		if err != nil {
			return err
		}

		var artifactPolicyOption sgverify.ArtifactPolicyOption
		blobBytes, err := payloadBytes(blobRef)
		if err != nil {
			alg, digest, payloadDigestError := payloadDigest(blobRef)
			if payloadDigestError != nil {
				return err
			}
			artifactPolicyOption = sgverify.WithArtifactDigest(alg, digest)
		} else {
			artifactPolicyOption = sgverify.WithArtifact(bytes.NewReader(blobBytes))
		}

		_, err = cosign.VerifyNewBundle(ctx, co, artifactPolicyOption, bundle)
		if err != nil {
			return err
		}

		ui.Infof(ctx, "Verified OK")
		return nil
	}
```

要点：

1. 新格式开关只在 `KeyOpts.NewBundleFormat` 且 `checkNewBundle(bundlePath)` 成功时为真（L122）；随后加载 verifier/cert、SetTrustedMaterial、CheckSigstoreBundleUnsupportedOptions（L127-142）。
2. 新格式分支：`sgbundle.LoadJSONFromPath` 加载 bundle；对 blob 目标先尝试 `payloadBytes(blobRef)`，成功则 `WithArtifact(bytes.NewReader(blobBytes))`，失败则把目标当 `alg:digest` 用 `payloadDigest` 解析并 `WithArtifactDigest(alg, digest)`（L150-160）；`cosign.VerifyNewBundle` 验证后输出 `Verified OK` 并返回（L162-168）。
3. 若 blob 既不能读取也不是合法 digest，`payloadDigest` 会报 `invalid digest format`；legacy 分支（L171-291）则要求 `--trusted-root` 不能用于旧格式、RFC3161 路径与 `UseSignedTimestamps` 必须成对，并走 `VerifyBlobSignature`。

### 4.5 `AssembleNewBundleFromPayload` 前半：内容类型与验证材料

原文件 `cmd/cosign/cli/verify/verify_bundle.go` L54-129：

```go
func AssembleNewBundleFromPayload(ctx context.Context, payload, sigBytes, signedTimestamp []byte, envelope *dsse.Envelope, cert *x509.Certificate, ignoreTlog bool, sigVerifier signature.Verifier, pkOpts []signature.PublicKeyOption, rekorClient *client.Rekor) (*sgbundle.Bundle, error) {
	buf := bytes.NewBuffer(payload)
	digest := sha256.Sum256(buf.Bytes())

	pb := &protobundle.Bundle{
		MediaType:            "application/vnd.dev.sigstore.bundle+json;version=0.3",
		VerificationMaterial: &protobundle.VerificationMaterial{},
	}

	if envelope != nil && len(envelope.Signatures) > 0 {
		sigDecode, err := base64.StdEncoding.DecodeString(envelope.Signatures[0].Sig)
		if err != nil {
			return nil, err
		}

		sig := &protodsse.Signature{
			Sig: sigDecode,
		}

		payloadDecode, err := base64.StdEncoding.DecodeString(envelope.Payload)
		if err != nil {
			return nil, err
		}

		pb.Content = &protobundle.Bundle_DsseEnvelope{
			DsseEnvelope: &protodsse.Envelope{
				Payload:     payloadDecode,
				PayloadType: envelope.PayloadType,
				Signatures:  []*protodsse.Signature{sig},
			},
		}
	} else {
		pb.Content = &protobundle.Bundle_MessageSignature{
			MessageSignature: &protocommon.MessageSignature{
				MessageDigest: &protocommon.HashOutput{
					Algorithm: protocommon.HashAlgorithm_SHA2_256,
					Digest:    digest[:],
				},
				Signature: sigBytes,
			},
		}
	}

	if cert != nil {
		pb.VerificationMaterial.Content = &protobundle.VerificationMaterial_Certificate{
			Certificate: &protocommon.X509Certificate{
				RawBytes: cert.Raw,
			},
		}
	} else if sigVerifier != nil {
		pub, err := sigVerifier.PublicKey(pkOpts...)
		if err != nil {
			return nil, err
		}
		pubKeyBytes, err := x509.MarshalPKIXPublicKey(pub)
		if err != nil {
			return nil, err
		}
		hashedBytes := sha256.Sum256(pubKeyBytes)

		pb.VerificationMaterial.Content = &protobundle.VerificationMaterial_PublicKey{
			PublicKey: &protocommon.PublicKeyIdentifier{
				Hint: base64.StdEncoding.EncodeToString(hashedBytes[:]),
			},
		}
	}

	if len(signedTimestamp) > 0 {
		ts := &protocommon.RFC3161SignedTimestamp{
			SignedTimestamp: signedTimestamp,
		}

		pb.VerificationMaterial.TimestampVerificationData = &protobundle.TimestampVerificationData{
			Rfc3161Timestamps: []*protocommon.RFC3161SignedTimestamp{ts},
		}
	}
```

要点：

1. 固定 bundle 媒体类型为 `application/vnd.dev.sigstore.bundle+json;version=0.3`（L58-61）；若 DSSE envelope 有签名，解码 `Signatures[0].Sig` 与 base64 payload 构造 `Bundle_DsseEnvelope`；否则构造 `Bundle_MessageSignature`，摘要为 SHA-256、签名为 `sigBytes`（L63-95）。
2. 证书存在时写入 `VerificationMaterial_Certificate`；否则若有 `sigVerifier`，取其公钥做 PKIX DER 后用 SHA-256 哈希作为 `PublicKeyIdentifier.Hint`（L97-119）。
3. signed timestamp 写入 `TimestampVerificationData.Rfc3161Timestamps`（L121-129）；后半段 L131-178（未节选）会在 `!ignoreTlog` 时调用 `FindTlogEntry`，要求恰好 1 条（0 或 >1 报错），用 `tle.GenerateTransparencyLogEntry` 转成 protobuf tlog 条目并写入，最后 `sgbundle.NewBundle`。该函数说明了 legacy 材料如何补齐为新 bundle，也表明多签名/多 tlog 条目的 legacy 对象在转换时会被拒绝或仅取一个。

### 4.6 `CheckSigstoreBundleUnsupportedOptions`

原文件 `cmd/cosign/cli/verify/common.go` L46-70：

```go
func CheckSigstoreBundleUnsupportedOptions(cmd any, verifyOfflineWithKey bool, co *cosign.CheckOpts) error {
	if !co.NewBundleFormat {
		return nil
	}
	fieldToErr := map[string]string{
		"CertRef":              "certificate must be in bundle and may not be provided using --certificate",
		"CertChain":            "certificate chain must be in bundle and may not be provided using --certificate-chain",
		"CARoots":              "CA roots/intermediates must be provided using --trusted-root",
		"CAIntermediates":      "CA roots/intermediates must be provided using --trusted-root",
		"TSACertChainPath":     "TSA certificate chain path may only be provided using --trusted-root",
		"RFC3161TimestampPath": "RFC3161 timestamp may not be provided using --rfc3161-timestamp",
		"SigRef":               "signature may not be provided using --signature",
		"SCTRef":               "SCT may not be provided using --sct",
	}
	v := reflect.ValueOf(cmd)
	for f, e := range fieldToErr {
		if field := v.FieldByName(f); field.IsValid() && field.String() != "" {
			return fmt.Errorf("unsupported: %s when using --new-bundle-format", e)
		}
	}
	if co.TrustedMaterial == nil && !verifyOfflineWithKey {
		return fmt.Errorf("trusted root is required when using new bundle format")
	}
	return nil
}
```

要点：

1. 新 bundle 格式下，该函数拒绝一批旧选项：`CertRef`、`CertChain`、`CARoots`、`CAIntermediates`、`TSACertChainPath`、`RFC3161TimestampPath`、`SigRef`、`SCTRef`（L50-59）；这与新格式只接受 `--trusted-root` 等选项的设计一致。
2. 之后要求当 `TrustedMaterial` 为空且不是“离线仅用 key 验证”时，必须提供 trusted root（L66-68），否则报 `trusted root is required when using new bundle format`。
3. `verifyOfflineWithKey`（L413-415）判断离线仅用 key 的条件：存在 key/cert/sk 且 `IgnoreTlog` 且无 `UseSignedTimestamps` 且 `TimestampThreshold<=0`。因此新格式下离线公钥验证可以不带 trusted root，但证书/keyless 验证必须加载信任根。

### 4.7 `GetBundles`

原文件 `pkg/cosign/verify.go` L1811-1846：

```go
func GetBundles(_ context.Context, signedImgRef name.Reference, registryClientOpts []ociremote.Option, nameOpts ...name.Option) ([]*sgbundle.Bundle, *v1.Hash, error) {
	// This is a carefully optimized sequence for fetching the signatures of the
	// entity that minimizes registry requests when supplied with a digest input
	digest, err := ociremote.ResolveDigest(signedImgRef, registryClientOpts...)
	if err != nil {
		if terr := (&transport.Error{}); errors.As(err, &terr) && terr.StatusCode == http.StatusNotFound {
			return nil, nil, &ErrImageTagNotFound{
				fmt.Errorf("image tag not found: %w", err),
			}
		}
		return nil, nil, err
	}
	h, err := v1.NewHash(digest.Identifier())
	if err != nil {
		return nil, nil, err
	}

	index, err := ociremote.Referrers(digest, "", registryClientOpts...)
	if err != nil {
		return nil, nil, err
	}

	bundleRepo := digest.Repository
	if targetRepo := ociremote.TargetRepositoryFromOptions(registryClientOpts...); (targetRepo != name.Repository{}) {
		bundleRepo = targetRepo
	}

	var bundles = make([]*sgbundle.Bundle, 0, len(index.Manifests))
	for _, result := range index.Manifests {
		st, err := name.ParseReference(fmt.Sprintf("%s@%s", bundleRepo, result.Digest.String()), nameOpts...)
		if err != nil {
			return nil, nil, err
		}
		bundle, err := ociremote.Bundle(st, registryClientOpts...)
		if err != nil {
			// There may be non-Sigstore referrers in the index, so we can ignore them.
```

要点：

1. `ResolveDigest` 解析目标摘要，404 转 `ErrImageTagNotFound`；随后 `ociremote.Referrers(digest, "", ...)` 查询 subject 的全部 referrer（**不过滤 artifactType**）。
2. 若 `TargetRepositoryFromOptions` 非空（来自 `COSIGN_REPOSITORY`），将 `bundleRepo` 替换为目标仓库（L1833-1836）；遍历 index manifests，逐个解析引用并 `ociremote.Bundle`；失败的 referrer 被 `continue` 静默跳过（L1844-1849，其中 L1847 为遗留标记注释不在节选内）。
3. 收集完后若为空返回 `ErrNoMatchingAttestations`（`no valid bundles exist in registry`）；返回 bundle 列表与 target hash。该函数的“无过滤 + 静默跳过”是重要的静态观察：非 Sigstore referrer 或格式错误的 bundle 不会阻止其它有效 bundle，但也可能在检测中掩盖异常写入。

### 4.8 `verifyImageAttestationsSigstoreBundle` 前半：并发校验与输出包装

原文件 `pkg/cosign/verify.go` L2029-2070：

```go
func verifyImageAttestationsSigstoreBundle(ctx context.Context, signedImgRef name.Reference, co *CheckOpts, nameOpts ...name.Option) (checkedAttestations []oci.Signature, atLeastOneBundleVerified bool, err error) {
	bundles, hash, err := GetBundles(ctx, signedImgRef, co.RegistryClientOpts, nameOpts...)
	if err != nil {
		return nil, false, err
	}

	digestBytes, err := hex.DecodeString(hash.Hex)
	if err != nil {
		return nil, false, err
	}

	artifactPolicyOption := verify.WithArtifactDigest(hash.Algorithm, digestBytes)

	attestations := make([]oci.Signature, len(bundles))
	bundlesVerified := make([]bool, len(bundles))

	workers := co.MaxWorkers
	if co.MaxWorkers == 0 {
		workers = cosign.DefaultMaxWorkers
	}
	t := throttler.New(workers, len(bundles))
	for i, bundle := range bundles {
		go func(bundle *sgbundle.Bundle, index int) {
			var att oci.Signature
			if err := func(bundle *sgbundle.Bundle) error {
				_, err := VerifyNewBundle(ctx, co, artifactPolicyOption, bundle)
				if err != nil {
					return err
				}
				dsse, ok := bundle.Content.(*protobundle.Bundle_DsseEnvelope)
				if !ok {
					return fmt.Errorf("bundle does not contain a DSSE envelope")
				}
				payload, err := json.Marshal(dsse.DsseEnvelope)
				if err != nil {
					return fmt.Errorf("marshaling DSSE envelope: %w", err)
				}

				// We will return a slice of `[]oci.Signature` from this function for compatibility
				// with the rest of the codebase. To do that, we wrap the verification output in a
				// `oci.Signature` using static.NewAttestation(). This type may contain additional
				// data such as the certificate chain, and rekor/tsa data, but for now we only use
```

要点：

1. 调用 `GetBundles` 获取 bundle 列表与 target hash；把 hash 十六进制解码后用 `verify.WithArtifactDigest(hash.Algorithm, digestBytes)` 作为新验证策略（L2030-2040）。
2. 并发 worker 数取 `MaxWorkers`，为 0 时用 `cosign.DefaultMaxWorkers`（L2045-2048）；对每个 bundle 用 `throttler` 并发执行 `VerifyNewBundle`（L2049-2097）。
3. 在成功分支中要求 bundle 内容为 DSSE envelope（L2058-2061），把 `DsseEnvelope` 重新 `json.Marshal`，用 `static.NewAttestation` 包装，若设置了 `ClaimVerifier` 则调用 `ClaimVerifier(att, hash, annotations)`（L2062-2082）；`bundlesVerified[index] = true`（L2083）。L2071 为遗留标记注释（注释中说明返回的 `oci.Signature` 仅含 payload，未携带证书链等），未被节选；后续 L2099-2116 收集结果并计算 `atLeastOneBundleVerified`，为空时返回 `ErrNoMatchingAttestations` 并 join 各 worker 错误。
4. 该函数体现了新格式“验证后重新包装成 `oci.Signature` 以兼容旧接口”的策略：调用方只拿到 DSSE payload 与 Claim 检查结果，时间戳/证书链等验证材料在验证过程中使用但未随输出对象暴露（静态观察，与 L2071 邻近注释一致）。

## 5. 未覆盖范围与静态观察

- **未覆盖范围**：`pkg/oci/remote/signatures.go` 的 `sigs.Get`（L141-159）仅正文提及；`pkg/oci/remote/write.go` 的 `WriteSignedImageIndexImages` 前半（L45-99）、`WriteSignatures`/`WriteAttestations`（L173-213）、`WriteAttestationsReferrer`（L425-453）、`referrerManifest`（L455-485）未节选；`pkg/oci/remote/remote.go` 的 `SignedEntity`（L63-99）、`normalize`/`DockerContentDigest`/`suffixTag`/`signatures`/`attestations`（L103-188）、`attachmentExperimentalOCI`（L255-295）、`attached.Payload`（L232-252）仅正文引用（其中 L273-274/L277 含遗留标记注释未节选）；`pkg/oci/mutate/mutate.go`、`mutate/signatures.go`、`pkg/oci/layout/write.go`、`pkg/oci/remote/options.go`、`cmd/cosign/cli/options/registry.go` 仅主文/正文按行号引用；`cmd/cosign/cli/attach/sig.go` 的 `SignatureCmd` 后半（L77-139）与 `SignatureArgType`（L141-147）未节选；`create_from_container.go` 的 `Exec` 前半/尾部（L49-125、L178-179）、`assemble`（L181-208）、`existingSignatures`（L211-232）、`predicateTypeFromEnvelope`（L234-246）仅正文说明；`pkg/cosign/fetch.go` 的 `FetchSignaturesForReference`/`FetchAttestations`（L72-82、L140-210）与 `LocalSignedPayload` 结构仅概述；`pkg/policy/attestation.go` 的 `PayloadProvider`（L31-40）与反序列化分支（L107-164）未节选；`cmd/cosign/cli/verify/verify.go` 的 `Exec` 前半/尾部（L87-249、L283-289）、`verify_attestation.go` 的前半/尾部（L78-229、L280-287）、`verify_blob.go` 的前半/legacy 分支（L78-121、L171-291）、`verify/common.go` 的其余函数（L74-200、L203-478）仅概述；`pkg/cosign/verify.go` 的 `GetBundles` 尾部（L1848-1860）、`GetLocalBundles`/`getLocalBundleDescriptors`（L1883-2026）与 `verifyImageAttestationsSigstoreBundle` 后半（L2072-2116，含 L2071 遗留标记注释邻近）、本地 bundle 验证函数（L2119-2185）未在本页节选（主文有说明）。
- **静态观察 1（`GetBundles` 无过滤与静默跳过）**：`Referrers(digest, "")`（L1828）不按 artifactType 过滤；`ociremote.Bundle` 失败的 referrer 直接 `continue`（L1844-1849）；空结果才报错。若 registry 中存在被篡改/格式错误的 bundle referrer，该路径可能不向调用方暴露错误；同时非 Sigstore referrer 会被跳过，正常环境中也可能产生同样的“无匹配”。
- **静态观察 2（`transformOutput` 多摘要不确定）**：`verify.go:317-320` 遍历 `intotoStatement.Subject[0].Digest` 直接覆盖 `digest` 变量，多摘要键时输出取决于 map 遍历顺序；这可能影响输出中的 `DockerManifestDigest`（验证本身已在 ClaimVerifier 阶段按 sha256 校验）。
- **静态观察 3（`create_from_container` 只取首签）**：`create_from_container.go:148` 取 `Signatures[0].Sig`，多签名 DSSE 的其它签名不会被写入新 bundle；`existingSignatures`（L211-232）按已有 bundle 的签名原始字节集合判重；`assemble`（L181-208）对 cert 为空且无 sigVerifier、`IgnoreTlog` 且 legacy 含 SET 等情况报错（L194-196）。
- **静态观察 4（`attached.Payload` 与 `Bundle` 的读取上限差异）**：`pkg/oci/remote/signatures.go:99-113` 对 bundle layer 先 `CheckSize` 压缩大小，再 `readCapped` 解压大小；`pkg/oci/remote/remote.go:232-252` 的 `attached.Payload` 只对声明大小 `CheckSize` 后直接读取 raw 层，未做实际读取字节上限（本页未节选，但主文与注释 04 有引用）。两者对恶意大小声明/压缩炸弹的防护强度不同。
- **静态观察 5（`WriteReferrer` 的 config 媒体类型与 `writeEmptyConfigLayer` 不一致）**：`writeEmptyConfigLayer`（L295-310）声明 `application/vnd.oci.image.config.v1+json`，而 `WriteReferrer`（L374-390）在 manifest 的 Config descriptor 写 `application/vnd.oci.empty.v1+json`；与 `BUNDLE_SPEC.md:81-93` 的描述对照，存在规范/实现/空 config blob 声明三者不完全一致的问题（静态观察，未验证 registry/客户端行为）。
- **静态观察 6（策略与谓词跳过）**：`AttestationToPayloadJSON` 在 predicateType 不匹配时返回空 payload（L98-101）；`verify-attestation` 将其跳过并记录实际 predicateType，只有当 `checked` 为空时才报错（L276-278）；CUE 失败会跳过该 attestation 的 Rego 检查，Rego 固定 `data.signature.allow`/V0 且只接受 `rs.Allowed()`（`pkg/cosign/rego/rego.go:28-78`）。这些语义决定了“验证通过”到底覆盖了哪些 attestation/predicate，检测时需结合策略文件与输出类型列表判断。
- **静态观察 7（`mutate.Signature` 可替换证据注记）**：`mutate/signature.go:143-219` 可更换证书/链/bundle/RFC3161 注记而不改 payload/签名字节；`attach signature` 在 legacy 模式下通过 `mutate.Signature` 组装注记（`attach/sig.go:121-139`，本页未节选）。检测上应把“签名对象注记变更但 payload/签名字节不变”视为需要核对证据来源的事件。
- **静态观察 8（`verify-blob` 新格式的开关条件）**：`verify_blob.go:122` 用 `c.KeyOpts.NewBundleFormat && checkNewBundle(c.BundlePath, ...)` 判定新格式；若 `--bundle` 指向的文件不能被 `sgbundle.LoadJSONFromPath` 解析，则回退 legacy 路径并可能在 `--trusted-root`/`--rfc3161-timestamp-path` 上触发不同错误（L176-183）。这与 `verify` 对镜像的 `GetBundles` 探测逻辑不同，检测上需按子命令区分。
