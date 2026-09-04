"""SQLite 派生索引层：FTS5 全文检索 + 增量同步。向量见 embed.py。

.md 是事实源，本层是派生缓存，可随时 `memex sync` 重建。
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path
from typing import Optional

from . import store
from .constants import DB_FILENAME, SEARCH_TOP_K


def _connect(root: Path) -> sqlite3.Connection:
    root.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(root / DB_FILENAME)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def _ensure_fts(conn: sqlite3.Connection) -> bool:
    """确保 entries_fts 表存在且 tokenizer 正确（trigram，若支持）。返回是否重建了表。"""
    existing = conn.execute("SELECT sql FROM sqlite_master WHERE name='entries_fts'").fetchone()
    if existing and "trigram" not in (existing["sql"] or ""):
        # 旧 tokenizer（如 unicode61）→ 重建，数据由 sync 重新填充
        conn.execute("DROP TABLE entries_fts")
        existing = None
    if existing is None:
        try:
            conn.execute("""CREATE VIRTUAL TABLE entries_fts USING fts5(
                title, summary, content, path UNINDEXED, tokenize='trigram')""")
        except sqlite3.OperationalError:
            conn.execute("""CREATE VIRTUAL TABLE entries_fts USING fts5(
                title, summary, content, path UNINDEXED)""")
        return True
    return False


def init_db(conn: sqlite3.Connection) -> bool:
    conn.execute("""
        CREATE TABLE IF NOT EXISTS entries (
            path TEXT PRIMARY KEY,
            type TEXT, title TEXT, date TEXT, summary TEXT,
            status TEXT, tags TEXT, content_hash TEXT, content TEXT
        )
    """)
    fts_rebuilt = _ensure_fts(conn)
    conn.commit()
    return fts_rebuilt


def sync(root: Path) -> int:
    """md → SQLite 增量同步（按 content_hash 跳过未变更），返回条目数。"""
    conn = _connect(root)
    fts_rebuilt = init_db(conn)
    entries = store.list_entries(root)
    cur_paths: set = set()
    for f, meta, body in entries:
        rel = f.relative_to(root).as_posix()
        summary = store.summarize(meta, body)
        meta_key = json.dumps({
            "type": meta.get("type"), "title": meta.get("title"),
            "date": meta.get("date"), "summary": summary,
            "status": meta.get("status"), "tags": meta.get("tags", []),
        }, sort_keys=True, ensure_ascii=False)
        chash = hashlib.sha256((meta_key + "\n" + body).encode("utf-8")).hexdigest()
        row = conn.execute("SELECT content_hash FROM entries WHERE path=?", (rel,)).fetchone()
        if row and row["content_hash"] == chash and not fts_rebuilt:
            cur_paths.add(rel)
            continue
        tags = json.dumps(meta.get("tags", []), ensure_ascii=False)
        conn.execute("""
            INSERT INTO entries(path, type, title, date, summary, status, tags, content_hash, content)
            VALUES(?,?,?,?,?,?,?,?,?)
            ON CONFLICT(path) DO UPDATE SET
                type=excluded.type, title=excluded.title, date=excluded.date,
                summary=excluded.summary, status=excluded.status, tags=excluded.tags,
                content_hash=excluded.content_hash, content=excluded.content
        """, (rel, meta.get("type"), meta.get("title", ""), meta.get("date", ""),
              summary, meta.get("status", ""), tags, chash, body))
        conn.execute("DELETE FROM entries_fts WHERE path=?", (rel,))
        conn.execute("INSERT INTO entries_fts(title, summary, content, path) VALUES(?,?,?,?)",
                     (meta.get("title", ""), summary, body, rel))
        cur_paths.add(rel)
    for p in [r["path"] for r in conn.execute("SELECT path FROM entries")]:
        if p not in cur_paths:
            conn.execute("DELETE FROM entries WHERE path=?", (p,))
            conn.execute("DELETE FROM entries_fts WHERE path=?", (p,))
    conn.commit()
    conn.close()
    return len(entries)


def _fts_search(root: Path, keywords, type_filter=None, top_k=None):
    conn = _connect(root)
    init_db(conn)
    query = " AND ".join(f'"{k}"' for k in keywords)
    sql = """
        SELECT e.path, e.type, e.title, e.date, e.summary, e.status
        FROM entries_fts f JOIN entries e ON f.path = e.path
        WHERE entries_fts MATCH ?
    """
    params: list = [query]
    if type_filter:
        sql += " AND e.type = ?"
        params.append(type_filter)
    sql += " ORDER BY bm25(entries_fts) LIMIT ?"
    params.append(top_k or SEARCH_TOP_K)
    rows = conn.execute(sql, params).fetchall()
    conn.close()
    results = []
    for r in rows:
        f = root / r["path"]
        meta = {"type": r["type"], "title": r["title"], "date": r["date"],
                "summary": r["summary"], "status": r["status"]}
        results.append((f, meta, r["summary"] or "", 0))
    return results


def search(root: Path, keywords, type_filter=None, top_k=None, semantic=False):
    """检索：FTS5 优先；短词/无结果/异常时回退 store 内存子串检索。"""
    if semantic:
        return _semantic(root, keywords, type_filter, top_k)
    kws = [k for k in keywords if k]
    if not kws:
        return []
    # trigram 需 >=3 字符；含短词则直接走 store（中文子串友好）
    if any(len(k) < 3 for k in kws):
        return store.search(root, kws, type_filter, top_k)
    try:
        rows = _fts_search(root, kws, type_filter, top_k)
        if rows:
            return rows
    except Exception:
        pass
    return store.search(root, kws, type_filter, top_k)


def _ensure_vec(conn: sqlite3.Connection, dim: int = 512) -> bool:
    """创建/校验 sqlite-vec 向量表（维度不符则重建）。返回是否可用。"""
    try:
        import sqlite_vec
        conn.enable_load_extension(True)
        sqlite_vec.load(conn)
        existing = conn.execute("SELECT sql FROM sqlite_master WHERE name='vec_entries'").fetchone()
        if existing and f"float[{dim}]" not in (existing["sql"] or ""):
            # 维度变更（如切换不同维度的 embedding 模型）→ 重建，数据由 sync_vectors 重填
            conn.execute("DROP TABLE vec_entries")
            existing = None
        if existing is None:
            conn.execute(f"CREATE VIRTUAL TABLE vec_entries USING vec0(embedding float[{dim}])")
        return True
    except Exception:
        return False


def sync_vectors(root: Path, dim: int | None = None) -> int:
    """计算并持久化向量到 sqlite-vec。返回向量条目数。依赖 fastembed + sqlite-vec。"""
    from . import embed
    import numpy as np
    conn = _connect(root)
    init_db(conn)
    entries = store.list_entries(root)
    if not entries:
        conn.close()
        return 0
    texts = [f"{m.get('title', '')} {store.summarize(m, b)}" for _, m, b in entries]
    vecs = embed.embed_texts(texts)
    dim = dim or int(vecs[0].shape[0])  # 动态维度（本地 bge=512 / API 各不同）
    if not _ensure_vec(conn, dim):
        conn.close()
        raise RuntimeError("sqlite-vec 不可用（需安装 memex[full]）")
    conn.execute("DELETE FROM vec_entries")
    n = 0
    for (f, meta, body), vec in zip(entries, vecs):
        rel = f.relative_to(root).as_posix()
        row = conn.execute("SELECT rowid FROM entries WHERE path=?", (rel,)).fetchone()
        if row:
            conn.execute("INSERT INTO vec_entries(rowid, embedding) VALUES (?, ?)",
                         (row["rowid"], np.asarray(vec, dtype=np.float32).tobytes()))
            n += 1
    conn.commit()
    conn.close()
    return n


def _semantic_search(root: Path, keywords, type_filter=None, top_k=None, dim: int | None = None):
    """查 sqlite-vec 持久化向量（需已 sync_vectors）。score 为 -L2 距离（越大越相似）。"""
    from . import embed
    import numpy as np
    conn = _connect(root)
    init_db(conn)
    qv = embed.embed_texts([" ".join(keywords)])[0]
    dim = dim or int(qv.shape[0])  # 动态维度
    if not _ensure_vec(conn, dim):
        conn.close()
        raise RuntimeError("sqlite-vec 不可用")
    cnt = conn.execute("SELECT COUNT(*) AS c FROM vec_entries").fetchone()["c"]
    if not cnt:
        conn.close()
        raise RuntimeError("向量索引为空，请先 memex sync --vectors")
    qb = np.asarray(qv, dtype=np.float32).tobytes()
    sql = """
        SELECT e.path, e.type, e.title, e.date, e.summary, e.status, v.distance
        FROM vec_entries v JOIN entries e ON v.rowid = e.rowid
        WHERE v.embedding MATCH ? ORDER BY v.distance LIMIT ?
    """
    rows = conn.execute(sql, (qb, top_k or SEARCH_TOP_K)).fetchall()
    conn.close()
    results = []
    for r in rows:
        f = root / r["path"]
        meta = {"type": r["type"], "title": r["title"], "date": r["date"],
                "summary": r["summary"], "status": r["status"]}
        results.append((f, meta, r["summary"] or "", -r["distance"]))
    return results


def _semantic(root: Path, keywords, type_filter=None, top_k=None):
    """语义检索：优先 sqlite-vec 持久化向量，失败回退内存 embed（其内部再回退全文）。"""
    try:
        return _semantic_search(root, keywords, type_filter, top_k)
    except Exception:
        from . import embed
        return embed.search(root, keywords, type_filter, top_k)
