# 上游原文：Foundry（测试执行、作弊码与脚本）

本目录保存智能合约安全与 Foundry PoC 主题所依据的 `foundry-rs/foundry` 原文副本，仅用于固定提交核对测试执行、断言/期望作弊码与脚本机制，不修改任何文件。

## 来源与固定信息

| 项目 | 值 |
| --- | --- |
| 仓库 URL | <https://github.com/foundry-rs/foundry> |
| 提交 | `4991e9abf2892e9a3f33222a7312dede79b07b3a` |
| 许可（SPDX） | `MIT OR Apache-2.0`（原仓库同时提供 `LICENSE-MIT` 与 `LICENSE-APACHE`） |
| 取得日期 | 2026-12-24 |
| 文件数 | 7（含两个许可文件） |
| 单文件大小 | 最大 `crates/forge/src/runner.rs` 312,188 字节，均小于 5 MB |

本目录为 MIT/Apache-2.0 双许可上游的独立归档，**独立归档，不并入自写 MIT 内容**；引用时保留 `LICENSE-MIT`、`LICENSE-APACHE` 与源码版权头。

## 文件说明

| 相对路径（相对 `foundry/`） | 用途 |
| --- | --- |
| `LICENSE-MIT` | MIT 许可全文（Copyright (c) 2021 Georgios Konstantopoulos） |
| `LICENSE-APACHE` | Apache License 2.0 全文 |
| `crates/forge/src/runner.rs` | `ContractRunner`、`setup`、`run_tests`、测试结果归并、invariant campaign 选择与 fail-on-revert 相关逻辑 |
| `crates/forge/src/cmd/test/mod.rs` | `forge test` 命令入口、测试过滤、fork/fuzz/invariant/gas report 参数与 replay 流程 |
| `crates/cheatcodes/src/test/expect.rs` | `expectCall`、`expectEmit`、`expectRevert` 等期望检查作弊码实现 |
| `docs/dev/cheatcodes.md` | 作弊码架构：`0x7109709ECfa91a80626fF3989D68f67F5b1DD12D`、Inspector 拦截、`Vm` 接口与 Cheatcode trait |
| `docs/dev/scripting.md` | Foundry 脚本开发说明与执行环境约束 |

选取范围说明：只保留 PoC 测试结构、断言/期望、测试过滤与脚本入口相关文件；未复制 `forge-std`、Solidity 合约示例、依赖锁文件、CI 配置与构建产物。正文中的 Solidity PoC 示例为本项目按机制自行编写的教学模板，不复制上游测试夹具。

## 校验

`SHA256SUMS.txt` 为本目录全部 7 个上游文件（不含本 README 与 `SHA256SUMS.txt`）的 SHA-256，路径相对本目录。复验方式（在 `上游原文/` 目录下）：

```text
# Git Bash / Linux
sha256sum -c SHA256SUMS.txt

# 仅 Python 的 Windows 环境
python -c "import hashlib,pathlib; root=pathlib.Path('.'); lines=[l.split('  ',1) for l in pathlib.Path('SHA256SUMS.txt').read_text(encoding='utf-8').splitlines()]; bad=[p for h,p in lines if hashlib.sha256((root/p).read_bytes()).hexdigest()!=h]; print(len(lines),'files; mismatches:',len(bad))"
```

生成时间为 2026-12-24；未编译 Foundry、未运行 `forge test` 或任何 PoC。
