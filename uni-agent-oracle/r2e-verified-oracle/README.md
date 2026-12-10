# R2E Verified 筛后数据的 Oracle

本目录按 [UltraTerminal 全量筛重结果](../../ultraterminal-r2e-dedup/README.md)排除 5 条 R2E 数据，从固定版本的 `train` 生成 **4,517 条** Oracle 任务。Oracle 应用金标准补丁并运行测试，不调用模型，也不需要 GPU。

以下命令针对 `chushi@smci355-ccs-aus-n04-09.cs-aus.dcgpu`，直接使用绝对路径。任务数据、Hugging Face 缓存和运行结果写在 `/tmp/r2e-oracle-verified`，不会进入 Git。代码所在目录是 `/home/chushi/mimodata/uni-agent-oracle/r2e-verified-oracle`。

## 1. 检出 mimodata

从本机登录，在作业节点执行：

```bash
ssh chushi@smci355-ccs-aus-n04-09.cs-aus.dcgpu
git clone https://github.com/a1021223029-lgtm/mimodata.git /home/chushi/mimodata
```

如果 `/home/chushi/mimodata` 已经存在，改为执行 `git -C /home/chushi/mimodata pull --ff-only`。这一步取得本目录的脚本、Oracle 配置和筛重清单。

## 2. 安装固定版本 Uni-Agent 与 Python 依赖

```bash
git clone --filter=blob:none --single-branch --branch dsv4f_recipe https://github.com/verl-project/uni-agent.git /home/chushi/uni-agent-r2e-57968542
git -C /home/chushi/uni-agent-r2e-57968542 checkout --detach 57968542cab253bb02db7c323b20431eb899c538
/usr/bin/python3.12 -m venv /home/chushi/r2e-oracle-venv
/home/chushi/r2e-oracle-venv/bin/python -m pip install --upgrade pip
/home/chushi/r2e-oracle-venv/bin/python -m pip install -r /home/chushi/mimodata/uni-agent-oracle/r2e-verified-oracle/requirements.txt
PYTHONPATH=/home/chushi/uni-agent-r2e-57968542 /home/chushi/r2e-oracle-venv/bin/python -c 'import ray; from uni_agent.tasks.r2e_gym.task import R2EGymTask; print("R2E Oracle imports OK")'
docker info --format 'Docker {{.ServerVersion}}, data root {{.DockerRootDir}}'
```

这里的代码依次是 Git 检出、Python 虚拟环境、`requirements.txt` 安装、导入检查和 Docker 检查。固定 checkout 提供运行时的 `uni_agent.tasks.r2e_gym.task` 与 `reward` 实现。`/home/chushi/uni-agent-r2e-57968542` 已存在时，跳过克隆，先用 `git -C /home/chushi/uni-agent-r2e-57968542 rev-parse HEAD` 确认提交一致。

## 3. 下载原始 R2E 并生成筛后 Parquet

```bash
mkdir -p /tmp/r2e-oracle-verified/data /tmp/r2e-oracle-verified/huggingface
HF_HOME=/tmp/r2e-oracle-verified/huggingface /home/chushi/r2e-oracle-venv/bin/python /home/chushi/mimodata/uni-agent-oracle/r2e-verified-oracle/prepare_r2e.py --output-dir /tmp/r2e-oracle-verified/data --uni-agent
/home/chushi/r2e-oracle-venv/bin/python -c 'import pyarrow.parquet as pq; p="/tmp/r2e-oracle-verified/data/r2e_verified_dedup_uni_agent.parquet"; n=pq.ParquetFile(p).metadata.num_rows; assert n == 4517, n; print(n)'
```

`prepare_r2e.py` 从 Hugging Face 固定 revision `b91b703c6e6d4000e609b931bafad193d226ebe0` 读取 R2E `train` 的 4,522 条数据，使用同目录的 `exclusions.json`、`report.json`、`review-decisions.json` 和 `candidate_pairs.csv` 核对筛重裁决，检查排除项的原始行号、仓库名和完整提交，再用 `get_gold_patch()` 还原金标准补丁并写出：

- `/tmp/r2e-oracle-verified/data/r2e_verified_dedup_train.parquet`：保留原始字段的 4,517 行；
- `/tmp/r2e-oracle-verified/data/r2e_verified_dedup_uni_agent.parquet`：包含镜像、题目、补丁和期望测试状态的 4,517 条 Uni-Agent 任务。

HF 没有单独发布筛后数据集；首次执行仍需从 HF 读取完整原始数据，再在本地排除 5 条。

## 4. 只跑第一条 Oracle

```bash
test ! -e /tmp/r2e-oracle-verified/smoke/results.json
mkdir -p /tmp/r2e-oracle-verified/smoke/tmp /tmp/r2e-oracle-verified/smoke/logs /tmp/uaray-r2e-smoke
env -u RAY_ADDRESS PYTHONPATH=/home/chushi/uni-agent-r2e-57968542 HF_HOME=/tmp/r2e-oracle-verified/huggingface TMPDIR=/tmp/r2e-oracle-verified/smoke/tmp RAY_TMPDIR=/tmp/uaray-r2e-smoke NUM_WORKERS=1 /home/chushi/r2e-oracle-venv/bin/python /home/chushi/mimodata/uni-agent-oracle/r2e-verified-oracle/parallel_infer_api.py --data-path /tmp/r2e-oracle-verified/data/r2e_verified_dedup_uni_agent.parquet --task-config /home/chushi/mimodata/uni-agent-oracle/r2e-verified-oracle/oracle-docker.yaml --base-url http://unused.invalid/v1 --limit 1 --concurrency 1 --log-dir /tmp/r2e-oracle-verified/smoke/logs --result-path /tmp/r2e-oracle-verified/smoke/results.json
/home/chushi/r2e-oracle-venv/bin/python /home/chushi/mimodata/uni-agent-oracle/r2e-verified-oracle/summarize_results.py --results /tmp/r2e-oracle-verified/smoke/results.json --output /tmp/r2e-oracle-verified/smoke/summary.json --expected 1
cat /tmp/r2e-oracle-verified/smoke/summary.json
```

`parallel_infer_api.py` 是固定版本 Uni-Agent 推理入口的副本；`oracle-docker.yaml` 将 `run_oracle_solution` 设为 `true`。运行时 `R2EGymTask.run()` 跳过 agent、向容器中的 `/testbed` 应用金标准补丁，`compute_reward()` 运行镜像里的测试并对照期望状态。`--base-url` 仅满足通用入口的参数校验，不会调用该地址。`summarize_results.py` 检查 1 条结果并写出 `summary.json`；`all_passed` 应为 `true`。逐题详情保存在 `results.json` 和 `logs/`。

## 5. 全量跑 4,517 条 Oracle

确认 `/tmp/r2e-oracle-verified/smoke/summary.json` 的 `all_passed` 为 `true` 后执行：

```bash
/home/chushi/r2e-oracle-venv/bin/python -c 'import json; assert json.load(open("/tmp/r2e-oracle-verified/smoke/summary.json"))["all_passed"]'
test ! -e /tmp/r2e-oracle-verified/full/results.json
mkdir -p /tmp/r2e-oracle-verified/full/tmp /tmp/r2e-oracle-verified/full/logs /tmp/uaray-r2e-full
env -u RAY_ADDRESS PYTHONPATH=/home/chushi/uni-agent-r2e-57968542 HF_HOME=/tmp/r2e-oracle-verified/huggingface TMPDIR=/tmp/r2e-oracle-verified/full/tmp RAY_TMPDIR=/tmp/uaray-r2e-full NUM_WORKERS=2 /home/chushi/r2e-oracle-venv/bin/python /home/chushi/mimodata/uni-agent-oracle/r2e-verified-oracle/parallel_infer_api.py --data-path /tmp/r2e-oracle-verified/data/r2e_verified_dedup_uni_agent.parquet --task-config /home/chushi/mimodata/uni-agent-oracle/r2e-verified-oracle/oracle-docker.yaml --base-url http://unused.invalid/v1 --concurrency 2 --log-dir /tmp/r2e-oracle-verified/full/logs --result-path /tmp/r2e-oracle-verified/full/results.json
/home/chushi/r2e-oracle-venv/bin/python /home/chushi/mimodata/uni-agent-oracle/r2e-verified-oracle/summarize_results.py --results /tmp/r2e-oracle-verified/full/results.json --output /tmp/r2e-oracle-verified/full/summary.json --expected 4517
cat /tmp/r2e-oracle-verified/full/summary.json
```

这一步复用同一份 Parquet 和代码，但不传 `--limit`，并发为 2。每条任务可能拉取不同 Docker 镜像；全量启动前查看 Docker 数据盘容量。结果在 `/tmp/r2e-oracle-verified/full/results.json`、`summary.json` 和 `logs/`。`summarize_results.py` 用 reward 是否达到 1 判断通过；`eval_completed: false` 不单独代表基础设施故障，因为 R2E 预期测试也可能退出非零。

## 文件对应的代码

| 文件 | 使用阶段与作用 |
| --- | --- |
| `requirements.txt` | 第 2 步安装运行依赖 |
| `prepare_r2e.py` | 第 3 步读取固定 HF 来源、校验排除项、重建 gold patch、写 Parquet |
| `exclusions.json`、`report.json`、`review-decisions.json`、`candidate_pairs.csv` | 第 3 步使用的筛重证据快照 |
| `parallel_infer_api.py`、`oracle-docker.yaml` | 第 4、5 步启动 Ray 和 Docker Oracle |
| `summarize_results.py` | 第 4、5 步核对数量和 reward，保存失败详情 |
| `LICENSE.uni-agent` | 推理入口与补丁重建代码的上游许可证 |

本目录不包含上游整个 `uni_agent` 包，第 2 步固定版本检出提供它。换 R2E 数据版本时，需重新筛重并更新清单。
