# 服务端插件加载、监听器生命周期与管理端启动恢复逐段注释（extender / ts_plugins / ts_listeners / connector / server / database）

本篇梳理服务端如何把外部 Go 插件（`.so`）加载进进程、如何注册监听器与 Agent 类型、监听器从创建到启动/暂停/恢复/停止的生命周期，以及管理端 HTTP 路由中间件、启动顺序和 SQLite 持久化恢复。核心代码位于 `core/extender`、`core/server`、`core/connector` 与 `core/database`。

阅读时把握两条边界：

1. **Go 标准库 `plugin` 的平台约束决定了 Teamserver 的运行平台**：`plugin.Open` 加载的是构建时 `-buildmode=plugin` 产出的 `.so` 共享库，Go 官方仅支持 Linux、FreeBSD、macOS 等少数平台，**原生 Windows 不支持 `plugin.Open`**。因此即便 Beacon 载荷只跑在 Windows 上，Teamserver 进程本身也必须在 Linux（官方推荐）等支持 Go 插件的系统上运行；且主程序与插件必须用相同 Go 版本和相同依赖版本编译（插件 `Makefile` 与 `go.mod` 中的 Go 1.25.4、`GOEXPERIMENT=jsonv2,greenteagc` 即为此服务）。
2. **接口类型来自外部独立模块**：`adaptix.PluginListener`、`adaptix.ExtenderListener`、`adaptix.AgentData`、`adaptix.TaskData` 等定义在 `github.com/Adaptix-Framework/axc2 v1.2.0`（`go.mod` 依赖，见第 2 篇归档），不在 AdaptixC2 主仓库内。本专题只归档并分析主仓库内的调用方代码，不臆造 `axc2` 内部字段定义。

## 原文件与行范围

| 上游原文件（仓库相对路径） | 固定提交 | 本篇引用行范围 | 库内原文 |
| --- | --- | --- | --- |
| `AdaptixServer/core/extender/extender.go` | `e99535c9ef4642190f7ea125c2983d1611f1a3f3` | 23-173、175-231 | [原文](../上游原文/AdaptixC2/AdaptixServer/core/extender/extender.go) |
| `AdaptixServer/core/extender/ex_listener.go` | `e99535c9ef4642190f7ea125c2983d1611f1a3f3` | 5-79 | [原文](../上游原文/AdaptixC2/AdaptixServer/core/extender/ex_listener.go) |
| `AdaptixServer/core/extender/ex_agent.go` | `e99535c9ef4642190f7ea125c2983d1611f1a3f3` | 5-33 | [原文](../上游原文/AdaptixC2/AdaptixServer/core/extender/ex_agent.go) |
| `AdaptixServer/core/server/ts_plugins.go` | `e99535c9ef4642190f7ea125c2983d1611f1a3f3` | 13-34、46-66 | [原文](../上游原文/AdaptixC2/AdaptixServer/core/server/ts_plugins.go) |
| `AdaptixServer/core/server/ts_listeners.go` | `e99535c9ef4642190f7ea125c2983d1611f1a3f3` | 31-113、115-149、151-192 | [原文](../上游原文/AdaptixC2/AdaptixServer/core/server/ts_listeners.go) |
| `AdaptixServer/core/connector/tc_listeners.go` | `e99535c9ef4642190f7ea125c2983d1611f1a3f3` | 21-47 | [原文](../上游原文/AdaptixC2/AdaptixServer/core/connector/tc_listeners.go) |
| `AdaptixServer/core/connector/connector.go` | `e99535c9ef4642190f7ea125c2983d1611f1a3f3` | 228-260、282-353、574-598 | [原文](../上游原文/AdaptixC2/AdaptixServer/core/connector/connector.go) |
| `AdaptixServer/core/server/server.go` | `e99535c9ef4642190f7ea125c2983d1611f1a3f3` | 81-130、149-231 | [原文](../上游原文/AdaptixC2/AdaptixServer/core/server/server.go) |
| `AdaptixServer/core/database/database.go` | `e99535c9ef4642190f7ea125c2983d1611f1a3f3` | 19-59 | [原文](../上游原文/AdaptixC2/AdaptixServer/core/database/database.go) |
| `AdaptixServer/core/database/db_agents.go` | `e99535c9ef4642190f7ea125c2983d1611f1a3f3` | 45-95 | [原文](../上游原文/AdaptixC2/AdaptixServer/core/database/db_agents.go) |

> 说明：下方代码块为上游原文逐字节摘录（未改动换行、缩进与拼写）；「补写注释」为本库补写的中文解释，与原文分开排布。全部内容仅静态阅读，未编译、未加载、未运行。


## 1. 插件发现、加载与三类 InitPlugin 签名（extender.go）

### LoadPlugins 与 LoadPluginListener：YAML 分类、.so 符号断言与路由注册（`AdaptixServer/core/extender/extender.go` 第 23–116 行）

原文（[库内归档文件](../上游原文/AdaptixC2/AdaptixServer/core/extender/extender.go)）：

```go
func (ex *AdaptixExtender) LoadPlugins(extenderFiles []string) {

	for _, path := range extenderFiles {

		_, err := os.Stat(path)
		if err != nil {
			logs.Error("", "Config %s not found", path)
			continue
		}
		config_data, err := os.ReadFile(path)
		if err != nil {
			logs.Error("", "Read file %s error: %s", path, err.Error())
			continue
		}

		var config_map map[string]any
		err = yaml.Unmarshal(config_data, &config_map)
		if err != nil {
			logs.Error("", "Error config %s parse: %s", path, err.Error())
			continue
		}
		extender_type, ok_type := config_map["extender_type"].(string)
		if !ok_type {
			logs.Error("", "Error config %s parse: extender_type not found", path)
			continue
		}

		if extender_type == "listener" {
			ex.LoadPluginListener(path, config_data)
		} else if extender_type == "agent" {
			ex.LoadPluginAgent(path, config_data)
		} else if extender_type == "service" {
			ex.LoadPluginService(path, config_data)
		} else {
			logs.Error("", "Unknown extender_type in %s", path)
		}
	}
}

func (ex *AdaptixExtender) LoadPluginListener(config_path string, config_data []byte) {
	var configListener ExConfigListener
	err := yaml.Unmarshal(config_data, &configListener)
	if err != nil {
		logs.Error("", "Error config parse: %s", err.Error())
		return
	}

	plugin_path := filepath.Dir(config_path) + "/" + configListener.ExtenderFile
	plug, err := plugin.Open(plugin_path)
	if err != nil {
		logs.Error("", "failed to open plugin %s: %s", plugin_path, err.Error())
		return
	}

	sym, err := plug.Lookup("InitPlugin")
	if err != nil {
		logs.Error("", "failed to find InitPlugin in %s: %s", plugin_path, err.Error())
		return
	}

	pl_InitPlugin, ok := sym.(func(ts any, moduleDir string, listenerDir string) adaptix.PluginListener)
	if !ok {
		logs.Error("", "unexpected signature from InitPlugin in %s", plugin_path)
		return
	}

	pl_listener := pl_InitPlugin(ex.ts, filepath.Dir(plugin_path), logs.RepoLogsInstance.ListenerPath)
	if pl_listener == nil {
		logs.Error("", "plugin %s returned nil", plugin_path)
		return
	}

	ax_path := filepath.Dir(config_path) + "/" + configListener.AxFile
	ax_content, err := os.ReadFile(ax_path)
	if err != nil {
		logs.Error("", "failed to read ax file %s: %s", ax_path, err.Error())
		return
	}

	listenerInfo := ListenerInfo{
		Name:     configListener.ListenerName,
		Type:     configListener.ListenerType,
		Protocol: configListener.Protocol,
		AX:       string(ax_content),
	}

	err = ex.ts.TsListenerReg(listenerInfo)
	if err != nil {
		logs.Error("", "plugin %s does not registered: %s", plugin_path, err.Error())
		return
	}

	ex.listenerModules[listenerInfo.Name] = pl_listener
}
```

补写注释：

`LoadPlugins` 遍历 `profile.yaml` 的 `extenders` 路径列表（传入的是各插件的 `config.yaml` 路径而非 `.so` 路径）：先 `os.Stat`/`os.ReadFile`/`yaml.Unmarshal` 读成 `map[string]any`，按 `extender_type` 字段（`listener` / `agent` / `service`）分流；其它值只记 `Unknown extender_type` 错误日志继续下一个，**单个插件失败不会中断整体加载**。

`LoadPluginListener` 把 YAML 二次解析进 `ExConfigListener` 结构体，拼出 `plugin_path = filepath.Dir(config_path) + "/" + ExtenderFile`（即插件目录下的 `.so` 相对路径），调 `plugin.Open` 打开后用 `plug.Lookup("InitPlugin")` 查导出符号，并做**精确函数类型断言**：
`func(ts any, moduleDir string, listenerDir string) adaptix.PluginListener`。
三个参数分别是 Teamserver 实例接口、`.so` 所在目录（供插件定位预编译 `objects_*` 等文件）和 Teamserver 日志目录下的监听器日志路径。调用返回 `nil` 视为失败；随后读取同目录 `AxFile`（监听器专属 AxScript 文本，放进 `ListenerInfo.AX`），调 `ex.ts.TsListenerReg(listenerInfo)` 注册，成功后才写入 `ex.listenerModules[Name]`。

注意顺序：若 `InitPlugin` 成功但 `TsListenerReg` 返回错误（例如重名），`ex.listenerModules` **不会**写入该模块；`plugin.Open` 打开的句柄也没有对应关闭操作（Go `plugin` 本身设计上也不支持卸载 `.so`）。

### LoadPluginAgent：多 listeners 与水印配置装载（`AdaptixServer/core/extender/extender.go` 第 118–173 行）

原文（[库内归档文件](../上游原文/AdaptixC2/AdaptixServer/core/extender/extender.go)）：

```go
func (ex *AdaptixExtender) LoadPluginAgent(config_path string, config_data []byte) {
	var configAgent ExConfigAgent
	err := yaml.Unmarshal(config_data, &configAgent)
	if err != nil {
		logs.Error("", "Error config parse: %s", err.Error())
		return
	}

	ax_path := filepath.Dir(config_path) + "/" + configAgent.AxFile
	ax_content, err := os.ReadFile(ax_path)
	if err != nil {
		logs.Error("", "failed to read ax file %s: %s", ax_path, err.Error())
		return
	}

	agentInfo := AgentInfo{
		Name:           configAgent.AgentName,
		Watermark:      configAgent.AgentWatermark,
		AX:             string(ax_content),
		Listeners:      configAgent.Listeners,
		MultiListeners: configAgent.MultiListeners,
	}

	plugin_path := filepath.Dir(config_path) + "/" + configAgent.ExtenderFile
	plug, err := plugin.Open(plugin_path)
	if err != nil {
		logs.Error("", "failed to open plugin %s: %s", plugin_path, err.Error())
		return
	}

	sym, err := plug.Lookup("InitPlugin")
	if err != nil {
		logs.Error("", "failed to find InitPlugin in %s: %s", plugin_path, err.Error())
		return
	}

	pl_InitPlugin, ok := sym.(func(ts any, moduleDir string, watermark string) adaptix.PluginAgent)
	if !ok {
		logs.Error("", "unexpected signature from InitPlugin in %s", plugin_path)
		return
	}

	pl_agent := pl_InitPlugin(ex.ts, filepath.Dir(plugin_path), agentInfo.Watermark)
	if pl_agent == nil {
		logs.Error("", "plugin %s returned nil", plugin_path)
		return
	}

	err = ex.ts.TsAgentReg(agentInfo)
	if err != nil {
		logs.Error("", "plugin %s does not registered: %s", plugin_path, err.Error())
		return
	}

	ex.agentModules[agentInfo.Name] = pl_agent
}
```

补写注释：

`LoadPluginAgent` 先读 `AxFile` 拿到 Agent 命令脚本内容，组装 `AgentInfo`：`Name`、`Watermark`（如 Beacon 的 `be4c0149`）、`AX`、`Listeners`（该 Agent 支持配合使用的监听器注册名列表）、`MultiListeners`（直接取自 agent `config.yaml` 的 `multi_listeners`，Beacon 为 `false`、Gopher 为 `true`）。

Agent 插件的 `InitPlugin` 签名断言为 `func(ts any, moduleDir string, watermark string) adaptix.PluginAgent`——第三个参数传的是**水印字符串**，与监听器插件传日志目录不同。`pl_InitPlugin` 返回模块实例后再调 `ex.ts.TsAgentReg(agentInfo)`，最后写入 `ex.agentModules[Name]`。

### LoadPluginService：第三类插件（服务扩展）（`AdaptixServer/core/extender/extender.go` 第 175–231 行）

原文（[库内归档文件](../上游原文/AdaptixC2/AdaptixServer/core/extender/extender.go)）：

```go
func (ex *AdaptixExtender) LoadPluginService(config_path string, config_data []byte) {
	var configService ExConfigService
	err := yaml.Unmarshal(config_data, &configService)
	if err != nil {
		logs.Error("", "Error config parse: %s", err.Error())
		return
	}

	plugin_path := filepath.Dir(config_path) + "/" + configService.ExtenderFile
	plug, err := plugin.Open(plugin_path)
	if err != nil {
		logs.Error("", "failed to open plugin %s: %s", plugin_path, err.Error())
		return
	}

	sym, err := plug.Lookup("InitPlugin")
	if err != nil {
		logs.Error("", "failed to find InitPlugin in %s: %s", plugin_path, err.Error())
		return
	}

	pl_InitPlugin, ok := sym.(func(ts any, moduleDir string, serviceConfig string) adaptix.PluginService)
	if !ok {
		logs.Error("", "unexpected signature from InitPlugin in %s", plugin_path)
		return
	}

	pl_service := pl_InitPlugin(ex.ts, filepath.Dir(plugin_path), configService.ServiceConfig)
	if pl_service == nil {
		logs.Error("", "plugin %s returned nil", plugin_path)
		return
	}

	serviceInfo := ServiceInfo{
		Name: configService.ServiceName,
	}

	if configService.AxFile != "" {
		ax_path := filepath.Dir(config_path) + "/" + configService.AxFile
		ax_content, err := os.ReadFile(ax_path)
		if err != nil {
			logs.Warn("", "failed to read ax file %s: %s", ax_path, err.Error())
		} else {
			serviceInfo.AX = string(ax_content)
		}
	}

	err = ex.ts.TsServiceReg(serviceInfo)
	if err != nil {
		logs.Error("", "plugin %s does not registered: %s", plugin_path, err.Error())
		return
	}

	ex.serviceModules[serviceInfo.Name] = pl_service

	logs.Success("", "Service '%s' loaded", configService.ServiceName)
}
```

补写注释：

Service 插件的 `InitPlugin` 签名是 `func(ts any, moduleDir string, serviceConfig string) adaptix.PluginService`，第三个参数传 YAML 里的 `ServiceConfig`。它的 `AxFile` 允许为空（`!= ""` 才读取，读取失败也只记 Warn 不中止），注册走 `TsServiceReg`，实例存入 `ex.serviceModules`。三类插件共用同一套目录解析与 `plugin.Open` + `Lookup("InitPlugin")` 流程，差别只在第三个参数含义与后续注册函数。


## 2. 类型注册与 Extender 分发层（ts_plugins.go、ex_listener.go、ex_agent.go）

### TsListenerReg / TsAgentReg：类型名校验、水印映射与 Agent AxScript 加载（`AdaptixServer/core/server/ts_plugins.go` 第 13–34 行）

原文（[库内归档文件](../上游原文/AdaptixC2/AdaptixServer/core/server/ts_plugins.go)）：

```go
func (ts *Teamserver) TsListenerReg(listenerInfo extender.ListenerInfo) error {

	if listenerInfo.Type != "internal" && listenerInfo.Type != "external" {
		return errors.New("invalid listener type: must be internal or external")
	}

	if !isvalid.ValidSBNString(listenerInfo.Protocol) {
		return errors.New("invalid listener protocol (must only contain letters and numbers): " + listenerInfo.Protocol)
	}

	if !isvalid.ValidSBNString(listenerInfo.Name) {
		return errors.New("invalid listener name (must only contain letters and numbers): " + listenerInfo.Type)
	}

	if ts.listener_configs.Contains(listenerInfo.Name) {
		return fmt.Errorf("listener %v already exists", listenerInfo.Name)
	}

	ts.listener_configs.Put(listenerInfo.Name, listenerInfo)

	return nil
}
```

补写注释：

`TsListenerReg` 要求 `Type` 只能是 `internal` 或 `external`（BeaconHTTP 的 `config.yaml` 里 `listener_type: "external"`）；`Protocol` 和 `Name` 过 `ValidSBNString`（只允许字母数字等安全字符），且 `ts.listener_configs` 不能已有同名注册——注意第 24 行报错字符串里拼接的是 `listenerInfo.Type` 而非 `Name`，只是日志文案小瑕疵，不影响判断逻辑。校验通过后把 `ListenerInfo` 放入并发安全容器 `ts.listener_configs`（`TsListenerStart` 时按注册名 `listenerRegName` 从这里取）。

### TsAgentReg：水印表 wm_agent_types 与插件端 AxScript 装载（`AdaptixServer/core/server/ts_plugins.go` 第 46–66 行）

原文（[库内归档文件](../上游原文/AdaptixC2/AdaptixServer/core/server/ts_plugins.go)）：

```go
func (ts *Teamserver) TsAgentReg(agentInfo extender.AgentInfo) error {

	if ts.agent_configs.Contains(agentInfo.Name) {
		return fmt.Errorf("agent %v already exists", agentInfo.Name)
	}

	if !isvalid.ValidHex8(agentInfo.Watermark) {
		return fmt.Errorf("agent %s has invalid watermark %s... must be 8 digit hex value", agentInfo.Name, agentInfo.Watermark)
	}

	ts.wm_agent_types[agentInfo.Watermark] = agentInfo.Name
	ts.agent_configs.Put(agentInfo.Name, agentInfo)

	if ts.ScriptManager != nil && agentInfo.AX != "" {
		err := ts.TsAxScriptLoadAgent(agentInfo.Name, agentInfo.AX, agentInfo.Listeners)
		if err != nil {
			logs.Warn("", "Agent %s: AxScript load failed (commands will come from client): %v", agentInfo.Name, err)
		}
	}
	return nil
}
```

补写注释：

`TsAgentReg` 检查 `Name` 不重名、`Watermark` 过 `ValidHex8`（8 位十六进制），然后建立**水印→Agent 模块名**映射：`ts.wm_agent_types[agentInfo.Watermark] = agentInfo.Name`。监听器收到新心跳解析出 `agent_type`（Beacon 为 `be4c0149`）后，正是靠这张表找到该用哪个 Agent 插件创建实例。

若 `ScriptManager` 已初始化且 `AX` 非空，调 `ts.TsAxScriptLoadAgent` 把插件自带 `ax_config.axs` 加载进服务端 AxScript 引擎；加载失败只记 `Warn`（注释明确写 `commands will come from client`——客户端本地脚本兜底），不阻断插件注册。

### ExListenerCreate/Start/Stop/Pause/Resume：activeListeners 实例表增删差异（`AdaptixServer/core/extender/ex_listener.go` 第 5–79 行）

原文（[库内归档文件](../上游原文/AdaptixC2/AdaptixServer/core/extender/ex_listener.go)）：

```go
func (ex *AdaptixExtender) ExListenerCreate(listenerName string, configType string, config string, listenerCustomData []byte) (adaptix.ListenerData, []byte, error) {
	module, err := ex.getListenerModule(configType)
	if err != nil {
		return adaptix.ListenerData{}, nil, err
	}

	listener, listenerData, customData, err := module.Create(listenerName, config, listenerCustomData)
	if err != nil {
		return listenerData, customData, err
	}

	ex.activeListeners[listenerName] = listener

	return listenerData, customData, nil
}

func (ex *AdaptixExtender) ExListenerStart(listenerName string) error {
	listener, err := ex.getActiveListener(listenerName)
	if err != nil {
		return err
	}
	return listener.Start()
}

func (ex *AdaptixExtender) ExListenerEdit(listenerName string, config string) (adaptix.ListenerData, []byte, error) {
	listener, err := ex.getActiveListener(listenerName)
	if err != nil {
		return adaptix.ListenerData{}, nil, err
	}
	return listener.Edit(config)
}

func (ex *AdaptixExtender) ExListenerStop(listenerName string) error {
	listener, err := ex.getActiveListener(listenerName)
	if err != nil {
		return err
	}

	err = listener.Stop()
	delete(ex.activeListeners, listenerName)

	return err
}

func (ex *AdaptixExtender) ExListenerPause(listenerName string) error {
	listener, err := ex.getActiveListener(listenerName)
	if err != nil {
		return err
	}
	return listener.Stop()
}

func (ex *AdaptixExtender) ExListenerResume(listenerName string) error {
	listener, err := ex.getActiveListener(listenerName)
	if err != nil {
		return err
	}
	return listener.Start()
}

func (ex *AdaptixExtender) ExListenerGetProfile(listenerName string) ([]byte, error) {
	listener, err := ex.getActiveListener(listenerName)
	if err != nil {
		return nil, err
	}
	return listener.GetProfile()
}

func (ex *AdaptixExtender) ExListenerInternalHandler(listenerName string, data []byte) (string, error) {
	listener, err := ex.getActiveListener(listenerName)
	if err != nil {
		return "", err
	}
	return listener.InternalHandler(data)
}
```

补写注释：

`AdaptixExtender` 在类型注册表之外还维护一张**运行实例表** `ex.activeListeners`（键为监听器实例名 `listenerName`，如操作员起的 `http-443`，而非类型注册名 `BeaconHTTP`）：

- `ExListenerCreate`：按 `configType`（注册名）从 `listenerModules` 取模块，调 `module.Create(listenerName, config, listenerCustomData)` 得到 `listener` 实例（`pl_main.go` 的 `TransportHTTP`），**Create 阶段就放入 `activeListeners`**。
- `ExListenerStart` / `ExListenerResume`：调实例 `Start()`（`Resume` 就是再调一次 `Start`，因此插件 `Start` 必须支持重复启动新建 Gin router 与 `http.Server`——BeaconHTTP 的 `Start` 每次新建局部 `router`，满足这一点）。
- `ExListenerStop`：调实例 `Stop()` 后**从 `activeListeners` 删除**该实例名。
- `ExListenerPause`：**只调 `listener.Stop()`，不删除 `activeListeners` 中的键**，所以后续 `Resume` 才能通过 `getActiveListener` 找到同一个 `TransportHTTP` 结构体再次 `Start`。

`getListenerModule`/`getActiveListener` 的具体实现位于 `core/extender` 下未归档的辅助源码文件中，本篇不展开其内部锁细节；从本文件的调用签名可确认它们分别按模块注册名和实例名查表并在找不到时返回 error。`ExListenerEdit` 直接转发 `listener.Edit(config)`，`ExListenerGetProfile` 转发 `GetProfile()`，`ExListenerInternalHandler` 转发内部监听器的数据入口。

### ExAgentGenerate / ExAgentCreate / ExAgentGetExtender：三步 Agent 插件入口（`AdaptixServer/core/extender/ex_agent.go` 第 5–33 行）

原文（[库内归档文件](../上游原文/AdaptixC2/AdaptixServer/core/extender/ex_agent.go)）：

```go
func (ex *AdaptixExtender) ExAgentGenerate(agentName string, generateConfig adaptix.BuildProfile) ([]byte, string, error) {
	module, err := ex.getAgentModule(agentName)
	if err != nil {
		return nil, "", err
	}

	agentProfile, err := module.GenerateProfiles(generateConfig)
	if err != nil {
		return nil, "", err
	}

	return module.BuildPayload(generateConfig, agentProfile)
}

func (ex *AdaptixExtender) ExAgentCreate(agentName string, beat []byte) (adaptix.AgentData, adaptix.ExtenderAgent, error) {
	module, err := ex.getAgentModule(agentName)
	if err != nil {
		return adaptix.AgentData{}, nil, err
	}
	return module.CreateAgent(beat)
}

func (ex *AdaptixExtender) ExAgentGetExtender(agentName string) (adaptix.ExtenderAgent, error) {
	module, err := ex.getAgentModule(agentName)
	if err != nil {
		return nil, err
	}
	return module.GetExtender(), nil
}
```

补写注释：

`ExAgentGenerate` 串起载荷生成的两步：`module.GenerateProfiles(generateConfig)` 产出内嵌加密配置字节串 `agentProfile`，再传给 `module.BuildPayload(generateConfig, agentProfile)` 现场交叉编译并返回 `(载荷字节, 文件名/类型标识, error)`——这与第 2 篇分析过的 `BuildPayload` MinGW 编译链直接对上。

`ExAgentCreate` 把 `beat`（已由监听器用静态 `encrypt_key` 解密并剥去前 8 字节的水印与 agent_id 后的剩余字节）交给 `module.CreateAgent(beat)`，返回 `(AgentData, ExtenderAgent, error)`：前者是入库和同步给客户端的元数据，后者（即插件里的 `*ExtenderAgent`）作为该 Agent 专属的命令构造与任务解包接口保存在 `Agent.Extender` 字段里。`ExAgentGetExtender` 供服务端重启后从数据库恢复 Agent 时重新获取插件方法集。


## 3. 监听器业务生命周期与 REST 包装（ts_listeners.go、tc_listeners.go）

### TsListenerStart 前半：PRE 事件钩子、重复检查与 ExListenerCreate（`AdaptixServer/core/server/ts_listeners.go` 第 31–75 行）

原文（[库内归档文件](../上游原文/AdaptixC2/AdaptixServer/core/server/ts_listeners.go)）：

```go
func (ts *Teamserver) TsListenerStart(listenerName string, listenerRegName string, listenerConfig string, createTime int64, listenerWatermark string, listenerCustomData []byte) error {
	// --- PRE HOOK ---
	preEvent := &eventing.EventDataListenerStart{
		ListenerName: listenerName,
		ListenerType: listenerRegName,
		Config:       listenerConfig,
	}
	if !ts.EventManager.Emit(eventing.EventListenerStart, eventing.HookPre, preEvent) {
		if preEvent.Error != nil {
			return preEvent.Error
		}
		return fmt.Errorf("operation cancelled by hook")
	}
	// ----------------

	value, ok := ts.listener_configs.Get(listenerRegName)
	if !ok {
		return fmt.Errorf("listener %v does not register", listenerRegName)
	}
	listenerInfo, _ := value.(extender.ListenerInfo)

	if ts.listeners.Contains(listenerName) {
		return errors.New("listener already exists")
	}

	listenerData, customData, err := ts.Extender.ExListenerCreate(listenerName, listenerRegName, listenerConfig, listenerCustomData)
	if err != nil {
		return err
	}

	listenerData.Name = listenerName
	listenerData.RegName = listenerRegName
	listenerData.Data = listenerConfig
	listenerData.Type = listenerInfo.Type
	if listenerData.Protocol == "" {
		listenerData.Protocol = listenerInfo.Protocol
	}
	if listenerData.Watermark == "" {
		listenerData.Watermark = listenerWatermark
	}
	if createTime == 0 {
		listenerData.CreateTime = time.Now().Unix()
	} else {
		listenerData.CreateTime = createTime
	}
```

补写注释：

入口先发射 `EventListenerStart` 的同步 PRE 钩子（`EventManager.Emit`）：若返回 false（被脚本/插件钩子否决），有 `preEvent.Error` 返回该错误，否则返回 `operation cancelled by hook`。随后依次校验 `listenerRegName` 已注册、`listenerName`（实例名）不在 `ts.listeners` 中，再调 `ExListenerCreate` 生成实例。

`listenerData` 的 `Name`/`RegName`/`Data`（原始 JSON 配置串）/`Type` 由 Teamserver 强制覆写；若插件返回的 `Protocol` 或 `Watermark` 为空则回填默认值；`createTime` 为 0（新建）时取当前 Unix 秒，非 0（从数据库恢复）时保留原创建时间。

### TsListenerStart 后半：启动失败仍入库、同步客户端并返回 nil（`AdaptixServer/core/server/ts_listeners.go` 第 76–113 行）

原文（[库内归档文件](../上游原文/AdaptixC2/AdaptixServer/core/server/ts_listeners.go)）：

```go

	if !isvalid.ValidHex8(listenerData.Watermark) {
		if listenerData.Watermark != "" {
			logs.Error("", "Listener %s is invalid watermark. Set random...", listenerName)
		}
		listenerData.Watermark, _ = krypt.GenerateUID(8)
	}

	err = ts.Extender.ExListenerStart(listenerName)
	if err != nil {
		listenerData.Status = "Stopped"
		logs.Error("", "Listener %s created but failed to start: %s", listenerName, err.Error())
	} else {
		listenerData.Status = "Listen"
	}

	ts.listeners.Put(listenerName, listenerData)

	ts.wm_listeners[listenerData.Watermark] = []string{listenerName, listenerRegName}

	packet := CreateSpListenerStart(listenerData)
	ts.TsSyncAllClients(packet)

	ts.TsNotifyListenerStart(false, listenerName, listenerRegName)

	_ = ts.DBMS.DbListenerInsert(listenerData, customData)

	// --- POST HOOK ---
	postEvent := &eventing.EventDataListenerStart{
		ListenerName: listenerName,
		ListenerType: listenerRegName,
		Config:       listenerConfig,
	}
	ts.EventManager.EmitAsync(eventing.EventListenerStart, postEvent)
	// -----------------

	return nil
}
```

补写注释：

第 77–82 行检查 `Watermark`（监听器实例水印）是否为 8 位十六进制：不合法时若非空记一条错误日志，并用 `krypt.GenerateUID(8)` 重新生成。随后把 `listenerData.Watermark` 写入 `ts.wm_listeners[watermark] = [listenerName, listenerRegName]` 映射，供需要按监听器水印反查实例的链路使用。

**最关键的行为在第 84–112 行**：`ExListenerStart` 返回错误（例如 BeaconHTTP 在 500ms 内检测到端口绑定失败）时，代码只是把 `listenerData.Status` 设为 `"Stopped"` 并记日志，**没有 return err**；紧接着照常执行：
`ts.listeners.Put`（放进运行表）、更新 `wm_listeners`、`CreateSpListenerStart` 同步所有在线客户端、`TsNotifyListenerStart` 通知脚本事件、`DbListenerInsert` 写入数据库（错误被 `_ =` 忽略），发射异步 POST 钩子，最后第 112 行 `return nil`。
成功时状态设为 `"Listen"`。另外注意：即便插件 `Start()` 返回 nil，BeaconHTTP 自己的 `Active` 字段也在 `Start` 内部提前置了 true，真实监听状态以 `Status` 字段为准。

### TsListenerEdit：内存替换与通知，不自动重启监听器（`AdaptixServer/core/server/ts_listeners.go` 第 115–149 行）

原文（[库内归档文件](../上游原文/AdaptixC2/AdaptixServer/core/server/ts_listeners.go)）：

```go
func (ts *Teamserver) TsListenerEdit(listenerName string, listenerRegName string, listenerConfig string) error {
	value, ok := ts.listener_configs.Get(listenerRegName)
	if !ok {
		return fmt.Errorf("listener %v does not register", listenerRegName)
	}
	listenerInfo, _ := value.(extender.ListenerInfo)

	if !ts.listeners.Contains(listenerName) {
		return fmt.Errorf("listener '%v' does not exist", listenerName)
	}

	listenerData, customData, err := ts.Extender.ExListenerEdit(listenerName, listenerConfig)
	if err != nil {
		return err
	}

	listenerData.Name = listenerName
	listenerData.RegName = listenerRegName
	listenerData.Data = listenerConfig
	listenerData.Type = listenerInfo.Type
	if listenerData.Protocol == "" {
		listenerData.Protocol = listenerInfo.Protocol
	}

	ts.listeners.Put(listenerName, listenerData)

	packet := CreateSpListenerEdit(listenerData)
	ts.TsSyncAllClients(packet)

	ts.TsNotifyListenerStart(true, listenerName, listenerRegName)

	_ = ts.DBMS.DbListenerUpdate(listenerName, listenerConfig, customData)

	return nil
}
```

补写注释：

`TsListenerEdit` 调 `ExListenerEdit`（最终调 BeaconHTTP 的 `Edit`，只拷 9 个字段且只改内存 `Config`，见第 1 篇注释），随后更新 `listenerData` 并 `ts.listeners.Put` 覆盖，向客户端推送 `CreateSpListenerEdit`、发 `TsNotifyListenerStart(true, ...)` 通知并 `DbListenerUpdate` 落库。**整条链路没有调用 `listener.Stop()` 或 `listener.Start()`**：修改回调地址、URI、UA、自定义头等不会重建已运行的 HTTP 路由和监听 socket，也不会更新已经编译出去的载荷。

### TsListenerStop：ExListenerStop 后从运行表和数据库彻底删除（`AdaptixServer/core/server/ts_listeners.go` 第 151–192 行）

原文（[库内归档文件](../上游原文/AdaptixC2/AdaptixServer/core/server/ts_listeners.go)）：

```go
func (ts *Teamserver) TsListenerStop(listenerName string, listenerType string) error {
	// --- PRE HOOK ---
	preEvent := &eventing.EventDataListenerStop{
		ListenerName: listenerName,
		ListenerType: listenerType,
	}
	if !ts.EventManager.Emit(eventing.EventListenerStop, eventing.HookPre, preEvent) {
		if preEvent.Error != nil {
			return preEvent.Error
		}
		return fmt.Errorf("operation cancelled by hook")
	}
	// ----------------

	if !ts.listener_configs.Contains(listenerType) {
		return fmt.Errorf("listener %v does not exist", listenerType)
	}
	if !ts.listeners.Contains(listenerName) {
		return fmt.Errorf("listener '%v' does not exist", listenerName)
	}

	_ = ts.Extender.ExListenerStop(listenerName)

	ts.listeners.Delete(listenerName)

	packet := CreateSpListenerStop(listenerName)
	ts.TsSyncAllClients(packet)

	ts.TsNotifyListenerStop(listenerName, listenerType)

	_ = ts.DBMS.DbListenerDelete(listenerName)

	// --- POST HOOK ---
	postEvent := &eventing.EventDataListenerStop{
		ListenerName: listenerName,
		ListenerType: listenerType,
	}
	ts.EventManager.EmitAsync(eventing.EventListenerStop, postEvent)
	// -----------------

	return nil
}
```

补写注释：

`TsListenerStop` 与 Pause 的语义截然不同：先过 `EventListenerStop` PRE 钩子，校验注册类型与实例存在后，调 `_ = ts.Extender.ExListenerStop(listenerName)`（注意此处忽略了 `Stop()` 的返回错误，且 `ExListenerStop` 会同时把实例从 `activeListeners` 删除）。随后执行 `ts.listeners.Delete(listenerName)`（从运行表移除）、`CreateSpListenerStop` 同步客户端、`DbListenerDelete` 删数据库记录，最后返回 nil。

也就是说，在 AdaptixC2 里 REST 接口 `/listener/stop` 实际上是**销毁并删除监听器实例**（不可再 resume），而真正的“暂停监听端口但保留配置与实例”走的是 `TsListenerPause`/`TsListenerResume`（对应 REST `/listener/pause`、`/listener/resume`），暂停时数据库中 `ListenerStatus` 会被更新为 `Paused`（见下文 `RestoreData` 对 `Paused` 的处理）。

### TcListenerStart：REST 层把业务失败也包装成 HTTP 200 + ok 字段（`AdaptixServer/core/connector/tc_listeners.go` 第 21–47 行）

原文（[库内归档文件](../上游原文/AdaptixC2/AdaptixServer/core/connector/tc_listeners.go)）：

```go
type ListenerConfig struct {
	ListenerName string `json:"name"`
	ConfigType   string `json:"type"`
	Config       string `json:"config"`
}

func (tc *TsConnector) TcListenerStart(ctx *gin.Context) {
	var listener ListenerConfig
	err := ctx.ShouldBindJSON(&listener)
	if err != nil {
		_ = ctx.Error(errors.New("invalid listener"))
		return
	}

	if isvalid.ValidListenerName(listener.ListenerName) == false {
		ctx.JSON(http.StatusOK, gin.H{"message": "Invalid listener name", "ok": false})
		return
	}

	err = tc.teamserver.TsListenerStart(listener.ListenerName, listener.ConfigType, listener.Config, 0, "", nil)
	if err != nil {
		ctx.JSON(http.StatusOK, gin.H{"message": err.Error(), "ok": false})
		return
	}

	ctx.JSON(http.StatusOK, gin.H{"message": "Listener started", "ok": true})
}
```

补写注释：

`POST /listener/create` 对应的处理函数 `TcListenerStart` 绑定 JSON `{name, type, config}`，校验实例名 `ValidListenerName` 后调 `TsListenerStart(..., createTime=0, watermark="", customData=nil)`。只要 `TsListenerStart` 返回 `nil`，即使底层 BeaconHTTP 端口没绑上（`Status="Stopped"`），这里照样返回 HTTP 200 且 body 为 `{"message": "Listener started", "ok": true}`。只有参数绑定失败、实例名不合法、`TsListenerStart` 提前返回 error（如未注册、重名、PRE 钩子拦截、`Create` 配置校验失败）时 `ok` 才为 false（且业务失败也走 `http.StatusOK` + `ok:false` 而非 4xx）。自动化运维脚本若只看 HTTP 状态码或 `ok` 字段判断监听器存活，会漏掉启动失败的情况，必须再查 `listener/list` 的 `Status` 字段。


## 4. 管理端 HTTP 中间件、路由分组与 TLS 服务（connector.go）

### default404Middleware 与 NewTsConnector 的 Recovery 挂载（`AdaptixServer/core/connector/connector.go` 第 228–260 行）

原文（[库内归档文件](../上游原文/AdaptixC2/AdaptixServer/core/connector/connector.go)）：

```go
func default404Middleware(httpError profile.TsHttpError) gin.HandlerFunc {
	return func(c *gin.Context) {
		if len(c.Errors) > 0 && !c.Writer.Written() {
			for header, value := range httpError.Headers {
				c.Header(header, value)
			}
			c.String(httpError.Status, httpError.PageContent)
			c.Abort()
			return
		}

		c.Next()

		if len(c.Errors) > 0 && !c.Writer.Written() {
			for header, value := range httpError.Headers {
				c.Header(header, value)
			}
			c.String(httpError.Status, httpError.PageContent)
		}
	}
}

func NewTsConnector(ts Teamserver, tsProfile profile.TsProfile, httpServer profile.TsHttpServer) (*TsConnector, error) {
	gin.SetMode(gin.ReleaseMode)

	var connector = new(TsConnector)
	connector.Engine = gin.New()
	connector.Engine.Use(gin.Recovery())
	connector.teamserver = ts
	connector.Interface = tsProfile.Interface
	connector.Port = tsProfile.Port
	connector.Endpoint = tsProfile.Endpoint
	connector.Hash = krypt.SHA256([]byte(tsProfile.Password))
```

补写注释：

管理端与 Beacon 监听器不同：`NewTsConnector` 在 254–255 行创建 `gin.New()` 并**显式挂载了 `gin.Recovery()`**，所以管理 API panic 会被 Gin 捕获并返回 500，不会像 Beacon 监听器那样因未挂 Recovery 而让连接直接断开、无 HTTP 响应。管理端设置 `gin.SetMode(gin.ReleaseMode)` 关闭 Gin 调试路由打印。

`default404Middleware`（228–248）处理的是“已经被放进 `c.Errors` 的错误且响应尚未写出”：进入中间件时若已有错误（如前置校验中间件 `ctx.Error` 后 `Abort`）立即写自定义 404（`httpError.Status`/`Headers`/`PageContent`，默认就是 `profile.yaml` 里配的 `Server: AdaptixC2`、`Adaptix-Version: v1.2` 和 `404page.html`）；否则 `c.Next()` 放行后续 handler，返回后再检查一次 `len(c.Errors) > 0 && !c.Writer.Written()`。像 `TcListenerStart` 里 `ctx.ShouldBindJSON` 失败只调 `_ = ctx.Error(...)` 而没写 body，就会被这个中间件兜成带 `Adaptix-Version: v1.2` 头的自定义 404。

### 路由四分组：public、login、otp、api 与中间件挂载差异（`AdaptixServer/core/connector/connector.go` 第 282–353 行）

原文（[库内归档文件](../上游原文/AdaptixC2/AdaptixServer/core/connector/connector.go)）：

```go
	if httpServer.HTTP == nil {
		httpServer.HTTP = &profile.TsHTTPConfig{}
	}
	if httpServer.HTTP.MaxHeaderBytes == 0 {
		httpServer.HTTP.MaxHeaderBytes = 8192
	}
	if httpServer.HTTP.RequestTimeoutSec == 0 {
		httpServer.HTTP.RequestTimeoutSec = 300
	}
	if httpServer.HTTP.RequestTimeoutMessage == "" {
		httpServer.HTTP.RequestTimeoutMessage = "504 Gateway Timeout"
	}

	if httpServer.TLS == nil {
		httpServer.TLS = &profile.TsTLSConfig{}
	}
	if httpServer.TLS.MinVersion == "" {
		httpServer.TLS.MinVersion = "TLS1.2"
	}
	if httpServer.TLS.MaxVersion == "" {
		httpServer.TLS.MaxVersion = "TLS1.3"
	}

	connector.httpServer = &httpServer
	connector.dynamicEndpoints = make(map[string]gin.HandlerFunc)
	connector.dynamicPublicEndpoints = make(map[string]gin.HandlerFunc)

	httpCfg := *httpServer.HTTP
	httpErr := *httpServer.Error

	public_group := connector.Engine.Group(tsProfile.Endpoint)
	public_group.Use(limitTimeoutMiddleware(httpCfg), default404Middleware(httpErr))
	connector.publicGroup = public_group

	login_group := connector.Engine.Group(tsProfile.Endpoint)
	login_group.Use(limitTimeoutMiddleware(httpCfg), default404Middleware(httpErr))
	{
		login_group.POST("/login", connector.tcLogin)
		login_group.POST("/refresh", token.RefreshTokenHandler)
	}

	otp_group := connector.Engine.Group(tsProfile.Endpoint)
	otp_group.Use(connector.validateOTPMiddleware(), default404Middleware(httpErr))
	{
		otp_group.POST("/otp/upload/temp", connector.tcOTP_UploadTemp)
		otp_group.GET("/otp/download/sync", connector.tcOTP_DownloadSync)
		otp_group.GET("/connect", connector.tcConnectOTP)
		otp_group.GET("/channel", connector.tcChannelOTP)
	}

	api_group := connector.Engine.Group(tsProfile.Endpoint)
	api_group.Use(limitTimeoutMiddleware(httpCfg), token.ValidateAccessToken(), default404Middleware(httpErr))
	connector.apiGroup = api_group
	{
		api_group.POST("/sync", connector.tcSync)
		api_group.POST("/subscribe", connector.tcSubscribe)
		api_group.POST("/otp/generate", connector.tcOTP_Generate)

		api_group.GET("/listener/list", connector.TcListenerList)
		api_group.POST("/listener/create", connector.TcListenerStart)
		api_group.POST("/listener/edit", connector.TcListenerEdit)
		api_group.POST("/listener/stop", connector.TcListenerStop)
		api_group.POST("/listener/pause", connector.TcListenerPause)
		api_group.POST("/listener/resume", connector.TcListenerResume)

		api_group.GET("/agent/list", connector.TcAgentList)
		api_group.POST("/agent/generate", connector.TcAgentGenerate)
		api_group.POST("/agent/remove", connector.TcAgentRemove)

		api_group.POST("/agent/command/file", connector.TcAgentCommandFile)
		api_group.POST("/agent/command/execute", connector.TcAgentCommandExecute)
		api_group.POST("/agent/command/raw", connector.TcAgentCommandRaw)
```

补写注释：

默认参数：非 0 覆盖的 `MaxHeaderBytes` 默认 8192，`RequestTimeoutSec` 默认 300 秒，超时消息默认 `504 Gateway Timeout`；TLS `MinVersion` 默认 `TLS1.2`、`MaxVersion` 默认 `TLS1.3`（298–303 行；若 `profile.yaml` 显式写了其它合法值则用配置值）。

四个路由组都挂在 `tsProfile.Endpoint` 前缀下（默认 `/endpoint`）：
- `public_group`（312–314）：挂 `limitTimeoutMiddleware` 和 `default404Middleware`，供动态公共端点使用；
- `login_group`（316–321）：挂超时和 404 中间件，开放 `POST /login`（`tcLogin`）与 `POST /refresh`（JWT 刷新）；
- `otp_group`（323–330）：挂 `validateOTPMiddleware` 和 404 中间件（**未挂 `limitTimeoutMiddleware`**），提供一次性口令（OTP）模式的 `/otp/upload/temp`、`/otp/download/sync`、`/connect`、`/channel`（WebSocket/通道建立）；
- `api_group`（332–353 起）：挂 `limitTimeoutMiddleware`、`token.ValidateAccessToken()`（JWT 校验）和 `default404Middleware`，承载 `/sync`、`/subscribe`、`/listener/create|edit|stop|pause|resume`、`/agent/generate`、`/agent/command/execute` 等管理接口。

对比 Beacon 监听器（无 Recovery、无超时限制、TLS 最低 1.0）：管理端面向操作员客户端，安全基线明显收紧；但这两套指纹也完全不同，扫描侧看到 `Server: AdaptixC2` / `Adaptix-Version: v1.2` 或默认自签证书只说明管理端特征（且管理端证书通常由部署者自备，与 Beacon 运行时自签的 RSA2048 365 天证书不是同一张）。

### http.Server 字段映射与 ListenAndServeTLS 后的不可达发送（`AdaptixServer/core/connector/connector.go` 第 574–598 行）

原文（[库内归档文件](../上游原文/AdaptixC2/AdaptixServer/core/connector/connector.go)）：

```go
	server := &http.Server{
		Addr:           host,
		Handler:        tc.Engine,
		TLSConfig:      tlsConfig,
		ReadTimeout:    time.Duration(httpCfg.ReadTimeoutSec) * time.Second,
		WriteTimeout:   time.Duration(httpCfg.WriteTimeoutSec) * time.Second,
		IdleTimeout:    time.Duration(httpCfg.IdleTimeoutSec) * time.Second,
		MaxHeaderBytes: httpCfg.MaxHeaderBytes,
	}
	if httpCfg.ReadHeaderTimeoutSec > 0 {
		server.ReadHeaderTimeout = time.Duration(httpCfg.ReadHeaderTimeoutSec) * time.Second
	}
	server.SetKeepAlivesEnabled(!httpCfg.DisableKeepAlives)
	if httpCfg.EnableHTTP2 != nil && !*httpCfg.EnableHTTP2 {
		server.TLSNextProto = make(map[string]func(*http.Server, *tls.Conn, http.Handler))
	}

	err = server.ListenAndServeTLS(tc.Cert, tc.Key)
	//err := tc.Engine.RunTLS(host, tc.Cert, tc.Key)
	if err != nil {
		logs.Error("", "Failed to start HTTP Server: "+err.Error())
		return
	}
	*finished <- true
}
```

补写注释：

`http.Server` 直接由 `httpCfg.ReadTimeoutSec`/`WriteTimeoutSec`/`IdleTimeoutSec` 乘秒得到 `ReadTimeout`/`WriteTimeout`/`IdleTimeout`——若 `profile.yaml` 里这三项配为 0，字段就是 `0`，在 Go `net/http` 中表示**不限制超时**（区别于第 285–290 行只给中间件用的 `RequestTimeoutSec` 默认 300 秒兜底）。`MaxHeaderBytes` 非 0（默认 8192）；`ReadHeaderTimeoutSec > 0` 才单独设置 `ReadHeaderTimeout`；`DisableKeepAlives` 取反控制 `SetKeepAlivesEnabled`；`EnableHTTP2` 显式为 false 时置空 `TLSNextProto` 禁用 h2。

第 591–598 行：`ListenAndServeTLS` 正常或异常退出时，代码在 `if err != nil` 分支记录日志后**直接 `return`**；只有当 `err == nil` 才会执行第 597 行 `*finished <- true`——而 `ListenAndServeTLS` 正常关闭返回的是 `http.ErrServerClosed`（非 nil），正常运行中也永不返回 nil，因此 `*finished <- true` 实际上**不可达**。


## 5. 启动顺序、RestoreData 恢复与 stopped nil 通道（server.go）

### RestoreData 前半：从数据库恢复 Agents 与队列状态（`AdaptixServer/core/server/server.go` 第 81–130 行）

原文（[库内归档文件](../上游原文/AdaptixC2/AdaptixServer/core/server/server.go)）：

```go
func (ts *Teamserver) RestoreData() {
	var (
		ok  bool
		err error
	)

	ok = ts.DBMS.DatabaseExists()
	if !ok {
		return
	}

	logs.Info("", "Restore data from Database...")

	/// AGENTS
	countAgents := 0
	restoreAgents := ts.DBMS.DbAgentAll()
	for _, agentData := range restoreAgents {

		extenderAgent, err := ts.Extender.ExAgentGetExtender(agentData.Name)
		if err != nil {
			logs.Warn("   ", "Failed to get extenderAgent for agent %v (%v): %v", agentData.Id, agentData.Name, err.Error())
			continue
		}

		agent := &Agent{
			Extender:          extenderAgent,
			HostedTunnelData:  safe.NewSafeQueue(0x1000),
			HostedTasks:       safe.NewSafeQueue(0x100),
			HostedTunnelTasks: safe.NewSafeQueue(0x100),
			RunningTasks:      safe.NewMap(),
			RunningJobs:       safe.NewMap(),
			PivotParent:       nil,
			PivotChilds:       safe.NewSlice(),
			Tick:              false,
			Active:            true,
		}

		if agentData.Mark == "Terminated" {
			agent.Active = false
		}

		if agentData.Mark == "" {
			if !agentData.Async {
				agentData.Mark = "Disconnect"
			}
		}

		agent.SetData(agentData)
		ts.Agents.Put(agentData.Id, agent)

```

补写注释：

Teamserver 启动时从 SQLite 恢复运行时状态：先 `DatabaseExists()`，不存在直接返回。恢复 Agent 时按 `agentData.Name`（Agent 类型名）调 `ExAgentGetExtender` 拿插件方法集，新建 `Agent` 运行时结构体并分配并发安全队列/映射：`HostedTasks` 容量 0x100（256）、`HostedTunnelData` 容量 0x1000（4096），`Active` 默认 true；若数据库里 `Mark == "Terminated"` 则 `Active=false`（已终止的 Agent 不再被视为活跃）；若 `Mark == ""` 且非异步（`!Async`）则把 `Mark` 标成 `"Disconnect"`（重启后未重新心跳前显示断开）。随后 `SetData`、`Agents.Put`，并向在线客户端广播 `CreateSpAgentNew` 与脚本通知。注意恢复的 Agent **不重建原任务队列**（`RunningTasks` 为空 map），其后续 `LastTick`、任务状态以数据库和下一次真实心跳/回包刷新。

### RestoreData 后半：恢复监听器并对 Paused 状态补执行 Pause（`AdaptixServer/core/server/server.go` 第 149–180 行）

原文（[库内归档文件](../上游原文/AdaptixC2/AdaptixServer/core/server/server.go)）：

```go
	logs.Success("   ", "Restored %v listeners", ts.DBMS.DbTableCount("Listeners"))
	logs.Success("   ", "Restored %v screenshots", ts.DBMS.DbTableCount("Screenshots"))
	logs.Success("   ", "Restored %v downloads", ts.DBMS.DbTableCount("Downloads"))
	logs.Success("   ", "Restored %v credentials", ts.DBMS.DbTableCount("Credentials"))
	logs.Success("   ", "Restored %v targets", ts.DBMS.DbTableCount("Targets"))

	/// LISTENERS
	restoreListeners := ts.DBMS.DbListenerAll()
	for _, restoreListener := range restoreListeners {
		err = ts.TsListenerStart(restoreListener.ListenerName, restoreListener.ListenerRegName, restoreListener.ListenerConfig, restoreListener.CreateTime, restoreListener.Watermark, restoreListener.CustomData)
		if err != nil {
			logs.Error("", "Failed to restore listener %s: %s", restoreListener.ListenerName, err.Error())
		} else {
			value, ok := ts.listeners.Get(restoreListener.ListenerName)
			if ok {
				listenerData := value.(adaptix.ListenerData)

				if restoreListener.ListenerStatus == "Paused" && listenerData.Status == "Listen" {
					err = ts.Extender.ExListenerPause(restoreListener.ListenerName)
					if err != nil {
						logs.Error("", "Failed to pause restored listener %s: %s", restoreListener.ListenerName, err.Error())
					} else {
						listenerData.Status = "Paused"
						ts.listeners.Put(restoreListener.ListenerName, listenerData)
						packet := CreateSpListenerEdit(listenerData)
						ts.TsSyncAllClients(packet)
					}
				}
			}
		}
	}
}
```

补写注释：

第 149 行日志 `Restored %v listeners` 统计的是 `DbTableCount("Listeners")` 行数，但真正的监听器恢复循环在 155–179 行才开始（日志打印早于实际恢复动作，若后面 `TsListenerStart` 失败，这行 success 计数仍然照打）。循环里对每个数据库监听器记录调 `TsListenerStart(..., createTime, watermark, customData)`——注意走的是新建监听器路径：会触发 PRE/POST 事件钩子、调插件 `Create` 与 `Start`，并再次执行 `DbListenerInsert`。若原记录 `ListenerStatus == "Paused"` 且恢复后 `Status == "Listen"`，额外调一次 `ExListenerPause` 把刚启动的监听器停回暂停态并把状态改回 `"Paused"`。

另外，把 `customData` 非 nil 传进 `TsListenerStart`→`ExListenerCreate`→插件 `Create` 时，BeaconHTTP 的 `Create` 走的是 `customData != nil` 分支：直接 `json.Unmarshal(customData, &conf)` 而不重跑 `validConfig` 和请求/响应头规范化——这正是第 1 篇指出的“重启恢复绕过 `validConfig`”入口，恢复配置完全信任数据库里上次保存的 JSON。

### Teamserver.Start：stopped 声明为 nil channel 导致永久阻塞（`AdaptixServer/core/server/server.go` 第 182–231 行）

原文（[库内归档文件](../上游原文/AdaptixC2/AdaptixServer/core/server/server.go)）：

```go
func (ts *Teamserver) Start() {
	var (
		stopped chan bool
		err     error
	)

	interfaces, err := net.Interfaces()
	if err == nil {
		ts.Parameters.Interfaces = append(ts.Parameters.Interfaces, "0.0.0.0")
		for _, i := range interfaces {
			iAddrs, err := i.Addrs()
			if err == nil {
				for _, addr := range iAddrs {
					ipNet, ok := addr.(*net.IPNet)
					if ok {
						if ipNet.IP.To4() != nil {
							ts.Parameters.Interfaces = append(ts.Parameters.Interfaces, ipNet.IP.String())
						}
					}
				}
			}
		}
	}
	if len(ts.Parameters.Interfaces) == 0 {
		ts.Parameters.Interfaces = append(ts.Parameters.Interfaces, "0.0.0.0")
		ts.Parameters.Interfaces = append(ts.Parameters.Interfaces, "127.0.0.1")
	}

	ts.AdaptixServer, err = connector.NewTsConnector(ts, *ts.Profile.Server, *ts.Profile.HttpServer)
	if err != nil {
		logs.Error("", "Failed to init HTTP handler: "+err.Error())
		return
	}

	ts.Extender.LoadPlugins(ts.Profile.Server.Extenders)

	ts.TsAxScriptLoadFromProfile()

	go ts.AdaptixServer.Start(&stopped)
	logs.Success("", "Starting server -> https://%s:%v%s", ts.Profile.Server.Interface, ts.Profile.Server.Port, ts.Profile.Server.Endpoint)

	ts.RestoreData()
	logs.Success("", "The AdaptixC2 server is ready")

	go ts.TsAgentTickUpdate()

	<-stopped
	logs.Warn("", "Teamserver finished")
	os.Exit(0)
}
```

补写注释：

`Start` 顺序：收集本机 IPv4 接口地址填入 `Parameters.Interfaces`（供生成载荷时选回连地址）；`NewTsConnector` 建 Gin 引擎与路由；`ts.Extender.LoadPlugins(...)` 加载所有插件 `.so`；`TsAxScriptLoadFromProfile()` 加载全局脚本；然后 `go ts.AdaptixServer.Start(&stopped)` 起管理 HTTPS 服务。

**第 184 行 `stopped chan bool` 只声明未 `make`，值为 nil**（传给 `AdaptixServer.Start(&stopped)` 的是指向 nil channel 的指针，而那边发送条件本就不可达）。第 220 行启动 HTTP goroutine 后，主 goroutine 同步执行 `ts.RestoreData()`（所以恢复过程发生在 HTTP 管理端口已经开始监听之后——极端情况下客户端在 RestoreData 完成前就能登录并看到部分空状态），打印 `The AdaptixC2 server is ready`，启动 `TsAgentTickUpdate` 定时协程，然后在第 228 行 `<-stopped` **从 nil channel 永久阻塞**。这本身是常见的 Go 服务驻留写法（让主 goroutine 挂起不退出），但意味着管理端 `ListenAndServeTLS` 若意外失败返回，主 goroutine 也不会收到 `stopped` 信号而退出，进程会变成“主线程挂死、管理端口不可用、监听器可能仍在跑”的状态；第 230 行 `os.Exit(0)` 与第 597 行 `*finished <- true` 一样实际不可达。


## 6. SQLite 持久化参数与增量更新列（database.go、db_agents.go）

### SQLite 连接参数：WAL、NORMAL 同步与单连接串行化（`AdaptixServer/core/database/database.go` 第 19–59 行）

原文（[库内归档文件](../上游原文/AdaptixC2/AdaptixServer/core/database/database.go)）：

```go
func NewDatabase(dbPath string) (*DBMS, error) {
	var err error

	dbms := &DBMS{
		exists: true,
	}

	// Enable WAL mode and other performance optimizations via connection string
	connStr := dbPath + "?_journal_mode=WAL&_synchronous=NORMAL&_busy_timeout=10000&_cache_size=-64000"
	dbms.database, err = sql.Open("sqlite3", connStr)
	if err != nil {
		dbms.exists = false
	}

	if dbms.exists {
		dbms.database.SetMaxOpenConns(1)
		dbms.database.SetMaxIdleConns(1)

		err = dbms.DatabaseInit()
		if err != nil {
			dbms.exists = false
		}
	}

	if dbms.exists {
		dbms.prepareStatements()
	}

	return dbms, err
}

func (dbms *DBMS) prepareStatements() {
	var err error

	dbms.stmtAgentTick, err = dbms.database.Prepare(`UPDATE Agents SET LastTick = ? WHERE Id = ?;`)
	if err != nil {
		dbms.stmtAgentTick = nil
	}

	dbms.stmtConsoleInsert, err = dbms.database.Prepare(`INSERT INTO Consoles (AgentId, Packet) values(?,?);`)
	if err != nil {
```

补写注释：

数据库连接串开启 `_journal_mode=WAL`（写前日志，读写并发友好）、`_synchronous=NORMAL`（崩溃一致性略弱于 FULL 但吞吐高）、`_busy_timeout=10000`（锁等待 10 秒）、`_cache_size=-64000`（约 64 MiB 页缓存）。同时显式 `db.SetMaxOpenConns(1)`：把物理连接池限制为**1 条连接**，所有 SQL 写操作在同一连接上串行执行，配合 `10s` busy timeout 减少 `SQLITE_BUSY` 报错。预编译语句 `stmtAgentTick` 专门用于高频 `LastTick` 心跳落库更新。数据库文件默认落在服务端工作目录（`data/` 下），内含 Agent 会话密钥 `SessionKey` 与凭据表，属于高敏感资产。

### DbAgentUpdate / DbAgentTick：仅更新 9 列可变配置（`AdaptixServer/core/database/db_agents.go` 第 45–95 行）

原文（[库内归档文件](../上游原文/AdaptixC2/AdaptixServer/core/database/db_agents.go)）：

```go
func (dbms *DBMS) DbAgentUpdate(agentData adaptix.AgentData) error {
	ok := dbms.DatabaseExists()
	if !ok {
		return errors.New("database does not exist")
	}

	updateQuery := `UPDATE Agents SET Sleep = ?, Jitter = ?, Impersonated = ?, WorkingTime = ?, KillDate = ?, Tags = ?, Mark = ?, Color = ?, CustomData = ? WHERE Id = ?;`
	result, err := dbms.database.Exec(updateQuery, agentData.Sleep, agentData.Jitter, agentData.Impersonated, agentData.WorkingTime, agentData.KillDate,
		agentData.Tags, agentData.Mark, agentData.Color, agentData.CustomData, agentData.Id,
	)
	if err != nil {
		return err
	}
	rows, _ := result.RowsAffected()
	if rows == 0 {
		return fmt.Errorf("agent %s does not exist", agentData.Id)
	}
	return nil
}

func (dbms *DBMS) DbAgentDelete(agentId string) error {
	ok := dbms.DatabaseExists()
	if !ok {
		return errors.New("database does not exist")
	}

	deleteQuery := `DELETE FROM Agents WHERE Id = ?;`
	result, err := dbms.database.Exec(deleteQuery, agentId)
	if err != nil {
		return err
	}
	rows, _ := result.RowsAffected()
	if rows == 0 {
		return fmt.Errorf("agent %s does not exist", agentId)
	}
	return nil
}

func (dbms *DBMS) DbAgentTick(agentData adaptix.AgentData) error {
	ok := dbms.DatabaseExists()
	if !ok {
		return errors.New("database does not exist")
	}

	if dbms.stmtAgentTick != nil {
		_, err := dbms.stmtAgentTick.Exec(agentData.LastTick, agentData.Id)
		return err
	}
	_, err := dbms.database.Exec(`UPDATE Agents SET LastTick = ? WHERE Id = ?;`, agentData.LastTick, agentData.Id)
	return err
}
```

补写注释：

`DbAgentUpdate` 的 SQL 只 `SET` 九列：`Sleep, Jitter, Impersonated, WorkingTime, KillDate, Tags, Mark, Color, CustomData`（按 `Id` 定位，影响 0 行报错）。像 `SessionKey`、`InternalIP`、`Computer`、`Username`、`Process`、`Pid`、`Tid`、`ACP` 等由心跳创建时写入的字段**不会被这个 Update 覆盖**——这些字段只在 `DbAgentInsert`（新 Agent 首次上线，`INSERT OR IGNORE`）时写入一次。这意味着同一 `agent_id`（随机 32 位值，进程重启重新随机）若重新以不同主机信息上线而触发 Update，元数据更新范围是有限的。

`DbAgentTick`（83–95）只更新 `LastTick` 一列：优先走启动时预编译的 `stmtAgentTick`，未初始化时回退到普通 `Exec`。这也解释了高频心跳对 SQLite 的写入压力点集中在单行 `LastTick` 更新与 WAL 检查点。
