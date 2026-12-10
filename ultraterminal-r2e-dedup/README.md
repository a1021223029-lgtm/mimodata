# UltraTerminal 全量任务与 R2E Verified 筛重

本目录比较固定版本的 [UltraTerminal](https://huggingface.co/datasets/harness-hub/UltraTerminal) **整个** `data/tasks.jsonl`（4,923 条任务，所有 pool）与 [R2E-Gym-Subset-Verified](https://huggingface.co/datasets/PrimeIntellect/R2E-Gym-Subset-Verified) 的整个 `train` split（4,522 条）。最初链接中的 `agronholm__exceptiongroup...` 只是一条 UltraTerminal 任务；本报告已经改为全量对全量。

## 结果

| 项目 | 数量 |
| --- | ---: |
| UltraTerminal 任务 | 4,923 |
| R2E `train` 行 | 4,522 |
| 完全相同的问题文本或完整提交 | 0 |
| 召回的疑似重复任务对 | 274 |
| 涉及的 R2E 行 | 202 |
| 保守隔离的语义重叠 R2E 行 | 5 |
| 筛后 R2E `train` | **4,517** |

5 条排除项是 R2E 原始行号 **1077、1233、3829、4228、4401**。其中 3829、4401、4228 与 UltraTerminal 的 pandas `Categorical.min/max`、`numeric_only/skipna` 任务有相同 API 或缺失值行为；1077、1233 与 UltraTerminal 的 `irr` 无实数解任务有紧密的行为及代码谱系关联。这里采用保守隔离：它们不一定是字节相同的任务，但不应直接用于与 UltraTerminal 隔离评测相邻的训练。具体理由在 [review-decisions.json](review-decisions.json)。

其余 197 个候选 R2E 行保留。高分候选检查了标题、项目/API 与预期行为；较低分候选按来源与词汇重叠规则筛查。这是任务级筛重，不能证明代码片段、测试或其他训练语料完全没有交叉。若需要严格的零泄漏证明，应对保留候选再做独立人工复核和代码级比对。

## 专业筛重流程与可复用部分

1. **固定输入。** UltraTerminal revision `bcf9795872190c41f407e20f54dbb053e0b2c298`，R2E revision `b91b703c6e6d4000e609b931bafad193d226ebe0`；报告存储来源和行数。不要用会变化的 `main` 直接复跑。
2. **完整清点。** [ultra_rows.csv](ultra_rows.csv) 记录每条 UltraTerminal 任务的 ID、pool、来源和指令指纹；[rows.csv](rows.csv) 记录每条 R2E 行的仓库、提交、问题指纹、最高相似任务和最终决定。
3. **确定性匹配。** 规范化完整问题文本、完整 Git 提交用于硬匹配；相同仓库谱系作为候选线索。只有足够强的证据可自动排除。
4. **召回疑似重复。** 两侧问题文本做 TF-IDF 余弦相似度比较，阈值 `0.35`；[candidate_pairs.csv](candidate_pairs.csv) 保留分数、来源及两侧短摘录；完整原文可按固定版本与行号回源。相似度只是召回线索，不能单独决定删除。
5. **记录裁决并应用。** [review-decisions.json](review-decisions.json) 对每个候选 R2E 行保留决定及理由；[apply_review.py](apply_review.py) 校验候选覆盖率并生成 [exclusions.json](exclusions.json) 和最终 [report.json](report.json)。排除清单记录原始行号和完整提交，供数据生成时再次校验。

`audit.py` 的匹配与证据输出流程可复用。换数据集时，应为新来源编写字段适配器，检查仓库别名和提交语义，重新确定阈值及人工裁决；固定版本和预期行数也需要更新。当前 `materialize.py` 专用于 R2E 的 Parquet 格式。

## 仓库中需要提交的文件

提交本目录的 README、`audit.py`、`apply_review.py`、`materialize.py`、`requirements.txt`、两份逐行 CSV、`candidate_pairs.csv`、`report.json`、`review-decisions.json`、`exclusions.json`，以及 Oracle/NOP 使用的两份 YAML 与 `r2e-nop.patch`。本地生成的 `generated/` 已被忽略。不要把上游约 940 MB 的原始 R2E 数据或 Hugging Face 缓存提交进 Git；上游数据卡未声明数据集许可证，重新分发原始数据前要另行核对权利。

## 复跑审计

在 Python 3.12 环境、本目录中运行：

```bash
python -m pip install -r requirements.txt
python audit.py
python apply_review.py
```

第一步从两个固定 revision 重建候选文件、原始硬匹配报告和清单；第二步校验并应用已记录的裁决。**更换数据、版本或阈值后，应先重新审查并更新 `review-decisions.json`，再运行第二步**；候选覆盖不一致时脚本会失败。

## 生成筛后的 R2E 数据

```bash
python materialize.py --output-dir /path/to/scratch/r2e-dedup --uni-agent
```

输出 `r2e_verified_dedup_train.parquet`（R2E 原始字段，4,517 行）和 `r2e_verified_dedup_uni_agent.parquet`（Uni-Agent Task Config）。脚本重新核对固定版本、4,522 条源行及每个排除项的仓库和完整提交，不一致就停止。可先加 `--limit 1` 试生成一行；该参数只限制输出，首次仍需下载完整源数据以验证源行数。需要足够的下载缓存和输出空间。

如只需要原始字段 Parquet，去掉 `--uni-agent`。若要用 Hugging Face 原始 R2E 数据自行筛选，应按 `exclusions.json` 的 `row_index` 排除，而不是按列表位置重新编号。

## 从 Hugging Face 获取筛后数据

当前 HF 只有原始 R2E 数据集；筛后 4,517 条尚未作为独立 HF 数据集发布。因此现在可以一条命令从固定版本的 HF 来源**生成筛后数据**，但首次运行仍会传输完整源数据：

```bash
python ultraterminal-r2e-dedup/materialize.py --output-dir /scratch/r2e-filtered --uni-agent
```

这条命令在 `mimodata` 仓库根目录执行；完成后只使用 `/scratch/r2e-filtered/r2e_verified_dedup_train.parquet` 或同目录的 `r2e_verified_dedup_uni_agent.parquet`。如果要求网络上也只下载筛后的 4,517 条，必须先将筛后 Parquet 发布到一个新的、获准再分发的 HF 数据集仓库；当前仓库没有这样的远程地址，不能给出真实可用的直接下载命令。

### 已读取原始 R2E 后的最短筛法

在 `mimodata` 根目录运行以下 Python 代码，按原始行号剔除 5 条：

```python
import json
from pathlib import Path
from datasets import load_dataset

drop = {x["row_index"] for x in json.loads(Path("ultraterminal-r2e-dedup/exclusions.json").read_text(encoding="utf-8"))}
raw = load_dataset("PrimeIntellect/R2E-Gym-Subset-Verified", revision="b91b703c6e6d4000e609b931bafad193d226ebe0", split="train")
filtered = raw.select([i for i in range(len(raw)) if i not in drop])
assert len(filtered) == 4517
filtered.to_parquet("r2e-filtered.parquet")
```

这是最短示例；正式生成建议运行 `materialize.py`，它还会逐项验证被排除行的仓库名和完整提交，防止源数据版本错位。

## Oracle / NOP 测试

固定的 [Uni-Agent 提交 `57968542`](https://github.com/verl-project/uni-agent/tree/57968542cab253bb02db7c323b20431eb899c538) 支持 R2E Oracle；NOP 需要先在该 checkout 应用 [补丁](r2e-nop.patch)：

```bash
git -C /path/to/uni-agent apply --check /path/to/this-folder/r2e-nop.patch
git -C /path/to/uni-agent apply /path/to/this-folder/r2e-nop.patch
export PYTHONPATH=/path/to/uni-agent${PYTHONPATH:+:$PYTHONPATH}
```

在 `mimodata` 仓库根目录运行现有 `uni-agent-oracle/parallel_infer_api.py`。Oracle 和 NOP 都使用同一份筛后 Uni-Agent Parquet，分别传入 [oracle-r2e-docker.yaml](oracle-r2e-docker.yaml)、[nop-r2e-docker.yaml](nop-r2e-docker.yaml)，并使用不同的日志及结果目录。 仓库中的 `uni-agent-oracle/run-oracle.sh` 接收 UltraTerminal 任务归档并固定使用 UltraTerminal 配置，不能直接接收这份 R2E Parquet；R2E 使用下层通用执行器。先各跑 `--limit 1 --concurrency 1`，确认 Docker 镜像、测试和评分都能工作，再扩大到全量。NOP 测试失败属于正常结果之一；解读时结合 `eval_report.test_status` 与执行日志，不能只看 `eval_completed`。

UltraTerminal 任务自身有各自的 `usage` 和 `training_admissible` 标记；筛重不改变其训练许可或评测隔离要求。
