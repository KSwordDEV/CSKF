# 上游原文说明：Atomic Red Team 影响类测试定义（仅静态核对安全替代与回滚字段）

- 来源：<https://github.com/redcanaryco/atomic-red-team>，固定提交 `a0e3f9bc69fed2fd711bd1f1aa87a40c33482fe6`，取得时间 2026-12-24。
- 许可：MIT License（见 [LICENSE.txt](LICENSE.txt)）。第三方原文**独立归档，不并入自写 MIT 内容**。
- 校验：`SHA256SUMS.txt` 覆盖 4 个 YAML 与 `LICENSE.txt`。

## 文件说明

- `atomics/T1485/T1485.yaml`：上游仓库 `atomics/T1485/T1485.yaml`
- `atomics/T1486/T1486.yaml`：上游仓库 `atomics/T1486/T1486.yaml`
- `atomics/T1489/T1489.yaml`：上游仓库 `atomics/T1489/T1489.yaml`
- `atomics/T1490/T1490.yaml`：上游仓库 `atomics/T1490/T1490.yaml`

## 安全警告

归档仅供核对上游测试结构（`input_arguments`、`command`、`cleanup_command`）与隔离靶场安全替代论证。**严禁在宿主机、办公终端或生产服务器直接执行其中任何测试**：`T1485` 中 `dd` 覆盖日志文件、`cipher /w:C:` 与 ESXi 快照删除，`T1490` 中删除卷影副本/备份目录等命令均不可逆且无自动恢复命令；主文档只采用桌面推演与限定 `<LAB_DIR>` 内自建副本的安全替代。
