# nuclei 基础扫描（R-WEB-16）

- 服务：HTTP Web 服务（模板化漏洞与指纹扫描） ｜ 端口：HTTP `<PORT>` ｜ 动作：用模板批量检测敏感文件、版本线索、方法暴露与缺失安全头 ｜ 工具：`nuclei` ｜ 适用系统与版本：nuclei v3.x（核对 v3.11.1，Kali Rolling 2026.3） ｜ 前提：已安装 nuclei 与模板库；目标 HTTP 可访问 ｜ 占位符：`<TARGET_IP>`、`<PORT>`、`<OUTFILE>` ｜ 证据状态：靶场实测

## 基本扫描

`nuclei -u http://<TARGET_IP>:<PORT> -silent -timeout 5 -no-color`
条件：需要对目标跑一遍已安装模板、只关注命中时使用。
作用：-u 指定目标，-silent 只输出命中，-timeout 5 限制每次请求超时，-no-color 去掉 ANSI 着色，默认使用已安装模板。

命中行形如 `[模板名] [http] [级别] http://<TARGET_IP>:<PORT>/<路径> ["提取值"]`，级别为 `info`/`low`/`medium`/`high`/`critical`。

## 误报判读

- `/.env` 可能同时命中多个 env 模板（如 `codeigniter-env`、`laravel-env`、`generic-env`）：它们只说明「路径存在且返回内容符合 env 形状」，不是「目标使用某框架」；多个同类模板一起出现本身就是误报信号。
- `tech-detect:nginx`、`nginx-eol:version`、`nginx-version` 等来自 `Server` 头的识别，可能与真实服务端（如 Werkzeug/Flask）不一致；版本类命中为 `info` 级别时，必须用 [手工指纹.md](手工指纹.md) 的原始响应头复核。
- `http-missing-security-headers:*` 是逐项列出缺失的安全头，`info` 级别，不代表漏洞。

## 按级别与模板过滤（文档核对）

`nuclei -u http://<TARGET_IP>:<PORT> -silent -severity high,critical -no-color -jsonl -o <OUTFILE>`
条件：需要只跑高危及严重级别模板并输出结构化结果时使用。
作用：-severity 按级别筛选，-jsonl 每行输出一条 JSON，-o 写入结果文件；-tags 按标签筛选、-templates 指定模板路径、-rate-limit 限速。

参数以 `nuclei -h` 与官方文档为准；模板库可用 `nuclei -update-templates` 更新，更新前记录版本号。

## 预期输出与失败分支

- 无任何输出：目标不可达或模板库未安装（用 `nuclei -version` 检查版本）。
- 命中 `high` 且路径为 `/.env`：立即用 [敏感文件发现.md](敏感文件发现.md) 验证正文，而不是直接引用模板名称。
- 命中 `nginx-eol` 等模板：先确认 `Server` 头可信度，再查 `searchsploit` 或版本公告。

## 对应检测观测

- 模板扫描会发出数百个请求，访问日志中可见大量固定模板路径（如 `/.env`、`/.git/config`、`/backup.zip`）。
- 频率/速率参数可降低告警；速率边界见 [nmap端口扫描](../扫描与结果判读/nmap端口扫描.md) 中的限制说明，检测侧见 [Suricata流量检测](../../检测响应/Suricata流量检测/README.md)。

## 相关命令卡

- [nikto.md](nikto.md)、[敏感文件发现.md](敏感文件发现.md)、[HTTP方法枚举.md](HTTP方法枚举.md)、[whatweb.md](whatweb.md)。

## 来源与许可

- 项目自行补写，MIT 许可；命令在 nuclei v3.11.1（Kali Rolling 2026.3）与授权靶场核对；nuclei（projectdiscovery）为 MIT 许可。
