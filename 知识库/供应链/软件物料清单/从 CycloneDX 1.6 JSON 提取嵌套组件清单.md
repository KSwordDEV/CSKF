# 从 CycloneDX 1.6 JSON 提取嵌套组件清单

输入为可信、小型 CycloneDX 1.6 JSON；组件既可能在顶层 components，也可能嵌套在组件的 components。metadata.component 本身描述 BOM 主对象，本查询不把它单独加入清单。

```bash
# Bash + jq 1.7；先检查格式/版本，避免把其他 SBOM 当成空清单。
jq -r '
  if .bomFormat != "CycloneDX" or .specVersion != "1.6" then
    error("expected CycloneDX JSON 1.6")
  else
    (.components // [])[]
    # 只沿 components 子树下降，避免把 evidence 等其他对象当作组件。
    | recurse((.components // [])[])
    | [.name, (.version // ""), (.purl // "")] | @tsv
  end
' bom.cdx.json
```

purl 和 version 都可能缺失，空列用于保留字段位置；依赖边在 dependencies 中，需另行查询。查询列出的是声明的组件，关联漏洞时还需核对生态、版本、标识及可利用条件。

官方依据：[CycloneDX 1.6 JSON Reference — components、version、purl](https://cyclonedx.org/docs/1.6/json/)、[jq 1.7 recurse](https://jqlang.org/manual/v1.7/)。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

在 Bash 中使用 jq 1.7 读取小型 CycloneDX 1.6 JSON 文件 bom.cdx.json。查询只读文件，沿 components 递归，输出 TSV。

预期逐行输出顶层及嵌套组件的 name、version、purl；格式或版本不符时 jq 报错。本次未运行查询。

## 本地参考原文

- CycloneDX的JSON格式规范：全文已保存在本机 `知识库/参考资料/引用原文/本地阅读/CycloneDX的JSON格式规范/阅读原文第1部分.md`；许可未核实，未公开分发。
- [jq第1.7版手册：全文](../../参考资料/引用原文/jq第1.7版手册/原文正文.md)
