用 Bash 与 curl 向本地导入接口发两次请求，再对照标记服务日志。实验需要两个自建 loopback HTTP 服务：8000 将 `url` 交给 HTTP 客户端，且不把导入内容落盘；9001 的 `/marker` 返回 200 和固定标记，`/missing-marker` 返回 404。

```bash
# Bash + curl；8000 是 toy 导入接口，9001 是仅返回 MARKER-731 的本地标记服务。
# 不使用云元数据地址或非实验内网服务；9001 日志应记录每个请求。
curl --silent --show-error --get 'http://127.0.0.1:8000/import' --data-urlencode 'url=http://127.0.0.1:9001/marker'
# 基线使用不存在的受控路径，以便区分缓存模板和实际上游内容。
curl --silent --show-error --get 'http://127.0.0.1:8000/import' --data-urlencode 'url=http://127.0.0.1:9001/missing-marker'
# 同时核对 9001 访问日志与 8000 返回内容；不要只凭 200 状态码。
printf '%s\n' '预期上游日志分别出现 /marker 与 /missing-marker。'
```

预期脆弱实现会访问两个指定路径。将 9001 的访问日志与 8000 的返回内容相互核对，可以区分真实上游响应和缓存模板；两次导入请求会各自产生对应的本地上游请求。

实验根据 Common SSRF attacks 中的服务端回环请求机制改写，使用无敏感数据的双端口环境：https://portswigger.net/web-security/ssrf#common-ssrf-attacks 。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

没有启动服务或执行请求，以上为预期现象。

相关阅读：

- [SSRF 修复：业务键映射固定目标并禁止重定向](SSRF%20修复：业务键映射固定目标并禁止重定向.md)

## 本地参考原文

- PortSwigger服务端请求伪造：全文已保存在本机 `知识库/参考资料/引用原文/本地阅读/PortSwigger服务端请求伪造/原文.html`；许可未核实，未公开分发。
