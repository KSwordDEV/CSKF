# 在独立目录中把已有 PCAP 转成 Zeek JSON 日志

```bash
# 将路径替换为已存在且获准分析的本地 PCAP；绝对路径在切换目录后仍有效。
PCAP=/data/approved/trace.pcap
# mkdir 不加 -p：若目录已存在就停止，避免覆盖上次日志；&& 仅在成功时进入。
mkdir zeek-offline-run && (
  cd zeek-offline-run &&
  # -r 读文件；JSON 选项让每行成为一个 JSON 对象，供 jq 读取。
  # 默认不加 -C，保留校验和检查；若主机 offload 影响校验，先核对采集条件。
  zeek -r "$PCAP" LogAscii::use_json=T
)
```

Zeek 会在工作目录创建 conn.log 及实际识别出的协议日志；没有相应流量就不保证有 dns.log/http.log。日志的可见性取决于采集点、双向流量与缺口。应另记 PCAP 的采集位置、时间范围、截断长度、工具版本及非默认脚本；这些信息不能从 conn.log 一项状态补全。

出处：[Book of Zeek 9.0.2 Quick Start，Running Zeek](https://docs.zeek.org/en/current/quickstart.html)，`zeek -r ... LogAscii::use_json=T`。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

在 Bash 中使用 Zeek，参考文档版本为 9.0.2。输入是已有本地 PCAP，输出目录须尚不存在。命令读取 PCAP，创建目录和日志，不打开网卡。

预期独立目录中生成每行一个 JSON 对象的 Zeek 日志。本次仅收录命令，未运行 Zeek。

## 本地参考原文

- [Zeek快速入门：全文](../../参考资料/引用原文/Zeek快速入门/原文.html)
