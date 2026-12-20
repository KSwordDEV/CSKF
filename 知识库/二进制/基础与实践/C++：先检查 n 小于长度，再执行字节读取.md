# C++：先检查 n 小于长度，再执行字节读取

这个原创 C++17 小程序在读取前检查下标。输入指针必须指向至少 len 个可读字节；len=0 时允许传入空输入并返回空值。返回类型 std::optional 用来区分读取失败和合法字节值 0。

```cpp
#include <cassert>
#include <cstddef>
#include <optional>

std::optional<unsigned char> read_byte(
    const unsigned char *p, std::size_t len, std::size_t n) {
    // 等于长度也越界；先拒绝，再求值 p[n]。空指针即使 len 错填也拒绝。
    if (p == nullptr || n >= len) return std::nullopt;
    return p[n]; // len 的真实性由拥有此缓冲区的调用方保证。
}

int main() {
    const unsigned char data[8] = {42};
    assert(read_byte(data, 8, 0).value() == 42); // 正常首字节必须保留。
    assert(read_byte(data, 8, 7).value() == 0); // 最后一个合法字节可读。
    assert(!read_byte(data, 8, 8)); // 首个越界下标必须拒绝。
    assert(!read_byte(data, 0, 0)); // 空输入不得读取。
    assert(!read_byte(nullptr, 8, 0)); // 无效指针先失败。
}
```

回归实验须启用断言，不要定义 NDEBUG，并沿用 ASan 的编译、链接插桩。ASan 只能观察实际执行的路径，边界要求仍需用断言检查。函数无法识别悬空指针，也无法识别调用方虚报的 len，缓冲区所有者必须保证真实长度和生命周期。

出处：[AddressSanitizer 20.1.8 / Usage、Limitations](https://github.com/llvm/llvm-project/blob/llvmorg-20.1.8/clang/docs/AddressSanitizer.rst)。修复和断言为原创，针对[八字节分配后的越界读取](../内存检查/ASan：用八字节%20toy%20分配展示单次越界读取.md)。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

示例使用 C++17 标准库，编译环境按 Linux x86-64、Clang 20.1.8 准备。调用方提供有效缓冲区、真实长度和待访问下标，且不能用 NDEBUG 关闭断言。

函数仅读取内存；断言失败会终止实验进程。预期长度范围内返回字节，n>=len 或空指针返回 nullopt，五条回归断言均通过。本次未编译或运行断言，尚无实测结果。

## 本地参考原文

- [Clang20地址消毒器：全文](../../参考资料/引用原文/Clang20地址消毒器/原文.rst)
