"""将本地 DOCX、PDF 和图片字节提取为带原件定位的文本。

唯一公开入口是 extract_binary；不下载资料，不执行文档中的宏、脚本或附件。
DOCX 只用标准库。PDF 优先使用 PyMuPDF（fitz），缺少时使用 pypdf。
OCR 使用本机 Tesseract CLI；Pillow 用于读图，pytesseract 仅用于发现用户
已经配置的可执行文件路径。模块不会安装依赖、下载语言模型或修改 PATH。
语言模型优先取项目 models/tessdata/，通过 --tessdata-dir 显式传给 CLI；
只有项目 chi_sim 时单独使用 chi_sim，不复制系统模型或修改全局环境。

返回值的 units 每条含 locator、kind、method、line_start、line_end，
行号指向返回 text，1 起算、两端包含。PDF/图片另含 1 起算的 page；
DOCX 用 block 定位正文块，标题另含 level。页标记属于正文，可直接引用。
units 不重复保存正文，入库工具可直接将定位元数据写入文档记录。
部分提取在 warnings 中明确说明；完全没有正文时抛 BinaryExtractionError。
"""

from __future__ import annotations

import importlib
import io
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time
import warnings as python_warnings
import xml.etree.ElementTree as ET
import zipfile


# 所有限额都是单次调用限额。输入上限并不代替入库工具对项目 150 GB 的核算。
MAX_INPUT_BYTES = 64 * 1024 * 1024
MAX_ZIP_BYTES = 64 * 1024 * 1024
MAX_XML_BYTES = 16 * 1024 * 1024
MAX_ZIP_ENTRIES = 4096
MAX_ZIP_RATIO = 200
MAX_XML_NODES = 300_000
MAX_XML_DEPTH = 64
MAX_TEXT_CHARS = 8_000_000
MAX_IMAGE_PIXELS = 20_000_000
MAX_TOTAL_PIXELS = 200_000_000
MAX_IMAGE_SIDE = 20_000
MAX_PAGE_REQUEST = 1000
OCR_PAGE_TIMEOUT = 60
OCR_TOTAL_SECONDS = 180

# 外部 OCR 只在本任务目录创建小型暂存件；每页退出 with 后立即清理。
# 以脚本位置定位，不依赖调用者的当前工作目录。
_OCR_WORK = (
    Path(__file__).resolve().parent.parent
    / "本地缓存" / "OCR暂存"
)
_TESSDATA_DIR = Path(__file__).resolve().parent.parent / "本地缓存" / "模型" / "tessdata"
_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


class BinaryExtractionError(ValueError):
    """无法得到可索引正文；调用方应保留原件和失败原因，不能登记提取成功。"""


def _optional_import(name: str):
    """缺少包或本机动态库时允许走备用路径；其他编程异常不在这里吞掉。"""
    try:
        return importlib.import_module(name)
    except (ImportError, OSError):
        return None


def _warn(items: list[str], message: str) -> None:
    if message not in items:
        items.append(message)


class _Result:
    """集中生成正文和行号，避免调用方按拼接后的文本重新猜页边界。"""

    def __init__(self, fmt: str):
        self.fmt = fmt
        self.parts: list[str] = []
        self.units: list[dict] = []
        self.warnings: list[str] = []
        self.characters = 0
        self.next_line = 1
        self.has_content = False

    def add(self, text: str, *, marker: str = "", **metadata) -> None:
        text = text.replace("\r\n", "\n").replace("\r", "\n").strip("\n")
        block = f"{marker}\n{text}" if marker else text
        if self.characters + len(block) + 2 > MAX_TEXT_CHARS:
            raise BinaryExtractionError(
                f"提取正文超过 {MAX_TEXT_CHARS} 字符上限；未返回截断正文，请拆分输入。"
            )
        line_count = block.count("\n") + 1
        self.units.append({
            **metadata,
            "line_start": self.next_line,
            "line_end": self.next_line + line_count - 1,
        })
        self.parts.append(block)
        self.characters += len(block) + 2
        self.next_line += line_count + 1  # 块之间恰好留一个空行。
        self.has_content = self.has_content or bool(text.strip())

    def finish(self) -> dict:
        # 只有页标记、空白页或 OCR 错误信息均不算正文。
        if not self.has_content:
            detail = "；".join(self.warnings)
            raise BinaryExtractionError("未提取到可索引正文。" + detail)
        return {
            "text": "\n\n".join(self.parts),
            "format": self.fmt,
            "warnings": self.warnings,
            "units": self.units,
        }


def _xml(data: bytes, label: str) -> ET.Element:
    # ElementTree 不读取外部实体，但仍主动拒绝 DTD/实体声明，防止内部实体膨胀。
    # 去 NUL 后检查也覆盖 UTF-16/UTF-32 编码的声明；原始字节仍交给解析器解码。
    declarations = data.replace(b"\x00", b"").upper()
    if b"<!DOCTYPE" in declarations or b"<!ENTITY" in declarations:
        raise BinaryExtractionError(f"{label} 含 DTD/实体声明，拒绝解析。")
    try:
        root = ET.fromstring(data)
    except ET.ParseError as exc:
        raise BinaryExtractionError(f"{label} XML 损坏：{exc}") from exc
    stack = [(root, 1)]
    nodes = 0
    while stack:
        element, depth = stack.pop()
        nodes += 1
        if nodes > MAX_XML_NODES or depth > MAX_XML_DEPTH:
            raise BinaryExtractionError(f"{label} XML 节点数或嵌套层数超限。")
        stack.extend((child, depth + 1) for child in element)
    return root


def _read_zip_xml(archive: zipfile.ZipFile, name: str) -> ET.Element:
    info = archive.getinfo(name)
    if info.file_size > MAX_XML_BYTES:
        raise BinaryExtractionError(f"{name} 超过单个 XML 的 {MAX_XML_BYTES} 字节上限。")
    # 不用 extract/extractall，ZIP 成员名始终不会成为磁盘写入路径。
    with archive.open(info) as member:
        data = member.read(MAX_XML_BYTES + 1)
    if len(data) > MAX_XML_BYTES:
        raise BinaryExtractionError(f"{name} 实际解压字节超过上限。")
    return _xml(data, name)


def _paragraph_text(element: ET.Element) -> str:
    """按 XML 顺序保留正文、超链接文字、制表和软换行；不取域指令或删除文字。"""
    pieces = []

    def visit(node: ET.Element) -> None:
        if node.tag in {_W + "del", _W + "moveFrom"}:
            return
        if node.tag == _W + "t":
            pieces.append(node.text or "")
        elif node.tag == _W + "tab":
            pieces.append("\t")
        elif node.tag in {_W + "br", _W + "cr"}:
            pieces.append("\n")
        elif node.tag == _W + "noBreakHyphen":
            pieces.append("\u2011")
        else:
            for child in node:
                visit(child)

    visit(element)
    return "".join(pieces)


def _heading_level(paragraph: ET.Element, styles: dict[str, int]) -> int | None:
    props = paragraph.find(_W + "pPr")
    if props is None:
        return None
    outline = props.find(_W + "outlineLvl")
    if outline is not None:
        value = outline.get(_W + "val", "")
        if value.isdigit() and int(value) < 9:
            return min(int(value) + 1, 6)
    style = props.find(_W + "pStyle")
    return styles.get(style.get(_W + "val", "")) if style is not None else None


def _table_text(table: ET.Element) -> str:
    """表格按行输出；首行保留为数据，不臆断为表头。合并格按 Word XML 原样保留。"""
    rows = []
    for row in table.findall(_W + "tr"):
        cells = []
        for cell in row.findall(_W + "tc"):
            paragraphs = [_paragraph_text(p) for p in cell.iter(_W + "p")]
            # Markdown 原生 HTML 换行保留单元格内段落；竖线转义防止列错位。
            text = "<br>".join(paragraphs).replace("|", "\\|")
            cells.append(text.replace("\n", "<br>"))
        rows.append(cells)
    if not rows or not any(cell.strip() for row in rows for cell in row):
        return ""
    width = max(map(len, rows))
    # 空表头避免将原件第一行数据错误标为标题。
    rendered = ["| " + " | ".join([""] * width) + " |",
                "| " + " | ".join(["---"] * width) + " |"]
    rendered.extend("| " + " | ".join(row + [""] * (width - len(row))) + " |"
                    for row in rows)
    return "\n".join(rendered)


def _docx(data: bytes) -> dict:
    result = _Result("docx")
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        infos = archive.infolist()
        if len(infos) > MAX_ZIP_ENTRIES:
            raise BinaryExtractionError("DOCX ZIP 成员数量超限。")
        if len({info.filename for info in infos}) != len(infos):
            raise BinaryExtractionError("DOCX 含重复 ZIP 成员名，无法明确选择正文。")
        if sum(info.file_size for info in infos) > MAX_ZIP_BYTES:
            raise BinaryExtractionError("DOCX ZIP 声明解压总量超过 64 MiB 上限。")
        for info in infos:
            if info.flag_bits & 1:
                raise BinaryExtractionError("DOCX ZIP 含加密成员，需要先提供未加密副本。")
            if info.file_size > max(info.compress_size, 1) * MAX_ZIP_RATIO:
                raise BinaryExtractionError("DOCX ZIP 压缩比超过 200 倍上限。")
        names = {info.filename for info in infos}
        if "word/document.xml" not in names:
            raise BinaryExtractionError("ZIP 内没有 word/document.xml，无法作为 DOCX 提取。")
        styles = {f"Heading{level}": min(level, 6) for level in range(1, 10)}
        if "word/styles.xml" in names:
            for style in _read_zip_xml(archive, "word/styles.xml").findall(_W + "style"):
                name = style.find(_W + "name")
                label = name.get(_W + "val", "") if name is not None else ""
                match = re.fullmatch(r"(?:heading|标题)\s*([1-9])", label, re.I)
                outline = style.find(f"{_W}pPr/{_W}outlineLvl")
                value = outline.get(_W + "val", "") if outline is not None else ""
                level = min(int(match[1]), 6) if match else None
                if value.isdigit() and int(value) < 9:
                    level = min(int(value) + 1, 6)
                if level is not None:
                    styles[style.get(_W + "styleId", "")] = level
        root = _read_zip_xml(archive, "word/document.xml")
        body = root.find(_W + "body")
        if body is None:
            raise BinaryExtractionError("DOCX 缺少正文 body。")
        _warn(result.warnings, "DOCX 无可靠的固定分页；max_pages 不限制 DOCX，使用正文块定位。")
        _warn(result.warnings, "DOCX 当前提取主文档标题、段落和表格；页眉、页脚、批注、脚注和嵌入图像未提取。")
        if root.find(".//" + _W + "tbl") is not None:
            _warn(result.warnings, "DOCX 表格按 XML 单元格顺序输出；合并单元格和嵌套表格的视觉布局需对照原件。")

        def blocks(container: ET.Element):
            for child in container:
                if child.tag in {_W + "p", _W + "tbl"}:
                    yield child
                elif child.tag not in {_W + "sectPr", _W + "del", _W + "moveFrom"}:
                    yield from blocks(child)

        for index, block in enumerate(blocks(body), 1):
            if block.tag == _W + "tbl":
                text, kind, level = _table_text(block), "table", None
            else:
                text = _paragraph_text(block)
                level = _heading_level(block, styles)
                kind = "heading" if level else "paragraph"
                if level and text.strip():
                    text = "#" * level + " " + text
            if text.strip():
                metadata = {"kind": kind, "method": "xml", "block": index,
                            "locator": f"DOCX body block {index}"}
                if level:
                    metadata["level"] = level
                result.add(text, **metadata)
    return result.finish()


class _OCR:
    """延迟发现 OCR；有文字层的 PDF 不需要 Tesseract 或 Pillow。"""

    def __init__(self, warning_list: list[str]):
        self.warnings = warning_list
        self.command: str | None = None
        self.language: str | None = None
        self.tessdata_dir: Path | None = None
        self.deadline = time.monotonic() + OCR_TOTAL_SECONDS
        self.pixels = 0

    def check_pixels(self, width: int, height: int) -> None:
        pixels = width * height
        if (width <= 0 or height <= 0 or max(width, height) > MAX_IMAGE_SIDE
                or pixels > MAX_IMAGE_PIXELS):
            raise BinaryExtractionError("图片尺寸超限：每边最多 20000、每页最多 2000 万像素。")
        if self.pixels + pixels > MAX_TOTAL_PIXELS:
            raise BinaryExtractionError("本次 OCR 累计像素超过 2 亿上限。")
        self.pixels += pixels

    def discover(self) -> None:
        if self.command:
            return
        command = shutil.which("tesseract")
        if not command:
            wrapper = _optional_import("pytesseract")
            configured = getattr(getattr(wrapper, "pytesseract", None), "tesseract_cmd", "")
            if configured:
                command = shutil.which(str(configured))
        if not command:
            raise BinaryExtractionError(
                "OCR 缺少 Tesseract 可执行文件；仅有 pytesseract Python 包不足以识别。"
                "请配置本机 Tesseract 和已有语言模型；本工具不自动安装或下载。"
            )
        # 项目模型必须与识别时使用同一个 --tessdata-dir。不能把系统 eng 与
        # 项目 chi_sim 的列表合并后一起交给只搜索一个目录的 Tesseract。
        # 许可/清单存在而模型不存在时仍沿用系统发现，保留缺中文模型的提示。
        local_chinese = _TESSDATA_DIR / "chi_sim.traineddata"
        model_directory = _TESSDATA_DIR if local_chinese.is_file() and local_chinese.stat().st_size > 0 else None
        model_arguments = ["--tessdata-dir", str(model_directory)] if model_directory else []
        try:
            probe = subprocess.run([command, *model_arguments, "--list-langs"], capture_output=True,
                                   timeout=10, check=False, text=True, encoding="utf-8",
                                   errors="replace")
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise BinaryExtractionError(f"Tesseract 发现失败：{exc}") from exc
        if probe.returncode:
            raise BinaryExtractionError(f"Tesseract 无法列出语言模型：{probe.stderr[:500]}")
        languages = [line.strip() for line in probe.stdout.splitlines()
                     if re.fullmatch(r"[\w/+-]+", line.strip()) and line.strip() != "osd"]
        preferred = [lang for lang in ("chi_sim", "eng") if lang in languages]
        if not preferred and languages:
            preferred = [languages[0]]
        if not preferred:
            raise BinaryExtractionError("Tesseract 没有可用的文字语言模型；未自动下载。")
        self.command, self.language = command, "+".join(preferred)
        self.tessdata_dir = model_directory
        _warn(self.warnings, f"OCR 使用本机语言模型 {self.language}；识别文本未人工校对，数字、符号和代码需核对原件。")
        if self.tessdata_dir is not None:
            _warn(self.warnings, "OCR 模型取自项目本地缓存/模型/tessdata/，通过 --tessdata-dir 指定；未修改系统模型目录。")
        if "chi_sim" not in preferred:
            _warn(self.warnings, "OCR 缺少 chi_sim 模型，中文可能缺失或误识别；未自动下载模型。")

    def recognize(self, write_png) -> str:
        self.discover()
        remaining = self.deadline - time.monotonic()
        if remaining <= 0:
            raise BinaryExtractionError("本次 OCR 超过 180 秒总预算。")
        _OCR_WORK.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="page-", dir=_OCR_WORK) as temporary:
            folder = Path(temporary)
            image_path, output_base = folder / "page.png", folder / "text"
            write_png(image_path)
            if image_path.stat().st_size > MAX_INPUT_BYTES:
                raise BinaryExtractionError("OCR 暂存页图超过 64 MiB 上限。")
            # 不经 shell；文件名来自本工具，文档内容不会成为命令参数。
            # 限制 OpenMP 线程，避免多个导入任务各自占满 CPU。
            environment = dict(os.environ, OMP_THREAD_LIMIT="1")
            model_arguments = ["--tessdata-dir", str(self.tessdata_dir)] if self.tessdata_dir else []
            try:
                process = subprocess.run(
                    [self.command, str(image_path), str(output_base), *model_arguments, "-l", self.language],
                    stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=min(
                        OCR_PAGE_TIMEOUT, max(0.1, self.deadline - time.monotonic())),
                    check=False, env=environment,
                )
            except (OSError, subprocess.TimeoutExpired) as exc:
                raise BinaryExtractionError(f"OCR 执行失败或超时：{exc}") from exc
            if process.returncode:
                detail = process.stderr[:1000].decode("utf-8", "replace")
                raise BinaryExtractionError(f"OCR 退出码 {process.returncode}：{detail}")
            output = output_base.with_suffix(".txt")
            if not output.is_file():
                raise BinaryExtractionError("OCR 未生成文本文件。")
            if output.stat().st_size > MAX_TEXT_CHARS * 4:
                raise BinaryExtractionError("OCR 文本文件超过输出上限。")
            text = output.read_text(encoding="utf-8-sig").strip()
            if not text:
                raise BinaryExtractionError("OCR 未识别到文字；可能为空白、语言不匹配或图像不清。")
            return text


def _page_limit(result: _Result, count: int, max_pages: int) -> int:
    if count > max_pages:
        _warn(result.warnings, f"部分提取：共 {count} 页/帧，max_pages={max_pages}，仅处理前 {max_pages} 页/帧。")
    return min(count, max_pages)


def _pdf(data: bytes, max_pages: int) -> dict:
    result = _Result("pdf")
    fitz = _optional_import("fitz")
    ocr = _OCR(result.warnings)
    if fitz is not None and callable(getattr(fitz, "open", None)):
        try:
            with fitz.open(stream=data, filetype="pdf") as document:
                if document.needs_pass:
                    raise BinaryExtractionError("PDF 已加密，需要先提供可读取的未加密副本。")
                count = _page_limit(result, len(document), max_pages)
                for index in range(count):
                    page = None
                    try:
                        page = document.load_page(index)
                        text = page.get_text("text", sort=True).strip()
                        method = "pymupdf-text"
                        if not text:
                            ocr.discover()  # 缺 OCR 时不渲染任何页图。
                            rectangle = page.rect
                            if (not math.isfinite(rectangle.width) or not math.isfinite(rectangle.height)
                                    or rectangle.width <= 0 or rectangle.height <= 0):
                                raise BinaryExtractionError("PDF 页面的宽高无效。")
                            # 144 DPI 通常足够识别打印文字；异常大页面直接拒绝，避免过量分配。
                            ocr.check_pixels(math.ceil(rectangle.width * 2),
                                             math.ceil(rectangle.height * 2))
                            pixmap = page.get_pixmap(matrix=fitz.Matrix(2, 2),
                                                     colorspace=fitz.csRGB, alpha=False)
                            try:
                                text = ocr.recognize(lambda path: pixmap.save(str(path)))
                            finally:
                                del pixmap
                            method = "tesseract-ocr"
                        result.add(text, marker=f"<!-- PDF page {index + 1} -->",
                                   kind="page", page=index + 1, locator=f"PDF page {index + 1}",
                                   method=method)
                    except BinaryExtractionError as exc:
                        _warn(result.warnings, f"部分提取：PDF 第 {index + 1} 页未提取：{exc}")
                    except Exception as exc:
                        _warn(result.warnings, f"部分提取：PDF 第 {index + 1} 页解析失败：{type(exc).__name__}: {exc}")
                    finally:
                        # PyMuPDF 页对象和 pixmap 不跨页保存；正文只保留字符串。
                        del page
        except BinaryExtractionError:
            raise
        except Exception as exc:
            raise BinaryExtractionError(f"PyMuPDF 无法读取 PDF：{type(exc).__name__}: {exc}") from exc
    else:
        pypdf = _optional_import("pypdf")
        if pypdf is None:
            raise BinaryExtractionError("PDF 缺少可选依赖：请提供 PyMuPDF（fitz）或 pypdf；未自动安装。")
        _warn(result.warnings, "PDF 使用 pypdf 备用提取器；缺少 PyMuPDF 时扫描页无法渲染 OCR。")
        try:
            document = pypdf.PdfReader(io.BytesIO(data), strict=False)
            if document.is_encrypted:
                raise BinaryExtractionError("PDF 已加密，需要先提供可读取的未加密副本。")
            count = _page_limit(result, len(document.pages), max_pages)
            for index in range(count):
                try:
                    # pypdf 自身会解压内容流；先检查声明的流长度不能约束膨胀后大小。
                    # 对不可信大 PDF，应由调用端另加子进程内存/时间限制。
                    text = (document.pages[index].extract_text() or "").strip()
                    if not text:
                        raise BinaryExtractionError("无文字层；需要 PyMuPDF 渲染以及 Tesseract OCR。")
                    result.add(text, marker=f"<!-- PDF page {index + 1} -->", kind="page",
                               page=index + 1, locator=f"PDF page {index + 1}", method="pypdf-text")
                except Exception as exc:
                    _warn(result.warnings, f"部分提取：PDF 第 {index + 1} 页未提取：{type(exc).__name__}: {exc}")
        except BinaryExtractionError:
            raise
        except Exception as exc:
            raise BinaryExtractionError(f"pypdf 无法读取 PDF：{type(exc).__name__}: {exc}") from exc
    _warn(result.warnings, "PDF 文字层按提取器阅读顺序输出；多栏、表格和公式需核对原件；有文字层的页面不额外 OCR 插图。")
    return result.finish()


def _image(data: bytes, max_pages: int) -> dict:
    image_module = _optional_import("PIL.Image")
    if image_module is None:
        raise BinaryExtractionError("图片 OCR 缺少 Pillow Python 包；还需要本机 Tesseract 和语言模型，未自动安装。")
    result = _Result("image")
    ocr = _OCR(result.warnings)
    ocr.discover()
    try:
        with python_warnings.catch_warnings():
            python_warnings.simplefilter("error", image_module.DecompressionBombWarning)
            with image_module.open(io.BytesIO(data)) as image:
                count = _page_limit(result, getattr(image, "n_frames", 1), max_pages)
                for index in range(count):
                    try:
                        image.seek(index)
                        # 在 load/convert 之前检查，避免先分配超大解码缓冲区。
                        ocr.check_pixels(*image.size)
                        with image.convert("RGB") as frame:
                            text = ocr.recognize(lambda path: frame.save(str(path), format="PNG"))
                        result.add(text, marker=f"<!-- Image frame {index + 1} -->",
                                   kind="page", page=index + 1,
                                   locator=f"Image frame {index + 1}", method="tesseract-ocr")
                    except Exception as exc:
                        _warn(result.warnings, f"部分提取：图片第 {index + 1} 帧未提取：{type(exc).__name__}: {exc}")
    except BinaryExtractionError:
        raise
    except Exception as exc:
        raise BinaryExtractionError(f"图片无法读取：{type(exc).__name__}: {exc}") from exc
    return result.finish()


def extract_binary(data: bytes, filename: str, *, max_pages: int = 100) -> dict:
    """提取单份内存文件，返回 text/format/warnings/units，失败抛清晰异常。

    max_pages 限制 PDF 页和图片帧，超限返回部分提取警告；DOCX 无固定分页，
    改用 ZIP/XML/正文上限。仅依据扩展名及常见魔数选择格式，不信任来源路径。
    输入/输出、DOCX 解压、图片像素、OCR 时长均有限额。PDF 第三方解析器的
    原生内存分配和解析耗时不能由本函数硬隔离；批量导入应在受限子进程运行。
    """
    if not isinstance(data, bytes):
        raise TypeError("data 必须是 bytes。")
    if not isinstance(filename, str) or not filename.strip():
        raise ValueError("filename 必须是非空字符串。")
    if isinstance(max_pages, bool) or not isinstance(max_pages, int) or not 1 <= max_pages <= MAX_PAGE_REQUEST:
        raise ValueError(f"max_pages 必须是 1..{MAX_PAGE_REQUEST} 的整数。")
    if not data:
        raise BinaryExtractionError("输入文件为空。")
    if len(data) > MAX_INPUT_BYTES:
        raise BinaryExtractionError("输入文件超过 64 MiB 上限；请先拆分输入。")
    suffix = Path(filename).suffix.lower()
    if suffix == ".doc" or data.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"):
        raise BinaryExtractionError("传统 .doc/OLE 文档不支持；请在可信转换环境中另存为 .docx 或 PDF 后重试。")
    try:
        if suffix == ".pdf" or data[:1024].lstrip().startswith(b"%PDF-"):
            return _pdf(data, max_pages)
        if suffix == ".docx" or data.startswith(b"PK\x03\x04"):
            return _docx(data)
        image_magic = (data.startswith((b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff", b"GIF8", b"II*\x00", b"MM\x00*", b"BM"))
                       or (data.startswith(b"RIFF") and data[8:12] == b"WEBP"))
        if suffix in {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".gif", ".webp"} or image_magic:
            return _image(data, max_pages)
    except BinaryExtractionError:
        raise
    except (zipfile.BadZipFile, KeyError, RuntimeError, NotImplementedError, OSError) as exc:
        raise BinaryExtractionError(f"文件提取失败：{type(exc).__name__}: {exc}") from exc
    raise BinaryExtractionError(f"不支持此二进制格式：{suffix or '无扩展名'}；支持 DOCX、PDF 和常见图片。")
