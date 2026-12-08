# 普通 Terminal 任务的跨机器续跑

[terminal-results-index.json](terminal-results-index.json) 保存已核对的普通 Terminal 样例判分。mini-swe-agent 和 Claude Code 是分别运行的两项验证，同一任务的两条记录各自归到对应 agent。

## 离开旧机器前

1. 锁定数据集仓库和 revision，并记录这次的模型、agent 版本、判分配置和推理预算。
2. 按 trial 保存任务 ID、判分状态和 reward。整批结束后可以读取最终结果；仍在运行时，用已写出的 Harbor 配置和结果补齐索引。按每个 trial 的判分状态记录正常通过、正常判错、超时和环境错误。
3. 把索引保存到两台机器都能访问的位置。按需要另存轨迹，续跑对账使用结果索引。

## 到新机器后

1. 下载同一 revision 的普通 Terminal 任务。按本目录 [README](README.md) 中的方法调用 Uni-Agent 原版预处理脚本重新生成 Parquet，让 task_path 指向新机器上的实际任务目录。
2. 只在同一套模型、agent 和判分设置内对账。用任务 ID 对照完整清单，跳过已有正常判分的任务，包含通过和判错。未运行、超时或环境出错的普通修复题放入待补测清单。
3. 单独为待测清单生成 Parquet，使用新的日志目录运行，以免混淆两台机器的结果。合并时按数据集 revision、任务 ID 和运行配置去重，汇总每个任务的有效判分。

本目录的 Cyber 快照是匿名统计，不含逐任务 ID，不能作为续跑索引。
