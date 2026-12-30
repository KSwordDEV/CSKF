# 供应链操作命令卡（R-SUP-01..12）

本目录收录 `RED-HANDOFF.md`「十七、命令卡：供应链、CI/CD 与代码审计」的 12 张命令卡。全部在本地授权靶场 `work/redteam/lab-20261235/` 上运行：Kali Rolling 2026.3（WSL2 内核 6.18.33.2-microsoft-standard-WSL2，Python 3.14.8、Node.js v24.21.0 / npm 12.0.2、go 1.27.3）；夹具为自建 npm/pip/go 项目、Dockerfile 与 deploy.yaml、测试仓库（4 个提交、2 个标签）和两份工作流文件。未访问任何外部代码仓库或镜像仓库。原始输出在 `work/redteam/lab-20261235/raw/`（本地，被 `.gitignore` 忽略）。

## 索引

| 编号 | 命令卡 | 内容 | 证据状态 |
| --- | --- | --- | --- |
| R-SUP-01 | [依赖枚举.md](依赖枚举.md) | 依赖枚举与锁文件 | 靶场实测 |
| R-SUP-02 | [漏洞扫描.md](漏洞扫描.md) | 依赖漏洞扫描 | 靶场实测 |
| R-SUP-03 | [SBOM生成.md](SBOM生成.md) | SBOM 生成 | 靶场实测 |
| R-SUP-04 | [制品签名.md](制品签名.md) | 制品签名与校验 | 靶场实测（blob 级） |
| R-SUP-05 | [Actions审计.md](Actions审计.md) | GitHub Actions 审计 | 靶场实测（静态） |
| R-SUP-06 | [仓库配置检查.md](仓库配置检查.md) | 仓库配置与保护规则 | 本地实测 + 文档核对 |
| R-SUP-07 | [Runner检查.md](Runner检查.md) | 构建环境与 Runner | 环境实测 + 文档核对 |
| R-SUP-08 | [镜像扫描.md](镜像扫描.md) | 镜像与配置扫描；补写 `trivy --input`/`--scanners` 边界与 `docker scout cves` 核对 | 靶场实测（原卡 config/secret 等）；文档核对（R-KALI-218 补写） |
| R-SUP-09 | [密钥泄露扫描.md](密钥泄露扫描.md) | 机密泄露扫描 | 靶场实测 |
| R-SUP-10 | [静态审计.md](静态审计.md) | 代码静态审计 | 靶场实测（bandit） |
| R-SUP-11 | [依赖源检查.md](依赖源检查.md) | 依赖混淆与私有源 | 靶场实测 |
| R-SUP-12 | [发布流程.md](发布流程.md) | 发布流程与审批 | 靶场实测（本地） |
| R-KALI-270 | [Git仓库泄露与历史凭据.md](Git仓库泄露与历史凭据.md) | 暴露 `.git` 回收与历史凭据定位（文档核对） | 文档核对 |

## 实测环境与证据

- 原始输出：`work/redteam/lab-20261235/raw/run1.txt`（依赖与锁文件）、`raw/run2.txt`（npm audit、pip-audit、trivy fs 失败输出）、`raw/run3.txt`（syft 生成 CycloneDX/SPDX）、`raw/run4.txt`–`run6.txt`（cosign 密钥、签名、校验与篡改）、`raw/run7.txt`（trivy config 离线规则、pip-audit 有效清单、syft convert）、`raw/run8.txt`（gitleaks/trufflehog）、`raw/run9.txt`（bandit、工作流静态解析）、`raw/run10.txt`（`.npmrc`/pip/Go 源与明文凭据位置）、`raw/run11.txt`（标签、签名校验、Runner 与仓库配置）。
- 工具版本：npm 12.0.2、pip 26.1.2、go 1.27.3、pip-audit 2.10.1、bandit 1.9.4、syft（版本字段 `[not provided]`）、cosign（GitVersion devel）、trivy（dev 构建）、gitleaks（版本由构建设置）、trufflehog（dev）、GnuPG 2.4.9、PyYAML 6.0.3。
- 夹具：`npmproj`（lodash 4.17.20、minimist 1.2.5、express 4.17.1、mocha 8.0.0；`.npmrc` 含私有作用域与测试 token）、`pyproj`（Flask 2.0.1、requests 2.25.1、pyyaml 5.3.1、不存在的 `jnja2==3.0.0`；`app.py` 含 pickle/eval/subprocess/SQL 拼接）、`goproj`（gin 1.9.0，无 go.sum）、`dockerproj`（Dockerfile + deploy.yaml）、`.github/workflows/`（ci.yml、release.yml）、`repo`（提交历史含已删除的测试 `ghp_` 令牌）。
- 本机缺失：`semgrep`（安装 wheel 下载未完成）、`actionlint`、`yamllint`、`golangci-lint`、`codeql`、`gh`、`grype`、`docker scout`、`skopeo`、`crane`、`osv-scanner`、`mvn`、`poetry`、`yarn`；docker daemon 不可用（`/var/run/docker.sock` 权限拒绝）；`mirror.gcr.io`/`registry-1.docker.io`/`proxy.golang.org` 超时，`api.github.com` 匿名请求 403。

## 证据状态说明

- 标「靶场实测」的命令在本次实验里有真实输出（见对应 raw 文件行号）。
- 标「文档核对」的命令因本机缺工具、缺网络或需授权 token 未执行，只对照工具帮助与官方文档写成；卡片里写明缺什么。
- `trivy fs --scanners vuln` 因漏洞库下载超时未产出结果，本批不引用 trivy 的漏洞结论；`trivy config` 的配置规则与 `trivy secret` 的覆盖面边界见 [镜像扫描.md](镜像扫描.md)。
- 测试夹具里的令牌/口令均为假值；扫描输出中的真值不抄录，卡片只写键名与位置。

## 相关机制原文

- 工作流与最小权限：[供应链/GitHubActions工作流](../GitHubActions工作流/README.md)、[供应链/OpenSSF软件供应链](../OpenSSF软件供应链/README.md)
- 构建与签名：[供应链/构建与发布信任链](../构建与发布信任链/README.md)、[Cosign制品签名与验证](../构建与发布信任链/Cosign制品签名与验证/README.md)、[仓库事件与工作流身份](../构建与发布信任链/仓库事件与工作流身份/README.md)
- 制品与 SBOM：[供应链/制品访问](../制品访问/README.md)、[供应链/软件物料清单](../软件物料清单/README.md)、[供应链/基础与实践](../基础与实践/README.md)
- 安全开发：[安全开发/应用安全工程](../../安全开发/应用安全工程/README.md)、[安全开发/漏洞与依赖管理](../../安全开发/漏洞与依赖管理/修复管理/README.md)
- 检测侧：[检测响应/审计日志](../../检测响应/审计日志/README.md)、[检测响应/容器运行时检测](../../检测响应/容器运行时检测/README.md)

## 来源与许可

- 各工具按上游许可：npm（Artistic-2.0）、pip-audit（Apache-2.0）、bandit（Apache-2.0）、syft/trivy/cosign（Apache-2.0）、gitleaks（MIT）、trufflehog（AGPL-3.0）、GnuPG（GPL-3.0）。
- 项目自行补写，许可 MIT；靶场输出在 `work/redteam/lab-20261235/raw/`。

<!-- kb-navigation:start -->

- [Actions审计.md](Actions审计.md)
- [Git仓库泄露与历史凭据.md](Git仓库泄露与历史凭据.md)
- [Runner检查.md](Runner检查.md)
- [SBOM生成.md](SBOM生成.md)
- [仓库配置检查.md](仓库配置检查.md)
- [依赖枚举.md](依赖枚举.md)
- [依赖源检查.md](依赖源检查.md)
- [制品签名.md](制品签名.md)
- [发布流程.md](发布流程.md)
- [密钥泄露扫描.md](密钥泄露扫描.md)
- [漏洞扫描.md](漏洞扫描.md)
- [镜像扫描.md](镜像扫描.md)
- [静态审计.md](静态审计.md)

<!-- kb-navigation:end -->
