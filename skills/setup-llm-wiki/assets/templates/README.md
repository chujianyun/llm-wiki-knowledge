# {{VAULT_TITLE}}

本地 LLM Wiki：原件保存在 `raw/`，可复用知识编译到 `wiki/`，交付物放在 `outputs/`，附件放在 `assets/`，知识库配置在 `docs/agents/`，随库打包的处理技能在 `{{SKILLS_DIR}}/`。

## 开始使用

1. 人工浏览打开 `index/home.md`；可用 Obsidian 打开本目录，无需安装插件。
2. 让当前 Agent 读取 `docs/agents/wiki-config.md`、`KNOWLEDGE_WORKFLOW.md`、`wiki/index.md`、`wiki/overview.md`。入口位于 `AGENTS.md` 或 `CLAUDE.md`；如果工具不自动加载，请在会话中明确要求读取。
3. 放入第一份文章、视频链接、录音或截图，要求 Agent：“按维护协议入库，建立来源页和主题页，再用一个问题验证引用与回流。”
4. 如需为字幕校对补充专属术语，编辑 `docs/agents/custom-dictionary.md`。
5. 查看 `wiki/log.md`，了解已经处理和仍待处理的内容。

初始化只提供结构、配置、维护工具和已选处理技能。空库尚无可供检索的知识；内容正确性和跨来源综合由实际使用它的 Agent 与使用者核实。

## 随库技能

`{{SKILLS_DIR}}/` 中已打包的处理技能（也可在 `docs/agents/wiki-config.md` 查看）：

{{BUNDLED_SKILLS_LIST}}

## 日常维护

需要 Python 3.9+，无需第三方包。在知识库根目录执行：

```bash
python3 scripts/kb.py rebuild
python3 scripts/kb.py lint
python3 scripts/kb.py stats
```

也可从其他目录执行 `python3 /path/to/vault/scripts/kb.py lint --root /path/to/vault`。

- `wiki/index.md`：精选导航，由 Agent 维护。
- `wiki/indexes/wiki-catalog.md`、`tag-index.md`：自动页面与标签索引。
- `wiki/indexes/raw-inventory.md`、`output-status.md`：自动文件清单。
- `wiki/indexes/raw-status.md`：人工登记资料阅读与编译进度。
- `docs/agents/wiki-config.md`：知识库偏好、媒体目录、代理与 Git 同步策略。
- `KNOWLEDGE_WORKFLOW.md`：资料分流、多模态处理、证据、双链、标签和知识回流规则。

生成工具不会改写原件或知识正文，不会默认初始化 Git、提交、推送或上传。
