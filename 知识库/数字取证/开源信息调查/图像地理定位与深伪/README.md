# 图像地理定位、OSINT 与深度伪造（R-AUDIT-57）

范围：图像元数据与视觉线索、地理定位方法、开源情报交叉验证、深度伪造识别与社工风险、授权边界。本文面向自有图像或合法公开材料的取证核对，不写针对真实个人的追踪、去匿名、身份冒充或伪造生成步骤。

证据状态：**静态摘录**（ExifTool 与 Dessa DeepFake Detection 上游源码及文档）。未在本机运行 ExifTool 解析或训练/推理深伪检测器，未对任何真实图片做定位或身份判断。

## 1. 机制与材料拆解

### 1.1 图像元数据与 GPS 线索

上游代码：[ExifTool-e3262213/exiftool](上游原文/ExifTool-e3262213/exiftool)、[README](上游原文/ExifTool-e3262213/README)、[LICENSE](上游原文/ExifTool-e3262213/LICENSE)（ExifTool，commit `e326221318b6a720bc2009e9594a32975968f3da`）。

- 元数据字段集合：`exiftool` 第 7083–7098 行的 `-geotag` 文档列出可由轨迹写入的字段：`GPSLatitude`、`GPSLatitudeRef`、`GPSLongitude`、`GPSLongitudeRef`、`GPSAltitude`、`GPSAltitudeRef`、`GPSDateStamp`、`GPSTimeStamp`、`GPSDateTime`、`GPSMeasureMode`、`GPSDOP` 等，并注明 `"By default, in image files tags are created in EXIF, and updated in XMP only if they already exist."` 第 7126–7127 行说明 API `Geolocation` 选项可写入最近城市的名称、省/州与国家。
- 地理名称数据库：`exiftool` 第 752–770 行 `-listgeo` 分支加载 `Image::ExifTool::Geolocation`，输出列原文为 `"City,Region,Subregion,CountryCode,Country,TimeZone,FeatureCode,Population,Latitude,Longitude"`；第 1487–1492 行说明无输入文件时可仅按 `Geolocation` 选项输出位置信息；第 2260 行 `$geoOnly` 仅保留 `Geolocation` 前缀标签。
- 时间与同步前提：第 7083–7085 行注明 `Geotime` 无时区时采用本机本地时区；第 7100–7108 行给出 `Geosync` 时间校正与分段漂移校准。时区误判、设备钟漂移与轨迹时间不匹配会直接造成错误定位。

### 1.2 视觉线索与开源情报交叉验证

- 视觉线索分层：路牌/店招文字与语言、建筑风格与道路标线、车辆牌照样式、植被与地形、太阳高度与阴影方向（配合 EXIF `GPSDateTime` 或时间线索）、天际线与公共设施；单一线索只能给出候选范围。
- 交叉验证顺序：先保留原始字节副本并计算 SHA-256，再做元数据、视觉线索与公开地理资料（地图、街景、官方公开影像）三方比对；记录每项判断的支持证据、反证与置信度，避免确认偏误。
- 元数据可靠性边界：社交平台转码、截图、重新压缩会剥离或改写 EXIF；GPS 坐标也可被手工写入（上节 `-geotag` 即为合法写标签功能），因此元数据只能作为线索，必须与视觉证据和来源链一致才具备佐证价值。

### 1.3 深度伪造识别与域偏移

上游代码：[Dessa-DeepFake-Detection-97a18a13/README.md](上游原文/Dessa-DeepFake-Detection-97a18a13/README.md)、[model.py](上游原文/Dessa-DeepFake-Detection-97a18a13/model.py)、[train.py](上游原文/Dessa-DeepFake-Detection-97a18a13/train.py)（Dessa Visual DeepFake Detection，commit `97a18a13c7f218e6bd8ba4c7e8accc5b5faba76d`）。

- 泛化限制（README 第 8–17 行）摘录：`"We show that the model proposed in current state of the art in video manipulation (FaceForensics++) does not generalize to real-life videos randomly collected from Youtube."` 与 `"We show the need for the detector to be constantly updated with real-world data"`。结论：检测器在基准集上的高分不代表对真实世界样本有效，存在明显域偏移。
- 模型结构：`model.py` 的 `create_model(use_hidden_layer, dropout)`（第 27–56 行）加载 `models.resnet18(pretrained=True)`，把 `model.fc` 替换为二分类头（可选 `Dropout` → `Linear` → `ReLU` → `BatchNorm1d` → `Dropout` → `Linear(in_features // 2, 2)`，或简化为 `Dropout` → `Linear(in_features, 2)`），并调用 `model = model.cuda()`；输入为抽帧图像，输出两类 logits。
- 验证口径：`train.py` 的 `validate(model, val_dl, criterion, records, data_name)`（第 101–146 行）切 `model.eval()` 与 `torch.no_grad()`，用 `_, predicted = torch.max(outputs.data, 1)` 得到预测，累加 `correct_count / total` 与 `val_loss`，收集 `all_labels`/`all_predictions` 计算 `extra_metric`，并分别记录 `base` 与 `augment` 两组验证结果。该实现只给整体准确率与自定义指标，未给校准阈值或置信区间，不能直接当鉴定结论。

### 1.4 社工风险与授权边界

- 社工风险：伪造语音/视频用于冒充熟人、伪造紧急事件或制造虚假佐证；识别应优先走独立渠道回拨核验、来源链（C2PA/数字签名、发布账号历史、原始上传时间）与多模态一致性核对，而不是只依赖单个分类器分数。
- 授权边界：只处理自有材料、已公开且允许取证分析的材料或获授权的案件材料；不做真实个人位置追踪、隐蔽身份关联或伪造内容制作与分发。取证报告应写明方法、版本、局限与证据状态，不把概率分数写成确定性事实。
- 链条保全：从获取时即记录原件哈希、获取时间、来源 URL 与转存路径，校验后续副本哈希一致；跨格式转换保留原始文件与转换说明，避免把转码产物当成原件分析。

### 1.5 交叉验证记录模板

下表用于自有或授权材料的离线核对，每行只写可复核的观察与出处，不写个人身份推断。

| 观察项 | 记录字段 | 支持/矛盾判定 | 证据处理 |
| --- | --- | --- | --- |
| 文件与元数据 | `<IMAGE_FILE>`、`sha256`、`EXIF:GPSLatitude`、`EXIF:GPSLongitude`、`EXIF:GPSDateTime`、`Software` | 与公开地理资料的坐标范围是否一致；时区与设备时间是否自洽 | 只读副本分析，保留原始字节与哈希 |
| 视觉线索 | 路牌文字、语言、建筑、道路标线、植被、阴影方向、天际线 | 多条独立线索是否收敛到同一候选区域；有无反证 | 标注可复核的公开对照来源，不写个人定位结论 |
| 来源链 | `first_seen_utc`、`source_url`、`archive_hash`、`repost_chain` | 最早可见时间与 exif 拍摄时间是否冲突；账号历史是否连续 | 只记录公开可验证字段，不做隐蔽身份关联 |
| 深伪核验 | `model_version`、`base_val_acc`、`augment_val_acc`、`score`、`threshold`、独立渠道核验结果 | 分类器分数与来源链、音画一致性、光照/压缩伪影是否一致 | 分数只作辅助线索，结论需人工复核并声明域偏移 |

判定规则：元数据、视觉线索、来源链三者一致才可写「相互印证」；任一维度缺失写「未覆盖」，冲突写「待复核」，不得用单一分类器或单一 GPS 字段下结论。

## 2. 检测观测与核对清单

| 信号 | 日志/事件字段 | 误报边界 | ATT&CK ID |
| --- | --- | --- | --- |
| EXIF/XMP GPS 与描写位置冲突 | 元数据 `EXIF:GPSLatitude`、`EXIF:GPSLongitude`、`EXIF:GPSDateTime`、`EXIF:Make`、`EXIF:Model`、`EXIF:Software`、`XMP:CreateDate`、`FileType` | 平台转码会清空 GPS；`-geotag` 等工具可合法写入坐标；须与时间、视觉线索交叉核对 | 写卡时核对 |
| 转码、重压缩与元数据剥离痕迹 | 文件 `sha256`、`file_size`、`encoder_signature`、`jpeg_quantization_tables`、`metadata_presence`、`source_platform` | 正常聊天软件转发、缩略图与截图均会转码，不能单独证明篡改 | 写卡时核对 |
| 深伪分类器分数与域偏移 | 推理记录 `model_version`、`dataset_split`（`base`/`augment`）、`prediction_label`、`class_probabilities`、`val_accuracy`、`extra_metric` | 光照、美颜滤镜、低码率、非训练分布人脸会触发误判；准确率需按与目标相近的真实样本重新校准 | 写卡时核对 |
| 来源链与账号时间线不一致 | OSINT 台账 `first_seen_utc`、`source_url`、`archive_hash`、`account_creation`、`cross_post_digest` | 转载、时区显示差异与缓存时间戳会造成表面冲突；需保留原始证据再判断 | 写卡时核对 |

核对清单（仅自有或授权材料逐项确认，不写实测结论）：

- [ ] 保留原始文件只读副本与 SHA-256；所有分析在副本上进行，不修改原件。
- [ ] 记录元数据字段清单与 `-listgeo` 版本/数据库版本；声明 `Geotime` 时区与 `Geosync` 前提。
- [ ] 把视觉线索、公开地理资料与元数据逐条对照，分别标注支持、矛盾与未知。
- [ ] 记录来源 URL、首次可见时间与转存哈希，核对副本与原件一致性。
- [ ] 若使用深伪检测器，记录模型版本、训练数据域、`base`/`augment` 验证口径与阈值选择理由，不给确定性结论。
- [ ] 核对上表字段在本机取证工具与台账中是否落盘；ATT&CK ID 写卡时核对，不凭猜测回填。

### 2.1 误报治理与证据边界

- GPS 元数据既可被平台剥离，也可被 `-geotag` 等工具合法写入；坐标存在只说明文件携带该标签，不能替代视觉与来源链核对。
- 深伪检测器的域偏移是主要误报来源：README 明确指出 FaceForensics++ 训练模型不能泛化到随机收集的 YouTube 真实视频；美颜滤镜、弱光、高压缩与未见过的生成方法都可能改变分数，须按与目标相近的样本重新校准阈值。
- 转码和重压缩是社交平台常态，不能把元数据缺失单独当作篡改证据；应结合量化表、编码器签名与最早可见版本比对。
- 本文未记录本机解析输出、定位命中率或检测器实测分数；任何回填为 `靶场实测` 的结论须附原始哈希、工具版本与脱敏台账。

## 3. 来源与许可

- 上游代码：ExifTool，commit `e326221318b6a720bc2009e9594a32975968f3da`，来源 `https://github.com/exiftool/exiftool`；取得时间 2026-12-24；许可 Perl Artistic License 或 GPL（README 第 176 行，归档 `LICENSE` 为 GPL-3.0 原文），**独立归档，不并入自写 MIT 内容**。
- 上游代码：Dessa Visual DeepFake Detection，commit `97a18a13c7f218e6bd8ba4c7e8accc5b5faba76d`，来源 `https://github.com/dessa-oss/DeepFake-Detection`；取得时间 2026-12-24；许可 MIT License（见归档 `LICENSE`，Copyright (c) 2019 DeepLearning Financial Technologies Inc.）。
- 库内归档：[上游原文/README.md](上游原文/README.md)、[上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)、[ExifTool-e3262213/exiftool](上游原文/ExifTool-e3262213/exiftool)、[ExifTool-e3262213/README](上游原文/ExifTool-e3262213/README)、[ExifTool-e3262213/LICENSE](上游原文/ExifTool-e3262213/LICENSE)、[Dessa-DeepFake-Detection-97a18a13/README.md](上游原文/Dessa-DeepFake-Detection-97a18a13/README.md)、[Dessa-DeepFake-Detection-97a18a13/model.py](上游原文/Dessa-DeepFake-Detection-97a18a13/model.py)、[Dessa-DeepFake-Detection-97a18a13/train.py](上游原文/Dessa-DeepFake-Detection-97a18a13/train.py)、[Dessa-DeepFake-Detection-97a18a13/LICENSE](上游原文/Dessa-DeepFake-Detection-97a18a13/LICENSE)。
- 本文为项目原创补写，采用 MIT 许可；适用条件：仅用于自有或授权材料的取证核对与教学，不作为身份认定、位置追踪或司法鉴定结论。证据状态：**静态摘录**。
