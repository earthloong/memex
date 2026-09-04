"""Markdown 事实源层：记忆库读写、索引、去重、归档、supersede、敏感过滤。

Markdown 是唯一事实源；SQLite 是派生缓存（见 db.py），可随时从 md 重建。
"""
from __future__ import annotations

import contextlib
import functools
import os
import re
import sys
from datetime import date
from pathlib import Path
from typing import Optional

from .constants import (
    ARCHIVE_DIR_NAME,
    GLOBAL_DIR,
    INDEX_FILENAME,
    PROJECT_DIR_NAME,
    SCHEMA_VERSION,
    STATUS_BY_TYPE,
    TYPE_DIR,
    TYPE_LABEL,
    TYPES,
)

LOCK_FILENAME = ".lock"


@contextlib.contextmanager
def memory_lock(root: Path, timeout: float = 10.0):
    """记忆库独占写锁（flock）。超时/无 flock 环境降级为无锁。"""
    root.mkdir(parents=True, exist_ok=True)
    fd = os.open(root / LOCK_FILENAME, os.O_CREAT | os.O_RDWR)
    try:
        import fcntl
    except ImportError:
        fcntl = None
    if fcntl is not None:
        import time
        deadline = time.monotonic() + timeout
        while True:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                if time.monotonic() >= deadline:
                    print(f"警告: 获取写锁超时({timeout}s)，降级无锁写入", file=sys.stderr)
                    break
                time.sleep(0.05)
    try:
        yield
    finally:
        if fcntl is not None:
            try:
                fcntl.flock(fd, fcntl.LOCK_UN)
            except OSError:
                pass
        os.close(fd)


def locked(func):
    """写操作加锁装饰器（第一个位置参数须为记忆库 root）。"""
    @functools.wraps(func)
    def wrapper(root: Path, *args, **kwargs):
        with memory_lock(root):
            return func(root, *args, **kwargs)
    return wrapper


# 轻量敏感模式（record 时命中则警告，不阻断）
_SENSITIVE = [
    re.compile(r"(?i)\b(api[_-]?key|secret|token|password|passwd|authorization)\b\s*[:=]\s*\S+"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"\bsk-[A-Za-z0-9]{16,}"),
]


def find_git_root(cwd: Path) -> Optional[Path]:
    p = cwd.resolve()
    for parent in (p, *p.parents):
        if (parent / ".git").exists():
            return parent
    return None


def resolve_root(cwd: Path, scope: Optional[str] = None) -> tuple[Path, str]:
    """返回 (记忆库根目录, scope)。scope=None 时：git 仓库内→project，否则→global。"""
    if scope == "global":
        return GLOBAL_DIR, "global"
    if scope == "project":
        return (find_git_root(cwd) or cwd) / PROJECT_DIR_NAME, "project"
    gitroot = find_git_root(cwd)
    if gitroot:
        return gitroot / PROJECT_DIR_NAME, "project"
    return GLOBAL_DIR, "global"


def slugify(title: str) -> str:
    s = title.strip()
    s = re.sub(r"\s+", "-", s)
    s = re.sub(r"[\\/:*?\"<>|#%&{}.]", "", s)
    return s.strip("-") or "untitled"


def ensure_skeleton(root: Path) -> None:
    root.mkdir(parents=True, exist_ok=True)
    (root / ARCHIVE_DIR_NAME).mkdir(exist_ok=True)
    for d in TYPE_DIR.values():
        (root / d).mkdir(exist_ok=True)
    idx = root / INDEX_FILENAME
    if not idx.exists():
        idx.write_text(
            "# 记忆索引\n\n<!-- 由 memex index 自动生成，勿手改；重建: memex index -->\n",
            encoding="utf-8",
        )


def parse_frontmatter(text: str):
    """返回 (meta: dict, body: str)。tags/related_files 解析为 list。"""
    meta: dict = {}
    body = text
    if text.startswith("---"):
        parts = text.split("---", 2)
        if len(parts) >= 3:
            head, body = parts[1], parts[2]
            for line in head.splitlines():
                line = line.strip()
                if not line or ":" not in line:
                    continue
                k, v = line.split(":", 1)
                k, v = k.strip(), v.strip()
                if k in ("tags", "related_files", "files"):
                    v = [x.strip() for x in re.sub(r"[\[\]]", "", v).split(",") if x.strip()]
                meta[k] = v
    return meta, body.lstrip("\n")


def render_entry(meta: dict, body: str) -> str:
    order = ["type", "title", "date", "summary", "tags", "related_files",
             "status", "schema_version", "supersedes", "source", "code_anchor",
             "access_count", "last_access"]
    lines = ["---"]
    for k in order:
        if k not in meta:
            continue
        v = meta[k]
        if k in ("tags", "related_files"):
            v = "[" + ", ".join(v) + "]"
        lines.append(f"{k}: {v}")
    lines.append("---")
    fm = "\n".join(lines)
    body = body.strip("\n")
    return fm + "\n\n" + body + "\n" if body else fm + "\n"


def summarize(meta: dict, body: str) -> str:
    if meta.get("summary"):
        return str(meta["summary"])
    for line in body.splitlines():
        line = line.strip()
        if line and not line.startswith("#") and not line.startswith(">"):
            return line[:80]
    return "(无摘要)"


def list_entries(root: Path):
    """遍历所有条目文件，返回 [(path, meta, body)]。"""
    out = []
    for d in TYPE_DIR.values():
        dd = root / d
        if not dd.is_dir():
            continue
        for f in sorted(dd.glob("*.md")):
            meta, body = parse_frontmatter(f.read_text(encoding="utf-8"))
            out.append((f, meta, body))
    return out


def find_by_title(root: Path, title: str, typ: Optional[str] = None):
    for f, meta, body in list_entries(root):
        if meta.get("title") == title and (typ is None or meta.get("type") == typ):
            return f, meta, body
    return None


def fmt_index_line(rel: str, meta: dict, body: str) -> str:
    d = meta.get("date", "????-??-??")
    title = meta.get("title", rel)
    s = summarize(meta, body)
    tags = meta.get("tags", [])
    tag = f" `{','.join(tags)}`" if tags else ""
    return f"- `{d}` **{title}** — {s}{tag} ({rel})"


def rebuild_index(root: Path) -> int:
    entries = list_entries(root)
    entries.sort(key=lambda e: (e[1].get("date", ""), e[1].get("title", "")), reverse=True)
    by_type: dict = {t: [] for t in TYPES}
    for f, meta, body in entries:
        by_type.setdefault(meta.get("type", "note"), []).append((f, meta, body))
    lines = ["# 记忆索引", "", "<!-- 由 memex index 自动生成，勿手改；重建: memex index -->", ""]
    for t in TYPES:
        if not by_type.get(t):
            continue
        lines.append(f"## {t} — {TYPE_LABEL.get(t, t)}")
        lines.append("")
        for f, meta, body in by_type[t]:
            rel = f.relative_to(root).as_posix()
            lines.append(fmt_index_line(rel, meta, body))
        lines.append("")
    (root / INDEX_FILENAME).write_text("\n".join(lines), encoding="utf-8")
    return len(entries)


def detect_sensitive(text: str) -> list[str]:
    return [p.pattern[:40] for p in _SENSITIVE if p.search(text)]


@locked
def record(root: Path, *, type: str, title: str, content: str = "",
           tags=None, files=None, status=None, summary=None,
           supersedes=None, source=None, anchor=None, update: bool = False) -> Path:
    """写入一条记忆。同标题（同类型）已存在：update=True 覆盖，否则抛 FileExistsError。"""
    ensure_skeleton(root)
    if type not in TYPES:
        raise ValueError(f"未知类型: {type}")
    title = re.sub(r"\s+", " ", title).strip()
    if not title:
        raise ValueError("标题不能为空")
    for hit in detect_sensitive(title + "\n" + content):
        print(f"警告: 内容疑似含敏感信息（{hit}...），请确认后再提交", file=sys.stderr)

    existing = find_by_title(root, title, type)
    if existing and not update:
        raise FileExistsError(f"已存在同标题条目 [{type}] {title} -> {existing[0].relative_to(root)}（用 --update 覆盖）")

    status = status or STATUS_BY_TYPE.get(type, ("active",))[0]
    allowed = STATUS_BY_TYPE.get(type, ())
    if allowed and status not in allowed:
        print(f"警告: status={status} 不在 {type} 允许范围 {allowed}", file=sys.stderr)

    meta: dict = {
        "type": type,
        "title": title,
        "date": date.today().isoformat(),
        "status": status,
        "schema_version": SCHEMA_VERSION,
    }
    if summary:
        meta["summary"] = summary
    if tags:
        meta["tags"] = list(tags)
    if files:
        meta["related_files"] = list(files)
    if supersedes:
        meta["supersedes"] = supersedes
    if source:
        meta["source"] = source
    if anchor:
        meta["code_anchor"] = anchor

    if existing and update:
        dest = existing[0]
        old_meta = existing[1]
        merged = dict(old_meta)      # 保留旧字段（access_count/last_access/code_anchor 等）
        merged.update(meta)          # 新传入字段覆盖
        merged["date"] = old_meta.get("date", meta["date"])
        merged["type"] = type
        merged["title"] = title
        meta = merged
    else:
        dest = root / TYPE_DIR[type] / f"{date.today().isoformat()}-{slugify(title)}.md"
        i = 1
        while dest.exists():
            dest = root / TYPE_DIR[type] / f"{date.today().isoformat()}-{slugify(title)}-{i}.md"
            i += 1
    tmp = dest.with_name(dest.name + ".tmp")
    tmp.write_text(render_entry(meta, content.strip()), encoding="utf-8")
    tmp.replace(dest)

    if supersedes:
        old = find_by_title(root, supersedes)
        if old:
            of, ometa, obody = old
            otype = ometa.get("type", "note")
            if "superseded" in STATUS_BY_TYPE.get(otype, ()):
                if ometa.get("status") != "obsolete":
                    ometa["status"] = "superseded"
                    of.write_text(render_entry(ometa, obody), encoding="utf-8")
                print(f"已将旧条目标记 superseded: {supersedes}")
            else:
                print(f"提示: 类型 {otype} 不支持 superseded，仅在新条目中记录引用")
        else:
            print(f"提示: 未找到要 supersede 的条目: {supersedes}", file=sys.stderr)

    rebuild_index(root)
    return dest


def search(root: Path, keywords, type_filter=None, top_k=None):
    """内存全文检索（AND 匹配 + 命中次数相关度）。SQLite FTS5 见 db.py。"""
    kws = [k.lower() for k in keywords if k]
    results = []
    for f, meta, body in list_entries(root):
        if type_filter and meta.get("type") != type_filter:
            continue
        hay = (meta.get("title", "") + "\n" + body).lower()
        if kws and not all(k in hay for k in kws):
            continue
        score = sum(hay.count(k) for k in kws) if kws else 1
        results.append((f, meta, summarize(meta, body), score))
    results.sort(key=lambda x: (-x[3], x[1].get("date", ""), x[1].get("title", "")))
    if top_k:
        results = results[:top_k]
    return results


def recent(root: Path, n: int = 10):
    entries = list_entries(root)
    entries.sort(key=lambda e: (e[1].get("date", ""), e[1].get("title", "")), reverse=True)
    return entries[:n]


def list_tasks(root: Path, status=None):
    entries = [e for e in list_entries(root) if e[1].get("type") == "task"]
    if status:
        entries = [e for e in entries if e[1].get("status") == status]
    order = {"todo": 0, "doing": 1, "blocked": 2, "done": 3}
    entries.sort(key=lambda e: (order.get(e[1].get("status", ""), 9), e[1].get("date", "")))
    return entries


def _archive_unlocked(root: Path) -> int:
    """archive 内部实现（无锁，调用方须持锁）。"""
    moved = 0
    for f, meta, _ in list_entries(root):
        if meta.get("status") in ("obsolete", "superseded"):
            dst = root / ARCHIVE_DIR_NAME / f.name
            i = 1
            while dst.exists():
                dst = root / ARCHIVE_DIR_NAME / f"{f.stem}-{i}{f.suffix}"
                i += 1
            f.rename(dst)
            moved += 1
    rebuild_index(root)
    return moved


@locked
def archive(root: Path) -> int:
    """将 status∈{obsolete,superseded} 的条目移入 _archive。"""
    return _archive_unlocked(root)


@locked
def touch(root: Path, title: str) -> bool:
    """递增条目的 access_count 并更新 last_access（按标题子串匹配）。"""
    entry = next((e for e in list_entries(root)
                  if title.lower() in e[1].get("title", "").lower()), None)
    if not entry:
        return False
    f, meta, body = entry
    try:
        ac = int(meta.get("access_count", 0) or 0)
    except (ValueError, TypeError):
        ac = 0
    meta["access_count"] = ac + 1
    meta["last_access"] = date.today().isoformat()
    f.write_text(render_entry(meta, body), encoding="utf-8")
    return True


def decay_score(meta: dict, today, older_than_days: int | None = None) -> float:
    """衰减分数（越高越该清理）。结合 status(recency) + access_count(frequency)。"""
    status = meta.get("status", "active")
    if status == "obsolete":
        return 100.0
    if status == "superseded":
        return 90.0
    if meta.get("type") == "note" and older_than_days:
        d = meta.get("date", "")
        try:
            age = (today - date.fromisoformat(d)).days
        except (ValueError, TypeError):
            return 0.0
        if age > older_than_days:
            try:
                ac = int(meta.get("access_count", 0) or 0)
            except (ValueError, TypeError):
                ac = 0
            rec = min(50.0, age / max(older_than_days, 1) * 25.0)   # recency 越老越高
            freq = max(0.0, 50.0 - ac * 5.0)                        # frequency 访问越少越高
            return rec + freq
    return 0.0


@locked
def prune(root: Path, older_than_days: int | None = None, apply: bool = False):
    """清理/归档低价值条目。按衰减分数(recency+frequency)降序返回候选。

    apply=True 时：超期 note 先标记 obsolete，再统一归档。
    """
    candidates = []
    today = date.today()
    for f, meta, body in list_entries(root):
        score = decay_score(meta, today, older_than_days)
        if score <= 0:
            continue
        is_stale = meta.get("status") not in ("obsolete", "superseded")
        reason = ("已失效(obsolete/superseded)" if not is_stale
                  else f"note 超过 {older_than_days} 天未更新")
        candidates.append((f, meta, body, reason, score, is_stale))
    candidates.sort(key=lambda x: -x[4])
    moved = 0
    if apply and candidates:
        for f, meta, body, _reason, _score, is_stale in candidates:
            if is_stale and meta.get("status") not in ("obsolete", "superseded"):
                meta["status"] = "obsolete"
                f.write_text(render_entry(meta, body), encoding="utf-8")
        moved = _archive_unlocked(root)
    return [(f, meta, reason, score) for f, meta, _b, reason, score, _s in candidates], moved


def consolidate(root: Path) -> dict:
    """检测疑似重复条目（标题归一化后相同），返回 {归一化标题: [(path, meta, body), ...]}。"""
    groups: dict = {}
    for f, meta, body in list_entries(root):
        key = re.sub(r"\s+", "", meta.get("title", "")).strip().lower()
        if not key:
            continue
        groups.setdefault(key, []).append((f, meta, body))
    return {k: v for k, v in groups.items() if len(v) > 1}
