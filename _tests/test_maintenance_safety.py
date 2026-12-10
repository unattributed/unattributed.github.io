"""Regression tests for destructive content maintenance and CI safety."""

import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

import jekyll_utilities as utils
from _scripts import validate_and_fix_posts as posts
from _scripts import manage_archives as archives

ROOT = Path(__file__).resolve().parents[1]
POST = """---
layout: post
title: "  Example: post  "
date: 2026-12-10 09:30:00 +07:00
author: unattributed
categories: [Security]
tags: [CI]
description: "Keep --- this description"
excerpt: |
  Text with punctuation: yes
robots: index,follow
draft: false
published: true
permalink: /fixed.html
custom:
  number: 7
  enabled: false
  nested: [null, "yes", 42]
---

  Preserve leading whitespace.

---

Body without a final newline"""


def run(root, script, *args):
    return subprocess.run(
        [sys.executable, "-B", str(ROOT / "_scripts" / script), *args],
        cwd=root, text=True, capture_output=True, check=False,
    )


def snapshot(root):
    return {
        str(p.relative_to(root)): (p.read_bytes() if p.is_file() else None)
        for p in sorted(root.rglob("*"))
    }


@pytest.fixture
def site(tmp_path):
    (tmp_path / "_posts").mkdir()
    post = tmp_path / "_posts/2026-12-10-example.md"
    post.write_bytes(POST.encode())
    (tmp_path / "_category_pages").mkdir()
    return tmp_path, post


@pytest.mark.parametrize("script,args", [
    ("validate_and_fix_posts.py", ()),
    ("validate_and_fix_posts.py", ("--verbose",)),
    ("validate_and_fix_posts.py", ("--dry-run", "--rename")),
    ("manage_archives.py", ()),
    ("manage_archives.py", ("--verbose",)),
    ("manage_archives.py", ("--dry-run", "--fix")),
    ("manage_archives.py", ("--list-new",)),
])
def test_preview_never_writes(site, script, args):
    root, _ = site
    stale = root / "_category_pages/old-archive.md"
    stale.write_text(archives.build_content(archives.expected_front_matter("old")))
    before = snapshot(root)
    result = run(root, script, *args)
    assert result.returncode == 0, result.stderr
    assert snapshot(root) == before
    assert not (root / "_tmpbkup").exists()


def test_preserve_all_metadata_and_exact_body(site):
    root, post = site
    original = post.read_bytes()
    metadata, body = utils.parse_sanitized_yaml(original.decode())
    result = run(root, "validate_and_fix_posts.py", "--apply")
    assert result.returncode == 0, result.stderr
    updated, actual_body = utils.parse_sanitized_yaml(post.read_bytes().decode())
    assert actual_body == body
    assert updated == {**metadata, "title": "Example: post", "categories": ["security"], "tags": ["ci"]}
    assert updated["draft"] is False
    assert type(updated["date"]) is type(metadata["date"])
    backups = list((root / "_tmpbkup/_posts").glob("run-*/*"))
    assert len(backups) == 1 and backups[0].read_bytes() == original
    before = snapshot(root)
    mtime = post.stat().st_mtime_ns
    assert run(root, "validate_and_fix_posts.py", "--apply").returncode == 0
    assert snapshot(root) == before
    assert post.stat().st_mtime_ns == mtime


def test_crlf_body_preservation(site):
    root, post = site
    post.write_bytes(POST.replace("\n", "\r\n").encode())
    _, before = utils.parse_sanitized_yaml(post.read_bytes().decode())
    result = run(root, "validate_and_fix_posts.py", "--apply")
    assert result.returncode == 0, result.stderr
    _, after = utils.parse_sanitized_yaml(post.read_bytes().decode())
    assert before == after


def test_helper_writer_preserves_unknown_metadata(tmp_path):
    metadata, content = utils.parse_sanitized_yaml(POST)
    target = tmp_path / "test.md"
    utils.write_markdown_file(str(target), SimpleNamespace(metadata=metadata, content=content))
    assert utils.parse_sanitized_yaml(target.read_bytes().decode()) == (metadata, content)


@pytest.mark.parametrize("bad", [
    "---\ntitle: one\ntitle: two\n---\nbody",
    "---\ntitle: one\nbody",
    "---\n- one\n---\nbody",
    "---\ncustom:\n  key: 1\n  key: 2\n---\nbody",
])
def test_bad_yaml_rejected(bad):
    with pytest.raises((ValueError, utils.yaml.YAMLError)):
        utils.parse_sanitized_yaml(bad)


def test_bad_post_blocks_entire_apply(site):
    root, _ = site
    (root / "_posts/zzz.md").write_text("not a post")
    before = snapshot(root)
    result = run(root, "validate_and_fix_posts.py", "--apply")
    assert result.returncode != 0
    assert snapshot(root) == before


def test_filename_change_is_explicit(site):
    root, post = site
    old = post.with_name("2025-01-01-example.md")
    post.rename(old)
    assert run(root, "validate_and_fix_posts.py", "--apply").returncode == 0
    assert old.exists() and not post.exists()
    assert run(root, "validate_and_fix_posts.py", "--apply", "--rename").returncode == 0
    assert post.exists() and not old.exists()


def test_filename_collision_blocks_all_writes(site):
    root, post = site
    post.with_name("2025-01-01-example.md").write_bytes(post.read_bytes())
    before = snapshot(root)
    result = run(root, "validate_and_fix_posts.py", "--apply", "--rename")
    assert result.returncode != 0
    assert snapshot(root) == before


def test_archive_apply_and_custom_metadata(site):
    root, _ = site
    target = root / "_category_pages/security-archive.md"
    old = utils.render_markdown({
        "layout": "archive", "title": "old", "category": "security",
        "permalink": "/broken", "robots": "noindex", "custom": {"x": False},
    }, "\nCustom body.\n")
    target.write_text(old)
    result = run(root, "manage_archives.py", "--apply")
    assert result.returncode == 0, result.stderr
    metadata, body = utils.parse_sanitized_yaml(target.read_text())
    assert metadata["permalink"] == "/security-archive.html"
    assert metadata["robots"] == "noindex" and metadata["custom"] == {"x": False}
    assert body == "\nCustom body.\n"
    assert next((root / "_tmpbkup/_category_pages").glob("run-*/*")).read_text() == old
    before = snapshot(root)
    assert run(root, "manage_archives.py", "--apply").returncode == 0
    assert snapshot(root) == before


def test_cleanup_only_managed_pages(site):
    root, _ = site
    directory = root / "_category_pages"
    stale = directory / "old-archive.md"
    stale.write_text(archives.build_content(archives.expected_front_matter("old")))
    old = stale.read_bytes()
    custom = directory / "custom-archive.md"
    custom.write_text(utils.render_markdown(archives.expected_front_matter("custom"), "Keep me."))
    other = directory / "about.md"
    other.write_text("not a generated archive")
    assert run(root, "manage_archives.py", "--fix", "--apply").returncode == 0
    assert not stale.exists() and custom.exists() and other.exists()
    assert (directory / "security-archive.md").exists()
    assert next((root / "_tmpbkup/_category_pages").glob("run-*/old-archive.md")).read_bytes() == old


def test_cleanup_blocked_by_bad_source(site):
    root, _ = site
    (root / "_posts/bad.md").write_text("bad")
    before = snapshot(root)
    assert run(root, "manage_archives.py", "--fix", "--apply").returncode != 0
    assert snapshot(root) == before


def test_cleanup_blocked_by_empty_inventory(site):
    root, post = site
    post.unlink()
    before = snapshot(root)
    assert run(root, "manage_archives.py", "--fix", "--apply").returncode != 0
    assert snapshot(root) == before


def test_category_collision_blocks_apply(site):
    root, post = site
    post.write_text(POST.replace("[Security]", "[C++, cpp]"))
    before = snapshot(root)
    assert run(root, "manage_archives.py", "--apply").returncode != 0
    assert snapshot(root) == before


@pytest.mark.parametrize("args", [("--list-new", "--fix"), ("--list-new", "--apply"), ("--dry-run", "--apply")])
def test_conflicting_flags_are_rejected(site, args):
    root, _ = site
    before = snapshot(root)
    assert run(root, "manage_archives.py", *args).returncode != 0
    assert snapshot(root) == before


def test_symlink_refused(site):
    root, post = site
    outside = root / "outside.md"
    outside.write_bytes(post.read_bytes())
    post.unlink()
    post.symlink_to(outside)
    before = snapshot(root)
    assert run(root, "validate_and_fix_posts.py", "--apply").returncode != 0
    assert snapshot(root) == before


def test_missing_archive_directory_preview_and_apply(site):
    root, _ = site
    directory = root / "_category_pages"
    directory.rmdir()
    assert run(root, "manage_archives.py").returncode == 0
    assert not directory.exists()
    assert run(root, "manage_archives.py", "--apply").returncode == 0
    assert (directory / "security-archive.md").is_file()
