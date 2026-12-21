# hashcat 设备与状态（R-CRY-14）

- 适用系统与版本：Linux/Windows/macOS；实测 hashcat v7.1.2（Kali Rolling 2026.3，WSL2）。
- 前提：本机图形/CPU 驱动环境决定了可用后端；WSL2 默认没有 WSLg GPU 直通时常见无 OpenCL。
- 占位符：`<HASHFILE>`、`<WORDLIST>`。
- 证据状态：本机无后端时的真实报错为靶场实测（`work/redteam/lab-20261223/raw3.txt` 第 37–55 行、`raw5.txt` 第 36–43 行、`raw10.txt` 第 1–22 行）；`-d`/`--benchmark`/`--status`/`--restore` 为文档核对。

## 查看可用设备与后端

```bash
# -I 打印设备信息（OpenCL/CUDA 平台、型号、温度上限）
hashcat -I
# --benchmark 跑基准测试，评估设备支持的算法与速度
hashcat -b
```

实测 `hashcat -I` 输出：

```text
clGetPlatformIDs(): CL_PLATFORM_NOT_FOUND_KHR
ATTENTION! No OpenCL, HIP or CUDA compatible platform found.
You are probably missing the OpenCL, CUDA or HIP runtime installation.
```

`hashcat --identify` 与 `--example-hashes` 不依赖设备，仍可使用（`raw10.txt` 显示模式号查询正常）。

## 指定设备与工作模式

```bash
# -d 1,2 指定设备编号；--workload-profile 1=低 2=默认 3=高 4=极限（数值越高越占资源）
hashcat -d 1 -w 2 -a 0 -m 0 <HASHFILE> <WORDLIST>
# --status 定时打印进度；--status-timer 控制间隔秒数
hashcat -a 0 -m 0 <HASHFILE> <WORDLIST> --status --status-timer 10
```

## 恢复与保存

```bash
# --restore 恢复最近一次中断的会话；--session 给会话命名以便多任务
hashcat --session lab --restore
# --runtime 限制本次运行秒数
hashcat -a 0 -m 0 <HASHFILE> <WORDLIST> --runtime 300
# --potfile-disable 不写 potfile（测试时）
```

## 在 WSL 中补 OpenCL（未实测）

```bash
# 使用 CPU 版 OpenCL 运行时（pocl）作为后备
apt-get install -y pocl-opencl-icd
# 重新检查设备是否出现
hashcat -I
```

该安装步骤未在本次靶场执行，属文档核对。

## 失败输出与下一分支

- `No OpenCL, HIP or CUDA compatible platform found`：后端缺失；装 pocl 或改用 `john`（CPU），或回到有 GPU 的主机跑。
- `No devices found/left`：驱动加载失败或权限不足，检查显卡驱动与 `/dev`。
- `Stopped`/`Session is locked`：`--restore` 前确认旧会话未在运行。
- 温度/降频：`--hwmon-disable` 关闭温度监控（仅在确认散热时），不影响结论。

## 对应检测观测

- 长时间高 CPU/GPU 占用与持续大字典读取是主机侧可观测特征，可纳入终端资源异常监控。

## 来源与许可

- 报错文本来自 hashcat v7.1.2 实测；其余参数以 `hashcat --help` 与官方 wiki 为准，MIT 许可。
