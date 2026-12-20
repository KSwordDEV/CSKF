使用 Bash 与 curl，向本地 `/avatar` 实验接口上传声明为 PNG 的普通文本。目标约定字段名为 `avatar`，策略只接受 PNG。工作目录必须是实验临时目录；存在同名重要文件时，不得执行下面创建 `marker.txt` 的命令。

```bash
# Bash + curl；工作目录必须是实验临时目录，先确认 marker.txt 不含需保留的数据。
# 此命令创建普通文本；文件内容没有脚本或可执行片段。
printf '%s\n' 'UPLOAD-MARKER-731' > marker.txt
# 表单声明 image/png，与文件内容不符；不携带路径穿越文件名。
curl --silent --show-error -i -F 'avatar=@marker.txt;type=image/png;filename=marker.png' 'http://127.0.0.1:8000/avatar'
# 只清理由第一行创建的固定夹具；若要留证据可手动保留。
rm -- marker.txt
```

预期执行内容检测的接口拒绝伪 PNG，盲信表单 MIME 的接口可能接收。只有确认文件正文是文本、接口仍接受时，才能说明这项内容校验缺失；这不证明可执行文件上传成立。

代码根据 Content-Type Validation 中客户端可控 MIME 的限制另写：https://cheatsheetseries.owasp.org/cheatsheets/File_Upload_Cheat_Sheet.html#content-type-validation 。

本地[文件上传防护原文](文件上传速查/原文.md)保存了完整文章与快照出处。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

命令会创建并删除 `marker.txt`，实验服务还可能留下一份上传文件，需按返回 ID 清理。请求和文件命令均未执行。

相关阅读：

- [上传修复：PHP 校验大小和检测 MIME 后存到 Web 根外](上传修复：PHP%20校验大小和检测%20MIME%20后存到%20Web%20根外.md)

## 本地参考原文

- [OWASP文件上传安全：全文](../../参考资料/引用原文/OWASP文件上传安全/原文正文.md)
