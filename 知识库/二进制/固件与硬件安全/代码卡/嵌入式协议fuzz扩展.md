# 嵌入式串口与 TCP 协议模糊测试扩展（R-DEEP-004）

语言/运行时：Python 3.9+（boofuzz 0.3.x API）、Bash 4+（qemu-img） ｜ 平台与架构：Linux x86-64 隔离靶场 ｜ 依赖与版本：boofuzz v0.3.0、pyserial、QEMU utils（`qemu-img`） ｜ 前提与权限：仅对自有或明确授权的虚拟镜像与隔离串口/TCP 服务操作；已建立只读基镜像与 qcow2 覆盖层 ｜ 动作：按帧模型对串口或 TCP 通道发送限次变异帧，以连接异常与进程监视器摘要作为崩溃判据，并用快照回滚恢复虚拟镜像 ｜ 占位符：`<BASE_QCOW2>`、`<OVERLAY_QCOW2>`、`<SERIAL_PORT>`、`<TARGET_HOST>`、`<TARGET_PORT>`、`<BAUD_RATE>`、`<MAX_CASES>`、`<WORK_DIR>`、`<SNAPSHOT_TAG>` ｜ 证据状态：静态摘录

## 1. 范围与边界

本卡扩展 [嵌入式 TCP 协议模糊测试](嵌入式fuzz.md)（R-HW-14），面向「FirmAE/Firmadyne 仿真镜像 + boofuzz 串口/TCP 双通道 + 崩溃判据 + 快照回滚」这一完整证据形态，衔接 B-HW-07 的终端与网络侧检测观测。

- 覆盖：授权虚拟镜像的只读基镜像/覆盖层组织；boofuzz 串口与 TCP 连接超时；`Session` 限次与崩溃阈值；`process_monitor_unix.py` 崩溃摘要的能力边界；qemu-img 快照回滚。
- 不在范围：真实硬件设备、真实固件下载与第三方设备探测；不提供越权访问、持久化植入或绕过认证的载荷。
- 隔离要求：虚拟镜像只接内部仅主机/隔离 VLAN，禁用桥接到生产网段；串口通过本地 pseudo-terminal 或独立 USB 串口接入，不复用主机控制台；所有示例地址只用 `127.0.0.1`、`192.168.<LAN>.0/24`、文档网段 `192.0.2.0/24`。
- 上游原文：[上游原文/README.md](上游原文/README.md)、[SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。

## 2. 机制与材料拆解

### 2.1 FirmAE 仿真镜像与快照边界

FirmAE [run.sh](上游原文/FirmAE-master/run.sh) 第 175–197 行在架构识别后依次调用 `scripts/tar2db.py`、`scripts/makeImage.sh` 与 `scripts/makeNetwork.py`；第 255、283 行通过 `kill $(ps aux | grep ...)` 收尾 qemu 进程。[scripts/makeImage.sh](上游原文/FirmAE-master/scripts/makeImage.sh) 第 40–60 行从固件根文件系统 tarball 构造 1G raw 镜像、分区、挂载、chroot 初始化后卸载，第 86–93 行创建 `firmadyne/ttyS1` 与初始化脚本；据此可得「基镜像 + 每次运行独立覆盖层」的隔离形态：

> `qemu-img create -f raw "${IMAGE}" 1G` … `tar -xf "${WORK_DIR}/$IID.tar.gz" -C "${IMAGE_DIR}"` … `mknod -m 666 "${IMAGE_DIR}/firmadyne/ttyS1" c 4 65`

FirmAE 自身构造的是 raw 镜像而非 qcow2 覆盖层，因此本卡把其生成的基镜像转成只读 `<BASE_QCOW2>`，每次 fuzz 前用 `qemu-img create -b <BASE_QCOW2> -f qcow2 <OVERLAY_QCOW2>` 创建临时覆盖层，崩溃或用例结束后丢弃覆盖层即完成回滚，不改写基镜像。

### 2.2 串口/TCP 连接超时与崩溃判据

[serial_connection_low_level.py](上游原文/boofuzz-v0.3.0/boofuzz/connections/serial_connection_low_level.py) 第 39–57 行 `SerialConnectionLowLevel.open/recv/send` 使用 `serial.Serial(port=self.port, baudrate=self.baudrate)` 并在 `recv` 前设置 `self._device.timeout = self.timeout`；[base_socket_connection.py](上游原文/boofuzz-v0.3.0/boofuzz/connections/base_socket_connection.py) 第 15–26 行 `_seconds_to_sockopt_format` 把浮点秒数换算为 Linux `struct.pack("ll", ...)` 或 Windows 整毫秒，第 48–49 行设为 `SO_SNDTIMEO`/`SO_RCVTIMEO`。串口没有天然报文边界，[serial_connection.py](上游原文/boofuzz-v0.3.0/boofuzz/connections/serial_connection.py) 文档指出须用 `timeout`、`message_separator_time`（默认 0.300 s）或 `content_checker` 之一，否则 `recv()` 可能永久阻塞。

[sessions.py](上游原文/boofuzz-v0.3.0/boofuzz/sessions.py) 第 416–435 行 `Session.__init__` 提供 `index_end`、`crash_threshold_request=12`、`crash_threshold_element=3`、`restart_threshold=None`；第 942–974 行 `_check_crash` 遍历 `target.monitors`：

> `if not monitor.post_send(target=target, fuzz_data_logger=self._fuzz_data_logger, session=self): has_crashed = True` … `"{0} detected crash on test case #{1}: {2}"`

[callback_monitor.py](上游原文/boofuzz-v0.3.0/boofuzz/monitors/callback_monitor.py) 第 42–56 行 `CallbackMonitor.post_send` 把 `BoofuzzTargetConnectionReset`/`BoofuzzTargetConnectionFailedError` 记为 `log_fail`，把 `BoofuzzTargetConnectionAborted` 记为 `log_info`；因此无进程监视器时，TCP 连接重置会触发崩溃判据，但仅凭连接中断不能区分服务崩溃、看门狗复位与主动保护性断连。需要进程级证据时应配合 [process_monitor_unix.py](上游原文/boofuzz-v0.3.0/process_monitor_unix.py) 第 10–36 行的说明：其崩溃摘要依赖 core dump 与致死信号，且「Cannot attach to an already running process」，所以必须由监视器启动目标进程。

### 2.3 版本核对与 API 差异

需求提到的 boofuzz 0.3.2 在上游 GitHub 标签与 PyPI 发布列表中均不存在（0.3.0 后直接为 0.4.0），本卡归档相邻的 `v0.3.0`。与既有 0.4.2 卡的关键差异：[sessions.py](上游原文/boofuzz-v0.3.0/boofuzz/sessions.py) 第 694 行为 `def fuzz(self):`，不接受 `max_depth` 参数；限次只能在 `Session(index_end=...)` 中设置，不能传给 `fuzz()`。更换版本时须按部署版本重新核对。

## 3. 代码卡：串口/TCP 双通道受限 fuzz 与快照回滚

### 3.1 `lab_fuzz.py 第 1/2 段：参数校验、帧模型与连接选择`

解析参数、在导入 boofuzz 前拦截无效配置，并按 `--channel` 选择串口或 TCP 连接；`define_protocol` 定义固定同步字与单字段变异的紧凑帧。

```python
# lab_fuzz.py 第 1/2 段：参数校验、帧模型与连接选择
"""授权隔离镜像的串口/TCP 受限协议 fuzz 脚本（boofuzz 0.3.x）。

输入：通道类型、目标串口或 TCP 地址、最大用例数与工作目录。
输出：<WORK_DIR>/boofuzz-results/ 下的结果库与 stdout 状态行。
失败：参数错误 exit 1，依赖缺失 exit 3，运行/连接错误 exit 2。
"""
import argparse
import os
import sys

DEFAULT_BAUD = "9600"
DEFAULT_TIMEOUT = "1.0"


def build_parser():
    """构造命令行参数；目标地址不设默认值，必须由调用方显式给出。"""
    p = argparse.ArgumentParser(description="Isolated serial/TCP fuzz (boofuzz 0.3.x)")
    p.add_argument("--channel", choices=("tcp", "serial"), required=True,
                   help="Transport: tcp or serial")
    p.add_argument("--serial-port", default=os.environ.get("CSKF_SERIAL_PORT", ""),
                   help="Serial device path, e.g. <SERIAL_PORT>")
    p.add_argument("--baud-rate", type=int, default=int(os.environ.get("CSKF_BAUD", DEFAULT_BAUD)),
                   help="Serial baud rate (default 9600)")
    p.add_argument("--target-host", default=os.environ.get("CSKF_TARGET_HOST", ""),
                   help="Authorized target host or loopback address")
    p.add_argument("--target-port", type=int, default=os.environ.get("CSKF_TARGET_PORT"),
                   help="Authorized target TCP port 1..65535")
    p.add_argument("--max-cases", type=int, default=int(os.environ.get("CSKF_MAX_CASES", "20")),
                   help="Hard cap on generated test cases (index_end)")
    p.add_argument("--timeout", type=float, default=float(os.environ.get("CSKF_TIMEOUT", DEFAULT_TIMEOUT)),
                   help="Per-send/recv timeout in seconds")
    p.add_argument("--work-dir", default=os.environ.get("CSKF_WORK_DIR", "./fuzz-work"),
                   help="Writable directory for boofuzz results")
    p.add_argument("--dry-run", action="store_true",
                   help="Validate imports and protocol model without connecting")
    return p


def validate_args(args):
    """在进入网络或串口阶段前校验必填项与安全上限。"""
    # 按通道分别校验目标参数，避免串口模式误填 TCP 参数或反之。
    if args.channel == "tcp" and (not args.target_host or args.target_port is None
                                  or not (1 <= args.target_port <= 65535)):
        print("E_ARG: tcp channel needs --target-host and --target-port 1..65535", file=sys.stderr)
        return False
    if args.channel == "serial" and (not args.serial_port or args.baud_rate <= 0):
        print("E_ARG: serial channel needs --serial-port and positive --baud-rate", file=sys.stderr)
        return False
    # index_end、超时与用例上限是防止组合爆炸和资源耗尽的关键边界。
    if args.max_cases < 1 or args.timeout <= 0 or args.timeout > 30:
        print("E_ARG: --max-cases >=1 and 0 < --timeout <= 30 required", file=sys.stderr)
        return False
    try:
        os.makedirs(args.work_dir, exist_ok=True)
    except OSError as exc:
        print(f"E_PERM: cannot create work dir: {exc}", file=sys.stderr)
        return False
    return True


def define_protocol():
    """定义一条同步字+命令+大端长度+载荷+结束符的紧凑请求。"""
    from boofuzz import s_initialize, s_static, s_byte, s_word, s_string, s_delim
    # 同步字固定不参与变异，其余字段单字段变异便于定位崩溃字段。
    s_initialize("probe")
    s_static(b"\xaa\x55", name="sync")
    s_byte(0x01, name="command")
    s_word(0x0004, endian=">", name="length")
    s_string("AAAA", max_len=16, name="payload")
    s_delim(b"\r\n", name="trailer")
```
条件：仅在自有或明确授权的隔离虚拟镜像与本地串口/TCP 服务使用；`--dry-run` 不发起任何连接；boofuzz v0.3.0 需提供 `s_initialize`、`s_static`、`s_byte`、`s_word`、`s_string`、`s_delim`。
检测/噪声：参数校验与模型定义阶段仅在本机导入 Python 包并创建 `<WORK_DIR>`；正式运行前模仿 FirmAE 的 qemu 覆盖层快照，避免污染基镜像。

### 3.2 `lab_fuzz.py 第 2/2 段：受限会话与崩溃判据`

按通道创建 `SerialConnection` 或 `TCPSocketConnection`，把上限交给 `Session(index_end=...)`；v0.3.0 的 `fuzz()` 不接收 `max_depth`，连接重置由 `CallbackMonitor.post_send` 归类为失败并在 `_check_crash` 中形成崩溃摘要。

```python
# lab_fuzz.py 第 2/2 段：受限会话与崩溃判据
def make_connection(args):
    """Return a boofuzz 0.3.x connection bound only to the authorized target."""
    from boofuzz import SerialConnection, TCPSocketConnection
    if args.channel == "serial":
        # message_separator_time 为串口提供静默分帧边界，防止 recv 永久阻塞。
        return SerialConnection(port=args.serial_port, baudrate=args.baud_rate,
                                timeout=args.timeout, message_separator_time=0.300)
    # TCP 连接只指向调用方给定的主机端口，附带发收超时。
    return TCPSocketConnection(host=args.target_host, port=args.target_port,
                               send_timeout=args.timeout, recv_timeout=args.timeout)


def run_fuzz(args):
    """Run a bounded boofuzz session; crash synopsis comes from monitors."""
    from boofuzz import Session, Target, s_get
    conn = make_connection(args)
    # crash_threshold_request/element 沿用上游默认 12/3；restart_threshold=2
    # 限制连接丢失后的重试次数，避免目标无响应时无限循环。
    session = Session(target=Target(connection=conn),
                      index_end=args.max_cases,
                      sleep_time=0.01,
                      restart_threshold=2,
                      restart_sleep_time=1,
                      web_port=None,
                      keep_web_open=False)
    # 只连接 probe 请求；v0.3.0 的 fuzz() 无 max_depth 参数。
    session.connect(s_get("probe"))
    session.fuzz()
    # monitor_results 以用例索引为键记录失败摘要，供证据归档核对。
    failures = len(session.monitor_results)
    print(f"fuzz finished: cases<={args.max_cases}, crash_synopses={failures}")
    return 0


def main():
    """Parse, validate, optionally dry-run, then execute the bounded campaign."""
    args = build_parser().parse_args()
    if not validate_args(args):
        return 1
    try:
        define_protocol()
    except ImportError as exc:
        print(f"E_VERIFY: boofuzz not installed: {exc}", file=sys.stderr)
        return 3
    if args.dry_run:
        print("protocol model ok: sync,command,length,payload,trailer")
        return 0
    os.chdir(args.work_dir)
    try:
        return run_fuzz(args)
    except Exception as exc:
        print(f"E_NET: fuzz run stopped: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
```
条件：目标必须已通过 `<BASE_QCOW2>` 启动且网络隔离；`--max-cases` 与外部 `timeout` 双重限次；进程级崩溃证据需另启 `process_monitor_unix.py` 并由其启动目标进程。
检测/噪声：会出现到目标端口的高频短连接或串口写读、异常长度与载荷帧、`boofuzz-results/run-*.db` 写盘；连接重置日志本身不等于代码执行或已确认漏洞。

### 3.3 `snapshot_rollback.sh 第 1/1 段：qcow2 覆盖层快照与回滚`

以只读基镜像创建临时覆盖层，记录快照标签并在退出或崩溃时丢弃覆盖层；仅操作调用方指定的虚拟镜像文件路径，不触碰宿主机存储池之外的内容。

```bash
# snapshot_rollback.sh 第 1/1 段：qcow2 覆盖层快照与回滚
#!/usr/bin/env bash
# 用途：为授权虚拟镜像建立一次性 qcow2 覆盖层，并在回滚时丢弃写入。
# 输入：<BASE_QCOW2>（只读基镜像）、<OVERLAY_QCOW2>（临时覆盖层）、<SNAPSHOT_TAG>。
# 输出：覆盖层路径与快照标签；exit 0 成功，exit 1 参数/命令错误。
set -euo pipefail

BASE_QCOW2="${1:-}"
OVERLAY_QCOW2="${2:-}"
SNAPSHOT_TAG="${3:-pre_fuzz}"

# 基镜像与覆盖层都必须显式给出，且不能是同一文件。
if [[ -z "$BASE_QCOW2" || -z "$OVERLAY_QCOW2" || "$BASE_QCOW2" == "$OVERLAY_QCOW2" ]]; then
  echo "E_ARG: usage: snapshot_rollback.sh <BASE_QCOW2> <OVERLAY_QCOW2> <SNAPSHOT_TAG>" >&2
  exit 1
fi
command -v qemu-img >/dev/null || { echo "E_DEP: qemu-img missing" >&2; exit 1; }

# 基镜像只读化，防止 QEMU 或 fuzz 过程中的误写污染后续所有用例。
chmod a-w "$BASE_QCOW2"

# 创建基于基镜像的写时复制覆盖层；每次 fuzz 用新的覆盖层路径。
qemu-img create -b "$BASE_QCOW2" -F qcow2 -f qcow2 "$OVERLAY_QCOW2"

# 在覆盖层上打内部快照标签，便于把崩溃用例序号与镜像状态对齐。
qemu-img snapshot -c "$SNAPSHOT_TAG" "$OVERLAY_QCOW2"

# 输出可供启动命令与证据记录使用的路径信息。
echo "overlay=$OVERLAY_QCOW2 snapshot=$SNAPSHOT_TAG base=$BASE_QCOW2"

# 回滚函数：停止虚拟镜像后再删除覆盖层，避免在运行中删文件。
rollback_overlay() {
  local overlay="$1"
  if [[ -e "$overlay" ]]; then
    # 仅删除本次创建的覆盖层文件，基镜像保持不变。
    rm -f -- "$overlay"
    echo "rolled_back=$overlay"
  fi
}

# 仅当调用方显式传入 rollback 子命令时执行清理，避免误删正在运行的镜像。
if [[ "${4:-}" == "rollback" ]]; then
  rollback_overlay "$OVERLAY_QCOW2"
fi
exit 0
```
条件：只对自有授权虚拟镜像使用；回滚前须先停止 QEMU 进程；`<BASE_QCOW2>` 与 `<OVERLAY_QCOW2>` 放在独立隔离目录。
检测/噪声：`qemu-img create`/`snapshot` 会写入覆盖层元数据并产生可核查的文件创建事件；无外部网络访问。

构建：无编译步骤；离线环境使用预置 wheel 安装 `boofuzz==0.3.0` 与 `pyserial`，另备 QEMU `qemu-img`。
校验：`python -m py_compile lab_fuzz.py`；`bash -n snapshot_rollback.sh`；`python lab_fuzz.py --channel tcp --target-host 127.0.0.1 --target-port <TARGET_PORT> --dry-run`。本卡未在真实虚拟镜像或串口设备上运行，`证据状态：静态摘录`。

## 4. 检测观测与核对清单

| 观测面 | 信号与字段 | 误报边界 |
| --- | --- | --- |
| boofuzz 结果库 | `monitor_results` 用例索引、`crash_synopsis`、失败用例计数、`crashing_primitives` | 连接重置可能来自服务主动限流或网络抖动，需结合目标进程存活状态复核 |
| 目标进程/系统日志 | 致死信号、core dump 路径、看门狗复位记录、串口错误计数、启动时间跳变 | 定时任务重启、电源/管理程序事件也会造成类似复位 |
| 虚拟镜像层 | `<OVERLAY_QCOW2>` 快照/回滚时间、qemu 进程退出与重启、基镜像哈希未变化 | 快照失败与磁盘配额不足会产生伪回滚记录 |
| 网络侧 | 单一源到 `<TARGET_PORT>` 的高频短连接、固定同步字 `aa55` 起始的变异帧 | 健康检查、普通协议指纹探测也会产生周期短连接 |

核对清单：

- [ ] 目标为自有或明确授权的虚拟镜像；基镜像只读且回滚后哈希不变。
- [ ] 串口模式设置 `timeout` 与 `message_separator_time` 或 `content_checker`，不会永久阻塞。
- [ ] TCP 模式设置 `SO_SNDTIMEO`/`SO_RCVTIMEO`，并以 `index_end` 与外部 `timeout` 双重限次。
- [ ] 崩溃判据同时记录连接异常与进程监视器摘要；不把单次 `BoofuzzTargetConnectionReset` 直接判为漏洞。
- [ ] 失败样本与 `<OVERLAY_QCOW2>` 快照标签按用例序号对应，回滚后确认无残留 qemu 与 fuzz 进程。
- [ ] ATT&CK ID：本卡仅涉及授权测试与崩溃观测，**写卡时核对**具体行为与最终编号。

## 预期输出与失败分支

- `--dry-run` 输出 `protocol model ok: sync,command,length,payload,trailer` 并返回 0；参数非法输出 `E_ARG` 返回 1；工作目录不可写输出 `E_PERM` 返回 1；boofuzz 缺失输出 `E_VERIFY` 返回 3。
- 正式运行正常结束输出 `fuzz finished: cases<=<MAX_CASES>, crash_synopses=<N>`；连接失败或会话异常输出 `E_NET` 返回 2。
- v0.3.0 若误把 `max_depth` 传给 `session.fuzz()` 会触发 `TypeError`；0.4.x 与 0.3.x 的 `Session` 参数不兼容，切换版本前先核对上游源码。
- 无进程监视器时，仅凭连接重置无法判定真实崩溃；有进程监视器但其无法附加已运行进程时，需由监视器启动目标。

## 对应检测观测

参见第 4 节表格；防守侧重点为高频同源变异帧、目标进程异常退出与 qcow2 覆盖层非预期写入的组合信号，单类信号不足以定性。

## 清理与回滚

- 先停止 qemu 与本地监视器进程，再执行 `snapshot_rollback.sh <BASE_QCOW2> <OVERLAY_QCOW2> <SNAPSHOT_TAG> rollback` 删除覆盖层；基镜像保持只读。
- 清理 `<WORK_DIR>/boofuzz-results` 中不再需要的运行数据库与失败帧；结果库可能包含测试载荷，按测试资料保存或删除。
- 脚本不安装服务、不写注册表、不修改宿主机网络配置；临时虚拟环境可整体删除。

## 来源与许可

- 机制与代码依据：boofuzz `v0.3.0`（标签对象 `a23b3ddb4cac70476d6b1cbcb3eacf5fe673b8b9`，GPL-2.0-only，**独立归档，不并入自写 MIT 内容**）、FirmAE `653565b5d14e6d69a1dd242aa88ecfb4b090a74a`（MIT），均于 2026-12-24 取得并原样保存，见 [上游原文/README.md](上游原文/README.md) 与 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。
- 自写部分：本库原创，采用 MIT 许可；证据状态为**静态摘录**，未在实际虚拟镜像或串口设备上执行。适用条件：仅限自有授权虚拟镜像与隔离靶场；上游 0.3.2 发行版不存在，API 以实际部署版本为准。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)

<!-- kb-navigation:end -->
