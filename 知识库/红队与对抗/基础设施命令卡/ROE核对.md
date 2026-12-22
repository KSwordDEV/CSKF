# 授权与 ROE 核对（R-INFRA-01）

- 服务：演练授权与开工基线
- 端口：—
- 动作：核对授权范围、时间窗、禁止动作与数据保留，记录开工前主机与网络基线
- 工具：`date`、`ip`、`ss`、`sha256sum`、`grep`、`awk`
- 适用系统与版本：Linux（iproute2、coreutils）；靶场实测 Kali Rolling（内核 6.18）
- 前提：已取得书面授权与范围清单；核对表只使用占位符，不写入真实凭据或客户数据
- 占位符：`<AUTHORIZER>`、`<TARGET_CIDR>`、`<DOMAIN>`、`<CONTACT>`、`<OPERATOR>`、`<START_EPOCH>`、`<END_EPOCH>`
- 证据状态：靶场实测

## 核对表字段

| 字段 | 填写要点 |
| --- | --- |
| 授权方 | 签署授权的人员或组织与授权编号 |
| 目标范围 | 网段、域名、云账号与排除项 |
| 时间窗 | 起止 UTC 时间，超窗即停 |
| 允许动作 | 与命令卡对应的枚举与验证动作 |
| 禁止动作 | 破坏性操作、数据外传、范围外流量、社工 |
| 联系人 | 授权方应急联系人与升级路径 |
| 停止条件 | 生产影响、范围漂移、异常告警 |
| 数据保留与销毁 | 原始输出保存期限、脱敏要求、销毁方式 |

## 开工前核对与基线

```bash
date -u +%FT%TZ
```
条件：每次开始和结束操作时记录 UTC 时间，用于证明处于授权时间窗内时使用。
作用：+%FT%TZ 按 ISO 8601 输出 UTC 时间戳。

```bash
ip -br addr && ip route show default
```
条件：开工时记录主机地址与默认路由基线，便于撤收时对比时使用。
作用：-br addr 以简表输出接口地址，route show default 打印默认路由。

```bash
cat /etc/hosts && ss -ltn
```
条件：记录主机名解析与本地监听端口基线，识别异常残留时使用。
作用：cat 输出 hosts 条目，ss -ltn 列出 TCP 监听且不做名称解析。

```bash
sha256sum roe.md | tee roe.sha256
```
条件：ROE 核对表定稿后固定版本，避免后续被无意修改时使用。
作用：sha256sum 计算文件哈希，tee 同时写入哈希清单并显示。

```bash
sha256sum -c roe.sha256
```
条件：开工前复核 ROE 版本与定稿一致时使用。
作用：-c 按清单逐项校验并输出 OK 或 FAILED。

```bash
grep -nE '授权方|目标范围|时间窗|允许动作|禁止动作|联系人|停止条件|数据保留' roe.md
```
条件：检查核对表字段是否有遗漏时使用。
作用：-n 显示行号，-E 用扩展正则一次匹配多个字段名。

```bash
NOW=$(date -u +%s); awk -v n="$NOW" -v s="<START_EPOCH>" -v e="<END_EPOCH>" 'BEGIN{print (n>=s && n<=e)?"in-window":"out-of-window"}'
```
条件：操作前用 UTC 秒数比较当前时间是否在授权时间窗内时使用。
作用：date +%s 取当前秒级时间，awk 的 -v 传入变量，BEGIN 中比较并输出 in-window 或 out-of-window。

## 预期输出与失败分支

- 时间：输出以 `Z` 结尾的 UTC 时间戳，如 `2026-12-22T13:46:00Z`。
- 哈希：`sha256sum -c` 输出 `roe.md: OK` 且 `rc=0`；被修改后输出 `FAILED` 与 `WARNING: 1 computed checksum did NOT match`，`rc=1`。
- 时间窗：输出 `in-window` 可开工；`out-of-window` 应停止并重新确认授权。
- 字段缺失：`grep` 无输出且 `rc=1`，说明核对表字段不完整。
- 网络基线：`ip -br addr` 至少显示 `lo` 与外联接口；`ss -ltn` 以 `State Recv-Q Send-Q Local Address:Port Peer Address:Port` 表头开始。

## 对应检测观测

- 主机侧开工与撤收对比以 [Windows 审计证据](../../检测响应/Windows审计证据/README.md) 或 Linux auditd 登录日志为准。
- 演练期间的外连与范围漂移，对照 [网络检测与协议日志检测映射](../../检测响应/检测工程与证据/网络检测与协议日志/检测映射.md)。
- 实验隔离要求见 [隔离实验规范](../../检测响应/检测工程与证据/隔离实验规范/README.md)。

## 来源与许可

- 项目自行补写，MIT 许可；命令依据隔离靶场实测与 coreutils、iproute2 手册页。
