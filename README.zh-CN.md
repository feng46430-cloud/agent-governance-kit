# Agent Governance Kit（AI 编程 Agent 安全检查与审查工具包）

[![Verify](https://github.com/feng46430-cloud/agent-governance-kit/actions/workflows/verify.yml/badge.svg)](https://github.com/feng46430-cloud/agent-governance-kit/actions/workflows/verify.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

[English](README.md) | **简体中文**

一套跨平台、不绑定特定模型的命令行安全检查与独立只读审查工具包。**零第三方 Python 依赖**（仅使用 Python 3.11+ 标准库；HTML 内联 JS 语法检查和跨模型审查按需调用外部 CLI），配套可按需安装的 [agentskills.io](https://agentskills.io) `SKILL.md` 技能模块。

## 拦住哪 3 类常见 AI 翻车

- **乱删文件与敏感信息泄露**：在命令执行和文件写入前，自动拦截高危 Shell 命令（如强推 `main` 分支、`rm -rf /`）、硬编码密钥或本机路径，以及超出允许目录的越界写入。
- **隐藏的编码、断链与格式错误**：用非零退出码自动查出 UTF-8 BOM/NUL 乱码、Markdown 相对或跨仓死链、HTML 内联 `<script>` 语法错误，以及 CSV 与 Markdown 表格内容不一致。
- **写完代码自己判通过**：调用另一家模型 CLI 执行独立只读审查，审查失败或格式无效时默认阻断（退出码 `0` 通过、`3` 失败或无效、`2` 路径越界或参数错误、`42` 上游限流），并生成绑定当前工作区哈希的 `[WHIP_TICKET]` 审计回执。

## 快速上手

**前置条件**：安装 Python 3.11+，克隆本仓库后在仓库根目录执行以下命令。可选依赖：Node.js（用于检查 HTML 内联 `<script>` 语法；若未安装，运行检查时追加 `--allow-skip-html-js`），以及 `codex`、`claude` 或 `gemini` CLI（仅在不使用 `--dry-run` 发起真实跨模型审查时需要）。

### 1. 运行首条仓库检查命令

如需同时检查跨仓库 GitHub 链接，在命令末尾追加 `--repo-map repos.json`。

```bash
python -B cli/hygiene_gate.py --root .
```

**预期结果**：输出包含 `"passed": true` 与 `"violations": []` 的 JSON，退出码为 `0`。

### 2. 验证命令执行前自动拦截

在 Bash（macOS、Linux 或 Git Bash）中运行以下两条命令，分别触发拦截与放行：

```bash
# 拦截：禁止向 main 分支强制推送
echo '{"hookEventName":"PreToolUse","toolCall":{"name":"run_command","args":{"CommandLine":"git push --force origin main"}}}' \
  | python -B cli/hook_guard.py --adapter agy
```

**预期输出**：

```json
{"decision": "deny", "reason": "Blocked by agent-governance hook_guard: FORCE_PUSH_PROTECTED_BRANCH: blocked dangerous shell command"}
```

```bash
# 放行：只读 Git 查询命令正常通过
echo '{"hookEventName":"PreToolUse","toolCall":{"name":"run_command","args":{"CommandLine":"git status -sb"}}}' \
  | python -B cli/hook_guard.py --adapter agy
```

**预期输出**：

```json
{"decision": "allow"}
```

### 3. 预览并安装到目标仓库

先带 `--dry-run` 预览安装路径（不写入任何文件）。按需替换以下参数：

- `--target`：目标工具，可选 `agy`（Antigravity IDE）、`codex`、`cursor` 或 `claude`。
- `--dest`：目标项目根目录路径。
- `--skills`：逗号分隔的技能名（运行 `python -B install.py --list-skills` 查看全部 13 项；省略此参数默认全装）。
- `--with-hooks`：增量合并宿主 `hooks.json`（保留已有配置，当前支持 `agy` 和 `codex`）；若要在任意 Git 仓库启用提交前检查，改为或追加 `--with-git-hook`。

```bash
python -B install.py --target agy --dest /path/to/your-repo \
  --skills truth-judge,fact-search,isolated-probe --with-hooks --with-agents-template --dry-run
```

**预期结果**：输出包含 `"dry_run": true` 和计划写入路径的 JSON，不改动磁盘。确认路径无误后，去掉 `--dry-run` 再次运行以完成安装。

### 4. 预览跨模型独立只读审查

`--provider` 可选 `codex | claude | gemini | custom`；`--tier` 可选 `fast | work | deep`。先用 `--dry-run` 预览组装好的只读命令和回执指纹（不调用外部模型）：

```bash
python -B cli/cross_model_whip.py --provider codex --tier deep --cwd . \
  --prompt "Audit changed files and raw test outputs" --dry-run
```

**预期结果**：输出包含 `"dry_run": true`、`ticket_id`、`workspace_fingerprint` 和最终执行命令的 JSON，退出码为 `0`。去掉 `--dry-run` 即可发起真实审查。

### 5. 运行全部自动化测试

```bash
python -B -m unittest discover -s tests -v
```

**预期结果**：运行 22 项测试，末尾输出 `Ran 22 tests ... OK`，退出码为 `0`。

## 工作流程

```mermaid
flowchart LR
    Work["代码与文档"] --> Hook["hook_guard.py<br/>执行前拦截"]
    Hook --> Gate["hygiene_gate.py<br/>提交前检查"]
    Gate --> Whip["cross_model_whip.py<br/>跨模型只读审查"]
    Whip -->|审查通过| Ship["安全发布"]
    Whip -->|发现问题| Flywheel["mistake-flywheel<br/>故障根因复盘"]
    Flywheel --> Filter["rule-admission-filter<br/>规则精简审核"]
    Filter -->|优先写进脚本| Hook
```

## 工具与模块速查

### 1. 命令行检查脚本（`cli/`）

以下 5 个独立脚本可直接接入本地钩子、Git 提交钩子或 CI 流水线：

| 脚本 | 用途 |
| :--- | :--- |
| [`cli/hygiene_gate.py`](cli/hygiene_gate.py) | 检查 UTF-8 编码（拒绝 BOM/NUL）、密钥与本机路径泄露、相对与跨仓 404 死链、HTML 内联 `<script>` 语法（可选 `node --check`），以及可选的 Mermaid 中文节点长度、规则 YAML 头部（`trigger: always_on`）和历史故障记录检查。 |
| [`cli/hook_guard.py`](cli/hook_guard.py) | 在 Agent 执行命令或写文件前做安全拦截，适配 `agy`（Antigravity IDE，标准输出 JSON）、`codex`（退出码 `2` 阻断）和 `git-pre-commit`。 |
| [`cli/cross_model_whip.py`](cli/cross_model_whip.py) | 跨模型独立只读审查脚本（支持 `codex` / `claude` / `gemini` / `--custom-cmd`），审查不通过或格式异常时默认阻断（`0`/`3`/`2`/`42`），并生成绑定工作区哈希的 `[WHIP_TICKET]` 回执。 |
| [`cli/log_sentinel.py`](cli/log_sentinel.py) | 运行与构建日志扫描/监听脚本，支持过滤常见噪音、按严重级别（P0/P1/P2）去重，并截取报错前后 `-20/+5` 行上下文。 |
| [`cli/testcase_gate.py`](cli/testcase_gate.py) | 测试用例检查脚本：以 RFC-4180 CSV 为基准核对 Markdown 表格是否一致、排查漏转义竖线撑乱列数，并禁止在执行步骤中混入代码术语。 |

### 2. 可按需安装的技能模块（`skills/`，共 13 项，支持 `--skills` 单选）

所有模块均遵循 `agentskills.io` `SKILL.md` 格式，可按场景单独安装：

| 技能 | 用途 |
| :--- | :--- |
| [`fact-search`](skills/fact-search/SKILL.md) | 实时检索官方文档或一手来源，查不到时明确说明，不靠模型记忆猜测。 |
| [`truth-judge`](skills/truth-judge/SKILL.md) | 联网核对一手来源并按可靠度分级，专门从反面挑出方案漏洞与证据缺口。 |
| [`isolated-probe`](skills/isolated-probe/SKILL.md) | 在隔离目录限时写 `<= 150` 行的小实验，先定止损标准，再决定继续投入或放弃。 |
| [`feedback-digest`](skills/feedback-digest/SKILL.md) | 只读拆解外部评审意见并分三类归档，分清哪些该改、哪些需要核实、哪些不盲从。 |
| [`cross-model-whip`](skills/cross-model-whip/SKILL.md) | 按改动风险选择审查档位（`fast` / `work` / `deep`），配合 `[WHIP_TICKET]` 回执做跨模型独立只读审查。 |
| [`readonly-release-gate`](skills/readonly-release-gate/SKILL.md) | 隔离编写者与验收者角色；发版前逐项核对 6 项清单（包含页面实际截图验证）。 |
| [`mistake-flywheel`](skills/mistake-flywheel/SKILL.md) | 踩坑后按 4 步追查根因、追加脱敏故障台账，并定期清理过时规则。 |
| [`rule-admission-filter`](skills/rule-admission-filter/SKILL.md) | 新增规则前过 4 关：能写进脚本的优先写脚本、合并重复条款、控制规则总量、每条规则只留一处定义。 |
| [`blackbox-ux-play`](skills/blackbox-ux-play/SKILL.md) | 让隔离的新手角色直接试用 Web、桌面端、Demo 或 CLI，记录真实上手卡点。 |
| [`runtime-log-sentinel`](skills/runtime-log-sentinel/SKILL.md) | 后台持续监听运行和构建日志，把用户复现步骤和底层报错分栏整理。 |
| [`qa-testcase-gate`](skills/qa-testcase-gate/SKILL.md) | 按 6 项质量标准编写 QA 测试清单，配合脚本保持 CSV 与 Markdown 表格同步一致。 |
| [`autopilot-loop`](skills/autopilot-loop/SKILL.md) | 分三阶段推进自动开发，明确每步验收标准，连续失败时自动中止。 |
| [`multi-repo-release`](skills/multi-repo-release/SKILL.md) | 梳理多仓库发版顺序与影响范围清单，按 6 步流程执行安全发布。 |

### 3. 安装器与精简项目规则模板

以下两个文件用于把脚本、技能和基础约束接入现有仓库：

| 模块 | 用途 |
| :--- | :--- |
| [`install.py`](install.py) | 按需把 `--skills` 安装到 `agy`（Antigravity IDE）、`codex`、`cursor`、`claude`；增量合并 `hooks.json`（保留已有配置）、安装 Git `pre-commit` 钩子，并可生成精简 `AGENTS.md`（不覆盖已有文件）。 |
| [`templates/AGENTS.minimal.md`](templates/AGENTS.minimal.md) | 15 行精简项目规则模板，仅保留最核心的底线（先修根因、先复现报错再修通过、编写与审查分离）。 |

<details>
<summary><strong>自动化测试覆盖（5 个测试文件，共 22 项测试）</strong></summary>

| 测试文件 | 验证内容 |
| :--- | :--- |
| [`tests/test_governance_kit.py`](tests/test_governance_kit.py) | UTF-8 编码与 BOM/NUL 检查、密钥与路径泄露、相对与跨仓 404、HTML 内联脚本、可选 Mermaid/YAML 头部/故障台账检查、单选安装与增量合并钩子。 |
| [`tests/test_hook_guard.py`](tests/test_hook_guard.py) | Antigravity IDE（`agy`）标准输出 `deny`/`allow`、Codex 退出码 `2` 阻断（高危命令、`apply_patch` 泄露、受保护目录）与 Git `pre-commit` 拦截。 |
| [`tests/test_cross_model_whip.py`](tests/test_cross_model_whip.py) | 退出码 `3`（打回、格式无效、无证据裸 `PASS`）、退出码 `42` 限流、退出码 `2` 目录隔离、工作区哈希绑定与 JSONL 审计日志。 |
| [`tests/test_log_sentinel.py`](tests/test_log_sentinel.py) | 严重报错检出与 `-20/+5` 行上下文截取、内置及自定义噪音过滤、增量 `--offset` 扫描与 `--mode tail` 自动停止。 |
| [`tests/test_testcase_gate.py`](tests/test_testcase_gate.py) | CSV 与 Markdown 内容不一致、漏转义竖线撑乱列数、禁止在执行步骤中写入代码术语，以及 UTF-8 BOM CSV 正常通过。 |

</details>

## 开源协议

[MIT](LICENSE)
