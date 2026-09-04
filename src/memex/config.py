"""memex 配置（~/.memex/config.json），可覆盖默认值。"""
from __future__ import annotations

import json
from pathlib import Path

from .constants import DEFAULT_EMBED_MODEL, GLOBAL_DIR, RECENT_DEFAULT, SEARCH_TOP_K

CONFIG_PATH = GLOBAL_DIR / "config.json"

DEFAULTS = {
    "embed_model": DEFAULT_EMBED_MODEL,
    "search_top_k": SEARCH_TOP_K,
    "recent_default": RECENT_DEFAULT,
}

_INT_KEYS = {"search_top_k", "recent_default"}


def load() -> dict:
    cfg = dict(DEFAULTS)
    if CONFIG_PATH.exists():
        try:
            cfg.update(json.loads(CONFIG_PATH.read_text(encoding="utf-8")))
        except Exception as e:
            import sys
            print(f"警告: 配置 {CONFIG_PATH} 解析失败({e})，使用默认值", file=sys.stderr)
    return cfg


def save(cfg: dict) -> None:
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    CONFIG_PATH.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")


def set_value(key: str, value: str) -> None:
    cfg = load()
    if key in _INT_KEYS:
        value = int(value)
    cfg[key] = value
    save(cfg)
