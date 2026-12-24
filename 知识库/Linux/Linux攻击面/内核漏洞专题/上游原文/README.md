# 上游原文：Linux 内核、polkit 与 linux-exploit-suggester（内核与本地提权漏洞专题）

本目录保存与 Dirty Pipe、overlayfs、io_uring、nftables 及 PwnKit 修复判定相关的内核与用户态原文、公开 CVE 版本匹配脚本原文，原文未改写、未翻译，保留各上游 `LICENSE`/`COPYING`。取得日期 2026-12-24；逐文件 SHA-256 见 [SHA256SUMS.txt](SHA256SUMS.txt)。仅静态保存与阅读，未编译内核、未运行漏洞匹配脚本或任何 PoC。

## 来源

| 子目录 | 上游 | 来源 URL | 固定提交 | 许可 | 文件说明 |
| --- | --- | --- | --- | --- | --- |
| `torvalds-linux/` | Linux 内核主线 | <https://github.com/torvalds/linux> | `902b6b938e50b59e47d86d701f9ad36f24d57a48` | GPL-2.0 WITH Linux-syscall-note（`COPYING`、`LICENSES/preferred/GPL-2.0`、`LICENSES/exceptions/Linux-syscall-note`） | 5 个内核源文件 + 3 个许可文件 |
| `polkit/` | polkit | <https://github.com/polkit-org/polkit> | `d19a62d5f94add1beb325fe29e5fba4fb5e9f126` | LGPL-2.0-or-later（`COPYING` 为 LGPL-2.0 全文，`pkexec.c` 头声明 version 2 or later） | `src/programs/pkexec.c`（`argc<1` 检查，CVE-2021-4034 修复形态）+ `COPYING` |
| `linux-exploit-suggester/` | mzet-/linux-exploit-suggester | <https://github.com/mzet-/linux-exploit-suggester> | `ac83741d8fd315ad5b3aae0cb3c32a715edee76a` | GPL-3.0（`LICENSE`） | `linux-exploit-suggester.sh`、`LICENSE`、`README.md` |

`torvalds-linux/` 选取文件（`git clone --depth 1 --filter=blob:none --sparse` 后按路径稀疏检出）：

- `fs/pipe.c`：pipe 分配与 `copy_page_to_iter_pipe` / `push_pipe` 实现，对应 Dirty Pipe（CVE-2022-0847）修复后的 `pipe_buffer.flags` 初始化路径。
- `fs/overlayfs/super.c`：overlayfs 超级块挂载与权限/拷贝选项校验，对应 overlayfs 挂载面（如 CVE-2023-0386、CVE-2021-3493 相关条件）。
- `fs/overlayfs/copy_up.c`：overlayfs `copy_up` 路径与文件属性/元数据复制前提。
- `io_uring/io_uring.c`：io_uring 提交/注册/内存固定路径与 `IORING_*` 操作分派，对应 io_uring 本地提权与越界写类漏洞面。
- `net/netfilter/nf_tables_api.c`：nftables 表/链/规则与表达式校验入口，对应 nftables 越界写类漏洞面（如 CVE-2022-1015 / CVE-2023-0179 一类）。

`polkit/src/programs/pkexec.c`：`main()` 中修复 PwnKit（CVE-2021-4034）的 `if (argc<1)` 校验与 `validate_environment_variable()` 环境过滤逻辑。

`linux-exploit-suggester/linux-exploit-suggester.sh`：公开 CVE 与内核版本匹配表，仅用于核对版本号与补丁条件口径，不执行。

## 许可说明

- 三者均为 GPL/LGPL 系列非 MIT 许可：**独立归档，不并入自写 MIT 内容**。原文保留原许可证与版权声明，中文补写按本项目 MIT 许可撰写。
- 每个上游单个源文件均小于 5 MB；未复制 `.git`、二进制、构建产物与 vendor 目录。

## 取得与校验

- 取得方式：`git clone --depth 1 --filter=blob:none --sparse https://github.com/torvalds/linux.git`、`git clone --depth 1 https://github.com/polkit-org/polkit.git`、`git clone --depth 1 https://github.com/mzet-/linux-exploit-suggester.git` 到 `work/20261223-orchestrator/tmp/b07/`，按上表复制选定文件，未携带 Git 历史。
- 校验：在 `上游原文/` 目录用 PowerShell `Get-FileHash -Algorithm SHA256` 生成 `SHA256SUMS.txt`，格式 `<hash>  ./相对路径`；类 Unix 环境可用 `sha256sum -c SHA256SUMS.txt` 复验。
- 状态：仅静态摘录与阅读，未编译内核或 polkit，未运行 `linux-exploit-suggester.sh`，未执行任何 PoC。
