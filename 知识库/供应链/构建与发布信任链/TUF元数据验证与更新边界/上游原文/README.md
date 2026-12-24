# 上游原文说明：python-tuf v7.0.1

本目录保存从 `theupdateframework/python-tuf` 固定版本选取的 90 个上游文件，供 [机制与源码拆解](../机制与源码拆解.md)、[检测映射](../检测映射.md) 与 [拆解注释](../拆解注释/README.md) 做行号核对。全部内容为静态阅读与本地文件哈希校验，未安装、未编译、未启动或执行 python-tuf、任何依赖、示例、测试或发布脚本，未运行任何更新、签名、验证、下载、构建或探测，结论未执行、未实测。

## 固定版本与许可

- 上游仓库：<https://github.com/theupdateframework/python-tuf>
- 标签：`v7.0.1`（annotated tag，`git cat-file -t refs/tags/v7.0.1` 返回 `tag`）
- 标签对象：`c162c6113b90e26f6bffc81c59310384d68dcdd2`
- 标签者：`Jussi Kukkonen <jkukkonen@google.com>`
- 标签时间：时间戳 `1788264125 +0300`（`2026-09-01T15:02:05+03:00`，UTC 为 `2026-09-01T12:02:05+00:00`）
- 标签消息：`v7.0.1`（附 PGP 签名，未验证签名）
- 解引用提交：`49eb1da48c58cf0cbb0f2e490f7ad39fbd8c1f15`
- 提交作者：`Jussi Kukkonen <jkukkonen@google.com>`；提交者：`GitHub <noreply@github.com>`
- 作者与提交时间：`1788262376 +0300`（`2026-09-01T14:32:56+03:00`，UTC 为 `2026-09-01T11:32:56+00:00`）
- 提交主题：`Merge pull request #3003 from jku/release-prep-7.0.1`（提交对象另带 `gpgsig`，未验证）
- 取得与归档日期：2026-12-23
- 版本声明：`tuf/__init__.py` 声明 `__version__ = "7.0.1"`；`pyproject.toml` 的版本为动态，`[tool.hatch.version] path = "tuf/__init__.py"`；`docs/CHANGELOG.md` 首条发布为 `v7.0.1`
- 许可：根目录 `LICENSE`（Apache License 2.0，174 行、9,694 字节）与 `LICENSE-MIT`（MIT，21 行、1,086 字节）；`README.md` 声明双许可 MIT + Apache 2.0；`pyproject.toml` 声明 `license = "Apache-2.0 OR MIT"` 与 `license-files = ["LICENSE", "LICENSE-MIT"]`；源码文件头使用 SPDX 标识 `MIT OR Apache-2.0`

固定提交下仓库对象树共 171 个 blob（`git -C sub_tuf ls-tree -r HEAD` 口径），无 gitlink/非 blob 条目；171 个文件中 `tuf/py.typed` 是 0 字节空文件，5 个 `docs/` 图片含 CR 且不是合法 UTF-8，0 个不小于 5 MB；全仓共 40 个文件原始字节没有末尾换行。满足“非空、无 CR、小于 5 MB”的候选为 165 个，本目录归档其中 90 个文件，共 654,036 字节、16,710 行；其余 81 个路径仅登记未复制，范围见下一节。归档仓库不包含 legacy `tuf/client` 实现（1.0.0 起已移除），固定提交仅有 `tuf/api`、`tuf/ngclient`、`tuf/repository`。

## 选取与排除

选取原则是保留“核心元数据模型与序列化 → 客户端更新流程与下载器 → 仓库维护抽象与发布校验脚本 → 根目录许可与构建依赖声明 → 官方文档、ADR 与发布说明 → 示例、测试与代表性元数据样本”这条链路上可直接引用的文件。核心源码组归档 21 个：`tuf/api` 的元数据容器、载荷模型、DSSE 与异常，序列化抽象与 JSON 实现，`tuf/ngclient` 的 Updater、可信元数据集、配置、下载器与代理处理，`tuf/repository` 的抽象维护接口，以及 `verify_release`。根目录与构建组归档 11 个：两份许可、README、`pyproject.toml` 与 7 份 requirements 清单。文档组归档 22 个：变更日志、发布与安装说明、安全策略、贡献与治理、维护者名单、1.0.0 发布公告、4 篇项目博文、3 篇 ADR、5 份 API 文档页面、文档索引与仓库库设计。示例测试组归档 36 个：12 个 examples 文件、18 个 tests 脚本与辅助模块、6 个仓库元数据 JSON 样本。

未归档的 81 个路径按目录分布为：`.github/` 14 个（工作流模板、issue 与 PR 模板、Dependabot 配置、一致性客户端脚本等）；根目录 4 个（`.gitattributes`、`.gitignore`、`.readthedocs.yaml`、`tox.ini`）；`docs/` 28 个（10 个顶层文档/配置/图片、1 篇 1.0.0 发布博文、9 个 ADR 相关文件（7 篇未选 ADR 与索引、模板）、8 个未选 API rst 页面，其中 5 张图片含 CR 且非 UTF-8）；`tests/` 34 个（3 个测试根模块、`tests/generated_data/` 6 个、`client/` 7 个、`fishy_rolenames/` 7 个、`keystore/` 7 个、`repository/` 剩余 4 个）；`tuf/py.typed` 1 个 0 字节空文件。`examples/` 与 `requirements/` 已全部归档，`tuf/` 中仅 `py.typed` 未选；但 `.github/`、`tests/generated_data/`、`tests/repository_data/client`、`tests/repository_data/fishy_rolenames`、`tests/repository_data/keystore` 等外围路径未复制。

本目录 90 个归档文件全部由 `git -C sub_tuf cat-file blob HEAD:<路径>` 从固定提交对象库读取原始字节，而不是复制工作区文件；全部为 LF 换行、无 CR，0 个空文件，全部小于 5 MB；全部为合法 UTF-8。其中 8 个文件原始字节没有末尾换行，按原样保留：`python-tuf-v7.0.1/docs/_posts/2023-01-24-securesystemslib-signer-api.md`、`python-tuf-v7.0.1/requirements/dev.txt`、`python-tuf-v7.0.1/tests/repository_data/repository/metadata/role1.json`、`python-tuf-v7.0.1/tests/repository_data/repository/metadata/role2.json`、`python-tuf-v7.0.1/tests/repository_data/repository/metadata/root.json`、`python-tuf-v7.0.1/tests/repository_data/repository/metadata/snapshot.json`、`python-tuf-v7.0.1/tests/repository_data/repository/metadata/targets.json`、`python-tuf-v7.0.1/tests/repository_data/repository/metadata/timestamp.json`。单文件最大为 `tuf/api/_payload.py`（66,522 字节、1,877 行，SHA-256 为 `21cb1a5022ce9b4f6739565507f220722fde3832d16b9cbe95c55984eb550e87`）。

## 分组体量

| 分组 | 文件数 | 字节数 | 行数 |
| --- | ---: | ---: | ---: |
| tuf 核心源码、序列化与发布脚本 | 21 | 180876 | 4981 |
| 根目录、许可与构建依赖声明 | 11 | 23153 | 525 |
| 官方文档、ADR 与发布说明 | 22 | 103404 | 2283 |
| 示例、测试与测试数据 | 36 | 346603 | 8921 |
| 合计 | 90 | 654036 | 16710 |

四个分组合计 90 个文件、654,036 字节、16,710 行；单文件最大 `tuf/api/_payload.py`（66,522 字节、1,877 行），全部小于 5 MB。行数按 `splitlines()` 口径统计；除上述 8 个无末尾换行文件外，其余文件以 LF 结尾。归档文件本身未做任何字符改动。

## 校验文件说明

`SHA256SUMS.txt` 位于本目录，共 90 行、10,264 字节，自身 SHA-256 为 `6c98fc8c47c2e99ddffc7de9d2aeaa7da17e9e56f47e2b47a7bf1bf5412dd96c`。清单每行格式为“64 位小写十六进制 SHA-256 + 两个空格 + 相对 `上游原文/` 的路径”，路径形如 `python-tuf-v7.0.1/LICENSE`；首行为 `d3174ad63e721d4c9dccb8ad4320848992d314369bc46319720b5802c9153fe9  python-tuf-v7.0.1/LICENSE`，末行为 `294eb32e42f9f8db37ca5ba22ee75b34060b052b2415c9c75ec604a0566d4334  python-tuf-v7.0.1/verify_release`，按完整路径码点排序。清单不包含本说明文件与自身。校验时在 `上游原文/` 目录执行 `sha256sum -c SHA256SUMS.txt` 或使用等价工具，应全部通过；若手动核对，可对任一文件计算 SHA-256 后与清单对应行比较。清单只证明字节完整性，不证明上游语义或运行结果；本专题未安装或执行任何归档文件。

## 标记词与禁用语汇说明

归档文件中有 6 个文件、共 8 处含上游自带的遗留标记词（均为英文字母 T、O、D、O 连写的标记，本说明不复现原字面量），属于本专题自写文档的禁用语汇；这些位置分别是 `tuf/api/dsse.py` 第 140 行；`tuf/ngclient/_internal/proxy.py` 第 15 行；`examples/client/client` 第 27 行；`examples/repository/repo` 第 92 行；`examples/uploader/uploader` 第 30、37 行；`tests/test_trusted_metadata_set.py` 第 515、520 行。五篇注释的节选区间均已避开这些行，全部自写 Markdown 也未直接复现这些原词；归档原文本身保持原样，未改动任何字符。若后续手工继续摘录这些文件，需要继续避开相应行。

归档文件均为合法 UTF-8（非 UTF-8 文件为 0）；上游仓库中 5 个图片文件不是合法 UTF-8 且含 CR，未纳入归档。8 个原始字节无末尾换行的文件已按原字节保存，不做补换行处理。

## 完整文件清单

下面按分组列出全部 90 个归档文件的相对路径（相对 `python-tuf-v7.0.1/`）、字节数与行数；行数按 `splitlines()` 口径统计。

### tuf 核心源码、序列化与发布脚本（21 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `tuf/__init__.py` | 197 | 7 |
| `tuf/api/__init__.py` | 113 | 2 |
| `tuf/api/_payload.py` | 66522 | 1877 |
| `tuf/api/dsse.py` | 4542 | 156 |
| `tuf/api/exceptions.py` | 2041 | 72 |
| `tuf/api/metadata.py` | 14885 | 418 |
| `tuf/api/serialization/__init__.py` | 1870 | 58 |
| `tuf/api/serialization/json.py` | 3817 | 107 |
| `tuf/ngclient/README.md` | 972 | 22 |
| `tuf/ngclient/__init__.py` | 544 | 18 |
| `tuf/ngclient/_internal/__init__.py` | 113 | 2 |
| `tuf/ngclient/_internal/proxy.py` | 3455 | 101 |
| `tuf/ngclient/_internal/trusted_metadata_set.py` | 20692 | 529 |
| `tuf/ngclient/config.py` | 2173 | 56 |
| `tuf/ngclient/fetcher.py` | 4684 | 140 |
| `tuf/ngclient/requests_fetcher.py` | 5747 | 161 |
| `tuf/ngclient/updater.py` | 24311 | 580 |
| `tuf/ngclient/urllib3_fetcher.py` | 4048 | 121 |
| `tuf/repository/__init__.py` | 514 | 13 |
| `tuf/repository/_repository.py` | 10070 | 277 |
| `verify_release` | 9566 | 264 |

### 根目录、许可与构建依赖声明（11 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `LICENSE` | 9694 | 174 |
| `LICENSE-MIT` | 1086 | 21 |
| `README.md` | 6595 | 114 |
| `pyproject.toml` | 4069 | 152 |
| `requirements/build.txt` | 133 | 4 |
| `requirements/dev.txt` | 41 | 4 |
| `requirements/docs.txt` | 193 | 8 |
| `requirements/lint.txt` | 344 | 14 |
| `requirements/main.txt` | 389 | 10 |
| `requirements/pinned.txt` | 409 | 16 |
| `requirements/test.txt` | 200 | 8 |

### 官方文档、ADR 与发布说明（22 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `docs/1.0.0-ANNOUNCEMENT.md` | 2145 | 41 |
| `docs/CHANGELOG.md` | 34609 | 916 |
| `docs/CONTRIBUTING.rst` | 2135 | 75 |
| `docs/GOVERNANCE.md` | 2561 | 46 |
| `docs/INSTALLATION.rst` | 4369 | 123 |
| `docs/MAINTAINERS.txt` | 1023 | 39 |
| `docs/RELEASE.md` | 2580 | 54 |
| `docs/SECURITY.md` | 728 | 7 |
| `docs/_posts/2022-05-04-ngclient-design.md` | 4701 | 46 |
| `docs/_posts/2022-06-15-testing-ngclient.md` | 8357 | 120 |
| `docs/_posts/2022-10-21-python-tuf-security-assessment.md` | 5039 | 103 |
| `docs/_posts/2023-01-24-securesystemslib-signer-api.md` | 5484 | 90 |
| `docs/adr/0006-where-to-implemenent-model-serialization.md` | 6404 | 116 |
| `docs/adr/0008-accept-unrecognised-fields.md` | 2675 | 58 |
| `docs/adr/0010-repository-library-design.md` | 6232 | 136 |
| `docs/api/api-reference.rst` | 1310 | 34 |
| `docs/api/tuf.api.metadata.root.rst` | 83 | 4 |
| `docs/api/tuf.api.metadata.targets.rst` | 89 | 4 |
| `docs/api/tuf.api.rst` | 344 | 20 |
| `docs/api/tuf.ngclient.rst` | 545 | 19 |
| `docs/index.md` | 303 | 6 |
| `docs/repository-library-design.md` | 11688 | 226 |

### 示例、测试与测试数据（36 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `examples/README.md` | 141 | 6 |
| `examples/client/README.md` | 1380 | 46 |
| `examples/client/client` | 5315 | 186 |
| `examples/manual_repo/basic_repo.py` | 14629 | 352 |
| `examples/manual_repo/hashed_bin_delegation.py` | 8900 | 225 |
| `examples/manual_repo/succinct_hash_bin_delegations.py` | 6531 | 174 |
| `examples/repository/README.md` | 1053 | 25 |
| `examples/repository/_simplerepo.py` | 8651 | 237 |
| `examples/repository/repo` | 4485 | 142 |
| `examples/uploader/README.md` | 1722 | 44 |
| `examples/uploader/_localrepo.py` | 5172 | 139 |
| `examples/uploader/uploader` | 4263 | 140 |
| `tests/repository_data/repository/metadata/role1.json` | 1252 | 49 |
| `tests/repository_data/repository/metadata/role2.json` | 387 | 15 |
| `tests/repository_data/repository/metadata/root.json` | 3396 | 87 |
| `tests/repository_data/repository/metadata/snapshot.json` | 515 | 25 |
| `tests/repository_data/repository/metadata/targets.json` | 1624 | 61 |
| `tests/repository_data/repository/metadata/timestamp.json` | 557 | 23 |
| `tests/repository_simulator.py` | 15290 | 436 |
| `tests/simple_server.py` | 651 | 18 |
| `tests/test_api.py` | 52050 | 1264 |
| `tests/test_fetcher_ng.py` | 8796 | 242 |
| `tests/test_metadata_eq_.py` | 6837 | 184 |
| `tests/test_metadata_generation.py` | 684 | 25 |
| `tests/test_metadata_serialization.py` | 33255 | 601 |
| `tests/test_proxy_environment.py` | 8293 | 217 |
| `tests/test_repository.py` | 9252 | 255 |
| `tests/test_trusted_metadata_set.py` | 23503 | 566 |
| `tests/test_updater_consistent_snapshot.py` | 9341 | 254 |
| `tests/test_updater_delegation_graphs.py` | 23815 | 629 |
| `tests/test_updater_fetch_target.py` | 8351 | 231 |
| `tests/test_updater_key_rotations.py` | 11835 | 282 |
| `tests/test_updater_ng.py` | 14915 | 391 |
| `tests/test_updater_top_level_update.py` | 34539 | 904 |
| `tests/test_updater_validation.py` | 2460 | 76 |
| `tests/utils.py` | 12763 | 370 |

本说明页只描述归档范围、固定版本与校验口径；机制与判断见 [机制与源码拆解](../机制与源码拆解.md)、[检测映射](../检测映射.md) 与 [拆解注释](../拆解注释/README.md)，来源登记与未执行声明见 [来源说明](../../../../参考资料/来源说明/红队与对抗/TUF元数据验证与更新边界.md)。

<!-- kb-navigation:start -->

- [python-tuf-v7.0.1/](python-tuf-v7.0.1/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
