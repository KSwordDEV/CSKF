# libFuzzer：为一字节长度前缀编写无 I/O harness

将这个原创 C++17 示例保存为 fuzz_toy.cc。toy 格式用首字节声明负载长度，最多接受 16 字节负载，合法负载后的尾随字节会被忽略。它不解析真实协议或软件文件。

```cpp
#include <cstddef>
#include <cstdint>
#include <cassert>

static int parse(const std::uint8_t *data, std::size_t size) {
    if (size == 0) return -1; // 读取长度字段前先拒绝空输入。
    const std::size_t count = data[0];
    // 先减已确认存在的一字节头，再比较；避免未检查的加法或减法。
    if (count > 16 || count > size - 1) return -1;
    int total = 0; // 最大 16*255=4080，普通 32 位 int 可容纳。
    for (std::size_t i = 0; i < count; ++i) total += data[1 + i];
    return total;
}

extern "C" int LLVMFuzzerTestOneInput(
    const std::uint8_t *data, std::size_t size) {
    // 不保存 data 指针；同一进程会反复调用入口，不能依赖上次输入或全局残留。
    const int value = parse(data, size);
    assert(value >= -1 && value <= 4080); // -1 是输入拒绝；其余是有界字节和。
    return 0; // 交还 fuzzer，不用 exit() 中止引擎。
}
```

main 由引擎提供，harness 不再定义。格式错误时返回 -1 是正常拒绝输入，不应把每次拒绝都转成崩溃。示例只检查返回范围和内存安全，没有建立完整的语义判定标准。

出处：[LLVM 20.1.8 LibFuzzer / Fuzz Target](https://github.com/llvm/llvm-project/blob/llvmorg-20.1.8/llvm/docs/LibFuzzer.rst)。配套命令见[为 toy harness 设置次数、长度和资源限额](libFuzzer：为%20toy%20harness%20设置次数、长度和资源限额.md)。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

使用 Linux x86-64、Clang/compiler-rt 20.1.8、C++17、libFuzzer 和 ASan，不能定义 NDEBUG。输入为引擎提供的任意 bytes，按首字节解释 toy 负载长度。代码只计算局部有界整数和，没有文件、网络或设备 I/O。

预期解析函数拒绝空输入和截断输入，合法输入返回 0..4080 的和；harness 入口每次返回 0，不主动退出引擎。本次未编译或运行 fuzzing，没有覆盖率证据，也不能据此得出无缺陷结论。

## 本地参考原文

- [LLVM20覆盖引导模糊测试：全文](../../参考资料/引用原文/LLVM20覆盖引导模糊测试/原文.rst)
