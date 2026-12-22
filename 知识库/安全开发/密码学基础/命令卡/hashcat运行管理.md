# hashcat 设备与状态（R-CRY-14）

- 服务：离线哈希破解（hashcat 运行管理） ｜ 端口：— ｜ 动作：查看设备与后端、指定设备与工作负载、查询进度与恢复会话 ｜ 工具：`hashcat` ｜ 适用系统与版本：hashcat 7.x（Linux/Windows/macOS） ｜ 前提：只对自有或授权哈希运行；后端取决于本机 OpenCL/CUDA 驱动 ｜ 占位符：`<HASHFILE>`、`<WORDLIST>` ｜ 证据状态：靶场实测

## 查看可用设备与后端

`hashcat -I`
条件：开始破解前确认本机可用的 OpenCL/CUDA 平台与设备时使用。
作用：`-I` 打印设备信息（平台、型号、内存、温度上限等）；无后端时给出平台缺失报错。

`hashcat -b`
条件：设备可用时评估各算法在本机的基准速度；无后端时该命令无法完成。
作用：`-b`（`--benchmark`）跑内置基准测试，列出模式与速度。

`apt-get install -y pocl-opencl-icd`
条件：Debian/Kali 或 WSL 环境缺 OpenCL 后端时可安装 CPU 版 OpenCL 运行时（pocl）作为后备；该安装步骤为文档核对，装完后重新执行 `hashcat -I` 确认设备出现。
作用：`apt-get install -y` 非交互安装 pocl，为 hashcat 提供 CPU 侧的 OpenCL 平台。

## 指定设备与工作模式

`hashcat -d 1 -w 2 -a 0 -m 0 <HASHFILE> <WORDLIST>`
条件：有多张设备或需要控制资源占用时使用。
作用：`-d 1` 指定设备编号，`-w 2` 指定工作负载档位（1 低、2 默认、3 高、4 极限，越高越占资源），`-a 0`/`-m 0` 为字典攻击与模式。

`hashcat -a 0 -m 0 <HASHFILE> <WORDLIST> --status --status-timer 10`
条件：长任务需要定时输出进度时使用。
作用：`--status` 启用状态行，`--status-timer 10` 每 10 秒刷新一次。

## 恢复与保存

`hashcat --session audit --restore`
条件：恢复此前中断的会话时使用；恢复前确认旧会话未在运行。
作用：`--session` 指定会话名，`--restore` 从该会话恢复。

`hashcat -a 0 -m 0 <HASHFILE> <WORDLIST> --runtime 300`
条件：需要限制本次运行时间时使用。
作用：`--runtime 300` 运行 300 秒后停止，可后续恢复。

`hashcat -a 0 -m 0 <HASHFILE> <WORDLIST> --potfile-disable`
条件：测试时不希望写入 potfile 时使用。
作用：`--potfile-disable` 禁用 potfile 读写。

## 预期输出与失败分支

- 有设备时 `hashcat -I` 列出平台与设备编号、名称、内存、温度上限，`rc=0`。
- 无后端时输出 `clGetPlatformIDs(): CL_PLATFORM_NOT_FOUND_KHR`、`ATTENTION! No OpenCL, HIP or CUDA compatible platform found.`、`You are probably missing the OpenCL, CUDA or HIP runtime installation.`；此时 `--identify` 与 `--example-hashes` 仍可用。
- `No OpenCL, HIP or CUDA compatible platform found`：后端缺失；装 `pocl-opencl-icd`、改用 `john`（CPU，见 [John用法.md](John用法.md)），或回到有 GPU 的主机跑。
- `No devices found/left`：驱动加载失败或权限不足，检查显卡驱动与 `/dev`。
- `Stopped`/`Session is locked`：`--restore` 前确认旧会话未在运行。
- 温度/降频：`--hwmon-disable` 关闭温度监控（仅在确认散热时），不影响结论。

## 对应检测观测

- 长时间高 CPU/GPU 占用与持续大字典读取是主机侧可观测特征，可纳入终端资源异常监控。

## 来源与许可

- 无后端报错文本依据 hashcat 7.x 实测；其余参数以 `hashcat --help` 与官方 wiki 为准；hashcat 采用 MIT 许可，项目补写部分按 MIT。
