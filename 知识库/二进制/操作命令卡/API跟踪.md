# API 调用跟踪（R-BIN-09）

- 适用系统与版本：Linux；实测 `ltrace`、GDB 18.1、`radare2` 6.0.5。Windows 侧 API Monitor 文档核对。
- 前提：静态定位导入函数 → 动态断点验证参数。
- 占位符：`<ELF>`、`<ARG>`。
- 证据状态：靶场实测（`work/redteam/lab-20261229/raw/run1.txt` 第 715–730 行、`raw/run2.txt` 第 28–79、133–138 行）。

## 静态定位导入函数

```bash
# 看 ELF 的 PLT 与导入符号
objdump -d <ELF> | grep -E '<[a-z_]+@plt>'
r2 -q -c 'aaa; afl~imp' <ELF>
# 找调用点：谁 call 了这个 PLT
r2 -q -c 'aaa; axt @ sym.imp.getenv' <ELF>
```

实测（`run1.txt:715-730`）：`afl~imp` 列出 `sym.imp.getenv`（`0x1030`）、`sym.imp.strcpy`（`0x1040`）、`sym.imp.puts`（`0x1050`）、`sym.imp.printf`（`0x1060`）；`main` 反汇编里 `0x11d5: call 0x1030 <getenv@plt>`、`0x1214: call 0x117f <greet>`。判读：PLT 桩地址就是导入函数在本地代码里的入口，断点下在 `getenv@plt` 即可截获所有调用。

## 动态参数跟踪

```bash
# 不调试直接看库调用参数与返回值
ltrace ./<ELF> <ARG>
# GDB：在 PLT 断点，看 rdi/rsi 参数
gdb -q ./<ELF>
(gdb) break getenv
(gdb) run <ARG>
(gdb) x/s $rdi          # 第 1 个参数是 C 字符串
(gdb) finish            # 看返回值 rax
```

实测（`run2.txt:133-138`）：`ltrace` 输出 `getenv("MAGIC_SECRET_TOKEN") = nil`、`strcpy(0x7ffea4f55f10, "hello") = 0x7ffea4f55f10`、`printf("hello %s\n", "hello") = 12`；GDB 断点段（`run2.txt:28-49`）在 `greet` 处 `rdi=0x7fffffffde1e` 指向参数串。判读：`ltrace` 的返回值 `12` 是 `printf` 的字符计数，不是错误码；`getenv` 返回 `nil` 说明环境变量没设。

## 把调用链串起来

```bash
# 看调用者与被调用者的关系（xref 反向）
r2 -q -c 'aaa; axt @ sym.imp.strcmp' <ELF>
# 跟踪日志：把 ltrace 输出按 `= ` 切出返回值
ltrace -o /tmp/api.log ./<ELF> <ARG> && cat /tmp/api.log
```

判读要点：`getenv` 拿到的值若流向下游 `strcpy`/`system`，就是配置注入；若 `strcmp`/`strncmp` 拿的是用户输入，多和校验逻辑相关。Windows 侧用 API Monitor 的调用树看「哪个模块调了 `VirtualAlloc`/`WriteProcessMemory`」。

## 失败输出与下一分支

- `ltrace` 无输出 → 静态链接的二进制没有库调用，只靠 `strace`；或设置了 `LD_BIND_NOW` 影响不大，检查是否 `strip` 掉符号。
- GDB 在 `getenv` 断点停不下来 → PLT 被优化成 GOT 直调；断在 `getenv@plt` 或用 `catch syscall`。
- 参数地址看起来是乱码 → 可能是结构体指针或宽字符，改 `x/16wx $rdi` 或 `x/s` 换 `x/ws`。

## 对应检测观测

- 导入函数的组合本身就是能力指纹：`getenv` + `strcpy` + `system` 暗示读取配置后执行；`VirtualAlloc` + `VirtualProtect` + `CreateThread` 暗示内存执行。
- 相关检测规则见 [检测响应/YARA文件规则](../../检测响应/YARA文件规则/README.md) 与 [检测响应/免杀与终端规避](../../检测响应/免杀与终端规避/README.md)。

## 来源与许可

- `ltrace`/GDB/`radare2` 实测；API Monitor 部分对照官方文档；项目自行补写，许可 MIT。原始输出 `work/redteam/lab-20261229/raw/run1.txt`、`raw/run2.txt`（本地）。
