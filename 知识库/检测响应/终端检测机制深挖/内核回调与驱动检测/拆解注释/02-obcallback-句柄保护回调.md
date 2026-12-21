# 拆解注释 02：`obcallback` 样例——对象句柄保护回调

源文件：[callback.c](../上游原文/Windows-driver-samples/general/obcallback/driver/callback.c)（microsoft/Windows-driver-samples，提交 `bc620750`，MS-PL）。以下按函数和行号注释，只摘录短片段，不重述全文。

## 1. 全局与常量（第 20–38 行）

```c
#define CB_PROCESS_TERMINATE 0x0001
#define CB_THREAD_TERMINATE  0x0001   // 第 24–25 行
```

- `TdCallbacksMutex`（第 20 行）是保护注册/注销临界区的 guarded mutex；`bCallbacksInstalled`（第 21 行）与 `pCBRegistrationHandle`（第 28 行）保存 `ObRegisterCallbacks` 的结果。
- `CBOperationRegistrations[2]`（第 31 行）容纳进程与线程两个类型项；`TdwProtectName`/`TdProtectedTargetProcess`/`TdProtectedTargetProcessId`（第 36–38 行）保存用户态指定的“要保护的进程名”及匹配到的进程。
- 注释：样例只掩去 `PROCESS_TERMINATE`/`THREAD_TERMINATE` 两个位，不是通用句柄过滤器；进程保护范围由命令行匹配决定，现实产品会用更可靠的标识（可执行路径、PID、签名等）。

## 2. 注销：`TdDeleteProtectNameCallback`（第 44–70 行）

```c
if (bCallbacksInstalled) {
    ObUnRegisterCallbacks(pCBRegistrationHandle);   // 第 56 行
    pCBRegistrationHandle = NULL;
    bCallbacksInstalled = FALSE;
}
```

- 在持有 `TdCallbacksMutex` 的情况下注销，防止与安装并发。
- 注释：`ObUnRegisterCallbacks` 返回时不再有新的 pre/post 回调进入；已在进行中的回调由内核同步等待。因此应在驱动卸载路径里、且在停止对外服务之后调用。

## 3. 安装：`TdProtectNameCallback`（第 77–172 行）

| 行号 | 内容 | 注释 |
| --- | --- | --- |
| 101 | 把目标进程名 memcpy 到 `TdwProtectName` | 固定长度缓冲，需自行保证长度边界；样例的输入来自用户态 IOCTL |
| 110 | `if (bCallbacksInstalled == FALSE)` | 只在首次设置时注册，后续修改名字不重复注册 |
| 118–122 | 进程类型项：`PsProcessType`，`OB_OPERATION_HANDLE_CREATE | OB_OPERATION_HANDLE_DUPLICATE`，pre/post 回调 | 只关心“取得句柄”与“复制句柄”两种操作；对已持有句柄的终止调用无感 |
| 124–128 | 线程类型项：`PsThreadType`，同样两个操作位与同一对回调 | 线程项保护的是“终止目标进程的线程”；pre 回调内再按所属进程 ID 判断 |
| 131 | `RtlInitUnicodeString(&CBAltitude, L"1000")` | altitude 字符串；多个安全产品按此排序决定回调先后 |
| 133–137 | 填充 `OB_CALLBACK_REGISTRATION`：版本、数量 2、altitude、注册上下文、数组指针 | `RegistrationContext` 会原样出现在 post 回调的 `RegistrationContext` 参数中 |
| 140–143 | `ObRegisterCallbacks(&CBObRegistration, &pCBRegistrationHandle)` | 内核分配注册句柄；失败时不能调用 `ObUnRegisterCallbacks` |
| 145–153 | 失败打印状态并释放互斥；成功置 `bCallbacksInstalled = TRUE` | 失败路径必须先释放互斥再退出（第 150 行），避免死锁 |

## 4. 目标匹配：`TdCheckProcessMatch`（第 178–253 行）

- 入参是 `PCUNICODE_STRING` 命令行；函数把它复制到内部宽字符缓冲，再用 `wcsstr(CommandLineBuffer, TdwProtectName)`（第 226 行）做**子串**匹配，命中后记录 `(Process, ProcessId)`（第 233–234 行）。
- 注释：子串匹配意味着任何命令行包含该名字的进程都会被保护，且只在用户态通知驱动时扫描一次，之后才安装回调。这一段是“谁被保护”的全部判据，也是检测映射里要关注的策略点。

## 5. pre 回调：`CBTdPreOperationCallback`（第 259–416 行）

流程按分支展开：

1. **进程对象**（`ObjectType == *PsProcessType`）：
   - 第 294 行：不是被保护进程则跳到退出；
   - 第 304 行：若请求方就是目标进程本身（`PreInfo->Object == PsGetCurrentProcess()`）则放过——自访问终止位不构成威胁；
   - 第 312 行：`AccessBitsToClear = CB_PROCESS_TERMINATE`。
2. **线程对象**（`ObjectType == *PsThreadType`）：
   - 第 316 行：`PsGetThreadProcessId` 取线程所属进程；
   - 第 325 行：不属于目标进程则放过；
   - 第 333 行：请求方 PID 等于目标 PID 则放过；
   - 第 341 行：`AccessBitsToClear = CB_THREAD_TERMINATE`。
3. **取得要改写的访问掩码**（第 352–364 行）：

```c
switch (PreInfo->Operation) {
case OB_OPERATION_HANDLE_CREATE:
    AccessBits = &PreInfo->CreateHandleInformation.DesiredAccess;
    break;
case OB_OPERATION_HANDLE_DUPLICATE:
    AccessBits = &PreInfo->DuplicateHandleInformation.DesiredAccess;
    break;
}
```

4. **过滤与内核句柄例外**（第 371–377 行）：

```c
if (PreInfo->KernelHandle != 1) {
    *DesiredAccess &= ~AccessBitsToClear;
    *DesiredAccess |= AccessBitsToSet;
}
```

   - `KernelHandle != 1` 说明这是用户态句柄创建/复制路径，样例在此去掉终止位；内核句柄保持原样。
   - 该判断是理解“句柄回调可保护的范围”的关键：内核模式下通过 `ZwOpenProcess`+`PROCESS_TERMINATE` 等方式取得的访问不受此样例过滤。
5. 第 383 行 `TdSetCallContext` 把回调上下文挂到 `PreInfo->CallContext`，供 post 阶段使用；最后返回 `OB_PREOP_SUCCESS`（第 415 行）。pre 回调不能返回“拒绝”，只能改写访问位。

## 6. post 回调：`CBTdPostOperationCallback`（第 423 行起）

```c
TdCheckAndFreeCallContext(PostInfo, CallbackRegistration);   // 第 430 行
```

- post 回调发生在句柄创建/复制完成之后，**不能改变操作结果**，只做资源清理与记录。
- 若 pre 阶段返回的是 `OB_PREOP_SUCCESS`，post 必然被调用（操作成功与否通过 `PostInfo` 判断）；pre 若省略了 post 指针则不会调用。这里的 `TdCheckAndFreeCallContext` 校验并释放 pre 分配的上下文。

## 7. 能力与限制小结

| 项 | 样例体现 | 通用结论 |
| --- | --- | --- |
| 可见对象 | 仅 `PsProcessType`/`PsThreadType` | 不能用于监控文件、注册表、事件、节对象句柄 |
| 可见操作 | `HANDLE_CREATE`/`HANDLE_DUPLICATE` | 只看“获得句柄”与“复制句柄”的时刻 |
| 可否拦截 | pre 去权限位 | 只能**削弱**权限，不能拒绝句柄创建本身，也不能阻止已持有合法权限句柄的后续操作 |
| 内核路径 | `KernelHandle != 1` 才改 | 内核句柄路径不在样例过滤范围 |
| post | 清理上下文 | 不能回滚或拒绝 |
| 卸载 | 显式 `ObUnRegisterCallbacks` | 不移除会导致驱动卸载失败或蓝屏 |
