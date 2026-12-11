# UltraTerminal 作业 409493 批次故障记录

记录范围为 2026-12-11 北京时间 15:10 左右的日志快照。UltraTerminal 数据集修订为 `bcf9795872190c41f407e20f54dbb053e0b2c298`，uni-agent 为 `57968542cab253bb02db7c323b20431eb899c538`，Harbor 为 `0.28.0`。这次批量运行的 `force_build` 保持关闭。只纳入作业中已审核的 Oracle 和 NOP 测试轮次。

一轮是一个任务跑一次 Oracle 或 NOP。表中每个数字按 `批次、后端、验证类型、任务 ID` 去重。一个任务可以在两个验证类型或多个复测批次出现，因此表中的次数不能相加当作任务总数。报告把有效评分未达预期和执行错误分别记录。含执行错误的原始零分仍保留在日志里。

快照共 4,923 个任务，其中 4,222 个进入评估范围，2,875 个计入双通过。常规首轮和队尾已结束，集中复测仍在执行。复测清单共 1,573 轮，E2B Oracle 633、E2B NOP 776、Docker Oracle 82、Docker NOP 82。已取得有效评分的轮次跳过复测。

## 根因与处置

| 问题 | 受影响批次与证据 | 根因与修复状态 |
| --- | --- | --- |
| 断网沙箱内拉镜像超时 | `e2b-pair-software-0000` 至 `0003` 有 198 轮，`yresume-20261211T060302-e2b-single-software-0000` 有 7 轮，`zdeferred-e2b-single-software-0000` 至 `0004` 有 307 轮。错误出现在 `environment_setup`，日志包含 `docker compose up failed` 和访问 `cr.hf.co/v2/` 的超时。 | Harbor 创建 E2B 沙箱时就应用 `no-network`。Compose 在该沙箱内启动，缓存缺失时随即访问镜像仓库，任务因此卡在评分之前。可行的修复方向是先把固定版本的镜像导入沙箱内的 Docker，再以原网络策略启动 Compose。直接尝试进入现有 409493 验证时，调度器报告唯一交互入口已被运行中的工作进程占用。离线补跑待独立入口可用后验证。 |
| 解包后评分文件权限变化 | 初始 Docker 和 E2B 的 `software` 批次发生 `Trusted private test bytes or modes drifted`，随后没有有效 reward。抽样文件在归档内为 `0644`，解包后为 `0600`，文件内容的 SHA-256 与评分清单相同。 | 解包命令继承了 `umask 077`，且没有要求 tar 保留归档权限。已根据归档和固定版本 Git 文件模式恢复 1,956 个目录的权限，涉及 74,449 个文件或目录项。正在使用的目录在批次结束后补修，原始结果保留。以后对可信归档使用 `tar --same-permissions --no-same-owner -xzf`，外层运行目录保持私有。 |
| 缺少 `pytest` | Docker 的 `shared` 和 `supplemental` 批次对 Oracle、NOP 各发现 82 轮。标准输出显示 `No module named pytest`。 | 评分脚本所用 Python 环境缺少依赖，部分脚本仍写出默认零分。按执行错误统计，保留原始 reward。任务镜像应安装并验证同一 Python 的 `pytest`，评分器应在依赖错误时退出并跳过写分。没有修改这次批量运行用的镜像。 |
| 启动环境缺 `/workspace` | E2B 的 `shared`、`supplemental`、补齐包后的 `software` 以及部分复测批次报工作目录不存在。 | 直接原因是沙箱创建后执行配置要求的工作目录不存在。已确认的同类样本使用了预构建镜像，任务 Dockerfile 内创建目录、复制输入的步骤没有被应用。其余批次只凭 `cwd` 错误无法判断是哪一层漏了配置。当前作业保留 `force_build=false`。 |
| Docker 拒绝任务的网络模式 | `yresume-20261211T042954-docker-single-software-0000` 至 `0005` 各有 32 轮未生成 `TrialResult`。留存的驱动日志至少有 58 条明确的 `network_mode='no-network' is not supported by EnvironmentType.DOCKER`。 | 这部分是 Harbor 在创建 trial 之前判定当前 Docker 后端不支持对应网络策略。已识别出的不兼容任务回到 E2B，保留了普通 Docker 驱动错误。不能用部分日志把全部 192 轮逐条归因到同一个错误。 |
| 两个 Docker 批次超时 | `yresume-20261211T051638-docker-single-software-0000` 同时包含 Oracle 30 轮、NOP 32 轮。两边驱动都在 2,700 秒上限退出，`exit=124`，没有可用评分。 | 已确认是外层超时机制终止了驱动。内部阻塞点尚未逐轮定位。这 62 轮随后交给 E2B，已有有效结果的轮次跳过。 |
| E2B API 连接重置 | 队尾 `zdeferred-e2b-single-software-0000` 的 NOP 有 1 轮 `WriteError`。请求 `api.e2b.dev/v2/sandboxes` 时连接被重置。 | 已确认沙箱创建请求在传输层失败。日志没有服务端根因。该轮和镜像仓库超时分开计数。 |
| 交互作业步中断 | 约 11:44、12:11、12:40 和 13:08 暂停出结果。早期 `srun` 重连报 `credential expired`，同步进程也收到终止信号，409493 分配仍为 `RUNNING`。 | 现有证据指向交互连接或作业步结束后工作进程随之退出。尚未定位集群凭据为何过期，也没有证据表明分配被撤销。已启用连接保活和同一作业内的逐轮接续，保留每次试跑的日志。 |

`SandboxBuildFailedError` 表示模板构建失败，`HealthcheckError` 表示服务未达就绪条件。`NonZeroAgentExitCodeError` 只证明参考解进程非零退出。`RewardFileNotFoundError` 可能由评分脚本提前终止、输入缺失或 reward 路径问题引起。批次表和原始日志保留这些区别，尚未逐任务确认的根因不外推。

## 307 轮离线补跑怎么验证

这 307 轮涉及 226 个不同任务和 226 个实际请求的镜像标签，均来自 `cr.hf.co`。另有 1 轮 API 连接重置，不在镜像补跑清单的计数中。Harbor 0.28.0 的 `prebuilt_template_id` 入口明确拒绝 Compose 模式，所以不能把普通 E2B 模板 ID 直接套在这批任务上。[Harbor E2B 实现](https://github.com/harbor-framework/harbor/blob/v0.28.0/src/harbor/environments/e2b.py#L1305-L1318) · [上游网络策略矩阵](https://github.com/harbor-framework/harbor/blob/v0.28.0/examples/tasks/network-policy-matrix/README.md)

单独准备一个仍使用 `no-network` 的 Compose 执行环境。镜像以原引用和 digest 在节点侧准备，通过 E2B 的文件传输通道送到沙箱，等待内部 Docker 就绪后执行 `docker load`。在 `docker compose up` 前先用 `docker image inspect` 检查服务镜像都已存在，并禁止运行时拉取。先验证原镜像、隔离和一次 Oracle/NOP 的真实出分，再按 `任务 ID + 验证类型` 接续其余没有有效分数的轮次。现有集中复测照常进行。截至快照，离线预载尚未在 409493 实测，307 轮没有以这种方式补跑。

## 按批次的异常清单

批次前缀 `restored-` 表示任务包补齐后的验证，`yresume-` 表示断点接续，`zdeferred-` 表示队尾，`zzretry-` 表示集中复测。表包含已落盘结果文件和独立的驱动缺结果记录。只有超时日志、没有结果文件的两个 Docker 批次在上表单列。原始证据位于运行目录的 `report/409493-issues.tsv`、`trials/`、`driver-results/` 和各批次 `driver.log`。

| 批次 ID | 后端 | Oracle | NOP |
| --- | --- | --- | --- |
| `zzz-409493-docker-pair-shared-0000` | Docker | 缺 pytest 32 | 缺 pytest 32 |
| `zzz-409493-docker-pair-shared-0001` | Docker | 缺 pytest 32 | 缺 pytest 32 |
| `zzz-409493-docker-pair-shared-0002` | Docker | 参考解进程非零退出 2、有效分数未达预期 18、缺 pytest 8 | 缺 pytest 8 |
| `zzz-409493-docker-pair-shared-0003` | Docker | 参考解进程非零退出 21、有效分数未达预期 11 | — |
| `zzz-409493-docker-pair-shared-0004` | Docker | 参考解进程非零退出 26、有效分数未达预期 6 | — |
| `zzz-409493-docker-pair-shared-0005` | Docker | 参考解进程非零退出 5、有效分数未达预期 2、缺 pytest 9 | 缺 pytest 9 |
| `zzz-409493-docker-pair-software-0000` | Docker | 参考解进程非零退出 2、评分文件完整性检查 12、有效分数未达预期 2、驱动未产出 TrialResult 7 | 运行异常，原因未定位 2、评分文件完整性检查 12 |
| `zzz-409493-docker-pair-software-0001` | Docker | 参考解进程非零退出 6、评分文件完整性检查 13、有效分数未达预期 1 | 运行异常，原因未定位 5、评分文件完整性检查 13 |
| `zzz-409493-docker-pair-software-0002` | Docker | 参考解进程非零退出 3、评分文件完整性检查 14、有效分数未达预期 2 | 运行异常，原因未定位 2、评分文件完整性检查 14 |
| `zzz-409493-docker-pair-software-0003` | Docker | 参考解进程非零退出 7、评分文件完整性检查 11、有效分数未达预期 3 | 运行异常，原因未定位 7、评分文件完整性检查 11 |
| `zzz-409493-docker-pair-software-0004` | Docker | 参考解进程非零退出 5、评分文件完整性检查 12、有效分数未达预期 2 | 运行异常，原因未定位 5、评分文件完整性检查 12 |
| `zzz-409493-docker-pair-supplemental-0000` | Docker | 有效分数未达预期 3、缺 pytest 1 | 缺 pytest 1 |
| `zzz-409493-e2b-pair-software-0000` | E2B | 参考解进程非零退出 2、Compose 拉镜像超时 21、评分文件完整性检查 21 | Compose 拉镜像超时 21、评分文件完整性检查 21 |
| `zzz-409493-e2b-pair-software-0001` | E2B | Compose 拉镜像超时 25、评分文件完整性检查 19 | Compose 拉镜像超时 25、评分文件完整性检查 19 |
| `zzz-409493-e2b-pair-software-0002` | E2B | Compose 拉镜像超时 24、评分文件完整性检查 22 | Compose 拉镜像超时 24、评分文件完整性检查 22 |
| `zzz-409493-e2b-pair-software-0003` | E2B | Compose 拉镜像超时 29、评分文件完整性检查 18 | Compose 拉镜像超时 29、评分文件完整性检查 18 |
| `zzz-409493-e2b-pair-software-0004` | E2B | 评分文件完整性检查 15 | 评分文件完整性检查 15 |
| `zzz-409493-e2b-pair-software-0005` | E2B | 评分文件完整性检查 20 | 评分文件完整性检查 20 |
| `zzz-409493-e2b-pair-software-0006` | E2B | 有效分数未达预期 1 | — |
| `zzz-409493-e2b-pair-supplemental-0000` | E2B | 缺 reward 文件，原因未定位 5、缺工作目录 3 | 缺 reward 文件，原因未定位 5、缺工作目录 3 |
| `zzz-409493-e2b-single-shared-0000` | E2B | — | 服务健康检查失败 6、缺工作目录 38 |
| `zzz-409493-e2b-single-shared-0001` | E2B | — | 缺工作目录 42 |
| `zzz-409493-e2b-single-software-0000` | E2B | 有效分数未达预期 4 | 有效分数未达预期 2 |
| `zzz-409493-e2b-single-software-0001` | E2B | 有效分数未达预期 18 | — |
| `zzz-409493-e2b-single-software-0002` | E2B | 有效分数未达预期 4 | — |
| `zzz-409493-e2b-single-software-0003` | E2B | 参考解进程非零退出 5、有效分数未达预期 2 | — |
| `zzz-409493-restored-docker-pair-software-0000` | Docker | 运行异常，原因未定位 17、有效分数未达预期 2 | 运行异常，原因未定位 17 |
| `zzz-409493-restored-docker-pair-software-0001` | Docker | 参考解进程非零退出 3、有效分数未达预期 3 | 运行异常，原因未定位 1 |
| `zzz-409493-restored-docker-pair-software-0002` | Docker | 参考解进程非零退出 2、有效分数未达预期 15 | — |
| `zzz-409493-restored-docker-pair-software-0003` | Docker | 参考解进程非零退出 5、有效分数未达预期 14 | — |
| `zzz-409493-restored-docker-pair-software-0004` | Docker | 有效分数未达预期 1 | — |
| `zzz-409493-restored-e2b-pair-software-0000` | E2B | — | 运行异常，原因未定位 16、沙箱模板构建失败 32 |
| `zzz-409493-restored-e2b-pair-software-0001` | E2B | — | 运行异常，原因未定位 20、沙箱模板构建失败 27、服务限流或容量错误 1 |
| `zzz-409493-restored-e2b-pair-software-0002` | E2B | — | 沙箱模板构建失败 3、缺工作目录 1 |
| `zzz-409493-yresume-20261211T042954-e2b-single-software-0000` | E2B | 运行异常，原因未定位 8、沙箱模板构建失败 14 | 缺 reward 文件，原因未定位 2、运行异常，原因未定位 2、沙箱模板构建失败 20、缺工作目录 3 |
| `zzz-409493-yresume-20261211T042954-e2b-single-software-0001` | E2B | 运行异常，原因未定位 13、沙箱模板构建失败 19 | 缺 reward 文件，原因未定位 14 |
| `zzz-409493-yresume-20261211T042954-e2b-single-software-0002` | E2B | 运行异常，原因未定位 21、沙箱模板构建失败 11 | — |
| `zzz-409493-yresume-20261211T042954-e2b-single-software-0003` | E2B | 运行异常，原因未定位 16、沙箱模板构建失败 14、服务限流或容量错误 2 | — |
| `zzz-409493-yresume-20261211T042954-e2b-single-software-0004` | E2B | 参考解进程非零退出 4、缺 reward 文件，原因未定位 14、沙箱模板构建失败 3、缺工作目录 4、服务限流或容量错误 1、有效分数未达预期 2 | — |
| `zzz-409493-yresume-20261211T042954-e2b-single-software-0005` | E2B | 缺 reward 文件，原因未定位 5 | — |
| `zzz-409493-yresume-20261211T060302-e2b-single-software-0000` | E2B | Compose 拉镜像超时 7、有效分数未达预期 6 | — |
| `zzz-409493-yresume-20261211T060302-e2b-single-software-0001` | E2B | 有效分数未达预期 1 | — |
| `zzz-409493-zdeferred-e2b-single-software-0000` | E2B | Compose 拉镜像超时 48 | Compose 拉镜像超时 47、E2B API 连接重置 1 |
| `zzz-409493-zdeferred-e2b-single-software-0001` | E2B | Compose 拉镜像超时 34 | Compose 拉镜像超时 48 |
| `zzz-409493-zdeferred-e2b-single-software-0002` | E2B | — | Compose 拉镜像超时 48 |
| `zzz-409493-zdeferred-e2b-single-software-0003` | E2B | — | Compose 拉镜像超时 48 |
| `zzz-409493-zdeferred-e2b-single-software-0004` | E2B | — | Compose 拉镜像超时 34 |
| `zzz-409493-zzretry-e2b-single-shared-0000` | E2B | 参考解进程非零退出 27、缺工作目录 19、有效分数未达预期 1 | 服务健康检查失败 6、缺工作目录 42 |
| `zzz-409493-zzretry-e2b-single-shared-0001` | E2B | 参考解进程非零退出 2、缺工作目录 4 | 缺工作目录 38 |
| `zzz-409493-zzretry-e2b-single-supplemental-0000` | E2B | 缺 reward 文件，原因未定位 5、缺工作目录 3 | 缺 reward 文件，原因未定位 5、缺工作目录 3 |
| `zzz-409493-yresume-20261211T042954-docker-single-software-0000` | Docker | 驱动未产出 TrialResult 32 | — |
| `zzz-409493-yresume-20261211T042954-docker-single-software-0001` | Docker | 驱动未产出 TrialResult 32 | — |
| `zzz-409493-yresume-20261211T042954-docker-single-software-0002` | Docker | 驱动未产出 TrialResult 32 | — |
| `zzz-409493-yresume-20261211T042954-docker-single-software-0003` | Docker | 驱动未产出 TrialResult 32 | — |
| `zzz-409493-yresume-20261211T042954-docker-single-software-0004` | Docker | 驱动未产出 TrialResult 32 | — |
| `zzz-409493-yresume-20261211T042954-docker-single-software-0005` | Docker | 驱动未产出 TrialResult 32 | — |
| `zzz-409493-zzretry-docker-single-shared-0000` | Docker | 驱动未产出 TrialResult 32 | 驱动未产出 TrialResult 32 |
| `zzz-409493-zzretry-docker-single-shared-0001` | Docker | 驱动未产出 TrialResult 32 | 驱动未产出 TrialResult 32 |
| `zzz-409493-zzretry-docker-single-shared-0002` | Docker | 驱动未产出 TrialResult 17 | 驱动未产出 TrialResult 17 |
| `zzz-409493-zzretry-docker-single-supplemental-0000` | Docker | 驱动未产出 TrialResult 1 | 驱动未产出 TrialResult 1 |
