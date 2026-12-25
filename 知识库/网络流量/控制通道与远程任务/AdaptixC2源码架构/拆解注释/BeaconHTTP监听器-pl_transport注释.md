# 拆解注释 1：Beacon HTTP 监听器（pl_transport.go / pl_main.go / ax_config.axs）

本篇逐段注释 AdaptixC2 v1.2 中 Beacon HTTP 外部监听器的服务端插件实现：插件清单与 AxScript 表单默认值、`Create`/`Edit` 生命周期、`Start`/`Stop` 的 Gin 路由与 TLS/超时设置、`processRequest` 白名单与任务下发、`parseBeatAndData` 心跳解密与边界条件、`pageError` 响应。先读本篇可理解“Beacon 通过 HTTP 上线时服务端做了什么”。

## 原文件与行范围

| 上游原文件（仓库相对路径） | 固定提交 | 本篇引用行范围 | 库内原文 |
| --- | --- | --- | --- |
| `AdaptixServer/extenders/beacon_listener_http/config.yaml` | `e99535c9ef4642190f7ea125c2983d1611f1a3f3` | 1–7 | [原文](../上游原文/AdaptixC2/AdaptixServer/extenders/beacon_listener_http/config.yaml) |
| `AdaptixServer/extenders/beacon_listener_http/ax_config.axs` | `e99535c9ef4642190f7ea125c2983d1611f1a3f3` | 12–57、111–120、140–155 | [原文](../上游原文/AdaptixC2/AdaptixServer/extenders/beacon_listener_http/ax_config.axs) |
| `AdaptixServer/extenders/beacon_listener_http/pl_main.go` | `e99535c9ef4642190f7ea125c2983d1611f1a3f3` | 13–34、36–76、79–116、127–175、197–205 | [原文](../上游原文/AdaptixC2/AdaptixServer/extenders/beacon_listener_http/pl_main.go) |
| `AdaptixServer/extenders/beacon_listener_http/pl_transport.go` | `e99535c9ef4642190f7ea125c2983d1611f1a3f3` | 44–72、74–158、160–188、202–291、293–438、440–469、512–516 | [原文](../上游原文/AdaptixC2/AdaptixServer/extenders/beacon_listener_http/pl_transport.go) |

> 说明：下方代码块为上游原文逐字节摘录（未改动换行、缩进与拼写）；「补写注释」为本库补写的中文解释，与原文分开排布。全部内容仅静态阅读，未编译、未加载、未运行。


## 插件清单与界面默认值

### 监听器插件清单（`AdaptixServer/extenders/beacon_listener_http/config.yaml` 第 1–7 行）

原文（[库内归档文件](../上游原文/AdaptixC2/AdaptixServer/extenders/beacon_listener_http/config.yaml)）：

```yaml
extender_type: "listener"
extender_file: "listener_beacon_http.so"
ax_file: "ax_config.axs"

listener_name: "BeaconHTTP"
listener_type: "external"
protocol: "http"
```

补写注释：

- 第 1 行 `extender_type: "listener"` 决定服务端 `LoadPlugins` 走 `LoadPluginListener` 分支；第 2 行指定动态库文件名 `listener_beacon_http.so`（Linux/类 Unix 的 Go `plugin` 格式，Windows 服务端不支持加载 Go `plugin`）。
- 第 5–7 行定义注册名 `BeaconHTTP`、类型 `external`（走网络外部连接，区别于 SMB/TCP 内网转发或内部类型）与默认协议 `http`；TLS 开启时 `Create` 会把对外展示的协议改成 `https`。

### 创建表单默认值（端口、URI、UA、心跳头、密钥）（`AdaptixServer/extenders/beacon_listener_http/ax_config.axs` 第 12–57 行）

原文（[库内归档文件](../上游原文/AdaptixC2/AdaptixServer/extenders/beacon_listener_http/ax_config.axs)）：

```javascript
    let spinPortBind = form.create_spin();
    spinPortBind.setRange(1, 65535);
    spinPortBind.setValue(443);
    spinPortBind.setEnabled(mode_create)

    let labelCallback = form.create_label("Callback addresses:");
    let textCallback = form.create_list();
    textCallback.setButtonsEnabled(true);
    textCallback.addItem("address:port");

    let labelMethod = form.create_label("Method:");
    let comboMethod = form.create_combo();
    comboMethod.addItems(["POST", "GET"]);
    comboMethod.setEnabled(mode_create)

    let labelUri = form.create_label("URIs:");
    let textUri = form.create_list();
    textUri.setButtonsEnabled(true);
    textUri.addItems(["/api/v1/status", "/updates/check.php", "/content.html"]);

    let labelUserAgent = form.create_label("User-Agents:");
    let textUserAgent = form.create_list();
    textUserAgent.setButtonsEnabled(true);
    textUserAgent.addItem("Mozilla/5.0 (Windows NT 6.2; rv:20.0) Gecko/20121202 Firefox/20.0");

    let labelHB = form.create_label("Heartbeat Header:");
    let textlineHB = form.create_textline("X-Beacon-Id");

    let labelEncryptKey = form.create_label("Encryption key:");
    let textlineEncryptKey = form.create_textline(ax.random_string(32, "hex"));
    textlineEncryptKey.setEnabled(mode_create)
    let buttonEncryptKey = form.create_button("Generate");
    buttonEncryptKey.setEnabled(mode_create)

    let certSelector = form.create_selector_file();
    certSelector.setPlaceholder("SSL Certificate (optional, auto-generate if empty)");
    let keySelector = form.create_selector_file();
    keySelector.setPlaceholder("SSL Key (optional, auto-generate if empty)");
    let layout_group = form.create_vlayout();
    layout_group.addWidget(certSelector);
    layout_group.addWidget(keySelector);
    let panel_group = form.create_panel();
    panel_group.setLayout(layout_group);
    let ssl_group = form.create_groupbox("Use SSL (HTTPS)", true)
    ssl_group.setPanel(panel_group);
    ssl_group.setChecked(false);
```

补写注释：

- 默认端口 443，但第 57 行（见下段）SSL 分组默认不勾选：因此“端口像 HTTPS，默认流量却是明文 HTTP”，部署者只改勾选框才会进入 TLS。
- HTTP 方法可选 `POST` 或 `GET`（第 24 行），编辑态禁止改端口、方法与加密密钥（`setEnabled(mode_create)`）。
- 默认三条 URI `/api/v1/status`、`/updates/check.php`、`/content.html`、Firefox 20 on Windows 8（`NT 6.2`）UA、心跳头 `X-Beacon-Id`。这组静态值是默认配置的静态特征，部署时均可改。
- 第 41 行 `ax.random_string(32, "hex")` 在客户端 UI 侧生成 32 个小写十六进制字符（即 16 字节随机密钥的 hex 编码），对应服务端 `encrypt_key`。

### 页面模板与容器字段映射（`AdaptixServer/extenders/beacon_listener_http/ax_config.axs` 第 111–120 行）

原文（[库内归档文件](../上游原文/AdaptixC2/AdaptixServer/extenders/beacon_listener_http/ax_config.axs)）：

```javascript
    let textError = form.create_textmulti("<!DOCTYPE html>\n<html>\n<head>\n<title>ERROR 404 - Nothing Found</title>\n</head>\n<body>\n<h1 class=\"cover-heading\">ERROR 404 - PAGE NOT FOUND</h1>\n</div>\n</div>\n</div>\n</body>\n</html>");

    let layoutError = form.create_gridlayout();
    layoutError.addWidget(textError, 0, 0, 1, 1);

    let panelError = form.create_panel();
    panelError.setLayout(layoutError);

    // PAYLOAD
    let textPayload = form.create_textmulti("{\"status\": \"ok\", \"data\": \"<<<PAYLOAD_DATA>>>\", \"metrics\": \"sync\"}");
```

补写注释：

- `page-error` 默认是一段仿“404 页未找到”的自定义 HTML（非标准 nginx/IIS 页面）；`page-payload` 默认是 JSON 外壳 `{"status": "ok", "data": "<<<PAYLOAD_DATA>>>", "metrics": "sync"}`。
- 注意占位符 `<<<PAYLOAD_DATA>>>` 在服务端被替换为 **加密后的原始二进制字符串**，并不做 Base64 编码，所以响应体并不是真正的合法 JSON，只是“模板前后缀 + 原始密文字节”。客户端按字节偏移切出前后缀之外的部分，不关心外层是否是合法 JSON。

### 容器字段名与 JSON 字段一一对应（`AdaptixServer/extenders/beacon_listener_http/ax_config.axs` 第 140–155 行）

原文（[库内归档文件](../上游原文/AdaptixC2/AdaptixServer/extenders/beacon_listener_http/ax_config.axs)）：

```javascript
    container.put("port_bind",          spinPortBind);
    container.put("callback_addresses", textCallback);
    container.put("http_method",        comboMethod);
    container.put("uri",                textUri);
    container.put("user_agent",         textUserAgent);
    container.put("hb_header",          textlineHB);
    container.put("encrypt_key",        textlineEncryptKey);
    container.put("ssl",                ssl_group);
    container.put("ssl_cert",           certSelector);
    container.put("ssl_key",            keySelector);
    container.put("x-forwarded-for",    checkTrust);
    container.put("host_header",        textHostHeader);
    container.put("request_headers",    textRequestHeaders);
    container.put("server_headers",     textServerHeaders);
    container.put("page-error",         textError);
    container.put("page-payload",       textPayload);
```

补写注释：

- `container.put` 的键名就是 POST `/listener/create` 时 `config` JSON 里的字段名。例如 `hb_header`（不是 `parameter_name`）、`x-forwarded-for`、`page-error`、`page-payload`、`server_headers`（下划线）与 `response_headers`（内部 map）的区别都要注意。
- `ssl_cert`/`ssl_key` 对应证书与私钥内容字节；界面上另可填 `request_headers`/`server_headers` 多行文本。


## 插件入口、Create 与 Edit

### Teamserver 接口与 InitPlugin（`AdaptixServer/extenders/beacon_listener_http/pl_main.go` 第 13–34 行）

原文（[库内归档文件](../上游原文/AdaptixC2/AdaptixServer/extenders/beacon_listener_http/pl_main.go)）：

```go
type Teamserver interface {
	TsAgentIsExists(agentId string) bool
	TsAgentCreate(agentCrc string, agentId string, beat []byte, listenerName string, ExternalIP string, Async bool) (adaptix.AgentData, error)
	TsAgentProcessData(agentId string, bodyData []byte) error
	TsAgentSetTick(agentId string, listenerName string) error
	TsAgentGetHostedAll(agentId string, maxDataSize int) ([]byte, error)
}

type PluginListener struct{}

var (
	ModuleDir       string
	ListenerDataDir string
	Ts              Teamserver
)

func InitPlugin(ts any, moduleDir string, listenerDir string) adaptix.PluginListener {
	ModuleDir = moduleDir
	ListenerDataDir = listenerDir
	Ts = ts.(Teamserver)
	return &PluginListener{}
}
```

补写注释：

- 插件侧只声明自己用到的 5 个 Teamserver 方法（本地接口断言，Go 结构化类型）：查 agent 是否存在、创建 agent、投递数据、刷新心跳 tick、取待发任务。注释与正文其它部分提到的 `TsAgentCommand` 等不属于监听器插件直接调用的方法。
- 第 29–33 行 `InitPlugin` 把传入的 `ts any` 断言为 `Teamserver` 并存入包级全局变量 `Ts`，同时记录 `ModuleDir` 与 `ListenerDataDir`（证书目录的根路径来源）。包级全局变量意味着同一进程内该 `.so` 的所有监听器实例共享 `Ts`（`Ts` 本身相同所以通常无碍），但断言失败会直接 panic（服务端 `LoadPluginListener` 调用处未见 recover，仅类型签名匹配）。

### Create（新建分支）与请求/响应头解析（`AdaptixServer/extenders/beacon_listener_http/pl_main.go` 第 36–76 行）

原文（[库内归档文件](../上游原文/AdaptixC2/AdaptixServer/extenders/beacon_listener_http/pl_main.go)）：

```go
func (p *PluginListener) Create(name string, config string, customData []byte) (adaptix.ExtenderListener, adaptix.ListenerData, []byte, error) {
	var (
		listener     *Listener
		listenerData adaptix.ListenerData
		conf         TransportConfig
		customdData  []byte
		err          error
	)

	/// START CODE HERE

	if customData == nil {
		if err = validConfig(config); err != nil {
			return nil, listenerData, customdData, err
		}

		err = json.Unmarshal([]byte(config), &conf)
		if err != nil {
			return nil, listenerData, customdData, err
		}

		conf.RequestHeaders = strings.TrimRight(conf.RequestHeaders, " \n\t\r") + "\n"
		conf.RequestHeaders = strings.ReplaceAll(conf.RequestHeaders, "\n", "\r\n")

		conf.ResponseHeaders = make(map[string]string)
		headerLine := strings.Split(conf.Server_headers, "\n")
		for _, line := range headerLine {
			line = strings.TrimSpace(line)
			if line == "" {
				continue
			}

			parts := strings.SplitN(line, ":", 2)
			if len(parts) != 2 {
				continue
			}
			key := strings.TrimSpace(parts[0])
			value := strings.TrimSpace(parts[1])

			conf.ResponseHeaders[key] = value
		}
```

补写注释：

- `customData == nil` 表示首次新建：先 `validConfig` 校验，再反序列化 JSON。随后对 `RequestHeaders` 去尾部空白再补 `\n`，并把全部换行统一成 `\r\n`（CRLF），以匹配 WinINet `HttpSendRequestA` 的附加头格式。
- 第 61–75 行把 `Server_headers`（多行 `Key: Value` 文本）拆成 map：无冒号或拆不出两段（`len(parts) != 2`）的行被跳过；`key` 经 `TrimSpace` 后若为**空字符串**（例如一行以 `: value` 开头），仍会写入 `conf.ResponseHeaders[""] = value`，并不会跳过空 key；后续 Gin `c.Header("", value)` 对空 header 名的处理取决于 Gin/Go `net/http` 行为。

### Create（恢复分支 customData）与返回结构（`AdaptixServer/extenders/beacon_listener_http/pl_main.go` 第 79–116 行）

原文（[库内归档文件](../上游原文/AdaptixC2/AdaptixServer/extenders/beacon_listener_http/pl_main.go)）：

```go
	} else {
		err = json.Unmarshal(customData, &conf)
		if err != nil {
			return nil, listenerData, customdData, err
		}
	}

	transport := &TransportHTTP{
		GinEngine: gin.New(),
		Name:      name,
		Config:    conf,
		Active:    false,
	}

	listenerData = adaptix.ListenerData{
		BindHost:  transport.Config.HostBind,
		BindPort:  strconv.Itoa(transport.Config.PortBind),
		AgentAddr: strings.Join(conf.Callback_addresses, ", "),
		Status:    "Stopped",
	}

	if transport.Config.Ssl {
		listenerData.Protocol = "https"
	}

	var buffer bytes.Buffer
	err = json.NewEncoder(&buffer).Encode(transport.Config)
	if err != nil {
		return nil, listenerData, customdData, err
	}
	customdData = buffer.Bytes()

	listener = &Listener{transport: transport}

	/// END CODE HERE

	return listener, listenerData, customdData, nil
}
```

补写注释：

- `customData != nil` 是服务端重启后从数据库恢复监听器配置的路径（`customdData` 是 `Create` 末尾把最终 `TransportConfig` JSON 序列化后的字节）：此分支直接 `json.Unmarshal(customData, &conf)`，**不再执行 `validConfig`，也不再重新规范化 `RequestHeaders`/`ResponseHeaders`**，而是沿用上次入库时已处理好的值。
- 第 86–91 行 `TransportHTTP.GinEngine` 字段虽初始化为 `gin.New()`，但真正的路由引擎在 `TransportHTTP.Start` 里另建局部变量 `router`（`GinEngine` 字段实际未被 `Start` 使用）。
- 初始 `listenerData.Status` 固定为 `"Stopped"`，若 `Ssl` 为真则展示协议改为 `https`。

### Edit 白名单与限制（`AdaptixServer/extenders/beacon_listener_http/pl_main.go` 第 127–175 行）

原文（[库内归档文件](../上游原文/AdaptixC2/AdaptixServer/extenders/beacon_listener_http/pl_main.go)）：

```go
func (l *Listener) Edit(config string) (adaptix.ListenerData, []byte, error) {
	var (
		listenerData adaptix.ListenerData
		conf         TransportConfig
		customdData  []byte
		err          error
	)

	err = json.Unmarshal([]byte(config), &conf)
	if err != nil {
		return listenerData, customdData, err
	}

	/// START CODE HERE

	conf.RequestHeaders = strings.TrimRight(conf.RequestHeaders, " \n\t\r") + "\n"
	conf.RequestHeaders = strings.ReplaceAll(conf.RequestHeaders, "\n", "\r\n")

	l.transport.Config.Callback_addresses = conf.Callback_addresses
	l.transport.Config.UserAgent = conf.UserAgent
	l.transport.Config.Uri = conf.Uri
	l.transport.Config.ParameterName = conf.ParameterName
	l.transport.Config.TrustXForwardedFor = conf.TrustXForwardedFor
	l.transport.Config.HostHeader = conf.HostHeader
	l.transport.Config.RequestHeaders = conf.RequestHeaders
	l.transport.Config.WebPageError = conf.WebPageError
	l.transport.Config.WebPageOutput = conf.WebPageOutput

	listenerData = adaptix.ListenerData{
		BindHost:  l.transport.Config.HostBind,
		BindPort:  strconv.Itoa(l.transport.Config.PortBind),
		AgentAddr: strings.Join(l.transport.Config.Callback_addresses, ", "),
		Status:    "Listen",
	}
	if !l.transport.Active {
		listenerData.Status = "Closed"
	}

	var buffer bytes.Buffer
	err = json.NewEncoder(&buffer).Encode(l.transport.Config)
	if err != nil {
		return listenerData, customdData, err
	}
	customdData = buffer.Bytes()

	/// END CODE HERE

	return listenerData, customdData, nil
}
```

补写注释：

- `Edit` 只把 9 个字段从传入 JSON 拷贝到运行中的 `l.transport.Config`：回调地址列表、UA 列表、URI 列表、心跳头名、XFF 开关、Host 头列表、请求附加头、404 页、任务页模板。
- **不在拷贝范围内**的字段包括：`encrypt_key`、`http_method`、`host_bind`、`port_bind`、`ssl` 及证书、`server_headers`（响应头 map 不重算）。即便把新 JSON 序列化进了 `customdData` 返回给上层展示/入库，运行中监听器实际仍用旧值。
- 另外 `Edit` 只改 `l.transport.Config` 内存结构体：`processRequest` 每次从 `t.Config` 读 URI/UA/页面模板等所以热生效；但如果改 `Uri`/`ParameterName` 等，客户端载荷内嵌的旧 profile 不会自动更新，旧 agent 可能因 URI/头名/模板不匹配而失联（见 `Edit` 后 `ansOffset` 也不会在监听器侧重算——偏移在生成载荷时固化）。

### InternalHandler 空实现（`AdaptixServer/extenders/beacon_listener_http/pl_main.go` 第 197–205 行）

原文（[库内归档文件](../上游原文/AdaptixC2/AdaptixServer/extenders/beacon_listener_http/pl_main.go)）：

```go
func (l *Listener) InternalHandler(data []byte) (string, error) {
	var agentId = ""

	/// START CODE HERE

	/// END CODE HERE

	return agentId, nil
}
```

补写注释：

- Beacon HTTP 是外部直连型监听器，不通过 `TsListenerInteralHandler` 转发内部子 agent 流量，因此 `InternalHandler` 是空壳，直接返回空字符串和 `nil` 错误。内部链路代理（SMB/TCP pivot）走的是其它监听器/插件实现。


## HTTP 传输层：配置校验与服务端启动

### TransportConfig 字段与 JSON tag（`AdaptixServer/extenders/beacon_listener_http/pl_transport.go` 第 44–72 行）

原文（[库内归档文件](../上游原文/AdaptixC2/AdaptixServer/extenders/beacon_listener_http/pl_transport.go)）：

```go
type TransportConfig struct {
	HostBind           string   `json:"host_bind"`
	PortBind           int      `json:"port_bind"`
	Callback_addresses []string `json:"callback_addresses"`
	EncryptKey         string   `json:"encrypt_key"`

	Ssl         bool   `json:"ssl"`
	SslCert     []byte `json:"ssl_cert"`
	SslKey      []byte `json:"ssl_key"`
	SslCertPath string `json:"ssl_cert_path"`
	SslKeyPath  string `json:"ssl_key_path"`

	// Agent
	HttpMethod     string   `json:"http_method"`
	Uri            []string `json:"uri"`
	ParameterName  string   `json:"hb_header"`
	UserAgent      []string `json:"user_agent"`
	HostHeader     []string `json:"host_header"`
	RequestHeaders string   `json:"request_headers"`

	// Server
	ResponseHeaders    map[string]string `json:"response_headers"`
	TrustXForwardedFor bool              `json:"x-forwarded-for"`
	WebPageError       string            `json:"page-error"`
	WebPageOutput      string            `json:"page-payload"`

	Server_headers string `json:"server_headers"`
	Protocol       string `json:"protocol"`
}
```

补写注释：

- `ParameterName` 的 JSON tag 是 `hb_header`；`WebPageError`/`WebPageOutput` 分别是 `page-error`/`page-payload`；`Server_headers`（输入文本）与 `ResponseHeaders`（解析后的 map）分开。
- `EncryptKey` 以 hex 字符串存放，在 `parseBeatAndData` 中每次请求都 `hex.DecodeString` 一次。`SslCertPath`/`SslKeyPath` 带 `json:` tag，恢复时若从 `customData` 读入旧路径也不会在 `Create` 重算，直到下次 `Start` 重新赋值。

### validConfig 配置校验及其边界（`AdaptixServer/extenders/beacon_listener_http/pl_transport.go` 第 74–158 行）

原文（[库内归档文件](../上游原文/AdaptixC2/AdaptixServer/extenders/beacon_listener_http/pl_transport.go)）：

```go
func validConfig(config string) error {
	var conf TransportConfig
	err := json.Unmarshal([]byte(config), &conf)
	if err != nil {
		return err
	}

	if conf.HostBind == "" {
		return errors.New("HostBind is required")
	}

	if conf.PortBind < 1 || conf.PortBind > 65535 {
		return errors.New("PortBind must be in the range 1-65535")
	}

	if len(conf.Callback_addresses) == 0 {
		return errors.New("callback_servers is required")
	}
	for _, line := range conf.Callback_addresses {
		line = strings.TrimSpace(line)
		if line == "" {
			continue
		}

		host, portStr, err := net.SplitHostPort(line)
		if err != nil {
			return fmt.Errorf("Invalid address (cannot split host:port): %s\n", line)
		}

		port, err := strconv.Atoi(portStr)
		if err != nil || port < 1 || port > 65535 {
			return fmt.Errorf("Invalid port: %s\n", line)
		}

		ip := net.ParseIP(host)
		if ip == nil {
			if len(host) == 0 || len(host) > 253 {
				return fmt.Errorf("Invalid host: %s\n", line)
			}
			parts := strings.Split(host, ".")
			for _, part := range parts {
				if len(part) == 0 || len(part) > 63 {
					return fmt.Errorf("Invalid host: %s\n", line)
				}
			}
		}
	}

	if len(conf.Uri) == 0 {
		return errors.New("uri is required")
	}
	for _, uriLine := range conf.Uri {
		uriLine = strings.TrimSpace(uriLine)
		if uriLine == "" {
			continue
		}
		matched, err := regexp.MatchString(`^/[a-zA-Z0-9\.\=\-]+(/[a-zA-Z0-9\.\=\-]+)*$`, uriLine)
		if err != nil || !matched {
			return fmt.Errorf("uri invalid: %s", uriLine)
		}
	}

	if conf.HttpMethod == "" {
		return errors.New("http_method is required")
	}

	if conf.ParameterName == "" {
		return errors.New("hb_header is required")
	}

	if len(conf.UserAgent) == 0 {
		return errors.New("user_agent is required")
	}

	match, _ := regexp.MatchString("^[0-9a-f]{32}$", conf.EncryptKey)
	if len(conf.EncryptKey) != 32 || !match {
		return errors.New("encrypt_key must be 32 hex characters")
	}

	if !strings.Contains(conf.WebPageOutput, "<<<PAYLOAD_DATA>>>") {
		return errors.New("page-payload must contain '<<<PAYLOAD_DATA>>>' template")
	}

	return nil
}
```

补写注释：

- 校验项：绑定 IP 非空、端口 1–65535、`callback_addresses` 非空且每项非空行能 `net.SplitHostPort`（IPv4/IPv6 字面量或 253 字符以内、单段 1–63 字符的主机名）；`uri` 切片非空且非空行匹配 `^/[a-zA-Z0-9\.\=\-]+(/[a-zA-Z0-9\.\=\-]+)*$`（不允许 `?` 查询串、下划线 `_`、百分号编码或尾随斜杠）；方法非空；心跳头名非空；UA 非空；`encrypt_key` 必须严格匹配 `^[0-9a-f]{32}$`（仅小写 hex，32 字符即 16 字节）；模板必须含 `<<<PAYLOAD_DATA>>>`。
- 两个容易踩的边界：
  1. `http_method` 只校验非空，但 `Start` 只给 `"POST"` 和 `"GET"` 注册路由；若填 `"PUT"` 或小写 `"post"`，`validConfig` 通过，Gin 却不注册任何业务路由，所有请求落到 `NoRoute` 返回 404。
  2. `Uri`、`UserAgent`、`Callback_addresses` 只检查切片 `len > 0`，循环里对空白串 `continue`；若数组全是 `""` 也能通过校验，而运行时 `processRequest` 对所有请求判不匹配（`uriValid`/`uaValid` 恒 false），表现为监听器“已启动但全 404”。

### Start 前半段：Gin 引擎、中间件与 http.Server（`AdaptixServer/extenders/beacon_listener_http/pl_transport.go` 第 160–188 行）

原文（[库内归档文件](../上游原文/AdaptixC2/AdaptixServer/extenders/beacon_listener_http/pl_transport.go)）：

```go
func (t *TransportHTTP) Start(ts Teamserver) error {
	var err error = nil

	gin.SetMode(gin.ReleaseMode)
	router := gin.New()
	router.NoRoute(t.pageError)

	router.Use(func(c *gin.Context) {
		for header, value := range t.Config.ResponseHeaders {
			c.Header(header, value)
		}
		c.Next()
	})

	if t.Config.HttpMethod == "POST" {
		router.POST("/*endpoint", t.processRequest)
	} else if t.Config.HttpMethod == "GET" {
		router.GET("/*endpoint", t.processRequest)
	}

	t.Active = true

	t.Server = &http.Server{
		Addr:    fmt.Sprintf("%s:%d", t.Config.HostBind, t.Config.PortBind),
		Handler: router,
	}

	if t.Config.Ssl {
		fmt.Printf("   Started listener '%s': https://%s:%d\n", t.Name, t.Config.HostBind, t.Config.PortBind)
```

补写注释：

- 使用 `gin.New()` 且**只** `router.NoRoute(t.pageError)`，没有挂载 `gin.Recovery()`（对比管理端 `NewTsConnector` 有 `gin.Recovery()`）。`gin.New()` 本身不含 Recovery，因此 handler 内的 panic 不会被 Gin 捕获写 500，而是由 Go 标准库 `net/http` 每连接 defer recover 捕获后直接关闭该 TCP 连接（不返回 HTTP 响应）。
- 全局中间件对每个响应（包括业务 200 和 `pageError` 404）写入 `t.Config.ResponseHeaders` 里的键值。
- 第 174–178 行只按配置方法字符串精确匹配 `"POST"`/`"GET"` 注册通配路由 `/*endpoint`（匹配所有路径，真正的 URI 白名单在 `processRequest` 里判断）。
- 第 180 行在监听前就把 `t.Active = true`。第 182–185 行 `http.Server` 只设了 `Addr` 和 `Handler`：`ReadTimeout`、`ReadHeaderTimeout`、`WriteTimeout`、`IdleTimeout` 全为 0（不限制）。

### Start 后半段：证书、TLS 版本与 500ms 返回窗口（`AdaptixServer/extenders/beacon_listener_http/pl_transport.go` 第 202–268 行）

原文（[库内归档文件](../上游原文/AdaptixC2/AdaptixServer/extenders/beacon_listener_http/pl_transport.go)）：

```go
		if len(t.Config.SslCert) == 0 || len(t.Config.SslKey) == 0 {
			err = t.generateSelfSignedCert(t.Config.SslCertPath, t.Config.SslKeyPath)
			if err != nil {
				t.Active = false
				fmt.Println("Error generating self-signed certificate:", err)
				return err
			}
		} else {
			err = os.WriteFile(t.Config.SslCertPath, t.Config.SslCert, 0600)
			if err != nil {
				return err
			}
			err = os.WriteFile(t.Config.SslKeyPath, t.Config.SslKey, 0600)
			if err != nil {
				return err
			}
		}

		cert, err := tls.LoadX509KeyPair(t.Config.SslCertPath, t.Config.SslKeyPath)
		if err != nil {
			t.Active = false
			return fmt.Errorf("failed to load certificate: %v", err)
		}

		t.Server.TLSConfig = &tls.Config{
			Certificates: []tls.Certificate{cert},
			MinVersion:   tls.VersionTLS10,
			MaxVersion:   tls.VersionTLS13,
			CipherSuites: []uint16{
				tls.TLS_ECDHE_RSA_WITH_AES_128_GCM_SHA256,
				tls.TLS_ECDHE_RSA_WITH_AES_256_GCM_SHA384,
				tls.TLS_ECDHE_RSA_WITH_AES_128_CBC_SHA256,
				tls.TLS_ECDHE_RSA_WITH_AES_128_CBC_SHA,
				tls.TLS_ECDHE_RSA_WITH_AES_256_CBC_SHA,
				tls.TLS_RSA_WITH_AES_128_GCM_SHA256,
				tls.TLS_RSA_WITH_AES_256_GCM_SHA384,
				tls.TLS_RSA_WITH_AES_128_CBC_SHA256,
				tls.TLS_RSA_WITH_AES_128_CBC_SHA,
				tls.TLS_RSA_WITH_AES_256_CBC_SHA,
			},
		}

		go func() {
			err = t.Server.ListenAndServeTLS("", "")
			if err != nil && !errors.Is(err, http.ErrServerClosed) {
				fmt.Printf("Error starting HTTPS server: %v\n", err)
				return
			}
			t.Active = true
		}()

	} else {
		fmt.Printf("   Started listener '%s': http://%s:%d\n", t.Name, t.Config.HostBind, t.Config.PortBind)

		go func() {
			err = t.Server.ListenAndServe()
			if err != nil && !errors.Is(err, http.ErrServerClosed) {
				fmt.Printf("Error starting HTTP server: %v\n", err)
				return
			}
			t.Active = true
		}()
	}

	time.Sleep(500 * time.Millisecond)
	return err
}
```

补写注释：

- 若 SSL 开启且未提供证书/私钥字节，则在 `ListenerDataDir/<监听器名>/` 下自签生成证书并写盘；若用户提供了证书/私钥内容，则以 `0600` 权限写文件。第 226–242 行 TLS 配置 `MinVersion` 为 **TLS 1.0**（上限 TLS 1.3），并显式允许若干 CBC 与 RSA 密钥交换套件——这是 C2 载荷兼容优先的写法，与弱 TLS 合规扫描的冲突点也在这里。
- 第 161 行外层声明的 `err` 被闭包 goroutine（245、257 行）直接赋值，主 goroutine 睡眠 500ms 后返回 `err`（267 行），存在**数据竞争**（无 mutex/channel 同步）：
  - 若端口被占用等导致 `ListenAndServe*` 在 500ms 内返回非 `ErrServerClosed` 错误，外层返回的 `err` 恰好是非 nil，启动方收到失败；
  - 若失败发生在 500ms 之后，`Start` 已经返回 nil，监听器状态可能已被上层标为 `Listen` 而实际端口未在监听；
  - 若正常关闭 `http.ErrServerClosed`，goroutine 会跳过 return 执行第 250/262 行 `t.Active = true`，即关闭后 `Active` 又被置回 true。

### Stop：删除证书目录与 3 秒超时关闭（`AdaptixServer/extenders/beacon_listener_http/pl_transport.go` 第 270–291 行）

原文（[库内归档文件](../上游原文/AdaptixC2/AdaptixServer/extenders/beacon_listener_http/pl_transport.go)）：

```go
func (t *TransportHTTP) Stop() error {
	var (
		ctx          context.Context
		cancel       context.CancelFunc
		err          error = nil
		listenerPath       = ListenerDataDir + "/" + t.Name
	)

	ctx, cancel = context.WithTimeout(context.Background(), 3*time.Second)
	defer cancel()

	_, err = os.Stat(listenerPath)
	if err == nil {
		err = os.RemoveAll(listenerPath)
		if err != nil {
			return fmt.Errorf("failed to remove %s folder: %s", listenerPath, err.Error())
		}
	}

	err = t.Server.Shutdown(ctx)
	return err
}
```

补写注释：

- `Stop` 先检查并 `os.RemoveAll(ListenerDataDir + "/" + t.Name)` 删除该监听器存放自签证书的目录（这也是 `Stop` 可能返回非超时类错误的原因），然后用 3 秒 `context.WithTimeout` 调 `t.Server.Shutdown(ctx)` 优雅关闭 HTTP 服务。
- 注意 `Stop` 不修改 `t.Active = false`；而 `Create` 的 `Edit`/`listenerData.Status` 是根据 `l.transport.Active` 报 `"Closed"` 的（`pl_main.go:161`），上层状态最终由 `TsListenerStop` 或 `Edit` 重算。


## 请求处理、心跳解析与响应封装

### processRequest 主流程（`AdaptixServer/extenders/beacon_listener_http/pl_transport.go` 第 293–391 行）

原文（[库内归档文件](../上游原文/AdaptixC2/AdaptixServer/extenders/beacon_listener_http/pl_transport.go)）：

```go
func (t *TransportHTTP) processRequest(ctx *gin.Context) {
	var (
		ExternalIP   string
		err          error
		agentType    string
		agentId      string
		beat         []byte
		bodyData     []byte
		responseData []byte
	)

	// Validate URI against configured URIs (newline-separated)
	uriValid := false
	u, err := url.Parse(ctx.Request.RequestURI)
	if err == nil {
		for _, configUri := range t.Config.Uri {
			configUri = strings.TrimSpace(configUri)
			if configUri != "" && configUri == u.Path {
				uriValid = true
				break
			}
		}
	}
	if !uriValid {
		t.pageError(ctx)
		return
	}

	if len(t.Config.HostHeader) > 0 {
		requestHost := ctx.Request.Host
		hhValid := false
		for _, configHH := range t.Config.HostHeader {
			configHH = strings.TrimSpace(configHH)
			if configHH != "" && configHH == requestHost {
				hhValid = true
				break
			}
		}
		if !hhValid {
			t.pageError(ctx)
			return
		}
	}

	// Validate User-Agent against configured UAs (newline-separated)
	requestUA := ctx.Request.UserAgent()
	uaValid := false
	for _, configUA := range t.Config.UserAgent {
		configUA = strings.TrimSpace(configUA)
		if configUA != "" && configUA == requestUA {
			uaValid = true
			break
		}
	}
	if !uaValid {
		t.pageError(ctx)
		return
	}

	if t.Config.TrustXForwardedFor && ctx.Request.Header.Get("X-Forwarded-For") != "" {
		ExternalIP = ctx.Request.Header.Get("X-Forwarded-For")
	} else {
		ExternalIP = strings.Split(ctx.Request.RemoteAddr, ":")[0]
	}

	agentType, agentId, beat, bodyData, err = t.parseBeatAndData(ctx)
	if err != nil {
		goto ERR
	}

	if !Ts.TsAgentIsExists(agentId) {
		_, err = Ts.TsAgentCreate(agentType, agentId, beat, t.Name, ExternalIP, true)
		if err != nil {
			goto ERR
		}
	}

	_ = Ts.TsAgentSetTick(agentId, t.Name)

	_ = Ts.TsAgentProcessData(agentId, bodyData)

	responseData, err = Ts.TsAgentGetHostedAll(agentId, 0x1900000) // 25 Mb
	if err != nil {
		goto ERR
	} else {
		html := []byte(strings.ReplaceAll(t.Config.WebPageOutput, "<<<PAYLOAD_DATA>>>", string(responseData)))
		_, err = ctx.Writer.Write(html)
		if err != nil {
			t.pageError(ctx)
			return
		}
	}

	ctx.AbortWithStatus(http.StatusOK)
	return

ERR:
	t.pageError(ctx)
}
```

补写注释：

- 三道精确白名单：① `url.Parse(ctx.Request.RequestURI)` 后取 `u.Path` 与 `t.Config.Uri` 各 TrimSpace 非空项做**完全相等**比较（查询参数不影响 `u.Path` 匹配，但 `RequestURI` 非法则直接 404）；② 若配置了 `HostHeader`，用 `ctx.Request.Host`（含端口部分，若请求行带端口）与配置项精确相等，客户端 `ConnectorHTTP` 在非标准端口会自动补 `:port` 以对齐；③ `User-Agent` 精确相等。任一不过都走 `t.pageError`（自定义 404）。
- 第 352–356 行来源 IP：`TrustXForwardedFor` 为真且请求带 `X-Forwarded-For` 时直接采用头原值（可任意伪造，未校验代理来源）；否则取 `strings.Split(RemoteAddr, ":")[0]`——IPv6 地址形如 `[::1]:port`，按冒号切后第 0 段会变成 `"["`，IPv6 来源 IP 记录被截断。
- 第 363–368 行：若 `agentId` 尚不存在，调 `TsAgentCreate(agentType, agentId, beat, t.Name, ExternalIP, true)` 注册（`Async=true` 表示异步轮询型 agent）。若 `agentId` 已存在但 `agentType`（水印）对不上已有 agent 的类型，`TsAgentCreate` 不会被调用，后续 `TsAgentProcessData` 仍按 `agentId` 找原 agent 处理。
- 第 370、372 行 `_ =` **显式忽略** `TsAgentSetTick` 与 `TsAgentProcessData` 返回的 error：即便 body 用 SessionKey 解密失败、zlib 解压失败或任务帧格式错误，流程照样往下走并返回 HTTP 200 页面。这解释了“网络层看到大量 200，不代表任务指令成功执行”。
- 第 374 行单次最多取 `0x1900000`（26,214,400 字节 = 25 MiB，注释写 25 Mb）待发任务；第 378 行 `strings.ReplaceAll` 把 `WebPageOutput` 里所有占位符替换为密文字节串（`[]byte` 转 `string` 保留任意字节含 `0x00`），然后直接写入响应。
- 第 379 行 `ctx.Writer.Write(html)` 触发 Gin 隐式发送 HTTP 200 响应头；第 386 行 `ctx.AbortWithStatus(http.StatusOK)` 在已写 body 后只是中止后续 handler 链并尝试记状态码，不会把状态改成非 200。注意第 380–383 行若 `Write` 本身报错才调用 `t.pageError`（此时响应头往往已发出，补写 404 无效）。

### parseBeatAndData：心跳头解密与长度缺陷（`AdaptixServer/extenders/beacon_listener_http/pl_transport.go` 第 393–438 行）

原文（[库内归档文件](../上游原文/AdaptixC2/AdaptixServer/extenders/beacon_listener_http/pl_transport.go)）：

```go
func (t *TransportHTTP) parseBeatAndData(ctx *gin.Context) (string, string, []byte, []byte, error) {
	var (
		beat           string
		agentType      uint
		agentId        uint
		agentInfoCrypt []byte
		agentInfo      []byte
		bodyData       []byte
		err            error
	)

	params := ctx.Request.Header.Get(t.Config.ParameterName)
	if len(params) > 0 {
		beat = params
	} else {
		return "", "", nil, nil, errors.New("missing beat from Headers")
	}

	agentInfoCrypt, err = base64.StdEncoding.DecodeString(beat)
	if len(agentInfoCrypt) < 5 || err != nil {
		return "", "", nil, nil, errors.New("failed decrypt beat")
	}

	encKey, err := hex.DecodeString(t.Config.EncryptKey)
	if err != nil {
		return "", "", nil, nil, errors.New("failed decrypt beat")
	}
	rc4crypt, errcrypt := rc4.NewCipher(encKey)
	if errcrypt != nil {
		return "", "", nil, nil, errors.New("rc4 decrypt error")
	}
	agentInfo = make([]byte, len(agentInfoCrypt))
	rc4crypt.XORKeyStream(agentInfo, agentInfoCrypt)

	agentType = uint(binary.BigEndian.Uint32(agentInfo[:4]))
	agentInfo = agentInfo[4:]
	agentId = uint(binary.BigEndian.Uint32(agentInfo[:4]))
	agentInfo = agentInfo[4:]

	bodyData, err = io.ReadAll(ctx.Request.Body)
	if err != nil {
		return "", "", nil, nil, errors.New("missing agent data")
	}

	return fmt.Sprintf("%08x", agentType), fmt.Sprintf("%08x", agentId), agentInfo, bodyData, nil
}
```

补写注释：

- 心跳来自请求头 `t.Config.ParameterName`（默认 `X-Beacon-Id`），要求标准 Base64（`base64.StdEncoding`）编码。
- 第 412 行长度判断写的是 `len(agentInfoCrypt) < 5`，**只保证 ≥5 字节**；但第 427 行先读 `agentInfo[:4]` 再切掉 4 字节，第 429 行又读剩余部分的 `[:4]`，要安全执行必须至少 **8 字节**。因此攻击者或畸形客户端发送 Base64 解码后长度为 **5、6、7** 字节的密文，会通过第 412 行检查，并在第 429 行触发 `slice bounds out of range` panic。
- 结合上文 `router` 没有挂 `gin.Recovery()`，该 panic 由 Go `net/http` 连接级 recover 捕获，结果是**直接断开当前 TCP 连接、不返回任何 HTTP 响应**（客户端 `SendData` 的 `HttpSendRequestA` 失败并计一次重试）。相比之下 Base64 非法、密钥 hex 非法、RC4 构造失败（不会发生的合法长度）都会走 `ERR` 标签返回自定义 404。
- 正常布局：解密后前 4 字节为大端 `agent_type`（Beacon 固定水印 `0xbe4c0149`）、随后 4 字节为大端随机 `agent_id`，第 428/430 行把这两段切掉后，**剩余部分（`agentInfo[8:]`）作为 `beat` 传给 `TsAgentCreate`**——因此 `CreateAgent` 解析的第一个字段是 `sleep_delay` 而非 `agent_type`。
- 第 432 行 `io.ReadAll(ctx.Request.Body)` 无大小上限读取整个请求体，超大 POST body 可造成服务端内存消耗。

### 自签证书生成参数（`AdaptixServer/extenders/beacon_listener_http/pl_transport.go` 第 440–469 行）

原文（[库内归档文件](../上游原文/AdaptixC2/AdaptixServer/extenders/beacon_listener_http/pl_transport.go)）：

```go
func (t *TransportHTTP) generateSelfSignedCert(certFile, keyFile string) error {
	var (
		certData   []byte
		keyData    []byte
		certBuffer bytes.Buffer
		keyBuffer  bytes.Buffer
		privateKey *rsa.PrivateKey
		err        error
	)

	privateKey, err = rsa.GenerateKey(rand.Reader, 2048)
	if err != nil {
		return fmt.Errorf("failed to generate private key: %v", err)
	}

	serialNumberLimit := new(big.Int).Lsh(big.NewInt(1), 128)
	serialNumber, err := rand.Int(rand.Reader, serialNumberLimit)
	if err != nil {
		return fmt.Errorf("failed to generate serial number: %v", err)
	}

	template := x509.Certificate{
		SerialNumber: serialNumber,
		NotBefore:    time.Now(),
		NotAfter:     time.Now().Add(365 * 24 * time.Hour),

		KeyUsage:              x509.KeyUsageKeyEncipherment | x509.KeyUsageDigitalSignature,
		ExtKeyUsage:           []x509.ExtKeyUsage{x509.ExtKeyUsageServerAuth},
		BasicConstraintsValid: true,
	}
```

补写注释：

- RSA 2048 位、序列号 128 位随机数、有效期自当前时间起 365 天，KeyUsage 为数字签名+密钥加密、ExtKeyUsage 为 ServerAuth，BasicConstraintsValid 为真（未在摘录段内但紧随其后的 PEM 编码把证书与私钥落盘）。
- 模板本身（461–469 行）未填写 `Subject`（CN 为空，自签后 Issuer 与 Subject 均为空 DN），但紧随其后的 471–479 行会按 `HostBind` 设置 SAN：绑定为空/`0.0.0.0`/`::` 时 SAN 为 `localhost` 与 `127.0.0.1`、`::1`；绑定具体 IP 时写 IP SAN；绑定域名时写 `DNSNames` SAN。自签证书与私钥在 492、504 行以 `0644` 权限写盘（不同于用户提供证书分支的 `0600`）。客户端 `ConnectorHTTP` 在 `SendData` 中设置了忽略未知 CA、CN 不匹配、过期、吊销与错误用途的标志（`ConnectorHTTP.cpp:238`），所以自签证书不受信不影响默认 Beacon 连通；若换成严格校验证书链与主机名的第三方客户端直连则会校验失败。

### pageError：固定 404（`AdaptixServer/extenders/beacon_listener_http/pl_transport.go` 第 512–516 行）

原文（[库内归档文件](../上游原文/AdaptixC2/AdaptixServer/extenders/beacon_listener_http/pl_transport.go)）：

```go
func (t *TransportHTTP) pageError(ctx *gin.Context) {
	ctx.Writer.WriteHeader(http.StatusNotFound)
	html := []byte(t.Config.WebPageError)
	_, _ = ctx.Writer.Write(html)
}
```

补写注释：

- `pageError` 硬编码返回 HTTP 404，body 为配置的 `WebPageError`（默认仿 404 HTML），不设额外响应头（除 `Start` 全局中间件统一加的 `ResponseHeaders`）。
- 这与 `AdaptixServer/profile.yaml` 中管理端默认 `HttpServer.error` 的 `Server: AdaptixC2`、`Adaptix-Version: v1.2` 响应头不是同一套：那两个指纹头属于**管理端 API 的默认 404**（`default404Middleware`），Beacon 监听器默认响应头只有操作者在 `server_headers` 里填的内容（默认 `server_headers` 可在 `ax_config.axs` 中查看，未配置自定义时不会自动带 `Adaptix-Version`）。
