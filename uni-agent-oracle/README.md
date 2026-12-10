# 用 uni-agent 跑 Harbor Oracle

在分配的 Linux 作业节点上运行。本目录复现 UltraCyber `dev_100` 中两条已验证的防御性修复任务 `format-code-task-001157` 和 `format-code-task-001457`。脚本按任务 ID 和文件摘要选取这两个版本，数据集中其余任务不会进入 Oracle 批次。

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

## 输入是任务压缩包

从数据集的 split 索引选择任务 ID。UltraCyber 的 `dev_100.jsonl` 是索引，归档是单独的文件。官方仓库的 `tasks_new/` 提供下面这两个任务包。

```bash
mkdir -p "$work/archives"
base=https://huggingface.co/datasets/harness-hub/UltraCyber/resolve/main/tasks_new
for id in format-code-task-001157 format-code-task-001457; do
  curl -fsSL "$base/$id.tar.gz" -o "$work/archives/$id.tar.gz" || exit 1
done

bash uni-agent-oracle/run-oracle.sh "$work/uni-agent" "$work/from-archives" 2 \
  --archive "$work/archives/format-code-task-001157.tar.gz" \
  --archive "$work/archives/format-code-task-001457.tar.gz"
```

`--archive` 可重复。脚本在运行目录中解包 `.tar`、`.tar.gz` 或 `.tgz`，按 `task.toml` 定位任务，核对文件摘要，再生成包含绝对 `task_path` 的 `tasks.parquet`。脚本会把临时解包目录清理掉，保留已选任务的副本。

## 输入是已展开的目录或其他格式

如果数据集已经提供 Harbor 任务目录，将 `--tasks-dir` 指向这些目录的父目录。单个任务也可以直接指定。下面复用上一次运行保留的目录，可用作目录输入的验证。

```bash
bash uni-agent-oracle/run-oracle.sh "$work/uni-agent" "$work/from-directories" 2 \
  --tasks-dir "$work/from-archives/tasks"
```

如果数据集只有 JSONL 或 Parquet 行，先确认它们是任务索引还是完整任务内容。索引里的任务 ID 或归档引用用于定位真正的 Harbor 任务包。完整任务内容则需要按 Harbor 规范整理为任务目录，通常包含 `task.toml`、`instruction.md`、环境定义、`solution/solve.sh` 和 `tests/test.sh`。随后给 uni-agent 建立引用这些任务目录的 Parquet 索引。已有 uni-agent 索引时，应先确认其中的 `task_path` 在运行节点可读。此目录的启动器仅运行上述已核对的任务版本。 [Harbor 任务规范](https://github.com/harbor-framework/harbor/blob/main/skills/create-task/SKILL.md) · [uni-agent recipe](https://github.com/verl-project/uni-agent/blob/dsv4f_recipe/examples/dsv4_rl/README.md)

## 检查结果

汇总与逐任务结果在运行目录的 `results.json`，每个 trial 的日志在 `logs/`。判断 Oracle 成功时同时看 `eval_completed` 和 `reward`。参考解通过的预期结果是 `eval_completed: true`、`reward: 1.0`。镜像拉取失败、容器启动失败和 verifier 报错应作为运行错误排查。

调用中的第三个参数控制并发。这两条样本用 `2` 即可。批量验收更大的任务集时，根据镜像拉取速度、CPU 和内存调并发。首次接入或更换镜像、verifier 后，先做小批预检。每次运行用一个新的输出目录。用于长期验收的 JSON 结果应复制到持久存储。
