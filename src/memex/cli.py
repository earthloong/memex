"""memex 命令分发入口。"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import __version__
from . import config
from . import db
from . import graph
from . import install
from . import mcp
from . import store
from . import summarize
from .constants import DB_FILENAME, RECENT_DEFAULT, SEARCH_TOP_K, TYPES


def _resolve(args):
    root, scope = store.resolve_root(Path.cwd(), getattr(args, "scope", None))
    return root, scope


def cmd_init(args):
    root, scope = _resolve(args)
    store.ensure_skeleton(root)
    n = store.rebuild_index(root)
    print(f"记忆库已初始化: {root} (scope={scope}, {n} 条)")


def cmd_record(args):
    root, scope = _resolve(args)
    tags = [t.strip() for t in args.tags.split(",")] if args.tags else None
    files = [f.strip() for f in args.files.split(",")] if args.files else None
    try:
        dest = store.record(root, type=args.type, title=args.title,
                            content=args.content or "", tags=tags, files=files,
                            status=args.status, summary=args.summary,
                            supersedes=args.supersedes, anchor=args.anchor,
                            update=args.update)
        print(f"已记录 [{args.type}] {args.title} -> {dest.relative_to(root)}")
    except (ValueError, FileExistsError) as e:
        print(f"错误: {e}", file=sys.stderr)
        sys.exit(1)


def cmd_search(args):
    root, scope = _resolve(args)
    results = db.search(root, args.keywords, args.type, args.top, semantic=args.semantic)
    if not results:
        print("无匹配条目")
        return
    for f, meta, s, _ in results:
        print(f"[{meta.get('type')}] {meta.get('title')}  ({f.relative_to(root)})")
        print(f"    {s}")


def cmd_recent(args):
    root, scope = _resolve(args)
    for f, meta, body in store.recent(root, args.n):
        print(f"[{meta.get('type')}] {meta.get('date')} {meta.get('title')}  ({f.relative_to(root)})")
        print(f"    {store.summarize(meta, body)}")


def cmd_tasks(args):
    root, scope = _resolve(args)
    items = store.list_tasks(root, args.status)
    if not items:
        print("无任务条目")
        return
    for f, meta, body in items:
        print(f"[{meta.get('status')}] {meta.get('title')}  ({f.relative_to(root)})")
        print(f"    {store.summarize(meta, body)}")


def cmd_index(args):
    root, scope = _resolve(args)
    n = store.rebuild_index(root)
    print(f"索引已重建: {root / store.INDEX_FILENAME}（{n} 条）")


def cmd_archive(args):
    root, scope = _resolve(args)
    n = store.archive(root)
    print(f"归档 {n} 条")


def cmd_status(args):
    root, scope = _resolve(args)
    idx = root / store.INDEX_FILENAME
    db_path = root / DB_FILENAME
    print(f"scope: {scope}")
    print(f"记忆库: {root}")
    print(f"索引: {'存在' if idx.exists() else '不存在'}")
    print(f"条目: {len(store.list_entries(root))}")
    print(f"DB 缓存: {'存在' if db_path.exists() else '不存在'}（{db_path}）")


def cmd_sync(args):
    root, scope = _resolve(args)
    n = db.sync(root)
    print(f"已同步 {n} 条到 SQLite 索引: {root / DB_FILENAME}")
    if args.vectors:
        try:
            v = db.sync_vectors(root)
            print(f"已同步 {v} 条向量")
        except Exception as e:
            print(f"向量同步失败（可忽略，需 memex[full]）: {e}", file=sys.stderr)


def cmd_graph(args):
    root, scope = _resolve(args)
    try:
        if args.action == "build":
            graph.build(root)
        elif args.action == "query":
            graph.query(root, " ".join(args.args))
        elif args.action == "path":
            if len(args.args) < 2:
                print("用法: memex graph path A B", file=sys.stderr)
                return
            graph.path(root, args.args[0], args.args[1])
        elif args.action == "explain":
            graph.explain(root, " ".join(args.args))
        elif args.action == "god-nodes":
            graph.god_nodes(root)
    except RuntimeError as e:
        print(f"错误: {e}", file=sys.stderr)
        sys.exit(1)


def cmd_install(args):
    platforms = args.platform.split(",") if args.platform else ["all"]
    for line in install.install(platforms):
        print(line)


def cmd_summarize(args):
    proj = store.find_git_root(Path.cwd()) or Path.cwd()
    print(summarize.git_summary(proj))


def cmd_mcp(args):
    sys.exit(mcp.serve())


def cmd_prune(args):
    root, scope = _resolve(args)
    candidates, moved = store.prune(root, args.older_than, args.apply)
    if not candidates:
        print("无可清理候选")
        return
    for f, meta, reason, score in candidates:
        print(f"[{score:.0f}] [{meta.get('type')}] {meta.get('title')} — {reason}")
    suffix = f"，已归档 {moved} 条" if args.apply else "（加 --apply 执行归档）"
    print(f"共 {len(candidates)} 条候选{suffix}")


def cmd_touch(args):
    root, scope = _resolve(args)
    if store.touch(root, args.title):
        print(f"已标记访问: {args.title}")
    else:
        print(f"未找到记忆: {args.title}", file=sys.stderr)
        sys.exit(1)


def cmd_consolidate(args):
    root, scope = _resolve(args)
    dups = store.consolidate(root)
    if not dups:
        print("无疑似重复条目")
        return
    for key, items in dups.items():
        print(f"疑似重复 [{len(items)} 条] 标题: {items[0][1].get('title')}")
        for f, meta, body in items:
            print(f"    {f.relative_to(root)}")


def cmd_config(args):
    if len(args.args) == 0:
        cfg = config.load()
        print(f"配置: {config.CONFIG_PATH}")
        for k, v in cfg.items():
            print(f"  {k} = {v}")
    elif len(args.args) == 2:
        try:
            config.set_value(args.args[0], args.args[1])
            print(f"已设置 {args.args[0]} = {args.args[1]}")
        except ValueError as e:
            print(f"错误: {e}", file=sys.stderr)
    else:
        print("用法: memex config [key value]（无参数显示，两参数设置）", file=sys.stderr)


def cmd_anchor(args):
    root, scope = _resolve(args)
    try:
        graph.anchor_code(root, args.title, args.graph)
    except RuntimeError as e:
        print(f"错误: {e}", file=sys.stderr)
        sys.exit(1)


def build_parser():
    p = argparse.ArgumentParser(prog="memex", description="Associative memory for AI agents")
    p.add_argument("-V", "--version", action="version", version=f"memex {__version__}")
    sub = p.add_subparsers(dest="cmd")

    s = sub.add_parser("init", help="初始化记忆库")
    s.add_argument("--scope", choices=["global", "project"])
    s.set_defaults(func=cmd_init)

    s = sub.add_parser("record", help="记录一条记忆")
    s.add_argument("type", choices=TYPES)
    s.add_argument("title")
    s.add_argument("-c", "--content")
    s.add_argument("--tags")
    s.add_argument("--files")
    s.add_argument("--status")
    s.add_argument("--summary")
    s.add_argument("--supersedes")
    s.add_argument("--anchor", help="关联的代码符号(函数名/文件:符号)")
    s.add_argument("--update", action="store_true")
    s.add_argument("--scope", choices=["global", "project"])
    s.set_defaults(func=cmd_record)

    s = sub.add_parser("search", help="检索记忆")
    s.add_argument("keywords", nargs="+")
    s.add_argument("--type", choices=TYPES)
    s.add_argument("--top", type=int, default=SEARCH_TOP_K)
    s.add_argument("--semantic", action="store_true")
    s.add_argument("--scope", choices=["global", "project"])
    s.set_defaults(func=cmd_search)

    s = sub.add_parser("recent", help="最近记忆")
    s.add_argument("n", nargs="?", type=int, default=RECENT_DEFAULT)
    s.add_argument("--scope", choices=["global", "project"])
    s.set_defaults(func=cmd_recent)

    s = sub.add_parser("tasks", help="任务进展")
    s.add_argument("--status")
    s.add_argument("--scope", choices=["global", "project"])
    s.set_defaults(func=cmd_tasks)

    s = sub.add_parser("index", help="重建索引")
    s.add_argument("--scope", choices=["global", "project"])
    s.set_defaults(func=cmd_index)

    s = sub.add_parser("archive", help="归档 obsolete/superseded 条目")
    s.add_argument("--scope", choices=["global", "project"])
    s.set_defaults(func=cmd_archive)

    s = sub.add_parser("status", help="查看状态")
    s.add_argument("--scope", choices=["global", "project"])
    s.set_defaults(func=cmd_status)

    s = sub.add_parser("sync", help="md → SQLite 同步")
    s.add_argument("--vectors", action="store_true", help="同时计算并持久化向量(需 memex[full])")
    s.add_argument("--scope", choices=["global", "project"])
    s.set_defaults(func=cmd_sync)

    s = sub.add_parser("graph", help="graphify 记忆图谱")
    s.add_argument("action", choices=["build", "query", "path", "explain", "god-nodes"])
    s.add_argument("args", nargs="*")
    s.add_argument("--scope", choices=["global", "project"])
    s.set_defaults(func=cmd_graph)

    s = sub.add_parser("install", help="跨平台安装技能与规则")
    s.add_argument("--platform", help="逗号分隔: claude,codex,trae,trae-cn,cursor,opencode,aider,all")
    s.set_defaults(func=cmd_install)

    s = sub.add_parser("summarize", help="git 变更摘要")
    s.add_argument("--scope", choices=["global", "project"])
    s.set_defaults(func=cmd_summarize)

    s = sub.add_parser("mcp", help="MCP stdio server")
    s.set_defaults(func=cmd_mcp)

    s = sub.add_parser("prune", help="清理/归档低价值条目")
    s.add_argument("--older-than", type=int, help="归档超过 N 天的 note")
    s.add_argument("--apply", action="store_true", help="实际归档（默认仅列出）")
    s.add_argument("--scope", choices=["global", "project"])
    s.set_defaults(func=cmd_prune)

    s = sub.add_parser("touch", help="标记访问记忆(递增 access_count)")
    s.add_argument("title", help="记忆标题(子串)")
    s.add_argument("--scope", choices=["global", "project"])
    s.set_defaults(func=cmd_touch)

    s = sub.add_parser("consolidate", help="检测疑似重复条目")
    s.add_argument("--scope", choices=["global", "project"])
    s.set_defaults(func=cmd_consolidate)

    s = sub.add_parser("config", help="查看/设置配置")
    s.add_argument("args", nargs="*")
    s.set_defaults(func=cmd_config)

    s = sub.add_parser("anchor", help="展示记忆关联的代码锚点(调 graphify)")
    s.add_argument("title", help="记忆标题")
    s.add_argument("--graph", help="graphify 代码图谱 json 路径")
    s.add_argument("--scope", choices=["global", "project"])
    s.set_defaults(func=cmd_anchor)

    return p


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    if not hasattr(args, "func"):
        parser.print_help()
        return 0
    args.func(args)
    return 0
