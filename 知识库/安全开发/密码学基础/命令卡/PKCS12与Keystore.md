# PFX/P12 与 Java Keystore（R-CRY-21）

- 服务：PKCS#12 容器与 Java Keystore（keytool） ｜ 端口：— ｜ 动作：从 PEM 导出/解包 PKCS#12、导入与查看 Java Keystore ｜ 工具：`openssl`、`keytool` ｜ 适用系统与版本：OpenSSL 3.x、keytool（JDK 17+）（Linux/macOS/Windows） ｜ 前提：只处理自有或授权导出的 keystore；口令不要写进仓库 ｜ 占位符：`<PFX>`、`<PASS>`、`<ALIAS>`、`<JKS>`、`<CERT>`、`<KEY>`、`<CA_CERT>` ｜ 证据状态：靶场实测

## 从 PEM 导出 PKCS#12

`openssl pkcs12 -export -in <CERT> -inkey <KEY> -certfile <CA_CERT> -name "<ALIAS>" -out <PFX>`
条件：已有 PEM 证书、对应私钥与 CA 链，需要打包成 PKCS#12 分发或导入 Java 时使用。
作用：`-export` 打包证书+私钥+CA，`-name` 指定 alias，`-inkey` 指定私钥，`-certfile` 附带 CA 链，`-out` 输出 p12。

`openssl pkcs12 -in <PFX> -info -noout`
条件：只查看包的 MAC 算法与迭代次数、不需要解开私钥时使用。
作用：`-info -noout` 打印 MAC 与迭代参数，不输出证书或私钥内容。

## 解出 PEM 内容

`openssl pkcs12 -in <PFX> -nodes -out <PFX>.pem`
条件：需要把 p12 内的证书与私钥取出为 PEM（例如排查或迁移）时使用；产物含明文私钥，注意保管。
作用：`-nodes` 不加密输出私钥，`-in` 指定 p12，`-out` 指定 PEM 输出。

`grep -c 'BEGIN' <PFX>.pem`
条件：解包后核对输出包含哪些 PEM 块。
作用：统计含 `BEGIN` 的行数；证书与私钥至少 2 个块，带 CA 链时通常为 3 个（叶子、CA、私钥）。

## keytool 导入与查看 Java Keystore

`keytool -importcert -noprompt -alias <ALIAS> -file <CA_CERT> -keystore <JKS> -storetype PKCS12 -storepass '<PASS>'`
条件：需要把 CA 证书作为信任条目导入 Java keystore 时使用。
作用：`-importcert -noprompt -alias` 非交互导入并指定别名，`-file` 指定证书，`-keystore` 指定仓库，`-storetype PKCS12` 统一成 PKCS12 格式，`-storepass` 提供仓库口令。

`keytool -list -v -keystore <JKS> -storepass '<PASS>'`
条件：核对仓库条目、别名、证书类型与指纹时使用。
作用：`-list -v` 打印仓库类型、条目类型、有效期与 SHA-256 指纹。

## 预期输出与失败分支

- `-info -noout` 输出 `MAC: sha256, Iteration 2048`、`MAC length: 32, salt length: 16`（具体算法与长度依 OpenSSL 默认与版本）。
- `-nodes` 解包后的 PEM 含 `Bag Attributes`、证书与私钥块；`grep -c 'BEGIN'` 输出块数，叶证+CA+私钥为 3。
- `keytool -importcert` 成功输出 `Certificate was added to keystore`；`-list` 输出 `Keystore type: PKCS12`、`trustedCertEntry` 与 SHA-256 指纹。
- `Mac verify error: invalid password?`：p12 口令错；若忘记口令，离线爆破工具为 `p12john`/hashcat 对应模式，需授权。
- `java.io.IOException: keystore password was incorrect`：keytool 的 `-storepass` 不对。
- `keytool error: ... Certificate already exists`：同 alias 已存在，改 alias 或先 `-delete`。
- keytool 在通路无权限写 `/dev/null` 时可能提示 `Keystore file exists, but is empty: /dev/null`，换一个真实输出路径即可。

## 对应检测观测

- 批量 `pkcs12 -nodes` 与 `keytool -list` 读取证书私钥属敏感操作；重点观测 keystore 文件被复制到临时目录或外传。

## 来源与许可

- 命令依据 OpenSSL 3.x 与 JDK keytool 实测；许可按各自上游（OpenSSL Apache-2.0，OpenJDK GPLv2+CE），项目补写部分按 MIT。
