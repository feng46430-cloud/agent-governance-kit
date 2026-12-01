#!/usr/bin/env python3
"""Cross-platform modular installer for Agent Governance Kit (v0.3).

Supports:
  1. Portable agentskills.io skills (all 13 or selective `--skills a,b`):
       Workspace scope (--scope workspace, default):
         - agy / cursor / codex -> <dest>/.agents/skills/
         - claude               -> <dest>/.claude/skills/
       Global scope (--scope global, --dest defaults to user home):
         - agy                  -> <home>/.gemini/config/skills/
         - cursor               -> <home>/.cursor/skills/
         - codex                -> <home>/.codex/skills/
         - claude               -> <home>/.claude/skills/
  2. Verified lifecycle hooks (--with-hooks, safe idempotent JSON merge):
       - agy   -> <dest>/.agents/hooks.json (workspace) or <home>/.gemini/config/hooks.json (global)
       - codex -> <dest>/.codex/hooks.json (workspace) or <home>/.codex/hooks.json (global)
  3. Universal Git pre-commit guard (--with-git-hook)
  4. Minimal AGENTS.md starter (--with-agents-template, never overwrites existing AGENTS.md)
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import stat
import sys
from pathlib import Path
from typing import Any

SCOPE_SKILL_SUBDIRS: dict[str, dict[str, Path]] = {
    "workspace": {
        "agy": Path(".agents") / "skills",
        "cursor": Path(".agents") / "skills",
        "codex": Path(".agents") / "skills",
        "claude": Path(".claude") / "skills",
    },
    "global": {
        "agy": Path(".gemini") / "config" / "skills",
        "cursor": Path(".cursor") / "skills",
        "codex": Path(".codex") / "skills",
        "claude": Path(".claude") / "skills",
    },
}

HOOK_CONFIG_SUBPATHS: dict[str, dict[str, Path]] = {
    "workspace": {
        "agy": Path(".agents") / "hooks.json",
        "codex": Path(".codex") / "hooks.json",
    },
    "global": {
        "agy": Path(".gemini") / "config" / "hooks.json",
        "codex": Path(".codex") / "hooks.json",
    },
}

TARGET_CHOICES: tuple[str, ...] = ("agy", "cursor", "codex", "claude")
HOOK_SUPPORTED_TARGETS: tuple[str, ...] = ("agy", "codex")

KIT_SKILLS: tuple[str, ...] = (
    "readonly-release-gate",
    "rule-admission-filter",
    "mistake-flywheel",
    "fact-search",
    "truth-judge",
    "isolated-probe",
    "feedback-digest",
    "cross-model-whip",
    "blackbox-ux-play",
    "runtime-log-sentinel",
    "qa-testcase-gate",
    "autopilot-loop",
    "multi-repo-release",
)

GUARD_SCRIPTS: tuple[str, ...] = (
    "hygiene_gate.py",
    "hook_guard.py",
    "cross_model_whip.py",
    "log_sentinel.py",
    "testcase_gate.py",
)
MANAGED_HOOK_NAME = "agent-governance-guard"
GIT_HOOK_MARKER = "# managed-by: agent-governance-kit"


def get_kit_root() -> Path:
    return Path(__file__).resolve().parent


def get_source_skills_dir() -> Path:
    """Resolve the bundled skills directory relative to this installer script."""
    return get_kit_root() / "skills"


def parse_selected_skills(raw_skills: str | None) -> tuple[str, ...]:
    if not raw_skills or raw_skills.strip().lower() == "all":
        return KIT_SKILLS
    chosen: list[str] = []
    for item in raw_skills.split(","):
        name = item.strip()
        if not name:
            continue
        if name not in KIT_SKILLS:
            raise ValueError(f"Unknown skill '{name}'. Available: {', '.join(KIT_SKILLS)}")
        if name not in chosen:
            chosen.append(name)
    if not chosen:
        raise ValueError("No valid skills selected.")
    return tuple(chosen)


def _is_managed_agy_handler(handler: Any) -> bool:
    if not isinstance(handler, dict):
        return False
    cmd = str(handler.get("command", ""))
    return "./hooks/scripts/hook_guard.py --adapter agy" in cmd


def _merge_agy_hooks(existing: dict[str, Any], python_cmd: str) -> dict[str, Any]:
    merged = dict(existing)
    group = dict(merged.get(MANAGED_HOOK_NAME)) if isinstance(merged.get(MANAGED_HOOK_NAME), dict) else {}
    existing_pre = list(group.get("PreToolUse")) if isinstance(group.get("PreToolUse"), list) else []

    cleaned_pre: list[Any] = []
    for entry in existing_pre:
        if not isinstance(entry, dict) or not isinstance(entry.get("hooks"), list):
            cleaned_pre.append(entry)
            continue
        remaining = [h for h in entry["hooks"] if not _is_managed_agy_handler(h)]
        if remaining:
            entry_copy = dict(entry)
            entry_copy["hooks"] = remaining
            cleaned_pre.append(entry_copy)

    cleaned_pre.append(
        {
            "matcher": "run_command|write_file|edit_file|write_to_file|replace_file_content|multi_replace_file_content",
            "hooks": [
                {
                    "type": "command",
                    "command": f"{python_cmd} ./hooks/scripts/hook_guard.py --adapter agy",
                    "timeout": 15,
                }
            ],
        }
    )
    group["PreToolUse"] = cleaned_pre
    merged[MANAGED_HOOK_NAME] = group
    return merged


def _is_managed_codex_handler(handler: Any) -> bool:
    if not isinstance(handler, dict):
        return False
    if handler.get("statusMessage") != MANAGED_HOOK_NAME:
        return False
    cmd = str(handler.get("command", ""))
    return "hook_guard.py" in cmd and ("--adapter codex" in cmd or "'--adapter','codex'" in cmd)


def _build_codex_hook_command(python_cmd: str, scope: str) -> str:
    if scope == "global":
        return f"{python_cmd} ~/.codex/hooks/scripts/hook_guard.py --adapter codex"
    # Resolve .codex/hooks/scripts/hook_guard.py upward from cwd so hooks work from subdirectories.
    loader = (
        "import pathlib,runpy,sys;"
        "rel=pathlib.Path('.codex/hooks/scripts/hook_guard.py');"
        "p=next((d/rel for d in [pathlib.Path.cwd(),*pathlib.Path.cwd().parents] if (d/rel).is_file()),None);"
        "sys.exit(0) if p is None else None;"
        "sys.argv=[str(p),'--adapter','codex'];"
        "runpy.run_path(str(p),run_name='__main__')"
    )
    return f'{python_cmd} -B -c "{loader}"'


def _merge_codex_hooks(existing: dict[str, Any], python_cmd: str, scope: str) -> dict[str, Any]:
    merged = dict(existing)
    hooks_obj = dict(merged.get("hooks")) if isinstance(merged.get("hooks"), dict) else {}
    raw_pre = list(hooks_obj.get("PreToolUse")) if isinstance(hooks_obj.get("PreToolUse"), list) else []

    pre_list: list[Any] = []
    for entry in raw_pre:
        if not isinstance(entry, dict) or not isinstance(entry.get("hooks"), list):
            pre_list.append(entry)
            continue
        remaining = [h for h in entry["hooks"] if not _is_managed_codex_handler(h)]
        if remaining:
            entry_copy = dict(entry)
            entry_copy["hooks"] = remaining
            pre_list.append(entry_copy)

    pre_list.append(
        {
            "matcher": "Bash|Write|Edit|apply_patch",
            "hooks": [
                {
                    "type": "command",
                    "command": _build_codex_hook_command(python_cmd, scope),
                    "statusMessage": MANAGED_HOOK_NAME,
                    "timeout": 15,
                }
            ],
        }
    )
    hooks_obj["PreToolUse"] = pre_list
    merged["hooks"] = hooks_obj
    return merged


def _atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_name(f".{path.name}.tmp.{os.getpid()}")
    try:
        tmp_path.write_text(text, encoding="utf-8", newline="\n")
        os.replace(tmp_path, path)
    finally:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)


def _install_host_hooks(
    target: str,
    dest_resolved: Path,
    scope: str,
    python_cmd: str,
    dry_run: bool,
) -> dict[str, Any]:
    if target not in HOOK_SUPPORTED_TARGETS:
        raise ValueError(
            f"--with-hooks is verified for {', '.join(HOOK_SUPPORTED_TARGETS)}; "
            f"target '{target}' supports skill installation and --with-git-hook."
        )

    hooks_rel = HOOK_CONFIG_SUBPATHS[scope][target]
    hooks_file = dest_resolved / hooks_rel
    scripts_dir = hooks_file.parent / "hooks" / "scripts"
    cli_src_dir = get_kit_root() / "cli"

    existing: dict[str, Any] = {}
    if hooks_file.is_file():
        loaded = json.loads(hooks_file.read_text(encoding="utf-8"))
        if not isinstance(loaded, dict):
            raise ValueError(f"Existing hooks file is not a JSON object: {hooks_file}")
        existing = loaded

    if target == "agy":
        merged = _merge_agy_hooks(existing, python_cmd)
    else:
        merged = _merge_codex_hooks(existing, python_cmd, scope)

    if not dry_run:
        scripts_dir.mkdir(parents=True, exist_ok=True)
        for script_name in GUARD_SCRIPTS:
            shutil.copy2(cli_src_dir / script_name, scripts_dir / script_name)
        _atomic_write_text(hooks_file, json.dumps(merged, ensure_ascii=False, indent=2) + "\n")

    return {
        "hooks_file": str(hooks_file),
        "scripts_dir": str(scripts_dir),
        "merged_existing": bool(existing),
        "dry_run": dry_run,
    }


def _install_git_hook(dest_resolved: Path, python_cmd: str, dry_run: bool) -> dict[str, Any]:
    git_dir = dest_resolved / ".git"
    if not git_dir.is_dir():
        raise FileNotFoundError(f"Git directory not found at {git_dir} (required for --with-git-hook)")

    hooks_dir = git_dir / "hooks"
    pre_commit_path = hooks_dir / "pre-commit"
    scripts_dir = hooks_dir / "agent-governance-scripts"
    cli_src_dir = get_kit_root() / "cli"

    if pre_commit_path.is_file():
        existing_text = pre_commit_path.read_text(encoding="utf-8", errors="replace")
        if GIT_HOOK_MARKER not in existing_text:
            raise FileExistsError(
                f"Existing unmanaged pre-commit hook found at {pre_commit_path}; refusing to overwrite."
            )

    hook_body = (
        "#!/usr/bin/env sh\n"
        f"{GIT_HOOK_MARKER}\n"
        f'{python_cmd} ".git/hooks/agent-governance-scripts/hook_guard.py" --adapter git-pre-commit --root "."\n'
    )

    if not dry_run:
        scripts_dir.mkdir(parents=True, exist_ok=True)
        for script_name in ("hygiene_gate.py", "hook_guard.py"):
            shutil.copy2(cli_src_dir / script_name, scripts_dir / script_name)
        pre_commit_path.write_text(hook_body, encoding="utf-8", newline="\n")
        if os.name != "nt":
            mode = pre_commit_path.stat().st_mode
            pre_commit_path.chmod(mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)

    return {
        "pre_commit_path": str(pre_commit_path),
        "scripts_dir": str(scripts_dir),
        "dry_run": dry_run,
    }


def _install_agents_template(dest_resolved: Path, dry_run: bool) -> dict[str, Any]:
    src = get_kit_root() / "templates" / "AGENTS.minimal.md"
    dst = dest_resolved / "AGENTS.md"
    if not src.is_file():
        raise FileNotFoundError(f"Missing AGENTS template: {src}")
    if dst.exists():
        return {"agents_md": str(dst), "status": "skipped_exists", "dry_run": dry_run}
    if not dry_run:
        dest_resolved.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
    return {"agents_md": str(dst), "status": "installed" if not dry_run else "planned", "dry_run": dry_run}


def install_skills(
    target: str,
    dest_root: Path,
    dry_run: bool = False,
    scope: str = "workspace",
    source_skills_dir: Path | None = None,
    selected_skills: tuple[str, ...] | None = None,
    with_hooks: bool = False,
    with_git_hook: bool = False,
    with_agents_template: bool = False,
    python_cmd: str = "python",
) -> dict[str, Any]:
    """Install selected governance skills and optional hooks/templates."""
    if scope not in SCOPE_SKILL_SUBDIRS:
        raise ValueError(f"Unsupported scope: {scope}")
    scope_map = SCOPE_SKILL_SUBDIRS[scope]
    if target not in scope_map:
        raise ValueError(f"Unsupported target: {target}")

    skills_to_install = selected_skills or KIT_SKILLS
    src_root = (source_skills_dir or get_source_skills_dir()).resolve()
    dest_resolved = dest_root.resolve()
    rel_subdir = scope_map[target]
    dest_skills_dir = dest_resolved / rel_subdir

    operations: list[dict[str, str]] = []
    for skill_name in skills_to_install:
        src_skill_dir = src_root / skill_name
        skill_md = src_skill_dir / "SKILL.md"
        if not skill_md.is_file():
            raise FileNotFoundError(f"Missing skill definition: {skill_md}")
        dst_skill_dir = dest_skills_dir / skill_name
        operations.append(
            {
                "skill": skill_name,
                "source": str(src_skill_dir),
                "destination": str(dst_skill_dir),
            }
        )

    if not dry_run:
        dest_skills_dir.mkdir(parents=True, exist_ok=True)
        for op in operations:
            shutil.copytree(op["source"], op["destination"], dirs_exist_ok=True)

    result: dict[str, Any] = {
        "target": target,
        "scope": scope,
        "skills_subdir": rel_subdir.as_posix(),
        "dest_skills_dir": str(dest_skills_dir),
        "dry_run": dry_run,
        "skills": operations,
    }

    if with_hooks:
        result["hooks"] = _install_host_hooks(target, dest_resolved, scope, python_cmd, dry_run)
    if with_git_hook:
        result["git_hook"] = _install_git_hook(dest_resolved, python_cmd, dry_run)
    if with_agents_template:
        result["agents_template"] = _install_agents_template(dest_resolved, dry_run)

    return result


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Install portable governance skills, lifecycle hooks, and minimal AGENTS.md."
    )
    parser.add_argument(
        "--list-skills",
        action="store_true",
        help="List all bundled portable skills and exit.",
    )
    parser.add_argument(
        "--target",
        choices=TARGET_CHOICES,
        help="Target agent platform (agy, cursor, codex, claude).",
    )
    parser.add_argument(
        "--scope",
        default="workspace",
        choices=tuple(SCOPE_SKILL_SUBDIRS.keys()),
        help="Install into a project workspace or user global config directory (default: workspace).",
    )
    parser.add_argument(
        "--dest",
        type=Path,
        help="Destination root directory (required for workspace scope; defaults to user home for global scope).",
    )
    parser.add_argument(
        "--skills",
        default="all",
        help="Comma-separated skill names to install, or 'all' (default: all).",
    )
    parser.add_argument(
        "--with-hooks",
        action="store_true",
        help="Generate and safely merge host lifecycle hooks.json (verified for agy and codex).",
    )
    parser.add_argument(
        "--with-git-hook",
        action="store_true",
        help="Install a managed .git/hooks/pre-commit wrapper invoking hygiene_gate.py.",
    )
    parser.add_argument(
        "--with-agents-template",
        action="store_true",
        help="Copy templates/AGENTS.minimal.md to <dest>/AGENTS.md if none exists.",
    )
    parser.add_argument(
        "--python-cmd",
        default="python",
        help="Python command string written into generated hook configs (default: python).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print planned install paths without writing files.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.list_skills:
        print(json.dumps({"skills": list(KIT_SKILLS)}, ensure_ascii=False, indent=2))
        return 0

    if not args.target:
        parser.error("--target is required unless --list-skills is specified")

    dest_root = args.dest
    if dest_root is None:
        if args.scope == "global":
            dest_root = Path.home()
        else:
            parser.error("--dest is required when --scope is workspace")

    try:
        selected = parse_selected_skills(args.skills)
        result = install_skills(
            target=args.target,
            dest_root=dest_root,
            dry_run=args.dry_run,
            scope=args.scope,
            selected_skills=selected,
            with_hooks=args.with_hooks,
            with_git_hook=args.with_git_hook,
            with_agents_template=args.with_agents_template,
            python_cmd=args.python_cmd,
        )
    except (FileNotFoundError, FileExistsError, ValueError, OSError, json.JSONDecodeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False, indent=2), file=sys.stderr)
        return 1

    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
