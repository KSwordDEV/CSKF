# fuzz 目标隔离与资源限制核查

核对 fuzz 目标的容器/临时单元隔离、CPU/内存/进程数限制、只读根文件系统与崩溃样本留存，提供启动参数、运行中核对、OOM 判据与清理方式。仅用于已授权的本地靶场或自备测试环境。

适用系统与版本：Linux（Docker 24+/Podman 4+、cgroup v2、systemd 249+、AFL++ 4.x、libFuzzer/LLVM 16+）｜ 权限与前提：运行容器需本机 docker 组或 root；读取 cgroup 计数与 systemd 系统单元需 root；fuzz 镜像与语料由测试环境提供，不拉取来源不明镜像 ｜ 完整命令：`docker run`/`docker inspect`/`docker stats`、`systemd-run`、cgroup `memory.max`/`memory.events`、`afl-tmin`、`find`/`sha256sum` ｜ 预期输出或字段样例：`NetworkMode=none`、`ReadonlyRootfs=true`、`Memory=2147483648`、`PidsLimit=256`、`CapDrop=[ALL]`；崩溃目录哈希清单；`memory.events` 的 `oom_kill` 计数 ｜ 失败或空结果判据：`docker inspect` 报无此容器表示容器已被删除或未启动；`memory.events` 不存在可能是 cgroup v1 或路径错误；`afl-tmin` 报目标未插桩时不能最小化 ｜ 对应事件与日志字段：cgroup `memory.events`/`memory.max`、内核 OOM 日志（`journalctl -k`）、`journalctl -u docker`、Docker `events`（`oom`/`die`）、auditd `EXECVE` ｜ 来源与许可：Docker、systemd、AFL++、libFuzzer、Linux cgroup 官方文档（2026-12-24 核对）＋项目补写 MIT ｜ 证据状态：文档核对

## 适用系统与版本

- Linux 为推荐宿主：Docker 24+ 或 Podman 4+、cgroup v2（`memory.max`、`memory.events`、`pids.max`）；旧的 cgroup v1 使用 `memory.limit_in_bytes`/`memory.oom_control`，字段不同，需按现场版本调整。
- systemd 249+ 支持 `PrivateNetwork=`、`ProtectSystem=strict`、`ReadWritePaths=`、`MemoryMax=`、`CPUQuota=`、`TasksMax=`；低版本 systemd 部分属性不生效或被拒绝，先 `systemd-run --version` 核对。
- AFL++ 4.x 使用 `afl-tmin` 最小化崩溃输入；libFuzzer 目标使用 `-artifact_prefix`、`-rss_limit_mb`、`-timeout`、`-minimize_crash` 等参数，参数名随 LLVM 版本略有差异。Windows 主机如需隔离，优先在 WSL2/Hyper-V 的 Linux 虚拟机中运行，不要在宿主机直接运行不可信目标。
- 本卡只给隔离启动与核对/留存命令，不执行真实目标崩溃样本；所有镜像、语料与种子来自授权测试范围。

## 权限与前提

- Docker/Podman 运行与 `inspect` 需当前用户在 `docker` 组或 root；读取 cgroup 统计、`journalctl -k`、systemd 系统单元需 root；普通用户只能查看自己的临时单元。
- 占位符：`<FUZZ_IMAGE>`（fuzz 镜像）、`<FUZZ_BIN>`（目标二进制路径）、`<FUZZ_COMMAND>`（容器内启动命令或脚本）、`<ID>`（运行标识，只用字母数字和短横线）、`<RUN_ID>`（批次标识，只用字母数字和短横线）、`<SEED_DIR>`（种子目录）、`<CORPUS_DIR>`（语料目录）、`<CRASH_DIR>`（崩溃输出目录）、`<CRASH_SAMPLE>`（单个崩溃样本）、`<MIN_SAMPLE>`（最小化样本）、`<CONTAINER_ID>`（容器 ID）、`<OUT>`、`<LOG_PATH>`、`<EVENT_ID>`。
- `<SEED_DIR>`/`<CORPUS_DIR>` 以只读方式挂载；`<CRASH_DIR>` 单独可写并在宿主建立哈希清单；不把宿主 `/`、docker socket、云凭据或 SSH 目录挂载进容器。
- 运行前确认 `<CRASH_DIR>` 所在分区剩余空间；崩溃样本数量过大时按阈值停止并先分析已有样本，避免写满磁盘。

## 完整命令

Linux：受限容器启动、隔离参数核对与 cgroup 统计：

```bash
# 1) 以受限容器运行 fuzz 目标：无网络、只读根、非 root 用户、CPU/内存/进程数限制、挂载最小化
#    注意：不使用 --privileged，不挂载 /var/run/docker.sock，不给额外 capabilities；--rm 省略以便 inspect
docker run --name 'fuzz-<ID>' --detach \
  --network none --read-only --user 10001:10001 \
  --tmpfs /tmp:rw,noexec,nosuid,size=64m \
  --memory 2g --memory-swap 2g --cpus 2 --pids-limit 256 \
  --cap-drop ALL --security-opt no-new-privileges:true \
  --ulimit nofile=1024:1024 --ulimit core=0:0 \
  --mount type=bind,src='<CORPUS_DIR>',dst=/corpus,readonly \
  --mount type=bind,src='<SEED_DIR>',dst=/seeds,readonly \
  --mount type=bind,src='<CRASH_DIR>',dst=/crashes \
  --entrypoint '<FUZZ_COMMAND>' '<FUZZ_IMAGE>' \
  -artifact_prefix=/crashes/ -rss_limit_mb=2048 -timeout=25 /seeds

# 2) 核对运行中的隔离参数（只读查询；容器仍存在时执行）
docker inspect 'fuzz-<ID>' --format '{{.Id}} {{.Config.User}} {{.HostConfig.NetworkMode}} {{.HostConfig.ReadonlyRootfs}} {{.HostConfig.Memory}} {{.HostConfig.PidsLimit}} {{.HostConfig.CapDrop}} {{.HostConfig.SecurityOpt}} {{.HostConfig.Ulimits}}'
docker inspect 'fuzz-<ID>' --format '{{json .HostConfig}}' | python3 -m json.tool | grep -E '"NetworkMode"|"ReadonlyRootfs"|"Memory"|"PidsLimit"|"CapDrop"|"SecurityOpt"|"Binds"'
docker stats --no-stream 'fuzz-<ID>'        # 只读实时快照（CPU/内存/网络/块 IO）；--network none 时网络 I/O 应为 0
docker logs --tail 50 'fuzz-<ID>'           # 查看目标启动与崩溃保存输出（不执行）

# 3) cgroup v2 资源上限与 OOM 计数（Docker systemd 驱动 vs cgroupfs 驱动路径不同；按 Id 查找）
CONTAINER_ID=$(docker inspect 'fuzz-<ID>' --format '{{.Id}}')
CG=$(find /sys/fs/cgroup -maxdepth 4 -type d -name "*${CONTAINER_ID}*" 2>/dev/null | head -n 1)
echo "cgroup_path=${CG}"
[ -n "$CG" ] && cat "$CG/memory.max" "$CG/pids.max" 2>/dev/null
[ -n "$CG" ] && cat "$CG/memory.events" 2>/dev/null   # 字段：low high max oom oom_kill oom_group_kill
[ -n "$CG" ] && cat "$CG/pids.current" 2>/dev/null

# 4) 内核 OOM 与 Docker 事件（只读日志）
journalctl -k --since '1 hour ago' --no-pager | grep -E 'oom-kill|Out of memory|Killed process' | tail -n 20
journalctl -u docker --since '1 hour ago' --no-pager | tail -n 30
docker events --since '1 hour ago' --until "$(date -Iseconds)" --filter 'container=fuzz-<ID>' 2>/dev/null | tail -n 30

# 5) 不走 Docker 时：用临时 systemd 单元施加等价约束（需 root 与系统总线）
systemd-run --wait --pipe --unit='fuzz-<ID>' \
  -p PrivateNetwork=yes -p NoNewPrivileges=yes \
  -p ProtectSystem=strict -p PrivateTmp=yes -p ProtectHome=read-only \
  -p ReadOnlyPaths='<SEED_DIR>' -p ReadWritePaths='<CRASH_DIR>' \
  -p MemoryMax=2G -p CPUQuota=200% -p TasksMax=256 -p DynamicUser=yes \
  -- '<FUZZ_BIN>' -artifact_prefix='<CRASH_DIR>/' '<SEED_DIR>'
systemctl show 'fuzz-<ID>' -p MemoryMax,CPUQuotaPerSecUSec,TasksMax,PrivateNetwork,ProtectSystem,NoNewPrivileges
```

Linux：崩溃样本留存、最小化与熔断初筛（在宿主只读收集，不执行样本）：

```bash
# 6) 崩溃样本清单与哈希（单独运行标识目录，避免不同批次覆盖）
install -d -m 0700 '<CRASH_DIR>/<RUN_ID>'
find '<CRASH_DIR>' -maxdepth 1 -type f -printf '%T@ %s %p\n' | sort -n | tail -n 50
sha256sum '<CRASH_DIR>'/* 2>/dev/null | tee '<CRASH_DIR>/<RUN_ID>/manifest.sha256'
stat -c '%s %y %n' '<CRASH_SAMPLE>'

# 7) 产出熔断初筛：最近 60 分钟新增崩溃文件数（示例阈值 500，按环境调整）
find '<CRASH_DIR>' -maxdepth 1 -type f -mmin -60 | wc -l
# 磁盘余量检查，避免写满宿主分区
df -h '<CRASH_DIR>'

# 8) 最小化单个崩溃样本（仅对 AFL 插桩目标；AFL++ 需目标以 @@ 接收输入文件）
afl-tmin -i '<CRASH_SAMPLE>' -o '<MIN_SAMPLE>' -- '<FUZZ_BIN>' @@
# libFuzzer 目标的最小化（在隔离容器/虚拟机内执行；-minimize_crash=1 重放单样本）
'<FUZZ_BIN>' -minimize_crash=1 -runs=10000 -artifact_prefix='<CRASH_DIR>/' '<CRASH_SAMPLE>'
```

参数就地说明：

- `--network none` 仅提供回环，容器内不应出现业务网卡；`--read-only` 让根文件系统只读，`/tmp` 用 `tmpfs` 限定大小并加 `noexec`；`--user 10001:10001` 避免 root 用户运行目标；`--cap-drop ALL` 与 `no-new-privileges` 去除常见提权面；`--pids-limit` 防止 fork 炸弹拖垮宿主；`--ulimit core=0:0` 禁止在容器内写 core，崩溃由 fuzzer 写入 `/crashes`。
- `--memory` 与 `--memory-swap` 同时设置为 2g 表示不启用额外 swap（避免 OOM 前反复换页拖慢；如需 swap 可调大 `--memory-swap`，但会改变 OOM 行为）。`--cpus 2` 是相对宿主 CPU 的配额，`docker stats` 里可看到使用率上限。
- 挂载源使用绝对路径（示例以占位符表示）；`readonly` 的语料/种子挂载防止 fuzz 过程污染原始语料；`<CRASH_DIR>` 可写归档目录应为独立目录，不与宿主敏感目录重合。
- `docker inspect` 的 `HostConfig.Memory` 单位为字节；`PidsLimit` 为 `null` 表示未限制（应判为配置缺失）；`CapDrop` 应包含 `ALL`；`SecurityOpt` 应包含 `no-new-privileges:true`。
- `afl-tmin` 的 `-i` 输入、`-o` 输出、`--` 后是目标与参数；`@@` 是 AFL 文件占位符，目标必须用文件参数读取输入而不是 stdin 时才用 `@@`。libFuzzer 的 `-minimize_crash=1` 用 `-runs` 限制迭代，`-artifact_prefix` 指定产物目录。
- 临时单元属性中 `DynamicUser=yes` 自动分配临时用户并清理，`ProtectSystem=strict` 让除 `ReadWritePaths` 外只读，`PrivateTmp=yes` 隔离临时目录；`systemd-run --wait --pipe` 会在运行结束打印目标 stdout/stderr 并返回退出码。

## 预期输出或字段样例

合成样例（容器名、哈希、路径均为占位）：

```text
# docker inspect 格式化（合成）
<CONTAINER_ID> 10001:10001 none true 2147483648 256 [ALL] [no-new-privileges:true] [{Name=core Soft=-1 Hard=-1}]

cgroup_path=/sys/fs/cgroup/system.slice/docker-<CONTAINER_ID>.scope
max
256
low 0
high 0
max 0
oom 0
oom_kill 0
oom_group_kill 0
```

```text
# docker stats 只读快照（合成）
CONTAINER ID   NAME        CPU %     MEM USAGE / LIMIT    MEM %   NET I/O     BLOCK I/O   PIDS
<ID_SHORT>     fuzz-<ID>   198.20%   1.21GiB / 2GiB       60.50%  0B / 0B     45MB / 12MB 37
```

```text
# 崩溃样本清单（合成）
1700000000 128 <CRASH_DIR>/<CRASH_SAMPLE>
<SHA256_HEX>  <CRASH_DIR>/<CRASH_SAMPLE>
```

```text
# 最小化输出（合成）
[*] Test case saved to: <MIN_SAMPLE>
afl-tmin: minimized 1024 bytes to 128 bytes
```

## 失败或空结果判据

- `docker: command not found` 或 `Cannot connect to the Docker daemon`：Docker 未安装/daemon 未启动或无权限；改用 Podman 或第 5 步 `systemd-run`（需 root），不要将当前用户加入特权组来绕过管控；记录为环境未就绪。
- `docker inspect 'fuzz-<ID>'` 报 `No such container`：容器启动即失败并因 `--rm` 被删除，或使用了错的 `<ID>`；查看 `docker logs`/启动错误，改为先不加 `--rm` 并在诊断后清理。`docker run` 立即退出时常见原因：入口命令不存在、只读根缺少运行所需目录、`/tmp` 太小、挂载路径不存在、非 root 用户无权读挂载文件。
- 容器内仍能访问网络：核查是否为 `--network none` 被覆盖（`--network host` 等），或目标通过宿主机挂载的 Unix socket/挂载文件通信；`docker inspect` 应确认 `NetworkMode=none`，必要时在容器内只读执行 `ip -br addr` 复核（只应见 `lo`）。
- `CAP_DROP` 未包含 `ALL` 或 `PidsLimit` 为 `null`：说明启动参数缺失/被编排器覆盖，按本卡参数修正后重跑；不要将“未限制”误读为目标资源充足。
- `memory.events` 不存在或为空：cgroup v1 环境路径为 `memory.oom_control`/`memory.usage_in_bytes`，或容器已退出导致 cgroup 目录销毁；用 `CG` 变量打印路径，检查 `find /sys/fs/cgroup` 结果与 `docker info --format '{{.CgroupDriver}} {{.CgroupVersion}}'`，必要时在容器运行期间采集。
- `memory.events` 中 `oom_kill` 增长、fuzzer 日志出现 `ERROR: libFuzzer: out-of-memory` 或 `Killed`，容器退出码 `137`（128+9 SIGKILL）：表示触发内存上限被杀；可提高 `--memory`/`--memory-swap` 或缩减输入长度/语料，不要通过关闭宿主 OOM 策略解决。`pids-limit` 触发时常见 `fork: Resource temporarily unavailable`/`pthread_create failed`，需提高 `--pids-limit` 或减少 fuzz 并行线程。
- `afl-tmin` 报目标未插桩/崩溃未复现：目标不是 AFL 插桩构建、输入参数不是 `@@`、或崩溃本身依赖 ASLR/时序；改用对应 fuzzer 的最小化器/手动缩减并在相同环境重复复现，记录最小化失败原因，不丢弃原始崩溃样本。
- `-minimize_crash=1` 无输出或直接退出：目标不是 libFuzzer 构建，或需要 `-runs` 更大的值/语料格式不同；先核对 `-help=1` 支持的参数，仍失败则仅归档原始样本。
- 崩溃目录为空：fuzzer 可能未开启崩溃保存（缺 `-artifact_prefix`/`-o` 参数）、目录挂载只读或写满、或目标尚未产生新崩溃；核对 `docker logs`、挂载读写权限、`df -h` 与运行时长，不把空目录误判为“无崩溃”。
- `systemd-run` 报 `Failed to connect to bus`/`Access denied`：非 root 或系统总线不可用；改用容器隔离。`systemctl show` 显示 `MemoryMax=infinity` 说明属性未生效、systemd 版本不支持或命令拼写错误，按版本复核。
- 容器运行结束后 `docker inspect` 失败（使用 `--rm` 或已手动删除）：分析前保留容器或改用 `docker logs`/cgroup 归档；事后无法再核对启动参数时，以启动命令与本次日志作为证据。

## 对应事件与日志字段

- Linux cgroup v2（`<CG>` 目录）：`memory.max`（字节上限）、`memory.current`、`memory.events`（`low`、`high`、`max`、`oom`、`oom_kill`、`oom_group_kill`）、`pids.max`/`pids.current`、`cpu.max`；数值为计数器时需在批次前后各采一次做差。
- 内核与容器运行时日志（`<LOG_PATH>`）：`journalctl -k` 中 `oom-kill:constraint=CONSTRAINT_MEMCG`、`oom_memcg=/docker/<CONTAINER_ID>`、`task=<COMM>,pid=<PID>,uid=...`、`Out of memory: Killed process <PID> (<COMM>)`；`journalctl -u docker` 的容器生命周期与错误日志；Docker `events` 的 `action=oom`、`action=die`、`action=kill`、`container=<CONTAINER_ID>`、`image=<FUZZ_IMAGE>`（`docker events --format` 可输出 JSON 字段）。
- 审计日志（若配置 auditd）：`audit.log` 中 `EXECVE`（`exe`、`a0`、`a1`）、`SYSCALL`（`pid`、`uid`、`auid`、`comm`、`exe`、`key`）、`ANOM_ABEND`（`sig`、`comm`、`pid`）可关联被 fuzz 目标启动与崩溃；事件号占位 `<EVENT_ID>`，审计记录类型以实际 `ausearch -m` 查询为准。
- 崩溃样本元数据：`<CRASH_DIR>` 文件哈希清单（`manifest.sha256`）、文件大小与修改时间；AFL++/libFuzzer 控制台输出的 `unique crashes`、`Saved minimized test case` 等文本作为证据日志，不写入正式卡的真实路径或主机信息。
- 规则/检测路径占位 `<RULE_PATH>`；日志路径占位 `<LOG_PATH>`；事件号占位 `<EVENT_ID>`。

## 来源与许可

- Docker 官方文档：`docker run` 资源限制与安全选项（<https://docs.docker.com/engine/containers/resource_constraints/>、<https://docs.docker.com/reference/cli/docker/container/run/>）、`docker inspect`/`docker stats`/`docker events` CLI 参考（<https://docs.docker.com/reference/cli/docker/>）。版本：现行在线文档；取得时间：2026-12-24；许可：Docker 文档按站点条款（Apache-2.0 项目）；适用条件：Linux 宿主机与授权测试容器。
- systemd 官方手册 `systemd-run(1)`、`systemd.exec(5)`、`systemd.resource-control(5)`：<https://www.freedesktop.org/software/systemd/man/>；Linux 内核 cgroup v2 文档 `Documentation/admin-guide/cgroup-v2.rst`（`memory.events`、`memory.max`）：<https://docs.kernel.org/admin-guide/cgroup-v2.html>。版本：现行文档；取得时间：2026-12-24；许可：systemd 文档 LGPL-2.1+，内核文档 GPL-2.0；仅引用参数与字段事实。
- AFL++ 官方文档/仓库（`afl-tmin`、环境变量与目标参数）：<https://github.com/AFLplusplus/AFLplusplus>；libFuzzer 使用说明（`-artifact_prefix`、`-rss_limit_mb`、`-timeout`、`-minimize_crash`）：<https://llvm.org/docs/LibFuzzer.html>。版本：现行上游文档；取得时间：2026-12-24；许可：AFL++ 为 Apache-2.0，LLVM/libFuzzer 为 Apache-2.0 with LLVM-exception；适用条件：授权测试目标与自备语料。
- 项目补写命令与判据为 MIT 许可，见 [来源及许可说明](../参考资料/来源说明/本项目自写片段.md)；相关卡：[分析环境隔离](分析环境隔离.md)、[崩溃报告](崩溃报告.md)、[内存保护](内存保护.md)。

## 证据状态

证据状态：文档核对。Docker 资源/隔离参数、systemd 属性、cgroup v2 字段与 AFL++/libFuzzer 参数对照官方文档核对；未在真实 fuzz 容器或目标上运行，未采集 OOM/崩溃实测输出，未做资源阈值压测。上线前需在授权测试环境复跑并保存容器配置、cgroup 计数与原始日志。
