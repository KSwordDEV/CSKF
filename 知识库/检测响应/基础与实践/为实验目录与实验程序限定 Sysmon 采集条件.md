# 为实验目录与实验程序限定 Sysmon 采集条件

配置限定一个实验程序和实验目录的 Sysmon 采集范围，不包含安装或应用命令。先在隔离机用目标二进制的 sysmon64 -s 核对支持的字段和 schema；此处 4.82 来自本次核对的官方页面示例，不能与二进制版本号混用。

```xml
<Sysmon schemaversion="4.82">
  <EventFiltering>
    <!-- 分组显式写 or；每种事件只放一个字段条件，便于判断命中范围。 -->
    <RuleGroup name="LabOnly" groupRelation="or">
      <ProcessCreate onmatch="include">
        <!-- Image 是完整进程映像路径；不要把 CommandLine 中的文本当作同一字段。 -->
        <Image condition="is">C:\Lab\DemoApp.exe</Image>
      </ProcessCreate>
      <NetworkConnect onmatch="include">
        <!-- 事件 3 默认关闭；本配置只为指定映像留下连接事件。 -->
        <Image condition="is">C:\Lab\DemoApp.exe</Image>
      </NetworkConnect>
      <FileCreate onmatch="include">
        <!-- 末尾反斜杠限定目录边界，避免顺带匹配 C:\LabOutput-Old。 -->
        <TargetFilename condition="begin with">C:\LabOutput\</TargetFilename>
      </FileCreate>
    </RuleGroup>
  </EventFiltering>
</Sysmon>
```

第一、二项分别产生事件 1、3；第三项可记录任意进程对实验目录的创建或覆盖，关联时再按 ProcessGuid 核对。没有定义其他事件的过滤策略，不把此文件称为完整生产采集基线。应用配置会改变主机采集范围，应先导出现有配置再合并，不能直接覆盖生产策略。该配置不启用删除文件归档、不阻断操作、不运行 DemoApp。

依据：[Sysmon — Configuration files、Event filtering entries、Event ID 3/11](https://learn.microsoft.com/en-us/sysinternals/downloads/sysmon)。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

准备隔离 Windows 实验机及支持 schema 4.82 的 Sysmon，先用 -s 复核，再填写实验程序和输出目录的绝对路径。依据为 2026-12-15 的 Sysmon 官方页，页面当前支持 Windows 11+、Server 2019+。本次只保存 XML；将来应用配置会改变遥测范围并增加日志。

预期捕获限定的事件 1/3/11。本次未安装 Sysmon、加载配置或运行程序。

相关阅读：

- [用主机与 ProcessGuid 关联离线 Sysmon 进程及文件事件](用主机与%20ProcessGuid%20关联离线%20Sysmon%20进程及文件事件.md)

## 本地参考原文

- [SysinternalsSysmon说明：全文](../../参考资料/引用原文/SysinternalsSysmon说明/原文.html)
