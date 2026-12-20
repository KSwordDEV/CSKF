# capture_loss.log and reporter.log

Zeek produces several logs that tell administrators how well Zeek is managing
its analysis and reporting on network traffic.

This `capture_loss.log` reports analysis of missing traffic. Zeek bases
its conclusions on analysis of TCP sequence numbers. When it detects a “gap,”
it assumes that the missing traffic corresponds to traffic loss.

The `reporter.log` reports internal warnings and errors. Zeek generates
these based on how it is handling traffic and computing requirements.

Details on the format of each log appears in `CaptureLoss::Info`
and `Reporter::Info`.

## `capture_loss.log`

The following is an example of entries in a `capture_loss.log`:

```text
{
  "ts": "2021-01-04T00:04:24.688236Z",
  "ts_delta": 900.0000550746918,
  "peer": "so16-enp0s8-1",
  "gaps": 41,
  "acks": 9944,
  **"percent_lost": 0.412308930008045**
}
{
  "ts": "2021-01-04T00:19:24.688265Z",
  "ts_delta": 900.0000290870667,
  "peer": "so16-enp0s8-1",
  "gaps": 9,
  "acks": 8530,
  **"percent_lost": 0.10550996483001172**
}
{
  "ts": "2021-01-04T00:34:24.688449Z",
  "ts_delta": 900.0001838207245,
  "peer": "so16-enp0s8-1",
  "gaps": 0,
  "acks": 52019,
  **"percent_lost": 0**
}
{
  "ts": "2021-01-04T00:49:24.688552Z",
  "ts_delta": 900.0001029968262,
  "peer": "so16-enp0s8-1",
  "gaps": 0,
  "acks": 108863,
  **"percent_lost": 0**
}
```

In these logs, capture loss never exceeded 1%. For example, when Zeek reports
`0.412308930008045`, that means 0.4123% capture loss, not 41.23% capture
loss.  In other words, this sensor is doing well capturing the traffic on the
link it monitors (a small amount of loss is tolerable).

## `reporter.log`

The following is an example entries in the `reporter.log`:

```text
{
  "ts": "2021-01-04T01:15:02.622164Z",
  "level": "Reporter::INFO",
  **"message": "received termination signal",**
  "location": ""
}
{
  "ts": "2021-01-04T01:19:15.713689Z",
  "level": "Reporter::INFO",
  **"message": "BPFConf filename set: /etc/nsm/so16-enp0s8/bpf-bro.conf (logger)",**
  "location": "/opt/bro/share/zeek/securityonion/./bpfconf.zeek, line 81"
}
{
  "ts": "2021-01-04T01:19:22.786812Z",
  "level": "Reporter::INFO",
  **"message": "BPFConf filename set: /etc/nsm/so16-enp0s8/bpf-bro.conf (proxy)",**
  "location": "/opt/bro/share/zeek/securityonion/./bpfconf.zeek, line 81"
}
```

The first message refers to Zeek receiving a termination signal. The second two
messages refer to Zeek setting a file for configuring Berkeley Packet Filters.

## Conclusion

The `capture_loss.log` and `reporter.log` files are helpful when
administrators need to understand how their Zeek deployment is performing. Keep
an eye on the `capture_loss.log` to keep the performance within an
acceptable level.


---

## 来源与格式说明

- 标题：capture_loss.log and reporter.log；发布者：The Zeek Project。
- 原文：[logs/capture-loss-and-reporter.rst](../../上游原文/logs/capture-loss-and-reporter.rst)；[上游固定提交](https://github.com/zeek/zeek-docs/blob/a30a11fb6da620d61a8722d57a7f4ae8a73566f8/logs/capture-loss-and-reporter.rst)。
- 版本：归档仓库提交 `a30a11fb6da620d61a8722d57a7f4ae8a73566f8`，不是当前稳定版承诺；取得时间：2026-12-20。
- 许可：[CC BY 4.0](../../上游原文/LICENSE)；[选材、版本和许可说明](../../来源与许可.md)。
- 本页是完整章目的 Markdown 阅读转换稿，不是翻译。标题、代码围栏、表格和图链接已转换；被 literalinclude 引用的示例展开为完整文件，原文的选行与高亮仍以 RST 为准。Zeek API 交叉引用保留为术语，未收文档链接指向上游。
- 上游文件原字节另存，未改写；命令、脚本和终端输出均为来源示例，本机未执行。适用条件和版本提示见正文。
- 上游原文字节 SHA-256：`9e5956db5ee20f0577c80156ff69216ee713744629495ae69bd2842b48f97445`。
