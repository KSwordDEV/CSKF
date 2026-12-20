# 用 YARA 找出同时可写可执行的 PE 节

输入是已保存的 PE 文件，YARA >=4.0 并包含 `pe` 模块。此规则检查节表声明的标志；磁盘节属性与进程运行时页面权限分别取证。

```yara
import "pe"
rule lab_small_pe_wx_section
{
    condition:
        // 1MB 是本任务处理范围；pe.is_pe 用解析结果确认 PE，不只依赖 MZ 两字节。
        filesize <= 1MB and pe.is_pe and
        // YARA 4.0 支持直接遍历模块数组；空节数组不会满足 any。
        for any section in pe.sections : (
            // 两个掩码分别确认 EXECUTE 和 WRITE 位，避免误写成任意一个置位即可。
            (section.characteristics & pe.SECTION_MEM_EXECUTE) != 0 and
            (section.characteristics & pe.SECTION_MEM_WRITE) != 0
        )
}
```

正样本条件：有效 PE，大小不超过 1 MiB，至少一个节同时置位 WRITE / EXECUTE。反样本条件：仅 READ / EXECUTE 的 `.text` 节不命中。某些正常压缩器或旧编译工具也会生成 W+X 节，需结合发布来源、签名验证及运行证据分析。PE 时间戳与节名可修改，不作为可信生成时间或家族结论。

## 出处与证据状态
- https://github.com/VirusTotal/yara/blob/master/docs/modules/pe.rst — is_pe；sections.characteristics；SECTION_MEM_EXECUTE；SECTION_MEM_WRITE
- https://github.com/VirusTotal/yara/blob/master/docs/writingrules.rst — Iterators，YARA 4.0

规则及中文注释为本项目编写，尚未在本机执行 YARA 验证。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

使用带 pe 模块的 YARA >=4.0，检查已保存、大小不超过 1 MiB 的 PE。这里只做静态文件检查，不加载或运行 PE。

预期存在同时含 WRITE、EXECUTE 节位的小型 PE 成为候选；正常打包程序也可能命中。

## 本地参考原文

- [YARA规则编写：全文](../../参考资料/引用原文/YARA规则编写/原文.rst)
- [YARA的PE模块：全文](../../参考资料/引用原文/YARA的PE模块/原文.rst)
