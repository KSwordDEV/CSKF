# 上游原文归档说明：SavvyCAN 脚本、DBC 加载与 Fuzzing

本目录保存 [案例与复现边界.md](../案例与复现边界.md) 与 [代码卡/CAN确定性变异实验台.md](../代码卡/CAN确定性变异实验台.md) 引用的 SavvyCAN 上游源码、官方帮助文档与示例配置，按原始字节复制，未做翻译或改写。取得时间统一为 **2026-12-24**。

- 许可边界：SavvyCAN 为 MIT（附 `LICENSE` 原件）。自写的确定性变异代码卡为本库补写（MIT）；上游源码独立归档保存，不与自写脚本混编为一个文件。
- 安全提示：`examples/RLEC.js` 与 `examples/LeafPowertrainBus.dbc` 含真实 ECU 的协议交互示例（ID 重编程流程、动力域报文名）。本库仅作静态语法与风险拆解，**不在代码卡中复现这些 ID 或脚本动作**；代码卡仅使用自建玩具 ID 与 `virtual`/`vcan` 接口。
- 证据状态：`文档核对`（静态核对源码与帮助文档，未运行 SavvyCAN GUI 或向任何 CAN 接口发送报文）。

## 来源 URL、固定版本与许可

| 子目录 | 上游项目与 URL | 固定分支与提交 commit | 许可与许可文件 | 归档文件数（不含许可） |
| --- | --- | --- | --- | --- |
| `SavvyCAN/` | collin80/SavvyCAN，<https://github.com/collin80/SavvyCAN> | 分支 `master`（无近期发布 tag），commit `39045e315d5993e406ddfce0295182cb221c87f9`（2026-12-09） | MIT；`LICENSE` 原件（源仓库顶层文件名即 `LICENSE`） | 6 |

## 文件说明与对应主文档

| 归档相对路径 | 原仓库路径 | 选取内容与关键点 | 对应主文档 |
| --- | --- | --- | --- |
| `SavvyCAN/re/fuzzingwindow.cpp` | `re/fuzzingwindow.cpp` | GUI Fuzzing 实现：`FuzzingWindow` 构造连接 `QTimer`（L23–31）、`changedDataByteText` 十六进制写入位网格（L129–137，仅 Enter 触发）、`timerTriggered` 按 `spinBurst` 组帧并调用 `CANConManager::sendFrames`（L174–225）、`calcNextID` 顺序/随机 ID 选择（L233–264，`QRandomGenerator::global()->bounded` 非确定性随机）、`calcNextBitPattern` 的 Random/Sequential/Sweeping 三种 `BitSequenceType` 与 `bitGrid` 三态（0 恒 0、1 参与变异、2 恒 1、3 不存在，L267–345） | 案例与复现边界 §2、代码卡机制对照 |
| `SavvyCAN/help/fuzzingwindow.md` | `help/fuzzingwindow.md` | 官方 Fuzzing Window 帮助原文：危险性警告（L13–15）、发送间隔可低至 0 ms 与 burst 说明（L20–21）、ID 范围/过滤列表与顺序/随机选择（L23–31）、位扫描 Sequential/Sweeping/Random 及 8x8 网格颜色语义、Enter 生效安全限制（L33–40） | 案例与复现边界 §2.1、§3 |
| `SavvyCAN/scriptcontainer.cpp` | `scriptcontainer.cpp` | Qt `QJSEngine` 脚本容器：`compileScript()` 中 `scriptEngine->evaluate(scriptText, fileName)`（L58）与全局对象注入 `host`、`can`、`isotp`、`uds`（L81–88）、回调注册 `setup`/`gotCommFrame`/`gotISOTPMessage`/`gotUDSMessage`/`tick`（L90–120）；`CANScriptHelper::sendFrame`（L246–267）、`sendFDFrame` 及 CAN FD 合法长度补零说明（L269–306）、`UDSScriptHelper::sendUDS(bus, id, service, sublen, subFunc, length, dataBytes)` 参数映射（L443–470） | 案例与复现边界 §2.2 |
| `SavvyCAN/dbc/dbchandler.cpp` | `dbc/dbchandler.cpp` | `DBCFile::loadFile(QString)`（L1158 起）：只读文本打开失败返回 `false`（L1176–1182）、清空旧节点并置默认占位节点 `Vector__XXX`（L1186–1193）、逐行 `simplified()` 后分发 `BO_ `→`parseMessageLine`、`SG_ `→`parseSignalLine`、`SG_MUL_VAL_ `→`parseSignalMultiplexValueLine`（L1231–1241）及错误行收集 `msgFaults`/`sigFaults`；`DBCHandler::loadDBCFile`（本文件后部） | 案例与复现边界 §2.3 |
| `SavvyCAN/examples/RLEC.js` | `examples/RLEC.js` | 上游示例脚本：在 `setup()` 中调用 `can.setFilter(0x0, 0x0F, 0)` 并向 `0x7E0` 发送 `0x0d 1` 请求（L6–7），在 `gotCommFrame` 中解析 `0x0d` 挑战字节并做按位取反+半字节交换运算后回发（L14–38），再发送 ID 修改指令（L34–37）。用于静态拆解 JS 脚本能力与私有协议弱校验案例 | 案例与复现边界 §2.2.1、§4 |
| `SavvyCAN/examples/LeafPowertrainBus.dbc` | `examples/LeafPowertrainBus.dbc` | 上游自带 DBC 片段：节点定义 `BU_: VCM Inverter LBC Charger`（L35）、消息 `BO_ 468 Ctrl1: 8 VCM`（L36）、信号 `SG_ RequestedTorque : 23\|12@0- (1,0) [0\|0] "" Vector__XXX`（L37，Motorola `@0` 大端、有符号 `-`、12 位起始位 23）与 `SG_ SecurityByte`（L38） | 案例与复现边界 §2.3（DBC 字段拆解） |

## 排除范围与校验

- 未归档 SavvyCAN UI `.ui` 文件、图片、第三方 `libs/`、大体积 `.log` 示例日志（数百 KB）与 `ThinkCity.dbc`（约 269 KB，非必要）；`RLEC.js` 脚本内容未在实验代码卡中执行。
- `examples/RLEC.js` 中 `sublen` 参数在 `CaptureAllMsgTypes.js`（未归档，仅核对后引用）中的实参顺序差异已在主文档说明，以 `scriptcontainer.cpp` 函数签名 `sendUDS(bus, id, service, sublen, subFunc, length, dataBytes)` 为准。
- `SHA256SUMS.txt` 记录本目录除自身外全部文件（含本 `README.md` 与 `LICENSE`）的 SHA-256，每行 `<hash>  <相对路径>`（相对本目录，正斜杠分隔）。
