# SNMP 批量枚举（R-SCN-19）

- 适用系统与版本：实测 onesixtyone、snmpwalk/snmpget（net-snmp 5.9.5.2）（Kali Rolling 2026.3，WSL2）。
- 前提：161/UDP 可达；无 MIB 或缺 community 字典时仍可工作。
- 占位符：`<TARGET_IP>`、`<COMMUNITIES>`。
- 证据状态：靶场实测（`work/redteam/lab-20261222/raw/run2.txt` 第 220–248 行）。

## 社区名批量猜测

```bash
# 字典每行一个 community；onesixtyone 并发探测并在命中行附带 sysDescr
onesixtyone -c <COMMUNITIES> <TARGET_IP>
```

实测（`run2.txt` 246–248 行）：`communities.txt` 含 `public/private/labro/admin`，输出 `Scanning 1 hosts, 4 communities` 与 `127.0.0.1 [labro] Lab SNMP Agent on Kali WSL`。命中行格式是 `IP [community] sysDescr`，可直接提取到结果表。

## OID 定位与 MIB 缺失

```bash
# 用数字 OID 查 system 子树
snmpwalk -v2c -c <COMMUNITY> <TARGET_IP>:161 1.3.6.1.2.1.1
# 单个标量
snmpget -v2c -c <COMMUNITY> <TARGET_IP>:161 1.3.6.1.2.1.1.5.0
# 接口名
snmpwalk -v2c -c <COMMUNITY> <TARGET_IP>:161 1.3.6.1.2.1.2.2.1.2
# 用符号名 system（会失败，除非安装了 MIB）
snmpwalk -v2c -c <COMMUNITY> <TARGET_IP>:161 system
```

实测（`run2.txt` 220–240 行）：

- 数字 OID 成功：sysDescr `"Lab SNMP Agent on Kali WSL"`、sysObjectID `iso.3.6.1.4.1.8072.3.2.10`（net-snmp 企业号 8072）、sysName `lab-snmp`、sysLocation `"Lab Rack 1"`、sysServices `72`，接口 `lo` 与 `"Microsoft Corporation Device 0003"`。
- 符号名失败：`system: Unknown Object Identifier (Sub-id not found: (top) -> system)`。这是客户端 MIB 未加载，不是服务端问题。可安装 `snmp-mibs-downloader` 后加 `-m ALL`，或直接用数字 OID。
- 错误 community：超时后打印 `Timeout: No Response from ...`，退出码仍为 0（`rc=0`），不要用退出码判定失败。

## 失败输出与下一分支

- `Timeout: No Response`：community 错误、服务仅允许特定来源，或 ACL 限制；换社区字典、复核 `-v2c`/`-v3`。
- `Unknown Object Identifier`：MIB 未加载，换数字 OID。
- community 命中但只有 system 组：继续枚举 `1.3.6.1.2.1.2`（接口）、`1.3.6.1.2.1.4.20`（ARP）、`1.3.6.1.2.1.25`（主机，设备支持时）。
- 无命中：记录为「161 不可达或 community 未知」，换方向。

## 对应检测观测

- onesixtyone 的固定流量模式：对单主机连续发多个不同 community，默认 10ms 间隔。
- 成功 community 后的 GETNEXT/GETBULK 遍历，覆盖完整子树。
- 若 community 仅允许管理网，来自非管理网的请求在设备侧不可见——需边界防火墙日志配合。

## 来源与许可

- onesixtyone、net-snmp 5.9.5.2 实测；许可按各自上游仓库。
- 靶场输出在 `work/redteam/lab-20261222/raw/run2.txt`（本地，被 `.gitignore` 忽略）。
