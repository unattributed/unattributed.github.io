"""Validate posts without writing by default; apply explicit, reviewed repairs."""

import sys
sys.dont_write_bytecode = True

import re
from datetime import date
from pathlib import Path
from types import SimpleNamespace

from jekyll_utilities import (
    Change, apply_plan, check_directory, get_standard_parser, parse_sanitized_yaml,
    read_bytes, render_markdown, string_list,
)

POSTS_DIR = "_posts"
BACKUP_DIR = "_tmpbkup/_posts"
REQUIRED_KEYS = ["layout", "title", "date", "author", "categories", "tags"]


def normalize_front_matter(post):
    original = post.metadata
    fixed = dict(original)
    # Do not fabricate missing publication metadata or coerce arbitrary values.
    for key in REQUIRED_KEYS:
        if key not in original:
            raise ValueError(f"Missing required metadata: {key}")
    if not isinstance(original["title"], str) or not original["title"].strip():
        raise ValueError("title must be a nonempty string")
    fixed["title"] = original["title"].strip()
    for key in ("categories", "tags"):
        fixed[key] = [item.strip().lower() for item in string_list(original[key], key)]
    post.metadata = fixed
    return post


def get_date_from_metadata_or_mtime(post, path):
    """Historical API name; deliberately never derives publication dates from mtime."""
    value = str(post.metadata.get("date", ""))
    if not re.match(r"^\d{4}-\d{2}-\d{2}(?:$|[ T])", value):
        raise ValueError(f"Invalid publication date in {path}: {value!r}")
    return date.fromisoformat(value[:10]).isoformat()


def strip_existing_date_prefix(filename):
    return re.sub(r"^\d{4}-?\d{2}-?\d{2}-", "", filename)


def derive_new_filename(post, original_path):
    return f"{get_date_from_metadata_or_mtime(post, original_path)}-{strip_existing_date_prefix(Path(original_path).name)}"


def validate_and_fix_posts(dry_run=True, quiet=False, verbose=False, rename=False):
    directory = check_directory(POSTS_DIR)
    changes = []
    destinations = set()
    for path in sorted(directory.glob("*.md")):
        try:
            original = read_bytes(path)
            metadata, body = parse_sanitized_yaml(original.decode("utf-8"))
            post = normalize_front_matter(SimpleNamespace(metadata=metadata, content=body))
            suggested = path.with_name(derive_new_filename(post, path))
            if suggested != path and not rename and not quiet:
                print(f"[notice] filename retained: {path.name}; suggested: {suggested.name}")
            target = suggested if rename else path
            if target in destinations or (target != path and (target.exists() or target.is_symlink())):
                raise ValueError(f"Filename collision: {target}")
            destinations.add(target)
            replacement = original if metadata == post.metadata else render_markdown(post.metadata, body).encode("utf-8")
            if replacement != original or target != path:
                changes.append(Change(path, target, original, replacement))
            elif verbose and not quiet:
                print(f"[ok] {path}")
        except (ValueError, OSError, UnicodeError) as exc:
            raise ValueError(f"{path}: {exc}") from exc
    for item in changes:
        if not quiet:
            print(f"[{'dry-run' if dry_run else 'apply'}] {item.describe()}")
    if not dry_run:
        backup = apply_plan(changes, BACKUP_DIR)
        if backup and not quiet:
            print(f"[backup] {backup}")
    if not quiet:
        print(f"[summary] {len(changes)} planned changes; mode={'preview' if dry_run else 'apply'}")
    return changes


def main():
    parser = get_standard_parser("Validate post front matter (read-only by default)")
    parser.add_argument("--rename", action="store_true", help="Plan date-based filename changes; apply only with --apply")
    args = parser.parse_args()
    if args.fix or args.list_new or args.search is not None:
        parser.error("Archive and search options are not supported by this command")
    try:
        validate_and_fix_posts(dry_run=not args.apply, quiet=args.quiet, verbose=args.verbose, rename=args.rename)
    except Exception as exc:
        print(f"[error] {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
