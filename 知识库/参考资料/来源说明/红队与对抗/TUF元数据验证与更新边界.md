# TUF 元数据验证与更新边界（python-tuf v7.0.1，固定提交归档）

本说明对应专题 [TUF 元数据验证与更新边界](../../../供应链/构建与发布信任链/TUF元数据验证与更新边界/README.md)，记录该专题归档的上游来源、许可依据、仅登记未复制全文的来源、取得与校验方式、未执行声明与已知缺口。取得与归档日期为 2026-12-23。全部记录依据静态阅读与本地文件哈希校验，未安装、未编译、未启动或执行 python-tuf、securesystemslib、urllib3、requests、任何依赖、示例、测试、发布脚本或本地服务，未执行、未实测任何更新、签名、验证、下载或网络操作。

## 一、已归档并复制选定文件的来源

| 上游 | 发布者 | 固定提交/版本 | 许可 | 归档目录 | 选定范围 |
| --- | --- | --- | --- | --- | --- |
| <https://github.com/theupdateframework/python-tuf>（标签 `v7.0.1`） | TUF 项目与贡献者（标签者与提交作者为 `Jussi Kukkonen <jkukkonen@google.com>`，提交者为 `GitHub <noreply@github.com>`） | annotated 标签对象 `c162c6113b90e26f6bffc81c59310384d68dcdd2`，标签时间戳 `1788264125 +0300`（`2026-09-01T15:02:05+03:00`），标签消息 `v7.0.1` 并附 PGP 签名；解引用提交 `49eb1da48c58cf0cbb0f2e490f7ad39fbd8c1f15`，作者与提交时间戳 `1788262376 +0300`（`2026-09-01T14:32:56+03:00`），提交主题 `Merge pull request #3003 from jku/release-prep-7.0.1` | 双许可 `MIT OR Apache-2.0`（根目录 `LICENSE` 为 Apache License 2.0，174 行、9,694 字节；`LICENSE-MIT` 为 MIT，21 行、1,086 字节；`README.md` 声明双许可；`pyproject.toml` 声明 `license = "Apache-2.0 OR MIT"` 与 `license-files = ["LICENSE", "LICENSE-MIT"]`；源码文件头使用 SPDX 标识 `MIT OR Apache-2.0`）；所选文件未改动任何字符 | [上游原文/python-tuf-v7.0.1（说明页）](../../../供应链/构建与发布信任链/TUF元数据验证与更新边界/上游原文/README.md)（文件位于专题 `上游原文/python-tuf-v7.0.1/`） | 共 90 个内容文件、654,036 字节、16,710 行：tuf 核心源码、序列化与发布脚本 21 个（180,876 字节、4,981 行）；根目录、许可与构建依赖声明 11 个（23,153 字节、525 行）；官方文档、ADR 与发布说明 22 个（103,404 字节、2,283 行）；示例、测试与测试数据 36 个（346,603 字节、8,921 行）。逐文件路径、字节、行数与 SHA-256 见 [上游原文/README.md](../../../供应链/构建与发布信任链/TUF元数据验证与更新边界/上游原文/README.md) 与 [SHA256SUMS.txt](../../../供应链/构建与发布信任链/TUF元数据验证与更新边界/上游原文/SHA256SUMS.txt) |

说明：

- 选取原则：围绕“元数据模型与签名阈值 → 可信元数据集合与回滚防护 → 更新器工作流、下载器与网络异常 → 仓库维护与发布校验脚本 → 构建依赖与双许可 → 官方文档、ADR 与发布说明 → 示例、测试模拟器与样本数据”选取 90 个文件。核心源码组包括 `tuf/api/_payload.py`、`tuf/api/metadata.py`、`tuf/api/dsse.py`、`tuf/api/exceptions.py`、`tuf/api/serialization/{__init__,json}.py`、`tuf/ngclient/{updater,config,fetcher,urllib3_fetcher,requests_fetcher}.py`、`tuf/ngclient/_internal/{trusted_metadata_set,proxy}.py`、包入口文件、`tuf/repository/{__init__,_repository}.py`、`tuf/ngclient/README.md` 与 `verify_release`；根目录与构建组包括两份许可、README、`pyproject.toml` 与全部 7 份 requirements 清单；文档组包括发布公告、变更日志、贡献与治理、安装与发布说明、安全策略、4 篇项目博文、3 篇 ADR、5 份 API 文档页面、文档索引与仓库库设计；示例测试组包括全部 12 个 examples 文件、18 个 tests 脚本/辅助模块与 6 个仓库元数据 JSON 样本。固定提交已无 legacy `tuf/client` 实现（1.0.0 起移除）。
- 原文按仓库相对路径原样存放于专题 `上游原文/python-tuf-v7.0.1/`，字节未做任何修改；所有文件通过固定提交的 `git -C sub_tuf cat-file blob HEAD:<路径>` 直接读取对象库写入，避免工作区换行转换；归档前后逐文件哈希与源克隆对象库一致。全部 90 个文件为 LF 换行、无 CR，全部非空且小于 5 MB，全部是合法 UTF-8；其中 8 个文件原始字节没有末尾换行，已按原样保留、不做补换行处理，清单见下文与 [上游原文/README.md](../../../供应链/构建与发布信任链/TUF元数据验证与更新边界/上游原文/README.md)。本库补写的专题 README、机制主文、五篇逐段注释、拆解注释索引、检测映射、上游原文 README 与本来源说明均另页写在知识库专题目录和来源说明目录中，不改动上游文件。
- 版本选择理由：`v7.0.1` 是上游发布的带独立对象的 annotated tag（`git cat-file -t refs/tags/v7.0.1` 返回 `tag`），标签消息为 `v7.0.1` 并附 PGP 签名，解引用提交为 `49eb1da48c58cf0cbb0f2e490f7ad39fbd8c1f15`；版本声明在三处互相一致：`tuf/__init__.py` 声明 `__version__ = "7.0.1"`，`pyproject.toml` 通过 `[tool.hatch.version] path = "tuf/__init__.py"` 动态读取版本，`docs/CHANGELOG.md` 首条发布为 `v7.0.1`。固定该提交后，专题中所有行号与机制描述均以其为准；归档保留 `pyproject.toml` 与 requirements 清单，但未安装或执行任何构建工具。
- 仓库规模说明：固定提交下仓库对象树共 171 个 blob（`git -C sub_tuf ls-tree -r HEAD` 口径），无 gitlink/非 blob；171 个文件中 `tuf/py.typed` 为 0 字节空文件，5 个 `docs/` 图片含 CR 且不是合法 UTF-8，0 个不小于 5 MB，40 个文件原始字节没有末尾换行；满足“非空、无 CR、小于 5 MB”的候选为 165 个。本专题归档 90 个文件，其余 81 个路径仅登记未复制。归档单文件最大为 `tuf/api/_payload.py`（66,522 字节、1,877 行，SHA-256 为 `21cb1a5022ce9b4f6739565507f220722fde3832d16b9cbe95c55984eb550e87`）。
- 许可注意：`LICENSE`（Apache License 2.0，174 行、9,694 字节）与 `LICENSE-MIT`（MIT，21 行、1,086 字节）均原样归档；`README.md` 明确声明双许可，`pyproject.toml` 使用 SPDX 表达式 `Apache-2.0 OR MIT` 并列出两个许可文件，源码文件头为 `MIT OR Apache-2.0`。本专题只引用许可文本与发布声明，未对许可文本作法律解释；本库自写 Markdown 按项目约定采用 MIT，归档文件、逐行节选与中文注释的再分发应自行核实双许可的选择与保留义务。
- 引用入口：[专题 README](../../../供应链/构建与发布信任链/TUF元数据验证与更新边界/README.md)、[机制与源码拆解](../../../供应链/构建与发布信任链/TUF元数据验证与更新边界/机制与源码拆解.md)、[检测映射](../../../供应链/构建与发布信任链/TUF元数据验证与更新边界/检测映射.md)、[拆解注释索引](../../../供应链/构建与发布信任链/TUF元数据验证与更新边界/拆解注释/README.md)、[上游原文 README](../../../供应链/构建与发布信任链/TUF元数据验证与更新边界/上游原文/README.md) 与 [SHA256SUMS.txt](../../../供应链/构建与发布信任链/TUF元数据验证与更新边界/上游原文/SHA256SUMS.txt)。

完整 90 个归档文件清单（路径相对 `python-tuf-v7.0.1/`，行数按 `splitlines()` 口径统计）：

| 分组 | 路径 | 字节 | 行数 |
| --- | --- | ---: | ---: |
| tuf 核心源码、序列化与发布脚本 | `tuf/__init__.py` | 197 | 7 |
| tuf 核心源码、序列化与发布脚本 | `tuf/api/__init__.py` | 113 | 2 |
| tuf 核心源码、序列化与发布脚本 | `tuf/api/_payload.py` | 66522 | 1877 |
| tuf 核心源码、序列化与发布脚本 | `tuf/api/dsse.py` | 4542 | 156 |
| tuf 核心源码、序列化与发布脚本 | `tuf/api/exceptions.py` | 2041 | 72 |
| tuf 核心源码、序列化与发布脚本 | `tuf/api/metadata.py` | 14885 | 418 |
| tuf 核心源码、序列化与发布脚本 | `tuf/api/serialization/__init__.py` | 1870 | 58 |
| tuf 核心源码、序列化与发布脚本 | `tuf/api/serialization/json.py` | 3817 | 107 |
| tuf 核心源码、序列化与发布脚本 | `tuf/ngclient/README.md` | 972 | 22 |
| tuf 核心源码、序列化与发布脚本 | `tuf/ngclient/__init__.py` | 544 | 18 |
| tuf 核心源码、序列化与发布脚本 | `tuf/ngclient/_internal/__init__.py` | 113 | 2 |
| tuf 核心源码、序列化与发布脚本 | `tuf/ngclient/_internal/proxy.py` | 3455 | 101 |
| tuf 核心源码、序列化与发布脚本 | `tuf/ngclient/_internal/trusted_metadata_set.py` | 20692 | 529 |
| tuf 核心源码、序列化与发布脚本 | `tuf/ngclient/config.py` | 2173 | 56 |
| tuf 核心源码、序列化与发布脚本 | `tuf/ngclient/fetcher.py` | 4684 | 140 |
| tuf 核心源码、序列化与发布脚本 | `tuf/ngclient/requests_fetcher.py` | 5747 | 161 |
| tuf 核心源码、序列化与发布脚本 | `tuf/ngclient/updater.py` | 24311 | 580 |
| tuf 核心源码、序列化与发布脚本 | `tuf/ngclient/urllib3_fetcher.py` | 4048 | 121 |
| tuf 核心源码、序列化与发布脚本 | `tuf/repository/__init__.py` | 514 | 13 |
| tuf 核心源码、序列化与发布脚本 | `tuf/repository/_repository.py` | 10070 | 277 |
| tuf 核心源码、序列化与发布脚本 | `verify_release` | 9566 | 264 |
| 根目录、许可与构建依赖声明 | `LICENSE` | 9694 | 174 |
| 根目录、许可与构建依赖声明 | `LICENSE-MIT` | 1086 | 21 |
| 根目录、许可与构建依赖声明 | `README.md` | 6595 | 114 |
| 根目录、许可与构建依赖声明 | `pyproject.toml` | 4069 | 152 |
| 根目录、许可与构建依赖声明 | `requirements/build.txt` | 133 | 4 |
| 根目录、许可与构建依赖声明 | `requirements/dev.txt` | 41 | 4 |
| 根目录、许可与构建依赖声明 | `requirements/docs.txt` | 193 | 8 |
| 根目录、许可与构建依赖声明 | `requirements/lint.txt` | 344 | 14 |
| 根目录、许可与构建依赖声明 | `requirements/main.txt` | 389 | 10 |
| 根目录、许可与构建依赖声明 | `requirements/pinned.txt` | 409 | 16 |
| 根目录、许可与构建依赖声明 | `requirements/test.txt` | 200 | 8 |
| 官方文档、ADR 与发布说明 | `docs/1.0.0-ANNOUNCEMENT.md` | 2145 | 41 |
| 官方文档、ADR 与发布说明 | `docs/CHANGELOG.md` | 34609 | 916 |
| 官方文档、ADR 与发布说明 | `docs/CONTRIBUTING.rst` | 2135 | 75 |
| 官方文档、ADR 与发布说明 | `docs/GOVERNANCE.md` | 2561 | 46 |
| 官方文档、ADR 与发布说明 | `docs/INSTALLATION.rst` | 4369 | 123 |
| 官方文档、ADR 与发布说明 | `docs/MAINTAINERS.txt` | 1023 | 39 |
| 官方文档、ADR 与发布说明 | `docs/RELEASE.md` | 2580 | 54 |
| 官方文档、ADR 与发布说明 | `docs/SECURITY.md` | 728 | 7 |
| 官方文档、ADR 与发布说明 | `docs/_posts/2022-05-04-ngclient-design.md` | 4701 | 46 |
| 官方文档、ADR 与发布说明 | `docs/_posts/2022-06-15-testing-ngclient.md` | 8357 | 120 |
| 官方文档、ADR 与发布说明 | `docs/_posts/2022-10-21-python-tuf-security-assessment.md` | 5039 | 103 |
| 官方文档、ADR 与发布说明 | `docs/_posts/2023-01-24-securesystemslib-signer-api.md` | 5484 | 90 |
| 官方文档、ADR 与发布说明 | `docs/adr/0006-where-to-implemenent-model-serialization.md` | 6404 | 116 |
| 官方文档、ADR 与发布说明 | `docs/adr/0008-accept-unrecognised-fields.md` | 2675 | 58 |
| 官方文档、ADR 与发布说明 | `docs/adr/0010-repository-library-design.md` | 6232 | 136 |
| 官方文档、ADR 与发布说明 | `docs/api/api-reference.rst` | 1310 | 34 |
| 官方文档、ADR 与发布说明 | `docs/api/tuf.api.metadata.root.rst` | 83 | 4 |
| 官方文档、ADR 与发布说明 | `docs/api/tuf.api.metadata.targets.rst` | 89 | 4 |
| 官方文档、ADR 与发布说明 | `docs/api/tuf.api.rst` | 344 | 20 |
| 官方文档、ADR 与发布说明 | `docs/api/tuf.ngclient.rst` | 545 | 19 |
| 官方文档、ADR 与发布说明 | `docs/index.md` | 303 | 6 |
| 官方文档、ADR 与发布说明 | `docs/repository-library-design.md` | 11688 | 226 |
| 示例、测试与测试数据 | `examples/README.md` | 141 | 6 |
| 示例、测试与测试数据 | `examples/client/README.md` | 1380 | 46 |
| 示例、测试与测试数据 | `examples/client/client` | 5315 | 186 |
| 示例、测试与测试数据 | `examples/manual_repo/basic_repo.py` | 14629 | 352 |
| 示例、测试与测试数据 | `examples/manual_repo/hashed_bin_delegation.py` | 8900 | 225 |
| 示例、测试与测试数据 | `examples/manual_repo/succinct_hash_bin_delegations.py` | 6531 | 174 |
| 示例、测试与测试数据 | `examples/repository/README.md` | 1053 | 25 |
| 示例、测试与测试数据 | `examples/repository/_simplerepo.py` | 8651 | 237 |
| 示例、测试与测试数据 | `examples/repository/repo` | 4485 | 142 |
| 示例、测试与测试数据 | `examples/uploader/README.md` | 1722 | 44 |
| 示例、测试与测试数据 | `examples/uploader/_localrepo.py` | 5172 | 139 |
| 示例、测试与测试数据 | `examples/uploader/uploader` | 4263 | 140 |
| 示例、测试与测试数据 | `tests/repository_data/repository/metadata/role1.json` | 1252 | 49 |
| 示例、测试与测试数据 | `tests/repository_data/repository/metadata/role2.json` | 387 | 15 |
| 示例、测试与测试数据 | `tests/repository_data/repository/metadata/root.json` | 3396 | 87 |
| 示例、测试与测试数据 | `tests/repository_data/repository/metadata/snapshot.json` | 515 | 25 |
| 示例、测试与测试数据 | `tests/repository_data/repository/metadata/targets.json` | 1624 | 61 |
| 示例、测试与测试数据 | `tests/repository_data/repository/metadata/timestamp.json` | 557 | 23 |
| 示例、测试与测试数据 | `tests/repository_simulator.py` | 15290 | 436 |
| 示例、测试与测试数据 | `tests/simple_server.py` | 651 | 18 |
| 示例、测试与测试数据 | `tests/test_api.py` | 52050 | 1264 |
| 示例、测试与测试数据 | `tests/test_fetcher_ng.py` | 8796 | 242 |
| 示例、测试与测试数据 | `tests/test_metadata_eq_.py` | 6837 | 184 |
| 示例、测试与测试数据 | `tests/test_metadata_generation.py` | 684 | 25 |
| 示例、测试与测试数据 | `tests/test_metadata_serialization.py` | 33255 | 601 |
| 示例、测试与测试数据 | `tests/test_proxy_environment.py` | 8293 | 217 |
| 示例、测试与测试数据 | `tests/test_repository.py` | 9252 | 255 |
| 示例、测试与测试数据 | `tests/test_trusted_metadata_set.py` | 23503 | 566 |
| 示例、测试与测试数据 | `tests/test_updater_consistent_snapshot.py` | 9341 | 254 |
| 示例、测试与测试数据 | `tests/test_updater_delegation_graphs.py` | 23815 | 629 |
| 示例、测试与测试数据 | `tests/test_updater_fetch_target.py` | 8351 | 231 |
| 示例、测试与测试数据 | `tests/test_updater_key_rotations.py` | 11835 | 282 |
| 示例、测试与测试数据 | `tests/test_updater_ng.py` | 14915 | 391 |
| 示例、测试与测试数据 | `tests/test_updater_top_level_update.py` | 34539 | 904 |
| 示例、测试与测试数据 | `tests/test_updater_validation.py` | 2460 | 76 |
| 示例、测试与测试数据 | `tests/utils.py` | 12763 | 370 |

## 二、仅登记来源、未复制全文的来源

| 上游/内容 | 固定版本 | 未复制原因 | 库内处理 |
| --- | --- | --- | --- |
| 仓库中未选的 81 个路径：`.github/` 14 个（工作流、模板、Dependabot 配置、一致性客户端脚本等）；根目录 4 个（`.gitattributes`、`.gitignore`、`.readthedocs.yaml`、`tox.ini`）；`docs/` 28 个（10 个顶层文档/配置/图片、1 篇 1.0.0 发布博文、9 个 ADR 相关文件即 7 篇未选 ADR 与索引/模板、8 个未选 API rst 页面，其中 5 张图片含 CR 且非 UTF-8）；`tests/` 34 个（3 个测试根模块、`tests/generated_data/` 6 个、`tests/repository_data/client/` 7 个、`tests/repository_data/fishy_rolenames/` 7 个、`tests/repository_data/keystore/` 7 个、`tests/repository_data/repository/` 剩余 4 个）；`tuf/py.typed` 1 个 0 字节空文件 | 标签 `v7.0.1` 中未选部分 | 本次为静态机制拆解，专题归档上限为 90 文件；主线聚焦核心源码、许可与构建元数据、官方发布文档和代表性示例/测试/样本；其余 CI 工作流、历史生成数据、客户端样本、模糊角色名样本、密钥库文件与图片属于外围、重复性或二进制内容 | 主文与注释只在已归档调用点、示例、测试文本与文档处描述；`tests/generated_data/` 与 `generate_md.py` 未归档，元数据生成器细节未逐行核对；`tests/repository_data/client/`、`fishy_rolenames/` 与 `keystore/` 的客户端完整样本与密钥文件未复制；`.github/` 工作流全文未核对，发布流程仅按 `docs/RELEASE.md` 与 `verify_release` 文本说明；5 张设计图片未归档，`repository-library-design.md` 的图示只能按正文描述 |
| `tuf/py.typed` | 固定为提交 `49eb1da48c58cf0cbb0f2e490f7ad39fbd8c1f15` 的对象 | 0 字节空文件，不满足归档“非空”条件 | 未归档、未写入清单；其存在仅通过仓库对象树计数与 `pyproject.toml` 打包范围间接体现，不参与任何文本分析 |
| 5 个 `docs/` 图片：`repository-library-design-ownership.jpg`、`repository-library-design-usage.jpg`、`tuf-horizontal-white.png`、`tuf-icon-200.png`、`tuf-icon-32.png` | 标签 `v7.0.1` 中上述路径 | 二进制文件含 CR 且不是合法 UTF-8，不满足本专题归档口径 | 未归档；只在仓库对象树统计中登记数量与原因，未解析图像内容、未从图片推断任何设计细节 |
| legacy `tuf/client` 实现与旧版 `repository_tool`/`repository_lib` | 不存在于固定提交 `v7.0.1` | 1.0.0 起已从仓库移除；`docs/1.0.0-ANNOUNCEMENT.md` 与 `docs/CHANGELOG.md` 有文字记录 | 主文与注释按归档源码描述 `tuf.api`、`tuf.ngclient` 与 `tuf.repository`；旧客户端内部实现与迁移行为未核对，只按发布公告与 ADR 文字说明 |
| 第三方运行时、构建与测试依赖：`securesystemslib`（含 `cryptography`、`cffi`、`pycparser`）、`urllib3`、`requests`、`hatchling`、`build`、`tox`、`coverage`、`freezegun`、Python 标准库测试运行器与各平台 TLS 证书存储 | 未归档、未安装；文本声明见 `pyproject.toml` 与 `requirements/*.txt` | 属于第三方库、构建工具与运行环境，不在固定提交源码树内；本专题不安装不运行、不执行构建或测试 | 只读取 `pyproject.toml`、requirements 清单、`tuf/ngclient/*_fetcher.py` 的调用点与文档文本；第三方内部实现、摘要/签名算法实现、TLS 证书库差异、代理行为与依赖漏洞情况未核对，未访问 PyPI 或依赖仓库 |
| TUF 规范、TAP 提案、GHSA 安全公告、OSTIF/X41 审计报告原文、GitHub release 与 PyPI 发布物 | 未取得、未固定 | 不属于固定提交的源码树；本专题不访问网络、不下载发布物、不验证签名 | 仅按归档源码、`docs/CHANGELOG.md`、`docs/SECURITY.md`、`docs/RELEASE.md`、`docs/INSTALLATION.rst` 与 2022 年安全评估博文中的上游文字说明；规范条文、TAP 全文、GHSA 公告、审计 PDF 与发布包未逐项核对，PGP 签名未验证 |
| Sigma、YARA、Suricata 检测规则与 SIEM 查询语言 | 无（未取得、未固定） | 检测规则不属于本专题固定归档的源码仓库；任务约束下只归档选定上游原文，不保存规则文件 | 仅在 [检测映射](../../../供应链/构建与发布信任链/TUF元数据验证与更新边界/检测映射.md) 第 6 节以文字草稿列出查询与验证方向，明确未执行、未实测，不是可部署规则 |
| 真实更新仓库、TUF 密钥、签名、目标文件、业务日志、宿主应用服务、生产配置与网络数据 | 未取得、未固定 | 不属于固定源码提交；本专题不启动进程、不安装包、不访问网络、不接触真实密钥或目标内容 | 只在模型字段、阈值、长度上限、错误码、异常类、测试断言与检测映射中描述静态可见线索；真实仓库部署、密钥托管、运行态日志与网络流量未核对 |

## 三、取得方式与校验

- 来源固定为 GitHub 仓库 `theupdateframework/python-tuf` 标签 `v7.0.1` 解引用的提交 `49eb1da48c58cf0cbb0f2e490f7ad39fbd8c1f15`。本次在仓库外的只读浅克隆目录 `sub_tuf` 中核对（未重新克隆、未检出历史与其它分支，`git -C sub_tuf rev-list --count HEAD` 为 1），取得与归档日期 2026-12-23。核对时 `git -C sub_tuf cat-file -t v7.0.1` 返回 `tag`，说明该标签是带独立对象的 annotated tag；`git -C sub_tuf cat-file -p refs/tags/v7.0.1` 得到标签对象 `c162c6113b90e26f6bffc81c59310384d68dcdd2`、标签者 `Jussi Kukkonen <jkukkonen@google.com>`、标签时间戳 `1788264125 +0300`（`2026-09-01T15:02:05+03:00`）、标签消息 `v7.0.1` 并附 PGP 签名；解引用提交为 `49eb1da48c58cf0cbb0f2e490f7ad39fbd8c1f15`，提交作者为 `Jussi Kukkonen <jkukkonen@google.com>`、提交者为 `GitHub <noreply@github.com>`，提交时间戳 `1788262376 +0300`（`2026-09-01T14:32:56+03:00`），提交主题 `Merge pull request #3003 from jku/release-prep-7.0.1`，提交对象另带 `gpgsig`；标签 PGP 签名与提交签名均未验证。未使用标签压缩包归档，而是按路径精选 90 个文件；选定文件全部经 `git -C sub_tuf cat-file blob HEAD:<路径>` 从对象库读取原始字节，不经工作区换行转换。全部 Git 调用均为只读命令，未对 `sub_tuf` 或知识库仓库执行任何写操作。
- 归档目录 `上游原文/` 下的 `SHA256SUMS.txt` 列出 90 个内容文件的 SHA-256，路径相对 `上游原文/`（形如 `python-tuf-v7.0.1/LICENSE`），每行以两个空格分隔 64 位小写十六进制哈希与路径，按完整路径码点排序，UTF-8 无 BOM、LF 换行、末尾有换行；不包含 `上游原文/README.md` 与校验文件自身。`SHA256SUMS.txt` 共 90 行、10,264 字节，其自身 SHA-256 为 `6c98fc8c47c2e99ddffc7de9d2aeaa7da17e9e56f47e2b47a7bf1bf5412dd96c`，首行为 `d3174ad63e721d4c9dccb8ad4320848992d314369bc46319720b5802c9153fe9  python-tuf-v7.0.1/LICENSE`，末行为 `294eb32e42f9f8db37ca5ba22ee75b34060b052b2415c9c75ec604a0566d4334  python-tuf-v7.0.1/verify_release`。
- 生成后用 Python `hashlib.sha256` 重新计算并逐项比较，90 个文件全部一致，0 个不匹配；归档文件与源克隆固定提交对象逐字节一致；全部 90 个文件为 LF 换行、无 CR、非空、小于 5 MB 且为合法 UTF-8。8 个原始字节无末尾换行的文件已按原字节保留：`python-tuf-v7.0.1/docs/_posts/2023-01-24-securesystemslib-signer-api.md`、`python-tuf-v7.0.1/requirements/dev.txt`、`python-tuf-v7.0.1/tests/repository_data/repository/metadata/role1.json`、`python-tuf-v7.0.1/tests/repository_data/repository/metadata/role2.json`、`python-tuf-v7.0.1/tests/repository_data/repository/metadata/root.json`、`python-tuf-v7.0.1/tests/repository_data/repository/metadata/snapshot.json`、`python-tuf-v7.0.1/tests/repository_data/repository/metadata/targets.json`、`python-tuf-v7.0.1/tests/repository_data/repository/metadata/timestamp.json`。复验方法：在 `上游原文/` 目录下执行 `sha256sum -c SHA256SUMS.txt`（按相对 `上游原文/` 解析路径），或使用 Python 读取 `SHA256SUMS.txt` 逐行计算比对；校验清单自身时单独计算 `SHA256SUMS.txt` 的 SHA-256 并对照上文数值；核对单文件行范围时按 `上游原文/python-tuf-v7.0.1/` 的 1-based 闭区间逐行比较。
- 体量：共 90 个内容文件、654,036 字节、16,710 行；单文件最大 `tuf/api/_payload.py`（66,522 字节、1,877 行），全部小于 5 MB。分组为 tuf 核心源码、序列化与发布脚本 21 个 / 180,876 字节 / 4,981 行；根目录、许可与构建依赖声明 11 个 / 23,153 字节 / 525 行；官方文档、ADR 与发布说明 22 个 / 103,404 字节 / 2,283 行；示例、测试与测试数据 36 个 / 346,603 字节 / 8,921 行。逐文件明细见 [上游原文/README.md](../../../供应链/构建与发布信任链/TUF元数据验证与更新边界/上游原文/README.md)。
- 本专题共有 11 个自写 Markdown 文件（专题 README、机制与源码拆解、五篇逐段注释、拆解注释索引、检测映射、上游原文 README、本来源说明）。五篇注释共 130 处节选、覆盖 53 个不同归档文件（篇目节选数依次为 28、24、24、26、28，均在 15～28 处范围内）；机制主文为 16 个二级章节，检测映射为 7 个二级章节并包含 C1～C9 行为链。发布前本地校验脚本检查了 UTF-8 无 BOM、LF、末尾换行、零宽字符、禁用语汇、代码围栏配对、五篇注释的节选数量与逐行原文一致性、检测映射的声明句与章节结构、相对链接存在性，以及 `SHA256SUMS.txt` 与归档文件集合逐项复算，结果以发布前本地校验为准。临时浅克隆、统计产物与构建/自检脚本保存在仓库外的会话工作目录（`sub_tuf/`、`tuf_*` 等工作区临时文件），不在知识库正文中建立链接。
- 归档中 6 个文件、共 8 处含上游自带的遗留标记词（英文字母 T、O、D、O 连写，本说明不复现原字面量），属于本专题自写文档的禁用语汇：`tuf/api/dsse.py` 第 140 行，`tuf/ngclient/_internal/proxy.py` 第 15 行，`examples/client/client` 第 27 行，`examples/repository/repo` 第 92 行，`examples/uploader/uploader` 第 30、37 行，`tests/test_trusted_metadata_set.py` 第 515、520 行。五篇注释的节选区间均已避开这些行，自写文档也不复现原词；归档原文保持原样。归档文件非 UTF-8 为 0；仓库中 5 张 `docs/` 图片不是合法 UTF-8 且含 CR，仅登记未归档。

## 四、未执行声明

- 未安装、未编译、未启动、未执行 python-tuf、`securesystemslib`、`urllib3`、`requests`、`hatchling`、`build`、`tox`、`coverage`、`freezegun`、`cryptography`、`cffi`、`pycparser` 或任何依赖、构建工具、测试运行器、示例脚本、发布脚本、诊断脚本与本地服务；未执行任何 `pip install`、`tox`、`unittest`、`python -m build` 或 `verify_release`。
- 未实际运行任何 TUF 客户端或仓库流程：未实例化 `Updater`、`TrustedMetadataSet`、`Metadata` 或 `Repository`，未执行 `refresh()`、`update_root()`、`update_timestamp()`、`update_snapshot()`、`update_targets()`、`get_targetinfo()`、`download_target()`、`sign()`、`verify_delegate()`、`do_snapshot()`、`do_timestamp()`，未生成、下载、签名或验证任何根、时间戳、快照、目标元数据或目标文件，未执行任何下载器网络请求、代理连接、根轮换、回滚攻击复现、委托图遍历、长度上限测试或哈希校验实验。
- 未执行 [检测映射](../../../供应链/构建与发布信任链/TUF元数据验证与更新边界/检测映射.md) 中的任何查询方向、隔离验证设计或行为链观测；这些内容仅为静态设计草稿，不是可部署的 Sigma、YARA、Suricata 或 SIEM 规则，全部未执行、未实测。
- 所有“规范版本”“阈值与签名结果”“根双签”“回滚防护”“中间元数据”“长度上限”“委托遍历与防环”“下载器异常映射”“原子写入”“快照/时间戳版本更新”“发布校验深比较”等结论均来自固定提交源码文本、仓库文档、示例、测试与构建元数据的静态阅读；运行时行为、异常实际抛出、I/O 与网络效果、第三方库内部实现、TLS 证书来源、平台差异与部署环境影响未实测，全部结论未执行、未实测。

## 五、已知缺口

- **未归档文件造成的缺口**：未选的 81 个路径未复制、未逐文件核对。其中 `.github/` 14 个未归档，工作流、模板与一致性客户端脚本无法逐行核对，发布流程只能按 `docs/RELEASE.md` 与 `verify_release` 文本说明；根目录 4 个未归档，`.gitignore`、`tox.ini` 等配置仅从文档和 `pyproject.toml` 间接了解；`docs/` 28 个未归档，1.0.0 发布博文、7 篇未选 ADR、8 个未选 API rst 页面、文档配置与 5 张图片未核对，API 页面中未归档部分与设计图片内容只能按已归档索引和正文推断；`tests/` 34 个未归档，`tests/generated_data/` 及其生成脚本、`client/` 完整测试仓库样本、`fishy_rolenames/` 异常角色名样本、`keystore/` 密钥文件与 `repository/` 其余目标文件未核对；`tuf/py.typed` 为空文件未归档。
- **版本与外部来源缺口**：只固定 `v7.0.1` 一个提交，浅克隆仅含该提交（`rev-list --count HEAD` 为 1），对象树 171 个条目均为 blob、无 git 子模块（gitlink）或其它树对象；未检出历史和其它分支，无法对 v7.0.1 的五项修复、v7.0.0 的 GHSA 修复、旧版本差异、PR 讨论与后续提交做 diff 或逐条验证；标签与提交的 PGP 签名未验证，TUF 规范、TAP 提案、GHSA 公告、OSTIF/X41 审计 PDF、GitHub release 与 PyPI 发布物均未访问；`docs/CHANGELOG.md`、`docs/SECURITY.md`、`docs/RELEASE.md`、`docs/INSTALLATION.rst` 与 2022 年安全评估博文中的声明、响应流程和平台支持描述均属上游文本，未在本地复测。
- **源码与文档静态差异（专题保留差异并以固定提交源码为准）**：`tuf/ngclient/README.md` 第 11-12 行仍写“默认使用 Requests 实现”，且第 20-22 行称旧 `tuf.client` 未来弃用；固定提交的 `Updater.__init__()`（`tuf/ngclient/updater.py` 第 126-131 行）实际默认实例化 `Urllib3Fetcher`，`requests_fetcher.py` 文档也声明自身已弃用，且仓库中已无 legacy `tuf/client`。2022-05-04 的 ngclient 设计博文同样写 Requests 默认，属于历史文本；2023-01-24 的签名 API 博文结尾说明新签名接口当时尚未在 python-tuf 启用，也属于历史说明。`tuf/api/dsse.py` 标注简单信封为实验性，`tuf/repository` 标注不属于稳定 API，`RequestsFetcher` 已弃用；这些状态边界未通过运行验证。
- **字节、编码与标记词缺口**：8 个归档文件原始字节没有末尾换行，已按原样保留并在归档说明与 `SHA256SUMS.txt` 中体现；5 个 `docs/` 图片不是合法 UTF-8 且含 CR，只登记未归档；归档内全部文件为合法 UTF-8（非 UTF-8 归档文件为 0）；6 个归档文件、8 处含上游自带遗留标记词（英文字母 T、O、D、O 连写，本说明不复现原字面量），位置为 `tuf/api/dsse.py` 第 140 行，`tuf/ngclient/_internal/proxy.py` 第 15 行，`examples/client/client` 第 27 行，`examples/repository/repo` 第 92 行，`examples/uploader/uploader` 第 30、37 行，`tests/test_trusted_metadata_set.py` 第 515、520 行；五篇注释节选均已避开对应行，但若未来手工摘录这些文件仍需继续避让；归档禁用语汇只做本地文本扫描，未对上游原文做清理或重写，不能把归档说明中的“未复现原词”理解为上游文件不含该词。
- **静态机制边界与未实测风险**：TUF 客户端安全依赖初始 `root.json` 来自可信交付渠道（`bootstrap`），若应用从网络首次信任或把可写缓存当作信任锚，元数据阈值与回滚防护无法阻止最初的信任替换；时间戳中的长度哈希字段可选、`MetaFile` 校验只检查已填写字段、下载长度上限与配置数值有关；`max_root_rotations` 默认 256、`max_delegations` 默认 32 只按源码文本说明，未做压力或边界实测；`verify_release` 依赖网络、干净克隆、`build` 与 `gpg`，未运行且其深比较结果受构建可复现性影响；检测映射的日志线索基于源码中的 `logging` 调用点与异常类，未采集任何真实日志、未部署规则、未验证告警效果。
