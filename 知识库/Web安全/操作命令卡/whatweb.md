# whatweb 站点指纹（R-WEB-13）

- 适用系统与版本：实测 whatweb 0.6.4（Kali Rolling 2026.3）。
- 前提：目标 HTTP 可访问。
- 占位符：`<TARGET_IP>`、`<TARGET_PORT>`、`<OUTFILE>`。
- 证据状态：靶场实测（`raw/run2.txt` 的 `whatweb` 与 `whatweb_json` 段）。

## 基本扫描

```bash
# 默认第一级（passive）请求首页并识别技术栈；着色输出便于人读
whatweb http://<TARGET_IP>:<TARGET_PORT>/
```

实测输出（去掉 ANSI 转义后）：

```text
http://127.0.0.1:8080/ [200 OK] Country[RESERVED][ZZ], HTTPServer[Werkzeug/3.1.9 Python/3.14.8, nginx/1.24.0], IP[127.0.0.1], MetaGenerator[LabCMS 1.2], Python[3.14.8], Script, Title[Lab App], UncommonHeaders[x-lab-version], Werkzeug[3.1.9], X-Powered-By[Flask]
```

判读：`HTTPServer[...]` 同时列出 `Werkzeug/3.1.9` 和 `nginx/1.24.0`，`X-Powered-By[Flask]`、`UncommonHeaders[x-lab-version]` 与首页 `<meta name="generator" content="LabCMS 1.2">` 来自应用自身；`nginx` 来自伪造的 `Server` 头。结论只写“响应声明了 nginx 1.24.0”，不要写成“确认使用 nginx 1.24.0”。

## JSON 输出

```bash
# -q 只输出结果（不打印进度）；--log-json 写结构化 JSON 便于汇总；--log-brief 写简短文本
whatweb -q --log-json=<OUTFILE> http://<TARGET_IP>:<TARGET_PORT>/
```

实测生成 `raw/whatweb.json`，内容为 `plugins` 对象，其中 `HTTPServer.string` 为 `["Werkzeug/3.1.9 Python/3.14.8", "nginx/1.24.0"]`。

## 激进级别与误报

```bash
# -a 3 进入 aggressive 模式（会额外请求常见路径/主动探测），仅在授权范围使用；-U 指定 User-Agent；--no-errors 关闭错误信息
whatweb -a 3 --no-errors http://<TARGET_IP>:<TARGET_PORT>/
```

激进级别会提高被发现概率，也会把默认页或通用字符串误判成 CMS；高风险场景先用默认级别。

## 失败输出与下一分支

- `[500]` 或空结果：请求被拦或返回非 HTTP 响应；用 [curl基础.md](curl基础.md) 看原始响应。
- `HTTPServer` 同时出现两种服务器：按 [手工指纹.md](手工指纹.md) 检查响应头重复与代理层行为。

## 对应检测观测

- 单次请求即可完成默认指纹识别，告警价值低；`-a 3` 会触发短时间多路径请求。

## 来源与许可

- whatweb 0.6.4 实测；whatweb 为 GPL-3.0 许可。
