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

确认 `/tmp/r2e-oracle-verified/smoke/summary.json` 的 `all_passed` 为 `true` 后执行。由于 4,517 条任务各有不同镜像，使用可续跑的分批执行器，避免在 Docker 中累积全部镜像：

```bash
/home/chushi/r2e-oracle-venv/bin/python -c 'import json; assert json.load(open("/tmp/r2e-oracle-verified/smoke/summary.json"))["all_passed"]'
/home/chushi/r2e-oracle-venv/bin/python -u /home/chushi/mimodata/uni-agent-oracle/r2e-verified-oracle/run_batched_oracle.py --batch-size 8 --concurrency 8 --min-free-gib 80
cat /tmp/r2e-oracle-verified/full-batched-summary.json
```

这一步复用同一份 Parquet 和入口代码，每批 8 条、并发 8。作为有状态的 Python 执行器，`run_batched_oracle.py` 将每批结果写在 `/tmp/r2e-oracle-verified/batches/`，完成一批后只尝试删除该批运行前不存在、且目前未被容器引用的镜像标签；它不会运行 `docker prune`，不会删除节点上原有的镜像。执行器在每批前使用 Docker Hub 的只读 HEAD 接口检查匿名拉取配额，额度不足时每 5 分钟复查一次；如果仍遇到 429 限流，会归档该批结果并在额度恢复后重试，不把限流记为 Oracle 失败。磁盘空闲低于 80 GiB 时停止，重新运行相同命令会跳过已有完整结果的批次。总体进度在 `/tmp/r2e-oracle-verified/full-batched-summary.json`，每批的 `results.json`、`summary.json`、`driver.log` 和 `logs/` 保留详细结果。`summarize_results.py` 用 reward 是否达到 1 判断通过；`eval_completed: false` 不单独代表基础设施故障，因为 R2E 预期测试也可能退出非零。

需要在预约结束前保存时，先执行 `touch /tmp/r2e-oracle-verified/stop-after-batch`；执行器会在当前批次结束后停止。确认进程退出，再运行 `/home/chushi/r2e-oracle-venv/bin/python /home/chushi/mimodata/uni-agent-oracle/r2e-verified-oracle/checkpoint_r2e.py --label 2026-12-10-2050`。脚本将完整续跑数据和批次结果打包，并写入 SHA256；上传 GitHub 和次日恢复的命令见 [checkpoints/README.md](checkpoints/README.md)。

## 6. E2B 与 Docker 分区并行

前 664 条已经由 Docker 完成，后续按原始行号分成互不重叠的两段：E2B 运行 664–4095，Docker 运行 4096–4516。下列命令复用第 3 步生成的同一份 Parquet。

E2B 需要 `e2b` Python 包以及 `/home/chushi/.config/e2b/api_key`。Key 仅由运行脚本读入环境变量，不放入 Git。当前节点的内部 DNS 无法解析 `api.e2b.app`，因此 `e2b_dns_proxy.py` 在 `127.0.0.1:18765` 提供只转发 E2B 域名的 CONNECT 代理；`oracle-e2b.yaml` 中的 `sandbox_kwargs.proxy` 把 SDK 请求引到这里。若新节点能直接解析 E2B 域名，可移除 YAML 的 `proxy` 行。

```bash
/home/chushi/r2e-oracle-venv/bin/python -m pip install e2b==2.67.1
if git -C /home/chushi/uni-agent-r2e-57968542 apply --reverse --check /home/chushi/mimodata/uni-agent-oracle/r2e-verified-oracle/uni_agent_e2b_rebuild.patch 2>/dev/null; then echo 'E2B patch already applied'; else git -C /home/chushi/uni-agent-r2e-57968542 apply /home/chushi/mimodata/uni-agent-oracle/r2e-verified-oracle/uni_agent_e2b_rebuild.patch; fi
if git -C /home/chushi/uni-agent-r2e-57968542 apply --reverse --check /home/chushi/mimodata/uni-agent-oracle/r2e-verified-oracle/uni_agent_pandas_pytest.patch 2>/dev/null; then echo 'pandas pytest patch already applied'; else git -C /home/chushi/uni-agent-r2e-57968542 apply /home/chushi/mimodata/uni-agent-oracle/r2e-verified-oracle/uni_agent_pandas_pytest.patch; fi
nohup /home/chushi/r2e-oracle-venv/bin/python -u /home/chushi/mimodata/uni-agent-oracle/r2e-verified-oracle/e2b_dns_proxy.py --port 18765 > /tmp/r2e-oracle-verified/e2b-dns-proxy.log 2>&1 < /dev/null &
nohup /home/chushi/r2e-oracle-venv/bin/python -u /home/chushi/mimodata/uni-agent-oracle/r2e-verified-oracle/run_e2b_oracle.py --start-index 664 --end-index 4096 --batch-size 10 --concurrency 10 > /tmp/r2e-oracle-verified/e2b-orchestrator.log 2>&1 < /dev/null &
nohup /home/chushi/r2e-oracle-venv/bin/python -u /home/chushi/mimodata/uni-agent-oracle/r2e-verified-oracle/run_docker_tail.py --batch-size 32 --concurrency 32 --min-free-gib 80 > /tmp/r2e-oracle-verified/docker-tail-orchestrator.log 2>&1 < /dev/null &
```

固定版本 Uni-Agent 的 `/home/chushi/uni-agent-r2e-57968542/uni_agent/sandbox/e2b.py` 中，`_ensure_template()` 为每个任务的镜像计算稳定名称；`e2b.Template.exists(name)` 为假时，调用 `e2b.Template.build(e2b.Template().from_image(image), name, cpu_count=2, memory_mb=4096)`。每个 R2E 镜像各建一个模板，重跑同一任务会复用已建模板。`run_e2b_oracle.py` 把结果写入 `/tmp/r2e-oracle-verified/e2b-batches/`；`run_docker_tail.py` 把结果写入 `/tmp/r2e-oracle-verified/docker-tail-batches/`。联合进度见 `/tmp/r2e-oracle-verified/e2b-progress.json`。Hobby 账号最多同时运行 10 个 sandbox；如果别的机器占用额度，需先释放或降低这里的并发。

`uni_agent_e2b_rebuild.patch` 修复一个实测问题：E2B 在云端从 Docker Hub 拉镜像遭遇 429 时，会留下状态为 `ERROR` 的模板；原版 `_ensure_template()` 只调用 `Template.exists()`，把失败模板当成可用，后续启动报 `default` 标签 404。补丁进一步检查默认构建是否为 `READY`，失败时重新构建。第一次失败的批次结果保存在 `results-infra-attempt-*.json`，不会计入 Oracle 的完成数。

全量首跑可给 `run_e2b_oracle.py` 加 `--defer-infrastructure-failures`：某批连续三次遇到基础设施错误后，脚本写入 `deferred-infra.json` 并继续下一批，不将这些行计为完成。首跑结束后，不加该参数重新运行同一命令，即可只重试这些未完成批次。作业 422867 的 rows 1464–1473 因 E2B 从 Docker Hub 拉镜像连续收到 429，被这样推迟。

`uni_agent_pandas_pytest.patch` 修复 pandas 镜像的 pytest 配置兼容问题：R2E 外部测试目录不会加载 pandas 自身的选项定义，原测试在收集阶段因 `--strict-data-files` 和 `asyncio_mode` 退出。补丁对 `pyproject.toml` 与 `setup.cfg` 临时去掉这两个选项，测试后恢复原配置。单条 `pandas__7eabf30670` 和 `pandas__667c947956` 修复后 Oracle 均通过。Docker rows 4096–4159 的旧结果因该问题归档为 `*-infra-pytest-config`；后续带旧版补丁的结果需要再次筛查。

在作业 422867 上，Docker Hub 额度恢复后，`run_docker_middle.py` 从 rows 4004–4095 取与 E2B 相同的 10 行分组并行处理。只有没有基础设施错误的完整批次才会原子移动到 `e2b-batches/`，并带 `backend.json` 标记为 Docker；E2B 续跑时跳过它们。`e2b-progress.json` 的 `docker_middle_completed` 单独统计这些行，`completed` 仍表示所有后端已完成的总行数。该脚本只删除本次新拉取且不再被引用的镜像标签。

```bash
/home/chushi/r2e-oracle-venv/bin/python -u /home/chushi/mimodata/uni-agent-oracle/r2e-verified-oracle/run_docker_middle.py
```

使用剩余拉取额度处理另一个不重叠区间时，可传入与 E2B 的 10 行分组对齐的范围；例如作业 422867 还执行了 `--start-index 3974 --end-index 4004` 和 `--start-index 3954 --end-index 3974`。Docker Hub 额度不足时执行器等待额度恢复；预约将结束时可创建 `/tmp/r2e-oracle-verified/stop-docker-middle-after-batch`，重新执行相同命令会跳过已提升的批次。

为保留已通过的任务，`retry_invalid_docker_tail.py` 只挑出 `found_eval_status=false` 的行重测，核对任务 ID 后只替换获得有效 pytest 输出的结果，同时保存原始结果。rows 4096–4127 的 17 条无效结果重测后全部通过，该批现在为 32/32；rows 4128–4159 仍有 15 条需要按下列命令重测。Docker Hub 额度不足时，命令会自动等待；20:50 检查点前应先停止等待进程。

```bash
rm -f /tmp/r2e-oracle-verified/stop-docker-tail-after-batch
/home/chushi/r2e-oracle-venv/bin/python /home/chushi/mimodata/uni-agent-oracle/r2e-verified-oracle/retry_invalid_docker_tail.py --start 4128 --end 4160 --concurrency 15
```

预约结束前分别创建 `/tmp/r2e-oracle-verified/stop-e2b-after-batch` 和 `/tmp/r2e-oracle-verified/stop-docker-tail-after-batch`，两个执行器会在各自当前批次后停止。确认进程退出，再运行 `checkpoint_r2e.py` 保存三个区间的所有已完成结果。

## 文件对应的代码

| 文件 | 使用阶段与作用 |
| --- | --- |
| `requirements.txt` | 第 2 步安装运行依赖 |
| `prepare_r2e.py` | 第 3 步读取固定 HF 来源、校验排除项、重建 gold patch、写 Parquet |
| `exclusions.json`、`report.json`、`review-decisions.json`、`candidate_pairs.csv` | 第 3 步使用的筛重证据快照 |
| `parallel_infer_api.py`、`oracle-docker.yaml` | 第 4、5 步启动 Ray 和 Docker Oracle |
| `run_batched_oracle.py` | 第 5 步分批、续跑、磁盘保护和本次新镜像清理 |
| `oracle-e2b.yaml`、`e2b_dns_proxy.py`、`run_e2b_oracle.py` | 第 6 步以 E2B 模板运行中间区间；在内部 DNS 受限的节点转发 E2B 请求 |
| `uni_agent_e2b_rebuild.patch` | 第 6 步修复 E2B 失败模板存在但不可启动时的重建逻辑 |
| `uni_agent_pandas_pytest.patch` | 第 6 步修复 pandas 镜像的 pytest 配置兼容问题 |
| `retry_invalid_docker_tail.py` | 只重测无 pytest 输出的 Docker 结果，并保留已通过任务 |
| `run_docker_tail.py` | 第 6 步在 Docker Hub 拉取限额内运行末尾区间 |
| `run_docker_middle.py` | 在独立的 rows 4004–4095 区间并行运行 Docker Oracle，完整结果交给 E2B 执行器续跑时跳过 |
| `checkpoint_r2e.py`、`checkpoints/` | 预约结束前打包和校验续跑所需的任务数据、全部已完成批次结果与日志 |
| `summarize_results.py` | 第 4、5 步核对数量和 reward，保存失败详情 |
| `LICENSE.uni-agent` | 推理入口与补丁重建代码的上游许可证 |

本目录不包含上游整个 `uni_agent` 包，第 2 步固定版本检出提供它。换 R2E 数据版本时，需重新筛重并更新清单。
