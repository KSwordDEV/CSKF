# 嵌入式 TCP 协议模糊测试（R-HW-14）

语言/运行时：Python 3.11+（本机 Python 3.14.8） ｜ 平台与架构：Linux x86-64（可移植到其他支持 Python 与 boofuzz 的系统） ｜ 依赖与版本：boofuzz 0.4.2（含 pyserial、funcy、psutil、pydot、tornado、Flask 等传递依赖） ｜ 前提与权限：仅对自有或明确授权的隔离目标发包；已安装依赖；可写入 `<WORK_DIR>`；不要在未授权设备或生产网络运行 ｜ 动作：按固定帧模型生成变异请求，以限次、限深度的 boofuzz 会话发送到授权 TCP 目标并保存结果数据库 ｜ 占位符：`<VENV_DIR>`、`<TARGET_HOST>`、`<TARGET_PORT>`、`<MAX_CASES>`、`<WORK_DIR>` ｜ 证据状态：靶场实测

## 用途与边界

本卡对应 R-HW-14，提供一个可在隔离环境运行的嵌入式 TCP 协议 fuzz 脚本。脚本只定义一条紧凑的帧模型（同步字、命令字节、大端长度、可变载荷、CRLF 结束符），通过 `index_end` 限制总用例数、通过 `max_depth=1` 避免组合爆炸，不探测目标外的其他服务，也不执行目标返回的数据。boofuzz 的完整用例集可能远大于设定上限，因此运行时仍建议使用 `timeout` 包裹，并在验证稳定后再增加 `<MAX_CASES>`。

脚本把“导入依赖与协议模型验证”和“真正建立 TCP 会话”分开，`--dry-run` 只检查依赖和模型定义，不连接任何主机；正式运行只连接调用方指定的 `<TARGET_HOST>:<TARGET_PORT>`。实际测试使用本地隔离 TCP 接收端，不涉及真实设备、真实固件或外部网络。

## 源码段

### 1. 参数、校验与协议模型

这一段负责解析命令行和环境变量、校验目标参数与工作目录、导入 boofuzz 并定义唯一的 `probe` 请求结构。`validate_args` 在导入 boofuzz 前拦截无效参数，`define_protocol` 使用固定同步字和字段名，便于结果筛选和后续对照协议格式。

```python
# embedded_fuzz.py 第 1/2 段：参数、校验与协议模型
"""Isolated embedded TCP protocol fuzzer using boofuzz 0.4.x.

Inputs: authorized target host/port, maximum case count, per-case sleep, output directory.
Output: boofuzz results database under <WORK_DIR>/boofuzz-results/ and stdout summary.
Failure: invalid arguments exit 1, missing dependency exit 3, connection/run error exit 2.
"""

import argparse
import os
import sys

# 默认用例间隔；具体目标可能需要更慢的发送节奏，优先通过参数覆盖。
DEFAULT_SLEEP = "0.01"


def build_parser():
    """Define CLI switches and environment fallbacks; return argparse parser."""
    # 目标地址不写死默认值，必须由调用方显式提供或通过环境变量传入。
    p = argparse.ArgumentParser(description="Embedded TCP protocol fuzz target (boofuzz)")
    p.add_argument("--target-host", default=os.environ.get("CSKF_TARGET_HOST", ""),
                   help="Authorized target hostname or IP (env CSKF_TARGET_HOST)")
    p.add_argument("--target-port", type=int, default=os.environ.get("CSKF_TARGET_PORT"),
                   help="Target TCP port (env CSKF_TARGET_PORT)")
    p.add_argument("--max-cases", type=int, default=int(os.environ.get("CSKF_MAX_CASES", "20")),
                   help="Stop after this many test cases (env CSKF_MAX_CASES)")
    p.add_argument("--sleep-time", type=float,
                   default=float(os.environ.get("CSKF_SLEEP_TIME", DEFAULT_SLEEP)),
                   help="Delay between cases in seconds (env CSKF_SLEEP_TIME)")
    p.add_argument("--max-depth", type=int, default=1,
                   help="Boofuzz combinatorial depth; 1 runs single-field mutations")
    p.add_argument("--work-dir", default=os.environ.get("CSKF_WORK_DIR", "./fuzz-work"),
                   help="Directory for boofuzz-results output (env CSKF_WORK_DIR)")
    p.add_argument("--dry-run", action="store_true",
                   help="Validate imports and protocol model without connecting")
    return p


def validate_args(args):
    """Reject missing or out-of-range parameters before importing/starting target."""
    # 主机、端口必填；端口范围为 1..65535，防止误连到无效端口。
    if not args.target_host or args.target_port is None or not (1 <= args.target_port <= 65535):
        print("E_ARG: --target-host and --target-port 1..65535 are required", file=sys.stderr)
        return False
    # 限次、限深度与非负间隔是安全边界，避免一次运行展开海量组合。
    if args.max_cases < 1 or args.max_depth < 1 or args.sleep_time < 0:
        print("E_ARG: --max-cases/--max-depth must be >=1 and --sleep-time >=0", file=sys.stderr)
        return False
    # 工作目录必须可创建、可写，结果数据库只落在这个目录中。
    if not args.work_dir or not os.path.isdir(args.work_dir):
        try:
            os.makedirs(args.work_dir, exist_ok=True)
        except OSError as exc:
            print(f"E_PERM: cannot create work dir: {exc}", file=sys.stderr)
            return False
    return True


def define_protocol():
    """Define one compact framed request: sync, command, big-endian length, payload, trailer."""
    from boofuzz import s_initialize, s_static, s_byte, s_word, s_string, s_delim
    # 请求名用于 boofuzz 测试用例命名；sync 不参与变异，其余字段参与单字段变异。
    s_initialize("probe")
    s_static(b"\xaa\x55", name="sync")
    s_byte(0x01, name="command")
    s_word(0x0004, endian=">", name="length")
    s_string("AAAA", max_len=16, name="payload")
    s_delim(b"\r\n", name="trailer")
```

条件：仅在隔离环境或已授权目标上运行；`<TARGET_HOST>` 与 `<TARGET_PORT>` 必须由调用方传入，默认不连接任何地址；需要 boofuzz 0.4.x 提供 `s_initialize`、`s_static`、`s_byte`、`s_word`、`s_string`、`s_delim`、`s_get` 与 `Session`。
检测/噪声：`--dry-run` 只导入模块、创建工作目录并打印模型字段，不发起网络连接；正式运行会产生目标连接、协议变异帧和本地 `boofuzz-results` 写盘，无外部依赖下载行为。

### 2. 受限会话、入口与退出码

这一段负责创建 `TCPSocketConnection` 与 `Session`，把用例上限放到 `Session` 的 `index_end` 参数中（不要传给 `Session.fuzz`），并定义 0/1/2/3 退出码。`main` 先校验参数、再验证协议模型，最后才在 `<WORK_DIR>` 中启动 fuzz 会话，异常会统一转为 `E_NET`。

```python
# embedded_fuzz.py 第 2/2 段：受限会话与入口
def run_fuzz(args):
    """Create boofuzz Session, limit cases with index_end, and run the campaign."""
    from boofuzz import Session, Target, TCPSocketConnection, s_get
    # 连接对象只指向调用方给出的授权目标；不发起其他端口或协议探测。
    conn = TCPSocketConnection(host=args.target_host, port=args.target_port,
                               send_timeout=2.0, recv_timeout=2.0)
    # boofuzz 0.4.x 的 fuzz() 只接受 name 和 max_depth，限次在 Session 构造参数中设置。
    session = Session(target=Target(connection=conn), sleep_time=args.sleep_time,
                      web_port=None, keep_web_open=False, index_end=args.max_cases,
                      restart_threshold=2, restart_timeout=3)
    # 仅发送已定义的 probe 请求；max_depth=1 避免单次运行产生组合爆炸。
    session.connect(s_get("probe"))
    session.fuzz(max_depth=args.max_depth)
    return 0


def main():
    """Parse arguments, validate them, and execute dry-run or bounded fuzz run."""
    args = build_parser().parse_args()
    # 参数错误先返回 1，不导入 boofuzz，避免无效配置进入网络阶段。
    if not validate_args(args):
        return 1
    # 协议模型导入失败说明依赖未安装或版本不兼容，返回 3 供脚本区分环境问题。
    try:
        define_protocol()
    except ImportError as exc:
        print(f"E_VERIFY: boofuzz not installed: {exc}", file=sys.stderr)
        return 3
    if args.dry_run:
        print("protocol model ok: sync,command,length,payload,trailer")
        return 0
    # 将结果固定落在工作目录，避免 boofuzz-results 污染当前目录。
    os.chdir(args.work_dir)
    try:
        return run_fuzz(args)
    except Exception as exc:
        print(f"E_NET: fuzz run stopped: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
```

条件：目标必须是自有或明确授权的隔离 TCP 服务；`<TARGET_PORT>` 已开放且允许测试连接；运行时间受 `timeout` 或 `<MAX_CASES>` 限制；`<WORK_DIR>/boofuzz-results` 可写。
检测/噪声：目标侧会出现周期性 TCP 连接、同步字 `aa55` 开头的变异帧、异常长度或载荷以及连接中断；宿主侧可见 Python 进程导入 boofuzz、写 `boofuzz-results/run-*.db`。这些是 fuzz 的正常噪声，测试前应告知目标所有者并设置时间窗口。

## 构建与本地校验

构建：无编译步骤；创建虚拟环境后执行 `<VENV_DIR>/bin/pip install boofuzz==0.4.2`（离线环境使用预先准备的 wheel 仓库）。
校验：`<VENV_DIR>/bin/python -m py_compile embedded_fuzz.py`；本机实测通过，boofuzz 0.4.2 与本机 Python 3.14.8 可导入。
`<VENV_DIR>/bin/python embedded_fuzz.py --target-host <TARGET_HOST> --target-port <TARGET_PORT> --work-dir <WORK_DIR> --dry-run`
条件：首次运行或更换环境时使用；不需要目标在线，只要参数与依赖正确即可验证协议模型。
作用：本机输出 `protocol model ok: sync,command,length,payload,trailer` 并返回 0；若缺少 boofuzz 则输出 `E_VERIFY` 并返回 3，若参数不合法则输出 `E_ARG` 并返回 1。
`timeout 15 <VENV_DIR>/bin/python embedded_fuzz.py --target-host <TARGET_HOST> --target-port <TARGET_PORT> --max-cases <MAX_CASES> --sleep-time 0.01 --work-dir <WORK_DIR>`
条件：本地隔离目标或已授权的测试 TCP 服务已启动，且用 `<MAX_CASES>` 和 `timeout` 双重限制运行时使用；本机在隔离 TCP 接收端上限次运行通过。
作用：发送 `index_end` 指定数量的变异用例并返回 0，在 `<WORK_DIR>/boofuzz-results/` 生成 `run-*.db`；本机首帧为 sync/command/length/payload/trailer 组合（起始字节 `aa 55 03 00 04 41 41 41 41 0d 0a`），用例计数达到上限后停止。若连接被拒或超时，输出 `E_NET` 并返回 2。

## 预期行为与失败分支

- 本机实测覆盖：脚本语法编译、boofuzz 0.4.2 导入、`--dry-run` 模型打印、对本地隔离 TCP 接收端的限次运行、结果数据库生成，以及 0/1/2/3 退出码路径；未连接真实嵌入式设备或生产网络。
- 参数缺失（主机为空、端口为空或不在 1..65535、`--max-cases`/`--max-depth` 小于 1、`--sleep-time` 为负）返回 1 并输出 `E_ARG`；工作目录无法创建返回 1 并输出 `E_PERM`。
- boofuzz 未安装或导入失败返回 3 并输出 `E_VERIFY`；连接被拒绝、超时或 fuzz 过程异常返回 2 并输出 `E_NET`。如果进程被 `timeout` 终止，应检查目标是否响应过慢、`<MAX_CASES>` 是否过大或 `index_end` 是否被误传给了 `session.fuzz()`。
- boofuzz 默认会按字段组合生成大量用例；不要省略 `index_end`、`max_depth` 或外部 `timeout`。目标响应缓慢时应增大 `--sleep-time` 或减少 `<MAX_CASES>`，并在隔离环境验证不会造成看门狗复位或设备锁死。
- 本卡使用的帧格式是教学用的紧凑示例，接入真实协议前应先用授权样本核对同步字、长度端序、校验和与状态机；字段长度或 CRC 错误会使变异无效。

## 对应检测观测

- 目标/主机侧：目标服务进程日志出现大量异常帧、连接建立后快速断开、长度字段与载荷不匹配、重复同步字或超时；嵌入式设备可能触发看门狗、复位或串口错误计数。
- 网络侧：单一源到目标 `<TARGET_PORT>` 的高频短连接或重复连接，载荷以固定同步字和递增/变异字段为特征；如果使用隔离网络，仍应控制源地址和发包速度，避免影响同网段设备。
- 分析主机侧：Python 进程启动 `embedded_fuzz.py`、导入 boofuzz、在 `<WORK_DIR>/boofuzz-results` 写 SQLite 数据库文件；无目标之外的网络连接时应视为本地隔离运行的正常痕迹。

## 清理与回滚

- 结束会话后停止本地测试目标或接收端，确认没有残留的 `python embedded_fuzz.py` 进程；如果使用 `timeout`，检查返回码是否为 0 或超时。
- 删除 `<WORK_DIR>/boofuzz-results` 中不再需要的运行数据库和失败样本；结果数据库可能包含发送过的测试帧，按测试资料保存或清理。
- 若使用临时虚拟环境，可删除 `<VENV_DIR>`；本脚本不修改系统配置、不写注册表、不安装服务，也没有持久化自启动项。

## 来源与许可

- 项目自行补写，MIT 许可；本机在 Kali GNU/Linux Rolling（WSL2）隔离环境中以 Python 3.14.8、boofuzz 0.4.2 对本地 TCP 接收端完成 `--dry-run` 与限次 fuzz 实测。
- boofuzz 按其上游许可发布（使用前以安装包元数据和仓库 LICENSE 为准）；本卡代码只调用其公开 API，不包含第三方源码复制。
- 卡片不包含真实目标地址、真实端口夹具值、真实固件或凭据；所有目标、端口和输出目录均使用占位符。
