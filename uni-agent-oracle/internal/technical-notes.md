# UltraTerminal 环境与评分技术记录

### 同一任务包在 Docker 和 E2B 上的结果

在作业 `401926` 上，用同一数据集版本、校验值一致的原始任务包，在 Docker 和 E2B 上分别跑 Oracle 和 NOP。两个后端都使用 Harbor `0.28.0`，并采用默认镜像构建配置。Docker 的任务与运行目录在 `/tmp`，Harbor 的默认 trial 目录由 uni-agent `uni_agent/tasks/harbor/task.py` 中的 `_TEMP_TRIALS_DIR` 设为 `/tmp/harbor-trials`。

| Task ID | Docker Oracle | Docker NOP | E2B Oracle | E2B NOP |
| --- | --- | --- | --- | --- |
| `task_00137_41c355` | `1.0`，15 项测试通过 | `0.0`，有效评分 | 原始分数 `0.0`，缺少 `/backups/` | 原始分数 `0.0`，同样缺少 `/backups/` |
| `task_00364_d9c817` | `1.0`，17 项测试通过 | `0.0`，有效评分 | 原始分数 `0.0`，缺少 `/app/testdata/empty.bin` | `0.0`，评分完成 |

这两条任务的 Dockerfile 都会执行 `setup.sh` 来准备目录或输入文件。Docker 上两条都双通过。E2B 上复现了初始化产物缺失，评分脚本仍然生成 `0.0`。验收时把有明确缺素材证据的评分记为执行错误，并保留原始分数。这个对照只覆盖上述两条任务。同一任务的最终验收应使用同一后端和环境配置下的 Oracle 与 NOP 结果。

## E2B 跳过任务 Dockerfile 的复现和修复

### 现象和原因

部分任务的 `task.toml` 将 `[environment].docker_image` 指向共享基础镜像，任务自己的数据和目录由 `environment/Dockerfile` 准备。Harbor 默认用声明的镜像构建 E2B 模板，此时跳过任务 Dockerfile 里的 `COPY`、`WORKDIR` 和初始化步骤。例如输入没有被复制到 `/home/user/input` 时，健康检查会超时。`/workspace` 缺失时，E2B 会报 `cwd '/workspace' does not exist`。

### 应用补丁

在[准备 E2B 环境](ultraterminal-runbook.md#准备-e2b-环境)用的同一个 Bash shell 执行。补丁适用于仓库固定的 uni-agent 子模块提交。首次对该 checkout 应用时执行这两行。

```bash
git -C "$checkout" apply --check "$tools_dir/patches/harbor-force-build.patch"
git -C "$checkout" apply "$tools_dir/patches/harbor-force-build.patch"
```

[补丁](../patches/harbor-force-build.patch)在 Harbor 任务配置里新增 `harbor_force_build`，默认 `false`。设为 `true` 时，uni-agent 在调用 `harbor trial start` 时加入 `--force-build`，使 Harbor 使用任务的 Dockerfile 构建 E2B 模板。批量运行时，把这个字段写进需要构建的那一批的 Oracle 和 NOP YAML，两轮继续调用原来的 `parallel_infer_api.py`。

```yaml
- name: harbor
  agent:
    name: oracle
  harbor_env: e2b
  harbor_force_build: true
  add_model_host_to_allowlist: false
```

### 用一个最小任务验证

这个示例使用公开的 Python 基础镜像。唯一的输入文件必须经过 Dockerfile 的 `COPY` 才会出现在 Oracle 参考解读取的位置。命令会比较三次试跑，保留各自的日志和结果。

```bash
repro=$(mktemp -d "$work/force-build-repro.XXXXXX")
fixture="$repro/harbor-force-build-demo"
mkdir -p "$fixture/environment" "$fixture/solution" "$fixture/tests"

cat > "$fixture/task.toml" <<'TASK'
version = "1.0"

[agent]
timeout_sec = 45

[verifier]
timeout_sec = 30

[environment]
docker_image = "python:3.12-slim"
cpus = 1
memory_mb = 1024
storage_mb = 4096
TASK
printf '%s\n' 'Copy the fixture into /tmp/harbor-force-build-demo.answer.' > "$fixture/instruction.md"
printf '%s\n' 'force-build-ok' > "$fixture/environment/fixture.txt"

cat > "$fixture/environment/Dockerfile" <<'DOCKERFILE'
FROM python:3.12-slim
WORKDIR /
COPY fixture.txt /opt/harbor-force-build-demo/fixture.txt
DOCKERFILE

cat > "$fixture/solution/solve.sh" <<'SOLUTION'
#!/bin/bash
set -eu
cp /opt/harbor-force-build-demo/fixture.txt /tmp/harbor-force-build-demo.answer
SOLUTION

cat > "$fixture/tests/test.sh" <<'VERIFIER'
#!/bin/bash
set -eu
mkdir -p /logs/verifier
if grep -qx force-build-ok /tmp/harbor-force-build-demo.answer 2>/dev/null; then
  printf '1\n' > /logs/verifier/reward.txt
else
  printf '0\n' > /logs/verifier/reward.txt
fi
VERIFIER

chmod +x "$fixture/solution/solve.sh" "$fixture/tests/test.sh"

python "$tools_dir/tools/harbor_preprocess.py" \
  --task-root "$fixture" \
  --local-save-dir "$repro/index"
parquet="$repro/index/harbor_harbor-force-build-demo.parquet"

cp "$tools_dir/configs/oracle-e2b.yaml" "$repro/oracle-default.yaml"
cp "$tools_dir/configs/oracle-e2b.yaml" "$repro/oracle-force.yaml"
cp "$tools_dir/configs/nop-e2b.yaml" "$repro/nop-force.yaml"
printf '  harbor_force_build: true\n' >> "$repro/oracle-force.yaml"
printf '  harbor_force_build: true\n' >> "$repro/nop-force.yaml"

for trial in oracle-default oracle-force nop-force; do
  mkdir -p "$repro/$trial"
  RAY_TMPDIR="$(mktemp -d /tmp/uaray.XXXXXX)" \
  python "$entrypoint" \
    --data-path "$parquet" \
    --task-config "$repro/$trial.yaml" \
    --base-url http://unused.invalid/v1 \
    --concurrency 1 \
    --log-dir "$repro/$trial/logs" \
    --result-path "$repro/$trial/results.json"

  jq -r --arg trial "$trial" \
    '.results[] | [$trial, .eval_completed, .reward] | @tsv' \
    "$repro/$trial/results.json"
done
```

对照 `eval_completed` 和 `reward`。用 Harbor 0.28.0 和 E2B 验证时，默认 Oracle 因找不到输入文件而返回 `eval_completed=false`。强制构建后，Oracle 返回 `true / 1.0`，NOP 返回 `true / 0.0`。缺少输入文件的具体报错位于默认 Oracle 的 `logs/`。

## UltraTerminal 任务缺少 pytest

### 原因、责任和修复

这次故障在作业 401926 上使用 uni-agent、Harbor 0.28.0 和 E2B 时发现。受影响任务的 `tests/test.sh` 通过 `python3 -I -m pytest` 运行评分，但任务环境没有为这个 Python 安装 `pytest`。例如 `cli-csv-schema-etl` 的 Dockerfile 会准备工作目录和输入文件，却没有安装 `pytest`。评分日志报 `/usr/local/bin/python3: No module named pytest`。评分脚本仍写出 `0.0` 并正常退出，所以原始 Oracle 输出看起来像参考解未通过。这个分数应归为**执行错误**。

| 问题 | 修复责任 | 修复方法 |
| --- | --- | --- |
| 任务环境缺少评分依赖 | UltraTerminal 任务包维护者 | 在任务的 `environment/Dockerfile` 中安装并验证 `pytest`。如果发布预构建镜像，也要重建镜像并更新 `task.toml` 中的引用。 |
| 评分脚本把依赖缺失记为零分 | UltraTerminal 评分脚本维护者 | 在写入默认分数前检查评分依赖。检查失败时让 verifier 报执行错误并且不写 reward。评分真正执行并判定任务未完成时才写 `0.0`。 |
| Harbor 选用的 E2B 模板未包含任务 Dockerfile 的修改 | 使用预构建镜像的运行配置 | 让 Harbor 使用更新后的镜像，或按[上一节](#e2b-跳过任务-dockerfile-的复现和修复)应用补丁，并在 Oracle 和 NOP 的任务 YAML 中开启 `harbor_force_build: true`。 |

已验证的依赖修复是在受影响任务的 Dockerfile 构建阶段加入以下命令。安装和验证使用评分脚本调用的同一个 Python。

```dockerfile
RUN python3 -m pip install --no-cache-dir pytest==8.4.2 \
    && python3 -I -m pytest --version
```

这批复跑使用作业节点上的任务副本，任务包的上游版本仍以数据集发布内容为准。评分脚本的错误处理是给上游的修复建议。当前汇总根据原始评分日志，将确认缺少 `pytest` 的旧结果标成执行错误，再用有效复跑结果更新任务状态。

### 受影响任务和复跑结果

截至 2026-12-10 16:35（北京时间），已从本次 Oracle 评分日志确认 30 条任务出现此故障，均属于 `frontier_synth`。这 30 条原始 Oracle 都记录为 `0.0`，补齐依赖后均复跑通过，得分 `1.0`。其中 `cli-csv-schema-etl` 的 9 个 pytest 测试全部通过。截至这个快照，这 30 条在本次汇总中尚无 NOP 出分记录。

| Task ID | 原始 Oracle | 修复后 Oracle | NOP |
| --- | --- | --- | --- |
| `build-cache-cas` | `0.0`（评分未启动） | `1.0`（通过） | 尚未出分 |
| `cas-patch-store` | `0.0`（评分未启动） | `1.0`（通过） | 尚未出分 |
| `cli-btree-index-tool` | `0.0`（评分未启动） | `1.0`（通过） | 尚未出分 |
| `cli-circuit-breaker-sim` | `0.0`（评分未启动） | `1.0`（通过） | 尚未出分 |
| `cli-crdt-state-merge` | `0.0`（评分未启动） | `1.0`（通过） | 尚未出分 |
| `cli-csv-schema-etl` | `0.0`（评分未启动） | `1.0`（通过） | 尚未出分 |
| `cli-dns-zone-compiler` | `0.0`（评分未启动） | `1.0`（通过） | 尚未出分 |
| `cli-event-rule-router` | `0.0`（评分未启动） | `1.0`（通过） | 尚未出分 |
| `cli-feature-matrix-eval` | `0.0`（评分未启动） | `1.0`（通过） | 尚未出分 |
| `cli-invoice-tax-engine` | `0.0`（评分未启动） | `1.0`（通过） | 尚未出分 |
| `cli-ledger-reconciler` | `0.0`（评分未启动） | `1.0`（通过） | 尚未出分 |
| `cli-log-query-dsl` | `0.0`（评分未启动） | `1.0`（通过） | 尚未出分 |
| `cli-makefile-task-exec` | `0.0`（评分未启动） | `1.0`（通过） | 尚未出分 |
| `cli-mvcc-kv-snapshot` | `0.0`（评分未启动） | `1.0`（通过） | 尚未出分 |
| `cli-pii-redact-policy` | `0.0`（评分未启动） | `1.0`（通过） | 尚未出分 |
| `cli-raft-log-sim` | `0.0`（评分未启动） | `1.0`（通过） | 尚未出分 |
| `cli-shipment-route-plan` | `0.0`（评分未启动） | `1.0`（通过） | 尚未出分 |
| `cli-sql-query-planner` | `0.0`（评分未启动） | `1.0`（通过） | 尚未出分 |
| `cli-tar-manifest-pack` | `0.0`（评分未启动） | `1.0`（通过） | 尚未出分 |
| `cli-toml-env-overlay` | `0.0`（评分未启动） | `1.0`（通过） | 尚未出分 |
| `cli-unified-diff-patch` | `0.0`（评分未启动） | `1.0`（通过） | 尚未出分 |
| `cli-wheel-dep-solver` | `0.0`（评分未启动） | `1.0`（通过） | 尚未出分 |
| `cli-workflow-dag-state` | `0.0`（评分未启动） | `1.0`（通过） | 尚未出分 |
| `cron-dep-scheduler` | `0.0`（评分未启动） | `1.0`（通过） | 尚未出分 |
| `dag-tx-runner` | `0.0`（评分未启动） | `1.0`（通过） | 尚未出分 |
| `etl-lineage-catalog` | `0.0`（评分未启动） | `1.0`（通过） | 尚未出分 |
| `ledger-quota-enforcer` | `0.0`（评分未启动） | `1.0`（通过） | 尚未出分 |
| `media-audio-biquad-dsp` | `0.0`（评分未启动） | `1.0`（通过） | 尚未出分 |
| `media-color-palette-wcag` | `0.0`（评分未启动） | `1.0`（通过） | 尚未出分 |
| `media-color-palette-wcag-evolved-v2` | `0.0`（评分未启动） | `1.0`（通过） | 尚未出分 |
