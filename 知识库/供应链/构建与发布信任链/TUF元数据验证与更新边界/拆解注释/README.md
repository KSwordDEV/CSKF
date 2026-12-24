# 拆解注释索引：TUF 元数据验证与更新边界

本目录包含五篇逐段拆解注释，围绕 python-tuf 标签 `v7.0.1`（annotated tag 对象 `c162c6113b90e26f6bffc81c59310384d68dcdd2`，解引用提交 `49eb1da48c58cf0cbb0f2e490f7ad39fbd8c1f15`）的元数据模型、签名阈值、路径委托、可信元数据集合、更新器工作流、下载器、仓库抽象、示例测试与发布文档做原文节选和导读。五篇共 130 处节选，覆盖 53 个归档文件，全部节选由构建脚本从 `上游原文/python-tuf-v7.0.1/` 按 1-based 闭区间逐行抽取，未改动任何字符。全部内容为静态阅读，未安装、未编译、未启动或执行 python-tuf、依赖库、示例、测试或发布脚本，未运行任何更新、签名、验证、下载或网络操作，所有结论未执行、未实测。

## 篇目与对应上游

| 篇目 | 节选数 | 覆盖文件数 | 覆盖文件与行号范围 |
| --- | --- | --- | --- |
| [01-元数据模型签名阈值与路径委托注释.md](01-元数据模型签名阈值与路径委托注释.md) | 28 | 3 | `tuf/api/_payload.py` L33-L1689（节选 33-57、115-132、137-170、220-249、251-264、286-301、337-362、365-407、429-473、475-504、533-551、613-654、672-710、719-756、799-837、907-921、972-989、1036-1059、1092-1119、1188-1204、1206-1239、1271-1296、1334-1357、1417-1441、1518-1536、1667-1689）<br>`tuf/api/metadata.py` L153-L209（节选 153-209）<br>`tuf/api/serialization/json.py` L90-L107（节选 90-107） |
| [02-可信元数据更新回滚防护与更新器工作流注释.md](02-可信元数据更新回滚防护与更新器工作流注释.md) | 24 | 3 | `tuf/ngclient/_internal/trusted_metadata_set.py` L94-L529（节选 94-129、131-154、178-214、216-280、282-286、288-367、369-379、381-452、454-493、496-529）<br>`tuf/ngclient/config.py` L12-L56（节选 12-22、25-56）<br>`tuf/ngclient/updater.py` L106-L575（节选 106-148、150-177、187-215、217-245、247-307、309-344、346-379、381-425、427-447、449-467、469-505、507-575） |
| [03-下载器仓库发布与校验脚本注释.md](03-下载器仓库发布与校验脚本注释.md) | 24 | 9 | `tuf/__init__.py` L1-L7（节选 1-7）<br>`tuf/ngclient/README.md` L1-L22（节选 1-22）<br>`tuf/ngclient/fetcher.py` L53-L140（节选 53-73、75-119、121-140）<br>`tuf/ngclient/urllib3_fetcher.py` L38-L121（节选 38-53、55-96、98-121）<br>`tuf/ngclient/requests_fetcher.py` L36-L161（节选 36-70、72-111、113-129、131-161）<br>`tuf/repository/_repository.py` L35-L277（节选 35-68、95-110、174-234、236-277）<br>`verify_release` L39-L260（节选 39-62、65-79、97-122、125-147、187-224、226-260）<br>`tuf/ngclient/__init__.py` L1-L18（节选 1-18）<br>`tuf/repository/__init__.py` L1-L13（节选 1-13） |
| [04-示例测试模拟器与元数据样本注释.md](04-示例测试模拟器与元数据样本注释.md) | 26 | 14 | `examples/client/client` L31-L114（节选 31-55、81-114）<br>`examples/repository/_simplerepo.py` L130-L152（节选 130-152）<br>`examples/repository/repo` L53-L70（节选 53-70）<br>`examples/uploader/uploader` L41-L56（节选 41-56）<br>`examples/manual_repo/basic_repo.py` L155-L352（节选 155-179、326-352）<br>`tests/repository_simulator.py` L104-L174（节选 104-137、161-174）<br>`tests/repository_data/repository/metadata/targets.json` L8-L57（节选 8-57）<br>`tests/test_trusted_metadata_set.py` L278-L440（节选 278-309、311-363、383-440）<br>`tests/test_updater_top_level_update.py` L183-L874（节选 183-202、204-224、303-335、410-435、437-458、599-627、851-874）<br>`tests/test_updater_key_rotations.py` L156-L199（节选 156-199）<br>`tests/test_updater_delegation_graphs.py` L327-L372（节选 327-372）<br>`tests/test_updater_fetch_target.py` L152-L175（节选 152-175）<br>`tests/test_api.py` L884-L1113（节选 884-925、1086-1113）<br>`tests/test_metadata_serialization.py` L37-L91（节选 37-91） |
| [05-许可依赖发布文档与安全评估注释.md](05-许可依赖发布文档与安全评估注释.md) | 28 | 24 | `README.md` L12-L91（节选 12-30、85-91）<br>`LICENSE` L1-L13（节选 1-13）<br>`LICENSE-MIT` L1-L21（节选 1-21）<br>`pyproject.toml` L1-L56（节选 1-14、43-56）<br>`requirements/main.txt` L1-L10（节选 1-10）<br>`requirements/pinned.txt` L1-L16（节选 1-16）<br>`requirements/test.txt` L1-L8（节选 1-8）<br>`requirements/build.txt` L1-L4（节选 1-4）<br>`docs/CHANGELOG.md` L5-L31（节选 5-31）<br>`docs/SECURITY.md` L1-L7（节选 1-7）<br>`docs/RELEASE.md` L19-L54（节选 19-54）<br>`docs/INSTALLATION.rst` L61-L123（节选 61-91、94-123）<br>`docs/api/api-reference.rst` L5-L34（节选 5-34）<br>`docs/adr/0008-accept-unrecognised-fields.md` L44-L58（节选 44-58）<br>`docs/adr/0006-where-to-implemenent-model-serialization.md` L29-L34（节选 29-34）<br>`docs/adr/0010-repository-library-design.md` L47-L60（节选 47-60）<br>`docs/repository-library-design.md` L38-L58（节选 38-58）<br>`docs/_posts/2022-10-21-python-tuf-security-assessment.md` L33-L92（节选 33-68、80-92）<br>`docs/_posts/2022-05-04-ngclient-design.md` L14-L18（节选 14-18）<br>`docs/1.0.0-ANNOUNCEMENT.md` L3-L21（节选 3-21）<br>`docs/_posts/2023-01-24-securesystemslib-signer-api.md` L31-L37（节选 31-37）<br>`docs/_posts/2022-06-15-testing-ngclient.md` L12-L20（节选 12-20）<br>`docs/CONTRIBUTING.rst` L24-L53（节选 24-53）<br>`docs/api/tuf.api.rst` L1-L20（节选 1-20） |
| 合计 | 130 | 53 | 五篇合计覆盖 53 个不同归档文件 |

上表中的“覆盖文件与行号范围”先给出该文件在本篇涉及的完整区间，再在括号内列出具体节选区间；同一文件在不同篇目中按篇目分别统计，合计行的文件数为去重后的数量。节选数量与每篇导语“节选 N 处”以及本表统计一致。所有行号均相对于归档根目录 `上游原文/python-tuf-v7.0.1/`，不是相对于专题目录。需要直接核对原文时，可按 [上游原文/SHA256SUMS.txt](../上游原文/SHA256SUMS.txt) 校验文件字节。

## 与主文的对应关系

| 注释篇目 | 对应主文章节 | 主要说明的机制 |
| --- | --- | --- |
| [01](01-元数据模型签名阈值与路径委托注释.md) | 第 3、4、5 章 | `Signed`/`Metadata` 公共字段、`Root` 顶层角色与密钥表、阈值验证与双根验证、`TargetFile`/`MetaFile` 长度哈希、`DelegatedRole` 路径与哈希前缀、`SuccinctRoles` 分桶、规范 JSON 序列化 |
| [02](02-可信元数据更新回滚防护与更新器工作流注释.md) | 第 6、7、8 章 | `TrustedMetadataSet` 加载顺序与中间元数据、时间戳/快照/目标回滚防护、信封类型与更新器配置、`Updater` 初始化与 refresh、缓存读写与原子替换、根轮换上限、委托图深度优先遍历 |
| [03](03-下载器仓库发布与校验脚本注释.md) | 第 9、10、11、14 章 | 版本导出与客户端包说明、`FetcherInterface` 下载抽象、urllib3 与 requests 获取器异常映射、`Repository` 抽象与 `do_snapshot`/`do_timestamp`、`verify_release` 临时构建和深比较、模块公开导出 |
| [04](04-示例测试模拟器与元数据样本注释.md) | 第 12、13、14 章 | 客户端/仓库/上传示例、手工仓库阈值与根轮换、`RepositorySimulator`、仓库样本 `targets.json`、可信集合与顶层更新测试、密钥轮换与共享委托图测试、目标缓存校验、API 哈希与长度哈希测试、序列化测试 |
| [05](05-许可依赖发布文档与安全评估注释.md) | 第 1、2、14、15、16 章 | 双许可文本、`pyproject.toml` 与依赖清单、变更日志、安全与发布流程、部署信任锚说明、API 文档、ADR 0006/0008/0010、仓库设计、2022 安全评估、ngclient 与签名 API 博文、测试说明 |

主文第 1、2、3、16 章提供版本、归档取舍、总体架构、检测衔接与缺口，五篇注释分别覆盖主文第 3 至 15 章的核心源码、示例、测试与文档；[检测映射.md](../检测映射.md) 的 C1～C9 则把模型校验、阈值签名、根轮换、回滚防护、委托图、目标下载、仓库维护与发布校验转成观测方向。

## 使用说明

先读主文对应章节建立机制轮廓，再打开对应注释篇目，按“原文件 `路径` L起-止：”定位到节选代码，随后阅读下方讲解。每处节选的标记行与代码块之间没有空行，代码块由构建脚本从归档原文抽取，归档文件均为 LF 换行、无 CR，抽取时按行读取，其余内容保持原样。若要在本地复核，建议直接对 `上游原文/python-tuf-v7.0.1/` 对应文件取相同闭区间比较，不要用编辑器自动格式化后的文本比较。

需要特别留意归档边界与上游遗留标记词：固定提交共 171 个 blob，本专题归档 90 个，未复制 81 个（`.github/` 14、根目录 4、`docs/` 28、`tests/` 34、`tuf/py.typed` 1）。`tuf/py.typed` 是 0 字节空文件，未纳入归档；五张 `docs/` 图片含 CR 且不是合法 UTF-8，未纳入归档；归档中有 6 个文件、共 8 处上游自带的遗留标记词（`tuf/api/dsse.py` 第 140 行，`tuf/ngclient/_internal/proxy.py` 第 15 行，`examples/client/client` 第 27 行，`examples/repository/repo` 第 92 行，`examples/uploader/uploader` 第 30、37 行，`tests/test_trusted_metadata_set.py` 第 515、520 行），五篇注释的节选区间与讲解均避开这些行，本页和注释不复现原词，归档文件本身保持原样。另有 8 个归档文件原始字节没有末尾换行，详见 [上游原文/README.md](../上游原文/README.md)。

## 复验方法

1. 核对归档完整性：`上游原文/SHA256SUMS.txt` 共 90 行、10,264 字节，自身 SHA-256 为 `6c98fc8c47c2e99ddffc7de9d2aeaa7da17e9e56f47e2b47a7bf1bf5412dd96c`，首行为 `d3174ad63e721d4c9dccb8ad4320848992d314369bc46319720b5802c9153fe9  python-tuf-v7.0.1/LICENSE`，末行为 `294eb32e42f9f8db37ca5ba22ee75b34060b052b2415c9c75ec604a0566d4334  python-tuf-v7.0.1/verify_release`；用 `sha256sum -c` 或等价工具在 `上游原文/` 目录下校验 90 个路径，应全部通过。
2. 核对节选原文：对每篇注释中形如“原文件 `路径` L起-止：”的标记，按路径从 `上游原文/python-tuf-v7.0.1/` 读取 1-based 闭区间，逐行与代码块比较；归档均为 LF 换行、无 CR，8 个原始字节无末尾换行的文件在节选末尾仍只比较其已有行内容。
3. 核对节选数量与索引：五篇导语分别声明“节选 28 处”“节选 24 处”“节选 24 处”“节选 26 处”“节选 28 处”，应能在各篇中数出对应数量的“原文件”标记行，并与本页“篇目与对应上游”表的节选数列一致；合计应为 130 处、去重覆盖 53 个归档文件。
4. 核对格式约束：五篇注释每处标记行后紧接代码围栏，围栏后空行再起讲解；全部自写 Markdown 为 UTF-8 无 BOM、LF 换行、末尾有换行，不含零宽字符；所有自写文档均可在正文找到“静态阅读”“未安装”“未执行”“未实测”四个声明词。
5. 核对哈希与字节：对 `上游原文/SHA256SUMS.txt` 自身计算 SHA-256 与字节数，结果应为上述数值；若归档文件被重新编码或编辑器改写，清单校验会失败，应还原原始字节而不是更新清单。
6. 核对范围边界：本目录不包含任何可执行程序、测试或载荷；五篇注释与主文、检测映射中的机制判断均为静态阅读，未安装 python-tuf、securesystemslib、urllib3、requests 或任何依赖，未执行任何更新、签名、验证、下载、测试或探测命令，结论未执行、未实测。

<!-- kb-navigation:start -->

- [01-元数据模型签名阈值与路径委托注释.md](01-元数据模型签名阈值与路径委托注释.md)
- [02-可信元数据更新回滚防护与更新器工作流注释.md](02-可信元数据更新回滚防护与更新器工作流注释.md)
- [03-下载器仓库发布与校验脚本注释.md](03-下载器仓库发布与校验脚本注释.md)
- [04-示例测试模拟器与元数据样本注释.md](04-示例测试模拟器与元数据样本注释.md)
- [05-许可依赖发布文档与安全评估注释.md](05-许可依赖发布文档与安全评估注释.md)

<!-- kb-navigation:end -->
