# 注释 01：更新器启动、配置校验、调度周期与 Appcast 地址

本注释静态阅读 Sparkle 2.11.0 的更新器骨架：`SPUUpdater` 如何在主线程启动、校验 XPC 服务与公钥配置、处理更新权限提示、按上次检查时间与续装更新状态安排下一次检查、在后台检查与用户主动检查之间选择不同驱动，并把 Appcast 地址、代理参数与系统档案拼装成最终请求 URL；`SPUUpdaterSettings` 的默认间隔与 UserDefaults 监听、`SPUUpdaterTimer` 的挂钟计时、`SPUStandardUpdaterController` 的启动失败提示以及 `SUSystemProfiler` 的采集字段也一并拆解。

固定上游：

- `sparkle-project/Sparkle`，标签 `2.11.0`，提交 `bef2743ccad93e1c04e70c44cd80252d90d2637f`，许可 MIT（仓库根 `LICENSE`，另附 bsdiff、sais-lite、Ed25519 与 `SUSignatureVerifier.m` 等第三方许可条款），取得日期 2026-12-21。

原文件（路径相对归档根 `上游原文/Sparkle-2.11.0/`，原文见 [`../上游原文/Sparkle-2.11.0/LICENSE`](../上游原文/Sparkle-2.11.0/LICENSE) 所在目录）：

- `Sparkle/SPUUpdater.m`（本页节选）
- `Sparkle/SPUUpdaterSettings.m`（本页节选）
- `Sparkle/SPUUpdaterTimer.m`（本页节选）
- `Sparkle/SPUStandardUpdaterController.m`（本页节选）
- `Sparkle/SUSystemProfiler.m`（本页节选）

对应主文章节：第 2 章（整体架构与数据流）、第 3 章（更新器配置、启动与调度周期）、第 4 章（Appcast 拉取、解析与更新选择）、第 12 章（更新驱动的分层与状态机）、第 13 章（工程接口、签名工具与检测运营）。

说明：代码块为上游原文逐行节选（已去掉行尾回车符），未改动代码字符；中文说明写在代码块后的条目里。行号均指固定提交中 `Sparkle-2.11.0/` 下的原文件行号，不是本页行号。少数上游行含遗留标记注释或特殊注释起始串，本页节选已避开这些行；正文如需提及，只作文字说明，不复制该行。全部判断来自静态阅读，未安装、编译、签名、启动或运行 Sparkle、任何 XPC 服务、更新器工具或 Appcast。

---

## 1. 启动入口与配置校验

### 1.1 主线程约束、重复启动与延迟进入周期

原文件 `Sparkle/SPUUpdater.m` L148-193：

```objc
- (BOOL)startUpdater:(NSError * __autoreleasing *)error
{
    if (![NSThread isMainThread]) {
        if (error != NULL) {
            *error = [NSError errorWithDomain:SUSparkleErrorDomain code:SUInvalidUpdaterError userInfo:@{ NSLocalizedDescriptionKey: @"-[SPUUpdater startUpdater:] must be called on the main thread]"}];
        }
        return NO;
    }
    
    if (_startedUpdater) {
        return YES;
    }
    
    if (![self checkIfConfiguredProperlyAndRequireFeedURL:NO validateXPCServices:YES error:error]) {
        return NO;
    }
    
    if ([_userDriver respondsToSelector:@selector(resetTimeSinceOpportuneUpdateNotice)]) {
        [(id<SPUGentleUserDriverReminders>)_userDriver resetTimeSinceOpportuneUpdateNotice];
    }
    
    _startedUpdater = YES;
    [self setCanCheckForUpdates:YES];
    
    [NSNotificationCenter.defaultCenter addObserver:self selector:@selector(updateAutomaticCheckSettingChanged:) name:SUUpdateAutomaticCheckSettingChangedNotification object:nil];
    
    // Start updater on next update cycle so we make sure the application invoking the updater is ready
    // This also gives the developer a cycle to check for updates before Sparkle's update cycle scheduler kicks in
    dispatch_async(dispatch_get_main_queue(), ^{
        // Check if legacy/deprecated feed URL from user defaults is being used
        // We perform this check one runloop cycle after starting the updater to give the developer
        // a chance to call -clearFeedURLFromUserDefaults before this warning can show up
        if (self->_updatingMainBundle) {
            NSString *appcastUserDefaultsString = [self->_host objectForUserDefaultsKey:SUFeedURLKey ofClass:NSString.class];
            if (appcastUserDefaultsString != nil) {
                SULog(SULogLevelError, @"Warning: A feed URL was found stored in user defaults for %@. This was likely set using -[SPUUpdater setFeedURL:] which is deprecated. Please migrate away from using this API and call -[SPUUpdater clearFeedURLFromUserDefaults] to remove any stored defaults, otherwise Sparkle may continue to use the feed stored from the defaults. If the feed url was set via a defaults write command for testing purposes, then please ignore this warning.", self->_host.name);
            }
        }
        
        if (!self->_sessionInProgress) {
            [self startUpdateCycle];
        }
    });
    
    return YES;
}
```

要点：

1. `startUpdater:`（L148）先检查 `[NSThread isMainThread]`，不在主线程时直接返回 `NO` 并在 `error` 中写入 `SUInvalidUpdaterError`；随后用实例变量 `_startedUpdater` 保证重复调用直接返回 `YES`，不重复注册观察者或启动第二个周期。
2. 启动阶段调用 `checkIfConfiguredProperlyAndRequireFeedURL:NO validateXPCServices:YES`（L161），此时不强制要求 feed URL 已配置，但会完整校验 XPC 服务与公钥；校验失败即返回 `NO`，调用方（标准控制器）负责提示。
3. 校验通过后重置用户驱动的“合适更新提示”计时（若用户驱动实现 `resetTimeSinceOpportuneUpdateNotice`），置 `_startedUpdater = YES`、允许检查更新，并监听 `SUUpdateAutomaticCheckSettingChangedNotification` 以便用户修改自动检查偏好后重新同步。
4. 真正的周期启动被 `dispatch_async` 延迟到下一个主队列回合（L176-190），注释说明这是为了等待调用方应用完成初始化，并给开发者一个在开源周期开始前调用 `clearFeedURLFromUserDefaults` 的机会。延迟块中还检查主 bundle 更新场景下 UserDefaults 里是否残留 `SUFeedURLKey`，若存在则打印迁移警告（L180-185），否则才在无会话进行时调用 `startUpdateCycle`。

### 1.2 XPC 服务启用与嵌入位置校验

原文件 `Sparkle/SPUUpdater.m` L234-267：

```objc
    if (validateXPCServices) {
        // Check that all enabled XPC Services are embedded
        NSArray<NSString *> *xpcServiceIDs = @[@INSTALLER_LAUNCHER_NAME, @DOWNLOADER_NAME, @INSTALLER_CONNECTION_NAME, @INSTALLER_STATUS_NAME];
        NSArray<NSString *> *xpcServiceEnabledKeys = @[SUEnableInstallerLauncherServiceKey, SUEnableDownloaderServiceKey, SUEnableInstallerConnectionServiceKey, SUEnableInstallerStatusServiceKey];
        NSUInteger xpcServiceCount = xpcServiceIDs.count;
        
        for (NSUInteger xpcServiceIndex = 0; xpcServiceIndex < xpcServiceCount; xpcServiceIndex++) {
            NSString *xpcServiceEnabledKey = xpcServiceEnabledKeys[xpcServiceIndex];
            NSString *xpcServiceBundleName = [xpcServiceIDs[xpcServiceIndex] stringByAppendingPathExtension:@"xpc"];
            
            if ([mainBundleHost boolForInfoDictionaryKey:xpcServiceEnabledKey]) {
                NSURL *xpcServiceBundleURL = [[_sparkleBundle.bundleURL URLByAppendingPathComponent:@"XPCServices"] URLByAppendingPathComponent:xpcServiceBundleName];
                
                if (![xpcServiceBundleURL checkResourceIsReachableAndReturnError:NULL]) {
                    if (error != NULL) {
                        *error = [NSError errorWithDomain:SUSparkleErrorDomain code:SUInvalidUpdaterError userInfo:@{ NSLocalizedDescriptionKey: [NSString stringWithFormat:@"XPC Service is enabled (%@) but does not exist: %@", xpcServiceEnabledKey, xpcServiceBundleURL.path] }];
                    }
                    
                    return NO;
                }
            }
            
            // Make sure the app isn't bundling XPC Services directly
            NSURL *mainBundleXPCServiceURL = [[[mainBundleHost.bundle.bundleURL URLByAppendingPathComponent:@"Contents"] URLByAppendingPathComponent:@"XPCServices"] URLByAppendingPathComponent:xpcServiceBundleName];
            
            if ([mainBundleXPCServiceURL checkResourceIsReachableAndReturnError:NULL]) {
                if (error != NULL) {
                    *error = [NSError errorWithDomain:SUSparkleErrorDomain code:SUInvalidUpdaterError userInfo:@{ NSLocalizedDescriptionKey: [NSString stringWithFormat:@"XPC Service (%@) must be in the Sparkle framework, not in the application bundle (%@). Please visit https://sparkle-project.org/documentation/sandboxing/ for up to date Sandboxing instructions.", xpcServiceBundleName, mainBundleXPCServiceURL.path] }];
                }
                
                return NO;
            }
        }
    }
```

要点：

1. 四个 XPC 服务名与四个 Info.plist 开关一一对应：`SUEnableInstallerLauncherServiceKey`、`SUEnableDownloaderServiceKey`、`SUEnableInstallerConnectionServiceKey`、`SUEnableInstallerStatusServiceKey`（L236-237）。若开关在主 bundle 的 Info.plist 中为真，则要求 Sparkle.framework 内 `XPCServices/<服务名>.xpc` 存在（L244-253），否则返回 `SUInvalidUpdaterError`。
2. 同一段逻辑还反向检查主应用 bundle 的 `Contents/XPCServices` 下是否直接嵌入了同名服务（L257-264），若存在即报错并提示沙盒迁移文档。这个检查把“服务应随框架分发、不得被应用复制到自身 bundle”的约束固化在启动期，避免签名或更新安装时出现 服务查找与替换对象不一致的情况。
3. 该校验只在启动时执行（`startUpdater` 传入 `YES`），后续每次驱动检查配置时传入 `NO`（见 5.1 节 L888），避免每次检查都做资源可达性探测。

### 1.3 EdDSA 公钥有效性与无密钥拒绝

原文件 `Sparkle/SPUUpdater.m` L334-361：

```objc
    // Don't allow invalid EdDSA public keys
    if (publicKeys.ed25519PubKeyStatus == SUSigningInputStatusInvalid) {
        if (error != NULL) {
            *error = [NSError errorWithDomain:SUSparkleErrorDomain code:SUNoPublicDSAFoundError userInfo:@{ NSLocalizedDescriptionKey: [NSString stringWithFormat:@"The EdDSA public key is not valid for %@.", hostName] }];
        }
        return NO;
    }

    if (!hasAnyPublicKey) {
        if ((feedURL != nil && !servingOverHttps) || ![SUCodeSigningVerifier bundleAtURLIsCodeSigned:[[self hostBundle] bundleURL]]) {
            if (error != NULL) {
                *error = [NSError errorWithDomain:SUSparkleErrorDomain code:SUNoPublicDSAFoundError userInfo:@{ NSLocalizedDescriptionKey: [NSString stringWithFormat:@"For security reasons, updates need to be signed with an EdDSA key for %@. Visit Sparkle's documentation for more information.", hostName] }];
            }
            return NO;
        } else {
            BOOL verifyBeforeExtraction = [_host boolForInfoDictionaryKey:SUVerifyUpdateBeforeExtractionKey];
            
            if (verifyBeforeExtraction) {
                if (error != NULL) {
                    *error = [NSError errorWithDomain:SUSparkleErrorDomain code:SUNoPublicDSAFoundError userInfo:@{ NSLocalizedDescriptionKey: [NSString stringWithFormat:@"For security reasons, updates need to be signed with an EdDSA key because %@ is specified for %@. Visit Sparkle's documentation for more information.", SUVerifyUpdateBeforeExtractionKey, hostName] }];
                }
                return NO;
            } else if (_updatingMainBundle && !_loggedNoSecureKeyWarning) {
                SULog(SULogLevelError, @"Error: Serving updates without an EdDSA key and only using Apple Code Signing is deprecated and may be unsupported in a future release. Visit Sparkle's documentation for more information: https://sparkle-project.org/documentation/#3-segue-for-security-concerns");
                
                _loggedNoSecureKeyWarning = YES;
            }
        }
```

要点：

1. 公钥对象 `SUPublicKeys` 把 Ed25519 公钥状态分为缺省、无效、存在三态；只要状态为 `SUSigningInputStatusInvalid` 就立即拒绝启动（L335-340），错误码沿用 `SUNoPublicDSAFoundError`，错误文本指明 EdDSA 公钥无效。
2. 当宿主应用完全没有任何公钥（`hasAnyPublicKey` 为假，L342）时，若 feed URL 非 HTTPS，或应用 bundle 未进行代码签名，直接拒绝启动（L343-348）。其余情形：若 Info.plist 开启了 `SUVerifyUpdateBeforeExtraction`，同样因缺少 EdDSA 公钥而拒绝（L349-355）；否则只是记录“仅依赖 Apple 代码签名已弃用”的错误级日志（L356-360），保留启动能力。
3. 若存在公钥但没有可用的 Ed25519 公钥（即只配置了旧 DSA 公钥，L362 起），在更新主 bundle 时也会以 `SUNoPublicDSAFoundError` 拒绝，提示迁移到 EdDSA；这段代码与 `SUSignatureVerifier` 的 DSA 兼容分支共同构成从 DSA 向 EdDSA 迁移的启动期约束。

## 2. 更新权限提示与周期启动

### 2.1 `startUpdateCycle` 的提示判定与回复处理

原文件 `Sparkle/SPUUpdater.m` L426-494：

```objc
- (void)startUpdateCycle SPU_OBJC_DIRECT
{
    BOOL shouldPrompt = NO;
    BOOL hasLaunchedBefore = [_host boolForUserDefaultsKey:SUHasLaunchedBeforeKey];

    id<SPUUpdaterDelegate> delegate = _delegate;
    
    // If the user has been asked about automatic checks or the developer has overridden the setting, don't bother prompting
    // When the user answers to the permission prompt, this will be set to either @YES or @NO instead of nil
    if ([_host boolNumberForKey:SUEnableAutomaticChecksKey] != nil) {
        shouldPrompt = NO;
    }
    // Does the delegate want to take care of the logic for when we should ask permission to update?
    else if ([delegate respondsToSelector:@selector((updaterShouldPromptForPermissionToCheckForUpdates:))]) {
        shouldPrompt = [delegate updaterShouldPromptForPermissionToCheckForUpdates:self];
    }
    else {
        // We wait until the second launch of the updater for this host bundle, unless explicitly overridden via SUPromptUserOnFirstLaunchKey.
        shouldPrompt = hasLaunchedBefore || [_host boolForInfoDictionaryKey:SUPromptUserOnFirstLaunchKey];
    }
    
    if (!hasLaunchedBefore) {
        [_host setBool:YES forUserDefaultsKey:SUHasLaunchedBeforeKey];
    }

    if (shouldPrompt) {
        NSArray<NSDictionary<NSString *, NSString *> *> *profileInfo = self.systemProfileArray;
        // Always say we're sending the system profile here so that the delegate displays the parameters it would send.
        if ([delegate respondsToSelector:@selector((feedParametersForUpdater:sendingSystemProfile:))]) {
            NSArray *feedParameters = [delegate feedParametersForUpdater:self sendingSystemProfile:YES];
            if (feedParameters != nil) {
                profileInfo = [profileInfo arrayByAddingObjectsFromArray:feedParameters];
            }
        }
        
        SPUUpdatePermissionRequest *updatePermissionRequest = [[SPUUpdatePermissionRequest alloc] initWithSystemProfile:profileInfo];
        
        _showingPermissionRequest = YES;
        [self setSessionInProgress:YES];
        
        BOOL canShowUserDriverInFocusDuringPermissionPrompt = [_userDriver respondsToSelector:@selector(showUpdateInFocus)];
        [self setCanCheckForUpdates:canShowUserDriverInFocusDuringPermissionPrompt];
        
        __weak __typeof__(self) weakSelf = self;
        [_userDriver showUpdatePermissionRequest:updatePermissionRequest reply:^(SUUpdatePermissionResponse *response) {
            dispatch_async(dispatch_get_main_queue(), ^{
                __typeof__(self) strongSelf = weakSelf;
                if (strongSelf != nil) {
                    [strongSelf setSessionInProgress:NO];
                    strongSelf->_showingPermissionRequest = NO;
                    
                    [strongSelf updatePermissionRequestFinishedWithResponse:response];
                    
                    if (!canShowUserDriverInFocusDuringPermissionPrompt) {
                        [strongSelf setCanCheckForUpdates:YES];
                    }
                    
                    // Schedule checks, but make sure we ignore the delayed call from KVO
                    [strongSelf resetUpdateCycle];
                }
            });
        }];
        
        // We start the update checks and register as observer for changes after the prompt finishes
    } else {
        // We check if the user's said they want updates, or they haven't said anything, and the default is set to checking.
        [self scheduleNextUpdateCheckFiringImmediately:NO usingCurrentDate:YES];
    }
}
```

要点：

1. `startUpdateCycle`（L426）先读取 `hasLaunchedBefore`（`SUHasLaunchedBeforeKey`）并决定是否需要弹出自动检查权限提示：若 `SUEnableAutomaticChecksKey` 已有显式布尔值（用户回答过或开发者写了偏好），不提示；否则若委托实现 `updaterShouldPromptForPermissionToCheckForUpdates:`，以委托返回值为准；否则默认等待到第二次启动才提示，除非 Info.plist 设置了 `SUPromptUserOnFirstLaunchKey`（L443-445）。
2. 首次运行时写入 `SUHasLaunchedBeforeKey`（L447-449）。需要提示时，构造用于提示的系统档案：先取 `self.systemProfileArray`，再合并委托的 `feedParametersForUpdater:sendingSystemProfile:` 参数（此处强制传 `YES`，以便委托展示其将发送的字段，L452-459），组成 `SPUUpdatePermissionRequest`。
3. 提示期间 `_showingPermissionRequest = YES`、`sessionInProgress = YES`，只有当用户驱动支持 `showUpdateInFocus` 时才保持“可检查更新”为真。回复回调在主队列执行：结束会话与提示标记，调用 `updatePermissionRequestFinishedWithResponse:`，恢复 `canCheckForUpdates`，最后调用 `resetUpdateCycle` 按新偏好重新安排检查（L470-487）。若不提示，则直接以 `usingCurrentDate:YES` 调用调度方法（L492）。

## 3. 下一次检查调度与续装更新间隔

### 3.1 `scheduleNextUpdateCheckFiringImmediately` 的间隔计算

原文件 `Sparkle/SPUUpdater.m` L531-620：

```objc
- (void)scheduleNextUpdateCheckFiringImmediately:(BOOL)firingImmediately usingCurrentDate:(BOOL)usingCurrentDate SPU_OBJC_DIRECT
{
    [_updaterTimer invalidate];
    
    id<SPUUpdaterDelegate> delegate = _delegate;
    if (!firingImmediately && ![self automaticallyChecksForUpdates]) {
        if ([delegate respondsToSelector:@selector(updaterWillNotScheduleUpdateCheck:)]) {
            [delegate updaterWillNotScheduleUpdateCheck:self];
        }
        return;
    }
    
    if (firingImmediately) {
        [self _checkForUpdatesInBackground];
    } else {
        // This may not return the same update check interval as the developer has configured
        // Notably it may differ when we have an update that has been already downloaded and needs to resume,
        // as well as if that update is marked critical or not
        void (^retrieveNextUpdateCheckInterval)(void (^)(NSTimeInterval)) = ^(void (^completionHandler)(NSTimeInterval)) {
            NSString *hostBundleIdentifier = self->_host.bundle.bundleIdentifier;
            assert(hostBundleIdentifier != nil);
            [SPUProbeInstallStatus probeInstallerUpdateItemForHostBundleIdentifier:hostBundleIdentifier completion:^(SPUInstallationInfo * _Nullable installationInfo) {
                dispatch_async(dispatch_get_main_queue(), ^{
                    NSTimeInterval regularCheckInterval = [self updateCheckInterval];
                    NSTimeInterval impatientCheckInterval = [self->_updaterSettings impatientUpdateCheckInterval];
                    if (installationInfo == nil) {
                        // Proceed as normal if there's no resumable updates
                        completionHandler(regularCheckInterval);
                    } else {
                        if ([installationInfo.appcastItem isCriticalUpdate] || [installationInfo.appcastItem isInformationOnlyUpdate]) {
                            completionHandler(MIN(regularCheckInterval, impatientCheckInterval));
                        } else {
                            completionHandler(MAX(regularCheckInterval, impatientCheckInterval));
                        }
                    }
                });
            }];
        };
        
        self.canCheckForUpdates = NO;
        self.sessionInProgress = YES;
        
        retrieveNextUpdateCheckInterval(^(NSTimeInterval updateCheckInterval) {
            [self setCanCheckForUpdates:YES];
            [self setSessionInProgress:NO];
            
            // This callback is asynchronous, so the timer may be set. Invalidate to make sure it isn't.
            [self->_updaterTimer invalidate];
            
            NSTimeInterval intervalSinceCheck;
            if (usingCurrentDate) {
                // How long has it been since last we checked for an update?
                NSDate *lastCheckDate = [self lastUpdateCheckDate];
                if (!lastCheckDate) { lastCheckDate = [NSDate distantPast]; }
                intervalSinceCheck = [[NSDate date] timeIntervalSinceDate:lastCheckDate];
                if (intervalSinceCheck < 0) {
                    // Last update check date is in the future and bogus, so reset it to current date
                    [self updateLastUpdateCheckDate];
                    
                    intervalSinceCheck = 0;
                }
            } else {
                intervalSinceCheck = 0;
            }
            
            NSTimeInterval minimumUpdateCheckInterval = self->_updaterSettings.minimumUpdateCheckInterval;
            
            // Now we want to figure out how long until we check again.
            if (updateCheckInterval < minimumUpdateCheckInterval)
                updateCheckInterval = minimumUpdateCheckInterval;
            if (intervalSinceCheck < updateCheckInterval) {
                NSTimeInterval delayUntilCheck = (updateCheckInterval - intervalSinceCheck); // It hasn't been long enough.
                if ([delegate respondsToSelector:@selector(updater:willScheduleUpdateCheckAfterDelay:)]) {
                    [delegate updater:self willScheduleUpdateCheckAfterDelay:delayUntilCheck];
                }
                
                if ([self->_userDriver respondsToSelector:@selector(logGentleScheduledUpdateReminderWarningIfNeeded)]) {
                    [(id<SPUGentleUserDriverReminders>)self->_userDriver logGentleScheduledUpdateReminderWarningIfNeeded];
                }
                
                uint64_t leewayUpdateCheckInterval = self->_updaterSettings.leewayUpdateCheckInterval;
                
                [self->_updaterTimer startAndFireAfterDelay:delayUntilCheck leewayUpdateCheckInterval:leewayUpdateCheckInterval];
            } else {
                // We're overdue! Run one now.
                [self _checkForUpdatesInBackground];
            }
        });
    }
}
```

要点：

1. 方法首先使 `_updaterTimer` 失效（L533）；非立即模式且 `automaticallyChecksForUpdates` 为假时通知委托 `updaterWillNotScheduleUpdateCheck:` 后返回（L536-541）。立即模式直接进入后台检查（L543-544）。
2. 非立即模式通过 `SPUProbeInstallStatus probeInstallerUpdateItemForHostBundleIdentifier:` 探测是否存在已下载待续装更新（L549-567）。没有可续装项时使用常规检查间隔；有续装项时，若该项为 critical 或 informational，取常规间隔与 impatient 间隔的较小值（`MIN`），否则取较大值（`MAX`）（L560-564）。这解释了“已自动下载但用户长期不退出的应用何时再次提醒”的调度差异。
3. 回调中重新使计时器失效，计算距上次检查的时长：若上次检查时间缺失则视为久远过去；若时间在未来（时钟回拨等异常）则重置为当前时间并把间隔视为 0（L580-594）。
4. 最终间隔先与 `minimumUpdateCheckInterval` 取大（L599-600）。若距上次检查还没达到该间隔，则通知委托 `updater:willScheduleUpdateCheckAfterDelay:`、调用用户驱动的温和提醒日志、读取 `leewayUpdateCheckInterval` 并启动计时器（L601-613）；若已逾期则立即进入后台检查（L614-617）。

## 4. 后台检查、用户主动检查与驱动选择

### 4.1 后台检查前探测安装器并选择驱动

原文件 `Sparkle/SPUUpdater.m` L631-671：

```objc
- (void)_checkForUpdatesInBackground SPU_OBJC_DIRECT
{
    [self setSessionInProgress:YES];
    [self setCanCheckForUpdates:NO];
    
    // We don't want the probe check to act on the driver if the updater is going near death
    __weak __typeof__(self) weakSelf = self;
    
    NSString *hostBundleIdentifier = _host.bundle.bundleIdentifier;
    assert(hostBundleIdentifier != nil);
    [SPUProbeInstallStatus probeInstallerInProgressForHostBundleIdentifier:hostBundleIdentifier completion:^(BOOL installerIsRunning) {
        dispatch_async(dispatch_get_main_queue(), ^{
            __typeof__(self) strongSelf = weakSelf;
            if (strongSelf == nil) {
                return;
            }
            
            id<SPUUpdaterDelegate> delegate = strongSelf->_delegate;
            id <SPUUpdateDriver> updateDriver;
            if (!installerIsRunning && [strongSelf automaticallyDownloadsUpdates] && strongSelf->_resumableUpdate == nil) {
                updateDriver =
                [[SPUAutomaticUpdateDriver alloc]
                 initWithHost:strongSelf->_host
                 applicationBundle:strongSelf->_applicationBundle
                 updater:strongSelf
                 userDriver:strongSelf->_userDriver
                 updaterDelegate:delegate];
            } else {
                updateDriver =
                [[SPUScheduledUpdateDriver alloc]
                 initWithHost:strongSelf->_host
                 applicationBundle:strongSelf->_applicationBundle
                 updater:strongSelf
                 userDriver:strongSelf->_userDriver
                 updaterDelegate:delegate];
            }
            
            [strongSelf checkForUpdatesWithDriver:updateDriver updateCheck:SPUUpdateCheckUpdatesInBackground installerInProgress:installerIsRunning];
        });
    }];
}
```

要点：

1. `_checkForUpdatesInBackground` 先置会话进行中并禁止手动检查（L633-634），再用弱引用与 `probeInstallerInProgressForHostBundleIdentifier:` 探测安装器是否在运行（L641）。
2. 驱动选择条件（L650）：安装器未运行、允许自动下载更新（`automaticallyDownloadsUpdates`）且当前没有 `_resumableUpdate` 时使用 `SPUAutomaticUpdateDriver`；其余情况使用 `SPUScheduledUpdateDriver`。两者都接收 host、applicationBundle、updater、userDriver 与 updaterDelegate，随后统一交给 `checkForUpdatesWithDriver:updateCheck:installerInProgress:`（L668）。

### 4.2 用户主动检查的前置检查

原文件 `Sparkle/SPUUpdater.m` L712-767：

```objc
- (void)checkForUpdates
{
    if (![NSThread isMainThread]) {
        SULog(SULogLevelError, @"Error: -[SPUUpdater checkForUpdates] can only be called on the main thread");
        
        // Try to be nice and dispatch on main thread anyway
        dispatch_async(dispatch_get_main_queue(), ^{
            [self checkForUpdates];
        });
        
        return;
    }

    if (_showingPermissionRequest || _driver.showingUpdate) {
        if ([_userDriver respondsToSelector:@selector(showUpdateInFocus)]) {
            [_userDriver showUpdateInFocus];
        } else {
            NSString *noticeType = _showingPermissionRequest ? @"permission request" : @"update";
            
            SULog(SULogLevelError, @"Error: checkForUpdates called but %@ is being shown and %@ does not implement -[SPUUserDriver showUpdateInFocus]", noticeType, _userDriver);
        }
        return;
    }
    
    if (!_startedUpdater) {
        SULog(SULogLevelError, @"Error: checkForUpdates - updater hasn't been started yet. Please call -startUpdater: first");
        return;
    }
    
    if (_sessionInProgress) {
        SULog(SULogLevelError, @"Error: -checkForUpdates called but .sessionInProgress == YES");
        return;
    }
    
    if (_driver != nil) {
        return;
    }
    
    [self setSessionInProgress:YES];
    [self setCanCheckForUpdates:NO];
    
    id <SPUUpdateDriver> theUpdateDriver = [[SPUUserInitiatedUpdateDriver alloc] initWithHost:_host applicationBundle:_applicationBundle updater:self userDriver:_userDriver updaterDelegate:_delegate];
    
    NSString *bundleIdentifier = _host.bundle.bundleIdentifier;
    assert(bundleIdentifier != nil);
    
    __weak __typeof__(self) weakSelf = self;
    [SPUProbeInstallStatus probeInstallerInProgressForHostBundleIdentifier:bundleIdentifier completion:^(BOOL installerInProgress) {
        dispatch_async(dispatch_get_main_queue(), ^{
            __typeof__(self) strongSelf = weakSelf;
            if (strongSelf != nil) {
                [strongSelf checkForUpdatesWithDriver:theUpdateDriver updateCheck:SPUUpdateCheckUpdates installerInProgress:installerInProgress];
            }
        });
    }];
}
```

要点：

1. `checkForUpdates` 若不在主线程，会记录错误并异步回到主线程重试（L714-723）；若正在显示权限提示或更新窗口，则尝试调用 `showUpdateInFocus` 把窗口带到前台后返回（L725-734）；若更新器尚未启动、会话进行中或已有 `_driver`，分别记录错误或直接返回（L736-748）。
2. 通过前置检查后置位会话状态并创建 `SPUUserInitiatedUpdateDriver`（L750-753），同样先探测安装器状态，再调用 `checkForUpdatesWithDriver:updateCheck:installerInProgress:`，`updateCheck` 传 `SPUUpdateCheckUpdates`（L759-764）。

## 5. 驱动执行、完成回调与续装分支

### 5.1 `checkForUpdatesWithDriver` 前半段

原文件 `Sparkle/SPUUpdater.m` L808-893：

```objc
- (void)checkForUpdatesWithDriver:(id <SPUUpdateDriver> )d updateCheck:(SPUUpdateCheck)updateCheck installerInProgress:(BOOL)installerInProgress SPU_OBJC_DIRECT
{
    if (_driver != nil) {
        SULog(SULogLevelError, @"Error: checkForUpdatesWithDriver:updateCheck:installerInProgress: called when _driver != nil");
        return;
    }
    
    [_updaterTimer invalidate];

    [self updateLastUpdateCheckDate];

    _driver = d;
    assert(_driver != nil);
    
    void (^notifyDelegateOfDriverCompletion)(NSError * _Nullable, BOOL) = ^(NSError * _Nullable error, BOOL shouldShowUpdateImmediately) {
        id<SPUUpdaterDelegate> delegate = self->_delegate;
        
        if (error != nil) {
            if (error.code != SUNoUpdateError && error.code != SUInstallationCanceledError && error.code != SUInstallationAuthorizeLaterError) { // Let's not bother logging this.
                SULogError(error);
            }
            
            // Notify host app that update driver has aborted if a non-recoverable error occurs
            if (error.code != SUInstallationAuthorizeLaterError && [delegate respondsToSelector:@selector((updater:didAbortWithError:))]) {
                [delegate updater:self didAbortWithError:(NSError * _Nonnull)error];
            }
        }
        
        // Notify host app that update driver has finished
        // As long as we're not going to immediately kick off a new check
        if (!shouldShowUpdateImmediately && [delegate respondsToSelector:@selector((updater:didFinishUpdateCycleForUpdateCheck:error:))]) {
            [delegate updater:self didFinishUpdateCycleForUpdateCheck:updateCheck error:error];
        }
    };
    
    void (^abortUpdateDriver)(NSError  * _Nullable , BOOL) = ^(NSError * _Nullable abortError, BOOL shouldScheduleNextUpdateCheck) {
        __weak __typeof__(self) weakSelf = self;
        [self->_driver setCompletionHandler:^(BOOL __unused shouldShowUpdateImmediately, id<SPUResumableUpdate>  _Nullable __unused resumableUpdate, NSError * _Nullable error) {
            __typeof__(self) strongSelf = weakSelf;
            if (strongSelf != nil) {
                strongSelf->_driver = nil;
                
                [strongSelf updateLastUpdateCheckDate];
                
                strongSelf.sessionInProgress = NO;
                strongSelf.canCheckForUpdates = YES;
                
                notifyDelegateOfDriverCompletion(error, NO);
                
                // Ensure the delegate doesn't start a new session when being notified of the previous one ending
                if (!strongSelf->_sessionInProgress) {
                    if (shouldScheduleNextUpdateCheck) {
                        [strongSelf scheduleNextUpdateCheckFiringImmediately:NO usingCurrentDate:NO];
                    } else {
                        SULog(SULogLevelDefault, @"Disabling scheduled updates..");
                    }
                }
            }
        }];
        
        [self->_driver abortUpdateWithError:abortError];
    };
    
    // Check if the delegate wants to defer checking for updates
    id<SPUUpdaterDelegate> delegate = _delegate;
    NSError *mayCheckForUpdatesError = nil;
    if (
        ([delegate respondsToSelector:@selector(updater:mayPerformUpdateCheck:error:)] && ![delegate updater:self mayPerformUpdateCheck:updateCheck error:&mayCheckForUpdatesError]) ||
#pragma clang diagnostic push
#pragma clang diagnostic ignored "-Wdeprecated-declarations"
        ([delegate respondsToSelector:@selector((updaterMayCheckForUpdates:))] && ![delegate updaterMayCheckForUpdates:self]))
#pragma clang diagnostic pop
    {
        abortUpdateDriver(mayCheckForUpdatesError, YES);
        return;
    }

    // Because an application can change the configuration (eg: the feed url) at any point, we should always check if it's valid
    // We will not schedule a next update check if the bundle is misconfigured
    NSError *configurationError = nil;
    if (![self checkIfConfiguredProperlyAndRequireFeedURL:YES validateXPCServices:NO error:&configurationError]) {
        SULog(SULogLevelError, @"Sparkle configuration error (%ld): %@", (long)configurationError.code, configurationError.localizedDescription);
        
        abortUpdateDriver(configurationError, NO);
        return;
    }
```

要点：

1. 入口再次检查 `_driver` 互斥（L810-813），使旧计时器失效并更新上次检查时间，再把传入驱动赋给 `_driver`（L815-820）。
2. 两个内部块封装了统一收尾逻辑：`notifyDelegateOfDriverCompletion` 仅在错误不是“无更新/安装取消/稍后授权”时写日志，并在非 `SUInstallationAuthorizeLaterError` 时通知委托 `didAbortWithError:`；若之后不会立即发起新检查，则通知委托 `didFinishUpdateCycleForUpdateCheck:error:`（L822-841）。`abortUpdateDriver` 设置驱动完成回调，在回调中清空 `_driver`、更新检查时间、恢复会话与可检查状态、通知委托，并在调用方要求且当前无会话时安排下一次检查，否则记录禁用调度日志；最后调用驱动的 `abortUpdateWithError:`（L843-869）。
3. 驱动运行前先询问委托 `mayPerformUpdateCheck:error:`（以及兼容旧方法的 `updaterMayCheckForUpdates:`），不允许时以该错误中止并仍安排下一次检查（L872-883）。
4. 由于应用可在运行中改变配置，每次实际检查前都重新执行 `checkIfConfiguredProperlyAndRequireFeedURL:YES validateXPCServices:NO`（L888）；配置错误会中止驱动且不再安排下一次检查（L889-893）。

### 5.2 完成回调、续装恢复与 feed 装载

原文件 `Sparkle/SPUUpdater.m` L895-952：

```objc
    // Run our update driver and schedule next update check on its completion
    __weak __typeof__(self) weakSelf = self;
    [_driver setCompletionHandler:^(BOOL shouldShowUpdateImmediately, id<SPUResumableUpdate>  _Nullable resumableUpdate, NSError * _Nullable error) {
        __typeof__(self) strongSelf = weakSelf;
        if (strongSelf != nil) {
            strongSelf->_resumableUpdate = resumableUpdate;
            strongSelf->_driver = nil;
            
            [strongSelf updateLastUpdateCheckDate];
            
            [strongSelf setSessionInProgress:NO];
            [strongSelf setCanCheckForUpdates:YES];
            
            if (!strongSelf->_updatingMainBundle && error == nil && !shouldShowUpdateImmediately && resumableUpdate == nil) {
                // If we're not updating the main bundle, a potentially new installed bundle may have different info
                [NSNotificationCenter.defaultCenter postNotificationName:SUUpdateSettingsNeedsSynchronizationNotification object:nil userInfo:@{SUUpdateBundlePathUserInfoKey: strongSelf->_host.bundlePath}];
            }
            
            notifyDelegateOfDriverCompletion(error, shouldShowUpdateImmediately);
            
            // Ensure the delegate doesn't start a new session when being notified of the previous one ending
            if (!strongSelf->_sessionInProgress) {
                [strongSelf scheduleNextUpdateCheckFiringImmediately:shouldShowUpdateImmediately usingCurrentDate:NO];
            }
        }
    }];
    
    if ([_userDriver respondsToSelector:@selector(showUpdateInFocus)]) {
        [_driver setUpdateShownHandler:^{
            weakSelf.canCheckForUpdates = YES;
        }];
    }
    
    [_driver setUpdateWillInstallHandler:^{
        [weakSelf updateLastUpdateCheckDate];
    }];
    
    if (installerInProgress) {
        // Resume an update that has already begun installing in the background
        [_driver resumeInstallingUpdate];
    } else if (_resumableUpdate != nil) {
        // Resume an update or info that has already been downloaded
        [_driver resumeUpdate:(id<SPUResumableUpdate> _Nonnull)_resumableUpdate];
    } else {
        // Check that the parameterized feed URL is valid
        NSURL *theFeedURL = [self parameterizedFeedURL];
        if (theFeedURL == nil) {
            // I think this is really unlikely to occur but better be safe
            // We will not schedule a next update check if the feed URL cannot be formed
            SULog(SULogLevelError, @"Error: failed to retrieve feed URL for bundle");
            
            abortUpdateDriver([NSError errorWithDomain:SUSparkleErrorDomain code:SUInvalidFeedURLError userInfo:@{ NSLocalizedDescriptionKey: @"Sparkle cannot form a valid feed URL." }], NO);
        } else {
            // Check for new updates
            [_driver checkForUpdatesAtAppcastURL:theFeedURL withUserAgent:_userAgentString httpHeaders:_httpHeaders];
        }
    }
}
```

要点：

1. 驱动的完成回调保存 `resumableUpdate`、清空 `_driver`、更新检查时间、结束会话并允许手动检查（L897-906）。当更新的不是主 bundle、没有错误、不立即展示更新且无可续装项时，发出 `SUUpdateSettingsNeedsSynchronizationNotification` 并携带被更新 bundle 的路径（L908-911），供设置在安装后重新同步。
2. 通知委托后，若委托在通知过程中没有开启新会话，则按 `shouldShowUpdateImmediately` 决定是否立即安排下一次后台检查（L916-918）。
3. 方法最后按三个分支启动驱动：`installerInProgress` 时调用 `resumeInstallingUpdate`；存在 `_resumableUpdate` 时调用 `resumeUpdate:`；否则先构造 `parameterizedFeedURL`，构造失败则报 `SUInvalidFeedURLError` 且不安排下一次检查（L939-947），成功则调用 `checkForUpdatesAtAppcastURL:withUserAgent:httpHeaders:`（L949）。

## 6. Feed URL 来源优先级

### 6.1 `retrieveFeedURL` 与引号清理

原文件 `Sparkle/SPUUpdater.m` L1170-1219：

```objc
- (NSURL * _Nullable)retrieveFeedURL:(NSError * __autoreleasing *)error SPU_OBJC_DIRECT
{
    NSString *hostName = _host.name;
    
    if (![NSThread isMainThread]) {
        SULog(SULogLevelError, @"Error: -[SPUUpdater retrieveFeedURL:error:] must be called on the main thread.");
        if (error != NULL) {
            *error = [NSError errorWithDomain:SUSparkleErrorDomain code:SUIncorrectAPIUsageError userInfo:@{ NSLocalizedDescriptionKey: [NSString stringWithFormat:@"SUUpdater -retrieveFeedURL:error: must be called on the main thread for %@", hostName]}];
        }
        return nil;
    }
    
    // Delegate gets first priority for determining the feed URL
    NSString *appcastString = [_host objectForKey:SUFeedURLKey ofClass:NSString.class];
    id<SPUUpdaterDelegate> delegate = _delegate;
    if ([delegate respondsToSelector:@selector((feedURLStringForUpdater:))]) {
        NSString *delegateAppcastString = [delegate feedURLStringForUpdater:self];
        if (delegateAppcastString != nil) {
            appcastString = delegateAppcastString;
        }
    }
    
    // A value in the user defaults overrides one in the Info.plist
    // (as this used to be used for setting alternative feed URLs but is now deprecated)
    if (appcastString == nil) {
        appcastString = [_host objectForKey:SUFeedURLKey ofClass:NSString.class];
    }
    
    if (appcastString == nil) { // Can't find an appcast string!
        if (error != NULL) {
            *error = [NSError errorWithDomain:SUSparkleErrorDomain code:SUInvalidFeedURLError userInfo:@{ NSLocalizedDescriptionKey: [NSString stringWithFormat:@"You must specify the URL of the appcast as the %@ key in either the Info.plist, or with -[SPUUpdaterDelegate feedURLStringForUpdater:] for %@!", SUFeedURLKey, hostName] }];
        }
        return nil;
    }
    
    NSString *castUrlStr = [self _stripFeedString:appcastString hostName:hostName error:error];
    if (castUrlStr == nil) {
        return nil;
    }
    
    NSURL *feedURL = [NSURL URLWithString:castUrlStr];
    if (feedURL == nil) {
        if (error != NULL) {
            *error = [NSError errorWithDomain:SUSparkleErrorDomain code:SUInvalidFeedURLError userInfo:@{ NSLocalizedDescriptionKey: [NSString stringWithFormat:@"Appcast feed (%@) after converting it to a URL is invalid for %@!", appcastString, hostName] }];
        }
        return nil;
    }
    
    return feedURL;
}
```

要点：

1. `retrieveFeedURL:` 强制主线程（L1174-1180）；先取宿主 `SUFeedURLKey`，再询问委托 `feedURLStringForUpdater:`，若委托返回非空字符串则覆盖（L1182-1190）。
2. 注释指出 UserDefaults 中的值会覆盖 Info.plist（旧版本曾用 UserDefaults 设置替代 feed URL，现为弃用方式），但代码在宿主对象已合并取值的基础上再次在 `appcastString == nil` 时读取同一个键（L1192-1196），属于保险分支。
3. 取不到字符串报 `SUInvalidFeedURLError` 并说明应在 Info.plist 或委托方法中提供；随后由 `_stripFeedString:hostName:error:` 去掉首尾的单双引号（L1156-1168）并拒绝空串，再转换为 `NSURL`；转换失败同样报错（L1210-1216）。

## 7. 参数化 URL、系统档案节流与转义

### 7.1 `parameterizedFeedURL` 与 `systemProfileArray`

原文件 `Sparkle/SPUUpdater.m` L1261-1344：

```objc
static NSString *escapeURLComponent(NSString *str) {
    NSString *escapedString = [str stringByAddingPercentEncodingWithAllowedCharacters:NSCharacterSet.URLQueryAllowedCharacterSet];
    
    return [[[escapedString stringByReplacingOccurrencesOfString:@"=" withString:@"%3d"] stringByReplacingOccurrencesOfString:@"&" withString:@"%26"] stringByReplacingOccurrencesOfString:@"+" withString:@"%2b"];
}

// Precondition: The feed URL should be valid
- (NSURL * _Nullable)parameterizedFeedURL SPU_OBJC_DIRECT
{
    NSURL *baseFeedURL = [self retrieveFeedURL:NULL];
    if (baseFeedURL == nil) {
        SULog(SULogLevelError, @"Unexpected error: base feed URL is invalid during -parameterizedFeedURL");
        return nil;
    }
    
    // Determine all the parameters we're attaching to the base feed URL.
    BOOL sendingSystemProfile = [self sendsSystemProfile];

    // Let's only send the system profiling information once per week at most, so we normalize daily-checkers vs. biweekly-checkers and the such.
    if (sendingSystemProfile) {
        NSDate *lastSubmitDate = [_host objectForUserDefaultsKey:SULastProfileSubmitDateKey ofClass:NSDate.class];
        if (!lastSubmitDate) {
            lastSubmitDate = [NSDate distantPast];
        }
        const NSTimeInterval oneWeek = 60 * 60 * 24 * 7;
        NSTimeInterval timeSinceLastSubmission = [lastSubmitDate timeIntervalSinceNow] * -1;
        if (timeSinceLastSubmission < oneWeek) {
            sendingSystemProfile = NO;
        }
    }

    id<SPUUpdaterDelegate> delegate = _delegate;
    NSArray<NSDictionary<NSString *, NSString *> *> *parameters = @[];
    if ([delegate respondsToSelector:@selector((feedParametersForUpdater:sendingSystemProfile:))]) {
        NSArray *feedParameters = [delegate feedParametersForUpdater:self sendingSystemProfile:sendingSystemProfile];
        if (feedParameters != nil) {
            parameters = [parameters arrayByAddingObjectsFromArray:feedParameters];
        }
    }
	if (sendingSystemProfile)
	{
        parameters = [parameters arrayByAddingObjectsFromArray:[self systemProfileArray]];
        [_host setObject:[NSDate date] forUserDefaultsKey:SULastProfileSubmitDateKey];
    }
	if ([parameters count] == 0) { return baseFeedURL; }

    // Build up the parameterized URL.
    NSMutableArray *parameterStrings = [NSMutableArray array];
    for (NSDictionary<NSString *, NSString *> *currentProfileInfo in parameters) {
        [parameterStrings addObject:[NSString stringWithFormat:@"%@=%@", escapeURLComponent([currentProfileInfo objectForKey:@"key"]), escapeURLComponent([currentProfileInfo objectForKey:@"value"])]];
    }

    NSString *separatorCharacter = @"?";
    if ([baseFeedURL query]) {
        separatorCharacter = @"&"; // In case the URL is already http://foo.org/baz.xml?bat=4
    }
    NSString *appcastStringWithProfile = [NSString stringWithFormat:@"%@%@%@", [baseFeedURL absoluteString], separatorCharacter, [parameterStrings componentsJoinedByString:@"&"]];

    // Clean it up so it's a valid URL
    NSURL *parameterizedFeedURL = [NSURL URLWithString:appcastStringWithProfile];
    if (parameterizedFeedURL == nil) {
        SULog(SULogLevelError, @"Unexpected error: parameterized feed URL formed from %@ is invalid", appcastStringWithProfile);
    }
    return parameterizedFeedURL;
}

- (NSArray<NSDictionary<NSString *, NSString *> *> *)systemProfileArray {
    id<SPUUpdaterDelegate> delegate = _delegate;
    NSArray *systemProfile = [SUSystemProfiler systemProfileArrayForHost:_host];
    if ([delegate respondsToSelector:@selector(allowedSystemProfileKeysForUpdater:)]) {
        NSArray * allowedKeys = [delegate allowedSystemProfileKeysForUpdater:self];
        if (allowedKeys != nil) {
            NSMutableArray *filteredProfile = [NSMutableArray array];
            for (NSDictionary *profileElement in systemProfile) {
                NSString *key = [profileElement objectForKey:@"key"];
                if (key && [allowedKeys containsObject:key]) {
                    [filteredProfile addObject:profileElement];
                }
            }
            systemProfile = [filteredProfile copy];
        }
    }
    return systemProfile;
}
```

要点：

1. `escapeURLComponent`（L1261）先按 `URLQueryAllowedCharacterSet` 做百分号编码，再把 `=` 替换为 `%3d`、`&` 替换为 `%26`、`+` 替换为 `%2b`（L1264）；这样拼接自定义 `key=value` 参数时不会被查询串分隔符或加号语义破坏。
2. `parameterizedFeedURL` 取 `retrieveFeedURL` 结果作为基址；若开启系统档案上报，会读取 `SULastProfileSubmitDateKey`，与当前时间相差不足 7 天时强制本次不发送系统档案（L1279-1290）。随后收集委托的 `feedParametersForUpdater:sendingSystemProfile:` 参数；只有本次确实发送档案时才追加 `systemProfileArray` 并把当前日期写回 `SULastProfileSubmitDateKey`（L1300-1304）。
3. 参数为空直接返回原始 feed URL（L1305）；否则逐项转义并拼接 `key=value`，根据基址是否已有查询串选择 `?` 或 `&` 分隔符（L1308-1317），对最终字符串再构造 `NSURL` 并记录无效结果日志（L1320-1323）。
4. `systemProfileArray`（L1327）调用 `SUSystemProfiler systemProfileArrayForHost:`，并可按委托 `allowedSystemProfileKeysForUpdater:` 返回的白名单逐项过滤（L1330-1342）。

## 8. 设置默认值、UserDefaults 监听与计时器

### 8.1 自动检查设置监听

原文件 `Sparkle/SPUUpdaterSettings.m` L65-80：

```objc
        [_host observeChangesFromUserDefaultKeys:[NSSet setWithArray:@[SUEnableAutomaticChecksKey, SUScheduledCheckIntervalKey, SUAutomaticallyUpdateKey, SUSendProfileInfoKey]] changeHandler:^(NSString *keyPath) {
            __typeof(self) strongSelf = weakSelf;
            if (strongSelf == nil) {
                return;
            }
            
            if ([keyPath isEqualToString:SUEnableAutomaticChecksKey]) {
                [strongSelf processCurrentAutomaticallyChecksForUpdates];
            } else if ([keyPath isEqualToString:SUScheduledCheckIntervalKey]) {
                [strongSelf processUpdateCheckInterval];
            } else if ([keyPath isEqualToString:SUAutomaticallyUpdateKey]) {
                [strongSelf processAutomaticallyDownloadsUpdates];
            } else if ([keyPath isEqualToString:SUSendProfileInfoKey]) {
                [strongSelf processSendsSystemProfile];
            }
        }];
```

要点：

1. `SPUUpdaterSettings` 初始化时通过宿主的 KVO 封装监听四个 UserDefaults 键：`SUEnableAutomaticChecksKey`、`SUScheduledCheckIntervalKey`、`SUAutomaticallyUpdateKey`、`SUSendProfileInfoKey`（L65）。
2. 回调按变化的键分别调用 `processCurrentAutomaticallyChecksForUpdates`、`processUpdateCheckInterval`、`processAutomaticallyDownloadsUpdates`、`processSendsSystemProfile`，使内存缓存与外部（例如 `defaults write` 或偏好面板）修改保持一致。

### 8.2 自动检查与自动下载判定

原文件 `Sparkle/SPUUpdaterSettings.m` L220-227：

```objc
- (BOOL)currentAutomaticallyChecksForUpdates SPU_OBJC_DIRECT
{
    // Don't automatically update when the check interval is 0, to be compatible with 1.1 settings.
    if ((NSInteger)[self currentUpdateCheckInterval] == 0) {
        return NO;
    }
    return [_host boolForKey:SUEnableAutomaticChecksKey];
}
```

原文件 `Sparkle/SPUUpdaterSettings.m` L325-352：

```objc
- (BOOL)currentAutomaticallyDownloadsUpdates SPU_OBJC_DIRECT
{
    return _allowsAutomaticUpdates && [_host boolForKey:SUAutomaticallyUpdateKey];
}

- (void)setAutomaticallyDownloadsUpdates:(BOOL)automaticallyDownloadsUpdates
{
    if (![self allowsAutomaticUpdates]) {
        return;
    }
    
    [self willChangeValueForKey:SUAutomaticallyDownloadsUpdatesKeyPath];
    
    _automaticallyDownloadsUpdates = automaticallyDownloadsUpdates;
    [_host setBool:automaticallyDownloadsUpdates forUserDefaultsKey:SUAutomaticallyUpdateKey];
    
    [self didChangeValueForKey:SUAutomaticallyDownloadsUpdatesKeyPath];
}

+ (BOOL)automaticallyNotifiesObserversOfAutomaticallyDownloadsUpdates
{
    return NO;
}

- (BOOL)currentSendsSystemProfile SPU_OBJC_DIRECT
{
    return [_host boolForKey:SUSendProfileInfoKey];
}
```

要点：

1. `currentAutomaticallyChecksForUpdates`（L220）在检查间隔为 0 时返回 `NO`，以兼容 Sparkle 1.1 的设置语义；否则读取 `SUEnableAutomaticChecksKey`。
2. `currentAutomaticallyDownloadsUpdates`（L325）只在 `_allowsAutomaticUpdates` 为真且 `SUAutomaticallyUpdateKey` 为真时返回 `YES`；设置器在 `allowsAutomaticUpdates` 为假时直接忽略写入（L330-334）。`currentSendsSystemProfile` 直接读取 `SUSendProfileInfoKey`（L349-352）。

### 8.3 默认间隔常量

原文件 `Sparkle/SPUUpdaterSettings.m` L377-429：

```objc
- (NSTimeInterval)minimumUpdateCheckInterval
{
#if DEBUG
    if (_enableDebugUpdateCheckIntervals) {
        // 1 minute
        return 60;
    }
#endif
    
    // 1 hour
    return (60 * 60);
}

- (uint64_t)leewayUpdateCheckInterval
{
#if DEBUG
    if (_enableDebugUpdateCheckIntervals) {
        // 1 second
        return 1;
    }
#endif
    
    // 15 seconds
    return 15;
}

- (NSTimeInterval)defaultUpdateCheckInterval SPU_OBJC_DIRECT
{
#if DEBUG
    if (_enableDebugUpdateCheckIntervals) {
        // 1 minute
        return 60;
    }
#endif
    
    // 1 day
    return (60 * 60 * 24);
}

// If the update has already been automatically downloaded, we normally don't want to bug the user about the update
// However if the user has gone a very long time without quitting an application, we will notify them
- (NSTimeInterval)defaultImpatientUpdateCheckInterval SPU_OBJC_DIRECT
{
#if DEBUG
    if (_enableDebugUpdateCheckIntervals) {
        // 2 minutes
        return (60 * 2);
    }
#endif
    
    // 1 week
    return (60 * 60 * 24 * 7);
}
```

要点：

1. 最小检查间隔为 1 小时（`60*60`，L386-387），计时器 leeway 为 15 秒（L399-400），默认检查间隔为 1 天（`60*60*24`，L412-413），默认“不耐烦”间隔为 1 周（`60*60*24*7`，L427-428）。
2. 在 `DEBUG` 且开启 `_enableDebugUpdateCheckIntervals` 时，这些常量分别缩短为 1 分钟、1 秒、1 分钟、2 分钟（L379-383、L392-396、L405-409、L420-424），注释注明用于调试。这里的 `defaultImpatientUpdateCheckInterval` 与 3.1 节的 `MIN/MAX` 逻辑配合，决定已自动下载但长期未退出的应用再次提示的节奏。

### 8.4 挂钟计时器

原文件 `Sparkle/SPUUpdaterTimer.m` L31-49：

```objc
- (void)startAndFireAfterDelay:(NSTimeInterval)delay leewayUpdateCheckInterval:(uint64_t)leewayUpdateCheckInterval
{
    _source = dispatch_source_create(DISPATCH_SOURCE_TYPE_TIMER, 0, 0, dispatch_get_main_queue());
    
    // We use the wall time instead of cpu time for our dispatch timer
    // So eg if the computer sleeps we want to include that time spent in our timer
    dispatch_time_t timeToFire = dispatch_walltime(NULL, (int64_t)(delay * NSEC_PER_SEC));
    dispatch_source_set_timer(_source, timeToFire, DISPATCH_TIME_FOREVER, leewayUpdateCheckInterval * NSEC_PER_SEC);
    
    __weak __typeof__(self) weakSelf = self;
    dispatch_source_set_event_handler(_source, ^{
        __typeof__(self) strongSelf = weakSelf;
        if (strongSelf != nil) {
            [strongSelf->_delegate updaterTimerDidFire];
        }
    });
    
    dispatch_resume(_source);
}
```

要点：

1. `startAndFireAfterDelay:leewayUpdateCheckInterval:`（L31）创建主队列的 `DISPATCH_SOURCE_TYPE_TIMER`，用 `dispatch_walltime(NULL, delay)` 计算触发时间（L37），因此系统睡眠时间也计入延时；定时器以 `DISPATCH_TIME_FOREVER` 为重复间隔，只触发一次，leeway 由调用方按秒传入并乘以 `NSEC_PER_SEC`（L38）。
2. 事件处理块通过弱引用持有自身并回调 `_delegate updaterTimerDidFire`（L41-46），随后 `dispatch_resume` 启动（L48）。

## 9. 标准控制器与系统档案采集

### 9.1 `SPUStandardUpdaterController` 的初始化与失败提示

原文件 `Sparkle/SPUStandardUpdaterController.m` L36-102：

```objc
- (void)awakeFromNib
{
    // Note: awakeFromNib might be called more than once
    // We have to use awakeFromNib otherwise the delegate outlets may not be connected yet,
    // and we aren't a proper window or view controller, so we don't have a proper "did load" point
    if (_updater == nil) {
        [self _initUpdater];
        [self startUpdater];
    }
}

- (void)_initUpdater SPU_OBJC_DIRECT
{
    NSBundle *hostBundle = [NSBundle mainBundle];
    SPUStandardUserDriver *userDriver = [[SPUStandardUserDriver alloc] initWithHostBundle:hostBundle delegate:self->userDriverDelegate];
    
    SPUUpdater *updater = [[SPUUpdater alloc] initWithHostBundle:hostBundle applicationBundle:hostBundle userDriver:userDriver delegate:self->updaterDelegate];
    [self setUpdater:updater];
    
    _userDriver = userDriver;
}

- (instancetype)initWithUpdaterDelegate:(nullable id<SPUUpdaterDelegate>)theUpdaterDelegate userDriverDelegate:(nullable id<SPUStandardUserDriverDelegate>)theUserDriverDelegate
{
    return [self initWithStartingUpdater:YES updaterDelegate:theUpdaterDelegate userDriverDelegate:theUserDriverDelegate];
}

- (instancetype)initWithStartingUpdater:(BOOL)startUpdater updaterDelegate:(nullable id<SPUUpdaterDelegate>)theUpdaterDelegate userDriverDelegate:(nullable id<SPUStandardUserDriverDelegate>)theUserDriverDelegate
{
    if ((self = [super init])) {
        self->updaterDelegate = theUpdaterDelegate;
        self->userDriverDelegate = theUserDriverDelegate;

        [self _initUpdater];
        
        if (startUpdater) {
            [self startUpdater];
        }
    }
    return self;
}

- (void)startUpdater
{
    NSError *updaterError = nil;
    if (![_updater startUpdater:&updaterError]) {
        SULog(SULogLevelError, @"Fatal updater error (%ld): %@", updaterError.code, updaterError.localizedDescription);
        
        // Delay the alert a bit to allow other start-up actions
        dispatch_after(dispatch_time(DISPATCH_TIME_NOW, (int64_t)(1 * NSEC_PER_SEC)), dispatch_get_main_queue(), ^{
            NSBundle *hostBundle = [NSBundle mainBundle];
            SUHost *host = [[SUHost alloc] initWithBundle:hostBundle];
            
#if SPARKLE_COPY_LOCALIZATIONS
            NSBundle *sparkleBundle = SUSparkleBundle();
#endif
            
            // This is a developer facing error message which is never actually meant to occur in production
            // Feel free to provide localizations if you want, but it is not strictly necessary.
            // Previously, this code path used to be an abort()
            NSAlert *alert = [[NSAlert alloc] init];
            alert.messageText = SULocalizedStringFromTableInBundle(@"Unable to Check For Updates", SPARKLE_TABLE, sparkleBundle, nil);
            alert.informativeText = [NSString stringWithFormat:SULocalizedStringFromTableInBundle(@"The updater failed to start. Please verify you have the latest version of %@ and contact the app developer if the issue still persists. Check the Console logs for more information.", SPARKLE_TABLE, sparkleBundle, nil), host.name];
            [alert runModal];
        });
    }
}
```

要点：

1. `awakeFromNib` 考虑到 NIB 可能唤醒多次，仅在 `_updater == nil` 时创建并启动更新器（L41-44）；`_initUpdater` 使用 `NSBundle.mainBundle` 同时作为宿主 bundle 与应用程序 bundle，创建 `SPUStandardUserDriver` 与 `SPUUpdater`，并把控制器自身作为委托（L47-56）。
2. 两个初始化方法（L58-76）分别对应“立即启动”与“稍后启动”：`initWithUpdaterDelegate:userDriverDelegate:` 默认启动，`initWithStartingUpdater:...` 按参数决定是否调用 `startUpdater`。
3. `startUpdater` 若 `startUpdater:` 返回失败，记录致命错误日志，并延迟 1 秒在主队列弹出 `NSAlert`（L85-100）。注释说明这是面向开发者的提示，正常生产中不应出现，过去该路径会直接 `abort()`。

### 9.2 `SUSystemProfiler` 的档案字段

原文件 `Sparkle/SUSystemProfiler.m` L34-86：

```objc
+ (NSArray<NSDictionary<NSString *, NSString *> *> *)systemProfileArrayForHost:(SUHost *)host
{
#if SPARKLE_COPY_LOCALIZATIONS
    NSBundle *sparkleBundle = SUSparkleBundle();
#endif
    
    // Gather profile information and append it to the URL.
    NSMutableArray<NSDictionary<NSString *, NSString *> *> *profileArray = [NSMutableArray array];
    NSArray *profileDictKeys = @[@"key", @"displayKey", @"value", @"displayValue"];
    int error = 0;
    int value = 0;
    size_t length = sizeof(value);

    // OS version
    NSString *currentSystemVersion = [SUOperatingSystem systemVersionString];
    if (currentSystemVersion != nil) {
        [profileArray addObject:[NSDictionary dictionaryWithObjects:@[SUSystemProfilerOperatingSystemVersionKey, SULocalizedStringFromTableInBundle(@"OS Version", SPARKLE_TABLE, sparkleBundle, nil), currentSystemVersion, currentSystemVersion] forKeys:profileDictKeys]];
    }

    // CPU type (decoder info for values found here is in mach/machine.h)
    error = sysctlbyname("hw.cputype", &value, &length, NULL, 0);
    int cpuType = -1;
    if (error == 0) {
        // Only the lower 24 bits of sysctl hw.cputype values contain the CPU type. On Macs with ARM processor, one of the top eight bits may be set.
        cpuType = value & (int)~CPU_ARCH_MASK;
        NSString *visibleCPUType;
        switch (cpuType) {
            case CPU_TYPE_ARM:      visibleCPUType = @"ARM";        break;
            case CPU_TYPE_X86:      visibleCPUType = @"Intel";      break;
            case CPU_TYPE_POWERPC:  visibleCPUType = @"PowerPC";    break;
            default:                visibleCPUType = @"Other";      break;
        }
        [profileArray addObject:[NSDictionary dictionaryWithObjects:@[SUSystemProfilerCPUTypeKey, SULocalizedStringFromTableInBundle(@"CPU Type", SPARKLE_TABLE, sparkleBundle, nil), [NSString stringWithFormat:@"%d", value], visibleCPUType] forKeys:profileDictKeys]];
    }
    error = sysctlbyname("hw.cpu64bit_capable", &value, &length, NULL, 0);
    if (error != 0) {
        error = sysctlbyname("hw.optional.x86_64", &value, &length, NULL, 0); //x86 specific
    }
    if (error != 0) {
        error = sysctlbyname("hw.optional.64bitops", &value, &length, NULL, 0); //PPC specific
    }

    BOOL is64bit = NO;

    if (error == 0) {
        is64bit = value == 1;
        [profileArray addObject:[NSDictionary dictionaryWithObjects:@[SUSystemProfilerCPU64bitKey, SULocalizedStringFromTableInBundle(@"CPU is 64-Bit?", SPARKLE_TABLE, sparkleBundle, nil), [NSString stringWithFormat:@"%d", is64bit], is64bit ? SULocalizedStringFromTableInBundle(@"Yes", SPARKLE_TABLE, sparkleBundle, nil) : SULocalizedStringFromTableInBundle(@"No", SPARKLE_TABLE, sparkleBundle, nil)] forKeys:profileDictKeys]];
    }
    error = sysctlbyname("hw.cpusubtype", &value, &length, NULL, 0);
    if (error == 0) {
        NSString *visibleCPUSubType;
        if (cpuType == CPU_TYPE_X86) {
            // Intel
```

原文件 `Sparkle/SUSystemProfiler.m` L88-130：

```objc
            visibleCPUSubType = is64bit ? @"Intel Core 2" : @"Intel Core"; // If anyone knows how to tell a Core Duo from a Core Solo, please email tph@atomicbird.com
        } else if (cpuType == CPU_TYPE_POWERPC) {
            // PowerPC
            switch (value) {
                case CPU_SUBTYPE_POWERPC_750:                                       visibleCPUSubType=@"G3";    break;
                case CPU_SUBTYPE_POWERPC_7400:    case CPU_SUBTYPE_POWERPC_7450:    visibleCPUSubType=@"G4";    break;
                case CPU_SUBTYPE_POWERPC_970:                                       visibleCPUSubType=@"G5";    break;
                default:                                                            visibleCPUSubType=@"Other"; break;
            }
        } else if (cpuType == CPU_TYPE_ARM) {
            switch (value) {
                case CPU_SUBTYPE_ARM64E:    visibleCPUSubType=@"ARM64E";  break;
                default:                    visibleCPUSubType = @"Other"; break;
            }
        } else {
            visibleCPUSubType = @"Other";
        }
        [profileArray addObject:[NSDictionary dictionaryWithObjects:@[SUSystemProfilerCPUSubtypeKey, SULocalizedStringFromTableInBundle(@"CPU Subtype", SPARKLE_TABLE, sparkleBundle, nil), [NSString stringWithFormat:@"%d", value], visibleCPUSubType] forKeys:profileDictKeys]];
    }
    error = sysctlbyname("hw.model", NULL, &length, NULL, 0);
    if (error == 0) {
        char *cpuModel = (char *)malloc(sizeof(char) * length);
        if (cpuModel != NULL) {
            error = sysctlbyname("hw.model", cpuModel, &length, NULL, 0);
            if (error == 0) {
                NSString *rawModelName = @(cpuModel);
                NSString *visibleModelName = rawModelName;
                [profileArray addObject:[NSDictionary dictionaryWithObjects:@[SUSystemProfilerHardwareModelKey, SULocalizedStringFromTableInBundle(@"Mac Model", SPARKLE_TABLE, sparkleBundle, nil), rawModelName, visibleModelName] forKeys:profileDictKeys]];
            }
            free(cpuModel);
        }
    }

    // Number of CPUs
    error = sysctlbyname("hw.ncpu", &value, &length, NULL, 0);
    if (error == 0) {
        NSString *stringValue = [NSString stringWithFormat:@"%d", value];
        [profileArray addObject:[NSDictionary dictionaryWithObjects:@[SUSystemProfilerCPUCountKey, SULocalizedStringFromTableInBundle(@"Number of CPUs", SPARKLE_TABLE, sparkleBundle, nil), stringValue, stringValue] forKeys:profileDictKeys]];
    }

    // User preferred language
    NSUserDefaults *defs = [NSUserDefaults standardUserDefaults];
    NSArray *languages = [defs objectForKey:@"AppleLanguages"];
```

要点：

1. `systemProfileArrayForHost:`（L34）逐个构造字典，键固定为 `key`、`displayKey`、`value`、`displayValue` 四个字段（L42）。首项为系统版本字符串（L47-51）；CPU 类型通过 `sysctlbyname("hw.cputype")` 读取并用 `~CPU_ARCH_MASK` 去掉高位标志，再映射为 `ARM`、`Intel`、`PowerPC` 或 `Other`（L53-67）。
2. 64 位能力依次尝试 `hw.cpu64bit_capable`、`hw.optional.x86_64`（x86 专用）、`hw.optional.64bitops`（PPC 专用），成功时记录 `is64bit`（L68-81）。
3. CPU 子类型（L82 起本节选从 L88 继续，避开 L87 的遗留标记注释行）按 CPU 类型分别映射：x86 按是否 64 位映射为 `Intel Core 2` 或 `Intel Core`；PowerPC 映射 G3/G4/G5；ARM 仅识别 `CPU_SUBTYPE_ARM64E`，其余为 `Other`（L88-105）。
4. 随后读取 `hw.model`（L107-119，先探测长度再分配缓冲）、`hw.ncpu`（L122-126）以及用户首选语言（L129 起，后续读取 `AppleLanguages` 与首选项），这些字段最终会进入 7.1 节的 `parameterizedFeedURL` 查询串，但受 7 天节流、委托白名单与 `sendsSystemProfile` 开关控制。未在真实 macOS 上运行，因此不核对 `sysctl` 在各类硬件上的具体返回值。
