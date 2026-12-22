# 拆解注释 05：XInclude、解析限制、错误通道与树输出边界

本篇围绕 libxml2 `v2.15.4` 的解析尺寸上限、错误计数与错误通道分发、XInclude 文档与文本加载、片段与 XPointer 选择、XInclude 处理选项，错误格式化与旧式错误输出、错误状态复位，以及树节点字符串提取、实体引用节点构造、节点拷贝与保存输出边界，节选 23 处上游源码并逐段说明。所有行号均对应固定提交 `96498992efa48d52b0e8b83058bd88dbdaf153c1`（标签 `v2.15.4`，提交日期 2026-09-01，根目录 `Copyright` 为 MIT 许可正文）的仓库相对路径，路径相对 `上游原文/libxml2-v2.15.4/`；代码块由构建脚本从归档原文按 1-based 闭区间逐行抽取，未改动任何字符。全部内容为静态阅读，未安装、未编译、未启动或执行 libxml2 或任何测试工具，未运行 XInclude 处理、序列化或错误通道验证，结论未执行、未实测。

## 一、解析上限、错误计数与通道选择

### 1. 解析器默认尺寸与嵌套上限常量

原文件 `include/libxml/parserInternals.h` L40-81：
```c
 * Maximum element nesting depth (without XML_PARSE_HUGE).
 */
#define xmlParserMaxDepth 256

/**
 * Maximum size allowed for a single text node when building a tree.
 * This is not a limitation of the parser but a safety boundary feature,
 * use XML_PARSE_HUGE option to override it.
 * Introduced in 2.9.0
 */
#define XML_MAX_TEXT_LENGTH 10000000

/**
 * Maximum size allowed when XML_PARSE_HUGE is set.
 */
#define XML_MAX_HUGE_LENGTH 1000000000

/**
 * Maximum size allowed for a markup identifier.
 * This is not a limitation of the parser but a safety boundary feature,
 * use XML_PARSE_HUGE option to override it.
 * Note that with the use of parsing dictionaries overriding the limit
 * may result in more runtime memory usage in face of "unfriendly' content
 * Introduced in 2.9.0
 */
#define XML_MAX_NAME_LENGTH 50000

/**
 * Maximum size allowed by the parser for a dictionary by default
 * This is not a limitation of the parser but a safety boundary feature,
 * use XML_PARSE_HUGE option to override it.
 * Introduced in 2.9.0
 */
#define XML_MAX_DICTIONARY_LIMIT 100000000

/**
 * Maximum size allowed by the parser for ahead lookup
 * This is an upper boundary enforced by the parser to avoid bad
 * behaviour on "unfriendly' content
 * Introduced in 2.9.0
 */
#define XML_MAX_LOOKUP_LIMIT 10000000
```

头文件列出六组安全边界：元素嵌套深度默认 `xmlParserMaxDepth = 256`；单个文本节点上限 `XML_MAX_TEXT_LENGTH = 10000000`（10M）；启用 `XML_PARSE_HUGE` 后的单值上限 `XML_MAX_HUGE_LENGTH = 1000000000`（1B）；标记标识符上限 `XML_MAX_NAME_LENGTH = 50000`（50K）；字典默认上限 `XML_MAX_DICTIONARY_LIMIT = 100000000`；前瞻查找上限 `XML_MAX_LOOKUP_LIMIT = 10000000`。多处注释强调这些不是解析器语法限制，而是防滥用安全边界，可用 `HUGE` 放宽，并提醒在启用字典时放宽名称限制会带来更高内存占用。它们与文本长度、名称长度、嵌套深度检查及实体输入栈深度限制共同构成未启用 `HUGE` 时的默认防线。

### 2. 错误上限与默认放大因子常量

原文件 `parserInternals.c` L54-60：
```c
#define XML_MAX_ERRORS 100

/*
 * XML_MAX_AMPLIFICATION_DEFAULT is the default maximum allowed amplification
 * factor of serialized output after entity expansion.
 */
#define XML_MAX_AMPLIFICATION_DEFAULT 5
```

`XML_MAX_ERRORS` 定义为 100，用于限制解析器累计错误与告警数量；下方紧邻 `XML_MAX_AMPLIFICATION_DEFAULT` 定义为 5，注释说明它是实体展开后序列化输出相对输入允许的最大放大因子默认值。两者分别是错误洪泛控制与实体放大检查的量化常量，后续错误分发函数与 `xmlParserEntityCheck` 会直接使用；源码未在此处提供单位为 0 的关闭语义，`xmlCtxtSetMaxAmplification` 对 0 是忽略而非禁用。

### 3. 解析错误计数、停止条件与通道优先级

原文件 `parserInternals.c` L321-407：
```c
    if (PARSER_STOPPED(ctxt))
	return;

    /* Don't overwrite catastrophic errors */
    if (xmlCtxtIsCatastrophicError(ctxt))
        return;

    if (level == XML_ERR_WARNING) {
        if (ctxt->nbWarnings >= XML_MAX_ERRORS)
            return;
        ctxt->nbWarnings += 1;
    } else {
        /*
         * By long-standing design, the parser isn't completely
         * stopped on well-formedness errors. Only SAX callbacks
         * are disabled.
         *
         * In some situations, we really want to abort as fast
         * as possible.
         */
        if (xmlIsCatastrophicError(level, code) ||
            code == XML_ERR_RESOURCE_LIMIT ||
            code == XML_ERR_ENTITY_LOOP) {
            ctxt->disableSAX = 2; /* really stop parser */
        } else {
            /* Report at least one fatal error. */
            if (ctxt->nbErrors >= XML_MAX_ERRORS &&
                (level < XML_ERR_FATAL || ctxt->wellFormed == 0))
                return;

            if (level == XML_ERR_FATAL && ctxt->recovery == 0)
                ctxt->disableSAX = 1;
        }

        if (level == XML_ERR_FATAL)
            ctxt->wellFormed = 0;
        ctxt->errNo = code;
        ctxt->nbErrors += 1;
    }

    if (((ctxt->options & XML_PARSE_NOERROR) == 0) &&
        ((level != XML_ERR_WARNING) ||
         ((ctxt->options & XML_PARSE_NOWARNING) == 0))) {
        if (ctxt->errorHandler) {
            schannel = ctxt->errorHandler;
            data = ctxt->errorCtxt;
        } else if ((ctxt->sax->initialized == XML_SAX2_MAGIC) &&
            (ctxt->sax->serror != NULL)) {
            schannel = ctxt->sax->serror;
            data = ctxt->userData;
        } else if ((domain == XML_FROM_VALID) || (domain == XML_FROM_DTD)) {
            if (level == XML_ERR_WARNING)
                channel = ctxt->vctxt.warning;
            else
                channel = ctxt->vctxt.error;
            data = ctxt->vctxt.userData;
        } else {
            if (level == XML_ERR_WARNING)
                channel = ctxt->sax->warning;
            else
                channel = ctxt->sax->error;
            data = ctxt->userData;
        }
    }

    if (ctxt->input != NULL) {
        xmlParserInputPtr input = ctxt->input;

        if ((input->filename == NULL) &&
            (ctxt->inputNr > 1)) {
            input = ctxt->inputTab[ctxt->inputNr - 2];
        }
        file = input->filename;
        line = input->line;
        col = input->col;
    }

    res = xmlVRaiseError(schannel, channel, data, ctxt, node, domain, code,
                         level, file, line, (const char *) str1,
                         (const char *) str2, (const char *) str3, int1, col,
                         msg, ap);

    if (res < 0) {
        xmlCtxtErrMemory(ctxt);
        return;
    }
}
```

该段是解析错误分发核心：若解析器已停止或已处于灾难性错误则直接返回；告警在 `nbWarnings >= 100` 后丢弃，否则递增计数。非告警路径中，`xmlIsCatastrophicError`、`XML_ERR_RESOURCE_LIMIT` 或 `XML_ERR_ENTITY_LOOP` 会把 `disableSAX` 置 2 以尽快停止；普通致命错误在 `nbErrors >= 100` 且级别低于致命或已不 well-formed 时丢弃，若为致命错误且 `recovery == 0` 则把 `disableSAX` 置 1；随后致命错误把 `wellFormed` 置 0，记录 `errNo` 并递增 `nbErrors`。输出前检查 `NOERROR` 与 `NOWARNING`；通道按“上下文结构化 `errorHandler` → SAX `serror` → DTD/VALID 域用 `vctxt` 的 warning/error → 否则 SAX warning/error”选择；定位时若当前输入无文件名且输入栈深度大于 1 则回退到上一层输入的文件名/行/列，最后调用 `xmlVRaiseError`，返回负值按内存错误处理。

## 二、XInclude 的文件加载、片段选择与处理选项

### 4. `xmlXIncludeParseFile` 的上下文复制与强制 `DTDLOAD`

原文件 `xinclude.c` L320-387：
```c
xmlXIncludeParseFile(xmlXIncludeCtxtPtr ctxt, const char *URL) {
    xmlDocPtr ret = NULL;
    xmlParserCtxtPtr pctxt;
    xmlParserInputPtr inputStream;

    xmlInitParser();

    pctxt = xmlNewParserCtxt();
    if (pctxt == NULL) {
	xmlXIncludeErrMemory(ctxt);
	return(NULL);
    }
    if (ctxt->errorHandler != NULL)
        xmlCtxtSetErrorHandler(pctxt, ctxt->errorHandler, ctxt->errorCtxt);
    if (ctxt->resourceLoader != NULL)
        xmlCtxtSetResourceLoader(pctxt, ctxt->resourceLoader,
                                 ctxt->resourceCtxt);

    /*
     * pass in the application data to the parser context.
     */
    pctxt->_private = ctxt->_private;

    /*
     * try to ensure that new documents included are actually
     * built with the same dictionary as the including document.
     */
    if ((ctxt->doc != NULL) && (ctxt->doc->dict != NULL)) {
       if (pctxt->dict != NULL)
            xmlDictFree(pctxt->dict);
	pctxt->dict = ctxt->doc->dict;
	xmlDictReference(pctxt->dict);
    }

    /*
     * We set DTDLOAD to make sure that ID attributes declared in
     * external DTDs are detected.
     */
    xmlCtxtUseOptions(pctxt, ctxt->parseFlags | XML_PARSE_DTDLOAD);

    inputStream = xmlLoadResource(pctxt, URL, NULL, XML_RESOURCE_XINCLUDE);
    if (inputStream == NULL)
        goto error;

    if (xmlCtxtPushInput(pctxt, inputStream) < 0) {
        xmlFreeInputStream(inputStream);
        goto error;
    }

    xmlParseDocument(pctxt);

    if (pctxt->wellFormed) {
        ret = pctxt->myDoc;
    }
    else {
        ret = NULL;
	if (pctxt->myDoc != NULL)
	    xmlFreeDoc(pctxt->myDoc);
        pctxt->myDoc = NULL;
    }

error:
    if (xmlCtxtIsCatastrophicError(pctxt))
        xmlXIncludeErr(ctxt, NULL, pctxt->errNo, "parser error", NULL);
    xmlFreeParserCtxt(pctxt);

    return(ret);
}
```

`xmlXIncludeParseFile` 为每个被包含 XML 文件新建解析上下文，并把 XInclude 上下文的错误处理与资源加载器复制过去；若主文档有字典则让新上下文共享同一字典并增加引用计数；并把 `_private` 透传。关键选项调用为 `xmlCtxtUseOptions(pctxt, ctxt->parseFlags | XML_PARSE_DTDLOAD)`，源码注释说明附加 `DTDLOAD` 是为了识别外部 DTD 声明的 ID 属性，因此无论调用方传入的 XInclude flags 是否含 `DTDLOAD`，这里都会附加。随后以 `XML_RESOURCE_XINCLUDE` 调用 `xmlLoadResource` 加载目标、压入输入并 `xmlParseDocument`，只有 `wellFormed` 为真才返回文档，否则释放并返回 NULL；灾难性错误还会通过 `xmlXIncludeErr` 上报。`NO_XXE` 若已在 `parseFlags` 中会一并传入，用于门控外部实体加载。

### 5. XInclude `href` 长度、`parse` 属性与片段处理

原文件 `xinclude.c` L433-479：
```c
    } else if (xmlStrlen(href) > XML_MAX_URI_LENGTH) {
        xmlXIncludeErr(ctxt, cur, XML_XINCLUDE_HREF_URI, "URI too long\n",
                       NULL);
        goto error;
    }

    parse = xmlXIncludeGetProp(ctxt, cur, XINCLUDE_PARSE);
    if (parse != NULL) {
	if (xmlStrEqual(parse, XINCLUDE_PARSE_XML))
	    xml = 1;
	else if (xmlStrEqual(parse, XINCLUDE_PARSE_TEXT))
	    xml = 0;
	else {
	    xmlXIncludeErr(ctxt, cur, XML_XINCLUDE_PARSE_VALUE,
	                   "invalid value %s for 'parse'\n", parse);
	    goto error;
	}
    }

    /*
     * Check the URL and remove any fragment identifier
     */
    res = xmlParseURISafe((const char *)href, &uri);
    if (uri == NULL) {
        if (res < 0)
            xmlXIncludeErrMemory(ctxt);
        else
            xmlXIncludeErr(ctxt, cur, XML_XINCLUDE_HREF_URI,
                           "invalid value href %s\n", href);
        goto error;
    }

    if (uri->fragment != NULL) {
        if (ctxt->legacy != 0) {
	    if (fragment == NULL) {
		fragment = (xmlChar *) uri->fragment;
	    } else {
		xmlFree(uri->fragment);
	    }
	} else {
	    xmlXIncludeErr(ctxt, cur, XML_XINCLUDE_FRAGMENT_ID,
       "Invalid fragment identifier in URI %s use the xpointer attribute\n",
                           href);
	    goto error;
	}
	uri->fragment = NULL;
    }
```

`href` 超过 `XML_MAX_URI_LENGTH`（2,000）时报 `XML_XINCLUDE_HREF_URI` 并失败；`parse` 属性只接受 `xml` 与 `text`，其他值报 `XML_XINCLUDE_PARSE_VALUE`。随后用 `xmlParseURISafe` 解析 URI，失败按错误类型报内存或无效 href；若 URI 带 fragment，在 legacy 模式（`ctxt->legacy != 0`）下把 fragment 保留到 `fragment` 变量（已有则释放当前），非 legacy 模式则直接报 `XML_XINCLUDE_FRAGMENT_ID` 并提示改用 `xpointer` 属性，最后清空 `uri->fragment`。这段体现了 XInclude 1.0 兼容模式与标准模式对 `#fragment` 的不同处理，也把 href 长度边界放在 URI 解析与资源加载之前。

### 6. `xmlXIncludeLoadDoc` 的缓存、循环检测与临时 `NOENT`

原文件 `xinclude.c` L1077-1118：
```c
    if ((url[0] == 0) || (url[0] == '#') ||
	((ctxt->doc != NULL) && (xmlStrEqual(url, ctxt->doc->URL)))) {
	doc = ctxt->doc;
        goto loaded;
    }

    /*
     * Prevent reloading the document twice.
     */
    for (i = 0; i < ctxt->urlNr; i++) {
	if (xmlStrEqual(url, ctxt->urlTab[i].url)) {
            if (ctxt->urlTab[i].expanding) {
                xmlXIncludeErr(ctxt, ref->elem, XML_XINCLUDE_RECURSION,
                               "inclusion loop detected\n", NULL);
                goto error;
            }
	    doc = ctxt->urlTab[i].doc;
            if (doc == NULL)
                goto error;
	    goto loaded;
	}
    }

    /*
     * Load it.
     */
#ifdef LIBXML_XPTR_ENABLED
    /*
     * If this is an XPointer evaluation, we want to assure that
     * all entities have been resolved prior to processing the
     * referenced document
     */
    saveFlags = ctxt->parseFlags;
    if (fragment != NULL) {	/* if this is an XPointer eval */
	ctxt->parseFlags |= XML_PARSE_NOENT;
    }
#endif

    doc = xmlXIncludeParseFile(ctxt, (const char *)url);
#ifdef LIBXML_XPTR_ENABLED
    ctxt->parseFlags = saveFlags;
#endif
```

加载文档前，空 URL、纯 `#` 片段或与当前文档 URL 相同者直接复用 `ctxt->doc` 并跳到 loaded；随后在 `urlTab` 中查找相同 URL：若该条目仍在展开中（`expanding`）则报 `XML_XINCLUDE_RECURSION` 的 `inclusion loop detected`，若已缓存文档则复用，缓存项文档为 NULL 则报错。未命中缓存时，在启用 XPointer 且存在 `fragment` 的路径中先保存 `ctxt->parseFlags`，临时或上 `XML_PARSE_NOENT`，调用 `xmlXIncludeParseFile` 加载后恢复原 flags。也就是说，只要走 XPointer 片段路径，被包含文档会被强制展开实体（若原 flags 已含 `NO_XXE` 则仍保留该位）；普通整文档包含则不附加这个临时 `NOENT`。

### 7. 被包含文档的递归展开与整文档深拷贝

原文件 `xinclude.c` L1181-1206：
```c
    cache->expanding = 1;
    xmlXIncludeRecurseDoc(ctxt, doc);
    /* urlTab might be reallocated. */
    cache = &ctxt->urlTab[cacheNr];
    cache->expanding = 0;

loaded:
    if (fragment == NULL) {
        xmlNodePtr root;

        root = xmlDocGetRootElement(doc);
        if (root == NULL) {
            xmlXIncludeErr(ctxt, ref->elem, XML_ERR_INTERNAL_ERROR,
                           "document without root\n", NULL);
            goto error;
        }

        ref->inc = xmlDocCopyNode(root, ctxt->doc, 1);
        if (ref->inc == NULL) {
            xmlXIncludeErrMemory(ctxt);
            goto error;
        }

        if (ref->base != NULL)
            xmlXIncludeBaseFixup(ctxt, root, ref->inc, ref->base);
    }
```

文档加载后，代码把对应缓存项的 `expanding` 置 1，调用 `xmlXIncludeRecurseDoc(ctxt, doc)` 递归处理被包含文档中的 XInclude，完成后重新取缓存指针（注释提醒 `urlTab` 可能重分配）并把 `expanding` 清 0。进入 `loaded` 后，没有 fragment 的整文档包含先调用 `xmlDocGetRootElement(doc)`，无根元素时报 `XML_ERR_INTERNAL_ERROR` 的 `document without root`；随后以 `xmlDocCopyNode(root, ctxt->doc, 1)` 做扩展复制（深拷贝），若引用配置了 `ref->base` 则调用 `xmlXIncludeBaseFixup` 调整基址。复制发生在目标文档中，因此被包含文档的根元素及其子树会并入包含者，而 `expanding` 标志负责在递归时阻止环。

### 8. XPointer 求值、节点类型限制与流式模式拒绝

原文件 `xinclude.c` L1216-1315：
```c
        if (ctxt->isStream && doc == ctxt->doc) {
	    xmlXIncludeErr(ctxt, ref->elem, XML_XINCLUDE_XPTR_FAILED,
			   "XPointer expressions not allowed in streaming"
                           " mode\n", NULL);
            goto error;
        }

        if (ctxt->xpctxt == NULL) {
            ctxt->xpctxt = xmlXPathNewContext(doc);
            if (ctxt->xpctxt == NULL) {
                xmlXIncludeErrMemory(ctxt);
                goto error;
            }
            if (ctxt->errorHandler != NULL)
                xmlXPathSetErrorHandler(ctxt->xpctxt, ctxt->errorHandler,
                                        ctxt->errorCtxt);
#ifdef FUZZING_BUILD_MODE_UNSAFE_FOR_PRODUCTION
            ctxt->xpctxt->opLimit = 100000;
#endif
        } else {
            ctxt->xpctxt->doc = doc;
        }
	xptr = xmlXPtrEval(fragment, ctxt->xpctxt);
	if (ctxt->xpctxt->lastError.code != XML_ERR_OK) {
            if (ctxt->xpctxt->lastError.code == XML_ERR_NO_MEMORY)
                xmlXIncludeErrMemory(ctxt);
            else
                xmlXIncludeErr(ctxt, ref->elem, XML_XINCLUDE_XPTR_FAILED,
                               "XPointer evaluation failed: #%s\n",
                               fragment);
            goto error;
	}
        if (xptr == NULL)
            goto done;
	switch (xptr->type) {
	    case XPATH_UNDEFINED:
	    case XPATH_BOOLEAN:
	    case XPATH_NUMBER:
	    case XPATH_STRING:
	    case XPATH_USERS:
	    case XPATH_XSLT_TREE:
		xmlXIncludeErr(ctxt, ref->elem, XML_XINCLUDE_XPTR_RESULT,
			       "XPointer is not a range: #%s\n",
			       fragment);
                xmlXPathFreeObject(xptr);
                goto error;
	    case XPATH_NODESET:
                break;

	}
	set = xptr->nodesetval;
	if (set != NULL) {
	    for (i = 0;i < set->nodeNr;i++) {
		if (set->nodeTab[i] == NULL) /* shouldn't happen */
		    continue;
		switch (set->nodeTab[i]->type) {
		    case XML_ELEMENT_NODE:
		    case XML_TEXT_NODE:
		    case XML_CDATA_SECTION_NODE:
		    case XML_ENTITY_REF_NODE:
		    case XML_ENTITY_NODE:
		    case XML_PI_NODE:
		    case XML_COMMENT_NODE:
		    case XML_DOCUMENT_NODE:
		    case XML_HTML_DOCUMENT_NODE:
			continue;

		    case XML_ATTRIBUTE_NODE:
			xmlXIncludeErr(ctxt, ref->elem,
			               XML_XINCLUDE_XPTR_RESULT,
				       "XPointer selects an attribute: #%s\n",
				       fragment);
			goto xptr_error;
		    case XML_NAMESPACE_DECL:
			xmlXIncludeErr(ctxt, ref->elem,
			               XML_XINCLUDE_XPTR_RESULT,
				       "XPointer selects a namespace: #%s\n",
				       fragment);
			goto xptr_error;
		    case XML_DOCUMENT_TYPE_NODE:
		    case XML_DOCUMENT_FRAG_NODE:
		    case XML_NOTATION_NODE:
		    case XML_DTD_NODE:
		    case XML_ELEMENT_DECL:
		    case XML_ATTRIBUTE_DECL:
		    case XML_ENTITY_DECL:
		    case XML_XINCLUDE_START:
		    case XML_XINCLUDE_END:
                        /* shouldn't happen */
			xmlXIncludeErr(ctxt, ref->elem,
			               XML_XINCLUDE_XPTR_RESULT,
				   "XPointer selects unexpected nodes: #%s\n",
				       fragment);
			goto xptr_error;
		}
	    }
	}
        ref->inc = xmlXIncludeCopyXPointer(ctxt, xptr, ref->base);
xptr_error:
        xmlXPathFreeObject(xptr);
```

片段路径中，若 XInclude 上下文处于流式模式且目标就是当前文档，会直接报 `XML_XINCLUDE_XPTR_FAILED` 的 `XPointer expressions not allowed in streaming mode`。随后惰性创建或复用 `xpctxt`，把目标文档赋给该 XPath 上下文，调用 `xmlXPtrEval(fragment, ctxt->xpctxt)`；求值错误会按内存或 `XML_XINCLUDE_XPTR_FAILED` 上报。结果类型只接受 `XPATH_NODESET`，其他类型报 `XPointer is not a range`；遍历节点集时允许元素、文本、CDATA、实体引用、实体、处理指令、注释、文档与 HTML 文档节点，属性与命名空间分别报错并清理，DTD/声明/包含标记等“不应出现”的节点类型也报 `XPointer selects unexpected nodes`。通过检查后调用 `xmlXIncludeCopyXPointer` 生成包含内容并释放 XPath 对象。模糊测试构建下还会给 `xpctxt->opLimit` 设 100000，普通构建不包含该限制。

### 9. `xmlXIncludeLoadTxt` 的文本包含加载

原文件 `xinclude.c` L1335-1415：
```c
xmlXIncludeLoadTxt(xmlXIncludeCtxtPtr ctxt, xmlXIncludeRefPtr ref) {
    xmlParserInputBufferPtr buf;
    xmlNodePtr node = NULL;
    const xmlChar *url = ref->URI;
    int i;
    int ret = -1;
    xmlChar *encoding = NULL;
    xmlCharEncodingHandlerPtr handler = NULL;
    xmlParserCtxtPtr pctxt = NULL;
    xmlParserInputPtr inputStream = NULL;
    int len;
    int res;
    const xmlChar *content;

    /*
     * Handling of references to the local document are done
     * directly through ctxt->doc.
     */
    if (url[0] == 0) {
	xmlXIncludeErr(ctxt, ref->elem, XML_XINCLUDE_TEXT_DOCUMENT,
		       "text serialization of document not available\n", NULL);
	goto error;
    }

    /*
     * Prevent reloading the document twice.
     */
    for (i = 0; i < ctxt->txtNr; i++) {
	if (xmlStrEqual(url, ctxt->txtTab[i].url)) {
            node = xmlNewDocText(ctxt->doc, ctxt->txtTab[i].text);
            if (node == NULL)
                xmlXIncludeErrMemory(ctxt);
	    goto loaded;
	}
    }

    /*
     * Try to get the encoding if available
     */
    if (ref->elem != NULL) {
	encoding = xmlXIncludeGetProp(ctxt, ref->elem, XINCLUDE_PARSE_ENCODING);
    }
    if (encoding != NULL) {
        xmlParserErrors code;

        code = xmlOpenCharEncodingHandler((const char *) encoding,
                                          /* output */ 0, &handler);

        if (code != XML_ERR_OK) {
            if (code == XML_ERR_NO_MEMORY) {
                xmlXIncludeErrMemory(ctxt);
            } else if (code == XML_ERR_UNSUPPORTED_ENCODING) {
                xmlXIncludeErr(ctxt, ref->elem, XML_XINCLUDE_UNKNOWN_ENCODING,
                               "encoding %s not supported\n", encoding);
                goto error;
            } else {
                xmlXIncludeErr(ctxt, ref->elem, code,
                               "unexpected error from iconv or ICU\n", NULL);
                goto error;
            }
        }
    }

    /*
     * Load it.
     */
    pctxt = xmlNewParserCtxt();
    if (pctxt == NULL) {
        xmlXIncludeErrMemory(ctxt);
        goto error;
    }
    if (ctxt->errorHandler != NULL)
        xmlCtxtSetErrorHandler(pctxt, ctxt->errorHandler, ctxt->errorCtxt);
    if (ctxt->resourceLoader != NULL)
        xmlCtxtSetResourceLoader(pctxt, ctxt->resourceLoader,
                                 ctxt->resourceCtxt);

    xmlCtxtUseOptions(pctxt, ctxt->parseFlags);

    inputStream = xmlLoadResource(pctxt, (const char*) url, NULL,
                                  XML_RESOURCE_XINCLUDE_TEXT);
```

文本包含路径中，空 URL 直接报 `XML_XINCLUDE_TEXT_DOCUMENT`；先在 `txtTab` 中按 URL 查找文本缓存，命中则用缓存文本创建文本节点并跳到 loaded。未命中时读取 `parse="text"` 元素的 `encoding` 属性，并调用 `xmlOpenCharEncodingHandler` 打开转换处理器，失败会按内存、不支持编码或 iconv/ICU 错误区分上报。随后新建解析上下文，复制错误处理与资源加载器，调用 `xmlCtxtUseOptions(pctxt, ctxt->parseFlags)`（与 `xmlXIncludeParseFile` 不同，不附加 `DTDLOAD`，也没有临时 `NOENT`），再以 `XML_RESOURCE_XINCLUDE_TEXT` 调用 `xmlLoadResource` 加载资源。文本模式按纯文本读取但同样经过资源加载器与解析 flags，因此 flags 中的 `NO_XXE` 或目录/加载器策略仍会影响资源访问路径。

### 10. XInclude 错误处理器、资源加载器与 flags 设置

原文件 `xinclude.c` L1985-2033：
```c
 * Register a callback function that will be called on errors and
 * warnings. If handler is NULL, the error handler will be deactivated.
 *
 * @since 2.13.0
 * @param ctxt  an XInclude processing context
 * @param handler  error handler
 * @param data  user data which will be passed to the handler
 */
void
xmlXIncludeSetErrorHandler(xmlXIncludeCtxt *ctxt,
                           xmlStructuredErrorFunc handler, void *data) {
    if (ctxt == NULL)
        return;
    ctxt->errorHandler = handler;
    ctxt->errorCtxt = data;
}

/**
 * Register a callback function that will be called to load included
 * documents.
 *
 * @since 2.14.0
 * @param ctxt  an XInclude processing context
 * @param loader  resource loader
 * @param data  user data which will be passed to the loader
 */
void
xmlXIncludeSetResourceLoader(xmlXIncludeCtxt *ctxt,
                             xmlResourceLoader loader, void *data) {
    if (ctxt == NULL)
        return;
    ctxt->resourceLoader = loader;
    ctxt->resourceCtxt = data;
}

/**
 * Set the flags used for further processing of XML resources.
 *
 * @param ctxt  an XInclude processing context
 * @param flags  a set of xmlParserOption used for parsing XML includes
 * @returns 0 in case of success and -1 in case of error.
 */
int
xmlXIncludeSetFlags(xmlXIncludeCtxt *ctxt, int flags) {
    if (ctxt == NULL)
        return(-1);
    ctxt->parseFlags = flags;
    return(0);
}
```

三个 setter 都以上下文非空为前提：`xmlXIncludeSetErrorHandler`（`@since 2.13.0`）直接保存结构化错误回调与数据，传 NULL 可停用；`xmlXIncludeSetResourceLoader`（`@since 2.14.0`）保存资源加载器回调与用户数据；`xmlXIncludeSetFlags` 把 flags 存入 `ctxt->parseFlags` 并返回 0，上下文为空返回 -1。setter 本身不校验 flags 组合，也不复制解析器上下文；这些设置会在后续 `xmlXIncludeParseFile`、`xmlXIncludeLoadTxt` 与递归文档解析中被读取。调用者若希望 XInclude 阶段阻断外部实体，必须确保传入的 flags 包含 `XML_PARSE_NO_XXE`，并且自定义资源加载器也执行相应策略。

### 11. `xmlXIncludeProcess*` 的标志传递与默认继承

原文件 `xinclude.c` L2094-2128：
```c
xmlXIncludeProcessFlagsData(xmlDoc *doc, int flags, void *data) {
    xmlNodePtr tree;

    if (doc == NULL)
	return(-1);
    tree = xmlDocGetRootElement(doc);
    if (tree == NULL)
	return(-1);
    return(xmlXIncludeProcessTreeFlagsData(tree, flags, data));
}

/**
 * Implement the XInclude substitution on the XML document `doc`
 *
 * @param doc  an XML document
 * @param flags  a set of xmlParserOption used for parsing XML includes
 * @returns 0 if no substitution were done, -1 if some processing failed
 *    or the number of substitutions done.
 */
int
xmlXIncludeProcessFlags(xmlDoc *doc, int flags) {
    return xmlXIncludeProcessFlagsData(doc, flags, NULL);
}

/**
 * Implement the XInclude substitution on the XML document `doc`
 *
 * @param doc  an XML document
 * @returns 0 if no substitution were done, -1 if some processing failed
 *    or the number of substitutions done.
 */
int
xmlXIncludeProcess(xmlDoc *doc) {
    return(xmlXIncludeProcessFlags(doc, doc ? doc->parseFlags : 0));
}
```

`xmlXIncludeProcessFlagsData` 要求 `doc` 与根元素都存在，否则返回 -1，然后把工作转给 `xmlXIncludeProcessTreeFlagsData(tree, flags, data)`；`xmlXIncludeProcessFlags` 只是以 `data = NULL` 转调前者的薄封装。`xmlXIncludeProcess(doc)` 则读取 `doc ? doc->parseFlags : 0` 并调用 `xmlXIncludeProcessFlags`。因此文档无参数处理时不是使用固定默认 flags，而是沿用文档解析时记录的 `parseFlags`；若主文档解析时设置了 `NO_XXE`、`DTDLOAD` 或 `NOENT`，这些位会进入 XInclude 处理，影响被包含文档与文本加载。静态上，若主文档解析 flags 未含 `NO_XXE`，无参数调用不会另行补上该保护。

## 三、错误格式化、旧式输出与错误状态

### 12. `xmlGenericErrorDefaultFunc` 与 `xmlSetGenericErrorFunc`

原文件 `error.c` L231-278：
```c
void
xmlGenericErrorDefaultFunc(void *ctx ATTRIBUTE_UNUSED, const char *msg, ...) {
    va_list args;

    if (xmlGenericErrorContext == NULL)
	xmlGenericErrorContext = (void *) stderr;

    va_start(args, msg);
    vfprintf((FILE *)xmlGenericErrorContext, msg, args);
    va_end(args);
}

/**
 * Set the thread-local "generic" handler and context for error
 * messages.
 *
 * @deprecated See #xmlSetStructuredErrorFunc for alternatives.
 *
 * If you only want to disable parser errors being printed to
 * stderr, use xmlParserOption XML_PARSE_NOERROR.
 *
 * The generic error handler will only receive fragments of
 * error messages which should be concatenated or printed to a
 * stream.
 *
 * If `handler` is NULL, use the built-in default handler which prints
 * to stderr.
 *
 * Since this is a thread-local setting, it's a good idea to reset
 * the error handler to its default value after collecting the
 * errors you're interested in. To get the original values, you
 * have to access xmlGenericError and xmlGenericErrorContext
 * directly, making this function kind of useless.
 *
 * For multi-threaded applications, this must be set separately for
 * each thread.
 *
 * @param ctx  the new error handling context
 * @param handler  the new handler function
 */
void
xmlSetGenericErrorFunc(void *ctx, xmlGenericErrorFunc handler) {
    xmlGenericErrorContext = ctx;
    if (handler != NULL)
	xmlGenericError = handler;
    else
	xmlGenericError = xmlGenericErrorDefaultFunc;
}
```

`xmlGenericErrorDefaultFunc` 在 `xmlGenericErrorContext` 为空时把上下文设为 `stderr`，再用 `vfprintf` 输出片段；这意味着通用错误回调收到的是可拼接的格式化片段而非完整单行。`xmlSetGenericErrorFunc`（注释已标记弃用并推荐 `xmlSetStructuredErrorFunc` 或按上下文处理器）设置线程局部的通用回调与上下文，`handler` 为 NULL 时恢复内置默认函数；注释提醒该设置是线程局部的，收集错误后应复位，且由于接口限制访问原始值的便利性有限。源码没有在此处做错误级别过滤，`XML_PARSE_NOERROR` 之类的开关位于解析器错误分发阶段。

### 13. `xmlSetStructuredErrorFunc` 的全局结构化回调

原文件 `error.c` L281-321：
```c
 * Set the thread-local "structured" handler and context for error
 * messages.
 *
 * @deprecated Use a per-context error handler.
 *
 * If you only want to disable parser errors being printed to
 * stderr, use xmlParserOption XML_PARSE_NOERROR.
 *
 * It's recommended to use the per-context error handlers instead:
 *
 * - #xmlCtxtSetErrorHandler (since 2.13.0)
 * - #xmlTextReaderSetStructuredErrorHandler
 * - #xmlXPathSetErrorHandler (since 2.13.0)
 * - #xmlXIncludeSetErrorHandler (since 2.13.0)
 * - #xmlSchemaSetParserStructuredErrors
 * - #xmlSchemaSetValidStructuredErrors
 * - #xmlRelaxNGSetParserStructuredErrors
 * - #xmlRelaxNGSetValidStructuredErrors
 *
 * If `handler` is NULL, the error handler is deactivated.
 *
 * The structured error handler takes precedence over "generic"
 * handlers, even per-context generic handlers.
 *
 * Since this is a thread-local setting, it's a good idea to reset
 * the error handler to its default value after collecting the
 * errors you're interested in. To get the original values, you
 * have to access xmlStructuredError and xmlStructuredErrorContext
 * directly, making this function kind of useless.
 *
 * For multi-threaded applications, this must be set separately for
 * each thread.
 *
 * @param ctx  the new error handling context
 * @param handler  the new handler function
 */
void
xmlSetStructuredErrorFunc(void *ctx, xmlStructuredErrorFunc handler) {
    xmlStructuredErrorContext = ctx;
    xmlStructuredError = handler;
}
```

`xmlSetStructuredErrorFunc`（同样标记弃用）设置线程局部的结构化错误回调与上下文，并直接把 `xmlStructuredError = handler`；传 NULL 即停用。注释列出更推荐的按上下文 API，包括 `xmlCtxtSetErrorHandler`、`xmlTextReaderSetStructuredErrorHandler`、`xmlXPathSetErrorHandler`、`xmlXIncludeSetErrorHandler` 及 Schema、RelaxNG 的解析/校验结构化错误接口，并明确结构化处理器优先于通用处理器，甚至优先于上下文级通用处理器。对观测而言，能否收到结构化错误取决于调用方选择哪一层通道；仅安装通用回调可能拿不到被结构化处理器截走的错误。

### 14. `xmlFormatError` 的文件、行号与节点前缀

原文件 `error.c` L412-473：
```c
void
xmlFormatError(const xmlError *err, xmlGenericErrorFunc channel, void *data)
{
    const char *message;
    const char *file;
    int line;
    int code;
    int domain;
    const xmlChar *name = NULL;
    xmlNodePtr node;
    xmlErrorLevel level;
    xmlParserCtxtPtr ctxt = NULL;
    xmlParserInputPtr input = NULL;
    xmlParserInputPtr cur = NULL;

    if ((err == NULL) || (channel == NULL))
        return;

    message = err->message;
    file = err->file;
    line = err->line;
    code = err->code;
    domain = err->domain;
    level = err->level;
    node = err->node;

    if (code == XML_ERR_OK)
        return;

    if ((domain == XML_FROM_PARSER) || (domain == XML_FROM_HTML) ||
        (domain == XML_FROM_DTD) || (domain == XML_FROM_NAMESPACE) ||
	(domain == XML_FROM_IO) || (domain == XML_FROM_VALID)) {
	ctxt = err->ctxt;
    }

    if ((node != NULL) && (node->type == XML_ELEMENT_NODE) &&
        (domain != XML_FROM_SCHEMASV))
        name = node->name;

    /*
     * Maintain the compatibility with the legacy error handling
     */
    if ((ctxt != NULL) && (ctxt->input != NULL)) {
        input = ctxt->input;
        if ((input->filename == NULL) &&
            (ctxt->inputNr > 1)) {
            cur = input;
            input = ctxt->inputTab[ctxt->inputNr - 2];
        }
        if (input->filename)
            channel(data, "%s:%d: ", input->filename, input->line);
        else if ((line != 0) && (domain == XML_FROM_PARSER))
            channel(data, "Entity: line %d: ", input->line);
    } else {
        if (file != NULL)
            channel(data, "%s:%d: ", file, line);
        else if ((line != 0) &&
	         ((domain == XML_FROM_PARSER) || (domain == XML_FROM_SCHEMASV)||
		  (domain == XML_FROM_SCHEMASP)||(domain == XML_FROM_DTD) ||
		  (domain == XML_FROM_RELAXNGP)||(domain == XML_FROM_RELAXNGV)))
            channel(data, "Entity: line %d: ", line);
    }
```

`xmlFormatError` 在错误对象或通道为空、或错误码为 `XML_ERR_OK` 时直接返回；仅当错误域属于解析器、HTML、DTD、命名空间、IO 或有效性时读取 `err->ctxt`，并把元素节点名限制在非 `XML_FROM_SCHEMASV` 域。输出位置前缀时，若上下文存在当前输入，则优先取当前输入，当前输入没有文件名且输入栈大于 1 时改用上一层输入（保存当前输入到 `cur` 供后续输出上下文）；有文件名输出 `文件名:行号: `，无文件名且解析器域且行号非零时输出 `Entity: line 行号: `。若没有上下文输入，则按 `err->file` 输出 `文件:行号: `，或在特定域（解析器、Schema 校验/解析、DTD、RelaxNG 解析/校验）且行号非零时输出 `Entity: line 行号: `。这一层只决定位置前缀，级别与消息正文由后续逻辑输出。

### 15. `xmlFormatError` 的级别前缀与消息换行

原文件 `error.c` L551-575：
```c
    switch (level) {
        case XML_ERR_NONE:
            channel(data, ": ");
            break;
        case XML_ERR_WARNING:
            channel(data, "warning : ");
            break;
        case XML_ERR_ERROR:
            channel(data, "error : ");
            break;
        case XML_ERR_FATAL:
            channel(data, "error : ");
            break;
    }
    if (message != NULL) {
        int len;
	len = xmlStrlen((const xmlChar *) message);
	if ((len > 0) && (message[len - 1] != '\n'))
	    channel(data, "%s\n", message);
	else
	    channel(data, "%s", message);
    } else {
        channel(data, "%s\n", "No error message provided");
    }

```

级别前缀按枚举值分派：`XML_ERR_NONE` 输出 `: `，`XML_ERR_WARNING` 输出 `warning : `，`XML_ERR_ERROR` 与 `XML_ERR_FATAL` 都输出 `error : `。随后若 `message` 非空，按 `xmlStrlen` 计算长度，末字符不是换行时以 `%s\n` 补充换行，否则原样输出；`message` 为空时输出固定文本 `No error message provided` 并换行。静态观测上，仅凭格式化文本前缀无法区分 `ERROR` 与 `FATAL`，因为二者共享同一前缀；要区分严重级别必须使用结构化错误对象的 `level` 字段，或依赖调用方自定义的结构化回调。

### 16. `xmlVFormatLegacyError` 的旧式错误输出

原文件 `error.c` L790-824：
```c
static void
xmlVFormatLegacyError(void *ctx, const char *level,
                      const char *fmt, va_list ap) {
    xmlParserCtxtPtr ctxt = (xmlParserCtxtPtr) ctx;
    xmlParserInputPtr input = NULL;
    xmlParserInputPtr cur = NULL;
    xmlChar *str = NULL;

    if (ctxt != NULL) {
	input = ctxt->input;
	if ((input != NULL) && (input->filename == NULL) &&
	    (ctxt->inputNr > 1)) {
	    cur = input;
	    input = ctxt->inputTab[ctxt->inputNr - 2];
	}
	xmlParserPrintFileInfo(input);
    }

    xmlGenericError(xmlGenericErrorContext, "%s: ", level);

    xmlStrVASPrintf(&str, MAX_ERR_MSG_SIZE, fmt, ap);
    if (str != NULL) {
        xmlGenericError(xmlGenericErrorContext, "%s", (char *) str);
	xmlFree(str);
    }

    if (ctxt != NULL) {
	xmlParserPrintFileContext(input);
	if (cur != NULL) {
	    xmlParserPrintFileInfo(cur);
	    xmlGenericError(xmlGenericErrorContext, "\n");
	    xmlParserPrintFileContext(cur);
	}
    }
}
```

旧式格式化辅助函数在上下文非空时定位输入：当前输入无文件名且输入栈大于 1 时改用上一层输入并保留 `cur`，先调用 `xmlParserPrintFileInfo(input)` 输出文件/行信息；随后直接使用全局 `xmlGenericError(xmlGenericErrorContext, ...)` 输出 `level: `，并用 `xmlStrVASPrintf` 在 `MAX_ERR_MSG_SIZE` 限制下格式化消息（分配成功即输出并释放）。最后在上下文非空时调用 `xmlParserPrintFileContext(input)` 打印出错行上下文；若此前换到了上一层输入（`cur` 非空），还再次打印 `cur` 的文件信息和行上下文并补换行。该路径使用的是全局通用回调而非按上下文的结构化回调，且消息长度受固定上限约束，与 `xmlFormatError` 的输出结构不同。

### 17. 最后错误查询与错误状态复位

原文件 `error.c` L934-980：
```c
const xmlError *
xmlGetLastError(void)
{
    const xmlError *error = xmlGetLastErrorInternal();

    if (error->code == XML_ERR_OK)
        return(NULL);
    return(error);
}

/**
 * Reset the error to success.
 *
 * @param err  pointer to the error
 */
void
xmlResetError(xmlError *err)
{
    if (err == NULL)
        return;
    if (err->code == XML_ERR_OK)
        return;
    if (err->message != NULL)
        xmlFree(err->message);
    if (err->file != NULL)
        xmlFree(err->file);
    if (err->str1 != NULL)
        xmlFree(err->str1);
    if (err->str2 != NULL)
        xmlFree(err->str2);
    if (err->str3 != NULL)
        xmlFree(err->str3);
    memset(err, 0, sizeof(xmlError));
    err->code = XML_ERR_OK;
}

/**
 * Reset the last error to success.
 */
void
xmlResetLastError(void)
{
    xmlError *error = xmlGetLastErrorInternal();

    if (error->code != XML_ERR_OK)
        xmlResetError(error);
}
```

`xmlGetLastError` 读取线程局部最后错误对象，错误码为 `XML_ERR_OK` 时返回 NULL，否则返回只读指针。`xmlResetError` 对空指针或已是 `XML_ERR_OK` 的对象直接返回，否则释放 `message`、`file`、`str1`、`str2`、`str3`，用 `memset` 清零整个结构并把 `code` 设为 `XML_ERR_OK`。`xmlResetLastError` 在当前最后错误非 OK 时调用 `xmlResetError`。由于 `xmlGetLastError` 与 `xmlResetLastError` 操作的是线程局部状态，而解析器还可通过 per-context 错误回调保存自己的错误；分析日志或错误残留时需要区分线程最后错误与上下文错误，不能把一次失败后的读取结果无条件归因于紧邻的上一次调用。

## 四、树节点引用、拷贝与序列化输出边界

### 18. `xmlNodeListGetStringInternal` 的节点内容拼接与实体引用处理

原文件 `tree.c` L1296-1353：
```c
xmlChar *
xmlNodeListGetStringInternal(const xmlNode *node, int escape, int flags) {
    xmlBufPtr buf;
    xmlChar *ret;

    if (node == NULL)
        return(xmlStrdup(BAD_CAST ""));

    if ((escape == 0) &&
        ((node->type == XML_TEXT_NODE) ||
         (node->type == XML_CDATA_SECTION_NODE)) &&
        (node->next == NULL)) {
        if (node->content == NULL)
            return(xmlStrdup(BAD_CAST ""));
        return(xmlStrdup(node->content));
    }

    buf = xmlBufCreate(50);
    if (buf == NULL)
        return(NULL);

    while (node != NULL) {
        if ((node->type == XML_TEXT_NODE) ||
            (node->type == XML_CDATA_SECTION_NODE)) {
            if (node->content != NULL) {
                if (escape == 0) {
                    xmlBufCat(buf, node->content);
                } else {
                    xmlChar *encoded;

                    encoded = xmlEscapeText(node->content, flags);
                    if (encoded == NULL)
                        goto error;
                    xmlBufCat(buf, encoded);
                    xmlFree(encoded);
                }
            }
        } else if (node->type == XML_ENTITY_REF_NODE) {
            if (escape == 0) {
                xmlBufGetNodeContent(buf, node);
            } else {
                xmlBufAdd(buf, BAD_CAST "&", 1);
                xmlBufCat(buf, node->name);
                xmlBufAdd(buf, BAD_CAST ";", 1);
            }
        }

        node = node->next;
    }

    ret = xmlBufDetach(buf);
    xmlBufFree(buf);
    return(ret);

error:
    xmlBufFree(buf);
    return(NULL);
}
```

该内部函数从节点链表重建字符串：节点为空时返回空串；若 `escape == 0` 且链表只有一个文本或 CDATA 节点，直接返回其 `content` 的副本。一般路径创建 50 字节初始缓冲并按 `next` 遍历：文本与 CDATA 在 `escape == 0` 时直接拼接内容，否则调用 `xmlEscapeText(node->content, flags)` 后再拼接；`XML_ENTITY_REF_NODE` 在 `escape == 0` 时调用 `xmlBufGetNodeContent(buf, node)` 展开实体内容，在 `escape != 0` 时拼成 `&`、节点名与 `;`；其他节点类型被跳过。结束后 `xmlBufDetach` 返回字符串，内存失败时释放缓冲返回 NULL。静态上，即使解析时未启用 `NOENT`，以 `escape == 0` 提取树节点文本也可能把实体引用节点的实体内容取出来，而 `escape != 0` 则保留引用形式。

### 19. `xmlNewCharRef` 与 `xmlNewReference` 的实体引用节点构造

原文件 `tree.c` L2174-2258：
```c
xmlNode *
xmlNewCharRef(xmlDoc *doc, const xmlChar *name) {
    xmlChar *copy;

    if (name == NULL)
        return(NULL);

    if (name[0] == '&') {
        int len;
        name++;
	len = xmlStrlen(name);
	if (name[len - 1] == ';')
	    copy = xmlStrndup(name, len - 1);
	else
	    copy = xmlStrndup(name, len);
    } else
	copy = xmlStrdup(name);
    if (copy == NULL)
        return(NULL);

    return(xmlNewEntityRef(doc, copy));
}

/**
 * Create a new entity reference node, linking the result with the
 * entity in `doc` if found.
 *
 * Entity names like `&entity;` are handled as well.
 *
 * @param doc  the target document (optional)
 * @param name  the entity name
 * @returns a pointer to the new node object or NULL if arguments are
 * invalid or a memory allocation failed.
 */
xmlNode *
xmlNewReference(const xmlDoc *doc, const xmlChar *name) {
    xmlNodePtr cur;
    xmlEntityPtr ent;

    if (name == NULL)
        return(NULL);

    /*
     * Allocate a new node and fill the fields.
     */
    cur = (xmlNodePtr) xmlMalloc(sizeof(xmlNode));
    if (cur == NULL)
	return(NULL);
    memset(cur, 0, sizeof(xmlNode));
    cur->type = XML_ENTITY_REF_NODE;

    cur->doc = (xmlDoc *)doc;
    if (name[0] == '&') {
        int len;
        name++;
	len = xmlStrlen(name);
	if (name[len - 1] == ';')
	    cur->name = xmlStrndup(name, len - 1);
	else
	    cur->name = xmlStrndup(name, len);
    } else
	cur->name = xmlStrdup(name);
    if (cur->name == NULL)
        goto error;

    ent = xmlGetDocEntity(doc, cur->name);
    if (ent != NULL) {
	cur->content = ent->content;
	/*
	 * The parent pointer in entity is a DTD pointer and thus is NOT
	 * updated.  Not sure if this is 100% correct.
	 *  -George
	 */
	cur->children = (xmlNodePtr) ent;
	cur->last = (xmlNodePtr) ent;
    }

    if ((xmlRegisterCallbacks) && (xmlRegisterNodeDefaultValue))
	xmlRegisterNodeDefaultValue(cur);
    return(cur);

error:
    xmlFreeNode(cur);
    return(NULL);
}
```

`xmlNewCharRef` 负责构造字符/实体引用节点：若名称以 `&` 开头则跳过首字符，并在末字符为 `;` 时去掉结尾分号，复制名称后转调 `xmlNewEntityRef`。`xmlNewReference` 直接分配并清零 `xmlNode`，类型设为 `XML_ENTITY_REF_NODE`，对名称做同样的 `&` 与 `;` 规范化；随后调用 `xmlGetDocEntity(doc, cur->name)` 查找实体，找到时把 `cur->content` 指向 `ent->content`、`children`/`last` 指向实体对象（源码注释说明未更新实体中的父指针）。未找到实体时仍返回名字已设置的引用节点；最后按需调用节点注册回调，内存失败清理返回 NULL。实体引用的树节点可以通过 `children` 指回实体定义，因此序列化与内容提取必须区分“保留引用”和“展开内容”。

### 20. `xmlCopyNode` 与 `xmlDocCopyNode` 的浅拷贝/深拷贝包装

原文件 `tree.c` L4145-4175：
```c
xmlNode *
xmlCopyNode(xmlNode *node, int extended) {
    xmlNodePtr ret;

    ret = xmlStaticCopyNode(node, NULL, NULL, extended);
    return(ret);
}

/**
 * Copy a node into another document.
 *
 * If `extended` is 0, make a shallow copy.
 *
 * If `extended` is 1, make a deep copy (properties, namespaces
 * and children when applicable).
 *
 * If `extended` is 2, make a shallow copy including properties and
 * namespaces of elements.
 *
 * @param node  the node
 * @param doc  the document
 * @param extended  mode of operation
 * @returns the copied node or NULL if a memory allocation failed.
 */
xmlNode *
xmlDocCopyNode(xmlNode *node, xmlDoc *doc, int extended) {
    xmlNodePtr ret;

    ret = xmlStaticCopyNode(node, doc, NULL, extended);
    return(ret);
}
```

两个函数都把实际工作交给 `xmlStaticCopyNode`：`xmlCopyNode` 以 `doc = NULL` 调用，`xmlDocCopyNode` 指定目标文档 `doc`。注释说明 `extended` 的三种模式：0 为浅拷贝；1 为深拷贝（含属性、命名空间及适用的子节点）；2 为包含元素属性与命名空间的浅拷贝。它们是 XInclude 整文档复制等路径使用的树拷贝入口；跨文档复制时节点所属文档与命名空间处理由 `xmlStaticCopyNode` 完成，本段未展示其内部，不能仅据此推断属性值、实体引用或内存失败的所有处理细节。

### 21. `xmlSaveToFd` 的保存上下文与输出缓冲创建

原文件 `xmlsave.c` L1830-1844：
```c
xmlSaveCtxt *
xmlSaveToFd(int fd, const char *encoding, int options)
{
    xmlSaveCtxtPtr ret;

    ret = xmlNewSaveCtxt(encoding, options);
    if (ret == NULL) return(NULL);
    ret->buf = xmlOutputBufferCreateFd(fd, ret->handler);
    if (ret->buf == NULL) {
        xmlCharEncCloseFunc(ret->handler);
	xmlFreeSaveCtxt(ret);
	return(NULL);
    }
    return(ret);
}
```

`xmlSaveToFd` 先调用 `xmlNewSaveCtxt(encoding, options)` 创建保存上下文，失败返回 NULL；随后以该 fd 和上下文的编码处理器创建 `xmlOutputBuffer`。若输出缓冲创建失败，则关闭编码处理器、释放保存上下文并返回 NULL。它说明保存 API 把编码转换与输出缓冲分开持有，并在失败路径负责释放编码处理器；但本段不展示 `xmlNewSaveCtxt` 对空编码的默认值、文件描述符所有权或写入错误如何传播，需结合后续保存与关闭流程理解。

### 22. `xmlSaveDoc` 与 `xmlSaveTree` 的输出分派

原文件 `xmlsave.c` L1957-1998：
```c
long
xmlSaveDoc(xmlSaveCtxt *ctxt, xmlDoc *doc)
{
    long ret = 0;

    if ((ctxt == NULL) || (doc == NULL)) return(-1);
    if (xmlSaveDocInternal(ctxt, doc, ctxt->encoding) < 0)
        return(-1);
    return(ret);
}

/**
 * Serialize a subtree starting.
 *
 * If the save context has no encoding, uses UTF-8.
 *
 * @param ctxt  a document saving context
 * @param cur  the root of the subtree to save
 * @returns 0 on success or -1 in case of error.
 */
long
xmlSaveTree(xmlSaveCtxt *ctxt, xmlNode *cur)
{
    long ret = 0;

    if ((ctxt == NULL) || (cur == NULL)) return(-1);
#ifdef LIBXML_HTML_ENABLED
    if (ctxt->options & XML_SAVE_XHTML) {
        xhtmlNodeDumpOutput(ctxt, cur);
        return(ret);
    }
    if (((cur->type != XML_NAMESPACE_DECL) && (cur->doc != NULL) &&
         (cur->doc->type == XML_HTML_DOCUMENT_NODE) &&
         ((ctxt->options & XML_SAVE_AS_XML) == 0)) ||
        (ctxt->options & XML_SAVE_AS_HTML)) {
	htmlNodeDumpOutputInternal(ctxt, cur);
	return(ret);
    }
#endif
    xmlNodeDumpOutputInternal(ctxt, cur);
    return(ret);
}
```

`xmlSaveDoc` 在上下文或文档为空时返回 -1，否则调用 `xmlSaveDocInternal(ctxt, doc, ctxt->encoding)`，内部返回负值时同样返回 -1，成功返回 0。`xmlSaveTree` 检查上下文与节点非空后按选项分派：启用 HTML 支持且设置 `XML_SAVE_XHTML` 时调用 `xhtmlNodeDumpOutput`；节点不是命名空间声明、所属文档为 HTML 文档且未强制 `XML_SAVE_AS_XML`，或显式设置 `XML_SAVE_AS_HTML` 时调用 HTML 输出；其余调用 `xmlNodeDumpOutputInternal`。两个输出函数在分派后都返回 0，而 `xmlNodeDumpOutputInternal` 的返回类型为 void；输出缓冲错误是否延后到关闭/刷出阶段才能发现，本段未体现，未运行验证。

### 23. `xmlNodeDumpOutput` 的缩进层级、编码默认与 XHTML 判定

原文件 `xmlsave.c` L2331-2379：
```c
void
xmlNodeDumpOutput(xmlOutputBuffer *buf, xmlDoc *doc, xmlNode *cur,
                  int level, int format, const char *encoding)
{
    xmlSaveCtxt ctxt;
    int options;
#ifdef LIBXML_HTML_ENABLED
    xmlDtdPtr dtd;
    int is_xhtml = 0;
#endif

    (void) doc;

    xmlInitParser();

    if ((buf == NULL) || (cur == NULL)) return;

    if (level < 0)
        level = 0;
    else if (level > 100)
        level = 100;

    if (encoding == NULL)
        encoding = "UTF-8";

    memset(&ctxt, 0, sizeof(ctxt));
    ctxt.buf = buf;
    ctxt.level = level;
    ctxt.encoding = (const xmlChar *) encoding;

    options = XML_SAVE_AS_XML;
    if (format)
        options |= XML_SAVE_FORMAT;
    xmlSaveCtxtInit(&ctxt, options);

#ifdef LIBXML_HTML_ENABLED
    dtd = xmlGetIntSubset(doc);
    if (dtd != NULL) {
	is_xhtml = xmlIsXHTML(dtd->SystemID, dtd->ExternalID);
	if (is_xhtml < 0)
	    is_xhtml = 0;
    }

    if (is_xhtml)
        xhtmlNodeDumpOutput(&ctxt, cur);
    else
#endif
        xmlNodeDumpOutputInternal(&ctxt, cur);
}
```

`xmlNodeDumpOutput` 先初始化解析器，缓冲或节点为空则返回；把 `level` 限制在 0～100，`encoding` 为空时默认 `UTF-8`。随后在栈上清零一个 `xmlSaveCtxt`，填入输出缓冲、层级与编码，初始选项为 `XML_SAVE_AS_XML`，`format` 非零时或上 `XML_SAVE_FORMAT`，并调用 `xmlSaveCtxtInit`。启用 HTML 支持时，它通过 `xmlGetIntSubset(doc)` 取内部 DTD，再以 SystemID/ExternalID 调用 `xmlIsXHTML` 判断是否 XHTML（负值按 0 处理），命中则走 `xhtmlNodeDumpOutput`，否则走 `xmlNodeDumpOutputInternal`。该函数只负责输出上下文准备与序列化模式选择；实体引用、字符转义与属性输出的具体逻辑位于内部输出函数，本段未节选。

## 静态观察与未执行声明

- 本篇静态阅读显示：默认解析上限由头文件常量与错误计数、实体放大检查共同构成；XInclude 的 XML 文件解析会强制附加 `DTDLOAD`，XPointer 片段路径会临时附加 `NOENT`，文本包含沿用原 flags，而无参数 `xmlXIncludeProcess` 继承文档 `parseFlags`；错误格式化中 `ERROR` 与 `FATAL` 文本前缀相同，旧式路径使用全局通用回调；树层可在提取内容时展开实体引用，保存层默认 UTF-8 并区分 XML/HTML/XHTML 输出。以上结论均未安装、未编译、未执行、未实测。
