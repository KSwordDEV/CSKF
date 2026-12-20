# 比较两次构建 SBOM 的组件版本变化

Bash；CycloneDX CLI v0.27.2，安装后的可执行名为 cyclonedx。两个 JSON BOM 由同一生成器、相同范围和配置生成，且格式已校验；文件名由本地任务指定。

```bash
# from 在前、to 在后；方向决定新增与移除的含义。
before='release-before.cdx.json'
after='release-after.cdx.json'
# 明确输入 JSON；component-versions 报告新增、移除或修改的组件版本。
# 输出为 JSON 到标准输出，不覆盖原 BOM。
cyclonedx diff "$before" "$after" \
  --from-format json --to-format json \
  --component-versions --output-format json
```

差异可能来自生成器范围或标识变化，需先排除采集条件差异；此命令只报告 BOM 中的变化，不自行判定漏洞或恶意依赖。保存报告时同时登记两份 BOM 对应的构建与提交。

官方依据：[CycloneDX CLI v0.27.2 README — Diff Command](https://github.com/CycloneDX/cyclonedx-cli/blob/v0.27.2/README.md#diff-command)。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

在 Bash 中使用 CycloneDX CLI v0.27.2，输入为采集范围相同、已经校验的 before/after CycloneDX JSON BOM。

预期标准输出给出从旧版本到新版本的组件版本变更报告。本次未运行 CLI 或读取 BOM。

## 本地参考原文

- [CycloneDX命令行工具说明：全文](../../参考资料/引用原文/CycloneDX命令行工具说明/原文.md)
