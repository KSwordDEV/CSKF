# 拆解注释：`IAmsiStream` 实现与 `IAntimalware::Scan` 调用方（AmsiStream 示例）

- 原文件：`上游原文/Windows-classic-samples/Samples/AmsiStream/AmsiStream.cpp`，行范围 1–325（全文）
- 配套：`上游原文/Windows-classic-samples/Samples/AmsiStream/README.md`
- 上游：microsoft/Windows-classic-samples，commit `434f6002bdf9cf9829406c3ff2b33387982d6168`，MIT（`上游原文/Windows-classic-samples/LICENSE`）
- 说明：代码为节选，行号对应上游文件；注释为整理者所加。仅静态阅读，未编译、未运行；示例的 `wmain` 在 `CoInitializeEx` 后调 `IAntimalware::Scan`，未经 `amsi.dll` 的 `AmsiScan*` 导出，因此库内不执行它。

## 1. 用途与 AppName（1–6）

```cpp
constexpr wchar_t AppName[] = L"Contoso Script Engine v3.4.9999.0";   // 6
```

- 这个示例扮演的是**调用 AMSI 的应用（宿主/脚本引擎）**，而不是提供程序：它自己实现 `IAmsiStream`（用文件或内存缓冲提供内容），再通过 `CoCreateInstance(__uuidof(CAntimalware), ...)` 拿到 `IAntimalware`，调 `IAntimalware::Scan(stream, &result, &provider)`。`AppName` 是它作为调用应用声称的名字，会被写进 `AMSI_ATTRIBUTE_APP_NAME` 交给提供程序。
- 与 `AmsiProvider` 示例对照，可以看到 AMSI 的两端：**应用侧**（`AmsiInitialize`/`AmsiScanBuffer`，或直接 `IAntimalware::Scan`）和**提供程序侧**（`IAntimalwareProvider::Scan` 接收 `IAmsiStream`）。两个示例合起来说明 `amsi.dll` 实际做的是：接收应用提交的缓冲，把它包装成 `IAmsiStream`，再分发给注册的提供程序，聚合并行结果。

## 2. `CAmsiStreamBase::BaseGetAttribute`（8–81）

```cpp
HRESULT BaseGetAttribute(_In_ AMSI_ATTRIBUTE attribute, _In_ ULONG bufferSize,
    _Out_writes_bytes_to_(bufferSize, *actualSize) PBYTE buffer, _Out_ ULONG* actualSize)
{
    wprintf(L"GetAttribute() called with: attribute = %u, bufferSize = %u\n", attribute, bufferSize); // 36
    if (actualSize == nullptr || (buffer == nullptr && bufferSize > 0))
        return E_INVALIDARG;                                       // 38–40
    *actualSize = 0;                                               // 42
    switch (attribute)
    {
    case AMSI_ATTRIBUTE_CONTENT_SIZE:
        return CopyAttribute(&m_contentSize, sizeof(m_contentSize), bufferSize, buffer, actualSize); // 47
    case AMSI_ATTRIBUTE_CONTENT_NAME:
        return CopyAttribute(m_contentName, (wcslen(m_contentName) + 1) * sizeof(WCHAR), bufferSize, buffer, actualSize); // 50
    case AMSI_ATTRIBUTE_APP_NAME:
        return CopyAttribute(AppName, sizeof(AppName), bufferSize, buffer, actualSize);  // 53
    case AMSI_ATTRIBUTE_SESSION:
        constexpr HAMSISESSION session = nullptr; // no session for file stream
        return CopyAttribute(&session, sizeof(session), bufferSize, buffer, actualSize); // 56–57
    }
    return E_NOTIMPL; // unsupport attribute                           // 60
}
```

```cpp
HRESULT CopyAttribute(const void* resultData, size_t resultSize,
    ULONG bufferSize, PBYTE buffer, ULONG* actualSize)
{
    *actualSize = (ULONG)resultSize;                                 // 70
    if (bufferSize < resultSize)
        return E_NOT_SUFFICIENT_BUFFER;                              // 73
    memcpy_s(buffer, bufferSize, resultData, resultSize);            // 75
    return S_OK;
}
```

- 对照 `nf-amsi-iamsistream-getattribute.md:57-71, 106-112`：`retData` 在成功时是已写字节数；在 `E_NOT_SUFFICIENT_BUFFER` 时是所需字节数。`CopyAttribute` 先在 70 行写长度，再比较缓冲区，正是两段式协议最小的实现。
- 字符串属性连结尾 NUL 一起拷（`(wcslen+1) * sizeof(WCHAR)`）；`APP_NAME` 用 `sizeof(AppName)`，`constexpr wchar_t[]` 含尾零。
- `BaseGetAttribute` **不处理** `AMSI_ATTRIBUTE_CONTENT_ADDRESS`（返回 `E_NOTIMPL`），而 `CAmsiMemoryStream` 在 180–190 行的覆写里补上这一项；`CAmsiFileStream` 保持不提供，于是提供程序只能通过 `Read` 分块取文件内容——这正是两条数据路径（`CONTENT_ADDRESS` 全量指针 vs `Read` 流式）在流实现侧如何被选择的例子。
- `AMSI_ATTRIBUTE_SESSION` 返回 `nullptr`，文档说明“内容自包含时返回 nullptr”；同一次脚本被拆成多个块交给 AMSI 时，应用会返回同一个 session 值以把多次扫描串起来。

## 3. 文件流 `CAmsiFileStream`（84–159）

```cpp
class CAmsiFileStream : public RuntimeClass<RuntimeClassFlags<ClassicCom>, IAmsiStream>, CAmsiStreamBase
{
    HRESULT RuntimeClassInitialize(_In_ LPCWSTR fileName)
    {
        hr = SetContentName(fileName);                               // 91
        m_fileHandle.Attach(CreateFileW(fileName, GENERIC_READ, 0, nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr)); // 97–103
        ...
        GetFileSizeEx(m_fileHandle.Get(), &fileSize);                // 113
        m_contentSize = (ULONGLONG)fileSize.QuadPart;                // 119
        return S_OK;
    }
    STDMETHOD(GetAttribute)(...) { return BaseGetAttribute(attribute, bufferSize, buffer, actualSize); } // 126–133
    STDMETHOD(Read)(_In_ ULONGLONG position, _In_ ULONG size, PBYTE buffer, _Out_ ULONG* readSize)
    {
        wprintf(L"Read() called with: position = %I64u, size = %u\n", position, size); // 141
        OVERLAPPED o = {};
        o.Offset = LODWORD(position);
        o.OffsetHigh = HIDWORD(position);                            // 143–145
        if (!ReadFile(m_fileHandle.Get(), buffer, size, readSize, &o)) { ... return hr; } // 147–152
        return S_OK;
    }
};
```

- `Read` 的 `position` 是 64 位偏移，拆成 `OVERLAPPED.Offset/OffsetHigh` 做到**随机访问**而不用维护文件指针：提供程序可以从任意偏移分块读，而 AMSI 允许 `Read` 在任意 `position` 被调。`CreateFileW` 的 `dwShareMode=0` 表示示例独占打开文件。
- 文件名同时作为 `CONTENT_NAME`（`SetContentName`），因此提供程序看到的 `AMSI_ATTRIBUTE_CONTENT_NAME` 是完整路径。对检测视角：AMSI 提供程序日志/sysmon 事件里的脚本名可来自这里，而 `AmsiScanBuffer` 的 `contentName` 由调用应用自主填写，**可以是空串（PowerShell 交互式输入）或任意字符串**，不能当可靠审计字段。

## 4. 内存流 `CAmsiMemoryStream`（161–216）

```cpp
const char SampleStream[] = "Hello, world";                          // 161

class CAmsiMemoryStream : public RuntimeClass<RuntimeClassFlags<ClassicCom>, IAmsiStream>, CAmsiStreamBase
{
    HRESULT RuntimeClassInitialize()
    {
        m_contentSize = sizeof(SampleStream);
        return SetContentName(L"Sample content.txt");                // 166–170
    }
    STDMETHOD(GetAttribute)(...)
    {
        HRESULT hr = BaseGetAttribute(...);                          // 180
        if (hr == E_NOTIMPL)
        {
            switch (attribute)
            {
            case AMSI_ATTRIBUTE_CONTENT_ADDRESS:
                const void* contentAddress = SampleStream;
                hr = CopyAttribute(&contentAddress, sizeof(contentAddress), bufferSize, buffer, actualSize); // 186–187
            }
        }
        return hr;
    }
    STDMETHOD(Read)(_In_ ULONGLONG position, _In_ ULONG size, PBYTE buffer, _Out_ ULONG* readSize)
    {
        *readSize = 0;
        if (position >= m_contentSize) return HRESULT_FROM_WIN32(ERROR_HANDLE_EOF);  // 202–206
        if (size > m_contentSize - position) size = static_cast<ULONG>(m_contentSize - position); // 208–210
        *readSize = size;
        memcpy_s(buffer, size, SampleStream + position, size);       // 212–213
        return S_OK;
    }
};
```

- 内存流同时提供 `CONTENT_ADDRESS`（指向静态缓冲 `SampleStream` 的指针）和可用的 `Read` 覆写；`Read` 在越过末尾时返回 `HRESULT_FROM_WIN32(ERROR_HANDLE_EOF)` 而不是 `S_OK` + 0 字节。`Read` 契约（`nf-amsi-iamsistream-read.md`）只列 `S_OK`/`E_INVALIDARG`/`E_NOT_VALID_STATE`，示例用 `ERROR_HANDLE_EOF` 表示“读到末尾”，说明实现侧允许在 `Read` 里返回带具体 Win32 错误码的 HRESULT，提供程序应对 `FAILED(hr)` 做停止读取处理。
- 真实场景里，`AmsiScanBuffer` 调用时内容在调用方的缓冲里，`amsi.dll` 内部包装的流通常会给 `CONTENT_ADDRESS`；文件型（如杀软回扫磁盘文件）则走 `Read`。

## 5. 调用 `IAntimalware::Scan`（218–260）

```cpp
class CStreamScanner
{
    HRESULT Initialize()
    {
        return CoCreateInstance(__uuidof(CAntimalware), nullptr, CLSCTX_INPROC_SERVER, IID_PPV_ARGS(&m_antimalware)); // 223–227
    }
    HRESULT ScanStream(_In_ IAmsiStream* stream)
    {
        ComPtr<IAntimalwareProvider> provider; AMSI_RESULT r;
        HRESULT hr = m_antimalware->Scan(stream, &r, &provider);    // 235
        if (FAILED(hr)) return hr;
        wprintf(L"Scan result is %u. IsMalware: %d\n", r, AmsiResultIsMalware(r)); // 240
        if (provider) {
            PWSTR name;
            hr = provider->DisplayName(&name);                       // 244
            wprintf(L"Provider display name: %s\n", name);          // 246
            CoTaskMemFree(name);                                    // 247
        }
        return S_OK;
    }
    ComPtr<IAntimalware> m_antimalware;
};
```

- `__uuidof(CAntimalware)` 是 `amsi.h`/`amsi.idl` 里的 coclass，`CLSCTX_INPROC_SERVER` 表明它由 `amsi.dll` 在同进程提供。`IAntimalware::Scan` 的第三个参数是产生这个结果的提供程序（`IAntimalwareProvider*`），失败时为 `nullptr`；这与 `IAntimalwareProvider::Scan(stream, result)` 只有两个参数形成对比（见 `nf-amsi-iantimalware-scan.md:55-67` 与 `nf-amsi-iantimalwareprovider-scan.md:55-63`）。
- 结果用 `AmsiResultIsMalware(r)` 判定是否恶意（不是直接比较 32768），与微软文档建议一致（`ne-amsi-amsi_result.md:83`、`nf-amsi-amsiscanbuffer.md` 备注）。`Provider display name` 在 README 的示例输出里是 `Windows Defender Antivirus`（`AmsiStream/README.md:45-46`）。

## 6. 入口与参数分支（262–325）

```cpp
HRESULT ScanArguments(_In_ int argc, _In_reads_(argc) wchar_t** argv)
{
    CStreamScanner scanner;
    HRESULT hr = scanner.Initialize();                              // 264–265
    if (argc < 2)
    {
        ComPtr<IAmsiStream> stream;
        hr = MakeAndInitialize<CAmsiMemoryStream>(&stream);         // 277
        hr = scanner.ScanStream(stream.Get());                      // 282
    }
    else
    {
        for (int i = 1; i < argc; i++)
        {
            ComPtr<IAmsiStream> stream;
            hr = MakeAndInitialize<CAmsiFileStream>(&stream, argv[i]); // 297
            hr = scanner.ScanStream(stream.Get());                  // 302
        }
    }
    return S_OK;
}

int __cdecl wmain(_In_ int argc, _In_reads_(argc) WCHAR **argv)
{
    HRESULT hr = CoInitializeEx(nullptr, COINIT_MULTITHREADED);     // 316
    if (SUCCEEDED(hr)) { hr = ScanArguments(argc, argv); CoUninitialize(); }
    return 0;
}
```

- 无参数时扫描内置内存流，有参数时逐个扫描命令行给出的文件路径；`README.md:31-46` 的示例输出展示了 `GetAttribute` 的调用序列（`attribute = 0,1,2,3,4,6,8` 等）和最终 `Scan result is 1. IsMalware: 0`——`1` 即 `AMSI_RESULT_NOT_DETECTED`。
- `README.md:33-41` 显示对字符串属性 `attribute = 0` 先调 `bufferSize = 1` 再调 `bufferSize = 68`：这对应“先探长度、再取内容”的两段式；`bufferSize = 1` 是第一种尝试，返回 `E_NOT_SUFFICIENT_BUFFER` 给出确切大小。
- `CoInitializeEx(COINIT_MULTITHREADED)` 说明 `amsi.dll` 的 COM 对象不要求 STA；这与 `SampleAmsiProvider` 的 `ThreadingModel=Both` 对应。
