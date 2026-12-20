"""公开文章采集器功能测试；注入 fake DNS / HTTP / 时钟，不访问真实站点。"""

from __future__ import annotations

import hashlib
import base64
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, MagicMock

import 采集公开文章 as collector


PUBLIC = '93.184.216.34'
BODY = ('<html><head><title>日志解析</title></head><body><nav>导航</nav>'
        '<article><h1>日志解析</h1><p>' + '记录时间、事件和来源，比较日志字段并保留观测证据。' * 30 +
        '</p><pre><code>print("not executed")</code></pre><img src="/diagram.png" alt="示意图">'
        '</article></body></html>').encode('utf-8')
ROBOTS = b'User-agent: *\nAllow: /\n'
CHINESE_CHALLENGES = ('请确认您不是机器人', '请验证你不是机器人',
                      '访问过于频繁', '完成验证后继续访问')
PNG = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aA2sAAAAASUVORK5CYII=')


def image_response(data=PNG, media='image/png', **kwargs):
    return FakeResponse(data, headers={'Content-Type': media}, **kwargs)


def with_images(tags: str) -> bytes:
    return BODY.replace(b'<img src="/diagram.png" alt="\xe7\xa4\xba\xe6\x84\x8f\xe5\x9b\xbe">', tags.encode('utf-8'))


class FakeResponse:
    def __init__(self, body=BODY, status=200, headers=None):
        self.body, self.status = body, status
        self.headers = headers or {'Content-Type': 'text/html; charset=utf-8'}
        self.position = 0
        self.closed = False
        self.read_calls = 0

    def read(self, n):
        self.read_calls += 1
        chunk = self.body[self.position:self.position + n]
        self.position += len(chunk)
        return chunk

    def close(self):
        self.closed = True


def robots(body=ROBOTS, status=200):
    return FakeResponse(body, status, {'Content-Type': 'text/plain; charset=utf-8'})


class FakeClient:
    def __init__(self, routes):
        self.routes = routes
        self.calls = []

    def open(self, url, ip):
        self.calls.append((url, ip))
        value = self.routes[url]
        if isinstance(value, Exception):
            raise value
        if isinstance(value, list):
            return value.pop(0)
        return value


class FakeClock:
    def __init__(self):
        self.now = 0
        self.waits = []

    def __call__(self):
        return self.now

    def sleep(self, delay):
        self.waits.append(delay)
        self.now += delay


class CollectorTests(unittest.TestCase):
    def setUp(self):
        # 所有测试文件留在所分配的 work 路径内，结束只清理 TemporaryDirectory 自建文件。
        work = Path(__file__).resolve().parents[1] / 'work' / '20261220-forums' / 'collector'
        work.mkdir(parents=True, exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(dir=work)
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.target = '知识库/测试主题/本地阅读/站点文章'
        self.clock = FakeClock()

    def make(self, routes, **kwargs):
        self.root = Path(self.temp.name) / ('run-' + collector.uuid.uuid4().hex)
        self.root.mkdir()
        (self.root / '.gitignore').write_text('/work/\n', encoding='utf-8')
        self.client = FakeClient(routes)
        budget = kwargs.pop('budget', collector.Budget(
            self.root, usage=lambda root: 0, free=lambda root: 10_000_000_000))
        self.c = collector.Collector(self.root, self.target, client=self.client,
                                     resolver=lambda host, port: [PUBLIC],
                                     clock=self.clock, sleep=self.clock.sleep,
                                     budget=budget, **kwargs)
        self.c.prepare()
        return self.c

    def routes(self, response=None):
        return {'https://example.org/robots.txt': robots(),
                'https://example.org/article': response or FakeResponse()}

    def restart(self, routes, stop_hosts=None, **kwargs):
        """同一模拟项目、另一个主题和全新实例，验证跨批次而非复用内存。"""
        client = FakeClient(routes)
        resolver = MagicMock(return_value=[PUBLIC])
        budget = collector.Budget(self.root, usage=lambda root: 0,
                                  free=lambda root: 10_000_000_000)
        instance = collector.Collector(
            self.root, '知识库/另一个主题/本地阅读/站点文章', client=client,
            resolver=resolver, clock=self.clock, sleep=self.clock.sleep,
            budget=budget, stop_hosts=stop_hosts, **kwargs)
        instance.prepare()
        return instance, client, resolver

    def test_normal_save_has_original_hash_metadata_and_ignore(self):
        c = self.make(self.routes())
        row = c.collect_one('https://example.org/article')
        self.assertEqual(row[1], 'saved')
        output = c.target / row[2]
        self.assertEqual((output / '原始响应.html').read_bytes(), BODY)
        text = (output / '正文.md').read_text('utf-8')
        self.assertIn('print("not executed")', text)
        self.assertIn('许可：待核实', text)
        self.assertIn('取得时间：', text)
        self.assertNotIn('导航', text)
        self.assertIn(hashlib.sha256(BODY).hexdigest(), text)
        metadata = (output / '来源说明.md').read_text('utf-8')
        self.assertIn(hashlib.sha256((output / '正文.md').read_bytes()).hexdigest(), metadata)
        self.assertEqual((c.target / '.gitignore').read_bytes(), b'*\n!.gitignore\n')
        self.assertEqual(len(self.client.calls), 2)  # 不跟随图片链接。
        self.assertEqual(self.clock.waits, [3])
        self.assertIn('saved', c.report().read_text('utf-8'))

    def test_robots_denied_stops_whole_host(self):
        c = self.make(self.routes())
        self.client.routes['https://example.org/robots.txt'] = robots(b'User-agent: *\nDisallow: /article\n')
        self.assertEqual(c.collect_one('https://example.org/article')[1], 'robots_denied')
        self.assertEqual(c.collect_one('https://www.example.org/second')[1], 'host_stopped')
        self.assertEqual(len(self.client.calls), 1)

    def test_unavailable_robots_never_fetches_article(self):
        for response in (robots(status=404), FakeResponse(),
                         robots(b'<html>CAPTCHA</html>'), robots(b'not a robots file')):
            with self.subTest(response=response):
                c = self.make(self.routes())
                self.client.routes['https://example.org/robots.txt'] = response
                self.assertEqual(c.collect_one('https://example.org/article')[1], 'robots_unavailable')
                self.assertEqual(len(self.client.calls), 1)

    def test_forbidden_and_ratelimited_stop_host_not_other_host(self):
        for status in (401, 403, 429):
            with self.subTest(status=status):
                routes = self.routes(FakeResponse(status=status))
                routes.update({'https://other.org/robots.txt': robots(),
                               'https://other.org/article': FakeResponse()})
                c = self.make(routes)
                self.assertEqual(c.collect_one('https://example.org/article')[1], 'host_stopped')
                self.assertEqual(c.collect_one('https://www.example.org/next')[1], 'host_stopped')
                self.assertEqual(c.collect_one('https://other.org/article')[1], 'saved')
                self.assertEqual(len(self.client.calls), 4)

    def test_challenge_and_login_are_not_archived(self):
        for body in (b'<html>Just a moment CAPtcha</html>',
                     b'<form><input type=password></form>',
                     '<article>登录后查看全文</article>'.encode()):
            with self.subTest(body=body):
                c = self.make(self.routes(FakeResponse(body)))
                self.assertEqual(c.collect_one('https://example.org/article')[1], 'challenge')
                self.assertEqual(c.collect_one('https://example.org/next')[1], 'host_stopped')
                self.assertEqual(list(c.target.glob('*/原始响应.html')), [])

    def test_chinese_only_200_challenge_first_response_stops_host(self):
        for prompt in CHINESE_CHALLENGES:
            with self.subTest(prompt=prompt):
                # 无英文、无“安全验证”title；只用构造的中文提示，不读取站点正文。
                body = ('<html><head><title>继续浏览</title></head><body><p>' + prompt +
                        '</p></body></html>').encode('utf-8')
                c = self.make(self.routes(FakeResponse(body)))
                row = c.collect_one('https://example.org/article')
                self.assertEqual(row[1], 'challenge')
                self.assertEqual(len(self.client.calls), 2)  # robots + 首篇；没有重试。
                self.assertEqual(c.collect_one('https://www.example.org/next')[1], 'host_stopped')
                self.assertEqual(len(self.client.calls), 2)
                self.assertEqual(list(c.target.glob('*/原始响应.html')), [])
                self.assertNotIn(prompt, c.report().read_text('utf-8'))

    def test_plain_robot_detection_term_is_not_a_challenge(self):
        body = BODY.replace('日志解析'.encode(), '机器人检测原理与日志分析'.encode())
        c = self.make(self.routes(FakeResponse(body)))
        row = c.collect_one('https://example.org/article')
        self.assertEqual(row[1], 'saved')
        self.assertNotIn('example.org', c.stopped)
        self.assertIn('机器人检测', (c.target / row[2] / '正文.md').read_text('utf-8'))

    def test_chinese_challenge_split_over_inline_tags(self):
        body = '<p>请<span>确认</span>您<strong>不是</strong>机器人</p>'.encode('utf-8')
        c = self.make(self.routes(FakeResponse(body)))
        self.assertEqual(c.collect_one('https://example.org/article')[1], 'challenge')
        self.assertEqual(c.collect_one('https://example.org/next')[1], 'host_stopped')
        self.assertEqual(len(self.client.calls), 2)

    def test_size_header_rejected_without_body_read(self):
        response = FakeResponse(headers={'Content-Type': 'text/html',
                                         'Content-Length': str(collector.FILE_LIMIT + 1)})
        c = self.make(self.routes(response))
        self.assertEqual(c.collect_one('https://example.org/article')[1], 'size_limit')
        self.assertEqual(response.read_calls, 0)
        self.assertTrue(response.closed)

    def test_stream_size_limit_without_length(self):
        c = self.make(self.routes(FakeResponse(b'x' * 1500)))
        with patch.object(collector, 'FILE_LIMIT', 1000):
            self.assertEqual(c.collect_one('https://example.org/article')[1], 'size_limit')
        self.assertEqual(list(c.target.glob('*/原始响应.html')), [])

    def test_mismatched_content_length(self):
        response = FakeResponse(headers={'Content-Type': 'text/html', 'Content-Length': '10'})
        c = self.make(self.routes(response))
        self.assertEqual(c.collect_one('https://example.org/article')[1], 'invalid_response')

    def test_binary_not_read_and_compression_rejected(self):
        for headers, expected in (({'Content-Type': 'application/zip'}, 'not_html'),
                                  ({'Content-Type': 'text/html', 'Content-Encoding': 'gzip'}, 'encoding_rejected')):
            with self.subTest(headers=headers):
                response = FakeResponse(headers=headers)
                c = self.make(self.routes(response))
                self.assertEqual(c.collect_one('https://example.org/article')[1], expected)
                self.assertEqual(response.read_calls, 0)

    def test_rejected_type_reports_fixed_category_without_reading_body(self):
        for media in ('text/markdown', 'application/json', 'application/zip'):
            with self.subTest(media=media):
                response = FakeResponse(headers={'Content-Type': media + '; secret=DO_NOT_LOG'})
                c = self.make(self.routes(response))
                row = c.collect_one('https://example.org/article')
                self.assertEqual(row[1], 'not_html')
                self.assertIn('Content-Type 分类：' + media, row[2])
                self.assertNotIn('DO_NOT_LOG', row[2])
                self.assertEqual(response.read_calls, 0)
                self.assertTrue(response.closed)
                self.assertEqual(list(c.target.glob('*/原始响应.html')), [])

    def test_rejected_type_does_not_echo_unknown_or_missing_header(self):
        for headers, category in (({'Content-Type': 'application/x-PRIVATE_VALUE; a=PRIVATE_PARAM'},
                                   '其他（不回显）'),
                                  ({'X-Unused': 'PRIVATE_VALUE'}, '缺失')):
            with self.subTest(category=category):
                response = FakeResponse(headers=headers)
                c = self.make(self.routes(response))
                row = c.collect_one('https://example.org/article')
                self.assertEqual(row[1], 'not_html')
                self.assertIn('Content-Type 分类：' + category, row[2])
                self.assertNotIn('PRIVATE', row[2])
                self.assertNotIn('private', row[2])
                self.assertEqual(response.read_calls, 0)

    def test_robots_wrong_type_diagnostic_still_stops_host(self):
        response = FakeResponse(headers={'Content-Type': 'application/json; token=DO_NOT_LOG'})
        c = self.make({'https://example.org/robots.txt': response})
        row = c.collect_one('https://example.org/article')
        self.assertEqual(row[1], 'robots_unavailable')
        self.assertIn('Content-Type 分类：application/json', row[2])
        self.assertNotIn('DO_NOT_LOG', row[2])
        self.assertEqual(response.read_calls, 0)
        self.assertTrue(response.closed)
        self.assertEqual(c.collect_one('https://example.org/next')[1], 'host_stopped')
        self.assertEqual(len(self.client.calls), 1)

    def test_redirect_cross_host_private_and_downgrade_rejected(self):
        for location in ('https://other.org/article', 'https://127.0.0.1/article',
                         'https://10.0.0.1/article', 'http://example.org/article'):
            with self.subTest(location=location):
                response = FakeResponse(status=302, headers={'Location': location})
                c = self.make(self.routes(response), allow_http=True)
                self.assertIn(c.collect_one('https://example.org/article')[1],
                              {'redirect_rejected', 'url_rejected'})
                self.assertEqual(len(self.client.calls), 2)

    def test_www_redirect_rechecks_robots_and_dns(self):
        routes = self.routes(FakeResponse(status=302, headers={'Location': 'https://www.example.org/final'}))
        routes['https://www.example.org/robots.txt'] = robots(b'User-agent: *\nDisallow: /\n')
        c = self.make(routes)
        self.assertEqual(c.collect_one('https://example.org/article')[1], 'robots_denied')
        self.assertEqual(len(self.client.calls), 3)
        self.assertEqual(self.clock.waits, [3, 3])

    def test_www_allowed_redirect_saved(self):
        routes = self.routes(FakeResponse(status=301, headers={'Location': 'https://www.example.org/final'}))
        routes['https://www.example.org/robots.txt'] = robots()
        routes['https://www.example.org/final'] = FakeResponse()
        c = self.make(routes)
        row = c.collect_one('https://example.org/article')
        self.assertEqual(row[1], 'saved')
        self.assertIn('https://www.example.org/final', (c.target / row[2] / '正文.md').read_text('utf-8'))

    def test_private_mixed_dns_invalid_and_non_https_rejected(self):
        for url in ('https://localhost/a', 'https://[::1]/a', 'https://169.254.169.254/a',
                    'https://224.0.0.1/a', 'https://[ff02::1]/a',
                    'https://192.168.0.1/a', 'file:///etc/passwd', 'http://example.org/a',
                    'https://example.org:8443/a', 'https://user:secret@example.org/a',
                    'https://example.org./a', 'https://example.org\\@other.org/a'):
            with self.subTest(url=url), self.assertRaises(collector.Rejected):
                collector.checked_url(url, lambda host, port: [PUBLIC])
        with self.assertRaises(collector.Rejected):
            collector.checked_url('https://example.org/a', lambda host, port: [PUBLIC, '10.0.0.1'])

    def test_rebinding_denied_before_article_request(self):
        c = self.make(self.routes())
        count = 0
        def resolver(host, port):
            nonlocal count
            count += 1
            return [PUBLIC] if count < 4 else ['127.0.0.1']
        c.resolver = resolver
        self.assertEqual(c.collect_one('https://example.org/article')[1], 'url_rejected')
        self.assertEqual(len(self.client.calls), 1)

    def test_no_overwrite_and_no_refetch(self):
        c = self.make(self.routes())
        first = c.collect_one('https://example.org/article')
        original = (c.target / first[2] / '正文.md').read_bytes()
        self.assertEqual(c.collect_one('https://example.org/article')[1], 'exists')
        self.assertEqual(len(self.client.calls), 2)
        self.assertEqual((c.target / first[2] / '正文.md').read_bytes(), original)

    def test_content_keywords_do_not_block_archiving(self):
        for label in ('密码分析', 'RSA攻击', 'JWT伪造', '免杀规避载荷'):
            with self.subTest(label=label):
                c = self.make(self.routes(FakeResponse(BODY.replace('日志解析'.encode(), label.encode()))))
                row = c.collect_one('https://example.org/article')
                self.assertEqual(row[1], 'saved')
                self.assertTrue((c.target / row[2] / '原始响应.html').is_file())

    def test_too_short_and_site_shell_not_success(self):
        for body, expected in ((b'<article>short</article>', 'too_short'),
                               (b'<html><div>' + b'x' * 1000 + b'</div></html>', 'not_article')):
            with self.subTest(expected=expected):
                c = self.make(self.routes(FakeResponse(body)))
                self.assertEqual(c.collect_one('https://example.org/article')[1], expected)

    def test_known_csdn_discuz_kanxue_containers(self):
        for opening, closing in (('<div id="content_views">', '</div>'),
                                 ('<td id="postmessage_1" class="t_f">', '</td>'),
                                 ('<div class="message">', '</div>')):
            with self.subTest(opening=opening):
                body = (opening + '<p>' + '保留日志原件并检查事件字段。' * 40 + '</p>' + closing).encode()
                c = self.make(self.routes(FakeResponse(body)))
                self.assertEqual(c.collect_one('https://example.org/article')[1], 'saved')

    def test_disk_limit_before_download_and_before_save(self):
        budget = collector.Budget(self.root, usage=lambda root: collector.WORKING_LIMIT,
                                  free=lambda root: collector.PROJECT_LIMIT)
        c = self.make(self.routes())
        c.budget = budget
        with self.assertRaises(collector.Rejected):
            c.prepare()
        self.assertEqual(len(self.client.calls), 0)
        self.assertEqual(c.collect_one('https://example.org/article')[1], 'disk_limit')
        self.assertEqual(list(c.target.glob('*/原始响应.html')), [])

    def test_disk_rechecked_after_network_before_writing_payload(self):
        c = self.make(self.routes())
        c.budget = collector.Budget(
            self.root,
            usage=lambda root: collector.WORKING_LIMIT if len(self.client.calls) >= 2 else 0,
            free=lambda root: collector.PROJECT_LIMIT)
        self.assertEqual(c.collect_one('https://example.org/article')[1], 'disk_limit')
        self.assertEqual(len(self.client.calls), 2)
        self.assertEqual(list(c.target.glob('*/原始响应.html')), [])

    def test_low_free_space_is_rejected(self):
        budget = collector.Budget(self.root, usage=lambda root: 0, free=lambda root: 20)
        with self.assertRaises(collector.Rejected):
            budget.ensure(100)

    def test_robots_cached_with_longer_crawl_delay(self):
        routes = self.routes()
        routes['https://example.org/robots.txt'] = robots(b'User-agent: *\nAllow: /\nCrawl-delay: 7\n')
        routes['https://example.org/next'] = FakeResponse()
        c = self.make(routes)
        self.assertEqual(c.collect_one('https://example.org/article')[1], 'saved')
        self.assertEqual(c.collect_one('https://example.org/next')[1], 'saved')
        self.assertEqual(self.clock.waits, [7, 7])
        self.assertEqual(sum(url.endswith('/robots.txt') for url, ip in self.client.calls), 1)

    def test_directory_constraint_and_ignore_conflict(self):
        for target in ('知识库/测试主题/站点文章', '知识库/本地阅读/站点文章',
                       'work/本地阅读/站点文章', '../知识库/主题/本地阅读/站点文章'):
            with self.subTest(target=target), self.assertRaises(collector.Rejected):
                collector.destination(self.root, target)
        c = self.make(self.routes())
        (c.target / '.gitignore').write_text('!*.html\n', 'utf-8')
        with self.assertRaises(collector.Rejected):
            c.prepare()

    def test_network_failure_continues_without_exception_secrets(self):
        routes = self.routes()
        routes['https://example.org/article'] = OSError('secret proxy credential')
        c = self.make(routes)
        row = c.collect_one('https://example.org/article')
        self.assertEqual(row[1], 'network_error')
        self.assertNotIn('secret proxy', c.report().read_text('utf-8'))

    def test_non_success_error_shell_stops_host_without_body_read(self):
        response = FakeResponse(b'<html>challenge-platform</html>', status=503)
        c = self.make(self.routes(response))
        self.assertEqual(c.collect_one('https://example.org/article')[1], 'http_error')
        self.assertEqual(c.collect_one('https://example.org/next')[1], 'host_stopped')
        self.assertEqual(response.read_calls, 0)

    def test_proxy_env_and_auth_stay_runtime_only(self):
        # .invalid 是保留测试域，无真实代理地址，也不进行连接。
        value = 'http://user:pass@proxy.invalid:8080'
        with patch.dict(collector.os.environ, {'HTTPS_PROXY': value, 'HTTP_PROXY': value}, clear=True):
            net = collector.NetworkClient()
        self.assertEqual(net.proxies['https'][:2], ('proxy.invalid', 8080))
        self.assertTrue(net.proxies['https'][2].startswith('Basic '))
        with self.assertRaises(collector.Rejected) as result:
            collector.parse_proxy('socks5://proxy.invalid')
        self.assertNotIn('proxy.invalid', result.exception.reason)

    def test_connection_pins_public_ip_and_tls_checks_original_host(self):
        sock, wrapped = MagicMock(), MagicMock()
        context = MagicMock()
        context.wrap_socket.return_value = wrapped
        with patch.object(collector.socket, 'create_connection', return_value=sock) as connect, \
                patch.object(collector.ssl, 'create_default_context', return_value=context):
            conn = collector.PinnedConnection('example.org', 443, PUBLIC, True, None, 25)
            conn.connect()
            connect.assert_called_once_with((PUBLIC, 443), 25)
            context.wrap_socket.assert_called_once_with(sock, server_hostname='example.org')
            self.assertIs(conn.sock, wrapped)

    def test_proxy_connect_also_pins_public_destination(self):
        sock = MagicMock()
        with patch.object(collector.socket, 'create_connection', return_value=sock), \
                patch.object(collector.PinnedConnection, '_tunnel') as tunnel, \
                patch.object(collector.ssl, 'create_default_context'):
            conn = collector.PinnedConnection('example.org', 443, PUBLIC, True,
                                               ('proxy.invalid', 8080, ''), 25)
            conn.connect()
            tunnel.assert_called_once()
            self.assertEqual((conn._tunnel_host, conn._tunnel_port), (PUBLIC, 443))

    def test_readable_chinese_directory_and_title_length_cleanup(self):
        c = self.make(self.routes())
        row = c.collect_one('https://example.org/article')
        key = hashlib.sha256(b'https://example.org/article').hexdigest()
        self.assertEqual(row[2], '日志解析-' + key[:12])
        self.assertEqual(collector.article_title('<h1>日志：分析/实践? - CSDN博客</h1>', ''), '日志 分析 实践')
        self.assertEqual(collector.article_title('', '<title>事件调查 - 看雪社区</title>'), '事件调查')
        self.assertEqual(collector.article_title('', '<title>日志 - 吾爱破解 - LCG</title>'), '日志')
        self.assertEqual(len(collector.article_title('<h1>' + '日志' * 100 + '</h1>', '')), 80)
        self.assertEqual(collector.article_title('<article>无标题正文</article>', ''), '未提供文章标题')

    def test_old_hash_directory_duplicate_is_compatible_without_requests(self):
        c = self.make(self.routes())
        key = hashlib.sha256(b'https://example.org/article').hexdigest()
        old = c.target / ('example.org-' + key)
        old.mkdir()
        (old / '唯一原件.html').write_bytes(b'original')
        self.assertEqual(c.collect_one('https://example.org/article')[1], 'exists')
        self.assertEqual(self.client.calls, [])
        self.assertEqual((old / '唯一原件.html').read_bytes(), b'original')

    def test_images_success_original_bytes_hash_time_local_only(self):
        routes = self.routes()
        routes['https://example.org/diagram.png'] = image_response()
        c = self.make(routes, images=True)
        row = c.collect_one('https://example.org/article')
        self.assertEqual(row[1], 'saved')
        output = c.target / row[2]
        image = next(output.glob('图*.png'))
        self.assertEqual(image.read_bytes(), PNG)
        text = (output / '正文.md').read_text('utf-8')
        self.assertIn(f'![示意图]({image.name})', text)
        self.assertEqual((output / '原始响应.html').read_bytes(), BODY)
        listing = (output / '图片来源.md').read_text('utf-8')
        self.assertIn('https://example.org/diagram.png', listing)
        self.assertIn(hashlib.sha256(PNG).hexdigest(), listing)
        self.assertIn(str(len(PNG)), listing)
        self.assertRegex(listing, r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\+00:00')
        self.assertIn('缺图 0 项', c.report().read_text('utf-8'))
        self.assertEqual(self.clock.waits, [3, 3])
        self.assertEqual(c.image_bytes, len(PNG))

    def test_images_default_disabled_explicit_missing_and_no_remote_embedding(self):
        c = self.make(self.routes())
        row = c.collect_one('https://example.org/article')
        output = c.target / row[2]
        self.assertEqual(len(self.client.calls), 2)
        self.assertIn('缺图 1', (output / '正文.md').read_text('utf-8'))
        self.assertIn('images_disabled', (output / '图片来源.md').read_text('utf-8'))
        self.assertEqual(list(output.glob('图*.png')), [])

    def test_cdn_allowed_uses_independent_robots_and_public_ip(self):
        body = with_images('<img src="https://cdn.example.org/原图.png">')
        routes = self.routes(FakeResponse(body))
        routes['https://cdn.example.org/robots.txt'] = robots()
        routes['https://cdn.example.org/%E5%8E%9F%E5%9B%BE.png'] = image_response()
        c = self.make(routes, images=True)
        row = c.collect_one('https://example.org/article')
        self.assertEqual(row[1], 'saved')
        self.assertTrue(list((c.target / row[2]).glob('图*.png')))
        self.assertEqual([url for url, ip in self.client.calls][-2:],
                         ['https://cdn.example.org/robots.txt', 'https://cdn.example.org/%E5%8E%9F%E5%9B%BE.png'])
        self.assertTrue(all(ip == PUBLIC for url, ip in self.client.calls))

    def test_cdn_robots_denied_no_image_and_does_not_block_article_host(self):
        body = with_images('<img src="https://cdn.example.org/1.png"><img src="https://cdn.example.org/2.png">')
        routes = self.routes(FakeResponse(body))
        routes['https://cdn.example.org/robots.txt'] = robots(b'User-agent: *\nDisallow: /\n')
        c = self.make(routes, images=True)
        row = c.collect_one('https://example.org/article')
        self.assertEqual(row[1], 'saved')
        self.assertEqual(len(self.client.calls), 3)
        self.assertIn('robots_denied', (c.target / row[2] / '图片来源.md').read_text('utf-8'))
        self.assertNotIn('example.org', c.stopped)
        self.assertIn('cdn.example.org', c.stopped)

    def test_image_fake_mime_does_not_save_fake_binary(self):
        routes = self.routes()
        routes['https://example.org/diagram.png'] = image_response(b'not actually a png')
        c = self.make(routes, images=True)
        row = c.collect_one('https://example.org/article')
        self.assertEqual(row[1], 'saved')
        self.assertEqual(list((c.target / row[2]).glob('图*.png')), [])
        self.assertIn('image_signature', (c.target / row[2] / '图片来源.md').read_text('utf-8'))

    def test_image_svg_unknown_mime_not_read_or_saved(self):
        routes = self.routes()
        response = image_response(b'<svg>not executed</svg>', 'image/svg+xml')
        routes['https://example.org/diagram.png'] = response
        c = self.make(routes, images=True)
        row = c.collect_one('https://example.org/article')
        self.assertEqual(row[1], 'saved')
        self.assertEqual(response.read_calls, 0)
        self.assertIn('image_type', (c.target / row[2] / '图片来源.md').read_text('utf-8'))

    def test_image_declared_size_over_limit_not_read(self):
        routes = self.routes()
        response = FakeResponse(b'', headers={'Content-Type': 'image/png',
                                              'Content-Length': str(collector.FILE_LIMIT + 1)})
        routes['https://example.org/diagram.png'] = response
        c = self.make(routes, images=True)
        row = c.collect_one('https://example.org/article')
        self.assertEqual(row[1], 'saved')
        self.assertEqual(response.read_calls, 0)
        self.assertIn('size_limit', (c.target / row[2] / '图片来源.md').read_text('utf-8'))

    def test_image_stream_over_single_file_limit_records_missing(self):
        routes = self.routes()
        response = image_response(b'x' * (collector.FILE_LIMIT + 100))
        routes['https://example.org/diagram.png'] = response
        c = self.make(routes, images=True)
        row = c.collect_one('https://example.org/article')
        self.assertEqual(row[1], 'saved')
        self.assertEqual(response.position, collector.FILE_LIMIT + 1)
        self.assertEqual(c.image_bytes, collector.FILE_LIMIT + 1)
        self.assertEqual(list((c.target / row[2]).glob('图*.png')), [])
        self.assertIn('size_limit', (c.target / row[2] / '图片来源.md').read_text('utf-8'))

    def test_image_429_stops_host_and_missing_is_explicit(self):
        routes = self.routes(FakeResponse(with_images('<img src="/1.png"><img src="/2.png">')))
        response = FakeResponse(status=429)
        routes['https://example.org/1.png'] = response
        c = self.make(routes, images=True)
        row = c.collect_one('https://example.org/article')
        self.assertEqual(row[1], 'saved')
        self.assertEqual(len(self.client.calls), 3)
        self.assertEqual(response.read_calls, 0)
        listing = (c.target / row[2] / '图片来源.md').read_text('utf-8')
        self.assertIn('缺图 2 项', listing)
        self.assertIn('HTTP 429', listing)

    def test_image_total_stream_limit_counts_discarded_and_never_reads_more(self):
        body = with_images('<img src="/1.png"><img src="/2.png"><img src="/3.png">')
        routes = self.routes(FakeResponse(body))
        first = image_response(b'x' * 60)
        second = image_response(b'y' * 60)
        third = image_response()
        routes.update({'https://example.org/1.png': first, 'https://example.org/2.png': second,
                       'https://example.org/3.png': third})
        c = self.make(routes, images=True)
        with patch.object(collector, 'IMAGE_TOTAL_LIMIT', 100):
            row = c.collect_one('https://example.org/article')
        self.assertEqual(row[1], 'saved')
        self.assertEqual(c.image_bytes, 100)
        self.assertEqual((first.position, second.position, third.position), (60, 40, 0))
        self.assertEqual(len(self.client.calls), 4)
        self.assertIn('image_total_limit', (c.target / row[2] / '图片来源.md').read_text('utf-8'))

    def test_image_total_limit_is_shared_between_articles(self):
        routes = self.routes()
        routes['https://example.org/diagram.png'] = image_response()
        routes['https://example.org/next'] = FakeResponse(with_images('<img src="/second.png">'))
        c = self.make(routes, images=True)
        with patch.object(collector, 'IMAGE_TOTAL_LIMIT', len(PNG) + 1):
            self.assertEqual(c.collect_one('https://example.org/article')[1], 'saved')
            # 留 1 字节：明确长度超过余量时，下一个响应最多读余量，不会重置计数。
            response = image_response(b'xx')
            routes['https://example.org/second.png'] = response
            row = c.collect_one('https://example.org/next')
        self.assertEqual(row[1], 'saved')
        self.assertEqual(c.image_bytes, len(PNG) + 1)
        self.assertEqual(response.position, 1)
        self.assertIn('image_total_limit', (c.target / row[2] / '图片来源.md').read_text('utf-8'))

    def test_image_count_limit_30_and_no_article_link_crawl(self):
        tags = ''.join(f'<img src="/{i}.png">' for i in range(32)) + '<a href="/linked-article">其他文章</a>'
        routes = self.routes(FakeResponse(with_images(tags)))
        for index in range(30):
            routes[f'https://example.org/{index}.png'] = image_response()
        c = self.make(routes, images=True)
        row = c.collect_one('https://example.org/article')
        self.assertEqual(row[1], 'saved')
        self.assertEqual(len(self.client.calls), 32)
        self.assertEqual(len(list((c.target / row[2]).glob('图*.png'))), 30)
        self.assertIn('缺图 2 项', (c.target / row[2] / '图片来源.md').read_text('utf-8'))

    def test_image_challenge_html_or_fake_mime_stops_host(self):
        for media in ('text/html', 'image/png'):
            with self.subTest(media=media):
                body = with_images('<img src="/1.png"><img src="/2.png">')
                routes = self.routes(FakeResponse(body))
                response = image_response(b'<html>challenge-platform</html>', media)
                routes['https://example.org/1.png'] = response
                c = self.make(routes, images=True)
                row = c.collect_one('https://example.org/article')
                self.assertEqual(row[1], 'saved')
                self.assertEqual(c.collect_one('https://example.org/next')[1], 'host_stopped')
                self.assertEqual(len(self.client.calls), 3)
                self.assertIn('challenge', (c.target / row[2] / '图片来源.md').read_text('utf-8'))
                self.assertEqual(response.read_calls == 0, media == 'text/html')

    def test_chinese_image_challenge_first_response_stops_host_without_excerpt(self):
        for prompt in CHINESE_CHALLENGES:
            for media in ('text/html', 'image/png'):
                with self.subTest(prompt=prompt, media=media):
                    body = with_images('<img src="/1.png"><img src="/2.png">')
                    routes = self.routes(FakeResponse(body))
                    response = image_response(('<p>' + prompt + '</p>').encode('utf-8'), media)
                    routes['https://example.org/1.png'] = response
                    c = self.make(routes, images=True)
                    row = c.collect_one('https://example.org/article')
                    self.assertEqual(row[1], 'saved')  # 正文可存，挑战响应不存，图缺失。
                    self.assertEqual(len(self.client.calls), 3)
                    self.assertEqual(c.collect_one('https://www.example.org/next')[1], 'host_stopped')
                    self.assertEqual(len(self.client.calls), 3)
                    output = c.target / row[2]
                    self.assertEqual(list(output.glob('图*.png')), [])
                    listing = (output / '图片来源.md').read_text('utf-8')
                    self.assertIn('challenge', listing)
                    self.assertIn('缺图 2 项', listing)
                    self.assertNotIn(prompt, listing)
                    self.assertNotIn(prompt, c.report().read_text('utf-8'))

    def test_content_keywords_do_not_block_image_request(self):
        routes = self.routes(FakeResponse(with_images('<img src="/diagram.png">')))
        routes['https://example.org/diagram.png'] = image_response()
        body = with_images('<img src="/diagram.png">').replace('日志解析'.encode(), '密码分析'.encode())
        routes['https://example.org/article'] = FakeResponse(body)
        c = self.make(routes, images=True)
        row = c.collect_one('https://example.org/article')
        self.assertEqual(row[1], 'saved')
        self.assertEqual(c.image_bytes, len(PNG))
        self.assertEqual(len(list((c.target / row[2]).glob('图*.png'))), 1)

    def test_image_private_and_cross_host_redirect_refused(self):
        for location in ('https://other.example.org/image.png', 'https://127.0.0.1/image.png'):
            with self.subTest(location=location):
                routes = self.routes()
                routes['https://example.org/diagram.png'] = FakeResponse(status=302, headers={'Location': location})
                c = self.make(routes, images=True)
                row = c.collect_one('https://example.org/article')
                self.assertEqual(row[1], 'saved')
                self.assertEqual(len(self.client.calls), 3)
                self.assertEqual(list((c.target / row[2]).glob('图*.png')), [])

    def test_only_selected_body_img_no_srcset_base_navigation_or_hidden_images(self):
        body = with_images('<img srcset="/set.png 2x"><img data-src="/lazy.png">'
                           '<nav><img src="/nav.png"></nav><div hidden><img src="/hidden.png"></div>')
        body = body.replace(b'</head>', b'<base href="https://other.org/"></head>')
        body = body.replace(b'</body>', b'<img src="/outside.png"></body>')
        routes = self.routes(FakeResponse(body))
        routes['https://example.org/lazy.png'] = image_response()
        c = self.make(routes, images=True)
        row = c.collect_one('https://example.org/article')
        self.assertEqual(row[1], 'saved')
        self.assertEqual(len(self.client.calls), 3)
        listing = (c.target / row[2] / '图片来源.md').read_text('utf-8')
        self.assertIn('image_source', listing)
        self.assertNotIn('outside.png', listing)
        self.assertNotIn('hidden.png', listing)

    def test_image_disk_budget_rechecked_before_request(self):
        c = self.make(self.routes(), images=True)
        c.budget = collector.Budget(
            self.root,
            usage=lambda root: collector.WORKING_LIMIT if len(self.client.calls) >= 2 else 0,
            free=lambda root: collector.PROJECT_LIMIT)
        self.assertEqual(c.collect_one('https://example.org/article')[1], 'disk_limit')
        self.assertEqual(len(self.client.calls), 2)
        self.assertEqual(c.image_bytes, 0)

    def test_stop_hosts_new_file_and_manual_comments_www_restore_without_dns(self):
        path = 'work/state/stopped.txt'
        c = self.make({}, stop_hosts=path)
        stored = self.root / path
        self.assertEqual(stored.read_text('utf-8'), collector.STOP_HOSTS_HEADER + '\n')
        self.assertEqual(self.client.calls, [])
        stored.write_text(collector.STOP_HOSTS_HEADER + '\n# 手工预置\nWWW.Example.ORG # 需停止\n', 'utf-8')
        restarted, client, resolver = self.restart({}, stop_hosts=path)
        self.assertEqual(restarted.collect_one('https://example.org/article')[1], 'host_stopped')
        self.assertEqual(restarted.collect_one('https://www.example.org/article')[1], 'host_stopped')
        self.assertEqual(client.calls, [])
        resolver.assert_not_called()
        restarted.stop_host('other.org', '固定原因；不应持久化这句话')
        self.assertEqual(stored.read_text('utf-8'), collector.STOP_HOSTS_HEADER + '\nexample.org\nother.org\n')

    def test_stop_hosts_403_persisted_and_new_collector_skips_entire_host(self):
        path = 'work/state/stopped.txt'
        c = self.make(self.routes(FakeResponse(status=403)), stop_hosts=path)
        self.assertEqual(c.collect_one('https://example.org/article')[1], 'host_stopped')
        data = (self.root / path).read_text('utf-8')
        self.assertEqual(data, collector.STOP_HOSTS_HEADER + '\nexample.org\n')
        restarted, client, resolver = self.restart({}, stop_hosts=path)
        self.assertEqual(restarted.collect_one('https://www.example.org/next?token=not-persisted')[1], 'host_stopped')
        self.assertEqual(client.calls, [])
        resolver.assert_not_called()
        self.assertNotIn('token', (self.root / path).read_text('utf-8'))

    def test_stop_hosts_all_existing_stop_categories_persist(self):
        cases = (
            {'https://example.org/robots.txt': robots(status=404)},
            {'https://example.org/robots.txt': robots(b'User-agent: *\nDisallow: /\n')},
            self.routes(FakeResponse(status=401)),
            self.routes(FakeResponse(status=429)),
            self.routes(FakeResponse(status=503)),
            self.routes(FakeResponse('<p>请确认您不是机器人</p>'.encode('utf-8'))),
        )
        for routes in cases:
            with self.subTest(routes=list(routes)):
                path = 'work/state/stopped.txt'
                c = self.make(routes, stop_hosts=path)
                self.assertNotEqual(c.collect_one('https://example.org/article')[1], 'saved')
                self.assertIn('example.org\n', (self.root / path).read_text('utf-8'))
                restarted, client, resolver = self.restart({}, stop_hosts=path)
                self.assertEqual(restarted.collect_one('https://example.org/article')[1], 'host_stopped')
                self.assertEqual(client.calls, [])
                resolver.assert_not_called()

    def test_stop_hosts_image_cdn_persists_independently(self):
        path = 'work/state/stopped.txt'
        body = with_images('<img src="https://cdn.example.org/diagram.png?not-stored=1">')
        routes = self.routes(FakeResponse(body))
        routes['https://cdn.example.org/robots.txt'] = robots(status=404)
        c = self.make(routes, stop_hosts=path, images=True)
        self.assertEqual(c.collect_one('https://example.org/article')[1], 'saved')
        self.assertEqual((self.root / path).read_text('utf-8'), collector.STOP_HOSTS_HEADER + '\ncdn.example.org\n')
        restarted, client, resolver = self.restart(self.routes(FakeResponse(body)), stop_hosts=path, images=True)
        self.assertEqual(restarted.collect_one('https://example.org/article')[1], 'saved')
        self.assertEqual(len(client.calls), 2)  # 新主题仍取正常正文；CDN 连 robots 都不请求。
        self.assertTrue(all(call.args[0] == 'example.org' for call in resolver.call_args_list))

    def test_stop_hosts_image_challenge_persists(self):
        path = 'work/state/stopped.txt'
        routes = self.routes(FakeResponse(with_images('<img src="https://cdn.example.org/1.png">')))
        routes['https://cdn.example.org/robots.txt'] = robots()
        routes['https://cdn.example.org/1.png'] = image_response('请验证你不是机器人'.encode('utf-8'))
        c = self.make(routes, stop_hosts=path, images=True)
        self.assertEqual(c.collect_one('https://example.org/article')[1], 'saved')
        self.assertEqual((self.root / path).read_text('utf-8'), collector.STOP_HOSTS_HEADER + '\ncdn.example.org\n')
        restarted, client, resolver = self.restart({}, stop_hosts=path)
        self.assertEqual(restarted.collect_one('https://www.cdn.example.org/a.png')[1], 'host_stopped')
        self.assertEqual(client.calls, [])
        resolver.assert_not_called()

    def test_stop_hosts_rejects_foreign_format_bad_hosts_or_encoding_without_overwrite(self):
        values = (b'', b'# another tool\nexample.org\n', b'\xff\xfe\x80',
                  *( (collector.STOP_HOSTS_HEADER + '\n' + host + '\n').encode('utf-8')
                     for host in ('https://example.org/path', 'user@example.org', 'example.org:443',
                                  'example.org/path', 'example.org?query=1', 'bad host.org', 'example.org.')))
        for data in values:
            with self.subTest(data=data[:20]):
                self.make({})
                path = self.root / 'work' / 'state' / 'stopped.txt'
                path.parent.mkdir(parents=True)
                path.write_bytes(data)
                with self.assertRaises(collector.Rejected):
                    self.restart({}, stop_hosts=path)
                self.assertEqual(path.read_bytes(), data)
                self.assertEqual(self.client.calls, [])

    def test_stop_hosts_rejects_outside_work_escape_or_non_txt(self):
        self.make({})
        for path in ('知识库/测试主题/本地阅读/stopped.txt', 'work/../inbox/stopped.txt',
                     '../outside/stopped.txt', 'work/stopped.json', str(Path(self.temp.name) / 'outside.txt')):
            with self.subTest(path=path), self.assertRaises(collector.Rejected):
                self.restart({}, stop_hosts=path)
        self.assertEqual(self.client.calls, [])

    def test_stop_hosts_rejects_linked_path_without_special_os_privilege(self):
        self.make({})
        linked = self.root / 'work' / 'escape'
        original = Path.is_symlink
        def is_link(path):
            return path == linked or original(path)
        # 只注入链接检测结果，不要求 Windows 创建真符号链接的权限。
        with patch.object(Path, 'is_symlink', new=is_link), self.assertRaises(collector.Rejected):
            self.restart({}, stop_hosts='work/escape/stopped.txt')
        self.assertEqual(self.client.calls, [])

    def test_stop_hosts_requires_ignored_work_without_modifying_ignore(self):
        for rules in ('', '/cache/\n', '/work/\n!/work/\n'):
            with self.subTest(rules=rules):
                self.make({})
                ignore = self.root / '.gitignore'
                ignore.write_text(rules, 'utf-8')
                with self.assertRaises(collector.Rejected):
                    self.restart({}, stop_hosts='work/state/stopped.txt')
                self.assertEqual(ignore.read_text('utf-8'), rules)
                self.assertEqual(self.client.calls, [])

    def test_stop_hosts_new_file_write_failure_does_not_start_network(self):
        original = Path.open
        def open_file(path, mode='r', *args, **kwargs):
            if path.name == 'stopped.txt' and mode == 'xb':
                raise PermissionError('synthetic-private-detail')
            return original(path, mode, *args, **kwargs)
        with patch.object(Path, 'open', new=open_file), self.assertRaises(collector.Rejected) as caught:
            self.make({}, stop_hosts='work/state/stopped.txt')
        self.assertEqual(caught.exception.status, 'stop_hosts_error')
        self.assertNotIn('synthetic-private-detail', caught.exception.reason)
        self.assertEqual(self.client.calls, [])

    def test_stop_hosts_update_write_failure_disables_every_host_and_preserves_file(self):
        path = 'work/state/stopped.txt'
        c = self.make(self.routes(FakeResponse(status=403)), stop_hosts=path)
        before = (self.root / path).read_bytes()
        with patch.object(collector.os, 'replace', side_effect=PermissionError('synthetic-private-detail')):
            self.assertEqual(c.collect_one('https://example.org/article')[1], 'stop_hosts_error')
        self.assertEqual((self.root / path).read_bytes(), before)
        self.assertTrue(c.network_disabled_reason)
        self.assertEqual(len(self.client.calls), 2)
        resolver = MagicMock(side_effect=AssertionError('must not resolve after failure'))
        c.resolver = resolver
        self.assertEqual(c.collect_one('https://other.org/article')[1], 'stop_hosts_error')
        self.assertEqual(len(self.client.calls), 2)
        resolver.assert_not_called()
        self.assertEqual(list((self.root / 'work').rglob('*.part')), [])
        self.assertNotIn('synthetic-private-detail', c.report().read_text('utf-8'))

    def test_stop_hosts_image_cdn_write_failure_propagates_and_disables_all_network(self):
        path = 'work/state/stopped.txt'
        routes = self.routes(FakeResponse(with_images('<img src="https://cdn.example.org/1.png">')))
        routes['https://cdn.example.org/robots.txt'] = robots(status=404)
        c = self.make(routes, stop_hosts=path, images=True)
        before = (self.root / path).read_bytes()
        with patch.object(collector.os, 'replace', side_effect=PermissionError('synthetic-private-detail')):
            self.assertEqual(c.collect_one('https://example.org/article')[1], 'stop_hosts_error')
        self.assertEqual(len(self.client.calls), 3)
        self.assertEqual(c.collect_one('https://other.org/article')[1], 'stop_hosts_error')
        self.assertEqual(len(self.client.calls), 3)
        self.assertEqual((self.root / path).read_bytes(), before)
        self.assertEqual(list(c.target.glob('*/原始响应.html')), [])

    def test_stop_hosts_replaced_foreign_file_is_not_overwritten_and_fails_closed(self):
        path = 'work/state/stopped.txt'
        c = self.make(self.routes(FakeResponse(status=429)), stop_hosts=path)
        (self.root / path).write_bytes(b'unrelated user file\n')
        self.assertEqual(c.collect_one('https://example.org/article')[1], 'stop_hosts_error')
        self.assertEqual((self.root / path).read_bytes(), b'unrelated user file\n')
        self.assertEqual(c.collect_one('https://other.org/article')[1], 'stop_hosts_error')
        self.assertEqual(len(self.client.calls), 2)

    def test_stop_hosts_size_and_disk_budget_fail_closed(self):
        path = 'work/state/stopped.txt'
        c = self.make({}, stop_hosts=path)
        original = (self.root / path).read_bytes()
        with patch.object(collector, 'FILE_LIMIT', len(original) + 1), self.assertRaises(collector.Rejected):
            c.stop_host('example.org', 'do not persist')
        self.assertEqual((self.root / path).read_bytes(), original)
        self.assertEqual(c.collect_one('https://other.org/a')[1], 'stop_hosts_error')
        self.assertEqual(self.client.calls, [])
        c = self.make({}, stop_hosts=path)
        c.budget.ensure = MagicMock(side_effect=collector.Rejected('disk_limit', 'fake disk full'))
        with self.assertRaises(collector.Rejected):
            c.stop_host('example.org', 'do not persist')
        self.assertEqual(c.collect_one('https://other.org/a')[1], 'stop_hosts_error')
        self.assertEqual(self.client.calls, [])

    def test_stop_hosts_large_input_read_is_bounded_and_never_networks(self):
        self.make({})
        path = self.root / 'work' / 'state' / 'stopped.txt'
        path.parent.mkdir(parents=True)
        data = (collector.STOP_HOSTS_HEADER + '\n#' + 'x' * 200).encode('utf-8')
        path.write_bytes(data)
        with patch.object(collector, 'FILE_LIMIT', 128), self.assertRaises(collector.Rejected) as caught:
            self.restart({}, stop_hosts=path)
        self.assertEqual(caught.exception.status, 'size_limit')
        self.assertEqual(path.read_bytes(), data)
        self.assertEqual(self.client.calls, [])

    def test_without_stop_hosts_argument_keeps_process_local_behavior(self):
        c = self.make(self.routes(FakeResponse(status=403)))
        self.assertEqual(c.collect_one('https://example.org/article')[1], 'host_stopped')
        self.assertFalse((self.root / 'work').exists())
        restarted, client, resolver = self.restart(self.routes(FakeResponse(status=403)))
        self.assertEqual(restarted.collect_one('https://example.org/article')[1], 'host_stopped')
        self.assertEqual(len(client.calls), 2)  # 未指定清单时没有跨实例停止记录。


if __name__ == '__main__':
    unittest.main()
