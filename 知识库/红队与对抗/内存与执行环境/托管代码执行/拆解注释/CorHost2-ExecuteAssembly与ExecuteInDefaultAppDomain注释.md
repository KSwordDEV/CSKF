# 拆解注释：CorHost2 的托管入口调用（ExecuteAssembly 与 ExecuteInDefaultAppDomain）

范围：dotnet/runtime 提交 `e5b08ac13dd7eb3331d60c3d603547980f4ab67d` 的
- [corhost.cpp](../上游原文/dotnet-runtime/corhost.cpp)（`src/coreclr/vm/corhost.cpp`）
- [corhost.h](../上游原文/dotnet-runtime/corhost.h)
- [mscoree.idl](../上游原文/dotnet-runtime/mscoree.idl)

引用片段保留原行号；注释为本人补写。未编译、未运行 .NET Framework，结论均为静态阅读。

## A. ExecuteAssembly：加载入口程序集并调用 Main（corhost.cpp L254-L366）

```cpp
267     // This is currently supported in default domain only
268     if (dwAppDomainId != DefaultADID)
269         return HOST_E_INVALIDOPERATION;
270
271     // No point going further if the runtime is not running...
272     if (!IsRuntimeActive())
273     {
274         return HOST_E_CLRNOTAVAILABLE;
275     }
276
277     if(!pwzAssemblyPath)
278         return E_POINTER;
279
280     if(argc < 0)
281     {
282         return E_INVALIDARG;
283     }
284
285     if(argc > 0 && argv == NULL)
286     {
287         return E_INVALIDARG;
288     }
```

- L267-L269：失败条件 1——域 ID 不是默认域（`DefaultADID` 的数值定义在未保存的头文件中）直接返回 `HOST_E_INVALIDOPERATION`，不会尝试创建/使用其它域。调用方想换域必须另走 `ExecuteInAppDomain` 或委托创建流程。
- L272-L275：失败条件 2——CLR 未启动或已停止（`IsRuntimeActive()` 为假）返回 `HOST_E_CLRNOTAVAILABLE`。
- L277-L288：参数校验顺序：路径空→`E_POINTER`；`argc < 0`→`E_INVALIDARG`；`argc > 0` 但 `argv == NULL`→`E_INVALIDARG`。`argc == 0` 时 `argv` 可以为 NULL。

```cpp
292     AppDomain *pCurDomain = SystemDomain::GetCurrentDomain();
293
294     Thread *pThread = GetThreadNULLOk();
295     if (pThread == NULL)
296     {
297         pThread = SetupThreadNoThrow(&hr);
298         if (pThread == NULL)
299         {
300             goto ErrExit;
301         }
302     }
303
304     INSTALL_UNHANDLED_MANAGED_EXCEPTION_TRAP;
305     INSTALL_UNWIND_AND_CONTINUE_HANDLER;
...
309     if (g_EntryAssemblyPath == NULL)
310     {
311         // Store the entry assembly path for diagnostic purposes (for example, dumps)
...
315         g_EntryAssemblyPath = path.Detach();
316     }
317
318     Assembly *pAssembly = AssemblySpec::LoadAssembly(pwzAssemblyPath);
...
324     {
325         GCX_COOP();
326
327         PTRARRAYREF arguments = NULL;
328         GCPROTECT_BEGIN(arguments);
329
330         // Here we call the managed method that gets the cmdLineArgs array.
331         arguments = SetCommandLineArgs(pwzAssemblyPath, argc, argv);
332
333         if(CLRConfig::GetConfigValue(CLRConfig::INTERNAL_Corhost_Swallow_Uncaught_Exceptions))
334         {
335             EX_TRY
336                 DWORD retval = pAssembly->ExecuteMainMethod(&arguments, true /* captureException */);
337                 if (pReturnValue)
338                 {
339                     *pReturnValue = retval;
340                 }
341             EX_CATCH_HRESULT (hr)
342         }
343         else
344         {
345             DWORD retval = pAssembly->ExecuteMainMethod(&arguments, false /* captureException */);
346             if (pReturnValue)
347             {
348                 *pReturnValue = retval;
349             }
350         }
351
352         GCPROTECT_END();
353     }
```

逐段说明：

1. L292-L302：当前宿主线程若还没有附着到 CLR（`GetThreadNULLOk() == NULL`），用 `SetupThreadNoThrow` 创建 Thread 对象；失败则 `goto ErrExit` 返回 `hr`。这是安装/未安装 CLR 的宿主线程进入托管代码前的统一前提；本归档未核对 `SetupThreadNoThrow` 的失败码取值。
2. L304-L305：安装未处理托管异常陷阱（`INSTALL_UNHANDLED_MANAGED_EXCEPTION_TRAP`）和展开/继续处理器；函数开头 CONTRACTL L262 注释“Throws...as we do not want it to swallow the managed exception”说明默认不希望吞掉托管异常。
3. L309-L316：仅第一次把程序集路径复制到进程全局 `g_EntryAssemblyPath`，注释写明用途是诊断（如 dump）；后续调用不会覆盖。这是一处可观测的进程内状态：首次成功的入口路径会影响该静态指针（实际是否被写入取决于 L309 时指针是否为空）。
4. L318：`AssemblySpec::LoadAssembly(pwzAssemblyPath)` 按路径加载程序集。此函数体在未保存的 `assemblyspec.cpp` 中；它是否走 LoadFrom 上下文、是否对已加载程序集去重，本归档未核实，不能仅凭该调用断言。
5. L325：`GCX_COOP()` 切到协作 GC 模式，持有托管对象引用（下一行 `PTRARRAYREF`）的代码必须在协作模式下运行；`GCPROTECT_BEGIN/END` 保护托管数组在可能的 GC 期间不被移动/回收。
6. L331：`SetCommandLineArgs` 把宿主传入的宽字符 argv 转成托管 `string[]`（函数体未保存，仅按名称与返回值形态说明）。转换失败时异常走外层的陷阱/展开，本文不推断具体失败码。
7. L333-L350：核心分支在 `CLRConfig::INTERNAL_Corhost_Swallow_Uncaught_Exceptions`：
   - 开关为真：`ExecuteMainMethod(&arguments, captureException: true)`，托管 `Main` 抛出的异常由该调用捕获经 `EX_CATCH_HRESULT` 转成 `hr`；
   - 开关为假：`captureException: false`，托管异常不在此捕获，交给 L304 安装的未处理异常陷阱（通常导致进程级失败/崩溃），`*pReturnValue` 只写入正常返回的 `retval`。
   两个分支都只在 `pReturnValue != NULL` 时写回；`Main` 的返回类型须为 `int`（返回值写入 DWORD），其他签名在 `ExecuteMainMethod` 内部如何处理未在本文核实。
8. L355-L356：卸载陷阱与展开处理器，再返回 `hr`。

## B. ExecuteInDefaultAppDomain：按名定位并调用静态方法（corhost.cpp L368-L454）

接口签名（corhost.h L88-L92；mscoree.idl 中 `ICLRRuntimeHost::ExecuteInDefaultAppDomain`）：

```cpp
88      STDMETHODIMP ExecuteInDefaultAppDomain(LPCWSTR pwzAssemblyPath,
89                                             LPCWSTR pwzTypeName,
90                                             LPCWSTR pwzMethodName,
91                                             LPCWSTR pwzArgument,
92                                             DWORD   *pReturnValue);
```

```cpp
381     // No point going further if the runtime is not running...
382     if (!IsRuntimeActive())
383     {
384         return HOST_E_CLRNOTAVAILABLE;
385     }
386
387     if(! (pwzAssemblyPath && pwzTypeName && pwzMethodName) )
388         return E_POINTER;
...
407     EX_TRY
408     {
409         Assembly *pAssembly = AssemblySpec::LoadAssembly(pwzAssemblyPath);
410
411         SString szTypeName(pwzTypeName);
412         const char* szTypeNameUTF8 = szTypeName.GetUTF8();
413         MethodTable *pMT = ClassLoader::LoadTypeByNameThrowing(pAssembly,
414                                                             NULL,
415                                                             szTypeNameUTF8).AsMethodTable();
416
417         SString szMethodName(pwzMethodName);
418         const char* szMethodNameUTF8 = szMethodName.GetUTF8();
419         MethodDesc *pMethodMD = MemberLoader::FindMethod(pMT, szMethodNameUTF8, &gsig_SM_Str_RetInt);
420
421         if (!pMethodMD)
422         {
423             hr = COR_E_MISSINGMETHOD;
424         }
425         else
426         {
427             GCX_COOP();
428
429             UnmanagedCallersOnlyCaller executeInDefaultAppDomain(METHOD__ENVIRONMENT__EXECUTE_IN_DEFAULT_APP_DOMAIN);
430             pMethodMD->EnsureActive();
431             PCODE entryPoint;
432             {
433                 GCX_PREEMP();
434                 entryPoint = pMethodMD->GetSingleCallableAddrOfCode();
435             }
436
437             INT32 retval = executeInDefaultAppDomain.InvokeThrowing_Ret<INT32>(
438                 static_cast<INT_PTR>(entryPoint),
439                 pwzArgument);
440
441             if (pReturnValue)
442             {
443                 *pReturnValue = retval;
444             }
445         }
446     }
447     EX_CATCH_HRESULT(hr);
```

逐段说明：

1. L382-L385：运行时未激活→`HOST_E_CLRNOTAVAILABLE`。
2. L387-L388：程序集路径、类型名、方法名任一为空→`E_POINTER`。注意 `pwzArgument` 允许为 NULL，且它只有一个字符串参数，不支持多参数或`string[]`传给目标方法。
3. L392-L400：与 ExecuteAssembly 相同的线程附着逻辑（`GetThreadNULLOk`→`SetupThreadNoThrow`）。
4. L407、L447：整个加载-查找-调用包在 `EX_TRY ... EX_CATCH_HRESULT(hr)` 内。失败现象：加载失败（路径不存在、BadImageFormat 等）与查找阶段抛出的托管异常都转成 HRESULT 返回；具体码取决于异常类型，本文未逐一验证。
5. L409：同 A 节第 4 点，`AssemblySpec::LoadAssembly(pwzAssemblyPath)` 的上下文规则未在本归档核实。
6. L411-L415：类型名转 UTF-8 后经 `ClassLoader::LoadTypeByNameThrowing` 在已加载程序集内解析为 `MethodTable`。类型找不到时的失败由该 Throwing 函数抛异常，被 L447 转成 HRESULT。
7. L419：`MemberLoader::FindMethod(pMT, name, &gsig_SM_Str_RetInt)` 按签名匹配查找方法：签名符号 `gsig_SM_Str_RetInt` 由名称与用法可读为“静态方法、单 string 参数、返回 int”。因此目标只能是 `public static int Method(string)` 形态；签名不符时按“找不到”处理，L421-L424 返回 `COR_E_MISSINGMETHOD`。这是与 ExecuteInDefaultAppDomain 文档一致的调用约定，也是常见失败点。
8. L427-L435：`GCX_COOP()` 下做 `EnsureActive()`（JIT 编译/激活方法）与构造 `UnmanagedCallersOnlyCaller`；`GetSingleCallableAddrOfCode()` 在 `GCX_PREEMP()` 内取可直接调用的入口地址。两段 GC 模式切换说明入口地址的获取要求抢占模式，而调用器对象在协作模式下创建。
9. L437-L439：经 `Environment.ExecuteInDefaultAppDomain` 的托管辅助入口（`METHOD__ENVIRONMENT__EXECUTE_IN_DEFAULT_APP_DOMAIN`）调用取得的 PCODE，传入 `pwzArgument`。返回值是目标方法 int 转成的 `INT32`；目标方法抛异常时 `InvokeThrowing_Ret` 以托管异常形式抛出，由 L447 转 HRESULT。
10. L441-L444：`pReturnValue` 可为 NULL，只有非空才写回。与 ExecuteAssembly 不同，这里没有 `Corhost_Swallow_Uncaught_Exceptions` 开关分支。

## C. ExecuteInAppDomain 与 CreateDelegate：只支持默认域（参照）

- [corhost.cpp:464-506](../上游原文/dotnet-runtime/corhost.cpp#L464-L506)：`ExecuteInAppDomain` 校验 `IsRuntimeActive`、`pCallback != NULL`、`dwAppDomainId == DefaultADID`，之后在抢占模式下调 `ExecuteInAppDomainHelper(pCallback, cookie)`；辅助函数 L456-L462 只做 `return pCallback(cookie);`。所以即使走回调入口，该实现也在默认域中运行回调。
- `CreateDelegate`（corhost.cpp L665 起）：对 `appDomainID != DefaultADID` 同样返回 `HOST_E_INVALIDOPERATION`，即在托管方法指针创建上也未实现自定义域。
- 与 `ICorRuntimeHost`（mscoree.idl 中的旧接口，提供 `CreateDomain`/`CreateInstance` 等）的跨域对象创建能力区分：上述限制仅针对 `CorHost2` 这几个 ICLRRuntimeHost/4 方法，不代表整个 CLR Hosting API 都不能在非默认域创建实例。

## D. 与现代 CoreCLR hosting 的对照（hostfxr.h / coreclr_delegates.h）

| 关注点 | .NET Framework CorHost2（本节） | .NET Core hostfxr（[hostfxr.h](../上游原文/dotnet-runtime/hostfxr.h)） |
|---|---|---|
| 调用托管静态方法 | `ExecuteInDefaultAppDomain` 固定签名 `static int M(string)`，按字符串名查找 | `load_assembly_and_get_function_pointer_fn`（coreclr_delegates.h L39-L47）传程序集路径、类型名、方法名、委托类型名；委托类型为空时默认 `ComponentEntryPoint(IntPtr args, int sizeBytes)`（netcore-hosting.md L76-L82） |
| 入口参数 | 单个字符串 `pwzArgument` | 原始指针 + 字节数，或无参（`UNMANAGEDCALLERSONLY_METHOD = (const char_t*)-1` 时可直接函数指针，L27） |
| 绑定解析 | 隐式默认上下文（`AssemblySpec::LoadAssembly`） | 通过 `coreclr_load_context{size, identifier}`（L32-L36）指定绑定规则，`CORECLR_LOAD_CONTEXT_ISOLATED`（L29）走隔离 |
| 从字节加载 | 无对应 ICLRRuntimeHost4 方法（字节数组加载走托管层 `Assembly.Load(byte[])`） | `hdt_load_assembly_bytes` / `load_assembly_bytes_fn`（L67-L73） |
| 取托管委托 | `CreateDelegate`（仅默认域） | `get_function_pointer_fn`（L52-L60）对已加载程序集/方法取函数指针 |
| 运行时委派可用性 | 接口方法直接调用 | `hostfxr_get_runtime_delegate`（hostfxr.h L280-L283）：用 runtimeconfig 初始化时全部支持，dotnet_command_line 初始化时只支持 `hdt_load_assembly_and_get_function_pointer` 与 `hdt_get_function_pointer`（L274-L278 注释） |

## 出处

dotnet/runtime 提交 `e5b08ac13dd7eb3331d60c3d603547980f4ab67d`，MIT，`上游原文/dotnet-runtime/LICENSE.TXT`，取得日期 2026-12-20。原文片段未改写；补写注释按项目 MIT 许可发布。