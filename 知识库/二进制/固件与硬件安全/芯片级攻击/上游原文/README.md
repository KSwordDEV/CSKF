# 上游原文：flashrom 与 sigrok-cli（chip-off 与板级总线抓取）

本目录归档 [chip-off与PCB逆向.md](../chip-off与PCB逆向.md) 中涉及的离线编程与板载总线抓取上游原文，物理拆焊与显微检查部分为公开来源报告归纳，不来自本目录源码。

## flashrom

- 来源项目：flashrom
- 来源 URL：`https://github.com/flashrom/flashrom`
- 固定提交：`a0e66b8843ffd13ef61d26b9e7d406459cb1a906`（默认分支快照）
- 取得时间：2026-12-24（`git clone --depth 1`）
- 许可：`GPL-2.0-or-later`，全文见 `flashrom/COPYING.rst`
- 适用条件：静态核对离线编程器总线抽象与 CH341A 接线风险；**独立归档，不并入自写 MIT 内容**。

| 相对路径 | 用途 |
| --- | --- |
| `flashrom/flashrom.c` | 总线类型与芯片操作映射（`BUS_SPI`、片选/延时/擦除命令分派） |
| `flashrom/programmers/ch341a_spi.c` | CH341A USB-SPI 命令与分包传输实现 |
| `flashrom/doc/supported_hw/supported_prog/ch341ab.rst` | CH341A/B 电平风险、跳线与 25xx 引脚表 |
| `flashrom/COPYING.rst` | 许可全文 |

## sigrok-cli 0.7.2

- 来源项目：sigrok-cli
- 来源 URL：`https://github.com/sigrokproject/sigrok-cli`（tag `sigrok-cli-0.7.2`）
- 固定提交：`b584f959edb788f1731d5a304badf241ac21bf65`
- 取得时间：2026-12-24（`git clone --depth 1 --branch sigrok-cli-0.7.2`）
- 许可：GPL-3.0-only，全文见 `sigrok-cli-0.7.2/COPYING`
- 适用条件：静态核对板载总线采样文件与采集会话参数；**独立归档，不并入自写 MIT 内容**。

| 相对路径 | 用途 |
| --- | --- |
| `sigrok-cli-0.7.2/session.c` | 采集会话、采样率与触发设置 |
| `sigrok-cli-0.7.2/doc/sigrok-cli.1` | `-c samplerate=`、输入/输出格式与协议解码器说明 |
| `sigrok-cli-0.7.2/COPYING` | 许可全文 |

## ChipWhisperer 5.7.0（故障注入与靶标固件）

- 来源项目：ChipWhisperer（NewAE Technology）
- 来源 URL：`https://github.com/newaetech/chipwhisperer`（tag `5.7.0`）
- 固定提交：`d38eae52080fab801624e905046a5ee042da560f`
- 取得时间：2026-12-24（`git clone --depth 1 --branch 5.7.0`）
- 许可：仓库默认 `LICENSE.txt` 为 Apache-2.0；已复制的 `ChipWhispererGlitch.py` 与 `simpleserial-glitch.c` 文件头声明 `GPL-3.0-or-later`。以各文件头为准，保留 `LICENSE.txt`；**独立归档，不并入自写 MIT 内容**。
- 适用条件：静态核对时钟/电压毛刺参数、结果分组和靶标成功判据；未连接 CW-Husky 或任何真实靶板。

| 相对路径 | 用途 |
| --- | --- |
| `ChipWhisperer/software/chipwhisperer/capture/scopes/cwhardware/ChipWhispererGlitch.py` | `GlitchSettings`：输出模式、触发源、`width`/`offset`/`repeat`/`ext_offset` 与 Husky 相位步数 |
| `ChipWhisperer/software/chipwhisperer/capture/scopes/cwhardware/ChipWhispererHuskyClock.py` | Husky CDCI6214 PLL 时钟源控制，毛刺时钟基准 |
| `ChipWhisperer/software/chipwhisperer/common/results/glitch.py` | `GlitchResults`：`success`/`reset`/`normal` 分组优先级与参数扫描统计 |
| `ChipWhisperer/firmware/mcu/simpleserial-glitch/simpleserial-glitch.c` | 隔离靶标固件：`glitch_loop`、`glitch_comparison`、`password`、`infinite_loop` 成功判据 |
| `ChipWhisperer/LICENSE.txt` | 仓库默认许可文本 |

SHA-256 清单见同目录 [SHA256SUMS.txt](SHA256SUMS.txt)。
