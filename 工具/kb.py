"""普通文件知识库：搜索、按行阅读、添加文件和生成 Markdown 导航。

用法见 ``python 工具/kb.py --help``。正文、源码、出处都从知识库文件读取；
检索片段只存在于内存，不建数据库、不写磁盘索引，也不执行收录的代码。
"""
from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import dataclass
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
import threading
from urllib.parse import unquote, urlsplit


ROOT = Path(__file__).resolve().parent.parent
MAX_FILE_SIZE = 5_000_000
IMAGE_FORMATS = {'.png', '.jpg', '.jpeg', '.gif', '.webp', '.svg', '.tif', '.tiff', '.bmp'}
HTML_FORMATS = {'.html', '.htm', '.xhtml'}
SHELL_FORMATS = {'.sh', '.bash', '.zsh', '.ps1', '.bat', '.cmd'}
CONFIG_FORMATS = {'.conf', '.ini', '.toml', '.yaml', '.yml', '.json', '.xml', '.config', '.env'}
CODE_FORMATS = {'.py', '.js', '.ts', '.tsx', '.jsx', '.c', '.h', '.cpp', '.hpp', '.go',
                '.rs', '.java', '.cs', '.php', '.rb', '.lua', '.r', '.swift', '.kt', '.rego'}
TEXT_FORMATS = {'.md', '.mdx', '.txt', '.rst', '.adoc', '.sql', '.kql', '.rules'} | (
    SHELL_FORMATS | CONFIG_FORMATS | CODE_FORMATS | HTML_FORMATS)
KINDS = ('explanation', 'code', 'shell', 'config', 'query', 'assertion', 'procedure')
NAV_START, NAV_END = '<!-- kb-navigation:start -->', '<!-- kb-navigation:end -->'
ALIAS_DIRECTORY = '知识库/参考资料/术语与别名/'
ENTRY_NAMES = {'readme.md', '目录.md', '索引.md', '总览.md', '导读.md'}
CARD_FIELDS = re.compile(r'(语言/运行时|平台与架构|依赖与版本|适用系统与版本|适用版本|证据状态)\s*[：:]\s*([^｜\n]+)')


def reference_record(path: Path) -> bool:
    """校验和法律原文供按路径核对，不作为默认问题检索的正文。"""
    name = path.name.casefold()
    return (name.startswith(('sha256sums', 'sha512sums', 'md5sums', 'license', 'licence', 'notice'))
            or name in {'校验清单.sha256', '许可原文.txt', '上游许可证.txt', '上游许可声明摘录.md'}
            or path.suffix.casefold() in {'.sha256', '.sha512', '.md5'})


def safe_file(root: Path, relative: str, *, allowed=('知识库', '学习任务'),
              must_exist=True) -> Path:
    """将公开相对路径转换为本机路径，拒绝盘符、上跳、隐藏目录和链接逃逸。

    先检查用户写下的路径，再检查解析后的路径；仅检查 resolve() 结果会漏掉
    指向公开目录之外的符号链接。Windows 目录联接也按链接处理。
    """
    raw = relative.replace('\\', '/')
    parts = PurePosixPath(raw).parts
    if (not parts or raw.startswith('/') or ':' in raw or '\x00' in raw
            or any(part == '..' or part.startswith('.') for part in parts)):
        raise PermissionError('请使用正式目录内的相对文件路径')
    if parts[0] not in allowed:
        raise PermissionError('此路径不属于公开资料目录')
    root = root.resolve()
    target = root.joinpath(*parts)
    current = root
    for part in parts:
        current = current / part
        if current.is_symlink() or getattr(current, 'is_junction', lambda: False)():
            raise PermissionError('不通过符号链接或目录联接读取资料')
    try:
        target.resolve().relative_to(root)
    except ValueError as exc:
        raise PermissionError('文件超出项目目录') from exc
    if must_exist:
        if not target.is_file():
            raise FileNotFoundError('文件不存在：' + raw)
        if target.stat().st_size > MAX_FILE_SIZE:
            raise ValueError('单文件上限为 5 MB：' + raw)
    return target


def visible_files(folder: Path):
    """只遍历真实普通目录，避免跟随符号链接、目录联接或隐藏暂存。"""
    if not folder.is_dir() or folder.is_symlink() or getattr(folder, 'is_junction', lambda: False)():
        return
    for base, directories, files in os.walk(folder, followlinks=False):
        directories[:] = sorted(name for name in directories if not name.startswith('.')
            and not (Path(base) / name).is_symlink()
            and not getattr(Path(base) / name, 'is_junction', lambda: False)())
        for name in sorted(files):
            path = Path(base) / name
            if not name.startswith('.') and not path.is_symlink():
                yield path


def title_of(text: str, path: Path) -> str:
    # Hugo 等上游文档把标题放在开头的 YAML 中；不执行模板、不解析任意 YAML。
    if text.startswith('---\n'):
        front, marker, _ = text[4:].partition('\n---')
        if marker:
            match = re.search(r'^title:\s*([^\n]+)$', front, re.M)
            if match and match[1].strip() not in {'|', '>'}:
                return match[1].strip().strip('\"\'')
    for line in text.splitlines():
        match = re.match(r'^#\s+(.+?)\s*#*$', line)
        if match:
            return match[1].strip()
    return path.stem


def read_document_text(path: Path) -> str:
    """HTML 原文件保留不动，可读正文只在内存里转换。

    提取器来自本项目，使用标准库，保留标题、表格和代码块，去掉脚本与导航。
    因此 HTML 的行号指向这份可读文本，可用 show 按相同行号核对；原始字节
    由 /file 提供。Markdown 和源码的行号直接对应原文件。
    """
    if path.suffix.lower() in HTML_FORMATS:
        from kb_extract_text import extract_text
        return extract_text(path.read_bytes(), path.name)['text']
    return path.read_text(encoding='utf-8-sig')


def kind_of(path: Path, text: str = '') -> str:
    """类型只为筛选提供提示；事实和适用条件仍以正文为准。"""
    suffix = path.suffix.lower()
    fence = re.search(r'^\s{0,3}(?:`{3,}|~{3,})\s*([\w+-]+)', text, re.M)
    language = fence[1].casefold() if fence else ''
    if suffix in SHELL_FORMATS or language in {'sh', 'bash', 'shell', 'zsh', 'ps1', 'powershell', 'cmd', 'console'}:
        return 'shell'
    if suffix in CONFIG_FORMATS or language in {'yaml', 'yml', 'json', 'xml', 'toml', 'ini', 'conf', 'nginx', 'apache'}:
        return 'config'
    if suffix in {'.sql', '.kql', '.rules'} or language in {'sql', 'kql', 'spl', 'sigma', 'yara'}:
        return 'query'
    # 场景卡把单行命令写成行内代码，紧跟“条件：”“作用：”两行，没有代码围栏。
    if (re.search(r'(?m)^`[^`\n]+`\s*$', text)
            and re.search(r'(?m)^(?:条件|作用)[：:]', text)):
        return 'shell'
    if suffix in CODE_FORMATS or fence:
        return 'code'
    return 'explanation'


def command_text(text: str) -> str:
    """取出片段里的代码围栏与行内命令，供搜索给命令命中额外加权。"""
    lines, fenced = [], False
    for raw in text.splitlines():
        line = raw.strip()
        if re.match(r'^(`{3,}|~{3,})', line):
            fenced = not fenced
            continue
        if not line:
            continue
        if fenced or re.fullmatch(r'`[^`\n]+`', line):
            lines.append(line)
    return '\n'.join(lines).casefold()


def paragraph_spans(lines: list[str]):
    """按段落切分，围栏及其内部空行始终属于同一个段落。

    结束围栏必须同字符且长度不小于起始围栏；四个反引号中的三个反引号
    因此不会误关围栏。未关闭的围栏保留到文件结尾，不补造原文。
    """
    start, fence_char, fence_length = None, '', 0
    for number, line in enumerate(lines):
        marker = re.match(r'^ {0,3}(`{3,}|~{3,})(.*)$', line)
        if start is None and line.strip():
            start = number
        if marker:
            run, tail = marker.groups()
            if not fence_char:
                fence_char, fence_length = run[0], len(run)
            elif run[0] == fence_char and len(run) >= fence_length and not tail.strip():
                fence_char = ''
        if not line.strip() and not fence_char and start is not None:
            yield start, number - 1
            start = None
    if start is not None:
        yield start, len(lines) - 1


def split_fragments(path: str, text: str, title: str) -> list[dict]:
    """派生可独立引用的小节。长段落和完整代码块不会为了长度被硬切开。"""
    lines = text.splitlines()
    if not lines:
        return []
    topics = list(PurePosixPath(path).parts[1:-1])
    if Path(path).suffix.lower() not in {'.md', '.mdx', '.txt', '.rst', '.adoc'} | HTML_FORMATS:
        spans = [(0, len(lines) - 1)]  # 原生源码保持完整，按需用 show 指定行读取。
    else:
        spans = list(paragraph_spans(lines))
    results, heading, pending = [], title, None

    def finish():
        nonlocal pending
        if pending is None:
            return
        start, end, caption = pending
        body = '\n'.join(lines[start:end + 1])
        results.append({'id': f'{path}@L{start + 1}-L{end + 1}', 'doc_id': path,
            'title': caption, 'kind': kind_of(Path(path), body), 'topics': topics,
            'text': body, 'applicability': {},
            'references': [{'path': path, 'line_start': start + 1, 'line_end': end + 1,
                            'line_basis': 'html-readable-text' if Path(path).suffix.lower() in HTML_FORMATS else 'file'}]})
        pending = None

    for start, end in spans:
        match = re.match(r'^(#{1,6})\s+(.+?)\s*#*$', lines[start])
        if match:
            finish()
            heading = title if match[1] == '#' else title + ' / ' + match[2]
        # 约 1,400 字符是合并段落的目标，单个长段落/代码块允许超过它。
        if pending and sum(len(line) + 1 for line in lines[pending[0]:end + 1]) > 1400:
            finish()
        pending = (start if pending is None else pending[0], end, heading)
    finish()
    return results


@dataclass
class Document:
    path: str
    signature: tuple[int, int]
    title: str
    text: str
    fragments: list[dict]
    search_weight: float = 1.0
    card: dict = None

    @property
    def topics(self):
        return list(PurePosixPath(self.path).parts[1:-1])

    def summary(self):
        return {'id': self.path, 'title': self.title, 'path': self.path,
                'topics': self.topics, 'kind': kind_of(Path(self.path), self.text)}


class Library:
    """仅缓存已读取的文本。请求前检查 mtime_ns/size，新增和删除即时生效。

    锁用于本地阅读服务的并发请求；刷新期间只重读变化文件，不写任何文件。
    根目录由调用方传入，便于测试与在其他机器上离线使用。
    """
    def __init__(self, root: Path):
        self.root = root.resolve()
        self._documents: dict[str, Document] = {}
        self._lock = threading.RLock()
        self._source_state = None
        self._originals: set[Path] = set()
        self._original_folders: set[Path] = set()
        self._aliases: dict[str, list[str]] = {}

    def refresh(self) -> list[Document]:
        with self._lock:
            from kb_repo_check import provenance_record

            files, states = [], {}
            for path in visible_files(self.root / '知识库'):
                try:
                    state = path.stat()
                except FileNotFoundError:
                    continue
                files.append(path)
                states[path] = (state.st_mtime_ns, state.st_size)
            # 只保留最近一次来源视图：普通正文改动仍只重读该正文；新增文件、
            # 删除文件或来源清单变动才重新识别上游 README。不持久化此缓存。
            source_state = (frozenset(files), tuple((path, states[path]) for path in files
                if provenance_record(path.name)))
            if source_state != self._source_state:
                self._originals, folders = upstream_materials(self.root, files)
                self._original_folders = {folder for folder in folders if folder.name != '本地阅读'}
                self._source_state = source_state
            aliases: dict[str, list[str]] = {}
            present = set()
            for path in files:
                if (path.suffix.lower() not in TEXT_FORMATS or reference_record(path)
                        or path.name in {'信息.json', '片段.json'}):
                    continue
                if (path.name.casefold() == 'readme.md'
                        and not read_only_material(path, self._originals, self._original_folders)):
                    continue
                relative = path.relative_to(self.root).as_posix()
                try:
                    signature = states[path]
                    if signature[1] > MAX_FILE_SIZE:
                        continue
                    old = self._documents.get(relative)
                    if old is None or old.signature != signature:
                        text = read_document_text(path)
                        title = title_of(text, path)
                        self._documents[relative] = Document(relative, signature, title,
                            text, split_fragments(relative, text, title),
                            0.1 if source_gateway(path, text) else 1.0,
                            card_of(text))
                    doc = self._documents[relative]
                    if relative.startswith(ALIAS_DIRECTORY):
                        for main, values in parse_alias_lines(doc.text).items():
                            aliases[main] = list(dict.fromkeys([*aliases.get(main, []), *values]))
                    present.add(relative)
                except (FileNotFoundError, UnicodeError):
                    # 编辑器替换文件和误放的二进制文件不妨碍其他资料继续可查。
                    continue
            self._aliases = aliases
            for stale in set(self._documents) - present:
                del self._documents[stale]
            return [self._documents[key] for key in sorted(self._documents)]

    def document(self, relative: str) -> Document:
        path = safe_file(self.root, relative)
        if path.suffix.lower() not in TEXT_FORMATS and not reference_record(path):
            raise ValueError('请通过 /file 读取图件，正文须为文本文件')
        canonical = path.relative_to(self.root).as_posix()
        self.refresh()
        with self._lock:
            found = self._documents.get(canonical)
        if found is not None:
            return found
        # 导读、校验和许可原文可直接打开，不要求它们先进入正文搜索结果。
        text = read_document_text(path)
        state = path.stat()
        title = title_of(text, path)
        return Document(canonical, (state.st_mtime_ns, state.st_size), title,
                        text, split_fragments(canonical, text, title), 1.0,
                        card_of(text))

    def search(self, query='', *, topic='', kind='', limit=20, offset=0) -> dict:
        if limit < 1 or limit > 100 or offset < 0:
            raise ValueError('limit 取 1–100，offset 不小于 0')
        if len(query) > 300:
            raise ValueError('查询词最多 300 字符')
        # 常见英文标识符保持为词，中文保留整词并以双字组支持自然语言问法。
        documents = self.refresh()
        terms = list(dict.fromkeys(re.findall(r'[\u3400-\u9fff]+|[a-z0-9_][a-z0-9_.+/-]*', query.casefold())))
        # 从参考资料/术语与别名中的普通表格派生别名组；查询命中任一名时
        # 同组别名都参与命中计算，映射只保存在本次内存视图里。
        groups = alias_groups(self._aliases, query)
        pairs = {term[i:i + 2] for term in terms if re.fullmatch(r'[\u3400-\u9fff]{3,}', term)
                 for i in range(len(term) - 1)}
        ranked = []
        cards = {}
        for doc in documents:
            if doc.card:
                cards[doc.path] = doc.card
            if topic and topic.casefold() not in doc.path.casefold():
                continue
            for fragment in doc.fragments:
                if kind and fragment['kind'] != kind:
                    continue
                body = fragment['text'].casefold()
                heading = (fragment['title'] + ' ' + doc.path).casefold()
                commands = command_text(fragment['text'])
                score = literal = 0.0
                for term in terms:
                    if alias_hit(term, heading):
                        score += 8
                        literal += 4
                    if alias_hit(term, body):
                        score += 3
                        literal += 2
                    if commands and alias_hit(term, commands):
                        score += 4
                        literal += 2
                # 术语别名组单独计分：命中扩展概念也算命中，避免只靠字面词
                # 把“Windows 版本”局限在 Windows 主机查询、找不到 nmap -O。
                for group in groups:
                    if any(alias_hit(name, heading) for name in group):
                        score += 10
                    if any(alias_hit(name, body) for name in group):
                        score += 4
                    if commands and any(alias_hit(name, commands) for name in group):
                        score += 6
                if not score and pairs:
                    matched_pairs = sum(pair in body for pair in pairs)
                    # 只有多个双字组共同命中才作中文近似匹配，避免“旧内容”
                    # 因为文件里仍有“内容”二字就被误报为未删除。
                    if matched_pairs >= max(2, (len(pairs) * 3 + 4) // 5):
                        score = matched_pairs * 0.2
                if terms and not score:
                    continue
                ranked.append((score * doc.search_weight * document_priority(doc),
                               literal, doc.path, fragment['references'][0]['line_start'], fragment))
        ranked.sort(key=lambda hit: (-hit[0], -hit[1], hit[2], hit[3]))
        results = []
        for hit in ranked[offset:offset + limit]:
            item = hit[4]
            card = cards.get(item['doc_id'])
            if card:
                item = {**item, 'evidence_status': card.get('evidence_status', ''),
                        'applicable_version': card.get('version', '')}
            results.append(item)
        return {'results': results, 'matched': len(ranked), 'offset': offset, 'limit': limit,
                'aliases': [sorted(group) for group in groups]}

    def stats(self):
        docs = self.refresh()
        # 统计方向取知识库的第一层；文章目录和书籍章节不挤满页面筛选框。
        # 更细的子方向仍可通过搜索的 --topic 路径子串和目录树选择。
        counts = Counter(doc.topics[0] for doc in docs if doc.topics)
        return {'documents': len(docs), 'fragments': sum(len(doc.fragments) for doc in docs),
                'figures': sum(path.suffix.lower() in IMAGE_FORMATS for path in visible_files(self.root / '知识库')),
                'local_documents': sum('本地阅读' in PurePosixPath(doc.path).parts for doc in docs),
                'topics': [{'id': title, 'title': title, 'count': count} for title, count in sorted(counts.items())]}


# Markdown 行内链接允许一层成对括号；引用式链接的目标取自定义行。
INLINE_LINK = re.compile(r'!?\[[^\]\n]*\]\(\s*(<[^>\n]+>|(?:[^\s()]|\([^()]*\))+)\s*(?:[\"\'][^\n]*?[\"\'])?\s*\)')
REFERENCE_LINK = re.compile(r'^ {0,3}\[[^\]\n]+\]:\s*(<[^>\n]+>|\S+)', re.M)


def parse_alias_lines(text: str) -> dict[str, list[str]]:
    """从普通 Markdown 表格中派生术语与别名映射，不读写磁盘索引。

    每行首个单元格是主名，其余单元格按顿号、逗号、斜杠或括号外的空白拆分。
    以 `#` 开头的说明行不参与；查询词与映射值都做小写化，便于中英文混查。
    """
    mapping: dict[str, list[str]] = {}
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped.startswith('|') or set(stripped) <= set('|-: '):
            continue
        cells = [cell.strip() for cell in stripped.strip('|').split('|')]
        if len(cells) < 2 or cells[0] in {'主名', '术语', '工具', '别名'}:
            continue
        main = cells[0].strip('`').casefold()
        if not main or main.startswith('#'):
            continue
        aliases = {main}
        # 只把第二列当作别名；说明列不参与，避免普通词语被误扩成同义词。
        for piece in re.split(r'[、,，/;；()（）]', cells[1]):
            value = piece.strip().strip('`').strip().casefold()
            if len(value) >= 2 and value not in {'—', '-'}:
                aliases.add(value)
        if len(aliases) > 1:
            merged = dict.fromkeys([*mapping.get(main, []), *sorted(aliases)])
            mapping[main] = [alias for alias in merged if alias != main]
    return mapping


def alias_hit(name: str, text: str) -> bool:
    """英文标识符按词边界命中，中文和其他符号按子串命中。"""
    if re.fullmatch(r'[a-z0-9_.+-]+', name):
        return bool(re.search(r'(?<![a-z0-9])' + re.escape(name) + r'(?![a-z0-9])', text))
    return name in text


def alias_groups(index: dict[str, list[str]], query: str) -> list[set[str]]:
    """返回查询中命中的别名组；英文按词边界判断，中文按子串判断。"""
    lowered = query.casefold()
    groups = []
    seen = set()
    for main, aliases in index.items():
        names = [main, *aliases]
        if any(alias_hit(name, lowered) for name in names):
            group = set(names)
            if frozenset(group) not in seen:
                seen.add(frozenset(group))
                groups.append(group)
    return groups


def card_status(text: str) -> dict[str, str]:
    """读取卡头（单行 ｜ 分隔或逐行）的适用版本与证据状态，供检索结果直接展示。"""
    found: dict[str, str] = {}
    for line in text.splitlines()[:20]:
        for match in CARD_FIELDS.finditer(line):
            found.setdefault(match[1], match[2].strip())
    status = {'evidence_status': found.get('证据状态', ''),
              'version': (found.get('适用版本') or found.get('适用系统与版本')
                          or found.get('平台与架构') or '')}
    return {key: value for key, value in status.items() if value}


def card_of(text: str) -> dict[str, str] | None:
    """按卡头字段识别场景卡，不依赖目录名，迁移后的命令卡也能带出证据状态。"""
    status = card_status(text)
    return status if status.get('evidence_status') else None


def document_priority(doc: 'Document') -> float:
    """命令卡优先于普通说明，入口页次之；上游引用原文降低占比。"""
    parts = PurePosixPath(doc.path).parts
    if doc.card or '命令卡' in doc.path:
        return 1.2
    if {'引用原文', '上游原文', '原文', '原件'} & set(parts):
        return 0.6
    name = PurePosixPath(doc.path).name.casefold()
    if name in ENTRY_NAMES or '场景入口' in parts:
        return 1.1
    return 1.0


def source_gateway(path: Path, text: str) -> bool:
    """识别自称仅补出处的单篇阅读入口，搜索降权但保留按路径阅读。

    同时要求明确的入口声明和单篇正文链接；不按主题、目录名或文章长短
    猜测。多篇正文导航、代码/表格与独立机制说明不因带来源信息就降权。
    """
    if path.suffix.lower() not in {'.md', '.mdx'} or not re.search(
            r'(?:本页|本文|此页)(?:只|仅)[^\n。；]{0,50}(?:出处|来源|入口|导航|许可)', text):
        return False
    if re.search(r'^ {0,3}(?:`{3,}|~{3,}|\|)', text, re.M):
        return False
    primary, articles = set(), set()
    for match in INLINE_LINK.finditer(text):
        label = match[0].split('](', 1)[0].lstrip('![').strip()
        target = match[1].strip('<>')
        parsed = urlsplit(target)
        if parsed.scheme or parsed.netloc or not parsed.path:
            continue
        name = PurePosixPath(unquote(parsed.path))
        if name.suffix.lower() not in {'.md', '.mdx', '.rst', '.html', '.htm', '.txt'}:
            continue
        if re.fullmatch(r'(?:阅读|查看|打开)?(?:完整)?(?:上游)?(?:原文|正文)(?:全文)?', label):
            primary.add(parsed.path)
            articles.add(parsed.path)
        elif (name.name.casefold() != 'readme.md'
              and not re.search(r'导航|许可|来源|出处|阅读说明', label)):
            articles.add(parsed.path)
    if len(primary) != 1 or articles != primary:
        return False
    metadata = re.compile(
        r'^(?:正文(?:是|为)|(?:本页|本文|此页)(?:只|仅)|这些文件只保存|'
        r'(?:[-*]\s*)?(?:发布者与署名|发布者|作者|来源|出处|原始地址|上游地址|'
        r'固定提交|上游版本|版本|取得时间|获取时间|许可|修改说明|原文字节数|SHA-256|适用条件)\s*[：:])')
    for line in text.splitlines():
        stripped = line.strip()
        if (not stripped or stripped.startswith('#') or INLINE_LINK.search(line)
                or REFERENCE_LINK.match(line) or metadata.match(stripped)):
            continue
        return False  # 留有独立说明时，不仅凭入口声明降低整篇权重。
    return True


def markdown_links(text: str):
    """忽略围栏和行内代码里的示例链接，只返回正文中的实际链接目标。"""
    clean, fence_char, fence_length = [], '', 0
    for line in text.splitlines():
        marker = re.match(r'^ {0,3}(`{3,}|~{3,})(.*)$', line)
        if marker:
            run, tail = marker.groups()
            if not fence_char:
                fence_char, fence_length = run[0], len(run)
            elif run[0] == fence_char and len(run) >= fence_length and not tail.strip():
                fence_char = ''
            clean.append('')
        else:
            clean.append('' if fence_char else re.sub(r'`+[^`]*`+', '', line))
    body = '\n'.join(clean)
    return [match[1].strip('<>') for pattern in (INLINE_LINK, REFERENCE_LINK) for match in pattern.finditer(body)]


def resolve_link(root: Path, document: Path, target: str) -> Path | None:
    """文内相对链接按所在文件解析，项目根路径以 / 起头；外网链接不取回。"""
    parsed = urlsplit(target)
    if parsed.scheme or parsed.netloc or not parsed.path:
        return None
    local = unquote(parsed.path)
    path = (root / local.lstrip('/') if local.startswith('/') else document.parent / local).resolve()
    try:
        path.relative_to(root.resolve())
    except ValueError as exc:
        raise PermissionError('本地引用超出项目目录') from exc
    return path


def git_ignored_paths(root: Path, paths) -> set[Path]:
    """一次询问 Git 哪些候选路径只留本地，不逐文件启动进程。

    输入和输出用 NUL 分隔，中文、空格和换行不会被当成多条路径。沿用 Git
    对已跟踪文件、各层 .gitignore 和反向规则的判断，不自行模拟忽略语法。
    没有库内仓库、Git 不可用或命令失败时返回空集，仍可普通文件离线使用。
    此函数只供公开导航和发布检查调用，内存阅读与搜索不受它影响。
    """
    root = root.resolve()
    if not (root / '.git').exists():
        return set()
    relatives = sorted({path.relative_to(root).as_posix() for path in paths if path != root})
    if not relatives:
        return set()
    try:
        result = subprocess.run(['git', 'check-ignore', '-z', '--stdin'], cwd=root,
            input=('\0'.join(relatives) + '\0').encode('utf-8'),
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return set()
    # check-ignore 用 1 表示没有匹配项；其他非零值通常是仓库或环境不可用。
    if result.returncode not in {0, 1}:
        return set()
    return {root / name.decode('utf-8', errors='surrogateescape')
            for name in result.stdout.split(b'\0') if name}


def upstream_materials(root: Path, files: list[Path]) -> tuple[set[Path], set[Path]]:
    """从现有出处和清单识别只读原件，不建立新的跟踪文件。

    与发布检查共用识别规则，路径按调用方 root 解析；任何主题中的来源表和
    校验清单都有效。只读原件旁的自写导读、来源说明和阅读转换稿不豁免。
    """
    from kb_repo_check import provenance_record, upstream_materials as identify

    root = root.resolve()
    sources, local_folders = {}, set()
    for path in files:
        parts = path.relative_to(root).parts
        if '本地阅读' in parts:
            local_folders.add(root.joinpath(*parts[:parts.index('本地阅读') + 1]))
        if not provenance_record(path.name):
            continue
        try:
            if path.stat().st_size <= MAX_FILE_SIZE:
                sources[path.relative_to(root).as_posix()] = path.read_text(encoding='utf-8-sig')
        except (OSError, UnicodeError):
            # 编码和读取问题交给布局检查，不靠错误解码扩大原件保护范围。
            continue
    originals, folders = identify({path.relative_to(root).as_posix() for path in files}, sources, root=root)
    return {root / path for path in originals}, {root / path for path in folders} | local_folders


def read_only_material(path: Path, originals: set[Path], folders: set[Path]) -> bool:
    """原件文件本身与明确原件目录都只读，包括已有机器标记的上游 README。"""
    return path in originals or path in folders or bool(set(path.parents) & folders)


def validate_layout(root: Path) -> list[str]:
    """检查正式文件；仅本地原文自带的上游相对链接不作为发布错误。"""
    root = root.resolve()
    errors, records = [], []
    files = list(visible_files(root / '知识库'))
    originals, original_folders = upstream_materials(root, files)
    candidates = set(files)
    for path in files:
        relative = path.relative_to(root).as_posix()
        if path.name in {'信息.json', '片段.json'}:
            errors.append(relative + '：正式资料不再使用元数据 JSON')
        if path.stat().st_size > MAX_FILE_SIZE:
            errors.append(relative + '：超过单文件 5 MB 上限')
            continue
        if path.suffix.lower() != '.md':
            continue
        try:
            text = path.read_text(encoding='utf-8-sig')
        except UnicodeError:
            errors.append(relative + '：Markdown 不是 UTF-8 文本')
            continue
        if read_only_material(path, originals, original_folders):
            continue  # 原封保留的跨页引用缺口在归档说明记录，不阻断本库导航检查。
        links = []
        for link in markdown_links(text):
            try:
                target = resolve_link(root, path, link)
                if target is not None:
                    candidates.add(target)
                    links.append((link, target, None))
            except (PermissionError, ValueError) as exc:
                links.append((link, None, str(exc)))
        records.append((path, relative, links))
    ignored = git_ignored_paths(root, candidates)
    for path, relative, links in records:
        if path in ignored:
            continue  # 仅本地原文常有未采集的上游相邻页面，不阻止公开目录检查。
        navigation = path.name.casefold() in {'readme.md', '目录.md'}
        for link, target, reason in links:
            if reason:
                errors.append(relative + '：' + reason + ('：' + link if link else ''))
            elif navigation and target in ignored:
                errors.append(relative + '：公开导航引用了 Git 忽略的本地材料：' + link)
            elif not target.exists():
                errors.append(relative + '：本地引用不存在：' + link)
    return errors


def readable_link(name: str) -> str:
    # 中文保持可读；空格及影响 Markdown 链接语法的几个字符单独转义。
    for old, new in (('%', '%25'), (' ', '%20'), ('#', '%23'), ('?', '%3F'), ('(', '%28'), (')', '%29')):
        name = name.replace(old, new)
    return name


def generate_navigation(root: Path) -> int:
    """从可发布文件生成 README；保留手写说明，只替换工具自己的标记区。"""
    def read_exact(path: Path) -> str:
        # 知识库按 -text 保存，不能经文本模式把 CRLF 与 LF 混排统一掉。
        return path.read_bytes().decode('utf-8')

    def dominant_newline(text: str) -> str:
        crlf = text.count('\r\n')
        return '\r\n' if crlf and crlf >= text.count('\n') - crlf else '\n'

    def write_exact(path: Path, content: str) -> None:
        path.write_bytes(content.encode('utf-8'))

    root = root.resolve()
    base = root / '知识库'
    present = list(visible_files(base))
    originals, original_folders = upstream_materials(root, present)
    materials = {path for path in present if path.suffix.lower() in TEXT_FORMATS | IMAGE_FORMATS
             and (path.name.casefold() != 'readme.md' or path in originals
                  or read_only_material(path, originals, original_folders))
             and '本地阅读' not in path.relative_to(root).parts
             and path.name not in {'信息.json', '片段.json'}}
    all_folders = {folder for path in materials for folder in path.parents if folder == base or base in folder.parents}
    all_folders.update(path.parent for path in present if path.name == 'README.md')
    # 尚未生成的 README 也要批量检查，否则 *.md 等规则会让父目录链接到
    # 不会发布的子目录 README。所有候选只启动一次 Git 进程。
    ignored = git_ignored_paths(root, materials | all_folders | {folder / 'README.md' for folder in all_folders})
    files = materials - ignored
    folders = {folder for path in files for folder in path.parents if folder == base or base in folder.parents}
    changed = 0
    for folder in sorted(all_folders, key=lambda path: (-len(path.parts), str(path))):
        readme = folder / 'README.md'
        if read_only_material(readme, originals, original_folders):
            continue  # 不给原件加标记，也不删除原文中本来就有的标记。
        if readme in ignored:
            continue  # 本地原文的 README 也可能属于原件，不改它。
        if folder not in folders:
            # 某目录改成仅本地材料后，清理旧的机器区块，不创建空的公开入口，
            # 不删除文件，也不删原有手写导读。
            if readme.exists():
                previous = read_exact(readme)
                if NAV_START in previous and NAV_END in previous:
                    start, end = previous.index(NAV_START), previous.index(NAV_END) + len(NAV_END)
                    newline = dominant_newline(previous[start:end])
                    content = (previous[:start] + previous[end:]).rstrip() + newline
                    if content != previous:
                        write_exact(readme, content)
                        changed += 1
            continue
        entries = []
        for child in sorted(folder.iterdir(), key=lambda path: (not path.is_dir(), path.name)):
            if child.is_dir() and child in folders:
                target = readable_link(child.name) + '/'
                child_readme = child / 'README.md'
                has_exact_readme = any(path.name == 'README.md' for path in child.iterdir())
                can_generate = not read_only_material(child_readme, originals, original_folders)
                if child_readme not in ignored and (has_exact_readme or can_generate):
                    target += 'README.md'
                entries.append(f'- [{child.name}/]({target})')
            elif child in files:
                entries.append(f'- [{child.name}]({readable_link(child.name)})')
        previous = read_exact(readme) if readme.exists() else ''
        if NAV_START in previous and NAV_END in previous:
            start, end = previous.index(NAV_START), previous.index(NAV_END) + len(NAV_END)
            newline = dominant_newline(previous[start:end])
        else:
            newline = dominant_newline(previous) if previous else '\n'
        block = NAV_START + newline + newline + newline.join(entries) + newline + newline + NAV_END
        if readme.exists():
            if NAV_START in previous and NAV_END in previous:
                content = previous[:start] + block + previous[end:]
            else:
                content = previous.rstrip() + newline + newline + block + newline
        else:
            content = '# ' + folder.name + newline + newline + block + newline
        if content != previous:
            write_exact(readme, content)
            changed += 1
    return changed


def import_file(root: Path, source: Path, destination: str, *, overwrite=False) -> str:
    """按原生文件复制一条材料。--to 相对知识库，不生成旁挂记录或执行源码。"""
    if not source.is_file():
        raise FileNotFoundError('输入文件不存在')
    if source.stat().st_size > MAX_FILE_SIZE:
        raise ValueError('输入超过单文件 5 MB 上限')
    target = safe_file(root, '知识库/' + destination, allowed=('知识库',), must_exist=False)
    if target.is_dir() or destination.endswith(('/', '\\')) or not target.suffix:
        target = target / source.name
    target = safe_file(root, target.relative_to(root.resolve()).as_posix(), allowed=('知识库',), must_exist=False)
    if target.name in {'信息.json', '片段.json'}:
        raise ValueError('不再导入元数据 JSON；出处和条件直接写进 Markdown 正文')
    if target.suffix.lower() not in TEXT_FORMATS | IMAGE_FORMATS:
        raise ValueError('请导入 Markdown、源码、配置或图件原生文件')
    data = source.read_bytes()
    if len(data) > MAX_FILE_SIZE:
        raise ValueError('读取期间输入增长，已超过 5 MB')
    if target.exists():
        if target.read_bytes() == data:
            return target.relative_to(root).as_posix()
        if not overwrite:
            raise FileExistsError('目标已存在；明确要替换时加 --overwrite')
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open('wb' if overwrite else 'xb') as stream:
        stream.write(data)
    return target.relative_to(root).as_posix()


def estimated_tokens(text: str) -> int:
    """离线预算近似值：中文逐字，其他字符按四字符一 token，非模型精确计费。"""
    chinese = len(re.findall(r'[\u3400-\u9fff]', text))
    return chinese + (len(text) - chinese + 3) // 4


def print_search(result: dict, budget: int):
    remaining = budget
    for hit in result['results']:
        ref = hit['references'][0]
        header = f"\n{hit['title']} [{hit['kind']}]\n{hit['doc_id']}:{ref['line_start']}-{ref['line_end']}\n"
        evidence = []
        if hit.get('evidence_status'):
            evidence.append('证据状态：' + hit['evidence_status'])
        if hit.get('applicable_version'):
            evidence.append('适用版本：' + hit['applicable_version'])
        if evidence:
            header += '｜'.join(evidence) + '\n'
        body = header + hit['text'] + '\n'
        if estimated_tokens(body) > remaining:
            # 完整代码放不下时只给定位，绝不输出半个围栏。
            body = header + '本段超过剩余预算，按路径和行号用 show 展开。\n'
        cost = estimated_tokens(body)
        if cost > remaining:
            break
        print(body, end='')
        remaining -= cost
    aliases = result.get('aliases') or []
    if aliases:
        hints = [' / '.join(group) for group in aliases]
        print('\n已按术语别名展开：' + '；'.join(hints))
    print(f"\n匹配 {result['matched']} 段；预算为近似 token 数。")


def make_parser():
    parser = argparse.ArgumentParser(description='搜索和维护普通文件知识库；不建数据库，不执行收录代码。')
    commands = parser.add_subparsers(dest='command', required=True)
    search = commands.add_parser('search', help='查少量完整段落，结果带中文路径和行号')
    search.add_argument('query')
    search.add_argument('--topic', default='', help='中文方向或路径中的一部分')
    search.add_argument('--kind', default='', choices=('', *KINDS))
    search.add_argument('--limit', type=int, default=5)
    search.add_argument('--budget', type=int, default=2000, help='近似 token 数；超预算段落只给定位')
    for command in ('show', 'task'):
        show = commands.add_parser(command, help='按普通文件路径读取正文' if command == 'show' else '读取一份 Markdown 学习任务')
        show.add_argument('path')
        show.add_argument('--start', type=int, default=1)
        show.add_argument('--lines', type=int, default=80)
    tasks = commands.add_parser('tasks', help='查找学习任务目录中的 Markdown 文件')
    tasks.add_argument('query', nargs='?', default='')
    tasks.add_argument('--limit', type=int, default=20)
    for command, help_text in (('stats', '统计正文、内存片段、图件和方向'),
            ('reindex', '刷新内存视图，不写索引文件'),
            ('generate-navigation', '生成自写目录导航，保留手写说明，不改上游原件'),
            ('validate-layout', '检查元数据残留、本地 Markdown 链接和 5 MB 上限')):
        commands.add_parser(command, help=help_text)
    for command in ('import', 'add'):
        add = commands.add_parser(command, help='复制一份原生文件；出处和环境直接写在正文中')
        add.add_argument('file', type=Path)
        add.add_argument('--to', required=True, help='相对知识库的目标路径，例如 操作系统/Linux/读取文件.md')
        add.add_argument('--overwrite', action='store_true', help='明确替换已存在且内容不同的文件')
    return parser


def main(argv=None) -> int:
    parser = make_parser()
    args = parser.parse_args(argv)
    library = Library(ROOT)
    try:
        if args.command == 'search':
            if args.budget < 1:
                raise ValueError('budget 必须大于 0')
            print_search(library.search(args.query, topic=args.topic, kind=args.kind, limit=args.limit), args.budget)
        elif args.command in {'show', 'task'}:
            relative = args.path
            if args.command == 'task' and not relative.replace('\\', '/').startswith('学习任务/'):
                relative = '学习任务/' + relative
            if args.start < 1 or args.lines < 1:
                raise ValueError('start 和 lines 从 1 开始')
            path = safe_file(ROOT, relative, allowed=('学习任务',) if args.command == 'task' else ('知识库', '学习任务'))
            if path.suffix.lower() not in TEXT_FORMATS:
                raise ValueError('show 仅阅读文本文件，图件请用阅读页面打开')
            lines = read_document_text(path).splitlines()
            print(path.relative_to(ROOT).as_posix())
            if path.suffix.lower() in HTML_FORMATS:
                print('以下行号对应 HTML 可读文本；原始 HTML 由阅读页的原文件入口打开。')
            for number in range(args.start - 1, min(len(lines), args.start - 1 + args.lines)):
                print(f'{number + 1}: {lines[number]}')
        elif args.command == 'tasks':
            if args.limit < 1:
                raise ValueError('limit 必须大于 0')
            hits = []
            for path in visible_files(ROOT / '学习任务'):
                if path.suffix.lower() == '.md' and path.name.casefold() != 'readme.md' and path.stat().st_size <= MAX_FILE_SIZE:
                    text = path.read_text(encoding='utf-8-sig')
                    if args.query.casefold() in (path.as_posix() + '\n' + text).casefold():
                        hits.append((path, title_of(text, path)))
            for path, title in hits[:args.limit]:
                print(title + '\n' + path.relative_to(ROOT).as_posix())
            print(f'匹配 {len(hits)} 份任务。')
        elif args.command in {'stats', 'reindex'}:
            stats = library.stats()
            print(f"正文 {stats['documents']}；可查段落 {stats['fragments']}；图件 {stats['figures']}")
            if stats['local_documents']:
                print(f"其中本地阅读资料 {stats['local_documents']} 份；是否发布由 Git 排除规则决定。")
            for topic in stats['topics']:
                print(f"{topic['title']}：{topic['count']}")
            if args.command == 'reindex':
                print('已从普通文件刷新；没有写入磁盘索引。')
        elif args.command == 'validate-layout':
            errors = validate_layout(ROOT)
            print('\n'.join(errors) if errors else '检查通过：无元数据 JSON 残留，正式资料链接与公开导航正常，文件均未超过 5 MB。')
            print('说明：明确上游原件的内部跨页链接不计入错误；未收录页面等缺口见各库归档说明。')
            return int(bool(errors))
        elif args.command == 'generate-navigation':
            print(f'更新 {generate_navigation(ROOT)} 份 README。')
        elif args.command in {'import', 'add'}:
            print(import_file(ROOT, args.file, args.to, overwrite=args.overwrite))
    except (OSError, ValueError, UnicodeError) as exc:
        print('错误：' + str(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
