#!/usr/bin/env python3
"""Initialize an additive local LLM Wiki and bundle companion skills. Python 3.9+, stdlib only."""

import argparse
from datetime import date
import json
from pathlib import Path, PurePosixPath
import runpy
import shutil
import sys


DIRECTORIES = (
    'raw', 'wiki', 'wiki/sources', 'wiki/topics', 'wiki/entities',
    'wiki/analyses', 'wiki/decisions', 'wiki/indexes', 'index',
    'docs', 'docs/agents', 'outputs', 'assets', 'scripts',
)
TEMPLATE_FILES = (
    'README.md', 'KNOWLEDGE_WORKFLOW.md', '.gitignore',
    'docs/agents/wiki-config.md', 'docs/agents/custom-dictionary.md',
    'wiki/index.md', 'wiki/overview.md', 'wiki/log.md',
    'wiki/indexes/raw-status.md', 'index/home.md',
)
EMPTY_DIRS = (
    'raw', 'wiki/sources', 'wiki/topics', 'wiki/entities',
    'wiki/analyses', 'wiki/decisions', 'outputs', 'assets',
)
DEFAULT_BUNDLE_SKILLS = (
    'wiki-maintain',
    'video-downloader',
    'local-audio-transcriber',
    'subtitle-proofreader',
    'image-ocr',
)
ENTRY_MARKER = '<!-- setup-llm-wiki:entry:v1 -->'
LEGACY_ENTRY_MARKER = '<!-- llm-wiki-init:entry:v1 -->'
COPY_IGNORE = shutil.ignore_patterns('__pycache__', '*.pyc', '.DS_Store', '.pytest_cache')


def normalize_skills_dir(value):
    raw = value.strip().replace('\\', '/')
    if not raw or any(ch in raw for ch in '\r\n'):
        raise ValueError('Invalid --skills-dir: ' + value)
    if raw.startswith('/'):
        raise ValueError('--skills-dir must be relative to the target vault: ' + value)
    pure = PurePosixPath(raw)
    if not pure.parts or any(part in ('..', '.') for part in pure.parts):
        raise ValueError('--skills-dir must stay inside the target vault without ".." or ".": ' + value)
    return pure.as_posix()


def resolve_bundle_skills(raw_spec, no_bundle, sibling_root):
    """Return (requested_skills, pending_notes)."""
    if no_bundle:
        return [], []
    spec = (raw_spec or 'auto').strip()
    if not spec or spec.lower() == 'none':
        return [], []
    if spec.lower() == 'auto':
        found, missing = [], []
        for name in DEFAULT_BUNDLE_SKILLS:
            candidate = sibling_root / name
            if (candidate / 'SKILL.md').is_file():
                found.append(name)
            else:
                missing.append(name)
        pending = []
        if missing:
            pending.append(
                'companion skills not found next to setup-llm-wiki (skipped in auto mode): '
                + ', '.join(missing)
            )
        return found, pending
    if spec.lower() == 'all':
        names = list(DEFAULT_BUNDLE_SKILLS)
    else:
        names = []
        for part in spec.split(','):
            name = part.strip()
            if not name:
                continue
            if '/' in name or '\\' in name or name in ('.', '..') or any(c in name for c in '\r\n'):
                raise ValueError('Invalid skill name in --bundle-skills: ' + name)
            if name not in names:
                names.append(name)
    for name in names:
        candidate = sibling_root / name
        if not (candidate / 'SKILL.md').is_file():
            raise ValueError('Requested skill not found next to setup-llm-wiki: ' + name)
    return names, []


def arguments():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('target', nargs='?', default='.')
    parser.add_argument('--title')
    parser.add_argument(
        '--agent',
        choices=('codex', 'claude', 'both', 'manual'),
        default='codex',
        help='Write AGENTS.md, CLAUDE.md, both, or manual entry instructions.',
    )
    parser.add_argument(
        '--link-existing-instructions',
        action='store_true',
        help='Append a marked workflow link to existing selected agent instruction files.',
    )
    parser.add_argument(
        '--bundle-skills',
        default='auto',
        help='Skills to copy into --skills-dir: auto (default), all, none, or comma-separated names.',
    )
    parser.add_argument(
        '--no-bundle-skills',
        action='store_true',
        help='Shortcut for --bundle-skills none.',
    )
    parser.add_argument(
        '--skills-dir',
        default='.agents/skills',
        help='Vault-relative destination directory for bundled skills (default: .agents/skills).',
    )
    parser.add_argument(
        '--update-bundled-skills',
        action='store_true',
        help='Replace existing bundled skill directories instead of preserving them.',
    )
    parser.add_argument(
        '--git-sync',
        action='store_true',
        help='Record Git auto-sync as enabled in docs/agents/wiki-config.md (default: disabled).',
    )
    parser.add_argument(
        '--proxy',
        default='auto',
        help='Record proxy policy in docs/agents/wiki-config.md (default: auto).',
    )
    parser.add_argument(
        '--media-dir',
        default='./downloads',
        help='Record default media download directory in docs/agents/wiki-config.md (default: ./downloads).',
    )
    parser.add_argument('--dry-run', action='store_true', help='Validate all planned paths; write nothing.')
    return parser.parse_args()


def render_template(text, replacements):
    for key, value in replacements.items():
        text = text.replace(key, value)
    return text


def main():
    args = arguments()
    target = Path(args.target).expanduser().resolve()
    skill = Path(__file__).resolve().parent.parent
    sibling_root = skill.parent
    templates = skill / 'assets/templates'
    tool = skill / 'assets/tools/kb.py'

    title = (args.title or target.name).strip() or target.name
    for label, value in (('Title', title), ('Proxy', args.proxy), ('Media dir', args.media_dir)):
        if any(character in value for character in '\r\n'):
            raise ValueError(label + ' must be a single line')

    skills_dir = normalize_skills_dir(args.skills_dir)
    bundle_names, pending = resolve_bundle_skills(args.bundle_skills, args.no_bundle_skills, sibling_root)

    today = date.today().isoformat()
    git_sync_policy = (
        'enabled（每次知识整理完成后，仅暂存本次相关改动并执行 git status → git add → git commit → git push；推送失败时报错而不盲目重试）'
        if args.git_sync
        else 'disabled（默认不自动执行 Git 初始化、提交或推送；按用户明确授权执行）'
    )
    if bundle_names:
        bundled_list = '\n'.join(f'- `{skills_dir}/{name}/`' for name in bundle_names)
        bundled_summary = '、'.join(f'`{name}`' for name in bundle_names)
    else:
        bundled_list = '- 未随库打包（依赖全局已安装技能，或后续手动补齐）'
        bundled_summary = '未随库打包（如全局已安装，可按需调用）'

    common_replacements = {
        '{{VAULT_TITLE_JSON}}': json.dumps(title, ensure_ascii=False),
        '{{VAULT_TITLE}}': title,
        '{{DATE}}': today,
        '{{SKILLS_DIR}}': skills_dir,
        '{{BUNDLED_SKILLS_LIST}}': bundled_list,
        '{{BUNDLED_SKILLS_SUMMARY}}': bundled_summary,
        '{{GIT_SYNC_POLICY}}': git_sync_policy,
        '{{PROXY_POLICY}}': args.proxy.strip() or 'auto',
        '{{MEDIA_OUTPUT_DIR}}': args.media_dir.strip() or './downloads',
    }
    entry_text = render_template((templates / 'AGENTS.md').read_text(encoding='utf-8'), common_replacements)
    entries = {
        'codex': ['AGENTS.md'],
        'claude': ['CLAUDE.md'],
        'both': ['AGENTS.md', 'CLAUDE.md'],
        'manual': [],
    }[args.agent]

    for ancestor in (target, *target.parents):
        if ancestor.exists() and not ancestor.is_dir():
            raise ValueError('Target or parent is not a directory: ' + str(ancestor))

    # Load the bundled implementation, never execute a pre-existing vault script.
    kb = runpy.run_path(str(tool))
    check_path = kb['check_path']
    for relative in DIRECTORIES:
        check_path(target, relative, directory=True)
    if bundle_names:
        check_path(target, skills_dir, directory=True)
    kb['preflight_outputs'](target)

    actions, skipped, bundle_actions = [], [], []
    for relative in TEMPLATE_FILES:
        template = templates / relative
        page_title = title + {
            'wiki/index.md': ' Wiki Index',
            'wiki/overview.md': ' Wiki Overview',
            'wiki/log.md': ' Wiki Log',
        }.get(relative, '')
        replacements = dict(common_replacements)
        replacements['{{PAGE_TITLE_JSON}}'] = json.dumps(page_title, ensure_ascii=False)
        text = render_template(template.read_text(encoding='utf-8'), replacements)
        path = check_path(target, relative)
        if path.exists():
            skipped.append(relative)
            if relative == 'KNOWLEDGE_WORKFLOW.md':
                pending.append('KNOWLEDGE_WORKFLOW.md: existing protocol retained; agent must review compatibility')
        else:
            actions.append(('CREATE', path, text))

    tool_destination = check_path(target, 'scripts/kb.py')
    tool_text = tool.read_text(encoding='utf-8')
    if tool_destination.exists():
        if tool_destination.read_text(encoding='utf-8') != tool_text:
            raise ValueError('Existing scripts/kb.py differs; review or migrate it before initialization (no overwrite).')
        skipped.append('scripts/kb.py')
    else:
        actions.append(('CREATE', tool_destination, tool_text))

    for relative in entries:
        path = check_path(target, relative)
        if not path.exists():
            actions.append(('CREATE', path, entry_text))
        else:
            original = path.read_text(encoding='utf-8')
            if ENTRY_MARKER in original or LEGACY_ENTRY_MARKER in original:
                skipped.append(relative)
            elif args.link_existing_instructions:
                actions.append(('APPEND', path, original.rstrip('\n') + '\n\n' + entry_text))
            else:
                pending.append(
                    relative + ': workflow link not installed; inspect existing rules, then use --link-existing-instructions'
                )

    for name in bundle_names:
        src = sibling_root / name
        rel = f'{skills_dir}/{name}'
        dst = check_path(target, rel, directory=True)
        if dst.exists():
            if args.update_bundled_skills:
                bundle_actions.append(('UPDATE', src, dst, rel))
            else:
                skipped.append(rel)
        else:
            bundle_actions.append(('BUNDLE', src, dst, rel))

    for relative in EMPTY_DIRS:
        directory = target / relative
        # Only empty directories get placeholders; reject even dangling symlinks.
        check_path(target, relative + '/.gitkeep')
        if not directory.exists() or not any(directory.iterdir()):
            actions.append(('CREATE', directory / '.gitkeep', ''))

    print(('[DRY RUN] ' if args.dry_run else '[INITIALIZE] ') + str(target))
    for operation, path, _ in actions:
        print(operation + ' ' + path.relative_to(target).as_posix())
    for operation, _, _, rel in bundle_actions:
        print(operation + ' ' + rel)
    for relative in kb['OUTPUTS']:
        print('REBUILD ' + relative)
    for relative in skipped:
        print('PRESERVE ' + relative)
    for message in pending:
        print('PENDING ' + message)
    if args.agent == 'manual':
        print('PENDING Ask your agent to read KNOWLEDGE_WORKFLOW.md explicitly; no automatic adapter installed.')
    if args.dry_run:
        print('Preflight passed; no files written.')
        return 0

    target.mkdir(parents=True, exist_ok=True)
    for relative in DIRECTORIES:
        (target / relative).mkdir(parents=True, exist_ok=True)
    if bundle_names:
        (target / skills_dir).mkdir(parents=True, exist_ok=True)

    for operation, path, text in actions:
        if operation == 'APPEND':
            # Check again so a concurrent edit cannot silently be replaced.
            original = path.read_text(encoding='utf-8')
            expected = original.rstrip('\n') + '\n\n' + entry_text
            if text != expected:
                raise ValueError('Instructions changed during initialization; retry after review: ' + path.name)
            with path.open('a', encoding='utf-8') as handle:
                handle.write(('' if original.endswith('\n\n') else '\n' if original.endswith('\n') else '\n\n') + entry_text)
        else:
            with path.open('x', encoding='utf-8') as handle:
                handle.write(text)

    for operation, src, dst, _ in bundle_actions:
        if operation == 'UPDATE' and dst.exists():
            shutil.rmtree(dst)
        shutil.copytree(src, dst, ignore=COPY_IGNORE)

    kb['rebuild'](target)
    print('Skeleton, maintenance tools, and selected skills ready. First ingest and semantic verification must be performed by the agent.')
    return 0


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except (OSError, ValueError) as error:
        print('ERROR ' + str(error), file=sys.stderr)
        raise SystemExit(2)
