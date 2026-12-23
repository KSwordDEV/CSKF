# recon-ng 工作区与模块化侦察（R-OSINT-11）

- 服务：recon-ng 命令行 OSINT 框架 ｜ 端口：不监听（除非启用相关服务） ｜ 动作：创建工作区、查询/加载模块、按需设置选项并运行侦察模块，最后导出数据库结果 ｜ 工具：recon-ng 5.1.2 ｜ 适用系统与版本：Kali GNU/Linux Rolling（WSL2） ｜ 前提：仅对授权目标使用；模块 market 需要联网安装，运行前确认模块会访问的外部服务和隐私影响 ｜ 占位符：`<WORKSPACE>`、`<DOMAIN>`、`<MODULE>`、`<RESOURCE_FILE>`、`<OUTPUT_FILE>` ｜ 证据状态：文档核对

## 工作区与启动

`recon-ng --version`
条件：需要确认本机 recon-ng 版本以及是否需要使用 v5 的 `workspace`/`modules` 命令语法时使用。
作用：本地输出 5.1.2；v4/v5 的模块市场和工作区语法不同，先确认版本再按对应帮助操作。
`recon-ng -w <WORKSPACE> --no-marketplace --no-version -r <RESOURCE_FILE>`
条件：需要离线或可复现地创建/复用工作区，并按资源文件执行一组 recon-ng 命令时使用；`<RESOURCE_FILE>` 应只含已确认的本地命令。
作用：本地以仅含 `exit` 的资源文件实测可创建工作区并干净退出；资源文件适合保存 `db insert`、`modules load` 等批处理命令，但真实模块运行前应先确认网络和授权。
`recon-ng -w <WORKSPACE> --no-marketplace --no-version`
条件：需要交互式进入工作区，手工执行 `marketplace search`、`modules load`、`options set`、`run` 和 `show` 时使用。
作用：启动交互式提示符；本地已验证可进入工作区并退出，当本机未安装模块时会提示 `No modules enabled/installed`，这不是工作区损坏。

## 模块查询与运行流程

`recon-ng -w <WORKSPACE> --no-marketplace --no-version -r <RESOURCE_FILE>`
条件：需要在资源文件中按顺序执行 `marketplace search dns`、`marketplace install <MODULE>`、`modules load <MODULE>`、`options set SOURCE <DOMAIN>`、`run`、`show hosts` 等命令时使用；这些是 recon-ng 交互命令，需先确认模块存在。
作用：本地仅验证资源文件入口与工作区退出；模块安装/查询和运行属于文档核对分支，marketplace 可用性和模块名称随版本变化，应按 `marketplace search` 实际结果填写。
`recon-ng -w <WORKSPACE> --no-marketplace --no-version -r <RESOURCE_FILE>`
条件：需要把上一轮查到的域名、IP 或联系人写入工作区数据库，再运行关联模块时使用；先用 `db schema`/`show` 查看表结构。
作用：资源文件中可用 `db insert` 导入记录；本地未执行真实 insert/run，相关表名、字段和模块选项应按当前版本 `help` 核对，避免编造字段。
`recon-ng -w <WORKSPACE> --no-marketplace --no-version -r <RESOURCE_FILE>`
条件：需要在运行后导出工作区结果（如 hosts、contacts、ports 表）供 jq/表格复核时使用；导出命令应在 recon-ng 提示符内使用 `spool` 或数据库查询/报告模块。
作用：本地未生成真实侦察数据，导出属于文档核对分支；可以用工作区 SQLite 数据库或模块报告功能导出，导出前检查是否含敏感记录。

## 预期输出与失败分支

- 本地已验证 `recon-ng --version`、无模块工作区启动/退出、资源文件 `-r` 执行与提示信息；marketplace 安装、模块运行、数据库写入和导出属于文档核对/未执行分支。
- 常见失败包括：marketplace 网络不可达或仓库变更、模块已弃用、缺少 API Key、工作区名称冲突、资源文件语法错误、目标无记录、模块直接访问目标触发限速、数据库权限或路径问题。
- recon-ng 的自动化结果依赖外部数据源，存在过时、误归属和重复；应使用 `show`/数据库记录模块来源，并用 WHOIS、DNS、CT 或原站点交叉验证。
- 不要将未授权目标或内部敏感实体放入公共模块；对渗透测试目标先确认 scope，不要在资源文件中保存真实密码或 API Key。

## 对应检测观测

- 目标侧会看到模块发起的 DNS/WHOIS/HTTP/API 请求，来源可能是 recon-ng 所在主机或第三方数据源；代理/出口日志可观察对多个 OSINT 平台的连续 API 调用。
- 防御方可监控公开数据的异常查询、子域名字典组合和证书透明度监控；若发现内部资产被外部情报平台收录，应检查历史 DNS、代码和邮件暴露。
- 调查者本机应保留工作区与资源文件的操作时间，报告中引用结果时记录模块名称、查询时间和原始响应来源。

## 来源与许可

- 项目自行补写，MIT 许可；在 Kali GNU/Linux Rolling（WSL2）本地安装的 recon-ng 5.1.2 上实测版本、工作区启动与资源文件退出；模块市场与联网模块按官方文档核对。
- recon-ng 按 GPLv3 发布，模块/数据源有各自条款；卡片不包含真实目标、真实工作区数据、API Key 或扫描输出。
- 相关：[SpiderFoot](SpiderFoot.md)、[Maltego](Maltego.md)、[数字取证](../../../README.md)。
