# Agent Governance Kit（跨平台 Agent 治理工具包）

[![Verify](https://github.com/feng46430-cloud/agent-governance-kit/actions/workflows/verify.yml/badge.svg)](https://github.com/feng46430-cloud/agent-governance-kit/actions/workflows/verify.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

[English](README.md) | **简体中文**

一套**零第三方依赖、跨平台、跨模型、跨业务**的 AI 编程 Agent 治理工具包。完全基于 Python 3.11+ 标准库与开放标准 [agentskills.io](https://agentskills.io) `SKILL.md` 构建，将**确定性机械防线**（CLI 体检、生命周期钩子、跨模型只读审计）与**按需加载的软工作流技能**物理拆离，避免换工具、换电脑或换业务时重新踩坑。

## 整体架构

```mermaid
flowchart LR
    Work["代码与文档"] --> Hook["hook_guard.py<br/>实时钩子拦截"]
    Hook --> Gate["hygiene_gate.py<br/>静态卫生门禁"]
    Gate --> Whip["cross_model_whip.py<br/>跨模型只读审计"]
    Whip -->|通过验票| Ship["安全发布"]
    Whip -->|打回拦截| Flywheel["mistake-flywheel<br/>错题根因复盘"]
    Flywheel --> Filter["rule-admission-filter<br/>规则4重准入"]
    Filter -->|机械优先| Hook
```

## 模块清单

### 1. 确定性命令行引擎（`cli/`，零 LLM 依赖）

| 模块 | 路径 | 核心能力 |
| :--- | :--- | :--- |
| 静态卫生门禁 | [`cli/hygiene_gate.py`](cli/hygiene_gate.py) | 强检无 BOM/NUL 的严格 UTF-8、脱敏密钥与本机路径泄露检测、Markdown 相对死链、跨仓库 GitHub 404 与分支核验（`--repo-map`）、HTML 内联 `<script>` 语法校验（`node --check`）、Mermaid 中文单行长度（`<= 12`）、规则顶栏 `trigger: always_on` 锁、以及错题账本定量触发阈值。 |
| 生命周期钩子守卫 | [`cli/hook_guard.py`](cli/hook_guard.py) | 1 套共享策略核心（拦截高危 Shell 命令、写入/补丁中的密钥与本机路径泄露、可配置隔离目录边界）+ 3 套薄宿主适配器：`agy`（标准输出 JSON `allow`/`deny`）、`codex`（退出码 `2` 硬阻断，覆盖 `apply_patch`/heredoc 写入）与 `git-pre-commit`。 |
| 跨模型只读审计器 | [`cli/cross_model_whip.py`](cli/cross_model_whip.py) | 不绑厂商的只读审计封装（支持 `codex`、`claude`、`gemini` 或 `--custom-cmd` 任意本地/云端命令），强制 fail-closed 退出码（`0` 通过 / `3` 打回或格式异常 / `2` 触碰隔离边界 / `42` 上游限流），并签发绑定工作区指纹与输出摘要的 `[WHIP_TICKET]` 凭证。 |
| 运行日志哨兵 | [`cli/log_sentinel.py`](cli/log_sentinel.py) | 通用运行/构建/服务日志扫描与持续监听工具，支持可配置噪音白名单、P0/P1/P2 去重汇总与自动截取 `-20/+5` 行上下文。 |
| QA 用例单源校验器 | [`cli/testcase_gate.py`](cli/testcase_gate.py) | 机械化退出码 `0` 校验器：强检 RFC-4180 CSV ↔ Markdown 一致性、防未转义 `|` 撑爆表格，并拦截执行列（标题/前置/步骤/预期）中的代码黑话泄露。 |

### 2. 可单选开放标准技能包（`skills/`，共 13 项，支持 `--skills` 按需装配）

| 技能名 | 路径 | 用途 |
| :--- | :--- | :--- |
| `fact-search` | [`skills/fact-search/SKILL.md`](skills/fact-search/SKILL.md) | 零模型记忆一手查证：只认实时一手信源，查无实证显式拒答（完全独立可用）。 |
| `truth-judge` | [`skills/truth-judge/SKILL.md`](skills/truth-judge/SKILL.md) | 对抗式真相审判庭：实时查证 + `T1/T2/T3` 信源分级 + 反向辩证三连刀。 |
| `isolated-probe` | [`skills/isolated-probe/SKILL.md`](skills/isolated-probe/SKILL.md) | 隔离最小探针（`<= 150` 行）：先立秒砍线，正反双测，防沉没成本滚雪球。 |
| `feedback-digest` | [`skills/feedback-digest/SKILL.md`](skills/feedback-digest/SKILL.md) | 外部反馈只读去噪器：对照现状三栏分诊，防止盲从批评导致过度纠偏。 |
| `cross-model-whip` | [`skills/cross-model-whip/SKILL.md`](skills/cross-model-whip/SKILL.md) | 按架构风险分档路由与 `[WHIP_TICKET]` 跨模型只读验尸协议。 |
| `readonly-release-gate` | [`skills/readonly-release-gate/SKILL.md`](skills/readonly-release-gate/SKILL.md) | 写审物理隔离 + 发版前 6 项核查清单（含视觉渲染截图肉眼核验）。 |
| `mistake-flywheel` | [`skills/mistake-flywheel/SKILL.md`](skills/mistake-flywheel/SKILL.md) | 一键 4 步根因回溯（`A/B/C/D`）、合规错题入账与定量红队减负飞轮。 |
| `rule-admission-filter` | [`skills/rule-admission-filter/SKILL.md`](skills/rule-admission-filter/SKILL.md) | 规则新增/修订 4 重滤网：机械优先路由、全域去重、反膨胀守恒与 SSOT 唯一落点。 |
| `blackbox-ux-play` | [`skills/blackbox-ux-play/SKILL.md`](skills/blackbox-ux-play/SKILL.md) | 物理隔离黑箱首次体验诊断：适配任意 Web/桌面 UI/Demo/CLI 的不耐烦新用户排雷器。 |
| `runtime-log-sentinel` | [`skills/runtime-log-sentinel/SKILL.md`](skills/runtime-log-sentinel/SKILL.md) | 后台静默运行/构建日志哨兵与零信任脱水协议（前复现人话、后技术定位硬分栏）。 |
| `qa-testcase-gate` | [`skills/qa-testcase-gate/SKILL.md`](skills/qa-testcase-gate/SKILL.md) | 6 门禁软件 QA 用例设计 + 单源 CSV/MD 机械校验（`cli/testcase_gate.py`）+ 测试脚本硬契约。 |
| `autopilot-loop` | [`skills/autopilot-loop/SKILL.md`](skills/autopilot-loop/SKILL.md) | 有界三阶段无人值守闭环：外源定标、受控红→绿、独立只读复审与连续打回硬熔断。 |
| `multi-repo-release` | [`skills/multi-repo-release/SKILL.md`](skills/multi-repo-release/SKILL.md) | 多仓库单向发布拓扑、变更波及核查清单、公开仓脚手架与 6 步安全发布 SOP。 |

### 3. 模块化安装器与极简项目底盘

| 模块 | 路径 | 核心能力 |
| :--- | :--- | :--- |
| 模块化安装器 | [`install.py`](install.py) | 支持全量或 `--skills` 单选安装至 `agy`、`codex`、`cursor`、`claude`；支持 `--with-hooks` 处理器级原子无损合并原生 `hooks.json`（Codex 支持子目录向上自动寻址脚本）、`--with-git-hook` 与 `--with-agents-template`。 |
| 极简 `AGENTS.md` | [`templates/AGENTS.minimal.md`](templates/AGENTS.minimal.md) | `< 30` 行精简项目底盘模板，仅保留不可从代码自推导的核心不变量（根因优先、禁未测断言、受控红→绿、写审分离、防信息过载）。 |

## 快速上手

```bash
# 1. 运行仓库静态卫生门禁（跨仓防 404 可加 --repo-map repos.json）
python -B cli/hygiene_gate.py --root .

# 2. 查看内置的全部可单选技能
python -B install.py --list-skills

# 3. 预览按需安装技能 + AGY 原生钩子 + 极简 AGENTS.md（--dry-run 不写盘）
python -B install.py --target agy --dest /path/to/repo \
  --skills truth-judge,fact-search,isolated-probe --with-hooks --with-agents-template --dry-run

# 4. 为 Codex CLI 安装技能 + 原生拦截钩子 + Git pre-commit 守卫
python -B install.py --target codex --dest /path/to/repo --with-hooks --with-git-hook

# 5. 预览跨模型只读审计命令
python -B cli/cross_model_whip.py --provider codex --tier work --cwd . \
  --prompt "Audit changed files and raw test outputs" --dry-run

# 6. 运行全套受控红 -> 绿自动化单测
python -B -m unittest discover -s tests -v
```

## 自动化验证覆盖

| 测试套件 | 文件 | 覆盖范围 |
| :--- | :--- | :--- |
| 卫生门禁与安装器 | [`tests/test_governance_kit.py`](tests/test_governance_kit.py) | UTF-8/BOM/NUL、脱敏路径/密钥泄露、相对与跨仓 404、HTML 内联 `<script>` 语法（含 `data-src`/`data-type`）、Mermaid 中文 `<= 12`、顶栏锁、错题阈值、单选技能、处理器级原子合并、Codex 子目录钩子实跑、Git 钩子与 `AGENTS.md` 非破坏安装。 |
| 生命周期钩子守卫 | [`tests/test_hook_guard.py`](tests/test_hook_guard.py) | AGY 标准输出 `deny`/`allow`（`run_command`、`write_to_file`、`replace_file_content`）、Codex 退出码 `2`（`rm -rf /`、`Bash` 内嵌 `apply_patch` 泄露、隔离边界）、Git `pre-commit` 红→绿。 |
| 跨模型审计器 | [`tests/test_cross_model_whip.py`](tests/test_cross_model_whip.py) | Fail-closed 退出码 `3`（`FAIL`、格式/大小写不符、无证据裸 `PASS`）、退出码 `42` 限流、退出码 `2` 隔离边界、Git Diff 与非 ASCII 未跟踪文件指纹绑定、JSONL 用量账本。 |
| 运行日志哨兵 | [`tests/test_log_sentinel.py`](tests/test_log_sentinel.py) | P0/P1 严重异常检出与 `-20/+5` 上下文截取、内置及自定义噪音过滤、增量 `--offset` 扫描与 `--mode tail` 停止模式自动收队。 |
| QA 用例单源校验器 | [`tests/test_testcase_gate.py`](tests/test_testcase_gate.py) | CSV ↔ Markdown 单元格漂移、未转义 `|` 破坏列数、执行列代码黑话拦截与排查列放行、以及 UTF-8 BOM 单源同步全绿验证。 |

## 开源协议

[MIT](LICENSE)
