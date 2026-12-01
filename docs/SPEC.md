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

## 到期回填复核

开放单发出后，按到期回填复核当前入口，只交付一张改投单。入口为 `review-placement`（CLI）、`/api/review`（HTTP）。

### 取样口径

- 只并入复核日已到期 **且** 已回填的曝光批组：`day + settle_days <= review_on` 且 `reported_on <= review_on`。
- 付款回填迟到时，迟到的记录到复核日才并入；复核日之后才回填的、或尚未回填的，不提前计入分母，列进 `evidence.pending` 并以 `recheck_on` 提示下次复核日。
- 到期证据仍按开放单同一套 Beta 平滑、联合付款概率与毛利口径估值，不另设公式。

### 裁决口径

- 是否跌破开放阈值按开放单同一口径判定：取该入口 `expected_batch_cents = 整批预算 × gain_per_100`，低于 `min_gain` 即为跌破。这样同一份到期证据不会因为已投得多、余量小而突然“跌破”。
- 当前入口有到期证据且跌破阈值：不得继续占预算，撤下；有其他入口达标则改投其中收益最高者（`open_slot`），否则整批撤下（`close_slot` 有值、`open_slot` 为空）。
- 当前入口有到期证据且未跌破阈值：保留当前入口。
- 当前入口尚未到期、但别的入口先到证据：只提示 `early_switch_available`，默认保留；提前改投能早点追收益，但半截证据可能让生产端白换一版，须显式 `allow_early_switch` 才改投。
- 复核日没有任何成熟样本：不裁决，保留并等回填后重跑。
- 本批曝光已全部投出（`remaining_impressions == 0`）：只记录结论记为 `batch-exhausted`，不再下发撤下或改投动作。

### 曝光口径

- 只分配本批剩余曝光 `impression_budget - invested_impressions`；已投出的 `invested_impressions` 不再重领。
- `exposure_to_use + unallocated_impressions == remaining_impressions`，`invested + exposure_to_use <= impression_budget`。
- 撤下、证据未成熟、本批已投完时 `exposure_to_use = 0`，余量留在 `unallocated_impressions`。

### 只生效一次

- `batch_ref` 由本次实际采信的成熟样本明细决定（不是全部 `events`，否则次日并入回填后身份会变、重复生效）。把该值放进输入的 `applied_batches` 重跑同一批样本，结论记为 `already-applied`、`exposure_to_use = 0`，不再改动投放。

输入字段 `events`、`review_on`、`current_slot`、`invested_impressions`、`impression_budget`、`settle_days`、`prior`、`margin_cents`、`waste_cents`、`min_gain`；可选 `allow_early_switch`、`applied_batches`。

对账字段 `decision`、`close_slot`、`open_slot`、`exposure_to_use`、`unallocated_impressions`、`evidence.counted_ids`、`evidence.pending`。

样例单据：`sample_data/print_yield_review.json`。

```sh
PYTHONPATH=src .venv/bin/python -m print_yield.cli review-placement --input sample_data/print_yield_review.json --summary
```

