# 用精确整数 flow_id 关联 Suricata EVE 事件

```bash
# 将十进制占位值换成原始 EVE 文本里的 flow_id；不要先经浮点转换。
# Python json 默认把 JSON 整数解析为任意精度 int，保留较大 flow_id 的精确值。
python - eve.json 1234567890123456789 <<'PY'
import json
import sys
# int 从参数十进制字符串构造，避免 float 中转；文件逐行读取以限制内存。
wanted = int(sys.argv[2])
with open(sys.argv[1], encoding='utf-8') as src:
    for line in src:
        event = json.loads(line)
        if event.get('flow_id') == wanted:
            # 仅回显类型、时间与标识；不输出负载、地址或应用层敏感字段。
            print(json.dumps({k: event.get(k) for k in
                              ('timestamp', 'event_type', 'flow_id', 'tx_id')}))
PY
```

flow_id 用来关联同条流的协议、flow 与 alert 等事件；一个 flow 可有多个事务，tx_id 仅在提供它的事件中进一步区分事务。输入须是同一传感器、同次进程运行及选定日志范围；跨重启或多传感器先加外部批次标识，不能假定 flow_id 是全局永久键。解析到坏 JSON 时脚本报错停止，不静默跳过证据。对可能使用浮点数保存数字的处理链，先核对其大整数行为。

出处：[Suricata 8.0.2 EVE JSON Format，Common Section / Field: flow_id](https://docs.suricata.io/en/suricata-8.0.2/output/eve/eve-json-format.html)。精确整数处理与最小输出代码为原创注释示例。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

在 Bash 中通过 here-document 调用 Python 3 标准库 json。输入是已有的纯 JSONL EVE 文件，以及从原始日志复制的整数 flow_id。脚本只读 EVE 文件，输出必要的关联字段。

预期精确匹配指定 flow_id，逐行输出关联元数据。本次未处理真实日志，也未启动 Suricata。

## 本地参考原文

- Suricata802EVE日志格式：全文已保存在本机 `知识库/参考资料/引用原文/本地阅读/Suricata802EVE日志格式/原文.html`；许可未核实，未公开分发。
