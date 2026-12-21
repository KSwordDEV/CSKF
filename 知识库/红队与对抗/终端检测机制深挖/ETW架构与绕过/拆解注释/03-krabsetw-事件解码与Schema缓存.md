# 拆解注释 03：krabsetw 事件解码与 Schema 缓存

- 原文件：`上游原文/krabsetw/krabs/krabs/trace.hpp`（全 580 行，取 L37–67、L403–508、L544–548）
- 原文件：`上游原文/krabsetw/krabs/krabs/parser.hpp`（全 635 行，取 L168–273）
- 原文件：`上游原文/krabsetw/krabs/krabs/tdh_helpers.hpp`（全 226 行，取 L18–149）
- 上游：https://github.com/microsoft/krabsetw ，commit `d71d74e12ae7df09f6353e664bade9328fe09031`，MIT
- 证据状态：静态阅读，**未编译、未运行**。

本文件拆解“事件到了消费者之后如何被解码”这一段：事件类型判别、schema 查找、属性定位（带 hint 的线性扫描 + 访问顺序学习）、以及 C++ 类型与 TDH 类型的对应检查。这一步是检测误判的主要来源之一（字段错位、事件类型判错、属性解析越界），所以花力气读。

## 1. 事件类型判别：get_event_type（trace.hpp L406–426）

```cpp
// 路径：上游原文/krabsetw/krabs/krabs/trace.hpp L406-426
inline DECODING_SOURCE get_event_type(const EVENT_RECORD& record)
{
    // The logic is reverse-engineered from tdh!TdhGetEventInformation
    auto has_ext_event_schema_tl = [](const EVENT_RECORD& record) {
        if (record.ExtendedDataCount) {
            for (USHORT i = 0; i < record.ExtendedDataCount; i++) {
                if (record.ExtendedData[i].ExtType == EVENT_HEADER_EXT_TYPE_EVENT_SCHEMA_TL)
                    return true;      // TraceLogging 事件的 schema 在扩展数据里
            }
        }
        return false;
    };
    if (record.EventHeader.Flags & EVENT_HEADER_FLAG_TRACE_MESSAGE)
        return DecodingSourceWPP;                          // WPP
    else if (record.EventHeader.EventDescriptor.Channel == 11 || has_ext_event_schema_tl(record))
        return DecodingSourceTlg;                          // TraceLogging（Channel 11 = TraceLogging 通道）
    else if (record.EventHeader.Flags & EVENT_HEADER_FLAG_CLASSIC_HEADER)
        return DecodingSourceWbem;                         // WMI/MOF（CLASSIC_HEADER）
    else
        return DecodingSourceXMLFile;                      // 清单事件
}
```

- 判别顺序固定为 WPP → Tlg → Wbem → XMLFile。注释说明这段逻辑是**从 `tdh!TdhGetEventInformation` 逆向**的，即它模仿 TDH 的判定。
- 检测含义：一个事件的 `Channel`、`Flags`、`ExtendedData` 会决定它在消费端能不能被解出字段。如果某个事件“看得到但字段全空”，先查 `DECODING_SOURCE` 是否走错（例如 TraceLogging 事件被当清单解析）。

## 2. 统计：trace_stats 与 EventsLost（trace.hpp L47–67）

```cpp
// 路径：上游原文/krabsetw/krabs/krabs/trace.hpp L58-66
trace_stats(uint64_t eventsHandled, const EVENT_TRACE_PROPERTIES& props)
    : buffersCount(props.NumberOfBuffers)
    , buffersFree(props.FreeBuffers)
    , buffersWritten(props.BuffersWritten)
    , buffersLost(props.RealTimeBuffersLost)
    , eventsTotal(eventsHandled + props.EventsLost)
    , eventsHandled(eventsHandled)
    , eventsLost(props.EventsLost)
```

- 统计由两部分拼成：会话属性里的 `EventsLost`/`RealTimeBuffersLost`（内核计数）+ 消费者自己的 `eventsHandled_`（`on_event` L490–494 每次 `++eventsHandled_`）。`eventsTotal = eventsHandled + EventsLost` 就是“总量”。
- 检测含义：**“事件缺失”有可量化的判据**——`eventsLost` 大表示缓冲区/消费者跟不上（正常丢事件），而不是被绕过；反之 `eventsLost == 0` 且 `eventsHandled` 骤降，才是“源头没写”或“会话配置没开”。

## 3. on_event / enable / query_stats（trace.hpp L490–508、L544–548）

```cpp
// 路径：上游原文/krabsetw/krabs/krabs/trace.hpp L490-494
void trace<T>::on_event(const EVENT_RECORD &record) { ++eventsHandled_; T::forward_events(record, *this); }
// ↑ 计数先行，再交给用户回调（T::forward_events）

// 路径：上游原文/krabsetw/krabs/krabs/trace.hpp L497-508
void trace<T>::enable(const typename T::provider_type &p)
{
    providers_.push_back(std::ref(p));                       // 记录 provider 供 enable_providers() 使用
    if constexpr (!std::is_same_v<typename T::provider_type, krabs::kernel_provider>) {
        if (p.trace_logging_full_schema_hashing_enabled())   // 可选：开启 TraceLogging 全量 schema 哈希
            context_.schema_locator.enable_trace_logging_full_schema_hashing(p.guid_);
    }
}
```

- `enable()` 有两个作用：把 provider 记入列表（稍后 `enable_providers()` 里真正调 `EnableTraceEx2`），以及把“该 provider 需要 TraceLogging 全量哈希”告诉 schema 定位器。`if constexpr` 排除了 kernel provider（没有 TraceLogging 事件）。

## 4. 属性定位：parser 构造（parser.hpp L168–188）

```cpp
// 路径：上游原文/krabsetw/krabs/krabs/parser.hpp L168-187
inline parser::parser(const schema &s)
: schema_(s)
, pLayout_(s.pLayout_)
, pData_((const BYTE*)s.record_.UserData)          // 原始负载字节指针
, dataLength_(s.record_.UserDataLength)            // 负载长度
, pointerSize_(size_provider::get_pointer_size(s.record_))  // 32/64 位由事件的指针大小决定
, nextHint_(0), lastIndex_(s.pSchema_->PropertyCount), debugWalked_(0)
{
    if (pLayout_ != nullptr) {
        nextHint_ = pLayout_->successor(lastIndex_);   // 上次访问到结尾 → 回到第一个
        firstDynamic_ = pLayout_->first_dynamic(pointerSize_);
        inlineStarts_[0] = pLayout_->fixed_offset(firstDynamic_, pointerSize_);
    } else { firstDynamic_ = 0; inlineStarts_[0] = 0; }
    resolvedSlots_ = 1;
}
```

- 负载是“按 schema 解释的字节块”（注释 L235–238），解析器不是按字段名逐次 Tdh 调用，而是在本地做偏移游标（`inlineStarts_`/`spillStarts_`）——这解释了性能来源。

## 5. 属性名 → 索引：带 hint 的线性扫描 + 访问顺序学习（parser.hpp L199–259）

```cpp
// 路径：上游原文/krabsetw/krabs/krabs/parser.hpp L199-214
inline ULONG parser::find_index(std::wstring_view name, ULONG hint) const
{
    if (pLayout_ != nullptr) return pLayout_->find(name, hint);   // 有“布局图”时用快速路径
    const ULONG count = schema_.pSchema_->PropertyCount;
    if (hint >= count) hint = 0;
    for (ULONG n = 0; n < count; ++n) {                          // 否则从 hint 起环形线性扫描
        const ULONG i = (hint + n) % count;
        if (name == property_name(i)) return i;                  // property_name 用 NameOffset 定位（L216-221）
    }
    return count;                                                // 未找到返回 count
}

// 路径：上游原文/krabsetw/krabs/krabs/parser.hpp L245-259（find_property 内）
// Resolve property name to index via hinted linear scan.
// ** This assumes that callers typically access properties in event order. **
const ULONG index = find_index(name, hint);
if (pLayout_ != nullptr) {
    pLayout_->learn(lastIndex_, index);      // 记住“上次这个属性后面跟的是哪个”→ 下次直跳
    nextHint_ = pLayout_->successor(index);
} else nextHint_ = (index + 1) % totalPropCount;
lastIndex_ = index;
```

- 这是整段解码里最值得记住的一句：**属性访问假设调用方按事件字段顺序访问**，并依据历史访问顺序建立 hint（`learn(lastIndex_, index)`）。如果回调里乱序取字段，或者同一 schema 多个变体共用缓存键，hint 可能退化为线性扫描，甚至取到错误类型的字段（配合第 6 节）。
- 安全相关：`find_property` 找不到时返回空的 `property_info()`（L248–250），上层对该值的读取可能返回空字符串——**“字段缺失”有两种可能：Provider 没写，还是消费端没找到**。

## 6. 类型映射与调试断言（tdh_helpers.hpp L18–149）

```cpp
// 路径：上游原文/krabsetw/krabs/krabs/tdh_helpers.hpp L18-20
#define CASE_TYPE(enum) case TDH_INTYPE_##enum: return #enum
inline const char* in_type_to_string(_TDH_IN_TYPE type) { ... }  // 给 TDH 输入类型一个可读名

// 路径：上游原文/krabsetw/krabs/krabs/tdh_helpers.hpp L91-127
#ifndef NDEBUG                                       // 只在 debug 构建生效
inline void throw_if_invalid(std::wstring_view name, const property_info& info, _TDH_IN_TYPE requested)
{
    auto actual = (_TDH_IN_TYPE)info.pEventPropertyInfo_->nonStructType.InType;
    if (requested == actual) return;
    throw type_mismatch_assert(ansiName, in_type_to_string(actual), in_type_to_string(requested)); // 类型不符抛异常
}
#define BUILD_ASSERT(type, tdh_type) template <> inline void assert_valid_assignment<type>(...) { throw_if_invalid(...); }
BUILD_ASSERT(std::wstring, TDH_INTYPE_UNICODESTRING);
BUILD_ASSERT(uint32_t,  TDH_INTYPE_UINT32);
... // 逐个特化：wstring/string/counted_string/int8..uint64/float/double/FILETIME/SYSTEMTIME/ip_address/socket_address/sid/pointer/bool
```

- 释放构建里 `assert_valid_assignment` 是空的（`#ifndef NDEBUG` 外）；**type mismatch 只在 debug 构建报错**。这对检测的启示：如果你用 krabsetw 写检测工具并在生产用 release，**取错类型的属性会静默返回错值/空值**，看起来像“Provider 没发数据”。
- L129–134 的注释提醒：不要随便加断言，因为 C++ 与 ETW 表示未必一致（bool、variant、变长）。

## 7. 对“解码失败”的系统化判断

把本节展开成排查顺序（静态结论，未运行）：

1. 事件是否被识别为正确的 `DECODING_SOURCE`（WPP / Tlg / Wbem / XMLFile）；
2. 清单是否可用（`TdhGetEventInformation` 成功；或 `wevtutil gp` 能输出；或 EtwExplorer 的 WMI 回退能查到）；
3. 是否命中 TraceLogging schema 缓存键冲突 → 需要 `enable_trace_logging_full_schema_hashing()`（`provider.hpp` L275–303）；
4. 属性访问顺序是否与事件字段顺序一致（hint 退化）；
5. release 构建下的类型错配（debug 才断言）；
6. 负载长度是否耗尽（parser 的 debug 检查假定“缓冲耗尽时最多剩一个属性”，见 parser.hpp L261–273 的注释）。

## 出处

[上游原文/README.md](../上游原文/README.md)（krabsetw 条目）；[上游原文/SHA256SUMS.txt](../上游原文/SHA256SUMS.txt)；[拆解注释/02](02-krabsetw-会话封装与Provider启用.md)（同一仓库的会话侧）。
