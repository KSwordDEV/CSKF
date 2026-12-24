# 安全研究公告：公开漏洞根因与修复记录

实收 19 篇 GitHub Security Lab 独立公告（2023–2026），按注入、文件边界、反序列化和对象授权分类。每篇保留完整原 HTML、正文转换稿及选定维护者公告/修复页面；正文图件为 0。未执行任何 PoC。

补充维护者公告、修复提交、PR 与发行页共 35 份，合计 54 份上游 HTML 原件，另有相应转换稿；这些证据页不另计公告篇数。4 份修复提交页的 diff 表格转换提示合并单元格展平，原 HTML 保持不变。PR 页面和静态片段不代表完整补丁已离线配齐。

其中 14 篇的 GHSL 或维护者页面提供复现步骤、请求或脚本；2 篇只有部分示例，3 篇没有独立 PoC。这不代表 14 个离线自包含实验环境：外部依赖、可执行文件、容器镜像和服务端支架没有全部取得。公告不是教程章节，实收教程章数为 0。

全文再分发许可待核，原文、转换稿和补充证据只在本机保留，不随仓库公开。以下链接只指向本库独立说明；每篇说明列出公开上游出处与代码定位。测试版本不等于完整受影响范围，标签提交不等于修复提交。

- [act 制品服务器路径越界](%E8%B7%AF%E5%BE%84%E4%B8%8E%E6%96%87%E4%BB%B6%E8%BE%B9%E7%95%8C/act%20%E5%88%B6%E5%93%81%E6%9C%8D%E5%8A%A1%E5%99%A8%E8%B7%AF%E5%BE%84%E8%B6%8A%E7%95%8C.md)：GHSL-2023-004_act；修复 0.2.40。
- [Submarine YAML 实体反序列化](%E5%8F%8D%E5%BA%8F%E5%88%97%E5%8C%96/Submarine%20YAML%20%E5%AE%9E%E4%BD%93%E5%8F%8D%E5%BA%8F%E5%88%97%E5%8C%96.md)：GHSL-2023-015_Submarine；修复 0.8.0。
- [SRS 快照接口命令注入](%E6%B3%A8%E5%85%A5%E4%B8%8E%E6%89%A7%E8%A1%8C%E8%BE%B9%E7%95%8C/SRS%20%E5%BF%AB%E7%85%A7%E6%8E%A5%E5%8F%A3%E5%91%BD%E4%BB%A4%E6%B3%A8%E5%85%A5.md)：GHSL-2023-025_SRS；修复 5.0.157 / 6.0.48。
- [Jellyfin 编码器路径执行](%E6%B3%A8%E5%85%A5%E4%B8%8E%E6%89%A7%E8%A1%8C%E8%BE%B9%E7%95%8C/Jellyfin%20%E7%BC%96%E7%A0%81%E5%99%A8%E8%B7%AF%E5%BE%84%E6%89%A7%E8%A1%8C.md)：GHSL-2023-028_jellyfin；修复 10.8.13。
- [Redisson 服务端响应对象反序列化](%E5%8F%8D%E5%BA%8F%E5%88%97%E5%8C%96/Redisson%20%E6%9C%8D%E5%8A%A1%E7%AB%AF%E5%93%8D%E5%BA%94%E5%AF%B9%E8%B1%A1%E5%8F%8D%E5%BA%8F%E5%88%97%E5%8C%96.md)：GHSL-2023-053_Redisson；修复 3.22.0 提供限制能力，仍须按配置检查。
- [Jenkins File Parameters 临时文件越界](%E8%B7%AF%E5%BE%84%E4%B8%8E%E6%96%87%E4%BB%B6%E8%BE%B9%E7%95%8C/Jenkins%20File%20Parameters%20%E4%B8%B4%E6%97%B6%E6%96%87%E4%BB%B6%E8%B6%8A%E7%95%8C.md)：GHSL-2023-077_File_Parameters_Plugin；修复 285.287.v4b_7b_29d3469d。
- [TaxonWorks 自动补全 SQL 注入](%E6%B3%A8%E5%85%A5%E4%B8%8E%E6%89%A7%E8%A1%8C%E8%BE%B9%E7%95%8C/TaxonWorks%20%E8%87%AA%E5%8A%A8%E8%A1%A5%E5%85%A8%20SQL%20%E6%B3%A8%E5%85%A5.md)：GHSL-2023-140_TaxonWorks；修复 0.34.0。
- [NocoDB SQLite 元数据查询注入](%E6%B3%A8%E5%85%A5%E4%B8%8E%E6%89%A7%E8%A1%8C%E8%BE%B9%E7%95%8C/NocoDB%20SQLite%20%E5%85%83%E6%95%B0%E6%8D%AE%E6%9F%A5%E8%AF%A2%E6%B3%A8%E5%85%A5.md)：GHSL-2023-141_nocodb_nocodb；修复 0.111.0。
- [FarmBot tools API SQL 注入](%E6%B3%A8%E5%85%A5%E4%B8%8E%E6%89%A7%E8%A1%8C%E8%BE%B9%E7%95%8C/FarmBot%20tools%20API%20SQL%20%E6%B3%A8%E5%85%A5.md)：GHSL-2023-200_FarmBot_Web_App；修复 15.8.4。
- [Digdag 本地日志绝对路径读取](%E8%B7%AF%E5%BE%84%E4%B8%8E%E6%96%87%E4%BB%B6%E8%BE%B9%E7%95%8C/Digdag%20%E6%9C%AC%E5%9C%B0%E6%97%A5%E5%BF%97%E7%BB%9D%E5%AF%B9%E8%B7%AF%E5%BE%84%E8%AF%BB%E5%8F%96.md)：GHSL-2023-221_digdag；修复 0.10.5.1。
- [Meshery 排序字段 SQL 注入](%E6%B3%A8%E5%85%A5%E4%B8%8E%E6%89%A7%E8%A1%8C%E8%BE%B9%E7%95%8C/Meshery%20%E6%8E%92%E5%BA%8F%E5%AD%97%E6%AE%B5%20SQL%20%E6%B3%A8%E5%85%A5.md)：GHSL-2024-013_GHSL-2024-014_Meshery；修复 0.7.22。
- [Plenti 本地编辑接口文件写入与删除](%E8%B7%AF%E5%BE%84%E4%B8%8E%E6%96%87%E4%BB%B6%E8%BE%B9%E7%95%8C/Plenti%20%E6%9C%AC%E5%9C%B0%E7%BC%96%E8%BE%91%E6%8E%A5%E5%8F%A3%E6%96%87%E4%BB%B6%E5%86%99%E5%85%A5%E4%B8%8E%E5%88%A0%E9%99%A4.md)：GHSL-2024-297_GHSL-2024-298_plenti；修复 0.7.2。
- [AWS SAM CLI 容器构建符号链接边界](%E8%B7%AF%E5%BE%84%E4%B8%8E%E6%96%87%E4%BB%B6%E8%BE%B9%E7%95%8C/AWS%20SAM%20CLI%20%E5%AE%B9%E5%99%A8%E6%9E%84%E5%BB%BA%E7%AC%A6%E5%8F%B7%E9%93%BE%E6%8E%A5%E8%BE%B9%E7%95%8C.md)：GHSL-2025-030_GHSL-2025-032_AWS_SAM_CLI；修复 主问题 1.133.0；缓存复制问题 1.134.0。
- [Sentry 跨组织事件 IDOR](%E5%AF%B9%E8%B1%A1%E6%9D%83%E9%99%90%E4%B8%8E%E9%89%B4%E6%9D%83/Sentry%20%E8%B7%A8%E7%BB%84%E7%BB%87%E4%BA%8B%E4%BB%B6%20IDOR.md)：GHSL-2025-130_Sentry；修复 2026-01-02 PR 105601 合并；首个发行版待核。
- [Spree 游客地址归属错误](%E5%AF%B9%E8%B1%A1%E6%9D%83%E9%99%90%E4%B8%8E%E9%89%B4%E6%9D%83/Spree%20%E6%B8%B8%E5%AE%A2%E5%9C%B0%E5%9D%80%E5%BD%92%E5%B1%9E%E9%94%99%E8%AF%AF.md)：GHSL-2026-027_Spree；修复 4.10.3 / 5.0.8 / 5.1.10 / 5.2.7 / 5.3.2。
- [Wekan 跨看板自定义字段修改](%E5%AF%B9%E8%B1%A1%E6%9D%83%E9%99%90%E4%B8%8E%E9%89%B4%E6%9D%83/Wekan%20%E8%B7%A8%E7%9C%8B%E6%9D%BF%E8%87%AA%E5%AE%9A%E4%B9%89%E5%AD%97%E6%AE%B5%E4%BF%AE%E6%94%B9.md)：GHSL-2026-044_Wekan；修复 8.34。
- [Sylius LiveArg 地址 IDOR](%E5%AF%B9%E8%B1%A1%E6%9D%83%E9%99%90%E4%B8%8E%E9%89%B4%E6%9D%83/Sylius%20LiveArg%20%E5%9C%B0%E5%9D%80%20IDOR.md)：GHSL-2026-055_Sylius；修复 2.0.16 / 2.1.12 / 2.2.3。
- [Orchard GraphQL 单项内容授权缺失](%E5%AF%B9%E8%B1%A1%E6%9D%83%E9%99%90%E4%B8%8E%E9%89%B4%E6%9D%83/Orchard%20GraphQL%20%E5%8D%95%E9%A1%B9%E5%86%85%E5%AE%B9%E6%8E%88%E6%9D%83%E7%BC%BA%E5%A4%B1.md)：GHSL-2026-073_Orchard_CMS；修复 3.0.0；release/2.2 分支修复但发行版号未明。
- [graphql-ruby 异常路径放行 resolver](%E5%AF%B9%E8%B1%A1%E6%9D%83%E9%99%90%E4%B8%8E%E9%89%B4%E6%9D%83/graphql-ruby%20%E5%BC%82%E5%B8%B8%E8%B7%AF%E5%BE%84%E6%94%BE%E8%A1%8C%20resolver.md)：GHSL-2026-152_graphql-ruby；修复 2.6.6。

<!-- kb-navigation:start -->

- [反序列化/](反序列化/README.md)
- [对象权限与鉴权/](对象权限与鉴权/README.md)
- [注入与执行边界/](注入与执行边界/README.md)
- [路径与文件边界/](路径与文件边界/README.md)

<!-- kb-navigation:end -->
