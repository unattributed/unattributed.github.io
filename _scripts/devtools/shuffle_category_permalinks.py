#!/usr/bin/env python3
"""Generate a synthetic archive inventory with two broken permalinks."""

import sys
sys.dont_write_bytecode = True

import random

from _fixture_support import create_fixture_tree, markdown, parser, post_metadata, report


def main():
    args = parser(__doc__).parse_args()
    categories = ["fixture-ai", "fixture-security", "fixture-tooling"]
    broken = set(random.Random(args.seed).sample(categories, 2))
    metadata = post_metadata()
    metadata["categories"] = categories
    files = {
        "archives/_posts/2026-01-01-fixture.md": markdown(metadata, "Synthetic body.\n"),
    }
    for category in categories:
        permalink = f"/{category}-archive"
        if category not in broken:
            permalink += ".html"
        archive = {
            "layout": "archive",
            "title": f"{category} archive",
            "permalink": permalink,
            "category": category,
            "custom": {"preserve": True},
        }
        files[f"archives/_category_pages/{category}-archive.md"] = markdown(
            archive, "\nSynthetic archive body.\n"
        )
    root = create_fixture_tree(files)
    report(root, args.seed, ("archives",))
    for category in sorted(broken):
        print(f"BROKEN_PERMALINK={category}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
