# pyc 与 PyInstaller 样本分析命令卡（R-CTF-20）

- 服务：本地 Python 字节码与 PyInstaller 打包文件分析 ｜ 端口：不适用 ｜ 动作：编译生成 pyc、查看字节码、打包单文件样本、提取归档并准备反编译入口 ｜ 工具：`python3`、`pyinstaller`、`pyinstxtractor`、`pycdc`/`uncompyle6`（文档核对） ｜ 适用系统与版本：Linux x86-64；Python 3.14 环境、PyInstaller、pyinstxtractor；pycdc/uncompyle6/decompyle3 本机未安装 ｜ 前提：样本为授权 CTF 文件；反编译脚本仅在隔离目录提取，不直接执行未知字节码 ｜ 占位符：`<SOURCE_PY>`、`<PYC>`、`<PACKED_BINARY>`、`<DIST_BINARY>`、`<EXTRACT_DIR>`、`<CLASS_NAME>`、`<METHOD_NAME>` ｜ 证据状态：靶场实测

## 生成与查看 pyc

`python3 -m py_compile <SOURCE_PY>`
条件：需要直接生成与当前 Python 版本对应的 `.pyc` 字节码文件，用于测试反编译/分析流程时使用。
作用：在源码目录的 `__pycache__` 下生成带 Python 版本标签的 `.pyc`；本机实测生成 `sample.cpython-314.pyc`（667 字节），后续可用 `dis` 或反编译工具分析。
`python3 -c "import marshal, dis, pathlib; p=next(pathlib.Path('__pycache__').glob('*.pyc')); data=p.read_bytes(); code=marshal.loads(data[16:]); dis.dis(code)"`
条件：已有当前 Python 版本生成的 pyc，且需要不依赖第三方反编译器快速查看字节码指令时使用；不同 Python 版本的 pyc 头长度可能不同。
作用：读取 pyc 并反序列化 code object，输出反汇编指令；本机实测 Python 3.14 生成的 pyc 可被 `marshal`/`dis` 正常读取，适合作为反编译失败时的后备。

## PyInstaller 打包与提取

`pyinstaller --onefile --clean --noconfirm --name <CLASS_NAME> <SOURCE_PY>`
条件：需要在隔离目录构造 PyInstaller 单文件样本用于测试提取流程时使用；`--clean` 清理缓存，`--noconfirm` 允许覆盖旧输出。
作用：生成 `dist/` 下的单文件可执行程序；本机实测小脚本生成约 9.7 MB 的二进制文件，后续作为 `pyinstxtractor` 输入。
`pyinstxtractor <PACKED_BINARY>`
条件：已有 PyInstaller 打包的单文件可执行程序，需要在隔离目录提取内嵌归档与 `.pyc` 时使用；不同 PyInstaller 版本可能需要对应分支的提取器。
作用：解析归档并提取 `sample.pyc`、`PYZ.pyz`、`base_library.zip` 及依赖文件；本机实测输出 `[+] Found 32 files in CArchive`，并在 `<EXTRACT_DIR>` 生成提取结果，提示 `Successfully extracted pyinstaller archive`。

## 预期输出与失败分支

- 本机未安装 `pycdc`、`uncompyle6`、`decompyle3`，无法给出实测反编译结果；在隔离环境安装后可用 `pycdc <PYC>` 或 `uncompyle6 <PYC>` 作为入口，工具是否支持目标 Python 版本需先用 `--help` 和版本说明确认。目标为 Python 3.14 时，旧版反编译器可能因 magic number/字节码变化报不支持。
- `pyinstxtractor` 提取出的 `.pyc` 可能缺少原始文件头或带有 PyInstaller 归档结构；若 `dis` 读取失败，先检查 pyc magic、头部长度和提取路径。不要直接在宿主机执行未知打包程序，优先做静态提取与字节码分析。
- 使用 `python3 -m py_compile` 生成 pyc 时，Python 解释器版本必须与目标 pyc 匹配；跨版本 `marshal` 读取可能崩溃或得到错误 code object，应使用对应版本的解释器或容器。
- `pyinstaller` 首次运行依赖参数和 Python 环境，打包 Windows PE 与 Linux ELF 需要在目标平台构建；本机验证的是 Linux 单文件 ELF。若提示缺少 `pyinstaller` 模块，应检查 Python 环境和 PATH。
- 提取输出目录可能包含共享库、Python 运行时和其他资源；应保留完整目录结构并记录提取器版本、文件 hash，便于复现和识别额外嵌入文件。

## 对应检测观测

- PyInstaller 单文件样本运行时通常先解包到临时目录再加载 `.pyc`/共享库，主机上会出现临时文件创建、子进程启动和自解压行为；静态提取工具本身只读取二进制并写文件。
- 检测上可结合 PE/ELF 节区特征、PyInstaller 归档字符串、临时目录中的 `python3*.dll`/`.so` 与 `PYZ` 文件进行识别；不要把所有 PyInstaller 程序都直接判定为恶意，应结合网络、子进程和行为链。
- 若后续反编译得到可疑代码，应先做静态审阅并在隔离环境分析，避免直接运行 `exec`、`eval` 或未知依赖；本卡流程不执行提取出的字节码。

## 来源与许可

- 项目自行补写，MIT 许可；命令依据 Python 3.14 环境、PyInstaller 与 pyinstxtractor 在隔离小脚本上的实测输出整理；pycdc/uncompyle6/decompyle3 分支为文档核对。
- Python 为 PSF 许可，PyInstaller 为 GPL-2.0-or-later（含例外条款，按仓库许可），pyinstxtractor 与反编译工具以各自仓库许可证为准。
