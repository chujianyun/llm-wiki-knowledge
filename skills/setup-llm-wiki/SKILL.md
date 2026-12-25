---
name: setup-llm-wiki
description: "Interactive wizard to initialize a local LLM Wiki knowledge base, install scripts/kb.py, write docs/agents/wiki-config.md, and bundle knowledge-processing skills into .agents/skills/."
disable-model-invocation: true
---

# Setup LLM Wiki

参考 `setup-matt-pocock-skills` 的引导方式：**先探测现场 → 分节提问确认 → 预览将要写入的内容 → 落盘执行与校验**。最终交付一个开箱即用的本地 LLM Wiki：保留原件、编译 Wiki、打包自动知识处理技能到 `.agents/skills/`、并安装纯 Python 标准库维护工具 `scripts/kb.py`。

本技能是用户手动触发的引导流程（`disable-model-invocation: true`）。底层复用确定性脚本 `scripts/init_llm_wiki.py`，默认增量补齐，绝不覆盖或搬动用户已有资料。

## 流程

### 1. 探测现场（Explore）

读取目标目录与本机环境，不假设任何状态：

- **目标目录**：用户明确指定路径时使用该路径；说“当前目录”才使用当前工作目录；未指定时在 Section A 询问，绝不把本技能目录当知识库。
- **已有结构**：检查 `AGENTS.md`、`CLAUDE.md`、`KNOWLEDGE_WORKFLOW.md`、`docs/agents/wiki-config.md`、`docs/agents/custom-dictionary.md`、`scripts/kb.py`、`.agents/skills/`、`raw/`、`wiki/` 以及是否为 Git 仓库。
- **入口标记**：检查 `AGENTS.md` / `CLAUDE.md` 是否已包含 `<!-- setup-llm-wiki:entry:v1 -->` 或历史 `<!-- llm-wiki-init:entry:v1 -->`。
- **可选本机工具探测**（仅检查与提示，绝不静默安装系统依赖）：

```bash
for cmd in python3 rg yt-dlp ffmpeg ffprobe uv; do
  command -v "$cmd" >/dev/null 2>&1 && echo "OK   $cmd" || echo "MISS $cmd"
done
python3 - <<'PY'
import platform
print("ARCH", platform.machine())
for mod in ("mlx", "mlx_whisper", "faster_whisper"):
    try:
        __import__(mod)
        print("OK   python:" + mod)
    except Exception:
        print("MISS python:" + mod)
PY
```

### 2. 分节展示发现并确认（Ask one section at a time）

先简短汇总探测结果（已存在什么、缺什么、哪些可选 CLI 缺失），然后按顺序逐节确认；每节**把推荐默认值放最前**，让用户回复一句话即可通过。若探测结果已完全明确，可合并为一份简短清单让用户确认。

**Section A: 目标目录与知识库名称**
- 确认知识库根目录路径和显示标题（默认取目录名）。

**Section B: Agent 入口文件**
- `codex`（创建/更新 `AGENTS.md`）
- `claude`（创建/更新 `CLAUDE.md`）
- `both`（同时维护 `AGENTS.md` 与 `CLAUDE.md`）
- `manual`（不写自动入口，由用户显式要求 Agent 读取 `KNOWLEDGE_WORKFLOW.md`）
- 若目录中已存在 `AGENTS.md` 或 `CLAUDE.md`，优先沿用现有文件，并在预演时说明仅追加 `## LLM Wiki` 入口块、不改动原规则。

**Section C: 打包自动知识处理技能到 `.agents/skills/`**
- 默认推荐（**全选并随库打包**）将同仓库的 5 个配套技能复制到 `<target>/.agents/skills/`：
  - `wiki-maintain` — 多模态入库、带出处问答回流与巡检调度
  - `video-downloader` — YouTube / B站 / 抖音 / 小红书 / X / 钉钉视频与字幕下载
  - `local-audio-transcriber` — 本地离线音视频转写（Apple Silicon MLX / faster-whisper）
  - `subtitle-proofreader` — SRT/VTT 字幕与逐字稿校对 + 时间轴完整性校验
  - `image-ocr` — 图片、截图与扫描 PDF 的本地 OCR + 视觉兜底
- 用户也可以只选子集，或选择 `--no-bundle-skills`（仅依赖全局已安装技能，不拷贝进知识库目录）。
- 默认保留 `.agents/skills/` 中已有的同名技能，不覆盖；仅在用户明确要求更新时传 `--update-bundled-skills`。

**Section D: 知识库偏好**
- **Git 自动同步**：默认 **关闭**（仅在用户明确要求整理后自动提交推送时传 `--git-sync`）。
- **代理模式**：默认 `auto`（由下载脚本自动检测本地 Clash 常用端口），也可设为 `none` 或具体代理地址如 `http://127.0.0.1:7890`。
- **自定义术语词典**：默认创建 `docs/agents/custom-dictionary.md`，供 `subtitle-proofreader` 优先加载。

### 3. 预演与确认（Confirm）

先运行 `--dry-run` 预演（绝对不要跳过）：

```bash
python3 <skill-dir>/scripts/init_llm_wiki.py "<target-dir>" \
  --title "<知识库名称>" \
  --agent <codex|claude|both|manual> \
  --bundle-skills <all|none|csv> \
  --skills-dir ".agents/skills" \
  --proxy "<auto|none|url>" \
  --dry-run
```

按需要附加 `--link-existing-instructions`（向已有 `AGENTS.md`/`CLAUDE.md` 追加 `## LLM Wiki` 入口块）、`--git-sync`（开启自动同步策略）或 `--update-bundled-skills`（覆盖更新已打包技能）。

向用户展示：
1. 将创建的目录/文件与将打包到 `.agents/skills/` 的技能清单
2. 将写入或追加的 `## LLM Wiki` 入口块与 `docs/agents/wiki-config.md` 核心项
3. 将保留的既有文件与发现的冲突/缺项（若有非零退出，停止写入并解释保留方案）
4. 本机缺失的可选工具及其安装命令提示（只提示，不自动安装）

等待用户确认后再正式写入。

### 4. 执行与验证（Execute & Verify）

1. 执行同一条 `init_llm_wiki.py` 命令，去掉 `--dry-run`。
2. 在目标目录运行维护检查：

```bash
python3 scripts/kb.py rebuild
python3 scripts/kb.py lint
python3 scripts/kb.py stats
```

3. 若目标目录内已有真实资料且用户希望立即验证闭环，按 [首次启动与验收](references/bootstrap-and-acceptance.md) 选 1–3 份可读材料完成“入库 → 检索问答 → 结论回流 → `kb.py rebuild && lint`”。空目录时保持“待首次入库”，不要虚构示例事实或擅自联网抓取陌生资料。

### 5. 交付（Done）

交付时明确区分：
1. **已就绪**：目标目录、新建骨架、`docs/agents/wiki-config.md`、`docs/agents/custom-dictionary.md`、`scripts/kb.py` 与 `.agents/skills/` 已打包技能清单。
2. **检查结果**：`rebuild` / `lint` / `stats` 的真实输出摘要；已有库的历史问题与本次改动分开列出。
3. **可选依赖提示**：缺失的 `yt-dlp`、`ffmpeg`、`mlx-whisper` / `faster-whisper`、`uv`（用于 RapidOCR）安装建议。
4. **下一步指令示例**：

> 直接把文章链接、视频链接、录音或截图丢给我，按 `KNOWLEDGE_WORKFLOW.md` 入库到本知识库，再用一个带出处的问题验证。

## 配套资源

- [首次启动与验收](references/bootstrap-and-acceptance.md)：真实来源选择、页面示例、查询与回流验收。
- [工具与兼容说明](references/tools-and-compatibility.md)：初始化参数、打包机制、元数据格式、旧库接入与检查局限。
- `scripts/init_llm_wiki.py`：确定性初始化、配置写入与技能打包脚本（Python 3.9+ 标准库）。
- `tests/test_workflow.py`：回归测试（`python3 -m unittest discover -s <skill-dir>/tests -v`）。
