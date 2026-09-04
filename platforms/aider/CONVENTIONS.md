# Memex 记忆工作流（常驻规则，自动生效）

> Aider 加载 CONVENTIONS.md 作为编码惯例。若 Aider 不支持在惯例中混入 CLI 指令，install 阶段需改为 `.aider.conf.yml` 的 read-only/提示方案（待核对官方文档）。

## 新任务 / 会话开始
1. 运行 `memex status` 确认记忆库位置
2. 读取记忆库 `_index.md`（若存在）
3. 运行 `memex recent 10` 查看最近记忆

## 任务进行中
涉及历史决策 / 踩坑 / 约定时，运行 `memex search <关键词>`（必要时加 `--semantic`）。

## 任务完成后
运行 `memex record <type> <title> -c "<要点>"` 沉淀结论：
decision 架构决策 · pattern 设计模式 · incident Bug踩坑 · convention 约定 · runbook 操作手册 · task 进展 · note 事实

## 原则
先 `search` 去重再 `record`；不记录密钥 / 敏感信息；只记可复用结论；Markdown 为事实源。
