# DICOM PS3.10/PS3.8 与 PACS 元数据/像素 PHI 边界（R-DEEP-170）

范围：DICOM 文件格式（PS3.10）、上层网络协议 PDU（PS3.8）、DIMSE 服务（C-STORE/C-FIND/C-MOVE）、Basic Worklist，以及 PHI 在元数据、序列、叠加层与烧录像素中的分布与脱敏边界。本页补齐通用文本/PDF 脱敏工具（如 Presidio）**不处理 DICOM 元数据 PHI 与像素烧录文本**的缺口。脱敏配置见 [代码卡/元数据与像素脱敏配置.md](代码卡/元数据与像素脱敏配置.md)；仅在隔离授权影像数据集上核对，不对真实 PACS 执行写入或检索。

## 1. PS3.10 文件结构与元数据 PHI 落点

[python-hl7 之外，DICOM 文件结构由 pydicom `src/pydicom/filereader.py`](上游原文/pydicom/src/pydicom/filereader.py) `read_preamble()`（L795–855）实现：先读 128 字节 preamble，再读 4 字节 `b"DICM"`；若偏移 128 处不是 `DICM` 且 `force=False`，抛 `InvalidDicomError`，提示 “Use force=True to force reading”。`_read_file_meta_info()`（L708–780）随后读取文件元信息组（组号 `0002`），并核对 `(0002,0000) FileMetaInformationGroupLength` 与实际读取长度（L767–780）。[filewriter.py](上游原文/pydicom/src/pydicom/filewriter.py) L1170–1187 与 L1368–1455 说明 DICOM 文件格式由 128 字节 preamble + `DICM` + 文件元信息 + 数据集构成，自动补齐 `TransferSyntaxUID`、`MediaStorageSOPClassUID` 与 128 字节全零 preamble。

文件元信息与数据集中的 PHI/准标识符落点：

| 位置 | 典型元素 | 风险说明 |
| --- | --- | --- |
| 文件元信息组 `0002` | `(0002,0003)` MediaStorageSOPInstanceUID、`(0002,0010)` TransferSyntaxUID | UID 可关联同一患者跨检查影像；重标识需同时处理对象内 UID 链路 |
| 患者与检查模块 | `(0010,0010)` PatientName、`(0010,0020)` PatientID、`(0010,0030)` PatientBirthDate、`(0008,0050)` AccessionNumber、`(0008,0080)` InstitutionName | 通用文本脱敏器扫描不到二进制 DICOM 的 VR/标签结构 |
| 序列与私有标签 | `(0040,xxxx)` 计划/预约步骤、`(7FE0,0010)` Pixel Data 之外的私有标签 | [RSNA 去标识协议](上游原文/RSNA-anonymizer/docs/en/deidentification-protocol.md) L9 明确 “Many clinical workflow and private tags are removed” |
| 图形与叠加 | Curve/Overlay 组、`Icon Image Sequence (0088,0200)` | PS3.15 Appendix E 要求移除或清洗含标识的 overlay；Icon Image 像素无法清洗时应删除 |

## 2. PDU 与 DIMSE 服务

[pynetdicom `pynetdicom/pdu.py`](上游原文/pynetdicom/pynetdicom/pdu.py) L1–19 列出 PS3.8 的七种 PDU：`A_ASSOCIATE_RQ`、`A_ASSOCIATE_AC`、`A_ASSOCIATE_RJ`、`P_DATA_TF`、`A_RELEASE_RQ`、`A_RELEASE_RP`、`A_ABORT_RQ`；L74–85 说明 PDU 由固定字段与可选变长 item 组成，引用 DICOM Standard Part 8 Section 9.3。关联阶段协商 Application Context、Presentation Context（SOP Class + Transfer Syntax）与 User Information，随后通过 `P_DATA_TF` 承载 DIMSE 消息。

[pynetdicom `pynetdicom/dimse.py`](上游原文/pynetdicom/pynetdicom/dimse.py) L100–139 给出 DIMSE 报文类与请求/响应配对：`C_FIND_RQ/C_FIND_RSP`、`C_MOVE_RQ/C_MOVE_RSP`、`C_STORE_RQ/C_STORE_RSP` 等。[service_class.py](上游原文/pynetdicom/pynetdicom/service_class.py) `StorageServiceClass.SCP()`（L1515–1566）回显 `MessageID`、`AffectedSOPInstanceUID`、`AffectedSOPClassUID`，触发 `evt.EVT_C_STORE`（L1541–1548）后发送 `C-STORE-RSP`；处理器异常时返回状态 `0xC211`（L1543）。`QueryRetrieveServiceClass`（L1569 起）承载查询/检索服务，`C-FIND` 的 SCP 实现见 L2520 起。

Worklist（Basic Worklist Management Service）本质是利用 `C-FIND` 查询对端 AE 的工作列表：[docs/examples/basic_worklist.rst](上游原文/pynetdicom/docs/examples/basic_worklist.rst) L4–7 写明 “Querying of the SCP for worklists is accomplished by utilising the DIMSE C-FIND service”；L36–58 的 Identifier 含 `PatientName = '*'`、`ScheduledProcedureStepSequence`、`ScheduledStationAETitle`、`ScheduledProcedureStepStartDate`、`Modality`，即 Worklist 响应本身包含患者姓名与检查安排，属于 PHI 暴露面。C-MOVE 的检索语义还会让 SCP 向指定 Move Destination AE 发起 `C-STORE`，因此“查询—检索—存储”链路上的每一跳都可能复制完整数据集。

## 3. PS3.15 Appendix E Profile 与像素烧录文本

[DICOM PS3.15 2023b Chapter E（Attribute Confidentiality Profiles，Normative）](上游原文/文档/DICOM-PS3.15-2023b-chapterE.html) 的 Note 明确指出：“Use of the Attribute Confidentiality Profiles does not guarantee that all individually identifying information will be removed, i.e., de-identification of the Attributes does not imply de-identification of the Information Object.” 并对烧录文本写道：“e modality does not generate such burned in identification in the first place, or by removing it through the use of the Clean Pixel Data Option; see Section E.3”，同时 “The means by which burned in or graphic identifying information is located and removed is outside the scope of this Standard”。关于选项表，原文说明：“The Clean Pixel Data and Clean Recognizable Visual Features Options are not listed in this table, since they are defined by descriptions of operations on the Pixel Data itself”；Icon Image Sequence 的像素无法清洗时应删除该序列，`Original Attributes Sequence (0400,0561)` 一般也需要处理。

[RSNA DICOM Anonymizer 去标识协议](上游原文/RSNA-anonymizer/docs/en/deidentification-protocol.md) L3–36 将上述标准落到工程实践：遵循 PS3.15 Appendix E 的 Basic Application Confidentiality Profile；患者姓名与 ID 改为项目内一致的匿名值；UID 按原值哈希派生以保持影像间关联；日期按患者哈希偏移移动以保留时间顺序与间隔；清除 Curve/Overlay 组；“The classic profile options ‘clean pixel data’ and ‘clean recognizable visual features’ are **not** claimed as automatic DICOM profile bits alone”，烧录文本与面部模糊通过可选 AI 功能实现（见 [02-remove-burned-in-text/index.md](上游原文/RSNA-anonymizer/docs/en/08-process/02-remove-burned-in-text/index.md)）。这说明**仅配置 DICOM 标签脱敏配方不会自动擦除烧录像素文本**。

同章对非像素图形给出明确要求：“If non-pixel data graphics or overlays contain identification, the de-identifier is required to remove them, or clean them if the Clean Graphics Option is supported. See Section E.3.3”。因此去标识流水线至少要分别记录两类结果：属性级动作（删除/替换/偏移/保留）与像素/图形级动作（烧录文本擦除、overlay 清理、icon 删除），不能用“已应用 Basic Application Confidentiality Profile”一句结论覆盖两者。其余可选配置档名称与字节级要求写卡时按 PS3.15 现行版本核对。

[pydicom/dicom-cleaner `header/README.md`](上游原文/pydicom-dicom-cleaner/header/README.md) L3–4 描述了另一条路径：用 `deid` 配方标记含 PHI 的图像，再用黑像素覆盖对应区域；L71–87 给出 `--detect`（只检测不擦除）、`--deid`（自定义配方）与 `--save {png,dicom,pdf}` 选项。[header/main.py](上游原文/pydicom-dicom-cleaner/header/main.py) L48–76 定义这些参数，L89–125 用 `DicomCleaner(output_folder=..., deid=args.deid)` 逐文件执行 `client.detect(dicom_file)` 与 `client.clean()`，并输出 JSON 标记摘要与报告。该实现依赖 `deid` 配方与 OCR 检测，存在漏检边界，不得作为合规保证。

## 3.1 数据元素编码与去标识核对表

DICOM 数据集元素以 `(组号,元素号)` 标识，后跟 VR（Value Representation，如 `PN` 患者姓名、`LO` 长字符串、`DA` 日期、`UI` 唯一标识、`OB/OW` 二进制、`SQ` 序列）与长度；显式 VR 与隐式 VR 由文件元信息 `(0002,0010) TransferSyntaxUID` 决定（见 [filewriter.py](上游原文/pydicom/src/pydicom/filewriter.py) L1368–1396）。因此按纯文本正则扫描文件无法可靠解析元素边界，应先用 DICOM 解析器读取数据集，再按标签与 VR 决定处理方式；`SQ` 嵌套序列中的 PHI 需递归遍历，不能只处理顶层元素。

| 核对项 | 元数据处理 | 像素/非像素图形处理 |
| --- | --- | --- |
| 直接身份标识 | `(0010,0010)` PatientName、`(0010,0020)` PatientID、`(0010,0030)` PatientBirthDate 删除或项目内匿名化 | 图像角标/页眉中的姓名、ID、出生日期需 OCR 或人工复核后擦除 |
| 检查与流水关联 | `(0008,0050)` AccessionNumber、`(0002,0003)` SOPInstanceUID、`(0020,000D)` StudyInstanceUID 按项目哈希派生 | 影像内嵌二维码/条码若含相同标识，同样属于烧录文本 |
| 机构与人员 | `(0008,0080)` InstitutionName、`(0040,xxxx)` 申请/执行医师信息移除或泛化 | 语音/视频或可见面部属于 Clean Recognizable Visual Features 范畴 |
| 私有与图形组 | 奇数组成员私有标签按白名单清理；Curve/Overlay 组移除 | `Icon Image Sequence (0088,0200)` 无法清洗则删除；`Original Attributes Sequence (0400,0561)` 防原值残留 |
| 日期与临床上下文 | 日期按患者偏移以保留顺序，年龄/性别等按用途决定是否保留 | 烧录日期须与元数据偏移一致，否则出现时间线矛盾 |

DIMSE 服务与 PHI 关系：

| 服务 | 请求/响应原语 | 与 PHI 的关系 |
| --- | --- | --- |
| C-STORE | `C_STORE_RQ` / `C_STORE_RSP` | 传输整个数据集（含全部元数据与像素）；`StorageServiceClass.SCP()` 异常响应 `0xC211` |
| C-FIND | `C_FIND_RQ` / `C_FIND_RSP` | Worklist 与 Query/Retrieve 查询；Identifier 可含 `PatientName = '*'` 等匹配键与返回属性 |
| C-MOVE | `C_MOVE_RQ` / `C_MOVE_RSP` | 指示 SCP 向目标 AE 发起 C-STORE，实际复制数据集到第三方 AE，需核对 Move Destination 授权 |
| C-GET | `C_GET_RQ` / `C_GET_RSP` | 在同一关联上回传匹配数据集，同样复制完整 PHI |

## 4. 检测观测与核对清单

| 观测面 | 信号与日志/事件字段 | 误报边界 |
| --- | --- | --- |
| 关联与 PDU | AETitle、主叫/被叫 IP 与端口、`A-ASSOCIATE-RQ/AC/RJ` 原因码、`P_DATA_TF` 频次、关联时长、异常 `A-ABORT` | 设备重启、PACS 负载均衡与影像迁移会产生大量合法关联与中止；需先建立 AE 白名单 |
| DIMSE 操作 | `C-STORE` 的 `AffectedSOPClassUID`/`AffectedSOPInstanceUID` 与状态码（如 `0xC211` 处理器异常）、`C-FIND` Identifier 字段、`C-MOVE` Move Destination | 临床调阅、Worklist 常规查询与备份会触发同类 DIMSE；C-MOVE 目标 AE 需与配置核对 |
| 元数据 PHI | 导出 datasets、PACS 日志或测试集中 `(0010,0010)`、`(0010,0020)`、`(0010,0030)`、`(0008,0050)` 与私有标签未被替换 | 脱敏研究数据集可能故意保留部分临床上下文；按去标识目的与接收方判断 |
| 像素 PHI | 图像角标/页眉中的姓名、ID、日期；`Icon Image Sequence (0088,0200)`、`Overlay` 组残留 | OCR 对低对比度、斜体、不同字体易漏检；自动检测通过不等于无烧录文本 |
| 复现边界 | 仅隔离授权样本、仅离线文件副本或回环 `127.0.0.1` 自建 SCP；禁止对真实 PACS 执行 C-MOVE/C-STORE | 回环示例中的 `CTSCANNER`/`127.0.0.1:11112` 为文档示例，不得替换为生产 AET/IP |

- ATT&CK 映射：写卡时核对（DICOM PDU/DIMSE 本身不直接对应固定技术条目；涉及凭据滥用或数据外传时按实际行为对照现行版本）。
- 核对顺序：先核对 AE 白名单与 TLS/加密传输配置 → 核对元数据配方是否覆盖私有标签与 UID 链路 → 单独核对像素烧录文本与 overlay/icon → 核对去标识后仍保留的准标识符是否符合用途。
- 保留的临床上下文（如年龄、性别、检查描述、厂商型号）应在配方中显式列出并留审批记录；未列入白名单的元素按删除处理，避免私有标签携带非预期 PHI。

## 5. 来源与许可

- 来源与固定版本：
  - DICOM PS3.15 2023b Chapter E（Attribute Confidentiality Profiles，Normative），<https://dicom.nema.org/medical/dicom/2023b/output/chtml/part15/chapter_E.html>，库内 [上游原文/文档/DICOM-PS3.15-2023b-chapterE.html](上游原文/文档/DICOM-PS3.15-2023b-chapterE.html)；标准版权归 NEMA，独立归档，不并入自写 MIT 内容。
  - `pydicom/pydicom`，<https://github.com/pydicom/pydicom>，分支 `main`，commit `cce2e794b55360a90e7ecee80f2fc0e4a1019108`，许可见 [上游原文/pydicom/LICENSE](上游原文/pydicom/LICENSE)。
  - `pydicom/pynetdicom`，<https://github.com/pydicom/pynetdicom>，分支 `main`，commit `0b653d5b99fdd93aa4e68532491f3d02dbff9755`，许可见 [上游原文/pynetdicom/LICENCE](上游原文/pynetdicom/LICENCE)。
  - `RSNA/anonymizer`，<https://github.com/RSNA/anonymizer>，分支 `master`，commit `04b8784e57a829ced4ee1cb6ca577a4444b8b8a2`，Apache-2.0（保留 `LICENSE`）。
  - `pydicom/dicom-cleaner`，<https://github.com/pydicom/dicom-cleaner>，分支 `master`，commit `c6e61d25c02c7e0550e91f679a820699eed60a87`，上游无根目录 LICENSE，`header/main.py` 文件头声明 BSD-3-Clause（独立归档）。
- 取得时间：2026-12-24；汇总见 [上游原文/README.md](上游原文/README.md)。适用条件：本目录补写文案为 MIT；第三方原文按各自许可独立归档，标准条款以 NEMA 现行版本为准。
- 证据状态：`静态摘录`（对标准 Chapter E 与四个上游仓库的关键源码/文档做逐行摘录；未连接真实 PACS、未运行去标识流水线、未对真实影像做像素擦除验证）。
