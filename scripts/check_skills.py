#!/usr/bin/env python3
"""Validate SKILL.md frontmatter, openai.yaml parity, plugin manifests, and path hygiene.

Python 3.9+, standard library only.
"""

import json
from pathlib import Path
import re
import sys


REPO_ROOT = Path(__file__).resolve().parent.parent
SKILLS_DIR = REPO_ROOT / "skills"
IGNORED_DIRS = {".git", "__pycache__", ".pytest_cache", "node_modules"}
HYGIENE_PATTERNS = (
    ("hardcoded macOS user path", re.compile(r"/Users/[A-Za-z0-9._-]+/")),
    ("hardcoded personal video path", re.compile(r"Documents/working/video")),
)


def parse_simple_frontmatter(text):
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return None, "missing opening --- frontmatter delimiter"
    try:
        end = next(i for i in range(1, len(lines)) if lines[i].strip() == "---")
    except StopIteration:
        return None, "missing closing --- frontmatter delimiter"
    data = {}
    for line in lines[1:end]:
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if line[0].isspace():
            continue
        if ":" not in line:
            return None, f"invalid frontmatter line: {line!r}"
        key, raw_val = line.split(":", 1)
        key = key.strip()
        val = raw_val.strip()
        if key in data:
            return None, f"duplicate frontmatter key: {key}"
        if val.startswith('"'):
            try:
                val = json.loads(val)
            except json.JSONDecodeError as exc:
                return None, f"invalid double-quoted value for {key}: {exc}"
        elif val.startswith("'"):
            if not val.endswith("'") or len(val) < 2:
                return None, f"unterminated single-quoted value for {key}"
            val = val[1:-1].replace("''", "'")
        elif val.lower() == "true":
            val = True
        elif val.lower() == "false":
            val = False
        elif ": " in val:
            return None, f"unquoted value contains ': ' for {key}"
        data[key] = val
    return data, None


def parse_openai_yaml(path):
    text = path.read_text(encoding="utf-8")
    result = {
        "display_name": None,
        "short_description": None,
        "allow_implicit_invocation": None,
    }
    section = None
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if not line[0].isspace() and stripped.endswith(":"):
            section = stripped[:-1].strip()
            continue
        if ":" not in stripped:
            continue
        key, raw_val = stripped.split(":", 1)
        key = key.strip()
        val = raw_val.strip()
        if val.startswith('"') and val.endswith('"') and len(val) >= 2:
            val = json.loads(val)
        elif val.lower() == "true":
            val = True
        elif val.lower() == "false":
            val = False
        if section == "interface" and key in ("display_name", "short_description"):
            result[key] = val
        elif section == "policy" and key == "allow_implicit_invocation":
            result[key] = val
    return result


def iter_text_files(root):
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.is_symlink():
            continue
        rel = path.relative_to(root)
        if any(part in IGNORED_DIRS for part in rel.parts):
            continue
        if rel.as_posix() == "scripts/check_skills.py":
            continue
        yield path, rel


def main():
    errors = []

    if not SKILLS_DIR.is_dir():
        print("ERROR missing skills/ directory")
        return 1

    skill_dirs = sorted(p for p in SKILLS_DIR.iterdir() if p.is_dir() and not p.name.startswith("."))
    if not skill_dirs:
        errors.append("No skill directories found under skills/")

    for skill_dir in skill_dirs:
        skill_name = skill_dir.name
        skill_md = skill_dir / "SKILL.md"
        if not skill_md.is_file():
            errors.append(f"skills/{skill_name}: missing SKILL.md")
            continue
        data, err = parse_simple_frontmatter(skill_md.read_text(encoding="utf-8"))
        if err:
            errors.append(f"skills/{skill_name}/SKILL.md: {err}")
            continue
        if data.get("name") != skill_name:
            errors.append(f"skills/{skill_name}/SKILL.md: name {data.get('name')!r} != folder {skill_name!r}")
        desc = data.get("description")
        if not isinstance(desc, str) or not desc.strip():
            errors.append(f"skills/{skill_name}/SKILL.md: missing or empty description")

        user_invoked = data.get("disable-model-invocation") is True
        openai_yaml = skill_dir / "agents/openai.yaml"
        if not openai_yaml.is_file():
            errors.append(f"skills/{skill_name}: missing agents/openai.yaml")
            continue
        meta = parse_openai_yaml(openai_yaml)
        for field in ("display_name", "short_description"):
            if not isinstance(meta[field], str) or not meta[field].strip():
                errors.append(f"skills/{skill_name}/agents/openai.yaml: missing interface.{field}")
        allow_implicit = meta["allow_implicit_invocation"]
        if user_invoked and allow_implicit is not False:
            errors.append(
                f"skills/{skill_name}: disable-model-invocation is true, "
                "so agents/openai.yaml must set policy.allow_implicit_invocation: false"
            )
        if not user_invoked and allow_implicit is False:
            errors.append(
                f"skills/{skill_name}: agents/openai.yaml sets allow_implicit_invocation: false, "
                "so SKILL.md must set disable-model-invocation: true"
            )

    plugin_path = REPO_ROOT / ".claude-plugin/plugin.json"
    market_path = REPO_ROOT / ".claude-plugin/marketplace.json"
    try:
        plugin = json.loads(plugin_path.read_text(encoding="utf-8"))
    except Exception as exc:
        errors.append(f".claude-plugin/plugin.json: failed to parse JSON: {exc}")
        plugin = {}
    try:
        market = json.loads(market_path.read_text(encoding="utf-8"))
    except Exception as exc:
        errors.append(f".claude-plugin/marketplace.json: failed to parse JSON: {exc}")
        market = {}

    expected_skill_entries = sorted(f"./skills/{p.name}" for p in skill_dirs)
    actual_skill_entries = sorted(plugin.get("skills", []))
    if actual_skill_entries != expected_skill_entries:
        errors.append(
            f".claude-plugin/plugin.json skills mismatch:\n"
            f"  expected: {expected_skill_entries}\n"
            f"  actual:   {actual_skill_entries}"
        )

    plugins = market.get("plugins", [])
    if not isinstance(plugins, list) or len(plugins) != 1 or plugins[0].get("name") != plugin.get("name"):
        errors.append(".claude-plugin/marketplace.json must declare a single plugin matching plugin.json name")
    elif plugins[0].get("version") != plugin.get("version"):
        errors.append(".claude-plugin/marketplace.json plugin version does not match plugin.json version")

    for path, rel in iter_text_files(REPO_ROOT):
        try:
            content = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        for label, pattern in HYGIENE_PATTERNS:
            for lineno, line in enumerate(content.splitlines(), start=1):
                if pattern.search(line):
                    errors.append(f"{rel.as_posix()}:{lineno}: {label}: {line.strip()}")

    if errors:
        for message in errors:
            print("ERROR " + message)
        print(f"\nCheck failed: {len(errors)} error(s).")
        return 1

    print(f"OK: {len(skill_dirs)} skills, plugin manifests, and hygiene checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
