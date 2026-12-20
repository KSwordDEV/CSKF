# 用 YARA 筛出小文件的 PNG 文件头

输入是用户指定的已保存文件；规则用于文件扫描，不用于进程内存。保存为 `small_png.yar`，后续可交由 YARA 4.x 文件扫描接口使用，本次未执行。

```yara
rule lab_small_png_header : file_format
{
    meta:
        purpose = "header triage only"
    strings:
        // PNG 固定八字节头；末尾 0A 也属于签名，不能只匹配可见的 PNG。
        $png = { 89 50 4E 47 0D 0A 1A 0A }
    condition:
        // 8 是签名长度；64KB 为本任务的分流上限，KB 在 YARA 中等于 1024 字节。
        // at 0 将位置固定到文件开头，避免把文档中间提及 PNG 的字节当成文件头。
        filesize >= 8 and filesize <= 64KB and $png at 0
}
```

按规则条件，恰好八字节的签名也会命中，完整 PNG 还需图像解析器验证；大于 65536 字节的正常 PNG 会被本分流规则排除。文件后缀不参与判断。命中仅说明头部与大小条件成立，不能据此判定恶意。

## 出处与证据状态
- https://github.com/VirusTotal/yara/blob/master/docs/writingrules.rst — Hexadecimal strings；String offsets or virtual addresses；File size
- https://www.w3.org/TR/PNG-Structure.html — 3.1 PNG file signature：十进制 137 80 78 71 13 10 26 10

规则及中文注释为本项目编写，尚未在本机执行 YARA 验证。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

使用 YARA 4.x，输入为单个已保存、大小在 8..65536 字节范围内的文件。后续扫描只读指定文件；本次只保存规则。

预期 PNG 签名在偏移 0 且文件大小为 8..65536 字节时命中；这不能证明文件完整或恶意。

## 本地参考原文

- [YARA规则编写：全文](../../参考资料/引用原文/YARA规则编写/原文.rst)
- PNG文件结构规范：全文已保存在本机 `知识库/参考资料/引用原文/本地阅读/PNG文件结构规范/原文.html`；许可未核实，未公开分发。
