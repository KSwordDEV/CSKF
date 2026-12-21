# 注释 05：更新驱动、XPC 安装器、安装流程与命令行接口

本注释静态阅读 Sparkle 2.11.0 的更新驱动与安装链路：`SPUBasicUpdateDriver` 的只读卷/转移位置保护、更新项发现通知与无更新原因分类；`SPUCoreBasedUpdateDriver` 的下载、解压、增量失败回退与安装收尾分派；`SPUAutomaticUpdateDriver`、`SPUScheduledUpdateDriver`、`SPUUserInitiatedUpdateDriver`、`SPUProbingUpdateDriver` 四种驱动对同一核心流程的包装差异；`SPUInstallerDriver` 与 `SUInstallerConnection` 的 XPC 消息状态机与超时；`SUInstallerLauncher` 的授权与 launchd job 提交；`AppInstaller` 的连接校验、安装输入解析、路径安全检查、下载名随机化与三阶段安装；`SUInstaller` 的安装源定位与符号链接拒绝；`SUPlainInstaller` 的跨卷搬运、交换/回退与防降级；`sparkle-cli` 的参数与校验。

固定上游：

- `sparkle-project/Sparkle`，标签 `2.11.0`，提交 `bef2743ccad93e1c04e70c44cd80252d90d2637f`，许可 MIT（仓库根 `LICENSE`，含第三方许可条款），取得日期 2026-12-21。

原文件（路径相对归档根 `上游原文/Sparkle-2.11.0/`）：

- `Sparkle/SPUBasicUpdateDriver.m`、`Sparkle/SPUCoreBasedUpdateDriver.m`（本页节选）
- `Sparkle/SPUAutomaticUpdateDriver.m`、`SPUScheduledUpdateDriver.m`、`SPUUserInitiatedUpdateDriver.m`、`SPUProbingUpdateDriver.m`（本页节选）
- `Sparkle/SPUInstallerDriver.m`（本页节选）
- `InstallerConnection/SUInstallerConnection.m`（本页节选）
- `InstallerLauncher/SUInstallerLauncher.m`（本页节选）
- `Autoupdate/AppInstaller.m`、`Autoupdate/SUInstaller.m`、`Autoupdate/SUPlainInstaller.m`（本页节选）
- `sparkle-cli/main.m`（本页节选）

对应主文章节：第 10 章（安装器、XPC 与权限分离）、第 11 章（安装流程、原子替换与失败回退）、第 12 章（更新驱动分层与状态机）、第 13 章（工程接口、CLI 与检测运营）。

说明：代码块为上游原文逐行节选（已去掉行尾回车符），未改动代码字符；中文说明写在代码块后的条目里。行号均指固定提交中 `Sparkle-2.11.0/` 下的原文件行号，不是本页行号。少数上游行含遗留标记注释，本页节选已避开这些行。全部判断来自静态阅读，未安装、编译、启动或运行安装器、XPC 服务、launchd job、`sparkle-cli`，未进行任何安装、替换、提权或重启动操作。

---

## 1. 基础更新驱动

### 1.1 只读卷与转移位置保护

原文件 `Sparkle/SPUBasicUpdateDriver.m` L69-114：

```objc
- (void)checkForUpdatesAtAppcastURL:(NSURL *)appcastURL withUserAgent:(NSString *)userAgent httpHeaders:(NSDictionary * _Nullable)httpHeaders inBackground:(BOOL)background
{
    if ([_host isRunningOnReadOnlyVolume]) {
        NSString *hostName = _host.name;
        id<SPUBasicUpdateDriverDelegate> delegate = _delegate;
#if SPARKLE_COPY_LOCALIZATIONS
        NSBundle *sparkleBundle = SUSparkleBundle();
#endif
        if ([_host isRunningTranslocated]) {
            [delegate basicDriverIsRequestingAbortUpdateWithError:[NSError errorWithDomain:SUSparkleErrorDomain code:SURunningTranslocated userInfo:@{ NSLocalizedRecoverySuggestionErrorKey: [NSString stringWithFormat:SULocalizedStringFromTableInBundle(@"Quit %1$@, move it into your Applications folder, relaunch it from there and try again.", SPARKLE_TABLE, sparkleBundle, nil), hostName], NSLocalizedDescriptionKey: [NSString stringWithFormat:SULocalizedStringFromTableInBundle(@"%1$@ can’t be updated if it’s running from the location it was downloaded to.", SPARKLE_TABLE, sparkleBundle, nil), hostName], }]];
        } else {
            [delegate basicDriverIsRequestingAbortUpdateWithError:[NSError errorWithDomain:SUSparkleErrorDomain code:SURunningFromDiskImageError userInfo:@{ NSLocalizedDescriptionKey: [NSString stringWithFormat:SULocalizedStringFromTableInBundle(@"%1$@ can’t be updated because it was opened from a read-only or a temporary location.", SPARKLE_TABLE, sparkleBundle, nil), hostName], NSLocalizedRecoverySuggestionErrorKey: [NSString stringWithFormat:SULocalizedStringFromTableInBundle(@"Use Finder to copy %1$@ to the Applications folder, relaunch it from there, and try again.", SPARKLE_TABLE, sparkleBundle, nil), hostName] }]];
        }
    } else {
        [_appcastDriver loadAppcastFromURL:appcastURL userAgent:userAgent httpHeaders:httpHeaders inBackground:background];
    }
}

- (void)notifyResumableUpdateItem:(SUAppcastItem *)updateItem secondaryUpdateItem:(SUAppcastItem * _Nullable)secondaryUpdateItem systemDomain:(NSNumber * _Nullable)systemDomain SPU_OBJC_DIRECT
{
    if (updateItem == nil) {
        [_delegate basicDriverIsRequestingAbortUpdateWithError:[NSError errorWithDomain:SUSparkleErrorDomain code:SUResumeAppcastError userInfo:@{ NSLocalizedDescriptionKey: SULocalizedStringFromTableInBundle(@"Failed to resume installing update.", SPARKLE_TABLE, SUSparkleBundle(), nil) }]];
    } else {
        // Kind of lying, but triggering the notification so drivers can know when to stop showing initial fetching progress
        [self notifyFinishLoadingAppcast];
        
        SUAppcastItem *nonNullUpdateItem = updateItem;
        [self notifyFoundValidUpdateWithAppcastItem:nonNullUpdateItem secondaryAppcastItem:secondaryUpdateItem systemDomain:systemDomain resuming:YES];
    }
}

- (void)resumeInstallingUpdate
{
    NSString *hostBundleIdentifier = _host.bundle.bundleIdentifier;
    assert(hostBundleIdentifier != nil);
    [SPUProbeInstallStatus probeInstallerUpdateItemForHostBundleIdentifier:hostBundleIdentifier completion:^(SPUInstallationInfo * _Nullable installationInfo) {
        dispatch_async(dispatch_get_main_queue(), ^{
            [self notifyResumableUpdateItem:installationInfo.appcastItem secondaryUpdateItem:nil systemDomain:@(installationInfo.systemDomain)];
        });
    }];
}

- (void)resumeUpdate:(id<SPUResumableUpdate>)resumableUpdate
{
    [self notifyResumableUpdateItem:resumableUpdate.updateItem secondaryUpdateItem:resumableUpdate.secondaryUpdateItem systemDomain:nil];
}
```

要点：

1. `checkForUpdatesAtAppcastURL:...`（L69）先检查宿主是否运行在只读卷上（L71）；若是，则区分“正在被 macOS App Translocation 转移到随机只读位置”与一般只读/临时位置，分别返回 `SURunningTranslocated` 或 `SURunningFromDiskImageError`，并附上“移到应用程序文件夹后重试”的恢复建议（L77-81）。
2. 只有可写位置才调用 `_appcastDriver loadAppcastFromURL:userAgent:httpHeaders:inBackground:`（L83）。
3. `resumeInstallingUpdate`（L100）通过 `SPUProbeInstallStatus probeInstallerUpdateItemForHostBundleIdentifier:` 取正在安装的更新项，再在回调中转为“发现可续装更新”的通知（带 systemDomain）；`resumeUpdate:`（L111）直接把已下载可续装项转为同样的通知。`notifyResumableUpdateItem:...`（L87）在没有更新项时报 `SUResumeAppcastError`，否则触发“加载完成”和“发现更新”通知并标记 `resuming:YES`。

### 1.2 发现更新的委托拦截与通知

原文件 `Sparkle/SPUBasicUpdateDriver.m` L143-175：

```objc
- (void)notifyFoundValidUpdateWithAppcastItem:(SUAppcastItem *)updateItem secondaryAppcastItem:(SUAppcastItem * _Nullable)secondaryUpdateItem systemDomain:(NSNumber * _Nullable)systemDomain resuming:(BOOL)resuming SPU_OBJC_DIRECT
{
    if (!_aborted) {
        id<SPUBasicUpdateDriverDelegate> delegate = _delegate;
        id <SPUUpdaterDelegate> updaterDelegate = _updaterDelegate;
        id updater = _updater;
        
        if (!resuming) {
            // Give the delegate a chance to bail
            
            NSError *shouldNotProceedError = nil;
            if ([updaterDelegate respondsToSelector:@selector(updater:shouldProceedWithUpdate:updateCheck:error:)] && ![updaterDelegate updater:updater shouldProceedWithUpdate:updateItem updateCheck:_updateCheck error:&shouldNotProceedError]) {
                [delegate basicDriverIsRequestingAbortUpdateWithError:shouldNotProceedError];
                return;
            }
        }
        
        [[NSNotificationCenter defaultCenter] postNotificationName:SUUpdaterDidFindValidUpdateNotification
                                                            object:updater
                                                          userInfo:@{ SUUpdaterAppcastItemNotificationKey: updateItem }];
        
        if ([updaterDelegate respondsToSelector:@selector((updater:didFindValidUpdate:))]) {
            [updaterDelegate updater:updater didFindValidUpdate:updateItem];
        }
        
        [delegate basicDriverDidFindUpdateWithAppcastItem:updateItem secondaryAppcastItem:secondaryUpdateItem systemDomain:systemDomain];
    }
}

- (void)didFindValidUpdateWithAppcastItem:(SUAppcastItem *)updateItem secondaryAppcastItem:(SUAppcastItem * _Nullable)secondaryAppcastItem
{
    [self notifyFoundValidUpdateWithAppcastItem:updateItem secondaryAppcastItem:secondaryAppcastItem systemDomain:nil resuming:NO];
}
```

要点：

1. `notifyFoundValidUpdateWithAppcastItem:...`（L143）只在未中止时执行：非续装场景先询问委托 `updater:shouldProceedWithUpdate:updateCheck:error:`，委托返回不继续则用其错误中止驱动（L150-158）。
2. 随后通过通知中心发出 `SUUpdaterDidFindValidUpdateNotification`（附带更新项），回调委托 `updater:didFindValidUpdate:`，最后交给驱动委托 `basicDriverDidFindUpdateWithAppcastItem:secondaryAppcastItem:systemDomain:`（L160-168）。`didFindValidUpdateWithAppcastItem:...`（L172）以 `systemDomain:nil`、`resuming:NO` 调用上述方法。

### 1.3 无更新原因分类与 userInfo

原文件 `Sparkle/SPUBasicUpdateDriver.m` L177-278：

```objc
- (void)didNotFindUpdateWithLatestAppcastItem:(nullable SUAppcastItem *)latestAppcastItem hostToLatestAppcastItemComparisonResult:(NSComparisonResult)hostToLatestAppcastItemComparisonResult background:(BOOL)background
{
    if (!_aborted) {
        NSString *localizedDescription;
        
#if SPARKLE_COPY_LOCALIZATIONS
        NSBundle *sparkleBundle = SUSparkleBundle();
#else
        NSBundle *sparkleBundle = nil;
#endif
        
        SPUNoUpdateFoundReason reason;
        if (latestAppcastItem != nil) {
            switch (hostToLatestAppcastItemComparisonResult) {
                case NSOrderedDescending:
                    // This means the user is a 'newer than latest' version. give a slight hint to the user instead of wrongly claiming this version is identical to the latest feed version.
                    localizedDescription = SULocalizedStringFromTableInBundle(@"You’re up to date!", SPARKLE_TABLE, sparkleBundle, "Status message shown when the user checks for updates but is already current or the feed doesn't contain any updates.");
                    
                    reason = SPUNoUpdateFoundReasonOnNewerThanLatestVersion;
                    break;
                case NSOrderedSame:
                    // No new update is available and we're on the latest
                    localizedDescription = SULocalizedStringFromTableInBundle(@"You’re up to date!", SPARKLE_TABLE, sparkleBundle, "Status message shown when the user checks for updates but is already current or the feed doesn't contain any updates.");
                    
                    reason = SPUNoUpdateFoundReasonOnLatestVersion;
                    break;
                case NSOrderedAscending:
                    // A new update is available but cannot be installed
                    // More detailed recovery suggestions are in SPUNoUpdateFoundRecoverySuggestion()
                    
                    if (!latestAppcastItem.arm64HardwareRequirementIsOK) {
                        localizedDescription = SULocalizedStringFromTableInBundle(@"Your Mac is too old", SPARKLE_TABLE, sparkleBundle, nil);
                        
                        reason = SPUNoUpdateFoundReasonHardwareDoesNotSupportARM64;
                    } else if (!latestAppcastItem.minimumOperatingSystemVersionIsOK) {
                        localizedDescription = SULocalizedStringFromTableInBundle(@"Your macOS version is too old", SPARKLE_TABLE, sparkleBundle, nil);
                        
                        reason = SPUNoUpdateFoundReasonSystemIsTooOld;
                    } else if (!latestAppcastItem.maximumOperatingSystemVersionIsOK) {
                        localizedDescription = SULocalizedStringFromTableInBundle(@"Your macOS version is too new", SPARKLE_TABLE, sparkleBundle, nil);
                        
                        reason = SPUNoUpdateFoundReasonSystemIsTooNew;
                    } else {
                        // We shouldn't realistically get here
                        localizedDescription = SULocalizedStringFromTableInBundle(@"You’re up to date!", SPARKLE_TABLE, sparkleBundle, "Status message shown when the user checks for updates but is already current or the feed doesn't contain any updates.");
                        
                        reason = SPUNoUpdateFoundReasonUnknown;
                    }
                    break;
            }
        } else {
            // When no updates are found in the appcast
            // We will need to assume the user is up to date if the feed doesn't have any applicable update items
            // There could be update items on channels the updater is not subscribed to for example. But we can't tell the user about them.
            // There could also only be update items available for other platforms or none at all.
            localizedDescription = SULocalizedStringFromTableInBundle(@"You’re up to date!", SPARKLE_TABLE, sparkleBundle, "Status message shown when the user checks for updates but is already current or the feed doesn't contain any updates.");
            
            reason = SPUNoUpdateFoundReasonOnLatestVersion;
        }
        
        // We use the standard version displayer here to construct a reason string,
        // but it's possible for the user driver to override this before displaying if they wish
        id<SUVersionDisplay> versionDisplayer = [SPUStandardVersionDisplay standardVersionDisplay];
        NSString *recoverySuggestion = SPUNoUpdateFoundRecoverySuggestion(reason, latestAppcastItem, _host, versionDisplayer, sparkleBundle);
        
        NSString *recoveryOption = SULocalizedStringFromTableInBundle(@"OK", SPARKLE_TABLE, sparkleBundle, nil);
        
        NSMutableDictionary *userInfo =
        [NSMutableDictionary dictionaryWithDictionary:@{
            NSLocalizedDescriptionKey: localizedDescription,
            NSLocalizedRecoverySuggestionErrorKey: recoverySuggestion,
            NSLocalizedRecoveryOptionsErrorKey: @[recoveryOption],
            SPUNoUpdateFoundReasonKey: @(reason),
            SPUNoUpdateFoundUserInitiatedKey: @(!background),
        }];
        
        if (latestAppcastItem != nil) {
            userInfo[SPULatestAppcastItemFoundKey] = latestAppcastItem;
        }
        
        NSError *notFoundError =
        [NSError
         errorWithDomain:SUSparkleErrorDomain
         code:SUNoUpdateError
         userInfo:[userInfo copy]];
        
        id <SPUUpdaterDelegate> updaterDelegate = _updaterDelegate;
        id updater = _updater;
        
        if (updater != nil) {
            if ([updaterDelegate respondsToSelector:@selector((updaterDidNotFindUpdate:error:))]) {
                [updaterDelegate updaterDidNotFindUpdate:updater error:notFoundError];
            } else if ([updaterDelegate respondsToSelector:@selector((updaterDidNotFindUpdate:))]) {
                [updaterDelegate updaterDidNotFindUpdate:updater];
            }
            
            [[NSNotificationCenter defaultCenter] postNotificationName:SUUpdaterDidNotFindUpdateNotification object:updater userInfo:userInfo];
        }
        
        [_delegate basicDriverIsRequestingAbortUpdateWithError:notFoundError];
    }
}
```

要点：

1. `didNotFindUpdateWithLatestAppcastItem:hostToLatestAppcastItemComparisonResult:background:`（L177）先根据宿主与最新条目版本比较结果判断原因：宿主版本更高时为 `OnNewerThanLatestVersion`；相等时为 `OnLatestVersion`（L188-202）。
2. 宿主版本较低但最新条目无法安装时（L203-226），依次检查 ARM64 硬件要求不满足（`HardwareDoesNotSupportARM64`，文案“Mac 太旧”）、最小系统版本不满足（`SystemIsTooOld`）和最大系统版本不满足（`SystemIsTooNew`），其他情况归为未知原因；没有任何最新条目（`latestAppcastItem == nil`）时按“已是最新”处理（L227-235）。
3. 使用 `SPUStandardVersionDisplay` 构造恢复建议，把本地化描述、恢复建议、恢复选项、“无更新原因”枚举、是否用户主动检查标志以及（若存在）最新条目放入 `SUNoUpdateError` 的 userInfo（L237-261）。随后调用委托 `updaterDidNotFindUpdate:error:` 或旧版 `updaterDidNotFindUpdate:`，发出 `SUUpdaterDidNotFindUpdateNotification`，并中止驱动（L263-276）。
4. `abortUpdateAndShowNextUpdateImmediately:resumableUpdate:error:`（L280-290）置 `_aborted = YES`，等待 `_appcastDriver cleanup:` 完成后调用一次性的完成块（`shouldShowUpdateImmediately`、可续装项、错误），随后清空完成块。

## 2. 核心驱动：下载、解压、回退与安装收尾

### 2.1 装载与续装分派

原文件 `Sparkle/SPUCoreBasedUpdateDriver.m` L82-140：

```objc
- (void)checkForUpdatesAtAppcastURL:(NSURL *)appcastURL withUserAgent:(NSString *)userAgent httpHeaders:(NSDictionary * _Nullable)httpHeaders inBackground:(BOOL)background requiresSilentInstall:(BOOL)silentInstall
{
    _userAgent = [userAgent copy];
    _httpHeaders = httpHeaders;
    _silentInstall = silentInstall;
    
    [_basicDriver checkForUpdatesAtAppcastURL:appcastURL withUserAgent:userAgent httpHeaders:httpHeaders inBackground:background];
}

- (void)resumeInstallingUpdate
{
    _resumingInstallingUpdate = YES;
    _silentInstall = NO;
    
    [_basicDriver resumeInstallingUpdate];
}

- (void)resumeUpdate:(id<SPUResumableUpdate>)resumableUpdate
{
    _resumableUpdate = resumableUpdate;
    _silentInstall = NO;
    
    [_basicDriver resumeUpdate:resumableUpdate];
}

- (void)basicDriverDidFinishLoadingAppcast
{
    id<SPUCoreBasedUpdateDriverDelegate> delegate = _delegate;
    if ([delegate respondsToSelector:@selector(basicDriverDidFinishLoadingAppcast)]) {
        [delegate basicDriverDidFinishLoadingAppcast];
    }
}

- (void)basicDriverDidFindUpdateWithAppcastItem:(SUAppcastItem *)updateItem secondaryAppcastItem:(SUAppcastItem * _Nullable)secondaryUpdateItem systemDomain:(NSNumber * _Nullable)systemDomain
{
    _updateItem = updateItem;
    _secondaryUpdateItem = secondaryUpdateItem;
    
    if (_resumingInstallingUpdate) {
        assert(systemDomain != nil);
        [_installerDriver resumeInstallingUpdateWithUpdateItem:updateItem systemDomain:systemDomain.boolValue];
    }
    
    [_delegate basicDriverDidFindUpdateWithAppcastItem:updateItem secondaryAppcastItem:secondaryUpdateItem];
}

- (void)downloadUpdateFromAppcastItem:(SUAppcastItem *)updateItem secondaryAppcastItem:(SUAppcastItem * _Nullable)secondaryUpdateItem inBackground:(BOOL)background SPU_OBJC_DIRECT
{
    _downloadDriver = [[SPUDownloadDriver alloc] initWithUpdateItem:updateItem secondaryUpdateItem:secondaryUpdateItem host:_host userAgent:_userAgent httpHeaders:_httpHeaders inBackground:background delegate:self];
    
    id updater = _updater;
    id<SPUUpdaterDelegate> updaterDelegate = _updaterDelegate;
    
    if (updater != nil && [updaterDelegate respondsToSelector:@selector((updater:willDownloadUpdate:withRequest:))]) {
        [updaterDelegate updater:updater willDownloadUpdate:updateItem withRequest:_downloadDriver.request];
    }
    
    [_downloadDriver downloadFile];
}
```

要点：

1. `checkForUpdatesAtAppcastURL:...requiresSilentInstall:`（L82）保存 User-Agent、HTTP 头与静默安装标志，然后委托给内部 `_basicDriver`（L84-88）。`resumeInstallingUpdate`（L91）置“正在恢复安装”并调用基础驱动的对应方法；`resumeUpdate:`（L99）保存可续装项并委托基础驱动。
2. `basicDriverDidFindUpdateWithAppcastItem:...systemDomain:`（L115）保存主/备选更新项；若正在恢复安装且带 `systemDomain`，调用安装驱动的 `resumeInstallingUpdateWithUpdateItem:systemDomain:`（L120-123），再向外层驱动委托转发发现事件（L125）。
3. `downloadUpdateFromAppcastItem:secondaryAppcastItem:inBackground:`（L128）创建新的 `SPUDownloadDriver`（携带主/备选项与前文保存的请求参数），通知委托 `updater:willDownloadUpdate:withRequest:`（如有），再调用 `downloadFile`（L130-139）。

### 2.2 下载完成、增量失败回退与可续装项维护

原文件 `Sparkle/SPUCoreBasedUpdateDriver.m` L166-262：

```objc
- (void)downloadDriverDidDownloadUpdate:(SPUDownloadedUpdate *)downloadedUpdate
{
    // Use a new update group for our next downloaded update
    // We could restrict this to when the appcast was downloaded in the background,
    // but it shouldn't matter.
    if (downloadedUpdate.updateItem.phasedRolloutInterval != nil) {
        [SUPhasedUpdateGroupInfo setNewUpdateGroupIdentifierForHost:_host];
    }
    
    id updater = _updater;
    id<SPUUpdaterDelegate> updaterDelegate = _updaterDelegate;
    
    if (updater != nil && [updaterDelegate respondsToSelector:@selector(updater:didDownloadUpdate:)]) {
        [updaterDelegate updater:updater didDownloadUpdate:_updateItem];
    }
    
    _resumableUpdate = downloadedUpdate;
    [self extractUpdate:downloadedUpdate];
}

- (void)deferInformationalUpdate:(SUAppcastItem *)updateItem secondaryUpdate:(SUAppcastItem * _Nullable)secondaryUpdateItem
{
    _resumableUpdate = [[SPUInformationalUpdate alloc] initWithAppcastItem:updateItem secondaryAppcastItem:secondaryUpdateItem];
}

- (void)extractDownloadedUpdate
{
    id<SPUResumableUpdate> resumableUpdate = _resumableUpdate;
    assert(resumableUpdate != nil && [resumableUpdate isKindOfClass:[SPUDownloadedUpdate class]]);
    [self extractUpdate:(SPUDownloadedUpdate *)resumableUpdate];
}

- (void)clearDownloadedUpdate
{
    id<NSObject> downloadedUpdateObject = (_resumableUpdate != nil) ? _resumableUpdate : _downloadedUpdateForRemoval;

    if (downloadedUpdateObject == nil) {
        SULog(SULogLevelError, @"Warning: clearDownloadedUpdate called but no downloaded update is tracked");
        return;
    }

    if ([downloadedUpdateObject isKindOfClass:[SPUDownloadedUpdate class]]) {
        if (_downloadDriver == nil) {
            _downloadDriver = [[SPUDownloadDriver alloc] initWithHost:_host];
        }
        
        SPUDownloadedUpdate *downloadedUpdate = (SPUDownloadedUpdate *)downloadedUpdateObject;
        [_downloadDriver removeDownloadedUpdate:downloadedUpdate];
    }
    
    // Clear any type of resumable update
    _resumableUpdate = nil;
}

- (void)extractUpdate:(SPUDownloadedUpdate *)downloadedUpdate SPU_OBJC_DIRECT
{
    id updater = _updater;
    id<SPUUpdaterDelegate> updaterDelegate = _updaterDelegate;
    
    if (updater != nil && [updaterDelegate respondsToSelector:@selector(updater:willExtractUpdate:)]) {
        [updaterDelegate updater:updater willExtractUpdate:_updateItem];
    }
    
    // Now we have to extract the downloaded archive.
    id<SPUCoreBasedUpdateDriverDelegate> delegate = _delegate;
    if ([delegate respondsToSelector:@selector(coreDriverDidStartExtractingUpdate)]) {
        [delegate coreDriverDidStartExtractingUpdate];
    }
    
    [_installerDriver extractDownloadedUpdate:downloadedUpdate silently:_silentInstall completion:^(NSError * _Nullable error) {
        if (error != nil) {
            if (error.code != SUInstallationAuthorizeLaterError) {
                [self clearDownloadedUpdate];
            }
            
            [self->_delegate coreDriverIsRequestingAbortUpdateWithError:error];
        } else {
            // If the installer started properly, we can't use the downloaded update archive anymore
            // Especially if the installer fails later and we try resuming the update with a missing archive file
            // We must clear the download after the installer begins using it however (in -installerDidStartInstalling)
            self->_downloadedUpdateForRemoval = downloadedUpdate;
            self->_resumableUpdate = nil;
            
            if (updater != nil && [updaterDelegate respondsToSelector:@selector(updater:didExtractUpdate:)]) {
                [updaterDelegate updater:updater didExtractUpdate:self->_updateItem];
            }
        }
    }];
}

- (void)downloadDriverDidFailToDownloadFileWithError:(NSError *)error
{
    if ([_updateItem isDeltaUpdate]) {
        SULog(SULogLevelError, @"Failed to download delta update. Falling back to regular update...");
        SULogError(error);
        
        [self fallBackAndDownloadRegularUpdate];
```

要点：

1. `downloadDriverDidDownloadUpdate:`（L166）若更新项带 `phasedRolloutInterval`，先为宿主生成新的分阶段更新组标识（L171-173）；通知委托 `updater:didDownloadUpdate:` 后把下载项存为 `_resumableUpdate` 并立即进入 `extractUpdate:`（L175-184）。
2. `extractUpdate:`（L220）通知委托 `willExtractUpdate:` 与驱动委托“开始解压”，然后调用 `_installerDriver extractDownloadedUpdate:silently:completion:`（L235）。失败且错误不是“稍后授权”时清理已下载更新（删除缓存目录），并中止更新（L236-241）；成功时把下载项转入 `_downloadedUpdateForRemoval` 并清空 `_resumableUpdate`（L243-251），通知委托 `didExtractUpdate:`（L249-251）。
3. `downloadDriverDidFailToDownloadFileWithError:`（L256）在更新项为增量包时记录错误并调用 `fallBackAndDownloadRegularUpdate`（L258-262）；该错误路径的具体后续在 L263 起，`clearDownloadedUpdate`（L198）则根据当前持有项是 `SPUDownloadedUpdate` 时用下载驱动按 token 删除下载目录（L207-214）。

### 2.3 安装收尾响应与用户选择

原文件 `Sparkle/SPUCoreBasedUpdateDriver.m` L302-320：

```objc
- (void)installerDidFinishPreparationAndWillInstallImmediately:(BOOL)willInstallImmediately
{
    [_delegate installerDidFinishPreparationAndWillInstallImmediately:willInstallImmediately];
}

- (void)finishInstallationWithResponse:(SPUUserUpdateChoice)response displayingUserInterface:(BOOL)displayingUserInterface
{
    switch (response) {
        case SPUUserUpdateChoiceDismiss:
            [_delegate coreDriverIsRequestingAbortUpdateWithError:nil];
            break;
        case SPUUserUpdateChoiceSkip:
            [_installerDriver cancelUpdate];
            break;
        case SPUUserUpdateChoiceInstall:
            [_installerDriver installWithToolAndRelaunch:YES displayingUserInterface:displayingUserInterface];
            break;
    }
}
```

要点：

1. `installerDidFinishPreparationAndWillInstallImmediately:`（L302）把“安装准备完成、是否立即安装”的布尔值继续向外层驱动委托转发（L304）。
2. `finishInstallationWithResponse:displayingUserInterface:`（L307）把用户选择映射为三种动作：`Dismiss` 以无错误中止驱动；`Skip` 调用安装驱动 `cancelUpdate`；`Install` 调用 `installWithToolAndRelaunch:YES displayingUserInterface:`（L309-319）。

### 2.4 回退普通更新与中止清理

原文件 `Sparkle/SPUCoreBasedUpdateDriver.m` L362-400：

```objc
- (void)fallBackAndDownloadRegularUpdate SPU_OBJC_DIRECT
{
    SUAppcastItem *secondaryUpdateItem = _secondaryUpdateItem;
    assert(secondaryUpdateItem != nil);
    
    BOOL backgroundDownload = _downloadDriver.inBackground;
    
    // Fall back to the non-delta update. Note that we don't want to trigger another update was found event.
    _updateItem = secondaryUpdateItem;
    _secondaryUpdateItem = nil;
    
    [self downloadUpdateFromAppcastItem:secondaryUpdateItem secondaryAppcastItem:nil inBackground:backgroundDownload];
}

- (void)installerDidFailToApplyDeltaUpdate
{
    [self clearDownloadedUpdate];
    
    [self fallBackAndDownloadRegularUpdate];
}

- (void)abortUpdateAndShowNextUpdateImmediately:(BOOL)shouldShowUpdateImmediately error:(nullable NSError *)error
{
    [_installerDriver abortInstall];
    
    void (^basicDriverAbort)(void) = ^{
        id<SPUResumableUpdate> resumableUpdate = (error == nil || error.code == SUInstallationAuthorizeLaterError) ? self->_resumableUpdate : nil;
        
        [self->_basicDriver abortUpdateAndShowNextUpdateImmediately:shouldShowUpdateImmediately resumableUpdate:resumableUpdate error:error];
    };
    
    if (_downloadDriver != nil) {
        [_downloadDriver cleanup:^{
            basicDriverAbort();
        }];
    } else {
        basicDriverAbort();
    }
}
```

要点：

1. `fallBackAndDownloadRegularUpdate`（L362）要求存在备选普通项（L364-365），保留原下载驱动是否后台的标记，把当前更新项切换为备选普通项并清空备选项，然后以相同后台属性重新下载（L367-373）。注释强调此时不再触发一次“发现更新”事件。
2. `installerDidFailToApplyDeltaUpdate`（L376）先清空已下载更新，再回退到普通更新（L378-380）。
3. `abortUpdateAndShowNextUpdateImmediately:error:`（L383）先通知安装驱动 `abortInstall`，构造继续调用基础驱动中止流程的块（仅当无错误或“稍后授权”时保留可续装项，L387-391）；若存在下载驱动，先清理下载器再执行该块（L393-399）。

## 3. 各场景驱动包装

### 3.1 自动更新驱动：需用户注意的判定

原文件 `Sparkle/SPUAutomaticUpdateDriver.m` L82-153：

```objc
static BOOL SPUUpdateRequiresUserAttentionBeforeDownloading(SUAppcastItem *updateItem)
{
    return (updateItem.isInformationOnlyUpdate || updateItem.majorUpgrade || updateItem.signingValidationStatus == SPUAppcastSigningValidationStatusFailed);
}

- (void)basicDriverDidFindUpdateWithAppcastItem:(SUAppcastItem *)updateItem secondaryAppcastItem:(SUAppcastItem * _Nullable)secondaryUpdateItem
{
    _updateItem = updateItem;
    
    if (SPUUpdateRequiresUserAttentionBeforeDownloading(updateItem)) {
        [_coreDriver deferInformationalUpdate:updateItem secondaryUpdate:secondaryUpdateItem];
        [self abortUpdate];
    } else {
        [_coreDriver downloadUpdateFromAppcastItem:updateItem secondaryAppcastItem:secondaryUpdateItem inBackground:YES];
    }
}

- (BOOL)showingUpdate
{
    return NO;
}

- (void)installerDidFinishPreparationAndWillInstallImmediately:(BOOL)willInstallImmediately
{
    _installerDidFinishPreparation = YES;
    
    if (!willInstallImmediately) {
        BOOL installationHandledByDelegate = NO;
        id<SPUUpdaterDelegate> updaterDelegate = _updaterDelegate;
        if ([updaterDelegate respondsToSelector:@selector(updater:willInstallUpdateOnQuit:immediateInstallationBlock:)]) {
            __weak __typeof__(self) weakSelf = self;
            installationHandledByDelegate = [updaterDelegate updater:_updater willInstallUpdateOnQuit:_updateItem immediateInstallationBlock:^{
                dispatch_async(dispatch_get_main_queue(), ^{
                    __typeof__(self) strongSelf = weakSelf;
                    if (strongSelf != nil) {
                        [strongSelf->_coreDriver finishInstallationWithResponse:SPUUserUpdateChoiceInstall displayingUserInterface:NO];
                    }
                });
            }];
        }
        
        if (!installationHandledByDelegate) {
            // We are done and can safely abort now
            // The installer tool will keep the installation alive
            [self abortUpdate];
        }
    }
}

- (void)basicDriverIsRequestingAbortUpdateWithError:(NSError *)error
{
    [self abortUpdateWithError:error];
}

- (void)coreDriverIsRequestingAbortUpdateWithError:(NSError *)error
{
    [self abortUpdateWithError:error];
}

- (void)abortUpdate
{
    [self abortUpdateWithError:nil];
}

- (void)abortUpdateWithError:(NSError *)error
{
    // It should not be necessary to include properties from SPUUpdateRequiresUserAttentionBeforeDownloading() because _installerDidFinishPreparation should be NO in those cases,
    // but we'll include the check anyway
    BOOL showNextUpdateImmediately = (error == nil || error.code == SUInstallationAuthorizeLaterError) && (!_installerDidFinishPreparation || _updateItem.criticalUpdate || SPUUpdateRequiresUserAttentionBeforeDownloading(_updateItem));
    
    [_coreDriver abortUpdateAndShowNextUpdateImmediately:showNextUpdateImmediately error:error];
}
```

要点：

1. `SPUUpdateRequiresUserAttentionBeforeDownloading`（L82）在更新项为纯信息更新、主要升级，或 Feed 签名状态为 `Failed` 时返回真（L84）。`basicDriverDidFindUpdate...`（L87）遇到需要用户注意的更新时，把更新存为“信息更新延后项”并立即中止，否则在后台开始下载（L91-96）。
2. `installerDidFinishPreparationAndWillInstallImmediately:`（L104）记录安装准备完成；若不是立即安装（目标应用尚未退出），默认尝试询问委托 `updater:willInstallUpdateOnQuit:immediateInstallationBlock:`（L108-121）：委托返回已处理时，为其提供“立即安装”的回调块，执行用户选择 `Install`；委托未处理则直接中止更新，让安装器工具继续等待应用退出（L123-127）。
3. `abortUpdateWithError:`（L146）决定是否“中止后立即显示下一次更新”：仅当无错误或“稍后授权”，且安装尚未准备完成或更新是 critical 或需要用户注意时为真（L148-152）；随后调用核心驱动的中止方法。

### 3.2 定时驱动与探测驱动

原文件 `Sparkle/SPUScheduledUpdateDriver.m` L31-58：

```objc
- (instancetype)initWithHost:(SUHost *)host applicationBundle:(NSBundle *)applicationBundle updater:(id)updater userDriver:(id <SPUUserDriver>)userDriver updaterDelegate:(nullable id <SPUUpdaterDelegate>)updaterDelegate
{
    self = [super init];
    if (self != nil) {
        _uiDriver = [[SPUUIBasedUpdateDriver alloc] initWithHost:host applicationBundle:applicationBundle updater:updater userDriver:userDriver userInitiated:NO updaterDelegate:updaterDelegate delegate:self];
    }
    return self;
}

- (void)setCompletionHandler:(SPUUpdateDriverCompletion)completionBlock
{
    [_uiDriver setCompletionHandler:completionBlock];
}

- (void)setUpdateShownHandler:(void (^)(void))handler
{
    _updateDidShowHandler = [handler copy];
}

- (void)setUpdateWillInstallHandler:(void (^)(void))updateWillInstallHandler
{
    [_uiDriver setUpdateWillInstallHandler:updateWillInstallHandler];
}

- (void)checkForUpdatesAtAppcastURL:(NSURL *)appcastURL withUserAgent:(NSString *)userAgent httpHeaders:(NSDictionary * _Nullable)httpHeaders
{
    [_uiDriver checkForUpdatesAtAppcastURL:appcastURL withUserAgent:userAgent httpHeaders:httpHeaders inBackground:YES];
}
```

原文件 `Sparkle/SPUScheduledUpdateDriver.m` L100-109：

```objc
{
    [self abortUpdateWithError:nil];
}

- (void)abortUpdateWithError:(nullable NSError *)error
{
    [_uiDriver abortUpdateWithError:error showErrorToUser:_showedUpdate];
}

@end
```

要点：

1. `SPUScheduledUpdateDriver` 内部持有一个 `SPUUIBasedUpdateDriver`，初始化时以 `userInitiated:NO`、委托为自身构造（L31-37）；完成块与“即将安装”处理块均转发给 UI 驱动，显示处理块单独保存（L40-53）；检查更新时以 `inBackground:YES` 调用 UI 驱动（L55-57）。
2. `abortUpdateWithError:`（L104）调用 UI 驱动的 `abortUpdateWithError:showErrorToUser:`，是否向用户显示错误取决于 `_showedUpdate`（是否已经向用户展示过更新），避免后台定时检查打扰用户。
3. `SPUProbingUpdateDriver`（L47-68）的检查同样以 `inBackground:YES` 调用基础驱动（L49）；一旦 `basicDriverDidFindUpdate...` 被调用就立即中止更新（L64-67），仅用于“探测是否有更新”，不进入下载与安装。

### 3.3 用户主动检查驱动

原文件 `Sparkle/SPUUserInitiatedUpdateDriver.m` L60-76：

```objc
{
    _showingUserInitiatedProgress = YES;
    
    if (_updateDidShowHandler != nil) {
        _updateDidShowHandler();
        _updateDidShowHandler = nil;
    }
    
    [_userDriver showUserInitiatedUpdateCheckWithCancellation:^{
        dispatch_async(dispatch_get_main_queue(), ^{
            if (self->_showingUserInitiatedProgress) {
                [self abortUpdate];
            }
        });
    }];
    
    [_uiDriver checkForUpdatesAtAppcastURL:appcastURL withUserAgent:userAgent httpHeaders:httpHeaders inBackground:NO];
```

原文件 `Sparkle/SPUUserInitiatedUpdateDriver.m` L134-147：

```objc
- (void)abortUpdateWithError:(nullable NSError *)error
{
    if (_showingUserInitiatedProgress) {
#pragma clang diagnostic push
#pragma clang diagnostic ignored "-Wdeprecated-declarations"
        if ([_userDriver respondsToSelector:@selector(dismissUserInitiatedUpdateCheck)]) {
            [_userDriver dismissUserInitiatedUpdateCheck];
        }
#pragma clang diagnostic pop
        _showingUserInitiatedProgress = NO;
    }
    _aborted = YES;
    [_uiDriver abortUpdateWithError:error showErrorToUser:YES];
}
```

要点：

1. 用户主动检查开始时（L60 起）置 `_showingUserInitiatedProgress = YES`，若有显示回调则执行并清空；随后调用用户驱动 `showUserInitiatedUpdateCheckWithCancellation:` 显示检查进度并提供取消回调（取消时若仍在检查进度中则中止），再以 `inBackground:NO` 调用 UI 驱动检查（L68-76）。
2. `abortUpdateWithError:`（L134）若仍在显示检查进度，尝试调用已弃用的 `dismissUserInitiatedUpdateCheck` 关闭进度，置中止标志并调用 UI 驱动的 `abortUpdateWithError:showErrorToUser:YES`（L136-146），因此用户主动检查的错误会展示给用户。

## 4. 安装驱动：XPC 连接、消息状态机与启动

### 4.1 连接建立与失效处理

原文件 `Sparkle/SPUInstallerDriver.m` L151-225：

```objc
- (void)setUpConnection SPU_OBJC_DIRECT
{
    if (_installerConnection != nil) {
        return;
    }
    
    NSString *hostBundleIdentifier = _host.bundle.bundleIdentifier;
    assert(hostBundleIdentifier != nil);
    
    BOOL usingInstallerService;
#if INSTALLER_CONNECTION_XPC_SERVICE_EMBEDDED
    if (SPUXPCServiceIsEnabled(SUEnableInstallerConnectionServiceKey)) {
        _installerConnection = [[SUXPCInstallerConnection alloc] initWithDelegate:self];
        usingInstallerService = YES;
    } else
#endif
    {
        _installerConnection = [[SUInstallerConnection alloc] initWithDelegate:self remote:NO];
        usingInstallerService = NO;
    }
    
    __weak __typeof__(self) weakSelf = self;
    [_installerConnection setInvalidationHandler:^{
        dispatch_async(dispatch_get_main_queue(), ^{
            __typeof__(self) strongSelf = weakSelf;
            if (strongSelf != nil && strongSelf->_installerConnection != nil && !strongSelf->_aborted) {
                NSString *impactedTools = usingInstallerService ? (@SPARKLE_RELAUNCH_TOOL_NAME" and "@INSTALLER_LAUNCHER_NAME) : @SPARKLE_RELAUNCH_TOOL_NAME;
                
                NSString *additionalFailureReason;
                {
                    NSString *executableFailureReason;
                    if (!SPUHelperHasExecutablePermission(@SPARKLE_RELAUNCH_TOOL_NAME, &executableFailureReason) || !SPUHelperHasExecutablePermission(@SPARKLE_INSTALLER_PROGRESS_TOOL_NAME@".app/Contents/MacOS/"@SPARKLE_INSTALLER_PROGRESS_TOOL_NAME, &executableFailureReason)) {
                        additionalFailureReason = executableFailureReason;
                    } else {
                        additionalFailureReason = [NSString stringWithFormat:@"If your application is sandboxed, please ensure Installer Connection & Status entitlements are correctly set up: https://sparkle-project.org/documentation/sandboxing/ . Otherwise if %@ %@ not adhoc signed, your app must be signed with a matching team ID", impactedTools, (usingInstallerService ? @"are" : @"is")];
                    }
                }
                
                NSDictionary *genericUserInfo = @{
                    NSLocalizedDescriptionKey: SULocalizedStringFromTableInBundle(@"An error occurred while running the updater. Please try again later.", SPARKLE_TABLE, SUSparkleBundle(), nil),
                    NSLocalizedFailureReasonErrorKey:[NSString stringWithFormat:@"The remote port connection was invalidated from the updater. %@. For additional details, check Console logs for %@", additionalFailureReason, impactedTools]
                };
                
                [strongSelf _reportInstallerError:strongSelf->_installerError genericErrorCode:SUInstallationError genericUserInfo:genericUserInfo];
            }
        });
    }];
    
    NSString *serviceName = SPUInstallerServiceNameForBundleIdentifier(hostBundleIdentifier);
    NSString *installationType = _updateItem.installationType;
    assert(installationType != nil);
    
    [_installerConnection setServiceName:serviceName systemDomain:_systemDomain];
}

// This can be called multiple times (eg: if a delta update fails, this may be called again with a regular update item)
- (void)extractDownloadedUpdate:(SPUDownloadedUpdate *)downloadedUpdate silently:(BOOL)silently completion:(void (^)(NSError * _Nullable))completionHandler
{
    _updateItem = downloadedUpdate.updateItem;
    _updateURLBookmarkData = downloadedUpdate.downloadBookmarkData;
    
    _currentStage = SPUInstallerNotStarted;
    
    if (_installerConnection == nil) {
        [self launchAutoUpdateSilently:silently completion:completionHandler];
    } else {
        // The Install tool is already alive; just send out installation input data again
        [self sendInstallationData];
        completionHandler(nil);
    }
}

- (void)resumeInstallingUpdateWithUpdateItem:(SUAppcastItem *)updateItem systemDomain:(BOOL)systemDomain
{
    _updateItem = updateItem;
```

要点：

1. `setUpConnection`（L151）若已有连接直接返回；启用安装连接 XPC 服务时创建 `SUXPCInstallerConnection`，否则创建进程内 `SUInstallerConnection remote:NO`（L160-170）。
2. 连接失效回调在主队列执行：若连接仍存在且未整体中止，先检查重启动工具与进度工具是否具备可执行权限，按部署方式提示沙盒授权或代码签名 team ID 要求，最后以通用错误码 `SUInstallationError` 报告安装错误（L173-197）。随后设置服务名与是否系统域（L199-203）。
3. `extractDownloadedUpdate:silently:completion:`（L207）保存更新项与下载书签，重置当前阶段；尚无连接时通过 `launchAutoUpdateSilently:completion:` 启动安装器（成功后会自动建立连接并发送安装数据），已有连接时直接重发安装输入数据并立即回调成功（L209-220）。

### 4.2 安装输入数据与首次消息超时

原文件 `Sparkle/SPUInstallerDriver.m` L240-320：

```objc
        if (relaunchPath != nil) {
            pathToRelaunch = relaunchPath;
        }
    }
#endif

    NSString *decryptionPassword = nil;
    if (updater != nil && [updaterDelegate respondsToSelector:@selector(decryptionPasswordForUpdater:)]) {
        decryptionPassword = [updaterDelegate decryptionPasswordForUpdater:updater];
    }
    
    id<SPUInstallerDriverDelegate> delegate = _delegate;
    
    SPUInstallationInputData *installationData = [[SPUInstallationInputData alloc] initWithRelaunchPath:pathToRelaunch hostBundlePath:_host.bundlePath updateURLBookmarkData:_updateURLBookmarkData installationType:_updateItem.installationType signatures:_updateItem.signatures decryptionPassword:decryptionPassword expectedVersion:_updateItem.versionString expectedContentLength:_updateItem.contentLength];
    
    NSData *archivedData = SPUArchiveRootObjectSecurely(installationData);
    if (archivedData == nil) {
        [delegate installerIsRequestingAbortInstallWithError:[NSError errorWithDomain:SUSparkleErrorDomain code:SUInstallationError userInfo:@{ NSLocalizedDescriptionKey:@"An error occurred while encoding the installer parameters. Please try again later." }]];
        return;
    }
    
    [_installerConnection handleMessageWithIdentifier:SPUInstallationData data:archivedData];
    
    _currentStage = SPUInstallerNotStarted;
    
    // If the number of extractions attempts stays the same, then we've waited too long and should abort the installation
    // The extraction attempts is incremented when we receive an extraction should start message from the installer
    // This also handles the case when a delta extraction fails and tries to re-try another extraction attempt later
    // We will also want to make sure current stage is still SUInstallerNotStarted because it may not be due to resumability
    NSUInteger currentExtractionAttempts = _extractionAttempts;
    __weak __typeof__(self) weakSelf = self;
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW, (int64_t)(FIRST_INSTALLER_MESSAGE_TIMEOUT * NSEC_PER_SEC)), dispatch_get_main_queue(), ^{
        __typeof__(self) strongSelf = weakSelf;
        if (strongSelf != nil && strongSelf->_currentStage == SPUInstallerNotStarted && currentExtractionAttempts == strongSelf->_extractionAttempts) {
            SULog(SULogLevelError, @"Timeout: Installer never started archive extraction");
            [strongSelf->_delegate installerIsRequestingAbortInstallWithError:[NSError errorWithDomain:SUSparkleErrorDomain code:SUInstallationError userInfo:@{ NSLocalizedDescriptionKey:SULocalizedStringFromTableInBundle(@"An error occurred while starting the installer. Please try again later.", SPARKLE_TABLE, SUSparkleBundle(), nil) }]];
        }
    });
}

- (void)handleMessageWithIdentifier:(int32_t)identifier data:(NSData *)data
{
    dispatch_async(dispatch_get_main_queue(), ^{
        [self _handleMessageWithIdentifier:identifier data:data];
    });
}

- (void)_handleMessageWithIdentifier:(int32_t)identifier data:(NSData *)data SPU_OBJC_DIRECT
{
    if (!SPUInstallerMessageTypeIsLegal(_currentStage, (SPUInstallerMessageType)identifier)) {
        SULog(SULogLevelError, @"Error: received out of order message with current stage: %d, requested stage: %d", _currentStage, identifier);
        return;
    }
    
    id<SPUInstallerDriverDelegate> delegate = _delegate;
    
    if (identifier == SPUExtractionStarted) {
        _extractionAttempts++;
        _currentStage = (SPUInstallerMessageType)identifier;
        [delegate installerDidStartExtracting];
    } else if (identifier == SPUExtractedArchiveWithProgress) {
        if (data.length == sizeof(double) && sizeof(double) == sizeof(uint64_t)) {
            uint64_t progressValue = CFSwapInt64LittleToHost(*(const uint64_t *)data.bytes);
            double progress = *(double *)&progressValue;
            [delegate installerDidExtractUpdateWithProgress:progress];
            _currentStage = (SPUInstallerMessageType)identifier;
        }
    } else if (identifier == SPUArchiveExtractionFailed) {
        // If this is a delta update, there must be a regular update we can fall back to
        if ([_updateItem isDeltaUpdate]) {
            [delegate installerDidFailToApplyDeltaUpdate];
        } else {
            // Don't have to store current stage because we're going to abort
            NSDictionary *genericUserInfo = @{ NSLocalizedDescriptionKey:SULocalizedStringFromTableInBundle(@"An error occurred while extracting the archive. Please try again later.", SPARKLE_TABLE, SUSparkleBundle(), nil) };
            
            NSError *unarchivedError = (NSError *)SPUUnarchiveRootObjectSecurely(data, [NSError class]);
            [self _reportInstallerError:unarchivedError genericErrorCode:SUUnarchivingError genericUserInfo:genericUserInfo];
        }
    } else if (identifier == SPUValidationStarted) {
        _currentStage = (SPUInstallerMessageType)identifier;
    } else if (identifier == SPUInstallationStartedStage1) {
```

要点：

1. 在 `sendInstallationData`（L240 起）中确定重启路径（外部更新场景可来自委托提供），从委托 `decryptionPasswordForUpdater:` 读取可选解密密码（L246-249）；随后构造 `SPUInstallationInputData`，字段包括重启路径、宿主 bundle 路径、下载 URL 书签、安装类型、签名对象、解密密码、期望版本与期望内容长度（L253），并用 `SPUArchiveRootObjectSecurely` 安全归档后通过连接发送 `SPUInstallationData`（L255-261）。
2. 发送后把阶段重置为未开始，并安排首次安装器消息超时：以当前抽取尝试次数为快照，经过 `FIRST_INSTALLER_MESSAGE_TIMEOUT` 后若阶段仍未变化且抽取尝试未增加，则报“安装器未启动解压”错误（L263-277）。
3. `_handleMessageWithIdentifier:data:`（L287）首先用 `SPUInstallerMessageTypeIsLegal` 校验消息与当前阶段的合法性，乱序消息只记日志并忽略（L289-292）；收到 `SPUExtractionStarted` 时递增尝试次数并记录阶段、通知委托开始解压（L296-299）；收到进度消息时校验数据长度并把小端 64 位值解释为 double 进度（L300-306）。
4. `SPUArchiveExtractionFailed`（L307）对增量更新转为回调 `installerDidFailToApplyDeltaUpdate` 触发普通包回退；否则安全解除归档得到底层错误并用通用错误码 `SUUnarchivingError` 报告（L307-317）。`SPUValidationStarted` 与 `SPUInstallationStartedStage1` 只更新阶段（L318-321）。

### 4.3 第二阶段、第三阶段与连接关闭

原文件 `Sparkle/SPUInstallerDriver.m` L320-376：

```objc
    } else if (identifier == SPUInstallationStartedStage1) {
        _currentStage = (SPUInstallerMessageType)identifier;
    } else if (identifier == SPUInstallationFinishedStage1) {
        _currentStage = (SPUInstallerMessageType)identifier;
        
        // Let the installer keep a copy of the appcast item data
        // We may want to ask for it later (note the updater can relaunch without the app necessarily having relaunched)
        NSData *updateItemData = SPUArchiveRootObjectSecurely(_updateItem);
        
        if (updateItemData != nil) {
            [_installerConnection handleMessageWithIdentifier:SPUSentUpdateAppcastItemData data:updateItemData];
        } else {
            SULog(SULogLevelError, @"Error: Archived data to send for appcast item is nil");
        }
        
        BOOL hasTargetTerminated = NO;
        if (data.length >= sizeof(uint8_t)) {
            hasTargetTerminated = (BOOL)*((const uint8_t *)data.bytes);
        }
        
        [delegate installerDidFinishPreparationAndWillInstallImmediately:hasTargetTerminated];
    } else if (identifier == SPUInstallationFinishedStage2) {
        _currentStage = (SPUInstallerMessageType)identifier;
        
        BOOL hasTargetTerminated = NO;
        if (data.length >= sizeof(uint8_t)) {
            hasTargetTerminated = (BOOL)*((const uint8_t *)data.bytes);
        }
        
        // If the target was already terminated this may be the first time we notify delegate that installation is about to happen
        // Otherwise if the target was requested to be terminated/relaunched by the user this may be the second time
        // Avoid re-notifying the delegate twice
        if (!_notifiedDelegateInstallationWillFinish) {
            _notifiedDelegateInstallationWillFinish = YES;
            [delegate installerWillFinishInstallationAndRelaunch:_relaunch];
        }
        
        [delegate installerDidStartInstallingWithApplicationTerminated:hasTargetTerminated];
    } else if (identifier == SPUInstallationFinishedStage3) {
        _currentStage = (SPUInstallerMessageType)identifier;
        
        [_installerConnection invalidate];
        _installerConnection = nil;
        
        [delegate installerDidFinishInstallationAndRelaunched:_relaunch acknowledgement:^{
            dispatch_async(dispatch_get_main_queue(), ^{
                [delegate installerIsRequestingAbortInstallWithError:nil];
            });
        }];
    } else if (identifier == SPUUpdaterAlivePing) {
        // Don't update the current stage; a ping request has no effect on that.
        [_installerConnection handleMessageWithIdentifier:SPUUpdaterAlivePong data:[NSData data]];
    } else if (identifier == SPUInstallerError) {
        // Don't update the current stage; an installation error has no effect on that.
        _installerError = (NSError *)SPUUnarchiveRootObjectSecurely(data, [NSError class]);
    }
}
```

原文件 `Sparkle/SPUInstallerDriver.m` L464-557：

```objc
            switch (result) {
                case SUInstallerLauncherFailure:
                    SULog(SULogLevelError, @"Error: Failed to gain authorization required to update target");
                    completionHandler([NSError errorWithDomain:SUSparkleErrorDomain code:SUInstallationError userInfo:@{ NSLocalizedDescriptionKey:SULocalizedStringFromTableInBundle(@"An error occurred while launching the installer. Please try again later.", SPARKLE_TABLE, SUSparkleBundle(), nil) }]);
                    break;
                case SUInstallerLauncherCanceled:
                    completionHandler([NSError errorWithDomain:SUSparkleErrorDomain code:SUInstallationCanceledError userInfo:nil]);
                    break;
                case SUInstallerLauncherAuthorizeLater:
                    completionHandler([NSError errorWithDomain:SUSparkleErrorDomain code:SUInstallationAuthorizeLaterError userInfo:nil]);
                    break;
                case SUInstallerLauncherSuccess:
                    self->_systemDomain = systemDomain;
                    [self setUpConnection];
                    [self sendInstallationData];

                    // Complete immediately so the caller can set up state (e.g., _downloadedUpdateForRemoval)
                    // before installer messages arrive on the main queue.
                    // Previously, completionHandler was called inside the probe callback, which meant
                    // installer messages (SPUExtractionStarted, SPUArchiveExtractionFailed) could be
                    // processed before the completion handler fired, leaving _downloadedUpdateForRemoval
                    // unset and causing an assertion crash in clearDownloadedUpdate.
                    completionHandler(nil);

                    // Send a probe/ping to the status service, which should boost/prioritize its startup
                    if (hostBundleIdentifier != nil) {
                        [SPUProbeInstallStatus probeInstallerInProgressForHostBundleIdentifier:hostBundleIdentifier completion:^(BOOL stausServiceIsRunning) {
                            if (!stausServiceIsRunning) {
                                SULog(SULogLevelError, @"Error: failed to probe status service for %@ from the framework", hostBundleIdentifier);
                            }
                        }];
                    }
                    
                    break;
            }
        });
    }];
}

- (BOOL)mayUpdateAndRestart SPU_OBJC_DIRECT
{
    id<SPUUpdaterDelegate> updaterDelegate = _updaterDelegate;
    return (!updaterDelegate || ![updaterDelegate respondsToSelector:@selector((updaterShouldRelaunchApplication:))] || [updaterDelegate updaterShouldRelaunchApplication:_updater]);
}

- (void)installWithToolAndRelaunch:(BOOL)relaunch displayingUserInterface:(BOOL)showUI
{
    assert(_updateItem);
    
    id<SPUInstallerDriverDelegate> delegate = _delegate;
    
    if (![self mayUpdateAndRestart])
    {
        [delegate installerIsRequestingAbortInstallWithError:nil];
        return;
    }
    
    // Give the host app an opportunity to postpone the install and relaunch.
    if (!_postponedOnce)
    {
        id updater = _updater;
        id<SPUUpdaterDelegate> updaterDelegate = _updaterDelegate;
        if (updater != nil && [updaterDelegate respondsToSelector:@selector(updater:shouldPostponeRelaunchForUpdate:untilInvokingBlock:)]) {
            _postponedOnce = YES;
            __weak __typeof__(self) weakSelf = self;
            if ([updaterDelegate updater:updater shouldPostponeRelaunchForUpdate:_updateItem untilInvokingBlock:^{
                [weakSelf installWithToolAndRelaunch:relaunch displayingUserInterface:showUI];
            }]) {
                return;
            }
        }
    }
    
    if (_updateWillInstallHandler != NULL) {
        _updateWillInstallHandler();
    }
    
    // Set up connection to the installer if one is not set up already
    [self setUpConnection];
    
    // For resumability, we'll assume we are far enough for the installation to continue
    _currentStage = SPUInstallationFinishedStage1;
    
    _relaunch = relaunch;
    
    // The user can request trying to relaunch/quit the app multiple times
    // Avoid re-notifying the delegate twice
    if (!_notifiedDelegateInstallationWillFinish) {
        _notifiedDelegateInstallationWillFinish = YES;
        [delegate installerWillFinishInstallationAndRelaunch:relaunch];
    }
    
    uint8_t response[2] = {(uint8_t)relaunch, (uint8_t)showUI};
    NSData *responseData = [NSData dataWithBytes:response length:sizeof(response)];
```

要点：

1. `SPUInstallationFinishedStage1`（L322）记录阶段，并把安全归档后的更新项数据发回安装器保存（`SPUSentUpdateAppcastItemData`，L325-330）；读取数据首字节作为“目标应用是否已退出”的布尔值，通知委托安装准备完成（L335-340）。
2. `SPUInstallationFinishedStage2`（L341）同样解析目标是否已退出，首次收到时通知委托“安装将完成并重启动”，随后通知委托已开始安装（L343-357）。`SPUInstallationFinishedStage3`（L358）使连接失效并清空，通知委托安装完成并重启动，委托的确认块在主队列上触发“安装流程正常中止”（L359-368）。`SPUUpdaterAlivePing` 立即回 `SPUUpdaterAlivePong`；`SPUInstallerError` 把错误安全解档保存到 `_installerError`（L369-375）。
3. 启动安装器的回调（L464-498）按结果分派：失败报 `SUInstallationError`；用户取消报 `SUInstallationCanceledError`；要求稍后授权报 `SUInstallationAuthorizeLaterError`；成功时保存系统域标记、建立连接、发送安装数据、立即完成回调（注释解释这是为了让调用方先设置 `_downloadedUpdateForRemoval` 等状态，避免安装器消息先到导致断言崩溃，L480-486），并探测状态服务以助推其启动（L488-495）。
4. `installWithToolAndRelaunch:displayingUserInterface:`（L509）先询问委托 `updaterShouldRelaunchApplication:`（L515-519），首次可询问委托 `shouldPostponeRelaunchForUpdate:untilInvokingBlock:` 以推迟安装（L521-535）；调用安装前处理块，建立连接并把阶段视为“第一阶段已完成”，保存重启动标志，通知委托将完成安装，最后发送包含重启动与显示界面两个字节的 `SPUResumeInstallationToStage2` 消息（L537-560）。`cancelUpdate` 发送取消消息并中止；`abortInstall` 仅置中止标志并使连接失效（L563-582）。

### 4.4 安装连接封装

原文件 `InstallerConnection/SUInstallerConnection.m` L74-153：

```objc
- (void)_setServiceName:(NSString *)serviceName systemDomain:(BOOL)systemDomain SPU_OBJC_DIRECT
{
    NSXPCConnectionOptions options = systemDomain ? NSXPCConnectionPrivileged : (NSXPCConnectionOptions)0;
    NSXPCConnection *connection = [[NSXPCConnection alloc] initWithMachServiceName:serviceName options:options];
    
    connection.exportedInterface = [NSXPCInterface interfaceWithProtocol:@protocol(SUInstallerCommunicationProtocol)];
    connection.exportedObject = _delegate;
    
    connection.remoteObjectInterface = [NSXPCInterface interfaceWithProtocol:@protocol(SUInstallerCommunicationProtocol)];
    
    _connection = connection;
    
    __weak __typeof__(self) weakSelf = self;
    _connection.interruptionHandler = ^{
        dispatch_async(dispatch_get_main_queue(), ^{
            __typeof__(self) strongSelf = weakSelf;
            if (strongSelf != nil) {
                [strongSelf->_connection invalidate];
            }
        });
    };
    
    _connection.invalidationHandler = ^{
        dispatch_async(dispatch_get_main_queue(), ^{
            __typeof__(self) strongSelf = weakSelf;
            if (strongSelf != nil) {
                strongSelf->_connection = nil;
                [strongSelf _invalidate];
            }
        });
    };
    
    [_connection resume];
}

- (void)setServiceName:(NSString *)serviceName systemDomain:(BOOL)systemDomain
{
    if (_remote) {
        dispatch_async(dispatch_get_main_queue(), ^{
            [self _setServiceName:serviceName systemDomain:systemDomain];
        });
    } else {
        [self _setServiceName:serviceName systemDomain:systemDomain];
    }
}

- (void)handleMessageWithIdentifier:(int32_t)identifier data:(NSData *)data
{
    if (_remote) {
        dispatch_async(dispatch_get_main_queue(), ^{
            [(id<SUInstallerCommunicationProtocol>)self->_connection.remoteObjectProxy handleMessageWithIdentifier:identifier data:data];
        });
    } else {
        [(id<SUInstallerCommunicationProtocol>)_connection.remoteObjectProxy handleMessageWithIdentifier:identifier data:data];
    }
}

- (void)_invalidate SPU_OBJC_DIRECT
{
    if (_invalidationBlock != nil) {
        _invalidationBlock();
        _invalidationBlock = nil;
    }
    
    // Break the retain cycle
    _delegate = nil;
    
    [self enableAutomaticTermination];
}

// This method can be called from us or a remote
- (void)invalidate
{
    dispatch_async(dispatch_get_main_queue(), ^{
        [self->_connection invalidate];
        self->_connection = nil;
        
        [self _invalidate];
    });
}
```

要点：

1. `_setServiceName:systemDomain:`（L74）用 `initWithMachServiceName:options:` 创建 Mach 服务连接，系统域时附带 `NSXPCConnectionPrivileged` 选项（L76-77）；导出接口与远端接口都设为 `SUInstallerCommunicationProtocol`，导出对象为驱动委托（L79-82）。
2. 中断处理使连接失效，失效处理清空连接引用并调用内部 `_invalidate`（L87-104）；`resume` 之后连接生效（L106）。`setServiceName:systemDomain:`（L109）在远程模式下把设置派发到主队列执行。
3. `handleMessageWithIdentifier:data:`（L120）同样把远程调用派发到主队列，再通过 `remoteObjectProxy` 转发消息；`_invalidate` 执行失效块、清空失效块与委托以打破循环引用，并重新允许进程自动终止（L131-142）；`invalidate` 使底层连接失效、清空引用并调用 `_invalidate`（L145-153）。

## 5. 安装器启动：授权与 launchd job

### 5.1 提权、参数与 job 描述

原文件 `InstallerLauncher/SUInstallerLauncher.m` L117-180：

```objc
- (SUInstallerLauncherStatus)submitInstallerAtPath:(NSString *)installerPath withHostBundle:(NSBundle *)hostBundle iconBundlePath:(NSString *)iconBundlePath updaterIdentifier:(NSString *)updaterIdentifier userName:(NSString *)userName homeDirectory:(NSString *)homeDirectory mainBundleName:(NSString *)mainBundleName inSystemDomain:(BOOL)systemDomain rootUser:(BOOL)rootUser restrictHostBundleToContainingBundle:(BOOL)restrictHostBundleToContainingBundle SPU_OBJC_DIRECT
{
    NSString *hostBundleIdentifier = hostBundle.bundleIdentifier;
    assert(hostBundleIdentifier != nil);
    
    // The first argument has to be the path to the program, and the second is a host identifier so that the installer knows what mach services to host
    // The third and forth arguments are for home directory and user name which only pkg installer scripts may need
    // The fifth argument specifies whether or not we restrict updating to one of our containing bundles which
    // impacts what sandboxed apps are allowed to update.
    // We try not to pass a lot more arguments. Anything else should be preferred to be done via XPC.
    
    NSArray<NSString *> *arguments = @[installerPath, hostBundleIdentifier, homeDirectory, userName, @(restrictHostBundleToContainingBundle).stringValue];
    
    AuthorizationRef auth = NULL;
    OSStatus createStatus = AuthorizationCreate(NULL, kAuthorizationEmptyEnvironment, kAuthorizationFlagDefaults, &auth);
    if (createStatus != errAuthorizationSuccess) {
        auth = NULL;
        SULog(SULogLevelError, @"Failed to create authorization reference: %d", createStatus);
    }
    
    BOOL canceledAuthorization = NO;
    BOOL failedToUseSystemDomain = NO;
    if (auth != NULL && systemDomain && !rootUser) {
        // See Apple's 'EvenBetterAuthorizationSample' sample code and
        // https://developer.apple.com/library/mac/technotes/tn2095/_index.html#//apple_ref/doc/uid/DTS10003110-CH1-SECTION7
        // We can set a custom right name for authenticating as an administrator
        // Using this right rather than using something like kSMRightModifySystemDaemons allows us to present a better worded prompt
        // Note the right name is cached, so if we want to change the authorization
        // prompt, we may need to change the right name. I have found no good way around this :|
        
        SUHost *host = [[SUHost alloc] initWithBundle:hostBundle];
        NSString *hostName = host.name;
        
        // Figure out the authorization prompt and right name
        // We create the authorization prompt here so that a bad client cannot pass in a completely arbitrary prompt message
        // We also forgo localization for this prompt at the moment because with the right name being cached, updating localizations will be undesirable.
        // Furthermore, we can avoid adding localization files to the Installer XPC Service (if that one is being used).
        NSString *sparkleAuthTag = @"sparkle2-auth"; // this needs to change if auth wording changes
        NSString *rightNameString;
        NSString *authorizationPrompt;
        if ([hostBundleIdentifier isEqualToString:updaterIdentifier]) {
            // Application bundle is likely updating itself
            rightNameString = [NSString stringWithFormat:@"%@.%@", hostBundleIdentifier, sparkleAuthTag];
            authorizationPrompt = [NSString stringWithFormat:@"%1$@ wants permission to update.", hostName];
        } else {
            // Updater is likely updating a bundle that is not itself
            rightNameString = [NSString stringWithFormat:@"%@.%@.%@", updaterIdentifier, hostBundleIdentifier, sparkleAuthTag];
            authorizationPrompt = [NSString stringWithFormat:@"%1$@ wants permission to update %2$@.", mainBundleName, hostName];
        }
        
        const char *rightName = rightNameString.UTF8String;
        assert(rightName != NULL);
        
        OSStatus getRightResult = AuthorizationRightGet(rightName, NULL);
        if (getRightResult == errAuthorizationDenied) {
            if (AuthorizationRightSet(auth, rightName, (__bridge CFTypeRef _Nonnull)(@(kAuthorizationRuleAuthenticateAsAdmin)), (__bridge CFStringRef _Nullable)(authorizationPrompt), NULL, NULL) != errAuthorizationSuccess) {
                SULog(SULogLevelError, @"Failed to make auth right set");
            }
        }
        
        AuthorizationItem right = { .name = rightName, .valueLength = 0, .value = NULL, .flags = 0 };
        AuthorizationRights rights = { .count = 1, .items = &right };
        
        AuthorizationFlags flags = (AuthorizationFlags)(kAuthorizationFlagExtendRights | kAuthorizationFlagInteractionAllowed);
```

原文件 `InstallerLauncher/SUInstallerLauncher.m` L236-307：

```objc
        // This should prompt up the authorization dialog if necessary
        OSStatus copyStatus = AuthorizationCopyRights(auth, &rights, &authorizationEnvironment, flags, NULL);
        if (copyStatus != errAuthorizationSuccess) {
            failedToUseSystemDomain = YES;
            
            if (copyStatus == errAuthorizationCanceled) {
                canceledAuthorization = YES;
            } else {
                SULog(SULogLevelError, @"Failed copying system domain rights: %d", copyStatus);
            }
        }
        
#if FETCH_BUNDLE_ICON_FOR_AUTH
        if (tempIconDestinationPath != nil) {
            [[NSFileManager defaultManager] removeItemAtPath:tempIconDestinationPath error:NULL];
        }
#endif
    }
    
    Boolean submittedJob = false;
    if (!canceledAuthorization && !failedToUseSystemDomain && auth != NULL) {
        CFStringRef domain = (systemDomain ? kSMDomainSystemLaunchd : kSMDomainUserLaunchd);
        NSString *label = [NSString stringWithFormat:@"%@-sparkle-updater", hostBundleIdentifier];
        
        // Try to remove the job from launchd if it is already running
        // We could invoke SMJobCopyDictionary() first to see if the job exists, but I'd rather avoid
        // using it because the headers indicate it may be removed one day without any replacement
        CFErrorRef removeError = NULL;
#pragma clang diagnostic push
#pragma clang diagnostic ignored "-Wdeprecated-declarations"
        if (!SMJobRemove(domain, (__bridge CFStringRef)(label), auth, true, &removeError)) {
#pragma clang diagnostic pop
            if (removeError != NULL) {
                // It's normal for a job to not be found, so this is not an interesting error
                if (CFErrorGetCode(removeError) != kSMErrorJobNotFound) {
                    SULog(SULogLevelError, @"Remove job error: %@", removeError);
                }
                CFRelease(removeError);
            }
        }
        
        NSDictionary *jobDictionary = @{@"Label" : label, @"ProgramArguments" : arguments, @"EnableTransactions" : @NO, @"RunAtLoad" : @YES, @"Nice" : @0, @"ProcessType": @"Interactive", @"LaunchOnlyOnce": @YES, @"MachServices" : @{SPUInstallerServiceNameForBundleIdentifier(hostBundleIdentifier) : @YES, SPUProgressAgentServiceNameForBundleIdentifier(hostBundleIdentifier) : @YES}};
        
        CFErrorRef submitError = NULL;
#pragma clang diagnostic push
#pragma clang diagnostic ignored "-Wdeprecated-declarations"
        // SMJobSubmit is deprecated but is the only way to submit a non-permanent
        // helper and allows us to submit to user domain without requiring authorization
        submittedJob = SMJobSubmit(domain, (__bridge CFDictionaryRef)(jobDictionary), auth, &submitError);
#pragma clang diagnostic pop
        if (!submittedJob) {
            if (submitError != NULL) {
                SULog(SULogLevelError, @"Submit error: %@", submitError);
                CFRelease(submitError);
            }
        }
    }
    
    if (auth != NULL) {
        AuthorizationFree(auth, kAuthorizationFlagDefaults);
    }
    
    SUInstallerLauncherStatus status;
    if (submittedJob == true) {
        status = SUInstallerLauncherSuccess;
    } else if (canceledAuthorization) {
        status = SUInstallerLauncherCanceled;
    } else {
        status = SUInstallerLauncherFailure;
    }
    return status;
}
```

要点：

1. `submitInstallerAtPath:...`（L117）把安装器路径、宿主 bundle identifier、home 目录、用户名与“是否限制宿主 bundle 必须包含安装器”标志作为命令行参数（L128），注释说明其余信息尽量走 XPC 传递（L122-126）。
2. 先调用 `AuthorizationCreate` 创建授权引用（L130-135）；当目标是系统域且当前非 root 时（L139），构造自定义授权权限名：自我更新时 `<bundleId>.sparkle2-auth`，更新外部 bundle 时 `<updaterId>.<bundleId>.sparkle2-auth`，并设置对应提示文案（L147-165）。原因是自定义权限名可呈现更清晰的提示；权限名会缓存，修改文案需更换权限名（L143-145）。随后查询权限是否已定义，未定义则以“认证为管理员”规则注册（L170-175），再调用 `AuthorizationCopyRights` 并允许交互（L177-180、L237）。
3. 授权成功或被取消后（L238-252），仅当既未取消也未失败且存在授权引用时提交 job（L256）：域按 `systemDomain` 选择系统 launchd 或用户 launchd，job label 为 `<bundleId>-sparkle-updater`（L257-258）。先尝试 `SMJobRemove` 移除同名旧 job（找不到属于正常，不视为错误，L260-275），然后构造 job 字典（L277）：`ProgramArguments`、`EnableTransactions=false`、`RunAtLoad=true`、`Nice=0`、`ProcessType=Interactive`、`LaunchOnlyOnce=true`，以及声明安装器服务名与进度代理服务名的 `MachServices` 映射。
4. 使用 `SMJobSubmit` 提交一次性 job（L279-285，注释说明 API 已弃用但这是提交非永久 helper 且允许用户域无需授权的唯一方式）；最后释放授权引用并返回三态结果：提交成功、授权取消或失败（L294-306）。

## 6. 安装器：连接校验、输入解析、路径安全与三阶段

### 6.1 仅接受单连接与连接代码签名校验

原文件 `Autoupdate/AppInstaller.m` L131-229：

```objc
- (BOOL)listener:(NSXPCListener *)__unused listener shouldAcceptNewConnection:(NSXPCConnection *)newConnection
{
    os_unfair_lock_lock(&_newConnectionLock);
    {
        if (_activeConnection != nil) {
            os_unfair_lock_unlock(&_newConnectionLock);
            
            SULog(SULogLevelError, @"Error: Rejecting multiple XPC connections for installer...");
            
            [newConnection invalidate];
            return NO;
        }
        
    #if SPARKLE_BUILD_PACKAGE_SUPPORT
        BOOL connectionCodeSigningValidationSkipped = NO;
    #endif
        
        // It's safe to allow any connections once stage 1 installation is complete and appcast data has been received.
        // This is to allow general updaters to resume the installation.
        if (!_performedStage1Installation || !_receivedAppcastItemData) {
            BOOL passesValidation;
            NSError *validationError = nil;
            SUValidateConnectionStatus status = [SUCodeSigningVerifier validateConnection:newConnection error:&validationError];
            switch (status) {
                case SUValidateConnectionStatusSetCodeSigningRequirementSuccess:
                    passesValidation = YES;
                    break;
                case SUValidateConnectionStatusSetNoRequirementSuccess:
                    passesValidation = YES;
#if SPARKLE_BUILD_PACKAGE_SUPPORT
                    connectionCodeSigningValidationSkipped = YES;
#endif
                    break;
                case SUValidateConnectionStatusAPIFailure:
                case SUValidateConnectionStatusCodeSigningRequirementFailure:
                case SUValidateConectionNoSupportedValidationMethodFailure:
                    passesValidation = NO;
                    break;
            }
            
            if (!passesValidation) {
                os_unfair_lock_unlock(&_newConnectionLock);
                
                SULog(SULogLevelError, @"Error: Rejecting new connection for installer due to failing validation of XPC connection with status %lu and error: %@", status, validationError.localizedDescription);
                [newConnection invalidate];
                return NO;
            }
        }
        
#if SPARKLE_BUILD_PACKAGE_SUPPORT
        _connectionCodeSigningValidationSkipped = connectionCodeSigningValidationSkipped;
#endif
        _activeConnection = newConnection;
    }
    os_unfair_lock_unlock(&_newConnectionLock);
    
    newConnection.exportedInterface = [NSXPCInterface interfaceWithProtocol:@protocol(SUInstallerCommunicationProtocol)];
    newConnection.exportedObject = self;
    
    newConnection.remoteObjectInterface = [NSXPCInterface interfaceWithProtocol:@protocol(SUInstallerCommunicationProtocol)];
    
    __weak __typeof__(self) weakSelf = self;
    newConnection.interruptionHandler = ^{
        dispatch_async(dispatch_get_main_queue(), ^{
            __typeof__(self) strongSelf = weakSelf;
            if (strongSelf != nil) {
                os_unfair_lock_lock(&strongSelf->_newConnectionLock);
                NSXPCConnection *activeConnection = strongSelf->_activeConnection;
                os_unfair_lock_unlock(&strongSelf->_newConnectionLock);
                
                [activeConnection invalidate];
            }
        });
    };
    
    newConnection.invalidationHandler = ^{
        dispatch_async(dispatch_get_main_queue(), ^{
            __typeof__(self) strongSelf = weakSelf;
            if (strongSelf != nil) {
                if (strongSelf->_activeConnection != nil && !strongSelf->_willCompleteInstallation) {
                    [strongSelf cleanupAndExitWithStatus:EXIT_FAILURE error:[NSError errorWithDomain:SUSparkleErrorDomain code:SPUInstallerError userInfo:@{ NSLocalizedDescriptionKey: @"Invalidation on remote port being called, and installation is not close enough to completion!" }]];
                }
                strongSelf->_communicator = nil;
                
                os_unfair_lock_lock(&strongSelf->_newConnectionLock);
                strongSelf->_activeConnection = nil;
                os_unfair_lock_unlock(&strongSelf->_newConnectionLock);
            }
        });
    };
    
    // _communicator is used only on main thread
    dispatch_async(dispatch_get_main_queue(), ^{
        self->_communicator = newConnection.remoteObjectProxy;
        [newConnection resume];
    });
    
    return YES;
}
```

要点：

1. `listener:shouldAcceptNewConnection:`（L131）用不公平锁保护连接状态：已有活动连接时直接拒绝并使新连接失效（L135-142）。
2. 在第一阶段安装完成且收到 Appcast item 数据之前，必须通过 `SUCodeSigningVerifier validateConnection:error:` 校验新连接（L148-178）：设置签名要求成功或无需要求均视为通过（后者记录“跳过代码签名校验”标志，供后续包安装策略使用），API 失败、要求设置失败或没有可用的验证方法均拒绝并打印状态与错误。第一阶段与数据都完成后，为允许任意更新器恢复安装，不再校验连接（L148-150 的注释）。
3. 接受连接后设置双向协议接口与导出对象（L187-190）；中断处理在校验活动连接后使其失效（L193-204）；失效处理中若安装尚未接近完成（`_willCompleteInstallation` 为假）则清理并以失败状态退出，清空通信代理与活动连接（L206-220）。主队列上设置 `_communicator` 为远端代理并 `resume` 连接（L223-226）。

### 6.2 解压前预验、解压委派与解压后验证

原文件 `Autoupdate/AppInstaller.m` L247-335：

```objc
- (void)extractAndInstallUpdate SPU_OBJC_DIRECT
{
    [_communicator handleMessageWithIdentifier:SPUExtractionStarted data:[NSData data]];
    
    NSString *archivePath = [_updateDirectoryPath stringByAppendingPathComponent:_downloadName];
    
    id<SUUnarchiverProtocol> unarchiver = [SUUnarchiver unarchiverForPath:archivePath extractionDirectory:_extractionDirectory updatingHostBundlePath:_host.bundlePath decryptionPassword:_decryptionPassword expectingInstallationType:_installationType];
    
    NSError *prevalidationError = nil;
    BOOL success = NO;
    if (!unarchiver) {
        prevalidationError = [NSError errorWithDomain:SUSparkleErrorDomain code:SUUnarchivingError userInfo:@{ NSLocalizedDescriptionKey: [NSString stringWithFormat:@"No valid unarchiver was found for %@", archivePath] }];
        
        success = NO;
    } else {
        NSError *fileAttributesError = nil;
        NSDictionary<NSFileAttributeKey, id> *archiveFileAttributes = [NSFileManager.defaultManager attributesOfItemAtPath:archivePath error:&fileAttributesError];
        if (archiveFileAttributes == nil) {
            SULog(SULogLevelError, @"Failed to retrieve file attributes from archive: %@.", fileAttributesError);
        } else {
            _verifierInformation.actualContentLength = (uint64_t)(archiveFileAttributes.fileSize);
        }
        
        _updateValidator = [[SUUpdateValidator alloc] initWithDownloadPath:archivePath signatures:_signatures host:_host verifierInformation:_verifierInformation];
        
        // More uncommon archives types (.aar, .yaa) need SUVerifyUpdateBeforeExtraction
        BOOL verifyBeforeExtraction = [_host boolForInfoDictionaryKey:SUVerifyUpdateBeforeExtractionKey];
        if (!verifyBeforeExtraction && unarchiver.needsVerifyBeforeExtractionKey) {
            prevalidationError = [NSError errorWithDomain:SUSparkleErrorDomain code:SUValidationError userInfo:@{ NSLocalizedDescriptionKey: [NSString stringWithFormat:@"Extracting %@ archives require setting %@ to YES in the old app. Please visit https://sparkle-project.org/documentation/customization/ for more information.", archivePath.pathExtension, SUVerifyUpdateBeforeExtractionKey] }];
            
            success = NO;
        } else {
            // Delta, package updates, and apps with SUVerifyUpdateBeforeExtraction will require validation before extraction
            // Otherwise normal application updates are a bit more lenient allowing developers to change one of apple dev ID or EdDSA keys after extraction
            BOOL archiveTypeMustValidateBeforeExtraction = [[unarchiver class] mustValidateBeforeExtraction];
            BOOL needsPrevalidation = verifyBeforeExtraction || archiveTypeMustValidateBeforeExtraction || ![_installationType isEqualToString:SPUInstallationTypeApplication];

            if (needsPrevalidation) {
                // EdDSA signing is required, so host must have public keys
                if (![_updateValidator validateHostHasPublicKeys:&prevalidationError]) {
                    success = NO;
                } else {
                    // Falling back on code signing for prevalidation requires SUVerifyUpdateBeforeExtraction,
                    // key rotation is allowed, the update is a regular app update, and not a delta update
                    BOOL fallbackOnCodeSigning = (verifyBeforeExtraction && !archiveTypeMustValidateBeforeExtraction && [_installationType isEqualToString:SPUInstallationTypeApplication] && _host.allowsKeyRotationBeforeExtraction);
                    
                    success = [_updateValidator validateDownloadPathWithFallbackOnCodeSigning:fallbackOnCodeSigning error:&prevalidationError];
                }
            } else {
                success = YES;
            }
        }
    }
    
    if (!success) {
        [self unarchiverDidFailWithError:prevalidationError];
    } else {
        [unarchiver
         unarchiveWithCompletionBlock:^(NSError * _Nullable error) {
             if (error != nil) {
                 [self unarchiverDidFailWithError:[NSError errorWithDomain:SUSparkleErrorDomain code:SUUnarchivingError userInfo:@{ NSLocalizedDescriptionKey: [NSString stringWithFormat:@"Failed to unarchive %@", archivePath], NSUnderlyingErrorKey: (NSError * _Nonnull)error }]];
             } else {
                 [self->_communicator handleMessageWithIdentifier:SPUValidationStarted data:[NSData data]];
                 
                 NSError *validationError = nil;
                 BOOL validationSuccess = [self->_updateValidator validateWithUpdateDirectory:self->_extractionDirectory error:&validationError];
                 
                 if (!validationSuccess) {
                     [self cleanupAndExitWithStatus:EXIT_FAILURE error:[NSError errorWithDomain:SUSparkleErrorDomain code:SPUInstallerError userInfo:@{ NSLocalizedDescriptionKey: @"Update validation was a failure", NSUnderlyingErrorKey: validationError }]];
                 } else {
                     [self->_communicator handleMessageWithIdentifier:SPUInstallationStartedStage1 data:[NSData data]];
                     
                     self->_finishedValidation = YES;
                     if (self->_agentInitiatedConnection) {
                         [self retrieveProcessIdentifierAndStartInstallation];
                     }
                 }
             }
         }
         progressBlock:^(double progress) {
             if (sizeof(progress) == sizeof(uint64_t)) {
                 uint64_t progressValue = CFSwapInt64HostToLittle(*(uint64_t *)&progress);
                 NSData *data = [NSData dataWithBytes:&progressValue length:sizeof(progressValue)];
                 
                 [self->_communicator handleMessageWithIdentifier:SPUExtractedArchiveWithProgress data:data];
             }
         } waitForCleanup:NO];
    }
}
```

要点：

1. `extractAndInstallUpdate`（L247）先发送 `SPUExtractionStarted`，拼接解压目录中的归档路径，调用 `SUUnarchiver unarchiverForPath:...` 选择解压器（L249-253）；无解压器则以 `SUUnarchivingError` 失败（L257-260）。
2. 读取归档文件大小写入 `_verifierInformation.actualContentLength`（L262-268），创建 `SUUpdateValidator`（L270）。读取 `SUVerifyUpdateBeforeExtraction` 配置（L273）；如果解压器要求该开关（如 Apple Archive）而应用未开启，直接报错（L274-277）。
3. 计算是否需要解压前预验（L279-282）：应用开启 `SUVerifyUpdateBeforeExtraction`、解压器类要求预验（增量包）、或安装类型不是普通应用（包更新）三者满足其一即需预验。需要时先要求宿主有公钥（失败即拒绝），再计算是否允许“预验失败时回退到代码签名”：仅当开启解压前验证、解压器不强制预验、安装类型为普通应用且宿主 `allowsKeyRotationBeforeExtraction` 为真时允许，然后调用 `validateDownloadPathWithFallbackOnCodeSigning:`（L284-294）。不需要预验时直接成功（L295-297）。
4. 预验失败调用 `unarchiverDidFailWithError:`（L301-302）；否则执行解压（L304-333），解压出错包装为 `SUUnarchivingError` 并失败；解压成功先发送 `SPUValidationStarted`，调用 `validateWithUpdateDirectory:` 做解压后验证（L311-315）：失败即以 `SPUInstallerError` 退出，成功则发送 `SPUInstallationStartedStage1`、标记验证完成，若连接是由进度代理发起则继续取进程 ID 并开始安装（L317-322）。解压进度回调把 double 进度以小端 64 位整数封装发送 `SPUExtractedArchiveWithProgress`（L326-332）。

### 6.3 安装输入数据与路径组件的安全检查

原文件 `Autoupdate/AppInstaller.m` L430-510：

```objc
- (void)handleMessageWithIdentifier:(int32_t)identifier data:(NSData *)data
{
    if (identifier == SPUInstallationData && _updateDirectoryPath == nil) {
        dispatch_async(dispatch_get_main_queue(), ^{
            // Mark that we have received the installation data
            // Do not rely on eg: self->_updateDirectoryPath != nil because we may set it to nil again if an early stage fails (i.e, archive extraction)
            self->_receivedInstallationData = YES;
            
            SPUInstallationInputData *installationData = (data != nil) ? (SPUInstallationInputData *)SPUUnarchiveRootObjectSecurely(data, [SPUInstallationInputData class]) : nil;
            if (installationData == nil) {
                [self cleanupAndExitWithStatus:EXIT_FAILURE error:[NSError errorWithDomain:SUSparkleErrorDomain code:SPUInstallerError userInfo:@{ NSLocalizedDescriptionKey: @"Error: Failed to unarchive input installation data" }]];
                return;
            }
            
            NSString *installationType = installationData.installationType;
            if (!SPUValidInstallationType(installationType)) {
                [self cleanupAndExitWithStatus:EXIT_FAILURE error:[NSError errorWithDomain:SUSparkleErrorDomain code:SPUInstallerError userInfo:@{ NSLocalizedDescriptionKey: [NSString stringWithFormat:@"Error: Received invalid installation type: %@", installationType] }]];
                return;
            }
            
            NSURL *resolvedHostBundleURL = [[NSURL fileURLWithPath:installationData.hostBundlePath isDirectory:YES] URLByResolvingSymlinksInPath];
            if (resolvedHostBundleURL == nil) {
                [self cleanupAndExitWithStatus:EXIT_FAILURE error:[NSError errorWithDomain:SUSparkleErrorDomain code:SPUInstallerError userInfo:@{ NSLocalizedDescriptionKey: [NSString stringWithFormat:@"Error: Failed to resolve host bundle URL from %@", installationData.hostBundlePath] }]];
                return;
            }
            
            if (self->_restrictHostBundleToContainingBundle) {
                // Restrict what bundles are allowed to be updated if requested
                NSString *installerExecutablePath = NSBundle.mainBundle.executableURL.URLByResolvingSymlinksInPath.path;
                NSArray<NSString *> *hostBundlePathComponents = resolvedHostBundleURL.pathComponents;
                NSArray<NSString *> *installerExecutablePathComponents = installerExecutablePath.pathComponents;
                
                if (hostBundlePathComponents.count == 0 || hostBundlePathComponents.count >= installerExecutablePathComponents.count || [hostBundlePathComponents containsObject:@".."] || ![[installerExecutablePathComponents subarrayWithRange:NSMakeRange(0, hostBundlePathComponents.count)] isEqualToArray:hostBundlePathComponents]) {
                    [self cleanupAndExitWithStatus:EXIT_FAILURE error:[NSError errorWithDomain:SUSparkleErrorDomain code:SPUInstallerError userInfo:@{ NSLocalizedDescriptionKey: [NSString stringWithFormat:@"Error: Refusing to update host bundle %@ because it does not contain %@", resolvedHostBundleURL.path, installerExecutablePath] }]];
                    return;
                }
            }
            
            NSBundle *hostBundle = [NSBundle bundleWithURL:resolvedHostBundleURL];
            
            NSString *bundleIdentifier = hostBundle.bundleIdentifier;
            if (bundleIdentifier == nil || ![bundleIdentifier isEqualToString:self->_hostBundleIdentifier]) {
                [self cleanupAndExitWithStatus:EXIT_FAILURE error:[NSError errorWithDomain:SUSparkleErrorDomain code:SPUInstallerError userInfo:@{ NSLocalizedDescriptionKey: [NSString stringWithFormat:@"Error: Failed to match host bundle identifiers %@ and %@", self->_hostBundleIdentifier, bundleIdentifier] }]];
                return;
            }
            
            SUHost *host = [[SUHost alloc] initWithBundle:hostBundle];
            
            if (![installationType isEqualToString:SPUInstallationTypeApplication] && !host.allowsPackageUpdates) {
                [self cleanupAndExitWithStatus:EXIT_FAILURE error:[NSError errorWithDomain:SUSparkleErrorDomain code:SPUInstallerError userInfo:@{ NSLocalizedDescriptionKey: [NSString stringWithFormat:@"Error: Refusing to install %@ update because %@ is disabled for %@", installationType, SUAllowsPackageUpdatesKey, host.name] }]];
                return;
            }
            
            // This will be important later
            if (installationData.relaunchPath == nil) {
                [self cleanupAndExitWithStatus:EXIT_FAILURE error:[NSError errorWithDomain:SUSparkleErrorDomain code:SPUInstallerError userInfo:@{ NSLocalizedDescriptionKey: @"Error: Failed to obtain relaunch path from installation data" }]];
                return;
            }
            
            // This installation path is specific to sparkle and the bundle identifier
            NSString *rootCacheInstallationPath = [[SPULocalCacheDirectory cachePathForBundleIdentifier:bundleIdentifier] stringByAppendingPathComponent:@"Installation"];
            
            [SPULocalCacheDirectory removeOldItemsInDirectory:rootCacheInstallationPath];
            
            NSString *cacheInstallationPath = [SPULocalCacheDirectory createUniqueDirectoryInDirectory:rootCacheInstallationPath];
            if (cacheInstallationPath == nil) {
                [self cleanupAndExitWithStatus:EXIT_FAILURE error:[NSError errorWithDomain:SUSparkleErrorDomain code:SPUInstallerError userInfo:@{ NSLocalizedDescriptionKey: [NSString stringWithFormat:@"Error: Failed to create installation cache directory in %@", rootCacheInstallationPath] }]];
                return;
            }
            
            // Resolve the bookmark data for the downloaded update
            // See "Share file access between processes with URL bookmarks" in https://developer.apple.com/documentation/security/app_sandbox/accessing_files_from_the_macos_app_sandbox
            BOOL isStale = NO;
            NSError *bookmarkError = nil;
            NSURL *downloadURL = [NSURL URLByResolvingBookmarkData:installationData.updateURLBookmarkData options:NSURLBookmarkResolutionWithoutUI relativeToURL:nil bookmarkDataIsStale:&isStale error:&bookmarkError];
            if (downloadURL == nil) {
                [self cleanupAndExitWithStatus:EXIT_FAILURE error:[NSError errorWithDomain:SUSparkleErrorDomain code:SPUInstallerError userInfo:@{ NSLocalizedDescriptionKey: @"Error: Failed to resolve bookmark data from downloaded update", NSUnderlyingErrorKey: bookmarkError }]];
                
                return;
            }
            
```

原文件 `Autoupdate/AppInstaller.m` L511-620：

```objc
            // Try to resolve the download URL from symlinks
            SUFileManager *fileManager = [[SUFileManager alloc] init];
            NSError *resolveError = nil;
            NSURL *resolvedDownloadURL = [fileManager resolveSymlinksInURL:downloadURL isDirectory:NO error:&resolveError];
            if (resolvedDownloadURL == nil) {
                SULogError(resolveError);
                
                // Try to fallback onto regular downloadURL if resolving fails
                // Later file operations are performed safely even if the URL doesn't have symlinks resolved.
                resolvedDownloadURL = downloadURL;
            }
            
            // Validate the download URL before moving it
            {
                NSArray<NSString *> *downloadURLPathComponents = resolvedDownloadURL.pathComponents;
                if (downloadURLPathComponents == nil) {
                    [self cleanupAndExitWithStatus:EXIT_FAILURE error:[NSError errorWithDomain:SUSparkleErrorDomain code:SPUInstallerError userInfo:@{ NSLocalizedDescriptionKey: @"Error: Failed to retrieve path components from download URL" }]];
                    
                    return;
                }
                
                if ([downloadURLPathComponents containsObject:@".."]) {
                    [self cleanupAndExitWithStatus:EXIT_FAILURE error:[NSError errorWithDomain:SUSparkleErrorDomain code:SPUInstallerError userInfo:@{ NSLocalizedDescriptionKey: @"Error: download URL path components contains '..' which is unsafe" }]];
                    
                    return;
                }
                
                if (![downloadURLPathComponents containsObject:@SPARKLE_BUNDLE_IDENTIFIER] || ![downloadURLPathComponents containsObject:@"PersistentDownloads"]) {
                    [self cleanupAndExitWithStatus:EXIT_FAILURE error:[NSError errorWithDomain:SUSparkleErrorDomain code:SPUInstallerError userInfo:@{ NSLocalizedDescriptionKey: @"Error: download URL path components does not contain PersistentDownloads or "@SPARKLE_BUNDLE_IDENTIFIER }]];
                    
                    return;
                }
            }
            
            if (!isStale) {
                SULog(SULogLevelError, @"Error: bookmark data for update download is stale.. but still continuing.");
            }
            
            NSString *originalDownloadName = downloadURL.lastPathComponent;
            if (originalDownloadName == nil) {
                [self cleanupAndExitWithStatus:EXIT_FAILURE error:[NSError errorWithDomain:SUSparkleErrorDomain code:SPUInstallerError userInfo:@{ NSLocalizedDescriptionKey: @"Error: Failed to retrieve download name from download URL" }]];
                
                return;
            }
            
            // Randomize the download name if possible
            // This adds better security if there are any vulnerabilities in extracting/executing archives
            // which allow writing in unexpected locations. For zip/tar/dmg archives we may also extract them before
            // performing signing validation (due to key rotation).
            NSString *downloadName;
            NSString *randomizedUUIDString = [[NSUUID UUID] UUIDString];
            if (randomizedUUIDString != nil) {
                // Find the real path extension of the download name
                // We cannot use -[NSString pathExtension] because it may not give us the full path extension
                // E.g. for "foo.tar.xz" we need "tar.xz", not "xz"
                NSString *downloadPathExtension;
                NSRange pathExtensionDelimiterRange = [originalDownloadName rangeOfString:@"."];
                if (pathExtensionDelimiterRange.location == NSNotFound) {
                    downloadPathExtension = @"";
                } else {
                    downloadPathExtension = [originalDownloadName substringFromIndex:pathExtensionDelimiterRange.location + 1];
                }
                
                NSString *randomizedDownloadName = [randomizedUUIDString stringByAppendingPathExtension:downloadPathExtension];
                if (randomizedDownloadName != nil) {
                    downloadName = randomizedDownloadName;
                } else {
                    downloadName = originalDownloadName;
                }
            } else {
                downloadName = originalDownloadName;
            }
            
            // Move the download archive to somewhere where probably only we will be touching it
            // This prevents eg: if a bug exists in the updater that removes files we are trying to install
            // When this tool is ran as root, we are moving it into a directory that only root will have access to
            
            NSURL *cacheInstallationURL = [NSURL fileURLWithPath:cacheInstallationPath isDirectory:YES];
            
            NSError *resolvedCacheInstallationError = nil;
            NSURL *resolvedCacheInstallationURL = [fileManager resolveSymlinksInURL:cacheInstallationURL isDirectory:YES error:&resolvedCacheInstallationError];
            if (resolvedCacheInstallationURL == nil) {
                // Fallback to original cache installation URL if resolving fails
                SULogError(resolvedCacheInstallationError);
                resolvedCacheInstallationURL = cacheInstallationURL;
            }
            
            NSURL *downloadDestinationURL = [resolvedCacheInstallationURL URLByAppendingPathComponent:downloadName isDirectory:NO];
            
            BOOL fallbackToFileCopy;
            NSError *renameError = nil;
            if (![fileManager renameItemAtResolvedSymlinkURL:resolvedDownloadURL toResolvedSymlinkURL:downloadDestinationURL error:&renameError]) {
                SULog(SULogLevelError, @"Error: failed to rename '%@' to '%@'. Falling back to copy operation.", resolvedDownloadURL.path, downloadDestinationURL.path);
                
                SULogError(renameError);
                
                fallbackToFileCopy = YES;
            } else {
                fallbackToFileCopy = NO;
            }
            
            if (fallbackToFileCopy) {
                // The client will be responsible for cleaning up the download.
                // We will not risk removing it here if rename failed. Copying the file is safer.
                NSError *copyError = nil;
                if (![fileManager copyItemAtURL:resolvedDownloadURL toURL:downloadDestinationURL error:&copyError]) {
                    [self cleanupAndExitWithStatus:EXIT_FAILURE error:[NSError errorWithDomain:SUSparkleErrorDomain code:SPUInstallerError userInfo:@{ NSLocalizedDescriptionKey: @"Error: Failed to copy download archive to new location", NSUnderlyingErrorKey: copyError }]];
                    return;
                }
            }
```

要点：

1. `handleMessageWithIdentifier:data:`（L430）只在 `SPUInstallationData` 且尚未设置更新目录时处理输入数据：标记已收到，使用 `SPUUnarchiveRootObjectSecurely(data, [SPUInstallationInputData class])` 安全解档（失败即退出，L438-442），检查安装类型合法（L444-448）。
2. 解析并解析符号链接后的宿主 bundle URL（L450-454）。若启用了“限制宿主 bundle 必须包含安装器”标志（L456），要求宿主 bundle 路径分量非空、层数少于安装器可执行文件路径层数、不包含 `..`，且是安装器路径的前缀（L462-465），否则拒绝；随后读取宿主 bundle identifier 并要求与安装器启动时记录的 `_hostBundleIdentifier` 一致（L468-474）。
3. 若安装类型不是普通应用而宿主禁用包更新则拒绝（L478-481）；要求提供重启路径（L484-487）。安装缓存根为 `<缓存路径>/<bundleId>/Installation`（L490），先清理旧项再创建随机安装缓存目录（L492-498）。
4. 通过 `NSURLBookmarkResolutionWithoutUI` 解析下载归档书签（L500-509），并尽力解析符号链接（失败时退回原 URL 并记录错误，L511-521）。路径安全检查（L523-543）：路径分量不能包含 `..`，且必须同时包含 `SPARKLE_BUNDLE_IDENTIFIER`（即 Sparkle 框架标识目录）与 `PersistentDownloads` 两个分量，否则退出。
5. 对是否 stale 的书签只记录错误并继续（L545-547，代码条件写法与注释语义相反，属静态观察，未实测）。随后从原始下载文件名提取“第一个点之后”的全部内容作为扩展名（以兼容 `tar.xz` 这类复合扩展名），用随机 UUID 加该扩展名生成新文件名，失败时退回原文件名（L549-582）。
6. 解析并核对缓存安装目录（失败退回原 URL，L588-596），目标路径为缓存安装目录下的随机文件名；先尝试移动下载归档（失败记录错误并回退复制，L598-610），移动失败时复制文件，复制失败即退出（L612-619）。移动/复制完成后继续检查目标是否为常规文件而非符号链接（L622-642，注释说明防止攻击者放置的符号链接）、在缓存安装目录下创建随机解压目录（L644-649），最后把安装类型、重启路径、下载文件名、签名、更新目录、解压目录、解密密码与宿主对象保存到实例变量并进入安装请求处理（L651-660 起）。未在真实文件系统执行这些检查。

### 6.4 安装三个阶段与进度代理协作

原文件 `Autoupdate/AppInstaller.m` L717-789：

```objc
- (void)startInstallation SPU_OBJC_DIRECT
{
    _willCompleteInstallation = YES;
    
    dispatch_queue_attr_t queuePriority = dispatch_queue_attr_make_with_qos_class(DISPATCH_QUEUE_SERIAL, QOS_CLASS_USER_INITIATED, 0);
    
    _installerQueue = dispatch_queue_create("org.sparkle-project.sparkle.installer", queuePriority);
    
#if SPARKLE_BUILD_PACKAGE_SUPPORT
    os_unfair_lock_lock(&_newConnectionLock);
    BOOL connectionCodeSigningValidationSkipped = self->_connectionCodeSigningValidationSkipped;
    os_unfair_lock_unlock(&_newConnectionLock);
#else
    BOOL connectionCodeSigningValidationSkipped = NO;
#endif
    
    dispatch_async(_installerQueue, ^{
        NSError *installerError = nil;
        id <SUInstallerProtocol> installer = [SUInstaller installerForHost:self->_host expectedInstallationType:self->_installationType updateDirectory:self->_extractionDirectory connectionCodeSigningValidationSkipped:connectionCodeSigningValidationSkipped homeDirectory:self->_homeDirectory userName:self->_userName error:&installerError];
        
        if (installer == nil) {
            dispatch_async(dispatch_get_main_queue(), ^{
                [self cleanupAndExitWithStatus:EXIT_FAILURE error:[NSError errorWithDomain:SUSparkleErrorDomain code:SPUInstallerError userInfo:@{ NSLocalizedDescriptionKey: @"Error: Failed to create installer instance", NSUnderlyingErrorKey: installerError }]];
            });
            return;
        }
        
        NSError *firstStageError = nil;
        if (![installer performInitialInstallation:&firstStageError]) {
            self->_installer = nil;
            
            dispatch_async(dispatch_get_main_queue(), ^{
                [self cleanupAndExitWithStatus:EXIT_FAILURE error:[NSError errorWithDomain:SUSparkleErrorDomain code:SPUInstallerError userInfo:@{ NSLocalizedDescriptionKey: @"Error: Failed to start installer", NSUnderlyingErrorKey: firstStageError }]];
            });
            return;
        }
        
        dispatch_async(dispatch_get_main_queue(), ^{
            self->_installer = installer;
            
            os_unfair_lock_lock(&self->_newConnectionLock);
            self->_performedStage1Installation = YES;
            os_unfair_lock_unlock(&self->_newConnectionLock);
            
            uint8_t targetTerminated = (uint8_t)self->_targetTerminated;
            
            NSData *sendData = [NSData dataWithBytes:&targetTerminated length:sizeof(targetTerminated)];
            
            [self->_communicator handleMessageWithIdentifier:SPUInstallationFinishedStage1 data:sendData];
            
            if (self->_targetTerminated) {
                // Stage 2 can still be run before we finish installation
                // if the updater requests for it before the app is terminated
                [self finishInstallationAfterHostTermination];
            }
        });
    });
}

- (void)performStage2Installation SPU_OBJC_DIRECT
{
    _performedStage2Installation = YES;
    
    dispatch_async(dispatch_get_main_queue(), ^{
        uint8_t targetTerminated = (uint8_t)self->_targetTerminated;
        
        NSData *sendData = [NSData dataWithBytes:&targetTerminated length:sizeof(targetTerminated)];
        [self->_communicator handleMessageWithIdentifier:SPUInstallationFinishedStage2 data:sendData];
        
        // Don't check if the target is already terminated, leave that to the progress agent
        // We could be slightly off if there were multiple instances running
        [self->_agentConnection.agent sendTerminationSignal];
    });
```

原文件 `Autoupdate/AppInstaller.m` L792-858：

```objc
- (void)finishInstallationAfterHostTermination SPU_OBJC_DIRECT
{
    assert(self->_targetTerminated);
    
    // Show our installer progress UI tool if only after a certain amount of time passes
    __block BOOL shouldShowUIProgress = YES;
    if (self->_shouldShowUI) {
        // Ask the updater if it is still alive
        // If they are, we will receive a pong response back
        // Reset if we received a pong just to be on the safe side
        self->_receivedUpdaterPong = NO;
        [self->_communicator handleMessageWithIdentifier:SPUUpdaterAlivePing data:[NSData data]];
        
        dispatch_after(dispatch_time(DISPATCH_TIME_NOW, (int64_t)(SUDisplayProgressTimeDelay * NSEC_PER_SEC)), dispatch_get_main_queue(), ^{
            // Make sure we're still eligible for showing the installer progress
            // Also if the updater process is still alive, showing the progress should not be our duty
            // if the communicator object is nil, the updater definitely isn't alive. However, if it is not nil,
            // this does not necessarily mean the updater is alive, so we should also check if we got a recent response back from the updater
            if (shouldShowUIProgress && (!self->_receivedUpdaterPong || self->_communicator == nil)) {
                [self->_agentConnection.agent showProgress];
            }
        });
    }
        
    dispatch_async(self->_installerQueue, ^{
        if (!self->_performedStage2Installation) {
            [self performStage2Installation];
        }
        
        if (!self->_performedStage2Installation) {
            // We failed and we're going to exit shortly
            return;
        }
        
        NSError *thirdStageError = nil;
        if (![self->_installer performFinalInstallationProgressBlock:nil error:&thirdStageError]) {
            [self->_installer performCleanup];
            self->_installer = nil;
            
            dispatch_async(dispatch_get_main_queue(), ^{
                [self cleanupAndExitWithStatus:EXIT_FAILURE error:[NSError errorWithDomain:SUSparkleErrorDomain code:SPUInstallerError userInfo:@{ NSLocalizedDescriptionKey: @"Failed to finalize installation", NSUnderlyingErrorKey: thirdStageError }]];
            });
            return;
        }
        
        self->_performedStage3Installation = YES;
        
        dispatch_async(dispatch_get_main_queue(), ^{
            // Make sure to stop our displayed progress before we move onto cleanup & relaunch
            // This will also stop the agent from broadcasting the status info service, which we want to do before
            // we relaunch the app because the relaunched app could check the service upon launch..
            [self->_agentConnection.agent stopProgress];
            shouldShowUIProgress = NO;
            
            [self->_communicator handleMessageWithIdentifier:SPUInstallationFinishedStage3 data:[NSData data]];
            
            if (self->_shouldRelaunch) {
                // This will also signal to the agent that it will terminate soon
                [self->_agentConnection.agent relaunchApplication];
            }
            
            [self->_installer performCleanup];
            
            [self cleanupAndExitWithStatus:EXIT_SUCCESS error:nil];
        });
    });
}
```

要点：

1. `startInstallation`（L717）置 `_willCompleteInstallation = YES`，创建串行安装队列，并在该队列上通过 `SUInstaller installerForHost:expectedInstallationType:updateDirectory:connectionCodeSigningValidationSkipped:homeDirectory:userName:error:` 构造安装器（L721-735）；构造失败或 `performInitialInstallation:` 失败都在主队列上以 `SPUInstallerError` 退出（L737-752）。
2. 第一阶段成功后置 `_performedStage1Installation = YES`，把“目标应用是否已退出”的单字节数据通过 `SPUInstallationFinishedStage1` 发给驱动（L754-765）；如果目标已退出，立即进入 `finishInstallationAfterHostTermination`（L767-771）。`performStage2Installation`（L776）标记第二阶段开始，发送 `SPUInstallationFinishedStage2`，并让进度代理发送终止信号（L780-789）。
3. `finishInstallationAfterHostTermination`（L792）在需要显示进度时先向驱动发送 `SPUUpdaterAlivePing`，延迟 `SUDisplayProgressTimeDelay` 后若未收到 pong 或通信代理为空则让进度代理显示进度（L796-814）。
4. 在安装队列上确保执行第二阶段后，调用 `performFinalInstallationProgressBlock:error:` 执行最终安装（第三阶段，L816-827）；失败时清理安装器并以 `SPUInstallerError` 退出（L827-835）。成功则标记第三阶段完成，在主队列通知进度代理停止进度（以便重启动的新应用不会探测到仍在广播的状态服务）、发送 `SPUInstallationFinishedStage3`，按需调用重启动，执行清理并以成功状态退出（L837-856）。

## 7. 安装源定位、搬运与防降级

### 7.1 `SUInstaller` 的安装源搜索

原文件 `Autoupdate/SUInstaller.m` L35-166：

```objc
+ (nullable NSString *)installSourcePathInUpdateFolder:(NSString *)inUpdateFolder forHost:(SUHost *)host
#if SPARKLE_BUILD_PACKAGE_SUPPORT
                                             isPackage:(BOOL *)isPackagePtr isGuided:(BOOL *)isGuidedPtr
#endif
{
    NSParameterAssert(inUpdateFolder);
    NSParameterAssert(host);

    // Search subdirectories for the application
    NSString *currentFile,
        *newAppDownloadPath = nil,
        *bundleExtension = [[host bundlePath] pathExtension];
    NSOrderedSet<NSString *> *hostNames = [host infoDictionaryNames];
    NSMutableOrderedSet<NSString *> *bundleFileNames = [NSMutableOrderedSet orderedSet];
    for (NSString *hostName in hostNames) {
        NSString *bundleFileName = [hostName stringByAppendingPathExtension:bundleExtension];
        if (bundleFileName != nil) {
            [bundleFileNames addObject:bundleFileName];
        }
    }
#if SPARKLE_BUILD_PACKAGE_SUPPORT
    NSString *fallbackPackagePath = nil;
    
    BOOL isPackage = NO;
    BOOL isGuided = YES;
#endif
    NSDirectoryEnumerator *dirEnum = [[NSFileManager defaultManager] enumeratorAtPath:inUpdateFolder];

    while ((currentFile = [dirEnum nextObject])) {
        NSString *currentPath = [inUpdateFolder stringByAppendingPathComponent:currentFile];
        
        // Ignore all symbolic links and aliases
        {
            NSURL *currentPathURL = [NSURL fileURLWithPath:currentPath];
            
            NSNumber *symbolicLinkFlag = nil;
            [currentPathURL getResourceValue:&symbolicLinkFlag forKey:NSURLIsSymbolicLinkKey error:NULL];
            if (symbolicLinkFlag.boolValue) {
                // NSDirectoryEnumerator won't recurse into symlinked directories
                continue;
            }
            
            NSNumber *aliasFlag = nil;
            [currentPathURL getResourceValue:&aliasFlag forKey:NSURLIsAliasFileKey error:NULL];
            
            if (aliasFlag.boolValue) {
                NSNumber *directoryFlag = nil;
                [currentPathURL getResourceValue:&directoryFlag forKey:NSURLIsDirectoryKey error:NULL];

                // Some DMGs have symlinks into /Applications! That's no good!
                if (directoryFlag.boolValue) {
                    [dirEnum skipDescendents];
                }
                
                continue;
            }
        }
        
        NSString *currentFilename = [currentFile lastPathComponent];
#if SPARKLE_BUILD_PACKAGE_SUPPORT
        NSString *currentExtension = [currentFile pathExtension];
        NSString *currentFilenameNoExtension = [currentFilename stringByDeletingPathExtension];
#endif
        if (SUFilenameMatchesAnyName(currentFilename, bundleFileNames)) // We found one!
        {
#if SPARKLE_BUILD_PACKAGE_SUPPORT
            isPackage = NO;
#endif
            newAppDownloadPath = currentPath;
            break;
#if SPARKLE_BUILD_PACKAGE_SUPPORT
        } else if ([currentExtension isEqualToString:@"pkg"] ||
                   [currentExtension isEqualToString:@"mpkg"]) {
            if (SUFilenameMatchesAnyName(currentFilenameNoExtension, hostNames)) {
                isPackage = YES;
                newAppDownloadPath = currentPath;
                break;
            } else {
                // Remember any other non-matching packages we have seen should we need to use one of them as a fallback.
                fallbackPackagePath = currentPath;
            }
#endif
        } else {
            // Try matching on bundle identifiers in case the user has changed the name of the host app
            NSBundle *incomingBundle = [NSBundle bundleWithPath:currentPath];
            NSString *hostBundleIdentifier = host.bundle.bundleIdentifier;
            if (incomingBundle && [incomingBundle.bundleIdentifier isEqualToString:hostBundleIdentifier]) {
#if SPARKLE_BUILD_PACKAGE_SUPPORT
                isPackage = NO;
#endif
                newAppDownloadPath = currentPath;
                break;
            }
        }
    }

#if SPARKLE_BUILD_PACKAGE_SUPPORT
    // We don't have a valid path. Try to use the fallback package.

    if (newAppDownloadPath == nil && fallbackPackagePath != nil) {
        isPackage = YES;
        newAppDownloadPath = fallbackPackagePath;
    }

    if (isPackage) {
        // Guided (or now "normal") installs used to be opt-in (i.e, Sparkle would detect foo.sparkle_guided.pkg or foo.sparkle_guided.mpkg),
        // Interactive installs are no longer supported, so isGuided = NO will later turn into an error
        
        // foo.app -> foo.sparkle_interactive.pkg or foo.sparkle_interactive.mpkg
        if ([[[newAppDownloadPath stringByDeletingPathExtension] pathExtension] isEqualToString:@"sparkle_interactive"]) {
            isGuided = NO;
        }
    }

    if (isPackagePtr)
        *isPackagePtr = isPackage;
    if (isGuidedPtr)
        *isGuidedPtr = isGuided;
    
#endif

    if (!newAppDownloadPath) {
        SULog(SULogLevelError, @"Searched %@ for {%@}.(app%@) or bundle identifier %@", inUpdateFolder, [hostNames.array componentsJoinedByString:@", "],
#if SPARKLE_BUILD_PACKAGE_SUPPORT
              @"|pkg"
#else
              @""
#endif
              , host.bundle.bundleIdentifier);
    }
    return newAppDownloadPath;
}
```

要点：

1. `installSourcePathInUpdateFolder:forHost:...`（L35）先按宿主 Info.plist 中声明的所有应用名（`infoDictionaryNames`）加上宿主 bundle 扩展名生成候选文件名集合（L44-54），再枚举更新解压目录（L61）。
2. 枚举时忽略所有符号链接（L66-75）；对别名文件（macOS alias）若指向目录则跳过其后代，否则跳过该文件（L77-91），注释提到某些 DMG 内含指向 `/Applications` 的符号链接，不能信任。
3. 若文件名匹配候选集合，直接作为应用更新源（L98-104）；启用包支持时，若扩展名为 `pkg`/`mpkg` 且去扩展名后匹配候选名，作为安装包源；不匹配的包记录为回退候选（L105-116）；否则尝试按路径读取 `NSBundle` 并比较 bundle identifier 是否与宿主相同（L117-127）。
4. 没找到应用源但有回退包时使用回退包（L134-137）；若选中的是名称带 `.sparkle_interactive` 的包，则把 `isGuided` 置为 `NO`（L139-147，注释说明交互式安装已不再支持，后续会转为错误）。通过输出参数返回是否是安装包与是否引导安装（L149-153）；找不到时记录搜索日志并返回 `nil`（L156-165）。

### 7.2 `SUPlainInstaller` 的跨卷搬运、原子交换与回退

原文件 `Autoupdate/SUPlainInstaller.m` L128-321：

```objc
- (BOOL)startInstallationToURL:(NSURL *)installationURL fromUpdateAtURL:(NSURL *)newURL withHost:(SUHost *)host progressBlock:(nullable void(^)(double))progress error:(NSError * __autoreleasing *)error SPU_OBJC_DIRECT
{
    if (installationURL == nil || newURL == nil) {
        // this really shouldn't happen but just in case
        SULog(SULogLevelError, @"Failed to perform installation because either installation URL (%@) or new URL (%@) is nil", installationURL, newURL);
        if (error != NULL) {
            *error = [NSError errorWithDomain:SUSparkleErrorDomain code:SUInstallationError userInfo:@{ NSLocalizedDescriptionKey: @"Failed to perform installation because the paths to install at and from are not valid" }];
        }
        return NO;
    }

    if (progress) {
        progress(1/11.0);
    }

    SUFileManager *fileManager = [[SUFileManager alloc] init];

    // Update the access time of our entire application before moving it into a temporary directory
    // The system periodically cleans up files by looking at the mod & access times, so we have to make sure they're up to date
    // They could be potentially be preserved when archiving an application, but also an update could just be sitting on the system for a long time
    // before being installed
    if (!_newAndOldBundlesOnSameVolume) {
        NSError *accessTimeError = nil;
        if (![fileManager updateAccessTimeOfItemAtRootURL:newURL error:&accessTimeError]) {
            if (error != NULL) {
                NSMutableDictionary *userInfo = [NSMutableDictionary dictionaryWithDictionary:@{ NSLocalizedDescriptionKey: @"Failed to recursively update new application's modification time before moving into temporary directory" }];
                
                if (accessTimeError != nil) {
                    userInfo[NSUnderlyingErrorKey] = accessTimeError;
                }
                
                *error = [NSError errorWithDomain:SUSparkleErrorDomain code:SUInstallationError userInfo:userInfo];
            }
            
            return NO;
        }
    }
    
    NSURL *oldURL = [NSURL fileURLWithPath:host.bundlePath];
    if (oldURL == nil) {
        // this really shouldn't happen but just in case
        SULog(SULogLevelError, @"Failed to construct URL from bundle path: %@", host.bundlePath);
        if (error != NULL) {
            *error = [NSError errorWithDomain:SUSparkleErrorDomain code:SUInstallationError userInfo:@{ NSLocalizedDescriptionKey: @"Failed to perform installation because a path could not be constructed for the old installation" }];
        }
        return NO;
    }
    
    if (progress) {
        progress(2/11.0);
    }
    
    NSURL *tempNewDirectoryURL;
    if (!_newAndOldBundlesOnSameVolume) {
        // Create a temporary directory for our new app that resides on our destination's volume
        // We use oldURL here instead of installationURL because in the case of normalization, installationURL may not exist
        // And we don't want to use either of the URL's parent directories because the parent directory could be on a different volume
        tempNewDirectoryURL = [fileManager makeTemporaryDirectoryAppropriateForDirectoryURL:oldURL error:error];
        if (tempNewDirectoryURL == nil) {
            return NO;
        }
        
        _temporaryNewDirectory = tempNewDirectoryURL;
    } else {
        tempNewDirectoryURL = nil;
    }

    if (progress) {
        progress(3/11.0);
    }

    // Move the new app to our temporary directory if needed
    NSURL *newFinalURL;
    if (!_newAndOldBundlesOnSameVolume) {
        NSString *newURLLastPathComponent = newURL.lastPathComponent;
        newFinalURL = [tempNewDirectoryURL URLByAppendingPathComponent:newURLLastPathComponent];
        NSError *newTempMoveError = nil;
        if (![fileManager moveItemAtURL:newURL toURL:newFinalURL error:&newTempMoveError]) {
            if (error != NULL) {
                NSMutableDictionary *userInfo = [NSMutableDictionary dictionaryWithDictionary:@{ NSLocalizedDescriptionKey: [NSString stringWithFormat:@"Failed to move the new app from %@ to its temp directory at %@", newURL.path, newFinalURL.path] }];
                
                if (newTempMoveError != nil) {
                    userInfo[NSUnderlyingErrorKey] = newTempMoveError;
                }
                
                *error = [NSError errorWithDomain:SUSparkleErrorDomain code:SUInstallationError userInfo:userInfo];
            }
            return NO;
        }
    } else {
        newFinalURL = newURL;
    }

    if (progress) {
        progress(4/11.0);
    }
    
    if (!_newAndOldBundlesOnSameVolume) {
        // If we're updating a bundle on another volume, the install process can be pretty slow.
        // In this case let's get out of the way and skip the Gatekeeper scan
        [self _performInitialInstallationWithFileManager:fileManager oldBundleURL:oldURL newBundleURL:newFinalURL performGatekeeperScan:NO progressBlock:progress];
    }

    if (progress) {
        progress(9/11.0);
    }
    
    // First try swapping the application atomically
    NSError *swapError = nil;
    BOOL swappedApp;
    // If we can not safely perform an atomic swap, or if the app is normalized and the installation path differs, go through the old swap path
    if (!_canPerformSafeAtomicSwap || (SPARKLE_NORMALIZE_INSTALLED_APPLICATION_NAME && ![oldURL.path isEqual:installationURL.path])) {
        swappedApp = NO;
    } else {
        // We will be cleaning up the temporary directory later in -performCleanup:
        // We don't want to clean it up now because it can take some time
        swappedApp = [fileManager swapItemAtURL:installationURL withItemAtURL:newFinalURL error:&swapError];
    }
    
    if (!swappedApp) {
        // Otherwise swap out the old and new applications using the legacy path
        
        if (swapError != nil) {
            SULog(SULogLevelDefault, @"Invoking fallback from failing to replace original item with error: %@", swapError);
        }

        // Create a temporary directory for our old app that resides on its volume
        NSURL *tempOldDirectoryURL = [fileManager makeTemporaryDirectoryAppropriateForDirectoryURL:oldURL error:error];
        if (tempOldDirectoryURL == nil) {
            return NO;
        }
        
        _temporaryOldDirectory = tempOldDirectoryURL;

        if (progress) {
            progress(10/11.0);
        }
        
        NSString *oldURLFilename = oldURL.lastPathComponent;
        if (oldURLFilename == nil) {
            // this really shouldn't happen..
            SULog(SULogLevelError, @"Failed to retrieve last path component from old URL: %@", oldURL.path);
            if (error != NULL) {
                *error = [NSError errorWithDomain:SUSparkleErrorDomain code:SUInstallationError userInfo:@{ NSLocalizedDescriptionKey: @"Failed to perform installation because the last path component of the old installation URL could not be constructed." }];
            }
            return NO;
        }
        
        // Move the old app to the temporary directory
        NSURL *oldTempURL = [tempOldDirectoryURL URLByAppendingPathComponent:oldURLFilename];
        NSError *oldMoveError = nil;
        if (![fileManager moveItemAtURL:oldURL toURL:oldTempURL error:&oldMoveError]) {
            if (error != NULL) {
                NSMutableDictionary *userInfo = [NSMutableDictionary dictionaryWithDictionary:@{ NSLocalizedDescriptionKey: [NSString stringWithFormat:@"Failed to move the old app at %@ to a temporary location at %@", oldURL.path, oldTempURL.path] }];
                
                if (oldMoveError != nil) {
                    userInfo[NSUnderlyingErrorKey] = oldMoveError;
                }
                
                *error = [NSError errorWithDomain:SUSparkleErrorDomain code:SUInstallationError userInfo:userInfo];
            }
            return NO;
        }

        if (progress) {
            progress(10.5/11.0);
        }

        // Move the new app to its final destination
        NSError *installMoveError = nil;
        if (![fileManager moveItemAtURL:newFinalURL toURL:installationURL error:&installMoveError]) {
            if (error != NULL) {
                NSMutableDictionary *userInfo = [NSMutableDictionary dictionaryWithDictionary:@{ NSLocalizedDescriptionKey: [NSString stringWithFormat:@"Failed to move new app at %@ to final destination %@", newFinalURL.path, installationURL.path] }];
                
                if (installMoveError != nil) {
                    userInfo[NSUnderlyingErrorKey] = installMoveError;
                }
                
                *error = [NSError errorWithDomain:SUSparkleErrorDomain code:SUInstallationError userInfo:userInfo];
            }
            
            // Attempt to restore our old app back the way it was on failure
            [fileManager moveItemAtURL:oldTempURL toURL:oldURL error:NULL];
            
            return NO;
        }
    }

    if (progress) {
        progress(11/11.0);
    }

    return YES;
}
```

要点：

1. `startInstallationToURL:fromUpdateAtURL:withHost:progressBlock:error:`（L128）校验安装 URL 与新 bundle URL 非空（L130-137），更新进度到 1/11；若新旧 bundle 不在同一卷，先递归更新新 bundle 的访问时间，避免系统按旧访问时间清理其内容（L145-164）。
2. 进度 2/11 后，若跨卷则为新 bundle 在目标卷（以旧 bundle 路径为参照）创建临时目录，并把新 bundle 移入该临时目录（L180-219）；进度 4/11 后在跨卷场景下执行 `_performInitialInstallationWithFileManager:... performGatekeeperScan:NO`（L225-228），跳过 Gatekeeper 扫描以避免慢速安装；进度 9/11 后优先尝试原子交换（L235-245）：当不允许安全原子交换或规范化安装名导致安装路径与旧路径不同时走回退路径。
3. 回退路径先在旧 bundle 所在卷创建临时目录（L254-260），把旧应用移入临时目录（L276-290，进度 10/11、10.5/11），再把新应用移动到最终安装位置（L296-298）：移动失败时把旧应用移回原位置以便回滚（L309-310）并返回失败；成功则进度到 11/11 并返回成功（L316-320）。
4. `performInitialInstallation:`（L323）在安装前比较宿主版本与更新 bundle 的 `CFBundleVersion`：若更新版本缺失，或宿主版本严格高于更新版本（比较结果为 `NSOrderedDescending`），以 `SUDowngradeError` 拒绝，错误文本明确“为防止恶意降级，不允许降级安装”（L325-343）。随后才继续配置原子交换策略（L345 起）。

## 8. `sparkle-cli` 命令行接口

### 8.1 标志定义、用法与参数校验

原文件 `sparkle-cli/main.m` L14-178：

```objc
#define APPLICATION_FLAG "application"
#define DEFER_FLAG "defer-install"
#define VERBOSE_FLAG "verbose"
#define CHECK_NOW_FLAG "check-immediately"
#define GRANT_AUTOMATIC_CHECKING_FLAG "grant-automatic-checks"
#define SEND_PROFILE_FLAG "send-profile"
#define PROBE_FLAG "probe"
#define INTERACTIVE_FLAG "interactive"
#define FEED_URL_FLAG "feed-url"
#define CHANNELS_FLAG "channels"
#define ALLOW_MAJOR_UPGRADES_FLAG "allow-major-upgrades"
#define USER_AGENT_NAME "user-agent-name"

static void printUsage(char **argv)
{
    fprintf(stderr, "Usage: %s bundle [--%s app-path] [--%s] [--%s] [--%s chan1,chan2,…] [--%s feed-url] [--%s display-name] [--%s] [--%s] [--%s] [--%s] [--%s] [--%s]\n", argv[0], APPLICATION_FLAG, CHECK_NOW_FLAG, PROBE_FLAG, CHANNELS_FLAG, FEED_URL_FLAG, USER_AGENT_NAME, GRANT_AUTOMATIC_CHECKING_FLAG, SEND_PROFILE_FLAG, DEFER_FLAG, INTERACTIVE_FLAG, ALLOW_MAJOR_UPGRADES_FLAG, VERBOSE_FLAG);
    fprintf(stderr, "Description:\n");
    fprintf(stderr, "  Check if any new updates for a Sparkle supported bundle need to be installed.\n\n");
    fprintf(stderr, "  If any new updates need to be installed, the user application\n  is terminated and the update is installed immediately unless --%s\n  is specified. If the application was alive, then it will be relaunched after.\n\n", DEFER_FLAG);
    fprintf(stderr, "  To check if an update is available without installing, use --%s.\n\n", PROBE_FLAG);
    fprintf(stderr, "  if no updates are available now, or if the last update check was recently\n  (unless --%s is specified) then nothing is done.\n\n", CHECK_NOW_FLAG);
    fprintf(stderr, "  If update permission is requested and --%s is not\n  specified, then checking for updates is aborted.\n\n", GRANT_AUTOMATIC_CHECKING_FLAG);
    fprintf(stderr, "  Unless --%s is specified, this tool will not request for escalated\n  authorization. Alternatively, this tool can be run as root under an active user login\n  session, which will not require (and disallow) interaction.\n\n", INTERACTIVE_FLAG);
    fprintf(stderr, "  If --%s is specified, this tool will exit leaving a spawned process\n  for finishing the installation after the target application terminates.\n\n", DEFER_FLAG);
    fprintf(stderr, "  If update installation fails due to not having permission (e.g. from Gatekeeper) to replace the old bundle, an exit status of 8 is returned.\n");
    fprintf(stderr, "  Please specify --%s if you intend to use this tool in an automated way.\n", USER_AGENT_NAME);
    fprintf(stderr, "Options:\n");
    fprintf(stderr, " --%s\n    Path to the application to watch for termination and to relaunch.\n    If not provided, this is assumed to be the same as the bundle.\n", APPLICATION_FLAG);
    fprintf(stderr, " --%s\n    Immediately checks for updates to install.\n    Without this, updates are checked only when needed on a scheduled basis.\n", CHECK_NOW_FLAG);
    fprintf(stderr, " --%s\n    Probe for updates. Check if any updates are available but do not install.\n    An exit status of 0 is returned if a new update is available.\n", PROBE_FLAG);
    fprintf(stderr, " --%s\n    Allows probing and installing major upgrades. Without passing this, an exit\n    status of 2 is returned if a major upgrade is found.\n", ALLOW_MAJOR_UPGRADES_FLAG);
    fprintf(stderr, " --%s\n    List of allowed Sparkle channels to look for updates in. By default,\n    only the default channel is used.\n", CHANNELS_FLAG);
    fprintf(stderr, " --%s\n    URL for appcast feed. This URL will be used for the feed instead of the one\n    in the bundle's Info.plist or in the bundle's user defaults.\n", FEED_URL_FLAG);
    fprintf(stderr, " --%s\n    Display name that will be included as a part of the User-Agent string.\n    We encourage setting this so developers know what is querying their feed.\n    Otherwise, this value may be set and inferred automatically.\n", USER_AGENT_NAME);
    fprintf(stderr, " --%s\n    Allows prompting the user for an authorization dialog prompt if the\n    installer needs elevated privileges.\n    Without passing this, an exit status of 3 is returned if an update\n    requires user interaction. An exit status of 5 is returned\n    if the user cancels the authorization prompt.\n", INTERACTIVE_FLAG);
    fprintf(stderr, " --%s\n    If update permission is requested, this enables automatic update checks.\n    Note that this behavior may overwrite the user's defaults for the bundle.\n    This option has no effect if --%s is passed, or if the\n    user has replied to this request already, or if the developer configured\n    to skip it. Without passing this, an exit status of 6 is returned\n    if permission is needed.\n", GRANT_AUTOMATIC_CHECKING_FLAG, CHECK_NOW_FLAG);
    fprintf(stderr, " --%s\n    Choose to send system profile information if update permission is requested.\n    This option can only take effect if --%s is passed.\n", SEND_PROFILE_FLAG, GRANT_AUTOMATIC_CHECKING_FLAG);
    fprintf(stderr, " --%s\n    Defer installation until after the application terminates on its own. The\n    application will not be relaunched unless the installation is resumed later.\n", DEFER_FLAG);
    fprintf(stderr, " --%s\n    Enable verbose logging.\n", VERBOSE_FLAG);
}

int main(int argc, char **argv)
{
    @autoreleasepool
    {
        struct option longOptions[] = {
            {APPLICATION_FLAG, required_argument, NULL, 0},
            {CHANNELS_FLAG, required_argument, NULL, 0},
            {FEED_URL_FLAG, required_argument, NULL, 0},
            {USER_AGENT_NAME, required_argument, NULL, 0},
            {DEFER_FLAG, no_argument, NULL, 0},
            {VERBOSE_FLAG, no_argument, NULL, 0},
            {CHECK_NOW_FLAG, no_argument, NULL, 0},
            {GRANT_AUTOMATIC_CHECKING_FLAG, no_argument, NULL, 0},
            {SEND_PROFILE_FLAG, no_argument, NULL, 0},
            {PROBE_FLAG, no_argument, NULL, 0},
            {INTERACTIVE_FLAG, no_argument, NULL, 0},
            {ALLOW_MAJOR_UPGRADES_FLAG, no_argument, NULL, 0},
            {0, 0, 0, 0}
        };
        
        NSString *applicationPath = nil;
        NSString *feedURL = nil;
        NSString *userAgentName = nil;
        NSSet<NSString *> *channels = [NSSet set];
        BOOL deferInstall = NO;
        BOOL verbose = NO;
        BOOL checkForUpdatesNow = NO;
        BOOL grantAutomaticChecking = NO;
        BOOL sendProfile = NO;
        BOOL probeForUpdates = NO;
        BOOL interactive = NO;
        BOOL allowMajorUpgrades = NO;
        
        while (YES) {
            int optionIndex = 0;
            int choice = getopt_long(argc, argv, "", longOptions, &optionIndex);
            if (choice == -1) {
                break;
            }
            switch (choice) {
                case 0:
                    if (strcmp(APPLICATION_FLAG, longOptions[optionIndex].name) == 0) {
                        assert(optarg != NULL);
                        
                        applicationPath = [[NSString alloc] initWithUTF8String:optarg];
                        if (applicationPath == nil) {
                            printUsage(argv);
                            return EXIT_FAILURE;
                        }
                    } else if (strcmp(FEED_URL_FLAG, longOptions[optionIndex].name) == 0) {
                        assert(optarg != NULL);
                        
                        feedURL = [[NSString alloc] initWithUTF8String:optarg];
                        if (feedURL == nil) {
                            printUsage(argv);
                            return EXIT_FAILURE;
                        }
                    } else if (strcmp(USER_AGENT_NAME, longOptions[optionIndex].name) == 0) {
                        assert(optarg != NULL);
                        
                        userAgentName = [[NSString alloc] initWithUTF8String:optarg];
                        if (userAgentName == nil) {
                            printUsage(argv);
                            return EXIT_FAILURE;
                        }
                    } else if (strcmp(CHANNELS_FLAG, longOptions[optionIndex].name) == 0) {
                        assert(optarg != NULL);
                        
                        NSString *channelsString = [[NSString alloc] initWithUTF8String:optarg];
                        if (channelsString == nil) {
                            printUsage(argv);
                            return EXIT_FAILURE;
                        }
                        
                        if (channelsString.length > 0) {
                            channels = [NSSet setWithArray:[channelsString componentsSeparatedByString:@","]];
                        }
                    } else if (strcmp(DEFER_FLAG, longOptions[optionIndex].name) == 0) {
                        deferInstall = YES;
                    } else if (strcmp(VERBOSE_FLAG, longOptions[optionIndex].name) == 0) {
                        verbose = YES;
                    } else if (strcmp(CHECK_NOW_FLAG, longOptions[optionIndex].name) == 0) {
                        checkForUpdatesNow = YES;
                    } else if (strcmp(GRANT_AUTOMATIC_CHECKING_FLAG, longOptions[optionIndex].name) == 0) {
                        grantAutomaticChecking = YES;
                    } else if (strcmp(SEND_PROFILE_FLAG, longOptions[optionIndex].name) == 0) {
                        sendProfile = YES;
                    } else if (strcmp(PROBE_FLAG, longOptions[optionIndex].name) == 0) {
                        probeForUpdates = YES;
                    } else if (strcmp(INTERACTIVE_FLAG, longOptions[optionIndex].name) == 0) {
                        interactive = YES;
                    } else if (strcmp(ALLOW_MAJOR_UPGRADES_FLAG, longOptions[optionIndex].name) == 0) {
                        allowMajorUpgrades = YES;
                    }
                case ':':
                    break;
                case '?':
                    printUsage(argv);
                    return EXIT_FAILURE;
                default:
                    abort();
            }
        }
        
        if (optind >= argc) {
            printUsage(argv);
            return EXIT_FAILURE;
        }
        
        NSString *updatePath = [[NSString alloc] initWithUTF8String:argv[optind]];
        if (updatePath == nil) {
            printUsage(argv);
            return EXIT_FAILURE;
        }
        
        if (probeForUpdates && (applicationPath != nil || deferInstall || checkForUpdatesNow || interactive)) {
            fprintf(stderr, "Error: --%s does not work together with --%s, --%s, --%s, --%s\n", PROBE_FLAG, APPLICATION_FLAG, DEFER_FLAG, CHECK_NOW_FLAG, INTERACTIVE_FLAG);
            return EXIT_FAILURE;
        }
        
        if (interactive && geteuid() == 0) {
            fprintf(stderr, "Error: --%s is not supported when running as root\n", INTERACTIVE_FLAG);
            return EXIT_FAILURE;
        }
```

要点：

1. 标志宏定义（L14-25）覆盖应用路径、延迟安装、详细日志、立即检查、授予自动检查、发送档案、探测、交互、feed URL、渠道、允许主要升级与自定义 User-Agent 名称。`printUsage`（L27-53）说明工具用途与退出状态约定：探测到可用更新返回 0，探测到主要升级但未允许时返回 2，需要用户交互而缺 `--interactive` 返回 3，用户取消授权返回 5，需要更新权限而缺 `--grant-automatic-checks` 返回 6，因权限无法替换旧 bundle 返回 8（L33-53）。
2. 参数解析（L100-178）逐项处理 `--feed-url`、`--user-agent-name`、逗号分隔的 `--channels`、`--defer-install`、`--verbose`、`--check-immediately`、`--grant-automatic-checks`、`--send-profile`、`--probe`、`--interactive`、`--allow-major-upgrades` 等标志（L100-148）；解析结束后要求至少有一个位置参数作为待处理 bundle 路径（L159-168）。
3. 约束检查：`--probe` 不能与 `--application`、`--defer-install`、`--check-immediately`、`--interactive` 同时使用（L170-173）；`--interactive` 不允许以 root 身份运行（L175-178）。后续构造权限响应并驱动更新器（L180 起），本页未节选。
