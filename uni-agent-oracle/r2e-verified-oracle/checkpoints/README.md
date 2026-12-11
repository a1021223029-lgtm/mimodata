# R2E Oracle 检查点与次日续跑

`2026-12-10-1815/` 是 Docker 阶段的预演备份；`2026-12-10-2050/` 是预约结束前的最终备份（生成后出现）。每个目录的 `checkpoint.tar.gz` 包含筛后 **4,517 条** Uni-Agent 任务 Parquet、当时已完成批次的输入与结果、逐题日志、汇总、运行设置和调度日志。最终备份同时包含 Docker 前段、E2B 中段、Docker 末段的结果。`checkpoint-manifest.json` 记录保存时间、完成数、通过数、失败数和任务文件 SHA256；`checkpoint.sha256` 校验压缩包。

原始 R2E Parquet、Hugging Face 缓存和 Docker 镜像不属于运行进度，未放入 Git；原始数据版本及筛重规则固定在上级目录的脚本和 README 中。续跑时镜像按需重新拉取。

## 在新预约的机器上恢复

先按 [Oracle README](../README.md) 的第 1、2 步检出代码、固定 Uni-Agent 提交并安装依赖，然后执行：

```bash
mkdir -p /tmp/r2e-oracle-verified/huggingface
cd /home/chushi/mimodata/uni-agent-oracle/r2e-verified-oracle/checkpoints/2026-12-10-2050
sha256sum -c checkpoint.sha256
tar -xzf checkpoint.tar.gz -C /tmp/r2e-oracle-verified
/home/chushi/r2e-oracle-venv/bin/python -c 'import json; p="/tmp/r2e-oracle-verified/full-batched-summary.json"; print(json.load(open(p)))'
rm -f /tmp/r2e-oracle-verified/stop-after-batch /tmp/r2e-oracle-verified/stop-e2b-after-batch /tmp/r2e-oracle-verified/stop-docker-tail-after-batch
/home/chushi/r2e-oracle-venv/bin/python -m pip install e2b==2.67.1
if git -C /home/chushi/uni-agent-r2e-57968542 apply --reverse --check /home/chushi/mimodata/uni-agent-oracle/r2e-verified-oracle/uni_agent_e2b_rebuild.patch 2>/dev/null; then echo 'E2B patch already applied'; else git -C /home/chushi/uni-agent-r2e-57968542 apply /home/chushi/mimodata/uni-agent-oracle/r2e-verified-oracle/uni_agent_e2b_rebuild.patch; fi
if git -C /home/chushi/uni-agent-r2e-57968542 apply --reverse --check /home/chushi/mimodata/uni-agent-oracle/r2e-verified-oracle/uni_agent_pandas_pytest.patch 2>/dev/null; then echo 'pandas pytest patch already applied'; else git -C /home/chushi/uni-agent-r2e-57968542 apply /home/chushi/mimodata/uni-agent-oracle/r2e-verified-oracle/uni_agent_pandas_pytest.patch; fi
nohup /home/chushi/r2e-oracle-venv/bin/python -u /home/chushi/mimodata/uni-agent-oracle/r2e-verified-oracle/e2b_dns_proxy.py --port 18765 > /tmp/r2e-oracle-verified/e2b-dns-proxy.log 2>&1 < /dev/null &
nohup /home/chushi/r2e-oracle-venv/bin/python -u /home/chushi/mimodata/uni-agent-oracle/r2e-verified-oracle/run_e2b_oracle.py --start-index 664 --end-index 4096 --batch-size 10 --concurrency 10 > /tmp/r2e-oracle-verified/e2b-orchestrator.log 2>&1 < /dev/null &
nohup /home/chushi/r2e-oracle-venv/bin/python -u /home/chushi/mimodata/uni-agent-oracle/r2e-verified-oracle/run_docker_tail.py --batch-size 32 --concurrency 32 --min-free-gib 80 > /tmp/r2e-oracle-verified/docker-tail-orchestrator.log 2>&1 < /dev/null &
```

如果最终备份尚未生成，将目录名换为 `2026-12-10-1815`，并只运行上级 README 第 5 步的 Docker 执行器。最终备份恢复时，需要在新机器上重新配置 `/home/chushi/.config/e2b/api_key`（权限 `600`）；密钥从不提交到 Git。各执行器按自己的批次目录中的 `results.json` 跳过完成的任务。三个 `stop-...` 文件是保存检查点时使用的停止开关，恢复前必须移除。调度日志会被新运行覆盖；旧日志仍在压缩包中。

恢复后先按上级 README 的 `retry_invalid_docker_tail.py` 命令重测 rows 4128–4159 中无有效 pytest 输出的任务，再继续 Docker tail 后续批次。检查点包含原始失败批次、单条复现日志和重测结果。

## 2026-12-11 新节点续跑记录

已在 `chushi@asrock-1w300-e0-3.mkm.dcgpu` 克隆仓库，验证 `2026-12-10-2050/checkpoint.sha256` 并解压到 `/tmp/r2e-oracle-verified`。新节点只有系统 Python 3.10，因此用用户目录安装 Python 3.12：

```bash
python3 -m venv /home/chushi/r2e-oracle-venv310
/home/chushi/r2e-oracle-venv310/bin/python -m pip install uv
/home/chushi/r2e-oracle-venv310/bin/uv python install 3.12
/home/chushi/.local/bin/python3.12 -m venv /home/chushi/r2e-oracle-venv
/home/chushi/r2e-oracle-venv310/bin/uv pip install --python /home/chushi/r2e-oracle-venv/bin/python -r /home/chushi/mimodata/uni-agent-oracle/r2e-verified-oracle/requirements.txt
```

已应用 `uni_agent_e2b_rebuild.patch` 和 `uni_agent_pandas_pytest.patch`。Docker rows 4128–4159 的 15 条无效结果已精确重测，全部通过，因此 Docker rows 4096–4159 为 64/64。后续 Docker tail 从 row 4160 继续，批次 32、并发 32。E2B SDK 和 DNS 代理已准备，但启动中段需要在新节点配置 `/home/chushi/.config/e2b/api_key`，权限 `600`。

用户要求先将全部 4,517 条各执行一次，最后再集中重测真实失败项。

## 2026-12-11 今日收工状态

已生成并推送 `2026-12-11-1330/` 检查点，SHA256 已核对。累计 **1,695/4,517** 条完成：**1,669 通过、26 失败**。Docker 前段 664 条、尾段 421 条均已执行完毕；E2B 中段完成 610 条，尚有 **2,822 条**。今天不重测失败项。新节点没有 E2B Key，因而中段未在新节点续跑；当前没有 Oracle 执行器运行。用户已要求停止今日工作，半小时汇报和 19:00 自动检查点均已取消。

继续时优先使用最新 `2026-12-11-1330/` 检查点。若仍在同一节点，数据已在 `/tmp/r2e-oracle-verified`，只需配置 `/home/chushi/.config/e2b/api_key`（权限 `600`），确认 E2B DNS 代理运行，再启动上方的 `run_e2b_oracle.py` 命令；执行器会跳过已有结果。若换节点，先按上面的解压与环境安装步骤恢复，但把检查点目录改为 `2026-12-11-1330`。全量跑完后再统一分析和重测失败项（目前 26 条）。
