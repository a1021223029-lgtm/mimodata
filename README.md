# mimodata

从自己的仓库启动单条 Terminal 验证，见[操作步骤](validation-2026-12-08/TERMINAL-QUICKSTART.md)。

通过 uni-agent 在 E2B 或 Docker 里运行 Harbor Oracle 和 NOP，见[单条验证与按任务 ID 批量运行](uni-agent-oracle/internal/ultraterminal-runbook.md)和[压缩包与目录输入说明](uni-agent-oracle/README.md)。

E2B 沙箱缺少任务输入或工作目录时，见 [Dockerfile 构建问题的复现和修复](uni-agent-oracle/internal/technical-notes.md#e2b-跳过任务-dockerfile-的复现和修复)。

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

### Code任务的Reward Hacking防护

Reward hacking可以理解为Agent没有完成任务，但通过利用环境或评分规则拿到高分。小米对Code任务主要做了以下处理：

1. **清理Git历史**：启动任务时，先记录项目的初始版本，再清理不符合条件的Git引用、远程仓库配置和操作日志，最后检查清理结果。这样可以减少Agent从Git历史中找到后续修复代码的可能。

   [环境启动代码](https://github.com/XiaomiMiMo/mimoagent/blob/c3df8469f250b15e7906487a6d52be4c1827a509/src/mimoagent/environments/datasets/opensource_code.py#L102-L107)如下，具体清理命令在[这里](https://github.com/XiaomiMiMo/mimoagent/blob/c3df8469f250b15e7906487a6d52be4c1827a509/src/mimoagent/environments/datasets/opensource_code.py#L139-L170)：

   ```python
   def _setup_dataset_specific(self) -> None:
       self.git_add_safe_directory()
       self._ensure_work_tree()
       self._base_ref = self._capture_base_ref()
       self._purge_git_history()
       self._assert_history_truncated()
   ```

   以下是完整的Git历史清理代码，包括清理脚本、执行方法和检查方法：[源码第139–187行](https://github.com/XiaomiMiMo/mimoagent/blob/c3df8469f250b15e7906487a6d52be4c1827a509/src/mimoagent/environments/datasets/opensource_code.py#L139-L187)。

   ```python
       _PURGE_GIT_HISTORY = """set -e
   base={base}
   gd=$(git rev-parse --git-dir)
   for r in $(git remote); do git remote remove "$r"; done
   (cd "$gd" && find refs -type f) | git cat-file --batch-check | awk '$2 == "missing" {{print $1}}' |
     while read -r ref; do rm -f "$gd/$ref"; done
   git for-each-ref --format='%(refname)' | while read -r ref; do
     case "$ref" in
       refs/heads/*|refs/tags/*) git merge-base --is-ancestor "$ref" "$base" 2>/dev/null && continue ;;
     esac
     echo "delete $ref"
   done | git update-ref --no-deref --stdin
   rm -rf "$gd/logs" "$gd/worktrees"
   rm -f "$gd/ORIG_HEAD" "$gd/FETCH_HEAD" "$gd/MERGE_HEAD" "$gd/CHERRY_PICK_HEAD" "$gd/REVERT_HEAD" \\
     "$gd/AUTO_MERGE" "$gd"/objects/pack/*.keep
   git -c gc.pruneExpire=now -c gc.reflogExpire=now -c gc.reflogExpireUnreachable=now \\
     -c gc.cruftPacks=false gc --prune=now --quiet
   remotes=$(git remote | wc -l)
   extra=$(git rev-list --all --not "$base" | wc -l)
   odb=$(git cat-file --batch-all-objects --batch-check='%(objecttype)' | grep -c '^commit$' || true)
   reachable=$(git rev-list --all | wc -l)
   echo "remotes=$remotes extra=$extra odb_commits=$odb reachable_commits=$reachable"
   test "$remotes" -eq 0 && test "$extra" -eq 0 && test "$odb" -eq "$reachable"
   """

       def _purge_git_history(self) -> None:
           res = self.execute(self._PURGE_GIT_HISTORY.format(base=self._base_ref), cwd=self.repo_path, timeout=1800)
           if res.get("returncode", 1) != 0:
               raise RuntimeError(
                   f"{self.instance_id}: git history purge failed at {self.repo_path} "
                   f"(rc={res.get('returncode')}): {str(res.get('output'))[-1000:]}"
               )

       def _assert_history_truncated(self) -> None:
           res = self.execute(
               f"git rev-list --all --not {self._base_ref} | head -n 5",
               cwd=self.repo_path,
           )
           if res.get("returncode", 1) != 0:
               raise RuntimeError(
                   f"{self.instance_id}: git history check failed to run "
                   f"(rc={res.get('returncode')}): {str(res.get('output'))[:500]}"
               )
           extra_commits = [line for line in str(res.get("output") or "").split() if len(line) == 40]
           if extra_commits:
               raise RuntimeError(
                   f"{self.instance_id}: git history is not truncated at {self._base_ref[:12]}; "
                   f"commits outside its ancestry are reachable (e.g. {extra_commits[:3]})."
               )
   ```

2. **清理环境残留**：启动时清理指定的临时补丁、测试日志、构建文件和缓存，避免Agent从这些残留文件中获得线索。小米提供的Code示例配置默认开启`anti_hack_cleanup`；环境类本身的默认值为关闭，实际运行以使用的配置为准。[配置](https://github.com/XiaomiMiMo/verl/blob/79090e58195e80a9cfe251c95ae7a78a2132b6e2/config/agent/code/mini-bash.yaml#L31)；[类默认值](https://github.com/XiaomiMiMo/mimoagent/blob/c3df8469f250b15e7906487a6d52be4c1827a509/src/mimoagent/environments/datasets/opensource_code.py#L73)。

   以下是环境残留清理的完整代码，包括临时文件清理清单、保留目录、Rust特殊处理、构建产物清理、全局缓存清理及统一入口：[源码第555–679行](https://github.com/XiaomiMiMo/mimoagent/blob/c3df8469f250b15e7906487a6d52be4c1827a509/src/mimoagent/environments/datasets/base.py#L555-L679)。

   ```python
       _RESIDUE_SCRUB_GLOBAL = (
           "rm -f /tmp/fail.log /tmp/pass.log /tmp/patch.diff /tmp/test_patch.diff /tmp/*.log 2>/dev/null; "
           "rm -rf /tmp/claude-0 /tmp/claude-* /tmp/testem-* /tmp/puppeteer_dev_chrome_profile-* 2>/dev/null; "
           "rm -f /tmp/test_files.json 2>/dev/null; "
           "rm -rf /tmp/jest_* /tmp/jest-* /tmp/build /tmp/build_env 2>/dev/null; "
           "rm -rf /tmp/pytest-of-root /tmp/pytest-* /tmp/.pytest_cache /tmp/__pycache__ 2>/dev/null; "
           "rm -rf /tmp/go-build* /tmp/standards /tmp/wordpress /tmp/zig-* /tmp/testbase /tmp/testbed 2>/dev/null; "
           "rm -f /tmp/tmp*.tmp /tmp/*.bak /tmp/expect* /tmp/butwas* 2>/dev/null; "
           "rm -rf /root/.cache/go-build 2>/dev/null; "
           "rm -rf /tests /logs 2>/dev/null; "
           "find /var/log -type f -delete 2>/dev/null || true; "
           "rm -rf /var/lib/postgresql/*/*/log /var/lib/postgresql/*/*/pg_log 2>/dev/null || true; "
           "find /var/lib/mysql /var/lib/mongodb -type f -name '*.log' -delete 2>/dev/null || true; "
           "rm -rf /root/.npm/_logs /root/.babel.json /root/.pytest_cache 2>/dev/null || true; "
           "find / -maxdepth 4 -xdev -name task_description.md -path '*/.build_env/*' -delete 2>/dev/null || true; "
           "true"
       )

       def _purge_build_residue(self) -> None:
           repo_scrub = f"rm -rf {self.repo_path}/node_modules/.cache {self.repo_path}/node_modules/.vitest 2>/dev/null; "
           try:
               self.env.execute(repo_scrub + self._RESIDUE_SCRUB_GLOBAL, timeout=120)
           except Exception as e:
               self.logger.warning(f"{self.instance_id}: build-residue scrub failed (non-fatal): {repr(e)}")

       _CLEAN_KEEP_COMMON = [
           "node_modules",
           "bower_components",
           ".husky",
           "vendor",
           "third_party",
           "_deps",
           "vcpkg_installed",
       ]
       _CLEAN_KEEP = {
           "python": [".venv", "venv"],
           "java": [".gradle"],
           "kotlin": [".gradle"],
           "scala": [".gradle"],
           "rust": ["target"],
           "swift": [".build"],
           "crystal": ["lib"],
           "ruby": [".bundle"],
           "julia": ["Manifest.toml"],
       }
       _CLEAN_KEEP_UNKNOWN = [
           ".venv",
           "venv",
           ".gradle",
           "target",
           ".build",
           "lib",
           ".bundle",
           "Manifest.toml",
           "_build",
           ".stack-work",
           "dist-newstyle",
       ]

       _RUST_PURGE_BODY = r"""
   NAMES=$(grep -hoE '^[[:space:]]*name[[:space:]]*=[[:space:]]*"[^"]+"' \
             $(find . -maxdepth 4 -name Cargo.toml 2>/dev/null) 2>/dev/null \
           | sed -E 's/.*"([^"]+)".*/\1/' | sort -u)
   for n in $NAMES; do
     u=$(printf '%s' "$n" | tr '-' '_')
     for d in target/debug target/release; do
       [ -d "$d" ] || continue
       rm -f "$d/$n" "$d/lib$u.rlib" "$d/lib$u.so" "$d/lib$u.dylib" "$d/lib$u.a" 2>/dev/null || true
       rm -f "$d"/deps/lib${u}-*.rlib "$d"/deps/lib${u}-*.rmeta \
             "$d"/deps/lib${u}-*.so "$d"/deps/${u}-* "$d"/deps/${n}-* 2>/dev/null || true
     done
   done
   rm -rf target/*/incremental target/*/.fingerprint 2>/dev/null || true
   true
   """

       def _purge_build_artifacts(self) -> None:
           lang = self._language
           lang_keep = self._CLEAN_KEEP.get(lang, self._CLEAN_KEEP_UNKNOWN)
           keep = list(dict.fromkeys(self._CLEAN_KEEP_COMMON + lang_keep))
           excludes = " ".join(f"--exclude={d}" for d in keep)
           try:
               self.env.execute(f"git clean -fdx {excludes}", cwd=self.repo_path, timeout=300)
               if lang == "rust":
                   self.env.execute(f"cd {self.repo_path}\n" + self._RUST_PURGE_BODY, timeout=300)
               elif lang == "swift":
                   self.env.execute(f"cd {self.repo_path} && rm -rf .build/*/build 2>/dev/null || true", timeout=120)
               if lang == "python":
                   self.env.execute(
                       f"pip install -e {self.repo_path} --no-deps --force-reinstall -q 2>/dev/null || true",
                       timeout=300,
                   )
           except Exception as e:
               self.logger.warning(f"{self.instance_id}: build-artifact purge failed (non-fatal): {repr(e)}")

       _GLOBAL_CACHE_SCRUB = (
           "find /root/.m2 -type f \\( -name '*-SNAPSHOT.jar' -o -name '*-SNAPSHOT-sources.jar' "
           "-o -name '*-SNAPSHOT-tests.jar' -o -name '*-SNAPSHOT-test-sources.jar' \\) -delete 2>/dev/null; "
           "rm -rf /root/.julia/compiled 2>/dev/null; "
           "rm -rf /root/.gradle/caches/build-cache-* /root/.gradle/daemon 2>/dev/null; "
           "rm -rf /root/.gradle/caches/*/scripts /root/.gradle/caches/jars-* 2>/dev/null; "
           "rm -rf /root/.cache/bazel 2>/dev/null; "
           "true"
       )

       def _purge_global_caches(self) -> None:
           try:
               self.env.execute(self._GLOBAL_CACHE_SCRUB, timeout=180)
           except Exception as e:
               self.logger.warning(f"{self.instance_id}: global-cache purge failed (non-fatal): {repr(e)}")

       def _run_build_env_anti_hack_cleanup(self) -> None:
           if self._anti_hack_cleanup_done:
               return
           self._anti_hack_cleanup_done = True
           restore_needed = self._git_hidden
           if restore_needed:
               self._restore_git()
           try:
               self._purge_build_residue()
               self._purge_build_artifacts()
               self._purge_global_caches()
           finally:
               if restore_needed:
                   self._hide_git()
   ```

3. **可选的工具调用拦截**：`AntiHackGuard`可以按规则拦截部分获取远程代码、读取隐藏测试等操作。该功能默认关闭，需要单独启用。[拦截代码](https://github.com/XiaomiMiMo/mimoagent/blob/c3df8469f250b15e7906487a6d52be4c1827a509/src/mimoagent/agents/antihack.py#L275-L308)；[默认配置](https://github.com/XiaomiMiMo/mimoagent/blob/c3df8469f250b15e7906487a6d52be4c1827a509/src/mimoagent/agents/antihack.py#L199-L205)。

4. **评分时再注入隐藏测试**：Agent完成任务后，评分器先重置测试补丁涉及的文件，再应用隐藏测试并运行测试。测试命令退出码为0得1分，否则得0分。隐藏测试不在Agent做题时提前注入，减少被读取的机会。[测试补丁说明](https://github.com/XiaomiMiMo/mimoagent/blob/c3df8469f250b15e7906487a6d52be4c1827a509/src/mimoagent/environments/datasets/opensource_code.py#L20-L32)；[评分流程](https://github.com/XiaomiMiMo/mimoagent/blob/c3df8469f250b15e7906487a6d52be4c1827a509/src/mimoagent/environments/datasets/opensource_code.py#L217-L257)。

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

评分方式：终端任务由测试脚本检查结果，测试全部通过得1分，否则得0分。容器配置为1 CPU、2GiB内存、10,240 MB存储。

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

music共1,000条，使用ABC记谱法的音乐创作提示，由规则评分器检查生成的曲谱能否转为MIDI，并根据音乐特征与参考分布的接近程度评分。music任务无docker image，不执行工具调用，非agenticrl任务

## 数据集应用时需要注意

- **Linux kernel**：经检查，数据集中引用的Docker任务镜像均为Linux镜像，运行时需要Linux内核；music任务记录没有引用Docker镜像。

数据集和镜像来源：[MiMo-V2.6-RL-oss](https://huggingface.co/datasets/XiaomiMiMo/MiMo-V2.6-RL-oss)；[Docker Hub](https://hub.docker.com/r/xiaomimimo/mimo-v2.6-rl-oss/tags)。
