"""Build the submission zip: contract-triage tracked files + task_list +
generated BUILD_LOG.md. Excludes runtime junk and .git (the build log carries
the timeline without exposing author metadata or history).

Usage: python scripts/make_zip.py [--out contract-triage-submission.zip] [--include-git]
Prints the full manifest and sha256 of the archive; refuses to package if the
test suite fails.
"""
from __future__ import annotations

import argparse
import hashlib
import subprocess
import sys
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent  # contract-triage/


def _toplevel() -> Path:
    out = subprocess.run(
        ["git", "rev-parse", "--show-toplevel"], cwd=REPO, capture_output=True, text=True, check=True
    )
    return Path(out.stdout.strip())


TOPLEVEL = _toplevel()

# Ship the deliverable and its task history; keep the brief (JD.txt) and repo
# housekeeping out of the reviewer's zip.
INCLUDE_PREFIXES = ("contract-triage/", "task_list/")


def submission_files() -> list[tuple[Path, str]]:
    out = subprocess.run(
        ["git", "ls-files"], cwd=TOPLEVEL, capture_output=True, text=True, check=True
    )
    entries = []
    for line in out.stdout.splitlines():
        rel = line.strip()
        if rel and rel.startswith(INCLUDE_PREFIXES):
            entries.append((TOPLEVEL / rel, rel))
    return entries


def build_log() -> str:
    out = subprocess.run(
        ["git", "log", "--reverse", "--format=%ci  %s"],
        cwd=TOPLEVEL, capture_output=True, text=True, check=True,
    )
    return (
        "# Build log\n\nGenerated from the repository's commit timestamps — the honest "
        "record of what was built when.\n\n```\n" + out.stdout + "```\n"
    )


def run_tests() -> None:
    print("running test suite before packaging...")
    result = subprocess.run([sys.executable, "-m", "pytest", "tests/", "-q"], cwd=REPO)
    if result.returncode != 0:
        raise SystemExit("REFUSING to package: test suite is not green.")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=TOPLEVEL / "contract-triage-submission.zip")
    ap.add_argument(
        "--include-git", action="store_true",
        help="also pack .git (exposes author name/email and full history — deliberate choice)",
    )
    ap.add_argument("--skip-tests", action="store_true")
    args = ap.parse_args()

    if not args.skip_tests:
        run_tests()

    entries = submission_files()
    if args.include_git:
        for path in sorted((TOPLEVEL / ".git").rglob("*")):
            if path.is_file():
                entries.append((path, path.relative_to(TOPLEVEL).as_posix()))

    with zipfile.ZipFile(args.out, "w", zipfile.ZIP_DEFLATED) as zf:
        for path, arcname in entries:
            zf.write(path, arcname)
        zf.writestr("BUILD_LOG.md", build_log())

    digest = hashlib.sha256(args.out.read_bytes()).hexdigest()
    print(f"\nmanifest ({len(entries) + 1} files):")
    for _, arcname in entries:
        print(f"  {arcname}")
    print("  BUILD_LOG.md")
    print(f"\nwrote {args.out}  ({args.out.stat().st_size / 1024:.0f} KB)")
    print(f"sha256 {digest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
