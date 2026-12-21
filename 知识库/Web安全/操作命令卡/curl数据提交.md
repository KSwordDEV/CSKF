# curl 数据提交（R-WEB-03）

- 适用系统与版本：实测 curl 8.22.0（Kali Rolling 2026.3）。
- 前提：目标接口接受表单、JSON 或 multipart 上传。
- 占位符：`<TARGET_IP>`、`<TARGET_PORT>`、`<PATH>`、`<USER>`、`<PASS>`、`<LOCAL_FILE>`。
- 证据状态：靶场实测（`raw/run1.txt`、`raw/run4.txt`）。

## 表单提交

```bash
# -X POST 指定方法；-d 以 application/x-www-form-urlencoded 发送正文，值里的 & 会被当成参数分隔，需整体加引号
curl -sS -i --max-time 10 -X POST -d 'username=<USER>&password=<PASS>' http://<TARGET_IP>:<TARGET_PORT>/login
```

实测输出：

```text
HTTP/1.1 200 OK
Content-Type: application/json
Content-Length: 27

{"ok":true,"user":"alice"}
```

失败分支（正确表单但密码错误）：

```text
HTTP/1.1 401 UNAUTHORIZED
{"error":"invalid credentials","ok":false}
```

## JSON 提交

```bash
# -H 设置 Content-Type；JSON 正文整体用单引号包住，双引号保持原样
curl -sS -i --max-time 10 -H 'Content-Type: application/json' -d '{"username":"<USER>","password":"<PASS>"}' http://<TARGET_IP>:<TARGET_PORT>/login
```

实测输出与表单一致（`{"ok":true,"user":"alice"}`）。若服务端只读表单，JSON 会 400/415，响应正文提示字段缺失。

## 文件上传

```bash
# -F 触发 multipart/form-data；@ 表示从本地文件读取内容；字段名 file 需与接口约定一致
curl -sS -i -F file=@<LOCAL_FILE> --max-time 10 http://<TARGET_IP>:<TARGET_PORT>/upload
```

实测输出：

```text
HTTP/1.1 200 OK
Content-Type: application/json
Content-Length: 48

{"bytes":137,"ok":true,"stored":"wordlist.txt"}
```

上传一个 `.php.txt` 文本文件也被接受（`{"bytes":16,"ok":true,"stored":"shell.php.txt"}`）：服务端只做了文件名保存，没有扩展名校验；见 [文件上传.md](文件上传.md) 与 [文件上传速查](../文件上传/文件上传速查/README.md)。

## 失败输出与下一分支

- 415/400 且提示 Content-Type：换 `-d`/`--json`/`-F` 三种编码之一重试。
- `{"error":"no file"}`：字段名不对，先看表单 HTML 或抓包确认字段。
- 405：接口不接受该方法，见 [HTTP方法枚举.md](HTTP方法枚举.md)。

## 对应检测观测

- 响应中 `Content-Type` 与请求不一致；大文件上传在 Web 日志里的请求体大小与耗时。

## 来源与许可

- curl 8.22.0 实测输出。
