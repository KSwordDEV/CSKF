# 筛出 SPDX 2.3 中许可证结论待复核的包

```bash
# Bash + jq 1.7；字段名以 SPDX 2.3 JSON schema 为准。
jq -r '
  if .spdxVersion != "SPDX-2.3" then error("expected SPDX-2.3") else
    (.packages // [])[]
    # NOASSERTION 表示尚无断言；缺失字段也加入待复核队列。
    | select(.licenseConcluded == null or .licenseConcluded == "NOASSERTION")
    # SPDXID 在同一文档内定位包；版本允许缺失，不据此猜测。
    | [.SPDXID, .name, (.versionInfo // ""), (.licenseConcluded // "missing")]
    | @tsv
  end
' bom.spdx.json
```

清单用于分配许可证复核任务；licenseDeclared 是供应方声明，licenseConcluded 是分析结论，二者保留独立语义。此查询未校验整个 schema，输入应先经过 SPDX 2.3 格式校验。

官方依据：[SPDX 2.3 JSON Schema — packages、licenseConcluded、versionInfo](https://github.com/spdx/spdx-spec/blob/v2.3/schemas/spdx-schema.json)、[jq 1.7](https://jqlang.org/manual/v1.7/)。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

在 Bash 中用 jq 1.7 读取已校验的 SPDX 2.3 JSON 文件 bom.spdx.json。查询只读文件，输出待复核包清单。

预期列出许可证分析结论缺失或为 NOASSERTION 的包，并保留文档内 SPDXID。本次未处理真实 SBOM。

## 本地参考原文

- [SPDX第二版格式模式：全文](../../参考资料/引用原文/SPDX第二版格式模式/原文.json)
- [jq第1.7版手册：全文](../../参考资料/引用原文/jq第1.7版手册/原文正文.md)
