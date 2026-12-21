# 来源说明：Sliver 源码架构拆解

对应专题：[Sliver 源码架构拆解](../../../../知识库/红队与对抗/控制通道与远程任务/Sliver源码架构/README.md)（目录 `知识库/红队与对抗/控制通道与远程任务/Sliver源码架构/`）。上游 [BishopFox/sliver](https://github.com/BishopFox/sliver)，固定提交 `42770b9b4fd47f2ad988cbcab95b3d3b4eb2b819`，取得日期 2026-12-20；本说明编写日期 2026-12-21。所谓“取得日期”是执行归档克隆与复制的日期，“编写日期”是撰写本说明的日期。

## 一、已归档并复制选定文件的来源

| 上游 | 发布者 | 固定提交 | 许可 | 归档目录 | 选定范围 |
| --- | --- | --- | --- | --- | --- |
| https://github.com/BishopFox/sliver | BishopFox | `42770b9b4fd47f2ad988cbcab95b3d3b4eb2b819`（未取标签；sparse/blob-none 克隆后 FETCH_HEAD 与 shallow 均为该提交） | GPL-3.0（SPDX：`GPL-3.0-or-later`） | `知识库/红队与对抗/控制通道与远程任务/Sliver源码架构/上游原文/sliver/`（63 文件，1,469,645 字节），SHA-256 清单在该目录上一级 `SHA256SUMS.txt` | 服务端入口与核心：`server/main.go`、`server/core/{core,connnection,sessions,jobs,events}.go`、`server/handlers/{handlers,sessions,beacons}.go`、`server/rpc/{rpc,rpc-sessions,rpc-beacons,rpc-tasks,rpc-generate,rpc-c2profile,rpc-extensions,rpc-stager,rpc-wasm}.go`、`server/generate/{binaries,implants,profiles,srdi}.go`、`server/log/{log,audit}.go`、`server/encoders/shellcode/shellcode.go`；客户端：`client/main.go`、`client/console/{console,connection}.go`、`client/transport/mtls.go`、`client/command/generate/{generate,profiles}.go`、`client/command/sessions/{interactive,sessions}.go`、`client/command/extensions/extensions.go`；植入体：`implant/sliver/main.go`、`implant/sliver/runner/runner.go`、`implant/sliver/taskrunner/task.go`、`implant/sliver/handlers/*.go`、`implant/sliver/transports/{transports,session,beacon,connection}.go`、`implant/sliver/transports/{mtls/mtls,httpclient/httpclient,httpclient/gohttp,dnsclient/dnsclient,wireguard/wireguard,pivotclients/namedpipe}.go`、`implant/sliver/extension/{extension,wasm,wasm_generic}.go`；protobuf：`protobuf/sliverpb/sliver.pb.go`、`protobuf/rpcpb/services.proto`、`protobuf/rpcpb/services_grpc.pb.go`；以及 `LICENSE`、`README.md`、`go.mod`、`util/assets/garble.go` |

### 许可依据

- 上游根 `LICENSE` 为 GNU General Public License v3.0 全文（35,148 字节），与上级 `../Sliver/LICENSE` 为同一文件；本专题在 `上游原文/sliver/LICENSE` 原样保留，未改动。
- 每个归档的 Go/`.proto` 文件头部保留上游版权声明与 GPLv3 条款（“either version 3 of the License, or (at your option) any later version”），即 SPDX `GPL-3.0-or-later`。
- 上游 `README.md` 的许可徽章与正文亦指向 GPLv3；未发现其它许可文件或 SPDX 头与此冲突。许可依据同 `知识库/参考资料/来源说明/红队与对抗/控制通道与远程任务.md` 的 Sliver 节（同一提交）。
- 使用边界：`上游原文/` 为 GPLv3 原文，二次分发或衍生须遵守 GPLv3；专题内的中文注释与文档为本库自行整理（AGENTS.md：原创文字 MIT），引用原文处逐处标注路径与行号。

## 二、仅登记、未在本专题复制全文的来源

| 来源 | 说明 |
| --- | --- |
| 同提交的 Sliver 文档与 `server/c2/` 等文件 | 已归档在 `知识库/红队与对抗/控制通道与远程任务/Sliver/`（81 个文件，commit 同上，含 `LICENSE`、`docs/sliver-docs/pages/docs/md/` 45 篇、`tutorials/md/` 7 篇、`protobuf/sliverpb/sliver.proto`、`protobuf/commonpb/common.proto`、`protobuf/dnspb/dns.proto`、`server/c2/*.go`、`server/configs/*.go`、`server/transport/mtls.go`、`server/encoders/encoders.go`、`client/assets/c2profiles.go`、`client/constants/constants.go` 等）。本专题不重复复制，正文中以 `../Sliver/...` 相对链接引用。 |
| 上游 `vendor/` 目录 | 未复制；仅用于确认仓库中 `quic` 字符串只出现在第三方依赖内，不构成 Sliver 的 QUIC 传输实现。 |
| 上游其它源码（未选入的 `server/`、`client/`、`implant/` 其余文件） | 与专题主题（服务端入口、任务模型、传输、生成、扩展、审计）关系较远，未复制；如需查阅可在固定提交下按路径取得。 |

## 三、取得方式与校验

- 克隆：`git clone --depth 1 --filter=blob:none --sparse`（经代理 `http://127.0.0.1:17897`），克隆目录 `work/redteam/f1-sliver/tmp/sliver`；确认 `.git/FETCH_HEAD` 与 `.git/shallow` 指向 `42770b9b4fd47f2ad988cbcab95b3d3b4eb2b819`。
- 取文件：`git -C <clone> show <commit>:<path>` 逐个导出原始字节（保持 LF、无 BOM），复制到 `上游原文/sliver/` 对应路径。没有修改原文。
- 统计：`上游原文/sliver/` 共 63 个文件、1,469,645 字节；最大文件为 `sliver/protobuf/sliverpb/sliver.pb.go`（398,897 字节）、`sliver/protobuf/rpcpb/services_grpc.pb.go`（340,282 字节）、`sliver/client/command/generate/generate.go`（63,830 字节）。
- 校验：`上游原文/SHA256SUMS.txt` 63 条（路径相对 `上游原文/`），用 Python `hashlib.sha256` 复验：63/63 一致，0 不一致，无未登记文件。命令形式：在 `上游原文/` 下逐行 `sha256sum -c SHA256SUMS.txt`（Windows 下可用 Python 等值实现）。
- 临时目录：`work/redteam/f1-sliver/tmp`（克隆、`stage/` 选定文件、`tree.txt` 等）在专题交付后删除；交付后不依赖 `work/` 路径，文档中不使用 `work/` 链接。
- 单文件体量：专题总量远小于 30 MB，单文件最大 < 400 KB，均满足单文件 ≤ 5 MB 的要求。

## 四、未执行声明与使用边界

- 本专题全部结论来自静态阅读与文本比对：**未编译** sliver-server、sliver-client 或任何植入体，**未运行** listener、stager、扩展或任何二进制，**未在实机或实验室验证**任何检测规则。
- 文档中关于“生成物会包含什么”“网络流量会呈现什么”的表述由源码推断，属未验证的推断，不是实测结果。
- 内容用于授权的红队演练、检测工程与防御学习；不提供可执行文件，不指导未授权入侵。

## 五、已知缺口

1. **无 QUIC 传输实现**：上游该提交的仓库中 `quic` 仅出现在 `vendor/`；专题未对 QUIC 做任何源码拆解或检测建议。任务要求中提到的 `quic` 传输在源码中不存在，已在专题 README 与 `上游原文/README.md` 写明。
2. **未归档的依赖性文件**：`server/c2/*.go`、`server/configs/*.go`、`server/transport/mtls.go`、`server/encoders/encoders.go` 等依赖既有 `../Sliver/` 归档；本专题只引用未复制。如上级目录变动，相关链接需同步更新。
3. **行号时效**：正文与注释的行号仅对该固定提交成立，上游后续提交可能移动行号。
4. **未执行带来的不确定项**：HTTP 编码器随机化、profile 头概率发送、DNS/WireGuard 的实际包形态等只有源码依据，没有抓包样例。
5. **未取标签**：上游该提交未对应发布标签，归档只记 commit；如后续确认对应版本号应补记为“待核实”。
6. **父级 README 未修改**：按任务边界，未改动 `知识库/红队与对抗/控制通道与远程任务/README.md` 与 `RED-HANDOFF.md`，本专题的入口链接尚未加入父级 README（待后续统一登记）。
