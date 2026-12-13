# UltraTerminal ARVO 与安全待核查任务 Oracle 和 NOP 评测汇总

数据截至北京时间 2026-12-13 21:36。本批范围是 `targets-arvo-ids.txt` 的 548 条 ARVO 任务和 `targets-security-ids.txt` 的 53 条安全范围待核查任务，去重后共 601 条，全部在作业 418182 的节点 `crsuse2-m2m-v3-111` 上用 E2B 跑完 Oracle 和 NOP 两轮。[双通过 task ID 清单](oracle-nop-passed-task-ids.txt)

清单每行一个 task ID，共 548 个，全部来自 ARVO。53 条安全任务两轮都没有产生有效评分。

## 全量状态

每个 task 在此表只计一次。通过和有效未通过均有评分记录，执行错误表示评测过程中出现异常。

| 全量状态 | task 数 |
| --- | ---: |
| Oracle 和 NOP 双通过 | 548 |
| 有效评分未达到预期 | 0 |
| 执行错误 | 53 |
| 待跑 | 0 |
| 合计 | 601 |

| 评测 | 符合预期 | 有效未通过 | 执行错误 | 待跑 | 合计 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Oracle | 548 | 0 | 53 | 0 | 601 |
| NOP | 548 | 0 | 53 | 0 | 601 |

## ARVO 548 条全部双通过

548 条 ARVO 任务的 Oracle 有效得分为 `1.0`，NOP 有效得分为 `0.0`。两轮都满足 `eval_completed == true`，评分来自实际运行的 verifier：Oracle 一侧记录到与预期一致的 AddressSanitizer 崩溃，NOP 一侧记录 `missing_poc`。没有出现两个有效结果互相冲突的 task。

## 53 条安全任务执行错误

53 条安全范围待核查任务的两轮都在环境启动阶段失败，没有产生有效评分。

- 53 条任务各用一个 `cr.hf.co/harness-hub/uth-base` 镜像，共 53 个不同标签。
- E2B 沙箱内的 Docker 守护进程拉取 `https://cr.hf.co/v2/` 超时，报 `context deadline exceeded` 或 `Client.Timeout exceeded while awaiting headers`。
- 同一批 ARVO 任务的镜像拉取正常，失败只出现在这 53 个镜像上。镜像体积、仓库限流或标签可用性都还没有核实。
- 日志里带的 `0.0` 不是有效评分，按执行错误统计。原始分数和证据路径保留在 [attempts.tsv](attempts.tsv) 与 [quality-report.tsv](quality-report.tsv)。

## 运行方式

- 后端 E2B，`E2B_DOMAIN=e2b.dev`；Oracle 和 NOP 两个 worker 并行，各并发 5。
- 601 条按 60 条一批分成 11 批，两轮各 11 批，全部 `exit=0`。
- 运行时间 2026-12-13 07:05:56Z 至 09:56:59Z（北京时间 15:05 至 17:56）。
- 任务包在 NFS `/home/chushi/ut-special/tasks-root/tasks`，601 个包的环境、`solution/solve.sh` 和 `tests/test.sh` 全部齐全，缺包 0。
- 正式批次之前用 1 条 ARVO 和 1 条安全任务做了并发 1 的试跑，这 4 次尝试同样记录在 [attempts.tsv](attempts.tsv)，共 1,206 次尝试。

## 评测版本

| 组件 | 版本 |
| --- | --- |
| UltraTerminal 数据集 | `bcf9795872190c41f407e20f54dbb053e0b2c298` |
| uni-agent | `57968542cab253bb02db7c323b20431eb899c538` |
| Harbor | `0.28.0` |
| E2B SDK | `2.67.1` |

## 证据位置

原始 trial 留在 NFS `/home/chushi/.ultraterminal-resume.zQWlS7/special-418182/`，Oracle 在 `oracle/`、NOP 在 `nop/`，每批保留 `logs/`、`results.json` 和 driver 日志。[quality-report.tsv](quality-report.tsv) 的 `oracle_evidence` 和 `nop_evidence` 指向具体的 `harbor/result.json`。

## 与全量交付集的关系

本批结果单独成册，没有并入 4,923 条全量总表，也没有改动 3,135 条双通过交付集。548 条 ARVO 在全量总表里仍是 `excluded_reproduction`，53 条安全任务仍是 `security_scope_review`。是否解除这两类标记由后续评审决定。
