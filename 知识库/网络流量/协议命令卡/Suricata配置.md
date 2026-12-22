# Suricata 配置与规则加载（R-PROTO-14）

- 适用系统与版本：Linux；实测 Suricata 8.0.8 + YAML 配置（Kali GNU/Linux Rolling 2026.3，WSL2）。
- 前提：可写的规则目录（如 `work/redteam/.../rules`）与配置文件（系统默认 `/etc/suricata/suricata.yaml`，也可自备一份）。
- 占位符：`<CONF>`、`<RULES>`、`<OUTDIR>`。
- 证据状态：靶场实测（`work/redteam/lab-20261226/raw/run4.txt` 第 3–5 行、第 150–172 行）。

## 自定义配置文件要点

Suricata 配置是 YAML，最常用覆盖项：

```yaml
%YAML 1.1
---
vars:
  address-groups:
    HOME_NET: "[127.0.0.1/32,10.0.0.0/8]"   # 内网网段，规则里可以用 $HOME_NET
    EXTERNAL_NET: "any"
  port-groups:
    HTTP_PORTS: "80,18080"
default-rule-path: /etc/suricata/rules
rule-files:
  - suricata.rules
  - local.rules
af-packet:
  - interface: lo
    # 默认以自动模式捕获；WSL2 回环建议 -i lo
outputs:
  - eve-log:
      enabled: yes
      filename: eve.json
      types:
        - alert
        - http
        - dns
        - tls
        - smb
        - flow
        - websocket
  - fast:
      enabled: yes
      filename: fast.log
  - stats:
      enabled: yes
      filename: stats.log
```

```bash
# 先 -T 自检（加载配置+规则，不运行）；-c 指定配置，-S 覆盖 rule-files
suricata -T -c <CONF> -S <RULES>
# 运行：-l 输出目录
suricata -r <PCAP> -k none -c <CONF> -S <RULES> -l <OUTDIR>
```

## 命令行覆盖配置

```bash
# --set 递归设置配置键；点号分隔层级。HOME_NET 位于 vars.address-groups.HOME_NET
suricata --set vars.address-groups.HOME_NET=127.0.0.0/8 -T -c <CONF> -S <RULES>
# 改输出目录与日志级别（-v 更详细，-q 安静）
suricata -v -r <PCAP> -k none -c <CONF> -S <RULES> -l <OUTDIR>
```

实测 `--set vars.address-groups.HOME_NET=127.0.0.0/8` 生效：同一份 pcap 告警数由未设时的 7 DNS 变为 7 DNS + 1 admin + 1 api + 13 SSH（`run4.txt:157-166`）。

## 规则文件语法示例

```text
# <RULES>：本地规则（sid 必须在 1000000-1999999 自定义范围）
alert http any any -> any any (msg:"lab6 HTTP /admin"; http.uri; content:"/admin"; sid:1000001; rev:1;)
alert http any any -> any any (msg:"lab6 GET /api"; http.method; content:"GET"; http.uri; content:"/api"; sid:1000002; rev:1;)
alert dns any any -> any any (msg:"lab6 DNS lab.local"; dns.query; content:"lab.local"; sid:1000003; rev:1;)
alert tcp any any -> any 2222 (msg:"lab6 SSH 2222"; sid:1000004; rev:1;)
alert tls any any -> any any (msg:"lab6 TLS SNI lab.local"; tls.sni; content:"lab.local"; sid:1000005; rev:1;)
```

判读：规则头部 `action proto src_ip src_port direction dst_ip dst_port`；`content` 可多个，多个 `content` 是 AND 关系；`tls.sni` 这类 sticky buffer 必须写在 `content` 前面。

## 失败输出与下一分支

- `E: detect-parse: unknown rule keyword 'tcp.dport'` → 关键字不存在；端口匹配写在规则头里（`-> any 2222`）或用 `tcp.dp`。
- `E: detect-parse: no terminating ";" found` → 行尾漏 `;` 或括号不闭合；从报错行号开始修。
- `W: detect: No rule files match the pattern ...` → `rule-files` 中的文件名在 `default-rule-path` 下不存在；检查路径或改用 `-S`。
- `Configuration provided was successfully loaded. Exiting.` 是 `-T` 的正常输出（退出码 0），不是错误。
- YAML 缩进错误：`ERROR: missed ident...` → YAML 路径通常是 `vars.address-groups.HOME_NET` 用 `--set` 最省事。
- 非 root 绑定 `suricata-command.socket` 失败 → 可忽略（分析 pcap 不需要它）；或以 root 运行。

## 对应检测观测

- 规则 sid 集中管理、rev 单调递增，便于把动作用 sid 汇总；给 `msg` 标注来源，处理告警时按 `alert.signature_id` 直接查规则原文。

## 来源与许可

- 配置来自 Suricata 8.0.8 实测与官方 YAML 参考；Suricata 为 GPL-2.0。
- 靶场规则见 `work/redteam/lab-20261226/local.rules`，原始输出 `raw/run4.txt`（本地）。
