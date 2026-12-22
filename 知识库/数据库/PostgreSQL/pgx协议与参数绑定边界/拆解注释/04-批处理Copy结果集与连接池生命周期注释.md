拆解注释 04：Batch、Copy、Rows 与 pgxpool 生命周期

本篇围绕 pgx 标签 `v5.13.0` 中的批处理、COPY 协议、结果集读取与连接池生命周期，节选 28 处源码与测试文本，覆盖 `pgconn.Batch` 与 `ExecBatch`、`MultiResultReader`、`CopyFrom` 与 `copyFrom` 构建器、高层 `Batch`/`pipelineBatchResults`、`Rows.Scan`/`Values` 的数量校验与 v5.13.0 修复、`Conn` 的批量发送路径，以及 `pgxpool` 的默认配置、`ParseConfig` 参数、健康检查、`Acquire` 的过期与 Ping 处理和相关测试。所有行号均对应固定提交 `1e38d71d74e94fd3b35cbe5b3415109a870d5b91`（标签 `v5.13.0`，提交日期 2026-11-11）的仓库相对路径，代码块由构建脚本从归档原文按 1-based 闭区间逐行抽取，未改动任何字符。全部内容为静态阅读、未安装、未执行、未实测，未运行任何批处理、COPY、数据库或连接池测试。

## 一、pgconn.Batch 与 MultiResultReader

### 1. Batch.ExecParams 与 ExecPrepared 的消息序列

原文件 `pgconn/pgconn.go` L2048-2086：
```go
// ExecParams appends an ExecParams command to the batch. See PgConn.ExecParams for parameter descriptions.
func (batch *Batch) ExecParams(sql string, paramValues [][]byte, paramOIDs []uint32, paramFormats, resultFormats []int16) {
	if batch.err != nil {
		return
	}

	batch.buf, batch.err = (&pgproto3.Parse{Query: sql, ParameterOIDs: paramOIDs}).Encode(batch.buf)
	if batch.err != nil {
		return
	}
	batch.ExecPrepared("", paramValues, paramFormats, resultFormats)
}

// ExecPrepared appends an ExecPrepared e command to the batch. See PgConn.ExecPrepared for parameter descriptions.
func (batch *Batch) ExecPrepared(stmtName string, paramValues [][]byte, paramFormats, resultFormats []int16) {
	if batch.err != nil {
		return
	}

	batch.buf, batch.err = (&pgproto3.Bind{PreparedStatement: stmtName, ParameterFormatCodes: paramFormats, Parameters: paramValues, ResultFormatCodes: resultFormats}).Encode(batch.buf)
	if batch.err != nil {
		return
	}

	// The statement data queues must have one entry per command so results can be matched with the correct statement
	// description. This command requests a RowDescription from the server so it queues a nil placeholder.
	batch.statementDescriptions = append(batch.statementDescriptions, nil)
	batch.resultFormats = append(batch.resultFormats, nil)

	batch.buf, batch.err = (&pgproto3.Describe{ObjectType: 'P'}).Encode(batch.buf)
	if batch.err != nil {
		return
	}

	batch.buf, batch.err = (&pgproto3.Execute{}).Encode(batch.buf)
	if batch.err != nil {
		return
	}
}
```

`Batch.ExecParams` 若 batch 已有错误立即返回；否则先把 `Parse{Query: sql, ParameterOIDs: paramOIDs}` 编码进 `batch.buf`，再以空语句名调用 `ExecPrepared`（复用未命名预处理语句）。`ExecPrepared` 追加 `Bind`（语句名、参数格式码、参数值、结果格式码），并向 `statementDescriptions` 与 `resultFormats` 各压入一个 nil 占位；注释说明每个命令都必须有队列条目才能把结果与正确的语句描述匹配，而该命令请求服务端返回 RowDescription，所以先放占位。随后追加 `Describe{ObjectType: 'P'}` 与 `Execute{}`。任一编码错误被记录在 `batch.err`，后续追加方法直接跳过，最终在 `ExecBatch` 统一检查。

### 2. Batch.ExecStatement 的语句描述与条件 Describe

原文件 `pgconn/pgconn.go` L2088-2122：
```go
// ExecStatement appends an ExecStatement command to the batch. See PgConn.ExecPrepared for parameter descriptions.
//
// This differs from ExecPrepared in that it takes a *StatementDescription instead of just the prepared statement name.
// Because it has the *StatementDescription it can avoid the Describe Portal message that ExecPrepared must send to get
// the result column descriptions. However, if the statement description has no fields then a Describe is still sent, as
// an empty Fields may mean the results were not knowable at prepare time, e.g. a FETCH from a cursor that did not exist
// yet.
func (batch *Batch) ExecStatement(statementDescription *StatementDescription, paramValues [][]byte, paramFormats, resultFormats []int16) {
	if batch.err != nil {
		return
	}

	batch.buf, batch.err = (&pgproto3.Bind{PreparedStatement: statementDescription.Name, ParameterFormatCodes: paramFormats, Parameters: paramValues, ResultFormatCodes: resultFormats}).Encode(batch.buf)
	if batch.err != nil {
		return
	}

	if len(statementDescription.Fields) == 0 {
		// The cached field descriptions are empty, which can occur when the statement's result set was not known at
		// prepare time, e.g. a FETCH from a cursor that did not exist yet. Send a Describe so the server supplies the
		// actual row description when the statement is executed.
		batch.buf, batch.err = (&pgproto3.Describe{ObjectType: 'P'}).Encode(batch.buf)
		if batch.err != nil {
			return
		}
	}

	batch.statementDescriptions = append(batch.statementDescriptions, statementDescription)
	batch.resultFormats = append(batch.resultFormats, resultFormats)

	batch.buf, batch.err = (&pgproto3.Execute{}).Encode(batch.buf)
	if batch.err != nil {
		return
	}
}
```

`ExecStatement` 与 `ExecPrepared` 的差别在于直接接收 `*StatementDescription`。它用 `statementDescription.Name` 构造 `Bind`；注释说明由于持有描述通常可省去 portal 的 `Describe`，但若 `len(statementDescription.Fields) == 0` 仍必须发送 `Describe{ObjectType: 'P'}`，因为空 `Fields` 可能表示准备时无法确定结果列（例如游标尚不存在时的 `FETCH`）。随后它把该描述与 `resultFormats` 入队（不再是 nil 占位）并追加 `Execute{}`。

### 3. ExecBatch 的锁定、Sync 追加与单次写入

原文件 `pgconn/pgconn.go` L2124-2185：
```go
// ExecBatch executes all the queries in batch in a single round-trip. Execution is implicitly transactional unless a
// transaction is already in progress or SQL contains transaction control statements. This is a simpler way of executing
// multiple queries in a single round trip than using pipeline mode.
func (pgConn *PgConn) ExecBatch(ctx context.Context, batch *Batch) *MultiResultReader {
	if batch.err != nil {
		return &MultiResultReader{
			closed: true,
			err:    batch.err,
		}
	}

	if err := pgConn.lock(); err != nil {
		return &MultiResultReader{
			closed: true,
			err:    err,
		}
	}

	pgConn.multiResultReader = MultiResultReader{
		pgConn:                pgConn,
		ctx:                   ctx,
		statementDescriptions: batch.statementDescriptions,
		resultFormats:         batch.resultFormats,
	}
	multiResult := &pgConn.multiResultReader

	if ctx != context.Background() {
		select {
		case <-ctx.Done():
			multiResult.closed = true
			multiResult.err = newContextAlreadyDoneError(ctx)
			pgConn.unlock()
			return multiResult
		default:
		}
		pgConn.contextWatcher.Watch(ctx)
	}

	batch.buf, batch.err = (&pgproto3.Sync{}).Encode(batch.buf)
	if batch.err != nil {
		pgConn.contextWatcher.Unwatch()
		multiResult.err = normalizeTimeoutError(multiResult.ctx, batch.err)
		multiResult.closed = true
		pgConn.asyncClose()
		return multiResult
	}

	_, err := func(buf []byte) (int, error) {
		pgConn.enterPotentialWriteReadDeadlock()
		defer pgConn.exitPotentialWriteReadDeadlock()
		return pgConn.conn.Write(buf)
	}(batch.buf)
	if err != nil {
		pgConn.contextWatcher.Unwatch()
		multiResult.err = normalizeTimeoutError(multiResult.ctx, err)
		multiResult.closed = true
		pgConn.asyncClose()
		return multiResult
	}

	return multiResult
}
```

`ExecBatch` 注释说明整批在单次往返中执行，除已处于事务中或 SQL 包含事务控制语句外隐含一个事务。若 `batch.err` 非空直接返回 closed 且带错的 `MultiResultReader`；否则锁定连接（失败同样返回 closed 错误）。它把 `batch.statementDescriptions` 与 `resultFormats` 交给复用的 `pgConn.multiResultReader`，对非 Background 上下文先检查是否已取消并挂上 context watcher。随后把 `Sync{}` 追加到 `batch.buf`，在 `enterPotentialWriteReadDeadlock`/`exitPotentialWriteReadDeadlock` 保护下用一次 `conn.Write` 写出整个缓冲；编码或写入错误会 Unwatch、规范化错误、标记 closed 并 `asyncClose`。成功返回 `multiResult` 供调用方逐个读取。

### 4. NextResult 的 DataRow 前置描述检查与 BindComplete 队列对齐

原文件 `pgconn/pgconn.go` L1702-1760：
```go
// NextResult returns advances the MultiResultReader to the next result and returns true if a result is available.
func (mrr *MultiResultReader) NextResult() bool {
	for !mrr.closed && mrr.err == nil {
		msg, _ := mrr.pgConn.peekMessage()
		if _, ok := msg.(*pgproto3.DataRow); ok {
			if sd := mrr.currentStatementDescription; sd != nil {
				rr := ResultReader{
					pgConn:            mrr.pgConn,
					multiResultReader: mrr,
					ctx:               mrr.ctx,
				}

				// This result corresponds to a Batch.ExecStatement command. No RowDescription was requested from the
				// server so the field descriptions come from the statement description that was provided when queuing
				// the batch.
				resultFormats := mrr.currentResultFormats
				mrr.currentStatementDescription = nil
				mrr.currentResultFormats = nil

				sdFields := sd.Fields
				rr.fieldDescriptions = rr.pgConn.getFieldDescriptionSlice(len(sdFields))

				err := combineFieldDescriptionsAndResultFormats(rr.fieldDescriptions, sdFields, resultFormats)
				if err != nil {
					rr.concludeCommand(CommandTag{}, err)
				}

				mrr.pgConn.resultReader = rr
				mrr.rr = &mrr.pgConn.resultReader
				return true
			}

			mrr.err = fmt.Errorf("unexpected DataRow message without preceding RowDescription")
			return false
		}

		msg, err := mrr.receiveMessage()
		if err != nil {
			return false
		}

		switch msg := msg.(type) {
		case *pgproto3.BindComplete:
			// Every command in a batch begins with a BindComplete. Pop this command's statement data so that the
			// following messages are matched with the correct statement description. It must be popped here rather than
			// when a DataRow is peeked because a command that returns no rows would otherwise leave its entry in the
			// queue, misaligning the statement descriptions for all subsequent commands.
			if len(mrr.statementDescriptions) > 0 {
				mrr.currentStatementDescription = mrr.statementDescriptions[0]
				mrr.statementDescriptions = mrr.statementDescriptions[1:]
				mrr.currentResultFormats = mrr.resultFormats[0]
				mrr.resultFormats = mrr.resultFormats[1:]
			} else {
				mrr.currentStatementDescription = nil
				mrr.currentResultFormats = nil
			}
		case *pgproto3.RowDescription:
			mrr.currentStatementDescription = nil
			mrr.currentResultFormats = nil
```

`NextResult` 先 `peekMessage`：若队首是 `DataRow`，必须已有 `currentStatementDescription`（来自 `BindComplete` 时的语句描述），否则返回 `unexpected DataRow message without preceding RowDescription`；有描述时构造 `ResultReader`，取出并清空当前描述与结果格式，按 `sd.Fields` 分配字段描述并用 `combineFieldDescriptionsAndResultFormats` 合并格式信息，随后把连接的结果读取器指向它并返回 true。若队首不是 DataRow，则调用 `receiveMessage` 按类型处理：`BindComplete` 时从队列头部弹出该命令的 `statementDescription` 与 `resultFormats` 赋给 `current*`；注释强调必须在 `BindComplete` 而不仅仅在 peek 到 `DataRow` 时弹出，否则无行结果的命令会留下条目并使后续所有命令的描述错位；队列为空时把当前描述置 nil。`RowDescription` 分支重置当前描述并构造结果读取器（节选到此行）。

## 二、COPY 协议：pgconn.CopyFrom 与 copyFrom 构建器

### 5. pgconn.CopyFrom 的查询、并发 CopyData 与写错误处理

原文件 `pgconn/pgconn.go` L1518-1579：
```go
func (pgConn *PgConn) CopyFrom(ctx context.Context, r io.Reader, sql string) (CommandTag, error) {
	if err := pgConn.lock(); err != nil {
		return CommandTag{}, err
	}
	defer pgConn.unlock()

	if ctx != context.Background() {
		select {
		case <-ctx.Done():
			return CommandTag{}, newContextAlreadyDoneError(ctx)
		default:
		}
		pgConn.contextWatcher.Watch(ctx)
		defer pgConn.contextWatcher.Unwatch()
	}

	// Send copy from query
	pgConn.frontend.SendQuery(&pgproto3.Query{String: sql})
	err := pgConn.flushWithPotentialWriteReadDeadlock()
	if err != nil {
		pgConn.asyncClose()
		return CommandTag{}, normalizeTimeoutError(ctx, err)
	}

	// Send copy data
	abortCopyChan := make(chan struct{})
	copyErrChan := make(chan error, 1)
	signalMessageChan := pgConn.signalMessage()
	var wg sync.WaitGroup
	wg.Go(func() {
		buf := iobufpool.Get(65536)
		defer iobufpool.Put(buf)
		(*buf)[0] = 'd'

		for {
			n, readErr := r.Read((*buf)[5:cap(*buf)])
			if n > 0 {
				*buf = (*buf)[0 : n+5]
				pgio.SetInt32((*buf)[1:], int32(n+4))

				writeErr := pgConn.frontend.SendUnbufferedEncodedCopyData(*buf)
				if writeErr != nil {
					// Write errors are always fatal, but we can't use asyncClose because we are in a different goroutine. Not
					// setting pgConn.status or closing pgConn.cleanupDone for the same reason.
					pgConn.conn.Close()

					copyErrChan <- writeErr
					return
				}
			}
			if readErr != nil {
				copyErrChan <- readErr
				return
			}

			select {
			case <-abortCopyChan:
				return
			default:
			}
		}
	})
```

`CopyFrom` 先锁定连接并在非 Background 上下文下预先检查取消、挂上 context watcher。它用简单查询发送 `sql`（例如 COPY ... FROM STDIN）并刷新；错误会 `asyncClose`。随后启动 `signalMessage()` 以并发接收 Notice/Error 等非数据消息，并启动后台 goroutine：从 `iobufpool` 取 65536 字节缓冲，把首字节设为 `'d'`（CopyData 消息类型），循环从 `r.Read` 读入 `buf[5:cap]`，读到数据时改写 `buf[1:]` 的 4 字节长度为 `n+4` 并调用 `SendUnbufferedEncodedCopyData` 发送。写错误在 goroutine 内只能直接关闭底层连接（不能调用 `asyncClose`），随后把错误发到 `copyErrChan`；读结束或错误也送入该通道，`abortCopyChan` 可在主循环结束后通知 goroutine 退出。

### 6. Notice/Error 监听、CopyDone/CopyFail 与结果收尾

原文件 `pgconn/pgconn.go` L1581-1646：
```go
	var pgErr error
	var copyErr error
	for copyErr == nil && pgErr == nil {
		select {
		case copyErr = <-copyErrChan:
		case <-signalMessageChan:
			// If pgConn.receiveMessage encounters an error it will call pgConn.asyncClose. But that is a race condition with
			// the goroutine. So instead check pgConn.bufferingReceiveErr which will have been set by the signalMessage. If an
			// error is found then forcibly close the connection without sending the Terminate message.
			if err := pgConn.bufferingReceiveErr; err != nil {
				pgConn.status = connStatusClosed
				pgConn.conn.Close()
				close(pgConn.cleanupDone)
				return CommandTag{}, normalizeTimeoutError(ctx, err)
			}
			// peekMessage never returns err in the bufferingReceive mode - it only forwards the bufferingReceive variables.
			// Therefore, the only case for receiveMessage to return err is during handling of the ErrorResponse message type
			// and using pgOnError handler to determine the connection is no longer valid (and thus closing the conn).
			msg, serverError := pgConn.receiveMessage()
			if serverError != nil {
				close(abortCopyChan)
				return CommandTag{}, serverError
			}

			switch msg := msg.(type) {
			case *pgproto3.ErrorResponse:
				pgErr = ErrorResponseToPgError(msg)
			default:
				signalMessageChan = pgConn.signalMessage()
			}
		}
	}
	close(abortCopyChan)
	// Make sure io goroutine finishes before writing.
	wg.Wait()

	if copyErr == io.EOF || pgErr != nil {
		pgConn.frontend.Send(&pgproto3.CopyDone{})
	} else {
		pgConn.frontend.Send(&pgproto3.CopyFail{Message: copyErr.Error()})
	}
	err = pgConn.flushWithPotentialWriteReadDeadlock()
	if err != nil {
		pgConn.asyncClose()
		return CommandTag{}, normalizeTimeoutError(ctx, err)
	}

	// Read results
	var commandTag CommandTag
	for {
		msg, err := pgConn.receiveMessage()
		if err != nil {
			pgConn.asyncClose()
			return CommandTag{}, normalizeTimeoutError(ctx, err)
		}

		switch msg := msg.(type) {
		case *pgproto3.ReadyForQuery:
			return commandTag, pgErr
		case *pgproto3.CommandComplete:
			commandTag = pgConn.makeCommandTag(msg.CommandTag)
		case *pgproto3.ErrorResponse:
			pgErr = ErrorResponseToPgError(msg)
		}
	}
}
```

主循环在 `copyErr` 与 `pgErr` 都为 nil 时 select 两个来源：`copyErrChan` 直接记录读/写错误；`signalMessageChan` 触发时先检查 `bufferingReceiveErr`，若非 nil 则把连接置 closed、关闭底层连接与 `cleanupDone` 并按上下文错误返回（注释解释这是为了避免与后台 goroutine 竞争，直接硬关闭）。否则调用 `receiveMessage`：若返回错误则关闭 `abortCopyChan` 并返回；若是 `ErrorResponse` 记录为 `pgErr`，其它消息（例如 mid-stream 的 NoticeResponse）则重新调用 `signalMessage()` 继续监听。循环结束关闭 `abortCopyChan` 并 `wg.Wait()` 等后台 goroutine 退出；若 `copyErr == io.EOF` 或已收到 `pgErr` 则发送 `CopyDone`，否则发送携带错误文本的 `CopyFail`。刷新后读取结果：`CommandComplete` 保存命令标签，`ErrorResponse` 记录 `pgErr`，`ReadyForQuery` 时返回 `commandTag, pgErr`；接收或刷新失败会 `asyncClose`。

### 7. copyFrom.run 的标识符引用、模式降级与 io.Pipe 生产者

原文件 `copy_from.go` L118-160：
```go
func (ct *copyFrom) run(ctx context.Context) (int64, error) {
	if ct.conn.copyFromTracer != nil {
		ctx = ct.conn.copyFromTracer.TraceCopyFromStart(ctx, ct.conn, TraceCopyFromStartData{
			TableName:   ct.tableName,
			ColumnNames: ct.columnNames,
		})
	}

	quotedTableName := ct.tableName.Sanitize()
	cbuf := &bytes.Buffer{}
	for i, cn := range ct.columnNames {
		if i != 0 {
			cbuf.WriteString(", ")
		}
		cbuf.WriteString(quoteIdentifier(cn))
	}
	quotedColumnNames := cbuf.String()

	var sd *pgconn.StatementDescription
	switch ct.mode {
	case QueryExecModeExec, QueryExecModeSimpleProtocol:
		// These modes don't support the binary format. Before the inclusion of the
		// QueryExecModes, Conn.Prepare was called on every COPY operation to get
		// the OIDs. These prepared statements were not cached.
		//
		// Since that's the same behavior provided by QueryExecModeDescribeExec,
		// we'll default to that mode.
		ct.mode = QueryExecModeDescribeExec
		fallthrough
	case QueryExecModeCacheStatement, QueryExecModeCacheDescribe, QueryExecModeDescribeExec:
		var err error
		sd, err = ct.conn.getStatementDescription(
			ctx,
			ct.mode,
			fmt.Sprintf("select %s from %s", quotedColumnNames, quotedTableName),
		)
		if err != nil {
			return 0, fmt.Errorf("statement description failed: %w", err)
		}
	default:
		return 0, fmt.Errorf("unknown QueryExecMode: %v", ct.mode)
	}

```

`copyFrom.run` 先调用 `copyFromTracer.TraceCopyFromStart`；表名通过 `ct.tableName.Sanitize()` 处理，列名逐个经 `quoteIdentifier` 并用逗号拼接，避免把用户输入直接拼入 COPY 语句。模式处理上，`QueryExecModeExec` 与 `QueryExecModeSimpleProtocol` 不支持二进制格式，因此转为 `QueryExecModeDescribeExec`（注释回顾了历史上每次都 `Prepare` 取 OID 的行为）；所有模式随后调用 `getStatementDescription` 对 `select 列名 from 表名` 取语句描述以获得字段 OID，出错包装为 `statement description failed`；未知模式返回 `unknown QueryExecMode`。

原文件 `copy_from.go` L161-206：
```go
	r, w := io.Pipe()
	doneChan := make(chan struct{})

	go func() {
		defer close(doneChan)

		// Purposely NOT using defer w.Close(). See https://github.com/golang/go/issues/24283.
		buf := ct.conn.wbuf

		buf = append(buf, "PGCOPY\n\377\r\n\000"...)
		buf = pgio.AppendInt32(buf, 0)
		buf = pgio.AppendInt32(buf, 0)

		moreRows := true
		for moreRows {
			var err error
			moreRows, buf, err = ct.buildCopyBuf(buf, sd)
			if err != nil {
				w.CloseWithError(err)
				return
			}

			if ct.rowSrc.Err() != nil {
				w.CloseWithError(ct.rowSrc.Err())
				return
			}

			if len(buf) > 0 {
				_, err = w.Write(buf)
				if err != nil {
					w.Close()
					return
				}
			}

			buf = buf[:0]
		}

		w.Close()
	}()

	commandTag, err := ct.conn.pgConn.CopyFrom(ctx, r, fmt.Sprintf("copy %s ( %s ) from stdin binary;", quotedTableName, quotedColumnNames))

	r.Close()
	<-doneChan

```

`copyFrom.run` 创建 `io.Pipe` 与 `doneChan`，启动生产者 goroutine（注释特别说明不 defer `w.Close()`，引用 Go issue 24283）：先向缓冲追加 PGCOPY 二进制头 `PGCOPY\n\377\r\n\000`，随后两个 int32 0 分别代表 flags 与 header extension length；循环调用 `buildCopyBuf`，若有行源错误或编码错误就 `w.CloseWithError` 退出，有数据则写入 pipe 并清空缓冲，结束后 `w.Close()`。主 goroutine 调用 `pgConn.CopyFrom(ctx, r, fmt.Sprintf("copy %s ( %s ) from stdin binary;", quotedTableName, quotedColumnNames))`，随后 `r.Close()` 并等待生产者退出，再在 L207 之后调用 tracer 结束钩子（节选在 tracer 结束前结束）。

### 8. buildCopyBuf 的 65531 字节分块与值数校验

原文件 `copy_from.go` L217-255：
```go
func (ct *copyFrom) buildCopyBuf(buf []byte, sd *pgconn.StatementDescription) (bool, []byte, error) {
	const sendBufSize = 65536 - 5 // The packet has a 5-byte header
	lastBufLen := 0
	largestRowLen := 0

	for ct.rowSrc.Next() {
		lastBufLen = len(buf)

		values, err := ct.rowSrc.Values()
		if err != nil {
			return false, nil, err
		}
		if len(values) != len(ct.columnNames) {
			return false, nil, fmt.Errorf("expected %d values, got %d values", len(ct.columnNames), len(values))
		}

		buf = pgio.AppendInt16(buf, int16(len(ct.columnNames)))
		for i, val := range values {
			buf, err = encodeCopyValue(ct.conn.typeMap, buf, sd.Fields[i].DataTypeOID, val)
			if err != nil {
				return false, nil, err
			}
		}

		rowLen := len(buf) - lastBufLen
		if rowLen > largestRowLen {
			largestRowLen = rowLen
		}

		// Try not to overflow size of the buffer PgConn.CopyFrom will be reading into. If that happens then the nature of
		// io.Pipe means that the next Read will be short. This can lead to pathological send sizes such as 65531, 13, 65531
		// 13, 65531, 13, 65531, 13.
		if len(buf) > sendBufSize-largestRowLen {
			return true, buf, nil
		}
	}

	return false, buf, nil
}
```

`buildCopyBuf` 设定 `sendBufSize = 65536 - 5`（数据包有 5 字节帧头）。对 `rowSrc.Next()` 的每一行先取 `Values()`，若值数量与 `ct.columnNames` 不一致返回 `expected %d values, got %d values`；随后写入 2 字节列数并按 `sd.Fields[i].DataTypeOID` 对每列调用 `encodeCopyValue`。每行结束后记录本批最大行 `largestRowLen`，并检查 `len(buf) > sendBufSize-largestRowLen`：若是则返回 true 让生产者把当前批写出。注释说明这是为了不撑满 `PgConn.CopyFrom` 读取缓冲，否则 `io.Pipe` 会制造 65531、13、65531、13 之类的病态短读；当没有更多行时返回 false 让调用方写出剩余数据。

## 三、高层 Batch、Rows 与批量发送路径

### 9. Batch 文档与 BatchResults.Close 契约

原文件 `batch.go` L62-98：
```go
// Batch queries are a way of bundling multiple queries together to avoid
// unnecessary network round trips. A Batch must only be sent once.
type Batch struct {
	QueuedQueries []*QueuedQuery

	txOptions *TxOptions
}

// BeginTx queues the query that begins a transaction with txOptions as the first query of b, saving the round trip that
// [Conn.BeginTx] spends on it. It must be called before any query is queued and panics otherwise. Like any queued query,
// the begin query has a result: it is the first result of the batch. The transaction is available from
// [BatchResults.Tx] once b has been sent.
func (b *Batch) BeginTx(txOptions TxOptions) {
	if len(b.QueuedQueries) != 0 {
		panic("Batch.BeginTx must be called before any query is queued")
	}

	b.Queue(txOptions.beginSQL())
	b.txOptions = &txOptions
}

// Queue queues a query to batch b. query can be an SQL query or the name of a prepared statement. The only pgx option
// argument that is supported is [QueryRewriter]. Queries are executed using the connection's DefaultQueryExecMode
// (see [ConnConfig.DefaultQueryExecMode]).
//
// While query can contain multiple statements if the connection's DefaultQueryExecMode is [QueryExecModeSimpleProtocol],
// this should be avoided. QueuedQuery.Fn must not be set as it will only be called for the first query. That is,
// [QueuedQuery.Query], [QueuedQuery.QueryRow], and [QueuedQuery.Exec] must not be called. In addition, any error
// messages or tracing that include the current query may reference the wrong query.
func (b *Batch) Queue(query string, arguments ...any) *QueuedQuery {
	qq := &QueuedQuery{
		SQL:       query,
		Arguments: arguments,
	}
	b.QueuedQueries = append(b.QueuedQueries, qq)
	return qq
}
```

`Batch` 文档说明它用于把多个查询合并以避免多次往返，且一个 `Batch` 只能发送一次；`BeginTx` 必须在任何查询入队前调用（否则 panic），它把开启事务的 SQL 作为第一个查询排队并记录 `txOptions`。`Queue` 接受 SQL 或预处理语句名，唯一支持的 pgx 选项参数是 `QueryRewriter`，查询按连接的 `DefaultQueryExecMode` 执行。注释警告：虽然 `SimpleProtocol` 下 SQL 可以包含多条语句，但应避免；此时 `QueuedQuery.Fn` 不得设置，因为它只会对第一条查询调用，且错误消息或追踪中引用的查询可能不是实际出错的那条。

原文件 `batch.go` L118-137：
```go
	// Close closes the batch operation. All unread results are read and any callback functions registered with
	// [QueuedQuery.Query], [QueuedQuery.QueryRow], or [QueuedQuery.Exec] will be called. If a callback function returns an
	// error or the batch encounters an error subsequent callback functions will not be called.
	//
	// For simple batch inserts inside a transaction or similar queries, it's sufficient to not set any callbacks,
	// and just handle the return value of Close.
	//
	// Close must be called before the underlying connection can be used again. Any error that occurred during a batch
	// operation may have made it impossible to resyncronize the connection with the server. In this case the underlying
	// connection will have been closed.
	//
	// Close is safe to call multiple times. If it returns an error subsequent calls will return the same error. Callback
	// functions will not be rerun.
	Close() error

	// Tx returns the transaction begun by [Batch.BeginTx], or nil if the batch did not begin one. It is available before
	// Close is called so that a Rollback can be deferred as usual, but the transaction must not otherwise be used until
	// Close has been called. If the batch fails before the transaction is begun, the transaction is closed by the time
	// Close returns, and its methods return an error where errors.Is(ErrTxClosed) is true.
	Tx() Tx
```

`BatchResults.Close` 的接口注释规定：关闭时会读完所有未读结果，并调用通过 `QueuedQuery.Query`/`QueryRow`/`Exec` 注册的回调；若回调返回错误或批处理本身出错，后续回调不再调用。简单批量插入可不设回调，只处理 `Close` 返回值。调用 `Close` 前底层连接不能被复用；批处理期间的错误可能让连接无法与服务端重新同步，此时底层连接会被关闭。`Close` 可安全多次调用，后续调用返回同一错误且回调不会重跑。`Tx()` 返回 `BeginTx` 开启的事务或 nil；它在 `Close` 前可取以便 defer `Rollback`，但除此之外事务在 `Close` 前不得使用；若批处理在事务开始前失败，`Close` 返回时事务已关闭且其方法返回满足 `errors.Is(err, ErrTxClosed)` 的错误。

### 10. pipelineBatchResults.Close 的读尽、回调与缓存失效

原文件 `batch.go` L454-496：
```go
// Close closes the batch operation. Any error that occurred during a batch operation may have made it impossible to
// resyncronize the connection with the server. In this case the underlying connection will have been closed.
func (br *pipelineBatchResults) Close() error {
	defer func() {
		if !br.endTraced {
			if br.conn.batchTracer != nil {
				br.conn.batchTracer.TraceBatchEnd(br.ctx, br.conn, TraceBatchEndData{Err: br.err})
			}
			br.endTraced = true
		}

		invalidateCachesOnBatchResultsError(br.conn, br.b, br.err)
	}()

	if br.err == nil && br.lastRows != nil && br.lastRows.err != nil {
		br.err = br.lastRows.err
	}

	if br.closed {
		return br.err
	}

	// Read and run fn for all remaining items
	for br.err == nil && !br.closed && br.b != nil && br.qqIdx < len(br.b.QueuedQueries) {
		if br.b.QueuedQueries[br.qqIdx].Fn != nil {
			err := br.b.QueuedQueries[br.qqIdx].Fn(br)
			if err != nil {
				br.err = err
			}
		} else {
			br.Exec()
		}
	}

	br.closed = true

	err := br.pipeline.Close()
	if br.err == nil {
		br.err = err
	}

	return br.err
}
```

`pipelineBatchResults.Close` 用 defer 保证先结束追踪（若尚未结束）再调用 `invalidateCachesOnBatchResultsError(br.conn, br.b, br.err)`，使任何批处理错误都触发相关语句/描述缓存失效。若 `lastRows` 存在错误且当前无错则采用它；已关闭则直接返回已有错误。否则循环处理剩余队列直到出错或队列用尽：若当前 `QueuedQuery.Fn` 非 nil 就调用并把返回错误记入 `br.err`，否则调用 `br.Exec()`；然后置 `closed = true`，调用 `pipeline.Close()` 并在无先前错误时采用它的错误，最后返回 `br.err`。这段把文档中的“读尽未读结果、条件执行回调、关闭底层 pipeline”落到单一收尾路径。

### 11. 错误失效与 ErrPreprocessingBatch 隐藏 SQL

原文件 `batch.go` L603-646：
```go
// invalidates statement and description caches on batch results error
func invalidateCachesOnBatchResultsError(conn *Conn, b *Batch, err error) {
	if err != nil && conn != nil && b != nil {
		if sc := conn.statementCache; sc != nil {
			for _, bi := range b.QueuedQueries {
				sc.Invalidate(bi.SQL)
			}
		}

		if sc := conn.descriptionCache; sc != nil {
			for _, bi := range b.QueuedQueries {
				sc.Invalidate(bi.SQL)
			}
		}
	}
}

// ErrPreprocessingBatch occurs when an error is encountered while preprocessing a batch.
// The two preprocessing steps are "prepare" (server-side SQL parse/plan) and
// "build" (client-side argument encoding).
type ErrPreprocessingBatch struct {
	step string // "prepare" or "build"
	sql  string
	err  error
}

func newErrPreprocessingBatch(step, sql string, err error) ErrPreprocessingBatch {
	return ErrPreprocessingBatch{step: step, sql: sql, err: err}
}

func (e ErrPreprocessingBatch) Error() string {
	// intentionally not including the SQL query in the error message
	// to avoid leaking potentially sensitive information into logs.
	// If the user wants the SQL, they can call SQL().
	return fmt.Sprintf("error preprocessing batch (%s): %v", e.step, e.err)
}

func (e ErrPreprocessingBatch) Unwrap() error {
	return e.err
}

func (e ErrPreprocessingBatch) SQL() string {
	return e.sql
}
```

`invalidateCachesOnBatchResultsError` 仅在 `err != nil`、`conn != nil`、`b != nil` 时动作：遍历 `b.QueuedQueries`，把每条 SQL 从 `statementCache` 与 `descriptionCache` 中失效，避免批量失败后仍复用可能已损坏的预处理描述。`ErrPreprocessingBatch` 记录阶段 `step`（`prepare` 或 `build`）、原始 `sql` 与底层错误；`Error()` 明确不包含 SQL 文本，注释说明是为了避免敏感信息进入日志，需要 SQL 的调用方必须显式调用 `SQL()`；`Unwrap` 暴露底层错误。

### 12. Rows.Scan 的字段/目标数校验与 scanPlans 复用

原文件 `rows.go` L257-312：
```go
func (rows *baseRows) Scan(dest ...any) error {
	m := rows.typeMap
	fieldDescriptions := rows.FieldDescriptions()
	values := rows.values

	if len(fieldDescriptions) != len(values) {
		err := fmt.Errorf("number of field descriptions must equal number of values, got %d and %d", len(fieldDescriptions), len(values))
		rows.fatal(err)
		return err
	}

	if len(dest) == 1 {
		if rc, ok := dest[0].(RowScanner); ok {
			err := rc.ScanRow(rows)
			if err != nil {
				rows.fatal(err)
			}
			return err
		}
	}

	if len(fieldDescriptions) != len(dest) {
		err := fmt.Errorf("number of field descriptions must equal number of destinations, got %d and %d", len(fieldDescriptions), len(dest))
		rows.fatal(err)
		return err
	}

	if rows.scanPlans == nil {
		rows.scanPlans = make([]pgtype.ScanPlan, len(values))
		rows.scanTypes = make([]reflect.Type, len(values))
		for i := range dest {
			rows.scanPlans[i] = m.PlanScan(fieldDescriptions[i].DataTypeOID, fieldDescriptions[i].Format, dest[i])
			rows.scanTypes[i] = reflect.TypeOf(dest[i])
		}
	}

	for i, dst := range dest {
		if dst == nil {
			continue
		}

		if rows.scanTypes[i] != reflect.TypeOf(dst) {
			rows.scanPlans[i] = m.PlanScan(fieldDescriptions[i].DataTypeOID, fieldDescriptions[i].Format, dest[i])
			rows.scanTypes[i] = reflect.TypeOf(dest[i])
		}

		err := rows.scanPlans[i].Scan(values[i], dst)
		if err != nil {
			err = ScanArgError{ColumnIndex: i, FieldName: fieldDescriptions[i].Name, Err: err}
			rows.fatal(err)
			return err
		}
	}

	return nil
}
```

`Scan` 先比较字段描述数量与当前行 `values` 数量，不等时构造 `number of field descriptions must equal number of values, got %d and %d`，调用 `rows.fatal`（关闭 rows）并返回。若只有一个目标且实现 `RowScanner`，直接交给它 `ScanRow(rows)`；否则要求字段数等于目标数，不等报 `number of field descriptions must equal number of destinations, got %d and %d`。`scanPlans` 首次使用时为每列按 `DataTypeOID`、格式码与目标分配 `PlanScan` 并记录目标反射类型；逐列扫描时跳过 nil 目标，若目标反射类型与缓存不同则重算该列 ScanPlan；扫描错误包装为 `ScanArgError{ColumnIndex, FieldName, Err}` 并 fatal。

### 13. Rows.Values 的字段/值数校验与 v5.13.0 错误化关闭语义

原文件 `rows.go` L314-362：
```go
func (rows *baseRows) Values() ([]any, error) {
	if rows.closed {
		return nil, errors.New("rows is closed")
	}

	fieldDescriptions := rows.FieldDescriptions()
	if len(fieldDescriptions) != len(rows.values) {
		err := fmt.Errorf("number of field descriptions must equal number of values, got %d and %d", len(fieldDescriptions), len(rows.values))
		rows.fatal(err)
		return nil, err
	}

	values := make([]any, 0, len(fieldDescriptions))

	for i := range fieldDescriptions {
		buf := rows.values[i]
		fd := &fieldDescriptions[i]

		if buf == nil {
			values = append(values, nil)
			continue
		}

		if dt, ok := rows.typeMap.TypeForOID(fd.DataTypeOID); ok {
			value, err := dt.Codec.DecodeValue(rows.typeMap, fd.DataTypeOID, fd.Format, buf)
			if err != nil {
				rows.fatal(err)
			}
			values = append(values, value)
		} else {
			switch fd.Format {
			case TextFormatCode:
				values = append(values, string(buf))
			case BinaryFormatCode:
				newBuf := make([]byte, len(buf))
				copy(newBuf, buf)
				values = append(values, newBuf)
			default:
				rows.fatal(errors.New("unknown format code"))
			}
		}

		if rows.Err() != nil {
			return nil, rows.Err()
		}
	}

	return values, rows.Err()
}
```

`Values` 在 rows 已关闭时返回 `rows is closed`；随后检查字段描述数量与 `rows.values` 数量，不等时构造与 `Scan` 相同措辞的错误，调用 `rows.fatal(err)` 并返回 `nil, err`。这段正是 `CHANGELOG.md` 中 GHSA-w9rp-vfrh-q8vv 所指的修复：以前少值或多值可能 panic，现在改为错误并关闭 rows。逐列解码时：nil 值追加 nil；OID 已注册时调用 `Codec.DecodeValue`，出错会 `rows.fatal(err)`（随后循环尾部检测 `rows.Err()` 并返回）；未注册 OID 时文本格式转 `string(buf)`，二进制格式复制一份新切片追加，未知格式码则 `rows.fatal(errors.New("unknown format code"))`。所有列处理完后返回 `values, rows.Err()`。

原文件 `rows.go` L376-392：
```go
type ScanArgError struct {
	ColumnIndex int
	FieldName   string
	Err         error
}

func (e ScanArgError) Error() string {
	if e.FieldName == "?column?" { // Don't include the fieldname if it's unknown
		return fmt.Sprintf("can't scan into dest[%d]: %v", e.ColumnIndex, e.Err)
	}

	return fmt.Sprintf("can't scan into dest[%d] (col: %s): %v", e.ColumnIndex, e.FieldName, e.Err)
}

func (e ScanArgError) Unwrap() error {
	return e.Err
}
```

`ScanArgError` 记录列下标、字段名与底层错误；其 `Error()` 对字段名为 `?column?`（未知列名）的情况省略列名，输出 `can't scan into dest[%d]: %v`，否则输出 `can't scan into dest[%d] (col: %s): %v`；`Unwrap` 返回底层错误以便 `errors.Is`/`errors.As` 透传。

### 14. 高层 Conn 的批量执行路径与 Pipeline 预处理

原文件 `conn.go` L1062-1094：
```go
func (c *Conn) sendBatchQueryExecModeExec(ctx context.Context, b *Batch) *batchResults {
	batch := &pgconn.Batch{}

	for _, bi := range b.QueuedQueries {
		sd := bi.sd
		if sd != nil {
			err := c.eqb.Build(c.typeMap, sd, bi.Arguments)
			if err != nil {
				return &batchResults{ctx: ctx, conn: c, err: err}
			}

			batch.ExecPrepared(sd.Name, c.eqb.ParamValues, c.eqb.ParamFormats, c.eqb.ResultFormats)
		} else {
			err := c.eqb.Build(c.typeMap, nil, bi.Arguments)
			if err != nil {
				return &batchResults{ctx: ctx, conn: c, err: err}
			}
			batch.ExecParams(bi.SQL, c.eqb.ParamValues, nil, c.eqb.ParamFormats, c.eqb.ResultFormats)
		}
	}

	c.eqb.reset() // Allow c.eqb internal memory to be GC'ed as soon as possible.

	mrr := c.pgConn.ExecBatch(ctx, batch)

	return &batchResults{
		ctx:   ctx,
		conn:  c,
		mrr:   mrr,
		b:     b,
		qqIdx: 0,
	}
}
```

`sendBatchQueryExecModeExec` 为每个排队查询构造 `pgconn.Batch`：若该查询已有语句描述 `sd`，用 `eqb.Build(c.typeMap, sd, bi.Arguments)` 编码后调用 `batch.ExecPrepared(sd.Name, ...)`；否则以 `sd == nil` 编码并调用 `batch.ExecParams(bi.SQL, ParamValues, nil, ...)`（`QueryExecModeExec` 的文本推断路径）。任一 `Build` 失败返回只含错误的 `batchResults`；循环结束后 `eqb.reset()` 并调用 `pgConn.ExecBatch`，把返回的 `MultiResultReader` 包进 `batchResults`。

原文件 `conn.go` L1181-1249：
```go
func (c *Conn) sendBatchExtendedWithDescription(ctx context.Context, b *Batch, distinctNewQueries []*pgconn.StatementDescription, sdCache stmtcache.Cache) (pbr *pipelineBatchResults) {
	pipeline := c.pgConn.StartPipeline(ctx)
	defer func() {
		if pbr != nil && pbr.err != nil {
			pipeline.Close()
		}
	}()

	// Prepare any needed queries
	if len(distinctNewQueries) > 0 {
		err := func() (err error) {
			for _, sd := range distinctNewQueries {
				pipeline.SendPrepare(sd.Name, sd.SQL, nil)
			}

			// Store all statements we are preparing into the cache. It's fine if it overflows because HandleInvalidated will
			// clean them up later.
			if sdCache != nil {
				for _, sd := range distinctNewQueries {
					sdCache.Put(sd)
				}
			}

			// If something goes wrong preparing the statements, we need to invalidate the cache entries we just added.
			defer func() {
				if err != nil && sdCache != nil {
					for _, sd := range distinctNewQueries {
						sdCache.Invalidate(sd.SQL)
					}
				}
			}()

			err = pipeline.Sync()
			if err != nil {
				return err
			}

			for _, sd := range distinctNewQueries {
				results, err := pipeline.GetResults()
				if err != nil {
					return newErrPreprocessingBatch("prepare", sd.SQL, err)
				}

				resultSD, ok := results.(*pgconn.StatementDescription)
				if !ok {
					return fmt.Errorf("expected statement description, got %T", results)
				}

				// Fill in the previously empty / pending statement descriptions.
				sd.ParamOIDs = resultSD.ParamOIDs
				sd.Fields = resultSD.Fields
			}

			results, err := pipeline.GetResults()
			if err != nil {
				return err
			}

			_, ok := results.(*pgconn.PipelineSync)
			if !ok {
				return fmt.Errorf("expected sync, got %T", results)
			}

			return nil
		}()
		if err != nil {
			return &pipelineBatchResults{ctx: ctx, conn: c, err: err, closed: true}
		}
	}
```

`sendBatchExtendedWithDescription` 启动 `StartPipeline` 并在返回错误时 defer 关闭 pipeline。对尚未缓存的语句（`distinctNewQueries`）：逐条 `SendPrepare`，并先把这些描述 `Put` 进缓存（注释：溢出没关系，后续 `HandleInvalidated` 会清理）；同时 defer 一段逻辑，若准备阶段出错就把刚放入缓存的 SQL 全部 `Invalidate`；随后 `pipeline.Sync()` 并逐条 `GetResults` 期望拿到 `*StatementDescription`，把服务端返回的 `ParamOIDs` 与 `Fields` 填回之前尚未填充的描述对象；最后再取一次结果并确认是 `*PipelineSync`。准备错误会用 `newErrPreprocessingBatch("prepare", sd.SQL, err)` 包装；成功后才在 L1251 之后逐条 `Build` 并发送，`Build` 失败则包装为 `"build"` 阶段的 `ErrPreprocessingBatch`。

## 四、pgxpool 配置、健康检查与 Acquire

### 15. 默认池参数与 Config 字段

原文件 `pgxpool/pool.go` L18-26：
```go
var (
	defaultMaxConns          = int32(4)
	defaultMinConns          = int32(0)
	defaultMinIdleConns      = int32(0)
	defaultMaxConnLifetime   = time.Hour
	defaultMaxConnIdleTime   = time.Minute * 30
	defaultHealthCheckPeriod = time.Minute
	defaultPingTimeout       = time.Duration(0)
)
```

默认值变量为：`defaultMaxConns = 4`、`defaultMinConns = 0`、`defaultMinIdleConns = 0`、`defaultMaxConnLifetime = 1h`、`defaultMaxConnIdleTime = 30m`、`defaultHealthCheckPeriod = 1m`、`defaultPingTimeout = 0`。注意 `MaxConns` 在未显式配置时实际取 `max(4, runtime.NumCPU())`（见 `ParseConfig`），这里的 4 只是下界基准。

原文件 `pgxpool/pool.go` L158-200：
```go
	// ShouldPing is called after a connection is acquired from the pool. If it returns true, the connection is pinged to check for liveness.
	// If this func is not set, the default behavior is to ping connections that have been idle for at least 1 second.
	ShouldPing func(context.Context, ShouldPingParams) bool

	// MaxConnLifetime is the duration since creation after which a connection will be automatically closed.
	// The default is 1 hour.
	MaxConnLifetime time.Duration

	// MaxConnLifetimeJitter is the duration after MaxConnLifetime to randomly decide to close a connection.
	// This helps prevent all connections from being closed at the exact same time, starving the pool.
	MaxConnLifetimeJitter time.Duration

	// MaxConnIdleTime is the duration after which an idle connection will be automatically closed by the health check.
	// The default is 30 minutes.
	MaxConnIdleTime time.Duration

	// PingTimeout is the maximum amount of time to wait for a connection to pong before considering it as unhealthy and
	// destroying it. If zero (the default), there is no separate ping timeout. A stalled ping can then use the acquiring
	// caller's full deadline, leaving no time to retry acquisition with another pooled connection. Set a positive timeout
	// when that retry should have time to run; a shorter timeout can also discard healthy connections during overload or
	// network latency. After the acquiring caller cancels, a ping is allowed at most one more minute to complete before
	// it is canceled.
	PingTimeout time.Duration

	// MaxConns is the maximum size of the pool. The default is the greater of 4 or runtime.NumCPU().
	MaxConns int32

	// MinConns is the minimum size of the pool. After connection closes, the pool might dip below MinConns. A low
	// number of MinConns might mean the pool is empty after MaxConnLifetime until the health check has a chance
	// to create new connections.
	// Each background attempt to satisfy MinConns and MinIdleConns has a 60-second timeout, including connection hooks.
	MinConns int32

	// MinIdleConns is the minimum number of idle connections in the pool. You can increase this to ensure that
	// there are always idle connections available. This can help reduce tail latencies during request processing,
	// as you can avoid the latency of establishing a new connection while handling requests. It is superior
	// to MinConns for this purpose.
	// Similar to MinConns, the pool might temporarily dip below MinIdleConns after connection closes.
	MinIdleConns int32

	// HealthCheckPeriod is the duration between checks of the health of idle connections.
	// The default is 1 minute.
	HealthCheckPeriod time.Duration
```

`ShouldPing` 若未设置，默认在连接空闲至少 1 秒时 Ping；`MaxConnLifetime` 默认 1 小时，`MaxConnLifetimeJitter` 在生命周期后随机延长关闭时间以避免所有连接同时失效导致池饥饿。`PingTimeout` 注释说明：为 0（默认）时没有独立 ping 超时，卡住的 ping 会耗尽获取者全部 deadline 而没有时间重试其它连接；设置为正值可留出重试时间，但也可能在高负载或网络抖动下丢弃健康连接；获取者取消后，ping 最多再被允许一分钟完成然后取消。`MaxConns` 默认大于 4 与 CPU 数中的较大者；`MinConns`/`MinIdleConns` 注释说明连接关闭后池可能短暂低于目标值，后台补足尝试每次有 60 秒超时（包含连接钩子），并建议用 `MinIdleConns` 降低尾延迟；`HealthCheckPeriod` 默认 1 分钟。

原文件 `pgxpool/pool.go` L275-281：
```go
	if config.ShouldPing != nil {
		p.shouldPing = config.ShouldPing
	} else {
		p.shouldPing = func(ctx context.Context, params ShouldPingParams) bool {
			return params.IdleDuration > time.Second
		}
	}
```

`NewWithConfig` 组装池时若用户未提供 `ShouldPing`，安装默认函数 `return params.IdleDuration > time.Second`，即严格大于 1 秒才触发 Ping；若提供了自定义 `ShouldPing` 则直接使用，覆盖默认行为。

### 16. ParseConfig 解析并移除 pool_* 运行时参数

原文件 `pgxpool/pool.go` L386-478：
```go
	if s, ok := config.ConnConfig.Config.RuntimeParams["pool_max_conns"]; ok {
		delete(connConfig.Config.RuntimeParams, "pool_max_conns")
		n, err := strconv.ParseInt(s, 10, 32)
		if err != nil {
			return nil, pgconn.NewParseConfigError(connString, "cannot parse pool_max_conns", err)
		}
		if n < 1 {
			return nil, pgconn.NewParseConfigError(connString, "pool_max_conns too small", err)
		}
		config.MaxConns = int32(n)
	} else {
		config.MaxConns = defaultMaxConns
		if numCPU := int32(runtime.NumCPU()); numCPU > config.MaxConns {
			config.MaxConns = numCPU
		}
	}

	if s, ok := config.ConnConfig.Config.RuntimeParams["pool_min_conns"]; ok {
		delete(connConfig.Config.RuntimeParams, "pool_min_conns")
		n, err := strconv.ParseInt(s, 10, 32)
		if err != nil {
			return nil, pgconn.NewParseConfigError(connString, "cannot parse pool_min_conns", err)
		}
		config.MinConns = int32(n)
	} else {
		config.MinConns = defaultMinConns
	}

	if s, ok := config.ConnConfig.Config.RuntimeParams["pool_min_idle_conns"]; ok {
		delete(connConfig.Config.RuntimeParams, "pool_min_idle_conns")
		n, err := strconv.ParseInt(s, 10, 32)
		if err != nil {
			return nil, pgconn.NewParseConfigError(connString, "cannot parse pool_min_idle_conns", err)
		}
		config.MinIdleConns = int32(n)
	} else {
		config.MinIdleConns = defaultMinIdleConns
	}

	if s, ok := config.ConnConfig.Config.RuntimeParams["pool_max_conn_lifetime"]; ok {
		delete(connConfig.Config.RuntimeParams, "pool_max_conn_lifetime")
		d, err := time.ParseDuration(s)
		if err != nil {
			return nil, pgconn.NewParseConfigError(connString, "cannot parse pool_max_conn_lifetime", err)
		}
		config.MaxConnLifetime = d
	} else {
		config.MaxConnLifetime = defaultMaxConnLifetime
	}

	if s, ok := config.ConnConfig.Config.RuntimeParams["pool_max_conn_idle_time"]; ok {
		delete(connConfig.Config.RuntimeParams, "pool_max_conn_idle_time")
		d, err := time.ParseDuration(s)
		if err != nil {
			return nil, pgconn.NewParseConfigError(connString, "cannot parse pool_max_conn_idle_time", err)
		}
		config.MaxConnIdleTime = d
	} else {
		config.MaxConnIdleTime = defaultMaxConnIdleTime
	}

	if s, ok := config.ConnConfig.Config.RuntimeParams["pool_health_check_period"]; ok {
		delete(connConfig.Config.RuntimeParams, "pool_health_check_period")
		d, err := time.ParseDuration(s)
		if err != nil {
			return nil, pgconn.NewParseConfigError(connString, "cannot parse pool_health_check_period", err)
		}
		config.HealthCheckPeriod = d
	} else {
		config.HealthCheckPeriod = defaultHealthCheckPeriod
	}

	if s, ok := config.ConnConfig.Config.RuntimeParams["pool_max_conn_lifetime_jitter"]; ok {
		delete(connConfig.Config.RuntimeParams, "pool_max_conn_lifetime_jitter")
		d, err := time.ParseDuration(s)
		if err != nil {
			return nil, pgconn.NewParseConfigError(connString, "cannot parse pool_max_conn_lifetime_jitter", err)
		}
		config.MaxConnLifetimeJitter = d
	}

	if s, ok := config.ConnConfig.Config.RuntimeParams["pool_ping_timeout"]; ok {
		delete(connConfig.Config.RuntimeParams, "pool_ping_timeout")
		d, err := time.ParseDuration(s)
		if err != nil {
			return nil, pgconn.NewParseConfigError(connString, "cannot parse pool_ping_timeout", err)
		}
		config.PingTimeout = d
	} else {
		config.PingTimeout = defaultPingTimeout
	}

	return config, nil
```

`ParseConfig` 从 `ConnConfig.Config.RuntimeParams` 读取一组 `pool_*` 参数，并在读取后立即 `delete` 它们，避免这些池选项被当作 PostgreSQL 启动参数发送给服务端。处理顺序：`pool_max_conns` 必须能解析为 int32 且 `>= 1`（否则 `ParseConfigError`，消息 `pool_max_conns too small`），未提供时用 `max(4, runtime.NumCPU())`；`pool_min_conns`、`pool_min_idle_conns` 直接转 int32；`pool_max_conn_lifetime`、`pool_max_conn_idle_time`、`pool_health_check_period` 用 `time.ParseDuration`，未提供时分别回填默认值 1h、30m、1m；`pool_max_conn_lifetime_jitter` 仅在提供时解析（默认保持零值）；`pool_ping_timeout` 用 `time.ParseDuration`，未提供时回填 0。各解析失败都返回带原 `connString` 与具体键说明的 `pgconn.NewParseConfigError`。

### 17. 健康检查触发、后台循环与过期/空闲销毁

原文件 `pgxpool/pool.go` L490-554：
```go
func (p *Pool) isExpired(res *puddle.Resource[*connResource]) bool {
	if p.maxConnLifetime <= 0 {
		return false
	}
	return time.Now().After(res.Value().maxAgeTime)
}

func (p *Pool) triggerHealthCheck() {
	const healthCheckDelay = 500 * time.Millisecond

	p.healthCheckMu.Lock()
	defer p.healthCheckMu.Unlock()

	if p.healthCheckTimer == nil {
		// Destroy is asynchronous so we give it time to actually remove itself from
		// the pool otherwise we might try to check the pool size too soon
		p.healthCheckTimer = time.AfterFunc(healthCheckDelay, func() {
			select {
			case <-p.closeChan:
			case p.healthCheckChan <- struct{}{}:
			default:
			}
		})
		return
	}

	p.healthCheckTimer.Reset(healthCheckDelay)
}

func (p *Pool) backgroundHealthCheck() {
	ticker := time.NewTicker(p.healthCheckPeriod)
	defer ticker.Stop()
	for {
		select {
		case <-p.closeChan:
			return
		case <-p.healthCheckChan:
			p.checkHealth()
		case <-ticker.C:
			p.checkHealth()
		}
	}
}

func (p *Pool) checkHealth() {
	for {
		// If checkMinConns failed we don't destroy any connections since we couldn't
		// even get to minConns
		if err := p.checkMinConns(); err != nil {
			// Should we log this error somewhere?
			break
		}
		if !p.checkConnsHealth() {
			// Since we didn't destroy any connections we can stop looping
			break
		}
		// Technically Destroy is asynchronous but 500ms should be enough for it to
		// remove it from the underlying pool
		select {
		case <-p.closeChan:
			return
		case <-time.After(500 * time.Millisecond):
		}
	}
}
```

`isExpired` 在 `maxConnLifetime <= 0` 时恒为 false，否则比较 `time.Now().After(res.Value().maxAgeTime)`。`triggerHealthCheck` 使用 500 毫秒延迟（注释：`Destroy` 是异步的，需要时间把资源从池中移除，否则可能过早检查池大小）；持有互斥锁，若定时器不存在则用 `time.AfterFunc` 在延迟后向 `healthCheckChan` 非阻塞发送信号或响应 `closeChan`，存在则 `Reset` 为 500 毫秒。`backgroundHealthCheck` 用 `healthCheckPeriod` 的 ticker 循环响应 `closeChan`、`healthCheckChan` 与 ticker 并调用 `checkHealth`。`checkHealth` 循环先 `checkMinConns`（失败即 break，不会销毁连接），再 `checkConnsHealth`（返回 false 即没有销毁则 break），否则等待 500 毫秒或关闭信号后继续。

原文件 `pgxpool/pool.go` L556-596：
```go
// checkConnsHealth will check all idle connections, destroy a connection if
// it's idle or too old, and returns true if any were destroyed
func (p *Pool) checkConnsHealth() bool {
	var destroyed bool
	totalConns := p.Stat().TotalConns()
	resources := p.p.AcquireAllIdle()
	for _, res := range resources {
		switch {
		// We're okay going under minConns if the lifetime is up
		case p.isExpired(res) && totalConns >= p.minConns:
			p.lifetimeDestroyCount.Add(1)
			res.Destroy()
			destroyed = true
			// Since Destroy is async we manually decrement totalConns.
			totalConns--
		case res.IdleDuration() > p.maxConnIdleTime && totalConns > p.minConns:
			p.idleDestroyCount.Add(1)
			res.Destroy()
			destroyed = true
			// Since Destroy is async we manually decrement totalConns.
			totalConns--
		default:
			res.ReleaseUnused()
		}
	}
	return destroyed
}

func (p *Pool) checkMinConns() error {
	// TotalConns can include ones that are being destroyed but we should have
	// sleep(500ms) around all of the destroys to help prevent that from throwing
	// off this check

	// Create the number of connections needed to get to both minConns and minIdleConns
	stat := p.Stat()
	toCreate := max(p.minConns-stat.TotalConns(), p.minIdleConns-stat.IdleConns())
	if toCreate > 0 {
		return p.createIdleResources(context.Background(), int(toCreate))
	}
	return nil
}
```

`checkConnsHealth` 取当前 `TotalConns()` 并 `AcquireAllIdle()` 获取全部空闲资源。对每个资源：若已过期且 `totalConns >= minConns`，递增 `lifetimeDestroyCount` 并销毁、人工递减 `totalConns`（注释说明生命周期到期时允许池低于 `minConns`，因此条件允许从 `totalConns == minConns` 再销毁一个）；否则若 `IdleDuration() > maxConnIdleTime` 且 `totalConns > minConns`，递增 `idleDestroyCount` 并销毁、递减计数（空闲销毁保持不低于 `minConns`）；其余调用 `ReleaseUnused()`。只要销毁过任意连接就返回 true。`checkMinConns` 计算 `toCreate = max(minConns - TotalConns(), minIdleConns - IdleConns())`，大于 0 时用后台上下文调用 `createIdleResources`。

### 18. createIdleResources 的一分钟超时与 Acquire 的过期、Ping 与取消处理

原文件 `pgxpool/pool.go` L598-625：
```go
func (p *Pool) createIdleResources(parentCtx context.Context, targetResources int) error {
	ctx, cancel := context.WithTimeout(parentCtx, time.Minute)
	defer cancel()

	errs := make(chan error, targetResources)

	for range targetResources {
		go func() {
			err := p.p.CreateResource(ctx)
			// Ignore ErrNotAvailable since it means that the pool has become full since we started creating resource.
			if err == puddle.ErrNotAvailable {
				err = nil
			}
			errs <- err
		}()
	}

	var firstError error
	for range targetResources {
		err := <-errs
		if err != nil && firstError == nil {
			cancel()
			firstError = err
		}
	}

	return firstError
}
```

`createIdleResources` 基于 `parentCtx` 派生 1 分钟超时的上下文；创建容量为 `targetResources` 的错误通道，并并发启动相同数量的 goroutine 调用 `p.p.CreateResource(ctx)`。若返回 `puddle.ErrNotAvailable`（表示启动期间池已满）则视为 nil；每个 goroutine 把错误发回通道。主循环收集全部结果，遇到第一个非 nil 错误时调用 `cancel()` 取消其余创建并记住 `firstError`，最后返回该错误。

原文件 `pgxpool/pool.go` L627-720：
```go
// Acquire returns a connection ([Conn]) from the [Pool].
func (p *Pool) Acquire(ctx context.Context) (c *Conn, err error) {
	if p.acquireTracer != nil {
		ctx = p.acquireTracer.TraceAcquireStart(ctx, p, TraceAcquireStartData{})
		defer func() {
			var conn *pgx.Conn
			if c != nil {
				conn = c.Conn()
			}
			p.acquireTracer.TraceAcquireEnd(ctx, p, TraceAcquireEndData{Conn: conn, Err: err})
		}()
	}

	// Try to acquire from the connection pool up to maxConns + 1 times, so that
	// any that fatal errors would empty the pool and still at least try 1 fresh
	// connection.
	for range int(p.maxConns) + 1 {
		res, err := p.p.Acquire(ctx)
		if err != nil {
			return nil, err
		}

		cr := res.Value()

		// Destroy expired connections before doing any further work (such as
		// pinging) on them. This enforces MaxConnLifetime at acquire time so that
		// a connection that expired while idle on a busy pool is not handed out.
		if p.isExpired(res) {
			p.lifetimeDestroyCount.Add(1)
			res.Destroy()
			continue
		}

		shouldPingParams := ShouldPingParams{Conn: cr.conn, IdleDuration: res.IdleDuration()}
		if p.shouldPing(ctx, shouldPingParams) {
			pingErrChan := make(chan error, 1)
			pingCtx, cancelPing := context.WithCancel(context.WithoutCancel(ctx))
			go func() {
				defer cancelPing()
				if deadline, ok := ctx.Deadline(); ok {
					var cancel context.CancelFunc
					pingCtx, cancel = context.WithDeadline(pingCtx, deadline)
					defer cancel()
				}
				if p.pingTimeout > 0 {
					var cancel context.CancelFunc
					pingCtx, cancel = context.WithTimeout(pingCtx, p.pingTimeout)
					defer cancel()
				}
				pingErrChan <- cr.conn.Ping(pingCtx)
			}()

			select {
			case err := <-pingErrChan:
				if err != nil {
					res.Destroy()
					continue
				}
			case <-ctx.Done():
				go func() {
					// Let a healthy ping finish, but do not retain an abandoned
					// resource forever when neither context has a deadline.
					timer := time.AfterFunc(time.Minute, cancelPing)
					defer timer.Stop()
					if err := <-pingErrChan; err != nil {
						res.Destroy()
					} else {
						res.Release()
					}
				}()
				return nil, ctx.Err()
			}
		}

		if p.prepareConn != nil {
			ok, err := p.prepareConn(ctx, cr.conn)
			if !ok {
				res.Destroy()
			}
			if err != nil {
				if ok {
					res.Release()
				}
				return nil, err
			}
			if !ok {
				continue
			}
		}

		return cr.getConn(p, res), nil
	}
	return nil, errors.New("pgxpool: too many failed attempts acquiring connection; likely bug in PrepareConn, BeforeAcquire, or ShouldPing hook")
}
```

`Acquire` 可选调用获取追踪器。主体循环 `for range int(p.maxConns) + 1`，即最多尝试 `maxConns + 1` 次，注释说明即使池被致命错误清空也至少再尝试一次新建连接。每次从 puddle 取资源：若已过期，先递增 `lifetimeDestroyCount`、销毁并继续（确保空闲期间过期的连接不会在忙碌池中被发出去）。随后由 `shouldPing` 判断是否 Ping；需要时创建带缓冲的 `pingErrChan`，用 `context.WithCancel(context.WithoutCancel(ctx))` 构造脱离取消但保留值的 `pingCtx`，goroutine 内若原 ctx 有 deadline 就附加 deadline，若 `pingTimeout > 0` 再附加超时，然后调用 `cr.conn.Ping(pingCtx)`。select 等 ping 结果：错误则销毁资源并继续；若 `ctx.Done()` 先发生，则另起 goroutine 等待 ping 完成——设置 1 分钟定时器到点调用 `cancelPing`，ping 出错就销毁资源、成功则 `Release`——并立即返回 `ctx.Err()`。Ping 通过后若配置了 `prepareConn` 钩子则调用：`!ok` 销毁；有错误时若 `ok` 为真先 Release 再返回错误；`!ok` 且无错误则继续下一轮。全部通过返回 `cr.getConn(p, res)`；循环耗尽返回提示 `PrepareConn`、`BeforeAcquire` 或 `ShouldPing` 钩子可能有 bug 的错误。

## 五、连接池 Ping 边界测试文本

### 19. PingTimeout 触发销毁并重建连接

原文件 `pgxpool/pool_test.go` L1542-1587：
```go
func TestPoolAcquirePingTimeout(t *testing.T) {
	t.Parallel()

	ctx, cancel := context.WithTimeout(context.Background(), 120*time.Second)
	defer cancel()

	config, err := pgxpool.ParseConfig(os.Getenv("PGX_TEST_DATABASE"))
	require.NoError(t, err)

	config.PingTimeout = 200 * time.Millisecond
	config.ConnConfig.DialFunc = newDelayProxyDialFunc(500 * time.Millisecond)

	var originalConn *pgx.Conn
	// Only ping the original connection to force creation of a new connection
	config.ShouldPing = func(_ context.Context, params pgxpool.ShouldPingParams) bool {
		return originalConn != nil && params.Conn == originalConn
	}

	// Limit to a single connection to ensure the same connection is reused
	config.MinConns = 1
	config.MaxConns = 1

	pool, err := pgxpool.NewWithConfig(ctx, config)
	require.NoError(t, err)
	defer pool.Close()

	c, err := pool.Acquire(ctx)
	require.NoError(t, err)
	require.EqualValues(t, 1, pool.Stat().TotalConns())
	originalConn = c.Conn()

	c.Release()
	require.EqualValues(t, 1, pool.Stat().TotalConns())

	c, err = pool.Acquire(ctx)
	require.NoError(t, err)
	require.EqualValues(t, 1, pool.Stat().TotalConns())
	newConn := c.Conn()

	c.Release()

	require.EqualValues(t, 1, pool.Stat().TotalConns())
	assert.Nil(t, ctx.Err())
	assert.NotSame(t, originalConn, newConn,
		"Expected new connection due to ping timeout, but got same connection")
}
```

`TestPoolAcquirePingTimeout` 用 120 秒上下文创建池，设置 `PingTimeout = 200ms`，并用 `newDelayProxyDialFunc(500ms)` 延迟拨号；`ShouldPing` 只对记录的 `originalConn` 返回 true；`MinConns = 1`、`MaxConns = 1` 强制复用同一连接槽位。第一次 `Acquire` 拿到 `originalConn` 并释放后，第二次 `Acquire` 会触发对该连接的 Ping，测试期望因 200 毫秒超时而销毁原连接并返回一个新连接对象 `newConn`，同时池中连接数保持 1 且调用方 ctx 未超时。该测试需要外部数据库配置（从 `PGX_TEST_DATABASE` 读取），专题未运行。

### 20. 卡住的 Ping 在调用方取消后最多保留一分钟

原文件 `pgxpool/pool_test.go` L1628-1711：
```go
func TestPoolAcquireCanceledDuringStalledPing(t *testing.T) {
	for _, pingTimeout := range []time.Duration{0, 10 * time.Second} {
		t.Run(pingTimeout.String(), func(t *testing.T) {
			synctest.Test(t, func(t *testing.T) {
				client, server := net.Pipe()
				defer client.Close()
				defer server.Close()
				pingStarted := make(chan struct{})
				serverDone := make(chan error, 1)
				go func() {
					defer server.Close()
					backend := pgproto3.NewBackend(server, server)
					script := pgmock.Script{Steps: append(pgmock.AcceptUnauthenticatedConnRequestSteps(),
						pgmock.ExpectAnyMessage(&pgproto3.Query{}))}
					if err := script.Run(backend); err != nil {
						serverDone <- err
						close(pingStarted)
						return
					}
					close(pingStarted)
					// Never answer the ping. Only connection cleanup can finish this.
					serverDone <- pgmock.WaitForClose().Step(backend)
				}()

				config, err := pgxpool.ParseConfig("host=127.0.0.1 sslmode=disable")
				require.NoError(t, err)
				config.MaxConns = 1
				config.HealthCheckPeriod = time.Hour
				config.PingTimeout = pingTimeout
				config.ShouldPing = func(context.Context, pgxpool.ShouldPingParams) bool { return true }
				var dialed bool
				config.ConnConfig.DialFunc = func(context.Context, string, string) (net.Conn, error) {
					if dialed {
						return nil, errors.New("no additional connections")
					}
					dialed = true
					return client, nil
				}
				pool, err := pgxpool.NewWithConfig(context.Background(), config)
				require.NoError(t, err)
				defer func() {
					client.Close()
					server.Close()
					pool.Close()
				}()

				ctx, cancel := context.WithCancel(context.Background())
				defer cancel()
				acquireDone := make(chan error, 1)
				go func() {
					c, err := pool.Acquire(ctx)
					if c != nil {
						c.Release()
					}
					acquireDone <- err
				}()
				<-pingStarted
				cancel()
				require.ErrorIs(t, <-acquireDone, context.Canceled)
				synctest.Wait()
				require.EqualValues(t, 1, pool.Stat().AcquiredConns())

				closeDone := make(chan struct{})
				go func() { pool.Close(); close(closeDone) }()
				timeout := time.Minute
				if pingTimeout > 0 {
					timeout = pingTimeout
				}
				time.Sleep(timeout - time.Second)
				synctest.Wait()
				require.EqualValues(t, 1, pool.Stat().AcquiredConns())
				time.Sleep(time.Second)
				synctest.Wait()
				require.Zero(t, pool.Stat().TotalConns())
				select {
				case <-closeDone:
				default:
					t.Fatal("Close is still waiting for the abandoned ping")
				}
				require.NoError(t, <-serverDone)
			})
		})
	}
}
```

`TestPoolAcquireCanceledDuringStalledPing` 分别对 `PingTimeout` 为 0 与 10 秒运行 `synctest.Test`：用 `net.Pipe` 和 `pgmock` 构造假服务端，接受未认证连接后只期待一个 Query 消息但永不回应（也不返回 pong）；配置 `MaxConns = 1`、`HealthCheckPeriod = time.Hour`、`ShouldPing` 恒为 true，首次拨号返回客户端管道、之后拒绝额外连接。Acquire 在 goroutine 中执行，等待假服务端收到 ping 后调用 `cancel()`，断言 Acquire 返回 `context.Canceled`；`synctest.Wait()` 后断言 `AcquiredConns()` 仍为 1（被取消的 ping 尚未结束，连接仍被占用）。随后在 goroutine 中调用 `pool.Close()`；若 `pingTimeout` 为 0 则等待 1 分钟减 1 秒，否则等待 `pingTimeout` 减 1 秒，此时连接仍被占用；再等待 1 秒后 `TotalConns()` 变为 0、`Close` 完成且假服务端收到关闭。这段测试文本验证了 `Acquire` 中取消后的 1 分钟宽限截止逻辑。
