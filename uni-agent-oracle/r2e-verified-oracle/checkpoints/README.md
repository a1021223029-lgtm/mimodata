# R2E Oracle 检查点与次日续跑

`2026-12-10-1815/` 是预演备份；`2026-12-10-2030/` 是预约结束前的最终备份（生成后出现）。每个目录的 `checkpoint.tar.gz` 包含筛后 **4,517 条** Uni-Agent 任务 Parquet、已完成批次的输入与结果、逐题日志、汇总、运行设置和调度日志。`checkpoint-manifest.json` 记录保存时间、完成数、通过数、失败数和任务文件 SHA256；`checkpoint.sha256` 校验压缩包。

原始 R2E Parquet、Hugging Face 缓存和 Docker 镜像不属于运行进度，未放入 Git；原始数据版本及筛重规则固定在上级目录的脚本和 README 中。续跑时镜像按需重新拉取。

## 在新预约的机器上恢复

先按 [Oracle README](../README.md) 的第 1、2 步检出代码、固定 Uni-Agent 提交并安装依赖，然后执行：

```bash
mkdir -p /tmp/r2e-oracle-verified/huggingface
cd /home/chushi/mimodata/uni-agent-oracle/r2e-verified-oracle/checkpoints/2026-12-10-2030
sha256sum -c checkpoint.sha256
tar -xzf checkpoint.tar.gz -C /tmp/r2e-oracle-verified
/home/chushi/r2e-oracle-venv/bin/python -c 'import json; p="/tmp/r2e-oracle-verified/full-batched-summary.json"; print(json.load(open(p)))'
rm -f /tmp/r2e-oracle-verified/stop-after-batch
nohup /home/chushi/r2e-oracle-venv/bin/python -u /home/chushi/mimodata/uni-agent-oracle/r2e-verified-oracle/run_batched_oracle.py --batch-size 8 --concurrency 8 --min-free-gib 80 > /tmp/r2e-oracle-verified/orchestrator.log 2>&1 < /dev/null &
```

如果最终备份尚未生成，将目录名换为 `2026-12-10-1815`。执行器按批次目录中已有的 `results.json` 跳过完成的任务，从第一批未完成任务接着跑。`stop-after-batch` 是保存检查点时使用的停止开关，恢复前必须移除。`orchestrator.log` 会被新运行覆盖；旧日志仍在压缩包中。
