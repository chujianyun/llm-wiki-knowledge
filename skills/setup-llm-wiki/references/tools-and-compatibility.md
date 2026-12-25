# 工具与兼容说明

## 初始化与技能打包

```bash
python3 <skill-dir>/scripts/init_llm_wiki.py "<target>" --title "我的知识库" --agent both --dry-run
python3 <skill-dir>/scripts/init_llm_wiki.py "<target>" --title "我的知识库" --agent both
```

### 常用参数

| 参数 | 默认值 | 说明 |
| --- | --- | --- |
| `--title` | 目标目录名 | 知识库标题 |
| `--agent` | `codex` | `codex`（`AGENTS.md`）、`claude`（`CLAUDE.md`）、`both`、`manual` |
| `--link-existing-instructions` | 关 | 向已有 `AGENTS.md`/`CLAUDE.md` 幂等追加带标记的 `## LLM Wiki` 入口块（兼容旧版 `<!-- llm-wiki-init:entry:v1 -->`） |
| `--bundle-skills` | `auto` | `auto`（自动打包同级目录中存在的默认 5 个处理技能）、`all`（强制全选，缺项报错）、`none`、或逗号分隔的技能名 |
| `--no-bundle-skills` | 关 | `--bundle-skills none` 的简写 |
| `--skills-dir` | `.agents/skills` | 打包目标目录（必须为目标库内不含 `..` 的相对路径） |
| `--update-bundled-skills` | 关 | 覆盖更新已存在的同名打包技能（默认保留现有目录） |
| `--git-sync` | 关 | 在 `docs/agents/wiki-config.md` 中将 Git 自动同步标记为 `enabled` |
| `--proxy` | `auto` | 在 `docs/agents/wiki-config.md` 中记录代理策略（`auto`、`none` 或代理 URL） |
| `--media-dir` | `./downloads` | 在 `docs/agents/wiki-config.md` 中记录默认媒体下载目录 |
| `--dry-run` | 关 | 预检所有路径与冲突，不写入任何文件 |

默认配套处理技能（`DEFAULT_BUNDLE_SKILLS`）：

- `wiki-maintain`
- `video-downloader`
- `local-audio-transcriber`
- `subtitle-proofreader`
- `image-ocr`

仅需 Python 3.9+ 标准库即可运行初始化与 `scripts/kb.py`。打包技能会跳过 `__pycache__`、`*.pyc`、`.DS_Store` 和 `.pytest_cache`。

### 冲突保护

- 预检发现目录被普通文件占用、管理路径或 `--skills-dir` 含符号链接、既有 `scripts/kb.py` 内容不同、自动索引无归属标记、或显式指定的 `--bundle-skills` 缺失时，返回退出码 `2`，且不执行任何写入。
- 写入阶段若遇到磁盘、权限或并发修改冲突会中止并保留已建文件，排查后可重复执行（脚本不提供事务回滚）。

## 知识库配置与词典

- `docs/agents/wiki-config.md`：记录已打包技能路径、媒体目录、自定义词典路径、代理与 Git 同步策略，后续可直接修改。
- `docs/agents/custom-dictionary.md`：`subtitle-proofreader` 会自动叠加加载该词典（优先级：用户内联词库 > 自定义词典 > 技能内置词典）。

## 旧库接入

先比较现有目录、协议与脚本。已有知识页、原件和人工索引始终保留。脚本只重建带 `<!-- llm-wiki-init:generated:v1 -->` 标记的四份索引；同名历史索引不自动认领。已有 `scripts/kb.py` 若与分发版本不同，脚本会报错停止，由 Agent 比较并经用户确认后再迁移。

`AGENTS.md`/`CLAUDE.md` 若已包含 `<!-- setup-llm-wiki:entry:v1 -->` 或历史标记 `<!-- llm-wiki-init:entry:v1 -->`，重复运行不会追加重复入口块。

## 维护工具 `scripts/kb.py`

在目标库根目录运行：

```bash
python3 scripts/kb.py rebuild
python3 scripts/kb.py lint
python3 scripts/kb.py stats
```

各子命令均支持 `--root "<target>"`：

- `rebuild`：退出码 `0` 表示成功，`2` 表示工具/路径冲突。
- `lint`：退出码 `0` 表示无机械错误，`1` 表示发现结构/链接/元数据错误，`2` 表示无法运行。警告不改变退出码，需人工核对。
- 生成清单会忽略隐藏文件、隐藏目录（含 `.agents/`）和符号链接，不扫描知识库外的数据。

### 检查与解析能力

- 支持解析根目录 `.md` 文件的 wikilink（例如 `[[KNOWLEDGE_WORKFLOW]]`）。
- 构建路径索引加速查重，避免同名文件/目录去除 `.md` 后产生歧义。
- `wiki/` 下 `source` 页面检查是否连回编译知识页时，同时识别目录路径与页面 `type` 元数据。
- 检查必需平面 frontmatter 字段（`title`/`type`/`status`/`updated`/`tags`/`summary`）、标签 kebab-case 格式、来源页证据链接、从人工导航的可达性及四份自动索引新鲜度。

工具不替代事实真伪判断、来源可信度评估或语义编译；首次启动建议用真实材料验证并确认当前 Agent 实际加载了入口协议。
