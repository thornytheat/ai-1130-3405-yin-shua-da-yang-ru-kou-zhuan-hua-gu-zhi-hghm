# 印刷打样入口转化估值 · 业务规格

以曝光和点击各自分母做平滑估计，并将两段概率与履约成本合并为投放动作。

快印连锁接单平台主管使用 `result.decision` 处理纸样试印推荐位。最终交付为按预期净毛利决定的打样入口开放单。

有效请求的业务拒绝在结果体保留原因与交接动作。格式错误返回 422。输入时间使用样例所列业务日序或相对分钟，窗口结束点采用各阶段声明的比较方式。运行凭证按规范化 UTF-8 JSON 计算摘要，可用 `verify` 核对。

## 决策阶段

### print_impressions

按付款观察窗口划分已成熟与尚待付款的曝光批组。

输入字段 `events`、`as_of`、`settle_days`。
  
对账字段 `matured.1.id`、`pending.0.recheck_on`。

### proof_clicks

按展位汇总成熟曝光和点击，使用 Beta 先验计算点击概率。

输入字段 `matured`、`prior`。
  
对账字段 `click_funnel.0.shown`、`click_funnel.0.taps`、`click_funnel.1.orders`。

### order_probability

以点击为条件估计支付概率，分别输出原始分母和两段联合概率。

输入字段 `click_funnel`、`prior`。
  
对账字段 `predicted.1.cvr`、`predicted.0.cold_clicks`。

### job_margin

将联合付款概率与每次展示消耗折算为每百次展示贡献。

输入字段 `predicted`、`margin_cents`、`waste_cents`。
  
对账字段 `valued.0.slot`、`valued.1.slot`。

### placement_order

仅在展示预算内收益达到最低要求时开放收益最高的入口。

输入字段 `valued`、`min_gain`、`impression_budget`。
  
对账字段 `decision`、`handoff.approved_slot`、`handoff.exposure_cap`。
