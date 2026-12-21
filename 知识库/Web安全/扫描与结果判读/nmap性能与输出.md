# nmap 性能与输出（R-SCN-07）

- 适用系统与版本：实测 nmap 7.991（Kali Rolling 2026.3，WSL2）。
- 前提：目标在授权范围内；调整速率前确认授权允许。
- 占位符：`<TARGET_IP>`、`<PORT_RANGE>`。
- 证据状态：靶场实测（`work/redteam/lab-20261222/raw/run3.txt` 第 177–247 行）。

## 速率、重试与端口范围

```bash
# -T4 提高时序模板；--min-rate 只保证发送下限，--max-retries 限制重传
nmap -sT -p <PORT_RANGE> -T4 --min-rate 2000 --max-retries 1 <TARGET_IP>
# 只扫常用 20 端口：不需要全范围
nmap -sT --top-ports 20 <TARGET_IP>
```

实测（`run3.txt` 177–189、235–247 行）：

- `-p 1-2000 -T4 --min-rate 2000 --max-retries 1` 在回环 0.11 秒完成，输出 `Not shown: 1994 closed tcp ports (conn-refused)`，并发现 139/tcp netbios-ssn、199/tcp smux、953/tcp rndc 等实际监听的本地服务（这些不是靶场服务，是 WSL 系统自带）。
- `--top-ports 20` 显示 445 与 8080 开放，其余 closed。
- 回环速度不代表远端；报告里只记录参数和结果，不拿本机 0.1 秒推断远端耗时。

## 输出格式与后续处理

```bash
# 同时保存普通文本/XML/可检索格式
nmap -sT -p 445,8080 -oN out_nmap.nmap -oX out_nmap.xml -oG out_nmap.gnmap <TARGET_IP>
```

实测（`run3.txt` 191–215 行）：

- `-oN`：人类可读表；`-oX`：XML，头含 `<nmaprun scanner="nmap" args="..." start="..." version="7.991">` 与 `<scaninfo type="connect" .../>`、`<host><status state="up" reason="localhost-response" .../>`；适合解析与归档。
- `-oG`：单行 `Host: 127.0.0.1 (localhost) Status: Up` 与 `Ports: 445/open/tcp//microsoft-ds///, 8080/open/tcp//http-proxy///`，适合 `grep`/`awk` 汇总；第一行 `# Nmap 7.991 scan initiated ...` 记下了完整命令参数。
- XML 中 `start="1797866177"` 是 Unix 时间戳，与 `startstr` 对应；转换时统一用 UTC。
- 所有输出文件都可以用 `nmap --resume <file>` 或直接解析 XML 生成多主机表。

## 失败输出与下一分支

- 扫描耗时长/被限速：降 `-T`、增大 `--max-retries` 或不使用 `--min-rate`；先确认为「慢」还是「被过滤」。
- `-oX` 文件为空：检查磁盘权限/路径是否存在（WSL 访问 `/mnt/e` 时注意挂载）；写当前目录再复制。
- 结果被防火墙打断（大量 filtered）：记录「可能被过滤」，降低并发后用单端口 `-sT` 复核。
- 需要合并多主机结果：转 [结果合并] 方向，按 `主机:端口/协议/服务/版本/证据文件` 列。

## 对应检测观测

- 高 `--min-rate` 产生的外发 SYN/连接数在边界防火墙日志里呈尖峰，常触发扫描告警。
- `-T4` 比默认 `-T3` 更短超时，服务端日志中会出现更多「连接未完成即断开」。
- 建议在授权测试前把参数（`-T`、`--min-rate`、`--top-ports`）写进范围与授权记录，事后可对应日志时间。

## 来源与许可

- nmap 7.991 实测；nmap 为 NPSL。
- 靶场原始输出在 `work/redteam/lab-20261222/raw/run3.txt`（本地，被 `.gitignore` 忽略）。
