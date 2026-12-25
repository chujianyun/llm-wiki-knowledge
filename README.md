# LLM Wiki Knowledge Skills

把 Karpathy 风格的 **LLM Wiki** 初始化向导与多模态知识处理技能打包在一起，开箱即用。

参考 [mattpocock/skills](https://github.com/mattpocock/skills) 的设计思路：通过一个**用户手动触发**的 `/setup-llm-wiki` 引导完成新知识库初始化，并自动把日常维护、视频下载、本地转写、字幕校对和图片 OCR 技能打包进目标知识库的 `.agents/skills/` 中，让新知识库脱离本仓库也能自包含运行。

> 核心原则：**保留原件、持续编译 Wiki、证据可追溯、结论可回流、机械检查全自动。**

## 30 秒安装

插件模式会自动跟随更新；`npx skills` 会拷贝可编辑文件到项目中。每个 Agent 选一种方式即可，避免同一技能出现两份。

<details>
<summary><strong>Claude Code</strong></summary>

```bash
claude plugin marketplace add chujianyun/llm-wiki-knowledge
claude plugin install llm-wiki-knowledge@llm-wiki-knowledge
```

</details>

<details>
<summary><strong>Codex</strong></summary>

```bash
codex plugin marketplace add chujianyun/llm-wiki-knowledge
codex plugin add llm-wiki-knowledge@llm-wiki-knowledge
```

</details>

<details>
<summary><strong>GitHub Copilot</strong>（CLI 与 VS Code）</summary>

```bash
copilot plugin marketplace add chujianyun/llm-wiki-knowledge
copilot plugin install llm-wiki-knowledge@llm-wiki-knowledge
```

</details>

<details>
<summary><strong>通用安装 / 可编辑副本</strong>（Cursor、Windsurf、OpenCode、Amp 等）</summary>

```bash
npx skills@latest add chujianyun/llm-wiki-knowledge
```

</details>

<details>
<summary><strong>手动克隆并本地软链</strong></summary>

```bash
git clone https://github.com/chujianyun/llm-wiki-knowledge.git
cd llm-wiki-knowledge
./scripts/link-skills.sh
```

脚本会将 `skills/*` 软链到 `~/.claude/skills` 与 `~/.agents/skills`（遇到已存在的非软链目录会跳过，不会强行覆盖）。

</details>

## 3 步上手

### 1. 运行 `/setup-llm-wiki`

在任意目标目录（空目录或已有资料目录）的 Agent 会话中运行：

```text
/setup-llm-wiki
```

向导会按 5 个阶段引导你完成配置（每项均给出推荐默认值，一句话即可确认）：

1. **探测现场**：检查目标目录现状、已有 `AGENTS.md`/`CLAUDE.md`/`scripts/kb.py`/`.agents/skills/` 以及可选本机工具（`rg`、`yt-dlp`、`ffmpeg`、`mlx-whisper`/`faster-whisper`、`uv`）。
2. **分节确认**：
   - 目标目录与知识库标题
   - Agent 入口文件（`AGENTS.md` / `CLAUDE.md` / 两者都要 / 手动）
   - 打包哪些配套处理技能到 `.agents/skills/`（默认全选 5 个；也可只选子集或跳过）
   - 偏好设置：Git 自动同步（默认**关**）、代理策略（默认 `auto`）、专属术语词典 `docs/agents/custom-dictionary.md`
3. **预演确认**：先执行 `init_llm_wiki.py --dry-run`，展示将要创建的文件、打包技能与入口块草稿，确认后再落盘。
4. **落盘与校验**：写入骨架、复制配套技能到 `.agents/skills/`、安装纯 Python 标准库 `scripts/kb.py` 并运行 `rebuild` / `lint` / `stats`。
5. **交付**：输出就绪清单、缺失可选依赖的安装提示与下一步指令。

也可以直接调用底层脚本（Python 3.9+ 标准库，零第三方依赖）：

```bash
python3 skills/setup-llm-wiki/scripts/init_llm_wiki.py "/path/to/my-vault" \
  --title "My Research Wiki" \
  --agent both \
  --dry-run
```

### 2. 初始化后的知识库结构

```text
my-vault/
├── .agents/skills/                 # 随库打包的处理技能（默认全部 5 个，自包含可迁移）
│   ├── wiki-maintain/
│   ├── video-downloader/
│   ├── local-audio-transcriber/
│   ├── subtitle-proofreader/
│   └── image-ocr/
├── docs/agents/
│   ├── wiki-config.md              # 技能路径、媒体目录、代理与 Git 同步策略
│   └── custom-dictionary.md        # 专属术语词典（供 subtitle-proofreader 自动叠加）
├── AGENTS.md / CLAUDE.md           # 幂等维护入口（含 <!-- setup-llm-wiki:entry:v1 -->）
├── KNOWLEDGE_WORKFLOW.md           # 分层、多模态流水线、双链、标签与检查协议
├── scripts/kb.py                   # 纯标准库索引重建、Lint 与统计工具
├── raw/                            # 原始材料（保持只读，不原地插入双链）
├── wiki/
│   ├── index.md                    # 人工精选入口
│   ├── overview.md                 # 范围、优势、薄弱点与优先级
│   ├── log.md                      # 追加式维护日志
│   ├── sources/ topics/ entities/ analyses/ decisions/
│   └── indexes/                    # raw-status.md + 4 份 kb.py 自动生成索引
├── index/home.md                   # 面向人的首页（可直接用 Obsidian 打开）
├── outputs/                        # 交付物
└── assets/                         # 本地附件与图片
```

### 3. 直接开始丢资料

初始化完成后，直接向 Agent 投喂素材即可自动走完流水线：

> 把这个视频链接 / 本地录音 / 截图 / 文章按 `KNOWLEDGE_WORKFLOW.md` 入库，建立来源页并更新相关主题，最后用一个带出处的问题验证并跑一遍 `kb.py lint`。

## 自动处理流水线

```text
1. 输入素材 → 自动处理（.agents/skills/）
   ├── 视频 / 音频链接
   │     └─ video-downloader
   │          ├── 已有原生字幕 ──▶ subtitle-proofreader
   │          └── 字幕缺失/为空 ──▶ local-audio-transcriber ──▶ subtitle-proofreader
   ├── 本地音视频文件
   │     └─ local-audio-transcriber ──▶ subtitle-proofreader
   ├── 图片 / 截图 / 扫描 PDF
   │     └─ image-ocr（RapidOCR / PaddleOCR + 模型视觉兜底）
   └── 文章 / 论文 / Markdown
         └─ 直接保留原件

2. 归档与编译（wiki-maintain）
   └─ 写入 raw/（保留原件与提取稿）
        └─ 编译更新 wiki/（sources · topics · entities · analyses · decisions）
             └─ 运行 scripts/kb.py rebuild / lint / stats
```

## 技能参考（Reference）

沿用 [mattpocock/skills](https://github.com/mattpocock/skills) 的调用边界划分：

- **User-invoked**：同时设置 `disable-model-invocation: true` 与 `policy.allow_implicit_invocation: false`，仅由人类显式触发，避免日常对话误触发。
- **Model-invoked**：既可手动调用，也可由 Agent 在入库/问答/巡检时自动调度。

### User-invoked

- **[setup-llm-wiki](./skills/setup-llm-wiki/SKILL.md)**：交互式初始化 LLM Wiki 知识库，安装 `scripts/kb.py`、写入 `docs/agents/wiki-config.md` 与 `docs/agents/custom-dictionary.md`，并将配套处理技能打包进目标库的 `.agents/skills/`。

### Model-invoked

- **[wiki-maintain](./skills/wiki-maintain/SKILL.md)**：日常维护 Skill。负责多模态素材自动分流、编译来源页与主题/分析页、带出处问答回流和健康巡检；未初始化时引导先运行 `/setup-llm-wiki`。
- **[video-downloader](./skills/video-downloader/SKILL.md)**：下载 YouTube、Bilibili、抖音、小红书、X/Twitter 视频及钉钉直播回放，尽量同步抓取字幕，支持环境变量 `VIDEO_DOWNLOADER_OUTPUT_DIR` 和本地代理自动检测。
- **[local-audio-transcriber](./skills/local-audio-transcriber/SKILL.md)**：本地离线音视频转文字。Apple Silicon 优先 MLX + `whisper-large-v3-turbo-q4`（禁止静默回退 CPU），其他平台使用 `faster-whisper`，支持 `txt/md/json/srt/vtt`。
- **[subtitle-proofreader](./skills/subtitle-proofreader/SKILL.md)**：SRT/VTT 字幕与逐字稿分批校对，内置时间轴与时长完整性校验脚本，不修改原文件；词库按“对话内联 > `docs/agents/custom-dictionary.md` > 内置通用词典”合并。
- **[image-ocr](./skills/image-ocr/SKILL.md)**：离线 OCR 识别图片、截图与扫描 PDF；普通图片用 RapidOCR，复杂版面用 PaddleOCR，低置信度时按 `needs_vision_fallback` 交给模型视觉兜底。

## 系统依赖（按需）

| 能力 | 依赖 | 是否必需 |
| --- | --- | --- |
| 初始化知识库、`kb.py rebuild/lint/stats`、打包技能 | Python 3.9+ 标准库 | 必需 |
| 高效全文检索 | `ripgrep`（`rg`） | 推荐（无则退回普通文件搜索） |
| 在线视频与字幕下载 | `yt-dlp`（钉钉回放另需 `ffmpeg`、`ffprobe`） | 按需 |
| 本地离线语音转写 | Apple Silicon：`mlx-whisper`；其他平台：`faster-whisper` + `ffmpeg` | 按需 |
| 字幕校对与完整性校验 | Python 3.9+ 标准库 | 随库可用 |
| 图片/扫描 PDF OCR | `uv` + `rapidocr` / `onnxruntime`（复杂版面需 PaddleOCR） | 按需 |

## 仓库校验与开发

```bash
python3 scripts/check_skills.py
python3 -m unittest discover -s skills/setup-llm-wiki/tests -v
python3 -m unittest discover -s skills/video-downloader/tests -v
claude plugin validate . --strict
```

## License

[MIT](./LICENSE)
