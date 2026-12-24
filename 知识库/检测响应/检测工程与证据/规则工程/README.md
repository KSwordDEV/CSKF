# 规则工程

本目录收录检测规则编写、对照、调优与回归的检查卡：覆盖 YARA 与 Suricata 规则结构、正常管理行为对照、误报处理与调优、覆盖矩阵、规则回归、告警到响应分流以及红队命令卡与检测入口的交叉索引。各卡按统一字段给出完整可复制命令、预期输出、失败判据、对应事件与日志字段、来源与许可；证据状态均为文档核对，未在本机实际部署规则引擎或 SIEM。

<!-- kb-navigation:start -->

- [YARA规则结构.md](YARA规则结构.md)
- [Suricata规则结构.md](Suricata规则结构.md)
- [正常行为对照.md](正常行为对照.md)
- [误报调优.md](误报调优.md)
- [覆盖矩阵.md](覆盖矩阵.md)
- [规则回归.md](规则回归.md)
- [告警到响应.md](告警到响应.md)
- [命令卡交叉索引.md](命令卡交叉索引.md)
- [Sigma规则结构.md](Sigma规则结构.md)
- [Sigma模板.md](Sigma模板.md)
- [ModSecurity与CRS.md](ModSecurity与CRS.md)

<!-- kb-navigation:end -->

补充卡片用途：[Sigma规则结构.md](Sigma规则结构.md) 讲规则顶层字段、选择段与条件运算符、v2.1.0 修饰符、后端字段映射与常见写法错误；[Sigma模板.md](Sigma模板.md) 提供按 Windows/Linux/PowerShell/DNS/CloudTrail 与 correlation 时间窗聚合分类的模板及正负测试样例；[ModSecurity与CRS.md](ModSecurity与CRS.md)（B-AUDIT-04）讲 ModSecurity SecRule 语法与阶段、CRS 版本/异常评分/阈值与排除、日志字段、误报定位与正负回归验证。
