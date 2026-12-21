# 注释 04：符号空间、ISF 符号表、对象模型与插件渲染

本注释静态阅读 Volatility3 v2.28.2 的符号与对象层：`BaseSymbolTableInterface` 与 `SymbolSpaceInterface` 的基础约定；`SymbolSpace` 的有序表集合、缓存、自由表名、版本校验器、`UnresolvedTemplate`、弱解析 `_weak_resolve`、迭代解析 `_iterative_resolve`、`get_type`/`get_symbol`/`_subresolve`/`get_enumeration` 及 64 位判断；`IntermediateSymbolTable` 的构造流程（资源打开、JSON 解析、Schema 校验、格式版本选择、最低支持/弃用告警、配置写入）、`_closest_version`、`file_symbol_url` 搜索与 zip 内 `jar:file:` 地址、`create` 注册表名；`Version2Format.get_type` 与 `Version8Format` 的匿名成员扁平化；`ObjectInterface` 的 `_vol`、只读 `vol`、符号表名解析；`Template` 的构造、`vol`、`children`、`clone`、`update_vol`；`objects` 模块的字节与值互转、浮点长度检查；`Pointer` 的掩码、原始读取、`dereference` 缓存；`AggregateType` 的 `VolTemplateProxy` 与成员元数据；`PluginInterface` 的构造自校验与 `run` 抽象；`construct_plugin` 的自动魔法、需求检查、插件构造与 open 方法注入；`TreeGrid` 的列校验、行结构、名称清理与 `populate`；`TreeGrid.visit`/`_visit` 的深度优先遍历；`JsonRenderer` 的类型渲染、`__children` 树输出与过滤；`schemas` 的格式定位、哈希缓存、`dwarf2json` 旧版本告警、jsonschema 缺失时放行；`PluginRenameClass` 的弃用转发。

固定上游：

- `volatilityfoundation/volatility3`，标签 `v2.28.2`，提交 `881e970121c16f0932fb9d16fbd5fb258cbcbf75`，许可 Volatility Software License 1.0（根目录 `LICENSE.txt`），取得日期 2026-12-21。

原文件（路径相对仓库根，原文在 [`../上游原文/Volatility3-v2.28.2/`](../上游原文/Volatility3-v2.28.2/LICENSE.txt) 下同名位置）：

- `volatility3/framework/interfaces/symbols.py`（本页节选）
- `volatility3/framework/symbols/__init__.py`（本页节选）
- `volatility3/framework/symbols/intermed.py`（本页节选）
- `volatility3/framework/interfaces/objects.py`（本页节选）
- `volatility3/framework/objects/__init__.py`（本页节选）
- `volatility3/framework/interfaces/plugins.py`（本页节选）
- `volatility3/framework/plugins/__init__.py`（本页节选）
- `volatility3/framework/renderers/__init__.py`（本页节选）
- `volatility3/cli/text_renderer.py`（本页节选）
- `volatility3/schemas/__init__.py`（本页节选）
- `volatility3/framework/deprecation.py`（本页节选）

对应主文章节：第 6 章（符号空间、ISF 与符号定位）、第 7 章（对象模型、模板与读取）、第 8 章（插件体系、渲染器与输出）、第 13 章（工程接口与插件契约）。

说明：代码块为上游原文逐行节选（已去掉行尾回车符），未改动代码字符；中文说明写在代码块后的条目里。行号均指固定提交中 `Volatility3-v2.28.2/` 下的原文件行号，不是本页行号。上游含遗留标记注释的行（`intermed.py` L31、L342、L354、L361、L399、L432、L607、L702；`interfaces/symbols.py` L315；`interfaces/objects.py` L162；`cli/text_renderer.py` L419、L420 等）未被节选；正文提及处仅作文字说明。全部判断来自静态阅读，未安装、导入或运行 Volatility3、任何符号表创建、对象构造、插件、渲染器或 Schema 校验。

---

## 1. 符号表基础接口：表名、原表、类型

原文件 `volatility3/framework/interfaces/symbols.py` L76-171：

```python
class BaseSymbolTableInterface:
    """The base interface, inherited by both NativeTables and SymbolTables.

    native_types is a NativeTableInterface used for native types for the particular loaded symbol table
    table_mapping allows tables referenced by symbols to be remapped to a different table name if necessary

    Note: table_mapping is a rarely used feature (since symbol tables are typically self-contained)
    """

    def __init__(
        self,
        name: str,
        native_types: "NativeTableInterface",
        table_mapping: Optional[Dict[str, str]] = None,
        class_types: Optional[Mapping[str, Type[objects.ObjectInterface]]] = None,
    ) -> None:
        """

        Args:
            name: Name of the symbol table
            native_types: The native symbol table used to resolve any base/native types
            table_mapping: A dictionary mapping names of tables (which when present within the table will be changed to the mapped table)
            class_types: A dictionary of types and classes that should be instantiated instead of Struct to construct them
        """
        self.name = name
        if table_mapping is None:
            table_mapping = {}
        self.table_mapping = table_mapping
        self._native_types = native_types
        self._sort_symbols: List[Tuple[int, str]] = []

        # Set any provisioned class_types
        if class_types:
            for class_type in class_types:
                self.set_type_class(class_type, class_types[class_type])

    # ## Required Symbol functions

    def get_symbol(self, name: str) -> SymbolInterface:
        """Resolves a symbol name into a symbol object.

        If the symbol isn't found, it raises a SymbolError exception
        """
        raise NotImplementedError(
            "Abstract property get_symbol not implemented by subclass."
        )

    @property
    def symbols(self) -> Iterable[str]:
        """Returns an iterable of the available symbol names."""
        raise NotImplementedError(
            "Abstract property symbols not implemented by subclass."
        )

    # ## Required Type functions

    @property
    def types(self) -> Iterable[str]:
        """Returns an iterable of the available symbol type names."""
        raise NotImplementedError(
            "Abstract property types not implemented by subclass."
        )

    def get_type(self, name: str) -> objects.Template:
        """Resolves a symbol name into an object template.

        If the symbol isn't found it raises a SymbolError exception
        """
        raise NotImplementedError(
            "Abstract method get_type not implemented by subclass."
        )

    # ## Required Symbol enumeration functions

    @property
    def enumerations(self) -> Iterable[Any]:
        """Returns an iterable of the available enumerations."""
        raise NotImplementedError(
            "Abstract property enumerations not implemented by subclass."
        )

    # ## Native Type Handler

    @property
    def natives(self) -> "NativeTableInterface":
        """Returns None or a NativeTable for handling space specific native
        types."""
        return self._native_types

    @natives.setter
    def natives(self, value: "NativeTableInterface") -> None:
        """Checks the natives value and then applies it internally.

        WARNING: This allows changing the underlying size of all the other types referenced in the SymbolTable
        """
        self._native_types = value
```

要点：

1. `BaseSymbolTableInterface` 是所有符号表（原生表与 ISF 用户表）的共同基类。构造参数 `name` 是表名（在符号空间中以 `表名!符号名` 的形式被引用）；`native_types` 指向原生类型表，用来解析 `base_types` 与基础类型；`table_mapping` 是可选字典，把表中引用到的其它表名映射到上下文中的表名（文档注释说明该特性较少使用，因为符号表通常自包含）；`class_types` 是可选映射，允许为某些类型名指定 `ObjectInterface` 子类替代默认的结构体类，构造时逐个调用 `set_type_class`。
2. `self._sort_symbols` 初始化为空列表，供后续按地址定位符号时缓存排序结果（见第 2 节）。`get_symbol`、`symbols`、`types`、`get_type`、`enumerations`、`set_type_class`、`get_type_class`、`del_type_class` 都在基类抛 `NotImplementedError`，说明具体表（ISF 的 `ISFormatTable` 各版本或原生表）必须实现这些基本操作。
3. `natives` 属性返回 `self._native_types`；其 setter 只做赋值，但文档警告替换原生表会改变符号表中所有其它类型所引用类型的大小，因此调用者需要谨慎。`clear_symbol_cache` 的基类实现是空函数，供子类覆盖以清空符号缓存。

## 2. 符号表的便利方法：类覆盖、按类型与按地址检索

原文件 `volatility3/framework/interfaces/symbols.py` L175-251：

```python
    def set_type_class(self, name: str, clazz: Type[objects.ObjectInterface]) -> None:
        """Overrides the object class for a specific Symbol type.

        Name *must* be present in self.types

        Args:
            name: The name of the type to override the class for
            clazz: The actual class to override for the provided type name
        """
        raise NotImplementedError("Abstract method set_type_class not implemented yet.")

    def optional_set_type_class(
        self, name: str, clazz: Type[objects.ObjectInterface]
    ) -> bool:
        """Calls the set_type_class function but does not throw an exception.
        Returns whether setting the type class was successful.
        Args:
            name: The name of the type to override the class for
            clazz: The actual class to override for the provided type name
        """
        try:
            self.set_type_class(name, clazz)

            return True
        except ValueError:
            return False

    def get_type_class(self, name: str) -> Type[objects.ObjectInterface]:
        """Returns the class associated with a Symbol type."""
        raise NotImplementedError("Abstract method get_type_class not implemented yet.")

    def del_type_class(self, name: str) -> None:
        """Removes the associated class override for a specific Symbol type."""
        raise NotImplementedError("Abstract method del_type_class not implemented yet.")

    # ## Convenience functions for location symbols

    def get_symbol_type(self, name: str) -> Optional[objects.Template]:
        """Resolves a symbol name into a symbol and then resolves the symbol's
        type."""
        type_name = self.get_symbol(name).type_name
        if type_name is None:
            return None
        return self.get_type(type_name)

    def get_symbols_by_type(self, type_name: str) -> Iterable[str]:
        """Returns the name of all symbols in this table that have type
        matching type_name."""
        for symbol_name in self.symbols:
            # This allows for searching with and without the table name (in case multiple tables contain
            # the same symbol name and we've not specifically been told which one)
            symbol = self.get_symbol(symbol_name)
            if symbol.type_name is not None and (
                symbol.type_name == type_name
                or (symbol.type_name.endswith(constants.BANG + type_name))
            ):
                yield symbol.name

    def get_symbols_by_location(self, offset: int, size: int = 0) -> Iterable[str]:
        """Returns the name of all symbols in this table that live at a
        particular offset."""
        if size < 0:
            raise ValueError("Size must be strictly non-negative")
        if not self._sort_symbols:
            self._sort_symbols = sorted(
                [(self.get_symbol(sn).address, sn) for sn in self.symbols]
            )
        sort_symbols = self._sort_symbols
        result = bisect.bisect_left(sort_symbols, (offset, ""))
        while result < len(sort_symbols) and (
            sort_symbols[result][0] >= offset
            and sort_symbols[result][0] <= offset + size
        ):
            yield sort_symbols[result][1]
            result += 1

    def clear_symbol_cache(self) -> None:
```

要点：

1. `set_type_class(name, clazz)` 约定“名称必须已存在于 `self.types`”，否则子类通常抛 `ValueError`；`optional_set_type_class` 在内部捕获 `ValueError` 并返回 `False`，不中断调用者。`get_type_class` 返回当前绑定到该类型名的类，`del_type_class` 移除覆盖。
2. `get_symbol_type(name)` 先取符号对象的 `type_name`，为空返回 `None`，否则到同一符号表 `get_type` 解析类型模板；它依赖 `get_symbol` 在符号不存在时抛 `SymbolError`，不会吞掉异常。
3. `get_symbols_by_type(type_name)` 遍历 `self.symbols`，同时接受完全相等的 `type_name` 或 `endswith("!" + type_name)` 的 `type_name`，因此调用者既可以传 `表名!类型名` 也可以只传 `类型名`；它产出的是 `symbol.name`（不重复附加表名前缀）。
4. `get_symbols_by_location(offset, size=0)` 接受负的 `size` 时抛 `ValueError`。它首次调用时把 `(地址, 符号名)` 列表排序后缓存在 `_sort_symbols`（只有当前表为空时才构建）；随后用 `bisect.bisect_left(sort_symbols, (offset, ""))` 定位第一个地址不小于 `offset` 的项，再从该位置向后迭代，条件是 `地址 >= offset` 且 `地址 <= offset + size`。因为是排序数组，一旦地址超过上界循环终止；`size=0` 时只返回恰好位于 `offset` 的符号（若存在）。
5. `clear_symbol_cache` 在基类为空实现，供 `SymbolSpace.clear_symbol_cache` 统一调用。

## 3. `SymbolSpace`：有序表集合、缓存与表名分配

原文件 `volatility3/framework/symbols/__init__.py` L40-126：

```python
class SymbolSpace(interfaces.symbols.SymbolSpaceInterface):
    """Handles an ordered collection of SymbolTables.

    This collection is ordered so that resolution of symbols can proceed
    down through the ranks if a namespace isn't specified.
    """

    def __init__(self) -> None:
        super().__init__()
        self._dict: Dict[str, interfaces.symbols.BaseSymbolTableInterface] = (
            collections.OrderedDict()
        )
        # Permanently cache all resolved symbols
        self._resolved: Dict[str, interfaces.objects.Template] = {}
        self._resolved_symbols: Dict[str, interfaces.objects.Template] = {}

    def clear_symbol_cache(self, table_name: Optional[str] = None) -> None:
        """Clears the symbol cache for the specified table name. If no table
        name is specified, the caches of all symbol tables are cleared."""
        table_list: List[interfaces.symbols.BaseSymbolTableInterface] = []
        if table_name is None:
            table_list = list(self._dict.values())
        else:
            table_list.append(self._dict[table_name])
        for table in table_list:
            table.clear_symbol_cache()

    def free_table_name(self, prefix: str = "layer") -> str:
        """Returns an unused table name to ensure no collision occurs when
        inserting a symbol table."""
        count = 1
        while prefix + str(count) in self:
            count += 1
        return prefix + str(count)

    ### Symbol functions

    def get_symbols_by_type(self, type_name: str) -> Iterable[str]:
        """Returns all symbols based on the type of the symbol."""
        for table in self._dict:
            for symbol_name in self._dict[table].get_symbols_by_type(type_name):
                yield table + constants.BANG + symbol_name

    def get_symbols_by_location(
        self, offset: int, size: int = 0, table_name: Optional[str] = None
    ) -> Iterable[str]:
        """Returns all symbols that exist at a specific relative address."""
        table_list: Iterable[interfaces.symbols.BaseSymbolTableInterface] = (
            self._dict.values()
        )
        if table_name is not None:
            if table_name in self._dict:
                table_list = [self._dict[table_name]]
            else:
                table_list = []
        for table in table_list:
            for symbol_name in table.get_symbols_by_location(offset=offset, size=size):
                yield table.name + constants.BANG + symbol_name

    ### Space functions

    def __len__(self) -> int:
        """Returns the number of tables within the space."""
        return len(self._dict)

    def __getitem__(self, i: str) -> Any:
        """Returns a specific table from the space."""
        return self._dict[i]

    def __iter__(self) -> Iterator[str]:
        """Iterates through all available tables in the symbol space."""
        return iter(self._dict)

    def append(self, value: interfaces.symbols.BaseSymbolTableInterface) -> None:
        """Adds a symbol_list to the end of the space."""
        if not isinstance(value, interfaces.symbols.BaseSymbolTableInterface):
            raise TypeError(value)
        if value.name in self._dict:
            self.remove(value.name)
        self._dict[value.name] = value

    def remove(self, key: str) -> None:
        """Removes a named symbol_list from the space."""
        # Reset the resolved list, since we're removing some symbols
        self._resolved = {}
        del self._dict[key]

```

要点：

1. `SymbolSpace` 继承 `SymbolSpaceInterface`（`Mapping` 抽象），内部用 `collections.OrderedDict` 保存“表名 → 符号表”。顶部两个缓存：`_resolved` 保存解析后的类型 `Template`（键为带表名的完整类型名），`_resolved_symbols` 保存按符号名缓存的“已子解析”模板。注释写“Permanently cache all resolved symbols”，说明解析结果在表集合不变化时复用。
2. `clear_symbol_cache(table_name=None)` 若未指定表名则清空所有表各自的缓存，否则只清指定表；但不会清空 `SymbolSpace` 自己的 `_resolved`/`_resolved_symbols`（这两个在 `remove` 时才重置）。`free_table_name(prefix="layer")` 从 `prefix+"1"` 开始检查 `in self`，找到第一个不存在的名字返回；因此若已有 `layer1`、`layer2`，返回 `layer3`。
3. `get_symbols_by_type` 遍历所有表并把结果前缀为 `表名!`；`get_symbols_by_location` 可选择只查某个 `table_name`，不存在时使用空列表而不是抛错，结果同样加表名前缀。
4. 映射协议：`__len__` 表数量，`__getitem__` 按表名取表，`__iter__` 遍历表名。`append(value)` 先做类型检查（非 `BaseSymbolTableInterface` 抛 `TypeError`），若同名表已存在则先 `remove(value.name)` 再插入到有序字典末尾（相当于替换并移到末尾）。`remove(key)` 会先清空 `_resolved`（注释说明移除表后解析结果可能失效），再从字典删除；它不清理 `_resolved_symbols`，这一点在静态阅读时值得留意。

## 4. `verify_table_versions`：按生产者与时间校验表

原文件 `volatility3/framework/symbols/__init__.py` L127-161：

```python
    def verify_table_versions(
        self,
        producer: str,
        validator: Callable[[Optional[Tuple], Optional[datetime.datetime]], bool],
        tables: Optional[List[str]] = None,
    ) -> bool:
        """Verifies the producer metadata and version of tables

        Args:
            producer: String name of a table producer to have validation performed
            validator: callable that takes an optional version and an optional datetime that returns False if table is invalid

        Returns:
            False if an invalid table was found or True if no invalid table was found
        """
        if tables is None:
            tables = self._dict.keys()
        for table_name in tables:
            table = self._dict[table_name]
            if not table.producer:
                vollog.debug(
                    f"Symbol table {table_name} could not be validated because no producer metadata was found"
                )
                continue
            if table.producer.name == producer:
                # Run the verification
                if not validator(
                    table.producer.version,
                    table.producer.datetime,
                ):
                    vollog.debug(f"Symbol table {table_name} does not pass validator")
                    return False
            else:
                continue
        return True
```

要点：

1. `verify_table_versions(producer, validator, tables=None)` 对所有表（或 `tables` 指定的表名列表）逐一检查：若表没有 `producer` 元数据，仅记录调试日志并跳过；若表的生产者名称等于传入的 `producer`，则调用 `validator(table.producer.version, table.producer.datetime)`，返回 `False` 时立即整体返回 `False`；生产者名称不匹配的表跳过。
2. 由于只有匹配名称的表才验证，没有生产者信息的表不会使验证失败；全部通过或没有匹配项时返回 `True`。该机制把“表由谁生成、版本与时间是否可接受”交给上层策略（例如自动魔法对 PDB 扫描或符号缓存的版本兼容检查），符号空间本身不判断日期或版本。
3. 这里只读 `table.producer` 属性；若表实现返回的 `ProducerMetadata` 缺字段，验证器的容错由调用方提供。

## 5. `UnresolvedTemplate` 与弱解析、迭代解析

原文件 `volatility3/framework/symbols/__init__.py` L165-244：

```python
    class UnresolvedTemplate(objects.templates.ReferenceTemplate):
        """Class to highlight when missing symbols are present.

        This class is identical to a reference template, but differentiable by its classname.
        It will output a debug log to indicate when it has been instantiated and with what name.

        This class is designed to be output ONLY as part of the SymbolSpace resolution system.
        Individual SymbolTables that cannot resolve a symbol should still return a SymbolError to
        indicate this failure in resolution.
        """

        def __init__(self, type_name: str, **kwargs) -> None:
            vollog.debug(f"Unresolved reference: {type_name}")
            super().__init__(type_name=type_name, **kwargs)

    def _weak_resolve(
        self, resolve_type: SymbolType, name: str
    ) -> SymbolSpaceReturnType:
        """Takes a symbol name and resolves it with ReferentialTemplates."""
        if resolve_type == SymbolType.TYPE:
            get_function = "get_type"
        elif resolve_type == SymbolType.SYMBOL:
            get_function = "get_symbol"
        elif resolve_type == SymbolType.ENUM:
            get_function = "get_enumeration"
        else:
            raise TypeError("Weak_resolve called without a proper SymbolType")

        name_array = name.split(constants.BANG)
        if len(name_array) == 2:
            table_name = name_array[0]
            component_name = name_array[1]
            try:
                return getattr(self._dict[table_name], get_function)(component_name)
            except KeyError as e:
                raise exceptions.SymbolError(
                    component_name,
                    table_name,
                    f"Type {name} references missing Type/Symbol/Enum: {e}",
                )
        raise exceptions.SymbolError(name, None, f"Malformed name: {name}")

    def _iterative_resolve(self, traverse_list):
        """Iteratively resolves a type, populating linked child
        ReferenceTemplates with their properly resolved counterparts."""
        replacements = set()
        # Whole Symbols that still need traversing
        while traverse_list:
            template_traverse_list, traverse_list = (
                [self._resolved[traverse_list[0]]],
                traverse_list[1:],
            )
            # Traverse a single symbol looking for any ReferenceTemplate objects
            while template_traverse_list:
                traverser, template_traverse_list = (
                    template_traverse_list[0],
                    template_traverse_list[1:],
                )
                for child in traverser.children:
                    if isinstance(child, objects.templates.ReferenceTemplate):
                        # If we haven't seen it before, subresolve it and also add it
                        # to the "symbols that still need traversing" list
                        if child.vol.type_name not in self._resolved:
                            traverse_list.append(child.vol.type_name)
                            try:
                                self._resolved[child.vol.type_name] = (
                                    self._weak_resolve(
                                        SymbolType.TYPE, child.vol.type_name
                                    )
                                )
                            except exceptions.SymbolError:
                                self._resolved[child.vol.type_name] = (
                                    self.UnresolvedTemplate(child.vol.type_name)
                                )
                        # Stash the replacement
                        replacements.add((traverser, child))
                    elif child.children:
                        template_traverse_list.append(child)
        for parent, child in replacements:
            parent.replace_child(child, self._resolved[child.vol.type_name])
```

要点：

1. `UnresolvedTemplate` 继承 `ReferenceTemplate`，仅通过类名区分“未解析引用”并记录调试日志。它只应由 `SymbolSpace` 的解析系统产出：单个表在无法解析符号时仍应抛 `SymbolError`，而不是返回 `UnresolvedTemplate`。
2. `_weak_resolve(resolve_type, name)` 根据 `SymbolType` 选择 `get_type`、`get_symbol` 或 `get_enumeration`，要求名字必须包含 `!` 分成两段（表名与成员名）；只接受恰好两段，否则抛 `SymbolError("Malformed name")`。若表名不存在，捕获 `KeyError` 并转成 `SymbolError` 说明引用了缺失的类型/符号/枚举。
3. `_iterative_resolve(traverse_list)` 处理“类型模板里嵌套引用模板”的场景：对每个待遍历模板，遍历其 `children`；遇到 `ReferenceTemplate` 子节点时，如果该子节点类型尚未在 `_resolved` 中，则加入待遍历列表并调用 `_weak_resolve(SymbolType.TYPE, ...)`，解析失败时存入 `UnresolvedTemplate`；同时记录 `(遍历节点, 子节点)` 替换对。若子节点不是引用模板但有自己的 `children`，把它加入本轮的遍历栈。最后统一对所有替换对执行 `parent.replace_child(child, resolved)`。这一流程即使用深度优先方式逐层发现引用并替换，能把普通结构体成员中的引用链全部展开，也能在遇到缺失类型时以 `UnresolvedTemplate` 占位而不是无限重试（`_resolved` 已记录后不会再次解析）。
4. 遍历列表在一次处理中会不断追加新发现的类型名；由于 `_resolved` 先写入再入队，循环必然终止。

## 6. `get_type`、`get_symbol`、`_subresolve`、`get_enumeration` 与 64 位判断

原文件 `volatility3/framework/symbols/__init__.py` L246-305 与 L339-349：

```python
    def get_type(self, type_name: str) -> interfaces.objects.Template:
        """Takes a symbol name and resolves it.

        This method ensures that all referenced templates (including
        self-referential templates) are satisfied as ObjectTemplates
        """
        # Traverse down any resolutions
        if type_name not in self._resolved:
            self._resolved[type_name] = self._weak_resolve(SymbolType.TYPE, type_name)  # type: ignore
            self._iterative_resolve([type_name])
        if isinstance(self._resolved[type_name], objects.templates.ReferenceTemplate):
            table_name = None
            index = type_name.find(constants.BANG)
            if index > 0:
                table_name, type_name = type_name[:index], type_name[index + 1 :]
            raise exceptions.SymbolError(
                type_name, table_name, f"Unresolvable symbol requested: {type_name}"
            )
        return self._resolved[type_name]

    def get_symbol(self, symbol_name: str) -> interfaces.symbols.SymbolInterface:
        """Look-up a symbol name across all the contained symbol spaces."""
        retval = self._weak_resolve(SymbolType.SYMBOL, symbol_name)
        if symbol_name not in self._resolved_symbols and retval.type is not None:
            self._resolved_symbols[symbol_name] = self._subresolve(retval.type)
        if not isinstance(retval, interfaces.symbols.SymbolInterface):
            table_name = None
            index = symbol_name.find(constants.BANG)
            if index > 0:
                table_name, symbol_name = symbol_name[:index], symbol_name[index + 1 :]
            raise exceptions.SymbolError(
                symbol_name, table_name, f"Unresolvable Symbol: {symbol_name}"
            )
        return retval

    def _subresolve(
        self, object_template: interfaces.objects.Template
    ) -> interfaces.objects.Template:
        """Ensure an ObjectTemplate doesn't contain any ReferenceTemplates"""
        for child in object_template.children:
            if isinstance(child, objects.templates.ReferenceTemplate):
                new_child = self.get_type(child.vol.type_name)
            else:
                new_child = self._subresolve(child)
            object_template.replace_child(old_child=child, new_child=new_child)
        return object_template

    def get_enumeration(self, enum_name: str) -> interfaces.objects.Template:
        """Look-up a set of enumeration choices from a specific symbol
        table."""
        retval = self._weak_resolve(SymbolType.ENUM, enum_name)
        if not isinstance(retval, interfaces.objects.Template):
            table_name = None
            index = enum_name.find(constants.BANG)
            if index > 0:
                table_name, enum_name = enum_name[:index], enum_name[index + 1 :]
            raise exceptions.SymbolError(
                enum_name, table_name, f"Unresolvable Enumeration: {enum_name}"
            )
        return retval
```

```python
def symbol_table_is_64bit(
    context: interfaces.context.ContextInterface, symbol_table_name: str
) -> bool:
    """Returns a boolean as to whether a particular symbol table within a
    context is 64-bit or not."""
    return (
        context.symbol_space.get_type(
            symbol_table_name + constants.BANG + "pointer"
        ).size
        == 8
    )
```

要点：

1. `get_type(type_name)` 若未缓存，先弱解析得到模板并对其调用 `_iterative_resolve([type_name])`；若最终结果仍是 `ReferenceTemplate`（例如解析失败落入 `UnresolvedTemplate`），则拆分表名后抛 `SymbolError("Unresolvable symbol requested: ...")`。因此正常返回的模板中所有引用都应已替换完成。
2. `get_symbol(symbol_name)` 弱解析得到 `SymbolInterface`，若该符号有 `type` 且尚未在 `_resolved_symbols` 中，则对类型调用 `_subresolve` 并把结果缓存——注意它缓存了新子解析的模板，却仍返回原 `SymbolInterface`（静态阅读时不能假定返回的符号对象已替换类型）。若结果不是 `SymbolInterface`，拆表名后抛 `SymbolError`。
3. `_subresolve(object_template)` 递归遍历模板的 `children`：子节点是 `ReferenceTemplate` 时用 `get_type` 解析，否则递归子解析，然后调用 `object_template.replace_child` 替换。与 `_iterative_resolve` 不同，这里依赖 `get_type` 自身完成引用解析，并在每个子树上递归；对于共享模板，替换会反映到模板对象本身。
4. `get_enumeration(enum_name)` 弱解析枚举，不是 `Template` 时抛 `SymbolError`。`symbol_table_is_64bit(context, symbol_table_name)` 读取 `表名!pointer` 类型的大小是否等于 8 字节，用以判断该符号表的地址宽度；如果表内没有 `pointer` 或 `pointer` 尺寸异常会抛异常。

## 7. `IntermediateSymbolTable` 构造：打开、校验、版本选择与配置

原文件 `volatility3/framework/symbols/intermed.py` L83-160：

```python
    def __init__(
        self,
        context: interfaces.context.ContextInterface,
        config_path: str,
        name: str,
        isf_url: str,
        native_types: Optional[interfaces.symbols.NativeTableInterface] = None,
        table_mapping: Optional[Dict[str, str]] = None,
        validate: bool = True,
        class_types: Optional[
            Mapping[str, Type[interfaces.objects.ObjectInterface]]
        ] = None,
        symbol_mask: int = 0,
    ) -> None:
        """Instantiates a SymbolTable based on an IntermediateSymbolFormat JSON file.  This is validated against the
        appropriate schema.  The validation can be disabled by passing validate = False, but this should almost never be
        done.

        Args:
            context: The volatility context for the symbol table
            config_path: The configuration path for the symbol table
            name: The name for the symbol table (this is used in symbols e.g. table!symbol)
            isf_url: The URL pointing to the ISF file location
            native_types: The NativeSymbolTable that contains the native types for this symbol table
            table_mapping: A dictionary linking names referenced in the file with symbol tables in the context
            validate: Determines whether the ISF file will be validated against the appropriate schema
            class_types: A dictionary of type names and classes that override StructType when they are instantiated
            symbol_mask: An address mask used for all returned symbol offsets from this table (a mask of 0 disables masking)
        """
        # Check there are no obvious errors
        # Open the file and test the version
        self._versions = dict((x.version, x) for x in class_subclasses(ISFormatTable))
        with resources.ResourceAccessor().open(isf_url) as fp:
            reader = codecs.getreader("utf-8")
            json_object = json.load(reader(fp))  # type: ignore

        # Validation is expensive, but we cache to store the hashes of successfully validated json objects
        if validate and not schemas.validate(json_object):
            raise exceptions.SymbolSpaceError(
                f"File does not pass version validation: {isf_url}"
            )

        metadata = json_object.get("metadata", None)

        if not metadata:
            raise exceptions.SymbolSpaceError(
                f"Invalid ISF file attempted to be parsed: {isf_url}"
            )

        # Determine the delegate or throw an exception
        self._delegate = self._closest_version(
            metadata.get("format", "0.0.0"), self._versions
        )(context, config_path, name, json_object, native_types, table_mapping)
        if self._delegate.version < constants.ISF_MINIMUM_SUPPORTED:
            raise RuntimeError(
                "ISF version {} is no longer supported: {}".format(
                    metadata.get("format", "0.0.0"), isf_url
                )
            )
        elif self._delegate.version < constants.ISF_MINIMUM_DEPRECATED:
            vollog.warning(
                f"ISF version {metadata.get('format', '0.0.0')} has been deprecated: {isf_url}"
            )

        # Inherit
        super().__init__(
            context,
            config_path,
            name,
            native_types or self._delegate.natives,
            table_mapping=table_mapping,
            class_types=class_types,
        )

        # Since we've been created with parameters, ensure our config is populated likewise
        self.config["isf_url"] = isf_url
        self.config["symbol_mask"] = symbol_mask

```

要点：

1. 构造参数：上下文、配置路径、表名、`isf_url`、可选原生类型表、可选表映射、是否校验 `validate=True`、类覆盖、`symbol_mask`（对所有符号地址应用掩码，0 表示禁用）。注释明确说明校验可关闭但“几乎不应关闭”。
2. 第一步用 `class_subclasses(ISFormatTable)` 生成 `{版本元组: 格式处理类}` 映射，然后通过 `ResourceAccessor().open(isf_url)` 打开资源（该访问器支持文件、HTTP(S)、jar 等协议，行为见注释 03），以 UTF-8 文本读取并用 `json.load` 解析。
3. 若 `validate` 为真且 `schemas.validate(json_object)` 返回假，抛 `SymbolSpaceError("File does not pass version validation")`；随后要求 JSON 含 `metadata`，否则抛 `SymbolSpaceError("Invalid ISF file attempted to be parsed")`。
4. 从 `metadata.format` 取版本（默认 `"0.0.0"`），用 `_closest_version` 选择委托类，并传入 `context/config_path/name/json_object/native_types/table_mapping` 构造 `_delegate`。若 `_delegate.version < ISF_MINIMUM_SUPPORTED` 抛 `RuntimeError`；若小于 `ISF_MINIMUM_DEPRECATED` 则记录弃用警告。注意这里的 `_delegate.version` 是格式处理类的类属性版本，而不是 JSON 中声明的版本号；两者通过 `_closest_version` 的匹配规则对应。
5. 之后调用父类 `BaseSymbolTableInterface` 风格（实际 `IntermediateSymbolTable` 的基类链）初始化，把 `isf_url` 与 `symbol_mask` 写入 `self.config`，供后续 `get_symbol` 读取掩码。`native_types` 未提供时使用 `self._delegate.natives` 属性。该属性来自委托；委托对象的原生表来自 ISF 的 `base_types`。

## 8. `_closest_version`、委托函数与 `file_symbol_url`

原文件 `volatility3/framework/symbols/intermed.py` L161-254：

```python
    @staticmethod
    def _closest_version(
        version: str, versions: Dict[Tuple[int, int, int], Type["ISFormatTable"]]
    ) -> Type["ISFormatTable"]:
        """Determines the highest suitable handler for specified version
        format.

        An interface version such as Major.Minor.Patch means that Major
        of the provider must be equal to that of the consumer, and the
        provider (the JSON in this instance) must have a greater minor
        (indicating that only additive changes have been made) than
        the consumer (in this case, the file reader).
        """
        major, minor, patch = (int(x) for x in version.split("."))
        supported_versions = [x for x in versions if x[0] == major and x[1] >= minor]
        if not supported_versions:
            raise ValueError(
                f"No Intermediate Format interface versions support file interface version: {version}"
            )
        return versions[max(supported_versions)]

    symbols = _construct_delegate_function("symbols", True)
    types = _construct_delegate_function("types", True)
    enumerations = _construct_delegate_function("enumerations", True)
    metadata = _construct_delegate_function("metadata", True)
    producer = _construct_delegate_function("producer", True)
    clear_symbol_cache = _construct_delegate_function("clear_symbol_cache")
    get_type = _construct_delegate_function("get_type")
    get_symbol = _construct_delegate_function("get_symbol")
    get_enumeration = _construct_delegate_function("get_enumeration")
    get_type_class = _construct_delegate_function("get_type_class")
    set_type_class = _construct_delegate_function("set_type_class")
    del_type_class = _construct_delegate_function("del_type_class")

    @classmethod
    def file_symbol_url(
        cls, sub_path: str, filename: Optional[str] = None
    ) -> Generator[str, None, None]:
        """Returns an iterator of appropriate file-scheme symbol URLs that can
        be opened by a ResourceAccessor class.

        Filter reduces the number of results returned to only those URLs
        containing that string
        """

        # Check user-modifiable files first, then compressed ones
        extensions = constants.ISF_EXTENSIONS
        if filename is None:
            filename = "*"
            zip_match = filename
        else:
            # For zipfiles, the path separator is always "/", so we need to change the path
            zip_match = "/".join(os.path.split(filename))

        # Check user symbol directory first, then fallback to the framework's library to allow for overloading
        vollog.log(
            constants.LOGLEVEL_VVVV,
            f"Searching for symbols in {', '.join(symbols.__path__)}",
        )
        for path in symbols.__path__:
            if not os.path.isabs(path):
                path = os.path.abspath(os.path.join(__file__, path))
            for extension in extensions:
                # Hopefully these will not be large lists, otherwise this might be slow
                try:
                    for found in (
                        pathlib.Path(path)
                        .joinpath(sub_path)
                        .resolve()
                        .rglob(filename + extension)
                    ):
                        yield found.as_uri()
                except FileNotFoundError:
                    # If there's no linux symbols, don't cry about it
                    pass

            # Finally try looking in zip files
            for zip_path in (
                pathlib.Path(path).joinpath(sub_path).resolve().rglob(filename + ".zip")
            ):
                # We have a zipfile, so run through it and look for sub files that match the filename
                with zipfile.ZipFile(zip_path) as zfile:
                    for name in zfile.namelist():
                        for extension in extensions:
                            # By ending with an extension (and therefore, not /), we should not return any directories
                            if name.endswith(zip_match + extension) or (
                                zip_match == "*" and name.endswith(extension)
                            ):
                                yield (
                                    "jar:file:"
                                    + str(pathlib.Path(zip_path))
                                    + "!"
                                    + name
                                )
```

要点：

1. `_closest_version(version, versions)` 把版本拆成 `(major, minor, patch)`；候选类是“主版本相同且类支持的 minor 不小于文件声明 minor”的版本，取其中版本最大者。文档解释：主版本必须一致，JSON 提供者的 minor 更大表示只做了向后兼容的增量；如果文件声明 2.1 而实现支持 2.0，则 `2.0` 的类可处理较低 minor 的文件。没有候选时抛 `ValueError`。
2. `symbols`、`types`、`enumerations`、`metadata`、`producer` 用 `_construct_delegate_function(..., True)` 生成属性代理到 `_delegate`；其它方法如 `get_type`、`get_symbol`、`clear_symbol_cache` 等也代理到委托对象。`metadata` 与 `producer` 的第二个参数表示返回属性（property 语义）。
3. `file_symbol_url(sub_path, filename=None)` 是类方法：`constants.ISF_EXTENSIONS` 给出扩展名列表；未指定 `filename` 时搜索 `*`。注释说明先查用户可修改目录，再回退到框架库以支持覆盖；搜索 `symbols.__path__` 下 `sub_path`，对非绝对路径用 `os.path.abspath(os.path.join(__file__, path))` 规范（注意这里拼的是模块文件路径本身，静态上只影响相对路径解析方式，是否按目录展开取决于 `symbols.__path__` 的取值）。
4. 对每个路径与扩展名，用 `pathlib.Path(...).resolve().rglob(filename + extension)` 递归查找并 `yield found.as_uri()`（`file://` 地址）；目录不存在捕获 `FileNotFoundError` 跳过。随后查找 `filename + ".zip"`，用 `zipfile.ZipFile` 枚举成员，匹配以 `zip_match + extension` 结尾的名字（`zip_match` 把主机路径分隔符转换为 `/`；`filename is None` 时匹配任意以扩展名结尾的成员），生成 `"jar:file:" + zip_path + "!" + name` 地址。
5. 因为使用 `rglob(filename + extension)`，当 `filename` 为 `*` 时 `*` 也可匹配子目录中的文件；结果按 `symbols.__path__` 顺序先文件后 zip 产出。该函数只产出 URL，不打开符号内容。

## 9. `IntermediateSymbolTable.create`：查找、命名与注册

原文件 `volatility3/framework/symbols/intermed.py` L256-311：

```python
    @classmethod
    def create(
        cls,
        context: interfaces.context.ContextInterface,
        config_path: str,
        sub_path: str,
        filename: str,
        native_types: Optional[interfaces.symbols.NativeTableInterface] = None,
        table_mapping: Optional[Dict[str, str]] = None,
        class_types: Optional[
            Mapping[str, Type[interfaces.objects.ObjectInterface]]
        ] = None,
        symbol_mask: int = 0,
    ) -> str:
        """Takes a context and loads an intermediate symbol table based on a
        filename.

        Args:
            context: The context that the current plugin is being run within
            config_path: The configuration path for reading/storing configuration information this symbol table may use
            sub_path: The path under a suitable symbol path (defaults to volatility3/symbols and volatility3/framework/symbols) to check
            filename: Basename of the file to find under the sub_path
            native_types: Set of native types, defaults to native types read from the intermediate symbol format file
            table_mapping: a dictionary of table names mentioned within the ISF file, and the tables within the context which they map to
            symbol_mask: An address mask used for all returned symbol offsets from this table (a mask of 0 disables masking)

        Returns:
             the name of the added symbol table
        """
        urls = list(cls.file_symbol_url(sub_path, filename))
        if not urls:
            raise FileNotFoundError(
                f"No symbol files found at provided filename: {filename}",
            )
        table_name = context.symbol_space.free_table_name(filename)
        table = cls(
            context=context,
            config_path=config_path,
            name=table_name,
            isf_url=urls[0],
            native_types=native_types,
            table_mapping=table_mapping,
            class_types=class_types,
            symbol_mask=symbol_mask,
        )
        context.symbol_space.append(table)
        return table_name

    @classmethod
    def get_requirements(cls) -> List[interfaces.configuration.RequirementInterface]:
        return super().get_requirements() + [
            requirements.StringRequirement(
                "isf_url",
                description="JSON file containing the symbols encoded in the Intermediate Symbol Format",
            ),
        ]
```

要点：

1. `create` 收集 `file_symbol_url(sub_path, filename)` 的全部结果；没有任何 URL 时抛 `FileNotFoundError`。之后通过 `context.symbol_space.free_table_name(filename)` 申请不与现有表冲突的表名，并用 `urls[0]` 构造 `IntermediateSymbolTable`。
2. 构造成功后 `context.symbol_space.append(table)` 注册并返回表名。注意这里只使用第一个匹配到的 URL（即搜索顺序中的第一个文件或 zip 成员）；如果同名 ISF 同时存在于用户目录与框架目录，按搜索顺序会优先使用前者，后面的被忽略。
3. 该方法不覆盖已有同名表（表名经 `free_table_name` 加编号更名），因此可能在同一上下文中出现多个来自不同路径的同名表，调用者需根据返回表名使用。
4. `get_requirements` 在基类需求上追加 `isf_url` 字符串需求，用于配置驱动的构造（如插件/自动魔法的需求依赖）。

## 10. `Version2Format.get_type` 与 `Version8Format` 的扁平化

原文件 `volatility3/framework/symbols/intermed.py` L614-651 与 L773-839：

```python
    def get_type(self, type_name: str) -> interfaces.objects.Template:
        """Resolves an individual symbol."""
        if constants.BANG in type_name:
            index = type_name.find(constants.BANG)
            table_name, type_name = type_name[:index], type_name[index + 1 :]
            raise exceptions.SymbolError(
                type_name,
                table_name,
                f"Symbol for a different table requested: {table_name + constants.BANG + type_name}",
            )
        if type_name not in self._json_object["user_types"]:
            # Fall back to the natives table
            if type_name in self.natives.types:
                return self.natives.get_type(self.name + constants.BANG + type_name)
            else:
                raise exceptions.SymbolError(
                    type_name, self.name, f"Unknown symbol: {type_name}"
                )
        curdict = self._json_object["user_types"][type_name]
        members = {}
        for member_name in curdict["fields"]:
            interdict = curdict["fields"][member_name]
            member = (
                interdict["offset"],
                self._interdict_to_template(interdict["type"]),
            )
            members[member_name] = member
        object_class = self.get_type_class(type_name)
        if object_class == objects.AggregateType:
            for clazz in objects.AggregateTypes:
                if objects.AggregateTypes[clazz] == curdict["kind"]:
                    object_class = clazz
        return objects.templates.ObjectTemplate(
            type_name=self.name + constants.BANG + type_name,
            object_class=object_class,
            size=curdict["size"],
            members=members,
        )
```

```python
class Version8Format(Version7Format):
    """Class for storing intermediate debugging data as objects and classes."""

    version = (6, 2, 0)

    def _process_fields(
        self, fields: Dict[str, Dict[str, Any]]
    ) -> Dict[Any, Tuple[int, interfaces.objects.Template]]:
        """For each type field, it walks its tree of subtypes, reducing the hierarchy to just one level.
        It creates a tuple of offset and object templates for each field.
        """
        members = {}
        for new_offset, member_name, member_value in self._reduce_fields(fields):
            member = (new_offset, self._interdict_to_template(member_value["type"]))
            members[member_name] = member
        return members

    def _reduce_fields(
        self, fields: Dict[str, Dict[str, Any]], parent_offset: int = 0
    ) -> Generator[Tuple[int, str, Dict], None, None]:
        """Reduce the fields bringing them one level up. It supports anonymous types such as structs or unions in any
        level of depth."""
        for member_name, member_value in fields.items():
            new_offset = parent_offset + member_value.get("offset", 0)
            if member_value.get("anonymous", False) and isinstance(member_value, dict):
                # Gets the subtype from the json ISF and recursively reduce its fields
                subtype = self._json_object["user_types"].get(
                    member_value["type"]["name"], {}
                )
                yield from self._reduce_fields(subtype["fields"], new_offset)
            else:
                yield new_offset, member_name, member_value

    def get_type(self, type_name: str) -> interfaces.objects.Template:
        """Resolves an individual symbol."""
        index = type_name.find(constants.BANG)
        if index != -1:
            table_name, type_name = type_name[:index], type_name[index + 1 :]
            raise exceptions.SymbolError(
                type_name,
                table_name,
                f"Symbol for a different table requested: {table_name + constants.BANG + type_name}",
            )

        type_definition = self._json_object["user_types"].get(type_name)
        if type_definition is None:
            # Fall back to the natives table
            if type_name in self.natives.types:
                return self.natives.get_type(self.name + constants.BANG + type_name)
            else:
                raise exceptions.SymbolError(
                    type_name, self.name, f"Unknown symbol: {type_name}"
                )

        members = self._process_fields(type_definition["fields"])

        object_class = self.get_type_class(type_name)
        if object_class == objects.AggregateType:
            for clazz in objects.AggregateTypes:
                if objects.AggregateTypes[clazz] == type_definition["kind"]:
                    object_class = clazz
        return objects.templates.ObjectTemplate(
            type_name=self.name + constants.BANG + type_name,
            object_class=object_class,
            size=type_definition["size"],
            members=members,
        )
```

要点：

1. `Version2Format.get_type(type_name)` 不允许跨表名（名称含 `!` 时拆分并抛 `SymbolError`）。若 `type_name` 不在 `user_types` 中，则回退到 `self.natives.types`，存在时返回原生表对应类型并附加 `self.name + "!"` 前缀，否则抛 `SymbolError("Unknown symbol")`。
2. 用户类型从 `user_types[type_name]` 构造：遍历 `fields`，每项用 `(offset, self._interdict_to_template(interdict["type"]))` 作为成员元组；若绑定的类为 `objects.AggregateType`，则按 `objects.AggregateTypes` 映射把 JSON 的 `kind`（如 struct/union/class 等）转换为具体聚合类；最后返回 `ObjectTemplate(type_name=self.name + "!" + type_name, object_class, size, members)`。
3. `Version8Format` 对应格式版本 `(6, 2, 0)`。新增 `_process_fields` 与 `_reduce_fields`：`_reduce_fields(fields, parent_offset=0)` 逐字段累加偏移，若字段标记 `anonymous` 且类型定义存在，则从 `user_types[member_value["type"]["name"]]` 取出匿名类型字段并递归展开，把内层字段按新偏移提升到一层；否则直接产出 `(new_offset, member_name, member_value)`。
4. `_process_fields` 对展开后的每个字段生成 `(偏移, 模板)` 元组；`get_type` 的其它逻辑与旧版一致：禁止跨表、回退原生表、按 `kind` 选聚合类、返回带表名前缀的 `ObjectTemplate`。匿名结构体/联合体的扁平化使得通过名称直接访问匿名成员，但成员偏移已加上外层匿名字段的偏移。

## 11. `ObjectInterface`：`_vol` 元信息、只读视图与符号表名

原文件 `volatility3/framework/interfaces/objects.py` L85-154：

```python
class ObjectInterface(metaclass=abc.ABCMeta):
    """A base object required to be the ancestor of every object used in
    volatility."""

    def __init__(
        self,
        context: "interfaces.context.ContextInterface",
        type_name: str,
        object_info: "ObjectInformation",
        **kwargs,
    ) -> None:
        """Constructs an Object adhering to the ObjectInterface.

        Args:
            context: The context associated with the object
            type_name: The name of the type structure for the object
            object_info: Basic information relevant to the object (layer, offset, member_name, parent, etc)
        """
        # Since objects are likely to be instantiated often,
        # we're reliant on type_checking to ensure correctness of context, offset and parent
        # Everything else may be wrong, but that will get caught later on

        # Add an empty dictionary at the start to allow objects to add their own data to the vol object
        #
        # NOTE:
        # This allows objects to MASSIVELY MESS with their own internal representation!!!
        # Changes to offset, type_name, etc should NEVER be done
        #

        # Normalize offsets
        mask = context.layers[object_info.layer_name].address_mask
        normalized_offset = object_info.offset & mask

        vol_info_dict = {"type_name": type_name, "offset": normalized_offset}
        self._vol = collections.ChainMap({}, vol_info_dict, object_info, kwargs)
        self._context = context

    def __getattr__(self, attr: str) -> Any:
        """Method for ensuring volatility members can be returned."""
        raise AttributeError(f"Unable to find {attr} for type {type(self)}")

    @property
    def vol(self) -> ReadOnlyMapping:
        """Returns the volatility specific object information."""
        # Wrap the outgoing vol in a read-only proxy
        return ReadOnlyMapping(self._vol)

    @abc.abstractmethod
    def write(self, value: Any):
        """Writes the new value into the format at the offset the object
        currently resides at."""

    def get_symbol_table_name(self) -> str:
        """Returns the symbol table name for this particular object.

        Raises:
            ValueError: If the object's symbol does not contain an explicit table
            KeyError: If the table_name is not valid within the object's context
        """
        if constants.BANG not in self.vol.type_name:
            raise ValueError(
                f"Unable to determine table for symbol: {self.vol.type_name}"
            )
        table_name = self.vol.type_name[: self.vol.type_name.index(constants.BANG)]
        if table_name not in self._context.symbol_space:
            raise KeyError(
                f"Symbol table not found in context's symbol_space for symbol: {self.vol.type_name}"
            )
        return table_name

```

要点：

1. 所有对象的基类是 `ObjectInterface`。构造时根据 `object_info.layer_name` 取该层的 `address_mask`，把 `object_info.offset` 规范化为 `normalized_offset`；`_vol` 是 `collections.ChainMap({}, {"type_name": type_name, "offset": normalized_offset}, object_info, kwargs)`。第一个空字典允许对象写入自己的附加信息，第二层提供已规范化的类型名与偏移，后续映射来自 `object_info`（含 `layer_name`、`native_layer_name`、`parent`、`size`、`member_name` 等，具体以 `ObjectInformation` 定义为准）与调用者关键字参数。
2. 代码注释强调这种灵活性允许对象改变自身内部表示，但“改变 offset、type_name 等永远不应发生”。`__getattr__` 对所有找不到的属性统一抛 `AttributeError(f"Unable to find {attr} for type {type(self)}")`，使属性访问错误信息更明确。
3. `vol` 属性返回 `ReadOnlyMapping(self._vol)`——只读代理，调用者不能通过 `obj.vol["offset"] = ...` 修改。内部方法仍可通过 `self._vol` 或受控方式更新。
4. `get_symbol_table_name()` 要求 `vol.type_name` 含 `!`，否则抛 `ValueError`；取 `!` 前缀作为表名并检查其存在于上下文符号空间，不存在时抛 `KeyError`。`cast(new_type_name, **additional)` 的完整实现未节选（其前部在节选范围之外，且包含遗留标记注释行），从接口约定看它返回同层同偏移的新类型对象。

## 12. `Template`：延迟构造对象、克隆与不可克隆修改

原文件 `volatility3/framework/interfaces/objects.py` L273-353：

```python
class Template:
    """Class for all Factories that take offsets, and data layers and produce
    objects.

    This is effectively a class for currying object calls.  It creates a callable that can be called with the following
    parameters:

    Args:
        context: The context containing the memory layers and symbols required to construct the object
        object_info: Basic information about the object, see the ObjectInformation class for more information

    Returns:
        The constructed object

    The keyword arguments handed to the constructor, along with the type_name are stored for later retrieval.
    These will be access as `object.vol.<keyword>` or `template.vol.<keyword>` for each object and should contain
    as least the basic information that each object will require before it is instantiated (so `offset` and `parent`
    are explicitly not recorded here).  This dictionary can be updated after construction, but any changes made
    after that point will *not* be cloned.  This is so that templates such as those for string objects may
    contain different length limits, without affecting all other strings using the same template from a SymbolTable,
    constructed at resolution time and then cached.
    """

    def __init__(self, type_name: str, **arguments) -> None:
        """Stores the keyword arguments for later object creation."""
        # Allow the updating of template arguments whilst still in template form
        super().__init__()
        empty_dict: Dict[str, Any] = {}
        self._vol = collections.ChainMap(
            empty_dict, arguments, {"type_name": type_name}
        )

    @property
    def vol(self) -> ReadOnlyMapping:
        """Returns a volatility information object, much like the
        :class:`~volatility3.framework.interfaces.objects.ObjectInformation`
        provides."""
        return ReadOnlyMapping(self._vol)

    @property
    def children(self) -> List["Template"]:
        """The children of this template (such as member types, sub-types and
        base-types where they are relevant).

        Used to traverse the template tree.
        """
        return []

    @property
    @abc.abstractmethod
    def size(self) -> int:
        """Returns the size of the template."""

    @abc.abstractmethod
    def relative_child_offset(self, child: str) -> int:
        """Returns the relative offset of the `child` member from its parent
        offset."""

    @abc.abstractmethod
    def child_template(self, child: str) -> "interfaces.objects.Template":
        """Returns the `child` member template from its parent."""

    @abc.abstractmethod
    def replace_child(self, old_child: "Template", new_child: "Template") -> None:
        """Replaces `old_child` with `new_child` in the list of children."""

    @abc.abstractmethod
    def has_member(self, member_name: str) -> bool:
        """Returns whether the object would contain a member called
        `member_name`"""

    def clone(self) -> "Template":
        """Returns a copy of the original Template as constructed (without
        `update_vol` additions having been made)"""
        clone = self.__class__(**self._vol.parents.new_child())
        return clone

    def update_vol(self, **new_arguments) -> None:
        """Updates the keyword arguments with values that will **not** be
        carried across to clones."""
        self._vol.update(new_arguments)
```

要点：

1. `Template` 是“工厂”的基类，可调用并接收上下文与对象信息后产出对象；文档说明它本质上是对象调用的柯里化。`__init__(type_name, **arguments)` 构造 `_vol = ChainMap({}, arguments, {"type_name": type_name})`，第一层空字典供 `update_vol` 写入。
2. `vol` 同样是 `ReadOnlyMapping(self._vol)`。`children` 默认返回空列表，子类（如 `ObjectTemplate`）覆盖为成员模板列表，用于遍历引用模板并替换。`size`、`relative_child_offset`、`child_template`、`replace_child`、`has_member` 都是抽象方法，子类必须实现。
3. `clone()` 用 `self.__class__(**self._vol.parents.new_child())` 创建副本：取 `_vol.parents`（跳过第一层可变字典，包含 `arguments` 与 `type_name`）的新子映射展开为关键字参数，因此克隆**不包含**通过 `update_vol` 临时添加的参数。
4. `update_vol(**new_arguments)` 更新第一层字典——文档明确这些修改不会随克隆传播。这样同一符号表缓存的字符串模板可以在某次使用中临时加长度限制而不影响其它字符串；反过来说，对模板调用 `update_vol` 后必须意识到共享该模板的其它对象可能看到修改（除非先克隆）。
5. `__getattr__` 允许从 `_vol` 读取额外键作为属性（例如枚举选项）；其后半段（L355 之后）未节选。

## 13. 字节与值转换：整数、布尔、浮点与字符串

原文件 `volatility3/framework/objects/__init__.py` L32-100：

```python
def convert_data_to_value(
    data: bytes,
    struct_type: Type[TUnion[int, float, bytes, str, bool]],
    data_format: DataFormatInfo,
) -> TUnion[int, float, bytes, str, bool]:
    """Converts a series of bytes to a particular type of value."""
    if struct_type is int:
        return int.from_bytes(
            data, byteorder=data_format.byteorder, signed=data_format.signed
        )
    if struct_type is bool:
        struct_format = "?"
    elif struct_type is float:
        float_vals = "zzezfzzzd"
        if (
            data_format.length > len(float_vals)
            or float_vals[data_format.length] not in "efd"
        ):
            raise ValueError("Invalid float size")
        struct_format = (
            "<" if data_format.byteorder == "little" else ">"
        ) + float_vals[data_format.length]
    elif struct_type in [bytes, str]:
        struct_format = str(data_format.length) + "s"
    else:
        raise TypeError(f"Cannot construct struct format for type {type(struct_type)}")

    return struct.unpack(struct_format, data)[0]


def convert_value_to_data(
    value: TUnion[int, float, bytes, str, bool],
    struct_type: Type[TUnion[int, float, bytes, str, bool]],
    data_format: DataFormatInfo,
) -> bytes:
    """Converts a particular value to a series of bytes."""
    if not isinstance(value, struct_type):
        raise TypeError(
            f"Written value is not of the correct type for {struct_type.__name__}"
        )

    if struct_type is int and isinstance(value, int):
        # Doubling up on the isinstance is for mypy
        return int.to_bytes(
            value,
            length=data_format.length,
            byteorder=data_format.byteorder,
            signed=data_format.signed,
        )
    if struct_type is bool:
        struct_format = "?"
    elif struct_type is float:
        float_vals = "zzezfzzzd"
        if (
            data_format.length > len(float_vals)
            or float_vals[data_format.length] not in "efd"
        ):
            raise ValueError("Invalid float size")
        struct_format = (
            "<" if data_format.byteorder == "little" else ">"
        ) + float_vals[data_format.length]
    elif struct_type in [bytes, str]:
        if isinstance(value, str):
            value = bytes(value, "latin-1")
        struct_format = str(data_format.length) + "s"
    else:
        raise TypeError(f"Cannot construct struct format for type {type(struct_type)}")

    return struct.pack(struct_format, value)
```

要点：

1. `convert_data_to_value(data, struct_type, data_format)`：`int` 用 `int.from_bytes(data, byteorder, signed)`；`bool` 使用 `struct` 格式 `?`；`float` 通过字符串 `"zzezfzzzd"` 按长度索引合法格式字符，只允许长度 2/4/8 对应 `e`/`f`/`d`，长度超出或不是浮点格式抛 `ValueError("Invalid float size")`，并加 `<` 或 `>` 表示字节序；`bytes`/`str` 使用 `str(length) + "s"` 解包。其它类型抛 `TypeError`。
2. 浮点长度索引从 1 开始（`data_format.length` 直接作下标），`float_vals[1]` 未在 `"efd"` 中、`float_vals[2]='e'`、`float_vals[4]='f'`、`float_vals[8]='d'`；因此长度 1、3、4、8 中 4 与 8 可用，1 与 3 不可用，2 可用，5-7 与大于 9 不可用。该检查防止用错误长度解析浮点数。
3. `convert_value_to_data(value, struct_type, data_format)` 先检查 `isinstance(value, struct_type)`，不匹配抛 `TypeError`（注意 `bool` 是 `int` 子类这一点由调用者避免混用）；`int` 用 `int.to_bytes`；`bool`/`float` 与上面相同格式规则；`bytes`/`str` 时若为 `str` 先用 `latin-1` 编码为字节，再 `struct.pack`。
4. 两个函数都由对象读写路径调用（具体调用点不在本页节选）；对浮点的长度限制与字节序处理一致，确保读出的值与写回的数据格式对称。

## 14. `Pointer`：地址掩码、原始读取与自缓存解引用

原文件 `volatility3/framework/objects/__init__.py` L371-464：

```python
class Pointer(Integer):
    """Pointer which points to another object."""

    def __init__(
        self,
        context: interfaces.context.ContextInterface,
        type_name: str,
        object_info: interfaces.objects.ObjectInformation,
        data_format: DataFormatInfo,
        subtype: Optional[templates.ObjectTemplate] = None,
    ) -> None:
        super().__init__(
            context=context,
            object_info=object_info,
            type_name=type_name,
            data_format=data_format,
        )
        self._vol["subtype"] = subtype
        self._cache: Dict[str, interfaces.objects.ObjectInterface] = {}

    @classmethod
    def _unmarshall(
        cls,
        context: interfaces.context.ContextInterface,
        data_format: DataFormatInfo,
        object_info: interfaces.objects.ObjectInformation,
    ) -> Any:
        """Ensure that pointer values always fall within the domain of the
        layer they're constructed on.

        If there's a need for all the data within the address, the
        pointer should be recast.  The "pointer" must always live within
        the space (even if the data provided is invalid).
        """
        mask = context.layers[object_info.native_layer_name].address_mask
        new = (
            cls._get_raw_value(
                context, data_format, object_info.layer_name, object_info.offset
            )
            & mask
        )
        return new

    @classmethod
    def _get_raw_value(
        cls,
        context: interfaces.context.ContextInterface,
        data_format: DataFormatInfo,
        layer_name: str,
        offset: int,
    ) -> int:
        length, endian, signed = data_format
        if signed:
            raise ValueError("Pointers cannot have signed values")
        data = context.layers.read(layer_name, offset, length)
        value = int.from_bytes(data, byteorder=endian, signed=signed)
        return value

    def get_raw_value(self) -> int:
        raw = self._get_raw_value(
            self._context, self.vol.data_format, self.vol.layer_name, self.vol.offset
        )
        return raw

    def dereference(
        self, layer_name: Optional[str] = None
    ) -> interfaces.objects.ObjectInterface:
        """Dereferences the pointer.

        Layer_name is identifies the appropriate layer within the
        context that the pointer points to. If layer_name is None, it
        defaults to the same layer that the pointer is currently
        instantiated in.
        """
        # Do our own caching because lru_cache doesn't seem to memoize correctly across multiple uses
        # Cache clearing should be done by a cast (we can add a specific method to reset a pointer,
        # but hopefully it's not necessary)
        if layer_name is None:
            layer_name = self.vol.native_layer_name
        if self._cache.get(layer_name, None) is None:
            layer_name = layer_name or self.vol.native_layer_name
            mask = self._context.layers[layer_name].address_mask
            offset = self & mask
            self._cache[layer_name] = self.vol.subtype(
                context=self._context,
                object_info=interfaces.objects.ObjectInformation(
                    layer_name=layer_name,
                    offset=offset,
                    parent=self,
                    size=self.vol.subtype.size,
                    native_layer_name=layer_name,
                ),
            )
        return self._cache[layer_name]
```

要点：

1. `Pointer` 继承 `Integer`，构造时保存可选 `subtype` 模板到 `_vol["subtype"]`，并初始化 `_cache` 字典。`_unmarshall` 读取指针原始值时用 `context.layers[object_info.native_layer_name].address_mask` 做掩码，保证指针值总是落在所在层的地址范围内；注释说明如果需要地址全部数据应重新 cast。
2. `_get_raw_value` 拒绝有符号指针（`signed` 为真抛 `ValueError`），直接 `context.layers.read(layer_name, offset, length)` 后 `int.from_bytes`；`get_raw_value` 用当前对象的 `vol.data_format`、`vol.layer_name`、`vol.offset` 调用它。这里 `layer_name` 是对象所在的层（可能是虚拟层），而 `_unmarshall` 掩码用 `native_layer_name`（原生层），二者区别影响掩码宽度。
3. `dereference(layer_name=None)` 默认层为 `self.vol.native_layer_name`；若目标层不在 `_cache`，则以 `self & mask`（当前指针值按目标层地址掩码截断）为偏移，构造 `self.vol.subtype(..., object_info=ObjectInformation(layer_name=..., offset=..., parent=self, size=self.vol.subtype.size, native_layer_name=layer_name))` 并缓存。注释说明不使用 `lru_cache`，而是自行缓存；影子 cast 时可清除缓存。
4. 由于缓存按 `layer_name` 键区分，同一指针在不同层解引用各得一个对象；如果指针所在位置的内容在后续被改写（例如内存层数据变化或换 context），缓存对象不会自动刷新，调用者需了解这一点。`is_readable`（L466 起未节选）会检查所指对象大小是否可读。

## 15. `AggregateType`：聚合对象的模板代理与成员访问

原文件 `volatility3/framework/objects/__init__.py` L835-936：

```python
class AggregateType(interfaces.objects.ObjectInterface):
    """Object which can contain members that are other objects.

    Keep the number of methods in this class low or very specific, since
    each one could overload a valid member.
    """

    def __init__(
        self,
        context: interfaces.context.ContextInterface,
        type_name: str,
        object_info: interfaces.objects.ObjectInformation,
        size: int,
        members: Dict[str, Tuple[int, interfaces.objects.Template]],
    ) -> None:
        super().__init__(
            context=context,
            type_name=type_name,
            object_info=object_info,
            size=size,
            members=members,
        )
        # self._check_members(members)
        self._concrete_members: Dict[str, Dict] = {}

    def has_member(self, member_name: str) -> bool:
        """Returns whether the object would contain a member called
        member_name."""
        return member_name in self.vol.members

    def __repr__(self) -> str:
        """Describes the object appropriately"""
        extras = member_name = ""
        if self.vol.native_layer_name != self.vol.layer_name:
            extras += f" (Native: {self.vol.native_layer_name})"
        if self.vol.member_name:
            member_name = f" (.{self.vol.member_name})"
        return f"<{self.__class__.__name__} {self.vol.type_name}{member_name}: {self.vol.layer_name} @ 0x{self.vol.offset:x} #{self.vol.size}{extras}>"

    class VolTemplateProxy(interfaces.objects.ObjectInterface.VolTemplateProxy):
        @classmethod
        def size(cls, template: interfaces.objects.Template) -> int:
            """Method to return the size of this type."""
            if template.vol.get("size", None) is None:
                raise ValueError("ObjectTemplate not provided with a size")
            return template.vol.size

        @classmethod
        def children(
            cls, template: interfaces.objects.Template
        ) -> List[interfaces.objects.Template]:
            """Method to list children of a template."""
            return [member for _, member in template.vol.members.values()]

        @classmethod
        def replace_child(
            cls,
            template: interfaces.objects.Template,
            old_child: interfaces.objects.Template,
            new_child: interfaces.objects.Template,
        ) -> None:
            """Replace a child elements within the arguments handed to the
            template."""
            for member in template.vol.members.get("members", {}):
                relative_offset, member_template = template.vol.members[member]
                if member_template == old_child:
                    # Members will give access to the mutable members list,
                    # but in case that ever changes, do the update correctly
                    tmp_list = template.vol.members
                    tmp_list[member] = (relative_offset, new_child)
                    # If there's trouble with mutability, consider making update_vol return a clone with the changes
                    # (there will be a few other places that will be necessary) and/or making these part of the
                    # permanent dictionaries rather than the non-cloneable ones
                    template.update_vol(members=tmp_list)

        @classmethod
        def relative_child_offset(
            cls, template: interfaces.objects.Template, child: str
        ) -> int:
            """Returns the relative offset of a child to its parent."""
            retlist = template.vol.members.get(child, None)
            if retlist is None:
                raise IndexError(f"Member not present in template: {child}")
            return retlist[0]

        @classmethod
        def child_template(
            cls, template: interfaces.objects.Template, child: str
        ) -> interfaces.objects.Template:
            """Returns the template of a child to its parent."""
            retlist = template.vol.members.get(child, None)
            if retlist is None:
                raise IndexError(f"Member not present in template: {child}")
            return retlist[1]

        @classmethod
        def has_member(
            cls, template: interfaces.objects.Template, member_name: str
        ) -> bool:
            """Returns whether the object would contain a member called
            member_name."""
            return member_name in template.vol.members
```

要点：

1. `AggregateType` 是能包含其它对象的聚合体（结构体/联合体等）。构造时把 `size`、`members` 等放入 `_vol`，`self._concrete_members` 初始为空字典（注释掉的检查未启用，实际成员校验收在别处或由模板构造完成）。`has_member` 直接判断 `member_name in self.vol.members`。
2. `__repr__` 输出类名、类型名、成员名（若有）、层名、偏移 `0x...`、大小 `#...`，若 `native_layer_name` 与 `layer_name` 不同还附加原生层名。该表示对排查层的嵌套翻译有用。
3. 内嵌 `VolTemplateProxy` 提供模板侧静态方法：`size` 要求 `template.vol.size` 非空否则抛 `ValueError`；`children` 返回 `[member for _, member in template.vol.members.values()]`；`replace_child` 遍历 `template.vol.members` 的键（注意代码写 `for member in template.vol.members.get("members", {})`——它检查的是模板 `vol` 中是否有名为 `members` 的成员，静态阅读时应留意这一写法与通常直接遍历 `template.vol.members` 的差别；如果不存在该键则循环不执行），找到等于 `old_child` 的成员后写回 `members` 列表并调用 `update_vol(members=tmp_list)`。
4. `relative_child_offset` 与 `child_template` 按成员名从 `template.vol.members` 查 `(offset, template)`，不存在时抛 `IndexError`；`has_member` 判断键是否存在。`_check_members` 在其后（L938 起未节选）。

## 16. `PluginInterface`：构造即自校验、文件处理器与 `run`

原文件 `volatility3/framework/interfaces/plugins.py` L99-169：

```python
class PluginInterface(
    interfaces.configuration.ConfigurableInterface,
    interfaces.configuration.VersionableInterface,
    metaclass=ABCMeta,
):
    """Class that defines the basic interface that all Plugins must maintain.

    The constructor must only take a `context` and `config_path`, so
    that plugins can be launched automatically.  As such all
    configuration information must be provided through the requirements
    and configuration information in the context it is passed.
    """

    # Be careful with inheritance around this (We default to requiring a version which doesn't exist, so it must be set)
    _required_framework_version: Tuple[int, int, int] = (0, 0, 0)
    """The _version variable is a quick way for plugins to define their current interface, it should follow SemVer rules"""

    def __init__(
        self,
        context: interfaces.context.ContextInterface,
        config_path: str,
        progress_callback: constants.ProgressCallback = None,
    ) -> None:
        """

        Args:
            context: The context that the plugin will operate within
            config_path: The path to configuration data within the context configuration data
            progress_callback: A callable that can provide feedback at progress points
        """
        super().__init__(context, config_path)
        self._progress_callback = progress_callback or (lambda f, s: None)
        # Plugins self validate on construction, it makes it more difficult to work with them, but then
        # the validation doesn't need to be repeated over and over again by externals
        if self.unsatisfied(context, config_path):
            vollog.warning("Plugin failed validation")
            raise exceptions.PluginRequirementException(
                "The plugin configuration failed to validate"
            )
        # Populate any optional defaults
        for requirement in self.get_requirements():
            if requirement.name not in self.config:
                self.config[requirement.name] = requirement.default

        self._file_handler: Type[FileHandlerInterface] = FileHandlerInterface

    @property
    def open(self):
        """Returns a context manager and thus can be called like open"""
        return self._file_handler

    def set_open_method(self, handler: Type[FileHandlerInterface]) -> None:
        """Sets the file handler to be used by this plugin."""
        if not issubclass(handler, FileHandlerInterface):
            raise ValueError("FileHandler must be a subclass of FileHandlerInterface")
        self._file_handler = handler

    @classmethod
    def get_requirements(cls) -> List[interfaces.configuration.RequirementInterface]:
        """Returns a list of Requirement objects for this plugin."""
        return super().get_requirements()

    @abstractmethod
    def run(self) -> interfaces.renderers.TreeGrid:
        """Executes the functionality of the code.

        .. note:: This method expects `self.validate` to have been called to ensure all necessary options have been provided

        Returns:
            A TreeGrid object that can then be passed to a Renderer.
        """
```

要点：

1. `PluginInterface` 继承 `ConfigurableInterface` 与 `VersionableInterface`，抽象基类。类属性 `_required_framework_version=(0, 0, 0)` 表示默认要求必须显式设置；文档称 `_version` 为插件自身接口版本，应遵循 SemVer（实际代码属性名以源码为准）。
2. 构造只接受 `context`、`config_path`、`progress_callback`；回调默认替换为空函数 `lambda f, s: None`。构造时立刻调用 `self.unsatisfied(context, config_path)`，若有未满足需求则记录警告并抛 `PluginRequirementException("The plugin configuration failed to validate")`——即**插件在构造阶段就完成需求校验**，外部调用者不需要也不能重复验证；这与 `construct_plugin` 先查 `plugin.unsatisfied` 再构造形成双重保障（后者用于给出更详细错误）。
3. 随后遍历 `get_requirements()`，若需求名不在 `self.config` 中则写入 `requirement.default`。`_file_handler` 默认 `FileHandlerInterface`；`open` 属性返回该处理器，供插件以 `with self.open(...)` 方式打开输出文件；`set_open_method(handler)` 要求 `handler` 是 `FileHandlerInterface` 子类，否则抛 `ValueError`。
4. `get_requirements` 返回父类需求列表；`run()` 是抽象方法，返回 `TreeGrid`，文档提醒它假设校验已完成。插件实例由框架构造后调用 `run`，再把 TreeGrid 交给渲染器。

## 17. `construct_plugin`：自动魔法、需求补全与插件实例化

原文件 `volatility3/framework/plugins/__init__.py` L18-67：

```python
def construct_plugin(
    context: interfaces.context.ContextInterface,
    automagics: List[interfaces.automagic.AutomagicInterface],
    plugin: Type[interfaces.plugins.PluginInterface],
    base_config_path: str,
    progress_callback: constants.ProgressCallback,
    open_method: Type[interfaces.plugins.FileHandlerInterface],
) -> interfaces.plugins.PluginInterface:
    """Constructs a plugin object based on the parameters.

    Clever magic figures out how to fulfill each requirement that might not be fulfilled

    Args:
        context: The volatility context to operate on
        automagics: A list of automagic modules to run to augment the context
        plugin: The plugin to run
        base_config_path: The path within the context's config containing the plugin's configuration
        progress_callback: Callback function to provide feedback for ongoing processes
        open_method: class to provide context manager for opening the file

    Returns:
        The constructed plugin object
    """
    errors = automagic.run(
        automagics,
        context,
        plugin,
        base_config_path,
        progress_callback=progress_callback,
    )
    # Plugins always get their configuration stored under their plugin name
    plugin_config_path = interfaces.configuration.path_join(
        base_config_path, plugin.__name__
    )

    # Check all the requirements and/or go back to the automagic step
    unsatisfied = plugin.unsatisfied(context, plugin_config_path)
    if unsatisfied:
        for error in errors:
            error_string = [x for x in error.format_exception_only()][-1]
            vollog.warning(f"Automagic exception occurred: {error_string[:-1]}")
            vollog.log(constants.LOGLEVEL_V, "".join(error.format(chain=True)))
        raise exceptions.UnsatisfiedException(unsatisfied)

    constructed = plugin(
        context, plugin_config_path, progress_callback=progress_callback
    )
    if open_method:
        constructed.set_open_method(open_method)
    return constructed
```

要点：

1. 函数先调用 `automagic.run(automagics, context, plugin, base_config_path, progress_callback=...)`，让自动魔法按插件需求补全层、符号表、配置等；返回值为运行中收集的异常/错误列表。
2. 插件配置路径为 `path_join(base_config_path, plugin.__name__)`，即插件名作为子路径，保证各插件配置隔离。随后调用 `plugin.unsatisfied(context, plugin_config_path)` 检查需求是否全部满足。
3. 若不满足，则先逐个把自动魔法错误格式化后写警告日志（首行异常摘要去掉末尾换行，完整堆栈写到 `LOGLEVEL_V` 级），再抛 `UnsatisfiedException(unsatisfied)`——调用者（CLI）据此提示缺失需求或给出参数；这解释了为什么“未满足需求”错误常常伴随自动魔法的异常细节。
4. 满足时调用 `plugin(context, plugin_config_path, progress_callback=progress_callback)` 构造实例（内部再次校验需求）；若提供 `open_method` 则调用 `constructed.set_open_method(open_method)` 注入文件打开器。返回构造好的插件。

## 18. `TreeGrid`：列定义、行结构、名称清理与 `populate`

原文件 `volatility3/framework/renderers/__init__.py` L221-333：

```python
def RowStructureConstructor(names: List[str]):
    return collections.namedtuple(
        "RowStructure", [TreeGrid.sanitize_name(name) for name in names]
    )


class TreeGrid(interfaces.renderers.TreeGrid):
    """Class providing the interface for a TreeGrid (which contains TreeNodes)

    The structure of a TreeGrid is designed to maintain the structure of the tree in a single object.
    For this reason each TreeNode does not hold its children, they are managed by the top level object.
    This leaves the Nodes as simple data carries and prevents them being used to manipulate the tree as a whole.
    This is a data structure, and is not expected to be modified much once created.

    Carrying the children under the parent makes recursion easier, but then every node is its own little tree
    and must have all the supporting tree functions.  It also allows for a node to be present in several different trees,
    and to create cycles.
    """

    path_sep = "|"

    def __init__(
        self,
        columns: List[Tuple[str, interfaces.renderers.BaseTypes]],
        generator: Optional[Iterable[Tuple[int, Tuple]]],
    ) -> None:
        """Constructs a TreeGrid object using a specific set of columns.

        The TreeGrid itself is a root element, that can have children but no values.
        The TreeGrid does *not* contain any information about formatting,
        these are up to the renderers and plugins.

        Args:
            columns: A list of column tuples made up of (name, type).
            generator: An iterable containing row for a tree grid, each row contains a indent level followed by the values for each column in order.
        """
        self._populated = False
        self._row_count = 0
        self._children: List[interfaces.renderers.TreeNode] = []
        converted_columns: List[interfaces.renderers.Column] = []
        if len(columns) < 1:
            raise ValueError("Columns must be a list containing at least one column")
        for name, column_type in columns:
            is_simple_type = issubclass(column_type, self.base_types)
            if not is_simple_type:
                raise TypeError(
                    f"Column {name}'s type is not a simple type: {column_type.__class__.__name__}"
                )
            converted_columns.append(interfaces.renderers.Column(name, column_type))
        self.RowStructure = RowStructureConstructor(
            [column.name for column in converted_columns]
        )
        self._columns = converted_columns
        if generator is None:
            generator = []
        generator = iter(generator)

        self._generator = generator

    @staticmethod
    def sanitize_name(text: str) -> str:
        output = ""
        for letter in text.lower():
            if letter != " ":
                output += (
                    letter
                    if letter in "abcdefghiljklmnopqrstuvwxyz_0123456789"
                    else "_"
                )
        return output

    def populate(
        self,
        function: Optional[interfaces.renderers.VisitorSignature] = None,
        initial_accumulator: Any = None,
        fail_on_errors: bool = True,
    ) -> Optional[Exception]:
        """Populates the tree by consuming the TreeGrid's construction
        generator Func is called on every node, so can be used to create output
        on demand.

        This is equivalent to a one-time visit.

        Args:
            function: The visitor to be called on each row of the treegrid
            initial_accumulator: The initial value for an accumulator passed to the visitor to allow it to maintain state
            fail_on_errors: A boolean defining whether exceptions should be caught or bubble up
        """
        accumulator = initial_accumulator
        if function is None:

            def function(_x: interfaces.renderers.TreeNode, _y: Any) -> Any:
                return None

        if not self.populated:
            try:
                prev_nodes: List[interfaces.renderers.TreeNode] = []
                for level, item in self._generator:
                    parent_index = min(len(prev_nodes), level)
                    parent = prev_nodes[parent_index - 1] if parent_index > 0 else None
                    treenode = self._append(parent, item)
                    prev_nodes = prev_nodes[0:parent_index] + [treenode]
                    if function is not None:
                        accumulator = function(treenode, accumulator)
                    self._row_count += 1
            except Exception as excp:
                if fail_on_errors:
                    raise
                vollog.debug(f"Exception during population: {excp}")
                self._populated = True
                return excp
        self._populated = True
        return None
```

要点：

1. `RowStructureConstructor(names)` 用 `collections.namedtuple("RowStructure", [TreeGrid.sanitize_name(name) for name in names])` 生成行结构；列名先转小写、去掉空格、非 `[a-z_0-9]`（以及特定字母集合）的字符替换为下划线，避免非法标识符。
2. `TreeGrid(columns, generator)`：`path_sep="|"`；要求至少一列，且每列类型必须是 `self.base_types` 的子类，否则抛 `TypeError`。列被封装成 `Column(name, column_type)`；`RowStructure` 由列名生成。`generator` 为空时使用空列表，并转成迭代器保存到 `_generator`；初始化 `_populated=False`、`_row_count=0`、`_children=[]`。
3. `populate(function=None, initial_accumulator=None, fail_on_errors=True)` 消费生成器：生成器每项为 `(level, item)`，`prev_nodes` 保存当前深度路径；`parent_index = min(len(prev_nodes), level)`，父节点是 `prev_nodes[parent_index - 1]`（若 `parent_index > 0`）；`_append(parent, item)` 创建节点并挂到父节点（或根）下；随后把 `prev_nodes` 截断到 `parent_index` 并追加新节点。这种“层级+前序路径”协议要求生成器按树的先序输出，不能跳跃层级而不回溯。
4. `populate` 只执行一次（`if not self.populated`）；每行都会调用 `function(treenode, accumulator)` 并更新累加器；出现异常时若 `fail_on_errors` 为真直接抛出，否则记录调试日志、标记 `_populated=True` 并返回异常对象。`_populated` 与 `_row_count` 在成功后更新；`populated` 属性供 `visit` 判断是否需要先 `populate`。

## 19. `TreeGrid.visit` 与 `_visit`：深度优先遍历与排序

原文件 `volatility3/framework/renderers/__init__.py` L424-483：

```python
    def visit(
        self,
        node: Optional[interfaces.renderers.TreeNode],
        function: Callable[[interfaces.renderers.TreeNode, _T], _T],
        initial_accumulator: _T,
        sort_key: Optional[interfaces.renderers.ColumnSortKey] = None,
    ):
        """Visits all the nodes in a tree, calling function on each one.

        function should have the signature function(node, accumulator) and return new_accumulator
        If accumulators are not needed, the function must still accept a second parameter.

        The order of that the nodes are visited is always depth first, however, the order children are traversed can
        be set based on a sort_key function which should accept a node's values and return something that can be
        sorted to receive the desired order (similar to the sort/sorted key).

        We use the private _find_children function so that we don't have to re-traverse the tree
        for every node we descend further down
        """
        if not self.populated:
            self.populate()

        # Find_nodes is path dependent, whereas _visit is not
        # So in case the function modifies the node's path, find the nodes first
        children = self._find_children(node)
        accumulator = initial_accumulator
        # We split visit into two, so that we don't have to keep calling find_children to traverse the tree
        if node is not None:
            accumulator = function(node, initial_accumulator)
        if children is not None:
            if sort_key is not None:
                sort_key_not_none = sort_key  # Only necessary because of mypy
                children = sorted(
                    children, key=lambda x: sort_key_not_none(x[0].values)
                )
                if not sort_key.ascending:
                    children = reversed(children)
            accumulator = self._visit(children, function, accumulator, sort_key)
        return accumulator

    def _visit(
        self,
        list_of_children: List[interfaces.renderers.TreeNode],
        function: Callable,
        accumulator: _T,
        sort_key: Optional[interfaces.renderers.ColumnSortKey] = None,
    ) -> _T:
        """Visits all the nodes in a tree, calling function on each one."""
        if list_of_children is not None:
            for n, children in list_of_children:
                accumulator = function(n, accumulator)
                if sort_key is not None:
                    sort_key_not_none = sort_key  # Only necessary because of mypy
                    children = sorted(
                        children, key=lambda x: sort_key_not_none(x[0].values)
                    )
                    if not sort_key.ascending:
                        children = reversed(children)
                accumulator = self._visit(children, function, accumulator, sort_key)
        return accumulator
```

要点：

1. `visit(node, function, initial_accumulator, sort_key=None)` 若树未填充会先 `self.populate()`（不带访问函数）。注释说明先调用 `self._find_children(node)` 以避免在函数可能修改节点路径时反复查找；根节点 `node is None` 时不对其调用 `function`，否则先 `function(node, initial_accumulator)`。
2. 排序仅在 `children` 非空且提供 `sort_key` 时进行：`sorted(children, key=lambda x: sort_key(x[0].values))`，若 `sort_key.ascending` 为假则 `reversed`。`_visit` 对每个子节点先调用 `function` 再对其子节点递归，且每层子列表同样按 `sort_key` 排序，保证深度优先顺序与每层排序一致。
3. `visit` 返回累加器。该函数被各渲染器用于把树结构转成文本/JSON/CSV 等；`sort_key` 可以只按某列排序而不改变生成器输出顺序（生成器顺序仍决定父子关系与无排序时的先序）。
4. `_visit` 的 `list_of_children` 若为 `None` 不做任何事；`children` 元素形如 `(node, children_list)`，与 `_find_children` 的返回结构对应（`_find_children` 本身未在本页节选）。

## 20. `JsonRenderer`：类型渲染、`__children` 树与流式/过滤

原文件 `volatility3/cli/text_renderer.py` L535-616：

```python
class JsonRenderer(CLIRenderer):
    _type_renderers = {
        format_hints.HexBytes: lambda x: (
            x.hex(" ")
            if not isinstance(x, interfaces.renderers.BaseAbsentValue)
            else "N/A"
        ),
        renderers.Disassembly: quoted_optional(display_disassembly),
        format_hints.MultiTypeData: quoted_optional(multitypedata_as_text),
        renderers.LayerData: lambda x: (
            LayerDataRenderer().render_bytes(x)[0].hex(" ")
            if not isinstance(x, interfaces.renderers.BaseAbsentValue)
            else "N/A"
        ),
        bytes: optional(lambda x: " ".join(f"{b:02x}" for b in x)),
        datetime.datetime: lambda x: (
            x.isoformat()
            if not isinstance(x, interfaces.renderers.BaseAbsentValue)
            else None
        ),
        "default": lambda x: x,
    }

    name = "JSON"
    structured_output = True

    def get_render_options(self) -> List[interfaces.renderers.RenderOption]:
        return []

    def output_result(self, outfd, result):
        """Outputs the JSON data to a file in a particular format"""
        outfd.write(f"{json.dumps(result, indent=2, sort_keys=True)}\n")

    def render(self, grid: interfaces.renderers.TreeGrid):
        outfd = sys.stdout

        outfd.write("\n")
        final_output: Tuple[
            Dict[str, List[interfaces.renderers.TreeNode]],
            List[interfaces.renderers.TreeNode],
        ] = ({}, [])

        ignore_columns = self.ignored_columns(grid)

        def visitor(
            node: interfaces.renderers.TreeNode,
            accumulator: Tuple[Dict[str, Dict[str, Any]], List[Dict[str, Any]]],
        ) -> Tuple[Dict[str, Dict[str, Any]], List[Dict[str, Any]]]:
            # Nodes always have a path value, giving them a path_depth of at least 1, we use max just in case
            acc_map, final_tree = accumulator
            node_dict: Dict[str, Any] = {"__children": []}
            line = []
            for column_index, column in enumerate(grid.columns):
                if column in ignore_columns:
                    continue
                renderer = self._type_renderers.get(
                    column.type, self._type_renderers["default"]
                )
                data = renderer(list(node.values)[column_index])
                if isinstance(data, interfaces.renderers.BaseAbsentValue):
                    data = None
                node_dict[column.name] = data
                line.append(data)

            if self.filter and self.filter.filter(line):
                return accumulator

            # Only add if the parent hasn't been filtered out
            if node.parent and node.parent.path in acc_map:
                acc_map[node.parent.path]["__children"].append(node_dict)
            else:
                final_tree.append(node_dict)
            acc_map[node.path] = node_dict

            return (acc_map, final_tree)

        if not grid.populated:
            grid.populate(visitor, final_output)
        else:
            grid.visit(node=None, function=visitor, initial_accumulator=final_output)

        self.output_result(outfd, final_output[1])
```

要点：

1. `_type_renderers` 针对特殊类型定义 JSON 输出：`HexBytes` 以空格分隔的十六进制字符串（缺失值 `"N/A"`）；`Disassembly`、`MultiTypeData` 用工具函数转换；`LayerData` 先由 `LayerDataRenderer().render_bytes(x)[0]` 再 `.hex(" ")`；`bytes` 转十六进制；`datetime` 用 `isoformat()`；其它类型使用默认原值。`name = "JSON"`，`structured_output = True` 表明它产出结构化输出（供命令行/上层区分）。
2. `output_result(outfd, result)` 用 `json.dumps(result, indent=2, sort_keys=True)` 后换行写出；`sort_keys=True` 使 JSON 键顺序稳定，便于比较与测试，但会打乱原本列定义/字段顺序的视觉顺序。
3. `render(grid)` 从标准输出开始，先写一个换行；`final_output` 为 `({}, [])`：第一个字典 `acc_map` 按节点路径保存节点字典，第二个列表 `final_tree` 保存顶层节点。`ignored_columns(grid)` 决定排除的列。
4. `visitor(node, accumulator)`：每个节点创建 `node_dict = {"__children": []}` 并加入渲染后的列值；若数据是 `BaseAbsentValue` 则置 `None`。过滤在列值渲染后执行：`self.filter.filter(line)` 为真直接返回（该节点丢弃，但其子节点后续仍可能被处理）。若 `node.parent` 存在且父路径在 `acc_map` 中，则把当前节点字典追加到父的 `__children`；否则加入 `final_tree`。最后把当前节点字典写入 `acc_map[node.path]` 并返回。
5. 如果 `grid.populated` 为假，用 `grid.populate(visitor, final_output)` 边生成边构建；否则用 `grid.visit(node=None, function=visitor, initial_accumulator=final_output)` 遍历已填充树（但注意 `visit` 内部在 `not populated` 时也会 `populate()` 不带 visitor，所以未填充分支是先判断的）。最后 `output_result(outfd, final_output[1])` 输出顶层列表。
6. 静态观察：被过滤节点的子节点如果父节点不在 `acc_map`，会成为新的顶层节点而不是跟随父节点被整体丢弃——这取决于 `visitor` 中过滤返回位置与 `node.parent.path` 判断；同时 `acc_map` 只在节点未被过滤时记录。

## 21. Schema 校验入口与哈希缓存键

原文件 `volatility3/schemas/__init__.py` L40-75：

```python
def validate(input: Dict[str, Any], use_cache: bool = True) -> bool:
    """Validates an input JSON file based upon."""
    format = input.get("metadata", {}).get("format", None)
    if not format:
        vollog.debug("No schema format defined")
        return False
    basepath = os.path.abspath(os.path.dirname(__file__))
    schema_path = os.path.join(basepath, "schema-" + format + ".json")
    if not os.path.exists(schema_path):
        vollog.debug(f"Schema for format not found: {schema_path}")
        return False
    with open(schema_path) as s:
        schema = json.load(s)
    return valid(input, schema, use_cache)


def create_json_hash(
    input: Dict[str, Any], schema: Optional[Dict[str, Any]] = None
) -> Optional[str]:
    """Constructs the hash of the input and schema to create a unique
    identifier for a particular JSON file."""
    if schema is None:
        format = input.get("metadata", {}).get("format", None)
        if not format:
            vollog.debug("No schema format defined")
            return None
        basepath = os.path.abspath(os.path.dirname(__file__))
        schema_path = os.path.join(basepath, "schema-" + format + ".json")
        if not os.path.exists(schema_path):
            vollog.debug(f"Schema for format not found: {schema_path}")
            return None
        with open(schema_path) as s:
            schema = json.load(s)
    return hashlib.sha1(
        bytes(json.dumps((input, schema), sort_keys=True), "utf-8")
    ).hexdigest()
```

要点：

1. 模块加载时已从缓存文件读取 `cached_validations`（位于 `valid_isf.hashcache`，路径由同文件上半部分定义，未节选）。
2. `validate(input, use_cache=True)` 从 `input["metadata"]["format"]` 取格式版本；缺失时记录调试日志并返回 `False`。按模块目录拼出 `schema-<format>.json`；文件不存在返回 `False`。存在时 `json.load` 并交给 `valid(input, schema, use_cache)`。
3. `create_json_hash(input, schema=None)` 是对 ISF 对象与 schema 的“内容+模式”哈希：未传 schema 时与 `validate` 相同方式定位并加载；若缺失返回 `None`。最后对 `json.dumps((input, schema), sort_keys=True)` 的 UTF-8 字节计算 SHA-1 十六进制串。该哈希用于判断同一份输入在同一模式定义下是否已经校验通过，避免每次启动重复执行昂贵的 jsonschema 校验。
4. 注意哈希方案是 SHA-1 且**仅用于缓存键**，不是安全摘要；`validate` 的语义取决于模式文件与 `valid` 的具体实现（见下节）。

## 22. `valid`：dwarf2json 版本告警、缓存与依赖缺失时的放行

原文件 `volatility3/schemas/__init__.py` L78-120：

```python
def valid(
    input: Dict[str, Any], schema: Dict[str, Any], use_cache: bool = True
) -> bool:
    """Validates a json schema."""
    producer = input.get("metadata", {}).get("producer", {})
    if producer and producer.get("name") == "dwarf2json":
        dwarf2json_version = parse_producer_version(producer.get("version", ""))
        # No warnings if version couldn't be parsed, as it's not our role here
        # to validate the schema.
        if dwarf2json_version:
            if dwarf2json_check_rust_type_confusion(input, dwarf2json_version):
                vollog.warning(
                    "This ISF was generated by dwarf2json < 0.9.0, which is known to produce inaccurate results (see dwarf2json GitHub issue #63)."
                )

    input_hash = create_json_hash(input, schema)
    if input_hash in cached_validations and use_cache:
        return True
    try:
        import jsonschema

        schema_key = json.dumps(schema, sort_keys=True)
        if schema_key not in validators:
            validator_class = jsonschema.validators.validator_for(schema)
            validator_class.check_schema(schema)
            validator = validator_class(schema)
            validators[schema_key] = validator
    except ImportError:
        vollog.info("Dependency for validation unavailable: jsonschema")
        vollog.debug("All validations will report success, even with malformed input")
        return True

    try:
        vollog.debug("Validating JSON against schema...")
        validators[schema_key].validate(input)
        cached_validations.add(input_hash)
        vollog.debug("JSON validated against schema (result cached)")
    except jsonschema.exceptions.SchemaError:
        vollog.debug("Schema validation error", exc_info=True)
        return False

    record_cached_validations(cached_validations)
    return True
```

要点：

1. 若 `metadata.producer.name` 为 `dwarf2json`，解析其版本；版本可解析且 `dwarf2json_check_rust_type_confusion(input, version)` 为真时写警告：“该 ISF 由 `< 0.9.0` 的 dwarf2json 生成，已知会产生不准确结果（见 dwarf2json GitHub issue #63）”。该检查只告警不拒绝，后续校验照常。
2. 先计算 `input_hash`，若在 `cached_validations` 中且 `use_cache` 为真直接返回 `True`（同一输入与模式之前通过过）。随后尝试 `import jsonschema`；若未安装，记录 info/debug 日志并**返回 True**——即缺少依赖时所有校验都会报告成功，包括畸形输入，这是静态阅读时对安全/验证语义的重要注意点。
3. 有 jsonschema 时，用 `json.dumps(schema, sort_keys=True)` 作为 `validators` 缓存键，首次为 schema 构建校验器（`validator_for` 与 `check_schema`），随后 `validators[schema_key].validate(input)`；校验通过把哈希加入缓存并调用 `record_cached_validations` 写回磁盘；捕获 `jsonschema.exceptions.SchemaError` 时记录调试日志并返回 `False`。
4. 静态观察：`except` 只捕捉 `SchemaError`，而 jsonschema 对实例校验失败通常抛 `ValidationError`（`SchemaError` 用于模式本身无效）。这里的异常处理范围与常见用法不同，实际遇到不合规实例时异常是否向上冒泡取决于该版本 jsonschema 的类层次（本专题未执行验证）；同时异常路径没有写入缓存。
5. `parse_producer_version` 与 `dwarf2json_check_rust_type_confusion` 的实现未在节选范围内。

## 23. 插件弃用转发：`PluginRenameClass`

原文件 `volatility3/framework/deprecation.py` L116-147：

```python
class PluginRenameClass:
    """Class to move all classmethod invocations (for when a plugin has been moved)"""

    def __init_subclass__(cls, replacement_class, removal_date, **kwargs):
        deprecated_class_name = f"{cls.__module__}.{cls.__qualname__}"
        super().__init_subclass__(**kwargs)
        for attr, value in replacement_class.__dict__.items():
            if isinstance(value, classmethod) and attr != "get_requirements":
                setattr(
                    cls,
                    attr,
                    classmethod(
                        renamed_class(
                            deprecated_class_name=deprecated_class_name,
                            removal_date=removal_date,
                            message=f"Please ensure all method calls to this plugin are replaced with calls to {replacement_class.__module__}.{replacement_class.__qualname__}",
                        )(value.__func__)
                    ),
                )
            else:
                if attr == "run":
                    setattr(
                        cls,
                        attr,
                        method_being_removed(
                            removal_date=removal_date,
                            message=f"This plugin has been renamed, please call {replacement_class.__module__}.{replacement_class.__qualname__} rather than {deprecated_class_name}.",
                        )(value),
                    )
                elif not attr.startswith("__"):
                    setattr(cls, attr, value)
        return super(PluginRenameClass).__init_subclass__(**kwargs)
```

要点：

1. `PluginRenameClass` 用作旧插件的基类：`__init_subclass__(cls, replacement_class, removal_date, **kwargs)` 在定义子类时触发，要求调用者提供替代类与移除日期。
2. 遍历 `replacement_class.__dict__`：对类方法（`classmethod`）且名称不是 `get_requirements` 的属性，在旧类上设置同名类方法，其底层函数用 `renamed_class(...)` 包装（输出弃用提示，消息指向替代类的全限定名），仍调用原类方法逻辑；对 `run`，用 `method_being_removed(...)` 包装，提示“插件已重命名，请调用替代类而不是旧类”；其它非双下划线属性直接复制到旧类。
3. 最后调用 `super().__init_subclass__(**kwargs)`。`renamed_class` 与 `method_being_removed` 的具体输出与是否强制失败未在节选范围；从名称与消息看，`run` 被当作“已移除的方法”处理，而其它类方法只是重命名转发。该机制影响插件发现与旧名称兼容性，也是分析插件名称/入口变化时可观察的工程接口。
4. 本页静态阅读未导入任何插件或触发弃用装饰器。

## 24. 小结：符号—对象—插件—渲染的边界

1. 符号层通过 `SymbolSpace` 管理多个 ISF 表，类型解析采用“弱解析→迭代展开引用→缺失占位/报错”的流程并长期缓存；表移除时清空类型解析缓存，但符号子解析缓存只增不删。
2. ISF 构造严格要求可读的 `metadata` 格式版本，按“主版本相同、实现 minor 不低于文件 minor”选择委托类，并在低于最低支持/弃用阈值时分别报错/告警；Schema 校验可缓存哈希，且缺少 jsonschema 时放行是需注意的降级行为。
3. 对象层以 `_vol` 保存类型、偏移、层、父对象等信息，`read`/`write` 通过值转换与层读写实现；`Pointer` 按目标层掩码截断并缓存解引用结果；`AggregateType` 用模板代理暴露成员偏移与成员模板。
4. 插件层在构造时校验需求、补默认值、支持自定义文件打开器；`construct_plugin` 跑自动魔法并把错误列表与未满足需求一起报告。渲染层 `TreeGrid` 是二维“列 + 树”结构，`JsonRenderer` 以 `__children` 嵌套输出并支持过滤；这些输出字段是“检测映射”中结果观测面的基础，但本页所有结论均为静态阅读，未运行任何插件或渲染器。
