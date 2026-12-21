# trust-manager 信任束构建、分发与 API 迁移：逐段注释

对应原文（均在上游 `cert-manager/trust-manager` 标签 `v0.26.0`，提交 `d2b8e492c7a99bc69a85fb6ca666ea960c60cecf`，Apache-2.0）：

- `上游原文/trust-manager/pkg/bundle/internal/source/source.go`（原路径 `pkg/bundle/internal/source/source.go`，文件头 `Copyright 2021`），覆盖 L42-135、L136-280；
- `上游原文/trust-manager/pkg/bundle/internal/target/target.go`（原路径 `pkg/bundle/internal/target/target.go`，文件头 `Copyright 2021`），覆盖 L62-117、L119-298、L389-464；
- `上游原文/trust-manager/pkg/bundle/bundle.go`（原路径 `pkg/bundle/bundle.go`，文件头 `Copyright 2021`），覆盖 L86-208、L265-352；
- `上游原文/trust-manager/pkg/bundle/controller/bundle_controller.go`（原路径 `pkg/bundle/controller/bundle_controller.go`，文件头 `Copyright 2025`），覆盖 L52-168；
- `上游原文/trust-manager/pkg/apis/trustmanager/v1alpha2/types_cluster_bundle.go`（原路径 `pkg/apis/trustmanager/v1alpha2/types_cluster_bundle.go`，文件头 `Copyright 2021`），覆盖 L64-142、L211-290。

代码块保留原文，`//` 后中文为本库补写注释；行号均指固定提交原文件，节选中 `...` 表示省略。trust-manager 在 v0.26.0 同时存在两套 API：`trust.cert-manager.io/v1alpha1` 的命名空间级 `Bundle` 已被标记为弃用，由 `pkg/bundle/controller/bundle_controller.go` 转换成 `trust-manager.io/v1alpha2` 的集群级 `ClusterBundle`；而实际构建证书池与写目标的控制器仍读取 `v1alpha1.Bundle`（`bundle.go`、`source.go`、`target.go` 的入参类型均为 `trustapi.Bundle`）。理解这一点，才能解释为什么同一份源码里既有 `spec.sources` 又有 `spec.sourceRefs`。

## 1. 信任源的类型与 `BuildBundle`（`source.go` L42-135）

```go
// source.go L42-135（节选）
// BundleData holds the result of a call to BuildBundle. ...
type BundleData struct {
	CertPool *util.CertPool

	DefaultCAPackageStringID string                             // 默认 CA 包的版本标识，会写进 Bundle.status.defaultCAVersion
}

type BundleBuilder struct {
	client.Reader

	// DefaultPackage holds the loaded 'default' certificate package, if one was specified
	// at startup.
	DefaultPackage *fspkg.Package

	controller.Options
}

// BuildBundle retrieves and concatenates all source bundle data for this Bundle object.
// Each source data is validated and pruned to ensure that all certificates within are valid.
func (b *BundleBuilder) BuildBundle(ctx context.Context, sources []trustapi.BundleSource) (BundleData, error) {
	var resolvedBundle BundleData
	resolvedBundle.CertPool = util.NewCertPool(
		util.WithFilteredExpiredCerts(b.FilterExpiredCerts),    // 可按选项过滤过期证书
		util.WithFilteredNonCaCerts(b.FilterNonCACerts),        // 可按选项过滤非 CA 证书
		util.WithLogger(logf.FromContext(ctx).WithName("cert-pool")),
	)

	for _, source := range sources {
		var certSource bundleSource

		switch {
		case source.ConfigMap != nil:
			certSource = &configMapBundleSource{b.Reader, b.Namespace, source.ConfigMap}

		case source.Secret != nil:
			certSource = &secretBundleSource{b.Reader, b.Namespace, source.Secret}

		case source.InLine != "":
			certSource = &inlineBundleSource{source.InLine}

		case source.UseDefaultCAs != nil:
			if !*source.UseDefaultCAs {
				continue
			}
			if b.DefaultPackage == nil {
				return BundleData{}, NotFoundError{fmt.Errorf("no default package was specified when trust-manager was started; default CAs not available")} // 未内置默认 CA 包则报错
			}
			certSource = &defaultCAsBundleSource{b.DefaultPackage.Bundle}
			resolvedBundle.DefaultCAPackageStringID = b.DefaultPackage.StringID()
		default:
			panic(fmt.Sprintf("don't know how to process source: %+v", source))
		}

		if err := certSource.addToCertPool(ctx, resolvedBundle.CertPool); err != nil {
			return BundleData{}, err
		}
	}

	// NB: empty bundles are not valid, so check and return an error if one somehow snuck through.
	if resolvedBundle.CertPool.Size() == 0 {
		return BundleData{}, NotFoundError{fmt.Errorf("couldn't find any valid certificates in bundle")} // 空信任束被拒绝，不会写入目标
	}

	return resolvedBundle, nil
}
```

`BuildBundle` 把四类来源（ConfigMap、Secret、内联 PEM、默认 CA 包）的证书统一放进一个 `CertPool`，任一来源解析失败或最终没有任何有效 CA 都会整单失败并反映到 `Bundle.status` 的 `Synced=False`。默认 CA 包在启动时加载（`DefaultPackage`），其版本标识写进状态，便于核对集群里实际信任的是哪一批根证书。

## 2. ConfigMap 与 Secret 来源（`source.go` L136-280 节选）

```go
// L136-177、L179-212（节选）
type configMapBundleSource struct {
	client.Reader
	Namespace string
	ref       *trustapi.SourceObjectKeySelector
}

func (b configMapBundleSource) addToCertPool(ctx context.Context, pool *util.CertPool) error {
	var configMaps []corev1.ConfigMap

	// if Name is set, we `Get` by name
	if b.ref.Name != "" {
		cm := corev1.ConfigMap{}
		if err := b.Get(ctx, client.ObjectKey{Namespace: b.Namespace, Name: b.ref.Name}, &cm); err != nil {
			err = fmt.Errorf("failed to get ConfigMap %s/%s: %w", b.Namespace, b.ref.Name, err)
			if apierrors.IsNotFound(err) {
				err = NotFoundError{err}                        // 不存在归为 NotFoundError，Bundle 状态记为 SourceNotFound
			}
			return err
		}
		configMaps = []corev1.ConfigMap{cm}
	} else {
		// if Selector is set, we `List` by label selector
		...
	}

	for _, cm := range configMaps {
		if len(b.ref.Key) > 0 {
			// ConfigMaps may store values under either the string Data field or
			// the byte BinaryData field. Prefer Data, but fall back to
			// BinaryData so base64-encoded CAs are also resolvable.
			data, ok := cm.Data[b.ref.Key]
			binaryData, binaryOk := cm.BinaryData[b.ref.Key]
			switch {
			case ok:
				if err := pool.AddCertsFromPEM([]byte(data)); err != nil {
					return InvalidPEMError{...}
				}
			case binaryOk:
				if err := pool.AddCertsFromPEM(binaryData); err != nil {
					return InvalidPEMError{...}
				}
			default:
				return NotFoundError{fmt.Errorf("no data found in ConfigMap %s/%s at key %q", cm.Namespace, cm.Name, b.ref.Key)}
			}
		} else if ptr.Deref(b.ref.IncludeAllKeys, false) {
			for key, data := range cm.Data { ... }             // includeAllKeys：逐个键尝试当 PEM 解析
			for key, data := range cm.BinaryData { ... }
		}
	}
	return nil
}
```

```go
// L214-280（节选）
type secretBundleSource struct {
	client.Reader
	Namespace string
	ref       *trustapi.SourceObjectKeySelector
}

func (b secretBundleSource) addToCertPool(ctx context.Context, pool *util.CertPool) error {
	...
	for _, secret := range secrets {
		if len(b.ref.Key) > 0 {
			data, ok := secret.Data[b.ref.Key]
			if !ok {
				return NotFoundError{...}
			}
			if err := pool.AddCertsFromPEM(data); err != nil {
				return InvalidPEMError{...}
			}
		} else if ptr.Deref(b.ref.IncludeAllKeys, false) {
			// This is done to prevent mistakes. All keys should never be included for a TLS secret, since that would include the private key.
			if secret.Type == corev1.SecretTypeTLS {
				return InvalidSecretError{fmt.Errorf("includeAllKeys is not supported for TLS Secrets such as %s/%s", secret.Namespace, secret.Name)} // 禁止对 TLS Secret 使用 includeAllKeys
			}

			for key, data := range secret.Data { ... }
		}
	}
	return nil
}
```

ConfigMap/Secret 来源只在 trust-manager 的“信任命名空间”（`b.Namespace`，通常是 `cert-manager`）里按名字或标签选择器查找。两个细节与安全相关：其一，`includeAllKeys` 对 `kubernetes.io/tls` 类型的 Secret 直接报错，避免把 `tls.key` 这类私钥文件当成证书拼进公开信任束；其二，`AddCertsFromPEM` 只接受合法 PEM 证书块，读到畸形数据会整单失败而不是静默跳过。即便如此，只要源对象包含非 CA 证书（例如叶证书或中间证书），默认仍可能被拼进信任束，需要靠 `FilterNonCACerts` 选项或源内容治理来控制。

## 3. 目标写入、哈希与清理（`target.go` L62-117、L119-253、L262-298）

```go
// L62-117（节选）
// CleanupTarget ensures the obsolete bundle target is cleanup up.
// It will delete the target resource if it contains no data after removing the bundle data.
// Returns true if the resource has been deleted.
func (r *Reconciler) CleanupTarget(ctx context.Context, target Resource, bundle *trustapi.Bundle) (bool, error) {
	switch target.Kind {
	case KindConfigMap:
		// Apply an empty patch to remove the key(s).
		patch := prepareTargetPatch(coreapplyconfig.ConfigMap(target.Name, target.Namespace), *bundle)
		configMap, err := r.patchConfigMap(ctx, patch)
		...
		// If the ConfigMap is empty, delete it.
		if configMap != nil && len(configMap.Data) == 0 && len(configMap.BinaryData) == 0 {
			return false, client.IgnoreNotFound(r.Client.Delete(ctx, configMap))
		}
	case KindSecret:
		patch := prepareTargetPatch(coreapplyconfig.Secret(target.Name, target.Namespace), *bundle)
		secret, err := r.patchSecret(ctx, patch)
		...
		if secret != nil && len(secret.Data) == 0 {
			return true, client.IgnoreNotFound(r.Client.Delete(ctx, secret))
		}
	...
	}
	return false, nil
}
```

```go
// L119-186（节选）
func (r *Reconciler) applyConfigMap(ctx context.Context, target Resource, bundle *trustapi.Bundle, resolvedBundle source.BundleData) (bool, error) {
	...
	bundleTarget := bundle.Spec.Target
	if bundleTarget.ConfigMap == nil {
		return false, errors.New("target not defined")
	}

	bundlePEM := resolvedBundle.CertPool.PEM()                  // 所有 CA 的 PEM 拼接
	// Generated PKCS #12 is not deterministic - best we can do here is update if the pem cert has
	// changed (hence not checking if PKCS #12 matches)
	bundleHash := TrustBundleHash([]byte(bundlePEM), bundleTarget.AdditionalFormats, bundleTarget.ConfigMap) // 哈希覆盖 PEM、口令、profile、标签、注解
	// If the resource exists, check if it is up-to-date.
	if !apierrors.IsNotFound(err) {
		if exit, err := r.needsUpdate(target.Kind, targetObj, bundle, bundleHash); err != nil {
			return false, err
		} else if !exit {
			return false, nil
		}
	}

	data := map[string]string{
		bundleTarget.ConfigMap.Key: bundlePEM,                  // 写入用户指定的键
	}

	binData, err := binaryData(resolvedBundle.CertPool, bundleTarget.AdditionalFormats) // JKS/PKCS12 二进制信任库
	...
	patch := prepareTargetPatch(coreapplyconfig.ConfigMap(target.Name, target.Namespace), *bundle).
		WithAnnotations(bundleTarget.ConfigMap.GetAnnotations()).
		WithAnnotations(map[string]string{
			trustapi.BundleHashAnnotationKey: bundleHash,       // 目标对象注解记录当前哈希
		}).
		WithLabels(bundleTarget.ConfigMap.GetLabels()).
		WithData(data).
		WithBinaryData(binData)

	if _, err = r.patchConfigMap(ctx, patch); err != nil { ... }
	...
	return true, nil
}
```

`applySecret`（L188-253）是同样流程的 Secret 版本：把 PEM 和附加格式全部写入 `data`（Secret 没有 `binaryData` 字段），并打上相同哈希注解。`needsUpdate`（L262-298）判断是否要重写目标时看三件事：

1. 目标对象是否仍由该 `Bundle` 控制（`metav1.IsControlledBy`）；
2. `trust.cert-manager.io/bundle` 标签（`BundleLabelKey`，`types_bundle.go` L25）是否等于 Bundle 名；
3. 目标上的哈希注解是否等于刚算出的 `TrustBundleHash`，以及字段管理器（`ssa_client.FieldManager`）当前拥有的数据键是否与期望键集合完全一致（多键或少键都要修正）。

```go
// L262-298（节选）
func (r *Reconciler) needsUpdate(kind Kind, obj *metav1.PartialObjectMetadata, bundle *trustapi.Bundle, bundleHash string) (bool, error) {
	needsUpdate := false ||
		!metav1.IsControlledBy(obj, bundle) ||
		obj.GetLabels()[trustapi.BundleLabelKey] != bundle.Name ||
		obj.GetAnnotations()[trustapi.BundleHashAnnotationKey] != bundleHash
	{
		var key string
		var targetFieldNames []string
		switch kind {
		case KindConfigMap:
			key = bundle.Spec.Target.ConfigMap.Key
			targetFieldNames = []string{"data", "binaryData"}
		case KindSecret:
			key = bundle.Spec.Target.Secret.Key
			targetFieldNames = []string{"data"}
		...
		properties, err := listManagedProperties(obj, ssa_client.FieldManager, targetFieldNames...)
		...
		expectedProperties := sets.New(key)
		if bundle.Spec.Target.AdditionalFormats != nil && bundle.Spec.Target.AdditionalFormats.JKS != nil {
			expectedProperties.Insert(bundle.Spec.Target.AdditionalFormats.JKS.Key)
		}
		if bundle.Spec.Target.AdditionalFormats != nil && bundle.Spec.Target.AdditionalFormats.PKCS12 != nil {
			expectedProperties.Insert(bundle.Spec.Target.AdditionalFormats.PKCS12.Key)
		}
		if !properties.Equal(expectedProperties) {
			needsUpdate = true
		}
	}
	return needsUpdate, nil
}
```

目标对象由 `prepareTargetPatch`（L389-403）统一加上 `trust.cert-manager.io/bundle` 标签（`BundleLabelKey`）与指向 Bundle 的 controller ownerReference（`BlockOwnerDeletion=true`、`Controller=true`），所以删除 Bundle 或把某命名空间从选择器中移除后，控制器会在 `bundle.go` 的清理阶段把不再需要的目标键删掉，空对象则删除。

## 4. 信任束哈希的输入（`target.go` L410-464）

```go
// L410-464（节选）
func TrustBundleHash(data []byte, additionalFormats *trustapi.AdditionalFormats, target *trustapi.TargetTemplate) string {
	hash := sha256.New()

	_, _ = hash.Write(data)                                     // 拼接后的 PEM 文本

	if additionalFormats != nil && additionalFormats.JKS != nil && additionalFormats.JKS.Password != "" {
		_, _ = hash.Write([]byte(additionalFormats.JKS.Password)) // 口令明文参与哈希
	}
	if additionalFormats != nil && additionalFormats.PKCS12 != nil && additionalFormats.PKCS12.Password != nil {
		_, _ = hash.Write([]byte(*additionalFormats.PKCS12.Password))
	}
	if additionalFormats != nil && additionalFormats.PKCS12 != nil && additionalFormats.PKCS12.Profile != "" {
		_, _ = hash.Write([]byte(additionalFormats.PKCS12.Profile))
	}

	// Add Target annotations and labels to the hash so it becomes aware of changes
	// and triggers an update. Iterate in sorted key order so the hash is stable
	// regardless of Go's randomized map iteration order (#971).
	annotations := target.GetAnnotations()
	for _, k := range slices.Sorted(maps.Keys(annotations)) {
		_, _ = hash.Write([]byte(k + annotations[k]))
	}
	labels := target.GetLabels()
	for _, k := range slices.Sorted(maps.Keys(labels)) {
		_, _ = hash.Write([]byte(k + labels[k]))
	}

	hashValue := [32]byte{}
	hash.Sum(hashValue[:0])

	return hex.EncodeToString(hashValue[:])
}

func binaryData(pool *util.CertPool, formats *trustapi.AdditionalFormats) (binData map[string][]byte, err error) {
	if formats != nil {
		binData = make(map[string][]byte)

		if formats.JKS != nil {
			encoded, err := truststore.NewJKSEncoder(formats.JKS.Password).Encode(pool)
			...
			binData[formats.JKS.Key] = encoded
		}

		if formats.PKCS12 != nil {
			encoded, err := truststore.NewPKCS12Encoder(*formats.PKCS12.Password, formats.PKCS12.Profile).Encode(pool)
			...
			binData[formats.PKCS12.Key] = encoded
		}
	}
	return binData, nil
}
```

`TrustBundleHash` 把 PEM、JKS/PKCS#12 口令、PKCS#12 profile、目标自定义标签与注解都纳入 SHA-256 前像，结果以十六进制字符串写进目标对象的 `trust.cert-manager.io/hash` 注解（`BundleHashAnnotationKey`，`types_bundle.go` L26）。它有两个安全含义：第一，修改目标对象上的自定义注解/标签会改变哈希并触发重新 Apply，使目标被控制器“拉回”期望状态；第二，口令本身不写入哈希结果，但目标对象上存有由“PEM+口令”决定的哈希摘要，可用于离线比对某个猜测口令是否匹配（前提是能读到 Bundle 配置或源数据），因此目标注解本身也算敏感元数据。JKS/PKCS#12 的生成是随机的（每次编码字节不同），所以是否重写只看 PEM 与配置哈希，不比较二进制文件字节。

## 5. Bundle 调和流程与清理（`bundle.go` L86-208、L265-352）

```go
// L86-140、L163-208（节选）
func (b *bundle) reconcileBundle(ctx context.Context, req ctrl.Request) (statusPatch *trustapi.BundleStatus, returnedErr error) {
	...
	var bundle trustapi.Bundle
	err := b.client.Get(ctx, req.NamespacedName, &bundle)
	if apierrors.IsNotFound(err) {
		return nil, nil
	}
	...
	resolvedBundle, err := b.bundleBuilder.BuildBundle(ctx, bundle.Spec.Sources) // 构建证书池
	if err != nil {
		switch {
		case errors.As(err, &source.NotFoundError{}):
			reason = "SourceNotFound"
			message = "bundle source was not found"
		default:
			reason = "SourceBuildError"
			message = "failed to build bundle sources"
			returnedErr = fmt.Errorf("%s: %w", message, err)
		}
		...
		b.setBundleCondition(..., metav1.Condition{
			Type: trustapi.BundleConditionSynced, Status: metav1.ConditionFalse, Reason: reason, ...,
		})
		b.recorder.Eventf(&bundle, nil, corev1.EventTypeWarning, reason, "SyncFailed", errMsg)
		return statusPatch, returnedErr
	}

	// Detect if we have a bundle with Secret targets but the feature is disabled.
	if !b.Options.SecretTargetsEnabled && bundle.Spec.Target.Secret != nil {
		...
		return statusPatch, nil                                   // Secret 目标需显式开启功能选项
	}

	targetResources := map[target.Resource]struct{}{}

	namespaceSelector, err := b.bundleTargetNamespaceSelector(bundle.Spec.Target)
	...
	{
		var namespaceList corev1.NamespaceList
		if err := b.client.List(ctx, &namespaceList, &client.ListOptions{LabelSelector: namespaceSelector}); err != nil { ... }
		for _, namespace := range namespaceList.Items {
			...
			if namespace.Status.Phase == corev1.NamespaceTerminating {
				continue                                          // 正在终止的命名空间跳过
			}
			if len(b.Options.TargetNamespaces) > 0 && !slices.Contains(b.Options.TargetNamespaces, namespace.Name) {
				continue                                          // 可限制只允许同步到指定命名空间列表
			}
			namespacedName := types.NamespacedName{Name: bundle.Name, Namespace: namespace.Name}
			if bundle.Spec.Target.Secret != nil {
				targetResources[target.Resource{Kind: target.KindSecret, NamespacedName: namespacedName}] = struct{}{}
			}
			if bundle.Spec.Target.ConfigMap != nil {
				targetResources[target.Resource{Kind: target.KindConfigMap, NamespacedName: namespacedName}] = struct{}{}
			}
		}
	}
```

```go
// L211-266、L270-297（节选）
	// Find all old existing target resources.
	targetKinds := []target.Kind{target.KindConfigMap}
	if b.Options.SecretTargetsEnabled {
		targetKinds = append(targetKinds, target.KindSecret)
	}
	for _, kind := range targetKinds {
		targetList := &metav1.PartialObjectMetadataList{TypeMeta: metav1.TypeMeta{APIVersion: "v1", Kind: string(kind)}}
		err := b.targetReconciler.Cache.List(ctx, targetList, &client.ListOptions{
			LabelSelector: labels.SelectorFromSet(map[string]string{trustapi.BundleLabelKey: bundle.Name}),
		})
		...
		for _, t := range targetList.Items {
			key := target.Resource{Kind: kind, NamespacedName: types.NamespacedName{Name: t.Name, Namespace: t.Namespace}}
			...
			if _, ok := targetResources[key]; ok {
				continue                                          // 仍在目标集合中：保留
			}
			if deletionTimestamp := t.GetDeletionTimestamp(); deletionTimestamp != nil {
				continue
			}
			if !metav1.IsControlledBy(&t, &bundle) {
				continue                                          // 不是本 Bundle 控制的对象：不清理
			}
			if _, err := b.targetReconciler.CleanupTarget(ctx, key, &bundle); err != nil {
				targetLog.Error(err, "failed to cleanup bundle target")
			}
		}
	}

	var needsUpdate bool
	for t := range targetResources {
		synced, err := b.targetReconciler.ApplyTarget(logf.IntoContext(ctx, targetLog), t, &bundle, resolvedBundle)
		if err != nil {
			...
			b.setBundleCondition(..., metav1.Condition{Type: trustapi.BundleConditionSynced, Status: metav1.ConditionFalse, ...})
			return statusPatch, err
		}
		if synced {
			needsUpdate = true
		}
	}
```

```go
// L341-352
func (b *bundle) bundleTargetNamespaceSelector(bundleTarget trustapi.BundleTarget) (labels.Selector, error) {
	nsSelector := bundleTarget.NamespaceSelector

	// LabelSelectorAsSelector returns a Selector selecting nothing if LabelSelector is nil,
	// while our current default is to select everything. But this is subject to change.
	// See https://github.com/cert-manager/trust-manager/issues/39
	if nsSelector == nil {
		return labels.Everything(), nil                           // 未指定 namespaceSelector：默认所有命名空间
	}

	return metav1.LabelSelectorAsSelector(nsSelector)
}
```

从信任根迁移的角度看，这段逻辑决定了“改变信任的操作半径”：

- 某一命名空间匹配到选择器（或选择器缺省匹配全部）后，会在该命名空间创建与 Bundle 同名的 ConfigMap/Secret；命名空间被移出选择器、被删除、或 Bundle 换目标键时，旧目标会被清理（删掉指定键，空对象则删除）。
- 默认 `namespaceSelector` 为空等于“所有命名空间”，包括 `kube-system` 等系统命名空间；`TargetNamespaces` 启动选项还能再收窄一次。生产上若只想给特定工作负载发信任根，应在 Bundle 上显式写选择器。
- 写入是服务端 Apply 语义（`prepareTargetPatch` 设置 ownerReference，由 field manager 管理目标键），因此目标对象的同名键会被控制器持续校正；要保留手工附加字段应使用其他键。

## 6. v1alpha1 `Bundle` → v1alpha2 `ClusterBundle` 迁移（`bundle_controller.go` L52-168）

```go
// bundle_controller.go L52-168（节选）
func (r *BundleReconciler) Reconcile(ctx context.Context, req ctrl.Request) (ctrl.Result, error) {
	...
	bundle := &trustapi.Bundle{}
	if err := r.Get(ctx, req.NamespacedName, bundle); err != nil {
		return ctrl.Result{}, client.IgnoreNotFound(err)
	}
	return ctrl.Result{}, r.reconcile(ctx, bundle)
}

func (r *BundleReconciler) reconcile(ctx context.Context, bundle *trustapi.Bundle) error {
	clusterBundle := &trustmanagerapi.ClusterBundle{}
	if err := r.Get(ctx, client.ObjectKeyFromObject(bundle), clusterBundle); err != nil {
		if !errors.IsNotFound(err) {
			return fmt.Errorf("failed to get ClusterBundle: %w", err)
		}
	}

	if isClusterBundleUserManaged(clusterBundle) {              // ClusterBundle 上有迁移注解：认为用户已接管
		if err := r.unmanageClusterBundle(ctx, clusterBundle); client.IgnoreNotFound(err) != nil {
			return fmt.Errorf("failed to unmanaged ClusterBundle: %w", err)
		}
		return r.applyBundleCondition(ctx, bundle, metav1ac.Condition().
			WithType(trustapi.BundleConditionMigrated).
			WithStatus(metav1.ConditionTrue).
			WithReason("MigrationDetected").
			WithMessage("Bundle is migrated to ClusterBundle by user; this resource can be safely deleted.").
			WithObservedGeneration(bundle.Generation),
		)
	}

	if err := r.applyClusterBundle(ctx, bundle); err != nil {    // 否则由 Bundle 派生并覆盖（ForceOwnership）ClusterBundle
		return fmt.Errorf("failed to apply ClusterBundle: %w", err)
	}

	return r.applyBundleCondition(ctx, bundle, metav1ac.Condition().
		WithType(trustapi.BundleConditionDeprecated).
		WithStatus(metav1.ConditionTrue).
		WithReason("MigrationRequired").
		WithMessage("Bundle is deprecated; please migrate to ClusterBundle.").
		WithObservedGeneration(bundle.Generation),
	)
}

func (r *BundleReconciler) applyClusterBundle(ctx context.Context, bundle *trustapi.Bundle) error {
	clusterBundle, err := convertBundleToClusterBundle(bundle)
	...
	if err := ctrl.SetControllerReference(bundle, clusterBundle, r.Scheme()); err != nil {
		return fmt.Errorf("failed to set ClusterBundle controller reference: %w", err)
	}
	clusterBundle.APIVersion = "trust-manager.io/v1alpha2"
	clusterBundle.Kind = "ClusterBundle"
	encodedPatch, err := json.Marshal(clusterBundle)
	...
	return r.Patch(ctx, clusterBundle, ssa_client.ApplyPatch{Patch: encodedPatch}, ssa_client.FieldManager, client.ForceOwnership)
}

func (r *BundleReconciler) unmanageClusterBundle(ctx context.Context, cb *trustmanagerapi.ClusterBundle) error {
	ac := trustmanagerac.ClusterBundle(cb.Name)
	encodedPatch, err := json.Marshal(ac)
	...
	return r.Patch(ctx, cb, ssa_client.ApplyPatch{Patch: encodedPatch}, ssa_client.FieldManager)
}

func isClusterBundleUserManaged(cb *trustmanagerapi.ClusterBundle) bool {
	_, ok := cb.Annotations[trustmanagerapi.BundleMigratedAnnotation] // 迁移注解是“用户接管”的判定依据
	return ok
}

func convertBundleToClusterBundle(bundle *trustapi.Bundle) (*trustmanagerapi.ClusterBundle, error) {
	cb := &trustmanagerapi.ClusterBundle{}
	if err := bundle.ConvertTo(cb); err != nil {
		return nil, fmt.Errorf("failed to convert Bundle to ClusterBundle: %w", err)
	}

	clusterBundle := &trustmanagerapi.ClusterBundle{}
	clusterBundle.Name = cb.Name
	if jksKey, ok := cb.Annotations[trustapi.AnnotationKeyJKSKey]; ok {
		clusterBundle.Annotations = map[string]string{trustapi.AnnotationKeyJKSKey: jksKey}
	}
	clusterBundle.Spec = cb.Spec
	return clusterBundle, nil
}
```

迁移路径是双向可分的：只要命名空间里的 `Bundle` 还在且 `ClusterBundle` 未带迁移注解，控制器就持续用 `ForceOwnership` 把 `Bundle` 的配置投影到同名 `ClusterBundle`，并在 `Bundle.status` 上打 `Deprecated=True / MigrationRequired`；一旦用户在 `ClusterBundle` 上打了迁移注解，控制器停止覆盖，并在 `Bundle` 上标 `Migrated=True / MigrationDetected`、提示该 `Bundle` 可安全删除。这条路径对检测很有价值：集群里同时出现同名 `Bundle` 与 `ClusterBundle`、`Bundle` 带的 `Deprecated`/`Migrated` 条件、以及两个 API 版本资源的 spec 不一致，都可能说明信任根配置正处于迁移或已被手工接管。

## 7. v1alpha2 API 的结构变化（`types_cluster_bundle.go` L64-142、L211-290）

```go
// types_cluster_bundle.go L64-142（节选）
type BundleSpec struct {
	// sourceRefs is a list of references to resources whose data will be appended and synced into
	// the bundle target resources.
	SourceRefs []BundleSourceRef `json:"sourceRefs,omitempty"`  // 取代 v1alpha1 的 sources；每项带 kind/name/selector/key

	// defaultCAs configures the use of a default CA bundle as a trust source.
	DefaultCAs DefaultCAsSource `json:"defaultCAs,omitzero"`    // System 或 Disabled，取代 useDefaultCAs: true

	// inLineCAs is a simple string to append as the source data.
	InLineCAs string `json:"inLineCAs,omitempty"`

	// target is the target location in all namespaces to sync source data to.
	Target BundleTarget `json:"target,omitzero"`
}

type DefaultCAsSource struct {
	// provider identifies the provider of the default CA bundle.
	// Valid values:
	// - System: Uses the default CA package made available to trust-manager at startup. ...
	// - Disabled: No default CAs are used as sources.
	Provider string `json:"provider,omitempty"`
}

type BundleTarget struct {
	ConfigMap *KeyValueTarget `json:"configMap,omitempty"`      // 目标 ConfigMap：data 列表可给多个键
	Secret *KeyValueTarget `json:"secret,omitempty"`            // Secret 目标仅在启动选项开启时可用
	NamespaceSelector *metav1.LabelSelector `json:"namespaceSelector,omitempty"`
}

type PKCS12 struct {
	// password for PKCS12 trust store.
	// By default, no password is used (password-less PKCS#12).
	Password *string `json:"password,omitempty"`
	// profile ... Default value is `LegacyDES`.
	Profile PKCS12Profile `json:"profile,omitempty"`
}
```

```go
// L211-290（节选）
type KeyValueTarget struct {
	// data is the specification of the object's `data` field.
	Data []TargetKeyValue `json:"data,omitempty"`               // 每个键可单独指定 PEM 或 PKCS12 格式

	// metadata is an optional set of labels and annotations to be copied to the target.
	Metadata TargetMetadata `json:"metadata,omitzero"`
}

type TargetKeyValue struct {
	Key string `json:"key,omitempty"`
	// format defines the format of the target value.
	// The default format is PEM.
	Format BundleFormat `json:"format,omitempty"`
	// PKCS12 specifies configs for PKCS#12 files.
	// May only be used when format is PKCS12.
	PKCS12 `json:",inline"`
}

type BundleFormat string

const (
	BundleFormatPEM    BundleFormat = "PEM"
	BundleFormatPKCS12 BundleFormat = "PKCS12"
)

type TargetMetadata struct {
	// annotations ... must not use forbidden domains as prefixes (e.g., trust-manager.io)
	Annotations map[string]string `json:"annotations,omitempty"`
	// labels ... must not use forbidden domains as prefixes (e.g., trust-manager.io)
	Labels map[string]string `json:"labels,omitempty"`
}
```

v1alpha2 把信任来源统一成带 `key`（支持通配符 `*`）的 `sourceRefs`、把“是否用默认 CA”改为枚举 `provider: System|Disabled`、把目标从单一 `key` 扩展为可含多键的 `data` 列表，并允许每个键独立选择 `PEM` 或 `PKCS12`（含口令与 profile）。同时 `TargetMetadata` 用 CEL 规则禁止用户标签/注解使用 `trust-manager.io/` 前缀，避免与控制器自己的标签和注解冲突。需要提醒的是：上述结构属于 v1alpha2 API 定义，而本专题归档的 `source.go`/`target.go`/`bundle.go` 调和的仍是 v1alpha1 `Bundle`；v1alpha2 `ClusterBundle` 的控制器实现未包含在本次选定的上游文件里，只能确认 API 形状与 `bundle_controller.go` 的转换/交接逻辑，不能从这批文件推断 `ClusterBundle` 的全部调和细节。

## 8. 与信任根迁移的关系（对照官网文档）

官网 `cert-manager-website/content/docs/trust/trust-manager/README.md` 的 “Preparing for Production”（L429-518）给出与本篇代码对应的迁移建议：

- **不要把中间证书放进信任库**（L440-466）：中间证书一旦进信任库，就等于把它当根证书用，轮换时必须先同步更新所有信任库，失去中间层的可撤销性。
- **不要直接把 Bundle 指向 cert-manager 的证书 Secret 的 `ca.crt`**（L488-518）：Issuer 换根时该 Secret 立刻只含新根，trust-manager 会随即把旧根从信任束里去掉，仍在用旧根签出证书的服务马上失配。推荐先把当前根复制到一个专用 ConfigMap/Secret，再让 Bundle 指向它，按“加新根 → 轮换工作负载与叶证书 → 移除旧根”手动控制双根并存期。
- **默认 CA 包本身要跟着修**（L312-376）：默认包源自 Debian `ca-certificates` 镜像；文档记录了 eMudhra 事件后需要换到修复标签，并写明 v0.26.0 Helm chart 默认安装 `trust-pkg-debian-trixie:20250419-deb13u1.1`，更早的 chart 默认带受影响版本。这是“信任根变更”在供应链侧的实例：只更新应用证书不够，信任束镜像也要同步。
