"""Create synthetic fixtures in a fresh private Linux temporary directory."""

import argparse
import random
import shutil
import tempfile
from pathlib import Path

import yaml


def parser(description):
    result = argparse.ArgumentParser(description=description)
    result.add_argument("--seed", type=int, default=0,
                        help="Deterministic fixture seed (default: 0)")
    return result


def markdown(metadata, body=""):
    return "---\n" + yaml.safe_dump(metadata, sort_keys=False) + "---\n" + body


def post_metadata(category="fixture-security"):
    return {
        "layout": "post",
        "title": "Synthetic maintenance fixture",
        "date": "2026-01-01",
        "author": "fixture",
        "categories": [category],
        "tags": ["fixture"],
        "draft": True,
        "custom": {"enabled": False, "values": [1, None, "yes"]},
    }


def shuffled(metadata, seed):
    items = list(metadata.items())
    random.Random(seed).shuffle(items)
    if items == list(metadata.items()):
        items.reverse()
    return dict(items)


def create_fixture_tree(files):
    """Only write generated relative paths below a newly allocated directory.

    No caller-supplied output directory, source path, TMPDIR or cwd is used.
    The fresh directory is private to the invoking user (mode 0700).
    """
    base = Path("/tmp")
    if base.is_symlink() or not base.is_dir():
        raise OSError("A real /tmp directory is required")
    paths = []
    for name, content in files.items():
        relative = Path(name)
        if relative.is_absolute() or not relative.parts or ".." in relative.parts:
            raise ValueError(f"Unsafe fixture path: {name!r}")
        paths.append((relative, content))
    root = Path(tempfile.mkdtemp(prefix="unattributed-fixtures-", dir=base))
    try:
        for relative, content in paths:
            target = root / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            # Exclusive creation: never overwrite an existing path.
            with target.open("x", encoding="utf-8", newline="\n") as handle:
                handle.write(content)
    except (OSError, ValueError):
        shutil.rmtree(root)
        raise
    return root


def report(root, seed, cases):
    print(f"FIXTURE_ROOT={root}")
    print(f"SEED={seed}")
    for case in cases:
        print(f"CASE={root / case}")
    print("Synthetic files only; remove the printed fixture directory when finished.")
