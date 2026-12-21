# 拆解注释：`SampleAmsiProvider`（IAntimalwareProvider 进程内 COM 提供程序）

- 原文件：`上游原文/Windows-classic-samples/Samples/AmsiProvider/AmsiProvider.cpp`，行范围 1–280（全文）
- 配套：`上游原文/Windows-classic-samples/Samples/AmsiProvider/AmsiProvider.def`、`README.md`、`stdafx.h`、`stdafx.cpp`
- 上游：microsoft/Windows-classic-samples，commit `434f6002bdf9cf9829406c3ff2b33387982d6168`，MIT（`上游原文/Windows-classic-samples/LICENSE`）
- 说明：代码为节选，行号对应上游文件；注释为整理者所加。仅静态阅读，未编译、未 `regsvr32` 注册。

## 1. DLL 入口与 TraceLogging（1–30）

```cpp
// Define a trace logging provider: 00604c86-2d25-46d6-b814-cd149bfdf0b3
TRACELOGGING_DEFINE_PROVIDER(g_traceLoggingProvider, "SampleAmsiProvider",
    (0x00604c86, 0x2d25, 0x46d6, 0xb8, 0x14, 0xcd, 0x14, 0x9b, 0xfd, 0xf0, 0xb3)); // 6–7

BOOL APIENTRY DllMain(HMODULE module, DWORD reason, LPVOID reserved)
{
    switch (reason)
    {
    case DLL_PROCESS_ATTACH:
        g_currentModule = module;                 // 16：DllRegisterServer 需要模块路径
        DisableThreadLibraryCalls(module);        // 17
        TraceLoggingRegister(g_traceLoggingProvider); // 18
        TraceLoggingWrite(g_traceLoggingProvider, "Loaded"); // 19
        Module<InProc>::GetModule().Create();     // 20：WRL 进程内 COM 服务器
        break;
    case DLL_PROCESS_DETACH:
        Module<InProc>::GetModule().Terminate();  // 24
        TraceLoggingWrite(g_traceLoggingProvider, "Unloaded");
        TraceLoggingUnregister(g_traceLoggingProvider); // 26
        break;
    }
    return TRUE;
}
```

- AMSI 提供程序是**被 `amsi.dll` 在调用方进程内 `LoadLibrary` 并 `CoCreateInstance` 的进程内 COM 服务器**：DLL 被加载进 `pwsh.exe`、`wscript.exe`、`winword.exe` 等进程，`DllMain` 里向 WRL 模块登记类工厂。不存在独立的“AMSI 服务进程”。
- GUID `00604c86-2d25-46d6-b814-cd149bfdf0b3` 只用于示例自身的 TraceLogging 遥测（`README.md` 给出 `xperf -start mySession -f myFile.etl -on 00604c86-...` 的抓取命令），**不是** AMSI 的通道 GUID。
- 因为寄居在宿主进程里，提供程序（如 Defender 的 `MpOav.dll`）与 `amsi.dll` 共享同一地址空间：这既让提供程序能以本地函数调用方式被扫描（延迟低），也意味着对宿主进程内 `amsi.dll`/提供程序代码做内存补丁在技术上可行——这是“内存补丁”类绕过赖以成立的架构前提。

## 2. COM 样板与 RAII 缓冲（33–73）

```cpp
STDAPI DllGetClassObject(_In_ REFCLSID rclsid, _In_ REFIID riid, _Outptr_ LPVOID FAR* ppv) // 38
{
    return Module<InProc>::GetModule().GetClassObject(rclsid, riid, ppv);
}
```

```cpp
template<typename T> class HeapMemPtr { ...
    ~HeapMemPtr() { if (p) HeapFree(GetProcessHeap(), 0, p); }   // 57–60
    HRESULT Alloc(size_t size) { p = reinterpret_cast<T*>(HeapAlloc(GetProcessHeap(), 0, size)); return p ? S_OK : E_OUTOFMEMORY; } // 62–66
};
```

- `DllGetClassObject`/`DllCanUnloadNow` 是标准 COM 导出，`AmsiProvider.def` 只导出 `DllRegisterServer`、`DllUnregisterServer`、`DllCanUnloadNow`、`DllGetClassObject` 四项（`AmsiProvider.def` 1–9 行）。
- `HeapMemPtr` 让 `GetStringAttribute` 返回的 `HeapAlloc` 内存在离开作用域时被释放；AMSI 传入的 `AMSI_ATTRIBUTE_APP_NAME`/`CONTENT_NAME` 是 `LPWSTR`，长度不固定，需要两次调用（见下）。

## 3. 类声明与属性读取（75–127）

```cpp
class
    DECLSPEC_UUID("2E5D8A62-77F9-4F7B-A90C-2744820139B2")
    SampleAmsiProvider : public RuntimeClass<RuntimeClassFlags<ClassicCom>, IAntimalwareProvider, FtmBase> // 75–77
{
    IFACEMETHOD(Scan)(_In_ IAmsiStream* stream, _Out_ AMSI_RESULT* result) override;   // 80
    IFACEMETHOD_(void, CloseSession)(_In_ ULONGLONG session) override;                  // 81
    IFACEMETHOD(DisplayName)(_Outptr_ LPWSTR* displayName) override;                    // 82
};
```

```cpp
template<typename T>
T GetFixedSizeAttribute(_In_ IAmsiStream* stream, _In_ AMSI_ATTRIBUTE attribute)      // 89–101
{
    T result; ULONG actualSize;
    if (SUCCEEDED(stream->GetAttribute(attribute, sizeof(T), reinterpret_cast<PBYTE>(&result), &actualSize)) &&
        actualSize == sizeof(T))
        return result;
    return T();
}

HeapMemPtr<wchar_t> GetStringAttribute(_In_ IAmsiStream* stream, _In_ AMSI_ATTRIBUTE attribute) // 103–117
{
    ULONG allocSize; ULONG actualSize;
    if (stream->GetAttribute(attribute, 0, nullptr, &allocSize) == E_NOT_SUFFICIENT_BUFFER &&   // 109：探长度
        SUCCEEDED(result.Alloc(allocSize)) &&                                                  // 110
        SUCCEEDED(stream->GetAttribute(attribute, allocSize, reinterpret_cast<PBYTE>(result.Get()), &actualSize)) && // 111
        actualSize <= allocSize)
        return result;
    return HeapMemPtr<wchar_t>();
}
```

- 接口契约（`amsi.h`：`IAntimalwareProvider` 继承 `IUnknown`）：`Scan(IAmsiStream*, AMSI_RESULT*)`、`CloseSession(ULONGLONG)`、`DisplayName(LPWSTR**)`。`DisplayName` 返回的字符串由调用方 `CoTaskMemFree` 释放。
- `GetAttribute` 的**两段式调用**：第一次传 `dataSize=0, data=nullptr`，实现应返回 `E_NOT_SUFFICIENT_BUFFER` 并在 `retData` 写所需字节数；第二次按该长度分配后再取。固定长度属性（`CONTENT_SIZE`、`SESSION`、`CONTENT_ADDRESS`）一次调用即可。这与 `nf-amsi-iamsistream-getattribute.md:57-71, 106-112` 的描述一致。
- `CONTENT_ADDRESS` 是“内容已经全量在内存中时给出的内存地址”，不是所有调用方都提供；示例用 `GetFixedSizeAttribute<PBYTE>` 读，失败得到空指针后走流式读取。

## 4. `Scan` 的两条数据路径（129–190）

```cpp
HRESULT SampleAmsiProvider::Scan(_In_ IAmsiStream* stream, _Out_ AMSI_RESULT* result)  // 129
{
    LONG requestNumber = InterlockedIncrement(&m_requestNumber);                        // 131
    auto appName = GetStringAttribute(stream, AMSI_ATTRIBUTE_APP_NAME);                 // 134
    auto contentName = GetStringAttribute(stream, AMSI_ATTRIBUTE_CONTENT_NAME);         // 135
    auto contentSize = GetFixedSizeAttribute<ULONGLONG>(stream, AMSI_ATTRIBUTE_CONTENT_SIZE); // 136
    auto session = GetFixedSizeAttribute<ULONGLONG>(stream, AMSI_ATTRIBUTE_SESSION);    // 137
    auto contentAddress = GetFixedSizeAttribute<PBYTE>(stream, AMSI_ATTRIBUTE_CONTENT_ADDRESS); // 138
    ...
    if (contentAddress)
    {
        auto result = CalculateBufferXor(contentAddress, contentSize);                  // 151：内存路径
    }
    else
    {
        BYTE cumulativeXor = 0; BYTE chunk[1024]; ULONG readSize;
        for (ULONGLONG position = 0; position < contentSize; position += readSize)      // 162
        {
            HRESULT hr = stream->Read(position, sizeof(chunk), chunk, &readSize);       // 164：分块读
            if (SUCCEEDED(hr)) cumulativeXor ^= CalculateBufferXor(chunk, readSize);    // 167
            else { ...; break; }                                                        // 174–181
        }
    }
    // AMSI_RESULT_NOT_DETECTED means "We did not detect a problem but let other providers scan it, too."
    *result = AMSI_RESULT_NOT_DETECTED;                                                 // 188
    return S_OK;                                                                        // 189
}
```

- 这是**教学用提供程序**：不判恶意，只把内容按字节 XOR 成一个校验值写 TraceLogging，最后固定返回 `AMSI_RESULT_NOT_DETECTED`。注释明说该值表示“我没发现问题，但请让其他提供程序继续扫描”——多个提供程序按注册顺序被链式调用，一个提供程序返回 `NOT_DETECTED` 不阻止后面的提供程序；返回 `DETECTED` 才聚合为恶意。这解释了 `amsi.h` 里 `AMSI_RESULT_NOT_DETECTED` 与 `AMSI_RESULT_CLEAN` 的语义区分：`CLEAN` 是“已知良好、定义更新后也不变”，`NOT_DETECTED` 是“未检出但未来定义更新可能改变”，两者在链式聚合里不是一回事。
- `session` 是 `ULONGLONG`，用于把同一段原始脚本的多笔扫描关联起来（`AMSI_ATTRIBUTE_SESSION` 文档：“return nullptr if the content is self-contained”）。`CloseSession`（192–196）在会话结束时被调。
- 读取 `stream->Read` 失败即 `break`，不再继续，但依然返回 `S_OK` 和 `NOT_DETECTED`——提供程序若在读流时出错，对 AMSI 聚合而言等同于“未检出”。这是检测视角的盲区之一：提供程序内的 `Read` 错误不会表现为脚本被阻断。

## 5. 注册表注册（214–279）与 README 要点

```cpp
STDAPI DllRegisterServer()
{
    GetModuleFileName(g_currentModule, modulePath, ARRAYSIZE(modulePath)) // 217
    StringFromGUID2(__uuidof(SampleAmsiProvider), clsidString, ARRAYSIZE(clsidString)) // 226
    // Software\Classes\CLSID\{guid} = "SampleAmsiProvider"                                  // 232–235
    // Software\Classes\CLSID\{guid}\InProcServer32 = modulePath, ThreadingModel = "Both"    // 238–245
    // Software\Microsoft\AMSI\Providers\{guid} = "SampleAmsiProvider"                       // 248–252
    return S_OK;
}
```

```cpp
STDAPI DllUnregisterServer()
{
    // 删除 Software\Microsoft\AMSI\Providers\{guid} 与 Software\Classes\CLSID\{guid}        // 267–276
}
```

- 注册是**两个键**：常规的 COM 进程内服务器注册（`HKLM\Software\Classes\CLSID\{guid}\InProcServer32`，`ThreadingModel=Both`，因为 `amsi.dll` 可能从任意线程调用 `Scan`）+ AMSI 自己的提供程序列表 `HKLM\Software\Microsoft\AMSI\Providers\{guid}`（值名可读作提供程序名）。`amsi.dll` 枚举这个键下的每个 GUID 并 `CoCreateInstance`。
- `AmsiProvider/README.md`：32 位进程会读 `HKLM\SOFTWARE\Wow6432Node\Microsoft\AMSI\Providers`，所以示例 DLL 的 32/64 位版本**都要注册**；用 `regsvr32` 注册/卸载；测试时其他提供程序（如 Defender）可能先返回结果，可临时改名以观察示例的 TraceLogging 输出。
- **检测视角**：`HKLM\Software\Microsoft\AMSI\Providers` 的异常新增 GUID、对应 `InProcServer32` 指向非系统目录的 DLL，是“注入/替换 AMSI 提供程序”这一类的持久化迹象。`nn-amsi-iantimalwareprovider.md:55-72` 还说明 Windows 10 1903 起可用 `HKLM\SOFTWARE\Microsoft\AMSI\FeatureBits` 的 `0x2` 启用提供程序 Authenticode 签名检查（默认 `0x1` 关闭），并用 `Microsoft-Windows-CodeIntegrity/Verbose` 的 3040/3041 事件确认提供程序加载。
