# Linux 内核与容器提权线索（R-CRD-08）

- 适用系统与版本：Kali GNU/Linux Rolling 2026.3（WSL2）；内核 `6.18.33.2-microsoft-standard-WSL2`；docker 客户端 28.5.2、containerd 2.1.9（ctr）、crictl 0.1.0。
- 前提：授权范围内；仅做版本、能力、命名空间与 socket 权限检查，不加载内核模块、不修改 sysctl。
- 占位符：无。
- 证据状态：靶场实测（`work/redteam/lab-20261234/raw/run_k2.txt`、`run_k3.txt`）。

## 内核与进程能力

```bash
uname -a
cat /proc/self/status | grep -E 'CapEff|CapBnd|NoNewPrivs|Seccomp'
capsh --print | head -20
```

实测（`run_k2.txt:147-166`）：`uname -a` 为 `Linux WangWeiCM-Workspace 6.18.33.2-microsoft-standard-WSL2 ... x86_64 GNU/Linux`；root 下 `CapEff: 000001ffffffffff`、`CapBnd: 000001ffffffffff`、`NoNewPrivs: 0`、`Seccomp: 0`；`capsh` 的 Bounding set 含 `cap_sys_admin`、`cap_sys_ptrace`、`cap_sys_module`、`cap_bpf` 等 41 个。注意：这是 root 的能力集，普通用户 `WangWei-CM` 不具备。

## 容器运行时与 socket

```bash
ls -l /run/docker.sock /run/containerd/containerd.sock /var/run/docker.sock 2>&1
docker version 2>&1 | head -8
docker ps 2>&1
ctr version 2>&1 | head -6
crictl version 2>&1
```

实测（`run_k2.txt:168-172`、`run_k3.txt:33-49`）：`/run/docker.sock` 与 `/var/run/docker.sock` 均 `srw-rw---- root:docker`；`/run/containerd/containerd.sock` 为 `root:root`。`docker` 客户端 28.5.2+dfsg4；`docker ps` 只输出表头无容器；`ctr` 2.1.9；`crictl` 0.1.0 并提示默认 endpoints 与 `Config "/etc/crictl.yaml" does not exist`。docker 组为空（`run_k3.txt:14`），普通用户 `WangWei-CM` 不在 docker 组。

## 命名空间与 user namespace

```bash
unshare -r id 2>&1
unshare -u true 2>&1; unshare -m true 2>&1; unshare -p -f true 2>&1; nsenter --help >/dev/null 2>&1
sysctl kernel.unprivileged_userns_clone kernel.max_user_namespaces 2>/dev/null
```

实测（`run_k2.txt:173-176`、`run_k3.txt:50-56`）：root 下 `unshare -r` 输出 `uid=0(root) gid=0(root)`；`unshare -u`、`-m`、`-p -f`、`nsenter` 均无报错；`max_user_namespaces` 为 `62324`，`userns_enabled=unknown`。WSL2 下 user namespace 是否允许由内核配置决定，本批只记录了 root 成功，未做普通用户测试。

## 失败输出与下一分支

- WSL2 内核不是通用发行版内核：内核提权 CVE 版本映射应以 `uname -r` 的 `-microsoft-standard-WSL2` 为准，不要套用 Ubuntu CVE 修复版本表。
- `docker ps` 报 `permission denied`（普通用户）说明不在 `docker` 组；不要停/改 `/run/docker.sock` 权限，会破坏宿主环境。
- `crictl` 的 endpoints 警告是因为没有 CRI 运行时；本机 `docker ps` 无容器，未发现可见容器逃逸面。
- 想看内核模块加载限制用 `cat /proc/sys/kernel/modules_disabled`，本批未测。

## 对应检测观测

- 创建新命名空间/挂载/加载模块会产生能力审计（auditd 规则；本 WSL 内核无 audit 子系统）。
- 访问容器 socket 可被文件访问规则记录；docker/containerd 自身审计日志在 `/var/log` 或 journal。

## 相关

- 同一批次：[Linux权限枚举.md](Linux权限枚举.md)、[systemd与PAM.md](systemd与PAM.md)
- 系统命令：[Linux/操作命令卡](../../../../Linux/操作命令卡/README.md)

## 来源与许可

- util-linux（`unshare`/`nsenter`）、docker 28.5.2、containerd `ctr` 2.1.9、`crictl` 0.1.0（Kali 预装）；项目自行补写。
- 原始输出在 `work/redteam/lab-20261234/raw/run_k2.txt`、`run_k3.txt`（本地，被 `.gitignore` 忽略）。
