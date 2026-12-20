# 检查 CloudTrail 是否选择了目标 S3 对象数据事件

```bash
# Bash；从台账填写 trail 名称或 ARN，区域必须是该 trail 的 home region。
trail_arn='arn:aws:cloudtrail:us-east-1:111122223333:trail/example-audit'
home_region='us-east-1'
# 读取基本或高级事件选择器；不启用新日志、不增加采集范围。
aws cloudtrail get-event-selectors --trail-name "$trail_arn" \
  --region "$home_region" --output json
# 与选择器分开确认实际投递状态；IsLogging=false 时，选择器存在也没有持续采集。
aws cloudtrail get-trail-status --name "$trail_arn" \
  --region "$home_region" --output json
```

基本选择器检查 `DataResources[].Type` 为 `AWS::S3::Object`、`Values` 的 ARN/前缀是否涵盖目标对象，以及 `ReadWriteType` 是否包括所需读或写操作。高级选择器逐组检查 `FieldSelectors`：`eventCategory=Data`、`resources.type=AWS::S3::Object`，并核对 `resources.ARN`、`eventName`、`readOnly` 等过滤条件是否排除了目标。一个高级选择器内字段条件共同约束事件，不同选择器可分别匹配。

CloudTrail Event history 的管理事件不能证明对象级访问已记录。即使选择器覆盖且 `IsLogging=true`，仍需在目标日志存储核对一条已知正常业务事件及投递延迟。命令只读取 trail；CloudTrail Lake 事件数据存储需另查其选择器，不能用此输出代替。数据事件另有费用，配置评审应估算量级。

依据：Amazon Web Services，[Logging data events](https://docs.aws.amazon.com/awscloudtrail/latest/userguide/logging-data-events-with-cloudtrail.html)，Logging data events with basic/advanced event selectors。2026-12-20 在线核对。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

在 Bash 中使用 AWS CLI v2，提供 trail ARN、home region，以及 cloudtrail:GetEventSelectors 与 GetTrailStatus 权限。命令读取 CloudTrail trail 的选择器和日志状态，不覆盖 CloudTrail Lake。本次未执行。

预期得到对象数据事件的覆盖条件和 IsLogging 状态，尚未检索真实对象访问事件。

## 本地参考原文

- AWSCloudTrail数据事件：全文已保存在本机 `知识库/参考资料/引用原文/本地阅读/AWSCloudTrail数据事件/原文.html`；许可未核实，未公开分发。
