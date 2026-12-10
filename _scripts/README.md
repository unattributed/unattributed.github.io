# Jekyll content maintenance

Run the maintenance utilities from the repository root with the project virtual environment activated. Both commands are read-only by default, including when `--verbose` is supplied. They do not create backup directories or rewrite content during previews. Use `python -B` to suppress Python bytecode files.

## Posts

```bash
python -B _scripts/validate_and_fix_posts.py --verbose
python -B _scripts/validate_and_fix_posts.py --dry-run --verbose
```

Review the planned changes before explicitly applying them:

```bash
python -B _scripts/validate_and_fix_posts.py --apply --verbose
```

The validator preserves all metadata keys and values except intentional normalization of title whitespace, categories and tags. It preserves the Markdown body byte-for-byte, including whitespace and final-newline state. Unchanged files are not rewritten. YAML formatting and comments in changed front matter can be reserialized; semantic round-trip validation is required before writing. Missing required keys, invalid YAML, invalid dates and duplicate keys are errors, not silently repaired. Publication dates are never inferred from modification times.

Filename changes are opt-in because renames can affect URLs. Preview with `--rename`, apply with `--rename --apply`. Existing destinations and planned filename collisions cause the entire plan to fail before changes are made. Inspect all changes with `git diff` before publishing.

## Category archives

```bash
python -B _scripts/manage_archives.py --verbose
python -B _scripts/manage_archives.py --list-new
python -B _scripts/manage_archives.py --dry-run --fix
```

Use `--apply` to create or repair archives. Use `--apply --fix` only after reviewing the deletion plan. Cleanup is restricted to canonical generated archive files with no custom metadata or body, and is blocked when the post inventory is empty or unreadable. A category slug collision blocks the entire operation. Existing archives retain unknown metadata and body content; the four managed keys (layout, title, permalink and category) are normalized. Non-archive files are not overwritten. `--list-new` cannot be combined with `--apply` or `--fix`.

## Backups and tests

Each explicit apply operation backs up changed or deleted existing files into a new `_tmpbkup/_posts/run-*` or `_tmpbkup/_category_pages/run-*` directory before mutating any source. No-op applies and create-only operations do not need backups. Backups do not overwrite previous backup runs. Individual file writes are atomic, but the complete operation is not a multi-file transaction. Do not edit concurrently while applying. If an I/O failure interrupts an apply, inspect Git status and the backup before retrying.

```bash
PYTHONPATH="$PWD:$PWD/_scripts" python -B -m pytest _tests/ -p no:cacheprovider -v
```

The CI workflow runs regression tests and read-only checks, fails on command errors, and checks that no backup directory or repository changes were produced. The `devtools/` scripts are synthetic fixture generators, not production content maintenance commands.

## Synthetic developer fixtures

```bash
python -B _scripts/devtools/shuffle_front_matter.py --seed 42
python -B _scripts/devtools/shuffle_category_permalinks.py --seed 42
```

Each invocation creates a fresh private `unattributed-fixtures-*` directory under `/tmp`, prints `FIXTURE_ROOT` and the case directories, and never reads or writes the live post or archive collection. The seed controls deterministic fixture content. No input or output path arguments are accepted, and `TMPDIR` is deliberately ignored. Linux with a real `/tmp` directory is required. The generator does not remove its output on success.

The front matter generator supplies four independent cases (`valid`, `normalizable`, `malformed`, `duplicate`). The archive generator supplies three synthetic archives, two with missing `.html` suffixes. Custom metadata and bodies are included to exercise preservation. Run the maintenance scripts by absolute path from inside the desired case directory; use `--apply` only inside that fixture when testing mutation. Invalid cases must fail without writes. Remove the printed fixture directory after testing, not a wildcard collection of directories. These tools are not a sandbox for arbitrary untrusted Python or simultaneous interference by the same operating-system user.
