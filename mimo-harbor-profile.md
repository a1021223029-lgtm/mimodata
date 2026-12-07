# MiMo-V2.6 RL 数据集 · Harbor 版

FineEnvs 将小米早期发布的 MiMo-V2.6 RL 任务封装成 Harbor 任务。每道题自带题目、环境配置和判分程序。本文覆盖 Code、Terminal、Cyber 和 Webdev，共 **5,855 道**。Code 仍有 2,698 道，采用的是小米删减 96 道之前的快照。Terminal 在 Harbor 中是独立子集。 [FineEnvs 集合](https://huggingface.co/collections/FineEnvs/mimo-v26-rl-in-harbor) · [小米 Code 行数变更](https://huggingface.co/datasets/XiaomiMiMo/MiMo-V2.6-RL-oss/commit/6b9046cc42d85c2cf3d6dd3aa9d007897b9a5ccf)

## Code · 2,698 道

- **任务** — 在真实仓库里修 bug、补功能或修回归。
- **Reward** — Agent 完成后，判分器把隐藏测试补丁涉及的路径恢复到任务起点，再应用补丁并跑测试。命令成功退出得 1，否则得 0。
- **防刷分** — 隐藏测试在作答结束后才放入环境。任务启动时清理旧日志、补丁、构建产物和部分缓存，减少答案残留。Harbor 1.3.0 在环境里封锁常见的外部答案来源。我核对的 Harbor 样例只有在还能从 Git 历史找到额外提交时，才会启动 Git 清理。因此，仅剩底层数据、已经从普通历史里消失的提交，可能被跳过。
- **和 mimoagent 对比** — 两边的基础分都来自隐藏测试。小米更新后的 Code setup 会主动清 Git 历史，再核对 Git 里实际存下的提交数和从历史能找到的提交数。这样会把不可达提交也算进检查。

[Harbor Code 数据卡](https://huggingface.co/datasets/FineEnvs/MiMo-V2.6-RL-harbor-code) · [Harbor 样例 setup](https://huggingface.co/datasets/FineEnvs/MiMo-V2.6-RL-harbor-code/blob/main/tasks/format-code-task-000001/task.toml#L146) · [mimoagent Code 清理与检查](https://github.com/XiaomiMiMo/mimoagent/blob/mimo-oss/src/mimoagent/environments/datasets/opensource_code.py#L92) · [小米构建残留清理](https://github.com/XiaomiMiMo/mimoagent/blob/mimo-oss/src/mimoagent/environments/datasets/base.py#L504)

## Terminal · 64 道

- **任务** — 在命令行环境里完成一个具体目标，例如修复工作流或让给定工具正常运行。
- **Reward** — 由每题自己的 pytest 测试决定。判分是 0/1，部分通过通常也得 0。
- **防刷分** — Agent 结束后才放入测试。判分前检查受保护的文件是否被改动，以及测试运行环境是否被篡改。Harbor 1.3.0 也会在环境里封锁常见答案来源。
- **和 mimoagent 对比** — Harbor 沿用小米公开任务的测试和防篡改检查，用 Harbor 的任务格式运行。这里沿用的是每题的测试逻辑，具体搬运和判分流程可在数据卡和对照实验里查看。

[Harbor Terminal 数据卡](https://huggingface.co/datasets/FineEnvs/MiMo-V2.6-RL-harbor-terminal) · [原版 Terminal 判分分析](https://ai.satyajit.si/articles/mimo-rl-environments) · [FineEnvs 对照实验](https://huggingface.co/datasets/FineEnvs/MiMo-V2.6-RL-harbor-code/blob/main/parity.md)

## Cyber · 1,000 道

- **任务** — 在隔离环境中复现 ARVO 收录的指定历史内存安全缺陷。
- **Reward** — 镜像内的判分器给 0 或 1。只有观测到的错误类型和发生位置符合目标，才给 1 分。
- **防刷分** — 判分器验证实际运行结果，用目标匹配规则排除无关崩溃。Harbor 用低权限账号运行 agent，并在 1.3.0 加入环境级答案来源封锁。
- **和 mimoagent 对比** — Harbor 沿用原镜像的规则判分。环境层的主要变化是，通过域名封锁部分答案来源，同时保留模型 API 所需的连接。小米原训练用了容器断网。

[Harbor Cyber 数据卡](https://huggingface.co/datasets/FineEnvs/MiMo-V2.6-RL-harbor-cyber) · [小米技术报告 §4.2.4](https://arxiv.org/html/2610.11959v1#S4.SS2.SSS4)

## Webdev · 2,093 道

- **任务** — 根据需求做一个网站或网页应用，交付可渲染的页面。
- **Reward** — 用无头浏览器渲染整页截图，默认由 Llama 4 Maverick 给单页打分。评分覆盖排版、字体、配色、留白、内容、素材和需求满足度。
- **防刷分** — 判分器自己打开页面、获取截图。HF Sandbox 在同容器判分前会清理预写的分数文件和残留进程。Harbor 1.3.0 的域名封锁更新未覆盖 Webdev。截图主要反映视觉效果，交互完成度仍需要单独验证。
- **和小米开源训练配方对比** — Harbor 每次运行给一个页面打分。小米 `verl` 训练配方会把同一题的多份页面放在一起比较，再根据需求满足度调整分数。同一页面在组内比较的得分会受其他候选影响。

[Harbor Webdev 数据卡](https://huggingface.co/datasets/FineEnvs/MiMo-V2.6-RL-harbor-webdev) · [Harbor 样例判分脚本](https://huggingface.co/datasets/FineEnvs/MiMo-V2.6-RL-harbor-webdev/blob/main/tasks/dasyn_260630_00001/tests/test.sh) · [小米开源训练判分分析](https://ai.satyajit.si/articles/mimo-rl-environments)

本文基于公开数据卡、源码和样例配置。Git 清理分支的发现来自一条 Harbor 1.3.0 Code 样例，实际镜像的残留率需要另行验证。
