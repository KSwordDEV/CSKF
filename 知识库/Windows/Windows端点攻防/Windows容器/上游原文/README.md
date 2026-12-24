# 上游原文：microsoft/hcsshim（HCS 容器隔离与命名空间定义）

本目录保存 Windows 容器隔离模式、宿主/容器路径与命名管道映射、网络命名空间与进程令牌字段的 HCS schema 定义原文，原文未改写、未翻译，保留上游 `LICENSE`。取得日期 2026-12-24；逐文件 SHA-256 见 [SHA256SUMS.txt](SHA256SUMS.txt)。仅静态保存与阅读，未编译或运行任何代码，未启动 Windows 容器。

## 来源

| 项目 | 来源 URL | 固定提交 | 许可 | 文件说明 |
| --- | --- | --- | --- | --- |
| `hcsshim/` | <https://github.com/microsoft/hcsshim> | `0004f18842477b9473514005ea727e3306746806` | MIT（`LICENSE`，Copyright (c) 2015 Microsoft） | `LICENSE`（许可全文），以及 `internal/hcs/schema2/` 下 6 个 HCS API 2.1/2.4 schema 文件 |

选取文件：

- `internal/hcs/schema2/container.go`：`IsolationType` 类型与 `IsolationTypeHostProcess = "HostProcess"` 常量；`Container` 结构体的 `Storage`、`MappedDirectories`、`MappedPipes`、`Networking`、`HvSocket`、`ContainerCredentialGuard`、`AssignedDevices`、`IsolationType` 字段。
- `internal/hcs/schema2/mapped_directory.go`：`MappedDirectory`（`HostPath`、`HostPathType`、`ContainerPath`、`ReadOnly`）。
- `internal/hcs/schema2/mapped_pipe.go`：`MappedPipe`（`ContainerPipeName`、`HostPath`、`HostPathType`）。
- `internal/hcs/schema2/storage.go`：`Storage`（`Layers`、`Path`、`QoS`、`PrivilegedContainerRootPath`）。
- `internal/hcs/schema2/networking.go`：`Networking`（`AllowUnqualifiedDnsQuery`、`DnsSearchList`、`NetworkSharedContainerName`、`Namespace`、`NetworkAdapters`）。
- `internal/hcs/schema2/process_parameters.go`：`ProcessParameters`（`User`、`Environment`、`RestrictedToken`、`UseExistingLogin`、`CreateStdInPipe` 等）。

## 许可说明

- 上游为 MIT 许可，与本项目自写 MIT 内容许可兼容；原文权利声明与许可不变，不把上游原文改写成项目原创。
- 选取的是 HCS API schema 定义（Go 结构体与注释），不含编译产物、二进制、vendor 目录与 >5 MB 文件；未保留 `.git` 历史。

## 取得与校验

- 取得方式：`git clone --depth 1 https://github.com/microsoft/hcsshim.git` 到 `work/20261223-orchestrator/tmp/b07/hcsshim`，按上表复制 6 个源文件 + `LICENSE`，未携带 Git 历史。
- 校验：在 `上游原文/` 目录用 PowerShell `Get-FileHash -Algorithm SHA256` 生成 `SHA256SUMS.txt`，格式 `<hash>  ./相对路径`；类 Unix 环境可用 `sha256sum -c SHA256SUMS.txt` 复验。
- 状态：仅静态摘录与阅读，无实机容器运行或逃逸验证输出。
