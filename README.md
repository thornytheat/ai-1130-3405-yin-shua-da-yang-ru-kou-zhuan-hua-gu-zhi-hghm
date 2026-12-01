> 本地环境准备见 [RUNNING.md](RUNNING.md)。当前执行环境不提供 Docker，不要先尝试 `docker compose`。

# 印刷打样入口转化估值

快印连锁接单平台主管用它处理纸样试印推荐位，取得按预期净毛利决定的打样入口开放单。以曝光和点击各自分母做平滑估计，并将两段概率与履约成本合并为投放动作。

## 启动与演示

```bash
docker compose up -d --build --wait
docker compose exec -T app python -m print_yield.cli price-placement --summary
docker compose exec -T app python -m print_yield.cli price-placement --case exception --summary
docker compose exec -T app python -m print_yield.cli inspect print_impressions
docker compose exec -T app pytest -q
```

- 接口文档 `http://127.0.0.1:18284/docs`


调用 `/api/scenarios/regular` 或 `/api/scenarios/exception` 取业务单据，将其中的 `values` 原样 POST 到 `/api/run`。单独执行阶段时，可在接口文档里查看阶段契约。

开放单发出后按到期回填复核，交付一张改投单：

```sh
PYTHONPATH=src .venv/bin/python -m print_yield.cli review-placement --input sample_data/print_yield_review.json --summary
```

HTTP 把复核单据 POST 到 `/api/review`，加 `?summary=true` 只取结论。口径见 `docs/SPEC.md` 的「到期回填复核」。

CLI 的 `--input` 支持 JSON 文件与标准输入 `-`。`--stop-at` 可以在任一阶段停算。可将完整输出保存到文件，再执行 `verify <决策单路径> --input <原单据路径>` 核对。

运行 `compare <原单据路径> <修订单据路径>` 可以得到变更阶段和业务交接动作。HTTP 可将两份单据作为 `original` 和 `amendment` 提交给 `/api/compare`。

[业务规格](docs/SPEC.md)
