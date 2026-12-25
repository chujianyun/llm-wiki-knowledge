# Repository Guidelines

This repository ships a flat collection of Agent Skills under `skills/` plus Claude Code / Codex plugin manifests under `.claude-plugin/`.

## Skill Invocation Model

Every `SKILL.md` under `skills/<name>/` falls into one of two categories:

- **User-invoked** (`setup-llm-wiki`): set `disable-model-invocation: true` in `SKILL.md` frontmatter and `policy.allow_implicit_invocation: false` in `agents/openai.yaml`. Reachable only when the human invokes it explicitly.
- **Model-invoked** (`wiki-maintain`, `video-downloader`, `local-audio-transcriber`, `subtitle-proofreader`, `image-ocr`): omit `disable-model-invocation` and keep `policy.allow_implicit_invocation: true` in `agents/openai.yaml`. Reachable automatically by the model or explicitly by the user.

Express operative skill-to-skill calls as `Call the Skill tool with "<skill-name>"` so skills remain harness-neutral. Do not use cross-folder `../other-skill/...` imports.

## Invariants

- `skills/` stays flat (one level: `skills/<skill-name>/SKILL.md`) so plugin manifests, `npx skills`, and `setup-llm-wiki`'s sibling bundling all resolve uniformly.
- `.claude-plugin/plugin.json`'s `skills` array must list every directory under `skills/`, and its `version` must match `.claude-plugin/marketplace.json`.
- Keep all skills portable and free of personal paths, private names, tokens, or company-specific domains.
- `setup-llm-wiki` and its bundled `kb.py` must remain Python 3.9+ standard library only.

## Verification

Run before committing changes:

```bash
python3 scripts/check_skills.py
python3 -m unittest discover -s skills/setup-llm-wiki/tests -v
python3 -m unittest discover -s skills/video-downloader/tests -v
claude plugin validate . --strict
```

To link skills locally for development, run `./scripts/link-skills.sh` (it creates symlinks in `~/.claude/skills` and `~/.agents/skills` without overwriting non-symlink directories).
