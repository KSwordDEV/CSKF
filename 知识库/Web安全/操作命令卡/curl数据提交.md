# curl 数据提交（R-WEB-03）

- 服务：HTTP Web 应用（表单、JSON 与 multipart 上传接口） ｜ 端口：HTTP `<PORT>` ｜ 动作：以表单、JSON 与 multipart 三种编码提交数据 ｜ 工具：`curl` ｜ 适用系统与版本：curl 8.x；核对 curl 8.22.0（Kali Rolling 2026.3） ｜ 前提：目标接口接受表单、JSON 或 multipart 上传 ｜ 占位符：`<TARGET_IP>`、`<PORT>`、`<USER>`、`<PASS>`、`<LOCAL_FILE>` ｜ 证据状态：靶场实测

## 表单提交

`curl -sS -i --max-time 10 -X POST -d 'username=<USER>&password=<PASS>' http://<TARGET_IP>:<PORT>/login`
条件：接口以 `application/x-www-form-urlencoded` 接收登录或表单字段时使用。
作用：-X POST 指定方法；-d 以表单编码发送正文，值里的 `&` 会被当作参数分隔，整体需加单引号。

典型成功响应为 `HTTP/1.1 200 OK` 与 `{"ok":true,...}`；正确表单但凭据错误时为 `HTTP/1.1 401 UNAUTHORIZED`，正文提示 `invalid credentials` 之类信息。

## JSON 提交

`curl -sS -i --max-time 10 -H 'Content-Type: application/json' -d '{"username":"<USER>","password":"<PASS>"}' http://<TARGET_IP>:<PORT>/login`
条件：接口要求 JSON 正文时使用。
作用：-H 设置 `Content-Type: application/json`；JSON 正文整体用单引号包住，双引号保持原样；`-d` 默认以 POST 提交。

若服务端只读表单，会返回 400/415，正文提示字段缺失。

## 文件上传

`curl -sS -i -F file=@<LOCAL_FILE> --max-time 10 http://<TARGET_IP>:<PORT>/upload`
条件：接口以 `multipart/form-data` 接收文件时使用。
作用：-F 触发 multipart 提交；@ 表示从本地文件读取内容；字段名 `file` 需与接口约定一致。

成功响应为 `HTTP/1.1 200 OK`、`Content-Type: application/json`，正文含 `ok`、保存后的文件名与字节数。上传 `.php.txt` 之类文本文件也被接受时，说明服务端只做了文件名保存、没有扩展名校验；见 [文件上传.md](文件上传.md) 与 [文件上传速查](../文件上传/文件上传速查/README.md)。

## 预期输出与失败分支

- 415/400 且提示 Content-Type：换 `-d`、`-H 'Content-Type: application/json'`、`-F` 三种编码之一重试。
- `{"error":"no file"}`：字段名不对，先看表单 HTML 或抓包确认字段。
- 405：接口不接受该方法，见 [HTTP方法枚举.md](HTTP方法枚举.md)。
- 响应中 `Content-Type` 与请求不一致、大文件上传的请求体大小与耗时，均可在 Web 访问日志中对照。

## 对应检测观测

- 响应 `Content-Type` 与请求编码不一致；大文件上传在 Web 日志里的请求体大小与耗时。

## 来源与许可

- 项目自行补写，MIT 许可；命令在 curl 8.22.0（Kali Rolling 2026.3）与授权靶场核对；参数以 `curl --help` 与 man 为准，curl 为 MIT/类似许可（以仓库为准）。
