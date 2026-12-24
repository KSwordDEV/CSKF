# UART 串口连接命令卡（R-HW-04）

- 服务：本地/授权设备 UART 串口观察与连接 ｜ 端口：串口设备节点（常见 `/dev/ttyUSB0`、`/dev/ttyACM0`），非 TCP 端口 ｜ 动作：确认串口设备、设置波特率与帧格式、用 screen/minicom/picocom 连接并记录日志 ｜ 工具：`screen`、`minicom`、`picocom`、`socat`、`stty`、`ls`、`dmesg` ｜ 适用系统与版本：Linux x86-64；screen 5.0.2、minicom 2.11.1、socat 1.8.1.3；picocom 本机未安装 ｜ 前提：对自有或明确授权的设备操作；确认逻辑电平与引脚，避免 5V 接入 3.3V 设备；隔离记录敏感输出 ｜ 占位符：`<SERIAL_DEV>`、`<BAUD>`、`<LOG_FILE>`、`<SESSION>`、`<PTY_A>`、`<PTY_B>`、`<SCREEN_DIR>` ｜ 证据状态：靶场实测

## 确认设备与串口参数

`ls -l /dev/ttyUSB* /dev/ttyACM*`
条件：接入 USB-UART 适配器后需要确认系统分配的串口设备节点时使用；无设备时通配符可能报不存在。
作用：列出串口节点及属主/权限；若权限不足，需要检查当前用户是否在 `dialout` 组或 udev 规则。本机以虚拟 PTY 模拟串口完成后续参数测试。
`stty -F <SERIAL_DEV> <BAUD> cs8 -cstopb -parenb raw -echo`
条件：需要把串口固定为常见 8N1、无流控、原始模式并关闭本地回显时使用；`<BAUD>` 可先试 115200。
作用：设置波特率、8 数据位、无校验、无硬件流控和 raw 模式；本机在虚拟串口上实测设置 115200 后 `stty -F <SERIAL_DEV> -a` 能看到对应速率、`-parenb -cmspar cs8 -cstopb` 等标志。
`stty -F <SERIAL_DEV> -a`
条件：连接前或出现乱码时核对当前串口参数是否与目标固件一致时使用。
作用：显示波特率、数据位、校验、流控和回显设置；不写入设备。注意设备可能由固件重新配置，波特率需根据启动日志和硬件资料排查。

## 连接、记录与虚拟测试

`screen <SERIAL_DEV> <BAUD>`
条件：需要交互式查看串口启动日志并发送按键时使用；退出需按 screen 的转义键序列（默认 `Ctrl-A` 后 `k`/`d`）。
作用：以指定波特率连接串口；screen 会占用终端，记录日志应使用下方带 `-L` 的调用。本机在虚拟 PTY 上验证了 screen 会话可创建、接收串口输出并写入日志。
`SCREENDIR=<SCREEN_DIR> screen -L -Logfile <LOG_FILE> -dmS <SESSION> <SERIAL_DEV> <BAUD>`
条件：需要后台运行 screen 并把串口输出写入日志，或容器/审计环境中 `/run/screen` 无权限时使用；`<SCREEN_DIR>` 需为当前用户可写的私有目录。
作用：后台启动 screen 会话并记录输出；本机实测需要设置 `SCREENDIR` 才能避开 `Cannot make directory '/run/screen': Permission denied`，收到对端数据后退出会话可在日志文件中看到文本。
`screen -S <SESSION> -X quit`
条件：需要结束上面创建的后台 screen 会话并释放串口设备时使用。
作用：向指定 screen 会话发送退出命令；本机实测退出后日志已落盘。若会话不存在，不要用宽泛模式匹配杀死其他 screen 会话。
`minicom -D <SERIAL_DEV> -b <BAUD> -C <LOG_FILE>`
条件：需要交互式串口终端并自动保存捕获文件时使用；运行在无 TTY 的脚本环境时需提供伪终端包装。
作用：指定设备、波特率和捕获文件启动 minicom；本机通过伪终端实测捕获文件写入了发送的文本。`minicom -s` 可进入配置界面（本机未以交互方式验证）。
`picocom -b <BAUD> <SERIAL_DEV>`
条件：系统已安装 picocom 时需要轻量交互式串口连接时使用；本机环境未安装 picocom，命令按公开用法列出。
作用：以指定波特率打开串口并支持退出/发送文件键序列；实际参数以 `picocom --help` 为准。缺少 picocom 时可改用 screen 或 minicom。
`socat -d -d pty,raw,echo=0,link=<PTY_A> pty,raw,echo=0,link=<PTY_B>`
条件：没有实体串口时需要在本地创建一对互联虚拟串口，验证串口工具和脚本流程时使用。
作用：创建原始模式 PTY 对并建立符号链接；本机实测通过一端写入、另一端读取可验证参数和日志，不需要真实硬件。

## 预期输出与失败分支

- 串口无输出或乱码时，依次检查：设备节点是否正确、用户是否有读写权限、波特率是否为 115200/57600/38400/9600、数据位/校验/流控是否为 8N1、TX/RX 是否交叉、GND 是否共地、逻辑电平是否为 3.3V。不要把 5V 电平直接接到 3.3V 设备。
- `screen` 出现 `Cannot make directory '/run/screen': Permission denied` 时，设置用户可写的 `SCREENDIR`；出现 `Resource temporarily unavailable` 可能是其他进程占用串口，先确认占用者而不是强制杀进程。
- `minicom` 的配置保存在用户目录，首次连接前应检查默认串口和流控；在非交互脚本中直接运行可能因无 TTY 失败，本机使用伪终端包装完成捕获测试。
- `picocom` 本机未安装，不能给出实测输出；安装后可先看 `picocom --help`。连接真实嵌入式设备前必须确认授权和恢复手段，不要在未授权设备上发送命令或修改配置。
- 引脚定位通常先找 GND，再用万用表/逻辑分析仪确认 TX（空闲高电平、启动时脉冲）和 RX；不同板卡标注可能为 J1/TP 点或排针，经验规则不能替代板卡原理图，误接电源引脚可能损坏设备。

## 对应检测观测

- 打开串口会在主机产生设备访问日志和工具进程；USB-UART 接入通常伴随内核 `dmesg` 的 `ttyUSB`/`ttyACM` 枚举记录，拔插时间可对应操作窗口。
- 若用 screen/minicom 记录启动日志到文件，文件创建、修改和权限变化属于主机侧痕迹；日志可能包含口令、密钥或调试命令，应按敏感材料保管并在完成后清理。
- UART 本身是物理/本地接口，不产生网络流量；若设备启动后主动联网，应另在隔离网络抓取。

## 来源与许可

- 项目自行补写，MIT 许可；screen 5.0.2、minicom 2.11.1、socat 1.8.1.3 的行为基于虚拟串口实测；picocom 命令按公开文档列出并标注未安装。
- screen、minicom、picocom、socat 遵循各自上游许可（GPL/BSD 等，以发行版为准）；仅连接授权设备。
