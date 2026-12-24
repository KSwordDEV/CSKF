# 依赖与 SBOM 检查

适用系统与版本：`syft` 1.x（CycloneDX 1.7 / SPDX 2.3 JSON）、`cyclonedx` CLI 0.27.x、`npm audit`、`pip-audit` 2.10.x、`trivy` 0.5x–0.6x、`osv-scanner` 1.x ｜ 权限与前提：只读访问授权项目目录 `<PROJECT_DIR>`；漏洞库查询需联网或预置离线缓存；同一生成器、相同范围与配置生成两份 BOM 才可比较 ｜ 完整命令：`syft dir:<PROJECT_DIR> -o cyclonedx-json=<OUT_BOM>.cdx.json`、`cyclonedx diff <BEFORE_BOM> <AFTER_BOM> --from-format json --to-format json --component-versions --output-format json`、`trivy fs --scanners vuln --format json -o <OUT_JSON> <PROJECT_DIR>` ｜ 预期输出或字段样例：BOM 含 `bomFormat`、`specVersion`、`components[].name/version/purl`；diff 输出新增/移除/版本变更组件；漏洞报告含 `severity`、`range`、`fixAvailable` ｜ 失败或空结果判据：`components` 为空先核对扫描来源与锁文件；`pip-audit` 解析失败会返回 `rc=1` 且不产出完整审计；离线无漏洞库时不得记为「无漏洞」 ｜ 对应事件与日志字段：CI 构建日志 `<LOG_PATH>` 的 `build_id`、`commit_sha`、`sbom_digest`、`vulnerability_id`、`severity`、`purl`、`fix_version`、`timestamp`；操作系统事件 ID 写卡时核对 ｜ 来源与许可：CycloneDX/SPDX 规范、OSV/NVD 与库内供应链操作命令卡，2026-12-24，详见文末 ｜ 证据状态：文档核对

## 完整命令

按「生成 SBOM → 查询漏洞 → 比较两次构建差异」顺序执行，结果保存在隔离工作目录，不提交密钥与报告原件中的敏感路径。

```bash
# 1) 生成 CycloneDX 与 SPDX SBOM；dir: 显式指定目录来源
syft dir:<PROJECT_DIR> -o cyclonedx-json=<OUT_BOM>.cdx.json
syft dir:<PROJECT_DIR> -o spdx-json=<OUT_BOM>.spdx.json

# 2) 比较两次构建（同一生成器与范围）；from 在前、to 在后决定新增/移除方向
cyclonedx diff <BEFORE_BOM> <AFTER_BOM> \
  --from-format json --to-format json \
  --component-versions --output-format json

# 3) 依赖漏洞查询：按项目生态择一或组合
trivy fs --scanners vuln --format json -o <OUT_JSON> <PROJECT_DIR>
cd <PROJECT_DIR> && npm audit --json > <NPM_AUDIT_JSON>; echo rc=$?
cd <PROJECT_DIR> && pip-audit -r requirements.txt -f json -o <PIP_AUDIT_JSON>; echo rc=$?
```

```bash
# 4) 抽取 CycloneDX 组件清单，按 name/purl/version 核对
python3 - <<'PY'
import json
bom = json.load(open('<OUT_BOM>.cdx.json'))
print('specVersion', bom.get('specVersion'), 'components', len(bom.get('components', [])))
for c in bom.get('components', []):
    if c.get('type') == 'library':
        print(c.get('type'), c.get('name'), c.get('version'), c.get('purl'))
PY
```

参数说明：`-o` 指定 SBOM 格式与输出文件；`--component-versions` 让 `cyclonedx diff` 输出版本变更；`--scanners vuln` 只启用漏洞扫描；`npm audit --json` 输出机器可读结果（有漏洞时 `rc=1`）；`pip-audit -f json` 输出 JSON（`-r` 指定清单）。其余参数查各工具 `--help` 与 [依赖枚举](../供应链/操作命令卡/依赖枚举.md)。

## 预期输出或字段样例

```json
{"bomFormat":"CycloneDX","specVersion":"1.7","components":[{"type":"library","name":"<SYNTH_PKG>","version":"1.2.3","purl":"pkg:pypi/<SYNTH_PKG>@1.2.3"}]}
```

```json
{"metadata":{"vulnerabilities":{"critical":0,"high":1,"moderate":2,"low":0}},"vulnerabilities":{"<SYNTH_PKG>":{"severity":"high","range":"<1.2.4","fixAvailable":true}}}
```

判读要点：
- SBOM 组件数比较按 `type=library` 过滤；CycloneDX 可能把依赖清单文件本身记为 `file` 节点，SPDX 2.3 常见 `packages[]` 与文档根节点，两者不能直接按顶层条目总数相减。
- 差异报告中的新增、移除、版本升级需与变更单及 `commit_sha` 对齐；差异只说明 BOM 变化，不自动判定漏洞或恶意依赖。
- 漏洞结论按 `severity`、受影响 `range`、`fixAvailable` 与可达性分层；传递依赖与同一 CVE 的多条 PYSEC 记录应按包去重计数。

## 失败或空结果判据

- SBOM 无 `library` 组件：核对 `<PROJECT_DIR>` 是否含依赖清单或锁文件；目录来源缺少显式名称/版本时 `syft` 告警 `no explicit name and version provided`，属正常提示，报告须记录扫描路径与快照时间。
- `pip-audit` 报 `Could not find a version that satisfies the requirement` 且 `rc=1`：清单可能无法解析，整份清单审计中断；先用 `pip install --dry-run --report` 分离解析与审计，再重跑。
- `npm audit` 的 `fixAvailable` 为 `false` 或需要 `--force`：可能涉及主版本升级，需人工评估兼容性，不直接执行自动修复。
- 漏洞库下载失败或离线缓存缺失：记「数据库不可用」，不得写成「未发现漏洞」；离线环境使用经核验的本地 DB 并记录版本与取得时间。
- `cyclonedx diff` 输出大量无关变更：先核对两份 BOM 的生成器版本、扫描范围与配置是否一致，再判断真实依赖变化。

## 对应事件与日志字段

- 构建/SBOM 制品：`<LOG_PATH>` 中 `build_id`、`commit_sha`、`project`、`sbom_format`、`spec_version`、`component_count`、`sbom_digest`、`generated_at`、`generator_version`。
- 漏洞扫描输出：`vulnerability_id`（CVE/GHSA/PYSEC/OSV）、`severity`、`purl`、`package_name`、`installed_version`、`affected_range`、`fix_version`、`fix_available`、`data_source`。
- 与 CI 审计日志按 `build_id` 与 `commit_sha` 关联；操作系统事件 ID 写卡时核对（依赖检查通常不产生 Windows/Linux 安全事件）。

## 误报与调优

- 按包名而非漏洞行数统计，避免同一 advisory 多次计入；区分直接依赖与传递依赖，优先处理可达且存在修复版本的条目。
- 对开发依赖、测试夹具和已知误报建立带范围与复核日期的抑制清单，不按整条严重级别全局忽略。
- 发布门禁以「SBOM 生成成功 + 高危漏洞在允许清单外为零」为基线，同时保留差异报告供供应链变更审计。

## 来源与许可

- 来源：CycloneDX 规范（<https://cyclonedx.org/>，CC BY 4.0）、SPDX 规范（<https://spdx.dev/>，CC BY 3.0）、OSV（<https://osv.dev/>，Apache-2.0）与 NVD（<https://nvd.nist.gov/>，公共领域）；库内操作卡 [SBOM 生成与格式差异](../供应链/操作命令卡/SBOM生成.md)、[依赖漏洞扫描](../供应链/操作命令卡/漏洞扫描.md)、[比较两次构建 SBOM 的组件版本变化](../供应链/软件物料清单/比较两次构建%20SBOM%20的组件版本变化.md)。取得时间 2026-12-24。
- 库内关联：[构建链](构建链.md)、[OWASP 安全速查手册](../安全开发/应用安全工程/OWASP安全速查手册/README.md)。
- 适用条件：工具版本与漏洞库时效直接影响结果；本文补写部分许可 MIT，仅用于授权仓库与离线/隔离环境的配置核对。
