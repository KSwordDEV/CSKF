# 为 4688 PowerShell 筛选规则写清 Sigma 字段前提

要求日志管线把事件号映射为 EventID，并保留 XML EventData 的 NewProcessName。后端若把进程路径归一成 Image，需要由转换管线显式映射；本例直接使用原始字段名。

```yaml
title: PowerShell Process In Security 4688 Lab
status: experimental
description: Select PowerShell launches for local audit review
logsource:
    product: windows
    service: security
    # 收集端先启用 Audit Process Creation；此字段只记录前提。
    definition: Requires 4688 events and NewProcessName mapping
detection:
    selection:
        EventID: 4688
        # 单引号内反斜杠按字面保存；endswith 避免固定安装目录。
        NewProcessName|endswith: '\powershell.exe'
    condition: selection
fields:
    - NewProcessName
falsepositives:
    - Normal administration scripts
level: informational
```

命中说明日志记录了 PowerShell 启动，正常管理脚本同样命中；pwsh.exe 不在本规则范围。definition 和 fields 不会自动开启采集、补齐字段或改变源日志。

官方依据：[Sigma Rule Specification — Log Source、Detection](https://sigmahq.io/sigma-specification/specification/sigma-rules-specification.html)、[Sigma Log Sources](https://sigmahq.io/docs/basics/log-sources.html)、[Windows 4688 字段](https://learn.microsoft.com/en-us/windows/security/threat-protection/auditing/event-4688)。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

此规则用于本地离线日志筛选实验，依赖 Sigma 转换器、目标后端映射管线和 Windows 4688 日志。EventID、NewProcessName 须按上述说明映射。本次未转换或部署规则。

字段映射正确时，预期筛出 powershell.exe 启动事件，作为待复核的执行记录。本次未运行规则。

## 本地参考原文

- [Sigma规则规范网页：全文](../../参考资料/引用原文/Sigma规则规范网页/原文.html)
- Windows进程创建审计事件：全文已保存在本机 `知识库/参考资料/引用原文/本地阅读/Windows进程创建审计事件/原文.html`；许可未核实，未公开分发。
- Sigma日志来源：全文已保存在本机 `知识库/参考资料/引用原文/本地阅读/Sigma日志来源/原文.html`；许可未核实，未公开分发。
