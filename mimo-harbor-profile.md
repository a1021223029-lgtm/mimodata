# MiMo-V2.6 Agentic RL Dataset in Harbor

## Why the dataset is useful

- **Complete tasks.** Each Harbor task packages the prompt, environment configuration, and grader together. An agent can work in a real repository or another task environment and receive a score for what it produces.
- **Rewards tied to the deliverable.** Code and Terminal use executable tests. General combines rule checks and model judgments. Webdev grades a rendered page.
- **A shared way to run tasks.** Harbor calls the verifier supplied with each task. The public DSV4 recipe already uses this interface for MiMo Code and Terminal.

## Dataset scope

Xiaomi's original release contains **7,684 rows** across five subsets. Its General subset includes **925 knowledge-work tasks** and **64 Terminal tasks**. FineEnvs packages Terminal separately and uses an earlier Code snapshot with **2,698 tasks**. Xiaomi's current Code split contains **2,602** after the removal of 96 rows. The FineEnvs collection contains **7,780 tasks** across six subsets.

[Xiaomi dataset](https://huggingface.co/datasets/XiaomiMiMo/MiMo-V2.6-RL-oss) · [FineEnvs Harbor collection](https://huggingface.co/collections/FineEnvs/mimo-v26-rl-in-harbor)

## Walk through one Code task

Open `format-code-task-000001` to see what a runnable task contains.

- **`instruction.md`** is the prompt the agent reads. It asks for a fix to a stuck transaction that blocks later transactions from the same account.
- **`task.toml`** tells Harbor which image and working directory to use, what setup to run, and how long to allow for the agent and verifier.
- **`environment/`** holds the environment definition and setup files.
- **`tests/`** contains the hidden test patch and the grading script. After the agent finishes, Harbor calls `tests/test.sh`. If the tests pass, the task earns a reward of 1.

[Open the example task directory](https://huggingface.co/datasets/FineEnvs/MiMo-V2.6-RL-harbor-code/tree/main/tasks/format-code-task-000001)

## Code · 2,698 tasks

- **Task** — Fix a bug, implement a feature, or address a regression in a real repository.
- **Example (`format-code-task-000001`)** — A transaction that exceeds the block gas limit can get stuck and block later transactions from the same account. The agent fixes how the code handles transactions that can never fit in a block. Hidden tests check the submitted fix.
- **Reward** — After the agent finishes, the verifier resets the paths touched by the hidden test patch, applies the patch, and runs the tests. A successful exit earns 1. A test command that exits unsuccessfully earns 0. If the hidden test patch cannot be applied, the verifier reports an error without writing a reward.
- **Reward hacking prevention** — Harbor adds hidden tests after the agent finishes, clears old logs, patches, build outputs, and selected caches, and blocks common online sources of answers. The Harbor 1.3.0 sample inspected starts Git cleanup only when it finds extra commits in normal Git history. A commit that has disappeared from that history can still be stored on disk and missed by this check.

### Programming languages in Xiaomi’s 2,602-task Code snapshot

The language labels are automatically assigned. A repository may use more than one language.

| Programming language | Tasks | Share |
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
| **Total** | **2,602** | **About 100%** |

## Terminal · 64 tasks

- **Task** — Complete a command-line job, such as repairing a workflow or getting a tool to work.
- **Reward** — Each task has its own pytest suite. All tests must pass to earn 1. A partial pass earns 0.
- **Reward hacking prevention** — Harbor adds tests after the agent finishes, checks for changes to protected files or the test environment, and blocks common online sources of answers.

### Task categories

| Task category | Tasks |
|---|---:|
| Software | 18 |
| Machine learning | 18 |
| Security | 15 |
| Operations | 4 |
| Science | 3 |
| Media | 3 |
| Hardware | 3 |
| **Total** | **64** |

## Cyber · 1,000 tasks

- **Task** — Reproduce a specified historical memory safety bug from ARVO in an isolated environment.
- **Example (`arvo_10055`)** — This task covers a historical stack buffer overflow in GraphicsMagick. The verifier gives 1 only when the reported error type and location match the target. An unrelated crash earns 0. [Task configuration](https://huggingface.co/datasets/FineEnvs/MiMo-V2.6-RL-harbor-cyber/blob/main/tasks/arvo_10055/task.toml)
- **Reward** — The image’s verifier gives 1 when the observed error type and location match the target. Otherwise it gives 0.
- **Reward hacking prevention** — The verifier checks the observed runtime result and rejects unrelated crashes. Harbor runs the agent under an unprivileged account and blocks common online sources of answers.

### Crash types

| Crash type | Tasks |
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
| Other | 36 |
| **Total** | **1,000** |

## Webdev · 2,093 tasks

- **Task** — Build a website or web app from a design brief and deliver a page that renders in a browser.
- **Reward** — A headless browser renders a full-page screenshot. The default vision judge, Llama 4 Maverick, scores layout, typography, color, spacing, content, assets, and how well the page meets the brief.
- **Reward hacking prevention** — The verifier captures its own screenshot. On HF Sandbox, it clears prewritten score files and leftover processes before grading in the same container. The 1.3.0 domain-blocking update did not cover Webdev. Screenshot scores mainly capture visual quality. Interaction behavior needs a separate check.

## General · 925 tasks

The agent completes knowledge-work tasks in simulated business environments, such as analyzing records, preparing a report, or updating business data. The verifier combines automated checks with a text model that scores the output against a rubric. The text judge needs an available model endpoint.

### Industries and domains

| Industry or domain | Tasks |
|---|---:|
| Accounting, audit, and tax | 157 |
| Finance and insurance | 135 |
| Healthcare operations | 107 |
| Consulting, business operations, and analytics | 89 |
| Human resources | 77 |
| IT and information systems | 72 |
| Government and public affairs | 72 |
| Education and research administration | 55 |
| Legal and compliance | 47 |
| Energy, utilities, and ESG | 47 |
| Manufacturing and quality | 14 |
| E-commerce operations | 14 |
| Construction project management | 14 |
| Hospitality and food service | 9 |
| Last-mile logistics | 9 |
| Agricultural cooperatives | 7 |
| **Total** | **925** |

## Music · 1,000 tasks

The task asks for a piece of music in ABC notation. The rule-based grader checks whether the piece can be converted to MIDI and scores its musical features against reference distributions.

## How DSV4 uses the dataset

The published DSV4 recipe uses a MiMo snapshot with **2,762 Code and Terminal tasks**. Its `prepare_data.py` indexes existing Harbor task directories in Parquet. Uni-Agent passes the selected task directory to Harbor. Harbor starts the E2B sandbox, runs the agent, calls the task's verifier, and writes a `result.json` file that Uni-Agent reads. Each task keeps its own grading logic.

[DSV4 recipe](https://github.com/verl-project/uni-agent/tree/dsv4f_recipe/examples/dsv4_rl)

The Git cleanup observation above comes from one Harbor 1.3.0 Code sample. The underlying images were not tested for remaining Git objects.


## Training, validation, and evaluation across labs

| Lab / model | Training data | Validation data | Evaluation benchmarks |
| --- | --- | --- | --- |
| **Xiaomi MiMo V2.6** | MiMo SWE and Cyber tasks for the 9B GRPO experiments. [SWE training data](https://huggingface.co/datasets/XiaomiMiMo/MiMo-V2.6-RL-oss/resolve/main/code.parquet) | DeepSWE v1.1 for Pro and Flash. | **SWE:** DeepSWE v1.1, ProgramBench, SWE-bench Verified, SWE-bench Pro, and internal MiMo Code Bench. <br> **Terminal:** Terminal-Bench. <br> **Cyber:** CyberGym, ExploitGym, ExploitBench, SEC Bench Pro, and internal MiMo Cyber Bench. [Technical report](https://arxiv.org/html/2610.11959v1) |
| **Alibaba Logics** | [Logics-SWE-Env-2.5K](https://huggingface.co/datasets/Logics-MLLM/Logics-SWE-Env-2.5K) | Pro-618 for checkpoint selection. | **SWE:** SWE-bench Pro Public v2, HARD-51, and SWE-bench Multilingual. [Paper](https://arxiv.org/html/2609.23377v2) |
| **DeepSeek V4.1-Flash / 1017** | — | — | **SWE (1017):** DeepSWE v1.1, NL2Repo-Bench, and ProgramBench. <br> **Terminal (1017):** Terminal-Bench. [1017 model card](https://huggingface.co/deepseek-ai/DeepSeek-V4.1-Flash-1017) <br> **Cyber (V4.1-Flash):** CyberGym and SEC-Bench Pro. [V4.1-Flash model card](https://huggingface.co/deepseek-ai/DeepSeek-V4.1-Flash) |
| **MiniMax M4** | — | — | **SWE:** FrontierCode-AA, FrontierSWE, SWE-Marathon, SWE-sweep, and internal Code++. <br> **Terminal:** Terminal-Bench and Terminal-Bench-Science. <br> **Cyber:** Internal code-audit evaluation. [Technical report](https://github.com/MiniMax-AI/MiniMax-M4/blob/main/docs/MiniMax_M4_Technical_Report.pdf) · [Terminal evaluation](https://www.minimax.io/blog/m4) |

A dash indicates that this summary has no cited dataset for that use.
