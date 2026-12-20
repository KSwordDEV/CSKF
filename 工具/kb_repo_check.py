"""发布前检查 Git 实际提交范围，不遍历被忽略的本地暂存与索引。

检查对象来自 git ls-files：文件上限 5 MB、正文语义路径、缓存混入、真实凭据
形态，以及本项目自写 Markdown 的相对链接。上游正文的跨页链接不承诺完整。
脚本只读仓库，可在提交前或 GitHub Actions 中运行，不调用外部服务。
"""
from __future__ import annotations

import csv
import io
import json
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parent.parent
MAX_FILE_BYTES = 5_000_000
FORBIDDEN_PARTS = {'本地缓存', 'work', 'indexes', '__pycache__', '.venv', 'node_modules', '本地阅读'}
TEXT_EXTENSIONS = {'.md', '.json', '.jsonl', '.py', '.js', '.css', '.html', '.yml', '.yaml', '.txt'}
# 这些是现有采集组使用的普通来源文件，不新增跟踪格式。只有记录中逐条
# 对应到上游路径的文件才视作原件，不能因课程目录里有来源说明就整目录跳过。
PROVENANCE_NAMES = {'来源说明.md', '课程来源说明.md', '来源与许可.md', '来源与范围.md',
                    '文件清单.md', '章节对照.md', '来源与校验清单.tsv'}
ORIGINAL_FOLDERS = {'source', '上游原文', '原文', '原件'}
# 只接受明确的许可证据包装名；仍须逐项记录，目录全覆盖才整体保护。
ORIGINAL_EVIDENCE_FOLDERS = {'许可原件', '许可与来源证据'}
CONVERTED = re.compile(r'可读转换|转换[稿件版]|阅读[稿件版]|整理稿|本库补写|原创')
CONVERTED_PATH = re.compile(r'可读转换|转换[稿件版]|阅读[稿件版]|整理稿|本库补写')
LINK = re.compile(r'(?<!!)\[[^\]\n]+\]\(\s*(<[^>\n]+>|(?:[^\s()]|\([^()]*\))+)\s*(?:[\"\'][^\n]*?[\"\'])?\s*\)')
# 只匹配实际令牌形态，不因教程提到“密码”或配置名而拒绝知识正文。
PRIVATE_KEY = re.compile(r'-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----')
# 只跳过完整的省略号占位块；不解码正文或放宽实际私钥的检测形态。
# \n/\r 是源码中的换行转义，\s 是文件中的实际空白；标签须逐字一致。
PRIVATE_KEY_PLACEHOLDER = re.compile(
    r'-----BEGIN (?P<label>(?:RSA |EC |OPENSSH )?PRIVATE KEY)-----'
    r'(?:\s|\\[nr])*\.\.\.(?:\s|\\[nr])*-----END (?P=label)-----')
SECRETS = [
    re.compile(r'gh[pousr]_[A-Za-z0-9]{30,}'),
    re.compile(r'github_pat_[A-Za-z0-9_]{60,}'),
    re.compile(r'AKIA[0-9A-Z]{16}'),
    re.compile(r'\bsk\.eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+'),  # Mapbox 私密令牌形态。
    PRIVATE_KEY,
]


def has_credentials(text: str) -> bool:
    """每个私钥起始标记单独判断，完整占位块不影响同文其他凭据检查。"""
    for pattern in SECRETS:
        if pattern is PRIVATE_KEY:
            if any(PRIVATE_KEY_PLACEHOLDER.match(text, match.start()) is None
                   for match in pattern.finditer(text)):
                return True
        elif pattern.search(text):
            return True
    return False


def tracked_paths() -> list[str]:
    raw = subprocess.check_output(['git', 'ls-files', '-z'], cwd=ROOT)
    return [value.decode('utf-8') for value in raw.split(b'\0') if value]


def read_text(relative: str, warnings: dict) -> str:
    """扫描用文本不写回原件；非法 UTF-8 不终止整次发布检查。

    替换坏字节后仍可识别周围的 ASCII 凭据形态。警告只记路径和处理方式，
    不附异常原文、坏字节上下文或匹配出的秘密，也不声称已识别上游编码。
    """
    data = (ROOT / relative).read_bytes()
    try:
        return data.decode('utf-8-sig')
    except UnicodeDecodeError:
        warnings[relative] = {'path': relative, 'warning': '非 UTF-8 文本；已替换非法字节后扫描，未识别原编码'}
        return data.decode('utf-8-sig', errors='replace')


def markdown_links(text: str):
    """读取普通 Markdown 链接及其行号，排除图片、围栏与行内代码示例。"""
    fence, length = '', 0
    for number, line in enumerate(text.splitlines(), 1):
        marker = re.match(r'^ {0,3}(`{3,}|~{3,})(.*)$', line)
        if marker:
            run, tail = marker.groups()
            if not fence:
                fence, length = run[0], len(run)
            elif run[0] == fence and len(run) >= length and not tail.strip():
                fence = ''
            continue
        if fence:
            continue
        line = re.sub(r'`+[^`]*`+', '', line)
        for match in LINK.finditer(line):
            yield match[1].strip('<>'), number


def local_target(relative: str, target: str, *, root: Path | None = None) -> str | None:
    """返回项目根相对路径；远程 URL 与页内锚点不属于提交路径检查。"""
    parsed = urlsplit(target)
    if parsed.scheme or parsed.netloc or not parsed.path:
        return None
    path = unquote(parsed.path)
    root = (ROOT if root is None else root).resolve()
    local = (root / path.lstrip('/') if path.startswith('/') else (root / relative).parent / path).resolve()
    return local.relative_to(root).as_posix()  # 越出仓库时由调用方报告。


def checksum_record(name: str) -> bool:
    return name.casefold().startswith('sha256sums') or name in {'校验清单.sha256', '原文校验.sha256'}


def provenance_record(name: str) -> bool:
    return name in PROVENANCE_NAMES or checksum_record(name)


def upstream_materials(files: set[str], sources: dict[str, str], *,
                       root: Path | None = None) -> tuple[set[str], set[str]]:
    """按普通来源表和校验清单识别原件及其子树，不依赖分类名或目录深度。

    原文包装目录也要有逐文件记录才能保护；任意一个名为 source 的自写目录
    不会自动免检。其他原目录仅在清单覆盖其中全部文件时保护。来源说明和
    明确标为转换、补写的内容仍检查，转换类型优先于本地 SHA-256 记录。
    """
    root = (ROOT if root is None else root).resolve()
    # 名称已明确声明是阅读/转换产物时，不让仅列本地摘要的清单改变其身份。
    # 使用有界的命名约定，不把普通“阅读器”“类型转换”章节误判为转换稿。
    conversions = {path for path in files if any(
        Path(part).stem in {'阅读', '转换'} or CONVERTED_PATH.search(part)
        for part in Path(path).parts[1:])}
    originals, evidence = set(), set()

    def remember(source: str, target: str, *, transformed=False, literal=False):
        try:
            if literal:
                # SHA/TSV 路径是文件名，不把其中的 %、#、? 当作 URL 语法。
                local = ((root / source).parent / target).resolve().relative_to(root).as_posix()
            else:
                local = local_target(source, target, root=root)
            if local in files and not provenance_record(Path(local).name):
                (conversions if transformed else originals).add(local)
                if not transformed:
                    evidence.add((source, local))
        except ValueError:
            pass  # 来源表中的外部上下文不能扩大免检范围到仓库之外。

    for relative, text in sources.items():
        if checksum_record(Path(relative).name):
            entries = []
            for line in text.splitlines():
                match = re.match(r'^[0-9a-fA-F]{64}\s+[ *]?(.+)$', line)
                if match:
                    entries.append(match[1])
            # 同时含原文和阅读转换树的是本地交付完整性清单，根层说明文件
            # 不能仅因被计算摘要就成为上游原件。独立来源表仍可逐项确认它们。
            raw_layout = any(any(part in ORIGINAL_FOLDERS for part in Path(value).parts) for value in entries)
            authored_entries = set()
            if raw_layout:
                # 部分交付没有“阅读”目录，章入口与原文树并排。只有成员自己
                # 明确声明仅补出处/入口时才据此判断身份，不按任意文件名猜测。
                for target in entries:
                    if (Path(target).suffix.lower() != '.md'
                            or any(part in ORIGINAL_FOLDERS | ORIGINAL_EVIDENCE_FOLDERS
                                   for part in Path(target).parts)):
                        continue
                    try:
                        path = ((root / relative).parent / target).resolve()
                        local = path.relative_to(root).as_posix()
                        if local not in files or path.stat().st_size > MAX_FILE_BYTES:
                            continue
                        body = sources.get(local)
                        if body is None:
                            body = path.read_text(encoding='utf-8-sig')
                        if (re.search(r'(?:本页|本文|此页)(?:只|仅)[^\n。；]{0,50}(?:出处|来源)[^\n。；]{0,50}(?:入口|导航)', body)
                                and re.search(r'\[(?:阅读|查看|打开)?(?:完整)?(?:上游)?(?:原文|正文)[^\]\n]*\]\(', body)):
                            authored_entries.add(target)
                            conversions.add(local)
                    except (OSError, UnicodeError, ValueError):
                        continue  # 读取问题由常规检查报告，不从坏编码推断身份。
            mixed = (raw_layout and (bool(authored_entries)
                     or any(any(Path(part).stem in {'阅读', '转换'} or CONVERTED_PATH.search(part)
                                for part in Path(value).parts) for value in entries)))
            for target in entries:
                if mixed and (len(Path(target).parts) == 1
                        or target in authored_entries
                        or (authored_entries and Path(target).name.casefold() == 'readme.md'
                            and not any(part in ORIGINAL_FOLDERS | ORIGINAL_EVIDENCE_FOLDERS
                                        for part in Path(target).parts))):
                    continue
                remember(relative, target, literal=True)
            continue
        if Path(relative).suffix.lower() == '.tsv':
            for row in csv.DictReader(io.StringIO(text), delimiter='\t'):
                if row.get('本地路径') and row.get('上游路径'):
                    remember(relative, row['本地路径'], literal=True,
                             transformed=bool(CONVERTED.search(row.get('类型') or '')))
            continue
        table = False
        for line in text.splitlines():
            if not line.lstrip().startswith('|'):
                table = False
                continue
            if '本地' in line and ('上游' in line or '来源' in line):
                table = True
            elif table and re.search(r'https?://', line):
                for target, _ in markdown_links(line):
                    remember(relative, target, transformed=bool(CONVERTED.search(line)))
        # Django/WSTG 的来源说明按文件标题分节，节内给出直接来源 URL，
        # 并非表格。仅把这种有具体出处的文件标题作为原件路径。
        for block in re.split(r'(?m)^###\s+', text)[1:]:
            name, _, details = block.partition('\n')
            if '直接来源' in details and re.search(r'https?://', details):
                remember(relative, name.strip().strip('`'),
                         transformed=bool(CONVERTED.search(details)))
    originals.difference_update(conversions)
    candidates = set()
    for source, local in evidence:
        if local not in originals:
            continue
        path = Path(local)
        # 包装目录可以由迁到共用来源目录的 TSV/章节对照反向确认。
        candidates.update(parent.as_posix() for parent in path.parents
                          if parent.name in ORIGINAL_FOLDERS | ORIGINAL_EVIDENCE_FOLDERS
                          and parent.parts[0] == '知识库')
        try:
            within = path.relative_to(Path(source).parent)
        except ValueError:
            continue
        if len(within.parts) > 1:
            candidates.add((Path(source).parent / within.parts[0]).as_posix())
    folders = set()
    for folder in candidates:
        members = {path for path in files if path.startswith(folder + '/')}
        if not members or members & conversions or any(provenance_record(Path(path).name) for path in members):
            continue
        if (Path(folder).name in ORIGINAL_FOLDERS
                or members <= originals):
            folders.add(folder)
    return originals, folders


def upstream_documents(files: set[str], sources: dict[str, str]) -> set[str]:
    """保留逐文件识别接口；目录保护由 upstream_materials 同时返回。"""
    return upstream_materials(files, sources)[0]


def is_project_navigation(relative: str, originals: set[str], folders: set[str] = frozenset()) -> bool:
    """检查自写 Markdown，包括来源、转换稿和入口；不改查上游跨页链接。"""
    parts = Path(relative).parts
    name = parts[-1].casefold()
    if len(parts) == 1 or parts[0] == '项目文档':
        return Path(relative).suffix.lower() == '.md'
    if relative in originals or any(parent.as_posix() in folders for parent in Path(relative).parents):
        return False
    if name == 'agents.md':
        return True
    return parts[0] == '知识库' and Path(relative).suffix.lower() == '.md'


def check() -> dict:
    files = tracked_paths()
    tracked = set(files)
    # Git 不跟踪目录本身；目录链接只有在目录确含 tracked 文件时才可发布。
    directories = {parent.as_posix() for relative in files for parent in Path(relative).parents}
    problems, total, largest, warnings = [], 0, [], {}
    sources = {}
    for relative in files:
        path = ROOT / relative
        if (Path(relative).parts[0] == '知识库' and provenance_record(path.name)
                and path.is_file() and path.stat().st_size <= MAX_FILE_BYTES):
            try:
                sources[relative] = read_text(relative, warnings)
            except OSError:
                pass  # 后面的逐文件检查统一报告读取失败。
    originals, original_folders = upstream_materials(tracked, sources)
    for relative in files:
        path = ROOT / relative
        if not path.is_file():
            problems.append({'path': relative, 'error': '已跟踪文件在工作区缺失'})
            continue
        size = path.stat().st_size
        total += size
        largest.append((size, relative))
        if size > MAX_FILE_BYTES:
            problems.append({'path': relative, 'error': '单文件超过 5 MB', 'bytes': size})
        if any(part in FORBIDDEN_PARTS for part in Path(relative).parts):
            problems.append({'path': relative, 'error': '缓存或暂存混入提交'})
        if path.suffix.lower() in {'.sqlite', '.sqlite3', '.db', '.traineddata', '.zip', '.7z', '.pcap', '.dmp', '.iso', '.vmdk'}:
            problems.append({'path': relative, 'error': '大型运行载荷或派生文件类型混入提交'})
        if path.name in {'信息.json', '片段.json', '文档路径.json', '附件摘要.json'}:
            problems.append({'path': relative, 'error': '旧跟踪文件混入提交'})
        if path.suffix.lower() not in TEXT_EXTENSIONS:
            continue
        try:
            text = sources[relative] if relative in sources else read_text(relative, warnings)
        except OSError:
            problems.append({'path': relative, 'error': '无法读取已跟踪文本文件'})
            continue
        if has_credentials(text):
            # 仅报路径，不把可能的秘密再次输出到终端或 Actions 日志。
            problems.append({'path': relative, 'error': '发现需人工核对的凭据形态'})
        if is_project_navigation(relative, originals, original_folders):
            for target, line in markdown_links(text):
                try:
                    local = local_target(relative, target)
                    if local is None:
                        continue
                    present = ROOT / local
                    published = ((local in tracked and present.is_file())
                                 or (local in directories and present.is_dir()))
                    if published:
                        continue
                    reason = '项目导航目标未跟踪或不可达'
                except ValueError:
                    reason = '项目导航目标超出仓库或链接格式无效'
                # 行号足以定位坏链接，不回显可能含凭据的链接目标或正文。
                problems.append({'path': relative, 'error': reason, 'line': line})
    return {'files': len(files), 'bytes': total, 'max_file_bytes': MAX_FILE_BYTES,
            'largest': [{'bytes': size, 'path': path} for size, path in sorted(largest, reverse=True)[:5]],
            'problems': problems, 'warnings': list(warnings.values()),
            'status': 'passed' if not problems else 'failed'}


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    result = check()
    print(json.dumps(result, ensure_ascii=False, indent=2))
    sys.exit(0 if result['status'] == 'passed' else 1)
