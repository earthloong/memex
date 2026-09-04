"""Memex 常量与默认值（设计固化，实现阶段的唯一事实源）。"""
from pathlib import Path

# 记忆类型（7 类）
TYPES = ("decision", "pattern", "incident", "convention", "task", "note", "runbook")

TYPE_DIR = {
    "decision": "decisions",
    "pattern": "patterns",
    "incident": "incidents",
    "convention": "conventions",
    "task": "tasks",
    "note": "notes",
    "runbook": "runbooks",
}

TYPE_LABEL = {
    "decision": "架构决策",
    "pattern": "设计模式/最佳实践",
    "incident": "Bug/踩坑",
    "convention": "约定",
    "task": "任务进展",
    "note": "零散事实",
    "runbook": "操作手册",
}

# 各类型允许的 status
STATUS_BY_TYPE = {
    "decision": ("active", "superseded", "obsolete"),
    "pattern": ("active", "superseded", "obsolete"),
    "convention": ("active", "superseded", "obsolete"),
    "note": ("active", "obsolete"),
    "runbook": ("active", "superseded", "obsolete"),
    "incident": ("open", "resolved", "obsolete"),
    "task": ("todo", "doing", "blocked", "done"),
}

# 存储位置
GLOBAL_DIR = Path.home() / ".memex"
PROJECT_DIR_NAME = ".memex"
DB_FILENAME = ".memex.db"
INDEX_FILENAME = "_index.md"
ARCHIVE_DIR_NAME = "_archive"

# schema 版本（frontmatter 演进迁移用）
SCHEMA_VERSION = 1

# 向量默认（本地 fastembed；可被 MEMEX_EMBED_MODEL / embedding API 覆盖）
DEFAULT_EMBED_MODEL = "BAAI/bge-small-zh-v1.5"

# 检索默认
SEARCH_TOP_K = 10
RECENT_DEFAULT = 10
