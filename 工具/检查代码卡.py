#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""只读检查 R-C2X 代码卡与交付状态（Python 3.11+，仅标准库）。

例：
    python -B 工具/检查代码卡.py
    python -B 工具/检查代码卡.py --strict-size 知识库/网络流量/控制通道与远程任务/代码卡/beacon/HTTP轮询WinHTTP.md
    python -B 工具/检查代码卡.py --no-sync 路径1 路径2

检查项与 项目文档/代码卡组装/交付验收清单.md（R-C2X-D19）逐条对应：
目标路径存在、卡头 7 字段与分隔符、代码块前后说明与条件行、构建：/校验：、
收尾四节、占位符格式、无真实地址或令牌、证据标签合法、README 与认领状态同步、
相对链接可打开。脚本只读文件，不联网、不改文件、不执行卡片内的代码或命令。
输出中的“错误”必须修复；“提示”留给人工复核或在回改时处理。
退出码：0 未发现错误；1 发现错误；2 参数错误（由 argparse 返回）。
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
import os
from pathlib import Path
import re
from typing import Sequence
from urllib.parse import unquote

# 仓库根目录由脚本位置推导：工具/ 的上一级是仓库根。
ROOT = Path(__file__).resolve().parents[1]
# 认领表与三处代码卡根目录，对应 RED-C2X-HANDOFF.md 与 D01 导航。
HANDOFF = ROOT / "RED-C2X-HANDOFF.md"
CARD_ROOTS = (
    "知识库/网络流量/控制通道与远程任务/代码卡",
    "知识库/检测响应/免杀与终端规避/代码卡",
    "知识库/Windows/Windows端点攻防/代码卡",
)
# 卡头 7 字段的固定标签与顺序（数据契约「代码卡」与公共约定第 7 节）。
HEADER_LABELS = (
    "语言/运行时",
    "平台与架构",
    "依赖与版本",
    "前提与权限",
    "动作",
    "占位符",
    "证据状态",
)
# 证据状态四级标签，四选一，不加括号备注（公共约定第 7.2 节）。
EVIDENCE = ("静态摘录", "文档核对", "靶场实测", "来源报告")
# 收尾固定四节及顺序（数据契约「代码卡」）。
CLOSING = ("预期行为与失败分支", "对应检测观测", "清理与回滚", "来源与许可")
# 这些围栏语言只作示意、日志或目录树，不要求后跟 条件：/检测/噪声：。
SKIP_LANGS = {"text", "console", "mermaid", "dot", "diff", "output", "log", "plain"}
# 源码类围栏语言：除条件行外，还检查分段标注与建议篇幅。
CODE_LANGS = {
    "c", "cpp", "c++", "cc", "h", "hpp", "cs", "csharp", "go", "py", "python",
    "ps1", "powershell", "sh", "bash", "zsh", "bat", "cmd", "js", "jsx", "ts",
    "tsx", "json", "jsonl", "yaml", "yml", "xml", "conf", "nginx", "ini",
    "toml", "rs", "rust", "zig", "nim", "sql", "plist", "def", "ld",
}
MAX_BLOCK_LINES = 200          # 单块硬上限（公共约定第 7.1 节）
SOFT_BLOCK_LINES = 150         # 单块建议上限，超过只给提示
MIN_BLOCK_LINES = 40           # 建议下限，用于提示碎片段

# 围栏开头行：反引号或波浪号至少 3 个，可带语言标识。
FENCE_OPEN = re.compile(r"^\s{0,3}(`{3,}|~{3,})\s*([A-Za-z0-9_+.-]*)\s*$")
# 行内代码 span：扫描相对链接前先剔除，避免把示例语法当作真实链接。
INLINE_CODE = re.compile(r"`[^`\n]*`")
# Markdown 链接，排除图片；目标可为 <...> 或普通相对路径。
MD_LINK = re.compile(
    r"(?<!!)\[[^\]\n]+\]\(\s*(<[^>\n]+>|(?:[^\s()]|\([^()]*\))+)"
    r"(?:\s+[\"'][^\"'\n]*[\"'])?\s*\)"
)
# 兼容表格单元格内的简写链接 [文字](相对路径)。
CELL_LINK = re.compile(r"\[[^\]\n]+\]\(\s*([^)\s]+)\s*\)")
# 占位符候选：尖括号包裹的单个标识符；源码中的 <windows.h> 因含点号不匹配。
PH_CANDIDATE = re.compile(r"<([A-Za-z][A-Za-z0-9_-]*)>")
PH_VALID = re.compile(r"[A-Z][A-Z0-9_]*")
# IPv4 字面量，前后不能紧邻数字或点号，避免误伤版本号与小数。
IPV4 = re.compile(r"(?<![\d.])((?:\d{1,3}\.){3}\d{1,3})(?![\d.])")
# URL 主机部分：不跨空白、括号、引号与尖括号。
URL = re.compile(r"https?://([^/\s)\"'<>`]+)")

# 凭据形态只报类别、不回显匹配文本，避免检查输出再次泄露。
SECRET_PATTERNS = (
    ("GitHub 令牌", re.compile(r"gh[pousr]_[A-Za-z0-9]{30,}")),
    ("GitHub 细粒度令牌", re.compile(r"github_pat_[A-Za-z0-9_]{60,}")),
    ("AWS Access Key", re.compile(r"AKIA[0-9A-Z]{16}")),
    ("Slack 令牌", re.compile(r"xox[baprs]-[0-9A-Za-z-]{10,}")),
    ("Google API Key", re.compile(r"AIza[0-9A-Za-z_-]{35}")),
    ("JWT", re.compile(r"eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}")),
    ("私钥块", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA |PGP )?PRIVATE KEY-----")),
    ("Bearer 字面量", re.compile(r"Authorization\s*[:=]\s*[\"']?Bearer\s+[A-Za-z0-9._~-]{16,}")),
    ("非空 auth_token 配置", re.compile(r"\"auth_token\"\s*:\s*\"(?!(?:\*{3}|<))[^\"\n]{8,}\"")),
    ("CSKF_AUTH_TOKEN 字面量", re.compile(r"CSKF_AUTH_TOKEN\s*=\s*[\"']?[A-Za-z0-9._~-]{16,}")),
)
# 允许出现的文档与参考资料域名；其他公网域名只给提示，由人工确认属来源引用。
DOC_HOSTS = (
    "microsoft.com", "mitre.org", "openssl.org", "curl.se", "python.org",
    "go.dev", "golang.org", "nginx.org", "haproxy.org", "caddyserver.com",
    "github.com", "githubusercontent.com", "rfc-editor.org", "w3.org",
    "ietf.org", "nist.gov", "cisa.gov", "cobaltstrike.com", "pypi.org",
    "docs.rs", "crates.io", "npmjs.com",
)
# 代码块之后允许出现的条件行与检测行。
COND_RE = re.compile(r"^\s*(?:[-*]\s+)?(?:\*\*)?条件\s*[：:]")
DETECT_RE = re.compile(r"^\s*(?:[-*]\s+)?(?:\*\*)?检测\s*[/／]?\s*噪声\s*[：:]")
# 构建/校验行：允许列表符号或加粗包裹标签。
BUILD_RE = re.compile(r"^\s*(?:[-*]\s+)?(?:\*\*)?(构建|校验)\s*[：:]\s*(.*)$")
SEG_TITLE = re.compile(r"^(\d+)\s*[.、]\s*(.+)$")
SEG_MARK = re.compile(r"第\s*(\d+)\s*/\s*(\d+)\s*段")
CARD_ID = re.compile(r"R-C2X-\d{2,3}")
DOC_ID = re.compile(r"R-C2X-D\d{2}")
STATUS_RESERVED = {"待认领", "已交付"}


@dataclass(frozen=True)
class Issue:
    """一条检查结果；level 取「错误」或「提示」。"""

    level: str
    check: str
    path: str
    line: int
    message: str


@dataclass(frozen=True)
class Fence:
    """一个围栏代码块；start/end 为围栏行下标（0 起），content 为内部行。"""

    start: int
    end: int
    lang: str
    content: list[str]
    closed: bool


class Report:
    """汇总全部检查结果；只在内存中保存，不写磁盘索引或报告文件。"""

    def __init__(self) -> None:
        self.issues: list[Issue] = []
        self.files: list[str] = []
        self.errors = 0
        self.tips = 0

    def add(self, level: str, check: str, path: str, line: int, message: str) -> None:
        # 统一计数，渲染时再按错误与提示分别列出。
        self.issues.append(Issue(level, check, path, line, message))
        if level == "错误":
            self.errors += 1
        else:
            self.tips += 1


def display_path(path: Path) -> str:
    """把绝对路径换成相对仓库根的 POSIX 写法，便于跨平台阅读与转发。"""
    try:
        return path.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return path.as_posix()


def read_utf8(path: Path) -> tuple[str | None, str | None]:
    """读取 UTF-8（容忍 BOM）；返回 (文本, 错误说明)，不抛出解码异常。"""
    try:
        data = path.read_bytes()
    except OSError as exc:
        # 只保留异常类型，避免把本机绝对路径写进输出。
        return None, f"无法读取：{type(exc).__name__}"
    try:
        return data.decode("utf-8-sig"), None
    except UnicodeDecodeError:
        # 代码卡要求 UTF-8；带 BOM 可容忍，非 UTF-8 记为错误。
        return None, "不是合法 UTF-8 文本"


def find_fences(lines: Sequence[str]) -> list[Fence]:
    """扫描围栏代码块；未闭合的块把 end 记为最后一行并置 closed=False。"""
    blocks: list[Fence] = []
    i = 0
    total = len(lines)
    while i < total:
        match = FENCE_OPEN.match(lines[i])
        if not match:
            i += 1
            continue
        marker, lang = match.group(1), match.group(2).lower()
        start = i
        i += 1
        # 闭合围栏须同字符且长度不少于开头，独占一行。
        close_re = re.compile(
            r"^\s{0,3}" + re.escape(marker[0]) + "{" + str(len(marker)) + r",}\s*$"
        )
        end = -1
        while i < total:
            if close_re.match(lines[i]):
                end = i
                break
            i += 1
        if end < 0:
            blocks.append(Fence(start, total - 1, lang, list(lines[start + 1:]), False))
            break
        blocks.append(Fence(start, end, lang, list(lines[start + 1:end]), True))
        i = end + 1
    return blocks


def fence_mask(lines: Sequence[str], fences: Sequence[Fence]) -> list[bool]:
    """标出围栏行与块内行，正文扫描时跳过这些行。"""
    mask = [False] * len(lines)
    for block in fences:
        stop = min(block.end, len(lines) - 1)
        for idx in range(block.start, stop + 1):
            mask[idx] = True
    return mask


def collect_headings(lines: Sequence[str], mask: Sequence[bool], prefix: str) -> list[tuple[int, str]]:
    """收集指定级别的 Markdown 标题，返回 (行下标, 标题文字)。"""
    found: list[tuple[int, str]] = []
    for idx, raw in enumerate(lines):
        if mask[idx]:
            continue
        match = re.match(r"^(#{1,6})\s+(.+?)\s*$", raw)
        if match and match.group(1) == prefix:
            found.append((idx, match.group(2)))
    return found


def section_map(lines: Sequence[str], h2: Sequence[tuple[int, str]]) -> list[str]:
    """为每一行标注其所属的二级标题名，用于区分正文与来源与许可。"""
    labels = [""] * len(lines)
    current = ""
    index = 0
    for idx in range(len(lines)):
        if index < len(h2) and idx == h2[index][0]:
            current = h2[index][1]
            index += 1
        labels[idx] = current
    return labels


def next_nonempty(lines: Sequence[str], start: int) -> int | None:
    """返回 start 之后第一条非空行的下标；没有则返回 None。"""
    for idx in range(max(start, 0), len(lines)):
        if lines[idx].strip():
            return idx
    return None


def prev_nonempty(lines: Sequence[str], start: int) -> int | None:
    """返回 start 之前最后一条非空行的下标；没有则返回 None。"""
    for idx in range(min(start, len(lines)) - 1, -1, -1):
        if lines[idx].strip():
            return idx
    return None


def is_fence_close(line: str) -> bool:
    """判断一行是否为围栏闭合行（仅由反引号或波浪号组成）。"""
    stripped = line.strip()
    return len(stripped) >= 3 and stripped[0] in "`~" and set(stripped) == {stripped[0]}


def valid_ipv4(text: str) -> bool:
    """确认四段数字都在 0–255 内，排除 999.1.1.1 一类的版本或计数文本。"""
    parts = text.split(".")
    if len(parts) != 4:
        return False
    return all(part.isdigit() and 0 <= int(part) <= 255 for part in parts)


def allowed_ip(text: str) -> bool:
    """仅回环、私网、链路本地、保留/文档示例与全零/全一地址视为隔离占位。"""
    if not valid_ipv4(text):
        return True
    if text in {"0.0.0.0", "255.255.255.255"}:
        return True
    parts = [int(p) for p in text.split(".")]
    a, b, c = parts[0], parts[1], parts[2]
    if a == 127 or a == 10:
        return True
    if a == 172 and 16 <= b <= 31:
        return True
    if a == 192 and b == 168:
        return True
    if a == 169 and b == 254:
        return True
    # RFC 5737 文档示例网段，可在说明中作虚构示例。
    if a == 192 and b == 0 and c == 2:
        return True
    if a == 198 and b == 51 and c == 100:
        return True
    if a == 203 and b == 0 and c == 113:
        return True
    return False


def allowed_host(host: str) -> bool:
    """判断 URL 主机是否属于回环、测试保留域名或文档参考域名。"""
    if not host or "<" in host or ">" in host:
        return True  # 由占位符拼出的主机，由占位符格式检查负责。
    host = host.rsplit("@", 1)[-1]
    # IPv6 方括号主机直接放过，由人工复核。
    if host.startswith("["):
        return True
    host = host.split(":", 1)[0].rstrip(".").lower()
    if host in {"localhost", "localhost.localdomain"}:
        return True
    if valid_ipv4(host):
        return allowed_ip(host)
    if host.endswith((".test", ".example", ".invalid", ".localhost")):
        return True
    if host in {"example.com", "example.org", "example.net", "example"}:
        return True
    return any(host == item or host.endswith("." + item) for item in DOC_HOSTS)


def scan_sensitive(rel: str, lines: Sequence[str], sections: Sequence[str], report: Report) -> None:
    """扫描真实令牌、公网地址与非示例 URL；每行每类最多报一条。"""
    for idx, raw in enumerate(lines):
        lineno = idx + 1
        for name, pattern in SECRET_PATTERNS:
            matched = False
            for match in pattern.finditer(raw):
                # 文档里用省略号表示的私钥占位块不算真实私钥。
                if name == "私钥块" and "..." in raw[match.start():match.start() + 240]:
                    continue
                matched = True
                break
            if matched:
                report.add("错误", "无真实地址/令牌", rel, lineno, f"疑似{name}（不输出原值，需删除或改为占位符）")
                break
        # 公网 IPv4 不论位于正文还是代码块都报错。
        for match in IPV4.finditer(raw):
            address = match.group(1)
            if not valid_ipv4(address) or allowed_ip(address):
                continue
            report.add("错误", "无真实地址/令牌", rel, lineno, "疑似公网 IPv4 字面量（只允许回环、私网或文档示例网段）")
            break
        # 来源与许可允许列出官方文档与参考资料 URL；其他位置给提示。
        if sections[idx] != "来源与许可":
            for match in URL.finditer(raw):
                if not allowed_host(match.group(1)):
                    report.add("提示", "无真实地址/令牌", rel, lineno, "非回环/示例/文档域名 URL，确认是来源引用而非目标地址")
                    break


def check_links(path: Path, rel: str, lines: Sequence[str], mask: Sequence[bool], report: Report) -> None:
    """核对卡片正文中的相对 Markdown 链接目标是否存在。"""
    for idx, raw in enumerate(lines):
        if mask[idx]:
            continue
        cleaned = INLINE_CODE.sub("", raw)
        for match in MD_LINK.finditer(cleaned):
            target = match.group(1).strip().strip("<>").strip()
            if not target or target.startswith(("#", "http://", "https://", "mailto:", "tel:")):
                continue
            target = unquote(target.split("#", 1)[0])
            if not target:
                continue
            if not (path.parent / target).exists():
                report.add("错误", "相对链接", rel, idx + 1, f"相对链接目标不存在：{target}")


def check_placeholders(rel: str, lines: Sequence[str], mask: Sequence[bool],
                       declared: set[str], report: Report) -> None:
    """检查正文占位符写法是否为 <大写下划线>，并提示未在卡头声明的占位符。"""
    undeclared_reported = 0
    generic = {"USER", "PASS", "HASH", "TICKET", "DOMAIN_SID", "SHARE"}
    for idx, raw in enumerate(lines):
        if mask[idx]:
            continue
        for match in PH_CANDIDATE.finditer(raw):
            token = match.group(1)
            if not PH_VALID.fullmatch(token):
                # 只把含下划线或连字符的小写/混合写法按占位符报错，避免误伤 <vector> 等。
                if "_" in token or "-" in token:
                    report.add("错误", "占位符格式", rel, idx + 1,
                               f"占位符 <{token}> 应为大写下划线与数字，如 <C2_HOST>")
                continue
            full = f"<{token}>"
            if declared and full not in declared and token not in generic and undeclared_reported < 3:
                # 命令卡沿用的通用占位符只作说明，不要求每卡声明。
                report.add("提示", "占位符格式", rel, idx + 1,
                           f"占位符 {full} 未出现在卡头「占位符」字段，确认是否漏列")
                undeclared_reported += 1


def check_header(rel: str, lines: Sequence[str], mask: Sequence[bool],
                 report: Report) -> set[str]:
    """核对卡头 7 字段、分隔符与证据状态，返回声明的占位符集合。"""
    header_idx = None
    for idx in range(min(len(lines), 12)):
        if not mask[idx] and lines[idx].lstrip().startswith("语言/运行时："):
            header_idx = idx
            break
    if header_idx is None:
        report.add("错误", "卡头 7 字段", rel, 1, "前 12 行内未找到以「语言/运行时：」开头的卡头行")
        return set()
    header = lines[header_idx].rstrip()
    lineno = header_idx + 1
    declared: set[str] = set()
    pipe_count = header.count("｜")
    # 全角竖线两侧各一个半角空格；多空格、缺空格或少竖线都要报错。
    if pipe_count and re.search(r"(?<! )｜|｜(?! )", header):
        report.add("错误", "卡头 7 字段", rel, lineno, "卡头分隔符须为两侧各一个半角空格的「 ｜ 」")
    if pipe_count != 6:
        report.add("错误", "卡头 7 字段", rel, lineno, f"卡头应有 6 个「 ｜ 」分隔 7 个字段，实际 {pipe_count} 个")
    fields = [part.strip() for part in header.split(" ｜ ")]
    if len(fields) != 7:
        report.add("错误", "卡头 7 字段", rel, lineno, "按「 ｜ 」切分后不是 7 个字段，检查分隔空格与字段内容")
    for idx, label in enumerate(HEADER_LABELS):
        if idx >= len(fields):
            break
        if not re.match(re.escape(label) + r"\s*[：:]", fields[idx]):
            report.add("错误", "卡头 7 字段", rel, lineno, f"卡头第 {idx + 1} 字段应以「{label}：」开头")
    # 证据状态：取第 7 字段冒号后的值，去掉反引号后必须恰为四级标签之一。
    if len(fields) >= 7:
        match = re.match(r"证据状态\s*[：:]\s*(.*)$", fields[6])
        if not match:
            report.add("错误", "证据标签合法", rel, lineno, "卡头缺少「证据状态：」字段")
        else:
            label = match.group(1).strip().strip("`").strip()
            if label not in EVIDENCE:
                report.add("错误", "证据标签合法", rel, lineno,
                           "证据状态须为静态摘录/文档核对/靶场实测/来源报告之一，不附加括号说明")
    # 占位符字段：提取尖括号名并校验格式，供正文比对。
    if len(fields) >= 6:
        for name in PH_CANDIDATE.findall(fields[5]):
            if not PH_VALID.fullmatch(name):
                report.add("错误", "占位符格式", rel, lineno, f"卡头占位符 <{name}> 应为大写下划线写法")
            declared.add(f"<{name}>")
    return declared


def check_closing(rel: str, lines: Sequence[str], h2: Sequence[tuple[int, str]],
                  report: Report) -> dict[str, int]:
    """检查收尾四节名称、顺序与正文非空，返回各节起始下标。"""
    positions: dict[str, int] = {}
    for name in CLOSING:
        found = [idx for idx, title in h2 if title == name]
        if not found:
            report.add("错误", "收尾四节", rel, len(lines), f"缺少二级标题「## {name}」")
        elif len(found) > 1:
            report.add("错误", "收尾四节", rel, found[1] + 1, f"二级标题「## {name}」重复出现")
            positions[name] = found[0]
        else:
            positions[name] = found[0]
    ordered = [positions[name] for name in CLOSING if name in positions]
    if len(ordered) == len(CLOSING) and ordered != sorted(ordered):
        report.add("错误", "收尾四节", rel, ordered[0] + 1,
                   "收尾四节顺序须为：预期行为与失败分支、对应检测观测、清理与回滚、来源与许可")
    # 逐节确认正文非空；以下一个二级标题或文末作为节尾。
    for idx, (title, start) in enumerate(h2):
        if title not in CLOSING:
            continue
        stop = h2[idx + 1][0] if idx + 1 < len(h2) else len(lines)
        body = "\n".join(lines[start + 1:stop]).strip()
        if not body:
            report.add("错误", "收尾四节", rel, start + 1, f"「{title}」小节为空")
        if title == "对应检测观测" and body and not re.search(r"ATT&CK|T\d{4}|检测映射", body):
            report.add("提示", "收尾四节", rel, start + 1, "对应检测观测未出现 ATT&CK、技术编号或检测映射，复核是否已回填")
        if title == "来源与许可" and body and "许可" not in body and "MIT" not in body:
            report.add("错误", "收尾四节", rel, start + 1, "来源与许可未写明许可（如 MIT）")
    if h2 and CLOSING[-1] in [t for _, t in h2] and h2[-1][1] != CLOSING[-1]:
        report.add("提示", "收尾四节", rel, h2[-1][0] + 1, "收尾四节之后仍有二级标题，确认是否应并入「来源与许可」")
    return positions


def check_code_blocks(rel: str, lines: Sequence[str], fences: Sequence[Fence],
                      close_start: int, legacy: bool, segmented: bool,
                      strict_size: bool, report: Report) -> None:
    """检查围栏闭合、块前说明、块后条件行、篇幅与分段标注。"""
    previous_end = -2  # 上一块的闭合围栏下标，用于识别紧邻的并列代码块。
    for block in fences:
        lineno = block.start + 1
        if not block.closed:
            report.add("错误", "代码块前后说明与条件行", rel, lineno, "围栏代码块未闭合")
            continue
        # 下一行若紧邻另一个围栏开头，说明本块与后续块属于同一并列组。
        following = next_nonempty(lines, block.end + 1)
        chained_next = (following is not None and following == block.end + 1
                        and FENCE_OPEN.match(lines[following]) is not None)
        sibling = previous_end >= 0 and previous_end + 1 == block.start
        previous_end = block.end
        if block.end >= close_start:
            # 收尾四节内的命令片段只检查闭合与语言标注。
            if not block.lang and block.end - block.start - 1 > 3:
                report.add("提示", "代码块前后说明与条件行", rel, lineno, "收尾小节的代码块未标注语言")
            continue
        if block.lang in SKIP_LANGS:
            continue
        # 块前说明：并列组内后续块紧接上一块，不重复要求说明句。
        if not sibling:
            prev_idx = prev_nonempty(lines, block.start)
            if prev_idx is None:
                report.add("错误", "代码块前后说明与条件行", rel, lineno, "代码块前缺少用途说明句")
            elif lines[prev_idx].lstrip().startswith("#"):
                report.add("错误", "代码块前后说明与条件行", rel, lineno, "代码块紧邻标题，缺少块前说明句")
            elif is_fence_close(lines[prev_idx]):
                report.add("错误", "代码块前后说明与条件行", rel, lineno, "代码块前缺少说明句或与前一块之间缺少空行")
        # 块后条件行：只在并列组的最后一块之后要求，紧跟 条件： 与 检测/噪声：。
        if not chained_next:
            if following is None or not COND_RE.match(lines[following]):
                report.add("错误", "代码块前后说明与条件行", rel, block.end + 1, "代码块后缺少紧跟的「条件：」行")
            else:
                detect_idx = next_nonempty(lines, following + 1)
                if detect_idx is None or not DETECT_RE.match(lines[detect_idx]):
                    report.add("错误", "代码块前后说明与条件行", rel, following + 1, "「条件：」行之后缺少「检测/噪声：」行")
        length = block.end - block.start - 1
        if length > MAX_BLOCK_LINES:
            if legacy and not strict_size:
                report.add("提示", "代码块前后说明与条件行", rel, lineno,
                           f"旧版集中代码块 {length} 行，按公共约定 7.1 应分段（每段 40–150 行，上限 200）")
            else:
                report.add("错误", "代码块前后说明与条件行", rel, lineno, f"代码块 {length} 行，超过 200 行上限")
        elif length > SOFT_BLOCK_LINES:
            report.add("提示", "代码块前后说明与条件行", rel, lineno, f"代码块 {length} 行，超过建议的 150 行")
        elif segmented and block.lang in CODE_LANGS and length < MIN_BLOCK_LINES:
            report.add("提示", "代码块前后说明与条件行", rel, lineno,
                       f"分段代码块仅 {length} 行，确认是否应并入相邻职责段")
        if segmented and block.lang in CODE_LANGS and block.content:
            head = " ".join(part.strip() for part in block.content[:2])
            if not SEG_MARK.search(head):
                report.add("提示", "代码块前后说明与条件行", rel, lineno,
                           "分段代码块首句缺少「文件名 第 n/N 段：职责」标注")
        if not block.lang and length > 3:
            report.add("提示", "代码块前后说明与条件行", rel, lineno, "代码块未标注语言")


def check_card(path: Path, report: Report, strict_size: bool) -> None:
    """单张代码卡的完整检查入口。"""
    rel = display_path(path)
    report.files.append(rel)
    text, error = read_utf8(path)
    if text is None:
        report.add("错误", "目标路径存在", rel, 1, error or "无法读取")
        return
    lines = text.splitlines()
    if not lines:
        report.add("错误", "目标路径存在", rel, 1, "文件为空")
        return
    # 路径与命名：只在代码卡目录中，文件名不写 R-C2X 编号。
    if "R-C2X" in path.name:
        report.add("错误", "文件与路径", rel, 1, "文件名不写 R-C2X 编号，按语义命名")
    if "代码卡" not in path.parts:
        report.add("提示", "文件与路径", rel, 1, "文件不在「代码卡」目录下，确认位置")
    if not lines[0].startswith("# "):
        report.add("提示", "文件与路径", rel, 1, "首行应为一级标题")
    fences = find_fences(lines)
    mask = fence_mask(lines, fences)
    h2 = collect_headings(lines, mask, "##")
    h3 = collect_headings(lines, mask, "###")
    sections = section_map(lines, h2)
    # 1. 卡头与证据标签。
    declared = check_header(rel, lines, mask, report)
    # 2. 收尾四节。
    positions = check_closing(rel, lines, h2, report)
    # 3. 构建：/校验：行必须在正文中至少有一行。
    build_found = False
    for idx, raw in enumerate(lines):
        if mask[idx]:
            continue
        match = BUILD_RE.match(raw)
        if match:
            build_found = True
            if len(match.group(2).strip()) < 4:
                report.add("提示", "构建/校验", rel, idx + 1, f"「{match.group(1)}：」后缺少可复制的命令或校验方式")
            break
    if not build_found:
        report.add("错误", "构建/校验", rel, 1, "缺少一行「构建：」或「校验：」命令")
    # 4. 分段排布识别：旧版集中代码块与 7.1 分段版分别处理。
    segment_titles = [(idx, SEG_TITLE.match(title)) for idx, title in h3 if SEG_TITLE.match(title)]
    segmented = bool(segment_titles)
    legacy = any("完整可编译源码" in title or title.startswith("代码单元") for _, title in h2) and not segmented
    if segmented:
        numbers = [int(match.group(1)) for _, match in segment_titles if match]
        if numbers != list(range(1, len(numbers) + 1)):
            report.add("提示", "代码块前后说明与条件行", rel, segment_titles[0][0] + 1, "职责段小节编号应从 1 连续递增")
    close_start = positions.get("预期行为与失败分支", len(lines))
    check_code_blocks(rel, lines, fences, close_start, legacy, segmented, strict_size, report)
    # 5. 占位符、敏感信息与相对链接。
    check_placeholders(rel, lines, mask, declared, report)
    scan_sensitive(rel, lines, sections, report)
    check_links(path, rel, lines, mask, report)


def split_cells(line: str) -> list[str] | None:
    """按未转义竖线切分 Markdown 表格行，返回单元格文本。"""
    stripped = line.strip()
    if not stripped.startswith("|") or not stripped.endswith("|"):
        return None
    body = stripped.strip("|")
    return [cell.strip() for cell in re.split(r"(?<!\\)\|", body)]


def cell_links(cell: str) -> list[str]:
    """提取表格单元格中的 Markdown 链接目标，去掉尖括号与锚点。"""
    links: list[str] = []
    for match in CELL_LINK.finditer(cell):
        target = match.group(1).strip().strip("<>").strip()
        if target.startswith(("http://", "https://", "mailto:", "#")):
            continue
        target = unquote(target.split("#", 1)[0])
        if target:
            links.append(target)
    return links


def status_ok(status: str) -> bool:
    """认领状态允许四种写法：待认领、已交付、阻塞（…）与含“认领”的认领中或旧写法。"""
    value = status.strip().strip("`")
    return value in STATUS_RESERVED or value.startswith("阻塞") or "认领" in value


def same_target(left: Path, right: Path) -> bool:
    """比较两个路径是否指向同一文件，兼容 Windows 大小写与分隔符差异。"""
    try:
        return os.path.normcase(str(left.resolve())) == os.path.normcase(str(right.resolve()))
    except OSError:
        return False


def parse_handoff(report: Report) -> tuple[dict[str, dict], dict[str, dict]]:
    """解析 RED-C2X-HANDOFF.md 中代码卡表与配套文档表，返回两张映射。"""
    cards: dict[str, dict] = {}
    docs: dict[str, dict] = {}
    text, error = read_utf8(HANDOFF)
    if text is None:
        report.add("错误", "README 与认领状态同步", display_path(HANDOFF), 1, error or "无法读取")
        return cards, docs
    for lineno, line in enumerate(text.splitlines(), 1):
        cells = split_cells(line)
        if not cells or len(cells) < 4:
            continue
        if CARD_ID.fullmatch(cells[0]):
            # 卡片表为 6 列：编号、卡名与目标文件、调用链、前提、检测、状态。
            cards[cells[0]] = {
                "status": cells[-1],
                "cell": cells[1],
                "links": cell_links(cells[1]),
                "line": lineno,
            }
        elif DOC_ID.fullmatch(cells[0]):
            # 配套文档表为 5 列：编号、交付物与目标文件、内容要求、关联卡、状态。
            docs[cells[0]] = {
                "status": cells[-1],
                "cell": cells[1],
                "links": cell_links(cells[1]),
                "line": lineno,
            }
    return cards, docs


def parse_readme(path: Path, report: Report) -> dict[str, list[dict]]:
    """解析某个代码卡根目录 README 的卡片表格行，返回编号到条目列表的映射。"""
    rows: dict[str, list[dict]] = {}
    text, error = read_utf8(path)
    if text is None:
        report.add("错误", "README 与认领状态同步", display_path(path), 1, error or "无法读取")
        return rows
    for lineno, line in enumerate(text.splitlines(), 1):
        cells = split_cells(line)
        if not cells or not CARD_ID.fullmatch(cells[0]):
            continue
        links = cell_links(line)
        rows.setdefault(cells[0], []).append({
            "status": cells[-1],
            "target": (path.parent / links[0]) if links else None,
            "link": links[0] if links else None,
            "line": lineno,
        })
    return rows


def collect_readmes(report: Report) -> dict[str, dict]:
    """汇总三处代码卡根目录下的 README 条目；以编号为键。"""
    merged: dict[str, dict] = {}
    seen: set[Path] = set()
    for root_rel in CARD_ROOTS:
        base = ROOT / root_rel
        if not base.is_dir():
            continue
        for readme in sorted(base.glob("README.md")):
            if readme in seen:
                continue
            seen.add(readme)
            for cid, entries in parse_readme(readme, report).items():
                for entry in entries:
                    entry["readme"] = display_path(readme)
                    # 同一编号若在多处出现，保留首条并让后续比较时暴露差异。
                    merged.setdefault(cid, entry)
    return merged


def check_sync(report: Report) -> list[Path]:
    """核对认领表目标路径、状态与代码卡 README 的链接和状态是否同步。"""
    if not HANDOFF.is_file():
        report.add("错误", "README 与认领状态同步", display_path(HANDOFF), 1, "未找到认领清单 RED-C2X-HANDOFF.md")
        return []
    cards, docs = parse_handoff(report)
    readmes = collect_readmes(report)
    delivered: list[Path] = []
    for cid, rec in sorted(cards.items()):
        status = rec["status"].strip().strip("`")
        if not status_ok(status):
            report.add("提示", "README 与认领状态同步", display_path(HANDOFF), rec["line"],
                       f"{cid} 认领状态写法不在约定四种之内")
        resolved: list[Path] = []
        if status == "已交付":
            if not rec["links"]:
                report.add("错误", "README 与认领状态同步", display_path(HANDOFF), rec["line"],
                           f"{cid} 已交付但目标文件列不是 Markdown 相对链接")
            for link in rec["links"]:
                target = ROOT / link
                if not target.is_file():
                    report.add("错误", "目标路径存在", display_path(HANDOFF), rec["line"],
                               f"{cid} 目标文件不存在：{link}")
                else:
                    resolved.append(target)
                    delivered.append(target)
            entry = readmes.get(cid)
            if entry is None:
                report.add("错误", "README 与认领状态同步", display_path(HANDOFF), rec["line"],
                           f"{cid} 已交付但代码卡 README 无对应条目")
            else:
                if entry["status"].strip().strip("`") != "已交付":
                    report.add("错误", "README 与认领状态同步", entry["readme"], entry["line"],
                               f"{cid} README 状态不是已交付，与认领表不同步")
                if entry["target"] is None:
                    report.add("错误", "README 与认领状态同步", entry["readme"], entry["line"],
                               f"{cid} README 条目缺少相对链接")
                elif resolved and not any(same_target(entry["target"], item) for item in resolved):
                    report.add("错误", "README 与认领状态同步", entry["readme"], entry["line"],
                               f"{cid} README 链接与认领表目标文件不一致")
        else:
            entry = readmes.get(cid)
            if entry is not None and entry["status"].strip().strip("`") == "已交付":
                report.add("错误", "README 与认领状态同步", entry["readme"], entry["line"],
                           f"{cid} README 标为已交付，但认领表状态为「{status}」")
    # 独立核对 README 自身：已交付条目必须指向存在的文件，未交付链接不存在只作提示。
    for cid, entry in sorted(readmes.items()):
        status = entry["status"].strip().strip("`")
        if not status_ok(status):
            report.add("提示", "README 与认领状态同步", entry["readme"], entry["line"],
                       f"{cid} README 状态写法不在约定四种之内")
        if entry["target"] is None:
            if status == "已交付":
                report.add("错误", "README 与认领状态同步", entry["readme"], entry["line"],
                           f"{cid} README 标为已交付但缺少相对链接")
            continue
        if not entry["target"].is_file():
            level = "错误" if status == "已交付" else "提示"
            report.add(level, "目标路径存在", entry["readme"], entry["line"],
                       f"{cid} README 链接目标不存在：{entry['link']}")
    # 配套文档：已交付行的每个目标链接都必须能打开。
    for did, rec in sorted(docs.items()):
        status = rec["status"].strip().strip("`")
        if not status_ok(status):
            report.add("提示", "README 与认领状态同步", display_path(HANDOFF), rec["line"],
                       f"{did} 认领状态写法不在约定四种之内")
        if status == "已交付":
            if not rec["links"]:
                report.add("错误", "README 与认领状态同步", display_path(HANDOFF), rec["line"],
                           f"{did} 已交付但目标文件列不是 Markdown 相对链接")
            for link in rec["links"]:
                if not (ROOT / link).is_file():
                    report.add("错误", "目标路径存在", display_path(HANDOFF), rec["line"],
                               f"{did} 目标文件不存在：{link}")
        else:
            for link in rec["links"]:
                if not (ROOT / link).is_file():
                    report.add("提示", "目标路径存在", display_path(HANDOFF), rec["line"],
                               f"{did} 未标已交付但链接目标不存在：{link}")
    return delivered


def looks_like_card(path: Path) -> bool:
    """通过前 12 行是否含「语言/运行时：」判断文件是否为代码卡。"""
    text, _ = read_utf8(path)
    if text is None:
        return False
    head = text.splitlines()[:12]
    return any(line.lstrip().startswith("语言/运行时：") for line in head)


def discover_cards(delivered: Sequence[Path]) -> list[Path]:
    """默认检查集合：认领表中已交付的卡；认领表不可用时回退扫描代码卡目录。"""
    found = {path.resolve() for path in delivered if path.is_file()}
    if found:
        return sorted(found)
    for root_rel in CARD_ROOTS:
        base = ROOT / root_rel
        if not base.is_dir():
            continue
        for path in sorted(base.rglob("*.md")):
            if path.name != "README.md" and looks_like_card(path):
                found.add(path.resolve())
    return sorted(found)


def expand_paths(raw_paths: Sequence[str], report: Report) -> list[Path]:
    """把命令行位置参数展开为待检查文件列表；目录内只收代码卡形态的 Markdown。"""
    result: list[Path] = []
    for raw in raw_paths:
        path = Path(raw)
        if not path.is_absolute():
            # 相对路径优先按当前工作目录解析，不存在时再按仓库根解析。
            cwd_candidate = Path.cwd() / raw
            path = cwd_candidate if cwd_candidate.exists() else (ROOT / raw)
        if not path.exists():
            report.add("错误", "目标路径存在", raw, 1, "指定的路径不存在")
            continue
        if path.is_dir():
            for item in sorted(path.rglob("*.md")):
                if item.name != "README.md" and looks_like_card(item):
                    result.append(item.resolve())
        else:
            result.append(path.resolve())
    return sorted(set(result))


def render(report: Report, max_issues: int) -> str:
    """生成文本报告；不回显任何疑似凭据原文。"""
    ordered = sorted(report.issues, key=lambda item: (item.path, item.line, item.check, item.message))
    lines = [
        "# 代码卡交付静态检查",
        "",
        f"检查文件 {len(report.files)} 个；错误 {report.errors} 条；提示 {report.tips} 条。",
        "",
    ]
    for issue in ordered[:max_issues]:
        lines.append(f"- {issue.level} [{issue.check}] {issue.path}:{issue.line} {issue.message}")
    if len(ordered) > max_issues:
        lines.append(f"- ……其余 {len(ordered) - max_issues} 条已省略，可用 --max-issues 调整上限。")
    lines += [
        "",
        "结论：" + ("未发现错误；提示项按交付验收清单人工复核。" if report.errors == 0
                    else "存在错误，修复后重跑，不要用提示通过代替修复。"),
        "只检查本地 Markdown 结构；不构建、不运行代码、不验证内容事实与安全边界，证据标签是否真实需人工按原始输出复核。",
    ]
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    """命令行参数：位置路径可选；--no-sync 跳过认领同步；--strict-size 严格限制旧块。"""
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("paths", nargs="*", help="待检查的代码卡文件或目录；省略时检查认领表中已交付的卡")
    parser.add_argument("--no-sync", action="store_true", help="跳过 README 与认领状态同步检查")
    parser.add_argument("--strict-size", action="store_true", help="把旧版集中代码块超过 200 行记为错误")
    parser.add_argument("--max-issues", type=int, default=200, help="最多打印的条目数，默认 200")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """入口：解析参数、收集路径、执行检查并返回 0/1；参数错误由 argparse 返回 2。"""
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.max_issues < 1:
        parser.error("--max-issues 必须为正整数")
    report = Report()
    delivered: list[Path] = []
    if not args.no_sync:
        delivered = check_sync(report)
    elif HANDOFF.is_file():
        # 跳过同步时不报告同步问题，但仍用已交付列表作为默认检查范围。
        quiet = Report()
        cards, _ = parse_handoff(quiet)
        for rec in cards.values():
            if rec["status"].strip().strip("`") == "已交付":
                for link in rec["links"]:
                    target = ROOT / link
                    if target.is_file():
                        delivered.append(target)
    if args.paths:
        targets = expand_paths(args.paths, report)
    else:
        targets = discover_cards(delivered)
    if not targets:
        report.add("错误", "目标路径存在", "RED-C2X-HANDOFF.md", 1,
                   "未找到可检查的代码卡；检查认领表已交付链接或显式传入路径")
    for target in targets:
        check_card(target, report, args.strict_size)
    print(render(report, args.max_issues))
    return 0 if report.errors == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
