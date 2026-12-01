# 本地运行

当前执行环境不提供 Docker。第一次准备：

```sh
bash scripts/solo-dev.sh
```

之后的 Python 命令统一使用仓库内的虚拟环境：

```sh
.venv/bin/python -m pytest -q
```

启动服务时沿用 README 里的业务入口，把 `docker compose exec -T app` 去掉；不要先尝试 Docker。

业务入口也可以直接走命令行，不必先起服务：

```sh
PYTHONPATH=src .venv/bin/python -m print_yield.cli price-placement --summary
PYTHONPATH=src .venv/bin/python -m print_yield.cli price-placement --case exception --summary
PYTHONPATH=src .venv/bin/python -m print_yield.cli review-placement --input sample_data/print_yield_review.json --summary
PYTHONPATH=src .venv/bin/python -m print_yield.cli inspect print_impressions
```

样例单据在 `sample_data/`，结果查看以命令输出的 JSON 为准。
