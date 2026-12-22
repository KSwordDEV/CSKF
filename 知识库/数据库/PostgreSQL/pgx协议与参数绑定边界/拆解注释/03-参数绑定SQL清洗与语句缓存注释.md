拆解注释 03：QueryExecMode、参数编码、SQL 清洗与语句缓存

本篇围绕 pgx 标签 `v5.13.0` 中高层查询与参数绑定边界，节选 26 处源码与测试文本，覆盖 `QueryExecMode` 五种模式、`Exec`/`Query` 分派、`SimpleProtocol` 与 `sanitizeForSimpleQuery`、`ExtendedQueryBuilder` 的参数与结果格式选择、`internal/sanitize` 的词法状态与引号/美元引号/注释处理、`stmtcache` 的语句名与 LRU 失效、`NamedArgs`/`StrictNamedArgs` 重写、`convertSimpleArgument` 以及参数上限 65535 的测试。所有行号均对应固定提交 `1e38d71d74e94fd3b35cbe5b3415109a870d5b91`（标签 `v5.13.0`，提交日期 2026-11-11）的仓库相对路径，代码块由构建脚本从归档原文按 1-based 闭区间逐行抽取，未改动任何字符。全部内容为静态阅读、未安装、未执行、未实测，未运行任何查询、清洗、参数编码或测试。

## 一、QueryExecMode 与查询入口

### 1. 五种 QueryExecMode 的语义与注释中的风险

原文件 `conn.go` L652-709：
```go
type QueryExecMode int32

const (
	_ QueryExecMode = iota

	// Automatically prepare and cache statements. This uses the extended protocol. Queries are executed in a single round
	// trip after the statement is cached. This is the default. If the database schema is modified or the search_path is
	// changed after a statement is cached then the first execution of a previously cached query may fail. e.g. If the
	// number of columns returned by a "SELECT *" changes or the type of a column is changed.
	QueryExecModeCacheStatement

	// Cache statement descriptions (i.e. argument and result types) and assume they do not change. This uses the extended
	// protocol. Queries are executed in a single round trip after the description is cached. If the database schema is
	// modified or the search_path is changed after a statement is cached then the first execution of a previously cached
	// query may fail. e.g. If the number of columns returned by a "SELECT *" changes or the type of a column is changed.
	QueryExecModeCacheDescribe

	// Get the statement description on every execution. This uses the extended protocol. Queries require two round trips
	// to execute. It does not use named prepared statements. But it does use the unnamed prepared statement to get the
	// statement description on the first round trip and then uses it to execute the query on the second round trip. This
	// may cause problems with connection poolers that switch the underlying connection between round trips. It is safe
	// even when the database schema is modified concurrently.
	QueryExecModeDescribeExec

	// Assume the PostgreSQL query parameter types based on the Go type of the arguments. This uses the extended protocol
	// with text formatted parameters and results. Queries are executed in a single round trip. Type mappings can be
	// registered with pgtype.Map.RegisterDefaultPgType. Queries will be rejected that have arguments that are
	// unregistered or ambiguous. e.g. A map[string]string may have the PostgreSQL type json or hstore. Modes that know
	// the PostgreSQL type can use a map[string]string directly as an argument. This mode cannot.
	//
	// On rare occasions user defined types may behave differently when encoded in the text format instead of the binary
	// format. For example, this could happen if a "type RomanNumeral int32" implements fmt.Stringer to format integers as
	// Roman numerals (e.g. 7 is VII). The binary format would properly encode the integer 7 as the binary value for 7.
	// But the text format would encode the integer 7 as the string "VII". As QueryExecModeExec uses the text format, it
	// is possible that changing query mode from another mode to QueryExecModeExec could change the behavior of the query.
	// This should not occur with types pgx supports directly and can be avoided by registering the types with
	// pgtype.Map.RegisterDefaultPgType and implementing the appropriate type interfaces. In the cas of RomanNumeral, it
	// should implement pgtype.Int64Valuer.
	QueryExecModeExec

	// Use the simple protocol. Assume the PostgreSQL query parameter types based on the Go type of the arguments. This is
	// especially significant for []byte values. []byte values are encoded as PostgreSQL bytea. string must be used
	// instead for text type values including json and jsonb. Type mappings can be registered with
	// pgtype.Map.RegisterDefaultPgType. Queries will be rejected that have arguments that are unregistered or ambiguous.
	// e.g. A map[string]string may have the PostgreSQL type json or hstore. Modes that know the PostgreSQL type can use a
	// map[string]string directly as an argument. This mode cannot. Queries are executed in a single round trip.
	//
	// QueryExecModeSimpleProtocol should have the user application visible behavior as QueryExecModeExec. This includes
	// the warning regarding differences in text format and binary format encoding with user defined types. There may be
	// other minor exceptions such as behavior when multiple result returning queries are erroneously sent in a single
	// string.
	//
	// QueryExecModeSimpleProtocol uses client side parameter interpolation. All values are quoted and escaped. Prefer
	// QueryExecModeExec over QueryExecModeSimpleProtocol whenever possible. In general QueryExecModeSimpleProtocol should
	// only be used if connecting to a proxy server, connection pool server, or non-PostgreSQL server that does not
	// support the extended protocol.
	QueryExecModeSimpleProtocol
)
```

这一段是五种模式的源码定义与说明。`QueryExecModeCacheStatement`（默认）自动预处理并缓存语句，使用扩展协议，缓存后单往返执行，但数据库模式或 `search_path` 在缓存后改变时，已缓存查询的首次执行可能失败（例如 `SELECT *` 列数或列类型变化）。`QueryExecModeCacheDescribe` 只缓存语句描述（参数与结果类型），同样假设其不变并可能因模式变化首次失败。`QueryExecModeDescribeExec` 每次执行都先取描述，需要两次往返，使用未命名预处理语句，不在往返间依赖命名语句，因此对并发模式变化安全，但对会在往返间切换底层连接的连接池器可能有问题。`QueryExecModeExec` 根据 Go 参数类型推断 PostgreSQL 参数类型，使用扩展协议与文本格式参数和结果，单往返；未注册或歧义类型（如 `map[string]string` 可能是 json 或 hstore）会被拒绝；注释还给出 `RomanNumeral` 实现 `fmt.Stringer` 时文本格式与二进制格式表现不同的例子。`QueryExecModeSimpleProtocol` 使用简单协议并由客户端插值参数，注释强调 `[]byte` 会编码为 bytea、文本类型应传 `string`，并建议仅在代理、连接池服务器或不支持扩展协议的非 PostgreSQL 服务前使用。

### 2. Exec 的空参数降级、错误失效与模式分派

原文件 `conn.go` L524-587：
```go
	// Always use simple protocol when there are no arguments.
	if len(arguments) == 0 {
		mode = QueryExecModeSimpleProtocol
	}

	defer func() {
		if err != nil {
			if sc := c.statementCache; sc != nil {
				sc.Invalidate(sql)
			}

			if sc := c.descriptionCache; sc != nil {
				sc.Invalidate(sql)
			}
		}
	}()

	if sd, ok := c.preparedStatements[sql]; ok {
		return c.execPrepared(ctx, sd, arguments)
	}

	switch mode {
	case QueryExecModeCacheStatement:
		if c.statementCache == nil {
			return pgconn.CommandTag{}, errDisabledStatementCache
		}
		sd := c.statementCache.Get(sql)
		if sd == nil {
			sd, err = c.Prepare(ctx, stmtcache.StatementName(sql), sql)
			if err != nil {
				return pgconn.CommandTag{}, err
			}
			c.statementCache.Put(sd)
		}

		return c.execPrepared(ctx, sd, arguments)
	case QueryExecModeCacheDescribe:
		if c.descriptionCache == nil {
			return pgconn.CommandTag{}, errDisabledDescriptionCache
		}
		sd := c.descriptionCache.Get(sql)
		if sd == nil {
			sd, err = c.Prepare(ctx, "", sql)
			if err != nil {
				return pgconn.CommandTag{}, err
			}
			c.descriptionCache.Put(sd)
		}

		return c.execParams(ctx, sd, arguments)
	case QueryExecModeDescribeExec:
		sd, err := c.Prepare(ctx, "", sql)
		if err != nil {
			return pgconn.CommandTag{}, err
		}
		return c.execPrepared(ctx, sd, arguments)
	case QueryExecModeExec:
		return c.execSQLParams(ctx, sql, arguments)
	case QueryExecModeSimpleProtocol:
		return c.execSimpleProtocol(ctx, sql, arguments)
	default:
		return pgconn.CommandTag{}, fmt.Errorf("unknown QueryExecMode: %v", mode)
	}
}
```

`exec` 在 `QueryRewriter` 处理之后，若参数个数为 0 会无条件把模式改为 `QueryExecModeSimpleProtocol`；随后设置 defer：只要本函数返回错误，就分别对 `statementCache` 与 `descriptionCache` 调用 `Invalidate(sql)`，避免错误使缓存中的描述继续被使用。若 SQL 位于显式的 `preparedStatements` map 中，优先调用 `execPrepared`。其余按模式分派：`CacheStatement` 在 `statementCache` 为 nil 时返回 `errDisabledStatementCache`，否则 `Get(sql)`，未命中时调用 `Prepare(ctx, stmtcache.StatementName(sql), sql)` 并 `Put`，再 `execPrepared`；`CacheDescribe` 对 `descriptionCache` 做相同流程但调用 `Prepare(ctx, "", sql)` 与 `execParams`；`DescribeExec` 每次 `Prepare(ctx, "", sql)` 后 `execPrepared`；`Exec` 调用 `execSQLParams`；`SimpleProtocol` 调用 `execSimpleProtocol`；未知模式返回错误。

### 3. Query 的空 SQL 绕过与参数个数校验

原文件 `conn.go` L810-833：
```go
	// Bypass any statement caching.
	if sql == "" {
		mode = QueryExecModeSimpleProtocol
	}

	c.eqb.reset()
	rows := c.getRows(ctx, sql, args)

	var err error
	sd, explicitPreparedStatement := c.preparedStatements[sql]
	switch {
	case sd != nil || mode == QueryExecModeCacheStatement || mode == QueryExecModeCacheDescribe || mode == QueryExecModeDescribeExec:
		if sd == nil {
			sd, err = c.getStatementDescription(ctx, mode, sql)
			if err != nil {
				rows.fatal(err)
				return rows, err
			}
		}

		if len(sd.ParamOIDs) != len(args) {
			rows.fatal(fmt.Errorf("expected %d arguments, got %d", len(sd.ParamOIDs), len(args)))
			return rows, rows.err
		}
```

`Query` 在应用层选项与 `QueryRewriter` 之后，若 `sql == ""` 会把模式强制改为 `QueryExecModeSimpleProtocol`，从而绕过语句缓存；随后重置 `eqb` 并创建 `rows`。它先查显式 `preparedStatements[sql]`，若拿到描述或模式属于 `CacheStatement`、`CacheDescribe`、`DescribeExec`，则在缺少描述时调用 `getStatementDescription(ctx, mode, sql)`，随后比较 `len(sd.ParamOIDs)` 与 `len(args)`，不相等时调用 `rows.fatal(fmt.Errorf("expected %d arguments, got %d", ...))` 并返回错误与已 fatal 的 rows。`rows.fatal` 会设置错误并自动关闭 rows，所以参数个数不匹配时结果集不会被继续读取。

### 4. 四种执行路径的调用形态

原文件 `conn.go` L589-636：
```go
func (c *Conn) execSimpleProtocol(ctx context.Context, sql string, arguments []any) (commandTag pgconn.CommandTag, err error) {
	if len(arguments) > 0 {
		sql, err = c.sanitizeForSimpleQuery(sql, arguments...)
		if err != nil {
			return pgconn.CommandTag{}, err
		}
	}

	mrr := c.pgConn.Exec(ctx, sql)
	for mrr.NextResult() {
		commandTag, _ = mrr.ResultReader().Close()
	}
	err = mrr.Close()
	return commandTag, err
}

func (c *Conn) execParams(ctx context.Context, sd *pgconn.StatementDescription, arguments []any) (pgconn.CommandTag, error) {
	err := c.eqb.Build(c.typeMap, sd, arguments)
	if err != nil {
		return pgconn.CommandTag{}, err
	}

	result := c.pgConn.ExecParams(ctx, sd.SQL, c.eqb.ParamValues, sd.ParamOIDs, c.eqb.ParamFormats, c.eqb.ResultFormats).Read()
	c.eqb.reset() // Allow c.eqb internal memory to be GC'ed as soon as possible.
	return result.CommandTag, result.Err
}

func (c *Conn) execPrepared(ctx context.Context, sd *pgconn.StatementDescription, arguments []any) (pgconn.CommandTag, error) {
	err := c.eqb.Build(c.typeMap, sd, arguments)
	if err != nil {
		return pgconn.CommandTag{}, err
	}

	result := c.pgConn.ExecStatement(ctx, sd, c.eqb.ParamValues, c.eqb.ParamFormats, c.eqb.ResultFormats).Read()
	c.eqb.reset() // Allow c.eqb internal memory to be GC'ed as soon as possible.
	return result.CommandTag, result.Err
}

func (c *Conn) execSQLParams(ctx context.Context, sql string, args []any) (pgconn.CommandTag, error) {
	err := c.eqb.Build(c.typeMap, nil, args)
	if err != nil {
		return pgconn.CommandTag{}, err
	}

	result := c.pgConn.ExecParams(ctx, sql, c.eqb.ParamValues, nil, c.eqb.ParamFormats, c.eqb.ResultFormats).Read()
	c.eqb.reset() // Allow c.eqb internal memory to be GC'ed as soon as possible.
	return result.CommandTag, result.Err
}
```

`execSimpleProtocol` 仅在参数非空时调用 `sanitizeForSimpleQuery` 生成 SQL，然后以简单协议 `pgConn.Exec` 发送，循环 `NextResult` 并关闭每个 `ResultReader`，最后 `mrr.Close` 收尾。`execParams` 用 `eqb.Build(c.typeMap, sd, arguments)` 编码，然后调用 `pgConn.ExecParams`（传入 `sd.SQL`、参数值、描述中的 `ParamOIDs`、参数格式与结果格式）并读取结果；`execPrepared` 同样先 `Build`，但调用 `pgConn.ExecStatement`（传入 `sd`、参数值、格式），两者都在读取后 `eqb.reset()` 以便内部缓冲尽早可被 GC。`execSQLParams` 以 `sd == nil` 调用 `Build`（按值推断类型、文本格式），再直接 `ExecParams` 并传入 `nil` 的 OID 列表，同样 reset。

### 5. 简单协议批量拼接与运行前提

原文件 `conn.go` L1038-1060：
```go
func (c *Conn) sendBatchQueryExecModeSimpleProtocol(ctx context.Context, b *Batch) *batchResults {
	var sb strings.Builder
	for i, bi := range b.QueuedQueries {
		if i > 0 {
			// The newline ends any trailing line comment in the previous query, which would otherwise swallow the ';' and
			// this query.
			sb.WriteString("\n;")
		}
		sql, err := c.sanitizeForSimpleQuery(bi.SQL, bi.Arguments...)
		if err != nil {
			return &batchResults{ctx: ctx, conn: c, err: err}
		}
		sb.WriteString(sql)
	}
	mrr := c.pgConn.Exec(ctx, sb.String())
	return &batchResults{
		ctx:   ctx,
		conn:  c,
		mrr:   mrr,
		b:     b,
		qqIdx: 0,
	}
}
```

简单协议批量执行不能发送多条扩展协议消息，而是拼接成一条多语句 SQL。`sendBatchQueryExecModeSimpleProtocol` 在相邻查询之间写入换行加 `;`，代码注释说明换行会结束前一条查询末尾可能存在的行注释，否则该注释会吞掉分号和下一条查询；每条查询都先经过 `sanitizeForSimpleQuery`，出错时返回只携带错误的 `batchResults`；全部拼接后只调用一次 `pgConn.Exec`，再包装为 `batchResults` 由结果读取器按顺序消费。

原文件 `conn.go` L1283-1302：
```go
func (c *Conn) sanitizeForSimpleQuery(sql string, args ...any) (string, error) {
	if c.pgConn.ParameterStatus("standard_conforming_strings") != "on" {
		return "", errors.New("simple protocol queries must be run with standard_conforming_strings=on")
	}

	if c.pgConn.ParameterStatus("client_encoding") != "UTF8" {
		return "", errors.New("simple protocol queries must be run with client_encoding=UTF8")
	}

	var err error
	valueArgs := make([]any, len(args))
	for i, a := range args {
		valueArgs[i], err = convertSimpleArgument(c.typeMap, a)
		if err != nil {
			return "", err
		}
	}

	return sanitize.SanitizeSQL(sql, valueArgs...)
}
```

`sanitizeForSimpleQuery` 在插值前强制两项会话前提：`ParameterStatus("standard_conforming_strings")` 必须等于 `"on"`，否则报 `simple protocol queries must be run with standard_conforming_strings=on`；`ParameterStatus("client_encoding")` 必须等于 `"UTF8"`，否则报 `simple protocol queries must be run with client_encoding=UTF8`。随后对每个参数调用 `convertSimpleArgument` 转成字符串或 nil，再交给 `sanitize.SanitizeSQL(sql, valueArgs...)`。这两项检查与 `QuoteString` 不处理反斜杠转义的假设配套。

## 二、扩展查询构建与简单协议参数转换

### 6. ExtendedQueryBuilder.Build 与 appendParam 的格式回退

原文件 `extended_query_builder.go` L21-88：
```go
func (eqb *ExtendedQueryBuilder) Build(m *pgtype.Map, sd *pgconn.StatementDescription, args []any) error {
	eqb.reset()

	if sd == nil {
		for i := range args {
			err := eqb.appendParam(m, 0, pgtype.TextFormatCode, args[i])
			if err != nil {
				err = fmt.Errorf("failed to encode args[%d]: %w", i, err)
				return err
			}
		}
		return nil
	}

	if len(sd.ParamOIDs) != len(args) {
		return fmt.Errorf("mismatched param and argument count")
	}

	for i := range args {
		err := eqb.appendParam(m, sd.ParamOIDs[i], -1, args[i])
		if err != nil {
			err = fmt.Errorf("failed to encode args[%d]: %w", i, err)
			return err
		}
	}

	for i := range sd.Fields {
		eqb.appendResultFormat(m.FormatCodeForOID(sd.Fields[i].DataTypeOID))
	}

	return nil
}

// appendParam appends a parameter to the query. format may be -1 to automatically choose the format. If arg is nil it
// must be an untyped nil.
func (eqb *ExtendedQueryBuilder) appendParam(m *pgtype.Map, oid uint32, format int16, arg any) error {
	if format == -1 {
		preferredFormat := eqb.chooseParameterFormatCode(m, oid, arg)
		preferredErr := eqb.appendParam(m, oid, preferredFormat, arg)
		if preferredErr == nil {
			return nil
		}

		var otherFormat int16
		if preferredFormat == TextFormatCode {
			otherFormat = BinaryFormatCode
		} else {
			otherFormat = TextFormatCode
		}

		otherErr := eqb.appendParam(m, oid, otherFormat, arg)
		if otherErr == nil {
			return nil
		}

		return preferredErr // return the error from the preferred format
	}

	v, err := eqb.encodeExtendedParamValue(m, oid, format, arg)
	if err != nil {
		return err
	}

	eqb.ParamFormats = append(eqb.ParamFormats, format)
	eqb.ParamValues = append(eqb.ParamValues, v)

	return nil
}
```

`Build` 先 `reset` 复用内部切片。`sd == nil` 时（对应 `QueryExecModeExec` 或未取描述的路径）对每个参数以 `oid = 0`、`format = TextFormatCode` 调用 `appendParam`，错误包装为 `failed to encode args[%d]: %w`，全部完成后直接返回。`sd != nil` 时先检查 `len(sd.ParamOIDs) == len(args)`，不等返回 `mismatched param and argument count`；然后对每个参数以对应 OID、`format = -1` 自动选择格式调用 `appendParam`；最后按 `sd.Fields` 的 `DataTypeOID` 调用 `FormatCodeForOID` 追加结果格式。`appendParam` 在 `format == -1` 时先按 `chooseParameterFormatCode` 选择首选格式尝试，失败后切换文本/二进制另一格式重试：任一成功即返回 nil，两者都失败时返回首选的错误。显式格式路径调用 `encodeExtendedParamValue` 并把格式码与值分别追加到 `ParamFormats`、`ParamValues`。

原文件 `extended_query_builder.go` L136-146：
```go
// chooseParameterFormatCode determines the correct format code for an
// argument to a prepared statement. It defaults to TextFormatCode if no
// determination can be made.
func (eqb *ExtendedQueryBuilder) chooseParameterFormatCode(m *pgtype.Map, oid uint32, arg any) int16 {
	switch arg.(type) {
	case string, *string:
		return TextFormatCode
	}

	return m.FormatCodeForOID(oid)
}
```

`chooseParameterFormatCode` 的规则很短：参数动态类型为 `string` 或 `*string` 时优先 `TextFormatCode`，其余情况返回 `m.FormatCodeForOID(oid)`；若类型未注册，`FormatCodeForOID` 会回退文本格式（见 `pgtype/pgtype.go` L345-L357）。由于 `appendParam` 在首选格式编码失败时还会尝试另一格式，这个函数只是首选偏好而非唯一允许的格式。

原文件 `values.go` L16-25：
```go
func convertSimpleArgument(m *pgtype.Map, arg any) (any, error) {
	buf, err := m.Encode(0, TextFormatCode, arg, []byte{})
	if err != nil {
		return nil, err
	}
	if buf == nil {
		return nil, nil
	}
	return string(buf), nil
}
```

`convertSimpleArgument` 把任意参数按 OID 0（未知类型，走 `TypeForValue` 默认映射）和文本格式交给 `m.Encode`：若 `Encode` 返回 nil 切片视为 SQL NULL，返回 nil；否则把字节转成字符串交给后续 SQL 清洗器。它决定了简单协议下 `[]byte`、`time.Time`、数值与 `driver.Valuer` 等类型最终变成什么文本。

## 三、客户端 SQL 清洗器与词法状态

### 7. Query.Sanitize 的参数替换与两侧空格

原文件 `internal/sanitize/sanitize.go` L47-113：
```go
func (q *Query) Sanitize(args ...any) (string, error) {
	argUse := make([]bool, len(args))
	buf := bufPool.get()
	defer bufPool.put(buf)

	for _, part := range q.Parts {
		switch part := part.(type) {
		case string:
			buf.WriteString(part)
		case int:
			argIdx := part - 1
			var p []byte
			if argIdx < 0 {
				return "", fmt.Errorf("first sql argument must be > 0")
			}

			if argIdx >= len(args) {
				return "", fmt.Errorf("insufficient arguments")
			}

			// Prevent SQL injection via Line Comment Creation
			// https://github.com/jackc/pgx/security/advisories/GHSA-m7wr-2xf7-cm9p
			buf.WriteByte(' ')

			arg := args[argIdx]
			switch arg := arg.(type) {
			case nil:
				p = null
			case int64:
				p = strconv.AppendInt(buf.AvailableBuffer(), arg, 10)
			case float64:
				p = strconv.AppendFloat(buf.AvailableBuffer(), arg, 'f', -1, 64)
			case bool:
				p = strconv.AppendBool(buf.AvailableBuffer(), arg)
			case []byte:
				p = QuoteBytes(buf.AvailableBuffer(), arg)
			case string:
				p = QuoteString(buf.AvailableBuffer(), arg)
			case time.Time:
				// pgtype's timestamptz text encoder writes the same format. Going through
				// the same code keeps the two from drifting apart, and time.Format cannot
				// express PostgreSQL's BC era or its variable width year anyway.
				p = append(buf.AvailableBuffer(), '\'')
				p = pgdatetime.AppendTimestamp(p, arg.UTC(), "Z")
				p = append(p, '\'')
			default:
				return "", fmt.Errorf("invalid arg type: %T", arg)
			}
			argUse[argIdx] = true

			buf.Write(p)

			// Prevent SQL injection via Line Comment Creation
			// https://github.com/jackc/pgx/security/advisories/GHSA-m7wr-2xf7-cm9p
			buf.WriteByte(' ')
		default:
			return "", fmt.Errorf("invalid Part type: %T", part)
		}
	}

	for i, used := range argUse {
		if !used {
			return "", fmt.Errorf("unused argument: %d", i)
		}
	}
	return buf.String(), nil
}
```

`Query.Sanitize` 遍历词法器生成的 `Parts`：字符串部分原样写入；整数部分表示 1-based 参数下标，先减 1，小于 0 报 `first sql argument must be > 0`，超出参数个数报 `insufficient arguments`。每个替换值前后各写一个空格，注释两次指向 GHSA-m7wr-2xf7-cm9p，说明这是为了防止通过行注释构造实施 SQL 注入（例如替换后文本与相邻 SQL 拼出行注释）。支持的参数类型为 `nil`（写 `null`）、`int64`、`float64`（`'f', -1, 64`）、`bool`、`[]byte`（`QuoteBytes`）、`string`（`QuoteString`）与 `time.Time`（单引号包裹 UTC 时间戳并带 `Z` 后缀，复用 `pgdatetime.AppendTimestamp`）；其它类型报 `invalid arg type: %T`。每个下标标记已使用，遍历结束后若存在未使用参数报 `unused argument: %d`；`Parts` 中出现未知类型报 `invalid Part type: %T`。

### 8. QuoteString、QuoteBytes 与标准字符串前提

原文件 `internal/sanitize/sanitize.go` L154-209：
```go
func QuoteString(dst []byte, str string) []byte {
	const quote = '\''

	// Preallocate space for the worst case scenario
	dst = slices.Grow(dst, len(str)*2+2)

	// Add opening quote
	dst = append(dst, quote)

	// Iterate through the string without allocating
	for i := 0; i < len(str); i++ {
		if str[i] == quote {
			dst = append(dst, quote, quote)
		} else {
			dst = append(dst, str[i])
		}
	}

	// Add closing quote
	dst = append(dst, quote)

	return dst
}

func QuoteBytes(dst, buf []byte) []byte {
	if len(buf) == 0 {
		return append(dst, `'\x'`...)
	}

	// Calculate required length
	requiredLen := 3 + hex.EncodedLen(len(buf)) + 1

	// Ensure dst has enough capacity
	if cap(dst)-len(dst) < requiredLen {
		newDst := make([]byte, len(dst), len(dst)+requiredLen)
		copy(newDst, dst)
		dst = newDst
	}

	// Record original length and extend slice
	origLen := len(dst)
	dst = dst[:origLen+requiredLen]

	// Add prefix
	dst[origLen] = '\''
	dst[origLen+1] = '\\'
	dst[origLen+2] = 'x'

	// Encode bytes directly into dst
	hex.Encode(dst[origLen+3:len(dst)-1], buf)

	// Add suffix
	dst[len(dst)-1] = '\''

	return dst
}
```

`QuoteString` 预分配 `len*2+2` 字节，用单引号包裹输入，并对每个单引号写出两个单引号完成 SQL 标准转义；它不处理反斜杠，因此依赖 `standard_conforming_strings=on`。`QuoteBytes` 对空切片返回 `'\x'`；非空时计算 3 字节前缀（单引号、反斜杠、x）+ 十六进制长度 + 1 字节后缀的空间，必要时扩容，直接把 `hex.Encode` 的结果写入目标切片并补收尾单引号，全程避免额外 `hex.EncodeToString` 分配。

### 9. rawState 的引号、美元引号、注释与占位符分派

原文件 `internal/sanitize/sanitize.go` L223-279：
```go
func rawState(l *sqlLexer) stateFn {
	for {
		r, width := utf8.DecodeRuneInString(l.src[l.pos:])
		l.pos += width

		switch r {
		case 'e', 'E':
			nextRune, width := utf8.DecodeRuneInString(l.src[l.pos:])
			if nextRune == '\'' {
				l.pos += width
				return escapeStringState
			}
		case '\'':
			return singleQuoteState
		case '"':
			return doubleQuoteState
		case '$':
			nextRune, _ := utf8.DecodeRuneInString(l.src[l.pos:])
			if '0' <= nextRune && nextRune <= '9' {
				if l.pos-l.start > 0 {
					l.parts = append(l.parts, l.src[l.start:l.pos-width])
				}
				l.start = l.pos
				return placeholderState
			}
			// PostgreSQL dollar-quoted string: $[tag]$...$[tag]$. The $ was
			// just consumed; try to match the rest of the opening tag.
			// Without this, placeholders embedded inside dollar-quoted
			// literals would be incorrectly substituted.
			if tagLen, ok := scanDollarQuoteTag(l.src[l.pos:]); ok {
				l.dollarTag = l.src[l.pos : l.pos+tagLen]
				l.pos += tagLen + 1 // advance past tag and closing '$'
				return dollarQuoteState
			}
		case '-':
			nextRune, width := utf8.DecodeRuneInString(l.src[l.pos:])
			if nextRune == '-' {
				l.pos += width
				return oneLineCommentState
			}
		case '/':
			nextRune, width := utf8.DecodeRuneInString(l.src[l.pos:])
			if nextRune == '*' {
				l.pos += width
				return multilineCommentState
			}
		case utf8.RuneError:
			if width != replacementcharacterwidth {
				if l.pos-l.start > 0 {
					l.parts = append(l.parts, l.src[l.start:l.pos])
					l.start = l.pos
				}
				return nil
			}
		}
	}
}
```

`rawState` 逐 rune 扫描 SQL 原文：`e` 或 `E` 后紧跟单引号时进入 `escapeStringState`（消费单引号）；单引号进入 `singleQuoteState`；双引号进入 `doubleQuoteState`；`$` 后紧跟数字 0 到 9 时先冲刷此前文本片段、把当前位置记为参数起点并进入 `placeholderState`；否则尝试 `scanDollarQuoteTag`，匹配到合法标签时保存标签（不把 `$` 含在 tag 内）、跳过标签和结尾 `$` 并进入 `dollarQuoteState`，从而防止美元引号字面量内的 `$1` 被替换；`-` 后接 `-` 进入单行注释，`/` 后接 `*` 进入块注释。遇到宽度不为 3 的 `utf8.RuneError`（即非法 UTF-8，而非 U+FFFD 正常三字节编码）时冲刷当前片段并终止词法分析。

### 10. placeholderState 的十进制占位符与 MaxInt32 钳制

原文件 `internal/sanitize/sanitize.go` L329-356：
```go
// placeholderState consumes a placeholder value. The $ must have already has
// already been consumed. The first rune must be a digit.
func placeholderState(l *sqlLexer) stateFn {
	num := 0

	for {
		r, width := utf8.DecodeRuneInString(l.src[l.pos:])
		l.pos += width

		if '0' <= r && r <= '9' {
			// Clamp rather than silently wrap on pathological input like
			// "$92233720368547758070" which would otherwise overflow int and
			// could land on a valid args index. Any value above MaxInt32 far
			// exceeds any plausible args length, so Sanitize will correctly
			// return "insufficient arguments".
			if num > (math.MaxInt32-9)/10 {
				num = math.MaxInt32
			} else {
				num = num*10 + int(r-'0')
			}
		} else {
			l.parts = append(l.parts, num)
			l.pos -= width
			l.start = l.pos
			return rawState
		}
	}
}
```

`placeholderState` 在 `$` 已被消费、首字符为数字的前提下读取连续数字。累乘前检查 `num > (math.MaxInt32-9)/10`，命中即把 `num` 钳制到 `math.MaxInt32`；注释指出这是为了处理 `$92233720368547758070` 这类病态输入，否则整数溢出可能绕回有效参数下标或负数，而钳制到 MaxInt32 后在 `Sanitize` 中必然因 `insufficient arguments` 被拒绝（除非参数真有约 21 亿个，远不现实）。遇到非数字 rune 时把 `num` 追加为参数 Part，回退一个 rune 的游标并把 `start` 设在回退后的位置，回到 `rawState` 重新处理该 rune。

### 11. dollarQuoteState 与 scanDollarQuoteTag 的标签语法

原文件 `internal/sanitize/sanitize.go` L358-402：
```go
// dollarQuoteState consumes the body of a PostgreSQL dollar-quoted string
// ($[tag]$...$[tag]$). The opening tag (including its terminating '$') has
// already been consumed.
func dollarQuoteState(l *sqlLexer) stateFn {
	closer := "$" + l.dollarTag + "$"
	idx := strings.Index(l.src[l.pos:], closer)
	if idx < 0 {
		// Unterminated — mirror the behavior of other quoted-string states by
		// consuming the remaining input into the current part and stopping.
		if len(l.src)-l.start > 0 {
			l.parts = append(l.parts, l.src[l.start:])
			l.start = len(l.src)
		}
		l.pos = len(l.src)
		return nil
	}
	l.pos += idx + len(closer)
	l.dollarTag = ""
	return rawState
}

// scanDollarQuoteTag checks whether src begins with an optional dollar-quoted
// string tag followed by a closing '$'. src must point just past the opening
// '$'. Returns the byte length of the tag (zero for an anonymous $$) and
// whether a valid tag was found.
//
// Tag grammar matches the PostgreSQL lexer (scan.l):
//
//	dolq_start: [A-Za-z_\x80-\xff]
//	dolq_cont:  [A-Za-z0-9_\x80-\xff]
func scanDollarQuoteTag(src string) (int, bool) {
	first := true
	for i := 0; i < len(src); {
		r, w := utf8.DecodeRuneInString(src[i:])
		if r == '$' {
			return i, true
		}
		if !isDollarTagRune(r, first) {
			return 0, false
		}
		first = false
		i += w
	}
	return 0, false
}
```

`dollarQuoteState` 以 `"$" + tag + "$"` 作为闭合并查找其首次出现位置：找不到（未终止）时把剩余输入并入当前文本片段、把游标推到末尾并结束词法分析，行为与其他未终止引号状态一致；找到时越过闭合标签、清空 `dollarTag` 并回到 `rawState`。`scanDollarQuoteTag` 从当前 `$` 之后开始扫描标签字符，遇到 `$` 立即返回已扫描长度与 true（匿名 `$$` 长度为 0）；遇到不符合 `isDollarTagRune` 的 rune 返回 false，使原 `$` 按普通字符处理。注释说明标签字符语法与 PostgreSQL `scan.l` 一致：起始为 `[A-Za-z_\x80-\xff]`，后续为 `[A-Za-z0-9_\x80-\xff]`。

### 12. 嵌套块注释状态与 SanitizeSQL 入口

原文件 `internal/sanitize/sanitize.go` L467-501：
```go
func multilineCommentState(l *sqlLexer) stateFn {
	for {
		r, width := utf8.DecodeRuneInString(l.src[l.pos:])
		l.pos += width

		switch r {
		case '/':
			nextRune, width := utf8.DecodeRuneInString(l.src[l.pos:])
			if nextRune == '*' {
				l.pos += width
				l.nested++
			}
		case '*':
			nextRune, width := utf8.DecodeRuneInString(l.src[l.pos:])
			if nextRune != '/' {
				continue
			}

			l.pos += width
			if l.nested == 0 {
				return rawState
			}
			l.nested--

		case utf8.RuneError:
			if width != replacementcharacterwidth {
				if l.pos-l.start > 0 {
					l.parts = append(l.parts, l.src[l.start:l.pos])
					l.start = l.pos
				}
				return nil
			}
		}
	}
}
```

`multilineCommentState` 对 PostgreSQL 的可嵌套块注释建模：看到 `/` 后紧跟 `*` 时递增 `nested`；看到 `*` 后紧跟 `/` 时前进游标并在 `nested == 0` 时回到 `rawState`，否则递减 `nested`；`*` 后不是 `/` 则继续循环。遇到非法 UTF-8 时与 `rawState` 一样冲刷片段并终止。由于注释内不会进入占位符或引号状态，嵌套块注释中的 `$1` 与引号不会被误当 SQL 结构。

原文件 `internal/sanitize/sanitize.go` L514-523：
```go
// SanitizeSQL replaces placeholder values with args. It quotes and escapes args
// as necessary. This function is only safe when standard_conforming_strings is
// on.
func SanitizeSQL(sql string, args ...any) (string, error) {
	query := queryPool.get()
	query.init(sql)
	defer queryPool.put(query)

	return query.Sanitize(args...)
}
```

`SanitizeSQL` 从 `queryPool` 取一个 `Query`，调用 `query.init(sql)` 复用词法结果，defer 归还后调用 `query.Sanitize(args...)`。注释明确限制：该函数只有在 `standard_conforming_strings` 开启时才安全；在高层 `Conn.sanitizeForSimpleQuery` 中，这一前提连同 `client_encoding=UTF8` 被显式检查。

## 四、预处理语句缓存与命名参数

### 13. StatementName 与 Cache 接口

原文件 `internal/stmtcache/stmtcache.go` L11-45：
```go
// StatementName returns a statement name that will be stable for sql across multiple connections and program
// executions.
func StatementName(sql string) string {
	digest := sha256.Sum256([]byte(sql))
	return "stmtcache_" + hex.EncodeToString(digest[0:24])
}

// Cache caches statement descriptions.
type Cache interface {
	// Get returns the statement description for sql. Returns nil if not found.
	Get(sql string) *pgconn.StatementDescription

	// Put stores sd in the cache. Put panics if sd.SQL is "". Put does nothing if sd.SQL already exists in the cache.
	Put(sd *pgconn.StatementDescription)

	// Invalidate invalidates statement description identified by sql. Does nothing if not found.
	Invalidate(sql string)

	// InvalidateAll invalidates all statement descriptions.
	InvalidateAll()

	// GetInvalidated returns a slice of all statement descriptions invalidated since the last call to RemoveInvalidated.
	GetInvalidated() []*pgconn.StatementDescription

	// RemoveInvalidated removes all invalidated statement descriptions. No other calls to Cache must be made between a
	// call to GetInvalidated and RemoveInvalidated or RemoveInvalidated may remove statement descriptions that were
	// never seen by the call to GetInvalidated.
	RemoveInvalidated()

	// Len returns the number of cached prepared statement descriptions.
	Len() int

	// Cap returns the maximum number of cached prepared statement descriptions.
	Cap() int
}
```

`StatementName(sql)` 对 SQL 文本做 SHA-256，取摘要前 24 字节转成 48 个十六进制字符，并加前缀 `stmtcache_`；注释说明该名字在跨连接与跨程序执行时对同一 SQL 保持稳定。`Cache` 接口规定：`Get` 未命中返回 nil；`Put` 在 `sd.SQL == ""` 时 panic，且 `sd.SQL` 已存在时不做任何事；`Invalidate` 对不存在的 SQL 无操作；`InvalidateAll` 使全部失效；`GetInvalidated` 返回自上次 `RemoveInvalidated` 以来失效的描述列表；`RemoveInvalidated` 与 `GetInvalidated` 之间不得调用其它缓存方法，否则可能移除从未被前者看到的描述；另有 `Len` 与 `Cap`。

### 14. LRU Put、Invalidate/InvalidateAll 与淘汰

原文件 `internal/stmtcache/lru_cache.go` L54-79：
```go
// Put stores sd in the cache. Put panics if sd.SQL is "". Put does nothing if sd.SQL already exists in the cache or
// sd.SQL has been invalidated and HandleInvalidated has not been called yet.
func (c *LRUCache) Put(sd *pgconn.StatementDescription) {
	if sd.SQL == "" {
		panic("cannot store statement description with empty SQL")
	}

	if _, present := c.m[sd.SQL]; present {
		return
	}

	// The statement may have been invalidated but not yet handled. Do not re-add it to the cache.
	if _, invalidated := c.invalidSet[sd.SQL]; invalidated {
		return
	}

	if c.len == c.cap {
		c.invalidateOldest()
	}

	node := c.allocNode()
	node.sd = sd
	c.insertAfter(c.head, node)
	c.m[sd.SQL] = node
	c.len++
}
```

`Put` 先拒绝空 SQL（`cannot store statement description with empty SQL`）；若 SQL 已在 map 中直接返回；若 SQL 已处于 `invalidSet`（已失效但尚未被 `RemoveInvalidated` 处理）也直接返回，防止把已经标记待关闭的旧描述重新加回缓存。缓存满（`len == cap`）时先调用 `invalidateOldest()` 淘汰最久未使用节点；然后分配节点（支持 freelist 复用）、插入到头部哨兵之后作为最新项、写入 map 并递增长度。

原文件 `internal/stmtcache/lru_cache.go` L81-122：
```go
// Invalidate invalidates statement description identified by sql. Does nothing if not found.
func (c *LRUCache) Invalidate(sql string) {
	node, ok := c.m[sql]
	if !ok {
		return
	}
	delete(c.m, sql)
	c.invalidStmts = append(c.invalidStmts, node.sd)
	c.invalidSet[sql] = struct{}{}
	c.unlink(node)
	c.len--
	c.freeNode(node)
}

// InvalidateAll invalidates all statement descriptions.
func (c *LRUCache) InvalidateAll() {
	for node := c.head.next; node != c.tail; {
		next := node.next
		c.invalidStmts = append(c.invalidStmts, node.sd)
		c.invalidSet[node.sd.SQL] = struct{}{}
		c.freeNode(node)
		node = next
	}

	clear(c.m)
	c.head.next = c.tail
	c.tail.prev = c.head
	c.len = 0
}

// GetInvalidated returns a slice of all statement descriptions invalidated since the last call to RemoveInvalidated.
func (c *LRUCache) GetInvalidated() []*pgconn.StatementDescription {
	return c.invalidStmts
}

// RemoveInvalidated removes all invalidated statement descriptions. No other calls to Cache must be made between a
// call to GetInvalidated and RemoveInvalidated or RemoveInvalidated may remove statement descriptions that were
// never seen by the call to GetInvalidated.
func (c *LRUCache) RemoveInvalidated() {
	c.invalidStmts = c.invalidStmts[:0]
	clear(c.invalidSet)
}
```

`Invalidate` 查找节点，不存在即返回；存在时从 map 删除、把描述追加到 `invalidStmts`、把 SQL 写入 `invalidSet`、从链表摘除、长度减一并释放节点。`InvalidateAll` 遍历从 `head.next` 到 `tail` 的全部节点，逐个追加失效列表与集合、释放节点，再清空 map、恢复哨兵并置长度 0。`GetInvalidated` 直接返回 `invalidStmts` 切片；`RemoveInvalidated` 把切片截断到 0 并清空 `invalidSet`。这两个方法配合调用方（如同步关闭服务端语句）处理失效描述，接口注释警告二者之间不可插入其它缓存调用。

原文件 `internal/stmtcache/lru_cache.go` L134-145：
```go
func (c *LRUCache) invalidateOldest() {
	node := c.tail.prev
	if node == c.head {
		return
	}
	c.invalidStmts = append(c.invalidStmts, node.sd)
	c.invalidSet[node.sd.SQL] = struct{}{}
	delete(c.m, node.sd.SQL)
	c.unlink(node)
	c.len--
	c.freeNode(node)
}
```

`invalidateOldest` 取 `tail.prev` 作为最旧节点；若链表为空（该节点就是 `head`）则返回。否则把该描述加入 `invalidStmts` 与 `invalidSet`，从 map 和链表删除，长度减一并释放节点。由于容量淘汰也被标记为“失效”，上层能够据此关闭服务端对应的预处理语句名，而不仅仅是丢弃客户端描述。

### 15. NamedArgs 与 StrictNamedArgs 的重写

原文件 `named_args.go` L12-37：
```go
// NamedArgs can be used as the first argument to a query method. It will replace every '@' named placeholder with a '$'
// ordinal placeholder and construct the appropriate arguments.
//
// For example, the following two queries are equivalent:
//
//	conn.Query(ctx, "select * from widgets where foo = @foo and bar = @bar", pgx.NamedArgs{"foo": 1, "bar": 2})
//	conn.Query(ctx, "select * from widgets where foo = $1 and bar = $2", 1, 2)
//
// Named placeholders are case sensitive and must start with a letter or underscore. Subsequent characters can be
// letters, numbers, or underscores.

type NamedArgs map[string]any

// RewriteQuery implements the QueryRewriter interface.
func (na NamedArgs) RewriteQuery(ctx context.Context, conn *Conn, sql string, args []any) (newSQL string, newArgs []any, err error) {
	return rewriteQuery(na, sql, false)
}

// StrictNamedArgs can be used in the same way as NamedArgs, but provided arguments are also checked to include all
// named arguments that the sql query uses, and no extra arguments.
type StrictNamedArgs map[string]any

// RewriteQuery implements the QueryRewriter interface.
func (sna StrictNamedArgs) RewriteQuery(ctx context.Context, conn *Conn, sql string, args []any) (newSQL string, newArgs []any, err error) {
	return rewriteQuery(sna, sql, true)
}
```

注释说明 `NamedArgs` 可作为查询方法的第一个参数，把每个 `@` 命名占位符替换为 `$` 序号占位符并构造参数切片；示例把 `@foo`、`@bar` 映射为 `$1`、`$2`。命名占位符区分大小写，首字符必须是字母或下划线，后续字符可为字母、数字或下划线。`NamedArgs` 是 `map[string]any`，其 `RewriteQuery` 调用 `rewriteQuery(na, sql, false)`。`StrictNamedArgs` 用法相同，但额外要求提供的参数覆盖查询中出现的全部名字且没有多余项；其 `RewriteQuery` 以 `isStrict = true` 调用同一函数。

原文件 `named_args.go` L172-212：
```go
func rewriteQuery(na map[string]any, sql string, isStrict bool) (newSQL string, newArgs []any, err error) {
	l := &sqlLexer{
		src:           sql,
		stateFn:       rawState,
		nameToOrdinal: make(map[namedArg]int, len(na)),
	}

	for l.stateFn != nil {
		l.stateFn = l.stateFn(l)
	}

	sb := strings.Builder{}
	for _, p := range l.parts {
		switch p := p.(type) {
		case string:
			sb.WriteString(p)
		case namedArg:
			sb.WriteRune('$')
			sb.WriteString(strconv.Itoa(l.nameToOrdinal[p]))
		}
	}

	newArgs = make([]any, len(l.nameToOrdinal))
	for name, ordinal := range l.nameToOrdinal {
		var found bool
		newArgs[ordinal-1], found = na[string(name)]
		if isStrict && !found {
			return "", nil, fmt.Errorf("argument %s found in sql query but not present in StrictNamedArgs", name)
		}
	}

	if isStrict {
		for name := range na {
			if _, found := l.nameToOrdinal[namedArg(name)]; !found {
				return "", nil, fmt.Errorf("argument %s of StrictNamedArgs not found in sql query", name)
			}
		}
	}

	return sb.String(), newArgs, nil
}
```

`rewriteQuery` 构造带 `nameToOrdinal` map 的 `sqlLexer` 并驱动状态机直到返回 nil；随后遍历 `l.parts` 生成新 SQL：字符串片段原样写入，`namedArg` 片段写成 `$` 加对应序号；参数切片长度为名字数量，遍历 map 把 `na[string(name)]` 放到 `newArgs[ordinal-1]`。严格模式下，若查询中出现但 map 中缺失，返回 `argument %s found in sql query but not present in StrictNamedArgs`；随后再检查 map 中每个名字是否在 `nameToOrdinal` 中出现，缺失则返回 `argument %s of StrictNamedArgs not found in sql query`。非严格模式允许缺失参数并留下 nil 元素，由后续绑定阶段处理。

原文件 `named_args.go` L214-282：
```go
func rawState(l *sqlLexer) stateFn {
	for {
		r, width := utf8.DecodeRuneInString(l.src[l.pos:])
		l.pos += width

		switch r {
		case 'e', 'E':
			nextRune, width := utf8.DecodeRuneInString(l.src[l.pos:])
			if nextRune == '\'' {
				l.pos += width
				return escapeStringState
			}
		case '\'':
			return singleQuoteState
		case '"':
			return doubleQuoteState
		case '$':
			if tagLen, ok := scanDollarQuoteTag(l.src[l.pos:]); ok {
				l.dollarTag = l.src[l.pos-1 : l.pos+tagLen+1]
				l.pos += tagLen + 1
				return dollarQuoteState
			}
		case '@':
			nextRune, _ := utf8.DecodeRuneInString(l.src[l.pos:])
			if isLetter(nextRune) || nextRune == '_' {
				if l.pos-l.start > 0 {
					l.parts = append(l.parts, l.src[l.start:l.pos-width])
				}
				l.start = l.pos
				return namedArgState
			}
		case '-':
			nextRune, width := utf8.DecodeRuneInString(l.src[l.pos:])
			if nextRune == '-' {
				l.pos += width
				return oneLineCommentState
			}
		case '/':
			nextRune, width := utf8.DecodeRuneInString(l.src[l.pos:])
			if nextRune == '*' {
				l.pos += width
				return multilineCommentState
			}
		case utf8.RuneError:
			if width != replacementcharacterwidth {
				if l.pos-l.start > 0 {
					l.parts = append(l.parts, l.src[l.start:l.pos])
					l.start = l.pos
				}
				return nil
			}
		}

		// A dollar sign within an unquoted identifier does not start a
		// dollar-quoted string. Consume identifiers as a single token.
		if isSQLIdentifierStart(r) {
			for l.pos < len(l.src) {
				next, width := utf8.DecodeRuneInString(l.src[l.pos:])
				if next == utf8.RuneError && width != replacementcharacterwidth {
					break
				}
				if !(isSQLIdentifierStart(next) || next >= '0' && next <= '9' || next == '$') {
					break
				}
				l.pos += width
			}
		}
	}
}
```

这里的 `rawState` 是命名参数专用词法器：识别 `E'...'`、单引号、双引号、`$tag$...$tag$` 美元引号、`--` 行注释与 `/* */` 块注释，避免其中出现的 `@` 被误当参数；只有 `@` 后紧跟字母或下划线时才冲刷此前文本、记录起点并进入 `namedArgState`。在 switch 之后还有一段标识符消费逻辑：若当前 rune 是 SQL 标识符起始字符，就把连续标识符字符（包括字母、数字与 `$`）一次性吞掉，注释说明未加引号标识符内部的 `$` 不应被当作美元引号起点。遇到非法 UTF-8 时冲刷片段并停止。

## 五、测试与模糊测试文本

### 16. 美元引号、占位符与溢出样例

原文件 `internal/sanitize/sanitize_test.go` L113-160：
```go
		{
			// Dollar-quoted string (anonymous) must not be treated as placeholders.
			sql:      "select $$hello $1 world$$, $1",
			expected: sanitize.Query{Parts: []sanitize.Part{"select $$hello $1 world$$, ", 1}},
		},
		{
			// Dollar-quoted string with tag.
			sql:      "select $tag$hello $1 world$tag$, $2",
			expected: sanitize.Query{Parts: []sanitize.Part{"select $tag$hello $1 world$tag$, ", 2}},
		},
		{
			// Dollar-quoted string with tag containing digits.
			sql:      "select $t1$body$2$t1$, $3",
			expected: sanitize.Query{Parts: []sanitize.Part{"select $t1$body$2$t1$, ", 3}},
		},
		{
			// Dollar-quoted string may contain nested $$ sequences that don't match the outer tag.
			sql:      "select $outer$ $$ still inside $1 $$ $outer$, $1",
			expected: sanitize.Query{Parts: []sanitize.Part{"select $outer$ $$ still inside $1 $$ $outer$, ", 1}},
		},
		{
			// Unterminated dollar-quoted string: consume the rest of input.
			sql:      "select $$hello $1 world",
			expected: sanitize.Query{Parts: []sanitize.Part{"select $$hello $1 world"}},
		},
		{
			// $digit is still a placeholder, not a dollar-quote open.
			sql:      "select $1 $2",
			expected: sanitize.Query{Parts: []sanitize.Part{"select ", 1, " ", 2}},
		},
		{
			// Dollar sign not followed by identifier/$/digit is literal.
			sql:      "select $ + $1",
			expected: sanitize.Query{Parts: []sanitize.Part{"select $ + ", 1}},
		},
		{
			// Dollar followed by a non-tag identifier that never meets a closing $ is not a dollar-quoted string.
			sql:      "select $abc + $1",
			expected: sanitize.Query{Parts: []sanitize.Part{"select $abc + ", 1}},
		},
		{
			// Overflow-sized placeholder number must not wrap: it should be
			// preserved as some value that Sanitize will reject with
			// "insufficient arguments" rather than silently wrapping to a
			// small/negative index that aliases a real argument.
			sql:      "select $92233720368547758070",
			expected: sanitize.Query{Parts: []sanitize.Part{"select ", math.MaxInt32}},
		},
```

这些表用例固定了词法器对美元引号的切分结果：匿名 `$$...$$` 与带标签 `$tag$...$tag$`、带数字标签 `$t1$...$t1$` 内的 `$1`/`$2` 都不被识别为占位符；外层 `$outer$` 内部出现不匹配的 `$$` 仍整体属于外层字面量；未终止的 `$$hello $1 world` 把剩余输入作为单个文本片段；普通 `$1 $2` 仍被切为占位符；孤立的 `$` 或 `$abc + $1` 中的 `$abc` 被当作普通文本，只识别后面的 `$1`；`$92233720368547758070` 被钳制为 `math.MaxInt32`。

### 17. 注释、非法 UTF-8 与注入种子文本

原文件 `internal/sanitize/sanitize_fuzz_test.go` L42-76：
```go
	// Line comments
	f.Add("select $1 -- line comment")
	f.Add("select $1 -- comment with $2\nand $2")
	f.Add("--entire line is comment $1")
	f.Add("-- unterminated comment")
	f.Add("select $1--$2")

	// Block comments including nesting
	f.Add("select $1 /* block comment */")
	f.Add("select /* nested /* comment */ */ $1")
	f.Add("/* unterminated")
	f.Add("/* also /* nested /* unterminated */")
	f.Add("select $1 /* comment with $2 */ and $2")
	f.Add("/**/")

	// Edge cases: empty, whitespace, unicode
	f.Add("")
	f.Add("   ")
	f.Add("\n\r\t")
	f.Add("select '日本語', $1")
	f.Add("select $1 -- コメント")
	f.Add("\xc0\xc0")                 // invalid UTF-8
	f.Add("select \xff $1")           // invalid UTF-8 mid-query
	f.Add("select '\xef\xbf\xbd' $1") // U+FFFD replacement character (width 3)

	// SQL injection patterns the lexer must handle
	f.Add("select $1; drop table users--")
	f.Add("select $1 union select $2")
	f.Add("select $1 where '1'='1'")

	// Transitions between states
	f.Add("E'esc' 'norm' \"ident\" $1 -- comment\n$2 /* block */ $3")
	f.Add("$1'$2'$3\"$4\"$5--$6\n$7/*$8*/$9")

	// Dollar-quoted strings (PostgreSQL $[tag]$...$[tag]$). Placeholders
```

这些种子覆盖：含占位符的行注释与未终止行注释、`--` 紧邻占位符、块注释与多层嵌套/未终止块注释、空串与空白控制符、日文字符、非法 UTF-8 字节（`\xc0\xc0`、查询中间的 `\xff`）与合法三字节 U+FFFD 替换字符、典型的 SQL 注入拼接形态、跨状态转换序列以及美元引号样例。模糊测试本体未在节选中展示；这些静态种子表明词法器需要覆盖的边界输入集合，也提示 U+FFFD 与非法字节在实现中被区别处理（宽度 3 与宽度 1）。

### 18. 扩展协议 65535 参数边界测试

原文件 `pgconn/pgconn_test.go` L1495-1545：
```go
func TestConnExecParamsMaxNumberOfParams(t *testing.T) {
	t.Parallel()

	ctx, cancel := context.WithTimeout(context.Background(), 120*time.Second)
	defer cancel()

	pgConn, err := pgconn.Connect(ctx, os.Getenv("PGX_TEST_DATABASE"))
	require.NoError(t, err)
	defer closeConn(t, pgConn)

	paramCount := math.MaxUint16
	params := make([]string, 0, paramCount)
	args := make([][]byte, 0, paramCount)
	for i := range paramCount {
		params = append(params, fmt.Sprintf("($%d::text)", i+1))
		args = append(args, []byte(strconv.Itoa(i)))
	}
	sql := "values" + strings.Join(params, ", ")

	result := pgConn.ExecParams(ctx, sql, args, nil, nil, nil).Read()
	require.NoError(t, result.Err)
	require.Len(t, result.Rows, paramCount)

	ensureConnValid(t, pgConn)
}

func TestConnExecParamsTooManyParams(t *testing.T) {
	t.Parallel()

	ctx, cancel := context.WithTimeout(context.Background(), 120*time.Second)
	defer cancel()

	pgConn, err := pgconn.Connect(ctx, os.Getenv("PGX_TEST_DATABASE"))
	require.NoError(t, err)
	defer closeConn(t, pgConn)

	paramCount := math.MaxUint16 + 1
	params := make([]string, 0, paramCount)
	args := make([][]byte, 0, paramCount)
	for i := range paramCount {
		params = append(params, fmt.Sprintf("($%d::text)", i+1))
		args = append(args, []byte(strconv.Itoa(i)))
	}
	sql := "values" + strings.Join(params, ", ")

	result := pgConn.ExecParams(ctx, sql, args, nil, nil, nil).Read()
	require.Error(t, result.Err)
	require.Equal(t, "extended protocol limited to 65535 parameters", result.Err.Error())

	ensureConnValid(t, pgConn)
}
```

`TestConnExecParamsMaxNumberOfParams` 构造 `paramCount := math.MaxUint16`（65535）个 `($i::text)` 占位与同数量参数，调用 `ExecParams` 并断言结果无错且返回 65535 行；`TestConnExecParamsTooManyParams` 使用 `math.MaxUint16 + 1`（65536）个参数，断言结果错误文本恰为 `extended protocol limited to 65535 parameters`，随后调用 `ensureConnValid` 验证连接仍可用。这两个测试文本与 `pgconn/pgconn.go` 的 `execExtendedPrefix` 中 `len(paramValues) > math.MaxUint16` 检查相对应；测试需要连接真实数据库，专题未运行。
