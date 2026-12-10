"""Shared, non-destructive Jekyll content helpers."""

import argparse
import json
import os
import re
import shutil
import stat
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace

import yaml


class StrictLoader(yaml.SafeLoader):
    """Reject duplicate mapping keys instead of silently losing metadata."""


def _mapping(loader, node):
    result = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=True)
        try:
            if key in result:
                raise ValueError(f"Duplicate YAML key: {key!r}")
            result[key] = loader.construct_object(value_node, deep=True)
        except TypeError as exc:
            raise ValueError("Unsupported YAML mapping key") from exc
    return result


StrictLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _mapping
)


def get_standard_parser(description="Process markdown files"):
    parser = argparse.ArgumentParser(description=description)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("-n", "--dry-run", action="store_true", help="Preview (default)")
    mode.add_argument("--apply", action="store_true", help="Explicitly enable writes")
    parser.add_argument("-q", "--quiet", action="store_true")
    parser.add_argument("-v", "--verbose", action="store_true")
    parser.add_argument("-f", "--fix", action="store_true", help="Plan obsolete archive removal")
    parser.add_argument("-s", "--search", type=str, help="Search keyword")
    parser.add_argument("-l", "--list-new", action="store_true", help="List new archives only")
    return parser


def parse_sanitized_yaml(raw: str):
    opening = re.match(r"\A---[ \t]*\r?\n", raw)
    if not opening:
        raise ValueError("Missing opening YAML front matter delimiter")
    closing = re.search(r"^---[ \t]*(?:\r?\n|\Z)", raw[opening.end():], re.MULTILINE)
    if not closing:
        raise ValueError("Missing closing YAML front matter delimiter")
    block = raw[opening.end():opening.end() + closing.start()]
    metadata = yaml.load(block, Loader=StrictLoader)
    if not isinstance(metadata, dict) or any(not isinstance(key, str) for key in metadata):
        raise ValueError("Front matter must be a YAML mapping with string keys")
    return metadata, raw[opening.end() + closing.end():]


def sanitize_filename(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def extract_front_matter_date(metadata: dict, fallback: str = "") -> str:
    if "date" in metadata:
        return str(metadata["date"])[:10]
    match = re.search(r"\d{4}-\d{2}-\d{2}", fallback)
    return match.group(0) if match else "1970-01-01"


def normalize_category_name(cat: str) -> str:
    cat = cat.lower()
    return {"c++": "cpp", "c#": "csharp"}.get(cat, sanitize_filename(cat))


def build_category_permalink(cat: str) -> str:
    return f"/{normalize_category_name(cat)}-archive.html"


def string_list(value, field):
    if isinstance(value, str):
        value = value.split()
    if not isinstance(value, list) or any(
        not isinstance(item, str) or not item.strip() for item in value
    ):
        raise ValueError(f"{field} must be a string or list of nonempty strings")
    return value


class _QuotedTitle(str):
    pass


class _Dumper(yaml.SafeDumper):
    pass


_Dumper.add_representer(
    _QuotedTitle,
    lambda dumper, value: dumper.represent_scalar("tag:yaml.org,2002:str", str(value), style='"'),
)


def render_markdown(metadata, content):
    values = dict(metadata)
    if isinstance(values.get("title"), str):
        values["title"] = _QuotedTitle(values["title"])
    block = yaml.dump(values, Dumper=_Dumper, sort_keys=False, allow_unicode=True)
    result = "---\n" + block + "---\n" + content
    actual, body = parse_sanitized_yaml(result)
    if actual != metadata or body != content:
        raise ValueError("YAML round-trip changed metadata or body")
    return result


def ensure_directory(path: str) -> None:
    os.makedirs(path, exist_ok=True)


def validate_json(content: str) -> bool:
    try:
        json.loads(content)
        return True
    except json.JSONDecodeError as exc:
        print(f"Invalid JSON: {exc}", file=sys.stderr)
        return False


def check_directory(path, required=True):
    path = Path(path)
    if path.is_symlink() or (path.exists() and not path.is_dir()):
        raise ValueError(f"Not a regular directory: {path}")
    if required and not path.is_dir():
        raise ValueError(f"Missing directory: {path}")
    return path


def read_bytes(path):
    path = Path(path)
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"Not a regular file: {path}")
    return path.read_bytes()


def atomic_write(path, data, create=False, mode=None):
    path = Path(path)
    check_directory(path.parent)
    if path.is_symlink():
        raise ValueError(f"Refusing symlink: {path}")
    if not create and mode is None:
        mode = stat.S_IMODE(path.stat().st_mode)
    fd, name = tempfile.mkstemp(prefix=".maintenance-", dir=path.parent)
    temporary = Path(name)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        temporary.chmod(mode if mode is not None else 0o644)
        if create:
            # link fails if the destination already exists (no overwrite).
            os.link(temporary, path)
        else:
            os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def write_markdown_file(path: str, post) -> None:
    target = Path(path)
    data = render_markdown(post.metadata, post.content or "").encode("utf-8")
    exists = target.exists() or target.is_symlink()
    if exists and read_bytes(target) == data:
        return
    atomic_write(target, data, create=not exists)


def write_file_if_changed(path: str, content: str, dry_run=True, quiet=False, caller_handles_message=False):
    path = Path(path)
    if path.suffix == ".json":
        json.loads(content)
    exists = path.exists() or path.is_symlink()
    old = read_bytes(path) if exists else None
    data = content.encode("utf-8")
    if old == data:
        return False, ""
    message = f"[dry-run] would write: {path}" if dry_run else f"[write] {path}"
    if not dry_run:
        atomic_write(path, data, create=not exists)
    if not quiet and not caller_handles_message:
        print(message)
    return True, message


def load_markdown_files_safe(directory):
    directory = check_directory(directory)
    for path in sorted(directory.glob("*.md")):
        metadata, content = parse_sanitized_yaml(read_bytes(path).decode("utf-8"))
        yield str(path), SimpleNamespace(metadata=metadata, content=content)


@dataclass(frozen=True)
class Change:
    source: Path | None
    target: Path | None
    original: bytes | None
    replacement: bytes | None

    def describe(self):
        if self.source is None:
            return f"create {self.target}"
        if self.target is None:
            return f"delete {self.source}"
        if self.source != self.target:
            return f"rename {self.source} -> {self.target}"
        return f"update {self.source}"


def apply_plan(changes, backup_dir):
    """Preflight all paths, back up all originals, then apply planned changes."""
    if not changes:
        return None
    sources = set()
    targets = set()
    for item in changes:
        if item.source is not None:
            if item.source in sources or read_bytes(item.source) != item.original:
                raise ValueError(f"Source changed or duplicated: {item.source}")
            sources.add(item.source)
        if item.target is not None:
            check_directory(item.target.parent, required=False)
            if item.target in targets:
                raise ValueError(f"Duplicate destination: {item.target}")
            targets.add(item.target)
            if item.target != item.source and (item.target.exists() or item.target.is_symlink()):
                raise ValueError(f"Destination already exists: {item.target}")
    backup_dir = Path(backup_dir)
    # Do not follow symlinks in the backup hierarchy.
    for parent in reversed([backup_dir, *backup_dir.parents]):
        check_directory(parent, required=False)
    backup = None
    if sources:
        backup_dir.mkdir(parents=True, exist_ok=True)
        backup = Path(tempfile.mkdtemp(prefix="run-", dir=backup_dir))
        for source in sorted(sources):
            shutil.copy2(source, backup / source.name)
    for item in changes:
        if item.target is None:
            item.source.unlink()
            continue
        item.target.parent.mkdir(parents=True, exist_ok=True)
        if item.source != item.target:
            mode = stat.S_IMODE(item.source.stat().st_mode) if item.source else None
            atomic_write(item.target, item.replacement, create=True, mode=mode)
            if item.source is not None:
                item.source.unlink()
        else:
            atomic_write(item.target, item.replacement)
    return backup
