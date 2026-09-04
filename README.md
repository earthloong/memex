English | [中文](./README.zh-CN.md)

# Memex

A persistent memory store for AI coding agents.

Memex saves a project's decisions, incidents, conventions and progress as plain Markdown, makes them searchable and graphable, and lets teams share them through git. A new AI session reads the store instead of re-discovering context from scratch.

## Features

- **Works across AI platforms.** One install adds a skill and always-on rules for Claude Code, Codex, Trae, Cursor, OpenCode and Aider, so each session loads memory without being asked.
- **Markdown is the source of truth.** Memory lives in `.memex/*.md`; it is human-readable and git-reviewable. SQLite (FTS5 + vectors) is only a derived cache that can be rebuilt from the Markdown.
- **Full-text and semantic search.** FTS5 with a trigram tokenizer handles Chinese substrings. `--semantic` adds vector search via a local `bge-small-zh-v1.5` model or OpenAI/DeepSeek/Gemini embedding APIs. Optional features fall back to full-text when dependencies are missing.
- **Memory lifecycle.** `--supersedes` obsoletes an old entry without deleting it; `--update` overwrites in place; `touch` tracks access; `prune`, `archive` and `consolidate` cover forgetting and deduplication.
- **Safe under concurrency.** File locking (flock, with timeout fallback) prevents concurrent writes from multiple agents from overwriting each other.
- **Code anchoring.** `record --anchor <symbol>` links a memory to a code symbol, and `memex anchor <title>` looks that symbol up in a graphify-built code graph.

## Architecture

```mermaid
flowchart TB
    subgraph AGENT["Agent Layer"]
        P["Claude Code · Codex · Trae · Cursor · OpenCode · Aider"]
        R["SKILL.md + always-on rules + MCP"]
        P --> R
    end

    subgraph CLI["CLI Layer · 18 commands"]
        W["record / search / recent / tasks"]
        M["sync / prune / touch / archive"]
        G["graph / anchor / install / mcp"]
    end

    subgraph STORE["Storage Layer"]
        MD["Markdown source of truth (.memex/*.md)"]
        FTS["SQLite FTS5 (trigram)"]
        VEC["sqlite-vec vectors"]
        MD --> FTS
        MD --> VEC
    end

    GRAPH["graphify (code-structure graph)"]

    R --> W
    R --> M
    R --> G
    W --> MD
    M --> MD
    G --> GRAPH
    GRAPH -.->|code anchor| MD

    style AGENT fill:#e3f2fd,color:#0d47a1
    style CLI fill:#e8f5e9,color:#1b5e20
    style STORE fill:#fff3e0,color:#e65100
    style GRAPH fill:#f3e5f5,color:#7b1fa2
```

## Quick Start

```bash
uv tool install memex[full]                      # full includes vector support

memex install --platform claude,codex,trae-cn   # or --all

memex init                                       # inside a git repo → .memex/, otherwise → ~/.memex/

memex record decision "Use X for Y" -c "reason..." --tags arch
memex search keyword                             # full-text
memex search keyword --semantic                  # semantic
memex recent 10
```

## Memory types

`decision` · `pattern` · `incident` · `convention` · `task` · `note` · `runbook`

## Commands

```
memex init [--scope global|project]
memex record TYPE TITLE [-c text] [--tags] [--files] [--status] [--supersedes old] [--anchor symbol] [--update]
memex search keywords... [--type] [--top K] [--semantic]
memex recent [N] / tasks [--status] / index / archive
memex sync [--vectors]
memex prune [--older-than N] [--apply] / touch <title> / consolidate
memex graph build|query|path|explain|god-nodes
memex anchor <title> [--graph code-graph.json]
memex summarize / status / config [key value]
memex install --platform a,b | --all
memex mcp
```

## Storage and git

- Global store: `~/.memex/` (mode 0700). Project store: `<repo>/.memex/`.
- Inside a git repo, memex defaults to the project store; otherwise it uses the global store. `--scope` overrides.
- `.memex/*.md` is meant to be committed (team-shared, like ADRs). `.memex/.memex.db*` should stay ignored.
- Searches read project memory first, then fall back to global memory.

## Relationship with graphify

- memex calls graphify (as a subprocess) for code-structure graphs; graphify does not depend on memex.
- graphify handles code-structure facts; memex handles semantic decisions, incidents and progress.
- graphify's PyPI package is `graphifyy` (two y's) — not `graphify`.

## Roadmap

- [x] Code-anchored memory (reuse graphify's tree-sitter output)
- [x] Embedding API backends (OpenAI/DeepSeek/Gemini)
- [x] `prune` recency/frequency decay weighting
- [x] Multi-agent concurrent write lock

## License

MIT
