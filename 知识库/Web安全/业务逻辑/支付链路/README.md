# 业务逻辑与支付链路（R-AUDIT-07）

本页面向授权测试、代码审计和交易风控开发，拆解订单/优惠券/退款/支付回调/对账状态机、幂等与重放、金额与币种校验、并发扣减等业务逻辑缺口，并整理可审计日志、误报边界与修复核对项。不针对真实支付机构、真实商户或第三方支付页面做测试。

证据状态：**文档核对**。内容来自 OWASP CheatSheetSeries 与 OWASP WSTG 的静态阅读，未启动支付网关模拟器、未执行下单/退款/回调重放，也不伪造真实交易。所有示例只使用回环或私网测试环境（`127.0.0.1`、`10.0.0.0/8`、`192.168.0.0/16`、`192.0.2.0/24`、`lab.test`）与本地模拟端点。

## 1. 范围与占位符

- 覆盖：订单与支付状态机、金额/税率/折扣/币种服务端重算、优惠券单次原子核销、退款上限与多次部分退款、异步回调验签与去重、对账与补单、幂等键作用域、并发竞争、公开根因模式。
- 不在范围：真实支付网关接入配置、真实卡号/银行账户、真实商户密钥、真实退款或订单操作、对第三方站点的业务逻辑测试。
- 占位符：`<ORDER_ID>`、`<PAYMENT_ID>`、`<CALLBACK_ID>`、`<IDEMPOTENCY_KEY>`、`<AMOUNT_MINOR>`、`<CURRENCY>`、`<USER_ID>`、`<TENANT_ID>`、`<GATEWAY_SIGN_SECRET>`（只作运行时注入，不写入日志）、`<TARGET_URL>`、`<GATEWAY_MOCK_URL>`。
- 相关入口：[Business Logic Errors 摘录](../../漏洞机制与输入边界/Web漏洞载荷与边界示例/Business%20Logic%20Errors/README.md)。本地阅读目录 `安全测试方法/本地阅读/HackTricks-Web专题/src/pentesting-web/business-logic-vulnerabilities.md` 含敏感业务流程自动化与支付/竞态相关页面索引（受 Git 忽略规则管理，不纳入公开导航链接）。
- 上游原文：[上游原文/README.md](上游原文/README.md)、[SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。

## 2. 机制与材料拆解

### 2.1 支付链路五步与回调信任边界

OWASP 支付网关速查表（[Third_Party_Payment_Gateway_Integration_Cheat_Sheet.md](上游原文/CheatSheetSeries/Third_Party_Payment_Gateway_Integration_Cheat_Sheet.md) 第 9-26 行）把典型流程分为五步：购物车准备；商户后端调用网关 API 创建订单并拿到 `order_id`/`payment_url`；用户跳转到网关支付页；用户完成或失败支付；网关回到商户（用户跳转加可选服务器到服务器通知），商户验证结果后履约。它把第 5 步的风险与缓解列在第 52-69 行：

> Risks: Trusting unauthenticated or spoofed callbacks. Processing orders before verifying payment status. Race conditions from multiple callbacks. Replaying callbacks to trigger repeated fulfillment ...
> Mitigations: Always verify the payment status server-side with the gateway's API before fulfilling the order. Match the expected amount, currency, and order ID. Validate the authenticity of callbacks (e.g., HMAC signatures, secret tokens). Implement idempotency: only process an order once regardless of how many times the callback is received.

同文第 67 行特别区分“结账过期”和“回调签名新鲜度”：网关会重试或乱序投递事件，不能仅因结账过期就丢弃迟到通知，应按幂等记录与对账流程核对当前支付状态。前端跳转参数属于不可信输入（第 58 行），不能据此前置履约。

### 2.2 订单、优惠券、退款与对账状态机

OWASP 业务逻辑速查表（[Business_Logic_Security_Cheat_Sheet.md](上游原文/CheatSheetSeries/Business_Logic_Security_Cheat_Sheet.md) 第 61-86 行）要求把多步流程建成服务端显式状态机：状态存在服务端并绑定用户/会话，每个步骤端点校验当前状态、执行动作、写入下一合法状态，不匹配就拒绝；终端动作（提交订单、转账）仅在状态精确匹配时执行。并强调：

> Don't Use Hidden Form Fields as State ... State lives on the server, in storage the client can't write to.
> Reject Replays of Completed Steps ... mark each such operation complete in persistent storage and treat attempts to re-run it as errors.
> Expire Partial States ... invalidate the partial state and require them to start over.

WSTG-BUSL-05（[05-Test_Number_of_Times_a_Function_Can_Be_Used_Limits.md](上游原文/WSTG-v4.2/05-Test_Number_of_Times_a_Function_Can_Be_Used_Limits.md) 第 7-22 行）给出优惠券/功能次数限制的测试视角：返回上一页、重复提交或加载购物车能否多次使用同一折扣；修复应在数据库层使优惠券失效或对每用户设置计数上限，而不是只靠前端页面。相应地，退款应核对“已捕获金额 - 已退款金额 ≥ 本次退款额”的原子条件；对账任务应比对订单状态、网关事件与账本分录，识别已支付未履约、已履约未入账、退款超额和重复入账。

交易授权场景可对照 [Transaction_Authorization_Cheat_Sheet.md](上游原文/CheatSheetSeries/Transaction_Authorization_Cheat_Sheet.md)：第 105-123 行要求按顺序执行交易授权步骤，不能跳步或乱序；第 151-153 行要求每次操作的授权凭据唯一，验证码/授权凭据应一次性消费并原子更新已用标记（第 66-70 行）；第 147-149 行限制授权凭据有效期。这些规则同样适用于退款审批、大额转账和人工改单。

### 2.3 金额、币种与并发校验

业务逻辑速查表第 34-50 行要求价格与总额只在服务端由可信数据计算：

> Never accept a price, subtotal, tax, or total from the client. Accept product identifiers and quantities only, and compute the rest on the server from your own database. ... Don't accept a "discount amount" field from the request.

同文表格列出：商品 ID 与数量是输入，价格与行小计由服务端查价计算；优惠码是输入，由服务端校验并应用折扣；免税标记由账户状态判定，不接受客户端提交的免税标志。工程上应把金额以最小货币单位的整数表示，显式校验数量/金额非负、折扣叠加规则、税率、四舍五入与币种一致；跨币种订单不得混用单一 `total` 字段而无币种标记。

并发方面，同文第 88-111 行指出“读值—决策—写值”是竞态根源，余额、优惠券、次数限制、占位都必须把检查与执行放进单一原子操作；可使用 `SERIALIZABLE` 事务、行锁（`SELECT ... FOR UPDATE`）或带谓词的条件更新（`UPDATE ... WHERE balance >= amount`）并检查影响行数。第 113-119 行补充外部副作用（如调用支付/退款 API）应使用幂等键，键按调用者与操作限定、绑定原始请求参数，参数被更改的复用应拒绝；本地事务提交不等于外部副作用已原子生效，超过重试窗口要按网关结果对账后处理。

### 2.4 公开根因案例（上游文档所载）

本页只摘录上游文档公开的案例与根因类别，不虚构具体厂商事件：

- **按日快照导致超限**：WSTG-BUSL-01（[01-Test_Business_Logic_Data_Validation.md](上游原文/WSTG-v4.2/01-Test_Business_Logic_Data_Validation.md) 第 21-23 行）举例，信用卡系统夜间下载余额快照后允许快速结账，导致清晨还款未反映或短时间在多地消费时基于前一日数据突破限额。
- **发起方承担费用的微小转账滥用**：同文第 26-30 行记录“Distributed Denial of Dollar (DDo$)”案例：向目标账户发起 1 SEK 小额转账，利用收款方超过 1000 次免费转账后每次被收 2 SEK 手续费的业务规则，把费用转嫁给对方。
- **占位/报价时间窗**：WSTG-BUSL-04（[04-Test_for_Process_Timing.md](上游原文/WSTG-v4.2/04-Test_for_Process_Timing.md) 第 28-32 行）提出票务/旅游网站锁座不付款、贵金属报价在登录时锁定但延迟下单两类问题，应核对占位是否超时释放、价格是否在提交时重新校验。
- **功能次数上限**：WSTG-BUSL-05 第 14-22 行描述折扣只能使用一次却被重复应用；WSTG 第 7 行还示例订阅计划每月只能下载三份文档。
- **批量敏感流程自动化**：本地阅读材料中的 HackTricks“Business Logic Vulnerabilities”页（位于 `安全测试方法/本地阅读/HackTricks-Web专题/`，不纳入公开导航链接）归纳 OWASP API6:2023“敏感业务流程无限制访问”（黄牛囤货、先占座后取消、脚本注册领取推荐奖励），强调业务层限流与身份创建控制，而非只靠每 IP 限速。

## 3. 检测观测与核对清单

### 3.1 日志与事件字段

| 日志源 | 关键字段 | 用途 |
| --- | --- | --- |
| 支付回调接入日志 | `ts`、`callback_id`/`event_id`、`order_id`、`payment_id`、`event_type`、`amount_minor`、`currency`、`signature_verified`（布尔）、`http_status`、`source_ip` | 识别伪造、重复、乱序、金额/币种不匹配的回调 |
| 订单/支付状态机日志 | `order_id`、`from_state`、`to_state`、`actor`、`reason`、`idempotency_key`、`request_id`、`result` | 检查状态跳变、非法回退、重复终端动作 |
| 优惠券/配额日志 | `coupon_id`、`user_id`、`order_id`、`redeemed_at`、`result`、`affected_rows` | 判断单次核销是否原子、是否重复使用 |
| 账本/退款记录 | `ledger_entry_id`、`order_id`、`payment_id`、`amount_minor`、`currency`、`direction`、`refund_total`、`reconcile_batch` | 发现超额退款、重复入账、与网关状态不一致 |
| 网关对账任务 | 批次 ID、订单数、金额汇总、差异类型（未达、长短款、状态不符）、处理结果 | 发现历史遗留和异步乱序问题 |
| 风控/认证日志 | 账号、操作类型、异常频率、MFA/验证码结果、设备/IP 汇总 | 识别批量滥用与认证环节薄弱点；不记录卡号、CVV、令牌原文 |

### 3.2 判据与误报边界

| 信号 | 判读要点 | 常见误报 |
| --- | --- | --- |
| 同一 `event_id` 重复到达 | 检查是否落入持久化去重表且仅一次履约；网关重试属正常，只有重复副作用才是问题 | 网关自动重试、网络超时重发 |
| 订单变为 `Paid` 但无验签通过的回调/网关查询记录 | 找状态写入点与来源，核对签名、时间戳与网关查询；区分手动补单 | 人工对账补单、测试环境回调 |
| 回调金额/币种与订单不一致 | 核对最小单位、折扣、税费与网关实付；拒绝更新 `Paid` | 分账/部分支付、汇率结算展示差异 |
| 退款累计超过已捕获金额或重复退款 | 查原子退款条件、唯一约束与外部退款幂等键 | 多次部分退款、网关手续费差异、测试账号退款 |
| 优惠券/名额核销次数大于 1 或 `affected_rows` 异常 | 结合并发窗口与唯一约束判断；单次失败不应落成功状态 | 管理员补偿、合法批量导入 |
| 迟到回调被丢弃或状态回退 | 对照第 2.1 节“过期与乱序”说明，检查是否进入待对账而非直接丢弃 | 订单已取消后的合法退款/关闭通知 |

ATT&CK 映射：业务逻辑与支付链路问题通常跨越认证、滥用与交易流程，不凭单一信号填 Technique ID，**写卡时核对**。

### 3.3 核对清单

- [ ] 价格、折扣、税费、总额、币种均由服务端基于可信数据重算；拒绝客户端提交的价格、折扣金额或免税标志。
- [ ] 订单、支付、退款、优惠券均有显式服务端状态机；每步校验前置状态；隐藏字段/客户端 Cookie 不作为状态依据。
- [ ] 一次性操作（优惠券、退款、积分、授权码）用原子条件更新或唯一约束保证只成功一次；外部调用带幂等键并绑定参数与保留期。
- [ ] 回调只信服务器到服务器通知，验证 HMAC/签名、时间窗与目标订单；必要时主动向网关查询支付状态；按 `event_id` 持久去重。
- [ ] 金额以最小货币单位整数存储，校验正负、上限、币种与舍入；退款上限原子校验；结账超时与回调有效期分开处理。
- [ ] 对账任务覆盖未达/长短款/状态不符/迟到事件；对异常订单有可审计的补单与回滚流程。
- [ ] 日志记录 `order_id`、`event_id`、状态迁移、验签结果与幂等结果，但不记录卡号、CVV、`<GATEWAY_SIGN_SECRET>` 或完整令牌。
- [ ] 测试仅在本地模拟网关 `127.0.0.1:<PORT>` 与授权靶场完成；用串行基线 + 并发/重放用例验证修复后的原子约束，并记录失败分支。

## 4. 来源与许可

- 上游原文：OWASP CheatSheetSeries（<https://github.com/OWASP/CheatSheetSeries>，固定提交 `43afc3e61edbd454d7ac72597a95602bd13d16f0`，取得日期 2026-12-24，CC BY-SA 4.0，见 [LICENSE.md](上游原文/CheatSheetSeries/LICENSE.md)）；OWASP WSTG（<https://github.com/OWASP/wstg>，标签 `v4.2`，提交 `dd33419e10edb22b78d89325a6c2aad9f184e3a2`，取得日期 2026-12-24，CC BY-SA 4.0，见 [WSTG LICENSE](上游原文/WSTG-v4.2/LICENSE)）。上游为非 MIT 许可，**独立归档，不并入自写 MIT 内容**；详见 [上游原文/README.md](上游原文/README.md) 与 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。
- 自写部分：本库原创，MIT 许可；证据状态为**文档核对**，未执行验证。适用条件：仅供授权隔离靶场、业务审计与防御性检测设计使用。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)

<!-- kb-navigation:end -->
