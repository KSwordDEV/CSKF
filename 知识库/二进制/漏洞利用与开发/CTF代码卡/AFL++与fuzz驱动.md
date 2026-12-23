# AFL++ 持久模式 fuzz 驱动模板（R-CTF-13）

语言/运行时：C11（AFL++ 5.02c 编译器与运行时） ｜ 平台与架构：Linux x86-64（afl-cc/afl-fuzz 5.02c） ｜ 依赖与版本：AFL++ 5.02c（`afl-cc`、`afl-fuzz`、`afl-showmap`、`afl-tmin`）；glibc 运行时 ｜ 前提与权限：仅对自建或获授权的本地 harness 进行 fuzz；允许创建种子/输出目录并在隔离容器调整 core dump 策略 ｜ 动作：用 `__AFL_FUZZ_INIT` 与 `__AFL_LOOP` 编译持久模式驱动，包含仅对输入 `CRASH` 前缀触发 `SIGSEGV` 的合成分支，演示编译、覆盖率索引、fuzz 与崩溃保存 ｜ 占位符：`<HARNESS_BIN>`、`<SEED_DIR>`、`<OUT_DIR>`、`<MAP_FILE>` ｜ 证据状态：靶场实测

## 用途与边界

本卡提供一个最小的 AFL++ 持久模式（persistent mode）C 驱动，用于学习如何用 `afl-cc` 编译、用 `afl-showmap` 查看覆盖率、用 `afl-fuzz -V` 做限时运行并观察崩溃保存。驱动中的 `raise(SIGSEGV)` 是自建的合成崩溃分支，只在输入以 `CRASH` 开头时触发，便于在没有真实漏洞的情况下练习崩溃分类和 `afl-tmin`；不要把它替换成对真实软件的未授权测试。持久模式通过共享内存循环读取测试用例，`__AFL_INIT` 仅在 `__AFL_HAVE_MANUAL_CONTROL` 定义时调用，便于理解 AFL++ 的延迟初始化流程。

## 编译与运行前检查

- 确认 `afl-cc --version` 与 `afl-fuzz --version` 为 AFL++ 5.02c；容器内确保 `afl-fuzz` 能找到 `afl-cc` 生成的二进制。
- 准备两个种子文件：一个是普通文本（例如 `hello`），另一个以 `CRASH` 开头（例如 `CRASHAAAA`），以便在短时限内验证崩溃分支；仅用普通种子时 fuzzer 可能不会在短时限内自行变异出该路径。
- 构建：`afl-cc -O2 -g -o <HARNESS_BIN> afl_harness.c`

## 代码

### 1. afl_harness.c：持久模式循环与输入解析

`parse_input` 检查输入长度与 `CRASH` 前缀，命中时调用 `raise(SIGSEGV)`；随后按 `FZ` 前缀、首字节 `A` 与输入长度产生不同返回值，形成可供覆盖引导比较的分支；`main` 在手动控制宏存在时调用 `__AFL_INIT()`，通过 `__AFL_FUZZ_TESTCASE_BUF` 取得每轮测试用例并在 `__AFL_LOOP(1000)` 中更新 `volatile sink`。若输入为空则直接跳过解析；编译或运行时缺少 AFL++ 宏时，需要确认使用 `afl-cc` 而非普通 `gcc`。

```c
// afl_harness.c 第 1/1 段：AFL++ 持久模式驱动与合成崩溃分支
/*
 * afl_harness.c - persistent-mode fuzz target for AFL++ 5.02c.
 * Input: one fuzz testcase from AFL shared memory (up to 1 MiB).
 * Failure: the synthetic "CRASH" prefix raises SIGSEGV so crash saving and
 * minimization can be demonstrated without a real vulnerability.
 */
#include <signal.h>
#include <stdint.h>
#include <stddef.h>
#include <string.h>
#include <unistd.h>

/* Macro expands to the shared-memory globals and deferred forkserver setup. */
__AFL_FUZZ_INIT();

/* Parse one input, returning a small coverage value and raising on CRASH. */
static int parse_input(const unsigned char *buf, size_t len) {
    /* Empty inputs exercise the early-return edge path. */
    if (len == 0) {
        return 0;
    }
    /* The crash token is deliberately synthetic and easy to match in tests. */
    if (len >= 5 && memcmp(buf, "CRASH", 5) == 0) {
        raise(SIGSEGV);
    }
    /* The FZ branch gives the fuzzer a multi-byte magic comparison target. */
    if (len >= 2 && buf[0] == 'F' && buf[1] == 'Z') {
        /* Only read byte 2 after the prefix check to avoid wild inputs. */
        if (len >= 8) {
            return (int)buf[2];
        }
        return (int)len;
    }
    /* A single-byte branch adds another coverage edge for simple seeds. */
    if (buf[0] == 'A') {
        return 1;
    }
    /* All other inputs take the default path. */
    return 0;
}

int main(void) {
#ifdef __AFL_HAVE_MANUAL_CONTROL
    /* Deferred forkserver waits until libc and globals are initialized. */
    __AFL_INIT();
#endif
    /* Shared-memory buffer avoids a read syscall on every fuzz iteration. */
    unsigned char *buf = __AFL_FUZZ_TESTCASE_BUF;
    /* The loop keeps one process alive for 1000 testcases. */
    while (__AFL_LOOP(1000)) {
        /* Length is refreshed by AFL before each iteration. */
        size_t len = __AFL_FUZZ_TESTCASE_LEN;
        int score = parse_input(buf, len);
        /* Volatile sink keeps the parser result observable to the compiler. */
        volatile int sink = score;
        (void)sink;
    }
    return 0;
}
```
条件：见卡头前提；本段另需在 AFL++ 5.02c 环境用 `afl-cc` 构建且使用支持共享内存/forkserver 的 Linux 环境；`CRASH` 分支只用于自建练习，不得指向真实服务。
检测/噪声：fuzzer 会创建 `afl-fuzz` 进程、持续 fork/执行 `<HARNESS_BIN>` 子进程并写入 `<OUT_DIR>` 中的队列、统计和崩溃文件；合成命中时出现 `SIGSEGV`/`sig:11`；容器内可观察 CPU 使用与文件创建；无网络行为。

## 预期行为与失败分支

编译与覆盖率检查：

`afl-cc -O2 -g -o <HARNESS_BIN> afl_harness.c`

`afl-showmap -o <MAP_FILE> -- <HARNESS_BIN> < <SEED_DIR>/hello`

限时 fuzz（仅隔离容器，用环境变量满足容器内的 crash handler/cpufreq 检查）：

`AFL_I_DONT_CARE_ABOUT_MISSING_CRASHES=1 AFL_SKIP_CPUFREQ=1 afl-fuzz -i <SEED_DIR> -o <OUT_DIR> -V 5 -- <HARNESS_BIN>`

- 正常：`afl-cc` 构建成功；`afl-showmap` 输出 `Captured N tuples` 与 map 大小；`afl-fuzz` 在 5 秒后结束并写入队列/统计；种子含 `CRASH` 前缀时在 `<OUT_DIR>/default/crashes/` 保存 `id:...sig:11...` 文件。
- 构建失败：检查是否使用 `afl-cc`、是否包含 `<signal.h>`、是否处于 AFL++ 5.02c 命令环境；缺少编译器时报错退出。
- `afl-fuzz` 提示 core pattern、CPU 频率或 crash handler 检查失败：这些是容器环境限制，可在隔离环境按提示调整，或使用 `AFL_I_DONT_CARE_ABOUT_MISSING_CRASHES=1` 与 `AFL_SKIP_CPUFREQ=1`；不要在生产主机修改全局 core 配置。
- 未发现崩溃：短时限内普通种子未必能到达 `CRASH` 分支；加入以 `CRASH` 开头的种子确认 harness/崩溃保存链路，再换用真实授权目标。
- 崩溃文件过大或队列膨胀：停止后清理 `<OUT_DIR>`，可用 `afl-tmin -i <CRASH_FILE> -o <MIN_FILE> -- <HARNESS_BIN>` 缩小样例。

## 对应检测观测

隔离容器内可观察 `afl-fuzz` 父进程、`<HARNESS_BIN>` 反复执行与 CPU 占用、`<OUT_DIR>` 新文件、共享内存段；命中合成分支时子进程以 `SIGSEGV` 退出并生成崩溃样本。若启用 auditd/容器审计，会看到 `execve` 链和 `SIGSEGV` 信号记录。该活动只应发生在授权的 fuzz 练习环境；生产终端上没有对应服务创建或网络连接。

## 清理与回滚

停止 `afl-fuzz`，删除 `<SEED_DIR>`、`<OUT_DIR>`、`<MAP_FILE>`、`<HARNESS_BIN>` 和可能的 core 文件；若在隔离容器中临时修改了 core pattern 或 fuzzer 环境变量，退出容器或在实验结束后恢复原配置。不要保留包含崩溃样本的未清理目录在共享仓库中。

## 来源与许可

- AFL++ 官方仓库与文档：<https://github.com/AFLplusplus/AFLplusplus>，版本 5.02c（`afl-fuzz++5.02c`），取得时间 2026-12-23，许可 Apache-2.0。
- 本卡 harness 为本任务自写模板，采用 MIT 许可；示例崩溃分支仅用于自建靶场。

相关入口：[命令卡索引](../CTF命令卡/README.md)、[漏洞利用与开发](../README.md)、[二进制知识库](../../README.md)、[RED-HANDOFF 待办](../../../../RED-HANDOFF.md)。
