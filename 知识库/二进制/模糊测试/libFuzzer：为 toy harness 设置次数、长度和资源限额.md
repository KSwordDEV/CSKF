# libFuzzer：为 toy harness 设置次数、长度和资源限额

下面的 Bash 命令使用[一字节长度前缀 harness](libFuzzer：为一字节长度前缀编写无%20I%20O%20harness.md) 中的完整 fuzz_toy.cc。实验前须准备独立、可丢弃的 toy-lab 目录，并通过容器或虚拟机另设磁盘、内存和 CPU 硬限额。命令在此仅收录，尚未执行。

```bash
# 在空实验目录内操作；输出名不得覆盖用户已有文件。
# fuzzer 提供 main 与覆盖率插桩，address 为被测代码启用内存错误检测。
clang++ -std=c++17 -O1 -g -fno-omit-frame-pointer -fsanitize=fuzzer,address fuzz_toy.cc -o fuzz_toy
# 每个目录均位于本次实验工作区；引擎会向 corpus 添加新覆盖输入。
mkdir corpus artifacts
# 构造一个合法种子：长度 1、负载 0x41；printf 使用 Bash 的内建实现。
printf '\x01\x41' > corpus/one-byte
# runs 是有限次调用预算；max_total_time 是附加墙钟预算，不是精确计时器。
# max_len=17 容纳 1 字节头+最多16字节负载；timeout=2 限制单次输入耗时。
# rss_limit_mb 是引擎检查阈值，会有检查间隔；不等同 OS 硬限制。
# artifact_prefix 的尾斜杠指定异常输入输出目录，避免散落在工作目录。
./fuzz_toy corpus -runs=10000 -max_total_time=30 -max_len=17 -timeout=2 -rss_limit_mb=512 -artifact_prefix=artifacts/
```

失败后应保留触发输入、完整诊断和工具链版本，再单独复核。超时和触及内存阈值也可能产生 artifact，不能都记成越界。用完预算却没有告警，只能说明已执行的路径没有报告错误。corpus 和 artifacts 的磁盘占用须靠外部配额限制，这组参数没有为它们设置硬上限。

出处：[LLVM 20.1.8 LibFuzzer / Usage、Options](https://github.com/llvm/llvm-project/blob/llvmorg-20.1.8/llvm/docs/LibFuzzer.rst)。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

环境为 Linux x86-64、Clang/compiler-rt 20.1.8 和 Bash，不是 Android/iOS 设备命令。需要独立 Sandbox、完整 fuzz_toy.cc，以及预先配置好的操作系统资源和磁盘配额。输入限于自造 toy 长度前缀数据，工作目录应为空。

实验会编译并运行 toy，写入 corpus/artifacts。预期达到次数或时间预算后结束；错误可能使引擎提前停止并生成输入 artifact。本次未建目录、未编译、未 fuzz，没有运行次数、覆盖率或告警证据。

## 本地参考原文

- [LLVM20覆盖引导模糊测试：全文](../../参考资料/引用原文/LLVM20覆盖引导模糊测试/原文.rst)
