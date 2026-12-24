# 上游原文：图像地理定位、OSINT 与深度伪造

## 1. ExifTool（图像元数据与地理标签）

- 来源项目：`exiftool/exiftool`
- 来源 URL：https://github.com/exiftool/exiftool
- 固定 commit：`e326221318b6a720bc2009e9594a32975968f3da`（`--depth 1` 克隆默认分支所得 HEAD）
- 取得时间：2026-12-24
- 取得方式：`git clone --depth 1`
- 许可：Perl Artistic License 或 GPL（`README` 第 176 行；归档 `LICENSE` 为 GPL-3.0 原文）；独立归档，不并入自写 MIT 内容。

文件说明（保留上游相对路径）：

| 文件 | 用途 |
| --- | --- |
| `ExifTool-e3262213/exiftool` | `-listgeo`、`Geolocation` 选项、`-geotag`/`Geotime`/`Geosync` 与 GPS 标签列表 |
| `ExifTool-e3262213/README` | 许可条款说明（第 176 行） |
| `ExifTool-e3262213/LICENSE` | GPL-3.0 许可原文 |

## 2. Dessa Visual DeepFake Detection（深伪分类器与泛化限制）

- 来源项目：`dessa-oss/DeepFake-Detection`
- 来源 URL：https://github.com/dessa-oss/DeepFake-Detection
- 固定 commit：`97a18a13c7f218e6bd8ba4c7e8accc5b5faba76d`（`--depth 1` 克隆默认分支所得 HEAD）
- 取得时间：2026-12-24
- 取得方式：`git clone --depth 1`
- 许可：MIT License（见 `Dessa-DeepFake-Detection-97a18a13/LICENSE`，Copyright (c) 2019 DeepLearning Financial Technologies Inc.）。

文件说明（保留上游相对路径）：

| 文件 | 用途 |
| --- | --- |
| `Dessa-DeepFake-Detection-97a18a13/README.md` | FaceForensics++ 泛化限制、真实世界数据更新需求与数据集结构 |
| `Dessa-DeepFake-Detection-97a18a13/model.py` | `create_model`：ResNet18 预训练主干与二分类替换头 |
| `Dessa-DeepFake-Detection-97a18a13/train.py` | `validate`：验证集预测、准确率与 `base`/`augment` 记录 |
| `Dessa-DeepFake-Detection-97a18a13/LICENSE` | MIT 许可原文 |

校验清单：同目录 `SHA256SUMS.txt`，按 `<SHA256>  <相对路径>` 格式记录每个已复制文件。排除 vendor、二进制、图片与超过 5 MB 的文件。
