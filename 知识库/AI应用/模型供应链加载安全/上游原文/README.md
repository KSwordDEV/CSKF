# 上游原文：模型供应链加载安全

- 来源项目：PyTorch（`pytorch/pytorch`）
- 来源 URL：https://github.com/pytorch/pytorch
- 固定版本：tag `v2.6.0`，commit `1eba9b3aa3c43f86f4a2c807ac8e12c4a7767340`
- 取得时间：2026-12-24
- 取得方式：`git clone --branch v2.6.0 --depth 1`
- 许可：BSD-3-Clause 类（多权利人版权与再分发条款，见 `PyTorch-v2.6.0/LICENSE`）；独立归档，不并入自写 MIT 内容。
- 校验清单：同目录 `SHA256SUMS.txt`，按 `<SHA256>  <相对路径>` 格式记录每个已复制文件。

文件说明（保留上游相对路径）：

| 文件 | 用途 |
| --- | --- |
| `PyTorch-v2.6.0/LICENSE` | 上游多权利人 BSD 类许可原文 |
| `PyTorch-v2.6.0/torch/serialization.py` | `torch.load`、`save`、`UNSAFE_MESSAGE`、`_default_to_weights_only`、安全白名单接口与环境变量覆盖 |
| `PyTorch-v2.6.0/torch/_weights_only_unpickler.py` | `_blocklisted_modules`、`Unpickler.load` 的 `GLOBAL` 校验、`get_globals_in_pkl` 与 `_safe_globals` |

排除范围：未复制 vendor、二进制、测试数据集与超过 5 MB 的文件；仅保留主文档逐点引用的源文件与许可。
