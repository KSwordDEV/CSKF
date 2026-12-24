# 上游原文归档说明（ADCS_ESC）

本目录保存 ADCS ESC17 及 ESC9–16 补核所引用的 Certipy 源码与许可证副本，只用于离线核对与引用。取得日期 **2026-12-24**；未改写上游文件；所有文件均小于 5 MB。行号引用以固定提交下的原文件为准。

## 来源与固定提交

| 目录 | 发布者 / 仓库 | 固定提交 | 许可 | 选取范围与说明 |
| --- | --- | --- | --- | --- |
| `Certipy/` | ly4k/Certipy；https://github.com/ly4k/Certipy | `3ae34426c58d266a1979ff9607514c3d7fe1aa21`（提交时间 2026-07-30 00:26:45 UTC） | MIT（[LICENSE](Certipy/LICENSE)） | 选 `README.md`、`certipy/commands/find.py`、`certipy/commands/ca.py`、`certipy/lib/constants.py`、`LICENSE`。排除测试、其余命令模块、打包脚本与缓存。 |

## 文件说明

- `Certipy/README.md`：项目自述，声明支持 ESC1–ESC17（第 7、46 行）。
- `Certipy/certipy/commands/find.py`：模板与 CA 漏洞判定主体；`_determine_template_capabilities`、`get_template_vulnerabilities`、`get_ca_vulnerabilities`。
- `Certipy/certipy/commands/ca.py`：通过 RRP 读取 CA 配置，包括 `DisableExtensionList`。
- `Certipy/certipy/lib/constants.py`：`EnrollmentFlag`、`CertificateNameFlag` 与 EKU OID 名称表。
- `Certipy/LICENSE`：MIT 许可原文。

## 引用但未复制的公开材料

- Certipy Wiki 仓库 https://github.com/ly4k/Certipy.wiki，本地浅克隆核对到提交 `46d2e699cec578b7053d5db7fea8a00300a9e675`（2026-07-14）；`06-‐-Privilege-Escalation.md` 记载 ESC1–ESC17 的条件、利用概念与缓解。Wiki 仓库内没有独立 LICENSE 文件，因此只登记地址与提交，不复制正文；正文引用该页面时标为「文档核对」。
- 微软公开公告与博客（如 KB5014754、CVE-2024-49019、WSUS 相关研究）未抓取正文，只在主文注明需在写卡时对照官方公告。

## 校验

[SHA256SUMS.txt](SHA256SUMS.txt) 记录本目录 5 个归档文件的 SHA-256（不含本 README 与清单自身）。在 `上游原文` 目录执行：

```sh
sha256sum -c SHA256SUMS.txt
```

预期每行输出 `OK`。

## 引用与边界

- 本归档是静态资料；未安装或运行 Certipy，未向真实或仿真 CA 提交请求，未验证域控 `StrongCertificateBindingEnforcement` 或 WSUS 环境。
- 上游代码中出现的域、主机与账户示例均未照搬为操作步骤；本库示例只使用 `<CA_HOST>`、`<DOMAIN>`、`<TEMPLATE>` 等占位符与文档网段。
- 继承上游 MIT 许可；改用时保留版权与许可声明。
