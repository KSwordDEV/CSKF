"""普通文件工具的回归测试；只操作合成资料，不运行收录代码、不联网。

运行：python -B -m unittest discover -s 工具 -p test_kb.py -v
测试暂存放在本地缓存，退出即删除；不会复制真实知识库或生成磁盘索引。
"""
from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import kb
import kb_repo_check


class PlainFileTests(unittest.TestCase):
    def setUp(self):
        folder = Path(__file__).resolve().parent.parent / '本地缓存/工具测试'
        folder.mkdir(parents=True, exist_ok=True)
        self.temporary = tempfile.TemporaryDirectory(dir=folder)
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.library = kb.Library(self.root)

    def write(self, relative, text):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding='utf-8')
        return path

    def cli(self, *arguments):
        output = io.StringIO()
        with patch.object(kb, 'ROOT', self.root), redirect_stdout(output), redirect_stderr(output):
            code = kb.main(list(arguments))
        return code, output.getvalue()

    def init_git(self):
        if shutil.which('git') is None:
            self.skipTest('本机没有 Git；普通文件退回路径另有测试')
        subprocess.run(['git', 'init', '-q', str(self.root)], check=True,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE)

    def test_chinese_plain_markdown_is_searchable_without_metadata_or_database(self):
        relative = '知识库/操作系统/Linux/读取普通文件.md'
        self.write(relative, '# 读取普通文件\n\n适用：Python 3。只读取给定路径。\n\n```python\nprint("fixture only")\n```\n')
        before = sorted(path.relative_to(self.root).as_posix() for path in self.root.rglob('*'))
        result = self.library.search('读取', topic='Linux', kind='code')
        hit = result['results'][0]
        self.assertEqual(hit['doc_id'], relative)
        self.assertTrue(hit['id'].startswith(relative + '@L'))
        self.assertEqual(hit['references'][0]['path'], relative)
        self.assertIn('适用：Python 3', hit['text'])
        self.assertEqual(before, sorted(path.relative_to(self.root).as_posix() for path in self.root.rglob('*')))
        self.assertFalse(list(self.root.rglob('*.db')))
        self.assertFalse(list(self.root.rglob('*.json')))

    def test_single_file_change_addition_and_deletion_need_no_reindex(self):
        first = self.write('知识库/演示/第一份.md', '# 第一份\n\n旧内容。\n')
        second = self.write('知识库/演示/第二份.md', '# 第二份\n\n保持不变。\n')
        self.library.refresh()
        previous = self.library._documents[second.relative_to(self.root).as_posix()]
        # 用相同字节长度验证 mtime 变化也会触发刷新，不靠大小变化蒙混过关。
        first.write_text('# 第一份\n\n新内容。\n', encoding='utf-8')
        old_time = self.library._documents[first.relative_to(self.root).as_posix()].signature[0]
        os.utime(first, ns=(old_time + 1_000_000, old_time + 1_000_000))
        self.assertEqual(self.library.search('新内容')['matched'], 1)
        self.assertEqual(self.library.search('旧内容')['matched'], 0)
        self.assertIs(previous, self.library._documents[second.relative_to(self.root).as_posix()])
        added = self.write('知识库/演示/独立新增.md', '# 独立新增\n\n新增示例。\n')
        self.assertEqual(self.library.search('新增示例')['matched'], 1)
        added.unlink()
        self.assertEqual(self.library.search('新增示例')['matched'], 0)

    def test_single_article_source_gateway_ranks_below_same_title_body_and_remains_readable(self):
        base = '知识库/演示安全/官方资料'
        entry = base + '/策略基线.md'
        original = base + '/原文/策略.md'
        text = '# 策略基线\n\n[阅读完整上游原文](原文/策略.md) · [本主题导航](README.md)\n\n正文是上游中文原文；本页只补出处和离线阅读入口。\n\n## 出处与适用条件\n\n- 来源：https://example.invalid/policy\n- 许可：CC BY 4.0；取得时间：2026-12-20。\n'
        self.write(entry, text)
        self.write(original, '# 策略基线\n\n策略基线规定限制级别逐级叠加。受限策略禁止特权容器，并要求丢弃不必要的能力。\n')
        result = self.library.search('策略基线', limit=1)
        self.assertEqual(result['results'][0]['doc_id'], original)
        self.assertIn('限制级别逐级叠加', result['results'][0]['text'])
        self.assertEqual({hit['doc_id'] for hit in self.library.search('策略基线')['results']},
                         {entry, original})  # 入口只降权，仍可搜索和展开。
        self.assertEqual(self.library.document(entry).text, text)
        status, output = self.cli('show', entry)
        self.assertEqual(status, 0)
        self.assertIn('本页只补出处和离线阅读入口', output)
        status, output = self.cli('search', '策略基线', '--topic', '官方资料', '--limit', '1', '--budget', '450')
        self.assertEqual(status, 0)
        self.assertIn('限制级别逐级叠加', output)

    def test_authored_annotations_and_multi_question_navigation_keep_normal_search_weight(self):
        base = '知识库/演示安全'
        self.write(base + '/甲.md', '# 机制甲\n')
        self.write(base + '/乙.md', '# 机制乙\n')
        texts = {
            '说明.md': '# 注释\n\n[阅读完整上游原文](甲.md)\n\n独立机制说明：策略只约束新请求，不会改变已有对象的状态。\n\n来源：https://example.invalid/\n',
            '补充说明.md': '# 补充说明\n\n本页只补出处和阅读入口。\n\n[阅读完整上游原文](甲.md)\n\n独立判断：默认策略不影响已经创建的对象，更新时需要另查存量。\n',
            '多问题.md': '# 多问题导读\n\n本页只补出处和阅读入口。\n\n[阅读完整上游原文](甲.md)\n\n- [怎样验证约束](乙.md)\n',
            '配置说明.md': '# 配置说明\n\n本页只补出处和阅读入口。\n\n[阅读完整上游原文](甲.md)\n\n```yaml\n# 独立配置说明\nenforce: restricted\n```\n',
        }
        for name, text in texts.items():
            self.write(base + '/' + name, text)
        docs = {doc.path: doc for doc in self.library.refresh()}
        for name in texts:
            self.assertEqual(docs[base + '/' + name].search_weight, 1.0, name)
        self.assertEqual(self.library.search('独立机制说明')['matched'], 1)
        self.assertEqual(self.library.search('怎样验证约束')['matched'], 1)

    def test_source_gateway_weight_refreshes_after_author_adds_another_article(self):
        self.write('知识库/演示/原文.md', '# 上游\n')
        self.write('知识库/演示/机制.md', '# 机制\n')
        path = self.write('知识库/演示/入口.md', '# 导读\n\n本页只补出处和阅读入口。\n\n[阅读完整上游原文](原文.md)\n')
        self.assertEqual(self.library.document('知识库/演示/入口.md').search_weight, 0.1)
        path.write_text(path.read_text(encoding='utf-8') + '\n[如何判断机制](机制.md)\n', encoding='utf-8')
        self.assertEqual(self.library.document('知识库/演示/入口.md').search_weight, 1.0)

    def test_frontmatter_chinese_title_keeps_upstream_body_searchable(self):
        title = '通过配置内置控制器实施 Pod 安全标准'
        entry = self.write('知识库/演示/标准.md', '# ' + title + '\n\n本页只补出处和阅读入口。\n\n[阅读完整上游原文](原文/task.md)\n')
        body = self.write('知识库/演示/原文/task.md', '---\ntitle: ' + title + '\ncontent_type: task\n---\n\n控制器可以设置集群范围默认值和豁免选项。\n')
        result = self.library.search('Pod 安全标准', limit=1)
        self.assertEqual(result['results'][0]['doc_id'], body.relative_to(self.root).as_posix())
        self.assertEqual(result['results'][0]['title'], title)
        self.assertIn('集群范围默认值和豁免选项', result['results'][0]['text'])
        self.assertEqual(self.library.document(entry.relative_to(self.root).as_posix()).search_weight, 0.1)

    def test_pagination_reports_full_match_count(self):
        for number in range(7):
            self.write(f'知识库/演示/资料{number}.md', f'# 资料{number}\n\n分页样本。\n')
        first = self.library.search('分页样本', limit=3)
        second = self.library.search('分页样本', limit=3, offset=3)
        last = self.library.search('分页样本', limit=3, offset=6)
        self.assertEqual([page['matched'] for page in (first, second, last)], [7, 7, 7])
        self.assertEqual([len(page['results']) for page in (first, second, last)], [3, 3, 1])
        self.assertEqual(len({hit['id'] for page in (first, second, last) for hit in page['results']}), 7)

    def test_fences_are_complete_including_blank_lines_and_short_nested_marker(self):
        text = '# 围栏\n\n## 完整内容\n\n环境：文本样本。\n\n````text\n起始\n\n```\n' + '长内容\n' * 800 + '结束\n````\n\n下一段。\n'
        self.write('知识库/演示/围栏.md', text)
        hits = self.library.search('起始')['results']
        self.assertEqual(len(hits), 1)
        self.assertIn('结束\n````', hits[0]['text'])
        self.assertIn('\n\n```\n', hits[0]['text'])
        output = io.StringIO()
        with redirect_stdout(output):
            kb.print_search({'results': hits, 'matched': 1}, budget=200)
        self.assertNotIn('````', output.getvalue())
        self.assertIn('show', output.getvalue())

    def test_native_code_and_shell_can_be_read_as_text(self):
        code = '# 合成测试，不运行\nvalue = "原生源码"\n'
        relative = '知识库/编程与系统工程/Python/中文示例.py'
        self.write(relative, code)
        self.write('知识库/编程与系统工程/Shell/示例.sh', '#!/bin/sh\n# 不执行\nprintf fixture\n')
        self.assertEqual(self.library.search('原生源码', kind='code')['matched'], 1)
        self.assertEqual(self.library.search('printf', kind='shell')['matched'], 1)
        self.assertEqual(self.library.document(relative).text, code)
        status, output = self.cli('show', relative, '--start', '2', '--lines', '1')
        self.assertEqual(status, 0)
        self.assertIn('2: value = "原生源码"', output)

    def test_html_book_and_gitignored_local_reading_are_searchable_without_sidecars(self):
        relative = '知识库/参考资料/引用原文甲/本地阅读/本地书籍.html'
        self.write('.gitignore', '**/本地阅读/\n')
        html = '<!doctype html><html><head><meta charset="utf-8"><script>不应进入检索</script></head><body><nav>站点导航噪声</nav><h1>本地书籍</h1><h2>读取文本</h2><p>这是本地全文样本。</p><pre><code class="language-python">value = "只是文本"\n</code></pre></body></html>'
        self.write(relative, html)
        before = set(self.root.rglob('*'))
        result = self.library.search('本地全文样本')
        self.assertEqual(result['matched'], 1)
        self.assertEqual(result['results'][0]['doc_id'], relative)
        self.assertEqual(result['results'][0]['references'][0]['line_basis'], 'html-readable-text')
        self.assertEqual(self.library.search('不应进入检索')['matched'], 0)
        self.assertEqual(self.library.search('站点导航噪声')['matched'], 0)
        self.assertEqual(self.library.stats()['local_documents'], 1)
        status, output = self.cli('show', relative)
        self.assertEqual(status, 0)
        self.assertIn('HTML 可读文本', output)
        self.assertIn('这是本地全文样本', output)
        self.assertEqual((self.root / relative).read_text(encoding='utf-8'), html)
        self.assertEqual(set(self.root.rglob('*')), before)

    def test_navigation_uses_readable_chinese_links_and_preserves_manual_text(self):
        self.write('知识库/方向/子方向/中文 空格.md', '# 内容\n')
        self.write('知识库/方向/README.md', '# 方向\n\n手写目录说明。\n')
        self.assertGreater(kb.generate_navigation(self.root), 0)
        readme = (self.root / '知识库/方向/子方向/README.md').read_text(encoding='utf-8')
        self.assertIn('(中文%20空格.md)', readme)
        self.assertNotIn('%E', readme)
        self.assertIn('手写目录说明。', (self.root / '知识库/方向/README.md').read_text(encoding='utf-8'))
        self.assertEqual(kb.generate_navigation(self.root), 0)
        self.assertEqual(kb.validate_layout(self.root), [])

    def test_checksum_and_legal_records_are_not_search_documents_but_can_be_opened(self):
        excluded = ('SHA256SUMS.txt', 'SHA256SUMS-original.txt', '校验清单.sha256',
                    'LICENSE', 'LICENSE.txt', 'NOTICE-third-party.txt', '许可原文.txt')
        for name in excluded:
            self.write('知识库/归档/' + name, 'Falco checksum-license-fixture\n')
        self.write('知识库/归档/正文.md', '# 运行时检测\n\nFalco detects runtime events.\n')
        result = self.library.search('Falco')
        self.assertEqual(result['matched'], 1)
        self.assertEqual(result['results'][0]['doc_id'], '知识库/归档/正文.md')
        self.assertEqual(self.library.stats()['documents'], 1)
        self.assertEqual([doc.path for doc in self.library.refresh()], ['知识库/归档/正文.md'])
        for name in excluded:
            relative = '知识库/归档/' + name
            self.assertIn('checksum-license-fixture', self.library.document(relative).text)

    def test_original_readme_search_and_source_cache_leave_authored_guide_out(self):
        base = '知识库/基础教程/安全指南'
        relative = base + '/原件/README.md'
        self.write(relative, '# 上游安全指南\n\nHardenedKernel unique-original-fixture.\n')
        source = self.write(base + '/章节对照.md', '# 来源\n\n| 本地章节 | 上游来源 |\n| --- | --- |\n| [原文](原件/README.md) | [来源](https://example.invalid/README.md) |\n')
        guide = base + '/README.md'
        self.write(guide, '# 自写导读\n\nunique-guide-fixture\n')
        before = {path: path.read_bytes() for path in self.root.rglob('*') if path.is_file()}
        identify = kb.upstream_materials
        with patch.object(kb, 'upstream_materials', wraps=identify) as identify_call:
            self.assertEqual(self.library.search('HardenedKernel')['matched'], 1)
            self.assertEqual(self.library.search('unique-guide-fixture')['matched'], 0)
            self.assertIn(relative, [doc.path for doc in self.library.refresh()])
            self.assertNotIn(guide, [doc.path for doc in self.library.refresh()])
            self.assertEqual(identify_call.call_count, 1)
            self.assertIn('unique-guide-fixture', self.library.document(guide).text)
            self.assertEqual(identify_call.call_count, 1)
            source.write_text('# 来源已移除逐篇记录\n', encoding='utf-8')
            self.assertEqual(self.library.search('HardenedKernel')['matched'], 0)
            self.assertEqual(identify_call.call_count, 2)
        # 唯一变化来自测试自己修改的来源文件；检索与直接打开不写资料。
        for path, data in before.items():
            if path != source:
                self.assertEqual(path.read_bytes(), data)

    def test_navigation_batches_git_rules_without_hiding_local_reading(self):
        self.init_git()
        course = '知识库/基础教程/Linux/课程'
        self.write(course + '/.gitignore', '01-火焰图.md\n本地图件/\n仅本地/\n*.svg\n!许可已确认.svg\n')
        self.write(course + '/公开课.md', '# 公开课\n\n公开样本。\n')
        local = self.write(course + '/01-火焰图.md', '# 火焰图原文\n\n本地专有样本。\n')
        self.write(course + '/本地图件/原图.svg', '<svg/>')
        self.write(course + '/仅本地/原文.md', '# 仅本地\n')
        self.write(course + '/限制.svg', '<svg/>')
        self.write(course + '/许可已确认.svg', '<svg/>')
        original_readme = self.write(course + '/仅本地/README.md', '# 原文导读\n\n保留原样。\n')
        previous_readme = original_readme.read_bytes()
        # 验证沿用 Git 对已跟踪文件的判断，不把新加的忽略规则当作移除跟踪。
        tracked = self.write(course + '/已跟踪.svg', '<svg/>')
        subprocess.run(['git', 'add', '-f', '--', tracked.relative_to(self.root).as_posix()],
                       cwd=self.root, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        run = subprocess.run
        with patch.object(kb.subprocess, 'run', wraps=run) as command:
            kb.generate_navigation(self.root)
        self.assertEqual(command.call_count, 1)
        self.assertEqual(command.call_args.args[0], ['git', 'check-ignore', '-z', '--stdin'])
        self.assertIn(local.relative_to(self.root).as_posix().encode('utf-8') + b'\0',
                      command.call_args.kwargs['input'])
        readme = (self.root / course / 'README.md').read_text(encoding='utf-8')
        self.assertIn('公开课.md', readme)
        self.assertIn('许可已确认.svg', readme)
        self.assertIn('已跟踪.svg', readme)
        for excluded in ('01-火焰图.md', '本地图件', '仅本地', '限制.svg'):
            self.assertNotIn(excluded, readme)
        self.assertFalse((self.root / course / '本地图件/README.md').exists())
        self.assertEqual(original_readme.read_bytes(), previous_readme)
        self.assertEqual(self.library.search('本地专有样本')['matched'], 1)
        self.assertIn(local.relative_to(self.root).as_posix(), [doc.path for doc in self.library.refresh()])
        self.assertEqual(kb.generate_navigation(self.root), 0)
        self.assertEqual(kb.validate_layout(self.root), [])

    def test_navigation_clears_old_machine_links_when_folder_becomes_local_only(self):
        self.init_git()
        self.write('知识库/公开/资料.md', '# 公开资料\n')
        local_folder = self.root / '知识库/课程/原文'
        self.write('知识库/课程/原文/本地原文.md', '# 原文\n')
        self.write('知识库/课程/原文/README.md', '# 手写导读\n\n继续保留这段。\n')
        kb.generate_navigation(self.root)
        self.assertIn('课程/', (self.root / '知识库/README.md').read_text(encoding='utf-8'))
        self.write('知识库/课程/.gitignore', '本地原文.md\n')
        kb.generate_navigation(self.root)
        self.assertNotIn('课程/', (self.root / '知识库/README.md').read_text(encoding='utf-8'))
        remaining = (local_folder / 'README.md').read_text(encoding='utf-8')
        self.assertIn('继续保留这段。', remaining)
        self.assertNotIn(kb.NAV_START, remaining)
        self.assertNotIn('本地原文.md', remaining)

    def test_navigation_does_not_link_to_ignored_generated_readme(self):
        self.init_git()
        self.write('知识库/课程/资料.md', '# 正常资料\n')
        self.write('知识库/课程/.gitignore', 'README.md\n')
        kb.generate_navigation(self.root)
        root_readme = (self.root / '知识库/README.md').read_text(encoding='utf-8')
        self.assertIn('(课程/)', root_readme)
        self.assertNotIn('(课程/README.md)', root_readme)
        self.assertFalse((self.root / '知识库/课程/README.md').exists())
        self.assertEqual(kb.validate_layout(self.root), [])

    def test_navigation_falls_back_to_files_when_git_unavailable(self):
        (self.root / '.git').mkdir()
        self.write('.gitignore', '*.md\n')
        self.write('知识库/课程/资料.md', '# 普通文件\n')
        with patch.object(kb.subprocess, 'run', side_effect=FileNotFoundError('git unavailable')) as command:
            self.assertGreater(kb.generate_navigation(self.root), 0)
        self.assertEqual(command.call_count, 1)
        self.assertIn('(资料.md)', (self.root / '知识库/课程/README.md').read_text(encoding='utf-8'))

    def test_navigation_keeps_topic_sha_and_never_creates_readmes_in_original_directories(self):
        snapshots, original_folders = {}, []
        for group, wrapper, has_readme in (('Web安全/输入边界', 'source', False),
                ('Linux', '上游原文', True), ('数字取证/主机/Windows', '原文', True),
                ('检测响应', '早期原目录', True)):
            library = f'知识库/{group}/测试库-{wrapper}'
            original = self.root / library / wrapper
            original_folders.append(original)
            chapter = self.write(library + f'/{wrapper}/deep/章节.md', '# 上游章节\n\n[未收跨页](missing.md)\n')
            raw_files = [chapter]
            if has_readme:
                # 原文即使本来就含同名注释标记，也不能被生成器当成自己的块重写。
                raw_files.append(self.write(library + f'/{wrapper}/README.md',
                    '# 上游 README\r\n\r\n' + kb.NAV_START + '\r\n原来内容\r\n' + kb.NAV_END + '\r\n'))
            checksum = self.write(library + '/SHA256SUMS.txt', ''.join(
                hashlib.sha256(path.read_bytes()).hexdigest() + '  ' + path.relative_to(self.root / library).as_posix() + '\n'
                for path in raw_files))
            self.write(library + '/文件清单.md', '# 文件清单\n\n[原文目录](' + wrapper + '/)\n')
            self.write(library + '/README.md', '# 本库导读\n\n保留中文导读。\n')
            for path in [*raw_files, checksum]:
                snapshots[path] = hashlib.sha256(path.read_bytes()).hexdigest()
        raw_paths = {folder: set(folder.rglob('*')) for folder in original_folders}
        self.assertGreater(kb.generate_navigation(self.root), 0)
        for path, digest in snapshots.items():
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), digest, str(path))
        for folder in original_folders:
            self.assertEqual(set(folder.rglob('*')), raw_paths[folder])
            readme = (folder.parent / 'README.md').read_text(encoding='utf-8')
            self.assertIn('保留中文导读。', readme)
            self.assertIn('(文件清单.md)', readme)
            destination = folder.name + ('/README.md' if (folder / 'README.md').exists() else '/')
            self.assertIn('(' + destination + ')', readme)
        self.assertEqual(kb.generate_navigation(self.root), 0)
        self.assertEqual(kb.validate_layout(self.root), [])

    def test_course_original_readme_and_local_reading_are_untouched_but_authored_topics_generate(self):
        course = '知识库/基础教程/安全课程'
        self.write(course + '/章节对照.md', '# 原文对照\n\n| 本地章节 | 上游固定版本 |\n| --- | --- |\n| [原件](深层/README.md) | [上游](https://example.invalid/readme.md) |\n')
        original = self.write(course + '/深层/README.md', '# 上游原件\n\n[跨页](missing.md)\n')
        local = self.write(course + '/本地阅读/README.md', '# 本地原件\n\n保留原样。\n')
        self.write(course + '/本地阅读/其他章节.md', '# 本地章节\n')
        self.write(course + '/README.md', '# 自写课程导读\n')
        authored = self.write('知识库/Web安全/对象权限/README.md', '# 自写安全入口\n\n原有导读。\n')
        self.write('知识库/Web安全/对象权限/检查对象权限.md', '# 对象权限\n')
        original_bytes, local_bytes = original.read_bytes(), local.read_bytes()
        kb.generate_navigation(self.root)
        self.assertEqual(original.read_bytes(), original_bytes)
        self.assertEqual(local.read_bytes(), local_bytes)
        self.assertEqual(len(list(local.parent.iterdir())), 2)
        self.assertIn(kb.NAV_START, authored.read_text(encoding='utf-8'))
        self.assertIn('原有导读。', authored.read_text(encoding='utf-8'))
        course_readme = (self.root / course / 'README.md').read_text(encoding='utf-8')
        self.assertIn('(深层/README.md)', course_readme)
        self.assertNotIn('本地阅读', course_readme)
        self.assertEqual(kb.validate_layout(self.root), [])

    def test_original_link_exception_keeps_authored_conversion_metadata_size_and_encoding_checks(self):
        self.init_git()
        library = '知识库/Web安全/测试库'
        original = self.write(library + '/source/原文.md', '# 原文\n\n[上游跨页](未收上游页.md)\n')
        self.write(library + '/SHA256SUMS.txt', hashlib.sha256(original.read_bytes()).hexdigest() + '  source/原文.md\n')
        invalid = self.write(library + '/source/坏编码.md', '# 待覆盖\n')
        invalid.write_bytes(b'not-utf8-\xff')
        self.write(library + '/source/信息.json', '{}')
        large = self.write(library + '/source/过大.txt', '')
        with large.open('wb') as stream:
            stream.truncate(kb.MAX_FILE_SIZE + 1)
        self.write(library + '/.gitignore', '本地补充.md\n')
        self.write(library + '/本地补充.md', '# 本地补充\n')
        self.write(library + '/README.md', '# 自写导读\n\n[自写缺失](自写缺失.md)\n\n[本地补充](本地补充.md)\n')
        course = '知识库/基础教程/原文与转换'
        self.write(course + '/来源说明.md', '# 来源说明\n\n[说明缺失](说明缺失.md)\n\n| 本地文件 | 类型 | 上游来源 |\n| --- | --- | --- |\n| [原件](README.md) | 原文 | [来源](https://example.invalid/raw.md) |\n| [转换稿](阅读转换.md) | 可读转换稿 | [来源](https://example.invalid/raw.md) |\n')
        self.write(course + '/README.md', '# 原件\n\n[原文跨页](原文未收.md)\n')
        conversion = self.write(course + '/阅读转换.md', '# 本库转换稿\n\n[转换缺失](转换缺失.md)\n')
        self.write(course + '/SHA256SUMS.txt', hashlib.sha256(conversion.read_bytes()).hexdigest() + '  阅读转换.md\n')
        errors = kb.validate_layout(self.root)
        for expected in ('坏编码.md：Markdown 不是 UTF-8', '信息.json：正式资料不再使用',
                '过大.txt：超过单文件 5 MB', '自写缺失.md', '公开导航引用了 Git 忽略',
                '说明缺失.md', '转换缺失.md'):
            self.assertTrue(any(expected in error for error in errors), (expected, errors))
        self.assertFalse(any('未收上游页.md' in error or '原文未收.md' in error for error in errors))
        status, output = self.cli('validate-layout')
        self.assertEqual(status, 1)
        self.assertIn('上游原件的内部跨页链接不计入错误', output)

    def test_unproven_source_and_unlisted_authored_siblings_are_checked(self):
        base = '知识库/云与容器/课程'
        self.write(base + '/source/README.md', '# 自写入口\n\n[缺页](source-missing.md)\n')
        self.write(base + '/source/深层/说明.md', '# 自写正文\n\n[缺页](authored-missing.md)\n')
        self.write(base + '/来源说明.md', '# 来源\n\n上游：https://example.invalid/\n\n[原文目录](source/)\n')
        # 另一个目录中只有一篇列为上游，不能把未列出的自写邻居也免检。
        original = self.write(base + '/混合目录/章节.md', '# 原文\n\n[未收](upstream-missing.md)\n')
        self.write(base + '/混合目录/自写.md', '# 自写\n\n[缺页](sibling-missing.md)\n')
        self.write(base + '/SHA256SUMS.txt', hashlib.sha256(original.read_bytes()).hexdigest() + '  混合目录/章节.md\n')
        errors = kb.validate_layout(self.root)
        for name in ('source-missing.md', 'authored-missing.md', 'sibling-missing.md'):
            self.assertTrue(any(name in error for error in errors), errors)
        self.assertFalse(any('upstream-missing.md' in error for error in errors))
        kb.generate_navigation(self.root)
        self.assertIn(kb.NAV_START, (self.root / base / 'source/README.md').read_text(encoding='utf-8'))
        self.assertTrue((self.root / base / 'source/深层/README.md').exists())
        self.assertTrue((self.root / base / '混合目录/README.md').exists())

    def test_shared_sources_protect_split_topic_originals_without_old_roots(self):
        source_folder = '知识库/参考资料/来源说明/共用课程'
        listed = '知识库/二进制/可执行文件/原文/deep/README.md'
        self.write(listed, '# 上游格式说明\n\nSharedOriginalFixture\n\n[未收](missing.md)\n')
        unlisted = self.write('知识库/二进制/可执行文件/原文/deep/附录/README.md', '# 上游附录\n\nUnlistedOriginalFixture\n')
        mapped = '知识库/编程调试/工具课/教程.md'
        self.write(mapped, '# 工具课\n\n[未收](missing.md)\n')
        self.write(source_folder + '/章节对照.md', '# 章节\n\n| 本地章节 | 上游来源 |\n| --- | --- |\n| [原件](../../../二进制/可执行文件/原文/deep/README.md) | [来源](https://example.invalid/readme.md) |\n')
        self.write(source_folder + '/来源与校验清单.tsv', '类型\t上游路径\t本地路径\n正文\ttools.md\t../../../编程调试/工具课/教程.md\n')
        snapshot = {path: path.read_bytes() for path in (self.root / '知识库/二进制/可执行文件/原文').rglob('*') if path.is_file()}
        self.assertEqual(kb.validate_layout(self.root), [])
        self.assertEqual(self.library.search('SharedOriginalFixture')['matched'], 1)
        self.assertEqual(self.library.search('UnlistedOriginalFixture')['matched'], 1)
        kb.generate_navigation(self.root)
        for path, data in snapshot.items():
            self.assertEqual(path.read_bytes(), data)
        self.assertEqual(set(snapshot), {path for path in unlisted.parents[2].rglob('*') if path.is_file()})
        files = {path.relative_to(self.root).as_posix() for path in kb.visible_files(self.root / '知识库')}
        sources = {name: (self.root / name).read_text(encoding='utf-8') for name in files if kb_repo_check.provenance_record(Path(name).name)}
        originals, folders = kb_repo_check.upstream_materials(files, sources, root=self.root)
        self.assertIn(listed, originals)
        self.assertIn(mapped, originals)
        self.assertFalse(kb_repo_check.is_project_navigation(unlisted.relative_to(self.root).as_posix(), originals, folders))

    def test_moved_ctfwiki_and_historical_tsv_keep_cross_topic_sources_checked(self):
        history = '知识库/参考资料/来源说明/历史资料收录'
        wiki = '知识库/参考资料/来源说明/CTF-Wiki'
        raw_names = ('知识库/二进制/可执行文件/CTF-Wiki/教程.md',
                     '知识库/Web安全/浏览器/CTF-Wiki/README.md',
                     '知识库/编程调试/调试器/CTF-All-In-One/README.md')
        raw = [self.write(name, '# 上游章节\n\n[上游未收](upstream-missing.md)\n') for name in raw_names]
        # 章节旁的自写内容不在来源记录中，不能因共享学科目录被一并豁免。
        authored = self.write('知识库/二进制/可执行文件/CTF-Wiki/自写说明.md',
                              '# 自写说明\n\n[自写缺页](authored-missing.md)\n')
        mapping = self.write(wiki + '/章节对照.md', '# 章节对照\n\n[对照缺页](mapping-missing.md)\n\n| 本地章节 | 上游固定版本 |\n| --- | --- |\n| [教程](../../../二进制/可执行文件/CTF-Wiki/教程.md) | [原文](https://example.invalid/binary.md) |\n| [浏览器](../../../Web安全/浏览器/CTF-Wiki/README.md) | [原文](https://example.invalid/browser.md) |\n')
        source = self.write(wiki + '/来源说明.md', '# 来源说明\n\n[章节](章节对照.md)\n\n[来源缺页](source-missing.md)\n')
        tsv = self.write(history + '/来源与校验清单.tsv', '类型\t仓库\t上游路径\t本地路径\n正文\tfixture/ctf\tdebug/README.md\t../../../编程调试/调试器/CTF-All-In-One/README.md\n')
        history_note = self.write(history + '/来源说明.md', '# 历史资料收录\n\n[缺页](history-missing.md)\n')
        snapshots = {path: path.read_bytes() for path in raw}
        files = list(kb.visible_files(self.root / '知识库'))
        originals, folders = kb.upstream_materials(self.root, files)
        self.assertEqual(originals, set(raw))
        self.assertEqual(folders, set())
        self.assertTrue(all(path not in originals for path in (mapping, source, tsv, history_note, authored)))
        errors = kb.validate_layout(self.root)
        self.assertEqual(len(errors), 4, errors)
        for missing in ('authored-missing.md', 'mapping-missing.md', 'source-missing.md', 'history-missing.md'):
            self.assertTrue(any(missing in error for error in errors), errors)
        relatives = [path.relative_to(self.root).as_posix() for path in files]
        with patch.object(kb_repo_check, 'ROOT', self.root), patch.object(kb_repo_check, 'tracked_paths', return_value=relatives):
            result = kb_repo_check.check()
        self.assertEqual({problem['path'] for problem in result['problems']},
                         {path.relative_to(self.root).as_posix() for path in (mapping, source, history_note, authored)})
        kb.generate_navigation(self.root)
        for path, data in snapshots.items():
            self.assertEqual(path.read_bytes(), data)

    def test_pre_move_checksums_remain_readable_but_do_not_define_current_originals(self):
        base = '知识库/Linux/主机审计/课程'
        raw = self.write(base + '/上游原文/README.md', '# 上游原文\n\nCurrentOriginalFixture\n\n[未收](upstream-missing.md)\n')
        guide = self.write(base + '/source/README.md', '# 自写入口\n\n[缺页](guide-missing.md)\n')
        self.write(base + '/source/自写章节.md', '# 自写章节\n')
        current = self.write(base + '/校验清单.sha256', hashlib.sha256(raw.read_bytes()).hexdigest() + '  上游原文/README.md\n')
        historical = self.write(base + '/迁移前-校验清单.sha256', 'a' * 64 + '  source/README.md\n' + 'b' * 64 + '  迁移前旧路径/旧章节.md\n')
        historical_bytes = historical.read_bytes()
        self.assertFalse(kb_repo_check.provenance_record(historical.name))
        self.assertTrue(kb.reference_record(historical))
        originals, folders = kb.upstream_materials(self.root, list(kb.visible_files(self.root / '知识库')))
        self.assertEqual(originals, {raw})
        self.assertEqual(folders, {raw.parent})
        self.assertNotIn(guide, originals)
        self.assertEqual(self.library.search('CurrentOriginalFixture')['matched'], 1)
        self.assertEqual(self.library.search('迁移前旧路径')['matched'], 0)
        self.assertIn('迁移前旧路径', self.library.document(historical.relative_to(self.root).as_posix()).text)
        errors = kb.validate_layout(self.root)
        self.assertEqual(len(errors), 1, errors)
        self.assertIn('guide-missing.md', errors[0])
        kb.generate_navigation(self.root)
        self.assertEqual(historical.read_bytes(), historical_bytes)
        self.assertIn(kb.NAV_START, guide.read_text(encoding='utf-8'))
        current.unlink()
        self.assertEqual(self.library.search('CurrentOriginalFixture')['matched'], 0)

    def test_original_checksum_manifest_cross_topics_keeps_reading_drafts_checked(self):
        base = '知识库/检测响应/网络检测/Zeek'
        raw = self.write(base + '/上游原文/README.md', '# 上游说明\n\nZeekOriginalManifestFixture\n\n[上游缺页](upstream-missing.md)\n')
        deep = self.write(base + '/上游原文/脚本说明/章节.md', '# 原文章节\n')
        drafts = [self.write(base + '/' + name, '# 本库阅读转换\n\n[自写缺页](draft-missing.md)\n')
                  for name in ('阅读稿.md', '转换稿.md', '阅读/README.md', '可读转换/章节.md', '上游原文/阅读稿.md')]
        # 把共用清单放在另一主题；只以精确文件名和逐项路径建立来源证据。
        manifest_base = '知识库/参考资料/来源说明/Zeek'
        checksum = self.write(manifest_base + '/原文校验.sha256', ''.join(
            hashlib.sha256(path.read_bytes()).hexdigest() + '  ../../../检测响应/网络检测/Zeek/' + path.relative_to(self.root / base).as_posix() + '\n'
            for path in (raw, deep, *drafts)))
        guide = self.write(base + '/自写目录/README.md', '# 自写导读\n\n[自写缺页](guide-missing.md)\n')
        self.write(base + '/自写目录/章节.md', '# 自写章节\n')
        historical = self.write(base + '/迁移前-原文校验.sha256', 'a' * 64 + '  自写目录/README.md\n')
        arbitrary = self.write(base + '/任意摘要.sha256', 'b' * 64 + '  自写目录/README.md\n')
        files = list(kb.visible_files(self.root / '知识库'))
        originals, folders = kb.upstream_materials(self.root, files)
        self.assertEqual(originals, {raw, deep})
        self.assertEqual(folders, set())  # 同目录的阅读稿必须阻止整棵原文目录免检。
        self.assertTrue(kb_repo_check.checksum_record(checksum.name))
        for path in (historical, arbitrary):
            self.assertFalse(kb_repo_check.provenance_record(path.name))
            self.assertTrue(kb.reference_record(path))
        self.assertEqual(self.library.search('ZeekOriginalManifestFixture')['matched'], 1)
        self.assertNotIn(checksum.relative_to(self.root).as_posix(), [doc.path for doc in self.library.refresh()])
        self.assertIn('上游原文/README.md', self.library.document(checksum.relative_to(self.root).as_posix()).text)
        errors = kb.validate_layout(self.root)
        self.assertEqual(len(errors), len(drafts) + 1, errors)
        relatives = [path.relative_to(self.root).as_posix() for path in files]
        with patch.object(kb_repo_check, 'ROOT', self.root), patch.object(kb_repo_check, 'tracked_paths', return_value=relatives):
            result = kb_repo_check.check()
        self.assertEqual({problem['path'] for problem in result['problems']},
                         {path.relative_to(self.root).as_posix() for path in (*drafts, guide)})
        snapshot = {path: path.read_bytes() for path in (raw, deep, checksum, historical, arbitrary)}
        kb.generate_navigation(self.root)
        for path, data in snapshot.items():
            self.assertEqual(path.read_bytes(), data)
        self.assertIn(kb.NAV_START, guide.read_text(encoding='utf-8'))

    def test_original_checksum_manifest_protects_clean_raw_subtree_and_refreshes(self):
        base = '知识库/检测响应/Zeek'
        raw = self.write(base + '/上游原文/README.md', '# 上游\n\nZeekRawReadmeFixture\n')
        self.write(base + '/上游原文/深层/原文.md', '# 原文章节\n\n[未收](missing.md)\n')
        checksum = self.write(base + '/原文校验.sha256', '')
        self.assertEqual(self.library.search('ZeekRawReadmeFixture')['matched'], 0)
        checksum.write_text(hashlib.sha256(raw.read_bytes()).hexdigest() + '  上游原文/README.md\n', encoding='utf-8')
        self.assertEqual(self.library.search('ZeekRawReadmeFixture')['matched'], 1)
        snapshot = {path: path.read_bytes() for path in raw.parent.rglob('*') if path.is_file()}
        self.assertEqual(kb.validate_layout(self.root), [])
        kb.generate_navigation(self.root)
        self.assertEqual(set(snapshot), {path for path in raw.parent.rglob('*') if path.is_file()})
        for path, data in snapshot.items():
            self.assertEqual(path.read_bytes(), data)
        checksum.unlink()
        self.assertEqual(self.library.search('ZeekRawReadmeFixture')['matched'], 0)

    def test_full_delivery_checksum_keeps_root_authored_docs_checked_and_raw_readmes_protected(self):
        base = '知识库/数字取证/工程手册'
        authored = [self.write(base + '/' + name, '# 本库说明\n\n[缺页](authored-missing.md)\n')
                    for name in ('README.md', '原图说明.md', '校验说明.md', '阅读/章节.md', '转换稿/README.md')]
        raw = self.write(base + '/原文/README.md', '# 上游导读\n\n[未收](upstream-missing.md)\n')
        chapter = self.write(base + '/原文/深层/章节.md', '# 上游正文\n')
        checksum = self.write(base + '/SHA256SUMS', ''.join(
            hashlib.sha256(path.read_bytes()).hexdigest() + '  ' + path.relative_to(self.root / base).as_posix() + '\n'
            for path in (*authored, raw, chapter)))
        # 另一整仓源只有原件，没有阅读转换树，根层原件 README 仍可受保护。
        source_base = '知识库/安全开发/整仓源'
        source_readme = self.write(source_base + '/README.md', '# 上游根导读\n\n[未收](source-missing.md)\n')
        self.write(source_base + '/SHA256SUMS', hashlib.sha256(source_readme.read_bytes()).hexdigest() + '  README.md\n')
        files = list(kb.visible_files(self.root / '知识库'))
        originals, folders = kb.upstream_materials(self.root, files)
        self.assertEqual(originals, {raw, chapter, source_readme})
        self.assertIn(raw.parent, folders)
        errors = kb.validate_layout(self.root)
        self.assertEqual(len(errors), len(authored), errors)
        self.assertTrue(all('authored-missing.md' in error for error in errors))
        relatives = [path.relative_to(self.root).as_posix() for path in files]
        with patch.object(kb_repo_check, 'ROOT', self.root), patch.object(kb_repo_check, 'tracked_paths', return_value=relatives):
            result = kb_repo_check.check()
        self.assertEqual({problem['path'] for problem in result['problems']},
                         {path.relative_to(self.root).as_posix() for path in authored})
        snapshot = {path: path.read_bytes() for path in (raw, chapter, source_readme, checksum)}
        kb.generate_navigation(self.root)
        for path, data in snapshot.items():
            self.assertEqual(path.read_bytes(), data)
        self.assertFalse((raw.parent / '深层/README.md').exists())
        self.assertIn(kb.NAV_START, authored[0].read_text(encoding='utf-8'))

    def test_full_checksum_with_local_reading_wrapper_does_not_protect_public_root_notes(self):
        base = '知识库/数字取证/离线手册'
        guide = self.write(base + '/README.md', '# 本库导读\n\n[缺页](missing.md)\n')
        note = self.write(base + '/原图说明.md', '# 原图说明\n\n[缺页](missing.md)\n')
        raw = self.write(base + '/本地阅读/原文/README.md', '# 上游导读\n')
        reading = self.write(base + '/本地阅读/阅读/章节.md', '# 本库阅读稿\n')
        self.write(base + '/SHA256SUMS', ''.join(hashlib.sha256(path.read_bytes()).hexdigest() + '  ' + path.relative_to(self.root / base).as_posix() + '\n' for path in (guide, note, raw, reading)))
        files = list(kb.visible_files(self.root / '知识库'))
        originals, folders = kb.upstream_materials(self.root, files)
        self.assertIn(raw, originals)
        self.assertNotIn(guide, originals)
        self.assertNotIn(note, originals)
        self.assertNotIn(reading, originals)
        self.assertFalse(kb.read_only_material(guide, originals, folders))
        self.assertFalse(kb.read_only_material(note, originals, folders))

    def test_full_checksum_with_explicit_gateway_siblings_does_not_protect_authored_navigation(self):
        base = '知识库/云与容器/官方手册'
        root_readme = self.write(base + '/README.md', '# 本库入口\n\n[缺页](root-missing.md)\n')
        topic_readme = self.write(base + '/策略/README.md', '# 主题入口\n\n[缺页](topic-missing.md)\n')
        entry = self.write(base + '/策略/策略标准.md', '# 策略标准\n\n[阅读完整上游原文](上游原文/policy.md)\n\n正文是上游中文原文；本页只补出处和离线阅读入口。\n\n[自写缺页](entry-missing.md)\n')
        raw_readme = self.write(base + '/策略/上游原文/README.md', '# 上游导读\n\n[未收](raw-missing.md)\n')
        raw = self.write(base + '/策略/上游原文/policy.md', '# 上游机制\n\n[未收](raw-missing.md)\n')
        docs = [root_readme, topic_readme, entry, raw_readme, raw]
        self.write(base + '/SHA256SUMS', ''.join(hashlib.sha256(path.read_bytes()).hexdigest() + '  ' + path.relative_to(self.root / base).as_posix() + '\n' for path in docs))
        files = list(kb.visible_files(self.root / '知识库'))
        originals, folders = kb.upstream_materials(self.root, files)
        self.assertEqual(originals, {raw_readme, raw})
        self.assertIn(raw.parent, folders)
        errors = kb.validate_layout(self.root)
        self.assertEqual(len(errors), 3, errors)
        self.assertFalse(any('raw-missing.md' in error for error in errors))
        relatives = [path.relative_to(self.root).as_posix() for path in files]
        with patch.object(kb_repo_check, 'ROOT', self.root), patch.object(kb_repo_check, 'tracked_paths', return_value=relatives):
            result = kb_repo_check.check()
        self.assertEqual({problem['path'] for problem in result['problems']},
                         {path.relative_to(self.root).as_posix() for path in (root_readme, topic_readme, entry)})
        snapshot = {path: path.read_bytes() for path in (raw_readme, raw)}
        kb.generate_navigation(self.root)
        for path, data in snapshot.items():
            self.assertEqual(path.read_bytes(), data)
        self.assertIn(kb.NAV_START, root_readme.read_text(encoding='utf-8'))
        self.assertIn(kb.NAV_START, topic_readme.read_text(encoding='utf-8'))

    def test_mixed_checksum_protects_manifest_license_evidence_readmes(self):
        base = '知识库/云与容器/许可证据手册'
        guide = self.write(base + '/README.md', '# 本库导读\n\n[缺页](guide-missing.md)\n')
        entry = self.write(base + '/策略/入口.md', '# 策略入口\n\n本页只补出处和离线阅读入口。\n\n[阅读完整上游原文](上游原文/policy.md)\n')
        raw = self.write(base + '/策略/上游原文/policy.md', '# 上游正文\n\n[未收](raw-missing.md)\n')
        evidence = [self.write(base + '/' + folder + '/README.md', '# Upstream repository\n\n[中文说明](./content/zh-cn/README.md)\n')
                    for folder in ('许可与来源证据', '证据包装/许可原件')]
        self.write(base + '/SHA256SUMS', ''.join(
            hashlib.sha256(path.read_bytes()).hexdigest() + '  ' + path.relative_to(self.root / base).as_posix() + '\n'
            for path in (guide, entry, raw, *evidence)))
        files = list(kb.visible_files(self.root / '知识库'))
        originals, folders = kb.upstream_materials(self.root, files)
        self.assertEqual(originals, {raw, *evidence})
        for path in evidence:
            self.assertIn(path.parent, folders)
            self.assertTrue(kb.read_only_material(path, originals, folders))
        errors = kb.validate_layout(self.root)
        self.assertEqual(len(errors), 1, errors)
        self.assertIn('guide-missing.md', errors[0])
        relatives = [path.relative_to(self.root).as_posix() for path in files]
        with patch.object(kb_repo_check, 'ROOT', self.root), patch.object(kb_repo_check, 'tracked_paths', return_value=relatives):
            result = kb_repo_check.check()
        self.assertEqual({problem['path'] for problem in result['problems']},
                         {guide.relative_to(self.root).as_posix()})

    def test_license_evidence_names_need_records_and_keep_conversions_checked(self):
        base = '知识库/云与容器/许可证据边界'
        guide = self.write(base + '/README.md', '# 本库导读\n\n[缺页](missing.md)\n')
        entry = self.write(base + '/入口.md', '# 入口\n\n本页只补出处和离线阅读入口。\n\n[阅读完整上游原文](上游原文/policy.md)\n')
        raw = self.write(base + '/上游原文/policy.md', '# 上游正文\n')
        authored = [guide]
        listed = [guide, entry, raw]
        for folder in ('许可原件', '许可与来源证据'):
            # 即使同目录有已列入清单的原件，也不把未登记 README 一并免检。
            authored.append(self.write(base + '/' + folder + '/README.md', '# 本库说明\n\n[缺页](missing.md)\n'))
            listed.append(self.write(base + '/' + folder + '/LICENSE', 'Upstream license text\n'))
            converted = self.write(base + '/' + folder + '/阅读/说明.md', '# 本库阅读稿\n\n[缺页](missing.md)\n')
            authored.append(converted)
            listed.append(converted)
            # 完全无来源记录时，精确目录名也不能自己确立原件身份。
            authored.append(self.write(base + '/无清单/' + folder + '/README.md', '# 本库说明\n\n[缺页](missing.md)\n'))
        other = self.write(base + '/证据/README.md', '# 本库证据导航\n\n[缺页](missing.md)\n')
        authored.append(other)
        listed.append(other)
        self.write(base + '/SHA256SUMS', ''.join(
            hashlib.sha256(path.read_bytes()).hexdigest() + '  ' + path.relative_to(self.root / base).as_posix() + '\n'
            for path in listed))
        files = list(kb.visible_files(self.root / '知识库'))
        originals, folders = kb.upstream_materials(self.root, files)
        self.assertIn(raw, originals)
        for path in authored:
            self.assertFalse(kb.read_only_material(path, originals, folders), path)
        errors = kb.validate_layout(self.root)
        self.assertEqual(len(errors), len(authored), errors)
        relatives = [path.relative_to(self.root).as_posix() for path in files]
        with patch.object(kb_repo_check, 'ROOT', self.root), patch.object(kb_repo_check, 'tracked_paths', return_value=relatives):
            result = kb_repo_check.check()
        self.assertEqual({problem['path'] for problem in result['problems']},
                         {path.relative_to(self.root).as_posix() for path in authored})

    def test_hash_source_refresh_and_local_only_readme_search_boundaries(self):
        self.init_git()
        base = '知识库/Windows/主机审计/本地课程'
        self.write('.gitignore', '**/本地课程/source/\n')
        raw = self.write(base + '/source/README.md', '# 上游审计\n\nLocalAuditOriginalFixture\n')
        self.write(base + '/source/LICENSE.txt', 'LocalAuditLegalFixture\n')
        self.write(base + '/README.md', '# 自写入口\n\nLocalAuditGuideFixture\n')
        checksum = self.write(base + '/SHA256SUMS-original.txt', '# 先不登记原文\n')
        self.assertEqual(self.library.search('LocalAuditOriginalFixture')['matched'], 0)
        checksum.write_text(hashlib.sha256(raw.read_bytes()).hexdigest() + '  source/README.md\n', encoding='utf-8')
        self.assertEqual(self.library.search('LocalAuditOriginalFixture')['matched'], 1)
        for term in ('LocalAuditLegalFixture', 'LocalAuditGuideFixture'):
            self.assertEqual(self.library.search(term)['matched'], 0)
        self.assertIn('LocalAuditLegalFixture', self.library.document(base + '/source/LICENSE.txt').text)
        before = raw.read_bytes()
        kb.generate_navigation(self.root)
        self.assertEqual(raw.read_bytes(), before)
        self.assertNotIn('source/', (self.root / base / 'README.md').read_text(encoding='utf-8'))
        checksum.unlink()
        self.assertEqual(self.library.search('LocalAuditOriginalFixture')['matched'], 0)

    def test_authored_source_note_and_conversion_prevent_blanket_subtree_exemption(self):
        base = '知识库/Web安全/课程'
        raw = self.write(base + '/source/README.md', '# 原文\n\n[未收](original-missing.md)\n')
        converted = self.write(base + '/source/阅读转换.md', '# 转换\n\n[缺页](conversion-missing.md)\n')
        source = self.write(base + '/source/来源说明.md', '# 来源\n\n[缺页](source-missing.md)\n\n| 本地文件 | 类型 | 上游来源 |\n| --- | --- | --- |\n| [转换](阅读转换.md) | 可读转换稿 | [来源](https://example.invalid/raw.md) |\n')
        self.write(base + '/SHA256SUMS.txt', ''.join(hashlib.sha256(path.read_bytes()).hexdigest() + '  source/' + path.name + '\n' for path in (raw, converted, source)))
        originals, folders = kb.upstream_materials(self.root, list(kb.visible_files(self.root / '知识库')))
        self.assertIn(raw, originals)
        self.assertNotIn(converted, originals)
        self.assertNotIn(source, originals)
        self.assertNotIn(raw.parent, folders)
        errors = kb.validate_layout(self.root)
        self.assertEqual(len(errors), 2, errors)
        self.assertTrue(any('conversion-missing.md' in error for error in errors))
        self.assertTrue(any('source-missing.md' in error for error in errors))
        snapshot = raw.read_bytes()
        kb.generate_navigation(self.root)
        self.assertEqual(raw.read_bytes(), snapshot)

    def test_checksum_paths_are_literal_and_cannot_escape_repository(self):
        base = '知识库/Linux/课程'
        raw = self.write(base + '/source/100%#正文.md', '# 原文\n\n[未收](missing.md)\n')
        digest = hashlib.sha256(raw.read_bytes()).hexdigest()
        self.write(base + '/SHA256SUMS.txt', digest + '  source/100%#正文.md\n' + digest + '  ../../../../outside.md\n')
        originals, folders = kb.upstream_materials(self.root, list(kb.visible_files(self.root / '知识库')))
        self.assertIn(raw, originals)
        self.assertIn(raw.parent, folders)
        self.assertEqual(kb.validate_layout(self.root), [])

    def test_repo_check_protects_manifest_originals_but_checks_authored_sources_and_conversions(self):
        base = '知识库/检测响应/工程资料'
        original = self.write(base + '/source/deep/README.md', '# 原文\n\n[上游缺页](missing.md)\n')
        self.write(base + '/source/其他/AGENTS.md', '# 上游协作说明\n\n[上游缺页](missing.md)\n')
        authored = [base + '/README.md', base + '/source自写/source/README.md',
                    base + '/source自写/source/说明.md', base + '/阅读转换.md']
        for name in authored:
            self.write(name, '# 自写\n\n[必须检查](missing.md)\n')
        converted = self.root / authored[-1]
        self.write(base + '/SHA256SUMS.txt', ''.join(hashlib.sha256(path.read_bytes()).hexdigest() + '  ' + path.relative_to(self.root / base).as_posix() + '\n' for path in (original, converted)))
        source = base + '/来源说明.md'
        self.write(source, '# 来源\n\n[说明缺页](missing.md)\n\n| 本地文件 | 类型 | 上游来源 |\n| --- | --- | --- |\n| [转换](阅读转换.md) | 可读转换稿 | [来源](https://example.invalid/raw.md) |\n')
        files = [path.relative_to(self.root).as_posix() for path in kb.visible_files(self.root / '知识库')]
        with patch.object(kb_repo_check, 'ROOT', self.root), patch.object(kb_repo_check, 'tracked_paths', return_value=files):
            result = kb_repo_check.check()
        broken = {problem['path'] for problem in result['problems'] if '导航目标' in problem['error']}
        self.assertEqual(broken, {*authored, source})

    def test_repo_check_skips_complete_single_ellipsis_private_key_placeholders(self):
        relatives, snapshots = [], {}
        for label in ('PRIVATE KEY', 'RSA PRIVATE KEY', 'EC PRIVATE KEY', 'OPENSSH PRIVATE KEY'):
            begin, end = '-----BEGIN ' + label + '-----', '-----END ' + label + '-----'
            for separator in ('\n', '\r\n', r'\n', r'\r\n', ' \t\n '):
                text = '"clientKeyData": "' + begin + separator + '...' + separator + end + '"\n'
                with self.subTest(label=label, separator=repr(separator)):
                    self.assertFalse(kb_repo_check.has_credentials(text))
                relative = '知识库/检查样本/占位' + str(len(relatives)) + '.txt'
                path = self.write(relative, text)
                relatives.append(relative)
                snapshots[path] = path.read_bytes()
        with patch.object(kb_repo_check, 'ROOT', self.root), patch.object(kb_repo_check, 'tracked_paths', return_value=relatives):
            result = kb_repo_check.check()
        self.assertEqual(result['status'], 'passed', result)
        for path, data in snapshots.items():
            self.assertEqual(path.read_bytes(), data)

    def test_repo_check_alerts_on_incomplete_or_non_ellipsis_private_key_blocks(self):
        relatives = []
        for label in ('PRIVATE KEY', 'RSA PRIVATE KEY', 'EC PRIVATE KEY', 'OPENSSH PRIVATE KEY'):
            begin, end = '-----BEGIN ' + label + '-----', '-----END ' + label + '-----'
            cases = [begin, begin + '\n...', begin + r'\n...',
                     begin + '\n...\n' + '-----END OTHER PRIVATE KEY-----']
            for body in ('', ' \n\t', 'QUJDRA==', '...\nQUJDRA==', 'QUJDRA==\n...',
                         '...\n...', '......', '…', '... # example', r'\n...\t\n'):
                cases.append(begin + '\n' + body + '\n' + end)
            other_label = 'EC PRIVATE KEY' if label != 'EC PRIVATE KEY' else 'RSA PRIVATE KEY'
            cases.append(begin + r'\n...\n' + '-----END ' + other_label + '-----')
            for text in cases:
                with self.subTest(label=label, text=text):
                    self.assertTrue(kb_repo_check.has_credentials(text))
                relative = '知识库/检查样本/待核对' + str(len(relatives)) + '.txt'
                self.write(relative, text)
                relatives.append(relative)
        with patch.object(kb_repo_check, 'ROOT', self.root), patch.object(kb_repo_check, 'tracked_paths', return_value=relatives):
            result = kb_repo_check.check()
        self.assertEqual(result['status'], 'failed')
        self.assertEqual({problem['path'] for problem in result['problems']}, set(relatives))
        self.assertTrue(all(problem['error'] == '发现需人工核对的凭据形态' for problem in result['problems']))

    def test_private_key_placeholder_does_not_hide_other_keys_or_tokens(self):
        begin = '-----BEGIN ' + 'RSA PRIVATE KEY-----'
        end = '-----END ' + 'RSA PRIVATE KEY-----'
        placeholder = begin + r'\n...\n' + end
        tokens = ['gh' + variant + '_' + 'a' * 31 for variant in 'pousr']
        tokens.extend(['github_pat_' + 'a' * 61, 'AKIA' + 'A' * 16,
                       'sk.' + 'eyJ' + 'a' * 24 + '.' + 'b' * 24,
                       begin, begin + '\nQUJDRA==\n' + end])
        relatives = []
        for token in tokens:
            for text in (placeholder + '\n' + token, token + '\n' + placeholder):
                self.assertTrue(kb_repo_check.has_credentials(text))
                relative = '知识库/检查样本/同文凭据' + str(len(relatives)) + '.txt'
                self.write(relative, text)
                relatives.append(relative)
        with patch.object(kb_repo_check, 'ROOT', self.root), patch.object(kb_repo_check, 'tracked_paths', return_value=relatives):
            result = kb_repo_check.check()
        self.assertEqual({problem['path'] for problem in result['problems']}, set(relatives))

    def test_validate_skips_ignored_original_links_but_checks_public_navigation(self):
        self.init_git()
        self.write('知识库/课程/.gitignore', '本地原文.md\n本地图件/\n')
        self.write('知识库/课程/本地原文.md', '# 原文\n\n[上游未采集章节](../上游章节.md)\n')
        self.write('知识库/课程/本地图件/原图.svg', '<svg/>')
        self.write('知识库/课程/README.md', '# 阅读顺序\n\n[本地原文](本地原文.md)\n\n![原图](本地图件/原图.svg)\n\n[正式缺失](正式缺失.md)\n')
        self.write('知识库/课程/说明.md', '# 本机说明\n\n[本机原件](本地原文.md)\n')
        run = subprocess.run
        with patch.object(kb.subprocess, 'run', wraps=run) as command:
            errors = kb.validate_layout(self.root)
        self.assertEqual(command.call_count, 1)
        self.assertEqual(len(errors), 3, errors)
        self.assertEqual(sum('公开导航引用了 Git 忽略' in error for error in errors), 2)
        self.assertTrue(any('正式缺失.md' in error for error in errors))
        self.assertFalse(any('上游章节.md' in error for error in errors))
        self.assertFalse(any('说明.md' in error for error in errors))

    def test_validate_reports_metadata_missing_links_and_size(self):
        self.write('知识库/演示/目标.md', '# 目标\n')
        self.write('知识库/演示/示例.md', '# 示例\n\n[正常](目标.md#片段)\n\n[失效][ref]\n\n[ref]: 不存在.md\n\n```md\n[示例](不用存在.md)\n```\n')
        self.write('知识库/演示/信息.json', '{}')
        large = self.root / '知识库/演示/超大.md'
        with large.open('wb') as stream:
            stream.truncate(kb.MAX_FILE_SIZE + 1)
        errors = kb.validate_layout(self.root)
        self.assertEqual(len(errors), 3, errors)
        self.assertTrue(any('不存在.md' in error for error in errors))
        self.assertFalse(any('不用存在' in error for error in errors))
        self.assertTrue(any('元数据 JSON' in error for error in errors))
        self.assertTrue(any('5 MB' in error for error in errors))

    def test_import_plain_file_and_immediate_search_no_sidecars(self):
        source = self.write('输入/资料.md', '# 独立资料\n\n独立输入。\n\n出处：本地原创合成样本。\n')
        relative = kb.import_file(self.root, source, '演示/中文资料.md')
        self.assertEqual(relative, '知识库/演示/中文资料.md')
        self.assertEqual((self.root / relative).read_bytes(), source.read_bytes())
        self.assertEqual(self.library.search('独立输入')['matched'], 1)
        self.assertEqual(list((self.root / relative).parent.iterdir()), [self.root / relative])
        source.write_text('# 不同内容\n', encoding='utf-8')
        with self.assertRaises(FileExistsError):
            kb.import_file(self.root, source, '演示/中文资料.md')
        kb.import_file(self.root, source, '演示/中文资料.md', overwrite=True)
        self.assertEqual((self.root / relative).read_bytes(), source.read_bytes())

    def test_task_markdown_is_listed_and_read_without_task_registry(self):
        self.write('学习任务/入门/检查文本.md', '# 检查文本\n\n输入：普通文件。\n')
        status, output = self.cli('tasks', '普通文件')
        self.assertEqual(status, 0)
        self.assertIn('学习任务/入门/检查文本.md', output)
        status, output = self.cli('task', '入门/检查文本.md')
        self.assertEqual(status, 0)
        self.assertIn('输入：普通文件', output)

    def test_unauthorized_paths_and_import_escape_are_rejected(self):
        for relative in ('work/private.md', '../private.md', '知识库/../../private.md',
                         'C:/private.md', '知识库/.private.md', '/知识库/资料.md'):
            with self.subTest(relative=relative), self.assertRaises(PermissionError):
                kb.safe_file(self.root, relative)
        source = self.write('输入.md', '# 原始输入\n')
        with self.assertRaises(PermissionError):
            kb.import_file(self.root, source, '../越界.md')

    def test_symlink_to_private_file_is_rejected_and_not_searched(self):
        private = self.write('work/私有.md', '# 私有\n\n不应发布。\n')
        link = self.root / '知识库/链接.md'
        link.parent.mkdir()
        try:
            link.symlink_to(private)
        except OSError:
            self.skipTest('本机未授予创建符号链接权限')
        with self.assertRaises(PermissionError):
            kb.safe_file(self.root, '知识库/链接.md')
        self.assertEqual(self.library.search('不应发布')['matched'], 0)

    def test_alias_table_expands_query_from_plain_markdown_in_memory(self):
        self.write('知识库/参考资料/术语与别名/进攻术语.md', '# 进攻术语\n\n| 主名 | 别名 | 说明 |\n| --- | --- | --- |\n| 横向移动 | lateral movement、内网漫游 | 跨主机访问 |\n')
        self.write('知识库/演示/机制.md', '# 内网漫游说明\n\nlateral movement 在授权靶场中记录跳板来源。\n')
        before = set(self.root.rglob('*'))
        result = self.library.search('横向移动')
        self.assertEqual({hit['doc_id'] for hit in result['results']},
                         {'知识库/演示/机制.md', '知识库/参考资料/术语与别名/进攻术语.md'})
        self.assertEqual(result['results'][0]['doc_id'], '知识库/演示/机制.md')
        self.assertIn(['lateral movement', '内网漫游', '横向移动'], result['aliases'])
        self.assertEqual(self.library.search('lateral movement')['results'][0]['doc_id'], '知识库/演示/机制.md')
        self.assertEqual(self.library.search('横向移')['aliases'], [])
        self.assertEqual(set(self.root.rglob('*')), before)

    def test_alias_english_name_requires_word_boundary(self):
        self.write('知识库/参考资料/术语与别名/工具别名.md', '# 工具别名\n\n| 主名 | 别名 |\n| --- | --- |\n| cme | netexec |\n')
        self.write('知识库/演示/机制.md', '# 说明\n\nnetexec 是别名。\n')
        self.assertEqual(self.library.search('acme')['matched'], 0)
        self.assertIn('知识库/演示/机制.md',
                      {hit['doc_id'] for hit in self.library.search('cme')['results']})

    def test_command_cards_outrank_articles_and_upstream_copies_and_entry_pages_rank_second(self):
        self.write('知识库/演示安全/机制.md', '# 哈希传递\n\n哈希传递的机制说明。\n')
        self.write('知识库/演示安全/操作命令卡/哈希传递.md', '# 哈希传递（演示）\n\n命令示例。\n')
        self.write('知识库/演示安全/引用原文/哈希传递.md', '# 哈希传递\n\n上游原文。\n')
        result = self.library.search('哈希传递')
        self.assertEqual([hit['doc_id'] for hit in result['results']], [
            '知识库/演示安全/操作命令卡/哈希传递.md', '知识库/演示安全/机制.md',
            '知识库/演示安全/引用原文/哈希传递.md'])
        docs = {doc.path: doc for doc in self.library.refresh()}
        self.assertEqual(kb.document_priority(docs['知识库/演示安全/操作命令卡/哈希传递.md']), 1.2)
        self.assertEqual(kb.document_priority(docs['知识库/演示安全/引用原文/哈希传递.md']), 0.6)

    def test_command_card_search_shows_evidence_status_and_version(self):
        self.write('知识库/演示安全/命令卡/演示命令卡.md',
                   '# 演示命令卡\n- 适用系统与版本：Windows Server 2022（10.0.20348）\n- 前提：授权靶场\n'
                   '- 证据状态：靶场实测（`work/redteam/lab-1/raw/run1.txt` 第 1–5 行）\n\n## 命令\n\n查询靶场标记。\n')
        hit = self.library.search('查询靶场标记')['results'][0]
        self.assertEqual(hit['evidence_status'], '靶场实测（`work/redteam/lab-1/raw/run1.txt` 第 1–5 行）')
        self.assertEqual(hit['applicable_version'], 'Windows Server 2022（10.0.20348）')
        status, output = self.cli('search', '查询靶场标记')
        self.assertEqual(status, 0)
        self.assertIn('证据状态：靶场实测', output)
        self.assertIn('适用版本：Windows Server 2022', output)
        doc = self.library.document('知识库/演示安全/命令卡/演示命令卡.md')
        self.assertEqual(doc.card['evidence_status'], hit['evidence_status'])

    def test_command_card_compressed_header_fields(self):
        self.write('知识库/演示安全/命令卡/压缩卡.md',
                   '# 压缩卡\n- 服务：SSH ｜ 端口：22/tcp ｜ 动作：采集 ｜ 工具：`ssh` '
                   '｜ 适用系统与版本：OpenSSH 9.x–10.x ｜ 前提：授权靶场 ｜ 占位符：`<TARGET_IP>` '
                   '｜ 证据状态：文档核对\n\n## 命令\n\n查询压缩卡标记。\n')
        hit = self.library.search('查询压缩卡标记')['results'][0]
        self.assertEqual(hit['evidence_status'], '文档核对')
        self.assertEqual(hit['applicable_version'], 'OpenSSH 9.x–10.x')

    def test_read_commands_do_not_write_any_index(self):
        self.write('知识库/演示/离线.md', '# 离线\n\n无需数据库。\n')
        before = set(self.root.rglob('*'))
        for arguments in (('search', '数据库'), ('stats',), ('reindex',), ('show', '知识库/演示/离线.md')):
            status, output = self.cli(*arguments)
            self.assertEqual(status, 0, output)
        self.assertEqual(set(self.root.rglob('*')), before)


if __name__ == '__main__':
    unittest.main(verbosity=2)
