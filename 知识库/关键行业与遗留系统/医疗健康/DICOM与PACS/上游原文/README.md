# 上游原文归档说明：DICOM 与 PACS PHI 边界

本目录保存 [DICOM_PHI边界.md](../DICOM_PHI边界.md) 与 [代码卡/元数据与像素脱敏配置.md](../代码卡/元数据与像素脱敏配置.md) 引用与核对的标准选章、源码与许可原件，按原字节复制，未做翻译、注释或改写。取得时间统一为 **2026-12-24**，仅作静态阅读与离线文档核对。

- 版权与分发边界：DICOM PS3.15 标准版权归 NEMA；`pydicom` 与 `pynetdicom` 按各自 `LICENSE`/`LICENCE` 分发，`RSNA/anonymizer` 为 Apache-2.0，`pydicom/dicom-cleaner` 文件头声明 BSD-3-Clause。第三方原文**独立归档，不并入自写 MIT 内容**。
- 证据状态：`静态摘录`（未连接真实 PACS、未运行去标识流水线）。

## 来源 URL、固定版本与许可

| 子目录 | 上游项目/文档与 URL | 固定分支与提交 commit / 版本 | 许可与许可文件 | 源文件数（不含许可/说明） |
| --- | --- | --- | --- | --- |
| `文档/` | DICOM PS3.15 2023b Chapter E，<https://dicom.nema.org/medical/dicom/2023b/output/chtml/part15/chapter_E.html> | 2023b，Chapter E（Normative）；抓取 2026-12-24 | NEMA 标准版权，独立归档 | 1 |
| `pydicom/` | pydicom/pydicom，<https://github.com/pydicom/pydicom> | 分支 `main`，commit `cce2e794b55360a90e7ecee80f2fc0e4a1019108` | 见 `LICENSE` | 3 |
| `pynetdicom/` | pydicom/pynetdicom，<https://github.com/pydicom/pynetdicom> | 分支 `main`，commit `0b653d5b99fdd93aa4e68532491f3d02dbff9755` | 见 `LICENCE` | 4 |
| `RSNA-anonymizer/` | RSNA/anonymizer，<https://github.com/RSNA/anonymizer> | 分支 `master`，commit `04b8784e57a829ced4ee1cb6ca577a4444b8b8a2` | Apache-2.0（`LICENSE`） | 2 |
| `pydicom-dicom-cleaner/` | pydicom/dicom-cleaner，<https://github.com/pydicom/dicom-cleaner> | 分支 `master`，commit `c6e61d25c02c7e0550e91f679a820699eed60a87` | 上游无根目录 LICENSE；`header/main.py` 文件头声明 BSD-3-Clause | 2 |

## 各文件说明与对应主文档小节

| 归档相对路径 | 原仓库路径 | 选取内容与关键定义 | 对应主文档小节 |
| --- | --- | --- | --- |
| `文档/DICOM-PS3.15-2023b-chapterE.html` | 官方标准 HTML | Basic Application Confidentiality Profile 的 Note：“de-identification of the Attributes does not imply de-identification of the Information Object”；Clean Pixel Data Option（E.3）、Clean Recognizable Visual Features、Icon Image Sequence 与 Original Attributes Sequence 处理 | 3 |
| `pydicom/src/pydicom/filereader.py` | `src/pydicom/filereader.py` | `read_preamble()`（L795–855，128 字节 preamble + `DICM` @128）；`_read_file_meta_info()`（L708–780，`(0002,0000)` 长度核对） | 1 |
| `pydicom/src/pydicom/filewriter.py` | `src/pydicom/filewriter.py` | 文件格式说明（L1170–1187）与 `TransferSyntaxUID`/`MediaStorageSOPClassUID`/preamble 自动补齐（L1368–1455） | 1 |
| `pydicom/doc/guides/user/what_is_dicom.rst` | `doc/guides/user/what_is_dicom.rst` | DICOM 标准组成与文件/网络交换概览 | 1、2 |
| `pynetdicom/pynetdicom/pdu.py` | `pynetdicom/pdu.py` | 七种 PDU 列表与 PS3.8 Section 9.3 引用（L1–19、L74–85） | 2 |
| `pynetdicom/pynetdicom/dimse.py` | `pynetdicom/dimse.py` | DIMSE 原语与 `C_FIND_RQ`/`C_MOVE_RQ`/`C_STORE_RQ` 请求响应配对（L100–139） | 2 |
| `pynetdicom/pynetdicom/service_class.py` | `pynetdicom/service_class.py` | `StorageServiceClass.SCP()`（L1515–1566，`EVT_C_STORE`、`0xC211`）；`QueryRetrieveServiceClass`（L1569 起）与 `C-FIND` SCP（L2520 起） | 2 |
| `pynetdicom/docs/examples/basic_worklist.rst` | `docs/examples/basic_worklist.rst` | Basic Worklist 通过 `C-FIND` 查询（L4–7）；Identifier 含 `PatientName`、`ScheduledProcedureStepSequence` 等（L36–58） | 2 |
| `RSNA-anonymizer/docs/en/deidentification-protocol.md` | `docs/en/deidentification-protocol.md` | PS3.15 Appendix E 实现口径、UID 哈希、日期偏移、私有标签与 overlay 移除、AI 烧录文本清理（L1–36） | 3 |
| `RSNA-anonymizer/docs/en/08-process/02-remove-burned-in-text/index.md` | 同名路径 | 烧录文本清理功能说明 | 3 |
| `pydicom-dicom-cleaner/header/README.md` | `header/README.md` | `deid` 配方与黑像素覆盖、`--detect`/`--deid`/`--save` 选项（L3–4、L71–87） | 3 |
| `pydicom-dicom-cleaner/header/main.py` | `header/main.py` | 参数定义（L48–76）、`DicomCleaner.detect()`/`clean()` 调用（L89–125）与 BSD-3-Clause 版权头 | 3 |

## 排除范围与校验

- 排除了 `pydicom` 的 `.dcm` 测试数据与像素处理模块、`pynetdicom` 的服务类其余实现、`RSNA/anonymizer` 的多语言文档与截图、`dicom-cleaner` 的 OCR 训练图片与容器构建脚本；未复制二进制、vendor 或超过 5 MB 的单个文件。
- DICOM PS3.10/PS3.8/PS3.4 标准正文未在 `上游原文/` 归档；条款号与行为按 PS3.15 选章与上游源码静态核对，写卡时以现行标准文本复核。
- `SHA256SUMS.txt` 记录本目录除自身外全部文件的 SHA-256（含本 `README.md` 与许可文件），每行 `<hash>  <相对路径>`（相对本目录，正斜杠分隔）。
