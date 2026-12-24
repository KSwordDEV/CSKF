# 上游原文归档说明：OP-TEE 3.22.0 边界拆解与 QEMU virt 构建

本目录保存 [OP-TEE边界拆解.md](../OP-TEE边界拆解.md) 引用的 OP-TEE 3.22.0 源码、qemu_v8 构建配置与 manifest。源码按原字节复制，取得时间统一为 **2026-12-24**。

- 证据状态：`静态摘录`（源码、Makefile 与 expect 脚本按固定 tag 静态读取；未克隆/构建/启动 QEMU，未运行 xtest）。
- 版权边界：OP-TEE OS 为 BSD-2-Clause；OP-TEE build 与 manifest 仓库未附独立 `LICENSE` 文件且所选文件未见 SPDX 头（按 OP-TEE 项目 BSD-2-Clause 惯例标注，许可状态待上游明确）；以上原文**独立归档，不并入自写 MIT 内容**。

## 来源 URL、固定版本与许可

| 子目录 | 上游项目与 URL | 固定 tag 与提交 commit | 许可与许可文件 | 源文件数 |
| --- | --- | --- | --- | --- |
| `OP-TEE/` | OP-TEE/optee_os，<https://github.com/OP-TEE/optee_os> | tag `3.22.0`，commit `001ace6655dd6bb9cbe31aa31b4ba69746e1a1d9` | BSD-2-Clause；`LICENSE`（文件内另有 SPDX `BSD-2-Clause`） | 5 |
| `OP-TEE-build/` | OP-TEE/build，<https://github.com/OP-TEE/build> | tag `3.22.0`，commit `064b4b0584a1ce50e533f3174d3e18d273febf90` | 仓库未附 `LICENSE`；所选文件未见 SPDX 头（待上游明确）；`README.md` 指向官方文档 | 3 |
| `OP-TEE-manifest/` | OP-TEE/manifest，<https://github.com/OP-TEE/manifest> | tag `3.22.0`，commit `41afa4a4c120e6ed170f63e3cd8f285b3766a586` | 仓库未附 `LICENSE`；XML manifest 文件 | 1 |

manifest `qemu_v8.xml` 中的关键固定项：`optee_os`/`optee_client`/`optee_test`/`build` 均取 `refs/tags/3.22.0`；`linux` 取 `linaro-swg/linux` `refs/tags/optee-3.22.0`；`trusted-firmware-a` 取 `v2.6`；`qemu` 取 `v7.2.0`；`buildroot` 取 `2022.11.1`；`mbedtls` 取 `2.26.0`。

## 各文件说明与对应主文档小节

| 归档相对路径 | 原路径 | 选取内容 | 对应主文档小节 |
| --- | --- | --- | --- |
| `OP-TEE/core/arch/arm/kernel/thread_optee_smc.c` | 同原路径 | SMC 参数校验 `get_msg_arg`（L100–134，`num_params` 上限与输出缓冲区边界）、`std_entry_with_parg`（L182–237，静态共享内存/动态共享页校验）、`std_smc_entry`（L269–287，入口 fid 分发）、`thread_handle_std_smc`（L53–81） | 2.2、2.3 |
| `OP-TEE/core/tee/entry_std.c` | 同原路径 | `copy_in_params`（L172–250，属性白名单与 META 拒绝）、`entry_open_session`（L352–398）、`entry_invoke_command`（L420–454）、`register_shm`/`unregister_shm`（L483–518）、`__tee_entry_std` 命令分发（L538–609） | 2.2、2.4 |
| `OP-TEE/core/kernel/msg_param.c` | 同原路径 | 非连续共享内存解析 `msg_param_extract_pages`（L55–108）与 `msg_param_mobj_from_noncontig`（L110–150，页对齐/溢出检查、`nonsec ddr` 检查注释） | 2.3 |
| `OP-TEE/core/tee/tee_fs_rpc.c` | 同原路径 | `operation_commit`（L47–50 调用 `thread_rpc_cmd`）、`operation_open_dfh`（L52–83 以共享缓存传文件名）、close/read/write 的 RPC 参数构造（L100–160） | 2.4 |
| `OP-TEE/core/kernel/user_ta.c` | 同原路径 | `user_ta_enter`（L131–213：参数映射 `vm_map_param`、进入 user mode、退出后 copy-out 与清理）、open/invoke/close 包装（L215–230） | 2.5 |
| `OP-TEE/LICENSE` | `LICENSE` | BSD-2-Clause 许可全文 | 来源与许可 |
| `OP-TEE-build/qemu_v8.mk` | `qemu_v8.mk` | QEMU virt 构建：`OPTEE_OS_PLATFORM=vexpress-qemu_armv8a`（L20）、TF-A `PLAT=qemu`/`SPD=opteed`/`BL32` 链接（L147–238）、`run`/`run-only` QEMU 参数（L413–463）、`check`/`check-only`（L465–519） | 2.1、2.6 |
| `OP-TEE-build/qemu-check.exp` | `qemu-check.exp` | expect 自动测试：FAIL/panic/timeout 判定（L49–97）、QEMU 启动与登录（L107–140）、`xtest` 执行 | 2.6、3 |
| `OP-TEE-build/README.md` | `README.md` | build.git 定位与官方文档入口 | 2.1 |
| `OP-TEE-manifest/qemu_v8.xml` | `qemu_v8.xml` | qemu_v8 所需仓库与 tag 固定清单 | 2.1、2.6 |

## 排除范围与校验

- 未复制 `.git`、完整仓库、`out/` 构建产物、工具链、根文件系统镜像与任何 TA 二进制；未复制 optee_client/optee_test/linux/buildroot 源码。
- `SHA256SUMS.txt` 记录本目录除自身外全部文件的 SHA-256（含本 `README.md` 与许可文件），格式 `<hash>  <相对路径>`。
- 校验：在本目录执行 `sha256sum -c SHA256SUMS.txt`。
