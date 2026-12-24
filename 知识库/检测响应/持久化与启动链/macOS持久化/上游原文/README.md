# 上游原文说明

本目录只保存专题相关公开上游文件的原件与随附许可，不含中文注释或改写。共 3 个源码/测试仓库、33 个文件（不含本说明和 `SHA256SUMS.txt`）。固定提交与核验日期如下。**这些文件仅被静态阅读，没有编译、安装、加载或运行。**

## 1. Apple launchd（launchd-842.1.4）

- 仓库：<https://github.com/apple-oss-distributions/launchd>
- 固定提交：`d448a1c8f70a61202f8705f94337f686b87c30c4`（附注标签 `launchd-842.1.4` 所指向的提交；`git log -1` 的提交时间为 2021-10-06）
- 许可：所存源文件头使用 `@APPLE_APACHE_LICENSE_HEADER`，声明 Apache License 2.0；[LICENSE-APACHE-2.0.txt](launchd/LICENSE-APACHE-2.0.txt) 是 2026-12-20 从 <https://www.apache.org/licenses/LICENSE-2.0.txt> 取得的许可正文（仓库根部未检得单独的 `LICENSE` 文件），用于随附条款，不属于上述源码提交。
- 选取范围：`src/core.c`（作业导入、KeepAlive 与 spawn）、`src/core.h`、`src/launchd.c`（PID 1/每用户实例与主初始化）、`src/runtime.c`（运行时、kqueue 与 XPC/MIG 接收）、`src/ipc.c`（控制端口与命令）、`liblaunch/launch.h`、`liblaunch/liblaunch.c`、`man/launchd.plist.5`、`man/launchctl.1`。
- 排除：其余源文件、测试、构建配置、二进制、`.git`、文档资源。`core.c` 329002 字节，为本目录最大文件，低于 5 MB。
- 用途：核对 plist 字段、`RunAtLoad`/`KeepAlive` 语义、作业加载/启动链和进程代理；归档反映 2021 年快照，不代表现在 macOS 的全部 launchd 行为。

## 2. Apple OpenDirectory（OpenDirectory-146）

- 仓库：<https://github.com/apple-oss-distributions/OpenDirectory>
- 固定提交：`ced844f36c8a1c5b548cf4047f5620c34fa507da`（附注标签 `OpenDirectory-146` 所指向的提交；提交时间为 2021-10-06）
- 许可：Apple Public Source License 2.0（APSL 2.0），见 [APPLE_LICENSE](opendirectory/APPLE_LICENSE)；所选源文件头也声明 APSL 2.0。
- 选取范围：`Core/CFODNode.c`、`Core/CFODRecord.c`、`Core/CFODSession.c`、`Core/transaction.c`、`Core/transaction.h`、`Framework/ODNode.m`、`Framework/ODRecord.m`。
- 排除：服务端 `opendirectoryd`、插件、私有头、其余框架/工具、测试、构建产物、二进制、`.git`。归档的客户端代码仍保留 DirectoryService 时代的同步事务写法，不能当作现代 XPC 模块的实现全集。
- 用途：核对本地节点判定、创建/复制记录、属性写入、口令设置失败回滚和事务发送形式。

## 3. Red Canary Atomic Red Team

- 仓库：<https://github.com/redcanaryco/atomic-red-team>
- 固定提交：`a0e3f9bc69fed2fd711bd1f1aa87a40c33482fe6`
- 许可：MIT License，见 [LICENSE.txt](atomic-red-team/LICENSE.txt)，`Copyright (c) 2018 Red Canary`。
- 选取范围：仅针对 macOS 持久化的 5 个技术项（ATT&CK T1543.001、T1543.004、T1547.015、T1037.002、T1647）的 `atomics/<id>/<id>.md`、`<id>.yaml`，以及 macOS 用例引用的配置/脚本：`T1543.001/src/atomicredteam_T1543_001.plist`、`T1543.004/src/atomicredteam_T1543_004.plist`、`T1547.015/src/add_login_item.osa`、`T1547.015/src/remove_login_item.osa`。
- 排除：`T1547.015/src/settings.json` 是 Windows Terminal 配置，与 macOS 无关，未保存；`T1547.015.yaml` 为保证上游文件完整仍含同技术的 Windows 用例定义，但专题文字只对照其 macOS 用例。其余 atomics、资源、二进制、`.git` 均未保存。
- 用途：作为公开测试模板的静态字段与路径对照，不执行的依据；详见 [Atomic 用例对照](../拆解注释/AtomicRedTeam-macOS用例对照.md)。

## 校验方式

在本目录执行：

```bash
sha256sum -c SHA256SUMS.txt
```

清单列出 33 个归档文件及相对路径；不包含 `README.md`、`SHA256SUMS.txt` 自身。取得日期统一为 2026-12-20。文件来自各仓库的固定提交，LICENSE-APACHE-2.0.txt 来自 Apache 官方站点（已在上文单独说明）。

## 未归档但登记的来源

Apple Support/开发者文档与 MITRE ATT&CK 页面因页面版权或仓库许可不明，仅在本库来源说明中登记 URL 与摘要，不复制正文：见 [macOS持久化来源说明](../../../../参考资料/来源说明/红队与对抗/macOS持久化.md)。

<!-- kb-navigation:start -->

- [atomic-red-team/](atomic-red-team/)
- [launchd/](launchd/)
- [opendirectory/](opendirectory/)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
