/* Offline reader, no build step or third-party dependency.
 * The backend is read-only. Only UI preferences (last document) enter localStorage;
 * all knowledge content comes from the documented /api endpoints.
 */
"use strict";
(() => {
  const $ = (id) => document.getElementById(id);
  const kinds = { explanation: "机制说明", code: "代码", shell: "命令", config: "配置", query: "查询", assertion: "断言", procedure: "操作步骤", document: "文档" };
  const labels = { environment: "环境", environments: "环境", platform: "平台", platforms: "平台", version: "版本", versions: "适用版本", prerequisites: "前提", conditions: "条件", limitations: "限制", shell: "Shell", tools: "工具", purpose: "用途", scope: "范围", target: "目标", affected_versions: "受影响版本", type: "类型", status: "状态", content: "内容", evidence_status: "证据状态", expected: "预期", observed: "观测", description: "说明", license: "许可", identifier: "许可标识", reason: "原因", locator: "定位", path: "文件", line_start: "起始行", line_end: "结束行", operating_system: "操作系统", software: "软件", stack: "技术栈" };
  const state = { documents: [], groups: [], topics: new Map(), results: [], document: null, fragment: null, selected: "", q: "", browseLimit: 20, offset: 0, searchKey: "", matched: 0, browsing: true, searchSerial: 0, docSerial: 0, fragmentSerial: 0, controller: null, activeTab: "document" };
  let toastTimer;

  // Use textContent for API strings. The Markdown subset below never inserts raw HTML.
  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = String(text);
    return node;
  }
  function button(text, className, action) {
    const node = el("button", className, text); node.type = "button";
    node.addEventListener("click", action); return node;
  }
  function values(value) {
    if (value === null || value === undefined || value === "") return "未记录";
    if (Array.isArray(value)) return value.map(values).join("、") || "未记录";
    if (typeof value === "object") return Object.entries(value).map(([key, item]) => `${labels[key] || key}：${values(item)}`).join("；") || "未记录";
    return String(value);
  }
  function topicTitle(id) { return state.topics.get(id) || id; }
  function fileUrl(path) { return `/file?path=${encodeURIComponent(path)}`; }
  function safeUrl(raw) {
    try {
      const url = new URL(raw, location.origin);
      return ["http:", "https:"].includes(url.protocol) ? url.href : null;
    } catch { return null; }
  }
  function link(text, url, className) {
    const node = el("a", className, text); const safe = safeUrl(url);
    if (safe) { node.href = safe; node.target = "_blank"; node.rel = "noopener noreferrer"; }
    return node;
  }
  async function api(path, params = {}, signal) {
    const url = new URL(path, location.origin);
    for (const [key, value] of Object.entries(params)) url.searchParams.set(key, value);
    const response = await fetch(url, { signal, headers: { Accept: "application/json" } });
    if (!response.ok) {
      let detail = "";
      try { const body = await response.json(); detail = typeof body.error === "string" ? body.error : ""; } catch { /* Status alone remains useful for non-JSON errors. */ }
      throw new Error(detail || `本地服务返回 ${response.status}`);
    }
    return response.json();
  }
  function toast(text) {
    clearTimeout(toastTimer); $("toast").textContent = text; $("toast").hidden = false;
    toastTimer = setTimeout(() => { $("toast").hidden = true; }, 3000);
  }
  async function copy(text) {
    try {
      if (navigator.clipboard && window.isSecureContext) await navigator.clipboard.writeText(text);
      else {
        // localhost normally supports Clipboard; this path also covers older browsers.
        const area = el("textarea"); area.value = text; area.style.position = "fixed"; area.style.opacity = "0";
        document.body.append(area); area.select(); const ok = document.execCommand("copy"); area.remove();
        if (!ok) throw new Error("copy rejected");
      }
      toast("已复制"); return true;
    } catch { toast("复制失败，请选中文字后手动复制"); return false; }
  }
  function empty(container, title, detail, retry) {
    const box = el("div", "empty-state"); box.append(el("strong", "", title), el("p", "", detail));
    if (retry) box.append(button("重新加载", "button", retry));
    container.replaceChildren(box);
  }
  function updateHash(docId = "", fragmentId = "") {
    const hash = new URLSearchParams();
    if (state.q) hash.set("q", state.q);
    if ($("topic-filter").value) hash.set("topic", $("topic-filter").value);
    if ($("kind-filter").value) hash.set("kind", $("kind-filter").value);
    if (docId) hash.set("doc", docId);
    if (fragmentId) hash.set("frag", fragmentId);
    // replaceState prevents one history entry per filter render; explicit selections push.
    const next = `#${hash}`;
    if (location.hash !== next) history.pushState(null, "", next);
  }

  function collectTree(groups) {
    const docs = new Map();
    groups.forEach((group) => (group.children || []).forEach((branch) => (branch.documents || []).forEach((doc) => {
      if (!docs.has(doc.id)) docs.set(doc.id, { ...doc, trail: [group.title, branch.title] });
    })));
    state.documents = [...docs.values()];
  }
  function renderTree() {
    const nav = $("topic-tree"); nav.replaceChildren();
    if (!state.groups.length) { empty(nav, "目录还没有资料", "入库后重新加载即可浏览。", boot); return; }
    for (const group of state.groups) {
      const details = el("details", "tree-group");
      const summary = el("summary", "", group.title);
      const count = (group.children || []).reduce((n, branch) => n + (branch.documents || []).length, 0);
      summary.append(el("span", "tree-count", count)); details.append(summary);
      for (const branch of group.children || []) {
        const child = el("details", "tree-branch"); const head = el("summary", "", branch.title);
        head.append(el("span", "tree-count", (branch.documents || []).length)); child.append(head);
        // Populate file rows only when a branch opens; large catalogues stay responsive.
        child.addEventListener("toggle", () => {
          if (!child.open || child.dataset.ready) return;
          child.dataset.ready = "true"; const list = el("ul", "tree-docs");
          for (const doc of branch.documents || []) {
            const li = el("li"); const item = button(doc.title, "tree-doc", () => openDocument(doc.id));
            item.dataset.doc = doc.id; item.title = doc.path || doc.title;
            if (doc.id === state.document?.id) item.setAttribute("aria-current", "page");
            li.append(item); list.append(li);
          }
          child.append(list);
        });
        details.append(child);
      }
      nav.append(details);
    }
  }
  function selectTree(docId) {
    document.querySelectorAll(".tree-doc").forEach((node) => {
      if (node.dataset.doc === docId) node.setAttribute("aria-current", "page");
      else node.removeAttribute("aria-current");
    });
  }
  async function search({ more = false, syncHash = true } = {}) {
    if (more && $("results").getAttribute("aria-busy") === "true") return;
    state.q = $("search-input").value.trim();
    const topic = $("topic-filter").value, kind = $("kind-filter").value;
    const key = JSON.stringify([state.q, topic, kind]);
    // A changed query/filter always starts a fresh sequence, even if the user
    // edited the input then pressed the previous results' “more” button.
    if (key !== state.searchKey) more = false;
    state.searchKey = key;
    const serial = ++state.searchSerial;
    state.controller?.abort(); state.controller = new AbortController();
    state.browsing = !state.q && !kind;
    if (!more) {
      state.browseLimit = 20; state.offset = 0; state.results = []; state.matched = 0;
    } else if (state.browsing) state.browseLimit += 20;
    // Request only the next fixed-size page; commit it only after the serial check.
    const offset = more && !state.browsing ? state.results.length : 0;
    state.offset = offset;
    $("results").setAttribute("aria-busy", "true");
    $("results-count").textContent = "正在读取…"; $("load-more").hidden = true;
    $("load-more").textContent = "显示更多";
    if (!more) empty($("results"), "正在读取资料", "请稍候…");
    $("reset-filters").hidden = !state.q && !topic && !kind;
    if (syncHash) updateHash(state.document?.id || "", state.fragment?.id || "");
    try {
      if (state.browsing) {
        state.results = state.documents.filter((doc) => !topic || (doc.topics || []).includes(topic));
        state.matched = state.results.length;
      } else {
        const data = await api("/api/search", { q: state.q, topic, kind, limit: 20, offset }, state.controller.signal);
        if (serial !== state.searchSerial) return;
        state.results = more ? state.results.concat(data.results || []) : data.results || [];
        state.offset = state.results.length;
        state.matched = Number(data.matched ?? state.results.length);
      }
      if (serial !== state.searchSerial) return;
      renderResults();
    } catch (error) {
      if (error.name === "AbortError" || serial !== state.searchSerial) return;
      if (more && state.results.length) {
        // Failed pages never advance the offset or discard previously read rows.
        $("results-count").textContent = `后续读取失败 · 已显示 ${state.results.length} 条`;
        $("load-more").textContent = "重试加载"; $("load-more").hidden = false;
        toast(error.message);
      } else {
        $("results-count").textContent = "读取失败";
        empty($("results"), "搜索未完成", error.message, () => search());
      }
    } finally {
      if (serial === state.searchSerial) {
        state.controller = null;
        $("results").setAttribute("aria-busy", "false");
      }
    }
  }
  function renderResults() {
    const shown = state.browsing ? state.results.slice(0, state.browseLimit) : state.results;
    $("results-title").textContent = state.browsing ? ($("topic-filter").value ? topicTitle($("topic-filter").value) : "全部文档") : "搜索结果";
    $("results-count").textContent = `共 ${state.matched.toLocaleString("zh-CN")} ${state.browsing ? "份文档" : "条片段"}${state.matched > shown.length ? ` · 已显示 ${shown.length} 条` : ""}`;
    const list = $("results"); list.replaceChildren();
    if (!shown.length) {
      empty(list, "没有找到相符资料", state.browsing ? "可清除主题筛选，或从学科目录选取文档。" : "试试英文术语、字段名或更短的关键词，也可清除类型和主题筛选。");
    }
    for (const result of shown) {
      const item = button("", "result-item", () => openDocument(state.browsing ? result.id : result.doc_id, state.browsing ? null : result));
      item.dataset.result = result.id;
      const meta = el("span", "result-meta");
      meta.append(el("span", "kind-label", state.browsing ? "文档" : kinds[result.kind] || result.kind || "片段"));
      const topics = el("span", "result-topic", (result.topics || []).map(topicTitle).join(" / ")); meta.append(topics);
      if (!state.browsing && result.evidence_status) {
        meta.append(el("span", "result-evidence", `证据状态：${result.evidence_status}`));
      }
      if (!state.browsing && result.applicable_version) {
        meta.append(el("span", "result-version", `适用版本：${result.applicable_version}`));
      }
      item.append(meta, el("span", "result-title", result.title));
      if (state.browsing) item.append(el("span", "result-path", result.trail?.join(" / ") || result.path || ""));
      else item.append(el("span", "result-preview", (result.text || "").replace(/```[^\n]*\n?/g, "").replace(/[#*`]/g, "").slice(0, 260)));
      if (state.selected === result.id || (state.browsing && state.document?.id === result.id)) item.setAttribute("aria-current", "true");
      list.append(item);
    }
    $("load-more").hidden = shown.length >= state.matched;
  }

  // A deliberately small Markdown renderer: fenced code, headings, lists, quotes,
  // tables and links. Unknown/raw HTML stays readable text, never executable markup.
  function appendInline(parent, text) {
    const pattern = /(`+)([^`]+)\1|\*\*([^*]+)\*\*|!\[([^\]]*)\]\(([^)]+)\)|\[([^\]]+)\]\(([^)]+)\)/g;
    let cursor = 0, match;
    while ((match = pattern.exec(text))) {
      parent.append(document.createTextNode(text.slice(cursor, match.index)));
      if (match[2] !== undefined) parent.append(el("code", "", match[2]));
      else if (match[3] !== undefined) parent.append(el("strong", "", match[3]));
      else if (match[5] !== undefined) {
        const asset = resolveAsset(match[5]);
        if (asset && /\.(png|jpe?g|gif|webp|avif|bmp|svg)$/i.test(asset)) {
          const image = el("img"); image.src = fileUrl(asset); image.alt = match[4] || "文档图件"; image.loading = "lazy";
          image.tabIndex = 0; image.addEventListener("click", () => openFigure(asset, image.alt));
          image.addEventListener("keydown", (event) => { if (event.key === "Enter") openFigure(asset, image.alt); });
          image.addEventListener("error", () => image.replaceWith(link(`查看图件：${image.alt}`, fileUrl(asset))), { once: true });
          parent.append(image);
        } else parent.append(el("span", "quiet", `［图件：${match[4] || match[5]}，见附件或来源］`));
      } else {
        const raw = match[7], asset = resolveAsset(raw);
        if (raw.startsWith("#")) parent.append(el("span", "", match[6]));
        else if (asset) parent.append(localLink(match[6], asset));
        else if (/^https?:\/\//i.test(raw)) parent.append(link(match[6], raw));
        else {
          const local = resolveLocal(raw);
          parent.append(local ? localLink(match[6], local) : el("span", "", `${match[6]} (${raw})`));
        }
      }
      cursor = pattern.lastIndex;
    }
    parent.append(document.createTextNode(text.slice(cursor)));
  }
  function resolveAsset(raw) {
    if (!raw || /^(?:https?:|data:|javascript:|#)/i.test(raw)) return null;
    const clean = raw.replace(/^\.\//, "");
    const assets = state.document?.assets || [];
    const match = assets.find((asset) => asset.path === clean || asset.original_name === clean || asset.path.endsWith(`/${clean}`));
    // Resolve only server-declared attachments, not arbitrary links from upstream Markdown.
    if (match) return match.path;
    return resolveLocal(raw);
  }
  function resolveLocal(raw) {
    if (!raw || /^(?:[a-z][a-z0-9+.-]*:|\/\/|#)/i.test(raw)) return null;
    const current = state.document?.path;
    if (!current) return null;
    try {
      // 路径直接指向库中的文件，不经过文档编号或额外的映射记录。
      const base = new URL(`/${current.split("/").map(encodeURIComponent).join("/")}`, location.origin);
      const resolved = new URL(raw.replace(/^<|>$/g, ""), base);
      const path = decodeURIComponent(resolved.pathname).replace(/^\//, "");
      return /^(?:知识库|学习任务|项目文档)\//.test(path) ? path : null;
    } catch { return null; }
  }
  function localLink(text, path) {
    const node = link(text, fileUrl(path));
    if (/\.(?:md|rst|adoc|txt|html?)$/i.test(path)) {
      node.addEventListener("click", (event) => {
        if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
        // README 也可直接阅读，课程顺序不必混进全文搜索计数。
        if (/^(?:知识库|学习任务)\//.test(path)) { event.preventDefault(); openDocument(path); }
      });
    }
    return node;
  }
  function codeBlock(code, language) {
    const box = el("div", "code-block"), toolbar = el("div", "code-toolbar");
    const copyButton = button("复制代码", "", async () => { if (await copy(code)) { copyButton.textContent = "已复制"; setTimeout(() => { copyButton.textContent = "复制代码"; }, 1800); } });
    toolbar.append(el("span", "", language || "纯文本"), copyButton);
    const pre = el("pre"); pre.tabIndex = 0; pre.setAttribute("aria-label", `${language || "纯文本"}代码，可横向滚动`);
    pre.append(el("code", "", code)); box.append(toolbar, pre); return box;
  }
  function markdown(text) {
    const root = el("div", "document-body"), lines = String(text || "").replace(/\r\n?/g, "\n").split("\n");
    const tableCells = (line) => line.trim().replace(/^\|/, "").replace(/\|$/, "").split(/(?<!\\)\|/).map((cell) => cell.trim().replace(/\\\|/g, "|"));
    let i = 0;
    while (i < lines.length) {
      const line = lines[i];
      if (!line.trim()) { i++; continue; }
      // 只隐藏本库自动导航的边界标记，不把其他上游 HTML 当作可执行内容。
      if (/^\s*<!-- kb-navigation:(?:start|end) -->\s*$/.test(line)) { i++; continue; }
      const fence = line.match(/^\s*(`{3,}|~{3,})(.*)$/);
      if (fence) {
        const code = []; i++;
        while (i < lines.length && !new RegExp(`^\\s*${fence[1][0]}{${fence[1].length},}\\s*$`).test(lines[i])) code.push(lines[i++]);
        i++; root.append(codeBlock(code.join("\n"), fence[2].trim())); continue;
      }
      const heading = line.match(/^(#{1,6})\s+(.+?)(?:\s+#+)?$/);
      if (heading) { const node = el(`h${Math.min(heading[1].length + 1, 6)}`); appendInline(node, heading[2]); root.append(node); i++; continue; }
      if (/^\s*([-*_])(?:\s*\1){2,}\s*$/.test(line)) { root.append(el("hr")); i++; continue; }
      if (i + 1 < lines.length && line.includes("|") && /^\s*\|?\s*:?-{3,}:?\s*(?:\|\s*:?-{3,}:?\s*)+\|?\s*$/.test(lines[i + 1])) {
        const wrap = el("div", "table-scroll"), table = el("table"), head = el("thead"), tr = el("tr");
        for (const cell of tableCells(line)) { const th = el("th"); th.scope = "col"; appendInline(th, cell); tr.append(th); }
        head.append(tr); table.append(head); const body = el("tbody"); i += 2;
        while (i < lines.length && lines[i].includes("|") && lines[i].trim()) {
          const row = el("tr"); for (const cell of tableCells(lines[i++])) { const td = el("td"); appendInline(td, cell); row.append(td); } body.append(row);
        }
        table.append(body); wrap.append(table); root.append(wrap); continue;
      }
      if (/^\s*>\s?/.test(line)) {
        const quote = el("blockquote");
        while (i < lines.length && /^\s*>\s?/.test(lines[i])) { const p = el("p"); appendInline(p, lines[i++].replace(/^\s*>\s?/, "")); quote.append(p); }
        root.append(quote); continue;
      }
      const listItem = line.match(/^\s*(?:([-+*])|\d+[.)])\s+(.+)$/);
      if (listItem) {
        const list = el(listItem[1] ? "ul" : "ol");
        while (i < lines.length) {
          const item = lines[i].match(/^\s*(?:([-+*])|\d+[.)])\s+(.+)$/);
          if (!item || Boolean(item[1]) !== Boolean(listItem[1])) break;
          const li = el("li"); appendInline(li, item[2]); list.append(li); i++;
        }
        root.append(list); continue;
      }
      // Consecutive prose lines remain one paragraph; explicit newlines are preserved.
      const paragraph = el("p");
      do {
        appendInline(paragraph, lines[i++]);
        if (i < lines.length && lines[i].trim() && !/^(?:#{1,6}\s|\s*```|\s*~~~|\s*>|\s*[-+*]\s|\s*\d+[.)]\s)/.test(lines[i])) paragraph.append(el("br")); else break;
      } while (i < lines.length && lines[i].trim());
      root.append(paragraph);
    }
    if (!root.childNodes.length) root.append(el("p", "quiet", "此条目未提供正文，可查看来源与附件。"));
    return root;
  }

  async function openDocument(id, fragment = null, { syncHash = true, mobileFocus = true } = {}) {
    if (!id) return;
    const serial = ++state.docSerial; ++state.fragmentSerial;
    state.selected = fragment?.id || id; state.fragment = fragment; state.activeTab = fragment ? "fragment" : "document";
    renderResults();
    const reader = $("reader"); reader.setAttribute("aria-busy", "true");
    empty(reader, "正在打开文档", "读取正文、适用条件与出处…");
    if (syncHash) updateHash(id, fragment?.id || "");
    try {
      const doc = await api("/api/document", { id });
      if (serial !== state.docSerial) return;
      state.document = doc;
      try { localStorage.setItem("cskf-last-document", id); } catch { /* Private browsing may disable storage. */ }
      renderDocument(); selectTree(id); renderResults(); reader.scrollTop = 0;
      document.title = `${doc.title} · 网安知识库`;
      if (mobileFocus && matchMedia("(max-width: 699px)").matches) { reader.scrollIntoView({ block: "start" }); reader.focus({ preventScroll: true }); }
      if (matchMedia("(max-width: 999px)").matches) { document.querySelector(".workspace").classList.remove("tree-open"); $("tree-toggle").setAttribute("aria-expanded", "false"); }
    } catch (error) {
      if (serial !== state.docSerial) return;
      empty(reader, "文档读取失败", `${error.message}。目录和搜索仍可继续使用。`, () => openDocument(id, fragment));
    } finally { if (serial === state.docSerial) reader.setAttribute("aria-busy", "false"); }
  }
  function metadataRow(dl, title, value) {
    dl.append(el("dt", "", title)); const dd = el("dd");
    if (value instanceof Node) dd.append(value); else dd.textContent = values(value);
    dl.append(dd);
  }
  function evidence(outcome) {
    if (!outcome) return "未记录实测证据";
    return values(outcome);
  }
  function renderDocument() {
    const doc = state.document; if (!doc) return;
    const shell = el("article", "document-shell"), breadcrumb = el("nav", "breadcrumb"); breadcrumb.setAttribute("aria-label", "当前位置");
    const found = state.documents.find((item) => item.id === doc.id);
    for (const part of ["知识库", ...(found?.trail || [])]) breadcrumb.append(el("span", "", part));
    shell.append(breadcrumb); const heading = el("header", "document-heading"); heading.append(el("h2", "", doc.title));
    const tags = el("div", "tags"); for (const topic of doc.topics || []) tags.append(el("span", "tag", topicTitle(topic))); heading.append(tags);
    const actions = el("div", "document-actions");
    if (doc.path) actions.append(link("打开正文文件 ↗", fileUrl(doc.path), "button"));
    actions.append(button("复制引用链接", "button", () => copy(location.href)));
    heading.append(actions);
    if (doc.path) heading.append(el("p", "result-path", doc.path));
    shell.append(heading);
    if (state.fragment) {
      const tabs = el("div", "reader-tabs"); tabs.setAttribute("aria-label", "阅读范围");
      for (const [id, title] of [["fragment", "命中片段"], ["document", "完整文档"]]) {
        const tab = button(title, "", () => { state.activeTab = id; renderDocument(); }); tab.setAttribute("aria-pressed", String(state.activeTab === id)); tabs.append(tab);
      }
      shell.append(tabs);
    }
    if (state.fragment && state.activeTab === "fragment") {
      const fragment = state.fragment, note = el("div", "fragment-notice");
      note.append(el("strong", "", fragment.title || "选定片段"), el("span", "", `${kinds[fragment.kind] || fragment.kind || "片段"} · ${fragment.id}`));
      if (fragment.applicability && Object.keys(fragment.applicability).length) note.append(el("div", "", `片段适用条件：${values(fragment.applicability)}`));
      if (fragment.outcome) note.append(el("div", "", `片段证据：${evidence(fragment.outcome)}`));
      shell.append(note, markdown(fragment.text)); appendReferences(shell, fragment.references);
    } else shell.append(markdown(doc.text));
    if (doc.fragments?.length) {
      const section = el("section", "fragments-section"); section.append(el("h3", "", `文档片段 · ${doc.fragments.length}`));
      for (const fragment of doc.fragments) {
        const row = button("", "fragment-link", () => openFragment(fragment.id)); row.append(el("span", "", kinds[fragment.kind] || fragment.kind || "片段"), document.createTextNode(fragment.title || fragment.id)); section.append(row);
      }
      shell.append(section);
    }
    appendAssets(shell, doc.assets || []); $("reader").replaceChildren(shell);
  }
  async function openFragment(id, { syncHash = true } = {}) {
    const serial = ++state.fragmentSerial; const docSerial = state.docSerial;
    toast("正在读取片段…");
    try {
      const data = await api("/api/fragment", { id });
      if (serial !== state.fragmentSerial || docSerial !== state.docSerial) return;
      const fragment = { ...(data.meta || {}), ...(data.outcome ? { outcome: data.outcome } : {}), id, text: data.text, doc_id: data.doc_id };
      if (data.doc_id && data.doc_id !== state.document?.id) return openDocument(data.doc_id, fragment);
      state.fragment = fragment; state.selected = id; state.activeTab = "fragment";
      if (syncHash) updateHash(state.document.id, id);
      renderDocument(); renderResults(); $("reader").scrollTop = 0; toast("已打开片段");
      if (matchMedia("(max-width: 699px)").matches) $("reader").scrollIntoView({ block: "start" });
    } catch (error) { toast(`片段读取失败：${error.message}`); }
  }
  function appendReferences(parent, references) {
    if (!references?.length) return;
    const section = el("section", "references-section"); section.append(el("h3", "", "片段定位与引用")); const list = el("ul");
    for (const reference of references) { const item = el("li", "", values(reference)); list.append(item); }
      section.append(list); parent.append(section);
  }
  function appendAssets(parent, assets) {
    if (!assets.length) return;
    const section = el("section", "assets-section"); section.append(el("h3", "", `图件与附件 · ${assets.length}`)); const grid = el("div", "asset-grid");
    for (const asset of assets) {
      if (!asset.path) continue;
      const name = asset.original_name || asset.path.split("/").pop(), item = el("div", "asset-item");
      const image = /\.(?:png|jpe?g|gif|webp|bmp|avif|svg)$/i.test(asset.path);
      if (image) {
        const view = button("", "asset-view", () => openFigure(asset.path, name)); view.setAttribute("aria-label", `查看原图：${name}`);
        const img = el("img"); img.src = fileUrl(asset.path); img.alt = name; img.loading = "lazy";
        img.addEventListener("error", () => { view.replaceChildren(el("span", "quiet", "预览不可用 · 打开原文件")); }, { once: true });
        view.append(img); item.append(view);
      }
      const info = el("div", "asset-info"); info.append(el("strong", "", name));
      if (asset.role) info.append(el("p", "", `用途：${asset.role}`));
      if (asset.description_status) info.append(el("p", "", `说明状态：${values(asset.description_status)}`));
      info.append(link(/\.pdf$/i.test(asset.path) ? "查看 PDF 原文件 ↗" : "打开原文件 ↗", fileUrl(asset.path))); item.append(info); grid.append(item);
    }
    section.append(grid); parent.append(section);
  }
  function openFigure(path, name) {
    $("figure-title").textContent = name; $("figure-image").src = fileUrl(path); $("figure-image").alt = name; $("figure-original").href = fileUrl(path);
    $("figure-dialog").showModal();
  }
  async function restoreHash({ initial = false } = {}) {
    const hash = new URLSearchParams(location.hash.slice(1));
    $("search-input").value = hash.get("q") || "";
    const topic = hash.get("topic") || ""; $("topic-filter").value = state.topics.has(topic) ? topic : "";
    $("kind-filter").value = kinds[hash.get("kind")] ? hash.get("kind") : "";
    await search({ syncHash: false });
    let id = hash.get("doc");
    if (!id && initial && !hash.get("q")) {
      try { id = localStorage.getItem("cskf-last-document"); } catch { /* 阅读偏好可不保存。 */ }
      if (!id || /^(?:doc-|frag-)/.test(id)) id = "知识库/基础教程/README.md";
      if (!topic) { $("topic-filter").value = state.topics.has("基础教程") ? "基础教程" : ""; await search({ syncHash: false }); }
    }
    if (id) {
      await openDocument(id, null, { syncHash: false, mobileFocus: !initial });
      if (hash.get("frag") && state.document?.id === id) await openFragment(hash.get("frag"), { syncHash: false });
    }
  }
  async function boot() {
    const [stats, tree] = await Promise.allSettled([api("/api/stats"), api("/api/tree")]);
    if (stats.status === "fulfilled") {
      const data = stats.value; state.topics = new Map((data.topics || []).map((topic) => [topic.id, topic.title]));
      $("topic-filter").replaceChildren(new Option("全部主题", ""));
      for (const topic of data.topics || []) $("topic-filter").append(new Option(`${topic.title} (${topic.count})`, topic.id));
      $("document-count").textContent = Number(data.documents || 0).toLocaleString("zh-CN");
      $("library-stats").textContent = `${Number(data.documents || 0).toLocaleString("zh-CN")} 份文档 · ${Number(data.fragments || 0).toLocaleString("zh-CN")} 条片段 · ${Number(data.figures || 0).toLocaleString("zh-CN")} 幅图件\n只读查阅 · 内容来自本地文件`;
    }
    if (tree.status === "fulfilled") { state.groups = tree.value.groups || []; collectTree(state.groups); renderTree(); }
    else empty($("topic-tree"), "目录读取失败", tree.reason.message, boot);
    const connected = stats.status === "fulfilled" || tree.status === "fulfilled";
    $("connection").textContent = connected ? (tree.status === "rejected" ? "目录不可用 · 可搜索" : "本地服务已连接") : "本地服务未连接";
    $("connection").classList.toggle("failed", !connected);
    if (!connected) {
      $("results-count").textContent = "连接失败"; $("results").setAttribute("aria-busy", "false");
      empty($("results"), "无法连接本地知识库", "请确认只读服务已启动，再重新加载。直接打开 HTML 文件无法访问本地 API。", boot); return;
    }
    await restoreHash({ initial: true });
  }
  $("search-form").addEventListener("submit", (event) => { event.preventDefault(); search(); });
  $("topic-filter").addEventListener("change", () => search()); $("kind-filter").addEventListener("change", () => search());
  function reset() { $("search-input").value = ""; $("topic-filter").value = ""; $("kind-filter").value = ""; search(); }
  $("reset-filters").addEventListener("click", reset); $("all-docs").addEventListener("click", reset);
  $("home-link").addEventListener("click", (event) => { event.preventDefault(); reset(); });
  $("load-more").addEventListener("click", () => search({ more: true }));
  $("collapse-tree").addEventListener("click", () => document.querySelectorAll("#topic-tree details[open]").forEach((node) => { node.open = false; }));
  $("tree-toggle").addEventListener("click", () => { const open = document.querySelector(".workspace").classList.toggle("tree-open"); $("tree-toggle").setAttribute("aria-expanded", String(open)); });
  $("figure-close").addEventListener("click", () => $("figure-dialog").close());
  $("figure-dialog").addEventListener("click", (event) => { if (event.target === $("figure-dialog")) $("figure-dialog").close(); });
  $("figure-dialog").addEventListener("close", () => { $("figure-image").removeAttribute("src"); });
  document.addEventListener("keydown", (event) => {
    if (event.key === "/" && !event.ctrlKey && !event.metaKey && !event.altKey && !/^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement?.tagName || "") && !document.activeElement?.isContentEditable && !$("figure-dialog").open) {
      event.preventDefault(); $("search-input").focus(); $("search-input").select();
    }
  });
  window.addEventListener("popstate", () => restoreHash());
  window.addEventListener("hashchange", () => { /* hash navigation is handled via popstate in modern browsers. */ });
  boot();
})();
