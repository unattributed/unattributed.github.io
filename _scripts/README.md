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

## Signed publication workflow

The repository-specific `publish_site.py` utility is intentionally stage-based and
requires the existing authenticated GitHub CLI, Git, GPG, curl, Ruby/Bundler and
Python virtual environment. It is pinned to this repository's origin, `main`,
Shopkeeper signing fingerprint and public domain. Run it from the repository
root; retain publication branches for signature verification.

```bash
clear && .venv/bin/python -B _scripts/publish_site.py status
clear && .venv/bin/python -B _scripts/publish_site.py validate
```

After making and reviewing a change, supply every approved changed file (including
new files and explicit deletions). No unrelated staged or unstaged changes are
accepted. Use a new dedicated branch name and lowercase single-line commit
message. For example:

```bash
clear && .venv/bin/python -B _scripts/publish_site.py publish \
  --branch docs/example-post \
  --message "docs: publish example post" \
  --file _posts/2026-12-10-example.md \
  --apply
```

This is an example, not a command to run unless that file actually exists and is
your intended change. The utility validates the site, requires interactive
confirmation before committing/pushing, and signs with the configured Shopkeeper
key. It uses noninteractive SSH authentication with BatchMode and never retrieves
private keys or passphrases. A failed signing attempt may leave approved files
staged. Rerun the same command to resume; if the commit exists it must be a single
signed commit on the synchronized base, with the exact approved file set and
message. An existing PR is reported rather than recreated. If main or the remote
branch advances unexpectedly, inspect manually; the utility does not rebase,
reset, force push or bypass branch protection. Retain the signed local branch.

For a reviewed PR created by this utility (replace the example number):

```bash
clear && .venv/bin/python -B _scripts/publish_site.py merge --pr 123 --apply
clear && .venv/bin/python -B _scripts/publish_site.py verify --pr 123 --record
```

`merge` checks the local signature, exact PR head and required checks, then asks
for approval to squash-merge. If checks are still pending, it exits without
merging; rerun once they finish. If the PR is already merged, the same command
can synchronize local main. The merged tree must equal the signed tree, and
origin/main must be at the exact merge revision. Concurrent main updates can
cause refusal after a remote merge; inspect status and synchronize manually.

`verify` checks successful push workflows for the exact production commit,
including the Pages deployment job, zero open Dependabot alerts, and HTTPS
accessibility of the site, three archives and reference SEP/AOTP article. Supply
`--path /new-page.html` repeatedly to check other expected public URLs. It does
not infer new public URLs or prove rendered content from an HTTP status alone.
If deployment or scanning is incomplete, rerun verification. `--record` writes
a uniquely named private JSON evidence file into the existing ~/Downloads
folder, with its SHA-256 printed. Without it evidence is printed only. These
checks establish the recorded deployment and known-alert status, not the absence
of unknown vulnerabilities. Required skipped checks follow GitHub's branch
protection semantics; a skipped CodeQL check is not an executed security scan.

Validation uses an isolated build destination, freezes Bundler dependencies,
checks the reference diagrams, and verifies that protected content and backups
remain unchanged. It may create ordinary ignored Jekyll caches. Do not run
concurrent Git operations or edit files during publication. This is an operator
workflow, not a sandbox for untrusted repository code.
