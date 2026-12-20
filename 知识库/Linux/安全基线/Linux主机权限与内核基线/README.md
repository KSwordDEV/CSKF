# Linux主机权限与内核基线

Linux 权限、包与 sysctl 的 InSpec 断言。

这里是选定文件的离线副本，不是上游完整仓库。原文保持上游目录与字节。所收文件未运行，文中的结果属于上游陈述，不是本机验证。

## 本地索引

- [LICENSE](上游原文/LICENSE) — 10,142 字节
- [README.md](上游原文/README.md) — 1,425 字节
- [controls/os_spec.rb](上游原文/controls/os_spec.rb) — 11,198 字节
- [controls/package_spec.rb](上游原文/controls/package_spec.rb) — 3,804 字节
- [controls/sysctl_spec.rb](上游原文/controls/sysctl_spec.rb) — 16,396 字节
- [inspec.yml](上游原文/inspec.yml) — 1,237 字节
- [libraries/suid_blacklist.rb](上游原文/libraries/suid_blacklist.rb) — 2,046 字节
- [libraries/suid_check.rb](上游原文/libraries/suid_check.rb) — 728 字节

## 出处与范围

- 发布者与仓库：[dev-sec/linux-baseline](https://github.com/dev-sec/linux-baseline)。
- 上游固定提交：[`a9e6ad61d819c248bc2400d7750b3e2632dd0db2`](https://github.com/dev-sec/linux-baseline/tree/a9e6ad61d819c248bc2400d7750b3e2632dd0db2)。
- 原文件地址：在 `https://github.com/dev-sec/linux-baseline/blob/a9e6ad61d819c248bc2400d7750b3e2632dd0db2/` 后接本地索引中的原路径。
- 取得时间（UTC）：2026-12-20T09:30:48.718901+00:00。
- 许可核查：Apache-2.0；以库内保存的 LICENSE、NOTICE、COPYING 等原文件为准，不将 API 的 NOASSERTION 当成授权。
- 再分发状态：按上游许可保存；发布时须继续保留许可和署名，CC-BY-SA 材料不改标为 MIT。
- 图件：[图件说明](图件说明.md)，列出正文对应的离线原图与未取得项目。
- 校验：[SHA256SUMS.txt](SHA256SUMS.txt)；只列上游原文件，不把本库导读混作上游正文。
- 本次范围：Linux 权限、包与 sysctl 的 InSpec 断言。
- 排除：未选章节、构建依赖、Git 历史、大型二进制样本、镜像与模型；密码分析和密码保护破解主题、签名伪造、隐藏载荷、EDR 绕过与植入/凭据窃取实现不收。混篇命中排除主题则整件跳过。具体失败与跳过见工作区交接。
- 这些代码和配置可能依赖特定版本、系统权限与外部服务。适用条件和影响仍需阅读原文；归档不构成执行授权。

以上导读为本库补写；`上游原文/` 内为未经修改的第三方原件。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)
- [图件说明.md](图件说明.md)

<!-- kb-navigation:end -->
