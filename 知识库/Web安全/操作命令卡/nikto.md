# nikto 扫描与解读（R-WEB-18）

- 适用系统与版本：实测 nikto 2.6.1（Kali Rolling 2026.3）。
- 前提：目标 HTTP 可访问；nikto 会发出较多请求，仅在授权范围执行。
- 占位符：`<TARGET_IP>`、`<TARGET_PORT>`。
- 证据状态：靶场实测（`raw/run2.txt` 的 `nikto` 段）。

## 基本扫描

```bash
# -h 目标；-maxtime 60 限制总时长（分钟单位由版本说明决定，此处赋值为秒级检查上限）；非交互环境用 </dev/null 关闭 stdin
nikto -h http://<TARGET_IP>:<TARGET_PORT> -maxtime 60 </dev/null
```

实测输出节选：

```text
- Nikto v2.6.1
+ Server: Werkzeug/3.1.9 Python/3.14.8
+ [000287] /: Retrieved x-powered-by header: Flask.
+ [999100] /: Uncommon header(s) 'x-lab-version' found, with contents: 1.2.
+ [999990] OPTIONS: Allowed HTTP Methods: OPTIONS, GET, HEAD .
+ [013587] /: Suggested security header missing: referrer-policy.
+ [013587] /: Suggested security header missing: permissions-policy.
+ [013587] /: Suggested security header missing: x-content-type-options.
+ [013587] /: Suggested security header missing: content-security-policy.
+ [013587] /: Suggested security header missing: strict-transport-security.
+ [740001] /backup.zip: Potentially interesting backup/cert file found.  [Confidence: 70%]. See: https://cwe.mitre.org/data/definitions/530.html
```

## 条目含义与判读

- `000287`：应用暴露 `X-Powered-By`，`info` 级线索。
- `999100`：非常见自定义头，可能暴露版本；与 [手工指纹.md](手工指纹.md) 的 `X-Lab-Version` 对应。
- `999990`：OPTIONS 允许方法清单，同时可交叉验证 [HTTP方法枚举.md](HTTP方法枚举.md)。
- `013587`：缺失推荐安全头，属于加固项，不等于漏洞。
- `740001`：`/backup.zip` 备份文件候选（Confidence 70%），需实际请求确认内容（靶场返回伪 zip `PK\x03\x04fake zip for lab`）。
- `No CGI Directories found ... CGI tests skipped`：默认未启用 `-C all`，不构成缺口说明。

## 非交互环境注意

靶场运行时 nikto 结尾会询问是否向 CIRT.net 提交服务器信息：

```text
Would you like to submit this information to CIRT.net for a Nikto update (y/n)?
```

非交互执行时需要 `</dev/null` 或 `-nocheck`/离线选项（以 `nikto -help` 为准），否则会等待输入。

## 失败输出与下一分支

- `+ ERROR: Unable to connect to ...`：端口不可达或服务拒绝。
- 大量 `+ /: This entry should be checked manually`：说明扫描被 WAF 拦截或响应一致，改用较小速率/自定义 User-Agent（`-useragent`）。
- 备份文件命中：立即用 `curl -sS -i` 查看内容并记录大小与哈希，确认是否敏感。

## 对应检测观测

- 请求序列包含 nikto 数据库特征的固定路径；HTTP 访问日志可观察到 `Nikto` UA 或高频 404。
- 与 [Suricata流量检测](../../检测响应/Suricata流量检测/README.md) 的扫描类规则对照。

## 来源与许可

- nikto 2.6.1 实测；nikto 为 GPL-2.0/类似许可（以仓库为准）。
