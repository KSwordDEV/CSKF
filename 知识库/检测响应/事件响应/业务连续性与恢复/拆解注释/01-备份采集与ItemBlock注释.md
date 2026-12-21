# 注释 01：备份采集、过滤、ItemBlock 与终稿重写

本注释静态阅读 Velero v1.19.0 从 `Backup` 对象进入执行到生成归档、处理异步操作并重写终稿的主线：`BackupWithResolvers()` 如何确定过滤范围与采集项、`item_collector` 如何按 API 组和资源列举、`itemBackupper` 如何逐项检查与执行 BackupItemAction、ItemBlock 如何并行并递归吸收附加项、PV 快照如何挑选 `VolumeSnapshotter`、以及 `FinalizeBackup()` 如何把异步插件更新的对象重新写回归档。

固定上游：

- `velero-io/velero`，标签 `v1.19.0`，提交 `037f46918b63b9d4141e4051a22380802c2d615a`，许可 Apache-2.0，取得日期 2026-12-21。

原文件（路径相对仓库根，原文在 [`../上游原文/Velero-v1.19.0/`](../上游原文/Velero-v1.19.0/LICENSE) 下同名位置）：

- `pkg/backup/backup.go`
- `pkg/backup/item_collector.go`
- `pkg/backup/item_backupper.go`
- `pkg/backup/itemblock.go`（结构说明，正文引用）
- `pkg/itemblock/itemblock.go`（ItemBlock 数据结构说明，正文引用）
- `pkg/apis/velero/v1/backup_types.go`（版本与阶段常量，正文引用）

对应主文章节：第 4 章（备份采集、过滤与归档）、第 5 章（Hook、异步操作与终稿）、第 6 章（卷与数据搬运中的快照选择）及第 13 章（失败条件）。

说明：代码块为上游原文节选，未改动代码字符；中文说明写在代码块后的条目里。行号均指固定提交中的原文件行号，不是本文件的页内行号。所有判断来自静态阅读，未安装、启动或执行 Velero、Go、Kubernetes 或任何插件，未执行备份。

---

## 1. 备份版本、命名空间过滤与 Request 初始化

原文件 `pkg/backup/backup.go` L272-345：

```go
func (kb *kubernetesBackupper) BackupWithResolvers(
	log logrus.FieldLogger,
	backupRequest *Request,
	backupFile io.Writer,
	backupItemActionResolver framework.BackupItemActionResolverV2,
	itemBlockActionResolver framework.ItemBlockActionResolver,
	volumeSnapshotterGetter VolumeSnapshotterGetter,
) error {
	gzippedData := gzip.NewWriter(backupFile)
	defer gzippedData.Close()

	tw := NewTarWriter(tar.NewWriter(gzippedData))
	defer tw.Close()

	log.Info("Writing backup version file")
	if err := kb.writeBackupVersion(tw); err != nil {
		return errors.WithStack(err)
	}
	var err error
	backupRequest.NamespaceIncludesExcludes, err = getNamespaceIncludesExcludes(backupRequest.Backup, kb.kbClient)
	if err != nil {
		log.WithError(err).Errorf("error getting namespace includes/excludes")
		return err
	}

	nsManagedByArgoCD, err := getArgoCDManagedNamespaces(kb.kbClient, backupRequest.NamespaceIncludesExcludes)
	if err != nil {
		log.WithError(err).Errorf("error getting ArgoCD managed namespaces")
		return err
	}

	if backupRequest.NamespaceIncludesExcludes.IsWildcardExpanded() {
		expandedIncludes := backupRequest.NamespaceIncludesExcludes.GetIncludes()
		expandedExcludes := backupRequest.NamespaceIncludesExcludes.GetExcludes()

		// Get the final namespace list after wildcard expansion
		wildcardResult, err := backupRequest.NamespaceIncludesExcludes.ResolveNamespaceList()
		if err != nil {
			log.WithError(err).Errorf("error resolving namespace list")
			return err
		}

		if len(wildcardResult) == 0 {
			log.Warnf("no namespaces matched the resolution of wildcard patterns ")
		}

		log.WithFields(logrus.Fields{
			"expandedIncludes": expandedIncludes,
			"expandedExcludes": expandedExcludes,
			"wildcardResult":   wildcardResult,
			"includedCount":    len(expandedIncludes),
			"excludedCount":    len(expandedExcludes),
			"resultCount":      len(wildcardResult),
		}).Info("Successfully expanded wildcard patterns")
	}

	log.Infof("Including namespaces: %s", backupRequest.NamespaceIncludesExcludes.IncludesString())
	log.Infof("Excluding namespaces: %s", backupRequest.NamespaceIncludesExcludes.ExcludesString())

	// check if there are any namespaces included in the backup which are managed by argoCD
	// We will check for the existence of a ArgoCD label in the includedNamespaces and add a warning
	// so that users are at least aware about the existence of argoCD managed ns in their backup
	// Related Issue: https://github.com/velero-io/velero/issues/7905
	if len(nsManagedByArgoCD) > 0 {
		log.Warnf("backup operation may encounter complications and potentially produce undesirable results due to the inclusion of namespaces %v managed by ArgoCD in the backup.", nsManagedByArgoCD)
	}

	if collections.UseOldResourceFilters(backupRequest.Spec) {
		backupRequest.ResourceIncludesExcludes = collections.GetGlobalResourceIncludesExcludes(kb.discoveryHelper, log,
			backupRequest.Spec.IncludedResources,
			backupRequest.Spec.ExcludedResources,
			backupRequest.Spec.IncludeClusterResources,
			*backupRequest.NamespaceIncludesExcludes)
	} else {
```

- L272 起的 `BackupWithResolvers()` 接收 `Request`、原始定时日志对象、tarball writer 与两个 resolver。控制器在 `prepareBackupRequest()` 中已经写好 `Status.Version`、`Status.FormatVersion`、`TTL`、`Status.Expiration` 等，因此这里直接从 `backupRequest` 的既有状态继续，而不是重新推导 TTL。
- L288 附近写 `metadata/version`（`BackupFormatVersion` 加换行）；`BackupVersion=1` 与 `BackupFormatVersion="1.1.0"` 的定义在 `backup.go` L75-78。格式版本进入归档后，恢复端可据此判断 API 版本是否支持 `APIGroupVersionsFeatureFlag` 路径（见注释 03）。
- 命名空间包含/排除在 `NamespaceIncludesExcludes` 中展开通配符；L303-326 对带 `*` 的条目做匹配，L331-337 对 ArgoCD 托管命名空间给出特殊警告——它不是硬性拒绝，而是提示 ArgoCD 资源由控制器重建时可能产生重复/冲突，属于静态告警条件。
- L339-357 处理旧参数（`IncludedResources`/`ExcludedResources`）与新 scoped 过滤参数二选一：先解析 `UseOldResourceFilters`，再决定使用哪套字段；两套同时使用会被控制器校验拒绝（第 3 章）。
- L359 起解析 `ResourcePolicy` ConfigMap（细粒度资源过滤）并挂到 `backupRequest`；这里的过滤不改变 API 列举的发现逻辑，而是影响 `item_collector` 与 `item_backupper` 的逐项判定（第 4 节）。
- L425-437 从注解读取 PodVolume 操作超时；超时是字符串注解，由常量 `PodVolumeOperationTimeoutAnnotation` 指定，之后传入 `hookTracker`/卷备份逻辑。读取失败或未设置时由上层默认值兜底。

## 2. 采集、进度与 itemBackupper 装配

原文件 `pkg/backup/backup.go` L466-521：

```go
	items := collector.getAllItems()
	log.WithField("progress", "").Infof("Collected %d items matching the backup spec from the Kubernetes API (actual number of items backed up may be more or less depending on velero.io/exclude-from-backup annotation, plugins returning additional related items to back up, etc.)", len(items))

	updated := backupRequest.Backup.DeepCopy()
	if updated.Status.Progress == nil {
		updated.Status.Progress = &velerov1api.BackupProgress{}
	}

	updated.Status.Progress.TotalItems = len(items)
	if err := kube.PatchResource(backupRequest.Backup, updated, kb.kbClient); err != nil {
		log.WithError(errors.WithStack((err))).Warn("Got error trying to update backup's status.progress.totalItems")
	}
	backupRequest.Status.Progress = &velerov1api.BackupProgress{TotalItems: len(items)}

	// Resolve namespaces for PVC-to-Pod cache building in volumehelper.
	// See issue #9179 for details.
	namespaces, err := backupRequest.NamespaceIncludesExcludes.ResolveNamespaceList()
	if err != nil {
		log.WithError(err).Error("Failed to resolve namespace list for PVC-to-Pod cache")
		return err
	}

	pvcMustInclusionTracker := NewPVCMustInclusionTracker(backupRequest.MustIncludeAdditionalItemPVCs)

	volumeHelperImpl, err := volumehelper.NewVolumeHelperImplWithNamespaces(
		backupRequest.ResPolicies,
		backupRequest.Spec.SnapshotVolumes,
		log,
		kb.kbClient,
		boolptr.IsSetToTrue(backupRequest.Spec.DefaultVolumesToFsBackup),
		!backupRequest.ResourceIncludesExcludes.ShouldInclude(kuberesource.PersistentVolumeClaims.String()),
		namespaces,
		pvcMustInclusionTracker,
	)
	if err != nil {
		log.WithError(err).Error("Failed to build PVC-to-Pod cache for volume policy lookups")
		return err
	}

	itemBackupper := &itemBackupper{
		backupRequest:            backupRequest,
		tarWriter:                tw,
		dynamicFactory:           kb.dynamicFactory,
		kbClient:                 kb.kbClient,
		discoveryHelper:          kb.discoveryHelper,
		podVolumeBackupper:       podVolumeBackupper,
		podVolumeContext:         podVolumeContext,
		podVolumeSnapshotTracker: podvolume.NewTracker(),
		volumeSnapshotterCache:   NewVolumeSnapshotterCache(volumeSnapshotterGetter),
		itemHookHandler: &hook.DefaultItemHookHandler{
			PodCommandExecutor: kb.podCommandExecutor,
		},
		hookTracker:         hook.NewHookTracker(),
		volumeHelperImpl:    volumeHelperImpl,
		kubernetesBackupper: kb,
	}
```

- L466 `itemCollector.getAllItems()` 返回本次备份需要处理的全部 Kubernetes 资源；此前的 `BackupWithResolvers` 已经用 `itemCollector` 的 discovery 配置把所有 API 组/资源列出，并写入临时目录（`item_collector.go` 的 `writeToFile`）。
- L469-478 把采集总数写到 `Status.Progress.TotalItems`；后续每处理一项会累加 `ItemsBackedUp`，并受 L538 起的 1 秒 ticker 更新到 API。源码注释明确进度是 best-effort，不能把它当作严格计数。
- L490-503 构造 `volumeHelperImpl`，把资源策略、卷快照/数据搬运策略和 `BackupVolumeInfo` 等依赖注入；它负责回答“这个 PVC/PV 应该走 snapshot、FS backup 还是跳过”。
- L505-521 构造 `itemBackupper`：其中包含 `hook.DefaultItemHookHandler`、`hookTracker`、`podVolumeBackupFactory`（以 `BackupPodVolumes` 为入口的回调）、恢复/备份动作 resolver、tar writer 等。`itemBackupper` 是实际决定“某项是否写入归档”的对象，后面所有过滤和动作都从这里发生。
- L505 的 `backupRequest` 里还有 `BackedUpItems` 与 `MustIncludeAdditionalItemPVCs` 两个 map；它们用于去重以及 BIA 返回 PVC 时让 FSB 决策能看到“该 PVC 将被包含”，避免 Pod 先于 PVC 处理时误判。

## 3. ItemBlock 并行与附加项递归

原文件 `pkg/backup/backup.go` L641-693：

```go
	for i := range items {
		log.WithFields(map[string]any{
			"progress":  "",
			"resource":  items[i].groupResource.String(),
			"namespace": items[i].namespace,
			"name":      items[i].name,
		}).Infof("Processing item")

		// Skip if this item has already been processed (in a block or previously excluded)
		if items[i].inItemBlockOrExcluded {
			log.Debugf("Not creating new ItemBlock for %s %s/%s because it's already in an ItemBlock", items[i].groupResource.String(), items[i].namespace, items[i].name)
		} else {
			if itemBlock == nil {
				itemBlock = NewBackupItemBlock(log, itemBackupper)
			}
			var newBlockItem *unstructured.Unstructured

			// If the EnableAPIGroupVersions feature flag is set, there could be multiple versions
			// of this item to be backed up. Include all of them in the same ItemBlock
			key := velero.ResourceIdentifier{
				GroupResource: items[i].groupResource,
				Namespace:     items[i].namespace,
				Name:          items[i].name,
			}
			allVersionsOfItem := itemsMap[key]
			for _, itemVersion := range allVersionsOfItem {
				unstructured := itemBlock.addKubernetesResource(itemVersion, log)
				if newBlockItem == nil {
					newBlockItem = unstructured
				}
			}
			// call GetRelatedItems, add found items to block if not in block, recursively until no more items
			if newBlockItem != nil {
				kb.executeItemBlockActions(log, newBlockItem, items[i].groupResource, items[i].name, items[i].namespace, itemsMap, itemBlock)
			}
		}

		// We skip calling backupItemBlock here so that we will add the next item to the current ItemBlock if:
		// 1) This is not the last item to be processed
		// 2) Both current and next item are ordered resources
		// 3) Both current and next item are for the same GroupResource
		addNextToBlock := i < len(items)-1 && items[i].orderedResource && items[i+1].orderedResource && items[i].groupResource == items[i+1].groupResource
		if itemBlock != nil && len(itemBlock.Items) > 0 && !addNextToBlock {
			log.Infof("Backing Up Item Block including %s %s/%s (%v items in block)", items[i].groupResource.String(), items[i].namespace, items[i].name, len(itemBlock.Items))

			wg.Add(1)
			backupRequest.WorkerPool.GetInputChannel() <- ItemBlockInput{
				itemBlock:  itemBlock,
				returnChan: itemBlockReturn,
			}
			itemBlock = nil
		}
	}
```

- L641-676 遍历采集项：若该项已因 `executeItemBlockActions()` 递归加入前面的 block 或被判定排除（`inItemBlockOrExcluded`），直接跳过；否则按需新建 `BackupItemBlock`，把同一 `ResourceIdentifier` 的所有 API 版本（`EnableAPIGroupVersions` 时可能多个）一起加入，再调用 `executeItemBlockActions()` 递归抓取关联项并追加到当前 block。
- L678-692 决定何时把当前 block 提交给 worker pool：只有当“不是最后一个项、当前项与下一项都带 `orderedResource` 标记、且二者 `GroupResource` 相同”时才继续把下一项并入同一 block；否则立即把该 block 送入 `WorkerPool.GetInputChannel()` 并置空。`orderedResource` 来自 `OrderedResources` 排序；普通项通常每项形成一个 block。
- L695-709 用 `wg.Wait()` 等待所有 block 返回，worker 数量由 `--item-block-worker-count` 决定（默认 1）。响应 goroutine 在 L603-634 累加已备份计数、记录 `backedUpGroupResources` 并发送进度更新；block 的错误只记录日志，不会中止其它 block。并行发生在 block 之间，单 block 内的项仍按顺序执行。
- 这一层的关键语义是：一个 block 内若某项是 Pod，pre hook 与 post hook 的等待只围绕该 block 的 Pod 集合进行（`BackupItemBlock` 结构见 `itemblock.go`，其 `backupItemBlock()` 约 L30-79 与 `itemblock.go` 的 action 处理）；block 与 block 之间的 hook 不保证全局先后顺序。

原文件 `pkg/backup/backup.go` L714-726：

```go
	// back up CRD(this is a CRD definition of the resource, it's a CRD instance) for resource if found.
	// We should only need to do this if we've backed up at least one item for the resource
	// and the CRD type(this is the CRD type itself) is neither included or excluded.
	// When it's included, the resource's CRD is already handled. When it's excluded, no need to check.
	if !backupRequest.ResourceIncludesExcludes.ShouldExclude(kuberesource.CustomResourceDefinitions.String()) &&
		!backupRequest.ResourceIncludesExcludes.ShouldInclude(kuberesource.CustomResourceDefinitions.String()) {
		for gr := range backedUpGroupResources {
			kb.backupCRD(log, gr, itemBackupper)
		}
	}

	processedPVBs := itemBackupper.podVolumeBackupper.WaitAllPodVolumesProcessed(log)
	backupRequest.PodVolumeBackups = append(backupRequest.PodVolumeBackups, processedPVBs...)
```

- L714-723 在所有 block 处理完后，若本次备份配置没有显式排除 CRD（或没有显式包含），调用 `backupCRD()` 为已经备份过的 `GroupResource` 补备其 CRD 定义。补备只在当前备份对象中尚未包含 CRD 时发生；其内部实现见 `backupCRD()` L1040-1075。
- 这解释了为什么最终恢复可以“先恢复 CRD 再恢复自定义资源”：即使备份清单未把 CRD 列为 included，只要某个 CR 被备份，对应 CRD 通常会被补入 tarball；但如果用户显式排除/仅包含某些资源，`backupCRD()` 的判定会遵循同等过滤，不能把它理解为无条件备份全部 CRD。
- L725-726 之后等待所有已创建的 PVB 结束，再做最终进度/hook 状态 patch；这一步与 L730-747 的 `Status.HooksAttempted/HooksFailed` 等汇总相邻，但本节不展开其完整循环。

## 4. 终稿入口：重读异步操作产物

原文件 `pkg/backup/backup.go` L1110-1151：

```go

	gzr, err := gzip.NewReader(inBackupFile)
	if err != nil {
		log.Infof("error creating gzip reader: %v", err)
		return err
	}
	defer gzr.Close()
	tr := tar.NewReader(gzr)

	backupRequest.ResolvedActions, err = backupItemActionResolver.ResolveActions(kb.discoveryHelper, log)
	if err != nil {
		log.WithError(errors.WithStack(err)).Debugf("Error from backupItemActionResolver.ResolveActions")
		return err
	}

	// set up a temp dir for the itemCollector to use to temporarily
	// store items as they're scraped from the API.
	tempDir, err := os.MkdirTemp("", "")
	if err != nil {
		return errors.Wrap(err, "error creating temp dir for backup")
	}
	defer os.RemoveAll(tempDir)

	collector := &itemCollector{
		log:                   log,
		backupRequest:         backupRequest,
		discoveryHelper:       kb.discoveryHelper,
		dynamicFactory:        kb.dynamicFactory,
		cohabitatingResources: cohabitatingResources(),
		dir:                   tempDir,
		pageSize:              kb.clientPageSize,
	}

	// Get item list from itemoperation.BackupOperation.Spec.PostOperationItems
	var resourceIDs []velero.ResourceIdentifier
	for _, operation := range asyncBIAOperations {
		if len(operation.Spec.PostOperationItems) != 0 {
			resourceIDs = append(resourceIDs, operation.Spec.PostOperationItems...)
		}
	}
	items := collector.getItemsFromResourceIdentifiers(resourceIDs)
	log.WithField("progress", "").Infof("Collected %d items from the async BIA operations PostOperationItems list", len(items))
```

- 这里位于 `FinalizeBackup()` 内而不是初始备份主循环。L1106-1117 先建立新的 gzip/tar writer 读取旧归档，并解析 `BackupItemActionResolverV2`；最终会写出一个新的 tarball，而不是原地修改旧文件。
- L1125-1141 创建临时目录与新的 `itemCollector`；这意味着终稿阶段可以像初次备份一样通过 API 重新读取对象，而不必从旧 tar 中解析。
- L1143-1151 只从异步操作（`BackupOperation.Spec.PostOperationItems`）收集 `ResourceIdentifier`，再用 `collector.getItemsFromResourceIdentifiers(resourceIDs)` 拉取对象。这是终稿阶段能把“备份时尚未完成、之后被插件改写”的资源补回的关键：初始归档中该对象可能是旧版本或被跳过，终稿用新拉取的对象替换同名条目。
- 注意 `FinalizeBackup()` 只重写本次 `operations` 涉及的 `PostOperationItems` 以及 `updateVolumeInfos` 的结果；普通非异步资源不会因为终稿而重新读取集群。L1159 使用 `hook.NoOpItemHookHandler{}`，说明终稿不会再执行备份 hook。
- L1164 的 `updateFiles` 是路径到 `FileForArchive` 的 map；L1199 的 `finalizeItem()` 对每个重拉对象再跑一次 `backupItem`（`finalize=true`），返回的条目按文件路径覆盖旧 tar 中的同名条目。L1221-1235 还会用 `DataUpload` 对象与异步操作更新 `VolumeInfos` 并写回对象存储。

## 5. 终稿 tarball 重写

原文件 `pkg/backup/backup.go` L1248-1290：

```go
func buildFinalTarball(tr *tar.Reader, tw tarWriter, updateFiles map[string]FileForArchive) error {
	tw.Lock()
	defer tw.Unlock()
	for {
		header, err := tr.Next()
		if err == io.EOF {
			break
		}
		if err != nil {
			return errors.WithStack(err)
		}
		newFile, ok := updateFiles[header.Name]
		if ok {
			// add updated file to archive, skip over tr file content
			if err := tw.WriteHeader(newFile.Header); err != nil {
				return errors.WithStack(err)
			}
			if _, err := tw.Write(newFile.FileBytes); err != nil {
				return errors.WithStack(err)
			}
			delete(updateFiles, header.Name)
		} else {
			// Add original content to new tarball, as item wasn't updated
			if err := tw.WriteHeader(header); err != nil {
				return errors.WithStack(err)
			}
			if _, err := io.Copy(tw, tr); err != nil {
				return errors.WithStack(err)
			}
		}
	}
	// iterate over any remaining map entries, which represent updated items that
	// were not in the original backup tarball
	for _, newFile := range updateFiles {
		if err := tw.WriteHeader(newFile.Header); err != nil {
			return errors.WithStack(err)
		}
		if _, err := tw.Write(newFile.FileBytes); err != nil {
			return errors.WithStack(err)
		}
	}
	return nil
}
```

- `buildFinalTarball()` 的输入是初始备份归档 reader 和一组 `FileForArchive` 更新文件；输出是新的 tar writer。它按原 tar 顺序逐个复制 header，遇到与更新文件同名（按路径）的条目时改用更新文件的 header 和内容，最后追加所有未在旧 tar 中出现的更新文件。
- 因此终稿的字节布局与初始 tarball 一致（相同条目顺序、相同目录结构），只有被 `operations` 涉及的资源内容发生变化或被追加。对下游恢复端来说，最终 tarball 仍是标准的 `resources/.../*.json` 结构，不需要额外协议。
- 该函数不负责上传：上传由 `backup_finalizer_controller` 先 `PutBackupMetadata`（写入带最终 phase 的 `velero-backup.json`），再在有 operations 时 `PutBackupContents`（注释 02）。如果上传失败，控制器不会在 API 对象上写终态，避免“CR 显示 Completed、对象存储还是旧内容”的分裂。
- 由于 tarball 重写发生在内存/temp 文件中，初始归档与终稿之间可能同时存在两份内容；对象存储上只有在所有上传成功后才以新 metadata 指向新 tar。分析对象存储变更时需同时看 metadata 的 phase/completionTimestamp 与 tarball 的 `lastModified`，不能只看 CR 状态。

## 6. 采集器：资源发现与按组列举

原文件 `pkg/backup/item_collector.go` L250-284：

```go
func (r *itemCollector) getGroupItems(
	log logrus.FieldLogger,
	group *metav1.APIResourceList,
	resourceIDsMap map[schema.GroupResource][]velero.ResourceIdentifier,
) ([]*kubernetesResource, error) {
	log = log.WithField("group", group.GroupVersion)

	log.Infof("Getting items for group")

	// Parse so we can check if this is the core group
	gv, err := schema.ParseGroupVersion(group.GroupVersion)
	if err != nil {
		return nil, errors.Wrapf(err, "error parsing GroupVersion %q",
			group.GroupVersion)
	}
	if gv.Group == "" {
		// This is the core group, so make sure we process in the following order:
		// pods, pvcs, pvs, everything else.
		sortCoreGroup(group)
	}

	var items []*kubernetesResource
	for _, resource := range group.APIResources {
		resourceItems, err := r.getResourceItems(log, gv, resource, resourceIDsMap)
		if err != nil {
			log.WithError(err).WithField("resource", resource.String()).
				Error("Error getting items for resource")
			continue
		}

		items = append(items, resourceItems...)
	}

	return items, nil
}
```

- `getGroupItems()` 遍历 discovery 返回的每个 `APIResourceList`。core group 先执行 `sortCoreGroup()`，保证 pods、pvcs、pvs 在其它 core 资源之前被列举（L265-269）。这一顺序会影响 ItemBlock 与 hook 的局部性，但不保证最终 tar 顺序，因为后续会按 `OrderedResources` 再排序。
- 单个资源列举失败时记录 error 并 `continue`，不会中断整个 API 组；这意味着 `Errors>0` 的备份可能仍包含其它资源，最终进入 `PartiallyFailed` 而不是 `Failed`（除非主流程返回 fatal error）。
- `getResourceItems()` 中若传入了 `resourceIDsMap`（例如终稿重拉或附加项补取），会只取指定对象；否则按 include/exclude 列表从 API 列举。`resourceIDsMap != nil` 的分支不重新应用 include/exclude 检查（L224-228 注释），这是一个容易忽略的语义：按 ID 补取依赖调用方已经做好过滤。

原文件 `pkg/backup/item_collector.go` L361-436：

```go
// getResourceItems collects all relevant items for a given group-version-resource.
// If resourceIDsMap is supplied, the items will be pulled from here
// rather than from the cluster and applying include/exclude rules.
func (r *itemCollector) getResourceItems(
	log logrus.FieldLogger,
	gv schema.GroupVersion,
	resource metav1.APIResource,
	resourceIDsMap map[schema.GroupResource][]velero.ResourceIdentifier,
) ([]*kubernetesResource, error) {
	log = log.WithField("resource", resource.Name)

	log.Info("Getting items for resource")

	var (
		gvr = gv.WithResource(resource.Name)
		gr  = gvr.GroupResource()
	)

	orders := getOrderedResourcesForType(
		r.backupRequest.Backup.Spec.OrderedResources,
		resource.Name,
	)
	// Getting the preferred group version of this resource
	preferredGVR, _, err := r.discoveryHelper.ResourceFor(gr.WithVersion(""))
	if err != nil {
		return nil, errors.WithStack(err)
	}

	// If we have a resourceIDs map, then only return items listed in it
	if resourceIDsMap != nil {
		resourceIDs, ok := resourceIDsMap[gr]
		if !ok {
			log.Info("Skipping resource because no items found in supplied ResourceIdentifier list")
			return nil, nil
		}
		var items []*kubernetesResource
		for _, resourceID := range resourceIDs {
			log.WithFields(
				logrus.Fields{
					"namespace": resourceID.Namespace,
					"name":      resourceID.Name,
				},
			).Infof("Getting item")
			resourceClient, err := r.dynamicFactory.ClientForGroupVersionResource(
				gv,
				resource,
				resourceID.Namespace,
			)
			if err != nil {
				log.WithError(errors.WithStack(err)).Error("Error getting client for resource")
				continue
			}
			unstructured, err := resourceClient.Get(resourceID.Name, metav1.GetOptions{})
			if err != nil {
				log.WithError(errors.WithStack(err)).Error("Error getting item")
				continue
			}

			path, err := r.writeToFile(unstructured)
			if err != nil {
				log.WithError(err).Error("Error writing item to file")
				continue
			}

			items = append(items, &kubernetesResource{
				groupResource: gr,
				preferredGVR:  preferredGVR,
				namespace:     resourceID.Namespace,
				name:          resourceID.Name,
				path:          path,
				kind:          resource.Kind,
			})
		}

		return items, nil
	}
```

- L379-387 先取 `OrderedResources` 中该资源类型的顺序，再通过 discovery 找 preferred GVR。`preferredGVR` 会被写进 `kubernetesResource`，决定归档中是否生成 preferred version 路径（见第 8 节）。
- L390-435 是指定 resourceID 的分支：逐项调用 dynamic client Get，并写入临时文件；not found 时记录日志并跳过，不返回致命错误。这个分支常见于 `BackupItemAction` 返回的 additional items（第 7 节）或终稿重取对象。
- L438-441 按资源名判断是否被整体 include/exclude；若资源被排除，整类跳过。这个判定发生在任何对象级检查之前。
- L443-457 处理 cohabitating resources（同名不同组，例如新旧 API 组里的同一资源名）：只处理 discovery 顺序中的第一个已见组，避免重复列举同名资源。`cohabitatingResources` 的初始化在文件前部，这里只体现“seen 后跳过”的结果。
- L462-470 对 Namespace 资源单独调用 `collectNamespaces()`，因为 namespace 的包含/排除还受 namespace filter 与 label selector 影响，不能走普通 namespaced 列表路径。
- L472-479 将集群作用域资源的列举 namespace 固定为空字符串；命名空间作用域资源则从 `getNamespacesToList` 取白名单/通配结果。

原文件 `pkg/backup/item_collector.go` L486-591：

```go
	for _, namespace := range namespacesToList {
		// Check per-namespace resource type filter from ResourcePolicy
		if nsFilter := r.backupRequest.GetNamespaceFilter(namespace); nsFilter != nil {
			_, hasSpecific := nsFilter.ResourceFilterMap[grString]
			if !hasSpecific && nsFilter.CatchAllFilter == nil {
				log.Debugf("Skipping resource %s in namespace %s: not in resourceFilters",
					gr, namespace)
				continue
			}
		}

		unstructuredItems, err := r.listResourceByLabelsPerNamespace(
			namespace, gr, gv, resource, log)
		if err != nil {
			continue
		}

		var lastNS string
		var lastNSFilter *ResolvedNamespaceFilter

		// Collect items in included Namespaces
		for i := range unstructuredItems {
			item := &unstructuredItems[i]
			itemNS := item.GetNamespace()

			// Apply namespace inclusion/exclusion and fine-grained filter policies in-memory for cluster-wide queries.
			if itemNS != "" && namespace == "" {
				if r.backupRequest.NamespaceIncludesExcludes != nil &&
					!r.backupRequest.NamespaceIncludesExcludes.ShouldInclude(itemNS) {
					log.Debugf("Skipping resource %s in namespace %s: namespace excluded",
						gr, itemNS)
					continue
				}

				if hasNamespacedPolicies {
					if itemNS != lastNS {
						lastNS = itemNS
						lastNSFilter = r.backupRequest.GetNamespaceFilter(itemNS)
					}

					if lastNSFilter != nil {
						rf := lastNSFilter.ResourceFilterMap[grString]
						if rf == nil {
							rf = lastNSFilter.CatchAllFilter
						}
						if rf == nil {
							log.Debugf("Skipping resource %s in namespace %s: not in resourceFilters",
								gr, itemNS)
							continue
						}

						// In-memory label selector checks for fine-grained filters
						if rf.LabelSelector != nil || len(rf.OrLabelSelectors) > 0 {
							itemLabels := labels.Set(item.GetLabels())
							if rf.LabelSelector != nil && !rf.LabelSelector.Matches(itemLabels) {
								log.Debugf("Skipping resource %s in namespace %s: does not match labelSelector",
									gr, itemNS)
								continue
							}
							if len(rf.OrLabelSelectors) > 0 {
								matched := false
								for _, s := range rf.OrLabelSelectors {
									if s.Matches(itemLabels) {
										matched = true
										break
									}
								}
								if !matched {
									log.Debugf("Skipping resource %s in namespace %s: does not match orLabelSelectors",
										gr, itemNS)
									continue
								}
							}
						}
					}
				}
			}

			path, err := r.writeToFile(item)
			if err != nil {
				log.WithError(err).Error("Error writing item to file")
				continue
			}

			items = append(items, &kubernetesResource{
				groupResource: gr,
				preferredGVR:  preferredGVR,
				namespace:     item.GetNamespace(),
				name:          item.GetName(),
				path:          path,
				kind:          resource.Kind,
			})

			if item.GetNamespace() != "" &&
				r.backupRequest.NamespaceIncludesExcludes.ShouldInclude(item.GetNamespace()) {
				log.Debugf("Track namespace %s in nsTracker", item.GetNamespace())
				r.nsTracker.track(item.GetNamespace())
			}
		}
	}

	if len(orders) > 0 {
		items = sortResourcesByOrder(r.log, items, orders)
	}

	return items, nil
```

- L486-495：如果该 namespace 存在 `namespacedFilterPolicies`，先检查本资源类型是否在 `resourceFilters` 中，或者是否存在 catch-all；都没有就跳过整个 namespace-资源组合。这是 Stage 1（列举前）的粗过滤。
- L497-501 调用 `listResourceByLabelsPerNamespace`；错误被 `continue` 吞掉并留给日志，而不是立刻失败。若用户发现某类资源消失，需要先确认是否有被过滤的日志，再看 `Errors` 计数。
- L511-561 是在“按所有命名空间一次性列举”或 client 返回跨 namespace 结果时的内存二次过滤：先按 namespace include/exclude 检查，再按 per-namespace resource filter 的 label selector/orLabelSelectors 检查。L520 的 `hasNamespacedPolicies` 只在存在 namespace 级策略时进入；如果没有 namespace 级策略，这里不做任何 label 过滤（备份级的 `LabelSelector`/`OrLabelSelectors` 已在 API 请求参数中处理）。
- L564-583 写出临时 JSON 文件，并把 namespace 记录到 `nsTracker` 供后续 namespace 过滤使用；`writeToFile` 失败也只记日志并跳过，不会让整个备份直接失败。
- L587-589 若有 `OrderedResources` 顺序则调用 `sortResourcesByOrder()`，把指定名称的对象排到前面并设置 `orderedResource=true`。注意该排序作用于对象名而不是 GroupResource；没匹配到的项保持原顺序追加。`getAllItems()` 最后再经过 `nsTracker.filterNamespaces`，确保 namespace 包含/排除与标签选择一致（`item_collector.go` L210-215）。

## 7. 逐项入口与过滤检查

原文件 `pkg/backup/item_backupper.go` L92-188：

```go
func (ib *itemBackupper) backupItem(logger logrus.FieldLogger, obj runtime.Unstructured, groupResource schema.GroupResource, preferredGVR schema.GroupVersionResource, mustInclude, finalize bool, itemBlock *BackupItemBlock) (bool, []FileForArchive, error) {
	selectedForBackup, files, err := ib.backupItemInternal(logger, obj, groupResource, preferredGVR, mustInclude, finalize, itemBlock)
	// return if not selected, an error occurred, there are no files to add, or for finalize
	if !selectedForBackup || err != nil || len(files) == 0 || finalize {
		return selectedForBackup, files, err
	}
	ib.tarWriter.Lock()
	defer ib.tarWriter.Unlock()
	for _, file := range files {
		if err := ib.tarWriter.WriteHeader(file.Header); err != nil {
			return false, []FileForArchive{}, errors.WithStack(err)
		}

		if _, err := ib.tarWriter.Write(file.FileBytes); err != nil {
			return false, []FileForArchive{}, errors.WithStack(err)
		}
	}
	return true, []FileForArchive{}, nil
}

func (ib *itemBackupper) itemInclusionChecks(log logrus.FieldLogger, mustInclude bool, metadata metav1.Object, obj runtime.Unstructured, groupResource schema.GroupResource) bool {
	if mustInclude {
		log.Infof("Skipping the exclusion checks for this resource")
	} else {
		if metadata.GetLabels()[velerov1api.ExcludeFromBackupLabel] == "true" {
			log.Infof("Excluding item because it has label %s=true", velerov1api.ExcludeFromBackupLabel)
			ib.trackSkippedVolume(obj, groupResource, "", fmt.Sprintf("item has label %s=true", velerov1api.ExcludeFromBackupLabel), log)
			return false
		}
		// NOTE: we have to re-check namespace & resource includes/excludes because it's possible that
		// backupItem can be invoked by a custom action.
		namespace := metadata.GetNamespace()
		if namespace != "" && !ib.backupRequest.NamespaceIncludesExcludes.ShouldInclude(namespace) {
			log.Info("Excluding item because namespace is excluded")
			return false
		}

		// NOTE: we specifically allow namespaces to be backed up even if it's excluded.
		// This check is more permissive for cluster resources to let those passed in by
		// plugins' additional items to get involved.
		// Only expel cluster resource when it's specifically listed in the excluded list here.
		if namespace == "" && groupResource != kuberesource.Namespaces &&
			ib.backupRequest.ResourceIncludesExcludes.ShouldExclude(groupResource.String()) {
			log.Info("Excluding item because resource is cluster-scoped and is excluded by cluster filter.")
			return false
		}

		// Only check namespace-scoped resource to avoid expelling cluster resources
		// are not specified in included list.
		if namespace != "" && !ib.backupRequest.ResourceIncludesExcludes.ShouldInclude(groupResource.String()) {
			log.Info("Excluding item because resource is excluded")
			return false
		}

		// Per-kind name filter from ResourcePolicy namespace filter.
		if namespace != "" {
			if nsFilter := ib.backupRequest.GetNamespaceFilter(namespace); nsFilter != nil {
				rf := nsFilter.ResourceFilterMap[groupResource.String()]
				if rf == nil {
					rf = nsFilter.CatchAllFilter
				}
				// When rf is still nil the item's kind is not listed in the namespace filter and
				// there is no catch-all entry. This is an intentional permissive passthrough:
				// plugin-injected additional items (returned by BackupItemAction) must be able
				// to reach the archive even when their kind was not explicitly listed in
				// namespacedFilterPolicies, because excluding them at Stage 2 would break backup
				// completeness. For example, a CSI plugin may inject a VolumeSnapshotContent
				// as an additional item that is required for a correct restore. Kind-level
				// exclusion for the primary collection pass is enforced earlier in
				// item_collector.go (Stage 1).
				if rf != nil && rf.NameIE != nil {
					if !rf.NameIE.ShouldInclude(metadata.GetName()) {
						log.Infof("Excluding item: name does not match resource filter for kind %s",
							groupResource)
						return false
					}
				}
			}
		} else {
			// Cluster-scoped resource name filter
			if ib.backupRequest.ClusterScopedFilterMap != nil {
				if rf, ok := ib.backupRequest.ClusterScopedFilterMap[groupResource.String()]; ok && rf.NameIE != nil {
					if !rf.NameIE.ShouldInclude(metadata.GetName()) {
						log.Infof("Excluding item: name does not match clusterScopedFilterPolicy for kind %s", groupResource)
						return false
					}
				}
			}
		}
	}

	if metadata.GetDeletionTimestamp() != nil {
		log.Info("Skipping item because it's being deleted.")
		return false
	}
	return true
}
```

- L92-110 `backupItem()` 是加锁写 tar 的外层：先调用 `backupItemInternal()`，当 `finalize=true` 时不写 tar（终稿只返回文件列表给 `buildFinalTarball`，或者由上层处理），并且只有在选中的项且有文件时才加 `tarWriter` 锁写入。tar 写入本身是串行临界区，但 `backupItemInternal()` 中的 API 调用/插件执行可以并发。
- L112-120 `itemInclusionChecks()` 先处理 `mustInclude`：BIA 明确要求包含的项或 finalize 阶段会跳过全部排除检查。普通对象若带 `velero.io/exclude-from-backup=true` 标签则排除，并记录 skipped volume（如果它是 PV/PVC 相关对象）。
- L121-144 重新检查 namespace 与 resource include/exclude：注释指出 `backupItem` 可能由自定义 action 间接调用，所以不能只依赖 collector 的粗筛。对 cluster-scoped 资源，只有当它被显式列在 `ExcludedResources` 时才排除（L129-136），否则允许通过；这使插件注入的集群级附加项不会因为“未列入 IncludedResources”而被丢弃。对 namespaced 资源，则必须在 included 范围内。
- L146-180 应用 ResourcePolicy 的名称过滤：namespaced 资源取该 namespace 的 resource filter（优先具体 kind，其次 catch-all）；当 `rf` 为 nil（资源类型未列出且无 catch-all）时有意放行，注释明确这是为了让插件注入的附加项能到达归档，真正的 kind 级排除在 collector 的 Stage 1 完成。对 cluster-scoped 资源，只检查 `ClusterScopedFilterMap` 里显式存在的 `NameIE`，不因缺少条目而排除。
- L183-186 任何带 `DeletionTimestamp` 的对象都被跳过（正在终止的资源不作为备份内容）。这一检查发生在去重之前，所以被终止的对象不会被登记为已备份。

## 8. 去重、动作执行与卷/归档写入

原文件 `pkg/backup/item_backupper.go` L190-369：

```go
func (ib *itemBackupper) backupItemInternal(logger logrus.FieldLogger, obj runtime.Unstructured, groupResource schema.GroupResource, preferredGVR schema.GroupVersionResource, mustInclude, finalize bool, itemBlock *BackupItemBlock) (bool, []FileForArchive, error) {
	var itemFiles []FileForArchive
	metadata, err := meta.Accessor(obj)
	if err != nil {
		return false, itemFiles, err
	}

	namespace := metadata.GetNamespace()
	name := metadata.GetName()

	log := logger.WithFields(map[string]any{
		"name":      name,
		"resource":  groupResource.String(),
		"namespace": namespace,
	})

	if !ib.itemInclusionChecks(log, mustInclude, metadata, obj, groupResource) {
		return false, itemFiles, nil
	}

	key := itemKey{
		resource:  resourceKey(obj),
		namespace: namespace,
		name:      name,
	}

	if ib.backupRequest.BackedUpItems.Has(key) {
		log.Info("Skipping item because it's already been backed up.")
		// returning true since this item *is* in the backup, even though we're not backing it up here
		return true, itemFiles, nil
	}
	ib.backupRequest.BackedUpItems.AddItem(key)
	log.Info("Backing up item")

	var (
		backupErrs []error
		pod        *corev1api.Pod
		pvbVolumes []string
	)

	if optedOut, podName := ib.podVolumeSnapshotTracker.OptedoutByPod(namespace, name); optedOut {
		ib.trackSkippedVolume(obj, groupResource, podVolumeApproach, fmt.Sprintf("opted out due to annotation in pod %s", podName), log)
	}

	if groupResource == kuberesource.Pods {
		// pod needs to be initialized for the unstructured converter
		pod = new(corev1api.Pod)
		if err := runtime.DefaultUnstructuredConverter.FromUnstructured(obj.UnstructuredContent(), pod); err != nil {
			backupErrs = append(backupErrs, errors.WithStack(err))
			// nil it on error since it's not valid
			pod = nil
		} else {
			// Get the list of volumes to back up using pod volume backup from the pod's annotations
			// or volume policy approach. Remove from this list any volumes that use a PVC that we've
			// already backed up (this would be in a read-write-many scenario,
			// where it's been backed up from another pod), since we don't need >1 backup per PVC.
			for _, volume := range pod.Spec.Volumes {
				shouldDoFSBackup, err := ib.volumeHelperImpl.ShouldPerformFSBackup(volume, *pod)

				if err != nil {
					backupErrs = append(backupErrs, errors.WithStack(err))
				}

				if shouldDoFSBackup {
					// track the volumes backing up by PVB , so that when we backup PVCs/PVs
					// via an item action in the next step, we don't snapshot PVs that will have their data backed up
					// with pod volume backup.
					ib.podVolumeSnapshotTracker.Track(pod, volume.Name)

					if found, pvcName := ib.podVolumeSnapshotTracker.TakenForPodVolume(pod, volume.Name); found {
						log.WithFields(map[string]any{
							"podVolume": volume,
							"pvcName":   pvcName,
						}).Info("Pod volume uses a persistent volume claim which has already been backed up from another pod, skipping.")
						continue
					}
					pvbVolumes = append(pvbVolumes, volume.Name)
				} else {
					ib.podVolumeSnapshotTracker.Optout(pod, volume.Name)
				}
			}
		}
	}

	// capture the version of the object before invoking plugin actions as the plugin may update
	// the group version of the object.
	versionPath := resourceVersion(obj)

	updatedObj, additionalItemFiles, err := ib.executeActions(log, obj, groupResource, name, namespace, metadata, finalize, itemBlock)
	if err != nil {
		backupErrs = append(backupErrs, err)
		return false, itemFiles, kubeerrs.NewAggregate(backupErrs)
	}

	// If err is nil and updatedObj is nil, it means the item is skipped by plugin action,
	// we should return here to avoid backing up the item, and avoid potential NPE in the following code.
	if updatedObj == nil {
		log.Infof("Remove item from the backup's backupItems list and totalItems list because it's skipped by plugin action.")
		ib.backupRequest.BackedUpItems.DeleteItem(key)
		return false, itemFiles, nil
	}

	itemFiles = append(itemFiles, additionalItemFiles...)
	obj = updatedObj
	if metadata, err = meta.Accessor(obj); err != nil {
		return false, itemFiles, errors.WithStack(err)
	}
	// update name and namespace in case they were modified in an action
	name = metadata.GetName()
	namespace = metadata.GetNamespace()

	if groupResource == kuberesource.PersistentVolumes {
		if err := ib.addVolumeInfo(obj, log); err != nil {
			backupErrs = append(backupErrs, err)
		}

		if err := ib.takePVSnapshot(obj, log); err != nil {
			backupErrs = append(backupErrs, err)
		}
	}

	if groupResource == kuberesource.Pods && pod != nil {
		// this function will return partial results, so process podVolumeBackups
		// even if there are errors.
		podVolumeBackups, podVolumePVCBackupSummary, errs := ib.backupPodVolumes(log, pod, pvbVolumes)

		backupErrs = append(backupErrs, errs...)

		// Mark the volumes that has been processed by pod volume backup as Taken in the tracker.
		for _, pvb := range podVolumeBackups {
			ib.podVolumeSnapshotTracker.Take(pod, pvb.Spec.Volume)
		}

		// Track/Untrack the volumes based on podVolumePVCBackupSummary
		if podVolumePVCBackupSummary != nil {
			for _, skippedPVC := range podVolumePVCBackupSummary.Skipped {
				if obj, err := runtime.DefaultUnstructuredConverter.ToUnstructured(skippedPVC.PVC); err != nil {
					backupErrs = append(backupErrs, errors.WithStack(err))
				} else {
					ib.trackSkippedVolume(&unstructured.Unstructured{Object: obj}, kuberesource.PersistentVolumeClaims,
						podVolumeApproach, skippedPVC.Reason, log)
				}
			}
			for _, pvc := range podVolumePVCBackupSummary.Backedup {
				if obj, err := runtime.DefaultUnstructuredConverter.ToUnstructured(pvc); err != nil {
					backupErrs = append(backupErrs, errors.WithStack(err))
				} else {
					ib.unTrackSkippedVolume(&unstructured.Unstructured{Object: obj}, kuberesource.PersistentVolumeClaims, log)
				}
			}
		}
	}

	if len(backupErrs) != 0 {
		return false, itemFiles, kubeerrs.NewAggregate(backupErrs)
	}

	itemBytes, err := json.Marshal(obj.UnstructuredContent())
	if err != nil {
		return false, itemFiles, errors.WithStack(err)
	}

	if versionPath == preferredGVR.Version {
		// backing up preferred version backup without API Group version - for backward compatibility
		log.Debugf("Resource %s/%s, version= %s, preferredVersion=%s", groupResource.String(), name, versionPath, preferredGVR.Version)
		fileForArchive, err := getFileForArchive(namespace, name, groupResource.String(), "", itemBytes)
		if err != nil {
			return false, itemFiles, err
		}
		itemFiles = append(itemFiles, fileForArchive)
		versionPath = versionPath + velerov1api.PreferredVersionDir
	}

	fileForArchive, err := getFileForArchive(namespace, name, groupResource.String(), versionPath, itemBytes)
	if err != nil {
		return false, itemFiles, err
	}
	itemFiles = append(itemFiles, fileForArchive)
	return true, itemFiles, nil
}
```

- L206-208 先做包含检查；L210-221 用 `itemKey{resource, namespace, name}` 去重，一旦登记为已备份，后续同 key 直接返回 `true`（视为“已在备份中”），避免插件返回重复附加项时重复写 tar。注意登记发生在动作执行之前：如果动作执行失败，主流程会返回 error，但该 key 仍留在 map 中；同一备份后续再遇到同 key 可能直接跳过，这是源码层面的顺序特征。
- L230-232 检查 pod volume 是否被注解 opt-out（`podVolumeSnapshotTracker`），若 opted out 则记录 skipped 原因；实际是否创建 PVB 在 L246-270 的 `ShouldPerformFSBackup()` 决定。
- L246-269 对 Pod 的每个卷询问 `ShouldPerformFSBackup(volume, *pod)`。为 true 且该 PVC 尚未被另一个 Pod 的 PVB 覆盖时加入 `pvbVolumes`；否则 `Optout`。同一 PVC 在 RWM 多 Pod 共享卷时只由第一个 Pod 触发 PVB，`TakenForPodVolume` 正是为避免重复备份同一 PVC。
- L274-278 在执行动作前记录对象的 `versionPath`；动作可能修改对象的 apiVersion/kind（例如 CSI action 转换），因此需要在动作前锁定版本路径。
- L278-290 调用 `executeActions()`；返回 `updatedObj == nil` 表示插件动作主动丢弃/跳过了对象（例如 `velero.io/skip-from-backup`），此时从 `BackedUpItems` 删除 key 并返回 false，不写 tar。这个“删除登记”很重要：被插件跳过的对象不应占用去重名额。
- L301-309 对 PV 先 `addVolumeInfo()` 再 `takePVSnapshot()`；两个错误都收集在 `backupErrs` 中而不是立即返回，因此一个 PV 的快照失败不会阻止其余 PV 的卷信息写入，但最终该项会返回聚合错误。
- L311-341 对 Pod 调用 `backupPodVolumes()` 创建 PVB；成功返回的 PVB 会标记为 Taken，`podVolumePVCBackupSummary` 中跳过的 PVC 记录 skipped reason，已备份的 PVC 则 unTrack。注意 `backupPodVolumes` 的错误同样追加到 `backupErrs`，若已有错误则 L343-345 聚合返回，导致该 Pod 对象本身也不会写入 tar——即“卷备份失败会让 Pod 对象备份失败”。
- L347-368 把对象 JSON marshal 后写入 `resources/<groupResource>/<versionPath>/<scope>/<namespace>/<name>.json` 结构；若当前 `versionPath == preferredGVR.Version`，会额外写一份不含 version 的兼容路径，并把 versionPath 加上 `PreferredVersionDir` 后缀再写正式路径。因此同一对象在 preferred version 情况下可能有两个归档条目；恢复端优先读带版本/首选版本路径（注释 03）。

## 9. BIA 执行、附加项、异步操作与跳过标记

原文件 `pkg/backup/item_backupper.go` L452-532：

```go
		updatedItem, additionalItemIdentifiers, operationID, postOperationItems, err := action.Execute(obj, ib.backupRequest.Backup)
		if err != nil {
			return nil, itemFiles, errors.Wrapf(err, "error executing custom action (groupResource=%s, namespace=%s, name=%s)", groupResource.String(), namespace, name)
		}

		u := &unstructured.Unstructured{Object: updatedItem.UnstructuredContent()}

		if _, ok := u.GetAnnotations()[velerov1api.SkipFromBackupAnnotation]; ok {
			log.Infof("Resource (groupResource=%s, namespace=%s, name=%s) is skipped from backup by action %s.",
				groupResource.String(), namespace, name, actionName)
			return nil, itemFiles, nil
		}

		if actionName == csiBIAPluginName {
			if additionalItemIdentifiers == nil && u.GetAnnotations()[velerov1api.SkippedNoCSIPVAnnotation] == "true" {
				// snapshot was skipped by CSI plugin
				log.Infof("skip CSI snapshot for PVC %s as it's not a CSI compatible volume", namespace+"/"+name)
				ib.trackSkippedVolume(obj, groupResource, csiSnapshotApproach, "skipped b/c it's not a CSI volume", log)
				delete(u.GetAnnotations(), velerov1api.SkippedNoCSIPVAnnotation)
			} else {
				// the snapshot has been taken by the BIA plugin
				log.Infof("Untrack the PVC %s, because it's backed up by CSI BIA.", namespace+"/"+name)
				ib.unTrackSkippedVolume(obj, kuberesource.PersistentVolumeClaims, log)
			}
		}

		mustInclude := u.GetAnnotations()[velerov1api.MustIncludeAdditionalItemAnnotation] == "true" || finalize
		// remove the annotation as it's for communication between BIA and velero server,
		// we don't want the resource be restored with this annotation.
		delete(u.GetAnnotations(), velerov1api.MustIncludeAdditionalItemAnnotation)
		obj = u

		// If the BIA specifies that additional items must be included, we track any PVCs returned as additional items.
		// This tracking is necessary because the FSB (File System Backup) evaluation for a Pod
		// happens before its PVCs are processed. By tracking these explicitly included PVCs here,
		// the FSB logic can correctly determine that the PVC will be backed up and therefore
		// a PodVolumeBackup should be created.
		// We track this unconditionally when mustInclude is true, because fine-grained backup filters
		// might exclude a PVC even if it's globally included, but mustInclude overrides those filters.
		if mustInclude && ib.backupRequest.MustIncludeAdditionalItemPVCs != nil {
			for _, additionalItem := range additionalItemIdentifiers {
				if additionalItem.GroupResource == kuberesource.PersistentVolumeClaims {
					key := itemKey{
						resource:  additionalItem.GroupResource.String(),
						namespace: additionalItem.Namespace,
						name:      additionalItem.Name,
					}
					ib.backupRequest.MustIncludeAdditionalItemPVCs.AddItem(key)
				}
			}
		}

		// If async plugin started async operation, add it to the ItemOperations list
		// ignore during finalize phase
		if operationID != "" {
			if finalize {
				return nil, itemFiles, fmt.Errorf("backup Item Action created operation during finalize (groupResource=%s, namespace=%s, name=%s)", groupResource.String(), namespace, name)
			}
			resourceIdentifier := velero.ResourceIdentifier{
				GroupResource: groupResource,
				Namespace:     namespace,
				Name:          name,
			}
			now := metav1.Now()
			newOperation := itemoperation.BackupOperation{
				Spec: itemoperation.BackupOperationSpec{
					BackupName:         ib.backupRequest.Backup.Name,
					BackupUID:          string(ib.backupRequest.Backup.UID),
					BackupItemAction:   action.Name(),
					ResourceIdentifier: resourceIdentifier,
					OperationID:        operationID,
				},
				Status: itemoperation.OperationStatus{
					Phase:   itemoperation.OperationPhaseNew,
					Created: &now,
				},
			}
			newOperation.Spec.PostOperationItems = postOperationItems
			itemOperList := ib.backupRequest.GetItemOperationsList()
			*itemOperList = append(*itemOperList, &newOperation)
		}
```

- L452 调用插件 action 的 `Execute(obj, backup)`，返回四类结果：更新后的对象、附加项标识符、异步操作 ID、异步完成后的 post-operation items。任何执行错误都会包装成 `error executing custom action` 并让当前项失败。
- L459-463 如果动作在对象注解中写入 `velero.io/skip-from-backup`，直接返回 nil 对象，作用等同“动作决定跳过该项”。这与 `resourcepolicies.Skip` 在 L420-424 的跳过不同：后者是在动作匹配阶段根据 ResourcePolicy 规则跳过某个 action，仍可能继续执行其它 action；前者是执行后对整个对象生效。
- L465-476 针对内置 CSI BIA：如果没有 additional items 且对象带 `velero.io/skipped-no-csi-pv=true`，说明 PVC 不是 CSI 卷、未创建快照，此时记录 skipped volume 并删除内部注解；否则认为 CSI 快照已创建，取消 skipped volume 跟踪。内部注解不应出现在最终备份中，因此被删除。
- L478-482 `MustIncludeAdditionalItemAnnotation` 只在对象注解值为 `"true"` 或 `finalize` 阶段生效；随后从注解中删除，避免把 Velero 内部控制注解带到恢复端。`mustInclude` 会跳过后续项级排除检查，这就是“插件要求的依赖项必须被备份”的强制路径。
- L484-502 当必须包含且附加项中包含 PVC 时，把这些 PVC 加入 `MustIncludeAdditionalItemPVCs`。这是为解决“Pod 先于 PVC 处理，FSB 判断时还不知道某个 PVC 被插件作为附加项带入”的时序问题；finalize 阶段也保持一致。
- L504-532 如果 `operationID != ""` 且不是 finalize 阶段，则创建 `BackupOperation`（Phase New，记录 BackupName/UID、BackupItemAction、ResourceIdentifier、OperationID、PostOperationItems）并追加到请求的操作列表；在 finalize 阶段再产生操作 ID 会直接报错，防止终稿递归产生新异步任务。
- L534-583 遍历附加项：先在当前 ItemBlock 中查找已读入的项以避免再次访问 API；找不到时通过 discovery 获取 GVR/client 并从集群 Get；NotFound 只记警告并跳过；其余错误返回失败。然后递归调用 `backupItem()` 写入附加项，递归时把 `mustInclude` 与 `finalize` 传下去。这意味着附加项可以继续产生新的附加项，但都受同一个 `BackedUpItems` 去重保护。
- L584-585 每个 action 都可能追加 `itemFiles`，最终返回当前对象（可能已被多个 action 连续修改）与所有附加项文件。注意 action 链是按 resolver 顺序依次执行的：前一个 action 修改后的对象会传给下一个 action。

## 10. PV 快照决策与 VolumeSnapshotter 选择

原文件 `pkg/backup/item_backupper.go` L610-640：

```go
func (ib *itemBackupper) takePVSnapshot(obj runtime.Unstructured, log logrus.FieldLogger) error {
	log.Info("Executing takePVSnapshot")

	pv := new(corev1api.PersistentVolume)
	if err := runtime.DefaultUnstructuredConverter.FromUnstructured(obj.UnstructuredContent(), pv); err != nil {
		return errors.WithStack(err)
	}

	log = log.WithField("persistentVolume", pv.Name)

	snapshotVolume, err := ib.volumeHelperImpl.ShouldPerformSnapshot(obj, kuberesource.PersistentVolumes)
	if err != nil {
		return err
	}

	if !snapshotVolume {
		ib.trackSkippedVolume(
			obj,
			kuberesource.PersistentVolumes,
			volumeSnapshotApproach,
			"not satisfy the criteria for VolumePolicy or the legacy snapshot way",
			log,
		)
		return nil
	}

	// #4758 Do not take snapshot for CSI PV to avoid duplicated snapshotting, when CSI feature is enabled.
	if features.IsEnabled(velerov1api.CSIFeatureFlag) && pv.Spec.CSI != nil {
		log.Infof("Skipping snapshot of persistent volume %s, because it's handled by CSI plugin.", pv.Name)
		return nil
	}
```

- L620-634 先询问 `volumeHelperImpl.ShouldPerformSnapshot(obj, PersistentVolumes)`；若为 false（ResourcePolicy/VolumePolicy 不要求 native snapshot），记录 skipped volume 并返回。这里的 `ShouldPerformSnapshot` 与 PVC 的 CSI 判断、FSB 判断是分开的：同一个 PVC 可以走 CSI 数据搬运/FSB，而 PV 对象不再走 native snapshot。
- L636-640 当 CSI feature 开启且 PV 有 `Spec.CSI` 时跳过 native snapshot，因为 CSI 路径会由 PVC 的 CSI BIA 创建 VolumeSnapshot/VolumeSnapshotContent，避免重复快照。这是 CSI 与 native snapshotter 的互斥保护。
- L642-644 的源码注释（含遗留标记）说明 data mover 目前只支持 CSI 场景；本节在代码块中略去该标记行，保留可读逻辑：如果 `SnapshotMoveData=true` 且是 native snapshotter 路径，会记录警告，并在启用 CSI 但 PV 非 CSI 时给出 fallback 提示。功能上不会让 native snapshotter 搬运数据。
- 截止 L640 还没有执行快照；真正的快照创建在下面 654 之后的资源策略匹配与 snapshotter 循环中。

原文件 `pkg/backup/item_backupper.go` L654-681：

```go
	if ib.backupRequest.ResPolicies != nil {
		pvc := new(corev1api.PersistentVolumeClaim)
		if pv.Spec.ClaimRef != nil {
			err = ib.kbClient.Get(context.Background(), kbClient.ObjectKey{
				Namespace: pv.Spec.ClaimRef.Namespace,
				Name:      pv.Spec.ClaimRef.Name},
				pvc)
			if err != nil {
				return err
			}
		}
		vfd := resourcepolicies.NewVolumeFilterData(pv, nil, pvc)
		if action, err := ib.backupRequest.ResPolicies.GetMatchAction(vfd); err != nil {
			log.WithError(err).Errorf("Error getting matched resource policies for pv %s", pv.Name)
			return nil
		} else if action != nil && action.Type == resourcepolicies.Skip {
			log.Infof("skip snapshot of pv %s for the matched resource policies", pv.Name)
			// at this point we are sure this object is PV therefore we'll call the tracker directly
			pvcName := ""
			pvcNamespace := ""
			if pv.Spec.ClaimRef != nil {
				pvcName = pv.Spec.ClaimRef.Name
				pvcNamespace = pv.Spec.ClaimRef.Namespace
			}
			ib.backupRequest.SkippedVolumeTracker.Track(pv.Name, pvcName, pvcNamespace, volumeSnapshotApproach, "matched action is 'skip' in chosen resource policies")
			return nil
		}
	}
```

- L654-681 若存在 `ResPolicies`，且 PV 有 `ClaimRef`，会读取关联 PVC 并构造 `VolumeFilterData(pv, nil, pvc)` 交给 resource policy 匹配；若匹配 action 为 `Skip`，则记录 skipped volume 并直接返回 nil，不创建快照。注意当 PV 没有 ClaimRef 时仍然构造仅含 PV 的 filter data；读取 PVC 失败会直接返回 error。
- 之后的 L685 起是 AZ 查找（先 `topology.kubernetes.io/zone`，再旧标签，再检查 nodeAffinity 中的 EBS/Azure/GKE/OpenStack zone key）；找不到 zone 时仍然继续，只是把空 zone 传给 snapshotter。
- L706-728 遍历 `backupRequest.SnapshotLocations`，通过 `volumeSnapshotterCache.SetNX(snapshotLocation)` 取得插件实例，并调用 `GetVolumeID(obj)`；只有返回非空 volumeID 的 snapshotter 才被选中。多个 VSL 时取第一个能处理该 PV 的；一个都不能处理时 L730-741 记录“no applicable volumesnapshotter found”并跳过，而不是失败——这给 CSI 路径留出机会。
- 真正调用 `CreateSnapshot(volumeID, zone, tags)` 在 L771，tags 包括备份标签、`velero.io/backup` 与 `velero.io/pv`；失败时 snapshot.Status.Phase 记为 Failed，但仍加入 `VolumeSnapshots`，成功则记 Completed 与 ProviderSnapshotID。`takePVSnapshot()` 返回聚合错误，控制器在 `runBackup()` 里统计 `VolumeSnapshotsAttempted/Completed`。
- 快照创建本身是同步调用 snapshotter 插件的操作；若插件内部是异步的（例如云盘快照 API 返回 pending），Velero 只记录插件返回的 snapshotID/phase，不在这里轮询云厂商快照是否可用（除非 CSI plugin 另有逻辑）。因此“备份 Completed”不等于“每个云快照都已可用”，验收必须核对实际快照状态与恢复演练。

## 11. 静态观察与未覆盖说明

- **输入边界**：`BackupWithResolvers()` 的过滤参数组合（旧/新/ResourcePolicy）在控制器准备阶段已校验；但直接构造 `Backup` CR 绕过 CLI 时仍可能触发运行期错误。本注释只说明源码分支，不判断 server-side validation 是否覆盖所有组合。
- **并发边界**：ItemBlock worker 池的并发只保证 block 之间并行，block 内顺序执行；block 的划分依赖 `orderedResource` 与相邻 GroupResource。`item_block_worker_pool.go` 与 `itemblock.go` 的完整错误处理、取消行为未逐行节选，属于未覆盖范围。
- **未覆盖文件**：`pkg/backup/item_collector.go` 的 `collectNamespaces()`、`listResourceByLabelsPerNamespace()`、`writeToFile()` 完整实现，`pkg/backup/item_backupper.go` 的 `addVolumeInfo()`、`volumeSnapshot()`、`getFileForArchive()`，`pkg/backup/itemblock.go` 的 `executeItemBlockActions()`、`waitUntilPVBsProcessed()` 实现未逐行节选；相关行为只在调用点描述，不推断内部行号。
- **未验证**：未运行集群备份，无法验证 ItemBlock 规模对内存/API 并发的影响、插件崩溃/超时后的重试行为、tar 写入错误后的清理，以及 `OrderedResources` 与实际 hook 执行顺序的互动。
- **复验方法**：按 [`../上游原文/SHA256SUMS.txt`](../上游原文/SHA256SUMS.txt) 校验 `pkg/backup/backup.go`、`pkg/backup/item_collector.go`、`pkg/backup/item_backupper.go` 后，按上述行号逐段比对；代码块首尾行应与原文一致。
