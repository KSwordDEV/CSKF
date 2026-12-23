# Ghidra 无界面反编译命令卡（R-CTF-11）

- 服务：本地 Ghidra 无头分析与反编译文本导出 ｜ 端口：不适用 ｜ 动作：创建项目目录、导入 ELF、运行反编译脚本并删除临时项目 ｜ 工具：`analyzeHeadless`、GhidraScript 脚本 ｜ 适用系统与版本：Linux x86-64；Ghidra 随发行版安装、Java 25、自定义 `DecompileToFile.java` ｜ 前提：Ghidra 安装目录可访问；项目目录预先存在；脚本已放入 `-scriptPath` 目录；仅分析授权样本 ｜ 占位符：`<PROJECT_DIR>`、`<PROJECT_NAME>`、`<BINARY>`、`<SCRIPT_DIR>` ｜ 证据状态：靶场实测

## 项目准备与无头导入

`mkdir -p <PROJECT_DIR>`
条件：第一次运行 `analyzeHeadless` 前需要准备项目目录时使用；本机不创建缺失目录会导致分析器报错。
作用：创建 Ghidra 项目目录；本机实测未先创建时 `analyzeHeadless` 报 `Directory not found`，创建后可继续导入。
`/usr/share/ghidra/support/analyzeHeadless <PROJECT_DIR> <PROJECT_NAME> -import <BINARY> -scriptPath <SCRIPT_DIR> -postScript DecompileToFile.java -deleteProject`
条件：已经准备好反编译脚本，需要对单个 ELF 自动分析并在结束后清理临时项目时使用。
作用：无界面导入样本、执行 `DecompileToFile.java` 并把结果打印到标准输出；本机实测输出 `=== win ===` 与 `=== main ===`，其中 `win` 显示 `puts("[+] win reached")`，`main` 显示 `strcpy(local_48, ...)`。

## 反编译脚本要点

下列脚本使用 Ghidra 的 `DecompInterface` 对 `main` 与 `win` 函数反编译并输出 C 文本；将其保存为 `<SCRIPT_DIR>/DecompileToFile.java` 后由上面的 `-postScript` 调用：

```java
import ghidra.app.script.GhidraScript;
import ghidra.app.decompiler.DecompInterface;
import ghidra.app.decompiler.DecompileResults;
import ghidra.program.model.listing.Function;

public class DecompileToFile extends GhidraScript {
    public void run() throws Exception {
        DecompInterface ifc = new DecompInterface();
        ifc.openProgram(currentProgram);
        for (Function f : currentProgram.getFunctionManager().getFunctions(true)) {
            if (f.getName().equals("main") || f.getName().equals("win")) {
                DecompileResults res = ifc.decompileFunction(f, 30, monitor);
                println("=== " + f.getName() + " ===");
                println(res.getDecompiledFunction().getC());
            }
        }
    }
}
```

`/usr/share/ghidra/support/analyzeHeadless <PROJECT_DIR> <PROJECT_NAME> -process <PROJECT_NAME> -scriptPath <SCRIPT_DIR> -postScript DecompileToFile.java`
条件：项目已经导入并保留、只需要重新运行脚本而不重复导入时使用；本机以单次 `-import ... -deleteProject` 流程验证，`-process` 复用项目属于文档核对。
作用：打开已有项目中的程序并执行同一反编译脚本，适合调整过滤函数或输出格式时反复迭代。

## 预期输出与失败分支

- 成功时标准输出依次出现 `=== win ===`、`=== main ===` 和 C 伪代码；本机实测 `main` 中能看到参数 `argv[1]` 传给 `strcpy`，`win` 调用 `puts`。分析日志中还会出现导入、分析任务和脚本执行信息。
- 没有先创建 `<PROJECT_DIR>` 会报 `ERROR Abort due to Headless analyzer error: Directory not found: <PROJECT_DIR>`；这是路径问题，不是 Ghidra 缺少 Java 或样本损坏。Ghidra 安装目录在不同系统可能是 `/opt/ghidra` 或解压目录下的 `support/analyzeHeadless`，应替换为实际路径。
- 脚本未在 `-scriptPath` 中找到时日志会提示找不到脚本或 `No such script`；脚本编译依赖 Ghidra API，需使用与安装版本匹配的 `ghidra.app.*` 包。内置脚本目录中未找到名为 `DecompileFunction.java` 的通用脚本，本机使用了自定义 `DecompileToFile.java`。
- `-deleteProject` 会删除本次项目以保持临时目录干净；若仍需在图形界面打开结果，应去掉该参数并检查 `<PROJECT_DIR>` 中的项目文件。样本架构未安装对应 Ghidra processor 时会导入失败或无法反汇编，需安装/启用对应架构支持。
- Java 版本不满足 Ghidra 要求、无 `DISPLAY` 环境或权限不足时，日志会给出 JVM/启动错误；无界面模式需要可用的 JDK 和足够的分析内存，不应仅凭退出码为 0 判断反编译成功。

## 对应检测观测

- `analyzeHeadless` 启动 Java 进程并读写 `<PROJECT_DIR>` 下的项目文件，会创建临时目录和 Ghidra 日志；文件系统审计可看到项目导入、脚本执行与删除记录。
- 静态无头分析不会执行样本代码，也不会产生样本的网络流量；若 Ghidra 启用了符号服务器或外部脚本下载，可能产生网络访问，本机未配置此类外部依赖。
- 输出包含样本函数名、地址和伪代码，属于分析产物；在共享环境中应把项目目录和导出文本按授权范围隔离并清理临时文件。

## 来源与许可

- 项目自行补写，MIT 许可；命令依据 Ghidra 无头分析器（随发行版安装）和 Java 25 在隔离样本上的实测结果整理，`-process` 复用分支依据 Ghidra headless 参数文档核对。
- Ghidra 为 Apache-2.0 许可，示例脚本为本项目自写；实际安装路径、JDK 版本和处理器模块随发行版变化。
