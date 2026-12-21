# PFX/P12 与 Java Keystore（R-CRY-21）

- 适用系统与版本：Linux/macOS/Windows；实测 OpenSSL 3.6.5、keytool（JDK，Kali Rolling 2026.3）。
- 前提：只处理自有或授权导出的 keystore；口令不要写进仓库。
- 占位符：`<PFX>`、`<PASS>`、`<ALIAS>`、`<JKS>`。
- 证据状态：靶场实测（`work/redteam/lab-20261223/raw3.txt` 第 2–17 行）。

## 从 PEM 导出 PKCS#12

```bash
# -export 打包证书+私钥+CA；-name 指定 alias；-inkey 指定私钥；-certfile 附带 CA 链
openssl pkcs12 -export -in srv.pem -inkey srv.key -certfile ca.pem -name "lab-srv" -out <PFX>
# 查看包信息（MAC 算法与迭代次数），不需要解密
openssl pkcs12 -in <PFX> -info -noout
```

实测 `-info -noout` 输出：

```text
MAC: sha256, Iteration 2048
MAC length: 32, salt length: 16
```

## 解出 PEM 内容

```bash
# -nodes 不加密输出私钥；输出包含 bag attributes、证书与私钥
openssl pkcs12 -in <PFX> -nodes -out srv.p12.pem
# 数一数 START 块：证书与私钥各一个，至少 2 个
grep -c 'BEGIN' srv.p12.pem
```

实测解出 3 个 BEGIN 块（证书、CA、私钥）。口令错误时实测输出 `Mac verify error: invalid password?`。

## keytool 导入与查看 Java Keystore

```bash
# 用 keytool 把 CA 证书导入 PKCS12 类型仓库；-storetype PKCS12 统一成 PKCS12 格式
keytool -importcert -noprompt -alias <ALIAS> -file ca.pem -keystore <JKS> -storetype PKCS12 -storepass '<PASS>'
# -list 查看条目、别名与指纹
keytool -list -v -keystore <JKS> -storepass '<PASS>'
```

实测：`Certificate was added to keystore`；`-list` 输出 `Keystore type: PKCS12`、`lab-ca, Dec 21, 2026, trustedCertEntry` 与 SHA-256 指纹；口令错时报 `java.io.IOException: keystore password was incorrect`。

注意：keytool 在通路无权限写 `/dev/null` 时可能提示 `Keystore file exists, but is empty: /dev/null`（实测出现过），换一个真实输出路径即可。

## 失败输出与下一分支

- `Mac verify error: invalid password?`：p12 口令错；若忘记口令，离线爆破工具为 `p12john`/hashcat 对应模式，需授权。
- `keystore password was incorrect`：keytool 的 `-storepass` 不对。
- `keytool error: ... Certificate already exists`：同 alias 已存在，改 alias 或先 `-delete`。

## 对应检测观测

- 批量 `pkcs12 -nodes` 与 `keytool -list` 读取证书私钥属敏感操作；重点观测 keystore 文件被复制到临时目录或外传。

## 来源与许可

- OpenSSL 3.6.5 与 JDK keytool 在 Kali Rolling 2026.3 实测；许可按各自上游（OpenSSL Apache-2.0，OpenJDK GPLv2+CE）。
