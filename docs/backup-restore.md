# memex 备份与恢复

本文说明如何导出、备份记忆库，以及在重装系统 / 换机后完整恢复。

## 原理

memex 的核心原则是 **「Markdown 是事实源，SQLite 是派生缓存」**：

- **要备份**：所有 `.md` 记忆文件（人可读、可进 git 评审）
- **不用备份**：`.memex.db`（FTS5 + 向量缓存，随时可从 Markdown 重建）

因此 memex 没有单独的 export/import 命令——打包 Markdown 即导出，放回后重建缓存即导入。

## 记忆库位置

| scope | 路径 | 说明 |
|---|---|---|
| global | `~/.memex/`（权限 0700） | 默认，`memex status` 显示 `scope: global` |
| project | `<repo>/.memex/` | git 仓库内默认使用，团队共享 |

运行 `memex status` 确认当前 scope 与位置。

## 记忆库结构

```
.memex/
├── _index.md        # 轻量索引（每条目一行）
├── notes/           # 零散事实
├── runbooks/        # 操作手册
├── patterns/        # 设计模式 / 最佳实践
├── conventions/     # 约定
├── decisions/       # 架构决策
├── incidents/       # Bug 踩坑
├── tasks/           # 任务进展
├── _archive/        # 归档（superseded / obsolete）
├── .memex.db        # 派生缓存 —— 不备份，可重建
└── graphify-out/    # 图谱产物 —— 不备份，可重建
```

## 备份（导出）

### 方式一：tar 打包（一次性）

```bash
cd ~/.memex
tar czf ~/memex-backup-$(date +%Y%m%d).tar.gz \
  _index.md notes runbooks patterns conventions decisions incidents tasks _archive
```

只打包 Markdown 事实源，排除 `.memex.db`、`graphify-out/`、`.lock`。

### 方式二：git 版本化（推荐，长期）

记忆库本质是 Markdown，适合用 git 做持续备份 + 多机同步：

```bash
cd ~/.memex
git init
cat > .gitignore <<'EOF'
.memex.db
.memex.db-*
*.db-shm
*.db-wal
graphify-out/
.lock
EOF
git add .
git commit -m "backup memex"
git remote add origin <你的远程仓库地址>
git push -u origin main
```

> 注意：全局 `~/.memex/` 权限为 0700，`git init` 前确保其他用户无法访问仓库内容。

## 恢复（导入）

```bash
# 1. 安装 memex
uv tool install memex[full]        # full 含语义向量支持

# 2a. tar 方式解压
mkdir -p ~/.memex
tar xzf memex-backup-YYYYMMDD.tar.gz -C ~/.memex

# 2b. 或 git 方式克隆
# git clone <远程仓库地址> ~/.memex

# 3. 重建索引 + 缓存
memex index
memex sync

# 4. 重建语义向量（可选，需 memex[full]）
memex sync --vectors
```

## 验证恢复结果

```bash
memex status          # 条目数应恢复
memex recent 10       # 最近记忆
memex search 关键词    # 全文检索
memex search 关键词 --semantic   # 语义检索（需向量已重建）
```

## 注意事项

1. **备份要落在重装不会清掉的地方**：网盘、U 盘、远程 git 仓库。放在 `~` 下会随重装一起丢失。
2. **语义搜索依赖模型**：本地默认 `BAAI/bge-small-zh-v1.5`（或 OpenAI/DeepSeek/Gemini embedding API）。恢复后首次 `--semantic` 检索会触发模型下载，需联网。
3. **项目级记忆直接进项目 git**：`<repo>/.memex/*.md` 建议随项目提交（类似 ADR），`.memex/.memex.db*` 加入 `.gitignore`。
4. **并发安全**：备份前确保没有正在运行的 Agent 在写记忆（文件锁 flock 会在写入时互斥，但打包过程中新写入不会被包含）。
