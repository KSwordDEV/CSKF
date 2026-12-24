# Suricata 配置与规则加载（R-PROTO-14）

- 服务：Suricata 配置与规则 ｜ 端口：— ｜ 动作：编写 YAML 配置与本地规则、用命令行覆盖配置键并自检 ｜ 工具：`suricata`、YAML 配置 ｜ 适用系统与版本：Linux，Suricata 7.x–8.x ｜ 前提：可写的规则目录与配置文件（系统默认 `/etc/suricata/suricata.yaml`，也可自备一份） ｜ 占位符：`<CONF>`、`<RULES>`、`<PCAP>`、`<OUTDIR>`、`<HOME_NET>`、`<PORT>`、`<DOMAIN>` ｜ 证据状态：靶场实测

## 自定义配置文件要点

Suricata 配置是 YAML，最常用的覆盖项如下（保存为 `<CONF>`）：

```yaml
%YAML 1.1
---
vars:
  address-groups:
    HOME_NET: "[10.0.0.0/8]"          # 内网网段，规则里可以用 $HOME_NET
    EXTERNAL_NET: "any"
  port-groups:
    HTTP_PORTS: "80,8080"
default-rule-path: /etc/suricata/rules
rule-files:
  - suricata.rules
  - local.rules
af-packet:
  - interface: lo
    # 默认以自动模式捕获；回环抓包可用 -i lo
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
条件：需要自备精简配置、只保留常用覆盖项时使用；`HOME_NET`、`HTTP_PORTS`、`rule-files` 与 `outputs` 按实际环境替换。
作用：`vars.address-groups.HOME_NET` 供规则中的 `$HOME_NET` 引用，`rule-files` 列出默认加载的规则文件，`eve-log` 的 `types` 决定 `eve.json` 记录的事件类型，`fast`/`stats` 控制 `fast.log`/`stats.log`。

## 命令行自检与运行

`suricata -T -c <CONF> -S <RULES>`
条件：改完配置或规则后做语法自检时使用。
作用：`-T` 只加载并校验不运行，`-c` 指定配置，`-S` 覆盖 `rule-files`；成功输出 `Configuration provided was successfully loaded. Exiting.`（退出码 0）。
`suricata -r <PCAP> -k none -c <CONF> -S <RULES> -l <OUTDIR>`
条件：用自定义配置离线分析 pcap 时使用。
作用：`-r` 读 pcap，`-k none` 跳过校验和，`-l` 输出目录。

## 命令行覆盖配置

`suricata --set vars.address-groups.HOME_NET=<HOME_NET> -T -c <CONF> -S <RULES>`
条件：只需临时改 `HOME_NET`、不想改 YAML 时使用。
作用：`--set` 递归设置配置键，点号分隔层级，`HOME_NET` 位于 `vars.address-groups.HOME_NET`。
`suricata -v -r <PCAP> -k none -c <CONF> -S <RULES> -l <OUTDIR>`
条件：需要更详细运行日志排查规则或解码问题时使用。
作用：`-v` 提高日志级别（`-q` 安静），其余参数同上。

判读：`--set` 覆盖后，同一份 pcap 中依赖 `$HOME_NET` 的规则会开始命中；若告警无变化，先核对抓包源/目的地址是否落在所设网段。

## 规则文件语法示例

`<RULES>` 中的本地规则示例（sid 取 1000000–1999999 自定义范围）：

- `alert http any any -> any any (msg:"HTTP /admin"; http.uri; content:"/admin"; sid:1000001; rev:1;)`：匹配 URI 含 `/admin` 的 HTTP 请求。
- `alert http any any -> any any (msg:"HTTP GET /api"; http.method; content:"GET"; http.uri; content:"/api"; sid:1000002; rev:1;)`：方法为 GET 且 URI 含 `/api`（两个 `content` 为 AND）。
- `alert dns any any -> any any (msg:"DNS query <DOMAIN>"; dns.query; content:"<DOMAIN>"; sid:1000003; rev:1;)`：匹配查询指定域名的 DNS 请求。
- `alert tcp any any -> any <PORT> (msg:"TCP <PORT>"; sid:1000004; rev:1;)`：匹配目标为指定端口的 TCP 流量。
- `alert tls any any -> any any (msg:"TLS SNI <DOMAIN>"; tls.sni; content:"<DOMAIN>"; sid:1000005; rev:1;)`：匹配 SNI 为指定域名的 TLS 握手。

判读：规则头部 `action proto src_ip src_port direction dst_ip dst_port`；`content` 可多个，多个 `content` 是 AND 关系；`tls.sni` 这类 sticky buffer 必须写在 `content` 前面。

## 预期输出与失败分支

- `E: detect-parse: unknown rule keyword 'tcp.dport'` → 关键字不存在；端口匹配写在规则头里（`-> any <PORT>`）或用 `tcp.dp`。
- `E: detect-parse: no terminating ";" found` → 行尾漏 `;` 或括号不闭合；从报错行号开始修。
- `W: detect: No rule files match the pattern ...` → `rule-files` 中的文件名在 `default-rule-path` 下不存在；检查路径或改用 `-S`。
- `Configuration provided was successfully loaded. Exiting.` 是 `-T` 的正常输出（退出码 0），不是错误。
- YAML 缩进错误（`ERROR: missed ident...`）→ 缩进层级不合法；改 `vars.address-groups.HOME_NET` 这类键用 `--set` 最省事。
- 非 root 绑定 `suricata-command.socket` 失败 → 可忽略（分析 pcap 不需要它）；或以 root 运行。

## 对应检测观测

- 规则 sid 集中管理、rev 单调递增，便于把动作用 sid 汇总；给 `msg` 标注来源，处理告警时按 `alert.signature_id` 直接查规则原文。

## 来源与许可

- 配置来自 Suricata 8.x 实测与官方 YAML 参考；Suricata 为 GPL-2.0；卡片为项目补写，MIT 许可。
