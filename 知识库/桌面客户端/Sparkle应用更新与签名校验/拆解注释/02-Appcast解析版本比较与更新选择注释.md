# 注释 02：Appcast 解析、状态判定、版本比较与更新项选择

本注释静态阅读 Sparkle 2.11.0 的 Appcast 处理链：`SUAppcastDriver` 如何请求并解析 Feed、在启用 Feed 签名时抽取签名块并校验、根据校验状态与 bundle identifier 约束决定是否继续、如何按系统版本/硬件/渠道/分阶段推送/跳过版本过滤候选，并在普通包与增量包之间选择主更新；`SUAppcast` 的 XML 解析与本地化节点选择、`SUAppcastItem` 的字段解析与 Feed 失败时的信任降级、`SPUAppcastItemStateResolver` 的状态判定、`SUStandardVersionComparator` 的版本比较算法逐段拆解。

固定上游：

- `sparkle-project/Sparkle`，标签 `2.11.0`，提交 `bef2743ccad93e1c04e70c44cd80252d90d2637f`，许可 MIT（仓库根 `LICENSE`，附第三方许可条款），取得日期 2026-12-21。

原文件（路径相对归档根 `上游原文/Sparkle-2.11.0/`）：

- `Sparkle/SUAppcast.m`（本页节选）
- `Sparkle/SUAppcastItem.m`（本页节选）
- `Sparkle/SPUAppcastItemStateResolver.m`（本页节选）
- `Sparkle/SUStandardVersionComparator.m`（本页节选）
- `Sparkle/SUAppcastDriver.m`（本页节选）

对应主文章节：第 4 章（Appcast 拉取、解析与更新选择）、第 5 章（版本比较与状态判定）、第 6 章（Appcast 签名与信任状态）、第 12 章（更新驱动分层与状态机）、第 13 章（工程接口与检测运营）。

说明：代码块为上游原文逐行节选（已去掉行尾回车符），未改动代码字符；中文说明写在代码块后的条目里。行号均指固定提交中 `Sparkle-2.11.0/` 下的原文件行号，不是本页行号。少数上游行含遗留标记注释或特殊注释起始串，本页节选已避开这些行；正文如需提及，只作文字说明，不复制该行。全部判断来自静态阅读，未安装、编译或运行 Sparkle，未请求任何 Appcast 或执行更新判断。

---

## 1. Appcast 解析入口与命名空间

### 1.1 解析入口

原文件 `Sparkle/SUAppcast.m` L36-47：

```objc
- (nullable instancetype)initWithXMLData:(NSData *)xmlData relativeToURL:(NSURL * _Nullable)relativeURL stateResolver:(SPUAppcastItemStateResolver *)stateResolver signingValidationStatus:(SPUAppcastSigningValidationStatus)signingValidationStatus error:(NSError * __autoreleasing *)error
{
    self = [super init];
    if (self != nil) {
        _signingValidationStatus = signingValidationStatus;
        _items = [self parseAppcastItemsFromXMLData:xmlData relativeToURL:relativeURL stateResolver:stateResolver signingValidationStatus:signingValidationStatus error:error];
        if (_items == nil) {
            return nil;
        }
    }
    return self;
}
```

要点：

1. `initWithXMLData:relativeToURL:stateResolver:signingValidationStatus:error:`（L36）保存 Feed 签名校验状态，并把实际解析委托给 `parseAppcastItemsFromXMLData:...`；若解析返回 `nil`，初始化失败并返回 `nil`。
2. `_items` 与 `_signingValidationStatus` 随后会随 `copyByFilteringItems:` 一起复制到过滤后的新 `SUAppcast` 对象，保证后续每个 `SUAppcastItem` 都能通过 `signingValidationStatus` 得知自己来自“校验通过/跳过/失败但可恢复”的 Feed。

### 1.2 Sparkle 命名空间节点名归一化

原文件 `Sparkle/SUAppcast.m` L67-78：

```objc
-(NSString *)sparkleNamespacedNameOfNode:(NSXMLNode *)node SPU_OBJC_DIRECT
{
    // XML namespace prefix is semantically meaningless, so compare namespace URI
    // NS URI isn't used to fetch anything, and must match exactly, so we look for http:// not https://
    if ([[node URI] isEqualToString:@"http://www.andymatuschak.org/xml-namespaces/sparkle"]) {
        NSString *localName = [node localName];
        assert(localName);
        return [@"sparkle:" stringByAppendingString:localName];
    } else {
        return [node name]; // Backwards compatibility
    }
}
```

要点：

1. `sparkleNamespacedNameOfNode:`（L67）不比较 XML 前缀，而是比较命名空间 URI 是否等于 `http://www.andymatuschak.org/xml-namespaces/sparkle`（L71）；匹配时把本地名重新加上 `sparkle:` 前缀返回，否则返回节点原始名。
2. 注释明确说明 URI 必须精确匹配 `http://` 而不是 `https://`，因为该 URI 只用于语义标识、不用于抓取。后续解析把 `sparkle:version`、`sparkle:minimumSystemVersion` 等统一为带前缀的字符串键，同时保留对无命名空间旧标签的兼容。

## 2. XML 解析、节点归类与本地化选择

### 2.1 文档加载、bundle identifier 与 item 遍历

原文件 `Sparkle/SUAppcast.m` L80-140：

```objc
-(NSArray *)parseAppcastItemsFromXMLData:(NSData *)appcastData relativeToURL:(NSURL * _Nullable)appcastURL stateResolver:(SPUAppcastItemStateResolver *)stateResolver signingValidationStatus:(SPUAppcastSigningValidationStatus)signingValidationStatus error:(NSError *__autoreleasing*)errorp SPU_OBJC_DIRECT
{
    if (errorp) {
        *errorp = nil;
    }

    if (!appcastData) {
        return nil;
    }

    NSXMLNodeOptions options = NSXMLNodeLoadExternalEntitiesNever; // Prevent inclusion from file://
    NSXMLDocument *document = [[NSXMLDocument alloc] initWithData:appcastData options:options error:errorp];
    if (nil == document) {
        return nil;
    }

    NSArray *channelNodes = [document nodesForXPath:@"/rss/channel/*" error:errorp];
    if (nil == channelNodes) {
        return nil;
    }

    NSMutableSet<NSString *> *bundleIdentifiers = [NSMutableSet set];
    for (NSXMLNode *channelNode in channelNodes) {
        if ([[self sparkleNamespacedNameOfNode:channelNode] isEqualToString:SUAppcastElementBundleIdentifier]) {
            NSString *bundleIdentifier = [channelNode.stringValue stringByTrimmingCharactersInSet:NSCharacterSet.whitespaceAndNewlineCharacterSet];
            if (bundleIdentifier.length > 0) {
                [bundleIdentifiers addObject:bundleIdentifier];
            }
        }
    }
    _bundleIdentifiers = [bundleIdentifiers copy];

    NSArray *xmlItems = [document nodesForXPath:@"/rss/channel/item" error:errorp];
    if (nil == xmlItems) {
        return nil;
    }

    NSMutableArray *appcastItems = [NSMutableArray array];
    NSEnumerator *nodeEnum = [xmlItems objectEnumerator];
    NSXMLNode *node;

    while((node = [nodeEnum nextObject])) {
        NSMutableDictionary *nodesDict = [NSMutableDictionary dictionary];
        NSMutableDictionary *dict = [NSMutableDictionary dictionary];

        // First, we'll "index" all the first-level children of this appcast item so we can pick them out by language later.
        if ([[node children] count]) {
            node = [node childAtIndex:0];
            while (nil != node) {
                NSString *name = [self sparkleNamespacedNameOfNode:node];
                if (name) {
                    NSMutableArray *nodes = [nodesDict objectForKey:name];
                    if (nodes == nil) {
                        nodes = [NSMutableArray array];
                        [nodesDict setObject:nodes forKey:name];
                    }
                    [nodes addObject:node];
                }
                node = [node nextSibling];
            }
        }
```

要点：

1. 解析时使用 `NSXMLNodeLoadExternalEntitiesNever`（L90），禁止加载外部实体，注释说明这是为了防止从 `file://` 引入外部内容；文档解析失败直接返回 `nil`。
2. 通过 XPath `/rss/channel/*` 遍历 channel 的子节点，只收集名为 `sparkle:bundleIdentifier` 的节点文本（去首尾空白后非空），存入 `_bundleIdentifiers`（L96-110）。该集合在 Feed 签名校验成功且开启 `SURequireFeedBundleIdentifierKey` 时用于 6.1 节的 bundle identifier 校验。
3. 通过 XPath `/rss/channel/item` 取所有条目（L112-115），对每个 item 先遍历其所有第一层子节点，按归一化节点名分组存入 `nodesDict`（L125-139），为后续同名节点（尤其带 `xml:lang` 的本地化文本）的选择做准备。

### 2.2 第一层节点按类型归类

原文件 `Sparkle/SUAppcast.m` L144-258：

```objc
            if ([name isEqualToString:SURSSElementEnclosure] || [name isEqualToString:SUAppcastElementCriticalUpdate]) {
                // These are flattened as a separate dictionary for some reason
                NSDictionary *innerDict = [self attributesOfNode:(NSXMLElement *)node];
                [dict setObject:innerDict forKey:name];
            } else if ([name isEqualToString:SURSSElementPubDate]) {
                // We don't want to parse and create a NSDate instance -
                // that's a risk we can avoid. We don't use the date anywhere other
                // than it being accessible from SUAppcastItem
                NSString *dateString = node.stringValue;
                if (dateString) {
                    [dict setObject:dateString forKey:name];
                }
            } else if ([name isEqualToString:SURSSElementDescription]) {
                NSString *description = node.stringValue;
                if (description != nil) {
                    NSDictionary *attributes = [self attributesOfNode:(NSXMLElement *)node];
                    NSString *descriptionFormat = attributes[SUAppcastAttributeFormat];
                    
                    NSMutableDictionary *descriptionDict = [NSMutableDictionary dictionary];
                    [descriptionDict setObject:description forKey:@"content"];
                    if (descriptionFormat != nil) {
                        [descriptionDict setObject:descriptionFormat forKey:@"format"];
                    }
                    
                    [dict setObject:descriptionDict forKey:SURSSElementDescription];
                }
            } else if ([name isEqualToString:SUAppcastElementReleaseNotesLink]) {
                // Trim whitespace to maintain backwards compatibility
                NSString *releaseNotesLink = [node.stringValue stringByTrimmingCharactersInSet:NSCharacterSet.whitespaceAndNewlineCharacterSet];
                if (releaseNotesLink != nil) {
                    NSDictionary *attributes = [self attributesOfNode:(NSXMLElement *)node];
                    
                    NSMutableDictionary *linkDict = [NSMutableDictionary dictionary];
                    [linkDict setObject:releaseNotesLink forKey:@"content"];
                    
                    NSString *edSignature = attributes[SUAppcastAttributeEDSignature];
                    if (edSignature != nil) {
                        [linkDict setObject:edSignature forKey:SUAppcastAttributeEDSignature];
                    }
                    
                    NSString *length = attributes[SUAppcastAttributeLength];
                    if (length != nil) {
                        [linkDict setObject:length forKey:SUAppcastAttributeLength];
                    }
                    
                    [dict setObject:linkDict forKey:SUAppcastElementReleaseNotesLink];
                }
            } else if ([name isEqualToString:SUAppcastElementDeltas]) {
                NSMutableArray *deltas = [NSMutableArray array];
                NSEnumerator *childEnum = [[node children] objectEnumerator];
                for (NSXMLNode *child in childEnum) {
                    if ([[child name] isEqualToString:SURSSElementEnclosure]) {
                        [deltas addObject:[self attributesOfNode:(NSXMLElement *)child]];
                    }
                }
                [dict setObject:deltas forKey:name];
            } else if ([name isEqualToString:SUAppcastElementTags]) {
                NSMutableArray *names = [NSMutableArray array];
                NSEnumerator *childEnum = [[node children] objectEnumerator];
                for (NSXMLNode *child in childEnum) {
                    NSString *childName = [self sparkleNamespacedNameOfNode:child];
                    if (childName) {
                        [names addObject:childName];
                    }
                }
                [dict setObject:names forKey:name];
            } else if ([name isEqualToString:SUAppcastElementInformationalUpdate]) {
                NSMutableSet *informationalUpdateVersions = [NSMutableSet set];
                NSEnumerator *childEnum = [[node children] objectEnumerator];
                for (NSXMLNode *child in childEnum) {
                    NSString *childName = [self sparkleNamespacedNameOfNode:child];
                    if ([childName isEqualToString:SUAppcastElementVersion]) {
                        NSString *version = child.stringValue;
                        if (version != nil) {
                            [informationalUpdateVersions addObject:version];
                        }
                    } else if ([childName isEqualToString:SUAppcastElementBelowVersion]) {
                        NSString *version = child.stringValue;
                        if (version != nil) {
                            // Denote version is used as an upper bound by using '<'
                            [informationalUpdateVersions addObject:[NSString stringWithFormat:@"<%@", version]];
                        }
                    }
                }
                [dict setObject:[informationalUpdateVersions copy] forKey:name];
            } else if (name != nil) {
                // add all other values as strings
                NSString *theValue = [[node stringValue] stringByTrimmingCharactersInSet:[NSCharacterSet whitespaceAndNewlineCharacterSet]];
                if (theValue != nil) {
                    [dict setObject:theValue forKey:name];
                }
            }
        }

        NSString *errString;
        SUAppcastItem *anItem = [[SUAppcastItem alloc] initWithDictionary:dict relativeToURL:appcastURL stateResolver:stateResolver signingValidationStatus:signingValidationStatus failureReason:&errString];
        
        if (anItem != nil) {
            [appcastItems addObject:anItem];
        } else {
            // An info-only update item could fail to be created when signing validation fails
            // Let's just resume creating the other appcast items in that case.
            if (signingValidationStatus != SPUAppcastSigningValidationStatusFailed) {
                SULog(SULogLevelError, @"Sparkle Updater: Failed to parse appcast item: %@.\nAppcast dictionary was: %@", errString, dict);
                if (errorp) *errorp = [NSError errorWithDomain:SUSparkleErrorDomain
                                                          code:SUAppcastParseError
                                                      userInfo:@{NSLocalizedDescriptionKey: errString}];
                
                return nil;
            }
        }
    }

    return appcastItems;
}
```

要点：

1. `enclosure` 与 `sparkle:criticalUpdate` 被扁平化为属性字典；`pubDate` 保持原始字符串而不解析为 `NSDate`，注释说明这是为了避免日期解析风险（L148-155）；`description` 保留内容与 `format` 属性（L156-169）。
2. `sparkle:releaseNotesLink`（L170-190）保留内容以及可选的 `edSignature`、`length` 属性，供后续下载发行说明后验签；`sparkle:deltas`（L191-199）遍历子节点，只收录名称为 `enclosure` 的子项属性字典；`sparkle:tags`（L200-209）收集子节点归一化名称列表。
3. `sparkle:informationalUpdate`（L210-228）收集 `sparkle:version` 子节点文本，并用前缀 `<` 编码 `sparkle:belowVersion` 的上界语义（L220-225），这直接影响后续 `isInformationalUpdateWithInformationalUpdateVersions:` 的判断。
4. 其他节点统一作为字符串去空白后写入字典（L229-235）。随后用 `SUAppcastItem initWithDictionary:relativeToURL:stateResolver:signingValidationStatus:failureReason:` 构造条目（L239）：成功则加入结果数组；失败时，只有在 Feed 签名状态不是 `Failed` 时才把错误写入 `errorp` 并返回 `nil`，若状态为 `Failed` 则跳过该条目并继续解析其余兼容条目（L241-254），注释说明这是为了让失败 Feed 中的纯信息条目解析失败不至于拖垮整个解析过程。

### 2.3 同名节点的本地化选择与过滤复制

原文件 `Sparkle/SUAppcast.m` L260-316：

```objc
- (NSXMLNode *)bestNodeInNodes:(NSArray *)nodes name:(NSString *)name SPU_OBJC_DIRECT
{
    // We use this method to pick out the localized version of a node when one's available.
    if ([nodes count] == 1)
        return [nodes objectAtIndex:0];
    else if ([nodes count] == 0)
        return nil;

    // Now that we reached here, we are dealing with multiple nodes
    NSMutableArray<NSString *> *languages = [NSMutableArray array];
    for (NSXMLElement *node in nodes) {
        NSString *nodeLanguage = [[node attributeForName:SUXMLLanguage] stringValue];
        NSString *language;
        if (nodeLanguage.length == 0) {
            language = @"en";
            
            SULog(SULogLevelError, @"Error: Multiple nodes for %@ element are present and one of them does not have %@ attribute specified. Defaulting to %@=\"en\" but not all versions of Sparkle handle an implicit set language. Please specify the %@ attribute explicitly for all %@ elements.", name, SUXMLLanguage, SUXMLLanguage, SUXMLLanguage, name);
        } else {
            language = nodeLanguage;
        }
        
        [languages addObject:language];
    }
    
    NSString *preferredLanguage = [[NSBundle preferredLocalizationsFromArray:languages] objectAtIndex:0];
    if (preferredLanguage == nil) {
        SULog(SULogLevelError, @"Error: Failed to obtain preferred localizations from %@ for node %@.", languages, name);
        
        return [nodes objectAtIndex:0];
    }
    
    NSUInteger preferredLanguageIndex = [languages indexOfObject:preferredLanguage];
    if (preferredLanguageIndex == NSNotFound) {
        SULog(SULogLevelError, @"Error: Failed to find preferred language index for %@ for node %@.", preferredLanguage, name);
        
        return [nodes objectAtIndex:0];
    }
    
    return [nodes objectAtIndex:preferredLanguageIndex];
}

- (SUAppcast *)copyByFilteringItems:(BOOL (^)(SUAppcastItem *))filterBlock
{
    SUAppcast *other = [SUAppcast new];
    NSMutableArray *newItems = [NSMutableArray new];
    
    for (SUAppcastItem *item in _items) {
        if (filterBlock(item)) {
            [newItems addObject:item];
        }
    }
    
    other->_items = newItems;
    other->_signingValidationStatus = _signingValidationStatus;
    other->_bundleIdentifiers = _bundleIdentifiers;
    return other;
}
```

要点：

1. `bestNodeInNodes:name:`（L260）在只有一个节点时直接返回、没有节点返回 `nil`；多个节点时读取每个节点的 `xml:lang` 属性，缺失则视为 `en` 并记录错误日志（L270-282）。
2. 通过 `preferredLocalizationsFromArray:` 取系统首选语言列表的第一项（L284），再在语言数组中找下标返回对应节点；若取首选语言或找下标失败则退回第一个节点（L285-296）。需要注意，若多个节点的语言相同，`indexOfObject:` 返回第一个匹配项。
3. `copyByFilteringItems:`（L301）用过滤块复制条目数组，同时复制 `_signingValidationStatus` 与 `_bundleIdentifiers`，因此后续多轮过滤不会丢失 Feed 信任状态与声明的 bundle identifier 列表。

## 3. `SUAppcastItem` 的字段、状态与信任降级

### 3.1 从状态对象读取布尔判定

原文件 `Sparkle/SUAppcastItem.m` L302-388：

```objc
- (BOOL)isDeltaUpdate
{
    NSDictionary *rssElementEnclosure = [_propertiesDictionary objectForKey:SURSSElementEnclosure];
    return [rssElementEnclosure objectForKey:SUAppcastAttributeDeltaFrom] != nil;
}

- (BOOL)isCriticalUpdate
{
    if (_state != nil) {
        return _state.criticalUpdate;
    } else {
        return _hasCriticalInformation;
    }
}

- (BOOL)isMajorUpgrade
{
    if (_state != nil) {
        return _state.majorUpgrade;
    } else {
        return NO;
    }
}

- (BOOL)minimumOperatingSystemVersionIsOK
{
    if (_state != nil) {
        return _state.minimumOperatingSystemVersionIsOK;
    } else {
        return YES;
    }
}

- (BOOL)maximumOperatingSystemVersionIsOK
{
    if (_state != nil) {
        return _state.maximumOperatingSystemVersionIsOK;
    } else {
        return YES;
    }
}

- (BOOL)minimumUpdateVersionIsOK
{
    if (_state != nil) {
        return _state.minimumUpdateVersionIsOK;
    } else {
        return YES;
    }
}

- (BOOL)arm64HardwareRequirementIsOK
{
    if (_state != nil) {
        return _state.arm64HardwareRequirementIsOK;
    } else {
        return YES;
    }
}

- (BOOL)isMacOsUpdate
{
    return _osString == nil || [_osString isEqualToString:SUAppcastAttributeValueMacOS];
}

- (NSDate *)date
{
    NSString *dateString = _dateString;
    if (dateString == nil) {
        return nil;
    }
    
    NSDateFormatter* dateFormatter = [[NSDateFormatter alloc] init];
    dateFormatter.locale = [[NSLocale alloc] initWithLocaleIdentifier:@"en_US"];
    dateFormatter.dateFormat = @"E, dd MMM yyyy HH:mm:ss Z";
    
    return [dateFormatter dateFromString:dateString];
}

- (BOOL)isInformationOnlyUpdate
{
    if (_state != nil) {
        return _state.informationalUpdate;
    } else {
        return (_informationalUpdateVersions != nil && _informationalUpdateVersions.count == 0);
    }
}
```

要点：

1. `isDeltaUpdate` 检查原始 `enclosure` 属性字典是否包含 `sparkle:deltaFrom`（L302-306）；其余环境判定（`isCriticalUpdate`、`isMajorUpgrade`、`minimumOperatingSystemVersionIsOK`、`maximumOperatingSystemVersionIsOK`、`minimumUpdateVersionIsOK`、`arm64HardwareRequirementIsOK`、`isInformationOnlyUpdate`）优先读取 `_state`，若 `_state` 为空则回退到兼容默认值（多数为 `YES` 或 `_hasCriticalInformation`）。
2. `isMacOsUpdate`（L362-365）在 `osString` 为空或等于 `macOS` 时为真；`date`（L367-379）用固定格式 `E, dd MMM yyyy HH:mm:ss Z` 与 `en_US` locale 解析 `pubDate` 字符串，解析失败返回 `nil`。
3. 这套“状态对象优先、旧初始化器回退”的结构使同一 `SUAppcastItem` 可以在解析时一次性计算所有与宿主相关的判定，又保留旧 API 的兼容行为。

### 3.2 版本号提取与失败 Feed 的版本清洗

原文件 `Sparkle/SUAppcastItem.m` L455-505：

```objc
- (nullable instancetype)initWithDictionary:(NSDictionary *)dict relativeToURL:(NSURL * _Nullable)appcastURL stateResolver:(SPUAppcastItemStateResolver * _Nullable)stateResolver resolvedState:(SPUAppcastItemState * _Nullable)resolvedState signingValidationStatus:(SPUAppcastSigningValidationStatus)signingValidationStatus failureReason:(NSString *__autoreleasing *)error
{
    self = [super init];
    if (self) {
        _signingValidationStatus = signingValidationStatus;
        _title = [(NSString *)[dict objectForKey:SURSSElementTitle] copy];
        
        NSDictionary *enclosure = [dict objectForKey:SURSSElementEnclosure];

        // Try to find a version string.
        // Finding the new version number from the RSS feed is a little bit hacky. There are a few ways:
        // 1. A "sparkle:version" attribute on the enclosure tag, an extension from the RSS spec.
        // 2. If there isn't a version attribute, see if there is a version element (this is now the recommended path).
        // 3. If there isn't a version element, Sparkle will parse the path in the enclosure, expecting
        //    that it will look like this: http://something.com/YourApp_0.5.zip. It'll read whatever's between the last
        //    underscore and the last period as the version number. So name your packages like this: APPNAME_VERSION.extension.
        //    The big caveat with this is that you can't have underscores in your version strings, as that'll confuse Sparkle.
        //    Feel free to change the separator string to a hyphen or something more suited to your needs if you like.
        NSString *newVersion = [enclosure objectForKey:SUAppcastAttributeVersion];
        if (newVersion == nil) {
            // Get version from the item
            newVersion = [dict objectForKey:SUAppcastElementVersion];
        }
        if (newVersion == nil)
        {
            // No sparkle:version element/attribute anywhere?
            SULog(SULogLevelError, @"warning: Item '%@' is missing '<%@>' element. Version comparison may be unreliable. Please always specify %@", _title, SUAppcastElementVersion, SUAppcastElementVersion);

            // Grabbing the version from the URL is not properly documented or encouraged.
            // Not supporting it for appcast signing
            if (signingValidationStatus == SPUAppcastSigningValidationStatusSkipped) {
                // Separate the url by underscores and take the last component, as that'll be closest to the end,
                // then we remove the extension. Hopefully, this will be the version.
                NSArray<NSString *> *fileComponents = [(NSString *)[enclosure objectForKey:SURSSAttributeURL] componentsSeparatedByString:@"_"];
                if ([fileComponents count] > 1) {
                    newVersion = [[fileComponents lastObject] stringByDeletingPathExtension];
                }
            }
        }

        if (newVersion == nil) {
            if (error) {
                *error = [NSString stringWithFormat:@"Feed item lacks %@ element, and version couldn't be deduced.", SUAppcastElementVersion];
            }
            return nil;
        }
        
        if (signingValidationStatus == SPUAppcastSigningValidationStatusFailed) {
            newVersion = SPUSanitizeUntrustedVersionString(newVersion, SUAppcastElementVersion);
        }

```

要点：

1. 版本号来源依次为：`enclosure` 的 `sparkle:version` 属性、item 顶层的 `sparkle:version` 元素、以及（仅当 Feed 签名状态为 `Skipped` 时）从 enclosure URL 文件名最后一个下划线之后、去掉扩展名的片段（L464-492）。若仍取不到版本号，报错并返回 `nil`（L495-500）。
2. 注释解释了从 URL 猜测版本号不被文档推荐、也不适用于已签名 Feed；因此只有在未启用 Feed 签名（`Skipped`）时才允许这条兼容路径，签名 Feed 缺失版本号会直接解析失败。
3. 当 Feed 签名状态为 `Failed`（可恢复模式下进入）时，版本字符串会经过 `SPUSanitizeUntrustedVersionString` 清洗（L502-504）；这一步与后面 `Failed` 状态下对描述、critical 标记、发行说明链接等的屏蔽共同构成“失败 Feed 只允许受限使用”的降级策略。

### 3.3 enclosure URL、协议限制与签名对象

原文件 `Sparkle/SUAppcastItem.m` L597-641：

```objc
        NSString *enclosureURLString = [enclosure objectForKey:SURSSAttributeURL];
        if (enclosureURLString == nil && infoURL == nil) {
            if (error) {
                *error = @"Feed item's enclosure lacks URL";
            }
            return nil;
        }
        
        if (enclosureURLString) {
            NSString *enclosureLengthString = [enclosure objectForKey:SURSSAttributeLength];
            long long contentLength = 0;
            if (enclosureLengthString != nil) {
                contentLength = [enclosureLengthString longLongValue];
            }
            _contentLength = (contentLength > 0) ? (uint64_t)contentLength : 0;
        }

        if (enclosureURLString) {
            // Sparkle used to always URL-encode, so for backwards compatibility spaces in URLs must be forgiven.
            NSString *fileURLString = [enclosureURLString stringByReplacingOccurrencesOfString:@" " withString:@"%20"];
            
            NSURL *fileURL;
            if (appcastURL != nil) {
                fileURL = [NSURL URLWithString:fileURLString relativeToURL:appcastURL];
            } else {
                fileURL = [NSURL URLWithString:fileURLString];
            }
            
            if (fileURL != nil && ([fileURL.scheme caseInsensitiveCompare:@"http"] == NSOrderedSame || [fileURL.scheme caseInsensitiveCompare:@"https"] == NSOrderedSame)) {
                _fileURL = fileURL;
            } else {
                if (error) {
                    *error = [NSString stringWithFormat:@"File URL must have a http or https URL scheme: %@", fileURLString];
                }
                return nil;
            }
        }
        if (enclosure) {
            _signatures = [[SUSignatures alloc] initWithEd:[enclosure objectForKey:SUAppcastAttributeEDSignature]
#if SPARKLE_BUILD_LEGACY_DSA_SUPPORT
                                                       dsa:[enclosure objectForKey:SUAppcastAttributeDSASignature]
#endif
            ];
            _osString = [enclosure objectForKey:SUAppcastAttributeOsType];
        }
```

要点：

1. 读取 enclosure 的 `length` 属性，只有大于 0 才记为 `_contentLength`（L605-612）；解析 enclosure URL 时先把空格替换为 `%20` 以兼容旧版 Sparkle 的自动编码行为（L614-616），相对 URL 会相对 Appcast URL 解析（L619-623）。
2. 只接受 `http` 或 `https` 协议的 enclosure URL，其他协议直接报错并返回 `nil`（L625-632）。随后用 `SUSignatures` 解析 `edSignature` 与（在启用旧 DSA 支持构建时）`dsaSignature`（L634-641），并把 `os` 属性写入 `_osString`。

### 3.4 critical 标记、状态解析与失败 Feed 的信任边界

原文件 `Sparkle/SUAppcastItem.m` L691-750：

```objc
        // Grab critical update information
        // Critical update information is not to be trusted if appcast wasn't signed correctly
        NSDictionary * _Nullable criticalUpdateDictionary;
        if (signingValidationStatus == SPUAppcastSigningValidationStatusFailed) {
            criticalUpdateDictionary = nil;
        } else {
            NSDictionary * _Nullable criticalUpdateDictionaryFromAppcast = (NSDictionary *)[dict objectForKey:SUAppcastElementCriticalUpdate];
            NSArray *tags = [dict objectForKey:SUAppcastElementTags];
            
            if (criticalUpdateDictionaryFromAppcast != nil) {
                criticalUpdateDictionary = criticalUpdateDictionaryFromAppcast;
            } else if ([tags isKindOfClass:[NSArray class]] && [tags containsObject:SUAppcastElementCriticalUpdate]) {
                // Legacy path where critical update used to be a tag without a specified version
                criticalUpdateDictionary = @{};
            } else {
                // No critical info present
                criticalUpdateDictionary = nil;
            }
        }
        
        _hasCriticalInformation = (criticalUpdateDictionary != nil);
        
        if (stateResolver != nil) {
            _state = [(SPUAppcastItemStateResolver * _Nonnull)stateResolver resolveStateWithInformationalUpdateVersions:_informationalUpdateVersions minimumUpdateVersion:_minimumUpdateVersion minimumOperatingSystemVersion:_minimumSystemVersion maximumOperatingSystemVersion:_maximumSystemVersion minimumAutoupdateVersion:_minimumAutoupdateVersion criticalUpdateDictionary:criticalUpdateDictionary hardwareRequirements:_hardwareRequirements];
        } else {
            // Note state still may be nil if a deprecated initializer is used
            _state = resolvedState;
        }
        
        // Note this needs to be checked after creating _state and _informationalUpdateVersions
        if (signingValidationStatus == SPUAppcastSigningValidationStatusFailed && [self isInformationOnlyUpdate]) {
            if (error != nil) {
                *error = @"Informational update is rejected because signing validation on feed failed";
            }
            return nil;
        }
        
        // Even when the update is not an informational only update, the link may be referenced elsewhere
        // If signing validation on appcast failed, the link is not to be trusted anywhere
        _infoURL = (signingValidationStatus != SPUAppcastSigningValidationStatusFailed) ? infoURL : nil;
        
        NSString* rolloutIntervalString = [(NSString *)[dict objectForKey:SUAppcastElementPhasedRolloutInterval] copy];
        if (rolloutIntervalString != nil) {
            _phasedRolloutInterval = @(rolloutIntervalString.integerValue);
        }

        NSString *shortVersionString = [enclosure objectForKey:SUAppcastAttributeShortVersionString];
        if (nil == shortVersionString) {
            shortVersionString = [dict objectForKey:SUAppcastElementShortVersionString]; // fall back on the <item>
        }
        
        if (shortVersionString != nil && signingValidationStatus == SPUAppcastSigningValidationStatusFailed) {
            shortVersionString = SPUSanitizeUntrustedVersionString(shortVersionString, SUAppcastElementShortVersionString);
        }

        if (shortVersionString) {
            _displayVersionString = [shortVersionString copy];
        } else {
            _displayVersionString = [_versionString copy];
        }
```

要点：

1. critical 信息在 Feed 签名状态为 `Failed` 时被强制清空（L693-696）；否则优先取 `sparkle:criticalUpdate` 字典，若不存在但 `sparkle:tags` 含有 `criticalUpdate`，则使用空字典兼容旧标签写法（L697-708）。`_hasCriticalInformation` 取决于最终字典是否为 `nil`。
2. 存在 `stateResolver` 时调用 `resolveStateWithInformationalUpdateVersions:minimumUpdateVersion:...hardwareRequirements:` 一次性计算状态对象（L713-714）；否则使用调用方传入的 `resolvedState`（L715-718）。
3. 状态计算完成后，若 Feed 签名失败且该条目属于“纯信息更新”，直接以 `"Informational update is rejected because signing validation on feed failed"` 返回 `nil`（L720-726）；普通更新的 `infoURL` 在签名失败时也会被清空（L728-730），防止失败 Feed 把用户引导到未受信任的链接。
4. 读取 `sparkle:phasedRolloutInterval` 并转为 `NSNumber`（L732-735），读取 `shortVersionString`（优先 enclosure 属性、其次 item 元素，失败 Feed 同样清洗，L737-744），缺失时用版本字符串作为显示版本（L746-750）。

### 3.5 安装类型、增量元数据与发行说明 URL

原文件 `Sparkle/SUAppcastItem.m` L752-815：

```objc
        NSString *chosenInstallationType;
#if SPARKLE_BUILD_PACKAGE_SUPPORT
        NSString *attributeInstallationType = [enclosure objectForKey:SUAppcastAttributeInstallationType];
        if (attributeInstallationType == nil) {
            // If we have a bare package, assume installation type is guided package
            // Otherwise assume we have a normal application inside an archive
            if ([_fileURL.pathExtension isEqualToString:@"pkg"] || [_fileURL.pathExtension isEqualToString:@"mpkg"]) {
                chosenInstallationType = SPUInstallationTypeGuidedPackage;
            } else
            {
                chosenInstallationType = SPUInstallationTypeApplication;
            }
        } else if (!SPUValidInstallationType(attributeInstallationType)) {
            if (error != NULL) {
                *error = [NSString stringWithFormat:@"Feed item's enclosure lacks valid %@ (found %@)", SUAppcastAttributeInstallationType, attributeInstallationType];
            }
            return nil;
        } else {
            chosenInstallationType = attributeInstallationType;
        }
#else
        chosenInstallationType = SPUInstallationTypeApplication;
#endif
        
        if (signingValidationStatus == SPUAppcastSigningValidationStatusFailed && ![chosenInstallationType isEqualToString:SPUInstallationTypeApplication]) {
            if (error != NULL) {
                *error = @"Package based install update is rejected because signing validation on feed failed";
            }
            return nil;
        }
        
        _installationType = [chosenInstallationType copy];
        
        NSString *enclosureDeltaSparkleExecutableSize = [enclosure objectForKey:SUAppcastAttributeDeltaFromSparkleExecutableSize];
        if (enclosureDeltaSparkleExecutableSize != nil) {
            long long sparkleExecutableSize = [enclosureDeltaSparkleExecutableSize longLongValue];
            if (sparkleExecutableSize > 0) {
                _deltaFromSparkleExecutableSize = @(sparkleExecutableSize);
            }
        }
        
        NSString *enclosureDeltaSparkleLocales = [enclosure objectForKey:SUAppcastAttributeDeltaFromSparkleLocales];
        if (enclosureDeltaSparkleLocales != nil) {
            NSMutableSet<NSString *> *expectedLocales = [NSMutableSet set];
            
            NSArray<NSString *> *locales = [enclosureDeltaSparkleLocales componentsSeparatedByString:@","];
            NSUInteger localeIndex = 0;
            for (NSString *locale in locales) {
                if (locale.length != 0 && ![locale containsString:@"."] && ![locale containsString:@"/"]) {
                    [expectedLocales addObject:locale];
                    localeIndex++;
                    
                    // Place an upper limit on the number of locales we process
                    if (localeIndex >= DELTA_EXPECTED_LOCALES_LIMIT) {
                        break;
                    }
                } else {
                    SULog(SULogLevelError, @"Ignoring expected delta locale '%@' because it contains a period or slash or is empty", locale);
                }
            }
            
            _deltaFromSparkleLocales = [expectedLocales copy];
        }

```

要点：

1. 启用包支持时，安装类型优先取 `sparkle:installationType` 属性；缺失时按文件扩展名推断：`.pkg` 或 `.mpkg` 视为引导安装包，否则视为普通应用归档（L752-763）。若属性存在但不在允许值集合内，报错返回 `nil`（L764-769）；未启用包支持时固定为应用类型（L772-774）。
2. 若 Feed 签名状态为 `Failed` 且安装类型不是普通应用，直接拒绝该条目（L776-780），避免失败 Feed 触发安装包路径；这与 3.4 节拒绝纯信息条目、清空链接一起限制失败 Feed 的能力面。
3. 增量元数据来自 enclosure 的 `sparkle:deltaFromSparkleExecutableSize` 与 `sparkle:deltaFromSparkleLocales`（L785-814）：前者只接受大于 0 的整数；后者按逗号分隔、拒绝空项与包含 `.` 或 `/` 的项，并设置 `DELTA_EXPECTED_LOCALES_LIMIT` 上限（L799-811）。这些值在 7.2 节用于判断本机 Sparkle 是否适合应用该增量包。

### 3.6 发行说明链接与嵌套增量条目

原文件 `Sparkle/SUAppcastItem.m` L816-890：

```objc
        // Find the appropriate release notes URL.
        // Release notes is not to be trusted if signing validation on appcast failed
        NSDictionary *releaseNotesLinkDictionary = [dict objectForKey:SUAppcastElementReleaseNotesLink];
        if (signingValidationStatus != SPUAppcastSigningValidationStatusFailed && releaseNotesLinkDictionary != nil) {
            NSString *releaseNotesString = [releaseNotesLinkDictionary objectForKey:@"content"];
            if (releaseNotesString != nil) {
                NSURL *url;
                if (appcastURL != nil) {
                    url = [NSURL URLWithString:releaseNotesString relativeToURL:appcastURL];
                } else {
                    url = [NSURL URLWithString:releaseNotesString];
                }
                if (url != nil && ([url.scheme caseInsensitiveCompare:@"http"] == NSOrderedSame || [url.scheme caseInsensitiveCompare:@"https"] == NSOrderedSame)) {
                    _releaseNotesURL = url;
                } else {
                    SULog(SULogLevelError, @"Release notes must have a http or https URL scheme: %@", releaseNotesString);
                    _releaseNotesURL = nil;
                }
            } else if ([_itemDescription hasPrefix:@"http://"] || [_itemDescription hasPrefix:@"https://"]) { // if the description starts with http:// or https:// use that.
                _releaseNotesURL = [NSURL URLWithString:(NSString * _Nonnull)_itemDescription];
            } else {
                _releaseNotesURL = nil;
            }
            
            _releaseNotesSignatures = [[SUSignatures alloc] initWithEd:[releaseNotesLinkDictionary objectForKey:SUAppcastAttributeEDSignature]
    #if SPARKLE_BUILD_LEGACY_DSA_SUPPORT
                                                       dsa:nil
    #endif
            ];
            
            long long releaseNotesLength = [(NSString *)[releaseNotesLinkDictionary objectForKey:SUAppcastAttributeLength] longLongValue];
            _releaseNotesContentLength = (releaseNotesLength > 0) ? (uint64_t)releaseNotesLength : 0;
        }
        
        // Get full release notes URL if informed.
        // Full release notes is not to be trusted if signing validation on appcast failed
        NSString *fullReleaseNotesString = [dict objectForKey:SUAppcastElementFullReleaseNotesLink];
        if (signingValidationStatus != SPUAppcastSigningValidationStatusFailed && fullReleaseNotesString != nil) {
            NSURL *url;
            if (appcastURL != nil) {
                url = [NSURL URLWithString:fullReleaseNotesString relativeToURL:appcastURL];
            } else {
                url = [NSURL URLWithString:fullReleaseNotesString];
            }
            if (url != nil && ([url.scheme caseInsensitiveCompare:@"http"] == NSOrderedSame || [url.scheme caseInsensitiveCompare:@"https"] == NSOrderedSame)) {
                _fullReleaseNotesURL = url;
            } else {
                SULog(SULogLevelError, @"Full release notes must have a http or https URL scheme: %@", fullReleaseNotesString);
                _fullReleaseNotesURL = nil;
            }
        } else {
            _fullReleaseNotesURL = nil;
        }

        NSArray *deltaDictionaries = [dict objectForKey:SUAppcastElementDeltas];
        if (deltaDictionaries) {
            NSMutableDictionary *deltas = [NSMutableDictionary dictionary];
            for (NSDictionary *deltaDictionary in deltaDictionaries) {
                NSString *deltaFrom = [deltaDictionary objectForKey:SUAppcastAttributeDeltaFrom];
                if (!deltaFrom) continue;

                NSMutableDictionary *fakeAppCastDict = [dict mutableCopy];
                [fakeAppCastDict removeObjectForKey:SUAppcastElementDeltas];
                [fakeAppCastDict setObject:deltaDictionary forKey:SURSSElementEnclosure];
                SUAppcastItem *deltaItem = [[SUAppcastItem alloc] initWithDictionary:fakeAppCastDict relativeToURL:appcastURL state:_state signingValidationStatus:_signingValidationStatus];

                if (deltaItem != nil) {
                    [deltas setObject:deltaItem forKey:deltaFrom];
                }
            }
            _deltaUpdates = deltas;
        }
    }
    return self;
}
```

要点：

1. 发行说明链接只在 Feed 签名状态不是 `Failed` 时解析（L819），只接受 `http`/`https`；同时记录随链接给出的 `edSignature` 与 `length`（L840-847），供 `SPUReleaseNotesDriver` 下载后校验。`fullReleaseNotesLink` 同样受签名失败屏蔽并限制协议（L852-868）。
2. `sparkle:deltas` 中的每个字典被包装成新的 item：复制父 item 的字典、移除 `deltas`、把当前增量字典替换为 `enclosure`，再以父 item 已解析的 `_state` 和相同签名状态调用初始化器（L870-885）；结果按 `sparkle:deltaFrom` 键（即来源宿主版本）存入 `_deltaUpdates`。
3. 因为嵌套初始化时直接传入 `_state`（不再调用 `stateResolver`），增量条目与父条目共享同一组系统/硬件/关键更新判定；但版本、URL、签名、文件长度等仍来自各自的 enclosure 字段。

## 4. 状态判定与版本比较

### 4.1 最小更新版本、系统上下界、关键更新与纯信息更新

原文件 `Sparkle/SPUAppcastItemStateResolver.m` L42-125：

```objc
- (BOOL)isMinimumUpdateVersionOK:(NSString * _Nullable)minimumUpdateVersion SPU_OBJC_DIRECT
{
    NSString *hostVersion = _hostVersion;
    
    BOOL minimumVersionOK = YES;
    if (minimumUpdateVersion != nil && ![minimumUpdateVersion isEqualToString:@""]) {
        minimumVersionOK = [_applicationVersionComparator compareVersion:(NSString * _Nonnull)minimumUpdateVersion toVersion:hostVersion] != NSOrderedDescending;
    }
    return minimumVersionOK;
}

- (BOOL)isMinimumOperatingSystemVersionOK:(NSString * _Nullable)minimumSystemVersion SPU_OBJC_DIRECT
{
    BOOL minimumVersionOK = YES;
    if (minimumSystemVersion != nil && ![minimumSystemVersion isEqualToString:@""]) {
        minimumVersionOK = [_standardVersionComparator compareVersion:(NSString * _Nonnull)minimumSystemVersion toVersion:[SUOperatingSystem systemVersionString]] != NSOrderedDescending;
    }
    return minimumVersionOK;
}

- (BOOL)isMaximumOperatingSystemVersionOK:(NSString * _Nullable)maximumSystemVersion SPU_OBJC_DIRECT
{
    BOOL maximumVersionOK = YES;
    if (maximumSystemVersion != nil && ![maximumSystemVersion isEqualToString:@""]) {
        maximumVersionOK = [_standardVersionComparator compareVersion:(NSString * _Nonnull)maximumSystemVersion toVersion:[SUOperatingSystem systemVersionString]] != NSOrderedAscending;
    }
    return maximumVersionOK;
}

+ (BOOL)isMinimumAutoupdateVersionOK:(NSString * _Nullable)minimumAutoupdateVersion hostVersion:(NSString *)hostVersion versionComparator:(id<SUVersionComparison>)versionComparator
 {
     return (minimumAutoupdateVersion.length == 0 || ([versionComparator compareVersion:hostVersion toVersion:(NSString * _Nonnull)minimumAutoupdateVersion] != NSOrderedAscending));
 }

- (BOOL)isMinimumAutoupdateVersionOK:(NSString * _Nullable)minimumAutoupdateVersion SPU_OBJC_DIRECT
 {
     return [[self class] isMinimumAutoupdateVersionOK:minimumAutoupdateVersion hostVersion:_hostVersion versionComparator:_applicationVersionComparator];
 }

- (BOOL)isCriticalUpdateWithCriticalUpdateDictionary:(NSDictionary * _Nullable)criticalUpdateDictionary SPU_OBJC_DIRECT
{
    // Check if any critical update info is provided
    if (criticalUpdateDictionary == nil) {
        return NO;
    }
    
    // If no critical version is supplied, then it is critical
    NSString *criticalVersion = criticalUpdateDictionary[SUAppcastAttributeVersion];
    if (criticalVersion == nil || ![criticalVersion isKindOfClass:[NSString class]]) {
        return YES;
    }
    
    // Update is only critical when coming from previous versions
    return ([_applicationVersionComparator compareVersion:_hostVersion toVersion:criticalVersion] == NSOrderedAscending);
}

- (BOOL)isInformationalUpdateWithInformationalUpdateVersions:(NSSet<NSString *> * _Nullable)informationalUpdateVersions SPU_OBJC_DIRECT
{
    if (informationalUpdateVersions == nil) {
        return NO;
    }
    
    // Informational only update regardless of version the app is updating from
    if (informationalUpdateVersions.count == 0) {
        return YES;
    }
    
    NSString *hostVersion = _hostVersion;
    
    // Informational update only for a set of host versions we're updating from
    if ([informationalUpdateVersions containsObject:hostVersion]) {
        return YES;
    }
    
    // If an informational update version has a '<' prefix, this is an informational update if
    // hostVersion < this info update version
    for (NSString *informationalUpdateVersion in informationalUpdateVersions) {
        if ([informationalUpdateVersion hasPrefix:@"<"] && [_applicationVersionComparator compareVersion:hostVersion toVersion:[informationalUpdateVersion substringFromIndex:1]] == NSOrderedAscending) {
            return YES;
        }
    }
    
    return NO;
}
```

要点：

1. `isMinimumUpdateVersionOK:` 用应用版本比较器比较 `minimumUpdateVersion` 与宿主当前版本，只有“最小更新版本不高于宿主”才为真（L42-51），用于阻止跨度过大的直接升级；操作系统最小/最大版本用标准比较器与 `systemVersionString` 比较（L53-69）。
2. `isMinimumAutoupdateVersionOK:` 在 `minimumAutoupdateVersion` 为空时返回真，否则要求宿主版本不低于该值（L71-79）；被 4.2 节用于标记 `majorUpgrade`。
3. `isCriticalUpdateWithCriticalUpdateDictionary:`（L81-96）：没有字典则为假；字典未提供 `version` 属性则直接视为关键更新；提供版本时只有“宿主版本低于该 critical 版本”才为真。
4. `isInformationalUpdateWithInformationalUpdateVersions:`（L98-125）：集合为 `nil` 为假；空集合表示无论来源版本都是纯信息更新；否则宿主版本命中集合，或集合中存在 `<` 前缀项且宿主低于该上界时，结果为真。

### 4.2 arm64 硬件要求判定与状态汇总

原文件 `Sparkle/SPUAppcastItemStateResolver.m` L127-180：

```objc
- (BOOL)isArm64HardwareRequirementOK:(NSSet<NSString *> *)hardwareRequirements minimumSystemVersion:(NSString *_Nullable )minimumSystemVersion SPU_OBJC_DIRECT
{
#if TARGET_CPU_X86_64
    // macOS 27+ will no longer support Intel Macs
    BOOL hasARM64Requirement;
    if (minimumSystemVersion.length > 0 && [_standardVersionComparator compareVersion:(NSString * _Nonnull)minimumSystemVersion toVersion:@"27.0"] != NSOrderedAscending) {
        hasARM64Requirement = YES;
    } else {
        hasARM64Requirement = [hardwareRequirements containsObject:SUAppcastElementHardwareRequirementARM64];
    }
    
    if (!hasARM64Requirement) {
        return YES;
    }
    
    // If the process is run under Rosetta, then the hardware is compatible
    // https://developer.apple.com/documentation/apple-silicon/about-the-rosetta-translation-environment
    int translatedResult = 0;
    size_t translatedResultSize = sizeof(translatedResult);
    if (sysctlbyname("sysctl.proc_translated", &translatedResult, &translatedResultSize, NULL, 0) == -1) {
        if (errno == ENOENT) {
            // Native x86_64 process
            return NO;
        }
        
        // An error occured
        SULog(SULogLevelError, @"Error: failed to detect if process is running under rosetta with error: %d", errno);
        return YES;
    }
    
    return (translatedResult == 1);
#else
    return YES;
#endif
}

- (SPUAppcastItemState *)resolveStateWithInformationalUpdateVersions:(NSSet<NSString *> * _Nullable)informationalUpdateVersions minimumUpdateVersion:(NSString * _Nullable)minimumUpdateVersion minimumOperatingSystemVersion:(NSString * _Nullable)minimumOperatingSystemVersion maximumOperatingSystemVersion:(NSString * _Nullable)maximumOperatingSystemVersion minimumAutoupdateVersion:(NSString * _Nullable)minimumAutoupdateVersion criticalUpdateDictionary:(NSDictionary * _Nullable)criticalUpdateDictionary hardwareRequirements:(NSSet<NSString *> *)hardwareRequirements
{
    BOOL informationalUpdate = [self isInformationalUpdateWithInformationalUpdateVersions:informationalUpdateVersions];
    
    BOOL minimumUpdateVersionIsOK = [self isMinimumUpdateVersionOK:minimumUpdateVersion];
    
    BOOL minimumOperatingSystemVersionIsOK = [self isMinimumOperatingSystemVersionOK:minimumOperatingSystemVersion];
    
    BOOL maximumOperatingSystemVersionIsOK = [self isMaximumOperatingSystemVersionOK:maximumOperatingSystemVersion];
    
    BOOL majorUpgrade = ![self isMinimumAutoupdateVersionOK:minimumAutoupdateVersion];
    
    BOOL criticalUpdate = [self isCriticalUpdateWithCriticalUpdateDictionary:criticalUpdateDictionary];
    
    BOOL arm64HardwareRequirementIsOK = [self isArm64HardwareRequirementOK:hardwareRequirements minimumSystemVersion:minimumOperatingSystemVersion];
    
    return [[SPUAppcastItemState alloc] initWithMajorUpgrade:majorUpgrade criticalUpdate:criticalUpdate informationalUpdate:informationalUpdate minimumUpdateVersionIsOK:minimumUpdateVersionIsOK minimumOperatingSystemVersionIsOK:minimumOperatingSystemVersionIsOK maximumOperatingSystemVersionIsOK:maximumOperatingSystemVersionIsOK arm64HardwareRequirementIsOK:arm64HardwareRequirementIsOK];
}
```

要点：

1. `isArm64HardwareRequirementOK:minimumSystemVersion:`（L127）在 `TARGET_CPU_X86_64` 构建下生效：当最低系统版本不低于 `27.0` 时自动视为存在 ARM64 要求，否则检查 `sparkle:hardwareRequirements` 是否包含 `arm64`（L129-136）。
2. 若存在 ARM64 要求，则通过 `sysctlbyname("sysctl.proc_translated")` 判断当前进程是否运行在 Rosetta 下（L142-157）：查询成功且值为 1 表示硬件兼容；返回 `ENOENT` 表示原生 x86_64 进程、不满足要求；其他错误时记录日志但返回 `YES`（宽松处理）。非 x86_64 构建直接返回 `YES`（L158-160）。
3. `resolveStateWithInformationalUpdateVersions:...`（L163）汇总六项判定并构造 `SPUAppcastItemState`（L163-179）：`majorUpgrade` 等于“最小自动更新版本不满足”，`criticalUpdate`、`informationalUpdate`、`minimumUpdateVersionIsOK`、`minimumOperatingSystemVersionIsOK`、`maximumOperatingSystemVersionIsOK`、`arm64HardwareRequirementIsOK` 分别来自上述方法。

### 4.3 版本文本切分与字符类型

原文件 `Sparkle/SUStandardVersionComparator.m` L32-95：

```objc
typedef NS_ENUM(NSInteger, SUCharacterType) {
    kNumberType,
    kStringType,
    kPeriodSeparatorType,
    kPunctuationSeparatorType,
    kWhitespaceSeparatorType,
    kDashType,
};

- (SUCharacterType)typeOfCharacter:(NSString *)character SPU_OBJC_DIRECT
{
    if ([character isEqualToString:@"."]) {
        return kPeriodSeparatorType;
    } else if ([character isEqualToString:@"-"]) {
        return kDashType;
    } else if ([[NSCharacterSet decimalDigitCharacterSet] characterIsMember:[character characterAtIndex:0]]) {
        return kNumberType;
    } else if ([[NSCharacterSet whitespaceAndNewlineCharacterSet] characterIsMember:[character characterAtIndex:0]]) {
        return kWhitespaceSeparatorType;
    } else if ([[NSCharacterSet punctuationCharacterSet] characterIsMember:[character characterAtIndex:0]]) {
        return kPunctuationSeparatorType;
    } else {
        return kStringType;
    }
}

- (BOOL)isSeparatorType:(SUCharacterType)characterType SPU_OBJC_DIRECT
{
    switch (characterType) {
        case kNumberType:
        case kStringType:
        case kDashType:
            return NO;
        case kPeriodSeparatorType:
        case kPunctuationSeparatorType:
        case kWhitespaceSeparatorType:
            return YES;
    }
}

// If type A and type B are some sort of separator, consider them to be equal
- (BOOL)isEqualCharacterTypeClassForTypeA:(SUCharacterType)typeA typeB:(SUCharacterType)typeB SPU_OBJC_DIRECT
{
    switch (typeA) {
        case kNumberType:
        case kStringType:
        case kDashType:
            return (typeA == typeB);
        case kPeriodSeparatorType:
        case kPunctuationSeparatorType:
        case kWhitespaceSeparatorType: {
            switch (typeB) {
                case kPeriodSeparatorType:
                case kPunctuationSeparatorType:
                case kWhitespaceSeparatorType:
                    return YES;
                case kNumberType:
                case kStringType:
                case kDashType:
                    return NO;
            }
        }
    }
}
```

要点：

1. 字符类型枚举包含数字、普通字符串、句点、其他标点、空白和连字符六类（L32-39）。`typeOfCharacter:`（L41-56）先判断 `.` 与 `-`，再判断十进制数字、空白、标点，其余归为字符串类型。
2. 分隔符类型定义为句点、其他标点和空白（L58-70）；`kDashType` 被单独归类，在 4.4 节切分时直接终止后续解析，表示连字符后的预发布/构建信息不参与比较。
3. `isEqualCharacterTypeClassForTypeA:typeB:`（L73-95）把三种分隔符视为同一类，数字、字符串、连字符则要求类型完全相同；这是版本比较时“把 1-2 与 1.2 的标点差异归一化”的基础。

### 4.4 版本切段

原文件 `Sparkle/SUStandardVersionComparator.m` L97-131：

```objc
- (NSMutableArray<NSString *> *)splitVersionString:(NSString *)version SPU_OBJC_DIRECT
{
    NSString *character;
    NSMutableString *s;
    NSUInteger i, n;
    SUCharacterType oldType, newType;
    NSMutableArray<NSString *> *parts = [NSMutableArray array];
    if ([version length] == 0) {
        // Nothing to do here
        return parts;
    }
    s = [[version substringToIndex:1] mutableCopy];
    oldType = [self typeOfCharacter:s];
    n = [version length] - 1;
    for (i = 1; i <= n; ++i) {
        character = [version substringWithRange:NSMakeRange(i, 1)];
        newType = [self typeOfCharacter:character];
        if (newType == kDashType) {
            break;
        }
        if (oldType != newType || [self isSeparatorType:oldType]) {
            // We've reached a new segment
            NSString *aPart = [[NSString alloc] initWithString:s];
            [parts addObject:aPart];
            [s setString:character];
        } else {
            // Add character to string and continue
            [s appendString:character];
        }
        oldType = newType;
    }

    // Add the last part onto the array
    [parts addObject:[NSString stringWithString:s]];
    return parts;
```

要点：

1. 空字符串返回空数组（L104-107）；否则用首字符初始化片段，逐字符扫描：遇到连字符直接 `break`（L114-116），此后内容被忽略；当字符类型变化或旧片段属于分隔符类型时，把当前片段加入数组并以当前字符开新片段（L117-125）。
2. 循环结束后把最后一段加入数组（L130）。因此 `1.0.0` 会被切成数字与分隔符交替的片段，而 `1.0-beta` 中的 `-beta` 不会进入结果；连续的不同类型分隔符（如 `. `）会被分开成多个分隔符片段。
3. 该切分规则与 `balanceVersionPartsA:partsB:`、`compareVersion:toVersion:` 配合使用，构成 Sparkle 的标准版本比较语义；更新项选择、最小系统/自动更新版本判断和安装期防降级均调用该比较器。

### 4.5 数字/句点前缀补齐

原文件 `Sparkle/SUStandardVersionComparator.m` L134-181：

```objc
// This returns the count of number and period parts at the beginning of the version
// See -balanceVersionPartsA:partsB below
- (NSUInteger)countOfNumberAndPeriodStartingParts:(NSArray<NSString *> *)parts SPU_OBJC_DIRECT
{
    NSUInteger count = 0;
    for (NSString *part in parts) {
        SUCharacterType characterType = [self typeOfCharacter:part];
        
        if (characterType == kNumberType || characterType == kPeriodSeparatorType) {
            count++;
        } else {
            break;
        }
    }
    return count;
}

// See -balanceVersionPartsA:partsB below
- (void)addNumberAndPeriodPartsToParts:(NSMutableArray<NSString *> *)toParts toNumberAndPeriodPartsCount:(NSUInteger)toNumberAndPeriodPartsCount fromParts:(NSArray<NSString *> *)fromParts fromNumberAndPeriodPartsCount:(NSUInteger)fromNumberAndPeriodPartsCount SPU_OBJC_DIRECT
{
    NSUInteger partsCountDifference = (fromNumberAndPeriodPartsCount - toNumberAndPeriodPartsCount);
    
    for (NSUInteger insertionIndex = toNumberAndPeriodPartsCount; insertionIndex < toNumberAndPeriodPartsCount + partsCountDifference; insertionIndex++) {
        SUCharacterType typeA = [self typeOfCharacter:fromParts[insertionIndex]];
        if (typeA == kPeriodSeparatorType) {
            [toParts insertObject:@"." atIndex:insertionIndex];
        } else if (typeA == kNumberType) {
            [toParts insertObject:@"0" atIndex:insertionIndex];
        } else {
            // It should not be possible to get here
            assert(false);
        }
    }
}

// If one version starts with "1.0.0" and the other starts with "1.1" we make sure they're balanced
// such that the latter version now becomes "1.1.0". This helps ensure that versions like "1.0" and "1.0.0" are equal.
- (void)balanceVersionPartsA:(NSMutableArray<NSString *> *)partsA partsB:(NSMutableArray<NSString *> *)partsB SPU_OBJC_DIRECT
{
    NSUInteger partANumberAndPeriodPartsCount = [self countOfNumberAndPeriodStartingParts:partsA];
    NSUInteger partBNumberAndPeriodPartsCount = [self countOfNumberAndPeriodStartingParts:partsB];
    
    if (partANumberAndPeriodPartsCount > partBNumberAndPeriodPartsCount) {
        [self addNumberAndPeriodPartsToParts:partsB toNumberAndPeriodPartsCount:partBNumberAndPeriodPartsCount fromParts:partsA fromNumberAndPeriodPartsCount:partANumberAndPeriodPartsCount];
    } else if (partBNumberAndPeriodPartsCount > partANumberAndPeriodPartsCount) {
        [self addNumberAndPeriodPartsToParts:partsA toNumberAndPeriodPartsCount:partANumberAndPeriodPartsCount fromParts:partsB fromNumberAndPeriodPartsCount:partBNumberAndPeriodPartsCount];
    }
}
```

要点：

1. `countOfNumberAndPeriodStartingParts:`（L136）从片段数组开头统计连续“数字或句点”片段的数量，遇到其他类型即停止（L139-147）。
2. `addNumberAndPeriodPartsToParts:...`（L152）在较短数组的对应位置按较长数组的片段类型插入 `.` 或 `0`（L156-166）；`balanceVersionPartsA:partsB:`（L171）比较两侧前缀长度后调用补齐。注释举例：`1.0.0` 与 `1.1` 比较时把后者补成 `1.1.0`，保证 `1.0` 与 `1.0.0` 相等（L169-170）。

### 4.6 逐段比较与尾部规则

原文件 `Sparkle/SUStandardVersionComparator.m` L183-273：

```objc
- (NSComparisonResult)compareVersion:(NSString *)versionA toVersion:(NSString *)versionB
{
    NSMutableArray<NSString *> *splitPartsA = [self splitVersionString:versionA];
    NSMutableArray<NSString *> *splitPartsB = [self splitVersionString:versionB];
    
    [self balanceVersionPartsA:splitPartsA partsB:splitPartsB];
    
    NSArray<NSString *> *partsA = splitPartsA;
    NSArray<NSString *> *partsB = splitPartsB;

    NSString *partA, *partB;
    NSUInteger i, n;
    long long valueA, valueB;
    SUCharacterType typeA, typeB;

    n = MIN([partsA count], [partsB count]);
    for (i = 0; i < n; ++i) {
        partA = [partsA objectAtIndex:i];
        partB = [partsB objectAtIndex:i];

        typeA = [self typeOfCharacter:partA];
        typeB = [self typeOfCharacter:partB];

        // Compare types
        if ([self isEqualCharacterTypeClassForTypeA:typeA typeB:typeB]) {
            // Same type; we can compare
            if (typeA == kNumberType) {
                valueA = [partA longLongValue];
                valueB = [partB longLongValue];
                if (valueA > valueB) {
                    return NSOrderedDescending;
                } else if (valueA < valueB) {
                    return NSOrderedAscending;
                }
            } else if (typeA == kStringType) {
                NSComparisonResult result = [partA compare:partB];
                if (result != NSOrderedSame) {
                    return result;
                }
            }
        } else {
            // Not the same type? Now we have to do some validity checking
            if (typeA != kStringType && typeB == kStringType) {
                // typeA wins
                return NSOrderedDescending;
            } else if (typeA == kStringType && typeB != kStringType) {
                // typeB wins
                return NSOrderedAscending;
            } else {
                // One is a number and the other is a period. The period is invalid
                if (typeA == kNumberType) {
                    return NSOrderedDescending;
                } else {
                    return NSOrderedAscending;
                }
            }
        }
    }
    // The versions are equal up to the point where they both still have parts
    // Lets check to see if one is larger than the other
    if ([partsA count] != [partsB count]) {
        // Yep. Lets get the next part of the larger
        // n holds the index of the part we want.
        NSString *missingPart;
        SUCharacterType missingType;
        NSComparisonResult shorterResult, largerResult;

        if ([partsA count] > [partsB count]) {
            missingPart = [partsA objectAtIndex:n];
            shorterResult = NSOrderedAscending;
            largerResult = NSOrderedDescending;
        } else {
            missingPart = [partsB objectAtIndex:n];
            shorterResult = NSOrderedDescending;
            largerResult = NSOrderedAscending;
        }

        missingType = [self typeOfCharacter:missingPart];
        // Check the type
        if (missingType == kStringType) {
            // It's a string. Shorter version wins
            return shorterResult;
        } else {
            // It's a number/period. Larger version wins
            return largerResult;
        }
    }

    // The 2 strings are identical
    return NSOrderedSame;
}
```

要点：

1. `compareVersion:toVersion:`（L183）先切分并补齐两份片段数组（L185-188），然后只遍历较短长度 `n`（L198）。同类型片段：数字转为 `long long` 比较（L209-216），字符串用 `compare:` 比较（L217-221），分隔符类型视为相等（跳跃）。
2. 类型不同时的规则（L223-238）：数字/分隔符等非字符串类型胜过字符串类型；若都不是字符串（即一方数字、一方句点），数字方胜过句点方。这一规则使 `1.0` 与 `1.0a` 比较时带字符串尾部的后者反而更小（与注释“字符串后缀表示预发布”的语义一致）。
3. 所有公共片段相等但长度不同时（L243-269），查看较长数组的下一个片段：若属于字符串类型，则较短版本胜出；若属于数字或句点，则较长版本胜出。全部片段与长度都一致时返回 `NSOrderedSame`（L271-272）。
4. 需要强调：这是纯静态阅读得到的语义描述，未通过任何测试向量验证；真实 Appcast 中的版本字符串形态差异较大，使用时应以该源码逻辑为准。

## 5. Appcast 拉取、Feed 签名与候选选择

### 5.1 请求构造与签名校验入口

原文件 `Sparkle/SUAppcastDriver.m` L36-44：

```objc
#include "AppKitPrevention.h"

#define SUInitialFailedFeedSigningValidationDateKey @"SUInitialFailedFeedSigningValidationDate"

#define DEFAULT_APPCAST_FAILURE_EXPIRATION_INTERVAL 1728000 // 20 days

@interface SUAppcastDriver () <SPUDownloadDriverDelegate>
@end

```

原文件 `Sparkle/SUAppcastDriver.m` L71-84：

```objc
- (void)loadAppcastFromURL:(NSURL *)appcastURL userAgent:(NSString *)userAgent httpHeaders:(NSDictionary * _Nullable)httpHeaders inBackground:(BOOL)background
{
    assert(NSThread.isMainThread);
    
    NSMutableDictionary *requestHTTPHeaders = [NSMutableDictionary dictionary];
    if (httpHeaders != nil) {
        [requestHTTPHeaders addEntriesFromDictionary:(NSDictionary * _Nonnull)httpHeaders];
    }
    requestHTTPHeaders[@"Accept"] = @"application/rss+xml,*/*;q=0.1";
    
    _downloadDriver = [[SPUDownloadDriver alloc] initWithRequestURL:appcastURL host:_host userAgent:userAgent httpHeaders:requestHTTPHeaders inBackground:background delegate:self];
    
    [_downloadDriver downloadFile];
}
```

要点：

1. `SUInitialFailedFeedSigningValidationDateKey` 与默认失败宽限期 `DEFAULT_APPCAST_FAILURE_EXPIRATION_INTERVAL`（20 天，1,728,000 秒）定义在文件顶部（L38-40），用于 5.2 节的“签名失败可恢复期”。
2. `loadAppcastFromURL:userAgent:httpHeaders:inBackground:`（L71）要求主线程，复制调用方自定义 HTTP 头后覆盖 `Accept` 为 `application/rss+xml,*/*;q=0.1`（L75-79），再创建 `SPUDownloadDriver` 并请求下载（L81-83）。由于 Appcast 不带更新项，`SPUDownloadDriver` 走临时下载路径，内容留在内存中返回。

### 5.2 Feed 验签、失败记录与信任状态

原文件 `Sparkle/SUAppcastDriver.m` L86-187：

```objc
- (void)downloadDriverDidDownloadData:(SPUDownloadData *)downloadData
{
    SPUAppcastItemStateResolver *stateResolver = [[SPUAppcastItemStateResolver alloc] initWithHostVersion:_host.version applicationVersionComparator:[self versionComparator] standardVersionComparator:[SUStandardVersionComparator defaultComparator]];
    
    NSData *downloadedAppcastData = downloadData.data;
    
    id<SUAppcastDriverDelegate> delegate = _delegate;
    
    NSDate *currentDate = [NSDate date];
    
    // Verify feed if appcast signing is required
    SPUAppcastSigningValidationStatus appcastSigningValidationStatus;
    NSData *verifiedAppcastData;
    NSError *verifyAppcastDataFailureError = nil;
    if (_host.requiresSignedAppcast) {
        // Extract appcast content without signing information and prepare verification information
        SUSignatureVerifier *signatureVerifier = [[SUSignatureVerifier alloc] initWithPublicKeys:_host.publicKeys];
        
        NSString *edSignatureBase64 = nil;
        uint64_t contentLength = 0;
        verifiedAppcastData = SPUExtractAppcastContent(downloadedAppcastData, &edSignatureBase64, &contentLength);
        
        SUSignatures *signatures = [[SUSignatures alloc] initWithEd:edSignatureBase64
#if SPARKLE_BUILD_LEGACY_DSA_SUPPORT
                                                               dsa:nil
#endif
                    ];
        
        SPUVerifierInformation *verifierInformation = [[SPUVerifierInformation alloc] initWithExpectedVersion:nil expectedContentLength:contentLength];
        verifierInformation.actualContentLength = verifiedAppcastData.length;
        
        // If signature verification fails, we will record the initial date it failed
        // If a significant period of time passes with verification still failing, we may operate in a 'safe' mode as fallback
        // and allow an app to be updated through key rotation
        
        // If main bundle and host bundle differ, use the main bundle (updater) with a host bundle identifier to record the validation failure date
        // This ensures external updaters record this date separately from an app updating itself.
        SUHost *hostForFailedSigningValidationDate;
        
        NSString *initialFailedFeedSigningValidationDateKey;
        NSBundle *mainBundle = NSBundle.mainBundle;
        if ([mainBundle isEqual:_host.bundle]) {
            hostForFailedSigningValidationDate = _host;
            initialFailedFeedSigningValidationDateKey = SUInitialFailedFeedSigningValidationDateKey;
        } else {
            hostForFailedSigningValidationDate = [[SUHost alloc] initWithBundle:mainBundle];
            
            NSString *hostBundleIdentifier = _host.bundle.bundleIdentifier;
            initialFailedFeedSigningValidationDateKey = (hostBundleIdentifier != nil) ? [SUInitialFailedFeedSigningValidationDateKey"_" stringByAppendingString:hostBundleIdentifier] : nil;
        }
        
        NSError *verifyAppcastDataInnerError = nil;
        if (![signatureVerifier verifyData:verifiedAppcastData signatures:signatures fileKind:@"appcast" verifierInformation:verifierInformation error:&verifyAppcastDataInnerError]) {
            // Feed validation failed. Proceed to check if we can operate in safe mode if feed failure expiration interval has passed.
            
            NSNumber *failureExpirationIntervalSetting = [_host doubleNumberForInfoDictionaryKey:SUSignedFeedFailureExpirationIntervalKey];
            
            NSTimeInterval failureExpirationInterval = (failureExpirationIntervalSetting == nil) ? DEFAULT_APPCAST_FAILURE_EXPIRATION_INTERVAL : failureExpirationIntervalSetting.doubleValue;
            
            BOOL canRecoverFromSigningValidationFailure;
            if (initialFailedFeedSigningValidationDateKey == nil || fpclassify(failureExpirationInterval) == FP_ZERO) {
                canRecoverFromSigningValidationFailure = NO;
            } else {
                NSDate *firstFailedSigningValidationDate = [hostForFailedSigningValidationDate objectForUserDefaultsKey:initialFailedFeedSigningValidationDateKey ofClass:NSDate.class];
                
                if (firstFailedSigningValidationDate == nil) {
                    // Record first signing validation date
                    [hostForFailedSigningValidationDate setObject:currentDate forUserDefaultsKey:initialFailedFeedSigningValidationDateKey];
                    canRecoverFromSigningValidationFailure = NO;
                } else {
                    canRecoverFromSigningValidationFailure = ([currentDate timeIntervalSinceDate:firstFailedSigningValidationDate] >= failureExpirationInterval);
                }
            }
            
            NSMutableDictionary *userInfo = [NSMutableDictionary dictionaryWithObject:SULocalizedStringFromTableInBundle(@"The update feed is improperly signed and could not be validated. Please try again later or contact the app developer.", SPARKLE_TABLE, SUSparkleBundle(), nil) forKey:NSLocalizedDescriptionKey];
            
            if (verifyAppcastDataInnerError != nil) {
                [userInfo setObject:verifyAppcastDataInnerError forKey:NSUnderlyingErrorKey];
            }
            
            verifyAppcastDataFailureError = [NSError errorWithDomain:SUSparkleErrorDomain code:SUAppcastParseError userInfo:userInfo];
            
            // If we can recover from signing validation failure for now, still hold onto failureVerifyAppcastDataError
            // because we will use it later on if there's no actual new update to report
            if (!canRecoverFromSigningValidationFailure) {
                [delegate didFailToFetchAppcastWithError:verifyAppcastDataFailureError];
                return;
            }
            
            appcastSigningValidationStatus = SPUAppcastSigningValidationStatusFailed;
        } else {
            // Feed validation passes
            if (initialFailedFeedSigningValidationDateKey != nil) {
                [hostForFailedSigningValidationDate setObject:nil forUserDefaultsKey:initialFailedFeedSigningValidationDateKey];
            }
            
            appcastSigningValidationStatus = SPUAppcastSigningValidationStatusSucceeded;
        }
    } else {
        verifiedAppcastData = downloadedAppcastData;
        appcastSigningValidationStatus = SPUAppcastSigningValidationStatusSkipped;
    }
```

要点：

1. 下载完成后先构造 `SPUAppcastItemStateResolver`（L88），再判断 `_host.requiresSignedAppcast`（L100）。未要求签名的 Feed 直接把原始数据交给解析器并标记状态为 `Skipped`（L184-187）。
2. 要求签名时（L100-115）：构造 `SUSignatureVerifier`，调用 `SPUExtractAppcastContent` 从下载数据尾部抽取签名块并返回去掉签名块后的正文、Base64 编码的 Ed25519 签名和声明的内容长度；构造 `SUSignatures` 与 `SPUVerifierInformation`（期望版本为 `nil`，实际长度为正文长度），调用 `verifyData:signatures:fileKind:@"appcast"` 校验。
3. 校验失败时（L138 起）读取 Info.plist 的 `SUSignedFeedFailureExpirationIntervalKey`（缺失用默认 20 天；为 0 或无效时直接视为不可恢复），按“主 bundle 是否等于宿主 bundle”选择在宿主偏好设置中记录首次失败日期，还是以 `SUInitialFailedFeedSigningValidationDate_<宿主bundle标识>` 为键记录在主 bundle 的偏好设置中（L121-135、L145-158）。
4. 首次失败只记录当前日期且判定不可恢复；已记录失败日期且距离达到宽限期后才允许进入 `SPUAppcastSigningValidationStatusFailed` 继续处理 Feed（L151-175）。不可恢复时以 `SUAppcastParseError` 通知委托失败并返回（L166-173）。校验成功时清除失败日期记录并标记 `Succeeded`（L176-183）。
5. 这一“失败 20 天后才降级”的窗口与 `requiresSignedAppcast`、后续 `SUAppcastItem` 对失败状态的能力限制（拒绝纯信息更新、拒绝安装包、清空链接、清洗版本字符串）配合：既给密钥轮换留出迁移窗口，又把失败状态下的可用能力压到最低。

### 5.3 解析结果、bundle identifier 约束与通知

原文件 `Sparkle/SUAppcastDriver.m` L190-266：

```objc
    SUAppcast *loadedAppcast = [[SUAppcast alloc] initWithXMLData:verifiedAppcastData relativeToURL:downloadData.URL stateResolver:stateResolver signingValidationStatus:appcastSigningValidationStatus error:&appcastError];
    
    if (loadedAppcast == nil) {
        NSMutableDictionary *userInfo = [NSMutableDictionary dictionaryWithObject:SULocalizedStringFromTableInBundle(@"An error occurred while parsing the update feed.", SPARKLE_TABLE, SUSparkleBundle(), nil) forKey:NSLocalizedDescriptionKey];
        
        if (appcastError != nil) {
            [userInfo setObject:appcastError forKey:NSUnderlyingErrorKey];
        }
        
        [delegate didFailToFetchAppcastWithError:[NSError errorWithDomain:SUSparkleErrorDomain code:SUAppcastParseError userInfo:userInfo]];
        
        return;
    }

    if (appcastSigningValidationStatus == SPUAppcastSigningValidationStatusSucceeded && _host.requiresFeedBundleIdentifier) {
        NSString *hostBundleIdentifier = _host.bundle.bundleIdentifier;
        if (hostBundleIdentifier == nil || ![loadedAppcast.bundleIdentifiers containsObject:hostBundleIdentifier]) {
            NSError *bundleIdentifierError = [NSError errorWithDomain:SUSparkleErrorDomain code:SUAppcastParseError userInfo:@{ NSLocalizedDescriptionKey: [NSString stringWithFormat:@"The update feed is rejected because %@ is enabled and no %@ element in the feed matches the bundle identifier %@.", SURequireFeedBundleIdentifierKey, SUAppcastElementBundleIdentifier, hostBundleIdentifier] }];

            [delegate didFailToFetchAppcastWithError:[NSError errorWithDomain:SUSparkleErrorDomain code:SUAppcastParseError userInfo:@{ NSLocalizedDescriptionKey: SULocalizedStringFromTableInBundle(@"An error occurred while parsing the update feed.", SPARKLE_TABLE, SUSparkleBundle(), nil), NSUnderlyingErrorKey: bundleIdentifierError }]];

            return;
        }
    }

    // Now process the loaded appcast and find a suitable update item
    
    [delegate didFinishLoadingAppcast:loadedAppcast];
    
    id updater = _updater;
    if (updater != nil) {
        NSDictionary *userInfo = @{ SUUpdaterAppcastNotificationKey: loadedAppcast };
        [[NSNotificationCenter defaultCenter] postNotificationName:SUUpdaterDidFinishLoadingAppCastNotification object:updater userInfo:userInfo];
    }
    
    NSSet<NSString *> *allowedChannels;
    id<SPUUpdaterDelegate> updaterDelegate = _updaterDelegate;
    if (updater != nil && [updaterDelegate respondsToSelector:@selector(allowedChannelsForUpdater:)]) {
        allowedChannels = [updaterDelegate allowedChannelsForUpdater:updater];
        if (allowedChannels == nil) {
            SULog(SULogLevelError, @"Error: -allowedChannelsForUpdater: cannot return nil. Treating this as an empty set.");
            allowedChannels = [NSSet set];
        }
    } else {
        allowedChannels = [NSSet set];
    }
    
    SUAppcast *macOSAppcast = [SUAppcastDriver filterAppcast:loadedAppcast forMacOSAndAllowedChannels:allowedChannels];
    
    id<SUVersionComparison> applicationVersionComparator = [self versionComparator];
    
    BOOL background = _downloadDriver.inBackground;
    NSNumber *phasedUpdateGroup = background ? @([SUPhasedUpdateGroupInfo updateGroupForHost:_host]) : nil;
    
    SPUSkippedUpdate *skippedUpdate = background ? [SPUSkippedUpdate skippedUpdateForHost:_host] : nil;
    
    // First filter out min/max OS version and see if there's an update that passes
    // the minimum autoupdate version. We filter out updates that fail the minimum
    // autoupdate version test because we have a preference over minor updates that can be
    // downloaded and installed with less disturbance
    SUAppcast *passesMinimumAutoupdateAppcast = [SUAppcastDriver filterSupportedAppcast:macOSAppcast phasedUpdateGroup:phasedUpdateGroup skippedUpdate:skippedUpdate currentDate:currentDate hostVersion:_host.version versionComparator:applicationVersionComparator testMinimumSystemRequirements:YES testMinimumAutoupdateVersion:YES];
    
    SUAppcastItem *secondaryItemPassesMinimumAutoupdate = nil;
    SUAppcastItem *primaryItemPassesMinimumAutoupdate = [self retrieveBestAppcastItemFromAppcast:passesMinimumAutoupdateAppcast versionComparator:applicationVersionComparator secondaryUpdate:&secondaryItemPassesMinimumAutoupdate];
    
    // If we weren't able to find a valid update, try to find an update that
    // doesn't pass the minimum autoupdate version
    SUAppcastItem *finalPrimaryItem;
    SUAppcastItem *finalSecondaryItem = nil;
    if (![self isItemNewer:primaryItemPassesMinimumAutoupdate]) {
        SUAppcast *failsMinimumAutoupdateAppcast = [SUAppcastDriver filterSupportedAppcast:macOSAppcast phasedUpdateGroup:phasedUpdateGroup skippedUpdate:skippedUpdate currentDate:currentDate hostVersion:_host.version versionComparator:applicationVersionComparator testMinimumSystemRequirements:YES testMinimumAutoupdateVersion:NO];
        
        finalPrimaryItem = [self retrieveBestAppcastItemFromAppcast:failsMinimumAutoupdateAppcast versionComparator:applicationVersionComparator secondaryUpdate:&finalSecondaryItem];
    } else {
        finalPrimaryItem = primaryItemPassesMinimumAutoupdate;
        finalSecondaryItem = secondaryItemPassesMinimumAutoupdate;
    }
```

要点：

1. 用清洗后的数据与上述签名状态构造 `SUAppcast`（L190）；解析失败时包装为 `SUAppcastParseError` 通知委托（L192-202）。

原文件 `Sparkle/SUAppcastDriver.m` L204-266：

```objc
    if (appcastSigningValidationStatus == SPUAppcastSigningValidationStatusSucceeded && _host.requiresFeedBundleIdentifier) {
        NSString *hostBundleIdentifier = _host.bundle.bundleIdentifier;
        if (hostBundleIdentifier == nil || ![loadedAppcast.bundleIdentifiers containsObject:hostBundleIdentifier]) {
            NSError *bundleIdentifierError = [NSError errorWithDomain:SUSparkleErrorDomain code:SUAppcastParseError userInfo:@{ NSLocalizedDescriptionKey: [NSString stringWithFormat:@"The update feed is rejected because %@ is enabled and no %@ element in the feed matches the bundle identifier %@.", SURequireFeedBundleIdentifierKey, SUAppcastElementBundleIdentifier, hostBundleIdentifier] }];

            [delegate didFailToFetchAppcastWithError:[NSError errorWithDomain:SUSparkleErrorDomain code:SUAppcastParseError userInfo:@{ NSLocalizedDescriptionKey: SULocalizedStringFromTableInBundle(@"An error occurred while parsing the update feed.", SPARKLE_TABLE, SUSparkleBundle(), nil), NSUnderlyingErrorKey: bundleIdentifierError }]];

            return;
        }
    }

    // Now process the loaded appcast and find a suitable update item
    
    [delegate didFinishLoadingAppcast:loadedAppcast];
    
    id updater = _updater;
    if (updater != nil) {
        NSDictionary *userInfo = @{ SUUpdaterAppcastNotificationKey: loadedAppcast };
        [[NSNotificationCenter defaultCenter] postNotificationName:SUUpdaterDidFinishLoadingAppCastNotification object:updater userInfo:userInfo];
    }
    
    NSSet<NSString *> *allowedChannels;
    id<SPUUpdaterDelegate> updaterDelegate = _updaterDelegate;
    if (updater != nil && [updaterDelegate respondsToSelector:@selector(allowedChannelsForUpdater:)]) {
        allowedChannels = [updaterDelegate allowedChannelsForUpdater:updater];
        if (allowedChannels == nil) {
            SULog(SULogLevelError, @"Error: -allowedChannelsForUpdater: cannot return nil. Treating this as an empty set.");
            allowedChannels = [NSSet set];
        }
    } else {
        allowedChannels = [NSSet set];
    }
    
    SUAppcast *macOSAppcast = [SUAppcastDriver filterAppcast:loadedAppcast forMacOSAndAllowedChannels:allowedChannels];
    
    id<SUVersionComparison> applicationVersionComparator = [self versionComparator];
    
    BOOL background = _downloadDriver.inBackground;
    NSNumber *phasedUpdateGroup = background ? @([SUPhasedUpdateGroupInfo updateGroupForHost:_host]) : nil;
    
    SPUSkippedUpdate *skippedUpdate = background ? [SPUSkippedUpdate skippedUpdateForHost:_host] : nil;
    
    // First filter out min/max OS version and see if there's an update that passes
    // the minimum autoupdate version. We filter out updates that fail the minimum
    // autoupdate version test because we have a preference over minor updates that can be
    // downloaded and installed with less disturbance
    SUAppcast *passesMinimumAutoupdateAppcast = [SUAppcastDriver filterSupportedAppcast:macOSAppcast phasedUpdateGroup:phasedUpdateGroup skippedUpdate:skippedUpdate currentDate:currentDate hostVersion:_host.version versionComparator:applicationVersionComparator testMinimumSystemRequirements:YES testMinimumAutoupdateVersion:YES];
    
    SUAppcastItem *secondaryItemPassesMinimumAutoupdate = nil;
    SUAppcastItem *primaryItemPassesMinimumAutoupdate = [self retrieveBestAppcastItemFromAppcast:passesMinimumAutoupdateAppcast versionComparator:applicationVersionComparator secondaryUpdate:&secondaryItemPassesMinimumAutoupdate];
    
    // If we weren't able to find a valid update, try to find an update that
    // doesn't pass the minimum autoupdate version
    SUAppcastItem *finalPrimaryItem;
    SUAppcastItem *finalSecondaryItem = nil;
    if (![self isItemNewer:primaryItemPassesMinimumAutoupdate]) {
        SUAppcast *failsMinimumAutoupdateAppcast = [SUAppcastDriver filterSupportedAppcast:macOSAppcast phasedUpdateGroup:phasedUpdateGroup skippedUpdate:skippedUpdate currentDate:currentDate hostVersion:_host.version versionComparator:applicationVersionComparator testMinimumSystemRequirements:YES testMinimumAutoupdateVersion:NO];
        
        finalPrimaryItem = [self retrieveBestAppcastItemFromAppcast:failsMinimumAutoupdateAppcast versionComparator:applicationVersionComparator secondaryUpdate:&finalSecondaryItem];
    } else {
        finalPrimaryItem = primaryItemPassesMinimumAutoupdate;
        finalSecondaryItem = secondaryItemPassesMinimumAutoupdate;
    }
```

要点：

1. 当签名状态为 `Succeeded` 且 `_host.requiresFeedBundleIdentifier` 为真时（L204），要求宿主 bundle identifier 存在于 `loadedAppcast.bundleIdentifiers` 中，否则以 `SUAppcastParseError` 失败返回（L206-212）。这防止一个合法签名的 Feed 被用于其它 bundle。
2. 加载完成通知与 `SUUpdaterDidFinishLoadingAppCastNotification` 发出后（L217-223），读取委托 `allowedChannelsForUpdater:` 返回的渠道集合（返回 `nil` 时记错误并按空集合处理，L225-235），先调用 `filterAppcast:forMacOSAndAllowedChannels:` 过滤（L237）。
3. 后台更新场景（`_downloadDriver.inBackground`）会读取 `SUPhasedUpdateGroupInfo` 分阶段推送组与 `SPUSkippedUpdate` 跳过版本记录（L241-244）；用户主动检查时这两个值为 `nil`，从而绕过已跳过版本与分阶段限制。

### 5.4 两轮候选过滤与失败 Feed 的收尾

原文件 `Sparkle/SUAppcastDriver.m` L246-266：

```objc
    // First filter out min/max OS version and see if there's an update that passes
    // the minimum autoupdate version. We filter out updates that fail the minimum
    // autoupdate version test because we have a preference over minor updates that can be
    // downloaded and installed with less disturbance
    SUAppcast *passesMinimumAutoupdateAppcast = [SUAppcastDriver filterSupportedAppcast:macOSAppcast phasedUpdateGroup:phasedUpdateGroup skippedUpdate:skippedUpdate currentDate:currentDate hostVersion:_host.version versionComparator:applicationVersionComparator testMinimumSystemRequirements:YES testMinimumAutoupdateVersion:YES];
    
    SUAppcastItem *secondaryItemPassesMinimumAutoupdate = nil;
    SUAppcastItem *primaryItemPassesMinimumAutoupdate = [self retrieveBestAppcastItemFromAppcast:passesMinimumAutoupdateAppcast versionComparator:applicationVersionComparator secondaryUpdate:&secondaryItemPassesMinimumAutoupdate];
    
    // If we weren't able to find a valid update, try to find an update that
    // doesn't pass the minimum autoupdate version
    SUAppcastItem *finalPrimaryItem;
    SUAppcastItem *finalSecondaryItem = nil;
    if (![self isItemNewer:primaryItemPassesMinimumAutoupdate]) {
        SUAppcast *failsMinimumAutoupdateAppcast = [SUAppcastDriver filterSupportedAppcast:macOSAppcast phasedUpdateGroup:phasedUpdateGroup skippedUpdate:skippedUpdate currentDate:currentDate hostVersion:_host.version versionComparator:applicationVersionComparator testMinimumSystemRequirements:YES testMinimumAutoupdateVersion:NO];
        
        finalPrimaryItem = [self retrieveBestAppcastItemFromAppcast:failsMinimumAutoupdateAppcast versionComparator:applicationVersionComparator secondaryUpdate:&finalSecondaryItem];
    } else {
        finalPrimaryItem = primaryItemPassesMinimumAutoupdate;
        finalSecondaryItem = secondaryItemPassesMinimumAutoupdate;
    }
```

原文件 `Sparkle/SUAppcastDriver.m` L268-316：

```objc
    // Check if we found a new suitable update
    if ([self isItemNewer:finalPrimaryItem]) {
#if SPARKLE_BUILD_PACKAGE_SUPPORT
        SUAppcastItem *regularItem = (finalSecondaryItem != nil) ? finalSecondaryItem : finalPrimaryItem;
        BOOL packageUpdate = ![regularItem.installationType isEqualToString:SPUInstallationTypeApplication];
        
        if (packageUpdate && !_host.allowsPackageUpdates) {
            NSError *packageUpdateError = [NSError errorWithDomain:SUSparkleErrorDomain code:SUAppcastParseError userInfo:@{ NSLocalizedDescriptionKey: [NSString stringWithFormat:@"The update %@ is rejected because it is a package based update and %@ is disabled for %@.", regularItem.displayVersionString, SUAllowsPackageUpdatesKey, _host.name] }];
            
            [delegate didFailToFetchAppcastWithError:[NSError errorWithDomain:SUSparkleErrorDomain code:SUAppcastParseError userInfo:@{ NSLocalizedDescriptionKey: SULocalizedStringFromTableInBundle(@"An error occurred while parsing the update feed.", SPARKLE_TABLE, SUSparkleBundle(), nil), NSUnderlyingErrorKey: packageUpdateError }]];
            
            return;
        }
        
        if (packageUpdate && !loggedPackageUpdateWithUnsignedFeedWarning && regularItem.signingValidationStatus == SPUAppcastSigningValidationStatusSkipped && [_host.bundle isEqualTo:[NSBundle mainBundle]]) {
            SULog(SULogLevelError, @"Warning: Found a package based update for %@ but the feed is not signed. It is strongly recommended to enable %@ and sign your feed when distributing package based updates. Other products that use the same Sparkle signing keys should also sign their feeds, or set %@ to NO if they do not distribute package based updates. Visit Sparkle's documentation for more information: https://sparkle-project.org/documentation#signing-feeds", _host.name, SURequireSignedFeedKey, SUAllowsPackageUpdatesKey);
            
            loggedPackageUpdateWithUnsignedFeedWarning = YES;
        }
        
#endif
        [delegate didFindValidUpdateWithAppcastItem:finalPrimaryItem secondaryAppcastItem:finalSecondaryItem];
        return;
    }
    
    // If we're trying to recover from a failed signing validation of the feed, show an error rather than
    // showing why there isn't a new update, which we should be cautious about
    if (appcastSigningValidationStatus == SPUAppcastSigningValidationStatusFailed && verifyAppcastDataFailureError != nil) {
        [delegate didFailToFetchAppcastWithError:verifyAppcastDataFailureError];
        return;
    }
    
    // Find the latest appcast item that we can report to the user and updater delegates
    // This may include updates that fail due to OS version requirements.
    // This excludes newer backgrounded updates that fail because they are skipped or not in current phased rollout group
    
    SUAppcast *notFoundAppcast = [SUAppcastDriver filterSupportedAppcast:macOSAppcast phasedUpdateGroup:phasedUpdateGroup skippedUpdate:skippedUpdate currentDate:currentDate hostVersion:_host.version versionComparator:applicationVersionComparator testMinimumSystemRequirements:NO testMinimumAutoupdateVersion:NO];
    
    SUAppcastItem *notFoundPrimaryItem = [self retrieveBestAppcastItemFromAppcast:notFoundAppcast versionComparator:applicationVersionComparator secondaryUpdate:nil];
    
    NSComparisonResult hostToLatestAppcastItemComparisonResult;
    if (notFoundPrimaryItem != nil) {
        hostToLatestAppcastItemComparisonResult = [applicationVersionComparator compareVersion:_host.version toVersion:notFoundPrimaryItem.versionString];
    } else {
        hostToLatestAppcastItemComparisonResult = NSOrderedSame;
    }
    
    [delegate didNotFindUpdateWithLatestAppcastItem:notFoundPrimaryItem hostToLatestAppcastItemComparisonResult:hostToLatestAppcastItemComparisonResult background:background];
}
```

要点：

1. 第一轮过滤（L250）检查最小/最大系统版本、硬件要求、分阶段推送、`minimumAutoupdateVersion`（是否为主要升级）和被跳过的更新；随后 `retrieveBestAppcastItemFromAppcast:` 选出主/备选中项（L253）。如果第一轮没有选出比宿主更新的项，则第二轮不检查 `minimumAutoupdateVersion`（L259-262）再选一次，体现“优先选择可自动下载的次版本更新，找不到再放宽到主要升级”的策略。
2. 找到更新后（L269 起），若开启包支持且普通项属于安装包类型而宿主 `allowsPackageUpdates` 为假，报错返回（L271-280）；若安装包来自未签名 Feed 且当前是主 bundle，则打印强烈建议启用 `SURequireSignedFeedKey` 的警告（L282-286）。最终以主项与备选项通知 `didFindValidUpdateWithAppcastItem:secondaryAppcastItem:`（L289）。
3. 没找到更新但 Feed 签名处于“失败但可恢复”状态时，优先通知 `didFailToFetchAppcastWithError:` 错误（L295-298），避免用未受信任的 Feed 内容告诉用户“已是最新”。否则做最后一次宽松过滤（不测试系统要求与最小自动更新版本，L304），选出能报告给用户的“最新条目”，与宿主版本比较后通知 `didNotFindUpdateWithLatestAppcastItem:hostToLatestAppcastItemComparisonResult:background:`（L306-315）。

### 5.5 增量更新可用性检查

原文件 `Sparkle/SUAppcastDriver.m` L331-447：

```objc
- (SUAppcastItem * _Nullable)preferredUpdateForRegularAppcastItem:(SUAppcastItem * _Nullable)regularItem secondaryUpdate:(SUAppcastItem * __autoreleasing _Nullable *)secondaryUpdate SPU_OBJC_DIRECT
{
    SUAppcastItem *deltaItem = (regularItem != nil) ? [[self class] deltaUpdateFromAppcastItem:regularItem hostVersion:_host.version] : nil;
    
    BOOL supportsDeltaItem;
    if (deltaItem == nil) {
        supportsDeltaItem = NO;
    } else {
        // Delta updates are not supported when bundles are transferred over to some file systems like fat32 and exfat systems
        // This is because they do not preserve permissions completely, which we require for diff'ing.
        // We shouldn't download delta updates in cases where we can detect they aren't supported
        // More accurately we will detect if the host bundle's permission bits have been 'tainted'
        // which is more reliable than checking the underlying file system.
        // To do this, we will check the Sparkle executable's permission bits, which is produced from us
        // We will also check if the executable file or the localization files have been stripped from Sparkle.framework
        
        NSFileManager *fileManager = NSFileManager.defaultManager;
        
        NSBundle *hostBundle = _host.bundle;
        NSString *sparkleExecutablePath;
        NSString *sparkleResourcesPath;
        if ([hostBundle isEqual:NSBundle.mainBundle]) {
            NSBundle *sparkleBundle = [NSBundle bundleForClass:[self class]];
            sparkleExecutablePath = sparkleBundle.executableURL.URLByResolvingSymlinksInPath.path;
            sparkleResourcesPath = sparkleBundle.resourcePath;
        } else {
            // If we are not updating ourselves, make a good guess to the Sparkle executable location
            NSURL *frameworksURL = hostBundle.privateFrameworksURL;
            NSURL *sparkleSymlinkURL = [frameworksURL URLByAppendingPathComponent:@"Sparkle.framework/Sparkle"];
            NSString *candidateExecutablePath = sparkleSymlinkURL.URLByResolvingSymlinksInPath.path;
            
            if ([fileManager fileExistsAtPath:candidateExecutablePath]) {
                sparkleExecutablePath = candidateExecutablePath;
                sparkleResourcesPath = [candidateExecutablePath.stringByDeletingLastPathComponent stringByAppendingPathComponent:@"Resources"];
            } else {
                sparkleExecutablePath = nil;
                sparkleResourcesPath = nil;
            }
        }
        
        if (sparkleExecutablePath != nil) {
            NSError *attributesError = nil;
            NSDictionary<NSFileAttributeKey, id> *attributes = [fileManager attributesOfItemAtPath:sparkleExecutablePath error:&attributesError];
            
            BOOL sparkleExecutableIsOK;
            if (attributes != nil) {
                // Skip delta updates if permissions are not 0755
                NSNumber *posixPermissions = attributes[NSFilePosixPermissions];
                if (posixPermissions != nil && posixPermissions.shortValue != 0755) {
                    sparkleExecutableIsOK = NO;
                    
                    // Irregular permissions on the Sparkle executable could mean the app was transferred on a file system we don't support
                    // (which doesn't track all permissions)
                    SULog(SULogLevelDefault, @"Encountered irregular POSIX permissions 0%o for Sparkle executable, which is not 0755. Skipping delta updates..", posixPermissions.shortValue);
                } else {
                    // Test if Sparkle's executable file on disk has expected file size for applying this delta update
                    // If the file size has been reduced, the user could have stripped an architecture out
                    if (deltaItem.deltaFromSparkleExecutableSize != nil) {
                        NSNumber *fileSize = attributes[NSFileSize];
                        if (fileSize != nil && ![deltaItem.deltaFromSparkleExecutableSize isEqualToNumber:fileSize]) {
                            sparkleExecutableIsOK = NO;
                            
                            SULog(SULogLevelDefault, @"Expected file size (%llu) of Sparkle's executable does not match actual file size (%llu). Skipping delta update.", deltaItem.deltaFromSparkleExecutableSize.unsignedLongLongValue, fileSize.unsignedLongLongValue);
                        } else {
                            sparkleExecutableIsOK = YES;
                        }
                    } else {
                        sparkleExecutableIsOK = YES;
                    }
                }
            } else {
                sparkleExecutableIsOK = YES;
                
                SULog(SULogLevelError, @"Error: Failed to retrieve attributes from Sparkle executable: %@", attributesError.localizedDescription);
            }
            
            // Test if Sparkle's expected localization files on disk are still present for applying this delta update
            // If there are missing localization files, the user could have stripped them out
            // No need to test this though if !sparkleExecutableIsOK
            BOOL sparkleResourcesAreOK;
            if (sparkleExecutableIsOK && sparkleResourcesPath != nil && deltaItem.deltaFromSparkleLocales != nil) {
                BOOL foundAllExpectedLocales = YES;
                for (NSString *locale in deltaItem.deltaFromSparkleLocales) {
                    NSString *localeProjectPath = [[sparkleResourcesPath stringByAppendingPathComponent:locale] stringByAppendingPathExtension:@"lproj"];
                    if (![fileManager fileExistsAtPath:localeProjectPath]) {
                        foundAllExpectedLocales = NO;
                        
                        SULog(SULogLevelDefault, @"Expected project locale (%@) is missing in Sparkle.framework. Skipping delta update.", locale);
                        break;
                    }
                }
                
                sparkleResourcesAreOK = foundAllExpectedLocales;
            } else {
                sparkleResourcesAreOK = YES;
            }
            
            supportsDeltaItem = sparkleExecutableIsOK && sparkleResourcesAreOK;
        } else {
            supportsDeltaItem = YES;
            
            SULog(SULogLevelError, @"Error: Failed to unexpectably retrieve Sparkle executable URL from %@", hostBundle.bundlePath);
        }
    }
    
    if (supportsDeltaItem) {
        if (secondaryUpdate != NULL) {
            *secondaryUpdate = regularItem;
        }
        return deltaItem;
    } else {
        if (secondaryUpdate != NULL) {
            *secondaryUpdate = nil;
        }
        return regularItem;
    }
}
```

要点：

1. `preferredUpdateForRegularAppcastItem:secondaryUpdate:`（L331）按宿主版本从普通项中取增量项 `deltaUpdates[hostVersion]`（L333）；无增量项则直接返回普通项。有增量项时检查本机 Sparkle 是否满足应用条件：
2. 获取 Sparkle 可执行文件与资源目录路径：更新自身时从 `[NSBundle bundleForClass:[self class]]` 取，更新外部 bundle 时按 `Frameworks/Sparkle.framework/Sparkle` 解析符号链接猜测（L347-369）。读取可执行文件属性：POSIX 权限必须为 `0755`（L377-384）；若增量项声明了 `deltaFromSparkleExecutableSize`，文件大小必须一致（L388-399）；若声明了 `deltaFromSparkleLocales`，资源目录下每个 `<locale>.lproj` 都必须存在（L410-427）。
3. 上述检查全部通过才支持增量（L428）；若可执行文件路径或属性读取失败，代码在部分分支记录错误日志后仍倾向于允许增量或按已有项判断（L401-405、L429-433）。
4. 支持增量时，增量项作为主项返回、普通项写入 `secondaryUpdate`（L436-440）；不支持时主项为普通项、`secondaryUpdate` 置 `nil`（L441-445）。这解释了下载器为何需要同时持有主/备两个 item：主增量失败时可回退到备选普通包。

### 5.6 委托选型、过滤与跳过规则

原文件 `Sparkle/SUAppcastDriver.m` L449-530：

```objc
- (SUAppcastItem *)retrieveBestAppcastItemFromAppcast:(SUAppcast *)appcast versionComparator:(id<SUVersionComparison>)versionComparator secondaryUpdate:(SUAppcastItem * __autoreleasing _Nullable *)secondaryAppcastItem SPU_OBJC_DIRECT
{
    // Find the best valid update in the appcast by asking the delegate
    // Don't ask the delegate if the appcast has no items though
    id <SPUUpdaterDelegate> updaterDelegate = _updaterDelegate;
    id updater = _updater;
    SUAppcastItem *regularItemFromDelegate;
    BOOL delegateOptedOutOfSelection;
    if (appcast.items.count > 0 && updater != nil && [updaterDelegate respondsToSelector:@selector((bestValidUpdateInAppcast:forUpdater:))]) {
        SUAppcastItem *candidateItem = [updaterDelegate bestValidUpdateInAppcast:appcast forUpdater:updater];
        
        if (candidateItem == SUAppcastItem.emptyAppcastItem) {
            regularItemFromDelegate = nil;
            delegateOptedOutOfSelection = YES;
        } else if (candidateItem == nil) {
            regularItemFromDelegate = nil;
            delegateOptedOutOfSelection = NO;
        } else {
            if (candidateItem.deltaUpdate) {
                // Client would have to go out of their way to examine the .deltaUpdates to return one
                // We need them to give us a regular update item back instead..
                SULog(SULogLevelError, @"Error: -bestValidUpdateInAppcast:forUpdater: cannot return a delta update item");
                regularItemFromDelegate = nil;
            } else {
                regularItemFromDelegate = candidateItem;
            }
            
            delegateOptedOutOfSelection = NO;
        }
    } else {
        regularItemFromDelegate = nil;
        delegateOptedOutOfSelection = NO;
    }
    
    // Take care of finding best appcast item ourselves if delegate does not
    SUAppcastItem *regularItem;
    if (regularItemFromDelegate == nil && !delegateOptedOutOfSelection) {
        regularItem = [SUAppcastDriver bestItemFromAppcastItems:appcast.items comparator:versionComparator];
    } else {
        regularItem = regularItemFromDelegate;
    }
    
    // Retrieve the preferred primary and secondary update items
    // In the case of a delta update, the preferred primary item will be the delta update,
    // and the secondary item will be the regular update.
    return [self preferredUpdateForRegularAppcastItem:regularItem secondaryUpdate:secondaryAppcastItem];
}

// Note: This method is used by unit tests
+ (SUAppcast *)filterAppcast:(SUAppcast *)appcast forMacOSAndAllowedChannels:(NSSet<NSString *> *)allowedChannels
#ifndef BUILDING_SPARKLE_TESTS
SPU_OBJC_DIRECT
#endif
{
    return [appcast copyByFilteringItems:^(SUAppcastItem *item) {
        // We will never care about other OS's
        BOOL macOSUpdate = [item isMacOsUpdate];
        if (!macOSUpdate) {
            return NO;
        }
        
        // Delta updates cannot be top-level entries
        BOOL isDeltaUpdate = [item isDeltaUpdate];
        if (isDeltaUpdate) {
            return NO;
        }
        
        // We should never be interested in the update if it doesn't pass the minimum update version
        BOOL passesUpdateVersion = item.minimumUpdateVersionIsOK;
        if (!passesUpdateVersion) {
            return NO;
        }
        
        NSString *channel = item.channel;
        if (channel == nil) {
            // Item is on the default channel
            return YES;
        }
        
        return [allowedChannels containsObject:channel];
    }];
}
```

要点：

1. `retrieveBestAppcastItemFromAppcast:versionComparator:secondaryUpdate:`（L449）在 Appcast 有条目且委托实现 `bestValidUpdateInAppcast:forUpdater:` 时询问委托（L457）：返回 `emptyAppcastItem` 表示“委托决定不要更新”，返回 `nil` 表示委托不覆盖、由 Sparkle 自行选择，返回增量项会记错误并忽略（L460-477）。否则用 `bestItemFromAppcastItems:comparator:` 遍历条目，按版本比较器严格更大才替换，相等时保留先出现的条目（L560-570）。
2. `filterAppcast:forMacOSAndAllowedChannels:`（L498）依次排除非 macOS 更新（`isMacOsUpdate` 为假）、顶层增量更新（`isDeltaUpdate` 为真）、不满足 `minimumUpdateVersion` 的条目；渠道为空的条目属于默认渠道直接保留，否则要求 `allowedChannels` 包含该渠道（L503-529）。
3. 渠道名本身在 `SUAppcastItem` 解析时只允许 `[a-zA-Z0-9._-]` 字符（见 3.1 节所在文件的 L673-689），防止后续工具解析渠道名时出现分隔符问题。

### 5.7 系统/硬件/分阶段/跳过过滤

原文件 `Sparkle/SUAppcastDriver.m` L533-584：

```objc
+ (SUAppcast *)filterSupportedAppcast:(SUAppcast *)appcast phasedUpdateGroup:(NSNumber * _Nullable)phasedUpdateGroup skippedUpdate:(SPUSkippedUpdate * _Nullable)skippedUpdate currentDate:(NSDate *)currentDate hostVersion:(NSString *)hostVersion versionComparator:(id<SUVersionComparison>)versionComparator testMinimumSystemRequirements:(BOOL)testMinimumSystemRequirements testMinimumAutoupdateVersion:(BOOL)testMinimumAutoupdateVersion
#ifndef BUILDING_SPARKLE_TESTS
SPU_OBJC_DIRECT
#endif
{
    BOOL hostPassesSkippedMajorVersion = [SPUAppcastItemStateResolver isMinimumAutoupdateVersionOK:skippedUpdate.majorVersion hostVersion:hostVersion versionComparator:versionComparator];
    
    return [appcast copyByFilteringItems:^(SUAppcastItem *item) {
        BOOL passesOSVersion = (!testMinimumSystemRequirements || (item.minimumOperatingSystemVersionIsOK && item.maximumOperatingSystemVersionIsOK));
        
        BOOL passesHardwareRequirements = (!testMinimumSystemRequirements || item.arm64HardwareRequirementIsOK);
        
        BOOL passesPhasedRollout = [self itemIsReadyForPhasedRollout:item phasedUpdateGroup:phasedUpdateGroup currentDate:currentDate hostVersion:hostVersion versionComparator:versionComparator];
        
        BOOL passesMinimumAutoupdateVersion = (!testMinimumAutoupdateVersion || !item.majorUpgrade);
        
        BOOL passesSkippedUpdates = (versionComparator == nil || hostVersion == nil || ![self item:item containsSkippedUpdate:skippedUpdate hostPassesSkippedMajorVersion:hostPassesSkippedMajorVersion versionComparator:versionComparator]);
        
        return (BOOL)(passesOSVersion && passesHardwareRequirements && passesPhasedRollout && passesMinimumAutoupdateVersion && passesSkippedUpdates);
    }];
}

+ (SUAppcastItem * _Nullable)deltaUpdateFromAppcastItem:(SUAppcastItem *)appcastItem hostVersion:(NSString *)hostVersion
{
    return appcastItem.deltaUpdates[hostVersion];
}

+ (SUAppcastItem * _Nullable)bestItemFromAppcastItems:(NSArray *)appcastItems comparator:(id<SUVersionComparison>)comparator
{
    SUAppcastItem *item = nil;
    for(SUAppcastItem *candidate in appcastItems) {
        // Note if two items are equal, we must select the first matching one
        if (!item || [comparator compareVersion:item.versionString toVersion:candidate.versionString] == NSOrderedAscending) {
            item = candidate;
        }
    }
    return item;
}

// Note: this method is used by unit tests
// This method should not do *any* filtering, only version comparing
+ (SUAppcastItem *)bestItemFromAppcastItems:(NSArray *)appcastItems getDeltaItem:(SUAppcastItem * __autoreleasing *)deltaItem withHostVersion:(NSString *)hostVersion comparator:(id<SUVersionComparison>)comparator
#ifndef BUILDING_SPARKLE_TESTS
SPU_OBJC_DIRECT
#endif
{
    SUAppcastItem *item = [self bestItemFromAppcastItems:appcastItems comparator:comparator];
    if (item != nil && deltaItem != NULL) {
        *deltaItem = [self deltaUpdateFromAppcastItem:item hostVersion:hostVersion];
    }
    return item;
}
```

要点：

1. `filterSupportedAppcast:...`（L533）先判断宿主是否满足跳过版本的“主要版本”条件（L538），再在过滤块中组合五项条件（L541-551）：是否测试系统要求时检查最小/最大系统版本与 ARM64 硬件要求；始终检查分阶段推送 `itemIsReadyForPhasedRollout:...`；是否测试最小自动更新版本时排除 `majorUpgrade`；当比较器与宿主版本都非空时排除命中跳过记录的条目。
2. `deltaUpdateFromAppcastItem:hostVersion:`（L555）仅做 `appcastItem.deltaUpdates[hostVersion]` 查找；`bestItemFromAppcastItems:comparator:`（L560）线性扫描选最大版本；`bestItemFromAppcastItems:getDeltaItem:withHostVersion:comparator:`（L574）返回选中的普通项并把对应增量项写入输出参数，注释说明该方法只做版本比较、不做任何过滤。
3. 分阶段推送、跳过版本的具体实现位于 `Sparkle/SUAppcastDriver.m` 的后续方法区域（约 L615 起，本专题未逐段注释该部分），因此这里只确认过滤调用点与输入参数，不描述其内部随机分组、时间窗口与跳过记录更新算法。
