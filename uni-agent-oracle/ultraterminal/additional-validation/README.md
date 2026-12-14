# 另行验证的任务

[结果摘要](results.md)说明 548 个漏洞复现任务的双通过结果，以及 53 个安全任务的环境错误。此组与[全量报告](../results.md)属于同一份 4,923 个任务的索引。

| 文件 | 如何使用 |
| --- | --- |
| `oracle-nop-passed-task-ids.txt` | 548 个双通过任务 ID；纳入交付前仍需范围决定 |
| `oracle-passed-task-ids.txt` | 仅用于核对 Oracle 单项进度 |
| `targets-arvo-ids.txt`、`targets-security-ids.txt` | 本组验证的两个原始任务范围 |
| `quality-report.tsv` | 每个任务一行，查看状态、两项分数、错误说明和日志位置 |
| `attempts.tsv` | 每次尝试一行，包含原始分数、有效性和证据位置 |
| `dataset-manifest.tsv` | 双通过任务的数据版本和任务包路径；路径是原评测环境的绝对路径 |
| `summary.json` | 汇总计数、数据版本和评测版本 |

`status=passed` 表示 Oracle 得 1 分且 NOP 得 0 分，两项评分均有效。`execution_error` 表示没有取得有效评分。查看日志时，以 `oracle_evidence` 和 `nop_evidence` 定位对应尝试。记录中的任务包绝对路径只在原评测环境有意义。
