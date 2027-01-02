#!/usr/bin/env python3
"""Block privacy-sensitive Git metadata before push without echoing values.

Git supplies one stdin line per ref update:
``local-ref local-oid remote-ref remote-oid``. A zero remote object ID denotes
an initial branch push.  In that case, commits already reachable from the
target remote's tracking refs are excluded from inspection.
The validator is read-only and reports only fixed rule categories and counts.

CI runs the same email check on a commit's whole history without stdin:
``--history <head-sha>``.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

try:
    from scripts.privacy_console import print_redacted
except ModuleNotFoundError:
    from privacy_console import print_redacted

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from scripts.check_no_phi_artifacts import local_identities, path_reasons

OBJECT_ID = re.compile(r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$", re.I)
DELETION_MARKER = "(delete)"
SENSITIVE_REF = re.compile(
    r"(?:^|[/_.-])(?:mrn|patientid|patientname|accession(?:number)?|"
    r"studyid|accountnumber)[_.:=#-]+[A-Za-z0-9^-]{4,}",
    re.I,
)

# Coding agents and review bots that commit under a shared vendor address. These are public and
# identify no person. List exact addresses, never a domain: the same domains
# also carry real people's work email.
BOT_EMAILS = frozenset(
    {
        "cursoragent@cursor.com",
        "kilo@github.com",
        "noreply@anthropic.com",
        "noreply@coderabbit.ai",
    }
)
# Includes indented continuation lines, which Git treats as part of the trailer.
CO_AUTHOR_LINE = re.compile(
    r"^[ \t]*co-authored-by[ \t]*:(.*(?:\n[ \t]+\S.*)*)", re.I | re.M
)
EMAIL_ADDRESS = re.compile(r"[^\s<>]+@[^\s<>]+")


@dataclass(frozen=True)
class RefUpdate:
    local_ref: str
    local_oid: str
    remote_ref: str
    remote_oid: str


def _git(
    root: Path, args: list[str], *, input_text: str | None = None
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=root,
        input=input_text,
        capture_output=True,
        text=True,
        check=False,
        encoding="utf-8",
        errors="replace",
    )


def _is_zero_oid(value: str) -> bool:
    return bool(value) and set(value) == {"0"} and len(value) in {40, 64}


def parse_updates(stdin_text: str) -> tuple[list[RefUpdate], Counter[str]]:
    """Parse pre-push stdin, returning only fixed categories for malformed input."""
    updates: list[RefUpdate] = []
    violations: Counter[str] = Counter()
    for line in filter(str.strip, stdin_text.splitlines()):
        fields = line.split()
        if len(fields) != 4:
            violations["malformed ref update"] += 1
            continue
        local_ref, local_oid, remote_ref, remote_oid = fields
        if not OBJECT_ID.fullmatch(local_oid) or not OBJECT_ID.fullmatch(remote_oid):
            violations["invalid object ID"] += 1
            continue
        if _is_zero_oid(local_oid) != (local_ref == DELETION_MARKER):
            violations["malformed deletion update"] += 1
            continue
        updates.append(RefUpdate(local_ref, local_oid, remote_ref, remote_oid))
    return updates, violations


def _ref_categories(root: Path, ref_name: str, identities: frozenset[str]) -> list[str]:
    categories: list[str] = []
    if _git(root, ["check-ref-format", ref_name]).returncode != 0:
        categories.append("invalid ref name")
    if SENSITIVE_REF.search(ref_name):
        categories.append("patient or study identifier in ref")
    categories.extend(path_reasons(ref_name, identities))
    # check_message is intentionally NOT called on ref names: its IDENTIFIER_PATTERN
    # uses a loose patient[_ -]?id form designed for prose, which false-positives on
    # development branch names like feature/phi-filename-patient-id-hook-ci.
    # SENSITIVE_REF above is the correctly calibrated check for ref names.
    return list(dict.fromkeys(categories))


def _commit_oids(
    root: Path, update: RefUpdate, remote_name: str = ""
) -> tuple[list[str], str | None]:
    """Return the local oids to inspect, or ([] , reason) when unresolvable.

    Deletions yield no oids. For non-initial pushes only the remote..local
    range is inspected. For initial pushes (zero remote oid) commits already
    reachable from the target remote's tracking refs are excluded, optionally
    scoped to the named remote, so legacy history that is already upstream
    does not trip the author-email policy on a first push.
    """
    if _is_zero_oid(update.local_oid):
        return [], None  # deletion
    if _is_zero_oid(update.remote_oid):
        remote_selector = f"--remotes={remote_name}" if remote_name else "--remotes"
        rev_list_args = ["rev-list", update.local_oid, "--not", remote_selector]
    else:
        rev_list_args = ["rev-list", f"{update.remote_oid}..{update.local_oid}"]
    completed = _git(root, rev_list_args)
    if completed.returncode != 0:
        return [], "commit range could not be inspected"
    return [line for line in completed.stdout.splitlines() if line], None


def _email_allowed(email: str) -> bool:
    lowered = email.strip().lower()
    return (
        lowered.endswith("@users.noreply.github.com")
        or lowered == "noreply@github.com"
        or lowered in BOT_EMAILS
    )


def _email_violations(root: Path, commits: list[str]) -> Counter[str]:
    """Count commits with a disallowed author, committer, or co-author address."""
    if not commits:
        return Counter()
    completed = _git(
        root,
        ["log", "-z", "--no-walk", "--no-show-signature", "--stdin", "--format=%ae%n%ce%n%B"],
        input_text="\n".join(commits) + "\n",
    )
    records = completed.stdout.rstrip("\0").split("\0")
    if completed.returncode != 0 or len(records) != len(set(commits)):
        return Counter({"commit metadata could not be inspected": 1})
    violations: Counter[str] = Counter()
    for record in records:
        author, committer, message = record.split("\n", 2)
        co_authors = [
            address
            for line in CO_AUTHOR_LINE.findall(message)
            for address in EMAIL_ADDRESS.findall(line)
        ]
        violations["author email policy"] += not _email_allowed(author)
        violations["committer email policy"] += not _email_allowed(committer)
        violations["co-author email policy"] += not all(map(_email_allowed, co_authors))
    return +violations


def validate_history(root: Path, head: str) -> Counter[str]:
    """Check every commit reachable from ``head``.

    The result depends only on ``head``, not on where a base branch was at the
    time. Fails closed: a malformed or unknown object ID is itself a violation.
    """
    if not OBJECT_ID.fullmatch(head):
        return Counter({"invalid object ID": 1})
    completed = _git(root, ["rev-list", head])
    if completed.returncode != 0:
        return Counter({"commit history could not be inspected": 1})
    return _email_violations(root, completed.stdout.split())


def _remote_has_userinfo(remote_url: str) -> bool:
    parsed = urlsplit(remote_url.strip())
    return bool(parsed.netloc and parsed.username is not None)


def validate_push(
    root: Path,
    stdin_text: str,
    *,
    remote_name: str = "",
    remote_url: str = "",
) -> Counter[str]:
    """Return category counts for a proposed push; never mutate repository state."""
    root = root.resolve()
    updates, violations = parse_updates(stdin_text)
    identities = local_identities()
    if remote_url and _remote_has_userinfo(remote_url):
        violations["remote URL userinfo"] += 1

    inspected_commits: set[str] = set()
    for update in updates:
        ref_names = (
            (update.remote_ref,)
            if _is_zero_oid(update.local_oid)
            else (update.local_ref, update.remote_ref)
        )
        for ref_name in ref_names:
            for category in _ref_categories(root, ref_name, identities):
                violations[category] += 1
        commits, error = _commit_oids(root, update, remote_name)
        if error:
            violations[error] += 1
            continue
        new_commits = [oid for oid in commits if oid not in inspected_commits]
        inspected_commits.update(new_commits)
        violations.update(_email_violations(root, new_commits))
    return violations


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--remote-name", default="", help=argparse.SUPPRESS)
    parser.add_argument("--remote-url", default="")
    parser.add_argument(
        "--history", metavar="SHA", help="Only check emails in this commit's history."
    )
    args = parser.parse_args(argv)
    history_mode = args.history is not None
    label = "[commit email]" if history_mode else "[pre-push privacy]"
    try:
        if history_mode:
            violations = validate_history(args.root, args.history)
        else:
            violations = validate_push(
                args.root,
                sys.stdin.read(),
                remote_name=args.remote_name,
                remote_url=args.remote_url,
            )
    except (OSError, subprocess.SubprocessError) as exc:
        print_redacted(
            f"{label} ERROR ({type(exc).__name__}); no values displayed",
            file=sys.stderr,
        )
        return 2
    if not violations:
        print(f"{label} CLEAN: proposed Git metadata passed")
        return 0
    print(
        f"{label} BLOCKED: Git metadata policy violation(s):", file=sys.stderr
    )
    for category, count in sorted(violations.items()):
        print(f"  {category}: {count}", file=sys.stderr)
    print("Matched metadata values are intentionally omitted.", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
