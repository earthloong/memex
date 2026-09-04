[English](./README.md) | 中文

# Memex

面向 AI 编程助手的持久记忆库。

把项目的决策、踩坑、约定和进展存成 Markdown，可检索、可建图、可通过 git 共享。新的 AI 会话直接读取记忆，而不是从头重新推导上下文。

## 特性

- **跨平台接入**：一次安装为 Claude Code、Codex、Trae、Cursor、OpenCode、Aider 装好技能和常驻规则，每个会话自动加载记忆。
- **Markdown 是事实源**：记忆存放在 `.memex/*.md`，人可读、可进 git 评审。SQLite（FTS5 + 向量）只是派生缓存，随时可从 Markdown 重建。
- **全文 + 语义检索**：FTS5 用 trigram tokenizer，支持中文子串。`--semantic` 走向量检索（本地 `bge-small-zh-v1.5` 或 OpenAI/DeepSeek/Gemini embedding API）。缺依赖时自动降级为全文检索。
- **记忆生命周期**：`--supersedes` 推翻旧条目但不删历史；`--update` 覆盖；`touch` 记录访问；`prune`、`archive`、`consolidate` 处理遗忘和去重。
- **并发安全**：文件锁（flock，带超时降级）防止多个 Agent 并发写互相覆盖。
- **代码锚点**：`record --anchor <符号>` 把记忆关联到代码符号，`memex anchor <标题>` 在 graphify 构建的代码图谱里查该符号。

## 架构

```mermaid
flowchart TB
    subgraph AGENT["Agent 层"]
        P["Claude Code · Codex · Trae · Cursor · OpenCode · Aider"]
        R["SKILL.md 技能 + 常驻规则 + MCP"]
        P --> R
    end

    subgraph CLI["CLI 层 · 18 个命令"]
        W["record / search / recent / tasks"]
        M["sync / prune / touch / archive"]
        G["graph / anchor / install / mcp"]
    end

    subgraph STORE["存储层"]
        MD["Markdown 事实源（.memex/*.md）"]
        FTS["SQLite FTS5（trigram）"]
        VEC["sqlite-vec 向量"]
        MD --> FTS
        MD --> VEC
    end

    GRAPH["graphify（代码结构图谱）"]

    R --> W
    R --> M
    R --> G
    W --> MD
    M --> MD
    G --> GRAPH
    GRAPH -.->|代码锚点| MD

    style AGENT fill:#e3f2fd,color:#0d47a1
    style CLI fill:#e8f5e9,color:#1b5e20
    style STORE fill:#fff3e0,color:#e65100
    style GRAPH fill:#f3e5f5,color:#7b1fa2
```

## 快速开始

```bash
uv tool install memex[full]                      # full 含向量支持

memex install --platform claude,codex,trae-cn   # 或 --all

memex init                                       # git 仓库内 → .memex/，否则 → ~/.memex/

memex record decision "用 X 做 Y" -c "理由..." --tags arch
memex search 关键词                              # 全文
memex search 关键词 --semantic                   # 语义
memex recent 10
```

## 记忆类型

`decision` · `pattern` · `incident` · `convention` · `task` · `note` · `runbook`

## 命令

```
memex init [--scope global|project]
memex record TYPE TITLE [-c 内容] [--tags] [--files] [--status] [--supersedes 旧标题] [--anchor 符号] [--update]
memex search 关键词... [--type] [--top K] [--semantic]
memex recent [N] / tasks [--status] / index / archive
memex sync [--vectors]
memex prune [--older-than N] [--apply] / touch <标题> / consolidate
memex graph build|query|path|explain|god-nodes
memex anchor <标题> [--graph 代码图谱json]
memex summarize / status / config [key value]
memex install --platform a,b | --all
memex mcp
```

## 存储与 git

- 全局 `~/.memex/`（权限 0700），项目 `<repo>/.memex/`。
- 在 git 仓库内默认用项目存储，否则用全局存储；`--scope` 可覆盖。
- `.memex/*.md` 建议提交（团队共享，类似 ADR）；`.memex/.memex.db*` 应忽略。
- 检索先读项目记忆，再兜底全局记忆。

## 与 graphify 的关系

- memex 以子进程方式调用 graphify 做代码结构图，graphify 不依赖 memex。
- graphify 管代码结构事实，memex 管语义决策/踩坑/进度。
- graphify 的 PyPI 包名是 `graphifyy`（双 y），不是 `graphify`。

## Roadmap

- [x] 代码锚点记忆（复用 graphify 的 tree-sitter 输出）
- [x] embedding API 后端（OpenAI/DeepSeek/Gemini）
- [x] `prune` 的 recency/frequency 衰减加权
- [x] 多 Agent 并发写锁

## License

MIT
