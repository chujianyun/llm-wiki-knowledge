#!/usr/bin/env python3
"""Portable LLM Wiki indexes and lint. Python 3.9+, standard library only."""

import argparse
import ast
from collections import defaultdict, deque
from datetime import date
import json
import os
from pathlib import Path
import re
import tempfile
from urllib.parse import unquote, urlsplit


MARKER = "<!-- llm-wiki-init:generated:v1 -->"
OUTPUTS = {
    "wiki/indexes/raw-inventory.md": "原始资料清单",
    "wiki/indexes/wiki-catalog.md": "完整 Wiki 目录",
    "wiki/indexes/tag-index.md": "Wiki 标签索引",
    "wiki/indexes/output-status.md": "成果清单",
}
CONTENT_DIRS = ("raw", "wiki", "index", "outputs", "assets")
REQUIRED = ("title", "type", "status", "updated", "tags", "summary")
TYPES = {"source", "topic", "entity", "analysis", "decision", "index", "overview", "log"}
STATUSES = {"draft", "current", "needs-review", "stale", "archived"}


def check_path(root, relative, directory=False):
    """Reject symlinks and type conflicts, including intermediate components."""
    path = root / relative
    cursor = root
    for index, component in enumerate(Path(relative).parts):
        cursor = cursor / component
        if cursor.is_symlink():
            raise ValueError("Symlink in managed path: " + str(cursor))
        is_directory = directory or index < len(Path(relative).parts) - 1
        if cursor.exists() and cursor.is_dir() != is_directory:
            raise ValueError("Path type conflict: " + str(cursor))
    return path


def preflight_outputs(root):
    for relative in OUTPUTS:
        path = check_path(root, relative)
        if path.exists() and MARKER not in path.read_text(encoding="utf-8"):
            raise ValueError("Preserved unowned index; choose another path or explicitly migrate it: " + relative)


def files(root):
    result = []
    for directory in CONTENT_DIRS:
        base = root / directory
        if base.is_symlink() or not base.is_dir():
            continue
        for current, dirs, names in os.walk(base, followlinks=False):
            dirs[:] = sorted(d for d in dirs if not d.startswith(".") and not (Path(current) / d).is_symlink())
            for name in sorted(names):
                path = Path(current) / name
                if not name.startswith(".") and not path.is_symlink() and path.is_file():
                    result.append(path.relative_to(root).as_posix())
    return sorted(result)


def scalar(value):
    value = value.strip()
    if value.startswith('"'):
        parsed = json.loads(value)
        if not isinstance(parsed, str):
            raise ValueError("expected a string")
        return parsed
    if value.startswith("'"):
        if not value.endswith("'") or len(value) < 2:
            raise ValueError("unterminated quoted value")
        return value[1:-1].replace("''", "'")
    if value in ("|", ">", "|-", ">-") or value.startswith(("{", "[")):
        raise ValueError("use a one-line scalar or a block list; nested/multiline YAML is unsupported")
    return re.split(r"\s+#", value, maxsplit=1)[0].strip()


def inline_list(value):
    # A deliberately small frontmatter schema, not a general YAML parser.
    try:
        parsed = json.loads(value)
    except json.JSONDecodeError:
        try:
            parsed = ast.literal_eval(value)
        except (ValueError, SyntaxError):
            if not value.endswith("]") or any(c in value[1:-1] for c in "[]{}\"'"):
                raise ValueError("use a block list for complex values")
            parsed = [part.strip() for part in value[1:-1].split(",") if part.strip()]
    if not isinstance(parsed, list) or not all(isinstance(item, str) for item in parsed):
        raise ValueError("list values must be strings")
    return parsed


def metadata(text):
    lines = text.splitlines()
    if not lines or lines[0] != "---":
        return {}, ["missing frontmatter"]
    try:
        end = lines.index("---", 1)
    except ValueError:
        return {}, ["unterminated frontmatter"]
    data, errors, active = {}, [], None
    for line in lines[1:end]:
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        match = re.fullmatch(r"([A-Za-z][\w-]*):\s*(.*)", line)
        try:
            if match:
                key, value = match.groups()
                if key in data:
                    raise ValueError("duplicate key: " + key)
                active = key if not value else None
                data[key] = [] if not value else (inline_list(value) if value.startswith("[") else scalar(value))
            elif active and re.match(r"\s+-\s+", line):
                data[active].append(scalar(re.sub(r"^\s+-\s+", "", line)))
            else:
                raise ValueError("unsupported frontmatter line; use the documented flat schema")
        except (ValueError, json.JSONDecodeError) as error:
            errors.append(str(error))
    return data, errors


def prose(text):
    kept, fence = [], None
    for line in text.splitlines():
        match = re.match(r"^\s*(`{3,}|~{3,})", line)
        if match:
            token = match[1]
            if fence is None:
                fence = token
            elif token[0] == fence[0] and len(token) >= len(fence):
                fence = None
            continue
        if fence is None:
            kept.append(line)
    return re.sub(r"<!--.*?-->", "", "\n".join(kept), flags=re.S)


def link_targets(text):
    body = prose(text)
    wiki = [target.split("|", 1)[0].split("#", 1)[0].strip()
            for target in re.findall(r"\[\[([^\]]+)\]\]", body)]
    return [target for target in wiki if target]


def root_markdown_files(root):
    result = []
    for path in sorted(root.iterdir()):
        if not path.name.startswith(".") and not path.is_symlink() and path.is_file() and path.suffix == ".md":
            result.append(path.name)
    return result


def build_index(known):
    known_set = set(known)
    by_name = defaultdict(list)
    for path in known:
        by_name[Path(path).name].append(path)
    return known_set, by_name


def resolve(target, source, known, index=None):
    target = unquote(target)
    if urlsplit(target).scheme:
        return []
    known_set, by_name = index if index is not None else build_index(known)
    variants = [target, target + ".md"]
    if "/" in target:
        if target in known_set:
            return [target]
        if (target + ".md") in known_set:
            return [target + ".md"]
        for p in variants:
            local = os.path.normpath(str(Path(source).parent / p))
            if local in known_set:
                return [local]
        return []
    found = []
    for variant in variants:
        found.extend(by_name.get(variant, []))
    return sorted(set(found))


def cell(value):
    return re.sub(r"\s+", " ", str(value)).replace("|", "&#124;").strip()


def wikilink(path, label=None, known_set=None):
    if path.endswith(".md"):
        stem = path[:-3]
        target = path if (known_set and stem in known_set) else stem
    else:
        target = path
    if any(c in target for c in "[]|\n\r#"):
        # Obsidian reserves these characters; retain a readable literal path.
        return "`" + cell(path).replace("`", "&#96;") + "`"
    return "[[" + target + ("|" + cell(label).replace("]", "&#93;") if label else "") + "]]"


def page(title, body):
    today = date.today().isoformat()
    return ("---\ntitle: " + json.dumps(title, ensure_ascii=False)
            + "\ntype: index\nstatus: current\nupdated: " + today
            + "\ntags:\n  - index\nsummary: 自动生成的知识库导航与清单。\n---\n\n"
            + MARKER + "\n\n# " + title + "\n\n"
            + "运行 `python3 scripts/kb.py rebuild` 刷新；不要手改此页。\n\n" + body)


def generated_content(root):
    known = files(root)
    resolve_known = sorted(set(known) | set(root_markdown_files(root)))
    index = build_index(resolve_known)
    known_set = index[0]
    records = {}
    for relative in known:
        if relative.startswith("wiki/") and relative.endswith(".md") and relative not in OUTPUTS:
            text = (root / relative).read_text(encoding="utf-8")
            data, _ = metadata(text)
            records[relative] = (data, text)
    source_links = defaultdict(list)
    for relative, (data, text) in records.items():
        if data.get("type") == "source":
            for target in link_targets(text):
                for destination in resolve(target, relative, resolve_known, index):
                    if destination.startswith("raw/"):
                        source_links[destination].append(relative)
    raw = "| 文件 | 字节 | 来源页 |\n| --- | ---: | --- |\n"
    outputs = "| 文件 | 字节 |\n| --- | ---: |\n"
    for relative in known:
        if relative.startswith("raw/"):
            refs = "、".join(wikilink(p, known_set=known_set) for p in sorted(set(source_links[relative]))) or "尚无来源页引用"
            raw += f"| {wikilink(relative, known_set=known_set)} | {(root / relative).stat().st_size} | {refs} |\n"
        elif relative.startswith("outputs/"):
            outputs += f"| {wikilink(relative, known_set=known_set)} | {(root / relative).stat().st_size} |\n"
    raw += "\n来源页引用只代表已建立链接，不等于内容已核实或完成编译；语义进度维护在 [[wiki/indexes/raw-status]]。\n"
    catalog = "| 页面 | 类型 | 状态 | 更新 | 摘要 |\n| --- | --- | --- | --- | --- |\n"
    tags = defaultdict(list)
    for relative, (data, _) in sorted(records.items()):
        catalog += "| " + " | ".join([wikilink(relative, data.get("title", Path(relative).stem))]
                                       + [cell(data.get(key, "?")) for key in ("type", "status", "updated", "summary")]) + " |\n"
        if isinstance(data.get("tags"), list):
            for tag in set(data["tags"]):
                tags[tag].append(relative)
    catalog += "\n## 其他自动索引\n\n" + "\n".join("- " + wikilink(p) for p in OUTPUTS if not p.endswith("wiki-catalog.md")) + "\n"
    tag_body = "| 标签 | 页面数 | 页面 |\n| --- | ---: | --- |\n"
    for tag, paths in sorted(tags.items()):
        tag_body += f"| `{cell(tag)}` | {len(paths)} | " + "、".join(wikilink(p) for p in paths) + " |\n"
    tag_body += "\n只统计人工维护的 Wiki 页；标签使用小写 kebab-case，不自动修改用户标签。\n"
    return {relative: page(title, body)
            for (relative, title), body in zip(OUTPUTS.items(), [raw, catalog, tag_body, outputs])}


def rebuild(root):
    preflight_outputs(root)
    content = generated_content(root)
    changed = 0
    for relative, text in content.items():
        path = root / relative
        if path.exists() and path.read_text(encoding="utf-8") == text:
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as handle:
            temporary = Path(handle.name)
            try:
                handle.write(text)
                handle.close()
                os.replace(temporary, path)
            finally:
                temporary.unlink(missing_ok=True)
        changed += 1
    print(f"Indexes rebuilt: {changed} changed, {len(content) - changed} unchanged")


def lint(root):
    errors, warnings = [], []
    known = files(root)
    resolve_known = sorted(set(known) | set(root_markdown_files(root)))
    index = build_index(resolve_known)
    graph = defaultdict(set)
    records = {}
    for relative in ("wiki/index.md", "wiki/overview.md", "wiki/log.md", "index/home.md", "KNOWLEDGE_WORKFLOW.md"):
        if not (root / relative).is_file() or (root / relative).is_symlink():
            errors.append("Missing regular entry file: " + relative)
    for relative in known:
        if not relative.endswith(".md") or not relative.startswith(("wiki/", "index/")):
            continue
        text = (root / relative).read_text(encoding="utf-8")
        if relative.startswith("wiki/"):
            data, issues = metadata(text)
            errors.extend(relative + ": " + issue for issue in issues)
            records[relative] = (data, text)
            for key in REQUIRED:
                if not data.get(key):
                    errors.append(relative + ": missing " + key)
                elif key != "tags" and not isinstance(data[key], str):
                    errors.append(relative + ": " + key + " must be a scalar")
            if data.get("type") not in TYPES:
                errors.append(relative + ": invalid type")
            if data.get("status") not in STATUSES:
                errors.append(relative + ": invalid status")
            try:
                updated = str(data.get("updated", ""))
                if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", updated):
                    raise ValueError("expected YYYY-MM-DD")
                date.fromisoformat(updated)
            except ValueError:
                errors.append(relative + ": invalid updated date")
            tags = data.get("tags", [])
            if not isinstance(tags, list) or any(not re.fullmatch(r"[a-z0-9][a-z0-9-]*", str(tag)) for tag in tags):
                errors.append(relative + ": tags must be a list of lowercase kebab-case strings")
            if data.get("type") == "source":
                evidence = [dest for target in link_targets(text) for dest in resolve(target, relative, resolve_known, index)
                            if dest.startswith("raw/")]
                if not data.get("source") or not evidence:
                    errors.append(relative + ": source page needs source metadata and a retained raw evidence link")
        for target in link_targets(text):
            if urlsplit(target).scheme:
                warnings.append(relative + ": external wikilink is not checked: " + target)
                continue
            destinations = resolve(target, relative, resolve_known, index)
            if not destinations:
                errors.append(relative + ": broken wikilink [[" + target + "]]")
            elif len(destinations) > 1:
                errors.append(relative + ": ambiguous wikilink [[" + target + "]]")
            graph[relative].update(destinations)
    # Auto catalogs must not conceal pages disconnected from curated navigation.
    reachable, queue = set(), deque(["wiki/index.md", "index/home.md"])
    while queue:
        current = queue.popleft()
        if current in reachable or current in OUTPUTS:
            continue
        reachable.add(current)
        queue.extend(graph[current] - reachable)
    for relative, (data, text) in records.items():
        if relative not in OUTPUTS and data.get("type") not in ("index", "log", "overview"):
            if relative not in reachable:
                errors.append(relative + ": unreachable from curated navigation (generated catalogs excluded)")
            if data.get("type") in ("topic", "entity", "analysis", "decision"):
                if not any(dest.startswith(("raw/", "wiki/sources/")) for dest in graph[relative]):
                    warnings.append(relative + ": no direct evidence link; verify its source chain")
        if data.get("type") == "source" and not any(
            dest.startswith(("wiki/topics/", "wiki/entities/", "wiki/analyses/", "wiki/decisions/"))
            or records.get(dest, ({}, ""))[0].get("type") in ("topic", "entity", "analysis", "decision")
            for dest in graph[relative]
        ):
            warnings.append(relative + ": source has no compiled knowledge link yet")
    try:
        for relative, expected in generated_content(root).items():
            path = root / relative
            if not path.is_file() or path.is_symlink() or path.read_text(encoding="utf-8") != expected:
                errors.append(relative + ": missing or stale generated index; run rebuild")
    except (OSError, ValueError) as error:
        errors.append(str(error))
    for message in errors:
        print("ERROR " + message)
    for message in warnings:
        print("WARN " + message)
    print(f"Lint: {len(errors)} errors, {len(warnings)} warnings")
    return 1 if errors else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("rebuild", "lint", "stats"))
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent.parent)
    args = parser.parse_args()
    root = args.root.expanduser().resolve()
    try:
        if not root.is_dir():
            raise ValueError("Knowledge root is not a directory: " + str(root))
        if args.command == "rebuild":
            rebuild(root)
            return 0
        if args.command == "lint":
            return lint(root)
        known = files(root)
        for directory in CONTENT_DIRS:
            subset = [p for p in known if p.startswith(directory + "/")]
            print(f"{directory}: {len(subset)} files, {sum((root / p).stat().st_size for p in subset)} bytes")
        return 0
    except (OSError, ValueError) as error:
        print("ERROR " + str(error))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
