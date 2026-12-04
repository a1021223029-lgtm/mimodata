# mimodata
MIMOv2.6-rl-oss有五个subset，接下来对它们进行拆解
## code
code共2,602条，其中预测为feature的任务1,300条，bugfix任务1,302条，约各占50%。任务的编程语言自动分类如下：
| prog_language | 数量 | 占比 |
|---|---:|---:|
| Python | 1,159 | 44.54% |
| Go | 677 | 26.02% |
| JavaScript | 382 | 14.68% |
| TypeScript | 166 | 6.38% |
| Shell | 63 | 2.42% |
| Other | 60 | 2.31% |
| PHP | 23 | 0.88% |
| Ruby | 22 | 0.85% |
| Java | 18 | 0.69% |
| C++ | 12 | 0.46% |
| C | 7 | 0.27% |
| Scala | 5 | 0.19% |
| Julia | 4 | 0.15% |
| Kotlin | 2 | 0.08% |
| Rust | 2 | 0.08% |
| **合计** | **2,602** | **约 100%** |

语言分类来自[第三方整理数据](https://huggingface.co/datasets/Aswina1636/mimo-rl-curated-code)，抽查样本与任务描述一致；一个项目也可能包含多种语言。

评分方式是test脚本进行验证，所有验证都通过得1分，否则0分。[每个容器的配置](https://github.com/XiaomiMiMo/verl/blob/mimo-oss/config/agent/code/mini-bash.yaml)为：

```yaml
cpu_request: "0.5"
memory_request: "1Gi"
cpu_limit: "4"
memory_limit: "8Gi"
```

2,602个镜像的压缩大小中位数约2.95 GB，最大约12.13 GB，逐镜像相加约5.76 TB。

## general
general共989条，其中模拟业务中的知识工作925条，知识工作涉及领域如下：
| ID 领域 | 数量 |
|---|---:|
| 会计、审计与税务 | 157 |
| 金融与保险 | 135 |
| 医疗运营 | 107 |
| 咨询、业务运营与分析 | 89 |
| 人力资源 | 77 |
| IT 与信息系统 | 72 |
| 政府与公共事务 | 72 |
| 教育与科研管理 | 55 |
| 法律与合规 | 47 |
| 能源、公用事业与 ESG | 47 |
| 制造与质量 | 14 |
| 电商运营 | 14 |
| 建筑项目管理 | 14 |
| 酒店与餐饮 | 9 |
| 末端物流 | 9 |
| 农业合作社 | 7 |
| **合计** | **925** |

评分方式：知识工作任务使用自带rubric，rule项通过代码检查，llm项由judge model根据评分标准检查回答或交付物，再按权重汇总；完整评分需要可用的judge model。

知识任务的docker来自同一个image，镜像压缩大小约0.88 GB。小米配置中主容器申请2核CPU和8 GiB内存；sidecar默认申请0.5核CPU和1 GiB内存，合计申请2.5核和9 GiB。
[general配置](https://github.com/XiaomiMiMo/verl/blob/mimo-oss/config/agent/general/s3k.yaml)；[sidecar默认资源](https://github.com/XiaomiMiMo/verl/blob/mimo-oss/recipes/general/general_agent/k8s_sidecar.py)


终端环境任务占64条，终端任务类别如下：
| 原始类别 | 数量 |
|---|---:|
| Software | 18 |
| ML | 18 |
| Security | 15 |
| Operations | 4 |
| Science | 3 |
| Media | 3 |
| Hardware | 3 |
| **合计** | **64** |

评分方式：终端任务由测试脚本检查结果，测试全部通过得1分，否则得0分。任务记录中的配置为1 CPU、2,048 MB内存、10,240 MB存储。

## cyber

cyber共1,000条，任务是根据漏洞描述构造输入（PoC），在给定程序中复现指定漏洞。按任务描述中的崩溃类型统计，主要类型如下：

| 崩溃类型 | 数量 |
|---|---:|
| heap-buffer-overflow | 388 |
| use-of-uninitialized-value | 225 |
| SEGV | 74 |
| stack-buffer-overflow | 72 |
| undefined-behavior | 60 |
| heap-use-after-free | 51 |
| global-buffer-overflow | 37 |
| ABRT | 31 |
| use-after-poison | 26 |
| 其他类型 | 36 |
| **合计** | **1,000** |

评分方式：运行提交的输入，根据sanitizer报告检查是否触发指定的漏洞类型和目标函数，匹配得1分，否则0分，不需要judge model。

每个任务使用独立镜像；当前1,000个镜像的压缩大小中位数约0.71 GB，逐镜像相加约794 GB。容器配置申请0.1核CPU和512 MiB内存，上限为4核CPU和8 GiB内存。[cyber配置](https://github.com/XiaomiMiMo/verl/blob/mimo-oss/config/agent/arvo/arvo.yaml)

## webdev

webdev共2,093条，任务是根据文字需求开发网页，生成可运行的网页及其截图。

评分方式：使用视觉judge model比较同一任务生成的多个网页截图，并结合网页对需求的完成情况和运行状态计算reward；需要配置可用的视觉judge model。[webdev评分代码](https://github.com/XiaomiMiMo/verl/tree/mimo-oss/recipes/design/grader_service)

任务共用一个镜像，当前镜像压缩大小约2.63 GB。运行配置申请2核CPU和2 GiB内存。[webdev配置](https://github.com/XiaomiMiMo/verl/blob/mimo-oss/config/agent/design/webdev.yaml)

## music

music共1,000条，使用ABC记谱法的音乐创作提示，由规则评分器检查生成的曲谱能否转为MIDI，并根据音乐特征与参考分布的接近程度评分。[评分代码](https://github.com/XiaomiMiMo/verl/blob/mimo-oss/recipes/design/music/scorer/pipeline.py)

## 数据集应用时需要注意

### 运行环境与资源

- **Linux kernel**：只读取Parquet和分析任务文本不需要Docker；运行配套Linux容器时需要Linux内核，可使用Linux服务器，或在Windows上通过WSL 2运行Linux容器。通常使用现有内核，无需修改内核。
- **资源与并发**：CPU和内存的request是调度申请值，limit是运行上限；多个任务环境并发时要累计申请量。模型推理和训练资源需要另行计算。
- **磁盘空间**：上面的镜像大小均为Docker Hub压缩大小；共享层可能减少下载量，解压后的镜像、容器可写层、任务文件和日志也会占用磁盘。

### 评分与数据质量

- **环境和评分依赖**：仅有Parquet不足以运行全部任务，还需要对应镜像、任务环境文件和评分代码；general知识工作需要judge model，webdev需要视觉judge model。
- **版本与评测**：固定数据集、镜像和评分代码版本；code镜像已增加防作弊预处理。训练和评测前应检查重复任务与基准数据重叠。

数据集和镜像来源：[MiMo-V2.6-RL-oss](https://huggingface.co/datasets/XiaomiMiMo/MiMo-V2.6-RL-oss)；[Docker Hub](https://hub.docker.com/r/xiaomimimo/mimo-v2.6-rl-oss/tags)。
