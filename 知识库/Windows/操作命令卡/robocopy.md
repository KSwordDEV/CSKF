# robocopy 与复制（R-WTOOL-13）

- 适用系统与版本：Windows 10/11（内置 robocopy）；实测 Windows 10 专业工作站版 10.0.19045。
- 前提：源/目标目录都有相应权限。
- 占位符：`<SRC>`、`<DST>`、`<OUT>`。
- 证据状态：靶场实测（宿主机 Windows 10 专业工作站版 19045；`work/redteam/lab-20261231/raw/run1b.txt` 等）。 `run2.txt:421-466`。

## 镜像与日志

```powershell
# 把源目录复制到目标（不删目标多余文件；镜像要在确认后加 /MIR）
robocopy <SRC> <DST> /E /COPY:DAT /R:2 /W:2 /NP /LOG:<OUT>\robocopy.log
# 只列出将复制的文件，不动盘
robocopy <SRC> <DST> /E /L /NJH /NJS /NDL
```

实测（`run2.txt:444-466`）：实际把 `raw` 目录复制到 `rbcopy`，输出 197 行，逐条 `New File  64  <路径>`。`/E` 递归含空目录；`/COPY:DAT` 只带数据/属性/时间；`/NP` 不打进度百分比；`/LOG:` 写日志文件。`/MIR` 会删除目标端多出的文件，验证阶段不要裸用。

## 失败输出与下一分支

- 末尾退出码 1/2/3 不是失败 → robocopy 返回位掩码（1=有文件复制、2=有额外文件、3=两者），只有 ≥8 才是错误；用 `$LASTEXITCODE` 判。
- 中文路径/长路径报错 → 开长路径支持或 `\\?\<路径>` 前缀。
- 复制后时间不对 → 加上 `/DCOPY:T` 或确认 `/COPY` 包含 `T`。
- 需要权限保留 → `/COPYALL` 或 `/SEC`（含 ACL），但目标文件系统要支持。

## 对应检测观测

- 大目录复制会有大量文件读取/写入，结合文件创建与访问事件可观察；`/MIR` 的删除操作也会留下记录。
- 应急时用 robocopy 导出证据/日志是常规操作，不是恶意；但要注意别把日志目录也一起复制走覆盖原卷。

## 来源与许可

- Microsoft robocopy 参考；本机实测 `run2.txt:421-466`。
- 项目自行补写，许可 MIT。
