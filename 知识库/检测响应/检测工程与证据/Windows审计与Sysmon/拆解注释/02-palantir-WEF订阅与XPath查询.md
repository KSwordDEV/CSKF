# 02：Palantir WEF 订阅与 XPath 查询拆解

- 对应上游：`../上游原文/palantir-wef/wef-subscriptions/Process-Execution.xml`（提交 `c2b76fc16488afada5573cadf30de6376be51c2c`，MIT）
- 相关文件：同目录下 `Authentication.xml`、`Active-Directory.xml`、`Powershell.xml`

## 1. 订阅与 XPath 过滤：`Process-Execution.xml:2, 22-32`

- 第 2 行 `<SubscriptionId>Process-Execution</SubscriptionId>` 定义收集端订阅名称，第 32 行 `<LogFile>WEC-Process-Execution</LogFile>` 将收到的事件路由到自定义 WEC 通道，便于与默认 `ForwardedEvents` 分离治理。
- 第 22–25 行核心查询：
  - 第 23 行：`<Select Path="Security">*[System[(EventID=4688)]]</Select>`
  - 第 25 行：`<Select Path="Security">*[System[(EventID=4689)]]</Select>`

### 逐项注释
1. **转发不等于开启采集**：WEF 订阅中的 `<Select>` 只负责从源主机拉取或接收**已经产生**的事件；如果源主机没有通过 GPO/auditpol 开启 `Audit Process Creation` 与 `ProcessCreationIncludeCmdLine_Enabled = 1`，WEC 端要么收不到 `4688`，要么收到的事件缺少命令行。
2. **源端读取权限**：转发 `Security` 通道需要源主机本地 `Event Log Readers` 组包含 `NETWORK SERVICE`（由 WinRM 转发服务使用），否则订阅会静默失败且不转发安全日志。
3. **上游注释偏差核对**：第 24 行注释写作 `<!-- 4699: Process Terminated -->`，但第 25 行实际 XPath 查询的是正确的进程退出事件 `EventID=4689`（`4699` 实为计划任务删除事件）。静态审计第三方配置时应以实际 `<Select>` 表达式为准，不能仅看注释。

## 来源与证据状态

- 来源：`palantir/windows-event-forwarding` 提交 `c2b76fc16488afada5573cadf30de6376be51c2c`（MIT），取得日期 2026-12-21。
- 证据状态：静态 XML 阅读，未配置 WEC 服务器。
