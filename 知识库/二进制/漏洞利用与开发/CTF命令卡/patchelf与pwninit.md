# patchelf 与 pwninit 运行环境准备命令卡（R-CTF-06）

- 服务：本地 ELF 动态链接环境准备 ｜ 端口：不适用 ｜ 动作：读取解释器、修改副本 RPATH、准备匹配的 libc/ld 并生成利用脚本 ｜ 工具：`patchelf`、`pwninit`、`ldd` ｜ 适用系统与版本：Linux x86-64；patchelf 0.19.3、pwninit 上游当前版本（本机下载副本异常，未执行） ｜ 前提：目标 ELF 可读；修改的是副本并保留原件；目标 libc 与 ld 架构相符 ｜ 占位符：`<BINARY>`、`<COPY_BINARY>`、`<LIBC>`、`<LD>`、`<LIB_DIR>`、`<PROJECT_DIR>`、`<PID>` ｜ 证据状态：靶场实测

## patchelf 检查与修改

`patchelf --print-interpreter <BINARY>`
条件：需要确认 ELF 的 PT_INTERP 指向哪个动态链接器，以判断是否与目标 libc 匹配时使用。
作用：打印解释器路径；本机实测示例返回 `/lib64/ld-linux-x86-64.so.2`。
`patchelf --set-rpath <LIB_DIR> <COPY_BINARY>`
条件：需要把目标 libc 所在目录加入副本的 RPATH 时使用；操作对象应是副本而不是原始样本。
作用：修改副本的 RPATH；本机实测设置指定目录后，副本的运行时库搜索路径随之更改。
`patchelf --print-rpath <COPY_BINARY>`
条件：完成 `--set-rpath` 后需要确认运行时库搜索路径时使用。
作用：打印当前 RPATH，便于与 `ldd`/运行结果交叉检查；本机实测返回设置的目标库目录。
`patchelf --set-interpreter <LD> <COPY_BINARY>`
条件：目标环境提供的动态链接器路径与当前 ELF 解释器不同，且需要让副本使用指定 ld 时使用；本机未单独执行该修改分支，属于文档核对。
作用：替换副本的 PT_INTERP 为 `<LD>`；执行前应确认 `<LD>` 与 ELF 架构和 glibc 版本匹配，并保留原始副本以便回滚。

## pwninit 与运行核对

`pwninit --bin <BINARY> --libc <LIBC> --ld <LD>`
条件：已从上游获取可执行的 pwninit，且在工作目录中提供目标 libc/ld，需要自动准备运行环境并生成脚本模板时使用；本机下载的发布二进制缺少节头且无输出，该命令为文档核对。
作用：在项目目录中复制并重命名匹配的 libc/ld，修改二进制副本的解释器/RPATH，并生成基础利用脚本；使用前先运行 `pwninit --help` 或从源码构建核对版本参数。
`ldd <COPY_BINARY>`
条件：完成 patchelf 或 pwninit 处理后需要确认副本实际解析到的 libc 路径时使用。
作用：列出动态链接器最终解析的库；若仍显示系统 libc，检查 RPATH、`LD_LIBRARY_PATH`、`NEEDED` 名称以及 `--set-interpreter` 后的运行结果。本机对 patchelf 修改结果以 `--print-rpath`/`--print-interpreter` 核对，`ldd` 属于补充检查。

## 预期输出与失败分支

- `patchelf --print-interpreter` 输出如 `/lib64/ld-linux-x86-64.so.2`；`--print-rpath` 未设置时为空，设置后应返回所传入目录。若路径拼写错误或包含未解析符号，运行副本时会报 `No such file or directory` 或 `error while loading shared libraries`。
- `--set-rpath` 只改变搜索路径，不会自动替换 `DT_NEEDED` 中的 soname；libc 文件名与依赖名不一致时还需处理符号链接或使用 `--replace-needed`，后者本机未验证。
- 修改解释器前要确认 `/lib64/ld-linux...` 与目标 libc 同源；混用 ld 和 libc 可能出现 `version 'GLIBC_...' not found`、`symbol lookup error` 或启动即崩溃。不要覆盖原始二进制，使用 `cp <BINARY> <COPY_BINARY>` 后再修改。
- pwninit 本地发布下载文件在本机解析失败（ELF 节头缺失、运行无输出），不能据此认为 pwninit 不存在或参数错误；应从上游源码安装或在可验证环境运行 `pwninit --help` 后再使用，本机没有将 pwninit 分支计入实测。
- `patchelf` 报 `not an ELF executable`、`cannot find section` 时，确认输入的架构和文件是否被截断；静态链接 ELF 没有动态解释器，`--print-interpreter` 会报错。

## 对应检测观测

- patchelf/pwninit 对二进制副本进行写入，会改变文件 hash、段头和 RPATH/INTERP；文件完整性监控或发布审计可观测到 ELF 修改时间与内容变化。
- 运行修改后的副本会从自定义 RPATH 目录加载 `libc.so.6`/`ld-linux`，可通过 `/proc/<PID>/maps`、auditd 的 `execve` 与文件打开记录关联；这是本地环境准备行为，不应直接等同于远程攻击。
- pwninit 若生成或运行利用脚本，会产生本地文件创建和解释器启动记录；在受限环境中验证时应先备份原件并限定目录权限。

## 来源与许可

- 项目自行补写，MIT 许可；patchelf 命令依据 patchelf 0.19.3 在隔离样本副本上的实测结果整理，pwninit 分支依据上游 README 与帮助参数核对并标注为文档核对。
- patchelf 为 GPL-3.0-or-later，pwninit 以仓库许可证为准；修改二进制前应遵守样本所在环境的授权约束。
