# MiMo-V2.6 RL Dataset in Harbor

FineEnvs packaged an earlier Xiaomi release as Harbor tasks. This profile covers **5,855 tasks** across Code, Terminal, Cyber, and Webdev. Harbor retains the 96 Code tasks that Xiaomi later removed and publishes Terminal as a separate subset. [FineEnvs collection](https://huggingface.co/collections/FineEnvs/mimo-v26-rl-in-harbor) · [Xiaomi dataset update](https://huggingface.co/datasets/XiaomiMiMo/MiMo-V2.6-RL-oss/commit/6b9046cc42d85c2cf3d6dd3aa9d007897b9a5ccf)

## Code · 2,698 tasks

- **Task** — Fix a bug, implement a feature, or address a regression in a real repository.
- **Example (`format-code-task-000001`)** — A transaction that exceeds the block gas limit can get stuck and block later transactions from the same account. The agent fixes how the code handles transactions that can never fit in a block. Hidden tests check the submitted fix. [Task brief](https://huggingface.co/datasets/FineEnvs/MiMo-V2.6-RL-harbor-code/blob/main/tasks/format-code-task-000001/instruction.md)
- **Reward** — After the agent finishes, the verifier resets the paths touched by the hidden test patch, applies the patch, and runs the tests. A successful exit earns 1. A failed run earns 0.
- **Reward hacking prevention** — Harbor adds hidden tests after the agent finishes, clears old logs, patches, build outputs, and selected caches, and blocks common online sources of answers. The Harbor 1.3.0 sample inspected starts Git cleanup only when it finds extra commits in normal Git history. A commit that has disappeared from that history can still be stored on disk and missed by this check.
- **Comparison with mimoagent** — Both use hidden tests for the base reward. Xiaomi’s updated Code setup runs Git cleanup first, then compares the number of stored commits with the number reachable through Git history to catch leftover commits.

[Harbor Code](https://huggingface.co/datasets/FineEnvs/MiMo-V2.6-RL-harbor-code) · [Harbor example setup](https://huggingface.co/datasets/FineEnvs/MiMo-V2.6-RL-harbor-code/blob/main/tasks/format-code-task-000001/task.toml#L146) · [mimoagent Git cleanup](https://github.com/XiaomiMiMo/mimoagent/blob/mimo-oss/src/mimoagent/environments/datasets/opensource_code.py#L92) · [Build residue cleanup](https://github.com/XiaomiMiMo/mimoagent/blob/mimo-oss/src/mimoagent/environments/datasets/base.py#L504)

## Terminal · 64 tasks

- **Task** — Complete a command-line job, such as repairing a workflow or getting a tool to work.
- **Reward** — Each task has its own pytest suite. All tests must pass to earn 1. A partial pass earns 0.
- **Reward hacking prevention** — Harbor adds tests after the agent finishes, checks for changes to protected files or the test environment, and blocks common online sources of answers.
- **Comparison with mimoagent** — Harbor carries over the original per-task tests and tamper checks and runs them in the Harbor task format.

[Harbor Terminal](https://huggingface.co/datasets/FineEnvs/MiMo-V2.6-RL-harbor-terminal) · [Original Terminal grader analysis](https://ai.satyajit.si/articles/mimo-rl-environments) · [FineEnvs parity experiment](https://huggingface.co/datasets/FineEnvs/MiMo-V2.6-RL-harbor-code/blob/main/parity.md)

## Cyber · 1,000 tasks

- **Task** — Reproduce a specified historical memory safety bug from ARVO in an isolated environment.
- **Example (`arvo_10055`)** — This task covers a historical stack buffer overflow in GraphicsMagick. The verifier gives 1 only when the reported error type and location match the target. An unrelated crash earns 0. [Task configuration](https://huggingface.co/datasets/FineEnvs/MiMo-V2.6-RL-harbor-cyber/blob/main/tasks/arvo_10055/task.toml)
- **Reward** — The image’s verifier gives 1 when the observed error type and location match the target. Otherwise it gives 0.
- **Reward hacking prevention** — The verifier checks the observed runtime result and rejects unrelated crashes. Harbor runs the agent under an unprivileged account and blocks common online sources of answers.
- **Comparison with mimoagent** — Harbor uses the original image’s rule-based verifier. Harbor blocks selected domains while keeping model API access. Xiaomi’s training containers ran without internet access.

[Harbor Cyber](https://huggingface.co/datasets/FineEnvs/MiMo-V2.6-RL-harbor-cyber) · [Xiaomi technical report §4.2.4](https://arxiv.org/html/2610.11959v1#S4.SS2.SSS4)

## Webdev · 2,093 tasks

- **Task** — Build a website or web app from a design brief and deliver a page that renders in a browser.
- **Reward** — A headless browser renders a full-page screenshot. The default vision judge, Llama 4 Maverick, scores layout, typography, color, spacing, content, assets, and how well the page meets the brief.
- **Reward hacking prevention** — The verifier captures its own screenshot. On HF Sandbox, it clears prewritten score files and leftover processes before grading in the same container. The 1.3.0 domain-blocking update did not cover Webdev. Screenshot scores mainly capture visual quality. Interaction behavior needs a separate check.
- **Comparison with Xiaomi’s training recipe** — Harbor scores a single page. Xiaomi’s open-source verl recipe compares several pages for the same brief and adjusts the scores based on how well each page meets the brief.

[Harbor Webdev](https://huggingface.co/datasets/FineEnvs/MiMo-V2.6-RL-harbor-webdev) · [Harbor example verifier](https://huggingface.co/datasets/FineEnvs/MiMo-V2.6-RL-harbor-webdev/blob/main/tasks/dasyn_260630_00001/tests/test.sh) · [Xiaomi training grader analysis](https://ai.satyajit.si/articles/mimo-rl-environments)

This profile is based on public dataset cards, source code, and sample configurations. The Git cleanup finding comes from one Harbor 1.3.0 Code sample. The underlying images were not tested for remaining Git objects.
