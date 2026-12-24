# 智能合约安全与 Foundry PoC（R-AUDIT-47）

对应 [RED-HANDOFF.md](../../../../RED-HANDOFF.md) 第 121 行，覆盖 Solidity/EVM 常见漏洞类、Foundry 测试与 PoC 复现结构、链上证据与影响边界、审计与修复核对。上游原文归档见 [上游原文/README.md](上游原文/README.md)，逐文件 SHA-256 见 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。

证据状态：**静态摘录**。仅对照 `foundry-rs/foundry` 固定提交的测试运行器、命令入口、期望作弊码实现与开发文档摘录机制；未编译 Foundry、未运行 `forge test`、未连接任何 RPC、未在链上部署或发送交易。所有 PoC 仅在本地 Anvil/离线 fork 与自建测试合约上验证，不针对真实第三方协议执行。

## 1. 机制与材料拆解

### 1.1 Foundry 测试运行与作弊码

- **作弊码拦截**：[cheatcodes.md](上游原文/foundry/docs/dev/cheatcodes.md) 第 32–39 行说明 Foundry 作弊码是发往固定地址的调用：`address(uint160(uint256(keccak256("hevm cheat code"))))`（`0x7109709ECfa91a80626fF3989D68f67F5b1DD12D`），通常由 `forge-std/Test.sol` 继承；`Cheatcode inspector` 在 `call` 钩子中拦截该地址调用。第 52–59 行说明拦截后把 calldata 解码为 `VmCalls` 枚举并分发到具体实现；第 126–144 行说明 `#[cheatcode(group = ...)]` 与 `Cheatcode` trait 的 `apply`/`apply_stateful`/`apply_full` 三类实现方式。PoC 中的 `vm.prank`、`vm.deal`、`vm.warp`、`vm.expectRevert`、`vm.expectEmit` 等都走这条固定地址拦截链路。
- **测试执行**：[runner.rs](上游原文/foundry/crates/forge/src/runner.rs) 定义 `ContractRunner`（第 477 行）和 `setup`（第 556 行）；`setup` 先部署测试合约并在调用 `setUp` 时收集状态（第 554–566 行），第 574–579 行为发送者/部署者设置大余额与 nonce。`run_tests`（第 909 行）过滤匹配的测试函数，跳过无选中测试的 suite，并检查 `setUp` 签名（第 930–942 行）；第 1136–1146 行对 `testFail*` 返回失败并提示 `testFail*` 已移除，应改用 `test_Revert[If|When]_Condition` 并期望 revert。第 1148–1157 行指出 fuzz/invariant/table test 需要 `fuzz_fixtures`。
- **断言与期望**：[expect.rs](上游原文/foundry/crates/cheatcodes/src/test/expect.rs) 定义 `ExpectedCallTracker`（按目标地址跟踪 call 前缀、value/gas 与调用次数，第 16–39 行）、`expectEmit`（第 318 行起）、`expectRevert`（第 532 行起，支持无参数、revert data、reverter 地址与 count 等形式）。`expect_revert` 在已有 `state.expected_revert` 时代码内断言 `you must call another function prior to expecting a second revert`，并把期望写入 `state.expected_revert`。测试中应显式断言状态变化、事件与 revert 原因，不能只看交易是否成功。
- **命令入口与脚本边界**：[cmd/test/mod.rs](上游原文/foundry/crates/forge/src/cmd/test/mod.rs) 负责 `forge test` 过滤与执行（`filter` 合并 `--match-path` 等参数，第 3074–3089 行；第 3066 行写入 `outcome.json_file_results`）。[scripting.md](上游原文/foundry/docs/dev/scripting.md) 第 54–57 行说明 `Local script execution and on-chain simulation are separate phases.`，脚本执行收集 broadcast 作弊码产生的交易后再模拟；本专题只使用本地执行/离线模拟，不走广播阶段。

### 1.2 Solidity/EVM 常见漏洞类与 PoC 组织

| 漏洞类 | PoC 关注点 | 断言/观测 |
| --- | --- | --- |
| 重入（Reentrancy） | 外部调用前状态未更新、跨函数重入、只读重入 | 目标合约余额/份额变化、`expectCall`/事件、重入后资金流出 |
| 访问控制缺失/未初始化 | `initialize` 可被抢先调用、角色/所有权检查缺失、代理管理员 | 非授权地址调用是否 revert、`owner()`/role 是否变化 |
| 价格预言机/滑点 | 现货储备操纵、TWAP 窗口、零滑点/无 deadline | 操纵前后价格与兑换量、损失边界 |
| 签名重放/域分隔 | 缺 nonce/chainid/合约地址绑定、`ecrecover` 零地址、签名可延展 | 同签名二次使用是否被拒、跨链/跨合约重放 |
| 升级与代理 | 未初始化实现合约、存储槽冲突、危险升级权限 | 升级前后存储槽、实现地址、owner/admin 权限 |
| 算术与精度 | 舍入方向、除零、未检查返回、代币小数差异 | 边界输入与差额断言、invariant 测试 |
| 治理/闪电贷组合 | 快照区块、投票权借入、组合交易原子性 | fork 区块固定后的状态差与治理结果 |

PoC 最小结构（自建教学模板，非当前可编译工程；使用本地回环 RPC 与合成地址）：

```solidity
// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

import {Test} from "forge-std/Test.sol";

contract ReentrancyPoC is Test {
    address constant ATTACKER = address(0x1001);
    address constant VICTIM = address(0x2002);
    address constant VAULT = address(0x3003); // 自建 VulnerableVault 的本地部署地址

    function setUp() public {
        vm.deal(VICTIM, 1 ether);
        vm.warp(1_700_000_000); // 固定时间，减少环境差异
    }

    function test_reentrancy_withdraw_on_local_fork() public {
        vm.prank(VICTIM);
        // 调用自建漏洞合约 deposit{value: 1 ether}()；此处省略接口导入
        // IVulnerableVault(VAULT).deposit{value: 1 ether}();

        vm.prank(ATTACKER);
        // 触发攻击合约重入 withdraw，断言目标合约余额/攻击者收益
        // IVulnerableVault(VAULT).withdraw();
        assertEq(VAULT.balance, 0);
    }

    function test_unauthorized_withdraw_reverts() public {
        vm.prank(ATTACKER);
        // vm.expectRevert(IVulnerableVault.Unauthorized.selector);
        // IVulnerableVault(VAULT).withdraw();
        assertTrue(true);
    }
}
```

校验与执行只面向本地：`forge test --match-test test_reentrancy_withdraw_on_local_fork --fork-url http://127.0.0.1:8545 --fork-block-number <BLOCK_NUMBER> -vvv`（需先在本地 Anvil/离线 fork 提供对应状态）；`forge test` 不应带任何广播签名私钥，不放真实部署密钥。

### 1.3 链上证据与影响边界

- **固定状态**：fork 测试必须固定 `--fork-block-number <BLOCK_NUMBER>` 并记录链 ID、RPC 类型与区块哈希；通过 `eth_getCode`/`eth_getStorageAt`/`eth_getBlockByNumber` 核对目标地址在固定区块的字节码与存储，确认源码与链上字节码匹配（含代理实现与初始化状态）。
- **范围声明**：仅在本地 Anvil 或离线 fork 上执行，不向公链广播交易、不调用真实协议生产地址、不使用真实私钥；所有示例地址为合成测试地址或占位符 `<TARGET_CONTRACT>`、`<LOCAL_RPC_URL>`、`<BLOCK_NUMBER>`。
- **证据链**：测试名称/命令 → 固定区块与合约字节码 → `-vvvv` trace/调用栈 → 事件日志与余额/存储 diff → `expectRevert`/断言结果 → 修复后复测。`scripting.md` 显示本地执行与链上模拟分离，书写 PoC 时不要把模拟结果当作真实链上执行结果。

### 1.4 审计与修复核对

- [ ] 核对源码/字节码/编译器版本与优化设置，确认代理模式、实现地址、管理员与初始化交易；未验证源码或字节码不匹配时标「待核实」。
- [ ] 每个漏洞类至少覆盖正常路径、边界输入、未授权调用、重入/组合路径与修复后回归；使用 `expectRevert` 断言具体错误或 reverter，避免只断言 `true`。
- [ ] 对时间、区块、随机性相关逻辑使用 `vm.warp`/固定区块与 fuzz/invariant 测试，记录 seed 与反例；不将随机失败当作结论。
- [ ] 修复核对：检查「校验-生效」顺序、重入锁、访问控制、初始值、滑点/期限、签名 nonce 与域分隔、升级治理延迟；对比补丁前后测试结果与 gas/事件差异。
- [ ] 报告影响边界：说明在固定区块/初始状态下的资产损失、权限变化与可复现前提，不外推到未验证的链上部署。

## 2. 检测观测与核对清单

| 信号 | 数据/日志/字段 | 误报边界 | ATT&CK ID |
| --- | --- | --- | --- |
| 测试执行失败/断言或期望 revert 未满足 | `forge test` 输出 test 名称、状态、revert reason、`expectRevert` 未命中提示、`-vvvv` trace | 编译失败、RPC 不可达、fork 区块状态不匹配会制造失败；先区分环境错误与逻辑失败 | 写卡时核对（开发审计场景） |
| fork RPC 调用模式 | 本地 RPC 访问日志的方法名（`eth_chainId`、`eth_getBlockByNumber`、`eth_getCode`、`eth_getStorageAt`、`eth_call`、`debug_traceCall`）、请求时间与地址 | 监控、索引器、开发调试与 CI 都会高频调用只读 RPC；需按授权测试端点与进程基线判断 | 写卡时核对 |
| 事件与状态变化 | 交易/模拟日志 topics、`expectEmit` 检查、账户余额/存储 diff、gas report | 正常业务事件与测试夹具会产生相同事件；需结合测试名称与固定区块 | 写卡时核对 |
| 脚本广播前置条件 | `forge script` 的本地执行/模拟/广播阶段日志、`--broadcast` 与签名器配置 | 正常部署脚本会走广播；本专题只允许本地执行与离线模拟，任何真实广播都应视为超出范围 | 写卡时核对 |
| 失败/中止条件 | `testFail*` 被拒绝提示、`setUp()` 拼写告警、RPC 错误、nonce/余额错误 | 测试代码遗留旧写法或本地 Anvil 重启会导致同类失败 | 写卡时核对 |

核对清单（隔离本地环境）：

- [ ] 固定 `foundry.toml`、Solidity/编译器版本、依赖版本与 fork 区块；记录命令与输出，不记录私钥。
- [ ] 测试命名与断言可读：`test_<条件>_<预期>`，对 revert 使用 `expectRevert`，对事件使用 `expectEmit`，对持续条件使用 invariant/fuzz。
- [ ] 只使用 `http://127.0.0.1:8545` 等回环/私网 RPC；确认 `--broadcast` 未启用、签名器为空或仅本地测试密钥。
- [ ] 修复后重新跑同一 PoC 与新增回归；记录 `静态摘录`/`靶场实测` 证据状态切换条件，未实际运行前不写「已复现」。

## 3. 来源与许可

- 上游仓库：`foundry-rs/foundry`，<https://github.com/foundry-rs/foundry>，提交 `4991e9abf2892e9a3f33222a7312dede79b07b3a`，取得时间 2026-12-24，许可 `MIT OR Apache-2.0`（原文 [LICENSE-MIT](上游原文/foundry/LICENSE-MIT) 与 [LICENSE-APACHE](上游原文/foundry/LICENSE-APACHE)），库内 [上游原文/](上游原文/README.md)；**独立归档，不并入自写 MIT 内容**。
- 选取文件与说明：`crates/forge/src/runner.rs`、`crates/forge/src/cmd/test/mod.rs`、`crates/cheatcodes/src/test/expect.rs`、`docs/dev/cheatcodes.md`、`docs/dev/scripting.md`；选取范围与排除项见 [上游原文/README.md](上游原文/README.md)。
- 许可边界：本文中文补写、Solidity 模板与核对清单为项目原创、采用 MIT 许可；上游文件版权声明原有保留。上游 `forge-std` 未归档，模板仅作结构示意。
- 适用条件：仅用于授权智能合约审计、自建测试合约与本地 fork；不提供真实第三方协议攻击步骤、私钥或主网广播；未编译或执行任何 Foundry 命令。
- 证据状态：**静态摘录**。
- 相邻资料：静态分析主题见 [Slither 智能合约静态分析](../Slither智能合约静态分析/README.md)，目录总览见 [智能合约与区块链安全](../README.md)。
