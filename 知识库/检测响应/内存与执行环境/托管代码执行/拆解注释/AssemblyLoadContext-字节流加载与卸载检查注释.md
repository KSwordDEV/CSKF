# 拆解注释：AssemblyLoadContext 的字节流加载、独立 ALC 与卸载检查

范围：dotnet/runtime 提交 `e5b08ac13dd7eb3331d60c3d603547980f4ab67d` 的
- [AssemblyLoadContext.cs](../上游原文/dotnet-runtime/AssemblyLoadContext.cs)
- [AssemblyLoadContext.CoreCLR.cs](../上游原文/dotnet-runtime/AssemblyLoadContext.CoreCLR.cs)
- [Assembly.cs](../上游原文/dotnet-runtime/Assembly.cs)

下文引用的是原文片段（保留原行号），注释为本人补写，不属于上游源码。未运行任何代码。

## A. 构造函数如何把托管对象交给运行时（AssemblyLoadContext.cs L81-L110）

```csharp
81  private protected AssemblyLoadContext(bool representsTPALoadContext, bool isCollectible, string? name)
82  {
83      // Initialize the VM side of AssemblyLoadContext if not already done.
84      _isCollectible = isCollectible;
85
86      _name = name;
87
88      // The _unloadLock needs to be assigned after the IsCollectible to ensure proper behavior of the finalizer
89      // even in case the following allocation fails or the thread is aborted between these two lines.
90      _unloadLock = new object();
91
92      if (!isCollectible)
93      {
94          // For non collectible AssemblyLoadContext, the finalizer should never be called and thus the AssemblyLoadContext should not
95          // be on the finalizer queue.
96          GC.SuppressFinalize(this);
97      }
98
99      // If this is a collectible ALC, we are creating a weak handle tracking resurrection otherwise we use a strong handle
100     var thisHandle = GCHandle.Alloc(this, IsCollectible ? GCHandleType.WeakTrackResurrection : GCHandleType.Normal);
101     var thisHandlePtr = GCHandle.ToIntPtr(thisHandle);
102     _nativeAssemblyLoadContext = InitializeAssemblyLoadContext(thisHandlePtr, representsTPALoadContext, isCollectible);
103
104     // Add this instance to the list of alive ALC
105     Dictionary<long, WeakReference<AssemblyLoadContext>> allContexts = AllContexts;
106     lock (allContexts)
107     {
108         _id = s_nextId++;
109         allContexts.Add(_id, new WeakReference<AssemblyLoadContext>(this, true));
110     }
111 }
```

逐行注释：

- L84-L90：先写 `_isCollectible`，再建 `_unloadLock`。L88-L89 的注释解释了顺序原因：终结器可能在任何时刻运行并用到 `_unloadLock`，先设 `IsCollectible` 再建锁，能让构造被中断时的终结器看到一致的“是否可收集”状态，终结器里再以 `_unloadLock != null` 判断构造是否完成（见 L115-L123）。
- L92-L97：`isCollectible == false` 时 `GC.SuppressFinalize(this)`。分支条件：任何用默认构造函数、`AssemblyLoadContext(name)`（默认 `isCollectible=false`）创建的对象，以及内部的 `DefaultAssemblyLoadContext` 与 `IndividualAssemblyLoadContext`，都走这里。
- L100：弱句柄类型取决于 `IsCollectible`。可收集时用 `WeakTrackResurrection`，运行时在终结器执行后的复活窗口仍能拿到托管对象；不可收集时用 `Normal` 强句柄，对象不会被回收。失败条件：`GCHandle.Alloc` 可能因内存不足抛 `OutOfMemoryException`，此句之前已赋值 `_unloadLock`，终结器仍能安全处理。
- L101-L102：句柄转 IntPtr 后调用 QCall `InitializeAssemblyLoadContext`（定义在 CoreCLR.cs L14-L16，入口名 `AssemblyNative_InitializeAssemblyLoadContext`），返回值存 `_nativeAssemblyLoadContext`，后续所有加载 QCall 都以它为第一个参数。若 native 调用抛异常，对象尚未登记到 L105 的表，但终结器仍会按 `_isCollectible` 走 `InitiateUnload()`；该路径未在本机验证。
- L105-L110：登记到静态 `AllContexts` 字典，键为自增 `_id`，值为弱引用（`trackResurrection: true`）。这解释了为什么不可收集 ALC 不会被回收（强 GCHandle），而可收集 ALC 的托管壳可以被回收并由终结器/Unload 推进卸载。

## B. 从流加载：LoadFromStream 的输入处理（AssemblyLoadContext.cs L395-L454）

```csharp
401 public Assembly LoadFromStream(Stream assembly, Stream? assemblySymbols)
402 {
403     ArgumentNullException.ThrowIfNull(assembly);
404
405     ReadOnlySpan<byte> spanAssembly = ReadAllBytes(assembly);
406     if (spanAssembly.IsEmpty)
407     {
408         throw new BadImageFormatException(SR.BadImageFormat_EmptyAssembly);
409     }
...
425     static ReadOnlySpan<byte> ReadAllBytes(Stream stream)
426     {
427         if (stream.GetType() == typeof(MemoryStream) && ((MemoryStream)stream).TryGetBuffer(out ArraySegment<byte> memoryStreamBuffer))
428         {
429             int position = (int)stream.Position;
430             // Simulate that we read the stream to its end.
431             stream.Seek(0, SeekOrigin.End);
432             return memoryStreamBuffer.AsSpan(position);
433         }
434
435         long length = stream.Length - stream.Position;
436
437         if (length == 0)
438         {
439             return ReadOnlySpan<byte>.Empty;
440         }
441
442         if (((ulong)length) > (ulong)Array.MaxLength)
443         {
444             throw new BadImageFormatException(SR.BadImageFormat_BadILFormat);
445         }
446
447         byte[] bytes = GC.AllocateUninitializedArray<byte>((int)length);
448
449         // Copy the stream to the byte array
450         stream.ReadExactly(bytes);
451
452         return bytes;
453     }
```

（行号沿用原文件；省略号处为原文注释，不属于代码。）

函数调用链与注释：

1. L403：`assembly` 为 null 抛 `ArgumentNullException`。
2. L405 → `ReadAllBytes`：
   - L427：只有精确类型为 `MemoryStream`（不是子类）且 `TryGetBuffer` 成功（公开可见缓冲）时走零拷贝。位置参数 `position` 用 `(int)` 截断，`.NET MemoryStream` 长度上限为 int 范围，因此该转换在可达分支内不会溢出；随后把流的 Position 移到末尾，返回从原位置到缓冲区末尾的切片。调用方位置推进的副作用：流被读尽。
   - L435：其他流按 `Length - Position` 计算剩余长度。对不支持 `Length` 的流（例如网络流）`Length` 会抛 `NotSupportedException`，此代码未捕获——这是从该入口加载网络流时的具体失败条件。
   - L437-L439：长度 0 返回空 span，交给 L406-L409 抛 `BadImageFormatException`。
   - L442-L445：剩余长度超过 `Array.MaxLength`（约 21.4 亿字节）抛 `BadImageFormatException(BadImageFormat_BadILFormat)`，而不是 `OutOfMemoryException`；这是有意的输入上限。
   - L447-L450：分配未初始化数组后 `ReadExactly`。流提前结束时 `ReadExactly` 抛 `EndOfStreamException`，不会把截断数据交给 native 加载器。
3. L411-L422（原文件）：若提供符号流，同样 `ReadAllBytes`；随后 `lock (_unloadLock)` 内 `VerifyIsAlive()`，最后 `InternalLoad(spanAssembly, spanSymbols)`。

native 落点（[CoreCLR.cs L81-L93](../上游原文/dotnet-runtime/AssemblyLoadContext.CoreCLR.cs#L81-L93)）：

```csharp
81  internal unsafe Assembly InternalLoad(ReadOnlySpan<byte> assemblyRawBytes, ReadOnlySpan<byte> symbolsRawBytes)
82  {
...
85      fixed (byte* ptrAssemblyArray = assemblyRawBytes)
86      fixed (byte* ptrSymbolsArray = symbolsRawBytes)
87      {
88          RuntimeAssembly? loadedAssembly = null;
89          LoadFromStream(_nativeAssemblyLoadContext, ptrAssemblyArray, assemblyRawBytes.Length,
90              ptrSymbolsArray, symbolsRawBytes.Length, ObjectHandleOnStack.Create(ref loadedAssembly));
91          return loadedAssembly!;
92      }
93  }
```

- L85-L86：`fixed` 固定两个 span 的底层数组，保证 QCall 执行期间 GC 不移动它们。
- L89-L90：把本 ALC 的 native 指针、两个指针及长度交给 QCall `AssemblyNative_LoadFromStream`；最后一个参数是放置返回 `Assembly` 的 `ObjectHandleOnStack`，QCall 返回后由它取出对象。返回 null 时的异常由 native 侧抛出，托管侧仅 `!` 断言，未在本归档验证具体异常类型字符串。

## C. Assembly.Load(byte[])：独立 ALC 的创建（Assembly.cs L250-L269）

```csharp
250         [RequiresUnreferencedCode("Types and members the loaded assembly depends on might be removed")]
251         public static Assembly Load(byte[] rawAssembly) => Load(rawAssembly, rawSymbolStore: null);
252
253         // Loads the assembly with a COFF based IMAGE containing
254         // an emitted assembly. The assembly is loaded into a fully isolated ALC with resolution fully deferred to the AssemblyLoadContext.Default.
255         // The second parameter is the raw bytes representing the symbol store that matches the assembly.
256         [RequiresUnreferencedCode("Types and members the loaded assembly depends on might be removed")]
257         public static Assembly Load(byte[] rawAssembly, byte[]? rawSymbolStore)
258         {
259             ArgumentNullException.ThrowIfNull(rawAssembly);
260
261             if (rawAssembly.Length == 0)
262                 throw new BadImageFormatException(SR.BadImageFormat_EmptyAssembly);
263
264             SerializationInfo.ThrowIfDeserializationInProgress("AllowAssembliesFromByteArrays",
265                 ref s_cachedSerializationSwitch);
266
267             AssemblyLoadContext alc = new IndividualAssemblyLoadContext("Assembly.Load(byte[], ...)");
268             return alc.InternalLoad(rawAssembly, rawSymbolStore);
269         }
```

注释：

- L251：单参重载只把符号转为 null，最终仍走 L257。
- L253-L255：上游注释给出两条设计结论：加载目标是“完全隔离的 ALC”；依赖解析“完全延迟到 `AssemblyLoadContext.Default`”。后者意味着字节数组里的程序集无法靠自身所在 ALC 自动找到同目录依赖，除非该依赖已在 Default 或 ALC 事件/虚方法显式返回。
- L259-L262：null 与空数组两种输入在这里就被拒绝。
- L264-L265：`SerializationInfo.ThrowIfDeserializationInProgress` 的开关名 `AllowAssembliesFromByteArrays` 表明它服务于反序列化期间的程序集加载策略；本归档未追踪 `s_cachedSerializationSwitch` 的读取逻辑，故只说明这是一个开关检查点，不推断其默认值。
- L267：每次新建 `IndividualAssemblyLoadContext`，其构造链为 `base(false, false, "Assembly.Load(byte[], ...)")`：`isCollectible=false` → 强 GCHandle、取消终结、无法 `Unload()`。方法返回后没有保存 ALC 引用，但强句柄与 `s_allContexts` 弱引用表持有它。
- L268：与 `ALC.LoadFromStream` 共用同一个 `InternalLoad(byte[])` 重载？注意此处的 `InternalLoad` 是 `AssemblyLoadContext` 上的另一内部重载，不是 CoreCLR.cs L81 的 span 版本；两者最终都到 `AssemblyNative_LoadFromStream` 这一 QCall 入口（依据 CoreCLR.cs 中仅有该 QCall）。本目录未保存 `Assembly.cs` 所调用重载的定义，调用关系以源码调用点与 QCall 命名为据。

## D. 卸载与存活检查（AssemblyLoadContext.cs L479-L488、L511-L517）

```csharp
479 public void Unload()
480 {
481     if (!IsCollectible)
482     {
483         throw new InvalidOperationException(SR.AssemblyLoadContext_Unload_CannotUnloadIfNotCollectible);
484     }
485
486     GC.SuppressFinalize(this);
487     InitiateUnload();
488 }
...
511 private void VerifyIsAlive()
512 {
513     if (_state != InternalState.Alive)
514     {
515         throw new InvalidOperationException(SR.AssemblyLoadContext_Verify_NotUnloading);
516     }
517 }
```

- L481-L484：失败分支：非可收集 ALC 调 `Unload()` 抛 `InvalidOperationException`。这覆盖 `Default` 与 `Assembly.Load(byte[])` 的内部 ALC。
- L486：抑制终结器，避免显式卸载后再由终结器重复发起；之后的卸载流程由 `InitiateUnload()` 与 native 侧完成。
- L511-L517：加载类 API（`LoadFromAssemblyPath` L365、`LoadFromNativeImagePath` L388、`LoadFromStream` L420）在 `lock (_unloadLock)` 内调用它。失败条件：对已进入 Unloading 状态的 ALC 发起新加载会抛 `InvalidOperationException`。此处只检查加载入口；对已加载类型的反射调用由运行时在访问时检查卸载状态，不在本文件内。

## E. 预设 ALC 与上下文反射（L565-L589、L930-L958）

```csharp
944 internal sealed class DefaultAssemblyLoadContext : AssemblyLoadContext
945 {
946     internal static readonly AssemblyLoadContext s_loadContext = new DefaultAssemblyLoadContext();
947
948     internal DefaultAssemblyLoadContext() : base(true, false, "Default")
949     {
950     }
951 }
952
953 internal sealed class IndividualAssemblyLoadContext : AssemblyLoadContext
954 {
955     internal IndividualAssemblyLoadContext(string name) : base(false, false, name)
956     {
957     }
958 }
```

- L948：Default 的第一个参数 `representsTPALoadContext = true`，告诉 native 侧这是信任平台程序集（TPA）列表对应的默认上下文；其余自定义 ALC 走公开构造时该参数为 false（L69-L79）。
- L955：`isCollectible = false`，所以 `Assembly.Load(byte[])` 与 `Assembly.LoadFrom` 类路径产生的独立 ALC 都不可卸载。
- `EnterContextualReflection()`（L565-L568）与静态版（L580-L589）：静态版在参数不为 null 时用 `GetLoadContext(activating)` 反查程序集所属 ALC，若程序集不是运行时程序集则抛 `ArgumentException(Arg_MustBeRuntimeAssembly)`；随后返回一个 `ContextualReflectionScope`，其 `Dispose` 恢复先前的 `CurrentContextualReflectionContext`（AsyncLocal，L519-L545）。该机制只影响注释列出的上下文敏感反射 API，不影响 `LoadFromStream` 这类显式指定 ALC 的调用。

## 出处

dotnet/runtime 提交 `e5b08ac13dd7eb3331d60c3d603547980f4ab67d`，MIT，`上游原文/dotnet-runtime/LICENSE.TXT`，取得日期 2026-12-20。原文未改写；本注释以项目 MIT 许可发布。
