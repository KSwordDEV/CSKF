# Presidio 2.2.366 上游原文归档说明

本目录保存专题 [Presidio 敏感信息识别与匿名化：机制与源码拆解](../机制与源码拆解.md) 所选定的上游原文，全部来自 GitHub 仓库 `microsoft/presidio` 的发布标签 `2.2.366`、固定提交 `211afc337241aee8bf495f282e83ef639a5d015f`（提交时间 2026-10-27，标题 “Release 2.2.366 / 0.0.62”）。标签经 `git cat-file -t 2.2.366` 确认为轻量标签（类型为 `commit`，无附注标签对象）。取得日期：2026-12-21（会话日期）。许可为 MIT（根目录 `LICENSE`，版权行 `Copyright (c) Presidio Contributors.`，1,105 字节、21 行）；归档的上游文件保持原始字节，未改动任何字符、行尾或编码。上游根 `README.MD:2` 声明项目已迁移到 `data-privacy-stack/presidio`，`README.MD:55` 声明自动检测不保证发现全部敏感信息；本专题仍以克隆得到的 `microsoft/presidio` 固定提交为准。

归档位于 `Presidio-2.2.366/` 子目录，共 **90 个文件、517,691 字节、13,638 行**，全部小于 5 MB；单文件最大为 `presidio-analyzer/presidio_analyzer/recognizer_registry/recognizers_loader_utils.py`（34,252 字节、833 行）。校验清单 [SHA256SUMS.txt](SHA256SUMS.txt) 共 90 行、12,836 字节，其自身 SHA-256 为 `e7a404d5efd7d04ff3a06789644c6768c99b4d09ca5da5770d6ae6c5f55b83a1`（该值不写入清单本身，记录于此与本专题来源说明中）。取得方式为稀疏浅克隆：`git clone --depth 1 --branch 2.2.366 --filter=blob:none --sparse https://github.com/microsoft/presidio.git`，随后 `git sparse-checkout set presidio-analyzer presidio-anonymizer presidio-structured presidio-image-redactor presidio-cli docs`，再按选定路径用 `git cat-file blob HEAD:<path>` 取原始字节（工作树因 `core.autocrlf=true` 呈 CRLF，归档字节取 LF 的 blob 原文，并用 `git rev-parse HEAD:<path>` 的 blob SHA-1 逐文件复核）。未检出 Git 历史、未使用标签压缩包、未复制整仓。

## 一、文件选取与排除原则

- **选取**：与文本识别、匿名化与结构化/图像脱敏主链直接相关的核心 Python 源码与包入口；默认配置 YAML；各包 README；根许可、安全策略与本地编排；与核心概念、分析器/匿名化器/结构化/镜像脱敏及决策解释直接对应的 7 篇文档。总数为 90（`90`），分组为根目录 4、`presidio-analyzer` 38、`presidio-anonymizer` 26、`presidio-structured` 7、`presidio-image-redactor` 8、`docs` 7。
- **未复制（仅登记）**：测试文件与 `tests/`、`testdata/`、生成物、编译产物、二进制、图片、视频、大 JSON、模型权重；`presidio-cli` 全部文件（11 个，属命令行包装，不进入主机制链）；根目录的 `NOTICE`（82,464 字节）、`CHANGELOG.md`（70,494 字节，含遗留标记文本）、`AGENTS.md`、`CLAUDE.md`、`CODE_OF_CONDUCT.md`、`CONTRIBUTING.md`、`SUPPORT.md`、`.env`、`.gitignore`、`.gitattributes`、`.pre-commit-config.yaml`、`mkdocs.yml`、`pyproject.toml`、`docker-compose.distroless.yml`；各包 `Dockerfile*`、`entrypoint.sh`、`logging.ini`、`pyproject.toml`、`Pipfile`、`deploytoazure.json`、`install_nlp_models.py` 等构建/发布辅助文件；`presidio-analyzer` 的 `input_validation/`、`third_party/`、`llm_utils/`、`country_specific/` 与其余通用识别器、stanza/slim/device_detector 等 NLP 实现、部分 conf 示例；`presidio-anonymizer` 的 `ahds_surrogate`、`batch_deanonymize_engine`、`services/app_entities_convertor.py` 等；`presidio-image-redactor` 的 DICOM 引擎、`document_intelligence_ocr.py`、`image_pii_verify_engine.py`、`entities/`、`Evaluation_Approach.md`、`Dockerfile*`；`docs/` 其余 78 篇（教程、部署样例、配方、API 参考、图片资源等）。
- **为何不含含遗留标记的上游文件**：根 `README.MD` 末尾含 HTML 注释标记，已原样归档（`README.MD` 本身不是自写文档，代码围栏/禁用标记检查仅用于本专题自写的 11 个 Markdown 及其节选代码块，节选已避开该段）；`CHANGELOG.md` 等未选文件包含遗留标记文本，未归档。

## 二、分组体量统计

| 分组 | 文件数 | 字节 | 行数 |
| --- | ---: | ---: | ---: |
| 根目录 | 4 | 10677 | 205 |
| presidio-analyzer | 38 | 286624 | 7753 |
| presidio-anonymizer | 26 | 77261 | 2165 |
| presidio-structured | 7 | 33589 | 915 |
| presidio-image-redactor | 8 | 52247 | 1452 |
| docs | 7 | 57293 | 1148 |
| **合计** | **90** | **517691** | **13638** |

说明：行数按归档原文（LF）的 `splitlines()` 计数；字节为原始 blob 字节数；最大单文件及总计与 `SHA256SUMS.txt` 逐项复算一致（90/90 通过）。

## 三、校验文件说明

- [SHA256SUMS.txt](SHA256SUMS.txt) 每行格式为 `hash  <标签目录>/<相对路径>`（两个空格分隔，小写十六进制 SHA-256），路径相对 `上游原文/` 目录，形如 `Presidio-2.2.366/presidio-analyzer/presidio_analyzer/analyzer_engine.py`；按路径字典序排序，共 90 行、12,836 字节，UTF-8 无 BOM、LF 换行。
- 清单不包含 `上游原文/README.md` 与自身；其自身 SHA-256 为 `e7a404d5efd7d04ff3a06789644c6768c99b4d09ca5da5770d6ae6c5f55b83a1`，在生成后另行计算并记录于本文件、专题主文与来源说明。
- 生成时对归档 90 个文件逐个用 `hashlib.sha256` 重新计算并与清单比对：**90/90 通过，0 个失败**；同时复核每个归档字节对应的 git blob SHA-1 与 `git rev-parse HEAD:<path>` 一致。
- 复验方法：在 `上游原文/` 目录下执行 `sha256sum -c SHA256SUMS.txt`（按相对 `上游原文/` 解析路径），或用 Python 逐行读取清单并计算 `hashlib.sha256(open(os.path.join('上游原文', rel),'rb').read()).hexdigest()` 比对；也可先核对清单自身哈希是否等于 `e7a404d5efd7d04ff3a06789644c6768c99b4d09ca5da5770d6ae6c5f55b83a1`。

## 四、逐文件清单

下表列出自 `Presidio-2.2.366/` 起算的 90 个文件路径、字节、行数与 SHA-256（与 `SHA256SUMS.txt` 一致）：

| 序号 | 路径（相对 `Presidio-2.2.366/`） | 字节 | 行数 | SHA-256 |
| ---: | --- | ---: | ---: | --- |
| 1 | `LICENSE` | 1084 | 21 | `f3e86ee59a49bcfb0d9a9547484d55224ea7b2d04f95b1947b4d18d17f6de535` |
| 2 | `README.MD` | 6722 | 97 | `b553970feb389eaa4cb4a09362ee1a5825e4844a63ea2a2d729c6fca18a140e0` |
| 3 | `SECURITY.md` | 1071 | 22 | `0adeffb4ec72a191932ddaeee6295ab0ba19ea3d59cf5c0e513f9537ff5e8a1e` |
| 4 | `docker-compose.yml` | 1800 | 65 | `5ea1522443f4c6a1f10be808906c083e4f5741042e2e31b0dbfa1bc8e95f8166` |
| 5 | `docs/analyzer/decision_process.md` | 6637 | 125 | `4f159872c1fed03b344699650d63a4ea3548a98267aea4df9ccd3f628571fa2b` |
| 6 | `docs/analyzer/index.md` | 9148 | 198 | `7625c5e9f44410d28938738fcc6734d8524bf204c9f529bc09ced1d59bf0e71e` |
| 7 | `docs/anonymizer/index.md` | 16806 | 389 | `cdcc4cb993d7ea40fb2f11c7f15fe769202c8ece5cd3dc6368e42d217fffa6aa` |
| 8 | `docs/design.md` | 439 | 19 | `e9c8d2cfd63cc8db3c37fb5c8e6d2e06f28c8a7aac4a48a365993f2f13b87abd` |
| 9 | `docs/image-redactor/index.md` | 10093 | 230 | `a187570908950eb59f104eda2eee6c2d7363a409a476e29092f9bd0427b88fc7` |
| 10 | `docs/learn_presidio/concepts.md` | 8195 | 39 | `54f1e025258dab76a104a1a52bb371d30ad977f03ccfffc432228ceb7a9781c3` |
| 11 | `docs/structured/index.md` | 5975 | 148 | `d8f93401cc2029142de4d6c50c51356f528b2eb0f1db0d35eae7e9264a9c197d` |
| 12 | `presidio-analyzer/README.md` | 3762 | 96 | `91b79a8421cc5edd47f1c4dc20f603067c430674765bdc7b3aafe195df759b39` |
| 13 | `presidio-analyzer/app.py` | 7182 | 186 | `b6cc79eccbade1e6886a6eb5b79c307872e3e32f2e674cebc34e458c47185ca5` |
| 14 | `presidio-analyzer/presidio_analyzer/analysis_explanation.py` | 2311 | 65 | `1a2683027ec887dd03aa58728cff6222fd36d8af0f7aa8749e2695e8461cfe15` |
| 15 | `presidio-analyzer/presidio_analyzer/analyzer_engine.py` | 20166 | 516 | `987e8ea469d461cb10069783659d085360c0fd92528c3378e25035f4467dc48d` |
| 16 | `presidio-analyzer/presidio_analyzer/analyzer_engine_provider.py` | 8291 | 201 | `89c430e7570c54a0b382ef5b7e62948fad7d5b6331fb40ab5f502fef5831c718` |
| 17 | `presidio-analyzer/presidio_analyzer/analyzer_request.py` | 1729 | 42 | `da147c3fcabb27c98d50aa841798fc4be4eb3a075f76820f661f7c7e2126d14f` |
| 18 | `presidio-analyzer/presidio_analyzer/app_tracer.py` | 970 | 27 | `a5a24b453c0541389323f208415ed4df6df5605f14db04cb6601ac361f9ca8f7` |
| 19 | `presidio-analyzer/presidio_analyzer/batch_analyzer_engine.py` | 5825 | 159 | `5e94473a57e2f9a47d267b9a454472684cbd43f703e767d025d1f28cca217638` |
| 20 | `presidio-analyzer/presidio_analyzer/chunkers/base_chunker.py` | 8604 | 219 | `e5a0197288a1f424ad6d27747a16b523fc558de437017b15228d163390594021` |
| 21 | `presidio-analyzer/presidio_analyzer/chunkers/tokenizer_based_text_chunker.py` | 7477 | 202 | `9d6e237d8d63b8a292cf9f8a56662ed1a2e85b3008aee8f45755412485a9f75f` |
| 22 | `presidio-analyzer/presidio_analyzer/conf/default.yaml` | 618 | 35 | `97c29e40dc85c2bac711f3375ffac10fcf56ad889ff1a05f0f8eca126be591e5` |
| 23 | `presidio-analyzer/presidio_analyzer/conf/default_analyzer.yaml` | 55 | 3 | `96a062efc850baa82a97265ae0c9c40eee9ee536ff3555a8a863d2eb32ce5c60` |
| 24 | `presidio-analyzer/presidio_analyzer/conf/default_recognizers.yaml` | 13260 | 649 | `661c6a1054083ea3d97d2a08f9002eaabf762dbf19a33de6775fcfe4ec480f19` |
| 25 | `presidio-analyzer/presidio_analyzer/context_aware_enhancers/context_aware_enhancer.py` | 2506 | 66 | `c2fac9a7d4b6aef738ecb5388e532eca563dc74c7457e467eabc50295fb379f8` |
| 26 | `presidio-analyzer/presidio_analyzer/context_aware_enhancers/lemma_context_aware_enhancer.py` | 14795 | 370 | `6afd7a827e66fafb49b174502b224e084a0b1824afdda791aaa274bf28baced2` |
| 27 | `presidio-analyzer/presidio_analyzer/entity_recognizer.py` | 12911 | 342 | `f6a1d642ec24e0a36d0f91ac5f1d216c4d023c89546785e8587b5938dce714d0` |
| 28 | `presidio-analyzer/presidio_analyzer/nlp_engine/ner_model_configuration.py` | 4972 | 128 | `e065c8cea84b736948d5d99f0608d80f9550c07c0c5eca6dacf852da01f2d583` |
| 29 | `presidio-analyzer/presidio_analyzer/nlp_engine/nlp_artifacts.py` | 2805 | 88 | `03415581d107169dce7aa544b74f52827a3827f08a54af3ec8229c2d5ee6e978` |
| 30 | `presidio-analyzer/presidio_analyzer/nlp_engine/nlp_engine.py` | 1736 | 65 | `f01e3026ecbc39a1b20106b507d34b0a16ca1c6a9eaf38928b48dec03e46cde9` |
| 31 | `presidio-analyzer/presidio_analyzer/nlp_engine/nlp_engine_provider.py` | 4818 | 133 | `31a0bf39c86cc026dc9c7218de59cd839a7b8b6398a10c2977c28d40c9186ad0` |
| 32 | `presidio-analyzer/presidio_analyzer/nlp_engine/no_op_nlp_engine.py` | 6593 | 168 | `5ac88b18edb8b20b6c1b5eebb2aac8ff2f60e1b2412b3aa936a4abad77e638cd` |
| 33 | `presidio-analyzer/presidio_analyzer/nlp_engine/spacy_nlp_engine.py` | 10542 | 290 | `c0b57b06278c25091720f740f3f2fc51532ccc9d9644d5b598bb2580eb83a8de` |
| 34 | `presidio-analyzer/presidio_analyzer/nlp_engine/transformers_nlp_engine.py` | 4585 | 133 | `98400a2a302a338dcb2bdd84390664e96bda2f7da5f181501cc4a9df4673828e` |
| 35 | `presidio-analyzer/presidio_analyzer/pattern.py` | 1845 | 66 | `2a5880ff3ddfecc77b3106a244c13c1cd27db58c3616489e61b54d4550dd5b7c` |
| 36 | `presidio-analyzer/presidio_analyzer/pattern_recognizer.py` | 12193 | 324 | `38dbbb9b2a8fa9e9427cb556240fc3561cbdfa2e033e464d4360782c391c5ca2` |
| 37 | `presidio-analyzer/presidio_analyzer/predefined_recognizers/__init__.py` | 12169 | 331 | `1425f0d22cf62bf46f9426cb7e3a3f76e7c1dcde1f8b5be7adbe30df3c0734d0` |
| 38 | `presidio-analyzer/presidio_analyzer/predefined_recognizers/generic/credit_card_recognizer.py` | 2718 | 82 | `762612c51d56339e6bd39362402a330d46d48c0aabe4db100012cd03fcb0e562` |
| 39 | `presidio-analyzer/presidio_analyzer/predefined_recognizers/generic/iban_recognizer.py` | 9415 | 243 | `287013043056c19522f0a08ce6f6464fd7909c2516286060811d3c714113f2d3` |
| 40 | `presidio-analyzer/presidio_analyzer/predefined_recognizers/generic/phone_recognizer.py` | 4026 | 105 | `d8bef4065297fb3661ca224813a16fb118a9d7f2c3c282231eb93ab91426c4b0` |
| 41 | `presidio-analyzer/presidio_analyzer/predefined_recognizers/generic/url_recognizer.py` | 8000 | 50 | `46b17361e0d8a683a106cb977098b8210b492f357be1c79a3db93127a999c5ee` |
| 42 | `presidio-analyzer/presidio_analyzer/predefined_recognizers/ner/huggingface_ner_recognizer.py` | 17028 | 456 | `b061c7f4263582e6f31b2c7c66f4e75ee90b5a724d1d33106d9777b5356dbc1c` |
| 43 | `presidio-analyzer/presidio_analyzer/predefined_recognizers/nlp_engine_recognizers/spacy_recognizer.py` | 4883 | 139 | `f5fd4400927278350af7e8d3fcb3e4fa9924590ec00f4eb71ebd19fde83a0564` |
| 44 | `presidio-analyzer/presidio_analyzer/predefined_recognizers/nlp_engine_recognizers/transformers_recognizer.py` | 910 | 34 | `e5180b0ca949939750cd74056b5c9cc11dbe9568cb819ea76bed85137887089d` |
| 45 | `presidio-analyzer/presidio_analyzer/recognizer_registry/recognizer_registry.py` | 16168 | 433 | `a8b14e5879b1076fae1719f5ec7168777709441601e4da88d28330af05cdc5b0` |
| 46 | `presidio-analyzer/presidio_analyzer/recognizer_registry/recognizer_registry_provider.py` | 9136 | 248 | `a6ceda7b425de8f52ede27867019921edd0009efc8ea04071ac6397f7cb26236` |
| 47 | `presidio-analyzer/presidio_analyzer/recognizer_registry/recognizers_loader_utils.py` | 34252 | 833 | `8a97751baf61ced1ededa66aa72b37442e9bae3f13320a52a881e34004aafd9f` |
| 48 | `presidio-analyzer/presidio_analyzer/recognizer_result.py` | 5926 | 188 | `2d18b9ba35c2da653e2ebbfd1549ad5509682d454afd44459193d7cc758ede14` |
| 49 | `presidio-analyzer/presidio_analyzer/score_thresholds.py` | 1442 | 38 | `b0c1249ceaa505981e5f25eabf6ee4ec581767a0ea7247533b41c8722b11d79c` |
| 50 | `presidio-anonymizer/README.md` | 8628 | 226 | `a0123bb61798eea3aaa8725f11c6f6027756621f3faec5a86c91e54343f3b797` |
| 51 | `presidio-anonymizer/app.py` | 4823 | 122 | `3ba503daa59a91851ab39721087c7df1ece3a6237d10fc057e1314212106b759` |
| 52 | `presidio-anonymizer/presidio_anonymizer/anonymizer_engine.py` | 12905 | 317 | `c1782179537874bfdfafe08a4ff6dfcd8d2189c0d990a689e21b64202599bd7d` |
| 53 | `presidio-anonymizer/presidio_anonymizer/batch_anonymizer_engine.py` | 3375 | 84 | `f0ad14f132811730a2ee31abdafe6c1c87919cfb9487ccda85a058238d3941c0` |
| 54 | `presidio-anonymizer/presidio_anonymizer/core/engine_base.py` | 4527 | 122 | `8fc399e9ed2ac0712372db58ba5094e2623198f4ab0ddd5b4eb32050367e5a45` |
| 55 | `presidio-anonymizer/presidio_anonymizer/core/text_replace_builder.py` | 2256 | 58 | `9a92db839b12b5730a546c6383d58a6ed8dcdb28d2e0a77fcf1debbcc4137665` |
| 56 | `presidio-anonymizer/presidio_anonymizer/deanonymize_engine.py` | 2056 | 53 | `74264df8cef47e5c830edc43a970e62e46af75973f760df9789a26c83b3d710e` |
| 57 | `presidio-anonymizer/presidio_anonymizer/entities/conflict_resolution_strategy.py` | 892 | 22 | `4acb48870c6bf5f1daff852dbc6a918da624a23d928e8944fa3955965a049882` |
| 58 | `presidio-anonymizer/presidio_anonymizer/entities/engine/operator_config.py` | 1709 | 55 | `5a9f2aae4616add52f83008f2a0d26847ba678270999c04e9987175042a26898` |
| 59 | `presidio-anonymizer/presidio_anonymizer/entities/engine/pii_entity.py` | 2064 | 61 | `479b79059eabf2133d4ab82aa511c36dee23543a051804c8da8904e4e1c3b1aa` |
| 60 | `presidio-anonymizer/presidio_anonymizer/entities/engine/recognizer_result.py` | 4171 | 139 | `64d71704dde8d232f7d77bb39ac635b5ca99f80f9b076e2fbec714b10ea8f479` |
| 61 | `presidio-anonymizer/presidio_anonymizer/entities/engine/result/engine_result.py` | 1858 | 61 | `87d02a4afdbdc5c6a60bcd8ae1eff600eacdea55ac1e64cf3ee8de1e039e5bc7` |
| 62 | `presidio-anonymizer/presidio_anonymizer/entities/engine/result/operator_result.py` | 2230 | 79 | `2786094fa8a72f87cbf9fb6b7d7fc557984ae38ac4aea64fdcd3c1bd68009ac2` |
| 63 | `presidio-anonymizer/presidio_anonymizer/operators/aes_cipher.py` | 2042 | 57 | `7f80be478396099e0ac0fb76f6563fbe91173787a50c80d3ed56a0cf233eb0cc` |
| 64 | `presidio-anonymizer/presidio_anonymizer/operators/custom.py` | 1729 | 47 | `175d8093c43ab12023c7c815614f2b6cf93ba79257256bf19a99c62820d705db` |
| 65 | `presidio-anonymizer/presidio_anonymizer/operators/deanonymize_keep.py` | 572 | 18 | `fb25f906c1bc5672f8b545eb9a1580018328186b395bed031ff5bed73701d923` |
| 66 | `presidio-anonymizer/presidio_anonymizer/operators/decrypt.py` | 1391 | 45 | `752e9d608e29887ed54aa16db595eb21ca5fffc6aa04ac313f8e0355664a8517` |
| 67 | `presidio-anonymizer/presidio_anonymizer/operators/encrypt.py` | 2107 | 58 | `366189e52f3e309b917fa3e7288467ca908ba794e09ce9124f5a5b343f8b4324` |
| 68 | `presidio-anonymizer/presidio_anonymizer/operators/hash.py` | 3071 | 84 | `fd2bf2aa5ec3607c7f5fd546353ba8847838c39c6c413ecad29f316405cab7ca` |
| 69 | `presidio-anonymizer/presidio_anonymizer/operators/keep.py` | 1072 | 38 | `bd6cd21b7250045f34a07308e432d08626512ef636c9dbf476ab1e1f74fc1303` |
| 70 | `presidio-anonymizer/presidio_anonymizer/operators/mask.py` | 2693 | 74 | `52b080feabd25cfabe820bd5aa6f1a6cacfecbedc873b152b103f9409f6d06ef` |
| 71 | `presidio-anonymizer/presidio_anonymizer/operators/operator.py` | 973 | 39 | `a55bb83ef4588e7800392c6e912711bf36201007b85753aabf6ec091fe861533` |
| 72 | `presidio-anonymizer/presidio_anonymizer/operators/operators_factory.py` | 5179 | 157 | `1254f4d7a34d57e89515c29f7e9867396a625f38e724059432ef146c189a3db1` |
| 73 | `presidio-anonymizer/presidio_anonymizer/operators/redact.py` | 706 | 25 | `1ce12ce2028fc09c1019f85c844fcd2849a84fa5caea34dd50052095a435d233` |
| 74 | `presidio-anonymizer/presidio_anonymizer/operators/replace.py` | 982 | 32 | `a96c92b2034b4a50f9f188deadcc08c5063b9b987a77b039fe766fa43f4341f8` |
| 75 | `presidio-anonymizer/presidio_anonymizer/services/validators.py` | 3250 | 92 | `efafa1601adb58fb0b57f7432708490388a2cbec88e16ae4fbca228f105813bf` |
| 76 | `presidio-image-redactor/README.md` | 5613 | 164 | `32c14dc8045eb2300ad9dc564f67c685ea07302af2457e1c6c96ead8d5bffe1a` |
| 77 | `presidio-image-redactor/app.py` | 3573 | 90 | `118aa6d117a568cb386c0a3503f1f763d8ede5545d9bce7df1791840e33cfdc5` |
| 78 | `presidio-image-redactor/presidio_image_redactor/bbox.py` | 7302 | 190 | `8b3353a853aaef41e274431500887b442fc1e363c563a8e7444da8baa13a7996` |
| 79 | `presidio-image-redactor/presidio_image_redactor/image_analyzer_engine.py` | 16266 | 439 | `91009439e7e9b4fb9381f7f9f234d9d81c6cc1d2da85a0cc1b1380012efaaa47` |
| 80 | `presidio-image-redactor/presidio_image_redactor/image_processing_engine.py` | 12539 | 374 | `ed87e34d053b996390ad0fd9721bf3031231589060a87a27b38779da1e2ea0fd` |
| 81 | `presidio-image-redactor/presidio_image_redactor/image_redactor_engine.py` | 5358 | 147 | `f66f8831f1b70b4d9da18a471d7fe33916bb387d3faff4ebd3622b307a28ade5` |
| 82 | `presidio-image-redactor/presidio_image_redactor/ocr.py` | 981 | 30 | `9fbc7526d1fe7e46c5f1fbdfda444fdbce3c25d5c8e7d54f5b8c49dd73878f4a` |
| 83 | `presidio-image-redactor/presidio_image_redactor/tesseract_ocr.py` | 615 | 18 | `7319e3b3268bdede82f092507bcb4eb25bbc0de39989c9e9a44854477604686d` |
| 84 | `presidio-structured/README.md` | 2360 | 53 | `fe16b4ab6e88e3d1eab6cec197bf4324e9b724ee7b24ddde2c246bb05dc421c3` |
| 85 | `presidio-structured/presidio_structured/__init__.py` | 601 | 26 | `fd98c33f3881920207bf16cf2212bfe2b8148df6843efc722cd2476579aeab0f` |
| 86 | `presidio-structured/presidio_structured/analysis_builder.py` | 15989 | 418 | `f408b81809b0b752edf2d7ef0a7fc12183fc0afc6a0fe9942a5009d40f31c6be` |
| 87 | `presidio-structured/presidio_structured/config/structured_analysis.py` | 468 | 20 | `d02445575a0e911247ec3480fb7ec1cd687c202d03b52060c99a8bfb07b2cbbb` |
| 88 | `presidio-structured/presidio_structured/data/data_processors.py` | 8351 | 221 | `970ba19b20abedf81f40f2549fd254096b0889ca1f550925d5b064b9fc201c9f` |
| 89 | `presidio-structured/presidio_structured/data/data_reader.py` | 3300 | 109 | `ca4a2add4dfc8e3af3eda184bb415fb3bb6af44faf10ccce274d6bf9752dd5e1` |
| 90 | `presidio-structured/presidio_structured/structured_engine.py` | 2520 | 68 | `c244d21abb3b84a4e2f6a605fa9fafb3c38b9d45187ec8b5d8ff2f1335bb7744` |

## 五、引用入口与相关文档

- 专题入口：[README.md](../README.md)
- 机制主文：[机制与源码拆解.md](../机制与源码拆解.md)
- 五篇注释索引：[拆解注释/README.md](../拆解注释/README.md)
- 检测映射：[检测映射.md](../检测映射.md)
- 校验清单：[SHA256SUMS.txt](SHA256SUMS.txt)
- 来源说明（含未复制来源、取得方式、未执行声明与已知缺口）：[Presidio敏感信息识别与匿名化.md](../../../../../参考资料/来源说明/红队与对抗/Presidio敏感信息识别与匿名化.md)
- 归档中 7 篇文档：`docs/learn_presidio/concepts.md`、`docs/analyzer/index.md`、`docs/analyzer/decision_process.md`、`docs/anonymizer/index.md`、`docs/structured/index.md`、`docs/image-redactor/index.md`、`docs/design.md`。

本说明与全部归档仅用于静态阅读核对；未安装、未运行 Presidio 或任何脚本、服务、模型与测试。

<!-- kb-navigation:start -->

- [Presidio-2.2.366/](Presidio-2.2.366/)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
