# 固件提取与识别命令卡（R-HW-01）

- 服务：本地固件镜像识别与提取 ｜ 端口：不适用 ｜ 动作：扫描签名、确认结构、按偏移提取并整理输出目录 ｜ 工具：`binwalk`、`file`、`strings`、`find` ｜ 适用系统与版本：Linux x86-64；binwalk v2.4.3；配套 unsquashfs、jefferson 等提取工具 ｜ 前提：仅处理授权获取的固件样本；在隔离工作目录写入提取产物，不执行提取出的程序 ｜ 占位符：`<FIRMWARE>`、`<OUT_DIR>`、`<EXTRACTED_IMAGE>`、`<SQUASHFS>` ｜ 证据状态：靶场实测

## 识别与扫描

`file <FIRMWARE>`
条件：需要先用系统文件类型库判断外层容器格式，或在提取前后确认结构时使用。
作用：打印容器/文件类型；本机实测带自定义头的复合镜像会被识别为 `data`，不能据此判断内部没有文件系统，需要继续用签名扫描确认。
`strings -a -n 8 <FIRMWARE> | head -50`
条件：需要在整镜像或提取片段中快速查看版本串、分区名、配置键和可读路径线索时使用。
作用：从可打印字符串中提取候选线索；本机实测可看到镜像头中的版本提示和已嵌入 SquashFS 中的部分配置文本。输出可能含敏感信息，只记录路径与脱敏结论。
`binwalk <FIRMWARE>`
条件：需要按文件签名定位嵌入式 SquashFS、JFFS2、UBI、ZIP 等镜像偏移时使用。
作用：打印十进制/十六进制偏移和描述；本机实测复合镜像在头部 64 字节处识别到 SquashFS，并在其后识别到 JFFS2，说明单一 `file` 结果不足。
`file <EXTRACTED_IMAGE>`
条件：已从大镜像按偏移切出候选片段，需要二次确认片段类型时使用。
作用：辅助确认提取切片；本机实测 SquashFS 片段显示版本、压缩方式与 inode 数，JFFS2 片段显示 `Linux jffs2 filesystem data`。

## 自动提取与整理

`binwalk -e -C <OUT_DIR> <FIRMWARE>`
条件：已确认存在可提取的嵌入镜像，且工作目录允许写入时使用；仅对授权样本运行。
作用：按签名自动提取到独立输出目录；本机实测生成按偏移命名的 `.squashfs`、`.jffs2` 文件以及 `squashfs-root` 目录；JFFS2 的自动解包依赖 jefferson，失败时可能留下空目录。
`find <OUT_DIR> -maxdepth 4 -type f | sort`
条件：提取完成后需要核对实际产出的镜像切片和文件列表时使用。
作用：列出输出目录内文件，便于确认是否只得到切片而没有解出文件系统；本机实测可同时看到 SquashFS 根目录中的配置、证书和脚本以及按偏移切出的镜像。
`binwalk -e -C <OUT_DIR> <SQUASHFS>`
条件：已经从复合镜像切出独立 SquashFS，或直接拿到 SquashFS 文件，只需解包该文件系统时使用。
作用：仅提取单一 SquashFS 到指定输出目录；本机实测可得到 `squashfs-root` 目录。输出目录应预先清空或使用新目录，避免同名提取目录互相覆盖。

## 预期输出与失败分支

- `binwalk` 只识别签名，不保证切片数据完整或文件系统可挂载；必须检查提取文件的大小、hash 和文件列表，再决定是否深入分析。`file <FIRMWARE>` 返回 `data` 时不能停止分析，应查看 `binwalk` 偏移并用 `file <EXTRACTED_IMAGE>` 复核。
- binwalk v2.4.3 中直接执行 `binwalk --version` 会把 `--version` 当输入文件并报 `General Error: Cannot open file --version`；查看版本应使用 `binwalk -h`（帮助开头显示版本）。
- 自动提取依赖外部工具：SquashFS 依赖 `unsquashfs`，JFFS2 依赖 `jefferson`；本机实测 jefferson 对自建 JFFS2 报 `Unhandled exception during jefferson Invalid attribute: hdr_crc_match`，此时输出目录中的 `jffs2-root` 可能为空，应改用兼容的 jefferson/其他 JFFS2 工具或在隔离环境手动处理，不能把空目录当作没有文件。
- 对提取出的脚本、ELF 或配置只做静态检查；不要直接在主机上执行。提取目录可能包含私钥、口令和云凭据，按最小权限保存并在完成后清理。

## 对应检测观测

- binwalk、unsquashfs、jefferson 会读取固件文件并创建输出目录；文件系统审计中可见工具进程、源文件读取和大量新文件写入。若提取目录位于共享位置，可能暴露其中的凭据或密钥。
- 识别阶段不产生网络连接；若后续在沙箱中运行提取出的程序，应单独观察其网络与进程行为，并与静态提取过程区分。

## 来源与许可

- 项目自行补写，MIT 许可；命令与输出依据 binwalk v2.4.3、GNU fileutils、binutils strings 在隔离合成固件样本上的实测整理。
- binwalk、unsquashfs、jefferson 按各自上游/发行版许可使用（以实际 LICENSE 为准）；样本仅限授权获取或自建。
