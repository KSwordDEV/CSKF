# Docker 守护进程套接字访问（R-LNX-02）

- 服务：Docker Engine API（Unix 套接字） ｜ 端口：—（本地套接字 `/var/run/docker.sock`） ｜ 动作：检查 Docker 守护进程可达性、套接字权限与普通用户访问控制 ｜ 工具：`docker`、`ls`、`ss`、`getent`、`su` ｜ 适用系统与版本：Docker Engine 24.x–28.x（核对版本 28.5.2） ｜ 前提：本地主机存在 Docker 守护进程；读取 socket 权限与 daemon 信息需要本地账户 ｜ 占位符：`<USER>` ｜ 证据状态：靶场实测

## 版本与运行信息

`docker version --format 'client={{.Client.Version}} server={{.Server.Version}}'`
条件：Docker CLI 可用且需要确认客户端与服务端版本时使用。
作用：--format 用 Go 模板取 Client.Version 与 Server.Version，便于对比版本差异；daemon 不可达时 Server 字段为空并报连接错误。
`docker info --format 'server={{.ServerVersion}} driver={{.Driver}} cgroup={{.CgroupVersion}} security={{.SecurityOptions}}'`
条件：需要确认存储驱动、cgroup 版本与安全选项（seccomp/cgroupns）时使用。
作用：--format 选择 ServerVersion、Driver、CgroupVersion、SecurityOptions 四个字段（存储驱动如 `overlay2`，安全选项含 `name=seccomp,profile=builtin` 等）。

## 套接字与进程

`ls -l /var/run/docker.sock /run/containerd/containerd.sock`
条件：确认 Docker 与 containerd 套接字是否存在、属主与权限位时使用。
作用：-l 长格式显示权限、属主和属组；两个路径分别对应 Docker 与 containerd，典型权限为 `srw-rw---- ... root docker`（containerd 为 `root root`）。
`ss -lxnp | grep -E 'docker|containerd'`
条件：确认监听 Unix 套接字的进程归属时使用；查看其他用户进程详情可能需要 root。
作用：-l 只看监听，-x 只看 Unix 域套接字，-n 数字显示，-p 显示进程信息，grep 按名称过滤。
`getent group docker`
条件：确认哪些本地用户组可以访问 Docker 套接字时使用。
作用：getent 查询 NSS 中的 docker 组及其成员列表；成员为空表示仅 root 可用。
`su <USER> -c 'docker ps'`
条件：验证非 root 普通用户通过套接字访问 Docker 是否被拒绝时使用；仅测试授权账号。
作用：su 以目标用户执行命令，docker ps 请求 daemon 容器列表。

## 预期输出与失败分支

- 权限正常：root 或 docker 组成员执行 `docker version` 同时显示 Client/Server 版本；`ls -l` 显示 `srw-rw---- ... root docker`。
- 非组成员被拒：`permission denied while trying to connect to the Docker daemon socket at unix:///var/run/docker.sock: ... dial unix /var/run/docker.sock: connect: permission denied`。
- 套接字不存在或 daemon 未运行：`Cannot connect to the Docker daemon at unix:///var/run/docker.sock. Is the docker daemon running?`。
- `getent group docker` 为空成员列表表示只有 root 可访问。

## 对应检测观测

- 非预期进程或用户打开 `/var/run/docker.sock`、调用容器创建 API 的主机审计事件。
- 容器从宿主套接字获得控制权后的异常创建/特权容器，见 [容器逃逸检测映射](../../../云与容器/容器与云原生/容器逃逸/检测映射.md)。
- 对应检测规则方向亦见 [Kubernetes 攻击面检测映射](../../../云与容器/容器与云原生/Kubernetes攻击面/检测映射.md)。

## 来源与许可

- 项目自行补写，MIT 许可；命令依据 Docker 28.5.2 隔离靶场实测及 `docker --help`、`man docker-version`。
