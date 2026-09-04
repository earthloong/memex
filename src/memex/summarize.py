"""基于 git diff 生成记忆素材（供 AI 沉淀结论）。"""
from __future__ import annotations

import subprocess
from pathlib import Path


def git_summary(project_root: Path) -> str:
    """返回 git 变更摘要（diff --stat + 最近 commit），供 `memex record` 参考。"""
    if not (project_root / ".git").exists():
        return "（非 git 仓库，无 git 摘要）"
    stat = subprocess.run(
        ["git", "-C", str(project_root), "diff", "--stat", "HEAD"],
        capture_output=True, text=True,
    ).stdout.strip()
    log = subprocess.run(
        ["git", "-C", str(project_root), "log", "--oneline", "-5"],
        capture_output=True, text=True,
    ).stdout.strip()
    parts = []
    if stat:
        parts.append("## 变更统计\n" + stat)
    if log:
        parts.append("## 最近提交\n" + log)
    return "\n\n".join(parts) if parts else "（无 git 变更）"
