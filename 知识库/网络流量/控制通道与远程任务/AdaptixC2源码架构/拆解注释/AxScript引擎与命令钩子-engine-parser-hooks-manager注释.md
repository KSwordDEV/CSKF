# AxScript 引擎、命令解析与钩子分发逐段注释（engine / manager / registry / parser / hooks / ts_axscript）

AdaptixC2 把操作员在控制台输入的命令字符串变成 Beacon 二进制任务包，中间隔着一层服务端 JavaScript（AxScript，基于纯 Go 的 `goja` ECMAScript 引擎，无需外部 Node 运行时）脚本层。插件在 `ax_config.axs` 里用 `ax.create_command` 声明命令名、参数与说明，再按需挂 `setPreHook` / `setPostHook` / `setHandler`。操作员敲下 `shell whoami` 时，真正进入任务队列的却是被 preHook 改写后的 `ps run -o C:\Windows\System32\cmd.exe /c whoami`。

本篇把这条“命令行解析 → 沙箱文件参数读取 → 钩子分发 → 插件 `CreateCommand` 打包入队”的链路逐段对齐。所有分析均为静态阅读，未运行服务端或执行脚本。

一个前置约定：`manager.go` 中的 `ResolveAndExecutePreHook`（427–452）是供其它调用方使用的备用封装；**管理端 REST 执行命令真正走的主入口是 `ts_axscript.go` 的 `TsAxScriptParseAndExecute`**（`POST /endpoint/agent/command/execute` 链路进入），两者对 postHook/handler 的注册逻辑相似但细节不同，正文会分别标明。

## 原文件与行范围

| 上游原文件（仓库相对路径） | 固定提交 | 本篇引用行范围 | 库内原文 |
| --- | --- | --- | --- |
| `AdaptixServer/core/axscript/engine.go` | `e99535c9ef4642190f7ea125c2983d1611f1a3f3` | 26-116、144-169、218-232 | [原文](../上游原文/AdaptixC2/AdaptixServer/core/axscript/engine.go) |
| `AdaptixServer/core/axscript/manager.go` | `e99535c9ef4642190f7ea125c2983d1611f1a3f3` | 102-154、427-501、509-643、706-712 | [原文](../上游原文/AdaptixC2/AdaptixServer/core/axscript/manager.go) |
| `AdaptixServer/core/axscript/registry.go` | `e99535c9ef4642190f7ea125c2983d1611f1a3f3` | 99-123 | [原文](../上游原文/AdaptixC2/AdaptixServer/core/axscript/registry.go) |
| `AdaptixServer/core/axscript/parser.go` | `e99535c9ef4642190f7ea125c2983d1611f1a3f3` | 69-209 | [原文](../上游原文/AdaptixC2/AdaptixServer/core/axscript/parser.go) |
| `AdaptixServer/core/axscript/hooks.go` | `e99535c9ef4642190f7ea125c2983d1611f1a3f3` | 90-124 | [原文](../上游原文/AdaptixC2/AdaptixServer/core/axscript/hooks.go) |
| `AdaptixServer/core/server/ts_axscript.go` | `e99535c9ef4642190f7ea125c2983d1611f1a3f3` | 205-257 | [原文](../上游原文/AdaptixC2/AdaptixServer/core/server/ts_axscript.go) |
| `AdaptixServer/core/server/ts_agent.go` | `e99535c9ef4642190f7ea125c2983d1611f1a3f3` | 131-168 | [原文](../上游原文/AdaptixC2/AdaptixServer/core/server/ts_agent.go) |
| `AdaptixServer/extenders/beacon_agent/ax_config.axs` | `e99535c9ef4642190f7ea125c2983d1611f1a3f3` | 251-275 | [原文](../上游原文/AdaptixC2/AdaptixServer/extenders/beacon_agent/ax_config.axs) |
| `AdaptixServer/extenders/beacon_agent/pl_main.go` | `e99535c9ef4642190f7ea125c2983d1611f1a3f3` | 877-913 | [原文](../上游原文/AdaptixC2/AdaptixServer/extenders/beacon_agent/pl_main.go) |

> 说明：下方代码块为上游原文逐字节摘录（未改动换行、缩进与拼写）；「补写注释」为本库补写的中文解释，与原文分开排布。全部内容仅静态阅读，未编译、未加载、未运行。


## 1. goja 引擎实例与文件路径沙箱（engine.go）

### NewScriptEngine / NewScriptEngineFromPath / Execute / ValidatePath（`AdaptixServer/core/axscript/engine.go` 第 26–116 行）

原文（[库内归档文件](../上游原文/AdaptixC2/AdaptixServer/core/axscript/engine.go)）：

```go
func NewScriptEngine(name string, manager *ScriptManager) *ScriptEngine {
	rt := goja.New()
	rt.SetFieldNameMapper(goja.UncapFieldNameMapper())

	engine := &ScriptEngine{
		runtime:   rt,
		name:      name,
		manager:   manager,
		functions: make(map[string]goja.Callable),
	}

	consoleObj := rt.NewObject()
	consoleObj.Set("log", func(call goja.FunctionCall) goja.Value { return goja.Undefined() })
	consoleObj.Set("warn", func(call goja.FunctionCall) goja.Value { return goja.Undefined() })
	consoleObj.Set("error", func(call goja.FunctionCall) goja.Value { return goja.Undefined() })
	consoleObj.Set("info", func(call goja.FunctionCall) goja.Value { return goja.Undefined() })
	consoleObj.Set("debug", func(call goja.FunctionCall) goja.Value { return goja.Undefined() })
	rt.Set("console", consoleObj)

	return engine
}

func NewScriptEngineFromPath(scriptPath string, manager *ScriptManager) (*ScriptEngine, error) {
	abs, err := filepath.Abs(scriptPath)
	if err != nil {
		return nil, fmt.Errorf("invalid script path: %w", err)
	}

	resolved, err := fsystem.ResolveRealPath(abs)
	if err != nil {
		return nil, fmt.Errorf("cannot resolve script path: %w", err)
	}

	dir := filepath.Dir(resolved)

	engine := NewScriptEngine(resolved, manager)
	engine.scriptPath = resolved
	engine.scriptDir = dir + "/"
	engine.allowedRoots = []string{dir}

	if manager != nil {
		for _, root := range manager.globalAllowedRoots {
			engine.allowedRoots = append(engine.allowedRoots, root)
		}
	}

	return engine, nil
}

func (e *ScriptEngine) Execute(script string) error {
	e.mu.Lock()
	defer e.mu.Unlock()

	_, err := e.runtime.RunString(script)
	if err != nil {
		return fmt.Errorf("script execution error in '%s': %w", e.name, err)
	}
	return nil
}

//////////

// /---
func (e *ScriptEngine) ScriptDir() string {
	return e.scriptDir
}

// /---
func (e *ScriptEngine) ScriptPath() string {
	return e.scriptPath
}

func (e *ScriptEngine) ValidatePath(path string) (string, error) {
	abs, err := filepath.Abs(path)
	if err != nil {
		return "", fmt.Errorf("invalid path: %w", err)
	}

	real, err := fsystem.ResolveRealPath(abs)
	if err != nil {
		return "", fmt.Errorf("cannot resolve path: %w", err)
	}

	for _, root := range e.allowedRoots {
		if strings.HasPrefix(real, root+"/") || real == root {
			return real, nil
		}
	}

	return "", fmt.Errorf("access denied: %s is outside allowed directories", path)
}
```

补写注释：

`NewScriptEngine` 创建独立的 `goja.New()` 运行时，并设置 `UncapFieldNameMapper`（Go 结构体字段首字母转小写暴露给 JS，例如 `TaskData.TaskId` 映射为 `taskId`）。特别注意第 37–43 行：引擎把全局 `console` 对象的 `log`/`warn`/`error`/`info`/`debug` **全部替换成直接返回 `undefined` 的空函数**——在 AxScript 里写 `console.log(...)` 不会向服务端终端打印任何内容，也不会留日志。脚本想输出信息必须使用框架注册的 `ax.*` 控制台接口或 `metadata`/命令消息字段。

`NewScriptEngineFromPath` 计算脚本绝对路径并用 `fsystem.ResolveRealPath` 解析符号链接得到 `resolved`，令 `scriptDir = dir + "/"`（带尾部斜杠），初始 `allowedRoots = [dir]`（脚本所在目录的真实路径），再把 `manager.globalAllowedRoots` 追加进去。

`Execute` 持有 `e.mu` 互斥锁执行 `rt.RunString(script)`（每个脚本文件一个独立引擎实例，所以各脚本文件的全局变量互不污染，只有同文件内共享全局状态）。`ValidatePath`（98–116）是沙箱读写的核心边界：先转绝对路径再 `ResolveRealPath` 解符号链接，然后要求真实路径满足 `strings.HasPrefix(real, root+"/") || real == root` 才算落在允许的 root 内——`root + "/"` 带分隔符避免了 `/opt/allowed_evil` 绕过 `/opt/allowed` 这类前缀陷阱，且解符号链接能防软链接逃逸。不过它**没有调用任何 `filepath.Rel` 或大小写归一化之外的 Windows 盘符特殊处理**，且 `ValidatePath` 只限制文件系统读写根目录，并不等于 JS 运行时的系统命令沙箱（JS 本身通过 goja 跑在 Teamserver 进程里，能调用注册给它的所有 Go 桥接函数）。

### CallCallable 的 e.mu 串行锁与 metadata.nosave 读取（`AdaptixServer/core/axscript/engine.go` 第 160–169 行）

原文（[库内归档文件](../上游原文/AdaptixC2/AdaptixServer/core/axscript/engine.go)）：

```go
func (e *ScriptEngine) CallCallable(fn goja.Callable, args ...goja.Value) (goja.Value, error) {
	e.mu.Lock()
	defer e.mu.Unlock()

	result, err := fn(goja.Undefined(), args...)
	if err != nil {
		return nil, fmt.Errorf("error calling callable in engine '%s': %w", e.name, err)
	}
	return result, nil
}
```

补写注释：

`CallCallable`（160–169，执行 preHook/postHook/handler 都用它）和 `CallFunction`（144–158，按全局函数名调用）都在**调用 JS 函数期间一直持有 `e.mu.Lock()`**，直到 JS 函数返回或抛错才 `defer` 解锁。这保证同一引擎内 JS 回调不会并发交错执行，但也带来一个静态可见的边界条件：goja 的回调是同步阻塞在 Go 调用栈上的，如果某个 preHook 在 JS 里通过 `ax.execute_alias` 改写到一个**同样位于本引擎且也带 preHook** 的目标命令，`ExecuteAliasWithHooks`（见下文 612–617 行）会再次进入同一引擎的 `CallCallable` 申请同一把 `e.mu`——Go 的 `sync.Mutex` 不可重入，这种同引擎嵌套 preHook 路径会自锁死锁（静态代码路径推断，未动态复现）。内置 `shell`→`ps run` 别名之所以安全，是因为目标 `ps` 命令本身没有 preHook。

另外 `GetMetadataNoSave`（218–232）读取脚本全局 `metadata.nosave` 布尔值：`nosave` 为真表示脚本只想执行一次初始化副作用（例如注册临时 hook 或菜单事件），不把自己的引擎对象持久登记进 `ScriptManager` 列表（见下节）。


## 2. 脚本装载与 preHook/文件参数处理（manager.go）

### LoadAxScript：注册桥接函数、执行脚本与 nosave 早退（`AdaptixServer/core/axscript/manager.go` 第 102–154 行）

原文（[库内归档文件](../上游原文/AdaptixC2/AdaptixServer/core/axscript/manager.go)）：

```go
func (sm *ScriptManager) LoadAxScript(scriptPath string) error {
	abs, err := filepath.Abs(scriptPath)
	if err != nil {
		return fmt.Errorf("invalid script path '%s': %w", scriptPath, err)
	}

	_, err = os.Stat(abs)
	if err != nil {
		return fmt.Errorf("script file not found: %s", abs)
	}

	content, err := os.ReadFile(abs)
	if err != nil {
		return fmt.Errorf("failed to read script '%s': %w", abs, err)
	}

	engine, err := NewScriptEngineFromPath(abs, sm)
	if err != nil {
		return fmt.Errorf("failed to create engine for '%s': %w", abs, err)
	}

	registerFormStubs(engine)
	registerMenuStubs(engine)
	registerEventStubs(engine)
	registerAxBridge(engine)

	err = engine.Execute(string(content))
	if err != nil {
		return fmt.Errorf("failed to execute script '%s': %w", abs, err)
	}

	if engine.GetMetadataNoSave() {
		logs.Success("", "Executed axscript '%s' (nosave)", scriptPath)
		return nil
	}

	scriptName := engine.GetMetadataName()
	if scriptName == "" {
		scriptName = filepath.Base(abs)
	}

	sm.mu.Lock()
	sm.axscriptEngines[abs] = engine
	sm.scriptInfos = append(sm.scriptInfos, ScriptInfo{
		Name:       scriptName,
		ScriptType: "axscript",
		Path:       abs,
	})
	sm.mu.Unlock()

	logs.Success("", "Loaded axscript '%s'", scriptPath)
	return nil
}
```

补写注释：

`LoadAxScript` 步骤：绝对路径与存在性检查 → 读全文 → `NewScriptEngineFromPath` 建独立引擎 → 依次调 `registerFormStubs`/`registerMenuStubs`/`registerEventStubs`/`registerAxBridge` 把表单、右键菜单、事件与 `ax.*` 桥接函数挂到 JS 全局 → `engine.Execute(content)` 运行脚本顶层代码（顶层代码里的 `ax.create_command` 等调用在这一刻向注册表写入命令定义与 JS 回调引用）。

第 133–136 行：如果脚本声明了 `metadata.nosave = true`，执行完直接 `return nil`——`sm.axscriptEngines` 和 `sm.scriptInfos` 里**都不登记**它（引擎对象靠脚本内注册的回调闭包继续存活）。正常保存时（143–150）在锁内写 `sm.axscriptEngines[abs] = engine` 并向 `sm.scriptInfos` **追加** `ScriptInfo`：如果同一个 `abs` 路径重复加载，`axscriptEngines` map 会被新引擎覆盖，但 `scriptInfos` slice 会多出一条同名同路径记录（重复加载侧的小瑕疵）。

### ResolveAndExecutePreHook 备用封装与 executePreHook/resolveFileArgs（`AdaptixServer/core/axscript/manager.go` 第 427–501 行）

原文（[库内归档文件](../上游原文/AdaptixC2/AdaptixServer/core/axscript/manager.go)）：

```go
func (sm *ScriptManager) ResolveAndExecutePreHook(agentName string, agentId string, listenerRegName string, os int, cmdline string, args map[string]interface{}) (hookId string, handlerId string, preHookHandled bool, err error) {
	resolved, resolveErr := sm.CommandStore.ResolveFromCmdline(agentName, listenerRegName, os, cmdline)
	if resolveErr != nil {
		return "", "", false, nil
	}

	cmdDef := resolved.GetEffectiveCommand()

	if cmdDef.HasPreHook && cmdDef.PreHookFunc != nil && resolved.Engine != nil {
		preHookErr := sm.executePreHook(resolved.Engine, cmdDef.PreHookFunc, agentId, cmdline, args)
		if preHookErr != nil {
			return "", "", true, preHookErr
		}
		return "", "", true, nil
	}

	if cmdDef.HasPostHook && cmdDef.PostHookFunc != nil && resolved.Engine != nil {
		hookId = sm.HookStore.RegisterPostHook(resolved.Engine, cmdDef.PostHookFunc, agentId, "server")
	}

	if cmdDef.HasHandler && cmdDef.HandlerFunc != nil && resolved.Engine != nil {
		handlerId = sm.HookStore.RegisterHandler(resolved.Engine, cmdDef.HandlerFunc, agentId, "server")
	}

	return hookId, handlerId, false, nil
}

// /---
func (sm *ScriptManager) ParseCommandPublic(cmdline string, resolved *ResolvedCommand) (*ParsedCommand, error) {
	return ParseCommand(cmdline, resolved)
}

// /---
func (sm *ScriptManager) ExecutePreHookPublic(engine *ScriptEngine, fn goja.Callable, agentId string, cmdline string, args map[string]interface{}) error {
	return sm.executePreHook(engine, fn, agentId, cmdline, args)
}

// /---
func (sm *ScriptManager) ResolveFileArgsPublic(engine *ScriptEngine, parsed *ParsedCommand) error {
	return sm.resolveFileArgs(engine, parsed)
}

func (sm *ScriptManager) executePreHook(engine *ScriptEngine, fn goja.Callable, agentId string, cmdline string, args map[string]interface{}) error {
	argsCopy := make(map[string]interface{}, len(args))
	for k, v := range args {
		argsCopy[k] = v
	}

	_, err := engine.CallCallable(fn,
		engine.ToValue(agentId),
		engine.ToValue(cmdline),
		engine.ToValue(argsCopy),
	)
	return err
}

func (sm *ScriptManager) resolveFileArgs(engine *ScriptEngine, parsed *ParsedCommand) error {
	if len(parsed.FileArgs) == 0 {
		return nil
	}
	for _, fa := range parsed.FileArgs {
		if fa.OriginalPath == "" {
			if fa.Required {
				return fmt.Errorf("missing required file argument: %s", fa.ArgName)
			}
			continue
		}
		data, err := sm.ReadFileSandboxed(engine, fa.OriginalPath)
		if err != nil {
			return fmt.Errorf("cannot read file for argument '%s': %w", fa.ArgName, err)
		}
		parsed.Args[fa.ArgName] = base64.StdEncoding.EncodeToString(data)
	}
	return nil
}
```

补写注释：

`ResolveAndExecutePreHook`（427–452）接收 `agentName`/`listenerRegName`/`os` 直接解析命令（不像 `TsAxScriptParseAndExecute` 那样先做 `ParseCommand`），若命令有 preHook 则执行并返回 `preHookHandled=true`；否则注册 postHook 与 handler 并返回它们的 ID 供调用方传给 `TsAgentCommand`。

`executePreHook`（469–481）先把 `args` map **浅拷贝**为 `argsCopy`，再向 JS 函数传**3 个参数**：`(agentId, cmdline, argsCopy)`。对照 `ax_config.axs` 里 JS 签名 `function (id, cmdline, parsed_json, ...parsed_lines)`：第 4 个参数 `...parsed_lines` 在这里收不到任何值（为空数组 `[]`），JS 修改 `parsed_json` 也不会直接回写 Go 的 `args`——因为 Go 传的是副本且返回值（`_, err`）被丢弃。preHook 想真正下发任务，**必须**在 JS 内部主动调用 `ax.execute_alias(...)` 或 `ax.execute_command(...)`，这就是 `TsAxScriptParseAndExecute` 在 preHook 成功后直接 `return nil` 的原因。

`resolveFileArgs`（483–501）处理命令声明中的文件参数（`ArgTypeFile`，如 `upload` 的 `local_file`）：必填文件参数路径为空时报错；非空时调 `ReadFileSandboxed` 读文件并转 Base64 字符串写回 `parsed.Args[fa.ArgName]`，原始 `FileArgs` 列表则来自 `parser.go` 的解析。注意文件参数内容完全来自 **Teamserver 本机文件系统**（不是客户端电脑文件系统），沙箱限制在 `allowedRoots` 内——上传操作前需先把文件放到 Teamserver 允许的脚本目录/全局允许目录内，或者由客户端上传临时文件机制配合完成（`otp/upload/temp` 等接口属于另一条通道）。

### resolveAgentCommand / ExecuteCommand / ExecuteAlias / ExecuteAliasWithHooks（`AdaptixServer/core/axscript/manager.go` 第 509–643 行）

原文（[库内归档文件](../上游原文/AdaptixC2/AdaptixServer/core/axscript/manager.go)）：

```go
func (sm *ScriptManager) resolveAgentCommand(agentId string, cmdline string) (*agentCommandContext, error) {
	if sm.teamserver == nil {
		return nil, fmt.Errorf("teamserver not available")
	}

	agentName, listenerRegName, os, err := sm.teamserver.AxGetAgentContext(agentId)
	if err != nil {
		return nil, err
	}

	resolved, resolveErr := sm.CommandStore.ResolveFromCmdline(agentName, listenerRegName, os, cmdline)
	if resolveErr != nil {
		return nil, resolveErr
	}

	parsed, parseErr := ParseCommand(cmdline, resolved)
	if parseErr != nil {
		return nil, parseErr
	}

	return &agentCommandContext{
		agentName: agentName,
		resolved:  resolved,
		parsed:    parsed,
	}, nil
}

// /---
func (sm *ScriptManager) ExecuteCommand(fromEngine *ScriptEngine, agentId string, cmdline string, postHookFn goja.Callable, handlerFn goja.Callable) error {
	ctx, err := sm.resolveAgentCommand(agentId, cmdline)
	if err != nil {
		return err
	}

	if fromEngine != nil {
		if fileErr := sm.resolveFileArgs(fromEngine, ctx.parsed); fileErr != nil {
			return fileErr
		}
	}

	hookId := ""
	handlerId := ""

	if postHookFn != nil {
		hookId = sm.HookStore.RegisterPostHook(fromEngine, postHookFn, agentId, "server")
	}
	if handlerFn != nil {
		handlerId = sm.HookStore.RegisterHandler(fromEngine, handlerFn, agentId, "server")
	}

	return sm.teamserver.TsAgentCommand(ctx.agentName, agentId, "server", hookId, handlerId, cmdline, false, ctx.parsed.Args)
}

// /---
func (sm *ScriptManager) ExecuteAlias(fromEngine *ScriptEngine, agentId string, aliasCmdline string) error {
	ctx, err := sm.resolveAgentCommand(agentId, aliasCmdline)
	if err != nil {
		return err
	}

	if fromEngine != nil {
		if fileErr := sm.resolveFileArgs(fromEngine, ctx.parsed); fileErr != nil {
			return fileErr
		}
	}

	cmdDef := ctx.resolved.GetEffectiveCommand()

	if cmdDef.HasPreHook && cmdDef.PreHookFunc != nil && ctx.resolved.Engine != nil {
		preHookErr := sm.executePreHook(ctx.resolved.Engine, cmdDef.PreHookFunc, agentId, aliasCmdline, ctx.parsed.Args)
		if preHookErr != nil {
			return preHookErr
		}
		return nil
	}

	hookId := ""
	handlerId := ""

	if cmdDef.HasPostHook && cmdDef.PostHookFunc != nil && ctx.resolved.Engine != nil {
		hookId = sm.HookStore.RegisterPostHook(ctx.resolved.Engine, cmdDef.PostHookFunc, agentId, "server")
	}
	if cmdDef.HasHandler && cmdDef.HandlerFunc != nil && ctx.resolved.Engine != nil {
		handlerId = sm.HookStore.RegisterHandler(ctx.resolved.Engine, cmdDef.HandlerFunc, agentId, "server")
	}

	return sm.teamserver.TsAgentCommand(ctx.agentName, agentId, "server", hookId, handlerId, aliasCmdline, false, ctx.parsed.Args)
}

func (sm *ScriptManager) ExecuteAliasWithHooks(fromEngine *ScriptEngine, agentId string, displayCmdline string, aliasCmdline string, message string, postHookFn goja.Callable, handlerFn goja.Callable) error {
	ctx, err := sm.resolveAgentCommand(agentId, aliasCmdline)
	if err != nil {
		return err
	}

	if fromEngine != nil {
		if fileErr := sm.resolveFileArgs(fromEngine, ctx.parsed); fileErr != nil {
			return fileErr
		}
	}

	cmdDef := ctx.resolved.GetEffectiveCommand()

	if cmdDef.HasPreHook && cmdDef.PreHookFunc != nil && ctx.resolved.Engine != nil {
		preHookErr := sm.executePreHook(ctx.resolved.Engine, cmdDef.PreHookFunc, agentId, aliasCmdline, ctx.parsed.Args)
		if preHookErr != nil {
			return preHookErr
		}
		return nil
	}

	hookId := ""
	handlerId := ""

	if postHookFn != nil {
		hookId = sm.HookStore.RegisterPostHook(fromEngine, postHookFn, agentId, "server")
	} else if cmdDef.HasPostHook && cmdDef.PostHookFunc != nil && ctx.resolved.Engine != nil {
		hookId = sm.HookStore.RegisterPostHook(ctx.resolved.Engine, cmdDef.PostHookFunc, agentId, "server")
	}

	if handlerFn != nil {
		handlerId = sm.HookStore.RegisterHandler(fromEngine, handlerFn, agentId, "server")
	} else if cmdDef.HasHandler && cmdDef.HandlerFunc != nil && ctx.resolved.Engine != nil {
		handlerId = sm.HookStore.RegisterHandler(ctx.resolved.Engine, cmdDef.HandlerFunc, agentId, "server")
	}

	cmdlineForDisplay := displayCmdline
	if cmdlineForDisplay == "" {
		cmdlineForDisplay = aliasCmdline
	}
	if message != "" {
		ctx.parsed.Args["message"] = message
	}

	return sm.teamserver.TsAgentCommand(ctx.agentName, agentId, "server", hookId, handlerId, cmdlineForDisplay, false, ctx.parsed.Args)
```

补写注释：

这组函数是 `ax.execute_command`、`ax.execute_alias` 等 JS 桥接调用在 Go 侧的落点（`bridge_ax.go` 未归档，已核对其中 `axObj.Set("execute_alias", ...)` 在第 125–166 行：要求至少 3 个参数 `(agentId, originalCmdline, aliasCmdline)`，第 4 个可选 `message`，第 5/6 个可选 hook/handler 函数，最终在第 160 行调用 `ExecuteAliasWithHooks`）。

`resolveAgentCommand`（509–534）通过 `teamserver.AxGetAgentContext(agentId)` 反查该 Agent 的类型名 `agentName`、监听器注册名 `listenerRegName` 和系统 `os`，然后 `ResolveFromCmdline` 找到目标命令定义并 `ParseCommand` 解析参数。因为这条反查链存在，**`execute_alias` 重写后的新命令仍然要求在当前 Agent 类型与监听器注册的命令表内存在**（例如 `shell` 改写成 `ps run ...`，要求 Beacon 的 `ps` 命令已注册）。

`ExecuteAlias`（563–596）不带额外 hook 参数的版本：`clientName` 固定传 `"server"`，`ui` 传 `false`。`ExecuteAliasWithHooks`（598–643）是 `ax.execute_alias(id, cmdline, new_cmd)` 实际进入的函数：优先用调用方显式传入的 `postHookFn`/`handlerFn`，未传才回退到目标命令定义自带的 hook；最后第 635–643 行把 `cmdlineForDisplay` 设为 `displayCmdline`（即操作员原命令 `shell whoami` 而非改写后的 `ps run ...`，让控制台回显保持原样），调 `TsAgentCommand(..., "server", ..., cmdlineForDisplay, false, ctx.parsed.Args)` 下发——所以任务列表里 `Operator` 列会显示 `server`（脚本代发），命令行显示原命令。

### ReadFileSandboxed：ValidatePath 通过后才 ReadFile（`AdaptixServer/core/axscript/manager.go` 第 706–712 行）

原文（[库内归档文件](../上游原文/AdaptixC2/AdaptixServer/core/axscript/manager.go)）：

```go
func (sm *ScriptManager) ReadFileSandboxed(engine *ScriptEngine, path string) ([]byte, error) {
	validated, err := engine.ValidatePath(path)
	if err != nil {
		return nil, err
	}
	return os.ReadFile(validated)
}
```

补写注释：

`ReadFileSandboxed` 只有 7 行：先 `engine.ValidatePath(path)` 拿到解符号链接并验证过根目录的真实路径 `validated`，再 `os.ReadFile(validated)`。与 TOCTOU 检查-使用窗口相关的残余风险（检查通过后符号链接被并发替换）在单机静态场景下不作展开；它明确阻止的是普通路径穿越（`../../etc/passwd` 不在允许 root 下会被拒绝）与指向 root 外的符号链接读取。


## 3. 命令解析、子命令与宽参数合并（registry.go、parser.go）

### ResolveFromCmdline：首 token 定命令、次 token 定子命令（`AdaptixServer/core/axscript/registry.go` 第 99–123 行）

原文（[库内归档文件](../上游原文/AdaptixC2/AdaptixServer/core/axscript/registry.go)）：

```go
func (cs *CommandStore) ResolveFromCmdline(agentName string, listener string, os int, cmdline string) (*ResolvedCommand, error) {
	tokens := Tokenize(cmdline)
	if len(tokens) == 0 {
		return nil, fmt.Errorf("empty command line")
	}

	commandName := tokens[0]
	resolved := cs.Resolve(agentName, listener, os, commandName)
	if resolved == nil {
		return nil, fmt.Errorf("command '%s' not found for agent '%s' os=%d", commandName, agentName, os)
	}

	if len(resolved.Command.Subcommands) > 0 {
		if len(tokens) < 2 {
			return nil, fmt.Errorf("subcommand required for '%s'", commandName)
		}
		subName := tokens[1]
		resolved = cs.ResolveSubcommand(agentName, listener, os, commandName, subName)
		if resolved == nil {
			return nil, fmt.Errorf("subcommand '%s' not found for command '%s'", subName, commandName)
		}
	}

	return resolved, nil
}
```

补写注释：

`ResolveFromCmdline` 用 `Tokenize(cmdline)` 切分（支持引号包裹含空格参数的词法切分），空行报错；取 `tokens[0]` 调 `cs.Resolve(agentName, listener, os, commandName)` 按当前 Agent 类型、监听器类型与目标 OS 三维度解析命令（这就是为什么不同监听器类型注册的命令集合不同，比如 DNS Beacon 多出 burst 命令）。若命令声明了 `Subcommands` 且非空，则必须提供 `tokens[1]` 作为子命令名并调 `ResolveSubcommand`，找不到子命令报错返回。

### ParseCommand：flag/位置参数/宽参数合并、类型转换与 message 模板（`AdaptixServer/core/axscript/parser.go` 第 69–209 行）

原文（[库内归档文件](../上游原文/AdaptixC2/AdaptixServer/core/axscript/parser.go)）：

```go
func ParseCommand(cmdline string, resolved *ResolvedCommand) (*ParsedCommand, error) {
	tokens := Tokenize(cmdline)
	if len(tokens) == 0 {
		return nil, fmt.Errorf("empty command line")
	}

	result := &ParsedCommand{
		Args: make(map[string]interface{}),
	}

	commandName := tokens[0]
	result.CommandName = commandName
	result.Args["command"] = commandName

	var cmdDef *CommandDef
	argTokens := tokens[1:]

	if resolved.Subcommand != nil {
		if len(tokens) < 2 {
			return nil, fmt.Errorf("subcommand required for '%s'", commandName)
		}
		result.SubcommandName = tokens[1]
		result.Args["subcommand"] = tokens[1]
		cmdDef = resolved.Subcommand
		argTokens = tokens[2:]
	} else {
		cmdDef = resolved.Command
	}

	parsedArgsMap := make(map[string]string)
	var lastKey string

	for i := 0; i < len(argTokens); i++ {
		arg := argTokens[i]
		isWideArgs := true

		for _, commandArg := range cmdDef.Args {
			if commandArg.Flag {
				if commandArg.Type == ArgTypeBool && commandArg.Mark == arg {
					parsedArgsMap[commandArg.Mark] = "true"
					lastKey = commandArg.Mark
					isWideArgs = false
					break
				} else if commandArg.Mark == arg && i+1 < len(argTokens) {
					i++
					parsedArgsMap[commandArg.Name] = argTokens[i]
					lastKey = commandArg.Name
					isWideArgs = false
					break
				}
			} else if _, exists := parsedArgsMap[commandArg.Name]; !exists {
				parsedArgsMap[commandArg.Name] = arg
				lastKey = commandArg.Name
				isWideArgs = false
				break
			}
		}

		if isWideArgs && lastKey != "" {
			var wide strings.Builder
			for j := i; j < len(argTokens); j++ {
				wide.WriteString(" ")
				wide.WriteString(argTokens[j])
			}
			parsedArgsMap[lastKey] += wide.String()
			break
		}
	}

	for _, commandArg := range cmdDef.Args {
		nameKey := commandArg.Name
		if commandArg.Type == ArgTypeBool {
			nameKey = commandArg.Mark
		}

		if val, exists := parsedArgsMap[nameKey]; exists {
			switch commandArg.Type {
			case ArgTypeString:
				result.Args[commandArg.Name] = val
			case ArgTypeInt:
				intVal, err := strconv.Atoi(strings.TrimSpace(val))
				if err != nil {
					return nil, fmt.Errorf("invalid integer value for argument '%s': %s", commandArg.Name, val)
				}
				result.Args[commandArg.Name] = intVal
			case ArgTypeBool:
				result.Args[commandArg.Mark] = val == "true"
			case ArgTypeFile:
				result.FileArgs = append(result.FileArgs, FileArgInfo{
					ArgName:      commandArg.Name,
					OriginalPath: val,
					Required:     commandArg.Required,
				})
				result.Args[commandArg.Name] = nil
			}
		} else if commandArg.Required {
			if commandArg.DefaultValue == nil && !commandArg.DefaultUsed {
				return nil, fmt.Errorf("missing required argument: %s", commandArg.Name)
			}
			switch commandArg.Type {
			case ArgTypeString:
				if s, ok := commandArg.DefaultValue.(string); ok {
					result.Args[commandArg.Name] = s
				} else {
					return nil, fmt.Errorf("missing required argument: %s", commandArg.Name)
				}
			case ArgTypeInt:
				switch v := commandArg.DefaultValue.(type) {
				case int:
					result.Args[commandArg.Name] = v
				case int64:
					result.Args[commandArg.Name] = int(v)
				case float64:
					result.Args[commandArg.Name] = int(v)
				default:
					return nil, fmt.Errorf("missing required argument: %s", commandArg.Name)
				}
			case ArgTypeBool:
				if b, ok := commandArg.DefaultValue.(bool); ok {
					result.Args[commandArg.Mark] = b
				} else {
					return nil, fmt.Errorf("missing required argument: %s", commandArg.Name)
				}
			}
		}
	}

	msg := cmdDef.Message
	if msg != "" {
		for k, v := range parsedArgsMap {
			param := "<" + k + ">"
			if strings.Contains(msg, param) {
				msg = strings.ReplaceAll(msg, param, v)
			}
		}
		result.Message = msg
		result.Args["message"] = msg
	}

	return result, nil
}
```

补写注释：

`ParseCommand` 先写入 `result.Args["command"] = commandName`（以及有子命令时的 `Args["subcommand"]`）——`pl_main.go` 的 `CreateCommand` 正是读 `args["command"]` 决定 switch 分支。解析循环（101–136）对 `argTokens` 逐个匹配 `cmdDef.Args`：
- 对带 `Flag` 的参数：布尔 flag 匹配 `Mark` 时在 `parsedArgsMap[commandArg.Mark]` 写 `"true"`，`lastKey` 也设为 `Mark`；非布尔 flag 匹配 `Mark` 且后面还有 token 时消费 `i+1` 个 token 存到 `parsedArgsMap[commandArg.Name]`。
- 对不带 `Flag` 的位置参数：若 `parsedArgsMap[commandArg.Name]` 尚不存在，填入当前 token 并更新 `lastKey`。
- 若当前 token 没有被上面任何分支消化（`isWideArgs` 仍为 true）且 `lastKey != ""`：进入第 127–135 行的**宽参数合并**——把从下标 `i` 起直到末尾的所有 token 各加一个前导空格拼起来，**追加**到 `parsedArgsMap[lastKey]` 后面并 `break` 跳出循环。

宽参数机制让最后一个参数（例如 `shell` 的 `cmd_params` 或 `run` 的命令行尾部）可以吞掉含空格的剩余所有内容而无需引号；代价是如果位置参数已经填满后用户多敲了本属于下一条命令的文本，也会一并被吸进 `lastKey`。第 138–194 行把字符串 map 转成强类型 `result.Args`：`ArgTypeInt` 用 `strconv.Atoi(strings.TrimSpace(val))`（TrimSpace 正好去掉宽参数追加可能带来的首部空格）转 int，失败报错；`ArgTypeBool` 写 `result.Args[commandArg.Mark]`（注意键是 `Mark` 而非 `Name`）；`ArgTypeFile` 不立即读文件，只把路径塞进 `result.FileArgs` 并把 `result.Args[commandArg.Name]` 先置 `nil`（留给 `resolveFileArgs` 覆盖为 Base64）。缺必填参数时若无默认值报错（`DefaultValue`/`DefaultUsed` 分支支持数字与字符串默认值）。

第 196–206 行处理命令的 `Message` 模板（例如 `"Task: upload <remote_path>"` 之类）：把 `<argName>` 占位符替换为解析出的字符串值，写回 `result.Args["message"]`——随后 `CreateCommand` 第 899 行 `messageData.Message, _ = args["message"].(string)` 把它作为控制台上的任务描述消息。


## 4. 钩子生命周期与主命令执行链（hooks.go、ts_axscript.go、ts_agent.go、ax_config.axs）

### ExecutePostHook 合并返回值与 ExecuteHandler 执行后移除（`AdaptixServer/core/axscript/hooks.go` 第 90–124 行）

原文（[库内归档文件](../上游原文/AdaptixC2/AdaptixServer/core/axscript/hooks.go)）：

```go
func (hs *HookStore) ExecutePostHook(hookId string, data map[string]interface{}) (map[string]interface{}, error) {
	hook := hs.GetPostHook(hookId)
	if hook == nil {
		return data, nil
	}

	result, err := hook.Engine.CallCallable(hook.Func, hook.Engine.ToValue(data))
	if err != nil {
		return data, err
	}

	if result != nil && !goja.IsUndefined(result) && !goja.IsNull(result) {
		if exported, ok := result.Export().(map[string]interface{}); ok {
			for k, v := range exported {
				data[k] = v
			}
		}
	}

	return data, nil
}

// /---
func (hs *HookStore) ExecuteHandler(handlerId string, data map[string]interface{}) error {
	hook := hs.GetHandler(handlerId)
	if hook == nil {
		return nil
	}

	_, err := hook.Engine.CallCallable(hook.Func, hook.Engine.ToValue(data))

	hs.RemoveHandler(handlerId)

	return err
}
```

补写注释：

`ExecutePostHook`（90–110）从 `HookStore` 找 `hookId` 对应的回调：找不到直接返回原 `data`；调用 JS 函数得到 `result` 后，若返回值导出为 `map[string]interface{}`，就把键值**逐个合并进 `data`**（覆盖同名键，未列出的原键保留），返回修改后的 `data`。注意本函数内部**没有调用 `RemovePostHook`**——postHook 的移除由上游任务完成/消费回调流程负责（在 `core/server` 未归档的 hook 消费代码里执行），而 `ExecuteHandler`（113–124）则在调用 JS handler 后**立即** `hs.RemoveHandler(handlerId)`，即 handler 是一次性触发即销毁的。两类 hook 都标记 `source`（本链路里是 `"server"`，`IsServerHook` 用来区分服务端脚本 hook 与客户端同步过来的 hook）。

### TsAxScriptParseAndExecute：REST 命令执行的 preHook 短路点（`AdaptixServer/core/server/ts_axscript.go` 第 205–257 行）

原文（[库内归档文件](../上游原文/AdaptixC2/AdaptixServer/core/server/ts_axscript.go)）：

```go
func (ts *Teamserver) TsAxScriptParseAndExecute(agentId string, username string, cmdline string) error {
	if ts.ScriptManager == nil {
		return fmt.Errorf("script manager not initialized")
	}

	agentName, listenerRegName, agentOs, err := ts.AxGetAgentContext(agentId)
	if err != nil {
		return fmt.Errorf("agent not found: %w", err)
	}

	resolved, resolveErr := ts.ScriptManager.CommandStore.ResolveFromCmdline(agentName, listenerRegName, agentOs, cmdline)
	if resolveErr != nil {
		return fmt.Errorf("unknown command: %w", resolveErr)
	}

	parsed, parseErr := ts.ScriptManager.ParseCommandPublic(cmdline, resolved)
	if parseErr != nil {
		return fmt.Errorf("parse error: %w", parseErr)
	}

	if resolved.Engine != nil {
		if fileErr := ts.ScriptManager.ResolveFileArgsPublic(resolved.Engine, parsed); fileErr != nil {
			return fmt.Errorf("file arg error: %w", fileErr)
		}
	}

	cmdDef := resolved.Command
	if resolved.Subcommand != nil {
		cmdDef = resolved.Subcommand
	}

	if cmdDef.HasPreHook && cmdDef.PreHookFunc != nil && resolved.Engine != nil {
		preHookErr := ts.ScriptManager.ExecutePreHookPublic(resolved.Engine, cmdDef.PreHookFunc, agentId, cmdline, parsed.Args)
		if preHookErr != nil {
			ts.TsAgentConsoleOutputClient(agentId, username, CONSOLE_OUT_LOCAL_ERROR, cmdline, std.ExtractJsErrorMessage(preHookErr))
			return nil
		}
		//ts.TsAgentConsoleOutputClient(agentId, username, 0, fmt.Sprintf("[AxScript] %s", cmdline), "")
		return nil
	}

	hookId := ""
	handlerId := ""

	if cmdDef.HasPostHook && cmdDef.PostHookFunc != nil && resolved.Engine != nil {
		hookId = ts.ScriptManager.HookStore.RegisterPostHook(resolved.Engine, cmdDef.PostHookFunc, agentId, "server")
	}
	if cmdDef.HasHandler && cmdDef.HandlerFunc != nil && resolved.Engine != nil {
		handlerId = ts.ScriptManager.HookStore.RegisterHandler(resolved.Engine, cmdDef.HandlerFunc, agentId, "server")
	}

	return ts.TsAgentCommand(agentName, agentId, username, hookId, handlerId, cmdline, false, parsed.Args)
}
```

补写注释：

这是管理 API 收到操作员命令行后的核心分发函数：依次检查 `ScriptManager` 非空 → `AxGetAgentContext` 取 Agent 类型/监听器/OS → `ResolveFromCmdline` → `ParseCommandPublic`（解析失败返回 `parse error`）→ `ResolveFileArgsPublic`（文件参数在此刻就在 Teamserver 磁盘上读取并转 Base64，发生在 preHook 改写**之前**，所以即使 preHook 最后根本不用这个文件参数，路径不在沙箱内照样报错返回）。

第 236–244 行 preHook 分支：执行 `ExecutePreHookPublic`，若 JS 抛错，向操作员控制台输出 `CONSOLE_OUT_LOCAL_ERROR` 错误消息，然后 **`return nil`**（不向下走）；若 JS 正常返回，也直接 **`return nil`**。也就是说，**只要命令声明了 preHook，原生 `TsAgentCommand` 分支（246–256 行）就完全被跳过**——任务能不能发出去，百分之百取决于 preHook 内部有没有调用 `ax.execute_alias` / `ax.execute_command`；如果脚本作者写了 preHook 却忘了调下发函数，命令会“成功执行但什么都不下发”且无任何报错。只有没有 preHook 的命令才会走到 249–256 行注册声明式 postHook/handler 并调 `ts.TsAgentCommand(...)` 直接下发。

### TsAgentCommand：Active 校验、CreateCommand 与任务类型分流（`AdaptixServer/core/server/ts_agent.go` 第 131–168 行）

原文（[库内归档文件](../上游原文/AdaptixC2/AdaptixServer/core/server/ts_agent.go)）：

```go
func (ts *Teamserver) TsAgentCommand(agentName string, agentId string, clientName string, hookId string, handlerId string, cmdline string, ui bool, args map[string]any) error {
	if !ts.agent_configs.Contains(agentName) {
		return fmt.Errorf("agent %v not registered", agentName)
	}

	agent, err := ts.getAgent(agentId)
	if err != nil {
		return err
	}
	if !agent.Active {
		return fmt.Errorf("agent '%v' not active", agentId)
	}

	taskData, messageData, err := agent.Command(args)
	if err != nil {
		return err
	}
	if taskData.Type == adaptix.TASK_TYPE_LOCAL {
		if taskData.Message != "" || taskData.ClearText != "" {
			ts.TsAgentConsoleLocalCommand(agentId, clientName, cmdline, taskData.Message, taskData.ClearText)
		}
	} else {
		taskData.HookId = hookId
		taskData.HandlerId = handlerId
		if taskData.Type == adaptix.TASK_TYPE_TASK && ui {
			taskData.Type = adaptix.TASK_TYPE_BROWSER
		}

		ts.TsTaskCreate(agentId, cmdline, clientName, taskData)

		if (taskData.Type != adaptix.TASK_TYPE_BROWSER) && (len(messageData.Message) > 0 || len(messageData.Text) > 0) {
			ts.TsAgentConsoleOutput(agentId, messageData.Status, messageData.Message, messageData.Text, false)
		}

	}

	return nil
}
```

补写注释：

`TsAgentCommand` 检查 Agent 类型已注册、`getAgent` 找到实例且 `agent.Active == true`（`Terminated` 或非活跃状态直接返回 `agent ... not active`），然后调 `agent.Command(args)`——在 `core/server/utils.go:103-105`（已在本专题第 3 篇引用说明）中该方法体就是 `a.Extender.CreateCommand(a.GetData(), args)`，即插件 Go 代码。

拿到 `taskData` 后分流：`Type == TASK_TYPE_LOCAL` 时**不进入 Beacon 任务队列**，只把结果输出到操作员本地控制台（`TsAgentConsoleLocalCommand`），例如纯本地的信息显示类命令；其它类型把 `HookId`/`HandlerId` 挂到任务上，`ui` 为真时把 `TASK_TYPE_TASK` 改标 `TASK_TYPE_BROWSER`（浏览器脚本任务），调 `ts.TsTaskCreate` 创建正式任务写入 `HostedTasks` 队列与任务管理器。之后 Beacon 下次发心跳，`TsAgentGetHostedAll` 取走这些任务经 `PackTasks` + RC4 下发。

### Beacon ax_config.axs：upload 文件参数与 shell/powershell/interact 三个 preHook（`AdaptixServer/extenders/beacon_agent/ax_config.axs` 第 251–275 行）

原文（[库内归档文件](../上游原文/AdaptixC2/AdaptixServer/extenders/beacon_agent/ax_config.axs)）：

```js
    let cmd_upload = ax.create_command("upload", "Upload a file", "upload /tmp/file.txt C:\\Temp\\file.txt", "Task: upload file");
    cmd_upload.addArgFile("local_file", true);
    cmd_upload.addArgString("remote_path", false);

    /// Aliases

    let cmd_shell = ax.create_command("shell", "Execute command via cmd.exe", "shell whoami /all");
    cmd_shell.addArgString("cmd_params", true);
    cmd_shell.setPreHook(function (id, cmdline, parsed_json, ...parsed_lines) {
        let new_cmd = "ps run -o C:\\Windows\\System32\\cmd.exe /c " + parsed_json["cmd_params"];
        ax.execute_alias(id, cmdline, new_cmd);
    });

    let cmd_powershell = ax.create_command("powershell", "Execute command via powershell.exe", "powershell ls");
    cmd_powershell.addArgString("cmd_params", true);
    cmd_powershell.setPreHook(function (id, cmdline, parsed_json, ...parsed_lines) {
        let new_cmd = "ps run -o C:\\Windows\\System32\\WindowsPowerShell\\v1.0\\powershell.exe -c " + parsed_json["cmd_params"];
        ax.execute_alias(id, cmdline, new_cmd);
    });

    let cmd_interact = ax.create_command("interact", "Set 'sleep 0'", "interact");
    cmd_interact.setPreHook(function (id, cmdline, parsed_json, ...parsed_lines) {
        ax.execute_alias(id, cmdline, "sleep 0");
    });

```

补写注释：

第 251–253 行 `upload`：`addArgFile("local_file", true)` 声明第一个参数为必填文件参数（触发前文 `resolveFileArgs` 的沙箱读取与 Base64 编码），`remote_path` 为第二个位置字符串参数。回看第 3 篇 `CreateCommand` 的 `case "upload"` 读取 `local_file` 与 `remote_path` 的顺序：JS 位置参数解析器按 `cmdDef.Args` 声明顺序依次匹配，所以 `upload C:\tools\a.bin /tmp/a.bin` 中的第一个 token 会进 `local_file`（文件路径）、第二个进 `remote_path`（目标机路径）。

三个 `setPreHook` 示例展示了命令改写模式：
- `shell`（257–262）：声明一个位置字符串参数 `cmd_params`（`addArgString("cmd_params", true)`），preHook 拼 `new_cmd = "ps run -o C:\Windows\System32\cmd.exe /c " + parsed_json["cmd_params"]`，调用 `ax.execute_alias(id, cmdline, new_cmd)`。`parsed_json` 就是 `executePreHook` 传入的第 3 个参数 `argsCopy`。由于 `cmd_params` 享受 `parser.go` 的宽参数合并，操作员输入 `shell whoami /all` 时 `cmd_params` 能完整拿到 `"whoami /all"`（多个 token 自动拼接），再整体拼进 `new_cmd` 由 `ps` 命令重新解析执行。在 JS 源码字符串里 `"C:\\Windows\\..."` 的 `\\` 转义后实际传给 `ps` 的是单反斜杠路径。
- `powershell`（264–269）：同理改写为 `ps run -o C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe -c ...`（`-c` 后面不带引号包裹，若用户输入含特殊字符参数，最终解析依赖 `ps` 自身的参数处理）。
- `interact`（271–274）：不带参数，preHook 直接把命令改写为 `sleep 0` 下发，把 Beacon 的 sleep 延迟调为 0 秒进入快速交互节奏（配合前文 `parseDurationToSeconds` 返回 0 后 sleep 为 0 不睡眠循环的机制）。

### CreateCommand 入口与 cat 分支：从 JS map 到 Go 小端字节流（`AdaptixServer/extenders/beacon_agent/pl_main.go` 第 877–913 行）

原文（[库内归档文件](../上游原文/AdaptixC2/AdaptixServer/extenders/beacon_agent/pl_main.go)）：

```go
func (ext *ExtenderAgent) CreateCommand(agentData adaptix.AgentData, args map[string]any) (adaptix.TaskData, adaptix.ConsoleMessageData, error) {
	var (
		taskData    adaptix.TaskData
		messageData adaptix.ConsoleMessageData
		err         error
	)

	command, ok := args["command"].(string)
	if !ok {
		return taskData, messageData, errors.New("'command' must be set")
	}
	subcommand, _ := args["subcommand"].(string)

	taskData = adaptix.TaskData{
		Type: adaptix.TASK_TYPE_TASK,
		Sync: true,
	}

	messageData = adaptix.ConsoleMessageData{
		Status: adaptix.MESSAGE_INFO,
		Text:   "",
	}
	messageData.Message, _ = args["message"].(string)

	/// START CODE HERE

	var array []interface{}

	switch command {

	case "cat":
		var path string
		path, err = getStringArg(args, "path")
		if err != nil {
			goto RET
		}
		array = []interface{}{COMMAND_CAT, Ts.TsConvertUTF8toCp(path, agentData.ACP)}
```

补写注释：

走完脚本与钩子链后，最终来到插件 `CreateCommand`（第 3 篇已详解其 `PackTasks` 尾部拼接与 `upload` 分支，这里对照入口参数结构）。它首先要求 `args["command"]` 必须是 `string`（由 `ParseCommand` 第 81 行保证），`subcommand` 可选，`message`（若由 `ParseCommand` 模板生成）被写入 `ConsoleMessageData.Message`。随后 `switch command` 为每个命令组装 `array = []interface{}{COMMAND_X, ...}`：例如 `cat` 读取 `path` 参数，用 `Ts.TsConvertUTF8toCp(path, agentData.ACP)` 转成目标主机 ANSI 代码页字节，再在前面加上 `COMMAND_CAT` 整数常量，最后统一由函数尾部 `PackArray(array)` 序列化为小端字节流（未匹配任何已知 `command` 时 `default` 分支报错返回）。至此完成“AxScript 文本命令 → JS preHook 改写 → 参数强类型 map → 小端二进制任务”的全链路闭环。
