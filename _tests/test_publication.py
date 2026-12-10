"""Offline tests for publication scope, resume and deployment gates."""
import argparse
import json
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from _scripts import publish_site as p


@pytest.fixture
def repo(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    p.git("init", "-b", "main")
    p.git("config", "user.name", "Fixture")
    p.git("config", "user.email", "fixture@example.invalid")
    p.git("config", "commit.gpgsign", "false")
    p.git("remote", "add", "origin", f"git@github.com:{p.REPO}.git")
    Path("old.md").write_text("original\n")
    p.git("add", "old.md")
    p.git("commit", "-m", "baseline")
    base = p.revision()
    p.git("update-ref", "refs/remotes/origin/main", base)
    return base


@pytest.mark.parametrize("path", ["../escape", "/etc/passwd", ".git/config", "_tmpbkup/a", "vendor/a", "a/../b", "-flag", ":(glob)*", ".", "a\nb"])
def test_refuse_unsafe_paths(path):
    with pytest.raises(p.Failure):
        p.approved_paths([path])


def test_scope_exact_and_duplicate():
    assert p.approved_paths(["_posts/a.md", "Gemfile.lock"]) == {"_posts/a.md", "Gemfile.lock"}
    with pytest.raises(p.Failure):
        p.approved_paths(["a", "a"])
    with pytest.raises(p.Failure):
        p.scope({"a", "b"}, {"a"})


def test_repo_origin_and_pushurl(repo):
    p.check_repository()
    p.git("remote", "set-url", "--push", "origin", "https://example.invalid/repo.git")
    with pytest.raises(p.Failure, match="Unexpected origin"):
        p.check_repository()


def test_status_untracked_and_staged(repo):
    Path("old.md").write_text("changed\n")
    Path("new file.md").write_text("new\n")
    assert p.status() == {"old.md": " M", "new file.md": "??"}
    p.git("add", "old.md")
    assert p.status()["old.md"] == "M "
    with pytest.raises(p.Failure):
        p.clean()


def test_symlink_refused(repo):
    Path("link.md").symlink_to("old.md")
    with pytest.raises(p.Failure, match="Symbolic link"):
        p.fingerprint(["link.md"])


def test_snapshot_detects_ignored_backup(repo):
    before = p.protected_snapshot()
    Path("_tmpbkup").mkdir()
    Path("_tmpbkup/backup.md").write_text("backup")
    assert p.protected_snapshot() != before


def make_commit(base):
    branch = "maintenance/test"
    p.git("switch", "-c", branch)
    Path("old.md").write_text("changed\n")
    p.git("add", "old.md")
    p.git("commit", "-m", "fix: example")
    return branch, p.revision()


def test_one_commit_and_scope(repo):
    _, head = make_commit(repo)
    p.one_commit(repo, head)
    assert p.changed_paths(repo, head) == {"old.md"}
    p.git("commit", "--allow-empty", "-m", "extra")
    with pytest.raises(p.Failure, match="exactly one"):
        p.one_commit(repo, p.revision())


def sample_pr(branch, head, state="OPEN", merge=None):
    return {"number": 42, "state": state, "headRefOid": head,
            "headRefName": branch, "baseRefName": "main", "isCrossRepository": False,
            "url": "https://github.com/unattributed/unattributed.github.io/pull/42",
            "mergeCommit": {"oid": merge} if merge else None}


def test_resume_existing_pr_no_push_or_sign(repo, monkeypatch):
    branch, head = make_commit(repo)
    monkeypatch.setattr(p, "branch_pr", lambda _: sample_pr(branch, head))
    monkeypatch.setattr(p, "fetch_main", lambda: repo)
    monkeypatch.setattr(p, "verify_signature", lambda sha: None)
    def forbidden(*a, **kw):
        pytest.fail("Unexpected repeat of completed stage")
    for name in ("sign", "remote_git", "confirm", "validate"):
        monkeypatch.setattr(p, name, forbidden)
    p.publish(SimpleNamespace(branch=branch, message="fix: example", file=["old.md"]))
    assert p.revision() == head and not p.status()


def test_resume_signed_commit_missing_pr(repo, monkeypatch):
    branch, head = make_commit(repo)
    monkeypatch.setattr(p, "branch_pr", lambda _: None)
    monkeypatch.setattr(p, "fetch_main", lambda: repo)
    monkeypatch.setattr(p, "verify_signature", lambda sha: None)
    monkeypatch.setattr(p, "validate", lambda: None)
    monkeypatch.setattr(p, "confirm", lambda prompt: None)
    calls = []
    def remote(*args):
        calls.append(args)
        return f"{head}\trefs/heads/{branch}\n" if args[0] == "ls-remote" else ""
    monkeypatch.setattr(p, "remote_git", remote)
    monkeypatch.setattr(p, "gh", lambda *args: calls.append(args) or "PR created")
    monkeypatch.setattr(p, "sign", lambda *a: pytest.fail("Must not sign again"))
    p.publish(SimpleNamespace(branch=branch, message="fix: example", file=["old.md"]))
    assert calls[1][0] == "push" and calls[2][:2] == ("pr", "create")
    assert p.revision() == head


def test_scope_mismatch_prevents_publication(repo, monkeypatch):
    branch, head = make_commit(repo)
    monkeypatch.setattr(p, "branch_pr", lambda _: None)
    monkeypatch.setattr(p, "fetch_main", lambda: repo)
    with pytest.raises(p.Failure, match="scope mismatch"):
        p.publish(SimpleNamespace(branch=branch, message="fix: example", file=["other.md"]))


def test_pr_head_or_fork_refused(repo):
    pr = sample_pr("maintenance/test", "a" * 40)
    with pytest.raises(p.Failure, match="head changed"):
        p.check_pr(pr, "b" * 40)
    pr["isCrossRepository"] = True
    with pytest.raises(p.Failure, match="internal"):
        p.check_pr(pr)


def test_merge_resume_after_remote_merge(repo, monkeypatch):
    branch, head = make_commit(repo)
    # Simulate GitHub squash without merging the signed branch into local main.
    p.git("switch", "main")
    p.git("checkout", head, "--", "old.md")
    p.git("commit", "-m", "squashed")
    merged = p.revision()
    p.git("update-ref", "refs/remotes/origin/main", merged)
    p.git("update-ref", "refs/heads/main", repo, merged)
    p.git("switch", branch)
    monkeypatch.setattr(p, "pr_view", lambda _: sample_pr(branch, head, "MERGED", merged))
    monkeypatch.setattr(p, "fetch_main", lambda: merged)
    monkeypatch.setattr(p, "verify_signature", lambda sha: None)
    monkeypatch.setattr(p, "gh", lambda *a, **k: pytest.fail("Must not merge twice"))
    p.merge(SimpleNamespace(pr=42))
    assert p.current_branch() == "main" and p.revision() == merged and not p.status()


def test_missing_apply_never_calls_mutation(repo, monkeypatch):
    monkeypatch.setattr(p, "merge", lambda _: pytest.fail("Mutation was not authorized"))
    assert p.main(["merge", "--pr", "42"]) == 1


@pytest.mark.parametrize("status,conclusion", [("in_progress", ""), ("completed", "failure"), ("completed", "skipped")])
def test_incomplete_production_workflow_refused(monkeypatch, status, conclusion):
    monkeypatch.setattr(p, "gh", lambda *a: json.dumps([{"headSha": "a", "status": status, "conclusion": conclusion}]))
    with pytest.raises(p.Failure, match="not successful"):
        p.successful_run("jekyll.yml", "a", True)


def test_deploy_job_required(monkeypatch):
    run = {"headSha": "a", "status": "completed", "conclusion": "success", "databaseId": 1}
    monkeypatch.setattr(p, "gh", lambda *a: json.dumps([run]) if a[1] == "list" else json.dumps({"headSha": "a", "jobs": [{"name": "deploy", "conclusion": "skipped"}]}))
    with pytest.raises(p.Failure, match="deployment job"):
        p.successful_run("jekyll.yml", "a", True)


def test_verified_deploy(monkeypatch):
    run = {"headSha": "a", "status": "completed", "conclusion": "success", "databaseId": 1}
    monkeypatch.setattr(p, "gh", lambda *a: json.dumps([run]) if a[1] == "list" else json.dumps({"headSha": "a", "jobs": [{"name": "deploy", "conclusion": "success"}]}))
    assert p.successful_run("jekyll.yml", "a", True) == run


@pytest.mark.parametrize("path", ["https://example.invalid", "//example.invalid", "/bad path", "/\\example.invalid"])
def test_reject_external_paths(path):
    with pytest.raises(p.Failure):
        p.check_public_path(path)


def test_signature_gate(monkeypatch):
    monkeypatch.setattr(p.subprocess, "run", lambda *a, **k: SimpleNamespace(returncode=0, stderr=f"[GNUPG:] VALIDSIG {p.SIGNER} 2026-12-10 0 0 4 0 22 10 00 {p.SIGNER}\n"))
    p.verify_signature("abc")
    monkeypatch.setattr(p.subprocess, "run", lambda *a, **k: SimpleNamespace(returncode=0, stderr="[GNUPG:] VALIDSIG WRONG\n"))
    with pytest.raises(p.Failure):
        p.verify_signature("abc")


def test_first_publication_never_commits_on_main(repo, monkeypatch):
    Path("old.md").write_text("updated\n")
    Path("new.md").write_text("new\n")
    branch = "docs/new-release"
    monkeypatch.setattr(p, "branch_pr", lambda _: None)
    monkeypatch.setattr(p, "fetch_main", lambda: repo)
    monkeypatch.setattr(p, "verify_signature", lambda sha: None)
    monkeypatch.setattr(p, "validate", lambda: None)
    monkeypatch.setattr(p, "confirm", lambda prompt: None)
    monkeypatch.setattr(p, "sign", lambda message: p.git("commit", "-m", message))
    monkeypatch.setattr(p, "remote_git", lambda *args: "")
    monkeypatch.setattr(p, "gh", lambda *args: "PR created")
    p.publish(SimpleNamespace(branch=branch, message="docs: new release", file=["new.md", "old.md"]))
    assert p.current_branch() == branch
    assert p.revision("main") == repo
    assert p.changed_paths(repo, p.revision()) == {"new.md", "old.md"}
    assert not p.status()


def test_unapproved_dirty_file_blocks_signing(repo, monkeypatch):
    Path("old.md").write_text("updated\n")
    Path("unapproved.md").write_text("do not publish\n")
    monkeypatch.setattr(p, "branch_pr", lambda _: None)
    monkeypatch.setattr(p, "fetch_main", lambda: repo)
    monkeypatch.setattr(p, "sign", lambda *_: pytest.fail("Must not sign"))
    with pytest.raises(p.Failure, match="scope mismatch"):
        p.publish(SimpleNamespace(branch="docs/test", message="docs: test", file=["old.md"]))
    assert p.revision() == repo and p.current_branch() == "main"


def test_verify_records_evidence_only_after_all_gates(repo, monkeypatch, tmp_path):
    branch, head = make_commit(repo)
    p.git("switch", "main")
    p.git("checkout", head, "--", "old.md")
    p.git("commit", "-m", "squashed")
    merged = p.revision()
    monkeypatch.setattr(p, "pr_view", lambda _: sample_pr(branch, head, "MERGED", merged))
    monkeypatch.setattr(p, "fetch_main", lambda: merged)
    monkeypatch.setattr(p, "verify_signature", lambda sha: None)
    monkeypatch.setattr(p, "successful_run", lambda *a: {"headSha": merged, "conclusion": "success"})
    monkeypatch.setattr(p, "gh", lambda *a: "")
    # Use a home outside the fixture repository.
    with p.tempfile.TemporaryDirectory() as outside:
        home = Path(outside)
        (home / "Downloads").mkdir()
        monkeypatch.setattr(p.Path, "home", classmethod(lambda cls: home))
        real_run = p.run
        def run(*args, **kwargs):
            if args[0] == "curl":
                return "200 " + args[-1]
            return real_run(*args, **kwargs)
        monkeypatch.setattr(p, "run", run)
        p.verify(SimpleNamespace(pr=42, path=["/new.html"], record=True))
        files = list((home / "Downloads").glob("publication-pr42-*.json"))
        assert len(files) == 1
        record = json.loads(files[0].read_text())
        assert record["production_commit"] == merged and record["open_dependabot_alerts"] == 0
        assert len(record["http_checks"]) == len(p.PATHS) + 1
        assert files[0].stat().st_mode & 0o777 == 0o600
        monkeypatch.setattr(p, "gh", lambda *a: "31\n")
        with pytest.raises(p.Failure, match="Open Dependabot"):
            p.verify(SimpleNamespace(pr=42, path=[], record=True))
        assert len(list((home / "Downloads").glob("publication-pr42-*.json"))) == 1
