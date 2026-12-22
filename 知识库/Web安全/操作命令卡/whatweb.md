# whatweb 站点指纹（R-WEB-13）

- 服务：HTTP Web 站点（指纹识别） ｜ 端口：HTTP/HTTPS `<PORT>` ｜ 动作：识别站点技术栈、CMS、框架与响应头线索 ｜ 工具：`whatweb` ｜ 适用系统与版本：whatweb 0.6.x（核对 0.6.4，Kali Rolling 2026.3） ｜ 前提：目标 HTTP 可访问；仅在授权范围 ｜ 占位符：`<TARGET_IP>`、`<PORT>`、`<OUTFILE>` ｜ 证据状态：靶场实测

## 基本扫描

`whatweb http://<TARGET_IP>:<PORT>/`
条件：需要以默认被动级别快速识别首页技术栈时使用。
作用：默认第一级（passive）请求首页并匹配指纹，着色输出便于人读。

命中行形如 `http://<TARGET_IP>:<PORT>/ [200 OK] HTTPServer[...], IP[...], MetaGenerator[...], Title[...], UncommonHeaders[...], X-Powered-By[...]`。

判读：`HTTPServer[...]` 可能同时列出两个服务器名（如 `Werkzeug/3.1.x Python/3.x` 与 `nginx/1.24.0`），`X-Powered-By`、`UncommonHeaders`、`MetaGenerator` 来自应用自身响应头与 HTML `meta`；结论只写「响应声明了 nginx 1.24.0」，不要写成「确认使用 nginx 1.24.0」。

## JSON 输出

`whatweb -q --log-json=<OUTFILE> http://<TARGET_IP>:<PORT>/`
条件：需要把识别结果保存为结构化 JSON 便于汇总时使用。
作用：-q 只输出结果（不打印日志），--log-json 写 JSON 到文件；另有 `--log-brief` 写简短文本。

生成的文件为 `plugins` 对象，其中 `HTTPServer.string` 为数组，会同时保留多条 `Server` 值。

## 激进级别与误报

`whatweb -a 3 --no-errors http://<TARGET_IP>:<PORT>/`
条件：授权范围内需要更主动探测时使用；激进级别会额外请求常见路径，提高被发现概率。
作用：-a 3 进入 aggressive 模式，--no-errors 关闭错误信息，-U 可指定 User-Agent。

激进级别也会把默认页或通用字符串误判成 CMS；高风险场景先用默认级别。

## 预期输出与失败分支

- `[500]` 或空结果：请求被拦或返回非 HTTP 响应；用 [curl基础.md](curl基础.md) 看原始响应。
- `HTTPServer` 同时出现两种服务器：按 [手工指纹.md](手工指纹.md) 检查响应头重复与代理层行为。

## 对应检测观测

- 单次请求即可完成默认指纹识别，告警价值低；`-a 3` 会触发短时间多路径请求。

## 来源与许可

- 项目自行补写，MIT 许可；命令在 whatweb 0.6.4（Kali Rolling 2026.3）与授权靶场核对；whatweb 为 GPL-3.0 许可。
