# UltraTerminal 数据集验证

数据集共 4,923 个任务。**当前交付清单包含 3,135 个双通过任务**。双通过表示参考解运行后得 1 分，空操作得 0 分，两项评分均有效。[查看全量结论与状态](results.md)

另有 548 个漏洞复现任务在单独验证中双通过。它们仍需决定是否纳入交付。53 个安全任务因环境启动错误没有有效分数。[查看单独验证结果](additional-validation/results.md)

此前未双通过的普通任务已完成一轮重测。[查看重测结果与执行错误原因](retest/README.md)。这次重测的候选结果仍在复核，当前交付清单以本页下方链接为准。

## 交付文件

| 文件 | 用途 |
| --- | --- |
| [当前交付任务 ID](oracle-nop-passed-task-ids.txt) | 3,135 个已纳入的任务 |
| [其他任务状态](not-double-passed-task-status.tsv) | 首次全量汇总中的 1,788 个其他任务及两项评分 |
| [其他任务 ID](not-double-passed-task-ids.txt) | 与状态表对应的一行一个 ID |
| [另行验证的任务](additional-validation/README.md) | 548 个漏洞复现任务和 53 个安全任务的后续结果与数据文件 |

其他任务名单保留了首次汇总口径，其中包括后来在单独验证中双通过的 548 个任务。阅读最新结论时，以[全量报告](results.md)为准。复现评测的命令保存在[运行说明](../internal/ultraterminal-runbook.md)。
