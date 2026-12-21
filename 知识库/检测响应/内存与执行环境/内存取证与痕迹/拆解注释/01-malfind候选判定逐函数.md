# Malfind 候选判定逐函数拆解

> 本文是中文补写注释，不改写上游源码全文。引用的代码片段来自 [malfind.py](../上游原文/volatility3/volatility3/framework/plugins/windows/malware/malfind.py)（提交 `d65e75a24caed84751a27a2e18c6917b2ea7e09d`，296 行）；文件头版权为 Volatility Foundation，许可为 [Volatility Software License 1.0](../上游原文/volatility3/LICENSE.txt)。行号是当前保存版本的物理行号；未编译、未运行插件。

## 入口和依赖：L17–50

```python
class Malfind(interfaces.plugins.PluginInterface):
    """Lists process memory ranges that potentially contain injected code."""

    _required_framework_version = (2, 22, 0)
    _version = (1, 1, 0)
```

`class` 的 docstring 只说“可能包含注入代码的范围”，不是“确认的注入代码”。`get_requirements` 要求内核模块架构为 `Intel32` / `Intel64`，可选 `pid`（整数列表）、默认 `False` 的 `dump`，并要求 `pslist >= 3.0.0`、`vadinfo >= 2.0.0`（L23–50）。旧入口 [windows/malfind.py](../上游原文/volatility3/volatility3/framework/plugins/windows/malfind.py#L18-L21) 只是一个 `PluginRenameClass` 转发壳，指向 `windows.malware.malfind.Malfind`；实际逻辑在本文文件。

## `is_vad_empty`：以 4 KiB 为单位过滤空区（L52–82）

```python
    @classmethod
    def is_vad_empty(cls, proc_layer, vad):
        CHUNK_SIZE = 0x1000
        all_zero_page = b"\x00" * CHUNK_SIZE

        offset = 0
        vad_length = vad.get_size()

        while offset < vad_length:
            next_addr = vad.get_start() + offset
            if (
                proc_layer.is_valid(next_addr, CHUNK_SIZE)
                and proc_layer.read(next_addr, CHUNK_SIZE) != all_zero_page
            ):
                return False
            offset += CHUNK_SIZE

        return True
```

逐段解释：

1. `CHUNK_SIZE = 0x1000` 与 `all_zero_page = b"\x00" * CHUNK_SIZE`：每次读一页（这里的硬编码是 4096 字节，而不是 `proc_layer.page_size`）；全零页常量与读取结果直接比较。
2. 循环上界是 `vad.get_size()`，但 `next_addr` 用 `vad.get_start() + offset`。VAD 区间在操作系统侧按页粒度保证，`get_size` 见 [symbols 扩展](../上游原文/volatility3/volatility3/framework/symbols/windows/extensions/__init__.py#L259-L261)。
3. `is_valid(next_addr, CHUNK_SIZE)` 为假（不可翻译/页缺失）时，不读取也不调用 `read`，该页按“空”处理；若为真且读到任何非全零页，立刻返回 `False`。`and` 的短路顺序保证了无效地址不会先被 `read`。
4. 只有所有 4 KiB 页都无效或全零才返回 `True`。这意味着一个 VAD 的所有页都被换出/不可读时会被整体跳过；文档字符串把“paging 不可用”“全零”“二者组合”列为忽略假阳性的意图（L54–57）。
5. 该函数不检查页是不是共享零页、不检查内容是否是合法指令，也不判断是否曾写过。首次出现的非零页只证明“在这一采集时刻，这一页读得到且不是 16 进制全零”。

## `list_injection_sites`：从 VAD 到候选区间（L102–191）

### 建立进程层和异常出口（L126–136）

```python
        proc_id = "Unknown"
        try:
            proc_id = proc.UniqueProcessId
            proc_layer_name = proc.add_process_layer()
        except exceptions.InvalidAddressException as excp:
            vollog.debug(
                f"Process {proc_id}: invalid address {excp.invalid_address} in layer {excp.layer_name}"
            )
            return None

        proc_layer = context.layers[proc_layer_name]
```

- 进程层 `proc_layer_name` 通过 `_EPROCESS.add_process_layer()` 建立；没有进程地址层就无法把 VAD 范围和进程内容对应起来。
- 这里 `return None` 位于生成器函数内部，终结当前进程的候选迭代，不影响外层 `for proc in procs` 继续下一个进程。只捕获 `InvalidAddressException`；其他异常不由这一块处理。

### 保护字符串、dirty 页筛选（L138–168）

```python
        for vad in proc.get_vad_root().traverse():
            protection_string = vad.get_protection(
                vadinfo.VadInfo.protect_values(
                    context, kernel_layer_name, symbol_table
                ),
                vadinfo.winnt_protections,
            )
            write_exec = "EXECUTE" in protection_string and "WRITE" in protection_string
            dirty_page = None
            if not write_exec:
                if "EXECUTE" in protection_string:
                    for page in range(
                        vad.get_start(), vad.get_end(), proc_layer.page_size
                    ):
                        try:
                            if proc_layer.is_dirty(page):
                                dirty_page = page
                                break
                        except exceptions.InvalidAddressException:
                            break
                    if dirty_page is None:
                        continue
                else:
                    continue
```

注释与判断顺序：

1. 循环源是 VAD 树遍历器，不是全部物理页。遍历本身的截断条件（未知标签、深度、环、坏指针）见 [02-VAD树保护与脏页.md](02-VAD树保护与脏页.md)。
2. 保护字符串由 `vad.get_protection(protect_values, winnt_protections)` 生成：`protect_values` 动态读 `MmProtectToValue` 的 32 项数组，随后按 `winnt_protections` 位掩码用 `|` 拼名字（[vadinfo.py L84–112](../上游原文/volatility3/volatility3/framework/plugins/windows/vadinfo.py#L84-L112)、[extensions/__init__.py L326–342](../上游原文/volatility3/volatility3/framework/symbols/windows/extensions/__init__.py#L326-L342)）。缺少 `kernel_virtual_offset` 时 `protect_values` 抛 `ValueError`，本函数没有捕获。
3. L145 的 `"WRITE" in protection_string` 是**子串判断**：`PAGE_EXECUTE_READWRITE` 和 `PAGE_EXECUTE_WRITECOPY` 都含 `WRITE`。因此 `write_exec=True` 覆盖了可写执行和写时复制两类保护，不是严格的“可写”位测试。反过来，`"EXECUTE" in` 可识别 `PAGE_EXECUTE` 家族；`PAGE_GUARD` 等附加标志如果被拼在字符串里，也会被带着判断。
4. 当 `write_exec` 为假且保护含 `EXECUTE` 时，按实际页大小遍历 VAD，寻找第一页 `is_dirty(page)` 为真的页。`is_dirty` 在 [intel.py L141–144, L341–343](../上游原文/volatility3/volatility3/framework/layers/intel.py#L341-L343) 读取页表项第 6 位；它不检查该页内容、权限或写入者。
5. 若扫描中 `InvalidAddressException`，直接 `break` 出页循环；`dirty_page` 仍为 `None` 时执行 `continue`，即丢弃该 VAD。注意：如果异常发生在找到 dirty 页之前，后面即便有 dirty 页也不会再检查；如果异常发生在已经找到 dirty 页之后，循环其实已 `break` 出来，不再抛异常。
6. 当 `write_exec` 为真时，整个 `if not write_exec` 块不执行，`dirty_page` 保持 `None`。当 `not write_exec` 且保护不含 `EXECUTE` 时，`else: continue` 直接跳过。只有“非可写可执行且保护含 EXECUTE 的 dirty 页 VAD”或“可写可执行 VAD”能继续到下一道过滤。

### 资格过滤、空区过滤和数据长度（L170–191）

```python
            if (vad.get_private_memory() == 1 and vad.get_tag() == "VadS") or (
                vad.get_private_memory() == 0
                and protection_string != "PAGE_EXECUTE_WRITECOPY"
            ):
                if cls.is_vad_empty(proc_layer, vad):
                    continue

                if dirty_page is not None:
                    vollog.debug(
                        f"[proc_id {proc_id}] Found suspicious DIRTY + {protection_string} page at {hex(dirty_page)}"
                    )
                start = vad.get_start()
                length = 64
                data = renderers.LayerData(
                    context=context,
                    layer_name=proc_layer_name,
                    offset=start,
                    length=length,
                    no_surrounding=True,
                )
                yield (vad, data)
```

条件可以拆成两条可读规则：

- **私有路径**：`PrivateMemory == 1` 且 `Tag == "VadS"`。标签是 `VadF`、未知或 `None` 的私有节点不在这里列出；`PrivateMemory` 的读取有多个 Windows 版本的字段分支（[extensions L283–315](../上游原文/volatility3/volatility3/framework/symbols/windows/extensions/__init__.py#L283-L315)）。
- **非私有路径**：`PrivateMemory == 0` 且 `protection_string != "PAGE_EXECUTE_WRITECOPY"`。这里比较的是完整字符串；若字符串是 `PAGE_EXECUTE_WRITECOPY|PAGE_GUARD` 或带其他标志，精确不等，会进入候选。正常映像映射的 `PAGE_EXECUTE_WRITECOPY` 被排除，其他非私有保护（包括 dirty 的 RX、以及所有 `write_exec` 为真的保护）进入候选。

通过资格后，`is_vad_empty` 才运行；它按 4 KiB 反复读，耗时与 VAD 大小成正比。重复区域不会去重。通过后只 yield `(vad, LayerData(offset=start, length=64, no_surrounding=True))`：注意数据对象只覆盖从 VAD 起点开始的 64 字节，不是整个 VAD；完整区间只是由 `vad.get_start()` / `get_end()` 留在 VAD 对象中。`dirty_page` 不在 yield 元组里，仅出现在 debug 日志（最高详细度才能看到），普通 `TreeGrid` 没有“dirty 页地址”列。

另外，`list_injections`（L84–100）把同一候选流再包一层，读取 `data_object.offset`、长度 64 的原始字节并返回 `(vad, bytes)`；它不在默认 `_generator` 的路径上，默认生成器直接使用 `LayerData`。

## `_generator`：Notes、反汇编、dump 与列输出（L193–269）

### 首 64 字节匹配（L197–222）

```python
        refined_criteria = {
            b"MZ": "MZ header",
            b"\x55\x8b": "PE header",
            b"\x55\x48": "Function prologue",
            b"\x55\x89": "Function prologue",
        }
```

- 读取长度是 64 字节，带 `pad=True`：`data = data_object.context.layers[...].read(offset, length, True)`。
- `if data[:2] in refined_criteria` 只看前两个字节；匹配后把字典值赋给 `notes`，否则 `notes` 保持 `renderers.NotApplicableValue()`（显示 `N/A`）。
- **它不影响 `list_injection_sites` 是否 yield**，只是展示列。`b"\x55\x8b"` 被标为 `PE header` 是上游标签；`55 8b` 也是 32 位 x86 常见的 `push ebp; mov ebp, esp` 序言开头，不能当作完整 PE 头或注入证据。真正的 PE 文件通常还需看 `MZ` 后的 `e_lfanew` 与 `PE\0\0`，这里都没有检查。

### 架构选择（L224–230）

```python
                # If we're on a 64 bit kernel, we may still need 32 bit disasm due to wow64
                if is_32bit_arch or proc.get_is_wow64():
                    architecture = "intel"
                else:
                    architecture = "intel64"

                disasm = renderers.Disassembly(data, vad.get_start(), architecture)
```

`is_32bit_arch` 用 `not symbols.symbol_table_is_64bit(...)` 判断（L205–207）。64 位内核上的 WoW64 进程按 32 位 `intel` 反汇编；`get_is_wow64` 的字段读取实现在 [extensions L1012–1021](../上游原文/volatility3/volatility3/framework/symbols/windows/extensions/__init__.py#L1012-L1021)，读不到成员时返回 `False`。64 字节反汇编可能截断长函数；不构成完整反汇编。

### dump 分支及其 `None` 风险（L232–244）

```python
                file_output = "Disabled"
                if self.config["dump"]:
                    file_output = "Error outputting to file"
                    try:
                        file_handle = vadinfo.VadInfo.vad_dump(
                            self.context, proc, vad, self.open
                        )
                        file_handle.close()
                        file_output = file_handle.preferred_filename
                    except (exceptions.InvalidAddressException, OverflowError) as excp:
                        vollog.debug(
                            f"Unable to dump PE with pid {proc.UniqueProcessId}.{vad.get_start():#x}: {excp}"
                        )
```

- 未启用 dump 时显示 `Disabled`；启用后先设 `Error outputting to file`，成功时改为实际文件名。
- `vad_dump` 的签名返回 `Optional[FileHandlerInterface]`（[vadinfo.py L135–199](../上游原文/volatility3/volatility3/framework/plugins/windows/vadinfo.py#L135-L199)）。它在 `0 < maxsize < vad.get_size()`（默认 `maxsize = 1 GiB`）、起点/终点读取失败、进程层创建失败、打开/写入异常、读取抛异常等分支返回 `None`（L157–168、L171–178、L182–197）。
- 本处只捕获 `InvalidAddressException` 与 `OverflowError`，且不检查 `file_handle is None`；因此“dump=True 且某个候选 VAD 超过 1 GiB”在静态流程中会走到 `None.close()` 抛 `AttributeError`，中断本次生成器。对比 [vadinfo 的 `_generator` L243–250](../上游原文/volatility3/volatility3/framework/plugins/windows/vadinfo.py#L243-L250)，那里有 `if file_handle:` 保护。此结论是读码推导，未执行复现。
- 文件名与分块读取规则见 [vadinfo.py](../上游原文/volatility3/volatility3/framework/plugins/windows/vadinfo.py#L180-L193)：`pid.<pid>.vad.<start>–<end>.dmp`，每块 10 MiB，`proc_layer.read(offset, to_read, pad=True)`；“dump PE”是 L234/243 的日志文字，实际导出的是整个 VAD 内容。

### `run` 与 12 个输出列（L271–296）

`run` 通过 `pslist.PsList.create_pid_filter(self.config.get("pid", None))` 构造过滤函数，再把 `pslist.PsList.list_processes(...)` 交给 `_generator`。列顺序如下（L274–288）：

| 列 | 来源 | 注意 |
| --- | --- | --- |
| `PID` / `Process` | `UniqueProcessId`、`array_to_string(proc.ImageFileName)` | 进程名来自内核 `_EPROCESS.ImageFileName` 固定字段，不是 PEB 全路径 |
| `Start VPN` / `End VPN` | `vad.get_start()` / `vad.get_end()` | 这两个是包含首尾的字节地址 |
| `Tag` | `vad.get_tag()` | 读自节点前 4/12 字节；可能为 `None` |
| `Protection` | 再次调用 `get_protection(...)` | 解出的保护字符串；可能为空 |
| `CommitCharge` / `PrivateMemory` | VAD 字段访问器 | 是记账标志，不是运行时物理页计数 |
| `File output` | dump 分支结果 | 默认 `Disabled`；出错可能显示错误文案或直接异常 |
| `Notes` | 前两字节匹配结果或 `N/A` | 展示用提示，不是资格判定 |
| `Hexdump` | `LayerData`（前 64 字节） | 只在 VAD 起始位置 |
| `Disasm` | `renderers.Disassembly` | 64 字节反汇编，WoW64 时切到 `intel` |

## 调用链一张图

```text
run()                                                       L271
  -> pslist.PsList.create_pid_filter + list_processes
  -> _generator(procs)                                     L193
       -> _generator 读列用的 data                           L213-220
       -> list_injection_sites(proc)                       L103
            -> proc.add_process_layer()                    L126-136
            -> proc.get_vad_root().traverse()              L138
                 -> get_tag + cast(_MMVAD_SHORT/_MMVAD)    (symbols)
            -> get_protection + protect_values             L139-144
            -> is_dirty(page) 页表第 6 位                  L147-166
            -> PrivateMemory / Tag / 保护字符串过滤         L170-173
            -> is_vad_empty() 4 KiB 逐页                   L174-175
            -> yield (vad, LayerData 64B@start)            L182-191
       -> Notes 首两字节 / Disasm / 可选 vad_dump          L216-244
       -> 输出 Stream                   L246-269
```

## 静态检查清单

- 读结果时先看 `Tag`、`Protection`、`PrivateMemory`、`CommitCharge`，确认它为什么能越过 L170–173；再看 `Hexdump` / `Disasm` 是否只是前 64 字节。
- 若 `Protection` 含 `PAGE_GUARD` 等标志，不要把它当成纯粹的 `PAGE_EXECUTE_WRITECOPY` 或 RWX；区分精确字符串、子串命中与位标志。
- 若 `Hexdump` 是零或空，考虑 `is_vad_empty` 以及采集层不可读页；若显示 `MZ`，仍要检查完整 PE 与映射来源。
- 若开了 `--dump` 且列报错/中途停止，检查候选 VAD 大小是否超过 1 GiB 以及是否落入 `vad_dump` 返回 `None` 的路径。
- 候选只证明 VAD 元数据与部分内容满足上述静态条件；排除合法 JIT、运行时和映射需要其他证据。

---

## 出处、版本与许可

- **来源**：`VolatilityFoundation/volatility3`，提交 `d65e75a24caed84751a27a2e18c6917b2ea7e09d`；原文见 [上游原文/volatility3/volatility3/framework/plugins/windows/malware/malfind.py](../上游原文/volatility3/volatility3/framework/plugins/windows/malware/malfind.py)。
- **许可**：Volatility Software License 1.0，随附于 [上游原文/volatility3/LICENSE.txt](../上游原文/volatility3/LICENSE.txt)；原文件头版权为 Volatility Foundation。本页是独立中文注释，不替代原许可。
- **取得日期**：2026-12-20。**证据状态**：仅静态阅读；未编译、未运行、未实测。
