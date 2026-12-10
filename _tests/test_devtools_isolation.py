"""Exercise fixture generators and the real maintenance tools in isolation."""

import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path

import pytest

from jekyll_utilities import parse_sanitized_yaml

ROOT = Path(__file__).resolve().parents[1]
FRONT = "shuffle_front_matter.py"
ARCHIVES = "shuffle_category_permalinks.py"


def run(cwd, script, *args, env=None):
    return subprocess.run(
        [sys.executable, "-B", str(ROOT / "_scripts" / script), *args],
        cwd=cwd, env=env, text=True, capture_output=True, check=False,
    )


def snapshot(root):
    return {
        str(p.relative_to(root)): (
            ("symlink", str(p.readlink())) if p.is_symlink()
            else ("file", p.read_bytes()) if p.is_file()
            else ("dir",)
        )
        for p in sorted(root.rglob("*"))
    }


@pytest.fixture
def site(tmp_path):
    production = tmp_path / "production"
    production.mkdir()
    for name in ("_posts", "_category_pages", "_tmpbkup"):
        (production / name).mkdir()
        (production / name / "sentinel.md").write_text("Never modify this file.\n")
    return production


@pytest.fixture
def generate(site):
    roots = []

    def invoke(script, seed=42):
        before = snapshot(site)
        env = {**os.environ, "TMPDIR": str(site)}
        result = run(site, f"devtools/{script}", "--seed", str(seed), env=env)
        assert result.returncode == 0, result.stderr
        line = next(line for line in result.stdout.splitlines()
                    if line.startswith("FIXTURE_ROOT="))
        root = Path(line.split("=", 1)[1])
        assert root.parent == Path("/tmp")
        assert root.name.startswith("unattributed-fixtures-")
        assert not root.is_symlink()
        roots.append(root)
        assert stat.S_IMODE(root.stat().st_mode) == 0o700
        assert all(not p.is_symlink() for p in root.rglob("*"))
        assert snapshot(site) == before
        return root

    yield invoke
    for root in roots:
        shutil.rmtree(root)


@pytest.mark.parametrize("script", [FRONT, ARCHIVES])
def test_seed_reproducibility(generate, script):
    first, second = generate(script), generate(script)
    assert first != second
    assert snapshot(first) == snapshot(second)


@pytest.mark.parametrize("script", [FRONT, ARCHIVES])
def test_no_output_path_option(site, script):
    before = snapshot(site)
    result = run(site, f"devtools/{script}", "--output", str(site))
    assert result.returncode != 0
    assert snapshot(site) == before


@pytest.mark.parametrize("script", [FRONT, ARCHIVES])
def test_help_is_read_only(site, script):
    before = snapshot(site)
    assert run(site, f"devtools/{script}", "--help").returncode == 0
    assert snapshot(site) == before


@pytest.mark.parametrize("script", [FRONT, ARCHIVES])
def test_cwd_symlink_not_followed(site, generate, script):
    target = site / "_posts"
    target.rename(site / "real-posts")
    target.symlink_to(site / "real-posts", target_is_directory=True)
    generate(script)


def test_valid_and_normalizable_front_matter(generate):
    root = generate(FRONT)
    valid = root / "valid"
    before = snapshot(valid)
    result = run(valid, "validate_and_fix_posts.py")
    assert result.returncode == 0, result.stderr
    assert "0 planned changes" in result.stdout
    assert snapshot(valid) == before
    work = root / "normalizable"
    path = next((work / "_posts").glob("*.md"))
    original = path.read_bytes()
    meta, body = parse_sanitized_yaml(original.decode())
    result = run(work, "validate_and_fix_posts.py")
    assert result.returncode == 0, result.stderr
    assert "1 planned changes" in result.stdout
    assert path.read_bytes() == original
    assert not (work / "_tmpbkup").exists()
    result = run(work, "validate_and_fix_posts.py", "--apply")
    assert result.returncode == 0, result.stderr
    updated, actual_body = parse_sanitized_yaml(path.read_bytes().decode())
    assert updated == {**meta, "title": meta["title"].strip(),
                       "categories": ["fixture-security"], "tags": ["fixture"]}
    assert actual_body == body
    backups = list((work / "_tmpbkup/_posts").glob("run-*/*"))
    assert len(backups) == 1 and backups[0].read_bytes() == original


@pytest.mark.parametrize("case", ["malformed", "duplicate"])
def test_invalid_fixture_rejected_without_writes(generate, case):
    work = generate(FRONT) / case
    before = snapshot(work)
    for args in ((), ("--apply",)):
        result = run(work, "validate_and_fix_posts.py", *args)
        assert result.returncode != 0
        assert snapshot(work) == before


def test_archive_repair_preserves_custom_content(generate):
    work = generate(ARCHIVES) / "archives"
    paths = sorted((work / "_category_pages").glob("*.md"))
    originals = {p: p.read_bytes() for p in paths}
    before = snapshot(work)
    result = run(work, "manage_archives.py")
    assert result.returncode == 0, result.stderr
    assert "2 planned changes" in result.stdout
    assert snapshot(work) == before
    result = run(work, "manage_archives.py", "--apply")
    assert result.returncode == 0, result.stderr
    changed = 0
    for path, original in originals.items():
        metadata, body = parse_sanitized_yaml(original.decode())
        actual, actual_body = parse_sanitized_yaml(path.read_bytes().decode())
        expected = f"/{metadata['category']}-archive.html"
        assert actual == {**metadata, "permalink": expected}
        assert actual_body == body
        if metadata["permalink"] != expected:
            changed += 1
            backup = list((work / "_tmpbkup/_category_pages").glob(f"run-*/{path.name}"))
            assert len(backup) == 1 and backup[0].read_bytes() == original
        else:
            assert path.read_bytes() == original
    assert changed == 2
    assert "0 planned changes" in run(work, "manage_archives.py").stdout
