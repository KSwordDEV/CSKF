# 上游原文说明：GNU Radio DVB-S2 与 CCSDS 接收流图

本目录归档 `代码卡/卫星接收流图与CCSDS配置拆解.md` 引用的 `gr-dvbs2rx` 与 `gr-ccsds` 源文件及配置样本，取得与归档日期均为 **2026-12-24**。所有文件按上游原样保存，未改动字符；校验和见 [SHA256SUMS.txt](SHA256SUMS.txt)。两份上游均为 GPL 系许可，**独立归档，不并入自写 MIT 内容**。

## 来源 1：gr-dvbs2rx（DVB-S2/S2X 收发 GNU Radio OOT 模块）

- 仓库：`https://github.com/igorauad/gr-dvbs2rx.git`
- 固定提交：`130c31576cfeebb1a5842b24ccaf4a561b6a9990`（2024-07-28，`master` 浅克隆，无 tag）
- 取得方式：浅克隆后按原路径复制；排除 vendor、二进制与 >5 MB 文件
- 许可：GNU General Public License v3（GPL-3.0），原文见 [gr-dvbs2rx-130c315/COPYING](gr-dvbs2rx-130c315/COPYING)
- 说明：**独立归档，不并入自写 MIT 内容**；GPLv3 原文保留

| 文件 | 内容 |
| --- | --- |
| [gr-dvbs2rx-130c315/COPYING](gr-dvbs2rx-130c315/COPYING) | GPL-3.0 许可原文 |
| [gr-dvbs2rx-130c315/README.md](gr-dvbs2rx-130c315/README.md) | 项目概述、接收块清单（PL sync、符号同步、LDPC/BCH、BB 处理）与许可声明 |
| [gr-dvbs2rx-130c315/apps/dvbs2-rx](gr-dvbs2rx-130c315/apps/dvbs2-rx) | `dvbs2-rx` 应用：IQ 输入（u8/cf32、file/fd/rtl/uhd 等）、AGC/rotator/symbol_sync/plsync/demapper/LDPC/BCH/BB 处理链路与 CLI 参数 |
| [gr-dvbs2rx-130c315/examples/dvbs2_rx.grc](gr-dvbs2rx-130c315/examples/dvbs2_rx.grc) | GRC 3.10 YAML 流图示例：stdin/stdout IQ→MPEG TS 接收链与参数（`modcod`、`frame_size`、`sps`、`rolloff`、`agc_*`） |
| [gr-dvbs2rx-130c315/grc/dvbs2rx_plsync_cc.block.yml](gr-dvbs2rx-130c315/grc/dvbs2rx_plsync_cc.block.yml) | `dvbs2rx.plsync_cc` 块参数：`gold_code`、`freq_est_period`、`sps`、`acm_vcm`、`multistream`、`pls_filter_lo/hi` |
| [gr-dvbs2rx-130c315/python/dvbs2rx/params.py](gr-dvbs2rx-130c315/python/dvbs2rx/params.py) | 参数校验与 `translate`/`dvbs2_pls`/`pls_filter` 辅助函数，说明 MODCOD 字符串如何映射到块参数 |

## 来源 2：gr-ccsds（CCSDS/ECSS 接收与发送 GNU Radio OOT 模块）

- 仓库：`https://github.com/K4KDR/gr-ccsds.git`（K4KDR 维护的 fork；原上游仓库已不可访问）
- 固定提交：`502822e33cc5eb72200baba06b167bd0bab23ae0`（2024-01-03，`master` 浅克隆，无 tag）
- 取得方式：浅克隆后按原路径复制；排除 vendor、二进制与 >5 MB 文件
- 许可：GNU General Public License v3 或更高版本（GPL-3.0-or-later），见 [gr-ccsds-502822e/CMakeLists.txt](gr-ccsds-502822e/CMakeLists.txt) 与 `include/ccsds/*.h` 文件头（Copyright 2020 Martin Luelf 等）；该 fork 未附独立 `LICENSE`/`COPYING` 文件，按源码许可声明归档
- 说明：**独立归档，不并入自写 MIT 内容**；再分发须遵守 GPL-3.0-or-later

| 文件 | 内容 |
| --- | --- |
| [gr-ccsds-502822e/CMakeLists.txt](gr-ccsds-502822e/CMakeLists.txt) | 构建入口与 GPL-3.0-or-later 许可声明；依赖 libfec/libldpc |
| [gr-ccsds-502822e/README.md](gr-ccsds-502822e/README.md) | 模块说明、构建依赖与 K4KDR fork 说明 |
| [gr-ccsds-502822e/examples/move2_postprocessing/move2_postprocessing.grc](gr-ccsds-502822e/examples/move2_postprocessing/move2_postprocessing.grc) | 完整 CCSDS 接收流图示例：AGC/RRC/时钟恢复/Costas/M-PSK soft detector/ambiguity resolver/frame_sync/randomiser/LDPC/soft_to_hard/BLOB |
| [gr-ccsds-502822e/grc/ccsds_frame_sync.block.yml](gr-ccsds-502822e/grc/ccsds_frame_sync.block.yml) | `ccsds.frame_sync(sync_config, gen_config, additional_frames)` 参数与消息输出 |
| [gr-ccsds-502822e/grc/ccsds_ldpc_decoder.block.yml](gr-ccsds-502822e/grc/ccsds_ldpc_decoder.block.yml) | `ccsds.ldpc_decoder` 参数：校验矩阵文件、系统位/打孔位置、`num_punct`、`drop_invalid`、verbosity |
| [gr-ccsds-502822e/include/ccsds/frame_sync_config.h](gr-ccsds-502822e/include/ccsds/frame_sync_config.h) | `frame_sync_config::make` 的 ASM 十六进制、ASM 位数、payload 位数与头尾复制参数说明 |

## 说明

- `gr-dvbs2rx` 的接收链输出为 MPEG Transport Stream；`gr-ccsds` 面向 CCSDS TM 传输帧/编码块，两者为并列的接收模式而非串接关系，卡片中按 `lab_dvbs2rx_flowgraph.py` 与 `lab_ccsds_flowgraph.py` 分别构建流图。
- 两份上游均需自备 GNU Radio 与编译环境；本库仅静态摘录与注释，不执行接收代码。`gr-ccsds` fork 的源码注释与示例属 GNU Radio 3.8 时代，GNU Radio 3.10/3.11 兼容性未实测。

## 校验

在 `上游原文/` 目录内核对：

```powershell
Get-Content SHA256SUMS.txt | ForEach-Object {
  $hash, $path = $_ -split '  ', 2
  (Get-FileHash -Algorithm SHA256 -Path $path).Hash.ToLower() -eq $hash
}
```

全部返回 `True` 表示归档文件与清单一致；`SHA256SUMS.txt` 自身未列入清单。
