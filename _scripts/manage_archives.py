"""Plan category archive maintenance; require explicit --apply for writes."""

import sys
sys.dont_write_bytecode = True

from pathlib import Path

from jekyll_utilities import (
    Change, apply_plan, build_category_permalink, check_directory, get_standard_parser,
    normalize_category_name, parse_sanitized_yaml, read_bytes, render_markdown, string_list,
)

CATEGORY_DIR = "_category_pages"
POSTS_DIR = "_posts"
BACKUP_DIR = "_tmpbkup/_category_pages"


def extract_all_categories(post_dir):
    categories = set()
    for path in sorted(check_directory(post_dir).glob("*.md")):
        try:
            metadata, _ = parse_sanitized_yaml(read_bytes(path).decode("utf-8"))
            categories.update(string_list(metadata.get("categories", []), "categories"))
        except Exception as exc:
            raise ValueError(f"Cannot establish category inventory from {path}: {exc}") from exc
    return sorted(categories)


def generate_category_filename(category):
    normalized = normalize_category_name(category)
    if not normalized:
        raise ValueError(f"Category has no safe filename: {category!r}")
    return f"{normalized}-archive.md"


def expected_front_matter(category):
    normalized = normalize_category_name(category)
    return {
        "layout": "archive",
        "title": f"{category} archive",
        "permalink": build_category_permalink(category),
        "category": normalized,
    }


def build_content(front_matter):
    return render_markdown(front_matter, "")


def archive_plan(fix=False, list_new=False):
    if fix and list_new:
        raise ValueError("--fix and --list-new cannot be combined")
    directory = check_directory(CATEGORY_DIR, required=False)
    found = extract_all_categories(POSTS_DIR)
    expected = {}
    for category in found:
        filename = generate_category_filename(category)
        if filename in expected and expected[filename].casefold() != category.casefold():
            raise ValueError(f"Category filename collision: {expected[filename]!r} and {category!r}")
        # Prefer a lowercase spelling if multiple case variants exist.
        if filename not in expected or category == category.lower():
            expected[filename] = category
    if fix and not expected:
        raise ValueError("Refusing archive cleanup with an empty category inventory")
    changes = []
    for filename, category in sorted(expected.items()):
        path = directory / filename
        required = expected_front_matter(category)
        if not path.exists() and not path.is_symlink():
            changes.append(Change(None, path, None, build_content(required).encode("utf-8")))
            continue
        if list_new:
            continue
        original = read_bytes(path)
        metadata, body = parse_sanitized_yaml(original.decode("utf-8"))
        if metadata.get("layout") != "archive":
            raise ValueError(f"Refusing to overwrite non-archive page: {path}")
        updated = dict(metadata)
        updated.update(required)
        if metadata != updated:
            changes.append(Change(path, path, original, render_markdown(updated, body).encode("utf-8")))
    if fix and directory.exists():
        for path in sorted(directory.glob("*-archive.md")):
            if path.name in expected:
                continue
            original = read_bytes(path)
            metadata, body = parse_sanitized_yaml(original.decode("utf-8"))
            category = metadata.get("category")
            # Delete only demonstrably generated pages; keep custom content and metadata.
            if (isinstance(category, str) and category and not body.strip()
                    and metadata == expected_front_matter(category)
                    and path.name == generate_category_filename(category)):
                changes.append(Change(path, None, original, None))
            else:
                print(f"[notice] retained custom or unrecognized archive: {path}", file=sys.stderr)
    return found, changes


def main():
    parser = get_standard_parser("Maintain category archives (read-only by default)")
    args = parser.parse_args()
    if args.search is not None or (args.list_new and (args.apply or args.fix)):
        parser.error("--list-new is read-only and cannot be combined with --apply or --fix; --search is unsupported")
    try:
        found, changes = archive_plan(fix=args.fix, list_new=args.list_new)
        if args.verbose and not args.quiet:
            print(f"[info] {len(found)} unique categories")
        for item in changes:
            if not args.quiet:
                print(f"[{'apply' if args.apply else 'dry-run'}] {item.describe()}")
        if args.apply:
            backup = apply_plan(changes, BACKUP_DIR)
            if backup and not args.quiet:
                print(f"[backup] {backup}")
        if not args.quiet:
            print(f"[summary] {len(changes)} planned changes; mode={'apply' if args.apply else 'preview'}")
    except Exception as exc:
        print(f"[error] {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
