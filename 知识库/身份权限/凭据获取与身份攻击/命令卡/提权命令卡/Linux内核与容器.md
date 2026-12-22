# Linux 内核与容器提权线索（R-CRD-08）

- 服务：Linux 内核能力/命名空间与容器运行时（Docker、containerd/CRI） ｜ 端口：—（本地 Unix socket，非 TCP） ｜ 动作：读取内核版本、进程能力、命名空间可用性与容器运行时 socket 权限/可达性，作为提权线索评估 ｜ 工具：`uname`、`capsh`、`docker`、`ctr`、`crictl`、`unshare`、`nsenter`、`sysctl` ｜ 适用系统与版本：Kali Rolling（内核 6.x）及其他 systemd Linux；docker 28.x、containerd 2.x（`ctr`）、`crictl` 0.1.x ｜ 前提：授权范围内；只做版本、能力、命名空间与 socket 权限检查，不加载内核模块、不改 sysctl、不改 socket 权限 ｜ 占位符：— ｜ 证据状态：靶场实测

## 内核与进程能力

`uname -a`
条件：核对内核版本、架构与主机标识时使用；内核提权 CVE 版本映射以此为准。
作用：输出内核版本、主机名、架构；带厂商或虚拟化后缀的内核（如 `-cloud`、`-azure`、WSL2 内核后缀等）不能直接套用通用发行版 CVE 修复版本表。
`cat /proc/self/status | grep -E 'CapEff|CapBnd|NoNewPrivs|Seccomp'`
条件：查看当前进程的有效能力集、边界能力集与 seccomp/NoNewPrivs 状态时使用。
作用：`CapEff` 为当前生效能力、`CapBnd` 为可继承能力上限（十六进制位图），满能力时接近 `000001ffffffffff`；`NoNewPrivs: 0`、`Seccomp: 0` 表示未启用相应限制。读的是执行该命令的进程与身份，普通用户的能力集远小于 root。
`capsh --print | head -20`
条件：把能力位图翻译为名称、确认是否存在 `cap_sys_admin`、`cap_sys_ptrace`、`cap_sys_module` 等高危能力时使用。
作用：`--print` 列出当前能力与 Bounding set 等，`head -20` 只取前 20 行；Bounding set 含 `cap_sys_admin`、`cap_sys_ptrace`、`cap_sys_module`、`cap_bpf` 说明能力限制少——这是 root 的能力集，不代表普通用户拥有。

## 容器运行时与 socket

`ls -l /run/docker.sock /run/containerd/containerd.sock /var/run/docker.sock 2>&1`
条件：确认容器运行时 socket 是否存在及其属主、组与权限时使用。
作用：`srw-rw---- root:docker` 的 docker socket 对 `docker` 组内用户等价 root；`containerd.sock` 可能为 `root:root`。能写 socket 即可经运行时控制容器与挂载宿主文件。
`docker version 2>&1 | head -8`
条件：确认 docker 客户端/服务端版本以及当前用户能否连接 daemon 时使用。
作用：输出 Client/Server 两段版本；连不上 daemon 会报 `permission denied`（不在 `docker` 组或 socket 不可写）或 `Cannot connect to the Docker daemon`。
`docker ps 2>&1`
条件：查看当前用户能否列出运行中容器、判断是否在 `docker` 组时使用。
作用：只有表头无容器说明当前无运行中容器；普通用户报 `permission denied while trying to connect to the Docker daemon socket` 说明无 socket 访问权，不要为此修改宿主 socket 权限。
`ctr version 2>&1 | head -6`
条件：确认 containerd 的 `ctr` 客户端与服务端版本及可达性时使用。
作用：通常需 root 或对应 socket 权限；输出 Client/Server 版本段。
`crictl version 2>&1`
条件：确认 CRI 工具是否已配置运行时 endpoint 时使用。
作用：未配置时提示默认 endpoints 与 `Config "/etc/crictl.yaml" does not exist`，说明本机未配置 CRI，不等于没有容器运行时。

## 命名空间与 user namespace

`unshare -r id 2>&1`
条件：测试内核是否允许创建 user namespace 并把当前用户映射为 root 时使用；以 root 执行只证明内核允许创建。
作用：`-r` 映射为当前用户可用的 root，输出 `uid=0(root) gid=0(root)` 说明 userns 可用；普通用户是否可用还受 `kernel.unprivileged_userns_clone` 等策略影响，需以普通用户复核。
`unshare -u true 2>&1; unshare -m true 2>&1; unshare -p -f true 2>&1; nsenter --help >/dev/null 2>&1`
条件：快速探测 UTS、mount、PID 命名空间与 `nsenter` 是否可用时使用；无输出即成功。
作用：`-u` 创 UTS 命名空间、`-m` 创 mount 命名空间、`-p -f` 创 PID 命名空间并 fork、`nsenter --help` 仅确认工具存在；创建命名空间需 root 或 `CAP_SYS_ADMIN`，失败时 stderr 会打印 `Operation not permitted`。
`sysctl kernel.unprivileged_userns_clone kernel.max_user_namespaces 2>/dev/null`
条件：查看 user namespace 相关内核参数时使用；不存在的参数会被 `2>/dev/null` 静默。
作用：`unprivileged_userns_clone=1` 允许非特权用户创建 userns；`max_user_namespaces` 为可创建上限（0 表示禁用）；部分发行版无 `unprivileged_userns_clone` 参数。只读，不修改。

## 预期输出与失败分支

- 普通用户 `docker ps` 报 `permission denied`：不在 `docker` 组或 socket 不可写；不要改 `/run/docker.sock` 权限或属组，会扩大宿主攻击面。
- `crictl` 提示 endpoint/`crictl.yaml` 不存在：本机未配置 CRI，属正常现象；`ctr` 与 `docker` 都可用时按各自 socket 权限判断。
- `unshare` 在普通用户下报 `Operation not permitted`：无论内核是否支持，都说明该身份/userns 开关不允许；root 测试成功不能推出普通用户可用。
- 定制内核（WSL2、云镜像等）版本号带厂商后缀：内核提权候选必须按实际内核配置与补丁核对，不要照搬 Ubuntu 等发行版修复版本。
- 想看是否禁止加载模块可读 `/proc/sys/kernel/modules_disabled`（1 为已禁止）；本卡未纳入。
- 本卡无一运行中容器、无可写 docker socket 时，只能记录「当前未见可达的容器运行时面」，不能断言主机不存在容器逃逸风险。

## 对应检测观测

- 创建新命名空间、mount、加载模块可被能力/命名空间审计记录（auditd 规则；无 audit 子系统的环境不产生）。
- 访问 `/run/docker.sock`、`/run/containerd/containerd.sock` 可被文件访问审计记录；dockerd/containerd 自身日志在 `/var/log` 或 journal。
- 主机上出现新的 TUN/TAP、挂载点或异常进程进入宿主命名空间（`nsenter`）是容器逃逸调查要点。

## 相关

- 同一批次：[Linux权限枚举.md](Linux权限枚举.md)、[systemd与PAM.md](systemd与PAM.md)
- 系统命令：[Linux/操作命令卡](../../../../Linux/操作命令卡/README.md)

## 来源与许可

- util-linux（`unshare`/`nsenter`）、docker、containerd（`ctr`）、crictl（Kali 预装，许可按各自上游仓库）；项目自行补写，MIT 许可。
- 卡片只保留可迁移命令与判读，不写单机内核字符串与靶场目录。
