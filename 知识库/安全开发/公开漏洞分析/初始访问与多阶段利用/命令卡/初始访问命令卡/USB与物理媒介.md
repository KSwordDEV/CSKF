# USB 与物理媒介演练（R-IA-09）

- 服务：USB/可移动介质与本地磁盘镜像的安全演练检查 ｜ 端口：不适用（本地卷、镜像文件与注册表策略） ｜ 动作：枚举卷与盘符、检查 AutoRun 策略、构造/识别 VHD/VHDX/ISO 镜像、验证 subst 与 Mount-DiskImage 分支并记录物理媒介限制 ｜ 工具：Windows PowerShell 5.1、subst、fsutil、qemu-img 11.1.2、genisoimage 1.1.11、file、7z ｜ 适用系统与版本：Windows 10 Pro 19045（PowerShell 5.1）与 WSL2 Kali GNU/Linux Rolling ｜ 前提：仅使用自有测试目录和隔离镜像；物理 USB/BadUSB 需单独硬件与书面授权；挂载镜像需要管理员权限；AutoRun 行为由主机策略决定 ｜ 占位符：`<DRIVE_LETTER>`、`<SOURCE_DIR>`、`<DISK_IMAGE>`、`<VHDX_FILE>`、`<ISO_FILE>`、`<VOLUME_ID>`、`<MARKER>` ｜ 证据状态：靶场实测

## 卷、盘符与 AutoRun 策略

`Get-Volume | Select-Object DriveLetter,FileSystemType,DriveType,Size | Format-Table -AutoSize`
条件：需要在测试机上枚举卷、文件系统与驱动器类型作为物理介质演练基线时使用；只读查询，不格式化或修改卷。
作用：本机返回多个 NTFS Fixed 卷及其容量，部分系统卷的 `DriveLetter` 为空；输出可用于确认当前是否存在可移动卷，但不能仅凭 `DriveType` 判断设备是否已被授权接入。
`subst <DRIVE_LETTER>: <SOURCE_DIR>; fsutil fsinfo drivetype <DRIVE_LETTER>:; Get-ChildItem -LiteralPath '<DRIVE_LETTER>:\' -Force; subst <DRIVE_LETTER>: /D`
条件：需要验证盘符映射、根目录枚举与 AutoRun 文件静态检查时使用；`<DRIVE_LETTER>` 选未占用盘符，`<SOURCE_DIR>` 为隔离目录，结束后必须 `/D` 删除映射。
作用：本机创建映射盘后 `fsutil fsinfo drivetype` 报告 `Fixed Drive`，可列出 `autorun.inf` 与 README 文件；subst 盘不是可移动介质，不能用来模拟真实 USB 的插入事件、驱动器类型或自动播放行为。
`reg query "HKCU\Software\Microsoft\Windows\CurrentVersion\Policies\Explorer" /v NoDriveTypeAutoRun; reg query "HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\Explorer" /v NoDriveTypeAutoRun`
条件：需要核对当前用户与机器级 AutoRun 策略值时使用；只读查询，不修改注册表，测试前记录原值以便对照。
作用：本机 HKCU 查询返回 `NoDriveTypeAutoRun` 为 `0x91`，HKLM 分支返回找不到指定注册表项或值；`0x91` 表示禁用多种驱动器类型的自动运行，不同策略位置与 GPO 会覆盖或补充，需结合 `gpresult` 与终端管理策略判断。
``Set-Content -LiteralPath (Join-Path '<SOURCE_DIR>' 'autorun.inf') -Value "[AutoRun]`r`nopen=README.TXT`r`n" -Encoding Ascii; Get-ChildItem -LiteralPath '<SOURCE_DIR>' -Force``
条件：需要在隔离介质目录构造最小 AutoRun 文件并核对文件布局时使用；只写入自有测试目录，不插入未知 USB。
作用：本机在隔离目录创建 `autorun.inf` 并列出根目录文件；Windows 10/11 默认限制可移动驱动器 AutoRun，且本机策略值已禁用多种类型，因此文件存在不等于会自动执行，检测上应同时观察策略与用户手动运行行为。

## 镜像与只读媒介检查

`qemu-img create -f vpc <DISK_IMAGE> 4M; qemu-img info <DISK_IMAGE>; file <DISK_IMAGE>`
条件：需要生成 VHD 镜像样本并确认格式、虚拟大小与文件类型时使用；`<DISK_IMAGE>` 使用 `.vhd` 扩展名，文件位于隔离目录。
作用：本机生成后 `qemu-img info` 显示 `vpc` 格式、虚拟大小与簇大小，`file` 识别为 Microsoft Disk Image；raw 或空镜像可能只显示 `data`，因此格式识别应同时看 `qemu-img info`、文件头与扩展名。
`qemu-img create -f vhdx <VHDX_FILE> 4M; qemu-img info <VHDX_FILE>; file <VHDX_FILE>`
条件：需要生成 VHDX 样本并比较不同虚拟磁盘格式时使用；`<VHDX_FILE>` 使用 `.vhdx` 扩展名，避免与 VHD 样本混用路径。
作用：本机生成后 `qemu-img info` 显示 `vhdx`，`file` 识别为 Microsoft Disk Image eXtended；VHDX 与 VHD 的头部和块分配不同，离线提取前应先确认实际格式和大小。
`genisoimage -quiet -o <ISO_FILE> -V <VOLUME_ID> <SOURCE_DIR>; file <ISO_FILE>; 7z l <ISO_FILE>; strings -a <ISO_FILE> | grep <MARKER>`
条件：需要制作或检查只读 ISO 媒介样本时使用；`<ISO_FILE>` 为隔离输出文件，`<VOLUME_ID>` 为卷标，`<SOURCE_DIR>` 仅含测试文本。
作用：本机生成 ISO 9660 镜像后 `file` 与 `7z l` 能识别并列出内部文件，`strings` 能定位测试标记；ISO 可作为只读介质镜像分析，但不要直接执行其中的脚本或程序。
`Mount-DiskImage -ImagePath '<DISK_IMAGE>' -NoDriveLetter`
条件：需要在测试机挂载 VHD/VHDX 做只读检查时使用；需要管理员权限、虚拟磁盘驱动与主机策略允许，并应在挂载前记录哈希。
作用：本机非管理员环境调用返回 `A required privilege is not held by the client`，未执行挂载；高权限测试中应配合 `Dismount-DiskImage` 卸载，避免镜像内文件影响宿主机。
`Get-Disk | Select-Object Number,Size,PartitionStyle`
条件：需要在挂载/接入物理或虚拟磁盘前记录本机磁盘基线时使用；只读查询，不执行初始化、分区或清理。
作用：本机返回本地磁盘编号与容量信息；物理 USB/BadUSB 演练应在独立硬件与授权窗口内对比接入前后的磁盘、卷、驱动和事件日志变化，不能把 subst 盘或普通文件当作真实物理设备。

## 预期输出与失败分支

- 本机实测覆盖：`Get-Volume` 与 `Get-Disk` 枚举本地卷/磁盘；subst 盘符映射、`fsutil fsinfo drivetype` 显示 Fixed Drive、根目录枚举和 `/D` 清理；HKCU `NoDriveTypeAutoRun=0x91` 与 HKLM 分支缺失；隔离目录创建 `autorun.inf` 并列出文件；qemu-img 生成 VPC/VHDX 并用 `file` 区分；genisoimage 生成 ISO 并被 `file`/`7z`/`strings` 检查；非管理员 `Mount-DiskImage` 失败。
- 本机未执行真实 USB 插入、BadUSB/HID 模拟或物理只读开关测试；这些动作需要专用硬件、受控终端和书面授权，观测点包括 USB 设备接入事件、驱动加载、卷挂载与用户执行行为。
- 常见失败包括：subst 映射盘被识别为 Fixed Drive，不能模拟可移动设备；`Mount-DiskImage` 缺少管理员权限；ISO/VHD 文件无法挂载时可能缺少文件系统或权限；`Get-Volume` 对无盘符系统卷返回空 `DriveLetter`；`NoDriveTypeAutoRun` 在用户/机器/GPO 多位置取值不同。
- 物理媒介清理与恢复应先备份、卸载镜像、删除映射盘并核对没有残留进程或驱动；不要把测试用镜像、盘符映射或注册表查询结果留作持久状态。

## 对应检测观测

- 终端侧关注 USB 设备接入/拔出事件、磁盘与卷创建、`mountvol`/`Mount-DiskImage` 相关事件、AutoRun 策略变更、来自可移动介质的进程启动与脚本宿主行为。
- Windows 事件日志可关注系统日志中的存储/驱动事件、应用兼容性或 PowerShell/脚本宿主事件、Sysmon 的设备/文件/进程事件；应以实际采集配置与授权窗口对照，不把本机只读枚举当作攻击痕迹。
- 网络/终端管理侧可关注 USB 外设控制策略、设备白名单、BitLocker/可移动驱动器加密策略与 EDR 外设告警；物理演练的所有操作要保留时间、设备标识和操作人记录。
- 本机测试只在隔离目录创建文件与虚拟盘符，不接入真实 USB；若出现未知设备接入、服务安装或持久化写入，应立即停止演练并检查来源。

## 来源与许可

- 项目自行补写，MIT 许可；在 Windows 10 Pro 19045（PowerShell 5.1）与 WSL2 Kali GNU/Linux Rolling 隔离环境中，使用 PowerShell、subst、fsutil、qemu-img 11.1.2、genisoimage 1.1.11、file、7z 与 strings 完成本地验证，未接入真实 USB 或 BadUSB 硬件。
- Windows 卷、AutoRun 策略、VHD/VHDX、ISO 9660 与工具行为参考 Microsoft 官方文档、QEMU qemu-img 手册、genisoimage 与 p7zip 文档；工具按各自许可使用。
- 卡片不包含真实设备序列号、真实主机、真实凭据或测试夹具字面值；盘符、目录、镜像路径、卷标与标记均以占位符表示。
