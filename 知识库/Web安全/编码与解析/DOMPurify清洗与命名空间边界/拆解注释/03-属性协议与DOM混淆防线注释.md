# 拆解注释 03：属性校验、URI 协议与 DOM 混淆防线

本篇围绕 DOMPurify 标签 `3.5.2`（解引用提交 `cca1200842c1ceaa4c427ae82a7059f558c60213`，提交日期 2026-12-20）的属性白名单与 URI 校验、属性节点移除与写回、DOM clobbering 与命名隔离、补丁链接属性，以及 `test/test-suite.js` 中对应回归，节选 24 处上游源码与测试文本逐段说明。所有行号对应归档根 `上游原文/dompurify-3.5.2/` 下的仓库相对路径，代码块由构建脚本按 1-based 闭区间逐行抽取。全部内容为静态阅读，未安装、未编译、未启动或执行 DOMPurify、浏览器、测试或依赖，未运行任何清洗验证，结论未执行、未实测。

## 一、属性名与属性值的准入规则

### 1. 数据属性、ARIA、URI 与脚本协议正则

原文件 `src/regexp.ts` L10-26：
```
export const NON_WHITESPACE = seal(/[^\t\n\f\r ]/);
export const NUL = seal(/\u0000/g); // eslint-disable-line no-control-regex
export const DATA_ATTR = seal(/^data-[\-\w.\u00B7-\uFFFF]+$/); // eslint-disable-line no-useless-escape
export const ARIA_ATTR = seal(/^aria-[\-\w]+$/); // eslint-disable-line no-useless-escape
export const IS_ALLOWED_URI = seal(
  /^(?:(?:(?:f|ht)tps?|mailto|tel|callto|sms|cid|xmpp|matrix):|[^a-z]|[a-z+.\-]+(?:[^a-z+.\-:]|$))/i // eslint-disable-line no-useless-escape
);
export const IS_SCRIPT_OR_DATA = seal(/^(?:\w+script|data):/i);
export const ATTR_WHITESPACE = seal(
  /[\u0000-\u0020\u00A0\u1680\u180E\u2000-\u2029\u205F\u3000]/g // eslint-disable-line no-control-regex
);
export const DOCTYPE_NAME = seal(/^html$/i);
export const CUSTOM_ELEMENT = seal(/^[a-z][.\w]*(-[.\w]+)+$/i);

// Markup-significant character probes used by _sanitizeElements.
// Shared module-level instances are safe despite the sticky /g flags:
// regExpTest() resets lastIndex before every call.
```

`NON_WHITESPACE` 用于判断文本节点是否只有空白；`DATA_ATTR` 匹配 `data-` 后至少一个允许字符的名称，`ARIA_ATTR` 匹配 `aria-` 加字符；`IS_ALLOWED_URI` 以大小写不敏感方式接受 `ftp`/`ftps`/`http`/`https`/`mailto`/`tel`/`callto`/`sms`/`cid`/`xmpp`/`matrix`，也接受非字母开头或非协议冒号形态；`IS_SCRIPT_OR_DATA` 单独识别任意以 `script:` 或 `data:` 开头的内容；`ATTR_WHITESPACE` 覆盖控制字符、常规空白与多种 Unicode 分隔符，供压缩属性值后再做协议判断。

### 2. 属性校验前段：禁止项、补丁链接与混淆名

原文件 `src/purify.ts` L2110-2136：
```
  const _isValidAttribute = function (
    lcTag: string,
    lcName: string,
    value: string
  ): boolean {
    /* FORBID_ATTR must always win, even if ADD_ATTR predicate would allow it */
    if (FORBID_ATTR[lcName]) {
      return false;
    }

    /* Patch-linkage attributes of declarative partial updates
       (https://github.com/WICG/declarative-partial-updates). The patch itself
       is applied at parse or connection time, so the walk already sees the
       expanded tree. Dropping the linkage keeps it from expanding again in
       the caller's context. */
    if (_isPatchLinkageAttribute(lcName, lcTag)) {
      return false;
    }

    /* Make sure attribute cannot clobber */
    if (
      SANITIZE_DOM &&
      (lcName === 'id' || lcName === 'name') &&
      (value in document || value in formElement)
    ) {
      return false;
    }
```

`_isValidAttribute` 首先检查 `FORBID_ATTR[lcName]`，确保禁止属性优先于后续 `ADD_ATTR` 谓词；接着对 `_isPatchLinkageAttribute` 命中的名称直接拒绝。随后在 `SANITIZE_DOM` 开启时，若属性名为 `id` 或 `name` 且值落在 `document` 或预先创建的 `formElement` 属性中（用 `in` 运算符检测），则拒绝该属性，防止命名属性遮蔽 `document.*` 或表单方法。

### 3. 属性校验中段：data/aria、白名单与自定义元素例外

原文件 `src/purify.ts` L2138-2176：
```
    /* Allow valid data-* attributes: At least one character after "-"
        (https://html.spec.whatwg.org/multipage/dom.html#embedding-custom-non-visible-data-with-the-data-*-attributes)
        XML-compatible (https://html.spec.whatwg.org/multipage/infrastructure.html#xml-compatible and http://www.w3.org/TR/xml/#d0e804)
        We don't need to check the value; it's always URI safe. */
    if (ALLOW_DATA_ATTR && regExpTest(DATA_ATTR, lcName)) {
      return true;
    }

    /* Allow valid aria-* attributes, the value is always URI safe */
    if (ALLOW_ARIA_ATTR && regExpTest(ARIA_ATTR, lcName)) {
      return true;
    }

    const nameIsPermitted =
      ALLOWED_ATTR[lcName] || (extraAttrCheck && extraAttrCheck(lcName, lcTag));

    /* A name outside the allowlist is only acceptable on custom-element
       terms. The value checks below are skipped then, as custom elements
       define their attributes at their own discretion. */
    if (!nameIsPermitted) {
      return (
        // Condition a) covers a basically valid custom element tag name whose
        // tag passes the configured tagNameCheck and whose attribute name
        // passes the configured attributeNameCheck ...
        (_isBasicCustomElement(lcTag) &&
          _matchesNameCheck(CUSTOM_ELEMENT_HANDLING.tagNameCheck, lcTag) &&
          _matchesNameCheck(
            CUSTOM_ELEMENT_HANDLING.attributeNameCheck,
            lcName,
            lcTag
          )) ||
        // Condition b) covers an `is` attribute whose value passes the
        // configured tagNameCheck while customized built-in elements are
        // allowed.
        (lcName === 'is' &&
          CUSTOM_ELEMENT_HANDLING.allowCustomizedBuiltInElements &&
          _matchesNameCheck(CUSTOM_ELEMENT_HANDLING.tagNameCheck, value))
      );
    }
```

在 `ALLOW_DATA_ATTR` 或 `ALLOW_ARIA_ATTR` 开启且名称匹配时直接放行，因为这两类属性值被视为 URI 无关；否则名必须在 `ALLOWED_ATTR` 中，或 `extraAttrCheck(lcName, lcTag)` 为真。若名称不在白名单，仅在两种自定义元素条件下返回真：标签满足基础自定义元素形态且 `tagNameCheck` 与 `attributeNameCheck` 均通过；或属性为 `is`、`allowCustomizedBuiltInElements` 开启且属性值通过 `tagNameCheck`。此时后续 URI 校验被跳过，测试开发者需自行约束自定义属性语义。

### 4. 属性校验后段：URI 安全属性、data:、未知协议与空值

原文件 `src/purify.ts` L2178-2214：
```
    /* Check value is safe. First, is attr inert? If so, is safe */
    if (URI_SAFE_ATTRIBUTES[lcName]) {
      return true;
    }

    /* Check no script, data or unknown possibly unsafe URI
        unless we know URI values are safe for that attribute */
    const compactValue = stringReplace(value, ATTR_WHITESPACE, '');
    if (regExpTest(IS_ALLOWED_URI, compactValue)) {
      return true;
    }

    /* Keep image data URIs alive if src/xlink:href is allowed */
    /* Further prevent gadget XSS for dynamically built script tags */
    if (
      (lcName === 'src' || lcName === 'xlink:href' || lcName === 'href') &&
      lcTag !== 'script' &&
      stringIndexOf(value, 'data:') === 0 &&
      DATA_URI_TAGS[lcTag]
    ) {
      return true;
    }

    /* Allow unknown protocols: This provides support for links that
        are handled by protocol handlers which may be unknown ahead of
        time, e.g. fb:, spotify: */
    if (
      ALLOW_UNKNOWN_PROTOCOLS &&
      !regExpTest(IS_SCRIPT_OR_DATA, compactValue)
    ) {
      return true;
    }

    /* Only an empty (binary) value remains safe at this point;
       anything else is presumed unsafe, do not add it back */
    return !value;
  };
```

若属性名在 `URI_SAFE_ATTRIBUTES` 中直接返回真；否则用 `ATTR_WHITESPACE` 删除所有空白和控制分隔符后交给 `IS_ALLOWED_URI`。通过不了时，仅允许 `src`、`xlink:href`、`href` 在非 `script` 标签上且值以 `data:` 开头并属于 `DATA_URI_TAGS` 的情况；或者 `ALLOW_UNKNOWN_PROTOCOLS` 开启且压缩值不匹配 `IS_SCRIPT_OR_DATA`。最后只剩空值可以返回真，其他一律拒绝，避免把被清空后的值误加回。

### 5. 保留自定义元素名与基础形态判定

原文件 `src/purify.ts` L2219-2243：
```
  const RESERVED_CUSTOM_ELEMENT_NAMES = addToSet({}, [
    'annotation-xml',
    'color-profile',
    'font-face',
    'font-face-format',
    'font-face-name',
    'font-face-src',
    'font-face-uri',
    'missing-glyph',
  ]);

  /**
   * _isBasicCustomElement
   * checks if at least one dash is included in tagName, and it's not the first char
   * for more sophisticated checking see https://github.com/sindresorhus/validate-element-name
   *
   * @param tagName name of the tag of the node to sanitize
   * @returns Returns true if the tag name meets the basic criteria for a custom element, otherwise false.
   */
  const _isBasicCustomElement = function (tagName: string): boolean {
    return (
      !RESERVED_CUSTOM_ELEMENT_NAMES[stringToLowerCase(tagName)] &&
      regExpTest(CUSTOM_ELEMENT, tagName)
    );
  };
```

`RESERVED_CUSTOM_ELEMENT_NAMES` 收录 HTML 规范排除在有效自定义元素名之外的八个名称：`annotation-xml`、`color-profile` 以及 `font-face` 系列和 `missing-glyph`。`_isBasicCustomElement` 先以小写检查名称不在保留表中，再测试 `CUSTOM_ELEMENT` 正则（小写字母开头、包含连字符且位置不在首字符）。即使配置了宽松的 `tagNameCheck`，这些保留名也不会被当作普通自定义元素放行。

## 二、属性节点移除、写回与危险值拦截

### 6. 父节点缺失时强制移除的失败关闭

原文件 `src/purify.ts` L1163-1179：
```
  const _forceRemove = function (node: Node): void {
    arrayPush(DOMPurify.removed, { element: node });
    inPlaceTree.unmarkVisited(node);

    const parentNode = node ? getParentNode(node) : null;
    if (!parentNode) {
      /* A parentless node, e.g. a detached in-place root, would be handed
         back intact. Fail closed by throwing rather than neutralizing it
         through its own, clobberable methods (GHSA-r47g-fvhr-h676). */
      throw typeErrorCreate(
        'a node selected for removal could not be detached from its tree ' +
          'and cannot be safely returned; refusing to sanitize in place'
      );
    }

    removeChild(parentNode, node);
  };
```

`_forceRemove` 先把移除节点记录到 `DOMPurify.removed`，通知原地模式取消访问标记，然后用缓存 getter 取父节点并调用缓存 `removeChild`。如果节点没有父节点，它抛出 `TypeError`，注释说明无根节点若不能从树中分离，直接返回会让调用方拿到未经清理的对象（GHSA-r47g-fvhr-h676），因此宁可失败关闭也不通过节点自身可能被遮蔽的方法进行“中和”。

### 7. 按精确 Attr 节点剥离属性

原文件 `src/purify.ts` L1191-1203：
```
  const _stripAttributeNode = function (
    element: Element,
    attribute: Attr,
    name: string
  ): void {
    try {
      removeAttributeNode(element, attribute);
    } catch (_) {
      try {
        element.removeAttribute(name);
      } catch (_) {}
    }
  };
```

`_stripAttributeNode` 优先调用缓存的原型方法 `removeAttributeNode(element, attribute)`，直接移除传入的精确属性节点；只有该方法抛错时，才退回到元素的 `removeAttribute(name)`，并吞掉第二次异常。注释解释按名称移除在 HTML 文档中会先把名字小写化，从而漏掉保留大小写的属性名（如来自 XHTML 导入或 `setAttributeNS` 的 `ONERROR`），而精确节点移除同时保持大小写与命名空间匹配。

### 8. 属性移除记录与 is 属性特殊处理

原文件 `src/purify.ts` L1214-1252：
```
  const _removeAttribute = function (
    name: string,
    element: Element,
    attr?: Attr | null
  ): void {
    if (!attr) {
      try {
        attr = element.getAttributeNode(name);
      } catch (_) {
        attr = null;
      }
    }

    arrayPush(DOMPurify.removed, {
      attribute: attr || null,
      from: element,
    });

    if (attr) {
      _stripAttributeNode(element, attr, name);
    } else {
      try {
        element.removeAttribute(name);
      } catch (_) {}
    }

    // We void attribute values for unremovable "is" attributes
    if (name === 'is') {
      if (RETURN_DOM || RETURN_DOM_FRAGMENT) {
        try {
          _forceRemove(element);
        } catch (_) {}
      } else {
        try {
          element.setAttribute(name, '');
        } catch (_) {}
      }
    }
  };
```

`_removeAttribute` 若未拿到属性节点，会尝试 `getAttributeNode(name)` 并记录到 `DOMPurify.removed`，优先走 `_stripAttributeNode`，否则退回按名移除。对 `is` 属性，如果底层引擎视为不可移除而仍存在，返回 DOM 时调用 `_forceRemove(element)` 连元素删除，返回字符串时把 `is` 的值置为空串，确保自定义内建元素的绑定不会被残留值带走。

### 9. 声明式局部更新的联动属性识别

原文件 `src/purify.ts` L1263-1276：
```
  const _isPatchLinkageAttribute = function (
    lcName: string,
    lcTag: string
  ): boolean {
    if (!SAFE_FOR_XML) {
      return false;
    }

    if (lcName === 'patchsrc') {
      return true;
    }

    return lcName === 'for' && lcTag !== 'label' && lcTag !== 'output';
  };
```

`_isPatchLinkageAttribute` 仅在 `SAFE_FOR_XML` 开启时生效：`patchsrc` 无论出现在哪个标签都判为联动属性；`for` 只在标签不是 `label` 或 `output` 时判为联动属性。联动属性会在 `_isValidAttribute` 中被直接拒绝，在 `IN_PLACE` 预处理阶段也会被提前删除；注释说明补丁在解析或连接时已应用，删除联动是为了防止它在调用方上下文再次触发。

### 10. DOM clobbering 表单属性核对

原文件 `src/purify.ts` L1685-1716：
```
  const _isClobbered = function (element: Element): boolean {
    // Without a readable tag name there is nothing to check here; the
    // caller's other defences still apply
    const realTagName = getNodeName ? getNodeName(element) : null;
    if (typeof realTagName !== 'string') {
      return false;
    }

    if (transformCaseFunc(realTagName) !== 'form') {
      return false;
    }

    return (
      typeof element.nodeName !== 'string' ||
      typeof element.textContent !== 'string' ||
      typeof element.removeChild !== 'function' ||
      // Direct and cached reads differ when a child is named "attributes"
      element.attributes !== getAttributes(element) ||
      typeof element.removeAttribute !== 'function' ||
      // Without these two, attribute removal falls back to removal by name,
      // which misses case-preserved names
      typeof element.removeAttributeNode !== 'function' ||
      typeof element.getAttributeNode !== 'function' ||
      typeof element.setAttribute !== 'function' ||
      typeof element.namespaceURI !== 'string' ||
      typeof element.insertBefore !== 'function' ||
      typeof element.hasChildNodes !== 'function' ||
      // Same comparison as for attributes
      element.nodeType !== getNodeType(element) ||
      element.childNodes !== getChildNodes(element)
    );
  };
```

`_isClobbered` 只对标签名为 `form` 的元素做深入检查：先通过缓存 getter 读取真实标签名，再核对元素上直接读取的 `nodeName`、`textContent`、`removeChild`、`attributes`、`removeAttribute`、`removeAttributeNode`、`getAttributeNode`、`setAttribute`、`namespaceURI`、`insertBefore`、`hasChildNodes`、`nodeType`、`childNodes` 是否符合预期类型或与缓存 getter 读到的值一致。只要表单子控件的 `name` 覆盖了其中任一接口，函数就判为已混淆并由调用方移除表单。

### 11. 属性值 Trusted Types 包装

原文件 `src/purify.ts` L2257-2285：
```
  const _applyTrustedTypesToAttribute = function (
    lcTag: string,
    lcName: string,
    namespaceURI: string | null,
    value: string
  ): string {
    if (
      trustedTypesPolicy &&
      typeof trustedTypes === 'object' &&
      typeof trustedTypes.getAttributeType === 'function' &&
      !namespaceURI
    ) {
      switch (trustedTypes.getAttributeType(lcTag, lcName)) {
        case 'TrustedHTML': {
          return _createTrustedHTML(value);
        }

        case 'TrustedScriptURL': {
          return _createTrustedScriptURL(value);
        }

        default: {
          break;
        }
      }
    }

    return value;
  };
```

`_applyTrustedTypesToAttribute` 在存在活动策略、`trustedTypes.getAttributeType` 可用且属性没有命名空间时，根据引擎返回的 `TrustedHTML` 或 `TrustedScriptURL` 类型调用对应策略回调，把值包装为 Trusted Type；带命名空间的属性直接原样返回，注释标注当前引擎接口尚未支持命名空间属性。包装只在属性值通过校验后发生，确保策略回调看到的是清理后的值。

### 12. 属性写回与写后混淆检查

原文件 `src/purify.ts` L2297-2321：
```
  const _setAttributeValue = function (
    currentNode: Element,
    name: string,
    namespaceURI: string | null,
    value: string
  ): boolean {
    try {
      if (namespaceURI) {
        currentNode.setAttributeNS(namespaceURI, name, value);
      } else {
        /* Fallback to setAttribute() for browser-unrecognized namespaces e.g. "x-schema". */
        currentNode.setAttribute(name, value);
      }

      if (_isClobbered(currentNode)) {
        _forceRemove(currentNode);
        return false;
      }

      return true;
    } catch (_) {
      _removeAttribute(name, currentNode);
      return false;
    }
  };
```

`_setAttributeValue` 按属性是否带命名空间选择 `setAttributeNS` 或 `setAttribute`，写入后立刻重新调用 `_isClobbered(currentNode)`；若写回导致表单混淆，就强制移除整个元素并返回假。写入抛错时移除该属性并返回假。这样的写后检查覆盖了 `SANITIZE_NAMED_PROPS` 前缀重写、`forceKeepAttr` 强留值以及自定义逻辑修改值之后才显露的混淆形态。

### 13. 与钩子无关的危险属性值检查

原文件 `src/purify.ts` L2332-2349：
```
  const _isUnsafeAttributeValue = function (
    name: string,
    value: string
  ): boolean {
    /* Work around a security issue with comments inside attributes, and
       raw-text closers that re-contextualize the value on a later reparse */
    if (SAFE_FOR_XML && regExpTest(EXPRESSIONS.ATTR_VALUE_BREAKOUT, value)) {
      return true;
    }

    /* Make sure we cannot easily use animated hrefs, even if animations are
       allowed. Case-insensitive, as XHTML keeps the attributeName spelling
       (GHSA-c6gr-qvv4-5v3f). */
    return (
      stringToLowerCase(name) === 'attributename' &&
      stringIndexOf(value, 'href') !== -1
    );
  };
```

`_isUnsafeAttributeValue` 在 `SAFE_FOR_XML` 开启时用 `ATTR_VALUE_BREAKOUT` 拒绝含注释闭合、`]>`、`</style`、`</script`、`</title`、`</xmp`、`</textarea`、`</noscript`、`</iframe`、`</noembed`、`</noframes` 的属性值，避免值中的闭合符在后续重解析时逃出属性/原始文本上下文；同时若属性名小写后为 `attributename` 且值包含 `href`，无论大小写或动画元素均拒绝，阻断 SVG 动画改写链接。该检查在钩子 `forceKeepAttr` 之前执行，不可被钩子绕过。

### 14. 属性遍历入口与反向循环

原文件 `src/purify.ts` L2363-2409：
```
  const _sanitizeAttributes = function (
    currentNode: Element,
    root: Node
  ): void {
    /* Execute a hook if present */
    _executeHooks(hooks.beforeSanitizeAttributes, currentNode, null);

    /* A hook may have detached the node, see _handleHookDetachedNode */
    if (_handleHookDetachedNode(currentNode, root)) {
      return;
    }

    const attributes = _readAttributes(currentNode);

    /* Check if we have attributes; if not we might have a text node */
    if (!attributes || _isClobbered(currentNode)) {
      return;
    }

    /* Same as for uponSanitizeElement: fork before a hook can see it. */
    ALLOWED_ATTR = _forkSharedAllowlist(
      hooks.uponSanitizeAttribute,
      ALLOWED_ATTR,
      DEFAULT_ALLOWED_ATTR,
      SET_CONFIG_ALLOWED_ATTR
    );

    const hookEvent = {
      attrName: '',
      attrValue: '',
      keepAttr: true,
      allowedAttributes: ALLOWED_ATTR,
      forceKeepAttr: undefined,
    };
    let l = attributes.length;
    const lcTag = transformCaseFunc(_readNodeName(currentNode));

    /* Go backwards over all attributes; safely remove bad ones */
    while (l--) {
      const attr = attributes[l];
      /* A hook may have removed attributes behind the loop index */
      if (!attr) {
        continue;
      }

      const { name, namespaceURI, value: attrValue } = attr;
      const lcName = transformCaseFunc(name);
```

`_sanitizeAttributes` 先执行 `beforeSanitizeAttributes` 并检查节点是否被钩子断开，再用缓存 getter 取 `NamedNodeMap`，若节点已混淆则直接返回；随后按需 `_forkSharedAllowlist` 复制 `ALLOWED_ATTR`，初始化带 `attrName`、`attrValue`、`keepAttr`、`allowedAttributes`、`forceKeepAttr` 的钩子事件对象。循环从 `attributes.length - 1` 向前遍历，跳过已被钩子删除而留下的空位；除 `value` 属性保留原样外，其他属性值在进入钩子前先 `stringTrim`。

### 15. 钩子事件、命名隔离、强留与保留判定

原文件 `src/purify.ts` L2420-2462：
```
      /* Execute a hook if present */
      hookEvent.attrName = lcName;
      hookEvent.attrValue = value;
      hookEvent.keepAttr = true;
      hookEvent.forceKeepAttr = undefined; // Allows developers to see this is a property they can set
      _executeHooks(hooks.uponSanitizeAttribute, currentNode, hookEvent);
      value = hookEvent.attrValue;

      /* Full DOM Clobbering protection via namespace isolation,
       * Prefix id and name attributes with `user-content-`
       */
      if (
        SANITIZE_NAMED_PROPS &&
        (lcName === 'id' || lcName === 'name') &&
        stringIndexOf(value, SANITIZE_NAMED_PROPS_PREFIX) !== 0
      ) {
        // Remove the attribute with this value
        _removeAttribute(name, currentNode, attr);
        // Prefix the value and later re-create the attribute with the sanitized value
        value = SANITIZE_NAMED_PROPS_PREFIX + value;
        // This attribute owns the record just pushed; its recreate writeback
        // is the one allowed to pop it back off.
        recreatedNamedProp = true;
      }
      // Else: already prefixed, and the prefix is the protection

      /* Value checks that apply regardless of hooks (comment / raw-text
         closers in the value, animated hrefs); see _isUnsafeAttributeValue. */
      if (_isUnsafeAttributeValue(name, value)) {
        _removeAttribute(name, currentNode, attr);
        continue;
      }

      /* Did the hooks force-keep the attribute? */
      if (hookEvent.forceKeepAttr) {
        continue;
      }

      /* Did the hooks approve of the attribute? */
      if (!hookEvent.keepAttr) {
        _removeAttribute(name, currentNode, attr);
        continue;
      }
```

每轮循环设置并重置钩子事件字段后调用 `uponSanitizeAttribute`，允许钩子改写 `attrValue`、`keepAttr` 或 `forceKeepAttr`。随后若开启 `SANITIZE_NAMED_PROPS` 且 `id`/`name` 尚未带 `user-content-` 前缀，则先移除原属性并准备带前缀值，同时标记 `recreatedNamedProp` 以便写回后弹出对应移除记录；危险值检查仍会先无豁免执行。`forceKeepAttr` 直接进入下一轮，跳过后续白名单与校验；`keepAttr` 为假则删除属性。

### 16. 自闭合检查、模板清洗、最终校验与写回

原文件 `src/purify.ts` L2464-2509：
```
      /* Work around a security issue in jQuery 3.0 */
      if (
        !ALLOW_SELF_CLOSE_IN_ATTR &&
        regExpTest(EXPRESSIONS.SELF_CLOSING_TAG, value)
      ) {
        _removeAttribute(name, currentNode, attr);
        continue;
      }

      /* Sanitize attribute content to be template-safe */
      if (SAFE_FOR_TEMPLATES) {
        value = _stripTemplateExpressions(value);
      }

      /* Is `value` valid for this attribute? */
      if (!_isValidAttribute(lcTag, lcName, value)) {
        _removeAttribute(name, currentNode, attr);
        continue;
      }

      /* Handle attributes that require Trusted Types */
      value = _applyTrustedTypesToAttribute(lcTag, lcName, namespaceURI, value);

      /* Handle invalid data-* attribute set by try-catching it */
      if (value !== initValue) {
        const cleanWrite = _setAttributeValue(
          currentNode,
          name,
          namespaceURI,
          value
        );

        if (cleanWrite && recreatedNamedProp) {
          arrayPop(DOMPurify.removed);
        }
      }
    }

    /* Execute a hook if present */
    _executeHooks(hooks.afterSanitizeAttributes, currentNode, null);

    /* Same detach re-check as after beforeSanitizeAttributes: this is the
       last hook that runs for the node, so a detach here would otherwise
       hand the caller a live, handler-bearing subtree. */
    _handleHookDetachedNode(currentNode, root);
  };
```

`ALLOW_SELF_CLOSE_IN_ATTR` 关闭时，匹配 `/>` 的属性值被删除以规避 jQuery 3.0 的历史问题；`SAFE_FOR_TEMPLATES` 开启时先把值里的模板表达式替换为空格。随后 `_isValidAttribute(lcTag, lcName, value)` 做白名单与协议校验，再做 Trusted Types 属性包装；只有值与原始值不同才调用 `_setAttributeValue` 写回，写回成功且该属性是因命名隔离被重建时，才允许弹出先前记录的移除项。循环结束后执行 `afterSanitizeAttributes`，并再次处理钩子断开节点的情况。

## 三、URI 状态、补丁链接、混淆矩阵与大小写回归

### 17. 带 g 标志正则的 lastIndex 重置

原文件 `src/utils.ts` L53-64：
```
const objectHasOwnProperty = unapply(Object.prototype.hasOwnProperty);
const objectToString = unapply(Object.prototype.toString);

const regExpTestRaw = RegExp.prototype.test;
/* Shared /g regexes keep state in lastIndex, so reset it before each test */
const regExpTest = function (regExp: RegExp, value: string): boolean {
  if (regExp instanceof RegExp) {
    regExp.lastIndex = 0;
  }

  return apply(regExpTestRaw, regExp, [value]);
};
```

`regExpTest` 在每次测试前检查参数是否为正则实例，并把 `lastIndex` 重置为 0，然后用 `unapply` 保存的原始 `RegExp.prototype.test` 以显式 `this` 调用。这个包装让模块级共享的 `/g` 正则（如 `ELEMENT_MARKUP_PROBE`、`ATTR_VALUE_BREAKOUT`、`ATTR_WHITESPACE`）以及用户传入的 `ALLOWED_URI_REGEXP` 不会因 `/g` 状态跨属性、跨节点丢失匹配结果。

### 18. 补丁链接属性的回归测试

原文件 `test/test-suite.js` L272-325：
```
    QUnit.module('Declarative partial updates');

    QUnit.test(
      'for teleport directive is stripped on non-label/output',
      (assert) => {
        const purify = DOMPurify(window);
        assert.equal(
          purify.sanitize('<div for="account-panel">x</div>'),
          '<div>x</div>'
        );
        assert.equal(
          purify.sanitize('<section for="cart#total">$0.00</section>'),
          '<section>$0.00</section>'
        );
      }
    );

    QUnit.test('for is preserved on label and output', (assert) => {
      const purify = DOMPurify(window);
      assert.equal(
        purify.sanitize('<label for="email">Email</label>'),
        '<label for="email">Email</label>'
      );
      assert.equal(
        purify.sanitize('<output for="a b">42</output>', {
          ADD_TAGS: ['output'],
        }),
        '<output for="a b">42</output>'
      );
    });

    QUnit.test(
      'template[for] loses its patch directive when template is allowed',
      (assert) => {
        const purify = DOMPurify(window);
        assert.contains(
          purify.sanitize('<template for="account-panel"><b>x</b></template>', {
            ADD_TAGS: ['template'],
          }),
          ['<template><b>x</b></template>', '<template></template>', ''],
          'template survives but the `for` patch directive does not'
        );
      }
    );

    QUnit.test('patchsrc is stripped even when explicitly added', (assert) => {
      const purify = DOMPurify(window);
      assert.equal(
        purify.sanitize('<div patchsrc="//evil.example/p">x</div>', {
          ADD_ATTR: ['patchsrc'],
        }),
        '<div>x</div>'
      );
    });
```

四组声明式局部更新测试验证：非 `label`/`output` 元素上的 `for` 属性被剥离；`label` 与 `output` 上的 `for` 正常保留；允许 `template` 后模板元素保留但 `for` 指导属性被删除；即使用 `ADD_ATTR: ['patchsrc']` 显式添加，`patchsrc` 仍被剥离。断言采用合法序列化结果集合，兼顾不同浏览器的模板序列化行为。

### 19. 自定义 URI 正则与 /g 状态回归

原文件 `test/test-suite.js` L4862-4926：
```
    QUnit.test('custom regex filters URI-bearing attributes', (assert) => {
      const tests = [
        {
          test: '<img src="https://i.imgur.com/hkfpOUu.gifv">',
          expected: '<img src="https://i.imgur.com/hkfpOUu.gifv">',
        },
        {
          test: '<img src="http://i.imgur.com/WScAnHr.jpg">',
          expected: '<img src="http://i.imgur.com/WScAnHr.jpg">',
        },
        {
          test: '<img src="blob:https://localhost:3000/c4ea3ec6-9f22-4d08-af6f-d79e78a0a7a7">',
          expected: '<img>',
        },
        {
          test: '<a href="mailto:demo@example.com">demo</a>',
          expected: '<a>demo</a>',
        },
      ];
      tests.forEach((t) => {
        const out = DOMPurify.sanitize(t.test, {
          ALLOWED_URI_REGEXP:
            /^(?:(?:(?:f|ht)tps?):|[^a-z]|[a-z+.\-]+(?:[^a-z+.\-:]|$))/i,
        });
        assert.equal(out, t.expected);
      });
    });

    QUnit.test('ALLOWED_URI_REGEXP is not cached across calls', (assert) => {
      const dirty = '<img src="https://different.com">';
      const expected = '<img src="https://different.com">';

      assert.equal(DOMPurify.sanitize(dirty), expected);

      assert.equal(
        DOMPurify.sanitize('<img src="https://test.com">', {
          ALLOWED_URI_REGEXP: /test\.com/i,
        }),
        '<img src="https://test.com">'
      );

      assert.equal(DOMPurify.sanitize(dirty), expected);
    });

    QUnit.test(
      'ALLOWED_URI_REGEXP with /g flag does not lose state',
      (assert) => {
        // Stateful global regexes (.lastIndex) used to misbehave when reused
        // across multiple attribute checks within one sanitize call.
        const dirty =
          '<img src="blob:http://localhost:5173/84c49be9-3352-4407-b066-7b5b4d46c52a">' +
          '<a epub:type="noteref" href="epub:EPUB/xhtml/#footnote"></a>' +
          '<img src="blob:http://localhost:5173/84c49be9-3352-4407" >';
        const expected =
          '<img src="blob:http://localhost:5173/84c49be9-3352-4407-b066-7b5b4d46c52a">' +
          '<a href="epub:EPUB/xhtml/#footnote"></a>' +
          '<img src="blob:http://localhost:5173/84c49be9-3352-4407">';
        assert.strictEqual(
          DOMPurify.sanitize(dirty, {
            ALLOWED_URI_REGEXP: /^(blob|https|epub|filepos|kindle)/gi,
          }),
          expected
        );
      }
    );
```

三组测试分别验证：自定义 `ALLOWED_URI_REGEXP` 只放行配置内协议；自定义正则不会缓存到下一次调用；带 `gi` 标志的 URI 正则在一次清洗多个属性时不会因 `lastIndex` 残留而错误拒绝后续属性。第三个用例同时包含两个 blob URL 和一个 epub 链接，期望前两个链接与清理后的 epub 链接均按自定义规则处理。

### 20. 未知协议与 data URI 白名单

原文件 `test/test-suite.js` L4985-5034：
```
    QUnit.test('opt-in allows custom schemes', (assert) => {
      const dirty =
        '<div><a href="spotify:track:12345"><img src="cid:1234567"></a></div>';
      assert.equal(
        dirty,
        DOMPurify.sanitize(dirty, { ALLOW_UNKNOWN_PROTOCOLS: true })
      );
    });

    QUnit.test(
      'javascript: is still blocked under ALLOW_UNKNOWN_PROTOCOLS',
      (assert) => {
        const dirty =
          '<div><a href="javascript:alert(document.title)"><img src="cid:1234567"/></a></div>';
        const expected = '<div><a><img src="cid:1234567"></a></div>';
        assert.equal(
          expected,
          DOMPurify.sanitize(dirty, { ALLOW_UNKNOWN_PROTOCOLS: true })
        );
      }
    );

    QUnit.test(
      'regression #166: onFoo is dropped under ALLOW_UNKNOWN_PROTOCOLS',
      (assert) => {
        const dirty = '<p onFoo="123">HELLO</p>';
        const expected = '<p>HELLO</p>';
        assert.equal(
          expected,
          DOMPurify.sanitize(dirty, { ALLOW_UNKNOWN_PROTOCOLS: true })
        );
      }
    );

    QUnit.test('data: URIs blocked by default in <a href>', (assert) => {
      const clean = DOMPurify.sanitize(
        '<a href="data:image/gif;base64,123">icon.gif</a>'
      );
      assert.equal(clean, '<a>icon.gif</a>');
    });

    QUnit.test(
      'ADD_DATA_URI_TAGS allows data: URIs on listed tags',
      (assert) => {
        const clean = DOMPurify.sanitize(
          '<a href="data:image/gif;base64,123">icon.gif</a>',
          { ADD_DATA_URI_TAGS: ['a', 'b'] }
        );
        assert.equal(clean, '<a href="data:image/gif;base64,123">icon.gif</a>');
      }
```

测试显示 `ALLOW_UNKNOWN_PROTOCOLS: true` 会放行 `spotify:`、`cid:` 等自定义协议，但 `javascript:` 仍被 `IS_SCRIPT_OR_DATA` 拦截，`onFoo` 属性即使开启该选项仍因不在白名单被删除；默认情况下 `data:` 链接在 `<a href>` 中被去除，只有把 `a` 加入 `ADD_DATA_URI_TAGS` 后才保留。它们对应 `_isValidAttribute` 后段对未知协议与 `data:` 的分支顺序。

### 21. SANITIZE_DOM 开关与文档/窗口命名混淆

原文件 `test/test-suite.js` L2098-2163：
```
    QUnit.module('Config — SANITIZE_DOM');

    QUnit.test('strips names that would clobber document.* APIs', (assert) => {
      assert.equal(
        DOMPurify.sanitize('<img src="x" name="implementation">', {
          SANITIZE_DOM: true,
        }),
        '<img src="x">'
      );
      assert.equal(
        DOMPurify.sanitize('<img src="x" name="createNodeIterator">', {
          SANITIZE_DOM: true,
        }),
        '<img src="x">'
      );
      assert.equal(
        DOMPurify.sanitize('<img src="x" name="getElementById">', {
          SANITIZE_DOM: true,
        }),
        '<img src="x">'
      );
    });

    QUnit.test(
      'SANITIZE_DOM=false leaves clobbering names intact',
      (assert) => {
        assert.equal(
          DOMPurify.sanitize('<img src="x" name="getElementById">', {
            SANITIZE_DOM: false,
          }),
          '<img src="x" name="getElementById">'
        );
      }
    );

    QUnit.test(
      'strips ids that would clobber window.location etc.',
      (assert) => {
        assert.equal(
          DOMPurify.sanitize('<a href="x" id="location">click</a>', {
            SANITIZE_DOM: true,
          }),
          '<a href="x">click</a>'
        );
      }
    );

    QUnit.test(
      'form-input "attributes" name handling differs by engine',
      (assert) => {
        assert.contains(
          DOMPurify.sanitize('<form><input name="attributes"></form>', {
            ADD_TAGS: ['form'],
            SANITIZE_DOM: false,
          }),
          ['', '<form><input name="attributes"></form>']
        );
        assert.contains(
          DOMPurify.sanitize('<form><input name="attributes"></form>', {
            ADD_TAGS: ['form'],
            SANITIZE_DOM: true,
          }),
          ['', '<form><input name="attributes"></form>', '<form><input></form>']
        );
      }
    );
```

测试验证开启 `SANITIZE_DOM` 时，`name="implementation"`、`createNodeIterator`、`getElementById` 等会遮蔽 `document.*` 的属性被剥离，`id="location"` 等会遮蔽窗口属性的 id 也被剥离；关闭时对应名称保留。表单中名为 `attributes` 的子控件用例接受多种引擎结果，反映不同 DOM 实现对表单命名访问与属性访问的差异。

### 22. 命名属性前缀与幂等性

原文件 `test/test-suite.js` L2171-2231：
```
    QUnit.module('Config — SANITIZE_NAMED_PROPS');

    QUnit.test('id is prefixed with user-content-', (assert) => {
      assert.equal(
        DOMPurify.sanitize('<a id="x"></a>', { SANITIZE_NAMED_PROPS: true }),
        '<a id="user-content-x"></a>'
      );
    });

    QUnit.test('nested form + input ids are both prefixed', (assert) => {
      assert.equal(
        DOMPurify.sanitize('<form id="x"><input id="y"></form>', {
          SANITIZE_NAMED_PROPS: true,
        }),
        '<form id="user-content-x"><input id="user-content-y"></form>'
      );
    });

    QUnit.test('duplicate ids on siblings are both prefixed', (assert) => {
      assert.equal(
        DOMPurify.sanitize('<a id="x"></a><a id="x"></a>', {
          SANITIZE_NAMED_PROPS: true,
        }),
        '<a id="user-content-x"></a><a id="user-content-x"></a>'
      );
    });

    QUnit.test('SANITIZE_NAMED_PROPS is idempotent', (assert) => {
      const cfg = { SANITIZE_NAMED_PROPS: true };
      const inputs = [
        '<div id="foo">hi</div>',
        '<a name="bar">hi</a>',
        '<div id="user-content-foo">hi</div>',
        '<a name="user-content-bar">hi</a>',
        '<div id="">hi</div>',
        '<form id="x"><input id="y"></form>',
      ];
      inputs.forEach((input) => {
        const once = DOMPurify.sanitize(input, cfg);
        const twice = DOMPurify.sanitize(once, cfg);
        assert.equal(
          twice,
          once,
          `idempotent for input: ${input} (once=${once})`
        );
      });
    });

    QUnit.test('does not double-prefix already-prefixed values', (assert) => {
      const cfg = { SANITIZE_NAMED_PROPS: true };
      assert.equal(
        DOMPurify.sanitize('<div id="user-content-x">hi</div>', cfg),
        '<div id="user-content-x">hi</div>',
        'already-prefixed id left untouched'
      );
      assert.equal(
        DOMPurify.sanitize('<a name="user-content-x">hi</a>', cfg),
        '<a name="user-content-x">hi</a>',
        'already-prefixed name left untouched'
      );
    });
```

`SANITIZE_NAMED_PROPS` 测试断言 `id` 与 `name` 被加上 `user-content-` 前缀，嵌套表单与重复 id 均逐个前缀；对已带前缀的值不重复添加；对一组输入连续清洗两次结果相同。这里也覆盖空 id 与表单/输入组合，展示命名隔离在重复调用下的幂等边界。

### 23. style 上下文属性逃逸回归

原文件 `test/test-suite.js` L7207-7223：
```
    QUnit.module('Regression — Finding #2 (attribute breakout)');

    QUnit.test(
      '</style> embedded in attribute does not escape style context',
      (assert) => {
        // The regex that strips style content used to be too eager and
        // could swallow </style> inside an attribute value, leaving the
        // following markup to be parsed as raw HTML.
        const dirty =
          '<style>a[href="</style><img src=x onerror=alert(1)>"]{}</style>';
        const clean = DOMPurify.sanitize(dirty);
        assert.ok(
          clean.indexOf('onerror') === -1,
          'style attribute-breakout neutralised: ' + clean
        );
      }
    );
```

该测试对应 Finding #2：把 `</style><img src=x onerror=alert(1)>` 放进 `<style>` 内的属性选择器字符串中，旧实现对 style 内容的过滤过于激进，可能在属性内部误吞结束标签，使后续标记被解析为 HTML。断言清理结果不含 `onerror`，展示属性值上下文与原始文本元素边界交错时的防线。

### 24. 综合 DOM clobbering 名称矩阵

原文件 `test/test-suite.js` L8192-8261：
```
    QUnit.module('DOM clobbering — comprehensive matrix');

    // Names DOMPurify (or a downstream consumer) reads off a node. Shadowing
    // any of these is the lever an attacker would pull.
    const CLOBBER_NAMES = [
      // identity / type
      'nodeName',
      'nodeType',
      'nodeValue',
      'tagName',
      'localName',
      'namespaceURI',
      'prefix',
      // content
      'textContent',
      'innerHTML',
      'outerHTML',
      'innerText',
      'data',
      // tree navigation
      'parentNode',
      'parentElement',
      'childNodes',
      'children',
      'firstChild',
      'lastChild',
      'firstElementChild',
      'lastElementChild',
      'nextSibling',
      'previousSibling',
      'nextElementSibling',
      'previousElementSibling',
      'ownerDocument',
      'getRootNode',
      'content',
      // attributes
      'attributes',
      'getAttribute',
      'getAttributeNode',
      'getAttributeNames',
      'hasAttribute',
      'hasAttributes',
      'setAttribute',
      'setAttributeNS',
      'removeAttribute',
      'removeAttributeNS',
      // mutation
      'removeChild',
      'appendChild',
      'insertBefore',
      'replaceChild',
      'cloneNode',
      'remove',
      'replaceWith',
      'before',
      'after',
      // shadow / query
      'shadowRoot',
      'host',
      'attachShadow',
      'querySelector',
      'querySelectorAll',
      'getElementsByTagName',
      'matches',
      'closest',
      // misc props read during sanitization or by consumers
      'classList',
      'className',
      'id',
      'name',
```

测试先列出清洗器或下游代码可能从节点读取的一长串名称：`nodeName`、`nodeType`、`tagName`、`namespaceURI`、`textContent`、`innerHTML`、`parentNode`、`childNodes`、`ownerDocument`、`content`、`attributes`、`getAttribute*`、`removeAttribute*`、`removeChild`、`appendChild`、`shadowRoot`、`querySelector*` 等，覆盖身份、内容、树导航、属性、变异与查询类接口。后续用例用这些名称构造表单子控件，检查缓存 getter 与 `_isClobbered` 能否阻止属性读取被覆盖。
