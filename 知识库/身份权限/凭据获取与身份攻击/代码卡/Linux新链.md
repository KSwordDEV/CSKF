# Linux 提权新链与内核 CVE 核对（R-PE-05）

语言/运行时：Python 3.11+（仅标准库 `json`、`os`、`sys`、`time`） ｜ 平台与架构：Linux x86_64 离线评估（脚本本身跨平台） ｜ 依赖与版本：Python 3.11+（实测 3.14.8）；输入为只读主机清点 JSON ｜ 前提与权限：授权隔离 Linux 主机；导出由普通用户或 root 只读采集（内核、内核 config、glibc、sudo、libblockdev、PAM、组与能力），脚本本身只读 JSON ｜ 动作：按导出字段核对 Dirty Pipe、overlayfs、nf_tables、Looney Tunables、sudo CVE-2025-32462/63、CVE-2025-6018/6019 与容器逃逸前提 ｜ 占位符：`<EXPORT_FILE>`、`<OUT_JSON>`、`<CONFIG_FILE>` ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-PE-05 的离线核对脚本，保存为 `linux_lpe_chain_audit.py`（UTF-8 无 BOM）。脚本只读取导出的 JSON 并输出报告，不访问网络、不加载内核模块、不修改 sysctl/sudoers，也不执行任何公开 PoC；`--selftest` 用内置样例验证版本区间判定。核对范围对应 [Linux 提权检测映射](../../../Linux/Linux与内核攻防/Linux提权/检测映射.md) 与 [Linux 权限枚举](../命令卡/提权命令卡/Linux权限枚举.md) 之外的新链前提，不重复已有只读枚举命令。

配置按 `命令行参数 > CSKF_* 环境变量 > JSON 字段 > 默认值` 合并；显式配置文件不存在退出 1，未知字段忽略；日志走 `stderr`，退出码 0–4。导出字段约定：`kernel`、`kernel_config`（`CONFIG_USER_NS`/`CONFIG_NF_TABLES`/`CONFIG_OVERLAY_FS`）、`glibc_version`、`sudo_version`、`sudoers_host_specific_rule`、`sudo_ldap_enabled`、`sudo_rule_any`、`sudo_rule_all`、`libblockdev_version`、`udisks2_present`、`pam_active_for_ssh`、`docker_group_member`、`docker_sock_writable`、`privileged_container`、`host_path_mount`、`cap_sys_admin`。证据状态为文档核对：版本区间依据上游公告与库内 linPEAS/LES 注释整理，导出字段取自隔离靶场只读清点，未在本机执行 PoC。

## 占位符与校验

| 占位符 | 默认值 | JSON 字段 | 环境变量 | 命令行参数 | 本卡用途 |
| --- | --- | --- | --- | --- | --- |
| `<CONFIG_FILE>` | `./cskf_lpe.json` | —（入口） | `CSKF_CONFIG` | `--config` | 可选配置 |
| `<EXPORT_FILE>` | `./linux_host_export.json` | `export_file` | `CSKF_EXPORT_FILE` | `--export` | 只读主机清点 JSON |
| `<OUT_JSON>` | `./linux_lpe_audit.json` | `out_json` | `CSKF_OUT_JSON` | `--out` | 报告输出路径 |

校验：python3 -m py_compile <FILE>

`<FILE>` 为把五段代码按序拼合后的 `linux_lpe_chain_audit.py`；语法错误退出码 1。报告为合法 JSON，可用 `jq -e . <OUT_JSON>` 复核。

### 1. 文件头、配置合并与导出读取

本段定义退出码、默认配置、JSON Lines 日志、配置合并顺序与导出读取。显式配置不存在退出 1（`E_ARG`），JSON 语法错误退出 3（`E_JSON`），导出缺失同样按参数错误退出。
### 1. 文件头、配置合并与导出读取

本段定义退出码、默认配置、JSON Lines 日志、配置合并顺序与导出读取。显式配置不存在退出 1（`E_ARG`），JSON 语法错误退出 3（`E_JSON`），导出缺失同样按参数错误退出。

```python
# linux_lpe_chain_audit.py 第 1/5 段：文件头、配置合并与 JSON Lines 日志
import json
import os
import sys
import time

# 退出码短码：0 成功，1 参数错误，2 内部错误，3 JSON/校验错误，4 权限错误
RC_OK, RC_ARG, RC_INTERNAL, RC_JSON, RC_PERM = 0, 1, 2, 3, 4
# 默认配置：输入为只读系统清点 JSON，报告写到临时目录
DEFAULTS = {
    "export_file": "./linux_host_export.json",
    "out_json": "./linux_lpe_audit.json",
}


def log(event, rc, msg, **fields):
    """向 stderr 写一行 JSON 日志；只记录元数据与计数，不输出凭据或主机标识。"""
    row = {"ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "event": event, "rc": rc, "msg": msg}
    # 调用方补充的计数字段并入同一日志对象
    row.update(fields)
    sys.stderr.write(json.dumps(row, ensure_ascii=False) + "\n")


def load_config(argv):
    """按 命令行 > 环境变量 > JSON > 默认值 合并；错误抛 (短码, 细节)。"""
    cfg = dict(DEFAULTS)
    config_path = None
    for i, arg in enumerate(argv):
        # 只识别本卡三个选项，未知参数忽略
        if arg == "--config" and i + 1 < len(argv):
            config_path = argv[i + 1]
        elif arg == "--export" and i + 1 < len(argv):
            cfg["export_file"] = argv[i + 1]
        elif arg == "--out" and i + 1 < len(argv):
            cfg["out_json"] = argv[i + 1]
    config_path = config_path or os.environ.get("CSKF_CONFIG")
    if config_path:
        # 显式指定的配置文件不存在时按参数错误退出
        if not os.path.isfile(config_path):
            raise ValueError(("E_ARG", config_path))
        try:
            with open(config_path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except json.JSONDecodeError as exc:
            raise ValueError(("E_JSON", str(exc)))
        # 顶层必须是对象，才能按字段合并
        if not isinstance(data, dict):
            raise ValueError(("E_JSON", "top level must be an object"))
        for key in DEFAULTS:
            cfg[key] = data.get(key, cfg[key])
    # 环境变量覆盖 JSON 字段
    if os.environ.get("CSKF_EXPORT_FILE"):
        cfg["export_file"] = os.environ["CSKF_EXPORT_FILE"]
    if os.environ.get("CSKF_OUT_JSON"):
        cfg["out_json"] = os.environ["CSKF_OUT_JSON"]
    return cfg


def load_export(path):
    """读取只读主机清点 JSON；缺失或语法错误时抛出 (短码, 细节)。"""
    if not os.path.isfile(path):
        raise ValueError(("E_ARG", path))
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except json.JSONDecodeError as exc:
        raise ValueError(("E_JSON", str(exc)))
    # 顶层不是对象说明导出格式不符，不能当作空主机处理
    if not isinstance(data, dict):
        raise ValueError(("E_JSON", "export must be object"))
    return data
```
条件：见卡头前提；本段只读配置与导出文件并写 `stderr` 日志，不访问网络。
检测/噪声：无独立行为，随主流程（主流程与报告输出）触发；`stderr` 日志为程序自产记录。
### 2. 版本解析与内核 CVE 区间判定

本段解析内核/glibc 版本串，按上游公告的版本区间与内核 config 字段判定 Dirty Pipe、overlayfs 与 nf_tables 前提；无法解析的版本一律返回不在区间，留给人工复核。

```python
# linux_lpe_chain_audit.py 第 2/5 段：版本解析与内核 CVE 区间判定
def parse_version(text):
    """把 '6.1.76-1' / '1.9.17p2' 这类版本串解析为数字元组，无法解析返回 None。"""
    if text is None:
        return None
    out = []
    # 逐段提取主版本、次版本、修订号与 p 补丁号
    for token in str(text).replace("-", ".").replace("_", ".").split("."):
        digits = ""
        for ch in token:
            if ch.isdigit():
                digits += ch
            else:
                break
        # 空 token 或纯字母段（如 rc1）停止解析，保留已解析部分
        if not digits:
            break
        out.append(int(digits))
    return tuple(out) if out else None


def in_range(version, low, high):
    """判断三段版本是否落在 [low, high] 区间内（包含端点，按元组比较）。"""
    if version is None:
        return False
    # 只比较前三位，兼容类似 6.6.15.1 的构建后缀
    key = (version + (0, 0, 0))[:3]
    return tuple(low) <= key <= tuple(high)


def assess_kernel_cves(export):
    """按内核版本与 config 字段核对 Dirty Pipe、overlayfs、nf_tables 等 CVE。"""
    version = parse_version(export.get("kernel"))[:3] if parse_version(export.get("kernel")) else None
    config = export.get("kernel_config") or {}
    userns = bool(config.get("CONFIG_USER_NS"))
    nftables = bool(config.get("CONFIG_NF_TABLES"))
    overlay = bool(config.get("CONFIG_OVERLAY_FS"))
    items = []
    # Dirty Pipe CVE-2022-0847：三区间 5.8–5.10.102 / 5.11–5.15.25 / 5.16–5.16.11
    dirty = (in_range(version, (5, 8, 0), (5, 10, 102))
             or in_range(version, (5, 11, 0), (5, 15, 25))
             or in_range(version, (5, 16, 0), (5, 16, 11)))
    items.append({"id": "CVE-2022-0847", "name": "Dirty Pipe", "verdict": "affected" if dirty else "not-within-range"})
    # overlayfs CVE-2023-0386：5.15–6.19 区间内且 CONFIG_OVERLAY_FS + userns
    over = in_range(version, (5, 15, 0), (6, 19, 0))
    if over and overlay and userns:
        over_verdict = "precondition-met"
    elif over:
        over_verdict = "config-complete-with-userns" if userns else "missing-config"
    else:
        over_verdict = "not-within-range"
    items.append({"id": "CVE-2023-0386", "name": "overlayfs", "verdict": over_verdict})
    # nf_tables CVE-2024-1086：5.14–6.6 区间内且 CONFIG_NF_TABLES + CONFIG_USER_NS
    nft = in_range(version, (5, 14, 0), (6, 6, 0))
    if nft and nftables and userns:
        nft_verdict = "precondition-met"
    elif nft and (nftables or userns):
        nft_verdict = "partial-config"
    elif nft:
        nft_verdict = "missing-config"
    else:
        nft_verdict = "not-within-range"
    items.append({"id": "CVE-2024-1086", "name": "nf_tables", "verdict": nft_verdict})
    # 内核侧通用前提汇总，供后续按版本对照补丁状态
    return {
        "kernel": export.get("kernel"),
        "parsed_version": list(version) if version else None,
        "user_ns": userns, "nf_tables": nftables, "overlay_fs": overlay,
        "items": items,
    }


def assess_glibc_looney(export):
    """核对 CVE-2023-4911 Looney Tunables（glibc 2.34–2.38）与 GLIBC_TUNABLES 前提。"""
    glibc = parse_version(export.get("glibc_version"))
    vulnerable = in_range(glibc, (2, 34, 0), (2, 38, 0))
    return {
        "id": "CVE-2023-4911", "name": "Looney Tunables",
        "glibc": export.get("glibc_version"),
        "within_range": vulnerable,
        "tunables_writable": bool(export.get("glibc_tunables_check_rc") == 0),
        # 需要 SUID 二进制（如 su/passwd 链）与可执行栈/堆环境，此处只给出前提
        "verdict": "precondition-met" if vulnerable else "not-within-range",
    }
```
条件：见卡头前提；输入来自只读导出中的版本与 `/proc/config.gz` 解析结果，不读取运行中的内核状态。
检测/噪声：无独立行为，随主流程与报告输出触发。
### 3. sudo、PAM 与 libblockdev 链条判定

本段核对 sudo 1.9.17p1 修复边界（CVE-2025-32462/63）、PAM 的 allow_active 配置（CVE-2025-6018）与 libblockdev/udisks2 版本（CVE-2025-6019），并把 Docker 组/特权容器作为容器逃逸前提输出。

```python
# linux_lpe_chain_audit.py 第 3/5 段：sudo、PAM 与 libblockdev 链条判定
def assess_sudo(export):
    """核对 CVE-2025-32462/32463 与 sudo 版本区间及 sudoers 特殊规则。"""
    version = export.get("sudo_version") or ""
    parsed = parse_version(version)
    item = {
        "sudo_version": version,
        "host_option_bug": False,      # CVE-2025-32462
        "chroot_bug": False,           # CVE-2025-32463
        "host_specific_rule": bool(export.get("sudoers_host_specific_rule")),
        "ldap_sudo": bool(export.get("sudo_ldap_enabled")),
        "verdict": "manual-review",
    }
    if parsed is not None:
        # 32462：1.8.8–1.9.17；32463：1.9.14–1.9.17p0（p1 修复两者）
        item["host_option_bug"] = in_range(parsed, (1, 8, 8), (1, 9, 17))
        item["chroot_bug"] = in_range(parsed, (1, 9, 14), (1, 9, 17))
        # 1.9.17p1 及以上已同时修复两个漏洞
        if parsed >= (1, 9, 17, 1):
            item["host_option_bug"] = False
            item["chroot_bug"] = False
    # 32462 需配合 host-specific 规则或 LDAP sudoers 才可触发
    if item["host_option_bug"]:
        item["verdict"] = "precondition-met" if (item["host_specific_rule"] or item["ldap_sudo"]) else "version-vulnerable-rule-dependent"
    elif item["chroot_bug"]:
        item["verdict"] = "version-vulnerable-chroot"
    elif parsed is not None:
        item["verdict"] = "patched-or-not-affected"
    return item


def assess_chroot_bug(export):
    """核对 sudo -R/--chroot 相关前提：需要目标用户可触发 sudo 且无 noexec 限制。"""
    item = assess_sudo(export)
    if not item["chroot_bug"]:
        return {"id": "CVE-2025-32463", "name": "sudo chroot", "verdict": "not-affected"}
    # 需要至少一条 sudo 规则允许该用户运行任意命令或 sudo 本身
    has_rule = bool(export.get("sudo_rule_any")) or bool(export.get("sudo_rule_all"))
    return {
        "id": "CVE-2025-32463", "name": "sudo chroot",
        "has_sudo_rule": has_rule,
        "verdict": "precondition-met" if has_rule else "no-sudo-rule",
    }


def assess_polkit_blockdev(export):
    """核对 CVE-2025-6018（PAM 使 SSH 用户视为 allow_active）与 6019（libblockdev/udisks2）。"""
    pam_active_for_ssh = bool(export.get("pam_active_for_ssh")) or bool(export.get("suse_pam_active_bug"))
    blockdev = parse_version(export.get("libblockdev_version"))
    udisks = bool(export.get("udisks2_present"))
    # 修复版本：Debian bookworm libblockdev 2.28-2+deb12u1 及以上
    blockdev_affected = in_range(blockdev, (2, 28, 0), (2, 28, 2)) if blockdev else False
    item = {
        "id": "CVE-2025-6019", "name": "libblockdev/udisks2",
        "pam_active_bug": pam_active_for_ssh,
        "libblockdev_version": export.get("libblockdev_version"),
        "udisks2_present": udisks,
        "verdict": "not-affected",
    }
    # 6018 给出 allow_active 身份，6019 提供 allow_active 到 root 的 udisks 路径
    if pam_active_for_ssh and udisks and blockdev_affected:
        item["verdict"] = "chain-precondition-met"
    elif pam_active_for_ssh:
        item["verdict"] = "pam-active-bug-only"
    elif udisks and blockdev_affected:
        item["verdict"] = "blockdev-affected-needs-active"
    return item


def assess_container_escape(export):
    """核对 Docker 组、docker.sock 权限与特权容器/宿主挂载。"""
    return {
        "docker_group_member": bool(export.get("docker_group_member")),
        "docker_sock_writable": bool(export.get("docker_sock_writable")),
        "privileged_container": bool(export.get("privileged_container")),
        "host_mount": bool(export.get("host_path_mount")),
        "cap_sys_admin": bool(export.get("cap_sys_admin")),
        "verdict": "precondition-met" if (
            export.get("docker_sock_writable") or export.get("docker_group_member")
            or export.get("privileged_container") or export.get("host_path_mount")
            or export.get("cap_sys_admin")) else "not-observed",
    }
```
条件：见卡头前提；只做版本与配置字段判断，不调用 `sudo`、不修改 PAM 或 polkit 规则。
检测/噪声：无独立行为，随主流程与报告输出触发。
### 4. 汇总评估、风险分级与自检

本段把所有判定汇总为 JSON 报告并给出 `high`/`low`/`manual-review` 风险等级；`selftest` 使用内置样例校验版本区间逻辑返回 0。

```python
# linux_lpe_chain_audit.py 第 4/5 段：汇总评估、风险分级与自检
def build_report(cfg):
    """读取导出并生成整份 JSON 报告；不执行任何 shell 命令。"""
    export = load_export(cfg["export_file"])
    kernel = assess_kernel_cves(export)
    glibc = assess_glibc_looney(export)
    sudo = assess_sudo(export)
    chroot = assess_chroot_bug(export)
    polkit = assess_polkit_blockdev(export)
    container = assess_container_escape(export)
    # 判定是否命中任何"前提满足"类结果
    hits = [i["verdict"] for i in kernel["items"] if "met" in i["verdict"]]
    hits += [glibc["verdict"], sudo["verdict"], chroot["verdict"], polkit["verdict"], container["verdict"]]
    if any(v in ("precondition-met", "version-vulnerable-chroot", "version-vulnerable-rule-dependent",
                 "chain-precondition-met", "pam-active-bug-only") for v in hits):
        level = "high"
    elif all("not-" in v or "missing" in v or "no-" in v for v in hits):
        level = "low"
    else:
        level = "manual-review"
    return {
        "schema": "cskf-linux-lpe-chain-audit/1",
        "kernel": kernel,
        "glibc": glibc,
        "sudo": sudo,
        "sudo_chroot": chroot,
        "polkit_blockdev": polkit,
        "container_escape": container,
        "risk_level": level,
    }


def selftest(cfg):
    """离线自检：用内置样例核对版本区间与结果结构。"""
    sample = {
        "kernel": "6.6.15",
        "kernel_config": {"CONFIG_USER_NS": True, "CONFIG_NF_TABLES": True, "CONFIG_OVERLAY_FS": True},
        "glibc_version": "2.39", "sudo_version": "1.9.17p2",
        "libblockdev_version": "3.5.0", "udisks2_present": True,
        "pam_active_for_ssh": False, "docker_group_member": False,
    }
    kernel = assess_kernel_cves(sample)
    glibc = assess_glibc_looney(sample)
    sudo = assess_sudo(sample)
    # 样例预期：Dirty Pipe 不在区间、glibc 不在区间、sudo 已修复
    ok = (kernel["items"][0]["verdict"] == "not-within-range"
          and glibc["verdict"] == "not-within-range"
          and sudo["verdict"] == "patched-or-not-affected")
    log("selftest", RC_OK if ok else RC_JSON, "ok" if ok else "self-test failed")
    return RC_OK if ok else RC_JSON
```
条件：见卡头前提；不读取系统状态，仅处理内存中的导出字典。
检测/噪声：无独立行为，随主流程与报告输出触发。
### 5. 主流程、报告输出与 --selftest

本段解析命令行、处理 `--help`/`--selftest`、写报告文件并把配置、权限与内部异常映射为退出码 0–4。

```python
# linux_lpe_chain_audit.py 第 5/5 段：主流程、报告输出与 --selftest
def main(argv):
    """解析命令行并执行评估；返回进程退出码 0/1/2/3/4。"""
    if "--help" in argv or "-h" in argv:
        sys.stdout.write(
            "linux_lpe_chain_audit.py [--config FILE] [--export FILE] [--out FILE] [--selftest]\n")
        return RC_OK
    # 先剔除 --selftest 再交给配置合并
    try:
        cfg = load_config([a for a in argv if a != "--selftest"])
    except ValueError as exc:
        code, detail = exc.args[0]
        # JSON 语法错误退出 3，其余配置错误退出 1
        log("fatal", RC_JSON if code == "E_JSON" else RC_ARG, code, detail=str(detail))
        return RC_JSON if code == "E_JSON" else RC_ARG
    if "--selftest" in argv:
        return selftest(cfg)
    try:
        report = build_report(cfg)
        with open(cfg["out_json"], "w", encoding="utf-8") as fh:
            # 报告写为 UTF-8 JSON，便于人工核对与 jq 校验
            json.dump(report, fh, ensure_ascii=False, indent=2)
    except ValueError as exc:
        code, detail = exc.args[0]
        log("fatal", RC_ARG, code, detail=str(detail))
        return RC_ARG
    except PermissionError as exc:
        log("fatal", RC_PERM, "E_PERM", detail=str(exc))
        return RC_PERM
    except Exception as exc:
        log("fatal", RC_INTERNAL, "E_INTERNAL", detail=exc.__class__.__name__)
        return RC_INTERNAL
    log("report.written", RC_OK, "done", out=cfg["out_json"])
    return RC_OK


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
```
条件：见卡头前提；仅在已授权的隔离主机执行，报告写到临时目录，结束后删除。
检测/噪声：一次运行只读导出文件并写报告 JSON；若被脚本监控或 EDR 采集，进程创建与文件写入可被记录。
## 预期行为与失败分支

- Dirty Pipe 仅在 5.8.0–5.10.102、5.11.0–5.15.25、5.16.0–5.16.11 三个区间返回 `affected`；6.x 内核返回 `not-within-range`。
- overlayfs 与 nf_tables 分别检查版本区间与 `CONFIG_OVERLAY_FS`/`CONFIG_NF_TABLES`/`CONFIG_USER_NS` 组合，缺任一配置返回 `missing-config` 或 `partial-config`。
- Looney Tunables 仅在 glibc 2.34–2.38 返回 `precondition-met`；`glibc_tunables_check_rc` 不为 0 说明 `GLIBC_TUNABLES` 未被接受。
- sudo 1.9.17p2 及以上判定为 `patched-or-not-affected`；1.9.17 以下 host 选项 bug 还需 `sudoers_host_specific_rule` 或 LDAP sudoers 才给出 `precondition-met`。
- CVE-2025-6019 需要 PAM `allow_active` bug 与 udisks2/libblockdev 受影响版本同时成立才返回 `chain-precondition-met`。
- 显式 `--config` 指向不存在的文件退出 1（`E_ARG`）；配置或导出 JSON 语法错误退出 3（`E_JSON`）；写报告路径被拒退出 4（`E_PERM`）；其余异常退出 2。`--selftest` 返回 0。

## 对应检测观测

- 导出采集阶段产生普通进程创建（execve）与 `/proc`、`/boot/config-*` 读取事件；审计规则若覆盖 `CONFIG_CHANGE`/`EXECVE` 可关联。
- 实际利用（不在本脚本范围）对应：Dirty Pipe/overlayfs/nf_tables 的异常 `unshare`/`mount`/`setsockopt` 系统调用与内核模块/命名空间创建；sudo 的 `USER_CMD` 与异常 chroot 目录；PAM 修改产生 `/etc/pam.d/*` 文件写入；容器逃逸伴随 `docker.sock` 连接与宿主挂载写入。
- 检测映射见 [Linux 提权检测映射](../../../Linux/Linux与内核攻防/Linux提权/检测映射.md)、[容器逃逸检测映射](../../../云与容器/容器与云原生/容器逃逸/检测映射.md)；审计规则见 [Linux 审计规则与说明](../../../Linux/审计日志/Linux审计规则与说明-Neo23x0/README.md)。

## 清理与回滚

- 脚本不写系统，无需回滚内核、sudoers 或 PAM 配置；删除 `<OUT_JSON>` 报告与临时导出文件即可。
- 导出采集只用只读命令，不改 `/proc/sys`、不加载模块；若在隔离靶场另行验证写入，按 [Linux 权限枚举](../命令卡/提权命令卡/Linux权限枚举.md) 与 [systemd与PAM](../命令卡/提权命令卡/systemd与PAM.md) 的清理步骤恢复并复验。
- 导出文件含内核配置与组信息时只留在隔离环境临时目录，交付后删除，不提交入库。

## 来源与许可

库内出处：项目补写（MIT）；版本区间与配置前提依据上游公告、库内 [Linux 提权拆解注释](../../../Linux/Linux与内核攻防/Linux提权/拆解注释/linPEAS-sudo配置与版本检查注释.md) 与 [Linux 内核与容器](../命令卡/提权命令卡/Linux内核与容器.md) 整理；导出样例字段取自隔离靶场只读清点，未在本机执行 PoC，证据状态为文档核对。
