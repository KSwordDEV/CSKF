# 拆解注释：生成器与 Stage 构建

对应主文 [机制与源码拆解.md](../机制与源码拆解.md) 第五节与第六节。行号相对 `上游原文/sliver/`（提交 `42770b9b4fd47f2ad988cbcab95b3d3b4eb2b819`），“中文注”为自行补写。

## 1. 两个入口，同一套配置推导

服务端生成有两条 gRPC 路径，结构几乎一样：

- `Generate`（`server/rpc/rpc-generate.go:61-157`）：完整植入体。若 `req.Config.ID` 非空则 `db.ImplantConfigByID` 复用旧配置；否则由 `models.IsC2Enabled` 把 `IncludeMTLS`/`IncludeWG`/`IncludeHTTP`/`IncludeDNS`/`IncludeNamePipe`/`IncludeTCP` 推导出来（`:88-93`）；`Exports` 为空默认 `[]string{"StartW"}`；`generate.GenerateConfig` 落成 `clientpb.ImplantConfig`；再 `LoadHTTPC2ConfigByName` 取 HTTP C2 profile；按 `Format` 四个分支生成；最后 `generate.ImplantBuildSave`（`:137`）并把 `ImplantName`/`ImplantBuildID` 回给客户端。
- `GenerateStage`（`:1086-1202`）：给已有构建套一层变换（压缩、加密、长度前缀），输出“stager 可用的 stage 字节”。它不重新编译，而是读已有构建再加工。

```go
// server/rpc/rpc-generate.go:1090-1110（节选，中文注：名字与校验的一个小 bug）
profile, err := db.ImplantProfileByName(req.Profile)
...
name := req.Name
if name == "" {
	name = codenames.GetCodename()
} else if err := util.AllowedName(name); err != nil {   // :1096 注意：校验的是已有值 name
	...
}
```

`util.AllowedName` 校验的是上面那行的 `name`，而在 `req.Name == ""` 分支里 `name` 已被换成随机代号，分支判断结束后才在 `else` 里赋值——也就是**用户传入的非空名字实际上没有经过校验**。这处代码本身不影响执行，但说明“名称过滤”在这条路径上不可依赖；对检测方而言，stage 的文件名不是可信的命名约束。

## 2. `GenerateConfig` 与格式分支

`generate.GenerateConfig`（定义在 `server/generate/binaries.go:1166` 起）把请求里的字段整理成生成配置：目标 OS/架构、`goConfig`、各种 C2 开关、`Canary`、`Debug`、`Garble` 等。之后的 `Format` 分支决定调用哪个构建函数：

| `Format` | 构建函数 | 归档文件 |
| --- | --- | --- |
| `SERVICE` / `EXECUTABLE` | `SliverExecutable`（`binaries.go:788`） | `server/generate/binaries.go` |
| `SHARED_LIB` | `SliverSharedLibrary`（`:605`） | 同上 |
| `GO_ARCHIVE` | `SliverArchive`（`:713`） | 同上 |
| `SHELLCODE` | `SliverShellcode`（`:349`；linux `:361`、darwin `:451`、windows `:541`） | 同上 |

其他值走 `status.Error(codes.InvalidArgument, "invalid output format: %s")`（`server/rpc/rpc-generate.go`，`GenerateStage` 的 default 分支）。四个函数都落在 `renderSliverGoCode`（`binaries.go:842-1076`）这个公共函数上，差别只在如何把编译产物包成目标格式。

## 3. `renderSliverGoCode`：源码模板化、目录、重命名

```go
// server/generate/binaries.go:842-1076（要点摘录，中文注）
// 1) gogo.ValidCompilerTargets(GOOS, GOARCH)           校验交叉编译目标
// 2) models.RandomizeImplantConfig(pbC2Implant, GOOS, GOARCH)  随机化 profile 字段
// 3) 目录结构 ~/.sliver/slivers/<os>/<arch>/<basename>/{bin,src}
// 4) assets.SetupGoPath(srcDir, config.IncludeDNS)      布置 GOPATH 与 DNS 资源
// 5) util.ChmodR(srcDir, 0600, 0700)                    权限收紧
// 6) fs.WalkDir(implant.FS, ...)                        内嵌源码逐个写出
//    非 .go/.c/.h 原样拷贝；main.c/main.h 只在 IsSharedLib/IsShellcode 时保留
// 7) template.New("sliver").Funcs(...).Parse(...)
//    Execute(struct{Name; Config; Build; HTTPC2ImplantConfig; Encoders})
// 8) canary 第二遍渲染：Delims("[[", "]]") + CanaryGenerator{ImplantName, ParentDomains}
// 9) renderNativeEncoderAssets / renderTrafficEncoderAssets（TrafficEncodersEnabled 时）
// 10) 写 go.mod/go.sum，复制 vendor
// 11) 非 Debug：默认 module 名 "github.com/google/gvisor"，config.GoPackage 合法时覆盖；
//     goname.RenameModule / goname.RenameImport 把 implant/sliver 改名成 runc/cgroup
```

这段函数是“静态检测最该关注的地方”之一，原因有三：

1. **模板条件在生成期就被消解**。`{{if .Config.IsSharedLib}}` 这类语句在源码里存在，但产物里看不到；用模板标记判断样本类型不可行。
2. **`main.c`/`main.h` 只在 `IsSharedLib`/`IsShellcode` 时保留**（`binaries.go` 的 WalkDir 分支）：所以植入体的 shellcode / DLL 产物必然带这两个 C 文件的名字或内容痕迹，而可执行文件产物不会。
3. **非 Debug 时的 module/import 重命名**（默认 `github.com/google/gvisor` → 模块名替换，`implant/sliver` → `runc/cgroup`）是“去特征”的一层：编译进二进制的包路径看起来像 Google 的 gVisor / runc，但源码的自有字符串（如 `env-signing-v1:`、错误消息）无法被这一步改掉。**YARA 应针对字符串常量与结构，而不是 Go 包路径。**

`template.New("sliver").Funcs(FuncMap{"GenerateUserAgent": func() string { return pbC2Implant.UserAgent }})` 把 User-Agent 从配置直接注入，是 HTTP profile 在样本里留痕的位置：同一个 profile 生成的多个植入体共享同一 UA 字符串。

## 4. Stage 的四层变换

`GenerateStage` 的顺序是固定的：

```go
// server/rpc/rpc-generate.go:1140-1200（要点摘录，中文注）
// 读 binData（已构建的产物）
if req.PrependSize {
	stage2 = prependPayloadSize(stage2)   // :1259-1264 前 4 字节 LE uint32 长度 + payload
}
if req.Compress {
	stage2 = Compress(stage2, req.Compress)
}
if req.Encrypt {
	stage2 = Encrypt(stage2, req.Encrypt, ...)
}
generate.SaveStage(build, profile.Config, stage2, stageType) // stageType 形如 "gzip - RC4 - "
```

- `prependPayloadSize`（`:1259-1264`）：4 字节小端 `uint32` 长度前缀，典型 loader 读法。
- `Compress`（`:1238-1257`）：`"zlib"` 用 `zlib.NewWriter`；`"gzip"` 用 `utilEncoders.GzipBuf`；`"deflate9"` 与回落分支用 `util.DeflateBuf`——**未知压缩值不是报错而是静默走 deflate**。
- `Encrypt`（`:1204-1236`）：RC4 与 AES 同时设置返回 `"Cannot use both RC4 and AES encryption\n"`；RC4 密钥长度 1–256，用 `util.RC4EncryptUnsafe`；AES `len%16 != 0` 返回 `"Incorrect length of AES Key\n"`，IV 为空默认 `"0000000000000000"`，IV 长度不对返回 `"Incorrect length of AES IV\n"`，之后 `util.PreludeEncrypt`。默认 IV 是固定零串——这对检测方是有利条件：若能在流量里看到 stage，AES 加密的 IV 是常量而不是随机。
- `stageType` 字符串形如 `"gzip - RC4 - "`，写进 `SaveStage` 的元数据。

一个容易误读的点：`GenerateStage` 末尾返回的 `&clientpb.Generate{File: &commonpb.File{Name: fileName, Data: fileData}}` 中 `fileData` 是**原始构建字节**，不是 `stage2`（变换后的字节只写入服务器侧存储）。所以从客户端看到的“生成结果”和 stager 实际下发的是两回事。

## 5. stalk：Stage listener 与 stager

`StartTCPStagerListener`（`server/rpc/rpc-stager.go`）在服务端起一个 TCP listener：如果传入的 `host` 不是本机网卡地址，就被改成 `"0.0.0.0"`（即监听所有地址），再 `c2.StartTCPStagerListenerJob(host, port, ProfileName, Data)`，把 listener 存进数据库并返回 `consts.StageListenerStr`。这里的 `Data` 就是上面 `GenerateStage` 出来的 stage 字节（经 base64 等编码下发）。TCP 监听端在 `../Sliver/server/c2/tcp-stager.go`（上级已归档），本专题未重复复制。

## 6. 生成侧的可观测点

| 观察面 | 证据 | 强度 |
| --- | --- | --- |
| 生成目录 `~/.sliver/slivers/<os>/<arch>/<name>/` | 模板化源码、`go.mod`、`vendor` | 高（服务端取证） |
| 模板函数 `GenerateUserAgent` 的产物 | 产物二进制里的 UA 字符串（非执行时也可见） | 中 |
| 字符串 `env-signing-v1:` | 植入体二进制 | 中（只说明来源，不说明配置） |
| `"github.com/google/gvisor"` / `runc/cgroup` | 编译路径或模块名 | 低（合法项目也用） |
| `stageType` 形如 `gzip - RC4 - ` | 服务端数据库/日志 | 高（需服务端访问） |
| 产物 `main.c`/`main.h` 痕迹 | 仅在 shared lib / shellcode 构建中出现 | 中 |

## 7. 出处

上游 BishopFox/sliver 提交 `42770b9b4fd47f2ad988cbcab95b3d3b4eb2b819`，GPL-3.0；本文为自行补写的源码注释。取得日期 2026-12-20，编写日期 2026-12-21。静态阅读，未编译未运行；构建产物未实际生成，文中“产物会出现什么”均为代码可推断的事实，未验证。
