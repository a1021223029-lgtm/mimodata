# MiMo-V2.6 Agentic RL Dataset in Harbor

## Why the dataset is useful

- **Complete tasks.** Each Harbor task packages the prompt, environment configuration, and grader together. An agent can work in a real repository or another task environment and receive a score for what it produces.
- **Rewards tied to the deliverable.** Code and Terminal use executable tests. General combines rule checks and model judgments. Webdev grades a rendered page.
- **A shared way to run tasks.** Harbor calls the verifier supplied with each task. The public DSV4 recipe already uses this interface for MiMo Code and Terminal.

## Dataset scope

Xiaomi's original release contains **7,684 rows** across five subsets. Its General subset includes **925 knowledge-work tasks** and **64 Terminal tasks**. FineEnvs packages Terminal separately and uses an earlier Code snapshot with **2,698 tasks**. Xiaomi's current Code split contains **2,602** after the removal of 96 rows. The FineEnvs collection contains **7,780 tasks** across six subsets.

[Xiaomi dataset](https://huggingface.co/datasets/XiaomiMiMo/MiMo-V2.6-RL-oss) · [FineEnvs Harbor collection](https://huggingface.co/collections/FineEnvs/mimo-v26-rl-in-harbor) · [Code dataset update](https://huggingface.co/datasets/XiaomiMiMo/MiMo-V2.6-RL-oss/commit/6b9046cc42d85c2cf3d6dd3aa9d007897b9a5ccf)

## Walk through one Code task

Open `format-code-task-000001` to see what a runnable task contains.

- **`instruction.md`** is the prompt the agent reads. It asks for a fix to a stuck transaction that blocks later transactions from the same account.
- **`task.toml`** tells Harbor which image and working directory to use, what setup to run, and how long to allow for the agent and verifier.
- **`environment/`** holds the environment definition and setup files.
- **`tests/`** contains the hidden test patch and the grading script. After the agent finishes, Harbor calls `tests/test.sh`. If the tests pass, the task earns a reward of 1.

[Open the example task directory](https://huggingface.co/datasets/FineEnvs/MiMo-V2.6-RL-harbor-code/tree/main/tasks/format-code-task-000001)

## Code · 2,698 tasks

- **Task** — Fix a bug, implement a feature, or address a regression in a real repository.
- **Example (`format-code-task-000001`)** — A transaction that exceeds the block gas limit can get stuck and block later transactions from the same account. The agent fixes how the code handles transactions that can never fit in a block. Hidden tests check the submitted fix. [Task brief](https://huggingface.co/datasets/FineEnvs/MiMo-V2.6-RL-harbor-code/blob/main/tasks/format-code-task-000001/instruction.md)
- **Reward** — After the agent finishes, the verifier resets the paths touched by the hidden test patch, applies the patch, and runs the tests. A successful exit earns 1. A test command that exits unsuccessfully earns 0. If the hidden test patch cannot be applied, the verifier reports an error without writing a reward.
- **Reward hacking prevention** — Harbor adds hidden tests after the agent finishes, clears old logs, patches, build outputs, and selected caches, and blocks common online sources of answers. The Harbor 1.3.0 sample inspected starts Git cleanup only when it finds extra commits in normal Git history. A commit that has disappeared from that history can still be stored on disk and missed by this check.

[Harbor Code](https://huggingface.co/datasets/FineEnvs/MiMo-V2.6-RL-harbor-code) · [Harbor example setup](https://huggingface.co/datasets/FineEnvs/MiMo-V2.6-RL-harbor-code/blob/main/tasks/format-code-task-000001/task.toml#L146)

## Terminal · 64 tasks

- **Task** — Complete a command-line job, such as repairing a workflow or getting a tool to work.
- **Reward** — Each task has its own pytest suite. All tests must pass to earn 1. A partial pass earns 0.
- **Reward hacking prevention** — Harbor adds tests after the agent finishes, checks for changes to protected files or the test environment, and blocks common online sources of answers.

[Harbor Terminal](https://huggingface.co/datasets/FineEnvs/MiMo-V2.6-RL-harbor-terminal) · [Original Terminal grader analysis](https://ai.satyajit.si/articles/mimo-rl-environments) · [FineEnvs parity experiment](https://huggingface.co/datasets/FineEnvs/MiMo-V2.6-RL-harbor-code/blob/main/parity.md)

## Cyber · 1,000 tasks

- **Task** — Reproduce a specified historical memory safety bug from ARVO in an isolated environment.
- **Example (`arvo_10055`)** — This task covers a historical stack buffer overflow in GraphicsMagick. The verifier gives 1 only when the reported error type and location match the target. An unrelated crash earns 0. [Task configuration](https://huggingface.co/datasets/FineEnvs/MiMo-V2.6-RL-harbor-cyber/blob/main/tasks/arvo_10055/task.toml)
- **Reward** — The image’s verifier gives 1 when the observed error type and location match the target. Otherwise it gives 0.
- **Reward hacking prevention** — The verifier checks the observed runtime result and rejects unrelated crashes. Harbor runs the agent under an unprivileged account and blocks common online sources of answers.

[Harbor Cyber](https://huggingface.co/datasets/FineEnvs/MiMo-V2.6-RL-harbor-cyber)

## Webdev · 2,093 tasks

- **Task** — Build a website or web app from a design brief and deliver a page that renders in a browser.
- **Reward** — A headless browser renders a full-page screenshot. The default vision judge, Llama 4 Maverick, scores layout, typography, color, spacing, content, assets, and how well the page meets the brief.
- **Reward hacking prevention** — The verifier captures its own screenshot. On HF Sandbox, it clears prewritten score files and leftover processes before grading in the same container. The 1.3.0 domain-blocking update did not cover Webdev. Screenshot scores mainly capture visual quality. Interaction behavior needs a separate check.

[Harbor Webdev](https://huggingface.co/datasets/FineEnvs/MiMo-V2.6-RL-harbor-webdev) · [Harbor example verifier](https://huggingface.co/datasets/FineEnvs/MiMo-V2.6-RL-harbor-webdev/blob/main/tasks/dasyn_260630_00001/tests/test.sh)

## General · 925 tasks

The agent completes knowledge-work tasks in simulated business environments, such as analyzing records, preparing a report, or updating business data. The verifier combines automated checks with a text model that scores the output against a rubric. The text judge needs an available model endpoint.

[Harbor General](https://huggingface.co/datasets/FineEnvs/MiMo-V2.6-RL-harbor-general)

## Music · 1,000 tasks

The task asks for a piece of music in ABC notation. The rule-based grader checks whether the piece can be converted to MIDI and scores its musical features against reference distributions.

[Harbor Music](https://huggingface.co/datasets/FineEnvs/MiMo-V2.6-RL-harbor-music)

## How DSV4 uses the dataset

The published DSV4 recipe uses a MiMo snapshot with **2,762 Code and Terminal tasks**. Its `prepare_data.py` indexes existing Harbor task directories in Parquet. Uni-Agent passes the selected task directory to Harbor. Harbor starts the E2B sandbox, runs the agent, calls the task's verifier, and writes a `result.json` file that Uni-Agent reads. Each task keeps its own grading logic.

[DSV4 recipe](https://github.com/verl-project/uni-agent/tree/dsv4f_recipe/examples/dsv4_rl) · [Data preparation](https://github.com/verl-project/uni-agent/blob/dsv4f_recipe/examples/dsv4_rl/prepare_data.py)

The Git cleanup observation above comes from one Harbor 1.3.0 Code sample. The underlying images were not tested for remaining Git objects.
