"""按 URL 清单保存公开文章的原始 HTML 响应体和静态 Markdown；只用标准库。

用法（在项目根目录）：
    python 工具/采集公开文章.py urls.txt --to 知识库/Web与应用安全/本地阅读/站点文章

清单为 UTF-8 文本，每行一个 URL，可留空行或以 # 开头写注释。默认仅 HTTPS；
--allow-http 才接受 HTTP，仍禁止 HTTPS 降级。--proxy 只在当前进程使用；未指定
时读取 HTTPS_PROXY/HTTP_PROXY（也接受小写）。代理仅支持 http:// CONNECT，
不在日志、报告或异常中输出代理配置。HTTPS 目标始终校验证书和原始域名。

单进程串行执行，每 host（含 www 变体）至少间隔 3 秒，遵循更慢的 robots
要求。robots.txt 必须取得 200 的纯文本并允许访问；取不到、禁止、403/429、
认证或验证挑战均停止该 host，不重试、不解验证码、不用 Cookie 或浏览器。
仅跟随同域名或恰好增删 www. 的重定向，每个新地址先校验公网 DNS 和 robots。
连接固定到已校验的公网 IP，包括代理 CONNECT 的目标，避免二次 DNS 解析。

输出路径强制为项目内 知识库/<主题...>/本地阅读/站点文章；在其中创建
.gitignore（忽略所有载荷）。许可一律待核实，全文不用于公开分发。原始 HTML
可能含脚本及远程资源，只作原件，不应直接在浏览器打开；工具不会执行它。
只认可 article 或常见站点正文标记，过短、站点壳和保守内容门禁命中均不保存。
门禁是词法筛选，不代替人工内容与许可复核；排除报告不含原文或命中片段。

每文件最多 5,000,000 字节；项目每次写入前重算总量，控制在 145 GB 内，
给 150 GB 硬上限留 5 GB。拒绝覆盖已有文章目录；中断留下的目录也不会覆盖。
文章目录采用正文 h1（否则页面 title，清理站点后缀，最多 80 字符）加短 hash，
旧 host+长 hash 目录仍识别为已存在，不建路径表。报告为 Markdown。

默认不下载图片。--images 只取选定正文明确 img 的 src（缺省时才用 data-original /
data-src），不读 srcset、不猜原图地址、不爬链接。允许独立图片 CDN，但每个
origin 单独检查 robots；图片重定向仍只允许图片初始 host / www 变体。
每篇最多尝试 30 个 img，本次进程所有图片响应体合计最多读取 100 MB。
只保存 MIME 与二进制签名相符的 JPEG/PNG/GIF/WebP 原始字节，不解析或执行
SVG/HTML，不下载附件。正文门禁先于任何图片请求及文章保存；图片未取原因、
实际 URL、取得时间、大小及校验值写进图片清单，仅成功原图替换为本地链接。
词法门禁只是辅助，不可代替人工内容筛选或许可审核。

可选 --stop-hosts work/<任务>/stopped-hosts.txt 持续保留停止的 host。清单只接受
本项目已忽略的 work 内普通 .txt 路径，不允许符号链接 / junction / 路径逃逸。
文件不存在时创建；已有文件首行必须为以下工具标记，之后每行一个 host，可写 # 注释：
    # PublicArticleResearchArchive stop-hosts v1
    example.org
host 不接受 URL、用户名、端口或查询串；统一小写及 www family，不进行 DNS 解析。
启动加载后不请求清单 host 的 DNS、robots 或正文。新增停止记录只写规范 host，
不写正文、代理、URL 或查询串；更新时移除旧注释。非工具格式不覆盖，读写失败
则本 Collector 禁止全部后续网络，CLI 返回 2；不带参数时维持进程内停止行为。
这不是跨进程并发锁：不共享 last-request 间隔，不同时运行访问同一 host 的采集；
多个主题应串行复用同一清单，不能靠换主题、www 或新进程绕过已遇到的挑战。
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import html
from html.parser import HTMLParser
import http.client
import ipaddress
import os
from pathlib import Path
import re
import shutil
import socket
import ssl
import time
import unicodedata
from urllib.parse import quote, unquote, urljoin, urlsplit, urlunsplit
from urllib.robotparser import RobotFileParser
import uuid
from datetime import datetime, timezone

from kb_extract_text import extract_text


FILE_LIMIT = 5_000_000
PROJECT_LIMIT = 150_000_000_000
WORKING_LIMIT = PROJECT_LIMIT - 5_000_000_000
ROBOTS_LIMIT = 256_000
IMAGE_COUNT_LIMIT = 30
IMAGE_TOTAL_LIMIT = 100_000_000
IMAGE_MEDIA = {'image/jpeg': 'jpg', 'image/png': 'png',
               'image/gif': 'gif', 'image/webp': 'webp'}
BOT = 'PublicArticleResearchArchive'
USER_AGENT = BOT + '/1.0 (offline research archiving; respects robots; no login)'
VOID = set('area base br col embed hr img input link meta param source track wbr'.split())
STOP_HOSTS_HEADER = '# PublicArticleResearchArchive stop-hosts v1'


class Rejected(Exception):
    """固定原因文字，不把响应体、网络异常或代理秘密带进报告。"""

    def __init__(self, status: str, reason: str):
        super().__init__(reason)
        self.status = status
        self.reason = reason


def family(host: str) -> str:
    return host[4:] if host.startswith('www.') else host


def public_dns(host: str, port: int) -> list[str]:
    return sorted({row[4][0] for row in socket.getaddrinfo(
        host, port, type=socket.SOCK_STREAM)})


def checked_url(url: str, resolver=public_dns, allow_http: bool = False) -> tuple[str, str]:
    """校验域名及全部解析结果，返回规范 URL 和本次连接固定使用的公网 IP。"""
    try:
        if any(ord(ch) < 33 or ord(ch) == 127 for ch in url) or '\\' in url:
            raise ValueError
        parts = urlsplit(url)
        if parts.scheme not in ({'https', 'http'} if allow_http else {'https'}):
            raise ValueError
        if parts.username is not None or parts.password is not None or not parts.hostname:
            raise ValueError
        host = parts.hostname.encode('idna').decode('ascii').lower()
        # IP 字面量也只允许公网地址；不接受 localhost、单标签或隐藏的尾点别名。
        try:
            literal = ipaddress.ip_address(host)
        except ValueError:
            literal = None
            if ('.' not in host or len(host) > 253 or not re.fullmatch(
                    r'[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?', host)
                    or any(not re.fullmatch(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?', label)
                           for label in host.split('.'))
                    or host.endswith(('.local', '.localhost', '.internal', '.test', '.invalid'))):
                raise ValueError
        port = parts.port or (443 if parts.scheme == 'https' else 80)
        if port != (443 if parts.scheme == 'https' else 80):
            raise ValueError
        addresses = [str(literal)] if literal else resolver(host, port)
        parsed_addresses = [ipaddress.ip_address(ip) for ip in addresses]
        if not parsed_addresses or any(
                not ip.is_global or ip.is_multicast or ip.is_reserved
                or ip.is_unspecified or ip.is_loopback or ip.is_link_local
                for ip in parsed_addresses):
            raise ValueError
        netloc = '[' + host + ']' if ':' in host else host
        # 片段不会发送；非 ASCII 路径按 UTF-8 百分号编码，已有转义保持不变。
        path = quote(parts.path or '/', safe="/%:@!$&'()*+,;=-._~")
        query = quote(parts.query, safe="/%?:@!$&'()*+,;=-._~")
        return urlunsplit((parts.scheme, netloc, path, query, '')), addresses[0]
    except (ValueError, UnicodeError, OSError):
        raise Rejected('url_rejected', '地址、端口或 DNS 不是允许的公网 HTTP(S) 地址') from None


class PinnedConnection(http.client.HTTPConnection):
    """对原域名发请求，但 socket 只连接预先检查的 IP；可经 HTTP CONNECT。"""

    def __init__(self, host, port, ip, secure, proxy, timeout):
        super().__init__(host, port, timeout=timeout)
        self.target_ip = ip
        self.secure = secure
        self.proxy = proxy

    def connect(self):
        endpoint = self.proxy[:2] if self.proxy else (self.target_ip, self.port)
        self.sock = socket.create_connection(endpoint, self.timeout)
        if self.proxy:
            # CONNECT 使用已经确认的公网 IP；不让代理另行解析文章域名。
            self._tunnel_host = self.target_ip
            self._tunnel_port = self.port
            self._tunnel_headers = {}
            if self.proxy[2]:
                self._tunnel_headers['Proxy-Authorization'] = self.proxy[2]
            self._tunnel()
        if self.secure:
            self.sock = ssl.create_default_context().wrap_socket(
                self.sock, server_hostname=self.host)


def parse_proxy(value: str | None):
    if not value:
        return None
    try:
        p = urlsplit(value)
        if (p.scheme != 'http' or not p.hostname or p.path not in ('', '/')
                or p.query or p.fragment or any(ord(c) < 32 for c in value)):
            raise ValueError
        auth = ''
        if p.username is not None:
            pair = unquote(p.username) + ':' + unquote(p.password or '')
            auth = 'Basic ' + base64.b64encode(pair.encode('utf-8')).decode('ascii')
        return p.hostname, p.port or 80, auth
    except (ValueError, UnicodeError):
        raise Rejected('proxy_invalid', '代理配置无效：只接受 HTTP CONNECT 代理') from None


class NetworkClient:
    def __init__(self, proxy: str | None = None, timeout: float = 25):
        # 不使用 CookieJar、浏览器、自动重定向或自动重试。
        self.timeout = timeout
        self.proxies = {}
        for scheme in ('https', 'http'):
            value = proxy if proxy is not None else (
                os.environ.get(scheme.upper() + '_PROXY') or os.environ.get(scheme + '_proxy'))
            self.proxies[scheme] = parse_proxy(value)

    def open(self, url: str, ip: str):
        p = urlsplit(url)
        conn = PinnedConnection(p.hostname, 443 if p.scheme == 'https' else 80,
                                ip, p.scheme == 'https', self.proxies[p.scheme], self.timeout)
        try:
            conn.request('GET', urlunsplit(('', '', p.path or '/', p.query, '')), headers={
                'User-Agent': USER_AGENT,
                'Accept': 'text/html, application/xhtml+xml, text/plain, image/png, image/jpeg, image/gif, image/webp',
                'Accept-Encoding': 'identity',
                'Connection': 'close',
            })
            response = conn.getresponse()
            # 同时关闭 response 与连接，保证验证失败时也释放 socket。
            return NetworkResponse(conn, response)
        except Exception:
            conn.close()
            raise


class NetworkResponse:
    def __init__(self, conn, response):
        self.conn = conn
        self.response = response
        self.status = response.status
        self.headers = response.headers

    def read(self, n):
        return self.response.read(n)

    def close(self):
        self.response.close()
        self.conn.close()


def bounded_read(response, limit: int, consume=None, remaining=None) -> bytes:
    headers = {key.lower(): value for key, value in response.headers.items()}
    if headers.get('content-encoding', 'identity').lower() not in ('', 'identity'):
        raise Rejected('encoding_rejected', '响应被压缩；本工具不解压网络响应')
    declared = headers.get('content-length')
    if declared is not None:
        try:
            if int(declared) < 0:
                raise ValueError
            if int(declared) > limit:
                raise Rejected('size_limit', '响应超过单文件大小限制')
        except ValueError:
            raise Rejected('invalid_response', 'Content-Length 无效') from None
    pieces = []
    size = 0
    while True:
        amount = min(64 * 1024, limit - size + 1)
        if remaining is not None:
            # 图片总量也计入被丢弃的错误响应；不为探测 EOF 多读超出总额的字节。
            amount = min(amount, remaining())
            if amount <= 0:
                if declared is not None and size == int(declared):
                    break
                raise Rejected('image_total_limit', '本次图片读取已达 100 MB 上限；停止图片读取')
        chunk = response.read(amount)
        if not chunk:
            break
        if consume is not None:
            consume(len(chunk))
        size += len(chunk)
        if size > limit:
            raise Rejected('size_limit', '响应超过流式读取上限')
        pieces.append(chunk)
    if declared is not None and size != int(declared):
        raise Rejected('invalid_response', '响应体长度与声明不一致')
    return b''.join(pieces)


def decode_html(data: bytes, content_type: str) -> str:
    match = re.search(r'charset\s*=\s*[\"\']?([\w.-]+)', content_type, re.I)
    if match is None:
        match = re.search(r'charset\s*=\s*[\"\']?([\w.-]+)',
                          data[:8192].decode('latin-1'), re.I)
    encodings = ([match.group(1)] if match else []) + ['utf-8-sig', 'gb18030', 'big5']
    for encoding in encodings:
        try:
            return data.decode(encoding)
        except (UnicodeError, LookupError):
            pass
    raise Rejected('decode_failed', '正文编码无法可靠解码')


def normalized(text: str) -> str:
    return ''.join(c for c in unicodedata.normalize('NFKC', html.unescape(text)).lower()
                   if unicodedata.category(c) != 'Cf')


# 只作整篇排除，不提取、展示或保存命中上下文；宁可多排除，交人工再审。
SENSITIVE = re.compile(
    r'密码分析|cryptanalysis|密码破解|破解.{0,20}(?:密码|密钥|签名|加密)|'
    r'(?:攻击|绕过|削弱).{0,16}(?:密码保护|加密保护|签名验证)|'
    r'(?<![a-z])(?:rsa|ecdlp|ecdh|ffdhe|ml-kem)(?![a-z])|'
    r'(?:jwt|json\s*web\s*token).{0,40}(?:伪造|forg|混淆|confusion|绕过|none)|'
    r'(?:伪造|forge).{0,24}(?:jwt|签名)|'
    r'(?:aes|sha-?\d*|椭圆曲线|离散对数|格密码).{0,40}(?:攻击|破解|弱点|分析|attack|break)|'
    r'(?:key|signature|password).{0,24}(?:crack|recover|forg)|'
    r'免杀|(?:规避|绕过).{0,24}(?:edr|杀软|安全检测|反病毒)|'
    r'(?:edr|antivirus|anti-virus).{0,24}(?:evasion|bypass)', re.I | re.S)


def challenge(raw: str, text: str, url: str) -> bool:
    value = normalized(raw + '\n' + text)
    return bool(re.search(
        r'cf-chl-|challenge-platform|just a moment|checking your browser|'
        r'verify (?:that )?you are human|access denied|captcha|人机验证|安全验证|'
        r'请输入验证码|滑动.{0,8}验证|登录后.{0,12}(?:阅读|查看)|'
        # 识别带明确确认/验证指令的中文壳；不把普通“机器人检测”术语当作挑战。
        r'请\s*(?:确认|验证)\s*(?:您|你)\s*(?:不是|并非|非)\s*(?:一个\s*)?机器人|'
        r'访问\s*(?:过于|太过|太)\s*频繁|'
        r'完成\s*验证\s*后\s*(?:再|方可|即可)?\s*继续\s*访问|'
        r'请先登录|sign in to (?:read|continue)|log in to (?:read|continue)|'
        r'type\s*=\s*[\"\']?password(?:[\"\'\s>]|$)', value, re.S)
        or re.search(r'/(?:login|signin|passport)(?:[/.?]|$)', urlsplit(url).path, re.I))


class ArticleParser(HTMLParser):
    """只选明确文章容器；全页提取只用于门禁，不作为文章保存的回退。"""

    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.stack = []
        self.active = []
        self.candidates = []
        self.images = 0

    def emit(self, value):
        for item in self.active:
            item[2].append(value)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        identity = attrs.get('id', '') or ''
        classes = set((attrs.get('class', '') or '').split())
        known = (identity in {'content_views', 'article_content', 'cnblogs_post_body'}
                 or identity.startswith('postmessage_')
                 or (tag in {'td', 'div'} and bool(classes & {'t_f', 'message', 'message-content'})))
        score = 2 if known else 1 if tag == 'article' else 0
        if score and len(self.candidates) + len(self.active) < 32:
            self.active.append([len(self.stack), score, []])
        self.emit(self.get_starttag_text())
        if tag == 'img' and self.active:
            self.images += 1
        if tag not in VOID:
            self.stack.append(tag)

    def handle_endtag(self, tag):
        self.emit('</' + tag + '>')
        if tag in self.stack:
            index = len(self.stack) - 1 - self.stack[::-1].index(tag)
            del self.stack[index:]
            keep = []
            for item in self.active:
                if item[0] >= len(self.stack):
                    self.candidates.append(item)
                else:
                    keep.append(item)
            self.active = keep

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.handle_endtag(tag)

    def handle_data(self, value):
        self.emit(value)

    def handle_entityref(self, value):
        self.emit('&' + value + ';')

    def handle_charref(self, value):
        self.emit('&#' + value + ';')

    def article(self) -> str:
        # 未闭合容器不能用剩余页面猜正文；相同分数取第一篇，避免存评论。
        if not self.candidates:
            raise Rejected('not_article', '未识别到闭合的文章正文容器')
        return ''.join(max(self.candidates, key=lambda item: item[1])[2])


class TitleParser(HTMLParser):
    def __init__(self, tag):
        super().__init__(convert_charrefs=True)
        self.tag, self.collecting, self.done = tag, False, False
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag == self.tag and not self.done:
            self.collecting = True

    def handle_endtag(self, tag):
        if tag == self.tag and self.collecting:
            self.collecting, self.done = False, True

    def handle_data(self, value):
        if self.collecting:
            self.parts.append(value)


def article_title(fragment: str, page: str) -> str:
    """只从已通过门禁的选定正文 h1 或页面 title 取名，不翻译或虚构中文标题。"""
    title = ''
    for tag, value in (('h1', fragment), ('title', page)):
        parser = TitleParser(tag)
        parser.feed(value)
        title = ' '.join(''.join(parser.parts).split())
        if title:
            break
    # 仅移除明确站点后缀，避免按任意短横线截断文章本身的题目。
    title = re.sub(r'\s*[-_|—–－]\s*(?:(?:.*?的博客\s*[-_|—–]\s*)?CSDN(?:博客|文库)?'
                   r'|(?:吾爱破解|52pojie)(?:论坛)?(?:\s*[-_|—–].*)?'
                   r'|(?:看雪|kanxue)(?:论坛|社区|学苑)?(?:.*)?)\s*$', '', title, flags=re.I)
    title = unicodedata.normalize('NFKC', title)
    title = ''.join(c for c in title if not unicodedata.category(c).startswith('C'))
    title = re.sub(r'[<>:"/\\|?*]+', ' ', title)
    title = re.sub(r'\s+', ' ', title).strip(' .')[:80].rstrip(' .')
    return title or '未提供文章标题'


class ImageParser(HTMLParser):
    """在已选定正文内把明确 img 转为临时文字标记，转换后只替换自己的标记。"""

    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.output, self.items, self.stack = [], [], []
        self.prefix = 'KBIMAGE' + uuid.uuid4().hex + 'X'

    def handle_starttag(self, tag, attrs):
        attrs = {key: value or '' for key, value in attrs}
        hidden = (tag in {'script', 'style', 'template', 'noscript', 'svg', 'iframe', 'head', 'nav', 'footer', 'canvas'}
                  or 'hidden' in attrs or attrs.get('aria-hidden', '').lower() == 'true'
                  or bool(re.search(r'(?:display\s*:\s*none|visibility\s*:\s*hidden)',
                                    attrs.get('style', ''), re.I)))
        skip = hidden or any(item[1] for item in self.stack)
        if tag == 'img' and not skip:
            source = attrs.get('src') or attrs.get('data-original') or attrs.get('data-src') or ''
            token = self.prefix + str(len(self.items)) + 'END'
            self.items.append({'source': source.strip(), 'alt': attrs.get('alt', ''), 'token': token})
            self.output.append(token)
        else:
            self.output.append(self.get_starttag_text())
        if tag not in VOID:
            self.stack.append((tag, skip))

    def handle_endtag(self, tag):
        self.output.append('</' + tag + '>')
        for index in range(len(self.stack) - 1, -1, -1):
            if self.stack[index][0] == tag:
                del self.stack[index:]
                break

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.handle_endtag(tag)

    def handle_data(self, value):
        self.output.append(value)

    def handle_entityref(self, value):
        self.output.append('&' + value + ';')

    def handle_charref(self, value):
        self.output.append('&#' + value + ';')


def image_extension(data: bytes, media: str) -> str:
    """核对类型与文件边界魔数；不调用图像解码器，不宣称图像内部完整性已验证。"""
    extension = IMAGE_MEDIA.get(media)
    matches = {
        'jpg': len(data) >= 5 and data.startswith(b'\xff\xd8\xff') and data.endswith(b'\xff\xd9'),
        'png': len(data) >= 45 and data.startswith(b'\x89PNG\r\n\x1a\n')
               and data[8:16] == b'\x00\x00\x00\rIHDR' and data[-8:-4] == b'IEND',
        'gif': len(data) >= 14 and data[:6] in (b'GIF87a', b'GIF89a') and data.endswith(b';'),
        'webp': len(data) >= 20 and data[:4] == b'RIFF' and data[8:12] == b'WEBP'
                and data[12:16] in (b'VP8 ', b'VP8L', b'VP8X')
                and int.from_bytes(data[4:8], 'little') + 8 == len(data),
    }
    if not extension or not matches.get(extension):
        raise Rejected('image_signature', '图片 MIME 与 JPEG/PNG/GIF/WebP 二进制签名不符；未保存')
    return extension


def tree_bytes(root: Path) -> int:
    total = 0
    def failed(error):
        raise error
    for parent, dirs, files in os.walk(root, onerror=failed, followlinks=False):
        for name in files:
            total += (Path(parent) / name).stat().st_size
    return total


class Budget:
    def __init__(self, root: Path, usage=tree_bytes, free=None):
        self.root = root
        self.usage = usage
        self.free = free or (lambda path: shutil.disk_usage(path).free)

    def ensure(self, extra: int):
        if extra < 0 or self.usage(self.root) + extra > WORKING_LIMIT:
            raise Rejected('disk_limit', '项目总量将超过 145 GB 工作上限（150 GB 硬上限）')
        if self.free(self.root) < extra + 5_000_000_000:
            raise Rejected('disk_limit', '磁盘可用空间不足，须保留 5 GB 处理空间')


def destination(root: Path, target: str | Path) -> Path:
    root = root.resolve()
    candidate = Path(target)
    candidate = candidate if candidate.is_absolute() else root / candidate
    try:
        # 原路径中的符号链接也拒绝，不能借本地阅读别名写到公开目录。
        relative = candidate.absolute().relative_to(root)
        cursor = root
        for part in relative.parts:
            cursor = cursor / part
            if part in {'.', '..'} or cursor.is_symlink():
                raise ValueError
        resolved = candidate.resolve()
        parts = resolved.relative_to(root).parts
        if (len(parts) < 4 or parts[0] != '知识库'
                or parts[-2:] != ('本地阅读', '站点文章')
                or '本地阅读' in parts[1:-2]):
            raise ValueError
        return resolved
    except ValueError:
        raise Rejected('destination_rejected',
                       '--to 必须是项目内 知识库/<主题...>/本地阅读/站点文章，且不能经符号链接') from None


def md_cell(value) -> str:
    return str(value).replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;').replace(
        '|', '&#124;').replace('\r', ' ').replace('\n', ' ').replace('`', '&#96;').replace(
        '\\', '&#92;').replace('[', '&#91;').replace(']', '&#93;').replace('!', '&#33;')


def stop_host_key(value: str) -> str:
    """纯语法校验，不解析 DNS；清单只有 host，不接受 URL 或 host:port。"""
    try:
        if (not value or any(c.isspace() or ord(c) < 32 for c in value)
                or any(c in value for c in '/\\@?#%[]')):
            raise ValueError
        if ':' in value:
            # IPv6 host 本身可以含冒号；host:port 或 [IPv6]:port 不属于单独 host。
            return str(ipaddress.IPv6Address(value))
        host = value.encode('idna').decode('ascii').lower()
        if (len(host) > 253 or '.' not in host
                or any(not re.fullmatch(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?', label)
                       for label in host.split('.'))):
            raise ValueError
        # 停止清单会重复读写，归一必须幂等；连续 www 前缀也保守归入同组。
        while host.startswith('www.') and '.' in host[4:]:
            host = family(host)
        return host
    except (ValueError, UnicodeError):
        raise Rejected('stop_hosts_invalid', '停止清单只接受无用户名、端口和路径的有效 host') from None


def stop_hosts_path(root: Path, value: str | Path) -> Path:
    """只允许已忽略 work 下的普通文本；读写前均复查，未知忽略规则保守拒绝。"""
    try:
        path = Path(value)
        path = path if path.is_absolute() else root / path
        relative = path.absolute().relative_to(root)
        if (len(relative.parts) < 2 or relative.parts[0] != 'work'
                or path.suffix.lower() != '.txt'):
            raise ValueError
        cursor = root
        for part in relative.parts:
            cursor = cursor / part
            if (part in {'.', '..'} or ':' in part or cursor.is_symlink()
                    or getattr(cursor, 'is_junction', lambda: False)()):
                raise ValueError
        if path.resolve() != path.absolute() or (path.exists() and not path.is_file()):
            raise ValueError
        # 不调用 Git，也不猜完整 gitignore 语法：仅接受项目既有 /work/ 规则，
        # 若其后出现否定规则则拒绝，交人工确认，不尝试绕过忽略边界。
        with (root / '.gitignore').open('rb') as source:
            data = source.read(FILE_LIMIT + 1)
        if len(data) > FILE_LIMIT:
            raise ValueError
        rules = [line.strip() for line in data.decode('utf-8-sig').splitlines()
                 if line.strip() and not line.lstrip().startswith('#')]
        index = max((i for i, line in enumerate(rules) if line == '/work/'), default=-1)
        if index < 0 or any(line.startswith('!') for line in rules[index + 1:]):
            raise ValueError
        return path.absolute()
    except (ValueError, UnicodeError, OSError):
        raise Rejected('stop_hosts_path', '停止清单必须是本项目已忽略 work 下非链接、无逃逸的普通 .txt 路径') from None


def read_stop_hosts(path: Path) -> set[str]:
    """有固定首行的 UTF-8 文本；每次限量读取，不把无效行带进异常或报告。"""
    try:
        with path.open('rb') as source:
            data = source.read(FILE_LIMIT + 1)
        if len(data) > FILE_LIMIT:
            raise Rejected('size_limit', '停止清单超过单文件 5 MB 上限')
        lines = data.decode('utf-8-sig').splitlines()
        if not lines or lines[0] != STOP_HOSTS_HEADER:
            raise Rejected('stop_hosts_format', '停止清单缺少本工具固定首行；未覆盖已有文件')
        hosts = set()
        for line in lines[1:]:
            value = line.split('#', 1)[0].strip()
            if value:
                hosts.add(stop_host_key(value))
        return hosts
    except (OSError, UnicodeError):
        raise Rejected('stop_hosts_error', '停止清单无法读取为 UTF-8 文本；未开始网络请求') from None


class Collector:
    def __init__(self, root: Path, target: str | Path, client=None, resolver=public_dns,
                 interval: float = 3, allow_http: bool = False, clock=time.monotonic,
                 sleep=time.sleep, budget=None, images: bool = False, stop_hosts: str | Path | None = None):
        if not interval >= 3 or interval == float('inf'):
            raise Rejected('interval_rejected', '请求间隔必须是至少 3 秒的有限数值')
        self.root = root.resolve()
        self.target = destination(self.root, target)
        self.client = client if client is not None else NetworkClient()
        self.resolver = resolver
        self.interval = interval
        self.allow_http = allow_http
        self.clock, self.sleep = clock, sleep
        self.budget = budget if budget is not None else Budget(self.root)
        self.stopped = {}
        self.robots = {}
        self.last = {}
        self.delays = {}
        self.rows = []
        self.images = images
        self.image_bytes = 0
        self.image_summary = {}
        self.stop_hosts_file = None
        self.network_disabled_reason = ''
        if stop_hosts is not None:
            self.stop_hosts_file = stop_hosts_path(self.root, stop_hosts)
            if not self.stop_hosts_file.exists():
                data = (STOP_HOSTS_HEADER + '\n').encode('utf-8')
                self.budget.ensure(len(data))
                try:
                    self.stop_hosts_file.parent.mkdir(parents=True, exist_ok=True)
                    stop_hosts_path(self.root, self.stop_hosts_file)
                    with self.stop_hosts_file.open('xb') as output:
                        output.write(data)
                        output.flush()
                        os.fsync(output.fileno())
                except OSError:
                    raise Rejected('stop_hosts_error', '停止清单创建失败；未开始网络请求') from None
            self.stopped.update({host: '停止清单已禁用该 host；未发起网络请求'
                                 for host in read_stop_hosts(self.stop_hosts_file)})

    def ensure_network(self, url: str):
        """在 DNS / robots / HTTP 前检查；持久化失败是整实例不可自动恢复的停止。"""
        if self.network_disabled_reason:
            raise Rejected('stop_hosts_error', self.network_disabled_reason)
        try:
            host = urlsplit(url).hostname
            host = stop_host_key(host) if host else ''
        except (Rejected, ValueError, UnicodeError):
            return  # 非法地址交给 checked_url 原有门禁处理。
        if host in self.stopped:
            raise Rejected('host_stopped', self.stopped[host])

    def stop_host(self, host: str, reason: str):
        """所有原有停止点共用；只持久化 host，任何保存失败后禁止全部后续网络。"""
        host = stop_host_key(host)
        self.stopped[host] = reason
        if self.stop_hosts_file is None:
            return
        if self.network_disabled_reason:
            raise Rejected('stop_hosts_error', self.network_disabled_reason)
        temporary = None
        try:
            path = stop_hosts_path(self.root, self.stop_hosts_file)
            # 重新核对工具格式，并保留其他串行使用者或人工预置的有效停止项。
            persisted = read_stop_hosts(path)
            for saved in persisted:
                self.stopped.setdefault(saved, '停止清单已禁用该 host；未发起网络请求')
            data = (STOP_HOSTS_HEADER + '\n' + '\n'.join(sorted(self.stopped)) + '\n').encode('utf-8')
            if len(data) > FILE_LIMIT:
                raise Rejected('size_limit', '停止清单超过单文件 5 MB 上限')
            # 原文件仍在时先计入完整临时副本，替换失败不能截断原停止清单。
            self.budget.ensure(len(data))
            temporary = path.with_name('.stop-hosts-' + uuid.uuid4().hex + '.part')
            with temporary.open('xb') as output:
                output.write(data)
                output.flush()
                os.fsync(output.fileno())
            stop_hosts_path(self.root, path)
            os.replace(temporary, path)
        except (Rejected, OSError, UnicodeError):
            self.network_disabled_reason = '停止清单读取或写入失败；本 Collector 已禁止全部网络，修复后重新启动'
            raise Rejected('stop_hosts_error', self.network_disabled_reason) from None
        finally:
            if temporary is not None:
                try:
                    temporary.unlink(missing_ok=True)
                except OSError:
                    pass  # 仅本工具临时文件；清理失败不恢复任何网络。

    def prepare(self):
        self.budget.ensure(1024)
        self.target.mkdir(parents=True, exist_ok=True)
        ignore = self.target / '.gitignore'
        if ignore.exists():
            if ignore.is_symlink() or ignore.read_bytes() != b'*\n!.gitignore\n':
                raise Rejected('ignore_conflict', '目标 .gitignore 不是工具生成的忽略规则；未覆盖')
        else:
            with ignore.open('xb') as output:
                output.write(b'*\n!.gitignore\n')

    def validate(self, url):
        self.ensure_network(url)
        return checked_url(url, self.resolver, self.allow_http)

    def request(self, url: str, ip: str, limit: int, robots: bool = False, image: bool = False):
        self.ensure_network(url)
        host = stop_host_key(urlsplit(url).hostname)
        delay = max(self.interval, self.delays.get(host, 0))
        wait = self.last.get(host, -float('inf')) + delay - self.clock()
        if wait > 0:
            self.sleep(wait)
        self.last[host] = self.clock()
        response = None
        try:
            response = self.client.open(url, ip)
            status, headers = response.status, dict(response.headers.items())
            # 统一为小写，mock 与真实 HTTPMessage 均采用同一规则。
            headers = {key.lower(): value for key, value in headers.items()}
            if status in {401, 403, 429}:
                self.stop_host(host, f'HTTP {status}，本批不再访问该 host')
                raise Rejected('host_stopped', self.stopped[host])
            if 300 <= status < 400:
                return status, headers, b''
            if status != 200:
                # 不读取错误响应中的验证壳；保守停止该 host，避免继续碰挑战页。
                self.stop_host(host, f'HTTP {status} 非成功响应，本批停止该 host')
                raise Rejected('http_error', f'HTTP {status}，未保存响应正文')
            media = headers.get('content-type', '').split(';')[0].strip().lower()
            allowed = set(IMAGE_MEDIA) if image else {'text/plain'} if robots else {'text/html', 'application/xhtml+xml'}
            if media not in allowed:
                if image and media in {'text/html', 'application/xhtml+xml'}:
                    self.stop_host(host, '图片地址返回 HTML，按登录或验证挑战停止该 host')
                    raise Rejected('challenge', '图片地址返回 HTML，未读取和保存验证壳')
                if image:
                    raise Rejected('image_type', '图片类型未知或不受支持（含 SVG）；未读取正文')
                raise Rejected('not_html' if not robots else 'robots_unavailable',
                               '响应类型不是所需的文章 HTML / robots 纯文本；未读取正文')
            data = bounded_read(response, limit, self.consume_image if image else None,
                                (lambda: IMAGE_TOTAL_LIMIT - self.image_bytes) if image else None)
            return status, headers, data
        except Rejected:
            raise
        except (OSError, http.client.HTTPException, ValueError):
            raise Rejected('network_error', '网络连接、TLS 或响应读取失败（未输出底层异常）') from None
        finally:
            if response is not None:
                response.close()

    def robots_for(self, url: str):
        self.ensure_network(url)
        p = urlsplit(url)
        origin = p.scheme + '://' + p.netloc
        host = stop_host_key(p.hostname)
        if origin not in self.robots:
            try:
                robot_url, ip = self.validate(origin + '/robots.txt')
                status, headers, data = self.request(robot_url, ip, ROBOTS_LIMIT, robots=True)
                if status != 200 or headers.get('content-type', '').split(';')[0].strip().lower() != 'text/plain':
                    raise Rejected('robots_unavailable', 'robots.txt 未返回 200 纯文本；不跟随 robots 重定向')
                text = data.decode('utf-8-sig')
                if challenge(text, text, robot_url) or '<html' in text.lower():
                    raise Rejected('robots_unavailable', 'robots.txt 是验证页或 HTML，停止该 host')
                lines = text.splitlines()
                directives = [line.split('#', 1)[0].strip() for line in lines]
                if any(directives) and not any(re.match(r'user-agent\s*:', line, re.I) for line in directives):
                    raise Rejected('robots_unavailable', 'robots.txt 缺少可识别的 User-agent 规则')
                robot = RobotFileParser(robot_url)
                robot.parse(lines)
                self.robots[origin] = robot
                delay = robot.crawl_delay(BOT) or 0
                rate = robot.request_rate(BOT)
                if rate and rate.requests > 0:
                    delay = max(delay, rate.seconds / rate.requests)
                self.delays[host] = max(self.delays.get(host, 0), delay)
            except (Rejected, UnicodeError) as error:
                if self.network_disabled_reason:
                    raise
                reason = error.reason if isinstance(error, Rejected) else 'robots.txt 不是 UTF-8 纯文本'
                self.stop_host(host, reason)
                raise Rejected('robots_unavailable', reason) from None
        robot = self.robots[origin]
        if not robot.can_fetch(BOT, url):
            self.stop_host(host, 'robots.txt 禁止该地址，本批停止该 host')
            raise Rejected('robots_denied', self.stopped[host])

    def consume_image(self, size: int):
        self.image_bytes += size

    def fetch(self, url: str, image: bool = False):
        url, ip = self.validate(url)
        for step in range(6):
            if image and self.image_bytes >= IMAGE_TOTAL_LIMIT:
                raise Rejected('image_total_limit', '本次图片读取已达 100 MB 上限')
            self.robots_for(url)
            # robots 请求后重新检查 DNS 并固定 IP；不使用重定向自动处理器。
            url, ip = self.validate(url)
            status, headers, data = self.request(url, ip, FILE_LIMIT, image=image)
            if status == 200:
                return url, headers, data
            if status not in {301, 302, 303, 307, 308} or not headers.get('location'):
                raise Rejected('redirect_rejected', '不是允许的文章重定向')
            next_url, unused_ip = self.validate(urljoin(url, headers['location']))
            old, new = urlsplit(url), urlsplit(next_url)
            if (family(old.hostname) != family(new.hostname)
                    or (old.scheme == 'https' and new.scheme != 'https')):
                raise Rejected('redirect_rejected', '重定向越过同 host / www 变体边界或发生 HTTPS 降级')
            url = next_url
        raise Rejected('redirect_rejected', '重定向次数超过 5 次')

    def get_images(self, items: list, final: str, text: str, files: dict):
        """仅由 save 在全文门禁后调用；失败保留占位，不把远端图片嵌入转换稿。"""
        rows = []
        cache = {}
        acquired_count = 0
        for index, item in enumerate(items):
            source, actual, obtained, digest, size, local = item['source'], '', '', '', '', ''
            try:
                if not self.images:
                    raise Rejected('images_disabled', '未启用 --images')
                if index >= IMAGE_COUNT_LIMIT:
                    raise Rejected('image_count_limit', '超过每篇 30 个 img 的尝试上限')
                if not source:
                    raise Rejected('image_source', 'img 缺少明确 src / data-original / data-src；不猜 srcset')
                # 不采用页面 base，不分析脚本，不把链接 href 当作原图地址。
                source = urljoin(final, source)
                source, unused_ip = self.validate(source)
                if source in cache:
                    actual, obtained, digest, size, local = cache[source]
                else:
                    self.budget.ensure(sum(map(len, files.values())) + 2 * FILE_LIMIT + ROBOTS_LIMIT)
                    actual, headers, image_data = self.fetch(source, image=True)
                    obtained = datetime.now(timezone.utc).isoformat(timespec='seconds')
                    media = headers.get('content-type', '').split(';')[0].strip().lower()
                    try:
                        extension = image_extension(image_data, media)
                    except Rejected:
                        # 假图片 MIME 下的文本挑战也停止 host；从不执行或保存文本响应。
                        prefix = image_data[:8192].decode('utf-8', errors='replace')
                        if challenge(prefix, '', actual):
                            self.stop_host(urlsplit(actual).hostname, '图片响应是验证挑战，停止该 host')
                            raise Rejected('challenge', '图片响应是验证挑战，未保存') from None
                        raise
                    digest, size = hashlib.sha256(image_data).hexdigest(), len(image_data)
                    local = f'图{index + 1:03d}-{digest[:12]}.{extension}'
                    self.budget.ensure(sum(map(len, files.values())) + size)
                    files[local] = image_data
                    cache[source] = (actual, obtained, digest, size, local)
                acquired_count += 1
                state = '已取得；' + local
                alt = re.sub(r'[\\\[\]<>`!\r\n]', ' ', item['alt']).strip() or f'原图 {index + 1}'
                replacement = f'![{alt}]({local})'
            except Rejected as error:
                if self.network_disabled_reason:
                    raise
                state = error.status + '：' + error.reason
                replacement = f'[缺图 {index + 1}：{error.reason}]'
            rows.append((index + 1, source or '未提供', actual or '未取得', obtained or '未取得',
                         digest or '未取得', size if size != '' else '未取得', state))
            text = text.replace(item['token'], replacement)
        listing = ('# 正文图片来源清单\n\n'
                   f'图片模式：{"启用 --images" if self.images else "默认不下载"}。'
                   f'正文明确 img {len(items)} 项，已取得 {acquired_count} 项，缺图 {len(items) - acquired_count} 项。\n\n'
                   '仅保存正文明确地址返回的原始字节；不猜更高分辨率、不爬链接、不执行 SVG/HTML。'
                   'MIME 与签名检查不等于图像内部完整性验证；未做 OCR 或人工图文筛选。\n'
                   '每篇最多尝试 30 个 img，每进程图片响应体读取总额 100 MB（含丢弃响应）。'
                   '未取得项时间表示未取得，非抓取成功；HTTP 错误不留响应体。\n\n'
                   '| 正文次序 | 明确地址 | 实际响应 URL | 响应取得时间 UTC | SHA-256 | 字节 | 结果或未取原因 |\n'
                   '| --- | --- | --- | --- | --- | --- | --- |\n' +
                   '\n'.join('| ' + ' | '.join(md_cell(cell) for cell in row) + ' |' for row in rows) + '\n')
        files['图片来源.md'] = listing.encode('utf-8')
        return text, acquired_count

    def save(self, source: str, final: str, headers: dict, data: bytes):
        content_type = headers.get('content-type', '')
        if content_type.split(';')[0].strip().lower() not in {'text/html', 'application/xhtml+xml'}:
            raise Rejected('not_html', '不是文章 HTML；不下载附件或二进制文件')
        raw = decode_html(data, content_type)
        page = extract_text(data, 'page.html', content_type)
        if challenge(raw, page['text'], final):
            self.stop_host(urlsplit(final).hostname, '识别到登录或验证挑战，停止该 host')
            raise Rejected('challenge', '识别到登录或验证挑战，未保存页面')
        if SENSITIVE.search(normalized(raw + '\n' + page['text'])):
            raise Rejected('excluded_content', '保守内容门禁排除整篇；未保存原文和片段')
        parser = ArticleParser()
        try:
            parser.feed(raw)
            parser.close()
            fragment = parser.article()
            article = extract_text(fragment.encode('utf-8'), 'article.html', 'text/html; charset=utf-8')
        except (ValueError, RecursionError):
            raise Rejected('not_article', '正文 HTML 结构无法可靠静态转换') from None
        text = article['text'].strip()
        if len(re.findall(r'[\w\u4e00-\u9fff]', text)) < 300:
            raise Rejected('too_short', '可读正文不足 300 个文字或数字；不把站点壳当全文')
        digest = hashlib.sha256(data).hexdigest()
        acquired = datetime.now(timezone.utc).isoformat(timespec='seconds')
        host = urlsplit(final).hostname
        key = hashlib.sha256(source.encode('utf-8')).hexdigest()
        directory = self.target / (article_title(fragment, raw) + '-' + key[:12])
        if directory.exists():
            raise Rejected('exists', '文章目录已存在（含中断残留），未覆盖')
        # 门禁、文章容器与最短正文均通过后，才枚举选定正文 img 并按需访问图片。
        images = ImageParser()
        images.feed(fragment)
        images.close()
        marked = extract_text(''.join(images.output).encode('utf-8'), 'article.html', 'text/html; charset=utf-8')
        files = {'原始响应.html': data}
        text, image_count = self.get_images(images.items, final, marked['text'].strip(), files)
        image_status = f'正文 img {len(images.items)} 项，已取得 {image_count} 项，缺图 {len(images.items) - image_count} 项'
        note = ('\n\n---\n\n## 本库格式转换说明与出处\n\n'
                f'- 原始地址：<{source}>\n- 实际响应地址：<{final}>\n'
                f'- 取得时间：{acquired}\n- 发布者：{host}；作者与上游版本待核实。\n'
                '- 许可：待核实；仅本地阅读，不公开分发全文。\n'
                '- 原文：[原始响应.html](原始响应.html)，只保存 HTTP 响应体原字节，不含响应头。\n'
                f'- 原始响应 SHA-256：`{digest}`\n'
                '- 转换：使用 kb_extract_text 静态选取文章容器；不执行页面代码。\n'
                f'- 图件：{image_status}；详见[图片来源清单](图片来源.md)。未下载附件，不声称图文完整。\n'
                '- 内容门禁只是辅助，不可代替人工内容筛选或许可审核；图中文字未经筛选。\n'
                '- 原 HTML 可能含脚本或远程资源，只作原件，勿直接在浏览器打开。\n'
                '- HTTP 信息及转换稿校验值：[来源说明.md](来源说明.md)。\n')
        markdown = (text + note).encode('utf-8')
        warnings = list(dict.fromkeys(page['warnings'] + article['warnings'] + marked['warnings']))
        metadata = ('# 来源与归档状态\n\n'
                    f'- 输入地址：<{source}>\n- 实际响应地址：<{final}>\n'
                    f'- 取得时间：{acquired}\n- HTTP 状态：200\n'
                    f'- Content-Type：{md_cell(content_type)}\n'
                    f'- HTTP Date：{md_cell(headers.get("date", "未提供"))}\n'
                    f'- Last-Modified：{md_cell(headers.get("last-modified", "未提供"))}\n'
                    f'- ETag：{md_cell(headers.get("etag", "未提供"))}\n'
                    '- 作者、发布日期、上游版本与许可：待核实。HTTP 日期不等同发表日期。\n'
                    f'- 原文 SHA-256：`{digest}`\n'
                    f'- 输入 URL SHA-256：`{key}`（目录只用前 12 位，不建立路径表）。\n'
                    f'- 转换稿 SHA-256：`{hashlib.sha256(markdown).hexdigest()}`\n'
                    f'- 图件：{image_status}；[实际地址、时间、校验值与缺图原因](图片来源.md)。\n'
                    '- 产物：[原始 HTML 响应体](原始响应.html)、[静态转换稿](正文.md)。\n'
                    '- 许可核实前不公开分发；本目录由 .gitignore 忽略。\n\n'
                    '## 转换警告\n\n' + ('\n'.join('- ' + md_cell(w) for w in warnings)
                                              if warnings else '- 无转换器警告；未做人工逐字核对。') + '\n')
        files.update({'正文.md': markdown, '来源说明.md': metadata.encode('utf-8')})
        if any(len(value) > FILE_LIMIT for value in files.values()):
            raise Rejected('size_limit', '原文、转换稿或来源说明超过单文件 5 MB 上限')
        self.budget.ensure(sum(map(len, files.values())))
        try:
            directory.mkdir()
        except FileExistsError:
            raise Rejected('exists', '文章目录已存在（含中断残留），未覆盖') from None
        created = []
        try:
            for name, value in files.items():
                with (directory / name).open('xb') as output:
                    created.append(directory / name)
                    output.write(value)
        except OSError:
            # 只清除本次成功独占创建的文件，不触碰已有目录或别人的载荷。
            for path in created:
                path.unlink(missing_ok=True)
            try:
                directory.rmdir()
            except OSError:
                pass
            raise Rejected('write_failed', '写入失败；本次未完成的文件已尝试清理') from None
        self.image_summary[directory.name] = image_status
        return directory.name

    def collect_one(self, source: str):
        try:
            self.ensure_network(source)
            self.budget.ensure(2 * FILE_LIMIT + ROBOTS_LIMIT)
            canonical, unused_ip = self.validate(source)
            key = hashlib.sha256(canonical.encode('utf-8')).hexdigest()
            if any(self.target.glob('*-' + key)) or any(self.target.glob('*-' + key[:12])):
                raise Rejected('exists', '文章目录已存在（含中断残留），未覆盖且不重新请求')
            final, headers, data = self.fetch(canonical)
            path = self.save(canonical, final, headers, data)
            row = (source, 'saved', path)
        except Rejected as error:
            row = (source, error.status, error.reason)
        except (OSError, RecursionError, ValueError):
            row = (source, 'local_error', '本地读写或转换失败；未输出原文或底层异常')
        self.rows.append(row)
        return row

    def report(self) -> Path:
        report = ('# 公开文章采集报告\n\n'
                  f'生成时间：{datetime.now(timezone.utc).isoformat(timespec="seconds")}\n\n'
                  'saved 只表示原始 HTML 响应体和静态文字稿已保存，图片可以缺失；许可待核，附件未采集。\n'
                  f'图片模式：{"--images" if self.images else "默认不下载"}；本进程已读取图片响应体 {self.image_bytes} 字节（含丢弃响应）。\n'
                  '403、429、认证、验证挑战或 robots 失败后，本批不再请求同 host / www 变体。\n'
                  '排除项不含正文、标题、门禁命中片段或网络异常；常规失败不阻塞其他 host，停止清单故障会禁止全部后续网络。\n'
                  f'停止清单：{"启用" if self.stop_hosts_file else "未启用"}；全部网络禁用：{"是" if self.network_disabled_reason else "否"}。\n\n'
                  '| 输入 URL | 状态 | 本地目录或原因 |\n| --- | --- | --- |\n' +
                  '\n'.join('| ' + ' | '.join(md_cell(cell) for cell in row) + ' |'
                            for row in self.rows) + '\n\n## 已保存文章的图件状态\n\n' +
                  '\n'.join('- ' + md_cell(name) + '：' + status
                            for name, status in self.image_summary.items()) + '\n').encode('utf-8')
        if len(report) > FILE_LIMIT:
            raise Rejected('size_limit', '报告超过 5 MB；请缩小 URL 清单')
        self.budget.ensure(len(report))
        path = self.target / ('采集报告-' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
                              + '-' + uuid.uuid4().hex[:12] + '.md')
        with path.open('xb') as output:
            output.write(report)
        return path


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('urls', type=Path, help='UTF-8 每行一个 URL 的 txt 清单，最多 5 MB / 10000 行')
    parser.add_argument('--to', required=True, help='知识库/<主题...>/本地阅读/站点文章')
    parser.add_argument('--proxy', help='可选 HTTP CONNECT 代理；默认读取 HTTP_PROXY/HTTPS_PROXY，不记录实际值')
    parser.add_argument('--interval', type=float, default=3, help='每 host 最小间隔秒数，必须 >= 3（默认 3）')
    parser.add_argument('--allow-http', action='store_true', help='显式允许 HTTP 地址；仍禁止 HTTPS 降级')
    parser.add_argument('--images', action='store_true', help='只取正文明确 img，最多 30 项/篇、100 MB/进程；独立检查图片 CDN robots')
    parser.add_argument('--stop-hosts', type=Path, help='可选 work 内工具格式 UTF-8 host 停止清单；跨批次保留停止，不是并发锁')
    args = parser.parse_args(argv)
    try:
        root = Path(__file__).resolve().parents[1]
        with args.urls.open('rb') as source:
            data = source.read(FILE_LIMIT + 1)
        if len(data) > FILE_LIMIT:
            raise Rejected('input_limit', 'URL 清单超过 5 MB')
        urls = [line.strip() for line in data.decode('utf-8-sig').splitlines()
                if line.strip() and not line.lstrip().startswith('#')]
        if not urls or len(urls) > 10000:
            raise Rejected('input_limit', 'URL 清单须含 1 至 10000 个 URL')
        collector = Collector(root, args.to, client=NetworkClient(args.proxy),
                              interval=args.interval, allow_http=args.allow_http, images=args.images,
                              stop_hosts=args.stop_hosts)
        collector.prepare()
        for url in urls:
            collector.collect_one(url)
        report = collector.report()
        saved = sum(row[1] == 'saved' for row in collector.rows)
        print(f'已保存 {saved}/{len(urls)} 篇文字稿；许可待核，图片取得与缺失情况见报告及各篇图片来源.md。')
        print('报告：' + str(report.relative_to(root)))
        if collector.network_disabled_reason:
            print('未完成：' + collector.network_disabled_reason)
            return 2
        return 0 if saved == len(urls) else 1
    except (Rejected, OSError, UnicodeError) as error:
        print('未完成：' + (error.reason if isinstance(error, Rejected) else '输入或本地读写失败'))
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
