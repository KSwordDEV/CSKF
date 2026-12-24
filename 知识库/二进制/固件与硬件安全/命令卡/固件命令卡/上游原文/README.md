# 上游原文：sigrok-cli 0.7.2 与 flashrom CH341A/B 编程器

本目录归档板级总线采集与 CH341A 25xx 编程相关的上游原文，供 [板级总线与电平判读.md](../板级总线与电平判读.md) 静态摘录与参数核对。

## sigrok-cli 0.7.2

- 来源项目：sigrok-cli
- 来源 URL：`https://github.com/sigrokproject/sigrok-cli`（tag `sigrok-cli-0.7.2`）
- 固定提交：`b584f959edb788f1731d5a304badf241ac21bf65`
- 取得时间：2026-12-24（`git clone --depth 1 --branch sigrok-cli-0.7.2`）
- 许可：GPL-3.0-only，全文见 `sigrok-cli-0.7.2/COPYING`
- 适用条件：仅作命令行参数与协议解码机制的静态核对；**独立归档，不并入自写 MIT 内容**。

| 相对路径 | 用途 |
| --- | --- |
| `sigrok-cli-0.7.2/main.c` | 入口与 `-d`/`-C`/`-c`/`-P`/`-A`/`-t` 选项装配 |
| `sigrok-cli-0.7.2/decode.c` | `-P` 协议解码器装载、选项解析与通道映射 |
| `sigrok-cli-0.7.2/doc/sigrok-cli.1` | 手册页：`samplerate` 写法、`-P`/`-A` 语法与注解输出 |
| `sigrok-cli-0.7.2/COPYING` | GPL-3.0 许可全文 |

## flashrom（CH341A/B 编程器）

- 来源项目：flashrom
- 来源 URL：`https://github.com/flashrom/flashrom`
- 固定提交：`a0e66b8843ffd13ef61d26b9e7d406459cb1a906`（默认分支快照）
- 取得时间：2026-12-24（`git clone --depth 1`）
- 许可：`GPL-2.0-or-later`，全文见 `flashrom/COPYING.rst`
- 适用条件：仅作 CH341A 引脚、电压与 USB SPI 命令的静态核对；**独立归档，不并入自写 MIT 内容**。

| 相对路径 | 用途 |
| --- | --- |
| `flashrom/programmers/ch341a_spi.c` | CH341A USB 命令码、包长、端点与 SPI 流传输实现 |
| `flashrom/doc/supported_hw/supported_prog/ch341ab.rst` | CH341A/B 板卡 3.3V/5V 设计缺陷、SPI/I2C 跳线、25xx 引脚对应表 |
| `flashrom/COPYING.rst` | GPL-2.0-or-later 许可全文 |

SHA-256 清单见同目录 [SHA256SUMS.txt](SHA256SUMS.txt)。
