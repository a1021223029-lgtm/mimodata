# R2E Verified 筛后数据的 Oracle

本目录用 [UltraTerminal 全量筛重结果](../../ultraterminal-r2e-dedup/README.md)中的 5 条排除记录，从固定版本的 R2E `train` 生成 **4,517** 条任务，然后用固定版本的 Uni-Agent 执行金标准补丁及测试。这里只运行 Oracle，不调用模型，也不需要 GPU。

以下绝对路径针对已核对过的作业节点 `chushi@smci355-ccs-aus-n04-09.cs-aus.dcgpu`：

| 用途 | 绝对路径 |
| --- | --- |
| 本目录 | `/home/chushi/mimodata/uni-agent-oracle/r2e-verified-oracle` |
| Uni-Agent 固定版本 | `/home/chushi/uni-agent-r2e-57968542` |
| Python 虚拟环境 | `/home/chushi/r2e-oracle-venv` |
| 筛后数据与运行结果 | `/tmp/r2e-oracle-verified` |

该节点有 `/usr/bin/python3.12` 和 Docker；截至编写时尚未检出 `/home/chushi/mimodata`。以下步骤会创建它。所有原始 HF 缓存、Parquet、Docker 日志和结果都留在节点上，不提交到 Git。

## 第一步：在节点检出代码

```bash
ssh chushi@smci355-ccs-aus-n04-09.cs-aus.dcgpu
git clone https://github.com/a1021223029-lgtm/mimodata.git /home/chushi/mimodata
```

这一步取到本目录的全部脚本和筛重清单。已存在该检出时，在节点运行 `git -C /home/chushi/mimodata pull --ff-only`。

## 第二步：安装运行环境

```bash
bash /home/chushi/mimodata/uni-agent-oracle/r2e-verified-oracle/setup.sh
```

代码执行顺序：

1. `setup.sh` 将 Uni-Agent 的 `dsv4f_recipe` 分支检出到 `/home/chushi/uni-agent-r2e-57968542`，再固定到提交 `57968542cab253bb02db7c323b20431eb899c538`。若该目录已存在但版本不符，脚本会停止。
2. `/usr/bin/python3.12` 在 `/home/chushi/r2e-oracle-venv` 建立虚拟环境，并按本目录的 `requirements.txt` 安装数据读取、Ray 和 Uni-Agent 运行所需的包。
3. 脚本导入上游 `uni_agent.tasks.r2e_gym.task.R2EGymTask` 检查依赖，再检查 Docker 服务。运行时 Uni-Agent 的代码来自上述固定 checkout；本目录只收纳本次专用脚本和推理入口。

## 第三步：生成筛后任务 Parquet

```bash
bash /home/chushi/mimodata/uni-agent-oracle/r2e-verified-oracle/prepare.sh
```

`prepare.sh` 调用本目录的 `prepare_r2e.py`。该 Python 脚本从 Hugging Face 固定 revision `b91b703c6e6d4000e609b931bafad193d226ebe0` 读取 R2E 的全部 **4,522** 条 `train`，读取本目录的 `exclusions.json`、`report.json`、`review-decisions.json` 和 `candidate_pairs.csv`，逐项核对 5 条排除项的原始行号、仓库名及完整提交。随后它用 `get_gold_patch()` 从提交元数据还原每条任务的金标准补丁，生成 Uni-Agent Task Config。

输出：

- `/tmp/r2e-oracle-verified/data/r2e_verified_dedup_train.parquet`：保留原始字段的 4,517 行。
- `/tmp/r2e-oracle-verified/data/r2e_verified_dedup_uni_agent.parquet`：包含 Docker 镜像、题目、金标准补丁和期望测试状态的 4,517 条 Oracle 任务。

首次运行仍会从 HF 传输完整原始数据，再在本地排除 5 行。HF 当前没有独立发布的筛后数据集，因此无法只从网络下载这 4,517 行。

## 第四步：先跑一条 Oracle

```bash
bash /home/chushi/mimodata/uni-agent-oracle/r2e-verified-oracle/run-oracle.sh smoke 1
cat /tmp/r2e-oracle-verified/smoke/summary.json
```

`run-oracle.sh` 使用同目录的 `parallel_infer_api.py` 原样副本和 `oracle-docker.yaml`，从上一步的 Uni-Agent Parquet 只选第一条，启动 1 个 Ray worker 与 Docker trial。YAML 的 `run_oracle_solution: true` 使固定版本的 `uni_agent.tasks.r2e_gym.task.R2EGymTask.run()` 跳过模型，向 `/testbed` 应用金标准补丁；`uni_agent.tasks.r2e_gym.reward.compute_reward()` 运行镜像自带的测试并对照期望状态。推理入口代码的上游许可证见本目录 `LICENSE.uni-agent`。

`run-oracle.sh` 最后调用 `summarize_results.py`，检查结果条数及 reward，并写出：

- `/tmp/r2e-oracle-verified/smoke/results.json`：逐题原始结果；
- `/tmp/r2e-oracle-verified/smoke/summary.json`：通过数和失败详情；
- `/tmp/r2e-oracle-verified/smoke/driver.log`、`logs/`：驱动和任务日志。

单条通过时 `all_passed` 为 `true`。脚本在结果已存在时停止，避免覆盖先前运行。

## 第五步：跑全量 Oracle

先确认 smoke 的 `all_passed` 为 `true`，再运行：

```bash
bash /home/chushi/mimodata/uni-agent-oracle/r2e-verified-oracle/run-oracle.sh full 2
cat /tmp/r2e-oracle-verified/full/summary.json
```

同一个 `run-oracle.sh` 这次不传 `--limit`，对全部 4,517 行执行 Oracle，并发为 2。输出到 `/tmp/r2e-oracle-verified/full/results.json`、`summary.json`、`driver.log` 和 `logs/`。每条数据的 Docker 镜像不同，扩大并发前请检查 Docker 数据盘容量。

`summarize_results.py` 用 `reward == 1` 判断金标准结果是否达到预期；`eval_completed: false` 本身不等于基础设施错误，因为 R2E 测试失败也可能返回非零退出码。失败记录保留 `eval_report.test_status` 中解析到和期望的测试状态，以及对应日志 ID。

## 目录中文件与来源

| 文件 | 作用 |
| --- | --- |
| `setup.sh`、`requirements.txt` | 固定 Uni-Agent 版本并安装环境 |
| `prepare.sh`、`prepare_r2e.py` | 下载固定 R2E 来源、应用筛重清单、生成 Task Config Parquet |
| `exclusions.json`、`report.json`、`review-decisions.json`、`candidate_pairs.csv` | 来自全量筛重的固定证据与裁决 |
| `run-oracle.sh`、`oracle-docker.yaml` | 单条或全量 Oracle 的 Docker/Ray 参数 |
| `parallel_infer_api.py`、`LICENSE.uni-agent` | Uni-Agent 提交 `57968542` 的推理入口副本与许可证 |
| `summarize_results.py` | 核对预期条数，保存逐题失败详情 |

本目录不包含上游整个 `uni_agent` 包，`setup.sh` 会按固定提交取得它。这里的脚本和清单用于复现这一次筛重版本；换 R2E 版本必须重新筛重并更新清单。
