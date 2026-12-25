# 来源说明：AdaptixC2 源码架构

对应专题：[AdaptixC2 源码架构拆解](../../../网络流量/控制通道与远程任务/AdaptixC2源码架构/README.md)（库内目录 `知识库/网络流量/控制通道与远程任务/AdaptixC2源码架构/`）。上游仓库 <https://github.com/Adaptix-Framework/AdaptixC2>，固定提交 `e99535c9ef4642190f7ea125c2983d1611f1a3f3`（提交者时间 `2026-09-24T22:01:37Z`，合并 PR #379 `fix-beacon-jitter-units`），版本标识 `v1.2`（根 `README.md:1` 的 `# AdaptixC2 v1.2`、`AdaptixServer/core/server/ts_clients.go:10` 的 `SMALL_VERSION = "v1.2"`、`AdaptixClient/Headers/main.h:72` 一致）。源码取得日期 `2026-12-25`，本说明编写日期 `2026-12-25`；任务编号 `R-DEEP3-271`。

## 一、已归档并复制全文的来源

| 上游 | 发布者 | 固定提交 | 许可 SPDX | 归档目录与体量 | 选取范围摘要 |
| --- | --- | --- | --- | --- | --- |
| <https://github.com/Adaptix-Framework/AdaptixC2> | Adaptix-Framework | `e99535c9ef4642190f7ea125c2983d1611f1a3f3`（下载固定提交 `.tar.gz` 归档包解压，非浅克隆标签；提交哈希经归档包顶层目录名与 GitHub PR #379 合并信息交叉核对） | `GPL-3.0`（仓库根 `LICENSE` 674 行 / 35,149 字节为 GNU General Public License Version 3 全文，LF 换行；GitHub 仓库元数据 `license.spdx_id` 为 `GPL-3.0`） | `知识库/网络流量/控制通道与远程任务/AdaptixC2源码架构/上游原文/AdaptixC2/`：58 个文件，合计 539,145 字节；`SHA256SUMS.txt` 位于 `上游原文/SHA256SUMS.txt` | 根 `LICENSE`、`README.md`、`Makefile`；`AdaptixServer/` 下 `profile.yaml`、`main.go`、`go.mod`、`404page.html`，`core/profile/`（2 文件），`core/connector/`（`connector.go`、`tc_listeners.go`、`tc_client.go`），`core/extender/`（`extender.go`、`ex_listener.go`、`ex_agent.go`），`core/server/`（`ts_plugins.go`、`ts_listeners.go`、`ts_agent.go`、`utils.go`、`ts_clients.go`、`ts_axscript.go`、`server.go`），`core/database/`（`database.go`、`db_agents.go`），`core/axscript/`（`engine.go`、`hooks.go`、`manager.go`、`parser.go`、`registry.go`）；`extenders/beacon_listener_http/`（`config.yaml`、`ax_config.axs`、`pl_main.go`、`pl_transport.go`）；`extenders/beacon_agent/`（`config.yaml`、`ax_config.axs`、`Makefile`、`pl_main.go`、`pl_packer.go`、`pl_utils.go`，及 `src_beacon/beacon/` 下 `Packer.cpp`、`AgentConfig.cpp`、`Agent.cpp`、`AgentInfo.cpp`、`ConnectorHTTP.cpp`、`MainAgent.cpp`、`Crypt.cpp`、`WaitMask.cpp`、`Connector.h`）；`extenders/gopher_agent/`（`config.yaml`、`pl_main.go`、`src_gopher/main.go`、`src_gopher/utils/crypt.go`）与 `extenders/gopher_listener_tcp/`（`config.yaml`、`pl_transport.go`）；`AdaptixClient/`（`CMakeLists.txt`、`Headers/main.h`、`Source/Agent/Agent.cpp`、`Source/Client/Requestor.cpp`） |

完整 58 文件逐项路径、每文件用途说明与选取理由见库内 [上游原文/README.md](../../../网络流量/控制通道与远程任务/AdaptixC2源码架构/上游原文/README.md)；逐文件 SHA-256 见 [SHA256SUMS.txt](../../../网络流量/控制通道与远程任务/AdaptixC2源码架构/上游原文/SHA256SUMS.txt)。补充归档记录：`pl_utils.go`（含 `RC4Crypt`、`parseDurationToSeconds`、`parseStringToWorkingTime`、`buildDNSProfileParams`、`decompressZlibData`）在主文档与第 3 篇注释成稿阶段补充归档，使归档数由 57 增至 58，清单同步重算。

### 许可依据与边界

- 根 `LICENSE` 全文随归档复制在 `上游原文/AdaptixC2/LICENSE`，未删改上游任何文件头或注释。
- 上游归档文件适用 `GPL-3.0`；二次分发或衍生作品须遵守 `GPL-3.0`。正文中标注路径与行号并成段摘录的源码块属于上游原文，适用上游许可。
- 本专题自写中文分析文档（`README.md`、`机制与源码拆解.md`、`检测映射.md`、`拆解注释/` 的补写注释与导读、本来源说明）依据 `AGENTS.md` 的原创文字约定采用 `MIT` 许可，与上游 `GPL-3.0` 分开标注。

## 二、仅登记、未复制全文的来源

| 来源 | 链接 / 固定位置 | 未复制原因与使用方式 |
| --- | --- | --- |
| 外部接口模块 `axc2` | `https://github.com/Adaptix-Framework/axc2`（主仓库 `AdaptixServer/go.mod` 声明依赖 `github.com/Adaptix-Framework/axc2 v1.2.0`） | 独立 Go module，不在 `AdaptixC2` 主仓库源码树内；其独立许可证全文未在本专题单独下载核验，按“许可不明不复制全文”原则仅登记链接与版本号。`adaptix.AgentData`/`TaskData`/`PluginListener` 等接口只引用主仓库使用处体现的字段与签名 |
| 官方 GitBook 在线文档 | 上游根 `README.md` 中给出的 AdaptixC2 官方文档站（GitBook 托管） | 在线文档不属于主仓库固定提交内的文本文件，且非源码许可证原文；仅作为术语与配置含义的辅助线索，不整篇搬运，所有技术结论均以主仓库固定提交源码为准 |
| Extension-Kit（官方扩展脚本集合） | `profile.yaml:21` 注释行引用的 `Extension-Kit/extension-kit.axs`（独立 GitHub 仓库） | 不在主仓库固定提交树内，许可未在本专题逐文件核验；仅登记其存在与 `axscripts` 配置入口，不复制内容 |
| 主仓库内未归档的其余源码 | 同一固定提交下的 `src_beacon/beacon/Commander.cpp`、`Downloader.cpp`、`ConnectorSMB.cpp`、`ConnectorTCP.cpp`、`ConnectorDNS.cpp`、`DnsCodec.cpp`、`src_beacon/files/stub.*.bin`（预编译桩）、`miniz.cpp`/`ntdll.h`（大型第三方/系统头）、`AdaptixServer/core/axscript/bridge_ax.go`、`AdaptixServer/core/server/ts_encoding.go`、`beacon_listener_{tcp,smb,dns}` 插件源码、Gopher 插件其余源码、`AdaptixClient/Libs/` 第三方 Qt 子模块等 | 为控制归档体量、避免归档二进制/大型第三方代码、聚焦 HTTP(S) 主链与监听器/脚本/持久化核心机制而排除；正文中引用这些文件时均已按固定提交工作副本核对行号，只用反引号行内代码写路径与行号，不生成指向未归档文件的死链 |
| 运行时生成的证书、私钥与数据库 | `server.rsa.crt`、`server.rsa.key`、`data/` 目录、监听器运行时自签证书与 SQLite `database.db*` | 非源码、运行时产物，按边界不复制 |

## 三、取得方式与校验

- **取得方式**：从 GitHub 下载固定提交归档 `https://github.com/Adaptix-Framework/AdaptixC2/archive/e99535c9ef4642190f7ea125c2983d1611f1a3f3.tar.gz`，解压到仓库外临时工作目录（`C:\Users\44338\WorkBuddy AI\csfk-tmp\src\`），按原仓库相对路径逐文件复制到专题目录 `上游原文/AdaptixC2/` 下；未改写原文内容、未转换 LF 换行、未加 BOM、未携带 `.git` 历史。取得日期 `2026-12-25`。
- **体量核对**：58 个上游文件合计 539,145 字节；单文件最大为 `AdaptixC2/AdaptixServer/extenders/beacon_agent/pl_main.go`（70,795 字节），远小于单文件 ≤5 MB 上限。全部 58 个上游文件均通过 `git check-ignore` 检查，**0 个被 `.gitignore` 忽略**。
- **SHA-256 校验**：`上游原文/SHA256SUMS.txt` 共 58 行，格式为 `<64位小写hex><两个空格>AdaptixC2/<相对路径>`，正斜杠分隔、按路径字典序排列、LF 换行。在 `上游原文/` 目录下用 PortableGit 自带 GNU `sha256sum.exe -c SHA256SUMS.txt` 复验结果为 **58/58 OK**（失败 0），且归档目录内不存在未列入清单的上游文件（除 `SHA256SUMS.txt` 自身与手写 `上游原文/README.md` 外无其它文件）。
- **自写文档链接自检**：使用脚本剥离代码块与行内代码后检查全部自写 Markdown 相对链接，确认目标存在、非绝对路径、不指向 `work/` 等临时目录且未被 `.gitignore` 忽略；另用 `工具/kb.py` 的 `validate_layout` 做只读布局检查。
- **未新建索引**：本专题未新建任何 `信息.json`/`片段.json` 或其它 JSON 索引、全局编号表；未运行会改写父级共享 README 的全局导航生成命令。

## 四、未执行声明

- 本专题全部源码结论来自静态阅读与逐行核对：**未编译** Teamserver 或任何 Go `.so` 插件，**未用 MinGW 编译或打包** Beacon/Gopher 载荷，**未加载/执行**任何二进制、`.so`、驱动或脚本载荷，**未启动**监听器、Teamserver 或 GUI 客户端，**未对任何真实或本机目标进行网络探测/扫描/发包测试**。
- 文中关于运行表现的描述（如心跳头长度 5–7 字节触发 panic 导致 TCP 直接断开而无 HTTP 状态码、`Content-Length` 读取循环的静态越界风险、`CallCallable` 持锁期间嵌套触发同引擎回调的自锁风险、`TsListenerStart` 在监听启动失败后 REST 返回 `ok:true` 等）均为源码静态推导，已在正文中标明触发条件与“未执行/未动态验证”属性。
- [检测映射.md](../../../网络流量/控制通道与远程任务/AdaptixC2源码架构/检测映射.md) 中所有 Sigma/YARA/Suricata 规则与 SIEM 查询均为**未测试设计草稿**，未验证命中率与误报率，不得直接作为生产规则上线。

## 五、已知缺口与遗留事项

1. **`axc2` 外部模块接口定义未归档**：`AgentData` 完整字段表（如 `CustomData`、`Async` 等字段的精确结构体 tag）与 `PluginListener`/`PluginAgent` 接口完整方法集定义在 `axc2 v1.2.0` 外部模块中，本专题仅从主仓库调用点归纳，未逐行核对模块内定义。
2. **非 HTTP 主链与命令分发器源码未归档**：SMB/TCP/DNS Beacon 连接器、`Commander.cpp` 任务循环分发与回包封装、`Downloader.cpp` 分块下载逻辑未复制原文，仅在主文档与注释中按已核实行号概述其协议要点；SMB 命名管道默认名等细节未在归档文件中出现，故检测映射不给出臆测管道名规则。
3. **Beacon 二进制 YARA 指令特征未提取**：由于载荷按哈希解析 API 且配置在编译前已 RC4 加密，正文只给出 YARA 指令级模式的方向说明，未提供未经验证的硬编码字节 signature；已提供的 YARA 示例针对配置文本/键名共现，存在源码树误报，已明确限定扫描范围。
4. **行号仅对固定提交成立**：`e99535c9ef4642190f7ea125c2983d1611f1a3f3` 之后的上游提交会改变文件行号甚至协议字段；升级版本需重新核对。
5. **导航与进度登记边界**：父级 `知识库/网络流量/控制通道与远程任务/README.md` 由维护者合并导航，本专题不改动；`项目文档/建设进度.md` 已被上游提交删除，不重建，本专题完成状态在 `RED-HANDOFF.md` 删除本专题自己认领行并在交接 `handoff.md`（本地 `work/`，不入库）中登记。
6. **推送权限受限**：执行本专题的 GitHub 账号对 `KSwordDEV/CSKF` 只有读权限，`git push origin main` 返回权限拒绝（exit 128）；提交保留在本地 `main` 分支，需由具备写权限的维护者通过导出的 `git bundle` / `git format-patch` 补丁集推送合入。
