# nmap 操作系统与路由（R-SCN-06）

- 服务：操作系统指纹识别与路由追踪 ｜ 端口：`<PORT>`（用于开放/关闭端口对比） ｜ 动作：识别目标 OS 并查看到达目标的网络路径 ｜ 工具：`nmap` ｜ 适用系统与版本：nmap 7.9x（Kali Rolling，核对 7.991） ｜ 前提：目标在授权范围内；`-O` 需要 root；需要至少一个开放端口与一个关闭端口作对比 ｜ 占位符：`<TARGET_IP>`、`<PORT>` ｜ 证据状态：靶场实测

## 操作系统识别

`nmap -sT -O --osscan-guess -p <PORT> <TARGET_IP>`
条件：需要根据 TCP/IP 指纹猜测目标操作系统时使用；-O 需要 root（非 root 用 `sudo`），且目标应同时存在开放与关闭端口。`<PORT>` 可写逗号分隔的多个端口（如 `389,445`），并确保其中含一个确定关闭的端口。
作用：-O 开启 OS 指纹探测，--osscan-guess 在无精确匹配时输出按置信度排序的猜测，-p 指定参与探测的端口。
`nmap -sT -p <PORT> --traceroute <TARGET_IP>`
条件：需要在端口探测同时查看到达目标的路由跳数时使用。
作用：-p 指定参与探测的端口，--traceroute 在扫描后发起 traceroute 探测，输出各跳地址与 RTT。

## 预期输出与失败分支

- 只扫描了开放端口而缺关闭端口时：`Warning: OSScan results may be unreliable because we could not find at least 1 open and 1 closed port`。
- 有对比端口时输出 `Aggressive OS guesses: <OS 版本区间> (NN%), ...`、`No exact OS matches for host (test conditions non-ideal).`、`Network Distance: N hops`。
- `Aggressive OS guesses` 只是猜测，`No exact OS matches` 表示未命中精确指纹；报告写「最可能为 <OS 系列>，置信 NN%，非精确匹配」，不写成「已确认 <具体版本>」。
- `could not find ... open and 1 closed port`：扫描的端口全开放或全关闭，nmap 缺对比样本；找一个开放、一个关闭端口（或直接扫默认 1000 端口）后再跑 `-O`；在 `-p` 中加入一个确定关闭的端口即可改善。
- 回环地址 `Network Distance: 0 hops`；跨网段时会显示每一跳；`--traceroute` 对回环无中间跳，只看得到目标本身。
- `OS detection requires root privileges`：用 `sudo nmap -O`，或在无权限环境下放弃 `-O`，改用服务横幅（`-sV`）与 TTL 推断作辅助线索。
- 目标拒绝/过滤所有 ICMP 或指纹包：`-O` 可能无结果，记录「无法识别」而不是猜测。
- 出现 `UDP` 服务版本：`-O` 结果与 UDP 探测独立，需分别保存。

## 对应检测观测

- 触发 OS 探测的异常 TCP 包序列（NULL/FIN/Xmas 等标志组合），IDS 规则常单独告警。
- 同一来源在端口扫描后追加 `traceroute`（TTL 递增 UDP/ICMP）。

## 来源与许可

- nmap 7.9x 实测，nmap 为 NPSL；Kali Rolling 靶场核对版本 7.991；项目自行补写，MIT 许可。
