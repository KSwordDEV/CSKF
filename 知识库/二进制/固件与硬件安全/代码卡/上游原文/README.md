# 上游原文说明：嵌入式协议 fuzz 扩展

本目录归档「仿真与模糊测试边界」专题引用的 boofuzz 与 FirmAE 上游源码，取得与归档日期均为 **2026-12-24**。所有文件按上游原样保存，未改动字符；校验和见 [SHA256SUMS.txt](SHA256SUMS.txt)。

## 来源 1：boofuzz

- 仓库：<https://github.com/jtpereyda/boofuzz>
- 固定标签：`v0.3.0`，标签对象 `a23b3ddb4cac70476d6b1cbcb3eacf5fe673b8b9`（`git clone --depth 1 --branch v0.3.0`）
- 取得方式：GitHub 浅克隆后按原路径复制；排除 vendor、二进制与 >5 MB 文件
- 许可：GNU General Public License v2（GPL-2.0-only），原文见 [boofuzz-v0.3.0/LICENSE.txt](boofuzz-v0.3.0/LICENSE.txt)
- 说明：**独立归档，不并入自写 MIT 内容**；引用须保留 GPL 许可与版权声明。
- 版本核对：需求提到 boofuzz 0.3.2；经核对上游 GitHub 标签与 PyPI 版本列表，上游从 `0.3.0` 直接跳到 `0.4.0`，不存在 `0.3.2` 发行版，故归档相邻的 `v0.3.0` 源码，实际项目请按部署版本核对 API。

| 文件 | 内容 |
| --- | --- |
| [boofuzz-v0.3.0/boofuzz/connections/serial_connection_low_level.py](boofuzz-v0.3.0/boofuzz/connections/serial_connection_low_level.py) | `SerialConnectionLowLevel` 串口收发封装，`open`/`recv`/`send` 与 pySerial 超时设置 |
| [boofuzz-v0.3.0/boofuzz/connections/serial_connection.py](boofuzz-v0.3.0/boofuzz/connections/serial_connection.py) | `SerialConnection` 的 `timeout`、`message_separator_time` 与 `content_checker` 分帧说明 |
| [boofuzz-v0.3.0/boofuzz/connections/base_socket_connection.py](boofuzz-v0.3.0/boofuzz/connections/base_socket_connection.py) | `BaseSocketConnection` 的 `SO_SNDTIMEO`/`SO_RCVTIMEO` 超时设置与跨平台换算 |
| [boofuzz-v0.3.0/boofuzz/sessions.py](boofuzz-v0.3.0/boofuzz/sessions.py) | `Session` 的 `index_end`、`crash_threshold_*`、`restart_threshold` 与 `_check_crash` 监视器崩溃判据 |
| [boofuzz-v0.3.0/boofuzz/monitors/callback_monitor.py](boofuzz-v0.3.0/boofuzz/monitors/callback_monitor.py) | `CallbackMonitor.post_send` 把连接重置/中止归类为失败，是 `Session._check_crash` 的判据来源 |
| [boofuzz-v0.3.0/process_monitor_unix.py](boofuzz-v0.3.0/process_monitor_unix.py) | Unix 进程监视器，`--crash-bin`、`--coredump-dir` 与基于 core dump/信号的崩溃信息限制说明 |
| [boofuzz-v0.3.0/LICENSE.txt](boofuzz-v0.3.0/LICENSE.txt) | GPL-2.0 许可原文 |

## 来源 2：FirmAE

- 仓库：<https://github.com/pr0v3rbs/FirmAE>
- 固定提交：`653565b5d14e6d69a1dd242aa88ecfb4b090a74a`（`master`，`git clone --depth 1`）
- 取得方式：GitHub 浅克隆后按原路径复制；排除下载镜像、二进制与 >5 MB 文件
- 许可：MIT License，原文见 [FirmAE-master/LICENSE.txt](FirmAE-master/LICENSE.txt)

| 文件 | 内容 |
| --- | --- |
| [FirmAE-master/run.sh](FirmAE-master/run.sh) | 仿真主流程：架构识别、`makeImage.sh`/`makeNetwork.py` 调用与 qemu 进程终止清理 |
| [FirmAE-master/scripts/makeImage.sh](FirmAE-master/scripts/makeImage.sh) | 从固件根文件系统 tarball 构造 QEMU 原始镜像、分区与挂载、chroot 初始化及卸载流程 |
| [FirmAE-master/debug.py](FirmAE-master/debug.py) | 调试模式辅助脚本 |
| [FirmAE-master/LICENSE.txt](FirmAE-master/LICENSE.txt) | MIT 许可原文 |

## 来源 3：AFLNet

- 仓库：<https://github.com/aflnet/aflnet>
- 固定提交：`96032f86d0005dfeeb41ea7b31103f1d1ff8f168`（`git clone --depth 1`，仓库无 tag）
- 取得方式：GitHub 浅克隆后按原路径复制；排除 vendor、二进制与 >5 MB 文件
- 许可：Apache License 2.0，原文见 [AFLNet/LICENSE](AFLNet/LICENSE)
- 版本核对：AFLNet 内置 `extract_response_codes_mqtt`（`aflnet.c:2165`）与 `-P MQTT`/`-P HTTP` 分支（`afl-fuzz.c:9052`、`9076`），未内置 CoAP/ONVIF 专用响应码提取器；`README.md` 与 `tutorials/` 图片/补丁未复制（含未收录的相邻页面链接）

| 文件 | 内容 |
| --- | --- |
| [AFLNet/LICENSE](AFLNet/LICENSE) | Apache-2.0 许可原文 |
| [AFLNet/aflnet.h](AFLNet/aflnet.h) | `region_t`、`message_t`、`state_info_t` 与 `extract_response_codes_*` 声明 |
| [AFLNet/aflnet.c](AFLNet/aflnet.c) | `extract_response_codes_mqtt()`（2165 行起）按报文首字节映射响应状态 |
| [AFLNet/afl-fuzz.c](AFLNet/afl-fuzz.c) | `-P` 协议选择分支与状态反馈调度参数 |

## 来源 4：FirmAFL

- 仓库：<https://github.com/zyw-200/FirmAFL>
- 固定提交：`19273af5306b89ca577a20b60b05100c297ed71f`（`git clone --depth 1`，仓库无 tag）
- 取得方式：GitHub 浅克隆后按原路径复制；排除预编译 `afl-fuzz` 二进制、镜像、vuln_samples 与 >5 MB 文件
- 许可：GNU General Public License v3，原文见 [FirmAFL/LICENSE](FirmAFL/LICENSE)；**独立归档，不并入自写 MIT 内容**

| 文件 | 内容 |
| --- | --- |
| [FirmAFL/LICENSE](FirmAFL/LICENSE) | GPL-3.0 许可原文 |
| [FirmAFL/README.md](FirmAFL/README.md) | augmented process emulation 原理、user_mode/system_mode 编译与 Firmadyne 衔接 |
| [FirmAFL/FirmAFL_setup.py](FirmAFL/FirmAFL_setup.py) | 拷贝系统态/用户态 QEMU、镜像、内核与配置到 `image_<firm_id>/` 的组装脚本 |
| [FirmAFL/FirmAFL_config/start.py](FirmAFL/FirmAFL_config/start.py) | 启动 `run.sh`、等待 80 秒后执行 `test.py` 与 `user.sh` 的时序 |
| [FirmAFL/FirmAFL_config/user.sh](FirmAFL/FirmAFL_config/user.sh) | 用户态模糊测试入口脚本 |
| [FirmAFL/docs/QuickStartGuide.txt](FirmAFL/docs/QuickStartGuide.txt) | AFL 快速开始说明（原样保存） |

## 来源 5：Unicorn Engine v2.1.4（供 `../Unicorn固件片段模拟.md` 引用）

- 仓库：<https://github.com/unicorn-engine/unicorn>
- 固定标签/提交：`v2.1.4` / `8028ec436f2d9376525352dd38ed9ed6b9f6be10`（`git clone --branch v2.1.4 --depth 1`）
- 取得方式：GitHub 浅克隆后通过 `git show <commit>:<path>` 按原路径原字节复制；排除预编译库、`.git`、QEMU 子模块对象与 >5 MB 文件
- 许可：GNU General Public License v2（GPL-2.0），原文见 [unicorn/COPYING](unicorn/COPYING)；**独立归档，不并入自写 MIT 内容**
- 文件说明：本目录 boofuzz `v0.3.0` 已有归档见来源 1（[boofuzz-v0.3.0/boofuzz/sessions.py](boofuzz-v0.3.0/boofuzz/sessions.py) 等），代码卡同时引用该本地归档，不重复复制 boofuzz。

| 文件 | 内容 |
| --- | --- |
| [unicorn/COPYING](unicorn/COPYING) | GPL-2.0 许可原文 |
| [unicorn/include/unicorn/unicorn.h](unicorn/include/unicorn/unicorn.h) | `UcError` 错误码、`UC_ARCH_*`/`UC_MODE_*` 模式位（含 `UC_MODE_THUMB`、`UC_MODE_MCLASS`）、`UC_HOOK_*` 钩子类型与 `uc_emu_start(begin, until, timeout, count)` 参数语义 |
| [unicorn/include/unicorn/arm.h](unicorn/include/unicorn/arm.h) | `UC_ARM_REG_*` 寄存器编号（`UC_ARM_REG_SP`、`UC_ARM_REG_LR`、`UC_ARM_REG_PC`、`UC_ARM_REG_R0` 等） |
| [unicorn/bindings/python/unicorn/unicorn_py3/unicorn.py](unicorn/bindings/python/unicorn/unicorn_py3/unicorn.py) | Python 绑定 `Uc` 类实现：`mem_map`、`mem_write`、`hook_add`、`reg_write`/`reg_read`、`emu_start` 对底层 `uc_*` C API 的参数校验与 `UcError` 抛出 |
| [unicorn/bindings/python/tests/test_arm.py](unicorn/bindings/python/tests/test_arm.py) | 官方 Python ARM 单测样例：`Uc(UC_ARCH_ARM, UC_MODE_THUMB)` 初始化、Thumb 机器码 `mem_write` 到映射内存、`emu_start` 起始地址与寄存器断言写法 |

## 来源 6：QEMU 官方 MPS2/MPS3 机器文档（网页抓取）

- 原始 URL：<https://www.qemu.org/docs/master/system/arm/mps2.html>
- 抓取方式与时间：`Invoke-WebRequest` 于 **2026-12-24** 抓取 HTML 原样保存为 [qemu-docs/mps2.html](qemu-docs/mps2.html)
- 对应版本：页面页脚标注 `QEMU version 11.2.50`（`master` 开发文档快照），QEMU 文档页脚声明 `QEMU and this manual are released under the GNU General Public License, version 2`（GPL-2.0）；**独立归档，不并入自写 MIT 内容**
- 文件说明：说明 `mps2-an385` 为 Cortex-M3 板模型、外设建模限制（如 UART 多核访问、部分设备寄存器仅部分实现）与机器特定参数；用于代码卡中解释「QEMU 整板模型 vs Unicorn 纯 CPU + 自写 MMIO Hook」边界，不涉及外部未采集相邻页面链接。

## 校验

在 `上游原文/` 目录内核对：

```powershell
Get-Content SHA256SUMS.txt | ForEach-Object {
  $hash, $path = $_ -split '  ', 2
  (Get-FileHash -Algorithm SHA256 -Path $path).Hash.ToLower() -eq $hash
}
```

全部返回 `True` 表示归档文件与清单一致；`SHA256SUMS.txt` 自身未列入清单。
