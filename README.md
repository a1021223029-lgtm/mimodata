# mimodata
MIMOv2.6-rl-oss有五个subset，接下来对它们进行拆解
## code
code共2.6k条，其中feature和bugfix任务各占50%，所涉及的项目占比和数量分别为
| prog_language | 数量 | 占比 |
|---|---:|---:|
| Python | 1,178 | 43.66% |
| Go | 721 | 26.72% |
| JavaScript | 388 | 14.38% |
| TypeScript | 166 | 6.15% |
| Shell | 72 | 2.67% |
| Other | 63 | 2.34% |
| Ruby | 25 | 0.93% |
| PHP | 23 | 0.85% |
| Java | 22 | 0.82% |
| C++ | 13 | 0.48% |
| C | 7 | 0.26% |
| Rust | 7 | 0.26% |
| Scala | 6 | 0.22% |
| Julia | 4 | 0.15% |
| Kotlin | 3 | 0.11% |
| **合计** | **2,698** | **约 100%** |

评分方式是test脚本进行验证，所有验证都通过得1分，否则0分。每个容器的配置为
  cpu_request: "0.5"
  memory_request: "1Gi"
  cpu_limit: "4"
  memory_limit: "8Gi"
storage平均为3.1 GB, 最大为13.72 GB, 总共为6.68 TB
https://github.com/XiaomiMiMo/verl/blob/mimo-oss/config/agent/code/mini-bash.yaml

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

知识任务的docker来自同一个image,storage为0.88GB,  cpu_request: '2' ; memory_request: 8Gi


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


## 
