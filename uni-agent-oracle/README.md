# 用 uni-agent 跑 Harbor Oracle 和 NOP

`tools/` 放通用任务预处理脚本，`configs/` 放 Oracle 和 NOP 的 E2B、Docker 配置，`patches/` 放上游补丁。`ultracyber/` 保存 UltraCyber 的授权策略盘点脚本和示例清单。`ultraterminal/` 保存 UltraTerminal 的运行说明与结果，`r2e-verified-oracle/` 保存 R2E 独立流程。

[UltraTerminal 操作步骤](internal/ultraterminal-runbook.md)包含 E2B 安装和密钥配置、单条验证、按任务 ID 批量跑，以及合并 Oracle 和 NOP 分数的完整命令。本页说明怎样从不同的输入格式得到那两轮共用的 Parquet。

筛重后的 R2E-Gym Verified Oracle 使用独立的 Docker 流程，见 [R2E Oracle 操作步骤](r2e-verified-oracle/README.md)。

## 准备环境

在 Linux 作业节点的 `mimodata` 根目录执行。先完成 [E2B 环境准备](internal/ultraterminal-runbook.md#准备-e2b-环境)，保留 `$work`、`$checkout`、`$tools_dir` 和 `$entrypoint`，后续命令会用到这些变量。使用 Docker 时，按 [Docker 配置](internal/ultraterminal-runbook.md#使用-docker)选择对应的 YAML，并将任务目录和挂载源放在用户 home 之外。

## 输入格式

### 已展开的 Harbor 任务目录

给定一个任务目录，或一个包含多个任务目录的父目录，用 `harbor_preprocess.py` 直接做索引。也可以传入 `--task-ids-file`，每行一个已审阅的完整任务 ID。

```bash
task_root=$(realpath /path/to/reviewed-harbor-tasks)
ids_file=$(realpath /path/to/reviewed-task-ids.txt)
run=$(mktemp -d "$work/from-directories.XXXXXX")

python "$tools_dir/tools/harbor_preprocess.py" \
  --task-root "$task_root" \
  --task-ids-file "$ids_file" \
  --local-save-dir "$run/index"

parquet="$run/index/harbor_$(basename "$task_root").parquet"
```

### 已有一批压缩包

把 `.tar`、`.tar.gz`、`.tgz` 放在同一个父目录下。`--archives-dir` 递归发现压缩包，`--manifest` 指定这批已审阅的任务与摘要。脚本核对摘要，解包符合清单的任务，再写出一份 Parquet。只处理几个包时，可改用可重复的 `--archive`。

```bash
archives=/path/to/harbor-archives
manifest=/path/to/reviewed-manifest.json
run=$(mktemp -d "$work/from-archives.XXXXXX")

python "$tools_dir/tools/prepare_tasks.py" \
  --manifest "$manifest" \
  --run-dir "$run" \
  --archives-dir "$archives"

parquet="$run/tasks.parquet"
```

给新数据集写 manifest 时，可参考 [示例清单](ultracyber/ultracyber-dev-reviewed.json)。`dataset` 是结果里的数据集标识，`tasks` 将任务 ID 映射到任务目录摘要。以下命令计算一个已审阅任务目录的摘要。

```bash
task_dir=/path/to/reviewed-harbor-task
PYTHONPATH="$tools_dir/tools" python -c \
  'import sys; from pathlib import Path; from prepare_tasks import task_digest; print(task_digest(Path(sys.argv[1])))' \
  "$task_dir"
```

### JSONL 索引

UltraTerminal 的 `data/tasks.jsonl` 一行是一条任务的索引记录。根据 `task_repo`、`task_revision` 和 `task_path` 找到实际任务包，下载或解包到本地后再建索引。已有本地的包，可以按 [pool 筛选示例](internal/ultraterminal-runbook.md#用-jsonl-的-pool-生成-parquet)传入 `--task-index` 和 `--pool`。已经筛出了任务 ID，则使用 `--task-ids-file`。[UltraTerminal 索引字段和任务包说明](https://huggingface.co/datasets/harness-hub/UltraTerminal#download-task-files)

如果 JSONL 或 Parquet 里只有题目、对话或索引字段，先补齐 Harbor 任务文件，包括环境定义、参考解和 verifier。[Harbor 任务格式](https://docs.harborframework.com/tasks/overview)

### 已有 uni-agent Parquet

把 `parquet` 指向已有文件。检查里面的绝对 `task_path` 在作业节点可读。复制 Parquet 时应一起保留它引用的任务目录。

```bash
parquet=$(realpath /path/to/reviewed-harbor.parquet)
```

## 用 Parquet 直接运行

任一输入方式生成 `$parquet` 后，在同一个 Bash shell 中执行下面两条命令。`--task-config` 分别选 Oracle 和 NOP，`--concurrency` 给出该轮的并发上限。若在 E2B 上运行，请先确保 `E2B_API_KEY` 已配置。

```bash
run=$(mktemp -d "$work/from-parquet.XXXXXX")
mkdir -p "$run/oracle" "$run/nop"

RAY_TMPDIR="$(mktemp -d /tmp/uaray.XXXXXX)" \
python "$entrypoint" \
  --data-path "$parquet" \
  --task-config "$tools_dir/configs/oracle-e2b.yaml" \
  --base-url http://unused.invalid/v1 \
  --concurrency 4 \
  --log-dir "$run/oracle/logs" \
  --result-path "$run/oracle/results.json"

RAY_TMPDIR="$(mktemp -d /tmp/uaray.XXXXXX)" \
python "$entrypoint" \
  --data-path "$parquet" \
  --task-config "$tools_dir/configs/nop-e2b.yaml" \
  --base-url http://unused.invalid/v1 \
  --concurrency 4 \
  --log-dir "$run/nop/logs" \
  --result-path "$run/nop/results.json"
```

两轮结束后，按 [汇总结果](internal/ultraterminal-runbook.md#汇总结果)生成同一份逐任务 TSV。长期留档时，将报告、`results.json` 和需要保留的日志复制到持久存储。

## 单独盘点 UltraCyber train 的授权策略任务

本节只针对 UltraCyber 的 `train/authorization_policy`。直接运行 UltraTerminal 时，请用 [UltraTerminal 的单条和批量流程](internal/ultraterminal-runbook.md)，按它自己的任务文件和任务 ID 选取批次。

`batch_authorization.py` 负责把 UltraCyber 训练索引与已发布的授权策略包匹配，并报告缺包。以下命令使用固定版本的索引进行盘点和预处理，再进入上面的 [用 Parquet 直接运行](#用-parquet-直接运行)。若有维护者提供并已审阅的补充包，可以给第二条预处理命令同时加上 `--reviewed-tasks-dir` 和 `--manifest`。

```bash
batch=$(mktemp -d "$work/policy-batch.XXXXXX")
revision=0d387552a129fec6aa32904e11f726b6e597a147
curl -fsSL \
  "https://huggingface.co/datasets/harness-hub/UltraCyber/resolve/$revision/data/train.jsonl" \
  -o "$batch/train.jsonl"

python "$tools_dir/ultracyber/batch_authorization.py" \
  --train-index "$batch/train.jsonl" \
  --run-dir "$batch/inventory" \
  --inventory-only

cat "$batch/inventory/summary.json"

python "$tools_dir/ultracyber/batch_authorization.py" \
  --train-index "$batch/train.jsonl" \
  --run-dir "$batch/prepared" \
  --prepare-only

parquet="$batch/prepared/tasks.parquet"
```

2026-12-10 核对 UltraCyber 公开 `main` 快照时，`train/authorization_policy` 有 4,623 条。UltraTerminal 自己发布的授权策略归档包含 1,000 条，其中 807 条的任务 ID 与这份 UltraCyber 索引重合。剩余 3,816 条是 UltraCyber 的三个合成策略来源，索引保留了当时的 `runs/...` 路径。在本次检查的公开树和授权归档中没有找到这些条目的任务包映射。看 `tasks.csv` 和 `summary.json` 可以区分缺映射、下载或校验错误以及准备成功的任务。[UltraCyber 公开训练索引快照](https://huggingface.co/datasets/harness-hub/UltraCyber/blob/8bb5d94c2bdf27fccf1bb4da6fe74e9b0173a336/data/train.jsonl) · [UltraCyber 公开文件树](https://huggingface.co/datasets/harness-hub/UltraCyber/tree/8bb5d94c2bdf27fccf1bb4da6fe74e9b0173a336) · [UltraTerminal 授权策略归档](https://huggingface.co/datasets/harness-hub/UltraTerminal/blob/main/bundles/cyber-authorization.tar.gz)
