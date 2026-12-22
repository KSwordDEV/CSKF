# nikto 扫描与解读（R-WEB-18）

- 服务：HTTP Web 服务（配置与敏感文件扫描） ｜ 端口：HTTP `<PORT>` ｜ 动作：扫描服务器配置、版本线索、允许方法与缺失安全头，发现备份文件候选 ｜ 工具：`nikto`、`curl` ｜ 适用系统与版本：nikto 2.6.x（核对 2.6.1，Kali Rolling 2026.3） ｜ 前提：目标 HTTP 可访问；nikto 请求量较大，仅在授权范围执行 ｜ 占位符：`<TARGET_IP>`、`<PORT>` ｜ 证据状态：靶场实测

## 基本扫描

`nikto -h http://<TARGET_IP>:<PORT> -maxtime 60 </dev/null`
条件：需要对目标做一次 Web 配置扫描、且为非交互执行时使用。
作用：-h 指定目标，-maxtime 限制扫描总时长，`</dev/null` 关闭 stdin 避免结尾交互提问。

## 输出条目判读

- `- Nikto v2.6.x` 为版本横幅；之后每条命中为 `+ [编号] 路径: 描述`。
- `000287`：应用暴露 `X-Powered-By` 等头，`info` 级线索。
- `999100`：非常见自定义头，可能暴露版本；与 [手工指纹.md](手工指纹.md) 的响应头核对相呼应。
- `999990`：OPTIONS 允许的方法清单，可交叉验证 [HTTP方法枚举.md](HTTP方法枚举.md)。
- `013587`：缺失推荐安全头，属于加固项，不等于漏洞。
- `740001`：备份/证书类文件候选（带 Confidence 百分比），需用 `curl -sS -i` 实际请求确认内容。
- `No CGI Directories found ... CGI tests skipped`：默认未启用 `-C all`，不构成缺口说明。

## 预期输出与失败分支

- 非交互环境：结尾可能出现 `Would you like to submit this information to CIRT.net for a Nikto update (y/n)?`，需 `</dev/null` 或 `-nocheck`/离线选项（以 `nikto -help` 为准），否则会等待输入。
- `+ ERROR: Unable to connect to ...`：端口不可达或服务拒绝。
- 大量 `+ /: This entry should be checked manually`：扫描可能被 WAF 拦截或响应一致，改用较小速率或自定义 User-Agent（`-useragent`）。
- 备份文件命中：立即用 `curl -sS -i` 查看内容并记录大小与哈希，确认是否敏感。

## 对应检测观测

- 请求序列包含 nikto 数据库特征的固定路径；HTTP 访问日志可观察到 `Nikto` UA 或高频 404。
- 与 [Suricata流量检测](../../检测响应/Suricata流量检测/README.md) 的扫描类规则对照。

## 来源与许可

- 项目自行补写，MIT 许可；命令在 nikto 2.6.1（Kali Rolling 2026.3）与授权靶场核对；nikto 为 GPL-2.0/类似许可（以仓库为准）。
