"""仅监听本机的只读知识库页面，直接读取 Markdown、源码和图件。

运行 ``python 工具/kb_server.py --port 8765`` 后访问 http://127.0.0.1:8765。
JSON 只用于 HTTP 响应；不读取元数据 JSON，不建数据库或其他磁盘索引。
"""
from __future__ import annotations

import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
from pathlib import Path
import re
import threading
from urllib.parse import parse_qs, unquote, urlsplit

import kb

ROOT = Path(__file__).resolve().parent.parent
MAX_RESPONSE_FILE = kb.MAX_FILE_SIZE
_library = None
_library_lock = threading.Lock()


def library() -> kb.Library:
    """服务启动后复用内存文本；根目录变化时重新建立，测试不需全局清理。"""
    global _library
    with _library_lock:
        if _library is None or _library.root != ROOT.resolve():
            _library = kb.Library(ROOT)
        return _library


def documents() -> list[dict]:
    return [doc.summary() for doc in library().refresh()]


def allowed_file(relative: str) -> Path:
    return kb.safe_file(ROOT, relative)


def document_payload(identity: str) -> dict:
    doc = library().document(identity)
    assets = []
    for link in kb.markdown_links(doc.text):
        try:
            target = kb.resolve_link(ROOT, ROOT / doc.path, link)
            if target is not None and target.suffix.lower() in kb.IMAGE_FORMATS:
                relative = target.relative_to(ROOT.resolve()).as_posix()
                allowed_file(relative)
                if not any(asset['path'] == relative for asset in assets):
                    assets.append({'path': relative, 'original_name': target.name})
        except (OSError, ValueError):
            continue  # 失效链接仍保留在正文，由 validate-layout 单独报告。
    outcome = ({'evidence_status': doc.card.get('evidence_status', ''),
                'version': doc.card.get('version', '')} if doc.card else None)
    return {'id': doc.path, 'title': doc.title, 'path': doc.path, 'text': doc.text,
            'topics': doc.topics, 'applicability': {},
            'line_basis': 'html-readable-text' if Path(doc.path).suffix.lower() in kb.HTML_FORMATS else 'file',
            'source': {'title': '出处和适用条件见正文', 'url': None, 'license': {}},
            'revision': None, 'outcome': outcome,
            'fragments': [{key: hit[key] for key in ('id', 'title', 'kind')} for hit in doc.fragments],
            'assets': assets}


def tree_payload() -> dict:
    grouped = {}
    for doc in documents():
        parts = Path(doc['path']).parts
        group = parts[1] if len(parts) > 2 else '资料'
        child = parts[2] if len(parts) > 3 else '本层资料'
        grouped.setdefault(group, {}).setdefault(child, []).append(doc)
    return {'groups': [{'title': title, 'children': [
        {'title': child, 'documents': sorted(values, key=lambda doc: (doc['title'], doc['path']))}
        for child, values in sorted(children.items())]} for title, children in sorted(grouped.items())]}


def stats_payload() -> dict:
    return library().stats()


def search_payload(parameters: dict) -> dict:
    return library().search(parameters.get('q', [''])[0].strip(),
        topic=parameters.get('topic', [''])[0], kind=parameters.get('kind', [''])[0],
        limit=min(100, max(1, int(parameters.get('limit', ['20'])[0]))),
        offset=max(0, int(parameters.get('offset', ['0'])[0])))


def fragment_payload(identity: str) -> dict:
    # 行号只定位当前文件，不建立历史版本或独立片段记录。
    match = re.fullmatch(r'(.+)@L([1-9]\d*)-L([1-9]\d*)', identity)
    if not match:
        raise ValueError('片段定位格式为 知识库/方向/题名.md@L起行-L末行')
    path, start, end = match[1], int(match[2]), int(match[3])
    doc = library().document(path)
    outcome = ({'evidence_status': doc.card.get('evidence_status', ''),
                'version': doc.card.get('version', '')} if doc.card else None)
    for hit in doc.fragments:
        if hit['id'] == identity:
            return {'meta': {key: value for key, value in hit.items() if key != 'text'},
                    'outcome': outcome, 'text': hit['text'], 'doc_id': path}
    lines = doc.text.splitlines()
    if start > end or end > len(lines):
        raise ValueError('行范围超出当前正文，请重新搜索')
    # 允许用户自己指定合理行范围；不会将旧片段误称为固定版本。
    text = '\n'.join(lines[start - 1:end])
    return {'meta': {'id': identity, 'doc_id': path, 'title': doc.title,
                    'kind': kb.kind_of(Path(path), text), 'topics': doc.topics,
                    'applicability': {}, 'outcome': outcome,
                    'references': [{'path': path, 'line_start': start, 'line_end': end}]},
            'text': text, 'doc_id': path}


class Handler(BaseHTTPRequestHandler):
    server_version = 'KnowledgeReader/2.0'

    def log_message(self, format, *arguments):
        pass  # 不在控制台重复记录读者查询词。

    def reply(self, data: bytes, content_type: str, status=200, *, raw_file=False, head=False):
        self.send_response(status)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(data)))
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Cache-Control', 'no-store')
        # 收录的 HTML/SVG 仅作为独立资料查看，不能运行其中脚本。
        policy = "sandbox; default-src 'none'; img-src data:; style-src 'unsafe-inline'" if raw_file else (
            "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
            "connect-src 'self'; object-src 'none'; frame-ancestors 'none'")
        self.send_header('Content-Security-Policy', policy)
        self.end_headers()
        if not head:
            self.wfile.write(data)

    def as_json(self, value, status=200, *, head=False):
        self.reply(json.dumps(value, ensure_ascii=False).encode('utf-8'),
                   'application/json; charset=utf-8', status, head=head)

    def read_request(self, *, head=False):
        try:
            # 拒绝陌生 Host，避免外部页面经 DNS 重绑定把本地资料当作自己的站点。
            host = self.headers.get('Host', '').casefold()
            if host not in {f'127.0.0.1:{self.server.server_port}', f'localhost:{self.server.server_port}'}:
                raise PermissionError('阅读服务只接受本机地址')
            parsed = urlsplit(self.path)
            parameters = parse_qs(parsed.query, keep_blank_values=True)
            route = unquote(parsed.path)
            if route == '/api/tree':
                self.as_json(tree_payload(), head=head)
            elif route == '/api/stats':
                self.as_json(stats_payload(), head=head)
            elif route == '/api/search':
                self.as_json(search_payload(parameters), head=head)
            elif route == '/api/document':
                self.as_json(document_payload(parameters.get('id', [''])[0]), head=head)
            elif route == '/api/fragment':
                self.as_json(fragment_payload(parameters.get('id', [''])[0]), head=head)
            elif route == '/file':
                path = allowed_file(parameters.get('path', [''])[0])
                content_type = mimetypes.guess_type(path.name)[0] or 'application/octet-stream'
                if path.suffix.lower() in kb.TEXT_FORMATS - kb.HTML_FORMATS:
                    content_type = 'text/plain; charset=utf-8'
                self.reply(path.read_bytes(), content_type, raw_file=True, head=head)
            elif route.startswith('/api/'):
                raise FileNotFoundError('接口不存在')
            else:
                name = '首页.html' if route == '/' else route.lstrip('/')
                # 页面目录也使用相同的路径检查，不允许遍历到工具或项目配置。
                path = kb.safe_file(ROOT, '检索页面/' + name, allowed=('检索页面',))
                if path.suffix.lower() not in {'.html', '.css', '.js', '.svg', '.png', '.ico'}:
                    raise PermissionError('此文件不是页面资源')
                content_type = mimetypes.guess_type(path.name)[0] or 'application/octet-stream'
                if path.suffix.lower() in {'.html', '.css', '.js'}:
                    content_type += '; charset=utf-8'
                self.reply(path.read_bytes(), content_type, head=head)
        except PermissionError as exc:
            self.as_json({'error': str(exc)}, 403, head=head)
        except (ValueError, UnicodeError) as exc:
            self.as_json({'error': str(exc)}, 400, head=head)
        except FileNotFoundError as exc:
            self.as_json({'error': str(exc)}, 404, head=head)
        except OSError:
            self.as_json({'error': '文件暂时不可读，请稍后重试'}, 503, head=head)

    def do_GET(self):
        self.read_request()

    def do_HEAD(self):
        self.read_request(head=True)

    def reject_write(self):
        self.as_json({'error': '只读阅读服务，不提供写入接口'}, 405)

    do_POST = do_PUT = do_PATCH = do_DELETE = do_OPTIONS = reject_write


def main(argv=None):
    parser = argparse.ArgumentParser(description='本机只读阅读页：普通文件即时可查，无磁盘索引。')
    parser.add_argument('--port', type=int, default=8765)
    args = parser.parse_args(argv)
    server = ThreadingHTTPServer(('127.0.0.1', args.port), Handler)
    print(f'知识库阅读：http://127.0.0.1:{server.server_port}', flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == '__main__':
    main()
