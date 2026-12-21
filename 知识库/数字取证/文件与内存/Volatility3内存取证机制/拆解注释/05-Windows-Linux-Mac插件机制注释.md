# 注释 05：Windows、Linux 与 macOS 进程/内存插件的实现机制

本注释静态阅读 Volatility3 v2.28.2 自带插件与 `poolscanner` 模块的源码：Windows 的 `PsList`（需求、PID 过滤、活跃进程过滤、基于 `PsActiveProcessHead` 的双向枚举、输出生成器与列定义）；`PsScan`（物理偏移换算、基于 pool tag 约束的进程扫描、由物理对象反推虚拟进程与内核版本获取）；`PoolScanner`（池类型、池约束、池头扫描器、扩展扫描与兼容包装）；`CmdLine`（从 PEB 读取命令行与异常降级）；`NetScan`（网络对象池约束、扫描与输出生成器）；`malfind`（注入候选 VAD 的筛选条件、64 字节样本、反汇编与输出）；`registry/hivelist`（HiveList 遍历、正向/反向与回退扫描）；Linux 的 `PsList`（`TaskFields` 数据类、字段提取、`init_task` 链表遍历与输出列）；macOS 的 `PsList`（方法选择、PID 过滤分两段、生成器字段提取）。

固定上游：

- `volatilityfoundation/volatility3`，标签 `v2.28.2`，提交 `881e970121c16f0932fb9d16fbd5fb258cbcbf75`，许可 Volatility Software License 1.0（根目录 `LICENSE.txt`），取得日期 2026-12-21。

原文件（路径相对仓库根，原文在 [`../上游原文/Volatility3-v2.28.2/`](../上游原文/Volatility3-v2.28.2/LICENSE.txt) 下同名位置）：

- `volatility3/framework/plugins/windows/pslist.py`（本页节选）
- `volatility3/framework/plugins/windows/psscan.py`（本页节选）
- `volatility3/framework/plugins/windows/poolscanner.py`（本页节选）
- `volatility3/framework/plugins/windows/cmdline.py`（本页节选）
- `volatility3/framework/plugins/windows/netscan.py`（本页节选）
- `volatility3/framework/plugins/windows/malware/malfind.py`（本页节选）
- `volatility3/framework/plugins/windows/registry/hivelist.py`（本页节选）
- `volatility3/framework/plugins/linux/pslist.py`（本页节选）
- `volatility3/framework/plugins/mac/pslist.py`（本页节选）

对应主文章节：第 10 章（Windows 插件机制）、第 11 章（Linux 与 macOS 插件机制）、第 12 章（扫描、性能与资源访问）、第 13 章（工程接口与插件契约）。

说明：代码块为上游原文逐行节选（已去掉行尾回车符），未改动代码字符；中文说明写在代码块后的条目里。行号均指固定提交中 `Volatility3-v2.28.2/` 下的原文件行号，不是本页行号。上游含遗留标记注释的行（`pslist.py` L140、L198；`poolscanner.py` L246；`netscan.py` L172；`mac/pslist.py` L93 等）未被节选；`mac/pslist.py` 的过滤函数因此在标记行前后分为两段节选，正文提及处仅作文字说明。全部判断来自静态阅读，未安装、导入或运行 Volatility3、任何插件、池扫描、符号表或内存镜像。

---

## 1. Windows `PsList`：类声明、需求与版本

原文件 `volatility3/framework/plugins/windows/pslist.py` L21-61：

```python
class PsList(interfaces.plugins.PluginInterface, timeliner.TimeLinerInterface):
    """Lists the processes present in a particular windows memory image."""

    _required_framework_version = (2, 0, 0)

    # 3.0.0 - changed signature for `list_processes`
    _version = (3, 0, 1)
    PHYSICAL_DEFAULT = False

    @classmethod
    def get_requirements(cls):
        return [
            requirements.ModuleRequirement(
                name="kernel",
                description="Windows kernel",
                architectures=["Intel32", "Intel64"],
            ),
            requirements.BooleanRequirement(
                name="physical",
                description="Display physical offsets instead of virtual",
                default=cls.PHYSICAL_DEFAULT,
                optional=True,
            ),
            requirements.VersionRequirement(
                name="timeliner",
                component=timeliner.TimeLinerInterface,
                version=(1, 0, 0),
            ),
            requirements.ListRequirement(
                name="pid",
                element_type=int,
                description="Process ID to include (all other processes are excluded)",
                optional=True,
            ),
            requirements.BooleanRequirement(
                name="dump",
                description="Extract listed processes",
                default=False,
                optional=True,
            ),
        ]
```

要点：

1. `PsList` 同时继承 `PluginInterface` 与 `timeliner.TimeLinerInterface`，前者提供配置/运行框架，后者要求实现 `generate_timeline()`（见后文）。`_required_framework_version = (2, 0, 0)`，`_version = (3, 0, 1)`，注释说明 3.0.0 更改了 `list_processes` 的签名；`PHYSICAL_DEFAULT = False` 决定默认输出虚拟偏移。
2. 需求列表：`ModuleRequirement("kernel", architectures=["Intel32", "Intel64"])` 要求一个 Windows 内核模块；`BooleanRequirement("physical", default=False, optional=True)` 控制输出物理偏移；`VersionRequirement("timeliner", component=TimeLinerInterface, version=(1, 0, 0))` 确保时间线接口可用；`ListRequirement("pid", element_type=int, optional=True)` 只包含指定 PID；`BooleanRequirement("dump")` 控制是否提取进程文件。
3. 这些需求既用于自动魔法补全（层栈与符号表），也用于命令行参数映射（由 `cli` 根据需求生成 `--pid`、`--physical`、`--dump` 等）；`optional=True` 表示用户可以不给，默认值来自 `default`（布尔）或空列表（列表）。

## 2. PID 过滤工厂

原文件 `volatility3/framework/plugins/windows/pslist.py` L141-154：

```python
        pid_list = pid_list or []
        filter_list = [x for x in pid_list if x is not None]
        if filter_list:
            if exclude:

                def filter_func(x):
                    return x.UniqueProcessId in filter_list

            else:

                def filter_func(x):
                    return x.UniqueProcessId not in filter_list

        return filter_func
```

要点：

1. 该节选紧接 `create_pid_filter` 的初始 `filter_func` 占位与上一行被跳过的遗留标记注释（L140），因此代码块从 `pid_list = pid_list or []` 开始。`filter_list` 过滤掉 `None`，避免命令行传入空值影响判断。
2. 若 `filter_list` 为空（用户没给 PID 或全为 `None`），返回最初的 `filter_func(_)` 恒返回 `False`——约定“返回 True 表示忽略/过滤掉该对象”，所以恒 False 表示不过滤任何进程。
3. 非空时定义两个方向：`exclude=True` 时返回 `x.UniqueProcessId in filter_list`，即列表中的进程被排除；否则返回 `x.UniqueProcessId not in filter_list`，即只保留列表中的 PID。两个闭包都读取 `_EPROCESS` 的 `UniqueProcessId`。

## 3. 活跃进程过滤器

原文件 `volatility3/framework/plugins/windows/pslist.py` L157-179：

```python
    def create_active_process_filter(
        cls,
    ) -> Callable[[interfaces.objects.ObjectInterface], bool]:
        """A factory for producing a filter function that only returns
           active, userland processes. This prevents plugins from operating on terminated
           processes that are still in the process list due to smear or handle leaks as well
           as kernel processes (System, Registry, etc.). Use of this filter for plugins searching
           for system state anomalies significantly reduces false positive in smeared and terminated
           processes.
        Returns:
            Filter function for passing to the `list_processes` method
        """

        return lambda x: (
            not (
                x.is_valid()
                and x.ActiveThreads > 0
                and x.UniqueProcessId != 4
                and x.InheritedFromUniqueProcessId != 4
                and x.ExitTime.QuadPart == 0
                and x.get_handle_count() != renderers.UnreadableValue()
            )
        )
```

要点：

1. `create_active_process_filter()` 返回一个 lambda，**当对象满足所有“活跃用户态进程”条件时返回 False（不过滤），否则返回 True（过滤）**。因此过滤掉的包括：无效对象、`ActiveThreads` 不大于 0、PID 为 4、父 PID 为 4、`ExitTime.QuadPart` 非 0（已退出）、以及 `get_handle_count()` 返回 `UnreadableValue` 的对象。
2. 文档注释说明其目的：排除因 smear 或句柄泄漏仍留在进程链表中的已终止进程，以及 System、Registry 等内核进程；对搜索系统状态异常的插件能显著减少误报。`is_valid()` 的具体判定依赖扩展对象；`get_handle_count()` 与 `UnreadableValue()` 比较是特殊值判断。
3. 该过滤器依赖字段读取成功；若对象字段不可读，属性访问可能抛异常（本页节选未做捕获），调用方需结合自己的异常处理或先验证对象可读性。

## 4. `list_processes`：从 `PsActiveProcessHead` 双向枚举进程

原文件 `volatility3/framework/plugins/windows/pslist.py` L215-277：

```python
    def list_processes(
        cls,
        context: interfaces.context.ContextInterface,
        kernel_module_name: str,
        filter_func: Callable[[interfaces.objects.ObjectInterface], bool] = lambda _: (
            False
        ),
    ) -> Iterator["extensions.EPROCESS"]:
        """Lists all the processes in the given layer that are in the pid
        config option.

        Args:
            context: The context to retrieve required elements (layers, symbol tables) from
            layer_iname: The name of the layer on which to operate
            symbol_table_name: The name of the table containing the kernel symbols
            filter_func: A function which takes an EPROCESS object and returns True if the process should be ignored/filtered

        Returns:
            The list of EPROCESS objects from the `layer_name` layer's PsActiveProcessHead list after filtering
        """

        kernel = context.modules[kernel_module_name]

        if not kernel.offset:
            raise ValueError(
                "Intel layer does not have an associated kernel virtual offset, failing"
            )

        ps_aph_offset = kernel.get_symbol("PsActiveProcessHead").address
        list_entry = kernel.object(object_type="_LIST_ENTRY", offset=ps_aph_offset)

        # This is example code to demonstrate how to use symbol_space directly, rather than through a module:
        #
        # ```
        # reloff = self.context.symbol_space.get_type(
        #          self.config['nt_symbols'] + constants.BANG + "_EPROCESS").relative_child_offset(
        #          "ActiveProcessLinks")
        # ```
        #
        # Note: "nt_symbols!_EPROCESS" could have been used, but would rely on the "nt_symbols" symbol table not already
        # having been present.  Strictly, the value of the requirement should be joined with the BANG character
        # defined in the constants file
        reloff = kernel.get_type("_EPROCESS").relative_child_offset(
            "ActiveProcessLinks"
        )
        eproc = kernel.object(
            object_type="_EPROCESS",
            offset=list_entry.vol.offset - reloff,
            absolute=True,
        )

        seen = set()
        for forward in (True, False):
            for proc in eproc.ActiveProcessLinks.to_list(
                symbol_type=eproc.vol.type_name,
                member="ActiveProcessLinks",
                forward=forward,
            ):
                if proc.vol.offset in seen:
                    continue
                seen.add(proc.vol.offset)
                if not filter_func(proc):
                    yield proc
```

要点：

1. 参数 `filter_func` 默认恒返回 False（不过滤）。函数从 `context.modules[kernel_module_name]` 取内核模块；若 `kernel.offset` 为假（0 或 None），抛 `ValueError` 说明 Intel 层缺少内核虚拟偏移——这是未满足内核层自动魔法时的典型错误。
2. `ps_aph_offset = kernel.get_symbol("PsActiveProcessHead").address` 取得进程链表头符号地址，在该偏移以 `_LIST_ENTRY` 构造链表头对象。随后 `reloff = kernel.get_type("_EPROCESS").relative_child_offset("ActiveProcessLinks")` 取得 `ActiveProcessLinks` 在 `_EPROCESS` 中的相对偏移；从链表头偏移减去该偏移构造 `_EPROCESS`（`absolute=True` 表示偏移已是符号空间层的绝对虚拟地址，不再按父对象相对计算）。代码中的注释示范了如何直接用 `context.symbol_space.get_type(...)` 而不经模块，以及 `表名 + "!"` 拼接的注意事项。
3. `seen` 集合按对象偏移去重；`for forward in (True, False)` 先沿 `Flink` 正向后沿 `Blink` 反向调用 `ActiveProcessLinks.to_list(symbol_type=eproc.vol.type_name, member="ActiveProcessLinks", forward=forward)`。正向能走完整链时反向会重复已见偏移被跳过；若链表中间有损坏，反向遍历可从另一侧覆盖正向到不了的部分。`to_list` 的具体实现未在本页节选，其作用是把 `_LIST_ENTRY` 成员按容器类型还原为对象序列。
4. 对每个未见过且 `not filter_func(proc)` 的进程 yield。因此传入 `create_pid_filter` 可只保留指定 PID；传入 `create_active_process_filter` 可只保留活跃用户态进程。

## 5. `PsList._generator`：偏移、可选转储与异常跳过

原文件 `volatility3/framework/plugins/windows/pslist.py` L279-342：

```python
    def _generator(self):
        kernel = self.context.modules[self.config["kernel"]]

        pe_table_name = intermed.IntermediateSymbolTable.create(
            self.context, self.config_path, "windows", "pe", class_types=pe.class_types
        )

        memory = self.context.layers[kernel.layer_name]
        if not isinstance(memory, layers.intel.Intel):
            raise TypeError("Primary layer is not an intel layer")

        for proc in self.list_processes(
            self.context,
            self.config["kernel"],
            filter_func=self.create_pid_filter(self.config.get("pid", None)),
        ):
            if not self.config.get("physical", self.PHYSICAL_DEFAULT):
                offset = proc.vol.offset
            else:
                (_, _, offset, _, _) = list(
                    memory.mapping(offset=proc.vol.offset, length=0)
                )[0]

            file_output = "Disabled"

            try:
                if self.config["dump"]:
                    file_handle = self.process_dump(
                        self.context,
                        kernel.symbol_table_name,
                        pe_table_name,
                        proc,
                        self.open,
                    )
                    file_output = "Error outputting file"
                    if file_handle:
                        file_handle.close()
                        file_output = str(file_handle.preferred_filename)

                yield (
                    0,
                    (
                        proc.UniqueProcessId,
                        proc.InheritedFromUniqueProcessId,
                        proc.ImageFileName.cast(
                            "string",
                            max_length=proc.ImageFileName.vol.count,
                            errors="replace",
                        ),
                        format_hints.Hex(offset),
                        proc.ActiveThreads,
                        proc.get_handle_count(),
                        proc.get_session_id(),
                        proc.get_is_wow64(),
                        proc.get_create_time(),
                        proc.get_exit_time(),
                        file_output,
                    ),
                )

            except exceptions.InvalidAddressException:
                vollog.info(
                    f"Invalid process found at address: {proc.vol.offset:x}. Skipping"
                )
```

要点：

1. 先取内核模块，创建 `pe` 符号表（`intermed.IntermediateSymbolTable.create(self.context, self.config_path, "windows", "pe", class_types=pe.class_types)`），供 PE 头/节表解析使用；要求 `kernel.layer_name` 对应层是 `layers.intel.Intel` 实例，否则抛 `TypeError("Primary layer is not an intel layer")`。
2. 遍历 `list_processes(..., filter_func=create_pid_filter(self.config.get("pid", None)))`。偏移输出：默认用 `proc.vol.offset`（虚拟）；`physical` 为真时调用 `memory.mapping(offset=proc.vol.offset, length=0)`，取返回五元组的第 3 个元素（物理偏移）。`length=0` 只取第一段映射，因此若对象跨页/跨段只反映起始映射。
3. `dump` 为真时调用 `process_dump`（本页未节选其实现），用返回的 `FileHandler` 取得 `preferred_filename`；无论是否成功，初始状态写为 `"Disabled"`，置为 `"Error outputting file"` 后若句柄存在则关闭并改为文件名。`process_dump` 内部会通过 `proc.add_process_layer()` 创建进程层、读取 `_PEB` 与 `_IMAGE_DOS_HEADER` 后用 `dos_header.reconstruct()` 按节写文件。
4. 生成器每行 `(0, (...))`：深度 0 加 11 个列值——PID、PPID、`ImageFileName`（按数组最大长度转字符串，替换不可解码字符）、偏移（`format_hints.Hex` 包装）、活跃线程数、句柄数、会话 ID、是否 WoW64、创建时间、退出时间、文件输出。`InvalidAddressException` 被捕获，记录日志后跳过该进程，不中断整个列表。

## 6. `PsList.run`：列定义与输出类型

原文件 `volatility3/framework/plugins/windows/pslist.py` L351-371：

```python
    def run(self):
        offsettype = (
            "(V)" if not self.config.get("physical", self.PHYSICAL_DEFAULT) else "(P)"
        )

        return renderers.TreeGrid(
            [
                ("PID", int),
                ("PPID", int),
                ("ImageFileName", str),
                (f"Offset{offsettype}", format_hints.Hex),
                ("Threads", int),
                ("Handles", int),
                ("SessionId", int),
                ("Wow64", bool),
                ("CreateTime", datetime.datetime),
                ("ExitTime", datetime.datetime),
                ("File output", str),
            ],
            self._generator(),
        )
```

要点：

1. `offsettype` 根据 `physical` 配置取 `"(V)"` 或 `"(P)"`，拼入偏移列名 `Offset(V)`/`Offset(P)`，使同一插件在两种模式下的输出列名明确区分。
2. 列定义共 11 列且类型覆盖 `int`、`str`、`format_hints.Hex`、`bool`、`datetime.datetime`；`TreeGrid` 的列类型用于渲染器选择显示方式（见注释 04）。生成器返回的行必须与列顺序/数量一致。
3. `generate_timeline()`（L344-349，未节选）从同一 `_generator()` 取行，用第 0 列 PID、第 2 列进程名、第 3 列偏移作为描述，分别用第 8 列创建时间与第 9 列退出时间产出 `CREATED`/`MODIFIED` 事件。

## 7. `PsScan`：由虚拟偏移换算物理偏移

原文件 `volatility3/framework/plugins/windows/psscan.py` L70-93：

```python
    @classmethod
    def physical_offset_from_virtual(cls, context, layer_name, proc):
        """Calculate the physical offset from the virtual offset of a process.

        Args:
            context: The context containing layers and modules information.
            layer_name: The name of the layer containing the process memory.
            proc: The process object for which to calculate the physical offset.

        Returns:
            int: The physical offset of the process.
        Raises:
            TypeError: If the primary layer is not an Intel layer.
        """
        memory = context.layers[layer_name]

        if not isinstance(memory, layers.intel.Intel):
            raise TypeError("Primary layer is not an intel layer")

        (_, _, ph_offset, _, _) = list(
            memory.mapping(offset=proc.vol.offset, length=0)
        )[0]

        return ph_offset
```

要点：

1. `physical_offset_from_virtual(context, layer_name, proc)` 取指定层并要求是 `Intel` 层，否则抛 `TypeError`。
2. 调用 `memory.mapping(offset=proc.vol.offset, length=0)` 取第一段映射，返回第 3 个元素（物理偏移）。`length=0` 意味着只映射起始地址所在的页/段；若调用者只关心进程对象起始地址的物理位置，这足够。
3. 该辅助方法被 `create_offset_filter`（L95 起，未节选）用于按物理或虚拟偏移过滤扫描结果：`offset` 非空时根据 `physical`、`exclude` 组合返回比较函数。

## 8. `scan_processes`：基于池 tag 约束扫描进程

原文件 `volatility3/framework/plugins/windows/psscan.py` L148-178：

```python
    @classmethod
    def scan_processes(
        cls,
        context: interfaces.context.ContextInterface,
        kernel_module_name: str,
        filter_func: Callable[[interfaces.objects.ObjectInterface], bool] = lambda _: (
            False
        ),
    ) -> Iterable[interfaces.objects.ObjectInterface]:
        """Scans for processes using the poolscanner module and constraints.

        Args:
            context: The context to retrieve required elements (layers, symbol tables) from
            kernel_module_name: The name of the module for the kernel

        Returns:
            A list of processes found by scanning the `layer_name` layer for process pool signatures
        """

        kernel = context.modules[kernel_module_name]

        constraints = poolscanner.PoolScanner.builtin_constraints(
            kernel.symbol_table_name, [b"Pro\xe3", b"Proc"]
        )

        for result in poolscanner.PoolScanner.generate_pool_scan(
            context, kernel_module_name, constraints
        ):
            _constraint, mem_object, _header = result
            if not filter_func(mem_object):
                yield mem_object
```

要点：

1. `builtin_constraints(kernel.symbol_table_name, [b"Pro\xe3", b"Proc"])` 为 `_EPROCESS` 生成两类池标签约束：`Pro\xe3`（Vista 之后常见的进程池标签）与 `Proc`（旧版本标签）。约束的具体大小/页类型等由 `builtin_constraints` 根据符号表与内置表决定（该函数体未在节选范围）。
2. `PoolScanner.generate_pool_scan(context, kernel_module_name, constraints)` 产出 `(constraint, mem_object, header)` 三元组；忽略约束与池头，只对 `not filter_func(mem_object)` 的对象 yield。因此 `PsScan` 与 `PsList` 共享 PID 过滤器签名。
3. 扫描不依赖进程链表，可发现已退出但仍残留在内存中的 `_EPROCESS`（视池头与约束校验通过而定）；这是 `psscan` 相对 `pslist` 的核心差异。

## 9. `virtual_process_from_physical`：物理 `_EPROCESS` 反推虚拟对象

原文件 `volatility3/framework/plugins/windows/psscan.py` L180-234：

```python
    @classmethod
    def virtual_process_from_physical(
        cls,
        context: interfaces.context.ContextInterface,
        kernel_module_name: str,
        proc: interfaces.objects.ObjectInterface,
    ) -> Optional[interfaces.objects.ObjectInterface]:
        """Returns a virtual process from a physical addressed one

        Args:
            context: The context to retrieve required elements (layers, symbol tables) from
            kernel_module_name: The name of the module inside the kernel
            proc: the process object with physical address

        Returns:
            A process object on virtual address layer

        """

        ntkrnlmp = context.modules[kernel_module_name]

        version = cls.get_osversion(context, kernel_module_name)

        tleoffset = ntkrnlmp.get_type("_ETHREAD").relative_child_offset(
            "ThreadListEntry"
        )
        # Start out with the member offset
        offsets = [tleoffset]

        # If (and only if) we're dealing with 64-bit Windows 7 SP1
        # then add the other commonly seen member offset to the list
        bits = context.layers[ntkrnlmp.layer_name].bits_per_register
        if version == (6, 1, 7601) and bits == 64:
            offsets.append(tleoffset + 8)

        # Now we can try to bounce back
        for ofs in offsets:
            ethread = ntkrnlmp.object(
                object_type="_ETHREAD",
                offset=proc.ThreadListHead.Flink - ofs,
                absolute=True,
            )

            # Ask for the thread's process to get an _EPROCESS with a virtual address layer
            virtual_process = ethread.owning_process()
            # Sanity check the bounce.
            # This compares the original offset with the new one (translated from virtual layer)
            (_, _, ph_offset, _, _) = list(
                context.layers[ntkrnlmp.layer_name].mapping(
                    offset=virtual_process.vol.offset, length=0
                )
            )[0]
            if virtual_process and proc.vol.offset == ph_offset:
                return virtual_process
        return None
```

要点：

1. 某些 Windows 10 扫描结果已经是虚拟层对象，其它版本可能是物理层对象；要转储进程需要虚拟层对象（以便 `add_process_layer` 读取 PEB/PE）。方法先取 `_ETHREAD` 的 `ThreadListEntry` 相对偏移 `tleoffset`，并把 `tleoffset` 作为候选偏移；如果系统版本为 `(6, 1, 7601)` 且层寄存器位数 64（Windows 7 SP1 64 位），再加入 `tleoffset + 8` 作为第二候选（注释称这是该版本常见的另一种成员偏移）。
2. 对每个候选偏移 `ofs`，用 `proc.ThreadListHead.Flink - ofs` 构造 `_ETHREAD`（绝对偏移），调用其 `owning_process()`（扩展方法，未节选）得到线程所属进程对象（此时对象在虚拟层）。用 `mapping` 把该虚拟进程起始地址换回物理偏移，与传入 `proc.vol.offset` 比较；相等才返回该虚拟进程，确保反弹定位到同一个物理对象。
3. 两个候选都失败返回 `None`。若 `ThreadListHead` 或 `owning_process` 指向不可读地址，调用方在 `_generator` 中捕获了 `PagedInvalidAddressException`（见第 11 节）；其它 `InvalidAddressException` 子类是否会向上冒泡取决于具体异常类型。

## 10. `get_osversion`：从 KUSER_SHARED_DATA 与版本结构读取版本

原文件 `volatility3/framework/plugins/windows/psscan.py` L236-255：

```python
    @classmethod
    def get_osversion(
        cls,
        context: interfaces.context.ContextInterface,
        kernel_module_name: str,
    ) -> Tuple[int, int, int]:
        """Returns the complete OS version (MAJ,MIN,BUILD)

        Args:
            context: The context to retrieve required elements (layers, symbol tables) from
            kernel_module_name: The name of the module for the kernel
        Returns:
            A tuple with (MAJ,MIN,BUILD)
        """
        kuser = info.Info.get_kuser_structure(context, kernel_module_name)
        nt_major_version = int(kuser.NtMajorVersion)
        nt_minor_version = int(kuser.NtMinorVersion)
        vers = info.Info.get_version_structure(context, kernel_module_name)
        build = vers.MinorVersion
        return (nt_major_version, nt_minor_version, build)
```

要点：

1. `info.Info.get_kuser_structure(context, kernel_module_name)` 取 KUSER_SHARED_DATA 对象（`info` 模块未节选），从中读 `NtMajorVersion` 与 `NtMinorVersion` 并转为 `int`。
2. `info.Info.get_version_structure(context, kernel_module_name)` 取版本结构，用 `vers.MinorVersion` 作为 build 号，返回 `(主版本, 次版本, build)` 三元组。注意 build 号来自版本结构的 `MinorVersion` 字段（字段命名与直觉不同，按源码如此）。
3. 本方法只读共享数据与版本结构，不修改上下文；其返回值用于判断是否为 Windows 7 SP1 64 位，以及可能被其它自动魔法/插件复用。

## 11. `PsScan._generator`：扫描、转储与输出

原文件 `volatility3/framework/plugins/windows/psscan.py` L257-330：

```python
    def _generator(self):
        kernel = self.context.modules[self.config["kernel"]]
        pe_table_name = intermed.IntermediateSymbolTable.create(
            self.context, self.config_path, "windows", "pe", class_types=pe.class_types
        )
        memory = self.context.layers[kernel.layer_name]
        if not isinstance(memory, layers.intel.Intel):
            raise TypeError("Primary layer is not an intel layer")

        for proc in self.scan_processes(
            self.context,
            self.config["kernel"],
            filter_func=pslist.PsList.create_pid_filter(self.config.get("pid", None)),
        ):
            file_output = "Disabled"
            if self.config["dump"]:
                # windows 10 objects (maybe others in the future) are already in virtual memory
                if proc.vol.layer_name == kernel.layer_name:
                    vproc = proc
                else:
                    try:
                        vproc = self.virtual_process_from_physical(
                            self.context,
                            self.config["kernel"],
                            proc,
                        )
                    except exceptions.PagedInvalidAddressException:
                        vproc = None

                file_output = "Error outputting file"
                if vproc:
                    file_handle = pslist.PsList.process_dump(
                        self.context,
                        kernel.symbol_table_name,
                        pe_table_name,
                        vproc,
                        self.open,
                    )

                    if file_handle:
                        file_output = file_handle.preferred_filename

            if not self.config["physical"]:
                offset = proc.vol.offset
            else:
                (_, _, offset, _, _) = list(
                    memory.mapping(offset=proc.vol.offset, length=0)
                )[0]

            try:
                yield (
                    0,
                    (
                        proc.UniqueProcessId,
                        proc.InheritedFromUniqueProcessId,
                        proc.ImageFileName.cast(
                            "string",
                            max_length=proc.ImageFileName.vol.count,
                            errors="replace",
                        ),
                        format_hints.Hex(offset),
                        proc.ActiveThreads,
                        proc.get_handle_count(),
                        proc.get_session_id(),
                        proc.get_is_wow64(),
                        proc.get_create_time(),
                        proc.get_exit_time(),
                        file_output,
                    ),
                )
            except exceptions.InvalidAddressException:
                vollog.info(
                    f"Invalid process found at address: {proc.vol.offset:x}. Skipping"
                )
```

要点：

1. 与 `PsList` 类似，先创建 `pe` 符号表并检查内核层为 Intel 层；遍历 `scan_processes` 并使用 PID 过滤器。
2. `dump` 为真时：若 `proc.vol.layer_name == kernel.layer_name`，说明扫描对象已在虚拟层，直接作为 `vproc`；否则调用 `virtual_process_from_physical`，仅捕获 `PagedInvalidAddressException` 时把 `vproc` 置 `None`。随后对 `vproc` 调用 `pslist.PsList.process_dump` 生成文件；失败时保持 `"Error outputting file"`，成功则取 `preferred_filename`。静态观察：若 `virtual_process_from_physical` 抛出其它 `InvalidAddressException` 子类（如 `SwappedInvalidAddressException`），不会被此处的 `except` 捕获。
3. 偏移按 `physical` 配置取 `proc.vol.offset` 或 `memory.mapping(...)[0][2]`；随后与 `PsList` 相同的 11 列行数据，并捕获 `InvalidAddressException` 跳过无效进程。`generate_timeline` 同 `PsList`（L332-337）。

## 12. `PoolType` 与 `PoolConstraint`

原文件 `volatility3/framework/plugins/windows/poolscanner.py` L21-54：

```python
class PoolType(enum.IntFlag):
    """Class to maintain the different possible PoolTypes The values must be
    integer powers of 2."""

    PAGED = 1
    NONPAGED = 2
    FREE = 4


class PoolConstraint:
    """Class to maintain tag/size/index/type information about Pool header
    tags."""

    def __init__(
        self,
        tag: bytes,
        type_name: str,
        object_type: Optional[str] = None,
        page_type: Optional[PoolType] = None,
        size: Optional[Tuple[Optional[int], Optional[int]]] = None,
        index: Optional[Tuple[Optional[int], Optional[int]]] = None,
        alignment: Optional[int] = 1,
        skip_type_test: bool = False,
        additional_structures: Optional[List[str]] = None,
    ) -> None:
        self.tag = tag
        self.type_name = type_name
        self.object_type = object_type
        self.page_type = page_type
        self.size = size
        self.index = index
        self.alignment = alignment
        self.skip_type_test = skip_type_test
        self.additional_structures = additional_structures
```

要点：

1. `PoolType(enum.IntFlag)` 定义三种池类型位：`PAGED=1`、`NONPAGED=2`、`FREE=4`；注释强调值必须是 2 的整数次幂，以便按位组合（如 `NONPAGED | FREE`）并在扫描器中用 `&` 判断。
2. `PoolConstraint` 保存对池头与对象的要求：`tag`（池标签字节串，如 `b"Pro\xe3"`）、`type_name`（扫描命中后要实例化的对象类型名）、可选 `object_type`（用于对象类型校验）、可选 `page_type`（`PoolType` 组合）、可选 `size` 上下界二元组、可选 `index` 上下界二元组、`alignment`（默认 1）、`skip_type_test`（跳过对象类型校验）、`additional_structures`（附加结构列表，供特殊对象使用）。
3. 各字段在 `PoolHeaderScanner` 与 `generate_pool_scan_extended` 中被使用：`tag` 用于扫描匹配；`size`/`page_type`/`index` 在扫描器中按池头判断；`object_type` 在对象构造后校验对象类型（当 `skip_type_test` 为假）。

## 13. `PoolHeaderScanner`：在层数据分块中匹配池头

原文件 `volatility3/framework/plugins/windows/poolscanner.py` L57-127：

```python
class PoolHeaderScanner(interfaces.layers.ScannerInterface):
    _version = (1, 0, 0)

    def __init__(
        self,
        module: interfaces.context.ModuleInterface,
        constraint_lookup: Dict[bytes, PoolConstraint],
        alignment: int,
    ):
        super().__init__()
        self._module = module
        self._constraint_lookup = constraint_lookup
        self._alignment = alignment

        header_type = self._module.get_type("_POOL_HEADER")
        self._header_offset = header_type.relative_child_offset("PoolTag")
        self._subscanner = scanners.MultiStringScanner(
            [c for c in constraint_lookup.keys()]
        )

    def __call__(self, data: bytes, data_offset: int):
        for offset, pattern in self._subscanner(data, data_offset):
            header = self._module.object(
                object_type="_POOL_HEADER",
                offset=offset - self._header_offset,
                absolute=True,
            )

            constraint = self._constraint_lookup[pattern]
            try:
                # Size check
                if constraint.size is not None:
                    if constraint.size[0]:
                        if (self._alignment * header.BlockSize) < constraint.size[0]:
                            continue
                    if constraint.size[1]:
                        if (self._alignment * header.BlockSize) > constraint.size[1]:
                            continue

                # Type check
                if constraint.page_type is not None:
                    checks_pass = False

                    if (constraint.page_type & PoolType.FREE) and header.is_free_pool():
                        checks_pass = True
                    elif (
                        constraint.page_type & PoolType.NONPAGED
                    ) and header.is_nonpaged_pool():
                        checks_pass = True
                    elif (
                        constraint.page_type & PoolType.PAGED
                    ) and header.is_paged_pool():
                        checks_pass = True

                    if not checks_pass:
                        continue

                if constraint.index is not None:
                    if constraint.index[0]:
                        if header.PoolIndex < constraint.index[0]:
                            continue
                    if constraint.index[1]:
                        if header.PoolIndex > constraint.index[1]:
                            continue

            except exceptions.InvalidAddressException:
                # The tested object's header doesn't point to valid addresses, ignore it
                continue

            # We found one that passed!
            yield (constraint, header)
```

要点：

1. `PoolHeaderScanner` 继承 `ScannerInterface`，构造时取内核模块的 `_POOL_HEADER` 类型，计算 `PoolTag` 相对偏移 `_header_offset`；用所有约束的 tag 构造 `MultiStringScanner` 子扫描器（trie 合并匹配一个块内的多个标签，见注释 03）。
2. `__call__(data, data_offset)` 对子扫描器产生的每个 `(offset, pattern)`，以 `offset - _header_offset` 为偏移在模块层构造 `_POOL_HEADER`（`absolute=True`）。约束查找按 `pattern` 取对应 `PoolConstraint`。
3. 校验：若 `constraint.size` 非空，`size[0]` 非零时要求 `alignment * header.BlockSize >= size[0]`，`size[1]` 非零时要求 `<= size[1]`；`page_type` 非空时分别检查 `FREE`/`NONPAGED`/`PAGED` 任一位匹配且对应 `header.is_free_pool()`/`is_nonpaged_pool()`/`is_paged_pool()` 为真，否则跳过；`index` 非空时检查上下界。`InvalidAddressException` 被捕获并继续。
4. 所有检查通过的产出 `(constraint, header)`。注意 `BlockSize` 乘以 `alignment` 才是字节大小；`size` 的上下界为 0 或 None 时不检查该边界。大页/跨块情形由上层扫描分块与池头解析处理。

## 14. `generate_pool_scan_extended`：支持内核外对象的扩展扫描

原文件 `volatility3/framework/plugins/windows/poolscanner.py` L372-471：

```python
    def generate_pool_scan_extended(
        cls,
        context: interfaces.context.ContextInterface,
        kernel_module_name: str,
        object_symbol_table_name: str,
        constraints: List[PoolConstraint],
    ) -> Generator[
        Tuple[
            PoolConstraint,
            interfaces.objects.ObjectInterface,
            interfaces.objects.ObjectInterface,
        ],
        None,
        None,
    ]:
        """
        The extended version of `generate_pool_scan` to support pool scanning for objects outside of the kernel (ntoskrnl).
        This requires the symbol table of the object being scanned for.

        Args:
            context: The context to retrieve required elements (layers, symbol tables) from
            kernel_module_name: The name of the module for the kernel
            object_symbol_table_name: The name of the symbol table for the object being scanned for
            constraints: List of pool constraints used to limit the scan results
        Returns:
            Iterable of tuples, containing the constraint that matched, the object from memory, the object header used to determine the object
        """

        kernel = context.modules[kernel_module_name]

        # get the object type map
        type_map = handles.Handles.get_type_map(
            context=context, kernel_module_name=kernel_module_name
        )

        cookie = handles.Handles.find_cookie(
            context=context, kernel_module_name=kernel_module_name
        )

        is_windows_10 = versions.is_windows_10(context, kernel.symbol_table_name)
        is_windows_8_or_later = versions.is_windows_8_or_later(
            context, kernel.symbol_table_name
        )

        # start off with the primary virtual layer
        scan_layer = kernel.layer_name

        # switch to a non-virtual layer if necessary
        if not is_windows_10:
            scan_layer = context.layers[scan_layer].config["memory_layer"]

        if symbols.symbol_table_is_64bit(
            context=context, symbol_table_name=kernel.symbol_table_name
        ):
            alignment = 0x10
        else:
            alignment = 8

        # scan in the main kernel layer for the object(s)
        for constraint, header in cls.pool_scan(
            context,
            kernel_module_name,
            scan_layer,
            object_symbol_table_name,
            constraints,
            alignment=alignment,
        ):
            mem_objects = header.get_object(
                constraint=constraint,
                use_top_down=is_windows_8_or_later,
                native_layer_name=kernel.layer_name,
                kernel_symbol_table=kernel.symbol_table_name,
            )

            for mem_object in mem_objects:
                if mem_object is None:
                    vollog.log(
                        constants.LOGLEVEL_VVV,
                        f"Cannot create an instance of {constraint.type_name}",
                    )

                    continue

                if constraint.object_type is not None and not constraint.skip_type_test:
                    try:
                        if (
                            mem_object.get_object_header().get_object_type(
                                type_map, cookie
                            )
                            != constraint.object_type
                        ):
                            continue
                    except exceptions.InvalidAddressException:
                        vollog.log(
                            constants.LOGLEVEL_VVV,
                            f"Cannot test instance type check for {constraint.type_name}",
                        )
                        continue

                yield constraint, mem_object, header
```

要点：

1. 该版本支持扫描内核（ntoskrnl）之外模块的对象，额外接受 `object_symbol_table_name`。先调用 `handles.Handles.get_type_map` 获取对象类型映射，再用 `handles.Handles.find_cookie` 取得进程 cookie（两者实现未节选，用于对象头类型校验时的解码）；判断 `versions.is_windows_10` 与 `is_windows_8_or_later`。
2. 扫描层选择：默认内核虚拟层 `kernel.layer_name`；非 Windows 10 时改用该层配置中的 `memory_layer`（物理或更底层），这是因为旧版本 `_POOL_HEADER` 位于物理层而 Win10 起对象可能在虚拟层。64 位符号表时 `alignment=0x10`，否则 `alignment=8`（与池头大小配合换算块大小）。
3. 调用 `cls.pool_scan(context, kernel_module_name, scan_layer, object_symbol_table_name, constraints, alignment=alignment)` 逐 `(constraint, header)`；`header.get_object(constraint=..., use_top_down=is_windows_8_or_later, native_layer_name=kernel.layer_name, kernel_symbol_table=kernel.symbol_table_name)` 可能返回多个对象（例如顶部向下/底部向上定位池头），逐个处理 `None` 时记录日志跳过。
4. 若约束指定 `object_type` 且未 `skip_type_test`，用 `mem_object.get_object_header().get_object_type(type_map, cookie)` 与 `constraint.object_type` 比较，不等则跳过；读取对象头抛 `InvalidAddressException` 也记录日志跳过。通过后 yield `(constraint, mem_object, header)`。

## 15. `generate_pool_scan`：内核对象的兼容包装

原文件 `volatility3/framework/plugins/windows/poolscanner.py` L473-505：

```python
    @classmethod
    def generate_pool_scan(
        cls,
        context: interfaces.context.ContextInterface,
        kernel_module_name: str,
        constraints: List[PoolConstraint],
    ) -> Generator[
        Tuple[
            PoolConstraint,
            interfaces.objects.ObjectInterface,
            interfaces.objects.ObjectInterface,
        ],
        None,
        None,
    ]:
        """
        The original version of `generate_pool_scan` which is sufficient for objects in the kernel (ntoskrnl),

        Args:
            context: The context to retrieve required elements (layers, symbol tables) from
            kernel_module_name: The name of the module for the kernel
            constraints: List of pool constraints used to limit the scan results

        Returns:
            Iterable of tuples, containing the constraint that matched, the object from memory, the object header used to determine the object
        """

        kernel = context.modules[kernel_module_name]

        # repeat the symbol table to match the original `generate_pool_scan` behaviour
        yield from cls.generate_pool_scan_extended(
            context, kernel_module_name, kernel.symbol_table_name, constraints
        )
```

要点：

1. 原版签名只接受内核模块名，文档说明足以扫描内核（ntoskrnl）中的对象。
2. 实现只是把 `kernel.symbol_table_name` 作为对象符号表传给 `generate_pool_scan_extended`，以“重申匹配原版行为”。因此两者共享扫描逻辑、层选择、对齐与类型检查；区别仅在调用者可显式为内核外对象指定符号表。
3. `pool_scan` 等进一步实现未在本页节选；`builtin_constraints` 位于 L340 左右（未节选），本页只据 `psscan` 的调用观察其接口。

## 16. `CmdLine.get_cmdline`：从 PEB 读取命令行

原文件 `volatility3/framework/plugins/windows/cmdline.py` L41-66：

```python
    @classmethod
    def get_cmdline(
        cls, context: interfaces.context.ContextInterface, kernel_table_name: str, proc
    ) -> Optional[str]:
        """Extracts the cmdline from PEB

        Args:
            context: the context to operate upon
            kernel_table_name: the name for the symbol table containing the kernel's symbols
            proc: the process object

        Returns:
            A string with the command line
        """

        proc_layer_name = proc.add_process_layer()
        if not proc_layer_name:
            return None

        peb = context.object(
            kernel_table_name + constants.BANG + "_PEB",
            layer_name=proc_layer_name,
            offset=proc.Peb,
        )

        return peb.ProcessParameters.CommandLine.get_string()
```

要点：

1. `get_cmdline(context, kernel_table_name, proc)` 先调用 `proc.add_process_layer()` 为进程创建进程虚拟层；若返回假值（无法创建），返回 `None`。
2. 在进程层上、以 `proc.Peb` 为偏移构造内核符号表的 `_PEB` 对象；随后读取 `peb.ProcessParameters.CommandLine.get_string()` 并返回。`ProcessParameters` 与 `CommandLine` 是 `_RTL_USER_PROCESS_PARAMETERS` 与 `_UNICODE_STRING` 类型的扩展/结构体成员；`get_string()` 读取 `UNICODE_STRING` 的 `Buffer` 与长度并解码为字符串（具体实现未节选）。
3. 该路径依赖 PEB、ProcessParameters 与字符串缓冲都可读；不可读时抛 `InvalidAddressException` 子类，由调用方捕获并降级为 `UnreadableValue`。若 `add_process_layer` 返回 `None`，本函数不抛异常而返回 `None`，调用方同样按不可读处理。

## 17. `CmdLine._generator`：异常分类与降级输出

原文件 `volatility3/framework/plugins/windows/cmdline.py` L68-100：

```python
    def _generator(self, procs):
        kernel = self.context.modules[self.config["kernel"]]

        for proc in procs:
            process_name = utility.array_to_string(proc.ImageFileName)
            proc_id = "Unknown"
            result_text = None

            try:
                proc_id = proc.UniqueProcessId
                result_text = self.get_cmdline(
                    self.context, kernel.symbol_table_name, proc
                )

            except exceptions.SwappedInvalidAddressException as exp:
                vollog.debug(
                    f"Required memory at {exp.invalid_address:#x} is inaccessible (swapped)"
                )

            except exceptions.PagedInvalidAddressException as exp:
                vollog.debug(
                    f"Required memory at {exp.invalid_address:#x} is not valid (process exited?)"
                )

            except exceptions.InvalidAddressException as exp:
                vollog.debug(
                    f"Process {proc_id}: Required memory at {exp.invalid_address:#x} is not valid (incomplete layer {exp.layer_name}?)"
                )

            if not result_text:
                result_text = renderers.UnreadableValue()

            yield (0, (proc.UniqueProcessId, process_name, result_text))
```

要点：

1. 对传入的每个进程先取 `process_name = utility.array_to_string(proc.ImageFileName)`，`proc_id` 初始 `"Unknown"`、`result_text` 初始 `None`；在 `try` 中读取 `UniqueProcessId` 并调用 `get_cmdline`。
2. 分别捕获三种异常并记录调试日志：`SwappedInvalidAddressException`（所需内存已交换/不可访问）、`PagedInvalidAddressException`（地址无效，注释提示进程可能已退出）、通用 `InvalidAddressException`（提示所在层可能不完整）。日志包含 `exp.invalid_address` 与异常信息。
3. 若最终 `result_text` 为空（`None` 或空串），替换为 `renderers.UnreadableValue()`。每行输出 `(0, (proc.UniqueProcessId, process_name, result_text))`——注意这里第三列使用的是 `proc.UniqueProcessId` 而不是 `proc_id`，即使前面读取失败也会尝试读取该属性（若该属性本身不可读会在生成阶段抛异常）。

## 18. `CmdLine.run`：过滤与三列输出

原文件 `volatility3/framework/plugins/windows/cmdline.py` L102-114：

```python
    def run(self):
        filter_func = pslist.PsList.create_pid_filter(self.config.get("pid", None))

        return renderers.TreeGrid(
            [("PID", int), ("Process", str), ("Args", str)],
            self._generator(
                pslist.PsList.list_processes(
                    context=self.context,
                    kernel_module_name=self.config["kernel"],
                    filter_func=filter_func,
                )
            ),
        )
```

要点：

1. 用 `PsList.create_pid_filter(self.config.get("pid", None))` 生成 PID 过滤函数（与 `PsList` 共享语义）。
2. `TreeGrid` 三列：`PID`（int）、`Process`（str）、`Args`（str）。生成器接收 `PsList.list_processes` 的迭代结果，因此枚举来源是 `PsActiveProcessHead` 链表而非池扫描。
3. 若需要对已退出/未链入进程读取命令行，需改用其它插件或组合 `psscan`；本插件本身只遍历链表。该页未节选需求定义，按三列与过滤参数推断它同样依赖 `kernel` 模块与可选 `pid`。

## 19. `NetScan.create_netscan_constraints`：网络对象池约束

原文件 `volatility3/framework/plugins/windows/netscan.py` L58-119：

```python
    @classmethod
    def create_netscan_constraints(
        cls, context: interfaces.context.ContextInterface, symbol_table: str
    ) -> List[poolscanner.PoolConstraint]:
        """Creates a list of Pool Tag Constraints for network objects.

        Args:
            context: The context to retrieve required elements (layers, symbol tables) from
            symbol_table: The name of an existing symbol table containing the symbols / types

        Returns:
            The list containing the built constraints.
        """

        tcpl_size = context.symbol_space.get_type(
            symbol_table + constants.BANG + "_TCP_LISTENER"
        ).size
        tcpe_size = context.symbol_space.get_type(
            symbol_table + constants.BANG + "_TCP_ENDPOINT"
        ).size
        udpa_size = context.symbol_space.get_type(
            symbol_table + constants.BANG + "_UDP_ENDPOINT"
        ).size

        # ~ vollog.debug("Using pool size constraints: TcpL {}, TcpE {}, UdpA {}".format(tcpl_size, tcpe_size, udpa_size))

        constraints = [
            # TCP listener
            poolscanner.PoolConstraint(
                b"TcpL",
                type_name=symbol_table + constants.BANG + "_TCP_LISTENER",
                size=(tcpl_size, None),
                page_type=poolscanner.PoolType.NONPAGED | poolscanner.PoolType.FREE,
            ),
            # TCP Endpoint
            poolscanner.PoolConstraint(
                b"TcpE",
                type_name=symbol_table + constants.BANG + "_TCP_ENDPOINT",
                size=(tcpe_size, None),
                page_type=poolscanner.PoolType.NONPAGED | poolscanner.PoolType.FREE,
            ),
            # UDP Endpoint
            poolscanner.PoolConstraint(
                b"UdpA",
                type_name=symbol_table + constants.BANG + "_UDP_ENDPOINT",
                size=(udpa_size, None),
                page_type=poolscanner.PoolType.NONPAGED | poolscanner.PoolType.FREE,
            ),
        ]

        if symbol_table.startswith("netscan-win10-20348"):
            vollog.debug("Adding additional pool constraint for `TTcb` tags")
            constraints.append(
                poolscanner.PoolConstraint(
                    b"TTcb",
                    type_name=symbol_table + constants.BANG + "_TCP_ENDPOINT",
                    size=(tcpe_size, None),
                    page_type=poolscanner.PoolType.NONPAGED | poolscanner.PoolType.FREE,
                )
            )

        return constraints
```

要点：

1. 先按符号表取 `_TCP_LISTENER`、`_TCP_ENDPOINT`、`_UDP_ENDPOINT` 的类型大小 `tcpl_size`/`tcpe_size`/`udpa_size`。
2. 为三个池标签建立约束：`b"TcpL"` → `_TCP_LISTENER`、`b"TcpE"` → `_TCP_ENDPOINT`、`b"UdpA"` → `_UDP_ENDPOINT`；每个约束的 `size=(类型大小, None)` 只限制下界，`page_type=NONPAGED | FREE` 允许非分页与已释放池。类型名均加符号表前缀与 `!`。
3. 若符号表名以 `netscan-win10-20348` 开头（特定 Windows 10 20348 符号表），额外增加 `b"TTcb"` 的 `_TCP_ENDPOINT` 约束（同大小下界与页类型），并记录调试日志。是否添加取决于符号表名前缀而非运行时 OS 版本直接判断，说明扫描约束与符号表变体绑定。
4. 返回约束列表。静态观察：UDP 对象的实际池标签可能随系统版本不同，本函数只列 `UdpA`；若某版本使用不同标签会漏检，需看符号表变体或额外约束。

## 20. `NetScan.scan` 与 `_generator`：UDP/TCP 端点输出

原文件 `volatility3/framework/plugins/windows/netscan.py` L361-456：

```python
    @classmethod
    def scan(
        cls,
        context: interfaces.context.ContextInterface,
        kernel_module_name: str,
        netscan_symbol_table: str,
    ) -> Iterable[interfaces.objects.ObjectInterface]:
        """Scans for network objects using the poolscanner module and constraints.

        Args:
            context: The context to retrieve required elements (layers, symbol tables) from
            kernel_module_name: The name of the module for the kernel
            netscan_symbol_table: The name of the table containing the network object symbols (_TCP_LISTENER etc.)

        Returns:
            A list of network objects found by scanning the `layer_name` layer for network pool signatures
        """

        constraints = cls.create_netscan_constraints(context, netscan_symbol_table)

        for result in poolscanner.PoolScanner.generate_pool_scan(
            context, kernel_module_name, constraints
        ):
            _constraint, mem_object, _header = result
            yield mem_object

    def _generator(self, show_corrupt_results: Optional[bool] = None):
        """Generates the network objects for use in rendering."""

        netscan_symbol_table = self.create_netscan_symbol_table(
            self.context, self.config["kernel"], self.config_path
        )

        for netw_obj in self.scan(
            self.context,
            self.config["kernel"],
            netscan_symbol_table,
        ):
            vollog.debug(
                f"Found netw obj @ 0x{netw_obj.vol.offset:2x} of assumed type {type(netw_obj)}"
            )
            # objects passed pool header constraints. check for additional constraints if strict flag is set.
            if not show_corrupt_results and not netw_obj.is_valid():
                continue

            if isinstance(netw_obj, network._UDP_ENDPOINT):
                vollog.debug(f"Found UDP_ENDPOINT @ 0x{netw_obj.vol.offset:2x}")

                # For UdpA, the state is always blank and the remote end is asterisks
                for ver, laddr, _ in netw_obj.dual_stack_sockets():
                    yield (
                        0,
                        (
                            format_hints.Hex(netw_obj.vol.offset),
                            "UDP" + ver,
                            laddr,
                            netw_obj.Port,
                            "*",
                            0,
                            "",
                            netw_obj.get_owner_pid() or renderers.UnreadableValue(),
                            netw_obj.get_owner_procname()
                            or renderers.UnreadableValue(),
                            netw_obj.get_create_time() or renderers.UnreadableValue(),
                        ),
                    )

            elif isinstance(netw_obj, network._TCP_ENDPOINT):
                vollog.debug(f"Found _TCP_ENDPOINT @ 0x{netw_obj.vol.offset:2x}")
                if netw_obj.get_address_family() == network.AF_INET:
                    proto = "TCPv4"
                elif netw_obj.get_address_family() == network.AF_INET6:
                    proto = "TCPv6"
                else:
                    proto = "TCPv?"

                try:
                    state = netw_obj.State.description
                except ValueError:
                    state = renderers.UnreadableValue()

                yield (
                    0,
                    (
                        format_hints.Hex(netw_obj.vol.offset),
                        proto,
                        netw_obj.get_local_address() or renderers.UnreadableValue(),
                        netw_obj.LocalPort,
                        netw_obj.get_remote_address() or renderers.UnreadableValue(),
                        netw_obj.RemotePort,
                        state,
                        netw_obj.get_owner_pid() or renderers.UnreadableValue(),
                        netw_obj.get_owner_procname() or renderers.UnreadableValue(),
                        netw_obj.get_create_time() or renderers.UnreadableValue(),
                    ),
                )
```

要点：

1. `scan(context, kernel_module_name, netscan_symbol_table)` 生成上述约束并调用 `PoolScanner.generate_pool_scan`，产出 `mem_object`（忽略约束与池头）。`netscan_symbol_table` 由上层的 `create_netscan_symbol_table` 根据系统版本创建（L122 起未节选）。
2. `_generator(show_corrupt_results=None)` 先创建/获得网络符号表再逐对象处理；默认若 `not show_corrupt_results and not netw_obj.is_valid()` 则跳过（`show_corrupt_results` 为真时保留可能损坏的对象）。每个对象按 `vol.offset` 记录调试日志。
3. 对 `_UDP_ENDPOINT`：调用 `dual_stack_sockets()`（未节选）遍历 `(ver, laddr, _)`，每项输出 `(0, (Hex(offset), "UDP"+ver, laddr, Port, "*", 0, "", owner_pid or UnreadableValue, owner_procname or UnreadableValue, create_time or UnreadableValue))`——UDP 无远端与状态，证书/创建时间不可读时用占位值。
4. 对 `_TCP_ENDPOINT`：按 `get_address_family()` 是否为 `AF_INET`/`AF_INET6` 选 `TCPv4`/`TCPv6`（否则 `TCPv?`）；`State.description` 在 `ValueError` 时替换为 `UnreadableValue`；输出 10 列：偏移、协议、本地地址、本地端口、远端地址、远端端口、状态、所属 PID、进程名、创建时间。注释提示 `_TCP_LISTENER` 的 `isinstance` 分支放在最后（L459 起，未在本节选范围），因为其它对象继承自它；该分支会说明监听状态恒为 listening、远端端口为 0。

## 21. `malfind.list_injection_sites`：筛选可疑 VAD

原文件 `volatility3/framework/plugins/windows/malware/malfind.py` L150-191：

```python
                # non-writable memory regions having been injected
                # using elevated WriteProcessMemory().
                """
                if "EXECUTE" in protection_string:
                    for page in range(
                        vad.get_start(), vad.get_end(), proc_layer.page_size
                    ):
                        try:
                            # If we have a dirty page in a non-writable "EXECUTE" region, it is suspicious.
                            if proc_layer.is_dirty(page):
                                dirty_page = page
                                break
                        except exceptions.InvalidAddressException:
                            # Abort as it is likely that other addresses in the same range will also fail.
                            break
                    if dirty_page is None:
                        continue
                else:
                    continue

            if (vad.get_private_memory() == 1 and vad.get_tag() == "VadS") or (
                vad.get_private_memory() == 0
                and protection_string != "PAGE_EXECUTE_WRITECOPY"
            ):
                if cls.is_vad_empty(proc_layer, vad):
                    continue

                if dirty_page is not None:
                    # Useful information to investigate the page content with volshell afterwards.
                    vollog.debug(
                        f"[proc_id {proc_id}] Found suspicious DIRTY + {protection_string} page at {hex(dirty_page)}",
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

要点：

1. 该节选从 `list_injection_sites` 的中段开始（前面是遍历进程 VAD 与计算保护字符串）。`write_exec = "EXECUTE" in protection_string and "WRITE" in protection_string` 判断是否为可写且可执行保护。
2. 若不是写+执行：仅当保护串含 `EXECUTE`（如 `PAGE_EXECUTE_READ`）时，按 `proc_layer.page_size` 逐页检查 `proc_layer.is_dirty(page)`，找到第一个脏页则记下；若无脏页（`dirty_page is None`）跳过该 VAD。若保护串连 `EXECUTE` 都不含则直接跳过。也就是说非可写的可执行区域只有在页表脏位表明被写入过时才被视为可疑（注释解释这是检测用提升权限的 `WriteProcessMemory()` 写入只读执行页）。`InvalidAddressException` 时中止该 VAD 的脏页扫描。
3. 随后附加条件：`(私有内存 == 1 且 tag == "VadS")` 或 `(私有内存 == 0 且 protection_string != "PAGE_EXECUTE_WRITECOPY")`。满足后若 `is_vad_empty(proc_layer, vad)` 为真则跳过（空区域无内容）。若之前有 `dirty_page` 则写调试日志提示该页。
4. 取 VAD 起始地址 `start`，构造长度为 64 的 `renderers.LayerData`（`no_surrounding=True`，只读该 64 字节，不做前后扩展），yield `(vad, data)`。因此输出中的 Hexdump 与反汇编都基于这 64 字节样本；更大的注入体需配合 VAD 起始与长度列另行查看/转储。

## 22. `malfind._generator`：Notes、反汇编与 VAD 转储

原文件 `volatility3/framework/plugins/windows/malware/malfind.py` L193-269：

```python
    def _generator(self, procs):
        # Determine if we're on a 32 or 64 bit kernel
        kernel = self.context.modules[self.config["kernel"]]

        # Set refined criteria to know when to add to "Notes" column
        refined_criteria = {
            b"MZ": "MZ header",
            b"\x55\x8b": "PE header",
            b"\x55\x48": "Function prologue",
            b"\x55\x89": "Function prologue",
        }

        is_32bit_arch = not symbols.symbol_table_is_64bit(
            context=self.context, symbol_table_name=kernel.symbol_table_name
        )

        for proc in procs:
            # By default, "Notes" column will be set to N/A
            process_name = utility.array_to_string(proc.ImageFileName)

            for vad, data_object in self.list_injection_sites(
                self.context, kernel.layer_name, kernel.symbol_table_name, proc
            ):
                notes = renderers.NotApplicableValue()
                # Check for unique headers and update "Notes" column if criteria is met
                data = data_object.context.layers[data_object.layer_name].read(
                    data_object.offset, data_object.length, True
                )
                if data[:2] in refined_criteria:
                    notes = refined_criteria[data[:2]]

                # If we're on a 64 bit kernel, we may still need 32 bit disasm due to wow64
                if is_32bit_arch or proc.get_is_wow64():
                    architecture = "intel"
                else:
                    architecture = "intel64"

                disasm = renderers.Disassembly(data, vad.get_start(), architecture)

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

                yield (
                    0,
                    (
                        proc.UniqueProcessId,
                        process_name,
                        format_hints.Hex(vad.get_start()),
                        format_hints.Hex(vad.get_end()),
                        vad.get_tag(),
                        vad.get_protection(
                            vadinfo.VadInfo.protect_values(
                                self.context,
                                kernel.layer_name,
                                kernel.symbol_table_name,
                            ),
                            vadinfo.winnt_protections,
                        ),
                        vad.get_commit_charge(),
                        vad.get_private_memory(),
                        file_output,
                        notes,
                        data_object,
                        disasm,
                    ),
                )
```

要点：

1. `refined_criteria` 定义常见前缀到 Notes 的映射：`b"MZ"` → `"MZ header"`，`b"\x55\x8b"` → `"PE header"`，`b"\x55\x48"`/`b"\x55\x89"` → `"Function prologue"`。通过 `symbols.symbol_table_is_64bit` 判断是否 32 位内核。
2. 对 `list_injection_sites` 的结果，读取 LayerData 指向的 64 字节（`context.layers[data_object.layer_name].read(data_object.offset, data_object.length, True)`，第三个参数表示缓存）；若前两字节在 `refined_criteria` 中则 Notes 设为对应文本，否则保持 `NotApplicableValue`。
3. 反汇编架构选择：若内核 32 位或进程 `get_is_wow64()` 为真，用 `"intel"`（32 位），否则 `"intel64"`——因为 64 位内核上的 WOW64 进程仍有 32 位代码。`renderers.Disassembly(data, vad.get_start(), architecture)` 以 VAD 起始为虚拟地址反汇编。
4. `dump` 为真时调用 `vadinfo.VadInfo.vad_dump(context, proc, vad, self.open)` 并关闭句柄取文件名；`InvalidAddressException` 与 `OverflowError` 被捕获并记录调试日志，文件名保持 `"Error outputting to file"`。
5. 每行 12 列：PID、进程名、Start VPN/End VPN（`Hex`）、Tag、Protection（用 `vadinfo.VadInfo.protect_values` 与 `winnt_protections` 映射把保护位转成名称）、CommitCharge、PrivateMemory、文件输出、Notes、Hexdump（`LayerData`）、Disasm（`Disassembly`）。

## 23. `malfind.run`：列与进程来源

原文件 `volatility3/framework/plugins/windows/malware/malfind.py` L271-296：

```python
    def run(self):
        filter_func = pslist.PsList.create_pid_filter(self.config.get("pid", None))

        return renderers.TreeGrid(
            [
                ("PID", int),
                ("Process", str),
                ("Start VPN", format_hints.Hex),
                ("End VPN", format_hints.Hex),
                ("Tag", str),
                ("Protection", str),
                ("CommitCharge", int),
                ("PrivateMemory", int),
                ("File output", str),
                ("Notes", str),
                ("Hexdump", renderers.LayerData),
                ("Disasm", renderers.Disassembly),
            ],
            self._generator(
                pslist.PsList.list_processes(
                    context=self.context,
                    kernel_module_name=self.config["kernel"],
                    filter_func=filter_func,
                )
            ),
        )
```

要点：

1. 进程来源是 `PsList.list_processes` 加 PID 过滤，即只检查 `PsActiveProcessHead` 链表中当前可见的进程；已退出进程或未链入的进程（可由 `psscan` 找到）不在此列。
2. 列类型中 `Hexdump` 用 `renderers.LayerData`、`Disasm` 用 `renderers.Disassembly`，这两个类型在文本/JSON 渲染器中有专门处理（JSON 渲染器在注释 04 中已节选）。列数与生成器元组一致。
3. 静态观察：`malfind` 的候选条件（保护+脏页/私有/非写拷贝、非空）是启发式，不能单独证明注入；`Notes` 只根据前两字节分类，误报/漏报均可能，需要结合线程、句柄、网络等其它插件证据。

## 24. `registry/hivelist.HiveGenerator`：沿 HiveList 单向遍历

原文件 `volatility3/framework/plugins/windows/registry/hivelist.py` L16-38：

```python
class HiveGenerator:
    """Walks the registry HiveList linked list in a given direction and stores an invalid offset
    if it's unable to fully walk the list"""

    _required_framework_version = (2, 0, 0)

    def __init__(self, cmhive, forward=True):
        self._cmhive = cmhive
        self._forward = forward
        self._invalid = None

    def __iter__(self):
        for hive in self._cmhive.HiveList.to_list(
            self._cmhive.vol.type_name, "HiveList", forward=self._forward
        ):
            if not hive.is_valid():
                self._invalid = hive.vol.offset
                return None
            yield hive

    @property
    def invalid(self) -> Optional[int]:
        return self._invalid
```

要点：

1. `HiveGenerator(cmhive, forward=True)` 保存起始 `_CMHIVE`、方向 `_forward` 和 `_invalid=None`。
2. `__iter__` 对 `self._cmhive.HiveList.to_list(self._cmhive.vol.type_name, "HiveList", forward=self._forward)` 逐个产出 `hive`：遇到 `not hive.is_valid()` 时记录其 `vol.offset` 到 `_invalid` 并 `return None`（终止迭代），否则 yield。因此迭代在第一个无效节点处停止，调用者读取 `invalid` 可知道断点位置。
3. `invalid` 属性返回断点偏移（或 `None`）。该设计使上层能把正向与反向遍历的断点比较，判断链表中有多少损坏节点。

## 25. `HiveList`：正向失败后的反向遍历与扫描回退

原文件 `volatility3/framework/plugins/windows/registry/hivelist.py` L250-323：

```python
                filter_string is None
                or filter_string.lower() in str(hive.get_name() or "").lower()
            ):
                if context.layers[layer_name].is_valid(hive.vol.offset):
                    yield hive

        forward_invalid = hg.invalid
        if forward_invalid:
            vollog.debug(
                f"Hivelist failed traversing the list forwards at {hex(forward_invalid)}, traversing backwards"
            )
            hg = HiveGenerator(cmhive, forward=False)
            for hive in hg:
                if hive.vol.offset in seen:
                    vollog.debug(
                        f"Hivelist found an already seen offset {hex(hive.vol.offset)} while "
                        "traversing backwards, list walking met in the middle"
                    )
                    break
                seen.add(hive.vol.offset)
                if (
                    filter_string is None
                    or filter_string.lower() in str(hive.get_name() or "").lower()
                ):
                    if context.layers[layer_name].is_valid(hive.vol.offset):
                        yield hive

            backward_invalid = hg.invalid

            if backward_invalid and forward_invalid != backward_invalid:
                # walking forward and backward did not stop at the same offset. they should if:
                #  1) there are no invalid hives, walking forwards would reach the end and backwards is not necessary
                #  2) there is one invalid hive, walking backwards would stop at the same place as forwards
                # therefore, there must be more 2 or more invalid hives, so the middle of the list is not reachable
                # by walking the list, so revert to scanning, and walk the list forwards and backwards from each
                # found hive
                vollog.debug(
                    f"Hivelist failed traversing backwards at {hex(backward_invalid)}, a different "
                    "location from forwards, revert to scanning"
                )
                for hive in hivescan.HiveScan.scan_hives(context, ntkrnlmp.name):
                    try:
                        if hive.HiveList.Flink:
                            start_hive_offset = hive.HiveList.Flink - reloff

                            ## Now instantiate the first hive in virtual address space as normal
                            start_hive = ntkrnlmp.object(
                                object_type="_CMHIVE",
                                offset=start_hive_offset,
                                absolute=True,
                            )
                            for forward in (True, False):
                                for linked_hive in start_hive.HiveList.to_list(
                                    hive.vol.type_name, "HiveList", forward
                                ):
                                    if (
                                        not linked_hive.is_valid()
                                        or linked_hive.vol.offset in seen
                                    ):
                                        continue
                                    seen.add(linked_hive.vol.offset)
                                    if (
                                        filter_string is None
                                        or filter_string.lower()
                                        in str(linked_hive.get_name() or "").lower()
                                    ):
                                        if context.layers[layer_name].is_valid(
                                            linked_hive.vol.offset
                                        ):
                                            yield linked_hive
                    except exceptions.InvalidAddressException:
                        vollog.debug(
                            f"InvalidAddressException when traversing hive {hex(hive.vol.offset)} found from scan, skipping"
                        )
```

要点：

1. 本节选从生成器循环中部开始（前面的初始化与正向循环前半未节选）：在正向遍历中，若 `filter_string` 为空或包含于 `str(hive.get_name() or "")`（忽略大小写），且层 `is_valid(hive.vol.offset)`，则 yield 该 hive；偏移集合 `seen` 用于去重并在遇到已见节点时 `break`。
2. 正向遍历结束后检查 `hg.invalid`；若存在断点，则新建 `HiveGenerator(cmhive, forward=False)` 反向遍历，遇到 `seen` 中已有偏移记录日志并停止（说明正反向在中间相遇），否则加入 `seen` 并按相同过滤/有效性输出。反向结束后的 `hg.invalid` 记为 `backward_invalid`。
3. 若 `backward_invalid` 存在且与 `forward_invalid` 不同，注释解释：无无效节点时正向应走完无需反向；只有一个无效节点时正反向应停在同处；两者不同说明有 2 个及以上无效节点，中间段无法通过链表走到。此时改用 `hivescan.HiveScan.scan_hives(context, ntkrnlmp.name)` 扫描发现的 hive，从每个发现对象的 `HiveList.Flink - reloff` 定位链表成员，构造 `_CMHIVE` 起点的正向/反向 `to_list`，对未见过且有效、匹配过滤的 hive 输出；`InvalidAddressException` 被捕获并跳过。
4. 静态观察：`scan_hives` 回退只从扫描发现 hive 的 Flink 方向起点展开两向，如果扫描遗漏了断点两侧的全部起点可能仍不完整；过滤字符串同时用于链表遍历与扫描回退，`seen` 去重跨所有阶段共享。

## 26. Linux `PsList`：`TaskFields` 数据结构

原文件 `volatility3/framework/plugins/linux/pslist.py` L19-30：

```python
@dataclasses.dataclass
class TaskFields:
    offset: int
    user_pid: int
    user_tid: int
    user_ppid: int
    name: str
    uid: Optional[int]
    gid: Optional[int]
    euid: Optional[int]
    egid: Optional[int]
    creation_time: Optional[datetime.datetime]
```

要点：

1. `TaskFields` 是 `@dataclasses.dataclass`，字段包括 `offset`（任务对象虚拟偏移）、`user_pid`（tgid，线程组 ID/进程 ID）、`user_tid`（pid，任务/线程 ID）、`user_ppid`（父进程 ID）、`name`（comm 字符串）、`uid`/`gid`/`euid`/`egid`（可为 `None`，凭据不可读时）以及 `creation_time`（可为 `None`）。
2. 该数据类把“从任务对象读取字段”和“渲染输出”解耦，`get_task_fields` 返回它，`generate_timeline` 与插件输出共用；字段的可空性反映内存镜像中常见的不完整/已退出任务。
3. Linux 的 `PsList` 同时依赖 `elfs`（版本 `(2, 0, 0)`）用于可选的 ELF 提取，及 `timeliner` 接口。

## 27. Linux `get_task_fields`：字段提取与凭据/时间容错

原文件 `volatility3/framework/plugins/linux/pslist.py` L104-143：

```python
    @classmethod
    def get_task_fields(
        cls, task: interfaces.objects.ObjectInterface, decorate_comm: bool = False
    ) -> TaskFields:
        """Extract the fields needed for the final output

        Args:
            task: A task object from where to get the fields.
            decorate_comm: If True, it decorates the comm string of user threads in curly brackets,
                           and of Kernel threads in square brackets.
                           Defaults to False.
        Returns:
            A TaskFields object with the fields to show in the plugin output.
        """
        name = utility.array_to_string(task.comm)
        if decorate_comm:
            if task.is_kernel_thread:
                name = f"[{name}]"
            elif task.is_user_thread:
                name = f"{{{name}}}"

        # This function may be called with a partially initialized/uninitialized task.
        # Ensure it always returns a valid TaskFields object, ready for use in a plugin.
        valid_cred = task.cred and task.cred.is_readable()
        creation_time = None
        with contextlib.suppress(Exception):
            creation_time = task.get_create_time()

        return TaskFields(
            offset=task.vol.offset,
            user_pid=task.tgid,
            user_tid=task.pid,
            user_ppid=task.get_parent_pid(),
            name=name,
            uid=task.cred.uid if valid_cred else None,
            gid=task.cred.gid if valid_cred else None,
            euid=task.cred.euid if valid_cred else None,
            egid=task.cred.egid if valid_cred else None,
            creation_time=creation_time,
        )
```

要点：

1. `name = utility.array_to_string(task.comm)` 取进程名；`decorate_comm` 为真时，内核线程（`task.is_kernel_thread`）用方括号 `[name]` 装饰，用户线程（`task.is_user_thread`）用花括号 `{name}` 装饰；具体线程判定由任务扩展属性实现（未节选）。
2. 注释说明该函数可能被部分初始化/未初始化的任务调用，必须总能返回有效的 `TaskFields`。`valid_cred = task.cred and task.cred.is_readable()`；`creation_time` 在 `contextlib.suppress(Exception)` 中调用 `task.get_create_time()`，异常时保持 `None`。
3. 返回字段：`offset=task.vol.offset`；`user_pid=task.tgid`；`user_tid=task.pid`；`user_ppid=task.get_parent_pid()`；凭据仅在 `valid_cred` 时取 `cred.uid/gid/euid/egid`，否则全为 `None`。注意 `get_parent_pid()` 若抛异常不会被 suppress，由调用方处理（`_generator` 见后文可能已有容错逻辑）。

## 28. Linux `list_tasks` 与 `run`：`init_task` 双向遍历与 11 列输出

原文件 `volatility3/framework/plugins/linux/pslist.py` L245-312：

```python
    @classmethod
    def list_tasks(
        cls,
        context: interfaces.context.ContextInterface,
        vmlinux_module_name: str,
        filter_func: Callable[[int], bool] = lambda _: False,
        include_threads: bool = False,
    ) -> Iterable[interfaces.objects.ObjectInterface]:
        """Lists all the tasks in the primary layer.

        Args:
            context: The context to retrieve required elements (layers, symbol tables) from
            vmlinux_module_name: The name of the kernel module on which to operate
            filter_func: A function which takes a process object and returns True if the process should be ignored/filtered
            include_threads: If True, it will also return user threads.
        Yields:
            Task objects
        """
        vmlinux = context.modules[vmlinux_module_name]

        init_task = vmlinux.object_from_symbol(symbol_name="init_task")

        # Note that the init_task itself is not yielded, since "ps" also never shows it.
        seen = set()
        for forward in (True, False):
            for task in init_task.tasks.to_list(
                symbol_type=init_task.vol.type_name,
                member="tasks",
                forward=forward,
            ):
                if task.vol.offset in seen:
                    continue
                seen.add(task.vol.offset)

                if not task.is_valid():
                    continue

                if filter_func(task):
                    continue

                yield task

                if include_threads:
                    yield from task.get_threads()

    def run(self):
        pids = self.config.get("pid")
        include_threads = self.config.get("threads")
        decorate_comm = self.config.get("decorate_comm")
        dump = self.config.get("dump")
        filter_func = self.create_pid_filter(pids)

        columns = [
            ("OFFSET (V)", format_hints.Hex),
            ("PID", int),
            ("TID", int),
            ("PPID", int),
            ("COMM", str),
            ("UID", int),
            ("GID", int),
            ("EUID", int),
            ("EGID", int),
            ("CREATION TIME", datetime.datetime),
            ("File output", str),
        ]
        return renderers.TreeGrid(
            columns, self._generator(filter_func, include_threads, decorate_comm, dump)
        )
```

要点：

1. `list_tasks` 用 `vmlinux.object_from_symbol(symbol_name="init_task")` 取得 `init_task` 任务对象；注释说明 `init_task` 本身不会被 yield（ps 也不显示它）。对 `init_task.tasks.to_list(symbol_type=init_task.vol.type_name, member="tasks", forward=forward)` 做正反双向遍历，`seen` 按偏移去重，`not task.is_valid()` 跳过，`filter_func(task)` 为真跳过，否则 yield；`include_threads` 为真时额外 `yield from task.get_threads()`。
2. `run` 读取配置 `pid`、`threads`、`decorate_comm`、`dump`，构造 `create_pid_filter`（按 `task.pid` 不在列表则过滤，注意 Linux 侧过滤看 `pid` 即线程 ID 字段而非 `tgid`）。
3. 列定义 11 列：`OFFSET (V)`（Hex）、`PID`、`TID`、`PPID`、`COMM`、`UID`、`GID`、`EUID`、`EGID`、`CREATION TIME`（datetime）、`File output`。`_generator`（L145-243 未完整节选）按 `TaskFields` 填充，并把不可用的时间用 `NotAvailableValue()` 代替。
4. 静态观察：`filter_func(task)` 在 `include_threads` 展开之前应用，线程本身是否被 PID 过滤取决于传入的 filter 与 `get_threads` 返回对象；若指定 PID 为某线程 ID 而 `threads` 未开启，只按进程任务判断。

## 29. macOS `get_list_tasks`：按方法名选择遍历实现

原文件 `volatility3/framework/plugins/mac/pslist.py` L51-84：

```python
    @classmethod
    def get_list_tasks(
        cls, method: str
    ) -> Callable[
        [interfaces.context.ContextInterface, str, Callable[[int], bool]],
        Iterable[interfaces.objects.ObjectInterface],
    ]:
        """Returns the list_tasks method based on the selector

        Args:
            method: Must be one of the available methods in get_task_choices

        Returns:
            list_tasks method for listing tasks
        """
        # Ensure method is one of the suitable choices
        if method not in cls.pslist_methods:
            method = cls.pslist_methods[0]

        if method == "allproc":
            list_tasks = cls.list_tasks_allproc
        elif method == "tasks":
            list_tasks = cls.list_tasks_tasks
        elif method == "process_group":
            list_tasks = cls.list_tasks_process_group
        elif method == "sessions":
            list_tasks = cls.list_tasks_sessions
        elif method == "pid_hash_table":
            list_tasks = cls.list_tasks_pid_hash_table
        else:
            raise ValueError("Impossible method choice chosen")
        vollog.debug(f"Using method {method}")

        return list_tasks
```

要点：

1. `get_list_tasks(method)` 先检查 `method` 是否在 `cls.pslist_methods`（类属性定义在 L23，包含 `tasks`、`allproc`、`process_group`、`sessions`、`pid_hash_table` 等实现名），不在则回退到列表第一项 `cls.pslist_methods[0]`，不会报错。
2. 依据方法名映射到类方法：`allproc` → `list_tasks_allproc`，`tasks` → `list_tasks_tasks`，`process_group` → `list_tasks_process_group`，`sessions` → `list_tasks_sessions`，`pid_hash_table` → `list_tasks_pid_hash_table`；其它（理论上不可达）抛 `ValueError`。
3. 记录调试日志“Using method ...”，返回方法引用。不同方法对应 macOS/XNU 内核不同版本的进程组织方式（链表、哈希表等），调用者可通过配置 `pslist_method` 选择；具体各方法的实现未在本页节选。

## 30. macOS `create_pid_filter`（前段）：占位过滤

原文件 `volatility3/framework/plugins/mac/pslist.py` L86-92：

```python
    @classmethod
    def create_pid_filter(
        cls, pid_list: Optional[List[int]] = None
    ) -> Callable[[int], bool]:
        def filter_func(_):
            return False

```

要点：

1. 由于 L93 含有遗留标记注释（未节选），过滤函数在这里分两段展示：本段定义默认的 `filter_func(_)` 返回 `False`（不过滤），并结束函数定义的前半部分。
2. 该默认函数与 Windows/Linux 的实现语义一致：返回 True 表示“过滤掉/忽略”，默认 False。

## 31. macOS `create_pid_filter`（后段）：PID 列表判断

原文件 `volatility3/framework/plugins/mac/pslist.py` L94-102：

```python
        pid_list = pid_list or []
        filter_list = [x for x in pid_list if x is not None]
        if filter_list:

            def list_filter(x):
                return x.p_pid not in filter_list

            filter_func = list_filter
        return filter_func
```

要点：

1. `pid_list = pid_list or []`，`filter_list` 剔除 `None`；若非空，定义 `list_filter(x)` 返回 `x.p_pid not in filter_list` 并把 `filter_func` 指向它，因此只保留 `p_pid` 在列表中的任务；若列表为空保持前面的恒 False。
2. macOS 侧过滤读取的是 `task.p_pid` 字段（不是 Windows 的 `UniqueProcessId`），与 `_generator` 输出的 `pid` 来自同一字段。

## 32. macOS `_generator`：字段读取与输出

原文件 `volatility3/framework/plugins/mac/pslist.py` L104-127：

```python
    def _generator(self):
        list_tasks = self.get_list_tasks(
            self.config.get("pslist_method", self.pslist_methods[0])
        )

        for task in list_tasks(
            self.context,
            self.config["kernel"],
            filter_func=self.create_pid_filter(self.config.get("pid", None)),
        ):
            offset = format_hints.Hex(task.vol.offset)
            name = utility.array_to_string(task.p_comm)
            pid = task.p_pid
            uid = task.p_uid
            gid = task.p_gid
            start_time_seconds = task.p_start.tv_sec
            start_time_microseconds = task.p_start.tv_usec
            start_time = datetime.datetime.fromtimestamp(
                start_time_seconds + start_time_microseconds / 1e6
            )

            ppid = task.p_ppid

            yield (0, (offset, name, pid, uid, gid, start_time, ppid))
```

要点：

1. 通过 `get_list_tasks(self.config.get("pslist_method", self.pslist_methods[0]))` 选择遍历方法，并以 `self.create_pid_filter(self.config.get("pid", None))` 作为过滤函数调用 `list_tasks(context, kernel, filter_func=...)`。
2. 每个任务读取：`offset=format_hints.Hex(task.vol.offset)`、`name=utility.array_to_string(task.p_comm)`、`pid=task.p_pid`、`uid=task.p_uid`、`gid=task.p_gid`；开始时间由 `task.p_start.tv_sec` 与 `task.p_start.tv_usec` 计算 `datetime.datetime.fromtimestamp(sec + usec / 1e6)`；`ppid=task.p_ppid`。
3. yield `(0, (offset, name, pid, uid, gid, start_time, ppid))`，共 7 列；`run`（L129 之后未节选，按同类插件应为 `TreeGrid` 组装这些列）。本页未对任何字段读取做异常捕获说明，静态上若 `p_start` 或 `p_comm` 不可读可能抛异常，取决于对象扩展实现。

## 33. 小结：三类系统的共性与差异

1. 进程枚举路径不同：Windows `pslist` 走 `PsActiveProcessHead` 双向链表、`psscan` 走池扫描；Linux 从 `init_task` 的 `tasks` 链表双向遍历并可选展开线程；macOS 按 `pslist_method` 在 `allproc`、`tasks`、进程组、会话、PID 哈希表等实现间切换。
2. 过滤约定一致：`filter_func` 返回 True 表示忽略；默认恒 False；PID 过滤在 Windows 用 `UniqueProcessId`、Linux 用 `pid`（线程 ID）、macOS 用 `p_pid`。Windows 还提供“活跃用户态进程”过滤，Linux 提供 `decorate_comm` 与 `threads`。
3. Windows 的扫描类插件共享 `poolscanner`：`PoolConstraint` 通过 tag/size/page_type/index 过滤池头，`PoolHeaderScanner` 在分块数据上匹配标签并校验头部，`generate_pool_scan_extended` 处理 Win10 虚拟层与旧版物理层、64/32 位对齐、对象类型校验与 `object_type` 检查；`psscan`、`netscan` 都建立在其上。
4. 输出统一为 `TreeGrid`，字段不可读时用 `UnreadableValue`/`NotApplicableValue`/`NotAvailableValue` 占位；插件的选择、过滤与转储都依赖内核模块/符号表已由自动魔法正确填充。全部结论来自静态阅读，未运行任何插件，也未对真实内存镜像验证检测效果。
