# nuclei 基础扫描（R-WEB-16）

- 适用系统与版本：实测 nuclei v3.11.1（Kali Rolling 2026.3）。
- 前提：已安装 nuclei 与模板库；目标 HTTP 可访问。
- 占位符：`<TARGET_IP>`、`<TARGET_PORT>`、`<OUTFILE>`。
- 证据状态：靶场实测（`raw/run2.txt` 的 `nuclei` 段）。

## 基本扫描

```bash
# -u 目标；-silent 只输出命中；-timeout 5 每请求 5 秒；-no-color 去 ANSI；默认使用内置/已安装模板
nuclei -u http://<TARGET_IP>:<TARGET_PORT> -silent -timeout 5 -no-color
```

实测输出（靶场）：

```text
[codeigniter-env] [http] [high] http://127.0.0.1:8080/.env [paths="/.env"]
[laravel-env] [http] [high] http://127.0.0.1:8080/.env [paths="/.env"]
[zip-backup-files] [http] [medium] http://127.0.0.1:8080/backup.zip [EXT="zip",FILENAME="backup"]
[generic-env] [http] [high] http://127.0.0.1:8080/.env [paths="/.env"]
[options-method] [http] [info] http://127.0.0.1:8080 ["OPTIONS, GET, HEAD"]
[metatag-cms] [http] [info] http://127.0.0.1:8080 ["LabCMS 1.2"]
[tech-detect:nginx] [http] [info] http://127.0.0.1:8080
[tech-detect:python] [http] [info] http://127.0.0.1:8080
[http-missing-security-headers:x-content-type-options] [http] [info] http://127.0.0.1:8080
...
[nginx-eol:version] [http] [info] http://127.0.0.1:8080 ["1.24.0"]
[nginx-version] [http] [info] http://127.0.0.1:8080 ["nginx/1.24.0"]
```

## 误报判读

- `/.env` 同时命中 `codeigniter-env`、`laravel-env`、`generic-env` 三个模板：它们是「路径存在且返回内容符合 env 形状」，不是「目标使用 CodeIgniter/Laravel」。三个模板一起出现本身就是误报信号。
- `tech-detect:nginx`、`nginx-eol:version`、`nginx-version` 来自靶场伪造的 `Server: nginx/1.24.0` 头，实际服务端是 Werkzeug/Flask。版本类信息命中 `info` 级别时，必须用 [手工指纹.md](手工指纹.md) 的原始响应头复核。
- `http-missing-security-headers:*` 是逐项列出缺失的安全头，`info` 级别，不代表漏洞。

## 按级别/模板过滤（文档核对）

```bash
# -severity 只跑指定级别；-tags 按标签筛选；-templates 指定模板路径；-rate-limit 限速；-jsonl 输出结构化结果
nuclei -u http://<TARGET_IP>:<TARGET_PORT> -silent -severity high,critical -no-color -jsonl -o <OUTFILE>
```

参数以 `nuclei -h` 与官方文档为准；模板库可用 `nuclei -update-templates` 更新，更新前记录版本号。

## 失败输出与下一分支

- 无任何输出：目标不可达或模板库未安装（`nuclei -version` 检查模板版本）。
- 命中 `high` 但正文是 `/.env`：立即用 [敏感文件发现.md](敏感文件发现.md) 验证内容，而不是直接引用模板名称。
- 命中 `nginx-eol`：先确认 `Server` 头可信度，再查 `searchsploit`/版本公告。

## 对应检测观测

- 模板扫描会发出数百个请求，访问日志中可见大量固定模板路径（如 `/.env`、`/.git/config`、`/backup.zip`）。
- 频率/速率参数可降低告警；速率边界见 [nmap端口扫描](../扫描与结果判读/nmap端口扫描.md) 中的限制说明，检测侧见 [Suricata流量检测](../../检测响应/Suricata流量检测/README.md)。

## 相关命令卡

- [nikto.md](nikto.md)、[敏感文件发现.md](敏感文件发现.md)、[HTTP方法枚举.md](HTTP方法枚举.md)、[whatweb.md](whatweb.md)。

## 来源与许可

- nuclei v3.11.1 实测；nuclei（projectdiscovery）为 MIT 许可。
