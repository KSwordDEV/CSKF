# AWS SAM CLI 容器构建符号链接边界

公告：GHSL-2025-030_GHSL-2025-032_AWS_SAM_CLI；CVE-2025-3047、CVE-2025-3048。

sam build -u 扫描符号链接并将解析后的宿主路径挂载进容器，构建后复制又可能将链接目标作为普通文件留在缓存。

## 版本与证据

- 受影响/测试版本：测试 1.132.0 / Ubuntu 24.04.1；GHSA 表格分别列 1.98.0、1.9.0。
- 修复：主问题 1.133.0；缓存复制问题 1.134.0。
- 条件和缺口：主问题和两个防御纵深变体共一篇，不拆为三篇。需要 Docker 构建及相应宿主权限；公告声明变体不太可能可利用。
- PoC 状态：复现步骤/请求。GHSL 对三个问题分别列出准备、构建步骤与作者预期现象；需要 Docker，不含镜像。

正文中的请求、代码和观测来自上游报告。本库只做静态归档，没有启动目标、安装依赖或运行漏洞代码。

## 关联防护与回归资料

以下为机制层面的示例，不是本产品补丁。

- [路径边界检查示例](../../../../Web%E5%AE%89%E5%85%A8/%E8%B7%AF%E5%BE%84%E4%B8%8E%E6%96%87%E4%BB%B6%E5%8C%85%E5%90%AB/%E8%B7%AF%E5%BE%84%E4%BF%AE%E5%A4%8D%EF%BC%9A%E7%94%A8%E7%9C%9F%E5%AE%9E%E8%B7%AF%E5%BE%84%E4%B8%8E%E7%9B%AE%E5%BD%95%E7%9B%B8%E5%AF%B9%E5%85%B3%E7%B3%BB%E6%A3%80%E6%9F%A5%E4%B8%8B%E8%BD%BD%E8%BE%B9%E7%95%8C.md)

## 出处与代码定位

- GitHub Security Lab：[完整公告](https://securitylab.github.com/advisories/GHSL-2025-030_GHSL-2025-032_AWS_SAM_CLI/)；取得日期 2026-12-20；上游页面未提供统一修订号，以下 SHA-256 固定本次原 HTML。
- 原 HTML SHA-256：`841e1160dad71d54b872e34d357e27e728cbc9b0bb7d74f22327f9f732fe987a`。
- <https://github.com/aws/aws-sam-cli/security/advisories/GHSA-px37-jpqx-97q9>
- <https://github.com/aws/aws-sam-cli/security/advisories/GHSA-pp64-wj43-xqcr>
- <https://github.com/aws/aws-sam-cli/releases/tag/v1.132.0>
- <https://github.com/aws/aws-sam-cli/blob/f27174513ad44fec40d5cb0adcf39775202b0a7c/samcli/local/docker/container.py#L280-L296>
- <https://github.com/aws/aws-sam-cli/blob/f27174513ad44fec40d5cb0adcf39775202b0a7c/samcli/lib/build/build_strategy.py#L369>
- <https://github.com/aws/aws-sam-cli/blob/f27174513ad44fec40d5cb0adcf39775202b0a7c/samcli/local/docker/container.py#L178-L186>

已取得的维护者公告、修复或发行页面（上游地址）：

- <https://github.com/aws/aws-sam-cli/releases/tag/v1.134.0>

本说明由本库独立整理，采用 MIT；上游文章及维护者页面的再分发许可仍待核，不因项目代码许可而推定文章许可。
