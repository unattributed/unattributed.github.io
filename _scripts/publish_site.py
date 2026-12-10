#!/usr/bin/env python3
"""Explicit, resumable publication for the unattributed.blog repository."""
import argparse
import datetime as dt
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
import tempfile
from urllib.parse import urlsplit

REPO = "unattributed/unattributed.github.io"
SIGNER = "F55E404E91A0753701F91B01A7228D3FB5084B34"
ORIGINS = {f"git@github.com:{REPO}.git", f"ssh://git@github.com/{REPO}.git",
           f"https://github.com/{REPO}.git", f"https://github.com/{REPO}"}
SITE = "https://unattributed.blog"
PATHS = ("/", "/offensive-security-archive.html", "/secure-sdlc-archive.html",
         "/security-architecture-archive.html",
         "/ai-security/security-architecture/security-engineering/offensive-security/"
         "infrastructure/self-hosting/2026/12/10/sep-aotp-individual-agent-isolation.html")
PR_FIELDS = "number,state,headRefOid,headRefName,baseRefName,isCrossRepository,url,mergeCommit"
WARNINGS = re.compile(r"warning:|Liquid Warning|Liquid Exception", re.I)


class Failure(Exception):
    pass


def require(condition, message):
    if not condition:
        raise Failure(message)


def run(*args, live=False, env=None, timeout=600):
    result = subprocess.run(args, text=True, encoding="utf-8", errors="replace",
                            capture_output=not live, env=env, timeout=timeout)
    if result.returncode:
        if not live:
            print(result.stdout or "", end="", file=sys.stderr)
            print(result.stderr or "", end="", file=sys.stderr)
        raise Failure(f"Command failed ({result.returncode}): {' '.join(args)}")
    return "" if live else result.stdout


def git(*args, **kwargs):
    return run("git", *args, **kwargs)


def gh(*args, **kwargs):
    return run("gh", *args, **kwargs)


def remote_git(*args):
    env = dict(os.environ, GIT_SSH_COMMAND="ssh -o BatchMode=yes",
               GIT_TERMINAL_PROMPT="0")
    return git(*args, env=env)


def revision(ref="HEAD"):
    return git("rev-parse", "--verify", ref).strip()


def current_branch():
    return git("branch", "--show-current").strip()


def check_repository():
    require(Path(git("rev-parse", "--show-toplevel").strip()).resolve() == Path.cwd().resolve(),
            "Run from the repository root")
    for flag in ((), ("--push",)):
        urls = git("remote", "get-url", *flag, "--all", "origin").splitlines()
        require(len(urls) == 1 and urls[0] in ORIGINS, "Unexpected origin URL")
    for marker in ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "rebase-merge", "rebase-apply"):
        require(not Path(git("rev-parse", "--git-path", marker).strip()).exists(),
                f"Git operation in progress: {marker}")
    require(bool(current_branch()), "Detached HEAD is not supported")


def fetch_main():
    remote_git("fetch", "origin", "main")
    return revision("origin/main")


def validate_branch(branch):
    require(re.fullmatch(r"(?:docs|maintenance|fix|feature)/[a-z0-9][a-z0-9._/-]*", branch)
            is not None, "Use a dedicated docs/, maintenance/, fix/ or feature/ branch")
    git("check-ref-format", "--branch", branch)


def approved_paths(paths):
    require(bool(paths), "Specify each approved file using --file")
    result = set()
    for name in paths:
        path = PurePosixPath(name)
        require(name == path.as_posix() and not path.is_absolute() and
                not any(x in (".", "..", ".git") for x in path.parts) and
                not name.startswith(("-", ":")) and not any(ord(c) < 32 for c in name),
                f"Invalid repository-relative file: {name!r}")
        require(path.parts and path.parts[0] not in (".venv", "vendor", "_site", "_tmpbkup", ".bundle"),
                f"Generated/private path refused: {name}")
        require(name not in result, f"Duplicate approved file: {name}")
        result.add(name)
    return result


def status():
    raw = git("status", "--porcelain=v1", "-z", "--no-renames", "--untracked-files=all")
    entries = {}
    for entry in raw.split("\0"):
        if not entry:
            continue
        require(len(entry) > 3 and entry[2] == " ", "Unexpected Git status format")
        require("U" not in entry[:2] and entry[:2] not in ("AA", "DD"), "Unmerged paths present")
        entries[entry[3:]] = entry[:2]
    return entries


def changed_paths(base, head):
    return set(filter(None, git("diff", "--name-only", "--no-renames", "-z", base, head).split("\0")))


def scope(actual, approved):
    require(actual == approved, f"Change scope mismatch: unexpected={sorted(actual-approved)}, missing={sorted(approved-actual)}")


def clean():
    require(not status(), "Working tree/index is not clean; inspect git status")


def fingerprint(paths):
    values = {}
    for name in paths:
        path = Path(name)
        require(not any(p.is_symlink() for p in (path, *path.parents)), f"Symbolic link refused: {name}")
        if path.exists():
            require(path.is_file(), f"Only individual regular files are allowed: {name}")
            values[name] = (path.stat().st_mode, hashlib.sha256(path.read_bytes()).hexdigest())
        else:
            values[name] = None  # Explicitly approved deletion.
    return values


def protected_snapshot():
    result = {}
    for root in map(Path, ("_posts", "_category_pages", "_tmpbkup")):
        require(not root.is_symlink(), f"Symbolic link refused: {root}")
        result[str(root)] = root.exists()
        if not root.exists():
            continue
        require(root.is_dir(), f"Expected directory: {root}")
        for path in sorted(root.rglob("*")):
            if path.is_symlink():
                result[str(path)] = ("symlink", str(path.readlink()))
            elif path.is_file():
                result[str(path)] = ("file", path.stat().st_mtime_ns,
                                     hashlib.sha256(path.read_bytes()).hexdigest())
            elif path.is_dir():
                result[str(path)] = ("directory",)
    return result


def validate():
    protected = protected_snapshot()
    before = status()
    hashes = fingerprint(before)
    head = revision()
    index = git("diff", "--cached", "--binary", "HEAD")
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", BUNDLE_FROZEN="true",
               JEKYLL_ENV="production", PYTHONPATH=f"{Path.cwd()}:{Path.cwd() / '_scripts'}")
    print("=== Local regression and read-only checks ===", flush=True)
    run(sys.executable, "-B", "-m", "pip", "check", live=True, env=env)
    run(sys.executable, "-B", "-m", "pytest", "_tests/", "-p", "no:cacheprovider", "--tb=short", "-q", live=True, env=env)
    for script in ("validate_and_fix_posts.py", "manage_archives.py"):
        run(sys.executable, "-B", f"_scripts/{script}", live=True, env=env)
    run("bundle", "check", live=True, env=env)
    # Build outside the repository; do not replace the operator's _site.
    with tempfile.TemporaryDirectory(prefix="unattributed-build-", dir="/tmp") as target:
        result = subprocess.run(["bundle", "exec", "jekyll", "build", "--trace", "--destination", target],
                                text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                env=env, timeout=600)
        print(result.stdout, end="")
        require(result.returncode == 0 and not WARNINGS.search(result.stdout), "Jekyll build failed or emitted warnings")
        for path in PATHS:
            name = "index.html" if path == "/" else path.lstrip("/")
            file = Path(target) / name
            require(file.is_file() and file.stat().st_size > 0, f"Missing generated page: {path}")
        diagrams = sorted(Path("assets/images/sep-aotp-agent-isolation").glob("*.svg"))
        require(len(diagrams) == 10, "Expected ten SEP/AOTP reference diagrams")
        for diagram in diagrams:
            output = Path(target) / diagram
            require(output.is_file() and output.read_bytes() == diagram.read_bytes(),
                    f"Generated diagram differs: {diagram}")
    require(protected_snapshot() == protected, "Validation modified protected content or backups")
    require(revision() == head and status() == before and fingerprint(before) == hashes
            and git("diff", "--cached", "--binary", "HEAD") == index,
            "Validation changed repository state")
    git("diff", "--check", "HEAD")
    print("LOCAL_VALIDATION=PASS")


def verify_signature(sha):
    result = subprocess.run(["git", "verify-commit", "--raw", sha], capture_output=True, text=True)
    records = [line.split() for line in result.stderr.splitlines() if line.startswith("[GNUPG:] VALIDSIG ")]
    require(result.returncode == 0 and len(records) == 1 and
            (records[0][2].upper() == SIGNER or records[0][-1].upper() == SIGNER),
            f"Commit is not verified by the expected Shopkeeper key: {sha}")
    print(f"SHOPKEEPER_SIGNATURE=PASS {sha}")


def one_commit(base, head):
    require(git("rev-list", "--parents", "-n", "1", head).strip().split() == [head, base],
            "Expected exactly one signed non-merge commit on current origin/main; do not rebase automatically")


def pr_view(number):
    return json.loads(gh("pr", "view", str(number), "--repo", REPO, "--json", PR_FIELDS))


def branch_pr(branch):
    prs = json.loads(gh("pr", "list", "--repo", REPO, "--head", branch, "--base", "main",
                        "--state", "all", "--limit", "100", "--json", PR_FIELDS))
    matches = [p for p in prs if p["headRefName"] == branch and not p["isCrossRepository"]]
    require(len(matches) <= 1, "Multiple PRs for this branch; use a unique branch")
    return matches[0] if matches else None


def check_pr(pr, head=None):
    require(not pr["isCrossRepository"] and pr["baseRefName"] == "main", "PR is not an internal main-targeted change")
    validate_branch(pr["headRefName"])
    if head is not None:
        require(pr["headRefOid"] == head, "PR head changed; inspect before continuing")


def confirm(prompt):
    require(sys.stdin.isatty(), "Interactive terminal required for repository mutations")
    require(input(f"{prompt} [type yes]: ").strip() == "yes", "Operator declined")


def sign(message):
    print("\n============================================================\n"
          "PRIVATE KEY PASSPHRASE MAY BE REQUIRED\n"
          "============================================================\n"
          "Retrieve the required passphrase from Proton Pass and copy it\n"
          "to the system clipboard.\n")
    input("Press Enter when the passphrase is ready in the clipboard...")
    print()
    git("commit", f"-S{SIGNER}", "-m", message, live=True)


def publish(args):
    validate_branch(args.branch)
    allowed = approved_paths(args.file)
    require(args.message.strip() and "\n" not in args.message and args.message == args.message.lower(),
            "Use a nonempty, single-line lowercase commit message")
    branch = current_branch()
    require(branch in ("main", args.branch), "Switch to main or the named maintenance branch first")
    existing = branch_pr(args.branch)
    if existing and existing["state"] == "MERGED":
        print(f"Already merged: PR #{existing['number']}; use merge --pr {existing['number']} --apply to synchronize, then verify")
        return
    if existing:
        check_pr(existing)
        require(existing["state"] == "OPEN", "PR is closed; use a new branch")
    base = fetch_main()
    require(revision("main") == base, "Local main is not synchronized; inspect before publishing")
    head = revision()
    if head == base:
        require(existing is None, "PR exists but local commit is absent")
        if branch == "main":
            require(not git("branch", "--list", args.branch).strip(), "Branch already exists; inspect or switch to it first")
        scope(set(status()), allowed)
        fingerprint(allowed)
        validate()
        git("diff", "--stat", "HEAD", live=True)
        print("Approved files:", *sorted(allowed), sep="\n  ")
        confirm("Create the signed publication commit for these files?")
        if branch == "main":
            git("switch", "-c", args.branch, live=True)
        git("--literal-pathspecs", "add", "-A", "--", *sorted(allowed), live=True)
        scope(set(filter(None, git("diff", "--cached", "--name-only", "--no-renames", "-z").split("\0"))), allowed)
        require(all(v[1] == " " for v in status().values()), "Unstaged or untracked changes remain")
        git("diff", "--cached", "--check")
        staged_tree = git("write-tree").strip()
        sign(args.message)
        head = revision()
        require(revision(f"{head}^{{tree}}") == staged_tree,
                "Commit tree differs from reviewed index; inspect commit before resuming")
    clean()
    require(current_branch() == args.branch, "Publication branch mismatch")
    one_commit(base, head)
    scope(changed_paths(base, head), allowed)
    require(git("log", "-1", "--format=%s", head).strip() == args.message, "Existing commit message differs")
    verify_signature(head)
    if existing:
        check_pr(existing, head)
        print(f"Existing PR #{existing['number']}: {existing['url']}")
        return
    # Revalidate on resume, including after a failed signing or push attempt.
    validate()
    remote = remote_git("ls-remote", "--heads", "origin", f"refs/heads/{args.branch}").splitlines()
    require(not remote or (len(remote) == 1 and remote[0].split()[0] == head), "Remote branch has a different revision")
    confirm("Push the verified revision and create the pull request?")
    remote_git("push", "-u", "origin", f"HEAD:refs/heads/{args.branch}")
    existing = branch_pr(args.branch)
    if existing:
        check_pr(existing, head)
        require(existing["state"] == "OPEN", "Unexpected pull request state")
        print(existing["url"])
    else:
        print(gh("pr", "create", "--repo", REPO, "--base", "main", "--head", args.branch,
                 "--title", args.message, "--body", f"Signed revision: {head}\n\nLocal validation passed.\n\nApproved files:\n" + "\n".join(f"- `{p}`" for p in sorted(allowed))))
    print("PUBLICATION=PASS")


def merge(args):
    clean()
    pr = pr_view(args.pr)
    check_pr(pr)
    head = pr["headRefOid"]
    # Require the local signed revision, not an implicitly fetched/unreviewed commit.
    require(revision(f"refs/heads/{pr['headRefName']}") == head, "Local publication branch does not match PR")
    verify_signature(head)
    require(current_branch() in ("main", pr["headRefName"]), "Unexpected current branch")
    base = fetch_main()
    if pr["state"] == "OPEN":
        require(revision("main") == base, "Local main is not synchronized")
        one_commit(base, head)
        git("diff", "--stat", base, head, live=True)
        gh("pr", "checks", str(args.pr), "--repo", REPO, "--required", live=True)
        confirm(f"Squash merge PR #{args.pr} at {head}?")
        require(fetch_main() == base, "Remote main advanced while awaiting approval")
        check_pr(pr_view(args.pr), head)
        gh("pr", "merge", str(args.pr), "--repo", REPO, "--squash", "--match-head-commit", head, live=True)
        pr = pr_view(args.pr)
        check_pr(pr, head)
    require(pr["state"] == "MERGED" and pr["mergeCommit"], "PR is not merged")
    merged = pr["mergeCommit"]["oid"]
    require(fetch_main() == merged, "origin/main differs from merge revision; inspect manually")
    require(git("diff", "--name-only", head, merged).strip() == "", "Merged tree differs from signed revision")
    clean()
    git("switch", "main", live=True)
    git("merge", "--ff-only", "origin/main", live=True)
    require(revision() == merged, "Local main synchronization failed")
    clean()
    print(f"MERGE_AND_SYNC=PASS {merged}")


def successful_run(workflow, sha, deployment=False):
    runs = json.loads(gh("run", "list", "--repo", REPO, "--workflow", workflow, "--branch", "main",
                         "--event", "push", "--commit", sha, "--limit", "10", "--json",
                         "databaseId,headSha,status,conclusion,url"))
    require(bool(runs), f"No production run yet for {workflow}; rerun verify")
    item = runs[0]
    require(item["headSha"] == sha and item["status"] == "completed" and item["conclusion"] == "success",
            f"Production run not successful yet: {workflow}: {item['status']}/{item['conclusion']}")
    if deployment:
        details = json.loads(gh("run", "view", str(item["databaseId"]), "--repo", REPO, "--json", "jobs,headSha"))
        require(details["headSha"] == sha and any(j["name"] == "deploy" and j["conclusion"] == "success" for j in details["jobs"]),
                "Pages deployment job is not confirmed successful")
    return item


def check_public_path(path):
    require(path.startswith("/") and not path.startswith("//") and "\\" not in path
            and not any(c.isspace() or ord(c) < 32 for c in path)
            and not urlsplit(path).netloc and not urlsplit(path).scheme,
            f"Use a site-relative URL path: {path}")
    return path


def verify(args):
    clean()
    require(current_branch() == "main", "Switch to main using the merge stage first")
    pr = pr_view(args.pr)
    check_pr(pr)
    require(pr["state"] == "MERGED" and pr["mergeCommit"], "PR has not merged")
    head = pr["headRefOid"]
    verify_signature(head)
    sha = pr["mergeCommit"]["oid"]
    require(revision() == fetch_main() == sha, "Local main is not at the exact merged revision")
    require(not git("diff", "--name-only", head, sha).strip(), "Merged tree differs from signed revision")
    workflows = [successful_run("jekyll.yml", sha, True), successful_run("ci.yml", sha)]
    raw = gh("api", "--paginate", f"repos/{REPO}/dependabot/alerts?state=open&per_page=100", "--jq", ".[] | .number")
    require(not raw.strip(), f"Open Dependabot alerts: {raw.strip()}")
    urls = []
    for path in dict.fromkeys((*PATHS, *args.path)):
        url = SITE + check_public_path(path)
        result = run("curl", "--fail", "--silent", "--show-error", "--location", "--max-time", "30",
                     "--proto", "=https", "--proto-redir", "=https", "--output", "/dev/null",
                     "--write-out", "%{http_code} %{url_effective}", url, timeout=40).strip()
        code, effective = result.split(" ", 1)
        require(code.startswith("2") and urlsplit(effective).hostname == "unattributed.blog", f"Unexpected HTTP response: {result}")
        urls.append({"url": url, "status": int(code), "effective_url": effective})
        print(f"PASS: {url}")
    require(revision() == fetch_main() == sha, "Production advanced during verification")
    clean()
    evidence = {"repository": REPO, "pr": args.pr, "signed_head": head, "production_commit": sha,
                "verified_at": dt.datetime.now(dt.timezone.utc).isoformat(), "workflows": workflows,
                "open_dependabot_alerts": 0, "http_checks": urls,
                "signature_fingerprint": SIGNER, "result": "PASS"}
    if args.record:
        directory = Path.home() / "Downloads"
        require(directory.is_dir() and not directory.is_symlink() and not directory.resolve().is_relative_to(Path.cwd()),
                "Expected a real Downloads directory outside the repository")
        fd, name = tempfile.mkstemp(prefix=f"publication-pr{args.pr}-", suffix=".json", dir=directory)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(evidence, handle, indent=2)
            handle.write("\n")
        print(f"Evidence: {name}")
        print("SHA256:", hashlib.sha256(Path(name).read_bytes()).hexdigest())
    print(json.dumps(evidence, indent=2))
    print("PRODUCTION_VERIFICATION=PASS")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command")
    commands.add_parser("status", help="Local state and matching PR (default)")
    commands.add_parser("validate", help="Run local tests and isolated build")
    p = commands.add_parser("publish", help="Create or resume a signed PR")
    p.add_argument("--branch", required=True)
    p.add_argument("--message", required=True)
    p.add_argument("--file", action="append", required=True)
    p.add_argument("--apply", action="store_true")
    p = commands.add_parser("merge", help="Merge exact local signed PR and synchronize")
    p.add_argument("--pr", type=int, required=True)
    p.add_argument("--apply", action="store_true")
    p = commands.add_parser("verify", help="Check exact production deployment and alerts")
    p.add_argument("--pr", type=int, required=True)
    p.add_argument("--path", action="append", default=[])
    p.add_argument("--record", action="store_true")
    args = parser.parse_args(argv)
    try:
        check_repository()
        if args.command in ("publish", "merge"):
            require(args.apply, "Explicit --apply is required for repository mutations")
        if getattr(args, "pr", 1) <= 0:
            raise Failure("PR number must be positive")
        if args.command in (None, "status"):
            branch = current_branch()
            print(git("status", "--short", "--branch"), end="")
            print(f"HEAD={revision()}\nLOCAL_ORIGIN_MAIN={revision('origin/main')}")
            if branch != "main":
                print(json.dumps(branch_pr(branch), indent=2))
        elif args.command == "validate":
            validate()
        else:
            {"publish": publish, "merge": merge, "verify": verify}[args.command](args)
        return 0
    except (Failure, OSError, subprocess.SubprocessError, ValueError, KeyError, EOFError) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        print("Inspect status and resume the same stage; no automatic reset or force push was performed.", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("Interrupted; inspect status before resuming.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    sys.exit(main())
