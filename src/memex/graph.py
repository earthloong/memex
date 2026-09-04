"""记忆图谱：结构图（默认，零依赖）生成与查询。语义图走 graphify（可选）。"""
from __future__ import annotations

import json
from collections import defaultdict, deque
from pathlib import Path

from . import store


def _graph_json(root: Path) -> Path:
    return root / "graphify-out" / "graph.json"


def _load(root: Path) -> dict:
    p = _graph_json(root)
    if not p.exists():
        raise RuntimeError("图谱不存在，请先 memex graph build")
    return json.loads(p.read_text(encoding="utf-8"))


def _adjacency(graph: dict) -> dict:
    adj = defaultdict(list)
    for link in graph.get("links", []):
        adj[link["source"]].append((link["target"], link.get("relation", "")))
        if not graph.get("directed"):
            adj[link["target"]].append((link["source"], link.get("relation", "")))
    return adj


def build(root: Path, semantic: bool = False) -> None:
    """生成记忆图谱。默认结构图（tags 共现 + supersedes）；semantic=True 提示走 graphify。"""
    if semantic:
        print("语义图谱需 graphify + 语义抽取（宿主 AI 或 GEMINI_API_KEY）。")
        print(f"  在 AI 会话中执行 /graphify {root}；或配置 GEMINI_API_KEY 后 `graphify extract {root}`。")
        return
    entries = store.list_entries(root)
    nodes = []
    links = []
    for f, meta, body in entries:
        rel = f.relative_to(root).as_posix()
        nodes.append({
            "id": rel,
            "label": meta.get("title", ""),
            "type": meta.get("type", ""),
            "tags": meta.get("tags", []),
            "status": meta.get("status", ""),
        })
    # tag 共现边
    tag_map: dict = defaultdict(list)
    for f, meta, body in entries:
        for t in meta.get("tags", []):
            tag_map[t].append(f.relative_to(root).as_posix())
    seen: set = set()
    for tag, files in tag_map.items():
        for i in range(len(files)):
            for j in range(i + 1, len(files)):
                a, b = sorted((files[i], files[j]))
                if (a, b, tag) in seen:
                    continue
                seen.add((a, b, tag))
                links.append({"source": a, "target": b, "relation": f"shares_tag:{tag}"})
    # supersedes 边
    for f, meta, body in entries:
        if meta.get("supersedes"):
            old = store.find_by_title(root, meta["supersedes"])
            if old:
                links.append({
                    "source": f.relative_to(root).as_posix(),
                    "target": old[0].relative_to(root).as_posix(),
                    "relation": "supersedes",
                })
    out_dir = root / "graphify-out"
    out_dir.mkdir(exist_ok=True)
    graph = {"directed": True, "multigraph": False, "nodes": nodes, "links": links, "hyperedges": []}
    _graph_json(root).write_text(json.dumps(graph, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"记忆图谱(结构)已生成: {len(nodes)} 节点, {len(links)} 边 -> {_graph_json(root)}")


def god_nodes(root: Path, top: int = 10) -> None:
    graph = _load(root)
    adj = _adjacency(graph)
    by_id = {n["id"]: n for n in graph["nodes"]}
    ranked = sorted(adj.items(), key=lambda x: -len(x[1]))[:top]
    if not ranked:
        print("图谱为空或无连接")
        return
    for node_id, edges in ranked:
        node = by_id.get(node_id, {})
        print(f"[{len(edges)} 度] {node.get('label', node_id)}  ({node_id})")


def query(root: Path, question: str) -> None:
    graph = _load(root)
    adj = _adjacency(graph)
    kws = [k.lower() for k in question.split() if k]
    hits = []
    for n in graph["nodes"]:
        hay = (n.get("label", "") + " " + " ".join(n.get("tags", []))).lower()
        if kws and all(k in hay for k in kws):
            hits.append(n)
    if not hits:
        print("图谱中无匹配节点")
        return
    for n in hits[:5]:
        print(f"[{n.get('type')}] {n.get('label')}")
        for nb, rel in adj.get(n["id"], [])[:5]:
            print(f"    {rel} → {nb}")


def path(root: Path, a: str, b: str) -> None:
    graph = _load(root)
    adj = _adjacency(graph)

    def find_id(label: str):
        for n in graph["nodes"]:
            if label.lower() in n.get("label", "").lower() or label in n.get("id", ""):
                return n["id"]
        return None

    sa, sb = find_id(a), find_id(b)
    if not sa or not sb:
        print("未找到节点")
        return
    q = deque([(sa, [sa])])
    visited = {sa}
    while q:
        cur, path_nodes = q.popleft()
        if cur == sb:
            print(" → ".join(path_nodes))
            return
        for nb, rel in adj.get(cur, []):
            if nb not in visited:
                visited.add(nb)
                q.append((nb, path_nodes + [nb]))
    print("无路径")


def explain(root: Path, x: str) -> None:
    graph = _load(root)
    adj = _adjacency(graph)
    node = next((n for n in graph["nodes"]
                 if x.lower() in n.get("label", "").lower() or x in n.get("id", "")), None)
    if not node:
        print("未找到节点")
        return
    print(f"[{node.get('type')}] {node.get('label')}  (status={node.get('status')})")
    print(f"  tags: {', '.join(node.get('tags', []))}")
    for nb, rel in adj.get(node["id"], []):
        print(f"  {rel} → {nb}")


def anchor_code(root: Path, title: str, code_graph: str | None = None) -> None:
    """展示记忆关联的代码锚点，并调 graphify 查代码结构（tree-sitter 输出）。"""
    import shutil
    import subprocess
    entry = next((e for e in store.list_entries(root)
                  if title.lower() in e[1].get("title", "").lower()), None)
    if not entry:
        raise RuntimeError(f"未找到记忆: {title}")
    _f, meta, _body = entry
    anchor = meta.get("code_anchor")
    if not anchor:
        print(f"记忆「{meta.get('title')}」未关联代码锚点（record 时用 --anchor 指定）")
        return
    print(f"代码锚点: {anchor}")
    if not code_graph:
        print("提示: 加 --graph <graphify代码图谱json> 可查看该符号的代码结构")
        return
    if not Path(code_graph).exists():
        raise RuntimeError(f"图谱文件不存在: {code_graph}")
    g = shutil.which("graphify")
    if not g:
        raise RuntimeError("未找到 graphify CLI（pip 包 graphifyy）")
    r = subprocess.run([g, "explain", anchor, "--graph", code_graph],
                       capture_output=True, text=True)
    print(r.stdout.strip() if r.stdout else r.stderr.strip())
