# 上游原文归档说明：RTOS 内核安全边界

本目录保存专题主文档 [RTOS 内核安全边界 README](../README.md) 引用与拆解的上游源码、配置与许可原件，按原字节复制，未做中文翻译、注释或改写。取得时间统一为 **2026-12-24**，仅作静态阅读与离线核对。

- 版权与分发边界：MIT（FreeRTOS-Kernel）与 Apache-2.0（Zephyr）上游原文**独立归档，不并入自写 MIT 内容**；其中 FreeRTOS-Kernel 自身也是 MIT 许可，但按本库约定上游原件仍与本库补写正文分目录保存、独立归档，不改变其版权头与许可文本。主文档的中文机制拆解、注释与核对清单为本库补写。
- 证据状态：`静态摘录`（源码按固定提交静态读取；未交叉编译、未在 QEMU 或 MCU 开发板运行）。

## 来源 URL、固定版本与许可

| 子目录 | 上游项目与 URL | 固定 tag 与提交 commit | 许可与许可文件 | 源文件数（不含许可） |
| --- | --- | --- | --- | --- |
| `FreeRTOS-Kernel/` | FreeRTOS/FreeRTOS-Kernel，<https://github.com/FreeRTOS/FreeRTOS-Kernel> | tag `V11.1.0`（大写 V），commit `dbf70559b27d39c1fdb68dfb9a32140b6a6777a0`（轻量 tag，tag 名即指向该 commit） | MIT（源文件 SPDX `MIT`；`LICENSE.md`） | 6 |
| `Zephyr/` | zephyrproject-rtos/zephyr，<https://github.com/zephyrproject-rtos/zephyr> | tag `v4.1.0`，commit `7823374e872145b5bd018bfe447839eb36042611`（annotated tag 对象 `d46356ab689e70ade5c08da19381b8e6655968cc`） | Apache-2.0（源文件 SPDX `Apache-2.0`；`LICENSE` 为 Apache-2.0 全文） | 5 |

说明：任务要求的 FreeRTOS「v11.1.0」对应上游仓库标签 `V11.1.0`（FreeRTOS-Kernel 仓库内核版本标签用大写 `V` 前缀，且 `V11.1.0` 为轻量 tag，`git rev-parse HEAD` 与 tag 指向 commit 相同）。克隆到 `tmp` 临时目录用 `git clone --branch <tag> --depth 1`（Zephyr 加 `--filter=blob:none --sparse`）完成。

## 各文件说明与对应主文档小节

| 归档相对路径 | 原仓库路径 | 选取内容与关键函数/宏 | 对应主文档小节 |
| --- | --- | --- | --- |
| `FreeRTOS-Kernel/portable/MemMang/heap_5.c` | `portable/MemMang/heap_5.c` | 多区域堆分配器：`pvPortMalloc`（L208–285，块头尺寸/对齐加法溢出检查 `heapADD_WILL_OVERFLOW` 与最高位占用标志检查 `heapBLOCK_SIZE_IS_VALID`）、`vPortFree`（L376–420，`configASSERT` 分配标志与空指针链检查、`configHEAP_CLEAR_MEMORY_ON_FREE` 清零分支）、`prvInsertBlockIntoFreeList`（L466–515，相邻块合并）、`vPortDefineHeapRegions`（L534–650，仅可调用一次 `configASSERT( pxEnd == NULL )`、区域起始对齐与递增地址断言、按区域挂入链表而非跨空洞合并） | 2.1 |
| `FreeRTOS-Kernel/tasks.c` | `tasks.c` | 任务创建与栈边界：`tskSTACK_FILL_BYTE`（L120，`0xa5`）、栈初始化 `memset`（L1824）、`xTaskCreate`（L1718–1749）与 `portPRIVILEGE_BIT` 处理（L1809–1817）、`vTaskSwitchContext` 中调用 `taskCHECK_FOR_STACK_OVERFLOW()`（L5056–5100）、`prvTaskCheckFreeStackSpace`（L6307–6320，逐字节扫描未写的 `0xa5` 填充）与 `uxTaskGetStackHighWaterMark`/`2`（L6332–6396） | 2.3 |
| `FreeRTOS-Kernel/include/stack_macros.h` | `include/stack_macros.h` | 栈溢出检测宏四种编译分支：`configCHECK_FOR_STACK_OVERFLOW == 1` 栈指针边界比较（L56–67、L72–84）、`> 1` 栈底 16 字节 `0xa5` 填充破坏检查（L89–104、L109–129）、默认关闭空宏（L134–136，`configCHECK_FOR_STACK_OVERFLOW` 默认 0 见 `FreeRTOS.h` L694–696） | 2.3 |
| `FreeRTOS-Kernel/portable/Common/mpu_wrappers.c` | `portable/Common/mpu_wrappers.c` | MPU 封装 V1（编译条件 `portUSING_MPU_WRAPPERS == 1 && configUSE_MPU_WRAPPERS_V1 == 1`，L51）：`MPU_xTaskCreate`（L58–87，非特权任务先 `portRAISE_PRIVILEGE` 提权、屏蔽 `portPRIVILEGE_BIT` 禁止非特权创建特权任务，再恢复特权）、`MPU_xTaskCreateStatic`（L92–120）、`MPU_vTaskDelay`（L202–219） | 2.2 |
| `FreeRTOS-Kernel/portable/Common/mpu_wrappers_v2.c` | `portable/Common/mpu_wrappers_v2.c` | MPU 封装 V2（`configUSE_MPU_WRAPPERS_V1 == 0`，`FreeRTOS.h` L85–87 默认即 V2）：`INDEX_OFFSET`（L64，`1`）、`CONVERT_TO_EXTERNAL_INDEX`/`CONVERT_TO_INTERNAL_INDEX`（L109–114，句柄以池索引加偏移表示而非原始 TCB 指针）、`MPU_xTaskCreate`（L1547–1584，`PRIVILEGED_FUNCTION`，只允许带 `portPRIVILEGE_BIT` 的调用创建特权任务，外部句柄写回池索引）、`MPU_xTaskCreateStatic` 与 ACL 默认自访问授权（L1591–1620） | 2.2 |
| `FreeRTOS-Kernel/include/FreeRTOS.h` | `include/FreeRTOS.h` | 安全相关配置宏默认值：`configUSE_MPU_WRAPPERS_V1` 默认 `0`（L85–87）、`configCHECK_FOR_STACK_OVERFLOW` 默认 `0`（L694–696）、`configAPPLICATION_ALLOCATED_HEAP` 默认 `0`（L2770–2772）、`configENABLE_HEAP_PROTECTOR` 默认 `0`（L2774–2776） | 2.1–2.4 |
| `FreeRTOS-Kernel/LICENSE.md` | `LICENSE.md` | MIT 许可证全文 | 来源与许可 |
| `Zephyr/kernel/userspace.c` | `kernel/userspace.c` | 用户模式对象与内存边界：`thread_perms_test`（L649–662，公开对象或按线程位图授权判断）、`dump_permission_error`/`k_object_dump_error`（L664–699，权限/类型/未初始化错误日志字符串）、`z_impl_k_object_access_grant`/`access_revoke`/`release`/`access_all_grant`（L701–731）、`k_object_validate`（L733–760，`-EBADF`/`-EPERM`/`-EINVAL`/`-EADDRINUSE` 顺序）、`user_copy`/`k_usermode_from_copy`/`k_usermode_to_copy`（L838–862，`K_SYSCALL_MEMORY_READ/WRITE` 权限检查）、`k_usermode_string_alloc_copy`（L864–895，长度上限、加法溢出与 TOCTOU 二次终止符保护注释）、`handler_bad_syscall`/`handler_no_syscall`（L986–1015，记录日志后 `arch_syscall_oops`）与 `#include <zephyr/syscall_dispatch.c>`（L1018） | 2.4、2.5 |
| `Zephyr/include/zephyr/syscall.h` | `include/zephyr/syscall.h` | 系统调用声明与校验约定：`z_impl_k_foo`/`z_vrfy_k_foo` 命名约定（L23–48）、`_k_syscall_handler_t` 参数净化、内存访问检查与“即使无返回值也返回 0 以防寄存器泄漏到用户态”说明（L50–89）、`z_syscall_trap` 用户态陷入判定（L91–107）、`k_is_user_context`（L109–122） | 2.4 |
| `Zephyr/scripts/build/gen_syscalls.py` | `scripts/build/gen_syscalls.py` | 系统调用编组/验证包装生成器：`marshall_defs`（L342–373，生成 `z_vrfy_<fn>` 声明与 `z_mrsh_<fn>` 包装、`more` 参数指针的 `K_SYSCALL_MEMORY_READ` 检查）、系统调用分发表生成（L506–518，`[K_SYSCALL_BAD] = handler_bad_syscall` 兜底项） | 2.4 |
| `Zephyr/modules/Kconfig.mcuboot` | `modules/Kconfig.mcuboot` | Zephyr 侧 MCUboot Kconfig：`BOOTLOADER_MCUBOOT`（L13–34，`ROM_START_OFFSET` 镜像头偏移）、`MCUBOOT_SIGNATURE_KEY_FILE`（L38–49，PEM 密钥路径与 `zephyr.signed.bin` 产物）、`MCUBOOT_IMGTOOL_SIGN_VERSION`（L92–99）、`MCUBOOT_IMGTOOL_OVERWRITE_ONLY`（L101–105）、`MCUBOOT_GENERATE_UNSIGNED_IMAGE`（L115–120）、`MCUBOOT_GENERATE_CONFIRMED_IMAGE`（L122–131） | 2.6 |
| `Zephyr/cmake/mcuboot.cmake` | `cmake/mcuboot.cmake` | Zephyr 构建期 `imgtool sign` 调用生成（L19–50 密钥缺失警告/失败分支、L61–84 `slot0_partition`/`slot1_partition` 设备树读取与 `--slot-size`/`--header-size`、L99–118 `--key`/`--overwrite-only`/RAM load 参数、L128–154 `imgtool sign` 与 `--pad --confirm` 确认镜像生成） | 2.6 |
| `Zephyr/LICENSE` | `LICENSE` | Apache License 2.0 全文 | 来源与许可 |

## 排除范围与校验

- 未复制整个内核仓库、驱动与板级目录、vendor 第三方模块、测试二进制与构建输出；`mpu_wrappers_v2.c` 体量约 221 KB（完整文件保留以便核对外部句柄索引到内部 TCB 校验），`tasks.c` 约 352 KB，均远小于单文件 5 MB 上限。
- 本目录未包含具体 MCU SoC 的 MPU port 实现（`portMPU_TYPE` 与区域编程寄存器随 ARMv7-M/ARMv8-M port 而异），主文档只按归档内核通用代码核对边界并在对应处标注「MPU port 细节写卡时核对」。
- `SHA256SUMS.txt` 记录本目录除自身外全部文件的 SHA-256（含本 `README.md` 与许可文件），每行 `<hash>  <相对路径>`（相对本目录，正斜杠分隔）。
