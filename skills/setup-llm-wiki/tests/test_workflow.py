"""Behavioral regression tests; all generated vaults live in temporary directories."""

from datetime import date
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

SKILL = Path(__file__).resolve().parent.parent
INITIALIZER = SKILL / 'scripts/init_llm_wiki.py'
EXPECTED_BUNDLED = (
    'wiki-maintain',
    'video-downloader',
    'local-audio-transcriber',
    'subtitle-proofreader',
    'image-ocr',
)


def snapshot(root):
    return {
        p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in root.rglob('*')
        if p.is_file() and not p.is_symlink()
    }


def note(title, kind, body, source=None):
    text = (
        '---\ntitle: ' + json.dumps(title, ensure_ascii=False)
        + '\ntype: ' + kind + '\nstatus: current\nupdated: ' + date.today().isoformat()
        + '\ntags:\n  - evidence\nsummary: "A reusable, source-backed explanation."\n'
    )
    if source:
        text += 'source:\n  - ' + json.dumps('[[' + source + ']]') + '\n'
    return text + '---\n\n# ' + title + '\n\n' + body + '\n'


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix='llm-wiki-test-')
        self.base = Path(self.temporary.name)
        self.vault = self.base / '中文 knowledge with spaces'

    def tearDown(self):
        self.temporary.cleanup()

    def initialize(self, *args, expected=0):
        result = subprocess.run(
            [sys.executable, str(INITIALIZER), str(self.vault), *args],
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
        return result

    def tool(self, command, expected=0):
        result = subprocess.run(
            [sys.executable, str(self.vault / 'scripts/kb.py'), command],
            cwd=self.base,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
        return result

    def fixture(self):
        self.initialize('--no-bundle-skills')
        (self.vault / 'raw/articles').mkdir()
        (self.vault / 'raw/articles/design.md').write_text(
            '# Test source\nOriginal records stay in raw; derived explanations belong in wiki.\n',
            encoding='utf-8',
        )
        (self.vault / 'wiki/sources/design.md').write_text(
            note(
                'Design source',
                'source',
                'Evidence: [[raw/articles/design.md]]. Extends [[wiki/topics/design]].',
                'raw/articles/design.md',
            ),
            encoding='utf-8',
        )
        (self.vault / 'wiki/topics/design.md').write_text(
            note(
                'Design topic',
                'topic',
                'Keep original evidence and derived explanations separate. See [[wiki/sources/design]].\n'
                'Reusable comparison: [[wiki/analyses/design]].',
            ),
            encoding='utf-8',
        )
        (self.vault / 'wiki/analyses/design.md').write_text(
            note(
                'Reusable answer',
                'analysis',
                'Question: where should originals live? Answer: raw, so explanations remain traceable.\n'
                'Evidence: [[wiki/sources/design]]. Related: [[wiki/topics/design]].',
            ),
            encoding='utf-8',
        )
        with (self.vault / 'wiki/index.md').open('a', encoding='utf-8') as handle:
            handle.write('\n- [[wiki/topics/design]]\n')
        with (self.vault / 'wiki/log.md').open('a', encoding='utf-8') as handle:
            handle.write('\n## Test ingest and query\n- [[wiki/topics/design]]; answer [[wiki/analyses/design]].\n')
        return self.vault / 'raw/articles/design.md'

    def test_empty_vault_dry_run_bundles_all_and_repeat(self):
        dry = self.initialize('--dry-run')
        self.assertFalse(self.vault.exists())
        for name in EXPECTED_BUNDLED:
            self.assertIn('BUNDLE .agents/skills/' + name, dry.stdout)

        self.initialize('--title', '研发: "知识库"', '--agent', 'both')
        self.assertTrue((self.vault / 'AGENTS.md').is_file())
        self.assertTrue((self.vault / 'CLAUDE.md').is_file())
        self.assertTrue((self.vault / 'docs/agents/wiki-config.md').is_file())
        self.assertTrue((self.vault / 'docs/agents/custom-dictionary.md').is_file())
        self.assertFalse((self.vault / '.git').exists())
        for name in EXPECTED_BUNDLED:
            self.assertTrue((self.vault / '.agents/skills' / name / 'SKILL.md').is_file())

        lint = self.tool('lint')
        self.assertIn('Lint: 0 errors, 0 warnings', lint.stdout)
        before = snapshot(self.vault)
        repeat = self.initialize('--title', '研发: "知识库"', '--agent', 'both')
        for name in EXPECTED_BUNDLED:
            self.assertIn('PRESERVE .agents/skills/' + name, repeat.stdout)
        self.tool('rebuild')
        self.assertEqual(before, snapshot(self.vault))
        self.assertNotIn('{{', (self.vault / 'wiki/index.md').read_text(encoding='utf-8'))
        self.assertNotIn('{{', (self.vault / 'docs/agents/wiki-config.md').read_text(encoding='utf-8'))
        self.assertNotIn('{{', (self.vault / 'AGENTS.md').read_text(encoding='utf-8'))
        self.assertNotIn('{{', (self.vault / 'KNOWLEDGE_WORKFLOW.md').read_text(encoding='utf-8'))

    def test_no_bundle_and_selective_bundle(self):
        self.initialize('--no-bundle-skills')
        self.assertFalse((self.vault / '.agents/skills').exists())
        self.assertIn('未随库打包', (self.vault / 'docs/agents/wiki-config.md').read_text(encoding='utf-8'))
        self.tool('lint')

        with tempfile.TemporaryDirectory(dir=self.base) as other:
            self.vault = Path(other) / 'selective'
            self.initialize('--bundle-skills', 'video-downloader,subtitle-proofreader')
            bundled = sorted(p.name for p in (self.vault / '.agents/skills').iterdir())
            self.assertEqual(bundled, ['subtitle-proofreader', 'video-downloader'])
            self.tool('lint')

        with tempfile.TemporaryDirectory(dir=self.base) as other:
            self.vault = Path(other) / 'bad'
            self.initialize('--bundle-skills', 'does-not-exist', expected=2)
            self.assertFalse(self.vault.exists())

    def test_preserve_and_update_bundled_skills_and_symlink_safety(self):
        self.initialize('--bundle-skills', 'video-downloader')
        marker = self.vault / '.agents/skills/video-downloader/LOCAL_NOTE.txt'
        marker.write_text('user note\n', encoding='utf-8')
        self.initialize('--bundle-skills', 'video-downloader')
        self.assertTrue(marker.is_file())
        self.initialize('--bundle-skills', 'video-downloader', '--update-bundled-skills')
        self.assertFalse(marker.exists())

        with tempfile.TemporaryDirectory(dir=self.base) as other:
            self.vault = Path(other) / 'symlink-skills'
            self.vault.mkdir()
            external = Path(other) / 'outside'
            external.mkdir()
            (external / 'keep.txt').write_text('keep\n', encoding='utf-8')
            (self.vault / '.agents').mkdir()
            (self.vault / '.agents/skills').symlink_to(external, target_is_directory=True)
            before = snapshot(external)
            self.initialize('--dry-run', expected=2)
            self.initialize(expected=2)
            self.assertEqual(before, snapshot(external))
            self.assertFalse((self.vault / 'raw').exists())

        with tempfile.TemporaryDirectory(dir=self.base) as other:
            self.vault = Path(other) / 'file-collision-skills'
            (self.vault / '.agents').mkdir(parents=True)
            (self.vault / '.agents/skills').write_text('blocker\n', encoding='utf-8')
            before = snapshot(self.vault)
            self.initialize('--dry-run', expected=2)
            self.initialize(expected=2)
            self.assertEqual(before, snapshot(self.vault))

    def test_existing_content_and_explicit_entry_append(self):
        self.vault.mkdir()
        original = '# Project rules\nKeep existing conventions.\n\n'
        (self.vault / 'AGENTS.md').write_text(original, encoding='utf-8')
        (self.vault / 'README.md').write_text('User README\n', encoding='utf-8')
        (self.vault / 'raw').mkdir()
        (self.vault / 'raw/evidence.md').write_text('User evidence\n', encoding='utf-8')
        before = snapshot(self.vault)
        first = self.initialize('--no-bundle-skills')
        self.assertIn('PENDING AGENTS.md', first.stdout)
        self.assertTrue(all(snapshot(self.vault)[p] == digest for p, digest in before.items()))
        self.assertFalse((self.vault / 'raw/.gitkeep').exists())
        self.initialize('--no-bundle-skills', '--link-existing-instructions')
        text = (self.vault / 'AGENTS.md').read_text(encoding='utf-8')
        self.assertTrue(text.startswith(original))
        self.assertEqual(text.count('setup-llm-wiki:entry:v1'), 1)
        self.initialize('--no-bundle-skills', '--link-existing-instructions')
        self.assertEqual(text, (self.vault / 'AGENTS.md').read_text(encoding='utf-8'))

    def test_legacy_entry_marker_is_respected(self):
        self.vault.mkdir()
        legacy = '# Rules\n\n<!-- llm-wiki-init:entry:v1 -->\n## LLM Wiki 维护入口\n'
        (self.vault / 'AGENTS.md').write_text(legacy, encoding='utf-8')
        self.initialize('--no-bundle-skills', '--link-existing-instructions')
        self.assertEqual(legacy, (self.vault / 'AGENTS.md').read_text(encoding='utf-8'))

    def test_git_sync_and_proxy_options(self):
        self.initialize('--no-bundle-skills', '--git-sync', '--proxy', 'http://127.0.0.1:7890', '--media-dir', './tmp-media')
        cfg = (self.vault / 'docs/agents/wiki-config.md').read_text(encoding='utf-8')
        self.assertIn('enabled', cfg)
        self.assertIn('http://127.0.0.1:7890', cfg)
        self.assertIn('./tmp-media', cfg)

    def test_path_conflicts_prevent_all_writes(self):
        for relative in ('wiki', 'wiki/index.md', 'wiki/indexes/tag-index.md', 'scripts'):
            with self.subTest(relative=relative), tempfile.TemporaryDirectory(dir=self.base) as other:
                self.vault = Path(other) / 'vault'
                conflict = self.vault / relative
                conflict.parent.mkdir(parents=True)
                if relative.endswith('.md'):
                    conflict.mkdir()  # A directory occupies a file path.
                else:
                    conflict.write_text('Keep me\n', encoding='utf-8')
                before = snapshot(self.vault)
                dirs = sorted(str(p.relative_to(self.vault)) for p in self.vault.rglob('*'))
                self.initialize('--dry-run', expected=2)
                self.initialize(expected=2)
                self.assertEqual(before, snapshot(self.vault))
                self.assertEqual(dirs, sorted(str(p.relative_to(self.vault)) for p in self.vault.rglob('*')))

    def test_unowned_index_and_script_are_preserved(self):
        for relative in ('wiki/indexes/wiki-catalog.md', 'scripts/kb.py'):
            with self.subTest(relative=relative), tempfile.TemporaryDirectory(dir=self.base) as other:
                self.vault = Path(other) / 'vault'
                path = self.vault / relative
                path.parent.mkdir(parents=True)
                path.write_text('Existing custom content\n', encoding='utf-8')
                before = snapshot(self.vault)
                self.initialize('--dry-run', expected=2)
                self.initialize(expected=2)
                self.assertEqual(before, snapshot(self.vault))

    def test_managed_symlinks_do_not_write_outside_vault(self):
        self.vault.mkdir()
        external = self.base / 'outside'
        external.mkdir()
        (external / 'keep.md').write_text('untouched', encoding='utf-8')
        (self.vault / 'wiki').symlink_to(external, target_is_directory=True)
        before = snapshot(external)
        self.initialize('--dry-run', expected=2)
        self.initialize(expected=2)
        self.assertEqual(before, snapshot(external))
        self.assertFalse((self.vault / 'raw').exists())

    def test_source_navigation_query_and_writeback_fixture(self):
        source = self.fixture()
        before = source.read_bytes()
        self.tool('rebuild')
        self.tool('lint')
        inventory = (self.vault / 'wiki/indexes/raw-inventory.md').read_text(encoding='utf-8')
        self.assertIn('wiki/sources/design', inventory)
        catalog = (self.vault / 'wiki/indexes/wiki-catalog.md').read_text(encoding='utf-8')
        self.assertIn('wiki/analyses/design', catalog)
        self.assertIn('Keep original evidence', (self.vault / 'wiki/topics/design.md').read_text(encoding='utf-8'))
        self.assertEqual(before, source.read_bytes())
        self.assertIn('raw: 1 files', self.tool('stats').stdout)
        stable = snapshot(self.vault)
        self.tool('rebuild')
        self.assertEqual(stable, snapshot(self.vault))

    def test_root_markdown_link_and_flat_wiki_type_check(self):
        self.fixture()
        (self.vault / 'wiki/flat-topic.md').write_text(
            note('Flat topic', 'topic', 'See [[wiki/sources/flat]], [[wiki/sources/design]], and [[KNOWLEDGE_WORKFLOW]].'),
            encoding='utf-8',
        )
        (self.vault / 'raw/articles/flat.md').write_text('# Flat raw\n', encoding='utf-8')
        (self.vault / 'wiki/sources/flat.md').write_text(
            note('Flat source', 'source', 'Evidence: [[raw/articles/flat.md]]. Compiled: [[wiki/flat-topic]].',
                 'raw/articles/flat.md'),
            encoding='utf-8',
        )
        with (self.vault / 'wiki/index.md').open('a', encoding='utf-8') as handle:
            handle.write('\n- [[wiki/flat-topic]]\n')
        self.tool('rebuild')
        lint = self.tool('lint')
        self.assertIn('Lint: 0 errors, 0 warnings', lint.stdout)

    def test_stale_indexes_and_broken_links_fail(self):
        self.fixture()
        self.tool('rebuild')
        with (self.vault / 'wiki/topics/design.md').open('a', encoding='utf-8') as handle:
            handle.write('\n[[wiki/topics/missing]]\n')
        result = self.tool('lint', expected=1)
        self.assertIn('broken wikilink', result.stdout)
        (self.vault / 'raw/new.md').write_text('New source', encoding='utf-8')
        self.assertIn('stale generated index', self.tool('lint', expected=1).stdout)

    def test_catalog_does_not_hide_orphans_or_missing_evidence(self):
        self.initialize('--no-bundle-skills')
        (self.vault / 'wiki/sources/orphan.md').write_text(note('Orphan', 'source', 'No evidence here.'), encoding='utf-8')
        self.tool('rebuild')
        result = self.tool('lint', expected=1)
        self.assertIn('unreachable from curated navigation', result.stdout)
        self.assertIn('retained raw evidence link', result.stdout)

    def test_ambiguous_links_fail_and_examples_are_ignored(self):
        self.fixture()
        (self.vault / 'wiki/entities/design.md').write_text(
            note('Design entity', 'entity', '[[wiki/sources/design]] and [[wiki/topics/design]]'),
            encoding='utf-8',
        )
        with (self.vault / 'wiki/topics/design.md').open('a', encoding='utf-8') as handle:
            handle.write('\n[[wiki/entities/design]]\n```md\n[[does-not-exist]]\n```\n'
                         '<!-- [[also-not-real]] -->\n')
        self.tool('rebuild')
        self.tool('lint')
        with (self.vault / 'wiki/topics/design.md').open('a', encoding='utf-8') as handle:
            handle.write('\n[[design]]\n')
        self.tool('rebuild')
        self.assertIn('ambiguous wikilink', self.tool('lint', expected=1).stdout)

    def test_stem_collision_with_extensionless_raw_file(self):
        self.fixture()
        (self.vault / 'raw/articles/notes').write_text('extensionless file', encoding='utf-8')
        (self.vault / 'raw/articles/notes.md').write_text('# markdown file\n', encoding='utf-8')
        self.tool('rebuild')
        inventory = (self.vault / 'wiki/indexes/raw-inventory.md').read_text(encoding='utf-8')
        self.assertIn('[[raw/articles/notes.md]]', inventory)
        self.assertIn('[[raw/articles/notes]]', inventory)
        self.tool('lint')

    def test_metadata_errors_are_reported(self):
        self.fixture()
        path = self.vault / 'wiki/topics/design.md'
        path.write_text(
            path.read_text(encoding='utf-8')
            .replace('  - evidence', '  - Evidence')
            .replace('updated: ' + date.today().isoformat(), 'updated: 2026-02-30'),
            encoding='utf-8',
        )
        self.tool('rebuild')
        result = self.tool('lint', expected=1)
        self.assertIn('invalid updated date', result.stdout)
        self.assertIn('lowercase kebab-case', result.stdout)
        path.write_text(
            path.read_text(encoding='utf-8').replace(
                'summary: "A reusable, source-backed explanation."',
                'summary: >\n  Multiline summary',
            ),
            encoding='utf-8',
        )
        self.assertIn('unsupported', self.tool('lint', expected=1).stdout)

    def test_manual_entry_and_file_target(self):
        self.initialize('--agent', 'manual', '--no-bundle-skills')
        self.assertFalse((self.vault / 'AGENTS.md').exists())
        self.assertFalse((self.vault / 'CLAUDE.md').exists())
        self.tool('lint')
        self.vault = self.base / 'ordinary-file'
        self.vault.write_text('preserve', encoding='utf-8')
        self.initialize('--dry-run', expected=2)
        self.assertEqual(self.vault.read_text(encoding='utf-8'), 'preserve')

    def test_rebuild_refuses_ownership_conflict_before_any_update(self):
        self.initialize('--no-bundle-skills')
        (self.vault / 'wiki/indexes/output-status.md').write_text('Custom user index\n', encoding='utf-8')
        (self.vault / 'raw/new.md').write_text('New source\n', encoding='utf-8')
        before = snapshot(self.vault)
        self.tool('rebuild', expected=2)
        self.assertEqual(before, snapshot(self.vault))

    def test_parent_file_conflict_is_detected_in_preflight(self):
        blocker = self.base / 'parent-file'
        blocker.write_text('preserve', encoding='utf-8')
        self.vault = blocker / 'vault'
        self.initialize('--dry-run', expected=2)
        self.assertEqual(blocker.read_text(encoding='utf-8'), 'preserve')

    def test_skill_can_run_after_relocation_without_repository(self):
        relocated = self.base / 'standalone-skill'
        shutil.copytree(SKILL, relocated, ignore=shutil.ignore_patterns('__pycache__'))
        result = subprocess.run(
            [sys.executable, str(relocated / 'scripts/init_llm_wiki.py'), str(self.vault)],
            cwd=self.base,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('PENDING companion skills not found', result.stdout)
        self.tool('lint')


if __name__ == '__main__':
    unittest.main()
