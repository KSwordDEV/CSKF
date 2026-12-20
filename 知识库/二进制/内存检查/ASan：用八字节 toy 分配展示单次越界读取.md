# ASan：用八字节 toy 分配展示单次越界读取

将这个原创示例保存为 asan_toy.cc，仅用于独立的 Linux x86-64 Sandbox。程序故意读取分配范围后一字节，不接收文件、网络或设备输入。

```cpp
int main() {
    auto *p = new unsigned char[8]{}; // 合法下标为 0..7，初始化以排除未初始化读取。
    volatile unsigned n = 8; // 保留运行时索引读取，减少编译器常量折叠对教学现象的影响。
    const unsigned char value = p[n]; // 故意的 heap-buffer-overflow；n 等于长度时已越界。
    delete[] p; // 正常路径释放；ASan 在首个错误退出时可能无法到达这里。
    return value; // 消费读值，防止结果成为无用表达式。
}
```

```bash
# 仅是待实验命令；本批不编译、不运行。
# -O1 保留基本优化，-g 输出调试信息，帧指针参数有助于调用栈回溯。
# -fsanitize=address 同时用于编译和最终链接，clang++ 自动链接匹配的 ASan runtime。
# -o 在当前实验目录生成 asan_toy；不要用已有文件名。
clang++ -std=c++17 -O1 -g -fno-omit-frame-pointer -fsanitize=address asan_toy.cc -o asan_toy
```

后续获准运行时，预期报告包含 heap-buffer-overflow、READ of size 1 和分配栈；地址和行号取决于具体构建。这是未定义行为，不同优化器下可能表现不同；没有出现预期报告，并不能说明错误已修复。

出处：[AddressSanitizer 20.1.8 / Introduction、Usage](https://github.com/llvm/llvm-project/blob/llvmorg-20.1.8/clang/docs/AddressSanitizer.rst)。示例为独立编写，对应修复见[先检查 n 小于长度，再执行字节读取](../基础与实践/C++：先检查%20n%20小于长度，再执行字节读取.md)。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

编译命令使用 Bash，环境为 Linux x86-64、Clang/LLVM 20.1.8、C++17 和 compiler-rt 20.1.8。需要独立 Sandbox 及匹配的 ASan runtime。输入固定为八字节堆分配和索引 8。

编译会写出实验程序；运行会故意触发越界，并可能异常退出。获准运行且插桩生效时，预期 ASan 在第一处越界读取处报告错误，以非零状态退出。本次只收录文本，未编译、未执行，没有运行结果。

## 本地参考原文

- [Clang20地址消毒器：全文](../../参考资料/引用原文/Clang20地址消毒器/原文.rst)
