# 拆解注释 02：命名空间、解析初始化与 mXSS 边界

本篇围绕 DOMPurify 标签 `3.5.2`（解引用提交 `cca1200842c1ceaa4c427ae82a7059f558c60213`，提交日期 2026-12-20）的命名空间常量、三个命名空间校验函数、`_initDocument`、畸形节点与危险节点判定，以及 `test/test-suite.js` 中的 mXSS、集成点、无嵌入标签与 DOM 节点输入回归，节选 24 处上游源码与测试文本逐段说明。所有行号对应归档根 `上游原文/dompurify-3.5.2/` 下的仓库相对路径，代码块按 1-based 闭区间逐行抽取。全部内容为静态阅读，未安装、未编译、未启动或执行 DOMPurify、DOMParser、浏览器、测试或依赖，未运行任何解析或清洗测试，结论未执行、未实测。

## 一、命名空间常量、集成点与合法切换

### 1. 三类命名空间与默认允许集合

原文件 `src/purify.ts` L625-648：
```
  const MATHML_NAMESPACE = 'http://www.w3.org/1998/Math/MathML';
  const SVG_NAMESPACE = 'http://www.w3.org/2000/svg';
  const HTML_NAMESPACE = 'http://www.w3.org/1999/xhtml';
  /* Document namespace */
  let NAMESPACE = HTML_NAMESPACE;

  /* Allowed XHTML+XML namespaces */
  let ALLOWED_NAMESPACES = null;
  const DEFAULT_ALLOWED_NAMESPACES = addToSet(
    {},
    [MATHML_NAMESPACE, SVG_NAMESPACE, HTML_NAMESPACE],
    stringToString
  );

  /* Read-only defaults, shared across parses */
  const DEFAULT_MATHML_TEXT_INTEGRATION_POINTS = freeze(
    addToSet({}, ['mi', 'mo', 'mn', 'ms', 'mtext'])
  );
  let MATHML_TEXT_INTEGRATION_POINTS = null;

  const DEFAULT_HTML_INTEGRATION_POINTS = freeze(
    addToSet({}, ['annotation-xml'])
  );
  let HTML_INTEGRATION_POINTS = null;
```

代码固定 MathML、SVG、HTML 三个命名空间字符串，`DEFAULT_ALLOWED_NAMESPACES` 默认只放行这三者；`DEFAULT_MATHML_TEXT_INTEGRATION_POINTS` 包含 `mi`、`mo`、`mn`、`ms`、`mtext`，`DEFAULT_HTML_INTEGRATION_POINTS` 包含 `annotation-xml`。在 HTML 解析规则中，这些位置是外来内容与 HTML 解析模式互相切换的合法边界，后续三个命名空间函数和配置覆盖都围绕这两个集合展开。

### 2. 自定义元素默认表与跨命名空间元素

原文件 `src/purify.ts` L650-662：
```
  const DEFAULT_CUSTOM_ELEMENT_HANDLING = freeze(create(null));

  // Certain elements are allowed in both SVG and HTML
  // namespace. We need to specify them explicitly
  // so that they don't get erroneously deleted from
  // HTML namespace.
  const COMMON_SVG_AND_HTML_ELEMENTS = addToSet({}, [
    'title',
    'style',
    'font',
    'a',
    'script',
  ]);
```

`DEFAULT_CUSTOM_ELEMENT_HANDLING` 是冻结的空无原型对象，代表默认拒绝所有自定义元素；`COMMON_SVG_AND_HTML_ELEMENTS` 列出 `title`、`style`、`font`、`a`、`script` 五个名称。这些标签同时存在于 SVG 与 HTML 的规范集合中，`_checkHtmlNamespace` 需要在拒绝 SVG 专属标签时对它们开例外，避免把 HTML 命名空间下的正常同名标签误删。

### 3. 完整 SVG 与 MathML 标签全集

原文件 `src/purify.ts` L1000-1016：
```
  const ALL_SVG_TAGS = addToSet({}, [
    ...TAGS.svg,
    ...TAGS.svgFilters,
    ...TAGS.svgDisallowed,
  ]);
  const ALL_MATHML_TAGS = addToSet({}, [
    ...TAGS.mathMl,
    ...TAGS.mathMlDisallowed,
  ]);

  /**
   * Namespace rules for an element in the SVG namespace.
   *
   * @param tagName the element's lowercase tag name
   * @param parentNamespace the (possibly simulated) parent's namespace
   * @param parentTagName the parent's lowercase tag name
   * @returns true if a spec-compliant parser could produce this element
```

`ALL_SVG_TAGS` 合并 `TAGS.svg`、`TAGS.svgFilters` 与 `TAGS.svgDisallowed`，`ALL_MATHML_TAGS` 合并 `TAGS.mathMl` 与 `TAGS.mathMlDisallowed`。命名空间检查要看某个标签是否属于 SVG/MathML 规范，而不是只看它当前是否在允许列表中；否则，白名单未放行的规范标签被放进外来命名空间时，会被误认为“不是 SVG 元素”而漏过。

### 4. SVG 命名空间的合法进入路径

原文件 `src/purify.ts` L1018-1044：
```
  const _checkSvgNamespace = function (
    tagName: string,
    parentNamespace: string | null,
    parentTagName: string
  ): boolean {
    // The only way to switch from HTML namespace to SVG
    // is via <svg>. If it happens via any other tag, then
    // it should be killed.
    if (parentNamespace === HTML_NAMESPACE) {
      return tagName === 'svg';
    }

    // The only way to switch from MathML to SVG is via <svg>
    // if the parent is either <annotation-xml> or a MathML
    // text integration point.
    if (parentNamespace === MATHML_NAMESPACE) {
      return (
        tagName === 'svg' &&
        (parentTagName === 'annotation-xml' ||
          MATHML_TEXT_INTEGRATION_POINTS[parentTagName])
      );
    }

    // We only allow elements that are defined in SVG
    // spec. All others are disallowed in SVG namespace.
    return Boolean(ALL_SVG_TAGS[tagName]);
  };
```

`_checkSvgNamespace` 要求：从 HTML 命名空间进入 SVG 只能经 `<svg>`；从 MathML 命名空间进入 SVG 时，父元素必须是 `annotation-xml` 或 MathML 文本集成点，且当前标签仍是 `svg`；父节点已在 SVG 命名空间时，只允许 `ALL_SVG_TAGS` 中列出的名称。函数接收的是已小写归一的标签名、父命名空间和父标签名，返回规范解析器是否可能产生该元素。

### 5. MathML 命名空间的合法进入路径

原文件 `src/purify.ts` L1054-1075：
```
  const _checkMathMlNamespace = function (
    tagName: string,
    parentNamespace: string | null,
    parentTagName: string
  ): boolean {
    // The only way to switch from HTML namespace to MathML
    // is via <math>. If it happens via any other tag, then
    // it should be killed.
    if (parentNamespace === HTML_NAMESPACE) {
      return tagName === 'math';
    }

    // The only way to switch from SVG to MathML is via
    // <math> and HTML integration points
    if (parentNamespace === SVG_NAMESPACE) {
      return tagName === 'math' && HTML_INTEGRATION_POINTS[parentTagName];
    }

    // We only allow elements that are defined in MathML
    // spec. All others are disallowed in MathML namespace.
    return Boolean(ALL_MATHML_TAGS[tagName]);
  };
```

`_checkMathMlNamespace` 规定：HTML 命名空间下只能通过 `<math>` 进入 MathML；SVG 命名空间下只能经过 HTML 集成点（默认 `annotation-xml`）里的 `<math>` 进入；在 MathML 内部则只允许 `ALL_MATHML_TAGS` 中的名称。与 SVG 判断相比，SVG 到 MathML 的切换必须借助父节点显式积分点，避免任意嵌套把非 MathML 元素误解释为 MathML 内容。

### 6. HTML 命名空间的返回路径与专属标签隔离

原文件 `src/purify.ts` L1085-1113：
```
  const _checkHtmlNamespace = function (
    tagName: string,
    parentNamespace: string | null,
    parentTagName: string
  ): boolean {
    // The only way to switch from SVG to HTML is via
    // HTML integration points, and from MathML to HTML
    // is via MathML text integration points
    if (
      parentNamespace === SVG_NAMESPACE &&
      !HTML_INTEGRATION_POINTS[parentTagName]
    ) {
      return false;
    }

    if (
      parentNamespace === MATHML_NAMESPACE &&
      !MATHML_TEXT_INTEGRATION_POINTS[parentTagName]
    ) {
      return false;
    }

    // We disallow tags that are specific for MathML
    // or SVG and should never appear in HTML namespace
    return (
      !ALL_MATHML_TAGS[tagName] &&
      (COMMON_SVG_AND_HTML_ELEMENTS[tagName] || !ALL_SVG_TAGS[tagName])
    );
  };
```

`_checkHtmlNamespace` 在父节点为 SVG 或 MathML 命名空间时，要求父标签分别是 HTML 集成点或 MathML 文本集成点，否则不允许子节点回到 HTML 命名空间；同时它拒绝属于 MathML 或 SVG 专属（不在 `COMMON_SVG_AND_HTML_ELEMENTS` 中）的标签名出现在 HTML 命名空间。这条规则专门拦截由 DOM API 构造出的“命名空间错配”节点，例如 HTML 命名空间下带 `<svg>` 或 MathML 标签名的元素。

### 7. 命名空间总入口与父节点模拟

原文件 `src/purify.ts` L1121-1156：
```
  const _checkValidNamespace = function (element: Element): boolean {
    /* Cached getters only: a live node may carry own-property overrides of
       tagName or namespaceURI (GHSA-x4vx-rjvf-j5p4). */
    const elementNamespace = _readNamespaceURI(element);
    const tagName = stringToLowerCase(_readNodeName(element));

    // A missing parent (JSDOM inside shadow DOM) or a non-element parent
    // (DocumentFragment, ShadowRoot, Document) is simulated as a <template>
    // in the configured namespace, as before.
    const parentNode = getParentNode(element);
    let parentNamespace: string | null = NAMESPACE;
    let parentTagName = 'template';
    if (parentNode && _readNodeType(parentNode) === NODE_TYPE.element) {
      parentNamespace = _readNamespaceURI(parentNode);
      parentTagName = stringToLowerCase(_readNodeName(parentNode));
    }

    if (!ALLOWED_NAMESPACES[elementNamespace]) {
      return false;
    }

    if (elementNamespace === SVG_NAMESPACE) {
      return _checkSvgNamespace(tagName, parentNamespace, parentTagName);
    }

    if (elementNamespace === MATHML_NAMESPACE) {
      return _checkMathMlNamespace(tagName, parentNamespace, parentTagName);
    }

    if (elementNamespace === HTML_NAMESPACE) {
      return _checkHtmlNamespace(tagName, parentNamespace, parentTagName);
    }

    // An allowed custom namespace is only valid in XHTML and XML documents
    return PARSER_MEDIA_TYPE === 'application/xhtml+xml';
  };
```

`_checkValidNamespace` 用缓存 getter `_readNamespaceURI` 与 `_readNodeName` 读取元素真实命名空间和标签名，防止活动节点自有属性覆盖输出伪造结果。缺失父节点（如 jsdom 的 Shadow DOM 内）或父节点不是 Element 时，父命名空间取 `NAMESPACE`、父标签名模拟为 `template`；接着要求元素命名空间在 `ALLOWED_NAMESPACES` 中，再按 SVG、MathML、HTML 分派到对应函数。属于允许但自定义的命名空间只在 `PARSER_MEDIA_TYPE === 'application/xhtml+xml'` 时通过。

## 二、解析器初始化、节点迭代与表格重排

### 8. FORCE_BODY、前导空白与 XHTML 包装

原文件 `src/purify.ts` L1327-1359：
```
  const _initDocument = function (dirty: string): Document {
    /* Create a HTML document */
    let doc = null;
    let leadingWhitespace = null;

    if (FORCE_BODY) {
      dirty = '<remove></remove>' + dirty;
    } else {
      /* If FORCE_BODY isn't used, leading whitespace needs to be preserved manually */
      const matches = stringMatch(dirty, EXPRESSIONS.LEADING_WHITESPACE);
      leadingWhitespace = matches && matches[0];
    }

    if (
      PARSER_MEDIA_TYPE === 'application/xhtml+xml' &&
      NAMESPACE === HTML_NAMESPACE
    ) {
      // Root of XHTML doc must contain xmlns declaration (see https://www.w3.org/TR/xhtml1/normative.html#strict)
      dirty =
        '<html xmlns="http://www.w3.org/1999/xhtml"><head></head><body>' +
        dirty +
        '</body></html>';
    }

    const dirtyPayload = trustedTypesPolicy ? _createTrustedHTML(dirty) : dirty;
    /*
     * Use the DOMParser API by default, fallback later if needs be
     * DOMParser not work for svg when has multiple root element.
     */
    if (NAMESPACE === HTML_NAMESPACE) {
      try {
        doc = new DOMParser().parseFromString(dirtyPayload, PARSER_MEDIA_TYPE);
      } catch (_) {}
```

`_initDocument` 在 `FORCE_BODY` 开启时在输入前插入 `<remove></remove>` 标记，把内容锚定到 body，否则用 `LEADING_WHITESPACE` 正则记录并稍后手动补回前导空白。XHTML 解析且命名空间为 HTML 时，自动包裹含 `xmlns` 的 `<html><head></head><body>` 根结构以满足严格 XML 要求；若存在活动 Trusted Types 策略，先对脏字符串调用 `_createTrustedHTML`，再在 HTML 命名空间尝试 `new DOMParser().parseFromString(...)`。

### 9. 非 HTML 命名空间回退与返回根节点

原文件 `src/purify.ts` L1360-1395：
```
    }

    /* No DOMParser result, or a namespace it cannot parse into: build the
       document ourselves */
    if (!doc || !doc.documentElement) {
      doc = implementation.createDocument(NAMESPACE, 'template', null);
      try {
        doc.documentElement.innerHTML = dirtyPayload;
      } catch (_) {
        // Syntax error if dirtyPayload is invalid xml
      }
    }

    const body = doc.body || doc.documentElement;

    if (FORCE_BODY) {
      _removeForceBodyMarker(body);
    }

    if (dirty && leadingWhitespace) {
      body.insertBefore(
        document.createTextNode(leadingWhitespace),
        body.childNodes[0] || null
      );
    }

    /* Work on whole document or just its body */
    if (NAMESPACE === HTML_NAMESPACE) {
      return getElementsByTagName.call(
        doc,
        WHOLE_DOCUMENT ? 'html' : 'body'
      )[0];
    }

    return WHOLE_DOCUMENT ? doc.documentElement : body;
  };
```

当 DOMParser 失败或结果没有 `documentElement`（例如自定义命名空间或多根 SVG 片段）时，代码用 `implementation.createDocument(NAMESPACE, 'template', null)` 自建文档，并把脏内容写入该元素的 `innerHTML`，解析异常被捕获。随后移除 `FORCE_BODY` 标记、补回前导空白；HTML 命名空间下按 `WHOLE_DOCUMENT` 返回 `html` 或 `body` 元素，其他命名空间则返回 `documentElement` 或 `body`。

### 10. 表格内容重排预处理

原文件 `src/purify.ts` L1493-1532：
```
  const _fosterTableContent = function (root: Element): void {
    if (PARSER_MEDIA_TYPE === 'application/xhtml+xml') {
      return;
    }

    const structures = root.querySelectorAll?.(TABLE_STRUCTURE);
    if (!structures || structures.length === 0) {
      return;
    }

    arrayForEach(structures, (structure: Element) => {
      arrayForEach(arraySlice(getChildNodes(structure)), (child: Node) => {
        const nodeType = _readNodeType(child);
        const misplaced =
          nodeType === NODE_TYPE.text
            ? regExpTest(EXPRESSIONS.NON_WHITESPACE, (child as Text).data)
            : nodeType === NODE_TYPE.element &&
              !TABLE_CONTENT[stringToLowerCase(_readNodeName(child))];
        if (!misplaced) {
          return;
        }

        let table: Node | null = structure;
        while (table && stringToLowerCase(_readNodeName(table)) !== 'table') {
          table = table === root ? null : getParentNode(table);
        }

        const tableParent =
          table && table !== root ? getParentNode(table) : null;
        if (tableParent) {
          try {
            // eslint-disable-next-line unicorn/prefer-modern-dom-apis
            tableParent.insertBefore(child, table);
          } catch (_) {
            /* Clobbered parent: leave the node where it is */
          }
        }
      });
    });
  };
```

`_fosterTableContent` 只对 HTML 解析模式生效。它查询 `table,tbody,thead,tfoot,tr,colgroup` 等表格结构，把结构下不是合法表格内容（`TABLE_CONTENT` 之外的元素或含非空白的文本节点）的节点提升到最近 `<table>` 之前，与 HTML 解析器 foster parenting 行为对齐。注释说明，若不预先重排，树在再次解析时节点顺序会变化并可能把原本不相邻的文本拼成模板表达式；异常捕获分支则承认被遮蔽的父节点可能使提升失败。

### 11. NodeIterator 过滤器标志

原文件 `src/purify.ts` L1406-1422：
```
  const _createNodeIterator = function (
    root: Node,
    characterDataOnly = false
  ): NodeIterator {
    const doc = getOwnerDocument ? getOwnerDocument(root) : root.ownerDocument;
    return createNodeIterator.call(
      doc || root,
      root,
      // eslint-disable-next-line no-bitwise
      (characterDataOnly ? 0 : NodeFilter.SHOW_ELEMENT) |
        NodeFilter.SHOW_COMMENT |
        NodeFilter.SHOW_TEXT |
        NodeFilter.SHOW_PROCESSING_INSTRUCTION |
        NodeFilter.SHOW_CDATA_SECTION,
      null
    );
  };
```

`_createNodeIterator` 先通过缓存的 `getOwnerDocument` 取根节点的所有者文档，避免名为 `ownerDocument` 的表单子控件遮蔽直接属性读取导致创建失败；再调用文档的 `createNodeIterator`，过滤器包含 `SHOW_ELEMENT`、`SHOW_COMMENT`、`SHOW_TEXT`、`SHOW_PROCESSING_INSTRUCTION` 与 `SHOW_CDATA_SECTION`，`characterDataOnly` 为真时去掉元素标志。这决定主遍历会看到哪些节点类型，也解释了为什么注释与处理指令必须在元素清洗之外单独判断。

## 三、畸形元素、危险节点与清洗顺序

### 12. 解析器无法生成的元素形态

原文件 `src/purify.ts` L1772-1799：
```
  const _isMalformedElement = function (
    currentNode: any,
    tagName: string
  ): boolean {
    const isVoid = Boolean(VOID_ELEMENTS[tagName]);
    const literal = Boolean(LITERAL_TEXT_ELEMENTS[tagName]);
    if (!isVoid && !literal && !ESCAPABLE_TEXT_ELEMENTS[tagName]) {
      return false;
    }

    if (_readNamespaceURI(currentNode) !== HTML_NAMESPACE) {
      return false;
    }

    if (isVoid) {
      return currentNode.hasChildNodes();
    }

    if (_isNode(currentNode.firstElementChild)) {
      return true;
    }

    return (
      literal &&
      typeof currentNode.textContent === 'string' &&
      regExpTest(EXPRESSIONS.ELEMENT_MARKUP_PROBE, currentNode.textContent)
    );
  };
```

`_isMalformedElement` 仅检查 HTML 命名空间中的元素：若是空元素（`VOID_ELEMENTS`）却有子节点即判为畸形；若带 `firstElementChild` 则判为畸形（针对 `textarea`、`title` 与字面文本元素不应有元素子节点）；对于字面文本元素，还用 `ELEMENT_MARKUP_PROBE` 检查 `textContent` 是否包含 `<` 后接 `/`、单词字符或感叹号的类标签片段。函数特意读取 `textContent`，因为 XML 文档会把 `innerHTML` 中的 `<` 转义。

### 13. 与白名单无关的结构性危险判定

原文件 `src/purify.ts` L1813-1858：
```
  const _isUnsafeNode = function (
    currentNode: any,
    tagName: string,
    nodeType: number,
    root: Node
  ): boolean {
    /* Detect mXSS attempts abusing namespace confusion. The body below the
       walk root is exempt: its text serializes escaped, and its children
       are checked one by one, as for a body walk root. */
    if (
      SAFE_FOR_XML &&
      nodeType === NODE_TYPE.element &&
      !(tagName === 'body' && getParentNode(currentNode) === root) &&
      currentNode.hasChildNodes() &&
      !_isNode(currentNode.firstElementChild) &&
      regExpTest(EXPRESSIONS.ELEMENT_MARKUP_PROBE, currentNode.textContent) &&
      regExpTest(EXPRESSIONS.ELEMENT_MARKUP_PROBE, currentNode.innerHTML)
    ) {
      return true;
    }

    /* Elements in a state the parser never produces */
    if (
      SAFE_FOR_XML &&
      nodeType === NODE_TYPE.element &&
      _isMalformedElement(currentNode, tagName)
    ) {
      return true;
    }

    /* Remove any occurrence of processing instructions */
    if (nodeType === NODE_TYPE.processingInstruction) {
      return true;
    }

    /* Remove any kind of possibly harmful comments */
    if (
      SAFE_FOR_XML &&
      nodeType === NODE_TYPE.comment &&
      regExpTest(EXPRESSIONS.COMMENT_UNSAFE, currentNode.data)
    ) {
      return true;
    }

    return false;
  };
```

`_isUnsafeNode` 按固定顺序执行四类判定：第一，`SAFE_FOR_XML` 下，若元素有子节点、没有元素子节点、且 `textContent` 与 `innerHTML` 都触发 `ELEMENT_MARKUP_PROBE`，视为命名空间混淆型 mXSS（根的直接 `body` 子节点例外，因为其文本会转义、子节点逐一检查）；第二，`_isMalformedElement` 成立；第三，任何处理指令一律移除；第四，`SAFE_FOR_XML` 下注释数据匹配 `COMMENT_UNSAFE` 一律移除。注释强调检查顺序是承载语义的，调用方只负责按返回值移除节点。

### 14. 元素清洗中的钩子、白名单与命名空间顺序

原文件 `src/purify.ts` L2018-2069：
```
    /* Now let's check the element's type and name */
    const tagName = transformCaseFunc(_readNodeName(currentNode));
    const nodeType = _readNodeType(currentNode);

    /* The hook gets ALLOWED_TAGS by reference; fork it off a shared binding
       first, so widening stays scoped to this call. */
    ALLOWED_TAGS = _forkSharedAllowlist(
      hooks.uponSanitizeElement,
      ALLOWED_TAGS,
      DEFAULT_ALLOWED_TAGS,
      SET_CONFIG_ALLOWED_TAGS
    );

    /* Execute a hook if present */
    _executeHooks(hooks.uponSanitizeElement, currentNode, {
      tagName,
      allowedTags: ALLOWED_TAGS,
    });

    /* The uponSanitizeElement hook may have detached the node, exactly as
       above (see _handleHookDetachedNode for the full rationale). */
    if (_handleHookDetachedNode(currentNode, root)) {
      return true;
    }

    /* Remove mXSS vectors, processing instructions and risky comments */
    if (_isUnsafeNode(currentNode, tagName, nodeType, root)) {
      _forceRemove(currentNode);
      return true;
    }

    /* Remove element if anything forbids its presence. A custom element kept
       by _sanitizeDisallowedNode continues like any allowed element:
       namespace check, then afterSanitizeElements (GHSA-c2j3-45gr-mqc4).
       Custom elements exist in HTML only, so a kept name in SVG or MathML
       is removed there. */
    if (
      (FORBID_TAGS[tagName] ||
        (!ALLOWED_TAGS[tagName] &&
          !(extraTagCheck && extraTagCheck(tagName)))) &&
      _sanitizeDisallowedNode(currentNode, tagName, root)
    ) {
      return true;
    }

    /* Check whether element has a valid namespace. nodeType comes from the
       cached getter, which also holds for foreign-realm nodes
       (GHSA-hpcv-96wg-7vj8). */
    if (nodeType === NODE_TYPE.element && !_checkValidNamespace(currentNode)) {
      _forceRemove(currentNode);
      return true;
    }
```

`_sanitizeElements` 先记录访问、执行 `beforeSanitizeElements` 并检查节点是否被钩子断开；随后检查 `_isClobbered`，用缓存 getter 读标签名与节点类型，在交给 `uponSanitizeElement` 之前按需 `_forkSharedAllowlist` 复制 `ALLOWED_TAGS`，并再次检查钩子断开。之后依次执行 `_isUnsafeNode`、禁止标签/不在白名单且 `extraTagCheck` 未放行的 `_sanitizeDisallowedNode`（其中自定义元素有机会保留）、以及 `_checkValidNamespace`。因此 `FORBID_TAGS` 与结构性危险判定都先于命名空间放行。

### 15. 回退标签 mXSS、模板清洗与元素钩子收尾

原文件 `src/purify.ts` L2071-2099：
```
    /* Make sure that older browsers don't get fallback-tag mXSS */
    if (
      (tagName === 'noscript' ||
        tagName === 'noembed' ||
        tagName === 'noframes') &&
      regExpTest(EXPRESSIONS.FALLBACK_TAG_CLOSE, currentNode.innerHTML)
    ) {
      _forceRemove(currentNode);
      return true;
    }

    /* Sanitize element content to be template-safe */
    if (SAFE_FOR_TEMPLATES && nodeType === NODE_TYPE.text) {
      const text = currentNode.textContent;
      const content = _stripTemplateExpressions(text);

      if (text !== content) {
        arrayPush(DOMPurify.removed, { element: currentNode.cloneNode() });
        currentNode.textContent = content;
      }
    }

    /* Execute a hook if present */
    _executeHooks(hooks.afterSanitizeElements, currentNode, null);

    /* A node detached by this hook is not visited again, so report it as
       removed. */
    return _handleHookDetachedNode(currentNode, root);
  };
```

对 `noscript`、`noembed`、`noframes`，代码用 `FALLBACK_TAG_CLOSE` 检查 `innerHTML` 是否含其自身的结束标签形态，命中即强制移除，以规避旧浏览器的回退标签 mXSS。随后在 `SAFE_FOR_TEMPLATES` 下替换文本节点的模板表达式并记录移除项，执行 `afterSanitizeElements`，最后再次检查钩子是否把当前节点断开并作为已移除返回。

## 四、mXSS、集成点与 DOM 节点输入的回归测试

### 16. 标记探针、注释风险、回退关闭与属性逃逸正则

原文件 `src/regexp.ts` L27-38：
```
export const ELEMENT_MARKUP_PROBE = seal(/<[/\w!]/g);
export const COMMENT_MARKUP_PROBE = seal(/<[/\w]/g);
// Comment data the HTML serializer writes but the parser ends early, or that
// holds markup: a leading ">" or "->", "-->", "--!>", a trailing "<!-"
export const COMMENT_UNSAFE = seal(/<[/\w]|^-?>|--!?>|<!-$/g);
export const FALLBACK_TAG_CLOSE = seal(/<\/no(script|embed|frames)/i);
export const SELF_CLOSING_TAG = seal(/\/>/i);
// Comment closers and raw-text end tags inside an attribute value
export const ATTR_VALUE_BREAKOUT = seal(
  /((--!?|])>)|<\/(style|script|title|xmp|textarea|noscript|iframe|noembed|noframes)/i
);
export const LEADING_WHITESPACE = seal(/^[\r\n\t ]+/);
```

`ELEMENT_MARKUP_PROBE` 匹配 `<` 后接 `/`、单词字符或 `!`；`COMMENT_MARKUP_PROBE` 匹配 `<` 后接 `/` 或单词字符；`COMMENT_UNSAFE` 覆盖含标记片段的注释、以 `>` 或 `->` 开头、包含 `-->`/`--!>` 或结尾为 `<!-` 的注释数据。`FALLBACK_TAG_CLOSE` 匹配 `</noscript`、`</noembed`、`</noframes` 形态，`SELF_CLOSING_TAG` 匹配属性值中的 `/>`，`ATTR_VALUE_BREAKOUT` 覆盖属性值里的注释闭合与原始文本结束标签，`LEADING_WHITESPACE` 用于保留前导换行和空格。

### 17. 已知外来内容命名空间强制测试

原文件 `test/test-suite.js` L5043-5101：
```
    QUnit.test(
      'namespaces are enforced for known foreign content',
      (assert) => {
        const tests = [
          {
            test: '<svg><desc><canvas></canvas><textarea></textarea></desc></svg>',
            expected: [
              '<svg><desc></desc></svg>',
              '<svg xmlns="http://www.w3.org/2000/svg"><desc></desc></svg>',
              '<svg xmlns="http://www.w3.org/2000/svg" />',
            ],
          },
          {
            test: '<svg><canvas></canvas><textarea></textarea></svg>',
            expected: [
              '<svg></svg>',
              '<svg xmlns="http://www.w3.org/2000/svg" />',
            ],
          },
          {
            test: '<math><canvas></canvas><textarea></textarea></math>',
            expected: ['<math></math>'],
          },
          {
            test: '<math><mi><canvas></canvas><textarea></textarea></mi></math>',
            expected: [
              '<math><mi><canvas></canvas><textarea></textarea></mi></math>',
              '<math></math>',
            ],
          },
          {
            test: '<svg><math></math><title><math></math></title></svg>',
            expected: [
              '<svg><title></title></svg>',
              '<svg xmlns="http://www.w3.org/2000/svg" />',
              '<svg xmlns="http://www.w3.org/2000/svg"><title></title></svg>',
            ],
          },
          {
            test: '<math><svg></svg><mi><svg></svg></mi></math>',
            expected: [
              '<math><mi><svg></svg></mi></math>',
              '<math><mi><svg xmlns="http://www.w3.org/2000/svg" /></mi></math>',
              '<math></math>',
            ],
          },
          {
            test: '<form><math><mi><mglyph></form><form>',
            expected: [
              '<form><math><mi><mglyph></mglyph></mi></math></form>',
              '<form><math></math></form>',
            ],
          },
        ];
        tests.forEach((t) =>
          assert.contains(DOMPurify.sanitize(t.test), t.expected)
        );
      }
    );
```

测试在「namespaces are enforced for known foreign content」名下给出七组输入与多个可接受输出：例如 SVG 内的 `desc` 中放 `canvas`/`textarea`、MathML 内的 `mi` 中放普通 HTML 元素、SVG 内嵌 `math`、`math` 内嵌 `svg` 等。断言使用 `assert.contains`，允许多种浏览器序列化结果，但共同目标是只有符合命名空间切换规则的内容才能保留，其余标签被清理。

### 18. 自定义 XML 命名空间允许列表测试

原文件 `test/test-suite.js` L5161-5230：
```
          {
            // Single custom NS at root.
            test:
              '<library xmlns="http://www.ibm.com/library"><name>Library 1</name>' +
              '<dirty onload="alert()" /></library>',
            config: {
              ALLOWED_NAMESPACES: ['http://www.ibm.com/library'],
              ALLOWED_TAGS: ['#text', 'library', 'name'],
              KEEP_CONTENT: false,
              PARSER_MEDIA_TYPE: 'application/xhtml+xml',
            },
            expected:
              '<library xmlns="http://www.ibm.com/library"><name>Library 1</name></library>',
          },
          {
            // Custom NS at sub-node; root keeps default HTML NS.
            test:
              '<city><library xmlns="http://www.ibm.com/library"><name>Library 1</name>' +
              '<dirty onload="alert()" /></library></city>',
            config: {
              ALLOWED_NAMESPACES: [
                'http://www.w3.org/1999/xhtml',
                'http://www.ibm.com/library',
              ],
              ALLOWED_TAGS: ['#text', 'city', 'library', 'name'],
              KEEP_CONTENT: false,
              PARSER_MEDIA_TYPE: 'application/xhtml+xml',
            },
            expected:
              '<city xmlns="http://www.w3.org/1999/xhtml"><library xmlns="http://www.ibm.com/library"><name>Library 1</name></library></city>',
          },
          {
            // Multiple namespaces with prefixes, only one allow-listed.
            test:
              '<library xmlns="http://www.ibm.com/library" xmlns:bk="urn:loc.gov:books">' +
              '<bk:name>Library 1</bk:name><dirty onload="alert()" /></library>',
            config: {
              ALLOWED_NAMESPACES: ['http://www.ibm.com/library'],
              ALLOWED_TAGS: ['library', 'bk:name'],
              KEEP_CONTENT: false,
              PARSER_MEDIA_TYPE: 'application/xhtml+xml',
            },
            expected: [
              '<library xmlns="http://www.ibm.com/library"/>',
              '<library xmlns="http://www.ibm.com/library" />',
            ],
          },
          {
            // Multiple allow-listed namespaces.
            test:
              '<library xmlns="http://www.ibm.com/library" xmlns:bk="urn:loc.gov:books" ' +
              'xmlns:m="http://schemas.microsoft.com/ado/2007/08/dataservices/metadata">' +
              '<bk:name>Library 1<m:properties>Other Properties</m:properties></bk:name>' +
              '<dirty onload="alert()" /></library>',
            config: {
              ALLOWED_NAMESPACES: [
                'http://www.ibm.com/library',
                'urn:loc.gov:books',
                'http://schemas.microsoft.com/ado/2007/08/dataservices/metadata',
              ],
              ALLOWED_TAGS: ['#text', 'library', 'bk:name', 'm:properties'],
              KEEP_CONTENT: false,
              PARSER_MEDIA_TYPE: 'application/xhtml+xml',
            },
            expected:
              '<library xmlns="http://www.ibm.com/library">' +
              '<bk:name xmlns:bk="urn:loc.gov:books">Library 1' +
              '<m:properties xmlns:m="http://schemas.microsoft.com/ado/2007/08/dataservices/metadata">Other Properties</m:properties>' +
              '</bk:name></library>',
          },
```

这组 `ALLOWED_NAMESPACES` 测试在 `application/xhtml+xml` 下检查自定义命名空间：默认配置清空自定义 XML 结果；把 `http://www.ibm.com/library` 加入允许列表后，根或子节点中使用该命名空间的 `library`、`name` 能保留，带事件的 `dirty` 被去除；多命名空间与前缀场景要求只放行配置中列出的命名空间，未列入的 `urn:loc.gov:books` 内容被删除。

### 19. Chrome 77 风格 mXSS 与合法 HTML 保留

原文件 `test/test-suite.js` L6845-6888：
```
    QUnit.test(
      'Chrome 77+ SVG/HTML mXSS round-trip is neutralised',
      (assert) => {
        // Variants pulled from the original Chrome 77 disclosure thread.
        // Each is an mXSS primitive that the parser used to "fix" into
        // script execution on re-insertion.
        const dirty =
          '<svg></p><style><a id="</style><img src=1 onerror=alert(1)>"></svg>';
        const clean = DOMPurify.sanitize(dirty);
        assert.ok(
          clean.indexOf('<img') === -1 || clean.indexOf('onerror') === -1,
          'mXSS payload neutralised: ' + clean
        );
      }
    );

    QUnit.test(
      'less-aggressive mXSS handling preserves valid HTML (#369)',
      (assert) => {
        // Issue #369: an earlier defensive measure removed too much,
        // breaking legitimate inputs. Confirm the de-escalation kept
        // valid markup intact while still blocking the script.
        assert.equal(
          DOMPurify.sanitize('<p>Hello<b> World</b></p>'),
          '<p>Hello<b> World</b></p>'
        );
        // Plain MathML without HTML void elements: round-trips intact.
        // (Note: <br> inside <math> is foster-parented OUT of foreign
        // content by the HTML parser itself, before DOMPurify sees it.
        // We use <mn>/<mi>/<mo> here to stay in foreign content.)
        assert.equal(
          DOMPurify.sanitize('<a><math><mi>x</mi></math></a>'),
          '<a><math><mi>x</mi></math></a>'
        );
        // But the dangerous variant is still neutralised:
        const xss =
          '<math><mtext><table><mglyph><style><img src onerror=alert(1)>';
        const clean = DOMPurify.sanitize(xss);
        assert.ok(
          clean.indexOf('<img') === -1 || clean.indexOf('onerror') === -1,
          'mXSS variant still neutralised: ' + clean
        );
      }
    );
```

第一项回归使用 `<svg></p><style><a id="...">` 变形载荷，断言清理结果不能同时保留 `<img` 与事件处理器。第二项回归记录 issue #369 后的折中：普通段落与 `<a><math><mi>x</mi></math></a>` 应原样保留，而 `<math><mtext><table><mglyph><style>` 形态的 mXSS 变体仍必须失去 `<img` 或 `onerror` 之一。测试展示了“不要过度删除正常标记”与“阻断变异向量”的平衡。

### 20. MathML 与 SVG 集成点加 xmp

原文件 `test/test-suite.js` L6890-6913：
```
    QUnit.test('text-integration-points: math + xmp', (assert) => {
      // <math> with <annotation-xml encoding="text/html"> is a
      // text-integration-point: its children are parsed as HTML even
      // though they live inside foreign content. <xmp> is another
      // legacy text-only element. Both must be parsed in the right
      // mode to avoid mXSS via misnesting.
      const xss =
        '<math><annotation-xml encoding="text/html"><xmp><img src=x onerror=alert(1)></xmp></annotation-xml></math>';
      const clean = DOMPurify.sanitize(xss);
      assert.ok(
        clean.indexOf('onerror') === -1,
        'no onerror survived integration-point parsing: ' + clean
      );
    });

    QUnit.test('text-integration-points: svg + xmp', (assert) => {
      const xss =
        '<svg><foreignobject><xmp><img src=x onerror=alert(1)></xmp></foreignobject></svg>';
      const clean = DOMPurify.sanitize(xss);
      assert.ok(
        clean.indexOf('onerror') === -1,
        'no onerror survived integration-point parsing: ' + clean
      );
    });
```

两组测试分别把 `<xmp><img src=x onerror=alert(1)></xmp>` 放进 `<math><annotation-xml encoding="text/html">` 与 `<svg><foreignobject>` 中，验证集成点内部的重新解析不会让事件处理器幸存。测试只断言结果不含 `onerror`，不固定具体序列化字符串，适配不同引擎对集成点与旧式纯文本元素的解析差异。

### 21. noscript 与 noembed 的解析差分

原文件 `test/test-suite.js` L6937-6960：
```
    QUnit.test(
      'noscript content is not parsed when scripting is disabled',
      (assert) => {
        // In server-side rendering / jsdom, scripting is disabled so the
        // contents of <noscript> are parsed as HTML, not as text. That
        // introduced a bypass where attackers wrapped payloads in noscript.
        const dirty =
          '<noscript><p title="</noscript><img src=x onerror=alert(1)>">';
        const clean = DOMPurify.sanitize(dirty);
        assert.ok(
          clean.indexOf('onerror') === -1,
          'noscript bypass neutralised: ' + clean
        );
      }
    );

    QUnit.test('noembed content is not parsed as raw HTML', (assert) => {
      const dirty = '<noembed><img src=x onerror=alert(1)></noembed>';
      const clean = DOMPurify.sanitize(dirty);
      assert.ok(
        clean.indexOf('onerror') === -1,
        'noembed bypass neutralised: ' + clean
      );
    });
```

`noscript` 测试针对服务端渲染或 jsdom 禁用脚本时把其内容按 HTML 而不是文本解析的差异，构造 `title` 属性中夹带 `</noscript><img onerror>` 的载荷；`noembed` 测试则检查同类标签内嵌事件处理器不会透出。两项都以输出不含 `onerror` 为通过条件，对应主流程中 `_isMalformedElement`、回退标签检查与 `FORBID_CONTENTS` 对这类元素的处理。

### 22. style 与 XHTML 往返转换

原文件 `test/test-suite.js` L7292-7315：
```
    QUnit.test('string sanitize is safe', (assert) => {
      const dirty =
        '<style>a{background:url("</style><img src=x onerror=alert(1)>")}</style>';
      const clean = DOMPurify.sanitize(dirty);
      assert.ok(!/onerror/i.test(clean), 'string mode neutralises: ' + clean);
    });

    QUnit.test(
      'round-trip (string → DOM fragment → innerHTML) is safe',
      (assert) => {
        const dirty =
          '<style>a{background:url("</style><img src=x onerror=alert(1)>")}</style>';
        const stringClean = DOMPurify.sanitize(dirty);
        const fragment = DOMPurify.sanitize(stringClean, {
          RETURN_DOM_FRAGMENT: true,
        });
        const wrapper = document.createElement('div');
        wrapper.appendChild(document.importNode(fragment, true));
        assert.ok(
          !/onerror/i.test(wrapper.innerHTML),
          'round-trip neutralises: ' + wrapper.innerHTML
        );
      }
    );
```

这组 `style + XHTML + RETURN_DOM_FRAGMENT round-trip` 测试先验证普通字符串清洗能去除 `<style>` 载荷中的事件处理器，然后把清洗结果再交给 `RETURN_DOM_FRAGMENT` 并导入 div，检查往返后的 `innerHTML` 仍不含 `onerror`。它对应源码中属性值 `ATTR_VALUE_BREAKOUT` 检查与元素文本在 XHTML 中会被实体解码后重新解释的风险。

### 23. 声明式局部更新的链式模板与命名空间位置

原文件 `test/test-suite.js` L9127-9196：
```
    QUnit.module('Config — declarative partial updates / streaming');

    /* Collect anything executable reachable from a serialized string, walking
       into <template>.content and any activated shadowRoot. */
    const _executableFindings = function (root) {
      const findings = [];
      const visit = (node) => {
        if (!node) return;
        if (node.nodeType === 1) {
          const tag = node.tagName ? node.tagName.toLowerCase() : '';
          for (const name of node.getAttributeNames()) {
            if (/^on/i.test(name)) findings.push(`${tag}@${name}`);
            if (
              (name === 'href' || name === 'src' || name === 'xlink:href') &&
              /^\s*(?:java|vb)script:/i.test(node.getAttribute(name) || '')
            ) {
              findings.push(`${tag}@${name}=js`);
            }
          }
          if (tag === 'script') findings.push('script');
          if (node.shadowRoot) visit(node.shadowRoot);
          if (tag === 'template' && node.content) visit(node.content);
        }
        for (const child of node.childNodes) visit(child);
      };
      visit(root);
      return findings;
    };
    const _findingsFromHTML = function (html) {
      const holder = document.createElement('div');
      holder.innerHTML = html;
      return _executableFindings(holder);
    };

    QUnit.test(
      'parse-time template expansion neutralizes weaponized payloads',
      (assert) => {
        const link = (id, content) =>
          `<div><?marker name="${id}"></div>` +
          `<template for="${id}">${content}</template>`;
        const cases = {
          'img onerror': link('a', '<img src=x onerror=alert(1)>'),
          script: link('b', '<script>alert(1)<\/script>'),
          'a javascript:': link('c', '<a href="javascript:alert(1)">x</a>'),
          'mtext>style>img': link(
            'd',
            '<math><mtext><style><img src=x onerror=alert(1)></style></mtext></math>'
          ),
          'svg>foreignObject': link(
            'e',
            '<svg><foreignObject><img src=x onerror=alert(1)></foreignObject></svg>'
          ),
          // marker placed INSIDE an integration point: teleport target is a
          // namespace-confusion site.
          'marker inside mtext':
            '<math><mtext><?marker name="f"></mtext></math>' +
            '<template for="f"><style><img src=x onerror=alert(1)></style></template>',
          'marker inside svg':
            '<svg><?marker name="g"></svg>' +
            '<template for="g"><style><img src=x onerror=alert(1)></style></template>',
        };
        for (const [name, dirty] of Object.entries(cases)) {
          const out = DOMPurify.sanitize(dirty);
          assert.deepEqual(
            _findingsFromHTML(out),
            [],
            `no executable content for "${name}" — got: ${out}`
          );
        }
      }
```

测试先实现 `_executableFindings`，递归检查元素事件属性、危险协议 `href`/`src`/`xlink:href`、`script`、开放 shadowRoot 与 `template.content`，再构造 `<?marker>` 与 `template for` 组成的声明式局部更新载荷，覆盖 `img onerror`、脚本、`javascript:` 链接、MathML mtext/style、SVG foreignObject 以及把标记放入 `mtext`/`svg` 集成点内的组合。每个案例都断言清洗结果经 HTML 再解析后没有任何可执行项。

### 24. 大小写保留属性与 DOM 节点输入的 mXSS 风险

原文件 `test/test-suite.js` L9287-9327：
```
    QUnit.module(
      'mXSS — DOM-node input (rawtext child + case-preserving attribute)'
    );

    /*
     * Uppercase / mixed-case attribute from a case-preserving node survives
     * default sanitization.
     *
     * Attribute names imported from a case-preserving source keep their case on an
     * HTML element in an HTML document. Two ways to produce such a node: an
     * XML/XHTML parse whose result is imported via importNode(), or a direct
     * setAttributeNS(null, 'ONERROR', ...) — the latter needs no XML at all, since
     * setAttributeNS (unlike setAttribute) does not ASCII-lowercase the name. The
     * walk lowercases the name for its policy decision and correctly rejects e.g.
     * `onerror`, but removal was name-based (removeAttribute('ONERROR')), and
     * removeAttribute ASCII-lowercases only its lookup key — never the stored
     * qualified name — so the lookup missed and the attribute survived. Reinserted
     * via innerHTML it lowercases into a live handler. Fix: remove the exact Attr
     * node (removeAttributeNode), which is case- and namespace-exact. String input
     * is unaffected (the HTML parser lowercases names before the walk) and is kept
     * as a control.
     *
     * Nodes are built with the DOM API so these run identically under jsdom,
     * Chromium, Firefox and WebKit; a DOMParser variant is added behind a guard.
     */
    QUnit.test(
      'uppercase event-handler attribute on a node is removed (no XML needed)',
      (assert) => {
        const img = document.createElement('img');
        img.setAttribute('src', 'x');
        img.setAttributeNS(null, 'ONERROR', 'alert(1)');
        const wrap = document.createElement('div');
        wrap.appendChild(img);

        const out = DOMPurify.sanitize(wrap);
        assert.notOk(
          /onerror/i.test(out),
          `uppercase ONERROR must not survive — got: ${out}`
        );
      }
    );
```

该模块针对 DOM 节点输入：用 `setAttributeNS(null, 'ONERROR', 'alert(1)')` 在 HTML 元素上保留属性名大小写，再交给 `DOMPurify.sanitize(wrap)`。说明注释指出遍历时策略判断已经用小写名拒绝该属性，但旧实现用 `removeAttribute('ONERROR')` 按小写查找会漏删；修复改为按精确 `Attr` 节点移除。测试断言大写 `ONERROR` 不得幸存，并在后续用例中覆盖混合大小写 `ONCLICK`、`HREF` 与小写对照。
