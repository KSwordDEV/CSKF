# nmap 操作系统与路由（R-SCN-06）

- 适用系统与版本：实测 nmap 7.991（Kali Rolling 2026.3，WSL2）。
- 前提：目标在授权范围内；`-O` 需要 root；本卡在本地授权靶场做。
- 占位符：`<TARGET_IP>`、`<PORT>`。
- 证据状态：靶场实测（`work/redteam/lab-20261222/raw/run3.txt` 第 151–175 行）。

## 操作系统识别

```bash
# -O 开启 OS 指纹；--osscan-guess 输出按置信度排序的猜测
nmap -sT -O --osscan-guess -p 389,445 <TARGET_IP>
# 同时看路径：--traceroute 配合端口探测
nmap -sT -p 445 --traceroute <TARGET_IP>
```

实测（`run3.txt` 第 151–165 行）：

```text
Warning: OSScan results may be unreliable because we could not find at least 1 open and 1 closed port
Aggressive OS guesses: Linux 5.0 - 6.2 (97%), Linux 3.7 - 4.19 (93%), Linux 6.8 (93%), ...
No exact OS matches for host (test conditions non-ideal).
Network Distance: 0 hops
```

判读：

- `could not find at least 1 open and 1 closed port`：只扫描了两个端口且都开放，nmap 缺少对比样本。找**一个**开放、**一个**关闭端口（或直接扫默认 1000 端口）后再跑 `-O`；`-p 389,445,1` 之类加入一个确定关闭的端口即可改善。
- `Aggressive OS guesses` 只是猜测，`No exact OS matches` 表示未命中指纹库；报告里写「最可能为 Linux，置信 97%，非精确匹配」，不写成「已确认 Linux 5.x」。
- 回环地址 `Network Distance: 0 hops`；跨网段时会显示每一跳。
- `--traceroute` 在 127.0.0.1 上没有中间跳，只看得到目标本身。

## 失败输出与下一分支

- `OS detection requires root privileges`：用 `sudo nmap -O`，或在无权限环境下放弃 `-O`，改用服务横幅（`-sV`）与 TTL 推断作辅助线索。
- 目标拒绝/过滤所有 ICMP：`-O` 需要指纹包有响应，可能得不到结果，记录「无法识别」而不是猜测。
- 出现 `UDP` 服务版本：`-O` 结果与 UDP 探测独立，需分别保存。

## 对应检测观测

- 触发 OS 探测的异常 TCP 包序列（NULL/FIN/Xmas 等标志组合），IDS 规则常单独告警。
- 同一来源在端口扫描后追加 `traceroute`（TTL 递增 UDP/ICMP）。

## 来源与许可

- nmap 7.991 实测；nmap 为 NPSL。
- 靶场原始输出在 `work/redteam/lab-20261222/raw/run3.txt`（本地，被 `.gitignore` 忽略）。
