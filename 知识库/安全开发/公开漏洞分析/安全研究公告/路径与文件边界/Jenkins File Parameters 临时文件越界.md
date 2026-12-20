# Jenkins File Parameters 临时文件越界

公告：GHSL-2023-077_File_Parameters_Plugin；CVE-2023-32986。

StashedFileParameterValue 将参数名称用于临时目录下的文件路径，未校验目录遍历。具备 Job/Configure 并可执行任务的用户能控制写入位置和内容。

## 版本与证据

- 受影响/测试版本：<=285.v757c5b_67a_c25。
- 修复：285.287.v4b_7b_29d3469d。
- 条件和缺口：release 明确标记 SECURITY-3123；release 对应提交 4b7b29d3469dc020ec61a387c0c793c1f1ac31dd。
- PoC 状态：复现步骤/请求。GHSL 的 PoC 小节给出任务配置、参数构造和运行步骤。

正文中的请求、代码和观测来自上游报告。本库只做静态归档，没有启动目标、安装依赖或运行漏洞代码。

## 关联防护与回归资料

以下为机制层面的示例，不是本产品补丁。

- [路径边界检查示例](../../../../Web%E5%AE%89%E5%85%A8/%E8%B7%AF%E5%BE%84%E4%B8%8E%E6%96%87%E4%BB%B6%E5%8C%85%E5%90%AB/%E8%B7%AF%E5%BE%84%E4%BF%AE%E5%A4%8D%EF%BC%9A%E7%94%A8%E7%9C%9F%E5%AE%9E%E8%B7%AF%E5%BE%84%E4%B8%8E%E7%9B%AE%E5%BD%95%E7%9B%B8%E5%AF%B9%E5%85%B3%E7%B3%BB%E6%A3%80%E6%9F%A5%E4%B8%8B%E8%BD%BD%E8%BE%B9%E7%95%8C.md)

## 出处与代码定位

- GitHub Security Lab：[完整公告](https://securitylab.github.com/advisories/GHSL-2023-077_File_Parameters_Plugin/)；取得日期 2026-12-20；上游页面未提供统一修订号，以下 SHA-256 固定本次原 HTML。
- 原 HTML SHA-256：`ddec4885b6baa104af23d0d3d58837ddfa6851a2a6f0afe04c6ab2b72601e73b`。
- <https://github.com/jenkinsci/file-parameters-plugin/releases/tag/285.v757c5b_67a_c25>
- <https://github.com/jenkinsci/file-parameters-plugin/blob/0f64ebbfe209b89ece21e0c7a43678f2c4dd1f38/src/main/java/io/jenkins/plugins/file_parameters/StashedFileParameterValue.java#L52>
- <https://www.jenkins.io/security/advisory/2023-05-16/#SECURITY-3123>

已取得的维护者公告、修复或发行页面（上游地址）：

- <https://github.com/jenkinsci/file-parameters-plugin/releases/tag/285.287.v4b_7b_29d3469d>

本说明由本库独立整理，采用 MIT；上游文章及维护者页面的再分发许可仍待核，不因项目代码许可而推定文章许可。
