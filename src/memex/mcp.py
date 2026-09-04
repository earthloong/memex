"""MCP stdio server（可选，需 memex[mcp]）。暴露结构化记忆工具。"""
from __future__ import annotations

import sys
from pathlib import Path


def serve() -> int:
    try:
        from mcp.server.fastmcp import FastMCP
    except ImportError:
        print("需安装 memex[mcp]（pip install mcp）", file=sys.stderr)
        return 1

    from . import db, store
    from .constants import TYPES

    mcp = FastMCP("memex")

    def _root(scope):
        return store.resolve_root(Path.cwd(), scope)[0]

    @mcp.tool()
    def memex_status(scope: str | None = None) -> str:
        root = _root(scope)
        return f"记忆库={root}\n条目={len(store.list_entries(root))}"

    @mcp.tool()
    def memex_record(type: str, title: str, content: str = "",
                     tags: str | None = None, status: str | None = None,
                     scope: str | None = None) -> str:
        try:
            t = [x.strip() for x in tags.split(",")] if tags else None
            dest = store.record(_root(scope), type=type, title=title,
                                content=content, tags=t, status=status)
            return f"已记录 [{type}] {title} -> {dest.name}"
        except Exception as e:
            return f"错误: {e}"

    @mcp.tool()
    def memex_search(query: str, type: str | None = None, top: int = 5,
                     scope: str | None = None) -> str:
        res = db.search(_root(scope), query.split(), type, top)
        if not res:
            return "无匹配条目"
        lines = []
        for f, meta, s, _ in res:
            lines.append(f"[{meta.get('type')}] {meta.get('title')}: {s}")
        return "\n".join(lines)

    @mcp.tool()
    def memex_recent(n: int = 10, scope: str | None = None) -> str:
        res = store.recent(_root(scope), n)
        return "\n".join(f"[{m.get('type')}] {m.get('title')}" for _, m, _ in res)

    @mcp.tool()
    def memex_tasks(status: str | None = None, scope: str | None = None) -> str:
        res = store.list_tasks(_root(scope), status)
        if not res:
            return "无任务条目"
        return "\n".join(f"[{m.get('status')}] {m.get('title')}" for _, m, _ in res)

    mcp.run()
    return 0
