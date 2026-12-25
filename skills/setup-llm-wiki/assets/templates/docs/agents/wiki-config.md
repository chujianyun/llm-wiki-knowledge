# {{VAULT_TITLE}} — LLM Wiki Config

由 `/setup-llm-wiki` 于 {{DATE}} 生成；后续可直接编辑本文件，无需重新初始化。

## 基础路径

- 知识库名称：{{VAULT_TITLE}}
- 本地处理技能目录：`{{SKILLS_DIR}}`
- 媒体临时/下载目录：`{{MEDIA_OUTPUT_DIR}}`（可通过环境变量 `VIDEO_DOWNLOADER_OUTPUT_DIR` 覆盖）
- 自定义术语词典：`docs/agents/custom-dictionary.md`（供 `subtitle-proofreader` 自动加载，优先级高于内置词典）

## 已打包处理技能

{{BUNDLED_SKILLS_LIST}}

## 工作流偏好

- Git 自动同步：{{GIT_SYNC_POLICY}}
- 代理策略：{{PROXY_POLICY}}
- 原始材料策略：保留 `raw/` 原件语义，不原地改写原件插入双链。
- 依赖策略：缺失 `yt-dlp`、`ffmpeg`、`mlx-whisper`、`faster-whisper` 或 RapidOCR 时只提示缺项与安装命令，不静默安装系统依赖或调用付费云服务。
