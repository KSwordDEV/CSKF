# 为 System 7045 写服务路径候选规则

输入是 Windows `System` 通道中 Service Control Manager 的 7045 事件。后端需将 XML 的 Provider Name 映射为 `Provider_Name`、EventData 命名项映射为同名字段。Sysmon 事件 1 的 `Image` 与这里的 `ImagePath` 不可互换。

```yaml
title: Service Installed From User AppData Path
name: lab_service_userpath
status: experimental
logsource:
    product: windows
    service: system
detection:
    selection:
        # 同一 map 的三个条件是 AND；Provider 限定 7045 的事件语义。
        Provider_Name: 'Service Control Manager'
        EventID: 7045
        # 单引号 YAML 保留反斜杠；contains 在整个 ImagePath 字符串查子串。
        ImagePath|contains: '\AppData\'
    condition: selection
fields: [Computer, ServiceName, ImagePath, AccountName]
falsepositives: ['Approved per-user deployment or updater service']
level: medium
```

人工正样本：Provider_Name=`Service Control Manager`，EventID=7045，ImagePath=`C:\Users\lab\AppData\Local\Acme\worker.exe`。反样本：相同路径的 Sysmon EventID=1，或 7045 的路径是 `C:\Program Files\Acme\worker.exe`。已批准的 AppData 服务仍可能命中；`falsepositives` 是给分析员的说明，不会自动排除事件。路径可能只出现在参数中，需另行解析真正的可执行路径。

## 出处与证据状态
- https://github.com/SigmaHQ/sigma-specification/blob/main/specification/sigma-rules-specification.md — LogSource；Maps；Field Usage；FalsePositives
- https://docs.velociraptor.app/vql_reference/parsers/parse_evtx/ — 7045 示例展示 ImagePath、ServiceName、ServiceType

规则及中文注释为本项目编写，尚未在本机 Sigma 后端验证。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

使用兼容 Sigma 2.1.0 的后端，输入为完成字段映射的 System/Service Control Manager 7045 事件。这里只定义查询，不安装服务。

预期只有同时满足 Provider、7045 和 ImagePath 子串条件的记录成为待审候选。

## 本地参考原文

- Velociraptor解析Windows事件日志：全文已保存在本机 `知识库/参考资料/引用原文/本地阅读/Velociraptor解析Windows事件日志/原文.html`；许可未核实，未公开分发。
- [Sigma规则规范：全文](../../参考资料/引用原文/Sigma规则规范/原文.md)
