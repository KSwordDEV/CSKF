"""通过随机回环端口验证只读阅读服务；全部正文、源码与图件均为合成文件。

运行：python -B -m unittest discover -s 工具 -p test_kb_server.py -v
不访问外网、不执行收录示例、不依赖数据库或元数据文件。
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

import kb_server


class ReaderTests(unittest.TestCase):
    def setUp(self):
        directory = Path(__file__).resolve().parent.parent / '本地缓存/服务测试'
        directory.mkdir(parents=True, exist_ok=True)
        self.temporary = tempfile.TemporaryDirectory(dir=directory)
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.relative = '知识库/操作系统/Linux/中文读取.md'
        self.write(self.relative, '# 中文读取\n\n适用：合成的普通文件。\n\n```python\nvalue = "text only"\n```\n\n![关系图](../../参考资料/附件/关系图.svg)\n\n[另一份](另一份.md)\n\n出处：本地原创测试。\n')
        self.write('知识库/操作系统/Linux/另一份.md', '# 另一份\n\n普通 Markdown 链接目标。\n')
        self.asset = self.write('知识库/参考资料/附件/关系图.svg', '<svg xmlns="http://www.w3.org/2000/svg"/>')
        self.write('检索页面/首页.html', '<!doctype html><title>合成阅读页</title>')
        root_patch = patch.object(kb_server, 'ROOT', self.root)
        root_patch.start()
        self.addCleanup(root_patch.stop)
        self.server = kb_server.ThreadingHTTPServer(('127.0.0.1', 0), kb_server.Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self.stop_server)
        self.base = f'http://127.0.0.1:{self.server.server_port}'

    def write(self, relative, text):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding='utf-8')
        return path

    def stop_server(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)

    def get(self, route, **parameters):
        url = self.base + quote(route, safe='/') + ('?' + urlencode(parameters) if parameters else '')
        with urlopen(url, timeout=3) as response:
            return json.load(response)

    def test_tree_stats_and_document_work_without_database(self):
        before = set(self.root.rglob('*'))
        tree = self.get('/api/tree')
        group = next(group for group in tree['groups'] if group['title'] == '操作系统')
        self.assertEqual(group['children'][0]['title'], 'Linux')
        self.assertIn(self.relative, [doc['id'] for doc in group['children'][0]['documents']])
        stats = self.get('/api/stats')
        self.assertEqual(stats['documents'], 2)
        self.assertEqual(stats['figures'], 1)
        self.assertGreaterEqual(stats['fragments'], 2)
        self.assertIn('操作系统', [topic['id'] for topic in stats['topics']])
        doc = self.get('/api/document', id=self.relative)
        self.assertEqual(doc['id'], self.relative)
        self.assertEqual(doc['path'], self.relative)
        self.assertEqual(doc['text'], (self.root / self.relative).read_text(encoding='utf-8'))
        self.assertEqual(doc['applicability'], {})
        self.assertIsNone(doc['revision'])
        self.assertIsNone(doc['outcome'])
        self.assertEqual(doc['source']['license'], {})
        self.assertEqual(doc['assets'][0]['path'], '知识库/参考资料/附件/关系图.svg')
        self.assertEqual(before, set(self.root.rglob('*')))

    def test_search_fragment_and_live_update(self):
        result = self.get('/api/search', q='text only', kind='code')
        self.assertEqual(result['matched'], 1)
        hit = result['results'][0]
        self.assertEqual(hit['doc_id'], self.relative)
        self.assertIn('```python', hit['text'])
        self.assertIn('\n```', hit['text'])
        fragment = self.get('/api/fragment', id=hit['id'])
        self.assertEqual(fragment['text'], hit['text'])
        self.assertEqual(fragment['meta']['references'], hit['references'])
        path = self.root / self.relative
        previous = path.stat().st_mtime_ns
        path.write_text('# 中文读取\n\n全新独立条目。\n', encoding='utf-8')
        os.utime(path, ns=(previous + 1_000_000, previous + 1_000_000))
        self.assertEqual(self.get('/api/search', q='全新独立条目')['matched'], 1)
        self.assertEqual(self.get('/api/search', q='text only')['matched'], 0)

    def test_pagination_total_is_not_page_length(self):
        for number in range(6):
            self.write(f'知识库/演示/分页{number}.md', '# 分页\n\n分页合成样本。\n')
        first = self.get('/api/search', q='分页合成样本', limit=2, offset=0)
        second = self.get('/api/search', q='分页合成样本', limit=2, offset=2)
        self.assertEqual(first['matched'], 6)
        self.assertEqual(second['matched'], 6)
        self.assertEqual(second['offset'], 2)
        self.assertEqual(len(second['results']), 2)
        self.assertTrue(set(hit['id'] for hit in first['results']).isdisjoint(hit['id'] for hit in second['results']))

    def test_file_route_serves_exact_figure_and_native_source(self):
        self.write('知识库/编程/中文示例.py', '# 不执行\nvalue = "原生代码"\n')
        for relative in ('知识库/参考资料/附件/关系图.svg', '知识库/编程/中文示例.py', self.relative):
            with urlopen(self.base + '/file?' + urlencode({'path': relative}), timeout=3) as response:
                self.assertEqual(response.read(), (self.root / relative).read_bytes())
                self.assertIn('sandbox', response.headers['Content-Security-Policy'])
                self.assertEqual(response.headers['X-Content-Type-Options'], 'nosniff')
        code = self.get('/api/document', id='知识库/编程/中文示例.py')
        self.assertIn('原生代码', code['text'])
        self.assertEqual(code['fragments'][0]['kind'], 'code')

    def test_html_local_reading_and_basic_tutorial_appear_as_documents(self):
        html_path = '知识库/参考资料/引用原文乙/本地阅读/全文.html'
        html = '<!doctype html><html><body><h1>本地书籍全文</h1><p>原文检索样本。</p><script>脚本不索引</script></body></html>'
        self.write(html_path, html)
        self.write('知识库/基础教程/操作系统/第一章.md', '# 第一章\n\n课程正文。\n')
        self.write('.gitignore', '**/本地阅读/\n')
        doc = self.get('/api/document', id=html_path)
        self.assertIn('原文检索样本', doc['text'])
        self.assertNotIn('<script>', doc['text'])
        self.assertEqual(doc['line_basis'], 'html-readable-text')
        result = self.get('/api/search', q='原文检索样本')
        self.assertEqual(result['matched'], 1)
        self.assertEqual(result['results'][0]['doc_id'], html_path)
        groups = self.get('/api/tree')['groups']
        self.assertIn('基础教程', [group['title'] for group in groups])
        with urlopen(self.base + '/file?' + urlencode({'path': html_path}), timeout=3) as response:
            self.assertEqual(response.read().decode('utf-8'), html)
            self.assertIn('text/html', response.headers['Content-Type'])
            self.assertIn('sandbox', response.headers['Content-Security-Policy'])

    def test_nonmaterial_paths_absolute_paths_and_traversal_are_rejected(self):
        self.write('work/private.txt', 'private fixture')
        for route, parameters in (('/file', {'path': 'work/private.txt'}),
                ('/file', {'path': '知识库/../../work/private.txt'}),
                ('/file', {'path': 'C:/Windows/win.ini'}),
                ('/api/document', {'id': 'work/private.txt'}),
                ('/../工具/kb.py', {})):
            with self.subTest(route=route, parameters=parameters), self.assertRaises(HTTPError) as context:
                self.get(route, **parameters)
            self.assertEqual(context.exception.code, 403)

    def test_write_methods_have_no_effect(self):
        before = {path: path.read_bytes() for path in self.root.rglob('*') if path.is_file()}
        for method in ('POST', 'PUT', 'PATCH', 'DELETE'):
            with self.subTest(method=method), self.assertRaises(HTTPError) as context:
                urlopen(Request(self.base + '/api/document', data=b'not written', method=method), timeout=3)
            self.assertEqual(context.exception.code, 405)
        self.assertEqual(before, {path: path.read_bytes() for path in self.root.rglob('*') if path.is_file()})

    def test_static_page_head_and_unknown_route(self):
        with urlopen(self.base, timeout=3) as response:
            self.assertIn('合成阅读页', response.read().decode('utf-8'))
        with urlopen(Request(self.base + '/api/stats', method='HEAD'), timeout=3) as response:
            self.assertEqual(response.read(), b'')
        with self.assertRaises(HTTPError) as context:
            self.get('/api/unknown')
        self.assertEqual(context.exception.code, 404)

    def test_command_card_evidence_status_is_returned_in_document_fragment_and_search(self):
        relative = '知识库/演示安全/命令卡/演示命令卡.md'
        self.write(relative, '# 演示命令卡\n- 适用系统与版本：Linux 6.12\n- 前提：授权靶场\n'
                   '- 证据状态：文档核对（对照手册第 3 节）\n\n## 命令\n\n服务端检索标记。\n')
        hit = self.get('/api/search', q='服务端检索标记')['results'][0]
        self.assertEqual(hit['doc_id'], relative)
        self.assertEqual(hit['evidence_status'], '文档核对（对照手册第 3 节）')
        self.assertEqual(hit['applicable_version'], 'Linux 6.12')
        doc = self.get('/api/document', id=relative)
        self.assertEqual(doc['outcome'], {'evidence_status': '文档核对（对照手册第 3 节）', 'version': 'Linux 6.12'})
        fragment = self.get('/api/fragment', id=hit['id'])
        self.assertEqual(fragment['outcome'], doc['outcome'])
        plain = self.get('/api/document', id=self.relative)
        self.assertIsNone(plain['outcome'])

    def test_foreign_host_and_invalid_fragment_are_rejected(self):
        with self.assertRaises(HTTPError) as context:
            urlopen(Request(self.base + '/api/stats', headers={'Host': 'example.invalid'}), timeout=3)
        self.assertEqual(context.exception.code, 403)
        for identity in ('frag-123', self.relative + '@L1-L9999'):
            with self.subTest(identity=identity), self.assertRaises(HTTPError) as context:
                self.get('/api/fragment', id=identity)
            self.assertEqual(context.exception.code, 400)


if __name__ == '__main__':
    unittest.main(verbosity=2)
