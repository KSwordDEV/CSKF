# Docker 容器交互、文件搬运与挂载启动（R-KALI-208）

- 服务：Docker Engine 容器交互、文件进出、镜像搬运/构建与 Compose 启动 ｜ 端口：本地 Docker daemon socket（默认 `/var/run/docker.sock`）；容器网络按实验需要 ｜ 动作：进入容器、复制文件、保存/加载镜像、构建镜像、Compose 启动、bind mount 与 socket 挂载 ｜ 工具：`docker`（Engine 28.5.2）、`docker compose`（2.40.3） ｜ 适用系统与版本：Kali GNU/Linux Rolling 的 docker.io 28.5.2 与 docker-compose 2.40.3；其他发行版以 `docker --version`/`docker compose version` 为准 ｜ 前提：仅限书面授权的隔离 Docker 主机/靶场；能访问 Docker socket 等同于 root 级控制；exec/cp/build/run/compose 会修改容器、镜像或宿主资源，必须先记录并准备清理 ｜ 占位符：`<CONTAINER>`、`<HOST_PATH>`、`<CONTAINER_PATH>`、`<IMAGE>`、`<TAG>`、`<CONTEXT>`、`<COMPOSE_FILE>`、`<HOST_DIR>`、`<CONTAINER_DIR>`、`<COMMAND>` ｜ 证据状态：文档核对

## 容器交互与文件搬运

`docker exec -it <CONTAINER> /bin/sh`
条件：已确认容器属于授权靶场、处于运行状态，需要交互式检查时使用；无 TTY 时改用 `-i`，distroless 镜像可能没有 shell。
作用：在运行中的容器内启动 `/bin/sh`；`-u` 指定用户，`-w` 指定工作目录；写入只影响容器可写层（除非挂载了宿主目录），退出后容器仍运行。

`docker cp <CONTAINER>:<CONTAINER_PATH> <HOST_PATH>`
条件：需要把授权容器内的文件取出分析时使用；确认路径与宿主落点，避免覆盖敏感目录。
作用：从容器复制文件/目录到宿主；`-L` 跟随符号链接，`-a` 保留权限/时间；容器路径以 `/` 为根，尾斜杠语义会影响目录内容，复制后按敏感材料保护。

`docker cp <HOST_PATH> <CONTAINER>:<CONTAINER_PATH>`
条件：需要把测试文件送入授权容器时使用；只放专用测试文件，目标路径先确认。
作用：从宿主复制到容器，可能覆盖已有文件；容器内权限/属主可能与宿主不同；测试后删除容器内副本或重建容器。

`docker save -o <IMAGE>.tar <IMAGE>:<TAG>`
条件：需要把授权镜像及其层/元数据搬到另一台隔离主机时使用；tar 可能含构建历史和配置。
作用：保存镜像（不是运行中容器的文件系统）到 tar；用 `docker load -i` 导入；容器 rootfs 的导出应使用 `docker export` 而不是 `save`。

`docker load -i <IMAGE>.tar`
条件：已核对 tar 来源和哈希，且目标 Docker daemon 为隔离环境时使用；不要加载来源不明的镜像。
作用：导入镜像及标签，可能覆盖同名标签；导入后用 `docker image ls`/`docker inspect` 核对，运行前再评估入口点与卷。

## 构建与 Compose

`docker build -t <IMAGE>:<TAG> -f <CONTEXT>/Dockerfile <CONTEXT>`
条件：已审查 Dockerfile/构建上下文，且构建主机为授权隔离环境时使用；构建上下文会发送给 daemon，不能包含宿主密钥或生产配置。
作用：构建镜像；`RUN` 在构建环境执行命令，`--build-arg` 可能进入镜像历史，`--no-cache` 可避免旧层；用 `.dockerignore` 排除敏感文件，构建后核对镜像标签与层。

`docker compose -f <COMPOSE_FILE> up -d`
条件：已逐项审查 Compose 文件中的镜像、端口、卷、privileged/cap_add、网络与项目名，且确认可在授权靶场创建资源时使用。
作用：按 Compose 文件启动服务；`-p` 可隔离项目名，`--build` 重建镜像；`up` 可能创建网络/卷/容器，测试结束用 `docker compose -f <COMPOSE_FILE> down` 清理（`-v` 会删除卷，需确认）。

## 挂载与 socket 风险

`docker run --rm -it --mount type=bind,src=<HOST_DIR>,dst=<CONTAINER_DIR>,readonly <IMAGE> <COMMAND>`
条件：已确认 `<HOST_DIR>` 为专用测试目录、镜像可信，且只需要只读暴露宿主数据时使用。
作用：以 bind mount 把宿主目录挂到容器；`readonly` 限制容器写入，去掉后容器可修改宿主目录；不要把 `/`、`/etc`、`/var/run/docker.sock` 等敏感路径挂入不可信容器。

`docker run --rm -it -v /var/run/docker.sock:/var/run/docker.sock <IMAGE> <COMMAND>`
条件：仅在明确授权、可随时销毁的隔离靶场验证 Docker socket 暴露风险时使用；等价于把宿主 Docker 控制权交给容器，生产禁止。
作用：容器内可通过 socket 创建/删除容器、挂载宿主目录或启动特权容器，通常可进一步影响宿主；测试后立即删除容器，检查是否留下新容器/镜像/网络，并记录该高风险路径。

## 预期输出与失败分支

- `permission denied` 访问 `/var/run/docker.sock`：当前用户不在 docker 组或没有 socket 权限；不要把 socket 改成 0666，改为受控用户/组或 root 授权的隔离环境。
- `docker: command not found` 或 daemon 不可达：检查 Docker Engine 是否安装/启动、`DOCKER_HOST` 与上下文；远程 daemon 必须使用 TLS 和授权网络。
- `exec` 报 `container is not running`/`executable file not found`：容器状态或镜像缺少 shell；先 `docker ps -a`/`docker inspect`，distroless 改用镜像自带二进制或临时调试容器。
- `cp` 路径错误/覆盖：容器路径以 `/` 为根，目录尾斜杠与 `-L` 会改变复制语义；复制前确认宿主落点，不要覆盖系统文件。
- `save`/`load` 混淆：`save` 是镜像 tar，`export` 才是容器 rootfs；`load` 可能覆盖同名标签，导入后在隔离 daemon 中运行。
- `build` 失败或泄露：检查 Dockerfile、`.dockerignore`、构建上下文和网络；不要把宿主凭据放进 context，`RUN` 命令会真实执行。
- `compose up` 产生意外资源：核对端口、卷、privileged、cap_add 与项目名；`down -v` 会删除卷，执行前确认数据归属。
- bind mount 写入或 socket 挂载：两者都可能改变宿主；优先 `readonly`，socket 挂载视为 root 级风险，只在授权靶场短时验证并清理。

## 对应检测观测

- Docker daemon/宿主：`docker` CLI 进程与命令行、`/var/run/docker.sock` 访问、容器创建/启动/删除、镜像 build/load、Compose 创建的网络/卷；`docker events` 与 auditd/EDR 可交叉核对。
- 容器：`exec` 产生的进程、`cp` 写入的文件、bind mount 的宿主路径、`--privileged`/`--cap-add`/socket 挂载；容器日志与宿主文件完整性监控。
- 网络：Compose 创建的端口映射、容器出站连接、镜像拉取/构建网络；异常端口暴露或外部 registry 访问需结合变更单。
- ATT&CK：部署容器/资源对应 T1610（Deploy Container），socket/特权/宿主挂载逃逸对应 T1611（Escape to Host），宿主文件复制对应 T1005（Data from Local System）。相关边界见 [Docker守护进程套接字访问.md](Docker守护进程套接字访问.md)、[容器默认权限与特权检查.md](容器默认权限与特权检查.md)、[容器逃逸.md](容器逃逸.md)。

## 来源与许可

- 项目自行补写，MIT 许可；证据状态 `文档核对`，未在真实 Docker 主机运行 exec/cp/save/load/build/compose/run，未挂载真实 socket 或宿主目录。
- Docker Engine 28.5.2 与 Docker Compose 2.40.3（Kali docker.io/docker-compose 包）：核对 `docker exec`、`docker cp`、`docker save/load`、`docker build`、`docker compose up/down`、`docker run --mount` 的官方 CLI 语法与选项。
- Docker 官方文档（Engine CLI、Compose、bind mounts/volumes、Docker socket 安全说明）；Docker Engine/Compose 按 Apache-2.0 许可；取得 2027-01-01 UTC。
- 仅限书面授权的隔离 Docker 主机/靶场；其他版本、rootless Docker、Podman 或远程 daemon 的参数与权限边界需按目标文档复核。
