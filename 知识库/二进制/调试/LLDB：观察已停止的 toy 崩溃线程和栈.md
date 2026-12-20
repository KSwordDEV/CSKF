# LLDB：观察已停止的 toy 崩溃线程和栈

这组观察命令用于独立 Sandbox：实验负责人已在 LLDB 中启动并停止自有 toy，构建带 -g，局部变量名为 n。示例不包含启动、附加真实进程或生成转储的步骤。

```text
# 列出线程及 stop reason；先确认是异常/信号、断点还是手工中断。
thread list
# 打印全部线程的调用栈；故障线程以 thread list 的停止原因核对。
thread backtrace all
# 选择当前线程的最内层帧；若它属于运行库，改选栈里最近的自有源码帧号。
frame select 0
# 仅查看一个标量局部变量；不用 expression、po 或 frame variable -o 调用目标对象方法。
frame variable n
```

变量被优化掉时，应记录 unavailable/optimized out，不猜测数值。ASan 检测错误后主动终止，停点可能位于运行库；真实越界位置要按 ASan 报告中首次非法访问的调用栈核对。记录模块、符号和源码行，遇到可能因内存破坏而失真的栈时再核实。

出处：[LLDB 20.1.8 Tutorial / Examining Thread State、Examining Stack Frame State](https://github.com/llvm/llvm-project/blob/llvmorg-20.1.8/lldb/docs/use/tutorial.rst)。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

环境为 Linux x86-64、LLDB 20.1.8 和自有带符号 toy，需要独立 Sandbox 及实验负责人预先建立的已停止调试会话。输入是 toy 的停止状态和匹配的调试符号。

命令只查询线程栈和标量，不继续执行，也不调用目标函数。输出可能包含局部数据，因此仅用于 toy。预期可记录停止原因、故障线程和自有源码帧，但缺失符号及编译优化会限制可见信息。本次未启动 LLDB、未附加任何进程，没有真实崩溃证据。

## 本地参考原文

- [LLDB使用教程：全文](../../参考资料/引用原文/LLDB使用教程/原文.rst)
