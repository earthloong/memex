"""向量语义检索（可选，需 full extra：fastembed + sqlite-vec）。

embedding 后端优先级：OpenAI 兼容(OpenAI/DeepSeek) → Gemini → 本地 fastembed。
"""
from __future__ import annotations

import json
import os
import sys

# 国内网络友好：默认走 hf-mirror 镜像 + 禁用 Xet 后端（可被用户环境变量覆盖）
os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")

from . import store


def _cosine(a, b) -> float:
    import numpy as np
    return float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-9))


def _embed_openai_compatible(texts, api_key, base_url, model):
    """OpenAI 兼容 embedding API（OpenAI、DeepSeek、vLLM 等）。"""
    import urllib.request
    import numpy as np
    data = json.dumps({"input": texts, "model": model}).encode("utf-8")
    req = urllib.request.Request(
        f"{base_url.rstrip('/')}/embeddings",
        data=data,
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"},
    )
    with urllib.request.urlopen(req, timeout=60) as r:
        resp = json.loads(r.read().decode("utf-8"))
    return [np.asarray(item["embedding"], dtype=np.float32) for item in resp["data"]]


def _embed_gemini(texts, api_key, model):
    """Gemini embedContent API。"""
    import urllib.request
    import numpy as np
    out = []
    for t in texts:
        data = json.dumps({"content": {"parts": [{"text": t}]}}).encode("utf-8")
        url = (f"https://generativelanguage.googleapis.com/v1beta/models/"
               f"{model}:embedContent?key={api_key}")
        req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=60) as r:
            resp = json.loads(r.read().decode("utf-8"))
        out.append(np.asarray(resp["embedding"]["values"], dtype=np.float32))
    return out


def _embed_local(texts):
    """本地 fastembed（默认 bge-small-zh-v1.5）。"""
    from fastembed import TextEmbedding
    from .constants import DEFAULT_EMBED_MODEL
    model = TextEmbedding(model_name=DEFAULT_EMBED_MODEL)
    return list(model.embed(texts))


def embed_texts(texts: list[str]):
    """计算 embedding。后端优先级：OpenAI 兼容(OpenAI/DeepSeek) → Gemini → 本地 fastembed。"""
    if os.environ.get("OPENAI_API_KEY"):
        return _embed_openai_compatible(
            texts,
            os.environ["OPENAI_API_KEY"],
            os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1"),
            os.environ.get("OPENAI_EMBED_MODEL", "text-embedding-3-small"),
        )
    if os.environ.get("DEEPSEEK_API_KEY"):
        return _embed_openai_compatible(
            texts,
            os.environ["DEEPSEEK_API_KEY"],
            os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com/v1"),
            os.environ.get("DEEPSEEK_EMBED_MODEL", "deepseek-embedding"),
        )
    if os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY"):
        return _embed_gemini(
            texts,
            os.environ.get("GEMINI_API_KEY") or os.environ["GOOGLE_API_KEY"],
            os.environ.get("GEMINI_EMBED_MODEL", "text-embedding-004"),
        )
    return _embed_local(texts)


def search(root, keywords, type_filter=None, top_k=None):
    """内存向量检索（fallback：每次重算 embedding，条目多时见 db.sync_vectors）。"""
    try:
        entries = store.list_entries(root)
        items = [(f, m, b) for f, m, b in entries if not type_filter or m.get("type") == type_filter]
        if not items:
            return []
        texts = [f"{m.get('title', '')} {store.summarize(m, b)}" for _, m, b in items]
        vecs = embed_texts([" ".join(keywords)] + texts)
        qv = vecs[0]
        scored = []
        for (f, m, b), ev in zip(items, vecs[1:]):
            scored.append((f, m, store.summarize(m, b), _cosine(qv, ev)))
        scored.sort(key=lambda x: -x[3])
        return scored[:top_k] if top_k else scored
    except ImportError as e:
        print(f"向量检索不可用（需安装 memex[full]）：{e}，回退全文检索", file=sys.stderr)
        return store.search(root, keywords, type_filter, top_k)
    except Exception as e:
        print(f"向量检索失败：{e}，回退全文检索", file=sys.stderr)
        return store.search(root, keywords, type_filter, top_k)
