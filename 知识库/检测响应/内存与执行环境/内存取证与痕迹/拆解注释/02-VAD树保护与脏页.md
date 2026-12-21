# VAD 树、保护解码与脏页拆解

> 中文补写注释。上游原文来自提交 `d65e75a24caed84751a27a2e18c6917b2ea7e09d` 的 [extensions/__init__.py](../上游原文/volatility3/volatility3/framework/symbols/windows/extensions/__init__.py)、[vadinfo.py](../上游原文/volatility3/volatility3/framework/plugins/windows/vadinfo.py)、[intel.py](../上游原文/volatility3/volatility3/framework/layers/intel.py)、[psscan.py](../上游原文/volatility3/volatility3/framework/plugins/windows/psscan.py)、[vadyarascan.py](../上游原文/volatility3/volatility3/framework/plugins/windows/vadyarascan.py) 与 [hollowprocesses.py](../上游原文/volatility3/volatility3/framework/plugins/windows/malware/hollowprocesses.py)，许可为 [Volatility Software License 1.0](../上游原文/volatility3/LICENSE.txt)。仅静态阅读，未运行。

## 1. 根指针：`EPROCESS.get_vad_root`（extensions L1023–1034）

```python
    def get_vad_root(self):
        # windows 8 and 2012 (_MM_AVL_TABLE)
        if self.VadRoot.has_member("BalancedRoot"):
            return self.VadRoot.BalancedRoot

        # windows 8.1 and windows 10 (_RTL_AVL_TREE)
        elif self.VadRoot.has_member("Root"):
            return self.VadRoot.Root.dereference()  # .cast("_MMVAD")

        else:
            # windows xp and 2003
            return self.VadRoot.dereference().cast("_MMVAD")
```

注释：

- 先问符号类型 `VadRoot` 是否有 `BalancedRoot`：Win8 `_MM_AVL_TABLE` 的平衡树根直接嵌在表里，无需先解引用。
- 否则看是否有 `Root`：Win8.1 / Win10 `_RTL_AVL_TREE.Root` 存根指针，先 `dereference()`；这里没有强制 cast 到 `_MMVAD`，因为遍历器会用池标签判断 `_MMVAD_SHORT` / `_MMVAD`。
- 都不是时按旧式 `VadRoot` 指针解引用并转为 `_MMVAD`。旧结构缺少长节点大小时会靠后续成员访问/异常暴露。
- 这三个分支由符号成员存在性驱动；如果符号表选错，分支也会走错。后续插件（Malfind、vadinfo、vadyarascan）都依赖这个入口。

## 2. 池标签读取：`get_tag`（extensions L48–75）

```python
    @functools.lru_cache(maxsize=None)
    def get_tag(self):
        vad_address = self.vol.offset

        # the offset is different on 32 and 64 bits
        symbol_table_name = self.vol.type_name.split(constants.BANG)[0]
        if not symbols.symbol_table_is_64bit(
            context=self._context, symbol_table_name=symbol_table_name
        ):
            vad_address -= 4
        else:
            vad_address -= 12

        try:
            bytesobj = self._context.object(
                symbol_table_name + constants.BANG + "bytes",
                layer_name=self.vol.layer_name,
                offset=vad_address,
                native_layer_name=self.vol.native_layer_name,
                length=4,
            )

            return bytesobj.decode()
        except exceptions.InvalidAddressException:
            return None
        except UnicodeDecodeError:
            return None
```

- `vol.offset` 指向节点（`_MMVAD` / `_MMVAD_SHORT`）在虚拟层的偏移；池头在它前面。源码按 32 位减 4、64 位减 12，读 4 字节，再 `bytesobj.decode()`。这不是从结构体成员读 `PoolTag`；注释中的 TODO 也说明它还没实例化 `_POOL_HEADER`。
- 返回的是 4 字节标签字符串；地址不可读返回 `None`，解码失败（非 UTF-8 等）也返回 `None`。`lru_cache(maxsize=None)` 让同一节点对象重复调用不重复读。
- 注释价值：标签只用于识别结构布局；源码把 `VadS` / `VadF` 归入短结构 `_MMVAD_SHORT`，其余以 `Vad` 开头的非空标签按长结构 `_MMVAD` 处理。标签的分配/文件语义不在本文件内定义，这里不据名称推断其含义；标签不可读不等同于没有 VAD 数据。

## 3. 树遍历：`traverse`（extensions L77–142）

```python
        if depth > 100:
            vollog.log(constants.LOGLEVEL_VVV, "Vad tree is too deep, something went wrong!")
            raise RuntimeError("Vad tree is too deep")

        if visited is None:
            visited = set()
        vad_address = self.vol.offset
        if vad_address in visited:
            vollog.log(constants.LOGLEVEL_VVV, "VAD node already seen!")
            return None
        visited.add(vad_address)
        tag = self.get_tag()

        if tag in ["VadS", "VadF"]:
            target = "_MMVAD_SHORT"
        elif tag is not None and tag.startswith("Vad"):
            target = "_MMVAD"
        elif depth == 0:
            target = None
        else:
            vollog.log(constants.LOGLEVEL_VVV, f"Skipping VAD at {self.vol.offset} depth {depth} with tag {tag}")
            return None

        if target:
            vad_object = self.cast(target)
            yield vad_object

        try:
            for vad_node in self.get_left_child().dereference().traverse(visited, depth + 1):
                yield vad_node
        except exceptions.InvalidAddressException as excp:
            vollog.log(constants.LOGLEVEL_VVV, f"Invalid address on LeftChild: {excp.invalid_address:#x}")

        try:
            for vad_node in self.get_right_child().dereference().traverse(visited, depth + 1):
                yield vad_node
        except exceptions.InvalidAddressException as excp:
            vollog.log(constants.LOGLEVEL_VVV, f"Invalid address on RightChild: {excp.invalid_address:#x}")
```

实际源码在日志调用中有换行和重复参数，上面为便于阅读整理了空白；行号范围不变。逐段注释：

1. `depth > 100` 是硬上限，超过时抛 `RuntimeError`，不会静默跳过该子树。`visited` 是本次遍历共享的 `set()`，重复地址直接返回 `None`，避免环。
2. `tag in ["VadS", "VadF"]`：`_MMVAD_SHORT`；`tag` 非空且以 `"Vad"` 开头：`_MMVAD`（带 `ControlArea`/`Subsection` 的长布局）。源标签为 `VadS` / `VadF` 的节点会被 cast 后 yield；这里只需知道源码将两者按短结构处理，不据此断言它们在具体 Windows 版本中的分配或文件含义。
3. `depth == 0` 且无标签或标签不匹配：`target=None`，不 yield 当前根，但继续递归左右；这是对根节点池标签不可读/变体的容错（L105–108）。其他深度无标签/标签不以 `Vad` 开头：写 `LOGLEVEL_VVV`（最高详细级别）日志后 `return None`，**该节点的左右子树也不会被访问**。
4. 先 yield 当前节点，再遍历左子树和右子树；每个子树递归都可能抛 `InvalidAddressException`，只在各自循环外捕获并记录；断一侧不影响另一侧。
5. `get_left_child` / `get_right_child`（L144–192）兼容 `LeftChild` / `Left` → `VadNode.LeftChild` / `VadNode.Left` → `Core.VadNode.LeftChild` 等布局；父节点也有 `Parent` / `ParentPointer` 等版本差异。访问器找不到成员会 `AttributeError`，不属于上面的 `InvalidAddressException` 捕获范围。
6. 遍历只依赖 VAD 树本身，不验证子节点是否落在合理虚拟区间或是否与物理页表一致。被摘除的节点不可能由这里出现。

## 4. 区间地址与 `PrivateMemory`（extensions L223–315）

```python
    def get_start(self) -> int:
        if self.has_member("StartingVpn"):
            if self.has_member("StartingVpnHigh"):
                return (self.StartingVpn << 12) | (self.StartingVpnHigh << 44)
            else:
                return self.StartingVpn << 12
        elif self.has_member("Core"):
            if self.Core.has_member("StartingVpnHigh"):
                return (self.Core.StartingVpn << 12) | (self.Core.StartingVpnHigh << 44)
            else:
                return self.Core.StartingVpn << 12
        raise AttributeError("Unable to find the starting VPN member")

    def get_end(self) -> int:
        if self.has_member("EndingVpn"):
            if self.has_member("EndingVpnHigh"):
                return (((self.EndingVpn + 1) << 12) | (self.EndingVpnHigh << 44)) - 1
            else:
                return ((self.EndingVpn + 1) << 12) - 1
        elif self.has_member("Core"):
            if self.Core.has_member("EndingVpnHigh"):
                return (((self.Core.EndingVpn + 1) << 12) | (self.Core.EndingVpnHigh << 44)) - 1
            else:
                return ((self.Core.EndingVpn + 1) << 12) - 1
        raise AttributeError("Unable to find the ending VPN member")

    def get_size(self) -> int:
        return (self.get_end() - self.get_start()) + 1
```

- `StartingVpn` / `EndingVpn` 是以 4 KiB 为单位的页号；`<< 12` 得到字节初值。`StartingVpnHigh` / `EndingVpnHigh` 装的是高位，拼在 bit 44 以上，以覆盖更大虚拟地址空间：`(vpn << 12) | (high << 44)`。
- `get_end` 使用 `EndingVpn + 1` 后左移再减 1，因此结束地址是闭区间最后一个字节。`get_size` 加上 1 才得到页整数倍的字节数。
- 读取成员时按 `self` 以及部分版本的 `self.Core` 分支寻找，找不到抛 `AttributeError`。Malfind 的 `is_vad_empty` 只按 4 KiB 循环，未检查 `vad_length % 0x1000`；由于 `get_size` 形式上应页对齐，这不是主要问题，但若结构损坏导致异常大小，循环次数会跟着异常。
- `get_commit_charge`（L263–281）与 `get_private_memory`（L283–315）按 `VadFlags1` / `VadFlags` / `Core` 变体取值；`Protection` 属性（L317–324）从 `u.VadFlags.Protection` 或 `Core.u.VadFlags.Protection` 取原始索引，读不到返回 `None`。

## 5. 保护字符串：`get_protection` 与 `MmProtectToValue`

[extensions L326–342](../上游原文/volatility3/volatility3/framework/symbols/windows/extensions/__init__.py#L326-L342)：

```python
    def get_protection(self, protect_values, winnt_protections):
        protect = self.Protection
        try:
            value = protect_values[protect]
        except IndexError:
            value = 0
        names = []
        for name, mask in winnt_protections.items():
            if value & mask != 0:
                names.append(name)
        return "|".join(names)
```

[vadinfo.py L84–112](../上游原文/volatility3/volatility3/framework/plugins/windows/vadinfo.py#L84-L112)：

```python
        kvo = context.layers[layer_name].config.get("kernel_virtual_offset", None)
        if not kvo:
            raise ValueError(
                "Intel layer does not have an associated kernel virtual offset, failing"
            )
        ntkrnlmp = context.module(symbol_table, layer_name=layer_name, offset=kvo)
        addr = ntkrnlmp.get_symbol("MmProtectToValue").address
        values = ntkrnlmp.object(
            object_type="array", offset=addr, subtype=ntkrnlmp.get_type("int"), count=32
        )
        return values
```

- 解码不是简单把 VAD 里的 `Protection` 索引直接与 Windows 保护常量比较：VAD 存的是内部枚举索引，需查内核导出的 `MmProtectToValue` 表转成标志值。表有 32 项，因此合法索引 0–31；越界索引走 `IndexError` 分支时 `value=0`，输出空字符串；该函数只捕获这一种异常。空字符串会让 Malfind 的 `"EXECUTE" in` / `"WRITE" in` 都为假，从而跳过该 VAD；这是坏索引的静默后果。
- `winnt_protections` 的位与 README/机制文中的常量为同一组 `PAGE_*` 名称；因为 `names` 逐位追加并以 `|` 连接，最终字符串可能包含多个标志。字符串顺序由字典顺序决定，比较保护字符串时需注意是精确的拼接结果，而不是规范化的位集合。
- 缺 `kernel_virtual_offset` 是显式失败；这一函数在 Malfind 的每个 VAD 上调用，若失败会沿调用栈抛出 `ValueError`（未捕获），不是“列空候选”。

## 6. 脏页：`is_dirty` 和页表翻译

[intel.py L141–144、L341–343](../上游原文/volatility3/volatility3/framework/layers/intel.py#L341-L343)：

```python
    @staticmethod
    def _page_is_dirty(entry: int) -> bool:
        """Returns whether a particular page is dirty based on its entry."""
        return bool(entry & (1 << 6))

    def is_dirty(self, offset: int) -> bool:
        """Returns whether the page at offset is marked dirty"""
        return self._page_is_dirty(self._translate_entry(offset & self.page_mask)[0])
```

- 偏移先与 `page_mask` 对齐到页基址，再 `_translate_entry` 取该虚拟页的页表项，最后检查 bit 6。源码没有检验“当前进程是否真有写权限”或“页内容非零”；Malfind 在 Malfind L147–166 调它时也只在 `not write_exec` 且保护字符串含 `EXECUTE` 的路径上。
- 该位是 x86 页表 dirty 标记的取证快照；硬件写页时置位，系统在写回/换出等流程中可能清零。因此 `is_dirty=True` 表示“观察到被置位的标记”，`False` 不能证明“没有写过”。
- `_translate_entry` 读不到翻译时可能抛 `InvalidAddressException`；Malfind 捕获后 `break`。其次，`proc_layer.page_size` 可能与 4 KiB 不同（大页配置），但 `_page_is_dirty` 仍固定检查 `1 << 6` 对应的 PTE 格式；这里按上游实现记录，不做额外推断。

[`mapping` L345–380](../上游原文/volatility3/volatility3/framework/layers/intel.py#L345-L380) 合并翻译段的关键条件为：

```python
            if (
                stashed_offset is None
                or (stashed_offset + stashed_size != offset)
                or (stashed_mapped_offset + stashed_mapped_size != mapped_offset)
                or (stashed_map_layer != map_layer)
            ):
                # 不连续则输出前一段
                ...
            else:
                stashed_size += size
                stashed_mapped_size += mapped_size
```

这说明单条 `mapping` 结果可能覆盖多个虚拟页与物理页。它提供的是段级元组 `(offset, sublength, mapped_offset, mapped_length, layer)`，不是“第 i 个物理页对应第 i 个虚拟页”的列表。`strings.generate_mapping` 正是在使用这类结果时丢了逐页偏移（详见 [03-字符串与句柄痕迹.md](03-字符串与句柄痕迹.md)）。

## 7. `vad_dump`：导出 VAD 的完整读取流程（vadinfo L135–199）

```python
        if 0 < maxsize < vad.get_size():
            vollog.debug(f"Skip VAD dump {vad_start:#x}-{vad_end:#x} due to maxsize limit")
            return None
        ...
        file_name = f"pid.{proc_id}.vad.{vad_start:#x}-{vad_end:#x}.dmp"
        try:
            file_handle = open_method(file_name)
            chunk_size = 1024 * 1024 * 10
            offset = vad_start
            vad_size = vad.get_size()
            while offset < vad_start + vad_size:
                to_read = min(chunk_size, vad_start + vad_size - offset)
                data = proc_layer.read(offset, to_read, pad=True)
                if not data:
                    break
                file_handle.write(data)
                offset += to_read
        except Exception as excp:
            vollog.debug(f"Unable to dump VAD {file_name}: {excp}")
            return None
        return file_handle
```

- 起点/终点读取失败、进程层建立失败、`0 < maxsize < size`、打开/写入/读取任意异常都会返回 `None`（L157–168、L171–178、L182–197）；调用者必须判空。`vadinfo` 的 `_generator` 有 `if file_handle:`（L248），`malfind` 没有（见 01 注释）。
- `maxsize` 默认值是 `MAXSIZE_DEFAULT`（同文件 L38 为 1 GiB），`self.config["maxsize"]` 可在 `vadinfo` 命令调整，但 Malfind 调用时没有传 `maxsize`，所以 Malfind 的 dump 始终受默认 1 GiB 限制。
- 分块 10 MiB 对应当前 `to_read` 上限，每次 `proc_layer.read` 带 `pad=True`；`data` 为空就 `break`，但注意循环中 `offset += to_read` 在 `data` 非空后执行，若 `read` 返回短块（`len(data) < to_read`）也按 `to_read` 前移，不按实际返回长度；`pad=True` 的语义由层实现负责补齐。这里按源码行为说明，未实测具体 layer 实现。
- 文件写到调用方提供的 `open_method`，Malfind 传 `self.open`。generic `except Exception` 只记录 debug 并返回 `None`，并非把错误抛回调用方；因此调用方很容易看到文件名显示 `Error outputting to file` 或意外异常。

## 8. 同一棵 VAD 树上的其他插件

### 8.1 YARA 扫描按 VAD 取内容：vadyarascan L56–139

```python
        sanity_check = 1024 * 1024 * 1024  # 1 GB
        for task in pslist.PsList.list_processes(...):
            layer_name = task.add_process_layer()
            layer = self.context.layers[layer_name]
            max_vad_size = 0
            vad_maps_to_scan = []
            for start, size in self.get_vad_maps(task):
                if size > sanity_check:
                    vollog.debug(f"VAD at 0x{start:x} over sanity-check size, not scanning")
                    continue
                max_vad_size = max(max_vad_size, size)
                vad_maps_to_scan.append((start, size))
            ...
            scanner = yarascan.YaraScanner(rules=rules)
            scanner.chunk_size = max_vad_size
            for start, size in vad_maps_to_scan:
                for offset, rule_name, name, value in scanner(
                    layer.read(start, size, pad=True), start
                ):
                    ...
```

- `get_vad_maps`（L124–139）只调用 `task.get_vad_root().traverse()`，为每个节点 yield `(start, size)`。它不检查空区、保护或私有标志；是否命中取决于 YARA 规则与读取内容。
- 超过 1 GiB 的单个 VAD 被跳过；`scanner.chunk_size = max_vad_size` 设置扫描器的最大块长；对每个被保留的 VAD 调用 `layer.read(start, size, pad=True)` 后再匹配。输出 `Rule`、`Name`、`LayerData` 等值，适合发现已知模式，但对压缩/编码代码、未知变体和只读未驻留页不能保证覆盖。

### 8.2 非链表进程：PSScan L148–234

```python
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

`scan_processes` 以池扫描约束查找 `_EPROCESS` 标记，调用者可传 `filter_func`。`virtual_process_from_physical`（L180–234）取 `_ETHREAD.ThreadListEntry` 的成员偏移、由物理地址 `proc.ThreadListHead.Flink - ofs` 构造 `_ETHREAD`，调用 `ethread.owning_process()` 得到虚拟地址层的进程对象，再用 `context.layers[kernel].mapping(virtual_process.vol.offset, 0)` 回译并与原物理偏移比较；成功才返回。它特别对 Windows 7 SP1 64 位加第二个偏移候选（L209–213）。

这给 Malfind 的上游数据补充了来源：默认 Malfind 仍用 `pslist`；但 `handles --offset` 等路径可以调用 `psscan.PsScan.scan_processes`。池扫描会命中残留/假的 `_EPROCESS` 签名，函数用回译验证降低误认，但池被复用或偏移结构不完整仍可能漏/假阳。

### 8.3 映像保护与 PEB 比较：hollowprocesses L136–177

以下为逻辑缩写（省略号处不是逐字原文；完整原文见本节末链接）：

```python
    def _check_load_address(self, proc, _, __) -> Generator[str, None, None]:
        image_base = self._get_image_base(proc)
        if image_base is not None and image_base != proc.SectionBaseAddress:
            yield f"The ImageBaseAddress reported from the PEB ({image_base:#x}) does not match ..."

    def _check_exe_protection(self, proc, vads, __) -> Generator[str, None, None]:
        base = proc.SectionBaseAddress
        if base not in vads:
            yield f"There is no VAD starting at the base address ..."
        elif vads[base].protection != "PAGE_EXECUTE_WRITECOPY":
            yield f"Unexpected protection ..."

    def _check_dlls_protection(self, _, vads, dlls) -> Generator[str, None, None]:
        for dll_base in dlls:
            if dll_base not in vads:
                continue
            if vads[dll_base].protection != "PAGE_EXECUTE_WRITECOPY":
                yield f"Unexpected protection ..."
```

这段为简化排版删去部分 f-string 尾部，逻辑与参数名保持；完整原文见 [hollowprocesses.py L130–183](../上游原文/volatility3/volatility3/framework/plugins/windows/malware/hollowprocesses.py#L130-L183)。它和 Malfind 的互补关系是：Malfind 找“保护/私有性/dirty”候选；hollowprocesses 检查 PEB 与内核 `SectionBaseAddress` 是否一致、映像基址 VAD 是否存在且恰为 `PAGE_EXECUTE_WRITECOPY`。DLL 缺少 VAD 时直接 `continue`，源码注释明确是为了减少 smear 带来的假阳性（L171–173）。`len(dlls) < 3` 或 `len(vads) < 5` 的进程会被跳过，因此它也有独立覆盖阈值。

## 9. 失败现象速查

| 位置 | 观察 | 推断 |
| --- | --- | --- |
| `get_vad_root` | 分支选错/根指针无效 | 根无有效成员或 `get_vad_root` 读失败；Malfind 无进程层或遍历时可能无候选/抛异常 |
| `get_tag` | 返回 `None` | 池头不在镜像或不可读/解码失败；非根节点会被截断 |
| `traverse` | 日志 `Vad tree is too deep` | 深度 >100，`RuntimeError` 中断；不是普通空结果 |
| `traverse` | `Invalid address on Left/RightChild` | 子树坏指针被跳过，其余仍可能继续；仅在最高详细级日志可见 |
| `get_protection` | 空字符串 | `Protection` 索引越界或无法取到；Malfind 的 EXECUTE 检查失败 |
| `protect_values` | `ValueError` | 内核层没有 `kernel_virtual_offset`，插件可能整体报错 |
| `is_dirty` | `InvalidAddressException` | Malfind 在该 VAD 页循环 `break`，无 dirty 页则跳过整段 |
| `vad_dump` | 返回 `None` | 超过 1 GiB、坏地址、打开/写入异常；Malfind 直接 `.close()` 有 `AttributeError` 风险 |
| `vadyarascan` | 跳过 VAD / `No VADs were found...` | VAD >1 GiB 被丢弃，或遍历结果为空；不是“无命中”的同义词 |

---

## 出处、版本与许可

- **来源**：`VolatilityFoundation/volatility3`，提交 `d65e75a24caed84751a27a2e18c6917b2ea7e09d`；文件路径见各节链接。
- **许可**：Volatility Software License 1.0，见 [上游原文/volatility3/LICENSE.txt](../上游原文/volatility3/LICENSE.txt)；原文件版权归 Volatility Foundation 及各贡献者。本页为中文补写注释，不替代原许可。
- **取得日期**：2026-12-20。**证据状态**：仅静态源码阅读，未运行/未实测。
