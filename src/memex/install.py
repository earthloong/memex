"""跨平台安装器：技能(SKILL.md) + 常驻规则(CLAUDE.md/AGENTS.md 等)。"""
from __future__ import annotations

import importlib.resources
import shutil
from pathlib import Path

from . import store


def _resource(rel: str) -> Path:
    """定位包内资源：打包后走 importlib.resources，源码运行回退仓库根。"""
    try:
        p = importlib.resources.files("memex").joinpath(rel)
        if p.exists():
            return Path(p)
    except Exception:
        pass
    return Path(__file__).resolve().parents[2] / rel


SKILL_SRC = _resource("skills/SKILL.md")

# platform -> (技能目标目录 | None, 规则源文件名, 规则目标文件名)
PLATFORMS: dict[str, tuple] = {
    "claude":   (Path.home() / ".claude" / "skills" / "memex", "CLAUDE.md", "CLAUDE.md"),
    "codex":    (Path.home() / ".codex" / "skills" / "memex", "AGENTS.md", "AGENTS.md"),
    "trae":     (Path.home() / ".trae" / "skills" / "memex", "AGENTS.md", "AGENTS.md"),
    "trae-cn":  (Path.home() / ".trae-cn" / "skills" / "memex", "AGENTS.md", "AGENTS.md"),
    "opencode": (Path.home() / ".config" / "opencode" / "skills" / "memex", "AGENTS.md", "AGENTS.md"),
    "cursor":   (Path.home() / ".cursor" / "skills" / "memex", ".cursorrules", ".cursor/rules/memex.mdc"),
    "aider":    (None, "CONVENTIONS.md", "CONVENTIONS.md"),
}


def _install_skill(platform: str) -> Path | None:
    skill_dir = PLATFORMS[platform][0]
    if skill_dir is None:
        return None
    skill_dir.mkdir(parents=True, exist_ok=True)
    dst = skill_dir / "SKILL.md"
    shutil.copyfile(SKILL_SRC, dst)
    return dst


def _install_rule(platform: str, project_root: Path) -> tuple[Path | None, str]:
    _, rule_src_name, rule_dst_name = PLATFORMS[platform]
    src = _resource(f"platforms/{platform}/{rule_src_name}")
    if not src.exists():
        return None, "missing"
    dst = project_root / rule_dst_name
    dst.parent.mkdir(parents=True, exist_ok=True)
    content = src.read_text(encoding="utf-8")
    if dst.exists():
        existing = dst.read_text(encoding="utf-8")
        if "# Memex 记忆工作流" in existing:
            return dst, "already"
        with dst.open("a", encoding="utf-8") as f:
            f.write("\n\n" + content)
        return dst, "merged"
    dst.write_text(content, encoding="utf-8")
    return dst, "created"


def install(platforms, project_root: Path | None = None) -> list[str]:
    if project_root is None:
        project_root = store.find_git_root(Path.cwd()) or Path.cwd()
    targets: list[str] = []
    for p in platforms:
        if p == "all":
            targets += list(PLATFORMS)
        else:
            targets.append(p)
    lines: list[str] = []
    for p in targets:
        if p not in PLATFORMS:
            lines.append(f"[{p}] 未知平台，可选: {', '.join(PLATFORMS)}")
            continue
        sdst = _install_skill(p)
        rdst, rstate = _install_rule(p, project_root)
        if sdst:
            lines.append(f"[{p}] 技能已装: {sdst}")
        if rstate == "created":
            lines.append(f"[{p}] 规则已装: {rdst}")
        elif rstate == "merged":
            lines.append(f"[{p}] 规则已追加 memex 段: {rdst}")
        elif rstate == "already":
            lines.append(f"[{p}] 规则已含 memex 段(跳过): {rdst}")
    return lines
