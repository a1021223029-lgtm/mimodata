# 用 uni-agent 跑 Harbor Oracle

UltraTerminal 的单条验证、完整授权策略批次和结果对照，见 [UltraTerminal README](ultraterminal/README.md)。

要整批验证 UltraCyber `train` 的授权策略任务，请直接看[批量验证 UltraCyber train 授权策略](#批量验证-ultracyber-train-授权策略)。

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

### 本地已有一批任务包

把这一批的压缩包放到同一个父目录，子目录也可以。`--archives-dir` 会递归收集所有 `.tar`、`.tar.gz` 和 `.tgz`，无需在命令里逐条填写任务 ID 或包名。manifest 列的是本次已审阅、需要入表的任务，准备方式见[清单说明](#为其他数据集创建清单)。

```bash
archives=/path/to/harbor-archives
manifest=/path/to/reviewed-manifest.json
mkdir -p "$work/from-archives"

python uni-agent-oracle/prepare_tasks.py \
  --manifest "$manifest" \
  --run-dir "$work/from-archives" \
  --archives-dir "$archives"
```

如果只想传入指定的几个包，可改用可重复的 `--archive`。脚本按 `task.toml` 定位任务，核对文件摘要，再将符合清单的任务合并到一份 `$work/from-archives/tasks.parquet`。索引中的 `task_path` 指向 `$work/from-archives/tasks/` 下的任务副本，运行 Oracle 前请保留该目录。

### 直接从公开授权策略归档生成整批 Parquet

这个命令会读取 UltraCyber 的整份 `train.jsonl`，筛选授权策略池，再从已核对的 UltraTerminal 公开归档中收集完整任务。无需手写任务 ID 或 manifest。`--prepare-only` 仅生成索引和盘点报告。当前公开归档覆盖 **807 条**训练授权策略任务，实际覆盖以 `summary.json` 为准。

```bash
python uni-agent-oracle/batch_authorization.py \
  --run-dir "$work/policy-parquet" \
  --prepare-only
```

输出是 `$work/policy-parquet/tasks.parquet`，可直接用于下节。其余索引记录的包状态在同目录的 `tasks.csv`。

## 2. 用已有 Parquet 直接运行 `parallel_infer_api.py`

下面直接使用上一步生成的索引。也可把 `parquet` 改为之前生成的、指向已审阅任务的 uni-agent Parquet。确认索引里的绝对 `task_path` 在当前作业节点仍然有效，且位于用户 home 之外。把索引单独复制到另一台机器时，原有绝对路径不会自动更新。

```bash
parquet="$work/from-archives/tasks.parquet"  # 若使用公开归档，改为 "$work/policy-parquet/tasks.parquet"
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

如果数据集已经提供 Harbor 任务目录，用 `--tasks-dir` 代替 `--archives-dir`。参数可以是单个任务目录，也可以是包含整个批次的父目录。生成索引以后，按第 2 节运行。

```bash
mkdir -p "$work/from-directories"
manifest=/path/to/reviewed-manifest.json
python uni-agent-oracle/prepare_tasks.py \
  --manifest "$manifest" \
  --run-dir "$work/from-directories" \
  --tasks-dir /path/to/harbor-tasks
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

## 批量验证 UltraCyber train 授权策略

### 脚本执行顺序

1. **`batch_authorization.py` 读训练索引。** 筛选 `split=train` 和 `pool=authorization_policy`，为每条记录保留 `task_id`、`source_dataset` 和 `bundle_path`。这样既能确定批次范围，也能在报告里保留缺包的任务。
2. **同一脚本取得任务文件。** 有本地已审阅的任务目录时，先复用 `prepare_tasks.py` 中的 manifest 和摘要校验逻辑。其余 UltraTerminal 任务从公开的授权策略归档取包。脚本校验整个归档的 SHA-256，只解出训练名单中匹配的任务，再检查 Harbor 配置、参考解和 verifier 文件是否齐全。
3. **同一脚本生成 `tasks.parquet`。** 复用 `prepare_tasks.py` 的索引行格式，每行的绝对 `task_path` 指向这次运行目录里的任务副本。这一步把公开索引中的来源记录变成节点上可执行的 Harbor 路径。批量运行时只需调用 `batch_authorization.py`。
4. **上游 `parallel_infer_api.py` 执行两轮。** 第一轮启用 Oracle，第二轮启用 NOP。同一份 Parquet、两个独立的 Docker trial 环境和结果目录。Oracle 运行参考解后由 verifier 评分，预期 `1.0`。NOP 从干净环境直接进入 verifier，预期 `0.0`。这样才能分别检测参考解能否通过以及空白提交能否被拦下。 [Terminal-Bench 验收流程](https://github.com/harbor-framework/terminal-bench/blob/main/docs/TASK_REVIEW_AUTOMATION.md)
5. **`batch_authorization.py` 按任务汇总。** 盘点后写一次报告，每轮完成后更新。两轮 verifier 都正常完成且分数符合预期，任务才记为 `passed`。无法取得任务包和容器或 verifier 执行失败分别记录。

### 第一步：在作业节点准备环境

在计算节点检出 `mimodata`，进入仓库根目录，按[准备环境](#准备环境)激活 venv，保留其中的 `$work/uni-agent`。在该节点确认 `docker info` 和 `docker compose version` 都成功。后面的命令在 `/tmp` 创建工作目录，使待运行的任务目录和 Docker 挂载源位于 `/home/chushi` 之外。要保留长期结果时，把报告复制到持久存储。

### 第二步：下载训练索引并盘点任务包

先单独盘点一次，确认计划覆盖多少任务。这个步骤下载和检查归档，生成报告，到这里还没有创建 Docker trial。

```bash
batch=$(mktemp -d /tmp/policy-batch.XXXXXX)
revision=0d387552a129fec6aa32904e11f726b6e597a147
curl -fsSL \
  "https://huggingface.co/datasets/harness-hub/UltraCyber/resolve/$revision/data/train.jsonl" \
  -o "$batch/train.jsonl"

python uni-agent-oracle/batch_authorization.py \
  --train-index "$batch/train.jsonl" \
  --run-dir "$batch/inventory" \
  --inventory-only

cat "$batch/inventory/summary.json"
```

实测这个授权策略池有 **4,623 条**，其中 **807 条完整公开包**来自 UltraTerminal，另有 **3,816 条**的历史路径没有对应的公开归档映射。`$batch/inventory/tasks.csv` 可以按 `package_status` 查询每一条。 [原始训练索引](https://huggingface.co/datasets/harness-hub/UltraCyber/blob/v1.2-multifile-clean/data/train.jsonl) · [UltraTerminal 公开授权任务包](https://huggingface.co/datasets/harness-hub/UltraTerminal/blob/main/bundles/cyber-authorization.tar.gz)

### 第三步：运行整批 Oracle 和 NOP

复用上一步的 `train.jsonl` 快照，指定一个新的输出目录。脚本会重新校验任务包并在新目录建立 Parquet，确保其中的绝对路径指向这次批次的任务副本。`--concurrency 8` 表示每轮最多同时运行 8 个 Docker trial，`--workers 4` 是 uni-agent 的 Ray worker 上限。

```bash
python uni-agent-oracle/batch_authorization.py \
  --train-index "$batch/train.jsonl" \
  --checkout "$work/uni-agent" \
  --run-dir "$batch/run" \
  --concurrency 8 \
  --workers 4
```

### 第四步：看任务级结果和缺包情况

```bash
cat "$batch/run/summary.json"
```

- `tasks.csv` 每题一行，包含来源、任务包状态、Oracle 和 NOP 的 reward 与错误。
- `summary.json` 汇总本次盘点和验收结果。盘点结束后可以先看 `packages`，两轮完成后看 `pairs`。
- `oracle/driver.log` 和 `nop/driver.log` 记录运行进度。各自的 `results.json` 和 `logs/` 保存 uni-agent 结果和 Harbor 日志。
- `no_public_bundle_mapping` 表示当前没有找到该条目的公开包位置。`public_bundle_error` 表示找到了归档来源，但下载或摘要校验失败。`execution_error` 表示拿到了包，实际试跑出现错误。

### 为什么作者能验证，这里却找不到包？

UltraCyber 的数据卡记录了发布方当时运行 Oracle 和 NOP 的结果。当时运行者环境里有任务文件，公开索引记录的是任务 ID、验证结果和包的来源。比如部分合成策略任务的 `bundle_path` 形如 `runs/cyber-grpo/batch-0023/strengthened/tasks/...`。这是历史运行目录的相对路径。我核对了公开 `main`、`v1.2-multifile-clean` 和 `v1.1-qwen4-complete` 的文件树，其中都没有公开的 `runs/` 目录。这只能说明当前没有公开下载映射，无法判断归档是否还保存在作者的其他存储中。另有 807 条在 UltraTerminal 发布了独立归档，因此可以重跑。 [UltraCyber 数据卡](https://huggingface.co/datasets/harness-hub/UltraCyber) · [UltraCyber 公开文件树](https://huggingface.co/datasets/harness-hub/UltraCyber/tree/main) · [UltraTerminal 归档说明](https://huggingface.co/datasets/harness-hub/UltraTerminal)

如果从维护者拿到了缺失的任务包，审阅后把 Harbor 目录放在一个父目录下，每个子目录以 `task_id` 命名，按[清单说明](#为其他数据集创建清单)生成 manifest。用同一个 `train.jsonl` 快照和新的运行目录提交补充批次。脚本优先使用摘要匹配的本地任务，再补齐公开包。

```bash
python uni-agent-oracle/batch_authorization.py \
  --train-index "$batch/train.jsonl" \
  --checkout "$work/uni-agent" \
  --run-dir "$batch/run-with-local-bundles" \
  --reviewed-tasks-dir /path/to/reviewed-harbor-tasks \
  --manifest /path/to/reviewed-manifest.json \
  --concurrency 8 \
  --workers 4
```
