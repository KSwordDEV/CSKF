# Payload 选择（R-MSF-05）

- 服务：Metasploit 载荷与 `exploit/multi/handler` ｜ 端口：`<LPORT>/tcp`（回连监听） ｜ 动作：按平台与架构选择 staged/stageless 载荷并配置与生成时一致的 handler ｜ 工具：`msfvenom`、`msfconsole`（`use`、`set`） ｜ 适用系统与版本：Linux 攻击机（Kali Rolling）；Metasploit Framework 6.5.x（核对版本 6.5.7-dev）；目标为 Linux/Windows 的 x64/x86 ｜ 前提：已确认目标平台与架构（Linux/Windows、x64/x86） ｜ 占位符：`<SESSION_ID>`、`<PAYLOAD>`、`<LHOST>`、`<LPORT>` ｜ 证据状态：靶场实测

## 列出可用载荷

`msfvenom -l payloads | grep linux/x64`
条件：需要查看指定平台/架构下所有载荷及其说明时使用。
作用：`-l payloads` 列出全部载荷，`grep linux/x64` 过滤出 Linux x64 条目。

## 与 handler 的对应关系

`use exploit/multi/handler`
条件：已生成载荷，需要配置对应的监听模块时使用。
作用：`use` 选中通用监听模块；其默认载荷是 `generic/shell_reverse_tcp`，必须先 `set PAYLOAD` 为与生成载荷相同的路径名。
`set PAYLOAD <PAYLOAD>`
条件：`<PAYLOAD>` 必须与 `msfvenom -p` 生成时的载荷路径完全一致，否则握不上。
作用：`set PAYLOAD` 指定 handler 使用的载荷，如 `linux/x64/shell_reverse_tcp`。
`set LHOST <LHOST>`
条件：`<LHOST>` 为攻击方可达地址。
作用：`set LHOST` 指定回连监听地址。
`set LPORT <LPORT>`
条件：`<LPORT>` 为本机空闲端口，与生成载荷时一致。
作用：`set LPORT` 指定回连监听端口。

## 预期输出与失败分支

- `msfvenom -l payloads | grep linux/x64` 输出形如 `linux/x64/meterpreter/reverse_tcp`（staged，`Inject the mettle server payload (staged)`）、`linux/x64/meterpreter_reverse_tcp`（stageless，`Run the Meterpreter / Mettle server payload (stageless)`）、`linux/x64/shell/reverse_tcp`（staged）、`linux/x64/shell_reverse_tcp`、`linux/x64/shell_bind_tcp` 及其描述。
- 命名规律：`shell_reverse_tcp` / `meterpreter_reverse_tcp` 为 **stageless**，单文件自带完整载荷，体积大；`shell/reverse_tcp` / `meterpreter/reverse_tcp` 为 **staged**，先发一个小 stager 再下载 stage；小空间利用用 staged，网络受限或需要单文件用 stageless。
- Meterpreter staged 载荷会话建立时会打印 `Sending stage (... bytes)`（Meterpreter 的 stage 交接，字节数随版本变化）。
- `shell` 得到的是原始命令 shell（`sessions -i <SESSION_ID> -c "id"` 可用，但没有 Meterpreter 扩展命令）；`meterpreter` 支持 `sysinfo`/`download`/`portfwd` 等。
- `bind_tcp` 目标监听、攻击方连接；`reverse_tcp` 目标回连攻击方，需要可达的 `<LHOST>`。
- `No payload configured, defaulting to php/meterpreter/reverse_tcp`：exploit 模块未设 PAYLOAD，按目标平台显式 `set PAYLOAD`。
- 会话建立但 `sessions -l` 类型是 `shell`：使用的是普通 shell 载荷，需要 Meterpreter 功能就换 `meterpreter` 载荷。

## 对应检测观测

- Meterpreter 的 stage 传输在文件下载/内存执行侧有观测；载荷字符串检测见 [检测观测.md](../../../检测响应/终端检测机制深挖/AMSI架构与绕过/README.md)。

## 来源与许可

- 载荷清单与行为来自 Metasploit Framework 6.5.x 靶场实测（核对版本 6.5.7-dev）；许可 BSD。
