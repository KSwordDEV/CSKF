# 01：`sysmon-modular` 规则组与 LSASS 访问配置

- 对应上游：
  - `../上游原文/sysmon-modular/1_process_creation/include_disable_windows_auditing.xml`（提交 `a45dedb13a43c0d8ea1fc6b580a0ac396fa74457`，MIT）
  - `../上游原文/sysmon-modular/10_process_access/include_lsass_access.xml`（同提交，MIT）

## 1. 审计篡改监控：`include_disable_windows_auditing.xml:1-20`

- 第 1 行声明 `<Sysmon schemaversion="4.90">`，第 3 行用 `<RuleGroup name="Mission-important Windows auditing changes" groupRelation="or">` 组织多个独立检测规则，第 4 行使用 `<ProcessCreate onmatch="include">` 显式保留命中的审计篡改命令。
- 第 15 行起通过 `<Rule groupRelation="and">` 组合：
  - `<OriginalFileName condition="is">wevtutil.exe</OriginalFileName>`
  - `<CommandLine condition="contains"> sl </CommandLine>` 与 `/e:false`

### 逐项注释
1. **为何优先匹配 `OriginalFileName`**：`OriginalFileName` 取自 PE 版本信息资源，而非磁盘文件名；即使攻击者将 `wevtutil.exe` 复制并重命名后执行，只要未篡改 PE 资源，该规则依然能命中。
2. **嵌套 `groupRelation` 的意义**：外层 `RuleGroup` 为 `or`（命中任一子规则即记录），内层 `Rule` 为 `and`（要求同时匹配程序原名和关闭日志参数），既防止单条件误报，又避免同一 `ProcessCreate` 下不同字段误交叉组合。

## 2. LSASS 进程访问监控：`include_lsass_access.xml:1-26`

- 第 1 行声明 `schemaversion="4.30"`，第 4 行 `<ProcessAccess onmatch="include">` 按多个 `<Rule>` 分别监控目标为 `C:\Windows\system32\lsass.exe`（第 7/11/15/19 行）或 `condition="image"` 为 `lsass.exe`（第 23 行）的访问。
- 关注的 `GrantedAccess` 掩码包括：`0x1FFFFF`（第 8 行，完整访问）、`0x1F1FFF`（第 12 行）、`0x1010`（第 16 行，`PROCESS_QUERY_LIMITED_INFORMATION | PROCESS_VM_READ`）、`0x143A`（第 20 行）。

### 工程注意
- 第 8 行上游注释明确提示 `Expect EDRs/AVs to also trigger this`：安全软件、系统服务与部分运维代理会高频打开 `lsass.exe` 句柄。部署 `ProcessAccess` 规则时必须配套维护精确的 `exclude` 白名单（限定签名与完整路径，切忌仅按进程名排除），否则会产生大量噪声或拖累终端性能。

## 来源与证据状态

- 来源：`olafhartong/sysmon-modular` 提交 `a45dedb13a43c0d8ea1fc6b580a0ac396fa74457`（MIT），取得日期 2026-12-21。
- 证据状态：静态 XML 配置阅读，未在本机加载 Sysmon 配置。
