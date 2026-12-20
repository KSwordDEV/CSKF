用 Bash 与 curl 对本地下载路由发两次只读请求。实验需要本地路由和两份文本夹具，内容仅为 `/srv/toy` 下的虚构文本；先读取根内基线，再请求邻目录标记。

```bash
# toy 下载根为 /srv/toy/public，邻居 /srv/toy/fixtures/marker.txt 内容为 PATH-731。
# 脆弱路由直接把 name 拼到 public/ 后读取；服务只绑定 loopback。
curl --silent --show-error --get 'http://127.0.0.1:8000/download' --data-urlencode 'name=readme.txt'
# .. 出现在查询参数中，curl 不会把它当成 URL 路径段提前折叠。
curl --silent --show-error --get 'http://127.0.0.1:8000/download' --data-urlencode 'name=../fixtures/marker.txt'
# 观察精确标记；错误页里回显输入不等于文件已被读取。
printf '%s\n' '若响应体含预置 PATH-731，检查是否确为根外夹具的内容。'
```

参考 Reading arbitrary files via path traversal，将系统文件替换成无敏感内容的邻目录标记，代码另写：https://portswigger.net/web-security/file-path-traversal#reading-arbitrary-files-via-path-traversal 。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

预期脆弱实现可能返回 PATH-731，修复后根外请求被拒绝。本批未执行，没有本机运行证据。

相关阅读：

- [路径修复：用真实路径与目录相对关系检查下载边界](路径修复：用真实路径与目录相对关系检查下载边界.md)

## 本地参考原文

- PortSwigger路径遍历：全文已保存在本机 `知识库/参考资料/引用原文/本地阅读/PortSwigger路径遍历/原文.html`；许可未核实，未公开分发。
