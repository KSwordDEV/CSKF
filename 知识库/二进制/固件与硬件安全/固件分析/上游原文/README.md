# 上游原文说明：固件提取、成分分析与仿真工具对照

本目录归档 `提取与仿真工具对照.md`（R-DEEP-067）引用的上游 README、配置与源码，取得与归档日期均为 **2026-12-24**。文件通过 `git show <commit>:<path>` 读取 Git blob 原样保存（保持上游换行与编码；上游 README 统一另存为 `README.upstream.md` 以免与知识库目录导航混淆，内容未作任何修改），校验和见 [SHA256SUMS.txt](SHA256SUMS.txt)（`SHA256SUMS.txt` 与本文 `README.md` 自身不列入清单）。GPL/非 MIT 部分均为**独立归档，不并入自写 MIT 内容**。所有上游 README 内的外部图片/相邻仓库链接属于只读原件自带内容，未一并采集。

## 来源 1：EMBA 2.x（`v2.0.6-xmas`）

- 仓库：<https://github.com/e-m-b-a/emba>
- 固定标签/提交：`v2.0.6-xmas` / `9bf513727dbcf5d483eb052e531a045dc2930f02`（`git clone --branch v2.0.6-xmas --depth 1`）
- 许可：GPL-3.0-only，原文见 [emba/LICENSE](emba/LICENSE)；**独立归档，不并入自写 MIT 内容**。
- 关键结构事实：EMBA 2.0.6 主提取流程为 `P60_deep_extractor.sh` 的多轮 deep extraction（`DEEP_EXT_DEPTH` 默认 4 轮，调用 `deeper_extractor_helper`），默认优先 unblob（`DEEP_EXTRACTOR` 非 `binwalk` 时走 `unblobber`），并可通过 `binwalker_matryoshka` 选择 binwalk；`P50_binwalk_extractor.sh` 文件头注释自称为主提取失败时的 fallback 模块，且在 `FULL_EMULATION=1` 时跳过 binwalk（注释指出 binwalk v3 符号链接问题与系统仿真冲突）；`P55_unblob_extractor.sh` 文件头注明结果当前仅供评估、不用于后续分析（早期评估模块，与 P60 主 deep extractor 不同，勿混淆）。

| 文件 | 内容 |
| --- | --- |
| [emba/README.upstream.md](emba/README.upstream.md) | 上游 README 原样保存：`sudo ./emba` 运行示例、`default-scan.emba`/`default-sbom.emba`/`default-scan-emulation.emba` 扫描 profile、Docker 镜像入口 |
| [emba/LICENSE](emba/LICENSE) | GPL-3.0 许可原文 |
| [emba/emba](emba/emba) | EMBA 主脚本（`EUID` root 权限检查/提示、`SUDO_USER` 原用户环境读取与启动参数处理） |
| [emba/modules/P50_binwalk_extractor.sh](emba/modules/P50_binwalk_extractor.sh) | binwalk fallback 模块的触发条件、仿真禁用分支与日志目录 |
| [emba/modules/P55_unblob_extractor.sh](emba/modules/P55_unblob_extractor.sh) | 评估性质 unblob 模块的开关（`UNBLOB` 环境变量、`unblob_disable.cfg`）与跳过条件 |
| [emba/modules/P60_deep_extractor.sh](emba/modules/P60_deep_extractor.sh) | 主 deep extraction：磁盘空间阈值 `MAX_EXT_SPACE` 保护、默认 4 轮迭代（`DEEP_EXT_DEPTH`）、MD5 去重、binwalk/unblob 分支 |
| [emba/scan-profiles/default-scan.emba](emba/scan-profiles/default-scan.emba) | 默认扫描 profile 启用的模块列表 |

## 来源 2：FACT_core 4.x（`v4.4.1`）与外部提取容器 fact_extractor

FACT_core 自 4.x 起将具体解包逻辑外置到 Docker 提取镜像（默认 `fkiecad/fact_extractor:latest`），本目录分别归档 `FACT_core` 本体解包调度代码与 `fact_extractor` 提取端代码。

### fact（FACT_core）

- 仓库：<https://github.com/fkie-cad/FACT_core>
- 固定标签/提交：`v4.4.1` / `9ac65997a2b0fdaabd61bca2280fa22c441b1f92`（`git clone --branch v4.4.1 --depth 1`）
- 许可：GPL-3.0，原文见 [fact/LICENSE](fact/LICENSE)；**独立归档，不并入自写 MIT 内容**。

| 文件 | 内容 |
| --- | --- |
| [fact/README.upstream.md](fact/README.upstream.md) | FACT_core 上游 README 原样保存（系统要求、Docker 安装与运行入口） |
| [fact/LICENSE](fact/LICENSE) | GPL-3.0 许可原文 |
| [fact/src/unpacker/unpack.py](fact/src/unpacker/unpack.py) | `Unpacker.unpack`：`config.backend.unpacking.max_depth` 深度上限、`ExtractionError` 捕获与 `meta.json` 读取并转成 `FileObject` |
| [fact/src/unpacker/unpack_base.py](fact/src/unpacker/unpack_base.py) | `UnpackBase.extract_files_from_file` 把输入复制到临时目录 `input/`、`files/`/`reports/` 共享目录布局与 `WORKER_TIMEOUT = 600` 秒超时 |
| [fact/src/unpacker/extraction_container.py](fact/src/unpacker/extraction_container.py) | `ExtractionContainer._start_container` 通过 Docker API 启动 `config.backend.unpacking.docker_image`：`privileged=True`、`/dev` 以 `rw` 绑定挂载到容器 `/dev`、内存上限 `memory_limit` MiB、gunicorn `--timeout 600 -w 1` 监听容器 5000 端口 |
| [fact/src/config/fact-core-config.toml](fact/src/config/fact-core-config.toml) | `[backend.unpacking]`：`processes = 4`、`whitelist`（png/jpeg/text/plain 等类型不解包）、`max-depth = 8`、`base-port = 9900`、`docker-image = "fkiecad/fact_extractor:latest"`、`memory-limit` 注释项 |
| [fact/pyproject.toml](fact/pyproject.toml) | Python 包配置（Python 版本、依赖、源码布局 `src`） |

### fact_extractor（FACT 提取端容器镜像源码）

- 仓库：<https://github.com/fkie-cad/fact_extractor>
- 固定提交：`cb5caa839c4196013efc9d8700827299cf4e55e6`（`master`，`git clone --depth 1`）
- 许可：GPL-3.0，原文见 [fact_extractor/LICENSE](fact_extractor/LICENSE)；**独立归档，不并入自写 MIT 内容**。

| 文件 | 内容 |
| --- | --- |
| [fact_extractor/README.upstream.md](fact_extractor/README.upstream.md) | fact_extractor README：独立运行方式与 `docker run -v <dir>:/tmp/extractor -v /dev:/dev --privileged ...` 官方示例命令 |
| [fact_extractor/LICENSE](fact_extractor/LICENSE) | GPL-3.0 许可原文 |
| [fact_extractor/extract.py](fact_extractor/extract.py) | 独立 CLI：`docker run --rm --ulimit nofile=20000:50000 -m <MB>m -v ...:/tmp/extractor -v /dev:/dev --privileged` 命令拼接与 `-m` 默认 512 MiB 内存上限 |
| [fact_extractor/fact_extractor/unpacker/unpack.py](fact_extractor/fact_extractor/unpacker/unpack.py) | 提取端递归解包、插件匹配与调用流程 |
| [fact_extractor/fact_extractor/unpacker/unpackBase.py](fact_extractor/fact_extractor/unpacker/unpackBase.py) | 提取插件加载、通用文件提取辅助方法 |
| [fact_extractor/fact_extractor/helperFunctions/unblob.py](fact_extractor/fact_extractor/helperFunctions/unblob.py) | 直接调用 Python `unblob` `Extractor.extract` 并用 `structlog.testing.capture_logs` 捕获解包日志 |

## 来源 3：binwalk 2.4.3（`OSPG/binwalk` 维护分支 `v2.4.3`）

- 仓库：<https://github.com/OSPG/binwalk>
- 固定标签/提交：`v2.4.3` / `ce6c706cc0cc13dbaa4c5cf22e7f03fcd83835ac`（`git clone --branch v2.4.3 --depth 1`）
- 许可：MIT，原文见 [binwalk/LICENSE](binwalk/LICENSE)。
- 版本核对：需求写 `binwalk 2.4.3`。`ReFirmLabs/binwalk` 官方仓库标签从 `v2.3.4` 直接跳到 `v3.1.0`（3.x 改为 Rust 实现），无 `2.4.3` 标签；PyPI `binwalk` 2.4.3 亦返回 404。2.4.3 Python 版实际由维护分支 `OSPG/binwalk` 发布（Debian `watch` 与 `copyright` 亦指向 `https://github.com/OSPG/binwalk`，Debian 包 `2.4.3+dfsg1` 即源自该分支，见正文引用）。归档 `OSPG/binwalk` 的 `v2.4.3` 标签，同时核对原始 `ReFirmLabs/binwalk` `v2.3.4` 的演进关系（正文说明）。该分支 README 亦声明自 2025-12-12 起进入 EOL，建议迁移至 binwalk v3。

| 文件 | 内容 |
| --- | --- |
| [binwalk/README.upstream.md](binwalk/README.upstream.md) | 上游 README 原样保存：EOL 声明、第三方提取器安全提示、`--run-as` 权限分离（root 运行 binwalk 时降权执行外部解包器）与 `run-as=root` 强制确认 |
| [binwalk/LICENSE](binwalk/LICENSE) | MIT 许可原文 |
| [binwalk/setup.py](binwalk/setup.py) | `MODULE_VERSION = "2.4.3"`、`requires=[]`（Python 包本身零必需依赖、外部解包工具按需安装）、`python_requires=">=3"` 与 console_script `binwalk=binwalk.__main__:main` |
| [binwalk/src/binwalk/__main__.py](binwalk/src/binwalk/__main__.py) | CLI 入口与参数注册（`-e`、`--dd`、`-M` matryoshka、`-D` 自定义解包规则等） |
| [binwalk/src/binwalk/core/module.py](binwalk/src/binwalk/core/module.py) | `Module` 基类：模块选项注册、matryoshka 覆盖 verbose、扫描与提取模块调度 |
| [binwalk/src/binwalk/modules/extractor.py](binwalk/src/binwalk/modules/extractor.py) | `Extractor` 模块：`--run-as` 选项、非 root 拒绝普通解包（提示使用 `--run-as` 或 `--run-as=root`）、外部解包工具调用与 `os.setuid`/`setgid` 降权分支、解包路径检查 |
| [binwalk/src/binwalk/modules/signature.py](binwalk/src/binwalk/modules/signature.py) | magic 签名扫描与签名校验/排除规则（误报/漏报相关） |

## 来源 4：unblob 26.11.26

- 仓库：<https://github.com/onekey-sec/unblob>
- 固定标签/提交：`26.11.26` / `0672598b1a2ed0b23af0c93c0d96d8f0020653fe`（`git clone --branch 26.11.26 --depth 1`；该标签含 emoji 路径文件名导致 Windows 工作区 checkout 失败，本归档直接以 `git show <commit>:<path>` 读取指定 blob，文件完整）
- 许可：MIT（`pyproject.toml` 中 `license = { text = "MIT" }` 与 [unblob/LICENSE](unblob/LICENSE)）。

| 文件 | 内容 |
| --- | --- |
| [unblob/README.upstream.md](unblob/README.upstream.md) | 上游 README 原样保存：78+ 格式、默认递归深度 10、`calculate_chunk` 精确判定 chunk 起止减少误报、未知 chunk carving、Shannon 熵与 chi-square、普通用户运行无需 root（依赖外部解包器仍需另行安装，如 `sasquatch`、`p7zip`、`e2fsprogs` 等 apt 依赖列表） |
| [unblob/LICENSE](unblob/LICENSE) | MIT 许可原文 |
| [unblob/python/unblob/finder.py](unblob/python/unblob/finder.py) | Hyperscan `StreamDatabase` 流式模式匹配定位候选 magic，再调用 `handler.calculate_chunk(file, real_offset)` 按格式结构计算真实 chunk 边界；捕获 `InvalidInputFormat`、`EOFError`、`SeekError` 等将伪匹配剔除并记录 debug 日志 |
| [unblob/python/unblob/extractor.py](unblob/python/unblob/extractor.py) | `carve_chunk_to_file` 按 offset/size 切出 chunk，`fix_permission`（`0o644`/`0o775` 权限补齐）与 `fix_symlink`（检测符号链接循环、绝对链接改写、目录逃逸检查 `is_safe_path`，不安全时删除并上报 `MaliciousSymlinkRemoved`） |
| [unblob/python/unblob/cli.py](unblob/python/unblob/cli.py) | `--depth`（递归解包深度，传为 `max_depth`）、`--randomness-depth`（未知块熵计算深度）与 CLI 汇总输出（chunk identification ratio） |
| [unblob/pyproject.toml](unblob/pyproject.toml) | `version = "26.11.26"`、`requires-python = ">=3.11"`、`license = { text = "MIT" }` 与 Python 依赖清单（`pyperscan`、`lief`、`jefferson`、`ubi-reader`、`pyfatfs`、`cryptography` 等约 25 项）与入口 `unblob.cli:main` |

## 来源 5：avatar²（`avatartwo/avatar2`，`setup.py` 版本 1.4.7）

- 仓库：<https://github.com/avatartwo/avatar2>
- 固定提交：`56a90cfe738886236dcbc3653756bdbdec6aaf92`（`master`，`git clone --depth 1`；最近 tag `v1.4.7` 为另一提交 `25de83f961b9474ee418d8844bf055f2428527cb`）
- 许可：Apache-2.0，原文见 [avatar2/LICENSE](avatar2/LICENSE)。
- 版本核对：需求写 `avatar 2.x`；框架名称确为 avatar²（avatar squared），但上游 GitHub 标签为 `v1.4.x` 系列，`setup.py` 中 `version='1.4.7'`，未找到 `v2.x` 标签或 2.x 版本号。本归档如实记录当前 master 固定提交与包版本 1.4.7。

| 文件 | 内容 |
| --- | --- |
| [avatar2/README.upstream.md](avatar2/README.upstream.md) | 上游 README 原样保存：avatar² 定位（多目标编排的动态分析框架）、依赖 `cmake`/`python-dev`、各 target endpoint（QEMU、PANDA）构建脚本与 Docker 构建参数 `generate_dockerfile.py --endpoint_list avatar-qemu --qemu_targets arm-softmmu` |
| [avatar2/LICENSE](avatar2/LICENSE) | Apache-2.0 许可原文 |
| [avatar2/setup.py](avatar2/setup.py) | `name='avatar2'`, `version='1.4.7'` 与 `pygdbmi` 等依赖版本约束 |
| [avatar2/avatar2/avatar2.py](avatar2/avatar2/avatar2.py) | `Avatar` 主类：`add_target` 动态实例化 target 后端、`add_memory_range` 注册内存区与内存范围序列化恢复 |
| [avatar2/avatar2/memory_range.py](avatar2/avatar2/memory_range.py) | `MemoryRange`：`address`、`size`、`permissions`、`file`/`file_bytes` 后端镜像、`forwarded`/`forwarded_to` 转发与 `is_special`（MMIO 特殊行为标记）字段 |
| [avatar2/avatar2/targets/qemu_target.py](avatar2/avatar2/targets/qemu_target.py) | `QemuTarget` 目标端点：通过外部 QEMU 进程（monitor/GDB 协议）执行固件、设置断点与内存访问，区别于纯进程内 CPU 模拟 |
| [avatar2/avatar2/targets/unicorn_target.py](avatar2/avatar2/targets/unicorn_target.py) | `UnicornTarget` 与 `UnicornProtocol` 封装：avatar² 中内置 Unicorn 目标端点，支持自定义 Unicorn hook 与内存范围映射 |