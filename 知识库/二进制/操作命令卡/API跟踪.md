# API 调用跟踪（R-BIN-09）

- 服务：本地 ELF 可执行文件（导入函数调用跟踪） ｜ 端口：— ｜ 动作：静态定位导入函数调用点，动态截获参数与返回值 ｜ 工具：`objdump`、`radare2`、`ltrace`、`gdb`；`API Monitor`（Windows，文档核对） ｜ 适用系统与版本：Linux x86-64；核对版本 `radare2` 6.0.5、GDB 18.1、`ltrace` 0.7.x ｜ 前提：样本可执行、具备动态分析环境；先静态定位导入函数，再动态断点验证 ｜ 占位符：`<ELF>`、`<ARG>`、`<OUT>` ｜ 证据状态：靶场实测

## 静态定位导入函数

`objdump -d <ELF> | grep -E '<[a-z_]+@plt>'`
条件：需要先从反汇编里找 PLT 桩与导入函数名时使用，无需运行样本。
作用：`objdump -d` 反汇编代码节，`grep -E` 按 `<函数@plt>` 形式过滤出 PLT 条目（本地代码调用外部函数的跳板）。

`r2 -q -c 'aaa; afl~imp' <ELF>`
条件：需要用 radare2 一次列出分析后的导入桩函数时使用。
作用：`-q` 静默启动，`-c` 执行命令串，`aaa` 做全量分析，`afl` 列函数并用 `~imp` 过滤出 `sym.imp.*` 导入桩。

`r2 -q -c 'aaa; axt @ sym.imp.getenv' <ELF>`
条件：已知某个导入函数（示例 `getenv`）、要找哪些代码调用了它时使用。
作用：`axt` 列出指向该符号的交叉引用，即调用点地址；换函数名只需把 `sym.imp.getenv` 改成 `sym.imp.<函数>`。

判读：`afl~imp` 会列出 `sym.imp.getenv`、`sym.imp.strcpy`、`sym.imp.puts`、`sym.imp.printf` 一类条目；`main` 反汇编中可见 `call <地址> <getenv@plt>` 一类调用。PLT 桩地址就是导入函数在本地代码里的入口，断点下在 `getenv@plt` 即可截获所有调用。

## 动态参数跟踪

`ltrace ./<ELF> <ARG>`
条件：不调试、直接观察库调用参数与返回值时使用；`<ARG>` 为传给样本的参数。
作用：`ltrace` 逐行打印库函数名、实参与 `= 返回值`。

`gdb -q ./<ELF>`
条件：需要进入 GDB 在符号或 PLT 断点上查看参数寄存器时使用。
作用：`-q` 不打印版本横幅，加载样本后停在交互式提示符。

`break getenv`
条件：进入 GDB 后，要在 `getenv` 入口下断点时使用；未走 PLT 时改断 `getenv@plt`。
作用：`break` 按符号名设断点，命中时停在函数入口。

`run <ARG>`
条件：断点设好后带参数启动样本。
作用：`run` 运行程序并把 `<ARG>` 作为命令行参数，命中断点后停下。

`x/s $rdi`
条件：命中断点后查看第 1 个参数（x86-64 System V 调用约定下指针参数在 `rdi`）时使用。
作用：`x/s` 把 `$rdi` 指向的地址按 C 字符串输出。

`finish`
条件：想跳过函数体、直接看返回值时使用。
作用：`finish` 运行到当前函数返回，返回值在 `rax`（可用 `p/x $rax` 查看）。

判读：`ltrace` 输出形如 `getenv("MAGIC_SECRET_TOKEN") = nil`、`strcpy(0x7ff..., "hello") = 0x7ff...`、`printf("hello %s\n", "hello") = 12`。`printf` 的返回值 `12` 是输出字符计数，不是错误码；`getenv` 返回 `nil` 说明该环境变量未设置。GDB 在函数入口停下后 `$rdi` 指向参数字符串，可核对调用实参。

## 把调用链串起来

`r2 -q -c 'aaa; axt @ sym.imp.strcmp' <ELF>`
条件：需要看调用者与被调用者关系，确认比较类导入被哪些函数使用时。
作用：`axt` 反向交叉引用列出调用该 PLT 桩的地址。

`ltrace -o <OUT> ./<ELF> <ARG> && cat <OUT>`
条件：需要把库调用记录落盘、之后再按 `= ` 切分返回值时使用。
作用：`-o` 把库调用日志写入 `<OUT>` 而非标准错误，`&& cat <OUT>` 输出日志内容。

判读：`getenv` 拿到的值若流向下游 `strcpy`/`system`，就是配置注入线索；`strcmp`/`strncmp` 拿的是用户输入时，多和校验逻辑相关。Windows 侧用 API Monitor 的调用树看“哪个模块调用了 `VirtualAlloc`/`WriteProcessMemory`”（文档核对）。

## 预期输出与失败分支

- `ltrace` 无输出 → 静态链接的二进制没有库调用，改用 `strace`；或检查符号是否被 `strip`。
- GDB 在 `getenv` 断点停不下来 → PLT 被优化成 GOT 直调；改断 `getenv@plt`，或用 `catch syscall`。
- 参数地址看起来是乱码 → 可能是结构体指针或宽字符，改 `x/16wx $rdi` 或 `x/ws $rdi` 再看。

## 对应检测观测

- 导入函数的组合本身就是能力指纹：`getenv` + `strcpy` + `system` 暗示读取配置后执行；`VirtualAlloc` + `VirtualProtect` + `CreateThread` 暗示内存执行。
- 相关检测规则见 [检测响应/YARA文件规则](../../检测响应/YARA文件规则/README.md) 与 [检测响应/免杀与终端规避](../../检测响应/免杀与终端规避/README.md)。

## 来源与许可

- `ltrace`/GDB/`radare2` 实测；API Monitor 部分对照官方文档；项目自行补写，许可 MIT。
