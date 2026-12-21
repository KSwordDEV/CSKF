# 拆解注释：Add-Type 的 Roslyn 编译、缓存与内存加载

范围：PowerShell/PowerShell 提交 `6460b241f9291c850a0df92000b3544191739748` 的 [AddType.cs](../上游原文/powershell/AddType.cs)（`src/Microsoft.PowerShell.Commands.Utility/commands/utility/AddType.cs`）。引用片段保留原行号；注释为本人补写。未运行 PowerShell。

## A. 命令声明与参数集（L61-L79、L285、L321-L409）

```csharp
61  ///
62  /// Adds a new type to the Application Domain. This version is based on CodeAnalysis (Roslyn).
63  ///
...
65  [Cmdlet(VerbsCommon.Add, "Type", DefaultParameterSetName = FromSourceParameterSetName)]
...
74  [ValidateTrustedData]
75  public string TypeDefinition { get; set; }
```

- L62 注释明确该实现基于 Roslyn（CodeAnalysis），即 `Add-Type -TypeDefinition` 的 C# 源是在当前 PowerShell 进程内编译的，而不是调用 `csc.exe` 子进程。
- L74-L75：`TypeDefinition` 带 `[ValidateTrustedData]` 特性；该特性是 PowerShell 参数绑定层的检查标记，具体检查内容在未保存文件中，本归档不推断其是否校验类型名/代码内容。
- 参数要点（按行号）：
  - L285：`Language` 参数默认值为 `CSharp`；
  - L321 起 `OutputAssembly`：解析路径，若既不是文件系统路径（如注册表提供程序路径）、或解析出多个路径、或含通配符，则抛错误 `INVALID_OUTPUT_ASSEMBLY`；无法解析且无通配符时用 `GetUnresolvedProviderPathFromPSPath` 生成目标路径；
  - L403：`OutputType` 默认 `Library`（`OutputAssemblyType.Library`），决定 `CompilationOptions.OutputKind`；
  - L409：`PassThru` 开关，决定编译后是否输出 `Type` 对象；
  - L660：`private bool InMemory { get { return string.IsNullOrEmpty(_outputAssembly); } }`——不指定 `-OutputAssembly` 就是内存模式。

## B. 引用程序集收集（L700-L754）

- L700-L716 `InitDefaultRefAssemblies`：枚举 `s_netcoreAppRefFolder` 下的 `*.dll`，每个 `MetadataReference.CreateFromFile` 后加入引用集合，并额外加入 `typeof(PSObject).Assembly.Location`（System.Management.Automation）。该目录取自运行时目录下的 ref 子目录（`s_netcoreAppRefFolder` 的赋值行未在本文引用；它指向随 PowerShell 分发的引用程序集目录）。
- L726-L734：跳过 `System.Private.CoreLib.ni.dll`、`System.Private.Uri.dll` 等运行时实现程序集及同名 ref 程序集，避免引用重复/冲突——这是编译时程序集集合必须与运行时集合区分的一个具体例子。
- L739-L754：`InitAutoIncludedRefAssemblies` 只固定加入两个引用：`typeof(object)` 与 `typeof(SecureString)`。`GetReferenceAssemblyPathBasedOnType(type)` 先找已加载该类型的程序集（`ClrFacade.GetAssemblies(type.FullName).First()`），取其中的程序集文件名，再拼到 `s_netcoreAppRefFolder` 下，得到引用程序集路径。

## C. 编译参数与源码入口（L994-L1097）

```csharp
1007            compilationOptions = compilationOptions.WithOutputKind(OutputAssemblyTypeToOutputKind(OutputType));
1016            if (!IgnoreWarnings)
1017            {
1018                compilationOptions = ((CSharpCompilationOptions)compilationOptions).WithGeneralDiagnosticOption(defaultDiagnosticOption);
1019            }
...
1053            if (!string.IsNullOrEmpty(_outputAssembly) && !PassThru.IsPresent)
1054            {
1055                CompileToAssembly(syntaxTrees, compilationOptions, emitOptions);
1056            }
1057            else
1058            {
1059                // if the source code was already compiled and loaded and not changed
1060                // we get the assembly from the cache.
1061                if (IsSourceCodeUpdated(syntaxTrees, out Assembly assembly))
1062                {
1063                    CompileToAssembly(syntaxTrees, compilationOptions, emitOptions);
1064                }
1065                else
1066                {
1067                    WriteVerbose(AddTypeStrings.AlreadyCompiledandLoaded);
...
1071                    WriteTypes(assembly);
...
```

（代码块只摘录与流程相关的行；省略号处为未摘录的语句，以原文件为准。）
流程注释：

1. `CompilerOptions` 参数非空时用 `ParseCompilerOption` 解析；否则默认 `CSharpParseOptions.Default.WithLanguageVersion(LanguageVersion.Latest)` 加 `GetDefaultCompilationOptions()`。默认 `LanguageVersion.Latest` 意味着编译语言版本跟随当前 PowerShell 所带的 Roslyn，不固定为某 C# 版本。
2. L1007：`OutputType` 映射到 `OutputKind`（默认 Library → DLL）；`-OutputType ConsoleApplication` 等会产生可执行入口，用于后续直接 Native 执行示例时的前提差异。
3. L1016-L1019：未指定 `-IgnoreWarnings` 时，把 `-CompilerOptions` 中的通用诊断选项（`-warnaserror` 等）写入 `CSharpCompilationOptions`；警告被提升为错误时会走后面的错误处理，构造失败。
4. L1024-L1051：按参数集取源码——`-Path` 读每个文件；`-MemberDefinition` 经 `GenerateTypeSource` 包装成类型源码；`-TypeDefinition` 直接用字符串；统一 `SourceCodeText.ParseSourceText` 得到 `SyntaxTree` 列表（编码/文件读取错误在这一步抛出，被 cmdlet 记录为错误）。
5. L1053-L1056 快捷分支：指定了 `-OutputAssembly` 且未指定 `-PassThru`，不等缓存直接 `CompileToAssembly`，不输出类型对象。这是“只生成文件、不执行”的路径。
6. 其余情况先过 `IsSourceCodeUpdated`（结合源码哈希与 `s_sourceAssemblyCache` 判断同源码是否已编译加载）：返回 false（未更新）时不重复编译，写 Verbose 消息 `AlreadyCompiledandLoaded`；若 `PassThru` 为真则调用 `WriteTypes(assembly)` 输出缓存程序集中的类型。

## D. CompileToAssembly（L1077-L1097）

- 先 `GetPortableExecutableReferences()` 汇总引用；`Language` 为 CSharp 时 `CSharpCompilation.Create(PathType.GetRandomFileName(), syntaxTrees: syntaxTrees, references: references, options: (CSharpCompilationOptions)compilationOptions)`：程序集名取随机文件名，内存模式下名字只影响程序集标识；`default` 分支 `throw PSTraceSource.NewNotSupportedException()`（本版本 Add-Type 只实现 C#）。
- 之后 `DoEmitAndLoadAssembly(compilation, emitOptions)`；编译错误的具体表现由 L1225 起 `HandleCompilerErrors` 处理（长度大于 0 时遍历诊断，注释说明会忽略 Roslyn 默认命令行解析器的 CS1562/CS2008 类诊断），本文不逐码列举。

## E. 内存模式 vs 文件模式的实际加载（L1175-L1223）

```csharp
1181            if (InMemory)
1182            {
1183                using (var ms = new MemoryStream())
1184                {
1185                    emitResult = compilation.Emit(peStream: ms, options: emitOptions);
1186
1187                    HandleCompilerErrors(emitResult.Diagnostics);
1188
1189                    if (emitResult.Success)
1190                    {
1191                        ms.Seek(0, SeekOrigin.Begin);
1192                        Assembly assembly = AssemblyLoadContext.Default.LoadFromStream(ms);
1193
1194                        CacheNewTypes(newTypes);
1195                        CacheAssembly(assembly);
1196
1197                        if (PassThru)
1198                        {
1199                            WriteTypes(assembly);
1200                        }
1201                    }
1202                }
1203            }
1204            else
1205            {
1206                using (var fs = new FileStream(_outputAssembly, FileMode.CreateNew, FileAccess.ReadWrite, FileShare.None))
1207                {
1208                    emitResult = compilation.Emit(peStream: fs, options: emitOptions);
1209                }
1210
1211                HandleCompilerErrors(emitResult.Diagnostics);
1212
1213                if (emitResult.Success && PassThru)
1214                {
1215                    Assembly assembly = Assembly.LoadFrom(_outputAssembly);
1216
1217                    CacheNewTypes(newTypes);
1218                    CacheAssembly(assembly);
1219
1220                    WriteTypes(assembly);
1221                }
1222            }
1223        }
```

逐段注释：

1. L1179：`CheckDuplicateTypes` 先检查本次编译出的类型是否与已有类型重名；重名时抛出/记录错误（后续 `HandleCompilerErrors` 之外的独立检查），避免同名类型在默认 ALC 内冲突。
2. L1183-L1185：内存模式先 `Emit` 到 `MemoryStream`。`EmitOptions` 的来源（调试符号/优化设置）在 `CompileToAssembly` 外构造，未在本文展开。
3. L1187：即使有诊断也先调用 `HandleCompilerErrors`；若 `emitResult.Success` 为假（存在编译错误），函数已在该调用中抛错/记录错误，不会到达 L1189。
4. L1191-L1192：`Seek(0, Begin)` 后调用 `AssemblyLoadContext.Default.LoadFromStream(ms)`——这是与 [AssemblyLoadContext 注释](AssemblyLoadContext-字节流加载与卸载检查注释.md) 直接接上的点：`Add-Type` 策略性地把程序集加载进**默认** ALC（由于 `Default` 不可卸载，编译出的类型在进程生命周期内一直存在），依赖按默认上下文解析。`LoadFromStream` 从流读到字节后走 QCall `AssemblyNative_LoadFromStream`，最终由 CLR 做 PE/元数据校验，失败抛 `BadImageFormatException`。
5. L1194-L1195：`CacheNewTypes`/`CacheAssembly` 更新静态缓存（`s_sourceTypesCache`、`s_sourceAssemblyCache`，L1162-L1173），供同一会话后续 `Add-Type` 判重与 `PassThru` 输出；这也是宿主内可观测的持久状态。
6. L1197-L1200：`PassThru` 时输出新类型对象（不指定 `-PassThru` 时仅完成编译和加载，无输出）。
7. L1206：文件模式 `FileMode.CreateNew`——目标文件已存在时抛 `IOException`（“文件已存在”类错误），不会覆盖；`FileShare.None` 在 `using` 块结束后释放句柄。
8. L1211-L1215：文件模式下即使编译成功，也只在 `Success && PassThru` 时用 `Assembly.LoadFrom(_outputAssembly)` 把刚写出的文件加载进程；`-OutputAssembly` 不带 `-PassThru` 时（配合 C 节 L1053 快捷分支或本分支）不加载。这是“生成文件”与“加载执行”在 Add-Type 中可分离的一个具体开关组合。
9. L1217-L1220：与内存模式相同的缓存与类型输出。文件未指定 `OutputAssembly` 的程序集名在文件模式下由 CLR 从程序集清单/文件名确定，与内存模式随机名的差异仅影响标识。

## F. 与检测的接点（仅推理，未实测）

- AMSI 与 `Add-Type` 的关系未在本归档核实：`-TypeDefinition` 的源码字符串是否经 PowerShell 的 AMSI 扫描流程、是否作为脚本块内容送检，取决于 PowerShell 版本与宿主策略。检测映射中将其列为待验证盲区，不当作已确认的覆盖点。
- 预期（未实测）：内存模式下没有磁盘写事件，但运行时会出现程序集加载、模块加载（ETW `Microsoft-Windows-DotNETRuntime` Loader 关键字）与 JIT 编译事件；文件模式下另有 `FileMode.CreateNew` 创建的目标 DLL 及随后的 `LoadFrom`。

## 出处

PowerShell/PowerShell 提交 `6460b241f9291c850a0df92000b3544191739748`，MIT，`上游原文/powershell/LICENSE.txt`，取得日期 2026-12-20。原文片段未改写；补写注释按项目 MIT 许可发布。