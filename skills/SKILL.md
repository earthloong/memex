---
name: memex
description: "跨会话记忆系统。用于记录与检索项目记忆（架构决策、设计模式、Bug 踩坑、约定、任务进展、操作手册）。新任务开始前先检索历史记忆，任务完成后沉淀关键结论。当用户说'记住'/'回忆'/'查记忆'、或需要了解项目历史决策与踩坑时触发。"
---

# Memex — 跨会话记忆

把项目决策、踩坑、进展沉淀为可检索、可 git 版本化、可建图谱的持久记忆，让新会话不必重新检索/推理。

## 记忆库位置

- 项目：`<repo>/.memex/`
- 全局：`~/.memex/`
- 运行 `memex status` 查看当前 scope 与位置

## 开场流程（每个新任务/会话开始时执行）

1. `memex status`（确认 scope 与记忆库位置）
2. 若 `_index.md` 存在则读取（轻量索引，每条一行，成本低）
3. `memex recent 10`（最近记忆）
4. 任务涉及特定主题时，`memex search <关键词>`

## 检索（任务中按需）

- 全文：`memex search <关键词> [--type T] [--top K]`
- 语义兜底：`memex search <关键词> --semantic`（关键词搜不到时）
- 任务：`memex tasks [--status todo|doing]`
- 图谱：`memex graph query "<问题>"`（需 graphify 已装）

## 记录（任务完成后）

```bash
memex record <type> <title> -c "<内容>"
```

类型：
- `decision` 架构决策（为什么这么选）
- `pattern` 设计模式 / 最佳实践
- `incident` Bug 根因与修复
- `convention` 命名 / 目录 / 规范约定
- `runbook` 可复用的操作步骤
- `task` 任务进展（todo/doing/blocked/done）
- `note` 零散事实 / 背景

可选：`--tags a,b` `--files f1,f2` `--status S` `--supersedes 旧标题`

## 原则（必须遵守）

1. 先 `search` 去重，再 `record`；已有相近条目则更新而非新建
2. 结论被推翻时用 `--supersedes 旧标题` 标记旧条目，不删除历史
3. 不记录密钥 / token / 密码等敏感信息
4. 只记可复用结论，不记一次性噪音
5. Markdown 是事实源，`.db` 是缓存可随时重建

## MCP（可选）

暴露 `memex_record / memex_search / memex_recent / memex_tasks / memex_graph_query / memex_status`。
