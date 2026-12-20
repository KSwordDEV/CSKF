"""把有限大小的本地文档字节转为可索引文本；只用 Python 标准库。

调用入口为 extract_text(data, filename, content_type='')。模块不读写文件、
不联网，也不执行文档中的代码。HTML 转换保留常见文档结构；RST/AsciiDoc
只转换标题和明确的代码块，其余语法沿用原文，不展开 include 或 Sphinx。
调用方负责限制输入大小并保留原件；本模块的 DOM 内存与 HTML 大小相关。
"""

from __future__ import annotations

import codecs
import re
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import PurePosixPath
from typing import Union


_EXTENSIONS = {
    '.md': 'markdown', '.markdown': 'markdown', '.mdown': 'markdown',
    '.txt': 'text', '.text': 'text', '.rst': 'rst',
    '.adoc': 'asciidoc', '.asciidoc': 'asciidoc', '.asc': 'asciidoc',
    '.html': 'html', '.htm': 'html', '.xhtml': 'html',
}
_MEDIA_TYPES = {
    'text/html': 'html', 'application/xhtml+xml': 'html',
    'text/markdown': 'markdown', 'text/x-markdown': 'markdown',
    'text/plain': 'text', 'text/x-rst': 'rst', 'text/prs.fallenstein.rst': 'rst',
    'text/asciidoc': 'asciidoc', 'text/x-asciidoc': 'asciidoc',
}
_CHARSET = re.compile(r'''charset\s*=\s*["']?\s*([\w.:-]+)''', re.I)
_SPACE = re.compile(r'\s+')
_VOID = frozenset('area base br col embed hr img input link meta param source track wbr'.split())
_DROP_TAGS = frozenset('script style nav footer head template noscript iframe svg canvas'.split())
_BLOCK_TAGS = frozenset(
    'html body address article aside blockquote details dialog div dl dt dd fieldset figure '
    'figcaption form h1 h2 h3 h4 h5 h6 header hr li main ol p pre section summary '
    'table tbody td tfoot th thead tr ul'.split()
)
# 只匹配独立的常见导航标记；不使用含糊的子串（例如 menu 会误伤 menuitem
# 之外的正文名称）。header 不整块删除，文章标题经常放在该元素中。
_NOISE_MARKERS = frozenset({
    'nav', 'navigation', 'navbar', 'site-nav', 'main-nav', 'menu', 'sidebar',
    'breadcrumb', 'breadcrumbs', 'pagination', 'site-footer', 'site-header',
    'cookie-banner', 'cookie-consent', 'skip-link', 'skip-to-content',
    'toc', 'table-of-contents', 'site-navigation', 'sphinxsidebar',
    'wy-nav-side', 'wy-nav-top', 'md-sidebar', 'md-header', 'md-footer',
    'theme-doc-sidebar-container', 'bd-sidebar',
})


def _warn(warnings: list[str], message: str) -> None:
    """每种警告只出现一次，避免逐个合并单元格把结果列表撑大。"""
    if message not in warnings:
        warnings.append(message)


def _decode(data: bytes, content_type: str, warnings: list[str], sniff_html: bool = False) -> str:
    """BOM 优先于声明；无有效声明时先 UTF-8，再尝试常见中文编码。

    GB18030 和 Big5 的可解码字节集合重叠，自动回退无法保证识别正确。
    因此每次回退都报告所选编码；已知来源最好提供 Content-Type charset。
    """
    # UTF-32 的小端 BOM 以 UTF-16 BOM 开头，必须先判断较长标记。
    for bom, encoding in (
        (codecs.BOM_UTF32_LE, 'utf-32'), (codecs.BOM_UTF32_BE, 'utf-32'),
        (codecs.BOM_UTF8, 'utf-8-sig'),
        (codecs.BOM_UTF16_LE, 'utf-16'), (codecs.BOM_UTF16_BE, 'utf-16'),
    ):
        if data.startswith(bom):
            try:
                return data.decode(encoding)
            except UnicodeDecodeError:
                _warn(warnings, f'Invalid {encoding} input; undecodable bytes replaced.')
                return data.decode(encoding, errors='replace')

    declared = _CHARSET.search(content_type)
    if declared is None and sniff_html:
        # 只查看开头的 meta 标签，避免把正文里的 charset 示例当成编码声明。
        # latin-1 在这里仅作一对一字节映射，不作为正文的解码结果。
        prefix = data[:8192].decode('latin-1')
        for meta in re.findall(r'<meta\b[^>]*>', prefix, flags=re.I):
            declared = _CHARSET.search(meta)
            if declared:
                break
    if declared:
        encoding = declared.group(1)
        try:
            return data.decode(encoding).lstrip('\ufeff')
        except (LookupError, UnicodeError):
            _warn(warnings, f'Declared charset {encoding!r} failed; trying text encodings.')

    for encoding in ('utf-8', 'gb18030', 'big5', 'cp1252'):
        try:
            text = data.decode(encoding)
        except UnicodeError:
            continue
        if encoding != 'utf-8':
            _warn(warnings, f'Encoding guessed as {encoding}; verify against the original.')
        return text
    _warn(warnings, 'Unable to decode strictly; invalid UTF-8 bytes replaced.')
    return data.decode('utf-8', errors='replace')


@dataclass
class _Node:
    """轻量 DOM：保留文本节点次序，让相邻 inline 元素无需额外换行。"""

    tag: str
    attrs: dict[str, str] = field(default_factory=dict)
    children: list[Union['_Node', str]] = field(default_factory=list)


class _DocumentParser(HTMLParser):
    """记录打开元素栈；结束标签只退到同名元素，容忍少量未闭合标签。

    这不是浏览器的 HTML5 建树算法。补上 li/p/表格的常见省略结束标签，
    防止普通文档的连续条目被误当成嵌套；其他修复不猜测浏览器行为。
    """

    def __init__(self, warnings: list[str]) -> None:
        super().__init__(convert_charrefs=True)
        self.root = _Node('document')
        self.stack = [self.root]
        self.warnings = warnings

    def _close_nearest(self, tags: set[str], boundaries: set[str]) -> None:
        for index in range(len(self.stack) - 1, 0, -1):
            tag = self.stack[index].tag
            if tag in tags:
                del self.stack[index:]
                return
            if tag in boundaries:
                return

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == 'li':
            self._close_nearest({'li'}, {'ul', 'ol'})
        elif tag in {'td', 'th'}:
            self._close_nearest({'td', 'th'}, {'tr', 'table'})
        elif tag == 'tr':
            self._close_nearest({'tr'}, {'table'})
        if tag in _BLOCK_TAGS:
            self._close_nearest({'p'}, _BLOCK_TAGS - {'p'})
        node = _Node(tag, {key: value or '' for key, value in attrs})
        self.stack[-1].children.append(node)
        if tag not in _VOID:
            self.stack.append(node)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)
        if tag not in _VOID:
            self.handle_endtag(tag)

    def handle_endtag(self, tag: str) -> None:
        for index in range(len(self.stack) - 1, 0, -1):
            if self.stack[index].tag == tag:
                del self.stack[index:]
                return

    def handle_data(self, data: str) -> None:
        self.stack[-1].children.append(data)


def _skip(node: _Node) -> bool:
    attrs = node.attrs
    if node.tag in _DROP_TAGS or 'hidden' in attrs:
        return True
    if attrs.get('aria-hidden', '').lower() == 'true':
        return True
    if attrs.get('role', '').lower() in {'navigation', 'contentinfo', 'search'}:
        return True
    markers = set((attrs.get('id', '') + ' ' + attrs.get('class', '')).lower().split())
    if markers & _NOISE_MARKERS:
        return True
    # 仅处理内联 CSS 中明确隐藏的元素；不解析样式表或媒体查询。
    style = re.sub(r'\s+', '', attrs.get('style', '').lower())
    return bool(re.search(r'(?:^|;)(?:display:none|visibility:hidden)(?:!important)?(?:;|$)', style))


def _raw_text(node: _Node) -> str:
    """保留代码空白；br 与 Expressive Code 的明确行容器恢复换行。"""
    if _skip(node):
        return ''
    if node.tag == 'br':
        return '\n'
    if node.tag in {'pre', 'code'}:
        # Expressive Code 的行可能只有 div 边界而没有换行字符。
        # 只接受整组明确标记的直接子行；不能给普通高亮 span 或任意 div 猜换行。
        items = [child for child in node.children
                 if not (isinstance(child, str) and not child.strip())]
        if items and all(isinstance(child, _Node) and child.tag == 'div'
                         and 'ec-line' in child.attrs.get('class', '').split()
                         for child in items):
            # 空行的高亮容器有时内含单个 LF 占位；行边界已由 join 提供，不能算两行。
            rows = [_raw_text(child) for child in items if not _skip(child)]
            return '\n'.join('' if row in {'\n', '\r\n'} else row for row in rows)
    return ''.join(child if isinstance(child, str) else _raw_text(child)
                   for child in node.children)


def _language(node: _Node) -> str:
    """采用 language-python/lang-sh/bash 一类现成标记，不猜测代码内容。"""
    for key in ('data-language', 'data-lang', 'lang'):
        value = node.attrs.get(key, '')
        if re.fullmatch(r'[\w.+#-]+', value):
            return value
    for token in node.attrs.get('class', '').split():
        match = re.fullmatch(r'(?:language|lang|highlight-source)-([\w.+#-]+)', token)
        if match:
            return match.group(1)
    # 常见页面把语言放在 pre 的直接 code 子元素上。
    for child in node.children:
        if isinstance(child, _Node) and child.tag == 'code':
            return _language(child)
    return ''


def _fence(code: str, language: str) -> str:
    # 围栏比代码内最长反引号串多一个，至少三个，避免正文中的 ``` 提前闭合。
    length = max([2] + [len(m.group()) for m in re.finditer(r'`+', code)]) + 1
    fence = '`' * length
    # 只补缺失的末尾换行；来源已有的空白行仍留在围栏里面。
    return fence + language + '\n' + code + ('' if code.endswith('\n') else '\n') + fence


class _Renderer:
    """先按块生成文本，再统一块间空行；不对完整输出压缩空白。

    完整输出可能包含 pre 原有缩进、空行和尾部空格，普通正文的空白折叠
    只发生在单个 HTML 文本节点，inline 元素不各自 strip，保留词间空格。
    """

    def __init__(self, warnings: list[str]) -> None:
        self.warnings = warnings
        self.headings: list[dict] = []

    def inline(self, child: _Node | str) -> str:
        if isinstance(child, str):
            return _SPACE.sub(' ', child)
        if _skip(child):
            return ''
        tag = child.tag
        text = (_raw_text(child).replace('\n', ' ') if tag == 'code' else
                ''.join(self.inline(item) for item in child.children))
        if tag == 'br':
            return '\n'
        if tag == 'code':
            if not text:
                return ''
            fence = '`' * (max([0] + [len(m.group()) for m in re.finditer(r'`+', text)]) + 1)
            # CommonMark 的内联代码首尾反引号需要空格隔开围栏；内容不执行。
            pad = ' ' if text.startswith(('`', ' ')) or text.endswith(('`', ' ')) else ''
            return fence + pad + text + pad + fence
        if tag in {'b', 'strong', 'i', 'em', 's', 'del'}:
            # 索引不依赖强调标记；去掉装饰还可避免嵌套标记黏连正文。
            return text
        if tag == 'a':
            href = child.attrs.get('href', '').strip()
            if not href:
                return text
            # Markdown 目标用尖括号包裹以保留空格和括号；不解析或请求该地址。
            href = href.replace('<', '%3C').replace('>', '%3E').replace('\n', '%0A').replace('\r', '%0D')
            label = text.strip().replace('[', '\\[').replace(']', '\\]') or href
            return f'[{label}](<{href}>)'
        if tag == 'img':
            alt = child.attrs.get('alt', '').strip()
            return f'[image: {alt}]' if alt else ''
        return text

    def flow(self, node: _Node) -> str:
        """把任意容器内连续 inline 节点合为一段，块元素才触发段落边界。"""
        blocks: list[str] = []
        pending: list[str] = []

        def flush() -> None:
            text = ''.join(pending).strip()
            if text:
                blocks.append(text)
            pending.clear()

        for child in node.children:
            if isinstance(child, _Node) and child.tag in _BLOCK_TAGS:
                flush()
                block = self.block(child)
                if block:
                    blocks.append(block)
            else:
                pending.append(self.inline(child))
        flush()
        return '\n\n'.join(blocks)

    def block(self, node: _Node) -> str:
        if _skip(node):
            return ''
        tag = node.tag
        if tag == 'pre':
            return _fence(_raw_text(node), _language(node))
        if tag in {'ul', 'ol'}:
            return self.list_block(node)
        if tag == 'table':
            return self.table(node)
        if tag == 'hr':
            return '---'
        text = self.flow(node)
        if re.fullmatch(r'h[1-6]', tag):
            title = text.replace('\n', ' ')
            level = int(tag[1])
            index = len(self.headings)
            self.headings.append({'kind': 'section', 'title': title, 'level': level})
            # 输入中的 NUL 已被入口拒绝，此临时标记不会与来源文字相撞。
            # 最后统一删除标记并记行号，避免把段落或代码里的 # 当成标题。
            return f'\x00KB-HEADING:{index}\x00' + '#' * level + ' ' + title
        if tag == 'blockquote':
            return '\n'.join('> ' + line if line else '>' for line in text.split('\n'))
        if tag == 'dt':
            return '**' + text + '**'
        return text

    def list_block(self, node: _Node) -> str:
        lines: list[str] = []
        try:
            number = int(node.attrs.get('start', '1'))
        except ValueError:
            number = 1
        for child in node.children:
            if not isinstance(child, _Node) or child.tag != 'li' or _skip(child):
                continue
            if node.tag == 'ol' and 'value' in child.attrs:
                try:
                    number = int(child.attrs['value'])
                except ValueError:
                    pass
            marker = f'{number}. ' if node.tag == 'ol' else '- '
            content = self.flow(child)
            if content:
                first, *rest = content.split('\n')
                lines.append(marker + first)
                # 后续行相对条目文本缩进，嵌套列表和代码围栏保持在当前 li 内。
                lines.extend(' ' * len(marker) + line if line else '' for line in rest)
            number += 1
        return '\n'.join(lines)

    def table(self, node: _Node) -> str:
        rows: list[list[str]] = []
        header_rows: list[int] = []
        caption: list[str] = []

        def collect(parent: _Node) -> None:
            # 只遍历表格分组，不进入单元格；嵌套表格由单元格 flow 单独处理。
            for child in parent.children:
                if not isinstance(child, _Node) or _skip(child):
                    continue
                if child.tag == 'caption':
                    caption.append(self.flow(child))
                elif child.tag in {'thead', 'tbody', 'tfoot'}:
                    collect(child)
                elif child.tag == 'tr':
                    cells = [item for item in child.children if isinstance(item, _Node)
                             and item.tag in {'td', 'th'} and not _skip(item)]
                    if any(item.tag == 'th' for item in cells):
                        header_rows.append(len(rows))
                    rendered: list[str] = []
                    for cell in cells:
                        if cell.attrs.get('rowspan', '1') != '1' or cell.attrs.get('colspan', '1') != '1':
                            _warn(self.warnings, 'HTML table spans flattened; consult the original for merged-cell relationships.')
                        # 多行单元格使用 br；转义竖线避免代码或文字意外增加列。
                        rendered.append(self.flow(cell).replace('|', '\\|').replace('\n', '<br>'))
                    if rendered:
                        rows.append(rendered)

        collect(node)
        if not rows:
            return '\n\n'.join(caption)
        width = max(map(len, rows))
        if not header_rows or header_rows[0] != 0:
            # 空表头使 Markdown 可渲染，同时不把首行数据伪装成来源列名。
            rows.insert(0, [''] * width)
        if len(header_rows) > 1:
            _warn(self.warnings, 'Multiple HTML table header rows kept as rows; hierarchical headers are not reconstructed.')
        result = []
        for index, row in enumerate(rows):
            result.append('| ' + ' | '.join(row + [''] * (width - len(row))) + ' |')
            if index == 0:
                result.append('| ' + ' | '.join(['---'] * width) + ' |')
        return '\n\n'.join(caption + ['\n'.join(result)])

    def render(self, root: _Node) -> tuple[str, list[dict]]:
        text = self.flow(root).strip()
        # 定位基于最终 Markdown，而非 HTML 源码行；标记来自实际 h1-h6。
        # 逐行删除标记不会增减换行，因此记录的行号直接对应返回的正文。
        units: list[dict] = []
        lines = text.split('\n')
        marker = re.compile(r'\x00KB-HEADING:(\d+)\x00')
        for line_number, line in enumerate(lines, 1):
            for match in marker.finditer(line):
                unit = dict(self.headings[int(match.group(1))])
                unit['start_line'] = line_number
                units.append(unit)
            lines[line_number - 1] = marker.sub('', line)
        # 同级或更高级标题结束当前节；子节仍属于父节，故允许范围重叠。
        for index, unit in enumerate(units):
            unit['end_line'] = next((other['start_line'] - 1 for other in units[index + 1:]
                                     if other['level'] <= unit['level']), len(lines))
        return '\n'.join(lines), units


class _LineConversion:
    """逐段写转换文本，并在写入时登记源/目标行号，避免事后猜测定位。

    范围统一为 1 起、两端包含。代码 unit 覆盖围栏，源范围覆盖指令及选项；
    section unit 扩到下一同级/高级标题前，document unit 供无标题文本定位。
    """

    def __init__(self, text: str, fmt: str) -> None:
        self.source = text.splitlines()
        self.final_newline = text.endswith('\n')
        self.fmt = fmt
        self.output: list[str] = []
        self.units: list[dict] = []

    def emit(self, lines: list[str], start: int, end: int,
             kind: str = '', **details) -> None:
        first = len(self.output) + 1
        self.output.extend(lines)
        if kind and lines:
            self.units.append({
                'kind': kind, 'line_start': first, 'line_end': len(self.output),
                'source_line_start': start + 1, 'source_line_end': end,
                'locator': {'format': self.fmt, 'source_line_start': start + 1,
                            'source_line_end': end}, **details,
            })

    def finish(self) -> tuple[str, list[dict]]:
        sections = [unit for unit in self.units if unit['kind'] == 'section']
        for index, unit in enumerate(sections):
            following = next((other for other in sections[index + 1:]
                              if other['level'] <= unit['level']), None)
            unit['line_end'] = following['line_start'] - 1 if following else len(self.output)
            unit['source_line_end'] = (following['source_line_start'] - 1
                                       if following else len(self.source))
            unit['locator']['source_line_end'] = unit['source_line_end']
        if self.source:
            self.units.insert(0, {
                'kind': 'document', 'line_start': 1, 'line_end': len(self.output),
                'source_line_start': 1, 'source_line_end': len(self.source),
                'locator': {'format': self.fmt, 'source_line_start': 1,
                            'source_line_end': len(self.source)},
            })
        return ('\n'.join(self.output) + ('\n' if self.final_newline else ''), self.units)


def _indent(line: str) -> int:
    """RST 缩进以列计；tab 使用 RST 的八列制，不把内部 Python 缩进抹平。"""
    expanded = line.expandtabs(8)
    return len(expanded) - len(expanded.lstrip(' '))


def _indented_block(lines: list[str], start: int, parent_indent: int) -> tuple[int, int]:
    """返回第一个非空缩进行及末尾后一行；不吸收块后的空白分隔行。

    空行允许出现在块内部。只有遇到下一非空且不属于当前缩进的行才结束，
    因而函数体、嵌套条件和包含空行的代码不会被按段落拆散。
    """
    first = start
    while first < len(lines) and not lines[first].strip():
        first += 1
    if first == len(lines) or _indent(lines[first]) <= parent_indent:
        return first, first
    end = first
    while end < len(lines) and (not lines[end].strip() or _indent(lines[end]) > parent_indent):
        end += 1
    while end > first and not lines[end - 1].strip():
        end -= 1
    return first, end


def _code_lines(lines: list[str], warnings: list[str]) -> list[str]:
    """仅移除承载代码的公共缩进；相对缩进、空行和代码符号原样保留。"""
    if any('\t' in line[:len(line) - len(line.lstrip())] for line in lines):
        _warn(warnings, 'RST code indentation tabs expanded to eight-column stops.')
    expanded: list[str] = []
    for line in lines:
        prefix = re.match(r'[ \t]*', line).group()
        # 只改布局前缀；字符串字面量或数据中的实际 tab 不能被展开。
        expanded.append(prefix.expandtabs(8) + line[len(prefix):])
    margin = min((_indent(line) for line in expanded if line.strip()), default=0)
    return [line[margin:] if line.strip() else '' for line in expanded]


def _emit_code(conversion: _LineConversion, code: list[str], start: int, end: int,
               language: str, indent: str = '', **details) -> None:
    fenced = _fence('\n'.join(code), language).split('\n')
    conversion.emit([indent + line if line else '' for line in fenced], start, end,
                    'code', language=language, **details)


def _rst_text(text: str, warnings: list[str]) -> tuple[str, list[dict]]:
    """识别 RST 的少量行结构，不解释角色、替换引用或 Sphinx 指令环境。"""
    conversion = _LineConversion(text, 'rst')
    lines = conversion.source
    styles: list[tuple[str, bool]] = []

    def adornment(line: str) -> str:
        # RST 常见标题符号；要求独占一行至少三字符，排除代码中的单个运算符。
        return line[0] if re.fullmatch(r'([=~^"`:+#*_-])\1{2,}\s*', line) else ''

    def heading(start: int, end: int, title: str, symbol: str, overline: bool) -> None:
        style = (symbol, overline)
        if style not in styles:
            styles.append(style)
        level = styles.index(style) + 1
        if level > 6:
            _warn(warnings, 'RST heading depth exceeds six; deeper levels mapped to Markdown h6.')
        level = min(level, 6)
        conversion.emit(['#' * level + ' ' + title], start, end,
                        'section', title=title, level=level)

    index = 0
    while index < len(lines):
        line = lines[index]
        directive = re.match(r'^(\s*)\.\.\s+([\w-]+)::(.*)$', line)
        if directive:
            prefix, name, argument = directive.groups()
            first, end = _indented_block(lines, index + 1, _indent(line))
            if name not in {'code-block', 'sourcecode', 'code', 'doctest'}:
                _warn(warnings, f'RST directive {name!r} retained verbatim; no includes or directive expansion performed.')
                # 保留整块并跳过其中形似标题、代码或 include 的内容，不假装完成渲染。
                stop = max(index + 1, end)
                conversion.emit(lines[index:stop], index, stop)
                index = stop
                continue
            language = 'pycon' if name == 'doctest' else argument.strip()
            if language and not re.fullmatch(r'[\w.+#-]+', language):
                _warn(warnings, 'RST code directive has unsupported language arguments; retained verbatim.')
                stop = max(index + 1, end)
                conversion.emit(lines[index:stop], index, stop)
                index = stop
                continue
            # 选项只有在第一段且以 :name: 开头才解析；遇到空行/首条代码停止。
            # 选项存 unit 中供回溯；不把 :linenos: 误塞入 Python 代码围栏。
            options: list[str] = []
            cursor = first
            while cursor < end and re.match(r'^\s+:[\w-]+:', lines[cursor]):
                option_indent = _indent(lines[cursor])
                options.append(lines[cursor].strip())
                cursor += 1
                # caption 等选项的续行继续留在 options，不执行替换或模板。
                while cursor < end and lines[cursor].strip() and _indent(lines[cursor]) > option_indent:
                    options.append(lines[cursor].strip())
                    cursor += 1
            while cursor < end and not lines[cursor].strip():
                cursor += 1
            if cursor >= end:
                _warn(warnings, f'RST {name} directive has no supported indented body; retained verbatim.')
                stop = max(index + 1, end)
                conversion.emit(lines[index:stop], index, stop)
                index = stop
                continue
            _emit_code(conversion, _code_lines(lines[cursor:end], warnings), index, end,
                       language, prefix, directive=name, options=options)
            index = end
            continue

        # doctest 包括提示符、继续行及输出；空行结束独立交互块，不执行会话。
        if re.match(r'^\s*>>>\s?', line):
            end = index + 1
            margin = _indent(line)
            while end < len(lines) and lines[end].strip() and _indent(lines[end]) >= margin:
                end += 1
            _emit_code(conversion, _code_lines(lines[index:end], warnings), index, end,
                       'pycon', line[:len(line) - len(line.lstrip())])
            index = end
            continue

        # 只有明确的 :: 加缩进正文才转换；孤立冒号或非缩进段落仍保留来源。
        if line.rstrip().endswith('::'):
            first, end = _indented_block(lines, index + 1, _indent(line))
            if first < end:
                prefix = line[:len(line) - len(line.lstrip())]
                if line.strip() != '::':
                    lead = line.rstrip()[:-2]
                    # RST “text ::” 去掉标记，“text::” 留下一个正文冒号。
                    lead = lead.rstrip() if lead.endswith(' ') else lead + ':'
                    conversion.emit([lead, ''], index, first)
                _emit_code(conversion, _code_lines(lines[first:end], warnings), index, end,
                           'pycon' if lines[first].lstrip().startswith('>>>') else '',
                           prefix, directive='literal')
                index = end
                continue

        # 代码与指令已整体消费，内部的 ====、标题样例不会走到这里。
        if line and not line[0].isspace():
            symbol = adornment(line)
            if (symbol and index + 2 < len(lines) and lines[index + 1].strip()
                    and not lines[index + 1][0].isspace()
                    and adornment(lines[index + 2]) == symbol
                    and len(line.rstrip()) >= len(lines[index + 1])):
                heading(index, index + 3, lines[index + 1], symbol, True)
                index += 3
                continue
            if (not symbol and index + 1 < len(lines) and adornment(lines[index + 1])
                    and len(lines[index + 1].rstrip()) >= len(line)):
                heading(index, index + 2, line, adornment(lines[index + 1]), False)
                index += 2
                continue
        conversion.emit([line], index, index + 1)
        index += 1
    return conversion.finish()


def _asciidoc_text(text: str, warnings: list[str]) -> tuple[str, list[dict]]:
    """AsciiDoc 仅处理标题和 source/listing 边界，不求值属性、宏或 include。"""
    conversion = _LineConversion(text, 'asciidoc')
    lines = conversion.source
    index = 0
    while index < len(lines):
        line = lines[index]
        source = re.fullmatch(r'\[source(?:,([\w.+#-]+))?\]\s*', line)
        if line.startswith('[source') and not source:
            _warn(warnings, 'Complex AsciiDoc source attributes retained; language/options not fully interpreted.')
        if source:
            opening = index + 1
            while opening < len(lines) and not lines[opening].strip():
                opening += 1
            if opening < len(lines) and re.fullmatch(r'-{4,}\s*', lines[opening]):
                delimiter = lines[opening].rstrip()
                end = opening + 1
                while end < len(lines) and lines[end].rstrip() != delimiter:
                    end += 1
                if end < len(lines):
                    _emit_code(conversion, lines[opening + 1:end], index, end + 1, source.group(1) or '')
                    index = end + 1
                    continue
            _warn(warnings, 'AsciiDoc source block missing matching ---- delimiters; retained verbatim.')
        # 未指定 source 的原生围栏整块原样保留，防止内部标题被改写。
        if re.fullmatch(r'(?:-{4,}|\.{4,}|\+{4,}|/{4,})\s*', line):
            delimiter = line.rstrip()
            end = index + 1
            while end < len(lines) and lines[end].rstrip() != delimiter:
                end += 1
            stop = end + 1 if end < len(lines) else len(lines)
            _warn(warnings, 'AsciiDoc non-source delimited block retained verbatim; no expansion performed.')
            conversion.emit(lines[index:stop], index, stop)
            index = stop
            continue
        if re.match(r'^\s*include::', line):
            _warn(warnings, 'AsciiDoc include retained verbatim; external content not expanded.')
        title = re.fullmatch(r'(={1,6})\s+(.+)', line)
        if title:
            conversion.emit(['#' * len(title.group(1)) + ' ' + title.group(2)], index, index + 1,
                            'section', title=title.group(2), level=len(title.group(1)))
        elif (line and not line[0].isspace() and index + 1 < len(lines)
              and re.fullmatch(r'([=~^+-])\1{2,}\s*', lines[index + 1])
              and len(lines[index + 1].rstrip()) >= len(line)):
            # AsciiDoc 旧式双行标题采用固定符号层级；单行分隔线不猜成标题。
            level = {'=': 1, '-': 2, '~': 3, '^': 4, '+': 5}[lines[index + 1][0]]
            conversion.emit(['#' * level + ' ' + line], index, index + 2,
                            'section', title=line, level=level)
            index += 2
            continue
        else:
            conversion.emit([line], index, index + 1)
        index += 1
    return conversion.finish()


def extract_text(data: bytes, filename: str, content_type: str = '') -> dict:
    """返回 {text, format, warnings, units}，无需文件系统或第三方依赖。

    format 表示来源格式：markdown/text/rst/asciidoc/html/unsupported。
    HTML 标题单位沿用 start_line/end_line；RST/AsciiDoc 单位用 line_start/
    line_end，并记录 source_line_start/source_line_end，均为 1 起、两端包含。
    Markdown/纯文本保留正文且 units=[]。不支持的格式返回空正文及警告；
    参数类型错误抛出 TypeError。HTML 相对链接按原值保留，调用方可用来源
    URL 解释。声明的 MIME 优先，但 text/plain 不覆盖已知的文本扩展名。
    """
    if not isinstance(data, bytes):
        raise TypeError('data must be bytes')
    if not isinstance(filename, str) or not isinstance(content_type, str):
        raise TypeError('filename and content_type must be str')
    warnings: list[str] = []
    suffix = PurePosixPath(filename.replace('\\', '/')).suffix.lower()
    media_type = content_type.partition(';')[0].strip().lower()
    extension_format = _EXTENSIONS.get(suffix)
    media_format = _MEDIA_TYPES.get(media_type)
    fmt = (extension_format if media_format == 'text' and extension_format
           else media_format or extension_format)
    if fmt is None and (suffix or (media_type and media_type != 'application/octet-stream')):
        return {'text': '', 'format': 'unsupported',
                'warnings': [f'Unsupported document format: {suffix or media_type}.'], 'units': []}
    sniff_html = fmt == 'html' or (fmt is None and bool(
        re.match(br'\s*(?:<!doctype\s+html|<html\b)', data, re.I)))
    text = _decode(data, content_type, warnings, sniff_html).replace('\r\n', '\n').replace('\r', '\n')
    # NUL 和大量控制字符通常来自误投的二进制文件。UTF-16/32 已在解码阶段
    # 消去 BOM 与编码零字节，正常的中英文文档不会因编码本身触发此判断。
    controls = sum(ord(char) < 32 and char not in '\t\n\f' for char in text)
    if '\x00' in text or (text and controls / len(text) > 0.01):
        _warn(warnings, 'Input appears binary (NUL or excessive control characters); no text extracted.')
        return {'text': '', 'format': 'unsupported', 'warnings': warnings, 'units': []}
    if fmt is None:
        fmt = 'html' if re.match(r'\s*(?:<!doctype\s+html|<html\b)', text, re.I) else 'text'
    units: list[dict] = []
    if fmt == 'rst':
        text, units = _rst_text(text, warnings)
    elif fmt == 'asciidoc':
        text, units = _asciidoc_text(text, warnings)
    elif fmt == 'html':
        parser = _DocumentParser(warnings)
        try:
            parser.feed(text)
            parser.close()
            text, units = _Renderer(warnings).render(parser.root)
        except (RecursionError, AssertionError) as error:
            # 极深嵌套和 HTMLParser 无法接受的声明局部失败，不索引半份正文。
            _warn(warnings, f'HTML extraction failed: {type(error).__name__}; no text extracted.')
            text = ''
    return {'text': text, 'format': fmt, 'warnings': warnings, 'units': units}
