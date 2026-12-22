拆解注释 05：pgtype 编解码、二进制读取与恶意输入边界

本篇围绕 pgx 标签 `v5.13.0` 的 `pgtype` 与 `internal/pgio`，节选 27 处源码与测试文本，覆盖 `Map`/`Codec` 的计划缓存与 wrapper 顺序、类型注册与默认映射、`PlanScan`/`PlanEncode`/`driver.Valuer`/typed nil、`bytea`、`numeric`、`array`、`range`、`UUID` 的编解码边界、`pgio.Reader` 的粘滞错误与 Count/Value/Finish，以及要求禁止裸 `binary` 读取、numeric/array 畸形输入和 FuzzPlanScan 的测试文本。所有行号均对应固定提交 `1e38d71d74e94fd3b35cbe5b3415109a870d5b91`（标签 `v5.13.0`，提交日期 2026-11-11）的仓库相对路径，代码块由构建脚本从归档原文按 1-based 闭区间逐行抽取，未改动任何字符。全部内容为静态阅读、未安装、未执行、未实测，未运行任何编解码、模糊测试或测试。

## 一、Map、Codec、注册与计划缓存

### 1. Codec 接口、Map 字段与 NewMap 的 wrapper 顺序

原文件 `pgtype/pgtype.go` L155-182：
```go
// PostgreSQL format codes
const (
	TextFormatCode   = 0
	BinaryFormatCode = 1
)

// A Codec converts between Go and PostgreSQL values. A Codec must not be mutated after it is registered with a [Map].
type Codec interface {
	// FormatSupported returns true if the format is supported.
	FormatSupported(int16) bool

	// PreferredFormat returns the preferred format.
	PreferredFormat() int16

	// PlanEncode returns an EncodePlan for encoding value into PostgreSQL format for oid and format. If no plan can be
	// found then nil is returned.
	PlanEncode(m *Map, oid uint32, format int16, value any) EncodePlan

	// PlanScan returns a ScanPlan for scanning a PostgreSQL value into a destination with the same type as target. If
	// no plan can be found then nil is returned.
	PlanScan(m *Map, oid uint32, format int16, target any) ScanPlan

	// DecodeDatabaseSQLValue returns src decoded into a value compatible with the sql.Scanner interface.
	DecodeDatabaseSQLValue(m *Map, oid uint32, format int16, src []byte) (driver.Value, error)

	// DecodeValue returns src decoded into its default format.
	DecodeValue(m *Map, oid uint32, format int16, src []byte) (any, error)
}
```

格式码常量定义 `TextFormatCode = 0` 与 `BinaryFormatCode = 1`。`Codec` 接口要求实现 `FormatSupported`、`PreferredFormat`、`PlanEncode`、`PlanScan`、`DecodeDatabaseSQLValue` 与 `DecodeValue`；接口注释强调 `Codec` 一旦注册进 `Map` 就不能再修改。`PlanEncode`/`PlanScan` 找不到计划时返回 nil，由 Map 继续尝试类型回退、wrapper 或 `driver.Valuer`/`sql.Scanner` 路径。

原文件 `pgtype/pgtype.go` L199-265：
```go
// Map is the mapping between PostgreSQL server types and Go type handling logic. It can encode values for
// transmission to a PostgreSQL server and scan received values.
type Map struct {
	oidToType         map[uint32]*Type
	nameToType        map[string]*Type
	reflectTypeToName map[reflect.Type]string
	oidToFormatCode   map[uint32]int16

	reflectTypeToType map[reflect.Type]*Type

	memoizedEncodePlans map[uint32]map[reflect.Type][2]EncodePlan

	// TryWrapEncodePlanFuncs is a slice of functions that will wrap a value that cannot be encoded by the Codec. Every
	// time a wrapper is found the PlanEncode method will be recursively called with the new value. This allows several layers of wrappers
	// to be built up. There are default functions placed in this slice by NewMap(). In most cases these functions
	// should run last. i.e. Additional functions should typically be prepended not appended.
	TryWrapEncodePlanFuncs []TryWrapEncodePlanFunc

	// TryWrapScanPlanFuncs is a slice of functions that will wrap a target that cannot be scanned into by the Codec. Every
	// time a wrapper is found the PlanScan method will be recursively called with the new target. This allows several layers of wrappers
	// to be built up. There are default functions placed in this slice by NewMap(). In most cases these functions
	// should run last. i.e. Additional functions should typically be prepended not appended.
	TryWrapScanPlanFuncs []TryWrapScanPlanFunc
}

// Copy returns a new Map containing the same registered types.
func (m *Map) Copy() *Map {
	newMap := NewMap()
	for _, type_ := range m.oidToType {
		newMap.RegisterType(type_)
	}
	return newMap
}

func NewMap() *Map {
	defaultMapInitOnce.Do(initDefaultMap)

	return &Map{
		oidToType:         make(map[uint32]*Type),
		nameToType:        make(map[string]*Type),
		reflectTypeToName: make(map[reflect.Type]string),
		oidToFormatCode:   make(map[uint32]int16),

		memoizedEncodePlans: make(map[uint32]map[reflect.Type][2]EncodePlan),

		TryWrapEncodePlanFuncs: []TryWrapEncodePlanFunc{
			TryWrapDerefPointerEncodePlan,
			TryWrapBuiltinTypeEncodePlan,
			TryWrapFindUnderlyingTypeEncodePlan,
			TryWrapStringerEncodePlan,
			TryWrapStructEncodePlan,
			TryWrapSliceEncodePlan,
			TryWrapMultiDimSliceEncodePlan,
			TryWrapArrayEncodePlan,
		},

		TryWrapScanPlanFuncs: []TryWrapScanPlanFunc{
			TryPointerPointerScanPlan,
			TryWrapBuiltinTypeScanPlan,
			TryFindUnderlyingTypeScanPlan,
			TryWrapStructScanPlan,
			TryWrapPtrSliceScanPlan,
			TryWrapPtrMultiDimSliceScanPlan,
			TryWrapPtrArrayScanPlan,
		},
	}
}
```

`Map` 以 OID/名字/Go 反射类型为索引，保存 `oidToType`、`nameToType`、`reflectTypeToName`、预计算的首选格式码、`reflectTypeToType` 与按 OID 和反射类型缓存的 `memoizedEncodePlans`。两个公开切片 `TryWrapEncodePlanFuncs` 与 `TryWrapScanPlanFuncs` 决定 wrapper 的尝试顺序，注释建议自定义函数通常应前置而不是追加，因为默认函数大多应最后运行。`NewMap` 先用 `sync.Once` 初始化 `defaultMap`，然后构造新的空 map，并依次安装编码 wrapper：解引用指针、内建类型、底层类型、`Stringer`、结构体、切片、多维切片、数组；扫描 wrapper：指针的指针、内建类型、底层类型、结构体、切片指针、多维切片指针、数组指针。

### 2. 类型注册、默认映射与 FormatCodeForOID

原文件 `pgtype/pgtype.go` L274-298：
```go
// RegisterType registers a data type with the [Map]. t must not be mutated after it is registered.
func (m *Map) RegisterType(t *Type) {
	m.oidToType[t.OID] = t
	m.nameToType[t.Name] = t
	m.oidToFormatCode[t.OID] = t.Codec.PreferredFormat()

	// Invalidated by type registration
	m.reflectTypeToType = nil
	for k := range m.memoizedEncodePlans {
		delete(m.memoizedEncodePlans, k)
	}
}

// RegisterDefaultPgType registers a mapping of a Go type to a PostgreSQL type name. Typically the data type to be
// encoded or decoded is determined by the PostgreSQL OID. But if the OID of a value to be encoded or decoded is
// unknown, this additional mapping will be used by TypeForValue to determine a suitable data type.
func (m *Map) RegisterDefaultPgType(value any, name string) {
	m.reflectTypeToName[reflect.TypeOf(value)] = name

	// Invalidated by type registration
	m.reflectTypeToType = nil
	for k := range m.memoizedEncodePlans {
		delete(m.memoizedEncodePlans, k)
	}
}
```

`RegisterType` 把类型写入 OID、名字与首选格式码三个表，然后清空 `reflectTypeToType` 缓存并删除全部 `memoizedEncodePlans`，保证后续编码/解码计划反映新注册；注释要求注册后的 `Type` 不得再修改。`RegisterDefaultPgType` 只记录 Go 类型（`reflect.TypeOf(value)`）到 PostgreSQL 类型名的映射，并同样使反射类型缓存与已记忆编码计划失效。

原文件 `pgtype/pgtype.go` L345-357：
```go
// FormatCodeForOID returns the preferred format code for type oid. If the type is not registered it returns the text
// format code.
func (m *Map) FormatCodeForOID(oid uint32) int16 {
	if fc, ok := m.oidToFormatCode[oid]; ok {
		return fc
	}

	if fc, ok := defaultMap.oidToFormatCode[oid]; ok {
		return fc
	}

	return TextFormatCode
}
```

`FormatCodeForOID` 先查当前 `Map` 的 `oidToFormatCode`，再查 `defaultMap` 的 `oidToFormatCode`，两者都未命中的未知 OID 一律回退到 `TextFormatCode`。因此未注册类型的参数在 `QueryExecModeExec` 或默认结果格式选择中会使用文本格式，未知结果列在 `Rows.Values` 中也会按文本格式处理。

原文件 `pgtype/pgtype_default.go` L49-94：
```go
	// Base types
	defaultMap.RegisterType(&Type{Name: "aclitem", OID: ACLItemOID, Codec: &TextFormatOnlyCodec{TextCodec{}}})
	defaultMap.RegisterType(&Type{Name: "bit", OID: BitOID, Codec: BitsCodec{}})
	defaultMap.RegisterType(&Type{Name: "bool", OID: BoolOID, Codec: BoolCodec{}})
	defaultMap.RegisterType(&Type{Name: "box", OID: BoxOID, Codec: BoxCodec{}})
	defaultMap.RegisterType(&Type{Name: "bpchar", OID: BPCharOID, Codec: TextCodec{}})
	defaultMap.RegisterType(&Type{Name: "bytea", OID: ByteaOID, Codec: ByteaCodec{}})
	defaultMap.RegisterType(&Type{Name: "char", OID: QCharOID, Codec: QCharCodec{}})
	defaultMap.RegisterType(&Type{Name: "cid", OID: CIDOID, Codec: Uint32Codec{}})
	defaultMap.RegisterType(&Type{Name: "cidr", OID: CIDROID, Codec: InetCodec{}})
	defaultMap.RegisterType(&Type{Name: "circle", OID: CircleOID, Codec: CircleCodec{}})
	defaultMap.RegisterType(&Type{Name: "date", OID: DateOID, Codec: DateCodec{}})
	defaultMap.RegisterType(&Type{Name: "float4", OID: Float4OID, Codec: Float4Codec{}})
	defaultMap.RegisterType(&Type{Name: "float8", OID: Float8OID, Codec: Float8Codec{}})
	defaultMap.RegisterType(&Type{Name: "inet", OID: InetOID, Codec: InetCodec{}})
	defaultMap.RegisterType(&Type{Name: "int2", OID: Int2OID, Codec: Int2Codec{}})
	defaultMap.RegisterType(&Type{Name: "int4", OID: Int4OID, Codec: Int4Codec{}})
	defaultMap.RegisterType(&Type{Name: "int8", OID: Int8OID, Codec: Int8Codec{}})
	defaultMap.RegisterType(&Type{Name: "interval", OID: IntervalOID, Codec: IntervalCodec{}})
	defaultMap.RegisterType(&Type{Name: "json", OID: JSONOID, Codec: &JSONCodec{Marshal: json.Marshal, Unmarshal: json.Unmarshal}})
	defaultMap.RegisterType(&Type{Name: "jsonb", OID: JSONBOID, Codec: &JSONBCodec{Marshal: json.Marshal, Unmarshal: json.Unmarshal}})
	defaultMap.RegisterType(&Type{Name: "jsonpath", OID: JSONPathOID, Codec: &TextFormatOnlyCodec{TextCodec{}}})
	defaultMap.RegisterType(&Type{Name: "line", OID: LineOID, Codec: LineCodec{}})
	defaultMap.RegisterType(&Type{Name: "lseg", OID: LsegOID, Codec: LsegCodec{}})
	defaultMap.RegisterType(&Type{Name: "macaddr8", OID: Macaddr8OID, Codec: MacaddrCodec{}})
	defaultMap.RegisterType(&Type{Name: "macaddr", OID: MacaddrOID, Codec: MacaddrCodec{}})
	defaultMap.RegisterType(&Type{Name: "name", OID: NameOID, Codec: TextCodec{}})
	defaultMap.RegisterType(&Type{Name: "numeric", OID: NumericOID, Codec: NumericCodec{}})
	defaultMap.RegisterType(&Type{Name: "oid", OID: OIDOID, Codec: Uint32Codec{}})
	defaultMap.RegisterType(&Type{Name: "oid8", OID: OID8OID, Codec: Uint64Codec{}})
	defaultMap.RegisterType(&Type{Name: "path", OID: PathOID, Codec: PathCodec{}})
	defaultMap.RegisterType(&Type{Name: "point", OID: PointOID, Codec: PointCodec{}})
	defaultMap.RegisterType(&Type{Name: "polygon", OID: PolygonOID, Codec: PolygonCodec{}})
	defaultMap.RegisterType(&Type{Name: "record", OID: RecordOID, Codec: RecordCodec{}})
	defaultMap.RegisterType(&Type{Name: "text", OID: TextOID, Codec: TextCodec{}})
	defaultMap.RegisterType(&Type{Name: "tid", OID: TIDOID, Codec: TIDCodec{}})
	defaultMap.RegisterType(&Type{Name: "tsvector", OID: TSVectorOID, Codec: TSVectorCodec{}})
	defaultMap.RegisterType(&Type{Name: "time", OID: TimeOID, Codec: TimeCodec{}})
	defaultMap.RegisterType(&Type{Name: "timestamp", OID: TimestampOID, Codec: &TimestampCodec{}})
	defaultMap.RegisterType(&Type{Name: "timestamptz", OID: TimestamptzOID, Codec: &TimestamptzCodec{}})
	defaultMap.RegisterType(&Type{Name: "unknown", OID: UnknownOID, Codec: TextCodec{}})
	defaultMap.RegisterType(&Type{Name: "uuid", OID: UUIDOID, Codec: UUIDCodec{}})
	defaultMap.RegisterType(&Type{Name: "varbit", OID: VarbitOID, Codec: BitsCodec{}})
	defaultMap.RegisterType(&Type{Name: "varchar", OID: VarcharOID, Codec: TextCodec{}})
	defaultMap.RegisterType(&Type{Name: "xid", OID: XIDOID, Codec: Uint32Codec{}})
	defaultMap.RegisterType(&Type{Name: "xid8", OID: XID8OID, Codec: Uint64Codec{}})
```

`initDefaultMap` 的“Base types”区段按 OID 注册了 45 个基础类型（从 `aclitem`、`bit`、`bool` 一直到 `xid8`）：其中 `json`/`jsonb` 使用带 `json.Marshal`/`json.Unmarshal` 的 `JSONCodec`，`xml` 使用带自定义 `Marshal` 与包装 `Unmarshal` 的 `XMLElement` 结构（处理 `xml.Unmarshal` 不支持 `*any` 的情况），其余映射到各自的文本、数值、时间、网络或几何 Codec。同函数在 L115-L129 继续注册六种 range 与六种 multirange，L131 之后注册数组类型；这里展示的基础类型列表表明默认 Map 支持的二进制/文本 Codec 覆盖面。

### 3. PlanScan 的快捷路径、Codec 委托、sql.Scanner 与 wrapper

原文件 `pgtype/pgtype.go` L1086-1178：
```go
// PlanScan prepares a plan to scan a value into target.
func (m *Map) PlanScan(oid uint32, formatCode int16, target any) ScanPlan {
	return m.planScan(oid, formatCode, target, 0)
}

func (m *Map) planScan(oid uint32, formatCode int16, target any, depth int) ScanPlan {
	if depth > 8 {
		return &scanPlanFail{m: m, oid: oid, formatCode: formatCode}
	}

	if target == nil {
		return &scanPlanFail{m: m, oid: oid, formatCode: formatCode}
	}

	if _, ok := target.(*UndecodedBytes); ok {
		return scanPlanAnyToUndecodedBytes{}
	}

	switch formatCode {
	case BinaryFormatCode:
		if _, ok := target.(*string); ok {
			switch oid {
			case TextOID, VarcharOID:
				return scanPlanString{}
			}
		}
	case TextFormatCode:
		switch target.(type) {
		case *string:
			return scanPlanString{}
		case *[]byte:
			if oid != ByteaOID {
				return scanPlanAnyTextToBytes{}
			}
		case TextScanner:
			return scanPlanTextAnyToTextScanner{}
		}
	}

	var dt *Type

	if dataType, ok := m.TypeForOID(oid); ok {
		dt = dataType
	} else if dataType, ok := m.TypeForValue(target); ok {
		dt = dataType
		oid = dt.OID // Preserve assumed OID in case we are recursively called below.
	}

	if dt != nil {
		if plan := dt.Codec.PlanScan(m, oid, formatCode, target); plan != nil {
			return plan
		}
	}

	// This needs to happen before trying m.TryWrapScanPlanFuncs. Otherwise, a sql.Scanner would not get called if it was
	// defined on a type that could be unwrapped such as `type myString string`.
	//
	//  https://github.com/jackc/pgtype/issues/197
	if _, ok := target.(sql.Scanner); ok {
		if dt == nil {
			return &scanPlanSQLScanner{formatCode: formatCode}
		} else {
			return &scanPlanCodecSQLScanner{c: dt.Codec, m: m, oid: oid, formatCode: formatCode}
		}
	}

	for _, f := range m.TryWrapScanPlanFuncs {
		if wrapperPlan, nextDst, ok := f(target); ok {
			if nextPlan := m.planScan(oid, formatCode, nextDst, depth+1); nextPlan != nil {
				if _, failed := nextPlan.(*scanPlanFail); !failed {
					wrapperPlan.SetNext(nextPlan)
					return wrapperPlan
				}
			}
		}
	}

	if _, ok := target.(*any); ok {
		var codec Codec
		if dt != nil {
			codec = dt.Codec
		} else {
			if formatCode == TextFormatCode {
				codec = TextCodec{}
			} else {
				codec = ByteaCodec{}
			}
		}
		return &pointerEmptyInterfaceScanPlan{codec: codec, m: m, oid: oid, formatCode: formatCode}
	}

	return &scanPlanFail{m: m, oid: oid, formatCode: formatCode}
}
```

`PlanScan` 委托给带递归深度的 `planScan`，深度超过 8 直接返回 `scanPlanFail`，目标为 nil 也失败。`*UndecodedBytes` 直接获得专门计划。随后有几条快捷路径：二进制格式下仅 `TextOID`/`VarcharOID` 到 `*string` 使用 `scanPlanString`；文本格式下 `*string`、非 `ByteaOID` 的 `*[]byte` 与 `TextScanner` 分别走专门计划。接着按 OID 找 `Type`，找不到则按目标值 `TypeForValue` 推断并把 `oid` 改写为推断类型 OID；有 Codec 就优先 `Codec.PlanScan`。`sql.Scanner` 判断被特意放在 `TryWrapScanPlanFuncs` 之前，注释说明否则定义在可解包类型（如 `type myString string`）上的 `sql.Scanner` 不会被调用；存在 `sql.Scanner` 且有/无类型时分别返回 codec SQL scanner 或通用 SQL scanner。然后按顺序尝试 wrappers，递归深度加一，只接受非 `scanPlanFail` 的下一计划。最后若目标是 `*any`，有类型时用该 Codec，否则文本格式用 `TextCodec`、二进制格式用 `ByteaCodec` 构造扫描计划；其余返回 `scanPlanFail`。

### 4. PlanEncode 与 driver.Valuer 的文本回退

原文件 `pgtype/pgtype.go` L1219-1291：
```go
// PlanEncode returns an EncodePlan for encoding value into PostgreSQL format for oid and format. If no plan can be
// found then nil is returned.
func (m *Map) PlanEncode(oid uint32, format int16, value any) EncodePlan {
	return m.planEncodeDepth(oid, format, value, 0)
}

func (m *Map) planEncodeDepth(oid uint32, format int16, value any, depth int) EncodePlan {
	// Guard against infinite recursion.
	if depth > 8 {
		return nil
	}

	oidMemo := m.memoizedEncodePlans[oid]
	if oidMemo == nil {
		oidMemo = make(map[reflect.Type][2]EncodePlan)
		m.memoizedEncodePlans[oid] = oidMemo
	}
	targetReflectType := reflect.TypeOf(value)
	typeMemo := oidMemo[targetReflectType]
	plan := typeMemo[format]
	if plan == nil {
		plan = m.planEncode(oid, format, value, depth)
		typeMemo[format] = plan
		oidMemo[targetReflectType] = typeMemo
	}

	return plan
}

func (m *Map) planEncode(oid uint32, format int16, value any, depth int) EncodePlan {
	if format == TextFormatCode {
		switch value.(type) {
		case string:
			return encodePlanStringToAnyTextFormat{}
		case TextValuer:
			return encodePlanTextValuerToAnyTextFormat{}
		}
	}

	var dt *Type
	if dataType, ok := m.TypeForOID(oid); ok {
		dt = dataType
	} else {
		// If no type for the OID was found, then either it is unknowable (e.g. the simple protocol) or it is an
		// unregistered type. In either case try to find the type and OID that matches the value (e.g. a []byte would be
		// registered to PostgreSQL bytea).
		if dataType, ok := m.TypeForValue(value); ok {
			dt = dataType
			oid = dt.OID // Preserve assumed OID in case we are recursively called below.
		}
	}

	if dt != nil {
		if plan := dt.Codec.PlanEncode(m, oid, format, value); plan != nil {
			return plan
		}
	}

	for _, f := range m.TryWrapEncodePlanFuncs {
		if wrapperPlan, nextValue, ok := f(value); ok {
			if nextPlan := m.planEncodeDepth(oid, format, nextValue, depth+1); nextPlan != nil {
				wrapperPlan.SetNext(nextPlan)
				return wrapperPlan
			}
		}
	}

	if _, ok := value.(driver.Valuer); ok {
		return &encodePlanDriverValuer{m: m, oid: oid, formatCode: format}
	}

	return nil
}
```

`PlanEncode` 通过 `planEncodeDepth` 做记忆化：深度超过 8 返回 nil；按 OID 找或创建 `map[reflect.Type][2]EncodePlan`，以 `reflect.TypeOf(value)` 与格式码作为二级键，未命中才调用 `planEncode` 并把结果（包括 nil）写回缓存。`planEncode` 文本格式对直接的 `string` 与 `TextValuer` 有通用快捷计划；随后按 OID 或用 `TypeForValue` 推断类型；Codec 的 `PlanEncode` 优先；再依次尝试编码 wrappers（递归深度加一）；若值实现 `driver.Valuer` 则返回 `encodePlanDriverValuer`；否则返回 nil。

原文件 `pgtype/pgtype.go` L1314-1361：
```go
type encodePlanDriverValuer struct {
	m          *Map
	oid        uint32
	formatCode int16
}

func (plan *encodePlanDriverValuer) Encode(value any, buf []byte) (newBuf []byte, err error) {
	dv := value.(driver.Valuer)
	if dv == nil {
		return nil, nil
	}
	v, err := dv.Value()
	if err != nil {
		return nil, err
	}
	if v == nil {
		return nil, nil
	}

	newBuf, err = plan.m.Encode(plan.oid, plan.formatCode, v, buf)
	if err == nil {
		return newBuf, nil
	}

	s, ok := v.(string)
	if !ok {
		return nil, err
	}

	var scannedValue any
	scanErr := plan.m.Scan(plan.oid, TextFormatCode, []byte(s), &scannedValue)
	if scanErr != nil {
		return nil, err
	}

	// Prevent infinite loop. We can't encode this. See https://github.com/jackc/pgx/issues/1331.
	if reflect.TypeOf(value) == reflect.TypeOf(scannedValue) {
		return nil, fmt.Errorf("tried to encode %v via encoding to text and scanning but failed due to receiving same type back", value)
	}

	var err2 error
	newBuf, err2 = plan.m.Encode(plan.oid, BinaryFormatCode, scannedValue, buf)
	if err2 != nil {
		return nil, err
	}

	return newBuf, nil
}
```

`encodePlanDriverValuer.Encode` 处理 `driver.Valuer`：若接口值为 nil 返回 nil；调用 `Value()` 出错直接返回；返回值为 nil 视为 NULL。否则先尝试以目标 OID 与所需格式编码该值；成功即返回。失败时仅当 `Value()` 返回的是 `string` 才继续回退：用文本格式把该字符串 `Scan` 成某个 `scannedValue`，若扫描失败返回原始编码错误；若 `reflect.TypeOf(value) == reflect.TypeOf(scannedValue)`，为防止无限循环返回 `tried to encode %v via encoding to text and scanning but failed due to receiving same type back`（注释指向 issue 1331）；否则用二进制格式编码 `scannedValue` 并返回，第二次仍失败时返回第一次的错误。

### 5. Map.Encode 的 typed nil 与 NULL 语义

原文件 `pgtype/pgtype.go` L2004-2032：
```go
// Encode appends the encoded bytes of value to buf. If value is the SQL value NULL then append nothing and return
// (nil, nil). The caller of Encode is responsible for writing the correct NULL value or the length of the data
// written.
func (m *Map) Encode(oid uint32, formatCode int16, value any, buf []byte) (newBuf []byte, err error) {
	if isNil, callNilDriverValuer := isNilDriverValuer(value); isNil {
		if callNilDriverValuer {
			newBuf, err = (&encodePlanDriverValuer{m: m, oid: oid, formatCode: formatCode}).Encode(value, buf)
			if err != nil {
				return nil, newEncodeError(value, m, oid, formatCode, err)
			}

			return newBuf, nil
		} else {
			return nil, nil
		}
	}

	plan := m.PlanEncode(oid, formatCode, value)
	if plan == nil {
		return nil, newEncodeError(value, m, oid, formatCode, errors.New("cannot find encode plan"))
	}

	newBuf, err = plan.Encode(value, buf)
	if err != nil {
		return nil, newEncodeError(value, m, oid, formatCode, err)
	}

	return newBuf, nil
}
```

`Map.Encode` 的注释说明 SQL NULL 编码为不追加任何字节并返回 `(nil, nil)`，调用方负责写入 NULL 长度或数据长度。函数先调用 `isNilDriverValuer(value)` 判断 nil 语义：若是 nil 且需要调用 nil `driver.Valuer`，则通过 `encodePlanDriverValuer` 执行用户的 `Value()`；否则直接返回 `nil, nil`（即普通 nil 与 typed nil 不经过 Codec 直接变 SQL NULL）。非 nil 路径先 `PlanEncode`，找不到计划返回包装了 `cannot find encode plan` 的 `newEncodeError`；调用计划编码，出错同样包装为 `newEncodeError`。

原文件 `pgtype/doc.go` L145-153：
```go
Encoding Typed Nils

pgtype encodes untyped and typed nils (e.g. nil and []byte(nil)) to the SQL NULL value without going through the [Codec]
system. This means that [Codec]s and other encoding logic do not have to handle nil or *T(nil).

However, [database/sql] compatibility requires Value to be called on T(nil) when T implements [database/sql/driver.Valuer]. Therefore,
[database/sql/driver.Valuer] values are only considered NULL when *T(nil) where [database/sql/driver.Valuer] is implemented on T not on *T. See
https://github.com/golang/go/issues/8415 and
https://github.com/golang/go/commit/0ce1d79a6a771f7449ec493b993ed2a720917870.
```

包文档说明了 typed nil 的规则：pgtype 把无类型与带类型 nil（如 `nil` 与 `[]byte(nil)`）编码为 SQL NULL 且不经过 `Codec` 系统，因此 Codec 和其它编码逻辑不必处理 nil 或 `*T(nil)`。但为兼容 `database/sql`，当 `T` 实现 `driver.Valuer` 时，`T(nil)` 仍必须调用 `Value()`；因此只有 `*T(nil)` 且 `Valuer` 实现在 `T` 而非 `*T` 上时才被视为 NULL，并引用 Go issue 8415 与提交链接作为依据。

原文件 `pgtype/convert.go` L7-24：
```go
func NullAssignTo(dst any) error {
	dstPtr := reflect.ValueOf(dst)

	// AssignTo dst must always be a pointer
	if dstPtr.Kind() != reflect.Pointer {
		return &nullAssignmentError{dst: dst}
	}

	dstVal := dstPtr.Elem()

	switch dstVal.Kind() {
	case reflect.Pointer, reflect.Slice, reflect.Map:
		dstVal.Set(reflect.Zero(dstVal.Type()))
		return nil
	}

	return &nullAssignmentError{dst: dst}
}
```

`NullAssignTo` 只接受指针目标，否则返回 `nullAssignmentError`；对于指针指向的 `Pointer`、`Slice`、`Map` 种类，把元素设为该类型的零值（nil）并返回 nil；其它种类返回 `nullAssignmentError`。这决定了 NULL 扫描到非指针或基础类型/数组/结构体时不会静默写入零值，而是报错，避免把 NULL 与零值混同。

## 二、pgtype 编解码器与 pgio 二进制读取边界

### 6. bytea 文本十六进制解码

原文件 `pgtype/bytea.go` L192-237：
```go
type scanPlanTextByteaToBytes struct{}

func (scanPlanTextByteaToBytes) Scan(src []byte, dst any) error {
	dstBuf := dst.(*[]byte)
	if src == nil {
		*dstBuf = nil
		return nil
	}

	buf, err := decodeHexBytea(src)
	if err != nil {
		return err
	}
	*dstBuf = buf

	return nil
}

type scanPlanTextByteaToBytesScanner struct{}

func (scanPlanTextByteaToBytesScanner) Scan(src []byte, dst any) error {
	scanner := dst.(BytesScanner)
	buf, err := decodeHexBytea(src)
	if err != nil {
		return err
	}
	return scanner.ScanBytes(buf)
}

func decodeHexBytea(src []byte) ([]byte, error) {
	if src == nil {
		return nil, nil
	}

	if len(src) < 2 || src[0] != '\\' || src[1] != 'x' {
		return nil, fmt.Errorf("invalid hex format")
	}

	buf := make([]byte, (len(src)-2)/2)
	_, err := hex.Decode(buf, src[2:])
	if err != nil {
		return nil, err
	}

	return buf, nil
}
```

`scanPlanTextByteaToBytes.Scan` 对 nil 输入把目标置 nil；否则调用 `decodeHexBytea`并把结果赋给 `*[]byte`；另一个变体 `scanPlanTextByteaToBytesScanner` 在同样解码后调用用户的 `BytesScanner`。`decodeHexBytea` 自身也处理 nil；要求输入至少 2 字节且以 `\x` 开头，否则返回 `invalid hex format`；随后分配 `(len(src)-2)/2` 字节缓冲并用 `hex.Decode` 解码；奇数长度或非法十六进制字符由 `hex.Decode` 返回错误，因此不会静默截断。文本编码对应路径（同文件 L121-L132）写入 `\x` 加十六进制字符串。

### 7. numeric 的内部表示、编码范围与二进制解码

原文件 `pgtype/numeric.go` L16-36：
```go
// PostgreSQL internal numeric storage uses 16-bit "digits" with base of 10,000
const nbase = 10_000

// Numeric's binary representation stores the exponent through a base-10,000
// weight and an int16 dscale. These are also the largest exponents that can be
// safely materialized by the text encoders.
const (
	minNumericExponent = -math.MaxInt16
	maxNumericExponent = math.MaxInt16*4 + 3
)

const (
	pgNumericNaN     = 0x00000000c0000000
	pgNumericNaNSign = 0xc000

	pgNumericPosInf     = 0x00000000d0000000
	pgNumericPosInfSign = 0xd000

	pgNumericNegInf     = 0x00000000f0000000
	pgNumericNegInfSign = 0xf000
)
```

PostgreSQL numeric 的内部存储以 10000 为基数（常量 `nbase = 10_000`），每个 digit 存一个 16 位值。同文件定义可安全文本化的指数量级 `minNumericExponent = -math.MaxInt16` 与 `maxNumericExponent = math.MaxInt16*4 + 3`，以及特殊符号常量：`NaN` 符号 `0xc000`、正无穷 `0xd000`、负无穷 `0xf000`（同时以 32 位常量 `pgNumericNaN`/`pgNumericPosInf`/`pgNumericNegInf` 表示）。这些常量定义了二进制头中 sign 字段的特殊值集合。

原文件 `pgtype/numeric.go` L532-558：
```go
	ndigits := len(wholeDigits) + len(fracDigits)
	if ndigits > math.MaxUint16 {
		return nil, fmt.Errorf("cannot encode numeric: %d digits is out of range", ndigits)
	}
	buf = pgio.AppendUint16(buf, uint16(ndigits))

	var weight int64
	if len(wholeDigits) > 0 {
		weight = int64(len(wholeDigits) - 1)
		if exp > 0 {
			weight += int64(exp) / 4
		}
	} else {
		weight = int64(exp)/4 - 1 + int64(len(fracDigits))
	}
	if weight > math.MaxInt16 || weight < math.MinInt16 {
		return nil, fmt.Errorf("cannot encode numeric: exponent %d is out of range", n.Exp)
	}
	buf = pgio.AppendInt16(buf, int16(weight))

	buf = pgio.AppendInt16(buf, sign)

	var dscale int16
	if n.Exp < 0 {
		dscale = int16(-n.Exp)
	}
	buf = pgio.AppendInt16(buf, dscale)
```

二进制编码在拼装整数部分与小数部分后计算 `ndigits := len(wholeDigits) + len(fracDigits)`；若超过 `math.MaxUint16` 返回 `cannot encode numeric: %d digits is out of range`，否则写入 uint16 计数。随后按整数位数、指数与小数位数计算 base-10000 的 weight，若超出 int16 范围返回 `cannot encode numeric: exponent %d is out of range`；再写入 int16 weight、sign 与 dscale（`Exp < 0` 时取 `-Exp`），之后倒序写整数 digits。这里的两处显式范围检查保证写出的协议字段不会溢出。

原文件 `pgtype/numeric.go` L674-737：
```go
func (scanPlanBinaryNumericToNumericScanner) Scan(src []byte, dst any) error {
	scanner := dst.(NumericScanner)

	if src == nil {
		return scanner.ScanNumeric(Numeric{})
	}

	r := pgio.NewReader(src)

	ndigits := r.Uint16()
	weight := r.Int16()
	sign := r.Uint16()
	dscale := r.Int16()
	if err := r.Err(); err != nil {
		return fmt.Errorf("numeric incomplete: %w", err)
	}

	switch sign {
	case pgNumericNaNSign:
		return scanner.ScanNumeric(Numeric{NaN: true, Valid: true})
	case pgNumericPosInfSign:
		return scanner.ScanNumeric(Numeric{InfinityModifier: Infinity, Valid: true})
	case pgNumericNegInfSign:
		return scanner.ScanNumeric(Numeric{InfinityModifier: NegativeInfinity, Valid: true})
	}

	if ndigits == 0 {
		return scanner.ScanNumeric(Numeric{Int: big.NewInt(0), Valid: true})
	}

	if r.Remaining() < int(ndigits)*2 {
		return fmt.Errorf("numeric incomplete %v", src)
	}

	accum := &big.Int{}

	// int(ndigits) before the addition: ndigits is a uint16, so ndigits+3
	// would wrap for counts above 65532 and skip the loop entirely.
	for i := 0; i < (int(ndigits)+3)/4; i++ {
		int64accum, digitsRead := nbaseDigitsToInt64(r, int(ndigits)-i*4)

		if i > 0 {
			var mul *big.Int
			switch digitsRead {
			case 1:
				mul = bigNBase
			case 2:
				mul = bigNBaseX2
			case 3:
				mul = bigNBaseX3
			case 4:
				mul = bigNBaseX4
			default:
				return fmt.Errorf("invalid digitsRead: %d (this can't happen)", digitsRead)
			}
			accum.Mul(accum, mul)
		}

		accum.Add(accum, big.NewInt(int64accum))
	}

	if err := r.Finish(); err != nil {
		return fmt.Errorf("numeric: %w", err)
	}
```

二进制 numeric 扫描通过 `pgio.NewReader` 读取 8 字节头：`ndigits`（uint16）、`weight`（int16）、`sign`（uint16）、`dscale`（int16）；若 `r.Err()` 非 nil 返回 `numeric incomplete: %w`。`sign` 命中 NaN、正无穷、负无穷常量时立即返回相应特殊值；`ndigits == 0` 返回 0。随后检查剩余字节至少 `int(ndigits)*2`，不足返回 `numeric incomplete`；循环次数写成 `(int(ndigits)+3)/4`，注释特别说明先把 `ndigits` 转 int 再相加，否则 uint16 的 `ndigits+3` 在 65532 以上会回绕并跳过整个循环。每轮用 `nbaseDigitsToInt64` 读最多 4 个 digit 并按 10000 的幂累乘累加到 `big.Int`；循环结束调用 `r.Finish()` 拒绝尾随字节；最后按 `(int32(weight)-int32(ndigits)+1)*4` 计算指数并继续处理小数位。特殊值分支与零值分支在 `r.Finish()` 之前直接返回，不检查尾随字节。

原文件 `pgtype/numeric.go` L805-831：
```go
type scanPlanBinaryNumericToInt64Scanner struct{}

func (scanPlanBinaryNumericToInt64Scanner) Scan(src []byte, dst any) error {
	scanner := dst.(Int64Scanner)

	if src == nil {
		return scanner.ScanInt64(Int8{})
	}

	var n Numeric

	err := scanPlanBinaryNumericToNumericScanner{}.Scan(src, &n)
	if err != nil {
		return err
	}

	bigInt, err := n.toBigInt()
	if err != nil {
		return err
	}

	if !bigInt.IsInt64() {
		return fmt.Errorf("%v is out of range for int64", bigInt)
	}

	return scanner.ScanInt64(Int8{Int64: bigInt.Int64(), Valid: true})
}
```

扫描到 `Int64Scanner` 的路径先复用二进制 numeric 扫描把输入解析为 `Numeric`，再调用 `n.toBigInt()` 转换；若返回错误直接传播；若 `!bigInt.IsInt64()` 返回 `%v is out of range for int64`；否则把 `bigInt.Int64()` 与 `Valid: true` 交给 `scanner.ScanInt64`。这为重载的 numeric 值提供明确的 int64 范围拒绝而不是静默截断。

### 8. array 二进制与文本解码的维度校验

原文件 `pgtype/array_codec.go` L273-316：
```go
func (c *ArrayCodec) decodeBinary(m *Map, arrayOID uint32, src []byte, array ArraySetter) error {
	r := pgio.NewReader(src)
	var arrayHeader arrayHeader
	err := arrayHeader.DecodeBinary(r)
	if err != nil {
		return err
	}

	elementCount := cardinality(arrayHeader.Dimensions)
	// Each element carries at minimum a 4-byte length header, so elementCount cannot exceed the
	// remaining bytes / 4. This bounds the allocation in SetDimensions and the loop below against a
	// malicious server claiming huge dimensions in a small message.
	if maxElements := r.Remaining() / 4; elementCount > maxElements {
		return fmt.Errorf("array claims %d elements but only %d bytes remain", elementCount, r.Remaining())
	}

	err = array.SetDimensions(arrayHeader.Dimensions)
	if err != nil {
		return err
	}

	if elementCount == 0 {
		return r.Finish()
	}

	elementScanPlan := c.ElementType.Codec.PlanScan(m, c.ElementType.OID, BinaryFormatCode, array.ScanIndex(0))
	if elementScanPlan == nil {
		elementScanPlan = m.PlanScan(c.ElementType.OID, BinaryFormatCode, array.ScanIndex(0))
	}

	for i := range elementCount {
		elem := array.ScanIndex(i)
		elemSrc, _ := r.Value()
		if err := r.Err(); err != nil {
			return fmt.Errorf("array element %d: %w", i, err)
		}
		err = elementScanPlan.Scan(elemSrc, elem)
		if err != nil {
			return fmt.Errorf("failed to scan array element %d: %w", i, err)
		}
	}

	return r.Finish()
}
```

`ArrayCodec.decodeBinary` 用 `pgio.NewReader` 解码数组头后计算 `elementCount := cardinality(Dimensions)`。注释说明每个元素至少带 4 字节长度头，因此元素数不能超过 `r.Remaining()/4`；代码计算 `maxElements`，若 `elementCount > maxElements` 返回 `array claims %d elements but only %d bytes remain`，从而约束 `SetDimensions` 分配与后续循环，防止恶意服务端用小消息声称巨大维度。通过后调用 `SetDimensions`；元素数为 0 时直接 `r.Finish()`；否则为第一个元素规划 ScanPlan，循环读取每个 `r.Value()`（-1 为 NULL，其它负值错误），检查 `r.Err()` 并扫描，错误包装元素下标；最后 `r.Finish()` 拒绝尾随字节。

原文件 `pgtype/array_codec.go` L318-358：
```go
func (c *ArrayCodec) decodeText(m *Map, arrayOID uint32, src []byte, array ArraySetter) error {
	uta, err := parseUntypedTextArray(string(src), c.delimiter())
	if err != nil {
		return err
	}

	// The element loop below indexes the value sized by SetDimensions, so the
	// dimensions and the parsed elements must agree.
	if elementCount := cardinality(uta.Dimensions); elementCount != len(uta.Elements) {
		return fmt.Errorf("array dimensions describe %d elements but %d were parsed", elementCount, len(uta.Elements))
	}

	err = array.SetDimensions(uta.Dimensions)
	if err != nil {
		return err
	}

	if len(uta.Elements) == 0 {
		return nil
	}

	elementScanPlan := c.ElementType.Codec.PlanScan(m, c.ElementType.OID, TextFormatCode, array.ScanIndex(0))
	if elementScanPlan == nil {
		elementScanPlan = m.PlanScan(c.ElementType.OID, TextFormatCode, array.ScanIndex(0))
	}

	for i, s := range uta.Elements {
		elem := array.ScanIndex(i)
		var elemSrc []byte
		if s != "NULL" || uta.Quoted[i] {
			elemSrc = []byte(s)
		}

		err = elementScanPlan.Scan(elemSrc, elem)
		if err != nil {
			return err
		}
	}

	return nil
}
```

`ArrayCodec.decodeText` 先调用 `parseUntypedTextArray` 解析文本数组，并检查维度基数是否等于解析出的元素数量：不等返回 `array dimensions describe %d elements but %d were parsed`，注释说明后续循环会按 `SetDimensions` 分配的大小索引元素，因此必须在扫描前验证一致。通过后 `SetDimensions`；无元素直接返回；为文本格式规划元素 ScanPlan；遍历每个元素时，仅当字符串不是字面 `NULL` 或该元素带引号时才把 `[]byte(s)` 作为非 NULL 源传入，最后调用元素计划扫描；这个过程本身不调用 `Finish` 而是依赖解析器消费完整字符串。

### 9. range 边界解引用与 RangeScanner 的二进制计划

原文件 `pgtype/range_codec.go` L244-259：
```go
// derefAnyRangeBound returns the value held by v when v is a *any. Range[any], which is what RangeCodec.DecodeValue
// returns, reports its bounds as *any. No encode plan can be found for a pointer to an interface, so the bound value
// must be unwrapped before planning.
func derefAnyRangeBound(v any) any {
	if p, ok := v.(*any); ok && p != nil {
		return *p
	}
	return v
}

func quoteRangeBoundIfNeeded(src string) string {
	if src == "" || strings.ContainsAny(src, "\"\\,()[]") {
		return quoteArrayElement(src)
	}
	return src
}
```

`derefAnyRangeBound` 在值为非 nil 的 `*any` 时返回其指向内容，否则原样返回；注释说明 `RangeCodec.DecodeValue` 返回的 `Range[any]` 以 `*any` 的形式报告边界，而编码计划无法为“指向接口的指针”找到计划，所以必须先解包。`quoteRangeBoundIfNeeded` 在文本为空或包含双引号、反斜杠、逗号、圆括号、方括号中任一字符时调用 `quoteArrayElement` 加引号，其余情况原样返回，用于文本 range 边界转义。

原文件 `pgtype/range_codec.go` L261-324：
```go
func (c *RangeCodec) PlanScan(m *Map, oid uint32, format int16, target any) ScanPlan {
	switch format {
	case BinaryFormatCode:
		if _, ok := target.(RangeScanner); ok {
			return &scanPlanBinaryRangeToRangeScanner{rc: c, m: m}
		}
	case TextFormatCode:
		if _, ok := target.(RangeScanner); ok {
			return &scanPlanTextRangeToRangeScanner{rc: c, m: m}
		}
	}

	return nil
}

type scanPlanBinaryRangeToRangeScanner struct {
	rc *RangeCodec
	m  *Map
}

func (plan *scanPlanBinaryRangeToRangeScanner) Scan(src []byte, target any) error {
	rangeScanner := target.(RangeScanner)

	if src == nil {
		return rangeScanner.ScanNull()
	}

	ubr, err := parseUntypedBinaryRange(src)
	if err != nil {
		return err
	}

	if ubr.LowerType == Empty {
		return rangeScanner.SetBoundTypes(ubr.LowerType, ubr.UpperType)
	}

	lowerTarget, upperTarget := rangeScanner.ScanBounds()

	if ubr.LowerType == Inclusive || ubr.LowerType == Exclusive {
		lowerPlan := plan.m.PlanScan(plan.rc.ElementType.OID, BinaryFormatCode, lowerTarget)
		if lowerPlan == nil {
			return fmt.Errorf("cannot scan into %v from range element", lowerTarget)
		}

		err = lowerPlan.Scan(ubr.Lower, lowerTarget)
		if err != nil {
			return fmt.Errorf("cannot scan into %v from range element: %w", lowerTarget, err)
		}
	}

	if ubr.UpperType == Inclusive || ubr.UpperType == Exclusive {
		upperPlan := plan.m.PlanScan(plan.rc.ElementType.OID, BinaryFormatCode, upperTarget)
		if upperPlan == nil {
			return fmt.Errorf("cannot scan into %v from range element", upperTarget)
		}

		err = upperPlan.Scan(ubr.Upper, upperTarget)
		if err != nil {
			return fmt.Errorf("cannot scan into %v from range element: %w", upperTarget, err)
		}
	}

	return rangeScanner.SetBoundTypes(ubr.LowerType, ubr.UpperType)
}
```

`RangeCodec.PlanScan` 只支持实现 `RangeScanner` 的目标：二进制格式返回二进制计划，文本格式返回文本计划，其它目标一律返回 nil。二进制计划的 `Scan` 在 src 为 nil 时调用 `rangeScanner.ScanNull()`；否则 `parseUntypedBinaryRange` 解析未类型化范围，若 `LowerType == Empty` 直接 `SetBoundTypes` 并返回。非空时调用 `ScanBounds()` 取得下界与上界目标，对 Inclusive/Exclusive 的边界分别用元素类型 OID 与二进制格式 `PlanScan` 得到计划；若无计划返回 `cannot scan into %v from range element`，扫描失败则包装底层错误返回；最后统一设置上下界类型。文本计划在 L326 之后采用平行结构。

### 10. UUID 二进制长度检查与 pgio.Reader

原文件 `pgtype/uuid.go` L211-247：
```go
type scanPlanBinaryUUIDToUUIDScanner struct{}

func (scanPlanBinaryUUIDToUUIDScanner) Scan(src []byte, dst any) error {
	scanner := dst.(UUIDScanner)

	if src == nil {
		return scanner.ScanUUID(UUID{})
	}

	if len(src) != 16 {
		return fmt.Errorf("invalid length for UUID: %v", len(src))
	}

	uuid := UUID{Valid: true}
	copy(uuid.Bytes[:], src)

	return scanner.ScanUUID(uuid)
}

type scanPlanBinaryUUIDToTextScanner struct{}

func (scanPlanBinaryUUIDToTextScanner) Scan(src []byte, dst any) error {
	scanner := dst.(TextScanner)

	if src == nil {
		return scanner.ScanText(Text{})
	}

	if len(src) != 16 {
		return fmt.Errorf("invalid length for UUID: %v", len(src))
	}

	var buf [16]byte
	copy(buf[:], src)

	return scanner.ScanText(Text{String: encodeUUID(buf), Valid: true})
}
```

二进制 UUID 的两个扫描计划都要求原始字节长度严格为 16：`scanPlanBinaryUUIDToUUIDScanner` 对 nil 输入调用 `ScanUUID(UUID{})`，长度不是 16 返回 `invalid length for UUID: %v`，否则复制 16 字节到 `UUID{Valid: true}` 并回调；`scanPlanBinaryUUIDToTextScanner` 同样在 nil 时回调空 `Text`，长度非 16 报同样错误，正确时复制字节并调用 `encodeUUID` 转成标准文本形式后交给 `TextScanner`。两处长度检查使畸形长度不会进入固定 16 字节数组的复制或格式化逻辑。

原文件 `internal/pgio/read.go` L14-28：
```go
// Reader is a bounds-checked reader for the PostgreSQL binary format. It is
// designed so that decoders of untrusted input cannot forget a length check:
// every read validates against the remaining bytes, and the first failure
// sticks. After a failure all subsequent reads return zero values, so a
// decoder can read an entire structure without intermediate error checks and
// inspect Err or Finish once at the end.
//
// Reads never panic. A decoder that branches on a value it just read (e.g. an
// element count used to size an allocation) should check Err before acting on
// the value.
type Reader struct {
	s   []byte
	rp  int
	err error
}
```

`Reader` 的注释直接给出设计目标：它是为不可信输入设计的带边界检查读取器，每个读取都对照剩余字节校验，首个错误会粘滞（sticky），失败之后所有后续读取返回零值；因此解码器可以连续读取整个结构而不在每一步检查错误，最后统一查看 `Err` 或 `Finish`。注释同时强调读取永不 panic，若解码器要根据刚读出的值分支（例如用元素计数决定分配大小），应当先检查 `Err()` 再使用该值。

原文件 `internal/pgio/read.go` L150-209：
```go
// Count reads an int32 element count and validates it against the remaining
// bytes: the count must be non-negative, and since each element occupies at
// least minElemSize bytes, count*minElemSize must not exceed the remaining
// message. This bounds allocations sized from the count against a malicious
// or corrupt message claiming a huge count. Returns 0 on any failure.
func (r *Reader) Count(minElemSize int) int {
	offset := r.rp
	count := int(r.Int32())
	if r.err != nil {
		return 0
	}
	if count < 0 {
		r.fail(fmt.Errorf("invalid element count %d at offset %d", count, offset))
		return 0
	}
	if minElemSize < 1 {
		minElemSize = 1
	}
	if count > r.Remaining()/minElemSize {
		r.fail(fmt.Errorf("element count %d at offset %d exceeds %d remaining bytes", count, offset, r.Remaining()))
		return 0
	}
	return count
}

// Value reads an int32 length followed by that many bytes — the standard
// PostgreSQL binary representation of a value. A length of -1 means NULL and
// returns (nil, true). Any other negative length is an error. The returned
// slice aliases the source; null is only meaningful if Err returns nil.
func (r *Reader) Value() (data []byte, null bool) {
	offset := r.rp
	length := r.Int32()
	if r.err != nil {
		return nil, false
	}
	if length == -1 {
		return nil, true
	}
	if length < 0 {
		r.fail(fmt.Errorf("invalid value length %d at offset %d", length, offset))
		return nil, false
	}
	return r.Bytes(int(length)), false
}

// Finish returns the first error encountered, or an error if unread bytes
// remain. Decoders that must consume the entire source should end with Finish.
func (r *Reader) Finish() error {
	if r.err != nil {
		return r.err
	}
	if r.rp != len(r.s) {
		return r.errTrailing()
	}
	return nil
}

func (r *Reader) errTrailing() error {
	return fmt.Errorf("%d unexpected trailing bytes at offset %d", len(r.s)-r.rp, r.rp)
}
```

`Count(minElemSize)` 读取 int32 元素数并校验：读取失败返回 0；负数记录 `invalid element count`；`minElemSize < 1` 时归一为 1；若 `count > r.Remaining()/minElemSize` 记录 `element count %d at offset %d exceeds %d remaining bytes` 并返回 0，从而把由计数驱动的分配上界限制在剩余字节可容纳范围内。`Value()` 读取 int32 长度：`-1` 返回 `(nil, true)` 表示 NULL；其它负值记录 `invalid value length`；非负则交给 `Bytes(int(length))`（长度超过剩余会由 `need` 记录 `ErrInsufficientBytes`）。`Finish()` 若已有错误返回该粘滞错误，否则若游标未到末尾返回 `%d unexpected trailing bytes at offset %d`，用于要求消费完整消息的解码器。

## 三、测试与模糊测试中的恶意输入约束

### 11. 禁止裸 binary 读取的静态守护测试

原文件 `pgtype/raw_binary_read_test.go` L12-62：
```go
// rawReadRe matches the byte-order accessors that read an integer out of a
// slice without any bounds check of their own.
var rawReadRe = regexp.MustCompile(`binary\.(BigEndian|LittleEndian)\.Uint(16|32|64)\(`)

// Decoders in this package parse input controlled by the server. Reading an
// integer straight out of the source slice is only safe if the length was
// checked first, and keeping the check and the read as separate statements is
// what produced a long run of index-out-of-range panics on malformed values.
//
// Every read goes through internal/pgio instead: pgio.Reader for values with
// internal structure, where the bounds check is part of each read and the first
// failure is sticky, or the pgio.Uint*Exact functions for a fixed-size value
// that makes up an entire message. Both make the checked form the short form.
//
// This test enforces that. It is the reason the pattern stays gone rather than
// coming back the next time a decoder is added.
func TestNoRawBinaryReadsInDecoders(t *testing.T) {
	entries, err := os.ReadDir(".")
	if err != nil {
		t.Fatal(err)
	}

	var offenders []string
	for _, e := range entries {
		name := e.Name()
		if e.IsDir() || strings.HasSuffix(name, "_test.go") {
			continue
		}
		if filepath.Ext(name) != ".go" && !strings.HasSuffix(name, ".go.erb") {
			continue
		}

		src, err := os.ReadFile(name)
		if err != nil {
			t.Fatal(err)
		}

		for i, line := range strings.Split(string(src), "\n") {
			if rawReadRe.MatchString(line) {
				offenders = append(offenders, filepath.Join("pgtype", name)+":"+strconv.Itoa(i+1)+": "+strings.TrimSpace(line))
			}
		}
	}

	if len(offenders) > 0 {
		t.Errorf("binary decoders must read through internal/pgio, not encoding/binary directly.\n"+
			"Use pgio.Reader for a value with internal structure, or pgio.Uint16Exact/Uint32Exact/Uint64Exact\n"+
			"for a fixed-size value that is the whole message.\n\nFound:\n  %s",
			strings.Join(offenders, "\n  "))
	}
}
```

`rawReadRe` 正则匹配 `binary.BigEndian.Uint16/32/64(` 与 `binary.LittleEndian.Uint16/32/64(`。注释说明本包解码器解析服务端控制的输入，直接从源切片读取整数只有在预先检查长度时才安全，而把检查与读取拆成两条语句曾经导致一长串畸形值引发的 index-out-of-range panic；现在所有读取应通过 `pgio.Reader`（每次读取内含边界检查且错误粘滞）或 `pgio.Uint*Exact`（整个消息都是固定长度值时使用）。`TestNoRawBinaryReadsInDecoders` 读取当前目录条目，跳过目录与 `_test.go`，只检查 `.go` 与 `.go.erb` 文件，逐行匹配正则并收集 `pgtype/<文件>:<行号>: <代码>`，若发现违规就报错并提示改用 pgio。注意该测试通过 `os.ReadDir(".")` 只扫描包目录本身的顶层文件，不递归子目录。

### 12. numeric 大 ndigits 与尾随字节测试

原文件 `pgtype/numeric_malformed_test.go` L12-58：
```go
// The binary numeric digit loop ran (ndigits+3)/4 times, computed in the
// uint16 ndigits was read into. A count above 65532 wrapped that addition to a
// small number, so the loop ran too few times or not at all and the digits
// were silently dropped rather than reported as an error.
func TestNumericBinaryDecodeLargeNDigits(t *testing.T) {
	const ndigits = 65533 // ndigits+3 overflows uint16

	buf := make([]byte, 0, 8+ndigits*2)
	buf = pgio.AppendUint16(buf, ndigits)
	buf = pgio.AppendInt16(buf, 0)  // weight
	buf = pgio.AppendUint16(buf, 0) // sign: positive
	buf = pgio.AppendInt16(buf, 0)  // dscale

	// All digits zero except the least significant, so the accumulated value is
	// exactly 1 and the big.Int multiplications stay cheap.
	buf = append(buf, make([]byte, ndigits*2)...)
	binary.BigEndian.PutUint16(buf[len(buf)-2:], 1)

	m := pgtype.NewMap()
	var n pgtype.Numeric
	plan := m.PlanScan(pgtype.NumericOID, pgtype.BinaryFormatCode, &n)
	require.NotNil(t, plan)
	require.NoError(t, plan.Scan(buf, &n))

	require.True(t, n.Valid)
	require.NotNil(t, n.Int)
	// Before the fix the digits were skipped entirely and this was 0.
	require.Equal(t, int64(1), n.Int.Int64())
	require.Equal(t, int32((0-ndigits+1)*4), n.Exp)
}

// Trailing bytes after the digits a numeric declares are malformed.
func TestNumericBinaryDecodeTrailingBytes(t *testing.T) {
	buf := make([]byte, 0, 12)
	buf = pgio.AppendUint16(buf, 1) // ndigits
	buf = pgio.AppendInt16(buf, 0)  // weight
	buf = pgio.AppendUint16(buf, 0) // sign: positive
	buf = pgio.AppendInt16(buf, 0)  // dscale
	buf = pgio.AppendUint16(buf, 1) // the single digit
	buf = pgio.AppendUint16(buf, 0) // trailing

	m := pgtype.NewMap()
	var n pgtype.Numeric
	plan := m.PlanScan(pgtype.NumericOID, pgtype.BinaryFormatCode, &n)
	require.NotNil(t, plan)
	require.Error(t, plan.Scan(buf, &n))
}
```

`TestNumericBinaryDecodeLargeNDigits` 取 `ndigits = 65533`（注释：`ndigits+3` 在 uint16 中回绕），构造 8 字节头（ndigits、weight=0、sign=0、dscale=0）加 `ndigits*2` 字节的 digit 数组，仅最后一个 uint16 为 1，其余全 0；通过 `Map.PlanScan(NumericOID, BinaryFormatCode, &n)` 扫描，断言无错误、`n.Valid`、`n.Int != nil`、`n.Int.Int64() == 1` 且 `n.Exp == int32((0-ndigits+1)*4)`。注释说明修复前 uint16 加法回绕会让循环只跑少数几次或完全不跑，导致 digits 被静默丢弃而值变成 0。`TestNumericBinaryDecodeTrailingBytes` 构造 ndigits=1、1 个 digit 后再追加一个尾部 uint16，断言扫描必须返回错误。

### 13. array 文本维度不匹配测试

原文件 `pgtype/array_malformed_test.go` L10-22：
```go
// A text array whose dimensions do not agree with the number of parsed
// elements (e.g. `{{{}0}}`) must return an error. The element scan loop
// indexes a value sized from the dimensions, so a mismatch previously
// panicked with a reflect index out of range.
func TestArrayTextDecodeDimensionElementMismatch(t *testing.T) {
	m := pgtype.NewMap()

	for _, src := range []string{`{{{}0}}`, `{{},{1}}`} {
		var v any
		plan := m.PlanScan(pgtype.Int4ArrayOID, pgtype.TextFormatCode, &v)
		require.NotNil(t, plan)
		require.Errorf(t, plan.Scan([]byte(src), &v), "src %q", src)
	}
```

注释说明文本数组的维度若与解析出的元素数量不一致（如 `{{{}0}}`），必须返回错误：元素扫描循环按维度分配大小后索引，过去这种不匹配会触发反射索引越界 panic。`TestArrayTextDecodeDimensionElementMismatch` 对 `{{{}0}}` 与 `{{},{1}}` 两个源字符串使用 `Map.PlanScan(Int4ArrayOID, TextFormatCode, &v)`（目标为 `*any`），断言计划非 nil 且 `plan.Scan` 返回错误。

### 14. FuzzPlanScan 的恶意输入种子与不 panic 契约

原文件 `pgtype/fuzz_scan_test.go` L43-95：
```go
// FuzzPlanScan feeds arbitrary bytes to the scan path of every registered
// codec, in both the text and binary formats. Malformed input — truncated
// messages, length prefixes exceeding the remaining bytes, huge element
// counts — must produce an error, never a panic. The corpus is seeded with
// inputs modeled on previously fixed decoder panics.
func FuzzPlanScan(f *testing.F) {
	m, oids := fuzzScanMap()

	seed := func(oid uint32, format int16, data []byte) {
		idx := slices.Index(oids, oid)
		if idx < 0 {
			f.Fatalf("seed OID %d is not registered", oid)
		}
		f.Add(uint16(idx), byte(format), data)
	}

	// Truncated headers.
	seed(Int4multirangeOID, BinaryFormatCode, []byte{0, 0, 0})
	seed(Int4ArrayOID, BinaryFormatCode, []byte{0, 0, 0, 1, 0, 0, 0, 0})
	seed(RecordOID, BinaryFormatCode, []byte{0, 0, 0, 1, 0, 0})
	seed(999901, BinaryFormatCode, []byte{0, 0, 0, 1, 0, 0, 0, 5})
	// Element counts and length prefixes exceeding the message.
	seed(Int4multirangeOID, BinaryFormatCode, []byte{0xff, 0xff, 0xff, 0xff})
	seed(Int4ArrayOID, BinaryFormatCode, []byte{
		0, 0, 0, 1, // 1 dimension
		0, 0, 0, 0, // no NULLs
		0, 0, 0, 0x17, // element OID int4
		0x7f, 0xff, 0xff, 0xff, // dimension length
		0, 0, 0, 1, // lower bound
	})
	seed(Int4rangeOID, BinaryFormatCode, []byte{0x02, 0xff, 0xff, 0xff, 0x7f})
	seed(TSVectorOID, BinaryFormatCode, []byte{0xff, 0xff, 0xff, 0x7f, 'a'})
	seed(VarbitOID, BinaryFormatCode, []byte{0xff, 0xff, 0xff, 0x7f, 0x01})
	seed(999903, BinaryFormatCode, []byte{0, 0, 0, 2, 0, 0, 0, 0x17, 0xff, 0xff, 0xff, 0x7f})
	// Text-format parsers with hand-rolled tokenizers.
	seed(Int4ArrayOID, TextFormatCode, []byte(`{{1,2},{3}`))
	seed(IntervalOID, TextFormatCode, []byte(`1 -2:03:`))
	seed(PointOID, TextFormatCode, []byte(`(1,`))
	seed(NumericOID, TextFormatCode, []byte(`1e+`))

	f.Fuzz(func(t *testing.T, oidIdx uint16, format byte, data []byte) {
		oid := oids[int(oidIdx)%len(oids)]
		formatCode := int16(format % 2)

		for _, target := range []any{new(any), new(string), new([]byte)} {
			plan := m.PlanScan(oid, formatCode, target)
			if plan == nil {
				continue
			}
			_ = plan.Scan(data, target)
		}
	})
}
```

`FuzzPlanScan` 的注释说明它把任意字节送入 `fuzzScanMap()` 所构建的每个已注册类型（包含 default map 与测试中手动注册的扩展类型）的文本与二进制扫描路径；畸形输入——截断消息、长度前缀超过剩余字节、巨大元素计数——必须产生错误而绝不 panic，种子仿照历史上修复过的解码 panic。代码先取得 OID 列表，`seed` 辅助函数校验 OID 已注册并用 `f.Add(uint16(idx), byte(format), data)` 添加样本；种子包括 multirange/array/record/未知 OID 的截断头，`-1` 元素计数、超大数组维度、range/tsvector/varbit/composite 长度前缀，以及数组、interval、point、numeric 的文本分词畸形样例。fuzz 目标把 `oidIdx` 取模映射到 OID、`format` 取模映射到 0/1，对 `*any`、`*string`、`*[]byte` 三种目标：找到计划就调用 `plan.Scan` 并忽略返回值。该测试文本本身未在专题中运行。
