# 拆解注释 04：EtwExplorer 清单解析与 WMI 回退

- 原文件：`上游原文/EtwExplorer/EtwManifestParsing/ManifestParser.cs`（全 498 行，取 L12–219 及全文结构）
- 上游：https://github.com/zodiacon/EtwExplorer ，commit `1f046cc0b9ec082804ada9b033e31b680302a980`，MIT
- 证据状态：静态阅读，**未编译、未运行**。

EtwExplorer 是查看 ETW 提供者与事件清单的工具。这份 `ManifestParser.cs` 是它的“清单解析核心”：两条路——(A) 解析 instrumentation manifest XML（现代 provider），(B) 从 WMI `root\WMI` 的 `EventTrace` 类重建（旧 MOF/classic provider）。对被绕过的“事件名/opcode/关键字”进行核对（例如判断某个 provider 是否被禁用、某事件是否真的存在）时，这两条路径决定了你能看到什么。

## 1. 文件整体结构

| 行范围 | 成员 | 作用 |
| --- | --- | --- |
| L12–13 | `namespace EtwManifestParsing` / `public static class ManifestParser` | 静态类，无状态 |
| L14–19 | `AmendedQualifiers` | WMI 查询选项：`UseAmendedQualifiers = true`，否则拿不到 `EventTypeName`/`DisplayName` |
| L26–31 | `StandardOpcodeNames` | evntrace.h 通用 opcode 名表（0x00 Info … 0xF0 WinEvtReceive） |
| L34–46 | `ToStringArray` | 把 scalar 或数组的 qualifier 统一成 `string[]` |
| L53–63 | `VersionedName` / `StripVersionSuffix` | 事件名与版本后缀 `_V{n}` 的互转 |
| L78–87 | `OpcodeName` | 事件类某 opcode 的显示名（位置配对，越界钳到最后一个） |
| L89–141 | `Parse(XElement)` | 解析 manifest XML 的主体（返回 `EtwManifest`） |
| L143–156 | `GetString` / `GetMessageString` | 取属性值（冒号后段）与 `$(string.xxx)` 查找串表 |
| L158–160 | `Parse(string)` | 入口：`Parse(XElement.Parse(xml))` |
| L162–219+ | `ParseWmiEventTraceClass(Guid)` | MOF/classic 提供者的 WMI 重建路径 |

## 2. 清单 XML 路径：Parse(XElement)（L89–141）

```csharp
// 路径：上游原文/EtwExplorer/EtwManifestParsing/ManifestParser.cs L89-141
public static EtwManifest Parse(XElement element) {
    var manifest = new EtwManifest(element.ToString());
    try {
        var ns = element.GetDefaultNamespace();

        // ① stringTable：<string id="..." value="..."/>（L94-100）
        var stringTable = element.Descendants(ns + "stringTable").FirstOrDefault();
        if (stringTable != null) {
            var strings = stringTable.DescendantNodes().OfType<XElement>().ToArray();
            var table = new Dictionary<string, string>(strings.Length);
            Array.ForEach(strings, node => { try { table.Add((string)node.Attribute("id"), (string)node.Attribute("value")); } catch { } });
            manifest.StringTable = table;
        }

        // ② provider 三要素：name / symbol / guid（L102-105）
        var providerElement = element.Descendants(ns + "provider").First();
        manifest.ProviderName = (string)providerElement.Attribute("name");
        manifest.ProviderSymbol = (string)providerElement.Attribute("symbol");
        manifest.ProviderGuid = Guid.Parse((string)providerElement.Attribute("guid"));

        // ③ events：value/symbol/level/opcode/version/template/keyword/task（L107-120）
        var events = from node in element.Descendants(ns + "event")
                     let level = GetString(node.Attribute("level"))
                     select new EtwEvent {
                         Value = (int)node.Attribute("value"),
                         Symbol = (string)node.Attribute("symbol"),
                         Level = level.Substring(level.IndexOf(':') + 1),  // "win:Informational" → "Informational"
                         Opcode = GetString(node.Attribute("opcode")),        // "win:Start" → "Start"
                         Version = (int)node.Attribute("version"),
                         Template = (string)node.Attribute("template"),
                         Keyword = (string)node.Attribute("keywords"),
                         Task = (string)node.Attribute("task")
                     };
        manifest.Events = events.ToArray();

        // ④ keywords：mask 去掉 "0x" 前缀后按十六进制 ulong 解析（L122-128）
        var keywords = element.Descendants(ns + "keyword").Select(node => new EtwKeyword {
            Name = (string)node.Attribute("name"),
            Mask = ulong.Parse(((string)node.Attribute("mask")).Substring(2), System.Globalization.NumberStyles.HexNumber),
            Message = GetMessageString(manifest, (string)node.Attribute("message"))
        });
        manifest.Keywords = keywords.ToArray();

        // ⑤ templates / tasks 直接交给 EtwTemplate / EtwTask 解析（L130-134）
        manifest.Templates = element.Descendants(ns + "template").Select(n => new EtwTemplate(n)).ToArray();
        manifest.Tasks = element.Descendants(ns + "task").Select(n => new EtwTask(n, manifest)).ToArray();
        return manifest;
    } catch (Exception ex) {
        throw new ApplicationException("Failed to parse manifest XML", ex);   // 统一包装异常
    }
}
```

- 看点 1：`Level`、`Opcode` 用 `GetString` 取冒号后段 —— 清单里是 `win:Informational`/`win:Start`，这里只留本地名。对检测：**事件元数据里的 level/opcode 字符串是“本地化名”，不是数字**。
- 看点 2：`keywords` 的 `mask` 必带 `0x` 前缀（`Substring(2)` 后解析），`ulong` 上限 64 位 —— 这也印证了 ETW 关键字是 64 位掩码（`0xffffffffffffffff` 为全部，见 SilkETW `-uk` 默认值）。
- 看点 3：任何解析错误统一抛 `ApplicationException("Failed to parse manifest XML", ex)`。这意味着：如果清单损坏/不完整，检测工具会整体失败而不是部分解码。

## 3. 辅助函数：版本名与 opcode 名（L53–87）

```csharp
// L53-55：版本 0 无后缀，其余 _V{n}
static string VersionedName(string eventName, int version) { return version == 0 ? eventName : $"{eventName}_V{version}"; }
// L58-63："Process_V2" → "Process"（正则 ^(?<Name>.+)_V\d+$）
static string StripVersionSuffix(string name) { ... }

// L78-87：EventTypeName 与 EventType 位置对应
static string OpcodeName(string[] eventTypeNames, int index, int opcode, string templateClass) {
    if (eventTypeNames != null && eventTypeNames.Length > 0) {
        var name = eventTypeNames[Math.Min(index, eventTypeNames.Length - 1)];   // 越界钳到最后
        if (!string.IsNullOrEmpty(name)) return name;
    }
    if (StandardOpcodeNames.TryGetValue(opcode, out var standard)) return standard;
    return StripVersionSuffix(templateClass);
}
```

- 注释（L68–76）解释了为什么 `Math.Min` 钳位：`FileOperation` 类只声明了一个名字 `FileTrace`，却要覆盖 43 个 IRP 主功能码。若越界回退到 `End`，会把 `IRP_MJ_CLOSE` 误标成 `End`。
- 检测含义：**同一 provider 的事件名可以带版本后缀**（`_V2`）。搜索规则/白名单时不能只匹配不带后缀的名字。

## 4. WMI 回退路径：ParseWmiEventTraceClass（L162–219+）

```csharp
// 路径：上游原文/EtwExplorer/EtwManifestParsing/ManifestParser.cs L162-195
public static EtwManifest ParseWmiEventTraceClass(Guid provider) {
    // ① 遍历 root\WMI 下所有 __superclass = 'EventTrace' 的类，比较其 guid qualifier
    var providerSearcher = new ManagementObjectSearcher("root\\WMI",
        $"SELECT * FROM meta_class WHERE __superclass = 'EventTrace'", AmendedQualifiers);
    ManagementClass providerClass = null;
    foreach (ManagementClass candidateProviderClass in providerSearcher.Get()) {
        foreach (QualifierData qd in candidateProviderClass.Qualifiers) {
            if (qd.Name.ToLower() == "guid" && new Guid((string)qd.Value) == provider) {
                providerClass = candidateProviderClass; break;
            }
        }
        if (providerClass != null) break;
    }
    if (providerClass == null)
        throw new ApplicationException($"Provider {provider} has no corresponding EventTrace class in WMI Repository");

    // ② 一次查询取整棵子树，再在内存里遍历（L185-187）
    var subtree = GetSubtreeBySuperclass((string)providerClass["__CLASS"]);
    var mof = ToMofString(providerClass, subtree);       // 合成 MOF 文本

    var manifest = new EtwManifest(mof) {
        ProviderGuid = provider,
        ProviderSymbol = (string)providerClass["__CLASS"]
    };
    // ③ provider 名与关键字不靠 WMI：用 TraceEventProviders 取（L201-210）
    manifest.ProviderName = TraceEventProviders.GetProviderName(provider);
    manifest.Keywords = TraceEventProviders.GetProviderKeywords(provider)
        .Select(info => new EtwKeyword { Name = info.Name, Mask = info.Value, Message = info.Description }).ToArray();
    // ④ 事件在“孙类”：categoryVersionClass 子树（L212-219）
    foreach (var categoryVersionClass in ChildrenOf(subtree, (string)providerClass["__CLASS"])) { ... }
}
```

- 注释（L163–167）说明了这一路的意图：把旧式 MOF provider 的元数据“尽力”塞进 instrumentation manifest 格式。
- 注释（L201–203）说明了取巧：provider 名与关键字直接用 `Microsoft.Diagnostics.Tracing` 的 `TraceEventProviders`（即 TDH 枚举的结果），而不是解析 `Description` qualifier —— 因为“not always?”（并非总有）。
- 检测含义：`root\WMI` 的 `EventTrace` 类是**旧的 classic provider 元数据仓库**；有些安全产品/EDR 会依赖它，禁用/破坏 WMI 仓库会影响这些元数据读取，但不影响已注册的现代清单 provider 的事件发射。

## 5. 对检测工具的启示（静态结论）

1. **“枚举得到的事件” ≠ “运行时看到的事件”**：清单里列出的事件可能因为 provider 未启用、level/keyword 过滤而不发；反之 TraceLogging 自描述事件不在清单里却能发（见 03 号注释 `get_event_type`）。
2. 检查 provider 是否存在的三条证据：注册表清单（`wevtutil gp`）、WMI `EventTrace` 类（本文件路径 B）、TDH `TdhEnumerateProviders`（krabsetw `provider_name_to_guid` 路径）。三者不一致本身就是异常线索。
3. 版本后缀 `_V{n}`、关键字 64 位掩码、opcode 本地名——写匹配规则时的三个易错点。

## 出处

[上游原文/README.md](../上游原文/README.md)（EtwExplorer 条目）；[上游原文/SHA256SUMS.txt](../上游原文/SHA256SUMS.txt)；相关：[拆解注释/03](03-krabsetw-事件解码与Schema缓存.md)（TraceLogging/清单判别）、[机制与源码拆解.md](../机制与源码拆解.md) 第 3 节（Provider 模型）。
