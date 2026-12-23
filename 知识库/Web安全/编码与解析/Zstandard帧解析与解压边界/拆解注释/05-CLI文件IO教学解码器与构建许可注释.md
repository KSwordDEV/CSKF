# 拆解注释 05：CLI、文件 IO、教学解码器与构建许可

本篇围绕 Zstandard 标签 `v1.6.0`（annotated tag 对象 `f51e6be603b4a801bff221f18929e93bd8d0eff5`，解引用提交 `916e8e70b33317d469a41ee837e47317807815c8`，提交日期 2026-11-23）的命令行入口 `programs/zstdcli.c`、文件与流处理 `programs/fileio.c`、平台工具 `programs/util.c`、包装脚本 `programs/zstdgrep`、教学解码器目录 `doc/educational_decoder/`，以及仓库根部的说明、许可与构建声明文件，节选 28 处上游原文并逐段说明。所有路径相对归档目录 `上游原文/zstd-v1.6.0/`，代码块由构建脚本按 1-based 闭区间逐行抽取，未改动任何字符；归档文件为 LF 换行，无 CR，其中 `COPYING` 无末尾换行属原始字节，本篇只节选其前 22 行不涉及文件尾。全部内容为静态阅读，未安装、未编译、未启动或执行 Zstandard、zstd、CMake、Make 或任何依赖，未运行任何 CLI、脚本、教学解码器、压缩、解压或测试，结论未执行、未实测。

## 一、CLI 入口与参数约束

### 1. 压缩级别上限、`--ultra` 与 `--long=31` 提示

原文件 `programs/zstdcli.c` L1563-1575：
```c
#ifndef ZSTD_NOCOMPRESS
    /* check compression level limits */
    {   int const maxCLevel = ultra ? ZSTD_maxCLevel() : ZSTDCLI_CLEVEL_MAX;
        if (cLevel > maxCLevel) {
            DISPLAYLEVEL(2, "Warning : compression level higher than max, reduced to %i. ", maxCLevel);
            DISPLAYLEVEL(2, "Specify --ultra to raise the limit to 22 and use "
                            "--long=31 for maximum compression. Note that this "
                            "requires high amounts of memory, and the resulting data "
                            "might be rejected by third-party decoders and is "
                            "therefore only recommended for archival purposes. \n");            
            cLevel = maxCLevel;
    }   }
#endif
```

`ZSTD_NOCOMPRESS` 条件编译块内，CLI 把压缩级别上限设为 `ZSTDCLI_CLEVEL_MAX`，只有显式 `--ultra` 才放宽到 `ZSTD_maxCLevel()`；超限时把级别夹到上限并打印警告。警告文本明确提示可用 `--ultra` 把上限提到 22、用 `--long=31` 取最大压缩，同时提醒高内存占用与第三方解码器可能拒收，只建议归档场景使用。这里把“实现允许的极限参数”和“默认安全上限”分开，是评估命令行滥用与兼容性风险的第一层线索。

### 2. `-D` 与 `--patch-from` 互斥及多文件限制

原文件 `programs/zstdcli.c` L1584-1592：
```c
    if (dictFileName != NULL && patchFromDictFileName != NULL) {
        DISPLAYLEVEL(1, "error : can't use -D and --patch-from=# at the same time \n");
        CLEAN_RETURN(1);
    }

    if (patchFromDictFileName != NULL && filenames->tableSize > 1) {
        DISPLAYLEVEL(1, "error : can't use --patch-from=# on multiple files \n");
        CLEAN_RETURN(1);
    }
```

CLI 拒绝同时给出 `-D`（字典文件）与 `--patch-from`（差分补丁源），因二者都会占用后缀路径参数并最终写入同一个 `dictFileName` 槽位；同时 `--patch-from` 只允许单个输入文件，否则直接报错返回。两条检查都在真正打开任何文件之前完成，属于参数层面的前置约束。它们解释了后文 `FIO_createDResources()` 中 `patchFromMode` 分支的前置条件：进入该分支时字典文件名已确定且只针对单文件。

### 3. `memLimit` 默认值、窗口日志与解压内存上限

原文件 `programs/zstdcli.c` L1617-1625：
```c
    if (memLimit == 0) {
        if (compressionParams.windowLog == 0) {
            memLimit = (U32)1 << g_defaultMaxWindowLog;
        } else {
            memLimit = (U32)1 << (compressionParams.windowLog & 31);
    }   }
    if (patchFromDictFileName != NULL)
        dictFileName = patchFromDictFileName;
    FIO_setMemLimit(prefs, memLimit);
```

当用户没有显式设置内存上限时，CLI 按压缩参数里的 `windowLog` 推算：若未指定窗口日志就用 `g_defaultMaxWindowLog`，否则取 `1 << windowLog`（按 31 掩码防止位移溢出），随后把这个值作为 `FIO_setMemLimit()` 传给文件层，同时把 `--patch-from` 的文件名填入 `dictFileName`。这条路径决定了后面 `ZSTD_DCtx_setMaxWindowSize()` 收到的上限，也说明默认解压内存预算并非固定常量，而是随压缩侧窗口设置变化。

### 4. 解压/测试分支与 `ZSTD_NODECOMPRESS` 回退

原文件 `programs/zstdcli.c` L1683-1693：
```c
    } else {  /* decompression or test */
#ifndef ZSTD_NODECOMPRESS
        if (filenames->tableSize == 1 && outFileName) {
            operationResult = FIO_decompressFilename(fCtx, prefs, outFileName, filenames->fileNames[0], dictFileName);
        } else {
            operationResult = FIO_decompressMultipleFilenames(fCtx, prefs, filenames->fileNames, outMirroredDirName, outDirName, outFileName, dictFileName);
        }
#else
        DISPLAYLEVEL(1, "Decompression not supported \n");
#endif
    }
```

压缩分支之外统一进入“解压或测试”：单输入且指定输出名为 `FIO_decompressFilename()`，否则走 `FIO_decompressMultipleFilenames()` 并传入输出目录镜像参数；若编译时定义了 `ZSTD_NODECOMPRESS`，则只打印不支持并保留错误结果。这段代码把单文件与多文件两条解压路径分开，两者都会调用前述 `FIO_createDResources()` 建立解压上下文、窗口上限与字典绑定，是分析命令行解压行为的总入口。

## 二、文件 IO 路径与安全检查

### 5. `FIO_removeFile()` 的常规文件与身份复核

原文件 `programs/fileio.c` L802-825：
```c
static int FIO_removeFile(int dir, const char* path, const stat_t* expected)
{
    stat_t statbuf;
    if (!UTIL_statInDir(dir, path, &statbuf)) {
        DISPLAYLEVEL(2, "zstd: Failed to stat %s while trying to remove it\n", path);
        return 0;
    }
    if (!UTIL_isRegularFileStat(&statbuf)) {
        DISPLAYLEVEL(2, "zstd: Refusing to remove non-regular file %s\n", path);
        return 0;
    }
    if (expected != NULL && !UTIL_isSameFileStat(path, path, expected, &statbuf)) {
        DISPLAYLEVEL(1, "zstd: %s changed while processing -- ignored for removal\n", path);
        return 0;
    }
#if defined(_WIN32)
    /* windows doesn't allow remove read-only files,
     * so try to make it writable first */
    if (!(statbuf.st_mode & _S_IWRITE)) {
        UTIL_chmod(path, &statbuf, _S_IWRITE);
    }
#endif
    return UTIL_removeInDir(dir, path);
}
```

删除辅助函数先用 `UTIL_statInDir()` 取目标状态，非普通文件直接拒绝；若调用方传入期望状态 `expected`，还要用 `UTIL_isSameFileStat()` 复核路径上仍是同一个文件，否则放弃删除并提示“处理期间已变化”。Windows 分支在删除前尝试补写权限，因为系统不允许直接删除只读文件。它体现了 v1.6.0 在 CLI 文件操作中普遍加入的“打开前 stat、删除前再比对身份”的防替换思路。

### 6. `FIO_openSrcFile()` 的输入类型白名单与打开后复核

原文件 `programs/fileio.c` L832-888：
```c
static FILE* FIO_openSrcFile(const FIO_prefs_t* const prefs, int dir,
                             const char* srcFileName, stat_t* statbuf)
{
    int allowBlockDevices = prefs != NULL ? prefs->allowBlockDevices : 0;
    assert(srcFileName != NULL);
    assert(statbuf != NULL);

    if (!strcmp(srcFileName, stdinmark)) {
        DISPLAYLEVEL(4,"Using stdin for input \n");
        SET_BINARY_MODE(stdin);
        return stdin;
    }

    if (!UTIL_statInDir(dir, srcFileName, statbuf)) {
        DISPLAYLEVEL(1, "zstd: can't stat %s : %s -- ignored \n",
                        srcFileName, strerror(errno));
        return NULL;
    }

    /* Accept regular files, FIFOs, and process substitution file descriptors */
    if (!UTIL_isRegularFileStat(statbuf)
     && !UTIL_isFIFOStat(statbuf)
     && !UTIL_isFileDescriptorPipe(srcFileName)  /* Process substitution support */
     && !(allowBlockDevices && UTIL_isBlockDevStat(statbuf))
    ) {
        DISPLAYLEVEL(1, "zstd: %s is not a regular file -- ignored \n",
                        srcFileName);
        return NULL;
    }

    {   FILE* const f = UTIL_fopenReadInDir(dir, srcFileName);
        if (f == NULL) {
            DISPLAYLEVEL(1, "zstd: %s: %s \n", srcFileName, strerror(errno));
            return NULL;
        }
        {   stat_t openedStat;
            int const fd = fileno(f);
            if (fd < 0 || !UTIL_fstat(fd, srcFileName, &openedStat)) {
                DISPLAYLEVEL(1, "zstd: can't stat open file %s : %s -- ignored \n",
                                srcFileName, strerror(errno));
                fclose(f);
                return NULL;
            }
            /* The pathname may have been replaced since UTIL_stat(). Never read
             * a different file or copy the old file's permissions to its output. */
            if (!UTIL_isSameFileStat(srcFileName, srcFileName, statbuf, &openedStat)) {
                DISPLAYLEVEL(1, "zstd: %s changed while opening -- ignored\n", srcFileName);
                fclose(f);
                return NULL;
            }
            /* Use the opened file's metadata even when its identity is unchanged.
             * In particular, its permissions may have changed before fopen(). */
            *statbuf = openedStat;
        }
        return f;
    }
}
```

输入源支持标准输入、普通文件、FIFO、进程替换产生的文件描述符，以及仅当 `--allow-block-devices` 类偏好开启时的块设备，其余类型报错忽略。以 `UTIL_fopenReadInDir()` 打开后，函数对同一个 `fd` 再做 `fstat`，并用 `UTIL_isSameFileStat()` 确认打开的文件与先前 `stat` 到的路径身份一致，注释说明这是为了防止路径在两次调用之间被替换成另一个文件，或用旧文件的权限去设置输出；通过后以打开时的元数据覆盖 `statbuf`，以反映 `fopen()` 之前可能发生的权限变化。

### 7. `FIO_openDstFile()` 防覆盖输入、悬空符号链接与覆盖确认

原文件 `programs/fileio.c` L896-964：
```c
static FILE*
FIO_openDstFile(FIO_ctx_t* fCtx, FIO_prefs_t* const prefs, int dir,
                const char* srcFileName, const stat_t* srcFileStat,
                const char* dstFileName,
                const int mode)
{
    stat_t dstStat;
    int dstExists;
    if (prefs->testMode) return NULL;  /* do not open file in test mode */

    assert(dstFileName != NULL);
    if (!strcmp (dstFileName, stdoutmark)) {
        DISPLAYLEVEL(4,"Using stdout for output \n");
        SET_BINARY_MODE(stdout);
        if (prefs->sparseFileSupport == 1) {
            prefs->sparseFileSupport = 0;
            DISPLAYLEVEL(4, "Sparse File Support is automatically disabled on stdout ; try --sparse \n");
        }
        return stdout;
    }

    dstExists = UTIL_statInDir(dir, dstFileName, &dstStat);
    /* Compare the opened source with the destination we will actually modify.
     * Resolving either full pathname again could reach a replacement parent. */
    assert(srcFileStat == NULL || srcFileName != NULL);
#if defined(_WIN32)
    /* Windows stat_t has no usable file identity. Preserve the native handle
     * comparison, including when the C runtime cannot stat the destination. */
    if (srcFileStat != NULL && UTIL_isSameFile(srcFileName, dstFileName)) {
#else
    if (dstExists && srcFileStat != NULL
     && UTIL_isSameFileStat(srcFileName, dstFileName, srcFileStat, &dstStat)) {
#endif
        DISPLAYLEVEL(1, "zstd: Refusing to open an output file which will overwrite the input file \n");
        return NULL;
    }

    /* A dangling symbolic link counts as an existing file :
     * writing through it would create its target. */
    if ( (dstExists && UTIL_isRegularFileStat(&dstStat))
      || (!dstExists && UTIL_isLinkInDir(dir, dstFileName)) ) {
        /* Check if destination file already exists */
#if !defined(_WIN32)
        /* this test does not work on Windows :
         * `NUL` and `nul` are detected as regular files */
        if (!strcmp(dstFileName, nulmark)) {
            EXM_THROW(40, "%s is unexpectedly categorized as a regular file",
                        dstFileName);
        }
#endif
        if (!prefs->overwrite) {
            if (g_display_prefs.displayLevel <= 1) {
                /* No interaction possible */
                DISPLAYLEVEL(1, "zstd: %s already exists; not overwritten  \n",
                        dstFileName);
                return NULL;
            }
            DISPLAY("zstd: %s already exists; ", dstFileName);
            if (UTIL_requireUserConfirmation("overwrite (y/n) ? ", "Not overwritten  \n", "yY", fCtx->hasStdinInput))
                return NULL;
        }
        /* need to unlink */
        if (dstExists) {
            /* still exists only if remove() failed */
            dstExists = FIO_removeFile(dir, dstFileName, NULL) != 0;
        } else {
            (void)UTIL_removeInDir(dir, dstFileName);  /* dangling link */
        }
    }
```

测试模式直接返回空指针不创建文件；标准输出会关闭稀疏文件支持。对磁盘目标，函数比较“已打开源”与“实际要改写的目标”是否为同一文件：Windows 用原生句柄比较（注释说明其 `stat_t` 没有可用文件身份），POSIX 用 `stat` 身份比较，命中则拒绝打开以免源文件被覆盖。悬空符号链接即使 `stat` 不存在也按“已存在”处理，以免写入时经链接创建其目标；已存在且为普通文件时，除非 `--force` 覆盖，否则按显示级别直接拒绝或请求交互确认；随后需要 unlink 时区分普通文件（调用 `FIO_removeFile()` 复核）与悬空链接（直接 `UTIL_removeInDir()`）。

### 8. `O_EXCL` 创建、特殊文件复核与 1 MB `setvbuf`

原文件 `programs/fileio.c` L966-1035：
```c
    {
        int isDstRegFile;
#if defined(_WIN32)
        /* Windows requires opening the file as a "binary" file to avoid
         * mangling. This macro doesn't exist on unix. */
        const int openflags = O_WRONLY|O_CREAT|O_TRUNC|O_BINARY;
        const int fd = UTIL_openInDir(dir, dstFileName, openflags, (mode_t)mode);
        FILE* f = NULL;
        if (fd != -1) {
            f = _fdopen(fd, "wb");
        }
#else
        /* A new file is created with O_EXCL, which fails on any symbolic link,
         * even a dangling one : output never goes to the target of a link.
         * An existing file is either a regular file which could not be removed,
         * or not a regular file (/dev/null, pipe) : it is opened as it is. */
        int const dstIsSpecial = dstExists && !UTIL_isRegularFileStat(&dstStat);
        const int openflags = !dstExists ? O_WRONLY|O_CREAT|O_EXCL
                            : dstIsSpecial ? O_WRONLY
                            : O_WRONLY|O_TRUNC;
        int fd = UTIL_openInDir(dir, dstFileName, openflags, (mode_t)mode);
        FILE* f = NULL;
        if (fd != -1 && dstIsSpecial && UTIL_isFdRegularFile(fd)) {
            /* replaced by a regular file since it was checked : don't write into it */
            close(fd);
            fd = -1;
            errno = EEXIST;
        }
        if (fd != -1) {
            f = fdopen(fd, "wb");
        }
#endif

        /* Check regular file after opening with O_CREAT */
        isDstRegFile = UTIL_isFdRegularFile(fd);
        if (prefs->sparseFileSupport == 1) {
            prefs->sparseFileSupport = ZSTD_SPARSE_DEFAULT;
            if (!isDstRegFile) {
                prefs->sparseFileSupport = 0;
                DISPLAYLEVEL(4, "Sparse File Support is disabled when output is not a file \n");
            }
        }

        if (f == NULL) {
            if (UTIL_isFileDescriptorPipe(dstFileName)) {
                DISPLAYLEVEL(1, "zstd: error: no output specified (use -o or -c). \n");
            } else {
                DISPLAYLEVEL(1, "zstd: %s: %s\n", dstFileName, strerror(errno));
            }
        } else {
            /* An increased buffer size can provide a significant performance
             * boost on some platforms. Note that providing a NULL buf with a
             * size that's not 0 is not defined in ANSI C, but is defined in an
             * extension. There are three possibilities here:
             * 1. Libc supports the extended version and everything is good.
             * 2. Libc ignores the size when buf is NULL, in which case
             *    everything will continue as if we didn't call `setvbuf()`.
             * 3. We fail the call and execution continues but a warning
             *    message might be shown.
             * In all cases due execution continues. For now, I believe that
             * this is a more cost-effective solution than managing the buffers
             * allocations ourselves (will require an API change).
             */
            if (setvbuf(f, NULL, _IOFBF, 1 MB)) {
                DISPLAYLEVEL(2, "Warning: setvbuf failed for %s\n", dstFileName);
            }
        }
        return f;
    }
}
```

POSIX 分支对不存在的目标使用 `O_WRONLY|O_CREAT|O_EXCL`，注释说明这样遇到任何符号链接（含悬空链接）都会失败，输出永远不会落到链接目标；已存在目标区分为“删不掉普通文件”或 `/dev/null`、管道等特殊文件，前者截断打开，后者以 `O_WRONLY` 打开并用 `UTIL_isFdRegularFile()` 复核：若检查之后被替换成普通文件则关闭并报 `EEXIST`，避免向普通文件写入。打开后再判一次是否为普通文件以决定稀疏支持是否可用，随后对 `FILE*` 尝试 1 MB 的 `setvbuf()`，失败只告警继续，注释列出了三种 libc 行为差异。

### 9. 压缩初始化：`pledgedSrcSize`、窗口日志与内存提示

原文件 `programs/fileio.c` L1873-1897：
```c
    /* init */
    if (fileSize != UTIL_FILESIZE_UNKNOWN) {
        pledgedSrcSize = fileSize;
        CHECK(ZSTD_CCtx_setPledgedSrcSize(ress->cctx, fileSize));
    } else if (prefs->streamSrcSize > 0) {
      /* unknown source size; use the declared stream size */
      pledgedSrcSize = prefs->streamSrcSize;
      CHECK( ZSTD_CCtx_setPledgedSrcSize(ress->cctx, prefs->streamSrcSize) );
    }

    {   int windowLog;
        UTIL_HumanReadableSize_t windowSize;
        CHECK(ZSTD_CCtx_getParameter(ress->cctx, ZSTD_c_windowLog, &windowLog));
        if (windowLog == 0) {
            if (prefs->ldmFlag) {
                /* If long mode is set without a window size libzstd will set this size internally */
                windowLog = ZSTD_WINDOWLOG_LIMIT_DEFAULT;
            } else {
                const ZSTD_compressionParameters cParams = ZSTD_getCParams(compressionLevel, fileSize, 0);
                windowLog = (int)cParams.windowLog;
            }
        }
        windowSize = UTIL_makeHumanReadableSize(MAX(1ULL, MIN(1ULL << windowLog, pledgedSrcSize)));
        DISPLAYLEVEL(4, "Decompression will require %.*f%s of memory\n", windowSize.precision, windowSize.value, windowSize.suffix);
    }
```

文件大小已知时把它作为承诺源大小写入 `ZSTD_CCtx_setPledgedSrcSize()`，未知但用户指定了 `streamSrcSize` 时用后者；随后读取上下文窗口日志，`--long` 模式下未显式设置时取 `ZSTD_WINDOWLOG_LIMIT_DEFAULT`（27），否则用 `ZSTD_getCParams()` 按压缩级别与文件大小求默认窗口。最后把窗口大小与承诺大小取小并换算为可读形式，打印“解压将需要多少内存”。这段直接把压缩侧参数与解压侧内存需求联系起来，也说明流式压缩时帧头内容大小取决于承诺与实际输入的一致性检查。

### 10. 压缩主循环：`ZSTD_compressStream2()` 与 flush 统计

原文件 `programs/fileio.c` L1899-1932：
```c
    /* Main compression loop */
    do {
        size_t stillToFlush;
        /* Fill input Buffer */
        size_t const inSize = FIO_SyncCompressIO_fillBuffer(syncIO, ZSTD_CStreamInSize());
        ZSTD_inBuffer inBuff = setInBuffer( syncIO->srcBuffer, syncIO->srcBufferLoaded, 0 );
        DISPLAYLEVEL(6, "fread %u bytes from source \n", (unsigned)inSize);
        *readsize += inSize;

        if ((syncIO->srcBufferLoaded == 0) || (*readsize == fileSize))
            directive = ZSTD_e_end;

        stillToFlush = 1;
        while ((inBuff.pos != inBuff.size)   /* input buffer must be entirely ingested */
            || (directive == ZSTD_e_end && stillToFlush != 0) ) {

            size_t const oldIPos = inBuff.pos;
            ZSTD_outBuffer outBuff = setOutBuffer( syncIO->outBuffer, syncIO->outCapacity, 0 );
            size_t const toFlushNow = ZSTD_toFlushNow(ress->cctx);
            CHECK_V(stillToFlush, ZSTD_compressStream2(ress->cctx, &outBuff, &inBuff, directive));
            FIO_SyncCompressIO_consumeBytes(syncIO, inBuff.pos - oldIPos);

            /* count stats */
            inputPresented++;
            if (oldIPos == inBuff.pos) inputBlocked++;  /* input buffer is full and can't take any more : input speed is faster than consumption rate */
            if (!toFlushNow) flushWaiting = 1;

            /* Write compressed stream */
            DISPLAYLEVEL(6, "ZSTD_compress_generic(end:%u) => input pos(%u)<=(%u)size ; output generated %u bytes \n",
                         (unsigned)directive, (unsigned)inBuff.pos, (unsigned)inBuff.size, (unsigned)outBuff.pos);
            if (outBuff.pos) {
                FIO_SyncCompressIO_commitOut(syncIO, syncIO->outBuffer, outBuff.pos);
                compressedfilesize += outBuff.pos;
            }
```

主循环每次从输入流填充缓冲，记入 `readsize`；当缓冲为空或已读字节数等于文件大小时切到 `ZSTD_e_end` 指令。内部循环要求输入缓冲全部被吃掉，且在结束指令下持续调用直到没有待刷数据，每轮记录旧位置、`ZSTD_toFlushNow()`、调用 `ZSTD_compressStream2()` 并使用 `inBuff.pos` 的增量向同步 IO 层提交消费；同时统计“提交次数”“输入被阻塞次数”（旧位置未前进）与“是否有 flush 待处理”，输出位置大于零时提交输出并累加压缩后大小。它展示了流式 API 的调用契约：输入必须完全消费，`e_end` 必须反复调用到返回 0。

### 11. 压缩收尾的“不完整读取”检查

原文件 `programs/fileio.c` L2068-2075：
```c
    if (fileSize != UTIL_FILESIZE_UNKNOWN && *readsize != fileSize) {
        EXM_THROW(27, "Read error : Incomplete read : %llu / %llu B",
                (unsigned long long)*readsize, (unsigned long long)fileSize);
    }

    FIO_SyncCompressIO_finish(syncIO);

    return compressedfilesize;
```

压缩结束前若已知文件大小，且累计读取字节数与文件大小不一致，就用错误码 27 抛出“Read error : Incomplete read”，不把残缺数据当成功结果；之后才调用 `FIO_SyncCompressIO_finish()` 完成同步 IO 收尾并返回压缩后大小。这说明文件大小在这里承担了完整性预期：压缩帧头里承诺的大小与实际读到的字节数必须一致，否则 CLI 以失败退出。该检查与 `ZSTD_CCtx_setPledgedSrcSize()` 在库层的帧末校验互为两层。

### 12. `FIO_createDResources()`：窗口上限、校验和策略与字典/前缀绑定

原文件 `programs/fileio.c` L2717-2758：
```c
static dRess_t FIO_createDResources(FIO_prefs_t* const prefs, const char* dictFileName)
{
    int useMMap = prefs->mmapDict == ZSTD_ps_enable;
    int forceNoUseMMap = prefs->mmapDict == ZSTD_ps_disable;
    stat_t statbuf;
    dRess_t ress;
    memset(&statbuf, 0, sizeof(statbuf));
    memset(&ress, 0, sizeof(ress));

    FIO_getDictFileStat(dictFileName, &statbuf);

    if (prefs->patchFromMode){
        U64 const dictSize = UTIL_getFileSizeStat(&statbuf);
        useMMap |= dictSize > prefs->memLimit;
        FIO_adjustMemLimitForPatchFromMode(prefs, dictSize, 0 /* just use the dict size */);
    }

    /* Allocation */
    ress.dctx = ZSTD_createDStream();
    if (ress.dctx==NULL)
        EXM_THROW(60, "Error: %s : can't create ZSTD_DStream", strerror(errno));
    CHECK( ZSTD_DCtx_setMaxWindowSize(ress.dctx, prefs->memLimit) );
    CHECK( ZSTD_DCtx_setParameter(ress.dctx, ZSTD_d_forceIgnoreChecksum, !prefs->checksumFlag));

    /* dictionary */
    {
        FIO_dictBufferType_t dictBufferType = (useMMap && !forceNoUseMMap) ? FIO_mmapDict : FIO_mallocDict;
        FIO_initDict(&ress.dict, dictFileName, prefs, &statbuf, dictBufferType);

        CHECK(ZSTD_DCtx_reset(ress.dctx, ZSTD_reset_session_only) );

        if (prefs->patchFromMode){
            CHECK(ZSTD_DCtx_refPrefix(ress.dctx, ress.dict.dictBuffer, ress.dict.dictBufferSize));
        } else {
            CHECK(ZSTD_DCtx_loadDictionary_byReference(ress.dctx, ress.dict.dictBuffer, ress.dict.dictBufferSize));
        }
    }

    ress.writeCtx = AIO_WritePool_create(prefs, ZSTD_DStreamOutSize());
    ress.readCtx = AIO_ReadPool_create(prefs, ZSTD_DStreamInSize());
    return ress;
}
```

解压资源创建时先按偏好与 `--patch-from` 文件大小决定字典用 mmap 还是内存拷贝，并在 patch-from 模式下调整内存上限；创建 `ZSTD_DStream` 后调用 `ZSTD_DCtx_setMaxWindowSize()` 把窗口硬上限设成 `prefs->memLimit`，再用 `ZSTD_d_forceIgnoreChecksum` 反映 `--no-check` 选项。字典阶段重置会话后，patch-from 模式走 `ZSTD_DCtx_refPrefix()` 把整个补丁源当作前缀，否则用 `ZSTD_DCtx_loadDictionary_byReference()` 按引用加载字典（此时区分格式化字典头与内容）。最后创建固定大小的读写池。该函数集中体现了 CLI 如何把用户选项映射为库层安全边界。

### 13. `FIO_zstdErrorHelp()`：窗口过大时的 `--long/--memory` 指引

原文件 `programs/fileio.c` L2792-2823：
```c
/* FIO_zstdErrorHelp() :
 * detailed error message when requested window size is too large */
static void
FIO_zstdErrorHelp(const FIO_prefs_t* const prefs,
                  const dRess_t* ress,
                  size_t err,
                  const char* srcFileName)
{
    ZSTD_FrameHeader header;

    /* Help message only for one specific error */
    if (ZSTD_getErrorCode(err) != ZSTD_error_frameParameter_windowTooLarge)
        return;

    /* Try to decode the frame header */
    err = ZSTD_getFrameHeader(&header, ress->readCtx->srcBuffer, ress->readCtx->srcBufferLoaded);
    if (err == 0) {
        unsigned long long const windowSize = header.windowSize;
        unsigned const windowLog = FIO_highbit64(windowSize) + ((windowSize & (windowSize - 1)) != 0);
        assert(prefs->memLimit > 0);
        DISPLAYLEVEL(1, "%s : Window size larger than maximum : %llu > %u \n",
                        srcFileName, windowSize, prefs->memLimit);
        if (windowLog <= ZSTD_WINDOWLOG_MAX) {
            unsigned const windowMB = (unsigned)((windowSize >> 20) + ((windowSize & ((1 MB) - 1)) != 0));
            assert(windowSize < (U64)(1ULL << 52));   /* ensure now overflow for windowMB */
            DISPLAYLEVEL(1, "%s : Use --long=%u or --memory=%uMB \n",
                            srcFileName, windowLog, windowMB);
            return;
    }   }
    DISPLAYLEVEL(1, "%s : Window log larger than ZSTD_WINDOWLOG_MAX=%u; not supported \n",
                    srcFileName, ZSTD_WINDOWLOG_MAX);
}
```

仅当错误码为 `ZSTD_error_frameParameter_windowTooLarge` 时才尝试解析帧头；若首部足以解出窗口大小，就打印实际窗口与 `memLimit` 的对比，并在窗口日志不超过 `ZSTD_WINDOWLOG_MAX` 时按 MB 上取整提示 `--long=<windowLog>` 或 `--memory=<MB>MB`。否则提示窗口日志超出库支持上限不受理。这段帮助文本反向印证了：默认 `memLimit` 会把合法但窗口偏大的第三方帧拒之门外，解码器与生产端必须就窗口预算达成一致，否则表现为“帧损坏”之外的另一类拒绝。

### 14. `UTIL_fstat()`、`UTIL_isFdRegularFile()` 与 `UTIL_chmod()` 的封装

原文件 `programs/util.c` L191-256：
```c
int UTIL_fstat(const int fd, const char* filename, stat_t* statbuf)
{
    int ret;
    UTIL_TRACE_CALL("UTIL_stat(%d, %s)", fd, filename);
#if defined(_MSC_VER)
    if (fd >= 0) {
        ret = !_fstat64(fd, statbuf);
    } else {
        ret = !_stat64(filename, statbuf);
    }
#elif defined(__MINGW32__) && defined (__MSVCRT__)
    if (fd >= 0) {
        ret = !_fstati64(fd, statbuf);
    } else {
        ret = !_stati64(filename, statbuf);
    }
#else
    if (fd >= 0) {
        ret = !fstat(fd, statbuf);
    } else {
        ret = !stat(filename, statbuf);
    }
#endif
    UTIL_TRACE_RET(ret);
    return ret;
}

int UTIL_stat(const char* filename, stat_t* statbuf)
{
    return UTIL_fstat(-1, filename, statbuf);
}

int UTIL_isFdRegularFile(int fd)
{
    stat_t statbuf;
    int ret;
    UTIL_TRACE_CALL("UTIL_isFdRegularFile(%d)", fd);
    ret = fd >= 0 && UTIL_fstat(fd, "", &statbuf) && UTIL_isRegularFileStat(&statbuf);
    UTIL_TRACE_RET(ret);
    return ret;
}

int UTIL_isRegularFile(const char* infilename)
{
    stat_t statbuf;
    int ret;
    UTIL_TRACE_CALL("UTIL_isRegularFile(%s)", infilename);
    ret = UTIL_stat(infilename, &statbuf) && UTIL_isRegularFileStat(&statbuf);
    UTIL_TRACE_RET(ret);
    return ret;
}

int UTIL_isRegularFileStat(const stat_t* statbuf)
{
#if defined(_MSC_VER)
    return (statbuf->st_mode & S_IFREG) != 0;
#else
    return S_ISREG(statbuf->st_mode) != 0;
#endif
}

/* like chmod, but avoid changing permission of /dev/null */
int UTIL_chmod(char const* filename, const stat_t* statbuf, mode_t permissions)
{
    return UTIL_fchmod(-1, filename, statbuf, permissions);
}
```

平台封装按编译器选择 `_fstat64`、`_fstati64` 或 POSIX `fstat`，当 `fd` 为负时退化为按路径 `stat`；`UTIL_isFdRegularFile()` 仅当文件描述符有效、`fstat` 成功且模式为普通文件时返回真，`UTIL_isRegularFile()` 则是按路径版本；`UTIL_isRegularFileStat()` 在 MSVC 下用 `S_IFREG` 位判断，其余用 `S_ISREG`。`UTIL_chmod()` 只是 `UTIL_fchmod(-1, ...)` 的包装，注释说明它像 `chmod` 但避免修改 `/dev/null` 的权限。这些判定函数是前面 `FIO_openSrcFile()`、`FIO_openDstFile()` 与 `FIO_removeFile()` 所有类型检查的基础。

## 三、工具脚本、教学解码器与示例

### 15. `zstdgrep` 的环境变量、调用名识别与参数转发

原文件 `programs/zstdgrep` L25-45：
```sh
grep=${GREP:-grep}
zcat=${ZCAT:-zstdcat}

endofopts=0
pattern_found=0
grep_args=""
hyphen=0
silent=0

prog=${0##*/}

# handle being called 'zegrep' or 'zfgrep'
case $prog in
    *egrep*) prog=zegrep; grep_args='-E';;
    *fgrep*) prog=zfgrep; grep_args='-F';;
    *)       prog=zstdgrep;;
esac

# skip all options and pass them on to grep taking care of options
# with arguments, and if -e was supplied

```

脚本以 `grep=${GREP:-grep}` 与 `zcat=${ZCAT:-zstdcat}` 允许用环境变量替换底层程序；当 `$0` 的基本名包含 `egrep` 或 `fgrep` 时切换显示名并自动附上 `-E` 或 `-F`，否则按 `zstdgrep` 处理。随后注释说明它将跳过自身选项并转交给 grep，同时处理带参数的选项与 `-e`。因为压缩数据由 `zstdcat` 解到标准输入，再由 grep 读取，脚本层面没有任何完整性或大小上限，安全边界完全落在被调用的 `zstdcat` 与 `grep` 上。

### 16. `zstdgrep` 的模式缺失、标准输入与退出码聚合

原文件 `programs/zstdgrep` L100-141：
```sh
    else
        printf '%s: missing pattern\n' "${prog}" >&2
        exit 1
    fi
fi

EXIT_CODE=0
# call grep ...
if [ "$#" -lt 1 ]; then
    # ... on stdin
    set -f # Disable file name generation (globbing).
    # shellcheck disable=SC2086
    "${zcat}" - | "${grep}" ${grep_args} -- "${pattern}" -
    EXIT_CODE=$?
    set +f
else
    # ... on all files given on the command line
    # Like grep: 0 if any file has a match, 1 if none has, >1 if grep fails.
    EXIT_CODE=1
    if [ "${silent}" -lt 1 ] && [ "$#" -gt 1 ]; then
        grep_args="-H ${grep_args}"
    fi
    set -f
    while [ "$#" -gt 0 ]; do
        # shellcheck disable=SC2086
        if [ $pattern_found -eq 2 ]; then
            "${zcat}" -- "$1" | "${grep}" --label="${1}" ${grep_args} -- -
        else
            "${zcat}" -- "$1" | "${grep}" --label="${1}" ${grep_args} -- "${pattern}" -
        fi
        ret=$?
        if [ "${ret}" -gt 1 ]; then
            EXIT_CODE=${ret}
        elif [ "${ret}" -eq 0 ] && [ "${EXIT_CODE}" -eq 1 ]; then
            EXIT_CODE=0
        fi
        shift
    done
    set +f
fi

exit "${EXIT_CODE}"
```

没有模式时脚本打印 `missing pattern` 并以 1 退出；无操作数时对标准输入执行 `zstdcat - | grep ... -- pattern -`，并关闭通配符展开；有多文件时逐个执行 `zstdcat -- "$1" | grep --label="$1" ...`，多于一个文件且未静默时补 `-H` 以显示文件名，最后按 grep 约定聚合退出码：任一文件返回大于 1 的 grep 错误则采用该错误码，否则只要有一个文件匹配（返回 0）最终退出码就是 0。它展示了 `zstdcat` 作为流式解压入口在管道场景下的典型用法与退出码传播。

### 17. 教学解码器 `parse_frame_header()`：描述符、窗口、字典 ID 与 FCS

原文件 `doc/educational_decoder/zstd_decompress.c` L495-585：
```c
static void parse_frame_header(frame_header_t *const header,
                               istream_t *const in) {
    // "The first header's byte is called the Frame_Header_Descriptor. It tells
    // which other fields are present. Decoding this byte is enough to tell the
    // size of Frame_Header.
    //
    // Bit number   Field name
    // 7-6  Frame_Content_Size_flag
    // 5    Single_Segment_flag
    // 4    Unused_bit
    // 3    Reserved_bit
    // 2    Content_Checksum_flag
    // 1-0  Dictionary_ID_flag"
    const u8 descriptor = (u8)IO_read_bits(in, 8);

    // decode frame header descriptor into flags
    const u8 frame_content_size_flag = descriptor >> 6;
    const u8 single_segment_flag = (descriptor >> 5) & 1;
    const u8 reserved_bit = (descriptor >> 3) & 1;
    const u8 content_checksum_flag = (descriptor >> 2) & 1;
    const u8 dictionary_id_flag = descriptor & 3;

    if (reserved_bit != 0) {
        CORRUPTION();
    }

    header->single_segment_flag = single_segment_flag;
    header->content_checksum_flag = content_checksum_flag;

    // decode window size
    if (!single_segment_flag) {
        // "Provides guarantees on maximum back-reference distance that will be
        // used within compressed data. This information is important for
        // decoders to allocate enough memory.
        //
        // Bit numbers  7-3         2-0
        // Field name   Exponent    Mantissa"
        u8 window_descriptor = (u8)IO_read_bits(in, 8);
        u8 exponent = window_descriptor >> 3;
        u8 mantissa = window_descriptor & 7;

        // Use the algorithm from the specification to compute window size
        // https://github.com/facebook/zstd/blob/dev/doc/zstd_compression_format.md#window_descriptor
        size_t window_base = (size_t)1 << (10 + exponent);
        size_t window_add = (window_base / 8) * mantissa;
        header->window_size = window_base + window_add;
    }

    // decode dictionary id if it exists
    if (dictionary_id_flag) {
        // "This is a variable size field, which contains the ID of the
        // dictionary required to properly decode the frame. Note that this
        // field is optional. When it's not present, it's up to the caller to
        // make sure it uses the correct dictionary. Format is little-endian."
        const int bytes_array[] = {0, 1, 2, 4};
        const int bytes = bytes_array[dictionary_id_flag];

        header->dictionary_id = (u32)IO_read_bits(in, bytes * 8);
    } else {
        header->dictionary_id = 0;
    }

    // decode frame content size if it exists
    if (single_segment_flag || frame_content_size_flag) {
        // "This is the original (uncompressed) size. This information is
        // optional. The Field_Size is provided according to value of
        // Frame_Content_Size_flag. The Field_Size can be equal to 0 (not
        // present), 1, 2, 4 or 8 bytes. Format is little-endian."
        //
        // if frame_content_size_flag == 0 but single_segment_flag is set, we
        // still have a 1 byte field
        const int bytes_array[] = {1, 2, 4, 8};
        const int bytes = bytes_array[frame_content_size_flag];

        header->frame_content_size = IO_read_bits(in, bytes * 8);
        if (bytes == 2) {
            // "When Field_Size is 2, the offset of 256 is added."
            header->frame_content_size += 256;
        }
    } else {
        header->frame_content_size = 0;
    }

    if (single_segment_flag) {
        // "The Window_Descriptor byte is optional. It is absent when
        // Single_Segment_flag is set. In this case, the maximum back-reference
        // distance is the content size itself, which can be any value from 1 to
        // 2^64-1 bytes (16 EB)."
        header->window_size = header->frame_content_size;
    }
}
```

教学解码器逐位对照规范：先读 1 字节描述符并拆出 FCS 标志、单段标志、保留位、校验和标志与字典 ID 标志，保留位非零直接 `CORRUPTION()`；非单段时读窗口描述符，用 `1 << (10 + exponent)` 加尾数偏移求窗口大小；按 0/1/2/4 字节数组读取字典 ID；只要单段或 FCS 标志非零就读 1/2/4/8 字节内容大小，2 字节时加 256，否则为 0；最后在单段标志下把窗口大小直接设为帧内容大小。它是规范帧头规则的直译版本，可以与本专题注释 02 的参考实现 `getFrameHeader_advanced()` 对照阅读，后者额外包含窗口上限检查、`ZSTD_d_forceIgnoreChecksum` 等生产环境所需的分支。

### 18. 教学解码器 `decompress_data()`：四种块类型与最后块循环

原文件 `doc/educational_decoder/zstd_decompress.c` L588-662：
```c
static void decompress_data(frame_context_t *const ctx, ostream_t *const out,
                            istream_t *const in) {
    // "A frame encapsulates one or multiple blocks. Each block can be
    // compressed or not, and has a guaranteed maximum content size, which
    // depends on frame parameters. Unlike frames, each block depends on
    // previous blocks for proper decoding. However, each block can be
    // decompressed without waiting for its successor, allowing streaming
    // operations."
    int last_block = 0;
    do {
        // "Last_Block
        //
        // The lowest bit signals if this block is the last one. Frame ends
        // right after this block.
        //
        // Block_Type and Block_Size
        //
        // The next 2 bits represent the Block_Type, while the remaining 21 bits
        // represent the Block_Size. Format is little-endian."
        last_block = (int)IO_read_bits(in, 1);
        const int block_type = (int)IO_read_bits(in, 2);
        const size_t block_len = IO_read_bits(in, 21);

        switch (block_type) {
        case 0: {
            // "Raw_Block - this is an uncompressed block. Block_Size is the
            // number of bytes to read and copy."
            const u8 *const read_ptr = IO_get_read_ptr(in, block_len);
            u8 *const write_ptr = IO_get_write_ptr(out, block_len);

            // Copy the raw data into the output
            memcpy(write_ptr, read_ptr, block_len);

            ctx->current_total_output += block_len;
            break;
        }
        case 1: {
            // "RLE_Block - this is a single byte, repeated N times. In which
            // case, Block_Size is the size to regenerate, while the
            // "compressed" block is just 1 byte (the byte to repeat)."
            const u8 *const read_ptr = IO_get_read_ptr(in, 1);
            u8 *const write_ptr = IO_get_write_ptr(out, block_len);

            // Copy `block_len` copies of `read_ptr[0]` to the output
            memset(write_ptr, read_ptr[0], block_len);

            ctx->current_total_output += block_len;
            break;
        }
        case 2: {
            // "Compressed_Block - this is a Zstandard compressed block,
            // detailed in another section of this specification. Block_Size is
            // the compressed size.

            // Create a sub-stream for the block
            istream_t block_stream = IO_make_sub_istream(in, block_len);
            decompress_block(ctx, out, &block_stream);
            break;
        }
        case 3:
            // "Reserved - this is not a block. This value cannot be used with
            // current version of this specification."
            CORRUPTION();
            break;
        default:
            IMPOSSIBLE();
        }
    } while (!last_block);

    if (ctx->header.content_checksum_flag) {
        // This program does not support checking the checksum, so skip over it
        // if it's present
        IO_advance_input(in, 4);
    }
}
```

块循环每次读 1 位最后块标志、2 位块类型与 21 位块大小；类型 0 原样复制块大小字节，类型 1 取 1 字节并 `memset` 重复块大小次，类型 2 建立子输入流交给 `decompress_block()`，类型 3 立即判为损坏；处理完更新累计输出字节数，直到最后块标志为止。若帧头声明了校验和标志，教学解码器并不校验，只是跳过 4 字节，注释明确写明“不支持检查校验和”。它还缺少真实解码器中的块尺寸上限、窗口约束与输出容量逐次校验，是理解“规范允许什么”与“实现必须防御什么”差异的好材料。

### 19. 教学解码器 `decompress_sequences()`：模式字节、三表与反向位流

原文件 `doc/educational_decoder/zstd_decompress.c` L1051-1127：
```c
static void decompress_sequences(frame_context_t *const ctx, istream_t *in,
                                 sequence_command_t *const sequences,
                                 const size_t num_sequences) {
    // "The Sequences_Section regroup all symbols required to decode commands.
    // There are 3 symbol types : literals lengths, offsets and match lengths.
    // They are encoded together, interleaved, in a single bitstream."

    // "Symbol compression modes
    //
    // This is a single byte, defining the compression mode of each symbol
    // type."
    //
    // Bit number : Field name
    // 7-6        : Literals_Lengths_Mode
    // 5-4        : Offsets_Mode
    // 3-2        : Match_Lengths_Mode
    // 1-0        : Reserved
    u8 compression_modes = IO_read_bits(in, 8);

    if ((compression_modes & 3) != 0) {
        // Reserved bits set
        CORRUPTION();
    }

    // "Following the header, up to 3 distribution tables can be described. When
    // present, they are in this order :
    //
    // Literals lengths
    // Offsets
    // Match Lengths"
    // Update the tables we have stored in the context
    decode_seq_table(&ctx->ll_dtable, in, seq_literal_length,
                     (compression_modes >> 6) & 3);

    decode_seq_table(&ctx->of_dtable, in, seq_offset,
                     (compression_modes >> 4) & 3);

    decode_seq_table(&ctx->ml_dtable, in, seq_match_length,
                     (compression_modes >> 2) & 3);


    sequence_states_t states;

    // Initialize the decoding tables
    {
        states.ll_table = ctx->ll_dtable;
        states.of_table = ctx->of_dtable;
        states.ml_table = ctx->ml_dtable;
    }

    const size_t len = IO_istream_len(in);
    const u8 *const src = IO_get_read_ptr(in, len);

    // "After writing the last bit containing information, the compressor writes
    // a single 1-bit and then fills the byte with 0-7 0 bits of padding."
    // The offset starts at the end because FSE streams are read backwards
    i64 bit_offset = STREAM_init(src, len);

    // "The bitstream starts with initial state values, each using the required
    // number of bits in their respective accuracy, decoded previously from
    // their normalized distribution.
    //
    // It starts by Literals_Length_State, followed by Offset_State, and finally
    // Match_Length_State."
    FSE_init_state(&states.ll_table, &states.ll_state, src, &bit_offset);
    FSE_init_state(&states.of_table, &states.of_state, src, &bit_offset);
    FSE_init_state(&states.ml_table, &states.ml_state, src, &bit_offset);

    for (size_t i = 0; i < num_sequences; i++) {
        // Decode sequences one by one
        sequences[i] = decode_sequence(&states, src, &bit_offset, i==num_sequences-1);
    }

    if (bit_offset != 0) {
        CORRUPTION();
    }
}
```

先读 1 字节模式，低 2 位保留位非零即判损坏；再按 LL、OF、ML 顺序用各自 2 位模式调用 `decode_seq_table()` 更新上下文中的三张表。随后把表复制进局部状态，取剩余输入为位流，调用 `STREAM_init()` 把位偏移指向末尾（因为 FSE 流从后往前读），依次用 `FSE_init_state()` 初始化 LL、OF、ML 三个状态，再循环 `decode_sequence()`，最后要求 `bit_offset == 0`，否则判损坏。这段清晰展示了 FSE 反向位流“初始化状态先 LL 后 OF 再 ML、末位必须恰好对齐”的规则。

### 20. 教学解码器 `execute_match_copy()`：字典边界与逐字节重叠复制

原文件 `doc/educational_decoder/zstd_decompress.c` L1342-1378：
```c
static void execute_match_copy(frame_context_t *const ctx, size_t offset,
                              size_t match_length, size_t total_output,
                              ostream_t *const out) {
    u8 *write_ptr = IO_get_write_ptr(out, match_length);
    if (total_output <= ctx->header.window_size) {
        // In this case offset might go back into the dictionary
        if (offset > total_output + ctx->dict_content_len) {
            // The offset goes beyond even the dictionary
            CORRUPTION();
        }

        if (offset > total_output) {
            // "The rest of the dictionary is its content. The content act
            // as a "past" in front of data to compress or decompress, so it
            // can be referenced in sequence commands."
            const size_t dict_copy =
                MIN(offset - total_output, match_length);
            const size_t dict_offset =
                ctx->dict_content_len - (offset - total_output);

            memcpy(write_ptr, ctx->dict_content + dict_offset, dict_copy);
            write_ptr += dict_copy;
            match_length -= dict_copy;
        }
    } else if (offset > ctx->header.window_size) {
        CORRUPTION();
    }

    // We must copy byte by byte because the match length might be larger
    // than the offset
    // ex: if the output so far was "abc", a command with offset=3 and
    // match_length=6 would produce "abcabcabc" as the new output
    for (size_t j = 0; j < match_length; j++) {
        *write_ptr = *(write_ptr - offset);
        write_ptr++;
    }
}
```

匹配复制时若累计输出尚未超过窗口大小，偏移可以回退到字典内容：偏移超过“已输出 + 字典内容长度”判损坏，超过已输出部分时先从字典内容尾部取 `min(偏移 - 已输出, 匹配长度)` 字节拷贝；一旦累计输出超过窗口，则偏移大于窗口大小即判损坏。剩余匹配长度按字节逐个写入 `*write_ptr = *(write_ptr - offset)`，注释解释这是因为匹配长度可能大于偏移（如已输出 `abc`、偏移 3、长度 6 得 `abcabcabc`）。它展示了字典在解码初期充当“过去”的语义，以及窗口之外字典不可再用这一边界。

### 21. 教学解码器 `ZSTD_get_decompressed_size()`：魔数与内容大小

原文件 `doc/educational_decoder/zstd_decompress.c` L1385-1408：
```c
size_t ZSTD_get_decompressed_size(const void *src, const size_t src_len) {
    istream_t in = IO_make_istream(src, src_len);

    // get decompressed size from ZSTD frame header
    {
        const u32 magic_number = (u32)IO_read_bits(&in, 32);

        if (magic_number == ZSTD_MAGIC_NUMBER) {
            // ZSTD frame
            frame_header_t header;
            parse_frame_header(&header, &in);

            if (header.frame_content_size == 0 && !header.single_segment_flag) {
                // Content size not provided, we can't tell
                return (size_t)-1;
            }

            return header.frame_content_size;
        } else {
            // not a real frame or skippable frame
            ERROR("ZSTD frame magic number did not match");
        }
    }
}
```

函数读 4 字节大端魔数并只接受标准帧魔数 `ZSTD_MAGIC_NUMBER`，否则调用 `ERROR()` 报“魔数不匹配”（注释同时说明可跳过帧也不支持）；解析帧头后，若帧内容大小为 0 且不是单段标志，返回 `(size_t)-1` 表示“未知”，否则直接返回声明的 `frame_content_size`。它把“声明大小”当成可信值直接用于后续分配，正是 `harness.c` 要额外设 `MAX_OUTPUT_SIZE` 和压缩比上限的原因，也提示在真实系统中读取帧头声明的 FCS 必须与调用方预算比较。

### 22. 教学解码器说明：定位、功能裁剪与测试方式

原文件 `doc/educational_decoder/README.md` L1-41：
```md
Educational Decoder
===================

`zstd_decompress.c` is a self-contained implementation in C99 of a decoder,
according to the [Zstandard format specification].
While it does not implement as many features as the reference decoder,
such as the streaming API or content checksums, it is written to be easy to
follow and understand, to help understand how the Zstandard format works.
It's laid out to match the [format specification],
so it can be used to understand how complex segments could be implemented.
It also contains implementations of Huffman and FSE table decoding.

[Zstandard format specification]: https://github.com/facebook/zstd/blob/dev/doc/zstd_compression_format.md
[format specification]: https://github.com/facebook/zstd/blob/dev/doc/zstd_compression_format.md

While the library's primary objective is code clarity,
it also happens to compile into a small object file.
The object file can be made even smaller by removing error messages,
using the macro directive `ZDEC_NO_MESSAGE` at compilation time.
This can be reduced even further by foregoing dictionary support,
by defining `ZDEC_NO_DICTIONARY`.

`harness.c` provides a simple test harness around the decoder:

    harness <input-file> <output-file> [dictionary]

`make test-unit` checks valid boundary cases and rejection of malformed input.
Because the educational decoder reports errors by calling `exit(1)`, each
malformed case runs separately and must produce the expected diagnostic.
`make test` also runs ordinary and dictionary-based decompression round trips.

As an additional resource to be used with this decoder,
see the `decodecorpus` tool in the [tests] directory.
It generates valid Zstandard frames that can be used to verify
a Zstandard decoder implementation.
Note that to use the tool to verify this decoder implementation,
the --content-size flag should be set,
as this decoder does not handle streaming decoding,
and so it must know the decompressed size in advance.

[tests]: https://github.com/facebook/zstd/blob/dev/tests/
```

说明文档指出 `zstd_decompress.c` 是按规范自包含编写的 C99 解码器，布局与格式规范对应，便于理解复杂段与 Huffman/FSE 表解码；它功能少于参考解码器（无流式 API、无内容校验和），但能编出较小目标文件，可用 `ZDEC_NO_MESSAGE` 去掉错误消息、用 `ZDEC_NO_DICTIONARY` 去掉字典支持进一步缩小。`harness.c` 提供 `harness <input-file> <output-file> [dictionary]` 测试壳，`make test-unit` 检查边界与畸形输入拒绝，`make test` 运行普通与带字典的往返；配合 `tests/` 的 `decodecorpus` 时应加 `--content-size`，因为教学解码器不支持流式解码、必须预先知道解压后大小。

### 23. 教学解码器 `harness.c` 主函数：大小上界、字典与写文件

原文件 `doc/educational_decoder/harness.c` L70-119：
```c
int main(int argc, char **argv)
{
    if (argc < 3)
        ERR_OUT("usage: %s <file.zst> <out_path> [dictionary] \n", argv[0]);

    buffer_s const input = read_file(argv[1]);

    buffer_s dict = { NULL, 0 };
    if (argc >= 4) {
        dict = read_file(argv[3]);
    }

    size_t out_capacity = ZSTD_get_decompressed_size(input.address, input.size);
    if (out_capacity == (size_t)-1) {
        out_capacity = MAX_COMPRESSION_RATIO * input.size;
        fprintf(stderr, "WARNING: Compressed data does not contain "
                        "decompressed size, going to assume the compression "
                        "ratio is at most %d (decompressed size of at most "
                        "%u) \n",
                MAX_COMPRESSION_RATIO, (unsigned)out_capacity);
    }
    if (out_capacity > MAX_OUTPUT_SIZE)
        ERR_OUT("Required output size too large for this implementation \n");

    u8* const output = malloc(out_capacity);
    if (!output) ERR_OUT("failed to allocate memory \n");

    dictionary_t* const parsed_dict = create_dictionary();
    if (dict.size) {
#if defined (ZDEC_NO_DICTIONARY)
        printf("dict.size = %zu \n", dict.size);
        ERR_OUT("no dictionary support \n");
#else
        parse_dictionary(parsed_dict, dict.address, dict.size);
#endif
    }
    size_t const decompressed_size =
        ZSTD_decompress_with_dict(output, out_capacity,
                                  input.address, input.size,
                                  parsed_dict);

    free_dictionary(parsed_dict);

    write_file(argv[2], output, decompressed_size);

    freeBuffer(input);
    freeBuffer(dict);
    free(output);
    return 0;
}
```

主函数要求至少两个参数（输入与输出路径），可选第三个为字典文件；它先用 `ZSTD_get_decompressed_size()` 取声明大小，若返回未知则按 `MAX_COMPRESSION_RATIO * input.size` 估算并在标准错误打印警告；若估算结果仍超过 `MAX_OUTPUT_SIZE` 则报“需要输出大小过大”退出，再分配输出缓冲。字典仅在 `dict.size` 非零时解析，若编译时定义了 `ZDEC_NO_DICTIONARY` 则直接报错不支持；随后调用 `ZSTD_decompress_with_dict()`、释放字典、写输出文件并释放缓冲。该测试壳自带的两个上限是对“无界分配”的静态补偿，默认值可在文件头部宏中看到。

## 四、文档、许可与构建声明

### 24. 仓库说明：定位、双许可、RFC8878、基准、字典训练与 make 优先

原文件 `README.md` L1-130：
```md
<p align="center"><img src="https://raw.githubusercontent.com/facebook/zstd/dev/doc/images/zstd_logo86.png" alt="Zstandard"></p>

__Zstandard__, or `zstd` as short version, is a fast lossless compression algorithm,
targeting real-time compression scenarios at zlib-level and better compression ratios.
It's backed by a very fast entropy stage, provided by [Huff0 and FSE library](https://github.com/Cyan4973/FiniteStateEntropy).

Zstandard's format is stable and documented in [RFC8878](https://datatracker.ietf.org/doc/html/rfc8878). Multiple independent implementations are already available.
This repository represents the reference implementation, provided as an open-source dual [BSD](LICENSE) OR [GPLv2](COPYING) licensed **C** library,
and a command line utility producing and decoding `.zst`, `.gz`, `.xz` and `.lz4` files.
Should your project require another programming language,
a list of known ports and bindings is provided on [Zstandard homepage](https://facebook.github.io/zstd/#other-languages).

**Development branch status:**

[![Build Status][travisDevBadge]][travisLink]
[![Build status][CircleDevBadge]][CircleLink]
[![Build status][CirrusDevBadge]][CirrusLink]
[![Fuzzing Status][OSSFuzzBadge]][OSSFuzzLink]

[travisDevBadge]: https://api.travis-ci.com/facebook/zstd.svg?branch=dev "Continuous Integration test suite"
[travisLink]: https://travis-ci.com/facebook/zstd
[CircleDevBadge]: https://circleci.com/gh/facebook/zstd/tree/dev.svg?style=shield "Short test suite"
[CircleLink]: https://circleci.com/gh/facebook/zstd
[CirrusDevBadge]: https://api.cirrus-ci.com/github/facebook/zstd.svg?branch=dev
[CirrusLink]: https://cirrus-ci.com/github/facebook/zstd
[OSSFuzzBadge]: https://oss-fuzz-build-logs.storage.googleapis.com/badges/zstd.svg
[OSSFuzzLink]: https://bugs.chromium.org/p/oss-fuzz/issues/list?sort=-opened&can=1&q=proj:zstd

## Benchmarks

For reference, several fast compression algorithms were tested and compared
on a desktop featuring a Core i7-9700K CPU @ 4.9GHz
and running Ubuntu 24.04 (`Linux 6.8.0-53-generic`),
using [lzbench], an open-source in-memory benchmark by @inikep
compiled with [gcc] 14.2.0,
on the [Silesia compression corpus].

[lzbench]: https://github.com/inikep/lzbench
[Silesia compression corpus]: https://sun.aei.polsl.pl//~sdeor/index.php?page=silesia
[gcc]: https://gcc.gnu.org/

| Compressor name         | Ratio | Compression| Decompress.|
| ---------------         | ------| -----------| ---------- |
| **zstd 1.5.7 -1**       | 2.896 |   510 MB/s |  1550 MB/s |
| brotli 1.1.0 -1         | 2.883 |   290 MB/s |   425 MB/s |
| [zlib] 1.3.1 -1         | 2.743 |   105 MB/s |   390 MB/s |
| **zstd 1.5.7 --fast=1** | 2.439 |   545 MB/s |  1850 MB/s |
| quicklz 1.5.0 -1        | 2.238 |   520 MB/s |   750 MB/s |
| **zstd 1.5.7 --fast=4** | 2.146 |   665 MB/s |  2050 MB/s |
| lzo1x 2.10 -1           | 2.106 |   650 MB/s |   780 MB/s |
| [lz4] 1.10.0            | 2.101 |   675 MB/s |  3850 MB/s |
| snappy 1.2.1            | 2.089 |   520 MB/s |  1500 MB/s |
| lzf 3.6 -1              | 2.077 |   410 MB/s |   820 MB/s |

[zlib]: https://www.zlib.net/
[lz4]: https://lz4.github.io/lz4/

The negative compression levels, specified with `--fast=#`,
offer faster compression and decompression speed
at the cost of compression ratio.

Zstd can also offer stronger compression ratios at the cost of compression speed.
Speed vs Compression trade-off is configurable by small increments.
Decompression speed is preserved and remains roughly the same at all settings,
a property shared by most LZ compression algorithms, such as [zlib] or lzma.

The following tests were run
on a server running Linux Debian (`Linux version 4.14.0-3-amd64`)
with a Core i7-6700K CPU @ 4.0GHz,
using [lzbench], an open-source in-memory benchmark by @inikep
compiled with [gcc] 7.3.0,
on the [Silesia compression corpus].

Compression Speed vs Ratio | Decompression Speed
---------------------------|--------------------
![Compression Speed vs Ratio](doc/images/CSpeed2.png "Compression Speed vs Ratio") | ![Decompression Speed](doc/images/DSpeed3.png "Decompression Speed")

A few other algorithms can produce higher compression ratios at slower speeds, falling outside of the graph.
For a larger picture including slow modes, [click on this link](doc/images/DCspeed5.png).


## The case for Small Data compression

Previous charts provide results applicable to typical file and stream scenarios (several MB). Small data comes with different perspectives.

The smaller the amount of data to compress, the more difficult it is to compress. This problem is common to all compression algorithms, and reason is, compression algorithms learn from past data how to compress future data. But at the beginning of a new data set, there is no "past" to build upon.

To solve this situation, Zstd offers a __training mode__, which can be used to tune the algorithm for a selected type of data.
Training Zstandard is achieved by providing it with a few samples (one file per sample). The result of this training is stored in a file called "dictionary", which must be loaded before compression and decompression.
Using this dictionary, the compression ratio achievable on small data improves dramatically.

The following example uses the `github-users` [sample set](https://github.com/facebook/zstd/releases/tag/v1.1.3), created from [github public API](https://developer.github.com/v3/users/#get-all-users).
It consists of roughly 10K records weighing about 1KB each.

Compression Ratio | Compression Speed | Decompression Speed
------------------|-------------------|--------------------
![Compression Ratio](doc/images/dict-cr.png "Compression Ratio") | ![Compression Speed](doc/images/dict-cs.png "Compression Speed") | ![Decompression Speed](doc/images/dict-ds.png "Decompression Speed")


These compression gains are achieved while simultaneously providing _faster_ compression and decompression speeds.

Training works if there is some correlation in a family of small data samples. The more data-specific a dictionary is, the more efficient it is (there is no _universal dictionary_).
Hence, deploying one dictionary per type of data will provide the greatest benefits.
Dictionary gains are mostly effective in the first few KB. Then, the compression algorithm will gradually use previously decoded content to better compress the rest of the file.

### Dictionary compression How To:

1. Create the dictionary

   `zstd --train FullPathToTrainingSet/* -o dictionaryName`

2. Compress with dictionary

   `zstd -D dictionaryName FILE`

3. Decompress with dictionary

   `zstd -D dictionaryName --decompress FILE.zst`


## Build instructions

`make` is the main build system of this project.
It is the reference, and other build systems are periodically updated to stay compatible.
However, small drifts and feature differences can be present, since perfect synchronization is difficult.
For this reason, when your build system allows it, prefer employing `make`.

### Makefile

Assuming your system supports standard `make` (or `gmake`),
```

README 称 Zstandard 是面向实时场景的无损压缩算法，由 Huff0 与 FSE 提供熵编码阶段；格式已稳定并记录在 RFC8878，本仓库是参考实现，以 BSD 或 GPLv2 双许可发布为 C 库并附带 `.zst/.gz/.xz/.lz4` 命令行工具。基准表格的标题行仍标注 `zstd 1.5.7`，属于文档未随 1.6.0 同步的痕迹；字典训练一节演示 `--train`、`-D` 压缩与解压，构建说明强调 `make` 是主构建系统、其它构建系统会周期性同步但可能有偏差。这段提供了版本、许可、构建方式与文档滞后三方面的静态证据。

### 25. `LICENSE`：BSD 三条款文本

原文件 `LICENSE` L1-30：
```
BSD License

For Zstandard software

Copyright (c) Meta Platforms, Inc. and affiliates. All rights reserved.

Redistribution and use in source and binary forms, with or without modification,
are permitted provided that the following conditions are met:

 * Redistributions of source code must retain the above copyright notice, this
   list of conditions and the following disclaimer.

 * Redistributions in binary form must reproduce the above copyright notice,
   this list of conditions and the following disclaimer in the documentation
   and/or other materials provided with the distribution.

 * Neither the name Facebook, nor Meta, nor the names of its contributors may
   be used to endorse or promote products derived from this software without
   specific prior written permission.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS" AND
ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE IMPLIED
WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE
DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT HOLDER OR CONTRIBUTORS BE LIABLE FOR
ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES
(INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES;
LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND ON
ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT
(INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE OF THIS
SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.
```

文件为 BSD 许可证正文，版权行写明 Meta Platforms, Inc. 及其关联方保留所有权利；三条条件分别要求源码再分发保留版权声明与免责声明、二进制再分发在文档中复现上述内容、未经书面许可不得用 Facebook、Meta 或贡献者名义背书；末尾为“按现状提供、不承担任何明示或暗示担保”的免责声明。README 据此声明项目为 BSD 或 GPLv2 双许可，两文件顶部均为原始字节，其中 `LICENSE` 有末尾换行，`COPYING` 没有。

### 26. `COPYING`：GPLv2 标题、分发条款与序言开头

原文件 `COPYING` L1-22：
```
                    GNU GENERAL PUBLIC LICENSE
                       Version 2, June 1991

 Copyright (C) 1989, 1991 Free Software Foundation, Inc.,
 51 Franklin Street, Fifth Floor, Boston, MA 02110-1301 USA
 Everyone is permitted to copy and distribute verbatim copies
 of this license document, but changing it is not allowed.

                            Preamble

  The licenses for most software are designed to take away your
freedom to share and change it.  By contrast, the GNU General Public
License is intended to guarantee your freedom to share and change free
software--to make sure the software is free for all its users.  This
General Public License applies to most of the Free Software
Foundation's software and to any other program whose authors commit to
using it.  (Some other Free Software Foundation software is covered by
the GNU Lesser General Public License instead.)  You can apply it to
your programs, too.

  When we speak of free software, we are referring to freedom, not
price.  Our General Public Licenses are designed to make sure that you
```

文件以 GNU 通用公共许可证第 2 版（1991 年 6 月）标题开始，列出自由软件基金会地址与“可逐字复制分发但不得修改许可证”的声明，随后进入序言，说明大多数软件许可证意在剥夺共享与修改的自由，而 GPL 意在保障自由软件用户共享与修改的自由。归档保留了原始字节并确认该文件没有末尾换行；本节选只取前 22 行，不涉及文件尾，因此节选行与归档行完全一致。双许可中 GPLv2 分支对再分发者施加源码提供等义务，评估集成时需与 BSD 分支一并记录。

### 27. 根 `CMakeLists.txt`：薄包装与禁止源码内构建

原文件 `CMakeLists.txt` L1-11：
```cmake
cmake_minimum_required(VERSION 3.10)

# Thin wrapper so `cmake -S .` behaves like `cmake -S build/cmake`.
# Policy lives in build/cmake; keep parent project language-less.
project(zstd-superbuild LANGUAGES NONE)

if(CMAKE_SOURCE_DIR STREQUAL CMAKE_BINARY_DIR)
    message(FATAL_ERROR "In-source builds are not supported. Specify -B <build-dir>.")
endif()

add_subdirectory(build/cmake)
```

根目录 CMake 文件将最低版本设为 3.10，声明一个不启用任何语言的 `zstd-superbuild` 工程并把策略放进 `build/cmake`；若源码目录与二进制目录相同（即源码内构建）则直接 `FATAL_ERROR` 退出，要求用 `-B <build-dir>` 指定独立构建目录；否则 `add_subdirectory(build/cmake)`。它的注释明确称自己是“薄包装”，因此只读根文件无法了解完整构建开关与目标定义，相关逻辑在未归档的 `build/cmake/` 目录中，构成已知缺口的一部分。

### 28. `SECURITY.md`：漏洞报告渠道与提前通知对象

原文件 `SECURITY.md` L1-14：
```md
# Reporting and Fixing Security Issues

Please do not open GitHub issues or pull requests - this makes the problem immediately visible to everyone, including malicious actors. Security issues in this open source project can be safely reported via the Meta Bug Bounty program:

https://www.facebook.com/whitehat

Meta's security team will triage your report and determine whether or not is it eligible for a bounty under our program.

# Receiving Vulnerability Notifications

In the case that a significant security vulnerability is reported to us or discovered by us---without being publicly known---we will, at our discretion, notify high-profile, high-exposure users of Zstandard ahead of our public disclosure of the issue and associated fix.

If you believe your project would benefit from inclusion in this list, please reach out to one of the maintainers.

```

安全策略要求不要通过 GitHub issue 或 PR 公开报告问题，而是经 Meta Bug Bounty 项目提交，由 Meta 安全团队分级并判断是否符合赏金条件；第二段说明对重大未公开漏洞，Zstandard 会在公开披露前自行决定是否提前通知高曝光、高影响用户，希望被纳入提前通知名单的项目可联系维护者。该文件止于第 14 行，第 15 行含 HTML 注释起始符，属归档禁用词所在行，未纳入本节选；正文本身不含任何执行细节或漏洞清单，只说明披露流程。
