# UDS 与 OBD 诊断代码卡

- [UDS只读诊断脚本.md](UDS只读诊断脚本.md)：`uds_readonly_bench.py` 只放行 `virtual`/`vcanN` 接口、仅允许 `10 01`/`22`/`19 02` 三类只读 UDS 请求，默认干跑并提供 `--selftest` 纯标准库自检；用于授权台架与隔离 `vcan`，不连接道路车辆（证据状态：`文档核对`）。
