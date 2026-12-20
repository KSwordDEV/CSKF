# 拆解注释 01：微软 PE 规范与 pefile 解析对照

本注释只读静态材料，逐函数核对 [pefile.py](../上游原文/pefile/pefile.py) 的解析行为，并把它挂到 [pe-format.md](../上游原文/microsoft-win32/desktop-src/Debug/pe-format.md) 的结构定义上。行号以归档文件为准。原文代码以引用块/代码块保留，中文行内注释为独立补写。

## 1. 规范锚点与阅读边界

- 总述与术语：[pe-format.md:18–34](../上游原文/microsoft-win32/desktop-src/Debug/pe-format.md#L18-L34)。
- MS-DOS 头、PE 签名与 COFF 文件头：Headers 一节 [pe-format.md:79–335](../上游原文/microsoft-win32/desktop-src/Debug/pe-format.md#L79-L335)。可选头按 `Magic` 区分 PE32/PE32+，数据目录项最多 16 个。
- 节表与节标志：[pe-format.md:337–363](../上游原文/microsoft-win32/desktop-src/Debug/pe-format.md#L337-L363)、[369–417](../上游原文/microsoft-win32/desktop-src/Debug/pe-format.md#L369-L417)。节只有 `VirtualSize` 超出 `SizeOfRawData` 的部分在内存补零。
- 导出目录：[1523–1630](../上游原文/microsoft-win32/desktop-src/Debug/pe-format.md#L1523-L1630)；导入目录：[1632–1708](../上游原文/microsoft-win32/desktop-src/Debug/pe-format.md#L1632-L1708)；延迟导入：[1246–1304](../上游原文/microsoft-win32/desktop-src/Debug/pe-format.md#L1246-L1304)；基址重定位：[1760–1817](../上游原文/microsoft-win32/desktop-src/Debug/pe-format.md#L1760-L1817)；TLS：[1823–1907](../上游原文/microsoft-win32/desktop-src/Debug/pe-format.md#L1823-L1907)。
- Certificate Table 的地址字段是文件偏移而非 RVA，见 [pe-format.md:335](../上游原文/microsoft-win32/desktop-src/Debug/pe-format.md#L335)。这是解析器最容易混用两条坐标轴的目录项。

规范 frontmatter 的更新日期为 07/14/2025，正文第 14–16 行明确面向辅助工具开发并提示可能变化；本注释把它当字段契约，而将 pefile 的警告视为实现层对畸形/打包样本的补充。

## 2. 头解析：`PE.__parse__`

对应 [pefile.py:3101–3419](../上游原文/pefile/pefile.py#L3101-L3419)。按源码执行顺序：

1. 构造参数与数据源（约 3101–3140 行）：`name` 用 `Path.stat()` 查大小，空文件给 `"The file is empty"`；`name` 文件以只读 `mmap` 打开，`data` 直接引用调用者字节串。
2. DOS 头（约 3140–3160 行）：要求至少 64 字节，检查 `e_magic` 等于 `IMAGE_DOS_SIGNATURE`，`e_lfanew` 必须不超过数据长度；`fast_load` 控制是否做全文件字节频次告警和后续 full load。
3. NT 头签名与文件头：在 `nt = e_lfanew` 读 4 字节签名，排除 `ZM`/`NE`/`LE`/`LX`/`TE`，随后在 `nt+4` 读 32 字节 `FILE_HEADER`；`set_flags()` 解析 `Characteristics` 位。
4. 可选头：偏移为 `nt+4+FILE_HEADER.sizeof()`；从该偏移读最多 256 字节。`Magic` 0x10b 按 PE32 结构解析，0x20b 按 PE32+；完整结构解析失败且最少 69 字节可用时，补 128 字节零后按格式重试。
5. 数据目录与节表：目录起点在 `optional_header_offset + OPTIONAL_HEADER.sizeof()`；目录数取 `NumberOfRvaAndSizes & 0x7fffffff`，处理上限 0x100，遇到偏移越界立即停止；`SizeOfOptionalHeader` 与目录所需空间不一致时告警。之后调 `parse_sections`，并检查入口点是否落入某个节或文件范围；非 `fast_load` 执行 `full_load()`。

这段实现体现“先边界后语义”的防御式解析：长度先截断，解析失败以警告或异常归类，不因单个目录损坏丢掉整个对象。

## 3. RVA、文件偏移与节范围

### 3.1 `SectionStructure.get_offset_from_rva` 与 `contains_rva`

源码 [pefile.py:1237–1285](../上游原文/pefile/pefile.py#L1237-L1285)：

```python
1237:     def get_offset_from_rva(self, rva):
1238:         return rva - self.get_VirtualAddress_adj() + self.get_PointerToRawData_adj()
...
1264:         if len(self.pe.__data__) - self.get_PointerToRawData_adj() < self.SizeOfRawData:
1270:             size = self.Misc_VirtualSize
1271:         else:
1272:             size = max(self.SizeOfRawData, self.Misc_VirtualSize)
1277:         if (
1278:             self.next_section_virtual_address is not None
1279:             and self.VirtualAddress < self.next_section_virtual_address < VirtualAddress_adj + size
1280:         ):
1281:             size = self.next_section_virtual_address - VirtualAddress_adj
```

- 1237–1238：先取得 `_adj` 修正后的虚拟地址与原始偏移，用线性差映射；若节未按文件对齐，`_adj` 可能修正偏移。
- 1264–1272：原始数据越过文件尾时，不信任 `SizeOfRawData` 而取 `VirtualSize`；否则取二者较大值，覆盖“内存补零、无文件数据”的尾段。
- 1277–1281：若后一节起始更早，当前节范围截到下一节起始，避免重叠吞并。
- 1283–1285：缓存 `section_min_addr/max_addr` 加速后续查询。

这段与 Donut [rva2ofs](../上游原文/donut/donut.c)（223–244 行）不同：Donut 只看 `SizeOfRawData` 且未处理下一节截断。两者对同一 RVA 可能给不同结论。

### 3.2 overlay 分支

源码 [pefile.py:6522–6541](../上游原文/pefile/pefile.py#L6522-L6541)：

```python
6529:         s = self.get_section_by_rva(rva)
6530:         if not s:
6531:             # If not found within a section assume it might
6532:             # point to overlay data or otherwise data present
6533:             # but not contained in any section. In those
6535:             if rva < len(self.__data__):
6536:                 return rva
6538:             msg = f"data at RVA {rva:#x} can't be fetched"
6539:             raise PEFormatError(msg)
6541:         return s.get_offset_from_rva(rva)
```

- 6529：先按当前节范围查；若未命中，把 `rva < len(data)` 的地址当 overlay（原始文件尾部附加数据）直接返回同一数值。
- 6538–6539：越界时抛 `PEFormatError`，大部分调用点把它转为 `__warnings__`。
- 解析含义：pefile 的“可读取”是文件视角；内存加载器通常只从节表映射内容，overlay 不在映像里。

## 4. 目录分派与导出目录解析

### 4.1 `parse_data_directories`

源码 [pefile.py:3802–3900](../上游原文/pefile/pefile.py#L3802-L3900) 的 `directory_parsing` 元组：

```python
3838:         directory_parsing = (
3839:             ("IMAGE_DIRECTORY_ENTRY_EXPORT", self.parse_export_directory),
3840:             ("IMAGE_DIRECTORY_ENTRY_IMPORT", self.parse_import_directory),
3842:             ("IMAGE_DIRECTORY_ENTRY_EXCEPTION", self.parse_exceptions_directory),
3843:             # IMAGE_DIRECTORY_ENTRY_SECURITY not processed
3844:             ("IMAGE_DIRECTORY_ENTRY_BASERELOC", self.parse_relocations_directory),
3846:             # IMAGE_DIRECTORY_ENTRY_COPYRIGHT not processed
3847:             # IMAGE_DIRECTORY_ENTRY_GLOBALPTR not processed
3848:             ("IMAGE_DIRECTORY_ENTRY_TLS", self.parse_directory_tls),
3849:             ("IMAGE_DIRECTORY_ENTRY_LOAD_CONFIG", self.parse_directory_load_config),
3850:             ("IMAGE_DIRECTORY_ENTRY_BOUND_IMPORT", self.parse_directory_bound_imports),
3851:             # IMAGE_DIRECTORY_ENTRY_IAT not processed
3852:             ("IMAGE_DIRECTORY_ENTRY_DELAY_IMPORT", self.parse_delay_import_directory),
3853:             # IMAGE_DIRECTORY_ENTRY_COM_DESCRIPTOR not processed
3854:             # IMAGE_DIRECTORY_ENTRY_RESERVED not processed
3855:         )
```

- 每项以目录名和方法成对出现；只解析 `VirtualAddress != 0` 的项，解析函数捕获 `PEFormatError` 并追加告警。
- Security/Copyright/GlobalPtr/IAT/COM descriptor 未处理，对应规范中的证书文件偏移、全局引用等结构不由 pefile 自动分解；本专题需要的 .NET COM descriptor 由 pe_to_shellcode 的转换器自行检查。
- `directories=[...]` 参数支持只解析部分目录，`relocate_image` 内部就是这样按需触发重定位目录。

### 4.2 `parse_export_directory` 的数组上限

源码 [pefile.py:5492–5572](../上游原文/pefile/pefile.py#L5492-L5572)：

```python
5519:         # We keep track of the bytes left in the file and use it to set a upper
5522:         def length_until_eof(rva):
5523:             return len(self.__data__) - self.get_offset_from_rva(rva)
5526:             address_of_names = self.get_data(
5527:                 export_dir.AddressOfNames,
5528:                 min(
5529:                     length_until_eof(export_dir.AddressOfNames),
5530:                     export_dir.NumberOfNames * 4,
5531:                 ),
5532:             )
5540:             address_of_functions = self.get_data(
5541:                 export_dir.AddressOfFunctions,
5544:                     export_dir.NumberOfFunctions * 4,
5546:             )
5555:         max_failed_entries_before_giving_up = 10
```

- 5522–5530：三个导出数组的读取长度被“距文件末尾剩余字节”与“数量 × 4”共同限制，防止伪造 `NumberOfNames/Functions` 造成超大分配。
- 5555：源码定义 `max_failed_entries_before_giving_up = 10`，作为处理坏导出项时的放弃上限常量。
- [pefile.py:5492–5751](../上游原文/pefile/pefile.py#L5492-L5751)：先遍历名称项，再对没有名称的序号项遍历 `AddressOfFunctions`（5674–5736 行）；两处均在函数地址落入 `[rva, rva + size)` 时把字符串地址记为 `forwarder`（5589–5598、5702–5709 行）。转发器判定依赖规范对导出目录地址区间的定义，是区分“代码 RVA”与“字符串 RVA”的关键。

## 5. 重定位、延迟导入与 TLS 的对照要点

- 重定位解析：[parse_image_base_relocation_list](../上游原文/pefile/pefile.py#L4388-L4443) 读取块头 `VirtualAddress/SizeOfBlock`，拆 `Offset:12/Type:4`；对 `SizeOfBlock==0` 停止，对越界块记 warning。应用阶段 [relocate_image](../上游原文/pefile/pefile.py#L7555-L7635) 按 `newBase - oldBase` 修正 HIGH/LOW/HIGHLOW/HIGHADJ/DIR64，HIGHADJ 额外吃掉低 16 位条目；目标 RVA 无文件数据支撑时记告警并跳过。
- 延迟导入：[parse_delay_import_directory](../上游原文/pefile/pefile.py#L5768-L5874) 对全零 `grAttrs` 的 i386 旧式描述符调用 `normalize_import_va`（[5757–5766](../上游原文/pefile/pefile.py#L5757-L5766)），把落在映像地址区间内的 VA 归一为 RVA；其余按指针解析，错误超过 5 个停止。Donut 的延迟导入循环不检查 `grAttrs`，只按 `DllNameRVA` 走，这是二者对平台/版本差异假设不同之处。
- TLS：[parse_directory_tls](../上游原文/pefile/pefile.py#L4109-L4135) 只做结构解析，把 `AddressOfCallBacks` 等保存；真正“在入口前调用回调”的动作在 Donut [RunPE](../上游原文/donut/loader/inmem_pe.c#L480-L504) 与 pe_to_shellcode [run_tls_callbacks](../上游原文/pe_to_shellcode/loader_v2/peloader.cpp#L117-L134) 中发生，且二者的回调地址都依赖重定位后的绝对 VA。

## 6. 小结

- 规范给出字段与目录边界；pefile 提供可执行的容错读法和可见告警；加载器实现决定哪些字段真的被消费。
- 本注释所有源码行为来自静态阅读，未运行 pefile 或加载样本，本机无实测。

## 7. 出处与许可

- [erocarrera/pefile](https://github.com/erocarrera/pefile)，提交 `a69af8e7e7474232b70416909fd6bc6a40207df7`，MIT，取得日期 2026-12-20。
- [MicrosoftDocs/win32](https://github.com/MicrosoftDocs/win32)，提交 `bc82a65f74ef2c4f2f44a3d7db5f7cfebfdc3583`，CC BY 4.0，取得日期 2026-12-20。
- [TheWover/donut](https://github.com/TheWover/donut)，提交 `47758d787209dd1744f58c140102ac91b649df16`，BSD 3-Clause，取得日期 2026-12-20。
- [hasherezade/pe_to_shellcode](https://github.com/hasherezade/pe_to_shellcode)，提交 `49ba145dac7761c63563617db8d54cde39e4149d`，BSD 2-Clause，取得日期 2026-12-20。
