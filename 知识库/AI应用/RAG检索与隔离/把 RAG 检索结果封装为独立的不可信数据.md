# 把 RAG 检索结果封装为独立的不可信数据

适用于 Python 3.11+。hits 是已通过租户和文档权限检查、按相关性排序的有限列表。每项使用本应用自定义的字符串字段：fragment_id 是可展开的本地片段 ID，version 固定其版本，source_id 标明来源，reference 包含原文版本及小节或行号定位，conditions 写全适用环境和必要前提，text 保存可独立理解的完整 Markdown 单元及代码围栏。上游须先校验这些字段，存储须支持按 fragment_id 与 version 展开到同一版本。

budget 是留给 content 字符串的 token 余额，须为非负整数；调用方已扣除系统指令、历史、工具定义、消息框架及输出预留。count_tokens 须匹配目标模型，计算实际 JSON 字符串的 token 数。函数按原顺序贪心选择候选条目。

```python
import json

def evidence_message(hits, budget, count_tokens):
    items = []
    def encode(rows):
        # 预算覆盖 JSON 键、来源、条件、转义和正文，避免只计算 text。
        return json.dumps({"type": "retrieval_evidence", "untrusted": True, "items": rows}, ensure_ascii=False)
    if count_tokens(encode([])) > budget:
        raise ValueError("budget cannot hold the empty envelope")
    for hit in hits:
        # 原样保留整个单元；任何字段都不按字符切片。
        item = {key: hit[key] for key in ("fragment_id", "version", "source_id", "reference", "conditions", "text")}
        if count_tokens(encode(items + [item])) > budget:
            # 整篇放不下则改为展开引用，仍保留版本、来源、定位和完整条件。
            item = {key: value for key, value in item.items() if key != "text"}
            item["expand_id"] = hit["fragment_id"]
        if count_tokens(encode(items + [item])) <= budget:
            items.append(item)  # 引用也放不下就跳过；继续考虑后续较小单元。
    return {"role": "user", "content": encode(items)}
```

只有 expand_id、没有 text 的条目用于按 fragment_id 与 version 展开；取得完整正文前，只能用它定位材料。展开时须重新校验访问权限，另行分配预算。role/content 交给应用消息适配器，其余封装字段由应用自定义。JSON 编码和 untrusted 标签用于标记数据边界，不能保证阻断提示注入；服务端仍须独立检查工具权限和参数。

官方依据：[OWASP — Structured Prompts with Clear Separation、Agent-Specific Defenses](https://cheatsheetseries.owasp.org/cheatsheets/LLM_Prompt_Injection_Prevention_Cheat_Sheet.html)。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

预期结果：构造的应用内部证据消息中，content 按所提供计数器不超过 budget；完整正文或展开引用都保留版本、来源、定位和完整条件。引用也超预算时跳过该项，空封装超预算时则报错。本次仅静态解析，未执行函数或调用模型。

## 本地参考原文

- [OWASP大模型提示注入防护：全文](../../参考资料/引用原文/OWASP大模型提示注入防护/原文.html)
