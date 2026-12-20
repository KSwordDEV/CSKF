# 按服务和时间窗读取 Linux journal

查询本机已保留的 journal。把服务名和时间窗换成待查事件的范围，并确认当前账户有权读取对应日志。

```bash
# Bash；替换为实际 unit 名，避免 ssh.service 与 sshd.service 的发行版差异。
unit='sshd.service'
# 显式写 UTC，避免调查者时区与事件记录时区不同。
start='2026-12-19 10:00:00 UTC'
end='2026-12-19 10:05:00 UTC'
# -u 按 unit 关联日志；两端时间均包含。json 为逐条 JSON，便于后续 jq 处理。
# --no-pager 避免进入交互分页器；输出到标准输出，不写日志文件。
journalctl --unit="$unit" --since="$start" --until="$end" \
  --output=json --no-pager
```

能查到多少记录，取决于 journal 轮转、持久化配置和账户权限。结果为空时，先核对 unit 名和日志保留期。

官方依据：[journalctl — Filtering Options、Output Options](https://www.freedesktop.org/software/systemd/man/latest/journalctl.html)。参数按 systemd 252+ 环境选用；在线文档为滚动版本。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

命令面向 Linux/systemd 252+，在 Bash 中调用 journalctl。输入是本机 journal、已有服务的 unit 名和 UTC 时间窗；账户须有相应日志读取权限。查询只读，结果输出到终端。

预期逐条输出时间窗内与该 unit 关联的 JSON 日志。本次未执行日志查询。

## 本地参考原文

- systemd日志查询手册：全文已保存在本机 `知识库/参考资料/引用原文/本地阅读/systemd日志查询手册/原文.html`；许可未核实，未公开分发。
