# 按存活时间列出 Linux 新近进程

```bash
# Bash + procps-ng；etimes 是启动后经过的秒数，较小值对应较近启动。
# -e 选择全部可见进程，ww 取消常见输出宽度截断。
# --sort=etimes 在 ps 内按数值排序；args 放最后，便于阅读长参数。
ps -e ww -o pid,ppid,user,etimes,args --sort=etimes |
  # 保留表头和前 20 个进程；sed 继续消费输入，避免 head 提前关闭管道。
  sed -n '1,21p'
```

输出只反映采集瞬间，短命进程可能已退出。PID 会复用，后续调查时应保留采集时间；参数列可能包含业务敏感值，分享前按字段脱敏。命令采用 procps-ng 的语法，不能直接套用 BusyBox ps 的选项。

官方依据：[procps-ng ps 手册 — STANDARD FORMAT SPECIFIERS、--sort](https://man7.org/linux/man-pages/man1/ps.1.html)。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

在 Linux 的 Bash 中使用，需要 procps-ng ps 和 sed。输入是当前 PID 命名空间内可见的进程，命令只读进程表。

预期按存活秒数递增，最多输出 20 个较新进程及表头。本次未采集本机进程。

## 本地参考原文

- Linux进程查看命令：全文已保存在本机 `知识库/参考资料/引用原文/本地阅读/Linux进程查看命令/原文.html`；许可未核实，未公开分发。
