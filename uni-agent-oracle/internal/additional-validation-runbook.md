# special-418182：ARVO 与安全待核查任务评测

本目录保存作业 418182 上对 601 条任务（548 条 ARVO + 53 条安全范围待核查）运行的 Oracle 和 NOP 结果。汇总见 [../ultraterminal/additional-validation/results.md](../ultraterminal/additional-validation/results.md)。

## 文件

| 文件 | 内容 |
| --- | --- |
| `../ultraterminal/additional-validation/results.md` | 汇总报告：全量状态、分轮统计、执行错误原因、评测版本 |
| `quality-report.tsv` | 601 题逐题状态、分数、原因和证据路径 |
| `attempts.tsv` | 每次尝试的原始分数、有效性、批次和 trial 路径，共 1,206 条 |
| `summary.json` | 生成时间、数据版本和各状态计数 |
| `dataset-manifest.tsv` | 双通过交付集，548 行 |
| `oracle-nop-passed-task-ids.txt` | 双通过 task ID，每行一个 |
| `oracle-passed-task-ids.txt` | Oracle 单轮通过，作为进度文件 |
| `targets-arvo-ids.txt` | 原始范围：548 条 ARVO |
| `targets-security-ids.txt` | 原始范围：53 条安全范围待核查 |

## 入选条件

同一任务版本的 Oracle 和 NOP 都获得有效结果，依次为 `1.0` 和 `0.0`。有效结果要求 `eval_completed == true`、reward 为有限数值、没有异常记录，并且 verifier 实际启动并完成。执行错误即使日志带了 `0.0` 也不计入。

## 复现

在作业节点上按 [运行说明](ultraterminal-runbook.md) 准备好 `$work`、`$checkout` 和 Python 环境后，用同一份 Parquet 跑两轮。任务根目录是 NFS 上的 `/home/chushi/ut-special/tasks-root/tasks`。

```bash
tools_dir=$(realpath uni-agent-oracle)
entrypoint="$checkout/examples/inference/parallel_infer_api.py"
run=$(mktemp -d "$work/special.XXXXXX")
ids_file=$(realpath uni-agent-oracle/ultraterminal/additional-validation/targets-arvo-ids.txt)

python "$tools_dir/tools/harbor_preprocess.py" \
  --task-root /home/chushi/ut-special/tasks-root/tasks \
  --task-ids-file "$ids_file" \
  --local-save-dir "$run/index"

parquet="$run/index/harbor_tasks.parquet"
test -s "$parquet"

RAY_TMPDIR="$(mktemp -d /tmp/uaray.XXXXXX)" \
python "$entrypoint" \
  --data-path "$parquet" \
  --task-config "$tools_dir/configs/oracle-e2b.yaml" \
  --base-url http://unused.invalid/v1 \
  --concurrency 5 \
  --log-dir "$run/oracle/logs" \
  --result-path "$run/oracle/results.json"
```

NOP 轮把 `--task-config` 换成 `nop-e2b.yaml`，其余参数相同。两轮都用 E2B 后端和并发 5。

## 证据

原始 trial、driver 日志和每批 `results.json` 留在 NFS `/home/chushi/.ultraterminal-resume.zQWlS7/special-418182/`，不在本仓库内。
