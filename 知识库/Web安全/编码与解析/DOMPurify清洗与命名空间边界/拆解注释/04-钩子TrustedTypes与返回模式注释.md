# 拆解注释 04：钩子、IN_PLACE、Trusted Types 与返回路径

本篇围绕 DOMPurify 标签 `3.5.2`（解引用提交 `cca1200842c1ceaa4c427ae82a7059f558c60213`，提交日期 2026-12-20）的九类钩子与 allowlist 隔离、嵌套 `sanitize()` 状态恢复、`IN_PLACE` 与失败关闭、Shadow DOM/template/`selectedcontent` 遍历，以及输出模式与 Trusted Types 返回，节选 25 处上游源码与测试文本逐段说明。所有行号对应归档根 `上游原文/dompurify-3.5.2/` 下的仓库相对路径，代码块按 1-based 闭区间逐行抽取。全部内容为静态阅读，未安装、未编译、未启动或执行 DOMPurify、浏览器、测试或依赖，未运行任何清洗验证，结论未执行、未实测。

## 一、钩子执行、节点分离与 allowlist 隔离

### 1. 钩子调用包装

原文件 `src/purify.ts` L1746-1758：
```
  function _executeHooks<T extends HookFunction>(
    hooks: HookFunction[],
    currentNode: Parameters<T>[0],
    data: Parameters<T>[1]
  ): void {
    if (hooks.length === 0) {
      return;
    }

    arrayForEach(hooks, (hook: T) => {
      hook.call(DOMPurify, currentNode, data, CONFIG);
    });
  }
```

`_executeHooks` 在对应钩子数组为空时直接返回，否则用 `arrayForEach` 依序对每个钩子调用 `hook.call(DOMPurify, currentNode, data, CONFIG)`。因此钩子的 `this` 始终指向当前 DOMPurify 实例，第三个参数是本次解析后冻结的 `CONFIG`；`data` 对元素/属性/ShadowDOM 钩子分别为事件对象或 `null`。

### 2. 禁用节点处理与自定义元素放行

原文件 `src/purify.ts` L1897-1937：
```
  const _sanitizeDisallowedNode = function (
    currentNode: any,
    tagName: string,
    root: Node
  ): boolean {
    /* Check if we have a custom element to handle */
    if (
      !FORBID_TAGS[tagName] &&
      _isBasicCustomElement(tagName) &&
      _matchesNameCheck(CUSTOM_ELEMENT_HANDLING.tagNameCheck, tagName)
    ) {
      return false;
    }

    /* Keep content except for bad-listed elements */
    if (
      KEEP_CONTENT &&
      !FORBID_CONTENTS[tagName] &&
      /* XHTML keeps the tag's case, the default list is lowercase */
      !FORBID_CONTENTS[stringToLowerCase(tagName)]
    ) {
      const parentNode = getParentNode(currentNode);
      const childNodes = getChildNodes(currentNode);

      if (childNodes && parentNode && currentNode !== root) {
        const childCount = childNodes.length;

        /* Move the children up rather than cloning them: linear for nested
           disallowed elements, and a child with a queued event (a loading
           image) gets sanitized instead of staying detached and armed. The
           walk root's children stay in it, as the result is serialized from
           inside the root. Tail to head, as childNodes is live. */
        for (let i = childCount - 1; i >= 0; --i) {
          parentNode.insertBefore(childNodes[i], getNextSibling(currentNode));
        }
      }
    }

    _forceRemove(currentNode);
    return true;
  };
```

`_sanitizeDisallowedNode` 先判断标签是否不属于 `FORBID_TAGS`、具备基础自定义元素形态且 `tagNameCheck` 命中，若满足返回假表示保留。否则在 `KEEP_CONTENT` 开启且标签不在 `FORBID_CONTENTS`（含小写回退检查）时，将子节点从尾到头插入到当前节点之后的上提位置，再调用 `_forceRemove` 删除当前节点并返回真。上提而非克隆使树保持线性，并让带排队加载事件的子节点继续接受清洗；若当前节点就是遍历根，其子节点留在根内不上提。

### 3. 共享白名单按调用分叉

原文件 `src/purify.ts` L1951-1962：
```
  const _forkSharedAllowlist = function <T extends Record<string, any>>(
    hookList: unknown[],
    set: T,
    defaultSet: T,
    setConfigSet: T | null
  ): T {
    if (hookList.length === 0) {
      return set;
    }

    return set === defaultSet || set === setConfigSet ? cloneSet(set) : set;
  };
```

`_forkSharedAllowlist` 仅在对应钩子列表非空且当前集合仍等于实例默认集合或 `setConfig()` 捕获集合时，调用 `cloneSet` 返回调用局部的克隆；若集合已是本次调用新建或扩展的，则原样返回。这样钩子通过 `allowedTags`/`allowedAttributes` 扩大的放行只影响本次遍历，不污染实例默认值或持久配置。

### 4. 钩子断开节点的处理

原文件 `src/purify.ts` L1973-1988：
```
  const _handleHookDetachedNode = function (
    currentNode: Node,
    root: Node
  ): boolean {
    if (currentNode === root || getParentNode(currentNode) !== null) {
      return false;
    }

    if (IN_PLACE) {
      inPlaceTree.neutralizeSubtree(currentNode);
    }

    inPlaceTree.unmarkVisited(currentNode);

    return true;
  };
```

`_handleHookDetachedNode` 在节点是遍历根或仍有父节点时返回假；若节点已被钩子从树中移走，则在 `IN_PLACE` 模式下立即调用 `inPlaceTree.neutralizeSubtree` 中和其子树，取消访问标记并返回真，让调用方把该节点当作已移除并停止处理。此处根节点例外，避免把用户传入的根误判成钩子删除。

### 5. 嵌套 sanitize 的状态保存与恢复

原文件 `src/purify.ts` L2921-2968：
```
  DOMPurify.sanitize = function (dirty, cfg = {}) {
    /* All calls share this instance's state. When this call is nested in
       another one, hand that one its config, allowlists and removal log
       back afterwards, so its remaining nodes are not sanitized under the
       nested call's config. */
    const outerConfig = ACTIVE_CONFIG;
    const outerTags = ALLOWED_TAGS;
    const outerAttr = ALLOWED_ATTR;
    const outerRemoved = DOMPurify.removed;
    const outerShadowRoots = SANITIZED_SHADOW_ROOTS;
    ACTIVE_CONFIG = null;

    try {
      return _sanitize(dirty, cfg);
    } finally {
      ACTIVE_CONFIG = outerConfig;
      SANITIZED_SHADOW_ROOTS = outerShadowRoots;

      if (outerConfig) {
        if (!SET_CONFIG) {
          _parseConfig(outerConfig);
        }

        ALLOWED_TAGS = outerTags;
        ALLOWED_ATTR = outerAttr;
        DOMPurify.removed = outerRemoved;
      }
    }
  };

  DOMPurify.setConfig = function (cfg = {}) {
    _parseConfig(cfg);
    SET_CONFIG = true;
    SET_CONFIG_ALLOWED_TAGS = ALLOWED_TAGS;
    SET_CONFIG_ALLOWED_ATTR = ALLOWED_ATTR;
  };

  DOMPurify.clearConfig = function () {
    CONFIG = null;
    SET_CONFIG = false;
    SET_CONFIG_ALLOWED_TAGS = null;
    SET_CONFIG_ALLOWED_ATTR = null;

    // Drop a caller-supplied Trusted Types policy; the next _parseConfig
    // restores the instance's own. See GHSA-vxr8-fq34-vvx9.
    trustedTypesPolicy = defaultTrustedTypesPolicy;
    emptyHTML = '';
  };
```

`DOMPurify.sanitize` 进入时保存外层的 `ACTIVE_CONFIG`、`ALLOWED_TAGS`、`ALLOWED_ATTR`、`removed` 与 Shadow Root 去重集合，将 `ACTIVE_CONFIG` 置空后执行 `_sanitize`；在 `finally` 中恢复这些状态。若外层原本有配置且未使用持久 `setConfig`，会重新 `_parseConfig(outerConfig)` 并恢复外层标签、属性与移除日志。`setConfig` 解析配置后记录两个捕获集合，`clearConfig` 清空配置、捕获集合、外部 Trusted Types 策略并让下一次解析恢复实例默认策略。

### 6. 钩子注册、移除与入口名校验

原文件 `src/purify.ts` L2995-3043：
```
  DOMPurify.addHook = function (
    entryPoint: keyof HooksMap,
    hookFunction: HookFunction
  ) {
    if (typeof hookFunction !== 'function') {
      return;
    }

    /* Reject unknown entry points. Without this, a non-hook key (e.g.
     * '__proto__') indexes off the prototype chain rather than a real
     * hook array, and arrayPush then writes to Object.prototype. Guard
     * with an own-property check against the known hook names. */
    if (!objectHasOwnProperty(hooks, entryPoint)) {
      return;
    }

    arrayPush(hooks[entryPoint], hookFunction);
  };

  DOMPurify.removeHook = function (
    entryPoint: keyof HooksMap,
    hookFunction: HookFunction
  ) {
    if (!objectHasOwnProperty(hooks, entryPoint)) {
      return undefined;
    }

    if (hookFunction !== undefined) {
      const index = arrayLastIndexOf(hooks[entryPoint], hookFunction);

      return index === -1
        ? undefined
        : arraySplice(hooks[entryPoint], index, 1)[0];
    }

    return arrayPop(hooks[entryPoint]);
  };

  DOMPurify.removeHooks = function (entryPoint: keyof HooksMap) {
    if (!objectHasOwnProperty(hooks, entryPoint)) {
      return;
    }

    hooks[entryPoint] = [];
  };

  DOMPurify.removeAllHooks = function () {
    hooks = _createHooksMap();
  };
```

`addHook` 忽略非函数钩子，并用 `objectHasOwnProperty(hooks, entryPoint)` 拒绝未知入口（例如原型链键名），避免把数组操作写到原型对象上；通过后向对应数组追加。`removeHook` 支持按函数从末尾匹配移除，省略函数时弹出最后一个；`removeHooks` 替换为空数组；`removeAllHooks` 重新创建完整九类钩子表。未知入口在移除时同样自行忽略。

### 7. 钩子断开节点与 removed 记录测试

原文件 `test/test-suite.js` L6114-6143：
```
    QUnit.test(
      'uponSanitizeElement hook may detach the current node; it is treated as removed (issue #469 pattern, foreignObject filtering)',
      (assert) => {
        // A hook that removes the current node via parentNode.removeChild()
        // must not trip the REPORT-3 parentless-node throw in _forceRemove:
        // the throw exists for nodes DOMPurify wants gone but cannot detach,
        // not for nodes a hook has already safely detached.
        DOMPurify.addHook('uponSanitizeElement', (node) => {
          if (node.nodeName === 'foreignObject' && node.parentNode) {
            node.parentNode.removeChild(node);
          }
        });
        const clean = DOMPurify.sanitize(
          '<svg><switch><foreignObject><div>content</div></foreignObject></switch></svg>',
          {
            ADD_TAGS: ['foreignObject'],
            USE_PROFILES: { svg: true, html: true },
          }
        );
        assert.equal(clean, '<svg><switch></switch></svg>');
        assert.notOk(
          DOMPurify.removed.some(
            (entry) =>
              entry.element && entry.element.nodeName === 'foreignObject'
          ),
          'hook-detached nodes are not claimed in DOMPurify.removed'
        );
        DOMPurify.removeHooks('uponSanitizeElement');
      }
    );
```

测试在 `uponSanitizeElement` 中通过 `node.parentNode.removeChild(node)` 移除 `foreignObject` 元素，再以允许 `foreignObject` 与 HTML/SVG 配置清洗输入。断言结果中 `foreignObject` 已被移除且不会触发父节点缺失的强制移除异常，同时 `DOMPurify.removed` 不把钩子主动断开的节点算作清洗器移除的节点。测试直接验证 `_handleHookDetachedNode` 的行为契约。

### 8. allowlist 污染与调用内放宽回归

原文件 `test/test-suite.js` L6349-6404：
```
      QUnit.test(
        'baseline: <script> and onclick are stripped by default',
        (assert) => {
          assert.equal(
            purify.sanitize('<svg><script>alert(1)</script></svg>'),
            '<svg></svg>'
          );
          assert.equal(
            purify.sanitize('<a onclick="alert(1)">x</a>'),
            '<a>x</a>'
          );
        }
      );

      QUnit.test('in-call widening via hook still works', (assert) => {
        // Mirrors the documented hook-widening API (test "hook can add
        // allowed tags / attributes on the fly" above). The fix hands the
        // hook a clone of the default; mutating the clone widens the
        // allowlist for the rest of the iteration.
        purify.addHook('uponSanitizeElement', (node, data) => {
          if (data.tagName === 'is-custom') {
            data.allowedTags['is-custom'] = true;
          }
        });
        purify.addHook('uponSanitizeAttribute', (node, data) => {
          if (data.attrName === 'super-custom') {
            data.allowedAttributes['super-custom'] = true;
          }
        });

        const input = '<p>HE<is-custom super-custom="test">LLO</is-custom></p>';
        assert.equal(purify.sanitize(input), input);
      });

      QUnit.test(
        'unguarded element hook does not poison subsequent default-config calls',
        (assert) => {
          purify.addHook('uponSanitizeElement', (node, data) => {
            data.allowedTags['script'] = true;
          });
          assert.equal(
            purify.sanitize('<svg><script>1</script></svg>'),
            '<svg><script>1</script></svg>',
            'in-call widening still works while hook is registered'
          );

          purify.removeAllHooks();
          purify.clearConfig();

          assert.equal(
            purify.sanitize('<svg><script>alert(1)</script></svg>'),
            '<svg></svg>',
            'default sanitize after element-hook removal strips <script>'
          );
        }
      );
```

该模块为每个测试新建 `DOMPurify(window)` 实例，先确认默认配置剥离脚本与事件属性，再验证钩子在本次调用内修改 `allowedTags` 或 `allowedAttributes` 可放宽校验；随后移除钩子并清理配置，断言后续默认调用重新剥离 `<script>` 与 `onclick`。这对应 GHSA-cmwh-pvxp-8882 的 allowlist 污染修复，即 `_forkSharedAllowlist` 与每次调用恢复捕获集合共同保证跨调用隔离。

## 二、IN_PLACE 的树遍历、追踪与失败关闭

### 9. 原地清洗器注入环境

原文件 `src/purify.ts` L1281-1305：
```
  const inPlaceTree = createInPlaceSanitizer({
    getAttributes,
    getChildNodes,
    getParentNode,
    getShadowRoot,
    removeChild,
    MutationObserver,
    readNodeType: _readNodeType,
    readNodeName: _readNodeName,
    isDocumentFragment: (value) => _isDocumentFragment(value),
    stripAttributeNode: _stripAttributeNode,
    isPatchLinkageAttribute: _isPatchLinkageAttribute,
    transformCase: (name) => transformCaseFunc(name),
    isAllowedAttribute: (name) =>
      Boolean(ALLOWED_ATTR[transformCaseFunc(name)]),
    isSafeForXml: () => SAFE_FOR_XML,
    getRemoved: () => DOMPurify.removed,
    createNodeIterator: (root) => _createNodeIterator(root),
    sanitizeNode(node, root) {
      _sanitizeNode(node, root);
    },
    runShadowNodeHooks(node) {
      _executeHooks(hooks.uponSanitizeShadowNode, node, null);
    },
  });
```

`inPlaceTree` 由 `createInPlaceSanitizer` 创建，注入当前实例缓存的 DOM getter（属性、子节点、父节点、shadowRoot、removeChild）、`MutationObserver`、缓存的类型与名称读取、精确属性节点剥离、补丁链接判定、配置大小写转换、当前允许属性与 `SAFE_FOR_XML` 状态、移除日志、NodeIterator、节点清洗回调及 Shadow 节点钩子。这样原地模块无需直接访问实例私有闭包变量，同时每个回调都看到本次调用的最新配置。

### 10. 原地根节点准入检查

原文件 `src/purify.ts` L2728-2753：
```
    if (inPlace) {
      inPlaceTree.neutralizePatchLinkage(dirty as Node);
      inPlaceNodes = inPlaceTree.collectLiveNodes(dirty as Node);

      /* The root must be an allowed tag and not clobbered: a parentless root
         cannot be removed, so it would come back unsanitized. Its name is read
         through the cached getter, a clobbering child could shadow it. */
      const nn = _readNodeName(dirty as Node);
      if (typeof nn === 'string') {
        const tagName = transformCaseFunc(nn);
        if (!ALLOWED_TAGS[tagName] || FORBID_TAGS[tagName]) {
          inPlaceTree.failClosed(dirty as Node, inPlaceNodes);
          throw typeErrorCreate(
            'root node is forbidden and cannot be sanitized in-place'
          );
        }
      }

      if (_isClobbered(dirty as Element)) {
        inPlaceTree.failClosed(dirty as Node, inPlaceNodes);
        throw typeErrorCreate(
          'root node is clobbered and cannot be sanitized in-place'
        );
      }

      inPlaceTree.startTracking();
```

仅当 `IN_PLACE` 开启且输入是节点时进入原地分支：先执行补丁链接预处理 `neutralizePatchLinkage`，再收集根下全部活动节点 `collectLiveNodes`。随后用缓存 getter 读取并大小写归一化根节点名，要求它在 `ALLOWED_TAGS` 中且不在 `FORBID_TAGS` 中，否则调用 `failClosed` 抽干并抛出 `TypeError`；再检查根节点 `_isClobbered`，命中同样失败关闭。通过后启动访问与回返计数追踪。

### 11. 迭代式树遍历

原文件 `src/in-place.ts` L122-149：
```
  const walkTree = function (
    root: Node,
    visit: (node: Node) => boolean | void,
    intoShadow = false
  ): void {
    const stack: Node[] = [root];

    while (stack.length > 0) {
      const node = stack.pop();
      if (visit(node) === false) {
        continue;
      }

      if (intoShadow && readNodeType(node) === NODE_TYPE.element) {
        const shadowRoot = getShadowRoot(node);
        if (isDocumentFragment(shadowRoot)) {
          stack.push(shadowRoot);
        }
      }

      const childNodes = getChildNodes(node);
      if (childNodes) {
        for (let i = childNodes.length - 1; i >= 0; --i) {
          stack.push(childNodes[i]);
        }
      }
    }
  };
```

`walkTree` 使用显式栈做深度优先遍历，避免深树递归导致调用栈溢出；先用 `readNodeType` 与缓存 `getShadowRoot` 判断节点是否为元素并读取开放 Shadow Root，再读取缓存的 `childNodes` 并逆序压栈，确保按文档顺序访问。`visit` 返回 `false` 时跳过该节点子树；`intoShadow` 为真时还会顺带访问开放 Shadow Root。

### 12. 子树中和与根节点清空

原文件 `src/in-place.ts` L185-226：
```
  const neutralizeSubtree = function (root: Node): void {
    walkTree(root, (node) => {
      if (readNodeType(node) === NODE_TYPE.element) {
        stripAttributes(node as Element, true);
      }
    });
  };

  /**
   * Fail-closed teardown of an in-place root: strip every disallowed attribute
   * in the subtree first, so nothing armed is left behind, then remove all
   * children and the root's own attributes.
   *
   * @param root the in-place root to empty
   */
  const neutralizeRoot = function (root: Node): void {
    neutralizeSubtree(root);

    const childNodes = getChildNodes(root);
    if (childNodes) {
      arrayForEach(arraySlice(childNodes), (child: Node) => {
        try {
          // Node.prototype.removeChild, so text and comments go too
          removeChild(root, child);
        } catch (_) {
          /* Best effort */
        }
      });
    }

    // Only elements have attributes; the root may be a rejected fragment
    if (readNodeType(root) === NODE_TYPE.element) {
      stripAttributes(root as Element, false);
    }
  };

  /**
   * All nodes under `root`, root first, including open shadow roots. Template
   * content is not entered, it is inert.
   *
   * @param root the in-place root
   * @return the nodes
```

`neutralizeSubtree` 遍历子树中每个元素并调用 `stripAttributes(element, true)`，按允许列表删除非白名单属性，使已经排队事件（如加载中的图片）无法触发；`neutralizeRoot` 先做同样的子树中和，再用缓存 `removeChild` 删除根的所有子节点（包括文本和注释），最后当根是元素时用 `keepAllowed=false` 清空根自身所有属性。两者是原地失败关闭与移除后中和的基础操作。

### 13. 追踪边界、重返上限与访问标记

原文件 `src/in-place.ts` L339-390：
```
  const failClosed = function (root: Node, before: Node[]): void {
    neutralizeRoot(root);
    neutralizeDiscarded(root, before);
  };

  const MAX_UNVISITED_ROUNDS = 8;
  const TREE_KEPT_CHANGING =
    'the tree kept changing during in-place sanitization; ' +
    'refusing to return it';

  /**
   * Records that _sanitizeElements processed `node`. No-op outside IN_PLACE.
   * Fails closed when a node that left the tree comes back too often.
   *
   * @param node the node being processed
   */
  const markVisited = function (node: Node): void {
    if (!visitedNodes) {
      return;
    }

    setAdd(visitedNodes, node);

    const returns = mapGet(returnCounts, node);
    if (returns === undefined) {
      return;
    }

    if (returns >= MAX_UNVISITED_ROUNDS) {
      throw typeErrorCreate(TREE_KEPT_CHANGING);
    }

    mapSet(returnCounts, node, returns + 1);
  };

  /**
   * Forgets that `node` was processed: it was removed or detached. If a hook
   * or custom element puts it back, sanitizeUnvisitedNodes handles it again.
   *
   * @param node the node that left the tree
   */
  const unmarkVisited = function (node: Node): void {
    if (!visitedNodes) {
      return;
    }

    setDelete(visitedNodes, node);

    if (mapGet(returnCounts, node) === undefined) {
      mapSet(returnCounts, node, 0);
    }
  };
```

`failClosed` 组合调用 `neutralizeRoot` 与 `neutralizeDiscarded`，保证无法返回的原地树被清空且此前移出的子树也被中和。`MAX_UNVISITED_ROUNDS` 为 8，`markVisited` 记录节点已处理；若某节点曾离开树又被放回并累计达到上限，则抛出不稳定的 `TypeError`。`unmarkVisited` 从已访问集合删除节点，并在回返计数表中首次登记为 0；这组机制用于防止钩子或自定义元素反复移动/重插节点造成无限循环。

### 14. 漏访节点补洗与轮次上限

原文件 `src/in-place.ts` L430-471：
```
  const sanitizeUnvisitedNodes = function (root: Node, before: Node[]): void {
    const visited = visitedNodes;
    /* Built lazily: usually every live node was visited */
    let original: Set<unknown> | null = null;
    const getOriginal = (): Set<unknown> => {
      if (!original) {
        original = setCreate();
        arrayForEach(before, (beforeNode: Node) => {
          setAdd(original, beforeNode);
        });
      }

      return original;
    };

    for (let round = 0; ; round++) {
      const live = collectLiveNodes(root);
      const containers: Node[] = [root];
      let pending = false;

      arrayForEach(live, (node: Node) => {
        if (readNodeType(node) === NODE_TYPE.documentFragment) {
          /* An open shadow root under the root */
          arrayPush(containers, node);
        } else if (!pending && !setHas(visited, node)) {
          pending = setHas(getOriginal(), node);
        }
      });

      if (!pending) {
        return;
      }

      if (round >= MAX_UNVISITED_ROUNDS) {
        throw typeErrorCreate(TREE_KEPT_CHANGING);
      }

      arrayForEach(containers, (container: Node, index: number) => {
        sanitizeUnvisitedIn(container, index > 0, root, getOriginal());
      });
    }
  };
```

`sanitizeUnvisitedNodes` 反复收集当前存活的节点，检查是否还有属于调用开始前 `before` 集合但不在 `visited` 中的节点；若有，则在根容器和所有开放 Shadow Root 容器内通过 `sanitizeUnvisitedIn` 对这些漏访节点执行正常清洗（Shadow 容器内先运行 `uponSanitizeShadowNode` 钩子）。每轮最多进行 8 次，超过仍发现漏访节点就抛出 `TREE_KEPT_CHANGING` 错误，由外层 `failClosed` 收尾。

## 三、节点、Shadow DOM、template 与镜像副本遍历

### 15. 单节点清洗组合

原文件 `src/purify.ts` L2518-2525：
```
  const _sanitizeNode = function (node: any, root: Node): void {
    _sanitizeElements(node, root);
    _sanitizeAttributes(node, root);

    if (_isDocumentFragment(node.content)) {
      _sanitizeShadowDOM(node.content);
    }
  };
```

`_sanitizeNode` 依次调用 `_sanitizeElements`、`_sanitizeAttributes`，若节点的 `content` 是文档片段（典型为模板元素），再调用 `_sanitizeShadowDOM(node.content)`。因此对每个元素的属性检查总是在元素本身通过元素级规则之后进行，模板内容则在节点组合完成时立即递归处理。

### 16. selectedcontent 镜像副本补洗

原文件 `src/purify.ts` L2538-2556：
```
  const _sanitizeMirrorCopies = function (root: any): void {
    if (!ALLOWED_TAGS.selectedcontent && !extraTagCheck) {
      return;
    }

    const mirrors = root.querySelectorAll?.('selectedcontent');
    if (!mirrors || mirrors.length === 0) {
      return;
    }

    arrayForEach(arraySlice(mirrors), (mirror: Element) => {
      const iterator = _createNodeIterator(mirror);
      /* The first node is the mirror itself, which the walk has handled */
      let node = iterator.nextNode();
      while ((node = iterator.nextNode())) {
        _sanitizeNode(node, mirror);
      }
    });
  };
```

浏览器会把选中的 `<option>` 子树镜像进 `<selectedcontent>`，且在清洗过程中删除或移动元素后可能重新镜像，产生晚于遍历的副本。`_sanitizeMirrorCopies` 仅在 `ALLOWED_TAGS.selectedcontent` 或 `extraTagCheck` 可能放行时运行，通过根或模板内容查询所有 `selectedcontent`，对每个镜像元素的子孙节点重新创建迭代器并调用 `_sanitizeNode`；镜像自身已由主遍历处理，因此迭代从第二个节点开始。

### 17. Shadow DOM 递归清洗与模板内容

原文件 `src/purify.ts` L2570-2610：
```
  const _sanitizeShadowDOM = function (fragment: DocumentFragment): void {
    if (SANITIZED_SHADOW_ROOTS) {
      setAdd(SANITIZED_SHADOW_ROOTS, fragment);
    }

    let shadowNode = null;
    const shadowIterator = _createNodeIterator(fragment);

    /* Execute a hook if present */
    _executeHooks(hooks.beforeSanitizeShadowDOM, fragment, null);

    while ((shadowNode = shadowIterator.nextNode())) {
      /* Execute a hook if present */
      _executeHooks(hooks.uponSanitizeShadowNode, shadowNode, null);

      _sanitizeNode(shadowNode, fragment);

      /* NodeIterator does not enter shadow trees, so walk a shadow root
         hosted inside this fragment explicitly */
      if (_readNodeType(shadowNode) === NODE_TYPE.element) {
        const innerSr = getShadowRoot(shadowNode);
        if (_isDocumentFragment(innerSr) && !_isSanitizedShadowRoot(innerSr)) {
          _sanitizeAttachedShadowRoots(innerSr);
          _sanitizeShadowDOM(innerSr);
        }
      }
    }

    _sanitizeMirrorCopies(fragment);

    /* An expression can form across text nodes once a separating element is
       removed, so scrub the fragment as a whole. Own data only: nested
       template contents and shadow roots are scrubbed by their own call.
       Runs before the hook, which should see the final fragment. */
    if (SAFE_FOR_TEMPLATES) {
      _scrubOwnCharacterData(fragment as unknown as Element);
    }

    /* Execute a hook if present */
    _executeHooks(hooks.afterSanitizeShadowDOM, fragment, null);
  };
```

`_sanitizeShadowDOM` 先把文档片段加入 `SANITIZED_SHADOW_ROOTS` 去重集合（若集合存在），执行 `beforeSanitizeShadowDOM` 钩子，然后遍历片段：每个节点先执行 `uponSanitizeShadowNode` 再 `_sanitizeNode`；若节点元素内部挂有尚未处理的开放 Shadow Root，会先遍历其中的 Shadow Root 再递归清洗。片段末尾补洗 `selectedcontent` 镜像副本，`SAFE_FOR_TEMPLATES` 时对片段自身字符数据做跨边界模板清洗，最后执行 `afterSanitizeShadowDOM` 钩子。

### 18. 附加 Shadow Root 的显式栈遍历

原文件 `src/purify.ts` L2619-2672：
```
  const _sanitizeAttachedShadowRoots = function (root: Node): void {
    /* Explicit stack, so deep trees cannot overflow the call stack. An item is
       a node to walk or a shadow root to sanitize. Items are processed in
       reverse push order: a shadow root is walked first (finding nested
       roots), then sanitized, then template content, then the children. */
    const stack: Array<{ node: Node | null; shadow: DocumentFragment | null }> =
      [{ node: root, shadow: null }];

    while (stack.length > 0) {
      const item = stack.pop();

      if (item.shadow) {
        if (!_isSanitizedShadowRoot(item.shadow)) {
          _sanitizeShadowDOM(item.shadow);
        }

        continue;
      }

      const node = item.node;
      const nodeType = _readNodeType(node);
      const isElement = nodeType === NODE_TYPE.element;

      // Children, copied now since hooks may detach siblings mid-walk
      const childNodes = getChildNodes(node);
      if (childNodes) {
        for (let i = childNodes.length - 1; i >= 0; --i) {
          stack.push({ node: childNodes[i], shadow: null });
        }
      }

      // Template content
      if (isElement) {
        const rootName = getNodeName ? getNodeName(node) : null;
        if (
          typeof rootName === 'string' &&
          transformCaseFunc(rootName) === 'template'
        ) {
          const content = (node as HTMLTemplateElement).content;
          if (_isDocumentFragment(content)) {
            stack.push({ node: content, shadow: null });
          }
        }
      }

      // Shadow root: walk it, then sanitize it (realm-safe nodeType check)
      if (isElement) {
        const sr = getShadowRoot(node);
        if (_isDocumentFragment(sr)) {
          stack.push({ node: null, shadow: sr }, { node: sr, shadow: null });
        }
      }
    }
  };
```

`NodeIterator` 不会进入 Shadow 树，因此 `_sanitizeAttachedShadowRoots` 使用显式栈，在 `root` 下按逆序压入子节点、`template` 的 `content` 与元素的开放 Shadow Root；遇到 Shadow Root 项时先检查去重集合再调用 `_sanitizeShadowDOM`。注释说明栈顺序保证先遍历 Shadow Root 以发现嵌套根，再执行清洗，随后处理模板内容与普通子节点；显式栈使很深的树也不会爆栈，并且子节点列表在压栈前复制，避免钩子在遍历中分离兄弟节点影响遍历。

## 四、Trusted Types、输入导入与返回模式

### 19. 默认策略只解析一次与输出签名

原文件 `src/purify.ts` L380-397：
```
  const _signOutput = function (html: string): string {
    return trustedTypesPolicy && RETURN_TRUSTED_TYPE
      ? _createTrustedHTML(html)
      : html;
  };

  // Resolve the default policy once; neither success nor failure is retried
  const _getDefaultTrustedTypesPolicy = function () {
    if (!defaultTrustedTypesPolicyResolved) {
      defaultTrustedTypesPolicy = _createTrustedTypesPolicy(
        trustedTypes,
        currentScript
      );
      defaultTrustedTypesPolicyResolved = true;
    }

    return defaultTrustedTypesPolicy;
  };
```

`_signOutput` 仅在活动策略存在且 `RETURN_TRUSTED_TYPE` 为真时调用 `_createTrustedHTML(html)` 给字符串输出签名，否则原样返回。`_getDefaultTrustedTypesPolicy` 用 `defaultTrustedTypesPolicyResolved` 标记确保内部默认策略只尝试创建一次，无论成功还是失败都不再重试，避免每次清洗重复调用可能被 CSP 拒绝的 `createPolicy`。

### 20. DOM 节点导入的暂存文档路径

原文件 `src/purify.ts` L2760-2802：
```
      /* An HTML body or html node takes the place of the scratch document's
         own, so the walk root has a parent as on the string path, and
         removing it does not throw. Any other root goes through the
         namespace check below. */
      const isHtmlElement =
        importedNode.nodeType === NODE_TYPE.element &&
        _readNamespaceURI(importedNode) === HTML_NAMESPACE;
      if (
        isHtmlElement &&
        scratchDocument.body &&
        importedNode.nodeName === 'BODY'
      ) {
        scratchDocument.documentElement.replaceChild(
          importedNode,
          scratchDocument.body
        );
        body = importedNode;
      } else if (isHtmlElement && importedNode.nodeName === 'HTML') {
        scratchDocument.replaceChild(
          importedNode,
          scratchDocument.documentElement
        );
        body = importedNode;
      } else {
        // eslint-disable-next-line unicorn/prefer-dom-node-append
        body.appendChild(importedNode);
      }

      /* Clonable shadow roots are copied by importNode(), and the iterator
         does not enter them. Walk from `body`: an imported fragment was
         emptied into it by the appendChild() above. */
      _sanitizeAttachedShadowRoots(body);
    } else {
      /* Exit directly if we have nothing to do */
      if (
        !RETURN_DOM &&
        !SAFE_FOR_TEMPLATES &&
        !WHOLE_DOCUMENT &&
        // eslint-disable-next-line unicorn/prefer-includes
        dirty.indexOf('<') === -1
      ) {
        return _signOutput(dirty);
      }
```

对非原地 DOM 节点输入，代码在暂存文档中 `importNode(dirty, true)`：若导入的是 HTML 命名空间的 `BODY` 或 `HTML` 元素，则替换暂存文档对应节点，否则追加到 body 暂存；随后从 `body` 开始调用 `_sanitizeAttachedShadowRoots`，因为 `importNode` 会复制可克隆的开放 Shadow Root，而迭代器不会进入它们。字符串分支在允许跳过时（非 DOM 返回、非模板清洗、非整文档且不含 `<`）会直接返回经签名的输入。

### 21. 主遍历的异常收尾与资源清理

原文件 `src/purify.ts` L2820-2848：
```
    try {
      if (inPlace) {
        mirrorObserver = inPlaceTree.observeMirrorTargets(inPlaceNodes);
        _sanitizeAttachedShadowRoots(dirty as Node);
      }

      const nodeIterator = _createNodeIterator(walkRoot);
      while ((currentNode = nodeIterator.nextNode())) {
        _sanitizeNode(currentNode, walkRoot);
      }

      if (inPlace) {
        inPlaceTree.sanitizeUnvisitedNodes(dirty as Node, inPlaceNodes);
      } else {
        _sanitizeMirrorCopies(body);
      }
    } catch (error) {
      if (inPlace) {
        inPlaceTree.failClosed(dirty as Node, inPlaceNodes);
      }

      throw error;
    } finally {
      if (mirrorObserver) {
        inPlaceTree.neutralizeMirrorCopies(mirrorObserver);
      }

      inPlaceTree.restoreTracking(outerTracking);
    }
```

主遍历在 `try` 中启动原地镜像观察器、先处理附加 Shadow Root、用 `_createNodeIterator(walkRoot)` 遍历并逐节点调用 `_sanitizeNode`；原地模式结束后补洗漏访节点，非原地模式则补洗 `selectedcontent` 镜像。`catch` 中原地模式执行 `failClosed` 后再抛错；`finally` 中断开镜像观察器并中和新增/移出的镜像副本，同时恢复外层调用的访问追踪状态。

### 22. 原地返回与舍弃根检查

原文件 `src/purify.ts` L2850-2895：
```
    if (inPlace) {
      // A removed root has no safe state to return
      if (inPlaceTree.neutralizeDiscarded(dirty as Node, inPlaceNodes)) {
        throw typeErrorCreate(
          'a node selected for removal could not be safely returned; ' +
            'refusing to sanitize in place'
        );
      }

      if (SAFE_FOR_TEMPLATES) {
        _scrubTemplateExpressions(dirty as Element);
      }

      return dirty;
    }

    /* Return sanitized string or DOM */
    if (RETURN_DOM) {
      if (SAFE_FOR_TEMPLATES) {
        _scrubTemplateExpressions(body);
      }

      if (RETURN_DOM_FRAGMENT) {
        returnNode = createDocumentFragment.call(body.ownerDocument);

        while (body.firstChild) {
          // eslint-disable-next-line unicorn/prefer-dom-node-append
          returnNode.appendChild(body.firstChild);
        }
      } else {
        returnNode = body;
      }

      if (ALLOWED_ATTR.shadowroot || ALLOWED_ATTR.shadowrootmode) {
        /*
          AdoptNode() is not used because internal state is not reset
          (e.g. the past names map of a HTMLFormElement), this is safe
          in theory but we would rather not risk another attack vector.
          The state that is cloned by importNode() is explicitly defined
          by the specs.
        */
        returnNode = importNode.call(originalDocument, returnNode, true);
      }

      return returnNode;
    }
```

原地分支若 `neutralizeDiscarded` 发现根节点已被移除则抛出 `TypeError`，表示无法安全返回；否则在 `SAFE_FOR_TEMPLATES` 下对根调用 `_scrubTemplateExpressions`，最后原样返回输入的 `dirty`。非原地 `RETURN_DOM` 分支先按需清洗模板表达式；若 `RETURN_DOM_FRAGMENT` 为真则新建文档片段并把 body 子节点逐个移入；若允许的属性含 `shadowroot` 或 `shadowrootmode`，则用原始文档的 `importNode` 把结果重新导入到调用方文档，最后返回元素或片段。

### 23. 字符串序列化、DOCTYPE 与最终签名

原文件 `src/purify.ts` L2897-2918：
```
    /* Scrub our tree, not the markup: a regex over markup cuts through
       tags. Template content was already scrubbed by _sanitizeShadowDOM. */
    if (SAFE_FOR_TEMPLATES) {
      _scrubOwnCharacterData(body);
    }

    let serializedHTML = WHOLE_DOCUMENT ? body.outerHTML : body.innerHTML;

    /* Serialize doctype if allowed */
    if (
      WHOLE_DOCUMENT &&
      ALLOWED_TAGS['!doctype'] &&
      body.ownerDocument &&
      body.ownerDocument.doctype &&
      body.ownerDocument.doctype.name &&
      regExpTest(EXPRESSIONS.DOCTYPE_NAME, body.ownerDocument.doctype.name)
    ) {
      serializedHTML =
        '<!DOCTYPE ' + body.ownerDocument.doctype.name + '>\n' + serializedHTML;
    }

    return _signOutput(serializedHTML);
```

字符串返回路径在 `SAFE_FOR_TEMPLATES` 开启时调用 `_scrubOwnCharacterData(body)`，只清洗 body 自身拥有的字符数据，避免对 HTML 标记做会切断标签的正则替换；模板内容此前已由 ShadowDOM 遍历处理。序列化时 `WHOLE_DOCUMENT` 使用 `outerHTML`，否则使用 `innerHTML`；整文档下只有 `!doctype` 在 `ALLOWED_TAGS` 中且文档 doctype 名称匹配 `^html$` 才补写 `<!DOCTYPE html>`，最终通过 `_signOutput` 签名返回。

### 24. Trusted Types 返回类型测试

原文件 `test/test-suite.js` L5686-5705：
```
    QUnit.test('return type varies by engine when true', (assert) => {
      const clean = DOMPurify.sanitize('<b>hello goodbye</b>', {
        RETURN_TRUSTED_TYPE: true,
      });
      // In a TT-aware browser this is a TrustedHTML; in jsdom and engines
      // without the API it falls back to a plain string.
      assert.contains(typeof clean, ['TrustedHTML', 'string', 'object']);
    });

    QUnit.test('RETURN_TRUSTED_TYPE=false returns string', (assert) => {
      const clean = DOMPurify.sanitize('<b>hello goodbye</b>', {
        RETURN_TRUSTED_TYPE: false,
      });
      assert.equal(typeof clean, 'string');
    });

    QUnit.test('default (no flag) returns string', (assert) => {
      const clean = DOMPurify.sanitize('<b>hello goodbye</b>');
      assert.equal(typeof clean, 'string');
    });
```

测试覆盖 `RETURN_TRUSTED_TYPE` 的三种情形：开启时结果类型在不同引擎中可能为 `TrustedHTML`、字符串或对象；显式设为假时返回字符串；省略该选项时默认返回字符串。这对应 `_signOutput` 的判定条件——只有同时存在可用策略与 `RETURN_TRUSTED_TYPE` 为真时才签名，且没有 Trusted Types 的 Node/jsdom 环境会自然退化为普通字符串。

### 25. RETURN_DOM 的 body、整文档与 shadowroot 属性行为

原文件 `test/test-suite.js` L2370-2402：
```
    QUnit.test('returns sanitized body element', (assert) => {
      assert.equal(
        DOMPurify.sanitize('<a>123<b>456</b></a>', { RETURN_DOM: true })
          .outerHTML,
        '<body><a>123<b>456</b></a></body>'
      );
      assert.equal(
        DOMPurify.sanitize('<a>123<b>456<script>alert(1)</script></b></a>', {
          RETURN_DOM: true,
        }).outerHTML,
        '<body><a>123<b>456</b></a></body>'
      );
    });

    QUnit.test(
      'RETURN_DOM + WHOLE_DOCUMENT returns sanitized html element',
      (assert) => {
        assert.equal(
          DOMPurify.sanitize('<a>123<b>456</b></a>', {
            RETURN_DOM: true,
            WHOLE_DOCUMENT: true,
          }).outerHTML,
          '<html><head></head><body><a>123<b>456</b></a></body></html>'
        );
        assert.equal(
          DOMPurify.sanitize('<a>123<b>456<script>alert(1)</script></b></a>', {
            RETURN_DOM: true,
            WHOLE_DOCUMENT: true,
          }).outerHTML,
          '<html><head></head><body><a>123<b>456</b></a></body></html>'
        );
      }
    );
```

测试验证 `RETURN_DOM: true` 返回的 `outerHTML` 是带 `<body>` 包装的清洗结果，遇到脚本元素会被剥离；同时开启 `WHOLE_DOCUMENT` 时返回 `<html><head></head><body>...</body></html>` 根元素。该测试对字符串输入解析得到的 body 与整文档返回路径给出可观察契约，也说明 `RETURN_DOM` 与 `RETURN_DOM_FRAGMENT` 共享 `RETURN_DOM` 内部标志。
