# 04：Sigma LSASS 进程访问跨源字段映射

- 对应上游：`../上游原文/sigma/rules/windows/process_access/proc_access_win_lsass_memdump.yml`（提交 `5ba74f214919cf937f1f1c37ea0044940913eca0`，DRL-1.1）

## 1. 日志源与核心条件：`proc_access_win_lsass_memdump.yml:19-50`

- 第 19–21 行：`logsource` 声明 `category: process_access`、`product: windows`，在 Sigma 转换后端（如 `pySigma`）默认映射到 Sysmon Event ID `10`（`Microsoft-Windows-Sysmon/Operational`）。
- 第 24 行：`TargetImage|endswith: '\lsass.exe'` 锁定被访问目标进程。
- 第 25 行起：`GrantedAccess|contains` 列举典型凭据转储访问掩码（如 `0x1038`、`0x1438`、`0x143a`、`0x1fffff` 等）。
- 第 35 行与第 46 行：`CallTrace|contains` / `CallTrace|contains|all` 检查触发 `OpenProcess` 时的调用栈特征（例如包含 `dbgcore.dll`、`dbghelp.dll` 或 `UNKNOWN` 未映射模块），用于识别通过转储库或无文件代码发起的内存读取。

### 工程注意
1. **Sysmon 采集前置**：该规则强依赖 Sysmon EID `10` 已在终端配置中 `include` 了对应 `TargetImage` 与 `GrantedAccess`；如果 Sysmon 配置未收集 `ProcessAccess`，SIEM 侧导入此 Sigma 规则将永远零命中。
2. **信噪比取舍**：规则文件中将部分高误报掩码（如 `0x1010`、`0x1410`）与特定系统服务访问行为做排除或注释处理，迁移至生产环境时需结合本地 EDR/杀软与运维代理进程持续调优。

## 来源与证据状态

- 来源：`SigmaHQ/sigma` 提交 `5ba74f214919cf937f1f1c37ea0044940913eca0`（DRL-1.1），取得日期 2026-12-21。
- 证据状态：静态 YAML 规则阅读，未在 SIEM 执行转换或回放测试。
