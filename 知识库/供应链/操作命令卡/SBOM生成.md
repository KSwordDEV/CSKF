# SBOM 生成与格式差异（R-SUP-03）

- 服务：SBOM 生成工具（`syft`，目录/单文件/镜像来源） ｜ 端口：— ｜ 动作：生成 CycloneDX 与 SPDX 两种 SBOM，对比组件字段与格式差异 ｜ 工具：`syft`、`python3` ｜ 适用系统与版本：`syft` 1.x（Go 1.27 构建，Schema 16.x，输出 CycloneDX 1.7 JSON 与 SPDX 2.3 JSON）；Kali Rolling（内核 6.x） ｜ 前提：目录扫描用 `dir:`/`file:` 显式指定来源；目录来源没有名字/版本时 syft 会告警并用路径派生 artifact ID，报告里要写清来源 ｜ 占位符：`<PROJECT_DIR>`、`<OUT_BOM>` ｜ 证据状态：靶场实测

## 生成 CycloneDX 与 SPDX

`syft dir:<PROJECT_DIR> -o cyclonedx-json=<OUT_BOM>.cdx.json`
条件：对本地项目目录生成 CycloneDX JSON SBOM 时使用；`<OUT_BOM>` 为输出文件前缀。
作用：`dir:` 指定目录来源，`-o` 指定格式与输出文件；可用的输出格式还有 `cyclonedx-xml`、`github-json`、`purls`、`spdx-json`、`spdx-tag-value`、`syft-json`、`syft-table`、`syft-text`、`template`。

`syft dir:<PROJECT_DIR> -o spdx-json=<OUT_BOM>.spdx.json`
条件：同一目录再生成 SPDX JSON，便于与 CycloneDX 对比格式差异时使用。
作用：输出 SPDX 2.3 JSON，组件落在 `packages[]`。

`syft scan file:<PROJECT_DIR>/requirements.txt -o cyclonedx-json`
条件：只扫单个依赖清单文件、不展开整个目录时使用。
作用：`file:` 指定单文件来源，结果输出到 stdout；来源组件为 `requirements.txt` 文件节点，带 `sha256:` 摘要。

`syft dir:<PROJECT_DIR> -o syft-table`
条件：需要人读表格快速核对组件清单时使用。
作用：`syft-table` 以文本表格输出。

`syft convert <OUT_BOM>.cdx.json -o spdx-json`
条件：需要把已有报告转换为另一种格式时使用（实验功能）。
作用：`convert` 读取已有 SBOM 并转换格式，stderr 会提示 `WARN convert is an experimental feature`，`rc=0`。

判读：目录扫描成功时 `rc=0`，但会告警 `no explicit name and version provided for directory source`，属正常提示，报告里要写清扫描路径与快照时间。`syft version` 在开发构建里可能显示 `Version: [not provided]`，报告要记录实际版本而非占位。

## 组件字段对比

```python
import json
cdx = json.load(open('sbom.cdx.json'))
spdx = json.load(open('sbom.spdx.json'))
print('cdx', cdx['specVersion'], len(cdx['components']))
for c in cdx['components']:
    print(' ', c['type'], c['name'], c.get('version'), c.get('purl'))
print('spdx', spdx['spdxVersion'], len(spdx['packages']))
for p in spdx['packages']:
    print(' ', p['SPDXID'], p.get('name'), p.get('versionInfo'), p.get('downloadLocation'))
```
条件：同一目录的 CycloneDX 与 SPDX 报告需要逐组件比对时使用；两个文件放在当前目录。
作用：分别读取 `components[]` 与 `packages[]`，输出类型、名称、版本、PURL 与下载地址字段。

判读：CycloneDX 顶层为 `bomFormat CycloneDX`、`specVersion 1.7`，组件含 `library` 类型条目（带 `purl`，并带 `cpe` 字段）以及一个 `file` 节点（依赖清单文件本身）；SPDX 2.3 为 `spdxVersion SPDX-2.3`、`name .`、`namespace https://anchore.com/syft/dir/<uuid>`，根节点 `SPDXRef-DocumentRoot-Directory`，`packages[]` 的 `SPDXID` 形如 `SPDXRef-Package-...` 且 `downloadLocation` 全为 `NOASSERTION`。两种格式的组件数一致但「文件」节点一个算组件、一个算文档根，比对组件数时要按 `type=library` 过滤。

## 预期输出与失败分支

- 目录来源告警 `no explicit name and version provided` → 报告里写清扫描路径和快照时间，或用 `docker:`/`registry:` 来源获得可复现的镜像 identifier。
- `syft` 扫容器镜像无 Docker daemon → `docker.sock` 无权限时用 `docker-archive:`/`oci-archive:`（docker daemon 不可用时镜像来源扫描未实测）。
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

- `syft`（Apache-2.0，<https://github.com/anchore/syft>）实测；项目自行补写，许可 MIT。
