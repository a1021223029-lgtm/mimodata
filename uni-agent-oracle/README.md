# 用 uni-agent 跑 Harbor Oracle

在分配的 Linux 作业节点上运行。`prepare_tasks.py` 根据传入的 manifest 选择已审阅的任务并生成 Parquet。示例 manifest 包含两条 UltraCyber `dev_100` 防御性修复任务。其他数据集使用自己的清单即可。

本目录的 `parallel_infer_api.py` 是 uni-agent 提交 `57968542cab253bb02db7c323b20431eb899c538` 的原样副本，随附 `LICENSE.uni-agent`。运行时仍从同版本 checkout 导入 `uni_agent` 包。 [上游脚本](https://github.com/verl-project/uni-agent/blob/57968542cab253bb02db7c323b20431eb899c538/examples/inference/parallel_infer_api.py)

## 准备环境

需要 Python 3.12、可用的 Docker 和 Compose，以及 Harbor CLI。用同一个虚拟环境运行 `python` 和 `harbor`。以下命令假设已处在作业节点的 Bash shell 中，且 `/tmp` 允许写入和执行。

```bash
docker info --format '{{.ServerVersion}} {{.DockerRootDir}}'
docker compose version

work=$(mktemp -d /tmp/uni-agent-oracle.XXXXXX)
git clone --branch dsv4f_recipe https://github.com/verl-project/uni-agent.git "$work/uni-agent"
git -C "$work/uni-agent" checkout 57968542cab253bb02db7c323b20431eb899c538
python3 -m venv "$work/venv"
source "$work/venv/bin/activate"
python -m pip install 'harbor==0.28.0' 'ray==2.61.0' 'datasets==5.2.0' \
  hydra-core pyzmq pillow cachetools fastapi uvicorn pandas xxhash
```

下面的命令在 `mimodata` 根目录执行。任务副本、缓存和结果都写入新建的运行目录。选择 `/tmp` 或集群提供的 scratch，确保任务和 Docker 挂载源位于用户 home 之外。Oracle 通过 uni-agent 的 `parallel_infer_api.py` 调用 Harbor，执行任务中的参考解和 verifier。命令提供占位 URL 以满足 uni-agent 参数检查。Oracle 无需模型权重、模型服务或 GPU。

## 1. 从压缩包生成 Parquet

从数据集的 split 索引选择任务 ID。UltraCyber 的 `dev_100.jsonl` 是索引，归档是单独的文件。官方仓库的 `tasks_new/` 提供下面这两个任务包。

```bash
mkdir -p "$work/archives" "$work/from-archives"
base=https://huggingface.co/datasets/harness-hub/UltraCyber/resolve/main/tasks_new
for id in format-code-task-001157 format-code-task-001457; do
  curl -fsSL "$base/$id.tar.gz" -o "$work/archives/$id.tar.gz" || exit 1
done

python uni-agent-oracle/prepare_tasks.py \
  --manifest uni-agent-oracle/examples/ultracyber-dev-reviewed.json \
  --run-dir "$work/from-archives" \
  --archive "$work/archives/format-code-task-001157.tar.gz" \
  --archive "$work/archives/format-code-task-001457.tar.gz"
```

`--archive` 可重复。脚本解包 `.tar`、`.tar.gz` 或 `.tgz`，按 `task.toml` 定位任务，核对文件摘要，然后生成 `$work/from-archives/tasks.parquet`。索引中的 `task_path` 指向 `$work/from-archives/tasks/` 下的任务副本，运行 Oracle 前请保留该目录。

## 2. 用已有 Parquet 直接运行 `parallel_infer_api.py`

下面直接使用上一步生成的索引。也可把 `parquet` 改为之前生成的、指向已审阅任务的 uni-agent Parquet。确认索引里的绝对 `task_path` 在当前作业节点仍然有效，且位于用户 home 之外。把索引单独复制到另一台机器时，原有绝对路径不会自动更新。

```bash
parquet="$work/from-archives/tasks.parquet"
run=$(mktemp -d "$work/oracle-run.XXXXXX")
mkdir -p "$run/tmp"
ray_tmp=$(mktemp -d /tmp/uaray.XXXXXX)

(
  unset RAY_ADDRESS
  export PYTHONPATH="$work/uni-agent${PYTHONPATH:+:$PYTHONPATH}"
  export TMPDIR="$run/tmp" RAY_TMPDIR="$ray_tmp" HF_HOME="$run/huggingface"
  export NUM_WORKERS=2

  python uni-agent-oracle/parallel_infer_api.py \
    --data-path "$parquet" \
    --task-config uni-agent-oracle/oracle-docker.yaml \
    --base-url http://unused.invalid/v1 \
    --concurrency 2 \
    --log-dir "$run/logs" \
    --result-path "$run/results.json"
)
```

想把生成索引和启动合成一条命令时，可以用同目录的 `run-oracle.sh`。依次传入 uni-agent checkout、新运行目录、并发数、`--manifest` 和输入路径。它调用的也是上面这份 `parallel_infer_api.py`。

## 输入是已展开的目录或其他格式

如果数据集已经提供 Harbor 任务目录，用 `--tasks-dir` 代替 `--archive`。参数可以是单个任务目录，也可以是包含整个批次的父目录。生成索引以后，按第 2 节运行。

```bash
mkdir -p "$work/from-directories"
python uni-agent-oracle/prepare_tasks.py \
  --manifest uni-agent-oracle/examples/ultracyber-dev-reviewed.json \
  --run-dir "$work/from-directories" \
  --tasks-dir "$work/from-archives/tasks"
```

如果数据集只有 JSONL 或 Parquet 行，先确认它们是任务索引还是完整任务内容。索引里的任务 ID 或归档引用用于定位真正的 Harbor 任务包。普通表格里的任务内容需要先整理成 Harbor 目录，通常包含 `task.toml`、`instruction.md`、环境定义、`solution/solve.sh` 和 `tests/test.sh`。 [Harbor 任务规范](https://github.com/harbor-framework/harbor/blob/main/skills/create-task/SKILL.md) · [uni-agent recipe](https://github.com/verl-project/uni-agent/blob/dsv4f_recipe/examples/dsv4_rl/README.md)

## 为其他数据集创建清单

复制 `examples/ultracyber-dev-reviewed.json` 的结构。`dataset` 是结果里使用的数据集标识，`tasks` 的键是任务目录名，值是对应目录的 SHA-256 摘要。把已审阅的普通软件任务或防御性回归任务加到清单里。下列命令只读取一个任务目录来计算摘要。

```bash
task_dir=/path/to/reviewed-harbor-task
PYTHONPATH=uni-agent-oracle python -c \
  'import sys; from pathlib import Path; from prepare_tasks import task_digest; print(task_digest(Path(sys.argv[1])))' \
  "$task_dir"
```

把新清单的路径传给 `--manifest`。任务文件变更会使摘要失配，应重新审阅该版本。批次中缺少清单上的任务会报错。留档时一起保存 manifest、Parquet 引用的任务目录和结果 JSON。

## 检查结果

汇总与逐任务结果在运行目录的 `results.json`，每个 trial 的日志在 `logs/`。判断 Oracle 成功时同时看 `eval_completed` 和 `reward`。参考解通过的预期结果是 `eval_completed: true`、`reward: 1.0`。镜像拉取失败、容器启动失败和 verifier 报错应作为运行错误排查。

调用中的第三个参数控制并发。这两条样本用 `2` 即可。批量验收更大的任务集时，根据镜像拉取速度、CPU 和内存调并发。首次接入或更换镜像、verifier 后，先做小批预检。每次运行用一个新的输出目录。用于长期验收的 JSON 结果应复制到持久存储。
