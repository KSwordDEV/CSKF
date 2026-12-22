# SBOM 生成与格式差异（R-SUP-03）

- 适用系统与版本：Kali Rolling 2026.3（WSL2）；`syft`（版本字段显示 `[not provided]`，GoVersion go1.27.1，SchemaVersion 16.1.11）。
- 前提：目录扫描用 `dir:`/`file:` 显式指定来源；目录来源没有名字/版本时 syft 会告警并用路径派生 artifact ID，报告里要写清来源。
- 占位符：`<PROJECT_DIR>`、`<OUT_BOM>`。
- 证据状态：靶场实测（`work/redteam/lab-20261235/raw/run3.txt`、`run7.txt`）。

## 生成 CycloneDX 与 SPDX

```bash
# 目录扫描，输出 CycloneDX 1.7 JSON 到文件（格式列表含 cyclonedx-json/spdx-json/syft-json 等）
syft dir:<PROJECT_DIR> -o cyclonedx-json=sbom.cdx.json
# SPDX 2.3 JSON
syft dir:<PROJECT_DIR> -o spdx-json=sbom.spdx.json
# 单文件扫描（如 requirements.txt）并输出到 stdout
syft scan file:<PROJECT_DIR>/requirements.txt -o cyclonedx-json
# 人读表格
syft dir:<PROJECT_DIR> -o syft-table
# 两种格式互转（实验功能）
syft convert sbom.cdx.json -o spdx-json
```

实测（`run3.txt:1-70`）：`syft` 帮助列出输出格式 `cyclonedx-json cyclonedx-xml github-json purls spdx-json spdx-tag-value syft-json syft-table syft-text template`；版本字段 `Version: [not provided]`。Python 目录扫描（`run3.txt:71-75`）：`rc=0`，告警 `no explicit name and version provided for directory source`，生成 `sbom_py.cdx.json` 5,512 字节。NPM 目录扫描（`run3.txt:76-94`）：生成 `sbom_npm.cdx.json` 45,861 字节，组件 54 个。单文件扫描（`run3.txt:125-138`）：`syft scan file:requirements.txt -o cyclonedx-json` 正常输出，来源组件为 `requirements.txt` 文件且带 `sha256:` 摘要；`run7.txt:163-166` 的 `syft convert` 输出带 `WARN convert is an experimental feature`，`rc=0`。

## 组件字段对比

```bash
# 对比 CycloneDX 与 SPDX 里的组件数、PURL 与许可字段
python3 - <<'PY'
import json
cdx = json.load(open('sbom_py.cdx.json'))
spdx = json.load(open('sbom_py.spdx.json'))
print('cdx', cdx['specVersion'], len(cdx['components']))
for c in cdx['components']:
    print(' ', c['type'], c['name'], c.get('version'), c.get('purl'))
print('spdx', spdx['spdxVersion'], len(spdx['packages']))
for p in spdx['packages']:
    print(' ', p['SPDXID'], p.get('name'), p.get('versionInfo'), p.get('downloadLocation'))
PY
```

实测（`run3.txt:80-103`）：`sbom_py.cdx.json` 为 `bomFormat CycloneDX specVersion 1.7`，组件 5 个：`library flask 2.0.1 pkg:pypi/flask@2.0.1`、`jnja2 3.0.0`、`pyyaml 5.3.1`、`requests 2.25.1`，以及 `file /tmp/lab35/work/pyproj/requirements.txt None`（文件节点）。同一目录的 SPDX 2.3（`run3.txt:95-103`）：`spdxVersion SPDX-2.3 name . namespace https://anchore.com/syft/dir/<uuid>`，`packages 5`，`SPDXRef-Package-python-flask-4033830381d12cab` 等，`downloadLocation` 全为 `NOASSERTION`；文档根节点 `SPDXRef-DocumentRoot-Directory`。判读：CycloneDX 输出带 `cpe` 字段（`run3.txt:75` 的 JSON 片段里有 `cpe:2.3:a:python-flask:python-flask:2.0.1:...`），SPDX 的 `downloadLocation` 这里没有给出真实 URL；两种格式的组件数一致但「文件」节点一个算组件、一个算文档根，比对组件数时要按 `type=library` 过滤。

## 失败输出与下一分支

- 目录来源告警 `no explicit name and version provided` → 报告里写清扫描路径和快照时间，或用 `docker:`/`registry:` 来源获得可复现的镜像 identifier。
- `syft` 扫容器镜像无 Docker daemon → `docker.sock` 无权限时用 `docker-archive:`/`oci-archive:`（本机 docker daemon 不可用，镜像来源扫描未实测）。
- 组件缺失（语言解析器没识别依赖文件）→ 看 `~/.cache/syft` 或 `--override-default-catalogers`，并对照[依赖枚举.md](依赖枚举.md)。
- SPDX 与 CycloneDX 组件数不一致 → 先确认过滤条件（是否含 `file` 节点、文档根），不要直接判「SBOM 错误」。

## 对应检测观测

- SBOM 生成应与构建产出绑定（镜像 digest/提交号作为元数据），并可对比两次构建差异；见 [供应链/软件物料清单](../软件物料清单/README.md)。
- 生成/比对命令放在 CI 步骤里时，需限制对仓库和镜像仓库的 token 权限，见 [Actions审计.md](Actions审计.md)。

## 相关

- 同批：[依赖枚举.md](依赖枚举.md)、[制品签名.md](制品签名.md)、[镜像扫描.md](镜像扫描.md)
- 机制正文：[供应链/软件物料清单](../软件物料清单/README.md)、[供应链/构建与发布信任链](../构建与发布信任链/README.md)
- 方法原文：[从 CycloneDX 1.6 JSON 提取嵌套组件清单.md](../软件物料清单/从 CycloneDX 1.6 JSON 提取嵌套组件清单.md)

## 来源与许可

- `syft`（Apache-2.0，<https://github.com/anchore/syft>）实测；项目自行补写，许可 MIT。原始输出 `work/redteam/lab-20261235/raw/run3.txt`、`run7.txt`。
