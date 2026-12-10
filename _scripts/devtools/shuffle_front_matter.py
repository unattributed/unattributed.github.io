#!/usr/bin/env python3
"""Generate synthetic valid, normalizable and invalid front matter fixtures."""

import sys
sys.dont_write_bytecode = True

from _fixture_support import (
    create_fixture_tree, markdown, parser, post_metadata, report, shuffled,
)


def main():
    args = parser(__doc__).parse_args()
    metadata = post_metadata()
    body = "\nSynthetic body.\n\nKeep this whitespace and final line."
    normalizable = dict(metadata, title="  Synthetic maintenance fixture  ",
                        categories=["Fixture-Security"], tags=["Fixture"])
    filename = "_posts/2026-01-01-fixture.md"
    files = {
        f"valid/{filename}": markdown(shuffled(metadata, args.seed), body),
        f"normalizable/{filename}": markdown(shuffled(normalizable, args.seed), body),
        f"malformed/{filename}": "---\ntitle: [broken\n---\nSynthetic body.\n",
        f"duplicate/{filename}": markdown(metadata, body).replace(
            "---\n", "---\ntitle: Duplicate title\n", 1
        ),
    }
    root = create_fixture_tree(files)
    report(root, args.seed, ("valid", "normalizable", "malformed", "duplicate"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
