# Atomic Red Team 测试定义的前置依赖与清理机制拆解

对应归档原文：[`../上游原文/atomic-red-team/T1059.001.yaml`](../上游原文/atomic-red-team/T1059.001.yaml)（499 行，提交 `a0e3f9bc69fed2fd711bd1f1aa87a40c33482fe6`）。

Atomic Red Team 是目前检测工程验证最常用的原子化测试规范库，但在隔离实验环境中使用前，必须透彻理解其 YAML 结构中的前置检查、依赖拉取与清理边界，防止“测试本身破坏隔离”或“清理不彻底污染下一次实验”。

## 1. 元数据与原子测试结构（L1–L18）
- **L1 `attack_technique: T1059.001`** 与 **L3 `atomic_tests:`**：以单一 ATT&CK 子技术（此处为 PowerShell）组织多个相互独立的原子测试用例，每个用例声明 `supported_platforms`、`input_arguments`（可覆盖参数默认值）与 `executor`。

## 2. 依赖前置与外网下载风险（L19、L22、L24、L43、L47、L49、L196）
- **L19 / L43 `dependency_executor_name: powershell`**：指定用何种解释器执行前置条件检测与依赖获取。
- **L22 / L47 `prereq_command:`**：返回退出码 0 表示前置文件/环境已满足，非 0 则说明缺失。
- **L24 / L49 / L196 `get_prereq_command:`**：当 `prereq_command` 失败时，执行框架（如 `Invoke-AtomicRedTeam` `-GetPrereqs`）会自动运行此块。**关键隔离风险**：大量上游 YAML 的 `get_prereq_command` 通过 `Invoke-WebRequest` 直接访问 GitHub 或公网地址下载脚本/二进制！
  - 在断网隔离实验中，直接运行 `-GetPrereqs` 不仅会失败，若实验机误留外网通路还会产生真实外联流量污染 PCAP。
  - **规范做法**：在构建黄金快照阶段预先审查全部 `input_arguments` 与 `get_prereq_command`，将所需测试文件校验哈希后提前放入本地离线目录或内网静态镜像，并通过覆盖 `input_arguments` 指向本地路径。

## 3. `cleanup_command` 的定位与局限（L31、L58、L75）
- **L31 / L58 / L75 `cleanup_command:`**：提供针对该条原子测试的逆向清理指令（例如删除临时脚本文件、移除注册表项或停止测试进程）。
- **为何不能仅靠 `cleanup_command` 替代虚拟机快照回滚**：
  1. 清理命令本身可能因权限不足、文件被占用或中途异常退出而只完成一半；
  2. 清理命令只清除显式创建的目标对象，无法清除执行过程中产生的 Prefetch、ShimCache、PowerShell 历史、事件日志与临时缓存；
  3. 某些测试触发的系统级状态变更（如服务注册失败痕迹、Defender 隔离区记录）不在 `cleanup_command` 覆盖范围内。
- 因此，在严格检测评测中，`cleanup_command` 仅适用于同一次长流程中的轻量恢复；**跨用例评测必须以黄金快照回滚为准**。
