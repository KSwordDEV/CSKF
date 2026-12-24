# RTOS 内核安全边界：FreeRTOS V11.1.0 与 Zephyr v4.1

## 1. 标题与范围

本文对应红队补缺条目 R-DEEP-002，补齐此前 R-HW 命令卡只覆盖固件解析/仿真而缺少 RTOS 内核机制的问题。范围分两部分：FreeRTOS-Kernel `V11.1.0` 的 `heap_5` 多区域堆分配器、MPU 封装（V1/V2）与任务栈边界；Zephyr `v4.1.0` 的用户模式与系统调用校验/分派边界，以及 Zephyr 构建侧 MCUboot 镜像签名/确认配置。文末给出镜像符号与内存布局基线方法、检测观测清单与许可出处。

- 上游原件：固定提交源码与许可证已归档在 [上游原文/README.md](上游原文/README.md)，逐文件哈希见 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。下文引用的行号均对应 `上游原文/<项目>/` 下的归档文件。
- 证据状态：**静态摘录**。全部代码与配置片段取自固定提交静态读取；未交叉编译内核、未链接固件、未在 QEMU 或 MCU 上运行。本文给出的 `readelf`/`nm` 核对命令为工具参数文档核对，未在本批对特定 ELF 执行。
- 安全边界与占位符：只用于自有 RTOS 固件、隔离授权靶场与离线分析。`<...>` 尖括号内为占位符，执行前替换为实际本地路径或数值，勿原样输入 shell。

## 2. 机制与源码拆解（静态摘录）

### 2.1 FreeRTOS `heap_5`：多区域堆、块头元数据与堆保护默认关闭

`heap_5` 与 `heap_4` 的主要区别是可以管理多块不连续内存区域（`HeapRegion_t` 数组），适合把离散 RAM bank 纳入同一个内核堆。它通过地址有序的单一空闲块链表串联各区域，但**不会跨不相邻的物理空洞合并块**。

1. **区域注册只执行一次，地址须递增且首尾对齐**：[heap_5.c](上游原文/FreeRTOS-Kernel/portable/MemMang/heap_5.c) `vPortDefineHeapRegions`（`portable/MemMang/heap_5.c:534-650`）：

```c
    /* Can only call once! */
    configASSERT( pxEnd == NULL );

    #if ( configENABLE_HEAP_PROTECTOR == 1 )
    {
        vApplicationGetRandomHeapCanary( &( xHeapCanary ) );
    }
    #endif
    ...
        if( ( xAddress & portBYTE_ALIGNMENT_MASK ) != 0 )
        {
            xAddress += ( portBYTE_ALIGNMENT - 1 );
            xAddress &= ~( portPOINTER_SIZE_TYPE ) portBYTE_ALIGNMENT_MASK;
            xTotalRegionSize -= ( size_t ) ( xAddress - ( portPOINTER_SIZE_TYPE ) pxHeapRegion->pucStartAddress );
        }
    ...
        else
        {
            configASSERT( pxEnd != heapPROTECT_BLOCK_POINTER( NULL ) );
            /* Check blocks are passed in with increasing start addresses. */
            configASSERT( ( size_t ) xAddress > ( size_t ) pxEnd );
        }
```

每个区域的空闲链表终止哨兵 `pxEnd` 放在该区域末尾对齐位置（L607–612），新区域起始块与上一区域通过 `pxPreviousFreeBlock->pxNextFreeBlock` 指针串接（L621–626），并在区域之间留下 `xSizeInBytes` 声明外的真实物理间隙。关键边界：`pxEnd == NULL`（只能初始化一次）与递增地址断言都用 `configASSERT` 实现。而 [FreeRTOS.h](上游原文/FreeRTOS-Kernel/include/FreeRTOS.h) `include/FreeRTOS.h:367-369` 在应用未定义 `configASSERT` 时默认展开为空：

```c
#ifndef configASSERT
    #define configASSERT( x )
    #define configASSERT_DEFINED    0
```

因此若应用未启用 `configASSERT` 且重复调用 `vPortDefineHeapRegions`，会重入初始化链表并把 `xFreeBytesRemaining` 重置为新区域总和（L645–646），破坏在途分配记录。构建基线应确认生产固件自定义了非空 `configASSERT` 或从外部保证只调用一次。

2. **分配路径的整数溢出与最高位占用标志保护**：`pvPortMalloc`（`heap_5.c:208-285`）对请求大小加块头 `xHeapStructSize` 与对齐增量使用 `heapADD_WILL_OVERFLOW`（L224、L235；宏定义在 `heap_5.c:105`：`#define heapADD_WILL_OVERFLOW( a, b ) ( ( a ) > ( heapSIZE_MAX - ( b ) ) )`）。块大小字段 `xBlockSize` 的最高位被借作“已分配”标志（`heap_5.c:110-118`：`heapBLOCK_ALLOCATED_BITMASK` 为 `size_t` 最高位，`heapBLOCK_SIZE_IS_VALID` 要求该位为 0），所以 `pvPortMalloc` L265 先判 `heapBLOCK_SIZE_IS_VALID( xWantedSize )` 再遍历链表（L267–280）。链表遍历同时调用 `heapPROTECT_BLOCK_POINTER` 与 `heapVALIDATE_BLOCK_POINTER`（L272–279）。

3. **堆块指针 XOR canary 保护默认关闭**：`heap_5.c:124-145` 显示，`configENABLE_HEAP_PROTECTOR == 1` 时块指针在链表中存的是 `指针 ^ xHeapCanary`，并通过 `heapVALIDATE_BLOCK_POINTER` 断言指针落在 `[pucHeapLowAddress, pucHeapHighAddress)` 区间；否则：

```c
#else /* if ( configENABLE_HEAP_PROTECTOR == 1 ) */

    #define heapPROTECT_BLOCK_POINTER( pxBlock )    ( pxBlock )

    #define heapVALIDATE_BLOCK_POINTER( pxBlock )

#endif /* configENABLE_HEAP_PROTECTOR */
```

而 `FreeRTOS.h:2774-2776` 默认 `configENABLE_HEAP_PROTECTOR` 为 `0`。这导致两个直接后果：默认配置下链表指针是明文地址，溢出改写 `pxNextFreeBlock` 后链表遍历按被写指针继续走；`heapVALIDATE_BLOCK_POINTER` 是空宏，不检查块指针是否落在已注册堆区域内。

4. **释放路径的双重检查与清零选项**：`vPortFree`（`heap_5.c:376-420`）把用户指针减 `xHeapStructSize` 得到 `BlockLink_t * pxLink`（L385–388）。随后的 `configASSERT( heapBLOCK_IS_ALLOCATED( pxLink ) != 0 )` 与 `configASSERT( pxLink->pxNextFreeBlock == NULL )` 虽然默认关闭，但紧接着有真实的运行时 `if` 条件（L394–396）：

```c
        configASSERT( heapBLOCK_IS_ALLOCATED( pxLink ) != 0 );
        configASSERT( pxLink->pxNextFreeBlock == NULL );

        if( heapBLOCK_IS_ALLOCATED( pxLink ) != 0 )
        {
            if( pxLink->pxNextFreeBlock == NULL )
            {
                heapFREE_BLOCK( pxLink );
                #if ( configHEAP_CLEAR_MEMORY_ON_FREE == 1 )
                {
                    if( heapSUBTRACT_WILL_UNDERFLOW( pxLink->xBlockSize, xHeapStructSize ) == 0 )
                    {
                        ( void ) memset( puc + xHeapStructSize, 0, pxLink->xBlockSize - xHeapStructSize );
                    }
                }
                #endif
                vTaskSuspendAll();
                {
                    xFreeBytesRemaining += pxLink->xBlockSize;
                    traceFREE( pv, pxLink->xBlockSize );
                    prvInsertBlockIntoFreeList( ( ( BlockLink_t * ) pxLink ) );
                    xNumberOfSuccessfulFrees++;
                }
                ( void ) xTaskResumeAll();
```

解读边界：
- 该双重 `if` 能挡住对已正常释放块的重复入链（double-free 状态位检查），但前提是 `pxLink->xBlockSize` 尚未被相邻溢出篡改；若溢出改写了块头大小/指针或传入堆外指针，`vPortFree` 在 L385–392 已经读取了 `pv - xHeapStructSize` 处的内存，在 heap protector 关闭时无前置区域边界校验。
- `configHEAP_CLEAR_MEMORY_ON_FREE` 开启时会在挂起调度器**之前**（L401–409 在 L412 `vTaskSuspendAll()` 之前）把载荷区 `memset` 清零，用于降低释放后残留敏感数据被重分配读取的风险；该宏默认关闭（写卡时核对 `FreeRTOS.h` 对应默认值，本文只按 `#if` 条件说明行为）。

5. **空闲块合并只合并地址相邻块**：`prvInsertBlockIntoFreeList`（`heap_5.c:466-515`）从 `xStart` 找地址更高位置的插入点，若前一个空闲块末尾等于待插块地址则合并前一个（L485–495），若待插块末尾等于后一个空闲块地址则合并后一个（L499–513）。heap_5 在设计上避免了跨不连续内存空洞的错误合并；但这也意味着如果 `pxIterator` 链表指针已被篡改，`puc + pxIterator->xBlockSize` 的算术与比较都在未验证块大小的情况下执行。

### 2.2 FreeRTOS MPU 封装：V1 提权包核与 V2 索引化外部句柄

`FreeRTOS.h` L85–87 默认 `configUSE_MPU_WRAPPERS_V1` 为 `0`，即启用 MPU port 且未显式改回 V1 时走 V2 封装。两版的信任边界设计不同。

1. **MPU 封装 V1（`mpu_wrappers.c`）**：文件条件编译要求 `portUSING_MPU_WRAPPERS == 1 && configUSE_MPU_WRAPPERS_V1 == 1`（[mpu_wrappers.c](上游原文/FreeRTOS-Kernel/portable/Common/mpu_wrappers.c) L51），且显式与 ACL 互斥（L53–55：`configENABLE_ACCESS_CONTROL_LIST == 1` 直接 `#error`）。看 `MPU_xTaskCreate`（L58–87）：

```c
        BaseType_t MPU_xTaskCreate( TaskFunction_t pvTaskCode,
                                    ...
                                    UBaseType_t uxPriority,
                                    TaskHandle_t * pxCreatedTask ) /* FREERTOS_SYSTEM_CALL */
        {
            BaseType_t xReturn;

            if( portIS_PRIVILEGED() == pdFALSE )
            {
                portRAISE_PRIVILEGE();
                portMEMORY_BARRIER();

                uxPriority = uxPriority & ~( portPRIVILEGE_BIT );
                portMEMORY_BARRIER();

                xReturn = xTaskCreate( pvTaskCode, pcName, uxStackDepth, pvParameters, uxPriority, pxCreatedTask );
                portMEMORY_BARRIER();

                portRESET_PRIVILEGE();
                portMEMORY_BARRIER();
            }
            else
            {
                xReturn = xTaskCreate( pvTaskCode, pcName, uxStackDepth, pvParameters, uxPriority, pxCreatedTask );
            }

            return xReturn;
```

要点：
- 非特权任务调用 `xTaskCreate` 宏（重定向到 `MPU_xTaskCreate`）时，封装函数临时执行 `portRAISE_PRIVILEGE()` 获得内核特权，**同时清掉 `portPRIVILEGE_BIT`（L72）**，使非特权调用者不能通过优先级参数里的特权位创建出特权任务。特权调用者分支（L81–84）则保留原始 `uxPriority`（可含 `portPRIVILEGE_BIT`）。
- `portRAISE_PRIVILEGE`/`portMEMORY_BARRIER`/`portRESET_PRIVILEGE` 是 port 层宏/内联汇编，依赖用户态线程处于可陷入受控内核态的 MPU 上下文；若任务未开启 MPU wrapper（`portUSING_MPU_WRAPPERS != 1`）直接调用 `xTaskCreate` 本体，则绕过这层过滤。看内核入口 `xTaskCreate` 本身（[tasks.c](上游原文/FreeRTOS-Kernel/tasks.c) `tasks.c:1805-1818`）：内部确实按 `portPRIVILEGE_BIT` 决定 `xRunPrivileged` 再清掉标志位，但它信任传入的 `uxPriority` 里的特权位——这正是 V1 wrapper 要在非特权调用时把该位抹掉的原因。
- 其他包装如 `MPU_vTaskDelay`（`mpu_wrappers.c:202-219`）同样是 `if( portIS_PRIVILEGED() == pdFALSE )` → 提权 → 调 `vTaskDelay` → 恢复特权；`portIS_PRIVILEGED` 的硬件判定实现属于具体 ARM MPU port（本次未归档 port.c，写卡时核对具体 Cortex-M 型号 CONTROL.nPRIV 位判定）。

2. **MPU 封装 V2（`mpu_wrappers_v2.c`）**：与 V1 不同，V2 的 `MPU_xTaskCreate` 标记为 `PRIVILEGED_FUNCTION`（内部陷入处理或内核上下文执行），使用内核对象池索引而非原始 TCB 指针作为用户态可见句柄。[mpu_wrappers_v2.c](上游原文/FreeRTOS-Kernel/portable/Common/mpu_wrappers_v2.c) L64 定义 `#define INDEX_OFFSET 1`，L109–114：

```c
    #define CONVERT_TO_EXTERNAL_INDEX( lIndex )    ( ( lIndex ) + INDEX_OFFSET )
    #define CONVERT_TO_INTERNAL_INDEX( lIndex )    ( ( lIndex ) - INDEX_OFFSET )
```

`MPU_xTaskCreate`（`mpu_wrappers_v2.c:1547-1584`）核心段：

```c
            lIndex = MPU_GetFreeIndexInKernelObjectPool();

            if( lIndex != -1 )
            {
                /* xTaskCreate() can only be used to create privileged tasks in MPU port. */
                if( ( uxPriority & portPRIVILEGE_BIT ) != 0 )
                {
                    xReturn = xTaskCreate( pvTaskCode, pcName, uxStackDepth, pvParameters, uxPriority, &( xInternalTaskHandle ) );

                    if( ( xReturn == pdPASS ) && ( xInternalTaskHandle != NULL ) )
                    {
                        MPU_StoreTaskHandleAtIndex( lIndex, xInternalTaskHandle );

                        if( pxCreatedTask != NULL )
                        {
                            *pxCreatedTask = ( TaskHandle_t ) CONVERT_TO_EXTERNAL_INDEX( lIndex );
                        }
                    }
                    else
                    {
                        MPU_SetIndexFreeInKernelObjectPool( lIndex );
                    }
                }
            }
```

核对要点：
- 该注释说明 V2 中 `MPU_xTaskCreate` 本身用于创建特权任务（只接受 `uxPriority & portPRIVILEGE_BIT != 0` 的分支；不带特权位时 `xReturn` 保持初始 `pdFAIL`）。普通非特权创建路径与 V1 不同，不应把 V1 的“抹掉特权位再创建非特权任务”逻辑套到 V2 上。
- 返回给调用者的是 `lIndex + 1`（避免用 0 或有效指针值），内部池数组 `MPU_GetFreeIndexInKernelObjectPool`/`MPU_StoreTaskHandleAtIndex` 维护真实 TCB 指针；传入越界外部索引能否被拒绝，取决于各 V2 包装入口对 `CONVERT_TO_INTERNAL_INDEX` 后的索引上下界检查（本次只摘了 `MPU_xTaskCreate`，其余各入口的边界断言写卡时核对）。
- 静态创建封装 `MPU_xTaskCreateStatic`（L1591–1620）在 `configENABLE_ACCESS_CONTROL_LIST == 1` 时给非特权新建任务授予访问自身内核对象的权限（L1615–1619：`if( ( uxPriority & portPRIVILEGE_BIT ) == 0 ) { vPortGrantAccessToKernelObject( xInternalTaskHandle, lIndex ); }`），体现了 V2 + ACL 的细粒度权限模型。

### 2.3 FreeRTOS 任务栈边界：填充条件、溢出检测方式与高水位标记

1. **`0xa5` 栈填充不是无条件发生**：[tasks.c](上游原文/FreeRTOS-Kernel/tasks.c) `tasks.c:120-134` 与 L1821–1825：

```c
#define tskSTACK_FILL_BYTE                        ( 0xa5U )
...
#if ( ( configCHECK_FOR_STACK_OVERFLOW > 1 ) || ( configUSE_TRACE_FACILITY == 1 ) || ( INCLUDE_uxTaskGetStackHighWaterMark == 1 ) || ( INCLUDE_uxTaskGetStackHighWaterMark2 == 1 ) )
    #define tskSET_NEW_STACKS_TO_KNOWN_VALUE    1
#else
    #define tskSET_NEW_STACKS_TO_KNOWN_VALUE    0
#endif
```

只有上述四个条件至少一项成立时才定义填充标志，并在创建 TCB/栈时（L1821–1825，`#if ( tskSET_NEW_STACKS_TO_KNOWN_VALUE == 1 )`）执行：

```c
    #if ( tskSET_NEW_STACKS_TO_KNOWN_VALUE == 1 )
    {
        /* Fill the stack with a known value to assist debugging. */
        ( void ) memset( pxNewTCB->pxStack, ( int ) tskSTACK_FILL_BYTE, ( size_t ) uxStackDepth * sizeof( StackType_t ) );
    }
    #endif
```

若应用只开了 `configCHECK_FOR_STACK_OVERFLOW == 1` 且没开 trace facility / high-water API，栈不会被填成 `0xa5`。而 `configCHECK_FOR_STACK_OVERFLOW` 在 `FreeRTOS.h:694-696` 默认是 `0`：

```c
#ifndef configCHECK_FOR_STACK_OVERFLOW
    #define configCHECK_FOR_STACK_OVERFLOW    0
#endif
```

2. **溢出检查宏在上下文切换中触发，分方法 1 与方法 2**：单核版 `vTaskSwitchContext`（`tasks.c:5056-5100`）在 `traceTASK_SWITCHED_OUT()` 之后、切换新任务之前调用 `taskCHECK_FOR_STACK_OVERFLOW();`（L5099–5100）。宏定义在 [stack_macros.h](上游原文/FreeRTOS-Kernel/include/stack_macros.h)（`include/stack_macros.h:56-136`）：

   - 方法 1（`configCHECK_FOR_STACK_OVERFLOW == 1`，向下生长栈 `portSTACK_GROWTH < 0`，L59–67）只比较当前保存栈顶指针：
     ```c
     if( pxCurrentTCB->pxTopOfStack <= pxCurrentTCB->pxStack + portSTACK_LIMIT_PADDING )
     {
         char * pcOverflowTaskName = pxCurrentTCB->pcTaskName;
         vApplicationStackOverflowHook( ( TaskHandle_t ) pxCurrentTCB, pcOverflowTaskName );
     }
     ```
     特点：只看**切出当前任务那一刻**的栈指针是否越过边界（加 `portSTACK_LIMIT_PADDING` 余量，L52–54 默认 0）。如果任务在两次切换之间深层压栈溢出后又弹出，切出时 SP 已回到界内，方法 1 检测不到；向上生长栈分支同理比较 `pxEndOfStack - portSTACK_LIMIT_PADDING`（L79）。
   - 方法 2（`configCHECK_FOR_STACK_OVERFLOW > 1`，L91–104 向下生长 / L111–129 向上生长）检查栈底（起始端）16 字节是否仍为 `0xa5`：
     ```c
     const uint32_t * const pulStack = ( uint32_t * ) pxCurrentTCB->pxStack;
     const uint32_t ulCheckValue = ( uint32_t ) 0xa5a5a5a5U;

     if( ( pulStack[ 0 ] != ulCheckValue ) ||
         ( pulStack[ 1 ] != ulCheckValue ) ||
         ( pulStack[ 2 ] != ulCheckValue ) ||
         ( pulStack[ 3 ] != ulCheckValue ) )
     {
         char * pcOverflowTaskName = pxCurrentTCB->pcTaskName;
         vApplicationStackOverflowHook( ( TaskHandle_t ) pxCurrentTCB, pcOverflowTaskName );
     }
     ```
     特点：能抓到曾写穿栈底的越界写，但触发时机仍是任务切出时（溢出瞬间若已经改写相邻 TCB/相邻任务栈，要到下一次调度切出才回调 hook）；若越界写恰好把 16 字节改写成与 `0xa5a5a5a5` 相同字节也不触发。
   - 未启用时（L135–136）：`#ifndef taskCHECK_FOR_STACK_OVERFLOW` → `#define taskCHECK_FOR_STACK_OVERFLOW()`（空宏）。
   - 检测到溢出后只调用 `vApplicationStackOverflowHook( ( TaskHandle_t ) pxCurrentTCB, pcOverflowTaskName )`（应用实现的回调，常见做法为记录后停住）；内核没有在这里自动重启或恢复栈内存。回调内部若在 ISR/临界上下文久留或阻塞，系统仍可能看门狗复位——具体 hook 行为属应用侧代码，写卡时核对。

3. **高水位标记（High Water Mark）不是精确栈使用峰值，而是“未写过字节数”的换算**：[tasks.c](上游原文/FreeRTOS-Kernel/tasks.c) `prvTaskCheckFreeStackSpace`（`tasks.c:6307-6320`）从栈起始端逐字节向高地址（乘以 `portSTACK_GROWTH`）扫描直到遇到第一个非 `0xa5` 字节：

```c
    static configSTACK_DEPTH_TYPE prvTaskCheckFreeStackSpace( const uint8_t * pucStackByte )
    {
        configSTACK_DEPTH_TYPE uxCount = 0U;

        while( *pucStackByte == ( uint8_t ) tskSTACK_FILL_BYTE )
        {
            pucStackByte -= portSTACK_GROWTH;
            uxCount++;
        }

        uxCount /= ( configSTACK_DEPTH_TYPE ) sizeof( StackType_t );

        return uxCount;
    }
```

`uxTaskGetStackHighWaterMark`（L6371–6396）与 `uxTaskGetStackHighWaterMark2`（L6332–6364）对 `portSTACK_GROWTH < 0` 选 `pxTCB->pxStack`（L6381–6384），向上生长栈选 `pxEndOfStack`（L6385–6388），再调用上述函数。返回单位是 **StackType_t 元素个数**（`configSTACK_DEPTH_TYPE`），不是字节；且如果栈底某段曾被写过非 `0xa5` 值后又写回 `0xa5`（或局部数组先写后面），扫描会在最早一个非 `0xa5` 字节处停下，它是保守估计值而非精确峰值得分。它的可用编译开关是 `INCLUDE_uxTaskGetStackHighWaterMark` / `2`（对应 `#if` L6325、L6369）。

### 2.4 Zephyr 用户模式与系统调用边界：校验函数、对象权限位图与内存拷贝

Zephyr 用户模式（`CONFIG_USERSPACE`，需要 MPU 硬件支持）让线程以低特权运行，通过系统调用陷入内核。其安全边界由三层构成：陷入/编组（marshall）→ 验证函数 `z_vrfy_*` → 实现函数 `z_impl_*`。

1. **声明约定与处理函数职责**：[include/zephyr/syscall.h](上游原文/Zephyr/include/zephyr/syscall.h) `include/zephyr/syscall.h:23-89` 注释明确规定：
   - 名为 `k_foo()` 的系统调用，用户侧实现包装调 `z_mrsh_` 或陷入分派，内核验证骨架为 `z_vrfy_k_foo()`，真正实现为 `z_impl_k_foo()`（L37–48）。
   - `_k_syscall_handler_t` 骨架职责（L54–71）：校验内核对象/设备指针（`_SYSCALL_IS_OBJ()`）、检查调用线程对传入缓冲区的访问权限（缓冲区检查）、用 `_SYSCALL_ASSERT()` 检查实现里只用 `assert` 检查的条件；参数超过 6 个时 `more` 指针指向的结构体本身也要按用户内存验证并逐个校验成员；**“Even if the system call implementation has no return value, these always return something, even 0, to prevent register leakage to userspace.”**（L69–70）。
   - `z_syscall_trap`（L94–107）与 `k_is_user_context`（L115–122）都包在 `#ifdef CONFIG_USERSPACE` 内；未开 `CONFIG_USERSPACE` 时 `k_is_user_context()` 恒为 `false`。也就是说若固件未开 `CONFIG_USERSPACE`，所谓“用户模式权限检查”整层不存在。

2. **对象访问权限：位图校验先于初始化状态校验**：[kernel/userspace.c](上游原文/Zephyr/kernel/userspace.c) `kernel/userspace.c:649-760`：
   - `thread_perms_test`（L649–662）：若对象带 `K_OBJ_FLAG_PUBLIC` 直接返回 `1`；否则取当前线程索引 `thread_index_get(_current)`，测试 `ko->perms` 位图中对应位；索引为 `-1`（未分配索引）时返回 `0`。
   - `k_object_validate`（L733–760）顺序固定：

```c
	if (unlikely((ko == NULL) ||
		((otype != K_OBJ_ANY) && (ko->type != otype)))) {
		return -EBADF;
	}

	/* Manipulation of any kernel objects by a user thread requires that
	 * thread be granted access first, even for uninitialized objects
	 */
	if (unlikely(thread_perms_test(ko) == 0)) {
		return -EPERM;
	}

	if (likely(init == _OBJ_INIT_TRUE)) {
		if (unlikely((ko->flags & K_OBJ_FLAG_INITIALIZED) == 0U)) {
			return -EINVAL;
		}
```

先查“指针是否已知类型/非空”（`-EBADF`）再查权限位图（`-EPERM`）再查初始化状态（`-EINVAL` / `-EADDRINUSE`），避免未授权用户线程通过探测初始化状态推断内核对象布局。
   - 权限授予与收回（L701–731）：`z_impl_k_object_access_grant` 只对 `k_object_find(object)` 找到的对象调 `k_thread_perms_set`（找不到静默不报错）；`z_impl_k_object_release` 撤销当前线程自身权限；`k_object_access_all_grant` 直接置 `ko->flags |= K_OBJ_FLAG_PUBLIC`（L729），**该对象随后对所有用户线程开放**——审计用户态固件时，`k_object_access_all_grant` 调用点比逐个 `grant` 更宽，需重点核对。
   - 权限拒绝日志（L664–670）：`LOG_ERR("thread %p (%d) does not have permission on %s %p", _current, index, otype_to_str(ko->type), ko->name);` 并 `LOG_HEXDUMP_ERR(ko->perms, ...)` 打印权限位图；`k_object_dump_error`（L673–699）对 `-EBADF` 打 `"address is not a known kernel object"` / `"address is actually a %s"`，对 `-EINVAL` 打 `"used before initialization"`，对 `-EADDRINUSE` 打 `"in use"`。

3. **用户缓冲区拷贝与字符串 TOCTOU 防护**：`user_copy`（`kernel/userspace.c:838-852`）不直接信用户指针，先做内存访问检查：

```c
	/* Does the caller in user mode have access to this memory? */
	if (to_user ? K_SYSCALL_MEMORY_WRITE(dst, size) :
			K_SYSCALL_MEMORY_READ(src, size)) {
		goto out_err;
	}

	(void)memcpy(dst, src, size);
	ret = 0;
```

`K_SYSCALL_MEMORY_WRITE`/`K_SYSCALL_MEMORY_READ` 的宏展开属于未归档的 `syscall_handler` 头（写卡时核对目标版本实现），这里能确认的是内核拷贝前必须经其判定返回非 0 则拒绝（返回 `EFAULT`）。字符串拷贝 `k_usermode_string_alloc_copy`（L864–895）在测长（`k_usermode_string_nlen`）后还做了三件事：超长未遇 NUL（`actual_len == maxlen`）直接报错返回；`size_add_overflow(actual_len, 1, &actual_len)` 防 `+1` 溢出（L879）；拷贝完成后强制写终止符并注释解释原因：

```c
	/* Someone may have modified the source string during the above
	 * checks. Ensure what we actually copied is still terminated
	 * properly.
	 */
	if (ret != NULL) {
		ret[actual_len - 1U] = '\0';
	}
```

这段注释明确指出用户线程与内核拷贝存在并发窗口（TOCTOU/double-fetch）：用户线程可在长度检查和复制之间改写源字符串内容，因此末尾强制 `'\0'` 保证内核侧目标缓冲不越界读。但注意：强制 NUL 只防越界读取，**不保证拷贝内容语义与第一次长度检查时一致**（若业务字段在拷贝后被修改，验证函数必须只针对拷贝后的内核副本做校验）。

4. **编组生成脚本与分发表兜底**：[scripts/build/gen_syscalls.py](上游原文/Zephyr/scripts/build/gen_syscalls.py)：
   - `marshall_defs`（`scripts/build/gen_syscalls.py:342-373`）生成 `extern %s z_vrfy_%s(...)` 声明与 `uintptr_t z_mrsh_<fn>(uintptr_t arg0, ... void *ssf)` 包装；包装开头写 `_current->syscall_frame = ssf;`，未用到的参数显式 `(void) argN;` 消警；参数超过 6 个（`nmrsh > 6`）时生成 `K_OOPS(K_SYSCALL_MEMORY_READ(more, <n>*sizeof(uintptr_t)));`（L370–372），验证 `more` 缓冲对用户可读后才按 `((uintptr_t *)more)[i]` 取参（`mrsh_rval` L336–340）。
   - 分发表模板（L53–65）生成 `const _k_syscall_handler_t _k_syscall_table[K_SYSCALL_LIMIT]`；未实现/被内核配置裁掉的系统调用用 weak 别名指向 `handler_no_syscall`（`weak_template` L119–123：`__weak ALIAS_OF(handler_no_syscall)`）；`main` 生成表时在末尾写入 `[K_SYSCALL_BAD] = handler_bad_syscall`（L507）。

### 2.5 Zephyr 用户态非法调用的可观测落点（oops 与日志）

[userspace.c](上游原文/Zephyr/kernel/userspace.c) `kernel/userspace.c:986-1018` 给出两个默认系统调用处理函数及分发表 include 位置：

```c
static uintptr_t handler_bad_syscall(uintptr_t bad_id, uintptr_t arg2,
				     uintptr_t arg3, uintptr_t arg4,
				     uintptr_t arg5, uintptr_t arg6,
				     void *ssf)
{
	...
	LOG_ERR("Bad system call id %" PRIuPTR " invoked", bad_id);
	arch_syscall_oops(ssf);
	CODE_UNREACHABLE; /* LCOV_EXCL_LINE */
}

static uintptr_t handler_no_syscall(uintptr_t arg1, uintptr_t arg2,
				    uintptr_t arg3, uintptr_t arg4,
				    uintptr_t arg5, uintptr_t arg6, void *ssf)
{
	...
	LOG_ERR("Unimplemented system call");
	arch_syscall_oops(ssf);
	CODE_UNREACHABLE; /* LCOV_EXCL_LINE */
}

#include <zephyr/syscall_dispatch.c>
```

机制边界：`arch_syscall_oops(ssf)`（架构相关实现未归档）通常是记录内核 oops 并终止当前用户线程，而不是像内核态 fault 一样必然立即复位整板；是否整机重启取决于 Zephyr fatal error 处理配置（`k_fatal_halt`/`CONFIG_RESET_ON_FATAL_ERROR` 类配置写卡时核对）。因此观测时不能假定“出现一次 Bad system call 设备必然重启”，更可靠的是同时采集日志（`Bad system call id ... invoked`、`Unimplemented system call`）、fatal error 事件和后续是否发生整板复位（启动 banner 重现）。

### 2.6 Zephyr 侧 MCUboot 配置与签名/确认镜像构建链

Zephyr 自身作为被引导镜像（`BOOTLOADER_MCUBOOT`），在 [Kconfig.mcuboot](上游原文/Zephyr/modules/Kconfig.mcuboot) 与 [cmake/mcuboot.cmake](上游原文/Zephyr/cmake/mcuboot.cmake) 中定义了与 MCUboot 衔接的偏移、密钥与升级模式：

1. **镜像头偏移与链接起点**：`modules/Kconfig.mcuboot:13-34`（`config BOOTLOADER_MCUBOOT`）：`select USE_DT_CODE_PARTITION if !MCUBOOT_BOOTLOADER_MODE_RAM_LOAD`，并说明会设置 `ROM_START_OFFSET` 默认值以留出 MCUboot `image_header` 空间（L25–26）。审计链接内存布局时，`ROM_START_OFFSET` 与设备树 `slot0_partition` 的 `reg` 起始地址必须一致——若偏移错了，MCUboot 按 header 读到的不是有效 magic/TLV，或 Zephyr 镜像链接地址与 flash slot 映射错位。
2. **签名密钥与未签名/确认镜像选项**：
   - `MCUBOOT_SIGNATURE_KEY_FILE`（`Kconfig.mcuboot:38-49`）：PEM 密钥文件路径，公钥须已被目标 MCUboot 验证；非空时构建系统通过 `west sign -t imgtool` 签名，产物在构建目录 `zephyr/zephyr.signed.bin` 和 `zephyr/zephyr.signed.hex`。
   - `MCUBOOT_IMGTOOL_SIGN_VERSION`（L92–99）：传给 `imgtool` 的 `--version`（格式 `major.minor.revision+build`，默认来自 `VERSION` 的 `APP_VERSION_TWEAK_STRING` 或 `"0.0.0+0"`）。注意这里控制的是 `ih_ver` 语义版本，和 MCUboot 源码里的 `security_counter` TLV 不是同一个字段。
   - `MCUBOOT_IMGTOOL_OVERWRITE_ONLY`（L101–105）：向 imgtool 传 `--overwrite-only`，不加 swap status 区大小。必须与 MCUboot Bootloader 自身的 `MCUBOOT_OVERWRITE_ONLY` 一致，否则一方按 swap 预留 trailer、另一方按覆盖写，会破坏 trailer 位置计算。
   - `MCUBOOT_GENERATE_UNSIGNED_IMAGE`（L115–120）：允许不填签名密钥时生成未签名二进制；`MCUBOOT_GENERATE_CONFIRMED_IMAGE`（L122–131）：额外产出 `zephyr.signed.confirmed.bin/.hex`（已签名、补齐 padding 且写入 confirmed 标志）。
3. **CMake 生成 `imgtool sign` 命令的细节**：`cmake/mcuboot.cmake` `zephyr_mcuboot_tasks()`（`cmake/mcuboot.cmake:19-154`）：
   - L23–30：若既未开 `MCUBOOT_GENERATE_UNSIGNED_IMAGE` 又没设密钥文件，只发 CMake `WARNING`（`"Neither CONFIG_MCUBOOT_GENERATE_UNSIGNED_IMAGE or CONFIG_MCUBOOT_SIGNATURE_KEY_FILE are set, the generated build will not be bootable by MCUboot unless it is signed manually/externally."`），不直接停止配置；后续缺 imgtool（`IMGTOOL` 未定义，L55–57）或找不到文件才 `FATAL_ERROR`。所以 CI 看到 configure 阶段成功不代表产物可启动或已签名。
   - L61–84：用设备树 `slot0_partition` 读 `slot_size`（非单槽非 firmware updater 模式改读 `slot1_partition`，L74–79；read `slot1` size 而非 slot0，用于确保单镜像可写入对端槽），生成 `imgtool sign --version ${CONFIG_MCUBOOT_IMGTOOL_SIGN_VERSION} --header-size ${CONFIG_ROM_START_OFFSET} --slot-size ${slot_size}`。
   - L99–118：有 key 时追加 `--key "${keyfile}"`；`MCUBOOT_IMGTOOL_OVERWRITE_ONLY` 时加 `--overwrite-only --align 1`；RAM load 模式加 `--load-addr <chosen_ram>` 并按 slot0/slot1 分别生成 `--hex-addr`。
   - L134–145（bin 输出分支）：

```cmake
    set_property(GLOBAL APPEND PROPERTY extra_post_build_commands COMMAND
                 ${imgtool_sign} ${imgtool_args} ${output}.bin ${output}.signed.bin)

    if(CONFIG_MCUBOOT_GENERATE_CONFIRMED_IMAGE)
      ...
      set_property(GLOBAL APPEND PROPERTY extra_post_build_commands COMMAND
                   ${imgtool_sign} ${imgtool_args} --pad --confirm ${output}.bin
                   ${output}.signed.confirmed.bin)
```

`zephyr.signed.bin` 本身不带 `--confirm`（默认用于 OTA 测试/非确认流程，由设备端决定确认），而 `--pad --confirm` 产物才预置确认标志，适合直接烧入主槽（factory image）。把两种产物烧错位置（把未确认镜像直接烧进 slot0 期望永久运行，或把 `--confirm` 工厂镜像通过 OTA 投到 slot1 绕过一次测试确认）都会改变 MCUboot 的回滚行为（与本文姊妹篇 [设备启动链与信任根](../设备启动链与信任根/README.md) §2.5 的状态机对应）。

## 3. 拆解注释要点对照（阅读与核读提示）

以下为把上游原文拆开对照时最容易误读的几处，均已在第 2 节给出逐行位置：

- **`heap_5` 的“链表串联多区域”不等于“区域之间无空隙合并”**：链表指针跨区相连（`heap_5.c:621-626`），合并判断却始终用地址连续性（`puc + pxIterator->xBlockSize == ( uint8_t * ) pxBlockToInsert`，`heap_5.c:487`），地址不相接的两个区域块永不合并。
- **`configASSERT` 不等于运行时防御分支**：`heap_5.c` 中 `pxEnd == NULL`、`xAddress > pxEnd`、`vPortFree` 的分配标志断言都由 `configASSERT` 宏控制（默认空宏）；只有显式 `if(...)` 控制的 `vPortFree` 入链守卫在默认 `configASSERT` 下仍然执行。读审计报告时看到 `configASSERT` 字样先查固件是否定义了非空断言处理函数。
- **FreeRTOS V1 与 V2 MPU wrapper 的 `MPU_xTaskCreate` 不可混写**：V1 非特权调用时清掉 `portPRIVILEGE_BIT` 创建非特权任务（`mpu_wrappers.c:72`）；V2 `MPU_xTaskCreate` 反而要求 `uxPriority & portPRIVILEGE_BIT` 非零才创建（`mpu_wrappers_v2.c:1563`）。写实验代码前先确认 `configUSE_MPU_WRAPPERS_V1` 的值。
- **高水位单位与时机**：`prvTaskCheckFreeStackSpace` 返回 `StackType_t` 字数（除以 `sizeof(StackType_t)`，`tasks.c:6317`），不是字节；栈未按 `0xa5` 预填时高水位数值无意义。
- **Zephyr 校验与实现分离，但授权配置可放大暴露面**：`z_vrfy_*` 负责挡非法参数，`z_impl_*` 假定参数已净化；用户侧若直接拿到内核态调用（非 `z_mrsh_` 路径）或对象被 `k_object_access_all_grant` 设为公开，绕过的是用户模式边界本身而非单条 syscall 逻辑。

## 4. 镜像符号与内存布局基线（静态核对方法）

目的：在不运行目标固件的前提下，比较“可信构建产物”与“待核查固件/ELF”的内存段布局、关键内核函数与系统调用表位置，发现符号表被剥离、代码段被改写或链接地址漂移。本节命令只做只读 ELF/MAP 解析，未在本批对具体固件实测。

### 4.1 段布局与 LOAD 段权限核对

使用与目标架构匹配的 GNU binutils（Cortex-M 常用 `arm-none-eabi-readelf`，RISC-V 用 `riscv64-unknown-elf-readelf` 或通用 `readelf`；具体工具版本写卡时核对）：

`readelf -hW <ELF_IMAGE>` — 记录 `Type`（应为可执行文件 `EXEC` 或预期 PIE/`DYN`）、`Machine`、入口点 `Entry point address` 与 ELF 头大小。
`readelf -lW <ELF_IMAGE>` — 记录所有 `LOAD` 段的 `VirtAddr`、`PhysAddr`、`FileSiz`、`MemSiz` 和 `Flg`（`R E` 代码段、`RW ` 数据段）。基线期望：
- 正常嵌入式链接脚本中 Flash/XIP 代码段 `Flg` 为 `R E`，RAM 数据段为 `RW `；若出现 `RWE`（同时可写可执行）的 `LOAD` 段且非已知特殊 loader 布局，列为偏离项。
- `FileSiz <= MemSiz`（差值对应 `.bss` 零初始化区）；相邻 `LOAD` 段虚拟地址区间不重叠；`Entry` 落在可执行段地址范围内。
`readelf -SW <ELF_IMAGE>` — 核对 `.text`、`.rodata`、`.data`、`.bss`（NOBITS，不占镜像文件字节）等节的大小与地址，以及 `.ARM.exidx` 等异常展开段是否存在漂移。与可信构建基线逐项比较 `VirtAddr`/`Size` 差值，差值非零不一定代表被篡改（编译选项或源码改动也会变），但在“同一源码、同一工具链、同一配置”复现基线下任何偏移都应能解释。

### 4.2 关键符号与大小基线

1. 符号提取（有符号表时）：
   `nm --print-size --radix=x -S <ELF_IMAGE>` 或 `arm-none-eabi-nm --print-size --size-sort <ELF_IMAGE>`，输出 `地址 大小 类型字母 符号名`。`类型字母` 小写（如 `t`/`d`/`b`/`r`）表示局部符号，`T`/`D`/`B`/`R` 表示全局符号；链接后若被 `strip` 或 `arm-none-eabi-objcopy` 去符号表，`nm` 只输出 `.text` 或报 `no symbols`，此时应转向 `.map` 文件或 DWARF `.debug_info` 作基线（不能用“无符号”直接断言恶意，量产固件去符号很常见）。
2. FreeRTOS 重点符号（名称均在本文第 2 节源码中出现）：
   - 函数：`pvPortMalloc`、`vPortFree`、`vPortDefineHeapRegions`、`xPortGetFreeHeapSize`、`xPortGetMinimumEverFreeHeapSize`（均在 `heap_5.c`）；`xTaskCreate`、`vTaskSwitchContext`、`uxTaskGetStackHighWaterMark`、`vApplicationStackOverflowHook`（应用实现，地址属链接布局敏感项）。
   - MPU 封装：`MPU_xTaskCreate`、`MPU_xTaskCreateStatic`、`MPU_vTaskDelay`（`mpu_wrappers.c` 或 `mpu_wrappers_v2.c`，同一函数名只能有一份被链接，核对其实际大小与所属编译单元是否与所选 `configUSE_MPU_WRAPPERS_V1` 版本相符——例如 V2 `MPU_xTaskCreate` 与 V1 尺寸差异明显；具体字节数须以目标工具链编译实测为准，本文不预设固定字节数）。
   - 数据/静态对象（类型字母为小写或大写取决于链接符号可见性）：`xFreeBytesRemaining`、`xMinimumEverFreeBytesRemaining`、`pxEnd`、`pxCurrentTCB`。这些符号通常落在 `.bss` 或 `.data` 中；其地址应落在 RAM 数据段（`RW`）范围内，而不是可执行 `.text` 区。核对 `pxCurrentTCB` 的地址与 RAM 段基址差是否落在 TCB 数组预期布局内，可作基线漂移线索。
3. Zephyr 重点符号：
   - 系统调用表与包装：`_k_syscall_table`（`gen_syscalls.py:62` 生成的全局 `const` 数组，类型 `const _k_syscall_handler_t`，预期在只读数据段 `R` 或 `.rodata` 地址区间内！）、各系统调用包装/验证/实现符号前缀 `z_mrsh_`、`z_vrfy_`、`z_impl_`、`z_hdlr_`（`gen_syscalls.py:114-117`、`343`、`357` 与源码命名约定）。若 `_k_syscall_table` 地址落在可写 `RW` 段而非只读段，列为准入核查项（防护降级后用户代码可能改写系统调用入口指针；具体段属性由链接脚本决定，须对照该目标链接脚本核对，写卡时核对）。
   - 内核对象与日志相关：`z_impl_k_object_access_grant`、`k_object_validate`、`k_usermode_from_copy`、`k_usermode_to_copy`（`userspace.c`）。`handler_bad_syscall`、`handler_no_syscall` 在 `userspace.c` 中是 `static`（文件内局部符号，类型字母小写 `t`），开 LTO 时可能被内联或合并进其他函数体而不单独保留符号，**不能因为 `nm` 找不到某个 `static` 函数就判定二进制被篡改**。
4. `.map` 文件与构建宏交叉核对：使用 `-Wl,-Map=<MAP_FILE>`（GCC 链接参数，向链接器传 `-Map`）生成链接映射；把 `<MAP_FILE>` 中每个 `*.obj`/`*.o` 归属的 `.text` 段大小与函数符号地址同 ELF 对照，能快速定位“ELF 符号大小没变但 `.text` 内容变了”或“多链接了一个非预期对象文件”的改动。同时把 `autoconf.h`/`FreeRTOSConfig.h` 中的边界相关宏值（`configUSE_MPU_WRAPPERS_V1`、`portUSING_MPU_WRAPPERS`、`configENABLE_HEAP_PROTECTOR`、`configCHECK_FOR_STACK_OVERFLOW`、`INCLUDE_uxTaskGetStackHighWaterMark`、`CONFIG_USERSPACE`、`CONFIG_BOOTLOADER_MCUBOOT`、`ROM_START_OFFSET`）作为基线的一部分随固件版本记录，而不只记录镜像 SHA-256。

### 4.3 固件二进制（非 ELF）与反汇编落点核对

对只有 `.bin`/`.hex` 或从 flash 转储提取的裸镜像（无 ELF 头）：
- 先按启动链确认的装载基址 `<LOAD_ADDR>`（如 Flash `slot0` 起始加镜像头偏移，或向量表起始）换算文件偏移与虚拟地址关系；裸 bin 不包含段权限元数据，段权限必须回查链接脚本 `.ld` 或 `readelf` 原始 ELF（写卡时核对）。
- 用 `arm-none-eabi-objdump -D -b binary -marm -Mforce-thumb --adjust-vma=<LOAD_ADDR> <RAW_BIN>` 做只读反汇编比对关键函数的字节序列（指令序列会随编译器版本和 `-O` 选项变化，必须在同工具链同选项下比对）。

## 5. 检测观测与核对清单

RTOS 通常没有通用主机 syslog/auditd，以下“信号源”以 UART/RTT 串口日志、调试器 SWO/ITM 事件流、Zephyr `LOG_ERR` 后端（`LOG` 宏后端输出到 UART/RTT 或持久化崩溃记录）、以及授权靶场的固件镜像静态审计结果为主。事件字段名在不同日志框架中不固定，未核实 ATT&CK ID 的项一律写「写卡时核对」。

| 层 | 信号与字段（串口文本/内存字段/符号） | 异常判据方向 | 误报与边界 | ATT&CK ID |
| --- | --- | --- | --- | --- |
| FreeRTOS 栈溢出 hook | 应用 `vApplicationStackOverflowHook` 输出（任务名 `pxCurrentTCB->pcTaskName`，最多 `configMAX_TASK_NAME_LEN` 字符）、触发时间/任务上下文 | 在隔离压测基线之外出现溢出回调；某任务名反复触发溢出或伴随相邻内存异常复位 | 回调文本格式由固件作者自定（内核只传句柄和任务名指针，不打印固定字符串）；调试器暂停/单步可能改变任务切换时机 | 写卡时核对 |
| FreeRTOS `heap_5` 分配失败/断言 | 自定义 `configASSERT` 失败输出、`pvPortMalloc` 返回 `NULL`、`xPortGetFreeHeapSize()`/`xPortGetMinimumEverFreeHeapSize()` | 同一固件版本下最小空闲堆水位突然下降台阶、分配失败率上升；`vPortDefineHeapRegions` 后被非预期代码二次调用导致 `xFreeBytesRemaining` 回跳变大 | 正常业务峰值（连接数/缓冲区扩容）也会压低最小空闲堆；heap_5 本身不会因 `configASSERT` 关闭而主动打印错误字符串 | 写卡时核对 |
| FreeRTOS MPU 权限与句柄 | 特权状态切换（MPU wrapper `portRAISE_PRIVILEGE` 执行频率/位置）、内核对象池索引申请失败 | 非特权任务试图通过直接地址跳转进入特权函数而触发 MemManage/HardFault（MPU fault 寄存器 `CFSR`/`MMFAR` 等，属 port 寄存器，写卡时核对） | MPU 正常拒绝越权访问也会产生 fault，命中一次代表“尝试访问越界内存”而不是确认入侵成功 | 写卡时核对 |
| Zephyr 用户模式权限拒绝 | `LOG_ERR`：`thread ... does not have permission on ...`（`userspace.c:667-669`）及 `"permission bitmap"` hexdump；`k_object_dump_error` 的 `"is not a valid ..."`/`"used before initialization"`/`"in use"` | 特定线程句柄/索引对高价值内核对象（驱动 device、IPC 对象）持续 `-EPERM`；`-EADDRINUSE`（重复初始化）非预期出现 | 驱动初始化阶段或用户程序正常权限探测可能有少量拒绝；`LOG_ERR` 是否输出受 Zephyr 日志级别/编译过滤（`CONFIG_LOG` 等）影响，编译关闭日志则串口不可见 | 写卡时核对 |
| Zephyr 系统调用异常 | `LOG_ERR`：`Bad system call id ... invoked`（`userspace.c:997`）、`Unimplemented system call`（`userspace.c:1013`）以及随后 `arch_syscall_oops` 输出的 fatal error 信息 | 非预期调用号（`bad_id` 偏离合法范围或指向被裁剪接口）、同一用户线程短时间多次 bad/unimplemented syscall、oops 后线程退出或整板重启 | 开发期应用程序调用了未在当前内核配置启用的 syscall（weak 别名落到 `handler_no_syscall`）会触发同样字符串，属于配置不一致而非攻击；未开 `LOG` 后端时串口无文本，只有 crash dump | 写卡时核对 |
| Zephyr MCUboot 构建与镜像 | 构建日志（CMake `WARNING`/`FATAL_ERROR`、imgtool 调用命令行）、产物文件名（`zephyr.signed.bin` vs `zephyr.signed.confirmed.bin`）、镜像头 `ih_ver` 与 trailer 确认位 | 构建日志出现 `"Neither CONFIG_MCUBOOT_GENERATE_UNSIGNED_IMAGE or CONFIG_MCUBOOT_SIGNATURE_KEY_FILE are set"` 的 WARNING 却仍产出发布固件；正式升级包使用 `--pad --confirm` 工厂镜像替代 OTA 测试镜像（或反之） | `MCUBOOT_GENERATE_UNSIGNED_IMAGE` 在本地开发联调中合法；确认镜像本身是给工厂直烧设计的，不能脱离分发通道判断恶意 | 写卡时核对 |
| 镜像符号与内存布局基线 | ELF `LOAD` 段 `Flg`（是否出现非预期 `RWE`）、`_k_syscall_table` 所在段是否只读、`pxEnd`/`pxCurrentTCB` 地址是否落在预期 RAM `RW` 区间、`nm --print-size` 符号大小差 | 与可信基线比，相同源码/配置/工具链下关键符号大小突变、内核 TCB/堆指针变量地址漂移出 `.bss`/`.data` 范围、代码段映射到可写段 | 编译器版本/链接顺序/LTO 开关改变都会导致符号地址与大小合法变化； stripped 固件无符号表属正常发布形态，应退回 ELF section/MAP 或字节基线 | 写卡时核对 |

核对清单：

1. 配置开关核对（先把“默认没开”的防护挑出来）：FreeRTOS 查 `FreeRTOSConfig.h` 与 port 编译定义中的 `configUSE_MPU_WRAPPERS_V1`（默认 0 即 V2）、`portUSING_MPU_WRAPPERS`、`configENABLE_HEAP_PROTECTOR`（默认 0）、`configHEAP_CLEAR_MEMORY_ON_FREE`、`configCHECK_FOR_STACK_OVERFLOW`（默认 0）、`INCLUDE_uxTaskGetStackHighWaterMark`/`2`、`configUSE_TRACE_FACILITY` 以及应用是否定义了非空 `configASSERT`；Zephyr 查 `zephyr/.config` 中的 `CONFIG_USERSPACE`、`CONFIG_BOOTLOADER_MCUBOOT`、`CONFIG_MCUBOOT_SIGNATURE_KEY_FILE`、`CONFIG_MCUBOOT_GENERATE_UNSIGNED_IMAGE`、`CONFIG_MCUBOOT_GENERATE_CONFIRMED_IMAGE`、`CONFIG_MCUBOOT_IMGTOOL_OVERWRITE_ONLY`。
2. 链接一致性核对：Zephyr 链接偏移 `CONFIG_ROM_START_OFFSET`/`--header-size` 与设备树 `slot0_partition`/`slot1_partition` 地址、大小及 MCUboot 侧配置一致；`MCUBOOT_IMGTOOL_OVERWRITE_ONLY` 与 MCUboot Bootloader 端 `MCUBOOT_OVERWRITE_ONLY` 一致。
3. 内存基线落盘：对基线 ELF 保存 `readelf -lW/-SW` 输出、按地址排序的 `nm --print-size` 列表与链接 `.map` 文件；注意 `.map`/`nm` 基线文件本身可能泄露符号布局，只随授权测试资料保存。

## 6. 来源与许可

- **证据状态**：`静态摘录`。代码与配置片段逐字摘自 `上游原文/` 固定提交原件（只省略号标出中间未摘行），未交叉编译或运行。第 4 节命令与第 5 节判据为基于源码和 binutils 文档核对的方法说明，非本机实测结果。
- **取得时间**：2026-12-24。适用条件：固定版本源码静态分析与自有固件只读核对。所有上游原件（MIT 与 Apache-2.0）**独立归档，不并入自写 MIT 内容**；本文补写文字与核对清单采用 MIT。

| 来源项目 | 原始地址与库内路径 | 固定 tag / commit | 许可与署名条件 | 适用条件 |
| --- | --- | --- | --- | --- |
| FreeRTOS-Kernel | <https://github.com/FreeRTOS/FreeRTOS-Kernel>；库内 [heap_5.c](上游原文/FreeRTOS-Kernel/portable/MemMang/heap_5.c)、[tasks.c](上游原文/FreeRTOS-Kernel/tasks.c)、[stack_macros.h](上游原文/FreeRTOS-Kernel/include/stack_macros.h)、[mpu_wrappers.c](上游原文/FreeRTOS-Kernel/portable/Common/mpu_wrappers.c)、[mpu_wrappers_v2.c](上游原文/FreeRTOS-Kernel/portable/Common/mpu_wrappers_v2.c)、[FreeRTOS.h](上游原文/FreeRTOS-Kernel/include/FreeRTOS.h)、[LICENSE.md](上游原文/FreeRTOS-Kernel/LICENSE.md) | tag `V11.1.0`；commit `dbf70559b27d39c1fdb68dfb9a32140b6a6777a0` | MIT，Copyright (C) 2021 Amazon.com, Inc. or its affiliates；分发须保留版权与许可声明 | 代码与默认宏值对应 FreeRTOS-Kernel V11.1.0；`portRAISE_PRIVILEGE`/`portMEMORY_BARRIER`/MPU 区域编程与 fault 寄存器因 `port/` 具体 MCU port 而异（未归档 port 源码） |
| Zephyr RTOS | <https://github.com/zephyrproject-rtos/zephyr>；库内 [userspace.c](上游原文/Zephyr/kernel/userspace.c)、[syscall.h](上游原文/Zephyr/include/zephyr/syscall.h)、[gen_syscalls.py](上游原文/Zephyr/scripts/build/gen_syscalls.py)、[Kconfig.mcuboot](上游原文/Zephyr/modules/Kconfig.mcuboot)、[mcuboot.cmake](上游原文/Zephyr/cmake/mcuboot.cmake)、[LICENSE](上游原文/Zephyr/LICENSE) | tag `v4.1.0`；commit `7823374e872145b5bd018bfe447839eb36042611` | Apache-2.0，版权头见各源文件（Intel Corporation 等；CMake/Kconfig 文件自身版权头随原件保留）；分发须附许可证副本并标注修改 | 用户模式行为以 `CONFIG_USERSPACE` 开启为前提；`K_SYSCALL_MEMORY_READ/WRITE`、`arch_syscall_oops` 与 MPU 底层实现属于未归档头/port 文件，正文已在相应处注明写卡时核对；`mcuboot.cmake` 片段只摘 `.bin` 分支，`.hex` 分支逻辑类似未重复摘录 |
