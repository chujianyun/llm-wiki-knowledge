---
title: Raw Source Status
type: index
status: needs-review
date: {{DATE}}
updated: {{DATE}}
tags:
  - raw
  - inventory
summary: 原始资料库存、价值与编译状态的维护入口。
---

# Raw Source Status

## 状态说明

- `unreviewed`：尚未检查。
- `indexed`：已登记基本元数据。
- `summarized`：已有 `wiki/sources/` 摘要。
- `compiled`：已回流到主题、实体或分析页。
- `low-value`：保留原文，但暂不投入整理。

自动文件清单见 [[wiki/indexes/raw-inventory]]；本页只人工记录阅读、价值与编译进度。

## 库存

| 路径或来源 | 类型 | 价值 | 状态 | 回流位置 | 备注 |
| --- | --- | --- | --- | --- | --- |
| 待盘点 | - | - | unreviewed | - | - |

## 下一步

- 运行 `python3 scripts/kb.py rebuild` 刷新文件清单。
- 优先整理反复使用、来源可靠、能支撑多个主题的材料。
- 统计或状态变化后更新本页的 `updated` 日期。
