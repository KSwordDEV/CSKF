# CPython 3.13.11：标准库工程与系统接口文档

资料由 Python Software Foundation / CPython contributors 发布，选定 CPython 3.13.11 的固定提交 `627894459a84be3488a1789919679c997056a03c`：https://github.com/python/cpython/tree/627894459a84be3488a1789919679c997056a03c 。

下列标准库原文和六份直接依赖已选定收录，采用 PSF-2.0。六份依赖为两份 Doc/includes/*.rst 平台说明、三份 Doc/includes/mp_*.py 原文例子及 pathlib-inheritance.png 关系图。Doc/license.rst 明确软件和文档适用 PSF License Version 2；自 Python 3.8.6 起，文档示例、配方和代码另可选 0BSD，但整篇正文仍按 PSF-2.0。分发须保留 LICENSE 全文、Doc/license.rst、Doc/copyright.rst 中的版权链、许可和免责声明，修改或提取须附简短说明。许可地址为 https://raw.githubusercontent.com/python/cpython/627894459a84be3488a1789919679c997056a03c/LICENSE 。

范围为 Doc/library/json.rst、Doc/library/logging.rst、Doc/library/argparse.rst、Doc/library/sqlite3.rst、Doc/library/subprocess.rst、Doc/library/unittest.rst、Doc/library/pathlib.rst、Doc/library/os.rst、Doc/library/selectors.rst、Doc/library/signal.rst、Doc/library/socket.rst、Doc/library/threading.rst、Doc/library/concurrent.futures.rst、Doc/library/multiprocessing.rst、Doc/library/contextlib.rst、Doc/library/queue.rst、Doc/library/resource.rst、Doc/includes/wasm-mobile-notavail.rst、Doc/includes/wasm-notavail.rst、Doc/includes/mp_newtype.py、Doc/includes/mp_pool.py、Doc/includes/mp_workers.py、Doc/library/pathlib-inheritance.png。未列出的文件，以及密码分析和密码保护破解研究均不在范围内。

各接口的平台限制和 versionadded/versionchanged 标记保留在原文，涉及 Linux、Windows、macOS 和 Unix；resource 章节属于 Unix 平台接口。本次只归档文档，未运行任何示例。

- [许可与署名：许可全文.txt](../附件/CPython%203.13.11：标准库工程与系统接口文档/许可全文.txt)
- [许可与署名：文档许可.txt](../附件/CPython%203.13.11：标准库工程与系统接口文档/文档许可.txt)
- [许可与署名：版权说明.txt](../附件/CPython%203.13.11：标准库工程与系统接口文档/版权说明.txt)
