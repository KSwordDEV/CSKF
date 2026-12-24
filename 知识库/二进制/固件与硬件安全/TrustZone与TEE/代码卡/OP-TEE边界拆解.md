# OP-TEE 3.22.0 边界拆解与 QEMU virt 构建代码卡

语言/运行时：Bash 5（GNU coreutils、`timeout`）、GNU Make、Expect ｜ 平台与架构：Linux x86_64/aarch64 宿主，目标 QEMU `virt` AArch64（`vexpress-qemu_armv8a`）｜ 依赖与版本：repo、git、python3、gcc、expect；OP-TEE manifest `qemu_v8.xml` tag `3.22.0`（optee_os `3.22.0`、build `3.22.0`、TF-A `v2.6`、QEMU `v7.2.0`、Linux `optee-3.22.0`、Buildroot `2022.11.1`、mbedTLS `2.26.0`）｜ 前提与权限：普通用户对专用工作目录 `<OPTEE_ROOT>` 可写；首次构建需联网下载 repo 仓库与交叉工具链；仅用于隔离 QEMU 实验 ｜ 动作：检出固定版本、构建 QEMU virt + OP-TEE 镜像并通过 `make check` 运行 `xtest`，失败时区分构建、超时与用例失败 ｜ 占位符：`<OPTEE_ROOT>`、`<JOBS>`、`<TIMEOUT_SEC>` ｜ 证据状态：静态摘录

本卡对应 R-DEEP-061，关联 R-HW-11（QEMU 实验）与 R-HW-14（fuzz）。归档原件见 [上游原文/README.md](上游原文/README.md) 与 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)；机制背景见 [TrustZone机制.md](../TrustZone机制.md)。脚本只从官方 manifest 检出固定 tag 并构建 QEMU 靶场，不连接外部测试目标，不执行任何真实设备或生产环境的操作。

### 1. 固定版本检出与输入校验（`optee-qemu-v8.sh` 第 1/3 段：环境、参数与提交固定）

`qemu_v8.xml` 把 `optee_os`、`optee_client`、`optee_test`、`build` 都钉在 `refs/tags/3.22.0`；`qemu_v8.mk` 的 `TARGET_DEPS := arm-tf buildroot linux optee-os qemu`（L117）与 `all: $(TARGET_DEPS)`（L135）决定构建范围，`OPTEE_OS_PLATFORM = vexpress-qemu_armv8a`（L20），TF-A 通过 `PLAT=qemu` + `SPD=opteed` + `BL32=$(OPTEE_OS_HEADER_V2_BIN)` 链接安全负载（L147–238）。这一层边界是“供应链固定”：manifest 分支或 tag 被移动、本地缓存混入其他提交，都会让后续“漏洞复现/边界核对”失去意义。本段脚本只做参数与前置命令检查，并将 `optee_os`、`build` 的 `git rev-parse HEAD` 与固定 commit 比对，不通过即退出。

```bash
#!/usr/bin/env bash
# optee-qemu-v8.sh — 固定 OP-TEE 3.22.0 的 QEMU virt 构建与边界校验脚本
# 输入：环境变量 OPTEE_ROOT=<OPTEE_ROOT>，可选 JOBS、XTEST_TIMEOUT；参数 --setup-only/--check-only
# 输出：<OPTEE_ROOT>/build.log、check.log、out/bin/serial0.log、out/bin/serial1.log
# 退出码：2=参数错误，3=缺少命令，4=版本/提交不符，5=工具链或构建失败，6=产物缺失，7=check 失败，8=结果校验缺失
set -euo pipefail

ROOT="${OPTEE_ROOT:?must set OPTEE_ROOT to <OPTEE_ROOT>}"
JOBS="${JOBS:-$(nproc 2>/dev/null || echo 2)}"
XTEST_TIMEOUT="${XTEST_TIMEOUT:-600}"
MODE="full"
OPTEES_OS_PIN="001ace6655dd6bb9cbe31aa31b4ba69746e1a1d9"
OPTEES_BUILD_PIN="064b4b0584a1ce50e533f3174d3e18d273febf90"
MANIFEST_URL="https://github.com/OP-TEE/manifest.git"

# 统一错误出口：把退出码与原因写到 stderr，便于上层脚本按码归类失败分支。
die() {
  local code="$1"
  shift
  echo "E_OPTEES(${code}): $*" >&2
  exit "$code"
}

usage() {
  cat <<'EOF'
用法: OPTEE_ROOT=<OPTEE_ROOT> JOBS=<JOBS> XTEST_TIMEOUT=<TIMEOUT_SEC> bash optee-qemu-v8.sh [--setup-only|--check-only]
  --setup-only  只检出并校验 3.22.0 提交，不构建、不启动 QEMU
  --check-only  复用已有构建，直接运行 QEMU + xtest（缺失产物时会补建）
EOF
}

# 解析模式参数；拒绝把工作目录设在根目录/当前目录，避免 repo sync 误写宿主目录。
parse_args() {
  local arg
  for arg in "$@"; do
    case "$arg" in
      --setup-only) MODE="setup" ;;
      --check-only) MODE="check" ;;
      -h|--help) usage; exit 0 ;;
      *) die 2 "unknown option: ${arg}" ;;
    esac
  done
  case "$ROOT" in
    ""|"/"|"."|"./") die 2 "OPTEE_ROOT must be a dedicated work directory" ;;
  esac
}

# 逐个检查宿主命令；缺少 repo/expect/gcc 等时在改动文件系统前退出 3。
require_cmd() {
  local cmd
  for cmd in "$@"; do
    command -v "$cmd" >/dev/null 2>&1 || die 3 "missing command: ${cmd}"
  done
}

# 比对指定仓库实际 HEAD 与 manifest 3.22.0 对应提交；不一致时不自动清理，要求人工确认旧缓存。
verify_pins() {
  local repo="$1" want="$2" got
  got="$(git -C "${ROOT}/${repo}" rev-parse HEAD 2>/dev/null || true)"
  if [ "$got" != "$want" ]; then
    die 4 "${repo} commit ${got:-<missing>} != pinned ${want}; inspect ${ROOT}/${repo} and manifest tag 3.22.0"
  fi
}

# 首次运行执行 repo init（固定 manifest 分支 3.22.0），随后同步并校验关键仓库提交。
sync_and_verify() {
  require_cmd repo git python3 make gcc expect
  mkdir -p "$ROOT"
  if [ ! -d "${ROOT}/.repo" ]; then
    ( cd "$ROOT" && repo init -u "$MANIFEST_URL" -m qemu_v8.xml -b 3.22.0 )
  fi
  [ -f "${ROOT}/.repo/manifests/qemu_v8.xml" ] || die 4 "manifest qemu_v8.xml missing under ${ROOT}/.repo/manifests"
  ( cd "$ROOT" && repo sync -j"$JOBS" --no-clone-bundle )
  verify_pins optee_os "$OPTEES_OS_PIN"
  verify_pins build "$OPTEES_BUILD_PIN"
  grep -q 'refs/tags/3.22.0' "${ROOT}/.repo/manifests/qemu_v8.xml" || die 4 "manifest is not pinned to 3.22.0"
}
```

条件：仅在隔离 Linux 宿主或专用虚拟机中设置 `<OPTEE_ROOT>`（例如 `<OPTEE_ROOT>` 指向全新空目录）；首次运行需访问 GitHub；不要在已有源码工作区混用本脚本。
检测/噪声：宿主出现 `repo init/sync`、`git rev-parse` 输出，以及 `<OPTEE_ROOT>/.repo` 目录与各子仓库浅克隆；若 tag 被移动或缓存混入其他提交会停在退出码 4，这属于供应链固定失败，不应通过 `git reset` 静默跳过。

### 2. 共享内存与 CA/TA 边界 + 工具链/镜像构建（`optee-qemu-v8.sh` 第 2/3 段：host 检查、工具链与 out/bin 产物）

OP-TEE 的调用边界从非安全世界 CA 进入内核驱动后，经 SMC 进入 EL3（TF-A `opteed`）再转发到 S-EL1 OP-TEE。`core/arch/arm/kernel/thread_optee_smc.c` 的 `std_smc_entry`（L269–287）按 `a0` 区分 `OPTEE_SMC_CALL_WITH_ARG`、`CALL_WITH_RPC_ARG`、`CALL_WITH_REGD_ARG`；`std_entry_with_parg`（L182–237）先用 `core_pbuf_is(CORE_MEM_NSEC_SHM, ...)` 判断参数块是否在静态非安全共享内存，否则要求页对齐并调用 `mobj_mapped_shm_alloc`（注释 L217–219 明确其检查页是否位于 nonsec DDR）；`get_msg_arg`（L100–134）校验 `optee_msg_arg` 对齐、`num_params <= OPTEE_MSG_MAX_NUM_PARAMS` 及参数块映射范围。`core/tee/entry_std.c` 的 `copy_in_params`（L172–250）拒绝带 `OPTEE_MSG_ATTR_META` 的参数并只接受 NONE/VALUE/TMEM/RMEM/FMEM 白名单类型；`entry_std.c` L483–504 的 `register_shm` 对动态共享内存注册只接受 `TMEM_OUTPUT|NONCONTIG` 组合；`core/kernel/msg_param.c` 的 `msg_param_extract_pages`（L55–108）逐页解析非连续页表并检查页对齐，`msg_param_mobj_from_noncontig`（L110–150）做溢出检查后封装为 `mobj`。TA 侧由 `core/kernel/user_ta.c` 的 `user_ta_enter`（L131–213）用 `vm_map_param` 把参数映射进用户态 TA、`thread_enter_user_mode` 切换后回拷结果并 `vm_clean_param`，TA panic 返回 `TEE_ERROR_TARGET_DEAD`。因此 NS 传入的物理地址/长度/属性一律视为不可信输入，边界核对要同时看“入口 fid、参数属性白名单、非安全内存范围、TA 用户态拷贝”四层。

本段脚本在启动构建前核对宿主资源（磁盘余量、expect、python3）并调用 `make toolchains` 与 `make all`，最后检查 `out/bin` 中 TF-A/OP-TEE/内核/根文件系统产物是否齐全。

```bash
# 第 2/3 段：宿主环境检查、工具链准备、QEMU virt 全量构建与产物检查
# 构建前检查剩余磁盘，避免工具链 + Buildroot 下载到一半失败；阈值按 8 GiB 留有余量。
check_host_ready() {
  local avail_kb
  avail_kb="$(df -Pk "$ROOT" | awk 'NR==2 {print $4}')"
  [ "${avail_kb:-0}" -ge 8388608 ] || die 5 "less than 8 GiB free on ${ROOT}; free space before building"
  python3 --version >/dev/null 2>&1 || die 3 "python3 not runnable"
  "$(command -v expect)" -v >/dev/null 2>&1 || die 3 "expect not runnable"
}

# 下载交叉工具链并构建全部依赖；构建日志统一追加到 build.log，失败时只回显末尾便于定位。
build_and_check_artifacts() {
  local log="${ROOT}/build.log"
  check_host_ready
  if ! make -C "${ROOT}/build" -f qemu_v8.mk -j"$JOBS" toolchains >"$log" 2>&1; then
    tail -n 40 "$log" >&2
    die 5 "toolchains failed; see ${log}"
  fi
  # qemu_v8.mk 默认 DEBUG=1、GICV3=y、SPMC_AT_EL=n，因此 TF-A 走 SPD=opteed；
  # 默认 TF_A_TRUSTED_BOARD_BOOT=n 仅适用于开发实验，不代表生产安全启动配置。
  if ! make -C "${ROOT}/build" -f qemu_v8.mk -j"$JOBS" all >>"$log" 2>&1; then
    tail -n 40 "$log" >&2
    die 5 "build failed; see ${log}"
  fi
  # TF-A 输出 bl1/bl31 与 BL32 切片，Linux 输出 Image，Buildroot 输出 rootfs.cpio.gz；
  # qemu_v8.mk 用符号链接汇总到 <OPTEE_ROOT>/out/bin，缺任一文件都不能认为构建完整。
  local artifact missing=""
  for artifact in bl1.bin bl31.bin bl32.bin bl33.bin Image rootfs.cpio.gz; do
    [ -e "${ROOT}/out/bin/${artifact}" ] || missing="${missing} ${artifact}"
  done
  if [ -n "$missing" ]; then
    die 6 "missing build artifacts under ${ROOT}/out/bin:${missing}"
  fi
  # 记录关键产物类型，供离线复核构建结果是否为 ELF/镜像而非空占位符号链接。
  file "${ROOT}/out/bin/bl1.bin" "${ROOT}/out/bin/bl31.bin" "${ROOT}/out/bin/bl32.bin" 2>/dev/null || true
}

# check-only 模式且已有构建时跳过 toolchains/all，直接进入第 3 段的 expect 校验。
prepare_build() {
  if [ "$MODE" = "setup" ]; then
    echo "setup-only: pinned repositories verified under ${ROOT}"
    exit 0
  fi
  if [ "$MODE" = "check" ] && [ -e "${ROOT}/out/bin/bl1.bin" ] && [ -e "${ROOT}/out/bin/bl32.bin" ]; then
    return 0
  fi
  build_and_check_artifacts
}
```

条件：宿主至少有 8 GiB 可用空间、可运行 `python3`/`expect`/`gcc`；首次 `make toolchains` 需联网下载工具链；构建失败属于环境/源码问题，先看 `<OPTEE_ROOT>/build.log`，不要在共享宿主上并发跑多个 `repo sync`。
检测/噪声：宿主出现 `make`/`gcc`/`aarch64-linux-gnu-*` 子进程、大规模写 `<OPTEE_ROOT>/out`、`out-br` 与下载缓存；`bl1.bin`/`bl31.bin`/`bl32.bin`/`bl33.bin`/`Image`/`rootfs.cpio.gz` 出现在 `out/bin`。Buildroot/工具链下载可能产生耗时波动与重试日志，属正常构建噪声。

### 3. RPC 边界、QEMU 双串口运行与 xtest 失败归因（`optee-qemu-v8.sh` 第 3/3 段：check 与结果校验）

安全世界需要文件系统等资源时通过 RPC 回到非安全世界请求 `tee-supplicant` 协助：`core/tee/tee_fs_rpc.c` 的 `operation_commit`（L47–50）调用 `thread_rpc_cmd(op->id, op->num_params, op->params)`；`operation_open_dfh`（L61–78）用 `thread_rpc_shm_cache_alloc(THREAD_SHM_CACHE_USER_FS, THREAD_SHM_TYPE_APPLICATION, ...)` 申请共享缓存并把文件名作为 `THREAD_PARAM_MEMREF(IN, mobj, ...)` 传给普通世界；`tee_fs_rpc_read_init`/`write_init`（L111–160）复用该模式。RPC 返回路径在 `thread_optee_smc.c` 的 `thread_handle_std_smc`（L53–81）中：`a0 == OPTEE_SMC_CALL_RETURN_FROM_RPC` 时调用 `thread_resume_from_rpc` 恢复线程。核对边界：RPC 共享缓存必须由核心校验/管理，`tee-supplicant` 在非安全世界，不属于 TEE TCB；写数据时还需依赖安全世界存储加密/完整性机制（如 `tee_ree_fs`/`tee_rpmb_fs` 与 key manager），不能把普通世界返回的数据当作可信。构建与验证侧，`qemu_v8.mk` 的 `check`（L479–497）通过 `expect qemu-check.exp` 运行 `xtest`；`qemu-check.exp`（L49–97、L107–140）在 `FAIL`、内核 `rcu_sched detected stalls`、TC `assertion failed`/`Panic`、超时（退出 2）时判定失败，启动参数包含 `-machine virt,secure=on`、`-bios bl1.bin`、`-initrd rootfs.cpio.gz`、`-kernel Image`、`-serial mon:stdio` 与 `-serial file:serial1.log`，因此普通世界输出来自 stdio/`serial0.log`，安全世界（OP-TEE）输出来自 `serial1.log`。

本段脚本以 `timeout` 包裹 `make check`，只根据退出码与结果标记归因，不自动重试或修改构建；`Status: PASS` 缺失即判定结果文件不完整。

```bash
# 第 3/3 段：QEMU + xtest 检查、失败分支归因与结果标记校验
# 从 check.log 提取能归因的失败行，避免把整份 expect 输出刷到终端。
print_failure_context() {
  local log="$1"
  grep -E 'FAIL|Panic|assertion|Timeout|TIMEOUT|Kernel panic' "$log" | tail -n 20 >&2 || true
}

run_qemu_check() {
  local log="${ROOT}/check.log" rc=0
  # check 目标会重新执行 expect qemu-check.exp；外层 timeout 防止 expect 卡死占用宿主。
  # expect 在 <OPTEE_ROOT>/out/bin 下写入 serial0.log（普通世界）与 serial1.log（安全世界）。
  if ! ( cd "$ROOT" && timeout "$((XTEST_TIMEOUT + 180))" \
      make -C "${ROOT}/build" -f qemu_v8.mk check \
      TIMEOUT="${XTEST_TIMEOUT}" DUMP_LOGS_ON_ERROR=1 ) >"$log" 2>&1; then
    rc=$?
  fi
  if [ "$rc" -ne 0 ]; then
    echo "check failed rc=${rc}" >&2
    print_failure_context "$log"
    # qemu-check.exp 约定：1=用例失败/内核错误/TC panic，2=expect 超时；124=外层 timeout 到期。
    case "$rc" in
      1) die 7 "xtest or guest kernel/TC failure; inspect ${ROOT}/check.log and ${ROOT}/out/bin/serial*.log" ;;
      2) die 7 "qemu-check timeout (${XTEST_TIMEOUT}s); raise XTEST_TIMEOUT or lower host load" ;;
      124) die 7 "outer timeout expired; raise XTEST_TIMEOUT or JOBS" ;;
      *) die 7 "make check failed rc=${rc}; inspect ${ROOT}/check.log" ;;
    esac
  fi
  # 成功路径必须同时出现 expect 的 PASS 标记与普通世界串口日志，避免空日志误判。
  grep -q 'Status: PASS' "$log" || die 8 "missing 'Status: PASS' marker in ${log}"
  [ -f "${ROOT}/out/bin/serial0.log" ] || die 8 "missing ${ROOT}/out/bin/serial0.log"
  echo "check ok: see ${log} and ${ROOT}/out/bin/serial0.log / serial1.log"
}

main() {
  parse_args "$@"
  sync_and_verify
  prepare_build
  run_qemu_check
}

main "$@"
```

条件：仅在隔离 QEMU 靶场运行；`<TIMEOUT_SEC>` 必须大于 `xtest` 全套用例耗时（`qemu-check.exp` 默认单用例 900s，可按宿主性能调整）；check 过程占用本地端口/终端仿真，不要在资源紧张的宿主并行执行多套 QEMU。
检测/噪声：`out/bin/serial0.log` 出现普通世界 Linux 启动日志，`serial1.log` 出现 OP-TEE 安全世界启动/异常输出；宿主侧可见 `qemu-system-aarch64`、`expect`、`tee-supplicant` 等进程。xtest 正常运行会产生大量 `+`/`*` 用例进度，属于正常噪声；失败时需区分用例 FAIL、TC panic、内核 panic 与 expect 超时。
校验：把上述三段按顺序合并保存为 `optee-qemu-v8.sh` 后执行 `bash -n optee-qemu-v8.sh`（只做语法检查，不联网、不构建、不启动 QEMU）。

## 预期输出与失败分支

- 成功：脚本依次完成 `repo sync` 与提交比对、`make toolchains`/`all`、`make check`；`check.log` 末尾出现 `Status: PASS (<N> test cases)`，返回码 0；`out/bin/serial0.log`、`serial1.log` 存在。
- 参数/环境失败：未知参数返回 2；缺少 `repo`/`git`/`python3`/`make`/`gcc`/`expect` 返回 3；`<OPTEE_ROOT>` 为空或为根目录返回 2。
- 版本固定失败：manifest 不是 3.22.0，或 `optee_os` HEAD ≠ `001ace6655dd6bb9cbe31aa31b4ba69746e1a1d9`、`build` HEAD ≠ `064b4b0584a1ce50e533f3174d3e18d273febf90`，返回 4；应检查 tag/本地缓存而非跳过校验。
- 构建失败：磁盘不足、`make toolchains` 或 `make all` 非 0 返回 5；成功构建但缺少 `bl1.bin`/`bl31.bin`/`bl32.bin`/`bl33.bin`/`Image`/`rootfs.cpio.gz` 返回 6。
- 验证失败：`qemu-check.exp` 返回 1（xtest FAIL、内核 `rcu_sched detected stalls`、TC assertion/Panic）、2（expect 超时）或外层 `timeout` 124 均映射为退出码 7；返回 0 但 `check.log` 无 `Status: PASS` 或缺少 `serial0.log` 返回 8。`check.log` 与 `serial1.log` 是定位 TC/安全世界 panic 的第一手材料。
- 失败排查顺序：先看 `build.log` 末尾定位构建工具链/依赖，再看 `check.log` 的 expect 摘要，最后分别读 `serial0.log`（Linux/xtest 输出）与 `serial1.log`（OP-TEE 输出）。不要通过删除工作区或改写 manifest 来掩盖版本/构建失败。

## 对应检测观测

- 宿主侧：`repo init/sync` 对 `github.com/OP-TEE/*` 的访问；`<OPTEE_ROOT>/.repo`、`build.log`、`check.log`、`out/bin/serial*.log` 的产生；`make`/`gcc`/`aarch64-linux-gnu-*`/`qemu-system-aarch64`/`expect` 进程链。此脚本只在授权隔离环境运行，这些访问属于预期构建/实验噪声。
- QEMU 普通世界侧：`serial0.log` 中 Linux 启动日志、login 提示、`xtest` 输出与 `FAIL`/`Status` 行；`out/bin/rootfs.cpio.gz`、`Image`、`bl1.bin` 的读取。
- QEMU 安全世界侧：`serial1.log` 中 OP-TEE 启动与日志；出现 `Panic at`、`assertion failed`、`TC:` 错误行时对应 expect 的失败判定。四层边界异常在日志中的落点分别是：入口参数错误（`Bad arg address`/`EBADADDR` 类消息）、共享内存校验失败、TA panic（`tee_user_ta_enter: TA panicked`）、RPC/tee-supplicant 返回错误。
- 检测边界：QEMU 实验没有真实 eFuse/安全启动链，默认 `TF_A_TRUSTED_BOARD_BOOT=n`，不能把 `xtest` 通过当作生产设备的 TrustZone 隔离证明；真实设备检测见 [TrustZone机制.md](../TrustZone机制.md) 第 3 节。

## 清理与回滚

- 本脚本不写系统目录、不装服务、不改宿主全局配置；全部产物位于 `<OPTEE_ROOT>`。
- 结束实验后确认没有残留的 `qemu-system-aarch64`、`expect`、`tee-supplicant` 进程；需要保留日志时先保存 `build.log`、`check.log`、`out/bin/serial*.log`，再删除临时工作目录。
- 删除整个 `<OPTEE_ROOT>` 会移除 repo 元数据、工具链、Buildroot 与构建缓存（可重新生成）；如只想清理 QEMU 串口日志，可执行 `make -C <OPTEE_ROOT>/build -f qemu_v8.mk check-clean`（对应 qemu_v8.mk L521–522）。
- 若在磁盘空间不足或中断后重跑，先检查是否残留 `repo sync`/`make` 进程与半写文件，再决定清理 `<OPTEE_ROOT>/out`、`out-br` 或整目录；不要在未确认来源的既有工作区中执行清理。

## 来源与许可

- 来源：OP-TEE/optee_os，<https://github.com/OP-TEE/optee_os>，tag `3.22.0`，commit `001ace6655dd6bb9cbe31aa31b4ba69746e1a1d9`；许可 BSD-2-Clause（`LICENSE`）；库内原件 [上游原文/OP-TEE/](上游原文/OP-TEE/) 与 [上游原文/README.md](上游原文/README.md)，SHA-256 见 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。选取 `core/arch/arm/kernel/thread_optee_smc.c`、`core/tee/entry_std.c`、`core/kernel/msg_param.c`、`core/tee/tee_fs_rpc.c`、`core/kernel/user_ta.c`。
- 来源：OP-TEE/build，<https://github.com/OP-TEE/build>，tag `3.22.0`，commit `064b4b0584a1ce50e533f3174d3e18d273febf90`；仓库未附独立 `LICENSE`，所选 `qemu_v8.mk`、`qemu-check.exp`、`README.md` 未见 SPDX 头（许可状态待上游明确，按项目 BSD-2-Clause 惯例引用，独立归档不并入 MIT）。OP-TEE/manifest，<https://github.com/OP-TEE/manifest>，tag `3.22.0`，commit `41afa4a4c120e6ed170f63e3cd8f285b3766a586`；选取 `qemu_v8.xml`。
- 取得时间：2026-12-24；证据状态：静态摘录。未在本机克隆/构建/启动 QEMU，未执行 `xtest`；脚本构建与校验行仅给出预期行为与失败分支，实际耗时与输出以授权环境运行为准。
- 适用条件：仅限离线 QEMU 实验与授权安全研究；不针对第三方设备或生产系统。本卡脚本、中文拆解与失败分支整理为本库原创补写（MIT），上游原文按各自许可独立归档。
